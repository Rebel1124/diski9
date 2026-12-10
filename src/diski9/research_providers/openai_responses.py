"""OpenAI Responses API adapter for match research and fact-checks (Phase 9 CP9.5-B).

Transport only, ported from the accepted feasibility spike (``spikes/lucy/lucy_spike/
research.py`` and ``lookup.py``). It receives exactly the approved inputs - the
methodology text, the market-free research input, the strict output schema and the web
search tool - and returns the parsed structured output, reported usage, provider
grounding metadata and application-observed timing. It holds no database handle,
repository, analytics, owner tools or market data, and never retries:

* ``max_retries=0`` on the client and on every request;
* if ``filters.blocked_domains`` is rejected the request fails (no flag-only re-send);
* ``store=false``; Standard tier; strict ``json_schema`` output.

Settings: investigation ``gpt-6.2-sol``, default reasoning, its tool-call allowance,
output ceiling and deadline taken from ``match_research.limits.INVESTIGATION_LIMITS``
(CP9.5-C2a Candidate D: 12 hosted tool calls, 20,000 output tokens including reasoning,
600 s); fact-check (accepted feasibility settings, D-5-3) low reasoning, 3 searches,
1,500 output tokens, 45 s. The overall deadline
and cancellation are enforced by ``workers`` on the caller side; connect, read, write
and pool timeouts bound each HTTP operation. Hosted search content adds input tokens
beyond the application's direct control: the pre-send input budget bounds only what the
application sends.

The ``openai`` package (optional ``lucy`` extra) is imported only by ``build_client``.
Tests inject scripted fake clients; no network call happens in development, tests or CI.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import date

from diski9.match_research import leakage, projection
from diski9.match_research.grounding import Grounding
from diski9.match_research.limits import INVESTIGATION_LIMITS
from diski9.match_research.provider import (
    ObservedTiming,
    ProviderFailure,
    ProviderRequest,
    ProviderResult,
)

from .workers import utc_now

MODEL = "gpt-6.2-sol"


@dataclass(frozen=True)
class ProviderSettings:
    kind: str  # investigation or fact_check
    model: str = MODEL
    service_tier: str = "default"  # Standard tier
    reasoning_effort: str | None = None  # None: the model's default reasoning
    # investigation defaults come from the single limits authority (never edited here)
    max_tool_calls: int = INVESTIGATION_LIMITS.max_tool_calls
    max_output_tokens: int = INVESTIGATION_LIMITS.max_output_tokens
    deadline_s: float = INVESTIGATION_LIMITS.deadline_s
    search_context_size: str = "medium"
    stream: bool = True
    max_input_chars: int = 120_000  # pre-send budget for what the application sends
    connect_timeout_s: float = 10.0
    write_timeout_s: float = 30.0
    pool_timeout_s: float = 10.0

    def public(self) -> dict:
        """Recorded with each run: settings only, never credentials."""
        return asdict(self)


INVESTIGATION = ProviderSettings(
    kind="investigation",
    max_tool_calls=INVESTIGATION_LIMITS.max_tool_calls,
    max_output_tokens=INVESTIGATION_LIMITS.max_output_tokens,
    deadline_s=INVESTIGATION_LIMITS.deadline_s,
)
FACT_CHECK = ProviderSettings(
    kind="fact_check",
    reasoning_effort="low",
    max_tool_calls=3,
    max_output_tokens=1500,
    deadline_s=45.0,
    search_context_size="low",
    stream=False,
    max_input_chars=6000,
)


# CP9.5-C2b collaborative assessment (P9-C2B-LIVE): reasoning over the sealed research and
# the owner's argument only. No tools (no web search, no research call), strict schema,
# store=false; the output ceiling includes reasoning.
ASSESSMENT = ProviderSettings(
    kind="assessment",
    max_tool_calls=0,
    max_output_tokens=6000,
    deadline_s=120.0,
    stream=False,
    max_input_chars=24_000,
)

# CP9.5-C3-L discussion probes (P9-PT-C3L-AUTH): one conversational reply from Lucy over a
# compact application-supplied Power & Tempo view. No tools, strict schema, store=false;
# low reasoning (a conversational turn); the output ceiling includes reasoning.
DISCUSSION_PROBE = ProviderSettings(
    kind="discussion_probe",
    reasoning_effort="low",
    max_tool_calls=0,
    max_output_tokens=1600,
    deadline_s=90.0,
    stream=False,
    max_input_chars=18_000,
)
TOOL_FREE_SETTINGS = (ASSESSMENT, DISCUSSION_PROBE)


@dataclass(frozen=True)
class Timeouts:
    connect: float
    read: float
    write: float
    pool: float


class InputTooLarge(ValueError):
    """The request the application would send exceeds the pre-send input budget."""


# ------------------------------------------------------------------ response helpers
def _get(o, name, default=None):
    return o.get(name, default) if isinstance(o, dict) else getattr(o, name, default)


def _code(value) -> str:
    return re.sub(r"[^a-z0-9_]", "", str(value or "").lower())[:32] or "unknown"


def classify(exc: BaseException) -> str:
    """Failure reason code for an exception (never its message)."""
    if isinstance(exc, ProviderFailure):
        return exc.reason
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, json.JSONDecodeError):
        return "invalid_json"
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    if name == "APITimeoutError":
        return "provider_timeout"
    if name == "APIConnectionError":
        return "connection_error"
    if status == 429 or name == "RateLimitError":
        return "rate_limited"
    if isinstance(status, int):
        return f"http_{status}"
    return f"unexpected:{_code(name)}"


def usage_from(resp, searches: int) -> dict | None:
    """Billable usage units reported on a response (None when absent)."""
    u = _get(resp, "usage", None)
    if not u:
        return None
    cached = _get(_get(u, "input_tokens_details", {}) or {}, "cached_tokens", 0) or 0
    return {
        "openai_input": max((_get(u, "input_tokens", 0) or 0) - cached, 0),
        "openai_cached_input": cached,
        "openai_output": _get(u, "output_tokens", 0) or 0,
        "openai_web_search_call": searches,
    }


# CP9.5-E usage telemetry (P9-CP95E-TELEMETRY): diagnostic only. Built from the usage
# metadata already present on the response (no extra request); never used for pricing,
# reservations or settlement (``usage_from`` is unchanged) and not sealed or persisted.
# Missing or malformed values are ``None`` (unavailable), never zero. Reasoning content
# is never read: only the provider's token counts.
TELEMETRY_SCHEMA = "research.usage_telemetry/1"
CHARS_PER_TOKEN_ESTIMATE = 4


def _count(value) -> int | None:
    """A provider-reported token count, or None when absent or malformed."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def usage_telemetry(resp, searches: int, *, visible_text: str | None = None) -> dict:
    """Provider-reported, application-measured, derived and estimated usage of one call.

    * ``provider_reported``: token counts and completion status exactly as reported
      (``None`` when unavailable or malformed).
    * ``measured``: what the application observed itself (search calls counted from the
      response or stream; characters of the visible structured output it received).
    * ``derived``: ``non_reasoning_output_tokens`` = output - reasoning tokens. All
      non-reasoning output (the structured answer and any other generated tokens); it is
      not an exact count of the visible structured output.
    * ``estimated``: visible structured-output tokens at about four characters per token.
    """
    u = _get(resp, "usage", None) if resp is not None else None
    u = u if u is not None and not isinstance(u, (str, bytes, int, float, list)) else None
    itd = _get(u, "input_tokens_details", None) if u is not None else None
    otd = _get(u, "output_tokens_details", None) if u is not None else None
    reported = {
        "input_tokens": _count(_get(u, "input_tokens")) if u is not None else None,
        "cached_input_tokens": _count(_get(itd, "cached_tokens")) if itd is not None else None,
        "output_tokens": _count(_get(u, "output_tokens")) if u is not None else None,
        "reasoning_tokens": _count(_get(otd, "reasoning_tokens")) if otd is not None else None,
        "total_tokens": _count(_get(u, "total_tokens")) if u is not None else None,
    }
    status = _get(resp, "status", None) if resp is not None else None
    details = _get(resp, "incomplete_details", None) if resp is not None else None
    reason = _get(details, "reason", None) if details is not None else None
    completion = {
        "status": _code(status) if isinstance(status, str) else None,
        "incomplete_reason": _code(reason) if isinstance(reason, str) else None,
    }
    out_t, rea_t = reported["output_tokens"], reported["reasoning_tokens"]
    consistent = out_t is not None and rea_t is not None and rea_t <= out_t
    chars = len(visible_text) if isinstance(visible_text, str) else None
    tel = {
        "schema": TELEMETRY_SCHEMA,
        "provider_reported": reported,
        "completion": completion,
        "measured": {"search_calls": searches, "visible_output_characters": chars},
        "derived": {"non_reasoning_output_tokens": out_t - rea_t if consistent else None},
        "estimated": {
            "visible_output_tokens": -(-chars // CHARS_PER_TOKEN_ESTIMATE) if chars else None,
            "basis": f"visible characters / {CHARS_PER_TOKEN_ESTIMATE}",
        },
        "unavailable": sorted(k for k, v in reported.items() if v is None)
        + (["completion.status"] if completion["status"] is None else []),
    }
    if out_t is not None and rea_t is not None and not consistent:
        tel["inconsistent"] = ["reasoning_tokens exceeds output_tokens"]
    return tel


def grounding_from(resp) -> tuple[Grounding, int]:
    """Provider grounding metadata of a final response and the number of searches."""
    searches, search_sources, opened, notes = 0, [], [], []
    for item in _get(resp, "output", []) or []:
        t = _get(item, "type")
        if t == "web_search_call":
            action = _get(item, "action", {}) or {}
            at = _get(action, "type", "search")
            if at in ("open_page", "find_in_page", "find"):
                if _get(action, "url"):
                    opened.append(_get(action, "url"))
                continue
            searches += 1
            src = _get(action, "sources", None)
            search_sources.append(
                None if src is None else [_get(s, "url") for s in src if _get(s, "url")]
            )
        elif t == "message":
            for part in _get(item, "content", []) or []:
                for a in _get(part, "annotations", []) or []:
                    if _get(a, "type", "url_citation") == "url_citation" and _get(a, "url"):
                        notes.append(_get(a, "url"))
    g = Grounding.build(searches=searches, search_sources=search_sources, opened=opened,
                        annotations=notes)  # fmt: skip
    return g, searches


def output_text(resp) -> str:
    text = ""
    for item in _get(resp, "output", []) or []:
        if _get(item, "type") == "message":
            for part in _get(item, "content", []) or []:
                if _get(part, "type") == "output_text":
                    text += _get(part, "text", "") or ""
    return text


# ------------------------------------------------------------------ the adapter
class OpenAIResponsesProvider:
    name = "openai"

    def __init__(self, client, settings: ProviderSettings = INVESTIGATION, *, clock=utc_now):
        self.client = client
        self.cfg = settings
        self.model = settings.model
        self.clock = clock

    @property
    def settings(self) -> dict:
        return self.cfg.public()

    def metadata(self) -> dict:
        """Provider metadata sealed with a run (no credentials)."""
        return {"provider": self.name, "model": self.model, "settings": self.settings}

    # ----------------------------------------------------------- request building
    def _tool(self) -> dict:
        return {
            "type": "web_search",
            "search_context_size": self.cfg.search_context_size,
            "filters": {"blocked_domains": list(leakage.BLOCKED_DOMAINS)},
        }

    def _base(self, instructions: str, user_input: str, schema_name: str, schema: dict) -> dict:
        req = {
            "model": self.model,
            "instructions": instructions,
            "input": user_input,
            "tools": [self._tool()],
            "include": ["web_search_call.action.sources"],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                }
            },  # fmt: skip
            "max_output_tokens": self.cfg.max_output_tokens,
            "max_tool_calls": self.cfg.max_tool_calls,
            "store": False,
            "service_tier": self.cfg.service_tier,
            "stream": self.cfg.stream,
        }
        if self.cfg.reasoning_effort:
            req["reasoning"] = {"effort": self.cfg.reasoning_effort}
        return req

    def build_request(self, request: ProviderRequest) -> dict:
        user_input = "Research this fixture. Market-free Diski 9 data:\n" + json.dumps(
            projection.model_view(request.research_input), separators=(",", ":"),
            sort_keys=True,
        )  # fmt: skip
        return self._base(request.methodology, user_input, "match_research",
                          request.output_schema)  # fmt: skip

    def check_input(self, request: ProviderRequest) -> None:
        self._check_payload(self.build_request(request))

    def _check_payload(self, payload: dict) -> None:
        size = len(payload["instructions"]) + len(payload["input"])
        if size > self.cfg.max_input_chars:
            raise InputTooLarge(f"{size} characters exceed the {self.cfg.max_input_chars} budget")

    def _timeout(self):
        """Per-operation HTTP timeouts: connect, read (bounded by the overall deadline),
        write and pool. ``openai.Timeout`` when the SDK is installed (a real client);
        otherwise an equivalent plain record for scripted test clients."""
        t = Timeouts(self.cfg.connect_timeout_s, self.cfg.deadline_s, self.cfg.write_timeout_s,
                     self.cfg.pool_timeout_s)  # fmt: skip
        try:
            import openai
        except ImportError:
            return t
        return openai.Timeout(connect=t.connect, read=t.read, write=t.write, pool=t.pool)

    def _create(self, payload: dict, handle):
        client = self.client.with_options(max_retries=0, timeout=self._timeout())
        if handle is not None:
            # atomic with the caller's stop(): a stopped call never dispatches (R-1)
            if not handle.commit_dispatch():
                # stopped first (cancellation or deadline), or the execution budget has
                # already expired: nothing is sent (settled not_sent)
                reason = "timeout" if getattr(handle, "deadline_expired", False) else "cancelled"
                raise ProviderFailure("request", reason)
            # final application check before invoking the SDK (targeted corrections B,
            # E3): a stop, cancellation or deadline observed here refuses invocation;
            # still settled conservatively because dispatch was committed. The check's
            # lock is released before the SDK call, so a small window remains.
            if not handle.enter_provider_call():
                reason = "timeout" if getattr(handle, "deadline_expired", False) else "cancelled"
                raise ProviderFailure("request", reason)
        resp = client.responses.create(**payload)
        if handle is not None:
            handle.mark_responded()
        return resp

    # ----------------------------------------------------------- investigation
    def research(self, request: ProviderRequest, *, handle=None) -> ProviderResult:
        payload = self.build_request(request)
        self._check_payload(payload)
        return self._run(payload, handle)

    def _run(self, payload: dict, handle) -> ProviderResult:
        t0 = time.monotonic()
        st = {"stage": "request", "searches": 0}
        final = end = None

        def stage(s):
            st["stage"] = s
            if handle is not None:
                handle.stage = s

        def fail(stage_name, reason, resp=None):
            searches = max(st["searches"], grounding_from(resp)[1] if resp else 0)
            sent_at = handle.sent_at if handle is not None else None
            failure = ProviderFailure(
                stage_name, reason, elapsed_s=time.monotonic() - t0, searches=searches,
                usage=usage_from(resp, searches) if resp is not None else None,
                timing=ObservedTiming(sent_at, None, self.clock()),
            )  # fmt: skip
            failure.telemetry = usage_telemetry(
                resp, searches, visible_text=output_text(resp) if resp is not None else None
            )
            return failure

        try:
            if self.cfg.stream:
                stream = self._create(payload, handle)
                close = getattr(stream, "close", None)
                if handle is not None and close is not None:
                    handle.register_closer(close)
                try:
                    for ev in stream:
                        if handle is not None and handle.should_stop:
                            raise fail(st["stage"], "cancelled")
                        et = _get(ev, "type", "")
                        if et == "response.web_search_call.searching":
                            st["searches"] += 1
                            stage("searching")
                        elif et == "response.output_text.delta":
                            if st["stage"] != "writing":
                                stage("writing")
                        elif et == "response.output_text.done":
                            stage("awaiting_final")
                        elif et == "response.completed":
                            final = _get(ev, "response")
                            stage("parsing")
                        elif et == "response.incomplete":
                            end = _get(ev, "response")
                            details = _get(end, "incomplete_details", {}) or {}
                            raise fail(st["stage"], f"incomplete:{_code(_get(details, 'reason'))}",
                                       end)  # fmt: skip
                        elif et == "response.failed":
                            end = _get(ev, "response")
                            err = _get(end, "error", {}) or {}
                            raise fail(st["stage"], f"provider_failed:{_code(_get(err, 'code'))}",
                                       end)  # fmt: skip
                        elif et == "error":
                            raise fail(st["stage"], f"provider_failed:{_code(_get(ev, 'code'))}")
                        elif st["stage"] == "request":
                            stage("thinking")
                finally:
                    if close is not None:
                        with contextlib.suppress(Exception):  # best effort
                            close()
                if final is None:
                    raise fail(st["stage"], "stream_ended")
            else:
                final = self._create(payload, handle)
                status = _get(final, "status", "completed")
                if status == "incomplete":
                    details = _get(final, "incomplete_details", {}) or {}
                    raise fail("request", f"incomplete:{_code(_get(details, 'reason'))}", final)
                if status == "failed":
                    err = _get(final, "error", {}) or {}
                    raise fail("request", f"provider_failed:{_code(_get(err, 'code'))}", final)
        except ProviderFailure:
            raise
        except Exception as exc:  # noqa: BLE001 - classified, never its text
            raise fail(st["stage"], classify(exc), end) from exc
        received = self.clock()
        grounding, searches = grounding_from(final)
        usage = usage_from(final, searches)
        text = output_text(final)
        if not text:
            raise fail("parsing", "no_output", final)
        try:
            output = json.loads(text)
        except json.JSONDecodeError as exc:
            raise fail("parsing", "invalid_json", final) from exc
        sent_at = handle.sent_at if handle is not None else None
        return ProviderResult(output, usage or {}, round(time.monotonic() - t0, 2), grounding,
                              ObservedTiming(sent_at, received),
                              usage_telemetry(final, searches, visible_text=text))  # fmt: skip

    # ----------------------------------------------------------- fact-check
    def lookup(self, question: str, *, handle=None, today: date | None = None) -> ProviderResult:
        from diski9.research_service.fact_check import INSTRUCTIONS, SCHEMA

        payload = self._base(
            INSTRUCTIONS.format(today=(today or self.clock().date()).isoformat()),
            question, "football_fact_check", SCHEMA,
        )  # fmt: skip
        self._check_payload(payload)
        return self._run(payload, handle)


def _assessment_payload(provider, instructions: str, user_input: str, schema: dict) -> dict:
    payload = provider._base(instructions, user_input, "collaborative_assessment", schema)
    for k in ("tools", "include", "max_tool_calls"):
        payload.pop(k, None)
    return payload


def assess(provider, instructions: str, user_input: str, schema: dict, *, handle=None):
    """One tool-free structured call: a collaborative assessment (CP9.5-C2b) or a C3-L
    discussion probe. Refuses any provider not configured with :data:`ASSESSMENT` or
    :data:`DISCUSSION_PROBE` and any input over its pre-send budget."""
    if provider.cfg not in TOOL_FREE_SETTINGS:
        raise ValueError("an assessment needs the ASSESSMENT (or DISCUSSION_PROBE) settings")
    payload = _assessment_payload(provider, instructions, user_input, schema)
    provider._check_payload(payload)
    return provider._run(payload, handle)


def build_client(api_key_env: str = "OPENAI_API_KEY"):
    """A real OpenAI client (optional ``lucy`` extra), without automatic retries. Only
    called after the explicit enable setting and key presence were checked; the key is
    read by the SDK from the environment and never logged or recorded."""
    if not os.environ.get(api_key_env):
        raise RuntimeError(f"{api_key_env} is not configured")
    import openai  # optional dependency: uv sync --extra lucy

    return openai.OpenAI(
        max_retries=0,
        timeout=openai.Timeout(connect=10.0, read=180.0, write=30.0, pool=10.0),
    )


__all__ = [
    "ASSESSMENT",
    "DISCUSSION_PROBE",
    "FACT_CHECK",
    "INVESTIGATION",
    "MODEL",
    "InputTooLarge",
    "OpenAIResponsesProvider",
    "ProviderSettings",
    "build_client",
    "classify",
    "grounding_from",
    "usage_from",
    "usage_telemetry",
]
