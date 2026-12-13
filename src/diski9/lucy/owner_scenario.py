"""The owner's own scenario (CP9.6 Stage 3, owner refinement R4).

The owner can explore a different number for one adjustment, for example "what if
City's Fitness & Scheduling were -0.10?", without Lucy endorsing it. The figures come
from the deterministic Goal Model preview (``match_research.calculation.preview``)
applied to Lucy's research anchor (the original research or the latest approved
revision), never from model text. The existing numerical safeguards apply: category
limits, 0.05 steps, the per-team total and final estimated goals within 0-10.

It is free (no provider call; only the conversation turn that asks for it uses the
allowance), never selected automatically, never persisted and never applied to Your
View, selections or portfolios. It does not overwrite Lucy's research, a discussed view
or a revision. The service keeps at most one per match, in memory, bound to the owner's
session, the research run and anchor, and the context generation (like the cards, D5).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

from diski9.match_research import calculation, policy
from diski9.match_research.framework import limit, on_step

from .research import ALL_KEYS, AREAS
from .xg_text import signed_xg

LABEL = "Your scenario (not endorsed by Lucy)"
BADGE = "Your scenario (not endorsed by Lucy)"
TEAM_TOTAL_MAX = policy.BANDS[-1][1]  # 2.00: research plus scenario, per team

PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "required": ["area", "side", "semantics", "value"],
    "properties": {
        "area": {"type": "string", "enum": list(ALL_KEYS)},
        "side": {"type": "string", "enum": ["home", "away"]},
        "semantics": {"type": "string", "enum": ["replace", "add"]},
        "value": {"type": "string", "maxLength": 6},
    },
}
DESCRIPTION = (
    "Calculate the owner's own hypothetical number for one adjustment, for example 'what "
    "if City's Fitness & Scheduling were -0.10?' or 'what if Chelsea got +0.10 for "
    "motivation?'. Use semantics 'replace' to replace your adjustment in that area for that "
    "team, or 'add' for a separate extra effect. The Diski 9 Goal Model works out the "
    "estimated goals and probabilities from your research. It is free and changes nothing: "
    "it is the owner's scenario, not your view, so present it as theirs and give your own "
    "opinion of it separately. Use it for hypotheticals; use draft_challenge only when the "
    "owner clearly asks you to reconsider your own adjustment."
)
WORDS = {
    "no_research": "There's no research with numbers for this match to build a scenario on.",
    "words_only": "This match has no model estimate, so there are no numbers to recalculate.",
    "bad_value": "The value must be a number of estimated goals, such as -0.10 or 0.05.",
    "off_step": "Adjustments move in steps of 0.05.",
    "no_effect_to_replace": "There's no adjustment of mine in that area for that team to "
    "replace; use 'add' for a separate effect.",
    "ambiguous_effect": "I have more than one adjustment there; ask which one the owner means.",
    "category_limit": "That would take the area beyond its limit.",
    "team_total": "That would take the team's total adjustment beyond 2.00 estimated goals.",
    "out_of_range": "That would put estimated goals outside 0 to 10.",
}


@dataclass
class Outcome:
    record: dict | None
    problem: str | None = None

    def model_view(self) -> dict:
        if self.problem:
            return {
                "status": "refused",
                "reason": self.problem,
                "message": WORDS.get(self.problem, "That scenario can't be calculated."),
            }
        r = self.record
        pct = {k: round(100 * float(v), 1) for k, v in r["probabilities"].items()}
        return {
            "status": "ok",
            "label": LABEL,
            "based_on": "Lucy's research (" + r["anchor_label"] + ")",
            "change": r["change_words"],
            "estimated_goals": {s: r["finals"][s]["final"] for s in ("home", "away")},
            "lucy_research_estimated_goals": {s: r["finals"][s]["research"]
                                              for s in ("home", "away")},
            "probabilities_percent": pct,
            "note": "The owner's scenario: shown beside your research in the Match Reference, "
            "never selected automatically and never applied anywhere. Say what you think of it.",
        }  # fmt: skip


def _xg(v: Decimal) -> str:
    return signed_xg(v)  # rounded first: a zero reads "0.00 xG" (CP9.6 enhancement I)


def compute(args: dict, view: dict | None, *, home: str, away: str) -> Outcome:
    """The scenario for ``args`` on the research ``view`` (as the service supplies it),
    or the reason it can't be calculated. Pure: nothing is stored here."""
    if not view or not view.get("available") or not view.get("finals"):
        return Outcome(None, "no_research")
    if view.get("state") not in ("A", "B"):
        return Outcome(None, "words_only")
    area, side, sem = args.get("area"), args.get("side"), args.get("semantics")
    if area not in ALL_KEYS or side not in ("home", "away") or sem not in ("replace", "add"):
        return Outcome(None, "bad_value")
    try:
        val = Decimal(str(args.get("value")).replace("−", "-").strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return Outcome(None, "bad_value")
    if not on_step(val):
        return Outcome(None, "off_step")
    try:
        base = {s: Decimal(str(view["finals"][s]["baseline"])) for s in ("home", "away")}
        research_final = {s: str(view["finals"][s]["final"]) for s in ("home", "away")}
    except (KeyError, TypeError, InvalidOperation):
        return Outcome(None, "no_research")
    values = {k: {"home": Decimal(0), "away": Decimal(0)} for k in ALL_KEYS}
    effects = []
    for f in view.get("factors") or ():
        if f.get("category") in values and f.get("side") in ("home", "away"):
            v = Decimal(str(f.get("value") or "0"))
            values[f["category"]][f["side"]] += v
            effects.append((f["category"], f["side"], v))
    # the research's own figures must reproduce exactly (otherwise refuse, never guess)
    check = calculation.finals(base, values)
    if any(str(check[s].final) != research_final[s] for s in ("home", "away")):
        return Outcome(None, "no_research")
    mine = [v for (k, s, v) in effects if k == area and s == side]
    before = values[area][side]
    if sem == "replace" and not mine:
        sem = "add"  # nothing to replace: the owner's value is a separate extra effect
    if sem == "replace":
        if len(mine) > 1:
            return Outcome(None, "ambiguous_effect")
        values[area][side] = before - mine[0] + val
        change = (f"{_team(side, home, away)}'s {AREAS[area]} adjustment {_xg(mine[0])} "
                  f"replaced by {_xg(val)}")  # fmt: skip
    else:
        values[area][side] = before + val
        change = f"an extra {_xg(val)} for {_team(side, home, away)} ({AREAS[area]})"
    if abs(values[area][side]) > limit(area):
        return Outcome(None, "category_limit")
    if abs(sum(values[k][side] for k in ALL_KEYS)) > TEAM_TOTAL_MAX:
        return Outcome(None, "team_total")
    baseline = SimpleNamespace(
        state=view["state"],
        estimated_goals=base,
        probabilities=(view.get("probabilities") or {}).get("baseline"),
    )
    try:
        p = calculation.preview(baseline, values)
    except ValueError:
        return Outcome(None, "out_of_range")
    anchor = view.get("anchor") or {}
    return Outcome({
        "fixture_id": view.get("fixture_id"),
        "run_id": view.get("run_id"),
        "anchor_seq": anchor.get("seq"),
        "anchor_label": "approved revision" if view.get("source") == "revision"
        else "original research",
        "area": area, "side": side, "semantics": sem, "value": str(val),
        "before": str(before), "after": str(values[area][side]),
        "change_words": change,
        "finals": {s: {"baseline": str(base[s]), "research": research_final[s],
                       "final": str(p.sides[s].final)} for s in ("home", "away")},
        "probabilities": {k: float(v) for k, v in p.probabilities.items()},
    }, None)  # fmt: skip


def _team(side, home, away):
    return home if side == "home" else away


@dataclass
class ScenarioCollector:
    """The ``explore_scenario`` tool for one turn: keeps the last valid calculation for
    the server, which recomputes it before showing it (never trusted from the worker)."""

    view_for: object
    names: object  # fixture id -> (home, away)
    args: dict | None = None

    def __call__(self, fixture_id: int, args: dict) -> dict:
        home, away = self.names(fixture_id)
        out = compute(args, self.view_for(fixture_id), home=home, away=away)
        if out.record is not None:
            self.args = {k: args[k] for k in ("area", "side", "semantics", "value")}
        return out.model_view()


__all__ = ["BADGE", "DESCRIPTION", "LABEL", "PARAMETERS", "Outcome", "ScenarioCollector",
           "compute"]  # fmt: skip
