"""C2 calibration programme financial controls: the single authority (CP9.5-C2a).

Owner-approved cumulative controls across C2a and C2b and across calendar months:

* P9-CP95C2A-BUDGET (6 Dec 2026): review threshold US$8.00, programme ceiling US$10.00.
* CP9.5-C2a Candidate D targeted corrections (owner decision, 8 Dec 2026): programme
  ceiling raised to **US$15.00**, mandatory review threshold to **US$12.00** (80 % of
  the ceiling, as before). Reports produced before that decision (R5, R6) record the
  US$8 / US$10 values that applied at the time and are not rewritten.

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


__all__ = [
    "RECONCILIATION_BASELINE",
    "live_reconciliation",
    "C2_HISTORICAL_PROGRAMME_CEILING_USD",
    "C2_HISTORICAL_REVIEW_THRESHOLD_USD",
    "C2_PROGRAMME_CEILING_USD",
    "C2_PROGRAMME_START",
    "C2_REVIEW_THRESHOLD_USD",
]
