"""The research view shown in the workspace (CP9.6 Stage 3; CP9.7 Option B).

One selected view per match drives the Match Reference's research column and the
findings panel together:

* **Lucy's assessment** (default): her one current assessment - the original sealed
  research (or an approved revision) plus every reassessment the owner accepted;
* **Original research**: the sealed research itself, offered only when it differs;
* **Latest reassessment (not yet accepted)**: her newest reassessment when accepting it
  would change her assessment; chosen explicitly, never selected automatically;
* **If …**: each conditional scenario, chosen explicitly and never selected automatically
  (conditions never become part of her assessment);
* **Your scenario**: the owner's own number (R4), calculated by the Goal Model, labelled as
  not endorsed by Lucy, chosen explicitly and never selected automatically.

All numbers come from the research view (``assessment`` and ``unaccepted`` are computed by
the research's own deterministic calculation from stored values) and the discussion's
sealed analytics. Nothing is calculated from model text, nothing here costs anything, and
selecting a view accepts nothing and applies nothing to Your View.
"""

from __future__ import annotations


def _floats(d: dict | None) -> dict | None:
    if not d:
        return None
    try:
        return {k: float(v) for k, v in d.items()}
    except (TypeError, ValueError):
        return None


ASSESSMENT = "Lucy's assessment"
ORIGINAL = "Original research"
UNACCEPTED = "Latest reassessment (not yet accepted)"


def _accepted(v: dict) -> dict | None:
    a = v.get("assessment") or {}
    return a if a.get("kind") == "accepted" and a.get("finals") else None


def _anchor_words(v: dict) -> str:
    if v.get("source") == "revision":
        seq = (v.get("anchor") or {}).get("seq")
        return f"Approved revision {seq}" if seq else "Approved revision"
    return ORIGINAL


def options(v: dict | None) -> list[tuple[str, str]]:
    """``[(value, label)]``: Lucy's assessment, then (when they differ) the original
    research, her unaccepted reassessment, each scenario and the owner's own."""
    if not v or not v.get("available") or not v.get("finals"):
        return []
    d = v.get("discussion") or {}
    out = [("research", ASSESSMENT)]
    if _accepted(v):
        out.append(("original", _anchor_words(v)))
    if (v.get("unaccepted") or {}).get("finals"):
        out.append(("discussed", UNACCEPTED))
    for i, cs in enumerate(d.get("conditional") or ()):
        if cs.get("finals"):
            words = "; ".join(t for t in (cs.get("texts") or ()) if t) or "its conditions hold"
            out.append((f"c{i}", f"If {words}"))
    if v.get("owner_scenario"):
        out.append(("own", "Your scenario"))
    return out


def _final(x) -> str:
    return str(x["final"] if isinstance(x, dict) else x)


def select(v: dict | None, choice: str | None) -> dict | None:
    """The research view with the selected numbers in place (a copy), labelled, or Lucy's
    assessment when there is nothing else to show. ``None`` without research."""
    if not v or not v.get("available"):
        return v
    opts = options(v)
    keys = [k for k, _ in opts]
    choice = choice if choice in keys else "research"
    d = v.get("discussion") or {}
    acc = _accepted(v)
    anchor = _anchor_words(v)
    meta = {"view_value": choice, "view_options": opts}
    pending = "discussed" in keys
    if choice == "research":
        note = ("Lucy has a newer reassessment that is not accepted yet." if pending
                else None)  # fmt: skip
        if acc:
            return {**v, **meta, "finals": acc["finals"], "probabilities": acc["probabilities"],
                    "view_badge": "Current assessment", "view_note": note,
                    "view_label": f"{ASSESSMENT} ({anchor.lower()} with your accepted "
                                  "reassessments)"}  # fmt: skip
        return {**v, **meta, "view_badge": anchor, "view_note": note,
                "view_label": f"{ASSESSMENT} ({anchor.lower()})"}  # fmt: skip
    if choice == "original":
        return {**v, **meta, "view_badge": anchor,
                "view_note": "Showing Lucy's original research. Her current assessment "
                             "includes your accepted reassessments.",
                "view_label": f"{anchor} (before accepted reassessments)"}  # fmt: skip
    if choice == "discussed":
        un = v["unaccepted"]
        finals, probs = un.get("finals"), (un.get("probabilities") or {}).get("research")
        badge, label = "Not yet accepted", UNACCEPTED
    elif choice == "own":
        from diski9.lucy.owner_scenario import BADGE

        own = v["owner_scenario"]
        finals = {s: own["finals"][s]["final"] for s in ("home", "away")}
        probs = own.get("probabilities")
        badge, label = BADGE, f"{BADGE}: {own.get('change_words')}"
    else:
        cs = (d.get("conditional") or [])[int(choice[1:])]
        finals, probs = cs.get("finals"), cs.get("probabilities")
        words = "; ".join(t for t in (cs.get("texts") or ()) if t)
        badge, label = f"Conditional: if {words}", f"Conditional scenario: if {words}"
    try:
        fin = {s: {"baseline": (v["finals"].get(s) or {}).get("baseline"),
                   "final": _final(finals[s])} for s in ("home", "away")}  # fmt: skip
    except (KeyError, TypeError, AttributeError):
        return {**v, **meta, "view_value": "research"}
    base = (v.get("probabilities") or {}).get("baseline")
    return {**v, **meta, "finals": fin,
            "probabilities": {"baseline": base, "research": _floats(probs)},
            "view_badge": badge, "view_label": label, "view_note": None}  # fmt: skip


__all__ = ["ASSESSMENT", "ORIGINAL", "UNACCEPTED", "options", "select"]
