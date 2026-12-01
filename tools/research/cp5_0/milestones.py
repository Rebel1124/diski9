"""CP5.0 (research only): championship point distributions for milestone calibration.

Question: under the production championship rules, what share of participants would reach
each candidate cumulative-points threshold in a ten-round championship, and how does that
depend on field size, participation, pricing and dependence? Approved by the owner on
1 Dec 2026 (Phase 8 CP5.0). Simulated and theoretical only: there is no real participant
history, so nothing here is an observed attainment rate.

Method (reusing CP3B-0, ``tools/research/cp3b0/diversification.py``):

* **Weekly entry:** the production A3 structure, 40/30/20 credits on the 4/3/2 buckets plus
  a 10-credit nine-fold (CP3B-0 strategy B). Payouts are rounded half-up to 0.01 credit per
  accumulator (D-15), in integer cents, exactly as CP3B-0 computes them; the gross return is
  the sum of the winning accumulators.
* **Portfolios and performance variation:** every participant has a fixed *style* (one of
  ``STYLES`` levels) between the bottom (riskier selections) and the top (safer selections)
  of each A3 band; each week they enter a portfolio drawn from their style's library
  (positions jittered around the style, then checked with CP3B-0 ``valid_a3``). Safer
  styles recover more often with smaller payouts. This is an assumption about behaviour,
  not observed behaviour.
* **Pricing (CP3B-0):** reference odds (1 - d) / q with true probability = estimate:
  ``d = 0.05`` (5% pricing disadvantage, negative edge), ``0`` (fair) and ``-0.05``
  (a hypothetical genuine 5% positive edge per selection). The last is a sensitivity only:
  it is not something participants can be assumed to achieve.
* **Dependence:** each selection is correct when a latent normal falls below its threshold;
  the latent is sqrt(a) Z_round + sqrt(b) Z_entry + sqrt(1 - a - b) e. Primary: a = b = 0
  (independent). Sensitivity: b = 0.10 (moderate correlation within an entry, as CP3B-0)
  and a = 0.05, b = 0.10 (also a small factor shared by every entry in the round, a proxy
  for participants drawing on the same fixtures).
* **Participation and round eligibility:** ``full`` (everyone enters every round) or
  ``mixed`` (a third each enter each round with probability 1.0, 0.7 or 0.4, i.e. 10, 7 and
  4 rounds in expectation). Each round is classified with production ``classify_round``:
  fewer than five valid entries makes it a practice round, which awards no points and does
  not count. Rounds continue until ten competitive rounds have been played (the production
  ten-counted-round championship), capped at ``MAX_ROUNDS`` (then the championship is
  reported as incomplete and scored on its competitive rounds so far).
* **Scoring:** every championship is scored with production
  ``challenge.scoring.aggregate_championship`` (``points-150-75-v2``: competition ranking,
  full points for ties, nothing without recovery). Participants without a counted entry
  have zero points. No entry is all-void (no void selections are simulated).

Virtual credits only. Championship points measure ranking and recovery within a field; they
are not a measure of profitability, and nothing here suggests that a positive expectation
is achievable.

Run (about a minute on 4 cores): .venv/bin/python tools/research/cp5_0/milestones.py [--scale X]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "research" / "cp3b0"))
import diversification as dv  # noqa: E402

from diski9.challenge import scoring  # noqa: E402

SEED = 20261201
OUT = ROOT / "docs" / "research" / "cp5_0"
FIELDS = (5, 10, 25, 50, 100)
PRICING = {"margin_5": 0.05, "fair": 0.0, "edge_5": -0.05}
DEPENDENCE = {"independent": (0.0, 0.0), "entry_0.10": (0.0, 0.10),
              "entry_0.10_round_0.05": (0.05, 0.10)}  # fmt: skip
PARTICIPATION = {"full": (1.0,), "mixed": (1.0, 0.7, 0.4)}
THRESHOLDS = (75, 100, 150, 200, 250, 300, 400, 500, 600, 750, 1000, 1250)
PERCENTILES = (10, 25, 50, 75, 90, 95, 99)
STYLES = 21  # style levels 0 (riskiest) .. 1 (safest) within the A3 bands
PER_STYLE = 40  # portfolios per style in the library
JITTER = 0.15  # weekly spread of selection positions around the style
TARGET = 24_000  # participant-championships per cell (scaled by --scale)
MIN_CHAMPS = 240
MAX_ROUNDS = 30
RECOVERY = 10_000  # 100.00 credits in cents
STRATEGY = dv.STRATEGIES["B"]  # 40/30/20 + 10 nine-fold


# ------------------------------------------------------------------- portfolio library
def style_portfolio(style: float, rng: np.random.Generator) -> tuple[float, ...]:
    """One valid A3 portfolio around ``style`` (0 = bottom, 1 = top of each band)."""
    while True:
        q = []
        for (lo, hi, inclusive), k in zip(dv.BANDS, dv.SIZES, strict=True):
            top = hi if inclusive else hi - 0.001
            x = np.clip(style + JITTER * rng.standard_normal(k), 0.0, 1.0)
            q += [round(float(lo + v * (top - lo)), 3) for v in x]
        if dv.valid_a3(q):
            return tuple(q)


@dataclass(frozen=True)
class Library:
    portfolios: list  # [style][i] -> 9 probabilities
    thresholds: np.ndarray  # (styles, per_style, 9) latent thresholds
    pays: dict  # d -> (styles, per_style, 4) payout cents (three buckets, nine-fold)
    p_recover: dict  # d -> (styles, per_style) exact weekly recovery probability


def build_library(seed: int = SEED, styles: int = STYLES, per_style: int = PER_STYLE) -> Library:
    rng = np.random.default_rng([seed, 0])
    ports = [[style_portfolio(s / (styles - 1), rng) for _ in range(per_style)]
             for s in range(styles)]  # fmt: skip
    thr = np.array([[dv.thresholds(q) for q in row] for row in ports])
    pays, prec = {}, {}
    for key, d in PRICING.items():
        pc = np.array([[dv.payouts_cents(STRATEGY, dv.accumulator_odds(q, d)) for q in row]
                       for row in ports])  # fmt: skip
        pays[key] = pc
        prec[key] = np.array(
            [
                [
                    float(dv.state_probabilities(q)[dv.gross_by_state(pc[s, i]) >= RECOVERY].sum())
                    for i, q in enumerate(row)
                ]
                for s, row in enumerate(ports)
            ]
        )
    return Library(ports, thr, pays, prec)


def library_of(portfolio: tuple[float, ...]) -> Library:
    """A one-portfolio library: every participant enters ``portfolio`` every week. Used for
    the conservative reference scenario (the CP3B-0 representative portfolio)."""
    pays, prec = {}, {}
    for key, d in PRICING.items():
        pc = dv.payouts_cents(STRATEGY, dv.accumulator_odds(portfolio, d))
        pays[key] = pc[None, None, :]
        prec[key] = np.array([[float(dv.state_probabilities(portfolio)[
            dv.gross_by_state(pc) >= RECOVERY].sum())]])  # fmt: skip
    return Library([[portfolio]], np.array([[dv.thresholds(portfolio)]]), pays, prec)


REFERENCE = dv.PORTFOLIOS["illustrative"]  # CP3B-0: 15.66% recovery at a 5% disadvantage
REFERENCE_FIELDS = (10, 25, 100)


# ------------------------------------------------------------------------- simulation
def _gross_cents(lib: Library, pricing: str, style: np.ndarray, pick: np.ndarray,
                 latent: np.ndarray) -> np.ndarray:  # fmt: skip
    """Gross cents for entries with (style, portfolio index) and latent draws (..., 9)."""
    win = latent < lib.thresholds[style, pick]
    idx = np.cumsum((0,) + dv.SIZES)
    bw = [win[..., idx[j] : idx[j + 1]].all(axis=-1) for j in range(3)]
    pc = lib.pays[pricing][style, pick]
    return (
        pc[..., 0] * bw[0]
        + pc[..., 1] * bw[1]
        + pc[..., 2] * bw[2]
        + pc[..., 3] * (bw[0] & bw[1] & bw[2])
    )


def simulate_cell(lib: Library, field: int, pricing: str, participation: str,
                  dependence: str, champs: int, seed: int = SEED) -> dict:  # fmt: skip
    """Simulate ``champs`` championships of ``field`` participants; score each with
    production ``aggregate_championship``. Returns per-participant points and diagnostics."""
    rates = PARTICIPATION[participation]
    a, b = DEPENDENCE[dependence]
    cfg = scoring.POINTS_150_75_V2
    key = [seed, field, list(PRICING).index(pricing), list(PARTICIPATION).index(participation),
           list(DEPENDENCE).index(dependence)]  # fmt: skip
    rng = np.random.default_rng(key)
    styles, per_style = lib.thresholds.shape[:2]
    points, group, rounds_played, recov = [], [], [], []
    style_of, exact_p = [], []
    practice = incomplete = 0
    recoverers, rec_75, rec_total = [], 0, 0
    for c in range(champs):
        style = rng.integers(0, styles, field)
        grp = np.arange(field) % len(rates)
        rate = np.array(rates)[grp]
        rounds = []
        r = 0
        while sum(x.classification == "competitive" for x in rounds) < cfg.championship_rounds:
            if r == MAX_ROUNDS:
                incomplete += 1
                break
            enter = rng.random(field) < rate
            pick = rng.integers(0, per_style, field)
            eps = rng.standard_normal((field, 9))
            latent = (math.sqrt(a) * rng.standard_normal() + math.sqrt(b)
                      * rng.standard_normal((field, 1)) + math.sqrt(1 - a - b) * eps)  # fmt: skip
            gross = _gross_cents(lib, pricing, style, pick, latent)
            entries = tuple(scoring.EntryResult(f"p{i}", Decimal(int(gross[i])) / 100)
                            for i in np.flatnonzero(enter))  # fmt: skip
            cls = scoring.classify_round(len(entries), False, cfg)
            rounds.append(scoring.RoundResult(f"c{c}r{r}", f"c{c}", cls, entries, cfg.version))
            if cls is scoring.RoundClassification.PRACTICE:
                practice += 1
            r += 1
        table = scoring.aggregate_championship(f"c{c}", rounds, cfg)
        got = {s.participant_id: s for s in table.standings}
        # recovery diagnostics from the production weekly scores of the competitive rounds
        for rr in rounds:
            if rr.classification != "competitive":
                continue
            sc = scoring.score_round(rr, cfg)
            rec = [s for s in sc.scores if s.recovered]
            recoverers.append(len(rec))
            rec_total += len(rec)
            rec_75 += sum(1 for s in rec if s.points == cfg.recovery_points)
        for i in range(field):
            s = got.get(f"p{i}")
            points.append(s.points if s else 0)
            rounds_played.append(s.rounds_entered if s else 0)
            recov.append(s.recoveries if s else 0)
            group.append(int(grp[i]))
            style_of.append(int(style[i]))
            exact_p.append(float(lib.p_recover[pricing][style[i]].mean()))
    return {"field": field, "pricing": pricing, "participation": participation,
            "dependence": dependence, "champs": champs, "points": np.array(points),
            "group": np.array(group), "rounds_played": np.array(rounds_played),
            "recoveries": np.array(recov), "style": np.array(style_of),
            "exact_p": np.array(exact_p), "practice_rounds": practice,
            "incomplete": incomplete, "recoverers": np.array(recoverers),
            "recoveries_at_75": rec_75, "recoveries_total": rec_total}  # fmt: skip


# --------------------------------------------------------------------------- summary
def summarise(points: np.ndarray) -> dict:
    n = len(points)
    return {
        "n": n,
        "mean": round(float(points.mean()), 1),
        "percentiles": {str(q): float(np.percentile(points, q)) for q in PERCENTILES},
        "zero": round(float((points == 0).mean()), 4),
        "reach": {str(t): round(float((points >= t).mean()), 4) for t in THRESHOLDS},
    }


def cell_summary(sim: dict) -> dict:
    out = {k: sim[k] for k in ("field", "pricing", "participation", "dependence", "champs",
                               "practice_rounds", "incomplete")}  # fmt: skip
    out["all"] = summarise(sim["points"])
    if sim["participation"] == "mixed":
        labels = ("10_rounds", "7_rounds", "4_rounds")  # expected rounds per championship
        out["by_group"] = {labels[g]: summarise(sim["points"][sim["group"] == g])
                           for g in range(3)}  # fmt: skip
        out["mean_rounds_played"] = {labels[g]: round(float(
            sim["rounds_played"][sim["group"] == g].mean()), 2) for g in range(3)}  # fmt: skip
    played = sim["rounds_played"].sum()
    out["recovery_rate_simulated"] = (
        round(float(sim["recoveries"].sum() / played), 4) if played else None
    )
    out["mean_recoverers_per_round"] = (
        round(float(sim["recoverers"].mean()), 2) if len(sim["recoverers"]) else None
    )
    out["share_of_recoveries_scoring_75"] = (
        round(sim["recoveries_at_75"] / sim["recoveries_total"], 4)
        if sim["recoveries_total"]
        else None
    )
    return out


def cross_checks(lib: Library, sims: list[dict]) -> list[dict]:
    """Mathematical and production checks; each returns ok plus the compared values."""
    checks = []
    for sim in sims:
        if sim["dependence"] != "independent" or sim["participation"] != "full":
            continue
        n = sim["rounds_played"].sum()
        p_exact = float(sim["exact_p"].mean())  # style-mixture mean of exact P(recover)
        p_sim = float(sim["recoveries"].sum() / n)
        se = math.sqrt(p_exact * (1 - p_exact) / n)  # participants are independent
        checks.append({"check": "simulated recovery rate vs exact 512-state probability",
                       "cell": f"{sim['field']}/{sim['pricing']}", "exact": round(p_exact, 4),
                       "simulated": round(p_sim, 4), "tolerance_3se": round(3 * se, 4),
                       "ok": abs(p_sim - p_exact) <= 3 * se})  # fmt: skip
        if sim["field"] <= 10:
            low = int(((sim["points"] > 0) & (sim["points"] < 90 * sim["recoveries"])).sum())
            checks.append({"check": "fields of ten or fewer: every recovery is a top-ten finish "
                           "(>= 90 points)", "cell": f"{sim['field']}/{sim['pricing']}",
                           "violations": low, "ok": low == 0})  # fmt: skip
        ok = bool((sim["points"] <= 150 * sim["rounds_played"]).all()
                  and (sim["points"] >= 75 * sim["recoveries"]).all()
                  and ((sim["recoveries"] == 0) <= (sim["points"] == 0)).all())  # fmt: skip
        checks.append(
            {
                "check": "75 x recoveries <= points <= 150 x rounds; no recovery, no points",
                "cell": f"{sim['field']}/{sim['pricing']}",
                "ok": ok,
            }
        )
    return checks


def cells(scale: float):
    for field in FIELDS:
        champs = max(MIN_CHAMPS, int(TARGET * scale) // field)
        for pricing in PRICING:
            for participation in PARTICIPATION:
                yield field, pricing, participation, "independent", champs
        for dependence in ("entry_0.10", "entry_0.10_round_0.05"):
            for participation in PARTICIPATION:
                yield field, "margin_5", participation, dependence, champs


_LIB: Library | None = None


def _run(args):
    global _LIB
    if _LIB is None:
        _LIB = build_library()
    return simulate_cell(_LIB, *args)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    lib = build_library()
    with ProcessPoolExecutor(args.workers) as ex:
        sims = list(ex.map(_run, list(cells(args.scale))))
    ref_lib = library_of(REFERENCE)
    reference = [simulate_cell(ref_lib, f, "margin_5", part, "independent",
                               max(MIN_CHAMPS, int(TARGET * args.scale) // f))
                 for f in REFERENCE_FIELDS for part in PARTICIPATION]  # fmt: skip
    p = {k: v.ravel() for k, v in lib.p_recover.items()}
    by_style = {k: [round(float(v[s].mean()), 4) for s in range(v.shape[0])]
                for k, v in lib.p_recover.items()}  # fmt: skip
    result = {
        "seed": SEED, "scale": args.scale, "thresholds": THRESHOLDS,
        "library": {"styles": STYLES, "per_style": PER_STYLE, "jitter": JITTER,
                    "weekly_recovery_probability": {
                        k: {"mean": round(float(v.mean()), 4),
                            "p10": round(float(np.percentile(v, 10)), 4),
                            "p90": round(float(np.percentile(v, 90)), 4)}
                        for k, v in p.items()},
                    "by_style_riskiest_to_safest": by_style},
        "cells": [cell_summary(s) for s in sims],
        "reference_portfolio": {
            "portfolio": REFERENCE, "pricing": "margin_5",
            "weekly_recovery_probability": round(float(ref_lib.p_recover["margin_5"][0, 0]), 6),
            "cells": [cell_summary(s) for s in reference]},
        "checks": cross_checks(lib, sims) + cross_checks(ref_lib, reference),
    }  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    bad = [c for c in result["checks"] if not c["ok"]]
    print(f"{len(sims)} cells; {len(result['checks'])} checks, {len(bad)} failed")
    for c in bad:
        print("FAILED", c)


if __name__ == "__main__":
    main()
