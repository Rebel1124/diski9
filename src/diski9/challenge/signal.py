"""Model Signal: a descriptive screening aid for one outcome card (pure, no UI).

An eligible outcome carries the signal when the unadjusted Diski 9 Goal Model
probability differs materially from the margin-adjusted market (consensus) probability:

    abs(model - market) >= max(0.10, 0.20 x market)

i.e. at least 10 percentage points, or at least 20% of the market probability when that
is larger. The direction is "higher" when the model is above the market, else "lower".

It is not a recommendation, not positive expected value, not proof that the model is
right and not evidence that the market is wrong. It changes no eligibility, probability,
scoring or settlement and never blocks a selection. The rule lives here, outside the
challenge configuration (and its fingerprint), and is computed at render time from the
current snapshot: nothing is stored. Your View (personal) probabilities are never an
input.

Numerical handling (owner decision, 13 Dec 2026):
* full-precision inputs only, never rounded display values;
* the market must be a finite number in (0, 1] (a zero market never qualifies) and the
  model a finite number in [0, 1] (a zero model is valid and evaluated; ``None``, the
  State C case, gives no signal);
* the inclusive boundary is compared with a 1e-9 tolerance (``0.6 - 0.5`` is
  ``0.09999999999999998`` in binary floating point). The tolerance applies to this
  threshold comparison only, never to the validity or eligibility checks.
"""

from __future__ import annotations

import math
from typing import Literal

Direction = Literal["higher", "lower"]

ABSOLUTE_GAP = 0.10  # 10 percentage points
RELATIVE_GAP = 0.20  # 20% of the market probability
TOLERANCE = 1e-9  # threshold comparison only

SIGNAL_LABEL = "Model Signal"
EXPLANATION = {
    "higher": "The Diski 9 model estimates a materially higher probability than the market "
    "for this outcome. Explore the Match Lab to understand why.",
    "lower": "The Diski 9 model estimates a materially lower probability than the market "
    "for this outcome. Explore the Match Lab to understand why.",
}
# appended to the card's title / accessible name
SHORT = {
    "higher": "Model Signal: the Diski 9 model is materially higher than the market",
    "lower": "Model Signal: the Diski 9 model is materially lower than the market",
}


def _number(x) -> float | None:
    """A finite real number (bools rejected), else None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def threshold(market_p: float) -> float:
    """The minimum absolute difference for a market probability."""
    return max(ABSOLUTE_GAP, RELATIVE_GAP * market_p)


def model_signal(model_p, market_p, eligible: bool) -> Direction | None:
    """``"higher"`` / ``"lower"`` when the outcome qualifies, else ``None``.

    ``eligible``: the outcome is eligible in the round's configuration (its card has a
    bucket). ``model_p``: ``ChallengeOutcome.model_probability`` (unadjusted Goal Model,
    ``None`` in State C). ``market_p``: ``ChallengeOutcome.market_probability``."""
    if not eligible:
        return None
    model, market = _number(model_p), _number(market_p)
    if model is None or market is None:
        return None
    if not (0.0 < market <= 1.0) or not (0.0 <= model <= 1.0):
        return None
    if abs(model - market) < threshold(market) - TOLERANCE:
        return None
    return "higher" if model > market else "lower"


def outcome_signal(outcome, bucket) -> Direction | None:
    """The signal for one challenge outcome card (``bucket`` is its eligible bucket,
    else None). Reads only the outcome's model and market probabilities."""
    return model_signal(outcome.model_probability, outcome.market_probability, bucket is not None)
