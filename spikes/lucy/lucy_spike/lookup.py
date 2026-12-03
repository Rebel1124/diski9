"""Targeted football fact-check (interaction type B; Test 5 run 2 review).

A narrow factual question ("who leads the PSL now?", "is X suspended?", "is the owner's
claim right?") answered by OpenAI web search, with sources and dates. It is NOT match
research: no five categories, no adjustments, no numbers for the Match Lab, and it
never touches sealed findings or the user's selections.

Controls:
* small and capped: at most ``LOOKUP_SEARCHES`` web searches, ``LOOKUP_MAX_OUTPUT``
  output tokens (incl. reasoning), reasoning "low", a 45 s timeout, no retry;
* per session: at most ``MAX_LOOKUPS_PER_SESSION`` paid lookups and a reserved spend
  cap ``LOOKUP_SESSION_USD``; identical questions are answered from the session cache;
* every lookup is reserved and settled in the shared ledger under the label "lookup",
  separately from research and chat;
* betting odds and prices are refused (they are only shown after a sealed research run,
  through market_comparison) and bookmaker domains are excluded from search;
* no API-Football: this module only calls the injected OpenAI client.
The OpenAI client is injected, so tests use a scripted fake (no network, no cost).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from datetime import date

from . import budget, leakage, research

MODEL = research.MODEL
LOOKUP_SEARCHES = int(os.environ.get("LUCY_LOOKUP_SEARCHES", "3"))
LOOKUP_MAX_OUTPUT = int(os.environ.get("LUCY_LOOKUP_MAX_OUTPUT", "1500"))
LOOKUP_TIMEOUT_S = float(os.environ.get("LUCY_LOOKUP_TIMEOUT_S", "45"))
LOOKUP_REASONING = os.environ.get("LUCY_LOOKUP_REASONING", "low")
MAX_LOOKUPS_PER_SESSION = int(os.environ.get("LUCY_MAX_LOOKUPS_PER_SESSION", "8"))
LOOKUP_SESSION_USD = float(os.environ.get("LUCY_LOOKUP_SESSION_USD", "1.00"))
MAX_QUESTION_CHARS = 300

ODDS_WORDS = re.compile(
    r"\b(odds|bookmakers?|bookies|betting|bets?|price[sd]?|implied probabilit\w*|tipsters?|"
    r"handicap|over/under|accumulators?|acca)\b",
    re.I,
)

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "answer", "as_of", "sources", "conflicts", "stored_data_note"],
    "properties": {
        "status": {"type": "string", "enum": ["verified", "conflicting", "unavailable"]},
        "answer": {"type": "string"},
        "as_of": {"type": "string"},
        "sources": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["url", "title", "date"],
                "properties": {
                    "url": {"type": "string"},
                    "title": {"type": "string"},
                    "date": {"type": "string"},
                },
            },
        },
        "conflicts": {"type": "string"},
        "stored_data_note": {"type": "string"},
    },
}

INSTRUCTIONS = """\
You answer ONE narrow football fact-check question using web search.
- Search narrowly for exactly what is asked. Prefer official league, club and
  competition sites and reputable, current news outlets. Use at most a few searches.
- Give the answer in one or two plain sentences. Put the date the information is
  current to in as_of (e.g. "3 December 2026" or "after matchday 14").
- List the sources you relied on, each with its publication or update date ("not
  stated" if none). Never invent a source, a date or a statistic.
- status "verified" only when reliable, current sources agree. "conflicting" when they
  disagree: describe the disagreement in conflicts. "unavailable" when you could not find
  reliable current information: say so in answer; do not guess.
- If the question is about a claim, say whether it is true, partly true or false.
- stored_data_note: one short sentence on how this differs from an older stored snapshot
  if that is relevant, else an empty string.
- Never search for, use or mention betting odds, prices, bookmakers or tipsters.
Today's date is {today}.
"""


class LookupRefused(RuntimeError):
    pass


def normalise(question: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", question.lower()))


def reservation() -> dict:
    """Pessimistic usage for one lookup (search content is billed as input tokens)."""
    return {
        "openai_input": 40_000,
        "openai_output": LOOKUP_MAX_OUTPUT,
        "openai_web_search_call": LOOKUP_SEARCHES,
    }


def check_question(question: str) -> str:
    q = " ".join(str(question or "").split())
    if not q:
        raise LookupRefused("a fact-check needs a question")
    if len(q) > MAX_QUESTION_CHARS:
        raise LookupRefused("keep a fact-check to one narrow question")
    if ODDS_WORDS.search(q):
        raise LookupRefused(
            "fact-checks don't cover betting odds or prices; market prices are only shown "
            "after a sealed research run (market_comparison)"
        )
    return q


def build_request(question: str, *, model: str = MODEL, today: date | None = None) -> dict:
    tool = {
        "type": "web_search",
        "search_context_size": "low",
        "filters": {"blocked_domains": list(leakage.BLOCKED_DOMAINS)},
    }
    req = {
        "model": model,
        "instructions": INSTRUCTIONS.format(today=(today or date.today()).isoformat()),
        "input": "Fact-check question: " + question,
        "tools": [tool],
        "include": ["web_search_call.action.sources"],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "lucy_fact_check",
                "schema": SCHEMA,
                "strict": True,
            }
        },
        "max_output_tokens": LOOKUP_MAX_OUTPUT,
        "max_tool_calls": LOOKUP_SEARCHES,
        "store": False,
        "service_tier": research.SERVICE_TIER,
        "stream": False,
    }
    if LOOKUP_REASONING:
        req["reasoning"] = {"effort": LOOKUP_REASONING}
    return req


async def run(
    client, question: str, ledger: budget.Ledger, *, timeout_s: float | None = None
) -> dict:
    """One paid lookup. Returns the validated answer with usage and cost; raises
    research.ResearchFailed (stage + reason code, no provider text) on failure."""
    q = check_question(question)
    timeout_s = LOOKUP_TIMEOUT_S if timeout_s is None else timeout_s
    t0 = time.monotonic()
    stage = "reserve"
    resv = None
    resp = None
    try:
        ledger.check_open()
        resv = ledger.reserve(reservation(), "lookup")
        stage = "request"
        resp = await asyncio.wait_for(client.responses.create(**build_request(q)), timeout_s)
        status = research._get(resp, "status", "completed")
        if status == "incomplete":
            details = research._get(resp, "incomplete_details", {}) or {}
            raise research.ResearchError(
                "lookup incomplete",
                f"incomplete:{research._code(research._get(details, 'reason'))}",
            )
        if status == "failed":
            err = research._get(resp, "error", {}) or {}
            raise research.ResearchError(
                "lookup failed", f"provider_failed:{research._code(research._get(err, 'code'))}"
            )
        stage = "parsing"
        out, urls, searches, usage = research.parse_response(resp)
        stage = "validating"
        if out.get("status") not in ("verified", "conflicting", "unavailable"):
            raise research.ResearchError("lookup status invalid", "schema")
        scan = leakage.scan(json.dumps(out), urls)
    except asyncio.CancelledError:
        if resv is not None:
            ledger.settle(resv, reservation())
        raise
    except Exception as e:
        searches_seen = research.count_searches(resp) if resp is not None else 0
        used = research.usage_from(resp, searches_seen) if resp is not None else None
        charged = ledger.settle(resv, used or reservation()) if resv is not None else 0.0
        raise research.ResearchFailed(
            stage,
            research.classify(e),
            elapsed_s=time.monotonic() - t0,
            searches=searches_seen,
            output_started=resp is not None,
            usage_reported=used is not None,
            charged_usd=charged,
        ) from e
    usd = ledger.settle(resv, usage)
    cited = {s.get("url") for s in out.get("sources", [])}
    return {
        "question": q,
        "status": out["status"],
        "answer": out["answer"],
        "as_of": out["as_of"],
        "sources": out.get("sources", []),
        "search_urls": sorted(set(urls) - cited)[:10],
        "conflicts": out.get("conflicts", ""),
        "stored_data_note": out.get("stored_data_note", ""),
        "possible_market_exposure": scan["possible_market_exposure"],
        "searches": searches,
        "cost_usd_estimate": usd,
        "seconds": round(time.monotonic() - t0, 2),
        "kind": "targeted fact-check (not match research; findings unchanged)",
    }


class LookupSession:
    """Per-session limits and cache for fact-checks."""

    def __init__(self, client, ledger: budget.Ledger):
        self.client, self.ledger = client, ledger
        self.cache: dict[str, dict] = {}
        self.paid = 0
        self.reserved_usd = 0.0
        self.failed = 0

    def status(self) -> dict:
        return {
            "paid_lookups": self.paid,
            "limit": MAX_LOOKUPS_PER_SESSION,
            "cached_answers": len(self.cache),
            "spend_cap_usd": LOOKUP_SESSION_USD,
            "spend_counted_usd": round(self.reserved_usd, 4),
            "failed": self.failed,
        }

    def will_call(self, question: str) -> bool:
        """True only if ask() would make a NEW paid lookup now (not cached, not refused,
        within limits). Used to decide whether a spoken acknowledgement is warranted."""
        try:
            q = check_question(question)
        except LookupRefused:
            return False
        if normalise(q) in self.cache or self.client is None:
            return False
        if self.paid >= MAX_LOOKUPS_PER_SESSION:
            return False
        return self.reserved_usd + budget.cost(reservation()) <= LOOKUP_SESSION_USD + 1e-9

    async def ask(self, question: str) -> dict:
        q = check_question(question)
        key = normalise(q)
        if key in self.cache:
            return self.cache[key] | {"reused": True, "cost_usd_estimate": 0.0}
        if self.client is None:
            raise LookupRefused("fact-checks are not available in this mode (no OpenAI client)")
        if self.paid >= MAX_LOOKUPS_PER_SESSION:
            raise LookupRefused(
                f"fact-check limit for this session reached ({MAX_LOOKUPS_PER_SESSION}); "
                "answer from what you already know and say it is unverified"
            )
        if self.reserved_usd + budget.cost(reservation()) > LOOKUP_SESSION_USD + 1e-9:
            raise LookupRefused(
                f"fact-check spending cap for this session reached (${LOOKUP_SESSION_USD:.2f})"
            )
        self.paid += 1
        try:
            r = await run(self.client, q, self.ledger)
        except research.ResearchFailed as f:
            self.failed += 1
            self.reserved_usd += f.charged_usd
            raise
        self.reserved_usd += r["cost_usd_estimate"]
        self.cache[key] = r
        return r | {"reused": False}
