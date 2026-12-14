# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 4B, Option B (PostgreSQL): Lucy's portfolio tools see a development round
only when the session switch is on, and then label its prices as synthetic. Disposable
test database only."""

from __future__ import annotations

from svc_helpers import publish_dev, valid_keys
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    lucy,
    no_provider_calls,
    op,
    store,
    store_path,
    tools,
)

from diski9.backend.services import drafts
from diski9.backend.services import rounds as svc
from diski9.owner_tools import portfolio as pf


def _round_with_draft(engine, op):
    p = lucy(engine)
    rv, snap = publish_dev(engine, op, seed=4512)
    drafts.save_draft(engine, p, rv.id, valid_keys(snap), expected_version=0)
    return p, rv


def test_switch_off_development_rounds_stay_inaccessible(engine, op, store):
    p, rv = _round_with_draft(engine, op)
    res = tools(engine, p, store, include_development=False).portfolio_snapshot(rv.code)
    assert res.status != "ok" and res.reason == "round_not_found"
    current = tools(engine, p, store, include_development=False).portfolio_snapshot(None)
    assert current.status != "ok" or current.data["round"]["code"] != rv.code
    cur = svc.current_round(engine, include_development=False)
    assert cur is None or not cur.is_development


def test_switch_on_the_draft_is_reviewable_and_labelled_synthetic(engine, op, store):
    p, rv = _round_with_draft(engine, op)
    res = tools(engine, p, store, include_development=True).portfolio_snapshot(rv.code)
    assert res.status == "ok", (res.reason, res.message)
    assert res.data["round"]["development"] is True
    assert len(res.data["draft"]["rows"]) == 9
    view = pf.model_view(res.data)
    assert view["round"]["market_prices"] == pf.SYNTHETIC_PRICES
