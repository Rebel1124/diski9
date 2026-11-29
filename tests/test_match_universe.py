# ruff: noqa: F811  (pytest fixtures imported from test_app are used as arguments)
"""Phase 6B.2: Screener match universe and one table presentation for both views.

* The "Only show matches with odds" toggle is removed (layout, callback, data layer).
* "All upcoming matches" shows every upcoming fixture, including those without odds.
* "Weekly Challenge" shows exactly the round snapshot's fixtures, with the same
  model-versus-market cell as "All upcoming matches", computed from the frozen
  snapshot's Diski 9 and market probabilities (never refreshed odds).
"""

from __future__ import annotations

import inspect
from datetime import date, timedelta

import pytest

from diski9.api_football.markets import Market
from diski9.app import create_app
from diski9.app.app import results_payload

from .test_app import (  # noqa: F401
    EPL_FIX,
    EXTRA,
    PSL_FIX,
    T0,
    _text,
    data,
    give_history,
    page_ids,
    populated,
)

MARKETS = {"1X2": Market.MATCH_RESULT, "BTTS": Market.BTTS, "OU25": Market.OVER_UNDER_25}


def run(d, market="1X2", direction="kickoff_earliest", leagues=(39, 288), thr=0):
    return results_payload(
        d, market, list(leagues), None, "2026-12-31", "overall", direction, thr, 1, None
    )  # fmt: skip


def total(p) -> int:
    return int(p[2].split(" of ")[1].split()[0]) if p[2] else 0


# ------------------------------------------------------------- toggle removed
def test_odds_toggle_is_gone_from_layout_callback_and_data_layer(data):
    app = create_app(data)
    layout = app.server.test_client().get("/_dash-layout").get_data(as_text=True)
    assert "odds-only" not in layout and "Only show matches with odds" not in layout
    cb = next(v for k, v in app.callback_map.items() if "results-table.children" in k)
    assert not any(i["id"] == "odds-only" for i in cb["inputs"])
    assert "odds_only" not in inspect.signature(results_payload).parameters
    assert "odds_only" not in inspect.signature(type(data).filtered).parameters
    # Phase 8 R4: the universe selector is removed (one list; no toggle)
    assert not any(i["id"] in ("universe", "dates") for i in cb["inputs"])
    assert '"id":"universe"' not in layout and "All upcoming matches" not in layout


@pytest.mark.parametrize("market", list(MARKETS))
def test_all_upcoming_includes_fixtures_without_odds(data, market):
    p = run(data, market)
    assert total(p) == 15
    ids = page_ids(p) + page_ids(results_payload(data, market, [39, 288], None, "2026-12-31",
                                                 "overall", "kickoff_earliest", 0, 2))  # fmt: skip
    assert PSL_FIX in ids  # PSL has no bookmaker odds and is still listed
    assert data.row(market, data.detail(PSL_FIX)[0])["odds"] == "No odds"


# ------------------------------------------------------- Weekly Challenge view
def test_research_list_is_the_fixed_week_without_started_fixtures(data):
    """Phase 8 R4 (P8-WEEK): the research list covers today to the Sunday before the
    next Monday 00:00 SAST; started fixtures leave it; a date picker no longer exists."""
    from diski9.app.app import research_dates

    start, end, now = research_dates(data)
    assert now == data.clock()
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    assert s == now.astimezone(data.tz).date() and e.weekday() == 6 and 0 <= (e - s).days <= 6
    every = results_payload(data, "1X2", [39, 288, 40], None, None, "overall",
                            "kickoff_earliest", 0, 1)  # fmt: skip
    later = results_payload(data, "1X2", [39, 288, 40], None, None, "overall",
                            "kickoff_earliest", 0, 1, after=now + timedelta(days=400))  # fmt: skip
    assert every != later  # every fixture "started" by then: removed from the list


# ------------------------------------------- Phase 6B.3: frozen probability ranking
