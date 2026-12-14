# ruff: noqa: F811 - the shared ``env`` fixture is a test argument
"""CP9.7 Stage 4D (owner-approved Option 1): offline correction package after live S4.

Part 1 - collaborative reassessment support ids. Live S4 was rejected with exactly one
code, ``unknown_basis_element`` (no ``basis_not_accepted``): the answer's adjustment basis
named an accepted element plus at least one id the discussion does not contain. These
tests reproduce that code set offline through the real pipeline, show that the same
legitimate subjective judgement written with the permitted support ids passes the
unchanged validators, and pin the corrected instructions and the id-only diagnostics.
"""

from __future__ import annotations

import pytest

from diski9.lucy import collaboration as collab
from diski9.match_research import policy
from diski9.match_research import scenario as sc
from diski9.research_eval import c2b

from .test_cp96s3 import challenge, researched
from .test_cp96s3_collab import _reply, _script, env  # noqa: F401 - fixture

SEEN: dict = {}


def _answer(req, *, basis, value="-0.10", own=None, kind="subjective_judgement",
            standing="accepted"):  # fmt: skip
    """One assessment of the owner's replace-argument on the demo research: the research
    squad effect -0.15 is reduced to ``value`` (the S4 shape: a smaller adjustment)."""
    SEEN["req"] = req
    arg, ids = req["owner_argument"], req["respond_with"]
    el, t = arg["elements"][0], arg["target"]
    eff = next(e for e in req["sealed_research"]["effects"]
               if e["ref"].startswith(f"categories.{t['category']}."))  # fmt: skip
    a = {"kind": "assessment", "id": ids["assessment_id"], "argument_id": ids["argument_id"],
         "outcome": "partial_agreement", "uncertainty": "His minutes are not confirmed.",
         "confidence": "medium", "rationale": "A bench role makes a smaller lift reasonable.",
         "reconsiders": None, "alternative": None, "conditions": None,
         "elements": own(ids["assessment_id"], eff) if own else None,
         "element_assessments": [{"element_id": el["id"], "kind": kind, "standing": standing,
                                  "note": "a fair reading of his likely minutes",
                                  "market_basis": False, "bearing": "supports"}]}  # fmt: skip
    a["proposal"] = {"ops": [{"op": "override", "adj": {
        "id": "J1", "category": t["category"], "side": t["side"],
        "event_key": t.get("event_key"), "mechanism": eff["mechanism"], "value": value,
        "relation": "overrides_research_effect", "research_ref": eff["ref"],
        "basis": basis(el, eff, ids["assessment_id"]), "conditional": False,
        "condition_ids": [], "magnitude_basis": None,
        "incremental_rationale": "replaces the research effect with a smaller lift",
        "incorporation_basis": None}}]}  # fmt: skip
    return a


def _run(env, monkeypatch, **kw):
    _script(monkeypatch, lambda r: _answer(r, **kw))
    svc = researched(env[1])
    challenge(svc)
    return svc, _reply(svc)


def _marks(turn):
    return tuple(x for x in (turn.checked or ()) if str(x).startswith("diagnostic:"))


# ------------------------------------------------------- reproduction of the S4 code set
def test_s4_code_set_reproduced_accepted_element_plus_research_evidence_id(env, monkeypatch):
    """Exactly the live code set: an accepted element plus a research evidence id."""
    _, last = _run(env, monkeypatch, basis=lambda el, eff, s: [el["id"], *eff["evidence_ids"]])
    assert last.role == "notice" and "didn't pass the research checks" in last.text
    codes = {m.split(":")[2] for m in _marks(last) if m.startswith("diagnostic:invalid_")}
    assert codes == {"unknown_basis_element"}  # the live S4 set, nothing else


@pytest.mark.parametrize("label,basis,expected", [
    # only an evidence id: the code set differs from S4 (basis_not_accepted added)
    ("evidence_only", lambda el, eff, s: list(eff["evidence_ids"]),
     {"unknown_basis_element", "basis_not_accepted"}),
    # the argument id instead of its element id
    ("argument_id", lambda el, eff, s: [el["id"].split(".")[0]],
     {"unknown_basis_element", "basis_not_accepted"}),
    # an undefined own element next to the owner's accepted element: S4's set too
    ("undefined_own", lambda el, eff, s: [el["id"], f"{s}.e9"], {"unknown_basis_element"}),
    # a research effect reference is not an id at all
    ("effect_ref", lambda el, eff, s: [eff["ref"]], {"invalid_id"}),
])  # fmt: skip
def test_other_basis_mistakes_and_their_code_sets(env, monkeypatch, label, basis, expected):
    """Which shapes can and cannot have produced the S4 diagnostic (confirmed vs inferred)."""
    _, last = _run(env, monkeypatch, basis=basis)
    codes = {m.split(":")[2] for m in _marks(last) if m.startswith("diagnostic:invalid_")}
    assert last.role == "notice" and codes == expected, label


# ----------------------------------------------- the same judgement, correctly supported
def test_same_subjective_judgement_with_permitted_support_passes_and_moves_the_number(
        env, monkeypatch):  # fmt: skip
    """The owner's accepted subjective judgement of size is on its own a valid basis for a
    Small change: no new evidence and no proof of the exact size."""
    svc, last = _run(env, monkeypatch, basis=lambda el, eff, s: [el["id"]])
    from . import demo_store as D

    assert last.role == "lucy" and "bench role makes a smaller lift" in last.text
    v = svc.research_view(D.MAIN)
    assert v["discussion"]["finals"]["home"] != v["finals"]["home"]["final"]
    assert v["revisions"] == []  # judgement alone is discussion, never a formal revision


def test_lucy_own_subjective_judgement_is_a_permitted_basis(env, monkeypatch):
    def own(sid, eff):
        return [{"id": f"{sid}.e1", "text": "Fewer minutes means less of his threat.",
                 "kind": "subjective_judgement", "bearing": "supports", "evidence_ids": [],
                 "premises": [], "external_reference": None, "suggested_kind": None,
                 "confidence": None}]  # fmt: skip

    _, last = _run(env, monkeypatch, own=own,
                   basis=lambda el, eff, s: [el["id"], f"{s}.e1"])  # fmt: skip
    assert last.role == "lucy"


def test_research_evidence_enters_the_basis_through_lucys_own_cited_fact(env, monkeypatch):
    """The permitted route for sealed evidence: her own verified_fact citing it."""

    def own(sid, eff):
        return [{"id": f"{sid}.e1", "text": "The research records his availability.",
                 "kind": "verified_fact", "bearing": "supports",
                 "evidence_ids": list(eff["evidence_ids"]), "premises": [],
                 "external_reference": None, "suggested_kind": None, "confidence": None}]  # fmt: skip

    _, last = _run(env, monkeypatch, own=own,
                   basis=lambda el, eff, s: [el["id"], f"{s}.e1"])  # fmt: skip
    assert last.role == "lucy"


def test_unaccepted_basis_is_still_rejected(env, monkeypatch):
    _, last = _run(env, monkeypatch, standing="not_accepted",
                   basis=lambda el, eff, s: [el["id"]])  # fmt: skip
    # rejected (the outcome check fires first here); nothing moves
    assert last.role == "notice"
    assert any(m.startswith("diagnostic:invalid_response:") for m in _marks(last))


# ---------------------------------------------------------------- instructions and schema
def test_instructions_and_schema_state_the_basis_rule_without_changing_validators():
    t = c2b.INSTRUCTIONS
    assert c2b.BASIS_RULE in t and c2b.HARNESS_VERSION == "c2b.harness/10"
    for phrase in (
        "basis lists element ids only, each one you have accepted",
        "Research evidence ids such as E7 never go in basis",
        "goes in research_ref, not in basis",
        "add your own verified_fact element citing it in evidence_ids",
        "is on its own a valid basis for a Small change",
        "no proof of the exact size",
    ):
        assert phrase in t, phrase
    adj = c2b._adjustment_schema()["properties"]["basis"]
    assert adj["type"] == "array" and "never research evidence ids" in adj["description"]
    # validators, policy and bands unchanged: the waiting S2 thread still replays
    assert sc.COLLAB_POLICY_VERSION in sc.REPLAY_POLICIES
    assert [(b, str(u)) for b, u in policy.BANDS] == [
        ("small", "0.25"), ("moderate", "0.50"), ("substantial", "1.00"), ("exceptional", "2.00"),
    ]  # fmt: skip
    # the existing behavioural guidance is intact around the new sentence
    for kept in (
        "independent, not stubborn; accommodating, not submissive",
        "new evidence or an error in your research is not required",
        "owner's confidence, insistence",
    ):
        assert kept in t


# ------------------------------------------------------------------- id-only diagnostics
def test_diagnostics_record_offending_ids_only(env, monkeypatch):
    _, last = _run(env, monkeypatch, basis=lambda el, eff, s: [el["id"], *eff["evidence_ids"]])
    marks = _marks(last)
    refs = [m for m in marks if m.startswith("diagnostic:ref:")]
    assert refs and all(m.startswith("diagnostic:ref:unknown_basis_element=") for m in refs)
    assert "diagnostic:argument:A1" in marks
    # nothing but ids: no rationale, uncertainty or argument wording is stored
    for m in marks:
        assert "bench" not in m and "minutes" not in m and " " not in m


def test_ref_extraction_ignores_free_text_and_caps():
    from diski9.match_research.contracts import Reason

    exc = sc.JudgementRejected([
        Reason("unknown_basis_element", "layer.J1", "E7, A1, not an id!"),
        Reason("unknown_evidence", "argument.elements[0]", "E9 is not in the anchor research"),
        Reason("basis_not_accepted", "layer.J1", "every basis element must be accepted"),
        *[Reason("unknown_premise", "x", f"P{i}") for i in range(20)],
    ])  # fmt: skip
    r = collab.rejection(exc)
    assert r["refs"][:3] == ["unknown_basis_element=E7", "unknown_basis_element=A1",
                             "unknown_evidence=E9"]  # fmt: skip
    assert len(r["refs"]) == collab.MAX_DIAG_REFS
    assert not any("not" in x or "every" in x for x in r["refs"])


# ------------------------------------------------------------------ Part 2 and 3 guidance
def test_comparison_and_value_guidance_and_schemas():
    from diski9.lucy import assistant, registry

    flat = " ".join(assistant.WORKSPACE_RULES.split())
    full = " ".join(assistant.WHAT_IF_RULES.split())
    # Stage 4F (C1) supersedes: the replaced pick by its team or a row key, found for you
    assert "the replaced pick's team" in full
    d = " ".join(registry.PORTFOLIO_WHAT_IF_DESCRIPTION.split())
    assert "replaced_N: the replaced pick's team or match" in d and "snapshot row key" in d
    props = registry._what_if_schema()["properties"]
    assert props["replaced_1"]["type"] == "string" and "position_1" not in props
    for phrase in (
        "For one selection use selection_value",
        "a price the owner quotes goes in quoted_odds",
        "say which probability you use",
        "synthetic in a development round), never a current bookmaker price",
        "without assuming they are mistaken",
        "A higher probability than the market is not value by itself",
    ):
        assert phrase in flat, phrase
    assert "quoted_odds" in registry.SELECTION_VALUE_DESCRIPTION
    assert registry.CHECKED["selection_value"] == "the price and value"


def test_every_compact_snapshot_row_carries_the_selection_identity():
    from diski9.owner_tools import portfolio as pf

    short = pf._compact_row({"position": 3, "selection_key": "7|BTTS|BTTS_YES"})
    assert short == {"pos": 3, "key": "7|BTTS|BTTS_YES", "status": "frozen"}
    full = {"position": 2, "selection_key": "7|1X2|HOME", "fixture_id": 7, "match": "A v B",
            "pick": "1X2 HOME", "bucket_name": "Foundation", "reference_odds": "1.80",
            "market": {"probability": 0.5}, "model": {"available": False},
            "your_view": {"available": False}}  # fmt: skip
    assert pf._compact_row(full)["key"] == "7|1X2|HOME"
