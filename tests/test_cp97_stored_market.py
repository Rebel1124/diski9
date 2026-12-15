"""CP9.7 owner correction 1: Lucy reads the Match Reference's stored market figures.

``stored_market`` reuses the Match Reference computations (``market_probabilities``,
``_market_goals``, ``views.freshness_text``), so Lucy and the page report identical
figures whether or not the match is in a Weekly Challenge round. These tests pin:
parity with the page for every market, fresh, stale (historical) and unavailable prices,
the source and freshness disclosure, the separation from Weekly Challenge reference
prices and owner quotes, the State A/B/C restriction, and the terminology instruction.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest

from diski9.app.data import ScreenerData
from diski9.app.lucy_reference import (
    MARKETS,
    market_reference,
    probabilities_block,
)
from diski9.db import make_engine
from diski9.lucy import assistant
from diski9.lucy.context import MatchContext
from diski9.lucy.registry import build_registry

from . import demo_store as D
from .test_cp96_enh_lucy import env  # noqa: F401 - the shared fixture
from .test_cp96s3 import _text

NO_PRICES = D.FIXTURES[("Harwick", "Lowmoor")]  # in the store, never priced


def _ctx(state="A", fid=D.MAIN):
    return MatchContext(fid, "Brookvale", "Ashford", "Premier League", "2026-09-27T14:00:00Z",
                        1, 2, D.EPL, 2026, state)  # fmt: skip


def _page_market_cells(data, fid, market):
    """The Market column of the Match Reference probabilities block, as displayed."""
    r, ov, _ = data.detail(fid)
    block = probabilities_block(data, r, ov, market)
    table = block[0]
    head = [_text(th) for th in table.children[1].children.children]
    col = head.index("Market")
    return [_text(tr.children[col]) for tr in table.children[2].children], _text(block)


# ------------------------------------------------------------------ parity
@pytest.mark.parametrize("market,name", MARKETS)
def test_lucy_reports_exactly_the_page_figures(env, market, name):  # noqa: F811
    data, _ = env
    cells, page = _page_market_cells(data, D.MAIN, market)
    out = market_reference(data, D.MAIN)
    assert out["status"] == "ok"
    m = out["markets"][name]
    assert list(m["margin_removed"].values()) == cells
    # the same freshness sentence the page prints under the table
    assert m["as_shown"] in page
    assert m["freshness"] == "current"


def test_market_implied_goals_match_the_goals_card(env):  # noqa: F811
    from diski9.app.lucy_reference import _market_goals

    data, _ = env
    r, _, _ = data.detail(D.MAIN)
    goals, fresh, seen, why = _market_goals(data, r)
    out = market_reference(data, D.MAIN)["market_implied"]
    if goals is None:
        assert out["status"] == "unavailable" and out["message"] == why
    else:
        assert out["estimated_goals"]["home"] == f"{goals['home']:.2f}"
        assert out["estimated_goals"]["away"] == f"{goals['away']:.2f}"
        assert out["freshness"] == fresh and out["prices_seen_latest_utc"] == seen
    # fitted goals are never presented as the margin-removed probabilities
    text = json.dumps(market_reference(data, D.MAIN))
    assert "not the margin-removed probabilities" in text or out.get("status") == "unavailable"


# ------------------------------------------------------- freshness and absence
def test_historical_prices_are_labelled_stale_never_current(tmp_path):
    path = tmp_path / "late.sqlite"
    D.build(path)
    late = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0,
                        clock=lambda: D.NOW + dt.timedelta(hours=30))  # fmt: skip
    out = market_reference(late, D.MAIN)
    m = out["markets"]["Match Result"]
    assert m["freshness"] == "stale (historical prices)"
    assert m["age_hours"] >= 30
    assert "Prices may have changed." in m["as_shown"]
    assert "not current bookmaker prices" in out["note"]
    # the figures themselves are the same stored consensus
    fresh = market_reference(ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0,
                                          clock=lambda: D.NOW), D.MAIN)  # fmt: skip
    assert m["margin_removed"] == fresh["markets"]["Match Result"]["margin_removed"]


def test_unpriced_and_unknown_matches_say_so(env):  # noqa: F811
    data, _ = env
    out = market_reference(data, NO_PRICES)
    assert out["status"] == "ok"
    for name in (n for _, n in MARKETS):
        assert out["markets"][name] == {
            "status": "unavailable",
            "message": "No bookmaker prices stored for this market.",
        }
    assert out["market_implied"]["status"] == "unavailable"
    gone = market_reference(data, 1)
    assert gone["status"] == "unavailable" and gone["reason"] == "no_reference"


# --------------------------------------------------- source separation
def test_source_is_named_and_kept_apart_from_round_and_quoted_prices(env):  # noqa: F811
    data, _ = env
    out = market_reference(data, D.MAIN)
    assert "Stored Match Lab market data" in out["source"]
    assert "not a Weekly Challenge reference price" in out["source"]
    assert "a price the owner quotes is separate" in out["source"]
    assert "selection_value" in out["note"]
    # no odds, edge, EV or round price: only probabilities and fitted goals
    text = json.dumps(out)
    for word in ("reference_odds", "estimated_ev", "edge", "round_code", "quoted"):
        assert word not in text
    m = out["markets"]["Match Result"]
    assert m["seen_by_diski9_utc"] and m["provider_updated_utc"]


def _findings(reg):
    return reg.call("research_findings", {})


def _reg(store, data, state="A", fid=D.MAIN, research=lambda f: None, **kw):
    return build_registry(store, _ctx(state, fid), research=research,
                          market=lambda f: market_reference(data, f), **kw)  # fmt: skip


def test_independent_of_any_weekly_challenge_round(env):  # noqa: F811
    # no owner tools (so no round at all) and no research run: the stored market figures
    # are still there, and selection_value (the round's reference price) is not offered
    data, store = env
    reg = _reg(store, data)
    assert "selection_value" not in {s["name"] for s in reg.describe()}
    out = _findings(reg)
    assert out["status"] == "unavailable" and out["reason"] == "no_research"
    assert out["stored_market"]["status"] == "ok"
    assert out["stored_market"] == market_reference(data, D.MAIN)


def test_no_new_tool_schema_or_instruction_text_is_sent(env):  # noqa: F811
    # turn capacity: the figures ride on research_findings' output; the tool list and
    # its descriptions are exactly what they were without a market source
    data, store = env
    with_m = _reg(store, data).describe()
    without = build_registry(store, _ctx(), research=lambda f: None).describe()
    assert with_m == without
    assert "stored_market" not in {t["name"] for t in with_m}


@pytest.mark.parametrize("state,offered", [("A", True), ("B", True), ("C", False)])
def test_only_where_numbers_are_permitted(env, state, offered):  # noqa: F811
    data, store = env
    out = _findings(_reg(store, data, state))
    assert ("stored_market" in out) is offered


def test_pinned_to_the_match_in_context_and_fails_closed(env):  # noqa: F811
    data, store = env
    seen = []
    reg = build_registry(store, _ctx(fid=D.MAIN), research=lambda f: None,
                         market=lambda f: seen.append(f) or market_reference(data, f))  # fmt: skip
    _findings(reg)
    assert seen == [D.MAIN]
    # no arguments are accepted: another match can never be asked for
    assert reg.call("research_findings", {"fixture_id": D.OTHER})["status"] == "refused"
    assert seen == [D.MAIN]

    def broken(_):
        raise RuntimeError("database down")

    out = _findings(build_registry(store, _ctx(), research=lambda f: None, market=broken))
    assert out["status"] == "unavailable" and out["reason"] == "no_research"
    assert out["stored_market"]["status"] == "unavailable"
    assert "database" not in json.dumps(out)


def test_research_and_market_stay_separate(env):  # noqa: F811
    # with research present, its figures are unchanged and the market sits beside them
    from .test_cp96_enh_lucy import _researched

    data, store = env
    svc = _researched(store)
    view = svc.research_view(D.MAIN)
    with_m = _findings(_reg(store, data, research=lambda f: view))
    without = _findings(build_registry(store, _ctx(), research=lambda f: view))
    assert {k: v for k, v in with_m.items() if k != "stored_market"} == without
    assert with_m["stored_market"] == market_reference(data, D.MAIN)


def test_round_tool_points_to_the_stored_figures_without_substituting(env):  # noqa: F811
    from diski9.lucy import registry as rg

    class Tools:
        def selection_value(self, *a):
            from diski9.football_tools import envelope as e

            return e.fail(
                e.NOT_FOUND,
                "not_in_edition",
                "That match has no prices in this round's current edition.",
            )

    out = rg._selection_value(Tools(), None, {"fixture_id": D.MAIN, "market": None,
                                             "outcome": None, "quoted_odds": None,
                                             "round_code": None})  # fmt: skip
    assert out["stored_market"] == rg.STORED_MARKET_HINT
    assert "not a round price" in out["stored_market"]
    assert "probab" not in json.dumps(out).lower()  # a pointer, never figures


# ------------------------------------------------------- production wiring
def test_production_source_reads_the_same_store(tmp_path):
    from diski9.football_tools import FootballStore
    from diski9.lucy.production import stored_market

    path = tmp_path / "s.sqlite"
    D.build(path)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    page = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    lucy = stored_market(store)(D.MAIN)
    mine = market_reference(page, D.MAIN)
    assert lucy["markets"]["Match Result"]["margin_removed"] == \
        mine["markets"]["Match Result"]["margin_removed"]  # fmt: skip


# ------------------------------------------------------ instructions
def test_wording_travels_with_the_findings_and_instructions_are_untouched(env):  # noqa: F811
    from diski9.lucy.registry import WORDING

    from .test_cp96_enh_lucy import _researched

    data, store = env
    assert 'Say goals ("+0.05 goals"), not xG' in WORDING
    assert "xG is only for actual expected-goals statistics" in WORDING
    view = _researched(store).research_view(D.MAIN)
    assert _findings(_reg(store, data, research=lambda f: view))["wording"] == WORDING
    assert _findings(_reg(store, data))["wording"] == WORDING  # no research yet
    # the approved instructions are unchanged (no per-call text added)
    rules = assistant.WORKSPACE_RULES
    assert "xG" not in rules and "stored_market" not in rules
    for kept in ("For one selection use selection_value", "never a current bookmaker price",
                 "Recognise genuinely positive estimated value warmly",
                 "State C: no model estimate; discuss in words only",
                 "No round price: say so, still give fair odds and EV"):  # fmt: skip
        assert kept in rules
