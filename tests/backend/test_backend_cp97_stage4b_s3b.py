# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 4B C1 (owner, 14 Dec 2026): a development round opened under the recorded
two-league exception stays available through the whole workflow - app availability,
automatic draft saving, Lucy's draft snapshot, a hypothetical comparison, the owner's own
confirmation and Lucy's submitted review - all on the same round and edition. Negative
cases: ordinary rounds, a missing exception record, production. Disposable test database
only."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from pg_helpers import unique
from svc_helpers import valid_keys, weekend_config
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    lucy,
    no_provider_calls,
    op,
    store,
    store_path,
    tools,
)

import diski9.backend.db as backend_db
from diski9.app.challenge.persist import Backend
from diski9.backend.db import db_now, transaction
from diski9.backend.devdata import DEV_LEAGUES, dev_snapshot
from diski9.backend.services import drafts
from diski9.backend.services import entries as es
from diski9.backend.services import rounds as svc
from diski9.challenge.config import A3_432_V1
from diski9.challenge.roundsheet import RoundStatus, assess_round
from diski9.challenge.structured import make_outcome
from tests.test_challenge_a3 import A3_FP


def _now(engine):
    with transaction(engine) as conn:
        return db_now(conn)


def _two_league(engine, *, leagues=2, fixtures=20):
    code = unique("dev-s3b")
    now = _now(engine)
    snap = dev_snapshot(code, now, now + timedelta(hours=3), fixtures=fixtures,
                        config=weekend_config(engine))  # fmt: skip
    ids = list(DEV_LEAGUES)[:leagues]
    lg = {f.fixture_id: ids[i % leagues] for i, f in enumerate(snap.fixtures)}
    outs = tuple(
        make_outcome(
            o.fixture_id,
            o.market,
            o.outcome,
            o.market_probability,
            o.reference_odds,
            o.model_probability,
            o.bookmaker_groups,
            o.latest_observation_at,
            lg[o.fixture_id],
        )  # fmt: skip
        for o in snap.outcomes
    )
    return replace(snap, outcomes=outs,
                   fixtures=tuple(replace(f, league_id=lg[f.fixture_id]) for f in snap.fixtures))  # fmt: skip


def _publish(engine, op, snap, *, exception=True):
    rv = svc.create_round(engine, op, code=snap.round_id, window_start=snap.window[0],
                          window_end=snap.window[1], development=True)  # fmt: skip
    return svc.publish_round(engine, op, rv.id, snap, source="development",
                             development_two_leagues=exception)  # fmt: skip


def _availability(engine, view, *, backend=None):
    backend = backend or Backend(engine, show_development=True)
    snap = svc.current_snapshot(engine, view.id)
    now = _now(engine)
    return backend._with_exception(view, snap, now, assess_round(snap, now)), snap


# ------------------------------------------------------------------ positive, end to end
def test_the_exception_round_works_end_to_end_on_one_round_and_edition(engine, op, store):
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    assert svc.development_opening_exception(engine, view.id) == \
        svc.DEVELOPMENT_TWO_LEAGUE_EXCEPTION  # fmt: skip
    # 1. app availability: open and playable; the stored report still says the
    #    ordinary three-league rule is not met (never represented as met)
    avail, current = _availability(engine, view)
    assert avail.status is RoundStatus.OPEN and avail.playable
    assert avail.report.checks["min_eligible_leagues"] is False
    assert avail.report.eligible_leagues == 2 and avail.report.eligible_fixtures == 20
    assert current.fingerprint == snap.fingerprint == view.fingerprint
    # 2. automatic draft save (the builder's own service) on that round and edition
    p = lucy(engine)
    keys = valid_keys(current)
    d = drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    assert d.version == 1
    # 3. Lucy reads exactly those nine picks, for the same round code and edition
    t = tools(engine, p, store, include_development=True)
    res = t.portfolio_snapshot(view.code)
    assert res.status == "ok", (res.reason, res.message)
    data = res.data
    assert data["round"]["code"] == view.code and data["round"]["development"] is True
    rows = data["draft"]["rows"]
    assert len(rows) == 9
    assert [r["selection_key"] for r in rows] == \
        [f"{k['fixture_id']}|{k['market']}|{k['outcome']}" for k in keys]  # fmt: skip
    assert all(r["status"] == "ok" for r in rows)
    assert data["draft"]["selections_saved"] == 9
    from diski9.owner_tools import portfolio as pf

    assert pf.model_view(data)["round"]["market_prices"] == pf.SYNTHETIC_PRICES
    # 4. a hypothetical comparison runs on the same draft (read-only): the first
    #    comparable alternative (same probability band) for position 0
    used = {k["fixture_id"] for k in keys}
    statuses = []
    for alt in [o for o in current.outcomes if o.fixture_id not in used][:60]:
        wi = t.portfolio_what_if(view.code, portfolio_kind="draft", basis="market",
                                 replacements=[(0, int(alt.fixture_id), str(alt.market),
                                                str(alt.outcome))])  # fmt: skip
        statuses.append(wi.status)
        if wi.status == "ok":
            break
    assert statuses[-1] == "ok", statuses
    assert drafts.get_draft(engine, p, view.id).version == 1  # nothing written
    # 5. the owner's own confirmation, normally
    entry = es.confirm_entry(engine, p, view.id, draft_version=d.version,
                             expected_entry_version=0,
                             idempotency_key="s3b-" + "x" * 20 + view.code[-6:])  # fmt: skip
    assert entry.current is not None and len(entry.current.selections) == 9
    # 6. Lucy's submitted review reads that confirmed portfolio
    after = t.portfolio_snapshot(view.code).data
    assert after["submission"] is not None
    assert after["submission"]["submission_version"] == entry.current.version


# ------------------------------------------------------------------ negatives
def test_without_a_recorded_exception_the_round_stays_unavailable(engine, op, monkeypatch):
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    monkeypatch.setattr(svc, "development_opening_exception", lambda *a, **k: None)
    avail, _ = _availability(engine, view)
    assert avail.status is RoundStatus.INSUFFICIENT and not avail.playable


def test_a_three_league_round_records_no_exception(engine, op):
    snap = _two_league(engine, leagues=3)
    view = _publish(engine, op, snap)
    assert svc.development_opening_exception(engine, view.id) is None
    avail, _ = _availability(engine, view)
    assert avail.status is RoundStatus.OPEN and avail.report.checks["min_eligible_leagues"]


def test_ordinary_rounds_never_use_the_exception(engine, op):
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    ordinary = replace(view, is_development=False)
    avail, _ = _availability(engine, ordinary)
    assert avail.status is RoundStatus.INSUFFICIENT
    assert svc.development_opening_exception(engine, view.id) is not None  # the real round


def test_production_never_uses_the_exception(engine, op, monkeypatch):
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    real = backend_db.BackendDatabaseSettings

    class Prod:
        def __init__(self, *a, **k):
            self._s = real(*a, **k)

        def __getattr__(self, name):
            return "production" if name == "environment" else getattr(self._s, name)

    monkeypatch.setattr(backend_db, "BackendDatabaseSettings", Prod)
    assert svc.development_opening_exception(engine, view.id) is None
    avail, _ = _availability(engine, view)
    assert avail.status is RoundStatus.INSUFFICIENT


def test_other_opening_checks_still_close_the_round(engine, op):
    """A recorded exception never rescues a report that fails anything but the league
    count (here: fewer than 15 eligible fixtures, simulated on the stored report)."""
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    backend = Backend(engine, show_development=True)
    current = svc.current_snapshot(engine, view.id)
    now = _now(engine)
    base = assess_round(current, now)
    bad = replace(base.report, checks={**base.report.checks, "min_eligible_fixtures": False})
    out = backend._with_exception(view, current, now, replace(base, report=bad))
    assert out.status is RoundStatus.INSUFFICIENT


def test_a_locked_or_closed_round_is_not_reopened(engine, op):
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    avail, _ = _availability(engine, replace(view, status="locked"))
    assert avail.status is RoundStatus.INSUFFICIENT


def test_rules_and_fingerprint_unchanged():
    assert A3_432_V1.opening.min_eligible_leagues == 3
    assert A3_432_V1.fingerprint() == A3_FP


def test_lucy_cannot_write_and_other_owners_see_nothing(engine, op, store):
    snap = _two_league(engine)
    view = _publish(engine, op, snap)
    p, other = lucy(engine), lucy(engine)
    drafts.save_draft(engine, p, view.id, valid_keys(snap), expected_version=0)
    theirs = tools(engine, other, store, include_development=True).portfolio_snapshot(view.code)
    assert theirs.data["draft"]["status"] == "empty"
    names = [n for n in dir(tools(engine, p, store)) if not n.startswith("_")]
    assert not [n for n in names if any(w in n for w in ("save", "confirm", "write", "apply"))]


@pytest.mark.parametrize("dev", [False, None])
def test_exception_lookup_is_none_for_non_development_records(engine, dev):
    view = SimpleNamespace(id=None, status="open", is_development=dev)
    backend = Backend(engine, show_development=True)
    avail = SimpleNamespace(status=RoundStatus.INSUFFICIENT, report=None)
    assert backend._with_exception(view, None, None, avail) is avail
