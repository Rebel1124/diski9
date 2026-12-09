"""CP9.2-A: validation boundaries, governance, double counting, temporal rules,
malformed input, deterministic calculation and the no-clamping guarantee."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from diski9.app import lab
from diski9.match_research import calculation
from diski9.match_research.contracts import Baseline, StructureError, parse_proposal
from diski9.match_research.framework import RESEARCH_KEYS
from diski9.match_research.validation import KINDS, Outcome, validate

from . import match_research_examples as X
from .match_research_examples import (
    FRI,
    THU,
    category,
    effect,
    evidence,
    journalist,
    proposal,
    source,
)

A = X.ctx(X.baseline_a())


def one(value, key="squad", side="home", ev=None, mechanism=None, state="A", **effect_kw):
    """A proposal with a single effect backed by ``ev`` (default: confirmed official)."""
    ev = ev or [evidence("e1", "A first-choice player is ruled out.", categories=[key])]
    mech = (
        mechanism
        or {
            "context": "form_trend",
            "squad": "availability_quality",
            "fitness": "fatigue_rotation",
            "tactics": "tactical_setup",
            "conditions": "weather_pitch",
        }[key]
    )
    kw = {side: value}
    cat = category(
        key, **kw, effects=[effect(side, value, mech, [e["id"] for e in ev], **effect_kw)]
    )
    return proposal(state, [cat], ev)


def run(raw, context=A) -> Outcome:
    return validate(raw, context)


# --------------------------------------------------------------- governance bands (D8)
@pytest.mark.parametrize(
    ("value", "impact", "basis", "kind", "codes"),
    [
        (0.25, "low", None, "proposal_accepted", set()),  # Small: impact not required
        (0.30, "low", "m", "proposal_rejected", {"band_requirement_unmet:moderate"}),
        (0.30, "medium", None, "proposal_rejected", {"magnitude_basis_missing"}),
        (0.30, "medium", "m", "proposal_accepted", set()),
        (0.50, "medium", "m", "proposal_accepted", set()),
        (0.55, "medium", "m", "proposal_accepted", set()),  # confirmed + high fact
        (1.00, "medium", "m", "proposal_accepted", set()),
    ],
)
def test_band_edges(value, impact, basis, kind, codes):
    ev = [evidence("e1", "Striker ruled out.", impact_confidence=impact)]
    kw = {"magnitude_basis": basis} if basis else {}
    o = run(one(value, ev=ev, **kw))
    assert o.kind == kind and o.codes() == codes


def test_substantial_needs_high_fact_confidence_or_two_independent_reports():
    ev = [evidence("e1", "Striker ruled out.", fact_confidence="medium")]
    o = run(one(0.55, ev=ev, magnitude_basis="m"))
    assert o.codes() == {"band_requirement_unmet:substantial"}
    two = [
        evidence(
            "e1",
            "Striker ruled out, two reports.",
            evidence_class="credible_report",
            sources=[journalist(1), journalist(2)],
            credibility_tier=2,
        )
    ]
    assert run(one(0.55, ev=two, magnitude_basis="m")).kind == "proposal_accepted"


def test_exceptional_adjustment_requirements():
    ev = [evidence("e1", "Both first-choice centre-backs ruled out.", impact_confidence="high")]
    ok = one(
        -1.20,
        ev=ev,
        magnitude_basis="both centre-backs, replacements untested",
        exceptional_justification="confirmed loss of the whole first-choice defence",
    )
    ok["exceptional"] = True
    assert run(ok).kind == "proposal_accepted"
    undeclared = dict(ok, exceptional=False)
    assert "exceptional_not_declared" in run(undeclared).codes()
    no_just = one(-1.20, ev=ev, magnitude_basis="m")
    no_just["exceptional"] = True
    assert "exceptional_justification_missing" in run(no_just).codes()
    medium = [evidence("e1", "Defence ruled out.", impact_confidence="medium")]
    weak = one(-1.20, ev=medium, magnitude_basis="m", exceptional_justification="j")
    weak["exceptional"] = True
    assert "band_requirement_unmet:exceptional" in run(weak).codes()
    reported = [
        evidence(
            "e1",
            "Defence ruled out (reported).",
            evidence_class="credible_report",
            sources=[journalist(1), journalist(2)],
            credibility_tier=2,
            impact_confidence="high",
        )
    ]
    rep = one(-1.20, ev=reported, magnitude_basis="m", exceptional_justification="j")
    rep["exceptional"] = True
    assert "band_requirement_unmet:exceptional" in run(rep).codes()


def test_match_context_cannot_exceed_one_goal():
    ev = [evidence("e1", "Form.", categories=["context"], claim_type="results_standings_h2h")]
    o = run(one(1.05, key="context", ev=ev))
    assert {"outside_category_limit", "effect_outside_category_limit"} <= o.codes()


def test_unused_exceptional_declaration_is_only_a_flag():
    raw = one(0.15)
    raw["exceptional"] = True
    o = run(raw)
    assert o.kind == "proposal_accepted" and "exceptional_flag_unused" in o.flag_codes()


# ------------------------------------------------- conservative Small caps (D5)
@pytest.mark.parametrize(
    ("overrides", "why"),
    [
        ({"baseline_incorporation": "uncertain"}, "baseline incorporation uncertain"),
        ({"sources": [source(published_at=None)], "event_date": None}, "undated evidence"),
    ],
)
def test_small_band_caps(overrides, why):
    ev = [evidence("e1", "Player ruled out.", **overrides)]
    assert run(one(0.25, ev=ev)).kind == "proposal_accepted"  # a maximum, not an allowance
    o = run(one(0.30, ev=ev, magnitude_basis="m"))
    assert o.codes() == {"band_requirement_unmet:moderate"} and why in o.reasons[0].text


def test_state_b_pre_capture_cap_and_post_capture_allowed():
    b = X.ctx(X.baseline_b())
    mk = {"market_assessment": "undercompensated", "market_rationale": "r"}
    pre = [evidence("e1", "Doubt reported before capture.", sources=[source(published_at=THU)])]
    assert run(one(0.25, ev=pre, state="B", **mk), b).kind == "proposal_accepted"
    o = run(one(0.30, ev=pre, state="B", magnitude_basis="m", **mk), b)
    assert "band_requirement_unmet:moderate" in o.codes()
    post = [
        evidence(
            "e1",
            "Ruled out after capture.",
            sources=[source(published_at=FRI[:11] + "11:00:00+00:00")],
        )
    ]
    o = run(one(0.30, ev=post, state="B", magnitude_basis="m", **mk), b)
    assert o.kind == "proposal_accepted"


def test_irrelevant_evidence_cannot_justify_a_number():
    ev = [evidence("e1", "A player at another club is injured.", fixture_relevant=False)]
    assert "irrelevant_evidence_used" in run(one(0.10, ev=ev)).codes()


def test_missing_incorporation_basis_is_rejected():
    ev = [evidence("e1", "Ruled out.", incorporation_basis=None)]
    assert "incorporation_basis_missing" in run(one(0.10, ev=ev)).codes()


# -------------------------------------------------------- credibility and corroboration
def test_confirmed_needs_tier1_or_two_independent_tier2():
    one_paper = [
        evidence("e1", "Ruled out.", sources=[journalist(1)], credibility_tier=2)
    ]  # class confirmed
    o = run(one(0.10, ev=one_paper))
    assert "class_inconsistent_with_sources" in o.codes()
    two = [evidence("e1", "Ruled out.", sources=[journalist(1), journalist(2)], credibility_tier=2)]
    assert run(one(0.10, ev=two)).kind == "proposal_accepted"


def test_syndicated_and_same_origin_reports_are_not_independent():
    synd = [
        evidence(
            "e1",
            "Ruled out.",
            sources=[
                journalist(1, derived_from="Press Agency report"),
                journalist(2, derived_from="press agency report "),
            ],
            credibility_tier=2,
        )
    ]
    assert "class_inconsistent_with_sources" in run(one(0.10, ev=synd)).codes()
    same_domain = [
        evidence(
            "e1",
            "Ruled out.",
            sources=[
                source("https://paper1.example/a", "Paper", "journalist_publication"),
                source("https://www.paper1.example/b", "Paper", "journalist_publication"),
            ],
            credibility_tier=2,
        )
    ]
    assert "class_inconsistent_with_sources" in run(one(0.10, ev=same_domain)).codes()


def test_claim_relative_tier_for_statistics():
    ev = [
        evidence(
            "e1",
            "Won the last four league matches after the cutoff.",
            claim_type="results_standings_h2h",
            categories=["context"],
            sources=[source("https://stats.example/r", "Stats", "statistics_provider", FRI)],
        )
    ]
    assert run(one(0.10, key="context", ev=ev)).kind == "proposal_accepted"  # Tier 1 for results
    inj = [
        evidence(
            "e1",
            "Injury tracker lists the striker out.",
            sources=[source("https://stats.example/i", "Stats", "statistics_provider", FRI)],
            credibility_tier=3,
        )
    ]
    assert "class_inconsistent_with_sources" in run(one(0.10, ev=inj)).codes()  # Tier 3


def test_stated_tier_upgrade_never_relaxes_governance():
    ev = [
        evidence(
            "e1",
            "Fan forum says the striker is out.",
            evidence_class="credible_report",
            sources=[source("https://reddit.com/r/x/1", "Forum", "journalist_publication", FRI)],
            credibility_tier=1,
        )
    ]
    o = run(one(0.10, ev=ev))
    assert "tier4_only_support" in o.codes()
    assert {"credibility_upgrade_not_applied", "credibility_note_missing"} <= o.flag_codes()


def test_unresolved_conflict_requires_conflicting_class():
    ev = [
        evidence("e1", "Fit.", conflicts_with=["e2"]),
        evidence(
            "e2", "Not fit.", evidence_class="speculative_or_conflicting", conflicts_with=["e1"]
        ),
    ]
    raw = proposal(
        "A",
        [
            category(
                "squad", home=0.10, effects=[effect("home", 0.10, "availability_quality", ["e1"])]
            )
        ],
        ev,
    )
    assert "class_inconsistent_with_sources" in run(raw).codes()
    ev[0]["conflict_resolution"] = "the later club statement supersedes the earlier rumour"
    assert run(raw).kind == "proposal_accepted"


def test_fact_and_impact_confidence_are_separate():
    ev = [evidence("e1", "Ruled out.", fact_confidence="high", impact_confidence="low")]
    o = run(one(0.30, ev=ev, magnitude_basis="m"))
    assert "impact confidence low" in o.reasons[0].text


# ---------------------------------------------------------------- freshness (D7)
def test_stale_evidence_needs_an_applicability_note():
    old = "2026-12-05T09:00:00+00:00"  # six days before research: outside the 72 h window
    ev = [evidence("e1", "Ruled out last week.", sources=[source(published_at=old)])]
    assert "stale_evidence_used" in run(one(0.10, ev=ev)).codes()
    ev[0]["applicability_note"] = "long-term injury; no return date and no later update"
    assert run(one(0.10, ev=ev)).kind == "proposal_accepted"
    # tactics has a 30-day window, so the same date is fresh there
    tac = [
        evidence(
            "e1",
            "New manager's system.",
            categories=["tactics"],
            claim_type="tactical",
            sources=[source(published_at=old)],
        )
    ]
    assert run(one(0.10, key="tactics", ev=tac)).kind == "proposal_accepted"


def test_weather_must_concern_the_match_location_and_kickoff():
    def wx(**kw):
        base = {
            "claim_type": "weather",
            "categories": ["conditions"],
            "team": "both",
            "event_date": "2026-12-12",
            "relevance_note": "forecast for the stadium at the 15:00 kickoff",
            "sources": [
                source("https://weather.example/f", "Weather Service", "specialist_authority", FRI)
            ],
        }
        base.update(kw)
        return [evidence("e1", "Heavy rain and strong wind forecast.", **base)]

    assert run(one(-0.10, key="conditions", ev=wx())).kind == "proposal_accepted"
    assert (
        "stale_evidence_used"
        in run(one(-0.10, key="conditions", ev=wx(relevance_note=None))).codes()
    )
    assert (
        "stale_evidence_used"
        in run(one(-0.10, key="conditions", ev=wx(event_date="2026-12-15"))).codes()
    )
    old = wx(
        sources=[
            source(
                "https://weather.example/f",
                "W",
                "specialist_authority",
                "2026-12-07T09:00:00+00:00",
            )
        ]
    )
    assert "stale_evidence_used" in run(one(-0.10, key="conditions", ev=old)).codes()


# --------------------------------------------- double counting and opposing effects
def _event(cls="confirmed", sources=None, tier=1):
    return evidence(
        "e1",
        "Captain suspended.",
        team="away",
        categories=["squad", "tactics"],
        event_key="away:suspension",
        evidence_class=cls,
        sources=sources or [source()],
        credibility_tier=tier,
    )


def test_splitting_an_event_cannot_bypass_the_band():
    ev = [_event("credible_report", [journalist(1)], 2)]  # good for Moderate, not Substantial
    raw = proposal(
        "A",
        [
            category(
                "squad",
                home=0.30,
                effects=[effect("home", 0.30, "availability_quality", ["e1"], magnitude_basis="m")],
            ),
            category(
                "tactics",
                home=0.30,
                effects=[
                    effect(
                        "home",
                        0.30,
                        "tactical_setup",
                        ["e1"],
                        relation="distinct_incremental",
                        distinct_effect="formation change",
                        magnitude_basis="m",
                    )
                ],
            ),
        ],
        ev,
    )
    o = run(raw)
    assert o.codes() == {"event_group_band_unmet:substantial"}  # each 0.30 alone is fine


def test_opposite_effects_of_one_event_do_not_cancel():
    ev = [_event(tier=1)]  # confirmed, impact medium: up to Substantial
    raw = proposal(
        "A",
        [
            category(
                "squad",
                home=0.60,
                effects=[effect("home", 0.60, "availability_quality", ["e1"], magnitude_basis="m")],
            ),
            category(
                "tactics",
                home=-0.60,
                effects=[
                    effect(
                        "home",
                        -0.60,
                        "tactical_setup",
                        ["e1"],
                        relation="distinct_incremental",
                        distinct_effect="deeper block",
                        magnitude_basis="m",
                    )
                ],
            ),
        ],
        ev,
    )
    o = run(raw)
    assert "event_group_band_unmet:exceptional" in o.codes()  # 1.20 combined, net 0.00
    assert "offsetting_adjustments" in o.flag_codes()


def test_opposing_effects_within_one_category_are_checked_individually():
    ev = [
        evidence("e1", "Striker out.", impact_confidence="medium"),
        evidence("e2", "New winger signed.", event_key="event-e2", impact_confidence="medium"),
    ]
    raw = proposal(
        "A",
        [
            category(
                "squad",
                home=0.10,
                effects=[
                    effect(
                        "home",
                        1.20,
                        "availability_quality",
                        ["e1"],
                        magnitude_basis="m",
                        exceptional_justification="j",
                    ),
                    effect("home", -1.10, "availability_quality", ["e2"], magnitude_basis="m"),
                ],
            )
        ],
        ev,
        exceptional=True,
    )
    o = run(raw)
    assert "band_requirement_unmet:exceptional" in o.codes()  # net 0.10 does not hide 1.20


def test_effect_larger_than_category_limit_rejected_even_if_net_fits():
    ev = [evidence("e1", "x"), evidence("e2", "y", event_key="k2")]
    raw = proposal(
        "A",
        [
            category(
                "squad",
                home=0.50,
                effects=[
                    effect("home", 2.50, "availability_quality", ["e1"]),
                    effect("home", -2.00, "availability_quality", ["e2"]),
                ],
            )
        ],
        ev,
    )
    assert "effect_outside_category_limit" in run(raw).codes()


def test_event_affecting_both_teams_needs_each_impact_justified():
    ev = [
        evidence(
            "e1",
            "Heavy pitch after flooding.",
            team="both",
            categories=["conditions"],
            claim_type="conditions",
            event_key="both:pitch",
        )
    ]
    raw = proposal(
        "A",
        [
            category(
                "conditions",
                home=-0.10,
                away=-0.10,
                effects=[
                    effect("home", -0.10, "weather_pitch", ["e1"]),
                    effect("away", -0.10, "weather_pitch", ["e1"]),
                ],
            )
        ],
        ev,
    )
    assert run(raw).kind == "proposal_accepted"
    raw["categories"][4]["effects"][1]["relation"] = "distinct_incremental"
    assert "event_without_primary" in run(raw).codes()  # away needs its own primary


def test_distinct_effect_text_required():
    ev = [_event()]
    raw = proposal(
        "A",
        [
            category(
                "squad", home=0.10, effects=[effect("home", 0.10, "availability_quality", ["e1"])]
            ),
            category(
                "tactics",
                home=0.05,
                effects=[
                    effect("home", 0.05, "tactical_setup", ["e1"], relation="distinct_incremental")
                ],
            ),
        ],
        ev,
    )
    assert "distinct_effect_missing" in run(raw).codes()


# ------------------------------------------------------------ aggregate plausibility
def test_aggregate_flags_never_block():
    ev = [
        evidence("e1", "a", impact_confidence="medium"),
        evidence("e2", "b", event_key="k2", categories=["fitness"], claim_type="fitness_schedule"),
    ]
    raw = proposal(
        "A",
        [
            category(
                "squad",
                home=0.40,
                effects=[effect("home", 0.40, "availability_quality", ["e1"], magnitude_basis="m")],
            ),
            category(
                "fitness", home=0.25, effects=[effect("home", 0.25, "fatigue_rotation", ["e2"])]
            ),
        ],
        ev,
    )
    o = run(raw)
    assert o.kind == "proposal_accepted" and "aggregate_substantial" in o.flag_codes()


# -------------------------------------------------- final estimated goals (no clipping)
def test_final_below_zero_is_rejected_not_clipped():
    ctx = X.ctx(X.baseline_a(0.30, 1.10))
    o = run(one(-0.40, magnitude_basis="m"), ctx)
    assert o.kind == "proposal_rejected" and "final_outside_0_10" in o.codes()
    assert o.preview is None
    assert o.rejected_proposal.category("squad").home == Decimal("-0.4")


def test_final_above_ten_is_rejected():
    ctx = X.ctx(X.baseline_a(9.50, 1.0))
    ev = [evidence("e1", "x", impact_confidence="high")]
    o = run(one(0.60, ev=ev, magnitude_basis="m"), ctx)
    assert "final_outside_0_10" in o.codes()


def test_preview_refuses_invalid_scenarios_and_state_c():
    with pytest.raises(ValueError):
        calculation.preview(X.baseline_c(), {})
    vals = {k: {"home": Decimal(0), "away": Decimal(0)} for k in RESEARCH_KEYS}
    vals["squad"]["home"] = Decimal("-2.00")
    with pytest.raises(ValueError):
        calculation.preview(X.baseline_a(1.0, 1.0), vals)


# ------------------------------------------------------------- malformed and states
@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda p: p["categories"].pop(), "missing_category"),
        (lambda p: p["categories"].append(category("squad")), "duplicate_category"),
        (lambda p: p["categories"].append(category("manual")), "section_d_present"),
        (lambda p: p.update(probabilities={"home": 0.5}), "unknown_field"),
        (lambda p: p.update(expected_value=0.1), "unknown_field"),
        (lambda p: p["categories"][1].update(home=True), "wrong_type"),
        (lambda p: p["categories"][1].update(home="lots"), "wrong_type"),
        (lambda p: p["categories"][1].update(home=float("nan")), "wrong_type"),
        (lambda p: p.pop("summary"), "missing_field"),
        (lambda p: p["evidence"][0].update(published="x"), "unknown_field"),
        (lambda p: p["evidence"][0]["sources"][0].update(published_at="yesterday"), "bad_date"),
        (
            lambda p: p["evidence"][0]["sources"][0].update(published_at="2026-12-10T10:00:00"),
            "bad_date",
        ),
        (lambda p: p["evidence"][0].update(evidence_class="certain"), "bad_value"),
        (lambda p: p["evidence"][0].update(credibility_tier=0), "bad_value"),
        (lambda p: p["evidence"][0].update(sources=[]), "missing_field"),
        (lambda p: p["evidence"][0].update(claim="x" * 1201), "field_too_long"),  # > 3x guideline
        (lambda p: p["evidence"].append(dict(p["evidence"][0])), "duplicate_evidence_id"),
        (
            lambda p: p["categories"][1]["effects"][0].update(evidence_ids=["e9"]),
            "unknown_evidence_ref",
        ),
        (lambda p: p["categories"][1]["effects"][0].update(mechanism="weather_pitch"), "bad_value"),
        (lambda p: p.update(state="D"), "bad_value"),
    ],
)
def test_malformed_output_is_invalid(mutate, code):
    raw = one(0.10)
    mutate(raw)
    o = run(raw)
    assert o.kind == "output_invalid" and code in o.codes()
    assert o.findings == () and o.preview is None
    with pytest.raises(StructureError):
        parse_proposal(raw)


def test_non_object_output_is_invalid():
    assert run(["not", "an", "object"]).kind == "output_invalid"
    assert run(None).kind == "output_invalid"


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda p: p["categories"][1].update(home=0.07), "off_step"),
        (lambda p: p["categories"][1].update(home=2.05), "outside_category_limit"),
        (lambda p: p["categories"][1].update(home=0.15), "effects_do_not_sum"),
        (lambda p: p["categories"][1].update(direction_home="down"), "direction_mismatch"),
        (lambda p: p["categories"][2].update(zero_reason_home=None), "zero_without_reason"),
        (
            lambda p: p["categories"][1].update(zero_reason_home="immaterial"),
            "zero_reason_on_nonzero",
        ),
        (lambda p: p["categories"][2].update(home=None), "numbers_missing"),
        (lambda p: p["categories"][1]["effects"][0].update(value=0), "zero_effect"),
        (lambda p: p["evidence"][0].update(categories=["fitness"]), "evidence_category_mismatch"),
        (lambda p: p.update(state="B"), "baseline_mismatch"),
    ],
)
def test_numerically_invalid_proposals_are_rejected_with_findings_kept(mutate, code):
    raw = one(0.10)
    mutate(raw)
    o = run(raw)
    assert o.kind == "proposal_rejected" and code in o.codes()
    assert not o.actionable and o.preview is None and o.proposal is None
    assert [e.id for e in o.findings] == ["e1"]


def test_research_after_kickoff_is_rejected():
    o = run(one(0.10), X.ctx(X.baseline_a(), as_of=X.KICKOFF + timedelta(minutes=1)))
    assert "research_after_kickoff" in o.codes()


@pytest.mark.parametrize(
    ("sources", "event_date", "code"),
    [
        ([source(published_at="2026-12-12T16:00:00+00:00")], None, "post_kickoff"),
        ([source(published_at=FRI)], "2026-12-13", "post_kickoff"),
        ([source("https://www.oddschecker.com/x", "Odds", "unknown", FRI)], None, "blocked_domain"),
        ([source(published_at="2026-12-11T11:45:00+00:00")], None, "implausible_date"),
    ],
)
def test_excluded_evidence_is_withheld_and_cannot_support(sources, event_date, code):
    ev = [evidence("e1", "Something.", sources=sources, event_date=event_date)]
    o = run(one(0.10, ev=ev))
    assert o.kind == "proposal_rejected" and "excluded_evidence_used" in o.codes()
    assert o.findings == () and [r.code for r in o.excluded] == [code]
    if code == "post_kickoff":
        assert "post_match_information_found" in o.flag_codes()


def test_unavailable_evidence_cannot_support():
    ev = [evidence("e1", "No information found.", evidence_class="unavailable", sources=[])]
    assert "unavailable_evidence_used" in run(one(0.10, ev=ev)).codes()


def test_state_c_rejects_effects_even_without_values():
    raw = X.ex7_no_baseline()
    raw["categories"][1]["effects"] = [effect("home", -0.2, "availability_quality", ["e12"])]
    o = run(raw, X.ctx(X.baseline_c()))
    assert o.codes() == {"numbers_in_state_c"}


def test_outcome_kinds_and_failed_operations():
    assert set(KINDS) == {
        "proposal_accepted",
        "qualitative_accepted",
        "proposal_rejected",
        "output_invalid",
        "research_failed",
    }
    f = Outcome.failed("timeout", "the research call exceeded 180 s")
    assert f.kind == "research_failed" and not f.actionable
    assert f.preview is None and f.proposal is None and f.findings == ()


def test_baseline_contracts():
    with pytest.raises(ValueError):
        Baseline("C", None, None, {"home": Decimal("1"), "away": Decimal("1")}, None, None, None)
    with pytest.raises(ValueError):
        Baseline("A", "model", "x", None, None, None, None)
    with pytest.raises(ValueError):
        Baseline(
            "A", "model", "x", {"home": Decimal("1.234"), "away": Decimal("1")}, None, None, None
        )
    view = X.baseline_a().research_view()
    assert set(view) == {
        "state",
        "source",
        "estimated_goals",
        "probabilities",
        "information_cutoff",
        "incorporates",
    }


# ------------------------------------------------------------------ property tests
steps = st.integers(min_value=-40, max_value=40).map(lambda n: Decimal(n) * Decimal("0.05"))
ctx_steps = st.integers(min_value=-20, max_value=20).map(lambda n: Decimal(n) * Decimal("0.05"))
bases = st.integers(min_value=0, max_value=600).map(lambda n: Decimal(n) / 100)


@settings(max_examples=150, deadline=None)
@given(
    hb=bases,
    ab=bases,
    vals=st.fixed_dictionaries(
        {
            k: st.tuples(
                ctx_steps if k == "context" else steps, ctx_steps if k == "context" else steps
            )
            for k in RESEARCH_KEYS
        }
    ),
)
def test_deterministic_calculation_matches_match_lab(hb, ab, vals):
    values = {k: {"home": h, "away": a} for k, (h, a) in vals.items()}
    sides = calculation.finals({"home": hb, "away": ab}, values)
    state = lab.new_state()
    state["context"] = {
        "home": float(values["context"]["home"]),
        "away": float(values["context"]["away"]),
    }
    for k in RESEARCH_KEYS[1:]:
        state["cats"][k] = {"home": float(values[k]["home"]), "away": float(values[k]["away"])}
    b = lab.breakdown({"home": float(hb), "away": float(ab)}, state)
    for s in ("home", "away"):
        assert float(sides[s].final) == pytest.approx(b[s]["raw"], abs=1e-9)
        if calculation.in_range(sides[s].final):
            assert float(sides[s].final) == pytest.approx(b[s]["final"], abs=1e-9)
    if all(calculation.in_range(p.final) for p in sides.values()):
        baseline = Baseline("A", "model", "m", {"home": hb, "away": ab}, None, None, None)
        p = calculation.preview(baseline, values)
        expected = lab.adjusted_probabilities(
            {"home": float(sides["home"].final), "away": float(sides["away"].final)}
        )
        if not p.unadjusted:
            assert p.probabilities == expected


@settings(max_examples=150, deadline=None)
@given(value=st.decimals(min_value=-3, max_value=3, places=2, allow_nan=False))
def test_validator_never_alters_proposed_values(value):
    o = run(one(float(value), magnitude_basis="m", exceptional_justification="j"))
    kept = o.proposal or o.rejected_proposal
    if kept is not None:
        assert kept.category("squad").home == Decimal(str(float(value)))
        assert kept.category("squad").effects[0].value == Decimal(str(float(value)))
    if o.kind != "proposal_accepted":
        assert o.preview is None


@settings(max_examples=60, deadline=None)
@given(
    extra=st.dictionaries(
        st.sampled_from(
            [
                "consensus",
                "odds",
                "bookmakers",
                "payout",
                "expected_value",
                "edge",
                "max_abs_residual",
                "markets_used",
                "context",
                "prices",
            ]
        ),
        st.floats(1.01, 50),
        min_size=1,
    )
)
def test_research_view_never_carries_market_keys(extra):
    for state_sp in (
        X.market_starting_point(),
        {
            "source": "model",
            "label": "m",
            "estimated_goals": {"home": 1.4, "away": 1.1},
            "probabilities": {},
        },
    ):
        sp = {**state_sp, **extra}
        view = Baseline.from_starting_point(sp, information_cutoff=X.CAPTURE_B).research_view()
        flat = repr(view).lower()
        for k in extra:
            assert f"'{k}'" not in flat
        if sp["source"] == "market":
            assert "probabilities" not in view
