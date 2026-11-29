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
