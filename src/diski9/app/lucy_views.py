"""The research view shown in the workspace (CP9.6 Stage 3, plan §2.2, §2.2a, §4A B).

One selected view per match drives the Match Reference's research column and the
findings panel together:

* **Lucy's research**: the original sealed research or the latest approved revision;
* **Discussed view**: the discussion's unconditional view (proposed, not approved);
* **If …**: each conditional scenario, chosen explicitly and never selected automatically;
* **Your scenario**: the owner's own number (R4), calculated by the Goal Model, labelled as
  not endorsed by Lucy, chosen explicitly and never selected automatically.

All numbers come from the research view and the discussion's sealed analytics
(``JudgementDesk.view``: the deterministic Goal Model through the collaboration pipeline).
Nothing is calculated from model text, nothing here costs anything, and selecting a view
approves nothing and applies nothing to Your View.
"""

from __future__ import annotations


def _floats(d: dict | None) -> dict | None:
    if not d:
        return None
    try:
        return {k: float(v) for k, v in d.items()}
    except (TypeError, ValueError):
        return None


def options(v: dict | None) -> list[tuple[str, str]]:
    """``[(value, label)]``: the research, then the discussed view and each scenario."""
    if not v or not v.get("available") or not v.get("finals"):
        return []
    d = v.get("discussion") or {}
    out = [("research", "Lucy's research")]
    if d.get("active") and d.get("finals"):
        out.append(("discussed", "Discussed view"))
    for i, cs in enumerate(d.get("conditional") or ()):
        if cs.get("finals"):
            words = "; ".join(t for t in (cs.get("texts") or ()) if t) or "its conditions hold"
            out.append((f"c{i}", f"If {words}"))
    if v.get("owner_scenario"):
        out.append(("own", "Your scenario"))
    return out


def select(v: dict | None, choice: str | None) -> dict | None:
    """The research view with the selected numbers in place (a copy), labelled, or the
    research itself when there is nothing else to show. ``None`` without research."""
    if not v or not v.get("available"):
        return v
    opts = options(v)
    keys = [k for k, _ in opts]
    choice = choice if choice in keys else "research"
    d = v.get("discussion") or {}
    research_label = ("approved revision" if v.get("source") == "revision"
                      else "original research")  # fmt: skip
    meta = {"view_value": choice, "view_options": opts}
    if choice == "research":
        badge = "Approved revision" if v.get("source") == "revision" else "Original research"
        note = ("Showing Lucy's original research (a discussed view exists)."
                if "discussed" in keys else None)  # fmt: skip
        return {**v, **meta, "view_badge": badge, "view_note": note,
                "view_label": f"Lucy's research ({research_label})"}  # fmt: skip
    if choice == "discussed":
        finals, probs = d.get("finals"), d.get("probabilities")
        badge, label = "Proposed (not approved)", "Discussed view (proposed, not approved)"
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
                   "final": str(finals[s])} for s in ("home", "away")}  # fmt: skip
    except (KeyError, TypeError, AttributeError):
        return {**v, **meta, "view_value": "research"}
    base = (v.get("probabilities") or {}).get("baseline")
    return {**v, **meta, "finals": fin,
            "probabilities": {"baseline": base, "research": _floats(probs)},
            "view_badge": badge, "view_label": label, "view_note": None}  # fmt: skip


__all__ = ["options", "select"]
