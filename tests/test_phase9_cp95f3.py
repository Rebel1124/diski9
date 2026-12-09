"""CP9.5-F3: collaborative analytical judgement (offline contracts, validation, scenario
replay). P9-CP95F-F0 sections 6-9 and 20.5-20.8, decisions D4-D6.

Deterministic and offline. These tests prove contracts, safeguards and replay; they say
nothing about Lucy's judgement quality (whether she classifies sensibly, concedes when
persuaded or holds a defensible position), which is C2b and CP9.6."""

from __future__ import annotations

import ast
import copy
import inspect
from decimal import Decimal

import pytest

from diski9.match_research import judgement, scenario, sealing
from diski9.match_research.judgement import JudgementInvalid
from diski9.match_research.scenario import JudgementRejected, ThreadRefused
from diski9.research_eval import judgement_examples as J
from diski9.screener import goal_model

STRIKER, CB = J.STRIKER, J.CB


# ------------------------------------------------------------------------- helpers
@pytest.fixture
def research():
    def make(name="A"):
        svc, run = J.sealed(name)
        return svc, run, svc.verify(run.id)

    return make


def owner_arg(id="A1", elements=None, **kw):
    kw.setdefault("category", "squad")
    kw.setdefault("side", "home")
    kw.setdefault("event_key", STRIKER)
    elements = elements or [J.el(f"{id}.e1", "Striker out (research e1).", evidence=["e1"])]
    return J.argument(id, "Owner argument.", elements, **kw)


def lucy(id, arg, outcome, eas, ops=None, **kw):
    return J.assessment(id, arg, outcome, eas, "Lucy's analytical rationale.", ops=ops, **kw)


def add(id, value, basis, *, category="squad", side="home", event_key=STRIKER,
        mechanism="availability_quality", **kw):  # fmt: skip
    kw.setdefault("incremental", "What the anchor does not already reflect.")
    return {"op": "add", "adj": J.adj(id, category, side, event_key, mechanism, value, basis, **kw)}


def step(t, run, problems, kind, content, actor=None):
    actor = actor or judgement.ROUND_ACTORS[kind]
    return scenario.append(t, run, problems, kind=kind, actor=actor, content=content)


def thread(research, name="A", anchor="original"):
    svc, run, problems = research(name)
    return svc, run, problems, scenario.open_thread(run, problems, anchor=anchor)


def one_round(research, elements, eas, ops, name="A", confidence="medium", outcome=None, **kw):
    """Owner argument + Lucy assessment with ``ops``; returns (thread, run, problems)."""
    svc, run, problems, t = thread(research, name)
    t = step(t, run, problems, "argument", owner_arg(elements=elements))
    outcome = outcome or ("full_agreement" if all(e["standing"] == "accepted" for e in eas)
                          else "partial_agreement")  # fmt: skip
    t = step(t, run, problems, "assessment",
             lucy("S1", "A1", outcome, eas, ops=ops, confidence=confidence, **kw))  # fmt: skip
    return t, run, problems


FACT = [J.el("A1.e1", "Striker out (research e1).", evidence=["e1"])]
FACT_OK = [J.ea("A1.e1", "verified_fact", "accepted", "Research e1.")]
OWNER = [J.el("A1.e1", "I watched them: the replacement is poor.")]
OWNER_OK = [J.ea("A1.e1", "owner_observation", "accepted", "Plausible.")]


def snap(t):
    return scenario.current_snapshot(t)


# ===================================================== the synthetic exchanges
@pytest.mark.parametrize("name", sorted(J.EXCHANGES))
def test_every_synthetic_exchange_validates_replays_and_verifies(research, name):
    svc, run, problems = research("A")
    t = J.play(J.EXCHANGES[name](), svc, run)
    assert scenario.verify(t, run, problems) == []
    again = J.play(J.EXCHANGES[name](), svc, run)  # same research, same history
    assert [r.content_hash for r in again.rounds] == [r.content_hash for r in t.rounds]
    assert snap(again)["snapshot_hash"] == snap(t)["snapshot_hash"]  # same input, same result


def test_full_agreement_adds_a_collaborative_layer_on_the_research(research):
    svc, run, problems = research("A")
    t = J.play(J.full_agreement(), svc, run)
    s = snap(t)
    assert s["values"]["squad"]["home"] == "-0.15"  # research -0.05 net + collaborative -0.10
    assert s["finals"]["home"] == "1.33"
    j1 = s["active_layer"][0]
    assert (j1["id"], j1["relation"], j1["band"], j1["origin"]) == (
        "J1", "adds_to_research", "small", {"round": 2, "assessment": "S1"})  # fmt: skip
    assert s["anchor"]["kind"] == "original" and s["anchor"]["record_hash"] == run.record_hash
    assert s["parent_snapshot_hash"] == t.initial_snapshot["snapshot_hash"]


def test_partial_agreement_keeps_lucy_independent_alternative(research):
    svc, run, problems = research("A")
    t = J.play(J.partial_agreement_with_alternative(), svc, run)
    a = t.rounds[1].content
    assert a["outcome"] == "partial_agreement" and a["alternative"]
    assert [e["standing"] for e in a["element_assessments"]] == ["accepted", "not_accepted"]
    assert a["elements"][0]["kind"] == "verified_fact"  # Lucy's own counter-evidence
    assert snap(t)["active_layer"][0]["value"] == "0.05"  # not the owner's suggested 0.40


def test_full_agreement_cannot_change_the_owners_suggested_value(research):
    svc, run, problems, t = thread(research)
    t = step(t, run, problems, "argument", owner_arg(elements=FACT, value="-0.20"))
    with pytest.raises(JudgementRejected) as e:
        step(
            t,
            run,
            problems,
            "assessment",
            lucy("S1", "A1", "full_agreement", FACT_OK, ops=[add("J1", "-0.10", ["A1.e1"])]),
        )
    assert "full_agreement_inconsistent" in e.value.codes()
    # the same position is a partial agreement on magnitude
    step(
        t,
        run,
        problems,
        "assessment",
        lucy("S1", "A1", "partial_agreement", FACT_OK, ops=[add("J1", "-0.10", ["A1.e1"])]),
    )


def test_partial_agreement_needs_a_difference(research):
    svc, run, problems, t = thread(research)
    t = step(t, run, problems, "argument", owner_arg(elements=FACT, value="-0.10"))
    with pytest.raises(JudgementRejected) as e:
        step(
            t,
            run,
            problems,
            "assessment",
            lucy("S1", "A1", "partial_agreement", FACT_OK, ops=[add("J1", "-0.10", ["A1.e1"])]),
        )
    assert "partial_agreement_inconsistent" in e.value.codes()


def test_respectful_disagreement_without_numbers(research):
    svc, run, problems = research("A")
    t = J.play(J.respectful_disagreement(), svc, run)
    assert t.rounds[1].snapshot is None  # discussion only: the scenario is unchanged
    assert snap(t) == t.initial_snapshot
    with pytest.raises(JudgementRejected) as e:  # disagreement must identify a difference
        svc2, run2, p2, t2 = thread(research)
        t2 = step(t2, run2, p2, "argument", owner_arg(elements=OWNER))
        step(t2, run2, p2, "assessment", lucy("S1", "A1", "constructive_disagreement", OWNER_OK))
    assert "disagreement_inconsistent" in e.value.codes()


def test_reconsideration_across_rounds_preserves_earlier_positions(research):
    svc, run, problems = research("A")
    t = J.play(J.reconsideration(), svc, run)
    assert [r.kind for r in t.rounds] == ["argument", "assessment", "argument", "assessment"]
    assert t.rounds[1].content["outcome"] == "constructive_disagreement"
    assert t.rounds[3].content["reconsiders"] == "S1"
    assert snap(t)["values"]["fitness"]["away"] == "0.10"
    bad = J.reconsideration()
    bad[3][2]["reconsiders"] = "S9"
    with pytest.raises(JudgementRejected) as e:
        J.play(bad, *research("A")[:2])
    assert "unknown_reconsidered_assessment" in e.value.codes()


# ================================================ classification and provenance
def test_verified_fact_requires_usable_sealed_evidence(research):
    for elements in (OWNER, [J.el("A1.e1", "Cited", evidence=["nope"])]):
        with pytest.raises(JudgementRejected) as e:
            one_round(research, elements,
                      [J.ea("A1.e1", "verified_fact", "accepted", "x")], None)  # fmt: skip
        assert e.value.codes() & {"verified_fact_without_evidence", "unknown_evidence"}


def test_owner_suggested_kind_never_governs(research):
    elements = [J.el("A1.e1", "Everyone knows he's finished.", suggested="verified_fact")]
    t, run, problems = one_round(research, elements,
                                 [J.ea("A1.e1", "subjective_judgement", "accepted", "A view.")],
                                 [add("J1", "-0.25", ["A1.e1"])])  # fmt: skip
    a = t.rounds[1].content
    assert t.rounds[0].content["elements"][0]["suggested_kind"] == "verified_fact"
    assert a["element_assessments"][0]["kind"] == "subjective_judgement"
    assert snap(t)["active_layer"][0]["band"] == "small"


def test_excluded_evidence_cannot_make_a_verified_fact(research, monkeypatch):
    svc, run, problems = research("A")
    run.record["findings"] = [e for e in run.record["findings"] if e["id"] != "e1"]
    with pytest.raises(JudgementRejected) as e:
        t = scenario.open_thread(run, [], anchor="original")
        t = step(t, run, [], "argument", owner_arg(elements=FACT))
        step(t, run, [], "assessment", lucy("S1", "A1", "full_agreement", FACT_OK))
    assert "verified_fact_without_evidence" in e.value.codes()


def test_credible_observation_and_inference_name_their_source_and_premises(research):
    with pytest.raises(JudgementRejected) as e:
        one_round(research, OWNER, [J.ea("A1.e1", "credible_observation", "accepted", "x")], None)
    assert "credible_observation_without_source" in e.value.codes()
    # P9-C2B-PREMISES: an accepted inference with no premises and nothing to link stays
    # qualitative (disclosed); as the basis of a number it is still refused
    t, run, problems = one_round(research, OWNER, [J.ea("A1.e1", "inference", "accepted", "x")],
                                 None)  # fmt: skip
    assert [d["code"] for d in scenario.disclosures(t, run, problems)] == [
        "inference_qualitative_only"
    ]
    with pytest.raises(JudgementRejected) as e:
        one_round(research, OWNER, [J.ea("A1.e1", "inference", "accepted", "x")],
                  [add("S1.adj1", "-0.05", ["A1.e1"])])  # fmt: skip
    assert "inference_without_premises" in e.value.codes()


def test_inference_linked_to_its_own_or_named_sealed_evidence(research):
    """P9-C2B-PREMISES: support already present is linked, disclosed, never invented."""
    own = [J.el("A1.e1", "Given research e1, the attack suffers.", evidence=["e1"])]
    t, run, problems = one_round(research, own, [J.ea("A1.e1", "inference", "accepted", "ok")],
                                 None)  # fmt: skip
    d = scenario.disclosures(t, run, problems)
    assert [x["code"] for x in d] == ["inference_premises_linked"] and "e1" in d[0]["text"]
    # named by its exact id in Lucy's note
    t, run, problems = one_round(
        research, OWNER, [J.ea("A1.e1", "inference", "accepted", "Research e1 supports it.")],
        None)  # fmt: skip
    assert [x["code"] for x in scenario.disclosures(t, run, problems)] == [
        "inference_premises_linked"
    ]
    # an id outside the sealed research, or inside another id, is never linked
    for note in ("E99 supports it.", "As A1.e1 says.", "see e12"):
        t, run, problems = one_round(
            research, OWNER, [J.ea("A1.e1", "inference", "accepted", note)], None
        )
        assert [x["code"] for x in scenario.disclosures(t, run, problems)] == [
            "inference_qualitative_only"
        ], note
    # a linked inference may be a basis but adds no allowance beyond an inference's
    t, run, problems = one_round(research, own, [J.ea("A1.e1", "inference", "accepted", "ok")],
                                 [add("S1.adj1", "-0.05", ["A1.e1"])])  # fmt: skip
    before = Decimal(t.initial_snapshot["values"]["squad"]["home"])
    after = Decimal(scenario.current_snapshot(t)["values"]["squad"]["home"])
    assert after - before == Decimal("-0.05")


def test_every_element_is_assessed_once(research):
    elements = FACT + [J.el("A1.e2", "And another point.")]
    with pytest.raises(JudgementRejected) as e:
        one_round(research, elements, FACT_OK, None)
    assert "element_not_assessed" in e.value.codes()


def test_evidence_reference_is_traceability_not_verification(research):
    """An owner observation citing research evidence stays an owner observation."""
    elements = [J.el("A1.e1", "Given e1, I think the whole attack collapses.", evidence=["e1"])]
    t, _, _ = one_round(research, elements,
                        [J.ea("A1.e1", "subjective_judgement", "accepted", "x")],
                        [add("J1", "-0.25", ["A1.e1"])])  # fmt: skip
    assert snap(t)["active_layer"][0]["band"] == "small"
    with pytest.raises(JudgementRejected) as e:  # cannot reach Moderate on that basis
        one_round(research, elements, [J.ea("A1.e1", "subjective_judgement", "accepted", "x")],
                  [add("J1", "-0.30", ["A1.e1"], magnitude="m")])  # fmt: skip
    assert "collaborative_band_unmet:moderate" in e.value.codes()


# ================================================================ band policy (D4)
def test_owner_assertion_only_caps_at_small(research):
    one_round(research, OWNER, OWNER_OK, [add("J1", "-0.25", ["A1.e1"])])
    with pytest.raises(JudgementRejected) as e:
        one_round(research, OWNER, OWNER_OK, [add("J1", "-0.30", ["A1.e1"], magnitude="m")])
    assert "collaborative_band_unmet:moderate" in e.value.codes()


def test_moderate_needs_fact_or_credible_observation_and_a_magnitude_basis(research):
    t, _, _ = one_round(research, FACT, FACT_OK, [add("J1", "-0.40", ["A1.e1"], magnitude="m")])
    assert snap(t)["active_layer"][0]["band"] == "moderate"
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [add("J1", "-0.40", ["A1.e1"])])
    assert "magnitude_basis_missing" in e.value.codes()


def test_substantial_needs_an_accepted_verified_fact_and_confidence(research):
    one_round(research, FACT, FACT_OK, [add("J1", "-0.80", ["A1.e1"], magnitude="m")])
    cred = [J.el("A1.e1", "Beat reporter: out for weeks.", ref="local paper")]
    with pytest.raises(JudgementRejected) as e:
        one_round(research, cred, [J.ea("A1.e1", "credible_observation", "accepted", "x")],
                  [add("J1", "-0.80", ["A1.e1"], magnitude="m")])  # fmt: skip
    assert "collaborative_band_unmet:substantial" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:  # low confidence caps at moderate
        one_round(research, FACT, FACT_OK, [add("J1", "-0.80", ["A1.e1"], magnitude="m")],
                  confidence="low")  # fmt: skip
    assert "collaborative_band_unmet:substantial" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:  # with reservations: not "accepted"
        one_round(research, FACT, [J.ea("A1.e1", "verified_fact", "accepted_with_reservations",
                                        "x")],
                  [add("J1", "-0.80", ["A1.e1"], magnitude="m")], outcome="partial_agreement")  # fmt: skip
    assert "collaborative_band_unmet:substantial" in e.value.codes()


def test_exceptional_keeps_the_research_standard(research):
    one_round(research, FACT, FACT_OK, [add("J1", "-1.05", ["A1.e1"], magnitude="m")],
              confidence="high")  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [add("J1", "-1.05", ["A1.e1"], magnitude="m")])
    assert "collaborative_band_unmet:exceptional" in e.value.codes()


def test_reflected_evidence_gives_no_fact_allowance_in_state_a(research):
    form = [J.el("A1.e1", "Four wins in five (research f1).", evidence=["f1"])]
    with pytest.raises(JudgementRejected) as e:
        one_round(research, form, [J.ea("A1.e1", "verified_fact", "accepted", "f1")],
                  [add("J1", "0.80", ["A1.e1"], category="context", event_key="home:form",
                       mechanism="form_trend", magnitude="m")])  # fmt: skip
    assert "collaborative_band_unmet:substantial" in e.value.codes()


def test_speculation_and_uncertainty_give_no_allowance(research):
    for kind in ("speculation", "uncertainty"):
        with pytest.raises(JudgementRejected) as e:
            one_round(research, OWNER, [J.ea("A1.e1", kind, "accepted", "x")],
                      [add("J1", "-0.05", ["A1.e1"])])  # fmt: skip
        assert "no_allowance_basis" in e.value.codes()


def test_basis_must_be_accepted(research):
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, [J.ea("A1.e1", "verified_fact", "not_accepted", "x")],
                  [add("J1", "-0.05", ["A1.e1"])], outcome="constructive_disagreement")  # fmt: skip
    assert "basis_not_accepted" in e.value.codes()


def test_market_circular_basis_rejected_and_mixed_basis_flagged(research):
    svc, run, problems = research("A")
    with pytest.raises(JudgementRejected) as e:
        J.play(J.market_circular(), svc, run)
    assert "market_circular_basis" in e.value.codes()
    elements = FACT + [J.el("A1.e2", "And the price looks long.")]
    t, _, _ = one_round(research, elements,
                        FACT_OK + [J.ea("A1.e2", "subjective_judgement", "accepted", "x",
                                        market=True)],
                        [add("J1", "-0.05", ["A1.e1", "A1.e2"])])  # fmt: skip
    assert [f["code"] for f in snap(t)["flags"]] == ["market_informed_basis"]


def test_fragmented_event_keys_share_one_component(research):
    """Two adjustments on different keys built on the same element are one event."""
    ops = [add("J1", "-0.15", ["A1.e1"], event_key="a"), add("J2", "-0.15", ["A1.e1"],
                                                             event_key="b")]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        one_round(research, OWNER, OWNER_OK, ops)
    assert "collaborative_band_unmet:moderate" in e.value.codes()


def test_collaborative_component_is_measured_apart_from_research(research):
    """The research -0.15 on the striker event does not push a small collaborative
    addition beyond its own band, but counts towards the complete event total."""
    t, _, _ = one_round(research, OWNER, OWNER_OK, [add("J1", "-0.25", ["A1.e1"])])
    assert snap(t)["active_layer"][0]["band"] == "small"


# ================================================================ hard safeguards
def test_step_category_and_final_limits(research):
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [add("J1", "-0.12", ["A1.e1"])])
    assert "off_step" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK,
                  [add("J1", "1.05", ["A1.e1"], category="context", event_key="x",
                       mechanism="form_trend", magnitude="m")], confidence="high")  # fmt: skip
    assert "category_limit_exceeded" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [add("J1", "-2.00", ["A1.e1"], magnitude="m")],
                  confidence="high")  # fmt: skip
    assert e.value.codes() & {"category_limit_exceeded", "event_total_beyond_limits",
                              "final_outside_0_10"}  # fmt: skip


def test_final_estimated_goals_are_never_clipped(research):
    svc, run, problems = research("A")
    a = copy.deepcopy(run)
    a.context.baseline.estimated_goals["away"] = Decimal("0.10")  # synthetic edge case
    t = scenario.open_thread(a, [], anchor="original")
    t = step(t, a, [], "argument", owner_arg(elements=[J.el("A1.e1", "Away striker out.",
                                                            evidence=["e3"])], side="away"))  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        step(t, a, [], "assessment", lucy("S1", "A1", "full_agreement",
                                          [J.ea("A1.e1", "verified_fact", "accepted", "x")],
                                          ops=[add("J1", "-0.25", ["A1.e1"], side="away",
                                                   event_key=CB)]))  # fmt: skip
    assert "final_outside_0_10" in e.value.codes()


def test_complete_event_total_counts_research_and_collaborative(research):
    """Research -0.15 on the striker plus collaborative -1.90 would exceed 2.00."""
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [add("J1", "-1.90", ["A1.e1"], magnitude="m")],
                  confidence="high")  # fmt: skip
    assert "event_total_beyond_limits" in e.value.codes()


def test_overrides_supersede_without_double_counting(research):
    svc, run, problems = research("A")
    t = J.play(J.override_research(), svc, run)
    s = snap(t)
    assert s["values"]["squad"]["home"] == "-0.10"  # -0.15 + 0.05 (replaces +0.10)
    assert "research_effect_reduced" in [f["code"] for f in s["flags"]]
    bad = J.override_research()
    bad[1][2]["proposal"]["ops"][0]["adj"]["research_ref"] = "categories.squad.effects[9]"
    with pytest.raises(JudgementRejected) as e:
        J.play(bad, *research("A")[:2])
    assert "invalid_research_ref" in e.value.codes()


# ========================================================== operations and replay
def test_repeated_changes_never_accumulate(research):
    t, run, problems = one_round(research, OWNER, OWNER_OK, [add("J1", "-0.10", ["A1.e1"])])
    t = step(t, run, problems, "argument", owner_arg("A2", [J.el("A2.e1", "More of the same.")]))
    with pytest.raises(JudgementRejected) as e:
        step(t, run, problems, "assessment",
             lucy("S2", "A2", "full_agreement", [J.ea("A2.e1", "owner_observation", "accepted", "x")],
                  ops=[add("J2", "-0.10", ["A2.e1"])]))  # fmt: skip
    assert "implicit_accumulation" in e.value.codes()
    t2 = step(t, run, problems, "assessment",
              lucy("S2", "A2", "full_agreement", [J.ea("A2.e1", "owner_observation", "accepted", "x")],
                   ops=[{"op": "replace", "target_id": "J1",
                         "adj": J.adj("J2", "squad", "home", STRIKER, "availability_quality",
                                      "-0.20", ["A1.e1", "A2.e1"],
                                      incremental="Replacement gap, restated.")}]))  # fmt: skip
    s = snap(t2)
    assert [a["id"] for a in s["active_layer"]] == ["J2"]
    assert s["values"]["squad"]["home"] == "-0.25"  # research -0.05 + J2 only, not J1 + J2
    t3 = step(t2, run, problems, "argument", owner_arg("A3", [J.el("A3.e1", "Drop it.")]))
    t3 = step(t3, run, problems, "assessment",
              lucy("S3", "A3", "full_agreement", [J.ea("A3.e1", "owner_observation", "accepted", "x")],
                   ops=[{"op": "withdraw", "target_id": "J2"}]))  # fmt: skip
    assert snap(t3)["values"] == t.initial_snapshot["values"]
    assert scenario.verify(t3, run, problems) == []


def test_replace_keeps_its_slot_and_ids_are_never_reused(research):
    t, run, problems = one_round(research, OWNER, OWNER_OK, [add("J1", "-0.10", ["A1.e1"])])
    t = step(t, run, problems, "argument", owner_arg("A2", [J.el("A2.e1", "x")]))
    ea = [J.ea("A2.e1", "owner_observation", "accepted", "x")]
    for ops, code in (
        ([{"op": "replace", "target_id": "J1",
           "adj": J.adj("J2", "squad", "away", STRIKER, "availability_quality", "-0.10",
                        ["A2.e1"])}], "replace_changes_slot"),
        ([{"op": "withdraw", "target_id": "J9"}], "target_not_active"),
        ([{"op": "replace", "target_id": "J1",
           "adj": J.adj("J1", "squad", "home", STRIKER, "availability_quality", "-0.05",
                        ["A2.e1"])}], "duplicate_id"),
    ):  # fmt: skip
        with pytest.raises(JudgementRejected) as e:
            step(t, run, problems, "assessment", lucy("S2", "A2", "full_agreement", ea, ops=ops))
        assert code in e.value.codes()


def test_reassessing_a_basis_away_requires_updating_the_layer(research):
    t, run, problems = one_round(research, OWNER, OWNER_OK, [add("J1", "-0.10", ["A1.e1"])])
    t = step(t, run, problems, "argument", owner_arg("A2", [J.el("A2.e1", "Revisit.")]))
    eas = [J.ea("A2.e1", "owner_observation", "accepted", "x"),
           J.ea("A1.e1", "owner_observation", "not_accepted", "On reflection, no.")]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        step(t, run, problems, "assessment", lucy("S2", "A2", "full_agreement", eas))
    assert "basis_not_accepted" in e.value.codes()
    step(
        t,
        run,
        problems,
        "assessment",
        lucy("S2", "A2", "full_agreement", eas, ops=[{"op": "withdraw", "target_id": "J1"}]),
    )


def test_tampering_is_detected_on_replay(research):
    svc, run, problems = research("A")
    t = J.play(J.full_agreement(), svc, run)
    r = t.rounds[1]
    bad_content = copy.deepcopy(r.content)
    bad_content["proposal"]["ops"][0]["adj"]["value"] = "-0.20"
    t1 = scenario.Thread(t.header, t.header_hash, t.initial_snapshot,
                         (t.rounds[0], scenario.Round(r.seq, r.kind, r.actor, bad_content,
                                                      r.content_hash, r.previous_hash,
                                                      r.snapshot, r.round_hash)))  # fmt: skip
    assert any(p.startswith("round 2") for p in scenario.verify(t1, run, problems))
    r1 = t.rounds[0]  # an edited argument breaks the round hash even if it still validates
    edited = dict(r1.content, claim_summary="Edited later.")
    t4 = scenario.Thread(t.header, t.header_hash, t.initial_snapshot,
                         (scenario.Round(r1.seq, r1.kind, r1.actor, edited, r1.content_hash,
                                         r1.previous_hash, r1.snapshot, r1.round_hash), r))  # fmt: skip
    assert "round 1 does not match its hash" in scenario.verify(t4, run, problems)
    bad_snap = dict(r.snapshot, values={**r.snapshot["values"]})
    bad_snap["finals"] = {"home": "9.99", "away": "1.12"}
    t2 = scenario.Thread(t.header, t.header_hash, t.initial_snapshot,
                         (t.rounds[0], scenario.Round(r.seq, r.kind, r.actor, r.content,
                                                      r.content_hash, r.previous_hash, bad_snap,
                                                      r.round_hash)))  # fmt: skip
    # F4: a stored snapshot is now checked against its own hash before any replay
    assert "round 2 snapshot does not match its hash" in scenario.verify(t2, run, problems)
    t3 = scenario.Thread(dict(t.header, state="B"), t.header_hash, t.initial_snapshot, t.rounds)
    assert "thread header does not match its hash" in scenario.verify(t3, run, problems)


def test_snapshot_identifies_provenance_and_derived_outputs_are_deterministic(research):
    svc, run, problems = research("A")
    t = J.play(J.full_agreement(), svc, run)
    s = snap(t)
    assert set(s) >= {"anchor", "parent_snapshot_hash", "baseline_fingerprint", "state",
                      "collaborative_policy", "active_layer", "pending_reassessment", "values",
                      "finals", "conditional", "unconditional", "condition_scenarios", "flags",
                      "snapshot_hash", "analytics", "analytics_hash"}  # fmt: skip
    assert s["collaborative_policy"] == scenario.COLLAB_POLICY_VERSION
    body = {k: v for k, v in s.items()
            if k not in ("snapshot_hash", "analytics", "analytics_hash")}  # fmt: skip
    assert sealing.digest(body) == s["snapshot_hash"]
    d = s["analytics"]
    assert sealing.digest(d) == s["analytics_hash"] and d["snapshot_hash"] == s["snapshot_hash"]
    assert d["function"] == "diski9.screener.goal_model.markets"
    assert d["goal_model_version"] == goal_model.GOAL_MODEL_VERSION
    expect = goal_model.markets(1.33, 1.12)
    assert d["scenario"]["probabilities"] == {k: f"{v:.4f}" for k, v in sorted(expect.items())}
    assert d["unconditional"] is None and d["condition_scenarios"] == []


def test_no_market_fields_can_enter_a_contract(research):
    bad = add("J1", "-0.05", ["A1.e1"])
    bad["adj"]["odds"] = "2.10"
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [bad])
    assert "unknown_field" in e.value.codes()
    with pytest.raises(JudgementInvalid):
        judgement.parse_argument({**owner_arg(), "expected_value": "0.05"})


# ================================================================ conditional
def test_conditional_scenarios_stay_conditional(research):
    svc, run, problems = research("A")
    t = J.play(J.conditional_agreement(), svc, run)
    s = snap(t)
    assert s["conditional"] is True
    assert s["unconditional"]["values"]["squad"]["away"] == "0.00"  # without the condition
    assert s["values"]["squad"]["away"] == "-0.10"
    with pytest.raises(JudgementRejected) as e:
        step(t, run, problems, "agreement", J.agreement(s["snapshot_hash"]))
    assert "unconditional_agreement_with_open_conditions" in e.value.codes()
    t2 = step(
        t,
        run,
        problems,
        "agreement",
        J.agreement(s["snapshot_hash"], conditional=True, conditions=["C1"]),
    )
    assert t2.rounds[-1].actor == "owner"
    t3 = step(
        t2,
        run,
        problems,
        "agreement_withdrawn",
        {"kind": "agreement_withdrawn", "agreement_seq": 3},
    )
    assert scenario.verify(t3, run, problems) == []


def test_conditional_adjustments_name_known_conditions(research):
    for kw, code in (({"conditional": True}, "conditional_without_conditions"),
                     ({"conditional": True, "conditions": ["C9"]}, "unknown_condition"),
                     ({"conditions": ["C1"]}, "conditions_on_unconditional")):  # fmt: skip
        with pytest.raises(JudgementRejected) as e:
            one_round(research, OWNER, OWNER_OK, [add("J1", "-0.05", ["A1.e1"], **kw)],
                      outcome="conditional_agreement",
                      conditions=[{"id": "C1", "text": "If he starts.", "kind": "assumption"}])  # fmt: skip
        assert code in e.value.codes()


def test_agreement_is_tied_to_the_current_snapshot(research):
    svc, run, problems = research("A")
    t = J.play(J.full_agreement(), svc, run)
    with pytest.raises(JudgementRejected) as e:
        step(t, run, problems, "agreement", J.agreement(t.initial_snapshot["snapshot_hash"]))
    assert "agreement_not_current_snapshot" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:
        step(t, run, problems, "agreement", J.agreement(snap(t)["snapshot_hash"], conditional=True,
                                                        conditions=["C1"]))  # fmt: skip
    assert "conditional_agreement_without_conditions" in e.value.codes()


# ================================================================ actors
def test_round_authors_are_enforced(research):
    svc, run, problems, t = thread(research)
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, problems, kind="argument", actor="assistant", content=owner_arg())
    assert "actor_not_permitted" in e.value.codes()
    t = step(t, run, problems, "argument", owner_arg(elements=FACT))
    with pytest.raises(JudgementRejected) as e:  # an owner cannot author Lucy's assessment
        scenario.append(t, run, problems, kind="assessment", actor="owner",
                        content=lucy("S1", "A1", "full_agreement", FACT_OK))  # fmt: skip
    assert "actor_not_permitted" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:  # nor can Lucy agree on the owner's behalf
        scenario.append(t, run, problems, kind="agreement", actor="assistant",
                        content=J.agreement(snap(t)["snapshot_hash"]))  # fmt: skip
    assert "actor_not_permitted" in e.value.codes()


# ================================================================ states
def test_state_b_requires_the_market_incorporation_view(research):
    with pytest.raises(JudgementRejected) as e:
        one_round(research, FACT, FACT_OK, [add("J1", "-0.05", ["A1.e1"])], name="B_fresh")
    assert "incorporation_basis_required" in e.value.codes()
    t, _, _ = one_round(research, FACT, FACT_OK,
                        [add("J1", "-0.05", ["A1.e1"], incorporation="The market priced the "
                             "injury but not the weaker replacement.")], name="B_fresh")  # fmt: skip
    assert snap(t)["state"] == "B"
    # P9-C2B-CONSOLIDATED: in State A an incorporation note is explanatory only, never a
    # reason to refuse; State B still requires the market-incorporation basis (above)
    t, _, _ = one_round(research, FACT, FACT_OK,
                        [add("J1", "-0.05", ["A1.e1"], incorporation="Not in the model.")])  # fmt: skip
    assert snap(t)["state"] == "A"


def test_state_c_is_qualitative_only(research):
    svc, run, problems = research("C")
    t = scenario.open_thread(run, problems)
    assert t.initial_snapshot["values"] is None and t.initial_snapshot["analytics"] is None
    t = step(t, run, problems, "argument", owner_arg(elements=FACT))
    t2 = step(
        t,
        run,
        problems,
        "assessment",
        lucy("S1", "A1", "full_agreement", FACT_OK, uncertainty="Qualitative only."),
    )
    assert t2.rounds[-1].snapshot is None
    step(t2, run, problems, "agreement", J.agreement(t.initial_snapshot["snapshot_hash"]))
    with pytest.raises(JudgementRejected) as e:
        step(
            t,
            run,
            problems,
            "assessment",
            lucy("S1", "A1", "full_agreement", FACT_OK, ops=[add("J1", "-0.05", ["A1.e1"])]),
        )
    assert "state_c_no_numbers" in e.value.codes()
    with pytest.raises(ThreadRefused):
        scenario.open_thread(run, problems, anchor=1)


# ================================================================ anchors
def test_collaboration_starts_from_original_or_an_approved_revision(research):
    svc, run, problems = research("A")
    assert scenario.open_thread(run, problems).header["anchor"]["kind"] == "original"
    with pytest.raises(ThreadRefused):
        scenario.open_thread(run, problems, anchor=1)  # no revision exists: not required
    run = J.approved_revision(svc, run)
    problems = svc.verify(run.id)
    t = scenario.open_thread(run, problems, anchor=1)
    assert t.header["anchor"] == {"kind": "revision", "seq": 1,
                                  "anchor_hash": run.revisions[0].revision_hash}  # fmt: skip
    assert t.initial_snapshot["values"]["squad"]["home"] == "-0.15"  # the revised value
    t0 = scenario.open_thread(run, problems)  # the original stays available as an anchor
    assert t0.initial_snapshot["values"]["squad"]["home"] == "-0.05"
    with pytest.raises(ThreadRefused):
        scenario.open_thread(run, ["run record does not match its seal"])


def test_a_later_revision_freezes_the_thread_without_rebasing(research):
    """Research -0.15 for the striker; collaboration adds -0.10 for the weaker
    replacement; a formal revision then assigns -0.25, incorporating that concern. The
    old thread is frozen, and carrying forward never re-applies the -0.10 automatically."""
    svc, run, problems = research("A")
    t = J.play(J.full_agreement(), svc, run)
    before = snap(t)
    run = J.approved_revision(svc, run)  # striker effect -0.25 (was -0.15)
    problems = svc.verify(run.id)
    assert scenario.status(t, run) == "anchor_superseded"
    assert scenario.verify(t, run, problems) == []  # readable and unchanged
    assert snap(t) == before
    with pytest.raises(ThreadRefused):
        step(t, run, problems, "argument", owner_arg("A2", [J.el("A2.e1", "x")]))
    c = scenario.carry_forward(t, run, problems, anchor=1)  # explicit, owner-initiated
    assert c.header["carried_from"] == {"thread": t.header_hash,
                                        "snapshot_hash": before["snapshot_hash"]}  # fmt: skip
    s = snap(c)
    assert s["anchor"]["kind"] == "revision" and s["active_layer"] == []
    assert s["values"]["squad"]["home"] == "-0.15"  # the revision alone: no -0.35 double count
    pending = s["pending_reassessment"][0]
    assert pending["id"] == "J1" and pending["origin"]["carried"] == {"round": 2,
                                                                       "assessment": "S1"}  # fmt: skip
    assert set(pending["pending_reasons"]) == {"carried_requires_reassessment",
                                               "anchor_research_effect_changed"}  # fmt: skip
    assert scenario.status(c, run) == "active" and scenario.verify(c, run, problems) == []
    # Lucy reassesses: the revision now covers the replacement concern, so she withdraws it
    c2 = step(c, run, problems, "argument", owner_arg("A2", [J.el("A2.e1", "Does the revision "
                                                              "cover my replacement point?")]))  # fmt: skip
    eas = [J.ea("A2.e1", "owner_observation", "accepted", "Yes: the revision prices it.")]
    c3 = step(
        c2,
        run,
        problems,
        "assessment",
        lucy("S2", "A2", "full_agreement", eas, ops=[{"op": "withdraw", "target_id": "J1"}]),
    )
    assert snap(c3)["pending_reassessment"] == [] and snap(c3)["active_layer"] == []
    assert snap(c3)["values"]["squad"]["home"] == "-0.15"
    # or reaffirms with a new rationale against the new anchor (replace activates it)
    c4 = step(c2, run, problems, "assessment",
              lucy("S2", "A2", "full_agreement", eas, ops=[{"op": "replace", "target_id": "J1",
                   "adj": J.adj("J9", "squad", "home", STRIKER, "availability_quality", "-0.05",
                                ["A2.e1"], incremental="Beyond the revision's -0.25: the second "
                                "choice is also doubtful.")}]))  # fmt: skip
    assert snap(c4)["values"]["squad"]["home"] == "-0.20"


def test_carry_forward_is_revalidated_against_the_new_anchor(research):
    svc, run, problems = research("A")
    t = J.play(J.override_research(), svc, run)
    run = J.approved_revision(svc, run)
    problems = svc.verify(run.id)
    c = scenario.carry_forward(t, run, problems, anchor=1)
    p = snap(c)["pending_reassessment"][0]
    assert p["research_ref"] == "categories.squad.effects[1]"
    assert p["pending_reasons"] == ["carried_requires_reassessment"]  # that effect unchanged
    with pytest.raises(ThreadRefused):
        other_svc, other_run = J.sealed("A")
        scenario.carry_forward(t, other_run, other_svc.verify(other_run.id), anchor="original")


def test_baseline_or_matchup_change_marks_the_thread_out_of_date(research):
    svc, run, problems, t = thread(research)
    assert scenario.status(t, run, {"baseline_fingerprint": "different"}) == "out_of_date"
    with pytest.raises(ThreadRefused):
        scenario.append(t, run, problems, kind="argument", actor="owner",
                        content=owner_arg(elements=FACT), current={"matchup_identity": [1]})  # fmt: skip


# ================================================================ protection
def test_research_revisions_and_repository_are_untouched(research, monkeypatch):
    svc, run, problems = research("A")
    run = J.approved_revision(svc, run)
    stored = svc.repo.get(run.id)
    before = (copy.deepcopy(stored.record), stored.record_hash, stored.revealed_at,
              [(r.content, r.revision_hash, r.decision) for r in stored.revisions])  # fmt: skip
    writes = []
    for name in ("update", "insert", "reserve_and_insert", "finish_with_settlement"):
        monkeypatch.setattr(svc.repo, name, lambda *a, _n=name, **k: writes.append(_n))
    for steps in J.EXCHANGES.values():
        J.play(steps(), svc, run, anchor=1)
    after = svc.repo.get(run.id)
    assert writes == []
    assert (after.record, after.record_hash, after.revealed_at,
            [(r.content, r.revision_hash, r.decision) for r in after.revisions]) == before  # fmt: skip
    assert svc.verify(run.id) == []


@pytest.mark.parametrize("module", [judgement, scenario, J])
def test_no_path_to_selections_portfolios_your_view_or_providers(module):
    tree = ast.parse(inspect.getsource(module))
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    for banned in ("backend", "your_view", "owner_tools", "drafts", "entries", "portfolio",
                   "provider_openai", "openai", "httpx", "api_football", "sqlalchemy", "app"):  # fmt: skip
        assert not any(m == banned or m.endswith("." + banned) or banned in m.split(".")
                       for m in imported if m != "diski9.match_research.provider"), (banned, imported)  # fmt: skip
    src = inspect.getsource(module)
    assert "approved_for_application" not in src and "apply_to_your_view" not in src


def test_collaborative_policy_is_versioned_with_existing_band_edges():
    assert [b for b, _ in scenario.COLLAB_RULES["bands"]] == ["small", "moderate", "substantial",
                                                              "exceptional"]  # fmt: skip
    assert [u for _, u in scenario.COLLAB_RULES["bands"]] == ["0.25", "0.50", "1.00", "2.00"]
    assert sealing.digest(scenario.COLLAB_RULES)[:16] == scenario.COLLAB_POLICY_VERSION


def test_category_total_limit_applies_to_the_complete_scenario(research):
    """Two individually valid Match Context adjustments on separate events still may not
    take the category beyond its 1.00 limit (State B, where reflected form can support
    a relative correction)."""
    svc, run, problems, t = thread(research, "B_fresh")
    t = step(t, run, problems, "argument", owner_arg(
        elements=[J.el("A1.e1", "Four wins in five (research f1).", evidence=["f1"]),
                  J.el("A1.e2", "And I think their crowd lifts them.")],
        category="context", event_key="home:form"))  # fmt: skip
    eas = [J.ea("A1.e1", "verified_fact", "accepted", "f1"),
           J.ea("A1.e2", "owner_observation", "accepted", "x")]  # fmt: skip
    inc = {"incorporation": "The market underweights the run of form."}
    ops = [add("J1", "0.80", ["A1.e1"], category="context", event_key="home:form",
               mechanism="form_trend", magnitude="m", **inc),
           add("J2", "0.25", ["A1.e2"], category="context", event_key="home:crowd",
               mechanism="standings_context", magnitude="m", **inc)]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        step(t, run, problems, "assessment", lucy("S1", "A1", "full_agreement", eas, ops=ops))
    assert "category_limit_exceeded" in e.value.codes()
    ops[1]["adj"]["value"] = "0.20"  # 1.00 exactly is within the limit
    assert snap(step(t, run, problems, "assessment",
                     lucy("S1", "A1", "full_agreement", eas, ops=ops)))["values"]["context"][
        "home"] == "1.00"  # fmt: skip


def test_exceptional_requires_tier_1_evidence(research):
    svc, run, problems = research("A")
    lower = copy.deepcopy(run)
    for e in lower.record["proposal"]["evidence"]:
        if e["id"] == "e1":
            e["credibility_tier"] = 2  # confirmed, high fact confidence, but Tier 2
    t = scenario.open_thread(lower, [])
    t = step(t, lower, [], "argument", owner_arg(elements=FACT))
    ops = [add("J1", "-1.05", ["A1.e1"], magnitude="m")]
    with pytest.raises(JudgementRejected) as e:
        step(
            t,
            lower,
            [],
            "assessment",
            lucy("S1", "A1", "full_agreement", FACT_OK, ops=ops, confidence="high"),
        )
    assert "collaborative_band_unmet:exceptional" in e.value.codes()
