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

__all__ = [
    "C2_HISTORICAL_PROGRAMME_CEILING_USD",
    "C2_HISTORICAL_REVIEW_THRESHOLD_USD",
    "C2_PROGRAMME_CEILING_USD",
    "C2_PROGRAMME_START",
    "C2_REVIEW_THRESHOLD_USD",
]
