"""Lucy's conversational fact-check (CP9.6 Stage 3, owner refinement R6).

A thin wrapper over the existing bounded fact-check service
(``research_service.fact_check``): one narrow question, odds and price questions
refused before any reservation, a pre-charged reservation under the owner lock and the
monthly and session ceilings, settlement once, answers grounded only in sources the
provider consulted, market content withheld. Nothing is persisted but ledger counts.

What this wrapper adds:
* at most one fact-check per conversational turn (a second call is refused, never
  queued or retried), and no automatic retry after a failure;
* the turn's own open reservation is tolerated (``nested_in_turn``); every ceiling,
  daily limit and the runaway guard still apply, and an insufficient allowance is a
  plain refusal before any provider call;
* a short in-memory cache per owner (30 minutes, the service's maximum), so the same
  question in the same session is not paid for twice;
* the answer is labelled as an outside, sourced report: never sealed research evidence,
  never an adjustment, never a fact the research records.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "required": ["question"],
    "properties": {"question": {"type": "string", "maxLength": 300}},
}
DESCRIPTION = (
    "Check one narrow, current football fact on the web (for example 'Has Rodri been ruled "
    "out of Saturday's match?') when the answer genuinely matters to what the owner asked "
    "and it is not in your research or Diski 9's data. A bounded paid check (up to about "
    "US$0.16), at most one per reply; never for odds, prices or betting value, never "
    "routinely. Report it as an outside report with sources and dates: not part of your "
    "sealed research, and it never changes an adjustment by itself. If it could not be "
    "verified, say so plainly. A different reading of facts already established needs no "
    "fact-check."
)
WHY = {
    "one_per_turn": "Only one fact-check per reply; answer with what you have.",
    "market_question": "Fact-checks don't cover odds, prices, payouts or value.",
    "too_long": "Ask one narrow question.",
    "empty": "Ask one narrow question.",
    "budget": "There isn't enough AI allowance left for a fact-check.",
    "daily_limit": "Today's fact-check limit has been reached.",
    "fact_check_running": "Another check is still running.",
    "runaway_guard": "Too many paid checks in a short time; try again later.",
    "provider_busy": "The fact-check service was busy.",
    "unavailable": "No fact-check service is available here.",
}
CACHE_TTL_S = 1800
_cache: dict = {}
_cache_lock = threading.Lock()


def _cached(key):
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
            return hit[1]
        _cache.pop(key, None)
    return None


def _store(key, view):
    with _cache_lock:
        _cache[key] = (time.monotonic(), view)


def model_view(r) -> dict:
    """The fact-check result as Lucy sees it: an outside report with attribution."""
    if r.status == "refused":
        return {"status": "refused", "reason": r.reason,
                "message": WHY.get(r.reason, "The fact-check couldn't be made.")}  # fmt: skip
    out = {
        "status": r.status,  # verified, conflicting or unavailable
        "kind": "outside report from a web fact-check (not your sealed research evidence)",
        "answer": r.answer if r.status in ("verified", "conflicting") else "",
        "as_of": r.as_of,
        "sources": [
            {"title": s.get("title"), "url": s.get("url"), "date": s.get("date")}
            for s in (r.sources or ())[:5]
        ],  # fmt: skip
        "how_to_use": "Attribute it to its sources and dates. It is a sourced observation: "
        "it never becomes research evidence or an adjustment by itself.",
    }
    if r.status == "conflicting":
        out["conflicts"] = r.conflicts
    if r.status == "unavailable":
        out["message"] = "It couldn't be verified from sources the check consulted; say so."
    return out


@dataclass
class FactCheckTool:
    """One turn's ``fact_check`` tool for one owner."""

    runtime: object
    owner: object
    calls: int = 0
    channel: str = "text"  # CP9.8 C3: "voice" inside a spoken turn (the Talk threshold)

    def __call__(self, args: dict) -> dict:
        from diski9.research_service import fact_check as fc

        self.calls += 1
        if self.calls > 1:
            return {"status": "refused", "reason": "one_per_turn", "message": WHY["one_per_turn"]}
        question = str(args.get("question") or "")
        try:
            key = (getattr(self.owner, "user_id", None), fc.cache_key(question))
        except Exception:  # noqa: BLE001 - no cache for an odd question
            key = None
        if key is not None and (hit := _cached(key)) is not None:
            return {**hit, "cached": True}
        r = fc.fact_check(self.runtime, owner=self.owner, question=question,
                          nested_in_turn=True, channel=self.channel)  # fmt: skip
        view = model_view(r)
        if key is not None and r.status in ("verified", "conflicting", "unavailable") \
                and r.reason is None:  # fmt: skip
            _store(key, view)
        return view


def make(runtime, owner, channel: str = "text") -> FactCheckTool | None:
    """The tool for this turn, or ``None`` where no fact-check provider is configured."""
    if runtime is None or getattr(runtime, "fact_provider", None) is None:
        return None
    return FactCheckTool(runtime, owner, channel=channel)


__all__ = ["DESCRIPTION", "PARAMETERS", "FactCheckTool", "make", "model_view"]
