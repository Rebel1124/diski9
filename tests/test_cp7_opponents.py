"""Phase 8 CP7.1 (unit, no database): the computer-opponent registry and shared
strategy engine (``diski9.challenge.opponents``), the reserved names, the
submission-window arithmetic and the retry policy
(``diski9.backend.services.computer_opponents``), on the real 17 Nov 2026 weekend
pool used by the accepted CP7.0 research."""

from __future__ import annotations

import dataclasses
import random
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "research" / "cp7_0"))

import opponents as research  # noqa: E402

from diski9.backend.auth import usernames  # noqa: E402
from diski9.backend.services import computer_opponents as co  # noqa: E402
from diski9.challenge import opponents as eng  # noqa: E402
from diski9.challenge.structured import validate_portfolio  # noqa: E402

SAST = ZoneInfo("Africa/Johannesburg")
NAMES = (
    "Stoep Sitter Sam", "Tannie Two-Nil", "Rooibos Ronnie", "Vetkoek Vincent",
    "Kasi Codebook", "Rusk & Research", "Biltong Breakdown", "Chakalaka Charts",
    "Gatvol Gary", "Spreadsheet Sbu", "Kwaito Kickoff", "Lekker Longshot",
    "Krugerrand Kenny", "Spaza Spreads", "Pap & Points", "Stokvel Steve",
    "Howzit Hendrik", "Sho't Left Sindi", "Now-Now Nandi", "Vuvuzela Vibes",
)  # fmt: skip


@pytest.fixture(scope="module")
def pool():
    p = research.Pool()
    return SimpleNamespace(
        outcomes=[i.outcome for i in p.items],
        leagues={i.fixture: i.league for i in p.items},
        at=p.as_of,
        config=research.CONFIG,
        sheet=p.pool,
    )


def _build(pool, o, round_code="r1", outcomes=None):
    seed = eng.seed_for("beta", round_code, o.key)
    chosen = pool.outcomes if outcomes is None else outcomes
    return eng.build(o, chosen, pool.at, pool.config, seed, pool.leagues)


# ------------------------------------------------------------------ registry
def test_registry_has_the_twenty_approved_opponents_with_stable_keys():
    assert [o.key for o in eng.REGISTRY] == [f"opp{i:02d}" for i in range(1, 21)]
    assert tuple(o.display_name for o in eng.REGISTRY) == NAMES
    assert Counter(o.family for o in eng.REGISTRY) == {
        "Conservatives": 4, "Analysts": 4, "Risk Takers": 4, "Market Specialists": 4,
        "Unpredictables": 4}  # fmt: skip
    for o in eng.REGISTRY:
        assert o.strategy and o.personality and o.strategy != o.personality
        assert eng.display_name(o.key) == o.display_name


def test_stored_usernames_satisfy_the_username_rule_and_differ_only_where_approved():
    special = {o.key: o.username for o in eng.REGISTRY if o.username != o.display_name}
    assert special == {"opp06": "Rusk and Research", "opp15": "Pap and Points",
                       "opp18": "Shot Left Sindi"}  # fmt: skip
    for o in eng.REGISTRY:
        assert 3 <= len(o.username) <= 24 and usernames.PATTERN.match(o.username)
        assert o.alias == f"Anonymous {91000000 + int(o.key[3:])}"
        assert usernames.ALIAS_PATTERN.match(o.alias)
    assert len({o.username.lower() for o in eng.REGISTRY}) == 20


def test_weights_are_the_accepted_research_configuration_in_the_same_order():
    by_key = {s.key: s for s in research.STRATEGIES}
    assert [o.research_key for o in eng.REGISTRY] == [s.key for s in research.STRATEGIES]
    for o in eng.REGISTRY:
        s = by_key[o.research_key]
        assert dict(o.betas) == s.betas
        assert (o.league_repeat, o.market_repeat, o.fixture_uniform, o.varies) == (
            s.league_repeat, s.market_repeat, s.fixture_uniform, s.varies)  # fmt: skip
    assert eng.STRATEGY_VERSION == "opponents-v1"


@pytest.mark.parametrize(
    "name",
    ["Stoep Sitter Sam", "st0ep sitter sam", "Rusk Research", "Rusk and Research",
     "Pap Points", "Pap and Points", "Shot Left Sindi", "Sho-t Left Sindi", "Now Now Nandi",
     "Vuvuzela.Vibes"],
)  # fmt: skip
def test_humans_cannot_register_opponent_names_or_lookalikes(name):
    with pytest.raises(usernames.UsernameError, match="reserved"):
        usernames.validate(name)


def test_unrelated_names_remain_available():
    for name in ("Stoep Sitter Samuel", "Rooibos", "Kenny K", "Sindi M"):
        assert usernames.validate(name).display == name


# ------------------------------------------------------------------ engine
@pytest.mark.parametrize("o", eng.REGISTRY, ids=lambda o: o.key)
def test_every_opponent_builds_a_valid_a3_portfolio(pool, o):
    for code in ("r1", "r2"):
        r = _build(pool, o, code)
        assert r.ok and len(r.portfolio) == 9
        assert len({x.fixture_id for x in r.portfolio}) == 9  # nine distinct fixtures
        validate_portfolio(list(r.portfolio), pool.at, pool.config, pool.sheet)
        buckets = [pool.config.classify(x.market_probability) for x in r.portfolio]
        assert buckets == ["A"] * 4 + ["B"] * 3 + ["C"] * 2
        assert r.model_coverage == r.pool_size == 413


def test_fixed_input_regression_pin(pool):
    """Identical version, seed and eligible inputs reproduce the identical portfolio."""
    pins = {"opp01": "d321f880642770ae65b1c4a7", "opp17": "0abac3406cf95965650e65c7",
            "opp20": "38d5aa2376b7ac9a9abb1468"}  # fmt: skip
    for key, digest in pins.items():
        assert _build(pool, eng.BY_KEY[key], "pin-round").digest() == digest


def test_candidate_order_is_canonical(pool):
    shuffled = list(pool.outcomes)
    random.Random(7).shuffle(shuffled)
    for o in eng.REGISTRY[::4]:
        assert _build(pool, o).digest() == _build(pool, o, outcomes=shuffled).digest()


def test_seeds_depend_on_round_opponent_and_version_only(pool):
    o = eng.BY_KEY["opp05"]
    assert _build(pool, o, "r1").digest() != _build(pool, o, "r2").digest()
    assert eng.seed_for("beta", "r1", "opp05") != eng.seed_for("development", "r1", "opp05")
    assert eng.seed_for("beta", "r1", "opp05") != eng.seed_for("beta", "r1", "opp06")
    assert eng.seed_for("beta", "r1", "opp05", "opponents-v2") != eng.seed_for(
        "beta", "r1", "opp05")  # fmt: skip
    renamed = dataclasses.replace(o, display_name="Another Name", username="Another Name")
    assert _build(pool, renamed).digest() == _build(pool, o).digest()  # names never matter


def test_pool_fingerprint_covers_the_edition_and_the_eligible_set(pool):
    base = eng.pool_fingerprint(7, "f1", pool.outcomes)
    assert base == eng.pool_fingerprint(7, "f1", list(reversed(pool.outcomes)))
    assert base != eng.pool_fingerprint(8, "f1", pool.outcomes)  # another edition
    assert base != eng.pool_fingerprint(7, "f2", pool.outcomes)  # other prices / model
    assert base != eng.pool_fingerprint(7, "f1", pool.outcomes[1:])  # cutoff or freshness
    assert base != eng.pool_fingerprint(7, "f1", pool.outcomes, "opponents-v2")


def test_a_changed_eligible_pool_may_regenerate(pool):
    o = eng.BY_KEY["opp01"]
    first = _build(pool, o)
    gone = first.portfolio[0].fixture_id
    smaller = [x for x in pool.outcomes if x.fixture_id != gone]
    second = _build(pool, o, outcomes=smaller)
    assert second.ok and gone not in {x.fixture_id for x in second.portfolio}


def test_missing_model_probabilities_use_neutral_features_never_market_values(pool):
    o = next(x for x in pool.outcomes if x.model_probability is not None)
    bare = dataclasses.replace(o, model_probability=None)
    f = eng.features(bare, (0.6, 0.9))
    assert (f["model"], f["edge"], f["ev"], f["rel_pos"]) == (0.5, 0.0, 0.0, 0.0)
    assert f["prob"] == eng.features(o, (0.6, 0.9))["prob"]
    low = dataclasses.replace(bare, market_probability=0.61)
    assert eng.features(low, (0.6, 0.9))["model"] == 0.5  # not the market position
    stripped = [dataclasses.replace(x, model_probability=None) for x in pool.outcomes]
    for key in ("opp05", "opp06", "opp07", "opp08", "opp11"):
        r = _build(pool, eng.BY_KEY[key], outcomes=stripped)
        assert r.ok and r.model_coverage == 0
        validate_portfolio(list(r.portfolio), pool.at, pool.config, stripped)


def test_empty_and_infeasible_pools_return_a_typed_result(pool):
    o = eng.BY_KEY["opp01"]
    assert _build(pool, o, outcomes=[]).reason == "infeasible"
    r = eng.build(o, [], pool.at, pool.config, 1)
    assert not r.ok and r.reason == "infeasible" and r.portfolio == ()
    fixtures = sorted({x.fixture_id for x in pool.outcomes})[:8]
    eight = [x for x in pool.outcomes if x.fixture_id in fixtures]
    r = eng.build(o, eight, pool.at, pool.config, 1)
    assert r.reason == "infeasible" and r.portfolio == ()


def test_neutral_benchmark_and_varying_preferences(pool):
    hendrik, vibes = eng.BY_KEY["opp17"], eng.BY_KEY["opp20"]
    assert hendrik.fixture_uniform and not hendrik.betas and not hendrik.varies
    import numpy as np

    a = eng.varying_betas(np.random.Generator(np.random.PCG64(1)))
    b = eng.varying_betas(np.random.Generator(np.random.PCG64(2)))
    assert a != b and len(a) == len(b) == 3
    assert all(-2.5 <= v <= 2.5 and k in eng.VARYING_FEATURES for k, v in a.items())
    r1, r2 = _build(pool, vibes, "r1"), _build(pool, vibes, "r2")
    assert r1.betas != r2.betas  # new preferences each round


def test_a_twenty_opponent_pass_has_reasonable_runtime(pool):
    t = time.perf_counter()
    for o in eng.REGISTRY:
        assert _build(pool, o).ok
    assert time.perf_counter() - t < 20  # about 1 s measured on the 413-outcome pool


# ------------------------------------------------------------------ timing
def _sast(*args):
    return datetime(*args, tzinfo=SAST)


FRI0 = _sast(2026, 12, 4, 0, 0)  # window start: Friday 00:00 SAST
CLOSE = _sast(2026, 12, 6, 14, 0)  # Sunday 14:00 SAST


@pytest.mark.parametrize(
    "published,start,end,viable",
    [
        (_sast(2026, 12, 4, 8, 0), _sast(2026, 12, 4, 10, 0), _sast(2026, 12, 5, 10, 0), True),
        (_sast(2026, 12, 4, 11, 30), _sast(2026, 12, 4, 12, 30), _sast(2026, 12, 5, 12, 30),
         True),
        (_sast(2026, 12, 5, 20, 0), _sast(2026, 12, 5, 21, 0), CLOSE, True),
        (_sast(2026, 12, 6, 13, 0), _sast(2026, 12, 6, 14, 0), CLOSE, False),  # T == close
        (_sast(2026, 12, 6, 13, 30), _sast(2026, 12, 6, 14, 30), CLOSE, False),
        (_sast(2026, 12, 3, 20, 0), _sast(2026, 12, 4, 10, 0), _sast(2026, 12, 5, 10, 0), True),
    ],
)  # fmt: skip
def test_submission_window_cases(published, start, end, viable):
    w = co.entry_window(published, CLOSE, FRI0)
    assert (w.start, w.end, w.viable) == (start, end, viable)
    assert w.nominal == _sast(2026, 12, 4, 10, 0)


def test_window_boundaries_are_half_open():
    w = co.entry_window(_sast(2026, 12, 4, 8, 0), CLOSE, FRI0)
    assert not w.contains(w.start - timedelta(microseconds=1))
    assert w.contains(w.start)
    assert w.contains(w.end - timedelta(microseconds=1))
    assert not w.contains(w.end)
    utc_start = FRI0.astimezone(ZoneInfo("UTC"))  # the date is taken in SAST
    assert co.entry_window(_sast(2026, 12, 4, 8, 0), CLOSE, utc_start).start == w.start


def test_window_reason_follows_the_round_row():
    row = SimpleNamespace(status="open", published_at=_sast(2026, 12, 4, 8, 0),
                          deadline_at=CLOSE, window_start_at=FRI0)  # fmt: skip
    assert "scheduled for" in co.window_reason(row, _sast(2026, 12, 4, 9, 59))
    assert co.window_reason(row, _sast(2026, 12, 4, 10, 0)) is None
    assert "ended" in co.window_reason(row, _sast(2026, 12, 5, 10, 0))
    shorter = SimpleNamespace(**{**vars(row), "deadline_at": _sast(2026, 12, 4, 18, 0)})
    assert "ended" in co.window_reason(shorter, _sast(2026, 12, 4, 18, 0))
    late = SimpleNamespace(**{**vars(row), "published_at": _sast(2026, 12, 6, 13, 30)})
    assert "too late" in co.window_reason(late, _sast(2026, 12, 6, 13, 45))
    for status in ("draft", "postponed", "locked", "settling", "final"):
        assert co.window_reason(SimpleNamespace(**{**vars(row), "status": status}),
                                _sast(2026, 12, 4, 12, 0)) == f"round is {status}"  # fmt: skip


# ------------------------------------------------------------------ retry policy
def test_retry_policy_reproduces_or_regenerates_but_never_rerolls():
    last = co.LastAttempt
    assert co.should_attempt(None, "f1")
    for outcome in (None, "transient", "stale", "audit_failed", "closed"):
        assert co.should_attempt(last("a", "f1", outcome), "f1")
    for outcome in ("unexpected", "infeasible"):
        assert not co.should_attempt(last("a", "f1", outcome), "f1")  # held: pool unchanged
        assert co.should_attempt(last("a", "f1", outcome), "f2")  # the pool changed


def test_run_report_flags_failures_for_operations():
    rep = co.RunReport("r", "beta", None, "f", [co.OpponentResult("opp01", "confirmed"),
                                               co.OpponentResult("opp02", "held")])  # fmt: skip
    assert not rep.failed and rep.summary().startswith("1 entered, 0 already in, 1 held")
    for bad in ("transient", "unexpected", "audit_failed", "unprovisioned"):
        rep.results.append(co.OpponentResult("opp03", bad))
        assert rep.failed


def test_the_operator_cli_parses_the_opponent_commands():
    from diski9.cli import build_parser

    parser = build_parser()
    a = parser.parse_args(["opponents", "enter", "--round", "dev-x", "--operator", "o@x.test"])
    assert (a.command, a.action, a.code, a.at) == ("opponents", "enter", "dev-x", None)
    a = parser.parse_args(["opponents", "enter", "--round", "dev-x",
                           "--at", "2026-12-04T08:05:00+00:00"])  # fmt: skip
    assert a.at.isoformat() == "2026-12-04T08:05:00+00:00"
    assert parser.parse_args(["opponents", "status", "--round", "r"]).action == "status"
    assert parser.parse_args(["opponents", "ensure"]).action == "ensure"
    with pytest.raises(SystemExit):
        parser.parse_args(["opponents", "enter", "--round", "r", "--at", "2026-12-04T08:05"])
