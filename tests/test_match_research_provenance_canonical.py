"""Canonical stamp goals in State A provenance (CP9.5-A correction, P9-CP95A-STAMP-FIX).

The recorded stamp is ``version|fixture|home|away`` with each baseline goal written to
exactly two decimal places (``lab.model_context`` / Your View: ``f"{x:.2f}"``), so a
baseline of 1.40 is stamped ``1.40``. The provenance check previously compared the stamp
with ``str(Decimal)`` ("1.4") and refused every valid baseline whose rounded goals end
in 0 (found by the refreshed CP9.5-C2 survey: 11 of 53 EPL/PSL estimates). It also
accepted the non-canonical stamp ``...|1.4|...``. These tests pin the canonical form in
both directions; nothing is compared numerically or with a tolerance.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.app.lab import STAMP_RE
from diski9.backend.repositories.match_research import _baseline as stored_baseline
from diski9.backend.services import your_view as yv
from diski9.football_tools import FootballStore
from diski9.football_tools.research_input import prepare_research
from diski9.match_research import sealing
from diski9.match_research.contracts import Baseline
from diski9.match_research.lifecycle import InMemoryRepository, ResearchService
from diski9.match_research.provider import FakeProvider
from diski9.screener import goal_model as gm

from . import football_tools_store as S
from .test_football_tools_analytics import single

V, H = gm.GOAL_MODEL_VERSION, gm.params_hash()
CUTOFF = datetime(2026, 12, 4, 19, 51, tzinfo=UTC)
FID = 1557500


def sp(home: float, away: float) -> dict:
    """A State A starting point as ``lab.starting_point`` returns it (raw model floats)."""
    return {"source": "model", "label": "Diski 9 Goal Model",
            "estimated_goals": {"home": home, "away": away},
            "probabilities": {"home": 0.4, "draw": 0.3, "away": 0.3}}  # fmt: skip


def build(home: float, away: float, fid: int = FID) -> Baseline:
    """The production construction path (``research_input`` calls exactly this)."""
    return Baseline.from_starting_point(sp(home, away), information_cutoff=CUTOFF,
                                        model_provenance=(V, H, fid))  # fmt: skip


# raw model values -> the canonical stamp goals
CASES = [
    pytest.param(1.402927549392721, 1.4092011026888238, "1.40", "1.41", id="home_trailing_zero"),
    pytest.param(1.2714179383667168, 1.0018001220894641, "1.27", "1.00", id="away_whole_number"),
    pytest.param(1.5438963067109752, 1.2961825944758647, "1.54", "1.30", id="away_trailing_zero"),
    pytest.param(1.1012, 1.6049903481283447, "1.10", "1.60", id="both_trailing_zero"),
    pytest.param(2.0, 1.0, "2.00", "1.00", id="both_whole_numbers"),
    pytest.param(0.0, 1.25, "0.00", "1.25", id="zero_goals"),
    pytest.param(1.94, 1.04, "1.94", "1.04", id="ordinary"),
    pytest.param(1.32, 0.94, "1.32", "0.94", id="ordinary_below_one"),
]


@pytest.mark.parametrize(("home", "away", "h", "a"), CASES)
def test_canonical_stamps_are_built_and_accepted(home, away, h, a):
    b = build(home, away)
    assert b.stamp == f"{V}|{FID}|{h}|{a}"
    assert STAMP_RE.match(b.stamp)  # the Match Lab / Your View stamp format
    assert (b.model_version, b.model_params_hash) == (V, H)
    assert b.estimated_goals == {"home": Decimal(h), "away": Decimal(a)}
    parsed = yv.parse_stamp(b.stamp)
    assert parsed is not None and parsed.fixture_id == FID


@pytest.mark.parametrize("text", ["1.4", "1.40"])
def test_both_decimal_spellings_of_the_same_rounded_goal_take_the_canonical_stamp(text):
    """A stored record may hold the goal as "1.4" (``str(Decimal)``); its stamp is still
    the canonical "1.40". The value is identical; only the stamp text is canonical."""
    b = Baseline("A", "model", "Diski 9 Goal Model",
                 {"home": Decimal(text), "away": Decimal("1.05")}, None,
                 f"{V}|{FID}|1.40|1.05", CUTOFF, model_version=V, model_params_hash=H)  # fmt: skip
    assert b.stamp == f"{V}|{FID}|1.40|1.05"


@pytest.mark.parametrize(
    "stamp",
    [
        f"{V}|{FID}|1.4|1.05",  # non-canonical (was accepted before the correction)
        f"{V}|{FID}|1.400|1.05",
        f"{V}|{FID}|01.40|1.05",
        f"{V}|{FID}|1.40|1.05 ",
        f"{V}|{FID}| 1.40|1.05",
        f"{V}|{FID}|+1.40|1.05",
        f"{V}|{FID}|1.40|1.050",
        f"{V}|{FID}|1.40",
        f"{V}|{FID}|1.40|1.05|x",
        f"{V}||1.40|1.05",
        "",
    ],
)
def test_malformed_or_noncanonical_stamps_are_refused(stamp):
    b = build(1.402927549392721, 1.05)
    assert b.stamp == f"{V}|{FID}|1.40|1.05"
    with pytest.raises(ValueError, match="stamp"):
        dataclasses.replace(b, stamp=stamp)


@pytest.mark.parametrize("stamp", [f"{V}|{FID}|1.41|1.05", f"{V}|{FID}|1.40|1.06",
                                   f"{V}|{FID}|1.05|1.40", f"{V}|{FID}|1.39|1.05"])  # fmt: skip
def test_genuinely_different_starting_goals_are_refused(stamp):
    with pytest.raises(ValueError, match="stamp"):
        dataclasses.replace(build(1.40, 1.05), stamp=stamp)


def test_goals_not_rounded_to_hundredths_are_refused_not_rounded():
    """No rounding inside the check: 1.405 is never treated as its 1.40 / 1.41 stamp."""
    for stamp in (f"{V}|{FID}|1.40|1.05", f"{V}|{FID}|1.41|1.05"):
        with pytest.raises(ValueError):
            Baseline("A", "model", "x", {"home": Decimal("1.405"), "away": Decimal("1.05")},
                     None, stamp, CUTOFF, model_version=V, model_params_hash=H)  # fmt: skip


def test_fixture_identity_version_and_parameter_hash_are_still_checked():
    b = build(1.40, 1.10)
    rep = dataclasses.replace
    with pytest.raises(ValueError, match="stamp"):  # fixture identity must be numeric
        rep(b, stamp=f"{V}|fixture|1.40|1.10")
    with pytest.raises(ValueError, match="stamp"):  # the stamp names another version
        rep(b, stamp=f"1.0|{FID}|1.40|1.10")
    with pytest.raises(ValueError, match="stamp"):  # a recorded version the stamp lacks
        rep(b, model_version="1.0")
    with pytest.raises(ValueError, match="malformed"):
        rep(b, model_params_hash="NOT-A-HASH")
    with pytest.raises(ValueError, match="together"):
        rep(b, model_params_hash=None)
    assert build(1.40, 1.10, fid=1600390).stamp == f"{V}|1600390|1.40|1.10"


def test_states_b_and_c_and_legacy_baselines_are_unchanged():
    legacy = dataclasses.replace(build(1.40, 1.10), model_version=None, model_params_hash=None,
                                 stamp=None)  # fmt: skip
    assert legacy.stamp is None and legacy.model_version is None
    b = Baseline.from_starting_point(
        {"source": "market", "label": "Market-implied", "estimated_goals": {"home": 1.4,
         "away": 1.1}, "stamp": "mi1.1:abc|7001|1.40|1.10"}, information_cutoff=CUTOFF)  # fmt: skip
    assert (b.state, b.stamp, b.model_version) == ("B", "mi1.1:abc|7001|1.40|1.10", None)
    c = Baseline.from_starting_point(None, information_cutoff=None, unavailable_reason="none")
    assert (c.state, c.stamp, c.estimated_goals) == ("C", None, None)
    with pytest.raises(ValueError, match="State A only"):
        dataclasses.replace(b, model_version=V, model_params_hash=H)


# ------------------------------------------------- end to end through the store and seal
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("canonical") / "store.sqlite"
    S.build(path)
    return path


def trailing_zero_store(store_path, tmp_path, home=1.4029, away=1.0018):
    """A copy whose cached FIX_A Goal Model estimate rounds to 1.40 / 1.00."""
    path = tmp_path / "tz.sqlite"
    shutil.copy(store_path, path)
    con = sqlite3.connect(path)
    for rid, payload in con.execute(
        "SELECT id, payload FROM screener_results WHERE fixture_id = ? AND superseded_at IS NULL",
        (S.FIX_A,),
    ).fetchall():
        p = json.loads(payload)
        g = p["goal_model"]
        g["estimated_goals"] = {"home": home, "away": away}
        g["lambda_home"], g["lambda_away"] = home, away
        con.execute("UPDATE screener_results SET payload = ? WHERE id = ?", (json.dumps(p), rid))
    con.commit()
    con.close()
    return FootballStore(f"sqlite:///{path}", clock=lambda: S.NOW)


def test_trailing_zero_estimate_is_state_a_through_the_production_builder(store_path, tmp_path):
    st = trailing_zero_store(store_path, tmp_path)
    try:
        res, ctx = prepare_research(st, S.FIX_A)
        assert res.status == "ok", res
        b = ctx.baseline
        assert b.state == "A" and b.stamp == f"{V}|{S.FIX_A}|1.40|1.00"
        assert (b.model_version, b.model_params_hash) == (V, H)
        assert res.data["baseline_source"]["stamp"] == b.stamp
    finally:
        st.dispose()


def test_trailing_zero_run_seals_verifies_and_reloads(store_path, tmp_path):
    st = trailing_zero_store(store_path, tmp_path)
    try:
        res, ctx = prepare_research(st, S.FIX_A)
        svc = ResearchService(InMemoryRepository())
        run = svc.start(user_id="u", assistant="lucy", origin="button", context=ctx,
                        research_input=res.data["research_input"],
                        provider={"provider": "fake"}, requested_at=S.NOW)  # fmt: skip
        run = svc.execute(run.id, FakeProvider(single("A", "home", -0.15)),
                          completed_at=S.NOW + timedelta(minutes=2))  # fmt: skip
        assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
        rec = run.record["baseline"]
        assert rec["stamp"] == f"{V}|{S.FIX_A}|1.40|1.00"
        assert svc.verify(run.id) == []
        assert sealing.digest(run.record) == run.record_hash
        # the PostgreSQL repository's reload path rebuilds the same identity (probabilities
        # are not part of the sealed baseline record)
        again = stored_baseline(sealing.plain(rec))
        ident = ("state", "estimated_goals", "stamp", "model_version", "model_params_hash")
        assert all(getattr(again, k) == getattr(ctx.baseline, k) for k in ident)
    finally:
        st.dispose()
