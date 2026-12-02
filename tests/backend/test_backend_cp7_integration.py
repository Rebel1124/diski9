"""Phase 8 CP7.3: integrated verification of computer opponents on real PostgreSQL,
for the gaps left after the CP7.1 and CP7.2 evidence (which is reused, not repeated):

* the operator command line, end to end: argument parsing, operator authentication
  (``authenticate_operator`` against the mock identity provider and the database's
  roles), authorisation, and ``opponents ensure``, ``enter`` and ``status``;
* the integrated scheduler: ``jobs tick`` runs the ``computer_entries`` step through
  the reconciler, records it in ``job_runs``, and never repeats it;
* a computer-only championship (two bot-only competitive rounds, no human entry:
  competitive qualification without any human participation evidence);
* a mixed round with a late-joining human whose portfolio equals a computer
  opponent's: identical treatment (shared position, equal points) and computer
  opponents in points-paying positions;
* a published void round (carried forward from CP7.2): the declared-void Confirmed
  portfolios text and the "Round void" portfolio result;
* the Dash callback path for portfolios: guest and forged-reference requests are
  refused by the server whatever element ID the browser sends.

Development rounds, disposable databases, synthetic results and relative times only."""

from __future__ import annotations

import io
import secrets as pysecrets
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from auth_helpers import FakeProvider, make_settings
from champ_helpers import drop, isolated_engine, operator, set_required
from pg_helpers import unique
from rolling_helpers import keys_excluding, publish_rolling
from svc_helpers import principal, wait_until

from diski9 import settlement_cli
from diski9.backend import dev_championship as dc
from diski9.backend.auth import accounts as acct
from diski9.backend.auth import operator_cli as oc
from diski9.backend.db import transaction
from diski9.backend.devdata import dev_snapshot
from diski9.backend.jobs import SchedulerConfig, tick
from diski9.backend.services import computer_opponents as co
from diski9.backend.services import drafts, leaderboards
from diski9.backend.services import entries as es
from diski9.backend.services import portfolios as pf
from diski9.backend.services import results as rs
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as st
from diski9.backend.settlement_scenarios import apply_scenario
from diski9.challenge import milestones as ms
from diski9.challenge import opponents as eng
from diski9.cli import build_parser

SECRET = b"cp7-3-integration-test-secret-0123456789"
SETTINGS = make_settings()
PASSWORD = "Pw-123456789"


def q(engine, sql, **params):
    with transaction(engine) as conn:
        return conn.execute(sa.text(sql), params).all()


def computers_entering(engine, round_id):
    """The runner with its timing rule satisfied: the window rules themselves are the
    CP7.1 timing tests' (``test_cp7_opponents.py``); the scheduler has no time override."""
    mp = pytest.MonkeyPatch()
    mp.setattr(co, "window_reason", lambda r, now: None if r.status == "open" else r.status)
    return mp


# ------------------------------------------------------------------ operator CLI
def _linked(engine, provider, role=None):
    import uuid

    from diski9.backend.auth.provider import ProviderIdentity

    addr = f"cp73-{uuid.uuid4().hex[:8]}@example.com"
    sub = provider.add_user(addr, PASSWORD)
    with transaction(engine) as conn:
        uid = acct.ensure_app_user(conn, ProviderIdentity("supabase", sub, addr, True))
        acct.complete_onboarding(conn, uid, username=f"Op{uuid.uuid4().hex[:8]}",
                                 terms_version=SETTINGS.app_terms_version, accepted_terms=True,
                                 age_confirmed=True)  # fmt: skip
        if role:
            conn.execute(sa.text("INSERT INTO app.user_roles (user_id, role) VALUES (:u, :r)"),
                         {"u": uid, "r": role})  # fmt: skip
    return addr


def _cli(engine, monkeypatch, provider, argv, password=PASSWORD):
    """``diski9 <argv>`` through the real parser, ``settlement_cli.run`` and its guard,
    with the operator authenticated by ``authenticate_operator`` (mock provider: the
    password is checked by the provider, roles by the database)."""
    import diski9.backend.db as dbmod

    monkeypatch.setattr(dbmod, "make_app_engine", lambda *a, **k: engine)
    monkeypatch.setattr(settlement_cli, "authenticate_operator",
                        lambda e, email, out=None: oc.authenticate_operator(
                            e, email, provider=provider, settings=SETTINGS,
                            read_password=lambda _: password))  # fmt: skip
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = settlement_cli.run(build_parser().parse_args(argv))
    return code, out.getvalue(), err.getvalue()


def test_the_operator_cli_authenticates_and_runs_ensure_enter_and_status(engine, monkeypatch):
    provider = FakeProvider()
    op_addr = _linked(engine, provider, role="operator")
    participant = _linked(engine, provider)
    op = principal(engine, role="operator")
    view, snap, _ = publish_rolling(engine, op, close_in=timedelta(days=2), seed=7310)
    # refusals: a wrong password and a participant without the capability
    code, _, err = _cli(engine, monkeypatch, provider, ["opponents", "ensure", "--operator",
                                                        op_addr], password="wrong-password")  # fmt: skip
    assert code == 3 and "error:" in err
    code, _, err = _cli(engine, monkeypatch, provider,
                        ["opponents", "ensure", "--operator", participant])  # fmt: skip
    assert code == 3 and "permission" in err and "Nothing was changed" in err
    # ensure: idempotent provisioning, audited with the operator as actor
    code, out, _ = _cli(
        engine, monkeypatch, provider, ["opponents", "ensure", "--operator", op_addr]
    )
    assert code == 0 and "Computer opponents: " in out
    assert len(q(engine, "SELECT 1 FROM app.user_identities WHERE provider = 'computer'")) == 20
    # enter: inside the development window (``--at``), all twenty confirmed
    r = q(engine, "SELECT published_at, deadline_at, window_start_at FROM app.rounds WHERE id = :r",
          r=view.id)[0]  # fmt: skip
    w = co.entry_window(r.published_at, r.deadline_at, r.window_start_at)
    at = (w.start + timedelta(minutes=1)).isoformat()
    code, out, err = _cli(engine, monkeypatch, provider,
                          ["opponents", "enter", "--round", view.code, "--operator", op_addr,
                           "--at", at])  # fmt: skip
    assert code == 0, err
    assert "20 entered" in out
    entered = q(engine, """SELECT count(*) AS n FROM app.entries e JOIN app.user_identities ui
                           ON ui.user_id = e.user_id AND ui.provider = 'computer'
                           WHERE e.round_id = :r AND e.current_submission_id IS NOT NULL""",
                r=view.id)[0].n  # fmt: skip
    assert entered == 20
    # a rerun never duplicates or replaces
    code, out, _ = _cli(engine, monkeypatch, provider,
                        ["opponents", "enter", "--round", view.code, "--operator", op_addr,
                         "--at", at])  # fmt: skip
    assert code == 0 and "20 already in" in out
    assert q(engine, "SELECT count(*) AS n FROM app.entries WHERE round_id = :r",
             r=view.id)[0].n == 20  # fmt: skip
    # status: counts and every approved name
    human = principal(engine)
    from rolling_helpers import confirm, save

    confirm(engine, human, view, save(engine, human, view, keys_excluding(snap)))
    code, out, _ = _cli(engine, monkeypatch, provider,
                        ["opponents", "status", "--round", view.code, "--operator", op_addr])  # fmt: skip
    assert code == 0 and "entries: 21 (1 human, 20 computers)" in out
    assert all(o.display_name in out for o in eng.REGISTRY)
    # every attempt of the manual run is attributed to the authenticated operator (the
    # audit actor stays the computer account the runner acted for; scheduler runs carry
    # their job_run_id instead)
    op_uid = q(engine, "SELECT user_id FROM app.user_private WHERE email = :e", e=op_addr)[
        0
    ].user_id
    intents = q(engine, """SELECT after FROM app.audit_log WHERE action = 'computer_entry.intent'
                           AND target_id LIKE :t""", t=f"{view.id}:%")  # fmt: skip
    assert len(intents) == 20 and {x.after["requested_by"] for x in intents} == {str(op_uid)}


# ------------------------------------------------------------------ isolated lifecycle
@pytest.fixture
def life(pg_url, request):
    name = "diski9_cp73_" + request.node.name[5:26].replace("-", "_") + "_test"
    eng_, url = isolated_engine(pg_url, name)
    set_required(eng_, 2)
    co.ensure_opponents(eng_)
    yield eng_
    eng_.dispose()
    drop(pg_url, name)


def open_dev_round(engine, op, *, seed, deadline_seconds=30):
    now, sched, config, first = dc.opening_parameters(engine, deadline_seconds)
    code = unique("dev-cp73-")
    snap = dev_snapshot(code, now, first, seed=seed, fixtures=40, spacing=timedelta(minutes=1),
                        config=config)  # fmt: skip
    v = svc.create_round(engine, op, code=code, window_start=snap.window[0],
                         window_end=snap.window[1], development=True,
                         schedule_code=dc.DEV_SCHEDULE, expected_schedule_id=sched.id)  # fmt: skip
    return svc.publish_round(engine, op, v.id, snap, source="development"), snap


def settle_and_publish(engine, op, view, scenario):
    wait_until(engine, view.deadline_at)
    svc.lock_round(engine, svc.SYSTEM, view.id)
    rs.set_result_mode(engine, op, view.id, "synthetic")
    apply_scenario(engine, op, view.id, scenario, horizon=timedelta(seconds=2))
    cutoff = q(engine, "SELECT settle_cutoff_at FROM app.rounds WHERE id = :r",
               r=view.id)[0].settle_cutoff_at  # fmt: skip
    st.settle_round(engine, op, view.id, as_of=cutoff + timedelta(seconds=1))
    dc._finalise(engine, SimpleNamespace(get=lambda *a: operator(engine)), view.id)


def scores(engine, round_id):
    return q(engine, """
        SELECT rs.user_id, rs.status, rs.rank, rs.points, ss.kind, ui.provider
          FROM app.round_scores rs JOIN app.score_sets ss ON ss.id = rs.score_set_id
          LEFT JOIN app.user_identities ui ON ui.user_id = rs.user_id
         WHERE ss.round_id = :r
           AND ss.revision = (SELECT max(revision) FROM app.score_sets WHERE round_id = :r)
    """, r=round_id)  # fmt: skip


def test_the_scheduler_tick_runs_the_computer_entries_step(life):
    engine = life
    op = operator(engine)
    view, _ = open_dev_round(engine, op, seed=7311, deadline_seconds=60)
    cfg = SchedulerConfig(enabled=True, streams=("development",), provider_calls=False,
                          environment="test")  # fmt: skip
    mp = computers_entering(engine, view.id)
    try:
        r1 = tick(engine, cfg)
        r2 = tick(engine, cfg)  # nothing missing any more: the step is not repeated
    finally:
        mp.undo()
    s1 = [s for s in r1.steps if s.step == "computer_entries"]
    assert r1.status == "completed" and len(s1) == 1 and s1[0].outcome.value == "succeeded"
    assert not [s for s in r2.steps if s.step == "computer_entries"]
    runs = q(engine, "SELECT status, scope FROM app.job_runs WHERE job = "
                     "'scheduler.computer_entries'")  # fmt: skip
    assert [(x.status, x.scope) for x in runs] == [("succeeded", view.code)]
    counts = co.participation_counts(engine, view.id)
    assert (counts.humans, counts.computers) == (0, 20)
    # scheduler attempts carry their job run, never an operator attribution
    intents = q(engine, "SELECT after, job_run_id FROM app.audit_log WHERE action = "
                        "'computer_entry.intent' AND target_id LIKE :t", t=f"{view.id}:%")  # fmt: skip
    assert len(intents) == 20 and all("requested_by" not in x.after for x in intents)
    assert all(x.job_run_id is not None for x in intents)
    # Official can never be automated: the configuration refuses the stream
    from diski9.backend.jobs import ConfigError

    with pytest.raises(ConfigError):
        replace(cfg, streams=("official",))


def test_computer_only_mixed_and_void_rounds_through_publication(life):
    engine = life
    op = operator(engine)
    # --- C. computer-only championship: two bot-only competitive rounds
    bot_rounds = []
    for seed in (7312, 7313):
        v, _ = open_dev_round(engine, op, seed=seed)
        mp = computers_entering(engine, v.id)
        try:
            assert co.enter_round(engine, v.id).count("confirmed") == 20
        finally:
            mp.undo()
        settle_and_publish(engine, op, v, "one-bucket-wins")
        base = q(engine, "SELECT designation FROM app.designations WHERE round_id = :r AND "
                         "basis = 'deadline'", r=v.id)[0].designation  # fmt: skip
        assert base == "championship"  # competitive with no human at all
        counts = co.participation_counts(engine, v.id)
        assert (counts.humans, counts.computers) == (0, 20)  # F5 evidence: zero humans
        bot_rounds.append(v)
    first = q(engine, "SELECT c.id, c.status, c.display_name FROM app.championships c JOIN "
                      "app.championship_rounds cr ON cr.championship_id = c.id WHERE "
                      "cr.round_id = :r", r=bot_rounds[0].id)[0]  # fmt: skip
    assert first.status == "completed"  # a computer-only championship completes
    cb = leaderboards.championship_board(engine, stream="development", name=first.display_name,
                                         include_development=True)  # fmt: skip
    assert cb.total == 20 and cb.computer_total == 20 and cb.champions
    # milestones and levels follow from the published standings, as for humans
    top = cb.rows[0]
    start = q(engine, "SELECT start_date FROM app.championships WHERE id = :c",
              c=first.id)[0].start_date  # fmt: skip
    assert ms.progress(top.points, start).definition is not None

    # --- B. mixed round: a late-joining human with exactly a computer's portfolio
    v3, _ = open_dev_round(engine, op, seed=7314)
    mp = computers_entering(engine, v3.id)
    try:
        assert co.enter_round(engine, v3.id).count("confirmed") == 20
    finally:
        mp.undo()
    twin = q(engine, """SELECT ss.fixture_id, ss.market, ss.outcome FROM app.submission_selections ss
                        JOIN app.entries e ON e.current_submission_id = ss.submission_id
                        JOIN app.user_identities ui ON ui.user_id = e.user_id
                       WHERE e.round_id = :r AND ui.subject = 'opp05' ORDER BY ss.position""",
             r=v3.id)  # fmt: skip
    late = principal(engine)  # joins in the second championship's first round
    keys = [{"fixture_id": x.fixture_id, "market": x.market, "outcome": x.outcome} for x in twin]
    d = drafts.save_draft(engine, late, v3.id, keys, expected_version=0)
    es.confirm_entry(engine, late, v3.id, draft_version=d.version, expected_entry_version=0,
                     idempotency_key=unique("cp73-late-joiner-"))  # fmt: skip
    settle_and_publish(engine, op, v3, "all-correct")
    s3 = {x.user_id: x for x in scores(engine, v3.id)}
    with transaction(engine) as conn:
        opp05 = co.opponent_accounts(conn)["opp05"]
    human_row, twin_row = s3[late.user_id], s3[opp05]
    assert (human_row.rank, human_row.points) == (twin_row.rank, twin_row.points)  # identical
    wb = leaderboards.weekly_board(engine, v3.id, viewer=late, include_development=True)
    me = wb.me
    assert me is not None and me.shared and not me.computer
    paying = [x for x in s3.values() if x.status == "ranked" and x.rank <= 10]
    assert any(x.provider == "computer" for x in paying)  # computers in points places
    assert (wb.entries, wb.computer_entries) == (21, 20)
    # the late joiner's championship points come only from the rounds actually entered
    champ2 = q(engine, "SELECT c.display_name FROM app.championships c JOIN "
                       "app.championship_rounds cr ON cr.championship_id = c.id "
                       "WHERE cr.round_id = :r", r=v3.id)[0].display_name  # fmt: skip
    cb2 = leaderboards.championship_board(engine, stream="development", name=champ2,
                                          viewer=late, include_development=True)  # fmt: skip
    assert cb2.me is not None and cb2.me.rounds_played == 1 and cb2.me.points == human_row.points

    # --- D. a published void round (carried forward from CP7.2)
    v4, _ = open_dev_round(engine, op, seed=7315)
    mp = computers_entering(engine, v4.id)
    try:
        co.enter_round(engine, v4.id)
    finally:
        mp.undo()
    settle_and_publish(engine, op, v4, "round-invalid-majority")
    s4 = scores(engine, v4.id)
    assert s4 and all(x.kind == "void" and x.status == "round_void" for x in s4)
    wb4 = leaderboards.weekly_board(engine, v4.id, viewer=late, include_development=True,
                                    secret=SECRET)  # fmt: skip
    assert wb4.state == "final" and wb4.round_void and wb4.rows == ()
    from diski9.app.challenge import portfolio_ui as pfu

    viewer = principal(engine)
    section = pfu.confirmed_section(engine, v4.id, "development", viewer, SECRET, True,
                                    declared_void=True)  # fmt: skip
    text = repr(section)
    assert pfu.DECLARED_VOID in text and "not published" not in text
    cl = pf.confirmed_list(engine, v4.id, viewer=viewer, secret=SECRET, include_development=True)
    assert cl.computers == 20 and len(cl.items) == 20
    p = pf.view(engine, v4.id, cl.items[0].ref, viewer=viewer, secret=SECRET,
                include_development=True)  # fmt: skip
    assert p.result is not None and p.result.round_void and p.result.rank is None
    assert "Round void" in repr(pfu.card(p))


# ------------------------------------------------------------------ callback authorisation
def test_the_portfolio_callback_path_is_authorised_on_the_server(engine, monkeypatch):
    """The Dash callback passes whatever reference the element ID carries; the server
    refuses guests and forged references, and only a displayed card is selected."""
    from diski9.app.challenge import leaderboards_ui as lbu
    from diski9.app.challenge import portfolio_ui as pfu

    op = principal(engine, role="operator")
    view, snap, _ = publish_rolling(engine, op, close_in=timedelta(seconds=25), seed=7316)
    mp = computers_entering(engine, view.id)
    try:
        co.enter_round(engine, view.id)
    finally:
        mp.undo()
    wait_until(engine, view.deadline_at)
    viewer = principal(engine)
    ref = pf.confirmed_list(engine, view.id, viewer=viewer, secret=SECRET,
                            include_development=True).items[0].ref  # fmt: skip
    monkeypatch.setattr(
        lbu, "backend", lambda s: SimpleNamespace(engine=engine, show_development=True)
    )
    monkeypatch.setattr(lbu, "app_secret", lambda: SECRET)
    who = {"p": None}
    monkeypatch.setattr(lbu, "viewer", lambda: who["p"])
    out, shown = pfu.detail_and_shown(None, "development", view.code, ref)  # guest
    assert not shown and "Sign in to view confirmed portfolios" in repr(out)
    who["p"] = viewer
    for forged in (pysecrets.token_hex(10), "m:" + pysecrets.token_hex(10), "x" * 64):
        out, shown = pfu.detail_and_shown(None, "development", view.code, forged)
        assert not shown and "This portfolio is not available" in repr(out)
    out, shown = pfu.detail_and_shown(None, "beta", view.code, ref)  # cross-stream request
    assert not shown
    out, shown = pfu.detail_and_shown(None, "development", view.code, "m:" + ref)
    assert shown and "Strategy" in repr(out)
    # no private analytics in what the callback returns
    assert "model_prob" not in repr(out) and "submission_views" not in repr(out)
