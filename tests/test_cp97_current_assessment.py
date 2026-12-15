"""CP9.7 current assessment (Option B, owner-approved 15 Dec 2026): one derived Lucy
assessment, acceptance scope, conditional separation, no drift through acceptance, and
the legacy decline-only rule.

Offline and deterministic (scripted assessments through the real collaboration engine;
no provider call). PostgreSQL pathways: ``tests/backend/test_backend_cp97_current.py``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from diski9.lucy import current

from . import demo_store as D
from .test_cp96f_collab_scope import (
    TARGET,
    base,
    effect,
    new_information_if_confirmed,
    researched,
)

FITNESS = {"category": "fitness", "side": "home"}


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from diski9.football_tools import FootballStore

    path = tmp_path_factory.mktemp("lucy_ca") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def judged(value, *, cat="squad", ev="event-e1", aid="J1", op="add", target=None,
           outcome="full_agreement", kind="owner_observation"):  # fmt: skip
    """A scripted reassessment adding (or replacing) one collaborative adjustment on the
    owner's subjective observation - no research evidence, no formal revision."""

    def build(req):
        el = req["owner_argument"]["elements"][0]
        adj = {"id": aid, "category": cat, "side": "home", "event_key": ev,
               "mechanism": "fatigue_rotation" if cat == "fitness" else effect(req)["mechanism"],
               "value": value, "relation": "adds_to_research", "research_ref": None,
               "basis": [el["id"]], "conditional": False, "condition_ids": [],
               "magnitude_basis": None, "incorporation_basis": None,
               "incremental_rationale": "Not assessed in the research."}  # fmt: skip
        o = {"op": op, "adj": adj, **({"target_id": target} if target else {})}
        return base(req, outcome, kind, "accepted", "Your own viewing.",
                    "On what you saw, I'd move it.", proposal={"ops": [o]})  # fmt: skip

    return build


def disagrees(req):
    return base(
        req,
        "constructive_disagreement",
        "owner_observation",
        "not_accepted",
        "One viewing is not enough to move it.",
        "I'd keep the adjustment where it is: the evidence still points that way.",
    )


def challenge(svc, run_id, target=TARGET, text="Their squad looks thinner."):
    return svc.research_challenge(run_id, text, target=target, confirmed=True,
                                  kind="owner_observation")  # fmt: skip


def view(svc):
    return svc.research_view(D.MAIN)


# ------------------------------------------------------------------- pure resolver
def _round(seq, kind, content, snapshot=None):
    return SimpleNamespace(seq=seq, kind=kind, content=content, snapshot=snapshot)


def _snap(h, squad, cond=None):
    vals = {"squad": {"home": squad, "away": "0.00"}}
    s = {"snapshot_hash": h, "values": vals, "unconditional": None}
    if cond is not None:  # conditional adjustment present: unconditional excludes it
        s["values"] = {"squad": {"home": cond, "away": "0.00"}}
        s["unconditional"] = {"values": vals, "finals": None}
    return s


def test_accepted_is_the_latest_agreement_not_withdrawn():
    t = SimpleNamespace(initial_snapshot=_snap("a" * 64, "-0.15"), rounds=(
        _round(2, "assessment", {}, _snap("b" * 64, "-0.20")),
        _round(3, "agreement", {"snapshot_hash": "b" * 64}),
        _round(5, "assessment", {}, _snap("c" * 64, "-0.30")),
        _round(6, "agreement", {"snapshot_hash": "c" * 64}),
    ))  # fmt: skip
    assert current.accepted(t)["seq"] == 6
    t.rounds += (_round(7, "agreement_withdrawn", {"agreement_seq": 6}),)
    assert current.accepted(t)["snapshot_hash"] == "b" * 64  # the previous one applies
    assert current.accepted(SimpleNamespace(initial_snapshot={}, rounds=())) is None


def test_scope_is_every_changed_slot_and_empty_when_unchanged():
    a = {"squad": {"home": "-0.15", "away": "0.00"}, "fitness": {"home": "0.00", "away": "0.00"}}
    b = {"squad": {"home": "-0.20", "away": "0.00"}, "fitness": {"home": "-0.10", "away": "0.00"}}
    s = current.scope(a, b)
    assert [(x["category"], x["before"], x["after"]) for x in s] == [
        ("squad", "-0.15", "-0.20"), ("fitness", "0.00", "-0.10")]  # fmt: skip
    assert current.scope(a, a) == [] and current.scope_digest(s) != current.scope_digest([])


def test_conditional_values_are_never_part_of_the_current_values():
    s = _snap("d" * 64, "-0.15", cond="-0.25")  # -0.10 only if a condition holds
    assert current.unconditional_values(s)["squad"]["home"] == "-0.15"


# ------------------------------------------------------- the three scenarios (A-C)
def test_full_agreement_accepted_becomes_lucys_assessment(store):
    svc, run_id, _ = researched(store, [judged("-0.05")])
    before = view(svc)["assessment"]
    assert before["kind"] == "research"
    challenge(svc, run_id)
    v = view(svc)
    assert v["assessment"]["finals"] == before["finals"]  # not current until accepted
    assert v["unaccepted"]["scope"] == [{"category": "squad", "side": "home",
                                         "before": "-0.15", "after": "-0.20"}]  # fmt: skip
    svc.research_agree(run_id)
    v = view(svc)
    assert v["assessment"]["kind"] == "accepted" and v["unaccepted"] is None
    assert v["assessment"]["values"]["squad"]["home"] == "-0.20"
    assert v["assessment"]["finals"]["home"]["categories"] == "-0.20"
    assert v["finals"]["home"]["categories"] == "-0.15"  # sealed research unchanged


def test_disagreement_changes_nothing_and_leaves_nothing_to_accept(store):
    svc, run_id, _ = researched(store, [disagrees])
    challenge(svc, run_id)
    v = view(svc)
    assert v["unaccepted"] is None and v["assessment"]["kind"] == "research"
    assert (v["discussion"] or {}).get("scope") == []


def test_conditional_reassessment_never_becomes_current(store):
    svc, run_id, _ = researched(store, [new_information_if_confirmed])
    svc.research_challenge(run_id, "Reported ill.", target=TARGET, confirmed=True,
                           kind="credible_observation", source="Local paper")  # fmt: skip
    v = view(svc)
    assert v["unaccepted"] is None  # the unconditional values did not change
    assert v["discussion"]["conditional"]  # the scenario is shown separately
    svc.research_agree(run_id)  # a (conditional) agreement
    v = view(svc)
    assert v["assessment"]["values"]["squad"]["home"] == "-0.15"  # never the condition


# --------------------------------------------------- scope across unrelated points
def test_not_now_then_an_unrelated_point_discloses_both_changes(store):
    svc, run_id, _ = researched(store, [
        judged("-0.10"), judged("-0.10", cat="fitness", ev="event-f9", aid="J2")])  # fmt: skip
    challenge(svc, run_id)  # squad: shown, then "Not now" (nothing is written)
    challenge(svc, run_id, target=FITNESS, text="They look tired.")
    scope = view(svc)["unaccepted"]["scope"]
    assert [(s["category"], s["before"], s["after"]) for s in scope] == [
        ("squad", "-0.15", "-0.25"), ("fitness", "0.00", "-0.10")]  # fmt: skip


def test_a_return_to_the_accepted_value_is_not_a_change(store):
    svc, run_id, _ = researched(store, [
        judged("-0.10"), judged("-0.20", aid="J3", op="replace", target="J1"),
        judged("-0.10", aid="J4", op="replace", target="J3")])  # fmt: skip
    challenge(svc, run_id)
    svc.research_agree(run_id)  # accepted: squad -0.25
    challenge(svc, run_id, text="Even thinner.")  # provisional -0.35
    assert view(svc)["unaccepted"]["scope"][0]["after"] == "-0.35"
    challenge(svc, run_id, text="On reflection, as you had it.")  # back to -0.25
    v = view(svc)
    assert v["unaccepted"] is None and v["assessment"]["values"]["squad"]["home"] == "-0.25"


# ------------------------------------------------------------------- no drift
def test_acceptance_never_resets_the_bands_or_moves_the_anchor(store):
    """Accept -0.20 of a subjective observation (Small band: 0.25 in total against the
    anchor); a later replacement to -0.30 is still measured against the anchor, so it is
    refused even though -0.20 was accepted. The anchor itself never moves."""
    svc, run_id, _ = researched(store, [
        judged("-0.20"), judged("-0.30", aid="J2", op="replace", target="J1")])  # fmt: skip
    challenge(svc, run_id)
    anchor = view(svc)["discussion"]["anchor"]
    svc.research_agree(run_id)
    assert view(svc)["discussion"]["anchor"] == anchor
    challenge(svc, run_id, text="Even thinner.")
    st = svc.research_challenge_status(run_id)
    assert st["outcome"] == "rejected"
    assert any(c.startswith("collaborative_band_unmet") for c in st["rejection"]["codes"])
    v = view(svc)
    assert v["assessment"]["values"]["squad"]["home"] == "-0.35" and v["unaccepted"] is None


def test_repeated_accepts_cannot_walk_past_the_band(store):
    """Each step is small, each is accepted; the total against the anchor still stops
    at the band edge (property over a sequence)."""
    steps = [judged("-0.10"), judged("-0.20", aid="J2", op="replace", target="J1"),
             judged("-0.25", aid="J3", op="replace", target="J2"),
             judged("-0.30", aid="J4", op="replace", target="J3")]  # fmt: skip
    svc, run_id, _ = researched(store, steps)
    outcomes = []
    for i in range(4):
        challenge(svc, run_id, text=f"Point {i}")
        st = svc.research_challenge_status(run_id)
        outcomes.append(st["outcome"])
        if st["outcome"] == "rejected":
            assert any(c.startswith("collaborative_band_unmet")
                       for c in st["rejection"]["codes"])  # fmt: skip
        if view(svc)["unaccepted"]:
            svc.research_agree(run_id)
    assert outcomes == ["assessed", "assessed", "assessed", "rejected"]
    assert view(svc)["assessment"]["values"]["squad"]["home"] == "-0.40"  # -0.15 + -0.25


def test_no_conversation_path_creates_a_formal_revision(store):
    svc, run_id, _ = researched(store, [judged("-0.05")])
    challenge(svc, run_id)
    assert view(svc)["revisions"] == []
    import diski9.lucy.collaboration as wc

    assert not hasattr(wc.JudgementDesk, "_offer_revision")  # D1's path is gone


# -------------------------------------------------- consistency across surfaces
def test_owner_scenario_starts_from_the_current_assessment(store):
    """The owner's what-if is built on Lucy's accepted assessment, not the original
    research, and it lapses when the accepted assessment changes."""
    from diski9.lucy.service import scenario_base

    svc, run_id, _ = researched(store, [judged("-0.05")])
    challenge(svc, run_id)
    svc.research_agree(run_id)  # current: squad home -0.20, 1.31
    v = view(svc)
    base = scenario_base(v)
    assert base["finals"] == v["assessment"]["finals"]
    assert {(f["category"], f["side"], f["value"]) for f in base["factors"]} == {
        ("squad", "home", "-0.20")}  # fmt: skip
    from diski9.lucy import owner_scenario as osc

    out = osc.compute({"area": "squad", "side": "home", "semantics": "replace",
                       "value": "-0.30"}, base, home="Brookvale", away="Ashford")  # fmt: skip
    assert out.record["before"] == "-0.20" and out.record["after"] == "-0.30"
    assert out.record["finals"]["home"]["research"] == "1.31"  # her current figure
    assert out.model_view()["based_on"].startswith("Lucy's assessment (her current")
    svc.set_context(None, D.MAIN)  # the service path the owner's what-if takes
    rec = svc.keep_scenario({"area": "squad", "side": "home", "semantics": "replace",
                             "value": "-0.30"}, D.MAIN)  # fmt: skip
    assert rec["before"] == "-0.20" and rec["finals"]["home"]["research"] == "1.31"
    assert rec["accepted_snapshot"] == v["assessment"]["accepted_snapshot"]


# ----------------------------------------------------- D-6: Lucy's price perspective
def _value_result():
    return {"status": "ok", "data": {"fixture_id": D.MAIN, "outcomes": [
        {"pick": "1X2 HOME", "reference_odds": "2.60", "market_p": 0.37,
         "quoted": {"odds": 3.0}},
        {"pick": "1X2 AWAY", "reference_odds": "2.70", "market_p": 0.35}]}}  # fmt: skip


def test_lucy_price_perspective_uses_her_current_assessment_with_its_basis(store):
    from diski9.lucy.registry import LUCY_PRICE_NOTE, with_lucy_perspective
    from diski9.odds.value import expected_value

    svc, run_id, _ = researched(store, [judged("-0.05")])
    challenge(svc, run_id)  # an unaccepted reassessment exists: never used silently
    v = view(svc)
    out = with_lucy_perspective(_value_result(), v)
    home = out["data"]["outcomes"][0]["lucy_perspective"]
    p = v["assessment"]["probabilities"]["research"]["home"]
    assert home["probability"] == p and p != v["unaccepted"]["probabilities"]["research"]["home"]
    assert home["estimated_ev"] == expected_value(p, 2.60)
    assert home["estimated_ev_at_quote"] == expected_value(p, 3.0)
    assert out["data"]["lucy_perspective_basis"].endswith("(her original research)")
    assert LUCY_PRICE_NOTE in out["notes"] and "never a portfolio basis" in LUCY_PRICE_NOTE
    svc.research_agree(run_id)  # accepted: now her assessment moves, basis says so
    v = view(svc)
    out = with_lucy_perspective(_value_result(), v)
    assert out["data"]["outcomes"][0]["lucy_perspective"]["probability"] == (
        v["assessment"]["probabilities"]["research"]["home"])  # fmt: skip
    assert "accepted reassessments" in out["data"]["lucy_perspective_basis"]


def test_lucy_price_perspective_refuses_without_numbers():
    from diski9.lucy.registry import with_lucy_perspective

    out = with_lucy_perspective(_value_result(), {"available": True, "state": "C"})
    assert out["data"]["lucy_perspective"] == {"available": False,
                                               "reason": "no_numerical_research"}  # fmt: skip
    assert with_lucy_perspective({"status": "unavailable"}, None) == {"status": "unavailable"}


# ------------------------------------------ 4A: a newer anchor and earlier acceptances
def test_a_newer_anchor_leaves_earlier_acceptances_in_history(store):
    """Accepted reassessments made on the original research are no longer part of Lucy's
    assessment once an approved revision replaces it; they stay in history and the owner
    is told so (panel and conversation tool)."""
    import json

    from diski9.app.lucy_research_ui import HISTORY_NOTE, findings
    from diski9.lucy.context import resolve_context
    from diski9.lucy.registry import build_registry

    from .test_app import _text

    svc, run_id, _ = researched(store, [judged("-0.05")])
    challenge(svc, run_id)
    svc.research_agree(run_id)  # accepted on the original research
    assert view(svc)["earlier_acceptances"] == []
    _, owner = svc._owner()
    o = svc.desk._check(owner)
    raw = svc.desk._own_run(o, run_id).record["proposal"]
    raw = json.loads(json.dumps(raw).replace('"-0.15"', '"-0.10"'))
    seq = svc.desk.propose_revision(owner, run_id, raw, reason="new evidence")
    svc.desk._svc(o).decide_revision(run_id, seq, user_id=o.user_id, decision="approved",
                                     at=svc.runtime.clock())  # fmt: skip
    v = view(svc)
    assert v["anchor"]["kind"] == "revision" and v["assessment"]["kind"] == "research"
    assert v["assessment"]["finals"]["home"]["final"] == "1.41"  # the revision, not -0.20
    [h] = v["earlier_acceptances"]
    assert h["anchor"]["kind"] == "original" and h["changes"][0]["after"] == "-0.20"
    c = resolve_context(store, D.MAIN)
    assert HISTORY_NOTE in _text(findings(svc, c))
    tool = build_registry(store, c, research=lambda f: svc.research_view(f)).call(
        "research_findings", {}
    )
    assert "earlier_accepted_reassessments" in tool["lucy_assessment"]
