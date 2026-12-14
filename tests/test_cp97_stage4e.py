# ruff: noqa: F811 - the shared ``env`` fixture is a test argument
"""CP9.7 Stage 4E (owner-approved): the remaining reassessment instruction gaps.

The Stage 4D targeted review found five rules the validator has always applied that the
reassessment instructions never stated: magnitude_basis above Small, a credible
observation's source, outcome consistency, ratings never sizing an adjustment, and how an
override is written. Stage 4E states them (``c2b.harness/10``); no validator, band, limit or
policy changes. Each rule is exercised here through the real pipeline with a valid and an
invalid answer, on the demo research (squad home effect -0.15; the owner suggests -0.25).
"""

from __future__ import annotations

import pytest

from diski9.match_research import scenario as sc
from diski9.research_eval import c2b

from . import demo_store as D
from .test_cp96s3 import challenge, researched
from .test_cp96s3_collab import _reply, _script, env  # noqa: F401 - fixture

POLICY_AT_4D = "671d0a22301dbc06"  # COLLAB_POLICY_VERSION before and after Stage 4E


def _own(sid, n=1, *, kind="verified_fact", evidence=("e1",), source=None, bearing="supports",
         text="The research records the absence."):  # fmt: skip
    return {"id": f"{sid}.e{n}", "text": text, "kind": kind, "bearing": bearing,
            "evidence_ids": list(evidence), "premises": [], "external_reference": source,
            "suggested_kind": None, "confidence": None}  # fmt: skip


def _answer(req, *, outcome="partial_agreement", value="-0.20", op="override",
            relation="overrides_research_effect", ref=True, basis=None, own=(),
            kind="subjective_judgement", standing="accepted", magnitude=None,
            conditions=None, alternative=None, proposal=True, confidence="medium"):  # fmt: skip
    arg, ids = req["owner_argument"], req["respond_with"]
    sid, el, t = ids["assessment_id"], arg["elements"][0], arg["target"]
    eff = req["sealed_research"]["effects"][0]
    elements = [f(sid) for f in own] or None
    a = {"kind": "assessment", "id": sid, "argument_id": ids["argument_id"],
         "outcome": outcome, "uncertainty": "Team news is not confirmed.",
         "confidence": confidence, "rationale": "Here is how I see it.", "reconsiders": None,
         "alternative": alternative, "conditions": conditions, "elements": elements,
         "element_assessments": [{"element_id": el["id"], "kind": kind, "standing": standing,
                                  "note": "a fair reading", "market_basis": False,
                                  "bearing": "supports"}]}  # fmt: skip
    a["proposal"] = None
    if proposal:
        a["proposal"] = {"ops": [{"op": op, "adj": {
            "id": "J1", "category": t["category"], "side": t["side"],
            "event_key": t["event_key"], "mechanism": eff["mechanism"], "value": value,
            "relation": relation, "research_ref": eff["ref"] if ref else None,
            "basis": basis(el, sid) if basis else [el["id"]], "conditional": False,
            "condition_ids": [], "magnitude_basis": magnitude,
            "incremental_rationale": "replaces the research effect",
            "incorporation_basis": None}}]}  # fmt: skip
    return a


def _run(env, monkeypatch, **kw):
    seen = {}

    def fn(r):
        seen["req"] = r
        return _answer(r, **kw)

    _script(monkeypatch, fn)
    svc = researched(env[1])
    challenge(svc)
    return svc, _reply(svc), seen


def _codes(turn):
    return {m.split(":", 2)[2] for m in (turn.checked or ())
            if str(m).startswith("diagnostic:invalid_")}  # fmt: skip


def _passes(env, monkeypatch, **kw):
    svc, last, _ = _run(env, monkeypatch, **kw)
    assert last.role == "lucy", _codes(last)
    return svc


def _rejected(env, monkeypatch, code, **kw):
    _, last, _ = _run(env, monkeypatch, **kw)
    assert last.role == "notice" and code in _codes(last), _codes(last)


FACT = (lambda s: _own(s),)  # Lucy's own verified fact citing the sealed evidence e1


def _fact_basis(el, s):
    return [el["id"], f"{s}.e1"]


# ------------------------------------------------------- 1. magnitude_basis above Small
@pytest.mark.parametrize("value", ["-0.50", "-0.80"])  # Moderate and Substantial departures
def test_change_above_small_with_magnitude_basis_passes(env, monkeypatch, value):
    """Meaningful Moderate and Substantial changes pass on accepted fact evidence once
    the size is explained: a judgement, not proof of the exact number."""
    _passes(env, monkeypatch, value=value, own=FACT, basis=_fact_basis,
            magnitude="Two senior defenders out is clearly more than one absence.")  # fmt: skip


def test_change_above_small_without_magnitude_basis_is_rejected(env, monkeypatch):
    _rejected(env, monkeypatch, "magnitude_basis_missing", value="-0.50", own=FACT,
              basis=_fact_basis)  # fmt: skip


def test_small_change_needs_no_magnitude_basis(env, monkeypatch):
    """No asymmetric demand: a Small change on an accepted subjective judgement passes
    with no magnitude_basis, no new evidence and no proof of its size."""
    _passes(env, monkeypatch, value="-0.20")


def test_magnitude_basis_never_substitutes_for_evidence(env, monkeypatch):
    """The explanation does not raise the ceiling: a subjective basis stays Small."""
    _rejected(env, monkeypatch, "collaborative_effect_band_unmet:moderate", value="-0.50",
              magnitude="I think it is a big effect.")  # fmt: skip


# ------------------------------------------------- 4. ratings never size an adjustment
def test_ratings_named_as_magnitude_basis_is_rejected(env, monkeypatch):
    _rejected(env, monkeypatch, "ratings_as_adjustment_basis", value="-0.50", own=FACT,
              basis=_fact_basis,
              magnitude="Their power rating gap makes the absence larger.")  # fmt: skip


def test_football_reasoning_as_magnitude_basis_passes(env, monkeypatch):
    _passes(env, monkeypatch, value="-0.50", own=FACT, basis=_fact_basis,
            magnitude="Their replacement has not started a league match this season.")  # fmt: skip


# --------------------------------------------------- 2. credible observation and source
def test_own_credible_observation_with_named_source_passes(env, monkeypatch):
    own = (lambda s: _own(s, kind="credible_observation", evidence=(),
                          source="Club press conference, 12 December"),)  # fmt: skip
    _passes(env, monkeypatch, own=own, basis=_fact_basis)


def test_own_credible_observation_without_source_is_rejected(env, monkeypatch):
    own = (lambda s: _own(s, kind="credible_observation", evidence=()),)
    _rejected(env, monkeypatch, "credible_observation_without_source", own=own,
              basis=_fact_basis)  # fmt: skip


def test_unsourced_owner_report_is_an_owner_observation_not_a_credible_one(env, monkeypatch):
    """The owner gave no source: classified as credible_observation it is rejected;
    as owner_observation (what the instructions now say) it passes."""
    _rejected(env, monkeypatch, "credible_observation_without_source",
              kind="credible_observation")  # fmt: skip


def test_unsourced_owner_report_classified_as_owner_observation_passes(env, monkeypatch):
    _passes(env, monkeypatch, kind="owner_observation")


# ------------------------------------------------------------ 3. outcome consistency
def test_full_agreement_on_the_owners_value_passes(env, monkeypatch):
    _passes(env, monkeypatch, outcome="full_agreement", value="-0.25")


def test_full_agreement_on_a_different_value_is_rejected(env, monkeypatch):
    _rejected(env, monkeypatch, "full_agreement_inconsistent", outcome="full_agreement",
              value="-0.20")  # fmt: skip


def test_settling_on_a_different_value_is_partial_agreement(env, monkeypatch):
    _passes(env, monkeypatch, outcome="partial_agreement", value="-0.20")


def test_partial_agreement_that_differs_on_nothing_is_rejected(env, monkeypatch):
    _rejected(env, monkeypatch, "partial_agreement_inconsistent",
              outcome="partial_agreement", value="-0.25")  # fmt: skip


def test_conditional_agreement_without_a_condition_is_rejected(env, monkeypatch):
    _rejected(env, monkeypatch, "conditional_agreement_without_conditions",
              outcome="conditional_agreement")  # fmt: skip


def test_disagreement_needs_an_open_element_or_a_countering_one(env, monkeypatch):
    _rejected(env, monkeypatch, "disagreement_inconsistent",
              outcome="constructive_disagreement", proposal=False)  # fmt: skip


def test_disagreement_with_her_own_countering_element_passes(env, monkeypatch):
    own = (lambda s: _own(s, bearing="counters",
                          text="The research already priced the absence."),)  # fmt: skip
    _passes(env, monkeypatch, outcome="constructive_disagreement", proposal=False, own=own)


# ---------------------------------------------------------------------- 5. overrides
def test_override_written_as_override_passes(env, monkeypatch):
    _passes(env, monkeypatch)  # op override, overrides_research_effect, research_ref


@pytest.mark.parametrize("op,relation,ref,code", [
    ("override", "adds_to_research", True, "override_relation_required"),
    ("override", "adds_to_research", False, "override_relation_required"),
    ("add", "overrides_research_effect", True, "override_requires_override_op"),
])  # fmt: skip
def test_override_must_be_identified_as_one(env, monkeypatch, op, relation, ref, code):
    _rejected(env, monkeypatch, code, op=op, relation=relation, ref=ref)


def test_override_reducing_the_research_effect_passes(env, monkeypatch):
    """The S5 shape: a Small reduction of Lucy's own research effect."""
    _passes(env, monkeypatch, outcome="partial_agreement", value="-0.10")


# ----------------------------------------------------- instructions and compatibility
def test_instructions_state_each_rule_and_policy_is_unchanged():
    t = c2b.INSTRUCTIONS
    for rule in (c2b.SOURCE_RULE, c2b.OUTCOME_RULE, c2b.OVERRIDE_RULE, c2b.MAGNITUDE_RULE,
                 c2b.BASIS_RULE):  # fmt: skip
        assert rule in t
    assert c2b.HARNESS_VERSION == "c2b.harness/10"
    assert "an adopted owner value as full_agreement and any other settled value as" in t
    assert "partial_agreement" in t and "settle on a value" not in c2b.MAGNITUDE_RULE
    # the magnitude rule explains a size, never demands proof or discourages one
    assert "not proof of the exact number" in c2b.MAGNITUDE_RULE
    assert "never lowers the size the evidence supports" in c2b.MAGNITUDE_RULE
    # validator rules digest unchanged: the waiting S2 point replays under the same policy
    assert sc.COLLAB_POLICY_VERSION == POLICY_AT_4D
    assert sc.COLLAB_POLICY_VERSION in sc.REPLAY_POLICIES


def test_waiting_point_reassessed_under_harness_9_keeps_the_sealed_research(env, monkeypatch):
    """An argument recorded before the reassessment (as S2's is) is answered under the new
    instructions; the sealed research and its record are untouched."""
    svc = researched(env[1])
    before = svc.research_view(D.MAIN)
    _script(monkeypatch, lambda r: _answer(r, value="-0.10"))
    challenge(svc)
    assert _reply(svc).role == "lucy"
    after = svc.research_view(D.MAIN)
    assert after["revisions"] == [] and after["finals"] == before["finals"]
    assert after["discussion"]["finals"]["home"] != before["finals"]["home"]["final"]


def test_band_codes_are_recorded_not_unclassified():
    """Stage 4E diagnostics fix: the band codes keep their qualifier; free text never."""
    from diski9.lucy import collaboration as co

    R = lambda c: sc.Reason(c, "layer.J1", "x")  # noqa: E731
    r = co.rejection(sc.JudgementRejected([R("collaborative_effect_band_unmet:moderate")]))
    assert r["codes"] == ["collaborative_effect_band_unmet:moderate"]
    assert co.diagnostic_marks({"rejection": r}) == (
        "diagnostic:invalid_response:collaborative_effect_band_unmet:moderate",
    )
    for bad in ("band_unmet:Moderate", "band_unmet:a b", "x:y:z", "free: text"):
        assert co.rejection(sc.JudgementRejected([R(bad)]))["codes"] == ["unclassified"]
