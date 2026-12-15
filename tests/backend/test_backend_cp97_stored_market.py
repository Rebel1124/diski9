# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 owner correction 1 on PostgreSQL: Lucy's stored market figures do not depend on
the Weekly Challenge. Inside and outside a round, research_findings carries the Match
Reference's stored market figures for the match in context; selection_value keeps the
round's own edition price (or says there is none and points to the stored figures),
never substituting one source for the other."""

from __future__ import annotations

import json

from test_backend_cp97_stage4f import _round_without, _world
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    WORLD_MAP,
    lucy,
    op,
    remap,
    store,
    store_path,
    tools,
)

from diski9.lucy.context import resolve_context
from diski9.lucy.production import stored_market
from diski9.lucy.registry import STORED_MARKET_HINT, build_registry
from tests import football_tools_store as S  # noqa: E402


def _reg(store, t, fid, market=True):
    return build_registry(store, resolve_context(store, fid), research=lambda f: None,
                          owner_tools=t,
                          market=stored_market(store) if market else None)  # fmt: skip


def _value(reg, fid, code, quote="3.50"):
    return reg.call("selection_value", {"round_code": code, "fixture_id": fid, "market": "1X2",
                                        "outcome": "AWAY", "quoted_odds": quote,
                                        "lucy_perspective": False})  # fmt: skip


def test_outside_the_round_lucy_still_has_the_stored_market(engine, store, op):
    t, view, _ = _round_without(engine, op, store, seed=7481)
    reg = _reg(store, t, S.FIX_A)
    v = _value(reg, S.FIX_A, view.code)
    assert v["status"] == "ok" and v["data"]["reference_status"] == "fixture_not_in_round"
    assert v["data"]["reference_price"] is None  # no round price, and none substituted
    assert v["stored_market"] == STORED_MARKET_HINT
    found = reg.call("research_findings", {})
    sm = found["stored_market"]
    assert sm["status"] == "ok" and sm == stored_market(store)(S.FIX_A)
    assert sm["markets"]["Match Result"]["freshness"] in ("current", "stale (historical prices)")
    assert "not a Weekly Challenge reference price" in sm["source"]


def test_inside_the_round_both_sources_stay_separate(engine, store, op):
    t, view = _world(engine, op, store, seed=7482)
    with_m, without = _reg(store, t, S.FIX_A), _reg(store, t, S.FIX_A, market=False)
    v, v0 = _value(with_m, S.FIX_A, view.code), _value(without, S.FIX_A, view.code)
    # the round's edition price and its analytics are exactly as before
    # (edition_snapshot is per-read metadata: when the edition was read)
    diff = {k for k in v["data"] if v["data"][k] != v0["data"][k]}
    assert diff <= {"edition_snapshot"}, diff
    assert {k: x for k, x in v.items() if k != "data"} == \
        {k: x for k, x in v0.items() if k != "data"}  # fmt: skip
    assert "stored_market" not in v
    assert v["data"].get("reference_status") != "fixture_not_in_round"
    sm = with_m.call("research_findings", {})["stored_market"]
    assert sm == stored_market(store)(S.FIX_A)
    text = json.dumps(sm)
    for word in ("reference_odds", "reference_price", "estimated_ev", "round_code"):
        assert word not in text  # stored figures carry no round price or value


def test_state_b_and_unpriced_matches(engine, store, op):
    t, _, _ = _round_without(engine, op, store, seed=7483)
    b = _reg(store, t, S.FIX_B).call("research_findings", {})["stored_market"]
    assert b["starting_point_is_market"] is True
    assert b["market_implied"].get("note") or b["market_implied"]["status"] == "unavailable"
    none = stored_market(store)(S.FIX_C)
    assert all(m["status"] == "unavailable" for m in none["markets"].values())
