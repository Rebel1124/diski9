"""Phase 9 CP9.2-C: the match_research PostgreSQL store.

* the research lifecycle contract, run against both the in-memory and PostgreSQL
  repositories;
* schema objects, grants, browser-role lockout, effective row-level security;
* database-enforced lifecycle, record consistency, revision chain and decision rules;
* concurrency (duplicate starts, completion races, revision forks, decisions, reveals,
  rollback);
* retention, the restricted purge function and the operator command;
* migration upgrade, downgrade, and downgrade refusal with research data.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pg_helpers import make_user
from sqlalchemy import create_engine, pool, text
from sqlalchemy.exc import DBAPIError

from diski9.backend.db import migrate, transaction
from diski9.backend.repositories.match_research import (
    PostgresResearchRepository,
    purge_expired,
    record_usage,
)
from diski9.match_research import sealing
from diski9.match_research.contracts import ResearchContext
from diski9.match_research.lifecycle import InMemoryRepository, LifecycleError, ResearchService
from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
from diski9.match_research.provider import FakeProvider, ProviderFailure

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import match_research_examples as X  # noqa: E402
from tests.test_match_research_states import b_effect, market, striker  # noqa: E402

PROV = {"provider": "fake", "model": "fake-model", "settings": {"reasoning": "default"}}


# ----------------------------------------------------------------------- helpers
def now():
    return datetime.now(UTC).replace(microsecond=0)


def ctx_for(baseline, as_of):
    kickoff = as_of + timedelta(days=1)
    fixture = int(uuid.uuid4().int % 10**9)
    if baseline.stamp:  # CP9.5-D: a stamp must name the research context's own fixture
        parts = baseline.stamp.split("|")
        parts[1] = str(fixture)
        baseline = dataclasses.replace(baseline, stamp="|".join(parts))
    return ResearchContext(fixture, "Harbour City", "Ridgeway Rovers", kickoff, as_of, baseline)


def research_input(ctx):
    fix = FixtureRef(ctx.fixture_id, 39, "League", ctx.home_team, ctx.away_team, ctx.kickoff_at)
    return build_research_input(fix, ctx.baseline, ctx.as_of, freshness=Freshness(None, None))


def shifted(raw, as_of):
    """Move a worked example's source and retrieval dates to sit just before ``as_of``."""
    data = json.loads(json.dumps(raw))
    for e in data["evidence"]:
        for s in e["sources"]:
            s["retrieved_at"] = (as_of - timedelta(minutes=5)).isoformat()
            if s["published_at"]:
                s["published_at"] = (as_of - timedelta(hours=2)).isoformat()
        if e.get("event_date"):
            e["event_date"] = (as_of - timedelta(days=1)).date().isoformat()
    return data


class Services:
    """Worker (diski9_research) and web (diski9_app) services for one user."""

    def __init__(self, kind, engine=None, user=None):
        self.kind, self.engine, self.user = kind, engine, str(user or uuid.uuid4())
        if kind == "memory":
            self.worker = self.web = ResearchService(InMemoryRepository())
        else:
            self.worker = ResearchService(
                PostgresResearchRepository(engine, user_id=self.user, db_role="diski9_research")
            )
            self.web = ResearchService(
                PostgresResearchRepository(engine, user_id=self.user, db_role="diski9_app")
            )

    def start(self, baseline=None, as_of=None):
        as_of = as_of or now()
        ctx = ctx_for(baseline or X.baseline_a(), as_of)
        return self.worker.start(
            user_id=self.user,
            assistant="lucy",
            origin="voice",
            context=ctx,
            research_input=research_input(ctx),
            provider=PROV,
            requested_at=as_of,
        )

    def finished(self, output_fn, baseline=None):
        as_of = now()
        run = self.start(baseline, as_of)
        out = shifted(output_fn(), as_of)
        return self.worker.execute(
            run.id, FakeProvider(out), completed_at=as_of + timedelta(seconds=30)
        )


@pytest.fixture(params=["memory", "postgres"])
def svc(request):
    if request.param == "memory":
        return Services("memory")
    engine = request.getfixturevalue("engine")
    with transaction(engine) as conn:
        uid = make_user(conn)
    return Services("postgres", engine, uid)


def owner_count(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


# ============================================================ lifecycle contract
def test_contract_success_sealed_verified_and_reloaded(svc):
    run = svc.finished(X.ex1_confirmed_injury)
    assert run.status == "succeeded" and run.actionable and run.sealed
    reloaded = svc.web.repo.get(run.id)
    assert reloaded.record == run.record and reloaded.record_hash == run.record_hash
    assert sealing.digest(reloaded.record) == reloaded.record_hash
    assert svc.web.verify(run.id) == []
    assert svc.web.current_proposal(run.id).proposal == run.outcome.proposal


def test_researched_fixtures_lists_completed_research_since(svc):
    """CP9.6 Stage 2 (C): This Week's Matches reads completed research with one light
    query (no records loaded), only the owner's, only since the given time."""
    ok = svc.finished(X.ex1_confirmed_injury)
    since = ok.completed_at - timedelta(minutes=1)
    got = svc.web.repo.researched_fixtures(svc.user, "lucy", since)
    assert list(got) == [ok.context.fixture_id] and got[ok.context.fixture_id] == ok.completed_at
    later = ok.completed_at + timedelta(seconds=1)
    assert svc.web.repo.researched_fixtures(svc.user, "lucy", later) == {}
    assert svc.web.repo.researched_fixtures(svc.user, "jenkins", since) == {}
    assert svc.web.repo.researched_fixtures(str(uuid.uuid4()), "lucy", since) == {}


def test_contract_rejected_failed_cancelled(svc):
    rej = svc.finished(lambda: X.ex1_confirmed_injury(-0.60, magnitude_basis="m"))
    assert rej.status == "rejected" and rej.sealed and not rej.actionable
    assert rej.record["proposal"] is None and rej.record["rejected_proposal_diagnostic"]
    run = svc.start()
    failed = svc.worker.execute(
        run.id,
        FakeProvider(failure=ProviderFailure("searching", "timeout")),
        completed_at=now() + timedelta(seconds=5),
    )
    assert failed.status == "failed" and failed.record["findings"] == []
    run2 = svc.start()
    cancelled = svc.worker.cancel(run2.id, completed_at=now() + timedelta(seconds=5))
    assert cancelled.status == "cancelled" and svc.web.verify(run2.id) == []
    for r in (rej, failed, cancelled):
        assert not svc.web.market_comparison_allowed(r.id)


def test_contract_repeated_completion_refused(svc):
    run = svc.finished(X.ex1_confirmed_injury)
    with pytest.raises(LifecycleError):
        svc.worker.cancel(run.id, completed_at=now() + timedelta(minutes=1))
    assert svc.web.repo.get(run.id).status == "succeeded"


@pytest.mark.parametrize("state", ["A", "B"])
def test_contract_market_reveal_after_seal(svc, state):
    if state == "A":
        run = svc.finished(X.ex1_confirmed_injury)
    else:
        run = svc.finished(
            lambda: X.proposal(
                "B",
                [X.category("squad", home=-0.15, effects=[b_effect(-0.15, "undercompensated")])],
                [striker()],
            ),
            market(1.65),
        )
    assert run.actionable and svc.web.market_comparison_allowed(run.id)
    with pytest.raises(LifecycleError):
        svc.web.reveal_market(run.id, at=run.completed_at - timedelta(seconds=1))
    revealed = svc.web.reveal_market(run.id, at=run.completed_at + timedelta(seconds=1))
    assert revealed.record_hash == run.record_hash and revealed.record == run.record
    with pytest.raises(LifecycleError):
        svc.web.reveal_market(run.id, at=run.completed_at + timedelta(seconds=2))


def test_contract_state_c_never_compared(svc):
    run = svc.finished(X.ex7_no_baseline, X.baseline_c())
    assert run.status == "succeeded" and not run.actionable
    with pytest.raises(LifecycleError):
        svc.web.reveal_market(run.id, at=run.completed_at + timedelta(seconds=1))


def test_contract_revisions_decisions_and_post_reveal_labelling(svc):
    run = svc.finished(X.ex1_confirmed_injury)
    svc.web.reveal_market(run.id, at=run.completed_at + timedelta(seconds=1))
    t = run.completed_at + timedelta(minutes=5)
    raw = shifted(X.ex1_confirmed_injury(-0.20), run.context.as_of)
    rev = svc.web.propose_revision(
        run.id, raw, reason="after comparison", proposed_by_kind="user", proposed_by=svc.user, at=t
    )
    assert rev.revised_after_reveal and rev.previous_hash == run.record_hash
    with pytest.raises(LifecycleError):
        svc.web.decide_revision(
            run.id, 1, user_id=str(uuid.uuid4()), decision="approved", at=t + timedelta(minutes=1)
        )
    svc.web.decide_revision(
        run.id, 1, user_id=svc.user, decision="approved", at=t + timedelta(minutes=1)
    )
    with pytest.raises(LifecycleError):
        svc.web.decide_revision(
            run.id, 1, user_id=svc.user, decision="declined", at=t + timedelta(minutes=2)
        )
    cur = svc.web.current_proposal(run.id)
    assert cur.source == "revision" and cur.revised_after_reveal
    stored = svc.web.repo.get(run.id)
    assert stored.record == run.record and svc.web.verify(run.id) == []


# ============================================================ schema and security
def test_schema_objects_exist(engine):
    with engine.connect() as conn:
        tables = set(
            conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema='match_research'"
                )
            ).scalars()
        )
        idx = set(
            conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname='match_research'")
            ).scalars()
        )
        trig = set(
            conn.execute(
                text(
                    "SELECT tgname FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
                    "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='match_research' "
                    "AND NOT t.tgisinternal"
                )
            ).scalars()
        )
        rls = dict(
            conn.execute(
                text(
                    "SELECT relname, relrowsecurity FROM pg_class c JOIN pg_namespace n "
                    "ON n.oid=c.relnamespace WHERE n.nspname='match_research' AND relkind='r'"
                )
            ).all()
        )
        policies = set(
            conn.execute(
                text("SELECT policyname FROM pg_policies WHERE schemaname='match_research'")
            ).scalars()
        )
    # app_0014 (CP9.5-F4) adds the collaborative judgement tables;
    # app_0015 (CP9.6-F) adds the owner's weekly conversation history;
    # app_0016 (CP9.7 Stage 2c+) adds Your View applications and the current proposal
    assert tables == {"runs", "revisions", "usage_ledger", "judgement_threads",
                      "judgement_rounds", "conversation_turns", "your_view_applications",
                      "your_view_proposals"}  # fmt: skip
    assert {
        "uq_runs_one_running",
        "ix_runs_user",
        "ix_runs_fixture",
        "ix_runs_created",
        "ix_ledger_user",
        "ix_ledger_at",
        "ix_ledger_run",
    } <= idx
    assert {
        "runs_guard",
        "revisions_guard",
        "ledger_guard",
        "runs_no_truncate",
        "revisions_no_truncate",
        "ledger_no_truncate",
    } <= trig
    assert rls == {"runs": True, "revisions": True, "usage_ledger": True,
                   "judgement_threads": True, "judgement_rounds": True,
                   "conversation_turns": True, "your_view_applications": True,
                   "your_view_proposals": True}  # fmt: skip
    assert {
        "diski9_app_own_runs",
        "diski9_research_own_runs",
        "diski9_app_own_revisions",
        "diski9_research_own_ledger",
    } <= policies


def _as(engine, role, user, sql, **params):
    with engine.connect() as conn, conn.begin():
        conn.execute(text(f'SET LOCAL ROLE "{role}"'))
        if user:
            conn.execute(
                text("SELECT set_config('match_research.user_id', :u, true)"), {"u": str(user)}
            )
        return conn.execute(text(sql), params).all()


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_browser_roles_cannot_reach_the_schema(engine, role):
    with pytest.raises(DBAPIError, match="permission denied"):
        _as(engine, role, None, "SELECT count(*) FROM match_research.runs")
    with pytest.raises(DBAPIError, match="permission denied"):
        _as(engine, role, None, "SELECT match_research.purge_expired(false)")


@pytest.mark.parametrize(
    ("role", "sql"),
    [
        (
            "diski9_app",
            "INSERT INTO match_research.usage_ledger (user_id, assistant, operation, "
            "provider, model, units, estimated_usd, safety_factor, cap_relevant_usd, basis) "
            "VALUES (:u, 'lucy', 'research', 'p', 'm', '{}', 0, 1, 0, 'estimated')",
        ),
        ("diski9_app", "UPDATE match_research.runs SET record_hash = NULL WHERE user_id = :u"),
        (
            "diski9_research",
            "UPDATE match_research.runs SET revealed_at = now() WHERE user_id = :u",
        ),
        (
            "diski9_research",
            "UPDATE match_research.revisions SET decision = 'approved' WHERE run_id IS NULL",
        ),
        ("diski9_app", "DELETE FROM match_research.runs WHERE user_id = :u"),
        ("diski9_research", "DELETE FROM match_research.runs WHERE user_id = :u"),
        ("diski9_research", "DELETE FROM match_research.usage_ledger WHERE user_id = :u"),
        ("diski9_app", "SELECT * FROM match_research.purge_expired(false)"),
        ("diski9_research", "SELECT * FROM match_research.purge_expired(true)"),
        ("diski9_app", "SELECT match_research.run_last_activity(NULL)"),
    ],
)
def test_runtime_roles_have_only_their_privileges(engine, role, sql):
    u = uuid.uuid4()
    with pytest.raises(DBAPIError, match="permission denied"):
        _as(engine, role, u, sql, u=str(u))


def test_rls_is_effective_for_both_runtime_roles(engine):
    with transaction(engine) as conn:
        a, b = make_user(conn), make_user(conn)
    sa = Services("postgres", engine, a)
    run = sa.finished(X.ex1_confirmed_injury)
    for role in ("diski9_app", "diski9_research"):
        assert (
            _as(
                engine, role, a, "SELECT count(*) FROM match_research.runs WHERE id = :i", i=run.id
            )[0][0]
            == 1
        )
        assert (
            _as(
                engine, role, b, "SELECT count(*) FROM match_research.runs WHERE id = :i", i=run.id
            )[0][0]
            == 0
        )
        assert _as(engine, role, None, "SELECT count(*) FROM match_research.runs")[0][0] == 0
        assert (
            _as(
                engine,
                role,
                b,
                "SELECT count(*) FROM match_research.revisions r WHERE r.run_id = :i",
                i=run.id,
            )[0][0]
            == 0
        )
    # an UPDATE aimed at another user's row silently matches nothing under RLS
    assert (
        _as(
            engine,
            "diski9_app",
            b,
            "UPDATE match_research.runs SET revealed_at = now() WHERE id = :i RETURNING id",
            i=run.id,
        )
        == []
    )
    sb = Services("postgres", engine, b)
    with pytest.raises(LifecycleError):
        sb.web.repo.get(run.id)  # invisible: reads as unknown
    with pytest.raises(LifecycleError):
        sb.web.decide_revision(run.id, 1, user_id=str(b), decision="approved", at=now())
    with pytest.raises(LifecycleError):  # a repository cannot store a run for another user
        sb.worker.repo.insert(sa.worker.repo.get(run.id))


def test_cross_user_revision_insert_rejected_by_rls(engine):
    with transaction(engine) as conn:
        a, b = make_user(conn), make_user(conn)
    run = Services("postgres", engine, a).finished(X.ex1_confirmed_injury)
    with pytest.raises(DBAPIError):
        _as(
            engine,
            "diski9_app",
            b,
            "INSERT INTO match_research.revisions (run_id, seq, content, "
            "previous_hash, revision_hash, revised_after_reveal, created_at) VALUES (:r, 1, "
            "CAST(:c AS jsonb), :p, :h, false, now())",
            r=run.id,
            c=json.dumps({"run_id": run.id, "seq": 1, "revised_after_reveal": False}),
            p=run.record_hash,
            h="f" * 64,
        )


# ====================================================== database-enforced rules
def _owner(engine, sql, **params):
    with transaction(engine) as conn:
        return conn.execute(text(sql), params)


def test_terminal_records_are_immutable_even_for_the_owner(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    run = Services("postgres", engine, uid).finished(X.ex1_confirmed_injury)
    for sql in (
        'UPDATE match_research.runs SET record = record || \'{"summary": "x"}\' WHERE id = :i',
        "UPDATE match_research.runs SET status = 'rejected' WHERE id = :i",
        "UPDATE match_research.runs SET research_input = '{}' WHERE id = :i",
        "UPDATE match_research.runs SET revealed_at = now(), fixture_id = 1 WHERE id = :i",
        "DELETE FROM match_research.runs WHERE id = :i",
    ):
        with pytest.raises(DBAPIError):
            _owner(engine, sql, i=run.id)
    with pytest.raises(DBAPIError, match="TRUNCATE"):
        _owner(engine, "TRUNCATE match_research.usage_ledger")


def test_record_and_relational_columns_cannot_contradict(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    run = s.start()
    done = s.worker.execute(
        run.id,
        FakeProvider(shifted(X.ex1_confirmed_injury(), run.context.as_of)),
        completed_at=now() + timedelta(seconds=3),
    )
    other = s.start()
    bad = dict(done.record, run_id=other.id, status="rejected")
    with pytest.raises(DBAPIError):
        _owner(
            engine,
            "UPDATE match_research.runs SET status = 'succeeded', outcome_kind = "
            "'proposal_accepted', record = CAST(:r AS jsonb), record_hash = :h, "
            "completed_at = now() WHERE id = :i",
            r=json.dumps(bad),
            h="a" * 64,
            i=other.id,
        )
    numbers = dict(
        done.record, run_id=other.id, status="rejected", outcome_kind="proposal_rejected"
    )
    with pytest.raises(DBAPIError):  # rejected records never carry a proposal
        _owner(
            engine,
            "UPDATE match_research.runs SET status = 'rejected', outcome_kind = "
            "'proposal_rejected', record = CAST(:r AS jsonb), record_hash = :h, "
            "completed_at = now() WHERE id = :i",
            r=json.dumps(numbers),
            h="a" * 64,
            i=other.id,
        )


def test_reveal_rules_enforced_in_the_database(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    rej = s.finished(lambda: X.ex1_confirmed_injury(-0.60, magnitude_basis="m"))
    c = s.finished(X.ex7_no_baseline, X.baseline_c())
    running = s.start()
    for run_id in (rej.id, c.id, running.id):
        with pytest.raises(DBAPIError):
            _owner(
                engine,
                "UPDATE match_research.runs SET revealed_at = now() + interval '1 hour' "
                "WHERE id = :i",
                i=run_id,
            )


def test_revision_chain_rules_enforced_in_the_database(engine):
    with transaction(engine) as conn:
        uid, other = make_user(conn), make_user(conn)
    s = Services("postgres", engine, uid)
    run = s.finished(X.ex1_confirmed_injury)
    rej = s.finished(lambda: X.ex1_confirmed_injury(-0.60, magnitude_basis="m"))

    def insert(run_id, seq, prev, after=False):
        content = {"run_id": run_id, "seq": seq, "revised_after_reveal": after}
        _owner(
            engine,
            "INSERT INTO match_research.revisions (run_id, seq, content, previous_hash, "
            "revision_hash, revised_after_reveal, created_at) VALUES (:r, :s, CAST(:c AS jsonb), "
            ":p, :h, :a, now())",
            r=run_id,
            s=seq,
            c=json.dumps(content),
            p=prev,
            h=uuid.uuid4().hex * 2,
            a=after,
        )

    for args in (
        (run.id, 1, "0" * 64),
        (run.id, 2, run.record_hash),
        (rej.id, 1, rej.record_hash),
        (run.id, 1, run.record_hash, True),
    ):
        with pytest.raises(DBAPIError):
            insert(*args)
    insert(run.id, 1, run.record_hash)  # valid
    with pytest.raises(DBAPIError):  # decision by someone other than the run's owner
        _owner(
            engine,
            "UPDATE match_research.revisions SET decision='approved', decided_by=:o, "
            "decided_at=now() WHERE run_id=:r",
            o=other,
            r=run.id,
        )
    _owner(
        engine,
        "UPDATE match_research.revisions SET decision='approved', decided_by=:o, "
        "decided_at=now() WHERE run_id=:r",
        o=uid,
        r=run.id,
    )
    with pytest.raises(DBAPIError):
        _owner(
            engine,
            "UPDATE match_research.revisions SET decision='declined' WHERE run_id=:r",
            r=run.id,
        )


def test_out_of_band_tampering_is_detected_by_verification(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    run = s.finished(X.ex1_confirmed_injury)
    with transaction(engine) as conn:  # a privileged maintenance user bypasses the triggers
        conn.execute(text("ALTER TABLE match_research.runs DISABLE TRIGGER runs_guard"))
        conn.execute(
            text(
                "UPDATE match_research.runs SET record = jsonb_set(record, "
                "'{summary}', '\"tampered\"') WHERE id = :i"
            ),
            {"i": run.id},
        )
        conn.execute(text("ALTER TABLE match_research.runs ENABLE TRIGGER runs_guard"))
    assert "run record does not match its seal" in s.web.verify(run.id)


def test_usage_ledger_is_insert_only(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    from decimal import Decimal

    with transaction(engine) as conn:
        conn.execute(text("SET LOCAL ROLE diski9_research"))
        conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"), {"u": str(uid)})
        record_usage(
            conn,
            user_id=uid,
            assistant="lucy",
            run_id=None,
            operation="research",
            provider="fake",
            model="m",
            units={"searches": 3},
            estimated_usd=Decimal("0.21"),
            safety_factor=Decimal("1.25"),
            cap_relevant_usd=Decimal("0.2625"),
        )
    with pytest.raises(DBAPIError):
        _owner(
            engine,
            "UPDATE match_research.usage_ledger SET estimated_usd = 0 WHERE user_id = :u",
            u=uid,
        )
    with pytest.raises(DBAPIError):
        _owner(engine, "DELETE FROM match_research.usage_ledger WHERE user_id = :u", u=uid)


# ================================================================== concurrency
def _parallel(*fns):
    results, barrier = [None] * len(fns), threading.Barrier(len(fns))

    def run(i, fn):
        barrier.wait()
        try:
            results[i] = ("ok", fn())
        except Exception as exc:  # noqa: BLE001 - recorded for the assertion
            results[i] = ("err", exc)

    threads = [threading.Thread(target=run, args=(i, f)) for i, f in enumerate(fns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return results


def test_concurrent_duplicate_starts(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    as_of = now()
    ctx = ctx_for(X.baseline_a(), as_of)
    inp = research_input(ctx)

    def start():
        return s.worker.start(
            user_id=s.user,
            assistant="lucy",
            origin="text",
            context=ctx,
            research_input=inp,
            provider=PROV,
            requested_at=as_of,
        )

    results = _parallel(start, start, start)
    assert sum(r[0] == "ok" for r in results) == 1
    assert (
        owner_count(
            engine,
            "SELECT count(*) FROM match_research.runs WHERE user_id = :u AND fixture_id = :f",
            u=uid,
            f=ctx.fixture_id,
        )
        == 1
    )


def test_concurrent_completion_and_cancellation(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    for _ in range(3):
        run = s.start()
        out = shifted(X.ex1_confirmed_injury(), run.context.as_of)
        results = _parallel(
            lambda r=run, o=out: s.worker.execute(r.id, FakeProvider(o), completed_at=now()),
            lambda r=run: s.worker.cancel(r.id, completed_at=now()),
        )
        assert sum(x[0] == "ok" for x in results) == 1
        final = s.web.repo.get(run.id)
        assert final.status in ("succeeded", "cancelled") and s.web.verify(run.id) == []


def test_concurrent_revisions_cannot_fork_the_chain(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    run = s.finished(X.ex1_confirmed_injury)
    t = run.completed_at + timedelta(minutes=1)

    def revise(value):
        raw = shifted(X.ex1_confirmed_injury(value), run.context.as_of)
        return s.web.propose_revision(
            run.id, raw, reason="r", proposed_by_kind="user", proposed_by=s.user, at=t
        )

    results = _parallel(lambda: revise(-0.20), lambda: revise(-0.10), lambda: revise(-0.05))
    assert sum(r[0] == "ok" for r in results) == 1
    stored = s.web.repo.get(run.id)
    assert len(stored.revisions) == 1 and s.web.verify(run.id) == []


def test_concurrent_decisions_and_reveals(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    run = s.finished(X.ex1_confirmed_injury)
    t = run.completed_at + timedelta(minutes=1)
    results = _parallel(
        *[lambda i=i: s.web.reveal_market(run.id, at=t + timedelta(seconds=i)) for i in range(3)]
    )
    assert sum(r[0] == "ok" for r in results) == 1
    raw = shifted(X.ex1_confirmed_injury(-0.20), run.context.as_of)
    s.web.propose_revision(
        run.id,
        raw,
        reason="r",
        proposed_by_kind="user",
        proposed_by=s.user,
        at=t + timedelta(minutes=1),
    )
    results = _parallel(
        lambda: s.web.decide_revision(
            run.id, 1, user_id=s.user, decision="approved", at=t + timedelta(minutes=2)
        ),
        lambda: s.web.decide_revision(
            run.id, 1, user_id=s.user, decision="declined", at=t + timedelta(minutes=2)
        ),
    )
    assert sum(r[0] == "ok" for r in results) == 1
    assert s.web.repo.get(run.id).revisions[0].decision in ("approved", "declined")


def test_failed_update_rolls_back_entirely(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    s = Services("postgres", engine, uid)
    run = s.finished(X.ex1_confirmed_injury)
    t = run.completed_at + timedelta(minutes=1)
    raw = shifted(X.ex1_confirmed_injury(-0.20), run.context.as_of)
    s.web.propose_revision(
        run.id, raw, reason="r", proposed_by_kind="user", proposed_by=s.user, at=t
    )
    current = s.web.repo.get(run.id)
    import dataclasses

    current.revisions[0] = dataclasses.replace(
        current.revisions[0], decision="approved", decided_by=s.user, decided_at=t
    )
    bad = dataclasses.replace(
        current.revisions[0],
        seq=2,
        previous_hash="0" * 64,
        revision_hash="1" * 64,
        decision=None,
        decided_by=None,
        decided_at=None,
        content=dict(current.revisions[0].content, seq=2),
    )
    current.revisions.append(bad)
    with pytest.raises(LifecycleError):
        s.web.repo.update(current)
    after = s.web.repo.get(run.id)
    assert after.revisions[0].decision is None and len(after.revisions) == 1


# ============================================================ retention and purge
def _old_run(engine, uid, created, status="cancelled"):
    rid = str(uuid.uuid4())
    as_of = created
    rec = {
        "run_id": rid,
        "user_id": str(uid),
        "assistant": "lucy",
        "origin": "text",
        "fixture_id": 1,
        "status": status,
        "outcome_kind": "research_failed",
        "input_fingerprint": "e" * 64,
        "methodology_version": "m" * 16,
        "policy_version": "p" * 16,
        "baseline": {"state": "A"},
        "proposal": None,
        "findings": [],
    }
    with transaction(engine) as conn:
        conn.execute(
            text(
                "INSERT INTO match_research.runs (id, user_id, assistant, origin, fixture_id, "
                "kickoff_at, as_of, baseline_state, baseline, research_input, input_fingerprint, "
                "methodology_version, policy_version, provider, requested_at, created_at) VALUES "
                "(:id, :u, 'lucy', 'text', 1, :k, :a, 'A', '{\"state\": \"A\"}', '{}', :fp, :mv, :pv, "
                "'{}', :a, :c)"
            ),
            {
                "id": rid,
                "u": uid,
                "k": as_of + timedelta(days=1),
                "a": as_of,
                "c": created,
                "fp": "e" * 64,
                "mv": "m" * 16,
                "pv": "p" * 16,
            },
        )
        conn.execute(
            text(
                "UPDATE match_research.runs SET status = :s, outcome_kind = 'research_failed', "
                "record = CAST(:r AS jsonb), record_hash = :h, completed_at = :c WHERE id = :id"
            ),
            {"s": status, "r": json.dumps(rec), "h": "d" * 64, "c": created, "id": rid},
        )
    return rid


def _ledger(engine, uid, at, run_id=None):
    with transaction(engine) as conn:
        conn.execute(
            text(
                "INSERT INTO match_research.usage_ledger (at, user_id, assistant, run_id, operation, "
                "provider, model, units, estimated_usd, safety_factor, cap_relevant_usd, basis) VALUES "
                "(:at, :u, 'lucy', :r, 'research', 'p', 'm', '{}', 0.1, 1.25, 0.125, 'estimated')"
            ),
            {"at": at, "u": uid, "r": run_id},
        )


def test_retention_and_purge(engine):
    with transaction(engine) as conn:
        uid = make_user(conn)
    t = now()
    expired = _old_run(engine, uid, t - timedelta(days=13 * 31 + 2))
    boundary_kept = _old_run(engine, uid, t - timedelta(days=13 * 30 - 5))  # under 13 months
    chain_kept = _old_run(engine, uid, t - timedelta(days=500))
    _ledger(engine, uid, t - timedelta(days=500), expired)
    _ledger(engine, uid, t - timedelta(days=20), chain_kept)  # recent activity keeps the chain
    _ledger(engine, uid, t - timedelta(days=500))  # orphan, expired
    _ledger(engine, uid, t - timedelta(days=5))  # orphan, retained
    # runtime roles cannot purge; the owner cannot delete retained rows directly
    with pytest.raises(DBAPIError, match="permission denied"):
        _as(engine, "diski9_research", uid, "SELECT * FROM match_research.purge_expired(true)")
    with pytest.raises(DBAPIError, match="retention"):
        _owner(engine, "DELETE FROM match_research.runs WHERE id = :i", i=chain_kept)
    with transaction(engine) as conn:
        dry = purge_expired(conn)
    assert dry["executed"] is False and dry["runs"] >= 1 and dry["ledger"] >= 2
    assert (
        owner_count(engine, "SELECT count(*) FROM match_research.runs WHERE id = :i", i=expired)
        == 1
    )  # dry run deletes nothing
    # an aborted purge transaction removes nothing
    with pytest.raises(RuntimeError), transaction(engine) as conn:
        purge_expired(conn, execute=True)
        raise RuntimeError("abort")
    assert (
        owner_count(engine, "SELECT count(*) FROM match_research.runs WHERE id = :i", i=expired)
        == 1
    )
    with transaction(engine) as conn:
        done = purge_expired(conn, execute=True)
    assert done["executed"] is True and done == dict(dry, executed=True)
    left = set(
        map(
            str,
            (
                owner_count(
                    engine,
                    "SELECT array_agg(id) FROM match_research.runs WHERE user_id = :u",
                    u=uid,
                )
                or []
            ),
        )
    )
    assert expired not in left and {boundary_kept, chain_kept} <= left
    assert (
        owner_count(
            engine, "SELECT count(*) FROM match_research.usage_ledger WHERE user_id = :u", u=uid
        )
        == 2
    )


def test_operator_purge_command(engine, pg_url, monkeypatch, capsys):
    from diski9 import cli

    monkeypatch.setenv("DISKI9_APP_DATABASE_URL", pg_url)
    monkeypatch.setenv("DISKI9_APP_ENVIRONMENT", "test")
    assert cli.main(["research-purge"]) == 0
    assert "dry run; nothing deleted" in capsys.readouterr().out
    monkeypatch.setenv("DISKI9_APP_ENVIRONMENT", "production")
    monkeypatch.delenv("DISKI9_APP_DATABASE_URL")
    assert cli.main(["research-purge", "--execute"]) == 2
    assert "not authorised in production" in capsys.readouterr().err


# ==================================================================== migration
def test_upgrade_from_app_0012_and_downgrade_rules(fresh_url):
    migrate.upgrade(fresh_url, "app_0012")
    eng = create_engine(fresh_url, poolclass=pool.NullPool)
    with eng.begin() as conn:
        uid = make_user(conn)
        assert conn.execute(text("SELECT to_regnamespace('match_research')")).scalar() is None
    migrate.upgrade(fresh_url, "app_0013")
    assert migrate.current(fresh_url) == "app_0013"
    with eng.connect() as conn:
        assert (
            conn.execute(text("SELECT count(*) FROM app.users WHERE id = :u"), {"u": uid}).scalar()
            == 1
        )
    # no research data: downgrade removes the schema, upgrade recreates it
    migrate.downgrade(fresh_url, "app_0012")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT to_regnamespace('match_research')")).scalar() is None
    migrate.upgrade(fresh_url, "app_0013")
    # with research data: refused, nothing removed
    _ledger(eng, uid, now())
    with pytest.raises(DBAPIError, match="downgrade refused"):
        migrate.downgrade(fresh_url, "app_0012")
    assert migrate.current(fresh_url) == "app_0013"
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM match_research.usage_ledger")).scalar() == 1
    eng.dispose()


# ============================================ C2a reliability (P9-C2A-RELIABILITY)
def _with_invalid_extra_item():
    raw = X.ex1_confirmed_injury()
    for i in (2, 3, 4):  # uncited copies; the last one has lost its sources
        raw["evidence"].append(json.loads(json.dumps(raw["evidence"][0])) | {"id": f"e{i}"})
    raw["evidence"][-1]["sources"] = []
    return raw


def test_recovered_and_invalid_runs_seal_and_reload_intact(svc):
    run = svc.finished(_with_invalid_extra_item)
    assert run.status == "succeeded" and run.actionable
    assert run.record["recovery"]["status"] == "recovered"
    reloaded = svc.web.repo.get(run.id)
    assert reloaded.record == run.record and sealing.digest(reloaded.record) == run.record_hash
    assert svc.web.verify(run.id) == []
    bad = svc.finished(lambda: {**X.ex1_confirmed_injury(), "categories": []})
    assert bad.status == "failed" and bad.record["outcome_kind"] == "output_invalid"
    dg = svc.web.repo.get(bad.id).record["invalid_output_diagnostic"]
    assert dg["actionable"] is False and set(dg["output"]) == {"sha256", "bytes"}
    assert svc.web.verify(bad.id) == []
