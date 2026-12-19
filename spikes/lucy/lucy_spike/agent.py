"""Lucy spike worker: one LiveKit AgentSession for Chat (text) and Talk (voice).

Run locally (outbound connection to LiveKit Cloud only, no inbound port):

    .venv/bin/python -m lucy_spike.agent dev      # serve rooms created by the local client
    .venv/bin/python -m lucy_spike.agent console --text   # terminal text chat (no LiveKit room)

Credentials are read from ~/.config/diski9/lucy-spike.env (lucy_spike.config) and passed
to each plugin explicitly; the process environment is not modified.

Modes (from the dispatch metadata set by the local token server):
* ``lucy``  - conversation + research tools.
* ``terms`` - speech-recognition test: STT only, no LLM reply and no TTS (no Cartesia
  credits); scores hits per target term (test C), with or without keyterm prompting.

Privacy: ``record=False`` (no audio, transcript, trace or log upload); Deepgram
``mip_opt_out=True``; OpenAI ``store=False``; nothing but timing/usage counts is written
locally (lucy_spike.metrics_log).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import resource
import time
import uuid
from pathlib import Path

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    RunContext,
    StopResponse,
    cli,
    function_tool,
)
from livekit.agents.voice import room_io
from livekit.plugins import cartesia, deepgram, openai, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel
from openai import AsyncOpenAI

from . import budget, config, lookup, persona, privacy_log, profiles, research, terms
from .core import LucyCore, ToolError
from .metrics_log import MetricsLog

# Conversation content never reaches the terminal (lk.pii.* fields scrubbed; INFO level by
# default). Installed at import so LiveKit's job processes, which import this module,
# are covered too.
privacy_log.install()
log = logging.getLogger("lucy-spike")


_PRIVACY_LOG: dict = {"metrics": None}


def privacy_label(opts: dict, url: str) -> str:
    """'dg <model> mip_opt_out=true|MISSING' (at most 40 characters, no content)."""
    model = str(opts.get("model", "?"))[:20]
    return f"dg {model} mip_opt_out=" + ("true" if "mip_opt_out=true" in url else "MISSING")


def _watch_deepgram_privacy(metrics: MetricsLog) -> None:
    """Record, from the URL each Deepgram request actually uses, whether the
    model-improvement opt-out is present (the key travels in a header, not the URL).
    Covers both Nova-3 (stt.STT) and Flux (stt_v2.STTv2): each module holds its own
    reference to the URL builder, so both are wrapped. The current session's log is
    looked up at call time, so a reused process never writes to an old session."""
    from livekit.plugins.deepgram import stt as dg_stt
    from livekit.plugins.deepgram import stt_v2 as dg_stt_v2

    _PRIVACY_LOG["metrics"] = metrics
    for module in (dg_stt, dg_stt_v2):
        original = module._to_deepgram_url
        if getattr(original, "_lucy_wrapped", False):
            continue

        def wrapped(opts, base_url, *, websocket, _original=original):
            url = _original(opts, base_url, websocket=websocket)
            log = _PRIVACY_LOG["metrics"]
            if log is not None:
                log.write("privacy", label=privacy_label(opts, url))
            return url

        wrapped._lucy_wrapped = True
        module._to_deepgram_url = wrapped


AGENT_NAME = "lucy-spike"
PANEL_TOPIC = "lucy.panel"  # JSON for the research panel (not spoken)
MAX_SESSION_S = 60 * 60
VOICE_SELECTION = Path(__file__).resolve().parents[1] / "local" / "voice_selection.json"


def selected_voice() -> str:
    """LUCY_VOICE_ID if set, else the owner's audition choice, else the plugin default."""
    if os.environ.get("LUCY_VOICE_ID"):
        return os.environ["LUCY_VOICE_ID"]
    try:
        return json.loads(VOICE_SELECTION.read_text()).get("voice_id", "")
    except (OSError, ValueError):
        return ""


CARTESIA_MODEL = os.environ.get("LUCY_TTS_MODEL", "sonic-3.6")
CARTESIA_API_VERSION = os.environ.get("LUCY_CARTESIA_API_VERSION", "")  # empty = plugin default
STT_MODEL = os.environ.get("LUCY_STT_MODEL", "nova-3")  # or "flux-general-en"
# Endpointing (turn-taking). Unset = LiveKit defaults (min 0.5 s, max 3.0 s), as in Test 5
# run 1. Lower values reply sooner but risk cutting the user off; only change with owner
# approval and record the values (they are logged with each session).
ENDPOINTING_MIN = os.environ.get("LUCY_ENDPOINTING_MIN_S", "")
ENDPOINTING_MAX = os.environ.get("LUCY_ENDPOINTING_MAX_S", "")


def core_limits() -> dict:
    from . import core as _core

    return {"research": _core.MAX_RESEARCH_PER_SESSION, "lookups": lookup.MAX_LOOKUPS_PER_SESSION}


# Interruption strategy: local VAD (owner-approved P9-T5R3-D2). LiveKit's automatic
# choice in `dev` mode is the ADAPTIVE detector, which sends overlapping user audio to
# LiveKit's hosted inference service (agent-gateway.livekit.cloud); in Run 3 it timed
# out (408) and fell back to VAD. With "vad", LiveKit never creates that detector. "auto"
# restores LiveKit's choice; "adaptive" forces the remote detector (neither approved).
INTERRUPTION_MODE = os.environ.get("LUCY_INTERRUPTION_MODE", "vad").lower()
# Acknowledgements before slow work are short and not interruptible by default (see
# LucyAgent._acknowledge); LUCY_ACK_INTERRUPTIBLE=1 restores the Run 4 behaviour.
ACK_INTERRUPTIBLE = os.environ.get("LUCY_ACK_INTERRUPTIBLE", "0") == "1"


def turn_handling() -> dict:
    interruption: dict = {"enabled": True}
    if INTERRUPTION_MODE in ("vad", "adaptive"):
        interruption["mode"] = INTERRUPTION_MODE
    elif INTERRUPTION_MODE != "auto":
        raise config.ConfigError("LUCY_INTERRUPTION_MODE must be 'vad', 'adaptive' or 'auto'")
    th: dict = {"turn_detection": MultilingualModel(), "interruption": interruption}
    ep = {}
    if ENDPOINTING_MIN:
        ep["min_delay"] = float(ENDPOINTING_MIN)
    if ENDPOINTING_MAX:
        ep["max_delay"] = float(ENDPOINTING_MAX)
    if ep:
        th["endpointing"] = ep
    return th


def _prewarm(proc: JobProcess) -> None:
    privacy_log.install()
    proc.userdata["vad"] = silero.VAD.load()
    _warm_openai_types()


def _warm_openai_types() -> None:
    """Build the OpenAI SDK's Responses stream-event validators before any session, so
    the first research or lookup does not block the event loop (run 2: 123 ms of
    Pydantic schema generation three seconds after research started). Offline only."""
    try:
        from openai._models import construct_type
        from openai.types.responses import ResponseStreamEvent

        construct_type(type_=ResponseStreamEvent, value={"type": "response.created"})
    except Exception:  # an optimisation only
        log.debug("openai type warm-up unavailable")


server = AgentServer(setup_fnc=_prewarm, log_level=privacy_log.DEFAULT_LEVEL)


# Keyterm list: "football-v2" (production vocabulary, default), "benchmark-v1" (the
# historical Test 4 list, kept only to reproduce runs 1-2) or "wpe-dynamic" (CP9.8 WP-E
# Option A: the production list exported by ``python -m diski9.lucy.keyterm_export``, read
# from LUCY_KEYTERM_EXPORT). Any other value is an error (never a silent default).
KEYTERM_LIST = os.environ.get("LUCY_KEYTERM_LIST", terms.KEYTERM_LIST)
KEYTERM_EXPORT = os.environ.get("LUCY_KEYTERM_EXPORT", "")
# Test 4 phrase set: "benchmark" (28 phrases, 58 terms), "retest" (benchmark, then the
# separately reported supplementary phrases, in one session) or "wpe" (retest, then the
# separately reported WP-E phrases: analytical terms and the exported match).
TERM_SET = os.environ.get("LUCY_TERM_SET", "benchmark")
TERM_SETS = ("benchmark", "retest", "wpe")


def keyterm_export() -> dict | None:
    """The validated production export when the list is "wpe-dynamic" (else None)."""
    if KEYTERM_LIST not in terms.KEYTERM_LISTS:
        raise terms.KeytermExportError(f"unknown keyterm list {KEYTERM_LIST[:40]!r}")
    if TERM_SET not in TERM_SETS:
        raise terms.KeytermExportError(f"unknown term set {TERM_SET[:40]!r}")
    if KEYTERM_LIST != terms.EXPORT_LIST:
        if TERM_SET == "wpe":
            raise terms.KeytermExportError("term set 'wpe' needs the wpe-dynamic list")
        return None
    return terms.load_keyterm_export(KEYTERM_EXPORT)


def stt_keyterms(keyterms: bool, owner: profiles.OwnerProfile | None = None) -> list[str]:
    """Football keyterms plus the owner's configured name (recognition of short
    names that a general model may render as another word)."""
    if not keyterms:
        return []
    export = keyterm_export()
    if export is not None:
        # exactly what production sends: no owner name (production never adds one), no
        # re-sorting, no truncation (the loader already enforced the limit)
        return list(export["terms"])
    owner = owner if owner is not None else profiles.load_owner()
    extra = [owner.display_name] if owner.display_name and owner.keyterm else []
    base = terms.BENCHMARK_KEYTERMS if KEYTERM_LIST == "benchmark-v1" else terms.KEYTERMS
    out = sorted(set(base) | set(extra))
    return out[: terms.KEYTERM_LIMIT]


def build_stt(creds: config.Credentials, *, keyterms: bool):
    kt = stt_keyterms(keyterms)
    if STT_MODEL.startswith("flux"):
        return deepgram.STTv2(
            model=STT_MODEL,
            keyterm=kt or None,
            mip_opt_out=True,
            api_key=creds.get("DEEPGRAM_API_KEY"),
        )
    kwargs = {"keyterm": kt} if kt else {}
    return deepgram.STT(
        model=STT_MODEL,
        language="en",
        smart_format=True,
        mip_opt_out=True,
        api_key=creds.get("DEEPGRAM_API_KEY"),
        **kwargs,
    )


def build_tts(creds: config.Credentials):
    voice = selected_voice()
    kwargs = {"voice": voice} if voice else {}
    if CARTESIA_API_VERSION:
        kwargs["api_version"] = CARTESIA_API_VERSION
    return cartesia.TTS(
        model=CARTESIA_MODEL, language="en", api_key=creds.get("CARTESIA_API_KEY"), **kwargs
    )


# Conversational LLM: OpenAI Responses API with reasoning "low" (live Test 1b, 3 Dec 2026:
# warm TTFT about 1.0 s, tool call correct). Observed API behaviour for gpt-6.2-sol:
# * Chat Completions: function tools are rejected whenever reasoning is on, and
#   reasoning_effort "none" is rejected (supported: low, medium, high, xhigh), so Chat
#   Completions cannot carry Lucy's tools with this model at all;
# * Responses: "none" is rejected; supported efforts are low, medium, high, xhigh, max.
# LiveKit's plugin does not know gpt-6.2-sol (its automatic effort default covers gpt-5.x
# only), so Lucy always sets the effort explicitly and validates it before any call.
CHAT_MODEL = os.environ.get("LUCY_MODEL", "gpt-6.2-sol")
CHAT_API = os.environ.get("LUCY_CHAT_API", "responses")
CHAT_REASONING = os.environ.get("LUCY_CHAT_REASONING", "low")
REASONING_LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
# Verified tool-capable (api -> efforts) per model. Only these combinations may start.
MODEL_COMPAT = {
    "gpt-6.2-sol": {"responses": ("low", "medium", "high", "xhigh", "max")},
}


def llm_variant(
    api: str | None = None, effort: str | None = None, model: str | None = None
) -> tuple[str, str]:
    api = api or CHAT_API
    effort = effort or CHAT_REASONING
    model = model or CHAT_MODEL
    if api not in ("chat", "responses"):
        raise config.ConfigError(f"LUCY_CHAT_API must be 'chat' or 'responses', not {api!r}")
    if effort not in REASONING_LEVELS:
        raise config.ConfigError(f"LUCY_CHAT_REASONING must be one of {REASONING_LEVELS}")
    compat = MODEL_COMPAT.get(model)
    if compat is None:
        raise config.ConfigError(
            f"model {model!r} has no verified tool/reasoning configuration in the spike"
        )
    if api not in compat:
        raise config.ConfigError(
            f"{model} cannot use Lucy's function tools on the {api!r} API "
            "(Chat Completions rejects tools with reasoning and rejects effort 'none'); "
            "use LUCY_CHAT_API=responses"
        )
    if effort not in compat[api]:
        raise config.ConfigError(
            f"{model} on the {api!r} API supports reasoning {compat[api]}, not {effort!r}"
        )
    return api, effort


def build_llm(creds: config.Credentials, api: str | None = None, effort: str | None = None):
    api, effort = llm_variant(api, effort)
    # Only "responses" can pass validation for gpt-6.2-sol; the Chat Completions branch is
    # kept for a future model that the compatibility table marks as tool-capable there.
    if api == "chat":
        return openai.LLM(
            model=CHAT_MODEL,
            api_key=creds.get("OPENAI_API_KEY"),
            store=False,
            extra_body={"store": False},  # the plugin does not send `store` itself
            service_tier="default",
            reasoning_effort=effort,
            max_completion_tokens=budget.LIMITS["max_output_tokens_chat"],
        )
    return openai.responses.LLM(
        model=CHAT_MODEL,
        api_key=creds.get("OPENAI_API_KEY"),
        store=False,
        service_tier="default",
        reasoning={"effort": effort},
        max_output_tokens=budget.LIMITS["max_output_tokens_chat"],
    )


def _pct(x) -> str:
    return f"{round(float(x) * 100)}%"


def key_numbers(findings: dict, preview: dict | None) -> str:
    """The deterministic numbers worth discussing, exactly as the tools computed them:
    the adjustment with the most weight and, when a preview is available, estimated
    goals and outcome probabilities before and after the adjustments."""
    a = findings["assessment"]
    cats = a.get("categories", [])
    biggest = max(cats, key=lambda c: abs(c.get("home", 0)) + abs(c.get("away", 0)), default=None)
    parts = []
    if biggest and (biggest.get("home") or biggest.get("away")):
        parts.append(
            f"largest adjustment: {biggest['key']} (home {biggest.get('home', 0):+.2f}, "
            f"away {biggest.get('away', 0):+.2f} goals)"
        )
    else:
        parts.append("no category moved the estimate much")
    if preview and not preview.get("refused"):
        eg = preview.get("estimated_goals") or {}
        st, fi = eg.get("start") or {}, eg.get("final") or {}
        if st and fi:
            parts.append(
                f"estimated goals home {st.get('home')} to {fi.get('home')}, away "
                f"{st.get('away')} to {fi.get('away')}"
            )
        start, rev = preview.get("start") or {}, preview.get("revised") or {}
        outs = [k for k in ("home", "draw", "away") if k in start and k in rev]
        if outs:
            parts.append(
                "probabilities "
                + ", ".join(f"{k} {_pct(start[k])} to {_pct(rev[k])}" for k in outs)
            )
    return "; ".join(parts)


def research_done_instructions(
    op: dict, run_id: str, findings: dict, preview: dict | None = None
) -> str:
    """Hand the finished research to the conversation as a discussion opener, not a
    read-out (Run 3: 'she just tells me the results'). The key numbers are included,
    exactly as computed, so Lucy can discuss them without reciting the report."""
    a = findings["assessment"]
    return (
        f"Your research on {op['fixture']} has finished (run {run_id}); the full details "
        f"are in the panel. Summary: {a['spoken_summary']} Key numbers (quote exactly, "
        f"don't recalculate): {key_numbers(findings, preview)}. "
        f"First look at what you and the owner are talking about right now. If it is "
        f"still {op['fixture']}, give your headline view in a few spoken sentences in "
        "your own words, pick out the number or adjustment that matters most and why you "
        "think it's justified, then bring the owner in - for example whether they agree "
        "with its size. If the conversation has moved on to something else, don't launch "
        "into the findings: finish the current point naturally, then in one short line "
        f"say the {op['fixture']} findings are ready and ask whether he wants them now or "
        "after this - and pick them up when he says so. Don't recite every category or "
        "number."
    )


def pronounce(owner: profiles.OwnerProfile, text: str) -> str:
    """Replace the owner's written name with its configured spoken form, if any, in text
    sent to speech synthesis (e.g. a respelling that Cartesia pronounces correctly)."""
    if not (owner.display_name and owner.spoken_as):
        return text
    return re.sub(rf"\b{re.escape(owner.display_name)}\b", owner.spoken_as, text)


class LucyAgent(Agent):
    def __init__(self, core: LucyCore, panel, metrics: MetricsLog, ledger=None):
        super().__init__(instructions=persona.instructions())
        self.core, self.panel, self.metrics, self.ledger = core, panel, metrics, ledger
        self.context_fixture: str | None = None  # last fixture resolved or researched
        self.resolved_ids: set[str] = set()
        self.last_prompt_tokens = 0  # from the latest metered turn (llm_node fallback)
        self.owner = profiles.load_owner()
        self._generation_spoke = False
        self._ack: dict | None = None  # the acknowledgement currently in flight
        self._progress_task: asyncio.Task | None = None

    async def on_enter(self) -> None:
        self.session.generate_reply(instructions=persona.GREETING_INSTRUCTIONS)

    async def tts_node(self, text, model_settings):
        """Charge Cartesia credits for the text actually sent to synthesis, as it is sent,
        so interrupted, cancelled and retried speech is counted (conservative)."""
        counted = 0
        owner = self.owner

        async def counting():
            nonlocal counted
            async for chunk in text:
                chunk = pronounce(owner, chunk)  # audio only; the transcript is unchanged
                counted += len(chunk)
                yield chunk

        try:
            async for frame in Agent.default.tts_node(self, counting(), model_settings):
                yield frame
        finally:
            if counted and self.ledger is not None:
                self.ledger.record({"cartesia_char": counted}, "tts")
            if counted and self.metrics is not None:
                self.metrics.write("tts_sent", chars=counted)

    # Fallback prompt size for an unmetered generation before any metered turn exists
    UNMETERED_PROMPT_FALLBACK = 12_000

    async def llm_node(self, chat_ctx, tools, model_settings):
        """Charge chat generations that end WITHOUT provider usage (interrupted, cancelled
        or incomplete). The Responses API reports usage only on response.completed, so
        LiveKit emits no LLM metrics for an interrupted reply although OpenAI bills the
        tokens produced (Test 5 run 2 review). Charged conservatively: the last metered
        prompt size and the full output cap."""
        usage_seen = False
        self._generation_spoke = False
        try:
            async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
                if getattr(chunk, "usage", None) is not None:
                    usage_seen = True
                delta = getattr(chunk, "delta", None)
                if delta is not None and (getattr(delta, "content", None) or "").strip():
                    self._generation_spoke = True  # the model said something itself
                yield chunk
        finally:
            if not usage_seen and self.ledger is not None:
                prompt = self.last_prompt_tokens or self.UNMETERED_PROMPT_FALLBACK
                self.ledger.record(
                    {
                        "openai_input": prompt,
                        "openai_output": budget.LIMITS["max_output_tokens_chat"],
                    },
                    "chat-unmetered",
                )
                if self.metrics is not None:
                    self.metrics.write("llm_unmetered", prompt_tokens=prompt)

    ACK_MAX_CHARS = 140  # a short line: a few seconds of speech at most

    def _acknowledge(self, text: str, kind: str) -> bool:
        """Say Lucy's own short acknowledgement NOW, before slow external work. LiveKit
        marks the tool-calling speech done before it awaits the tool, so this speech is
        played (Talk) or shown (Chat) while the work runs in parallel; nothing waits for
        it. Skipped when empty or when the model already spoke in this generation.

        Run 4: three lookup acknowledgements were dispatched but the owner heard silence.
        Dispatch is not delivery, so the speech handle's lifecycle is now recorded
        (ack_playout_started, ack_done with its outcome). By default the line is not
        interruptible (LUCY_ACK_INTERRUPTIBLE=0): an interruptible say() also waits for
        user silence and is cancelled by any VAD-detected sound before or while it
        plays, the two paths by which a dispatched acknowledgement can vanish unheard.
        This is a mitigation; the Run 4 cause is not established."""
        text = " ".join(str(text or "").split())[: self.ACK_MAX_CHARS]
        if not text or self._generation_spoke:
            return False
        try:
            handle = self.session.say(text, allow_interruptions=ACK_INTERRUPTIBLE)
        except Exception:  # never block the tool on an acknowledgement
            log.debug("acknowledgement not delivered")
            if self.metrics is not None:
                self.metrics.write("ack_done", kind=kind, outcome="not_scheduled")
            return False
        t0 = time.monotonic()
        self._ack = {"handle": handle, "kind": kind, "t0": t0, "played": False}
        if self.metrics is not None:
            self.metrics.write("ack_dispatched", kind=kind)
        with contextlib.suppress(Exception):  # instrumentation must never break speech
            handle.add_done_callback(self._ack_finished)
        return True

    def _ack_playout(self, current) -> None:
        """Called on every agent 'speaking' transition: is the acknowledgement playing?"""
        ack = self._ack
        if ack and not ack["played"] and current is ack["handle"]:
            ack["played"] = True
            if self.metrics is not None:
                self.metrics.write(
                    "ack_playout_started",
                    kind=ack["kind"],
                    seconds=time.monotonic() - ack["t0"],
                )

    def _ack_finished(self, handle) -> None:
        ack = self._ack
        if not ack or ack["handle"] is not handle:
            return
        if getattr(handle, "interrupted", False):
            outcome = "interrupted_after_start" if ack["played"] else "cancelled_before_playout"
        else:
            outcome = "completed" if ack["played"] else "done_without_playout"
        if self.metrics is not None:
            self.metrics.write(
                "ack_done", kind=ack["kind"], outcome=outcome, seconds=time.monotonic() - ack["t0"]
            )
        self._ack = None

    async def _safe(self, fn, *a):
        try:
            r = fn(*a)
            return await r if asyncio.iscoroutine(r) else r
        except (ToolError, budget.BudgetExceeded) as e:
            return {"refused": str(e)}

    @function_tool
    async def list_fixtures(self, context: RunContext) -> dict:
        """List the fixtures available to the spike (static extracts)."""
        return {"fixtures": self.core.list_fixtures()}

    @function_tool
    async def find_fixture(self, context: RunContext, query: str) -> dict:
        """Resolve the user's own words (a team, both teams, a competition or an id) to one
        stored fixture. Returns resolved (exact or fuzzy), ambiguous (candidates) or
        not_found. Read-only; call it before start_research."""
        r = self.core.resolve_fixture(query, context_fixture_id=self.context_fixture)
        self.metrics.write("resolve", outcome=r["status"], label=r.get("match", "") or r["status"])
        if r["status"] == "resolved":
            self.resolved_ids.add(r["fixture_id"])
            self.context_fixture = r["fixture_id"]
        return r

    @function_tool
    async def fixture_facts(self, context: RunContext, fixture_id: str) -> dict:
        """Kickoff, competition, starting-point state, rest days and data freshness."""
        return await self._safe(self.core.fixture_facts, fixture_id)

    @function_tool
    async def research_context(self, context: RunContext, fixture_id: str) -> dict:
        """Market-free stored data for a fixture: model estimate, form, positions, H2H."""
        return await self._safe(self.core.research_context, fixture_id)

    @function_tool
    async def store_coverage(self, context: RunContext) -> dict:
        """Coverage and freshness of the Diski 9 football store."""
        return self.core.store_coverage()

    @function_tool
    async def start_research(
        self,
        context: RunContext,
        fixture_id: str,
        acknowledgement: str,
        fresh: bool = False,
    ) -> dict:
        """Start a full structured investigation (web research, five categories) on one
        fixture. Returns immediately; the user is told when the findings are ready. If this
        fixture was already researched in this session the existing sealed findings are
        returned instead; set fresh=true ONLY when the user explicitly asks to redo it, or
        explicitly agrees to try again after a failed attempt.

        acknowledgement: one short spoken line in your own words, naming the fixture,
        said to the owner straight away while the research starts - in character, often
        witty or teasing, varied (e.g. a "leave that with me" style line with a wink).
        Always provide it. It is spoken only if research actually starts. Don't repeat
        it afterwards."""

        async def notify(msg: str):
            op = self.core.current_operation()
            await self.panel(
                {"type": "research_progress", "progress": msg, "operation": self._op_public(op)}
            )

        r = await self._safe(self.core.start_research, fixture_id, notify, fresh)
        if r.get("already_researched"):
            self.metrics.write("research_reused", label=str(fixture_id)[:40])
            await self.panel(
                {"type": "research_findings", "findings": self.core.findings(r["run_id"])}
            )
            return r
        if r.get("started"):
            self._acknowledge(acknowledgement, "research")
            self.context_fixture = str(fixture_id)
            # Test 5 integrity check: research must follow a find_fixture resolution
            self.metrics.write(
                "research_started",
                outcome="resolved" if str(fixture_id) in self.resolved_ids else "unresolved",
                label=str(fixture_id)[:40],
            )
            if str(fixture_id) not in self.resolved_ids:
                self.metrics.write("research_unresolved", label=str(fixture_id)[:40])
            op = self.core.current_operation()
            await self.panel(
                {
                    "type": "research_progress",
                    "progress": "queued",
                    "operation": self._op_public(op),
                }
            )
            asyncio.create_task(self._announce_when_done(op))
            self._start_progress_updates(op)
            r = r | {
                "acknowledged": True,
                "note": "You have already acknowledged; keep "
                "the conversation going without repeating it.",
            }
        return r

    # Spoken progress for long research: at these elapsed seconds, only if the run is
    # still running and the conversation is quiet; content comes from the real operation
    # state (stage, searches, elapsed). "" disables. Each update is one short chat turn.
    PROGRESS_AT_S = tuple(
        float(x) for x in os.environ.get("LUCY_RESEARCH_PROGRESS_S", "60,120").split(",") if x
    )
    QUIET_S = 6.0

    def _start_progress_updates(self, op: dict) -> None:
        if self.PROGRESS_AT_S:
            self._progress_task = asyncio.create_task(self._progress_updates(op))

    def progress_instructions(self, op: dict) -> str | None:
        pub = self.core._public(op)
        if pub.get("state") != "running":
            return None
        stage = {
            "thinking": "still planning its searches",
            "searching": f"searching ({pub.get('searches', 0)} searches so far)",
            "writing": "writing up the findings",
            "awaiting_final": "finishing the write-up",
            "parsing": "checking the write-up",
            "validating": "checking the numbers",
        }.get(str(pub.get("stage")), "still running")
        return (
            f"Give the owner one short, natural progress line about the {op['fixture']} "
            f"research: it is {stage}, about {int(pub.get('elapsed_s', 0))} seconds in. Say "
            "nothing about findings (there are none yet), then carry on the conversation."
        )

    async def _progress_updates(self, op: dict) -> None:
        t0 = op["_t0"]
        for at in self.PROGRESS_AT_S:
            await asyncio.sleep(max(0.0, t0 + at - time.monotonic()))
            if op["state"] != "running":
                return
            quiet = time.monotonic() - getattr(self, "_last_activity", 0.0) >= self.QUIET_S
            idle = getattr(self.session, "agent_state", "listening") in ("listening", "idle")
            user_quiet = getattr(self.session, "user_state", "listening") != "speaking"
            text = self.progress_instructions(op)
            if text and quiet and idle and user_quiet:
                self.session.generate_reply(instructions=text)
                if self.metrics is not None:
                    self.metrics.write("research_progress_spoken", seconds=float(at))

    def _op_public(self, op: dict | None) -> dict | None:
        return self.core._public(op) if op else None

    async def _announce_when_done(self, op: dict) -> None:
        """Bound to ONE operation (its own task and fixture), so a later change of the
        conversation's fixture cannot redirect the announcement or the findings."""
        task = op["_task"]
        try:
            run_id = await task
        except asyncio.CancelledError:
            self.metrics.write("research", outcome="cancelled", label=op["fixture_id"][:40])
            await self.panel({"type": "research_cancelled", "operation": self._op_public(op)})
            return
        except Exception:
            pub = self._op_public(op)
            self.metrics.write(
                "research",
                outcome="failed",
                kind=str(op.get("stage", "?"))[:40],
                label=str(op.get("reason", "unexpected"))[:40],
                seconds=float(op.get("elapsed_s") or 0.0),
                searches=int(op.get("searches") or 0),
            )
            await self.panel({"type": "research_failed", "operation": pub})
            # Fixed wording from the spike's own reason table: no exception or provider text
            self.session.generate_reply(
                instructions=(
                    f"Tell the user briefly that the research on {op['fixture']} did not "
                    f"complete because {pub.get('reason_text', 'of an internal error')}, "
                    "and that no findings or numbers were produced. Do not try again unless "
                    "the user asks; another attempt is a new paid run."
                )
            )
            return
        f = self.core.findings(run_id)
        res = self.core.results[run_id]
        self.metrics.write(
            "research",
            seconds=res.seconds,
            searches=res.searches,
            cost_usd=res.cost_usd,
            outcome="done",
            label=op["fixture_id"][:40],
            prompt_tokens=res.usage.get("openai_input", 0)
            + res.usage.get("openai_cached_input", 0),
            completion_tokens=res.usage.get("openai_output", 0),
            reasoning_tokens=res.reasoning_tokens,
        )
        await self.panel(
            {
                "type": "research_findings",
                "findings": f,
                "preview": self.core.preview(run_id),
                "operation": self._op_public(op),
            }
        )
        # Run 5: findings were announced in the middle of an unrelated discussion. Wait
        # (bounded) for a natural gap, then open with a transition rather than the
        # findings themselves when the conversation has moved on.
        waited = await self._wait_for_gap()
        if self.metrics is not None:
            self.metrics.write("findings_announced", seconds=waited)
        self.session.generate_reply(
            instructions=research_done_instructions(op, run_id, f, self.core.preview(run_id))
        )

    ANNOUNCE_MAX_WAIT_S = 45.0
    ANNOUNCE_POLL_S = 0.5

    def _in_gap(self) -> bool:
        quiet = time.monotonic() - getattr(self, "_last_activity", 0.0) >= self.QUIET_S / 2
        idle = getattr(self.session, "agent_state", "listening") in ("listening", "idle")
        user_quiet = getattr(self.session, "user_state", "listening") != "speaking"
        return quiet and idle and user_quiet

    async def _wait_for_gap(self) -> float:
        """Seconds waited (at most ANNOUNCE_MAX_WAIT_S) until neither side is speaking and
        the conversation has paused briefly. The findings are already in the panel and
        retrievable with get_findings, so waiting never makes them unavailable."""
        t0 = time.monotonic()
        while not self._in_gap() and time.monotonic() - t0 < self.ANNOUNCE_MAX_WAIT_S:
            await asyncio.sleep(self.ANNOUNCE_POLL_S)
        return round(time.monotonic() - t0, 2)

    @function_tool
    async def fact_check(self, context: RunContext, question: str, acknowledgement: str) -> dict:
        """Targeted fact-check with web search for ONE narrow football question that needs
        current or missing information (current table leader, defending champions, a
        player's goals this season, an injury or suspension, whether a claim is true).
        Returns an answer with sources, dates and a status (verified, conflicting or
        unavailable). Not match research: never starts research and never changes
        findings. Repeated questions are answered from the session cache at no cost.

        acknowledgement: one short line in your own words to say straight away before the
        check - in character, often witty or teasing (e.g. "give me a second, Sir, let's
        see who's right"). Always provide it: it fills the pause while the lookup runs.
        Spoken only if a new lookup actually runs (not for cached answers or refusals).
        Don't repeat it in your answer."""
        if self.core.lookups.will_call(question):
            self._acknowledge(acknowledgement, "lookup")
            if self.metrics:
                self.metrics.write("lookup_started")
        try:
            r = await self.core.lookups.ask(question)
        except lookup.LookupRefused as e:
            return {"refused": str(e)}
        except budget.BudgetExceeded as e:
            return {"refused": str(e)}
        except research.ResearchFailed as f:
            self.metrics.write(
                "lookup",
                outcome="failed",
                kind=f.stage[:40],
                label=f.reason[:40],
                seconds=f.elapsed_s,
            )
            return {
                "failed": True,
                "reason_text": research.reason_text(f.reason),
                "note": "Say the fact-check could not be completed; don't guess the answer.",
            }
        self.metrics.write(
            "lookup",
            outcome="reused" if r.get("reused") else r["status"],
            seconds=0.0 if r.get("reused") else r["seconds"],
            searches=0 if r.get("reused") else r["searches"],
            cost_usd=r["cost_usd_estimate"],
        )
        await self.panel({"type": "fact_check", "result": r})
        out = {
            k: r[k]
            for k in (
                "status",
                "answer",
                "as_of",
                "sources",
                "conflicts",
                "stored_data_note",
                "reused",
                "kind",
            )
            if k in r
        }
        out["how_to_use"] = (
            "Answer in your own words with the source and date; if it matters to what you "
            "are discussing, add your take or ask the owner's."
        )
        return out

    @function_tool
    async def research_status(self, context: RunContext) -> dict:
        """State of the latest investigation (pending, running, completed, failed or
        cancelled), its stage and elapsed time, plus every investigation this session."""
        return self.core.research_status()

    @function_tool
    async def cancel_research(self, context: RunContext) -> dict:
        """Cancel the running investigation."""
        return self.core.cancel_research()

    @function_tool
    async def get_findings(self, context: RunContext, run_id: str) -> dict:
        """The sealed findings of a completed investigation (also shown in the panel)."""
        r = await self._safe(self.core.findings, run_id)
        if "refused" not in r:
            self.metrics.write("findings_retrieved", label="get_findings")
            await self.panel({"type": "research_findings", "findings": r})
            a = r["assessment"]
            return {
                "summary": a["summary"],
                "categories": [
                    {k: c[k] for k in ("key", "home", "away", "rationale", "impact_confidence")}
                    for c in a["categories"]
                ],
                "overlap_note": a["overlap_note"],
                "possible_market_exposure": r["market_exposure_check"]["possible_market_exposure"],
            }
        return r

    @function_tool
    async def preview(self, context: RunContext, run_id: str) -> dict:
        """Deterministic preview: revised estimated goals, probabilities and fair odds."""
        r = await self._safe(self.core.preview, run_id)
        if "refused" not in r:
            self.metrics.write("findings_retrieved", label="preview")
        await self.panel({"type": "preview", "preview": r})
        return r

    @function_tool
    async def revise_adjustment(
        self, context: RunContext, run_id: str, category: str, home: float, away: float, reason: str
    ) -> dict:
        """Revise one category (context, squad, fitness, tactics or conditions) after the
        user challenges it. Recorded as a revision; the sealed original is kept."""
        r = await self._safe(self.core.revise, run_id, category, home, away, reason)
        if self.metrics is not None:  # content-free: which category, applied or refused
            self.metrics.write(
                "adjustment_revised",
                label=str(category)[:40],
                outcome="refused" if "refused" in r else "applied",
            )
        await self.panel({"type": "revision", "result": r})
        return r

    @function_tool
    async def market_comparison(
        self, context: RunContext, run_id: str, market: str = "1X2"
    ) -> dict:
        """Compare with the market. Refused until the research run is sealed."""
        r = await self._safe(self.core.market_comparison, run_id, market)
        if "refused" not in r:
            self.metrics.write("findings_retrieved", label="market_comparison")
        await self.panel({"type": "market_comparison", "result": r})
        return r


class TermTestAgent(Agent):
    """STT-only: scores final user turns against the current test phrase (no replies).
    Only final turns reach on_user_turn_completed; interim transcripts never do."""

    def __init__(self, metrics: MetricsLog, panel, keyterms: bool):
        super().__init__(instructions="(speech recognition test - no replies)")
        self.metrics, self.panel, self.keyterms = metrics, panel, keyterms
        self.retest = TERM_SET in ("retest", "wpe")
        self.export = keyterm_export() if keyterms else None
        match = self.export["match"] if self.export else None
        self.wpe_from = len(terms.retest_phrases()) if TERM_SET == "wpe" else None
        phrases = terms.retest_phrases() if self.retest else terms.PHRASES
        if self.wpe_from is not None:
            phrases = phrases + terms.wpe_phrases(match)
        self.scorer = terms.TermScorer(phrases)
        self.coverage = terms.supplementary_coverage() | (
            terms.wpe_coverage(match) if self.wpe_from is not None else {}
        )
        # Option A identity: the export's digest on every record, and whether each target
        # term is in the list actually sent (the WP-E list leaves some benchmark terms out)
        self.ktd = self.export["terms_sha256"][:12] if self.export else None
        self.active = {t.casefold() for t in self.export["terms"]} if self.export else None

    async def _prompt(self) -> None:
        if self.scorer.done:
            await self.panel({"type": "term_done"})
        else:
            await self.panel(
                {
                    "type": "term_prompt",
                    "index": self.scorer.i,
                    "phrase": self.scorer.current,
                    "total": len(self.scorer.phrases),
                }
            )

    async def _record(self, result: dict) -> None:
        # benchmark terms stay "term" events; supplementary terms are "term_supp" so they
        # can never be pooled into the 58-term benchmark or its 90 % acceptance
        supp = result["index"] >= len(terms.PHRASES)
        wpe = self.wpe_from is not None and result["index"] >= self.wpe_from
        ktl = KEYTERM_LIST[:40] if self.keyterms else "none"
        for term, hit in result["results"]:
            extra = {"cov": self.coverage.get(term[:40], "?")} if supp else {}
            if not hit:
                extra["miss"] = result["misses"].get(term, "absent")
            if self.ktd:
                extra["ktd"] = self.ktd
                extra["inl"] = term.casefold() in self.active
            self.metrics.write(
                "term_wpe" if wpe else ("term_supp" if supp else "term"),
                hit=hit,
                keyterms=self.keyterms,
                label=term[:40],
                sv=terms.SCORER_VERSION,
                stt=STT_MODEL[:40],
                ktl=ktl,
                **extra,
            )
        # one completion record per PHRASE (v2 run-2 events carried it per term)
        gap = result.get("max_gap_s")
        self.metrics.write(
            "phrase",
            label=str(result["index"]),
            keyterms=self.keyterms,
            sv=terms.SCORER_VERSION,
            stt=STT_MODEL[:40],
            completed=result["completed_by"],
            fragments=result["fragments"],
            set="wpe" if wpe else ("supplementary" if supp else "benchmark"),
            **({"ktd": self.ktd} if self.ktd else {}),
            ktl=ktl,
            **({"gap_s": float(gap)} if gap is not None else {}),
        )
        await self.panel({"type": "term_result", **result})
        await self._prompt()

    async def on_enter(self) -> None:
        await self._prompt()

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        result = self.scorer.feed(new_message.text_content or "", now=time.monotonic())
        if result:
            await self._record(result)
        raise StopResponse()

    async def next_phrase(self) -> dict:
        """Owner pressed Next: wait a short grace period so late words stay with this
        phrase, then score it. Ignored if nothing has been heard for the phrase yet."""
        if not self.scorer.request_next(time.monotonic()):
            return {"accepted": False, "reason": "nothing heard yet for this phrase"}
        await asyncio.sleep(self.scorer.GRACE_S)
        result = self.scorer.finish_next(time.monotonic())
        if result:
            await self._record(result)
        return {"accepted": True}


def _attach_metrics(
    session: AgentSession,
    metrics: MetricsLog,
    ledger: budget.Ledger,
    mode: str,
    agent: Agent | None = None,
) -> None:
    turns: dict[str, dict] = {}
    marks = {"user_stopped": None, "interrupt_start": None}
    counts = {"turn": 0, "first_audio": 0}  # first of each per session = cold

    @session.on("metrics_collected")
    def _on_metrics(ev):
        m = ev.metrics
        kind = type(m).__name__
        sid = getattr(m, "speech_id", None)
        if kind == "LLMMetrics":
            metrics.write(
                "llm",
                ttft=m.ttft,
                prompt_tokens=m.prompt_tokens,
                completion_tokens=m.completion_tokens,
                prompt_cached_tokens=m.prompt_cached_tokens,
            )
            cached = m.prompt_cached_tokens or 0
            ledger.record(
                {
                    "openai_input": max(m.prompt_tokens - cached, 0),
                    "openai_cached_input": cached,
                    "openai_output": m.completion_tokens,
                },
                "chat",
            )
            turns.setdefault(sid, {})["ttft"] = m.ttft
            if agent is not None:
                agent.last_prompt_tokens = m.prompt_tokens
        elif kind == "TTSMetrics":
            metrics.write(
                "tts",
                ttfb=m.ttfb,
                characters_count=m.characters_count,
                audio_duration=m.audio_duration,
            )
            # Not charged here: LiveKit emits streaming TTS metrics only when a segment's
            # final audio frame arrives, so interrupted or retried speech was never counted
            # (Test 5 undercount). Cartesia credits are charged in LucyAgent.tts_node.
            turns.setdefault(sid, {})["ttfb"] = m.ttfb
        elif kind == "STTMetrics":
            if m.audio_duration:
                use = {"deepgram_second": m.audio_duration}
                if mode == "terms-kt" or mode == "lucy":
                    use["deepgram_keyterm_second"] = m.audio_duration
                ledger.record(use, "stt")
        elif kind == "EOUMetrics":
            metrics.write(
                "eou",
                end_of_utterance_delay=m.end_of_utterance_delay,
                transcription_delay=m.transcription_delay,
            )
            turns.setdefault(sid, {})["eou"] = m.end_of_utterance_delay
        elif kind == "InterruptionMetrics":
            metrics.write(
                "interruption_detect",
                detection_delay=m.detection_delay,
                num_interruptions=m.num_interruptions,
            )
        t = turns.get(sid) or {}
        if sid and {"eou", "ttft", "ttfb"} <= set(t) and not t.get("logged"):
            t["logged"] = True
            counts["turn"] += 1
            metrics.write(
                "turn",
                e2e_latency=t["eou"] + t["ttft"] + t["ttfb"],
                label="cold" if counts["turn"] == 1 else "warm",
            )

    # Supported per-turn latency interface (LiveKit 1.9: ChatMessage.metrics), logged
    # alongside the deprecated metrics_collected events so Run 3 can compare the two
    # before the deprecated interface is removed. Numbers only; the message text is
    # never read.
    @session.on("conversation_item_added")
    def _on_item(ev):
        item = getattr(ev, "item", None)
        if getattr(item, "role", None) != "assistant":
            return
        rep = getattr(item, "metrics", None) or {}
        fields = {
            k: float(rep[k])
            for k in ("e2e_latency", "llm_node_ttft", "tts_node_ttfb", "end_of_turn_delay")
            if isinstance(rep.get(k), int | float)
        }
        if fields:
            counts["turn_msg"] = counts.get("turn_msg", 0) + 1
            metrics.write("turn_msg", label="cold" if counts["turn_msg"] == 1 else "warm", **fields)

    @session.on("user_state_changed")
    def _on_user(ev):
        now = time.monotonic()
        if agent is not None:
            agent._last_activity = now
        # Run 4: when the user started / stopped speaking (VAD), for end-of-turn analysis
        metrics.write("user_state", state=ev.new_state, old_state=ev.old_state)
        if ev.new_state == "speaking" and session.agent_state == "speaking":
            marks["interrupt_start"] = now
        if ev.old_state == "speaking" and ev.new_state != "speaking":
            marks["user_stopped"] = now

    @session.on("user_input_transcribed")
    def _on_transcript(ev):
        # Run 4: arrival time of each FINAL transcript (no text, no length), so a delayed
        # final can be told apart from a delayed turn commit
        if getattr(ev, "is_final", False):
            metrics.write("stt_final")

    @session.on("agent_state_changed")
    def _on_agent(ev):
        now = time.monotonic()
        if agent is not None:
            agent._last_activity = now
        metrics.write("agent_state", state=ev.new_state, old_state=ev.old_state)
        if ev.new_state == "speaking" and hasattr(agent, "_ack_playout"):
            with contextlib.suppress(Exception):
                agent._ack_playout(session.current_speech)
        if ev.new_state == "speaking" and marks["user_stopped"]:
            counts["first_audio"] += 1
            metrics.write(
                "first_audio",
                first_audio_s=now - marks["user_stopped"],
                label="cold" if counts["first_audio"] == 1 else "warm",
            )
            marks["user_stopped"] = None
        if ev.old_state == "speaking" and marks["interrupt_start"]:
            metrics.write("interruption", stop_s=now - marks["interrupt_start"])
            marks["interrupt_start"] = None


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    creds = config.load()
    meta = json.loads(ctx.job.metadata or "{}")
    mode = meta.get("mode", "lucy")
    keyterms = bool(meta.get("keyterms", True))
    sid = uuid.uuid4().hex[:8]
    metrics = MetricsLog(sid)
    _watch_deepgram_privacy(metrics)
    metrics.write(
        "session",
        mode=mode,
        stt=STT_MODEL[:40],
        keyterms=keyterms,
        label=f"ep={ENDPOINTING_MIN or 'default'}/{ENDPOINTING_MAX or 'default'}",
    )
    metrics.write("interruption_mode", label=INTERRUPTION_MODE)
    privacy_log.attach_notices(metrics)
    # the effective limits of this run, for the record (counts only)
    metrics.write(
        "limits",
        label=(
            f"r{core_limits()['research']}/l{core_limits()['lookups']}"
            f"/t{int(budget.LIMITS['research_timeout_s'])}"
        ),
    )
    ledger = budget.Ledger()
    ledger.check_open()
    await ctx.connect()

    async def panel(payload: dict) -> None:
        try:
            await ctx.room.local_participant.send_text(
                json.dumps(payload, default=str), topic=PANEL_TOPIC
            )
        except Exception:  # console mode has no browser panel
            log.debug("panel message not delivered")

    if mode == "terms":
        # Same local turn handling as Lucy mode. Without it, LiveKit's defaults in `dev`
        # mode are its CLOUD audio turn detector (inference.TurnDetector v1) and the
        # hosted adaptive interruption detector: the Test 4 retest (session b1bb1ff8)
        # logged both ("adaptive interruption detector initialized", "turn detection
        # transport latency is too high").
        session = AgentSession(
            stt=build_stt(creds, keyterms=keyterms),
            vad=ctx.proc.userdata["vad"],
            turn_handling=turn_handling(),
        )
        agent = TermTestAgent(metrics, panel, keyterms)
        mode_label = "terms-kt" if keyterms else "terms"
        options = room_io.RoomOptions(audio_output=False, text_output=True)
    else:
        # SDK timeout above the research hard stop, so the spike's own timeout (with its
        # stage diagnostics) always fires first; max_retries=1 retries only a request that
        # failed to start (connection error, 408/409/429/5xx), never a streamed run
        oa = AsyncOpenAI(
            api_key=creds.get("OPENAI_API_KEY"),
            max_retries=1,
            timeout=budget.LIMITS["research_timeout_s"] + 15,
        )
        personality = profiles.active_personality()
        core = LucyCore(ledger=ledger, openai_client=oa, address_terms=personality.address_terms)
        session = AgentSession(
            stt=build_stt(creds, keyterms=keyterms),
            llm=build_llm(creds),
            tts=build_tts(creds),
            vad=ctx.proc.userdata["vad"],
            turn_handling=turn_handling(),
            max_tool_steps=4,
            user_away_timeout=600,  # voice idle timeout (10 min)
        )
        agent = LucyAgent(core, panel, metrics, ledger)
        mode_label = "lucy"
        options = room_io.RoomOptions(
            text_input=True,
            audio_input=True,
            audio_output=True,
            text_output=True,
            close_on_disconnect=True,
        )

    _attach_metrics(session, metrics, ledger, mode_label, agent)

    async def set_mode(data: rtc.RpcInvocationData) -> str:
        audio = json.loads(data.payload).get("audio", True)
        if audio and mode == "lucy" and not ledger.voice_allowed():
            return json.dumps({"audio": False, "reason": "Cartesia credit reserve reached"})
        session.input.set_audio_enabled(audio)
        session.output.set_audio_enabled(audio)
        metrics.write("mode", mode="talk" if audio else "chat")
        return json.dumps({"audio": audio})

    ctx.room.local_participant.register_rpc_method("lucy.set_mode", set_mode)

    if mode == "terms":

        async def term_next(data: rtc.RpcInvocationData) -> str:
            return json.dumps(await agent.next_phrase())

        ctx.room.local_participant.register_rpc_method("lucy.term_next", term_next)

    voice_paused = [False]

    async def guard() -> None:  # session cap, budget stop, resource sampling
        start = time.monotonic()
        while True:
            await asyncio.sleep(30)
            ru = resource.getrusage(resource.RUSAGE_SELF)
            rss = ru.ru_maxrss / (1024 * 1024 if os.uname().sysname == "Darwin" else 1024)
            metrics.write(
                "resources", rss_mb=round(rss, 1), cpu_s=round(ru.ru_utime + ru.ru_stime, 1)
            )
            # session minutes (room duration) and participant minutes (what LiveKit meters
            # as WebRTC participant minutes: browser + this locally hosted agent)
            participants = len(ctx.room.remote_participants) + 1
            ledger.record(
                {"livekit_minute": 0.5, "livekit_participant_minute": 0.5 * participants}, "livekit"
            )
            ledger.refresh()  # pick up usage recorded by other processes
            voice_ok = ledger.voice_allowed()
            if mode == "lucy" and not voice_paused[0] and not voice_ok:
                voice_paused[0] = True
                session.output.set_audio_enabled(False)
                await panel(
                    {
                        "type": "session_end",
                        "reason": "voice paused: Cartesia credits nearly used; Chat continues",
                    }
                )
            if time.monotonic() - start > MAX_SESSION_S or ledger.headroom() <= 0:
                reason = "time limit" if ledger.headroom() > 0 else "spending limit"
                await panel({"type": "session_end", "reason": reason})
                if mode == "lucy":  # the term test has no TTS: never let saying block the stop
                    with contextlib.suppress(Exception):
                        await session.say(f"We've reached the spike's {reason}, so I'll stop here.")
                ctx.shutdown(reason=reason)
                return

    @session.on("user_state_changed")
    def _idle(ev):  # voice idle timeout: user away for user_away_timeout seconds
        if ev.new_state == "away" and mode == "lucy":
            ctx.shutdown(reason="idle timeout")

    await session.start(agent, room=ctx.room, room_options=options, record=False)
    if mode == "lucy":
        try:  # open the Responses WebSocket now so the first reply is not a cold start
            session.llm.prewarm()
        except Exception:  # prewarm is an optimisation only
            log.debug("llm prewarm unavailable")
    if mode == "lucy" and not ledger.voice_allowed():
        voice_paused[0] = True
        session.output.set_audio_enabled(False)
        await panel(
            {
                "type": "session_end",
                "reason": "voice off: record the Cartesia balance or reserve reached; Chat works",
            }
        )
    task = asyncio.create_task(guard())

    async def _stop() -> None:
        task.cancel()

    ctx.add_shutdown_callback(_stop)


def main() -> None:
    creds = config.load()  # refuses on missing values or forbidden credential names
    server.update_options(
        ws_url=creds.get("LIVEKIT_URL"),
        api_key=creds.get("LIVEKIT_API_KEY"),
        api_secret=creds.get("LIVEKIT_API_SECRET"),
    )
    cli.run_app(server)


if __name__ == "__main__":
    main()
