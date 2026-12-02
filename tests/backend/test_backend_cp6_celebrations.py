"""Phase 8 CP6.1: celebrations against real PostgreSQL, through the real settlement,
finalisation, reopening and correction services (record §15.82). The tests run in order
as one story on this module's own database (development stream, two-round
championships).

* R1 competitive: u0 and u1 win (150 points each, shared first); u2 loses (ranked, zero
  points); the others lose. u1 is an "existing account" (a migration-style pending
  baseline row); u0 is new (no row).
* R2 practice (three entries): u0 wins; nothing counts.
* R3 competitive: u0 wins again (championship A: 300, Stadium Strategist); u3 is refunded.
* R4, R5 competitive (championship B): u0 earns the remaining badge types (X then Y
  portfolio): Semi-Pro.
"""

from __future__ import annotations

import threading

import pytest
import sqlalchemy as sa
from champ_helpers import (
    REFUND,
    WIN,
    build,
    correct_all,
    drop,
    finalise,
    fresh,
    isolated_engine,
    lose,
    operator,
    owner,
    prepare,
    reopen_correct,
    set_required,
    two_all,
    users,
    winner,
)
from pg_helpers import make_user
from svc_helpers import principal

from diski9.backend.auth.permissions import GUEST
from diski9.backend.db import migrate, transaction
from diski9.backend.services import achievements as ac
from diski9.backend.services import celebrations as ce
from diski9.backend.services import corrections as co
from diski9.backend.services import leaderboards as lb
from diski9.backend.services.common import NotFound, ValidationFailed

DB = "diski9_cp6_celebrations_test"
SECRET = b"cp6-test-only-application-secret-0123456789"  # test-only (production: AuthSettings)
F, BB, C = ac.Badge.FOUNDATION_FUNDI, ac.Badge.BALANCED_BRAWLER, ac.Badge.CHALLENGER_CHAMP

HOME4 = tuple((i, "1X2", "HOME") for i in range(4))
X = HOME4 + tuple((i, "OU25", "OVER_2_5") for i in (4, 5, 6)) + ((7, "1X2", "DRAW"),
                                                               (8, "1X2", "DRAW"))  # fmt: skip
Y = HOME4 + tuple((i, "BTTS", "BTTS_YES") for i in (4, 5, 6)) + ((7, "1X2", "AWAY"),
                                                                (8, "1X2", "AWAY"))  # fmt: skip


def res_x(i):
    return (3, 0) if i < 4 else (2, 1) if i < 7 else (1, 1) if i < 9 else (1, 0)


def res_y(i):
    return (2, 0) if i < 4 else (1, 1) if i < 7 else (0, 1) if i < 9 else (1, 0)


@pytest.fixture(scope="module")
def world(pg_url):
    eng, _ = isolated_engine(pg_url, DB)
    set_required(eng, 2)
    yield {"engine": eng, "op": operator(eng), "own": owner(eng), "u": users(eng, 6), "w": {}}
    eng.dispose()
    drop(pg_url, DB)


def who(world, i):
    return principal(world["engine"], user_id=world["u"][i])


def pending(world, i, stream="development", dev=True):
    return ce.pending(world["engine"], who(world, i), secret=SECRET, stream=stream,
                      include_development=dev)  # fmt: skip


def signed(world, i, acked, stream="development"):
    """A presentation token as ``pending`` issues it (two genuine partial presentations)."""
    return ce.sign_token(SECRET, world["u"][i], stream, acked)


def ack(world, i, token, stream="development"):
    return ce.acknowledge(world["engine"], who(world, i), token, secret=SECRET, stream=stream,
                          include_development=True)  # fmt: skip


def row(world, i, stream="development"):
    with world["engine"].connect() as conn:
        return conn.execute(
            sa.text("SELECT * FROM app.celebration_acks WHERE user_id = :u AND stream = :s"),
            {"u": world["u"][i], "s": stream},
        ).one_or_none()


def run(world, code, plan, result_of=winner, **kw):
    made = build(world["engine"], [plan], **kw)
    prepare(world["engine"], world["op"], made, result_of)
    finalise(world["engine"], world["op"], made[0])
    world["w"][code] = made[0]
    return made[0]


def field(world, n=6):
    return [(world["u"][i], lose(i)) for i in range(2, n)]


# ------------------------------------------------------------------ baseline and A, B, D
def test_r1_a_new_participant_is_celebrated_and_an_existing_account_is_baselined(world):
    u = world["u"]
    with transaction(world["engine"]) as conn:  # u1 existed before CP6 (as app_0011 writes it)
        conn.execute(sa.text("INSERT INTO app.celebration_acks (user_id, stream, "
                             "baseline_pending) VALUES (:u, 'development', true)"), {"u": u[1]})  # fmt: skip
    run(world, "R1", [(u[0], WIN), (u[1], WIN)] + field(world))
    c = pending(world, 0)
    assert [(r.round_code, r.points, r.rank, r.shared) for r in c.rounds] == [
        (c.rounds[0].round_code, 150, 1, True)]  # fmt: skip
    assert c.rounds[0].gross > 0 and c.rounds[0].championship
    assert {b.badge for b in c.badges} >= {F} and c.level is None
    assert [(m.reached, m.milestone.name, m.points) for m in c.milestones] == [
        (1, "Terrace Thinker", 150)]  # fmt: skip
    assert row(world, 0) is None  # presenting records nothing
    # the existing account: silently baselined, nothing historical is celebrated
    assert pending(world, 1) is None and row(world, 1).baseline_pending is False
    assert pending(world, 1) is None and len(row(world, 1).points_rounds) == 1
    world["c1"] = c


def test_zero_points_and_guests_get_no_celebration(world):
    c = pending(world, 2)  # ranked, zero championship points
    assert c is None or not c.rounds
    assert ce.pending(world["engine"], GUEST, secret=SECRET, stream="development",
                      include_development=True) is None  # fmt: skip


def test_a_refresh_before_acknowledgement_shows_it_again(world):
    assert pending(world, 0) == world["c1"]


# ------------------------------------------------------------------ practice, refunds
def test_r2_practice_and_r3_refund_are_excluded_and_unseen_rounds_consolidate(world):
    u = world["u"]
    run(world, "R2", [(u[0], WIN), (u[1], lose(1)), (u[2], lose(2))])  # practice
    assert pending(world, 0) == world["c1"]  # practice adds nothing
    run(world, "R3", [(u[0], WIN), (u[3], REFUND)] + [(u[i], lose(i)) for i in (1, 2, 4, 5)])
    c = pending(world, 0)
    r1, r3 = world["w"]["R1"]["round"], world["w"]["R3"]["round"]
    assert [r.round_id for r in c.rounds] == [r3, r1]  # newest first, one card
    assert [(m.reached, m.points) for m in c.milestones] == [(2, 300)]
    assert {b.round_id for b in c.badges} == {r1, r3}
    c3 = pending(world, 3)  # refunded (all nine void): nothing
    assert c3 is None or not c3.rounds


# ------------------------------------------------------------------ acknowledgement
def test_an_edited_token_cannot_acknowledge_an_achievement_that_was_not_presented(world):
    """Review finding 1: the R1 card is open; R3 became available meanwhile; the browser
    adds R3 to the token. The edit breaks the signature: nothing is recorded."""
    r3 = world["w"]["R3"]["round"]
    tampered = {**world["c1"].token, "rounds": sorted([*world["c1"].token["rounds"], str(r3)])}
    with pytest.raises(ValidationFailed):
        ack(world, 0, tampered)
    unsigned = {k: v for k, v in world["c1"].token.items() if k != "sig"}
    with pytest.raises(ValidationFailed):
        ack(world, 0, unsigned)
    assert row(world, 0) is None  # nothing acknowledged
    assert r3 in pending(world, 0).acknowledgement.points_rounds  # still pending


def test_acknowledging_an_older_card_leaves_later_achievements_pending(world):
    """The R1 card stayed open while R3 was published: only R1 is acknowledged."""
    stored = ack(world, 0, world["c1"].token)
    r1, r3 = world["w"]["R1"]["round"], world["w"]["R3"]["round"]
    assert (
        stored.points_rounds == {r1} and stored.milestones == world["c1"].acknowledgement.milestones
    )
    c = pending(world, 0)
    assert [r.round_id for r in c.rounds] == [r3] and {b.round_id for b in c.badges} == {r3}
    assert [m.reached for m in c.milestones] == [2]
    world["c3"] = c


def test_a_correction_before_acknowledgement_retracts_and_restores(world):
    eng, own, op = world["engine"], world["own"], world["op"]
    correct_all(eng, own, op, world["w"]["R3"], two_all)  # nobody recovers in R3
    assert pending(world, 0) is None  # R3 points, badges and Milestone II all retracted
    # the stale card cannot acknowledge what is no longer valid
    ack(world, 0, world["c3"].token)
    assert world["w"]["R3"]["round"] not in set(row(world, 0).points_rounds)
    correct_all(eng, fresh(eng, own), fresh(eng, op), world["w"]["R3"], winner)
    assert pending(world, 0) == world["c3"]  # restored: celebrated (never acknowledged)


def test_a_round_under_review_is_held_with_its_aggregates(world):
    eng, own, op = world["engine"], world["own"], world["op"]
    w = world["w"]["R3"]
    reopen_correct(eng, own, op, w, [co.CorrectionInput(w["fixtures"][0], "FT", 1, 0)])
    assert pending(world, 0) is None  # R3 points, badges and championship A held
    ack(world, 0, world["c3"].token)  # nothing can be acknowledged early
    assert w["round"] not in set(row(world, 0).points_rounds)
    finalise(eng, fresh(eng, op), w)
    assert pending(world, 0) == world["c3"]


def test_after_acknowledgement_nothing_repeats_across_sessions_and_devices(world):
    ack(world, 0, world["c3"].token)
    assert pending(world, 0) is None
    p = principal(world["engine"], user_id=world["u"][0])  # another device and session
    assert ce.pending(world["engine"], p, secret=SECRET, stream="development",
                      include_development=True) is None  # fmt: skip
    assert row(world, 0).milestones == {str(next(iter(world["c3"].acknowledgement.milestones))): 2}


def test_unchanged_republication_and_corrections_after_acknowledgement(world):
    eng, own, op = world["engine"], world["own"], world["op"]
    before = row(world, 0)
    correct_all(eng, own, op, world["w"]["R3"], winner)  # republished, unchanged
    assert pending(world, 0) is None
    correct_all(eng, fresh(eng, own), fresh(eng, op), world["w"]["R3"], two_all)  # down
    assert pending(world, 0) is None
    after = row(world, 0)  # acknowledgement never follows a retraction downwards
    assert (after.points_rounds, after.badges, after.milestones) == (
        before.points_rounds, before.badges, before.milestones)  # fmt: skip
    correct_all(eng, fresh(eng, own), fresh(eng, op), world["w"]["R3"], winner)  # up again
    assert pending(world, 0) is None  # neither R3 nor Milestone II is celebrated twice


def test_acknowledgement_is_monotonic_and_cannot_be_widened(world):
    before = row(world, 0)
    ack(world, 0, signed(world, 0, ce.Acked()))  # a genuine empty presentation
    odd = ce.Acked(frozenset({world["u"][5]}), {}, ac.Level.PRO, {world["u"][4]: 3})
    with pytest.raises(ValidationFailed):  # never issued: refused
        ack(world, 0, ce.to_token("development", odd))
    ack(world, 0, signed(world, 0, odd))  # even if issued: nothing in it is current for u0
    after = row(world, 0)
    assert (after.points_rounds, after.badges, after.level, after.milestones) == (
        before.points_rounds, before.badges, before.level, before.milestones)  # fmt: skip


# ------------------------------------------------------------------ C. level
def test_r4_r5_a_promotion_to_semi_pro(world):
    u = world["u"]
    others = [(u[i], lose(i)) for i in range(1, 6)]
    run(world, "R4", [(u[0], X)] + others, res_x, extra_outcomes=True)
    run(world, "R5", [(u[0], Y)] + others, res_y, extra_outcomes=True)
    c = pending(world, 0)
    assert c.level == ac.Level.SEMI_PRO
    assert ac.my_achievements(world["engine"], who(world, 0), stream="development",
                              include_development=True).level == ac.Level.SEMI_PRO  # fmt: skip
    assert len(c.badges) >= len(c.badge_types)  # every award kept; each type once for chips
    ack(world, 0, c.token)
    assert pending(world, 0) is None and row(world, 0).level == "Semi-Pro"


# ------------------------------------------------------------------ concurrency
def _together(*calls):
    barrier, errors = threading.Barrier(len(calls)), []

    def go(fn):
        try:
            barrier.wait()
            fn()
        except Exception as exc:  # noqa: BLE001 - reported below
            errors.append(exc)

    threads = [threading.Thread(target=go, args=(fn,)) for fn in calls]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors


def test_concurrent_acknowledgements_from_two_devices_keep_both(world):
    """u1 (baselined) wins R6: two devices acknowledge different halves at once."""
    u = world["u"]
    run(world, "R6", [(u[1], WIN)] + [(u[i], lose(i)) for i in (0, 2, 3, 4, 5)])
    c = pending(world, 1)
    a = c.acknowledgement
    rounds_only = signed(world, 1, ce.Acked(points_rounds=a.points_rounds))
    rest = signed(world, 1, ce.Acked(badges=a.badges, milestones=a.milestones))
    _together(lambda: ack(world, 1, rounds_only), lambda: ack(world, 1, rest))
    assert pending(world, 1) is None
    r = row(world, 1)
    assert world["w"]["R6"]["round"] in set(r.points_rounds) and r.badges


def test_concurrent_first_evaluation_and_acknowledgement_are_safe(world):
    """A baseline evaluated twice at once, and two first acknowledgements (no row)."""
    eng = world["engine"]
    with transaction(eng) as conn:
        conn.execute(sa.text("UPDATE app.celebration_acks SET baseline_pending = true, "
                             "points_rounds = '{}', badges = '{}', milestones = '{}' "
                             "WHERE user_id = :u AND stream = 'development'"),
                     {"u": world["u"][1]})  # fmt: skip
    _together(lambda: pending(world, 1), lambda: pending(world, 1))
    r = row(world, 1)
    assert r.baseline_pending is False and world["w"]["R6"]["round"] in set(r.points_rounds)
    assert pending(world, 1) is None
    c = pending(world, 2)  # u2: never acknowledged anything (no row)
    token = c.token if c else signed(world, 2, ce.Acked())
    _together(lambda: ack(world, 2, token), lambda: ack(world, 2, token))
    assert row(world, 2) is not None and pending(world, 2) is None


def test_badges_do_not_depend_on_championship_assignment_or_points(world):
    """Review finding 2 (Phase 7 D-2): badge eligibility ignores championship membership
    and points. R10 is final while the earlier R9 is not, so R10 awaits championship
    assignment (no championship points yet): its badges are celebrated, its points are
    not. Once R9 is final, R10 is counted and its points are celebrated then. (With the
    synthetic offers every badge implies a won bucket and therefore a recovery, so the
    zero-point case itself is covered by the unit tests.)"""
    u, eng, op = world["u"], world["engine"], world["op"]
    plan = [(u[2], WIN)] + [(u[i], lose(i)) for i in (0, 1, 3, 4, 5)]
    r9, r10 = build(eng, [plan, plan])
    prepare(eng, op, [r9, r10], winner)
    finalise(eng, op, r10)
    res = lb.my_round_result(eng, who(world, 2), r10["round"], include_development=True)
    assert res.status == "ranked" and res.counts_toward_championship is None
    c = pending(world, 2)
    assert r10["round"] not in {r.round_id for r in c.rounds}  # no points section yet
    assert (r10["round"], F) in {(b.round_id, b.badge) for b in c.badges}
    finalise(eng, fresh(eng, op), r9)
    c = pending(world, 2)
    assert {r9["round"], r10["round"]} <= {r.round_id for r in c.rounds}  # now counted
    ack(world, 2, c.token)
    assert pending(world, 2) is None


# ------------------------------------------------------------------ isolation and privacy
def test_streams_are_isolated(world):
    assert pending(world, 0, "beta", dev=False) is None
    assert pending(world, 0, "official", dev=False) is None
    with pytest.raises(NotFound):
        pending(world, 0, "development", dev=False)
    with pytest.raises(NotFound):
        ce.acknowledge(world["engine"], who(world, 0), {"stream": "development"}, secret=SECRET,
                       stream="development", include_development=False)  # fmt: skip
    with pytest.raises(ValidationFailed):  # a development presentation is not a beta one
        ce.acknowledge(world["engine"], who(world, 0), signed(world, 0, ce.Acked()),
                       secret=SECRET, stream="beta")  # fmt: skip
    assert row(world, 0, "beta") is None  # development acknowledgements stay there


def test_one_participant_cannot_acknowledge_for_another(world):
    u = world["u"]
    run(world, "R7", [(u[4], WIN)] + [(u[i], lose(i)) for i in (0, 1, 2, 3, 5)])
    c4 = pending(world, 4)
    assert c4 and world["w"]["R7"]["round"] in c4.acknowledgement.points_rounds
    with pytest.raises(ValidationFailed):  # the token is bound to u4
        ack(world, 5, c4.token)
    assert pending(world, 4) == c4
    r5 = row(world, 5)
    assert r5 is None or world["w"]["R7"]["round"] not in set(r5.points_rounds)
    assert ce.acknowledge(world["engine"], GUEST, c4.token, secret=SECRET, stream="development",
                          include_development=True) is None  # fmt: skip
    assert pending(world, 4) == c4


def test_acknowledgements_follow_the_account_lifecycle(world):
    """Hard deletion of an account is not available yet (D-36, retention policy before
    launch; ``username_history`` still blocks it). The table follows ``app.users`` with
    ``ON DELETE CASCADE`` like every other participant-owned table, so the D-36 workflow
    removes it with the account; the runtime role itself can never delete a row."""
    eng = world["engine"]
    with eng.connect() as conn:
        rule = conn.execute(sa.text(
            "SELECT confdeltype FROM pg_constraint WHERE conrelid = "
            "'app.celebration_acks'::regclass AND contype = 'f' AND confrelid = "
            "'app.users'::regclass")).scalar_one()  # fmt: skip
    assert rule == "c"  # cascade
    with transaction(eng) as conn:
        uid = make_user(conn)
    ce.acknowledge(eng, principal(eng, user_id=uid), ce.sign_token(SECRET, uid, "beta", ce.Acked()),
                   secret=SECRET, stream="beta")  # fmt: skip
    with eng.connect() as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM app.celebration_acks WHERE "
                                    "user_id = :u"), {"u": uid}).scalar_one() == 1  # fmt: skip


# ------------------------------------------------------------------ migration
def test_migration_baselines_existing_accounts_and_downgrades_cleanly(fresh_url):
    migrate.upgrade(fresh_url, "app_0010")
    eng = sa.create_engine(fresh_url, poolclass=sa.pool.NullPool)
    try:
        with transaction(eng) as conn:
            live, gone = make_user(conn), make_user(conn)
            conn.execute(sa.text("UPDATE app.users SET status = 'deleted', deleted_at = now() "
                                 "WHERE id = :u"), {"u": gone})  # fmt: skip
        migrate.upgrade(fresh_url, "app_0011")
        assert migrate.current(fresh_url) == "app_0011"

        def rows():
            with eng.connect() as conn:
                return conn.execute(sa.text(
                    "SELECT user_id, stream, baseline_pending FROM app.celebration_acks "
                    "ORDER BY stream")).all()  # fmt: skip

        assert rows() == [(live, s, True) for s in ("beta", "development", "official")]
        with transaction(eng) as conn:  # a later account has no row (empty acknowledgement)
            make_user(conn)
        assert len(rows()) == 3
        migrate.downgrade(fresh_url, "app_0010")
        assert migrate.current(fresh_url) == "app_0010"
        with eng.connect() as conn:
            assert (
                conn.execute(sa.text("SELECT to_regclass('app.celebration_acks')")).scalar() is None
            )
        migrate.upgrade(fresh_url)  # re-upgrade: every existing account baselined again
        assert len(rows()) == 6 and all(r.baseline_pending for r in rows())
    finally:
        eng.dispose()
