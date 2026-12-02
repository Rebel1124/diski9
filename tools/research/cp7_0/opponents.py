"""CP7.0 (research only): computer opponents, one shared weighted-random strategy engine.

Question: can one bounded engine, with a small table of preference weights per
opponent, give 20 computer opponents genuinely different and always A3-valid nine-pick
portfolios, and do their results then arise only from their selections and the
(simulated) football outcomes?

Data (point-in-time, read-only; nothing invented):
* ``docs/research/weekly_challenge_risk/pool_weekend.json``: the real weekend pool
  captured on 17 Nov 2026 22:00 UTC (consensus odds, vig-free market probabilities,
  bookmaker groups, Goal Model probabilities and market-implied and model goal rates).
  It is the only real multi-league weekend pool on file (CP3B-0 feasibility memo):
  there are no historical pre-entry odds to replay, so no historical replay is run.
* Every outcome is built with the production ``make_outcome`` and assessed with the
  production A3 configuration (``a3-432-v1``); every portfolio is validated with the
  production ``validate_portfolio``; payouts use the production ``settle_entry`` and
  ``outcome_wins``; weekly points use the production ``score_round`` and championship
  tables ``aggregate_championship`` (points-150-75-v2).

Selection behaviour (outcome-independent) is measured on the real pool: one
portfolio per opponent per seed, 500 seeds (as if the same pool were offered 500
times). Results need outcomes, which are **simulated**, never observed: each simulated
week draws a 90-minute score for every pool fixture from independent Poisson goals with
(a) the market-implied goal rates ("market truth") or (b) the Goal Model rates ("model
truth"). The pool is the same every week (a limitation: real weeks differ). Twenty
opponents form a bot-only competitive round each week; ten weeks form a championship
(1,000 weeks: 100 championships).

Nothing here touches a competition database, makes a provider request or changes the
competition. Run (a few minutes):
  .venv/bin/python tools/research/cp7_0/opponents.py [--weeks N] [--out DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from itertools import combinations
from pathlib import Path

import numpy as np

from diski9.challenge import scoring as sc
from diski9.challenge.config import A3_432_V1
from diski9.challenge.settle import Leg, outcome_wins, settle_entry
from diski9.challenge.structured import (
    _bands_by_fixture,
    _match,
    assess_outcome,
    make_outcome,
    selection_blocks,
    validate_portfolio,
)

ROOT = Path(__file__).resolve().parents[3]
POOL = ROOT / "docs" / "research" / "weekly_challenge_risk" / "pool_weekend.json"
OUT = ROOT / "docs" / "research" / "cp7_0"
CONFIG = A3_432_V1
SEED = 20261202
SEEDS = 500  # selection study
WEEKS = 1_000  # results study (100 ten-round championships)
ORDER = ("A", "B", "C")  # buckets are filled in this order (A has the scarcest supply)


# ------------------------------------------------------------------ features
@dataclass(frozen=True)
class Item:
    """One eligible pool outcome with the engine's features (all bounded)."""

    outcome: object  # ChallengeOutcome
    bucket: str
    fixture: int
    league: int
    market: str
    side: str
    p: float  # vig-free market probability
    odds: Decimal
    pm: float | None  # model probability (None: not available)
    f: dict = field(default_factory=dict)


def clip(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


def features(o, bucket: str) -> dict:
    band = next(b.band for b in CONFIG.buckets if b.code == bucket)
    lo, hi = band.lower, band.upper
    p, pm, odds = o.market_probability, o.model_probability, float(o.reference_odds)
    known = pm is not None
    pm_eff = pm if known else p  # no model: neutral (the market's own view)
    market, side = str(o.market), str(o.outcome)
    return {
        "prob": clip((p - lo) / (hi - lo), 0.0, 1.0),  # within-bucket position
        "model": clip((pm_eff - lo) / (hi - lo), 0.0, 1.0),
        "edge": clip((pm_eff - p) / 0.10) if known else 0.0,  # absolute edge, +-10 pp
        "ev": clip((pm_eff * odds - 1.0) / 0.25) if known else 0.0,  # model EV, +-25 %
        # relative disagreement, never negative: max(0, log(pm / p)) scaled at x1.5
        "rel_pos": clip(max(0.0, math.log(pm_eff / p)) / math.log(1.5), 0.0, 1.0),
        "x1x2": float(market == "1X2"),
        "xdraw": float(side == "DRAW"),
        "xover": float(side == "OVER_2_5"),
        "xunder": float(side == "UNDER_2_5"),
        "xbtts": float(market == "BTTS"),
        "xgoals": float(market in ("OU25", "BTTS")),
        "known": float(known),
    }


# ------------------------------------------------------------------ strategies
@dataclass(frozen=True)
class Strategy:
    key: str
    name: str
    family: str
    betas: dict  # log-weight = sum(beta * feature)
    league_repeat: float = 0.0  # log-weight per earlier pick in the same league
    market_repeat: float = 0.0  # log-weight per earlier pick in the same market
    fixture_uniform: bool = False  # The Wizard: uniform over fixtures, then outcomes
    varies: bool = False  # The Magician: new random preferences every round


STRONG, MODERATE, MARKET = 3.0, 1.5, 2.0
STRATEGIES = (
    Strategy("captain_cautious", "Captain Cautious", "Conservatives", {"prob": STRONG}),
    Strategy("guardian", "The Guardian", "Conservatives", {"prob": MODERATE}),
    Strategy("banker", "The Banker", "Conservatives", {"prob": MODERATE, "x1x2": MARKET}),
    Strategy("safe_hands", "Safe Hands", "Conservatives", {"prob": MODERATE, "xgoals": MARKET}),
    Strategy("professor", "The Professor", "Analysts", {"ev": STRONG}),
    Strategy("mathematician", "The Mathematician", "Analysts", {"edge": STRONG}),
    Strategy("statistician", "The Statistician", "Analysts", {"model": STRONG}),
    Strategy("tactician", "The Tactician", "Analysts", {"model": MODERATE, "ev": MODERATE}),
    Strategy("maverick", "The Maverick", "Risk Takers", {"prob": -STRONG}),
    Strategy("underdog", "The Underdog", "Risk Takers", {"prob": -MODERATE, "x1x2": MARKET}),
    Strategy("contrarian", "The Contrarian", "Risk Takers", {"rel_pos": STRONG, "prob": -0.5}),
    Strategy("dark_horse", "The Dark Horse", "Risk Takers", {"prob": -MODERATE}),
    Strategy("goal_machine", "Goal Machine", "Market Specialists", {"xover": MARKET}),
    Strategy("the_wall", "The Wall", "Market Specialists", {"xunder": MARKET}),
    Strategy("double_trouble", "Double Trouble", "Market Specialists", {"xbtts": MARKET}),
    Strategy("diplomat", "The Diplomat", "Market Specialists", {"xdraw": 2.5}),
    Strategy("wizard", "The Wizard", "Unpredictables", {}, fixture_uniform=True),
    Strategy("explorer", "The Explorer", "Unpredictables", {}, league_repeat=-2.0),
    Strategy("avenger", "The Avenger", "Unpredictables", {}, market_repeat=-1.5),
    Strategy("magician", "The Magician", "Unpredictables", {}, varies=True),
)
MAGIC_FEATURES = ("prob", "model", "edge", "ev", "x1x2", "xdraw", "xover", "xunder", "xbtts")


def seed_for(*parts) -> int:
    """Reproducible: the same round, opponent and strategy version give the same draw."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(h[:8], "big")


def magician_betas(rng: np.random.Generator) -> dict:
    """Three randomly chosen preferences with weights in [-2.5, 2.5] (one draw per round)."""
    chosen = rng.choice(len(MAGIC_FEATURES), size=3, replace=False)
    return {MAGIC_FEATURES[i]: float(rng.uniform(-2.5, 2.5)) for i in chosen}


# ------------------------------------------------------------------ the engine
class Pool:
    def __init__(self, path: Path = POOL):
        raw = json.loads(path.read_text())
        self.as_of = datetime.fromisoformat(raw["as_of"])
        self.fixtures = {f["fixture_id"]: f for f in raw["fixtures"]}
        outcomes = []
        for f in raw["fixtures"]:
            for o in f["outcomes"]:
                if o["p_market"] is None or o["odds"] is None:
                    continue
                outcomes.append(make_outcome(f["fixture_id"], o["market"], o["outcome"],
                                             o["p_market"], Decimal(o["odds"]), o["p_model"],
                                             o["groups"], self.as_of, f["league_id"]))  # fmt: skip
        self.assess = [assess_outcome(o, self.as_of, CONFIG) for o in outcomes]
        self.pool = [a.outcome for a in self.assess]
        self.items = [
            Item(a.outcome, a.bucket, a.outcome.fixture_id, a.outcome.league_id,
                 str(a.outcome.market), str(a.outcome.outcome), a.outcome.market_probability,
                 a.outcome.reference_odds, a.outcome.model_probability,
                 features(a.outcome, a.bucket))
            for a in self.assess if a.eligible
        ]  # fmt: skip
        self.bands = _bands_by_fixture(self.assess)


def allowed(pool: Pool, chosen: list[Item]) -> list[Item]:
    """Outcomes that can be added now without making completion impossible (the
    production rule of ``selection_blocks``, evaluated once per fixture)."""
    used = {i.fixture for i in chosen}
    remaining = {b.code: b.selections for b in CONFIG.buckets}
    for i in chosen:
        remaining[i.bucket] -= 1
    ok_fixture: dict = {}
    out = []
    for it in pool.items:
        if it.fixture in used or remaining[it.bucket] == 0:
            continue
        key = (it.fixture, it.bucket)
        if key not in ok_fixture:
            need = dict(remaining)
            need[it.bucket] -= 1
            bands = {f: b for f, b in pool.bands.items() if f not in used and f != it.fixture}
            ok_fixture[key] = _match(need, bands)
        if ok_fixture[key]:
            out.append(it)
    return out


def build(pool: Pool, s: Strategy, rng: np.random.Generator) -> list[Item]:
    """One portfolio: slot by slot (buckets A, B, C), a weighted random draw among the
    outcomes that keep the portfolio completable. Never retries, never fails on a valid
    pool (completability is checked before every draw)."""
    betas = magician_betas(rng) if s.varies else s.betas
    chosen: list[Item] = []
    for bucket in ORDER:
        for _ in range(next(b.selections for b in CONFIG.buckets if b.code == bucket)):
            cands = [i for i in allowed(pool, chosen) if i.bucket == bucket]
            if s.fixture_uniform:
                per_fixture = Counter(i.fixture for i in cands)
                w = np.array([1.0 / per_fixture[i.fixture] for i in cands])
            else:
                leagues = Counter(i.league for i in chosen)
                markets = Counter(i.market for i in chosen)
                logw = np.array([
                    sum(b * i.f[k] for k, b in betas.items())
                    + s.league_repeat * leagues[i.league] + s.market_repeat * markets[i.market]
                    for i in cands
                ])  # fmt: skip
                w = np.exp(logw - logw.max())
            chosen.append(cands[int(rng.choice(len(cands), p=w / w.sum()))])
    return chosen


def legs(portfolio: list[Item]) -> list[Leg]:
    return [Leg(k, i.fixture, i.market, i.side, i.bucket, i.odds)
            for k, i in enumerate(portfolio)]  # fmt: skip


# ------------------------------------------------------------------ selection study
def selection_study(pool: Pool, seeds: int) -> dict:
    per: dict = {}
    cross = {"checked": 0, "mismatch": 0}
    portfolios = {s.key: [] for s in STRATEGIES}
    invalid = Counter()
    for s in STRATEGIES:
        for k in range(seeds):
            rng = np.random.default_rng(seed_for(SEED, "round", k, s.key, "v1"))
            p = build(pool, s, rng)
            try:
                validate_portfolio([i.outcome for i in p], pool.as_of, CONFIG, pool.pool)
            except Exception:  # noqa: BLE001 - counted, never hidden
                invalid[s.key] += 1
            portfolios[s.key].append(p)
            if k < 3:  # cross-check the fast completability rule against production
                chosen = []
                for i in p:
                    blocks = selection_blocks([c.outcome for c in chosen], pool.pool, pool.as_of,
                                              CONFIG)  # fmt: skip
                    fast = {c.outcome.key for c in allowed(pool, chosen)}
                    prod = {it.outcome.key for it in pool.items if it.outcome.key not in blocks}
                    cross["checked"] += 1
                    cross["mismatch"] += int(fast != prod)
                    chosen.append(i)
    for s in STRATEGIES:
        ps = portfolios[s.key]
        by_bucket = {b: [i.p for p in ps for i in p if i.bucket == b] for b in ORDER}
        allp = [i for p in ps for i in p]
        known = [i for i in allp if i.pm is not None]
        markets = Counter(f"{i.market}:{i.side}" for i in allp)
        leagues_per = [len({i.league for i in p}) for p in ps]
        markets_per = [len({i.market for i in p}) for p in ps]
        keys = Counter(tuple(sorted(i.outcome.key for i in p)) for p in ps)
        per[s.key] = {
            "name": s.name, "family": s.family, "valid": seeds - invalid[s.key], "built": seeds,
            "avg_market_probability": {b: round(float(np.mean(v)), 4)
                                       for b, v in by_bucket.items()},
            "avg_model_probability": round(float(np.mean([i.pm for i in known])), 4),
            "avg_model_edge_pp": round(100 * float(np.mean([i.pm - i.p for i in known])), 2),
            "avg_model_ev_pct": round(100 * float(np.mean([i.pm * float(i.odds) - 1
                                                            for i in known])), 2),
            "market_share": {k: round(v / len(allp), 3) for k, v in markets.most_common()},
            "avg_leagues": round(float(np.mean(leagues_per)), 2),
            "avg_markets": round(float(np.mean(markets_per)), 2),
            "distinct_portfolios": len(keys),
        }  # fmt: skip
    # overlap between opponents in the same round (same seed index)
    jac, identical = [], 0
    pairs = list(combinations([s.key for s in STRATEGIES], 2))
    pair_mean = {}
    for a, b in pairs:
        vals = []
        for k in range(seeds):
            x = {i.outcome.key for i in portfolios[a][k]}
            y = {i.outcome.key for i in portfolios[b][k]}
            vals.append(len(x & y) / len(x | y))
            identical += int(x == y)
        pair_mean[f"{a}|{b}"] = float(np.mean(vals))
        jac.extend(vals)
    shared = []
    for k in range(seeds):
        c = Counter(i.outcome.key for s in STRATEGIES for i in portfolios[s.key][k])
        shared.append(max(c.values()))
    top = sorted(pair_mean.items(), key=lambda kv: -kv[1])
    return {
        "per_strategy": per,
        "crosscheck_selection_blocks": cross,
        "overlap": {
            "mean_jaccard_all_pairs": round(float(np.mean(jac)), 4),
            "median_jaccard_all_pairs": round(float(np.median(jac)), 4),
            "identical_pairs_in_same_round": identical,
            "pair_rounds": len(pairs) * seeds,
            "most_similar_pairs": [{"pair": k, "mean_jaccard": round(v, 4)} for k, v in top[:8]],
            "least_similar_pairs": [{"pair": k, "mean_jaccard": round(v, 4)} for k, v in top[-5:]],
            "most_shared_outcome_per_round_mean": round(float(np.mean(shared)), 2),
        },
        "portfolios": portfolios,
    }


# ------------------------------------------------------------------ results study
def simulate_scores(pool: Pool, rng: np.random.Generator, truth: str) -> dict:
    out = {}
    for fid, f in pool.fixtures.items():
        lam = f.get("lambda_market") if truth == "market" else f.get("lambda_model")
        if not lam:
            continue
        out[fid] = (int(rng.poisson(lam[0])), int(rng.poisson(lam[1])))
    return out


def results_study(pool: Pool, weeks: int) -> dict:
    """Both truth scenarios on the same portfolios (common random numbers: each week's
    portfolios are built once; the two scenarios draw their scores independently)."""
    truths = ("market", "model")
    rng_scores = {t: np.random.default_rng(seed_for(SEED, "scores", t)) for t in truths}
    acc = {t: {"gross": {s.key: [] for s in STRATEGIES}, "points": {s.key: [] for s in STRATEGIES},
               "wins": Counter(), "pos": {s.key: [] for s in STRATEGIES},
               "cpts": {s.key: [] for s in STRATEGIES}, "rounds": []} for t in truths}  # fmt: skip
    for w in range(weeks):
        built = {s.key: build(pool, s, np.random.default_rng(seed_for(SEED, "week", w, s.key,
                                                                         "v1")))
                 for s in STRATEGIES}  # fmt: skip
        for t in truths:
            a = acc[t]
            scores = simulate_scores(pool, rng_scores[t], t)
            entries = []
            for s in STRATEGIES:
                p = built[s.key]
                verdicts = {
                    (i.fixture, i.market, i.side):
                    ("won" if outcome_wins(i.market, i.side, *scores[i.fixture]) else "lost")
                    for i in p
                }  # fmt: skip
                st = settle_entry(legs(p), verdicts, CONFIG)
                a["gross"][s.key].append(float(st.gross))
                entries.append(sc.EntryResult(s.key, st.gross))
            champ = f"c{w // 10}"
            rr = sc.RoundResult(f"w{w}", champ, sc.classify_round(len(entries), False),
                                tuple(entries), sc.POINTS_150_75_V2.version)  # fmt: skip
            for ws in sc.score_round(rr).scores:
                a["points"][ws.participant_id].append(ws.points)
                if ws.rank == 1:
                    a["wins"][ws.participant_id] += 1
            a["rounds"].append(rr)
            if len(a["rounds"]) == 10:
                for row in sc.aggregate_championship(champ, a["rounds"]).standings:
                    a["pos"][row.participant_id].append(row.rank)
                    a["cpts"][row.participant_id].append(row.points)
                a["rounds"] = []
    out = {}
    for t in truths:
        a, per = acc[t], {}
        for s in STRATEGIES:
            g = np.array(a["gross"][s.key])
            pos, cp = a["pos"][s.key], a["cpts"][s.key]
            per[s.key] = {
                "name": s.name,
                "recovery_rate": round(float((g >= 100).mean()), 4),
                "zero_return_rate": round(float((g == 0).mean()), 4),
                "mean_gross": round(float(g.mean()), 2),
                "median_gross": round(float(np.median(g)), 2),
                "sd_gross": round(float(g.std()), 2),
                "p90_gross": round(float(np.percentile(g, 90)), 2),
                "max_gross": round(float(g.max()), 2),
                "mean_weekly_points": round(float(np.mean(a["points"][s.key])), 1),
                "weekly_wins_incl_shared": a["wins"][s.key],
                "championship_mean_points": round(float(np.mean(cp)), 1),
                "championship_sd_points": round(float(np.std(cp)), 1),
                "championship_mean_rank": round(float(np.mean(pos)), 2),
                "championship_titles_incl_shared": int(sum(1 for r in pos if r == 1)),
                "championship_rank_range": [int(min(pos)), int(max(pos))],
            }
        out[t] = {"truth": t, "weeks": weeks, "championships": weeks // 10, "per_strategy": per}
    return out


def run(weeks: int = WEEKS, seeds: int = SEEDS, out: Path = OUT) -> dict:
    t0 = time.time()
    pool = Pool()
    sel = selection_study(pool, seeds)
    example = {s.key: [{"bucket": i.bucket, "fixture": i.fixture, "league": i.league,
                        "market": i.market, "outcome": i.side, "p_market": round(i.p, 3),
                        "odds": str(i.odds)} for i in sel["portfolios"][s.key][0]]
               for s in STRATEGIES}  # fmt: skip
    sel.pop("portfolios")
    res = results_study(pool, weeks)
    data = {
        "generated_by": "tools/research/cp7_0/opponents.py",
        "pool": {"source": str(POOL.relative_to(ROOT)), "as_of": pool.as_of.isoformat(),
                 "eligible_outcomes": len(pool.items),
                 "by_bucket": dict(Counter(i.bucket for i in pool.items)),
                 "fixtures": len({i.fixture for i in pool.items}),
                 "leagues": len({i.league for i in pool.items}),
                 "with_model": sum(1 for i in pool.items if i.pm is not None)},
        "seeds": {"master": SEED, "selection_rounds": seeds, "result_weeks": weeks},
        "strategies": [{"key": s.key, "name": s.name, "family": s.family, "betas": s.betas,
                        "league_repeat": s.league_repeat, "market_repeat": s.market_repeat,
                        "fixture_uniform": s.fixture_uniform, "varies": s.varies}
                       for s in STRATEGIES],
        "selection": sel,
        "results": res,
        "example_portfolios_round_0": example,
        "runtime_seconds": round(time.time() - t0, 1),
    }  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(data, indent=1, default=str))
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=WEEKS)
    ap.add_argument("--seeds", type=int, default=SEEDS)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    d = run(a.weeks, a.seeds, a.out)
    print(json.dumps({"runtime_seconds": d["runtime_seconds"], "pool": d["pool"]}))
