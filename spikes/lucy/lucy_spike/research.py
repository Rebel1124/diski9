"""Structured single-match research: OpenAI Responses API + hosted web search.

Independence controls (design record 6.2):
* the request is built ONLY from the methodology and the market-free fixture
  projection, never from the conversation;
* no odds tool; bookmaker domains excluded (or flagged when exclusion is unavailable);
* the validated output is sealed before any market comparison;
* a pattern scan flags possible market exposure.

The OpenAI client is injected, so tests run with a scripted fake (no network, no cost).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from . import budget, framework, leakage

MODEL = os.environ.get("LUCY_MODEL", "gpt-6.2-sol")
SERVICE_TIER = "default"  # Standard tier
# Research keeps the model's default reasoning (verified live in Test 1b: Responses API +
# web_search + strict schema works with it). Set LUCY_RESEARCH_REASONING to compare levels.
RESEARCH_REASONING = os.environ.get("LUCY_RESEARCH_REASONING", "")
# "filters" sends filters.blocked_domains (documented, not in SDK types); "flag" only
# scans citations afterwards. The live test confirms which the API accepts.
BLOCKED_DOMAINS_MODE = os.environ.get("LUCY_BLOCKED_DOMAINS_MODE", "filters")

FINDING = {
    "type": "object",
    "additionalProperties": False,
    "required": ["claim", "evidence_class", "source_urls", "affects", "freshness"],
    "properties": {
        "claim": {"type": "string"},
        "evidence_class": {"type": "string", "enum": list(framework.EVIDENCE_CLASSES)},
        "source_urls": {"type": "array", "items": {"type": "string"}},
        "affects": {
            "type": "string",
            "enum": ["home_attack", "home_defence", "away_attack", "away_defence", "both", "none"],
        },
        "freshness": {"type": "string"},
    },
}
CATEGORY = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "key",
        "home",
        "away",
        "rationale",
        "fact_confidence",
        "impact_confidence",
        "baseline_already_reflects",
        "findings",
    ],
    "properties": {
        "key": {"type": "string", "enum": list(framework.RESEARCH_KEYS)},
        "home": {"type": "number"},
        "away": {"type": "number"},
        "rationale": {"type": "string"},
        "fact_confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "impact_confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "baseline_already_reflects": {"type": "boolean"},
        "findings": {"type": "array", "items": FINDING},
    },
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "summary",
        "spoken_summary",
        "categories",
        "overlap_note",
        "post_match_information_found",
        "uncertainty",
    ],
    "properties": {
        "summary": {"type": "string"},
        "spoken_summary": {"type": "string"},
        "categories": {"type": "array", "items": CATEGORY},
        "overlap_note": {"type": "string"},
        "post_match_information_found": {"type": "boolean"},
        "uncertainty": {"type": "string"},
    },
}

INDEPENDENCE_RULES = """\
Independence rules (State A):
- Do not search for, read, use or mention betting odds, bookmaker prices, implied
  probabilities, tipsters or betting previews. If a page mentions prices, ignore them.
- Base adjustments only on football information: availability, fitness, schedule,
  tactics, conditions, motivation and context the statistical model does not capture.
- The starting estimated goals come from the Diski 9 Goal Model; adjust only for what it
  cannot know. 0.00 is the right answer when evidence is unclear or already reflected.
- No double counting, not a blanket ban. Governing rule: never count again
  information already reflected in the baseline. Results, form and league positions up
  to the baseline's information_cutoff are in the model. The cutoff is evidence of what
  is incremental, not proof: earlier information may still be missing from the model,
  and later information may already be reflected. Genuinely new, relevant, verified
  information (for example results AFTER the cutoff) may justify an adjustment within
  the normal limits, but new information does not automatically warrant one. When you
  adjust for it, the rationale must say why it is incremental (not already reflected)
  and why it is material; set baseline_already_reflects accordingly.
- Use only information published before kickoff. Cite every factual claim.
- spoken_summary: two or three short conversational sentences for speech, no numbers
  beyond one decimal place, no URLs.
"""


class ResearchError(RuntimeError):
    """A research refusal or failure. ``reason`` is a short machine code (never provider
    text); the message is the spike's own wording and safe to show."""

    reason = "research_error"

    def __init__(self, message: str, reason: str | None = None):
        super().__init__(message)
        if reason:
            self.reason = reason


# Stages of one investigation, in order (privacy-safe diagnostics, Test 5 run 2 review)
STAGES = (
    "reserve",  # local budget reservation
    "request",  # request sent, waiting for the first provider event
    "thinking",  # provider accepted the request; reasoning before searching or writing
    "searching",  # web search calls in progress
    "writing",  # structured output is streaming
    "awaiting_final",  # stream open, final response not yet received
    "parsing",  # final response received, JSON being read
    "validating",  # five categories and limits being checked
    "done",
)

# Plain-English wording for each failure reason (spoken by Lucy; no provider text)
REASON_TEXT = {
    "timeout": "it ran past the research time limit",
    "provider_timeout": "the research service did not answer in time",
    "connection_error": "the connection to the research service failed",
    "rate_limited": "the research service was busy (rate limited)",
    "incomplete": "the research service stopped before finishing its answer",
    "provider_failed": "the research service reported an error",
    "stream_ended": "the research service closed the connection before finishing",
    "no_output": "the research service returned no findings",
    "invalid_json": "the findings came back in an unreadable form",
    "schema": "the findings did not cover the five categories correctly",
    "invalid_proposal": "the proposed adjustments broke the allowed limits",
    "input_changed": "the research inputs changed while it was running",
    "budget": "the local spending limit would have been exceeded",
    "unexpected": "of an unexpected internal error",
}


def _code(value) -> str:
    """A provider code reduced to [a-z0-9_], at most 32 characters (no free text)."""
    return re.sub(r"[^a-z0-9_]", "", str(value or "").lower())[:32] or "unknown"


def classify(exc: BaseException) -> str:
    """Failure reason code for any exception (never its message)."""
    if isinstance(exc, ResearchError):
        return exc.reason
    if isinstance(exc, asyncio.TimeoutError | TimeoutError):
        return "timeout"
    if isinstance(exc, budget.BudgetExceeded) or type(exc).__name__ == "BudgetExceeded":
        return "budget"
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


def reason_text(reason: str) -> str:
    base = reason.split(":", 1)[0]
    if base.startswith("http_"):
        return f"the research service returned an HTTP {base[5:]} error"
    return REASON_TEXT.get(base, REASON_TEXT["unexpected"])


class ResearchFailed(ResearchError):
    """A failed investigation with privacy-safe diagnostics: stage, reason code, elapsed
    seconds, searches seen, whether output had started and whether provider usage was
    reported. No findings, numbers or provider text are carried."""

    def __init__(
        self,
        stage: str,
        reason: str,
        *,
        elapsed_s: float,
        searches: int,
        output_started: bool,
        usage_reported: bool,
        charged_usd: float,
        detail: str = "",
    ):
        self.stage, self.elapsed_s, self.searches = stage, round(elapsed_s, 2), searches
        self.output_started, self.usage_reported = output_started, usage_reported
        self.charged_usd = charged_usd
        msg = f"research failed at stage '{stage}': {reason}" + (f" ({detail})" if detail else "")
        super().__init__(msg, reason)

    def as_dict(self) -> dict:
        return {
            "stage": self.stage,
            "reason": self.reason,
            "reason_text": reason_text(self.reason),
            "elapsed_s": self.elapsed_s,
            "searches": self.searches,
            "output_started": self.output_started,
            "usage_reported": self.usage_reported,
            "charged_usd_estimate": self.charged_usd,
        }


@dataclass
class ResearchResult:
    assessment: dict
    breakdown: dict
    citations: list[str]
    leakage: dict
    usage: dict
    cost_usd: float
    seconds: float
    searches: int
    blocked_domains_mode: str
    warnings: list[str] = field(default_factory=list)
    input_sha256: str = ""
    reasoning_tokens: int = 0


def baseline_information(extract: dict) -> dict:
    """What the selected baseline already knows: its source and information cutoff.
    For the Diski 9 Goal Model (source 'model') the cutoff is the kickoff of the latest
    stored result used by the model; anything after it is NOT in the baseline. (A
    market-implied baseline, State B, would instead reflect public information up to its
    capture time; it is never part of State A research input.)"""
    sp = extract.get("starting_point") or {}
    fr = extract.get("freshness") or {}
    return {
        "source": sp.get("source"),
        "information_cutoff": fr.get("latest_result_kickoff"),
        "cutoff_basis": "kickoff of the latest stored result in the model's data",
        "store_ingested": fr.get("latest_ingestion"),
    }


def projection_for_research(extract: dict) -> dict:
    """The allowlisted, market-free research input (defence in depth: re-filtered)."""
    sp = extract.get("starting_point") or {}
    return {
        "baseline_information": baseline_information(extract),
        "fixture": extract.get("fixture"),
        "starting_point": {
            "source": sp.get("source"),
            "label": sp.get("label"),
            "estimated_goals": sp.get("estimated_goals"),
            "probabilities": sp.get("probabilities"),
        },
        "teams": extract.get("teams"),
        "head_to_head": extract.get("head_to_head"),
        "league_baseline": extract.get("league_baseline"),
        "freshness": extract.get("freshness"),
        "notes": extract.get("notes"),
    }


def input_digest(extract: dict) -> str:
    """SHA-256 of the exact market-free research input (binds a run to its inputs)."""
    blob = json.dumps(projection_for_research(extract), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def build_request(extract: dict, *, model: str = MODEL, mode: str = BLOCKED_DOMAINS_MODE) -> dict:
    if extract.get("state") != "A" or not extract.get("starting_point"):
        raise ResearchError(
            "no reliable independent starting point (State C): research refused", "state_c"
        )
    tool: dict = {"type": "web_search", "search_context_size": "medium"}
    if mode == "filters":
        tool["filters"] = {"blocked_domains": list(leakage.BLOCKED_DOMAINS)}
    extra = {"reasoning": {"effort": RESEARCH_REASONING}} if RESEARCH_REASONING else {}
    return extra | {
        "model": model,
        "instructions": framework.methodology_text() + "\n\n" + INDEPENDENCE_RULES,
        "input": "Research this fixture. Market-free Diski 9 data:\n"
        + json.dumps(projection_for_research(extract), separators=(",", ":")),
        "tools": [tool],
        "include": ["web_search_call.action.sources"],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "lucy_match_research",
                "schema": SCHEMA,
                "strict": True,
            }
        },
        "max_output_tokens": budget.LIMITS["max_output_tokens_research"],
        "max_tool_calls": budget.LIMITS["web_searches_per_investigation"],
        "store": False,
        "service_tier": SERVICE_TIER,
        "stream": True,
    }


def _get(o, name, default=None):
    return o.get(name, default) if isinstance(o, dict) else getattr(o, name, default)


def parse_response(resp) -> tuple[dict, list[str], int, dict]:
    """Assessment JSON, cited URLs, number of searches and usage from a final response."""
    text, urls, searches = "", [], 0
    for item in _get(resp, "output", []) or []:
        t = _get(item, "type")
        if t == "web_search_call":
            searches += 1
            for s in _get(_get(item, "action", {}) or {}, "sources", []) or []:
                if _get(s, "url"):
                    urls.append(_get(s, "url"))
        elif t == "message":
            for part in _get(item, "content", []) or []:
                if _get(part, "type") == "output_text":
                    text += _get(part, "text", "")
                    for a in _get(part, "annotations", []) or []:
                        if _get(a, "url"):
                            urls.append(_get(a, "url"))
    if not text:
        raise ResearchError("no structured output returned", "no_output")
    usage = usage_from(resp, searches)
    try:
        assessment = json.loads(text)
    except json.JSONDecodeError as e:
        raise ResearchError("structured output was not valid JSON", "invalid_json") from e
    return assessment, sorted(set(urls)), searches, usage


def count_searches(resp) -> int:
    return sum(1 for i in (_get(resp, "output", []) or []) if _get(i, "type") == "web_search_call")


def usage_from(resp, searches: int) -> dict | None:
    """Billable usage reported on a final, incomplete or failed response (None if absent)."""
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


def reasoning_tokens(resp) -> int:
    u = _get(resp, "usage", None) or {}
    return _get(_get(u, "output_tokens_details", {}) or {}, "reasoning_tokens", 0) or 0


def validate(assessment: dict, base: dict) -> dict:
    cats = assessment.get("categories") or []
    keys = [c.get("key") for c in cats]
    if sorted(keys) != sorted(framework.RESEARCH_KEYS):
        raise ResearchError(f"expected the five categories once each, got {keys}", "schema")
    adj = {c["key"]: {"home": c["home"], "away": c["away"]} for c in cats}
    try:
        return framework.validate_adjustments(adj, base)
    except framework.ProposalError as e:
        raise ResearchError(f"invalid proposal: {e}", "invalid_proposal") from e


ProgressFn = Callable[[str], Awaitable[None] | None]


async def _notify(progress: ProgressFn | None, msg: str) -> None:
    if progress:
        r = progress(msg)
        if asyncio.iscoroutine(r):
            await r


async def run(
    client,
    extract: dict,
    ledger: budget.Ledger,
    *,
    progress: ProgressFn | None = None,
    timeout_s: float | None = None,
    trace: dict | None = None,
) -> ResearchResult:
    """One investigation. Any failure is raised as ResearchFailed (stage + reason code,
    no provider text); cancellation propagates as CancelledError. ``trace`` (optional)
    is updated live with the current stage and counts, for research_status."""
    timeout_s = budget.LIMITS["research_timeout_s"] if timeout_s is None else timeout_s
    tr = trace if trace is not None else {}
    tr.update(stage="reserve", searches=0, output_started=False)
    t0 = time.monotonic()
    reservation = None
    charged = 0.0
    mode = BLOCKED_DOMAINS_MODE
    warnings: list[str] = []
    final = None
    reported_usage: dict | None = None
    end_response = None
    digest = input_digest(extract)

    async def _consume(request):
        nonlocal final, end_response
        tr["stage"] = "request"
        stream = await client.responses.create(**request)
        try:
            async for ev in stream:
                et = _get(ev, "type", "")
                if et == "response.web_search_call.searching":
                    tr["searches"] += 1
                    tr["stage"] = "searching"
                    await _notify(progress, f"searching ({tr['searches']})")
                elif et == "response.output_text.delta":
                    if not tr["output_started"]:
                        tr["output_started"] = True
                        tr["stage"] = "writing"
                        await _notify(progress, "writing up")
                elif et == "response.completed":
                    final = _get(ev, "response")
                    tr["stage"] = "parsing"
                elif et == "response.incomplete":
                    end_response = _get(ev, "response")
                    details = _get(end_response, "incomplete_details", {}) or {}
                    raise ResearchError(
                        "the provider stopped before completing the response",
                        f"incomplete:{_code(_get(details, 'reason'))}",
                    )
                elif et == "response.failed":
                    end_response = _get(ev, "response")
                    err = _get(end_response, "error", {}) or {}
                    raise ResearchError(
                        "the provider reported a failure",
                        f"provider_failed:{_code(_get(err, 'code'))}",
                    )
                elif et == "error":
                    raise ResearchError(
                        "the provider sent an error event",
                        f"provider_failed:{_code(_get(ev, 'code'))}",
                    )
                elif et == "response.output_text.done":
                    tr["stage"] = "awaiting_final"
                elif tr["stage"] == "request":
                    tr["stage"] = "thinking"  # first provider event (created / in progress)
        finally:
            close = getattr(stream, "close", None)  # release the HTTP stream on any exit
            if close is not None:
                r = close()
                if asyncio.iscoroutine(r):
                    await r

    try:
        ledger.check_open()
        req = build_request(extract)
        reservation = ledger.reserve(budget.research_reservation(), "research")
        await _notify(progress, "started")
        try:
            await asyncio.wait_for(_consume(req), timeout_s)
        except Exception as e:  # blocked_domains not accepted -> one fallback, flag-only
            if (
                mode == "filters"
                and "blocked_domains" in str(e)
                and final is None
                and tr["searches"] == 0
            ):
                mode = "flag"
                warnings.append(
                    "blocked_domains not accepted by the API; citations scanned instead"
                )
                req = build_request(extract, mode="flag")
                remaining = max(timeout_s - (time.monotonic() - t0), 1.0)
                await asyncio.wait_for(_consume(req), remaining)
            else:
                raise
        if final is None:
            raise ResearchError("stream ended without a final response", "stream_ended")
        reported_usage = usage_from(final, count_searches(final))
        tr["stage"] = "parsing"
        assessment, urls, searches, usage = parse_response(final)
        tr["stage"] = "validating"
        await _notify(progress, "validating")
        base = extract["starting_point"]["estimated_goals"]
        bd = validate(assessment, base)
        if input_digest(extract) != digest:
            raise ResearchError("research input changed during the run", "input_changed")
    except asyncio.CancelledError:
        if reservation is not None:
            # usage of a cancelled call is unknown: charge the pessimistic reservation
            ledger.settle(reservation, budget.research_reservation())
        raise
    except Exception as e:
        stage = tr.get("stage", "reserve")
        if reported_usage is None and end_response is not None:
            n = max(tr["searches"], count_searches(end_response))
            reported_usage = usage_from(end_response, n)
        if reservation is not None:
            # charge measured usage when the provider reported it, else the pessimistic
            # reservation, so the local guard never under-counts a failed call
            charged = ledger.settle(reservation, reported_usage or budget.research_reservation())
        reason = classify(e)
        safe_detail = reason in ("schema", "invalid_proposal", "state_c")  # spike's own text
        failure = ResearchFailed(
            stage,
            reason,
            elapsed_s=time.monotonic() - t0,
            searches=tr["searches"],
            output_started=tr["output_started"],
            usage_reported=reported_usage is not None,
            charged_usd=charged,
            detail=str(e) if safe_detail else "",
        )
        tr.update(failure.as_dict())
        raise failure from e
    usd = ledger.settle(reservation, usage)
    scan = leakage.scan(json.dumps(assessment), urls)
    if assessment.get("post_match_information_found"):
        warnings.append("post-match information was encountered and flagged")
    tr["stage"] = "done"
    await _notify(progress, "done")
    res = ResearchResult(
        assessment,
        bd,
        urls,
        scan,
        usage,
        usd,
        round(time.monotonic() - t0, 2),
        searches,
        mode,
        warnings,
        digest,
        reasoning_tokens(final),
    )
    return res
