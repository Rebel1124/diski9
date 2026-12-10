"""CP9.5-C3-C: Power & Tempo integration (research input /2, team_ratings, sealed-first,
permissions, historical compatibility, double-counting safeguards, offline evaluation).

C3-D (offline scripted-fake evaluation) is merged here: these cases prove contracts,
validation and safeguards only, never Lucy's analytical understanding (live C3-L).
"""

from __future__ import annotations

import copy
import json
import re
import shutil
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from diski9.db import make_engine
from diski9.db.schema import fixtures, screener_results
from diski9.football_tools import CONVERSATIONAL_TOOLS, FootballStore, research_context
from diski9.football_tools import ratings_tool as rtool
from diski9.match_research import methodology, policy, projection, scenario
from diski9.research_service.reuse import reuse_digest
from diski9.screener import engine, goal_model
from diski9.screener import ratings as rt

from . import football_tools_store as S
from .match_research_examples import category, effect, evidence, proposal
from .test_match_research_validation import A as CTX_A
from .test_match_research_validation import run
from .test_phase9_cp95f3 import FACT, FACT_OK, add, one_round, research  # noqa: F401

DAY = timedelta(days=1)
RATING_NUMBER_KEYS = {"raw_power", "raw_tempo", "power_score", "tempo_score", "power_ratio",
                      "matchup_tempo_effect_pct", "team_tempo_effect_pct",
                      "league_scoring_baseline"}  # fmt: skip


@pytest.fixture(autouse=True)
def _ucl_research_switch_off(monkeypatch):
    import dataclasses

    from diski9 import leagues

    off = {**leagues.EUROPEAN_COMPETITIONS}
    off[2] = dataclasses.replace(off[2], research_enabled=False)
    monkeypatch.setattr(leagues, "EUROPEAN_COMPETITIONS", off)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("football_c3c") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture(scope="module")
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


@pytest.fixture
def copy_path(store_path, tmp_path):
    dst = tmp_path / "copy.sqlite"
    shutil.copy(store_path, dst)
    return dst


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def _state_a_input(store):
    r = research_context(store, S.FIX_A)
    assert r.status == "ok" and r.data["state"] == "A"
    return r.data["research_input"]


# ================================================== research input /2 (sealed profile)
def test_state_a_seals_profile_from_the_real_cached_payload(store):
    ri = _state_a_input(store)
    assert ri["input_version"] == projection.INPUT_VERSION == "match_research.input/2"
    p = ri["statistical_profile"]
    assert p["available"] and p["contract"] == rt.PROFILE_CONTRACT
    assert p["provenance"] == "current"
    # guarded against the cached Engine payload written by the production cache refresh
    with store.read() as conn:
        payload = json.loads(conn.execute(
            select(screener_results.c.payload).where(
                screener_results.c.fixture_id == S.FIX_A,
                screener_results.c.superseded_at.is_(None),
                screener_results.c.basis == "overall",
            )
        ).scalar())  # fmt: skip
    assert p["cutoff"] == payload["cutoff"]
    gm_block = payload["goal_model"]
    lam = gm_block["lambda_home"] + gm_block["lambda_away"]
    lse = gm_block["league"]["home"] + gm_block["league"]["away"]
    assert abs(p["matchup"]["fixture_total_vs_league"] - lam / lse) <= 1e-12
    assert (
        abs(p["matchup"]["dominance_venue"] - gm_block["lambda_home"] / gm_block["lambda_away"])
        <= 1e-12
    )
    # the profile is part of the fingerprint
    assert ri["statistical_profile"]["identity"]["rating_id"].startswith("ptr1:")
    changed = copy.deepcopy(ri)
    changed["statistical_profile"]["teams"]["home"]["raw_power"] += 1
    assert projection.fingerprint(changed) != projection.fingerprint(ri)


def test_state_a_profile_carries_unavailable_scores_with_reason(store):
    """The synthetic league has a promoted side with one match: scores are unavailable
    (population_incomplete) while the matchup quantities still pass the guard."""
    p = _state_a_input(store)["statistical_profile"]
    assert p["league"]["scores"]["power"]["reason"] == "population_incomplete"
    home = p["teams"]["home"]
    assert home["power_score"] is None and home["display"]["power_score"] is None
    assert home["display"]["power_rank"].endswith("rated")  # "3rd of 16 rated"
    assert p["matchup"]["summary_sentences"]


def test_identity_is_sealed_but_hidden_from_the_model(store):
    from diski9.match_research.provider import ProviderRequest
    from diski9.research_providers.openai_responses import OpenAIResponsesProvider

    ri = _state_a_input(store)
    assert "identity" in ri["statistical_profile"]  # sealed
    req = ProviderRequest("m", ri, {"type": "object"}, projection.fingerprint(ri))
    sent = OpenAIResponsesProvider(client=object()).build_request(req)["input"]
    assert "calculation_digest" not in sent and "rating_id" not in sent  # never shown
    assert "summary_sentences" in sent and "statistical_profile" in sent
    v1 = {k: v for k, v in ri.items() if k != "statistical_profile"}
    v1_sent = OpenAIResponsesProvider(client=object()).build_request(
        ProviderRequest("m", v1, {"type": "object"}, "x")
    )["input"]
    assert v1_sent.endswith(json.dumps(v1, separators=(",", ":"), sort_keys=True))


def test_states_b_and_c_carry_no_ratings(store):
    for fx, state in ((S.FIX_B, "B"), (S.FIX_C, "C")):
        r = research_context(store, fx)
        assert r.data["state"] == state
        ri = r.data["research_input"]
        assert ri["input_version"] == projection.INPUT_VERSION
        assert "statistical_profile" not in ri
        assert not set(_keys(ri)) & RATING_NUMBER_KEYS


def test_builder_refuses_a_profile_outside_state_a():
    from .match_research_examples import baseline_b
    from .test_match_research_window import _input

    with pytest.raises(projection.InputError):
        ri = _input(baseline_b())
        projection.build_research_input(
            projection.FixtureRef(1, 39, "EPL", "H", "A", ri["fixture"]["kickoff_at"], None),
            baseline_b(), ri["as_of"],
            freshness=projection.Freshness(None, None), statistical_profile={"x": 1},
        )  # fmt: skip


def test_inconsistent_cached_payload_seals_no_numbers(copy_path):
    """Stored results corrected after the payload was verified: the guard fails, so the
    profile carries the reason and no numbers - never a mix of two snapshots."""
    eng = make_engine(f"sqlite:///{copy_path}")
    with eng.begin() as conn:
        fid = conn.execute(
            select(fixtures.c.id).where(
                fixtures.c.competition_id == S.EPL, fixtures.c.season == 2026,
                fixtures.c.is_final.is_(True),
            ).order_by(fixtures.c.kickoff_utc)
        ).scalars().first()  # fmt: skip
        conn.execute(update(fixtures).where(fixtures.c.id == fid).values(ft_home=7))
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    r = research_context(st, S.FIX_A)
    st.dispose()
    assert r.status == "ok" and r.data["state"] == "A"
    p = r.data["research_input"]["statistical_profile"]
    assert p["available"] is False and p["reason"] == "ratings_inconsistent"
    assert not set(_keys(p)) & RATING_NUMBER_KEYS


# ============================================ /1 compatibility and reproducibility
def test_v1_inputs_stay_valid_readable_and_never_reused_for_v2(store):
    ri = _state_a_input(store)
    v1 = {k: v for k, v in ri.items() if k != "statistical_profile"}
    v1["input_version"] = projection.INPUT_VERSION_V1
    assert projection.model_view(v1) is v1  # shown exactly as before
    assert projection.fingerprint(v1) == projection.fingerprint(copy.deepcopy(v1))
    assert reuse_digest(v1) != reuse_digest(ri)
    sealed = rtool.sealed_ratings(v1)
    assert sealed == {"provenance": "sealed", "available": False,
                      "reason": rtool.NOT_RECORDED,
                      "input_version": projection.INPUT_VERSION_V1}  # fmt: skip


def test_v2_research_input_is_reproducible(store):
    a, b = _state_a_input(store), _state_a_input(store)
    assert projection.fingerprint(a) == projection.fingerprint(b)
    assert reuse_digest(a) == reuse_digest(b)


def test_goal_model_and_engine_unchanged():
    assert goal_model.GOAL_MODEL_VERSION == "1.1"
    assert (goal_model.PARAMS.k_s, goal_model.PARAMS.k_t) == (12.0, 96.0)
    assert engine.ENGINE_VERSION == "3.1.0"


# ================================================= sealed-first and attribution
def test_reconstruct_at_seal_matches_when_nothing_changed(store):
    ri = _state_a_input(store)
    sealed = rtool.sealed_ratings(ri)
    assert sealed["provenance"] == "sealed" and sealed["computed_as"] == "current"
    rec = rtool.reconstruct_at_seal(store, ri, sealed)
    assert rec["provenance"] == "reconstructed"
    assert rec["differences"] == []
    assert rec["matchup"]["reason"] == "matchup_requires_state_a_baseline"


def test_reconstruct_attributes_data_drift(store, copy_path):
    ri = _state_a_input(store)
    sealed = rtool.sealed_ratings(ri)
    eng = make_engine(f"sqlite:///{copy_path}")
    with eng.begin() as conn:
        fid = conn.execute(
            select(fixtures.c.id).where(
                fixtures.c.competition_id == S.EPL, fixtures.c.season == 2026,
                fixtures.c.home_team_id == S.LIVERPOOL, fixtures.c.is_final.is_(True),
            ).order_by(fixtures.c.kickoff_utc)
        ).scalars().first()  # fmt: skip
        conn.execute(update(fixtures).where(fixtures.c.id == fid).values(ft_home=9))
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    rec = rtool.reconstruct_at_seal(st, ri, sealed)
    st.dispose()
    assert [d["component"] for d in rec["differences"]] == ["data_drift"]


def test_attribution_components():
    base = {"identity": {"goal_model_version": "1.1", "params_hash": "p",
                         "ratings_contract": rt.RATINGS_CONTRACT,
                         "standardisation_contract": rt.STANDARDISATION_CONTRACT,
                         "descriptor_contract": rt.DESCRIPTOR_CONTRACT,
                         "calculation_digest": "d1"},
            "teams": {s: {"raw_power": 120.0, "raw_tempo": 100.5, "power_score": 55.0,
                          "tempo_score": 52.0, "display": {"x": "1"}} for s in ("home", "away")}}  # fmt: skip
    same = copy.deepcopy(base)
    assert rtool.attribute(base, same) == []
    fmt = copy.deepcopy(base)
    fmt["teams"]["home"]["display"] = {"x": "1.0"}
    assert rtool.attribute(base, fmt) == ["formatter_only"]
    lr = copy.deepcopy(base)
    lr["identity"]["calculation_digest"] = "d2"
    lr["teams"]["home"]["power_score"] = 54.0
    assert rtool.attribute(base, lr) == ["data_drift", "league_relative_only"]
    many = copy.deepcopy(base)
    many["identity"].update(goal_model_version="1.2", standardisation_contract="x/2")
    assert rtool.attribute(base, many) == ["model_or_parameters", "standardisation_contract"]


# =========================================================== team_ratings tool
def test_tool_registered_and_read_only():
    assert CONVERSATIONAL_TOOLS["team_ratings"] is rtool.team_ratings
    import ast
    import pathlib

    tree = ast.parse(pathlib.Path(rtool.__file__).read_text())
    calls = {n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}  # fmt: skip
    assert not calls & {"insert", "update", "delete", "begin", "commit"}


def test_tool_state_a_fixture_matches_the_sealed_profile(store):
    r = rtool.team_ratings(store, fixture_id=S.FIX_A)
    assert r.status == "ok" and r.data["research_state"] == "A" and r.data["numbers"]
    profile = _state_a_input(store)["statistical_profile"]
    m = r.data["matchup"]
    assert m["available"]
    assert m["power_ratio"] == profile["matchup"]["power_ratio"]
    assert m["summary_sentences"] == profile["matchup"]["summary_sentences"]
    assert set(r.data["history"]) == {"home", "away"}
    assert rt.PROFILE_NOTE in r.notes and rtool.RECONSTRUCTED_NOTE in r.notes


def test_tool_state_b_numbers_with_disclosure_but_no_matchup(store):
    r = rtool.team_ratings(store, fixture_id=S.FIX_B)
    assert r.status == "ok" and r.data["research_state"] == "B" and r.data["numbers"]
    assert r.data["matchup"] == {"available": False,
                                 "reason": "matchup_requires_state_a_baseline"}  # fmt: skip
    assert rtool.STATISTICAL_CONTEXT_NOTE in r.notes


def test_tool_state_c_is_qualitative_only(store):
    r = rtool.team_ratings(store, fixture_id=S.FIX_C, include=("league", "matchup", "history"))
    assert r.status == "ok" and r.data["research_state"] == "C" and not r.data["numbers"]
    view = r.model_view()["data"]
    assert not set(_keys(view)) & RATING_NUMBER_KEYS
    for t in view["league"]["teams"]:
        assert not re.search(r"\d", t.get("power", "") + t["tempo"])
        assert "goals" in t["tempo"]  # position always with its effect category
    assert view["history"]["reason"] == "numbers_not_permitted"
    assert rtool.STATE_C_NOTE in r.notes


def test_tool_numbers_permitted_false_is_qualitative(store):
    import inspect

    # the words-only choice is never a model-settable argument
    assert "numbers_permitted" not in inspect.signature(rtool.team_ratings).parameters
    with pytest.raises(TypeError):
        rtool.team_ratings(store, fixture_id=S.FIX_A, numbers_permitted=True)
    r = rtool.team_ratings_qualitative(store, fixture_id=S.FIX_A)
    assert not set(_keys(r.model_view()["data"])) & RATING_NUMBER_KEYS
    assert r.data["matchup"]["reason"] == "numbers_not_permitted"


def test_tool_league_mode_never_gives_matchup_quantities(store):
    r = rtool.team_ratings(store, competition_id=S.EPL, include=("league",))
    assert r.status == "ok" and "matchup" not in r.data
    assert rtool.STATISTICAL_CONTEXT_NOTE in r.notes and rtool.CROSS_LEAGUE_NOTE in r.notes
    refused = rtool.team_ratings(store, competition_id=S.EPL, include=("league", "matchup"))
    assert refused.reason == "matchup_requires_state_a_baseline"
    h = rtool.team_ratings(store, competition_id=S.EPL, team_id=S.LIVERPOOL,
                           include=("history",))  # fmt: skip
    assert h.status == "ok" and h.data["history"]["points"]
    assert "Reconstructed" in h.data["history"]["label"]


def test_tool_scoring_environments_lists_domestic_leagues(store):
    r = rtool.team_ratings(store, competition_id=S.EPL, include=("scoring_environments",))
    env_ = r.data["scoring_environments"]
    assert env_["reference_line"] == 2.5 and "over or under 2.5" in env_["reference_note"]
    assert all(e["competition_id"] not in goal_model.UEFA_COMPETITIONS for e in env_["entries"])


def test_tool_research_context_unavailable_is_refused(copy_path):
    eng = make_engine(f"sqlite:///{copy_path}")
    with eng.begin() as conn:
        conn.execute(screener_results.delete().where(screener_results.c.fixture_id == S.FIX_A))
    eng.dispose()
    st = FootballStore(f"sqlite:///{copy_path}", clock=lambda: S.NOW)
    r = rtool.team_ratings(st, fixture_id=S.FIX_A)
    st.dispose()
    assert r.status == "unavailable" and r.reason == "research_context_unavailable"


def test_tool_after_kickoff_needs_explicit_post_match(store_path):
    later = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW + 4 * DAY)
    r = rtool.team_ratings(later, fixture_id=S.FIX_A)
    assert r.reason == "after_kickoff_not_permitted"
    pm = rtool.team_ratings(later, fixture_id=S.FIX_A, post_match=True, include=("league",))
    later.dispose()
    assert pm.status == "ok" and pm.data["research_state"] is None
    assert pm.data["league"]["provenance"]["class"] == "reconstructed"


@pytest.mark.parametrize("kw,reason", [
    ({"fixture_id": S.FIX_A, "include": ("prices",)}, "invalid_parameter"),
    ({}, "invalid_parameter"),
    ({"fixture_id": S.FIX_A, "competition_id": S.EPL}, "invalid_parameter"),
    ({"fixture_id": "7001"}, "invalid_parameter"),
    ({"fixture_id": S.FIX_UCL}, "fixture_not_found"),
])  # fmt: skip
def test_tool_parameter_bounds(store, kw, reason):
    assert rtool.team_ratings(store, **kw).reason == reason


# ===================================== double counting: ratings never an adjustment basis
def _rated_effect(**kw):
    ev = [evidence("e1", "A first-choice player is ruled out.", categories=["squad"])]
    cat = category("squad", home=0.30, effects=[
        effect("home", 0.30, "availability_quality", ["e1"], **kw)])  # fmt: skip
    return proposal("A", [cat], ev)


@pytest.mark.parametrize("field,text", [
    ("magnitude_basis", "Their Power score is far above the league average"),
    ("magnitude_basis", "the power ratio of 1.7 supports a larger effect"),
    ("magnitude_basis", "combined Tempo effect of +3% for both teams"),
    ("incremental_justification", "their rating rank fell from 2nd to 6th"),
    ("magnitude_basis", "statistical_profile dominance_venue"),
])  # fmt: skip
def test_research_validator_rejects_ratings_as_adjustment_basis(field, text):
    kw = {"magnitude_basis": "captain"} | {field: text}
    out = run(_rated_effect(**kw), CTX_A)
    assert out.kind == "proposal_rejected"
    assert "ratings_as_adjustment_basis" in {r.code for r in out.reasons}


def test_research_validator_accepts_football_basis():
    out = run(_rated_effect(magnitude_basis="captain and top scorer, 40% of goals"), CTX_A)
    assert "ratings_as_adjustment_basis" not in {r.code for r in out.reasons}


def test_collaborative_judgement_rejects_ratings_as_adjustment_basis(research):  # noqa: F811
    with pytest.raises(scenario.JudgementRejected) as e:
        one_round(research, FACT, FACT_OK,
                  [add("J1", "-0.40", ["A1.e1"], magnitude="their Power score is high")])  # fmt: skip
    assert "ratings_as_adjustment_basis" in e.value.codes()
    one_round(research, FACT, FACT_OK, [add("J1", "-0.40", ["A1.e1"], magnitude="m")])


def test_earlier_policies_still_replay():
    assert scenario.REPLAY_POLICIES["9e2c60a3afece9fd"] == "judgement-replay/1"
    assert scenario.COLLAB_POLICY_VERSION in scenario.REPLAY_POLICIES
    from diski9.match_research.summary import CURRENT_ALIGNMENT_RULESET, REVISION_ALIGNMENT_RULESETS

    for v in ("4db6a218caa4db52", policy.POLICY_VERSION):
        assert REVISION_ALIGNMENT_RULESETS[v] == CURRENT_ALIGNMENT_RULESET


# ================================ the four interpretation safeguards (methodology)
def test_state_a_methodology_carries_the_interpretation_safeguards():
    a = methodology.methodology_text("A")
    for phrase in (
        "not a win probability",  # Power vs probability or value
        "a likely winner is not necessarily a good bet",
        "not playing speed, pressing, possession or tactical style",  # Tempo vs style
        "always give the effect category with any Tempo position",
        "not percentages or chances, and are never compared across leagues",
        "average goals alone never set an Over or Under 2.5 probability",
        "never calculate a rating",  # Lucy quotes, never calculates
        "never evidence for an adjustment",  # double counting
    ):
        assert phrase in a, phrase
    for state in ("B", "C"):
        assert "statistical_profile" not in methodology.methodology_text(state)


# ================================ offline scripted-fake evaluation (C3-D merged)
def test_offline_scripted_text_checks():
    """Templated texts only (not Lucy's reasoning): no bare 'edge', no score arithmetic,
    no recommendation words, Tempo position always with its effect."""
    texts = list(rt.MOVEMENT_TEXT.values()) + list(rt.REASONS.values()) + [
        rt.PROFILE_NOTE, rtool.STATISTICAL_CONTEXT_NOTE, rtool.STATE_C_NOTE,
        rtool.RECONSTRUCTED_NOTE, rtool.CROSS_LEAGUE_NOTE, methodology.RATINGS_GUIDANCE,
    ] + list(rtool.ATTRIBUTION_TEXT.values())  # fmt: skip
    blob = " ".join(texts)
    assert not re.search(r"(?<!Power )(?<!betting )\bedge\b", blob)
    assert not re.search(r"\b(bet on|back them|tip|stake)\b", blob, re.I)
    assert not re.search(r"\d+(\.\d+)?\s*%\s*(chance|probability)", blob)


def test_qualitative_view_pairs_tempo_position_with_effect_when_scores_exist():
    from .test_c3b_ratings import END, ID, snapshot

    lg = rt.league_ratings(snapshot(), END)
    g = rt.qualitative_team(rt.team(lg, ID["Glenmoor"]))
    assert g["tempo"] == "Tempo well above the league average, with a negligible effect on goals"
    assert g["power"] == "Power above the league average"
    for t in lg["teams"]:
        q = rt.qualitative_team(t)
        assert " goals" in q["tempo"] and not re.search(r"\d", q["tempo"] + q["power"])


@pytest.mark.parametrize("text", [
    "Their aerial power advantage at set pieces",
    "the striker adds a power edge in duels",
    "the tempo effect of their pressing game",
    "a high-tempo pressing position",
    "physical power and pace on the counter",
])  # fmt: skip
def test_football_prose_is_not_mistaken_for_ratings(text):
    assert not policy.cites_ratings(text)
    out = run(_rated_effect(magnitude_basis=text), CTX_A)
    assert "ratings_as_adjustment_basis" not in {r.code for r in out.reasons}


@pytest.mark.parametrize("text", [
    "Power score 67.6", "tempo rating", "power ranking", "model-derived Power edge",
    "combined Tempo effect +3%", "matchup tempo effect", "team tempo effect",
    "rating ranks", "league-relative scores",
])  # fmt: skip
def test_profile_vocabulary_is_recognised(text):
    assert policy.cites_ratings(text)


def test_ratings_failure_never_blocks_research(store, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("ratings bug")

    monkeypatch.setattr(rt, "read_snapshot", boom)
    r = research_context(store, S.FIX_A)
    assert r.status == "ok" and r.data["state"] == "A"
    p = r.data["research_input"]["statistical_profile"]
    assert p == rt.unavailable_profile("ratings_unavailable")
