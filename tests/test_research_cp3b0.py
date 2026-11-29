"""Research only (Phase 8 CP3B-0): validation of the diversification study
(tools/research/cp3b0/diversification.py). Exact enumeration, the copula, the payout
rounding, the production cross-checks, the savings benchmarks and the Monte Carlo
reproducibility. No production code is exercised beyond read-only cross-checks."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "research" / "cp3b0"))

import diversification as dv  # noqa: E402

ILL = dv.PORTFOLIOS["illustrative"]


def test_the_illustrative_portfolio_is_valid_a3_with_one_high_risk_underdog():
    assert dv.valid_a3(ILL)
    assert [p for p in ILL if dv.UNDERDOG[0] <= p < dv.UNDERDOG[1]] == [0.15]


@pytest.mark.parametrize("name", list(dv.PORTFOLIOS))
def test_representative_portfolios_respect_the_a3_bands(name):
    assert dv.valid_a3(dv.PORTFOLIOS[name])


@pytest.mark.parametrize("bad", [
    (0.905,) + ILL[1:],  # above Foundation's inclusive 90%
    ILL[:4] + (0.60,) + ILL[5:],  # Balanced's upper bound is exclusive
    ILL[:7] + (0.40,) + ILL[8:],  # Challenger's upper bound is exclusive
    ILL[:8] + (0.099,),  # below Challenger's 10%
])  # fmt: skip
def test_band_limits_are_enforced(bad):
    assert not dv.valid_a3(bad)


def test_bands_match_the_production_a3_configuration():
    from diski9.challenge.config import A3_432_V1

    for spec, (lo, hi, inc), n in zip(A3_432_V1.buckets, dv.BANDS, dv.SIZES, strict=True):
        assert (spec.band.lower, spec.band.upper, spec.band.upper_inclusive) == (lo, hi, inc)
        assert spec.band.lower_inclusive and spec.selections == n
    assert [s.credits for s in A3_432_V1.buckets] == list(dv.STRATEGIES["B"].stakes)
    assert A3_432_V1.nine_fold_credits == dv.STRATEGIES["B"].nine


def test_sampled_portfolios_are_valid_and_deterministic():
    a, b = dv.sample_portfolios(200), dv.sample_portfolios(200)
    assert a == b and all(dv.valid_a3(q) for q in a)


@pytest.mark.parametrize("rho", [0.0, 0.05, 0.10, 0.20])
def test_state_probabilities_sum_to_one_and_keep_the_marginals(rho):
    pr = dv.state_probabilities(ILL, rho)
    assert len(pr) == 512 and abs(pr.sum() - 1) < 1e-12 and (pr >= 0).all()
    marg = dv.STATES.T.astype(float) @ pr
    assert np.max(np.abs(marg - np.array(ILL))) < 1e-10  # each pick is still priced fairly


def test_positive_dependence_makes_the_nine_fold_more_likely_than_the_product():
    p9 = math.prod(ILL)
    assert abs(dv.state_probabilities(ILL)[dv.NINE_WINS].sum() - p9) < 1e-15
    for rho in dv.RHOS:  # individually fair prices are not jointly fair accumulator prices
        assert dv.state_probabilities(ILL, rho)[dv.NINE_WINS].sum() > p9


@pytest.mark.parametrize("name", list(dv.PORTFOLIOS))
@pytest.mark.parametrize("d", dv.D_LEVELS)
def test_enumeration_matches_closed_form_and_rounding_stays_within_its_bound(name, d):
    q = dv.PORTFOLIOS[name]
    w = dv.analyse_week(q, d)
    for code, s in dv.STRATEGIES.items():
        exact = dv.closed_form_expected_gross(s, q, q, d)
        assert abs(exact - (w[code]["expected_net_unrounded"] + s.exposure)) < 1e-9
        assert (
            abs(
                exact
                - sum(
                    st * (1 - d) ** k
                    for st, k in zip((*s.stakes, s.nine), (*dv.SIZES, 9), strict=True)
                )
            )
            < 1e-9
        )
        # rounding moves each accumulator by at most half a cent when it pays
        bound = 0.005 * (sum(w[code]["p_bucket"]) + w[code]["p_nine_fold"])
        assert abs(w[code]["expected_net"] - w[code]["expected_net_unrounded"]) <= bound + 1e-12


@pytest.mark.parametrize("name,d", [("illustrative", 0.05), ("illustrative", -0.05), ("low_edge", 0.0),
                                    ("high_edge", 0.05)])  # fmt: skip
def test_research_agrees_with_production_code(name, d):
    out = dv.production_crosscheck(dv.PORTFOLIOS[name], d)
    for code in dv.SIMULATED:
        c = out[code]
        assert c["payout_rounding_matches_production"]
        assert c["distribution_max_abs_diff"] < 1e-12
        assert c["expected_gross_diff"] < 1e-9 and c["p_recover_diff"] < 1e-12
    b = out["B"]
    assert max(b["risk_structure_6a1"].values()) < 1e-9
    a = b["analyser_512"]
    assert a["validated_a3_portfolio"] and a["every_state_gross_equal"]
    assert a["state_probability_max_abs_diff"] < 1e-15 and a["expected_gross_diff"] < 1e-9


def test_illustrative_reference_values():
    w = dv.analyse_week(ILL, 0.05)
    assert w["B"]["payouts"] == [98.28, 207.85, 481.33, 4096.87]
    assert w["A"]["payouts"][3] == 40968.72
    assert w["B"]["p_bucket"] == pytest.approx([0.3315, 0.12375, 0.0375])
    assert w["A"]["p_nine_fold"] == pytest.approx(0.0015383, abs=1e-7)
    # Foundation alone pays 98.28 < 100: a payout without recovery
    assert w["B"]["p_any_payout"] > w["B"]["p_recover_exposed"]
    fair = dv.analyse_week(ILL, 0.0)
    assert fair["B"]["p_any_payout"] == fair["B"]["p_recover_exposed"]
    assert abs(fair["A"]["expected_net_unrounded"]) < 1e-9


def test_recovering_the_stake_and_keeping_the_budget_coincide_and_scale_with_exposure():
    for d in dv.D_LEVELS:
        w = dv.analyse_week(ILL, d)
        for c in dv.PREDICTING:
            assert w[c]["p_recover_exposed"] == w[c]["p_preserve_budget"]
        assert w["B2"]["p_recover_exposed"] == pytest.approx(w["B"]["p_recover_exposed"])
        assert w["C"]["p_recover_exposed"] == pytest.approx(w["A"]["p_recover_exposed"])
        assert w["B2"]["expected_net"] == pytest.approx(w["B"]["expected_net"] / 10, abs=0.01)
    d = dv.analyse_week(ILL, 0.05)["D"]
    assert d["p_recover_exposed"] is None and d["p_preserve_budget"] == pytest.approx(1.0)
    assert d["p_any_payout"] == 0.0 and d["expected_net"] == 0.0


def test_savings_benchmarks():
    s = dv.savings()
    g = 1.1 ** (1 / 52) - 1
    assert s["weekly_rate"] == pytest.approx(g)
    assert s["lump_sum_year_end"] == pytest.approx(5000 * 1.1 ** (50 / 52), abs=1e-9)
    assert s["weekly_savings_year_end"] == pytest.approx(
        sum(100 * (1 + g) ** (50 - t) for t in range(1, 51)), abs=1e-9
    )
    assert s["check_weekly_abs_diff"] < 1e-9 and s["check_lump_abs_diff"] < 1e-9
    assert round(s["weekly_savings_year_end"], 2) == 5231.48
    assert round(s["lump_sum_year_end"], 2) == 5479.88
    assert s["path_weekly"][0] == s["path_lump"][0] == 5000 and len(s["path_weekly"]) == 51


def test_monte_carlo_is_reproducible_and_consistent_with_exact_results():
    sc = dv.SCENARIOS[0]
    lib = dv.sample_portfolios(10)
    a = dv.simulate(sc, lib, 4_000, chunk=1_000)
    b = dv.simulate(sc, lib, 4_000, chunk=1_000)
    for k in a["year_end"]:
        assert np.array_equal(a["year_end"][k], b["year_end"][k])
    exact = {d: dv.analyse_week(ILL, d) for d in sc.d_levels}
    checks = dv.validate_sim(a, sc, lib, exact)
    assert all(abs(c["z"]) < 4.5 for c in checks if "z" in c)
    # A's year depends only on the number of winning nine-folds (common random numbers)
    pay = int(round(exact[0.05]["A"]["payouts"][3] * 100))
    assert np.array_equal(a["year_end"][(0.05, "A")], a["nine_counts"] * pay)
    assert np.array_equal(a["recover"][(0.05, "A")], a["nine_counts"])


def test_reduced_exposure_never_changes_which_side_of_5000_the_year_ends():
    sim = dv.simulate(dv.SCENARIOS[0], [], 2_000, chunk=1_000)
    start = dv.START * 100
    for d in dv.SCENARIOS[0].d_levels:
        assert np.array_equal(
            np.sign(sim["year_end"][(d, "B")] - start), np.sign(sim["year_end"][(d, "B2")] - start)
        )


# ---------------------------------------------------------- extension (record §15.49)
def test_positive_pricing_gives_plus_five_percent_ev_per_pick_and_compounds():
    rows = dv.edge_table(ILL, -0.05)
    assert all(r["ev"] == pytest.approx(0.05) for r in rows)
    for r in rows:  # EV = edge over break-even / break-even; a 5% EV is not a 5 pp edge
        assert r["ev"] == pytest.approx(r["edge_vs_break_even_pp"] / 100 / r["break_even"])
    assert rows[-1]["edge_vs_break_even_pp"] == pytest.approx(0.7143, abs=1e-4)  # 15% pick
    assert rows[0]["edge_vs_break_even_pp"] == pytest.approx(4.0476, abs=1e-4)  # 85% pick
    # a 5 pp edge over the 15% pick's break-even is a 35% EV
    be = rows[-1]["break_even"]
    assert (be + 0.05) * rows[-1]["odds"] - 1 == pytest.approx(0.35)
    c = dv.compounding()["0.05"]
    assert c["9"] == pytest.approx(1.05**9) and c["4"] == pytest.approx(1.05**4)
    w = dv.analyse_week(ILL, -0.05)
    assert w["A"]["expected_net_unrounded"] == pytest.approx(100 * (1.05**9 - 1))
    assert w["B"]["expected_net_unrounded"] == pytest.approx(
        40 * 1.05**4 + 30 * 1.05**3 + 20 * 1.05**2 + 10 * 1.05**9 - 100
    )


def test_a_positive_production_edge_can_still_be_a_negative_ev():
    ex = dv.margin_example()
    row = next(r for r in ex["rows"] if r["probability"] == 0.52)
    assert row["production_edge_pp"] == pytest.approx(2.0) and row["ev"] < 0
    be = next(r for r in ex["rows"] if abs(r["probability"] - r["break_even"]) < 1e-12)
    assert be["ev"] == pytest.approx(0, abs=1e-12) and be["production_edge_pp"] > 0


def test_a_perceived_edge_is_not_a_genuine_edge():
    lower = dv.edge_table(ILL, -0.05, dv.shift(ILL, -0.03))
    assert lower[-1]["ev"] == pytest.approx(0.12 * 7.0 - 1)  # the 15% pick: -16%
    assert lower[0]["ev"] > 0 > lower[-1]["ev"]  # longshots suffer most


def test_mixed_strategies_scale_the_diski9_structure_and_save_the_rest():
    g, h, b, b2 = (dv.STRATEGIES[c] for c in ("G", "H", "B", "B2"))
    assert (g.exposure, g.saved, h.exposure, h.saved) == (50, 50, 10, 90)
    assert g.stakes == tuple(x // 2 for x in b.stakes) and g.nine * 2 == b.nine
    assert (h.stakes, h.nine) == (b2.stakes, b2.nine)
    m = dv.mixed_savings()
    assert round(m["G"]["account_year_end"], 2) == 2615.74
    assert round(m["H"]["account_year_end"], 2) == 4708.33
    assert m["G"]["check_abs_diff"] < 1e-9 and m["H"]["check_abs_diff"] < 1e-9
    assert dv.interest_path_cents(90)[-1] == round((m["H"]["account_year_end"] - 4500) * 100)
    for d in (-0.05, 0.0, 0.05):  # the same chances as B, at half / a tenth of the stake
        w = dv.analyse_week(ILL, d)
        for c in ("G", "H"):
            assert w[c]["p_recover_exposed"] == pytest.approx(w["B"]["p_recover_exposed"])


def test_mixed_strategies_in_the_simulation():
    sc = dv.SCENARIOS[0]
    sim = dv.simulate(sc, [], 2_000, chunk=1_000)
    i90 = dv.interest_path_cents(90)[-1]
    for d in sc.d_levels:  # H = B2 + the interest on 90 a week, year by year
        assert np.array_equal(sim["year_end"][(d, "H")] - sim["year_end"][(d, "B2")],
                              np.full(2_000, i90))  # fmt: skip
