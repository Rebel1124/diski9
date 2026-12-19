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
import re
import time
from collections.abc import AsyncIterable, AsyncIterator, Callable
from dataclasses import dataclass, field

from . import verbal
from .engine import heard_mark
from .exclusive import CONFIRM_TIMEOUT_S as CLAIM_CHECK_TIMEOUT_S
from .model import StreamSink
from .speech import SentenceStreamer, shape
from .utterance import addressed_to_lucy, classify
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
        # K2: segments are appended on the event loop; several delivery attempts may read
        # them from any position (``wait`` wakes them); ``done`` once the turn has ended
        self.done = False
        self._waiters: list[asyncio.Future] = []

    # ---- called from the engine thread
    def _push(self, seg: Segment) -> None:
        self.loop.call_soon_threadsafe(self._add, seg)

    def _add(self, seg: Segment) -> None:
        self.segments.append(seg)
        self.queue.put_nowait(seg)
        self.notify()

    def notify(self) -> None:
        """Wake every delivery attempt waiting on this turn (also the controller's own
        changes: a pause, a supersession, a terminal outcome)."""
        waiters, self._waiters = self._waiters, []
        for f in waiters:
            if not f.done():
                f.set_result(None)

    async def wait(self, timeout: float) -> None:
        fut = self.loop.create_future()
        self._waiters.append(fut)
        try:
            await asyncio.wait_for(fut, max(0.0, timeout))
        except TimeoutError:
            pass
        finally:
            with contextlib.suppress(ValueError):
                self._waiters.remove(fut)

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
        self.done = True
        self.queue.put_nowait(END)
        self.notify()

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
# Content-free marks. Names only; never text.
# C5 adds the engine's own span (dispatch to result) so model processing is separated from
# turn commitment and from synthesis/playback.
MARKS = ("speech_end", "turn_start", "engine_start", "engine_done", "ack_released",
         "reply_released", "first_audio", "reply_audio", "playout_end", "interrupt",
         "playback_stopped")  # fmt: skip

# WP-A: playback that ends this long after an interruption over audio was not stopped by
# it (Lucy carried on, e.g. an acknowledgement); the interruption measure stays null
INTERRUPT_STOP_WINDOW_S = 5.0

# CP9.8 WP-A: why a measure is null (closed list; timeline codes). A measure is never
# taken from another utterance's timestamps or from two different clocks.
NULL_REASONS = ("admitted_while_speaking", "stale_speech_end", "no_speech_end",
                "deferred_follow_up", "shared_delivery", "no_audio", "not_interrupted",
                "playback_not_stopped")  # fmt: skip


@dataclass
class TurnTimeline:
    """One turn's marks in two explicit clock domains (CP9.8 WP-A).

    ``clock`` is the process's own clock (monotonic in production): every duration between
    two marks this process took is measured on it. ``wall`` (``time.time``) is recorded
    beside each local mark only for correlation with timestamps that come from outside the
    process (LiveKit's speech end and interruption times, which are wall-clock); those
    external times are recorded with :meth:`mark_wall` and never mixed with ``clock``
    values. A gap uses ``clock`` when both marks have it, otherwise ``wall`` when both have
    it, otherwise it is unknown (None, with a reason in ``null_reasons``).

    ``mark(name, at)`` with an explicit ``at`` records ``at`` on the timeline's own clock
    (the pre-WP-A contract; tests drive it with a fake clock)."""

    clock: Callable[[], float] = time.monotonic
    marks: dict = field(default_factory=dict)  # name -> seconds on ``clock``
    kind: str = "ordinary"  # ordinary | analytical | research
    interrupted_previous_at: float | None = None  # wall-clock (WP-A)
    # C5: where the owner's speech end came from - "message_metrics" (LiveKit's turn
    # metrics), "vad_speech_end" (the VAD's backdated end of speech) or "state_change" (the
    # later user-state event: a proxy that includes VAD's silence period); WP-A adds
    # "after_commit" (the speech end of this utterance, reported after LiveKit had already
    # committed the turn) and "follow_up_addition" (a follow-up's last addition)
    speech_end_source: str = "message_metrics"
    wall: Callable[[], float] = time.time
    walls: dict = field(default_factory=dict)  # name -> wall-clock seconds
    null_reasons: dict = field(default_factory=dict)  # measure -> reason code
    follow_up: bool = False  # WP-A: a follow-up admitted by the controller, not by speech
    shared_with: int | None = None  # WP-A: combined delivery led by this question id
    first_audio_attempt: int | None = None  # WP-A: the attempt whose audio came first
    admitted_while_speaking: bool | None = None  # WP-A: LiveKit still reported speech
    detector: dict | None = None  # WP-A: the latest end-of-turn prediction before commit
    # WP-B B1: the speech-state gate (held before dispatch): seconds held, LiveKit
    # commits consolidated, outcome
    gate_hold_s: float | None = None
    gate_commits: int | None = None
    gate_outcome: str | None = None

    def mark(self, name: str, at: float | None = None) -> None:
        if name in MARKS and name not in self.marks and name not in self.walls:
            if at is None:
                self.marks[name] = self.clock()
                self.walls[name] = self.wall()
            else:
                self.marks[name] = at

    def mark_wall(self, name: str, at: float) -> None:
        """An external (wall-clock) time: LiveKit's speech end or interruption."""
        if name in MARKS and name not in self.marks and name not in self.walls:
            self.walls[name] = at

    def has(self, name: str) -> bool:
        return name in self.marks or name in self.walls

    def gap(self, a: str, b: str) -> float | None:
        m, w = self.marks, self.walls
        if a in m and b in m:
            return round(m[b] - m[a], 3)
        if a in w and b in w:
            return round(w[b] - w[a], 3)
        return None  # never across clock domains

    def late_speech_end(self, at: float) -> None:
        """This utterance's speech end, reported after LiveKit committed the turn."""
        if not self.has("speech_end"):
            self.walls["speech_end"] = at
            self.speech_end_source = "after_commit"

    def measures(self) -> dict:
        """The D2 measures this turn supports (seconds, 3 dp); None when unknown.

        Every name says what it actually measures (Stage B review, section 7). None is a
        browser-audible time: ``*_server_s`` come from the worker's LiveKit timestamps
        (owner speech end as the worker's voice detection saw it; the first audio frame
        the worker pushed to the room), and ``*_proxy_s`` from the release of text to
        synthesis. Browser playout is not measured here; audible latency is a Gate L1
        measurement, never inferred from these."""
        d: dict = {}
        why = dict(self.null_reasons)
        gap = self.gap
        after_commit = self.speech_end_source == "after_commit" and self.has("speech_end")
        # C5: each stage separately (server clocks; "proxy" = text release, not audio)
        if self.follow_up:
            d["commit_delay_server_s"] = None  # the controller deferred it (not detection)
            why["commit_delay_server_s"] = "deferred_follow_up"
            d["followup_deferral_s"] = gap("speech_end", "turn_start")
        elif after_commit:
            d["commit_delay_server_s"] = None
            why["commit_delay_server_s"] = "admitted_while_speaking"
        else:
            d["commit_delay_server_s"] = gap("speech_end", "turn_start")  # turn detection
        # WP-A: how long LiveKit's speech state ran on after it committed the turn (what a
        # speech-state gate would have held); None when it had already ended
        d["speech_end_after_commit_s"] = gap("turn_start", "speech_end") if after_commit \
            else None  # fmt: skip
        d["engine_s"] = gap("engine_start", "engine_done")  # model processing and tools
        d["first_audio_server_s"] = gap("speech_end", "first_audio")
        if self.shared_with is not None and not self.has("first_audio"):
            why["first_audio_server_s"] = "shared_delivery"
        if "reply_audio" in self.marks or "reply_audio" in self.walls:
            d["first_substantive_server_s"] = gap("speech_end", "reply_audio")
            d["first_substantive_release_proxy_s"] = None
        else:
            d["first_substantive_server_s"] = None
            d["first_substantive_release_proxy_s"] = gap("speech_end", "reply_released")
        d["playout_end_server_s"] = gap("speech_end", "playout_end")
        d["research_ack_s"] = None  # research by voice is Stage D
        d["interruption_server_s"] = gap("interrupt", "playback_stopped")
        if self.has("interrupt") and not self.has("playback_stopped"):
            why.setdefault("interruption_server_s", "playback_not_stopped")
        rel = self.walls.get("reply_released")
        if self.interrupted_previous_at is not None and rel is not None:
            d["interrupt_to_next_release_proxy_s"] = round(rel - self.interrupted_previous_at, 3)
        else:
            d["interrupt_to_next_release_proxy_s"] = None
        if not self.has("speech_end"):
            for k in ("commit_delay_server_s", "first_audio_server_s",
                      "first_substantive_server_s", "playout_end_server_s"):  # fmt: skip
                if d.get(k) is None and k not in why:
                    why[k] = self.null_reasons.get("speech_end", "no_speech_end")
        elif d["first_audio_server_s"] is None and "first_audio_server_s" not in why:
            why["first_audio_server_s"] = "no_audio"
        d["kind"] = self.kind
        d["speech_end_source"] = self.speech_end_source if self.has("speech_end") else None
        d["follow_up"] = self.follow_up
        d["shared_with"] = self.shared_with
        d["first_audio_attempt"] = self.first_audio_attempt
        d["admitted_while_speaking"] = self.admitted_while_speaking
        det = self.detector or {}
        d["eot_probability"] = det.get("probability")
        d["eot_threshold"] = det.get("threshold")
        d["eot_path"] = det.get("path")
        d["eot_age_s"] = det.get("age_s")
        d["gate_hold_s"] = self.gate_hold_s
        d["gate_commits"] = self.gate_commits
        d["gate_outcome"] = self.gate_outcome
        d["null_reasons"] = {k: v for k, v in sorted(why.items())
                             if k in d and d[k] is None} or None  # fmt: skip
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
CONFIRM_ON_SCREEN = "I can run that as a paid check if you confirm it on screen."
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


# --------------------------------------------------------------- K2 lifecycle
# The controller owns the owner's questions and their analytical outcome; the transport owns
# speech delivery (owner review, section 2). A cancelled delivery is not a cancelled question.
STILL_WORKING_S = 8.0  # "still working" shown while the engine genuinely runs
DELAY_NOTICE_S = 45.0  # one spoken notice while the engine still runs, nothing said yet
OWED_EXPIRY_S = 90.0  # an answer not yet started by then is no longer spoken
MAX_ATTEMPTS = 4  # delivery attempts per question, every vehicle counted
MAX_AUTO_RECOVERIES = 2  # of which started by the controller itself (``session.say``)
RECOVERY_QUIET_S = 3.0  # quiet needed before an automatic recovery (max endpointing)
# CP9.8 Stage D: quiet needed before a controller line (a read-back or an outcome), and
# the longer conversational pause before a background completion announcement
LINE_QUIET_S = 1.0
ANNOUNCE_QUIET_S = 3.0
LINE_WAIT_S = 10.0
FOLLOWUP_MAX_PARTS = 3
FOLLOWUP_MAX_CHARS = 600
# CP9.8 K3 fixed phrases (owner review of K2, s.3.2): Lucy's voice, truthful, no model call.
# "I'm here" takes the owner's preferred name occasionally (``_address``); every line says
# only what is established (working only while the engine runs; nothing promised back).
PRESENCE_WORKING = "I'm here, just working through that."
PRESENCE_READY = "I'm here."
PRESENCE_IDLE = "I'm here. What shall we look at?"
DELAY_NOTICE = "This one's taking me a little longer, but I'm still on it."
OVERFLOW_NOTICE = ("Hang on, I've got a few points from you already. Let me answer those "
                   "first. I haven't kept that last one, so ask me again after.")  # fmt: skip
FOLLOWUP_REFUSED = "Just bear in mind, I haven't factored your last point into that answer."
DELIVERY_UNKNOWN_NOTICE = ("Lucy's reply above may not have been spoken in full: the voice "
                           "connection didn't confirm it.")  # fmt: skip
EXHAUSTED_SCREEN = "I couldn't get that answer across properly, but you can read it in our chat."
EXHAUSTED_UNPUBLISHED = "I couldn't get that answer across properly."
EXPIRED_SCREEN = "That answer is in our chat; it's been a while, so I won't read it out now."
EXPIRED_UNPUBLISHED = "That one's timed out, so I won't read it out now."
# K2 closure C1: corrections; C3: "go on" with nothing valid owed (no paid turn)
CORRECTION_ACK = "Got it, I'll take that into account."
CORRECTION_OVERFLOW = (
    "That's quite a few changes at once, so I haven't taken that last one. Ask me again in "
    "one go once I've answered."
)
CORRECTED_REFUSED = "So I haven't answered your corrected question yet."
CORRECTED_NOTICE = ("Lucy didn't read this reply out: you corrected the question, so it is "
                    "based on the earlier assumption.")  # fmt: skip
# K2/K3 verification (C4 after publication): a correction of a question whose reply was
# already published with an actionable result. The notice is a Lucy-side turn in that
# match, so the existing newest-reply rule refuses that reply's cards at once (before any
# corrected answer exists), and Your View refuses a proposal a correction followed.
CORRECTED_MARK = "voice:corrected"
CORRECTION_WITHDRAWN = ("You corrected the question, so the suggestion with Lucy's earlier "
                        "reply no longer applies.")  # fmt: skip
# WP-C verification: a merge replaced a fragment whose reply was already published with an
# actionable result (completed but unheard): that suggestion belonged to the incomplete
# question, so it is withdrawn the same way (same mark and safeguards) before the combined
# question can start
MERGE_WITHDRAWN = ("You added to your question, so the suggestion with Lucy's earlier reply "
                   "no longer applies.")  # fmt: skip
ACTIONABLE_KEYS = ("card", "your_view", "confirm_on_screen")
# K6 readiness (C4): the withdrawal could not be recorded. The corrected question is not
# sent (nothing reserved or charged) and nothing claims the earlier suggestion is gone.
WITHDRAWAL_FAILED = ("I couldn't record your correction just now, so my earlier suggestion "
                     "may still show as available. Please don't use it, and say your "
                     "correction again in a moment.")  # fmt: skip
RESUME_EXPIRED = "That one's timed out, but we can come back to it if you'd like."
NOTHING_PENDING = "I've got nothing pending. What shall we look at next?"
# C4: a question that ended so before its result was published offers no actionable result
WITHHOLD_OUTCOMES = frozenset({"match_switched", "expired", "stopped", "superseded_by_owner",
                               "corrected_by_owner", "ended", "merged"})  # fmt: skip
PAUSED_SCREEN = {"stop": "Lucy has stopped. Say \"go on\" to hear the rest, or ask "
                         "something new.",
                 "wait": "Lucy is waiting. Say \"go on\" when you're ready, or say \"Lucy\" "
                         "and your question."}  # fmt: skip
# terminal question outcomes (closed list; also timeline codes). WP-B: "merged" - an
# addition before any of its reply was audible replaced it with one combined question
OUTCOMES = ("answered_spoken", "answered_partial", "answered_unspoken", "delivery_unknown",
            "superseded_by_owner", "refused", "failed", "expired", "delivery_exhausted",
            "match_switched", "stopped", "ended", "corrected_by_owner", "merged")  # fmt: skip

# --------------------------------------------------------------- WP-B (CP9.8)
# B1: the speech-state gate. A question LiveKit commits while it still reports the owner
# speaking (or within the margin after they stopped) is held, unpaid, and the owner's
# further words are consolidated into it. It is released once LiveKit reports the owner
# quiet for GATE_MARGIN_S (the margin restarts if they resume). Past GATE_HOLD_S it is
# never released while the owner is still speaking; it waits for a pause until
# GATE_CEILING_S without progress, then is set aside with a notice on screen (never
# dispatched mid-speech, never waited on for ever, never dropped silently). The ceiling
# counts from the last commit that added content, so a long question whose words keep
# being recognised is never cut off; it catches an admission that stopped progressing
# (owner never pausing, voice activity stuck). Initial calibration values.
PAUSED_IDLE_S = 120.0  # WP-B: Talk paused with Stop ends after this (normal idle unchanged)
GATE_MARGIN_S = 0.3
GATE_HOLD_S = 6.0
GATE_CEILING_S = 20.0
GATE_POLL_S = 0.05
RESIDUAL_MAX_S = 120.0  # safety bound on the residual suppression (state events missing)
GATE_ABANDONED = ("I couldn't find a pause to answer that, so I haven't started on it. "
                  "Ask me again when you're ready.")  # fmt: skip
GATE_DROPPED = "Lucy didn't get to your last question. Please ask it again."
# B2: bounded supersession. An addition before any of the answer is (or may be) audible
# replaces the question with one combined question, at most this often per chain; after
# that it becomes the existing follow-up. Calls already sent are charged as reported.
MAX_MERGES = 2
MESSAGE_MAX_CHARS = 2_000  # the existing per-message capacity (sessions.MAX_MESSAGE_CHARS)
MERGED_MARK = "voice:merged"  # an audit notice: the exchange before it was merged
MERGED_LOOKUP = "voice:merged_lookup:"  # + the merged fragment's lookup id
INFO_MARK = "notice:informational"  # WP-C: history.INFO_MARK (see there)
MERGED_NOTICE = "This part of the question was combined with what the owner said next."


def _words(text: str) -> str:
    """Comparison form for transcript consolidation (case, spacing and punctuation)."""
    return " ".join(re.findall(r"[\w']+", (text or "").casefold()))


def absorb(parts: list, text: str) -> tuple[list, str]:
    """B1/B2: consolidate one more recognised utterance into a question's parts.

    Returns (new parts, action): ``cumulative`` (the recogniser repeated the earlier words
    and extended them - the chain 7 pattern - so they replace, never duplicate),
    ``duplicate`` (nothing new), ``added`` or ``overflow`` (nothing kept: the existing
    limits - the first part up to 2,000 characters, at most three additions of at most
    600 characters together, the whole at most 2,000; never truncated)."""
    new = _words(text)
    if not new:
        return list(parts), "duplicate"
    whole = _words(" ".join(parts))
    if not parts:
        out, action = [text.strip()], "added"
    elif new == _words(parts[-1]) or whole.endswith(new):
        return list(parts), "duplicate"
    elif new.startswith(whole):
        out, action = [text.strip()], "cumulative"
    elif new.startswith(_words(parts[-1])):
        out, action = [*parts[:-1], text.strip()], "cumulative"
    else:
        out, action = [*parts, text.strip()], "added"
    adds = out[1:]
    if (len(out[0]) > MESSAGE_MAX_CHARS or len(adds) > FOLLOWUP_MAX_PARTS
            or sum(len(x) for x in adds) > FOLLOWUP_MAX_CHARS
            or len(" ".join(out)) > MESSAGE_MAX_CHARS):  # fmt: skip
        return list(parts), "overflow"
    return out, action


def _accepts(fn, name: str) -> bool:
    """Whether a transport callable takes ``name`` (older test doubles do not)."""
    import inspect

    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is p.VAR_KEYWORD for p in params.values())


def _same_context(a, b) -> bool:
    """Two context snapshots name the same match (or both none)."""
    if a is None or b is None:
        return a is None and b is None
    return (getattr(a, "state", None), getattr(a, "fixture_id", None)) == (
        getattr(b, "state", None), getattr(b, "fixture_id", None))  # fmt: skip


@dataclass(eq=False)
class Pending:
    """B1: a question held before any paid dispatch while the owner is still speaking."""

    parts: list
    kind: str  # the first utterance's class (turn | correction)
    snap: object
    started: float  # controller clock
    timeline: TurnTimeline | None
    commits: int = 1  # LiveKit commits consolidated into it
    released: asyncio.Event = field(default_factory=asyncio.Event)
    outcome: str | None = None  # released | abandoned | dropped
    route: tuple | None = None  # (vehicle, prefix) to deliver once released
    extended: bool = False  # the owner was still speaking at GATE_HOLD_S
    progress: float = 0.0  # controller clock of the last commit that added content
    task: asyncio.Task | None = None
    token: int = 0  # the newest waiting vehicle delivers; older ones end quietly
    offer_snap: dict | None = None  # Stage D: offers when the owner began this utterance


@dataclass(eq=False)
class Question:
    """One admitted question (or combined follow-up) and its analytical operation."""

    qid: int
    speech: TurnSpeech
    admitted_at: float
    kind: str = "ordinary"  # ordinary | follow_up | corrected
    fixture_id: int | None = None
    text: str = ""  # the owner's words (in memory only; never logged): C1 combines them
    correction_chars: int = 0  # owner words added by corrections (bounded, C1)
    last_delivery_end: float | None = None  # C3: end of the last legitimate delivery
    task: asyncio.Future | None = None
    superseded: bool = False
    outcome: str | None = None  # one of OUTCOMES once terminal
    heard: set = field(default_factory=set)  # segment indexes confirmed heard
    unknown: bool = False  # a delivery of it could not be confirmed either way
    released_all: object = None  # the attempt that released every segment, awaiting report
    attempts: int = 0
    recoveries: int = 0
    audible: bool = False  # a reply sentence of it was playing
    delay_noticed: bool = False
    still_working: bool = False
    recorded: bool = False
    withdrawn: bool = False  # its published actionable result was withdrawn (correction)
    attempt_list: list = field(default_factory=list)  # every attempt that carried it
    # WP-B: what is known about this question's audio. ``audible``: one of its reply
    # sentences was (or is) playing - its own onset, a confirmed or partly heard sentence.
    # ``audio_uncertain``: its reply text joined a delivery already playing something else
    # (LiveKit reports audio per handle, not per sentence), so it may be playing.
    audio_uncertain: bool = False
    partial: set = field(default_factory=set)  # reply segments cut part-way while playing
    parts: list = field(default_factory=list)  # the owner's utterances combined into it
    merges: int = 0  # B2: supersessions in its chain so far
    merged: bool = False  # B2: replaced by a combined question (audit only from then)
    # CP9.8 Stage D: the verbal offer this reply read back, and the read-back's segment
    readback_oid: str | None = None
    readback_idx: int | None = None

    @property
    def terminal(self) -> bool:
        return self.outcome is not None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def resume_index(self) -> int:
        """The first segment not confirmed heard: a sentence cut part-way is repeated
        (repetition over omission)."""
        i = 0
        while i in self.heard:
            i += 1
        return i

    def all_heard(self) -> bool:
        segs = self.speech.segments
        return self.speech.done and all(
            i in self.heard for i, s in enumerate(segs) if s.kind != "ack"
        )  # fmt: skip

    def heard_reply_chars(self) -> int:
        """Reply characters in the contiguous heard prefix (acknowledgements skipped)."""
        n = 0
        for i, seg in enumerate(self.speech.segments):
            if seg.kind == "ack" and i not in self.heard:
                continue
            if i not in self.heard:
                break
            n += len(seg.raw)
        return n


@dataclass(eq=False)
class Attempt:
    """One delivery vehicle: an utterance's ``llm_node`` stream or a ``session.say``."""

    aid: int
    vehicle: str  # reply | follow_on | recovery
    binding: object = None  # voice_binding.Binding, or None (no transport: offline tests)
    items: list = field(default_factory=list)  # (question | None, segment index | None, text)
    started: bool = False  # LiveKit was speaking while this attempt was current
    closed: bool = False
    completed: bool = False  # the stream ran to its end (not cancelled)
    reported: bool = False
    carried: list = field(default_factory=list)  # questions it set out to deliver
    refused: bool = False  # the synthesis gate refused part of it (nothing more is said)

    def questions(self) -> list:
        out: list = []
        for q, _, _ in self.items:
            if q is not None and q not in out:
                out.append(q)
        return out


@dataclass
class FollowUp:
    """At most one pending combined follow-up (review section 8)."""

    parts: list
    snap: object
    of: Question
    timelines: list = field(default_factory=list)  # WP-A: each addition's own timeline

    @property
    def chars(self) -> int:
        return sum(len(p) for p in self.parts)


class VoiceController:
    """One room's Talk state. ``bridge`` is the room's TextBridge; ``meter`` a
    :class:`~diski9.lucy.voice_budget.VoiceMeter`; the callables are the transport's.
    ``say_fn`` (set by the transport) starts a controller-initiated delivery and returns
    its :class:`~diski9.lucy.voice_binding.Binding`; without it, nothing is recovered
    automatically."""

    def __init__(self, *, bridge, meter, publish_state: Callable[[dict], object],
                 set_audio_input: Callable[[bool], object],
                 clock: Callable[[], float] = time.monotonic, idle_s: float = 600,
                 renew_check: Callable[[], bool] | None = None,
                 claim: Callable[[], object] | None = None,
                 event: Callable[..., None] | None = None, context=None,
                 wall: Callable[[], float] = time.time):  # fmt: skip
        self.bridge, self.meter = bridge, meter
        self.context = context  # C1: the room's selected-match context
        self.wall = wall
        self.barge_at: float | None = None
        self.user_speech_end: float | None = None  # wall-clock (LiveKit's)
        self.user_speech_end_source = "state_change"
        # WP-A: the start (wall-clock) of the owner's latest utterance, so a speech end is
        # only ever attributed to the utterance it ended, never to a later one
        self.user_speech_start: float | None = None
        self._awaiting_end: list = []  # timelines committed while the owner still spoke
        self.endpointing = None  # WP-A: the room's EndpointingProbe (worker), if any
        self.pending: Pending | None = None  # WP-B B1: a question held before dispatch
        self._gate_waiters = 0
        self.paused_at: float | None = None  # WP-B: when Stop paused Talk (controller clock)
        self.on_quiet: Callable[[], object] | None = None  # WP-E: e.g. apply new keyterms
        # WP-B: after a held question is set aside, the rest of that same utterance (what
        # LiveKit commits once the owner stops) is never sent as an incomplete question:
        # "speaking" until LiveKit reports quiet, then "quiet" until a new utterance starts
        self._residual: str | None = None
        self._residual_at = 0.0
        self._stopping: list = []  # WP-A: (timeline, clock) interrupted over audio
        self.guard_quiet_until = 0.0
        self._spoken_refusals: set = set()
        self._not_ready_spoken: set = set()
        self._event = event
        self.claim_fn = claim
        self.talk_claim = None
        if claim is not None:
            meter.exclusive = self.holds_claim
        self.publish_state, self.set_audio_input = publish_state, set_audio_input
        self.clock, self.idle_s = clock, idle_s
        self.renew_check = renew_check
        self.mode = "chat"
        self.muted = False
        self.gen = 0
        self.acks = Acknowledger()
        self.gate = UtteranceGate(clock=clock)
        self.last_activity = clock()
        self.last_interrupt_at: float | None = None  # wall-clock (WP-A)
        self.state = "off"
        self.detail = "off"
        self.timelines: list[dict] = []
        # K2
        self.questions: list[Question] = []  # admitted, newest last (terminal ones pruned)
        self.followup: FollowUp | None = None
        self.pause: str | None = None  # "stop" | "wait": no delivery until re-engagement
        self.attempt: Attempt | None = None  # the delivery vehicle now streaming
        self._aid = 0
        self.say_fn: Callable | None = None
        self.user_speaking = False
        self.user_quiet_since = clock()
        self.agent_speaking = False
        self._recovery: asyncio.Task | None = None
        self._last_published: tuple | None = None
        self._expired_unacknowledged = False  # C3: an answer expired since the last turn
        self._invalidation: asyncio.Future | None = None  # C4: ordered before the next turn
        self.owner_name: str | None = None  # K3: from the validated private profile only
        self._presence_count = 0
        # CP9.8 Stage D: verbal confirmation (offers, the spoken-at-start snapshot, relays)
        # and controller-spoken lines (read-backs, outcomes, completion announcements)
        self.offers = verbal.OfferBook(clock)
        self.announcements = verbal.Announcements(clock=clock)
        self._offer_snap: dict | None = None
        self._lines: list = []  # [(kind, text, key, on_result)]
        self._line_task: asyncio.Task | None = None
        self._relay_timers: dict = {}

    # ---------------------------------------------------------------- compatibility
    @property
    def current(self) -> TurnSpeech | None:
        """The newest question's speech (C4 captions and the K1 diagnostics)."""
        return self.questions[-1].speech if self.questions else None

    @property
    def superseded_upto(self) -> int:
        return max((q.qid for q in self.questions if q.superseded), default=0)

    def live_for(self, gen: int) -> Callable[[], bool]:
        q = self._question(gen)
        return (lambda: not q.superseded) if q is not None else (lambda: False)

    def _question(self, qid: int | None) -> Question | None:
        return next((q for q in self.questions if q.qid == qid), None)

    # ---------------------------------------------------------------- states
    async def _state(self, state: str, reason: str | None = None, **extra) -> None:
        self.state = state
        self.detail = extra.pop("detail", state)
        self.event("state", state=state, reason=reason, turn=extra.get("turn"),
                   detail=self.detail)  # fmt: skip
        out = {"state": state, "detail": self.detail, "mode": self.mode, "muted": self.muted,
               **extra}  # fmt: skip
        if reason:
            out |= {"reason": reason, "message": voice_message(reason)}
        self._last_published = (state, self.detail, None)
        await _maybe_await(self.publish_state(out))

    def _derive(self) -> tuple[str, str, dict]:
        """(page state, lifecycle detail, extras) from the actual lifecycle (review s.9)."""
        if self.mode != "talk":
            return "off", "off", {}
        if self.muted:
            return "muted", "muted", {}
        owed = [q for q in self.questions if not q.terminal]
        if self.pause is not None:
            extra = {"notice": PAUSED_SCREEN[self.pause]}
            return "listening", f"paused_{self.pause}", extra | (
                {"working": True} if any(q.running for q in owed) else {})  # fmt: skip
        a = self.attempt
        if self.pending is not None and not self.agent_speaking:
            # WP-E: the owner is mid-question (held, nothing started): one steady state
            return "listening", "holding", {}
        if self.agent_speaking or (
            a is not None and not a.closed and a.binding is None and a.items
        ):  # LiveKit is playing; offline (no transport reports): released = speaking
            return "speaking", "speaking", {}
        running = [q for q in owed if q.running and not q.superseded]
        if running:
            q = running[0]
            busy = "checking" if (q.speech.tools and not q.speech.reply_started) else "thinking"
            return busy, busy, ({"working": "still"} if q.still_working else {})
        if a is not None and not a.closed and any(q.speech.done for q in owed):
            return "thinking", "preparing_voice", {}  # synthesis/transport, not analysis
        return "listening", "listening", {}

    def _publish(self, **extra) -> None:
        """Publish the derived state when it changed (or when ``extra`` carries news)."""
        if self.mode != "talk" and not extra:
            return
        state, detail, more = self._derive()
        key = (state, detail, tuple(sorted(more.items())))
        if key == self._last_published and not extra:
            return
        self._last_published = key
        self.state, self.detail = state, detail
        self.event("state", state=state, reason=None, turn=extra.get("turn"), detail=detail)
        out = {"state": state, "detail": detail, "mode": self.mode, "muted": self.muted,
               **more, **extra}  # fmt: skip
        with contextlib.suppress(Exception):
            asyncio.ensure_future(_maybe_await(self.publish_state(out)))

    def event(self, name: str, /, **fields) -> None:
        """A content-free timeline event (never raises; names, numbers and codes only)."""
        if self._event is not None:
            with contextlib.suppress(Exception):  # diagnostics never affect Talk
                self._event(name, **fields)

    def holds_claim(self) -> bool:
        c = self.talk_claim
        if c is None:
            return False
        held = getattr(c, "held", None)
        return bool(held()) if held is not None else bool(c.alive())

    def _release_claim(self) -> None:
        c, self.talk_claim = self.talk_claim, None
        if c is not None:
            c.release()

    # ---------------------------------------------------------------- mode, mute
    async def set_mode(self, mode: str) -> bool:
        if mode == self.mode:
            return True
        if mode == "talk":
            if self.claim_fn is not None:
                self.talk_claim = await asyncio.to_thread(self.claim_fn)
                if self.talk_claim is None:
                    self.event("talk", state="refused", reason="voice_busy")
                    await self._state("paused", "voice_busy")
                    return False
            try:
                self.meter.start_listening()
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
        self._verbal_reset("talk_off")
        self.mode = "chat"
        self._end_all("ended", cause="talk_off")
        await _maybe_await(self.set_audio_input(False))
        self.meter.stop_listening()
        self._release_claim()
        await self._state("paused" if reason else "off", reason)

    async def stop(self, reason: str | None = None) -> None:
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
        """Every question so far is superseded by the owner (or Talk ended): no further
        dispatch for a running operation, no further speech, no actionable result."""
        for q in self.questions:
            if not q.superseded and not q.terminal:
                q.superseded = True
                q.speech.notify()
        self.event("supersede", upto=self.gen, cause=cause)

    def _end_all(self, outcome: str, *, cause: str) -> None:
        """Talk off, disconnection, shutdown: nothing further is delivered."""
        if self.pending is not None:
            self._gate_drop(self.pending, "talk_off")
        self.supersede(cause)
        for q in list(self.questions):
            self._terminal(q, outcome)
        self._drop_followup("talk_off")
        self.pause = None
        self.paused_at = None
        if self._recovery is not None:
            self._recovery.cancel()
            self._recovery = None

    # ---------------------------------------------------------------- periodic
    async def tick(self) -> None:
        if self.mode != "talk":
            return
        if self.renew_check is not None and not self.renew_check():
            await self._stop_talk("not_authorised")
            return
        if self.talk_claim is not None:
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
                await self._stop_talk("superseded")
                return
        if self.clock() - self.last_activity >= self.idle_s and not self._busy():
            await self._stop_talk("idle")
            return
        if (self.pause == "stop" and self.paused_at is not None
                and self.clock() - self.paused_at >= PAUSED_IDLE_S
                and not any(q.running for q in self.questions)):  # fmt: skip
            # WP-B: paused with Stop for two minutes: recognition stops (no metered
            # microphone), voice reservations settle, the page shows Talk switched off;
            # nothing reconnects by itself and the conversation is kept
            self.event("pause", kind="stop", action="expired", source="idle")
            await self._stop_talk("paused_idle")
            return
        self._timers()
        if self.meter.tick() == "stop_audio":
            await self._stop_talk(self.meter.stop_reason or "not_renewed")

    def _busy(self) -> bool:
        return any(q.running for q in self.questions) or (
            self.attempt is not None and not self.attempt.closed)  # fmt: skip

    def _timers(self) -> None:
        """Still working (8 s) and expiry (90 s) for answers no attempt is streaming."""
        now = self.clock()
        for q in list(self.questions):
            if q.terminal:
                continue
            age = now - q.admitted_at
            if q.running and age >= STILL_WORKING_S and not q.still_working:
                q.still_working = True
                self.event("lifecycle", turn=q.qid, step="still_working")
            if self._expired(q):
                self._expire(q)
        self._publish()

    def _streaming(self, q: Question) -> bool:
        a = self.attempt
        return a is not None and not a.closed and any(x is q for x, _, _ in a.items[-1:])

    def _published(self, q: Question) -> bool:
        """The reply's text reached the conversation (the bridge publishes before the
        result is known here), so the chat really holds it."""
        return (getattr(q.speech, "result", None) or {}).get("status") == "completed"

    def _address(self, line: str) -> str:
        """K3: the owner's preferred name (validated private profile) on every other
        "I'm here" line - occasional and natural, never every time; none without one."""
        self._presence_count += 1
        name = self.owner_name
        if not name or self._presence_count % 2 == 0 or not line.startswith("I'm here"):
            return line
        return line.replace("I'm here", f"I'm here, {name}", 1)

    def _expired(self, q: Question) -> bool:
        """C3: 90 s from the later of admission and the end of the last legitimate
        delivery attempt (one that voiced part of this answer and was confirmed played);
        before any, it is the preparation deadline (90 s from admission)."""
        ref = max(q.admitted_at, q.last_delivery_end or q.admitted_at)
        return self.clock() - ref >= OWED_EXPIRY_S and not self._streaming(q)

    def _expire(self, q: Question) -> None:
        self._expired_unacknowledged = True
        self._terminal(q, "expired")
        self._publish(notice=EXPIRED_SCREEN if self._published(q) else EXPIRED_UNPUBLISHED,
                      turn=q.qid, playback="interrupted")  # fmt: skip
        if self.followup is not None and self.followup.of is q:
            self._drop_followup("expired")

    # ---------------------------------------------------------------- one utterance
    async def respond(self, text: str, *, segment_id: str | None = None,
                      timeline: TurnTimeline | None = None,
                      binding=None) -> AsyncIterator[str]:  # fmt: skip
        """One recognised utterance (the worker's ``llm_node``). Its stream is a delivery
        vehicle: it may carry a new answer, an answer still owed from earlier, or a short
        fixed reply; LiveKit cancelling it never cancels the question behind it."""
        words = len((text or "").split())  # a count only; never the words
        if self.mode != "talk":
            self.event("admission", outcome="not_talk", words=words, segment=segment_id)
            return
        duplicate = not self.gate.admit(text, segment_id)
        if duplicate and not words:
            self.event("admission", outcome="empty", words=0, segment=segment_id)
            return
        self.last_activity = self.clock()
        overlapped = self.barge_at is not None and \
            self.clock() - self.barge_at <= BARGE_WINDOW_S  # fmt: skip
        self.barge_at = None
        kind = "duplicate" if duplicate else classify(text)
        # Stage D: a confirmation, cancellation or research request phrase is never a
        # filler, a presence check or a resumption (it is judged below, once complete)
        vm = verbal.match(text) if not duplicate else verbal.Match("none")
        if vm.verdict != "none" and kind in ("ack", "continue", "presence"):
            kind = "turn"
        await self._settle_reports()
        head = self._head()

        def admit_event(outcome: str, **more) -> None:
            self.event("admission", outcome=outcome, words=words, overlapped=overlapped,
                       segment=segment_id, turn=getattr(head, "qid", None), **more)  # fmt: skip

        # ---- pauses (review s.6)
        if kind in ("stop", "wait"):
            admit_event(kind)
            self.event("utterance", kind=kind, turn=getattr(head, "qid", None))
            self._pause_now(kind, source="phrase")
            return
        if self.pause == "wait" and kind not in ("continue", "presence") and \
                vm.verdict not in ("confirm", "cancel", "request") and \
                not addressed_to_lucy(text):  # fmt: skip
            admit_event("ignored_while_paused")  # not for Lucy: no paid turn, no resumption
            return
        if kind == "continue" and head is None:
            # C3: nothing valid is owed. The pause ends (deliberate re-engagement), nothing
            # is revived and no analysis starts: one short truthful line
            admit_event("resume_nothing")
            self._resume("continue")
            line = RESUME_EXPIRED if self._expired_unacknowledged else NOTHING_PENDING
            self._expired_unacknowledged = False
            async with contextlib.aclosing(
                self._deliver(self._new_attempt("follow_on", binding), prefix=line, owed=False)
            ) as stream:
                async for c in stream:
                    yield c
            return
        if kind == "continue" and (self.pause is not None or head is not None):
            admit_event("resume")
            self._resume("continue")
            async with contextlib.aclosing(
                self._deliver(self._new_attempt("follow_on", binding))
            ) as stream:
                async for c in stream:
                    yield c
            return
        if self.pending is not None and kind in ("ack", "duplicate", "presence"):
            # WP-B: the owner is mid-question (held, unpaid): a filler word or repeat is
            # not part of it and starts nothing; a presence check gets a short reply
            admit_event("held_ignored" if kind != "presence" else "presence")
            if kind == "presence":
                async with contextlib.aclosing(self._deliver(
                        self._new_attempt("follow_on", binding),
                        prefix=self._address(PRESENCE_READY), owed=False)) as stream:  # fmt: skip
                    async for c in stream:
                        yield c
            return
        if kind in ("ack", "duplicate"):
            if head is not None or overlapped or self.pause is not None:
                admit_event("ack" if kind == "ack" else "duplicate")
                self.event("utterance", kind="ack", turn=getattr(head, "qid", None))
                if self.pause is None and head is not None:  # deliver what is owed
                    async with contextlib.aclosing(
                        self._deliver(self._new_attempt("follow_on", binding))
                    ) as stream:
                        async for c in stream:
                            yield c
                else:
                    self._publish()
                return
            if kind == "duplicate":
                admit_event("duplicate")
                return
        if kind == "presence":
            admit_event("presence")
            if self.pause is not None or head is None:
                prefix = self._address(
                    PRESENCE_IDLE if head is None and self.pause is None else PRESENCE_READY
                )
                async with contextlib.aclosing(
                    self._deliver(
                        self._new_attempt("follow_on", binding), prefix=prefix, owed=False
                    )
                ) as stream:
                    async for c in stream:
                        yield c
                return
            prefix = self._address(PRESENCE_READY if head.speech.done else PRESENCE_WORKING)
            async with contextlib.aclosing(
                self._deliver(self._new_attempt("follow_on", binding), prefix=prefix)
            ) as stream:
                async for c in stream:
                    yield c
            return

        # ---- substantive speech
        snap = None
        if self.context is not None:  # C1
            snap = await self.context.settled()
            if not snap.admitted:
                admit_event("context_not_ready")
                self.event("context", state=snap.state)
                from .talk_context import NOT_READY

                note = NOT_READY.get(snap.state, NOT_READY["unset"])
                self._publish(notice=note, context=snap.state)
                key = (snap.state, snap.seq)
                if key not in self._not_ready_spoken:
                    self._not_ready_spoken.add(key)
                    spoken = shape(note)
                    if spoken:
                        yield spoken + " "
                return
        if vm.verdict != "none" and self.pending is None and not self._gate_needed():
            # Stage D: a complete utterance, the owner has stopped speaking and nothing is
            # held: judged deterministically (never sent to the model when it is handled)
            line = self._verbal(vm, text, snap, self._offer_snap)
            if line is not None:
                admit_event("verbal")
                spoken = shape(line) if line else ""
                if spoken:
                    async with contextlib.aclosing(self._deliver(
                            self._new_attempt("follow_on", binding), prefix=line,
                            owed=False)) as stream:  # fmt: skip
                        async for c in stream:
                            yield c
                return
        if self.pause is not None:
            # deliberate re-engagement with something new: the retained answer is not
            # played (review s.6.2); it stays on screen with what was heard recorded
            admit_event("reengaged")
            self._release_retained()
            self._resume("reengaged")
            head = None
        if kind == "correction":
            self._withdraw_published(head, snap)
        # ---- WP-B B1: consolidate before any paid dispatch
        if self._residual is not None and self.clock() - self._residual_at < RESIDUAL_MAX_S:
            # the rest of a question set aside at the ceiling (the owner was told): never
            # an incomplete paid question of its own
            admit_event("residual_dropped")
            self.event("gate", phase="residual", commits=1, parts=1, chars=len(text))
            return
        self._residual = None
        p = self.pending
        if p is not None and not _same_context(p.snap, snap):
            self._gate_drop(p, "context_changed")
            p = None
        if p is not None:
            if kind == "change":  # a change of intention replaces what was held
                p.parts, action, p.kind = [text.strip()], "replaced", "change"
            else:
                parts, action = absorb(p.parts, text)
                if action == "overflow":
                    self._publish(notice=OVERFLOW_NOTICE)
                else:
                    p.parts = parts
            p.commits += 1
            if action in ("added", "cumulative", "replaced"):
                p.progress = self.clock()  # still progressing: the ceiling starts again
            if timeline is not None:
                p.timeline = timeline
            admit_event(f"held_{action}")
            self.event("gate", phase="consolidated", action=action, commits=p.commits,
                       parts=len(p.parts), chars=len(" ".join(p.parts)))  # fmt: skip
            async with contextlib.aclosing(self._await_gate(p, binding)) as stream:
                async for c in stream:
                    yield c
            return
        if self._gate_needed():
            first, action = absorb([], text)
            if action == "overflow":  # over the per-message capacity: refused, said
                admit_event("overflow")
                first = [text.strip()]
            p = Pending(first, kind if kind in ("correction", "change") else "turn", snap,
                        self.clock(), timeline, progress=self.clock(),
                        offer_snap=self._offer_snap)  # fmt: skip
            self.pending = p
            p.task = asyncio.ensure_future(self._gate_run(p))
            self._publish()  # WP-E: "still listening" (one transition, not a flicker)
            admit_event("held", while_speaking=bool(self.user_speaking))
            self.event("gate", phase="hold", speaking=bool(self.user_speaking), commits=1,
                       parts=1, chars=len(text))  # fmt: skip
            async with contextlib.aclosing(self._await_gate(p, binding)) as stream:
                async for c in stream:
                    yield c
            return
        vehicle, prefix, outcome = self._route(text, kind, snap, timeline, head)
        admit_event(outcome, previous_running=any(x.running for x in self.questions[:-1]))
        async with contextlib.aclosing(
            self._deliver(self._new_attempt(vehicle, binding), prefix=prefix)
        ) as stream:
            async for c in stream:
                yield c

    # ---------------------------------------------------------------- WP-B routing
    def _route(self, text: str, kind: str, snap, timeline, head) -> tuple:
        """Where one (consolidated) utterance goes: a correction, a change of intention,
        a merge into the question still owed (B2), the follow-up, a barge-in or a new
        question. Returns (vehicle, spoken prefix, admission outcome)."""
        if kind == "correction" and head is not None:
            q = self._correct(head, text, snap, timeline)
            if q is None:
                return "follow_on", CORRECTION_OVERFLOW, "correction_overflow"
            return "reply", CORRECTION_ACK, "correction"
        if kind == "change" and head is not None:
            self.supersede("change_of_intention")
            for q in self._owed():
                self._terminal(q, "superseded_by_owner")
            self._drop_followup("change_of_intention")
            head = None
        if head is not None and not head.superseded and not self._audio_started(head):
            # before any of the answer is (or may be) audible: one combined question (B2,
            # bounded); past the bound, the existing combined follow-up after the answer
            merged = self._merge(head, text, snap, timeline)
            if merged is not None:
                return merged
            outcome = self._add_followup(text, snap, head, timeline)
            return "follow_on", (OVERFLOW_NOTICE if outcome == "overflow" else None), outcome
        if head is not None:
            # a barge-in once the answer was being heard: the existing policy (D7) - the
            # new question replaces the rest of that answer
            self.supersede("barge_in")
            self._terminal(head, "answered_partial")
            self._drop_followup("barge_in")
        q = self._admit(text, snap, timeline=timeline, kind="ordinary")
        q.parts = [text.strip()]
        return "reply", None, "admitted"

    @staticmethod
    def _audio_started(q: Question) -> bool:
        """B2: a reply sentence of ``q`` is, or may be, audible (uncertainty counts as
        started: a merge is never decided on an invented attribution)."""
        return bool(q.audible or q.audio_uncertain or q.partial)

    def _merge(self, head: Question, text: str, snap, timeline) -> tuple | None:
        """B2: replace ``head`` (nothing of its reply audible) with one combined question.
        Calls already sent for ``head`` finish and are charged as reported; nothing more
        is dispatched for it. None: the bound is reached or the match differs (then the
        existing follow-up applies)."""
        if head.merges >= MAX_MERGES or head.kind == "follow_up":
            self.event("merge", action="capped", of=head.qid, merges=head.merges)
            return None
        if snap is not None and getattr(snap, "fixture_id", None) != head.fixture_id:
            return None
        parts, action = absorb(head.parts or [head.text], text)
        if action == "duplicate":
            self.event("merge", action="duplicate", of=head.qid, merges=head.merges)
            return "follow_on", None, "duplicate"
        if action == "overflow":
            self.event("merge", action="overflow", of=head.qid, merges=head.merges)
            self._publish(notice=OVERFLOW_NOTICE)
            return "follow_on", OVERFLOW_NOTICE, "overflow"
        running = head.running
        # WP-C verification: an actionable result the fragment already published (its
        # reply completed before the owner went on) is withdrawn by an invalidating notice,
        # recorded before the combined question is dispatched (``_admit`` waits for it).
        # The merged audit notice itself stays informational
        self._withdraw_published(head, snap, notice=MERGE_WITHDRAWN)
        head.merged = True
        if not head.superseded:
            head.superseded = True  # this question only: nothing further is dispatched
            head.speech.notify()
            self.event("supersede", upto=head.qid, cause="merge")
        self._terminal(head, "merged")
        q = self._admit(" ".join(parts), snap, timeline=timeline, kind="merged")
        q.parts, q.merges = parts, head.merges + 1
        q.correction_chars = head.correction_chars
        f = self.followup
        if f is not None and f.of is head:
            f.of = q
        self.event("merge", action=action, of=head.qid, turn=q.qid, merges=q.merges,
                   running=running)  # fmt: skip
        return "reply", None, "merged"

    # ---------------------------------------------------------------- WP-B B1 gate
    def _gate_needed(self) -> bool:
        """LiveKit committed the turn while it still reports the owner speaking. A turn
        committed after they stopped (a clean question) is never held: the margin applies
        only to a held question's release."""
        return bool(self.user_speaking)

    async def _await_gate(self, p: Pending, binding) -> AsyncIterator[str]:
        """The newest vehicle waiting on a held question delivers it once released; an
        older one (LiveKit moved on) ends without speaking."""
        p.token += 1
        me = p.token
        self._gate_waiters += 1
        try:
            await p.released.wait()
        finally:
            self._gate_waiters -= 1
        if p.outcome != "released" or p.route is None or me != p.token:
            return
        vehicle, prefix = p.route
        if vehicle == "verbal":  # Stage D: a fixed line only (nothing owed is delivered)
            if not prefix:
                return
            vehicle, owed = "follow_on", False
        else:
            owed = True
        async with contextlib.aclosing(
            self._deliver(self._new_attempt(vehicle, binding), prefix=prefix, owed=owed)
        ) as stream:
            async for c in stream:
                yield c

    async def _gate_run(self, p: Pending) -> None:
        """Release, extend or set aside the held question (stale timers end quietly)."""
        try:
            while p.outcome is None and self.pending is p:
                await asyncio.sleep(GATE_POLL_S)
                if self.pending is not p or p.outcome is not None:
                    return
                if self.mode != "talk":
                    self._gate_drop(p, "talk_off")
                    return
                held = self.clock() - p.started
                if self.user_speaking:
                    if self.clock() - p.progress >= GATE_CEILING_S:
                        self._gate_abandon(p)
                        return
                    if held >= GATE_HOLD_S and not p.extended:
                        p.extended = True  # never dispatched while the owner still speaks
                        self.event("gate", phase="extended", commits=p.commits,
                                   parts=len(p.parts), held_s=round(held, 3))  # fmt: skip
                    continue
                if self.clock() - self.user_quiet_since >= GATE_MARGIN_S:
                    self._gate_release(p)
                    return
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - never lose the question silently
            log.warning("lucy voice: the speech-state gate failed; question released")
            if self.pending is p and p.outcome is None:
                self._gate_release(p)

    def _gate_release(self, p: Pending) -> None:
        if self.pending is p:
            self.pending = None
        held = round(self.clock() - p.started, 3)
        p.outcome = "released"
        tl = p.timeline or TurnTimeline(clock=self.clock, wall=self.wall)
        tl.gate_hold_s, tl.gate_commits, tl.gate_outcome = held, p.commits, "released"
        text = " ".join(p.parts)
        head = self._head()
        vm = verbal.match(text)
        line = self._verbal(vm, text, p.snap, p.offer_snap) if vm.verdict != "none" else None
        if line is not None:  # Stage D: the complete, consolidated utterance was judged
            p.route = ("verbal", line)
            self.event("gate", phase="released", outcome="verbal", commits=p.commits,
                       parts=len(p.parts), chars=len(text), held_s=held,
                       extended=p.extended)  # fmt: skip
            p.released.set()
            self._publish()
            return
        vehicle, prefix, outcome = self._route(text, p.kind, p.snap, tl, head)
        p.route = (vehicle, prefix)
        self.event("gate", phase="released", outcome=outcome, commits=p.commits,
                   parts=len(p.parts), chars=len(text), held_s=held,
                   extended=p.extended)  # fmt: skip
        p.released.set()
        if self._gate_waiters == 0:
            self._maybe_recover()  # no vehicle left (LiveKit moved on): delivered when quiet
        self._publish()

    def _gate_abandon(self, p: Pending) -> None:
        if self.pending is p:
            self.pending = None
        p.outcome = "abandoned"
        self._residual, self._residual_at = "speaking", self.clock()
        self.event("gate", phase="abandoned", commits=p.commits, parts=len(p.parts),
                   held_s=round(self.clock() - p.started, 3))  # fmt: skip
        self._publish(notice=GATE_ABANDONED)
        p.released.set()

    def _gate_drop(self, p: Pending, reason: str) -> None:
        """Talk ended, the match changed or the owner left: nothing is dispatched."""
        if self.pending is p:
            self.pending = None
        if p.outcome is not None:
            return
        p.outcome = "dropped"
        if p.task is not None and not p.task.done() and p.task is not asyncio.current_task():
            p.task.cancel()
        self.event("gate", phase="dropped", reason=reason, commits=p.commits,
                   parts=len(p.parts))  # fmt: skip
        if reason not in ("talk_off",):
            self._publish(notice=GATE_DROPPED)
        p.released.set()

    def _withdraw_published(self, head: Question | None, snap,
                            notice: str = CORRECTION_WITHDRAWN) -> None:  # fmt: skip
        for o in self.offers.end("reassessment", reason="withdrawn"):  # Stage D
            self.event("verbal", phase="ended", kind=o.kind, reason="withdrawn")
        self._withdraw_published_inner(head, snap, notice)

    def _withdraw_published_inner(self, head: Question | None, snap,
                                  notice: str = CORRECTION_WITHDRAWN) -> None:  # fmt: skip
        """C4 after publication: the corrected question (the owed one, else the most recent)
        already published an actionable result in this match. A notice is recorded in that
        match before the corrected turn can start (``_admit`` waits for it), so a card from
        that reply is refused by the newest-reply rule and a Your View proposal from it by
        the correction check on Apply, while no replacement reply exists yet. Nothing
        already applied is touched; other matches and later replies are unaffected."""
        marks = getattr(self.bridge, "_actionable", None)
        marks = marks if isinstance(marks, dict) else {}
        target = head
        if head is not None:  # the owed question being corrected
            out = getattr(head.speech, "result", None) or {}
            if head.withdrawn or out.get("status") != "completed" or out.get("withheld") \
                    or not any(out.get(k) for k in ACTIONABLE_KEYS):  # fmt: skip
                return
            fid = out.get("fixture_id")
            if fid is None or (snap is not None and getattr(snap, "fixture_id", fid) != fid):
                return  # a correction on another match does not concern this reply
            head.withdrawn = True
        else:
            # K4 closure (cross-mode parity): nothing spoken is owed, so the correction
            # concerns the latest reply published in this match in this room - typed or
            # spoken - as the bridge recorded it; another match's results are never touched
            fid = getattr(snap, "fixture_id", None) if snap is not None else None
            if fid is None or not marks.get(fid):
                return
            target = next((q for q in reversed(self.questions)
                           if (getattr(q.speech, "result", None) or {}).get("fixture_id") == fid),
                          None)  # fmt: skip
            if target is not None:
                target.withdrawn = True
        marks[fid] = False  # withdrawn once, whichever mode published or corrects it
        prev = self._invalidation

        async def record() -> bool:
            if prev is not None:
                with contextlib.suppress(Exception):
                    await prev
            try:
                ok = await self.bridge.record_notice(notice, (CORRECTED_MARK,),
                                                     fixture_id=fid, required=True)  # fmt: skip
            except Exception:  # noqa: BLE001 - not recorded: the turn below is not sent
                ok = False
            self.event("lifecycle", turn=getattr(target, "qid", 0),
                       step="actionable_withdrawn" if ok else "withdrawal_failed")  # fmt: skip
            return bool(ok)

        self._invalidation = asyncio.ensure_future(record())

    def _correct(self, head: Question, text: str, snap, timeline) -> Question | None:
        """C1: a material correction or revised assumption to ``head``. The outdated answer
        is never spoken: a running operation is superseded (no further dispatch, no
        actionable result, what it used settles); a completed one keeps its saved record,
        marked as answered under the earlier assumption. One ordinary combined turn
        (original question + correction, the owner's own words) replaces it, with its own
        reservation and every guard. Pending additions move to the corrected question.
        Corrections to one question are bounded (600 characters)."""
        extra = head.correction_chars + len(text)
        if extra > FOLLOWUP_MAX_CHARS:
            self.event("followup", action="overflow", parts=0, chars=extra, of=head.qid)
            self._publish(notice=CORRECTION_OVERFLOW)
            return None
        audible = head.audible
        if head.running and not head.superseded:
            head.superseded = True  # this question only: others keep running
            head.speech.notify()
            self.event("supersede", upto=head.qid, cause="correction")
        self._terminal(head, "answered_partial" if audible else "corrected_by_owner")
        q = self._admit(f"{head.text} {text}".strip(), snap, timeline=timeline,
                        kind="corrected")  # fmt: skip
        q.correction_chars = extra
        f = self.followup
        if f is not None and f.of is head:
            f.of = q  # the additions already accepted stay, now after the corrected answer
            self.event("followup", action="kept", parts=len(f.parts), chars=f.chars,
                       of=q.qid)  # fmt: skip
        return q

    async def _settle_reports(self, timeout: float = 0.5) -> None:
        """LiveKit reports a cut-off handle as it starts the next one; wait briefly for an
        outstanding report so an utterance is judged on what was actually heard."""
        for _ in range(int(timeout / 0.02)):
            pending = [
                a
                for q in self._owed()
                for a in q.attempt_list
                if a.closed and getattr(a.binding, "bound", False) and not a.reported
            ]
            if not pending:
                return
            await asyncio.sleep(0.02)

    # ---------------------------------------------------------------- questions
    def _owed(self) -> list[Question]:
        return [q for q in self.questions if not q.terminal]

    def _head(self) -> Question | None:
        """The oldest question still owed (not superseded)."""
        return next((q for q in self._owed() if not q.superseded), None)

    def _own_speech_end(self, tl: TurnTimeline) -> None:
        """WP-A: this utterance's own speech end, or an honest null with a reason.

        LiveKit's turn metrics carry it when valid (the SDK itself drops a stale anchor).
        Otherwise the controller's latest speech end is used only if it ended *this*
        utterance: the owner is not speaking now and it follows the latest speech start.
        A turn committed while LiveKit still reports speech gets its speech end later
        (:meth:`note_speech_end`), labelled ``after_commit``."""
        if tl.has("speech_end"):
            return
        now = tl.walls.get("turn_start", self.wall())
        tl.admitted_while_speaking = bool(self.user_speaking)
        if self.user_speaking:
            tl.null_reasons["speech_end"] = "admitted_while_speaking"
            self._awaiting_end.append(tl)
            return
        end, start = self.user_speech_end, self.user_speech_start
        if end is None:
            tl.null_reasons["speech_end"] = "no_speech_end"
        elif (start is not None and end < start) or end > now:
            tl.null_reasons["speech_end"] = "stale_speech_end"
        else:
            tl.mark_wall("speech_end", end)
            tl.speech_end_source = self.user_speech_end_source

    def note_speech_start(self, at: float | None) -> None:
        """LiveKit reported the owner starting to speak (wall-clock)."""
        self.user_speech_start = at if at is not None else self.wall()
        # Stage D: a spoken confirmation binds to the offer shown when it began
        self._offer_snap = self.offers.snapshot()

    def note_speech_end(self, at: float | None, source: str) -> None:
        """LiveKit reported the owner's speech ending (wall-clock). Turns it had already
        committed while the owner spoke get this as their own (late) speech end."""
        self.user_speech_end = at if at is not None else self.wall()
        self.user_speech_end_source = source
        waiting, self._awaiting_end = self._awaiting_end, []
        for tl in waiting:
            tl.late_speech_end(self.user_speech_end)
            self.event("endpointing", phase="speech_end_after_commit",
                       lag_s=tl.measures().get("speech_end_after_commit_s"))  # fmt: skip

    def _admit(self, text: str, snap, *, timeline=None, kind: str = "ordinary",
               followup: FollowUp | None = None) -> Question:  # fmt: skip
        self.gen += 1
        gen = self.gen
        tl = timeline or TurnTimeline(clock=self.clock, wall=self.wall)
        tl.interrupted_previous_at, self.last_interrupt_at = self.last_interrupt_at, None
        tl.mark("turn_start")
        if followup is not None:
            # WP-A: a follow-up is admitted by the controller once the earlier answer is
            # settled; its owner speech end is its last addition's own (never a later one)
            tl.follow_up = True
            ends = [t.walls.get("speech_end") for t in followup.timelines]
            ends = [e for e in ends if e is not None]
            if ends:
                tl.mark_wall("speech_end", max(ends))
                tl.speech_end_source = "follow_up_addition"
            else:
                tl.null_reasons["speech_end"] = "no_speech_end"
        else:
            self._own_speech_end(tl)
        if self.endpointing is not None and followup is None:
            with contextlib.suppress(Exception):  # diagnostics never affect Talk
                tl.detector = self.endpointing.take(self.clock())
        q = Question(qid=gen, speech=None, admitted_at=self.clock(), kind=kind,  # type: ignore[arg-type]
                     fixture_id=getattr(snap, "fixture_id", None), text=text)  # fmt: skip
        self._expired_unacknowledged = False
        speech = TurnSpeech(asyncio.get_running_loop(), lambda: not q.superseded, self.acks, tl)
        speech.turn = gen
        q.speech = speech
        keep = [x for x in self.questions if not x.terminal]
        done = [x for x in self.questions if x.terminal][-(16 - len(keep)) :]
        self.questions = [x for x in self.questions if x in keep or x in done] + [q]
        self.event("question", turn=gen, phase="admitted", kind=kind,
                   fixture=getattr(snap, "fixture_id", None),
                   while_speaking=tl.admitted_while_speaking)  # fmt: skip
        extra = {"context": snap, "turn": gen} if self.context is not None else {}
        tl.mark("engine_start")
        first, self._invalidation = self._invalidation, None

        async def dispatch():
            if first is not None:  # C4: the withdrawal is recorded before this turn starts
                try:
                    withdrawn = await first
                except Exception:  # noqa: BLE001
                    withdrawn = False
                if not withdrawn:
                    # K6 readiness: never proceed as though the earlier suggestion were gone
                    out = {"status": "refused", "reason": "withdrawal_failed",
                           "text": WITHDRAWAL_FAILED, "channel": "voice"}  # fmt: skip
                    from .worker import REPLY_TOPIC

                    with contextlib.suppress(Exception):
                        await self.bridge.send(json.dumps(out), REPLY_TOPIC)
                    return out
            return await self.bridge.on_voice(
                text,
                sink=speech,
                superseded=lambda: q.superseded,
                withhold=lambda: q.outcome in WITHHOLD_OUTCOMES,
                **extra,
                **({"merged": lambda: q.merged} if _accepts(self.bridge.on_voice, "merged")
                   else {}),
            )  # fmt: skip

        q.task = asyncio.ensure_future(dispatch())
        q.task.add_done_callback(lambda f: self._turn_done(f, q))
        self._publish()
        return q

    def _add_followup(self, text: str, snap, head: Question,
                      timeline: TurnTimeline | None = None) -> str:  # fmt: skip
        if timeline is not None:  # WP-A: the addition's own speech end (or a late one)
            self._own_speech_end(timeline)
        f = self.followup
        if f is None:
            if len(text) > FOLLOWUP_MAX_CHARS:
                self.event("followup", action="overflow", parts=0, chars=len(text),
                           of=head.qid)  # fmt: skip
                self._publish(notice=OVERFLOW_NOTICE)
                return "overflow"
            self.followup = FollowUp([text], snap, head,
                                     [timeline] if timeline is not None else [])  # fmt: skip
            self.event("followup", action="added", parts=1, chars=len(text), of=head.qid)
            return "addition"
        if len(f.parts) >= FOLLOWUP_MAX_PARTS or f.chars + len(text) > FOLLOWUP_MAX_CHARS:
            self.event("followup", action="overflow", parts=len(f.parts), chars=f.chars,
                       of=f.of.qid)  # fmt: skip
            self._publish(notice=OVERFLOW_NOTICE)
            return "overflow"
        f.parts.append(text)
        f.snap = snap or f.snap
        if timeline is not None:
            f.timelines.append(timeline)
        self.event("followup", action="added", parts=len(f.parts), chars=f.chars, of=f.of.qid)
        return "addition"

    def _drop_followup(self, reason: str) -> None:
        f, self.followup = self.followup, None
        if f is not None:
            self.event("followup", action="dropped", parts=len(f.parts), chars=f.chars,
                       of=f.of.qid, reason=reason)  # fmt: skip
            if reason in ("expired", "match_switch"):
                self._publish(notice="Lucy didn't get to your follow-up point. Please ask "
                                     "it again.")  # fmt: skip

    def _start_followup(self) -> Question | None:
        """Admit the pending follow-up once its question is settled (an ordinary turn:
        its own reservation, frequency guard, context check and approvals)."""
        f = self.followup
        if f is None or not (f.of.terminal or f.of.all_heard() or f.of.released_all is not None):
            return None  # the original answer comes first (released in full, or settled)
        self.followup = None
        if f.of.outcome in ("superseded_by_owner", "expired", "match_switched", "ended",
                            "stopped"):  # fmt: skip
            self.event("followup", action="dropped", parts=len(f.parts), chars=f.chars,
                       of=f.of.qid, reason=f.of.outcome)  # fmt: skip
            return None
        if self.context is not None and (
            f.snap is None or not f.snap.admitted or (self.context.fixture_id != f.snap.fixture_id)
        ):
            self._drop_followup_obj(f, "context_changed")
            return None
        q = self._admit(" ".join(f.parts), f.snap, kind="follow_up", followup=f)
        self.event("followup", action="admitted", parts=len(f.parts), chars=f.chars,
                   of=f.of.qid, turn=q.qid)  # fmt: skip
        return q

    def _drop_followup_obj(self, f: FollowUp, reason: str) -> None:
        self.event("followup", action="dropped", parts=len(f.parts), chars=f.chars,
                   of=f.of.qid, reason=reason)  # fmt: skip
        self._publish(notice="Lucy didn't get to your follow-up point. Please ask it again.")

    def _terminal(self, q: Question, outcome: str) -> None:
        """Exactly one terminal outcome per question; never revived."""
        if q.terminal:
            return
        q.outcome = outcome
        q.speech.notify()
        tl = q.speech.timeline
        tl.mark("playout_end")
        m = tl.measures()
        self.timelines.append(m)
        heard = sum(1 for i in q.heard if i < len(q.speech.segments))
        pending = self._reports_pending(q)
        self.event("question", turn=q.qid, phase="terminal", outcome=outcome, kind=q.kind,
                   attempts=q.attempts, recoveries=q.recoveries, heard=heard,
                   segments=len(q.speech.segments), reports_pending=pending)  # fmt: skip
        if pending:
            # WP-A: the terminal event can precede the playback report of the attempt cut
            # off with it (a match switch, a barge-in); the settled count follows it
            with contextlib.suppress(RuntimeError):
                asyncio.ensure_future(self._heard_final(q))
        self.event("turn", interrupted=outcome != "answered_spoken", turn=q.qid,
                   spoken_chars=None, **m)  # fmt: skip
        log_timeline(tl)
        if self.mode == "talk":
            self._publish(turn=q.qid, playback="done" if outcome == "answered_spoken"
                          else "interrupted")  # fmt: skip
        if q.task is not None and q.task.done():
            asyncio.ensure_future(self._record(q))

    @staticmethod
    def _reports_pending(q: Question) -> bool:
        return any(getattr(a.binding, "bound", False) and not a.reported
                   for a in q.attempt_list)  # fmt: skip

    async def _heard_final(self, q: Question) -> None:
        """WP-A: the heard count once the playback reports due at termination arrived
        (bounded wait, the same as the record of what was heard)."""
        for _ in range(30):
            if not self._reports_pending(q):
                break
            await asyncio.sleep(0.1)
        heard = sum(1 for i in q.heard if i < len(q.speech.segments))
        self.event("question", turn=q.qid, phase="heard", outcome=q.outcome, kind=q.kind,
                   heard=heard, segments=len(q.speech.segments),
                   reports_pending=self._reports_pending(q))  # fmt: skip

    async def _record(self, q: Question) -> None:
        """Once per question, when terminal and its result is known: what was heard of a
        completed reply (D5), across every delivery attempt."""
        out = getattr(q.speech, "result", None)
        if q.recorded or out is None or not q.terminal:
            return
        q.recorded = True
        if q.merged:
            # WP-B: the fragment's exchange (charged as reported) stays in the history for
            # audit; this notice takes it out of the conversation, recall and the screen.
            # Its reply - generated, never heard - is never treated as said
            lookup = out.get("lookup")
            if lookup:
                await self.bridge.record_notice(
                    MERGED_NOTICE, (MERGED_MARK, f"{MERGED_LOOKUP}{lookup}", INFO_MARK),
                    fixture_id=out.get("fixture_id"))  # fmt: skip
            self.event("merge", action="recorded", of=q.qid, merges=q.merges,
                       running=bool(lookup))  # fmt: skip
            return
        for _ in range(30):  # a cut-off attempt's playback report may still be on its way
            if not self._reports_pending(q):
                break
            await asyncio.sleep(0.1)
        if out.get("status") != "completed":
            return
        reply = (out.get("text") or "").strip()
        info = True  # WP-C: a delivery-only notice, classified when written
        if q.unknown and not q.heard:
            text, heard = DELIVERY_UNKNOWN_NOTICE, 0
        else:
            heard = q.heard_reply_chars()
            if heard >= len(reply):
                return
            # the heard mark counts whole sentences only (repetition over omission); the
            # wording says whether any of the answer was playing when it was cut
            text = INTERRUPTED_NOTICE if (heard > 0 or q.audible) else UNSPOKEN_NOTICE
            if q.outcome == "corrected_by_owner" and heard <= 0:
                text = CORRECTED_NOTICE  # shown with it: the earlier assumption, superseded
                info = False  # about a correction: it keeps invalidating cards
        # WP-C: interrupted / not spoken / delivery unknown describe delivery only, so they
        # are marked informational and never make a confirmation card stale by themselves
        marks = (heard_mark(heard),) + ((INFO_MARK,) if info else ())
        await self.bridge.record_notice(text, marks, fixture_id=out.get("fixture_id"))

    def _turn_done(self, fut, q: Question) -> None:
        speech = q.speech
        speech.timeline.mark("engine_done")
        try:
            out = fut.result()
        except Exception:  # noqa: BLE001 - the bridge already published a failure
            out = {"status": "failed"}
        speech.result = out or {"status": "failed"}
        notice = None
        if speech.result.get("reason") == "runaway_guard":
            notice = self._guard(speech.result)
        elif speech.result.get("reason") in SPOKEN_ONCE:
            notice = self._once(speech.result)
        elif speech.result.get("status") != "completed" and \
                speech.result.get("reason") != "superseded":  # fmt: skip
            notice = speech.result.get("text")
        elif speech.result.get("confirm_on_screen"):
            notice = CONFIRM_ON_SCREEN
            offer = self._offer_from(q, speech.result)  # Stage D: the authoritative read-back
            if offer is not None:
                notice = verbal.read_back(offer)
        if speech.result.get("status") == "completed" and not speech.result.get("card"):
            # a newer reply on the match: an earlier reassessment card is stale (the
            # newest-reply rule the service applies); its spoken eligibility ends too
            for o in self.offers.end("reassessment", reason="replaced",
                                     fixture_id=speech.result.get("fixture_id")):  # fmt: skip
                self.event("verbal", phase="ended", kind=o.kind, reason="replaced")
        if q.kind == "follow_up" and speech.result.get("status") == "refused" and notice:
            notice = f"{notice} {FOLLOWUP_REFUSED}"  # review s.8
        if q.kind == "corrected" and speech.result.get("status") == "refused" and notice:
            notice = f"{notice} {CORRECTED_REFUSED}"  # C1: never the outdated answer
        if speech.reply_yielded and speech.stop_cause in ("discarded", "mismatch"):
            notice = CUT_SHORT if speech.stop_cause == "discarded" else CORRECTED
        if speech.tools:
            speech.timeline.kind = "analytical"
        with contextlib.suppress(Exception):
            self.event("turn_result", status=str(speech.result.get("status") or "failed"),
                       reason=speech.result.get("reason"), tools=int(speech.tools or 0),
                       notice=_notice_code(notice), turn=q.qid,
                       replied=bool(speech.reply_started),
                       unlabelled_numbers=_lint(speech.result))  # fmt: skip
        self.acks.last_turn_acked = speech.acked
        speech.finish(notice)
        if q.readback_oid is not None:
            if speech.segments and speech.segments[-1].kind == "notice" and \
                    notice and notice != CONFIRM_ON_SCREEN:  # fmt: skip
                q.readback_idx = len(speech.segments) - 1
                self.offers.readback_started(q.readback_oid)
            else:  # not spoken (superseded meanwhile): it stays an on-screen offer only
                q.readback_oid = None
        self.last_activity = self.clock()
        status = speech.result.get("status")
        if q.superseded and not q.terminal:
            self._terminal(q, "superseded_by_owner")
        elif not q.terminal and not speech.segments:
            # nothing to say (a superseded or silent result): settle it now
            self._terminal(q, "failed" if status == "failed" else "answered_unspoken")
        elif q.terminal:
            asyncio.ensure_future(self._record(q))
        self._publish()
        self._maybe_recover()

    def _once(self, result: dict) -> str | None:
        reason = result.get("reason")
        self._publish(notice=result.get("text"), reason=reason)
        if reason in self._spoken_refusals:
            self.event("refusal", reason=reason, spoken=False)
            return None
        self._spoken_refusals.add(reason)
        self.event("refusal", reason=reason, spoken=True)
        return result.get("text")

    def _guard(self, result: dict) -> str | None:
        now = self.wall()
        resume = _timestamp(result.get("resume_at"))
        self._publish(notice=GUARD_SCREEN, resume_at=result.get("resume_at"),
                      reason="runaway_guard")  # fmt: skip
        if now < self.guard_quiet_until:
            self.event("guard", spoken=False)
            return None
        self.guard_quiet_until = resume if resume is not None else now + 60
        self.event("guard", spoken=True)
        return guard_notice(resume, now)

    # ---------------------------------------------------------------- delivery
    def _new_attempt(self, vehicle: str, binding) -> Attempt:
        self._aid += 1
        a = Attempt(self._aid, vehicle, binding)
        if binding is not None:
            binding.on_done(lambda i, s, st: self._attempt_report(a, i, s, st))
        return a

    def _deliverable(self, q: Question) -> bool:
        return (not q.terminal and not q.superseded and self.pause is None
                and self.mode == "talk" and q.released_all is None)  # fmt: skip

    def _next_question(self) -> Question | None:
        for q in self._owed():
            if not self._deliverable(q):
                continue
            if q.attempts >= MAX_ATTEMPTS:
                self._exhaust(q)
                continue
            if self._expired(q):
                self._expire(q)
                continue
            return q
        return None

    async def _deliver(self, a: Attempt, *, prefix: str | None = None,
                       owed: bool = True) -> AsyncIterator[str]:  # fmt: skip
        """Stream what is owed through vehicle ``a``: an optional fixed prefix, then each
        owed answer from its first unheard segment, then the pending follow-up's answer.
        Returns when nothing more is owed; stops at once on a pause, supersession, match
        switch or the end of Talk."""
        prev = self.attempt
        if prev is not None and prev is not a and not prev.closed:
            prev.closed = True  # LiveKit has moved on to this vehicle
        self.attempt = a
        self.event("attempt", attempt=a.aid, phase="start", vehicle=a.vehicle,
                   handle=getattr(a.binding, "handle_id", None),
                   binding=getattr(a.binding, "status", "none"))  # fmt: skip
        try:
            if prefix:
                spoken = shape(prefix)
                if spoken:
                    a.items.append((None, None, spoken))
                    yield spoken + " "
            while owed and self.mode == "talk":
                q = self._next_question()
                if q is None:
                    q = self._start_followup()
                    if q is None:
                        break
                q.attempts += 1
                async for chunk in self._stream(q, a):
                    yield chunk
                if not self._deliverable(q) and q.released_all is not a:
                    break  # paused, superseded or ended mid-way
            a.completed = True
        finally:
            a.closed = True
            if self.attempt is a:
                self.attempt = None
            self._attempt_closed(a)

    async def _stream(self, q: Question, a: Attempt) -> AsyncIterator[str]:
        idx = q.resume_index()
        sent_here = False
        q.attempt_list.append(a)
        a.carried.append(q)
        while self._deliverable(q) and not a.closed:
            segs = q.speech.segments
            if idx < len(segs):
                seg = segs[idx]
                if idx in q.heard or (
                    seg.kind == "ack" and q.attempts > 1  # filler is not repeated
                ):
                    idx += 1
                    continue
                if seg.kind == "reply" and a.started and self.agent_speaking:
                    # WP-B: queued behind audio already playing - it may be audible soon,
                    # but LiveKit cannot say when (per handle, not per sentence)
                    q.audio_uncertain = True
                a.items.append((q, idx, seg.spoken))
                if a.started and self.agent_speaking:
                    self._mark_shared(a, q)  # WP-A: joins a delivery already playing
                sent_here = True
                q.speech.yielded += 1
                if seg.kind == "reply":
                    q.speech.reply_yielded += 1
                idx += 1
                yield seg.spoken + " "
                continue
            if q.speech.done:
                q.released_all = a
                self._publish()
                return
            age = self.clock() - q.admitted_at
            ref = max(q.admitted_at, q.last_delivery_end or q.admitted_at)
            if self.clock() - ref >= OWED_EXPIRY_S:
                self._expire(q)
                return
            if age >= DELAY_NOTICE_S and not q.delay_noticed and not sent_here and \
                    not q.speech.reply_started:  # fmt: skip
                q.delay_noticed = True
                self.event("lifecycle", turn=q.qid, step="delay_notice")
                spoken = shape(DELAY_NOTICE)
                a.items.append((None, None, spoken))
                yield spoken + " "
                continue
            if age >= STILL_WORKING_S and not q.still_working and q.running:
                q.still_working = True
                self.event("lifecycle", turn=q.qid, step="still_working")
            self._publish()
            nxt = min((t for t in (STILL_WORKING_S, DELAY_NOTICE_S, OWED_EXPIRY_S)
                       if t > age), default=1.0) - age  # fmt: skip
            await q.speech.wait(max(0.05, min(nxt, 1.0)))

    def _attempt_closed(self, a: Attempt) -> None:
        released = len(a.items)
        outcome = "released" if a.completed else (
            "cancelled_during_audio" if a.started else (
                "cancelled_before_audio" if released else "empty"))  # fmt: skip
        self.event("delivery", turn=max((q.qid for q in a.carried), default=0),
                   outcome=outcome, chunks=released, attempt=a.aid,
                   engine_running=any(q.running for q in a.questions()))  # fmt: skip
        if a.binding is not None and not getattr(a.binding, "bound", False):
            # no handle to report on: what was released is never counted as heard
            for q in a.questions():
                q.unknown = True
                if q.released_all is a:
                    q.released_all = None
                    if not q.terminal and a.completed:
                        self._terminal(q, "delivery_unknown")
        elif a.binding is None and a.completed:
            # no transport reports (offline): what ran to its end counts as played; a later
            # ``on_playback_finished`` may still say otherwise before anything else happens
            self._attempt_report(a, False, None, False, provisional=True)
            return
        elif not a.completed:
            for q in a.questions():
                if q.released_all is a:
                    q.released_all = None  # cut off: the rest is still owed
        self._publish()
        self._maybe_recover()

    def _attempt_report(self, a: Attempt, interrupted: bool, spoken: int | None,
                        started: bool, *, provisional: bool = False) -> None:  # fmt: skip
        """LiveKit finished (or cut off) attempt ``a``'s handle. Late or stale reports only
        ever update the questions this attempt carried; a terminal question never revives."""
        if a.reported:
            return
        a.reported = not provisional
        a.started = a.started or started
        heard = 0
        if a.refused:
            # LiveKit's transcript is not gated by the meter: text it reports for a refused
            # synthesis may never have been voiced. Nothing counts as heard, and the answer
            # is not offered again (no recovery loop against a refusal; review s.4.2)
            for q in a.questions():
                q.unknown = True
                if not q.terminal:
                    self._terminal(q, "delivery_exhausted")
            self.event("attempt", attempt=a.aid, phase="report", interrupted=bool(interrupted),
                       heard=0, items=len(a.items))  # fmt: skip
            self._publish()
            return
        if not interrupted:
            for q, idx, _ in a.items:
                if q is not None and idx is not None:
                    q.heard.add(idx)
                    heard += 1
                    if q.speech.segments[idx].kind == "reply":
                        q.audible = True
        else:
            left = spoken or 0
            for q, idx, text in a.items:
                size = len(text) + 1
                if left < size:
                    # the sentence cut part-way is not counted as heard (repeat over omit),
                    # but it was playing: WP-B records it as partly heard
                    if left > 0 and q is not None and idx is not None:
                        q.partial.add(idx)
                        if q.speech.segments[idx].kind == "reply":
                            q.audible = True
                    break
                left -= size
                if q is not None and idx is not None:
                    q.heard.add(idx)
                    heard += 1
                    if q.speech.segments[idx].kind == "reply":
                        q.audible = True
        self.event("attempt", attempt=a.aid, phase="report", interrupted=bool(interrupted),
                   heard=heard, items=len(a.items))  # fmt: skip
        if not provisional and getattr(a.binding, "bound", False):
            # Stage D: a read-back counts as delivered only when LiveKit reports its whole
            # sentence played on a bound handle (not generated, queued, cut off, unknown)
            for q, idx, _ in a.items:
                if q is not None and idx is not None and idx == q.readback_idx \
                        and idx in q.heard and q.readback_oid is not None \
                        and self.offers.delivered(q.readback_oid):  # fmt: skip
                    o = self.offers.find(q.readback_oid)
                    self.event("verbal", phase="eligible", kind=getattr(o, "kind", None))
        voiced = {q for q, idx, _ in a.items if q is not None and idx is not None
                  and idx in q.heard and q.speech.segments[idx].kind != "ack"}  # fmt: skip
        for q in voiced:
            # C3: only a confirmed, non-empty delivery of this answer by its newest attempt
            # refreshes the resumption window (not acknowledgements, presence replies,
            # notices, empty or refused attempts, or a stale report of an older attempt)
            if q.attempt_list and q.attempt_list[-1] is a and not q.terminal:
                q.last_delivery_end = self.clock()
        for q in a.questions():
            if q.terminal:
                continue
            if q.released_all is a and not interrupted:
                q.released_all = None
            if q.all_heard():
                self._terminal(q, self._answered_outcome(q))
            elif interrupted and q.released_all is a:
                q.released_all = None
        self._publish()
        self._maybe_recover()

    def _answered_outcome(self, q: Question) -> str:
        status = (q.speech.result or {}).get("status")
        if status == "refused":
            return "refused"
        if status == "failed":
            return "failed"
        return "answered_spoken"

    async def on_playback_finished(self, speech: TurnSpeech, *, interrupted: bool,
                                   spoken_chars: int | None) -> None:  # fmt: skip
        """Compatibility (offline tests without a transport binding): report the newest
        attempt that carried ``speech`` as played (or cut off at ``spoken_chars``)."""
        q = next((x for x in self.questions if x.speech is speech), None)
        if q is None:
            return
        a = q.attempt_list[-1] if q.attempt_list else None
        if a is None:
            a = Attempt(-1, "reply")
            a.items = [(q, i, s.spoken) for i, s in enumerate(speech.segments)]
        self._attempt_report(a, interrupted, spoken_chars, True)
        await asyncio.sleep(0)

    # ---------------------------------------------------------------- recovery
    def _maybe_recover(self) -> None:
        """Schedule an automatic delivery (``session.say``) for an owed answer no vehicle
        carries, once the owner has been quiet. Bounded per question (review s.4.3)."""
        if self.say_fn is None or self.mode != "talk" or self.pause is not None:
            return
        if self.attempt is not None and not self.attempt.closed:
            return
        if not any(self._deliverable(q) for q in self._owed()) and self.followup is None:
            return
        if self._recovery is None or self._recovery.done():
            self._recovery = asyncio.ensure_future(self._recover())

    async def _recover(self) -> None:
        while True:
            await asyncio.sleep(0.25)
            if self.mode != "talk" or self.pause is not None:
                return
            if self.attempt is not None and not self.attempt.closed:
                return  # a vehicle took over
            if self.user_speaking or self.clock() - self.user_quiet_since < RECOVERY_QUIET_S:
                continue
            q = next((x for x in self._owed() if self._deliverable(x)), None)
            if q is None:
                if self.followup is None or not (
                    self.followup.of.terminal or self.followup.of.all_heard()
                ):
                    return
            elif q.recoveries >= MAX_AUTO_RECOVERIES or q.attempts >= MAX_ATTEMPTS:
                self._exhaust(q)
                continue
            else:
                q.recoveries += 1
            self.event("recovery", turn=getattr(q, "qid", None), action="started")
            a = self._new_attempt("recovery", None)
            try:
                binding = self.say_fn(self._deliver(a))
            except Exception:  # noqa: BLE001 - no vehicle: the answer stays on screen
                if q is not None:
                    self._exhaust(q)
                return
            a.binding = binding
            if binding is not None:
                binding.on_done(lambda i, s, st, a=a: self._attempt_report(a, i, s, st))
            return

    def _exhaust(self, q: Question) -> None:
        self.event("recovery", turn=q.qid, action="exhausted")
        self._terminal(q, "delivery_exhausted")
        self._publish(notice=EXHAUSTED_SCREEN if self._published(q) else EXHAUSTED_UNPUBLISHED,
                      turn=q.qid, playback="interrupted")  # fmt: skip

    # ---------------------------------------------------------------- Stop / Wait
    def _pause_now(self, kind: str, *, source: str) -> None:
        """Stop or Wait: no further speech now; owed answers are kept (their operations
        finish and settle) and are never spoken again until the owner re-engages."""
        if kind == "stop" and self.pause != "stop":
            self.paused_at = self.clock()  # a repeated Stop does not restart the countdown
        elif kind != "stop":
            self.paused_at = None
        self.pause = kind
        a = self.attempt
        if a is not None:
            a.closed = True
        for q in self._owed():
            q.speech.notify()
        if self._recovery is not None:
            self._recovery.cancel()
            self._recovery = None
        self.event("pause", kind=kind, action="start", source=source)
        self._publish()

    def _resume(self, how: str) -> None:
        self.paused_at = None  # WP-B: resuming cancels the paused-idle countdown
        if self.pause is not None:
            self.event("pause", kind=self.pause, action="resume", source=how)
            self.pause = None

    def _release_retained(self) -> None:
        """Re-engagement with something new after Stop/Wait: retained answers are not
        played; they stay on screen, with what was heard recorded."""
        for q in self._owed():
            self.event("pause", kind=self.pause or "stop", action="released", source="new")
            self._terminal(q, "stopped")
        self._drop_followup("stopped")

    def wait_control(self) -> None:
        """K5: the on-screen Wait - the same pause as saying "wait" (nothing is spoken until
        the owner re-engages; answers are kept and their operations finish)."""
        self.event("utterance", kind="wait", turn=getattr(self._head(), "qid", None))
        self._pause_now("wait", source="owner_control")

    def resume_control(self) -> bool:
        """K5: the on-screen Resume - exactly what saying "go on" does (K2 review s.6, C3):
        the pause ends; an owed answer is delivered from its first unheard sentence under
        the same expiry and attempt bounds (``session.say``; no new analysis); with nothing
        valid owed, one truthful line. Not an automatic recovery. False when Talk can't
        deliver (no transport vehicle)."""
        if self.say_fn is None or self.mode != "talk":
            return False
        head = self._head()
        self._resume("control")
        a = self._new_attempt("follow_on", None)
        if head is None:
            line = RESUME_EXPIRED if self._expired_unacknowledged else NOTHING_PENDING
            self._expired_unacknowledged = False
            gen = self._deliver(a, prefix=line, owed=False)
        else:
            gen = self._deliver(a)
        try:
            binding = self.say_fn(gen)
        except Exception:  # noqa: BLE001 - no vehicle: what is owed stays on screen
            return False
        a.binding = binding
        if binding is not None:
            binding.on_done(lambda i, s, st, a=a: self._attempt_report(a, i, s, st))
        self._publish()
        return True

    def stop_speaking(self, source: str = "owner_control") -> None:
        """The Stop control (speech only): delivery stops; the analysis finishes and its
        full reply is shown; nothing more is spoken until the owner re-engages."""
        q = self._head()
        self.event("stop_speaking", source=source, turn=getattr(q, "qid", None),
                   audio_started=bool(q.audible) if q is not None else None)  # fmt: skip
        if source == "match_switch":
            self.match_switched()
            return
        self._pause_now("stop", source=source)

    def match_switched(self) -> None:
        """The owner moved to another match: obsolete pending speech is invalidated. Its
        analysis still completes and is saved to the match it was asked about."""
        if self.pending is not None:  # WP-B: held for the old match: never dispatched
            self._gate_drop(self.pending, "context_changed")
        for q in self._owed():
            self._terminal(q, "match_switched")
        self._drop_followup("match_switch")
        self.pause = None
        self.paused_at = None
        if self._recovery is not None:
            self._recovery.cancel()
            self._recovery = None
        if self.attempt is not None:
            self.attempt.closed = True
        self._publish()

    # ---------------------------------------------------------------- transport events
    def on_synthesis_refused(self) -> None:
        """The synthesis gate refused text of the current attempt (allowance used up)."""
        a = self.attempt
        if a is not None:
            a.refused = True
            self.event("lifecycle", turn=max((q.qid for q in a.carried), default=0),
                       step="synthesis_refused")  # fmt: skip

    async def on_interrupt(self, at: float | None = None) -> None:
        """The owner started speaking over Lucy. This changes nothing by itself: the
        utterance is judged when it is recognised (``respond``)."""
        q = self._head()
        self.event("interrupt", turn=getattr(q, "qid", None))
        wall = self.wall() if at is None else at  # WP-A: LiveKit's time is wall-clock
        if q is not None:
            tl = q.speech.timeline
            tl.mark_wall("interrupt", wall)
            if self.agent_speaking:  # over audio: the stop is measured when playback ends
                self._stopping.append((tl, self.clock()))
            elif not tl.has("playback_stopped"):
                tl.null_reasons["interruption_server_s"] = "no_audio"
        self.last_interrupt_at = wall
        self.barge_at = self.clock()

    def _playing(self) -> Attempt | None:
        """The attempt LiveKit is playing: the open one, else the newest one whose stream
        has ended (text is released before audio starts) and whose report is still due."""
        if self.attempt is not None and not self.attempt.closed:
            return self.attempt
        recent = [a for q in self.questions for a in q.attempt_list if a.items and not a.reported]
        return max(recent, key=lambda a: a.aid) if recent else None

    @staticmethod
    def _mark_shared(a: Attempt, q: Question) -> None:
        lead = next((x for x, _, _ in a.items if x is not None), None)
        tl = q.speech.timeline
        if lead is not None and q is not lead and not tl.has("first_audio"):
            tl.shared_with = lead.qid

    def on_agent_state(self, state: str | None) -> None:
        was_speaking = self.agent_speaking
        self.agent_speaking = state == "speaking"
        a = self._playing()
        if self.agent_speaking and a is not None:
            a.started = True
            lead = next((q for q, _, _ in a.items if q is not None), None)
            # WP-B: delivery-level onset. Only the first item is known to be playing: its
            # question is audible if that item is a reply sentence. Reply sentences queued
            # behind it (the lead's own after an acknowledgement, or other questions') may
            # be playing - recorded as uncertain, never as audible
            first = next(((q, i) for q, i, _ in a.items if q is not None), None)
            if first is not None and first[1] is not None and \
                    first[0].speech.segments[first[1]].kind == "reply":  # fmt: skip
                first[0].audible = True
            for q, idx, _ in a.items:
                if q is not None and idx is not None and not q.audible and \
                        q.speech.segments[idx].kind == "reply":  # fmt: skip
                    q.audio_uncertain = True
            # WP-A: LiveKit reports audio per speech handle, not per sentence. Only the
            # question whose sentence plays first gets this moment as its first audio; the
            # others in a combined delivery are marked shared (no invented time)
            for q in a.questions():
                tl = q.speech.timeline
                if q is lead and tl.shared_with is None:
                    if not tl.has("first_audio"):
                        tl.first_audio_attempt = a.aid
                    tl.mark("first_audio")
                    if any(qq is q and i is not None and q.speech.segments[i].kind == "reply"
                           for qq, i, _ in a.items):  # fmt: skip
                        tl.mark("reply_audio")
                else:
                    self._mark_shared(a, q)
        elif was_speaking and not self.agent_speaking:
            # WP-A: playback stopped after an interruption (server side; audio frames
            # stopped being pushed). Only a question that was interrupted gets it
            now, stopping, self._stopping = self.clock(), self._stopping, []
            for tl, began in stopping:
                if now - began <= INTERRUPT_STOP_WINDOW_S:
                    tl.mark("playback_stopped")
        self._publish()

    # ---------------------------------------------------------------- Stage D
    def _offer_from(self, q: Question, result: dict) -> verbal.Offer | None:
        """Register the spoken reassessment card a reply published as a verbal offer
        (only for a live, unmerged, current question whose card was published)."""
        info_fn = getattr(self.bridge, "offer_info", None)
        card = result.get("card")
        if info_fn is None or not card or q.superseded or q.merged or q.terminal:
            return None
        try:
            info = info_fn(card)
        except Exception:  # noqa: BLE001 - an on-screen card only
            info = None
        if not info or info.get("kind") != "reassessment":
            return None
        cur = getattr(self.context, "fixture_id", None) if self.context is not None else None
        if cur is not None and int(cur) != int(info["fixture_id"]):
            return None
        o = self._register(info)
        q.readback_oid = o.oid if o is not None else None
        return o

    def _register(self, info: dict) -> verbal.Offer | None:
        from decimal import Decimal

        now = self.clock()
        left = float(info["exp"]) - self.wall()
        if left <= 0:
            return None
        o = verbal.Offer(kind=info["kind"], oid=str(info["oid"]), version=str(info["version"]),
                         fixture_id=int(info["fixture_id"]),
                         reserved_usd=Decimal(str(info["reserved_usd"])),
                         label=str(info.get("label") or "this match")[:80],
                         expires_at=now + left, registered_at=now)  # fmt: skip
        old = self.offers.register(o)
        if old is not None:
            self.event("verbal", phase="ended", kind=old.kind, reason="replaced")
        self.event("verbal", phase="offered", kind=o.kind)
        return o

    def _verbal(self, vm: verbal.Match, text: str, snap, offer_snap) -> str | None:
        """Judge one complete utterance that the grammar recognised. Returns the line to
        say ("" for nothing now), or None when it is ordinary conversation for Lucy."""
        fid = getattr(snap, "fixture_id", None)
        if fid is None and self.context is not None:
            fid = getattr(self.context, "fixture_id", None)
        if vm.verdict == "near":
            tokens, _, _ = verbal.normalise(text)
            if len(tokens) > 8:
                return None  # a longer analytical sentence: Lucy answers; nothing starts
            self.event("verbal", phase="near", kind=vm.kind, reason=vm.reason)
            pending = self.offers.get(vm.kind) if vm.kind else next(
                iter(self.offers.offers.values()), None)  # fmt: skip
            if vm.reason == "negation":
                return verbal.NEAR_NEGATED  # acknowledged; no invitation to confirm
            if vm.reason == "screen":
                return verbal.NEAR_SCREEN  # the owner will use the screen: nothing changes
            if pending is None:
                return verbal.NEAR_NONE
            return verbal.NEAR.format(phrase=verbal.PHRASE[pending.kind])
        if vm.verdict == "cancel":
            return self._cancel(vm.kind, offer_snap, fid)
        if vm.verdict == "request":
            return self._request_research(fid, text)
        # a confirmation phrase
        o, why = self.offers.check(vm.kind, offer_snap, fid)
        if why == "ok" and self.renew_check is not None and not self.renew_check():
            why = "not_authorised"
        if why == "ok":
            grant_fn = getattr(self.bridge, "verbal_grant", None)
            send_fn = getattr(self.bridge, "send_verbal", None)
            grant = grant_fn(o.oid, o.version, o.kind) if grant_fn and send_fn else None
            if not grant:
                why = "unavailable"
        if why != "ok":
            self.event("verbal", phase="refused", kind=vm.kind, reason=why.split(":")[0])
            return verbal.refusal_line(why)
        self.offers.relaying(o, grant)
        self.event("verbal", phase="relayed", kind=o.kind)
        asyncio.ensure_future(self._relay(o, grant))
        return ""  # the authoritative outcome is said when the page reports it

    async def _relay(self, o: verbal.Offer, grant: str) -> None:
        try:
            await self.bridge.send_verbal(o.oid, grant, o.kind)
        except Exception:  # noqa: BLE001 - not sent: nothing can have started
            self.offers.settle(o.oid, "unavailable")
            self.event("verbal", phase="refused", kind=o.kind, reason="unavailable")
            self._queue_line("outcome", verbal.refusal_line("unavailable"), o.oid)
            return
        loop = asyncio.get_running_loop()
        self._relay_timers[o.oid] = loop.call_later(verbal.RELAY_TIMEOUT_S,
                                                    self._relay_timeout, o.oid)  # fmt: skip

    def _relay_timeout(self, oid: str) -> None:
        self._relay_timers.pop(oid, None)
        o = self.offers.find(oid)
        if o is None or o.state != "relaying":
            return
        self.offers.settle(oid, "timeout")
        self.event("verbal", phase="timeout", kind=o.kind)
        # nothing is assumed: the outcome may still arrive (and is then said)
        line = verbal.CANCEL_UNKNOWN if o.action == "cancel" else verbal.RELAY_TIMEOUT
        self._queue_line("outcome", line, oid)

    def on_verbal_result(self, oid: str, outcome: str) -> bool:
        """The web process's outcome for a relayed spoken confirmation (via the page).
        Only an offer this controller relayed is accepted; a stale or unknown report is
        ignored. The line said is the authoritative outcome, never an assumption."""
        o = self.offers.find(str(oid))
        if o is None or o.grant is None or self.mode != "talk":
            self.event("verbal", phase="stale_result")
            return False
        timer = self._relay_timers.pop(o.oid, None)
        if timer is not None:
            timer.cancel()
        if o.ended and o.ended.startswith("settled:") and o.ended != "settled:timeout":
            self.event("verbal", phase="stale_result")
            return False  # already reported (a duplicate)
        self.offers.settle(o.oid, outcome)
        o.ended = f"settled:{outcome}"[:40]  # reported: a repeat of it is ignored
        known = verbal.CANCEL_OUTCOME if o.action == "cancel" else verbal.OUTCOME
        code = outcome if outcome in known else "invalid"
        self.event("verbal", phase="outcome", kind=o.kind, reason=code)
        line = verbal.cancel_line(outcome) if o.action == "cancel" else \
            verbal.outcome_line(outcome)  # fmt: skip
        self._queue_line("outcome", line, o.oid, front=True)
        return True

    def _cancel(self, kind: str, offer_snap, fid) -> str:
        """E1: withdraw exactly the pending offer shown when the owner began speaking. The
        web process claims it as cancelled (for the screen too) unless it was already
        confirmed; the owner is told what actually happened."""
        o = self.offers.get(kind)
        if o is None:
            self.event("verbal", phase="refused", kind=kind, reason="none")
            return verbal.NOTHING_TO_CANCEL
        if o.state == "relaying":
            return verbal.refusal_line("busy")
        if offer_snap is None or offer_snap.get(kind) != o.oid:
            self.event("verbal", phase="refused", kind=kind, reason="changed")
            return verbal.CHANGED_CANCEL
        if fid is None or int(fid) != o.fixture_id:
            self.event("verbal", phase="refused", kind=kind, reason="other_match")
            return verbal.refusal_line("other_match").replace("started", "cancelled")
        grant_fn = getattr(self.bridge, "verbal_grant", None)
        grant = None
        if grant_fn is not None and getattr(self.bridge, "send_verbal", None) is not None:
            with contextlib.suppress(Exception):
                grant = grant_fn(o.oid, o.version, o.kind, "cancel")
        if not grant:
            self.event("verbal", phase="refused", kind=kind, reason="unavailable")
            return ("I can't cancel it from here right now. It hasn't started; you can "
                    "use Not now on screen.")  # fmt: skip
        self.offers.relaying(o, grant)  # spoken eligibility ends now, whatever happens
        o.action = "cancel"
        self._drop_lines(key=o.oid)
        self.event("verbal", phase="cancelled", kind=kind)
        asyncio.ensure_future(self._relay(o, grant))
        return ""

    def _request_research(self, fid, text: str = "") -> str:
        if fid is None:
            self.event("verbal", phase="request_refused", kind="research", reason="no_match")
            return verbal.REQUEST_REFUSED["no_match"]
        o = self.offers.get("research")
        if o is not None and o.fixture_id == int(fid):
            # repeating the request never opens a new window or a second offer
            self.event("verbal", phase="request_refused", kind="research", reason="pending")
            return verbal.REQUEST_REFUSED["pending"] if o.state == "eligible" else ""
        if getattr(self.bridge, "research_offer", None) is None:
            return verbal.REQUEST_REFUSED["unavailable"]
        label_fn = getattr(self.bridge, "match_label", None)
        label = None
        if label_fn is not None:
            with contextlib.suppress(Exception):
                label = label_fn(int(fid))
        if verbal.names_other_match(text, label):  # ambiguous: clarify, offer nothing
            self.event("verbal", phase="request_refused", kind="research", reason="other_match")
            return verbal.OTHER_MATCH_REQUEST.format(label=label)
        self.event("verbal", phase="request", kind="research")
        asyncio.ensure_future(self._make_research_offer(int(fid)))
        return ""  # the read-back follows once the offer exists

    async def _make_research_offer(self, fid: int) -> None:
        try:
            info = await self.bridge.research_offer(fid)
        except Exception:  # noqa: BLE001 - no offer
            info = {"refused": "unavailable"}
        cur = getattr(self.context, "fixture_id", None) if self.context is not None else fid
        if self.mode != "talk" or (cur is not None and int(cur) != fid):
            return  # Talk ended or the match changed meanwhile: the card stays on screen
        if not info or info.get("refused") or not info.get("oid"):
            why = (info or {}).get("refused") or "unavailable"
            why = why if why in verbal.REQUEST_REFUSED else "unavailable"
            self.event("verbal", phase="request_refused", kind="research", reason=why)
            self._queue_line("outcome", verbal.REQUEST_REFUSED[why], None)
            return
        o = self._register(info)
        if o is not None:
            self._queue_readback(o)

    def _queue_readback(self, o: verbal.Offer) -> None:
        def done(delivered: bool) -> None:
            if delivered and self.offers.delivered(o.oid):
                self.event("verbal", phase="eligible", kind=o.kind)
            elif not delivered and self.offers.readback_due(o.kind) and \
                    self.offers.get(o.kind) is o:  # fmt: skip
                self._queue_readback(o)  # once more (bounded); else on screen only

        self.offers.readback_started(o.oid)
        self._queue_line("readback", verbal.read_back(o), o.oid, on_result=done)

    def on_context(self, fixture_id) -> None:
        """The selected match changed (an accepted context update): offers for other
        matches end and their queued read-backs are dropped."""
        for o in self.offers.end_other_matches(fixture_id):
            self._drop_lines(key=o.oid)
            self.event("verbal", phase="ended", kind=o.kind, reason="match_changed")

    def announce(self, events) -> int:
        """Completion events from the web process (via the page): queued for a spoken
        announcement when Talk is quiet (the screen already shows each outcome)."""
        if self.mode != "talk":
            return 0
        n = self.announcements.add(events)
        if n:
            self.event("announce", phase="queued", count=n)
            self._kick_lines()
        return n

    def _verbal_reset(self, reason: str) -> None:
        for o in self.offers.end(reason=reason):
            self.event("verbal", phase="ended", kind=o.kind, reason=reason)
        for t in self._relay_timers.values():
            t.cancel()
        self._relay_timers.clear()
        if self._lines:
            self.event("announce", phase="dropped", count=len(self._lines))
        self._lines = []
        self.announcements.clear()

    # ---- controller-spoken lines (never while the owner speaks, a question is held,
    # Lucy is speaking, Talk is paused or off)
    def _queue_line(self, kind: str, text: str, key, *, on_result=None,
                    front: bool = False) -> None:  # fmt: skip
        item = (kind, text, key, on_result)
        self._lines = [item, *self._lines] if front else [*self._lines, item]
        self._kick_lines()

    def _drop_lines(self, *, key) -> None:
        keep = [x for x in self._lines if x[2] != key or x[0] == "outcome"]
        for x in self._lines:
            if x not in keep:
                self.event("line", kind=x[0], result="dropped")
        self._lines = keep

    def _kick_lines(self) -> None:
        if self._line_task is None or self._line_task.done():
            with contextlib.suppress(RuntimeError):
                self._line_task = asyncio.ensure_future(self._line_loop())

    def _line_ready(self, quiet_s: float) -> bool:
        return (self.mode == "talk" and self.pause is None and not self.user_speaking
                and self.pending is None and not self.agent_speaking
                and (self.attempt is None or self.attempt.closed)
                and self.clock() - self.user_quiet_since >= quiet_s)  # fmt: skip

    async def _line_loop(self) -> None:
        while self.mode == "talk" and (self._lines or self.announcements.queue):
            await asyncio.sleep(0.25)
            quiet = LINE_QUIET_S if self._lines else ANNOUNCE_QUIET_S
            if not self._line_ready(quiet) or self.say_fn is None:
                continue
            if self._lines:
                kind, text, key, on_result = self._lines.pop(0)
                if kind == "readback":
                    o = self.offers.find(key)
                    if o is None or self.offers.offers.get(o.kind) is not o:
                        self.event("line", kind=kind, result="dropped")
                        continue  # ended meanwhile: never read back a dead offer
                await self._say_line(kind, text, on_result)
                continue
            taken = self.announcements.take()
            if taken is None:
                continue
            items, text = taken
            self.event("announce", phase="spoken", count=len(items))

            def again(delivered: bool, items=items) -> None:
                if not delivered:
                    self.announcements.requeue(items)
                    self.event("announce", phase="requeued", count=len(items))

            await self._say_line("announce", text, again)

    async def _say_line(self, kind: str, text: str, on_result) -> None:
        """One controller line through ``session.say``. Delivered means LiveKit reported
        the bound handle played to its end, uninterrupted and not refused by the
        synthesis allowance; anything else (cut off, unknown, refused) is not."""
        a = self._new_attempt("recovery", None)
        result = {"done": False}
        finished = asyncio.Event()

        def report(interrupted: bool, spoken, started: bool) -> None:
            ok = (not interrupted) and started and not a.refused and \
                getattr(a.binding, "bound", False)  # fmt: skip
            self.event("line", kind=kind, result="delivered" if ok else "not_delivered")
            self._attempt_report(a, interrupted, spoken, started)
            finished.set()
            if not result["done"]:
                result["done"] = True
                if on_result is not None:
                    with contextlib.suppress(Exception):
                        on_result(ok)

        try:
            binding = self.say_fn(self._deliver(a, prefix=text, owed=False))
        except Exception:  # noqa: BLE001 - not spoken (it is on screen)
            binding = None
        a.binding = binding
        if binding is None or not getattr(binding, "bound", False):
            self.event("line", kind=kind, result="not_delivered")
            if on_result is not None:
                with contextlib.suppress(Exception):
                    on_result(False)
            return
        self.event("line", kind=kind, result="started")
        binding.on_done(report)
        with contextlib.suppress(asyncio.TimeoutError):  # one line at a time
            await asyncio.wait_for(finished.wait(), timeout=LINE_WAIT_S + len(text) / 8)

    def on_user_state(self, state: str | None) -> None:
        speaking = state == "speaking"
        if self._residual == "speaking" and not speaking:
            self._residual = "quiet"  # the abandoned utterance has ended
        elif self._residual == "quiet" and speaking:
            self._residual = None  # a new utterance: admitted as usual
        if self.user_speaking and not speaking:
            self.user_quiet_since = self.clock()
        self.user_speaking = speaking
        if not speaking and self.on_quiet is not None:
            # WP-E: told after ``user_speaking`` is updated, so it sees the owner quiet
            with contextlib.suppress(Exception):  # never affects Talk
                self.on_quiet()


def _lint(result: dict | None) -> int | None:
    """K3: runs of unlabelled numbers in a completed reply (a count; diagnostics only)."""
    if not result or result.get("status") != "completed":
        return None
    from .number_lint import check

    return check(result.get("text") or "").runs


def _notice_code(notice: str | None) -> str | None:
    """A spoken notice as a code (the timeline never carries its words)."""
    if notice is None:
        return None
    if "To start it, say" in notice:  # Stage D: the application's read-back
        return "verbal_readback"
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
