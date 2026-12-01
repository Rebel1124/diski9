"""Phase 8 CP6.2: the celebration card and its integration (celebration_ui). The card
renders the CP6.1 service's ``Celebration`` (never a calculation of its own); the page
callbacks read the service once per page session on eligible pages only and acknowledge
through the echoed signed token. Synthetic values throughout."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from plotly.utils import PlotlyJSONEncoder

from diski9.app.challenge import celebration_ui as cu
from diski9.app.challenge import persist
from diski9.backend.services import achievements as ac
from diski9.backend.services import celebrations as ce
from diski9.backend.services.common import ValidationFailed
from diski9.challenge import milestones as ms

ASSETS = Path(__file__).resolve().parents[1] / "src" / "diski9" / "app" / "assets"
T0 = datetime(2026, 11, 20, 18, tzinfo=UTC)
R = [UUID(int=i + 1) for i in range(4)]
CH, CH2 = UUID(int=100), UUID(int=101)
F, BB, C = ac.Badge.FOUNDATION_FUNDI, ac.Badge.BALANCED_BRAWLER, ac.Badge.CHALLENGER_CHAMP
DEF = ms.definition_for(date(2026, 11, 20))


def text(component) -> str:
    return json.dumps(component, cls=PlotlyJSONEncoder, ensure_ascii=False)


def rp(i, points, rank=6, shared=False, gross="142.30"):
    return ce.RoundPoints(R[i], f"2026-W{48 + i}", T0 + timedelta(days=7 * i),
                          "Championship Dec-26", points, Decimal(gross), rank, shared)  # fmt: skip


def nb(i, b):
    return ce.NewBadge(R[i], f"2026-W{48 + i}", b)


def nm(points, reached, cid=CH, name="Championship Dec-26"):
    return ce.NewMilestone(cid, name, points, reached, DEF.milestones[reached - 1])


def cel(rounds=(), badges=(), level=None, mstones=()):
    return ce.Celebration("development", tuple(rounds), tuple(badges), level, tuple(mstones),
                          ce.Acked(), {"stream": "development", "sig": "x"})  # fmt: skip


# ------------------------------------------------------------------ the card
def test_points_only():
    t = text(cu.card(cel([rp(0, 115)])))
    for s in ("Congratulations!", "Championship Points Earned", "Round 2026-W48",
              "Championship Dec-26", "Credits returned", "142.30", "Weekly rank", "#6",
              "Points earned", "+115", "View in My Challenge", "Dismiss"):  # fmt: skip
        assert s in t, s
    assert "New badges earned" not in t and "earlier" not in t


def test_a_shared_rank_is_marked():
    t = text(cu.card(cel([rp(0, 150, rank=1, shared=True)])))
    assert "=1" in t and "#1" not in t


def test_badge_only_without_a_points_section():
    t = text(cu.card(cel(badges=[nb(0, F), nb(0, BB)])))
    assert "New Badges Earned" in t and "Foundation Fundi" in t and "Balanced Brawler" in t
    assert "Credits returned" not in t and "Points Earned" not in t
    assert "New badges earned" not in t  # the subheading already says it


def test_badge_chips_show_each_type_once_without_quantities():
    c = cel(badges=[nb(0, F), nb(1, F), nb(2, F), nb(1, C)])
    t = text(cu.card(c))
    assert t.count("Foundation Fundi") == 1 and "Challenger Champ" in t
    assert "×" not in t and "x3" not in t and "(3)" not in t
    assert len(c.badges) == 4  # every award kept for acknowledgement
    assert t.count("cel-chip b-") == 2 and "b-found" in t and "b-chal" in t  # existing colours


def test_level_promotion():
    t = text(cu.card(cel(level=ac.Level.SEMI_PRO)))
    assert "Level Promotion" in t and "Promoted to " in t and "Semi-Pro" in t
    assert "ach-emblem lv-semi" in t  # the existing emblem


def test_milestone():
    t = text(cu.card(cel(mstones=[nm(320, 2)])))
    assert "Championship Milestone Reached" in t and "Stadium Strategist" in t
    assert "Milestone II" in t and "Championship Dec-26 · 320 pts" in t


def test_one_consolidated_card_for_every_type():
    c = cel([rp(1, 115), rp(0, 150)], [nb(0, F), nb(1, BB)], ac.Level.SEMI_PRO,
            [nm(300, 2), nm(150, 1, CH2, "Championship Jan-27")])  # fmt: skip
    t = text(cu.card(c))
    assert t.count("Congratulations!") == 1 and t.count("cel-confetti") == 1
    assert t.count("cel-bit") == 30  # about 30 pieces
    for s in (
        "Championship Points Earned",
        "New badges earned",
        "Level promotion",
        "Milestone reached",
        "Stadium Strategist",
    ):
        assert s in t, s
    # one milestone only (the highest new one); the token still holds both (refinement)
    assert "Terrace Thinker" not in t and "Championship Jan-27" not in t
    assert t.count("cel-row cel-ms") == 1


# ------------------------------------------------------------------ one milestone (refinement)
def test_a_single_pending_milestone():
    c = cel(mstones=[nm(150, 1)])
    assert cu.shown_milestone(c).milestone.name == "Terrace Thinker"
    assert "Terrace Thinker" in text(cu.card(c))


def test_the_highest_new_milestone_is_shown_whatever_the_order():
    """Two championships (authoritative ordinal order, oldest first): Milestone II in
    the older one beats Milestone I in the newer one."""
    c = cel(mstones=[nm(300, 2), nm(150, 1, CH2, "Championship Jan-27")])
    t = text(cu.card(c))
    assert "Stadium Strategist" in t and "Championship Dec-26 · 300 pts" in t
    assert "Terrace Thinker" not in t and "Jan-27" not in t
    c2 = cel(mstones=[nm(150, 1), nm(520, 3, CH2, "Championship Jan-27")])
    assert cu.shown_milestone(c2).championship == "Championship Jan-27"  # III, newer


def test_equal_levels_show_the_most_recent_championship():
    c = cel(mstones=[nm(310, 2), nm(305, 2, CH2, "Championship Jan-27")])
    t = text(cu.card(c))
    assert "Championship Jan-27 · 305 pts" in t and "Championship Dec-26" not in t


def test_the_announcement_names_the_displayed_milestone_only():
    c = cel(mstones=[nm(300, 2), nm(150, 1, CH2, "Championship Jan-27")])
    assert cu.announcement(c) == "Congratulations! Stadium Strategist."


def test_several_unseen_rounds_are_summarised():
    t = text(cu.card(cel([rp(2, 110), rp(1, 125), rp(0, 150)])))
    assert "Round 2026-W50" in t and "+110" in t  # the latest in full
    assert "Also +275 points from 2 earlier rounds" in t
    assert "Also +150 points from 1 earlier round" in text(cu.card(cel([rp(1, 110), rp(0, 150)])))


def test_accessibility_attributes():
    t = text(cu.card(cel([rp(0, 115)])))
    assert '"role": "dialog"' in t and '"aria-modal": "false"' in t
    assert '"aria-labelledby": "cel-title"' in t and '"aria-label": "Dismiss celebration"' in t
    assert t.count('"aria-hidden": "true"') >= 2  # confetti and star are decorative
    live = text(cu.layout())
    assert '"aria-live": "polite"' in live and "sr-only" in live
    assert '"storage_type": "memory"' in live  # nothing participant-specific is kept
    assert cu.announcement(cel([rp(0, 115)], [nb(0, F)])) == (
        "Congratulations! 115 championship points; 1 new badge.")  # fmt: skip


def test_styles_and_keyboard():
    css = (ASSETS / "style.css").read_text()
    block = css[css.index("Phase 8 CP6.2") :]
    assert (
        ".cel-confetti { position: absolute; inset: 0; overflow: hidden; pointer-events: none;"
        in block
    )
    assert "animation: cel-fall 1.5s" in block
    rm = block[block.index("@media (prefers-reduced-motion: reduce)") :]
    assert ".cel-confetti { display: none; }" in rm and "animation: none" in rm
    assert "@media (max-width: 720px)" in block and "bottom: 8px" in block
    js = (ASSETS / "diski9.js").read_text()
    assert 'e.key !== "Escape"' in js and 'getElementById("cel-dismiss")' in js


# ------------------------------------------------------------------ placement
@pytest.mark.parametrize("path, mode, ok", [
    ("/", "research", True), ("/", "builder", False), ("/", None, True),
    ("/challenge/me", None, True), ("/leaderboards", "builder", True), ("/learn", None, True),
    ("/lab", "research", False), ("/nowhere", None, False), ("/challenge", None, False),
])  # fmt: skip
def test_eligible_pages(path, mode, ok):
    assert cu.eligible(path, mode) is ok


def test_the_stream_follows_the_server_setting():
    assert cu.stream_for(True) == "development" and cu.stream_for(False) == "beta"


# ------------------------------------------------------------------ integration
@pytest.fixture
def wired(monkeypatch):
    calls = {"pending": [], "ack": []}
    b = SimpleNamespace(engine=object(), show_development=True)
    who = SimpleNamespace(user_id=UUID(int=7))
    monkeypatch.setattr(persist, "backend_of", lambda s: b)
    monkeypatch.setattr(persist, "participant", lambda s: who)
    monkeypatch.setattr(cu, "_secret", lambda: b"s" * 48)
    result = {"cel": cel([rp(0, 115)]), "error": None}

    def pending(engine, viewer, *, secret, stream, include_development):
        calls["pending"].append((viewer, stream, include_development, secret))
        if result["error"]:
            raise result["error"]
        return result["cel"]

    def acknowledge(engine, viewer, token, *, secret, stream, include_development):
        calls["ack"].append((viewer, token, stream, include_development))
        if result["error"]:
            raise result["error"]

    monkeypatch.setattr(ce, "pending", pending)
    monkeypatch.setattr(ce, "acknowledge", acknowledge)
    return SimpleNamespace(calls=calls, result=result, backend=b, who=who)


def test_home_presents_once_per_page_session(wired):
    card, state, live = cu.present(None, "/", "research", None)
    assert "Congratulations!" in text(card) and live.startswith("Congratulations!")
    assert state == {"checked": True, "token": wired.result["cel"].token, "stream": "development"}
    assert wired.calls["pending"] == [(wired.who, "development", True, b"s" * 48)]
    assert cu.present(None, "/challenge/me", None, state) is None  # not read again
    assert len(wired.calls["pending"]) == 1


def test_excluded_pages_leave_it_pending_for_the_next_eligible_page(wired):
    for path, mode in (("/", "builder"), ("/lab", "research"), ("/", None)):
        assert cu.present(None, path, mode, None) is None
    assert wired.calls["pending"] == []  # nothing read, nothing recorded
    card, state, _ = cu.present(None, "/leaderboards", "builder", None)  # the fallback
    assert card is not None and state["checked"]


def test_nothing_qualifies_or_guests(wired, monkeypatch):
    wired.result["cel"] = None
    assert cu.present(None, "/", "research", None) == (None, {"checked": True}, "")
    monkeypatch.setattr(persist, "participant", lambda s: None)
    assert cu.present(None, "/", "research", None) == (None, {"checked": True}, "")
    assert len(wired.calls["pending"]) == 1  # the guest was never looked up


def test_a_failing_check_never_breaks_the_page(wired):
    wired.result["error"] = RuntimeError("database unavailable")
    assert cu.present(None, "/", "research", None) == (None, {"checked": True}, "")


def test_dismiss_acknowledges_the_echoed_token(wired):
    _, state, _ = cu.present(None, "/", "research", None)
    assert wired.calls["ack"] == []  # displaying acknowledges nothing
    assert cu.acknowledge(None, state) == (None, {"checked": True}, "")
    assert wired.calls["ack"] == [(wired.who, state["token"], "development", True)]


def test_a_failed_acknowledgement_is_reported_honestly(wired):
    _, state, _ = cu.present(None, "/", "research", None)
    wired.result["error"] = ValidationFailed("x", [])
    content, new_state, live = cu.acknowledge(None, state)
    t = text(content)
    assert "couldn't save" in t and "appear again" in t and "Congratulations" not in t
    assert new_state == {"checked": True} and "appear again" in live


def test_no_token_no_acknowledgement(wired):
    assert cu.acknowledge(None, {"checked": True}) == (None, {"checked": True}, "")
    assert wired.calls["ack"] == []
