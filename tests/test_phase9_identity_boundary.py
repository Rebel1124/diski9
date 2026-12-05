"""Lucy compatibility boundary after the Phase 8 identity correction (P8-IDENT,
integration record P9-INTEG-P8), as made permanent by CP9.5-D (P9-CP95D-IDENT): live
research is never built from a cached baseline computed for another matchup (or an
earlier period of the same pairing), and a fixture whose matchup identity history starts
late is researched only from a baseline of its current uninterrupted period, recorded
under ``research.stamp/2`` with the period's marker (the temporary blanket refusal is
replaced). The full CP9.5-D coverage is in ``tests/test_phase9_cp95d.py``. Synthetic
store only.
"""

from __future__ import annotations

import shutil
from datetime import timedelta

import pytest

from diski9.backend.services import your_view as yv
from diski9.db import make_engine
from diski9.football_tools import FootballStore, research_context
from diski9.ingestion.fixtures import store_fixtures
from diski9.owner_tools.tools import _stamp_info
from diski9.screener import cache
from tests.factories import fixture_item

from . import football_tools_store as S


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("football") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def copy_path(store_path, tmp_path):
    dst = tmp_path / "copy.sqlite"
    shutil.copy(store_path, dst)
    return dst


def _reverse(path, *, refresh: bool):
    eng = make_engine(f"sqlite:///{path}")
    when = S.NOW - timedelta(hours=1)
    with eng.begin() as conn:
        store_fixtures(conn, [fixture_item(S.FIX_A, S.CHELSEA, S.LIVERPOOL, league=S.EPL,
                                           season=2026, kickoff=S.NOW + 3 * S.DAY,
                                           status="NS")], lambda: when)  # fmt: skip
        if refresh:
            cache.refresh(conn, [S.FIX_A], when, when)
    eng.dispose()


def _context(path):
    st = FootballStore(f"sqlite:///{path}", clock=lambda: S.NOW)
    try:
        return research_context(st, S.FIX_A)
    finally:
        st.dispose()


def test_unchanged_fixture_keeps_its_research_context(copy_path):
    res = _context(copy_path)
    assert res.status == "ok" and res.data["state"] == "A"


def test_a_cached_baseline_of_another_matchup_is_invalid(copy_path):
    _reverse(copy_path, refresh=False)  # the cache still describes Liverpool v Chelsea
    res = _context(copy_path)
    assert res.status == "unavailable" and res.reason == "baseline_invalid"
    assert res.data["baseline_condition"] == "invalid"


def test_a_late_starting_identity_is_researched_from_its_current_period(copy_path):
    _reverse(copy_path, refresh=True)  # recomputed for Chelsea v Liverpool
    res = _context(copy_path)
    assert res.status == "ok" and res.data["state"] == "A"  # no blanket refusal (CP9.5-D)
    src = res.data["baseline_source"]
    assert src["stamp_contract"] == "research.stamp/2" and src["matchup_marker"]
    assert src["stamp"].split("|")[0] == f"1.1~{src['matchup_marker']}"
    m = res.data["research_input"]["baseline"]["matchup"]
    assert m["history"] == "identity_changed" and m["period_start"]


def test_owner_tools_report_the_methodology_without_the_marker():
    info = _stamp_info("1.1~0123456789|42|1.80|1.20")
    assert info["method"] == "1.1" and info["matchup_marker"] == "0123456789"
    legacy = _stamp_info("1.1|42|1.80|1.20")
    assert legacy["method"] == "1.1" and legacy["matchup_marker"] is None
    assert yv.parse_stamp("mi1.1:abc~0123456789|42|1.55|1.15").base_method == "mi1.1:abc"
