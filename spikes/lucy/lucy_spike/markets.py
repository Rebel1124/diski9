"""Deterministic numbers for previews and the post-seal market comparison.

* Probabilities: reuses the production ``diski9.screener.goal_model.markets`` (stdlib
  only) by adding the repository's ``src`` to ``sys.path``. No new model logic.
* Margin removal, edge and EV: ``diski9.odds.value`` cannot be imported here because
  it imports ``diski9.api_football.markets``, whose package ``__init__`` loads the
  API-Football client (P9-D5). The three one-line formulas are mirrored below and
  ``tests/test_markets_parity.py`` checks them against the production functions.
  (Finding for CP9.4: move the market enums out of the ``api_football`` package.)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

REPO_SRC = Path(__file__).resolve().parents[3] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from diski9.screener.goal_model import markets as _gm_markets  # noqa: E402

assert "diski9.api_football" not in sys.modules, "API-Football package must not be loaded"

MARKET_KEYS = {
    "1X2": ("home", "draw", "away"),
    "BTTS": ("btts_yes", "btts_no"),
    "OU25": ("over", "under"),
}


def probabilities(home_goals: float, away_goals: float) -> dict[str, float]:
    return _gm_markets(float(home_goals), float(away_goals))


def fair_odds(p: float) -> float | None:
    return round(1 / p, 2) if p > 0 else None


def normalise(prices: dict[str, float]) -> dict[str, float] | None:
    """Proportional margin removal, as diski9.odds.implied.normalise."""
    if not prices or any((p is None or not math.isfinite(p) or p <= 1) for p in prices.values()):
        return None
    raw = {k: 1 / p for k, p in prices.items()}
    total = sum(raw.values())
    return {k: r / total for k, r in raw.items()}


def edge_pp(p: float, market_p: float) -> float:
    return (p - market_p) * 100


def expected_value(p: float, odds: float | None) -> float | None:
    if odds is None or not math.isfinite(odds) or odds <= 1:
        return None
    return p * odds - 1


def preview(base: dict, final: dict) -> dict:
    """Starting and revised probabilities and fair odds for all markets."""
    start = probabilities(base["home"], base["away"])
    revised = probabilities(final["home"], final["away"])
    return {
        "estimated_goals": {"start": base, "final": final},
        "start": {k: round(v, 4) for k, v in start.items()},
        "revised": {k: round(v, 4) for k, v in revised.items()},
        "fair_odds": {k: fair_odds(v) for k, v in revised.items()},
    }


def compare(market: str, probs: dict, prices: dict) -> list[dict] | None:
    """Per outcome: probability, consensus odds, margin-removed market probability,
    edge (pp) and EV. Mirrors odds.value.compare for one market."""
    keys = MARKET_KEYS[market]
    adjusted = normalise({k: prices.get(k) for k in keys})
    if adjusted is None:
        return None
    return [
        {
            "outcome": k,
            "probability": round(probs[k], 4),
            "odds": prices[k],
            "market_probability": round(adjusted[k], 4),
            "edge_pp": round(edge_pp(probs[k], adjusted[k]), 2),
            "ev": round(expected_value(probs[k], prices[k]), 4),
        }
        for k in keys
    ]
