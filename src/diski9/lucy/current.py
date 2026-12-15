"""Lucy's current assessment (CP9.7 current-assessment enhancement, Option B; owner-approved
15 Dec 2026). Pure, read-only derivation from records that already exist; nothing new is
stored.

* **Original research** stays sealed and immutable; an approved formal revision of it is
  an *anchor* (the starting point a discussion is opened on).
* **Lucy's assessment** is the anchor plus the **unconditional** values of the snapshot
  the owner most recently accepted on the active discussion (the existing agreement
  round, presented as "accept Lucy's reassessment"; a withdrawn agreement no longer
  counts). Without an accepted snapshot it is the anchor itself.
* A conditional adjustment never becomes part of it: snapshot ``unconditional`` values are
  calculated without any conditional adjustment (F3), and only they are read here.
* An agreement can only name the thread's then-current snapshot (replay enforces it), so
  accepting covers **every** difference between the accepted values and that snapshot.
  :func:`scope` is that difference, slot by slot; the acceptance card discloses all of it
  and binds its digest (D-1), and no card is offered when it is empty.

Acceptance never moves the anchor: the collaborative bands, category limits and per-event
totals stay measured against the anchor across every accepted reassessment (no drift).
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal

from diski9.match_research.framework import RESEARCH_KEYS as AREA_ORDER


def unconditional_values(snapshot: dict | None) -> dict | None:
    """``{category: {side: "x.xx"}}``: the values without any conditional adjustment, or
    None (State C, no numbers)."""
    snap = snapshot or {}
    unc = snap.get("unconditional")
    vals = (unc or {}).get("values") if unc else snap.get("values")
    if not vals:
        return None
    return {k: {s: f"{Decimal(str(v.get(s, '0'))):.2f}" for s in ("home", "away")}
            for k, v in vals.items()}  # fmt: skip


def unconditional_finals(snapshot: dict | None) -> dict | None:
    snap = snapshot or {}
    unc = snap.get("unconditional")
    return (unc or {}).get("finals") if unc else snap.get("finals")


def accepted(thread) -> dict | None:
    """The latest acceptance still in force on ``thread`` (a ``scenario.Thread``):
    ``{"seq", "snapshot_hash", "snapshot"}``, or None. An agreement round is an acceptance
    of its snapshot's unconditional values; a later ``agreement_withdrawn`` round that names
    it removes it (the previous acceptance, if any, applies again)."""
    rounds = list(getattr(thread, "rounds", ()) or ())
    withdrawn = {(r.content or {}).get("agreement_seq") for r in rounds
                 if r.kind == "agreement_withdrawn"}  # fmt: skip
    snaps = {r.snapshot.get("snapshot_hash"): r.snapshot for r in rounds if r.snapshot}
    initial = getattr(thread, "initial_snapshot", None) or {}
    if initial.get("snapshot_hash"):
        snaps.setdefault(initial["snapshot_hash"], initial)
    for r in reversed(rounds):
        if r.kind != "agreement" or r.seq in withdrawn:
            continue
        h = (r.content or {}).get("snapshot_hash")
        if h in snaps:
            return {"seq": r.seq, "snapshot_hash": h, "snapshot": snaps[h]}
    return None


def scope(before: dict | None, after: dict | None) -> list[dict]:
    """Every slot whose unconditional value differs: ``[{category, side, before, after}]``
    in a fixed order (area order, home before away). Empty when nothing would change."""
    if before is None or after is None:
        return []
    keys = sorted(set(before) | set(after),
                  key=lambda k: (AREA_ORDER.index(k) if k in AREA_ORDER else 99, k))  # fmt: skip
    out = []
    for k in keys:
        for s in ("home", "away"):
            b = Decimal(str((before.get(k) or {}).get(s, "0")))
            a = Decimal(str((after.get(k) or {}).get(s, "0")))
            if a != b:
                out.append({"category": k, "side": s, "before": f"{b:.2f}", "after": f"{a:.2f}"})
    return out


def scope_digest(items: list[dict]) -> str:
    """A stable digest of an acceptance scope (bound into the card)."""
    body = json.dumps([[i["category"], i["side"], i["before"], i["after"]] for i in items],
                      separators=(",", ":"))  # fmt: skip
    return hashlib.sha256(body.encode()).hexdigest()[:32]


def values_of_factors(view: dict) -> dict | None:
    """The anchor's values ``{category: {side: "x.xx"}}`` from the research view's factors
    (used when there is no discussion yet)."""
    if not view or view.get("state") not in ("A", "B"):
        return None
    out: dict = {}
    for f in view.get("factors") or ():
        k, s = f.get("category"), f.get("side")
        if k and s in ("home", "away"):
            row = out.setdefault(k, {"home": Decimal(0), "away": Decimal(0)})
            row[s] += Decimal(str(f.get("value") or "0"))
    return {k: {s: f"{v:.2f}" for s, v in row.items()} for k, row in out.items()}


def nonzero(values: dict | None) -> dict:
    """Only the non-zero slots (for compact model input)."""
    return {k: {s: v for s, v in sides.items() if Decimal(str(v)) != 0}
            for k, sides in (values or {}).items()
            if any(Decimal(str(v)) != 0 for v in sides.values())}  # fmt: skip


__all__ = [
    "accepted",
    "nonzero",
    "scope",
    "scope_digest",
    "unconditional_finals",
    "unconditional_values",
    "values_of_factors",
]
