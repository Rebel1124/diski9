"""Phase 8 CP7.2 without a database: the eligibility rule (§7.2 visibility matrix),
references, the Computer label, counts and the read-only portfolio card."""

from __future__ import annotations

import itertools
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from diski9.app.challenge import leaderboards_ui as lbu
from diski9.app.challenge import portfolio_ui as pfu
from diski9.app.icons import ICONS
from diski9.backend.services import portfolios as pf
from diski9.challenge import opponents as eng

SECRET = b"s" * 40


def text_of(component) -> str:
    """All visible text of a Dash component tree."""
    out = []

    def walk(c):
        if c is None:
            return
        if isinstance(c, str | int | float | Decimal):
            out.append(str(c))
            return
        if isinstance(c, list | tuple):
            for x in c:
                walk(x)
            return
        walk(getattr(c, "children", None))

    walk(component)
    return " ".join(out)


# ------------------------------------------------------------------ eligibility
@pytest.mark.parametrize(
    "status,sharing,computer,is_me", list(itertools.product(
        ("active", "suspended", "deleted"), (False, True), (False, True), (False, True)))
)  # fmt: skip
def test_the_eligibility_matrix(status, sharing, computer, is_me):
    expected = is_me or (status == "active" and (computer or sharing))
    assert pf.eligible(status, sharing, computer, is_me) is expected


def test_references_are_keyed_opaque_and_round_scoped():
    r1, r2, e = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    a = pf.ref_for(SECRET, r1, e)
    assert a == pf.ref_for(SECRET, r1, e) and len(a) == pf.REF_LENGTH
    assert a != pf.ref_for(SECRET, r2, e) and a != pf.ref_for(b"t" * 40, r1, e)
    assert str(e) not in a and str(r1) not in a
    with pytest.raises(ValueError):
        pf.ref_for(b"short", r1, e)


def test_viewers_must_be_signed_in_and_onboarded():
    from diski9.backend.auth.permissions import GUEST, Principal

    assert pf.viewer_allowed(None, None) is None
    assert pf.viewer_allowed(None, GUEST) is None
    not_onboarded = Principal(user_id=uuid.uuid4(), onboarded=False)
    assert pf.viewer_allowed(None, not_onboarded) is None  # refused before any query


# ------------------------------------------------------------------ presentation
def test_the_computer_label_has_text_and_the_robot_icon():
    chip = pfu.computer_chip()
    assert "Computer" in text_of(chip) and chip.className == "lb-computer"
    assert "robot" in ICONS
    assert "robot" in json.dumps(chip.to_plotly_json(), default=str)


def test_names_link_only_with_a_reference():
    plain = pfu.name_parts("Gatvol Gary", True, None)
    assert all(getattr(p, "id", None) is None for p in plain if p is not None)
    linked = pfu.name_parts("Gatvol Gary", True, "a" * 20, is_me=False)
    button = linked[1]
    assert button.id == {"t": "lbp-open", "i": "a" * 20} and "Computer" in text_of(linked)
    human = pfu.name_parts("thandi", False, None, is_me=True)
    assert "You" in text_of(human) and "Computer" not in text_of(human)


def test_counts_separate_humans_and_computers():
    assert pfu.counts_text(24, 20) == "24 entries · 4 participants · 20 computer"
    assert pfu.counts_text(21, 20) == "21 entries · 1 participant · 20 computer"
    assert pfu.counts_text(1, 0) == "1 entry · 1 participant · 0 computer"


def _portfolio(computer: str | None, result=None) -> pf.Portfolio:
    o = eng.BY_KEY.get(computer) if computer else None
    picks = tuple(
        pf.Pick(i + 1, b, f"Home{i} v Away{i}", "1X2", "Home win", Decimal("1.85"),
                "won" if result else None, "2-1" if result else None)
        for i, b in enumerate("AAAABBBCC")
    )  # fmt: skip
    return pf.Portfolio(
        round_code="dev-x", stream="development", name=o.display_name if o else "thandi",
        computer=o is not None, family=o.family if o else None, strategy=o.strategy if o else None,
        personality=o.personality if o else None, footnote=eng.FOOTNOTE if o else None,
        is_me=False, submitted_at=datetime(2026, 12, 4, 8, 30, tzinfo=UTC), rolling=True,
        buckets=(("A", "Foundation", 40), ("B", "Balanced", 30), ("C", "Challenger", 20)),
        nine_fold_credits=10, total_credits=100, picks=picks, result=result,
    )  # fmt: skip


def test_a_computer_card_keeps_strategy_and_personality_distinct():
    p = _portfolio("opp06")
    t = text_of(pfu.card(p))
    o = eng.BY_KEY["opp06"]
    assert "Rusk & Research" in t and "Computer" in t
    assert "Strategy" in t and o.strategy in t
    assert "Personality" in t and f"“{o.personality}”" in t
    assert "Computer opponents follow fixed selection rules and have no extra information." in t
    assert "100 virtual (40 / 30 / 20 / 10)" in t and t.count("odds 1.85") == 9
    assert "Results appear here once" in t and "Correct" not in t


def test_a_human_card_has_no_strategy_and_shows_published_results():
    res = pf.PublishedResult(revision=1, under_review=False, round_void=False, status="ranked",
                             rank=3, gross=Decimal("123.45"), net=Decimal("23.45"),
                             recovered=True, points=140)  # fmt: skip
    t = text_of(pfu.card(_portfolio(None, res)))
    assert "Strategy" not in t and "Personality" not in t and "Computer" not in t
    assert "Official result" in t and "Rank #3" in t and "140 pts" in t and "Recovered" in t
    assert t.count("Correct") == 9 and "90 min 2-1" in t
    review = pf.PublishedResult(1, True, False, "ranked", 3, Decimal("123.45"),
                                Decimal("23.45"), True, 140)  # fmt: skip
    assert "under review, no longer definitive" in text_of(pfu.card(_portfolio(None, review)))


def test_every_approved_computer_name_and_text_is_registered():
    assert len(eng.REGISTRY) == 20
    for o in eng.REGISTRY:
        assert o.strategy and o.personality and o.strategy != o.personality
    for word in ("guarantee", "always win", "inside information", "superior"):
        assert all(word not in (o.personality + o.strategy).lower() for o in eng.REGISTRY)


def test_the_leaderboard_secret_is_absent_without_authentication():
    assert lbu.app_secret() is None  # outside a configured server: no references offered
