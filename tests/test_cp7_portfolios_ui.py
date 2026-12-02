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
    button = linked[0]
    assert button.id == {"t": "lbp-open", "i": "a" * 20} and "Computer" in text_of(linked)
    human = pfu.name_parts("thandi", False, None, is_me=True)
    assert "You" in text_of(human) and "Computer" not in text_of(human)
    # the badges follow the name: name, You, Computer (never a "You ·" prefix)
    parts = [x for x in pfu.name_parts("Thandi", True, "c" * 20, is_me=True) if x is not None]
    assert [p.className for p in parts] == ["lb-name lb-pf-link", "lb-you-badge", "lb-computer"]


def test_the_you_badge_has_the_person_icon_and_follows_the_name_on_the_podium():
    badge = pfu.you_badge()
    assert "You" in text_of(badge) and badge.className == "lb-you-badge"
    assert "ic-user" in badge.children[0].className  # the existing person outline icon
    from types import SimpleNamespace

    row = SimpleNamespace(position=1, shared=False, name="Thandi", returned=Decimal("120.00"),
                          computer=False, is_me=True)  # fmt: skip
    other = SimpleNamespace(position=2, shared=False, name="Gatvol Gary",
                            returned=Decimal("110.00"), computer=True, is_me=False)  # fmt: skip
    wb = SimpleNamespace(state="final", round_void=False, page=1, rows=[row, other])
    pod = lbu.weekly_podium(wb)
    blob = str(pod.to_plotly_json()) + repr(pod)
    assert "lb-you-badge" in blob and "lb-computer" in blob


def test_only_the_displayed_portfolio_name_is_selected():
    ids = [
        {"t": "lbp-open", "i": r} for r in ("a" * 20, "b" * 20, "m:" + "a" * 20, "m:" + "b" * 20)
    ]
    plain, sel = pfu.LINK, pfu.LINK + " selected"
    assert pfu.link_classes(ids, None) == [plain] * 4  # nothing displayed: nothing selected
    assert pfu.link_classes(ids, "a" * 20) == [sel, plain, sel, plain]  # desktop and mobile
    assert pfu.link_classes(ids, "m:" + "b" * 20) == [plain, sel, plain, sel]


def test_a_refusal_selects_no_name(monkeypatch):
    monkeypatch.setattr(
        pfu, "_detail", lambda *a: pfu.html.Div("not available", className="ch-ribbon")
    )
    _, shown = pfu.detail_and_shown(None, "development", "dev-x", "a" * 20)
    assert shown is False
    monkeypatch.setattr(pfu, "_detail", lambda *a: pfu.card(_portfolio("opp06")))
    _, shown = pfu.detail_and_shown(None, "development", "dev-x", "a" * 20)
    assert shown is True


def test_counts_separate_humans_and_computers_with_plurals():
    assert pfu.counts_text(23, 20) == "23 entries · 3 humans · 20 computers"
    assert pfu.counts_text(21, 20) == "21 entries · 1 human · 20 computers"
    assert pfu.counts_text(1, 1) == "1 entry · 0 humans · 1 computer"
    assert (pfu.counts_text(23, 20, "ranked participant", "ranked participants")
            == "23 ranked participants · 3 humans · 20 computers")  # fmt: skip
    assert "participants ·" not in pfu.counts_text(23, 20)  # humans are never "participants"


def _listed(monkeypatch, items, private=1):
    from diski9.backend.services import portfolios as pf

    cl = pf.ConfirmedList("dev-x", "development", tuple(items), len(items) + private,
                          len(items) + private - 2, 2, private)  # fmt: skip
    monkeypatch.setattr(pf, "confirmed_list", lambda *a, **k: cl)
    return cl


def test_the_confirmed_list_has_a_collapsed_mobile_expander(monkeypatch):
    from diski9.backend.services import portfolios as pf

    _listed(monkeypatch, [pf.ListedPortfolio("Gatvol Gary", True, "a" * 20),
                          pf.ListedPortfolio("thandi", False, "b" * 20, True)])  # fmt: skip
    sec = pfu.confirmed_section(None, None, "development", None, SECRET, True)
    desk = [
        x
        for x in sec.children
        if getattr(x, "className", "") and "lb-confirmed-desk" in x.className
    ]
    more = [
        x
        for x in sec.children
        if getattr(x, "className", "") and "lb-confirmed-more" in x.className
    ]
    assert len(desk) == 1 and len(more) == 1
    assert not getattr(more[0], "open", False)  # collapsed by default
    closed, opened = more[0].children[0].children
    assert (closed.children, closed.className) == ("Show 2 confirmed portfolios", "when-closed")
    assert (opened.children, opened.className) == ("Hide confirmed portfolios", "when-open")
    ids = []

    def walk(c):
        if isinstance(c, list | tuple):
            for x in c:
                walk(x)
        elif hasattr(c, "children"):
            if getattr(c, "id", None):
                ids.append(c.id["i"])
            walk(c.children)

    walk(sec)
    assert sorted(ids) == sorted(["a" * 20, "b" * 20, "m:" + "a" * 20, "m:" + "b" * 20])  # unique
    t = text_of(sec)
    assert pfu.AWAITING in t and "3 entries · 1 human · 2 computers · 1 not shared" in t
    void = text_of(pfu.confirmed_section(None, None, "development", None, SECRET, True, True))
    assert pfu.DECLARED_VOID in void and "not published" not in void


def test_a_mobile_link_opens_the_same_portfolio(monkeypatch):
    seen = []
    monkeypatch.setattr(pfu, "_detail", lambda s, st, code, ref: seen.append(ref) or "card")
    out = pfu.detail(None, "development", "dev-x", "m:" + "a" * 20)
    assert seen == ["a" * 20] and out.className == "lb-pf-result"
    assert pfu.detail(None, "development", "dev-x", "a" * 20).children == "card"
    monkeypatch.setattr(pfu, "_detail", lambda *a: None)
    assert pfu.detail(None, "development", None, None) is None


def _portfolio(computer: str | None, result=None, verdicts=None) -> pf.Portfolio:
    o = eng.BY_KEY.get(computer) if computer else None
    verdicts = verdicts or (["won"] * 9 if result else [None] * 9)
    picks = tuple(
        pf.Pick(i + 1, b, f"Home{i} v Away{i}", "1X2", "Home win", Decimal("1.85"),
                verdicts[i], "2-1" if result else None)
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


def test_refund_wording_states_a_reason_only_when_the_published_verdicts_show_it():
    res = pf.PublishedResult(1, False, False, "void_refunded", None, Decimal("100.00"),
                             Decimal("0.00"), False, 0)  # fmt: skip
    all_void = text_of(pfu.card(_portfolio(None, res, ["void"] * 9)))
    assert (
        "Refunded · 100 credits returned · not ranked · all nine predictions were void" in all_void
    )
    mixed = text_of(pfu.card(_portfolio(None, res, ["void"] * 8 + ["won"])))
    assert "Refunded · 100 credits returned · not ranked" in mixed
    assert "predictions were void" not in mixed


def test_every_approved_computer_name_and_text_is_registered():
    assert len(eng.REGISTRY) == 20
    for o in eng.REGISTRY:
        assert o.strategy and o.personality and o.strategy != o.personality
    for word in ("guarantee", "always win", "inside information", "superior"):
        assert all(word not in (o.personality + o.strategy).lower() for o in eng.REGISTRY)


def test_the_leaderboard_secret_is_absent_without_authentication():
    assert lbu.app_secret() is None  # outside a configured server: no references offered
