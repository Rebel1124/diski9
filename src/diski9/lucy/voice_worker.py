"""The Talk adapter: LiveKit ``AgentSession`` for audio only (CP9.8 Stage B, owner D1).

``worker.entrypoint`` hands a job whose verified handoff says ``m == "talk"`` here; every
other job stays on the CP9.6 text path (no audio). This module is imported only then, so
Chat and the web app never need the voice packages (``lucy-voice`` extra).

What LiveKit does here: receive the owner's microphone (only the participant the signed
handoff names), voice activity detection (local Silero), the pinned local turn detector
(D8), Deepgram recognition with ``mip_opt_out`` and the accepted keyterms, Cartesia
synthesis in the accepted voice, playback and barge-in (``vad`` mode, as accepted).

What LiveKit does NOT do: think. The session's LLM is :class:`EngineLLM`, an inert marker
that raises if anything ever asks it for a completion (no provider, no tools, no
instructions). :meth:`LucyVoiceAgent.llm_node` passes the recognised utterance to the
:class:`~diski9.lucy.voice.VoiceController`, which runs the existing turn engine through
the room's ``TextBridge`` - the same lock, tools, limits, reservation, history and cards as
Chat. ``tts_node`` forwards text to Cartesia only after the
:class:`~diski9.lucy.voice_budget.VoiceMeter` has covered its characters.

Not unit-tested against a LiveKit server (no paid or live call is authorised in Stage B);
the transport-independent behaviour is tested offline in ``lucy.voice`` and the wiring
here is checked against the installed SDK's signatures (``tests/test_cp98b_voice_worker``).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
from datetime import UTC, datetime

from . import voice_log
from .voice import TurnTimeline, VoiceController, authorised_text, listening_stt
from .voice_budget import (
    SESSION_STARTED_ENV,
    VoiceLimits,
    VoiceMeter,
    VoiceRefused,
    limits_from_env,
    session_tts_used,
)
from .voice_config import VOICE_FEATURE, VoiceConfig, VoiceUnavailable, require_talk
from .voice_config import message as voice_message
from .voice_timeline import Timeline

log = logging.getLogger(__name__)

STATE_TOPIC = "lucy.voice"  # interaction states (content-free JSON) to the browser
RECONNECT_GRACE_S = 30  # a dropped window may rejoin the same room within this
RPC = (
    "lucy.set_mode",
    "lucy.mute",
    "lucy.stop_speaking",
    "lucy.wait",  # K5: the on-screen Wait (the same pause as saying "wait")
    "lucy.resume",  # K5: the on-screen Resume (exactly "go on")
    "lucy.renew",
    "lucy.end",
    "lucy.playout",  # content-free browser timings (Gate L1 timeline)
    "lucy.context",  # C1: the page's selected match (validated, acknowledged, ordered)
    "lucy.verbal_result",  # Stage D: the web process's outcome of a relayed confirmation
    "lucy.announce",  # Stage D: completion outcomes of paid actions (codes and labels)
)
KEYS = ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY")
_CLASSES: dict = {}

# C2 (Gate L1 retry finding R2): the turn detector runs in LiveKit's inference process,
# which the worker creates at start only for runners already registered. Registration
# happens when the plugin module is imported, so the worker imports it before it starts
# (``prepare_worker``) and every Talk room checks the executor before any audio.
TURN_RUNNER = "lk_end_of_utterance_multilingual"
REMOTE_EOT_ENV = "LIVEKIT_REMOTE_EOT_URL"  # would send transcripts to a remote service
DETECTOR_MAX_FAILURES = 3  # consecutive prediction failures that stop Talk (fail closed)
KEYTERM_SETTLE_S = 1.5  # WP-E: quiet this long before the recogniser reconnects
KEYTERM_UNSETTLED_MAX_S = 10.0  # an interim with no final is not waited on beyond this
DETECTOR_PROBE_TEXT = "Hello."  # fixed synthetic warm-up text; never the owner's words


def prepare_worker(server) -> None:  # pragma: no cover - LiveKit (checked by build_check)
    """Before the worker starts (Talk switched on): register the local turn detector so
    LiveKit creates its inference process, and preload voice activity detection in each
    job process (``prewarm``) instead of loading it on the event loop at Talk start."""
    turn_detector_ready()
    server.setup_fnc = prewarm


def turn_detector_ready() -> list[str]:
    """Import the pinned local detector (registering its runner) and confirm it: the
    runner is registered, and no remote end-of-turn service is configured. Raises
    :class:`VoiceUnavailable` otherwise. Returns the registered runner names."""
    if os.environ.get(REMOTE_EOT_ENV):
        raise VoiceUnavailable("turn_detector")  # D8: local detection only
    try:
        import livekit.plugins.turn_detector.multilingual  # noqa: F401 - registers the runner
        from livekit.agents.inference_runner import _InferenceRunner
    except ImportError:
        raise VoiceUnavailable("turn_detector") from None
    names = sorted(_InferenceRunner.registered_runners)
    if TURN_RUNNER not in names:
        raise VoiceUnavailable("turn_detector")
    return names


def detector_selfcheck() -> dict:
    """Launcher preflight (``--voice``): the pinned detector's runner is registered and its
    model files are on this machine (local only; nothing is downloaded), and it separates a
    complete question from an unfinished one on fixed synthetic sentences - the same model
    and inference code the worker's inference process runs. Raises VoiceUnavailable."""
    import json as _json

    turn_detector_ready()
    from livekit.plugins.turn_detector.multilingual import _EUORunnerMultilingual

    runner = _EUORunnerMultilingual()
    try:
        runner.initialize()
    except Exception:  # noqa: BLE001 - model files missing or unreadable
        raise VoiceUnavailable("turn_detector") from None

    def p(text: str) -> float:
        out = runner.run(_json.dumps({"chat_ctx": [{"role": "user", "content": text}]})
                         .encode())  # fmt: skip
        return float(_json.loads(out)["eou_probability"])

    done = p(SELFCHECK_COMPLETE)
    open_ = p(SELFCHECK_UNFINISHED)
    if not done > SELFCHECK_THRESHOLD > open_:
        raise VoiceUnavailable("turn_detector")
    return {"complete": round(done, 4), "unfinished": round(open_, 4)}


SELFCHECK_COMPLETE = "What do Power and Tempo say about this match?"
SELFCHECK_UNFINISHED = "What do Power and Tempo say about the"
SELFCHECK_THRESHOLD = 0.011  # the model's published English threshold (languages.json)


def prewarm(proc) -> None:  # pragma: no cover - runs in a LiveKit job process
    """Module level (pickled by name, like the entrypoint): load Silero VAD once."""
    proc.userdata["vad"] = _vad()


class EndpointingProbe:
    """CP9.8 WP-A: content-free end-of-turn instrumentation (numbers and codes only).

    The pinned SDK (1.9.1) decides the endpointing delay from the detector's probability
    and the language's "unlikely" threshold: below it, the maximum delay; otherwise the
    minimum (``audio_recognition._bounce_eou_task``). It exposes neither as a session event
    for a local detector, so the guarded detector reports both here, and the path is
    derived by the SDK's own rule. The SDK's trigger (voice activity or transcript) and the
    delay it actually waited are not exposed: not measured. A turn committed with no
    prediction since the previous commit (no transcript yet, or manual) is labelled
    ``no_prediction``."""

    def __init__(self, event=None, clock=time.monotonic):
        self.event, self.clock = event, clock
        self._p: float | None = None
        self._at: float | None = None
        self._inference_s: float | None = None
        self._failed = False
        self.last: dict | None = None
        self.predictions = 0

    def predicted(self, p: float | None, inference_s: float, *, failed: bool = False) -> None:
        self._p, self._at = p, self.clock()
        self._inference_s, self._failed = inference_s, failed
        self.predictions += 1
        if failed:
            self._emit(None)

    def threshold(self, t: float | None) -> None:
        if self._at is not None and not self._failed:
            self._emit(t)

    def _emit(self, t: float | None) -> None:
        p = self._p
        if self._failed or p is None:
            path = "failed"
        elif t is None:
            path = "no_threshold"
        else:
            path = "max_delay" if p < t else "min_delay"  # the SDK's rule
        self.last = {"probability": None if p is None else round(float(p), 4),
                     "threshold": None if t is None else round(float(t), 4),
                     "path": path, "at": self._at}  # fmt: skip
        if self.event is not None:
            with contextlib.suppress(Exception):
                self.event("endpointing", phase="prediction", probability=self.last["probability"],
                           threshold=self.last["threshold"], path=path,
                           inference_s=round(self._inference_s or 0.0, 3))  # fmt: skip

    def take(self, now: float) -> dict:
        """The latest prediction before this commit (consumed: one per commit)."""
        last, self.last = self.last, None
        if last is None:
            return {"probability": None, "threshold": None, "path": "no_prediction",
                    "age_s": None}  # fmt: skip
        age = None if last.get("at") is None else round(now - last["at"], 3)
        return {
            "probability": last["probability"],
            "threshold": last["threshold"],
            "path": last["path"],
            "age_s": age,
        }


class KeytermUpdater:
    """CP9.8 WP-E: keeps the recognition context (Deepgram keyterms) in step with the
    selected match. Changing keyterms closes the recogniser's connection and opens a new
    one, and the old connection is closed without being asked to finalise, so a result
    still in flight on it would be lost. A new list is therefore applied only when
    recognition is settled (WP-E verification):

    * the owner is not speaking (LiveKit), and has been quiet for ``KEYTERM_SETTLE_S``;
    * no question is held by the speech-state gate (an unfinished question keeps the
      connection that is recognising it);
    * the last transcript was final (no interim result awaiting its final);
    * the updater is open (Talk not ended).

    Otherwise the newest list waits and is re-tried on every controller tick and quiet
    moment. Requests carry tickets: a list worked out for an older match selection can
    never overwrite a newer one. Audio spoken while the new connection opens is queued by
    the SDK and sent on it (not discarded). An update cannot commit, hold or dispatch a
    turn: it touches only the recogniser. Content-free events: counts only, never the
    terms."""

    def __init__(self, stt, is_speaking, event=None, initial=None, *, busy=None,
                 clock=time.monotonic):  # fmt: skip
        self.stt, self.is_speaking, self.event = stt, is_speaking, event
        self.busy = busy or (lambda: False)
        self.clock = clock
        self.current = list(initial or [])
        self.pending: list | None = None
        self.closed = False
        self._ticket = 0
        self._quiet_at: float | None = None  # None: not yet seen quiet since activity
        self._unsettled_at: float | None = None  # an interim awaiting its final

    def ticket(self) -> int:
        """A new request for the current selection; any older request becomes stale."""
        self._ticket += 1
        return self._ticket

    def want(self, terms: list, ticket: int | None = None) -> None:
        if self.closed:
            return
        if ticket is not None and ticket != self._ticket:
            self._note("stale", len(terms))  # a newer selection has been asked for
            return
        if list(terms) == self.current:
            self.pending = None  # back to what is in use: nothing to do
            return
        self.pending = list(terms)
        self._note("pending")
        self.try_apply()

    def heard(self, is_final: bool, text: str | None = "") -> None:
        """A transcript from the recogniser (content is not kept)."""
        now = self.clock()
        if is_final:
            self._unsettled_at = None
        elif (text or "").strip():
            self._unsettled_at = now
        self._quiet_at = None if self.is_speaking() else now

    def quiet(self) -> None:
        """The owner stopped speaking (LiveKit): the settle period starts now."""
        self._quiet_at = self.clock()
        self.try_apply()

    def blocked(self) -> str | None:
        """Why a pending list cannot be applied now (None: it can)."""
        now = self.clock()
        if self.is_speaking():
            self._quiet_at = None
            return "speaking"
        if self._quiet_at is None:
            self._quiet_at = now  # first sight of quiet (e.g. at start): settle from here
        if self.busy():
            return "held_question"
        if (self._unsettled_at is not None
                and now - self._unsettled_at < KEYTERM_UNSETTLED_MAX_S):  # fmt: skip
            return "recognising"
        if now - self._quiet_at < KEYTERM_SETTLE_S:
            return "settling"
        return None

    def try_apply(self) -> None:
        if self.closed or self.pending is None or self.blocked() is not None:
            return
        terms, self.pending = self.pending, None
        try:
            self.stt.update_options(keyterm=terms)
        except Exception:  # noqa: BLE001 - the previous list stays in use
            self._note("failed", len(terms))
            return
        self.current = terms
        self._note("applied")

    def close(self) -> None:
        """Talk ended: nothing further is applied."""
        if self.pending is not None:
            self._note("cancelled", len(self.pending))
        self.closed, self.pending = True, None

    def _note(self, phase: str, count: int | None = None) -> None:
        if self.event is not None:
            from .keyterms import ANALYTICAL_KEYTERMS, FOOTBALL_KEYTERMS

            terms = self.pending if phase == "pending" else self.current
            base = set(FOOTBALL_KEYTERMS) | set(ANALYTICAL_KEYTERMS)
            with contextlib.suppress(Exception):
                self.event("keyterms", phase=phase,
                           count=count if count is not None else len(terms or ()),
                           dynamic=sum(1 for t in (terms or ()) if t not in base)
                           if phase in ("pending", "applied") else 0)  # fmt: skip


class DetectorHealth:
    """C2: the turn detector's health during a Talk session. A failed prediction is
    answered with a conservative "not finished" (LiveKit then waits the maximum endpointing
    delay instead of committing at a 0.5 s pause - the R2 fragmentation); the owner is told
    once; ``DETECTOR_MAX_FAILURES`` failures in a row stop Talk."""

    def __init__(self, on_degraded, on_failed, limit: int = DETECTOR_MAX_FAILURES):
        self.on_degraded, self.on_failed, self.limit = on_degraded, on_failed, limit
        self.failures = 0
        self.total_failures = 0
        self.told = False

    def ok(self) -> None:
        self.failures = 0

    def failed(self) -> None:
        self.failures += 1
        self.total_failures += 1
        if not self.told:
            self.told = True
            with contextlib.suppress(Exception):
                self.on_degraded()
        if self.failures >= self.limit:
            with contextlib.suppress(Exception):
                self.on_failed()


def install_backchannel_gate(session, should_pass, on_pass=lambda: None) -> bool:
    """C3: while Lucy is speaking or preparing an answer (a speech is current and not
    interrupted), a recognised utterance that ``should_pass`` (a closed list of
    acknowledgements and "go on") does not take the turn: Lucy's paused speech resumes,
    exactly as LiveKit does for an interruption below its minimum word count. Commands
    ("stop", "wait") and everything else take the turn as before. Returns False (and
    changes nothing) when the pinned SDK does not have the expected shape; the controller
    then still keeps such an utterance from starting a paid turn."""
    activity = getattr(session, "_activity", None)
    orig = getattr(activity, "on_end_of_turn", None)
    if activity is None or orig is None or not hasattr(activity, "_current_speech"):
        return False

    def gated(info):
        try:
            speech = getattr(activity, "_current_speech", None)
            text = getattr(info, "new_transcript", "") or ""
            if speech is not None and not getattr(speech, "interrupted", True) \
                    and should_pass(text):  # fmt: skip
                cancel = getattr(activity, "_cancel_preemptive_generation", None)
                if cancel is not None:
                    with contextlib.suppress(Exception):
                        cancel()
                with contextlib.suppress(Exception):
                    on_pass()
                return False
        except Exception:  # noqa: BLE001 - never block a turn on our own error
            log.warning("lucy voice: back-channel check failed; the turn proceeds")
        return orig(info)

    activity.on_end_of_turn = gated
    return True


def provider_keys() -> dict:
    """The two voice keys from the worker's environment (never logged, never sent to the
    browser). Missing keys fail closed: Talk is unavailable, Chat continues."""
    keys = {k: os.environ.get(k, "") for k in KEYS}
    if not all(keys.values()):
        raise VoiceUnavailable("unavailable")
    return keys


def classes():
    """LiveKit subclasses, built on first use (the voice packages are optional)."""
    if _CLASSES:
        return _CLASSES
    from livekit.agents import Agent, llm

    class EngineLLM(llm.LLM):
        """Inert: Lucy's turns run on the existing engine (D1). Never contacts anything."""

        @property
        def model(self) -> str:
            return "lucy-engine"

        @property
        def provider(self) -> str:
            return "diski9"

        def chat(self, *args, **kwargs):
            raise RuntimeError("the LiveKit LLM is never used for Lucy: turns run on the "
                               "Diski 9 engine")  # fmt: skip

    class LucyVoiceAgent(Agent):
        def __init__(self, controller: VoiceController, meter: VoiceMeter, on_refused,
                     on_uncovered=lambda: None):  # fmt: skip
            super().__init__(instructions="", tools=[])  # the engine holds both
            self.controller, self.meter, self.on_refused = controller, meter, on_refused
            self.on_uncovered = on_uncovered

        async def llm_node(self, chat_ctx, tools, model_settings):
            msg = _last_user_message(chat_ctx)
            if msg is None:
                return
            text, msg_id, ended = msg
            # WP-A: durations on the monotonic clock; LiveKit's speech end is wall-clock
            # and only ever compared with wall-clock times
            tl = TurnTimeline(clock=time.monotonic, wall=time.time)
            if ended is not None:
                tl.mark_wall("speech_end", ended)
            # K2: this node's speech handle, from ``speech_created`` checked against the
            # handle LiveKit runs the node under (``voice_binding``); never current_speech
            binder = getattr(self, "binder", None)
            binding = binder.bind_reply() if binder is not None else None
            async for chunk in self.controller.respond(text, segment_id=msg_id, timeline=tl,
                                                       binding=binding):  # fmt: skip
                yield chunk

        async def stt_node(self, audio, model_settings):
            """6.1: audio reaches Deepgram only while a reserved block covers it; and
            (Gate L1 readiness) the Deepgram stream itself is open only while listening,
            so no idle connection time falls outside the reserved, wall-clock blocks."""

            def inner(frames):
                return Agent.default.stt_node(self, frames, model_settings)

            async for ev in listening_stt(audio, self.meter, inner, self.on_uncovered):
                yield ev

        async def tts_node(self, text, model_settings):
            gated = authorised_text(text, self.meter, self.on_refused)
            async for frame in Agent.default.tts_node(self, gated, model_settings):
                yield frame

    from livekit.plugins.turn_detector.multilingual import MultilingualModel

    class GuardedTurnDetector(MultilingualModel):
        """D8's pinned local detector; C2: a failed prediction never becomes LiveKit's
        silent 0.5 s commit - it is reported and answered with "not finished"."""

        def __init__(self, health: DetectorHealth, probe: EndpointingProbe | None = None):
            super().__init__()
            self.health = health
            self.probe = probe

        async def predict_end_of_turn(self, chat_ctx, *, timeout: float | None = 3):
            began = time.monotonic()
            try:
                p = await super().predict_end_of_turn(chat_ctx, timeout=timeout)
            except Exception:  # noqa: BLE001 - the executor or model failed
                log.warning("lucy voice: end-of-turn prediction failed")
                self.health.failed()
                probe = getattr(self, "probe", None)  # diagnostics only: never required
                if probe is not None:
                    probe.predicted(None, time.monotonic() - began, failed=True)
                return 0.0
            self.health.ok()
            probe = getattr(self, "probe", None)
            if probe is not None:
                probe.predicted(p, time.monotonic() - began)
            return p

        async def unlikely_threshold(self, language):
            t = await super().unlikely_threshold(language)
            probe = getattr(self, "probe", None)
            if probe is not None:  # WP-A: LiveKit asks for it right after predicting
                probe.threshold(t)
            return t

    _CLASSES.update(
        EngineLLM=EngineLLM, LucyVoiceAgent=LucyVoiceAgent, GuardedTurnDetector=GuardedTurnDetector
    )
    return _CLASSES


def _last_user_message(chat_ctx):
    """(text, id, stopped_speaking_at) of the newest user message, or None."""
    for item in reversed(list(getattr(chat_ctx, "items", []) or [])):
        if getattr(item, "type", None) == "message" and getattr(item, "role", None) == "user":
            text = getattr(item, "text_content", None) or ""
            metrics = getattr(item, "metrics", None) or {}
            return text, getattr(item, "id", None), metrics.get("stopped_speaking_at")
    return None


def build_session(cfg: VoiceConfig, vad, keys: dict, limits: VoiceLimits, detector=None):
    """The AgentSession with the accepted CP9.1(b) configuration and no LLM of its own.
    ``detector`` is the room's guarded turn detector (C2); without one, the plain pinned
    model (offline signature checks only)."""
    from livekit.agents import AgentSession, APIConnectOptions
    from livekit.agents.voice.agent_session import SessionConnectOptions
    from livekit.plugins import cartesia, deepgram
    from livekit.plugins.turn_detector.multilingual import MultilingualModel

    stt = deepgram.STT(**cfg.deepgram_options(), api_key=keys["DEEPGRAM_API_KEY"])
    tts = cartesia.TTS(model=cfg.tts_model, language=cfg.tts_language, voice=cfg.voice_id,
                       api_key=keys["CARTESIA_API_KEY"])  # fmt: skip
    turn_handling = {
        "turn_detection": detector if detector is not None else MultilingualModel(),  # D8
        "interruption": {"enabled": True, "mode": cfg.interruption_mode},
        "endpointing": {"min_delay": cfg.min_endpointing_s, "max_delay": cfg.max_endpointing_s},
    }
    return AgentSession(
        stt=stt, vad=vad, llm=classes()["EngineLLM"](), tts=tts, tools=[],
        turn_handling=turn_handling,
        preemptive_generation=False,  # a speculative turn would be a paid, reserved turn
        min_interruption_duration=cfg.min_interruption_s,
        user_away_timeout=float(limits.idle_s),
        # 6.2: a retried synthesis would resend text the meter authorised once - never
        # retry (fail closed: the reply stays on screen). Recognition retries resend no
        # audio (frames are consumed once from the stream's input), so they stay default.
        conn_options=SessionConnectOptions(tts_conn_options=APIConnectOptions(max_retry=0)),
    )  # fmt: skip


def meter_for(handler, bridge, owner, limits: VoiceLimits) -> VoiceMeter:
    """The room's meter over the authoritative ledger. Its authorisation runs before every
    voice reservation: a valid Talk handoff, the owner's current entitlement (research and
    voice) and the research authoriser."""
    from diski9.research_providers import voice_pricing
    from diski9.research_service.settings import require_runtime

    pricing = voice_pricing.approved(datetime.now(UTC).date())  # fails closed

    def authorise() -> None:
        if not bridge.talk_allowed():
            raise VoiceRefused("not_authorised")
        principal = handler.principal_for(owner.user_id) if handler.principal_for else None
        if principal is None or VOICE_FEATURE not in (getattr(principal, "features", ()) or ()):
            raise VoiceRefused("not_authorised")
        require_runtime(handler.runtime, owner)

    rt = handler.runtime
    repo = rt.repo_for(owner)
    try:  # K6: a new Talk room continues the evaluation session's synthesis count
        prior = session_tts_used(repo, owner.user_id, os.environ.get(SESSION_STARTED_ENV))
    except Exception:  # noqa: BLE001 - unknown use: no Talk (Chat continues)
        raise VoiceRefused("unavailable") from None
    return VoiceMeter(repo=repo, config=rt.config, clock=rt.clock,
                      monotonic=time.monotonic, owner_id=owner.user_id,
                      assistant=handler.assistant.key, pricing=pricing, authorise=authorise,
                      limits=limits, prior_tts_chars=prior)  # fmt: skip


async def talk_entrypoint(ctx, handler, metadata: str) -> None:  # pragma: no cover - LiveKit
    """Run one Talk room. Falls back to Chat (the text bridge) when Talk is unavailable."""
    from livekit.agents import AutoSubscribe
    from livekit.agents.voice import room_io

    from diski9.research_service.settings import TrustedOwner

    from .worker import CHAT_TOPIC, TextBridge

    voice_log.install()
    meta = handler.verify(metadata)
    owner = TrustedOwner(meta["u"], established_by="research_session")
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)

    async def send(text: str, topic: str) -> None:
        await ctx.room.local_participant.send_text(text, topic=topic)

    bridge = TextBridge(handler, metadata, send)

    def on_stream(reader, participant_identity):
        async def go():
            await bridge.on_message(participant_identity, await reader.read_all())

        asyncio.create_task(go())

    ctx.room.register_text_stream_handler(CHAT_TOPIC, on_stream)

    async def state(payload: dict) -> None:
        await send(json.dumps(payload), STATE_TOPIC)

    try:
        principal = handler.principal_for(owner.user_id) if handler.principal_for else None
        require_talk(principal, datetime.now(UTC).date())
        keys = provider_keys()
        cfg = VoiceConfig.from_env()
        limits = limits_from_env()  # K6: the launcher's evaluation allowance, capped
        meter = meter_for(handler, bridge, owner, limits)
        # C2: no Talk without a working local turn detector in this job process
        turn_detector_ready()
        if getattr(ctx, "inference_executor", None) is None:
            raise VoiceUnavailable("turn_detector")
        hooks: dict = {}
        health = DetectorHealth(lambda: hooks["degraded"](), lambda: hooks["failed"]())
        probe = EndpointingProbe()  # WP-A: its timeline is attached with the controller
        detector = classes()["GuardedTurnDetector"](health, probe)
        await detector_probe(detector, health)
        probe.last = None  # WP-A: the start-up check is not a turn's prediction
    except Exception as exc:  # noqa: BLE001 - Talk unavailable: Chat continues
        reason = getattr(exc, "reason", "unavailable")
        await state({"state": "unavailable", "mode": "chat", "reason": reason,
                     "message": voice_message(reason)})  # fmt: skip
        return

    session = build_session(cfg, ctx.proc.userdata.get("vad") or _vad(), keys, limits,
                            detector=detector)  # fmt: skip
    session.input.set_audio_enabled(False)  # nothing streams before a block is reserved
    keyterms = None  # WP-E: set once the controller exists (below)

    def set_audio(enabled: bool) -> None:
        session.input.set_audio_enabled(enabled)
        session.output.set_audio_enabled(enabled)

    from .exclusive import claim_talk, locks_for

    locks = locks_for(handler.runtime.repo_for(owner))
    timeline = Timeline.from_env()  # content-free; a file only in a launcher Talk session
    timeline.event("worker", state="talk_room")
    timeline_header(timeline)
    meter.on_event = timeline.event
    from .talk_context import TalkContext, stored_fixture

    talk_ctx = TalkContext(stored_fixture(handler.store))  # C1: nothing until the page says
    controller = VoiceController(bridge=bridge, meter=meter, publish_state=state,
                                 set_audio_input=set_audio, clock=time.monotonic,
                                 idle_s=limits.idle_s, renew_check=bridge.talk_allowed,
                                 claim=lambda: claim_talk(locks, owner.user_id),
                                 event=timeline.event, context=talk_ctx)  # fmt: skip
    from .owner_profile import for_owner

    controller.owner_name = for_owner(owner.user_id).preferred_name  # K3; never logged
    probe.event, probe.clock = timeline.event, controller.clock  # WP-A
    controller.endpointing = probe
    keyterms = wire_keyterms(session, controller, cfg.keyterms, timeline.event)  # WP-E

    def degraded() -> None:  # C2: said on screen once; Lucy waits longer before answering
        timeline.event("turn_detector", state="degraded")
        asyncio.ensure_future(
            state(
                {
                    "state": controller.state,
                    "mode": controller.mode,
                    "muted": controller.muted,
                    "notice": voice_message("turn_detector_degraded"),
                }
            )
        )

    def failed() -> None:  # C2: repeated failures stop Talk (fail closed; Chat continues)
        timeline.event("turn_detector", state="failed")
        asyncio.ensure_future(controller.stop("turn_detector"))

    hooks.update(degraded=degraded, failed=failed)

    paused = {"state": "paused", "reason": "budget",
              "message": "Lucy's voice paused: the allowance for speech is used up. Her full "
              "reply is on screen."}  # fmt: skip

    def refused() -> None:  # a visual notice: nothing further is synthesised
        controller.on_synthesis_refused()  # K2: what was refused is never counted as heard
        asyncio.ensure_future(state(paused | {"mode": controller.mode}))

    def uncovered() -> None:  # 6.1: frames were dropped; the next tick stops listening
        asyncio.ensure_future(controller.tick())

    agent = classes()["LucyVoiceAgent"](controller, meter, refused, uncovered)

    async def _gone() -> None:  # B1 + Gate L1 readiness: stop Talk, settle, leave the room
        await controller.stop("disconnected")
        meter.close()
        ctx.shutdown(reason="owner_left")

    from .worker import leave_when_owner_gone

    leave_when_owner_gone(ctx, owner.user_id, _gone, grace_s=RECONNECT_GRACE_S)

    agent.binder = watch_session_states(session, controller)

    async def rpc(data, method: str) -> str:
        try:
            body = json.loads(data.payload or "{}")
        except ValueError:
            body = {}
        if data.caller_identity != owner.user_id:
            return json.dumps({"ok": False})
        if method == "lucy.set_mode":
            ok = await controller.set_mode(body.get("mode", "chat"))
            return json.dumps({"ok": ok, "mode": controller.mode})
        if method == "lucy.mute":
            await controller.set_muted(bool(body.get("muted")))
            return json.dumps({"ok": True})
        if method == "lucy.stop_speaking":  # speech only: the analysis still finishes
            controller.stop_speaking(source="owner_control")
            session.interrupt()
            return json.dumps({"ok": True})
        if method == "lucy.wait":
            controller.wait_control()
            session.interrupt()
            return json.dumps({"ok": True})
        if method == "lucy.resume":
            return json.dumps({"ok": controller.resume_control()})
        if method == "lucy.renew":
            ok = bridge.renew(str(body.get("metadata", "")))
            timeline.event("renewal", ok=bool(ok))
            return json.dumps({"ok": ok})
        if method == "lucy.playout":  # numbers only; anything else is ignored
            return json.dumps({"ok": timeline.browser(body if isinstance(body, dict) else {})})
        if method == "lucy.verbal_result":  # Stage D: codes only; the offer must be ours
            if not bridge.talk_allowed() or not isinstance(body, dict):
                return json.dumps({"ok": False})
            ok = controller.on_verbal_result(str(body.get("n", ""))[:64],
                                             str(body.get("outcome", ""))[:40])  # fmt: skip
            return json.dumps({"ok": ok})
        if method == "lucy.announce":  # Stage D: spoken only while Talk is on and quiet
            if not bridge.talk_allowed() or not isinstance(body, dict):
                return json.dumps({"ok": False})
            events = body.get("events") if isinstance(body.get("events"), list) else []
            return json.dumps({"ok": True, "queued": controller.announce(events[:20])})
        if method == "lucy.context":  # C1: only under a valid Talk handoff
            if not bridge.talk_allowed():
                return json.dumps({"ok": False, "reason": "not_authorised"})
            ack = talk_ctx.update(body)
            timeline.event("context", state=ack["state"], ok=bool(ack["ok"]),
                           reason=ack.get("reason"))  # fmt: skip
            # WP-B: idempotent. Exactly one stop per genuine change of match (at its first
            # sign), none for a redraw or the change's own acknowledgement; a held question
            # for the old match is never dispatched. The answer being prepared still
            # completes and is saved to the match it was asked about.
            if ack.get("ok"):  # Stage D: offers for another match end with the change
                controller.on_context(talk_ctx.fixture_id)
            if ack.get("ok") and keyterms is not None:
                # WP-E: the recognition context follows the selected match (stored data
                # only; no API-Football call; applied once recognition is settled). The
                # ticket is taken before the lookup, so a slower lookup for an earlier
                # selection can never overwrite a newer one.
                ticket = keyterms.ticket()
                with contextlib.suppress(Exception):
                    keyterms.want(await asyncio.to_thread(match_keyterms, handler.store,
                                                          talk_ctx.fixture_id), ticket)  # fmt: skip
            if ack.get("reason") not in ("stale", "malformed"):
                live = controller.current is not None and controller.current.live()
                if talk_ctx.stop_needed(live or controller.pending is not None):
                    controller.stop_speaking(source="match_switch")
                    with contextlib.suppress(Exception):
                        session.interrupt()
            return json.dumps(ack)
        if method == "lucy.end":
            await controller.set_mode("chat")
            meter.close()
            ctx.shutdown(reason="ended")
            return json.dumps({"ok": True})
        return json.dumps({"ok": False})

    for name in RPC:
        ctx.room.local_participant.register_rpc_method(name, _named(rpc, name))

    options = room_io.RoomOptions(text_input=False, audio_input=True, audio_output=True,
                                  text_output=True, participant_identity=owner.user_id,
                                  close_on_disconnect=False)  # fmt: skip
    await session.start(agent, room=ctx.room, room_options=options, record=False)
    install_turn_gate(session, controller, timeline)

    async def ticker() -> None:
        while True:
            await asyncio.sleep(1.0)
            with contextlib.suppress(Exception):
                await controller.tick()
            with contextlib.suppress(Exception):
                keyterms.try_apply()  # WP-E: a list waiting for recognition to settle

    task = asyncio.create_task(ticker())

    async def stop() -> None:
        task.cancel()
        keyterms.close()  # WP-E: nothing is applied once Talk has ended
        with contextlib.suppress(Exception):
            await controller.stop("ended")
        meter.close()  # every open reservation settled on what was used

    ctx.add_shutdown_callback(stop)


def wire_keyterms(session, controller: VoiceController, initial, event) -> KeytermUpdater:
    """WP-E: the recognition-context updater and the session events it follows. Module
    level so the offline real-SDK harness exercises the same wiring."""
    updater = KeytermUpdater(getattr(session, "stt", None), lambda: controller.user_speaking,
                             event, initial=initial,
                             busy=lambda: controller.pending is not None,
                             clock=controller.clock)  # fmt: skip
    controller.on_quiet = updater.quiet

    @session.on("user_input_transcribed")
    def _heard(ev):  # whether recognition has settled; the words are not kept
        updater.heard(bool(getattr(ev, "is_final", False)), getattr(ev, "transcript", ""))

    return updater


def match_keyterms(store, fixture_id) -> list:
    """WP-E: the keyterms for the selected match (or for none), from stored data only."""
    from .keyterms import keyterms_for

    if fixture_id is None:
        return keyterms_for(None)
    from .context import ContextError, resolve_context

    try:
        return keyterms_for(resolve_context(store, int(fixture_id)))
    except ContextError:
        return keyterms_for(None)


def watch_session_states(session, controller: VoiceController):
    """The session events the controller follows (registered before ``session.start``).
    Module level since K1 so the offline real-SDK harness exercises the same wiring.
    Returns the room's :class:`~diski9.lucy.voice_binding.SpeechBinder` (K2), which the
    agent uses in ``llm_node``."""

    @session.on("user_state_changed")
    def _user(ev):
        if ev.new_state == "speaking":
            # WP-A: the utterance's start (wall-clock), so an earlier speech end is never
            # attributed to it
            at = getattr(ev, "speech_timestamp", None) or getattr(ev, "created_at", None)
            controller.note_speech_start(at)
            if session.agent_state in ("speaking", "thinking"):
                asyncio.ensure_future(controller.on_interrupt(time.time()))
        elif ev.old_state == "speaking" and ev.new_state != "speaking":
            # C5: the owner's speech end as voice activity detection timed it (LiveKit's
            # backdated ``speech_timestamp``); only without it, the state change itself,
            # which comes later (after VAD's silence period) and is labelled as such.
            # WP-A: ``note_speech_end`` sets ``controller.user_speech_end`` and gives it to
            # any turn LiveKit had already committed while the owner was still speaking
            at = getattr(ev, "speech_timestamp", None)
            controller.note_speech_end(
                at or getattr(ev, "created_at", None) or time.time(),
                "vad_speech_end" if at else "state_change",
            )

    from .voice_binding import SpeechBinder

    binder = SpeechBinder(event=controller.event)

    @session.on("speech_created")
    def _created(ev):  # K1: every LiveKit speech handle, by id (content-free); K2: binding
        h = getattr(ev, "speech_handle", None)
        hid = getattr(h, "id", None)
        controller.event("speech", phase="created", handle=hid,
                         source=getattr(ev, "source", None),
                         user_initiated=getattr(ev, "user_initiated", None))  # fmt: skip
        binder.on_created(ev)
        if h is not None:
            h.add_done_callback(
                lambda d: controller.event(
                    "speech", phase="done", handle=hid, interrupted=bool(d.interrupted)
                )
            )

    @session.on("user_state_changed")
    def _user_state(ev):  # K1; K2: recovery waits for the owner to be quiet
        controller.event("user_state", state=getattr(ev, "new_state", None))
        controller.on_user_state(getattr(ev, "new_state", None))

    @session.on("close")
    def _closed(ev):
        # WP-E verification: LiveKit closes the session after an unrecoverable recognition
        # (or other provider) failure - e.g. a recogniser that cannot reconnect. Talk then
        # stops explicitly instead of showing "Listening" with nothing listening.
        err = getattr(ev, "error", None)
        if err is None or controller.mode != "talk":
            return  # an ordinary close (End, shutdown): handled where it starts
        stt_failed = getattr(err, "type", None) == "stt_error"
        asyncio.ensure_future(
            controller.stop("recognition_failed" if stt_failed else "session_failed")
        )

    @session.on("agent_state_changed")
    def _agent(ev):  # C5: LiveKit captured the turn's first audio frame for the room
        # (released to WebRTC by the worker; not browser playback, which is browser_*)
        controller.event("agent_state", state=getattr(ev, "new_state", None))  # K1
        controller.on_agent_state(getattr(ev, "new_state", None))  # K2: delivery states

    def say(text_stream):  # K2: a controller-initiated delivery (already generated text)
        return binder.bind_say(session.say(text_stream, allow_interruptions=True))

    controller.say_fn = say
    return binder


def timeline_header(timeline) -> None:
    """K1: the schema and SDK versions the timeline was written with."""
    from .sdk_compat import sdk_version, supported
    from .voice_timeline import SCHEMA_VERSION

    timeline.event("timeline", schema=SCHEMA_VERSION, sdk=sdk_version(), sdk_supported=supported())


def install_turn_gate(session, controller: VoiceController, timeline) -> bool:
    """C3's back-channel gate (after ``session.start``); module level since K1 (harness)."""
    from .utterance import passes_over_speech

    def passed() -> None:  # C3: an acknowledgement over Lucy's speech; she carries on
        controller.barge_at = None
        controller.event("utterance", kind="ack_over_speech")

    installed = install_backchannel_gate(session, passes_over_speech, passed)
    timeline.event("backchannel_gate", installed=installed)
    return installed


async def detector_probe(detector, health: DetectorHealth) -> None:
    """C2: one local prediction on fixed synthetic text before any audio, through the
    room's own detector and LiveKit's inference process (no provider, no owner words).
    A failure means Talk does not start."""
    from livekit.agents import llm

    chat = llm.ChatContext()
    chat.add_message(role="user", content=DETECTOR_PROBE_TEXT)
    before = health.total_failures
    p = await detector.predict_end_of_turn(chat, timeout=10)
    if health.total_failures != before or not isinstance(p, float) or not 0 <= p <= 1:
        raise VoiceUnavailable("turn_detector")
    health.failures, health.total_failures, health.told = 0, 0, False


def _named(fn, name):
    async def call(data):
        return await fn(data, name)

    return call


def _vad():  # pragma: no cover - LiveKit
    from livekit.plugins import silero

    return silero.VAD.load()


__all__ = ["DETECTOR_MAX_FAILURES", "KEYS", "RPC", "STATE_TOPIC", "TURN_RUNNER",
           "DetectorHealth", "EndpointingProbe", "build_session", "classes", "detector_probe",
           "install_backchannel_gate", "install_turn_gate", "meter_for", "prepare_worker",
           "prewarm", "provider_keys", "talk_entrypoint", "timeline_header",
           "turn_detector_ready", "watch_session_states"]  # fmt: skip
