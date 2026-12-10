"""Versioned price table for research cost estimates (Phase 9 CP9.5-B).

List prices for OpenAI ``gpt-6.2-sol`` on the Standard tier and hosted web search, as
used and reconciled during the accepted feasibility spike
(``spikes/lucy/lucy_spike/budget.py``). Every estimate is multiplied by
``SAFETY_FACTOR`` (1.25) before it counts against the application ceiling.
``PRICING_VERSION`` is a hash of the table and is recorded with every reservation and
settlement. These are application estimates, never provider invoices; a price change
is a new table version and needs owner approval.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal

from diski9.match_research.limits import INVESTIGATION_LIMITS

SAFETY_FACTOR = Decimal("1.25")
PRICES = {
    "openai_input": Decimal("2.00") / 1_000_000,
    "openai_cached_input": Decimal("0.10") / 1_000_000,
    "openai_output": Decimal("10.00") / 1_000_000,
    "openai_web_search_call": Decimal("10.00") / 1000,
}
# Reserved (pessimistic) units, derived from the single limits authority (CP9.5-C2a
# Candidate D): the output ceiling (reasoning included), every allowed hosted tool call
# counted as a billable search (a conservative assumption, not a billing statement), and
# the input allowance. Input includes hosted search content, which the application cannot
# cap directly: the allowance is for budgeting, not an enforceable provider token ceiling.
# The units are sealed with each run (``budget.reservation_metadata``); PRICING_VERSION
# covers prices and the safety factor only.
INVESTIGATION_RESERVATION = INVESTIGATION_LIMITS.reservation_units()
FACT_CHECK_RESERVATION = {
    "openai_input": 40_000,
    "openai_output": 1500,
    "openai_web_search_call": 3,
}
# CP9.5-C2b collaborative assessment (P9-C2B-LIVE): no hosted tools; the output ceiling of
# the ASSESSMENT settings and an input allowance above the measured request size (about
# 3,600 tokens). 0.068 estimated, 0.085 reserved per call: 13 calls reserve 1.105.
ASSESSMENT_RESERVATION = {
    "openai_input": 4000,
    "openai_output": 6000,
}
# CP9.5-C3-L discussion probes (P9-PT-C3L-AUTH; widened for C3-M follow-up turns): one
# tool-free conversational reply per turn over a compact, application-supplied ratings
# view. The input allowance covers the DISCUSSION_PROBE pre-send budget (18,000
# characters; first turns measured 5,000 to 9,200, a follow-up adds the earlier exchange);
# the output ceiling includes reasoning. 0.028 estimated, 0.035 reserved per call: 13
# calls reserve 0.455 (owner cap 0.50). C3-L ran with 4,500 input units (0.03125 per call;
# its ledger rows carry their own reserved units). Under usage_v2 settlement the settled
# charge is reported usage x 1.25; the reservation only bounds the pre-dispatch check.
DISCUSSION_PROBE_RESERVATION = {
    "openai_input": 6000,
    "openai_output": 1600,
}
PRICING_VERSION = hashlib.sha256(
    json.dumps(
        {k: str(v) for k, v in PRICES.items()} | {"sf": str(SAFETY_FACTOR)}, sort_keys=True
    ).encode()  # fmt: skip
).hexdigest()[:16]


def estimate(units: dict) -> Decimal:
    """List-price USD estimate of usage units (unknown keys are refused)."""
    total = Decimal(0)
    for k, q in units.items():
        if k not in PRICES:
            raise ValueError(f"unknown usage unit {k!r}")
        total += PRICES[k] * Decimal(str(q))
    return total


def reservation_amounts(units: dict) -> tuple[Decimal, Decimal]:
    """(list estimate, cap-relevant reservation) of reserved units."""
    est = estimate(units)
    return est.quantize(Decimal("0.000001")), (est * SAFETY_FACTOR).quantize(Decimal("0.000001"))
