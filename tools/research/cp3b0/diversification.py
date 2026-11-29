"""CP3B-0 (research only): probability-based segmentation versus a traditional nine-fold.

Question: does splitting nine football predictions into the A3 buckets (4/3/2 picks,
40/30/20 credits, plus a 10-credit nine-fold) change recovery probability, return
variability and cumulative outcomes relative to a single nine-fold, after controlling
for pricing disadvantages, total exposure, probability-estimation error and outcome
dependence? Approved by the owner on 29 Nov 2026 (record §15.47).

Method:

* **Exact single-week analysis.** All 2^9 = 512 correct/incorrect combinations of the
  nine predictions. Independent outcomes multiply probabilities; dependent outcomes
  use a one-factor Gaussian copula with *latent* correlation rho, integrated exactly
  enough (96-point Gauss-Hermite quadrature) that the marginals are preserved to
  1e-12. Payouts are rounded half-up to 0.01 credit per accumulator (the production
  settlement rule, D-15) and kept as integer cents; unrounded expectations are reported
  separately.
* **Pricing.** Reference odds = (1 - d) / q for the *estimated* probability q, with an
  illustrative uniform per-selection pricing disadvantage d in {0, 2%, 5%, 10%}. This
  is not an observed bookmaker overround. Under independence, a k-pick accumulator
  then returns (1 - d)^k per credit before rounding.
* **Estimation error.** The assumed true probability p may differ from q; the
  reference odds stay fixed at (1 - d) / q.
* **Annual Monte Carlo.** 5,000 starting credits, 50 weeks, at most 100 credits per
  week, no extra funding, everything unused or returned retained; 100,000 histories;
  common random numbers (the same latent draws drive every strategy and scenario);
  weeks independent of each other.
* **Savings benchmarks.** Exact compound interest at a hypothetical 10% effective
  annual rate (52-week conversion), no Monte Carlo.

Virtual credits only: nothing here is staking advice, and nothing changes the
competition. Production modules are imported only for cross-checks.

Run (about a minute):
  .venv/bin/python tools/research/cp3b0/diversification.py [--histories N] [--out DIR]
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import time
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from pathlib import Path
from statistics import NormalDist

import numpy as np

SEED = 20261129
WEEKS = 50
HISTORIES = 100_000
START = 5_000  # credits (= 50 weeks x 100)
WEEKLY = 100
# d < 0 is a hypothetical pricing *advantage*: odds (1 - d) / q, so with p = q every
# selection has expected value -d (d = -0.05: +5% per selection). Extension, §15.49.
D_LEVELS = (-0.05, 0.0, 0.02, 0.05, 0.10)
EV_LEVELS = (0.05, 0.0, -0.05)  # the educational comparison: EV -5%, 0, +5% per selection
HEADLINE_D = 0.05
RHOS = (0.05, 0.10, 0.20)
SAVINGS_RATE = 0.10  # hypothetical effective annual rate
WEEKS_PER_YEAR = 52
SIZES = (4, 3, 2)  # Foundation, Balanced, Challenger (A3)
BANDS = ((0.60, 0.90, True), (0.40, 0.60, False), (0.10, 0.40, False))  # [lo, hi] / [lo, hi)
UNDERDOG = (0.10, 0.20)  # the existing "High-risk underdog" warning band
PERCENTILES = (1, 5, 10, 25, 50, 75, 90, 95, 99)
WEEK_PERCENTILES = (5, 25, 50, 75, 95)
SAMPLE_PORTFOLIOS = 1_000
CENT = Decimal("0.01")
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "research" / "cp3b0"

PORTFOLIOS = {
    # the owner's illustrative portfolio: valid under A3, with a high-risk underdog (15%)
    "illustrative": (0.85, 0.80, 0.75, 0.65, 0.55, 0.50, 0.45, 0.25, 0.15),
    "midpoint": (0.75,) * 4 + (0.50,) * 3 + (0.25,) * 2,
    # lower bounds are inclusive; Foundation's upper bound is inclusive (90%), the
    # Balanced and Challenger upper bounds are exclusive, so 59% and 39% are used
    "low_edge": (0.60,) * 4 + (0.40,) * 3 + (0.10,) * 2,
    "high_edge": (0.90,) * 4 + (0.59,) * 3 + (0.39,) * 2,
}


@dataclass(frozen=True)
class Strategy:
    code: str
    name: str
    stakes: tuple[int, int, int]  # Foundation, Balanced, Challenger accumulators
    nine: int  # the combined nine-fold
    saved: int = 0  # units moved to the hypothetical 10% savings account each week

    @property
    def exposure(self) -> int:
        return sum(self.stakes) + self.nine

    @property
    def retained(self) -> int:
        """Not exposed this week: cash kept plus units saved (face value within a week)."""
        return WEEKLY - self.exposure


STRATEGIES = {
    "A": Strategy("A", "Traditional nine-fold (100)", (0, 0, 0), 100),
    "B": Strategy("B", "Diski 9 portfolio (40/30/20/10)", (40, 30, 20), 10),
    "C": Strategy("C", "Reduced nine-fold (10, 90 kept)", (0, 0, 0), 10),
    "B2": Strategy("B2", "Reduced Diski 9 (4/3/2/1, 90 kept)", (4, 3, 2), 1),
    "D": Strategy("D", "No predictions (100 kept)", (0, 0, 0), 0),
    # extension (§15.49): part of each week's 100 is saved at the hypothetical 10% rate;
    # prediction returns are kept as cash, never reinvested or added to later stakes
    "G": Strategy("G", "Diski 9 at 50 (20/15/10/5) + 50 saved", (20, 15, 10), 5, 50),
    "H": Strategy("H", "Diski 9 at 10 (4/3/2/1) + 90 saved", (4, 3, 2), 1, 90),
}
PREDICTING = ("A", "B", "C", "B2")
MIXED = ("G", "H")
SIMULATED = PREDICTING + MIXED

STATES = np.array(list(itertools.product((False, True), repeat=9)), dtype=bool)  # (512, 9)
_IDX = np.cumsum((0,) + SIZES)
BUCKET_WINS = np.stack([STATES[:, _IDX[j] : _IDX[j + 1]].all(axis=1) for j in range(3)], axis=1)
NINE_WINS = STATES.all(axis=1)


# --------------------------------------------------------------------- portfolios
def in_band(p: float, j: int) -> bool:
    lo, hi, hi_inclusive = BANDS[j]
    return lo <= p <= hi if hi_inclusive else lo <= p < hi


def valid_a3(q) -> bool:
    k = 0
    for j, n in enumerate(SIZES):
        if not all(in_band(p, j) for p in q[k : k + n]):
            return False
        k += n
    return True


def sample_portfolios(n: int, seed: int = SEED) -> list[tuple[float, ...]]:
    """Uniform draws inside each A3 band (an assumption: real availability is not uniform),
    rounded to 0.1 percentage point and re-checked against the band limits."""
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < n:
        q = []
        for (lo, hi, _), k in zip(BANDS, SIZES, strict=True):
            q += [round(float(v), 3) for v in rng.uniform(lo, hi, k)]
        if valid_a3(q):
            out.append(tuple(q))
    return out


# ------------------------------------------------------------------- odds, payouts
def reference_odds(q: float, d: float) -> Decimal:
    return Decimal(repr(round(1.0 - d, 12))) / Decimal(repr(q))


def round_half_up(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def accumulator_odds(q, d) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    odds = [reference_odds(x, d) for x in q]
    out, k = [], 0
    for n in SIZES:
        out.append(math.prod(odds[k : k + n], start=Decimal(1)))
        k += n
    return (*out, math.prod(odds, start=Decimal(1)))


def payouts_cents(s: Strategy, acc_odds) -> np.ndarray:
    """Rounded payout of each accumulator (three buckets, nine-fold) in integer cents."""
    stakes = (*s.stakes, s.nine)
    return np.array([int(round_half_up(st * o) / CENT) for st, o in zip(stakes, acc_odds,
                                                                         strict=True)],
                    dtype=np.int64)  # fmt: skip


def payouts_exact(s: Strategy, acc_odds) -> np.ndarray:
    stakes = (*s.stakes, s.nine)
    return np.array([float(st * o) for st, o in zip(stakes, acc_odds, strict=True)])


def gross_by_state(pays: np.ndarray) -> np.ndarray:
    """Gross return per state (512,): every winning bucket, plus the nine-fold only when
    all three buckets win (the nine-fold is nested inside the buckets)."""
    return BUCKET_WINS.astype(pays.dtype) @ pays[:3] + NINE_WINS.astype(pays.dtype) * pays[3]


# ------------------------------------------------------------------ probabilities
_NODES, _WEIGHTS = np.polynomial.hermite_e.hermegauss(96)
_WEIGHTS = _WEIGHTS / math.sqrt(2 * math.pi)
_erf = np.vectorize(math.erf)
_N = NormalDist()


def thresholds(p) -> np.ndarray:
    return np.array([_N.inv_cdf(x) for x in p])


def state_probabilities(p, rho: float = 0.0) -> np.ndarray:
    """P(each of the 512 states). rho is a latent (Gaussian copula) correlation between
    the nine selected outcomes, not an observed correlation of football results."""
    p = np.asarray(p, dtype=float)
    if rho == 0.0:
        return np.where(STATES, p, 1.0 - p).prod(axis=1)
    t = thresholds(p)
    z = (t[None, :] - math.sqrt(rho) * _NODES[:, None]) / math.sqrt(1.0 - rho)
    pz = 0.5 * (1.0 + _erf(z / math.sqrt(2.0)))  # (nodes, 9): P(correct | common factor)
    cond = np.where(STATES[:, None, :], pz[None], 1.0 - pz[None]).prod(axis=2)  # (512, nodes)
    return cond @ _WEIGHTS


# ----------------------------------------------------------------- weekly metrics
def weighted_quantile(values: np.ndarray, probs: np.ndarray, q: float) -> float:
    order = np.argsort(values, kind="stable")
    v, c = values[order], np.cumsum(probs[order])
    return float(v[min(np.searchsorted(c, q - 1e-12), len(v) - 1)])


def weekly_metrics(s: Strategy, probs: np.ndarray, pays_c: np.ndarray,
                   pays_x: np.ndarray) -> dict:  # fmt: skip
    gross = gross_by_state(pays_c)  # cents
    gross_x = gross_by_state(pays_x)  # credits, unrounded
    net = (gross - s.exposure * 100) / 100.0
    mean_net = float(probs @ net)
    exposed = s.exposure > 0
    out = {
        "exposure": s.exposure,
        "retained": s.retained,
        "p_any_payout": float(probs[gross > 0].sum()),
        "p_no_payout": float(probs[gross == 0].sum()),
        # recovering the exposed credits: gross >= exposure (not applicable to D)
        "p_recover_exposed": float(probs[gross >= s.exposure * 100].sum()) if exposed else None,
        # preserving the 100-credit weekly budget: retained + gross >= 100
        "p_preserve_budget": float(probs[s.retained * 100 + gross >= WEEKLY * 100].sum()),
        "p_positive_net": float(probs[gross > s.exposure * 100].sum()),
        "expected_net": mean_net,
        "expected_net_unrounded": float(probs @ gross_x) - s.exposure,
        "expected_return_per_exposed_credit": (
            float(probs @ gross) / 100 / s.exposure if exposed else None
        ),  # fmt: skip
        "sd_net": math.sqrt(max(float(probs @ (net - mean_net) ** 2), 0.0)),
        "median_net": weighted_quantile(net, probs, 0.5),
        "percentiles_net": {
            str(q): weighted_quantile(net, probs, q / 100) for q in WEEK_PERCENTILES
        },  # fmt: skip
        "max_net": float(net.max()),
        "p_nine_fold": float(probs[NINE_WINS].sum()),
        "p_bucket": [float(probs[BUCKET_WINS[:, j]].sum()) for j in range(3)],
        "payouts": [float(x) / 100 for x in pays_c],
    }
    return out


def closed_form_expected_gross(s: Strategy, q, p, d: float) -> float:
    """Independent outcomes, unrounded: stake x prod(odds) x prod(p) per accumulator."""
    ratio = [pi / qi for pi, qi in zip(p, q, strict=True)]
    total, k = 0.0, 0
    for stake, n in zip(s.stakes, SIZES, strict=True):
        total += stake * (1 - d) ** n * math.prod(ratio[k : k + n])
        k += n
    return total + s.nine * (1 - d) ** 9 * math.prod(ratio)


def analyse_week(q, d: float, p=None, rho: float = 0.0) -> dict:
    p = q if p is None else p
    probs = state_probabilities(p, rho)
    acc = accumulator_odds(q, d)
    out = {}
    for code, s in STRATEGIES.items():
        out[code] = weekly_metrics(s, probs, payouts_cents(s, acc), payouts_exact(s, acc))
    out["_probability_total"] = float(probs.sum())
    out["_correct_count"] = [float(probs[STATES.sum(axis=1) == k].sum()) for k in range(10)]
    return out


# ------------------------------------------------------------------ cross-checks
def production_crosscheck(q, d: float) -> dict:
    """Compare the research enumeration with production code: the eight-state engine
    (``structured.evaluate_groups``), the Analyser's 512-state enumeration
    (``analysis.correct_count_analysis`` on a production-validated A3 portfolio),
    the Phase 6A.1 research enumeration (``research.risk_structure.evaluate``) and the
    production payout rounding (``structured._payout``)."""
    from datetime import UTC, datetime

    from diski9.challenge.analysis import correct_count_analysis, market_probability
    from diski9.challenge.config import A3_432_V1
    from diski9.challenge.portfolio import Precision
    from diski9.challenge.structured import _payout, evaluate_groups, make_outcome
    from diski9.challenge.structured import validate_portfolio as validate
    from diski9.research.risk_structure import evaluate as risk_evaluate

    probs = state_probabilities(q)
    acc = accumulator_odds(q, d)
    odds = [reference_odds(x, d) for x in q]
    groups, k = [], 0
    for n in SIZES:
        groups.append([(q[i], odds[i]) for i in range(k, k + n)])
        k += n
    diffs = {}
    for code in SIMULATED:
        s = STRATEGIES[code]
        target = Decimal(s.exposure).quantize(CENT)
        ev = evaluate_groups(groups, s.stakes, s.nine, target, Precision.SETTLEMENT)
        gross = gross_by_state(payouts_cents(s, acc))
        ours = {}
        for g, pr in zip(gross, probs, strict=True):
            ours[int(g)] = ours.get(int(g), 0.0) + float(pr)
        theirs = {}
        for st in ev.states:
            c = int(st.gross / CENT)
            theirs[c] = theirs.get(c, 0.0) + st.probability
        keys = set(ours) | set(theirs)
        diffs[code] = {
            "distribution_max_abs_diff": max(abs(ours.get(c, 0) - theirs.get(c, 0)) for c in keys),
            "expected_gross_diff": abs(float(probs @ gross) / 100 - ev.expected_gross),
            "p_recover_diff": abs(
                float(probs[gross >= s.exposure * 100].sum())
                - sum(st.probability for st in ev.states if st.gross >= target)
            ),  # fmt: skip
        }
        rounding = all(int(_payout(st, o, Precision.SETTLEMENT) / CENT) == int(c)
                       for st, o, c in zip((*s.stakes, s.nine), acc, payouts_cents(s, acc),
                                           strict=True))  # fmt: skip
        diffs[code]["payout_rounding_matches_production"] = rounding
    rm = risk_evaluate(groups, (40, 30, 20, 10))
    b = analyse_week(q, d)["B"]
    diffs["B"]["risk_structure_6a1"] = {
        "p_recover_diff": abs(rm.p_recover - b["p_recover_exposed"]),
        "p_zero_diff": abs(rm.p_zero - b["p_no_payout"]),
        "expected_diff": abs(rm.expected - (b["expected_net"] + 100)),
    }
    # the production Analyser on a production-validated A3 portfolio (B stakes)
    at = datetime(2026, 11, 27, 12, tzinfo=UTC)
    sel = [make_outcome(9000 + i, "1X2", "HOME", x, odds[i], x, 3, at) for i, x in enumerate(q)]
    portfolio = validate(sel, at, A3_432_V1)
    cca = correct_count_analysis(portfolio, market_probability)
    gross_b = gross_by_state(payouts_cents(STRATEGIES["B"], acc))
    by_bits = {tuple(bool(x) for x in st.correct): (st.probability, int(st.gross / CENT))
               for st in cca.states}  # fmt: skip
    state_diff = max(abs(by_bits[tuple(bool(x) for x in row)][0] - float(pr))
                     for row, pr in zip(STATES, probs, strict=True))  # fmt: skip
    gross_equal = all(by_bits[tuple(bool(x) for x in row)][1] == int(g)
                      for row, g in zip(STATES, gross_b, strict=True))  # fmt: skip
    diffs["B"]["analyser_512"] = {
        "validated_a3_portfolio": True,
        "state_probability_max_abs_diff": state_diff,
        "every_state_gross_equal": gross_equal,
        "expected_gross_diff": abs(cca.expected_gross - float(probs @ gross_b) / 100),
    }
    return diffs


# ---------------------------------------------------------------------- savings
def weekly_rate() -> float:
    return (1 + SAVINGS_RATE) ** (1 / WEEKS_PER_YEAR) - 1


def savings_value(contribution: float, t: int) -> float:
    """Account value after t end-of-week contributions (closed form)."""
    g = weekly_rate()
    return contribution * ((1 + g) ** t - 1) / g


def savings_value_check(contribution: int) -> float:
    """Independent week-by-week check at 50-digit precision (value after 50 weeks)."""
    from decimal import localcontext

    with localcontext() as ctx:
        ctx.prec = 50
        gd = Decimal("1.1") ** (Decimal(1) / Decimal(WEEKS_PER_YEAR)) - 1
        v = Decimal(0)
        for _ in range(WEEKS):
            v = v * (1 + gd) + contribution
        return float(v)


def interest_path_cents(contribution: int) -> np.ndarray:
    """Interest earned so far at the end of each week (cents, rounded): the account value
    minus the units transferred. Added to the balance of a mixed strategy."""
    return np.array([round((savings_value(contribution, t) - contribution * t) * 100)
                     for t in range(1, WEEKS + 1)], dtype=np.int64)  # fmt: skip


def mixed_savings() -> dict:
    out = {}
    for c in MIXED:
        s = STRATEGIES[c]
        fv = savings_value(s.saved, WEEKS)
        out[c] = {"saved_per_week": s.saved, "transferred": s.saved * WEEKS,
                  "account_year_end": fv, "interest": fv - s.saved * WEEKS,
                  "check_abs_diff": abs(savings_value_check(s.saved) - fv),
                  "prediction_exposure": s.exposure * WEEKS}  # fmt: skip
    return out


def savings() -> dict:
    g = (1 + SAVINGS_RATE) ** (1 / WEEKS_PER_YEAR) - 1
    growth = (1 + g) ** WEEKS
    weekly_fv = WEEKLY * (growth - 1) / g
    lump_fv = START * growth
    # independent check: week-by-week in Decimal at high precision
    from decimal import localcontext

    with localcontext() as ctx:
        ctx.prec = 50
        gd = Decimal("1.1") ** (Decimal(1) / Decimal(WEEKS_PER_YEAR)) - 1
        s, lump, path_e, path_f = Decimal(0), Decimal(START), [], []
        for t in range(1, WEEKS + 1):
            s = s * (1 + gd) + WEEKLY  # end-of-week contribution, after interest
            lump = lump * (1 + gd)
            path_e.append(float(s + (START - WEEKLY * t)))  # untransferred: no interest
            path_f.append(float(lump))
    return {
        "effective_annual_rate": SAVINGS_RATE,
        "weekly_rate": g,
        "weekly_savings_year_end": weekly_fv,
        "weekly_savings_interest": weekly_fv - WEEKS * WEEKLY,
        "lump_sum_year_end": lump_fv,
        "lump_sum_interest": lump_fv - START,
        "check_weekly_abs_diff": abs(path_e[-1] - weekly_fv),
        "check_lump_abs_diff": abs(path_f[-1] - lump_fv),
        "path_weekly": [START] + path_e,
        "path_lump": [START] + path_f,
    }


# ------------------------------------------------------------------ edge and EV
def edge_table(q, d: float, p=None) -> list[dict]:
    """Per selection: estimated q, assumed true p, offered odds (1 - d) / q, the break-even
    probability 1 / odds, the probability edge over break-even (pp) and the expected value
    p x odds - 1 (the production EV formula, ``odds.value``). Note: production *edge* is
    measured against the margin-adjusted market probability, not against break-even."""
    p = q if p is None else p
    rows = []
    for qi, pi in zip(q, p, strict=True):
        odds = float(reference_odds(qi, d))
        be = 1 / odds
        rows.append({"estimated": qi, "true": pi, "odds": odds, "break_even": be,
                     "edge_vs_break_even_pp": 100 * (pi - be), "ev": pi * odds - 1})  # fmt: skip
    return rows


def margin_example() -> dict:
    """Why a positive production edge is not a positive EV: a two-way market priced
    1.90 / 1.90 has break-even 52.63% per side; the margin-adjusted market probability is
    50% (overround 1.0526). Production edge = p - 50%; EV = p x 1.90 - 1."""
    odds = 1.90
    market = (1 / odds) / (2 / odds)
    out = []
    for p in (0.50, 0.52, 0.55, 0.5263157894736842):
        out.append({"probability": p, "odds": odds, "break_even": 1 / odds,
                    "market_probability": market, "production_edge_pp": 100 * (p - market),
                    "ev": p * odds - 1})  # fmt: skip
    return {"overround": 2 / odds, "rows": out}


def compounding() -> dict:
    """Expected gross return per credit of a k-pick accumulator, (1 + ev)^k, under
    independence and per-selection EV ev."""
    return {str(ev): {str(k): (1 + ev) ** k for k in (1, 2, 3, 4, 9)} for ev in (-0.05, 0.0, 0.05)}


# ------------------------------------------------------------------- Monte Carlo
@dataclass(frozen=True)
class Scenario:
    key: str
    label: str
    p_true: tuple[float, ...] | None = None  # None: true = estimated
    rho: float = 0.0
    d_levels: tuple[float, ...] = (0.0, HEADLINE_D)
    library: bool = False  # a different sampled A3 portfolio every week


def shift(q, delta):
    return tuple(min(max(x + delta, 0.01), 0.99) for x in q)


def longshot(q):
    return tuple(x * 0.8 if j >= 7 else x for j, x in enumerate(q))


ILL = PORTFOLIOS["illustrative"]
SCENARIOS = (
    Scenario("independent", "Independent outcomes (primary)", d_levels=D_LEVELS),
    *(Scenario(f"rho_{r:.2f}", f"Latent correlation {r:.2f}", rho=r) for r in RHOS),
    Scenario("true_minus_3pp", "True probabilities 3 points below the estimates",
             p_true=shift(ILL, -0.03), d_levels=EV_LEVELS),
    Scenario("true_plus_3pp", "True probabilities 3 points above the estimates",
             p_true=shift(ILL, 0.03), d_levels=EV_LEVELS),
    Scenario("challenger_overrated", "Challenger true probabilities 20% below the estimates",
             p_true=longshot(ILL), d_levels=EV_LEVELS),
    Scenario("varying_portfolios", "A different sampled A3 portfolio each week", library=True),
)  # fmt: skip


def simulate(sc: Scenario, library: list, histories: int, seed: int = SEED,
             chunk: int = 10_000, keep_paths: bool = False) -> dict:  # fmt: skip
    """Year-end balances (cents) etc. per (d, strategy). The latent draws depend only on
    the seed and chunk index, so every scenario and strategy sees the same random numbers."""
    portfolios = library if sc.library else [ILL]
    p_true = [sc.p_true or q for q in portfolios]
    t = np.array([thresholds(p) for p in p_true])  # (n_portfolios, 9)
    pays = {d: {c: np.array([payouts_cents(STRATEGIES[c], accumulator_odds(q, d))
                             for q in portfolios]) for c in SIMULATED}
            for d in sc.d_levels}  # fmt: skip
    keys = [(d, c) for d in sc.d_levels for c in SIMULATED]
    interest = {c: interest_path_cents(STRATEGIES[c].saved) for c in MIXED}
    year_end = {k: [] for k in keys}
    drawdown = {k: [] for k in keys}
    recover_weeks = {k: [] for k in keys}
    zero_weeks = {k: [] for k in keys}
    positive_weeks = {k: [] for k in keys}
    nine_counts, paths = [], {k: [] for k in keys} if keep_paths else None
    a, b = math.sqrt(sc.rho), math.sqrt(1 - sc.rho)
    for i in range(0, histories, chunk):
        n = min(chunk, histories - i)
        rng = np.random.default_rng([seed, i])
        z = rng.standard_normal((n, WEEKS, 1))
        eps = rng.standard_normal((n, WEEKS, 9))
        pick = (np.random.default_rng([seed + 1, i]).integers(0, len(portfolios), (n, WEEKS))
                if sc.library else np.zeros((n, WEEKS), dtype=np.int64))  # fmt: skip
        win = (a * z + b * eps) < t[pick]
        bw = [win[..., _IDX[j] : _IDX[j + 1]].all(axis=-1) for j in range(3)]
        w9 = bw[0] & bw[1] & bw[2]
        nine_counts.append(w9.sum(axis=1))
        for d, c in keys:
            pc = pays[d][c][pick]  # (n, weeks, 4) cents
            s = STRATEGIES[c]
            gross = (pc[..., 0] * bw[0] + pc[..., 1] * bw[1] + pc[..., 2] * bw[2]
                     + pc[..., 3] * w9)  # fmt: skip
            net = gross - s.exposure * 100
            bal = START * 100 + np.cumsum(net, axis=1)
            if s.saved:  # the protected savings component: transfers already left the
                bal = bal + interest[c]  # 100 a week; only the interest is added here
            peak = np.maximum.accumulate(np.concatenate(
                [np.full((n, 1), START * 100), bal], axis=1), axis=1)[:, 1:]  # fmt: skip
            year_end[(d, c)].append(bal[:, -1])
            drawdown[(d, c)].append((peak - bal).max(axis=1))
            recover_weeks[(d, c)].append((gross >= s.exposure * 100).sum(axis=1))
            zero_weeks[(d, c)].append((gross == 0).sum(axis=1))
            positive_weeks[(d, c)].append((gross > s.exposure * 100).sum(axis=1))
            if keep_paths and d in (0.0, HEADLINE_D) and c in PREDICTING:
                paths[(d, c)].append(bal)
    cat = {name: {k: np.concatenate(v[k]) for k in keys} for name, v in (
        ("year_end", year_end), ("drawdown", drawdown), ("recover", recover_weeks),
        ("zero", zero_weeks), ("positive", positive_weeks))}  # fmt: skip
    out = {"nine_counts": np.concatenate(nine_counts), **cat}
    if keep_paths:
        out["paths"] = {k: np.concatenate(v) for k, v in paths.items() if v}
    return out


def mean_se(x: np.ndarray) -> tuple[float, float]:
    return float(x.mean()), float(x.std(ddof=1) / math.sqrt(len(x)))


def prop_se(flags: np.ndarray) -> tuple[float, float]:
    p = float(flags.mean())
    return p, math.sqrt(max(p * (1 - p), 0.0) / len(flags))


def annual_summary(sim: dict, d: float, code: str, sav: dict) -> dict:
    ye = sim["year_end"][(d, code)] / 100.0
    dd = sim["drawdown"][(d, code)] / 100.0
    m, se = mean_se(ye)
    out = {
        "mean": m, "mean_se": se,
        "median": float(np.median(ye)),
        "sd": float(ye.std(ddof=1)),
        "percentiles": {str(q): float(np.percentile(ye, q, method="lower")) for q in PERCENTILES},
        "p_above_start": prop_se(ye > START),
        "p_below_start": prop_se(ye < START),
        "p_equal_start": prop_se(ye == START),
        "p_above_weekly_savings": prop_se(ye > sav["weekly_savings_year_end"]),
        "p_above_lump_sum": prop_se(ye > sav["lump_sum_year_end"]),
        "mean_recovery_weeks": mean_se(sim["recover"][(d, code)].astype(float)),
        "mean_no_payout_weeks": mean_se(sim["zero"][(d, code)].astype(float)),
        "mean_positive_weeks": mean_se(sim["positive"][(d, code)].astype(float)),
        "drawdown_mean": float(dd.mean()),
        "drawdown_median": float(np.median(dd)),
        "drawdown_p95": float(np.percentile(dd, 95, method="lower")),
        "credits_exposed": STRATEGIES[code].exposure * WEEKS,
        "units_saved": STRATEGIES[code].saved * WEEKS,
        "savings_account_year_end": savings_value(STRATEGIES[code].saved, WEEKS),
        "expected_cumulative_net": m - START,
    }  # fmt: skip
    return out


def pairwise(sim: dict, d: float, x: str, y: str) -> dict:
    """Per-history comparison under identical outcomes (common random numbers)."""
    a, b = sim["year_end"][(d, x)], sim["year_end"][(d, y)]
    diff = (b - a) / 100.0
    m, se = mean_se(diff)
    return {
        "p_second_higher": prop_se(b > a),
        "p_equal": prop_se(b == a),
        "p_first_higher": prop_se(a > b),
        "mean_difference": m,
        "mean_difference_se": se,
    }


def binom_pmf(n: int, p: float, k: int) -> float:
    return math.comb(n, k) * p**k * (1 - p) ** (n - k)


def validate_sim(sim: dict, sc: Scenario, library: list, exact: dict) -> list[dict]:
    """Monte Carlo against exact expectations. z = (simulated - exact) / SE."""
    checks = []

    def add(name, sim_v, se, exact_v):
        z = (sim_v - exact_v) / se if se > 0 else (0.0 if sim_v == exact_v else math.inf)
        checks.append({"check": name, "simulated": sim_v, "se": se, "exact": exact_v, "z": z})

    for d in sc.d_levels:
        for c in SIMULATED:
            w = exact[d][c]  # weekly metrics (averaged over the library if varying)
            ye = sim["year_end"][(d, c)] / 100.0
            interest = int(interest_path_cents(STRATEGIES[c].saved)[-1]) / 100
            add(f"d={d} {c} mean year-end", *mean_se(ye),
                START + WEEKS * w["expected_net"] + interest)  # fmt: skip
            if not sc.library:  # weeks i.i.d.: Var(year) = 50 Var(week)
                checks.append(
                    {
                        "check": f"d={d} {c} sd year-end (ratio)",
                        "simulated": float(ye.std(ddof=1)),
                        "exact": math.sqrt(WEEKS) * w["sd_net"],
                        "ratio": float(ye.std(ddof=1)) / (math.sqrt(WEEKS) * w["sd_net"]),
                    }
                )
            add(
                f"d={d} {c} recovery weeks",
                *mean_se(sim["recover"][(d, c)].astype(float)),
                WEEKS * w["p_recover_exposed"],
            )
            add(f"d={d} {c} no-payout weeks", *mean_se(sim["zero"][(d, c)].astype(float)),
                WEEKS * w["p_no_payout"])  # fmt: skip
    p9 = exact[sc.d_levels[0]]["A"]["p_nine_fold"]
    add("nine-folds per year (mean)", *mean_se(sim["nine_counts"].astype(float)), WEEKS * p9)
    if not sc.library:
        for k in range(3):
            f = sim["nine_counts"] == k
            add(f"P({k} nine-folds in the year)", *prop_se(f), binom_pmf(WEEKS, p9, k))
        # A and C: the year-end balance depends only on the number of nine-folds (exact)
        for d in sc.d_levels:
            for c in ("A", "C"):
                pay = exact[d][c]["payouts"][3]
                s = STRATEGIES[c]
                need = (START - (START - WEEKS * s.exposure)) / pay  # nine-folds to exceed 5,000
                kmin = math.floor(need) + 1
                p_exact = 1 - sum(binom_pmf(WEEKS, p9, k) for k in range(kmin))
                add(
                    f"d={d} {c} P(year-end > 5,000)",
                    *prop_se(sim["year_end"][(d, c)] > START * 100),
                    p_exact,
                )
    return checks


def library_weekly(library, d: float, p_fn=None) -> dict:
    """Weekly metrics averaged over the library (each portfolio equally likely)."""
    acc = {c: {"expected_net": 0.0, "p_recover_exposed": 0.0, "p_no_payout": 0.0,
               "p_nine_fold": 0.0} for c in SIMULATED}  # fmt: skip
    for q in library:
        w = analyse_week(q, d)
        for c in SIMULATED:
            for k in acc[c]:
                acc[c][k] += w[c][k] / len(library)
    for c in SIMULATED:
        acc[c]["payouts"] = [0, 0, 0, 0]
    return acc


# --------------------------------------------------------------------- charts
SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100")  # validated (light); fixed order A,B,C,B2
REF = "#52514e"
FONT = "font-family='system-ui,-apple-system,Segoe UI,Roboto,sans-serif'"


def _svg(w, h, body, title, subtitle=""):
    sub = (f"<text x='16' y='42' font-size='12' fill='{TEXT_2}'>{escape(subtitle)}</text>"
           if subtitle else "")  # fmt: skip
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' "
            f"viewBox='0 0 {w} {h}' role='img' aria-label='{escape(title)}' {FONT}>"
            f"<rect width='100%' height='100%' fill='{SURFACE}'/>"
            f"<text x='16' y='24' font-size='15' font-weight='600' fill='{TEXT}'>"
            f"{escape(title)}</text>{sub}" + "".join(body) + "</svg>\n")  # fmt: skip


def _text(x, y, s, size=11, fill=TEXT_2, anchor="start", weight="400"):
    return (
        f"<text x='{x:.1f}' y='{y:.1f}' font-size='{size}' fill='{fill}' "
        f"text-anchor='{anchor}' font-weight='{weight}'>{escape(s)}</text>"
    )


def _bar(x, y, w, h, color):
    if h <= 0:
        return ""
    r = min(4, w / 2, h)
    return (f"<path d='M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h:.1f} Z' "
            f"fill='{color}'/>")  # fmt: skip


def _nice(v: float) -> float:
    e = 10 ** math.floor(math.log10(v))
    return next(m * e for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if m * e >= v)


def chart_recovery(path: Path, week: dict, d: float):
    """Chart 1: any payout / recovered the exposed credits / kept the weekly budget /
    finished ahead, per strategy (one week, exact)."""
    metrics = (("p_any_payout", "Any payout"), ("p_recover_exposed", "Got the stake back"),
               ("p_preserve_budget", "Kept the 100-credit budget"),
               ("p_positive_net", "Finished ahead"))  # fmt: skip
    cats = ("A", "B", "C", "B2", "D")
    w, h, left, top, ph = 760, 380, 56, 92, 220
    pw = w - left - 20
    body = []
    lx = left
    for k, (_, name) in enumerate(metrics):
        body.append(f"<rect x='{lx}' y='56' width='12' height='12' rx='2' fill='{SERIES[k]}'/>")
        body.append(_text(lx + 18, 66, name, 12, TEXT))
        lx += 36 + 7 * len(name)
    for t in range(0, 101, 20):
        y = top + ph - ph * t / 100
        body.append(f"<line x1='{left}' x2='{left + pw}' y1='{y:.1f}' y2='{y:.1f}' "
                    f"stroke='{GRID}'/>")  # fmt: skip
        body.append(_text(left - 6, y + 4, f"{t}%", anchor="end"))
    group = pw / len(cats)
    bw = (group - 20) / len(metrics)
    for i, c in enumerate(cats):
        gx = left + i * group + 10
        for k, (key, _) in enumerate(metrics):
            v = week[c][key]
            x = gx + k * bw
            if v is None:
                body.append(_text(x + bw / 2, top + ph - 4, "n/a", 9, TEXT_2, "middle"))
                continue
            hh = ph * v
            body.append(_bar(x + 1, top + ph - hh, bw - 2, hh, SERIES[k]))
            lab = f"{100 * v:.0f}" if v == 0 or v >= 0.01 else f"{100 * v:.2f}"
            body.append(_text(x + bw / 2, top + ph - hh - 4, lab, 10, TEXT, "middle"))
        body.append(
            _text(
                left + i * group + group / 2,
                top + ph + 18,
                f"{c}: exposes {STRATEGIES[c].exposure}",
                12,
                TEXT,
                "middle",
            )
        )
    body.append(_text(left, h - 30,
                      "One week, exact (512 combinations), independent outcomes; values are "
                      "% of weeks. n/a: nothing exposed.", 11))  # fmt: skip
    body.append(_text(left, h - 14,
                      "Getting the stake back and keeping the 100-credit budget always coincide: "
                      "kept credits count at face value.", 11))  # fmt: skip
    path.write_text(
        _svg(
            w,
            h,
            body,
            "Chart 1. What happens in a single week",
            f"Illustrative A3 portfolio, {d:.0%} pricing disadvantage per pick",
        )
    )


def chart_paths(path: Path, paths: dict, d: float, sav: dict):
    """Chart 2: median and 10th-90th / 25th-75th percentile bands of the balance by week."""
    w, h = 820, 560
    cols, pw, ph, left, top, gx, gy = 2, 340, 170, 64, 76, 64, 66
    q = {c: np.percentile(np.concatenate([np.full((paths[(d, c)].shape[0], 1), START * 100),
                                          paths[(d, c)]], axis=1) / 100,
                          (10, 25, 50, 75, 90), axis=0, method="lower")
         for c in PREDICTING}  # fmt: skip
    ymax = _nice(max(float(q[c][4].max()) for c in PREDICTING) * 1.05)
    body = []
    for k, c in enumerate(PREDICTING):
        ox = left + (k % cols) * (pw + gx)
        oy = top + (k // cols) * (ph + gy) + 18
        body.append(_text(ox, oy - 8, f"{c}: {STRATEGIES[c].name}", 13, TEXT, weight="600"))
        for t in np.linspace(0, ymax, 5):
            y = oy + ph - ph * t / ymax
            body.append(f"<line x1='{ox}' x2='{ox + pw}' y1='{y:.1f}' y2='{y:.1f}' "
                        f"stroke='{GRID}'/>")  # fmt: skip
            body.append(_text(ox - 6, y + 4, f"{t:,.0f}", 10, anchor="end"))
        for wk in (0, 10, 20, 30, 40, 50):
            body.append(_text(ox + pw * wk / WEEKS, oy + ph + 14, str(wk), 10, anchor="middle"))

        def pts(arr, ox=ox, oy=oy):
            return [(ox + pw * i / WEEKS, oy + ph - ph * min(v, ymax) / ymax)
                    for i, v in enumerate(arr)]  # fmt: skip

        for lo, hi, op in ((0, 4, 0.18), (1, 3, 0.32)):
            poly = pts(q[c][lo]) + pts(q[c][hi])[::-1]
            body.append("<polygon points='" + " ".join(f"{x:.1f},{y:.1f}" for x, y in poly)
                        + f"' fill='{SERIES[k]}' fill-opacity='{op}'/>")  # fmt: skip
        body.append("<polyline points='" + " ".join(f"{x:.1f},{y:.1f}" for x, y in
                                                     pts(q[c][2]))
                    + f"' fill='none' stroke='{SERIES[k]}' stroke-width='2'/>")  # fmt: skip
        ref = pts(sav["path_weekly"])
        body.append("<polyline points='" + " ".join(f"{x:.1f},{y:.1f}" for x, y in ref)
                    + f"' fill='none' stroke='{REF}' stroke-width='1.5' "
                      "stroke-dasharray='4 3'/>")  # fmt: skip
        y5 = oy + ph - ph * START / ymax
        body.append(f"<line x1='{ox}' x2='{ox + pw}' y1='{y5:.1f}' y2='{y5:.1f}' "
                    f"stroke='{TEXT_2}' stroke-width='1' stroke-dasharray='1 3'/>")  # fmt: skip
        med_end = float(q[c][2][-1])
        ly = pts(q[c][2])[-1][1]
        ly = ly - 6 if ly > oy + ph - 24 else ly + 14
        body.append(_text(ox + pw - 2, ly, f"median {med_end:,.0f}", 10, TEXT, "end"))
        above = float(np.mean(paths[(d, c)][:, -1] > START * 100))
        body.append(_text(ox + pw - 2, oy + 12, f"years ending above 5,000: {100 * above:.1f}%",
                          10, TEXT, "end"))  # fmt: skip
        if float(q[c][0][-1]) == float(q[c][4][-1]):  # the bands collapse onto the median
            lost = (START - WEEKS * STRATEGIES[c].exposure) * 100
            none = float(np.mean(paths[(d, c)][:, -1] == lost))
            for i, line in enumerate((
                f"{100 * none:.1f}% of years had no winning nine-fold, so",
                "every percentile band lies on this one line.",
                "The other years are shown in Chart 3.",
            )):  # fmt: skip
                body.append(_text(ox + 8, oy + ph - 44 + 13 * i, line, 10, TEXT))
    body.append(
        _text(
            left,
            h - 30,
            "Line: median balance. Darker band: middle half of years "
            "(25th-75th percentile). Lighter band: 10th-90th percentile.",
            11,
        )
    )
    body.append(_text(left, h - 14, "Dashed grey: saving 100 a week at a hypothetical 10% a "
                      "year. Dotted: the starting 5,000. Years above the 90th percentile: "
                      "Chart 3 and the report.", 11))  # fmt: skip
    path.write_text(
        _svg(
            w,
            h,
            body,
            "Chart 2. A year of predictions: the balance week by week",
            f"100,000 simulated years; 5,000 credits; {d:.0%} pricing "
            "disadvantage; independent outcomes",
        )
    )


def chart_distribution(path: Path, sim: dict, d: float):
    """Chart 3: share of years in each year-end balance range, with an explicit
    overflow bin (nothing is dropped)."""
    edges = list(range(0, 10001, 500))  # 0..10,000 in 500s, then an overflow bin
    labels = [f"{e // 1000:g}k" if e % 1000 == 0 else "" for e in edges[:-1]] + ["10k+"]
    w, h = 820, 560
    cols, pw, ph, left, top, gx, gy = 2, 340, 170, 64, 76, 64, 66
    shares = {}
    for c in PREDICTING:
        ye = sim["year_end"][(d, c)] / 100
        counts, _ = np.histogram(np.minimum(ye, edges[-1] - 1e-9), bins=edges)
        over = int((ye >= edges[-1]).sum())
        counts[-1] -= over
        shares[c] = list(100 * counts / len(ye)) + [100 * over / len(ye)]
    ymax = _nice(max(max(s) for s in shares.values()))
    body = []
    n = len(shares["A"])
    for k, c in enumerate(PREDICTING):
        ox = left + (k % cols) * (pw + gx)
        oy = top + (k // cols) * (ph + gy) + 18
        body.append(_text(ox, oy - 8, f"{c}: {STRATEGIES[c].name}", 13, TEXT, weight="600"))
        for t in np.linspace(0, ymax, 5):
            y = oy + ph - ph * t / ymax
            body.append(f"<line x1='{ox}' x2='{ox + pw}' y1='{y:.1f}' y2='{y:.1f}' "
                        f"stroke='{GRID}'/>")  # fmt: skip
            body.append(_text(ox - 6, y + 4, f"{t:g}%", 10, anchor="end"))
        bw = pw / n
        for i, s in enumerate(shares[c]):
            hh = ph * s / ymax
            body.append(_bar(ox + i * bw + 1, oy + ph - hh, bw - 2, hh, SERIES[k]))
            if i == n - 1 or s >= ymax * 0.6:
                body.append(_text(ox + i * bw + bw / 2, oy + ph - hh - 4, f"{s:.1f}%", 9, TEXT,
                                  "middle"))  # fmt: skip
        for i, lab in enumerate(labels):
            if lab:
                body.append(_text(ox + i * bw, oy + ph + 14, lab, 10, anchor="middle"))
        x5 = ox + bw * (START / 500)
        body.append(f"<line x1='{x5:.1f}' x2='{x5:.1f}' y1='{oy}' y2='{oy + ph}' "
                    f"stroke='{TEXT_2}' stroke-dasharray='1 3'/>")  # fmt: skip
    body.append(_text(left, h - 30, "Bars: share of the 100,000 simulated years ending in each "
                      "500-credit range. The last bar collects every year ending at 10,000 or "
                      "more.", 11))  # fmt: skip
    body.append(
        _text(
            left,
            h - 14,
            "Dotted line: the starting 5,000. The full percentiles, "
            "including the largest outcomes, are tabulated in the report.",
            11,
        )
    )
    path.write_text(
        _svg(
            w,
            h,
            body,
            "Chart 3. How the year can end",
            f"Year-end balance after 50 weeks; {d:.0%} pricing disadvantage; independent outcomes",
        )
    )


def chart_savings(path: Path, summaries: dict, d: float, sav: dict):
    """Chart 4: year-end percentiles (5th-95th whisker, 25th-75th box, median) of each
    prediction strategy beside the deterministic benchmarks D, E and F."""
    w, h, left, right, top = 860, 430, 210, 110, 70
    pw = w - left - right
    rows = list(PREDICTING) + ["D", "E", "F"]
    xmax = 8000.0
    rh = 36
    body = []

    def x(v):
        return left + pw * min(v, xmax) / xmax

    for t in range(0, int(xmax) + 1, 1000):
        body.append(f"<line x1='{x(t):.1f}' x2='{x(t):.1f}' y1='{top}' "
                    f"y2='{top + rh * len(rows)}' stroke='{GRID}'/>")  # fmt: skip
        body.append(_text(x(t), top + rh * len(rows) + 16, f"{t:,}", 10, anchor="middle"))
    names = {**{c: f"{c}: {STRATEGIES[c].name}" for c in PREDICTING},
             "D": "D: keep 5,000 (no interest)",
             "E": "E: save 100 a week at 10%", "F": "F: save 5,000 upfront at 10%"}  # fmt: skip
    fixed = {"D": float(START), "E": sav["weekly_savings_year_end"],
             "F": sav["lump_sum_year_end"]}  # fmt: skip
    for i, r in enumerate(rows):
        cy = top + rh * i + rh / 2
        body.append(_text(left - 10, cy + 4, names[r], 11, TEXT, "end"))
        if r in fixed:
            body.append(f"<circle cx='{x(fixed[r]):.1f}' cy='{cy:.1f}' r='5' fill='{REF}' "
                        f"stroke='{SURFACE}' stroke-width='2'/>")  # fmt: skip
            body.append(_text(x(fixed[r]) + 10, cy + 4, f"{fixed[r]:,.0f} (fixed)", 10, TEXT))
            continue
        p = summaries[r]["percentiles"]
        k = PREDICTING.index(r)
        p5, p25, p50, p75, p95 = (p[s] for s in ("5", "25", "50", "75", "95"))
        body.append(f"<line x1='{x(p5):.1f}' x2='{x(p95):.1f}' y1='{cy:.1f}' y2='{cy:.1f}' "
                    f"stroke='{SERIES[k]}' stroke-width='2'/>")  # fmt: skip
        body.append(
            f"<rect x='{x(p25):.1f}' y='{cy - 8:.1f}' "
            f"width='{max(x(p75) - x(p25), 2):.1f}' height='16' rx='3' "
            f"fill='{SERIES[k]}' fill-opacity='0.35' stroke='{SERIES[k]}'/>"
        )
        body.append(f"<line x1='{x(p50):.1f}' x2='{x(p50):.1f}' y1='{cy - 10:.1f}' "
                    f"y2='{cy + 10:.1f}' stroke='{TEXT}' stroke-width='2'/>")  # fmt: skip
        if p95 > xmax:
            body.append(_text(x(xmax) + 4, cy + 4, f"95th: {p95:,.0f} →", 10, TEXT))
        body.append(_text(x(p50), cy - 12, f"{p50:,.0f}", 10, TEXT, "middle"))
    body.append(_text(16, h - 30, "Whisker: 5th-95th percentile of simulated years. Box: middle "
                      "half (25th-75th). Black tick: median. Grey dots: fixed results given "
                      "their assumptions.", 11))  # fmt: skip
    body.append(_text(16, h - 14, "10% a year is hypothetical (no taxes, fees or inflation), "
                      "not a real offer. Virtual credits earn no interest. Values above 8,000 "
                      "are labelled, not hidden.", 11))  # fmt: skip
    path.write_text(
        _svg(
            w,
            h,
            body,
            "Chart 4. Predicting or saving: where the year ends",
            f"Year-end balance from 5,000; {d:.0%} pricing disadvantage; independent outcomes",
        )
    )


def chart_ev(path: Path, by_d: dict, sav: dict):
    """Chart 5 (extension): year-end percentiles of A, B, C, B2, G and H at an expected
    value of -5%, 0 and +5% per selection, beside the fixed results D, E and F."""
    rows = list(SIMULATED)
    labels = {**{c: f"{c}: {STRATEGIES[c].name}" for c in SIMULATED}}
    xmax, rh, left, right = 10000.0, 24, 250, 205
    w = 1000
    pw = w - left - right
    panel_h = rh * len(rows) + 34
    top0 = 74
    h = top0 + 3 * panel_h + 70
    fixed = (("D", float(START)), ("E", sav["weekly_savings_year_end"]),
             ("F", sav["lump_sum_year_end"]))  # fmt: skip

    def x(v):
        return left + pw * min(max(v, 0), xmax) / xmax

    body = []
    for k, d in enumerate(EV_LEVELS):
        top = top0 + k * panel_h
        ev = -d
        title = {
            0.05: "Expected value +5% per pick (hypothetical genuine advantage)",
            0.0: "Expected value 0 (fair odds)",
            -0.05: "Expected value -5% per pick (pricing disadvantage)",
        }[round(ev, 2)]
        body.append(_text(16, top + 12, title, 12, TEXT, weight="600"))
        y0, y1 = top + 20, top + 20 + rh * len(rows)
        for t in range(0, int(xmax) + 1, 1000):
            body.append(f"<line x1='{x(t):.1f}' x2='{x(t):.1f}' y1='{y0}' y2='{y1}' "
                        f"stroke='{GRID}'/>")  # fmt: skip
        for name, v in fixed:
            body.append(f"<line x1='{x(v):.1f}' x2='{x(v):.1f}' y1='{y0}' y2='{y1}' "
                        f"stroke='{REF}' stroke-dasharray='3 3'/>")  # fmt: skip
            if k == 0:
                body.append(_text(x(v), y0 - 2 - 9 * (name == "E"), name, 9, TEXT, "middle"))
        summ = by_d[str(d)]
        for i, c in enumerate(rows):
            cy = y0 + rh * i + rh / 2
            body.append(_text(left - 10, cy + 4, labels[c], 11, TEXT, "end"))
            pc = summ[c]["percentiles"]
            p5, p25, p50, p75, p95 = (pc[q] for q in ("5", "25", "50", "75", "95"))
            col = SERIES[0] if c in PREDICTING else SERIES[2]
            body.append(f"<line x1='{x(p5):.1f}' x2='{x(p95):.1f}' y1='{cy:.1f}' "
                        f"y2='{cy:.1f}' stroke='{col}' stroke-width='2'/>")  # fmt: skip
            body.append(
                f"<rect x='{x(p25):.1f}' y='{cy - 6:.1f}' "
                f"width='{max(x(p75) - x(p25), 2):.1f}' height='12' rx='3' "
                f"fill='{col}' fill-opacity='0.35' stroke='{col}'/>"
            )
            body.append(f"<line x1='{x(p50):.1f}' x2='{x(p50):.1f}' y1='{cy - 8:.1f}' "
                        f"y2='{cy + 8:.1f}' stroke='{TEXT}' stroke-width='2'/>")  # fmt: skip
            ahead = summ[c]["p_above_start"][0]
            right_txt = f"median {p50:,.0f} · ahead {100 * ahead:.0f}%"
            if p95 > xmax:
                right_txt = f"95th {p95:,.0f} → · " + right_txt.replace("median ", "med. ")
            body.append(_text(x(xmax) + 6, cy + 4, right_txt, 9, TEXT))
        for t in range(0, int(xmax) + 1, 2000):
            body.append(_text(x(t), y1 + 12, f"{t:,}", 9, anchor="middle"))
    body.append(_text(16, h - 34, "Whisker: 5th-95th percentile; box: 25th-75th; black tick: "
                      "median; 'ahead' = share of years ending above 5,000. Blue: prediction "
                      "only; green: prediction plus weekly saving.", 11))  # fmt: skip
    body.append(_text(16, h - 18, "Dashed: D keep 5,000; E save 100 a week; F save 5,000 "
                      "upfront (hypothetical 10% a year). The +5% case is a hypothetical "
                      "advantage, not something shown to be achievable.", 11))  # fmt: skip
    path.write_text(
        _svg(
            w,
            h,
            body,
            "Chart 5. Edge, exposure and saving: where the year ends",
            "50 weeks from 5,000; illustrative portfolio; independent outcomes; "
            "100,000 simulated years",
        )
    )


# ------------------------------------------------------------------------ main
def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    return o


def run(histories: int = HISTORIES, out: Path = OUT, charts: bool = True) -> dict:
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    res: dict = {"meta": {
        "seed": SEED, "weeks": WEEKS, "histories": histories, "start": START,
        "weekly_allocation": WEEKLY, "d_levels": D_LEVELS, "headline_d": HEADLINE_D,
        "rhos": RHOS, "ev_levels": EV_LEVELS,
        "strategies": {c: {"name": s.name, "stakes": s.stakes, "nine": s.nine,
                           "exposure": s.exposure, "saved": s.saved} for c, s in
                                      STRATEGIES.items()},
        "portfolios": PORTFOLIOS,
    }}  # fmt: skip
    ill = PORTFOLIOS["illustrative"]
    res["illustrative_validity"] = {
        "valid_a3": valid_a3(ill),
        "high_risk_underdogs": [p for p in ill if UNDERDOG[0] <= p < UNDERDOG[1]],
    }
    # 1. exact single week: representative portfolios x pricing (independent)
    res["exact"] = {name: {str(d): analyse_week(q, d) for d in D_LEVELS}
                    for name, q in PORTFOLIOS.items()}  # fmt: skip
    res["closed_form_check"] = {
        name: {str(d): {c: abs(closed_form_expected_gross(STRATEGIES[c], q, q, d)
                               - (res["exact"][name][str(d)][c]["expected_net_unrounded"]
                                  + STRATEGIES[c].exposure)) for c in STRATEGIES}
               for d in D_LEVELS} for name, q in PORTFOLIOS.items()}  # fmt: skip
    # 2. dependence and estimation error (exact, illustrative)
    res["exact_dependence"] = {
        str(r): {str(d): analyse_week(ill, d, rho=r) for d in (0.0, HEADLINE_D)} for r in RHOS
    }
    res["exact_estimation"] = {sc.key: {str(d): analyse_week(ill, d, p=sc.p_true)
                                        for d in EV_LEVELS}
                               for sc in SCENARIOS if sc.p_true}  # fmt: skip
    # 3. sample of valid A3 portfolios (independent), summarised as ranges
    library = sample_portfolios(SAMPLE_PORTFOLIOS)
    rows = {str(d): [analyse_week(q, d) for q in library] for d in D_LEVELS}
    summary = {}
    keys = (
        "p_any_payout",
        "p_recover_exposed",
        "p_no_payout",
        "p_positive_net",
        "expected_net",
        "sd_net",
        "median_net",
    )
    for d, ws in rows.items():
        summary[d] = {}
        for c in PREDICTING:
            summary[d][c] = {
                k: {
                    s: float(np.percentile([w[c][k] for w in ws], p))
                    for s, p in (("min", 0), ("p10", 10), ("median", 50), ("p90", 90), ("max", 100))
                }
                for k in keys
            }
        summary[d]["share_B_recovers_more_often_than_A"] = float(
            np.mean([w["B"]["p_recover_exposed"] > w["A"]["p_recover_exposed"] for w in ws])
        )
        summary[d]["share_B_higher_expected_net_than_A"] = float(
            np.mean([w["B"]["expected_net"] > w["A"]["expected_net"] for w in ws])
        )
        summary[d]["share_B_any_payout_equals_recovery"] = float(
            np.mean([abs(w["B"]["p_any_payout"] - w["B"]["p_recover_exposed"]) < 1e-15 for w in ws])
        )
    res["sample"] = {"n": len(library), "all_valid_a3": all(valid_a3(q) for q in library),
                     "summary": summary}  # fmt: skip
    # 4. cross-checks against production
    res["production_crosscheck"] = {name: {str(d): production_crosscheck(q, d)
                                           for d in EV_LEVELS}
                                    for name, q in PORTFOLIOS.items()}  # fmt: skip
    # 5. savings
    sav = savings()
    res["savings"] = sav
    res["mixed_savings"] = mixed_savings()
    # 5b. edge and EV terminology (extension, §15.49)
    res["edge_ev"] = {
        "illustrative": {str(d): edge_table(ill, d) for d in EV_LEVELS},
        "perceived_vs_genuine": {sc.key: edge_table(ill, -0.05, sc.p_true)
                                 for sc in SCENARIOS if sc.p_true},
        "margin_example": margin_example(),
        "compounding": compounding(),
    }  # fmt: skip
    # 6. annual Monte Carlo
    res["annual"], res["validation"] = {}, {}
    primary_paths = None
    for sc in SCENARIOS:
        sim = simulate(sc, library, histories, keep_paths=(sc.key == "independent"))
        if sc.library:
            exact = {d: library_weekly(library, d) for d in sc.d_levels}
        elif sc.rho:
            exact = {d: analyse_week(ill, d, rho=sc.rho) for d in sc.d_levels}
        else:
            exact = {d: analyse_week(ill, d, p=sc.p_true) for d in sc.d_levels}
        res["annual"][sc.key] = {
            "label": sc.label,
            "by_d": {
                str(d): {
                    **{c: annual_summary(sim, d, c, sav) for c in SIMULATED},
                    # H = B2 + the interest on 90 a week, year by year (identity check)
                    "H_minus_B2_constant": bool(
                        np.all(
                            sim["year_end"][(d, "H")] - sim["year_end"][(d, "B2")]
                            == interest_path_cents(90)[-1]
                        )
                    ),
                    "A_vs_B": pairwise(sim, d, "A", "B"),
                    "C_vs_B2": pairwise(sim, d, "C", "B2"),
                    "B2_vs_B_sign_agreement": float(
                        np.mean(
                            np.sign(sim["year_end"][(d, "B")] - START * 100)
                            == np.sign(sim["year_end"][(d, "B2")] - START * 100)
                        )
                    ),
                }
                for d in sc.d_levels
            },
            "nine_fold_count_distribution": {
                str(k): float(np.mean(sim["nine_counts"] == k)) for k in range(5)
            },
        }
        res["annual"][sc.key]["nine_fold_count_distribution"]["5+"] = float(
            np.mean(sim["nine_counts"] >= 5)
        )
        res["validation"][sc.key] = validate_sim(sim, sc, library, exact)
        if sc.key == "independent":
            primary_paths = sim["paths"]
            primary_sim = sim
            res["annual"][sc.key]["week_percentiles"] = {
                str(d): {c: {str(p): [float(v) for v in np.percentile(
                    np.concatenate([np.full((histories, 1), START * 100), sim["paths"][(d, c)]],
                                   axis=1) / 100, p, axis=0, method="lower")]
                    for p in (10, 25, 50, 75, 90)} for c in PREDICTING}
                for d in (0.0, HEADLINE_D)}  # fmt: skip
    # reproducibility: the same seed reproduces the same results (small re-run)
    sc0 = SCENARIOS[0]
    r1 = simulate(sc0, library, 2_000)["year_end"][(HEADLINE_D, "B")]
    r2 = simulate(sc0, library, 2_000)["year_end"][(HEADLINE_D, "B")]
    res["reproducible"] = bool(np.array_equal(r1, r2))
    res["meta"]["runtime_seconds"] = round(time.time() - t0, 1)
    if charts:
        hd = HEADLINE_D
        chart_recovery(out / "chart1_weekly_recovery.svg", res["exact"]["illustrative"][str(hd)],
                       hd)  # fmt: skip
        chart_paths(out / "chart2_balance_over_year.svg", primary_paths, hd, sav)
        chart_distribution(out / "chart3_year_end_distribution.svg", primary_sim, hd)
        chart_savings(
            out / "chart4_predicting_vs_saving.svg",
            res["annual"]["independent"]["by_d"][str(hd)],
            hd,
            sav,
        )
        chart_ev(out / "chart5_edge_and_saving.svg", res["annual"]["independent"]["by_d"], sav)
    slim = dict(res)
    (out / "results.json").write_text(json.dumps(_jsonable(slim), indent=1) + "\n")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--histories", type=int, default=HISTORIES)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    res = run(a.histories, a.out)
    print(f"done in {res['meta']['runtime_seconds']} s -> {a.out}")


if __name__ == "__main__":
    main()
