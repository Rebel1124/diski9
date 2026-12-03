"""Deterministic recalculation of a research proposal (CP9.2).

Arithmetic is the Match Lab's: final estimated goals = baseline (rounded to 0.01, as
``lab.baseline_rounded``) + Match Context + the four Section C categories, with the
user's Section D at zero (``lab.breakdown``). ``lab.py`` imports Dash, so the
three-line sum is restated here and a parity test pins it to ``lab.breakdown``.
Probabilities come only from the existing Goal Model function
``diski9.screener.goal_model.markets`` (1X2, BTTS and Over/Under 2.5), exactly as
``lab.adjusted_probabilities``. The research model never supplies probabilities.

A final estimate outside 0-10 is never clipped here: validation rejects such a
proposal before any preview exists (Match Lab's display clip applies only to values a
user types).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from diski9.screener import goal_model

from .framework import ADJUST_MAX, CATEGORY_KEYS, CONTEXT_KEY, SIDES

MAX_GOALS = Decimal(str(ADJUST_MAX))


@dataclass(frozen=True)
class SidePreview:
    base: Decimal
    context: Decimal
    categories: Decimal
    final: Decimal

    @property
    def delta(self) -> Decimal:
        return self.final - self.base


@dataclass(frozen=True)
class Preview:
    """A proposed scenario, side by side with the untouched baseline. Never 'applied'."""

    sides: dict[str, SidePreview]
    unadjusted: bool
    baseline_probabilities: dict[str, float]
    probabilities: dict[str, float]
    label: str = "proposed scenario"


def finals(base: dict[str, Decimal], values: dict[str, dict[str, Decimal]]) -> dict:
    """Per side: base, Match Context, Section C total and the unclipped final."""
    out = {}
    for s in SIDES:
        ctx = values[CONTEXT_KEY][s]
        cats = sum((values[k][s] for k in CATEGORY_KEYS), Decimal(0))
        out[s] = SidePreview(base[s], ctx, cats, base[s] + ctx + cats)
    return out


def in_range(final: Decimal) -> bool:
    return Decimal(0) <= final <= MAX_GOALS


def preview(baseline, values: dict[str, dict[str, Decimal]]) -> Preview:
    """The deterministic scenario for an accepted State A/B proposal."""
    if baseline.state == "C" or baseline.estimated_goals is None:
        raise ValueError("no numerical baseline in State C: nothing to recalculate")
    sides = finals(baseline.estimated_goals, values)
    if not all(in_range(p.final) for p in sides.values()):
        raise ValueError("final estimated goals outside 0-10: the proposal must be rejected")
    base_probs = baseline.probabilities or goal_model.markets(
        float(baseline.estimated_goals["home"]), float(baseline.estimated_goals["away"])
    )
    unadjusted = all(p.final == p.base for p in sides.values())
    probs = (
        dict(base_probs)
        if unadjusted
        else goal_model.markets(float(sides["home"].final), float(sides["away"].final))
    )
    return Preview(sides, unadjusted, dict(base_probs), probs)
