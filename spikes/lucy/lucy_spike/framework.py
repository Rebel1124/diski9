"""The qualitative research framework, mirrored from the Match Lab.

Single source of truth is ``src/diski9/app/lab.py``. The spike cannot import it
(it imports Dash and, transitively, the API-Football package), so the constants are
mirrored here and ``tests/test_framework_drift.py`` parses lab.py with ``ast`` and
fails on any difference.

Five categories per team = ten values. Section B ``context`` (+/-1.00) and the four
Section C categories (+/-2.00 each). Section D (``manual``) is never proposed (P9-D8).
"""

from __future__ import annotations

from decimal import Decimal

# ---- mirrored from lab.py (checked by tests/test_framework_drift.py) -------------
ADJUST_MAX = 10.0
SLIDER_STEP = 0.05
CATEGORY_MAX = 2.0
CONTEXT_MAX = 1.0
SIDES = ("home", "away")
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
FACTORS_NOTE = (
    "These factors are not included in the statistical model. Adjust only for information the "
    "model has not already captured, judge each team separately, and leave an adjustment at "
    "0.00 when the evidence is unclear."
)
FACTORS_CAUTION = (
    "Adjustments are your own estimates, not guaranteed improvements. Related factors can "
    "overlap with each other and with recent results: avoid counting the same information twice."
)
CONTEXT_ADJUST_NOTE = (
    "Recent form, league position and head-to-head results are partly reflected in the model's "
    "estimated goals already. Adjust only if the context suggests something this season's goal "
    "data misses, such as a recent run that reflects a genuine change rather than an easy or "
    "difficult set of fixtures. Head-to-head results from earlier seasons often involve "
    "different squads and managers. Judge each team separately, keep adjustments modest, and "
    "leave them at 0.00 if the context only confirms what the model shows."
)
# ----------------------------------------------------------------------------------

CONTEXT_KEY = "context"
CONTEXT_LABEL = "Match Context"
RESEARCH_KEYS = (CONTEXT_KEY, *[k for k, _, _ in CATEGORIES])  # the five categories
LIMITS = {CONTEXT_KEY: CONTEXT_MAX, **{k: CATEGORY_MAX for k, _, _ in CATEGORIES}}
LABELS = {CONTEXT_KEY: CONTEXT_LABEL, **{k: label for k, label, _ in CATEGORIES}}
EVIDENCE_CLASSES = ("confirmed", "credible_report", "speculative_or_conflicting", "unavailable")


class ProposalError(ValueError):
    pass


def on_step(x: float) -> bool:
    q = Decimal(str(round(x, 6))) / Decimal(str(SLIDER_STEP))
    return q == q.to_integral_value()


def validate_adjustments(adj: dict, base: dict) -> dict:
    """Validate ten proposed values and return the deterministic breakdown.

    ``adj`` = {category: {"home": float, "away": float}} for the five research keys
    exactly (no ``manual``). ``base`` = {"home": float, "away": float} starting goals.
    Mirrors lab.breakdown: final = round(base + context + sum(cats), 2), clipped 0-10;
    a proposal whose raw total leaves 0-10 is refused rather than silently clipped.
    """
    if "manual" in adj:
        raise ProposalError("Section D (manual) is user-only and is never proposed")
    keys = set(adj)
    if keys != set(RESEARCH_KEYS):
        raise ProposalError(f"expected exactly {sorted(RESEARCH_KEYS)}, got {sorted(keys)}")
    out = {}
    for s in SIDES:
        total = 0.0
        for k in RESEARCH_KEYS:
            v = adj[k].get(s)
            if not isinstance(v, (int, float)):
                raise ProposalError(f"{k}.{s} missing or not a number")
            if abs(v) > LIMITS[k] + 1e-9:
                raise ProposalError(f"{k}.{s}={v} exceeds +/-{LIMITS[k]}")
            if not on_step(v):
                raise ProposalError(f"{k}.{s}={v} is not a multiple of {SLIDER_STEP}")
            total += v
        b = round(float(base[s]), 2)
        raw = round(b + total, 2)
        if raw < 0 or raw > ADJUST_MAX:
            raise ProposalError(f"{s} final goals {raw} outside 0-{ADJUST_MAX}")
        out[s] = {"base": b, "adjustment": round(total, 2), "final": raw}
    out["unadjusted"] = all(out[s]["final"] == out[s]["base"] for s in SIDES)  # P9-D4-R1
    return out


def methodology_text() -> str:
    """Research instructions generated from the mirrored constants."""
    lines = [
        "Research framework (Diski 9 Match Lab). Propose adjustments to each team's "
        "estimated goals in exactly five categories, for home and away separately "
        "(ten values). Values are multiples of 0.05. Limits are boundaries, not "
        "recommended sizes; 0.00 is valid and common.",
        f"1. {CONTEXT_LABEL} (limit +/-{CONTEXT_MAX:.2f}): {CONTEXT_ADJUST_NOTE}",
    ]
    for i, (k, label, factors) in enumerate(CATEGORIES, start=2):
        lines.append(
            f"{i}. {label} (limit +/-{CATEGORY_MAX:.2f}; factors: {', '.join(factors)}): "
            f"{CATEGORY_GUIDANCE[k]}"
        )
    lines += [
        FACTORS_NOTE,
        FACTORS_CAUTION,
        "Never propose the user's additional manual adjustment (Section D).",
        "Use only pre-kickoff information; flag any post-match information you encounter.",
        "Classify each finding: confirmed, credible_report, speculative_or_conflicting or "
        "unavailable. Separate fact confidence from impact confidence.",
    ]
    return "\n".join(lines)
