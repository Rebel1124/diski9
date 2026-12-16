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
from .voice_budget import VoiceLimits, VoiceMeter, VoiceRefused
from .voice_config import VOICE_FEATURE, VoiceConfig, VoiceUnavailable, require_talk
from .voice_timeline import Timeline

log = logging.getLogger(__name__)

STATE_TOPIC = "lucy.voice"  # interaction states (content-free JSON) to the browser
RECONNECT_GRACE_S = 30  # a dropped window may rejoin the same room within this
RPC = (
    "lucy.set_mode",
    "lucy.mute",
    "lucy.stop_speaking",
    "lucy.renew",
    "lucy.end",
    "lucy.playout",
)  # the last: content-free browser timings (Gate L1 timeline)
KEYS = ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY")
_CLASSES: dict = {}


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
            tl = TurnTimeline(clock=time.time)
            if ended is not None:
                tl.mark("speech_end", ended)
            try:  # the speech handle this reply belongs to (playback outcome, first audio)
                handle = self.session.current_speech
            except RuntimeError:  # not inside a running session (offline tests)
                handle = None
            seen = {"speech": None}

            async for chunk in self.controller.respond(text, segment_id=msg_id, timeline=tl):
                if seen["speech"] is None:
                    seen["speech"] = self.controller.current
                    if handle is not None:
                        _watch(handle, self.controller, seen["speech"])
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

    _CLASSES.update(EngineLLM=EngineLLM, LucyVoiceAgent=LucyVoiceAgent)
    return _CLASSES


def _last_user_message(chat_ctx):
    """(text, id, stopped_speaking_at) of the newest user message, or None."""
    for item in reversed(list(getattr(chat_ctx, "items", []) or [])):
        if getattr(item, "type", None) == "message" and getattr(item, "role", None) == "user":
            text = getattr(item, "text_content", None) or ""
            metrics = getattr(item, "metrics", None) or {}
            return text, getattr(item, "id", None), metrics.get("stopped_speaking_at")
    return None


def _watch(handle, controller: VoiceController, speech) -> None:
    """When LiveKit finishes (or cuts off) this speech: first audio, what was played."""

    def done(h):
        interrupted, spoken, started = bool(getattr(h, "interrupted", False)), None, None
        for item in getattr(h, "chat_items", []) or []:
            if getattr(item, "role", None) == "assistant":
                spoken = len(getattr(item, "text_content", "") or "")
                started = (getattr(item, "metrics", None) or {}).get("started_speaking_at")
        if started is not None:
            speech.timeline.mark("first_audio", started)
        asyncio.ensure_future(
            controller.on_playback_finished(
                speech, interrupted=interrupted, spoken_chars=spoken if interrupted else None
            )
        )

    handle.add_done_callback(done)


def build_session(cfg: VoiceConfig, vad, keys: dict, limits: VoiceLimits):
    """The AgentSession with the accepted CP9.1(b) configuration and no LLM of its own."""
    from livekit.agents import AgentSession, APIConnectOptions
    from livekit.agents.voice.agent_session import SessionConnectOptions
    from livekit.plugins import cartesia, deepgram
    from livekit.plugins.turn_detector.multilingual import MultilingualModel

    stt = deepgram.STT(**cfg.deepgram_options(), api_key=keys["DEEPGRAM_API_KEY"])
    tts = cartesia.TTS(model=cfg.tts_model, language=cfg.tts_language, voice=cfg.voice_id,
                       api_key=keys["CARTESIA_API_KEY"])  # fmt: skip
    turn_handling = {
        "turn_detection": MultilingualModel(),  # D8: the pinned local detector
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
    return VoiceMeter(repo=rt.repo_for(owner), config=rt.config, clock=rt.clock,
                      monotonic=time.monotonic, owner_id=owner.user_id,
                      assistant=handler.assistant.key, pricing=pricing, authorise=authorise,
                      limits=limits)  # fmt: skip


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
        limits = VoiceLimits()
        meter = meter_for(handler, bridge, owner, limits)
    except Exception as exc:  # noqa: BLE001 - Talk unavailable: Chat continues
        reason = getattr(exc, "reason", "unavailable")
        await state({"state": "unavailable", "mode": "chat", "reason": reason})
        return

    session = build_session(cfg, ctx.proc.userdata.get("vad") or _vad(), keys, limits)
    session.input.set_audio_enabled(False)  # nothing streams before a block is reserved

    def set_audio(enabled: bool) -> None:
        session.input.set_audio_enabled(enabled)
        session.output.set_audio_enabled(enabled)

    from .exclusive import claim_talk, locks_for

    locks = locks_for(handler.runtime.repo_for(owner))
    timeline = Timeline.from_env()  # content-free; a file only in a launcher Talk session
    timeline.event("worker", state="talk_room")
    meter.on_event = timeline.event
    controller = VoiceController(bridge=bridge, meter=meter, publish_state=state,
                                 set_audio_input=set_audio, clock=time.monotonic,
                                 idle_s=limits.idle_s, renew_check=bridge.talk_allowed,
                                 claim=lambda: claim_talk(locks, owner.user_id),
                                 event=timeline.event)  # fmt: skip

    paused = {"state": "paused", "reason": "budget",
              "message": "Lucy's voice paused: the allowance for speech is used up. Her full "
              "reply is on screen."}  # fmt: skip

    def refused() -> None:  # a visual notice: nothing further is synthesised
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

    @session.on("user_state_changed")
    def _user(ev):
        if ev.new_state == "speaking" and session.agent_state in ("speaking", "thinking"):
            asyncio.ensure_future(controller.on_interrupt(time.time()))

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
            controller.stop_speaking()
            session.interrupt()
            return json.dumps({"ok": True})
        if method == "lucy.renew":
            ok = bridge.renew(str(body.get("metadata", "")))
            timeline.event("renewal", ok=bool(ok))
            return json.dumps({"ok": ok})
        if method == "lucy.playout":  # numbers only; anything else is ignored
            return json.dumps({"ok": timeline.browser(body if isinstance(body, dict) else {})})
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

    async def ticker() -> None:
        while True:
            await asyncio.sleep(1.0)
            with contextlib.suppress(Exception):
                await controller.tick()

    task = asyncio.create_task(ticker())

    async def stop() -> None:
        task.cancel()
        with contextlib.suppress(Exception):
            await controller.stop("ended")
        meter.close()  # every open reservation settled on what was used

    ctx.add_shutdown_callback(stop)


def _named(fn, name):
    async def call(data):
        return await fn(data, name)

    return call


def _vad():  # pragma: no cover - LiveKit
    from livekit.plugins import silero

    return silero.VAD.load()


__all__ = ["KEYS", "RPC", "STATE_TOPIC", "build_session", "classes", "meter_for",
           "provider_keys", "talk_entrypoint"]  # fmt: skip
