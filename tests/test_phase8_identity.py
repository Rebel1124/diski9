"""Phase 8 identity correction (owner decisions 1-3, register P8-IDENT).

One shared matchup identity for State A and State B Your View context stamps, the
permanent saved-view compatibility rule (another or an unverifiable matchup is kept but
never applied), same-matchup R3 preservation, cached State A forecast identity and the
Weekly Challenge edition record. Synthetic, deterministic stores only; no external
requests. The PostgreSQL side (account views, rounds, review) is in
``tests/backend/test_backend_phase8_identity.py``.
"""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text

from diski9 import matchup
from diski9.app import lab
from diski9.backend.services import your_view as yv
from diski9.db import fixture_history as fh
from diski9.db.engine import alembic_config
from diski9.ingestion.fixtures import store_fixtures
from diski9.screener import goal_model as gm
from diski9.screener import market_baseline as mb

from .factories import T0, fixture_item, seed_competition
from .test_phase8_cp4r import FID, KICK, H, _payload, collect, three
from .test_phase8_cp4r import _clean as _clean  # noqa: F401  (autouse fixture)
from .test_phase8_cp4r import store as store  # noqa: F401  (fixture)
from .test_phase8_option1b import ingest


# ------------------------------------------------------------------ helpers
def state_a(conn, h=1.80, a=1.20):
    """A live State A payload as ``lab_context`` builds it (Goal Model + recorded context)."""
    return {"fixture": {"id": FID, "home": "A", "away": "B"},
            "goal_model": {"available": True, "estimated_goals": {"home": h, "away": a},
                           "probabilities": gm.markets(h, a)},
            "_matchup": fh.load(conn, FID).context()}  # fmt: skip


def state_b(conn, at):
    r = mb.with_baseline(_payload(), mb.resolve(conn, FID, at))
    r["_matchup"] = fh.load(conn, FID).context()
    return r


def state_c(conn):
    return {"fixture": {"id": FID, "home": "A", "away": "B"},
            "goal_model": {"available": False}, "_starting_point_unavailable": "none",
            "_matchup": fh.load(conn, FID).context()}  # fmt: skip


def adjusted(manual_home=0.30, manual_away=-0.20):
    return lab.normalise_state({"manual": {"home": manual_home, "away": manual_away}})


def final(r, state):
    b = lab.breakdown(lab.baseline_rounded(r), state)
    return b["home"]["final"], b["away"]["final"]


def save(r, state, store_=None):
    return lab.store_adjustment(store_ or {}, FID, r, state)


# ================================================================ shared marker
def test_marker_contract_keeps_the_stamp_format():
    m = matchup.marker("39:2026:10:20@2026-01-01T00:00:00+00:00")
    assert len(m) == matchup.MARKER_LEN and int(m, 16) >= 0
    a = matchup.with_marker("1.1|1|1.80|1.20", m)
    b = matchup.with_marker("mi1.1:46ea9206dc25|1|1.55|1.15", m)
    assert a == f"1.1~{m}|1|1.80|1.20" and b == f"mi1.1:46ea9206dc25~{m}|1|1.55|1.15"
    for s in (a, b, "1.1|1|1.80|1.20"):  # the unchanged validation (app and server)
        assert lab.STAMP_RE.match(s) and yv._CONTEXT_RE.match(s)
    assert matchup.with_marker("1.1|1|1.80|1.20", None) == "1.1|1|1.80|1.20"
    assert matchup.stamp_marker(a) == m and matchup.base_stamp(a) == "1.1|1|1.80|1.20"
    with pytest.raises(ValueError):
        matchup.with_marker(a, m)  # never marked twice
    # a malformed suffix is not a marker, so it can never match one
    assert matchup.split_method("1.1~zz") == ("1.1~zz", None)
    assert matchup.stamp_marker("1.1~ABCDEF0123|1|1.80|1.20") is None


def test_malformed_stamps_are_still_refused_by_the_canonical_validation():
    m = matchup.marker("t")
    for bad in (f"1.1~{m}|1|1.8|1.20", f"1.1 ~{m}|1|1.80|1.20", "x" * 33 + "|1|1.80|1.20",
                f"1.1~{m}|1|1.80", f"1.1~{m}|one|1.80|1.20"):  # fmt: skip
        assert not lab.STAMP_RE.match(bad) and not yv._CONTEXT_RE.match(bad)
    with pytest.raises(yv.ValidationFailed):
        yv._check_context(2, f"1.1~{m}|1|1.80|1.20")  # another fixture's stamp


def test_compatibility_requires_equal_markers_in_a_recorded_context():
    m1, m2 = matchup.marker("a"), matchup.marker("b")
    plain = "1.1|1|1.80|1.20"
    assert matchup.compatible(plain, "mi1.1:x|1|1.55|1.15")  # both unmarked: same period
    assert matchup.compatible(f"1.1~{m1}|1|1.80|1.20", f"1.1~{m1}|1|1.90|1.10")
    assert not matchup.compatible(plain, f"1.1~{m1}|1|1.80|1.20")  # identical numbers
    assert not matchup.compatible(f"1.1~{m1}|1|1.80|1.20", f"1.1~{m2}|1|1.80|1.20")
    assert not matchup.compatible(plain, plain, recorded=False)
    assert not matchup.compatible(None, plain)


# ================================================================ history periods
def test_periods_name_each_matchup_period_and_match_the_current_marker(store):
    hist = fh.load(store, FID)
    assert hist.marker() is None and hist.periods()[0]["complete"]
    ingest(store, T0 + H, kickoff=KICK + H)  # a kick-off change is not a new period
    assert fh.load(store, FID).marker() is None and len(fh.load(store, FID).periods()) == 1
    ingest(store, T0 + 2 * H, 20, 10)
    ingest(store, T0 + 3 * H, 10, 20)  # back to the first pairing
    hist = fh.load(store, FID)
    ps = hist.periods()
    assert [p["identity"][2:] for p in ps] == [[10, 20], [20, 10], [10, 20]]
    assert ps[0]["marker"] is None and ps[1]["marker"] != ps[2]["marker"]
    assert ps[2]["marker"] == hist.marker() == matchup.marker(hist.identity_tag())


def test_reason_distinguishes_teams_order_competition_season_and_a_return():
    cur = (39, 2026, 10, 20)

    def periods(*idents):
        return [{"identity": list(i), "complete": k == 0,
                 "marker": None if k == 0 else matchup.marker(str(k))}
                for k, i in enumerate(idents)]  # fmt: skip

    assert matchup.reason(None, cur, periods((39, 2026, 10, 30), cur)) == matchup.TEAMS
    assert matchup.reason(None, cur, periods((39, 2026, 20, 10), cur)) == matchup.REVERSED
    assert matchup.reason(None, cur, periods((40, 2026, 10, 20), cur)) == matchup.COMPETITION
    assert matchup.reason(None, cur, periods((39, 2025, 10, 20), cur)) == matchup.SEASON
    ps = periods(cur, (39, 2026, 20, 10), cur)
    assert matchup.reason(None, cur, ps) == matchup.RETURNED
    assert matchup.reason(ps[1]["marker"], cur, ps) == matchup.REVERSED
    assert matchup.reason(matchup.marker("unknown"), cur, ps) == matchup.UNVERIFIED
    incomplete = [{**ps[0], "complete": False, "marker": matchup.marker("m")}]
    assert matchup.reason(None, cur, incomplete) == matchup.UNVERIFIED  # pre-migration


# ================================================================ State A identity
def test_state_a_stamp_is_unchanged_for_an_unchanged_fixture(store):
    r = state_a(store)
    assert lab.model_context(r) == f"{gm.GOAL_MODEL_VERSION}|{FID}|1.80|1.20"  # legacy form
    saved = save(r, adjusted())
    assert lab.stored_adjustment(saved, FID, state_a(store)) == saved[str(FID)]


def test_state_a_same_matchup_baseline_change_keeps_the_absolute_estimate(store):
    """Owner example (section 9): saved 2.10-1.00 against 1.80-1.20; the baseline moves
    to 1.90-1.10 in the same matchup; the absolute estimate stays 2.10-1.00 (R3)."""
    r = state_a(store, 1.80, 1.20)
    saved = save(r, adjusted(0.30, -0.20))
    assert final(r, saved[str(FID)]) == (2.10, 1.00)
    later = state_a(store, 1.90, 1.10)
    kept = lab.stored_adjustment(saved, FID, later)
    assert kept[lab.KEPT_KEY] and final(later, kept) == (2.10, 1.00)
    assert "has changed since you saved" in lab.adjustment_notice(saved, FID, later)


@pytest.mark.parametrize(
    "home,away,h,a,wording",
    [(20, 10, 1.20, 1.80, "other way round"), (20, 10, 1.80, 1.20, "other way round"),
     (10, 30, 1.80, 1.20, "different pairing of teams")],
    ids=["reversal_new_numbers", "reversal_identical_numbers", "team_change_identical"],
)  # fmt: skip
def test_state_a_saved_view_is_never_applied_to_another_matchup(store, home, away, h, a,
                                                                wording):  # fmt: skip
    r = state_a(store)
    saved = save(r, adjusted())
    ingest(store, T0 + 2 * H, home, away)
    now = state_a(store, h, a)
    assert lab.model_context(now) != lab.model_context(r)  # even with identical numbers
    assert lab.stored_adjustment(saved, FID, now) is None
    assert lab.preserved_estimate(saved, FID, now) is None
    assert saved[str(FID)] == adjusted()  # kept, not deleted or rewritten
    notice = lab.adjustment_notice(saved, FID, now)
    assert wording in notice and "2.10–1.00 goals) is kept but not used" in notice


def test_state_a_return_to_an_earlier_pairing_never_reactivates_the_view(store):
    r = state_a(store)
    saved = save(r, adjusted())
    ingest(store, T0 + 2 * H, 20, 10)
    ingest(store, T0 + 3 * H, 10, 20)
    back = state_a(store)  # identical teams, order and numbers as when saved
    assert lab.model_context(back) != lab.model_context(r)
    assert lab.stored_adjustment(saved, FID, back) is None
    assert "changed back" in lab.adjustment_notice(saved, FID, back)


def test_explicit_new_save_after_a_change_then_r3_within_the_corrected_matchup(store):
    saved = save(state_a(store), adjusted())
    ingest(store, T0 + 2 * H, 20, 10)
    now = state_a(store, 1.20, 1.80)
    assert lab.stored_adjustment(saved, FID, now) is None
    resaved = save(now, adjusted(0.10, 0.10), saved)  # the participant's explicit save
    assert matchup.stamp_marker(resaved[lab.CONTEXT_KEY][str(FID)]) == fh.load(store, FID).marker()
    assert lab.stored_adjustment(resaved, FID, now) == adjusted(0.10, 0.10)
    later = state_a(store, 1.30, 1.70)  # an ordinary baseline change, same corrected matchup
    kept = lab.stored_adjustment(resaved, FID, later)
    assert kept[lab.KEPT_KEY] and final(later, kept) == (1.30, 1.90)
    assert lab.adjustment_notice(resaved, FID, later).startswith("The starting point")


def test_state_a_kickoff_and_venue_changes_keep_the_same_stamp(store):
    saved = save(state_a(store), adjusted())
    ingest(store, T0 + H, kickoff=KICK + 3 * H)
    ingest(store, T0 + 2 * H, kickoff=KICK + 3 * H, venue_id=5)
    assert lab.model_context(state_a(store)) == saved[lab.CONTEXT_KEY][str(FID)]
    assert lab.stored_adjustment(saved, FID, state_a(store)) == adjusted()


def test_goal_model_provenance_is_kept_apart_from_the_matchup(store):
    ingest(store, T0 + H, 20, 10)
    stamp = lab.model_context(state_a(store))
    st = yv.parse_stamp(stamp)
    assert st.base_method == gm.GOAL_MODEL_VERSION and st.marker == fh.load(store, FID).marker()
    assert st.source == yv.GOAL_MODEL and (st.home, st.away) == (1.80, 1.20)
    legacy = yv.parse_stamp(f"{gm.GOAL_MODEL_VERSION}|{FID}|1.80|1.20")
    assert legacy.base_method == legacy.method and legacy.marker is None


# ================================================================ State B identity
def test_state_b_unchanged_stamps_and_fresh_to_historical_continuity(store):
    collect(store, T0, three(), T0 - H)
    fresh = state_b(store, T0 + H)
    assert lab.model_context(fresh) == fresh["_starting_point"]["stamp"]  # unchanged
    saved = save(fresh, adjusted())
    hist_r = state_b(store, T0 + 30 * H)
    assert hist_r["_starting_point"]["freshness"] == mb.HISTORICAL
    assert lab.stored_adjustment(saved, FID, hist_r) == adjusted()


@pytest.mark.parametrize("change", ["kickoff", "venue"])
def test_state_b_kickoff_and_venue_changes_keep_saved_views(store, change):
    collect(store, T0, three(), T0 - H)
    saved = save(state_b(store, T0 + H), adjusted())
    ingest(store, T0 + 2 * H, kickoff=KICK + 5 * H if change == "kickoff" else KICK,
           venue_id=9 if change == "venue" else None)  # fmt: skip
    now = state_b(store, T0 + 3 * H)
    assert now["_starting_point"]["fixture_changed"]
    assert lab.stored_adjustment(saved, FID, now) == adjusted()


@pytest.mark.parametrize("home,away", [(20, 10), (10, 30)], ids=["reversal", "team_change"])
def test_state_b_identical_inputs_for_another_matchup_are_not_compatible(store, home, away):
    collect(store, T0, three(), T0 - H)
    first = state_b(store, T0 + H)
    saved = save(first, adjusted())
    ingest(store, T0 + 2 * H, home, away)
    collect(store, T0 + 3 * H, three(), T0 + 3 * H)  # identical market inputs
    now = state_b(store, T0 + 4 * H)
    sp0, sp1 = first["_starting_point"], now["_starting_point"]
    assert sp0["estimated_goals"] == sp1["estimated_goals"]
    assert sp1["matchup_marker"] == fh.load(store, FID).marker() is not None
    assert lab.stored_adjustment(saved, FID, now) is None


def test_state_b_return_to_an_earlier_pairing(store):
    collect(store, T0, three(), T0 - H)
    saved = save(state_b(store, T0 + H), adjusted())
    ingest(store, T0 + 2 * H, 20, 10)
    ingest(store, T0 + 3 * H, 10, 20)
    collect(store, T0 + 4 * H, three(), T0 + 4 * H)
    back = state_b(store, T0 + 5 * H)
    assert lab.stored_adjustment(saved, FID, back) is None
    assert "changed back" in lab.adjustment_notice(saved, FID, back)


def test_a_payload_without_recorded_context_falls_back_to_the_fit_marker(store):
    """Defence in depth: a State B payload built outside ``lab_context`` still carries the
    resolver's marker, so another matchup can never look unmarked."""
    collect(store, T0, three(), T0 - H)
    first = mb.with_baseline(_payload(), mb.resolve(store, FID, T0 + H))
    saved = save(first, adjusted())
    ingest(store, T0 + 2 * H, 20, 10)
    collect(store, T0 + 3 * H, three(), T0 + 3 * H)
    bare = mb.with_baseline(_payload(), mb.resolve(store, FID, T0 + 4 * H))
    assert "_matchup" not in bare and lab.current_marker(bare) is not None
    assert lab.stored_adjustment(saved, FID, bare) is None
    assert "cannot confirm" in lab.adjustment_notice(saved, FID, bare)


# ================================================================ transitions
def test_state_a_to_b_and_b_to_a_within_a_compatible_matchup(store):
    collect(store, T0, three(), T0 - H)
    a_r, b_r = state_a(store), state_b(store, T0 + H)
    saved_a = save(a_r, adjusted())
    kept = lab.stored_adjustment(saved_a, FID, b_r)  # the Goal Model becomes unavailable
    assert kept[lab.KEPT_KEY] and final(b_r, kept) == final(a_r, adjusted())
    saved_b = save(b_r, adjusted())
    kept = lab.stored_adjustment(saved_b, FID, a_r)  # the Goal Model returns
    assert kept[lab.KEPT_KEY] and final(a_r, kept) == final(b_r, adjusted())


def test_transitions_after_an_incompatible_change_never_carry_the_view(store):
    collect(store, T0, three(), T0 - H)
    saved = save(state_a(store), adjusted())
    ingest(store, T0 + 2 * H, 20, 10)
    collect(store, T0 + 3 * H, three(), T0 + 3 * H)
    assert lab.stored_adjustment(saved, FID, state_b(store, T0 + 4 * H)) is None
    c = state_c(store)  # no starting point at all after the change
    assert lab.stored_adjustment(saved, FID, c) is None
    assert lab.preserved_estimate(saved, FID, c) is None
    assert "other way round" in lab.adjustment_notice(saved, FID, c)


def test_state_c_without_a_change_keeps_the_existing_r3_notice(store):
    saved = save(state_a(store), adjusted())
    c = state_c(store)
    assert lab.preserved_estimate(saved, FID, c)["home"] == 2.10
    assert "no quantitative starting point" in lab.adjustment_notice(saved, FID, c)


def test_unknown_identity_is_never_confirmed(store):
    saved = save(state_a(store), adjusted())
    r = state_a(store)
    r["_matchup"] = {"marker": None, "recorded": False, "identity": None, "periods": []}
    assert lab.stored_adjustment(saved, FID, r) is None
    assert lab.adjustment_notice(saved, FID, r).startswith("We cannot confirm")


def test_an_edit_is_the_only_write_and_reset_is_explicit(store):
    """No render path writes the store: an incompatible view stays until the participant
    adjusts (a new view) or resets."""
    saved = save(state_a(store), adjusted())
    ingest(store, T0 + 2 * H, 20, 10)
    now = state_a(store, 1.20, 1.80)
    before = dict(saved)
    for _ in range(2):
        lab.stored_adjustment(saved, FID, now)
        lab.adjustment_notice(saved, FID, now)
    assert saved == before


# ================================================================ pre-migration history
def _migrated(tmp_path, change_before_migration: bool):
    from alembic import command

    url = f"sqlite:///{tmp_path / 'store.sqlite'}"
    cfg = alembic_config(url)
    command.upgrade(cfg, "0004")
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=ON"))
        seed_competition(conn)
        store_fixtures(conn, [fixture_item(FID, 10, 20, status="NS", kickoff=KICK)], lambda: T0)
        if change_before_migration:
            store_fixtures(conn, [fixture_item(FID, 10, 20, status="NS", kickoff=KICK + H)],
                           lambda: T0 + H)  # fmt: skip
    command.upgrade(cfg, "head")
    return eng


def test_migration_alone_leaves_unchanged_fixture_stamps_unchanged(tmp_path):
    with _migrated(tmp_path, False).connect() as conn:
        r = state_a(conn)
        assert lab.model_context(r) == f"{gm.GOAL_MODEL_VERSION}|{FID}|1.80|1.20"
        legacy = {str(FID): adjusted(), lab.CONTEXT_KEY: {str(FID): lab.model_context(r)}}
        assert lab.stored_adjustment(legacy, FID, r) == adjusted()


def test_pre_migration_changes_make_legacy_views_unverifiable(tmp_path):
    with _migrated(tmp_path, True).connect() as conn:
        r = state_a(conn)
        assert r["_matchup"]["cause"] == "history_unrecorded"
        legacy = {
            str(FID): adjusted(),
            lab.CONTEXT_KEY: {str(FID): f"{gm.GOAL_MODEL_VERSION}|{FID}|1.80|1.20"},
        }
        assert lab.stored_adjustment(legacy, FID, r) is None  # conservative withholding
        assert lab.adjustment_notice(legacy, FID, r).startswith("We cannot confirm")
        # a view saved now belongs to the current (marked) period and keeps R3
        fresh = save(r, adjusted())
        assert lab.stored_adjustment(fresh, FID, state_a(conn, 1.70, 1.30))[lab.KEPT_KEY]


# ================================================================ cached State A forecasts
def _payload_for(conn, home, away):
    return {"fixture": {"id": FID, "competition_id": 39, "season": 2026, "kickoff":
                        KICK.isoformat(), "home": "A", "away": "B"},
            "teams": {"home": {"team_id": home}, "away": {"team_id": away}},
            "goal_model": {"available": True}}  # fmt: skip


def _record_refresh(conn, at):
    """An active cache row for FID verified at ``at`` (what a cache refresh records)."""
    from diski9.db.schema import screener_results
    from diski9.screener.engine import ENGINE_VERSION

    conn.execute(screener_results.insert().values(
        fixture_id=FID, basis="overall", engine_version=ENGINE_VERSION, as_of=at, cutoff=at,
        calculated_at=at, verified_at=at, inputs_hash="0" * 64, limited_data=False,
        payload="{}"))  # fmt: skip


def test_a_cached_forecast_for_another_matchup_is_never_used(store):
    from diski9.app.data import _identity_gate

    results = {"overall": {FID: _payload_for(store, 10, 20)}}
    assert _identity_gate(store, results) == 0 and FID in results["overall"]
    ingest(store, T0 + H, 20, 10)  # before the next cache refresh
    results = {"overall": {FID: _payload_for(store, 10, 20)}}
    assert _identity_gate(store, results) == 1 and FID not in results["overall"]
    # the refreshed payload is computed for the current matchup and is used again. Since
    # CP9.5-D (P9-CP95D-CACHE) "refreshed" must be recorded: a cache refresh within the
    # current matchup period (verified_at at or after its start); without it the payload
    # cannot be told apart from an earlier period's forecast of the same pairing
    results = {"overall": {FID: _payload_for(store, 20, 10)}}
    assert _identity_gate(store, results) == 1  # no refresh recorded in this period
    _record_refresh(store, T0 + 2 * H)
    results = {"overall": {FID: _payload_for(store, 20, 10)}}
    assert _identity_gate(store, results) == 0 and FID in results["overall"]


def test_a_payload_without_recorded_identity_is_kept_only_while_unchanged(store):
    from diski9.app.data import _identity_gate

    bare = {"fixture": {"id": FID, "competition_id": 39, "season": 2026}}
    results = {"overall": {FID: dict(bare)}}
    assert _identity_gate(store, results) == 0
    ingest(store, T0 + H, 20, 10)
    results = {"overall": {FID: dict(bare)}}
    assert _identity_gate(store, results) == 1


def test_screener_and_new_editions_skip_a_stale_payload_until_refreshed(populated):  # noqa: F811
    from diski9.app.data import ScreenerData
    from diski9.challenge.config import BROAD60_432_V1
    from diski9.challenge.roundsheet import build_live_snapshot
    from diski9.screener import cache

    from .test_app import APP_NOW, EPL_FIX

    d = ScreenerData(populated, ttl_seconds=0, clock=lambda: APP_NOW)
    assert EPL_FIX in d.snapshot(force=True).results["overall"]
    with populated.begin() as conn:  # home and away reversed; no cache refresh yet
        store_fixtures(conn, [fixture_item(EPL_FIX, 2, 1, league=39, season=2026,
                                           kickoff=T0 + 3 * 24 * H, status="NS")],
                       lambda: T0 - timedelta(minutes=30))  # fmt: skip
    snap = d.snapshot(force=True)
    assert EPL_FIX not in snap.results["overall"] and snap.stale_identity == 1
    s = build_live_snapshot(populated, T0, T0, T0 + timedelta(days=30), "W", {},
                            config=BROAD60_432_V1)  # fmt: skip
    assert EPL_FIX not in {f.fixture_id for f in s.fixtures}
    assert s.diagnostics["fixtures_with_stale_screener_payload"] == 1
    with populated.begin() as conn:
        cache.refresh(conn, [EPL_FIX], T0, T0)
    snap = d.snapshot(force=True)
    assert snap.stale_identity == 0
    r = snap.results["overall"][EPL_FIX]
    assert (r["teams"]["home"]["team_id"], r["teams"]["away"]["team_id"]) == (2, 1)


def test_new_editions_record_the_matchup_markers_of_their_fixtures(populated):  # noqa: F811
    from diski9.challenge.config import BROAD60_432_V1
    from diski9.challenge.roundsheet import build_live_snapshot
    from diski9.screener import cache

    from .test_app import EPL_FIX

    def build():
        return build_live_snapshot(populated, T0, T0, T0 + timedelta(days=30), "W", {},
                                   config=BROAD60_432_V1, include_unpriced=True)  # fmt: skip

    before = build()
    assert before.matchup == {} and before.matchup_marker(EPL_FIX) == (True, None)
    with populated.begin() as conn:
        store_fixtures(conn, [fixture_item(EPL_FIX, 2, 1, league=39, season=2026,
                                           kickoff=T0 + 3 * 24 * H, status="NS")],
                       lambda: T0 - timedelta(minutes=30))  # fmt: skip
        cache.refresh(conn, [EPL_FIX], T0, T0)
        mark = fh.load(conn, EPL_FIX).marker()
    after = build()
    assert after.matchup == {EPL_FIX: mark}
    # the edition keeps the marker it recorded; the fingerprint ignores it
    assert before.matchup == {}
    assert dataclasses.replace(after, matchup=None).fingerprint == after.fingerprint


def test_guest_adoption_stamps_carry_the_matchup_marker(populated):  # noqa: F811
    from diski9.app.challenge.adopt_ui import _live_stamp
    from diski9.app.data import ScreenerData
    from diski9.screener import cache

    from .test_app import APP_NOW, EPL_FIX

    d = ScreenerData(populated, ttl_seconds=0, clock=lambda: APP_NOW)
    before = _live_stamp(d)(EPL_FIX)
    assert matchup.stamp_marker(before) is None
    with populated.begin() as conn:
        store_fixtures(
            conn,
            [
                fixture_item(
                    EPL_FIX, 2, 1, league=39, season=2026, kickoff=T0 + 3 * 24 * H, status="NS"
                )
            ],
            lambda: T0 - timedelta(minutes=30),
        )
        cache.refresh(conn, [EPL_FIX], T0, T0)
        mark = fh.load(conn, EPL_FIX).marker()
    d.snapshot(force=True)
    after = _live_stamp(d)(EPL_FIX)
    assert matchup.stamp_marker(after) == mark  # a guest view of the earlier pairing never matches


# ================================================================ Weekly Challenge (app side)
def _round(snap_matchup):
    from diski9.backend.devdata import dev_snapshot

    now = T0
    snap = dev_snapshot("dev-ident", now, now + timedelta(hours=2), seed=7, fixtures=3)
    return dataclasses.replace(snap, matchup=snap_matchup)


def test_rolling_portfolio_probabilities_use_only_views_of_the_edition_period():
    from diski9.app.challenge.integration import rolling_personal
    from diski9.app.lab_context import frozen_key

    snap = _round({})
    f = snap.fixtures[0]
    fid = f.fixture_id
    h, a = f.estimated_goals
    plain = f"{gm.GOAL_MODEL_VERSION}|{fid}|{h:.2f}|{a:.2f}"
    st = adjusted()
    research = {str(fid): st, lab.CONTEXT_KEY: {str(fid): plain}}
    assert rolling_personal(snap, research)  # same (unchanged) matchup: used
    m = matchup.marker("later period")
    changed = dataclasses.replace(snap, matchup={fid: m})
    assert not rolling_personal(changed, research)  # the edition records another period
    marked = {str(fid): st, lab.CONTEXT_KEY: {str(fid): matchup.with_marker(plain, m)}}
    assert rolling_personal(changed, marked)  # a view of that period is used
    legacy = dataclasses.replace(snap, matchup=None)
    assert not rolling_personal(legacy, research)  # an unrecorded edition: research withheld
    rk = frozen_key(snap.round_id, fid)
    own = {rk: st, lab.CONTEXT_KEY: {rk: plain}}
    assert rolling_personal(legacy, own)  # the round's own view keeps its identity rule


def test_frozen_round_probabilities_follow_the_edition_marker():
    from diski9.app.challenge.integration import personal_probabilities
    from diski9.app.lab_context import frozen_key

    m = matchup.marker("p")
    snap = _round({})
    f = snap.fixtures[0]
    key = frozen_key(snap.round_id, f.fixture_id)
    h, a = f.estimated_goals
    plain = f"{gm.GOAL_MODEL_VERSION}|{f.fixture_id}|{h:.2f}|{a:.2f}"
    store_ = {key: adjusted(), lab.CONTEXT_KEY: {key: plain}}
    assert personal_probabilities(None, snap, store_)
    marked = dataclasses.replace(snap, matchup={f.fixture_id: m})
    assert not personal_probabilities(None, marked, store_)
    store_m = {key: adjusted(), lab.CONTEXT_KEY: {key: matchup.with_marker(plain, m)}}
    assert personal_probabilities(None, marked, store_m)


def test_frozen_context_is_unchanged_for_editions_without_a_record():
    snap = _round(None)
    f = snap.fixtures[0]
    h, a = f.estimated_goals
    legacy = f"1.0|{f.fixture_id}|{h:.2f}|{a:.2f}"
    assert yv.frozen_context(snap, f.fixture_id, "goal-model-1.0") == legacy
    assert yv.frozen_context(dataclasses.replace(snap, matchup={}), f.fixture_id,
                             "goal-model-1.0") == legacy  # fmt: skip
    m = matchup.marker("q")
    assert yv.frozen_context(
        dataclasses.replace(snap, matchup={f.fixture_id: m}), f.fixture_id, "goal-model-1.0"
    ) == matchup.with_marker(legacy, m)


from .test_app import populated  # noqa: E402,F401  (fixture)
