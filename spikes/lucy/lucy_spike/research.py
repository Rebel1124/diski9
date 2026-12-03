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
import json
import os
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
- Use only information published before kickoff. Cite every factual claim.
- spoken_summary: two or three short conversational sentences for speech, no numbers
  beyond one decimal place, no URLs.
"""


class ResearchError(RuntimeError):
    pass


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


def projection_for_research(extract: dict) -> dict:
    """The allowlisted, market-free research input (defence in depth: re-filtered)."""
    sp = extract.get("starting_point") or {}
    return {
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


def build_request(extract: dict, *, model: str = MODEL, mode: str = BLOCKED_DOMAINS_MODE) -> dict:
    if extract.get("state") != "A" or not extract.get("starting_point"):
        raise ResearchError("no reliable independent starting point (State C): research refused")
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
        raise ResearchError("no structured output returned")
    u = _get(resp, "usage", {}) or {}
    cached = _get(_get(u, "input_tokens_details", {}) or {}, "cached_tokens", 0) or 0
    usage = {
        "openai_input": max((_get(u, "input_tokens", 0) or 0) - cached, 0),
        "openai_cached_input": cached,
        "openai_output": _get(u, "output_tokens", 0) or 0,
        "openai_web_search_call": searches,
    }
    return json.loads(text), sorted(set(urls)), searches, usage


def validate(assessment: dict, base: dict) -> dict:
    cats = assessment.get("categories") or []
    keys = [c.get("key") for c in cats]
    if sorted(keys) != sorted(framework.RESEARCH_KEYS):
        raise ResearchError(f"expected the five categories once each, got {keys}")
    adj = {c["key"]: {"home": c["home"], "away": c["away"]} for c in cats}
    try:
        return framework.validate_adjustments(adj, base)
    except framework.ProposalError as e:
        raise ResearchError(f"invalid proposal: {e}") from e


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
    timeout_s: float = budget.LIMITS["research_timeout_s"],
) -> ResearchResult:
    ledger.check_open()
    req = build_request(extract)
    reservation = ledger.reserve(budget.research_reservation(), "research")
    t0 = time.monotonic()
    mode = BLOCKED_DOMAINS_MODE
    warnings: list[str] = []
    final = None
    try:

        async def _consume(request):
            nonlocal final
            searches = 0
            stream = await client.responses.create(**request)
            async for ev in stream:
                et = _get(ev, "type", "")
                if et == "response.web_search_call.searching":
                    searches += 1
                    await _notify(progress, f"searching ({searches})")
                elif et == "response.output_text.delta" and final is None:
                    pass
                elif et in ("response.completed", "response.incomplete"):
                    final = _get(ev, "response")
                elif et in ("response.failed", "error"):
                    raise ResearchError(f"provider error: {_get(ev, 'message') or et}")

        await _notify(progress, "started")
        try:
            await asyncio.wait_for(_consume(req), timeout_s)
        except Exception as e:  # blocked_domains not accepted -> retry once, flag-only
            if mode == "filters" and "blocked_domains" in str(e):
                mode = "flag"
                warnings.append(
                    "blocked_domains not accepted by the API; citations scanned instead"
                )
                req = build_request(extract, mode="flag")
                await asyncio.wait_for(_consume(req), timeout_s)
            else:
                raise
        if final is None:
            raise ResearchError("stream ended without a final response")
        await _notify(progress, "validating")
        assessment, urls, searches, usage = parse_response(final)
        base = extract["starting_point"]["estimated_goals"]
        bd = validate(assessment, base)
    except BaseException:
        # Usage of a failed or cancelled call is unknown: charge the pessimistic
        # reservation so the local guard never under-counts.
        ledger.settle(reservation, budget.research_reservation())
        raise
    usd = ledger.settle(reservation, usage)
    scan = leakage.scan(json.dumps(assessment), urls)
    if assessment.get("post_match_information_found"):
        warnings.append("post-match information was encountered and flagged")
    await _notify(progress, "done")
    return ResearchResult(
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
    )
