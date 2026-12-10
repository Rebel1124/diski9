"""C2 calibration programme financial controls: the single authority (CP9.5-C2a).

Owner-approved cumulative controls across C2a and C2b and across calendar months:

* P9-CP95C2A-BUDGET (6 Dec 2026): review threshold US$8.00, programme ceiling US$10.00.
* CP9.5-C2a Candidate D targeted corrections (owner decision, 8 Dec 2026): programme
  ceiling raised to **US$15.00**, mandatory review threshold to **US$12.00** (80 % of
  the ceiling, as before). Reports produced before that decision (R5, R6) record the
  US$8 / US$10 values that applied at the time and are not rewritten.

**Closed (CP9.6, P9-CEILING-20, owner, 10 Dec 2026).** The C2/C3 calibration programme is
closed (P9-PT-C3-CLOSED). The US$12 / US$15 values are kept for the historical runners and
for reading their records exactly as they were interpreted; they do not apply to future
verification, which runs under the US$20 application ceiling, a separately authorised
per-run cap and the informational US$16 monthly review point
(``match_research.budget.MONTHLY_REVIEW_POINT_USD``).

These are **preflight** controls (cumulative programme expenditure plus open
reservations plus the next reservation must not pass them); they are not settlement
ceilings, they do not authorise spending, and they never override the exact US$10 C2a
application monthly ceiling, application admission controls or provider restrictions.
The start is fixed in code (00:00 SAST on the original approval date), so it can only
change through a reviewed commit, never by a run option.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

C2_PROGRAMME_START = datetime(2026, 12, 5, 22, 0, tzinfo=UTC)
C2_REVIEW_THRESHOLD_USD = Decimal("12.00")
C2_PROGRAMME_CEILING_USD = Decimal("15.00")
# the values that applied to R5 and R6 (historical; for reading those records only)
C2_HISTORICAL_REVIEW_THRESHOLD_USD = Decimal("8.00")
C2_HISTORICAL_PROGRAMME_CEILING_USD = Decimal("10.00")

# Live provider reconciliation (P9-C2-RECONCILE, design section 68.4): one simultaneous
# pair of readings taken before R7 (provider dashboard month-to-date and this owner's
# programme cap-relevant ledger total). Every later check compares the provider increase
# since that pair with the ledger increase since it, both read at run time, so no run
# depends on the figures of the previous one. Same accounting period (the provider's
# calendar month), same scope (the owner's programme ledger rows since the programme
# start, the only spend on the project) and same identity (the authoritative ledger).
RECONCILIATION_BASELINE = {
    "month": "2026-12",
    "provider_month_to_date_usd": Decimal("3.19"),
    "ledger_cumulative_usd": Decimal("0.316922"),
    "recorded": "pre-R7 preflight, 9 December 2026 (design section 65.2)",
}


def _month(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m")


def live_reconciliation(*, provider_month_to_date, other_usage, programme, now: datetime,
                        ledger_identity=None, expected_ledger_identity=None,
                        previous_month_to_date=None, baseline=None) -> dict:  # fmt: skip
    """Provider dashboard against the authoritative ledger, from live readings.

    Passes only when: the readings are present and well formed; the provider month (UTC)
    and the ledger budget month are still the baseline month (a new month resets the
    dashboard: the baseline must be re-recorded by a reviewed commit); the ledger identity
    is the expected one (when given); no investigation is open; no other project usage is
    stated; the month-to-date is not below the baseline (or the previous reading, when
    given); and the provider increase since the baseline does not exceed the ledger's
    cap-relevant increase since it (provider lag leaves an unobserved buffer; the reverse
    is unexplained provider expenditure)."""
    base = baseline or RECONCILIATION_BASELINE
    problems = []
    try:
        mtd = Decimal(str(provider_month_to_date).strip())
        if not mtd.is_finite() or mtd < 0:
            raise ValueError
    except (ValueError, ArithmeticError):
        mtd = None
        problems.append("provider month-to-date missing or malformed")
    prog = programme if isinstance(programme, dict) else {}
    try:
        ledger = Decimal(str(prog["settled_cap_relevant_usd"]))
        open_count = int((prog.get("open_reservations") or {}).get("count", 0))
    except (KeyError, ValueError, ArithmeticError, TypeError):
        ledger, open_count = None, 0
        problems.append("ledger programme total unavailable")
    if prog.get("programme_start") not in (None, C2_PROGRAMME_START):
        problems.append("ledger scope is not the programme since its fixed start")
    if _month(now) != base["month"]:
        problems.append(f"month boundary: {_month(now)} is not the baseline month "
                        f"{base['month']}; record a new baseline pair")  # fmt: skip
    from zoneinfo import ZoneInfo

    local = now.astimezone(ZoneInfo("Africa/Johannesburg")).strftime("%Y-%m")
    if local != base["month"]:
        problems.append(f"month boundary: the ledger budget month {local} differs")
    if expected_ledger_identity is not None and ledger_identity != expected_ledger_identity:
        problems.append("ledger identity differs from the expected authoritative ledger")
    if open_count:
        problems.append(f"{open_count} open investigation reservation(s)")
    if (other_usage or "").strip().lower() != "none":
        problems.append("other project usage stated (or not stated as none)")
    prev = None
    if previous_month_to_date not in (None, ""):
        try:
            prev = Decimal(str(previous_month_to_date))
        except ArithmeticError:
            problems.append("previous reading malformed")
    provider_inc = ledger_inc = buffer = None
    if mtd is not None:
        if mtd < base["provider_month_to_date_usd"]:
            problems.append("month-to-date below the baseline reading")
        if prev is not None and mtd < prev:
            problems.append("month-to-date below the previous reading")
    if mtd is not None and ledger is not None:
        provider_inc = mtd - base["provider_month_to_date_usd"]
        ledger_inc = ledger - base["ledger_cumulative_usd"]
        buffer = ledger_inc - provider_inc
        if provider_inc > ledger_inc:
            problems.append(f"unexplained provider expenditure: provider increase {provider_inc} "
                            f"exceeds ledger increase {ledger_inc}")  # fmt: skip
    return {
        "rule": "provider month-to-date - baseline <= ledger cap-relevant total - baseline",
        "baseline": base,
        "stated_month_to_date_usd": mtd,
        "previous_month_to_date_usd": prev,
        "ledger_cap_relevant_usd": ledger,
        "provider_increase_usd": provider_inc,
        "ledger_increase_usd": ledger_inc,
        "unobserved_buffer_usd": buffer,
        "other_project_usage_stated": other_usage,
        "ledger_identity": ledger_identity,
        "ok": not problems,
        "problems": problems,
        "result": (
            "reconciled: provider spend is within the ledger's recorded spend"
            if not problems
            else "enhanced reconciliation required: " + "; ".join(problems)
        ),  # fmt: skip
        "basis": "provider dashboard figure stated by the owner (not invoices) against the "
        "authoritative ledger read at run time",
    }


# C3-M (P9-C3M-RECONCILE): estimate-based reconciliation for usage-based settlement. It
# compares the provider's increase over a period with the ledger's best estimate of
# provider cost over the same period (settlement list estimates, before the safety factor),
# so historical conservative charges give no tolerance for a new discrepancy. Provider
# reporting lags (the provider figure can trail; never the reverse), so only a provider
# increase above the estimate by more than the tolerance is material.
ESTIMATE_TOLERANCE_PCT = Decimal("10")
ESTIMATE_TOLERANCE_USD = Decimal("0.10")


def estimate_reconciliation(*, provider_increase, ledger_estimated_increase,
                            tolerance_pct=ESTIMATE_TOLERANCE_PCT,
                            tolerance_usd=ESTIMATE_TOLERANCE_USD) -> dict:  # fmt: skip
    """Material discrepancy check for one period (a run, or a month from a recorded pair):
    ``provider_increase <= estimate x (1 + pct) + usd``. Informational for routine use;
    the formal calibration gate remains :func:`live_reconciliation`."""
    try:
        p = Decimal(str(provider_increase))
        e = Decimal(str(ledger_estimated_increase))
        if not (p.is_finite() and e.is_finite()) or e < 0:
            raise ValueError
    except (ValueError, ArithmeticError):
        return {"ok": False, "result": "readings missing or malformed"}
    allowed = e * (1 + Decimal(tolerance_pct) / 100) + Decimal(tolerance_usd)
    ok = p <= allowed
    return {
        "rule": "provider increase <= ledger estimate x (1 + tolerance) + allowance",
        "provider_increase_usd": p, "ledger_estimated_increase_usd": e,
        "allowed_usd": allowed.quantize(Decimal("0.000001")), "ok": ok,
        "result": ("consistent: provider cost within the ledger's estimate" if ok else
                   "material discrepancy: provider cost exceeds the ledger's estimate; "
                   "review before further paid use"),
        "note": "provider figures lag; a lower provider figure is expected shortly after use",
    }  # fmt: skip


__all__ = [
    "RECONCILIATION_BASELINE",
    "live_reconciliation",
    "estimate_reconciliation",
    "C2_HISTORICAL_PROGRAMME_CEILING_USD",
    "C2_HISTORICAL_REVIEW_THRESHOLD_USD",
    "C2_PROGRAMME_CEILING_USD",
    "C2_PROGRAMME_START",
    "C2_REVIEW_THRESHOLD_USD",
]
