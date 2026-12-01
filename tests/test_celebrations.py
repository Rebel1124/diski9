"""Phase 8 CP6.1: the celebration rules (services/celebrations.py, pure part). What is new
since the last acknowledgement, monotonic merging, the presented-and-valid intersection,
the silent baseline, and the browser token."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from diski9.backend.services import achievements as ac
from diski9.backend.services import celebrations as ce
from diski9.backend.services.common import ValidationFailed

F, BB, C = ac.Badge.FOUNDATION_FUNDI, ac.Badge.BALANCED_BRAWLER, ac.Badge.CHALLENGER_CHAMP
GG, DD = ac.Badge.GOALS_GURU, ac.Badge.DRAW_DYNAMO
BEG, SEMI, PRO = ac.Level.BEGINNER, ac.Level.SEMI_PRO, ac.Level.PRO
T0 = datetime(2026, 11, 20, 18, tzinfo=UTC)
START = date(2026, 11, 20)
R = [UUID(int=i + 1) for i in range(6)]
CH = UUID(int=100)


def rnd(i, badges=(), *, points=None, review=False):
    pts = None
    if points:
        pts = ce.RoundPoints(R[i], f"R{i}", T0 + timedelta(days=7 * i), "Championship Nov-26",
                             points, Decimal("142.30"), 6, False)  # fmt: skip
    return ce.RoundFacts(R[i], f"R{i}", T0 + timedelta(days=7 * i), tuple(badges), review, pts)


def champ(points, *, review=False, cid=CH):
    return ce.ChampionshipFacts(cid, "Championship Nov-26", START, points, review)


def facts(rounds=(), champs=()):
    rounds = tuple(rounds)
    return ce.Facts(rounds, ac.level_for(ce._counts(rounds)),
                    ac.level_for(ce._counts(r for r in rounds if not r.under_review)),
                    tuple(champs))  # fmt: skip


# ------------------------------------------------------------------ A. points
def test_a_round_with_positive_points_is_new_until_acknowledged():
    f = facts([rnd(0, points=150), rnd(1, points=None)])  # R1: zero / not counted
    assert ce.new_since(f, ce.Acked()).points_rounds == {R[0]}
    assert ce.new_since(f, ce.Acked(frozenset({R[0]}))).points_rounds == frozenset()


def test_a_round_under_review_is_held():
    f = facts([rnd(0, points=150, review=True)])
    assert ce.new_since(f, ce.Acked()).points_rounds == frozenset()


# ------------------------------------------------------------------ B. badges (4C)
def test_badges_are_identified_per_round():
    f = facts([rnd(0, [F, BB]), rnd(1, [F])])
    new = ce.new_since(f, ce.Acked(badges={R[0]: frozenset({F})}))
    assert new.badges == {R[0]: {BB}, R[1]: {F}}  # quantities kept: two awards of F in total


def test_a_restored_badge_is_not_new_but_a_badge_in_another_round_is():
    """4C: three Foundation Fundi acknowledged (R0..R2); a correction retracts R1's; a
    later round R3 earns one: the count is three again, and R3's badge is celebrated."""
    acked = ce.Acked(badges={R[0]: frozenset({F}), R[1]: frozenset({F}), R[2]: frozenset({F})})
    corrected = facts([rnd(0, [F]), rnd(1), rnd(2, [F])])
    assert ce.new_since(corrected, acked).badges == {}  # a retraction celebrates nothing
    later = facts([rnd(0, [F]), rnd(1), rnd(2, [F]), rnd(3, [F])])
    assert ce._counts(later.rounds)[F] == 3  # the highest-count rule would miss it
    assert ce.new_since(later, acked).badges == {R[3]: {F}}
    restored = facts([rnd(0, [F]), rnd(1, [F]), rnd(2, [F])])  # R1's badge restored
    assert ce.new_since(restored, acked).badges == {}


def test_badges_of_a_round_under_review_are_held():
    f = facts([rnd(0, [F, BB, C], review=True)])
    assert ce.new_since(f, ce.Acked()).badges == {}


# ------------------------------------------------------------------ C. level
def test_a_promotion_is_new_and_beginner_never_is():
    assert ce.new_since(facts([rnd(0, [F])]), ce.Acked()).level == BEG  # nothing
    semi = facts([rnd(0, list(ac.BADGES))])
    assert ce.new_since(semi, ce.Acked()).level == SEMI
    assert ce.new_since(semi, ce.Acked(level=SEMI)).level == BEG  # already acknowledged
    assert ce.new_since(semi, ce.Acked(level=PRO)).level == BEG  # retracted and regained


def test_the_level_ignores_rounds_under_review():
    """Aggregates cannot leak a provisional promotion: the badges completing Semi-Pro come
    from a reopened round."""
    f = facts([rnd(0, [F, BB, C]), rnd(1, [GG, ac.Badge.BTTS_BONANZA, DD], review=True)])
    assert f.level == SEMI and f.settled_level == BEG
    assert ce.new_since(f, ce.Acked()).level == BEG


# ------------------------------------------------------------------ D. milestones
@pytest.mark.parametrize("points, reached", [(0, 0), (149, 0), (150, 1), (320, 2), (500, 3)])
def test_milestones_come_from_the_versioned_definition(points, reached):
    assert champ(points).reached == reached


def test_a_milestone_is_new_above_the_highest_acknowledged():
    assert ce.new_since(facts(champs=[champ(149)]), ce.Acked()).milestones == {}  # Armchair
    assert ce.new_since(facts(champs=[champ(320)]), ce.Acked()).milestones == {CH: 2}
    acked = ce.Acked(milestones={CH: 2})
    assert ce.new_since(facts(champs=[champ(310)]), acked).milestones == {}
    assert ce.new_since(facts(champs=[champ(510)]), acked).milestones == {CH: 3}
    # retracted below 300 and regained: not celebrated again
    assert ce.new_since(facts(champs=[champ(300)]), acked).milestones == {}


def test_a_championship_under_review_is_held():
    assert ce.new_since(facts(champs=[champ(320, review=True)]), ce.Acked()).milestones == {}


# ------------------------------------------------------------------ acknowledgement
def test_merge_is_monotonic_and_order_independent():
    a = ce.Acked(frozenset({R[0]}), {R[0]: frozenset({F})}, PRO, {CH: 3})
    b = ce.Acked(frozenset({R[1]}), {R[0]: frozenset({BB}), R[1]: frozenset({F})}, SEMI, {CH: 1})
    m = ce.merge(a, b)
    assert m == ce.merge(b, a)
    assert m.points_rounds == {R[0], R[1]} and m.level == PRO and m.milestones == {CH: 3}
    assert m.badges == {R[0]: {F, BB}, R[1]: {F}}
    assert ce.merge(m, ce.Acked()) == m  # an empty acknowledgement reduces nothing


def test_only_what_was_presented_and_is_still_valid_is_acknowledged():
    f = facts([rnd(0, [F], points=150), rnd(1, [BB], points=115)], [champ(320)])
    shown = ce.Acked(frozenset({R[0]}), {R[0]: frozenset({F})}, BEG, {CH: 1})  # before R1
    got = ce.presented_and_valid(shown, f, ce.Acked())
    assert got.points_rounds == {R[0]} and got.badges == {R[0]: {F}}
    assert got.milestones == {CH: 1}  # the lower of shown (I) and current (II)
    assert ce.new_since(f, ce.merge(ce.Acked(), got)).points_rounds == {R[1]}  # still pending


def test_a_retracted_achievement_is_not_acknowledged():
    shown = ce.Acked(frozenset({R[0]}), {R[0]: frozenset({F})}, SEMI, {CH: 2})
    now = facts([rnd(0)], [champ(140)])  # corrected while the card was open
    got = ce.presented_and_valid(shown, now, ce.Acked())
    assert got == ce.Acked()


def test_the_baseline_takes_everything_current():
    f = facts([rnd(0, [F], points=150), rnd(1, [BB], review=True)], [champ(320)])
    b = ce.baseline(f)
    assert b.points_rounds == {R[0], R[1]} and b.badges == {R[0]: {F}, R[1]: {BB}}
    assert b.milestones == {CH: 2}
    assert ce.new_since(f, b) == ce.Acked(frozenset(), {}, BEG, {})


# ------------------------------------------------------------------ celebration and token
def test_one_consolidated_celebration_newest_round_first():
    f = facts([rnd(0, [F, BB], points=150), rnd(1, [F], points=115)], [champ(320)])
    c = ce._celebration("beta", f, ce.new_since(f, ce.Acked()))
    assert [r.round_id for r in c.rounds] == [R[1], R[0]]
    assert len(c.badges) == 3 and c.badge_types == (F, BB)  # each type once for the chips
    assert c.milestones[0].milestone.name == "Stadium Strategist" and c.milestones[0].points == 320
    assert c.level is None
    assert ce._celebration("beta", f, ce.Acked()) is None


def test_the_token_round_trips_and_is_validated():
    a = ce.Acked(frozenset({R[0]}), {R[0]: frozenset({F, DD})}, SEMI, {CH: 2})
    assert ce.parse_token(ce.to_token("beta", a), "beta") == a


@pytest.mark.parametrize("bad", [
    None, [], {"stream": "official"}, {"stream": "beta", "rounds": ["nope"]},
    {"stream": "beta", "badges": {str(uuid4()): ["gold_star"]}},
    {"stream": "beta", "level": "Legend"},
    {"stream": "beta", "milestones": {str(uuid4()): 0}},
    {"stream": "beta", "milestones": {str(uuid4()): "2"}},
])  # fmt: skip
def test_a_malformed_token_is_refused(bad):
    with pytest.raises(ValidationFailed):
        ce.parse_token(bad, "beta")
