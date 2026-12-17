"""K1 (CP9.8 R5): an offline harness around the REAL pinned LiveKit ``AgentSession``.

What is real: LiveKit Agents' ``AgentSession`` and ``AgentActivity`` (speech scheduling,
``speech_created``, the speech-handle context, ``llm_node``/``tts_node`` pipeline, endpointing,
VAD-mode interruption, ``_user_turn_completed_impl`` cancelling the current speech, the
transcription synchroniser and playback accounting), and Diski 9's own ``LucyVoiceAgent``,
``VoiceController``, ``TurnSpeech`` and ``UtteranceGate``.

What is a stand-in (and therefore NOT evidence about the real provider or browser):
- ``ScriptedMic``: the owner's speech is scripted as VAD and recognition events with set
  durations; no audio is recognised. Endpointing therefore follows the script, not
  Deepgram's or Silero's timing.
- ``FakeTurnDetector``: replaces the pinned multilingual model (which needs LiveKit's
  inference process); it answers "finished" (probability 1.0) unless told otherwise.
- ``FakeTTS``: silent PCM, ``SECONDS_PER_CHAR`` per character; no provider.
- ``FakeAudioOutput``: plays captured audio in (scaled) real time and reports
  ``playback_started`` / ``playback_finished`` as LiveKit's room output does; it is not
  WebRTC and not a browser.
- ``FakeBridge``: replaces the room's ``TextBridge`` + turn engine. It holds a lock (single
  flight, as the real bridge), takes a scripted time, and answers through the same
  ``StreamSink`` calls (``reply``) the engine makes. No model, no ledger, no network.
- ``FakeMeter``: always listening and always authorises; no reservations.

Nothing here contacts a network service or a provider (checked by the tests: the session
has no room and every plugin is local).
"""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from dataclasses import dataclass, field

from livekit import rtc
from livekit.agents import APIConnectOptions, stt, tts, vad
from livekit.agents.voice import io as lk_io

SAMPLE_RATE = 24000
FRAME_S = 0.01
SECONDS_PER_CHAR = 0.004  # scaled speech: a 250-character reply plays for 1 s
VAD_STEP_S = 0.05
# the synchroniser paces text at a human speaking rate (about 0.06 s a character); harness
# speech plays at SECONDS_PER_CHAR, so text is paced faster by the same ratio
SYNC_SPEED = 15.0
DEFAULT_CONN = APIConnectOptions()


# ------------------------------------------------------------------ the microphone script
class ScriptedMic:
    """Shared by the fake VAD and STT streams: ``say`` scripts one utterance."""

    def __init__(self):
        self.vad_streams: list[FakeVADStream] = []
        self.stt_streams: list[FakeSTTStream] = []

    def _vad(self, ev: vad.VADEvent) -> None:
        for s in list(self.vad_streams):
            with contextlib.suppress(Exception):
                s._event_ch.send_nowait(ev)

    def _stt(self, ev: stt.SpeechEvent) -> None:
        for s in list(self.stt_streams):
            with contextlib.suppress(Exception):
                s._event_ch.send_nowait(ev)

    async def say(self, text: str, duration: float = 0.8, *, final_delay: float = 0.05) -> None:
        """VAD start, speech for ``duration`` (inference events every 50 ms, so VAD-mode
        interruption fires after LiveKit's minimum interruption duration), VAD end, then the
        final transcript and recognition end-of-speech."""
        t0 = time.time()
        self._vad(vad.VADEvent(type=vad.VADEventType.START_OF_SPEECH, samples_index=0,
                               timestamp=t0, speech_duration=0.0, silence_duration=0.0,
                               speaking=True))  # fmt: skip
        self._stt(stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH))
        elapsed = 0.0
        half = False
        while elapsed < duration:
            await asyncio.sleep(VAD_STEP_S)
            elapsed += VAD_STEP_S
            self._vad(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, samples_index=0,
                                   timestamp=time.time(), speech_duration=elapsed,
                                   silence_duration=0.0, speaking=True, probability=0.9))  # fmt: skip
            if not half and elapsed >= duration / 2:
                half = True
                self._stt(stt.SpeechEvent(type=stt.SpeechEventType.INTERIM_TRANSCRIPT,
                                          alternatives=[stt.SpeechData(language="en",
                                                                       text=text)]))  # fmt: skip
        end = time.time()
        self._vad(vad.VADEvent(type=vad.VADEventType.END_OF_SPEECH, samples_index=0,
                               timestamp=end, speech_duration=duration, silence_duration=0.0,
                               speaking=False))  # fmt: skip
        await asyncio.sleep(final_delay)
        self._stt(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT,
                                  alternatives=[stt.SpeechData(language="en", text=text,
                                                               confidence=0.99)]))  # fmt: skip
        self._stt(stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH))
        # silence after speech, so VAD-based endpointing sees the owner stopped
        for _ in range(4):
            await asyncio.sleep(VAD_STEP_S)
            self._vad(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, samples_index=0,
                                   timestamp=time.time(), speech_duration=0.0,
                                   silence_duration=VAD_STEP_S, speaking=False,
                                   raw_accumulated_silence=1.0, probability=0.0))  # fmt: skip


class FakeVADStream(vad.VADStream):
    def __init__(self, v, mic: ScriptedMic):
        super().__init__(v)
        self.mic = mic
        mic.vad_streams.append(self)

    async def _main_task(self) -> None:
        try:
            async for _ in self._input_ch:  # consume audio; events come from the script
                pass
            await asyncio.Event().wait()
        finally:
            with contextlib.suppress(ValueError):
                self.mic.vad_streams.remove(self)


class FakeVAD(vad.VAD):
    def __init__(self, mic: ScriptedMic):
        super().__init__(capabilities=vad.VADCapabilities(update_interval=VAD_STEP_S))
        self.mic = mic

    def stream(self) -> vad.VADStream:
        return FakeVADStream(self, self.mic)


class FakeSTTStream(stt.RecognizeStream):
    def __init__(self, s, mic: ScriptedMic, conn_options):
        super().__init__(stt=s, conn_options=conn_options)
        self.mic = mic
        mic.stt_streams.append(self)

    async def _run(self) -> None:
        try:
            async for _ in self._input_ch:
                pass
            await asyncio.Event().wait()
        finally:
            with contextlib.suppress(ValueError):
                self.mic.stt_streams.remove(self)


class FakeSTT(stt.STT):
    def __init__(self, mic: ScriptedMic):
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=True))
        self.mic = mic

    async def _recognize_impl(self, buffer, *, language=None, conn_options=None):
        raise NotImplementedError

    def stream(self, *, language=None, conn_options: APIConnectOptions = DEFAULT_CONN):
        return FakeSTTStream(self, self.mic, conn_options)


class FakeTurnDetector:
    """Stands in for the pinned multilingual model (``predict_end_of_turn`` -> 1.0)."""

    def __init__(self):
        self.probability = 1.0

    @property
    def model(self) -> str:
        return "fake-eot"

    @property
    def provider(self) -> str:
        return "harness"

    async def unlikely_threshold(self, language) -> float | None:
        return 0.5

    async def supports_language(self, language) -> bool:
        return True

    async def predict_end_of_turn(self, chat_ctx, *, timeout=None) -> float:
        return self.probability


# ------------------------------------------------------------------ synthesis
class FakeChunkedStream(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(request_id=uuid.uuid4().hex, sample_rate=SAMPLE_RATE,
                                  num_channels=1, mime_type="audio/pcm")  # fmt: skip
        self._tts.synthesised.append(self.input_text)
        n = max(1, int(len(self.input_text) * SECONDS_PER_CHAR * SAMPLE_RATE))
        output_emitter.push(b"\x00\x00" * n)
        output_emitter.flush()


class FakeTTS(tts.TTS):
    def __init__(self):
        super().__init__(capabilities=tts.TTSCapabilities(streaming=False),
                         sample_rate=SAMPLE_RATE, num_channels=1)  # fmt: skip
        self.synthesised: list[str] = []

    def synthesize(self, text: str, *, conn_options: APIConnectOptions = DEFAULT_CONN):
        return FakeChunkedStream(tts=self, input_text=text, conn_options=conn_options)


# ------------------------------------------------------------------ audio I/O
class SilentMicInput(lk_io.AudioInput):
    """10 ms silent frames in real time (the scripted events carry the 'speech')."""

    def __init__(self):
        super().__init__(label="harness-mic")

    async def __anext__(self) -> rtc.AudioFrame:
        await asyncio.sleep(FRAME_S)
        n = int(SAMPLE_RATE * FRAME_S)
        return rtc.AudioFrame(b"\x00\x00" * n, SAMPLE_RATE, 1, n)


@dataclass
class Playback:
    started_at: float | None = None
    finished_at: float | None = None
    position: float = 0.0
    duration: float = 0.0
    interrupted: bool = False


class FakeAudioOutput(lk_io.AudioOutput):
    """Plays captured audio in real time and reports playback start/finish like LiveKit's
    room output (``_ParticipantAudioOutput``), including its pause capability: with pause
    supported, LiveKit pauses (rather than interrupts) on the owner's voice activity and
    resumes after its false-interruption timeout. ``clear_buffer`` ends the segment as
    interrupted at the position reached."""

    def __init__(self, *, can_pause: bool = True):
        super().__init__(label="harness-speaker",
                         capabilities=lk_io.AudioOutputCapabilities(pause=can_pause),
                         sample_rate=SAMPLE_RATE)  # fmt: skip
        self.segments: list[Playback] = []
        self._pending = 0.0
        self._task: asyncio.Task | None = None
        self._cleared = asyncio.Event()
        self.paused = False
        self.pauses = 0
        self.pause_times: list[float] = []

    def _new_segment(self) -> Playback:
        seg = Playback()
        self.segments.append(seg)
        return seg

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        if self._pending == 0.0 and (self._task is None or self._task.done()):
            self._new_segment()
        self._pending += frame.samples_per_channel / frame.sample_rate

    def flush(self) -> None:
        super().flush()
        if not self.segments or self.segments[-1].finished_at is not None or \
                (self._task is not None and not self._task.done()):  # fmt: skip
            self._new_segment()
        seg, dur = self.segments[-1], self._pending
        self._pending = 0.0
        seg.duration = dur
        self._cleared = asyncio.Event()
        self._task = asyncio.ensure_future(self._play(seg, dur, self._cleared))

    async def _play(self, seg: Playback, dur: float, cleared: asyncio.Event) -> None:
        pos = 0.0
        started = False
        while pos < dur and not cleared.is_set():
            await asyncio.sleep(FRAME_S)
            if self.paused:
                continue
            if not started and dur > 0:
                started = True
                seg.started_at = time.time()
                self.on_playback_started(created_at=seg.started_at)
            pos += FRAME_S
        seg.position = min(dur, pos)
        seg.interrupted = cleared.is_set()
        seg.finished_at = time.time()
        self.on_playback_finished(playback_position=seg.position, interrupted=seg.interrupted)

    def clear_buffer(self) -> None:
        self.paused = False
        if self._task is not None and not self._task.done():
            self._cleared.set()
        elif self._pending:
            # captured but never flushed: end it as interrupted at position 0
            seg = self.segments[-1]
            self._pending = 0.0
            seg.finished_at, seg.interrupted = time.time(), True
            self.on_playback_finished(playback_position=0.0, interrupted=True)

    def pause(self) -> None:
        self.paused = True
        self.pauses += 1
        self.pause_times.append(time.time())

    def resume(self) -> None:
        self.paused = False


class CapturedText(lk_io.TextOutput):
    """The end of the transcription chain (the room's text stream in production)."""

    def __init__(self):
        super().__init__(label="harness-text", next_in_chain=None)
        self.chunks: list[str] = []

    async def capture_text(self, text: str) -> None:
        self.chunks.append(text)

    def flush(self) -> None:
        pass


# ------------------------------------------------------------------ the engine stand-in
@dataclass
class FakeTurn:
    text: str
    turn: int
    started: float = 0.0
    finished: float = 0.0
    status: str = ""
    replied: bool = False


@dataclass
class FakeBridge:
    """The room's TextBridge + engine, scripted: one turn at a time (the room lock), each
    taking ``think_s(text)`` and answering ``answer(text)`` through ``sink.reply`` unless
    superseded first. No provider, no ledger."""

    think_s: float = 1.0
    answer_chars: int = 250
    turns: list[FakeTurn] = field(default_factory=list)
    notices: list[tuple] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    think_for: dict = field(default_factory=dict)  # text -> seconds (overrides think_s)
    fail: dict = field(default_factory=dict)  # text -> "failed" | "refused" (K2)
    calls: int = 0  # analytical operations started (stands in for model calls)

    async def on_voice(self, text, *, sink, superseded, context=None, turn=None, withhold=None):
        t = FakeTurn(text=text, turn=turn or 0)
        self.turns.append(t)
        async with self.lock:
            t.started = time.time()
            if superseded():
                t.status, t.finished = "superseded", time.time()
                return {"status": "superseded", "reason": "superseded"}
            self.calls += 1
            await asyncio.sleep(self.think_for.get(text, self.think_s))
            t.finished = time.time()
            if text in self.fail:
                t.status = self.fail[text]
                return {"status": self.fail[text], "reason": "model_failed"
                        if self.fail[text] == "failed" else "runaway_guard",
                        "text": "Lucy couldn't get an answer just now."}  # fmt: skip
            reply = answer_text(text, self.answer_chars)
            if superseded():
                # the engine's own rule: a single-call answer superseded mid-call still
                # completes; its text is not given to the sink
                t.status = "completed"
                return {"status": "completed", "text": reply}
            sink.reply(reply)
            t.status, t.replied = "completed", True
            return {"status": "completed", "text": reply}

    async def record_notice(self, text, marks, fixture_id=None):
        self.notices.append((text, marks, fixture_id))


def answer_text(text: str, chars: int) -> str:
    """Whole sentences of about 50 characters, numbered, up to ``chars``."""
    out, n = [], 1
    while sum(len(x) + 1 for x in out) < chars:
        out.append(f"Point {n} of the answer to {len(text)} letters is here and clear.")
        n += 1
    return " ".join(out)


class FakeMeter:
    listening = True
    exclusive = None
    on_event = None
    tts_chars = 0  # characters authorised for synthesis (K2: redelivery is metered)
    tts_limit: int | None = None

    def admit_audio(self, seconds: float) -> bool:
        return True

    def authorise_tts(self, chars: int) -> bool:
        if self.tts_limit is not None and self.tts_chars + chars > self.tts_limit:
            return False
        self.tts_chars += chars
        return True

    def start_listening(self) -> None:
        self.listening = True

    def stop_listening(self) -> None:
        pass

    def tick(self):
        return None

    def close(self) -> None:
        pass


# ------------------------------------------------------------------ assembly
class EventLog:
    """Stands in for ``voice_timeline.Timeline``: keeps every event the code emits,
    including names the real timeline would drop, so tests can compare the two."""

    def __init__(self, timeline=None):
        self.events: list[tuple[str, dict]] = []
        self.timeline = timeline  # an optional real Timeline written alongside

    def event(self, name: str, /, **fields) -> None:
        self.events.append((name, fields))
        if self.timeline is not None:
            self.timeline.event(name, **fields)

    def names(self) -> list[str]:
        return [n for n, _ in self.events]


class Recorder:
    """Every SDK and controller event the harness sees, in order (names and ids only)."""

    def __init__(self):
        self.t0 = time.time()
        self.rows: list[tuple] = []

    def add(self, *row) -> None:
        self.rows.append((round(time.time() - self.t0, 3), *row))

    def names(self) -> list[str]:
        return [r[1] for r in self.rows]


async def build(*, bridge: FakeBridge | None = None, timeline=None, min_interruption=0.5,
                min_words: int = 0, meter: FakeMeter | None = None,
                endpointing=(0.5, 3.0), can_pause: bool = True):  # fmt: skip
    """A started real ``AgentSession`` with Diski 9's ``LucyVoiceAgent`` and controller."""
    from livekit.agents import AgentSession

    from diski9.lucy.voice import VoiceController
    from diski9.lucy.voice_worker import classes, install_turn_gate, watch_session_states

    mic = ScriptedMic()
    bridge = bridge or FakeBridge()
    meter = meter or FakeMeter()
    rec = Recorder()
    log = timeline if isinstance(timeline, EventLog) else EventLog(timeline)
    states: list[dict] = []

    def publish(p):
        states.append(p)

    controller = VoiceController(bridge=bridge, meter=meter, publish_state=publish,
                                 set_audio_input=lambda on: None, clock=time.monotonic,
                                 event=log.event, wall=time.time)  # fmt: skip
    speaker = FakeAudioOutput(can_pause=can_pause)
    tts_ = FakeTTS()
    session = AgentSession(
        stt=FakeSTT(mic), vad=FakeVAD(mic), llm=classes()["EngineLLM"](), tts=tts_, tools=[],
        turn_handling={
            "turn_detection": FakeTurnDetector(),
            "interruption": {"enabled": True, "mode": "vad", "min_words": min_words},
            "endpointing": {"min_delay": endpointing[0], "max_delay": endpointing[1]},
        },
        preemptive_generation=False,
        min_interruption_duration=min_interruption,
    )  # fmt: skip
    session.input.audio = SilentMicInput()
    # as RoomIO does (sync_transcription on): LiveKit's TranscriptSynchronizer wraps the
    # audio and text outputs, so an interrupted reply reports only the text played so far
    from livekit.agents.voice.transcription import TranscriptSynchronizer

    texts = CapturedText()
    sync = TranscriptSynchronizer(next_in_chain_audio=speaker, next_in_chain_text=texts,
                                  speed=SYNC_SPEED)  # fmt: skip
    session.output.audio = sync.audio_output
    session.output.transcription = sync.text_output

    @session.on("speech_created")
    def _created(ev):
        h = ev.speech_handle
        rec.add("speech_created", h.id, ev.source, ev.user_initiated)
        h.add_done_callback(lambda hh: rec.add("speech_done", hh.id, hh.interrupted))

    @session.on("agent_state_changed")
    def _agent(ev):
        rec.add("agent_state", ev.new_state)

    @session.on("user_state_changed")
    def _user(ev):
        rec.add("user_state", ev.new_state)

    @session.on("user_input_transcribed")
    def _tr(ev):
        if ev.is_final:
            rec.add("final_transcript")

    binder = watch_session_states(session, controller)  # production wiring (voice_worker)
    agent = classes()["LucyVoiceAgent"](controller, meter, lambda: None)
    agent.binder = binder
    await session.start(agent, record=False)
    gate = install_turn_gate(session, controller, log)  # production wiring
    _trace_llm_node(agent, session, rec)
    await controller.set_mode("talk")
    return Harness(session=session, controller=controller, bridge=bridge, mic=mic,
                   speaker=speaker, tts=tts_, rec=rec, states=states, agent=agent,
                   log=log, gate_installed=gate)  # fmt: skip


def _trace_llm_node(agent, session, rec: Recorder) -> None:
    """Records each ``llm_node`` start: the handle LiveKit runs it under (its private
    context variable, via ``sdk_compat``) and what the public ``current_speech`` says."""
    from diski9.lucy.sdk_compat import context_speech_handle

    inner = agent.llm_node

    async def node(chat_ctx, tools, model_settings):
        handle, _ = context_speech_handle()
        try:
            cur = session.current_speech
        except RuntimeError:
            cur = None
        rec.add("llm_node_start", getattr(handle, "id", None), getattr(cur, "id", None))
        async for chunk in inner(chat_ctx, tools, model_settings):
            yield chunk

    agent.llm_node = node


@dataclass
class Harness:
    session: object
    controller: object
    bridge: FakeBridge
    mic: ScriptedMic
    speaker: FakeAudioOutput
    tts: FakeTTS
    rec: Recorder
    states: list
    agent: object
    log: EventLog
    gate_installed: bool

    def playback_reports(self) -> list:
        """What the controller was told about playback (``on_playback_finished``)."""
        return self.controller.timelines

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.session.aclose(), 5)

    async def settle(self, seconds: float) -> None:
        await asyncio.sleep(seconds)
