"""Phase 8 CP5.4: Championship Milestones integrated on real PostgreSQL (record §15.77).

Two development championships (two counted rounds each) through the real services:

* A (published 20 Nov 2026): R1 u0 and u1 win (150 each, shared first place); R2 is a
  practice round (three entries; u0 wins but nothing counts); R3 u0 and u5 win (u5 joins
  midway). A: u0 300 (Stadium Strategist), u1 150, u5 150 (Terrace Thinker).
* B (published 25 Nov 2026): R4 u2 wins (150); u0 enters and loses (0, Armchair Analyst).

Milestones are read from the authoritative published standings through the Current card
(``pages.current_championship_card`` over ``leaderboards.championship_board``) and History
(``history_ui.summary`` over ``challenge_history.my_statistics``). Then a completed-
championship correction moves u0 below and back above a threshold, a reopened round keeps
the last published milestone until re-finalisation, and the definition follows each
championship's stored start date. Development and beta stay isolated; personal views stay
private."""

from __future__ import annotations

import json
from dataclasses import fields
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from champ_helpers import (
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
    published_in_november,
    reopen_correct,
    set_required,
    two_all,
    users,
    winner,
)
from plotly.utils import PlotlyJSONEncoder
from svc_helpers import principal

from diski9.app.challenge import history_ui, leaderboards_ui, pages, persist
from diski9.backend.services import challenge_history as ch
from diski9.backend.services import corrections as co
from diski9.backend.services import leaderboards as lb
from diski9.challenge import milestones as ms

DB = "diski9_cp5_milestones_test"
A, B = "Championship Nov-26", "Championship Nov-26 (2)"


def text(component) -> str:
    return json.dumps(component, cls=PlotlyJSONEncoder, ensure_ascii=False)


@pytest.fixture(scope="module")
def world(pg_url):
    eng, _ = isolated_engine(pg_url, DB)
    set_required(eng, 2)
    op = operator(eng)
    u = users(eng, 6)
    others = range(2, 5)
    plan = [
        [(u[0], WIN), (u[1], WIN)] + [(u[i], lose(i)) for i in others] + [(u[5], lose(5))],
        [(u[0], WIN), (u[1], lose(1)), (u[2], lose(2))],  # R2: practice (three entries)
        [(u[0], WIN), (u[5], WIN)] + [(u[i], lose(i)) for i in (1, 2, 3, 4)],  # R3
        [(u[2], WIN), (u[0], lose(0))] + [(u[i], lose(i)) for i in (1, 3, 4)],  # R4: B
    ]
    published = published_in_november(3)
    published[3] = datetime(2026, 11, 25, 8, 0, tzinfo=UTC)  # B starts later in November
    made = build(eng, plan, published=published)
    prepare(eng, op, made, winner)
    for w in made:
        finalise(eng, op, w)
    yield {"engine": eng, "op": op, "u": u, "w": made}
    eng.dispose()
    drop(pg_url, DB)


def who(world, i):
    return principal(world["engine"], user_id=world["u"][i])


def stats(world, i, **kw):
    return ch.my_statistics(world["engine"], who(world, i), stream="development",
                            include_development=True, **kw)  # fmt: skip


def standing(world, i, name):
    return next(s for s in stats(world, i).standings if s.name == name)


def card(world, monkeypatch, i, *, development=True) -> str:
    """The real Current card for participant ``i``, read from PostgreSQL."""
    monkeypatch.setattr(persist, "backend_of", lambda s: SimpleNamespace(
        engine=world["engine"], show_development=development))  # fmt: skip
    monkeypatch.setattr(persist, "participant", lambda s: who(world, i))
    return text(pages.current_championship_card(None, None))


def history(world, i) -> str:
    return text(history_ui.summary(stats(world, i)))


# ------------------------------------------------------------------ A. standings and titles
def test_titles_come_from_the_published_standings(world, monkeypatch):
    eng = world["engine"]
    a = lb.championship_board(eng, stream="development", name=A, include_development=True)
    pts = {r.name: r.points for r in a.rows}
    assert a.status == "completed" and sorted(pts.values(), reverse=True)[:3] == [300, 150, 150]
    for i, name, points, title in [(0, A, 300, "Stadium Strategist"), (1, A, 150, "Terrace Thinker"),
                                   (5, A, 150, "Terrace Thinker"), (2, B, 150, "Terrace Thinker"),
                                   (0, B, 0, "Armchair Analyst")]:  # fmt: skip
        s = standing(world, i, name)
        assert s.points == points  # authoritative published points
        assert ms.progress(s.points, s.start_date).title == title
        assert title in history(world, i)
    # Current (championship B for this stream) and History agree for each participant
    t = card(world, monkeypatch, 2)
    assert "Terrace Thinker" in t and "Milestone I" in t and "150 points to go" in t


def test_practice_rounds_add_no_milestone_points(world):
    s = stats(world, 0)
    assert standing(world, 0, A).points == 300  # R2 (practice, won) adds nothing
    assert s.practice_entries == 1


# ------------------------------------------------------------------ B. lifecycle
def test_a_new_championship_starts_at_armchair_analyst(world, monkeypatch):
    """u0 reached Stadium Strategist in A; nothing carries forward into B."""
    t = card(world, monkeypatch, 0)
    assert B in t and "Armchair Analyst" in t and "ms-now none" in t
    assert "Stadium Strategist" not in t.split("Next")[0]
    h = history(world, 0)
    assert "Stadium Strategist" in h and "Armchair Analyst" in h  # A kept; B starting


def test_a_midway_joiner_uses_the_same_thresholds(world):
    s = standing(world, 5, A)  # u5 entered A from R3 only
    assert (s.points, s.rounds_played) == (150, 2)  # R1 lost, R3 won
    assert ms.progress(s.points, s.start_date).reached.points == 150


def test_completed_championship_shows_the_final_title_without_a_target(world):
    eng = world["engine"]
    a = lb.championship_board(eng, stream="development", name=A, viewer=who(world, 0),
                              include_development=True)  # fmt: skip
    from diski9.app.challenge import components as c

    t = text(c.milestone_strip(a.me.points, a.start_date, completed=a.status == "completed"))
    assert "Stadium Strategist" in t and "Final milestone for this championship" in t
    assert "points to go" not in t


def test_upcoming_stream_shows_no_milestone_component(world, monkeypatch):
    """The beta stream has no championship: no strip, and nothing from development."""
    t = card(world, monkeypatch, 0, development=False)
    assert "first championship begins" in t and "ms-track" not in t and "Analyst" not in t


# ------------------------------------------------------------------ C. versioning
def test_the_definition_follows_each_championships_stored_start_date(world):
    a, b = standing(world, 0, A), standing(world, 2, B)
    assert (a.start_date, b.start_date) == (date(2026, 11, 20), date(2026, 11, 25))
    v2 = ms.Definition("test-v2", date(2026, 11, 23), (
        ms.Milestone("I", 100, "X"), ms.Milestone("II", 200, "Y"), ms.Milestone("III", 400, "Z")),
        "W")  # fmt: skip
    defs = (*ms.DEFINITIONS, v2)  # controlled test definitions; the live list is unchanged
    assert ms.progress(a.points, a.start_date, defs).definition.version == "milestones-v1"
    assert ms.progress(a.points, a.start_date, defs).title == "Stadium Strategist"
    assert ms.progress(b.points, b.start_date, defs).title == "X"  # B started after v2
    assert len(ms.DEFINITIONS) == 1


# ------------------------------------------------------------------ A. corrections
def test_a_completed_championship_correction_moves_the_title_down_and_up(world, monkeypatch):
    eng, op, own = world["engine"], world["op"], owner(world["engine"])
    r3 = world["w"][2]
    correct_all(eng, own, op, r3, two_all)  # R3 corrected: nobody recovers
    a = lb.championship_board(eng, stream="development", name=A, include_development=True)
    assert a.status == "completed"  # its successor commenced: the boundary stays (D-30a)
    s = standing(world, 0, A)
    assert s.points == 150 and ms.progress(s.points, s.start_date).title == "Terrace Thinker"
    assert "Terrace Thinker" in history(world, 0) and "Stadium Strategist" not in history(world, 0)
    correct_all(eng, fresh(eng, own), fresh(eng, op), r3, winner)  # corrected back
    s = standing(world, 0, A)
    assert s.points == 300 and ms.progress(s.points, s.start_date).title == "Stadium Strategist"
    assert "Stadium Strategist" in history(world, 0)


def test_review_keeps_the_last_published_title_until_republished(world, monkeypatch):
    eng, op, own = world["engine"], world["op"], owner(world["engine"])
    r4 = world["w"][3]
    reopen_correct(eng, own, op, r4, [co.CorrectionInput(f, "FT", *two_all(i))
                                      for i, f in enumerate(r4["fixtures"][:9])])  # fmt: skip
    t = card(world, monkeypatch, 2)
    assert "(last published)" in t and "Based on the last published standings." in t
    assert "Terrace Thinker" in t  # the published 150 still stands
    finalise(eng, fresh(eng, op), r4)
    t = card(world, monkeypatch, 2)
    assert "Armchair Analyst" in t and "last published" not in t  # corrected below 150
    assert standing(world, 2, B).points == 0


# ------------------------------------------------------------------ D. isolation and privacy
def test_streams_are_isolated(world):
    beta = ch.my_statistics(world["engine"], who(world, 0), stream="beta")
    assert beta.standings == ()  # development championships never reach beta


def test_personal_views_are_private(world):
    eng = world["engine"]
    assert ch.my_statistics(eng, None, stream="development", include_development=True) is None
    mine = {s.name: s.points for s in stats(world, 1).standings}
    assert mine[A] == 150  # u1 sees only u1's points, never u0's 300
    b = lb.championship_board(eng, stream="development", name=A, viewer=who(world, 1),
                              include_development=True)  # fmt: skip
    assert b.me.points == 150


def test_no_new_public_exposure(world):
    """The public leaderboard row and table carry no milestone data or titles."""
    names = {f.name for f in fields(lb.ChampionshipRow)}
    assert not any("milestone" in n or "title" in n for n in names)
    eng = world["engine"]
    a = lb.championship_board(eng, stream="development", name=A, include_development=True)
    t = text(leaderboards_ui.championship_table(a))
    for title in ("Armchair Analyst", "Terrace Thinker", "Stadium Strategist", "Touchline"):
        assert title not in t
