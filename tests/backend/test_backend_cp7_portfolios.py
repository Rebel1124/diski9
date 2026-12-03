"""Phase 8 CP7.2 on real PostgreSQL: computer identification, counts, human sharing
consent and the server-side portfolio access rules
(``docs/architecture/phase8_cp7_design.md`` §7).

* identification from the identity (approved names, never username inference);
* consent: off by default, opt-in and revocation audited, revocation hides history;
* the entry deadline on the database clock (before, at and after; fixture cutoffs and
  the lock job do not matter), guests, inactive viewers, suspended and deleted owners,
  anonymity, forged, foreign-round and cross-stream references, Development isolation;
* no settlement before publication; published values exactly as published; settlement
  reopening keeps visibility without reopening entry;
* app_0012: existing accounts default to private, downgrade, privileges.

Development rounds on the disposable cluster (publication flows in an isolated
database)."""

from __future__ import annotations

import secrets as pysecrets
from datetime import timedelta
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from champ_helpers import drop, isolated_engine, operator, owner, set_required
from pg_helpers import make_user, unique
from rolling_helpers import confirm as confirm_human
from rolling_helpers import keys_excluding, now_of, publish_rolling, save
from svc_helpers import principal, wait_until

from diski9.backend import dev_championship as dc
from diski9.backend.auth import accounts as acct
from diski9.backend.db import migrate, transaction
from diski9.backend.devdata import dev_snapshot
from diski9.backend.services import computer_opponents as co
from diski9.backend.services import corrections as corr
from diski9.backend.services import drafts, leaderboards
from diski9.backend.services import entries as es
from diski9.backend.services import portfolios as pf
from diski9.backend.services import results as rs
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as st
from diski9.backend.services.common import NotFound, RoundClosed, ServiceError
from diski9.backend.settlement_scenarios import apply_scenario
from diski9.challenge import opponents as eng

SECRET = b"cp7-portfolio-test-secret-0123456789abcdef"


def q(engine, sql, **params):
    with transaction(engine) as conn:
        return conn.execute(sa.text(sql), params).all()


def share(engine, p, on=True):
    with transaction(engine) as conn:
        acct.set_portfolio_sharing(conn, p.user_id, on)


def set_status(engine, uid, status):
    with transaction(engine) as conn:
        conn.execute(sa.text("UPDATE app.users SET status = :s, deleted_at = CASE WHEN :s = "
                             "'deleted' THEN now() END WHERE id = :u"), {"s": status, "u": uid})  # fmt: skip


def listed(engine, round_id, viewer, **kw):
    kw.setdefault("include_development", True)
    return pf.confirmed_list(engine, round_id, viewer=viewer, secret=SECRET, **kw)


def open_(engine, round_id, ref, viewer, **kw):
    kw.setdefault("include_development", True)
    return pf.view(engine, round_id, ref, viewer=viewer, secret=SECRET, **kw)


def ref_of(cl, name):
    return next(i.ref for i in cl.items if i.name == name)


def computers_enter(engine, round_id):
    mp = pytest.MonkeyPatch()  # every computer window rule is tested in CP7.1
    mp.setattr(co, "window_reason", lambda r, now: None if r.status == "open" else r.status)
    try:
        rep = co.enter_round(engine, round_id)
    finally:
        mp.undo()
    assert rep.count("confirmed") == 20, rep.summary
    return rep


# ------------------------------------------------------------------ a closed round
@pytest.fixture(scope="module")
def world(engine):
    """A rolling development round: 20 computer opponents and humans with every
    sharing and privacy combination, entered before its deadline, then closed (the
    lock job has deliberately not run: closure is the deadline alone)."""
    co.ensure_opponents(engine)
    op = principal(engine, role="operator")
    view, snap, close = publish_rolling(engine, op, close_in=timedelta(seconds=40), seed=7202)
    people = {k: principal(engine) for k in
              ("sharer", "private", "anon", "suspended", "deleted", "viewer", "revoker")}  # fmt: skip
    for k in ("sharer", "anon", "suspended", "deleted", "revoker"):
        share(engine, people[k])
    with transaction(engine) as conn:
        acct.set_privacy(conn, people["anon"].user_id, "anonymous")
    for k in ("sharer", "private", "anon", "suspended", "deleted", "revoker"):
        d = save(engine, people[k], view, keys_excluding(snap))
        confirm_human(engine, people[k], view, d)
    before = SimpleNamespace(listed=None, view=None, now=now_of(engine), deadline=view.deadline_at)
    # before the deadline: nothing is revealed, whatever the reference
    with pytest.raises(pf.PortfolioAccess) as exc:
        listed(engine, view.id, people["viewer"])
    before.listed = exc.value.code
    computers_enter(engine, view.id)
    wait_until(engine, view.deadline_at)
    names = {k: q(engine, "SELECT username, anonymous_alias FROM app.profiles WHERE user_id = :u",
                  u=p.user_id)[0] for k, p in people.items()}  # fmt: skip
    return SimpleNamespace(view=view, snap=snap, op=op, people=people, names=names,
                           before=before)  # fmt: skip


def test_nothing_is_revealed_before_the_deadline(world):
    assert world.before.now < world.before.deadline
    assert world.before.listed == "not_closed"


def test_after_the_deadline_computers_and_sharing_humans_are_listed(world, engine):
    v, p, n = world.view, world.people, world.names
    status = q(engine, "SELECT status FROM app.rounds WHERE id = :r", r=v.id)[0].status
    assert status == "open"  # visibility does not wait for the lock job
    cl = listed(engine, v.id, p["viewer"])
    names = [i.name for i in cl.items]
    expected_computers = sorted((o.display_name for o in eng.REGISTRY), key=str.casefold)
    computers = [i.name for i in cl.items if i.computer]
    assert sorted(computers, key=str.casefold) == expected_computers  # approved names exactly
    assert {"Rusk & Research", "Pap & Points", "Sho't Left Sindi"} <= set(computers)
    humans = {i.name for i in cl.items if not i.computer}
    assert humans == {n["sharer"].username, n["anon"].anonymous_alias,
                      n["suspended"].username, n["deleted"].username,
                      n["revoker"].username}  # fmt: skip
    assert n["private"].username not in names and n["private"].anonymous_alias not in names
    assert n["anon"].username not in names  # anonymity independent of sharing
    assert names == sorted(names, key=lambda s: (s.casefold(), s))  # alphabetical
    assert (cl.entries, cl.humans, cl.computers, cl.private) == (26, 6, 20, 1)
    # identification comes from the identity, never the username: a human whose stored
    # username matches no opponent is never flagged, and no opponent key is exposed
    assert all(i.computer is True for i in cl.items if i.name in expected_computers)
    assert not any(i.computer for i in cl.items if i.name not in expected_computers)
    assert not any(o.key in repr(cl) for o in eng.REGISTRY)
    # the list carries no rank, return, points or settlement field at all
    assert set(pf.ListedPortfolio.__dataclass_fields__) == {"name", "computer", "ref", "is_me"}


def test_a_computer_portfolio_shows_selections_strategy_and_personality(world, engine):
    v, viewer = world.view, world.people["viewer"]
    cl = listed(engine, v.id, viewer)
    p = open_(engine, v.id, ref_of(cl, "Rusk & Research"), viewer)
    o = eng.BY_KEY["opp06"]
    assert (p.name, p.computer, p.strategy, p.personality, p.family) == (
        "Rusk & Research", True, o.strategy, o.personality, o.family)  # fmt: skip
    assert not any(x.key in repr(p) for x in eng.REGISTRY)  # no identity subject exposed
    assert (
        p.footnote
        == "Computer opponents follow fixed selection rules and have no extra information."
    )
    assert len(p.picks) == 9 and len({x.match for x in p.picks}) == 9
    assert [b[2] for b in p.buckets] + [p.nine_fold_credits] == [40, 30, 20, 10]
    assert sorted(x.bucket for x in p.picks) == ["A"] * 4 + ["B"] * 3 + ["C"] * 2
    assert p.result is None and all(x.verdict is None for x in p.picks)  # nothing published
    # the stored submission's locked odds, never current or regenerated values
    stored = q(engine, """SELECT ss.position, ss.consensus_odds FROM app.submission_selections ss
                           JOIN app.entries e ON e.current_submission_id = ss.submission_id
                           JOIN app.user_identities ui ON ui.user_id = e.user_id
                          WHERE e.round_id = :r AND ui.subject = 'opp06' ORDER BY ss.position""",
               r=v.id)  # fmt: skip
    assert [(x.position, x.odds) for x in p.picks] == [
        (s.position, s.consensus_odds) for s in stored
    ]
    assert not hasattr(p, "model_prob") and "user_id" not in pf.Portfolio.__dataclass_fields__


def test_a_shared_human_portfolio_and_the_viewers_own(world, engine):
    v, people, n = world.view, world.people, world.names
    cl = listed(engine, v.id, people["viewer"])
    p = open_(engine, v.id, ref_of(cl, n["sharer"].username), people["viewer"])
    assert p.computer is False and p.strategy is None and p.footnote is None and not p.is_me
    # the private human sees their own entry in the list and can open it
    mine = listed(engine, v.id, people["private"])
    me = [i for i in mine.items if i.is_me]
    assert len(me) == 1 and me[0].name == n["private"].username and mine.private == 0
    assert open_(engine, v.id, me[0].ref, people["private"]).is_me


def test_guests_and_inactive_viewers_are_refused(world, engine):
    v = world.view
    from diski9.backend.auth.permissions import GUEST

    for who in (None, GUEST):
        with pytest.raises(pf.PortfolioAccess) as exc:
            listed(engine, v.id, who)
        assert exc.value.code == "sign_in"
    cl = listed(engine, v.id, world.people["viewer"])
    ref = cl.items[0].ref
    with pytest.raises(pf.PortfolioAccess):
        open_(engine, v.id, ref, None)  # a leaked reference is not authorisation
    blocked = principal(engine)
    set_status(engine, blocked.user_id, "suspended")
    with pytest.raises(pf.PortfolioAccess):
        listed(engine, v.id, blocked)
    not_onboarded = principal(engine)
    import dataclasses

    with pytest.raises(pf.PortfolioAccess):
        listed(engine, v.id, dataclasses.replace(not_onboarded, onboarded=False))


def test_suspended_and_deleted_owners_are_never_shown(world, engine):
    v, people, n = world.view, world.people, world.names
    viewer = people["viewer"]
    cl = listed(engine, v.id, viewer)
    refs = {k: ref_of(cl, n[k].username) for k in ("suspended", "deleted")}
    set_status(engine, people["suspended"].user_id, "suspended")
    set_status(engine, people["deleted"].user_id, "deleted")
    after = listed(engine, v.id, viewer)
    names = {i.name for i in after.items}
    assert n["suspended"].username not in names and n["deleted"].username not in names
    for ref in refs.values():
        with pytest.raises(NotFound):
            open_(engine, v.id, ref, viewer)
    assert after.private == 3  # still counted in aggregate, never named


def test_revoking_consent_hides_the_portfolio_immediately(world, engine):
    v, people, n = world.view, world.people, world.names
    viewer = people["viewer"]
    ref = ref_of(listed(engine, v.id, viewer), n["revoker"].username)
    assert open_(engine, v.id, ref, viewer).name == n["revoker"].username
    share(engine, people["revoker"], False)
    assert n["revoker"].username not in {i.name for i in listed(engine, v.id, viewer).items}
    with pytest.raises(NotFound):
        open_(engine, v.id, ref, viewer)
    assert open_(engine, v.id, ref, people["revoker"]).is_me  # own access unchanged
    share(engine, people["revoker"], True)  # consent can be given again
    assert open_(engine, v.id, ref, viewer).name == n["revoker"].username


def test_forged_foreign_and_cross_stream_references_resolve_to_nothing(world, engine):
    v, viewer = world.view, world.people["viewer"]
    cl = listed(engine, v.id, viewer)
    for bad in (pysecrets.token_hex(10), "", "x" * 21, "../../etc", None):
        with pytest.raises(NotFound):
            open_(engine, v.id, bad, viewer)
    ref = cl.items[0].ref
    with pytest.raises(NotFound):  # another secret derives different references
        pf.view(engine, v.id, ref, viewer=viewer, secret=b"y" * 40, include_development=True)
    with pytest.raises(NotFound):  # cross-stream: a development round requested as Beta
        open_(engine, v.id, ref, viewer, stream="beta")
    with pytest.raises(NotFound):  # development rounds only where development is shown
        open_(engine, v.id, ref, viewer, include_development=False)
    with pytest.raises(NotFound):
        listed(engine, v.id, viewer, include_development=False)
    assert pf.round_for_code(engine, v.code, stream="beta", include_development=True) is None
    assert pf.round_for_code(engine, v.code, stream="development",
                             include_development=True) == v.id  # fmt: skip


def test_the_entry_deadline_still_refuses_submissions_after_disclosure(world, engine):
    """Disclosure is safe because the deadline is immutable and enforced by the
    database (clarification A)."""
    v = world.view
    with pytest.raises(sa.exc.DBAPIError), transaction(engine) as conn:
        conn.execute(sa.text("UPDATE app.rounds SET deadline_at = deadline_at + "
                             "interval '1 day' WHERE id = :r"), {"r": v.id})  # fmt: skip
    late = principal(engine)
    with pytest.raises((RoundClosed, ServiceError)):
        save(engine, late, v, keys_excluding(world.snap))


def test_a_reference_from_another_round_resolves_to_nothing(world, engine):
    op = world.op
    other, snap2, _ = publish_rolling(engine, op, close_in=timedelta(seconds=15), seed=7203)
    viewer = world.people["viewer"]
    human = principal(engine)
    share(engine, human)
    confirm_human(engine, human, other, save(engine, human, other, keys_excluding(snap2)))
    wait_until(engine, other.deadline_at)
    ref_a = listed(engine, world.view.id, viewer).items[0].ref
    cl_b = listed(engine, other.id, viewer)
    assert ref_a not in {i.ref for i in cl_b.items}
    with pytest.raises(NotFound):
        open_(engine, other.id, ref_a, viewer)


def test_a_fixture_cutoff_is_not_closure(engine):
    """A rolling round whose first fixture's cutoff has passed is still open: every
    selection stays hidden until the entire window closes."""
    op = principal(engine, role="operator")
    view, snap, _ = publish_rolling(engine, op, close_in=timedelta(days=2),
                                    first_kickoff_in=timedelta(minutes=10), seed=7204)  # fmt: skip
    first = min(f.kickoff for f in snap.fixtures)
    assert first - timedelta(minutes=15) < now_of(engine)  # that fixture's cutoff passed
    sharer = principal(engine)
    share(engine, sharer)
    with pytest.raises(pf.PortfolioAccess) as exc:
        listed(engine, view.id, principal(engine))
    assert exc.value.code == "not_closed"


def test_draft_and_postponed_rounds_are_hidden(engine):
    op = principal(engine, role="operator")
    view, _, _ = publish_rolling(engine, op, close_in=timedelta(seconds=3), seed=7205)
    wait_until(engine, view.deadline_at)
    viewer = principal(engine)
    assert listed(engine, view.id, viewer).entries == 0
    with transaction(engine) as conn:  # no service sets these; the rule still excludes them
        conn.execute(sa.text("UPDATE app.rounds SET status = 'postponed' WHERE id = :r"),
                     {"r": view.id})  # fmt: skip
    with pytest.raises(NotFound):
        listed(engine, view.id, viewer)
    from diski9.backend.repositories import rounds as rounds_repo

    with transaction(engine) as conn:  # a draft (never published) round
        t = now_of(engine)
        draft = rounds_repo.create_round(conn, unique("2026-W49-"), rounds_repo.schedule_id(conn),
                                         rounds_repo.series_id(conn, "beta"), t, t + timedelta(days=2))  # fmt: skip
    with pytest.raises(NotFound):
        listed(engine, draft, viewer, include_development=False)


def test_the_closure_predicate_is_the_database_clock_against_the_deadline(engine):
    class Conn:
        def __init__(self, now):
            self.now = now

        def execute(self, *_a, **_k):
            return SimpleNamespace(scalar_one=lambda: self.now)

    t = now_of(engine)
    for status in ("open", "locked", "settling", "final"):
        r = SimpleNamespace(deadline_at=t, status=status)
        assert not pf.closed(Conn(t - timedelta(microseconds=1)), r)
        assert pf.closed(Conn(t), r)  # exactly at the deadline: closed
        assert pf.closed(Conn(t + timedelta(seconds=1)), r)
    assert not pf.closed(Conn(t), SimpleNamespace(deadline_at=None, status="open"))


# ------------------------------------------------------------------ consent and accounts
def test_sharing_is_off_by_default_and_changes_are_audited(engine):
    p = principal(engine)
    with transaction(engine) as conn:
        assert acct.account(conn, p.user_id).portfolio_sharing is False
        acct.set_portfolio_sharing(conn, p.user_id, True)
        acct.set_portfolio_sharing(conn, p.user_id, True)  # no change, no audit row
        assert acct.account(conn, p.user_id).portfolio_sharing is True
        acct.set_portfolio_sharing(conn, p.user_id, False)
        with pytest.raises(acct.AccountError):
            acct.set_portfolio_sharing(conn, p.user_id, "yes")
    log = q(engine, "SELECT before, after FROM app.audit_log WHERE target_id = :u AND "
                    "action = 'account.portfolio_sharing_changed' ORDER BY id",
            u=str(p.user_id))  # fmt: skip
    assert [(x.before["portfolio_sharing"], x.after["portfolio_sharing"]) for x in log] == [
        (False, True), (True, False)]  # fmt: skip
    row = q(engine, "SELECT portfolio_sharing, portfolio_sharing_changed_at FROM app.profiles "
                    "WHERE user_id = :u", u=p.user_id)[0]  # fmt: skip
    assert row.portfolio_sharing is False and row.portfolio_sharing_changed_at is not None


def test_migration_defaults_existing_accounts_to_private_and_downgrades(fresh_url):
    migrate.upgrade(fresh_url, "app_0011")
    e = sa.create_engine(fresh_url, poolclass=sa.pool.NullPool)
    try:
        with e.begin() as conn:
            uid = make_user(conn)
        migrate.upgrade(fresh_url, "app_0012")
        assert migrate.current(fresh_url) == "app_0012"
        with e.connect() as conn:
            row = conn.execute(sa.text("SELECT portfolio_sharing, portfolio_sharing_changed_at "
                                       "FROM app.profiles WHERE user_id = :u"), {"u": uid}).one()  # fmt: skip
            assert tuple(row) == (False, None)
            for priv in ("SELECT", "UPDATE"):
                assert conn.execute(sa.text(
                    "SELECT has_column_privilege('diski9_app', 'app.profiles', "
                    "'portfolio_sharing', :p)"), {"p": priv}).scalar()  # fmt: skip
            assert not conn.execute(sa.text(
                "SELECT has_table_privilege('diski9_app', 'app.profiles', 'TRUNCATE')")).scalar()  # fmt: skip
        with e.begin() as conn:
            new = make_user(conn)
            assert conn.execute(sa.text("SELECT portfolio_sharing FROM app.profiles "
                                        "WHERE user_id = :u"), {"u": new}).scalar() is False  # fmt: skip
        migrate.downgrade(fresh_url, "app_0011")
        with e.connect() as conn:
            cols = {c["name"] for c in sa.inspect(conn).get_columns("profiles", schema="app")}
        assert "portfolio_sharing" not in cols and "portfolio_sharing_changed_at" not in cols
        migrate.upgrade(fresh_url)  # re-upgrade: everyone private again
        with e.connect() as conn:
            assert not conn.execute(sa.text(
                "SELECT bool_or(portfolio_sharing) FROM app.profiles")).scalar()  # fmt: skip
    finally:
        e.dispose()


# ------------------------------------------------------------------ publication lifecycle
@pytest.fixture
def life(pg_url, request):
    name = "diski9_cp72_" + request.node.name[5:26].replace("-", "_") + "_test"
    eng_, _ = isolated_engine(pg_url, name)
    set_required(eng_, 2)
    yield eng_
    eng_.dispose()
    drop(pg_url, name)


def open_dev_round(engine, op, *, seed, deadline_seconds=25):
    now, sched, config, first = dc.opening_parameters(engine, deadline_seconds)
    code = unique("dev-cp72-")
    snap = dev_snapshot(code, now, first, seed=seed, fixtures=40, spacing=timedelta(minutes=1),
                        config=config)  # fmt: skip
    v = svc.create_round(engine, op, code=code, window_start=snap.window[0],
                         window_end=snap.window[1], development=True,
                         schedule_code=dc.DEV_SCHEDULE, expected_schedule_id=sched.id)  # fmt: skip
    return svc.publish_round(engine, op, v.id, snap, source="development"), snap


def test_results_appear_only_from_the_published_score_set(life):
    engine = life
    op = operator(engine)
    co.ensure_opponents(engine)
    v, snap = open_dev_round(engine, op, seed=7206)
    sharer, private, viewer = principal(engine), principal(engine), principal(engine)
    share(engine, sharer)
    for h in (sharer, private):
        d = drafts.save_draft(engine, h, v.id, keys_excluding(snap), expected_version=0)
        es.confirm_entry(engine, h, v.id, draft_version=d.version, expected_entry_version=0,
                         idempotency_key=unique("cp72-entry-key-"))  # fmt: skip
    computers_enter(engine, v.id)
    sharer_name = q(engine, "SELECT username FROM app.profiles WHERE user_id = :u",
                    u=sharer.user_id)[0].username  # fmt: skip

    # closed, locked and settled but not finalised: no result of any kind is disclosed
    wait_until(engine, v.deadline_at)
    svc.lock_round(engine, svc.SYSTEM, v.id)
    rs.set_result_mode(engine, op, v.id, "synthetic")
    apply_scenario(engine, op, v.id, "all-correct", horizon=timedelta(seconds=2))
    r = q(engine, "SELECT settle_cutoff_at FROM app.rounds WHERE id = :r", r=v.id)[0]
    st.settle_round(engine, op, v.id, as_of=r.settle_cutoff_at + timedelta(seconds=1))
    cl = listed(engine, v.id, viewer)
    ref = ref_of(cl, sharer_name)
    p = open_(engine, v.id, ref, viewer)
    assert p.result is None and all(x.verdict is None and x.score is None for x in p.picks)
    board = leaderboards.weekly_board(engine, v.id, viewer=viewer, include_development=True,
                                      secret=SECRET)  # fmt: skip
    assert all(row.portfolio_ref is None for row in board.rows)  # provisional: no links

    # finalised and published: ranked rows link to eligible portfolios only
    dc._finalise(engine, SimpleNamespace(get=lambda *a: operator(engine)), v.id)
    board = leaderboards.weekly_board(engine, v.id, viewer=viewer, include_development=True,
                                      secret=SECRET)  # fmt: skip
    assert board.state == "final" and board.entries == 22 and board.computer_entries == 20
    by_name = {row.name: row for row in board.rows}
    assert all(by_name[o.display_name].computer is True for o in eng.REGISTRY)
    assert all(by_name[o.display_name].portfolio_ref for o in eng.REGISTRY)
    assert by_name[sharer_name].portfolio_ref == ref and by_name[sharer_name].computer is False
    private_name = q(engine, "SELECT username FROM app.profiles WHERE user_id = :u",
                     u=private.user_id)[0].username  # fmt: skip
    assert by_name[private_name].portfolio_ref is None
    guest = leaderboards.weekly_board(engine, v.id, include_development=True, secret=SECRET)
    assert all(row.portfolio_ref is None for row in guest.rows)  # guests: no links
    assert {row.name for row in guest.rows if row.computer} == {
        o.display_name for o in eng.REGISTRY
    }
    nolink = leaderboards.weekly_board(engine, v.id, viewer=viewer, include_development=True)
    assert all(row.portfolio_ref is None for row in nolink.rows)  # no secret: no links

    published = open_(engine, v.id, ref, viewer)
    score = q(engine, """SELECT rs.rank, rs.gross, rs.points FROM app.round_scores rs
                          JOIN app.score_sets ss ON ss.id = rs.score_set_id
                          JOIN app.entries e ON e.id = rs.entry_id
                         WHERE ss.round_id = :r AND e.user_id = :u""",
              r=v.id, u=sharer.user_id)[0]  # fmt: skip
    res = published.result
    assert (res.rank, res.gross, res.points) == (score.rank, score.gross, score.points)
    assert not res.under_review
    # each pick's verdict is exactly the published settlement's leg (several entries share
    # fixtures with different outcomes, so a scenario cannot make every leg win)
    legs = q(engine, """SELECT es.legs FROM app.entry_settlements es
                         JOIN app.entries e ON e.id = es.entry_id
                        WHERE e.round_id = :r AND e.user_id = :u
                        ORDER BY es.revision DESC LIMIT 1""",
             r=v.id, u=sharer.user_id)[0].legs  # fmt: skip
    stored = {g["position"]: g["verdict"] for g in legs["legs"]}
    assert len(stored) == 9 and {x.position: x.verdict for x in published.picks} == stored

    # championship: computer identification and counts
    cb = leaderboards.championship_board(engine, stream="development", viewer=viewer,
                                         include_development=True)  # fmt: skip
    assert cb.computer_total == 20 and cb.total == 22
    assert {row.name for row in cb.rows if row.computer} == {o.display_name for o in eng.REGISTRY}

    # reopening for correction: still visible (closed), labelled under review, no entry
    # the synthetic results are observed up to two seconds after the deadline (the scenario
    # horizon); the reopening preview and confirmation plan at the database clock, so they
    # are taken only once every observation lies in the past (otherwise one arriving
    # between preview and confirmation changes the plan and the token, as designed)
    last = q(engine, "SELECT max(observed_at) AS last_at FROM app.result_observations")[0].last_at
    wait_until(engine, last + timedelta(seconds=1))
    own = owner(engine)
    imp = corr.preview_reopen(engine, own, v.id)
    corr.reopen_round(engine, own, v.id, reason="cp7.2 check", evidence="test",
                      confirmation=imp.token)  # fmt: skip
    again = open_(engine, v.id, ref, viewer)
    assert again.result is not None and again.result.under_review
    assert again.result.gross == res.gross  # the last published values, not a new run
    late = principal(engine)
    with pytest.raises(ServiceError):
        d = drafts.save_draft(engine, late, v.id, keys_excluding(snap), expected_version=0)
        es.confirm_entry(engine, late, v.id, draft_version=d.version, expected_entry_version=0,
                         idempotency_key=unique("cp72-late-entry-"))  # fmt: skip

    # historical: revocation hides the published portfolio and its link too
    share(engine, sharer, False)
    with pytest.raises(NotFound):
        open_(engine, v.id, ref, viewer)
    board = leaderboards.weekly_board(engine, v.id, viewer=viewer, include_development=True,
                                      secret=SECRET)  # fmt: skip
    assert {row.name: row for row in board.rows}[sharer_name].portfolio_ref is None
