# ruff: noqa: F811
"""CP9.8 K7: a nested fact-check inside a real conversational turn, verified on its own.

The real engine, registry and Responses adapter for the turn; the real fact-check tool,
fact-check service and budget for the nested operation; both over offline Responses
transports; the in-memory research repository (PostgreSQL: ``tests/backend``). The session
ceiling is set as the evaluation launcher sets it (month-to-date + the session allowance).

Shown: its own reservation, sizing and output bounds; the existing eligibility, frequency
and ceilings; that an admitted parent turn gives the nested check no way past any of them;
concurrent reservations; settlement of actual usage, failed, cancelled and unknown usage;
refusal before any provider call; no duplicate charge or execution; attribution. No
provider, no paid call."""

from __future__ import annotations

import dataclasses
import json
import uuid
from decimal import Decimal

import pytest

import tests.demo_store as D
from diski9.lucy import engine as eng
from diski9.lucy import fact_tool
from diski9.lucy.live_session import session_ceiling
from diski9.lucy.model import OpenAIConversationModel
from diski9.lucy.service import LucyService
from diski9.match_research import budget
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service.authorisation import SyntheticAuthoriser
from diski9.research_service.settings import ResearchRuntime, TrustedOwner
from tests.research_fakes import CONSULTED_URL, FakeClient, final_response
from tests.test_cp97_stage4a_turn_capacity import store, world  # noqa: F401 - fixtures

TURN_USAGE = {"input_tokens": 9_000, "output_tokens": 120,
              "input_tokens_details": {"cached_tokens": 0}}  # fmt: skip
FC_USAGE = {"input_tokens": 12_000, "output_tokens": 600,
            "input_tokens_details": {"cached_tokens": 0}}  # fmt: skip


@pytest.fixture(autouse=True)
def _clear_cache():
    fact_tool._cache.clear()
    yield
    fact_tool._cache.clear()


def _answer():
    return {"status": "verified", "answer": "He trained fully on Thursday.", "as_of": "12 Dec",
            "sources": [{"url": CONSULTED_URL, "title": "Club news", "date": "2026-12-11"}],
            "conflicts": "", "stored_data_note": ""}  # fmt: skip


class Convo:
    """The conversation model's transport: each call answers from ``steps`` (a list of
    tool calls, or the reply text), recording what was sent."""

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def __call__(self, payload):
        self.seen.append(payload)
        step = self.steps.pop(0)
        if isinstance(step, str):
            out = [{"type": "message", "content": [{"type": "output_text", "text": step}]}]
        else:
            out = [{"type": "function_call", "call_id": f"c{len(self.seen)}_{i}", "name": n,
                    "arguments": json.dumps(a)} for i, (n, a) in enumerate(step)]  # fmt: skip
        return {"status": "completed", "usage": dict(TURN_USAGE), "output": out}


def _setup(store, *, ceiling=Decimal("20"), fc_script=(), inflight=1, **cfg):
    from diski9.lucy.demo import demo_owner

    repo = InMemoryRepository()
    fact_client = FakeClient(*fc_script)
    clock = lambda: D.NOW  # noqa: E731
    config = dataclasses.replace(BudgetConfig(monthly_ceiling_usd=ceiling,
                                              max_inflight_fact_checks=inflight), **cfg)  # fmt: skip
    rt = ResearchRuntime(store, lambda o: repo,
                         OpenAIResponsesProvider(FakeClient(), INVESTIGATION, clock=clock),
                         OpenAIResponsesProvider(fact_client, FACT_CHECK, clock=clock),
                         ProviderWorkers(2, clock=clock, poll_s=0.01), config, clock,
                         enabled=True, authorise=SyntheticAuthoriser())  # fmt: skip
    return rt, repo, fact_client, demo_owner(D.NOW)


def _turn(rt, store, principal, convo, *, channel="text", superseded=None):
    model = OpenAIConversationModel(FakeClient(*([convo] * len(convo.steps))))
    svc = LucyService(store=store, runtime=rt, model=model, principal=lambda: principal)
    _, own = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    marks = (eng.SPOKEN_MARK,) if channel == "voice" else ()
    res = eng.run_turn(rt, own, s, "Is their striker fit?", model=model, store=store,
                       research=lambda fid: None,
                       fact_check=fact_tool.make(rt, own, channel),
                       owner_marks=marks, superseded=superseded)  # fmt: skip
    return res, own


def rows(repo, kind=None):
    out = [r for r in repo.ledger if r["operation"] == "lookup"]
    return [r for r in out if kind is None or r["units"]["kind"] == kind]


def outputs(convo):
    """What the model was told by the tool (the second call's function output)."""
    for it in convo.seen[-1]["input"]:
        if it.get("type") == "function_call_output":
            yield json.loads(it["output"])


FC = [("fact_check", {"question": "Has their striker trained this week?"})]


def test_a_nested_check_has_its_own_reservation_bounds_and_settlement(store):  # noqa: F811
    rt, repo, fc, principal = _setup(store, fc_script=[final_response(_answer(),
                                                                      usage=FC_USAGE)])  # fmt: skip
    convo = Convo(FC, "He trained on Thursday, per the club.")
    res, own = _turn(rt, store, principal, convo, channel="voice")
    assert res.status == "completed"
    led = rows(repo)
    kinds = [(r["units"]["kind"], r["units"].get("activity")) for r in led]
    # the turn's reservation, then the check's own, the check settled, the turn settled
    assert kinds == [("reservation", "conversation"), ("reservation", "fact_check"),
                     ("settlement", None), ("settlement", None)]  # fmt: skip
    turn_id, fc_id = led[0]["units"]["lookup_id"], led[1]["units"]["lookup_id"]
    assert turn_id != fc_id and led[2]["units"]["lookup_id"] == fc_id
    assert led[3]["units"]["lookup_id"] == turn_id
    # attribution: a spoken turn's check admits on the Talk threshold
    assert led[0]["units"]["channel"] == led[1]["units"]["channel"] == "voice"
    est, reserved = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
    assert Decimal(led[1]["units"]["reserved_usd"]) == reserved == Decimal("0.156250")
    # the check's request is bounded by its own limits (one call, its output maximum)
    (req,) = fc.responses.calls
    assert req["max_output_tokens"] == FACT_CHECK.max_output_tokens == 1500
    assert req["max_tool_calls"] == FACT_CHECK.max_tool_calls == 3
    assert pricing.FACT_CHECK_RESERVATION["openai_output"] == 1500
    # actual usage settled in full, once; the turn's own usage is separate
    assert led[2]["units"]["charge_basis"] == "reported"
    assert led[2]["units"]["reported"]["openai_input"] == 12_000
    assert res.usage["openai_input"] == 18_000  # the turn's two calls only
    # the model sees an attributed outside report, never research evidence
    (view,) = list(outputs(convo))
    assert view["status"] == "verified" and "not your sealed research" in view["kind"]


def test_the_parent_being_admitted_never_lets_the_check_past_the_session_ceiling(store):  # noqa: F811
    # month-to-date 0; the session allowance leaves room for the turn (US$0.30) but not
    # the turn and the check together (US$0.45625): refused before any provider call
    ceiling = session_ceiling(Decimal(0), Decimal("0.40"))
    rt, repo, fc, principal = _setup(store, ceiling=ceiling)
    convo = Convo(FC, "I couldn't check that, so here's what the data says.")
    res, _ = _turn(rt, store, principal, convo)
    assert res.status == "completed"
    (view,) = list(outputs(convo))
    assert (view["status"], view["reason"]) == ("refused", "budget")
    assert fc.responses.calls == []  # never sent
    assert [r["units"].get("activity") for r in rows(repo, "reservation")] == ["conversation"]
    # exactly enough: turn + check fit to the millionth
    exact = session_ceiling(Decimal(0), Decimal("0.456250"))
    rt2, repo2, fc2, _ = _setup(store, ceiling=exact,
                                fc_script=[final_response(_answer(), usage=FC_USAGE)])  # fmt: skip
    res2, _ = _turn(rt2, store, principal, Convo(FC, "Fit."))
    assert len(fc2.responses.calls) == 1 and len(rows(repo2, "reservation")) == 2
    fact_tool._cache.clear()  # the same question again must reach the budget, not the cache
    under = session_ceiling(Decimal(0), Decimal("0.456249"))
    rt3, repo3, fc3, _ = _setup(store, ceiling=under)
    _turn(rt3, store, principal, Convo(FC, "Unchecked."))
    assert fc3.responses.calls == [] and len(rows(repo3, "reservation")) == 1


def test_frequency_and_eligibility_still_apply_inside_an_admitted_turn(store):  # noqa: F811
    # an odds question is refused before any reservation (eligibility)
    rt, repo, fc, principal = _setup(store)
    convo = Convo([("fact_check", {"question": "What are the odds on the home win?"})], "No.")
    _turn(rt, store, principal, convo)
    (view,) = list(outputs(convo))
    assert view["reason"] == "market_question" and fc.responses.calls == []
    assert len(rows(repo, "reservation")) == 1
    # the runaway guard counts the parent turn: at its limit the check is refused unsent
    rt, repo, fc, principal = _setup(store, runaway_max_calls=1, runaway_window_s=600)
    convo = Convo(FC, "Can't check now.")
    _turn(rt, store, principal, convo)
    (view,) = list(outputs(convo))
    assert view["reason"] == "runaway_guard" and fc.responses.calls == []


def _open_lookup(rt, repo, principal):
    owner = TrustedOwner(principal.user_id, established_by="server_session")
    other = budget.Reservation("lookup", Decimal("0.30"), Decimal("0.24"), D.NOW, rt.config,
                               pricing.PRICING_VERSION, "openai", "m",
                               dict(eng.TURN_RESERVATION), pricing.SAFETY_FACTOR,
                               activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip
    repo.reserve_lookup(str(uuid.uuid4()), other, user_id=owner.user_id, assistant="lucy",
                        reconcile=lambda *a, **k: None)  # fmt: skip


def test_concurrent_reservations_never_let_a_nested_check_exceed_its_one_extra(store):  # noqa: F811
    # the evaluation launcher's profile (one lookup in flight): with another reservation
    # open (a second room, a standalone check), the turn itself is refused unsent
    rt, repo, fc, principal = _setup(store, inflight=1)
    _open_lookup(rt, repo, principal)
    convo = Convo(FC, "unused")
    res, _ = _turn(rt, store, principal, convo)
    assert (res.status, res.reason) == ("refused", "fact_check_running")
    assert convo.seen == [] and fc.responses.calls == [] and len(rows(repo, "reservation")) == 1
    # the private profile (two in flight): the turn is admitted beside one other, and its
    # nested check is the single extra allowed - three in flight, never a fourth (a second
    # check in the turn is refused one_per_turn; a third turn is refused as above)
    rt, repo, fc, principal = _setup(
        store, inflight=2, fc_script=[final_response(_answer(), usage=FC_USAGE)]
    )
    _open_lookup(rt, repo, principal)
    two = FC + [("fact_check", {"question": "Is the keeper fit?"})]
    convo = Convo(two, "Checked once.")
    res, _ = _turn(rt, store, principal, convo)
    assert res.status == "completed" and len(fc.responses.calls) == 1
    assert [v["status"] for v in outputs(convo)] == ["verified", "refused"]
    assert len(rows(repo, "reservation")) == 3 == rt.config.max_inflight_fact_checks + 1
    rt, repo, fc, principal = _setup(store, inflight=2)
    _open_lookup(rt, repo, principal)
    _open_lookup(rt, repo, principal)
    res, _ = _turn(rt, store, principal, Convo(FC, "unused"))
    assert (res.status, res.reason) == ("refused", "fact_check_running")


@pytest.mark.parametrize("failure", ["error", "unknown_usage", "timeout"])
def test_failed_cancelled_and_unknown_checks_settle_once_and_are_never_retried(
    store, failure, monkeypatch
):  # noqa: F811
    if failure == "error":
        script = [RuntimeError("boom")]
    elif failure == "unknown_usage":
        r = final_response(_answer())
        r["usage"] = None
        script = [r]
    else:
        script = [final_response(_answer(), usage=FC_USAGE)]
    rt, repo, fc, principal = _setup(store, fc_script=script)
    if failure == "timeout":  # the check's own deadline passes: cancelled, not waited for
        monkeypatch.setattr(rt.fact_provider, "cfg",
                            dataclasses.replace(rt.fact_provider.cfg, deadline_s=0.0))  # fmt: skip
    convo = Convo(FC, "I couldn't verify that.")
    res, _ = _turn(rt, store, principal, convo)
    assert res.status == "completed"  # the turn goes on and says so
    fc_res = [r for r in rows(repo, "reservation") if r["units"]["activity"] == "fact_check"]
    assert len(fc_res) == 1
    fc_id = fc_res[0]["units"]["lookup_id"]
    sets = [r for r in rows(repo, "settlement") if r["units"]["lookup_id"] == fc_id]
    assert len(sets) == 1  # settled exactly once
    assert len(fc.responses.calls) <= 1  # never retried
    basis = sets[0]["units"]["charge_basis"]
    if failure == "unknown_usage":
        assert basis == "unreported_reservation"  # unknown: the whole reservation
    (view,) = list(outputs(convo))
    assert view["status"] in ("unavailable", "verified")


def test_a_superseded_turn_never_starts_its_nested_check(store):  # noqa: F811
    rt, repo, fc, principal = _setup(store)
    gone = {"v": False}

    class MovedOn(Convo):
        def __call__(self, payload):
            out = super().__call__(payload)
            gone["v"] = True  # the owner moved on while the first call ran
            return out

    res, _ = _turn(rt, store, principal, MovedOn(FC, "unused"), superseded=lambda: gone["v"])
    assert res.status == "failed" and res.reason == "superseded"
    assert fc.responses.calls == []
    assert [r["units"].get("activity") for r in rows(repo, "reservation")] == ["conversation"]


def test_one_check_per_turn_and_a_cached_answer_is_never_charged_twice(store):  # noqa: F811
    rt, repo, fc, principal = _setup(store, fc_script=[final_response(_answer(),
                                                                      usage=FC_USAGE)])  # fmt: skip
    two = [("fact_check", {"question": "Has their striker trained this week?"}),
           ("fact_check", {"question": "Is the keeper fit?"})]  # fmt: skip
    convo = Convo(two, "One check per answer.")
    _turn(rt, store, principal, convo)
    views = list(outputs(convo))
    assert [v["status"] for v in views] == ["verified", "refused"]
    assert views[1]["reason"] == "one_per_turn" and len(fc.responses.calls) == 1
    # the same question in the next turn: the cached answer, no second reservation
    convo2 = Convo(FC, "Same as before.")
    _turn(rt, store, principal, convo2)
    (v,) = list(outputs(convo2))
    assert v.get("cached") is True and len(fc.responses.calls) == 1
    assert sum(1 for r in rows(repo, "reservation")
               if r["units"]["activity"] == "fact_check") == 1  # fmt: skip
