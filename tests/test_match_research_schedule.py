"""CP9.2-A: Fitness & Scheduling looks back and forward 14 days (owner instruction,
3 Dec 2026). Upcoming fixtures are pre-match information, may inform Squad, Tactics
or Conditions under the double-counting safeguards, and never justify an adjustment
on their own."""

from __future__ import annotations

from diski9.match_research import methodology
from diski9.match_research.validation import validate

from . import match_research_examples as X
from .match_research_examples import FRI, category, effect, evidence, journalist, proposal, source

A = X.ctx(X.baseline_a())
CUP = "home:upcoming:continental-knockout"


def fixture_list(date="2026-12-15", **kw):
    """Harbour's upcoming continental knockout tie, from the competition's schedule."""
    base = {
        "claim_type": "fitness_schedule",
        "categories": ["fitness", "squad"],
        "event_key": CUP,
        "scheduled_event": True,
        "event_date": date,
        "sources": [source("https://league.example/fixtures", "Competition", "official", FRI)],
        "incorporation_basis": "future fixtures are not Goal Model inputs",
    }
    base.update(kw)
    return evidence("s1", "Harbour play a continental knockout tie on Tuesday.", **base)


def rotation_plan(**kw):
    base = {
        "claim_type": "fitness_schedule",
        "categories": ["fitness", "squad"],
        "event_key": CUP,
        "sources": [source(published_at=FRI)],
        "impact_confidence": "medium",
        "incorporation_basis": "announced after the cutoff",
    }
    base.update(kw)
    return evidence(
        "s2",
        "Harbour's manager confirmed he will rest several regulars before Tuesday's tie.",
        **base,
    )


def test_upcoming_fixture_is_not_post_match_information():
    raw = proposal("A", [], [fixture_list()])
    o = validate(raw, A)
    assert o.kind == "proposal_accepted"
    assert [e.id for e in o.findings] == ["s1"] and o.excluded == ()
    assert "post_match_information_found" not in o.flag_codes()


def test_unscheduled_event_after_kickoff_is_still_excluded():
    item = fixture_list(scheduled_event=False)
    o = validate(proposal("A", [], [item]), A)
    assert [r.code for r in o.excluded] == ["post_kickoff"]


def test_upcoming_difficult_fixture_alone_never_justifies_an_adjustment():
    raw = proposal(
        "A",
        [
            category(
                "fitness",
                home=-0.15,
                effects=[effect("home", -0.15, "fatigue_rotation", ["s1"])],
            )
        ],
        [fixture_list()],
    )
    o = validate(raw, A)
    assert o.kind == "proposal_rejected"
    assert "schedule_alone_insufficient" in o.codes()


def test_evidence_of_rotation_for_the_upcoming_tie_can_support_a_small_adjustment():
    raw = proposal(
        "A",
        [
            category(
                "fitness",
                home=-0.15,
                effects=[effect("home", -0.15, "fatigue_rotation", ["s1", "s2"])],
            )
        ],
        [fixture_list(), rotation_plan()],
    )
    o = validate(raw, A)
    assert o.kind == "proposal_accepted"


def test_one_upcoming_fixture_across_fitness_and_squad_cannot_be_counted_twice():
    def build(relation, distinct=None):
        extra = {"distinct_effect": distinct} if distinct else {}
        return proposal(
            "A",
            [
                category(
                    "fitness",
                    home=-0.10,
                    effects=[effect("home", -0.10, "fatigue_rotation", ["s1", "s2"])],
                ),
                category(
                    "squad",
                    home=-0.10,
                    effects=[
                        effect("home", -0.10, "lineup_change", ["s2"], relation=relation, **extra)
                    ],
                ),
            ],
            [fixture_list(), rotation_plan()],
            overlap_note="Tuesday's tie informs Fitness and Squad.",
        )

    assert "shared_event_without_distinct_effect" in validate(build("primary"), A).codes()
    ok = build(
        "distinct_incremental",
        "fitness covers workload management; squad covers the weaker named replacements",
    )
    assert validate(ok, A).kind == "proposal_accepted"


def test_fixture_beyond_the_14_day_lookahead_cannot_support():
    raw = proposal(
        "A",
        [
            category(
                "fitness",
                home=-0.10,
                effects=[effect("home", -0.10, "fatigue_rotation", ["s1", "s2"])],
            )
        ],
        [fixture_list("2026-12-30"), rotation_plan()],
    )
    o = validate(raw, A)
    assert "stale_evidence_used" in o.codes()
    assert any("more than 14 days after kickoff" in r.text for r in o.reasons)


def test_retrospective_schedule_window_is_14_days():
    def congestion(published):
        return evidence(
            "c1",
            "Ridgeway played 120 minutes in a cup tie after extra time and travelled overnight.",
            team="away",
            claim_type="fitness_schedule",
            categories=["fitness"],
            event_key="away:extra-time",
            evidence_class="credible_report",
            sources=[journalist(1, published), journalist(2, published)],
            credibility_tier=2,
        )

    def build(published):
        return proposal(
            "A",
            [
                category(
                    "fitness",
                    away=-0.10,
                    effects=[effect("away", -0.10, "fatigue_rotation", ["c1"])],
                )
            ],
            [congestion(published)],
        )

    assert validate(build("2026-12-09T22:00:00+00:00"), A).kind == "proposal_accepted"
    assert "stale_evidence_used" in validate(build("2026-11-20T22:00:00+00:00"), A).codes()


def test_scheduled_event_requires_its_date():
    item = fixture_list(event_date=None)
    assert validate(proposal("A", [], [item]), A).kind == "output_invalid"


def test_methodology_states_the_two_way_schedule_review():
    text = methodology.methodology_text("A")
    for phrase in (
        "preceding 14 days",
        "upcoming 14 days",
        "extra time",
        "competition prioritisation",
        "never automatically justifies a negative adjustment",
        "Squad & Availability, Tactics & Management or Match Conditions & Motivation",
    ):
        assert phrase in text
