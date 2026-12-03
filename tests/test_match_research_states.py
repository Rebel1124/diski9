"""CP9.2-C methodology: State A incremental adjustments versus State B relative
corrections to a market-implied baseline (owner clarification, 3 Dec 2026).

Synthetic examples follow the owner's illustration: the standalone impact of a leading
striker's absence is judged to be -0.30 estimated goals. State A: model 1.80, not in
the model, -0.30 -> 1.50. State B: the market-implied baseline already contains the
market's own view, so the correction is relative (1.65 -> -0.15, 1.50 -> 0.00,
1.35 -> +0.15; all reach 1.50).

These tests show the framework enforces the *structure* of the method (a stated
market assessment and rationale, zero for appropriate or uncertain pricing, the Small
cap on corrections of pre-capture or already-priced information, the usual evidence
and governance rules). They do not show that an assistant can identify real-world
market mispricing or generate a predictive edge; that is CP9.5 live validation.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.match_research.contracts import Baseline
from diski9.match_research.lifecycle import InMemoryRepository, LifecycleError, ResearchService
from diski9.match_research.projection import Freshness, build_research_input
from diski9.match_research.provider import FakeProvider
from diski9.match_research.validation import validate

from . import match_research_examples as X
from .match_research_examples import FRI, THU, category, effect, evidence, proposal, source
from .test_match_research_input_schema import FIX

POST_CAPTURE = "2026-12-11T10:45:00+00:00"  # after the 10:00 market capture


def market(home: float, away: float = 1.10) -> Baseline:
    sp = X.market_starting_point(home, away)
    return Baseline.from_starting_point(sp, information_cutoff=X.CAPTURE_B)


def striker(published=THU, incorporation="reflected", **kw):
    return evidence(
        "s1",
        "Harbour's leading striker is ruled out.",
        event_key="home:injury:leading-striker",
        sources=[source(published_at=published)],
        baseline_incorporation=incorporation,
        incorporation_basis=kw.pop(
            "basis", "announced before the price capture; the market has priced it to some extent"
        ),
        **kw,
    )


def b_effect(value, assessment, **kw):
    return effect(
        "home",
        value,
        "availability_quality",
        kw.pop("ids", ["s1"]),
        market_assessment=assessment,
        market_rationale=kw.pop(
            "rationale",
            "the striker's replacement is untested, so the market's reduction looks too small"
            if value < 0
            else "the market has marked Harbour down more than the absence warrants",
        ),
        **kw,
    )


def finals(o):
    return {s: o.preview.sides[s].final for s in ("home", "away")}


# 1 ---------------------------------------------------------------------------------
def test_state_a_incremental_adjustment():
    ev = [
        striker(
            incorporation="not_reflected", basis="injured after the model's cutoff", published=FRI
        )
    ]
    cat = category(
        "squad",
        home=-0.30,
        effects=[
            effect(
                "home",
                -0.30,
                "availability_quality",
                ["s1"],
                magnitude_basis="leading scorer; replacement has two league goals",
            )
        ],
    )
    o = validate(proposal("A", [cat], ev), X.ctx(X.baseline_a(1.80, 1.10)))
    assert o.kind == "proposal_accepted"
    assert finals(o)["home"] == Decimal("1.50")


# 2 ---------------------------------------------------------------------------------
def test_state_a_information_already_reflected_indirectly():
    ev = [
        striker(
            incorporation="reflected",
            basis="out for eight league matches; those results are in the model",
        )
    ]
    zero = category("squad", zero_reason_home="already_reflected")
    assert validate(proposal("A", [zero], ev), X.ctx(X.baseline_a(1.80, 1.10))).kind == (
        "proposal_accepted"
    )
    adj = category(
        "squad",
        home=-0.30,
        effects=[effect("home", -0.30, "availability_quality", ["s1"], magnitude_basis="m")],
    )
    o = validate(proposal("A", [adj], ev), X.ctx(X.baseline_a(1.80, 1.10)))
    assert "reflected_evidence_used" in o.codes()


def test_state_a_never_carries_market_assessments():
    ev = [striker(incorporation="not_reflected", published=FRI)]
    cat = category("squad", home=-0.10, effects=[b_effect(-0.10, "undercompensated")])
    o = validate(proposal("A", [cat], ev), X.ctx(X.baseline_a(1.80, 1.10)))
    assert "market_assessment_in_state_a" in o.codes()


# 3 ---------------------------------------------------------------------------------
def test_state_b_market_undercompensated():
    cat = category("squad", home=-0.15, effects=[b_effect(-0.15, "undercompensated")])
    o = validate(proposal("B", [cat], [striker()]), X.ctx(market(1.65)))
    assert o.kind == "proposal_accepted" and finals(o)["home"] == Decimal("1.50")


# 4 + 8 -----------------------------------------------------------------------------
def test_state_b_market_overcompensated_negative_news_positive_correction():
    cat = category("squad", home=0.15, effects=[b_effect(0.15, "overcompensated")])
    o = validate(proposal("B", [cat], [striker()]), X.ctx(market(1.35)))
    assert o.kind == "proposal_accepted" and finals(o)["home"] == Decimal("1.50")
    assert o.proposal.category("squad").effects[0].market_assessment == "overcompensated"


# 5 ---------------------------------------------------------------------------------
def test_state_b_appropriate_compensation_is_zero():
    zero = category("squad", zero_reason_home="market_priced_appropriately")
    o = validate(proposal("B", [zero], [striker()]), X.ctx(market(1.50)))
    assert o.kind == "proposal_accepted" and o.preview.unadjusted
    assert finals(o)["home"] == Decimal("1.50")
    cat = category("squad", home=-0.10, effects=[b_effect(-0.10, "appropriate")])
    o = validate(proposal("B", [cat], [striker()]), X.ctx(market(1.50)))
    assert "market_assessment_requires_zero" in o.codes()


# 6 ---------------------------------------------------------------------------------
def test_state_b_uncertain_incorporation_prefers_zero():
    ev = [striker(incorporation="uncertain", basis="unclear whether the price reflects it")]
    zero = category("squad", zero_reason_home="market_incorporation_uncertain")
    assert validate(proposal("B", [zero], ev), X.ctx(market(1.60))).kind == "proposal_accepted"
    cat = category("squad", home=-0.15, effects=[b_effect(-0.15, "uncertain")])
    assert (
        "market_assessment_requires_zero"
        in validate(proposal("B", [cat], ev), X.ctx(market(1.60))).codes()
    )


# 7 ---------------------------------------------------------------------------------
def test_state_b_material_information_after_capture():
    ev = [
        striker(
            published=POST_CAPTURE,
            incorporation="not_reflected",
            basis="announced after the price capture",
        )
    ]
    cat = category(
        "squad",
        home=-0.30,
        effects=[
            b_effect(
                -0.30,
                "undercompensated",
                magnitude_basis="leading scorer; untested replacement",
                rationale="the market-implied baseline predates the announcement",
            )
        ],
    )
    o = validate(proposal("B", [cat], ev), X.ctx(market(1.80)))
    assert o.kind == "proposal_accepted" and finals(o)["home"] == Decimal("1.50")
    # timing alone does not establish overcompensation: flagged for review
    over = category("squad", home=0.10, effects=[b_effect(0.10, "overcompensated")])
    o = validate(proposal("B", [over], ev), X.ctx(market(1.80)))
    assert "market_assessment_contrary_to_timing" in o.flag_codes()


# 9 ---------------------------------------------------------------------------------
def test_state_b_positive_news_negative_correction():
    ev = [
        evidence(
            "r1",
            "Harbour's captain returns from a month out.",
            event_key="home:return:captain",
            sources=[source(published_at=THU)],
            baseline_incorporation="reflected",
            incorporation_basis="announced before the capture",
        )
    ]
    cat = category(
        "squad",
        home=-0.10,
        effects=[
            effect(
                "home",
                -0.10,
                "availability_quality",
                ["r1"],
                market_assessment="overcompensated",
                market_rationale="he lacks match fitness; the market has credited his return too "
                "fully",
            )
        ],
    )
    assert validate(proposal("B", [cat], ev), X.ctx(market(1.70))).kind == "proposal_accepted"


# 10 --------------------------------------------------------------------------------
def test_confirmed_information_without_evidence_of_mispricing():
    ctx = X.ctx(market(1.60))
    no_assessment = category(
        "squad", home=-0.15, effects=[effect("home", -0.15, "availability_quality", ["s1"])]
    )
    o = validate(proposal("B", [no_assessment], [striker()]), ctx)
    assert {"market_assessment_missing", "market_rationale_missing"} <= o.codes()
    # applying the full standalone impact to a market baseline is beyond the Small cap
    full = category(
        "squad",
        home=-0.30,
        effects=[b_effect(-0.30, "undercompensated", magnitude_basis="standalone impact")],
    )
    o = validate(proposal("B", [full], [striker()]), ctx)
    assert "band_requirement_unmet:moderate" in o.codes()
    assert "already reflects" in " ".join(r.text for r in o.reasons)
    # the defensible answer without evidence of mispricing
    zero = category("squad", zero_reason_home="market_incorporation_uncertain")
    assert validate(proposal("B", [zero], [striker()]), ctx).kind == "proposal_accepted"


# 11-14 -----------------------------------------------------------------------------
def _service(baseline):
    svc = ResearchService(InMemoryRepository())
    inp = build_research_input(FIX, baseline, X.AS_OF, freshness=Freshness(None, None))
    run = svc.start(
        user_id="u1",
        assistant="lucy",
        origin="text",
        context=X.ctx(baseline),
        research_input=inp,
        provider={"provider": "fake", "model": "m"},
        requested_at=X.AS_OF,
    )
    return svc, run


@pytest.mark.parametrize("state", ["A", "B"])
def test_market_comparison_only_after_seal_for_states_a_and_b(state):
    baseline = X.baseline_a(1.80, 1.10) if state == "A" else market(1.65)
    output = (
        proposal(
            "A",
            [
                category(
                    "squad",
                    home=-0.30,
                    effects=[
                        effect("home", -0.30, "availability_quality", ["s1"], magnitude_basis="m")
                    ],
                )
            ],
            [striker(incorporation="not_reflected", published=FRI)],
        )
        if state == "A"
        else proposal(
            "B",
            [category("squad", home=-0.15, effects=[b_effect(-0.15, "undercompensated")])],
            [striker()],
        )
    )
    svc, run = _service(baseline)
    assert not svc.market_comparison_allowed(run.id)
    with pytest.raises(LifecycleError):
        svc.reveal_market(run.id, at=X.AS_OF)
    done = svc.execute(run.id, FakeProvider(output), completed_at=X.AS_OF + timedelta(minutes=2))
    assert done.actionable and svc.market_comparison_allowed(run.id)
    # the provider never saw prices
    assert "consensus" not in repr(done.research_input) and "odds" not in repr(done.research_input)


def test_state_c_has_no_numbers_comparison_or_model_ev():
    svc, run = _service(X.baseline_c())
    done = svc.execute(
        run.id, FakeProvider(X.ex7_no_baseline()), completed_at=X.AS_OF + timedelta(minutes=2)
    )
    assert done.status == "succeeded" and not done.actionable
    assert done.outcome.preview is None and done.record["proposal"]["categories"][1]["home"] is None
    assert not svc.market_comparison_allowed(run.id)
    with pytest.raises(LifecycleError):
        svc.reveal_market(run.id, at=X.AS_OF + timedelta(minutes=5))


def test_state_b_original_record_preserved_after_reveal_and_revision():
    svc, run = _service(market(1.65))
    output = proposal(
        "B",
        [category("squad", home=-0.15, effects=[b_effect(-0.15, "undercompensated")])],
        [striker()],
    )
    done = svc.execute(run.id, FakeProvider(output), completed_at=X.AS_OF + timedelta(minutes=2))
    seal, record = done.record_hash, done.record
    svc.reveal_market(run.id, at=X.AS_OF + timedelta(minutes=3))
    revised = proposal(
        "B",
        [category("squad", home=-0.10, effects=[b_effect(-0.10, "undercompensated")])],
        [striker()],
    )
    rev = svc.propose_revision(
        run.id,
        revised,
        reason="reconsidered after the comparison",
        proposed_by_kind="user",
        proposed_by="u1",
        at=X.AS_OF + timedelta(minutes=10),
    )
    assert rev.revised_after_reveal
    svc.decide_revision(
        run.id, 1, user_id="u1", decision="approved", at=X.AS_OF + timedelta(minutes=11)
    )
    stored = svc.repo.get(run.id)
    assert stored.record == record and stored.record_hash == seal
    cur = svc.current_proposal(run.id)
    assert cur.source == "revision" and cur.revised_after_reveal
    assert svc.verify(run.id) == []
