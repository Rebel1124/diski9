"""Phase 8 CP7.1 on real PostgreSQL: computer opponents through the ordinary
services. Identities (idempotent provisioning, no sign-in, impersonation refused,
reserved-name conflicts reported without touching humans); the runner (all twenty
through draft, review and confirmation; reruns and concurrent runners never duplicate
or replace; one failure never stops the others); timing windows; deterministic
retries (reproduction on an unchanged pool, regeneration only when the pool changes,
held after an unexpected refusal); the committed intent/outcome audit across
interruptions; Official and stream refusals; the reconciler step reporting failures
through ``job_runs``; and the competition lifecycle (bot-only and mixed rounds,
settlement, refunds, reopening, scores, championships, achievements, F5 counts) in an
isolated database. Development rounds and the disposable cluster only."""

from __future__ import annotations

import dataclasses
import threading
from datetime import timedelta
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from champ_helpers import drop, isolated_engine, operator, owner, set_required
from pg_helpers import make_round, make_user, unique
from rolling_helpers import confirm as confirm_human
from rolling_helpers import keys_excluding, now_of, publish_rolling, reprice, save
from svc_helpers import principal, wait_until

from diski9.backend import dev_championship as dc
from diski9.backend.auth.provider import SupabaseAuthProvider
from diski9.backend.db import transaction
from diski9.backend.devdata import dev_snapshot
from diski9.backend.jobs import reconciler
from diski9.backend.services import achievements, editions, leaderboards
from diski9.backend.services import computer_opponents as co
from diski9.backend.services import corrections as corr
from diski9.backend.services import entries as es
from diski9.backend.services import results as rs
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as st
from diski9.backend.services.common import PersistenceFailed, ServiceError
from diski9.backend.settlement_scenarios import apply_scenario
from diski9.challenge import opponents as eng


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def q(engine, sql, **params):
    with transaction(engine) as conn:
        return conn.execute(sa.text(sql), params).all()


def inside(engine, round_id, offset=timedelta(minutes=1)):
    """A moment inside the round's computer-entry window (the development-only
    override decides the window; every entry rule still uses the database clock)."""
    r = q(engine, "SELECT published_at, deadline_at, window_start_at FROM app.rounds "
                  "WHERE id = :r", r=round_id)[0]  # fmt: skip
    w = co.entry_window(r.published_at, r.deadline_at, r.window_start_at)
    assert w.viable, w
    return w.start + offset


def rolling_round(engine, op):
    view, snap, _ = publish_rolling(engine, op, close_in=timedelta(days=2))
    return view, snap


def entries_of(engine, round_id):
    return q(engine, """
        SELECT ui.subject AS key, e.version, s.id AS sub, s.submitted_at, s.idempotency_key,
               s.inputs_hash
          FROM app.entries e JOIN app.submissions s ON s.id = e.current_submission_id
          JOIN app.user_identities ui ON ui.user_id = e.user_id AND ui.provider = 'computer'
         WHERE e.round_id = :r ORDER BY ui.subject""", r=round_id)  # fmt: skip


def audits(engine, round_id, key=None):
    sql = ("SELECT id, action, after FROM app.audit_log WHERE target_type = 'computer_entry' "
           "AND target_id LIKE :t ORDER BY id")  # fmt: skip
    return q(engine, sql, t=f"{round_id}:{key or '%'}")


def by_key(report):
    return {r.key: r for r in report.results}


# ------------------------------------------------------------------ identities
def test_provisioning_is_idempotent_and_accounts_cannot_sign_in(engine):
    co.ensure_opponents(engine)
    again = co.ensure_opponents(engine)
    assert again.existing == 20 and again.created == () and again.conflicts == ()
    rows = q(engine, """
        SELECT ui.subject, p.username, p.anonymous_alias, p.privacy_mode, u.status,
               (SELECT count(*) FROM app.user_identities x WHERE x.user_id = u.id) AS ids,
               (SELECT count(*) FROM app.user_private x WHERE x.user_id = u.id) AS private,
               (SELECT count(*) FROM app.user_roles x WHERE x.user_id = u.id) AS roles,
               (SELECT count(*) FROM app.app_sessions x WHERE x.user_id = u.id) AS sessions,
               (SELECT count(*) FROM app.entitlement_grants x WHERE x.user_id = u.id) AS grants
          FROM app.user_identities ui JOIN app.users u ON u.id = ui.user_id
          JOIN app.profiles p ON p.user_id = u.id
         WHERE ui.provider = 'computer' ORDER BY ui.subject""")  # fmt: skip
    assert [r.subject for r in rows] == [o.key for o in eng.REGISTRY]
    for r, o in zip(rows, eng.REGISTRY, strict=True):
        assert (r.username, r.anonymous_alias, r.privacy_mode, r.status) == (
            o.username, o.alias, "public", "active")  # fmt: skip
        assert (r.ids, r.private, r.roles, r.sessions, r.grants) == (1, 0, 0, 0, 0)
    # the only sign-in provider maps its own identities; it never issues "computer" ones
    assert SupabaseAuthProvider.name == "supabase" != eng.IDENTITY_PROVIDER
    created = q(engine, "SELECT count(*) AS n FROM app.audit_log "
                        "WHERE action = 'computer_opponents.created'")[0].n  # fmt: skip
    assert created >= 1


def test_a_reserved_name_conflict_is_reported_and_the_human_is_untouched(engine, monkeypatch):
    name = unique("Clash")[:20]
    with transaction(engine) as conn:
        human = make_user(conn, name)
    before = q(engine, "SELECT username, updated_at FROM app.profiles WHERE user_id = :u",
               u=human)  # fmt: skip
    extra = dataclasses.replace(eng.REGISTRY[0], key="opp21", display_name=name, username=name)
    monkeypatch.setattr(eng, "REGISTRY", (*eng.REGISTRY, extra))
    monkeypatch.setattr(eng, "BY_KEY", {**eng.BY_KEY, "opp21": extra})
    rep = co.ensure_opponents(engine)
    assert rep.conflicts == (("opp21", name),) and rep.created == ()
    assert q(engine, "SELECT username, updated_at FROM app.profiles WHERE user_id = :u",
             u=human) == before  # fmt: skip
    assert not q(engine, "SELECT 1 FROM app.user_identities WHERE subject = 'opp21'")


def test_the_principal_acts_only_for_computer_opponents(engine):
    co.ensure_opponents(engine)
    human = principal(engine)
    with pytest.raises(co.OpponentsRefused):
        co.computer_principal(engine, human.user_id)
    with transaction(engine) as conn:  # a computer identity outside the registry
        stray = make_user(conn)
        conn.execute(sa.text("INSERT INTO app.user_identities (user_id, provider, subject) "
                             "VALUES (:u, 'computer', :s)"), {"u": stray, "s": unique("x")})  # fmt: skip
    with pytest.raises(co.OpponentsRefused):
        co.computer_principal(engine, stray)
    with transaction(engine) as conn:
        uid = co.opponent_accounts(conn)["opp01"]
    p = co.computer_principal(engine, uid)
    assert p.user_id == uid and p.extra["opponent"] == "opp01" and not p.roles


# ------------------------------------------------------------------ the runner
def test_runner_enters_all_twenty_through_the_ordinary_services(engine, op):
    view, snap = rolling_round(engine, op)
    human = principal(engine)
    d = save(engine, human, view, keys_excluding(snap))
    confirm_human(engine, human, view, d)
    rep = co.enter_round(engine, view.id, at=inside(engine, view.id))
    assert rep.reason is None and rep.count("confirmed") == 20 and not rep.failed
    rows = entries_of(engine, view.id)
    assert [r.key for r in rows] == [o.key for o in eng.REGISTRY]
    for r in rows:
        assert r.idempotency_key == f"cpu:{view.id}:{r.key}" and r.version == 1
    sels = q(engine, """SELECT s.id, count(*) AS n, count(DISTINCT x.fixture_id) AS f
                          FROM app.submissions s JOIN app.submission_selections x
                            ON x.submission_id = s.id
                         WHERE s.round_id = :r GROUP BY s.id""", r=view.id)  # fmt: skip
    assert len(sels) == 21 and all(s.n == 9 and s.f == 9 for s in sels)
    counts = co.participation_counts(engine, view.id)
    assert (counts.humans, counts.computers) == (1, 20)
    with transaction(engine) as conn:
        assert co.human_entry_user_ids(conn, view.id) == {human.user_id}
    # every attempt: one committed intent and one correlated outcome, with provenance
    log = audits(engine, view.id)
    intents = {a.after["attempt"]: a for a in log if a.action == co.INTENT}
    outcomes = [a for a in log if a.action == co.OUTCOME]
    assert len(intents) == len(outcomes) == 20
    for o in outcomes:
        i = intents[o.after["attempt"]]
        assert o.after["intent_id"] == i.id and o.after["outcome"] == "confirmed"
        assert i.after["strategy_version"] == "opponents-v1"
        assert i.after["fingerprint"] == rep.fingerprint and len(i.after["selections"]) == 9
        assert o.after["submission_id"]
    # submission views use the market fallback (no Your View)
    kinds = q(engine, """SELECT DISTINCT v.view_kind FROM app.submission_views v
                           JOIN app.submissions s ON s.id = v.submission_id
                           JOIN app.user_identities ui ON ui.user_id = s.user_id
                          WHERE s.round_id = :r AND ui.provider = 'computer'""",
              r=view.id)  # fmt: skip
    assert {k.view_kind for k in kinds} <= {"fallback", "market"}


def test_reruns_and_concurrent_runners_never_duplicate_or_replace(engine, op):
    view, _ = rolling_round(engine, op)
    at = inside(engine, view.id)
    reports, errors = [], []

    def run():
        try:
            reports.append(co.enter_round(engine, view.id, at=at))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    co.enter_round(engine, view.id, at=at)  # settle anything a race left for a later tick
    before = entries_of(engine, view.id)
    assert len(before) == 20 and all(r.version == 1 for r in before)
    subs = q(engine, "SELECT user_id, count(*) AS n FROM app.submissions WHERE round_id = :r "
                     "GROUP BY user_id", r=view.id)  # fmt: skip
    assert all(s.n == 1 for s in subs)  # one irrevocable submission each
    n_audit = len(audits(engine, view.id))
    again = co.enter_round(engine, view.id, at=at)
    assert again.count("already_entered") == 20 and again.count("confirmed") == 0
    assert entries_of(engine, view.id) == before  # confirmed portfolios unchanged
    assert len(audits(engine, view.id)) == n_audit  # nothing attempted


def test_the_window_is_enforced_and_the_override_is_development_only(engine, op):
    view, _ = rolling_round(engine, op)
    r = q(engine, "SELECT published_at, deadline_at, window_start_at FROM app.rounds "
                  "WHERE id = :r", r=view.id)[0]  # fmt: skip
    w = co.entry_window(r.published_at, r.deadline_at, r.window_start_at)
    early = co.enter_round(engine, view.id, at=w.start - timedelta(seconds=1))
    late = co.enter_round(engine, view.id, at=w.end)
    assert "scheduled for" in early.reason and "ended" in late.reason
    assert not entries_of(engine, view.id) and not audits(engine, view.id)
    real_now = co.enter_round(engine, view.id)  # database clock: publication + 60 min
    assert real_now.reason and not entries_of(engine, view.id)
    with transaction(engine) as conn:  # a Beta (non-development) round
        beta, _, _ = make_round(conn)
    with pytest.raises(co.OpponentsRefused, match="development rounds"):
        co.enter_round(engine, beta, at=w.start)


def test_official_rounds_and_unconfigured_streams_are_refused(engine, op):
    with transaction(engine) as conn:
        rid, _, _ = make_round(conn)
        conn.execute(sa.text("UPDATE app.rounds SET series_id = (SELECT id FROM "
                             "app.championship_series WHERE code = 'official') WHERE id = :r"),
                     {"r": rid})  # fmt: skip
    with pytest.raises(co.OpponentsRefused, match="Official activation"):
        co.enter_round(engine, rid)
    view, _ = rolling_round(engine, op)
    with pytest.raises(co.OpponentsRefused):
        co.enter_round(engine, view.id, at=inside(engine, view.id), streams=("beta",))
    assert not entries_of(engine, view.id)


def test_one_failure_never_stops_the_others(engine, op, monkeypatch):
    view, _ = rolling_round(engine, op)
    real = es.confirm_entry

    def flaky(engine_, p, *a, **kw):
        if p.extra.get("opponent") == "opp03":
            raise ServiceError("synthetic refusal")
        return real(engine_, p, *a, **kw)

    monkeypatch.setattr(es, "confirm_entry", flaky)
    rep = co.enter_round(engine, view.id, at=inside(engine, view.id))
    res = by_key(rep)
    assert res["opp03"].outcome == "unexpected" and rep.failed
    assert rep.count("confirmed") == 19
    assert "opp03" not in {r.key for r in entries_of(engine, view.id)}


# ------------------------------------------------------------------ retries
def test_unexpected_refusal_is_held_until_the_pool_changes(engine, op, monkeypatch):
    view, snap = rolling_round(engine, op)
    at = inside(engine, view.id)
    real = es.confirm_entry

    def refuse(engine_, p, *a, **kw):
        if p.extra.get("opponent") == "opp05":
            raise ServiceError("synthetic refusal")
        return real(engine_, p, *a, **kw)

    monkeypatch.setattr(es, "confirm_entry", refuse)
    co.enter_round(engine, view.id, at=at)
    held = by_key(co.enter_round(engine, view.id, at=at))["opp05"]
    assert held.outcome == "held"
    assert len([a for a in audits(engine, view.id, "opp05") if a.action == co.INTENT]) == 1
    monkeypatch.setattr(es, "confirm_entry", real)
    assert by_key(co.enter_round(engine, view.id, at=at))["opp05"].outcome == "held"
    # a new edition changes the pool fingerprint: the opponent may be built again
    first = next(o for o in snap.outcomes if o.market_probability < 0.85)
    editions.publish_edition(engine, svc.SYSTEM, view.id,
                             reprice(snap, now_of(engine),
                                     changes={first.key: first.market_probability + 0.01}),
                             source="development")  # fmt: skip
    rep = co.enter_round(engine, view.id, at=at)
    assert by_key(rep)["opp05"].outcome == "confirmed"


def test_stale_review_regenerates_on_the_new_pool(engine, op, monkeypatch):
    view, snap = rolling_round(engine, op)
    at = inside(engine, view.id)
    from diski9.backend.services import review as review_svc

    real = review_svc.review_portfolio
    calls = {"n": 0}

    def stale_once(engine_, p, rid):
        rv = real(engine_, p, rid)
        if p.extra.get("opponent") == "opp02" and calls["n"] == 0:
            calls["n"] += 1
            return dataclasses.replace(rv, problems=({"position": 0, "reason": "stale"},))
        return rv

    monkeypatch.setattr(review_svc, "review_portfolio", stale_once)
    first = by_key(co.enter_round(engine, view.id, at=at))["opp02"]
    assert first.outcome == "stale"
    second = by_key(co.enter_round(engine, view.id, at=at))["opp02"]
    assert second.outcome == "confirmed"  # a stale outcome is always retried
    intents = [a.after for a in audits(engine, view.id, "opp02") if a.action == co.INTENT]
    assert len(intents) == 2 and intents[0]["fingerprint"] == intents[1]["fingerprint"]
    assert intents[0]["portfolio_digest"] == intents[1]["portfolio_digest"]  # reproduced


def test_transient_failure_reproduces_the_identical_portfolio(engine, op, monkeypatch):
    view, _ = rolling_round(engine, op)
    at = inside(engine, view.id)
    real = es.confirm_entry

    def down(engine_, p, *a, **kw):
        if p.extra.get("opponent") == "opp07":
            raise PersistenceFailed("database unavailable")
        return real(engine_, p, *a, **kw)

    monkeypatch.setattr(es, "confirm_entry", down)
    assert by_key(co.enter_round(engine, view.id, at=at))["opp07"].outcome == "transient"
    monkeypatch.setattr(es, "confirm_entry", real)
    assert by_key(co.enter_round(engine, view.id, at=at))["opp07"].outcome == "confirmed"
    intents = [a.after for a in audits(engine, view.id, "opp07") if a.action == co.INTENT]
    assert intents[0]["portfolio_digest"] == intents[1]["portfolio_digest"]
    stored = entries_of(engine, view.id)
    assert "opp07" in {r.key for r in stored}


def test_a_changed_eligible_set_changes_the_fingerprint(engine, op):
    """Cutoffs and price freshness enter through the actual eligible set."""
    view, snap = rolling_round(engine, op)
    with transaction(engine) as conn:
        sid, _, cur = svc_snapshots().CACHE.current(conn, view.id)
    cfg = cur.config
    now = now_of(engine)
    usable, _ = editions.usable_outcomes(cur, cfg, now, 15)
    stale_at = now + editions.OBSERVATION_MAX_AGE + timedelta(minutes=1)
    later, _ = editions.usable_outcomes(cur, cfg, stale_at, 15)
    assert len(later) < len(usable)
    assert eng.pool_fingerprint(sid, cur.fingerprint, usable) != eng.pool_fingerprint(
        sid, cur.fingerprint, later)  # fmt: skip


def svc_snapshots():
    from diski9.backend.services import snapshots

    return snapshots


# ------------------------------------------------------------------ audit persistence
def test_an_interruption_after_the_intent_is_retried_identically(engine, op, monkeypatch):
    view, _ = rolling_round(engine, op)
    at = inside(engine, view.id)
    real = co._submit

    def crash(ctx, p, built):
        if p.extra.get("opponent") == "opp09":
            raise RuntimeError("process interrupted")
        return real(ctx, p, built)

    monkeypatch.setattr(co, "_submit", crash)
    assert by_key(co.enter_round(engine, view.id, at=at))["opp09"].outcome == "unexpected"
    log = audits(engine, view.id, "opp09")
    assert [a.action for a in log] == [co.INTENT]  # intent committed, no outcome
    with transaction(engine) as conn:
        assert co.last_attempt(conn, view.id, "opp09").outcome is None
    monkeypatch.setattr(co, "_submit", real)
    assert by_key(co.enter_round(engine, view.id, at=at))["opp09"].outcome == "confirmed"
    intents = [a.after for a in audits(engine, view.id, "opp09") if a.action == co.INTENT]
    assert intents[0]["portfolio_digest"] == intents[1]["portfolio_digest"]


def test_an_outcome_audit_failure_keeps_the_entry_and_is_reported(engine, op, monkeypatch):
    view, _ = rolling_round(engine, op)
    at = inside(engine, view.id)
    real = co._audit

    def no_outcome(engine_, action, rid, key, *a, **kw):
        if action == co.OUTCOME and key == "opp11":
            raise co.AuditFailed("the outcome audit record could not be written")
        return real(engine_, action, rid, key, *a, **kw)

    monkeypatch.setattr(co, "_audit", no_outcome)
    rep = co.enter_round(engine, view.id, at=at)
    assert by_key(rep)["opp11"].outcome == "audit_failed" and rep.failed
    assert "opp11" in {r.key for r in entries_of(engine, view.id)}  # the entry stands
    monkeypatch.setattr(co, "_audit", real)
    assert by_key(co.enter_round(engine, view.id, at=at))["opp11"].outcome == "already_entered"


def test_an_intent_audit_failure_prevents_the_attempt(engine, op, monkeypatch):
    view, _ = rolling_round(engine, op)
    real = co._audit

    def no_intent(engine_, action, rid, key, *a, **kw):
        if action == co.INTENT and key == "opp13":
            raise co.AuditFailed("the intent audit record could not be written")
        return real(engine_, action, rid, key, *a, **kw)

    monkeypatch.setattr(co, "_audit", no_intent)
    rep = co.enter_round(engine, view.id, at=inside(engine, view.id))
    assert by_key(rep)["opp13"].outcome == "audit_failed"
    with transaction(engine) as conn:
        uid = co.opponent_accounts(conn)["opp13"]
    assert not q(engine, "SELECT 1 FROM app.portfolio_drafts WHERE user_id = :u AND "
                         "round_id = :r", u=uid, r=view.id)  # fmt: skip
    assert "opp13" not in {r.key for r in entries_of(engine, view.id)}


def test_the_reconciler_step_reports_failures_through_job_runs(engine, op, monkeypatch):
    view, _ = rolling_round(engine, op)
    bad = co.RunReport(view.code, "development", None, "f",
                       [co.OpponentResult("opp01", "audit_failed", "x")])  # fmt: skip
    monkeypatch.setattr(co, "enter_round", lambda *a, **kw: bad)
    run = SimpleNamespace(engine=engine, tick_id=None, token="cp7", host=None,
                          cfg=SimpleNamespace(streams=("development",)))  # fmt: skip
    state = SimpleNamespace(id=view.id, code=view.code, stream="development")
    rep, _ = reconciler._Run.execute(run, state, "computer_entries")
    assert rep.outcome is reconciler.Outcome.RETRYABLE and "audit_failed" in rep.detail
    job = q(engine, "SELECT job, status, error FROM app.job_runs WHERE id = :i",
            i=rep.job_run_id)[0]  # fmt: skip
    assert job.job == "scheduler.computer_entries" and job.status == "failed"
    assert "retryable_failure" in job.error


def test_the_reconciler_decides_when_computer_entries_are_due(engine):
    from diski9.backend.jobs.config import load_config

    cfg = load_config({"DISKI9_JOBS_ENABLED": "1", "DISKI9_JOBS_STREAMS": "development"})
    now = now_of(engine)
    hist = {j: reconciler._History() for j in set(reconciler.JOB.values())}
    base = reconciler._RoundState(None, "c", "development", "open", None,
                                  now + timedelta(hours=5), None, now, None, 0, hist)  # fmt: skip
    due = dataclasses.replace(base, computer_missing=20, computer_wait=None)
    assert reconciler._decide(due, cfg, set(), False, False)[0] == ["computer_entries"]
    assert reconciler._decide(due, cfg, {"computer_entries"}, False, False)[0] == []
    wait = dataclasses.replace(base, computer_missing=20, computer_wait="scheduled for X")
    want, notes = reconciler._decide(wait, cfg, set(), False, False)
    assert want == [] and any(n.step == "computer_entries" for n in notes)
    assert reconciler._decide(base, cfg, set(), False, False)[0] == []  # nobody missing
    closed = dataclasses.replace(due, deadline_at=now - timedelta(seconds=1))
    assert reconciler._decide(closed, cfg, set(), False, False)[0] == ["lock"]


# ------------------------------------------------------------------ lifecycle
@pytest.fixture
def life(pg_url, request, monkeypatch):
    name = "diski9_cp7_" + request.node.name[5:28].replace("-", "_") + "_test"
    eng_, _ = isolated_engine(pg_url, name)
    set_required(eng_, 2)
    monkeypatch.setattr(co, "window_reason", lambda r, now: None if r.status == "open"
                        else f"round is {r.status}")  # fmt: skip
    yield eng_
    eng_.dispose()
    drop(pg_url, name)


def open_dev_round(engine, op, *, seed, deadline_seconds=25):
    now, sched, config, first = dc.opening_parameters(engine, deadline_seconds)
    code = unique("dev-cp7-")
    snap = dev_snapshot(code, now, first, seed=seed, fixtures=40, spacing=timedelta(minutes=1),
                        config=config)  # fmt: skip
    v = svc.create_round(engine, op, code=code, window_start=snap.window[0],
                         window_end=snap.window[1], development=True,
                         schedule_code=dc.DEV_SCHEDULE, expected_schedule_id=sched.id)  # fmt: skip
    return svc.publish_round(engine, op, v.id, snap, source="development"), snap


def close_and_settle(engine, op, view, scenario):
    wait_until(engine, view.deadline_at)
    svc.lock_round(engine, svc.SYSTEM, view.id)
    rs.set_result_mode(engine, op, view.id, "synthetic")
    apply_scenario(engine, op, view.id, scenario, horizon=timedelta(seconds=2))
    r = q(engine, "SELECT settle_cutoff_at FROM app.rounds WHERE id = :r", r=view.id)[0]
    st.settle_round(engine, op, view.id, as_of=r.settle_cutoff_at + timedelta(seconds=1))
    return dc._finalise(engine, SimpleNamespace(get=lambda *a: operator(engine)), view.id)


def scores(engine, round_id):
    return q(engine, """
        SELECT rs.user_id, rs.status, rs.rank, rs.points, ui.provider
          FROM app.round_scores rs
          JOIN app.score_sets ss ON ss.id = rs.score_set_id
          LEFT JOIN app.user_identities ui ON ui.user_id = rs.user_id
         WHERE ss.round_id = :r
           AND ss.revision = (SELECT max(revision) FROM app.score_sets WHERE round_id = :r)
    """, r=round_id)  # fmt: skip


def test_bot_only_and_mixed_rounds_through_settlement_and_championship(life):
    engine = life
    op = operator(engine)
    # round 1: bot-only, competitive (20 >= 5), settled and finalised
    v1, _ = open_dev_round(engine, op, seed=71)
    rep = co.enter_round(engine, v1.id)
    assert rep.count("confirmed") == 20
    close_and_settle(engine, op, v1, "all-correct")
    s1 = scores(engine, v1.id)
    assert len(s1) == 20 and {s.provider for s in s1} == {"computer"}
    assert all(s.status == "ranked" for s in s1) and any(s.points > 0 for s in s1)
    base = q(engine, "SELECT designation FROM app.designations WHERE round_id = :r "
                     "AND basis = 'deadline'", r=v1.id)[0].designation  # fmt: skip
    assert base == "championship"  # opponents count towards the five-entry minimum
    board = leaderboards.weekly_board(engine, v1.id, include_development=True)
    assert board.total == 20 and board.entries == 20

    # round 2: mixed; one opponent misses the round (a failure); refunds via a scenario
    v2, snap2 = open_dev_round(engine, op, seed=72)
    human = principal(engine)
    from diski9.backend.services import drafts

    keys = keys_excluding(snap2)
    d = drafts.save_draft(engine, human, v2.id, keys, expected_version=0)
    es.confirm_entry(engine, human, v2.id, draft_version=d.version, expected_entry_version=0,
                     idempotency_key="cp7-human-" + unique("k"))  # fmt: skip
    real = co._submit

    def miss(ctx, p, built):
        if p.extra.get("opponent") == "opp20":
            return "transient", "database unavailable", None
        return real(ctx, p, built)

    co_mp = pytest.MonkeyPatch()
    co_mp.setattr(co, "_submit", miss)
    try:
        rep2 = co.enter_round(engine, v2.id)
    finally:
        co_mp.undo()
    assert rep2.count("confirmed") == 19 and by_key(rep2)["opp20"].outcome == "transient"
    counts = co.participation_counts(engine, v2.id)
    assert (counts.humans, counts.computers) == (1, 19)  # F5 evidence counts humans only
    close_and_settle(engine, op, v2, "entry-all-void")
    s2 = scores(engine, v2.id)
    assert len(s2) == 20 and human.user_id in {s.user_id for s in s2}
    assert {s.status for s in s2} <= {"ranked", "void_refunded"}
    # entry-all-void refunds exactly one entry: whichever shares fewest matches (the
    # human's or an opponent's, depending on the random round's portfolios)
    assert sum(s.status == "void_refunded" for s in s2) == 1

    # the championship (two rounds) completes with opponents and the human in it
    champs = leaderboards.championship_list(engine, stream="development",
                                            include_development=True)  # fmt: skip
    assert champs
    with transaction(engine) as conn:
        accounts = co.opponent_accounts(conn)
    # scoped to the championship holding these rounds (its latest version)
    champ = q(engine, "SELECT championship_id FROM app.championship_rounds WHERE round_id = :r",
              r=v1.id)[0].championship_id  # fmt: skip
    version = q(engine, "SELECT id, round_ids FROM app.championship_versions "
                        "WHERE championship_id = :c ORDER BY version DESC LIMIT 1",
                c=champ)[0]  # fmt: skip
    assert set(version.round_ids) == {v1.id, v2.id}
    ids = {r.user_id for r in q(engine, "SELECT user_id FROM app.championship_standings "
                                        "WHERE version_id = :v", v=version.id)}  # fmt: skip
    ranked = {s.user_id for s in s1 + s2 if s.status == "ranked"}
    refunded_only = {s.user_id for s in s2 if s.status == "void_refunded"} - ranked
    # every participant with a ranked result appears, and nobody else does (a
    # participant whose only entry was refunded has no ranked result)
    assert ids == ranked
    assert set(accounts.values()) <= ids  # every opponent ranked in round 1
    assert not (refunded_only & ids)
    assert (human.user_id in ids) == (human.user_id in ranked)

    # badges, levels and milestones follow automatically for an opponent
    # (an opponent ranked in both rounds; a refunded entry is not badge-eligible)
    both = next(k for k, u in accounts.items() if u in {x.user_id for x in s2
                                                        if x.status == "ranked"})  # fmt: skip
    p = co.computer_principal(engine, accounts[both])
    mine = achievements.my_achievements(engine, p, stream="development",
                                        include_development=True)  # fmt: skip
    assert mine is not None and mine.eligible_rounds == 2
    assert mine.total > 0  # round 1 was all-correct: every opponent won badges
    refunded = [k for k, u in accounts.items() if u in refunded_only | {
        x.user_id for x in s2 if x.status == "void_refunded"}]  # fmt: skip
    for k in refunded:  # when the refund fell on an opponent: one eligible round
        r = achievements.my_achievements(
            engine,
            co.computer_principal(engine, accounts[k]),
            stream="development",
            include_development=True,
        )
        assert r.eligible_rounds == 1
    beta = achievements.my_achievements(engine, p, stream="beta")
    assert beta.total == 0 and beta.eligible_rounds == 0  # streams never mix
    from diski9.backend.services.common import NotFound

    with pytest.raises(NotFound):  # development rounds only where development is shown
        leaderboards.weekly_board(engine, v1.id)

    # round 3: the opponent that missed round 2 enters normally (no participation state)
    v3, _ = open_dev_round(engine, op, seed=73)
    rep3 = co.enter_round(engine, v3.id)
    assert by_key(rep3)["opp20"].outcome == "confirmed" and rep3.count("confirmed") == 20

    # reopening round 1 (settlement correction) keeps every opponent entry and result
    own = owner(engine)
    imp = corr.preview_reopen(engine, own, v1.id)
    corr.reopen_round(engine, own, v1.id, reason="cp7 check", evidence="test",
                      confirmation=imp.token)  # fmt: skip
    assert len(entries_of(engine, v1.id)) == 20
    again = co.enter_round(engine, v1.id)  # reopening is for settlement, never for entry
    assert again.reason == "round is settling" and not again.results


# ------------------------------------------------------------------ catch-up boundary
def _window(engine, round_id):
    r = q(engine, "SELECT published_at, deadline_at, window_start_at FROM app.rounds "
                  "WHERE id = :r", r=round_id)[0]  # fmt: skip
    return co.entry_window(r.published_at, r.deadline_at, r.window_start_at)


def test_a_delayed_runner_submits_no_opponent_after_the_catch_up_window(engine, op, monkeypatch):
    """The runner starts 2 s before the computer catch-up deadline (human entries stay
    open for days); the first confirmation is delayed past that deadline, so no further
    opponent is attempted."""
    import time

    view, _ = rolling_round(engine, op)
    w = _window(engine, view.id)
    assert w.end < view.deadline_at  # the computer window ends before human entry closes
    real = es.confirm_entry

    def slow(engine_, p, *a, **kw):
        out = real(engine_, p, *a, **kw)
        if p.extra.get("opponent") == "opp01":
            time.sleep(3)  # the runner is delayed past the computer catch-up deadline
        return out

    monkeypatch.setattr(es, "confirm_entry", slow)
    rep = co.enter_round(engine, view.id, at=w.end - timedelta(seconds=2))
    res = by_key(rep)
    assert res["opp01"].outcome == "confirmed"
    assert all(res[o.key].outcome == "closed" for o in eng.REGISTRY[1:])
    assert [r.key for r in entries_of(engine, view.id)] == ["opp01"]
    assert {a.target_id.split(":")[1] for a in q(engine,
            "SELECT target_id FROM app.audit_log WHERE target_type = 'computer_entry' "
            "AND target_id LIKE :t", t=f"{view.id}:%")} == {"opp01"}  # fmt: skip
    # human entries remain open: the computer deadline does not close the round
    human = principal(engine)
    d = save(engine, human, view, _human_keys(engine, view))
    assert confirm_human(engine, human, view, d).active


def _human_keys(engine, view):
    from rolling_helpers import keys_excluding

    with transaction(engine) as conn:
        _, _, snap = svc_snapshots().CACHE.current(conn, view.id)
    return keys_excluding(snap)


def test_the_window_is_rechecked_immediately_before_each_confirmation(engine, op, monkeypatch):
    import time

    from diski9.backend.services import drafts

    view, _ = rolling_round(engine, op)
    w = _window(engine, view.id)
    real = drafts.save_draft

    def slow(engine_, p, *a, **kw):
        out = real(engine_, p, *a, **kw)
        if p.extra.get("opponent") == "opp01":
            time.sleep(2)  # the window closes between the intent and the confirmation
        return out

    monkeypatch.setattr(drafts, "save_draft", slow)
    rep = co.enter_round(engine, view.id, at=w.end - timedelta(seconds=1))
    assert by_key(rep)["opp01"].outcome == "closed" and not rep.failed
    assert not entries_of(engine, view.id)
    log = audits(engine, view.id, "opp01")
    assert [a.action for a in log] == [co.INTENT, co.OUTCOME]
    assert log[1].after["outcome"] == "closed" and log[1].after["submission_id"] is None
