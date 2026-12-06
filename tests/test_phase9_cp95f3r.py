"""CP9.5-F3 refinement: override departures, cumulative changes, incremental rationale,
multiple conditions, carry-forward reassessment and derived-output provenance.

Offline and deterministic. Some cases use a synthetic research effect (for example
-0.80 or -1.00 for the striker) by editing a copy of the sealed record and passing no
verification problems: the anchor values are then exactly those under test."""

from __future__ import annotations

import copy
from decimal import Decimal

import pytest

from diski9.match_research import scenario, sealing
from diski9.match_research.scenario import JudgementRejected
from diski9.research_eval import judgement_examples as J
from diski9.screener import goal_model

STRIKER, CB = J.STRIKER, J.CB
REF = "categories.squad.effects[0]"  # the striker research effect


def research_with(striker: str):
    """A sealed synthetic State A run whose striker research effect is ``striker``."""
    svc, run = J.sealed("A")
    r = copy.deepcopy(run)
    squad = r.record["proposal"]["categories"][1]
    squad["effects"][0]["value"] = striker
    squad["home"] = str(Decimal(striker) + Decimal("0.10"))
    return svc, r


def step(t, run, kind, content, actor=None):
    from diski9.match_research import judgement

    return scenario.append(t, run, [], kind=kind, actor=actor or judgement.ROUND_ACTORS[kind],
                           content=content)  # fmt: skip


def snap(t):
    return scenario.current_snapshot(t)


def argument(id="A1", elements=None, *, event_key=STRIKER, category="squad", side="home"):
    elements = elements or [J.el(f"{id}.e1", "I watched them closely.")]
    return J.argument(id, "Owner argument.", elements, category=category, side=side,
                      event_key=event_key)  # fmt: skip


def owner_only(id="A1.e1"):
    return [J.ea(id, "owner_observation", "accepted", "Plausible.")]


FACT_ELEMENTS = [J.el("A1.e1", "Striker out (research e1).", evidence=["e1"]),
                 J.el("A1.e2", "His replacement is far weaker.")]  # fmt: skip
FACT_OK = [J.ea("A1.e1", "verified_fact", "accepted", "e1"),
           J.ea("A1.e2", "owner_observation", "accepted", "x")]  # fmt: skip


def override(id, value, basis, *, ref=REF, magnitude=None, conditional=False, conditions=(),
             op="override", target=None):  # fmt: skip
    a = J.adj(id, "squad", "home", STRIKER, "availability_quality", value, basis,
              relation="overrides_research_effect", ref=ref, magnitude=magnitude,
              conditional=conditional, conditions=conditions,
              incremental="The anchor misjudged the striker's impact.")  # fmt: skip
    return {"op": op, "adj": a, **({"target_id": target} if target else {})}


def add(id, value, basis, *, event_key=STRIKER, category="squad", mechanism="availability_quality",
        side="home", magnitude=None, conditional=False, conditions=(), incremental="Incremental."):  # fmt: skip
    return {"op": "add", "adj": J.adj(id, category, side, event_key, mechanism, value, basis,
                                      magnitude=magnitude, conditional=conditional,
                                      conditions=conditions, incremental=incremental)}  # fmt: skip


def lucy(id, arg, eas, ops=None, *, outcome="full_agreement", confidence="medium", **kw):
    return J.assessment(id, arg, outcome, eas, "Rationale.", ops=ops, confidence=confidence, **kw)


def thread_for(run):
    return scenario.open_thread(run, [])


# ================================================== 1. override counting (owner decision)
@pytest.mark.parametrize(
    ("research", "replacement", "departure", "magnitude", "owner_only_ok"),
    [
        ("-0.80", "-0.05", "0.75", "0.75", False),
        ("-0.80", "0.00", "0.80", "0.80", False),
        ("-0.80", "0.20", "1.00", "1.00", False),
        ("-0.80", "-0.95", "-0.15", "0.15", True),
        ("0.10", "0.05", "-0.05", "0.05", True),
    ],
)
def test_override_magnitude_is_the_departure_from_the_anchor(
    research, replacement, departure, magnitude, owner_only_ok
):
    ref = REF if research != "0.10" else "categories.squad.effects[1]"
    event = STRIKER if research != "0.10" else CB
    svc, run = research_with(research if research != "0.10" else "-0.15")
    t = step(thread_for(run), run, "argument", argument(event_key=event))
    op = override("J1", replacement, ["A1.e1"], ref=ref)
    op["adj"]["event_key"] = event
    if owner_only_ok:
        s = snap(step(t, run, "assessment", lucy("S1", "A1", owner_only(), [op])))
        j = s["active_layer"][0]
        assert (j["value"], j["departure"], j["magnitude"]) == (replacement, departure, magnitude)
    else:
        with pytest.raises(JudgementRejected) as e:
            step(t, run, "assessment", lucy("S1", "A1", owner_only(), [op]))
        assert any(c.startswith("collaborative_effect_band_unmet") for c in e.value.codes())


@pytest.mark.parametrize("replacement", ["-0.05", "0.00", "0.20"])
def test_a_supported_override_can_withdraw_or_reverse_a_research_effect(replacement):
    svc, run = research_with("-0.80")
    t = step(thread_for(run), run, "argument", argument(elements=FACT_ELEMENTS))
    s = snap(step(t, run, "assessment",
                  lucy("S1", "A1", FACT_OK, [override("J1", replacement, ["A1.e1", "A1.e2"],
                                                      magnitude="m")])))  # fmt: skip
    j = s["active_layer"][0]
    assert j["band"] == "substantial" and Decimal(j["magnitude"]) > Decimal("0.50")
    assert j["value"] == replacement  # a zero replacement stays "0.00", as written
    # the replacement, not the research effect, is in the complete scenario
    assert Decimal(s["values"]["squad"]["home"]) == Decimal(replacement) + Decimal("0.10")


def test_override_still_respects_complete_scenario_limits():
    svc, run = research_with("-0.80")
    t = step(thread_for(run), run, "argument", argument(elements=FACT_ELEMENTS))
    with pytest.raises(JudgementRejected) as e:  # departure 2.05 is beyond every band
        step(t, run, "assessment", lucy("S1", "A1", FACT_OK, [override(
            "J1", "1.25", ["A1.e1", "A1.e2"], magnitude="m")], confidence="high"))  # fmt: skip
    assert e.value.codes() & {"collaborative_component_beyond_limits",
                              "collaborative_effect_band_unmet:beyond_limits"} or \
        "collaborative_component_beyond_limits" in e.value.codes()  # fmt: skip


# =============================================== 2. cumulative changes and circumvention
def test_successive_small_overrides_are_measured_from_the_anchor():
    """-1.00 cannot be walked to zero in +0.25 steps on subjective judgement: each
    replacement is measured against the anchor, not the previous snapshot."""
    svc, run = research_with("-1.00")
    t = step(thread_for(run), run, "argument", argument())
    t = step(
        t, run, "assessment", lucy("S1", "A1", owner_only(), [override("J1", "-0.75", ["A1.e1"])])
    )
    assert snap(t)["active_layer"][0]["magnitude"] == "0.25"
    t = step(t, run, "argument", argument("A2"))
    with pytest.raises(JudgementRejected) as e:
        step(t, run, "assessment", lucy("S2", "A2", owner_only("A2.e1"),
                                        [override("J2", "-0.50", ["A2.e1"], op="replace",
                                                  target="J1", magnitude="m")]))  # fmt: skip
    assert "collaborative_effect_band_unmet:moderate" in e.value.codes()
    with pytest.raises(JudgementRejected) as e:  # nor by adding beside the override
        step(t, run, "assessment", lucy("S2", "A2", owner_only("A2.e1"),
                                        [add("J2", "0.25", ["A2.e1"], category="context",
                                             mechanism="form_trend")]))  # fmt: skip
    assert "collaborative_band_unmet:moderate" in e.value.codes()


def test_different_arguments_keys_or_mechanisms_on_one_event_share_a_component():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument())
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument("A2"))
    ops = [add("J1", "-0.15", ["A1.e1"], event_key="x1"),
           add("J2", "-0.15", ["A2.e1"], event_key="x2", category="tactics",
               mechanism="tactical_setup")]  # fmt: skip
    eas = owner_only() + owner_only("A2.e1")
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A2", eas, ops))  # fmt: skip
    assert "collaborative_band_unmet:moderate" in e.value.codes()


def test_independent_events_keep_their_own_allowance():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument())
    t = scenario.append(t, run, p, kind="argument", actor="owner",
                        content=argument("A2", event_key="away:coach", category="tactics",
                                         side="away"))  # fmt: skip
    ops = [add("J1", "-0.20", ["A1.e1"]),
           add("J2", "0.20", ["A2.e1"], event_key="away:coach", category="tactics",
               mechanism="tactical_setup", side="away", incremental=None)]  # fmt: skip
    t = scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A2", owner_only() + owner_only("A2.e1"), ops))  # fmt: skip
    assert {a["band"] for a in snap(t)["active_layer"]} == {"small"}


def test_each_effect_needs_its_own_basis_even_inside_a_strong_group():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner",
                        content=argument(elements=FACT_ELEMENTS))  # fmt: skip
    ops = [add("J1", "-0.40", ["A1.e1"], magnitude="m"),
           add("J2", "-0.30", ["A1.e2"], category="tactics", mechanism="tactical_setup",
               magnitude="m")]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A1", FACT_OK, ops))  # fmt: skip
    assert "collaborative_effect_band_unmet:moderate" in e.value.codes()


def test_stronger_evidence_can_increase_an_adjustment():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument())
    t = scenario.append(
        t,
        run,
        p,
        kind="assessment",
        actor="assistant",
        content=lucy("S1", "A1", owner_only(), [add("J1", "-0.25", ["A1.e1"])]),
    )
    t = scenario.append(t, run, p, kind="argument", actor="owner",
                        content=argument("A2", [J.el("A2.e1", "Out for months (e1).",
                                                     evidence=["e1"])]))  # fmt: skip
    rep = {"op": "replace", "target_id": "J1", "adj": J.adj(
        "J2", "squad", "home", STRIKER, "availability_quality", "-0.60", ["A2.e1", "A1.e1"],
        magnitude="m", incremental="A longer absence than the research assumed.")}  # fmt: skip
    t = scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S2", "A2", [J.ea("A2.e1", "verified_fact", "accepted",
                                                       "e1")], [rep]))  # fmt: skip
    assert snap(t)["active_layer"][0]["band"] == "substantial"


# ================================================ 3. incremental impact and transparency
def test_an_addition_to_an_already_adjusted_event_states_what_is_missing():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument())
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A1", owner_only(),
                                     [add("J1", "-0.10", ["A1.e1"], incremental=None)]))  # fmt: skip
    assert "incremental_rationale_required" in e.value.codes()
    t2 = scenario.append(t, run, p, kind="argument", actor="owner",
                         content=argument("A2", event_key="away:coach", category="tactics",
                                          side="away"))  # fmt: skip
    scenario.append(t2, run, p, kind="assessment", actor="assistant",
                    content=lucy("S1", "A2", owner_only("A2.e1"),
                                 [add("J1", "0.10", ["A2.e1"], event_key="away:coach",
                                      category="tactics", mechanism="tactical_setup",
                                      side="away", incremental=None)]))  # fmt: skip


def test_supporting_and_countervailing_elements_are_represented():
    svc, run = J.sealed("A")
    t = J.play(J.partial_agreement_with_alternative(), svc, run)
    a = t.rounds[1].content
    bearings = {e["id"]: e["bearing"] for e in a["elements"]}
    assert bearings == {"L1": "supports", "L2": "supports", "L3": "counters"}
    assert a["element_assessments"][0]["bearing"] == "context"  # already priced research fact
    j = scenario.current_snapshot(t)["active_layer"][0]
    assert "set-piece" in j["incremental_rationale"] and j["basis"] == ["L1", "L2"]


def test_lucy_factual_claims_need_research_evidence_too():
    svc, run = J.sealed("A")
    steps = J.partial_agreement_with_alternative()
    steps[1][2]["elements"][0]["evidence_ids"] = []
    with pytest.raises(JudgementRejected) as e:
        J.play(steps, svc, run)
    assert "verified_fact_without_evidence" in e.value.codes()


# ======================================================== 4. conditional scenarios
def conditional_thread(conditions, ops, eas=None, run=None):
    if run is None:
        svc, run = J.sealed("A")
        p = svc.verify(run.id)
    else:
        p = []
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner",
                        content=argument(elements=FACT_ELEMENTS))  # fmt: skip
    return scenario.append(t, run, p, kind="assessment", actor="assistant",
                           content=lucy("S1", "A1", eas or FACT_OK, ops,
                                        outcome="conditional_agreement",
                                        conditions=conditions)), run  # fmt: skip


def cond(id, excludes=()):
    d = {"id": id, "text": f"Condition {id}.", "kind": "factual_resolvable"}
    if excludes:
        d["excludes"] = list(excludes)
    return d


def test_conditional_override_restores_the_research_effect_without_its_condition():
    t, _ = conditional_thread(
        [cond("C1")], [override("J1", "0.00", ["A1.e1"], conditional=True, conditions=["C1"])]
    )
    s = snap(t)
    assert s["values"]["squad"]["home"] == "0.10"  # striker effect superseded
    assert s["unconditional"]["values"]["squad"]["home"] == "-0.05"  # research -0.15 restored
    d = s["analytics"]
    for view, fin in (("scenario", s["finals"]), ("unconditional", s["unconditional"]["finals"])):
        expect = goal_model.markets(float(fin["home"]), float(fin["away"]))
        assert d[view]["probabilities"] == {k: f"{v:.4f}" for k, v in sorted(expect.items())}


def test_independent_and_shared_conditions_expose_every_combination():
    ops = [add("J1", "-0.05", ["A1.e2"], conditional=True, conditions=["C1"]),
           add("J2", "0.10", ["A1.e2"], event_key="away:x", category="tactics",
               mechanism="tactical_setup", side="away", conditional=True,
               conditions=["C2"], incremental=None),
           add("J3", "-0.05", ["A1.e2"], event_key="home:y", category="conditions",
               mechanism="motivation", conditional=True, conditions=["C1"])]  # fmt: skip
    t, _ = conditional_thread([cond("C1"), cond("C2")], ops)
    s = snap(t)
    combos = {tuple(c["conditions_holding"]): c for c in s["condition_scenarios"]}
    assert set(combos) == {("C1",), ("C2",)}
    assert combos[("C1",)]["finals"]["home"] == "1.33"  # J1 and J3 (shared C1) together
    assert combos[("C2",)]["finals"] == {"home": "1.43", "away": "1.22"}
    assert len(s["analytics"]["condition_scenarios"]) == 2


def test_mutually_exclusive_conditions_are_never_combined():
    ops = [add("J1", "-0.05", ["A1.e2"], conditional=True, conditions=["C1"]),
           add("J2", "0.05", ["A1.e2"], event_key="home:z", category="conditions",
               mechanism="motivation", conditional=True, conditions=["C2"], incremental=None)]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        conditional_thread([cond("C1"), cond("C2", excludes=["C1"])], ops)
    assert "incompatible_conditions" in e.value.codes()


def test_every_condition_combination_must_respect_hard_limits():
    """Valid when C1 holds, but the scenario without C1 would breach the category
    limit: rejected rather than presenting an invalid unconditional view."""
    svc, run = research_with("-1.00")
    eas = FACT_OK + [J.ea("A1.e3", "verified_fact", "accepted", "e2")]
    elements = FACT_ELEMENTS + [J.el("A1.e3", "Line-up change (e2).", evidence=["e2"])]
    t = scenario.open_thread(run, [])
    t = scenario.append(t, run, [], kind="argument", actor="owner",
                        content=argument(elements=elements))  # fmt: skip
    ops = [override("J1", "0.00", ["A1.e1"], magnitude="m", conditional=True, conditions=["C1"]),
           add("J2", "-1.15", ["A1.e3"], event_key="home:lineup", magnitude="m")]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, [], kind="assessment", actor="assistant",
                        content=lucy("S1", "A1", eas, ops, outcome="conditional_agreement",
                                     confidence="high", conditions=[cond("C1")]))  # fmt: skip
    assert any(r.code == "category_limit_exceeded" and r.where.startswith("unconditional")
               for r in e.value.reasons)  # fmt: skip


def test_condition_count_is_bounded():
    ids = [f"C{i}" for i in range(1, 6)]
    ops = [add(f"J{i}", "-0.05", ["A1.e2"], event_key=f"home:k{i}", category="conditions",
               mechanism="motivation", conditional=True, conditions=[c], incremental=None)
           for i, c in enumerate(ids, 1)]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        conditional_thread([cond(c) for c in ids], ops)
    assert "too_many_active_conditions" in e.value.codes()


# ============================================== 6. carry-forward and reassessment
def test_carried_override_on_a_changed_research_effect_requires_reassessment():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument())
    t = scenario.append(
        t,
        run,
        p,
        kind="assessment",
        actor="assistant",
        content=lucy("S1", "A1", owner_only(), [override("J1", "-0.05", ["A1.e1"])]),
    )
    run = J.approved_revision(svc, run)  # striker -0.25 in the revision
    p = svc.verify(run.id)
    c = scenario.carry_forward(t, run, p, anchor=1)
    s = scenario.current_snapshot(c)
    assert s["active_layer"] == [] and s["values"]["squad"]["home"] == "-0.15"
    assert "anchor_research_effect_changed" in s["pending_reassessment"][0]["pending_reasons"]
    assert scenario.verify(c, run, p) == []


def test_state_b_carry_forward_flags_the_incorporation_review():
    svc, run = J.sealed("B_fresh")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner", content=argument())
    a = add("J1", "-0.05", ["A1.e1"])
    a["adj"]["incorporation_basis"] = "The market priced the injury, not the replacement."
    t = scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A1", owner_only(), [a]))  # fmt: skip
    run = J.approved_revision(svc, run)
    p = svc.verify(run.id)
    reasons = scenario.current_snapshot(scenario.carry_forward(t, run, p, anchor=1))[
        "pending_reassessment"][0]["pending_reasons"]  # fmt: skip
    assert "state_b_incorporation_review" in reasons


def test_pending_items_occupy_their_slot_and_cannot_be_agreed_away():
    svc, run = J.sealed("A")
    t = J.play(J.full_agreement(), svc, run)
    run = J.approved_revision(svc, run)
    p = svc.verify(run.id)
    c = scenario.carry_forward(t, run, p, anchor=1)
    c = scenario.append(c, run, p, kind="argument", actor="owner", content=argument("A2"))
    with pytest.raises(JudgementRejected) as e:  # an add beside a pending item accumulates
        scenario.append(c, run, p, kind="assessment", actor="assistant",
                        content=lucy("S2", "A2", owner_only("A2.e1"),
                                     [add("J5", "-0.05", ["A2.e1"])]))  # fmt: skip
    assert "implicit_accumulation" in e.value.codes()


# ================================================= 7. derived analytics provenance
def test_derived_outputs_record_their_goal_model_and_never_affect_integrity(monkeypatch):
    """F4: the analytics are sealed when calculated. A later Goal Model leaves the original
    figures standing (reported, not recomputed); altering them breaks their seal."""
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = J.play(J.conditional_agreement(), svc, run)
    s = snap(t)
    assert s["analytics"]["goal_model_version"] == goal_model.GOAL_MODEL_VERSION
    assert s["analytics"]["unconditional"] is not None
    monkeypatch.setattr(goal_model, "GOAL_MODEL_VERSION", "9.9")
    report = scenario.verify_report(t, run, p)
    assert report["problems"] == [] and report["notices"]  # visible, not an integrity failure
    assert report["analytics"] == "original_preserved"
    monkeypatch.undo()
    r = t.rounds[-1]
    bad = copy.deepcopy(r.snapshot)
    bad["analytics"]["scenario"]["probabilities"]["home"] = "0.9999"
    t2 = scenario.Thread(t.header, t.header_hash, t.initial_snapshot,
                         (*t.rounds[:-1], scenario.Round(r.seq, r.kind, r.actor, r.content,
                                                         r.content_hash, r.previous_hash, bad,
                                                         r.round_hash)))  # fmt: skip
    assert any("analytics do not match their seal" in x for x in scenario.verify(t2, run, p))
    body = {k: v for k, v in s.items()
            if k not in ("snapshot_hash", "analytics", "analytics_hash")}  # fmt: skip
    assert sealing.digest(body) == s["snapshot_hash"]


# ======================================================== preservation and replay
def test_refinement_flows_replay_and_leave_research_untouched():
    svc, run = J.sealed("A")
    run = J.approved_revision(svc, run)
    before = (copy.deepcopy(run.record), run.record_hash,
              [(r.content, r.revision_hash, r.decision) for r in run.revisions])  # fmt: skip
    p = svc.verify(run.id)
    for steps in J.EXCHANGES.values():
        t = J.play(steps(), svc, run)
        assert scenario.verify(t, run, p) == []
        c = scenario.carry_forward(t, run, p, anchor=1)
        assert scenario.verify(c, run, p) == []
    after = svc.repo.get(run.id)
    assert (after.record, after.record_hash,
            [(r.content, r.revision_hash, r.decision) for r in after.revisions]) == before  # fmt: skip


def test_a_shared_lucy_element_links_differently_named_events():
    """Lucy's own element (no argued slot) used as the basis of two adjustments with
    different keys still joins them into one event."""
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner",
                        content=argument(event_key="away:coach", category="tactics", side="away"))  # fmt: skip
    mine = [J.lucy_el("L1", "Rovers' press is weaker away from home.", "subjective_judgement")]
    ops = [add("J1", "0.15", ["L1"], event_key="away:k1", category="tactics",
               mechanism="tactical_setup", side="away", incremental=None),
           add("J2", "0.15", ["L1"], event_key="away:k2", category="conditions",
               mechanism="venue", side="away", incremental=None)]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A1", owner_only(), ops, elements=mine))  # fmt: skip
    assert "collaborative_band_unmet:moderate" in e.value.codes()


def test_two_small_changes_forming_a_moderate_event_need_a_magnitude_basis():
    svc, run = J.sealed("A")
    p = svc.verify(run.id)
    t = scenario.open_thread(run, p)
    t = scenario.append(t, run, p, kind="argument", actor="owner",
                        content=argument(elements=FACT_ELEMENTS))  # fmt: skip
    ops = [add("J1", "-0.15", ["A1.e1"]),
           add("J2", "-0.15", ["A1.e1"], category="tactics", mechanism="tactical_setup")]  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, p, kind="assessment", actor="assistant",
                        content=lucy("S1", "A1", FACT_OK, ops))  # fmt: skip
    assert "magnitude_basis_missing" in e.value.codes()
    for o in ops:
        o["adj"]["magnitude_basis"] = "Each half of the replacement gap."
    scenario.append(
        t, run, p, kind="assessment", actor="assistant", content=lucy("S1", "A1", FACT_OK, ops)
    )
