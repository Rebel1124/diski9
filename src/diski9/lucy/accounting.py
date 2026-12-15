"""S6-R: conversation accounting for a live evaluation session (read-only, no content).

Counts what can be observed about the owner's messages and their charges, without
assuming that every lookup in the ledger is an owner message and without trusting the
saved conversation to be complete (the S6 defect: three charged exchanges were never
saved, and the earlier check counted saved turns only).

Ledger lookups are classified by what reserved them: ``fact_check`` by its activity; a
conversation turn by the fixed turn reservation (``engine.TURN_RESERVATION``); a formal
reassessment by the fixed assessment reservation (``pricing.ASSESSMENT_RESERVATION``);
anything else as ``other``. A charged conversation exchange is matched to its saved
owner turn by the lookup id the owner turn carries (from S6-R); turns saved before S6-R
carry none, and are matched by time instead (an unmarked owner turn saved within a few
seconds after the lookup settled, followed by its reply), and reported as such.

From the worker log (when given) it also counts the sends refused before any turn (an
expired connection or another participant) and repeats that were not run again; sends
that never reached the worker are not observable here.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from decimal import Decimal

from diski9.research_providers import pricing

from .engine import LOOKUP_MARK, PREVIOUS_TURN_RESERVATIONS, TURN_RESERVATION

TIME_MATCH = timedelta(seconds=15)  # settlement -> saved owner turn (unmarked, pre-S6-R)
REFUSED = "a message was refused before any turn"
REPEATED = "a repeated message was not run again"
_LOOKUP = re.compile(r'\\?"lookup\\?": \\?"([0-9a-f-]{36})')


def _units(r) -> dict:
    u = r["units"]
    return json.loads(u) if isinstance(u, str) else dict(u or {})


def _usd(x) -> Decimal:
    return Decimal(str(x or 0))


def classify(units: dict) -> str:
    """The purpose of a lookup reservation (see the module notes)."""
    if units.get("activity") == "fact_check":
        return "fact_check"
    reserved = {k: int(v) for k, v in (units.get("reserved") or {}).items()}
    turns = (TURN_RESERVATION, *PREVIOUS_TURN_RESERVATIONS)  # CP9.8: history kept
    if any(reserved == {k: int(v) for k, v in t.items()} for t in turns):
        return "conversation"
    if reserved == {k: int(v) for k, v in pricing.ASSESSMENT_RESERVATION.items()}:
        return "reassessment"
    return "other"


def lookups(ledger_rows) -> dict[str, dict]:
    """lookup id -> {purpose, reserved_at, settled_at, usd, settled} from ledger rows
    (``operation``, ``units``, ``cap_relevant_usd``, ``at``)."""
    out: dict[str, dict] = {}
    for r in ledger_rows:
        if r["operation"] != "lookup":
            continue
        u = _units(r)
        lid = u.get("lookup_id")
        if not lid:
            continue
        x = out.setdefault(lid, {"purpose": None, "reserved_at": None, "settled_at": None,
                                 "usd": Decimal(0), "settled": False})  # fmt: skip
        if u.get("kind") == "reservation":
            x["purpose"], x["reserved_at"] = classify(u), r.get("at")
        elif u.get("kind") == "settlement":
            x["settled"], x["settled_at"] = True, r.get("at")
        x["usd"] += _usd(r.get("cap_relevant_usd"))
    return out


def _mark(turn) -> str | None:
    for c in turn.get("checked") or ():
        if isinstance(c, str) and c.startswith(LOOKUP_MARK):
            return c[len(LOOKUP_MARK) :]
    return None


def _replied(turns, owner) -> bool:
    """Whether the owner turn is followed by its reply (a Lucy turn or a notice)."""
    nxt = [t for t in turns if t.get("fixture_id") == owner.get("fixture_id")
           and t.get("seq") == (owner.get("seq") or 0) + 1]  # fmt: skip
    return any(t["role"] in ("lucy", "notice") for t in nxt)


def _parse_log(text: str) -> dict:
    refused = repeated = 0
    completed, failed, not_saved, saved = set(), set(), set(), set()
    for line in (text or "").splitlines():
        if REFUSED in line:
            refused += 1
        elif REPEATED in line:
            repeated += 1
        m = _LOOKUP.search(line)
        if not m:
            continue
        if "lucy turn completed" in line:
            completed.add(m.group(1))
        elif "lucy turn failed" in line:
            failed.add(m.group(1))
        elif "lucy exchange NOT saved" in line:
            not_saved.add(m.group(1))
        elif "lucy exchange saved" in line:
            saved.add(m.group(1))
    return {"refused": refused, "repeated": repeated, "completed": completed,
            "failed": failed, "not_saved": not_saved, "saved": saved}  # fmt: skip


def conversation_accounting(ledger_rows, turns, log_text: str | None = None) -> dict:
    """The S6-R accounting (see the module notes). ``turns``: saved conversation turns of
    the session (``role``, ``checked``, ``created_at``, ``fixture_id``, ``seq``)."""
    lk = lookups(ledger_rows)
    by: dict[str, dict] = {}
    for x in lk.values():
        b = by.setdefault(x["purpose"] or "unreserved", {"lookups": 0, "usd": Decimal(0)})
        b["lookups"] += 1
        b["usd"] += x["usd"]
    turns = sorted(turns, key=lambda t: (t.get("fixture_id") or 0, t.get("seq") or 0))
    owners = [t for t in turns if t["role"] == "owner"]
    marked = {_mark(t): t for t in owners if _mark(t)}
    unmarked = [t for t in owners if not _mark(t)]
    used: set[int] = set()
    conv = sorted(
        ((lid, x) for lid, x in lk.items() if x["purpose"] == "conversation"),
        key=lambda kv: kv[1]["settled_at"] or kv[1]["reserved_at"] or datetime.min,
    )
    rows = []
    for lid, x in conv:
        state, basis = "missing", None
        t = marked.get(lid)
        if t is not None:
            basis = "lookup id"
        elif x["settled_at"] is not None:
            for c in unmarked:
                if id(c) in used:
                    continue
                dt = c["created_at"] - x["settled_at"]
                if timedelta(seconds=-1) <= dt <= TIME_MATCH:
                    t, basis = c, "time (saved before S6-R)"
                    used.add(id(c))
                    break
        if t is not None:
            state = "saved" if _replied(turns, t) else "partial"
        rows.append({"lookup": lid, "settled": x["settled"], "usd": str(x["usd"]),
                     "state": state, "matched_by": basis,
                     "at": str(x["settled_at"] or x["reserved_at"])})  # fmt: skip
    missing = [r for r in rows if r["state"] != "saved"]
    log = _parse_log(log_text) if log_text is not None else None
    charged = [r for r in rows if r["settled"] and _usd(r["usd"]) > 0]
    out = {
        "accepted_for_processing": len(rows),
        "charged_exchanges": len(charged),
        "charged_usd": str(sum((_usd(r["usd"]) for r in charged), Decimal(0))),
        "saved_exchanges": sum(1 for r in rows if r["state"] == "saved"),
        "missing_or_partial": missing,
        "missing_usd": str(sum((_usd(r["usd"]) for r in missing), Decimal(0))),
        "unsettled": [r["lookup"] for r in rows if not r["settled"]],
        "saved_owner_turns": len(owners),
        "by_purpose": {
            k: {"lookups": v["lookups"], "usd": str(v["usd"])} for k, v in sorted(by.items())
        },  # fmt: skip
        "exchanges": rows,
    }
    if log is not None:
        out["rejected_or_expired_sends"] = log["refused"]
        out["repeats_not_run"] = log["repeated"]
        out["owner_messages_attempted"] = len(rows) + log["refused"] + log["repeated"]
        out["worker_reported_not_saved"] = sorted(log["not_saved"])
    else:
        out["rejected_or_expired_sends"] = None  # not observable without the worker log
        out["owner_messages_attempted"] = None
    return out


__all__ = ["classify", "conversation_accounting", "lookups"]
