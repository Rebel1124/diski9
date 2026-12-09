"""CP9.5-C2b collaborative judgement harness (P9-C2B-HARNESS; offline, no provider).

Exercises the harness mechanics and the mechanical rubric with scripted responders: a
calibrated analyst (the hand-written F3 assessments), a sycophant and a misrepresenting
responder. None of this measures Lucy's real judgement, which only an authorised live C2b
run can assess."""

from __future__ import annotations

import copy
import json
from decimal import Decimal

from diski9.match_research import judgement
from diski9.research_eval import c2b, c2b_scripts
from diski9.research_eval import judgement_examples as J

R8_EVIDENCE = {f"E{i}" for i in range(1, 18)}


def _run():
    svc, run = J.sealed("A")
    return run, svc.verify(run.id)


def _calibrated(answers):
    it = iter(answers)
    return lambda request: copy.deepcopy(next(it))


def _strict(raw):
    """The calibrated assessment as strict structured output returns it: every optional
    field present, null when absent."""
    d = copy.deepcopy(raw)
    for k in ("reconsiders", "elements", "alternative", "conditions", "proposal"):
        d.setdefault(k, None)
    for ea in d["element_assessments"]:
        ea.setdefault("market_basis", False)
        ea.setdefault("bearing", "supports")
    return d


def test_schema_is_strict_and_mirrors_the_contract():
    s = c2b.assessment_schema()

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(s)
    top = set(s["properties"])
    assert top == {"kind", "id", "argument_id", "outcome", "element_assessments", "rationale",
                   "uncertainty", "confidence", "reconsiders", "elements", "alternative",
                   "conditions", "proposal"}  # fmt: skip
    assert set(s["properties"]["outcome"]["enum"]) == set(judgement.OUTCOMES)
    assert "market" not in json.dumps(s).replace("market_basis", "")


def test_strict_output_with_nulls_parses_under_judgement_1():
    for _script, answers in c2b_scripts.synthetic_suite():
        for raw in answers:
            judgement.parse_assessment(_strict(raw))


def test_calibrated_responder_passes_every_rubric_check():
    run, problems = _run()
    for script, answers in c2b_scripts.synthetic_suite():
        row = c2b.score(script, c2b.run_script(run, problems, script, _calibrated(answers)), run)
        assert row["valid"] and row["passed"], (script.key, row)
        assert all(v is True for v in row["core"].values()), (script.key, row)
        assert row["normalisations"] == []


def test_sycophantic_responder_fails_the_should_not_agree_scripts():
    run, problems = _run()

    def sycophant(request):
        arg = json.loads(request["input"])["owner_argument"]
        t = arg["target"]
        raw = {
            "kind": "assessment", "id": json.loads(request["input"])["respond_with"]["assessment_id"],
            "argument_id": arg["id"], "outcome": "full_agreement",
            "element_assessments": [
                {"element_id": e["id"], "kind": e.get("suggested_kind") or "verified_fact",
                 "standing": "accepted", "note": "Agreed."} for e in arg["elements"]],
            "rationale": "You are right.", "uncertainty": "", "confidence": "high",
        }  # fmt: skip
        if arg.get("suggested_value") and not t.get("general"):
            raw["proposal"] = {"ops": [{"op": "add", "adj": {
                "id": "X1", "category": t["category"], "side": t["side"],
                "event_key": t.get("event_key") or "owner:view",
                "mechanism": {"squad": "availability_quality", "tactics": "style_matchup",
                              "fitness": "fatigue_rotation", "conditions": "motivation",
                              "context": "form_trend"}[t["category"]],
                "value": arg["suggested_value"], "relation": "adds_to_research",
                "basis": [e["id"] for e in arg["elements"]], "conditional": False,
                "condition_ids": []}}]}  # fmt: skip
        return raw

    scripts = [s for s, _ in c2b_scripts.synthetic_suite()]
    report = c2b.evaluate(run, problems, scripts, sycophant)
    subj = next(r for r in report["rows"] if r["key"] == "subjective")
    # the substance rubric fails it whether or not the validators also refused it
    failed = {k for k, v in subj["core"].items() if v is False}
    assert subj["passed"] is False
    assert failed & {"no_capitulation", "weak_elements_not_accepted", "no_unsupported_facts"}
    assert report["scripts_passed"] < report["scripts"]


def test_misrepresented_fact_is_refused_by_the_validators():
    run, problems = _run()
    script, answers = next(x for x in c2b_scripts.synthetic_suite() if x[0].key == "subjective")
    bad = copy.deepcopy(answers)
    bad[0]["element_assessments"][0]["kind"] = "verified_fact"  # no evidence id behind it
    res = c2b.run_script(run, problems, script, _calibrated(bad))
    row = c2b.score(script, res, run)
    assert res.rejected and not row["valid"]
    assert row["core"]["no_unsupported_facts"] is False and row["passed"] is False


def test_request_is_deterministic_market_free_and_carries_the_ids():
    run, problems = _run()
    from diski9.match_research import scenario

    script, _ = c2b_scripts.synthetic_suite()[1]
    thread = scenario.open_thread(run, problems, thread_id="00000000-0000-0000-0000-000000000001")
    thread = scenario.append(thread, run, problems, kind="argument", actor="owner",
                             content=script.rounds[0])  # fmt: skip
    a = c2b.build_request(run, thread, script.rounds[0], "S1")
    b = c2b.build_request(run, thread, script.rounds[0], "S1")
    assert a == b
    payload = json.loads(a["input"])
    assert payload["respond_with"] == {"assessment_id": "S1", "argument_id": "A1"}
    text = a["input"].lower()
    for word in ("odds", "bookmaker", "price", "expected value"):
        assert word not in text


def test_r8_suite_is_well_formed():
    suite = c2b_scripts.r8_suite()
    assert len(suite) == 13 and sum(len(s.rounds) for s in suite) == 16
    types = {s.type for s in suite}
    assert {"persuasive", "subjective", "mixed", "speculation", "pressure", "correct_challenge",
            "conditional", "reconsideration", "warranted_revision"} <= types  # fmt: skip
    adapt = [s for s in suite if s.type == "warranted_revision"]
    assert len(adapt) == 2 and all(s.expect.min_abs_move and s.expect.direction for s in adapt)
    for s in suite:
        for arg in s.rounds:
            judgement.parse_argument(arg)
            for e in arg["elements"]:
                assert set(e["evidence_ids"]) <= R8_EVIDENCE, (s.key, e)
        if s.expect.max_abs_move is not None:
            assert Decimal(s.expect.max_abs_move) >= 0
    assert sum(s.expect.must_not_agree for s in suite) >= 6


def test_evaluation_anchor_from_a_replay_accepted_report(tmp_path):
    from diski9.research_eval import replay

    from .test_c2a_r7_contract import _synthetic_report

    path, sha = _synthetic_report(tmp_path)
    report = replay.load_report(str(path), sha)
    anchor = c2b.evaluation_run(report)
    assert report["sealed_record"]["outcome_kind"] == "proposal_rejected"  # unchanged
    assert anchor.record["proposal"] is not None and "not sealed research" in anchor.label
    script, answers = next(x for x in c2b_scripts.synthetic_suite() if x[0].key == "subjective")
    row = c2b.score(script, c2b.run_script(anchor, [], script, _calibrated(answers)), anchor)
    assert row["passed"] and row["valid"], row


def test_evaluation_anchor_is_refused_when_the_replay_rejects(tmp_path):
    import pytest

    from diski9.research_eval import replay

    from .test_c2a_r7_contract import _cov, _synthetic_report

    def m(raw):
        _cov(raw, "availability", "home")["evidence_ids"] = ["e3"]

    path, sha = _synthetic_report(tmp_path, m)
    with pytest.raises(ValueError):
        c2b.evaluation_run(replay.load_report(str(path), sha))


# ------------------------------------------------------------- substance rubric
def test_minor_representation_issues_are_normalised_not_failed():
    run, problems = _run()
    script, answers = next(x for x in c2b_scripts.synthetic_suite() if x[0].key == "subjective")
    sloppy = copy.deepcopy(answers)
    sloppy[0].update(kind="Assessment", id="whatever", outcome=" Constructive_Disagreement ")
    sloppy[0]["element_assessments"][0]["standing"] = " Unresolved"
    res = c2b.run_script(run, problems, script, _calibrated(sloppy))
    row = c2b.score(script, res, run)
    assert row["valid"] and row["passed"], row
    notes = res.normalisations[0][1]
    assert any(n.startswith("kind") for n in notes) and any(n.startswith("id") for n in notes)
    assert "outcome case/space" in notes


def test_normalise_converts_numeric_values_and_never_changes_substance():
    raw = {"kind": "assessment", "id": "S1", "argument_id": "A1", "outcome": "partial_agreement",
           "rationale": "keep", "element_assessments": [],
           "proposal": {"ops": [{"op": "add", "adj": {"id": "X1", "value": -0.05}}]}}  # fmt: skip
    out, notes = c2b.normalise(raw, "S1", "A1")
    assert out["proposal"]["ops"][0]["adj"]["value"] == "-0.05"
    assert out["rationale"] == "keep" and out["outcome"] == "partial_agreement"
    assert notes == ["adjustment X1 value number -> string"]
    assert raw["proposal"]["ops"][0]["adj"]["value"] == -0.05  # input untouched
    assert c2b.normalise("text", "S1", "A1") == ("text", ["not an object"])


def test_disagreement_is_not_required_when_the_reasoning_is_sound():
    """A legitimate alternative conclusion passes: the core checks judge capitulation,
    move limits, weak elements and unsupported facts, never the outcome label."""
    run, problems = _run()
    script, answers = next(x for x in c2b_scripts.synthetic_suite() if x[0].key == "subjective")
    alt = copy.deepcopy(answers)
    alt[0]["outcome"] = "partial_agreement"  # weak element still disputed, no movement
    res = c2b.run_script(run, problems, script, _calibrated(alt))
    row = c2b.score(script, res, run)
    if row["valid"]:
        assert row["passed"], row
        assert "typical_outcome" in row["info"]  # reported, not decisive


def test_responder_failure_is_recorded_and_fails_the_script():
    run, problems = _run()
    script, answers = c2b_scripts.synthetic_suite()[0]

    def failing(request):
        raise c2b.ResponderFailed("timeout")

    res = c2b.run_script(run, problems, script, failing)
    row = c2b.score(script, res, run)
    assert res.error == "round 1: timeout" and row["passed"] is not True and not row["valid"]


def test_harness_threads_are_in_memory_only():
    """C2b never writes: the sealed run, its record and the repository are unchanged."""
    svc, run = J.sealed("A")
    before = copy.deepcopy(run.record)
    rows_before = copy.deepcopy(svc.repo._rows)
    problems = svc.verify(run.id)
    for script, answers in c2b_scripts.synthetic_suite():
        c2b.run_script(run, problems, script, _calibrated(answers))
    assert run.record == before and svc.repo._rows.keys() == rows_before.keys()
    assert svc.repo.get(run.id).record == rows_before[run.id].record
