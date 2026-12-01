"""Phase 8 CP5.3: Championship Milestones in My Challenge (Current card and History) and the
"How points work" sentence. Rendering from read-service objects (pure; no database). The
PostgreSQL behaviour behind these objects is verified in CP5.4."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from plotly.utils import PlotlyJSONEncoder

from diski9.app.challenge import components as c
from diski9.app.challenge import history_ui as hu
from diski9.app.challenge import leaderboards_ui as lbu
from diski9.app.challenge import pages, persist
from diski9.backend.services import challenge_history as ch
from diski9.backend.services import leaderboards as lb

START = date(2026, 12, 6)
AT = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def text(component) -> str:
    return json.dumps(component, cls=PlotlyJSONEncoder, ensure_ascii=False)


def strip(points, **kw) -> str:
    return text(c.milestone_strip(points, START, **kw))


# ------------------------------------------------------------------ the strip states
def test_zero_points_is_a_neutral_state():
    t = strip(0)
    assert "Armchair Analyst" in t and "ms-now none" in t and "Milestone" not in t.split("Next")[0]
    assert "No milestone yet" not in t
    assert "Terrace Thinker" in t and "at 150 · 150 points to go" in t
    assert '"width": "0.00%"' in t and t.count("ms-tick on") == 0


def test_below_the_first_milestone():
    t = strip(90)
    assert "Armchair Analyst" in t and "60 points to go" in t and '"width": "18.00%"' in t


@pytest.mark.parametrize("points, name, numeral, nxt, to_go, reached", [
    (150, "Terrace Thinker", "I", "Stadium Strategist", "at 300 · 150 points to go", 1),
    (300, "Stadium Strategist", "II", "Touchline Tactician", "at 500 · 200 points to go", 2),
])  # fmt: skip
def test_exact_thresholds_are_reached(points, name, numeral, nxt, to_go, reached):
    t = strip(points)
    assert name in t and f"Milestone {numeral}" in t and nxt in t and to_go in t
    assert t.count("ms-tick on") == reached and t.count("ms-check") == reached


def test_between_milestones():
    t = strip(225)
    assert "Terrace Thinker" in t and "Milestone I" in t and "75 points to go" in t
    assert '"width": "45.00%"' in t  # 225 of 500, proportional


def test_all_three_milestones_reached_and_the_track_capped():
    t = strip(780)
    assert "Touchline Tactician" in t and "Milestone III" in t
    assert "All three milestones reached" in t and "points to go" not in t
    assert '"width": "100.00%"' in t and t.count("ms-tick on") == 3
    assert "500 of 500 milestone points" in t  # visually capped; the points stay 780


def test_markers_are_proportional_and_labelled():
    t = strip(0)
    for left in ("30.00%", "60.00%", "100.00%"):
        assert f'"left": "{left}"' in t
    for label in ('"I"', '"II"', '"III"', '"150"', '"300"', '"500"'):
        assert label in t


def test_reached_markers_never_rely_on_colour_alone():
    t = strip(300)
    assert t.count("ic-check") == 2  # a check mark in each reached marker
    assert "Stadium Strategist reached; next Touchline Tactician at 500" in t  # text label


def test_completed_championship_suggests_no_further_target():
    t = strip(410, completed=True)
    assert "Stadium Strategist" in t and "Final milestone for this championship" in t
    assert "Next:" not in t and "points to go" not in t
    t0 = strip(90, completed=True)
    assert "Armchair Analyst" in t0 and "No milestone in this championship" in t0
    assert "Next:" not in t0


def test_under_review_uses_the_last_published_standings():
    assert "Based on the last published standings." in strip(300, review=True)
    assert "last published" not in strip(300)


# ------------------------------------------------------------------ the Current card
def board(**kw) -> lb.ChampionshipBoard:
    me = lb.ChampionshipRow(4, False, "dsg", 6, 4, 2, 225, Decimal("0.67"), True)
    base = lb.ChampionshipBoard(
        stream="beta", name="Championship Dec-26", status="in_progress", start_date=START,
        counted_rounds=6, rounds_required=10, under_review=False, review_reasons=(),
        corrected_after_completion=False, corrected_with_fewer_rounds=False, version=6,
        published_at=AT, champions=(), no_champion=False, pending_assignment=0, rows=(me,),
        total=1, page=1, pages=1, page_size=1, me=me, me_page=1, me_status="ranked",
        championships=(),
    )  # fmt: skip
    return replace(base, **kw)


@pytest.fixture
def card(monkeypatch):
    def render(cb):
        monkeypatch.setattr(
            persist, "backend_of", lambda s: SimpleNamespace(engine=None, show_development=False)
        )
        monkeypatch.setattr(persist, "participant", lambda s: object())
        monkeypatch.setattr(lb, "championship_board", lambda *a, **k: cb)
        return text(pages.current_championship_card(None, None))

    return render


def test_the_card_shows_the_milestone_strip_without_repeating_points(card):
    t = card(board())
    assert "ms-head" in t and "Terrace Thinker" in t and "75 points to go" in t
    assert t.count("225 pts") == 1  # the points stay in the existing box only


def test_no_milestone_component_before_a_championship_starts(card):
    t = card(board(name=None, status=None, start_date=None, me=None, me_status=None))
    assert "first championship begins" in t and "ms-head" not in t and "ms-track" not in t


def test_no_ranked_round_yet_is_neutral(card):
    t = card(board(me=None, me_status="not_entered"))
    assert "Armchair Analyst" in t and "ms-now none" in t and "150 points to go" in t


def test_completed_and_under_review_states_on_the_card(card):
    done = card(board(status="completed", counted_rounds=10))
    assert "Final milestone for this championship" in done and "points to go" not in done
    review = card(board(under_review=True))
    assert "(last published)" in review and "Based on the last published standings." in review


# ------------------------------------------------------------------ History
def stats(standings) -> ch.PersonalStats:
    return ch.PersonalStats(
        stream="beta", scope=None, counted_rounds=4, played=3, missed=1, recoveries=3,
        recovery_rate=Decimal("1.0000"), qualifying_top10=1, allocated=Decimal("300.00"),
        returned=Decimal("412.60"), net=Decimal("112.60"), roi=Decimal("0.3753"),
        refunded_entries=0, void_rounds=0, not_counted_entries=0, awaiting_results=0,
        practice_entries=0, practice_recoveries=0, under_review=False, standings=standings,
        allocation_series=(), points_championship=None, points_series=(),
    )  # fmt: skip


def test_history_shows_each_championships_own_milestone():
    t = text(hu.summary(stats((
        ch.ChampionshipStanding("Championship Dec-26", "in_progress", 3, False, 210, 4, START),
        ch.ChampionshipStanding("Championship Oct-26", "completed", 4, False, 520, 10,
                                date(2026, 10, 3)),
        ch.ChampionshipStanding("Championship Aug-26", "completed", 11, False, 135, 9,
                                date(2026, 8, 1)),
    ))))  # fmt: skip
    assert "Terrace Thinker" in t and "Touchline Tactician" in t
    assert "Armchair Analyst" in t and "ms-chip none" in t  # muted starting title
    assert t.count("ms-chip") == 3 and "No milestone" not in t


def test_history_line_without_a_ranked_round_has_no_milestone_chip():
    t = text(hu.summary(stats((ch.ChampionshipStanding(
        "Championship Dec-26", "in_progress", None, False, None, None, START),))))  # fmt: skip
    assert "no ranked round yet" in t and "ms-chip" not in t


def test_history_without_a_start_date_is_unchanged():
    t = text(hu.summary(stats((ch.ChampionshipStanding(
        "Championship Nov-26", "in_progress", 7, False, 300, 3),))))  # fmt: skip
    assert "300 pts" in t and "ms-chip" not in t


# ------------------------------------------------------------------ How points work
def test_how_points_work_explains_milestones():
    t = text(lbu.rules())
    assert ("Championship milestones are personal achievements shown in My Challenge. They "
            "do not award additional points or affect rankings.") in t  # fmt: skip
