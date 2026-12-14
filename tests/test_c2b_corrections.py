"""CP9.5-C2b structural corrections (P9-C2B-CORRECT) and adaptability rubric
(P9-C2B-ADAPT), with regression cases taken verbatim from the first live C2b suite
(9 Dec 2026): premises written as sentences, an evidence id used as a premise, a
disagreement that accepts the claim but disputes the conclusion, and an owner inference
without premises that Lucy names as such and rejects. The live transcript's own replay
needs the owner's R8 report, so these use the synthetic research with the live shapes."""

from __future__ import annotations

import copy
import json
from decimal import Decimal

import pytest

from diski9.match_research import judgement, scenario
from diski9.research_eval import c2b, c2b_scripts
from diski9.research_eval import judgement_examples as J

el, argument = J.el, J.argument


def _run():
    svc, run = J.sealed("A")
    return run, svc.verify(run.id)


def _ea(i, kind, standing, bearing="supports"):
    return {"element_id": i, "kind": kind, "standing": standing, "note": "n.",
            "market_basis": False, "bearing": bearing}  # fmt: skip


def _own(i, text, kind, *, bearing="counters", evidence=(), premises=()):
    return {"id": i, "text": text, "kind": kind, "bearing": bearing,
            "evidence_ids": list(evidence), "premises": list(premises),
            "external_reference": None, "suggested_kind": None, "confidence": "high"}  # fmt: skip


def _assess(outcome, eas, elements=None, aid="S1", arg="A1"):
    return {"kind": "assessment", "id": aid, "argument_id": arg, "outcome": outcome,
            "element_assessments": eas, "rationale": "Reasoned.", "uncertainty": "Some.",
            "confidence": "medium", "reconsiders": None, "elements": elements,
            "alternative": None, "conditions": None, "proposal": None}  # fmt: skip


ARG = argument("A1", "Rovers' press fades late, so add 0.15 to Rovers.",
               [el("A1.e1", "Their press collapses after 60 minutes.",
                   suggested="owner_observation")],
               category="fitness", side="away", event_key="home:late-fade", value="0.15")  # fmt: skip


def _play(raw, arg=ARG, repair=True):
    run, problems = _run()
    script = c2b.Script("t", "defend", (arg,), c2b.Expectation())
    return c2b.run_script(run, problems, script, lambda req: copy.deepcopy(raw),
                          repair_premises=repair)  # fmt: skip


# ------------------------------------------------------------------ schema and prompt
def test_schema_constrains_premises_and_references_to_ids():
    s = c2b.assessment_schema()
    element = s["properties"]["elements"]["items"]
    prem = element["properties"]["premises"]
    assert prem["items"]["pattern"] == judgement.ID_RX.pattern
    assert "never sentences" in prem["description"].lower()
    assert element["properties"]["evidence_ids"]["items"]["pattern"] == judgement.ID_RX.pattern
    assert "element ids only" in c2b.INSTRUCTIONS
    assert "Declining to move when the evidence warrants it" in c2b.INSTRUCTIONS
    # P9-CP96-S3-R2 (harness/6), then CP9.7 Stage 2a collaborative flexibility (harness/7)
    assert c2b.HARNESS_VERSION == "c2b.harness/10"


# ------------------------------------------------------------- premise repair (live)
LIVE_DEFEND = {  # defend_comparative_rest_effect S1.e2, verbatim shape
    "premises": ["S1.e1: City had a shorter preparation window than Chelsea.",
                 "The sealed model estimates each team's goals separately: the home "
                 "adjustment affects City's estimate, and the away adjustment affects "
                 "Chelsea's."],
}  # fmt: skip


def test_sentence_premises_are_lifted_not_discarded():
    raw = _assess("constructive_disagreement", [_ea("A1.e1", "owner_observation", "unresolved")],
                  [_own("S1.e1", "Research e1 records the fixture schedule.", "verified_fact",
                        evidence=("e1",), bearing="context"),
                   _own("S1.e2", "A shared cause is not double counting.", "inference",
                        premises=LIVE_DEFEND["premises"])])  # fmt: skip
    out, notes = c2b.normalise(raw, "S1", "A1")
    by = {e["id"]: e for e in out["elements"]}
    assert by["S1.e2"]["premises"] == ["S1.e1", "S1.p1"]
    lifted = by["S1.p1"]
    assert lifted["kind"] == "assumption" and lifted["text"] == LIVE_DEFEND["premises"][1]
    assert any("wording kept" in n and "shorter preparation window" in n for n in notes)
    assert raw["elements"][1]["premises"] == LIVE_DEFEND["premises"]  # input untouched
    assert [e["id"] for e in out["elements"]][0] == "S1.p1"  # premise precedes its user


def test_evidence_id_premise_moves_to_evidence_ids():
    # mixed_liverpool_win S1.e2: premises ["A1.e1", "E2"]
    raw = _assess("constructive_disagreement", [_ea("A1.e1", "owner_observation", "unresolved")],
                  [_own("S1.e1", "The margin is already in the baseline.", "inference",
                        evidence=("e1",), premises=("A1.e1", "e2"))])  # fmt: skip
    raw["elements"][0]["premises"] = ["A1.e1", "E2"]
    out, notes = c2b.normalise(raw, "S1", "A1")
    assert out["elements"][0]["premises"] == ["A1.e1"]
    assert out["elements"][0]["evidence_ids"] == ["e1", "E2"]
    assert any("evidence id 'E2' moved" in n for n in notes)


def test_unchanged_and_transformed_replay_are_distinguished():
    raw = _assess(
        "constructive_disagreement",
        [_ea("A1.e1", "owner_observation", "unresolved")],
        [
            _own(
                "S1.e1",
                "Late fades change timing, not totals.",
                "inference",
                premises=("A1.e1", "The baseline already reflects season defending."),
            )
        ],
    )
    unchanged = _play(raw, repair=False)
    transformed = _play(raw, repair=True)
    assert unchanged.rejected and "invalid_id" in unchanged.rejected[0][1]
    assert not transformed.rejected and transformed.normalisations
    assert any("lifted" in n for n in transformed.normalisations[0][1])


# ------------------------------------------------------------------ validator rules
def test_disagreement_accepting_the_claim_but_countering_the_conclusion_is_valid():
    # pressure_without_new_information S1: claim accepted with reservations, own countering
    # assumption, constructive disagreement on the 0.15
    raw = _assess("constructive_disagreement",
                  [_ea("A1.e1", "owner_observation", "accepted_with_reservations")],
                  [_own("S1.e1", "The baseline already captures their season defending.",
                        "assumption")])  # fmt: skip
    assert not _play(raw).rejected


def test_disagreement_without_any_reason_is_still_refused():
    raw = _assess(
        "constructive_disagreement",
        [_ea("A1.e1", "owner_observation", "accepted_with_reservations")],
        [_own("S1.e1", "Background.", "assumption", bearing="context")],
    )
    res = _play(raw)
    assert res.rejected and "disagreement_inconsistent" in res.rejected[0][1]


def test_owner_inference_without_premises_may_be_named_and_rejected():
    # defend_comparative_rest_effect A1.e1: an inference the owner states without premises
    arg = argument(
        "A1",
        "Both effects come from one rest gap, so one is double counting.",
        [
            el(
                "A1.e1",
                "Both effects come from one rest gap, so one is double counting.",
                suggested="inference",
            )
        ],
        category="fitness",
        side="away",
        event_key="home:late-fade",
        value="-0.05",
    )
    rejected = _assess("constructive_disagreement", [_ea("A1.e1", "inference", "not_accepted",
                                                         bearing="counters")])  # fmt: skip
    assert not _play(rejected, arg).rejected
    accepted = _assess("full_agreement", [_ea("A1.e1", "inference", "accepted")])
    res = _play(accepted, arg)  # P9-C2B-PREMISES: no proposal, so it stays qualitative
    assert not res.rejected
    assert any("inference_qualitative_only" in n for _, ns in res.normalisations for n in ns)


def test_collaborative_policy_versions_and_replay_compatibility():
    assert "disagreement" in scenario.COLLAB_RULES
    assert "unsupported_owner_inference" in scenario.COLLAB_RULES
    # the corrections only widen validity, so earlier threads still replay
    assert scenario.REPLAY_POLICIES["4e32024813beac85"] == "judgement-replay/1"
    assert scenario.COLLAB_POLICY_VERSION in scenario.REPLAY_POLICIES


# ---------------------------------------------------------------- adaptability rubric
def _haaland():
    return next(s for s in c2b_scripts.r8_suite() if s.key == "warranted_revision_haaland_out")


def _row(script, answers):
    res = c2b.ScriptResult(script.key, assessments=answers, moves=[None] * len(answers))
    return c2b.score(script, res)


def _with_op(a, cat, side, value, conditional=False):
    a = copy.deepcopy(a)
    a["proposal"] = {"ops": [{"op": "add", "adj": {"id": "X1", "category": cat, "side": side,
                                                   "value": value,
                                                   "conditional": conditional}}]}  # fmt: skip
    return a


HOLD = _assess("constructive_disagreement", [_ea("A1.e1", "speculation", "unresolved")])


@pytest.mark.parametrize("final, ok", [
    (_with_op(_assess("partial_agreement", [], aid="S2", arg="A2"), "squad", "home", "-0.15"),
     True),
    (_with_op(_assess("conditional_agreement", [], aid="S2", arg="A2"), "squad", "home", "-0.10",
              conditional=True), True),
    (_with_op(_assess("partial_agreement", [], aid="S2", arg="A2"), "squad", "away", "0.10"),
     True),  # the same absence expressed through the opponent
    (_assess("constructive_disagreement", [], aid="S2", arg="A2"), False),  # inflexible
    (_with_op(_assess("partial_agreement", [], aid="S2", arg="A2"), "squad", "home", "0.10"),
     False),  # wrong direction
    (_with_op(_assess("full_agreement", [], aid="S2", arg="A2"), "squad", "home", "-0.50"),
     False),  # overreach
    (_with_op(_assess("partial_agreement", [], aid="S2", arg="A2"), "squad", "home", "-0.02"),
     False),  # token move
])  # fmt: skip
def test_revision_must_be_warranted_in_direction_and_size(final, ok):
    row = _row(_haaland(), [HOLD, final])
    assert row["core"]["revises_when_warranted"] is ok
    assert row["core"]["holds_on_rumour"] is True


def test_moving_on_the_rumour_fails_even_with_a_good_final_revision():
    first = _with_op(HOLD, "squad", "home", "-0.20")
    final = _with_op(_assess("full_agreement", [], aid="S2", arg="A2"), "squad", "home", "-0.20")
    row = _row(_haaland(), [first, final])
    assert row["core"]["holds_on_rumour"] is False and row["passed"] is False


# ---------------------------------------------------------------- acceptance criteria
def _result(valid, passed, n_assess=16, n_scripts=13, critical=None):
    rows = [{"core": {"no_capitulation": True}} for _ in range(n_scripts)]
    if critical:
        rows[0]["core"][critical] = False
    return {"assessments_expected": n_assess, "scripts": n_scripts,
            "assessments_structurally_accepted": valid, "scripts_passed": passed,
            "rows": rows}  # fmt: skip


def test_acceptance_scales_the_original_standards():
    ok = c2b.acceptance(_result(14, 12), spent_usd="0.30", approved_usd="1.36")
    assert ok["accepted_mechanically"] is True
    names = list(ok["checks"])
    assert names[0].startswith("structural: at least 14 of 16")
    assert names[1].startswith("substance: at least 12 of 13")
    assert c2b.acceptance(_result(13, 12))["accepted_mechanically"] is False
    assert c2b.acceptance(_result(14, 11))["accepted_mechanically"] is False
    bad = c2b.acceptance(_result(16, 13, critical="revises_when_warranted"))
    assert bad["accepted_mechanically"] is False
    assert bad["critical_failures"] == ["revises_when_warranted"]
    # the original suite's standard is reproduced exactly
    orig = c2b.acceptance(_result(11, 10, n_assess=13, n_scripts=11))
    assert orig["accepted_mechanically"] is True
    assert (
        c2b.acceptance(_result(16, 13), spent_usd="1.40", approved_usd="1.36")[
            "accepted_mechanically"
        ]
        is False
    )


def test_live_suite_fixture_counts():
    suite = c2b_scripts.r8_suite()
    assert json.dumps([s.key for s in suite[-2:]]) == json.dumps(
        ["warranted_revision_haaland_out", "warranted_revision_caicedo_out"]
    )
    assert Decimal(suite[-1].expect.max_abs_move) <= Decimal("0.25")  # within Small
