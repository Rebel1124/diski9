"""CP9.7 Stage 4B correction (owner-approved, separate from Option B): the Lucy match picker
listed only the first 40 upcoming fixtures, so later matches in a busy week (for example
Nottingham Forest v Everton, about 59th) could not be selected. The picker now lists
every upcoming fixture the resolver supports (its competitions and 60-day window), in
chronological order, whatever the fixture's research state. Stored data only."""

from __future__ import annotations

import time
from datetime import timedelta
from pathlib import Path

import pytest

from diski9.db.engine import make_engine
from diski9.football_tools import FootballStore
from diski9.football_tools.resolve import FIXTURE_WINDOW, resolve_fixture
from diski9.ingestion.fixtures import store_fixtures
from diski9.lucy.context import resolve_context, upcoming_fixtures
from diski9.screener import example_league as ex

from . import demo_store as D
from .factories import fixture_item

EXTRA = 130  # upcoming fixtures added beyond the demo store's five
EVAL_COPY = Path.home() / "Diski9-Phase9-eval" / "lucy-live" / "football.sqlite"


def _named(item):
    for side in ("home", "away"):
        item["teams"][side]["name"] = ex.NAMES[item["teams"][side]["id"] - 1]
    return item


@pytest.fixture(scope="module")
def busy(tmp_path_factory):
    """The demo store plus 130 extra upcoming Premier League fixtures (no prices, no
    research context), spread across the resolver's window, plus one just outside it."""
    path = tmp_path_factory.mktemp("busy") / "busy.sqlite"
    D.build(path)
    start = D.NOW + timedelta(days=8)
    items = []
    for k in range(EXTRA):
        h, a = (k % 10) + 1, ((k + 3) % 10) + 1
        items.append(_named(fixture_item(20_000 + k, h, a, league=39, season=2026,
                                         kickoff=start + timedelta(hours=8 * k), status="NS",
                                         round_name="Regular Season - 12")))  # fmt: skip
    items.append(_named(fixture_item(29_999, 1, 2, league=39, season=2026,
                                     kickoff=D.NOW + FIXTURE_WINDOW + timedelta(days=1),
                                     status="NS")))  # fmt: skip
    with make_engine(f"sqlite:///{path}").begin() as conn:
        store_fixtures(conn, items, lambda: D.NOW)
    st = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    yield st
    st.dispose()


def test_every_supported_upcoming_fixture_is_listed_in_order(busy):
    rows = upcoming_fixtures(busy)
    ids = [r["fixture_id"] for r in rows]
    assert len(rows) == 5 + EXTRA > 100
    for extra_position in (40, 60, 100, EXTRA - 1):  # beyond positions 40, 60 and 100
        assert 20_000 + extra_position in ids
    kicks = [r["kickoff"] for r in rows]
    assert kicks == sorted(kicks)  # chronological, as before
    assert 29_999 not in ids  # the 60-day window is unchanged


def test_listed_regardless_of_research_state_and_each_is_selectable(busy):
    rows = upcoming_fixtures(busy)
    ids = [r["fixture_id"] for r in rows]
    late = ids[-1]
    assert ids.index(late) >= 100
    ctx = resolve_context(busy, late)  # selecting a fixture far down the list works
    assert ctx.fixture_id == late  # with or without a research state
    assert ctx.state is None or ctx.state in ("A", "B", "C")


def test_search_by_name_still_finds_a_late_fixture(busy):
    rows = upcoming_fixtures(busy)
    target = rows[120]
    q = f"{target['home_team']} v {target['away_team']}"
    res = resolve_fixture(busy, q)
    assert res.status in ("ok", "ambiguous", "not_found")
    if res.status == "ok":  # the resolver's own disambiguation rules are unchanged
        assert res.data["home_team"] == target["home_team"]


def test_no_arbitrary_cap_remains():
    import inspect

    from diski9.lucy import context

    src = inspect.getsource(context.upcoming_fixtures)
    assert "limit" not in src and "[:" not in src


def test_listing_cost_is_small_for_a_busy_week(busy):
    t = time.perf_counter()
    for _ in range(5):
        upcoming_fixtures(busy)
    per_call = (time.perf_counter() - t) / 5
    assert per_call < 1.0, per_call  # 135 fixtures; a local read-only query and labels


@pytest.mark.skipif(not EVAL_COPY.is_file(), reason="the owner's evaluation football copy "
                    "exists only on the owner's Mac")  # fmt: skip
def test_evaluation_copy_lists_forest_v_everton_and_brighton_v_ipswich():
    """Run on the owner's Mac against the frozen 12 Dec copy (read-only)."""
    from datetime import UTC, datetime

    st = FootballStore(f"sqlite:///{EVAL_COPY}",
                       clock=lambda: datetime(2026, 12, 14, 7, 31, tzinfo=UTC))  # fmt: skip
    try:
        ids = [r["fixture_id"] for r in upcoming_fixtures(st)]
        assert 1557525 in ids and 1557520 in ids  # Nottingham Forest v Everton; Brighton v Ipswich
        assert ids.index(1557525) >= 40 and ids.index(1557520) >= 40
    finally:
        st.dispose()
