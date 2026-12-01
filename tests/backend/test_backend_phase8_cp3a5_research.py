"""CI run 183 correction (record §15.44): the synthetic research match CP3A-5 prepares
just before its final no-challenge journey is upcoming and inside the research week
(R4: from now to Monday 00:00 SAST) for the whole journey on any day and time,
including late Sunday and the Sunday-to-Monday boundary; its kick-off is chosen
separately from the odds and analysis times, which stay as they were (odds) or are
calculated at that moment (its analysis). No browser, no auth server."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from test_backend_phase8_cp3a5 import (
    EPL_FIX,
    RESEARCH_FIX,
    _football,
    add_research_fixture,
    no_round_home,
    research_kickoff,
)

from diski9.app import ScreenerData
from diski9.app.app import research_dates
from diski9.app.challenge.home import in_research_week, research_week

SAST = ZoneInfo("Africa/Johannesburg")
JOURNEY = timedelta(minutes=2)  # the final journey takes well under a minute


def sast(d, hh, mm=0, ss=0):
    return datetime(2026, 12, d, hh, mm, ss, tzinfo=SAST)


SCENARIOS = {
    "midweek": sast(2, 10),  # Wednesday
    "saturday-late": sast(5, 22),
    "sunday-morning": sast(6, 9, 40),  # as CI run 183
    "sunday-late": sast(6, 23),
    "guard-edge": sast(6, 23, 55),  # exactly five minutes left
    "last-minutes": sast(6, 23, 58, 30),
    "monday-boundary": sast(7, 0, 0, 30),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_the_match_is_upcoming_and_in_the_week_throughout_the_journey(name):
    now = SCENARIOS[name]
    wait, kickoff = research_kickoff(now)
    start = now + timedelta(seconds=wait)
    end = start + JOURNEY
    assert wait <= 5 * 60 + 5, name  # never more than the guard plus five seconds
    for t in (start, end):
        assert in_research_week(kickoff, t), (name, t, kickoff)
        assert research_week(t) == research_week(start)  # no week change mid-journey
    assert kickoff - end >= timedelta(seconds=30), name
    if name in ("last-minutes",):
        assert wait > 0 and start.astimezone(SAST).weekday() == 0  # the new week
    else:
        assert wait == 0


@pytest.mark.parametrize("name", ["midweek", "sunday-late", "last-minutes"])
def test_store_listing_odds_and_analysis_stay_consistent(name, tmp_path):
    now = SCENARIOS[name]
    store = _football(tmp_path, now)
    data = ScreenerData(store, ttl_seconds=0)
    wait, kickoff = research_kickoff(now)
    at = now + timedelta(seconds=wait)
    data.clock = lambda: at

    def week_rows():
        first, last, clock = research_dates(data)
        rows = data.filtered("1X2", None, datetime.fromisoformat(first).date(),
                             datetime.fromisoformat(last).date(), "overall",
                             "kickoff_earliest", None)  # fmt: skip
        return {r["fixture"]["id"]: r for r in rows
                if datetime.fromisoformat(r["fixture"]["kickoff"]) > clock}  # fmt: skip

    def epl_market():
        r, _, _ = data.detail(EPL_FIX)
        return data.row("1X2", r)["market_status"], data.row("1X2", r)["odds"]

    before = epl_market()
    add_research_fixture(store, at, kickoff)
    rows = week_rows()
    assert RESEARCH_FIX in rows, (name, sorted(rows))
    r = rows[RESEARCH_FIX]
    assert datetime.fromisoformat(r["fixture"]["kickoff"]) == kickoff
    assert r["goal_model"]["available"]  # teams with history: an independent model
    detail, _, _ = data.detail(RESEARCH_FIX)
    assert detail is not None and detail["fixture"]["id"] == RESEARCH_FIX
    assert data.snapshot().cache_calculated_at >= at.replace(microsecond=0)  # calculated now
    assert epl_market() == before  # existing odds untouched (observation time unchanged)


# ---- §15.80: the Home card with no published round, either side of every phase boundary
WINDOW = {
    "start": {"tz": "UTC", "time": "00:00", "weekday": "friday"},
    "end": {"tz": "UTC", "time": "00:00", "weekday": "tuesday", "exclusive": True},
}
PUBLISH = {"tz": "Africa/Johannesburg", "time": "08:00", "weekday": "friday"}  # the active rules
U = ZoneInfo("UTC")
PREP = ("Upcoming", "Next challenge scheduled to open Friday at 08:00 SAST.")
SCHED = ("Upcoming", "This weekend's challenge is scheduled to open at 08:00 SAST.")
AWAIT = ("Upcoming", "This weekend's challenge has not been published yet. Please check back "
                     "shortly.")  # fmt: skip
NONE = ("No challenge", "No challenge this weekend.")


@pytest.mark.parametrize(("at", "want"), [
    (datetime(2026, 12, 1, 10, 0, tzinfo=U), PREP),  # Tuesday (CI run 192)
    (datetime(2026, 12, 3, 21, 59, 59, tzinfo=U), PREP),  # Thursday 23:59:59 SAST
    (datetime(2026, 12, 3, 22, 0, tzinfo=U), SCHED),  # Friday 00:00 SAST: publication day
    (datetime(2026, 12, 4, 5, 59, 59, tzinfo=U), SCHED),  # Friday 07:59:59 SAST
    (datetime(2026, 12, 4, 6, 0, tzinfo=U), AWAIT),  # Friday 08:00 SAST: the target
    (datetime(2026, 12, 4, 21, 59, 59, tzinfo=U), AWAIT),  # Friday 23:59:59 SAST
    (datetime(2026, 12, 4, 22, 0, tzinfo=U), NONE),  # Saturday 00:00 SAST
    (datetime(2026, 11, 30, 4, 6, tzinfo=U), NONE),  # Monday morning (CI run 190)
    (datetime(2026, 12, 7, 23, 59, 59, tzinfo=U), NONE),  # the last moment of the week
    (datetime(2026, 12, 8, 0, 0, tzinfo=U), PREP),  # Tuesday 00:00 UTC: the new week
])  # fmt: skip
def test_no_round_home_follows_the_week_phase(at, want):
    from diski9.backend.jobs.prepare import week_at

    state, message, nxt = no_round_home(at, WINDOW, PUBLISH)
    assert (state, message) == want
    assert nxt > at
    # cross-check only: the independent week agrees with the production schedule rule
    target = week_at(at, WINDOW, PUBLISH, timedelta(0)).target
    assert target.astimezone(ZoneInfo("Africa/Johannesburg")).strftime("%A %H:%M") == "Friday 08:00"
    assert at < target or (at - target) < timedelta(days=4)  # the same competition week
