"""§15.76: the test-side championship name helpers (champ_helpers) agree with production
naming (CH-03) at the month and year boundaries in SAST, and the controlled November
instants always name "Championship Nov-26". Pure: no database, no live clock."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from champ_helpers import NOV_26, expected_base_name, published_in_november, sast_day

from diski9.backend.services.championships import base_name

BOUNDARIES = [
    (datetime(2026, 11, 30, 21, 59, 59, tzinfo=UTC), "Championship Nov-26"),  # 23:59:59 SAST
    (datetime(2026, 11, 30, 22, 0, tzinfo=UTC), "Championship Dec-26"),  # 00:00 SAST 1 Dec
    (datetime(2026, 12, 31, 21, 59, 59, tzinfo=UTC), "Championship Dec-26"),
    (datetime(2026, 12, 31, 22, 0, tzinfo=UTC), "Championship Jan-27"),  # the year changes
]


@pytest.mark.parametrize(("at", "name"), BOUNDARIES)
def test_independent_helper_matches_production_at_sast_boundaries(at, name):
    assert expected_base_name(sast_day(at)) == name
    assert base_name(at)[1] == name and base_name(at)[0] == sast_day(at)


def test_controlled_november_instants_never_leave_november():
    times = published_in_november(30)
    assert all(expected_base_name(sast_day(t)) == "Championship Nov-26" for t in times.values())
    assert list(times) == list(range(30)) and min(times.values()) == NOV_26
    assert sorted(times.values()) == list(times.values())  # publication order preserved
