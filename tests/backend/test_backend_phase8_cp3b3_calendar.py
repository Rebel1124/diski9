"""Phase 8 CP3B-3: the synthetic rolling-round set-up is consistent at any start time.

CI run 186 failed because two browser tests chose the next Sunday 14:00 SAST close while
the round window was built around "now", so the publication service (the first close at
or after the window start) resolved a different, already-passed close. These checks
need no database: at every ten minutes across three weeks spanning a month, year and
ISO-week (53) boundary, plus the named instants, the set-up of both browser tests yields
a window, fixtures and close that the production rule itself agrees with.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from rolling_helpers import close_rule, round_window, weekend_close
from svc_helpers import this_week
from test_backend_phase8_cp2b2_browser import FIRST_PAGE_CAP, european_kickoffs

from diski9.app.challenge.home import in_research_week, research_week
from diski9.backend.devdata import dev_snapshot
from diski9.backend.services import rolling

SAST = ZoneInfo("Africa/Johannesburg")
SWEEP_FROM = datetime(2026, 12, 21, tzinfo=SAST)  # a Monday; ISO 2026 has 53 weeks
NAMED = [
    datetime(2026, 12, 23, 10, 0, tzinfo=SAST),  # an ordinary weekday (Wednesday)
    datetime(2026, 12, 24, 19, 0, tzinfo=SAST),  # Thursday evening
    datetime(2027, 1, 1, 0, 0, tzinfo=SAST),  # Friday: the window start, new year
    datetime(2027, 1, 1, 8, 0, tzinfo=SAST),  # Friday 08:00 publication
    datetime(2027, 1, 2, 12, 0, tzinfo=SAST),  # Saturday
    datetime(2027, 1, 3, 9, 0, tzinfo=SAST),  # Sunday morning
    datetime(2027, 1, 3, 11, 0, 0, 1, tzinfo=SAST),  # just under three hours left
    datetime(2027, 1, 3, 13, 50, tzinfo=SAST),  # ten minutes left
    datetime(2027, 1, 3, 13, 59, 59, tzinfo=SAST),  # immediately before the close
    datetime(2027, 1, 3, 14, 0, tzinfo=SAST),  # at the close
    datetime(2027, 1, 3, 14, 0, 1, tzinfo=SAST),  # immediately after the close
    datetime(2027, 1, 3, 16, 5, tzinfo=SAST),  # when CI run 186 ran
    datetime(2027, 1, 3, 23, 59, 59, tzinfo=SAST),  # late Sunday
    datetime(2027, 1, 4, 0, 0, tzinfo=SAST),  # into Monday
    datetime(2027, 1, 4, 0, 0, 1, tzinfo=SAST),
    datetime(2027, 2, 28, 15, 0, tzinfo=SAST),  # Sunday afternoon at a month end
]
# (first kickoff from now, minimum time left) of the two browser tests
SETUPS = {"r4ab": (timedelta(hours=3), timedelta(hours=3)),
          "r4c": (timedelta(minutes=10), timedelta(minutes=10))}  # fmt: skip


def instants():
    sweep = [SWEEP_FROM + timedelta(minutes=10 * k) for k in range(3 * 7 * 24 * 6)]
    return [t.astimezone(UTC) for t in sweep + NAMED]


def check(now, first_kickoff_in, gap):
    close = weekend_close(now, gap)
    snap = dev_snapshot("dev-cal", now, now + first_kickoff_in)
    start, end = round_window(snap.window, close)
    local = close.astimezone(SAST)
    assert (local.weekday(), local.hour, local.minute) == (6, 14, 0), (now, close)
    assert close - now >= gap and close - now <= timedelta(days=7) + gap, (now, close)
    # the service's rule, with the test schedule's rule and with the production one
    assert rolling.entry_close(close_rule(close), start) == close, now  # SAST in
    assert rolling.entry_close(rolling.ROLLING_PUBLISH_RULE, start) == close, now
    assert start < close <= end, (now, start, close, end)
    assert all(start <= f.kickoff < end and f.kickoff > now for f in snap.fixtures), now
    return close


@pytest.mark.parametrize("name", sorted(SETUPS))
def test_browser_round_setup_is_consistent_at_any_start_time(name):
    first_kickoff_in, gap = SETUPS[name]
    for now in instants():
        check(now, first_kickoff_in, gap)


def test_close_follows_the_sunday_boundary():
    at = {t.strftime("%a %H:%M:%S"): t.astimezone(UTC) for t in NAMED}
    r4ab, r4c = SETUPS["r4ab"], SETUPS["r4c"]
    this, nxt = datetime(2027, 1, 3, 14, 0, tzinfo=SAST), datetime(2027, 1, 10, 14, 0, tzinfo=SAST)
    assert check(at["Sun 09:00:00"], *r4ab) == this
    assert check(at["Sun 11:00:00"], *r4ab) == nxt  # under three hours left
    assert check(at["Sun 13:50:00"], *r4c) == this  # the first kickoff precedes the close
    assert check(at["Sun 13:59:59"], *r4c) == nxt  # kickoff after today's close
    for when in ("Sun 14:00:00", "Sun 14:00:01", "Sun 16:05:00", "Sun 23:59:59", "Mon 00:00:00"):
        assert check(at[when], *r4ab) == nxt and check(at[when], *r4c) == nxt, when


def test_relative_closes_keep_the_synthetic_window():
    """Every other consumer passes a relative ``close_in`` (seconds to two days): the
    window is unchanged, so their set-up is exactly as before."""
    for now in instants()[::6]:  # hourly
        for first in (timedelta(hours=1), timedelta(hours=3), timedelta(minutes=10)):
            snap = dev_snapshot("dev-cal", now, now + first)
            for close_in in (timedelta(seconds=4), timedelta(minutes=95), timedelta(days=2)):
                close = (now + close_in).replace(microsecond=0)
                assert round_window(snap.window, close) == snap.window, (now, close_in)
                assert rolling.entry_close(close_rule(close), snap.window[0]) == close


# ------------------------------------------------------------------ CI run 188 (§15.69)
# CI run 188 ran on a Monday (00:41-01:25 SAST): synthetic rounds started their window a
# day before the first kick-off, in the previous research week, so Home (correctly) had
# no current round; and the European browser matches sorted onto the list's second page.
DEV_FIRST = [
    timedelta(seconds=40),
    timedelta(minutes=10),
    timedelta(hours=2),
    timedelta(hours=3),
]  # publish_dev deadline_in (+ 15 min to the first kick-off)
ROLLING_FIRST = [
    timedelta(minutes=10),
    timedelta(minutes=40),
    timedelta(hours=1),
    timedelta(hours=3),
]  # publish_rolling first_kickoff_in
RELATIVE_CLOSES = [timedelta(seconds=4), timedelta(minutes=95), timedelta(days=1),
                   timedelta(days=2)]  # fmt: skip
JOURNEY = timedelta(minutes=2)


def _in_this_week(now, start, end, snap):
    week_start = research_week(now)[0]
    assert start >= week_start, (now, start)  # Home's "this week's round" rule holds
    assert now < end and start <= min(f.kickoff for f in snap.fixtures), (now, start, end)
    assert all(start <= f.kickoff < end and f.kickoff > now for f in snap.fixtures), now


def test_synthetic_windows_start_in_the_current_research_week():
    """``publish_dev`` and ``publish_rolling`` windows (via ``this_week``), at every hour
    of three weeks and the named instants, with every offset and close their consumers
    use: inside the current research week, every fixture inside the window, and (rolling)
    the production close rule resolving the intended close inside the window."""
    for now in instants()[::6] + [t.astimezone(UTC) for t in NAMED]:
        for first in DEV_FIRST:
            snap = dev_snapshot("dev-cal", now, now + first + timedelta(minutes=15))
            _in_this_week(now, *this_week(snap.window, now), snap)
        for first in ROLLING_FIRST:  # relative closes: every rolling consumer but two
            snap = dev_snapshot("dev-cal", now, now + first)
            for close in [(now + c).replace(microsecond=0) for c in RELATIVE_CLOSES]:
                _rolling_ok(now, snap, close)
        for first, gap in SETUPS.values():  # the two browser tests' weekend closes
            snap = dev_snapshot("dev-cal", now, now + first)
            _rolling_ok(now, snap, weekend_close(now, gap))


def _rolling_ok(now, snap, close):
    start, end = this_week(round_window(snap.window, close), now)
    _in_this_week(now, start, end, snap)
    assert rolling.entry_close(close_rule(close), start) == close, (now, close)
    assert start < close <= end, (now, start, close, end)


def test_the_monday_window_was_last_week_before_the_correction():
    """The failure itself, deterministically: at Monday 00:41 SAST (CI run 188) the
    synthetic window began on Sunday; corrected, it begins at Monday 00:00 SAST."""
    now = datetime(2027, 1, 4, 0, 41, tzinfo=SAST).astimezone(UTC)
    snap = dev_snapshot("dev-cal", now, now + timedelta(hours=2, minutes=15))
    monday = research_week(now)[0]
    assert snap.window[0] < monday  # previous research week: not this week's round
    assert this_week(snap.window, now)[0] == monday
    later = datetime(2027, 1, 6, 12, 0, tzinfo=SAST).astimezone(UTC)  # Wednesday
    mid = dev_snapshot("dev-cal", later, later + timedelta(hours=2, minutes=15))
    assert this_week(mid.window, later) == mid.window  # unchanged after Monday


def test_european_browser_matches_are_in_the_week_and_on_the_first_page():
    """``european_kickoffs`` at every ten minutes of three weeks and the named instants:
    both matches upcoming for the whole journey, inside the research week, and before
    the shared store's first match (now + 1 day), hence on the list's first page."""
    for now in instants() + [t.astimezone(UTC) for t in NAMED]:
        wait, ucl, uel = european_kickoffs(now)
        start = now + timedelta(seconds=wait)
        assert wait <= 5 * 60 + 5, now
        assert research_week(start + JOURNEY) == research_week(start), now
        for k in (ucl, uel):
            assert in_research_week(k, start + JOURNEY), (now, k)
            assert k - (start + JOURNEY) >= timedelta(seconds=30), (now, k)
            assert k <= start + FIRST_PAGE_CAP + timedelta(minutes=30) < start + timedelta(days=1)
        assert ucl <= uel, now
