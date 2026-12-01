"""Phase 8 CP5.2: the Championship Milestones calculation (challenge/milestones.py).
Inclusive thresholds, the highest milestone reached, the next milestone and points
remaining, the visually capped track, and prospective versioning by championship start
date."""

from __future__ import annotations

from datetime import date

import pytest

from diski9.challenge import milestones as ms
from diski9.challenge.scoring import POINTS_150_75_V2

START = date(2026, 12, 6)


def test_the_approved_definition():
    d = ms.definition_for(START)
    assert d.version == "milestones-v1"
    assert [(m.numeral, m.points, m.name) for m in d.milestones] == [
        ("I", 200, "Terrace Thinker"),
        ("II", 400, "Stadium Strategist"),
        ("III", 600, "Touchline Tactician"),
    ]
    assert d.top == 600


@pytest.mark.parametrize(
    "points, reached, nxt, remaining",
    [
        (0, None, "I", 200),
        (1, None, "I", 199),
        (199, None, "I", 1),
        (200, "I", "II", 200),  # inclusive
        (201, "I", "II", 199),
        (310, "I", "II", 90),  # between thresholds
        (399, "I", "II", 1),
        (400, "II", "III", 200),
        (401, "II", "III", 199),
        (599, "II", "III", 1),
        (600, "III", None, None),
        (601, "III", None, None),
        (1500, "III", None, None),  # the maximum championship points
    ],
)
def test_thresholds_are_inclusive(points, reached, nxt, remaining):
    p = ms.progress(points, START)
    assert (p.reached.numeral if p.reached else None) == reached
    assert (p.next.numeral if p.next else None) == nxt
    assert p.remaining == remaining
    assert p.all_reached is (nxt is None)
    assert p.points == points  # championship points are never altered


def test_the_maximum_championship_points_reach_every_milestone():
    top = POINTS_150_75_V2.max_championship_points
    assert top == 1500
    p = ms.progress(top, START)
    assert p.all_reached and p.track_points == 600 and p.points == 1500


@pytest.mark.parametrize("points, track", [(0, 0), (250, 250), (600, 600), (900, 600)])
def test_the_track_is_proportional_and_capped_at_the_top_threshold(points, track):
    assert ms.progress(points, START).track_points == track


def test_markers_report_reached_milestones():
    p = ms.progress(400, START)
    assert [p.is_reached(m) for m in p.definition.milestones] == [True, True, False]


def test_version_one_covers_every_start_date():
    for d in (date(1, 1, 1), date(2026, 1, 1), date(2026, 12, 6), date(2099, 12, 31)):
        assert ms.definition_for(d).version == "milestones-v1"


V2 = ms.Definition("test-v2", date(2027, 6, 1), (
    ms.Milestone("I", 250, "A"), ms.Milestone("II", 500, "B"), ms.Milestone("III", 750, "C")))  # fmt: skip


def test_a_later_version_applies_prospectively_only():
    defs = (*ms.DEFINITIONS, V2)
    assert ms.definition_for(date(2027, 5, 31), defs).version == "milestones-v1"
    assert ms.definition_for(date(2027, 6, 1), defs).version == "test-v2"  # on the date
    assert ms.definition_for(date(2028, 1, 1), defs).version == "test-v2"


def test_historical_recognition_is_preserved_after_a_new_version():
    """A championship that started under v1 keeps v1, even when re-evaluated after a
    correction once v2 exists; a later championship uses v2."""
    defs = (*ms.DEFINITIONS, V2)
    old, new = date(2026, 12, 6), date(2027, 7, 1)
    assert ms.progress(450, old, defs).reached.name == "Stadium Strategist"
    assert ms.progress(430, old, defs).reached.name == "Stadium Strategist"  # corrected down
    assert ms.progress(390, old, defs).reached.name == "Terrace Thinker"  # below 400 now
    assert ms.progress(450, new, defs).reached.name == "A"


@pytest.mark.parametrize(
    "defs",
    [
        (),
        (V2, *ms.DEFINITIONS),  # out of date order
        (ms.DEFINITIONS[0], ms.DEFINITIONS[0]),  # duplicate date
        (
            ms.Definition(
                "bad", date.min, (ms.Milestone("I", 400, "x"), ms.Milestone("II", 200, "y"))
            ),
        ),
        (ms.Definition("bad", date.min, ()),),
    ],
)
def test_invalid_definitions_are_refused(defs):
    with pytest.raises(ValueError):
        ms.definition_for(START, defs)


def test_a_start_date_before_every_definition_is_refused():
    with pytest.raises(ValueError):
        ms.definition_for(date(2027, 1, 1), (V2,))


@pytest.mark.parametrize("bad", [-1, 1.5, None, True])
def test_points_must_be_a_non_negative_integer(bad):
    with pytest.raises(ValueError):
        ms.progress(bad, START)


def test_the_calculation_is_deterministic():
    assert [ms.progress(p, START) for p in range(0, 1501, 25)] == [
        ms.progress(p, START) for p in range(0, 1501, 25)
    ]
