"""Research only (Phase 8 CP5.0): validation of the championship milestone study
(tools/research/cp5_0/milestones.py). Portfolio library validity, exact recovery
probabilities, production round eligibility and scoring, invariants of the simulated
points and reproducibility. No production code is changed or exercised beyond read-only
calls to the scoring engine."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "research" / "cp5_0"))

import milestones as ms  # noqa: E402

from diski9.challenge import scoring  # noqa: E402


@pytest.fixture(scope="module")
def lib():
    return ms.build_library(styles=5, per_style=6)


def test_library_portfolios_are_valid_a3_and_deterministic(lib):
    again = ms.build_library(styles=5, per_style=6)
    assert lib.portfolios == again.portfolios
    assert all(ms.dv.valid_a3(q) for row in lib.portfolios for q in row)


def test_exact_recovery_probability_matches_a_direct_enumeration(lib):
    """Independent of the vectorised code: walk all 512 states, add each winning bucket's
    rounded payout (and the nine-fold when all three win), and sum P(state) for gross
    >= 100.00 under independence."""
    q, pays = lib.portfolios[2][0], lib.pays["fair"][2, 0]
    total = 0.0
    for state in ms.dv.STATES:
        p = float(np.prod([x if w else 1 - x for x, w in zip(q, state, strict=True)]))
        wins = [all(state[0:4]), all(state[4:7]), all(state[7:9])]
        gross = sum(int(pays[j]) for j in range(3) if wins[j]) + (int(pays[3]) if all(wins)
                                                                  else 0)  # fmt: skip
        total += p if gross >= 10_000 else 0.0
    assert lib.p_recover["fair"][2, 0] == pytest.approx(total, abs=1e-12)


def test_better_pricing_never_lowers_the_recovery_probability(lib):
    m, f, e = (lib.p_recover[k] for k in ("margin_5", "fair", "edge_5"))
    assert (m <= f + 1e-12).all() and (f <= e + 1e-12).all()


def test_simulation_is_reproducible(lib):
    a = ms.simulate_cell(lib, 10, "fair", "mixed", "independent", 20)
    b = ms.simulate_cell(lib, 10, "fair", "mixed", "independent", 20)
    assert (a["points"] == b["points"]).all() and a["practice_rounds"] == b["practice_rounds"]


@pytest.mark.parametrize("dependence", list(ms.DEPENDENCE))
def test_points_respect_the_production_scoring_bounds(lib, dependence):
    sim = ms.simulate_cell(lib, 25, "margin_5", "full", dependence, 12)
    pts, rec, played = sim["points"], sim["recoveries"], sim["rounds_played"]
    assert (played == 10).all()  # full participation: ten counted rounds each
    assert (pts >= 75 * rec).all() and (pts <= 150 * played).all()
    assert (pts[rec == 0] == 0).all()


def test_in_fields_of_ten_or_fewer_every_recovery_is_a_top_ten_finish(lib):
    sim = ms.simulate_cell(lib, 10, "fair", "full", "independent", 30)
    assert (sim["points"] >= 90 * sim["recoveries"]).all()
    assert sim["recoveries_at_75"] == 0


def test_partial_participation_in_a_small_field_creates_practice_rounds(lib):
    """Fewer than five valid entries makes a round practice (production classify_round):
    it awards nothing and the championship needs further rounds."""
    sim = ms.simulate_cell(lib, 5, "fair", "mixed", "independent", 10)
    assert sim["practice_rounds"] > 0
    assert (sim["rounds_played"] <= 10).all()
    full = ms.simulate_cell(lib, 5, "fair", "full", "independent", 10)
    assert full["practice_rounds"] == 0 and full["incomplete"] == 0


def test_classification_follows_the_production_minimum():
    cfg = scoring.POINTS_150_75_V2
    assert scoring.classify_round(4, False, cfg) is scoring.RoundClassification.PRACTICE
    assert scoring.classify_round(5, False, cfg) is scoring.RoundClassification.COMPETITIVE


def test_ties_share_full_points_under_production_rules():
    cfg = scoring.POINTS_150_75_V2
    entries = tuple(scoring.EntryResult(f"p{i}", Decimal(g)) for i, g in
                    enumerate(("150.00", "150.00", "120.00", "99.99", "0.00")))  # fmt: skip
    rs = scoring.score_round(scoring.RoundResult("r", "c", "competitive", entries, cfg.version))
    assert [rs.score_of(f"p{i}").points for i in range(5)] == [150, 150, 125, 0, 0]


def test_summary_reach_is_monotone_and_counts_zero_points():
    s = ms.summarise(np.array([0, 0, 75, 150, 300, 1000]))
    reach = [s["reach"][str(t)] for t in ms.THRESHOLDS]
    assert reach == sorted(reach, reverse=True)
    assert s["zero"] == pytest.approx(2 / 6, abs=1e-4)
    assert s["reach"]["75"] == pytest.approx(4 / 6, abs=1e-4)  # inclusive threshold


def test_reference_portfolio_reproduces_the_cp3b0_recovery_probability():
    """The conservative reference scenario uses CP3B-0's representative portfolio: its exact
    recovery probability at a 5% per-selection disadvantage is CP3B-0's 0.156609, because
    a Foundation-only win pays 98.28 credits, just short of the 100.00 recovery line."""
    ref = ms.library_of(ms.REFERENCE)
    assert ref.p_recover["margin_5"][0, 0] == pytest.approx(0.156609, abs=5e-7)
    assert int(ref.pays["margin_5"][0, 0, 0]) == 9_828  # Foundation alone: 98.28 credits
    assert ref.p_recover["fair"][0, 0] == pytest.approx(0.436193, abs=5e-7)  # 120.66 at fair
