"""Per-effect discussion history on a collaborative judgement thread (CP9.7 Stage 2a, K-9).

Read-only and pure: everything is derived from the rounds a thread already holds
(``match_research.judgement_rounds`` in production, the in-memory mirror offline). No
table, counter, similarity measure or classification call is added.

**Effect identity** is the owner argument's target as recorded in the thread: the
category (area), the side and, where the argument replaces one of the research effects,
that effect's ``event_key``. The thread itself fixes the run and the research anchor
(the original sealed research or one approved revision), so the full identity is
``(thread, area, side, event_key)``. Limitations, documented rather than engineered
around (owner instruction §17):

* an argument that adds a separate new point carries no event key, so two different new
  points on the same area and side share one history;
* a replacement of a research effect that has no event key shares the history of new
  points on that area and side;
* an approved revision starts a new thread on the new anchor, so the discussion of the
  revised research starts a new history (the earlier thread stays readable and frozen).

**A substantive round** is one recorded owner argument on the effect followed by Lucy's
assessment of it. Ordinary conversation never creates rounds, and an argument still
waiting for its assessment is reported as pending, not counted.

**Resolution** is recorded only from what the thread holds: the owner's agreement round
after the latest assessment on the effect, or Lucy's ``full_agreement`` with the latest
argument on it. A ``partial_agreement`` or disagreement leaves it open. This is a
structural record, not a judgement of whether the discussion is genuinely finished.

**Reconsideration labels.** From Stage 2a an argument that returns to an effect starts its
claim summary with ``Reconsideration (<kind>): <the stated reason>``
(``lucy.challenges.argument_from``). The label is read back here; it states what the
owner's side said was new, and is never proof of novelty.
"""

from __future__ import annotations

import re
from decimal import Decimal

RECONSIDERATION_KINDS = (
    "new_evidence",
    "new_consideration",
    "clarification",
    "reinterpretation",
    "magnitude_argument",
    "settlement",
)
_LABEL = re.compile(r"^Reconsideration \((?P<kind>[a-z_]+)\): ")
SOFT_RESOLUTION_ROUND = 3  # the round from which Lucy aims to resolve (never a limit)


def label(kind: str, reason: str) -> str:
    """The claim-summary prefix that records a returning argument's stated reason."""
    if kind not in RECONSIDERATION_KINDS:
        raise ValueError(f"unknown reconsideration kind {kind!r}")
    return f"Reconsideration ({kind}): {reason.strip()}"


def reconsideration_of(argument: dict) -> str | None:
    m = _LABEL.match(str((argument or {}).get("claim_summary") or ""))
    return m.group("kind") if m and m.group("kind") in RECONSIDERATION_KINDS else None


def key_of(target: dict | None) -> tuple | None:
    """The effect key of an argument target; None for a general argument."""
    t = target or {}
    if t.get("general") or not t.get("category") or not t.get("side"):
        return None
    return (t["category"], t["side"], t.get("event_key") or None)


def _values(snap: dict | None) -> dict:
    snap = snap or {}
    return (snap.get("unconditional") or {}).get("values") or snap.get("values") or {}


def _slot(snap: dict | None, category: str, side: str) -> str | None:
    try:
        return f"{Decimal(str(_values(snap)[category][side])).quantize(Decimal('0.01'))}"
    except (KeyError, TypeError, ArithmeticError):
        return None


def histories(thread) -> dict[tuple, dict]:
    """Every effect discussed on ``thread`` (a ``scenario.Thread``), keyed by effect."""
    rounds = list(getattr(thread, "rounds", ()) or ())
    initial = getattr(thread, "initial_snapshot", None)
    out: dict[tuple, dict] = {}
    current = initial
    open_args: dict[str, tuple] = {}  # argument id -> key, while unanswered
    for r in rounds:
        c = r.content or {}
        if r.kind == "argument":
            key = key_of(c.get("target"))
            if key is None:
                continue
            h = out.setdefault(key, _new(key, initial))
            h["_args"][c.get("id")] = {
                "argument_id": c.get("id"),
                "owner_suggested": c.get("suggested_value"),
                "reconsideration": reconsideration_of(c),
                "point": str(c.get("claim_summary") or "")[:240],
            }
            h["pending"] = c.get("id")
            open_args[c.get("id")] = key
        elif r.kind == "assessment":
            key = open_args.pop(c.get("argument_id"), None)
            if r.snapshot is not None:
                current = r.snapshot
            if key is None:
                continue
            h = out[key]
            arg = h["_args"].get(c.get("argument_id")) or {}
            before = h["current_value"]
            after = _slot(current, key[0], key[1])
            h["rounds"].append({
                "round": len(h["rounds"]) + 1,
                **arg,
                "lucy_outcome": c.get("outcome"),
                "value_before": before,
                "value_after": after,
                "moved": before != after,
            })  # fmt: skip
            h["current_value"] = after
            h["pending"] = None
            h["agreed_after"] = False
        elif r.kind == "agreement":
            for h in out.values():
                if h["rounds"] and h["pending"] is None:
                    h["agreed_after"] = True
    return {k: _finish(h) for k, h in out.items()}


def _new(key: tuple, initial) -> dict:
    v = _slot(initial, key[0], key[1])
    return {
        "effect": {"category": key[0], "side": key[1], "event_key": key[2]},
        "research_value": v,
        "current_value": v,
        "rounds": [],
        "pending": None,
        "agreed_after": False,
        "_args": {},
    }


def _finish(h: dict) -> dict:
    rounds = h["rounds"]
    last = rounds[-1] if rounds else None
    resolved_by = None
    if last is not None:
        if h["agreed_after"]:
            resolved_by = "owner_agreement"
        elif last["lucy_outcome"] == "full_agreement":
            resolved_by = "full_agreement"
    n = len(rounds)
    return {
        "effect": h["effect"],
        "research_value": h["research_value"],
        "current_value": h["current_value"],
        "substantive_rounds": n,
        "next_round": n + 1,
        "pending_argument": h["pending"],
        "rounds": rounds,
        "status": "resolved" if resolved_by else ("open" if n else "new"),
        "resolved_by": resolved_by,
        "last_reconsideration": last["reconsideration"] if last else None,
        "last_settlement_accepted": bool(
            last
            and last["reconsideration"] == "settlement"
            and last["lucy_outcome"] in ("full_agreement", "partial_agreement")
            and last["moved"]
        ),  # fmt: skip
        "seek_resolution": n + 1 >= SOFT_RESOLUTION_ROUND,
    }


def for_key(thread, key: tuple | None) -> dict | None:
    if key is None:
        return None
    return histories(thread).get(key)


def for_argument(thread, argument: dict) -> dict | None:
    """The history of the effect ``argument`` targets, as of the thread before that
    argument's assessment: the earlier substantive rounds and which round this is. None
    for a general argument."""
    key = key_of((argument or {}).get("target"))
    if key is None:
        return None
    h = histories(thread).get(key)
    if h is None:
        return None
    n = h["substantive_rounds"]
    return {
        **h,
        "this_round": n + 1,
        "this_reconsideration": reconsideration_of(argument),
        "note": "Earlier rounds on this same effect (owner argument and your assessment). "
        "Values are the area's total for that team. From about round "
        f"{SOFT_RESOLUTION_ROUND} aim for a natural resolution; this is not a limit.",
    }


def summary_for_model(h: dict, *, numbers: bool) -> dict:
    """A compact history for the conversation (values only where numbers are allowed)."""
    rounds = [
        {k: r.get(k) for k in ("round", "lucy_outcome", "reconsideration", "moved")}
        | ({"owner_suggested": r.get("owner_suggested"), "value_after": r.get("value_after")}
           if numbers else {})
        for r in h["rounds"]
    ]  # fmt: skip
    out = {
        "effect": h["effect"],
        "substantive_rounds": h["substantive_rounds"],
        "status": h["status"],
        "resolved_by": h["resolved_by"],
        "seek_resolution": h["seek_resolution"],
        "rounds": rounds,
    }
    if numbers:
        out["research_value"] = h["research_value"]
        out["current_value"] = h["current_value"]
    return out


__all__ = [
    "RECONSIDERATION_KINDS",
    "SOFT_RESOLUTION_ROUND",
    "for_argument",
    "for_key",
    "histories",
    "key_of",
    "label",
    "reconsideration_of",
    "summary_for_model",
]
