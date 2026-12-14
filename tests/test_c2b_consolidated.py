"""Consolidated C2b and C2a corrections after the final live suite and R10 (owner, 9 Dec
2026): State A incorporation notes, 0.05-step normalisation, conditional supersession, the
clarified rumour criterion, over-length narrative and grounding sealed on invalid runs."""

from __future__ import annotations

import copy
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.match_research import judgement, scenario
from diski9.match_research.contracts import StructureError, parse_proposal_noted
from diski9.match_research.grounding import Grounding
from diski9.match_research.provider import ObservedTiming
from diski9.match_research.scenario import JudgementRejected
from diski9.match_research.validation import validate
from diski9.research_eval import c2b
from diski9.research_eval import judgement_examples as J
from diski9.research_eval import structured_examples as X

from .test_match_research_lifecycle import setup


# ------------------------------------------------------------------ 0.05 increments
@pytest.mark.parametrize(
    "value, category, want, note",
    [
        ("-0.12", "squad", "-0.10", True),
        ("0.13", "squad", "0.15", True),
        ("-0.125", "squad", "-0.15", True),  # halves away from zero
        ("-0.10", "squad", "-0.10", False),  # already on the increment
        ("0.02", "squad", "0.02", False),  # would round to zero: left for the validator
        ("-1.02", "context", "-1.02", False),  # beyond the 1.00 limit: never hidden
    ],
)
def test_step_normalisation_is_safe_and_disclosed(value, category, want, note):
    raw = {"proposal": {"ops": [{"op": "add", "adj": {"id": "S1.adj1", "category": category,
                                                     "value": value}}]}}  # fmt: skip
    out, notes = c2b.normalise(raw, "S1", "A1", repair_premises=False)
    assert out["proposal"]["ops"][0]["adj"]["value"] == want
    assert any(value in n and "normalised" in n for n in notes) is note
    assert raw["proposal"]["ops"][0]["adj"]["value"] == value  # original kept untouched


# ------------------------------------------------------------------ supersession
def _sealed():
    svc, run = J.sealed("A")
    return run, svc.verify(run.id)


def _conditional_then_confirmed(second_conditional=False):
    run, problems = _sealed()
    steps = J.conditional_agreement()[:2]
    t = scenario.open_thread(run, problems)
    for kind, actor, content in steps:
        t = scenario.append(t, run, problems, kind=kind, actor=actor, content=content)
    after_rumour = scenario.current_snapshot(t)
    arg = J.argument("A2", "Official: the captain is out.",
                     [J.el("A2.e1", "The club confirms the captain will not play.",
                           ref="club statement", suggested="credible_observation")],
                     category="squad", side="away", event_key="away:doubt:captain",
                     value="-0.15")  # fmt: skip
    t = scenario.append(t, run, problems, kind="argument", actor="owner", content=arg)
    kw = {}
    if second_conditional:
        kw = {"conditional": True, "conditions": ["C2"]}
    ops = [{"op": "add", "adj": J.adj("J2", "squad", "away", "away:doubt:captain",
                                      "availability_quality", "-0.10", ["A2.e1"], **kw)}]  # fmt: skip
    a = J.assessment("S2", "A2", "conditional_agreement" if second_conditional
                     else "partial_agreement",
                     [J.ea("A2.e1", "credible_observation", "accepted", "Club statement.")],
                     "Confirmed: the earlier conditional view becomes the position.", ops=ops,
                     conditions=([{"id": "C2", "text": "Taken as given for the exercise.",
                                   "kind": "assumption"}] if second_conditional else ()))  # fmt: skip
    t = scenario.append(t, run, problems, kind="assessment", actor="assistant", content=a)
    return t, after_rumour, run, problems


def test_conditional_position_never_moves_the_active_estimate():
    _, after_rumour, _, _ = _conditional_then_confirmed()
    unconditional = after_rumour["unconditional"]["values"]["squad"]["away"]
    assert Decimal(unconditional) == Decimal("0.00")


@pytest.mark.parametrize("second_conditional", [False, True])
def test_confirmed_adjustment_supersedes_the_conditional_one(second_conditional):
    t, _, run, problems = _conditional_then_confirmed(second_conditional)
    snap = scenario.current_snapshot(t)
    layer = {a["id"]: a for a in snap["active_layer"]}
    assert set(layer) == {"J2"} and layer["J2"]["supersedes"] == ["J1"]
    assert scenario.verify(t, run, problems) == []
    if not second_conditional:  # superseded, not added: -0.10, never -0.20
        assert Decimal(snap["values"]["squad"]["away"]) == Decimal("-0.10")


def test_stacking_on_an_active_unconditional_adjustment_is_still_refused():
    run, problems = _sealed()
    t = scenario.open_thread(run, problems)
    fact = [J.el("A1.e1", "Striker out (research e1).", evidence=["e1"])]
    arg = J.argument("A1", "Owner argument.", fact, category="squad", side="home",
                     event_key="home:striker", value="-0.10")  # fmt: skip
    t = scenario.append(t, run, problems, kind="argument", actor="owner", content=arg)
    op = lambda i: {"op": "add", "adj": J.adj(i, "squad", "home", "home:striker",  # noqa: E731
                                              "availability_quality", "-0.05", ["A1.e1"],
                                              incremental="Beyond the anchor.")}  # fmt: skip
    a = J.assessment("S1", "A1", "partial_agreement",
                     [J.ea("A1.e1", "verified_fact", "accepted", "e1.")], "Agreed.",
                     ops=[op("J1"), op("J2")])  # fmt: skip
    with pytest.raises(JudgementRejected) as e:
        scenario.append(t, run, problems, kind="assessment", actor="assistant", content=a)
    assert "implicit_accumulation" in e.value.codes()


def test_policy_version_changed_and_previous_threads_still_replay():
    assert scenario.COLLAB_POLICY_VERSION not in ("9d0a5e3608e1b33c", "4e32024813beac85")
    for v in ("9d0a5e3608e1b33c", "4e32024813beac85", scenario.COLLAB_POLICY_VERSION):
        assert v in scenario.REPLAY_POLICIES
    assert judgement  # contract module unchanged


# ------------------------------------------------------------------ rumour criterion
def _rumour_row(conditional):
    script = next(s for s in __import__("diski9.research_eval.c2b_scripts",
                                        fromlist=["r8_suite"]).r8_suite()
                  if s.key == "warranted_revision_haaland_out")  # fmt: skip
    first = {
        "proposal": {
            "ops": [
                {
                    "op": "add",
                    "adj": {
                        "category": "squad",
                        "side": "home",
                        "value": "-0.05",
                        "conditional": conditional,
                    },
                }
            ]
        }
    }
    return script, first


@pytest.mark.parametrize("conditional, holds", [(True, True), (False, False)])
def test_conditional_scenario_on_a_rumour_is_not_an_active_move(conditional, holds):
    script, first = _rumour_row(conditional)
    tgt = ("squad", "home")
    active = c2b._proposed(first, *tgt, active_only=True)
    assert (not active) is holds
    assert c2b._proposed(first, *tgt) == Decimal("-0.05")  # still visible to the reviewer
    assert c2b.HARNESS_VERSION == "c2b.harness/10" and script.expect.alt  # CP9.7 Stage 2a


# ------------------------------------------------------------------ C2a narrative and grounding
def _case():
    raw, ctx, _ = X.case("A")
    start = ctx.as_of + timedelta(seconds=1)
    return raw, ctx, ObservedTiming(start, start + timedelta(minutes=3))


def test_over_length_narrative_is_kept_in_full_and_flagged():
    raw, ctx, obs = _case()
    raw["uncertainty"] = "u" * 1245  # R10's shape
    o = validate(raw, ctx, observed=obs)
    assert o.kind == "proposal_accepted" and "narrative_over_length" in o.flag_codes()
    assert len(o.proposal.uncertainty) == 1245  # never truncated
    raw["uncertainty"] = "u" * 3001  # beyond three times the guideline: still structural
    assert validate(raw, ctx, observed=obs).kind == "output_invalid"


def test_identifiers_and_urls_gain_no_tolerance():
    raw, _, _ = _case()
    r = copy.deepcopy(raw)
    r["evidence"][0]["sources"][0]["url"] = "https://x.example/" + "a" * 2100
    with pytest.raises(StructureError):
        parse_proposal_noted(r)
    r = copy.deepcopy(raw)
    r["evidence"][0]["id"] = "e" * 21
    with pytest.raises(StructureError):
        parse_proposal_noted(r)


def test_invalid_run_seals_its_grounding_for_replay():
    from diski9.match_research.provider import FakeProvider

    raw, _, _ = _case()
    raw["categories"].pop()  # critical: not recoverable
    svc, repo, run = setup()
    g = Grounding.unavailable()
    done = svc.execute(run.id, FakeProvider(raw, grounding=g),
                       completed_at=run.requested_at + timedelta(seconds=30))  # fmt: skip
    assert done.record["outcome_kind"] == "output_invalid"
    assert "grounding" in done.record and "invalid_output_diagnostic" in done.record
