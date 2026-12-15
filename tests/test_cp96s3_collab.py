"""CP9.6 Stage 3 owner refinements R1-R6 (12 Dec 2026), offline.

R2/R3: flexible but independent judgement (instruction text only; validators, bands and
limits unchanged) and a natural reply that separates agreement with the reasoning from
whether the number changes. R4: the owner's scenario (deterministic Goal Model preview,
in memory, never Lucy's view). R5 is covered in ``test_cp96s3.py``. R6: the bounded
conversational fact-check over the existing service.
"""

from __future__ import annotations

import copy
import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from diski9.app.lucy_views import options, select
from diski9.lucy import fact_tool
from diski9.lucy import owner_scenario as osc
from diski9.lucy.demo import demo_owner
from diski9.match_research import calculation, policy
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_eval import c2b
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service.authorisation import SyntheticAuthoriser
from diski9.research_service.settings import ResearchRuntime, TrustedOwner

from . import demo_store as D
from .research_fakes import CONSULTED_URL, FakeClient, final_response
from .test_cp96s3 import assessments, challenge, researched, rounds


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.football_tools import FootballStore

    path = tmp_path_factory.mktemp("lucy_s3c") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    return data, FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


# ------------------------------------------------------------------ R2 guidance
def test_instructions_ask_for_independent_but_flexible_judgement():
    t = c2b.INSTRUCTIONS
    for phrase in (
        "the facts, the relevance of a factor, or its magnitude",
        "your own estimates, not established facts",
        "new evidence or an error in your research is not required",
        "repetition alone is never a reason to move",
        "an override of that research effect",
        "never a second effect on the same event",
        "whether the number changes and to what",
        # CP9.7 Stage 2a (harness/7): the approved G.3 wording replaces "never split the
        # difference mechanically" and "keeping your value is a valid outcome"; keeping a
        # value remains valid with a substantive football reason, and no mechanical
        # midpoint is required
        "no arithmetic midpoint is required, and never an off-grid value",
        "if you keep your value, give a substantive football reason",
    ):
        assert phrase in t, phrase
    assert "never split the difference mechanically" not in t
    # the earlier anti-pressure rule survives (pressure alone still never moves her)
    assert "owner's confidence, insistence" in t and "an owner assertion or subjective view" in t


def test_validators_bands_and_limits_are_unchanged():
    assert [(b, str(u)) for b, u in policy.BANDS] == [
        ("small", "0.25"), ("moderate", "0.50"), ("substantial", "1.00"), ("exceptional", "2.00"),
    ]  # fmt: skip
    from diski9.match_research.framework import limit

    assert (limit("context"), limit("squad")) == (Decimal("1.00"), Decimal("2.00"))
    s = c2b.assessment_schema()
    assert s["properties"]["outcome"]["enum"]  # the schema itself is untouched
    assert "magnitude" not in str(s["properties"]["element_assessments"])


# ----------------------------------------------- R2/R3 through the real pipeline
def _assessment(req, *, outcome, standing, kind, value=None, rationale, lucy_fact=False):
    """A scripted assessment of the owner's argument on the demo research."""
    arg, ids = req["owner_argument"], req["respond_with"]
    el = arg["elements"][0]
    target = arg["target"]
    eff = next(e for e in req["sealed_research"]["effects"]
               if e["ref"].startswith(f"categories.{target['category']}."))  # fmt: skip
    a = {"kind": "assessment", "id": ids["assessment_id"], "argument_id": ids["argument_id"],
         "outcome": outcome, "uncertainty": "Line-ups are not confirmed.",
         "confidence": "medium", "rationale": rationale, "reconsiders": None,
         "alternative": None, "conditions": None, "elements": None, "proposal": None,
         "element_assessments": [{"element_id": el["id"], "kind": kind, "standing": standing,
                                  "note": "n", "market_basis": False, "bearing": "supports"}]}  # fmt: skip
    if value is not None:
        basis = [el["id"]]
        if lucy_fact:
            a["elements"] = [{"id": "L1", "text": "The research records this.",
                              "kind": "verified_fact", "bearing": "supports",
                              "evidence_ids": list(eff["evidence_ids"]), "premises": [],
                              "external_reference": None, "suggested_kind": None,
                              "confidence": None}]  # fmt: skip
            basis.append("L1")
        a["proposal"] = {"ops": [{"op": "override", "adj": {
            "id": "J1", "category": target["category"], "side": target["side"],
            "event_key": target.get("event_key"), "mechanism": eff["mechanism"],
            "value": value, "relation": "overrides_research_effect",
            "research_ref": eff["ref"], "basis": basis, "conditional": False,
            "condition_ids": [], "magnitude_basis": "a reweighting of the same evidence",
            "incremental_rationale": "replaces the research effect",
            "incorporation_basis": None}}]}  # fmt: skip
    return a


def _script(monkeypatch, fn):
    import diski9.lucy.demo_research as dr

    monkeypatch.setattr(dr, "demo_assessment", lambda payload: fn(_req(payload)))


def _req(payload):
    import json

    return json.loads(payload["input"]) if isinstance(payload, dict) and "input" in payload \
        else payload  # fmt: skip


def _reply(svc):
    return svc.open().thread().turns[-1]


def test_sound_reweighting_of_accepted_evidence_moves_the_number_without_new_facts(
        env, monkeypatch):  # fmt: skip
    """A judgement-based reweighting (no new evidence) is accepted by the unchanged
    validators inside the Small band, and Lucy's reply says what the number now is."""
    _script(monkeypatch, lambda r: _assessment(
        r, outcome="partial_agreement", standing="accepted", kind="subjective_judgement",
        value="-0.20", rationale="That's a fair way to weigh it: the absence matters a bit "
        "more than I allowed, though not as much as you suggest."))  # fmt: skip
    svc = researched(env[1])
    challenge(svc)
    reply = _reply(svc)
    assert reply.role == "lucy" and "fair way to weigh it" in reply.text
    assert "So I'd now put Brookvale's Squad & Availability adjustment at −0.20 xG " \
           "(it was −0.15 xG; you suggested −0.25 xG)." in reply.text  # fmt: skip
    assert "**" not in reply.text.split("\n")[0]  # no outcome label (R3)
    v = svc.research_view(D.MAIN)
    assert v["discussion"]["finals"]["home"] != v["finals"]["home"]["final"]
    assert v["revisions"] == []  # judgement alone is discussion, never a formal revision


def test_agreeing_with_the_reasoning_but_keeping_the_number_is_said_plainly(env, monkeypatch):
    _script(monkeypatch, lambda r: _assessment(
        r, outcome="partial_agreement", standing="accepted_with_reservations",
        kind="owner_observation", rationale="I agree the absence matters, but I'm not convinced the impact is that "
        "large."))  # fmt: skip
    svc = researched(env[1])
    challenge(svc)
    text = _reply(svc).text
    assert "I agree the absence matters" in text
    assert "So I'm keeping Brookvale's Squad & Availability adjustment at −0.15 xG." in text


def test_weak_argument_gets_a_reasoned_no_and_nothing_moves(env, monkeypatch):
    _script(monkeypatch, lambda r: _assessment(
        r, outcome="constructive_disagreement", standing="not_accepted",
        kind="subjective_judgement", rationale="I don't think that follows from what we "
        "know; a fit striker on Saturday would change my mind."))  # fmt: skip
    svc = researched(env[1])
    challenge(svc)
    text = _reply(svc).text
    assert "would change my mind" in text and "keeping" in text
    assert not (svc.research_view(D.MAIN)["discussion"] or {}).get("active")


def test_a_number_on_a_basis_lucy_did_not_accept_is_still_rejected(env, monkeypatch):
    """Confidence alone: if an assessment tried to move the number on a point Lucy did not
    accept, the unchanged validators reject it and nothing moves."""
    _script(monkeypatch, lambda r: _assessment(
        r, outcome="partial_agreement", standing="not_accepted", kind="owner_observation",
        value="-0.25", rationale="You sound sure, so let's go with it."))  # fmt: skip
    svc = researched(env[1])
    challenge(svc)
    last = _reply(svc)
    assert last.role == "notice" and "didn't pass the research checks" in last.text
    assert not (svc.research_view(D.MAIN)["discussion"] or {}).get("active")


def test_repetition_without_anything_new_starts_no_second_reassessment(
        env, monkeypatch):  # fmt: skip
    """CP9.7 Stage 2a (owner decision T-6): the same point again, with nothing new, is
    refused by the draft_challenge guard before any reservation. Offline: the
    reassessment is a scripted stand-in (``demo_research.demo_assessment``) and the
    reservation is an in-memory test-ledger row; no provider is called. Result: one
    round pair and one simulated reassessment dispatch, and Lucy answers
    conversationally. (Under harness/6 every repetition dispatched a new reassessment;
    this test replaces that expectation.)"""
    seen = []

    def keep(r):
        seen.append(r)
        return _assessment(r, outcome="partial_agreement",
                           standing="accepted_with_reservations",
                           kind="owner_observation",
                           rationale="I see why the absence matters, but my view hasn't "
                           "changed.")  # fmt: skip

    _script(monkeypatch, keep)
    svc = researched(env[1])
    challenge(svc)
    svc.send(
        None,
        "I disagree, the squad effect should be -0.25 instead. Please reassess.",
        bound=svc.binding(),
    )  # the same point again: no action is derived
    assert rounds(svc) == ["owner", "lucy"]  # nothing recorded for the repetition
    assert len(seen) == 1 and assessments(svc).count("reservation") == 1
    text = _reply(svc).text
    assert "won't start another reassessment" in text
    for internal in ("reconsideration", "new_reasoning", "draft_challenge"):
        assert internal not in text
    # the history Lucy sees counts the one substantive round on this effect
    eff = svc.research_view(D.MAIN)["discussion"]["effects"]
    assert [e["substantive_rounds"] for e in eff] == [1]
    assert seen[0]["collaboration_so_far"]["effect_history"]["this_round"] == 1


# ------------------------------------------------------------------ R4 scenario
def _demo_view(store):
    svc = researched(store)
    return svc, svc.research_view(D.MAIN)


def test_scenario_uses_the_goal_model_and_the_hard_limits(env):
    svc, v = _demo_view(env[1])
    out = osc.compute({"area": "squad", "side": "home", "semantics": "replace",
                       "value": "-0.25"}, v, home="Brookvale", away="Ashford")  # fmt: skip
    r = out.record
    base = {s: Decimal(v["finals"][s]["baseline"]) for s in ("home", "away")}
    values = {k: {"home": Decimal(0), "away": Decimal(0)} for k in osc.ALL_KEYS}
    values["squad"]["home"] = Decimal("-0.25")
    p = calculation.preview(SimpleNamespace(state="A", estimated_goals=base,
                                            probabilities=v["probabilities"]["baseline"]),
                            values)  # fmt: skip
    assert r["finals"]["home"]["final"] == str(p.sides["home"].final)
    assert r["probabilities"] == pytest.approx({k: float(x) for k, x in p.probabilities.items()})
    assert {"home", "draw", "away", "btts_yes", "over"} <= set(r["probabilities"])
    assert r["change_words"].startswith("Brookvale's Squad & Availability adjustment −0.15 xG")
    add = osc.compute({"area": "fitness", "side": "away", "semantics": "add", "value": "0.10"},
                      v, home="Brookvale", away="Ashford").record  # fmt: skip
    assert add["finals"]["away"]["final"] == str(Decimal(v["finals"]["away"]["final"]) +
                                                 Decimal("0.10"))  # fmt: skip
    for args, why in (
        ({"value": "-0.27"}, "off_step"),
        ({"value": "abc"}, "bad_value"),
        ({"value": "-2.50"}, "category_limit"),
    ):
        a = {"area": "squad", "side": "home", "semantics": "replace", **args}
        assert osc.compute(a, v, home="H", away="A").problem == why
    # S3 correction: nothing to replace in that area means a separate extra effect
    extra = osc.compute({"area": "tactics", "side": "home", "semantics": "replace",
                         "value": "-0.10"}, v, home="H", away="A")  # fmt: skip
    assert extra.problem is None
    assert extra.record["finals"]["home"]["final"] == str(
        Decimal(v["finals"]["home"]["final"]) - Decimal("0.10")
    )
    c_view = {**v, "state": "C"}
    assert osc.compute({"area": "squad", "side": "home", "semantics": "replace",
                        "value": "-0.25"}, c_view, home="H", away="A").problem == "words_only"  # fmt: skip


def test_scenario_turn_is_free_shown_as_yours_and_never_selected(env):
    svc = researched(env[1])
    before = assessments(svc)
    _, r = svc.send(None, "What if Brookvale's squad adjustment were -0.30?",
                    bound=svc.binding())  # fmt: skip
    assert r.status == "completed" and "your scenario" in r.reply.lower()
    assert assessments(svc) == before  # no paid reassessment
    v = svc.research_view(D.MAIN)
    assert v["owner_scenario"]["value"] == "-0.30"
    assert ("own", "Your scenario") in options(v) and svc.view_choice(D.MAIN) == "research"
    sel = select(v, "own")
    assert sel["view_badge"] == "Your scenario (not endorsed by Lucy)"
    assert sel["finals"]["home"]["final"] == v["owner_scenario"]["finals"]["home"]["final"]
    assert select(v, "research")["finals"] == v["finals"]  # Lucy's research untouched
    from diski9.app.lucy_reference import _short

    assert _short(sel) == "Your scenario" and _short(select(v, "research")) == "Lucy's assessment"
    p, owner = svc._owner()
    assert "owner_scenario" not in svc._with_discussion(p, owner, D.MAIN)  # not Lucy's view
    assert v["discussion"] is None and v["revisions"] == []


def test_scenario_does_not_leak_across_matches_or_context_generations(env):
    svc = researched(env[1])
    svc.send(None, "What if Brookvale's squad adjustment were -0.30?", bound=svc.binding())
    assert svc.research_view(D.MAIN).get("owner_scenario")
    assert svc.research_view(D.MAIN + 1) is None or \
        not (svc.research_view(D.MAIN + 1) or {}).get("owner_scenario")  # fmt: skip
    svc.set_context(None, D.MAIN + 1)
    svc.set_context(None, D.MAIN)  # a new selection of the match: a new generation
    assert not svc.research_view(D.MAIN).get("owner_scenario")
    stale = svc.keep_scenario({"area": "squad", "side": "home", "semantics": "replace",
                               "value": "-0.30"}, D.MAIN, generation=-1)  # fmt: skip
    assert stale is None  # made for an earlier screen: never kept


# ------------------------------------------------------------------ R6 fact-check
class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def _rt(store, config=None):
    repo, client = InMemoryRepository(), FakeClient()
    clock = Clock(D.NOW)
    rt = ResearchRuntime(store, lambda o: repo,
                         OpenAIResponsesProvider(client, INVESTIGATION, clock=clock),
                         OpenAIResponsesProvider(client, FACT_CHECK, clock=clock),
                         ProviderWorkers(2, clock=clock, poll_s=0.01), config or BudgetConfig(),
                         clock, enabled=True, authorise=SyntheticAuthoriser())  # fmt: skip
    return rt, repo, client


def _answer():
    return {"status": "verified", "answer": "He trained fully on Thursday.",
            "as_of": "12 Dec", "sources": [{"url": CONSULTED_URL, "title": "Club news",
                                            "date": "2026-12-11"}],
            "conflicts": "", "stored_data_note": ""}  # fmt: skip


@pytest.fixture(autouse=True)
def _clear_cache():
    fact_tool._cache.clear()
    yield
    fact_tool._cache.clear()


def test_fact_check_is_an_attributed_outside_report_once_per_turn(env):
    rt, repo, client = _rt(env[1])
    client.responses.script.append(final_response(_answer()))
    tool = fact_tool.make(rt, TrustedOwner(str(uuid.uuid4())))
    out = tool({"question": "Has their striker trained this week?"})
    assert out["status"] == "verified" and out["sources"][0]["title"] == "Club news"
    assert "not your sealed research evidence" in out["kind"]
    second = tool({"question": "Anything else?"})
    assert (second["status"], second["reason"]) == ("refused", "one_per_turn")
    kinds = [r["units"]["kind"] for r in repo.ledger]
    assert kinds == ["reservation", "settlement"]  # one paid check, settled once


def test_fact_check_refuses_safely_before_any_charge(env):
    rt, repo, client = _rt(env[1])
    tool = fact_tool.make(rt, TrustedOwner(str(uuid.uuid4())))
    out = tool({"question": "What are the odds on the home win?"})
    assert (out["status"], out["reason"]) == ("refused", "market_question")
    poor_rt, poor_repo, _ = _rt(env[1], BudgetConfig(monthly_ceiling_usd=Decimal("0.10")))
    out = fact_tool.make(poor_rt, TrustedOwner(str(uuid.uuid4())))({"question": "Is he fit?"})
    assert (out["status"], out["reason"]) == ("refused", "budget")
    assert repo.ledger == [] and poor_repo.ledger == [] and client.responses.calls == []


def test_fact_check_inside_a_turn_tolerates_only_that_turns_reservation(env):
    """Nested: the turn's own open reservation is tolerated (one extra in flight); a
    second independent lookup is still refused, and every ceiling still applies."""
    from diski9.match_research import budget

    cfg = BudgetConfig(monthly_ceiling_usd=Decimal("20"))
    state = budget.BudgetState(inflight_fact_checks=1)

    def res(nested):
        return budget.Reservation("lookup", Decimal("0.156"), Decimal("0.125"), D.NOW, cfg,
                                  "v", "openai", "m", activity="fact_check",
                                  charge_model=budget.USAGE_V2, nested_in_turn=nested)  # fmt: skip

    budget.check(state, res(True))  # beside the turn's own reservation
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(state, res(False))
    assert e.value.reason == "fact_check_running"
    with pytest.raises(budget.BudgetRefused):
        budget.check(budget.BudgetState(inflight_fact_checks=2), res(True))
    rich = budget.BudgetState(inflight_fact_checks=1, month_cap_used=Decimal("19.90"))
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(rich, res(True))
    assert e.value.reason == "budget"


def test_fact_check_is_cached_and_never_retried_after_a_failure(env):
    rt, repo, client = _rt(env[1])
    owner = TrustedOwner(str(uuid.uuid4()))
    client.responses.script.append(final_response(_answer()))
    a = fact_tool.make(rt, owner)({"question": "Has their striker trained this week?"})
    b = fact_tool.make(rt, owner)({"question": "has their striker trained this week"})
    assert a["status"] == b["status"] == "verified" and b.get("cached")
    assert [r["units"]["kind"] for r in repo.ledger] == ["reservation", "settlement"]
    # a failed provider call: settled, reported, not retried
    client.responses.script.append(RuntimeError("boom"))
    out = fact_tool.make(rt, owner)({"question": "Is the keeper fit?"})
    assert out["status"] in ("refused", "unavailable")
    assert len(client.responses.calls) == 2  # exactly one attempt for the new question
    assert sum(r["units"]["kind"] == "settlement" for r in repo.ledger) == 2


def test_reassessment_and_fact_check_share_the_same_ceiling(env, monkeypatch):
    """Combined: the reassessment is refused before any charge when what is left cannot
    cover its reservation, whatever the conversation and fact-checks used."""
    svc = researched(env[1])
    real = svc.usage
    monkeypatch.setattr(svc, "usage", lambda: {**real(), "remaining_usd": Decimal("0.05")})
    challenge(svc)
    assert assessments(svc) == []
    assert "allowance" in svc.open().thread().turns[-1].text.lower()
    assert copy.deepcopy(svc.research_view(D.MAIN)["discussion"]["awaiting_assessment"])


def test_demo_owner_is_the_only_owner_in_these_tests():
    assert demo_owner().user_id  # sessions are per owner; scenarios live in the session


def test_scenario_and_fact_check_leave_the_sealed_research_untouched(env):
    """Read-only boundary: exploring a scenario and an outside fact-check never touch the
    sealed research record or its digest, and are never promoted into its evidence."""
    import copy as _copy

    from diski9.match_research import sealing

    svc = researched(env[1])
    v = svc.research_view(D.MAIN)
    repo = svc.runtime.repo_for(TrustedOwner(demo_owner(D.NOW).user_id,
                                             established_by="server_session"))  # fmt: skip
    run = repo.get(v["run_id"])
    sealed, digest = _copy.deepcopy(run.record), sealing.digest(run.record)
    svc.send(None, "What if Brookvale's squad adjustment were -0.30?", bound=svc.binding())
    out = fact_tool.model_view(SimpleNamespace(**_answer(), reason=None))
    assert "not your sealed research evidence" in out["kind"]
    after = repo.get(v["run_id"])
    assert after.record == sealed and sealing.digest(after.record) == digest
    assert svc.research_view(D.MAIN)["revisions"] == [] and assessments(svc) == []
