"""Phase 8 CP4A (record §15.67): independent integration scenarios, on synthetic data
only, with the European switches turned on inside the test process only (both stay
off in the code). No provider request; no production rule is changed.

1. The research week across the Sunday -> Monday boundary (research list, Home's
   research rows and the weekly count): an outgoing-week match is visible until its
   kick-off and leaves at kick-off (not at midnight), even from a snapshot loaded before
   the kick-off; incoming-week matches never appear early; at Monday 00:00 SAST the list
   resets to the incoming week. European matches follow the same rules when enabled
   and never appear while their switch is off.
2. One match moving from State C to State B as sufficient fresh prices arrive
   (domestic without a Goal Model, and European), through the production data
   service and its five-minute in-memory reuse: Your View becomes available only once
   the reliable starting point exists.
3. A Sunday 22:05 SAST kick-off: inside the Friday-Monday window and in the pool,
   fixture cutoff 21:50, settlement cutoff Monday 22:05, earliest finalisation
   Tuesday 22:05 (no later material change). The same match through the real
   services (publication, lock, pending leg, settlement, finalisation) is
   ``tests/backend/test_backend_phase8_cp4a.py``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from diski9.app import data as data_module
from diski9.app import lab, lab_context
from diski9.app.app import EMPTY_WEEK, research_dates, results_payload, week_label
from diski9.app.challenge import home, pages
from diski9.app.data import ScreenerData
from diski9.backend.services import rolling
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as stl
from diski9.backend.services import your_view as yv
from diski9.challenge.roundsheet import build_live_snapshot
from diski9.ingestion.fixtures import store_fixtures
from diski9.odds.collect import OddsPage, reconcile_pages
from diski9.screener import cache
from diski9.screener import market_fit as mf

from .factories import T0, fixture_item, odds_item
from .test_app import APP_NOW, EXTRA, populated  # noqa: F401  (fixture)
from .test_phase8_cp2b1 import _add_state_b_odds, _book, _ids, _text
from .test_phase8_cp2b2 import UCL_C, disable, enable, euro  # noqa: F401  (fixture)

SAST = ZoneInfo("Africa/Johannesburg")
NO_NEW_NOTICE = None


def sast(m, d, hh, mm=0, ss=0):
    return datetime(2026, m, d, hh, mm, ss, tzinfo=SAST)


@pytest.fixture(autouse=True)
def _fresh_fits():
    mf.clear()
    yield
    mf.clear()


# ------------------------------------------------------------------ 1. week boundary
# The research week of APP_NOW is Monday 16 Nov - Monday 23 Nov 2026 (SAST).
OUT_DOM, OUT_UEL = 7301, 7302  # outgoing week, Sunday 22 Nov evening
INC_MIDNIGHT, INC_DOM, INC_UCL, INC_QUAL = 7303, 7304, 7305, 7306  # incoming week
OUT_KICK = sast(11, 22, 21)  # Sunday 21:00 SAST
OUT_UEL_KICK = sast(11, 22, 19)  # Sunday 19:00 SAST (synthetic; the rule has no weekday)
BOUNDARY = sast(11, 23, 0)  # Monday 00:00 SAST
EUROPEAN = {OUT_UEL, INC_UCL, INC_QUAL}


@pytest.fixture
def boundary(euro):  # noqa: F811
    """The CP2B.2 store plus matches either side of the Sunday -> Monday boundary
    (cached payloads for all of them, as the production research cache holds)."""
    md6 = "League Stage - 6"
    items = [
        fixture_item(OUT_DOM, 1, 2, league=39, kickoff=OUT_KICK, status="NS"),
        fixture_item(OUT_UEL, 10, 2, league=3, kickoff=OUT_UEL_KICK, status="NS",
                     round_name=md6),
        fixture_item(INC_MIDNIGHT, 2, 1, league=39, kickoff=BOUNDARY, status="NS"),
        fixture_item(INC_DOM, 10, 11, league=288, kickoff=sast(11, 23, 19, 30), status="NS"),
        fixture_item(INC_UCL, 1, 10, league=2, kickoff=sast(11, 24, 21), status="NS",
                     round_name=md6),
        fixture_item(INC_QUAL, 11, 1, league=2, kickoff=sast(11, 24, 18, 45), status="NS",
                     round_name="3rd Qualifying Round"),
    ]  # fmt: skip
    with euro.begin() as conn:
        store_fixtures(conn, items, lambda: T0)
        cache.refresh(conn, [f["fixture"]["id"] for f in items], T0, T0)
    return euro


def _lists(data, now):
    """What the participant sees at ``now``: the research list (every league offered,
    as the page's league filter does by default), Home's research rows and the weekly
    count. ``data`` keeps whatever snapshot it already holds."""
    data.clock = lambda: now
    leagues = [c for c, _ in data.available_leagues()]
    start, end, clock = research_dates(data)
    out = results_payload(data, "1X2", leagues, start, end, "overall", None, None, 1,
                          after=clock)  # fmt: skip
    listed = set()
    page = 1
    while True:  # every page of the list
        listed |= {i["index"] for i in _ids(out[1]) if isinstance(i, dict)
                   and i.get("type") == "fx"}  # fmt: skip
        if out[7]:  # "next" disabled: last page
            break
        page += 1
        out = results_payload(data, "1X2", leagues, start, end, "overall", None, None, page,
                              after=clock)  # fmt: skip
    snap = SimpleNamespace(fixtures=(), is_demo=False)
    rows = {r["id"] for r in pages.research_only(data, snap, now)}
    return listed, rows, pages.week_fixture_count(data, now, snap)


OURS = {OUT_DOM, OUT_UEL, INC_MIDNIGHT, INC_DOM, INC_UCL, INC_QUAL}


@pytest.mark.parametrize("european", [False, True], ids=["switches-off", "enabled-in-test"])
def test_research_week_across_the_sunday_to_monday_boundary(boundary, monkeypatch, european):
    if european:
        enable(monkeypatch, 2, 3)
    else:
        disable(monkeypatch, 2, 3)  # CP4C: both on in the code; the off case stays tested
    outgoing = {OUT_DOM, OUT_UEL} if european else {OUT_DOM}
    incoming = {INC_DOM, INC_UCL} if european else {INC_DOM}
    # production reuse (five minutes): one snapshot, loaded on Sunday afternoon and kept
    data = ScreenerData(boundary, ttl_seconds=300, clock=lambda: sast(11, 22, 15))

    def ours(now):
        listed, rows, count = _lists(data, now)
        return listed & OURS, rows & OURS, count

    # Sunday afternoon: the outgoing week's upcoming matches, nothing of the next week
    listed, rows, count = ours(sast(11, 22, 15))
    assert listed == rows == outgoing, (listed, rows)
    assert not (listed | rows) & (incoming | {INC_MIDNIGHT, INC_QUAL})
    assert week_label(data) == "Mon 16 Nov – Sun 22 Nov"
    # one second before / at the European kick-off (19:00): it leaves at kick-off
    if european:
        assert OUT_UEL in ours(OUT_UEL_KICK - timedelta(seconds=1))[0]
        listed, rows, after_uel = ours(OUT_UEL_KICK)
        assert OUT_UEL not in listed | rows and listed == rows == {OUT_DOM}
        assert after_uel == count - 1
    # one second before / at the domestic kick-off (21:00), from the same snapshot
    before = ours(OUT_KICK - timedelta(seconds=1))
    assert OUT_DOM in before[0] and OUT_DOM in before[1]
    listed, rows, at_kick = ours(OUT_KICK)
    assert listed == rows == set(), (listed, rows)  # gone at kick-off, not at midnight
    assert at_kick == before[2] - 1
    # late Sunday: still the outgoing week; the incoming week never appears early
    listed, rows, late = ours(BOUNDARY - timedelta(seconds=1))
    assert listed == rows == set() and late == at_kick
    assert week_label(data) == "Mon 16 Nov – Sun 22 Nov"
    # Monday 00:00 SAST: the list resets to the incoming week (the snapshot loaded on
    # Sunday is still in use; a reload changes nothing)
    for reload in (False, True):
        if reload:
            data.snapshot(force=True)
        listed, rows, monday = ours(BOUNDARY)
        assert listed == rows == incoming, (reload, listed, rows)
        assert INC_MIDNIGHT not in listed | rows  # kicked off at 00:00: never upcoming
        assert INC_QUAL not in listed | rows  # an excluded stage stays excluded
        assert week_label(data) == "Mon 23 Nov – Sun 29 Nov"
        assert monday >= len(incoming)
    start, end, _ = research_dates(data)
    assert (start, end) == ("2026-11-23", "2026-11-29")


def test_european_week_boundary_matches_the_calendar_rule(boundary, monkeypatch):
    """The list membership above is exactly the production rule ``in_research_week``
    for every match, European ones included, at each instant examined."""
    enable(monkeypatch, 2, 3)
    data = ScreenerData(boundary, ttl_seconds=0, clock=lambda: sast(11, 22, 15))
    kick = {OUT_DOM: OUT_KICK, OUT_UEL: OUT_UEL_KICK, INC_MIDNIGHT: BOUNDARY,
            INC_DOM: sast(11, 23, 19, 30), INC_UCL: sast(11, 24, 21)}  # fmt: skip
    for now in (sast(11, 22, 15), OUT_UEL_KICK, OUT_KICK, BOUNDARY - timedelta(seconds=1),
                BOUNDARY, sast(11, 24, 20, 59, 59), sast(11, 24, 21)):  # fmt: skip
        listed, rows, _ = _lists(data, now)
        expect = {f for f, k in kick.items() if home.in_research_week(k, now)}
        assert listed & set(kick) == rows & set(kick) == expect, now


def test_a_thin_or_empty_week_has_no_minimum_and_keeps_its_empty_state(populated):  # noqa: F811
    """International-break behaviour (owner-accepted, §15.63): no minimum fixture
    count; the one remaining unpriced match is listed alone; with none left, Home says
    so and the next week's matches appear on Monday. ``EXTRA`` (12 matches, Friday
    20 Nov 14:00 SAST every two hours) are the week's last upcoming matches here."""
    data = ScreenerData(populated, ttl_seconds=300, clock=lambda: APP_NOW)
    last = EXTRA[-1]
    one_left = datetime(2026, 11, 21, 9, 0, tzinfo=UTC)  # Saturday 11:00 SAST
    listed, rows, count = _lists(data, one_left)
    assert listed == rows == {last} and count == 1  # no minimum: shown on its own
    assert data.row("1X2", data.detail(last)[0])["market_status"] == "unavailable"  # no odds
    assert home.research_line(count) == "1 match to analyse this week"
    listed, rows, count = _lists(data, sast(11, 22, 23))  # Sunday 23:00: nothing left
    assert listed == rows == set() and count == 0
    assert home.research_line(count) == "No upcoming matches this week yet"
    out = results_payload(data, "1X2", [c for c, _ in data.available_leagues()],
                          *research_dates(data)[:2], "overall", None, None, 1,
                          after=data.clock())  # fmt: skip
    assert out[0] is None and out[1] == []  # the list's empty state (record §15.67)
    assert _text(out[4]) == EMPTY_WEEK
    listed, rows, count = _lists(data, BOUNDARY)  # an empty next week: still empty
    assert count == 0 and home.research_line(count) == "No upcoming matches this week yet"
    listed, rows, count = _lists(data, sast(12, 14, 9))  # a later week with a match
    assert listed == rows and count >= 1


# ------------------------------------------------------------------ 2. State C -> B
def _resolve(data, fid):
    lc = lab_context.resolve(None, data, fid, "all")
    r, ov, official = data.detail(fid)
    return lc, lab.render_detail(lc.r, ov, official, "1X2", data, None, NO_NEW_NOTICE)


def _expire_reuse(monkeypatch):
    """The five-minute in-memory reuse has elapsed (no change to the service)."""
    later = data_module.time.monotonic() + 301
    monkeypatch.setattr(data_module.time, "monotonic", lambda: later)


def _assert_state_c(data, fid, reason="no_odds"):
    lc, page = _resolve(data, fid)
    assert lab.starting_point(lc.r) is None
    assert mf.REASONS[reason] in _text(page)
    assert "lab-reset" not in _ids(page) and lab_context.service_context(lc) is None
    return lc


def _assert_state_b(data, fid):
    lc, page = _resolve(data, fid)
    sp = lab.starting_point(lc.r)
    assert sp is not None and sp["source"] == "market" and sp["context"] == "live"
    assert sp["quality"] in ("good", "approximate")
    text = _text(page)
    assert "Market-implied Model" in text and lab.NO_EDGE_NOTE in text
    # unadjusted: no Your View value (P9-D4-R1, CP9.7 Stage 2b); never a model edge or EV
    assert "Your value check" not in text and lab.STATE_B_UNADJUSTED_NOTE in text
    assert "lab-reset" in _ids(page)  # Your View from the reliable starting point
    ctx = lab_context.service_context(lc)
    assert isinstance(ctx, yv.LiveContext) and ctx.model_context.startswith("mi")
    return lc


def test_domestic_match_moves_from_state_c_to_state_b(populated, monkeypatch):  # noqa: F811
    fid = EXTRA[0]  # no Goal Model (teams without history), no prices yet
    data = ScreenerData(populated, ttl_seconds=300, clock=lambda: APP_NOW)
    assert not data.detail(fid)[0]["goal_model"]["available"]
    _assert_state_c(data, fid)
    assert data.row("1X2", data.detail(fid)[0])["market_status"] == "unavailable"
    _add_state_b_odds(populated)  # three independent groups, fresh, complete markets
    # within the five-minute reuse the page still shows what was loaded: State C
    _assert_state_c(data, fid)
    _expire_reuse(monkeypatch)
    _assert_state_b(data, fid)
    assert data.row("1X2", data.detail(fid)[0])["market_status"] != "unavailable"
    assert mf.stats()["fits"] == 1  # State C never fitted; the first B view fits once


def test_european_match_moves_from_state_c_to_state_b(euro, monkeypatch):  # noqa: F811
    enable(monkeypatch, 2)
    data = ScreenerData(euro, ttl_seconds=300, clock=lambda: APP_NOW)
    _assert_state_c(data, UCL_C)
    at = APP_NOW - timedelta(minutes=10)  # prices arriving after the page was loaded
    books = {b: _book(1.40, 1.25, m) for b, m in ((8, 1.05), (11, 1.06), (4, 1.04))}
    kickoff = data.detail(UCL_C)[0]["fixture"]["kickoff"]
    item = odds_item(UCL_C, books, league=2, kickoff=datetime.fromisoformat(kickoff),
                     update=at.isoformat())  # fmt: skip
    with euro.begin() as conn:  # not the final page: other UCL quotes are kept
        reconcile_pages(conn, 2, 2026, [OddsPage(at, [item], 1, 2)], clock=lambda: at)
    _assert_state_c(data, UCL_C)  # the reused snapshot
    _expire_reuse(monkeypatch)
    lc = _assert_state_b(data, UCL_C)
    assert not lc.r["goal_model"]["available"]  # still no independent model
    assert lc.r["goal_model"]["reason"] == "european_competition"
    # a European match never becomes a challenge candidate by acquiring prices
    window = (APP_NOW, T0, T0 + timedelta(days=30), "W", {})
    snap = build_live_snapshot(euro, *window, competitions=[2, 3, 39])
    assert UCL_C not in {f.fixture_id for f in snap.fixtures}


# ------------------------------------------------------------------ 3. Sunday 22:05
LATE = 7401
LATE_KICK = sast(12, 6, 22, 5)  # Sunday 6 Dec 2026, 22:05 SAST (ISO week 49)
MONDAY_MIDNIGHT = 7402


def test_sunday_2205_kickoff_cutoffs_and_finalisation(monkeypatch):
    start, end = svc.weekly_window(rolling.ROLLING_WINDOW_RULE, 2026, 49)
    close = rolling.entry_close(rolling.ROLLING_PUBLISH_RULE, start)
    assert (start, end, close) == (sast(12, 4, 0), sast(12, 7, 0), sast(12, 6, 14))
    assert start <= LATE_KICK < end  # inside the Friday-Monday window
    cut = rolling.fixture_cutoff(LATE_KICK, rolling.ROLLING_FIXTURE_CUTOFF_MINUTES)
    assert cut == sast(12, 6, 21, 50) and cut > close  # after the entry close
    # the publication rule as the service applies it (latest kick-off of the snapshot)
    snap = SimpleNamespace(fixtures=(SimpleNamespace(kickoff=sast(12, 5, 15)),
                                     SimpleNamespace(kickoff=LATE_KICK)))  # fmt: skip
    monkeypatch.setattr(svc.snapshots, "latest_kickoff",
                        lambda s: max(f.kickoff for f in s.fixtures))  # fmt: skip
    sched = SimpleNamespace(rules_version=rolling.ROLLING_RULES_VERSION,
                            settle_cutoff_hours=rolling.ROLLING_SETTLE_CUTOFF_HOURS)  # fmt: skip
    cutoff = svc.settle_cutoff(snap, sched, close)
    assert cutoff == sast(12, 7, 22, 5)  # Monday 22:05 SAST
    assert cutoff.astimezone(SAST).strftime("%a %H:%M") == "Mon 22:05"
    # earliest finalisation: max(cutoff, last material change) + the 24 h window
    r = SimpleNamespace(id="r", settle_cutoff_at=cutoff, correction_window_hours=24)
    for last, want in (
        (cutoff, sast(12, 8, 22, 5)),  # settled at the cutoff
        (cutoff - timedelta(hours=20), sast(12, 8, 22, 5)),
        (cutoff + timedelta(hours=3), sast(12, 9, 1, 5)),
    ):  # a correction
        monkeypatch.setattr(stl, "last_material_change", lambda conn, rid, v=last: v)
        assert stl.earliest_finalisation(None, r) == want, last
    # no Monday 02:00 buffer exists: the rule is the same for any later Sunday kick-off
    assert rolling.settle_cutoff(sast(12, 6, 23, 59), close, 24) == sast(12, 7, 23, 59)


def test_sunday_2205_kickoff_is_in_the_pool(populated):  # noqa: F811
    """A priced Sunday 22:05 match is a pool member of the Friday-Monday window; a
    Monday 00:00 match (next window) is not."""
    as_of = sast(12, 4, 8).astimezone(UTC)  # Friday 08:00 SAST publication
    seen = as_of - timedelta(hours=1)
    books = {b: _book(1.5, 1.2, m) for b, m in ((8, 1.05), (11, 1.06), (4, 1.04))}
    items = [fixture_item(LATE, 1, 2, league=39, kickoff=LATE_KICK, status="NS"),
             fixture_item(MONDAY_MIDNIGHT, 2, 1, league=39, kickoff=sast(12, 7, 0),
                          status="NS")]  # fmt: skip
    with populated.begin() as conn:
        store_fixtures(conn, items, lambda: seen)
        page = [odds_item(f, books, kickoff=k, update=seen.isoformat())
                for f, k in ((LATE, LATE_KICK), (MONDAY_MIDNIGHT, sast(12, 7, 0)))]  # fmt: skip
        reconcile_pages(conn, 39, 2026, [OddsPage(seen, page)], clock=lambda: seen)
        cache.refresh(conn, [LATE, MONDAY_MIDNIGHT], seen, seen)
    start, end = svc.weekly_window(rolling.ROLLING_WINDOW_RULE, 2026, 49)
    snap = build_live_snapshot(populated, as_of, start, end, "W49", {39: "Premier League"},
                               competitions=[39])  # fmt: skip
    members = {f.fixture_id for f in snap.fixtures}
    assert LATE in members and MONDAY_MIDNIGHT not in members
    assert {o.fixture_id for o in snap.outcomes} >= {LATE}  # priced, so selectable
    late = next(f for f in snap.fixtures if f.fixture_id == LATE)
    assert late.kickoff == LATE_KICK
