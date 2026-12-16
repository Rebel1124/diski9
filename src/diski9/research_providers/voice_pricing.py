"""Voice price table for the application ledger (CP9.8 Stage B, owner decision D6).

Same interface as :mod:`research_providers.pricing` (``SAFETY_FACTOR``,
``PRICING_VERSION``, ``estimate``, ``reservation_amounts``), so the existing reservation
and settlement code (``match_research.budget``) prices voice exactly as it prices OpenAI:
reported usage x 1.25, full reservation when usage is unknown or abandoned.

**Fail closed.** Until 16 Dec 2026 no provider price had been verified for paid voice, so
``APPROVED`` was ``None`` and :func:`approved` refused. The owner approved the current
table on 16 Dec 2026 (P9-CP98-PRICES); it still refuses once it is older than
``MAX_AGE_DAYS``, and setting ``APPROVED`` back to ``None`` turns paid voice off. Approval is
a reviewed commit that sets ``APPROVED`` to a :class:`VoicePriceTable` built
from verified current prices, with the date, the source and the plan assumptions. A
table older than ``MAX_AGE_DAYS`` is refused too, so a price is re-verified at least that
often. :data:`TEST_FIXTURE` holds the historical figures for offline tests and the worked
examples only; it is never used by :func:`approved`.

Ledger-equivalent pricing (D6). The ledger charges every unit at its marginal list price:

* ``deepgram_stt_seconds`` - audio streamed to recognition (Nova-3 plus the keyterm
  add-on, per second). Subscription credit is not netted off.
* ``cartesia_characters`` - characters sent for synthesis, at the **overage-equivalent**
  rate even when a plan's included credits cover them (conservative: the marginal cash
  cost inside the included credits is nil, but the ledger never assumes that). Plan
  subscription fees are fixed costs outside the variable-expenditure ceiling.
* ``livekit_participant_seconds`` - tracked always. A price of 0 is accepted only when the
  table records a plan whose included allowance is a verified hard cap (the Build plan:
  requests fail at the allowance instead of billing overage); otherwise the table must
  carry a positive price.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

SAFETY_FACTOR = Decimal("1.25")
UNITS = ("deepgram_stt_seconds", "cartesia_characters", "livekit_participant_seconds")
MAX_AGE_DAYS = 45


class VoicePricesNotApproved(RuntimeError):
    """Paid voice is refused: no approved, current voice price table."""


@dataclass(frozen=True)
class VoicePriceTable:
    prices: dict  # unit -> Decimal (US$ per unit)
    verified_on: date
    source: str  # where each price was read (provider pages, dashboards)
    livekit_plan: str  # e.g. "build"
    livekit_hard_cap_verified: bool  # the plan allowance fails closed (no overage)
    cartesia_plan: str  # e.g. "pro"; informational (subscription outside the ledger)
    cartesia_included_credits: int = 0  # informational; never netted off the ledger
    notes: tuple = field(default_factory=tuple)

    def __post_init__(self):
        if set(self.prices) != set(UNITS):
            raise ValueError(f"a voice price table prices exactly {UNITS}")
        for k, v in self.prices.items():
            if not isinstance(v, Decimal) or not v.is_finite() or v < 0:
                raise ValueError(f"invalid price for {k}")
        if self.prices["deepgram_stt_seconds"] <= 0 or self.prices["cartesia_characters"] <= 0:
            raise ValueError("recognition and synthesis must carry a positive price")
        if self.prices["livekit_participant_seconds"] == 0 and not self.livekit_hard_cap_verified:
            raise ValueError("a zero LiveKit price needs a verified hard-capped plan allowance")

    @property
    def version(self) -> str:
        body = {k: str(v) for k, v in sorted(self.prices.items())}
        body |= {"sf": str(SAFETY_FACTOR), "verified_on": self.verified_on.isoformat(),
                 "livekit_plan": self.livekit_plan}  # fmt: skip
        return "voice-" + hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[
            :16]  # fmt: skip


class VoicePricing:
    """A table in the ``pricing`` module interface (what ``budget.settle`` needs)."""

    SAFETY_FACTOR = SAFETY_FACTOR

    def __init__(self, table: VoicePriceTable):
        self.table = table
        self.PRICING_VERSION = table.version

    def estimate(self, units: dict) -> Decimal:
        total = Decimal(0)
        for k, q in (units or {}).items():
            if k not in self.table.prices:
                raise ValueError(f"unknown voice usage unit {k!r}")
            total += self.table.prices[k] * Decimal(str(q))
        return total

    def reservation_amounts(self, units: dict) -> tuple[Decimal, Decimal]:
        est = self.estimate(units)
        return est.quantize(Decimal("0.000001")), (est * SAFETY_FACTOR).quantize(
            Decimal("0.000001"))  # fmt: skip


# APPROVED by the owner on 16 Dec 2026 (P9-CP98-PRICES), after the account confirmations
# of the same day. Conservative LEDGER rates, not cash: they bound what the ledger charges
# (x 1.25). Actual cash: Deepgram draws on US$199.10 prepaid credit (no card, auto-reload
# off; observed about US$0.0062/min); Cartesia Pro credits with overage off (marginal cash
# nil until the credits are used); LiveKit Build bills US$0.00. Valid for MAX_AGE_DAYS from
# ``verified_on`` (until 30 Jan 2027); then paid voice fails closed until re-verified.
# OpenAI's rates ($2 input, $0.10 cached, $10 output per 1M) stay in ``pricing``.
APPROVED: VoicePriceTable | None = VoicePriceTable(
    prices={
        # Nova-3 streaming, regular rate $0.0077/min + keyterms $0.0013/min (the
        # promotional $0.0048 is not relied on); charged on connection time (Gate L1)
        "deepgram_stt_seconds": Decimal("0.0090") / 60,
        "cartesia_characters": Decimal("65") / 1_000_000,  # Pro overage-equivalent
        "livekit_participant_seconds": Decimal("0.0005") / 60,  # conservative; Build bills $0
    },
    verified_on=date(2026, 12, 16),
    source="owner-approved 16 Dec 2026: deepgram.com/pricing, cartesia.ai/pricing, "
    "livekit.com/pricing, openai.com/api/pricing; owner account pages of 16 Dec 2026",
    livekit_plan="build",
    livekit_hard_cap_verified=False,  # a positive price is carried instead
    cartesia_plan="pro (overages not enabled)",
    cartesia_included_credits=100_000,
    notes=("ledger-equivalent, not cash", "P9-CP98-PRICES"),
)

# Historical figures recorded on 2 Dec 2026 (design record §14.1). NOT current prices:
# offline tests and worked examples only. Deepgram Nova-3 $0.0048/min (promotional at the
# time) + keyterms $0.0013/min = $0.0061/min; Cartesia $65 per 1M characters (Pro overage
# rate); LiveKit Build (hard-capped allowance) $0.
TEST_FIXTURE = VoicePriceTable(
    prices={
        "deepgram_stt_seconds": Decimal("0.0061") / 60,
        "cartesia_characters": Decimal("65") / 1_000_000,
        "livekit_participant_seconds": Decimal(0),
    },
    verified_on=date(2026, 12, 2),
    source="TEST FIXTURE - historical 2 Dec 2026 figures, not verified current prices",
    livekit_plan="build",
    livekit_hard_cap_verified=True,
    cartesia_plan="pro",
    cartesia_included_credits=100_000,
    notes=("historical", "offline tests only"),
)


def approved(today: date, table: VoicePriceTable | None = None) -> VoicePricing:
    """The approved, current voice pricing, or :class:`VoicePricesNotApproved`.
    ``table`` defaults to :data:`APPROVED` (tests pass one explicitly)."""
    t = APPROVED if table is None else table
    if t is None:
        raise VoicePricesNotApproved("no approved voice price table: paid voice is off")
    if t is TEST_FIXTURE and table is None:  # pragma: no cover - defensive
        raise VoicePricesNotApproved("the test fixture is never an approved table")
    age = (today - t.verified_on).days
    if age < 0 or age > MAX_AGE_DAYS:
        raise VoicePricesNotApproved(f"voice prices verified {age} days ago (limit "
                                     f"{MAX_AGE_DAYS}); re-verify before paid voice")  # fmt: skip
    return VoicePricing(t)


__all__ = ["APPROVED", "MAX_AGE_DAYS", "SAFETY_FACTOR", "TEST_FIXTURE", "UNITS",
           "VoicePriceTable", "VoicePricesNotApproved", "VoicePricing", "approved"]  # fmt: skip
