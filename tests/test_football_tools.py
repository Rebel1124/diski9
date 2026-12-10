"""CP9.4-A football tools: resolution, facts, coverage, temporal rules, State A/B/C
research context and parity with the existing Match Lab services.

All tests use the deterministic synthetic store in ``football_tools_store`` (real
migrations, ingestion, odds reconciliation and cache refresh), opened read-only.
"""

from __future__ import annotations

import json
import shutil
from datetime import timedelta

import pytest
from sqlalchemy import update

from diski9.db import make_engine
from diski9.db.schema import fixtures, screener_results
from diski9.football_tools import (
    CONVERSATIONAL_TOOLS,
    STATUSES,
    FootballStore,
    StoreError,
    fixture_facts,
    head_to_head,
    research_context,
    resolve_fixture,
    resolve_team,
    standings,
    store_coverage,
    team_matches,
)
from diski9.football_tools import store as store_mod
from diski9.football_tools.envelope import ToolResult
from diski9.match_research.projection import MARKET_KEYS, InputError, build_research_input

from . import football_tools_store as S


@pytest.fixture(autouse=True)
def _ucl_research_switch_off(monkeypatch):
    """These tests use the Champions League as the hidden competition. Since CP4C
    (P8-CP4C-ENABLE) the owner has enabled it for research, so the precondition is set
    explicitly here: its switch off in this module only (the production switch is
    unchanged and is exercised by the visibility test)."""
    import dataclasses

    from diski9 import leagues

    off = {**leagues.EUROPEAN_COMPETITIONS}
    off[2] = dataclasses.replace(off[2], research_enabled=False)
    monkeypatch.setattr(leagues, "EUROPEAN_COMPETITIONS", off)


DAY = timedelta(days=1)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("football") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture(scope="module")
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


@pytest.fixture
def copy_path(store_path, tmp_path):
    """A private copy for tests that change the stored data before reading."""
    dst = tmp_path / "copy.sqlite"
    shutil.copy(store_path, dst)
    return dst


def _writer(path):
    return make_engine(f"sqlite:///{path}")


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k).lower()
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


# ------------------------------------------------------------------ envelope
def test_status_vocabulary_is_closed_and_staleness_is_not_a_status():
    assert STATUSES == ("ok", "unavailable", "ambiguous", "not_found", "refused")
    with pytest.raises(ValueError):
        ToolResult("stale", reason="x")
    with pytest.raises(ValueError):
        ToolResult("refused")  # a non-ok result needs a reason


def test_model_view_excludes_internal_provenance(store):
    r = team_matches(store, S.LIVERPOOL)
    assert r.provenance and "provenance" not in r.model_view()
    json.dumps(r.model_view())  # JSON-ready


def test_conversational_tools_exclude_the_research_service():
    assert "research_context" not in CONVERSATIONAL_TOOLS
    assert set(CONVERSATIONAL_TOOLS) == {
        "resolve_team", "resolve_fixture", "team_matches", "head_to_head", "standings",
        "fixture_facts", "store_coverage",
        "team_ratings",
    }  # fmt: skip


def test_store_refuses_non_sqlite_and_missing_files(tmp_path):
    with pytest.raises(StoreError):
        FootballStore("postgresql+psycopg://u:p@h/db")
    with pytest.raises(StoreError):
        FootballStore("sqlite:///:memory:")
    with pytest.raises(StoreError):
        FootballStore(f"sqlite:///{tmp_path / 'absent.sqlite'}")
    assert not (tmp_path / "absent.sqlite").exists()  # never created


# ------------------------------------------------------------------ resolution
@pytest.mark.parametrize(
    ("query", "team", "how"),
    [
        ("Liverpool", "Liverpool", "name"),
        ("liverpool fc", "Liverpool", "name"),
        ("Spurs", "Tottenham", "alias"),
        ("Man Utd", "Manchester United", "alias"),
        ("chiefs", "Kaizer Chiefs", "alias"),
        ("Bucs", "Orlando Pirates", "alias"),
        ("40", "Liverpool", "id"),
    ],
)
def test_exact_and_alias_team_resolution(store, query, team, how):
    r = resolve_team(store, query)
    assert r.status == "ok" and r.data["team"] == team and r.data["match"] == how


def test_ambiguous_and_fuzzy_teams_need_confirmation(store):
    r = resolve_team(store, "Manchester")
    assert r.status == "ambiguous" and r.reason == "several_teams_match"
    assert {c["team"] for c in r.data["candidates"]} == {"Manchester United", "Manchester City"}
    r = resolve_team(store, "Liverpol")  # misheard / misspelt
    assert r.status == "ambiguous" and r.reason == "confirmation_required"
    assert [c["team"] for c in r.data["candidates"]] == ["Liverpool"]


def test_team_codes_resolve_only_when_unique(copy_path):
    from diski9.db.schema import teams

    eng = _writer(copy_path)
    with eng.begin() as conn:
        conn.execute(update(teams).where(teams.c.id == S.LIVERPOOL).values(code="LIV"))
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    assert resolve_team(st, "LIV").data["match"] == "code"


def test_hidden_competition_teams_and_fixtures_are_not_reachable(store):
    assert resolve_team(store, "Real Madrid").status == "not_found"  # UCL only, switch off
    assert resolve_fixture(store, str(S.FIX_UCL)).status == "not_found"
    assert fixture_facts(store, S.FIX_UCL).status == "not_found"
    assert research_context(store, S.FIX_UCL).status == "not_found"
    assert standings(store, S.UCL).status == "not_found"
    upcoming = team_matches(store, S.LIVERPOOL, direction="upcoming")
    assert S.FIX_UCL not in [m["fixture_id"] for m in upcoming.data["matches"]]
    sched = fixture_facts(store, S.FIX_A).data["schedules"]["home"]
    assert all(m["competition"] != "UEFA Champions League" for m in sched["previous_14_days"])
    assert all(m["fixture_id"] != S.FIX_UCL for m in sched["previous_14_days"])
    assert "UEFA Champions League" not in json.dumps(store_coverage(store).model_view())


def test_fixture_resolution(store):
    r = resolve_fixture(store, "Liverpool v Chelsea")
    assert r.status == "ok" and r.data["fixture_id"] == S.FIX_A
    r = resolve_fixture(store, "Chiefs vs Pirates")
    assert r.status == "ok" and r.data["fixture_id"] == S.FIX_PSL
    # one team with two upcoming fixtures: never silently pick the first
    r = resolve_fixture(store, "Liverpool")
    assert r.status == "ambiguous" and r.reason == "several_fixtures_match"
    assert [c["fixture_id"] for c in r.data["candidates"]] == [S.FIX_A, S.FIX_A_LATER]
    # a fuzzy team needs confirmation even with one fixture
    r = resolve_fixture(store, "Arsenl v Sunderland")
    assert r.status == "ambiguous" and r.reason == "confirmation_required"
    assert resolve_fixture(store, "Manchester v Leeds").status == "ambiguous"
    assert resolve_fixture(store, "Nobody FC v Chelsea").status == "not_found"


def test_contextual_fixture_reference(store):
    r = resolve_fixture(store, "this match", context_fixture_id=S.FIX_B)
    assert r.status == "ok" and r.data["match"] == "context" and r.data["fixture_id"] == S.FIX_B
    assert resolve_fixture(store, "the game").status == "not_found"
    assert resolve_fixture(store, "this match", context_fixture_id=S.FIX_UCL).status == "not_found"


# ------------------------------------------------------------------ facts
def test_previous_matches_form_and_coverage(store):
    r = team_matches(store, S.LIVERPOOL, limit=3)
    assert r.status == "ok"
    d = r.data
    assert [m["score"] for m in d["matches"]] == ["3-1", "1-1", "2-0"]
    assert d["summary"]["form_recent_first"] == "WDW"
    assert d["summary"]["derived_from"] == "the played matches listed"
    assert d["summary"]["home"]["played"] == 2 and d["summary"]["away"]["played"] == 1
    # unplayed fixtures in the same period are reported, never counted as played
    not_played = {m["fixture_id"]: m["status"] for m in d["not_played_in_same_period"]}
    assert not_played == {S.FIX_POSTPONED: "postponed", S.FIX_UNRECORDED: "result_not_recorded"}
    cov = r.coverage
    assert cov["complete_schedule"] is False and cov["absence_of_records_is_not_evidence"]
    assert "domestic_cups" in cov["not_included"] and "european_competitions" in cov["not_included"]
    assert cov["competitions"] == [
        {"competition": "English Premier League", "seasons_stored": [2025, 2026]}
    ]
    assert r.freshness["latest_fixture_ingestion"] is not None
    assert r.freshness["latest_result_kickoff"] < S.NOW  # source data, not the call time


def test_rest_days_are_labelled_as_stored_fixtures_only(store):
    rest = team_matches(store, S.LIVERPOOL, limit=3).data["rest_days"]
    assert rest == {
        "basis": "stored_fixtures_only",
        "confirmed_actual_rest": False,
        "between_stored_matches": [3, 3],
        "since_last_stored_match": 3,
    }


def test_upcoming_matches_and_venue_filters(store):
    r = team_matches(store, S.LIVERPOOL, direction="upcoming")
    assert [m["fixture_id"] for m in r.data["matches"]] == [S.FIX_A, S.FIX_A_LATER]
    assert r.data["matches"][1]["venue"] == "away"
    home = team_matches(store, S.LIVERPOOL, venue="home", limit=20)
    assert all(m["venue"] == "home" for m in home.data["matches"])


def test_two_weeks_count_comes_from_stored_fixtures(store):
    r = team_matches(store, S.LIVERPOOL, days=14, limit=20)
    assert r.data["summary"]["played"] == 3
    assert any("Stored fixtures only" in n for n in r.notes)


def test_missing_records_are_unavailable_not_zero(store):
    r = team_matches(store, S.LEEDS)  # no stored matches before NOW
    assert r.status == "unavailable" and r.reason == "no_stored_matches"
    assert "does not mean none were played" in r.message
    r = head_to_head(store, S.ARSENAL, S.SUNDERLAND)
    assert r.status == "unavailable" and r.reason == "no_stored_meetings"


def test_head_to_head(store):
    r = head_to_head(store, S.LIVERPOOL, S.CHELSEA)
    assert r.status == "ok"
    ms = r.data["meetings"]
    assert [(m["home_team"], m["score_home_away"]) for m in ms] == [
        ("Chelsea", "1-0"),
        ("Liverpool", "2-2"),
    ]
    assert r.data["summary_for_team_a"]["lost"] == 1 and r.data["summary_for_team_a"]["drawn"] == 1


def test_standings_snapshot_and_point_in_time_disclosure(store):
    r = standings(store, S.EPL, team_id=S.LIVERPOOL)
    assert r.status == "ok" and r.data["team_row"]["rank"] == 1
    assert r.freshness["standings_retrieved_at"] == S.NOW - DAY
    assert "not reconstructed" in r.notes[0]
    old = standings(store, S.EPL, team_id=S.LIVERPOOL, as_of=S.NOW - 10 * DAY)
    assert old.data["team_row"]["rank"] == 2  # the snapshot retrieved before that date
    assert old.freshness["standings_retrieved_at"] == S.NOW - 30 * DAY
    assert any("latest snapshot retrieved before" in n for n in old.notes)
    assert standings(store, S.EPL, as_of=S.NOW - 90 * DAY).status == "unavailable"
    assert standings(store, S.EPL, team_id=S.CHIEFS).status == "not_found"


def test_historical_queries_do_not_claim_reconstruction(store):
    r = team_matches(store, S.LIVERPOOL, as_of=S.NOW - 5 * DAY)
    assert any("not a reconstruction" in n for n in r.notes)
    assert r.coverage["historical_basis"] == "as_currently_recorded"
    assert all(m["kickoff"] < S.NOW - 5 * DAY for m in r.data["matches"])


def test_fixture_facts_schedules(store):
    r = fixture_facts(store, S.FIX_A)
    assert r.status == "ok" and r.data["status"] == "scheduled"
    home = r.data["schedules"]["home"]
    prev = {m["fixture_id"]: m["status"] for m in home["previous_14_days"]}
    assert prev[S.FIX_POSTPONED] == "postponed"
    assert home["stored_matches_previous_14_days"] == 3
    assert [m["fixture_id"] for m in home["upcoming_14_days"]] == [S.FIX_A_LATER]
    rest = home["rest_days_before_fixture"]
    assert rest["basis"] == "stored_fixtures_only" and rest["confirmed_actual_rest"] is False
    assert rest["since_last_stored_match"] == 6
    assert any("real schedule can be busier" in n for n in r.notes)


@pytest.mark.parametrize(
    ("call", "reason"),
    [
        (lambda st: team_matches(st, S.LIVERPOOL, limit=0), "invalid_parameter"),
        (lambda st: team_matches(st, S.LIVERPOOL, limit=21), "invalid_parameter"),
        (lambda st: team_matches(st, S.LIVERPOOL, days=401), "invalid_parameter"),
        (lambda st: team_matches(st, S.LIVERPOOL, direction="sideways"), "invalid_parameter"),
        (lambda st: team_matches(st, S.LIVERPOOL, venue="neutral"), "invalid_parameter"),
        (lambda st: team_matches(st, "40"), "team_not_found"),
        (lambda st: team_matches(st, S.REAL_MADRID), "team_not_found"),
        (lambda st: head_to_head(st, S.LIVERPOOL, S.LIVERPOOL), "invalid_parameter"),
        (lambda st: head_to_head(st, S.LIVERPOOL, S.CHELSEA, limit=11), "invalid_parameter"),
        (lambda st: fixture_facts(st, "7001"), "invalid_parameter"),
        (lambda st: research_context(st, "7001"), "invalid_parameter"),
    ],
)
def test_parameters_are_typed_and_bounded(store, call, reason):
    assert call(store).reason == reason


def test_store_coverage(store):
    r = store_coverage(store)
    names = [c["competition"] for c in r.data["competitions"]]
    assert names == ["English Premier League", "South African Premiership"]
    epl = r.data["competitions"][0]
    assert epl["standings_retrieved_at"] == S.NOW - DAY and epl["current_season"] == 2026
    assert "players" in r.coverage["not_stored"]


# ------------------------------------------------------------------ research context
def test_golden_state_a(store):
    r = research_context(store, S.FIX_A)
    assert r.status == "ok"
    d = r.data
    assert d["state"] == "A" and d["baseline_condition"] == "valid"
    b = d["research_input"]["baseline"]
    assert b["source"] == "Diski 9 Goal Model" and set(b["estimated_goals"]) == {"home", "away"}
    assert d["baseline_source"]["kind"] == "live_research_baseline"
    assert d["research_input"]["information_cutoff"] == S.NOW.isoformat()
    assert len(d["fingerprint"]) == 64


def test_golden_state_b(store):
    d = research_context(store, S.FIX_B).data
    assert d["state"] == "B" and d["baseline_condition"] == "valid"
    b = d["research_input"]["baseline"]
    assert b["source"] == "Market-implied estimated goals"
    assert b["captured_at"] == (S.NOW - timedelta(hours=1)).isoformat()  # odds retrieval
    assert "probabilities" not in b  # the CP9.2 State B allowlist, unexpanded


def test_golden_state_c_keeps_factual_statistics(store):
    d = research_context(store, S.FIX_C).data
    assert d["state"] == "C" and d["baseline_condition"] == "unavailable"
    ri = d["research_input"]
    assert ri["baseline"]["numerical_baseline"] is None and "probabilities" not in ri["baseline"]
    assert ri["form"]["home"]["matches"] > 0 and ri["form"]["home"]["goals_for"] > 0
    assert ri["positions"]["home"]["rank"] == 4  # factual numbers stay available


def test_research_input_is_market_free_and_reproducible(store):
    for fid in (S.FIX_A, S.FIX_B, S.FIX_C):
        a = research_context(store, fid).data
        b = research_context(store, fid).data
        assert a["fingerprint"] == b["fingerprint"]
        assert not set(_keys(a["research_input"])) & MARKET_KEYS
        text = json.dumps(a["research_input"]).lower()
        for banned in ("bookmaker", "decimal_odds", "consensus", "payout", "2.10"):
            assert banned not in text


def test_fingerprint_changes_when_a_stored_fact_changes(copy_path, store):
    before = research_context(store, S.FIX_A).data["fingerprint"]
    eng = _writer(copy_path)
    with eng.begin() as conn:
        conn.execute(update(fixtures).where(fixtures.c.id == S.FIX_A).values(venue_name="Anfield"))
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    after = research_context(st, S.FIX_A).data
    assert after["fingerprint"] != before


def test_research_coverage_is_machine_readable(store):
    cov = research_context(store, S.FIX_A).data["research_input"]["stored_data"]["coverage"]
    assert cov["schedule_scope"] == "stored_fixtures_only"
    assert cov["complete_schedule"] is False
    assert cov["absence_of_records_is_not_evidence"] is True
    assert cov["rest_and_congestion"].startswith("stored_fixtures_only")
    assert "european_competitions" in cov["not_included"]
    assert cov["baseline_kind"] == "live_research_baseline"


def test_research_schedule_uses_the_14_day_framework(store):
    ri = research_context(store, S.FIX_A).data["research_input"]
    home = ri["schedule"]["home"]
    assert {e["fixture_id"] for e in home["previous_14_days"]} >= {S.FIX_POSTPONED}
    assert [e["fixture_id"] for e in home["upcoming_14_days"]] == [S.FIX_A_LATER]
    assert all(e["fixture_id"] != S.FIX_UCL for e in home["previous_14_days"])


def test_entries_first_recorded_after_the_research_time_are_excluded(copy_path):
    eng = _writer(copy_path)
    with eng.begin() as conn:  # an entry the store first saw after the research time
        conn.execute(
            update(fixtures)
            .where(fixtures.c.id == S.FIX_A_LATER)
            .values(first_seen_at=S.NOW + timedelta(hours=1))
        )
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    home = research_context(st, S.FIX_A).data["research_input"]["schedule"]["home"]
    assert home["upcoming_14_days"] == []


def test_research_is_pre_match_and_scheduled_only(store):
    later = FootballStore(f"sqlite:///{store.path}", clock=lambda: S.NOW + 4 * DAY)
    assert research_context(later, S.FIX_A).reason == "not_pre_match"
    assert research_context(store, S.FIX_POSTPONED).reason == "fixture_postponed"
    assert research_context(store, S.FIX_UNRECORDED).reason == "not_pre_match"


def test_stale_statistics_follow_the_match_lab_rule(copy_path):
    eng = _writer(copy_path)
    with eng.begin() as conn:  # new fixture data after the cache was last verified
        conn.execute(
            update(fixtures)
            .where(fixtures.c.id == S.FIX_C)
            .values(updated_at=S.NOW + timedelta(minutes=30))
        )
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW + timedelta(hours=1))
    r = research_context(st, S.FIX_A)
    assert r.status == "ok" and r.data["baseline_condition"] == "stale"
    assert r.data["research_input"]["stored_data"]["coverage"]["statistics_condition"] == "stale"
    assert any("may not reflect it" in n and "Goal Model" in n for n in r.notes)


def test_earlier_engine_version_is_an_invalid_baseline(copy_path):
    eng = _writer(copy_path)
    with eng.begin() as conn:
        conn.execute(
            update(screener_results)
            .where(screener_results.c.fixture_id == S.FIX_A)
            .values(engine_version="0.0.1")
        )
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    r = research_context(st, S.FIX_A)
    assert r.status == "unavailable" and r.reason == "baseline_invalid"
    assert r.data["baseline_condition"] == "invalid"


def test_corrupt_cached_baseline_is_invalid(copy_path):
    eng = _writer(copy_path)
    with eng.begin() as conn:
        row = conn.execute(
            screener_results.select().where(screener_results.c.fixture_id == S.FIX_A)
        ).first()
        payload = json.loads(row.payload)
        payload["goal_model"]["estimated_goals"]["home"] = float("nan")
        conn.execute(
            update(screener_results)
            .where(screener_results.c.id == row.id)
            .values(payload=json.dumps(payload))
        )
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    r = research_context(st, S.FIX_A)
    assert r.reason == "baseline_invalid" and r.data["baseline_condition"] == "invalid"


def test_uncached_fixture_is_unavailable(copy_path):
    eng = _writer(copy_path)
    with eng.begin() as conn:
        conn.execute(screener_results.delete().where(screener_results.c.fixture_id == S.FIX_C))
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    r = research_context(st, S.FIX_C)
    assert r.status == "unavailable" and r.reason == "statistics_not_cached"


# ------------------------------------------------------------------ projection refinement
def test_coverage_is_optional_and_backward_compatible():
    from diski9.match_research.projection import FixtureRef, Freshness, fingerprint
    from tests.match_research_examples import baseline_a

    fx = FixtureRef(1, 39, "EPL", "Home", "Away", S.NOW + 3 * DAY)
    args = (fx, baseline_a(), S.NOW)
    plain = build_research_input(*args, freshness=Freshness(None, None))
    assert "coverage" not in plain["stored_data"]
    assert fingerprint(plain) == fingerprint(
        build_research_input(*args, freshness=Freshness(None, None), coverage=None)
    )
    with_cov = build_research_input(*args, freshness=Freshness(None, None), coverage={"x": 1})
    assert with_cov["stored_data"]["coverage"] == {"x": 1}
    assert fingerprint(with_cov) != fingerprint(plain)
    with pytest.raises(InputError):  # market words are refused there too
        build_research_input(*args, freshness=Freshness(None, None), coverage={"odds": 2.1})
    with pytest.raises(InputError):
        build_research_input(*args, freshness=Freshness(None, None), coverage=["not a dict"])


# ------------------------------------------------------------------ parity
def test_state_parity_with_the_match_lab(store_path, store):
    """The Match Lab path (ScreenerData -> lab_context -> lab.starting_point) and the
    football tools agree on state, source, rounded baseline and capture inputs."""
    from diski9.app import ScreenerData, lab, lab_context
    from diski9.match_research.contracts import Baseline

    data = ScreenerData(make_engine(f"sqlite:///{store_path}"), clock=lambda: S.NOW)
    for fid, state in ((S.FIX_A, "A"), (S.FIX_B, "B"), (S.FIX_C, "C")):
        ctx = lab_context.resolve(None, data, fid, None)
        sp = lab.starting_point(ctx.r)
        ours = research_context(store, fid).data
        assert ours["state"] == state
        expected = Baseline.from_starting_point(sp, information_cutoff=None)
        assert expected.state == state
        if state != "C":
            got = ours["research_input"]["baseline"]["estimated_goals"]
            assert got == {s: str(expected.estimated_goals[s]) for s in ("home", "away")}
            # the recorded research stamp is exactly the Match Lab's own model-context stamp
            # (State A since CP9.5-A: the payload's recorded Goal Model version; State B: the
            # fit stamp)
            assert ours["baseline_source"]["stamp"] == lab.model_context(ctx.r)
            if state == "B":
                assert ours["baseline_source"]["stamp"] == expected.stamp


def test_form_parity_with_the_match_lab_payload(store_path, store):
    from diski9.app import ScreenerData

    data = ScreenerData(make_engine(f"sqlite:///{store_path}"), clock=lambda: S.NOW)
    r, _, _ = data.detail(S.FIX_A)
    form = research_context(store, S.FIX_A).data["research_input"]["form"]
    for side in ("home", "away"):
        rows = r["teams"][side]["form"]["matches"]
        assert form[side]["results"] == [m["result"] for m in rows]
        assert form[side]["matches"] == len(rows)


def test_standings_parity_with_ingestion_reader(store_path):
    from diski9.ingestion.reference import latest_standings as original

    eng = make_engine(f"sqlite:///{store_path}")
    with eng.connect() as conn:
        for at in (None, S.NOW - 10 * DAY, S.NOW - 90 * DAY):
            assert store_mod.latest_standings(conn, S.EPL, 2026, at) == original(
                conn, S.EPL, 2026, at
            )
    eng.dispose()


def test_cached_payload_matches_screener_cache(store_path):
    from diski9.football_tools.research_input import cached_payload
    from diski9.screener import cache

    eng = make_engine(f"sqlite:///{store_path}")
    with eng.connect() as conn:
        rows = {r["fixture"]["id"]: r for r in cache.cached(conn, "overall")}
        for fid in (S.FIX_A, S.FIX_B, S.FIX_C):
            assert json.loads(cached_payload(conn, fid).payload) == rows[fid]
    eng.dispose()


def test_status_constants_match_ingestion_classification():
    from diski9.ingestion import classify

    assert store_mod.FINAL_STATUSES == classify.FINAL_STATUSES
    assert store_mod.UPCOMING_STATUSES == classify.UPCOMING_STATUSES
    assert store_mod.EXCLUDED_STATUS_REASONS == classify.EXCLUDED_STATUS_REASONS


def test_match_lab_reexports_the_shared_selection():
    from diski9.app import lab, lab_context
    from diski9.screener import starting_point as sp

    assert lab.starting_point is sp.starting_point
    assert lab.MODEL_SOURCE_LABEL == sp.MODEL_SOURCE_LABEL
    assert lab_context.with_live_starting_point is sp.with_live_starting_point


def test_visibility_follows_the_owner_switch_not_a_hardcoded_list(store, monkeypatch):
    """With the (disabled) Champions League switch turned on in this test only, its
    main-stage fixture becomes reachable through the same rule; off, it is not."""
    import dataclasses

    from diski9 import leagues

    assert not leagues.EUROPEAN_COMPETITIONS[S.UCL].research_enabled  # switched off here
    assert resolve_fixture(store, str(S.FIX_UCL)).status == "not_found"
    on = {**leagues.EUROPEAN_COMPETITIONS}
    on[S.UCL] = dataclasses.replace(on[S.UCL], research_enabled=True)
    monkeypatch.setattr(leagues, "EUROPEAN_COMPETITIONS", on)
    assert resolve_fixture(store, str(S.FIX_UCL)).status == "ok"
    assert resolve_team(store, "Real Madrid").status == "ok"


# ------------------------------------------------------------------ CP9.4-A refinement
def _touch(path, fixture_id, when):
    eng = _writer(path)
    with eng.begin() as conn:
        conn.execute(update(fixtures).where(fixtures.c.id == fixture_id).values(updated_at=when))
    eng.dispose()


def test_staleness_is_competition_specific(copy_path):
    """A change in the PSL never makes an EPL baseline stale; a change in the EPL does."""
    later = S.NOW + timedelta(hours=1)
    _touch(copy_path, S.FIX_PSL, S.NOW + timedelta(minutes=30))  # other competition
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: later)
    a = research_context(st, S.FIX_A).data
    assert a["baseline_condition"] == "valid"
    assert a["research_input"]["stored_data"]["coverage"]["statistics_condition"] == "current"
    psl = research_context(st, S.FIX_PSL).data
    assert psl["research_input"]["stored_data"]["coverage"]["statistics_condition"] == "stale"
    _touch(copy_path, S.FIX_C, S.NOW + timedelta(minutes=40))  # same competition
    assert research_context(st, S.FIX_A).data["baseline_condition"] == "stale"


def test_stale_statistics_disclosed_in_every_state(copy_path):
    _touch(copy_path, S.FIX_A_LATER, S.NOW + timedelta(minutes=30))
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW + timedelta(hours=1))
    for fid, state, condition in ((S.FIX_A, "A", "stale"), (S.FIX_B, "B", "valid"),
                                  (S.FIX_C, "C", "unavailable")):  # fmt: skip
        r = research_context(st, fid)
        assert r.status == "ok" and r.data["state"] == state
        assert r.data["baseline_condition"] == condition  # a valid market baseline stays valid
        cov = r.data["research_input"]["stored_data"]["coverage"]
        assert cov["statistics_condition"] == "stale"
        assert any("may not reflect it" in n for n in r.notes)
    b_note = next(n for n in research_context(st, S.FIX_B).notes if "may not reflect" in n)
    assert "market-implied baseline is unaffected" in b_note


def test_stale_statistics_never_trigger_a_refresh(copy_path, monkeypatch):
    from diski9.screener import cache

    monkeypatch.setattr(cache, "refresh", lambda *a, **k: pytest.fail("refresh called"))
    _touch(copy_path, S.FIX_C, S.NOW + timedelta(minutes=30))
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW + timedelta(hours=1))
    assert research_context(st, S.FIX_A).data["baseline_condition"] == "stale"


def test_methodology_explains_statistics_condition_in_every_state():
    from diski9.match_research import methodology

    for state in ("A", "B", "C"):
        text = methodology.methodology_text(state)
        guidance = methodology.stored_statistics_guidance(state)
        assert guidance in text and "statistics_condition" in guidance
        for phrase in (
            "do not present those figures as current",
            "independently verified recent information",
            "counted twice",
            "never justifies an adjustment",
            "not a reason to withhold",
            "Never request or initiate a data refresh or ingestion",
        ):
            assert phrase in guidance, (state, phrase)
    assert "Goal Model baseline" in methodology.stored_statistics_guidance("A")
    b = methodology.stored_statistics_guidance("B")
    assert "not the market-implied baseline" in b and "Goal Model" not in b


def test_methodology_change_versions_new_runs_only():
    """The methodology version is a digest of the text: new runs carry the refined
    version; sealed runs keep the version (and fingerprint) they were sealed with."""
    from diski9.match_research import lifecycle

    versions = {s: lifecycle.methodology_version(s) for s in ("A", "B", "C")}
    assert len(set(versions.values())) == 3 and all(len(v) == 16 for v in versions.values())


# ------------------------------------------------------------------ observation window
def _shifted_view(monkeypatch, shifts, stale=()):
    """Wrap the real live odds view: per market, move our retrieval observations
    (oldest, newest) by the given hours; mark some markets stale (not contributing)."""
    import dataclasses

    from diski9.api_football.markets import Market
    from diski9.football_tools import research_input as ri

    real = ri.live_odds_view

    def view(conn, fid, comp, now):
        ov = real(conn, fid, comp, now)
        markets = dict(ov.markets)
        for key, (old_h, new_h) in shifts.items():
            m = Market(key)
            dm = markets[m]
            cons = dataclasses.replace(
                dm.consensus,
                oldest_observation=now - timedelta(hours=old_h),
                latest_observation=now - timedelta(hours=new_h),
            )
            markets[m] = dataclasses.replace(dm, consensus=cons)
        for key in stale:
            markets[Market(key)] = dataclasses.replace(markets[Market(key)], status="stale")
        return dataclasses.replace(ov, markets=markets)

    monkeypatch.setattr(ri, "live_odds_view", view)


def test_window_spans_all_contributing_markets(store, monkeypatch):
    _shifted_view(monkeypatch, {"1X2": (5, 2), "BTTS": (6, 1), "OU25": (3, 1.5)})
    d = research_context(store, S.FIX_B).data
    b = d["research_input"]["baseline"]
    assert b["captured_at"] == (S.NOW - timedelta(hours=6)).isoformat()  # oldest overall
    assert b["observation_window"]["end"] == (S.NOW - timedelta(hours=1)).isoformat()
    assert b["observation_window"]["basis"] == "our_retrieval_observations"
    assert d["research_input"]["information_cutoff"] == b["captured_at"]


def test_non_contributing_markets_are_excluded_from_the_window(store, monkeypatch):
    # BTTS is stale, so the fit uses 1X2 and OU25 only; its 9-hour-old observation and
    # its newer one must not shape the window
    _shifted_view(monkeypatch, {"1X2": (5, 2), "BTTS": (9, 0.5), "OU25": (3, 1.5)},
                  stale=("BTTS",))  # fmt: skip
    b = research_context(store, S.FIX_B).data["research_input"]["baseline"]
    assert b["captured_at"] == (S.NOW - timedelta(hours=5)).isoformat()
    assert b["observation_window"]["end"] == (S.NOW - timedelta(hours=1.5)).isoformat()


def test_missing_observation_times_make_the_baseline_invalid(store, monkeypatch):
    import dataclasses

    from diski9.api_football.markets import Market
    from diski9.football_tools import research_input as ri

    real = ri.live_odds_view

    def view(conn, fid, comp, now):
        ov = real(conn, fid, comp, now)
        markets = dict(ov.markets)
        dm = markets[Market.MATCH_RESULT]
        markets[Market.MATCH_RESULT] = dataclasses.replace(
            dm, consensus=dataclasses.replace(dm.consensus, oldest_observation=None)
        )
        return dataclasses.replace(ov, markets=markets)

    monkeypatch.setattr(ri, "live_odds_view", view)
    r = research_context(store, S.FIX_B)
    assert r.reason == "baseline_invalid" and r.data["baseline_condition"] == "invalid"


def test_single_retrieval_gives_a_degenerate_window(store):
    b = research_context(store, S.FIX_B).data["research_input"]["baseline"]
    w = b["observation_window"]
    assert w["start"] == w["end"] == b["captured_at"] == (S.NOW - timedelta(hours=1)).isoformat()


def test_window_never_exposes_market_information(store, monkeypatch):
    _shifted_view(monkeypatch, {"1X2": (5, 2), "BTTS": (6, 1), "OU25": (3, 1.5)})
    ri = research_context(store, S.FIX_B).data["research_input"]
    assert not set(_keys(ri)) & MARKET_KEYS
    text = json.dumps(ri).lower()
    for banned in ("bookmaker", "decimal_odds", "consensus", "provider_updated", "2.10"):
        assert banned not in text


def test_schedule_note_describes_stored_research_visible_coverage():
    """P9-CP95C2A-SCHEDNOTE: since CP4C the accepted European main stages are research
    visible, so the note describes stored research-visible fixtures and the limits of
    incomplete coverage instead of claiming European fixtures are never included. Wording
    only: eligibility and the rest-day calculation are unchanged."""
    from diski9.football_tools import facts

    note = facts.SCHEDULE_NOTE
    assert note.startswith("Stored fixtures only")
    assert "European competition accepted for research" in note
    assert "Domestic cups, other competitions and any fixture missing from the store" in note
    assert "rest days are upper bounds" in note
    assert "European and other competitions are not included" not in note
    # the calculation keeps its labels: stored fixtures only, never confirmed rest
    out = facts.rest_days([], None)
    assert out["basis"] == "stored_fixtures_only" and out["confirmed_actual_rest"] is False
