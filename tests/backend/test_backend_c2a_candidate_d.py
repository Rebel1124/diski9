"""CP9.5-C2a Candidate D on real PostgreSQL (disposable ``*_test`` database only).

* the derived 720 s abandonment boundary (deadline 600 + grace 120): 719 s never, 720 s
  reconciled, whether the reconciliation is triggered by an investigation reservation, a
  fact-check reservation or maintenance, and always at the run's **sealed** reservation;
* a healthy investigation is never abandoned by a fact-check and a second investigation
  cannot bypass the running-investigation limit;
* recognised legacy rows count at the historical 0.60 whatever triggers reconciliation;
  an R5-style sealed 0.60 stays 0.60; unknown reservation provenance fails closed and
  rolls the whole transaction back;
* the C2a exclusive final gate (U3) refuses any running row under the budget lock and
  never reconciles it.
"""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pg_helpers import make_user
from sqlalchemy import text

from diski9.backend.db import transaction
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.match_research import budget
from diski9.match_research.lifecycle import ResearchService
from diski9.research_providers import pricing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests import match_research_examples as X  # noqa: E402
from tests.backend.test_backend_match_research import ctx_for, research_input  # noqa: E402

CFG = budget.BudgetConfig()
EST, RESERVED = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
FEST, FRES = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
R5_PROVIDER = {
    "provider": "openai", "model": "gpt-6.2-sol", "reserved_usd": "0.600000",
    "reserved_estimated_usd": "0.480000", "safety_factor": "1.25",
    "pricing_version": "e8d3a6d993aa451e",
    "reserved_units": {"openai_input": 150_000, "openai_output": 6000,
                       "openai_web_search_call": 12},
}  # fmt: skip


def now():
    return datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def owner(engine):
    with transaction(engine) as conn:
        return str(make_user(conn))


def repo(engine, user):
    return PostgresResearchRepository(engine, user_id=user, db_role="diski9_research")


def reservation(kind, at, cfg=CFG, **kw):
    units = (
        pricing.INVESTIGATION_RESERVATION if kind == "research" else pricing.FACT_CHECK_RESERVATION
    )
    est, res = (EST, RESERVED) if kind == "research" else (FEST, FRES)
    return budget.Reservation(kind, res, est, at, cfg, pricing.PRICING_VERSION, "openai",
                              "gpt-6.2-sol", dict(units), **kw)  # fmt: skip


def reserved_run(engine, user, at, **kw):
    svc = ResearchService(repo(engine, user))
    ctx = ctx_for(X.baseline_a(), at - timedelta(minutes=1))
    return svc, svc.start_reserved(reservation=reservation("research", at, **kw), user_id=user,
                                   assistant="lucy", origin="button", context=ctx,
                                   research_input=research_input(ctx),
                                   provider={"provider": "openai", "model": "gpt-6.2-sol"},
                                   requested_at=at)  # fmt: skip


def unreserved_run(engine, user, at, provider):
    svc = ResearchService(repo(engine, user))
    ctx = ctx_for(X.baseline_a(), at - timedelta(minutes=1))
    return svc, svc.start(user_id=user, assistant="lucy", origin="voice", context=ctx,
                          research_input=research_input(ctx), provider=provider,
                          requested_at=at)  # fmt: skip


def lookup(engine, user, at, svc):
    lid = str(uuid.uuid4())
    r = repo(engine, user)
    r.reserve_lookup(lid, reservation("lookup", at), user_id=user, assistant="lucy",
                     reconcile=svc.seal_abandoned)  # fmt: skip
    r.settle_lookup(lid, budget.settle(pricing, FRES, FEST, operation="lookup", sent=False,
                                       usage=None, provider="openai", model="m", lookup_id=lid),
                    user_id=user, assistant="lucy", at=at)  # fmt: skip


def run_rows(engine, run_id):
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(
            "SELECT * FROM match_research.usage_ledger WHERE run_id = :r"), {"r": run_id})
            .mappings()]  # fmt: skip


def all_rows(engine, user):
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM match_research.usage_ledger "
                                 "WHERE user_id = :u"), {"u": user}).scalar_one()  # fmt: skip


def test_the_disposable_database_is_a_test_database(engine):
    with engine.connect() as conn:
        assert conn.execute(text("SELECT current_database()")).scalar_one().endswith("_test")


@pytest.mark.parametrize("trigger", ["investigation", "fact_check", "maintenance"])
def test_boundary_719_and_720_with_every_trigger(engine, owner, trigger):
    assert CFG.abandon_after_s == 720
    t0 = now() - timedelta(seconds=710)
    svc, run = reserved_run(engine, owner, t0)

    def fire(at):
        if trigger == "investigation":
            return reserved_run(engine, owner, at)
        if trigger == "fact_check":
            return lookup(engine, owner, at, svc)
        return repo(engine, owner).reconcile_abandoned(at, CFG, user_id=owner,
                                                       reconcile=svc.seal_abandoned)  # fmt: skip

    if trigger == "investigation":
        with pytest.raises(budget.BudgetRefused) as e:
            fire(t0 + timedelta(seconds=719))
        assert e.value.reason == "investigation_running"  # cannot bypass the limit
    else:
        fire(t0 + timedelta(seconds=719))
    assert repo(engine, owner).get(run.id).status == "running"
    assert run_rows(engine, run.id) == []
    fire(t0 + timedelta(seconds=720))
    done = repo(engine, owner).get(run.id)
    assert done.status == "failed" and done.record["failure"]["reason"] == "abandoned"
    (row,) = run_rows(engine, run.id)
    assert row["units"]["charge_basis"] == "abandoned" and row["cap_relevant_usd"] == RESERVED
    assert Decimal("0.775000") == RESERVED


@pytest.mark.parametrize("trigger", ["investigation", "fact_check"])
def test_legacy_row_reconciled_at_the_historical_reservation(engine, owner, trigger):
    t0 = now() - timedelta(seconds=800)
    svc, legacy = unreserved_run(engine, owner, t0, {"provider": "fake", "model": "scripted"})
    if trigger == "investigation":
        reserved_run(engine, owner, now())
    else:
        lookup(engine, owner, now(), svc)
    (row,) = run_rows(engine, legacy.id)
    assert row["cap_relevant_usd"] == Decimal("0.600000")  # never 0.775 or 0.15625


def test_r5_style_sealed_reservation_is_preserved(engine, owner):
    t0 = now() - timedelta(seconds=800)
    svc, r5 = unreserved_run(engine, owner, t0, dict(R5_PROVIDER))
    s = repo(engine, owner).usage_summary(now(), CFG, user_id=owner)
    assert s["open_investigation_reservations"]["usd"] == Decimal("0.600000")
    repo(engine, owner).reconcile_abandoned(now(), CFG, user_id=owner, reconcile=svc.seal_abandoned)
    (row,) = run_rows(engine, r5.id)
    assert (row["cap_relevant_usd"], row["estimated_usd"]) == (Decimal("0.600000"),
                                                               Decimal("0.480000"))  # fmt: skip
    assert svc.verify(r5.id) == []


@pytest.mark.parametrize("provider", [
    {"provider": "openai", "reserved_usd": "0.775000"},
    {**R5_PROVIDER, "reserved_usd": "NaN"},
    {"provider": "openai", "model": "gpt-6.2-sol"},
])  # fmt: skip
def test_unknown_provenance_refuses_and_rolls_back(engine, owner, provider):
    t0 = now() - timedelta(seconds=800)
    # a stale legacy row would be reconciled first; the unknown row must stop everything
    svc_l, legacy = unreserved_run(engine, owner, t0, {"provider": "fake"})
    svc, bad = unreserved_run(engine, owner, t0 + timedelta(seconds=1), provider)
    with pytest.raises(budget.ReservationUnknown):
        reserved_run(engine, owner, now())
    with pytest.raises(budget.ReservationUnknown):
        lookup(engine, owner, now(), svc)
    with pytest.raises(budget.ReservationUnknown):
        repo(engine, owner).usage_summary(now(), CFG, user_id=owner)
    r = repo(engine, owner)
    assert r.get(bad.id).status == "running" and r.get(legacy.id).status == "running"
    assert all_rows(engine, owner) == 0  # the whole transaction rolled back


@pytest.mark.parametrize("age", [30, 800])
def test_exclusive_gate_refuses_under_the_lock_and_never_reconciles(engine, owner, age):
    svc, old = unreserved_run(engine, owner, now() - timedelta(seconds=age), dict(R5_PROVIDER))
    with pytest.raises(budget.BudgetRefused) as e:
        reserved_run(engine, owner, now(), refuse_if_running=True)
    assert e.value.reason == "running_research_present"
    assert repo(engine, owner).get(old.id).status == "running"
    assert all_rows(engine, owner) == 0
    with engine.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM match_research.runs WHERE user_id = :u"),
                         {"u": owner}).scalar_one()  # fmt: skip
    assert n == 1  # no reservation row was inserted


def test_exclusive_gate_allows_when_nothing_is_running(engine, owner):
    _svc, run = reserved_run(engine, owner, now(), refuse_if_running=True)
    assert run.status == "running" and run.provider["reserved_usd"] == "0.775000"


# ============================================================ targeted corrections (C, D, A)
@pytest.mark.parametrize("bad", [
    {**R5_PROVIDER, "reserved_units": {"bogus_unit": 1}},
    {"provider": "mystery", "model": "m"},
    {"model": "scripted"},
])  # fmt: skip
@pytest.mark.parametrize("trigger", ["investigation", "fact_check", "maintenance"])
def test_mixed_age_refuses_and_rolls_back_whatever_the_trigger(engine, owner, trigger, bad):
    """A valid stale row (> 720 s) with a malformed younger row (< 720 s): the stale row is
    never finalised on its own, maintenance included (correction C)."""
    t0 = now() - timedelta(seconds=800)
    svc, stale = unreserved_run(engine, owner, t0, dict(R5_PROVIDER))
    _svc, young = unreserved_run(engine, owner, t0 + timedelta(seconds=500), bad)
    with pytest.raises(budget.ReservationUnknown):
        if trigger == "investigation":
            reserved_run(engine, owner, now())
        elif trigger == "fact_check":
            lookup(engine, owner, now(), svc)
        else:
            repo(engine, owner).reconcile_abandoned(now(), CFG, user_id=owner,
                                                    reconcile=svc.seal_abandoned)  # fmt: skip
    r = repo(engine, owner)
    assert r.get(stale.id).status == "running" and r.get(young.id).status == "running"
    assert all_rows(engine, owner) == 0


@pytest.mark.parametrize("db_role", ["diski9_research", None])
def test_running_record_gates_are_owner_scoped(engine, db_role):
    """Correction D: the running-record queries carry an explicit owner predicate, so the
    gates concern only the authenticated owner even on a connection that row-level
    security does not restrict (``db_role=None``: the test superuser, which bypasses RLS,
    standing in for a BYPASSRLS connection)."""
    from diski9.research_eval import c2a

    with transaction(engine) as conn:
        a, b = str(make_user(conn)), str(make_user(conn))
    # owner B: a stale running row and a malformed running row
    svc_b, b_stale = unreserved_run(engine, b, now() - timedelta(seconds=800), dict(R5_PROVIDER))
    unreserved_run(engine, b, now() - timedelta(seconds=10), {"provider": "mystery"})
    ra = PostgresResearchRepository(engine, user_id=a, db_role=db_role)
    assert c2a.running_research(ra, a) == []
    assert ra.reconcile_abandoned(now(), CFG, user_id=a, reconcile=svc_b.seal_abandoned) == []
    assert ra.usage_summary(now(), CFG, user_id=a)["open_investigation_reservations"]["count"] == 0
    svc_a = ResearchService(ra)
    ctx = ctx_for(X.baseline_a(), now() - timedelta(minutes=1))
    run = svc_a.start_reserved(reservation=reservation("research", now(), refuse_if_running=True),
                               user_id=a, assistant="lucy", origin="button", context=ctx,
                               research_input=research_input(ctx),
                               provider={"provider": "openai", "model": "gpt-6.2-sol"},
                               requested_at=now())  # fmt: skip
    assert run.status == "running"  # B's rows neither refused nor reconciled A's request
    assert repo(engine, b).get(b_stale.id).status == "running"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM match_research.usage_ledger "
                                 "WHERE user_id = :u"), {"u": b}).scalar_one() == 0  # fmt: skip


def test_running_research_refuses_a_repository_bound_to_another_owner(engine):
    from diski9.research_eval import c2a

    with transaction(engine) as conn:
        a, b = str(make_user(conn)), str(make_user(conn))
    with pytest.raises(c2a.C2aRefused):
        c2a.running_research(repo(engine, a), b)
    with pytest.raises(c2a.C2aRefused):
        c2a.programme_spend(repo(engine, a), b)


@pytest.mark.parametrize("provider", [{"model": "scripted"}, {"provider": "mystery"}, {}])
def test_rows_without_a_recognised_identity_fail_closed(engine, owner, provider):
    """Correction A: missing or unrecognised provider identity is never legacy."""
    svc, bad = unreserved_run(engine, owner, now() - timedelta(seconds=800), provider)
    with pytest.raises(budget.ReservationUnknown):
        repo(engine, owner).reconcile_abandoned(now(), CFG, user_id=owner,
                                                reconcile=svc.seal_abandoned)  # fmt: skip
    assert repo(engine, owner).get(bad.id).status == "running"
    assert all_rows(engine, owner) == 0


@pytest.mark.parametrize("db_role", ["diski9_research", None])
def test_daily_investigation_count_is_owner_scoped_deterministically(engine, db_role):
    """E2: self-contained. With a daily limit of one investigation, another owner's run
    today must neither count towards this owner's daily total nor refuse this owner's
    admission. Independent of test order and of any other data in the database: the other
    owner's run is created here, so removing the owner predicate always refuses."""
    with transaction(engine) as conn:
        a, b = str(make_user(conn)), str(make_user(conn))
    one_a_day = budget.BudgetConfig(daily_investigations=1)
    svc_b, _ = unreserved_run(engine, b, now() - timedelta(seconds=30),
                              {"provider": "fake", "model": "scripted"})  # fmt: skip
    ra = PostgresResearchRepository(engine, user_id=a, db_role=db_role)
    probe = reservation("research", now(), one_a_day)
    with ra._tx() as conn:  # direct assertion of the owner-scoped budget count
        state = ra._budget_state(conn, probe)
    assert state.investigations_today == 0 and state.running_investigations == 0
    svc_a = ResearchService(ra)
    ctx = ctx_for(X.baseline_a(), now() - timedelta(minutes=1))
    run = svc_a.start_reserved(reservation=reservation("research", now(), one_a_day),
                               user_id=a, assistant="lucy", origin="button", context=ctx,
                               research_input=research_input(ctx),
                               provider={"provider": "openai", "model": "gpt-6.2-sol"},
                               requested_at=now())  # fmt: skip
    assert run.status == "running"  # admitted: B's run did not consume A's daily limit
    with ra._tx() as conn:
        assert ra._budget_state(conn, probe).investigations_today == 1  # only A's own run
