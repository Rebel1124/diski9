"""CP9.5-C3-B: Power & Tempo ratings service (focused, deterministic, offline).

Golden fixture: the fictional "Example League" of the C3-A design, Appendix A.
"""

from __future__ import annotations

import ast
import math
import pathlib
import random
import re
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt
from diski9.screener.engine import Match

NAMES = ["Ashford", "Brookvale", "Carrow", "Dunmere", "Elmstead", "Fairhaven", "Glenmoor",
         "Harwick", "Kestrel", "Lowmoor"]  # fmt: skip
ID = {n: i + 1 for i, n in enumerate(NAMES)}
TEAM_NAMES = {i + 1: n for i, n in enumerate(NAMES)}
COMP, SEASON = 999, 2026
START = datetime(2026, 8, 8, 14, 0, tzinfo=UTC)
ROUNDS = [
    "Ashford 4-0 Lowmoor; Kestrel 1-1 Brookvale; Carrow 0-1 Harwick; Glenmoor 1-0 Dunmere; Elmstead 1-0 Fairhaven",
    "Kestrel 0-2 Ashford; Lowmoor 3-2 Harwick; Brookvale 5-2 Glenmoor; Fairhaven 1-3 Carrow; Dunmere 3-1 Elmstead",
    "Harwick 2-2 Ashford; Glenmoor 3-0 Kestrel; Lowmoor 1-2 Fairhaven; Elmstead 1-1 Brookvale; Carrow 2-2 Dunmere",
    "Ashford 2-2 Glenmoor; Harwick 1-1 Fairhaven; Elmstead 1-0 Kestrel; Dunmere 3-0 Lowmoor; Brookvale 2-0 Carrow",
    "Fairhaven 1-4 Ashford; Glenmoor 3-1 Elmstead; Harwick 0-5 Dunmere; Carrow 3-0 Kestrel; Lowmoor 1-0 Brookvale",
    "Ashford 2-1 Elmstead; Fairhaven 0-0 Dunmere; Carrow 2-2 Glenmoor; Brookvale 1-0 Harwick; Kestrel 2-1 Lowmoor",
    "Dunmere 1-4 Ashford; Elmstead 0-3 Carrow; Fairhaven 0-2 Brookvale; Lowmoor 0-2 Glenmoor; Harwick 3-0 Kestrel",
    "Ashford 1-0 Carrow; Dunmere 2-0 Brookvale; Lowmoor 2-2 Elmstead; Kestrel 3-0 Fairhaven; Glenmoor 4-0 Harwick",
]  # fmt: skip
ROUND9 = [("Brookvale", "Ashford"), ("Carrow", "Lowmoor"), ("Dunmere", "Kestrel"),
          ("Harwick", "Elmstead"), ("Fairhaven", "Glenmoor")]  # fmt: skip


def golden_matches(rounds=ROUNDS, comp=COMP, season=SEASON, start=START, fid0=1000):
    out, fid = [], fid0
    for r, line in enumerate(rounds):
        ko = start + timedelta(days=7 * r)
        for part in line.split("; "):
            m = re.fullmatch(r"(\w+) (\d+)-(\d+) (\w+)", part)
            fid += 1
            out.append(
                Match(
                    fid,
                    ko,
                    comp,
                    season,
                    ID[m[1]],
                    ID[m[4]],
                    int(m[2]),
                    int(m[3]),
                    "home_ground",
                    True,
                    f"Round {r + 1}",
                    None,
                    "FT",
                    None,
                )  # fmt: skip
            )
    return out


def snapshot(matches=None, **kw):
    return rt.RatingsSnapshot.from_matches(
        COMP, SEASON, golden_matches() if matches is None else matches, TEAM_NAMES,
        competition="Example League", **kw,
    )  # fmt: skip


END = START + timedelta(days=7 * 7, microseconds=1)  # after round 8


def payload_for(snap, cutoff, home, away):
    """A State A goal_model block built exactly as the Engine builds it."""
    store = snap.store
    cur = store.league_matches(COMP, SEASON, cutoff)
    lr = gm.league_rates(cur)
    recs = [
        gm.TeamRecord.of(store.team_window(t, cutoff, None, 10_000, competition_id=COMP,
                                           season=SEASON))
        for t in (home, away)
    ]  # fmt: skip
    from dataclasses import asdict

    est = gm.estimate(recs[0], recs[1], lr)
    return {"cutoff": cutoff.isoformat(),
            "goal_model": {"available": True, "league": asdict(lr), **est}}  # fmt: skip


@pytest.fixture(scope="module")
def lg():
    return rt.league_ratings(snapshot(), END)


# =============================================================== golden (§3)
def test_golden_league_rates_and_lse(lg):
    lr = lg["league_rates"]
    assert (lr["matches"], lr["home_goals"], lr["away_goals"]) == (40, 68, 49)
    assert lr["home_rate"] == 1.7 and lr["away_rate"] == 1.225
    assert lr["league_scoring_baseline"] == 1.7 + 1.225
    assert lr["display"]["league_scoring_baseline"] == "2.93"
    assert "descriptor" not in lr  # P2: no descriptive band
    assert lg["league_early_season"] is False and lg["early_season_wording"] is None


def test_golden_ashford_parameters_to_ratings(lg):
    a = rt.team(lg, ID["Ashford"])
    assert (a["played"], a["home_played"], a["away_played"]) == (8, 4, 4)
    assert a["attack_strength_k_s"] == pytest.approx(38.55 / 29.25, abs=1e-15)
    assert a["defence_strength_k_s"] == pytest.approx(24.55 / 29.25, abs=1e-15)
    assert a["attack_tempo_k_t"] == pytest.approx(161.4 / 152.1, abs=1e-15)
    assert a["defence_tempo_k_t"] == pytest.approx(147.4 / 152.1, abs=1e-15)
    assert a["raw_power"] == pytest.approx(157.0265, abs=5e-5)
    assert a["raw_tempo"] == pytest.approx(101.4078, abs=5e-5)
    assert a["display"]["team_tempo_effect_pct"] == "+1.4%"


GOLDEN_TABLE = {  # team: (raw P, P score, P rank, raw T, T score, T rank, team effect)
    "Ashford": ("157.0", "67.6", "1st of 10", "101.4", "63.8", "2nd of 10", "+1.4%"),
    "Glenmoor": ("132.7", "59.6", "2nd of 10", "101.8", "67.5", "1st of 10", "+1.8%"),
    "Dunmere": ("131.3", "59.1", "3rd of 10", "100.2", "51.9", "5th of 10", "+0.2%"),
    "Brookvale": ("124.3", "56.8", "4th of 10", "98.5", "36.4", "10th of 10", "-1.5%"),
    "Carrow": ("115.1", "53.8", "5th of 10", "99.5", "45.9", "6th of 10", "-0.5%"),
    "Elmstead": ("81.0", "42.5", "6th of 10", "99.5", "45.8", "7th of 10", "-0.5%"),
    "Harwick": ("79.1", "41.9", "7th of 10", "100.5", "55.1", "3rd of 10", "+0.5%"),
    "Kestrel": ("74.6", "40.4", "8th of 10", "98.8", "39.4", "8th of 10", "-1.2%"),
    "Lowmoor": ("71.6", "39.4", "9th of 10", "100.5", "55.0", "4th of 10", "+0.5%"),
    "Fairhaven": ("69.3", "38.7", "10th of 10", "98.8", "39.2", "9th of 10", "-1.2%"),
}


def test_golden_table_scores_ranks_and_population(lg):
    for name, exp in GOLDEN_TABLE.items():
        d = rt.team(lg, ID[name])["display"]
        got = (d["raw_power"], d["power_score"], d["power_rank"], d["raw_tempo"],
               d["tempo_score"], d["tempo_rank"], d["team_tempo_effect_pct"])  # fmt: skip
        assert got == exp, name
    sp, st = lg["standardisation"]["power"], lg["standardisation"]["tempo"]
    assert sp["mean"] == pytest.approx(103.603889, abs=1e-6)
    assert sp["sd"] == pytest.approx(30.298872, abs=1e-6)
    assert st["mean"] == pytest.approx(99.961763, abs=1e-6)
    assert st["sd"] == pytest.approx(1.048459, abs=1e-6)
    assert lg["population"] == {"members_m": 10, "rated_n": 10, "rank_population": "rated_teams"}


def test_golden_matchup_brookvale_v_ashford(lg):
    snap = snapshot()
    h, a = ID["Brookvale"], ID["Ashford"]
    m = rt.matchup(lg, h, a, payload_for(snap, END, h, a))
    assert m["available"]
    assert m["dominance_venue"] == pytest.approx(1.0988855598965759, abs=1e-12)
    assert m["matchup_tempo_multiplier"] == pytest.approx(0.9992759194597263, abs=1e-12)
    assert m["strength_total_multiplier"] == pytest.approx(0.9878230618282708, abs=1e-12)
    assert m["fixture_total_vs_league"] == pytest.approx(0.9871077983719674, abs=1e-12)
    assert m["consistency"]["max_abs_error"] <= 1e-12
    d = m["descriptors"]
    assert d["power_difference"]["category"] == "clear_power_edge"
    assert d["power_difference"]["favoured"] == "away" and d["power_difference"]["borderline"]
    assert d["matchup_tempo_effect"]["category"] == "negligible"
    assert d["fixture_total"]["category"] == "typical"
    assert m["summary_sentences"] == [
        "Ashford has a clear model-derived Power edge before venue, close to evenly matched.",
        "With venue taken into account, the model expects Brookvale to score 1.10× as many goals as Ashford.",
        "The combined Tempo effect is negligible (-0.1% goals for both teams compared with "
        "neutral Tempo).",
        "The model expects a typical match for this league (0.99× the league average of "
        "2.93 goals).",
    ]


def test_golden_round9_descriptors(lg):
    snap = snapshot()
    exp = {
        ("Carrow", "Lowmoor"): ("clear_power_edge", "higher_scoring"),
        ("Dunmere", "Kestrel"): ("clear_power_edge", "higher_scoring"),
        ("Harwick", "Elmstead"): ("evenly_matched", "typical"),
        ("Fairhaven", "Glenmoor"): ("clear_power_edge", "typical"),
    }
    for (hn, an), (pcat, fcat) in exp.items():
        h, a = ID[hn], ID[an]
        m = rt.matchup(lg, h, a, payload_for(snap, END, h, a))
        assert m["descriptors"]["power_difference"]["category"] == pcat
        assert m["descriptors"]["fixture_total"]["category"] == fcat
    m = rt.matchup(lg, ID["Dunmere"], ID["Kestrel"],
                   payload_for(snap, END, ID["Dunmere"], ID["Kestrel"]))  # fmt: skip
    assert m["summary_sentences"][-1].endswith("mainly because of the Power imbalance, not Tempo.")


def test_golden_history_ashford_and_kestrel():
    snap = snapshot()
    before = START + timedelta(days=7 * 8)
    h = rt.team_history(snap, ID["Ashford"], before)
    pts = h["points"]
    assert [p["status"] for p in pts] == ["rated"] * 5
    assert [p["display"]["power_score"] for p in pts] == ["65.6", "65.8", "65.3", "67.8", "67.6"]
    assert pts[0]["change"] is None and pts[0]["league_early_season"] is True
    assert all(p["league_early_season"] is False for p in pts[1:])
    c = pts[1]["change"]["display"]
    assert (c["power_score"], c["power_team_effect"], c["power_league_effect"]) == (
        "+0.2", "+5.5", "-5.3")  # fmt: skip
    assert pts[1]["change"]["movement"]["power"]["category"] == "rating_moved_score_steady"
    assert pts[1]["power_rank"] == 2 and pts[0]["power_rank"] == 1
    assert h["provenance"]["class"] == "reconstructed"
    k = rt.team_history(snap, ID["Kestrel"], before)["points"][1]  # after round 5
    assert k["score"] == "0–3" and k["result"] == "L"
    kc = k["change"]
    assert kc["raw_power"] < 0 and kc["power_score"] > 0  # rating fell, score rose
    assert kc["movement"]["power"]["category"] == "rating_down_score_up"
    assert kc["power_rank"] == 1  # 9th -> 10th


def test_history_leading_gaps_and_fewer_than_five():
    snap = snapshot(golden_matches(ROUNDS[:4]))
    pts = rt.team_history(snap, ID["Ashford"], START + timedelta(days=60))["points"]
    assert [p["status"] for p in pts] == ["league_not_yet_rated"] * 3 + ["rated"]
    assert pts[3]["change"] is None  # no previous rated point; never interpolated


# ================================================ equivalence and mathematics
def test_equivalence_with_goal_model_exact(lg):
    snap = snapshot()
    H, A = lg["league_rates"]["home_rate"], lg["league_rates"]["away_rate"]
    for t in lg["teams"]:
        rec = gm.TeamRecord.of(
            snap.store.team_window(
                t["team_id"], END, None, 10_000, competition_id=COMP, season=SEASON
            )
        )
        s, tt, _ = gm.strength_tempo(rec, H, A)
        assert (t["strength"], t["tempo"]) == (s, tt)
        assert t["raw_power"] == 100 * s * s and t["raw_tempo"] == 100 * tt


def test_neutral_benchmark_is_100():
    r = rt.raw_ratings(gm.TeamRecord(), 1.5, 1.2)
    assert r["raw_power"] == 100.0 and r["raw_tempo"] == 100.0


def test_s1_s14_standardisation_properties(lg):
    scores = [t["power_score"] for t in lg["teams"]]
    mu = math.fsum(scores) / len(scores)
    assert mu == pytest.approx(50, abs=1e-9)
    assert math.sqrt(math.fsum((s - mu) ** 2 for s in scores) / len(scores)) == pytest.approx(
        10, abs=1e-9)  # fmt: skip
    vals = {i: float(v) for i, v in enumerate([3, 9, 4, 7, 1, 8, 2, 6, 5, 11], 1)}
    base = rt.standardise(vals, 10)["scores"]
    aff = rt.standardise({k: 2.5 * v + 40 for k, v in vals.items()}, 10)["scores"]
    assert all(abs(base[k] - aff[k]) < 1e-9 for k in base)  # S2
    mean_team = rt.standardise({**vals, 11: math.fsum(vals.values()) / 10}, 11)
    assert mean_team["scores"][11] == pytest.approx(50, abs=1e-12)  # S14: a team at mu is 50


def test_s3_s13_permutation_and_determinism():
    ms = golden_matches()
    shuffled = ms[:]
    random.Random(7).shuffle(shuffled)
    a, b = rt.league_ratings(snapshot(ms), END), rt.league_ratings(snapshot(shuffled), END)
    assert a["teams"] == b["teams"] and a["provenance"] == b["provenance"]


def test_s4_ties_rank_1224_and_display():
    ranks = rt.competition_ranks({1: 5.0, 2: 7.0, 3: 5.0, 4: 1.0})
    assert ranks == {2: (1, False), 1: (2, True), 3: (2, True), 4: (4, False)}
    assert rt.display((2, 20, True), "rank") == "=2nd of 20"
    assert rt.display((11, 20, False), "rank") == "11th of 20"
    assert rt.display((22, 24, False), "rank") == "22nd of 24"


def test_s5_samuelson_bound_unclamped():
    for n in (20, 40):  # N <= 26 stays within [0, 100]; N = 40 exceeds 100, unclamped
        out = rt.standardise({i: 1.0 if i else 1000.0 for i in range(n)}, n)
        assert out["scores"][0] == pytest.approx(50 + 10 * math.sqrt(n - 1), abs=1e-9)
    assert out["scores"][0] > 100


@pytest.mark.parametrize("vals,reason", [
    ({i: 5.0 for i in range(10)}, "insufficient_spread"),
    ({i: 5.0 + (1e-12 if i == 0 else 0) for i in range(10)}, "insufficient_spread"),
    ({i: (float("nan") if i == 3 else 1.0 + i) for i in range(10)}, "invalid_inputs"),
    ({i: (-1.0 if i == 3 else 1.0 + i) for i in range(10)}, "invalid_inputs"),
])  # fmt: skip
def test_s6_s7_unavailable_never_50(vals, reason):
    out = rt.standardise(vals, 10)
    assert not out["available"] and out["reason"] == reason and out["scores"] is None


def test_s8_population_rules():
    vals = {i: 1.0 + i for i in range(10)}
    assert rt.standardise(dict(list(vals.items())[:9]), 10)["reason"] == "population_incomplete"
    assert rt.standardise(dict(list(vals.items())[:9]), 9)["reason"] == "population_too_small"
    assert rt.standardise(vals, 10)["available"]


def test_s9_decomposition_exact(lg):
    snap = snapshot()
    for name in NAMES:
        for p in rt.team_history(snap, ID[name], END + timedelta(days=1))["points"]:
            c = p["change"]
            if c:
                for metric in ("power", "tempo"):
                    total = c[f"{metric}_team_effect"] + c[f"{metric}_league_effect"]
                    assert total == pytest.approx(c[f"{metric}_score"], abs=1e-9)
    t, le = rt.decomposition(100.0, 101.0, 20.0, 100.0, 103.0, 25.0)
    assert t == 0.0  # unchanged raw -> team effect 0
    t, le = rt.decomposition(100.0, 101.0, 20.0, 110.0, 101.0, 20.0)
    assert le == 0.0  # unchanged mean and sd -> league effect 0


def test_s11_retrospective_cutoff_consistency():
    """Ratings at a cutoff equal those from a store truncated at it: later matches,
    including corrections to them, change nothing."""
    ms = golden_matches()
    cut = START + timedelta(days=7 * 5, microseconds=1)  # after round 6
    full = rt.league_ratings(snapshot(ms, season_teams=set(ID.values())), cut)
    trunc = rt.league_ratings(
        snapshot([m for m in ms if m.kickoff < cut], season_teams=set(ID.values())), cut
    )
    later_changed = [replace(m, home_goals=9) if m.kickoff >= cut else m for m in ms]
    chg = rt.league_ratings(snapshot(later_changed, season_teams=set(ID.values())), cut)
    assert full["teams"] == trunc["teams"] == chg["teams"]
    assert full["provenance"]["calculation_digest"] == chg["provenance"]["calculation_digest"]
    assert full["provenance"]["source_digest"] != chg["provenance"]["source_digest"]


def test_simultaneous_kickoffs_included_in_observation():
    snap = snapshot()
    pts = rt.team_history(snap, ID["Ashford"], END + timedelta(days=1))["points"]
    last = pts[-1]
    lg8 = rt.league_ratings(snap, last["cutoff"])
    assert lg8["league_rates"]["matches"] == 40  # all five round-8 matches, same kickoff


# ====================================================== eligibility and states
def test_eligibility_boundaries_19_20_and_zero_goals():
    ms = golden_matches()
    assert rt.league_ratings(snapshot(ms[:19]), END)["ratings_reason"] == \
        "competition_matches_insufficient"  # fmt: skip
    assert rt.league_ratings(snapshot(ms[:20]), END)["ratings_available"]
    zero = [replace(m, home_goals=0, away_goals=0) for m in ms[:20]]
    out = rt.league_ratings(snapshot(zero), END)
    assert out["ratings_reason"] == "competition_goals_zero" and out["teams"] == []


def test_team_min_and_population_incomplete_s23():
    ms = golden_matches()
    # remove all but one of Kestrel's matches: Kestrel unrated, scores unavailable
    keep_one = [m for m in ms if ID["Kestrel"] not in (m.home_id, m.away_id)]
    kest = [m for m in ms if ID["Kestrel"] in (m.home_id, m.away_id)][:1]
    out = rt.league_ratings(snapshot(keep_one + kest, season_teams=set(ID.values())), END)
    assert out["ratings_available"]
    assert [n["team_id"] for n in out["not_rated"]] == [ID["Kestrel"]]
    assert out["not_rated"][0]["reason"] == "team_matches_insufficient"
    assert out["standardisation"]["power"]["reason"] == "population_incomplete"
    assert all(t["power_score"] is None and t["power_rank"] for t in out["teams"])
    assert all(t["display"]["power_score"] is None for t in out["teams"])
    assert all(t["display"]["power_rank"].endswith(" of 9 rated") for t in out["teams"])


def test_early_season_flag_is_informational_only():
    ms = golden_matches(ROUNDS[:4])  # 20 matches, every team on 4 played
    out = rt.league_ratings(snapshot(ms), END)
    assert out["league_early_season"] and out["early_season_wording"] == rt.EARLY_SEASON_WORDING
    assert out["standardisation"]["power"]["available"]  # no extra restriction
    assert all(t["early_season"] for t in out["teams"])


def test_uefa_not_rated():
    ms = [replace(m, competition_id=2) for m in golden_matches()]
    snap = rt.RatingsSnapshot.from_matches(2, SEASON, ms, TEAM_NAMES)
    out = rt.league_ratings(snap, END)
    assert out["ratings_reason"] == "european_competition" and out["teams"] == []


def test_neutral_venue_excluded_from_rates_included_in_records():
    ms = golden_matches()
    ms[0] = replace(ms[0], venue_classification="neutral")  # Ashford 4-0 Lowmoor
    out = rt.league_ratings(snapshot(ms), END)
    assert out["league_rates"]["matches"] == 39
    assert rt.team(out, ID["Ashford"])["played"] == 8
    hist = rt.team_history(snapshot(ms), ID["Ashford"], END)["points"]
    assert all(p["venue"] != "neutral" for p in hist)  # first match is outside the last five


def test_other_seasons_and_competitions_ignored():
    ms = golden_matches() + golden_matches(season=2025, fid0=5000) + golden_matches(
        comp=39, fid0=9000)  # fmt: skip
    assert rt.league_ratings(snapshot(ms), END)["teams"] == rt.league_ratings(
        snapshot(), END)["teams"]  # fmt: skip


def test_team_not_in_season():
    out = rt.team_history(snapshot(), 777, END)
    assert out["available"] is False and out["reason"] == "team_not_in_season"


# ========================================= matchup coupling and guard (S24, L2)
def test_s24_no_payload_no_matchup_but_team_ratings_available(lg):
    for p in (None, {"goal_model": {"available": False}}):
        m = rt.matchup(lg, ID["Brookvale"], ID["Ashford"], p)
        assert m == {
            "home_team_id": ID["Brookvale"],
            "away_team_id": ID["Ashford"],
            "available": False,
            "reason": "matchup_requires_state_a_baseline",
        }
    assert rt.team(lg, ID["Ashford"])["power_score"] is not None


@pytest.mark.parametrize("mutate", [
    lambda p: p["goal_model"].__setitem__("lambda_home", p["goal_model"]["lambda_home"] + 1e-9),
    lambda p: p["goal_model"]["home_team"].__setitem__("tempo", 1.0),
    lambda p: p["goal_model"]["league"].__setitem__("current_matches", 39),
    lambda p: p.__setitem__("cutoff", START.isoformat()),
])  # fmt: skip
def test_consistency_guard_rejects_mixed_values(lg, mutate):
    snap = snapshot()
    p = payload_for(snap, END, ID["Brookvale"], ID["Ashford"])
    mutate(p)
    m = rt.matchup(lg, ID["Brookvale"], ID["Ashford"], p)
    assert m["available"] is False and m["reason"] == "ratings_inconsistent"
    assert "power_ratio" not in m and "summary_sentences" not in m


def test_l2_identities_on_all_round9(lg):
    snap = snapshot()
    for hn, an in ROUND9:
        h, a = ID[hn], ID[an]
        m = rt.matchup(lg, h, a, payload_for(snap, END, h, a))
        assert (
            abs(
                m["fixture_total_vs_league"]
                - m["matchup_tempo_multiplier"] * m["strength_total_multiplier"]
            )
            <= 1e-12
        )
        assert abs(m["dominance_venue"] - m["lambda_home"] / m["lambda_away"]) <= 1e-12


def test_s10_scores_never_feed_matchup(lg, monkeypatch):
    snap = snapshot()
    h, a = ID["Brookvale"], ID["Ashford"]
    p = payload_for(snap, END, h, a)
    clean = rt.matchup(lg, h, a, p)
    poisoned = {**lg, "teams": [{**t, "power_score": 1e9, "tempo_score": -1e9}
                                for t in lg["teams"]]}  # fmt: skip
    dirty = rt.matchup(poisoned, h, a, p)
    keys = [k for k in clean if k not in ("summary_sentences", "descriptors", "display",
                                          "consistency")]  # fmt: skip
    assert {k: clean[k] for k in keys} == {k: dirty[k] for k in keys}


def test_s10_static_isolation():
    src = pathlib.Path(rt.__file__).read_text()
    imports = {n.module for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)}
    imports |= {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import)
                for a in n.names}  # fmt: skip
    banned = ("dash", "diski9.api_football", "diski9.research_providers", "diski9.ingestion",
              "httpx", "openai", "diski9.app")  # fmt: skip
    assert not [m for m in imports if m and m.startswith(banned)]
    gm_src = pathlib.Path(gm.__file__).read_text()
    assert "ratings" not in gm_src  # the Goal Model never reads ratings or scores


# ======================================================= League Scoring Environment
def test_l4_cross_league_list():
    a = snapshot()
    b = rt.RatingsSnapshot.from_matches(  # a low-scoring league
        40, SEASON, [replace(m, competition_id=40, home_goals=min(m.home_goals, 1),
                             away_goals=0) for m in golden_matches()], TEAM_NAMES,
        competition="Low League")  # fmt: skip
    c = rt.RatingsSnapshot.from_matches(  # below 20 matches
        61, SEASON, [replace(m, competition_id=61) for m in golden_matches()[:10]], TEAM_NAMES,
        competition="Young League")  # fmt: skip
    u = rt.RatingsSnapshot.from_matches(
        2, SEASON, [replace(m, competition_id=2) for m in golden_matches()], TEAM_NAMES
    )
    out = rt.league_scoring_environments([c, b, u, a], END)
    ids = [e["competition_id"] for e in out["entries"]]
    assert ids == [COMP, 40, 61]  # sorted highest first, unavailable last, UEFA excluded
    young = out["entries"][-1]
    assert young["available"] is False and young["league_scoring_baseline"] is None
    assert young["reason"] == "competition_matches_insufficient"
    assert out["reference_line"] == 2.5 and "over or under 2.5" in out["reference_note"]


# ============================================= digests and invalidation (R5)
@pytest.mark.parametrize("change", [
    lambda m: replace(m, home_goals=m.home_goals + 1),  # score correction
    lambda m: replace(m, stats_eligible=False),  # status change to excluded
    lambda m: replace(m, venue_classification="neutral"),  # reclassification, no version row
    lambda m: replace(m, kickoff=END + timedelta(hours=1)),  # kickoff moved across cutoff
])  # fmt: skip
def test_invalidation_at_unchanged_cutoff(change):
    ms = golden_matches()
    base = rt.league_ratings(snapshot(ms, season_teams=set(ID.values())), END)
    ms2 = ms[:]
    ms2[12] = change(ms2[12])
    new = rt.league_ratings(snapshot(ms2, season_teams=set(ID.values())), END)
    assert new["provenance"]["calculation_digest"] != base["provenance"]["calculation_digest"]
    assert new["provenance"]["rating_id"] != base["provenance"]["rating_id"]


def test_rating_id_stable_and_shaped(lg):
    again = rt.league_ratings(snapshot(), END)
    assert again["provenance"]["rating_id"] == lg["provenance"]["rating_id"]
    assert re.fullmatch(r"ptr1:[0-9a-f]{32}", lg["provenance"]["rating_id"])
    assert lg["provenance"]["goal_model_version"] == "1.1"
    assert lg["provenance"]["params_hash"] == gm.params_hash()
    with pytest.raises(ValueError):
        rt.league_ratings(snapshot(), END, provenance="sealed")


# ===================================================== descriptors and display
@pytest.mark.parametrize("score,cat,border", [
    (39.99, "well_below", True), (40.0, "below", True), (44.0, "below", True),
    (45.0, "around", True), (50.0, "around", False), (54.99, "around", True),
    (55.0, "above", True), (57.5, "above", False), (60.0, "well_above", True),
    (61.01, "well_above", False),
])  # fmt: skip
def test_position_bands(score, cat, border):
    assert rt.position_descriptor(score) == {"category": cat, "borderline": border}


@pytest.mark.parametrize("ratio,cat,fav,border", [
    (1.0, "evenly_matched", None, False), (1.2124, "evenly_matched", None, False),
    (1.24, "evenly_matched", None, True), (1.25, "clear_power_edge", "home", True),
    (1 / 1.6, "clear_power_edge", "away", False), (1.99, "clear_power_edge", "home", True),
    (2.0, "strong_power_edge", "home", True), (1 / 2.3, "strong_power_edge", "away", False),
])  # fmt: skip
def test_power_difference_bands(ratio, cat, fav, border):
    d = rt.power_difference_descriptor(ratio)
    assert (d["category"], d["favoured"], d["borderline"]) == (cat, fav, border)


@pytest.mark.parametrize("eff,cat,direction,border", [
    (0.0, "negligible", "none", False), (1.99, "negligible", "increase", True),
    (-1.99, "negligible", "decrease", True), (2.0, "modest", "increase", True),
    (-3.5, "modest", "decrease", False), (-5.0, "notable", "decrease", True),
    (8.0, "notable", "increase", False),
])  # fmt: skip
def test_tempo_effect_absolute_magnitude_direction_kept(eff, cat, direction, border):
    assert rt.tempo_effect_descriptor(eff) == {
        "category": cat, "direction": direction, "borderline": border}  # fmt: skip


@pytest.mark.parametrize("x,cat,border", [
    (0.9449, "lower_scoring", False), (0.95, "typical", True), (1.0, "typical", False),
    (1.05, "typical", True), (1.0501, "higher_scoring", True), (1.2, "higher_scoring", False),
])  # fmt: skip
def test_fixture_total_bands(x, cat, border):
    assert rt.fixture_total_descriptor(x) == {"category": cat, "borderline": border}


def test_similar_and_movement_rules():
    assert rt.similar_power(50.0, 54.99) and not rt.similar_power(50.0, 55.0)
    assert rt.similar_tempo(1.8, 0.81) and not rt.similar_tempo(1.8, 0.8)
    assert rt.movement_category(0.3, -0.4) == "little_change"
    assert rt.movement_category(0.2, 3.0) == "mostly_league"
    assert rt.movement_category(5.5, -5.3) == "rating_moved_score_steady"
    assert rt.movement_category(4.1, -1.6) == "same_direction"
    assert rt.movement_category(1.0, -1.6) == "rating_up_score_down"
    assert rt.movement_category(-2.4, 4.2) == "rating_down_score_up"
    assert rt.movement_text(4.1, -1.6) == "Rating improved and its league-relative score rose."


def test_tempo_position_word_always_carries_effect(lg):
    g = rt.team(lg, ID["Glenmoor"])  # highest Tempo score, negligible effect
    assert g["tempo_text"] == (
        "Tempo well above the league average, with a negligible effect on goals (+1.8%)"
    )
    assert g["descriptors"]["tempo_effect"]["category"] == "negligible"  # from raw, not score
    assert g["descriptors"]["tempo_position"]["category"] == "well_above"
    for t in lg["teams"]:
        assert "league average" in t["tempo_text"] and " goals (" in t["tempo_text"]
        assert t["descriptors"]["tempo_effect"] == rt.tempo_effect_descriptor(
            t["team_tempo_effect_pct"]
        )
    assert rt.tempo_text(None, -5.2) == "Tempo has a notable decrease in goals (-5.2%)"


def test_display_rules():
    assert rt.display(2.925, "goals_per_match") == "2.93"  # half-up on the shortest repr
    assert rt.display(67.65, "score") == "67.7"
    assert rt.display(-0.04, "score_change") == "0.0"  # never "-0.0" or "+0.0"
    assert rt.display(0.2, "score_change") == "+0.2"
    assert rt.display(-0.0724, "tempo_effect_pct") == "-0.1%"
    assert rt.display(1.0988855, "ratio") == "1.10×"
    assert rt.display(0.99927, "multiplier") == "0.999"
    assert rt.display(None, "score") is None
    with pytest.raises(ValueError):
        rt.display(1.0, "percent_of_100")


def test_wording_string_rules(lg):
    """No bare "edge"; no "%" after a score; no recommendation words; no
    historical/frozen/immutable rating wording; no "league baseline" label."""
    snap = snapshot()
    texts = []
    for hn, an in ROUND9 + [("Ashford", "Fairhaven"), ("Ashford", "Glenmoor")]:
        h, a = ID[hn], ID[an]
        texts += rt.matchup(lg, h, a, payload_for(snap, END, h, a))["summary_sentences"]
    texts += [t["tempo_text"] for t in lg["teams"]] + list(rt.MOVEMENT_TEXT.values())
    texts += list(rt.REASONS.values()) + [rt.EARLY_SEASON_WORDING, rt.LSE_NOTE]
    blob = " ".join(texts)
    assert not re.search(r"(?<!Power )\bedge\b", blob)
    assert not re.search(r"\b(bet|back|value|stake|tip)\b", blob, re.I)
    assert not re.search(r"historical rating|frozen|immutable|league baseline", blob, re.I)
    for t in lg["teams"]:
        assert "%" not in t["display"]["power_score"] + t["display"]["tempo_score"]


# ================================================================== performance
def test_s22_performance_24_teams():
    names = {i: f"T{i}" for i in range(1, 25)}
    rng = random.Random(5)
    ms, fid = [], 1
    teams_ = list(range(1, 25))
    for r in range(20):
        ko = START + timedelta(days=7 * r)
        rng.shuffle(teams_)
        for i in range(0, 24, 2):
            ms.append(
                Match(
                    fid,
                    ko,
                    COMP,
                    SEASON,
                    teams_[i],
                    teams_[i + 1],
                    rng.randint(0, 4),
                    rng.randint(0, 3),
                    "home_ground",
                    True,
                    None,
                    None,
                    "FT",
                    None,
                )
            )
            fid += 1
    snap = rt.RatingsSnapshot.from_matches(COMP, SEASON, ms, names)
    cut = START + timedelta(days=200)
    t0 = time.perf_counter()
    rt.league_ratings(snap, cut)
    rt.team_history(snap, 1, cut)
    rt.team_history(snap, 2, cut)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.5, elapsed  # design budget 50 ms; generous bound for shared CI hosts


def test_guard_compares_cutoff_instants_not_strings(lg):
    from datetime import timezone as tz

    snap = snapshot()
    h, a = ID["Brookvale"], ID["Ashford"]
    p = payload_for(snap, END, h, a)
    p["cutoff"] = END.astimezone(tz(timedelta(hours=2))).isoformat()  # same instant, SAST
    assert rt.matchup(lg, h, a, p)["available"]
    p["cutoff"] = "not a time"
    assert rt.matchup(lg, h, a, p)["reason"] == "ratings_inconsistent"
