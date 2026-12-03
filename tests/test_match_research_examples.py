"""CP9.2-A: the seven worked examples of the CP9.2 design (§16) as golden fixtures.

Structural validation shows that each number is backed by evidence of the required
kind and that the arithmetic is valid. It does not establish that a claim is true or
that an adjustment is empirically correct.
"""

from __future__ import annotations

from decimal import Decimal

from diski9.match_research.validation import validate

from . import match_research_examples as X


def pct(o, key):
    return round(o.preview.probabilities[key] * 100, 1)


def finals(o):
    return {s: o.preview.sides[s].final for s in ("home", "away")}


# 16.1 ------------------------------------------------------------------------------
def test_confirmed_injury_small_adjustment_accepted():
    o = validate(X.ex1_confirmed_injury(), X.ctx(X.baseline_a()))
    assert o.kind == "proposal_accepted" and o.actionable
    assert finals(o) == {"home": Decimal("1.33"), "away": Decimal("1.12")}
    assert (pct(o, "home"), pct(o, "draw"), pct(o, "away")) == (41.5, 27.1, 31.4)
    assert (pct(o, "btts_yes"), pct(o, "over")) == (49.6, 44.3)
    # the original baseline is preserved alongside the scenario
    assert round(o.preview.baseline_probabilities["home"] * 100, 1) == 45.4
    assert o.preview.label == "proposed scenario"


def test_confirmed_injury_does_not_establish_a_large_impact():
    o = validate(
        X.ex1_confirmed_injury(-0.60, magnitude_basis="key striker"), X.ctx(X.baseline_a())
    )
    assert o.kind == "proposal_rejected" and not o.actionable
    assert o.codes() == {"band_requirement_unmet:substantial"}
    assert "impact confidence low" in o.reasons[0].text
    # rejected, not reduced: diagnostics keep the proposed value, nothing is previewed
    assert o.preview is None and o.proposal is None
    assert o.rejected_proposal.category("squad").home == Decimal("-0.6")
    assert [e.id for e in o.findings] == ["e1"]  # the factual finding stays available


# 16.2 ------------------------------------------------------------------------------
def test_one_event_two_categories_with_distinct_effects():
    o = validate(X.ex2_event_two_categories(), X.ctx(X.baseline_a(1.60, 1.24)))
    assert o.kind == "proposal_accepted"
    assert finals(o) == {"home": Decimal("1.65"), "away": Decimal("1.19")}
    assert (pct(o, "home"), pct(o, "draw"), pct(o, "away")) == (48.1, 24.3, 27.6)
    assert (pct(o, "btts_yes"), pct(o, "over")) == (56.2, 54.0)


def test_same_event_counted_twice_is_rejected():
    o = validate(
        X.ex2_event_two_categories(split_double_count=True), X.ctx(X.baseline_a(1.6, 1.24))
    )
    assert o.kind == "proposal_rejected"
    assert "shared_event_without_distinct_effect" in o.codes()


# 16.3 ------------------------------------------------------------------------------
def test_conflicting_team_news_gives_zero_and_preserves_the_conflict():
    o = validate(X.ex3_conflicting_news(), X.ctx(X.baseline_a()))
    assert o.kind == "proposal_accepted" and o.preview.unadjusted
    squad = o.proposal.category("squad")
    assert squad.away == 0 and squad.zero_reason_away == "conflicting_evidence"
    assert squad.direction_away == "unclear"
    by_id = {e.id: e for e in o.findings}
    assert by_id["e4"].conflicts_with == ("e5",) and by_id["e5"].conflicts_with == ("e4",)


def test_conflict_resolved_by_a_fan_account_is_rejected():
    o = validate(X.ex3_conflicting_news(use_fan_account=True), X.ctx(X.baseline_a()))
    assert o.kind == "proposal_rejected"
    assert {"tier4_only_support", "class_inconsistent_with_sources"} <= o.codes()


# 16.4 ------------------------------------------------------------------------------
def test_information_already_in_the_baseline_gives_zero():
    o = validate(X.ex4_already_reflected(), X.ctx(X.baseline_a()))
    assert o.kind == "proposal_accepted" and o.preview.unadjusted
    assert o.proposal.category("context").zero_reason_away == "already_reflected"
    # published after the cutoff, yet reflected: publication date alone is not decisive
    e8 = next(e for e in o.findings if e.id == "e8")
    assert e8.baseline_incorporation == "reflected"
    assert not o.flags


def test_reflected_evidence_cannot_generate_an_adjustment():
    o = validate(X.ex4_already_reflected(use_reflected=True), X.ctx(X.baseline_a()))
    assert o.kind == "proposal_rejected"
    assert "reflected_evidence_used" in o.codes()


# 16.5 ------------------------------------------------------------------------------
def test_all_five_adjustments_zero_is_a_valid_complete_result():
    b = X.baseline_a()
    o = validate(X.ex5_all_zero(), X.ctx(b))
    assert o.kind == "proposal_accepted" and o.preview.unadjusted
    assert o.preview.probabilities == b.probabilities
    assert all(o.preview.sides[s].delta == 0 for s in ("home", "away"))


# 16.6 ------------------------------------------------------------------------------
def test_market_implied_baseline_post_capture_news():
    b = X.baseline_b()
    o = validate(X.ex6_market_baseline(), X.ctx(b))
    assert o.kind == "proposal_accepted"
    assert finals(o) == {"home": Decimal("1.82"), "away": Decimal("1.05")}
    assert (pct(o, "home"), pct(o, "draw"), pct(o, "away")) == (55.4, 22.9, 21.7)
    assert (pct(o, "btts_yes"), pct(o, "over")) == (54.5, 54.7)
    assert b.source == "market" and b.information_cutoff == X.CAPTURE_B


def test_market_baseline_pre_capture_evidence_capped_at_small():
    o = validate(X.ex6_market_baseline(use_pre_capture=True), X.ctx(X.baseline_b()))
    assert o.kind == "proposal_rejected"
    assert o.codes() == {"band_requirement_unmet:moderate"}
    assert "State B evidence predating market-price capture" in o.reasons[0].text
    assert "incorporation_contrary_to_dates" in o.flag_codes()


def test_market_language_is_flagged():
    o = validate(X.ex6_market_baseline(leak=True), X.ctx(X.baseline_b()))
    assert "possible_market_exposure" in o.flag_codes()


def test_research_view_of_market_baseline_has_no_prices():
    view = X.baseline_b().research_view()
    text = repr(view).lower()
    for banned in ("consensus", "1.95", "3.6", "4.2", "residual", "markets_used", "bookmakers"):
        assert banned not in text
    assert "probabilities" not in view
    assert view["estimated_goals"] == {"home": "1.62", "away": "1.05"}
    assert view["captured_at"] == X.CAPTURE_B.isoformat()


# 16.7 ------------------------------------------------------------------------------
def test_no_baseline_is_qualitative_only_and_allows_factual_numbers():
    o = validate(X.ex7_no_baseline(), X.ctx(X.baseline_c()))
    assert o.kind == "qualitative_accepted" and not o.actionable
    assert o.preview is None and o.proposal.values() is None
    assert o.proposal.category("squad").direction_home == "down"
    stats = next(e for e in o.findings if e.id == "e13")
    assert "9 goals in 4 league matches" in stats.claim  # factual numbers are allowed


def test_no_baseline_rejects_numerical_proposals():
    o = validate(X.ex7_no_baseline(with_numbers=True), X.ctx(X.baseline_c()))
    assert o.kind == "proposal_rejected" and o.preview is None
    assert o.codes() == {"numbers_in_state_c"}
    assert len(o.findings) == 2  # findings still available
    assert X.baseline_c().research_view() == {
        "state": "C",
        "numerical_baseline": None,
        "reason": "fewer than the minimum league matches and no reliable market fit",
    }
