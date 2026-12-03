"""Shared research framework: the Match Lab categories, limits and increment.

The single source of truth for the five research categories (Section B Match Context
and the four Section C categories), their factor lists and guidance, the adjustment
limits, the 0.05 increment and the 0-10 estimated-goal range. ``diski9.app.lab``
imports these names from here, so Match Lab and research always share one definition
(CP9.2 decision D2). The block between the markers was moved verbatim from lab.py.

Estimated goals here are the Diski 9 model's expected goals per team in a match
(Poisson means), not observed shot-based expected-goals (xG) statistics.

Dependency-free: standard library only (enforced by tests/test_match_research_framework.py).
"""

from __future__ import annotations

from decimal import Decimal

# ---- moved verbatim from src/diski9/app/lab.py (CP9.2-A) ---------------------------
ADJUST_MAX = 10.0  # largest estimated-goal value a user can type
SLIDER_STEP = 0.05

CATEGORIES = [
    (
        "squad",
        "Squad & Availability",
        ["Injuries", "Suspensions", "Expected starting line-ups", "Transfers and squad changes"],
    ),
    (
        "fitness",
        "Fitness & Scheduling",
        ["Fixture congestion", "Rest days", "Travel demands", "Squad rotation"],
    ),
    (
        "tactics",
        "Tactics & Management",
        [
            "Managerial changes",
            "Tactical changes",
            "Changes in playing style",
            "Relevant tactical matchups",
        ],
    ),
    (
        "conditions",
        "Match Conditions & Motivation",
        [
            "Weather and playing conditions",
            "Unusual venues or home advantage",
            "Title or relegation circumstances",
            "Competition motivation and other match-specific circumstances",
        ],
    ),
]
CATEGORY_KEYS = tuple(k for k, _, _ in CATEGORIES)
# Static guidance per factor: what to look at, how it could move each team's estimated
# goals, and when to leave the adjustment at zero. Written so that it can also frame
# future assisted research (Phase 7) without asking anyone to type notes.
CATEGORY_GUIDANCE = {
    "squad": (
        "Consider which key players are unavailable or likely to be rested, how important "
        "they are to the team's attack or defence, and the quality of their replacements. A "
        "missing first-choice striker may lower that team's estimated goals; an absent central "
        "defender or goalkeeper may raise the opponent's. Recent transfers matter mainly when "
        "this season's results do not yet reflect them."
    ),
    "fitness": (
        "Consider how many matches each team has played recently, their rest days and travel, "
        "and whether heavy rotation is likely. A tired or much-changed side may create fewer "
        "chances and concede more. Small differences in rest rarely justify more than a small "
        "adjustment."
    ),
    "tactics": (
        "Consider managerial or tactical changes that this season's results may not yet "
        "reflect, and how the two styles are likely to interact. A more attacking approach can "
        "raise both a team's estimated goals and its opponent's; a defensive set-up may lower "
        "both. A few matches under a new manager are a small sample."
    ),
    "conditions": (
        "Consider weather and pitch conditions, an unusual venue, and what each team is playing "
        "for. Heavy rain or strong wind often lowers scoring for both sides, and a team with "
        "little to play for may be less sharp. Motivation is hard to measure, so keep any "
        "adjustment modest unless the evidence is clear."
    ),
}
CATEGORY_MAX = 2.0  # largest +/- adjustment one category can carry
FACTORS_NOTE = (
    "These factors are not included in the statistical model. Adjust only for information the "
    "model has not already captured, judge each team separately, and leave an adjustment at "
    "0.00 when the evidence is unclear."
)
FACTORS_CAUTION = (
    "Adjustments are your own estimates, not guaranteed improvements. Related factors can "
    "overlap with each other and with recent results: avoid counting the same information twice."
)
SIDES = ("home", "away")
CONTEXT_MAX = 1.0  # Section B guardrail: +/- 1 goal (not a validated effect size)
CONTEXT_ADJUST_NOTE = (
    "Recent form, league position and head-to-head results are partly reflected in the model's "
    "estimated goals already. Adjust only if the context suggests something this season's goal "
    "data misses, such as a recent run that reflects a genuine change rather than an easy or "
    "difficult set of fixtures. Head-to-head results from earlier seasons often involve "
    "different squads and managers. Judge each team separately, keep adjustments modest, and "
    "leave them at 0.00 if the context only confirms what the model shows."
)
# ------------------------------------------------------------------------------------

# Research view of the same framework: five categories, home and away = ten values.
# Section D (the user's additional manual adjustment) is never proposed (P9-D8).
CONTEXT_KEY = "context"
CONTEXT_LABEL = "Match Context"
SECTION_D_KEY = "manual"
RESEARCH_KEYS = (CONTEXT_KEY, *CATEGORY_KEYS)
LIMITS = {CONTEXT_KEY: CONTEXT_MAX, **dict.fromkeys(CATEGORY_KEYS, CATEGORY_MAX)}
LABELS = {CONTEXT_KEY: CONTEXT_LABEL, **{k: label for k, label, _ in CATEGORIES}}
# Existing evidence classes (unchanged from the accepted spike).
EVIDENCE_CLASSES = ("confirmed", "credible_report", "speculative_or_conflicting", "unavailable")

STEP = Decimal("0.05")
ZERO = Decimal("0.00")


def on_step(value: Decimal) -> bool:
    """True when ``value`` is an exact multiple of the 0.05 increment."""
    q = value / STEP
    return q == q.to_integral_value()


def limit(key: str) -> Decimal:
    return Decimal(str(LIMITS[key]))
