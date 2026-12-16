"""Talk: the voice controller (CP9.8 Stage B, Voice Foundation; owner decisions D1-D9).

One worker, one room, one engine (D1). LiveKit's ``AgentSession`` only listens, decides
when the owner has finished speaking, and plays audio; every analytical turn is the
existing turn engine reached through the room's :class:`~diski9.lucy.worker.TextBridge`
(same lock, same handler, same tools, limits, reservation, history and cards as Chat).
This module is the transport-independent part, tested offline without LiveKit:

* :class:`TurnSpeech` - one spoken turn's output. It is the engine's
  :class:`~diski9.lucy.model.StreamSink`: it turns validated reply text into shaped
  sentences (``lucy.speech``), offers a selective contextual acknowledgement when a slow
  tool round starts, and stops releasing anything the moment its generation is superseded
  or the stream is discarded. It records raw/spoken pairs so heard speech can be mapped
  back to reply characters (D5).
* :class:`Acknowledger` - deterministic contextual acknowledgements (D2): only for tool
  rounds where a meaningful delay is expected, at most one per turn, never two turns
  running, never the same phrase twice in a row.
* :class:`UtteranceGate` - duplicate STT finals never become two turns.
* :class:`VoiceController` - generations (barge-in supersedes the running turn: no
  further dispatch, no stale speech, no stale actionable result; D7), Talk/Chat mode and
  mute, interaction states, interruption records (D5), session renewal, the meter's
  recognition blocks, idle and session limits, and the per-turn latency timeline (D2).

Synthesis authorisation is enforced where text actually reaches the synthesiser
(:func:`authorised_text`, used by the worker's ``tts_node``), so no path - reply,
acknowledgement or notice - can bypass the voice meter.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import time
from collections.abc import AsyncIterable, AsyncIterator, Callable
from dataclasses import dataclass, field

from .engine import heard_mark
from .exclusive import CONFIRM_TIMEOUT_S as CLAIM_CHECK_TIMEOUT_S
from .model import StreamSink
from .speech import SentenceStreamer, shape
from .utterance import classify
from .voice_budget import VoiceRefused
from .voice_config import message as voice_message

log = logging.getLogger(__name__)

STATES = ("off", "listening", "thinking", "checking", "speaking", "muted", "paused",
          "unavailable")  # fmt: skip
END = object()

# --------------------------------------------------------------- acknowledgements (D2)
# Tools whose round is expected to take noticeably longer (a portfolio projection, a
# comparison, an outside source, pricing). Quick local reads (ratings, standings, a fixture
# lookup) get no acknowledgement: no filler on ordinary turns.
ACK_GROUPS = {
    "portfolio_snapshot": "portfolio", "my_portfolio_review": "portfolio",
    "my_selections": "portfolio", "portfolio_what_if": "comparison",
    "explore_scenario": "comparison", "fact_check": "outside",
    "selection_value": "price", "challenge_overview": "portfolio",
}  # fmt: skip
ACK_PHRASES = {
    "portfolio": ("Let me pull up your portfolio.", "One moment, I'll look at your picks.",
                  "Let me have a look at your selections."),
    "comparison": ("Let me work that comparison through.", "Give me a second to run that.",
                   "I'll compare those properly."),
    "outside": ("Let me check an outside source on that.", "I'll look that up quickly.",
                "Let me verify that."),
    "price": ("Let me check the prices.", "One moment, I'll look at the odds."),
}  # fmt: skip


class Acknowledger:
    def __init__(self):
        self._rot = {k: itertools.cycle(v) for k, v in ACK_PHRASES.items()}
        self.last_phrase: str | None = None
        self.last_turn_acked = False

    def pick(self, tool: str) -> str | None:
        group = ACK_GROUPS.get(tool)
        if group is None or self.last_turn_acked:
            return None
        phrase = next(self._rot[group])
        if phrase == self.last_phrase:
            phrase = next(self._rot[group])
        self.last_phrase = phrase
        return phrase


# --------------------------------------------------------------- one spoken turn
@dataclass
class Segment:
    raw: str  # reply characters it stands for ("" for an acknowledgement or a notice)
    spoken: str
    kind: str  # ack | reply | notice


class TurnSpeech(StreamSink):
    """A spoken turn's output, fed from the engine's worker thread and read on the event
    loop. Nothing is released once ``live()`` is false (superseded) or after a discard."""

    def __init__(self, loop: asyncio.AbstractEventLoop, live: Callable[[], bool],
                 acks: Acknowledger, timeline: TurnTimeline | None = None):  # fmt: skip
        self.loop, self.live, self.acks = loop, live, acks
        self.timeline = timeline or TurnTimeline()
        self.queue: asyncio.Queue = asyncio.Queue()
        self.streamer = SentenceStreamer()
        self.segments: list[Segment] = []
        self.delta_text = ""
        self.stopped = False  # discarded or integrity failure: nothing more is spoken
        self.acked = False
        self.reply_started = False
        self.tools = 0
        self.yielded = 0  # segments handed to the transport
        self.reply_yielded = 0  # of which reply sentences
        self.result: dict | None = None  # the bridge's published reply (when the turn ends)
        self.playback: tuple[bool, int | None] | None = None  # (interrupted, spoken chars)
        self.recorded = False
        self.stop_cause: str | None = None  # discarded | mismatch | owner (Stop control)
        self.turn: int | None = None  # C4: the controller's generation for this turn

    # ---- called from the engine thread
    def _push(self, seg: Segment) -> None:
        self.segments.append(seg)
        self.loop.call_soon_threadsafe(self.queue.put_nowait, seg)

    def tool_started(self, name: str) -> None:
        self.tools += 1
        if self.acked or self.reply_started or self.stopped or not self.live():
            return
        phrase = self.acks.pick(name)
        if phrase:
            self.acked = True
            self.timeline.mark("ack_released")
            self._push(Segment("", phrase, "ack"))

    def _release(self, pairs) -> None:
        for raw, spoken in pairs:
            if spoken and not self.stopped and self.live():
                if not self.reply_started:
                    self.reply_started = True
                    self.timeline.mark("reply_released")
                self._push(Segment(raw, spoken, "reply"))

    def reply_delta(self, text: str) -> None:  # a reply-only call: safe to speak
        if self.stopped or not self.live():
            return
        self.delta_text += text
        n = len(self.streamer.pairs)
        self.streamer.feed(text)
        self._release(self.streamer.pairs[n:])

    def reply(self, text: str) -> None:
        """The engine's validated complete reply. Streamed deltas must agree with it;
        otherwise nothing further is spoken (the screen shows the authoritative text)."""
        if self.stopped or not self.live():
            return
        n = len(self.streamer.pairs)
        if self.delta_text:
            if self.delta_text.strip() != (text or "").strip():
                self.stopped = True
                self.stop_cause = "mismatch"
                log.warning("lucy voice: streamed text did not match the validated reply; "
                            "speech stopped")  # fmt: skip
                return
            self.streamer.flush()
        else:
            self.streamer.feed(text)
            self.streamer.flush()
        self._release(self.streamer.pairs[n:])

    def discard(self) -> None:
        self.stopped = True
        self.stop_cause = self.stop_cause or "discarded"

    # ---- event loop side
    def finish(self, notice: str | None = None) -> None:
        """End of the turn (on the loop): an optional spoken notice, then the end."""
        if notice and self.live():
            spoken = shape(notice)
            if spoken:
                seg = Segment("", spoken, "notice")
                self.segments.append(seg)
                self.queue.put_nowait(seg)
        self.queue.put_nowait(END)

    async def chunks(self) -> AsyncIterator[str]:
        while True:
            seg = await self.queue.get()
            if seg is END:
                return
            if not self.live() or (self.stopped and seg.kind == "reply"):
                continue
            self.yielded += 1
            if seg.kind == "reply":
                self.reply_yielded += 1  # handed to the transport: may have been heard
            yield seg.spoken + " "

    def heard_reply_chars(self, spoken_chars: int | None) -> int:
        """Reply characters covered by ``spoken_chars`` of delivered speech (D5): whole
        segments up to that point plus a proportional part of the one cut off.
        Acknowledgements and notices count no reply characters."""
        if spoken_chars is None:
            return sum(len(s.raw) for s in self.segments)
        left, raw = max(0, spoken_chars), 0
        for s in self.segments:
            size = len(s.spoken) + 1
            if left >= size:
                raw += len(s.raw)
                left -= size
                continue
            if s.raw:
                raw += int(len(s.raw) * left / max(1, len(s.spoken)))
            break
        return raw

    @property
    def reply_chars(self) -> int:
        return sum(len(s.raw) for s in self.segments)


# --------------------------------------------------------------- duplicate finals
class UtteranceGate:
    """A recognised utterance is admitted once: the same segment id never twice, and the
    same words again within ``window_s`` are treated as a duplicate final (the owner
    repeating a question later is a new question)."""

    def __init__(self, window_s: float = 3.0, clock: Callable[[], float] = time.monotonic):
        self.window_s, self.clock = window_s, clock
        self._ids: list[str] = []
        self._last: tuple[str, float] | None = None

    def admit(self, text: str, segment_id: str | None = None) -> bool:
        norm = " ".join((text or "").split()).casefold()
        if not norm:
            return False
        if segment_id is not None:
            if segment_id in self._ids:
                return False
            self._ids = (self._ids + [segment_id])[-64:]
        now = self.clock()
        if self._last and self._last[0] == norm and now - self._last[1] < self.window_s:
            return False
        self._last = (norm, now)
        return True


# --------------------------------------------------------------- latency (D2)
# Content-free marks, monotonic seconds. Names only; never text.
# C5 adds the engine's own span (dispatch to result) so model processing is separated from
# turn commitment and from synthesis/playback.
MARKS = ("speech_end", "turn_start", "engine_start", "engine_done", "ack_released",
         "reply_released", "first_audio", "reply_audio", "playout_end", "interrupt",
         "playback_stopped")  # fmt: skip


@dataclass
class TurnTimeline:
    clock: Callable[[], float] = time.monotonic
    marks: dict = field(default_factory=dict)
    kind: str = "ordinary"  # ordinary | analytical | research
    interrupted_previous_at: float | None = None
    # C5: where the owner's speech end came from - "message_metrics" (LiveKit's turn
    # metrics), "vad_speech_end" (the VAD's backdated end of speech) or "state_change" (the
    # later user-state event: a proxy that includes VAD's silence period)
    speech_end_source: str = "message_metrics"

    def mark(self, name: str, at: float | None = None) -> None:
        if name in MARKS and name not in self.marks:
            self.marks[name] = self.clock() if at is None else at

    def measures(self) -> dict:
        """The D2 measures this turn supports (seconds, 3 dp); None when unknown.

        Every name says what it actually measures (Stage B review, section 7). None is a
        browser-audible time: ``*_server_s`` come from the worker's LiveKit timestamps
        (owner speech end as the worker's voice detection saw it; the first audio frame
        the worker pushed to the room), and ``*_proxy_s`` from the release of text to
        synthesis. Browser playout is not measured in Stage B; audible latency is a Gate
        L1 measurement, never inferred from these."""
        m, d = self.marks, {}

        def gap(a, b):
            return round(m[b] - m[a], 3) if a in m and b in m else None

        # C5: each stage separately (server clocks; "proxy" = text release, not audio)
        d["commit_delay_server_s"] = gap("speech_end", "turn_start")  # turn detection
        d["engine_s"] = gap("engine_start", "engine_done")  # model processing and tools
        d["first_audio_server_s"] = gap("speech_end", "first_audio")
        if "reply_audio" in m:
            d["first_substantive_server_s"] = gap("speech_end", "reply_audio")
            d["first_substantive_release_proxy_s"] = None
        else:
            d["first_substantive_server_s"] = None
            d["first_substantive_release_proxy_s"] = gap("speech_end", "reply_released")
        d["playout_end_server_s"] = gap("speech_end", "playout_end")
        d["research_ack_s"] = None  # research by voice is Stage D
        d["interruption_server_s"] = gap("interrupt", "playback_stopped")
        if self.interrupted_previous_at is not None and "reply_released" in m:
            d["interrupt_to_next_release_proxy_s"] = round(
                m["reply_released"] - self.interrupted_previous_at, 3)  # fmt: skip
        else:
            d["interrupt_to_next_release_proxy_s"] = None
        d["kind"] = self.kind
        d["speech_end_source"] = self.speech_end_source if "speech_end" in m else None
        return d


def log_timeline(t: TurnTimeline) -> None:
    """One content-free line per spoken turn (numbers and codes only)."""
    log.info("lucy voice turn %s", json.dumps(t.measures(), sort_keys=True))


# --------------------------------------------------------------- synthesis gate (D6)
async def authorised_text(text: AsyncIterable[str], meter, on_refused: Callable[[], None]
                          ) -> AsyncIterator[str]:  # fmt: skip
    """Forward text to the synthesiser only after the meter covers its characters. On the
    first refusal nothing further is forwarded for this speech (``on_refused`` shows the
    visual notice); the stream is still drained so the pipeline ends cleanly."""
    refused = False
    async for chunk in text:
        if refused or not chunk:
            continue
        if meter.authorise_tts(len(chunk)):
            yield chunk
        else:
            refused = True
            on_refused()


def frame_seconds(frame) -> float:
    """Duration of one audio frame (``rtc.AudioFrame`` shape)."""
    rate = getattr(frame, "sample_rate", 0) or 0
    return (getattr(frame, "samples_per_channel", 0) or 0) / rate if rate else 0.0


async def covered_audio(frames: AsyncIterable, meter, on_uncovered: Callable[[], None]
                        ) -> AsyncIterator:  # fmt: skip
    """Correction 6.1: forward audio to recognition only while a reserved block has room
    for it (``meter.admit_audio``). Uncovered frames are dropped here, before the
    recognition stream, whatever the control loop's timing; ``on_uncovered`` runs once per
    gap so the transport can stop listening and say why."""
    gap = False
    async for frame in frames:
        if meter.admit_audio(frame_seconds(frame)):
            gap = False
            yield frame
        elif not gap:
            gap = True
            on_uncovered()


STT_POLL_S = 0.25  # how quickly a stopped listening period closes the recognition stream


async def listening_stt(audio: AsyncIterable, meter, run_inner, on_uncovered: Callable[[], None],
                        *, poll_s: float = STT_POLL_S) -> AsyncIterator:  # fmt: skip
    """Gate L1 readiness (Deepgram idle charges): the recognition stream is OPEN only while
    the meter is listening - that is, while a reserved block covers the time - and is
    closed within ``poll_s`` once listening stops (Talk off, budget, session limit, claim
    lost). LiveKit's default node would otherwise keep one stream open for the whole
    session, sending KeepAlive messages while no audio flows, which the provider may bill.
    Blocks are charged on that open time (:class:`~diski9.lucy.voice_budget.VoiceMeter`),
    so idle connection time is inside the ceiling and admitted audio is not counted twice.

    ``run_inner(frames)`` is the transport's recognition node (LiveKit's default); each
    listening period gets a fresh one, closed explicitly when the period ends. Audio frames
    still pass :meth:`VoiceMeter.admit_audio` (lease and block checks) before they are sent.
    """
    queue: asyncio.Queue = asyncio.Queue(maxsize=400)

    async def read() -> None:
        async for frame in audio:
            if meter.listening:
                if queue.full():
                    queue.get_nowait()
                queue.put_nowait(frame)

    reader = asyncio.ensure_future(read())

    async def frames():
        gap = False
        while meter.listening:
            try:
                frame = await asyncio.wait_for(queue.get(), poll_s)
            except TimeoutError:
                continue
            if meter.admit_audio(frame_seconds(frame)):
                gap = False
                yield frame
            elif not gap:
                gap = True
                on_uncovered()

    try:
        while not reader.done():
            if not meter.listening:
                while not queue.empty():
                    queue.get_nowait()
                await asyncio.sleep(poll_s)
                continue
            inner = run_inner(frames()).__aiter__()
            nxt = None
            try:
                while meter.listening:
                    nxt = asyncio.ensure_future(inner.__anext__())
                    while not nxt.done() and meter.listening:
                        await asyncio.wait({nxt}, timeout=poll_s)
                    if not nxt.done():  # listening stopped: close the stream now
                        nxt.cancel()
                        with contextlib.suppress(BaseException):
                            await nxt
                        break
                    try:
                        ev = nxt.result()
                    except StopAsyncIteration:
                        break
                    yield ev
            finally:  # also when the session itself closes this node
                if nxt is not None and not nxt.done():
                    nxt.cancel()
                    with contextlib.suppress(BaseException):
                        await nxt
                with contextlib.suppress(BaseException):
                    await inner.aclose()
    finally:
        reader.cancel()
        with contextlib.suppress(BaseException):
            await reader


# --------------------------------------------------------------- the controller
CUT_SHORT = ("That answer was cut short, so don't rely on the part you heard. What happened "
             "is shown on screen.")  # fmt: skip
CORRECTED = ("Correction: what I just said didn't match my final answer. The full answer is "
             "on screen.")  # fmt: skip
CONFIRM_ON_SCREEN = "If you'd like me to run that reassessment, confirm it on screen."
INTERRUPTED_NOTICE = "Lucy was interrupted here, so the rest of her reply above wasn't spoken."
UNSPOKEN_NOTICE = "Lucy's reply above wasn't spoken because you moved on."
# CP9.8 C3: the conversation-frequency refusal is spoken once per restriction period
GUARD_SPOKEN = ("That's a lot of messages in a few minutes, so I need a short pause. I can "
                "carry on in about {n} {unit}; the time is on screen.")  # fmt: skip
# shown on screen; the page adds the resume time in the owner's local time from resume_at
GUARD_SCREEN = "That's a lot of messages in a few minutes, so Lucy is pausing briefly."
# refusals that do not lift within a Talk session: spoken once, then on screen only
SPOKEN_ONCE = ("daily_limit", "budget")
BARGE_WINDOW_S = 8.0  # an utterance this soon after the owner spoke over Lucy overlapped her


def guard_notice(resume_at: float | None, now: float) -> str:
    """The spoken frequency-limit notice (minutes, never a clock time: no time zones)."""
    import math

    n = max(1, math.ceil(((resume_at or now + 60) - now) / 60))
    return GUARD_SPOKEN.format(n=n, unit="minute" if n == 1 else "minutes")


def _timestamp(iso) -> float | None:
    from datetime import datetime

    try:
        return datetime.fromisoformat(str(iso)).timestamp() if iso else None
    except ValueError:
        return None


class VoiceController:
    """One room's Talk state. ``bridge`` is the room's TextBridge; ``meter`` a
    :class:`~diski9.lucy.voice_budget.VoiceMeter`; the callables are the transport's."""

    def __init__(self, *, bridge, meter, publish_state: Callable[[dict], object],
                 set_audio_input: Callable[[bool], object],
                 clock: Callable[[], float] = time.monotonic, idle_s: float = 600,
                 renew_check: Callable[[], bool] | None = None,
                 claim: Callable[[], object] | None = None,
                 event: Callable[..., None] | None = None, context=None,
                 wall: Callable[[], float] = time.time):  # fmt: skip
        self.bridge, self.meter = bridge, meter
        # C1: the room's selected-match context (``lucy.talk_context.TalkContext``); every
        # admitted utterance captures a snapshot of it. None only in tests without it (the
        # real bridge then refuses every spoken turn: fail closed)
        self.context = context
        self.wall = wall  # UTC wall clock (resume times)
        self.barge_at: float | None = None  # C3: the owner last spoke over Lucy
        self.user_speech_end: float | None = None  # C5: set by the transport (wall clock)
        self.user_speech_end_source = "state_change"  # or "vad_speech_end"
        self.guard_quiet_until = 0.0  # C3: frequency refusal already spoken until then
        self._spoken_refusals: set = set()  # refusals lasting the session, already said
        self._not_ready_spoken: set = set()  # C1: (state, seq) already explained aloud
        # Gate L1 preparation: content-free timeline events (``lucy.voice_timeline``)
        self._event = event
        # B1: the owner's Talk claim (``lucy.exclusive``), taken before any audio and
        # required by every voice reservation; None in tests that do not exercise it
        self.claim_fn = claim
        self.talk_claim = None
        if claim is not None:
            meter.exclusive = self.holds_claim
        self.publish_state, self.set_audio_input = publish_state, set_audio_input
        self.clock, self.idle_s = clock, idle_s
        self.renew_check = renew_check  # True while the handoff is valid
        self.mode = "chat"
        self.muted = False
        self.gen = 0
        self.superseded_upto = 0  # every generation <= this is superseded
        self.acks = Acknowledger()
        self.gate = UtteranceGate(clock=clock)
        self.last_activity = clock()
        self.current: TurnSpeech | None = None
        self.last_interrupt_at: float | None = None
        self.state = "off"
        self.timelines: list[dict] = []  # content-free per-turn measures (diagnostics)

    # ---- states
    async def _state(self, state: str, reason: str | None = None, **extra) -> None:
        self.state = state
        self.event("state", state=state, reason=reason, turn=extra.get("turn"))  # K1
        out = {"state": state, "mode": self.mode, "muted": self.muted, **extra}
        if reason:
            out |= {"reason": reason, "message": voice_message(reason)}
        await _maybe_await(self.publish_state(out))

    def event(self, name: str, /, **fields) -> None:
        """A content-free timeline event (never raises; names, numbers and codes only)."""
        if self._event is not None:
            with contextlib.suppress(Exception):  # diagnostics never affect Talk
                self._event(name, **fields)

    def live_for(self, gen: int) -> Callable[[], bool]:
        return lambda: gen > self.superseded_upto

    def holds_claim(self) -> bool:
        """In memory, never blocks: the claim's lease is current (``exclusive``)."""
        c = self.talk_claim
        if c is None:
            return False
        held = getattr(c, "held", None)
        return bool(held()) if held is not None else bool(c.alive())

    def _release_claim(self) -> None:
        c, self.talk_claim = self.talk_claim, None
        if c is not None:
            c.release()

    # ---- mode, mute
    async def set_mode(self, mode: str) -> bool:
        if mode == self.mode:
            return True
        if mode == "talk":
            if self.claim_fn is not None:  # B1: one Talk session per owner (newest wins)
                self.talk_claim = await asyncio.to_thread(self.claim_fn)
                if self.talk_claim is None:
                    self.event("talk", state="refused", reason="voice_busy")
                    await self._state("paused", "voice_busy")
                    return False
            try:
                self.meter.start_listening()  # a block is reserved before any audio flows
            except VoiceRefused as exc:
                self._release_claim()
                self.event("talk", state="refused", reason=exc.reason)
                await self._state("paused", exc.reason)
                return False
            self.mode = "talk"
            self.event("talk", state="on")
            self.last_activity = self.clock()
            await _maybe_await(self.set_audio_input(not self.muted))
            await self._state("muted" if self.muted else "listening")
            return True
        if mode == "chat":
            await self._stop_talk(None)
            return True
        return False

    async def _stop_talk(self, reason: str | None) -> None:
        self.event("talk", state="off", reason=reason or "ended")
        self.mode = "chat"
        self.supersede("talk_off")  # no further speech for anything in flight
        await _maybe_await(self.set_audio_input(False))
        self.meter.stop_listening()
        self._release_claim()  # after the meter has settled what ran
        await self._state("paused" if reason else "off", reason)

    async def stop(self, reason: str | None = None) -> None:
        """End Talk from the transport (participant gone, job shutting down)."""
        if self.mode == "talk":
            await self._stop_talk(reason)
        self._release_claim()

    async def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        self.event("mute", muted=self.muted)
        if self.mode == "talk":
            await _maybe_await(self.set_audio_input(not self.muted))
            await self._state("muted" if self.muted else "listening")

    def supersede(self, cause: str = "unspecified") -> None:
        """Everything generated so far is superseded: no further dispatch for a running
        turn, no further speech, no actionable result offered from it. ``cause`` is a
        diagnostic code only (K1 timeline)."""
        self.superseded_upto = self.gen
        self.event("supersede", upto=self.gen, cause=cause)

    # ---- periodic
    async def tick(self) -> None:
        if self.mode != "talk":
            return
        if self.renew_check is not None and not self.renew_check():
            await self._stop_talk("not_authorised")
            return
        if self.talk_claim is not None:
            # confirms the claim on its own connection (renewing its lease) and asks whether
            # another window wants Talk; a check that hangs or fails loses the claim
            try:
                gone = await asyncio.wait_for(asyncio.to_thread(self.talk_claim.superseded),
                                              CLAIM_CHECK_TIMEOUT_S)  # fmt: skip
            except Exception:  # noqa: BLE001 - unknown means lost (fail closed)
                gone = True
                if hasattr(self.talk_claim, "lost"):
                    self.talk_claim.lost = True
            if gone:
                lost = getattr(self.talk_claim, "lost", False)
                self.event("claim", state="lost" if lost else "superseded")
                # another window took Talk over (D-7), or the claim connection was lost
                await self._stop_talk("superseded")
                return
        if self.clock() - self.last_activity >= self.idle_s:
            await self._stop_talk("idle")
            return
        if self.meter.tick() == "stop_audio":
            await self._stop_talk(self.meter.stop_reason or "not_renewed")

    # ---- one utterance
    async def respond(self, text: str, *, segment_id: str | None = None,
                      timeline: TurnTimeline | None = None) -> AsyncIterator[str]:  # fmt: skip
        """The spoken answer to one recognised utterance (the worker's ``llm_node``).
        Superseding the previous generation first means a turn still running stops
        before its next dispatch; this turn then waits for the room lock as a typed
        message would (single flight is unchanged)."""
        words = len((text or "").split())  # K1: a count only; never the words
        if self.mode != "talk":
            self.event("admission", outcome="not_talk", words=words, segment=segment_id)
            return
        if not self.gate.admit(text, segment_id):
            self.event("admission", outcome="empty" if not words else "duplicate",
                       words=words, segment=segment_id)  # fmt: skip
            return
        self.last_activity = self.clock()
        overlapped = self.barge_at is not None and \
            self.clock() - self.barge_at <= BARGE_WINDOW_S  # fmt: skip
        self.barge_at = None
        kind = classify(text)  # C3: deterministic, no provider call
        if kind == "stop":  # "stop", "wait": Lucy stops and listens; nothing to answer
            self.event("admission", outcome="stop", words=words, overlapped=overlapped,
                       segment=segment_id, turn=self.gen)  # fmt: skip
            self.event("utterance", kind="stop", turn=self.gen)
            self.supersede("stop_phrase")
            if self.current is not None:
                self.current.stopped = True
                self.current.stop_cause = self.current.stop_cause or "owner"
            await self._state("muted" if self.muted else "listening")
            return
        if kind == "ack" and overlapped:
            # an acknowledgement said over Lucy that reached here (the transport's own
            # back-channel gate normally keeps it from taking the turn): no paid turn
            self.event("admission", outcome="ack_overlap", words=words, overlapped=True,
                       segment=segment_id, turn=self.gen)  # fmt: skip
            self.event("utterance", kind="ack", turn=self.gen)
            await self._state("muted" if self.muted else "listening")
            return
        snap = None
        if self.context is not None:  # C1: the match this utterance is admitted under
            snap = await self.context.settled()
            if not snap.admitted:
                self.event("admission", outcome="context_not_ready", words=words,
                           overlapped=overlapped, segment=segment_id)  # fmt: skip
                self.event("context", state=snap.state)
                from .talk_context import NOT_READY

                note = NOT_READY.get(snap.state, NOT_READY["unset"])
                await _maybe_await(
                    self.publish_state(
                        {
                            "state": "muted" if self.muted else "listening",
                            "mode": self.mode,
                            "muted": self.muted,
                            "notice": note,
                            "context": snap.state,
                        }
                    )
                )
                key = (snap.state, snap.seq)
                if key not in self._not_ready_spoken:  # spoken once per context state
                    self._not_ready_spoken.add(key)
                    spoken = shape(note)
                    if spoken:
                        yield spoken + " "
                return
        previous_running = self.current is not None and self.current.result is None
        self.supersede("new_turn")
        self.gen += 1
        gen = self.gen
        self.event("admission", outcome="admitted", turn=gen, words=words,
                   overlapped=overlapped, previous_running=previous_running,
                   segment=segment_id)  # fmt: skip
        tl = timeline or TurnTimeline(clock=self.clock)
        tl.interrupted_previous_at, self.last_interrupt_at = self.last_interrupt_at, None
        tl.mark("turn_start")
        if "speech_end" not in tl.marks and self.user_speech_end is not None \
                and self.user_speech_end <= tl.marks["turn_start"]:  # fmt: skip
            tl.mark("speech_end", self.user_speech_end)  # C5: from the session's own event
            tl.speech_end_source = self.user_speech_end_source
        speech = TurnSpeech(asyncio.get_running_loop(), self.live_for(gen), self.acks, tl)
        speech.turn = gen  # C4: the page matches the reply to this turn's playback
        self.current = speech
        await self._state("thinking")
        extra = {"context": snap, "turn": gen} if self.context is not None else {}
        tl.mark("engine_start")
        task = asyncio.ensure_future(
            self.bridge.on_voice(
                text, sink=speech, superseded=lambda: not speech.live(), **extra
            )  # fmt: skip
        )
        task.add_done_callback(lambda f: self._turn_done(f, speech))
        chunks = 0
        completed = False
        try:
            async for chunk in speech.chunks():
                if self.state != "speaking":
                    await self._state("speaking")
                chunks += 1
                yield chunk
            completed = True
        finally:
            # K1: how this turn's speech stream ended (diagnostics only)
            if completed:
                outcome = "released"
            elif speech.stop_cause == "owner":
                outcome = "owner_stop"
            else:
                outcome = "cancelled_during_audio" if chunks else "cancelled_before_audio"
            self.event("delivery", turn=gen, outcome=outcome, chunks=chunks,
                       engine_running=not task.done())  # fmt: skip
            # the transport stopped consuming us. A barge-in supersedes the running turn;
            # the Stop control or a change of match (``stop_speaking``) silences it only,
            # so its analysis completes against its own match and is saved there
            if not task.done() and speech.stop_cause != "owner":
                self.supersede("transport")

    def _turn_done(self, fut, speech: TurnSpeech) -> None:
        speech.timeline.mark("engine_done")
        try:
            out = fut.result()
        except Exception:  # noqa: BLE001 - the bridge already published a failure
            out = {"status": "failed"}
        speech.result = out or {"status": "failed"}
        notice = None
        if speech.result.get("reason") == "runaway_guard":
            notice = self._guard(speech.result)  # C3: spoken once, then on screen only
        elif speech.result.get("reason") in SPOKEN_ONCE:
            notice = self._once(speech.result)  # limits that last the session: said once
        elif speech.result.get("status") != "completed" and \
                speech.result.get("reason") != "superseded":  # fmt: skip
            notice = speech.result.get("text")  # a refusal or failure the owner should hear
        elif speech.result.get("confirm_on_screen"):
            notice = CONFIRM_ON_SCREEN  # B2: nothing paid starts from speech alone
        if speech.reply_yielded and speech.stop_cause in ("discarded", "mismatch"):
            # section 7: part of an answer was already heard and cannot be withdrawn; say
            # so (this notice is itself authorised by the synthesis gate, or not spoken)
            notice = CUT_SHORT if speech.stop_cause == "discarded" else CORRECTED
        if speech.tools:
            speech.timeline.kind = "analytical"
        with contextlib.suppress(Exception):  # diagnostics never affect the turn
            self.event("turn_result", status=str(speech.result.get("status") or "failed"),
                       reason=speech.result.get("reason"), tools=int(speech.tools or 0),
                       notice=_notice_code(notice), turn=getattr(speech, "turn", None),
                       replied=bool(speech.reply_yielded))  # fmt: skip
        self.acks.last_turn_acked = speech.acked
        speech.finish(notice)
        self.last_activity = self.clock()
        asyncio.ensure_future(self._maybe_record(speech))

    def _once(self, result: dict) -> str | None:
        """A refusal that will not lift during this Talk session (the day's or the month's
        allowance): spoken the first time, then shown on screen only, so repeated attempts
        create no further synthesis."""
        reason = result.get("reason")
        with contextlib.suppress(Exception):
            asyncio.ensure_future(
                _maybe_await(
                    self.publish_state(
                        {
                            "state": "muted" if self.muted else "listening",
                            "mode": self.mode,
                            "muted": self.muted,
                            "notice": result.get("text"),
                            "reason": reason,
                        }
                    )
                )
            )
        if reason in self._spoken_refusals:
            self.event("refusal", reason=reason, spoken=False)
            return None
        self._spoken_refusals.add(reason)
        self.event("refusal", reason=reason, spoken=True)
        return result.get("text")

    def _guard(self, result: dict) -> str | None:
        """C3: the frequency-limit refusal. Spoken once per restriction period; while it
        lasts, later refusals are shown on screen only, with the resume time."""
        now = self.wall()
        resume = _timestamp(result.get("resume_at"))
        screen = {"state": "muted" if self.muted else "listening", "mode": self.mode,
                  "muted": self.muted, "notice": GUARD_SCREEN,
                  "resume_at": result.get("resume_at"), "reason": "runaway_guard"}  # fmt: skip
        with contextlib.suppress(Exception):
            asyncio.ensure_future(_maybe_await(self.publish_state(screen)))
        if now < self.guard_quiet_until:
            self.event("guard", spoken=False)
            return None
        self.guard_quiet_until = resume if resume is not None else now + 60
        self.event("guard", spoken=True)
        return guard_notice(resume, now)

    async def on_playback_finished(self, speech: TurnSpeech, *, interrupted: bool,
                                   spoken_chars: int | None) -> None:  # fmt: skip
        """The transport finished (or cut off) a turn's audio: the timeline is logged and
        what was heard of the reply is recorded when it was not heard in full (D5)."""
        speech.playback = (bool(interrupted), spoken_chars)
        tl = speech.timeline
        if interrupted:
            tl.mark("playback_stopped")  # C5: the transport reported the cut-off
        tl.mark("playout_end")
        self.timelines.append(tl.measures())
        self.event("turn", interrupted=bool(interrupted), turn=getattr(speech, "turn", None),
                   spoken_chars=spoken_chars, **tl.measures())  # fmt: skip
        log_timeline(tl)
        if self.mode == "talk":
            await self._state("muted" if self.muted else "listening",
                              turn=speech.turn,
                              playback="interrupted" if interrupted else "done")  # fmt: skip
        await self._maybe_record(speech)

    async def _maybe_record(self, speech: TurnSpeech) -> None:
        """Once both the turn's result and its playback outcome are known (or the turn was
        superseded before anything of it was played), record an interruption notice for
        a completed reply that was not heard in full. Exactly once per turn."""
        out = speech.result
        if out is None or speech.recorded:
            return
        if speech.playback is None and (speech.yielded or (speech.live() and not speech.stopped)):
            return  # still playing, or the transport will report what was played
        speech.recorded = True
        if out.get("status") != "completed":
            return  # a failed or refused turn has no reply to mark
        reply = (out.get("text") or "").strip()
        interrupted, spoken = speech.playback or (True, 0)
        if interrupted:
            heard = speech.heard_reply_chars(spoken or 0)
        elif not speech.live() or speech.stopped:
            heard = speech.reply_chars  # what was released before speech stopped
        else:
            return  # played in full
        if heard >= len(reply):
            return
        text = UNSPOKEN_NOTICE if heard <= 0 else INTERRUPTED_NOTICE
        await self.bridge.record_notice(text, (heard_mark(heard),),
                                        fixture_id=out.get("fixture_id"))  # fmt: skip

    def stop_speaking(self, source: str = "owner_control") -> None:
        """The Stop control: silence the current reply only. The turn's analysis still
        finishes and its full reply is shown (cancelling speech is not cancelling work);
        what was heard is recorded when the transport reports the playback. ``source``
        (K1, diagnostics only): "owner_control" or "match_switch"."""
        cur = self.current
        self.event("stop_speaking", source=source, turn=getattr(cur, "turn", None),
                   audio_started=bool(cur.yielded) if cur is not None else None)  # fmt: skip
        if self.current is not None:
            self.current.stopped = True
            self.current.stop_cause = "owner"

    async def on_interrupt(self, at: float | None = None) -> None:
        """The owner started speaking over Lucy (the transport pauses playback itself).

        C3: this no longer supersedes the running turn by itself - it may be only an
        acknowledgement ("yeah"), after which Lucy carries on. The turn is superseded when
        the owner's words are admitted as a new turn (``respond``) or when the transport
        cuts the reply off (the end of ``respond``'s stream)."""
        self.event("interrupt", turn=getattr(self.current, "turn", None))
        if self.current is not None:
            self.current.timeline.mark("interrupt", at)
        self.last_interrupt_at = self.clock() if at is None else at
        self.barge_at = self.clock()


def _notice_code(notice: str | None) -> str | None:
    """A spoken notice as a code (the timeline never carries its words)."""
    if notice is None:
        return None
    return {CONFIRM_ON_SCREEN: "confirm_on_screen", CUT_SHORT: "cut_short",
            CORRECTED: "corrected"}.get(notice, "refusal_or_failure")  # fmt: skip


async def _maybe_await(x):
    if asyncio.iscoroutine(x):
        return await x
    return x


__all__ = [
    "ACK_GROUPS", "ACK_PHRASES", "Acknowledger", "CONFIRM_ON_SCREEN", "END",
    "INTERRUPTED_NOTICE", "STATES", "TurnSpeech", "TurnTimeline", "UNSPOKEN_NOTICE",
    "UtteranceGate", "VoiceController", "authorised_text", "covered_audio", "frame_seconds",
    "listening_stt",
    "log_timeline",
]  # fmt: skip
