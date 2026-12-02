"""Research only (Phase 8 CP7.0): validation of the computer-opponent strategy study
(tools/research/cp7_0/opponents.py). Every opponent builds production-valid A3
portfolios on the real 17 Nov 2026 weekend pool; the fast completability rule equals the
production ``selection_blocks``; draws are reproducible; soft market preferences never
break validity; the Contrarian never rewards negative model edge; the published results
file is internally consistent. No production code is changed."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "research" / "cp7_0"))

import opponents as op  # noqa: E402

from diski9.challenge.structured import selection_blocks, validate_portfolio  # noqa: E402


@pytest.fixture(scope="module")
def pool():
    return op.Pool()


def test_the_real_pool_is_loaded_with_production_eligibility(pool):
    assert len(pool.items) == 413 and len({i.fixture for i in pool.items}) == 60
    assert Counter(i.bucket for i in pool.items) == {"A": 67, "B": 182, "C": 164}


def test_twenty_opponents_in_five_families_of_four():
    assert len(op.STRATEGIES) == 20 and len({s.key for s in op.STRATEGIES}) == 20
    assert Counter(s.family for s in op.STRATEGIES) == {
        "Conservatives": 4, "Analysts": 4, "Risk Takers": 4, "Market Specialists": 4,
        "Unpredictables": 4}  # fmt: skip


@pytest.mark.parametrize("s", op.STRATEGIES, ids=lambda s: s.key)
def test_every_opponent_builds_a_valid_portfolio_without_retries(pool, s):
    for k in range(3):
        p = op.build(pool, s, np.random.default_rng(op.seed_for("t", k, s.key)))
        assert len(p) == 9 and len({i.fixture for i in p}) == 9
        assert Counter(i.bucket for i in p) == {"A": 4, "B": 3, "C": 2}
        validate_portfolio([i.outcome for i in p], pool.as_of, op.CONFIG, pool.pool)


def test_the_fast_completability_rule_equals_selection_blocks(pool):
    p = op.build(pool, op.STRATEGIES[0], np.random.default_rng(7))
    chosen = []
    for i in p:
        blocks = selection_blocks([c.outcome for c in chosen], pool.pool, pool.as_of, op.CONFIG)
        fast = {c.outcome.key for c in op.allowed(pool, chosen)}
        assert fast == {it.outcome.key for it in pool.items if it.outcome.key not in blocks}
        chosen.append(i)


def test_draws_are_reproducible_and_seeded_per_round_and_opponent(pool):
    s = op.STRATEGIES[4]
    a = op.build(pool, s, np.random.default_rng(op.seed_for("r1", s.key, "v1")))
    b = op.build(pool, s, np.random.default_rng(op.seed_for("r1", s.key, "v1")))
    c = op.build(pool, s, np.random.default_rng(op.seed_for("r2", s.key, "v1")))
    keys = lambda x: [i.outcome.key for i in x]  # noqa: E731
    assert keys(a) == keys(b) and keys(a) != keys(c)
    assert op.seed_for("r1", "a") != op.seed_for("r1", "b")


def test_the_contrarian_feature_never_rewards_negative_edge(pool):
    for i in pool.items:
        assert i.f["rel_pos"] >= 0
        if i.pm is not None and i.pm <= i.p:
            assert i.f["rel_pos"] == 0


def test_the_magician_varies_and_the_wizard_has_no_preferences(pool):
    a = op.magician_betas(np.random.default_rng(1))
    b = op.magician_betas(np.random.default_rng(2))
    assert a != b and len(a) == 3 and all(-2.5 <= v <= 2.5 for v in a.values())
    wizard = next(s for s in op.STRATEGIES if s.key == "wizard")
    assert wizard.betas == {} and wizard.fixture_uniform and not wizard.varies


def test_the_published_results_are_consistent():
    d = json.loads((ROOT / "docs" / "research" / "cp7_0" / "results.json").read_text())
    sel = d["selection"]
    assert sel["crosscheck_selection_blocks"]["mismatch"] == 0
    n = d["seeds"]["selection_rounds"]
    assert all(v["valid"] == v["built"] == n for v in sel["per_strategy"].values())
    assert sel["overlap"]["identical_pairs_in_same_round"] == 0
    for truth in ("market", "model"):
        r = d["results"][truth]
        assert r["weeks"] == d["seeds"]["result_weeks"] and len(r["per_strategy"]) == 20
        for v in r["per_strategy"].values():
            assert 0 <= v["recovery_rate"] <= 1 and v["recovery_rate"] + v["zero_return_rate"] <= 1


def test_every_research_outcome_has_a_model_probability(pool):
    # the prototype's missing-model branch was never exercised (design §2.3); production
    # uses neutral constants instead of the market value
    assert all(i.pm is not None for i in pool.items)
    assert all(i.f["known"] == 1.0 for i in pool.items)
