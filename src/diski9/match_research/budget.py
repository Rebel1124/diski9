"""Per-owner research budget: reservations, settlement and limits (Phase 9 CP9.5-B).

Approved architecture (D-5B-1 to D-5B-3, D-5B-7), migration-free:

* **Investigations.** The ``running`` research row *is* the reservation: it is inserted
  with its ``provider.reserved_usd`` in one transaction that first takes a per-owner
  PostgreSQL advisory lock, reconciles abandoned runs, and checks the limits and the
  monthly ceiling. Finalisation and the single settlement ledger row are written
  together in one transaction under the same lock; the ``WHERE status = 'running'``
  guard makes them exactly-once (a late or duplicate finalisation rolls back with its
  settlement).
* **Fact-checks.** No run row exists, so a fact-check is **pre-charged**: a ledger
  reservation row (``units.kind = "reservation"``, a unique ``lookup_id``) carrying the
  worst-case cap-relevant amount is inserted under the lock before any request. Its
  settlement row (``kind = "settlement"``) is inserted at most once per ``lookup_id``,
  under the lock, only when the reservation exists; it is cap-relevant only for usage
  above the pre-charge.
* **Abandoned runs.** A run still ``running`` ``abandon_after_s`` (300 s: the 180 s
  deadline plus 120 s grace) after it was requested is finalised as ``failed`` /
  ``research_failed`` (reason ``abandoned``) and charged its full reservation, without
  any provider call.
* **Scope.** Per authenticated owner (row-level security makes other owners' rows
  invisible). App-wide limits for a multi-user deployment need a separate review.

Amounts are application **estimates** priced from a versioned table with the 1.25
safety factor; they are not provider invoices, and the application cannot guarantee a
hard provider billing ceiling (hosted search can add input tokens beyond its control).
The monthly ceiling is a runtime limit, not a spending authorisation.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

CENTS6 = Decimal("0.000001")
CHARGE_BASES = ("reported", "unreported_reservation", "abandoned", "not_sent")


class BudgetRefused(RuntimeError):
    """A request refused before any provider call (reason code only)."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason, self.detail = reason, detail
        super().__init__(f"research refused: {reason}" + (f" ({detail})" if detail else ""))


def _env_int(name: str, default: int) -> int:
    v = os.environ.get(name)
    return int(v) if v not in (None, "") else default


@dataclass(frozen=True)
class BudgetConfig:
    """Configurable MVP defaults (D-5B-7)."""

    monthly_ceiling_usd: Decimal = Decimal("50")
    daily_investigations: int = 15
    daily_fact_checks: int = 40
    max_running_investigations: int = 1
    max_inflight_fact_checks: int = 1
    timezone: str = "Africa/Johannesburg"
    abandon_after_s: int = 300
    fact_check_inflight_s: int = 120
    alert_levels_usd: tuple = (Decimal("25"), Decimal("40"))

    @classmethod
    def from_env(cls) -> BudgetConfig:
        d = cls()
        ceiling = os.environ.get("LUCY_MONTHLY_BUDGET_USD")
        return cls(
            monthly_ceiling_usd=Decimal(ceiling) if ceiling else d.monthly_ceiling_usd,
            daily_investigations=_env_int("LUCY_DAILY_INVESTIGATIONS", d.daily_investigations),
            daily_fact_checks=_env_int("LUCY_DAILY_FACT_CHECKS", d.daily_fact_checks),
        )


@dataclass(frozen=True)
class Periods:
    day_start: datetime
    day_end: datetime
    month_start: datetime
    month_end: datetime


def periods(now: datetime, tz: str) -> Periods:
    """Local (Africa/Johannesburg by default) day and month bounds, timezone-aware."""
    if now.tzinfo is None:
        raise ValueError("budget times must be timezone-aware")
    z = ZoneInfo(tz)
    local = now.astimezone(z)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    nxt = (month + timedelta(days=32)).replace(day=1)
    return Periods(day, day + timedelta(days=1), month, nxt)


@dataclass(frozen=True)
class Reservation:
    """What a request reserves and the limits it is checked against."""

    kind: str  # research or lookup
    reserved_usd: Decimal  # cap-relevant worst case (list estimate x safety factor)
    estimated_usd: Decimal  # the reservation's list-price estimate
    now: datetime
    config: BudgetConfig
    pricing_version: str
    provider: str
    model: str
    units: dict = field(default_factory=dict)  # the reserved units
    safety_factor: Decimal = Decimal("1.25")


@dataclass
class BudgetState:
    month_cap_used: Decimal = Decimal(0)  # ledger cap-relevant rows in the month
    open_reserved: Decimal = Decimal(0)  # running investigations (any period)
    running_investigations: int = 0
    investigations_today: int = 0
    fact_checks_today: int = 0
    inflight_fact_checks: int = 0


def check(state: BudgetState, r: Reservation) -> None:
    """Raise BudgetRefused unless the reservation fits every limit."""
    cfg = r.config
    if r.kind == "research":
        if state.running_investigations >= cfg.max_running_investigations:
            raise BudgetRefused("investigation_running", "one running investigation per owner")
        if state.investigations_today >= cfg.daily_investigations:
            raise BudgetRefused("daily_limit", f"{cfg.daily_investigations} investigations a day")
    elif r.kind == "lookup":
        if state.inflight_fact_checks >= cfg.max_inflight_fact_checks:
            raise BudgetRefused("fact_check_running", "one fact-check at a time")
        if state.fact_checks_today >= cfg.daily_fact_checks:
            raise BudgetRefused("daily_limit", f"{cfg.daily_fact_checks} fact-checks a day")
    else:
        raise ValueError(f"unknown reservation kind {r.kind!r}")
    committed = state.month_cap_used + state.open_reserved
    if committed + r.reserved_usd > cfg.monthly_ceiling_usd:
        raise BudgetRefused(
            "budget",
            f"month-to-date {committed:.2f} + reservation {r.reserved_usd:.2f} would pass "
            f"the {cfg.monthly_ceiling_usd:.2f} application ceiling",
        )


@dataclass(frozen=True)
class Settlement:
    operation: str  # research or lookup
    charge_basis: str  # CHARGE_BASES
    estimated_usd: Decimal  # list-price estimate (reported usage, else the reservation's)
    cap_relevant_usd: Decimal
    safety_factor: Decimal
    reserved_usd: Decimal
    reported_units: dict | None
    exceeded_reservation: bool
    pricing_version: str
    provider: str
    model: str
    lookup_id: str | None = None

    def ledger_units(self) -> dict:
        out = {
            "kind": "settlement",
            "charge_basis": self.charge_basis,
            "reported": self.reported_units,
            "reserved_usd": str(self.reserved_usd),
            "exceeded_reservation": self.exceeded_reservation,
            "pricing_version": self.pricing_version,
        }
        if self.lookup_id is not None:
            out["lookup_id"] = self.lookup_id
        return out


def q6(x) -> Decimal:
    return Decimal(x).quantize(CENTS6)


def settle(
    pricing,
    r_reserved_usd: Decimal,
    r_estimated_usd: Decimal,
    *,
    operation: str,
    sent: bool,
    usage: dict | None,
    abandoned: bool = False,
    provider: str,
    model: str,
    lookup_id: str | None = None,
) -> Settlement:
    """Conservative settlement of one request.

    Reported usage is charged in full (estimate x safety factor), even above the
    reservation; unknown usage after sending, and abandoned runs, are charged the
    full reservation; a request never sent costs nothing. For a pre-charged
    fact-check only usage above the pre-charge is cap-relevant at settlement."""
    sf = Decimal(str(pricing.SAFETY_FACTOR))
    if abandoned:
        basis, est, cap, units = "abandoned", r_estimated_usd, r_reserved_usd, None
    elif not sent:
        basis, est, cap, units = "not_sent", Decimal(0), Decimal(0), None
    elif usage:
        est = pricing.estimate(usage)
        basis, cap, units = "reported", est * sf, dict(usage)
    else:
        basis, est, cap, units = "unreported_reservation", r_estimated_usd, r_reserved_usd, None
    exceeded = basis == "reported" and q6(cap) > q6(r_reserved_usd)
    if operation == "lookup":  # the reservation row already carries the pre-charge
        cap = max(Decimal(0), cap - r_reserved_usd) if basis == "reported" else Decimal(0)
    return Settlement(operation, basis, q6(est), q6(cap), sf, q6(r_reserved_usd), units,
                      exceeded, pricing.PRICING_VERSION, provider, model, lookup_id)  # fmt: skip


def reservation_metadata(r: Reservation) -> dict:
    """Sealed with the run's provider metadata: what was reserved, under which prices."""
    return {
        "reserved_usd": str(r.reserved_usd),
        "reserved_estimated_usd": str(r.estimated_usd),
        "reserved_units": dict(r.units),
        "safety_factor": str(r.safety_factor),
        "pricing_version": r.pricing_version,
    }


def lookup_reservation_units(lookup_id: str, r: Reservation) -> dict:
    return {
        "kind": "reservation",
        "lookup_id": lookup_id,
        "reserved": dict(r.units),
        "reserved_usd": str(r.reserved_usd),
        "pricing_version": r.pricing_version,
    }


def abandoned_settlement(provider: dict | None, default_reserved: Decimal) -> Settlement:
    """Full-reservation charge for an abandoned run (no provider call needed)."""
    p = provider or {}
    reserved = legacy_reserved(p, default_reserved)
    sf = Decimal(str(p.get("safety_factor", "1.25")))
    est = Decimal(str(p.get("reserved_estimated_usd", reserved / sf)))
    return Settlement("research", "abandoned", q6(est), q6(reserved), sf, q6(reserved), None,
                      False, p.get("pricing_version", "unknown"), p.get("provider", "unknown"),
                      p.get("model", "unknown"))  # fmt: skip


def legacy_reserved(provider: dict | None, default: Decimal) -> Decimal:
    """The reservation of a running row (rows from before CP9.5-B: the default)."""
    try:
        return Decimal(str((provider or {})["reserved_usd"]))
    except (KeyError, TypeError, ArithmeticError):
        return default


__all__ = [
    "CHARGE_BASES",
    "BudgetConfig",
    "BudgetRefused",
    "BudgetState",
    "Periods",
    "Reservation",
    "Settlement",
    "check",
    "legacy_reserved",
    "periods",
    "settle",
]
