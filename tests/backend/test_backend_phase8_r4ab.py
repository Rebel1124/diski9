"""Phase 8 R4-A on real PostgreSQL (record §15.29): the participation state of a
rolling-entry round comes from its latest edition - open, paused because prices are
being updated, or paused because too few eligible selections remain - and a
historical round never consults edition availability. Home renders both cards for a
real round, and the unified list labels a universe fixture without offers."""

from __future__ import annotations

import dataclasses
from datetime import timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from rolling_helpers import now_of, publish_rolling, reprice
from svc_helpers import principal, publish_dev

from diski9.app.challenge import home, pages
from diski9.backend.services import editions
from diski9.backend.services import rounds as svc

SAST = ZoneInfo("Africa/Johannesburg")


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def _local(dt, fmt="%a %d %b, %H:%M"):
    return dt.astimezone(SAST).strftime(fmt)


def _service(engine, round_id):
    # like persist.Backend: the round with its latest edition (read on each call), and
    # the round's immutable extras (cutoff minutes, published universe)
    def published():
        return svc.get_round(engine, round_id), svc.current_snapshot(engine, round_id)

    backend = SimpleNamespace(
        published=published,
        error=False,
        engine=engine,
        show_development=True,
        refresh=lambda: None,
        round_extras=lambda v: (15, svc.published_snapshot(engine, v.id)),
    )
    now = now_of(engine)
    return SimpleNamespace(backend=backend, now=lambda: now, data=None,
                           round_view=lambda: published()[0],
                           outcomes_for=lambda snap, keys: [])  # fmt: skip


def _status(engine, round_id, **kw):
    return home.challenge_status(_service(engine, round_id), _local, championship=False, **kw)


def _edition(engine, view, snap, **kw):
    editions.publish_edition(engine, svc.SYSTEM, view.id, reprice(snap, now_of(engine), **kw),
                             source="development")  # fmt: skip


def test_rolling_round_open_then_stale_then_recovered(engine, op):
    view, snap, close = publish_rolling(engine, op, seed=4401)
    st = _status(engine, view.id)
    assert st.state == home.OPEN and st.rolling and st.target == view.deadline_at
    av = editions.round_availability(engine, view.id)
    assert st.available == av.usable_fixtures and av.pause_reason is None
    # every price observed seven hours ago: paused, and fresh prices would suffice
    _edition(engine, view, snap, observed=now_of(engine) - timedelta(hours=7))
    av = editions.round_availability(engine, view.id)
    assert av.status == "paused" and av.pause_reason == "stale"
    st = _status(engine, view.id)
    assert st.state == home.STALE and st.message == home.MSG_STALE
    assert home.builder_list_shown(st)  # the draft stays visible while paused
    _edition(engine, view, snap)  # a fresh sweep restores participation
    assert _status(engine, view.id).state == home.OPEN


def test_rolling_round_with_too_few_eligible_selections(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4402)
    keep = {f.fixture_id for f in snap.fixtures[:5]}  # five fixtures cannot fill nine picks
    _edition(engine, view, snap, drop=[f.fixture_id for f in snap.fixtures if f.fixture_id
                                       not in keep])  # fmt: skip
    av = editions.round_availability(engine, view.id)
    assert av.pause_reason == "insufficient"
    st = _status(engine, view.id)
    assert st.state == home.INSUFFICIENT and st.message == home.MSG_INSUFFICIENT
    # submitted participants see their own state first
    assert _status(engine, view.id, submitted=True).state == home.SUBMITTED


def test_historical_round_never_uses_edition_availability(engine, op):
    v, _ = publish_dev(engine, op, deadline_in=timedelta(hours=2), seed=4403)
    called = []
    st = _status(engine, v.id, availability_fn=lambda b, rv: called.append(1))
    assert st.state == home.OPEN and not st.rolling and called == []


def test_home_and_unified_list_for_a_real_rolling_round(engine, op):
    def unpriced(snap):  # one universe fixture without any offer at publication
        gone = snap.fixtures[-1].fixture_id
        return dataclasses.replace(snap, outcomes=tuple(o for o in snap.outcomes
                                                        if o.fixture_id != gone))  # fmt: skip

    view, snap, _ = publish_rolling(engine, op, seed=4404, transform=unpriced)
    service = _service(engine, view.id)
    st = home.challenge_status(service, _local, championship=False)
    tree = home.portfolio_home(service, _local, st, 12)
    text = str(tree)
    assert "Learn & Research" in text and "Apply & Compete" in text and "pb-countdown" in text
    current = svc.published_snapshot(engine, view.id)
    cards, count = pages.fixture_list(service, current, [], {}, _local, False, 99,
                                      **pages.list_context(service, current))  # fmt: skip
    assert "Not currently eligible" in str(cards)  # membership frozen, eligibility not
