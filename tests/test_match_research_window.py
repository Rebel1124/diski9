"""CP9.4-A State B market observation window (P9-CP94A-WINDOW): contract, timing
classes and boundaries, Small cap, warnings, zero requirements, invalid windows,
legacy compatibility (pinned pre-change fingerprints), sealing and the methodology."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from diski9.match_research import methodology, policy
from diski9.match_research.contracts import Baseline
from diski9.match_research.projection import (
    MARKET_KEYS,
    FixtureRef,
    Form,
    Freshness,
    InputError,
    Position,
    ScheduleEntry,
    build_research_input,
    fingerprint,
)
from diski9.match_research.validation import timing_class, validate
from diski9.screener import goal_model

from . import match_research_examples as X
from .match_research_examples import category, effect, evidence, proposal, source

START = X.CAPTURE_B  # Fri 10:00, the oldest contributing observation
END = START + timedelta(hours=1)  # Fri 11:00, the newest
SECOND = timedelta(seconds=1)
MK_UNDER = {"market_assessment": "undercompensated", "market_rationale": "r"}


def windowed(end=END, start=START) -> Baseline:
    return Baseline.from_starting_point(
        X.market_starting_point(), information_cutoff=start, observation_window_end=end
    )


def at(t: datetime) -> list[dict]:
    return [evidence("e1", "A first-choice player is ruled out.",
                     sources=[source(published_at=t.isoformat())])]  # fmt: skip


def one_b(value, ev, incorporation="uncertain", **mk):
    ev = [{**e, "baseline_incorporation": incorporation} for e in ev]
    eff = effect("home", value, "availability_quality", [e["id"] for e in ev], **mk)
    if value:
        eff["magnitude_basis"] = "m"
    return proposal("B", [category("squad", home=value, effects=[eff])], ev)


def run(value, ev, baseline=None, incorporation="uncertain", **mk):
    mk = mk or MK_UNDER
    return validate(one_b(value, ev, incorporation, **mk), X.ctx(baseline or windowed()))


# ------------------------------------------------------------- timing classes
@pytest.mark.parametrize(
    ("published", "expected"),
    [
        (START - SECOND, "before"),  # immediately before the window
        (START, "within"),  # exactly at the oldest observation: within (inclusive)
        (START + timedelta(minutes=30), "within"),
        (END, "within"),  # exactly at the newest observation: within (inclusive)
        (END + SECOND, "after"),  # immediately after the window
        (None, "unknown"),  # undated
    ],
)
def test_timing_classes_and_boundaries(published, expected):
    assert timing_class(windowed(), published) == expected


def test_degenerate_and_legacy_windows_keep_single_timestamp_behaviour():
    for b in (X.baseline_b(), windowed(end=START)):  # legacy; identical timestamps
        assert timing_class(b, START - SECOND) == "before"
        assert timing_class(b, START) == "after"  # the existing single-cutoff rule
        assert timing_class(b, START + SECOND) == "after"
    a = X.baseline_a()  # State A is untouched
    assert timing_class(a, a.information_cutoff - SECOND) == "before"


# ------------------------------------------------------------- Small cap
@pytest.mark.parametrize("t", [START - SECOND, START, START + timedelta(minutes=30), END])
def test_evidence_before_or_within_the_window_is_capped_at_small(t):
    assert run(0.25, at(t)).kind == "proposal_accepted"  # a maximum, not an allowance
    o = run(0.30, at(t))
    assert o.kind == "proposal_rejected"
    assert o.codes() == {"band_requirement_unmet:moderate"}


def test_an_adjustment_above_025_within_the_window_is_rejected():
    o = run(0.30, at(START + timedelta(minutes=30)))
    assert o.kind == "proposal_rejected"
    assert "State B evidence published within the market observation window" in o.reasons[0].text


def test_evidence_after_the_window_is_not_capped_by_timing():
    o = run(0.30, at(END + SECOND), incorporation="not_reflected")
    assert o.kind == "proposal_accepted"


def test_undated_evidence_is_capped():
    ev = [
        evidence("e1", "A first-choice player is ruled out.", sources=[source(published_at=None)])
    ]
    assert run(0.30, ev).kind == "proposal_rejected"


def test_moving_the_reference_to_the_oldest_relaxes_nothing():
    """Every evidence time gets the same maximum as under the legacy single capture
    time at the newest observation (END): within-window evidence stays Small."""
    legacy_at_newest = Baseline.from_starting_point(
        X.market_starting_point(), information_cutoff=END
    )
    for t in (START - SECOND, START, START + timedelta(minutes=30), END - SECOND):
        assert run(0.30, at(t), windowed()).kind == "proposal_rejected"
        assert run(0.30, at(t), legacy_at_newest).kind == "proposal_rejected"
    after = run(0.30, at(END + SECOND), windowed(), incorporation="not_reflected")
    assert after.kind == "proposal_accepted"


# ------------------------------------------------------------- zero requirements
def test_relative_assessment_still_required_within_the_window():
    within = at(START + timedelta(minutes=30))
    o = run(0.10, within, market_assessment="uncertain", market_rationale="r")
    assert "market_assessment_requires_zero" in o.codes()
    o = run(0.10, within, market_assessment="appropriate", market_rationale="r")
    assert "market_assessment_requires_zero" in o.codes()
    ok = validate(
        proposal("B", [category("squad", zero_reason_home="market_incorporation_uncertain")],
                 [{**within[0], "baseline_incorporation": "uncertain"}]),
        X.ctx(windowed()),
    )  # fmt: skip
    assert ok.kind == "proposal_accepted"


# ------------------------------------------------------------- warnings
def test_incorporation_contrary_to_dates_only_before_the_oldest_observation():
    before = run(0.10, at(START - SECOND), incorporation="not_reflected")
    assert "incorporation_contrary_to_dates" in before.flag_codes()
    for t in (START, START + timedelta(minutes=30), END):
        o = run(0.10, at(t), incorporation="not_reflected")
        assert "incorporation_contrary_to_dates" not in o.flag_codes(), t


def test_contrary_timing_needs_evidence_after_the_newest_observation():
    over = {"market_assessment": "overcompensated", "market_rationale": "r"}
    after = run(0.10, at(END + SECOND), **over)
    assert "market_assessment_contrary_to_timing" in after.flag_codes()
    for t in (START, START + timedelta(minutes=30), END):
        o = run(0.10, at(t), **over)
        assert "market_assessment_contrary_to_timing" not in o.flag_codes(), t


# ------------------------------------------------------------- invalid windows
@pytest.mark.parametrize(
    "build",
    [
        lambda: windowed(end=START - SECOND),  # reversed
        lambda: windowed(start=None),  # the oldest observation missing
        lambda: windowed(end=END.replace(tzinfo=None)),  # naive
        lambda: Baseline.from_starting_point(  # State A cannot carry a window
            {"source": "model", "estimated_goals": {"home": 1.4, "away": 1.1},
             "probabilities": goal_model.markets(1.4, 1.1)},
            information_cutoff=START, observation_window_end=END,
        ),
    ],
)  # fmt: skip
def test_invalid_windows_are_rejected_not_corrected(build):
    with pytest.raises(ValueError):
        build()


def _input(b, as_of=X.AS_OF, coverage=None):
    fx = FixtureRef(1001, 39, "EPL", "Harbour City", "Ridgeway", as_of + timedelta(days=1))
    return build_research_input(
        fx,
        b,
        as_of,
        freshness=Freshness(None, None),
        form={"home": Form(("W", "D"), 3, 1, 2), "away": Form(("L",), 0, 2, 1)},
        positions={"home": Position(1, 13, 31, 20), "away": Position(9, 13, 18, 20)},
        schedule=(
            ScheduleEntry(
                "home",
                9,
                as_of - timedelta(days=2),
                "X",
                "home",
                "EPL",
                as_of - timedelta(days=30),
                "played",
                False,
                "2-1",
            ),
        ),  # fmt: skip
        coverage=coverage,
    )


def test_observations_later_than_the_research_time_are_rejected():
    with pytest.raises(InputError):
        _input(windowed(end=X.AS_OF + SECOND))
    with pytest.raises(InputError):
        _input(windowed(start=X.AS_OF + SECOND, end=X.AS_OF + 2 * SECOND))
    _input(windowed(end=X.AS_OF))  # at the research time is allowed


# ------------------------------------------------------------- input and isolation
def test_windowed_research_view_is_market_free():
    view = windowed().research_view()
    assert view["captured_at"] == START.isoformat()
    w = view["observation_window"]
    assert (w["start"], w["end"], w["basis"]) == (
        START.isoformat(),
        END.isoformat(),
        "our_retrieval_observations",
    )
    assert "provider update" in w["note"] and "not" in w["note"]
    ri = _input(windowed())
    assert ri["information_cutoff"] == START.isoformat()

    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k.lower()
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)

    assert not set(keys(ri)) & MARKET_KEYS
    assert "1.95" not in str(ri) and "consensus" not in str(ri)


# ------------------------------------------------------------- legacy compatibility
# Computed with the pre-CP9.4-A code (commit 5b9cc36) for the same legacy inputs.
LEGACY_FINGERPRINTS = {
    "A": "255bfebfcdaeaefe785832af73ecc633da01549fa773ae9f10d508ce84d7d210",
    "B": "ce9aeeed0bf9ce100bd389e0f625b47307c797d9704becae4f492cf49e2f95db",
    "C": "c9f9b0c8e1e04f9cc68b055b14206a229343a34e06176657c35545163b1ba09b",
}


def _legacy_baselines():
    a = Baseline.from_starting_point(
        {"source": "model", "label": "Diski 9 Goal Model",
         "estimated_goals": {"home": 1.48, "away": 1.12},
         "probabilities": goal_model.markets(1.48, 1.12)},
        information_cutoff=datetime(2026, 12, 5, 17, 30, tzinfo=UTC),
    )  # fmt: skip
    b = Baseline.from_starting_point(
        {"source": "market", "label": "Market-implied Model", "quality": "good",
         "estimated_goals": {"home": 1.62, "away": 1.05},
         "probabilities": goal_model.markets(1.62, 1.05), "consensus": {"home": 1.95},
         "stamp": "mi1:abc123def456|1001|1.62|1.05"},
        information_cutoff=datetime(2026, 12, 11, 10, 0, tzinfo=UTC),
    )  # fmt: skip
    c = Baseline.from_starting_point(None, information_cutoff=None, unavailable_reason="none")
    return {"A": a, "B": b, "C": c}


def test_legacy_inputs_keep_their_pre_change_fingerprints():
    """A /1 input keeps its exact fingerprint: CP9.5-C3-C changed only the version
    label of new inputs (and the optional State A profile), nothing else they hold."""
    from diski9.match_research.projection import INPUT_VERSION, INPUT_VERSION_V1

    for state, b in _legacy_baselines().items():
        ri = _input(b)
        assert ri["input_version"] == INPUT_VERSION == "match_research.input/2"
        assert "statistical_profile" not in ri  # never added without a profile
        legacy = {**ri, "input_version": INPUT_VERSION_V1}
        assert fingerprint(legacy) == LEGACY_FINGERPRINTS[state], state
        assert fingerprint(ri) != LEGACY_FINGERPRINTS[state]  # reuse never crosses versions
        assert "observation_window" not in ri["baseline"]


def test_windowed_input_has_a_new_fingerprint():
    legacy = _input(_legacy_baselines()["B"])
    new = _input(
        Baseline.from_starting_point(
            X.market_starting_point(), information_cutoff=START, observation_window_end=END
        )
    )
    assert fingerprint(new) != fingerprint(legacy)


def test_legacy_validation_behaviour_is_unchanged():
    o = validate(X.ex6_market_baseline(use_pre_capture=True), X.ctx(X.baseline_b()))
    assert o.codes() == {"band_requirement_unmet:moderate"}
    assert "State B evidence predating market-price capture" in o.reasons[0].text


# ------------------------------------------------------------- sealing and lifecycle
def test_seal_records_window_only_when_present_and_both_verify():
    from .test_match_research_lifecycle import finished

    for b, has_window in ((X.baseline_b(), False), (windowed(), True)):
        svc, repo, run = finished(X.ex6_market_baseline(), b)
        record = repo.get(run.id).record
        assert ("observation_window_end" in record["baseline"]) is has_window
        assert record["policy_version"] == policy.POLICY_VERSION
        assert svc.verify(run.id) == []


def test_repository_loads_rows_stored_before_the_window_field():
    from diski9.backend.repositories.match_research import _baseline

    stored = {"state": "B", "estimated_goals": {"home": "1.62", "away": "1.05"},
              "information_cutoff": START.isoformat(), "quality": "good"}  # fmt: skip
    assert _baseline(stored).observation_window_end is None
    assert _baseline({**stored, "observation_window_end": END.isoformat()}) == Baseline(
        "B", None, None, _baseline(stored).estimated_goals, None, None, START, "good",
        None, END,
    )  # fmt: skip


def test_policy_version_identifies_the_window_rules():
    assert policy.TIMING_CLASSES == ("before", "within", "after", "unknown")
    assert policy.SMALL_CAPPED_TIMING_B == ("before", "within", "unknown")
    assert len(policy.POLICY_VERSION) == 16


# ------------------------------------------------------------- methodology
def test_methodology_explains_the_window_and_schedule_coverage():
    b = methodology.methodology_text("B")
    w = methodology.OBSERVATION_WINDOW_GUIDANCE
    assert w in b and w not in methodology.methodology_text("A")
    for phrase in (
        "not provider update times",
        "Neither timestamp proves",
        "both ends included",
        "at most 0.25",
        "not the same as uncertainty about the overall relative-market assessment",
        "market_incorporation_uncertain",
        "never allows a larger adjustment",
        "no market reaction, price movement or event-specific market impact",
    ):
        assert phrase in w, phrase
    for state in ("A", "B", "C"):
        text = methodology.methodology_text(state)
        assert methodology.SCHEDULE_COVERAGE_GUIDANCE in text
    s = methodology.SCHEDULE_COVERAGE_GUIDANCE
    for phrase in ("stored fixtures only", "not proof", "not confirmed actual rest",
                   "Do not reconstruct"):  # fmt: skip
        assert phrase in s
