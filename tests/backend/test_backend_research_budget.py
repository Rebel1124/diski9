"""Phase 9 CP9.5-B: the migration-free research budget on real PostgreSQL.

* atomic per-owner reservations under the advisory lock (concurrent investigations and
  fact-checks never exceed one running investigation or the monthly ceiling);
* finalisation and settlement exactly once (concurrent finishers, late completion vs
  abandoned-run reconciliation, duplicate fact-check settlement);
* abandoned-run reconciliation without provider calls, not before 720 s (Candidate D:
  deadline 600 + grace 120), charged each run's sealed reservation;
* daily limits counting failed requests; month and day boundaries; row-level security;
* everything as the research worker role (``diski9_research``), no new grants.
"""

from __future__ import annotations

import sys
import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pg_helpers import make_user
from sqlalchemy import text

from diski9.backend.db import transaction
from diski9.backend.repositories.match_research import PostgresResearchRepository, record_usage
from diski9.match_research import budget
from diski9.match_research.lifecycle import LifecycleError, ResearchService
from diski9.match_research.provider import FakeProvider, ProviderFailure
from diski9.research_providers import pricing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests import match_research_examples as X  # noqa: E402
from tests.backend.test_backend_match_research import ctx_for, research_input, shifted  # noqa: E402

CFG = budget.BudgetConfig()
EST, RESERVED = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
FEST, FRES = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)


def now():
    return datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def owner(engine):
    with transaction(engine) as conn:
        return str(make_user(conn))


def repo(engine, user):
    return PostgresResearchRepository(engine, user_id=user, db_role="diski9_research")


def reservation(kind="research", at=None, cfg=CFG):
    if kind == "research":
        return budget.Reservation("research", RESERVED, EST, at or now(), cfg,
                                  pricing.PRICING_VERSION, "openai", "gpt-6.2-sol",
                                  dict(pricing.INVESTIGATION_RESERVATION))  # fmt: skip
    return budget.Reservation(
        "lookup",
        FRES,
        FEST,
        at or now(),
        cfg,
        pricing.PRICING_VERSION,
        "openai",
        "gpt-6.2-sol",
        dict(pricing.FACT_CHECK_RESERVATION),
    )


def reserve_run(engine, user, at=None, cfg=CFG):
    at = at or now()
    svc = ResearchService(repo(engine, user))
    ctx = ctx_for(X.baseline_a(), at - timedelta(minutes=1))
    return svc, svc.start_reserved(reservation=reservation(at=at, cfg=cfg), user_id=user,
                                   assistant="lucy", origin="button", context=ctx,
                                   research_input=research_input(ctx),
                                   provider={"provider": "openai", "model": "gpt-6.2-sol"},
                                   requested_at=at)  # fmt: skip


def settle(usage=None, sent=True, op="research", lookup_id=None, r=RESERVED, e=EST):
    return budget.settle(pricing, r, e, operation=op, sent=sent, usage=usage, provider="openai",
                         model="gpt-6.2-sol", lookup_id=lookup_id)  # fmt: skip


def ledger(engine, user):
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(
            "SELECT * FROM match_research.usage_ledger WHERE user_id = :u ORDER BY id"),
            {"u": user}).mappings()]  # fmt: skip


def in_threads(n, fn):
    barrier = threading.Barrier(n)
    results = [None] * n

    def body(i):
        barrier.wait()
        try:
            results[i] = ("ok", fn(i))
        except Exception as exc:  # noqa: BLE001
            results[i] = ("err", exc)

    ts = [threading.Thread(target=body, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)
    return results


# ============================================================ atomic reservations
def test_concurrent_investigations_reserve_atomically_one_per_owner(engine, owner):
    res = in_threads(5, lambda i: reserve_run(engine, owner)[1].id)
    ok = [r for r in res if r[0] == "ok"]
    refused = [r[1] for r in res if r[0] == "err"]
    assert len(ok) == 1
    assert all(isinstance(e, budget.BudgetRefused) and e.reason == "investigation_running"
               for e in refused)  # fmt: skip
    with engine.connect() as conn:
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM match_research.runs WHERE user_id = :u "
                    "AND status = 'running'"
                ),
                {"u": owner},
            ).scalar()
            == 1
        )


def test_concurrent_mixed_reservations_never_pass_the_ceiling(engine, owner):
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal("1.30"), max_inflight_fact_checks=20)
    with transaction(engine) as conn:
        record_usage(conn, user_id=owner, assistant="lucy", run_id=None, operation="lookup",
                     provider="openai", model="m", units={"kind": "other"},
                     estimated_usd=Decimal("0.2"), safety_factor=Decimal("1.25"),
                     cap_relevant_usd=Decimal("0.25"), at=now())  # fmt: skip

    def go(i):
        if i == 0:
            return reserve_run(engine, owner, cfg=cfg)[1].id
        lid = str(uuid.uuid4())
        repo(engine, owner).reserve_lookup(lid, reservation("lookup", cfg=cfg), user_id=owner,
                                           assistant="lucy", reconcile=None)  # fmt: skip
        return lid

    res = in_threads(7, go)
    s = repo(engine, owner).usage_summary(now(), cfg, user_id=owner)
    assert s["committed_usd"] <= cfg.monthly_ceiling_usd
    refused = [r[1].reason for r in res if r[0] == "err"]
    assert refused and set(refused) == {"budget"}


def test_no_provider_call_without_committed_reservation(engine, owner):
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal("0.10"))
    with pytest.raises(budget.BudgetRefused):
        reserve_run(engine, owner, cfg=cfg)
    assert ledger(engine, owner) == []
    with engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM match_research.runs WHERE user_id = :u"), {"u": owner}
            ).scalar()
            == 0
        )


# ============================================================ exactly-once settlement
def test_concurrent_finalisation_settles_exactly_once(engine, owner):
    svc, run = reserve_run(engine, owner)
    out = shifted(X.ex1_confirmed_injury(), run.context.as_of)
    result = FakeProvider(out).research(None)
    at = run.requested_at + timedelta(seconds=60)
    res = in_threads(
        4,
        lambda i: svc.complete(
            run.id, result, completed_at=at, settlement=settle({"openai_input": 1000})
        ),
    )
    assert sum(r[0] == "ok" for r in res) == 1
    assert all(isinstance(r[1], LifecycleError) for r in res if r[0] == "err")
    rows = [r for r in ledger(engine, owner) if r["run_id"] is not None]
    assert len(rows) == 1 and str(rows[0]["run_id"]) == run.id
    assert svc.verify(run.id) == []


def test_late_completion_versus_abandonment_finalises_once(engine, owner):
    t0 = now() - timedelta(seconds=800)  # past the 720 s threshold
    svc, run = reserve_run(engine, owner, at=t0)
    late = FakeProvider(shifted(X.ex1_confirmed_injury(), run.context.as_of)).research(None)

    def go(i):
        if i == 0:
            return repo(engine, owner).reconcile_abandoned(
                now(), CFG, user_id=owner, reconcile=svc.seal_abandoned
            )
        return svc.complete(
            run.id, late, completed_at=now(), settlement=settle({"openai_input": 1000})
        )

    in_threads(2, go)
    final = svc.repo.get(run.id)
    rows = [r for r in ledger(engine, owner) if r["run_id"] is not None]
    assert len(rows) == 1 and final.status in ("failed", "succeeded")
    basis = rows[0]["units"]["charge_basis"]
    assert (final.status, basis) in (("failed", "abandoned"), ("succeeded", "reported"))
    assert svc.verify(run.id) == []


def test_abandonment_threshold_is_not_premature(engine, owner):
    assert CFG.abandon_after_s == 720  # Candidate D: deadline 600 + grace 120
    t0 = now() - timedelta(seconds=710)
    svc, run = reserve_run(engine, owner, at=t0)
    r = repo(engine, owner)
    assert (
        r.reconcile_abandoned(
            t0 + timedelta(seconds=719),
            CFG,
            user_id=owner,
            reconcile=svc.seal_abandoned,
        )
        == []
    )
    assert r.reconcile_abandoned(
        t0 + timedelta(seconds=720),
        CFG,
        user_id=owner,
        reconcile=svc.seal_abandoned,
    ) == [run.id]
    done = r.get(run.id)
    assert done.status == "failed" and done.record["failure"]["reason"] == "abandoned"
    (row,) = ledger(engine, owner)
    assert row["cap_relevant_usd"] == RESERVED and row["units"]["charge_basis"] == "abandoned"
    # the next reservation also reconciles automatically (and may now proceed)
    reserve_run(engine, owner)


def test_fact_check_settlement_is_idempotent_and_reservation_bound(engine, owner):
    r = repo(engine, owner)
    lid = str(uuid.uuid4())
    r.reserve_lookup(lid, reservation("lookup"), user_id=owner, assistant="lucy", reconcile=None)
    with pytest.raises(LifecycleError):  # the same logical identifier twice
        r.reserve_lookup(lid, reservation("lookup"), user_id=owner, assistant="lucy",
                         reconcile=None)  # fmt: skip
    st = settle({"openai_input": 1000}, op="lookup", lookup_id=lid, r=FRES, e=FEST)
    res = in_threads(4, lambda i: repo(engine, owner).settle_lookup(
        lid, st, user_id=owner, assistant="lucy", at=now()))  # fmt: skip
    assert sorted(x[1] for x in res) == [False, False, False, True]
    kinds = [x["units"]["kind"] for x in ledger(engine, owner)]
    assert kinds == ["reservation", "settlement"]
    with pytest.raises(LifecycleError):
        r.settle_lookup(str(uuid.uuid4()), st, user_id=owner, assistant="lucy", at=now())
    s = r.usage_summary(now(), CFG, user_id=owner)
    assert s["fact_check_precharges"]["count"] == 1
    assert s["settled_estimated_provider_usd"] == Decimal("0.002000")


def test_inflight_fact_check_limit(engine, owner):
    r = repo(engine, owner)
    r.reserve_lookup(str(uuid.uuid4()), reservation("lookup"), user_id=owner, assistant="lucy",
                     reconcile=None)  # fmt: skip
    with pytest.raises(budget.BudgetRefused) as e:
        r.reserve_lookup(str(uuid.uuid4()), reservation("lookup"), user_id=owner,
                         assistant="lucy", reconcile=None)  # fmt: skip
    assert e.value.reason == "fact_check_running"
    later = reservation("lookup", at=now() + timedelta(seconds=CFG.fact_check_inflight_s + 1))
    r.reserve_lookup(str(uuid.uuid4()), later, user_id=owner, assistant="lucy", reconcile=None)


# ============================================================ limits and periods
def test_daily_limit_counts_failed_and_abandoned_requests(engine, owner):
    cfg = budget.BudgetConfig(daily_investigations=2)
    for _ in range(2):
        svc, run = reserve_run(engine, owner, cfg=cfg)
        svc.fail(run.id, ProviderFailure("request", "connection_error"),
                 completed_at=now() + timedelta(seconds=1), settlement=settle(None))  # fmt: skip
    with pytest.raises(budget.BudgetRefused) as e:
        reserve_run(engine, owner, cfg=cfg)
    assert e.value.reason == "daily_limit"


def test_month_boundary_keeps_open_reservations_and_dates_settlement(engine, owner):
    late = datetime(2026, 11, 30, 21, 59, tzinfo=UTC)  # 23:59 SAST
    svc, run = reserve_run(engine, owner, at=late)
    r = repo(engine, owner)
    dec = late + timedelta(minutes=2)
    s = r.usage_summary(dec, CFG, user_id=owner)
    assert s["month_start"].month == 12 and s["open_investigation_reservations"]["count"] == 1
    assert s["committed_usd"] == RESERVED
    out = FakeProvider(shifted(X.ex1_confirmed_injury(), run.context.as_of)).research(None)
    svc.complete(run.id, out, completed_at=dec, settlement=settle({"openai_input": 10_000}))
    assert r.usage_summary(dec, CFG, user_id=owner)["settled_estimated_provider_usd"] == (
        Decimal("0.020000"))  # fmt: skip
    assert r.usage_summary(late, CFG, user_id=owner)["buffered_cap_relevant_usd"] == 0
    (row,) = ledger(engine, owner)
    assert row["at"] == dec


def test_row_level_security_isolates_budgets(engine, owner):
    with transaction(engine) as conn:
        other = str(make_user(conn))
    reserve_run(engine, owner)
    reserve_run(engine, other)  # the other owner's running investigation does not count
    lid = str(uuid.uuid4())
    repo(engine, owner).reserve_lookup(lid, reservation("lookup"), user_id=owner,
                                       assistant="lucy", reconcile=None)  # fmt: skip
    st = settle(None, op="lookup", lookup_id=lid, r=FRES, e=FEST)
    with pytest.raises(LifecycleError):  # another owner cannot see or settle it
        repo(engine, other).settle_lookup(lid, st, user_id=other, assistant="lucy", at=now())
    with pytest.raises(LifecycleError):
        repo(engine, other).reserve_lookup("x", reservation("lookup"), user_id=owner,
                                           assistant="lucy", reconcile=None)  # fmt: skip
    s = repo(engine, other).usage_summary(now(), CFG, user_id=other)
    assert s["fact_check_precharges"]["count"] == 0
    assert s["open_investigation_reservations"]["count"] == 1


def test_legacy_running_rows_count_at_the_historical_reservation(engine, owner):
    """U4: a running row with no reservation metadata (before CP9.5-B) is a recognised
    legacy investigation at the historical 0.60, never the current Candidate D 0.775."""
    from tests.backend.test_backend_match_research import Services  # noqa: PLC0415

    legacy = Services("postgres", engine, owner).start()  # a pre-CP9.5-B running row
    assert "reserved_usd" not in legacy.provider
    with pytest.raises(budget.BudgetRefused) as e:
        reserve_run(engine, owner)
    assert e.value.reason == "investigation_running"
    s = repo(engine, owner).usage_summary(now(), CFG, user_id=owner)
    assert s["open_investigation_reservations"]["usd"] == Decimal("0.60")
    assert budget.LEGACY_INVESTIGATION_RESERVED_USD == Decimal("0.60") != RESERVED
