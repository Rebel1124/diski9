"""CP9.7 Stage 4B (owner, 14 Dec 2026): the explicit, development-only two-league
exception at round publication, on real PostgreSQL (disposable test database only).

Only the league-count check can be waived, only for a development round, only when
asked for, never in production; the configuration, its fingerprint and every other
opening check are unchanged, and the exception is recorded on the round."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from pg_helpers import unique
from sqlalchemy import select
from svc_helpers import principal, weekend_config

import diski9.backend.db as backend_db
from diski9.backend.db import db_now, transaction
from diski9.backend.db.schema import audit_log, round_snapshots, round_status_history
from diski9.backend.devdata import DEV_LEAGUES, dev_snapshot
from diski9.backend.services import rounds as svc
from diski9.backend.services.common import PublicationRefused
from diski9.challenge.config import A3_432_V1, get_config
from diski9.challenge.structured import make_outcome


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def _snap(engine, *, fixtures=20, leagues=2):
    with transaction(engine) as conn:
        now = db_now(conn)
    code = unique("dev-2l")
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
    fx = tuple(replace(f, league_id=lg[f.fixture_id]) for f in snap.fixtures)
    return replace(snap, outcomes=outs, fixtures=fx)


def _draft(engine, op, snap):
    return svc.create_round(engine, op, code=snap.round_id, window_start=snap.window[0],
                            window_end=snap.window[1], development=True)  # fmt: skip


def _history(engine, rid):
    with transaction(engine) as conn:
        hist = conn.execute(
            select(round_status_history.c.to_status, round_status_history.c.reason)
            .where(round_status_history.c.round_id == rid)
            .order_by(round_status_history.c.id)
        ).all()
        audit = conn.execute(
            select(audit_log.c.action, audit_log.c.after)
            .where(audit_log.c.target_id == str(rid))
            .order_by(audit_log.c.id)
        ).all()
    return hist, audit


def _after(a):
    return a if isinstance(a, dict) else json.loads(a or "{}")


# ------------------------------------------------------------------ positive
def test_explicit_development_exception_opens_a_two_league_round_and_is_recorded(engine, op):
    snap = _snap(engine)
    assert snap.opening_report(weekend_config(engine)).eligible_leagues == 2
    rv = _draft(engine, op, snap)
    out = svc.publish_round(engine, op, rv.id, snap, source="development",
                            development_two_leagues=True)  # fmt: skip
    assert out.status == "open" and out.fingerprint == snap.fingerprint
    hist, audit = _history(engine, rv.id)
    assert hist[-1].to_status == "open"
    assert svc.DEVELOPMENT_TWO_LEAGUE_EXCEPTION in hist[-1].reason
    pub = [_after(a.after) for a in audit if a.action == "round.publish"][-1]
    assert pub["opening_exception"] == svc.DEVELOPMENT_TWO_LEAGUE_EXCEPTION
    assert pub["eligible_leagues"] == 2 and pub["ordinary_min_eligible_leagues"] == 3
    # the stored opening report still says the ordinary league rule is not met
    with transaction(engine) as conn:
        feas = conn.execute(
            select(round_snapshots.c.feasibility).where(round_snapshots.c.round_id == rv.id)
        ).scalar_one()
    feas = _after(feas)
    assert feas["report"]["checks"]["min_eligible_leagues"] is False
    assert feas["report"]["opens"] is False


# ------------------------------------------------------------------ negative
def test_default_minimum_stays_three_leagues(engine, op):
    snap = _snap(engine)
    rv = _draft(engine, op, snap)
    with pytest.raises(PublicationRefused) as exc:
        svc.publish_round(engine, op, rv.id, snap, source="development")
    assert exc.value.details["report"]["checks"]["min_eligible_leagues"] is False
    assert svc.get_round(engine, rv.id).status == "draft"


def test_one_league_is_refused_even_with_the_exception(engine, op):
    snap = _snap(engine, leagues=1)
    rv = _draft(engine, op, snap)
    with pytest.raises(PublicationRefused):
        svc.publish_round(engine, op, rv.id, snap, source="development",
                          development_two_leagues=True)  # fmt: skip
    assert svc.get_round(engine, rv.id).status == "draft"


def test_other_opening_checks_still_apply_with_the_exception(engine, op):
    snap = _snap(engine, fixtures=14)  # fewer than 15 eligible fixtures
    rv = _draft(engine, op, snap)
    with pytest.raises(PublicationRefused) as exc:
        svc.publish_round(engine, op, rv.id, snap, source="development",
                          development_two_leagues=True)  # fmt: skip
    assert exc.value.details["report"]["checks"]["min_eligible_fixtures"] is False
    assert svc.get_round(engine, rv.id).status == "draft"


def test_production_refuses_the_exception(engine, op, monkeypatch):
    real = backend_db.BackendDatabaseSettings

    class Prod:
        def __init__(self, *a, **k):
            self._s = real(*a, **k)

        def __getattr__(self, name):
            return "production" if name == "environment" else getattr(self._s, name)

    snap = _snap(engine)
    rv = _draft(engine, op, snap)
    monkeypatch.setattr(backend_db, "BackendDatabaseSettings", Prod)
    with pytest.raises(PublicationRefused) as exc:
        svc.publish_round(engine, op, rv.id, snap, source="development",
                          development_two_leagues=True)  # fmt: skip
    assert "production" in exc.value.message
    assert svc.get_round(engine, rv.id).status == "draft"


def test_configuration_and_fingerprint_unchanged(engine, op):
    before = A3_432_V1.fingerprint()
    snap = _snap(engine)
    rv = _draft(engine, op, snap)
    svc.publish_round(engine, op, rv.id, snap, source="development",
                      development_two_leagues=True)  # fmt: skip
    cfg = get_config(weekend_config(engine).version)
    assert cfg.opening.min_eligible_leagues == 3 and cfg.opening.min_eligible_fixtures == 15
    assert A3_432_V1.fingerprint() == before


def test_an_unpublished_development_draft_can_be_published_later_keeping_its_history(engine, op):
    """The Mac draft case: a development draft whose first publication was refused is
    published afterwards; nothing is overwritten and the refusal stays in its record."""
    snap = _snap(engine)
    rv = _draft(engine, op, snap)
    with pytest.raises(PublicationRefused):
        svc.publish_round(engine, op, rv.id, snap, source="development")
    hist_before, audit_before = _history(engine, rv.id)
    out = svc.publish_round(engine, op, rv.id, snap, source="development",
                            development_two_leagues=True)  # fmt: skip
    assert out.id == rv.id and out.status == "open"
    hist_after, audit_after = _history(engine, rv.id)
    assert hist_after[: len(hist_before)] == hist_before  # history only grows
    assert audit_after[: len(audit_before)] == audit_before
    with pytest.raises(PublicationRefused):  # a published snapshot never changes
        svc.publish_round(engine, op, rv.id, snap, source="development",
                          development_two_leagues=True)  # fmt: skip
