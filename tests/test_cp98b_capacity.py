"""CP9.8 Stage B (D3): turn capacity in Talk mode equals text mode.

C1 is the zero-additional-prompt-token approach. These tests drive the CP9.7 Stage 4A
busiest supported turn (full history window, a snapshot, two comparisons and the reply)
through the real engine, registry, Responses adapter and reservation, once unstreamed
(text) and once streamed with a speech sink and the spoken-owner mark (Talk), and compare
the actual request bodies call by call: instructions, tool schemas, input items and the
measured token estimate. The CP9.7 criteria are asserted in both modes: four calls, room
before the fourth call above 4,000, total within 64,000, limits unchanged.
"""

from __future__ import annotations

import json

import pytest

from diski9.lucy import engine as eng
from diski9.lucy.model import OpenAIConversationModel, StreamSink

from . import test_cp97_stage4a_turn_capacity as T
from .test_cp97_stage4a_turn_capacity import store, world  # noqa: F401 - fixtures


class TalkProvider(T.Provider):
    """The Stage 4A provider, answering streamed requests with provider-shaped events."""

    def __call__(self, payload):
        resp = super().__call__(payload)
        if not payload.get("stream"):
            return resp
        events = [{"type": "response.created"}]
        for item in resp["output"]:
            if item["type"] == "function_call":
                events.append(
                    {
                        "type": "response.output_item.added",
                        "item": {"type": "function_call", "name": item["name"]},
                    }
                )
            else:
                events += [
                    {"type": "response.output_text.delta", "delta": p["text"]}
                    for p in item["content"]
                ]
        events.append({"type": "response.completed", "response": resp})
        return iter(events)


class Sink(StreamSink):
    def __init__(self):
        self.replies = []

    def reply(self, text):
        self.replies.append(text)


def talk_turn(store, st, provider, *, history=False, question):  # noqa: F811
    """``T.turn`` with the Talk parameters the worker passes."""
    from diski9.lucy.demo import demo_owner, demo_runtime
    from diski9.lucy.service import LucyService
    from diski9.match_research.lifecycle import InMemoryRepository

    from . import demo_store as D

    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    svc = LucyService(store=store, runtime=rt, model=OpenAIConversationModel(provider.client()),
                      principal=lambda: demo_owner(D.NOW))  # fmt: skip
    _, owner = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    if history:
        T.full_history(s)
    sink = Sink()
    res = eng.run_turn(
        rt, owner, s, question, model=svc.model, store=store, research=lambda fid: None,
        owner_tools=T._Tools(st), drafts=lambda *a: {}, scenarios=lambda *a: {},
        fact_check=lambda a: {}, your_view=lambda *a: {}, market=lambda fid: {},
        sink=sink, superseded=lambda: False, owner_marks=(eng.SPOKEN_MARK,),
    )  # fmt: skip
    rows = [r for r in repo.ledger if r["operation"] == "lookup"]
    return res, rows, sink


def _capture(cls, world):  # noqa: F811
    p = cls([T.snapshot()], [T.what_if(world, 1)], [T.what_if(world, 2)], "Both compared.")
    seen = []
    orig = p.__call__

    def call(payload):
        seen.append(json.loads(json.dumps({k: v for k, v in payload.items() if k != "stream"},
                                          default=str)))  # fmt: skip
        return orig(payload)

    p.__call__ = call  # type: ignore[method-assign]
    return p, seen


def test_busiest_turn_payloads_differ_only_by_mode_layer_and_window(store, world):  # noqa: F811
    """CP9.8 K3 (was: identical in text and Talk). Talk now has its own mode layer and the
    longer approved window (24 messages / 16,000 characters); tools, limits and model
    configuration stay identical, and the busiest Talk turn still fits the reservation."""
    q = "With all that in mind, compare both swaps."
    tp, text_seen = _capture(T.Provider, world)
    vp, talk_seen = _capture(TalkProvider, world)

    class Wrap:  # route the provider's callable through the capture
        def __init__(self, p):
            self.p = p
            self.steps = p.steps

        def client(self):
            return T.FakeClient(*([self.p.__call__] * len(self.p.steps)))

    res_t, rows_t = T.turn(store, world, Wrap(tp), history=True, question=q)
    res_v, rows_v, sink = talk_turn(store, world, Wrap(vp), history=True, question=q)
    assert res_t.status == res_v.status == "completed"
    assert res_t.model_calls == res_v.model_calls == 4
    assert len(text_seen) == len(talk_seen) == 4
    from diski9.lucy.assistant import CHAT_LAYER, TALK_LAYER

    for a, b in zip(text_seen, talk_seen, strict=True):
        same = {k for k in a if k not in ("instructions", "input")}
        assert {k: a[k] for k in same} == {k: b[k] for k in same}  # tools, limits, config
        assert CHAT_LAYER in a["instructions"] and TALK_LAYER not in a["instructions"]
        assert TALK_LAYER in b["instructions"] and CHAT_LAYER not in b["instructions"]
    t_in = [x["input"] for x in tp.seen]
    v_in = [x["input"] for x in vp.seen]
    assert all(v >= t for t, v in zip(t_in, v_in, strict=True))  # the longer window
    room = eng.TURN_RESERVATION["openai_input"] - T.PER_CALL["openai_input"] - sum(v_in[:3])
    assert room > 4_000, room
    assert sum(v_in) <= eng.TURN_RESERVATION["openai_input"]
    assert sink.replies == ["Both compared."]
    print(
        f"\nTalk busiest turn: per-call input {v_in}; room before the fourth call {room}; "
        f"total {sum(v_in)} of {eng.TURN_RESERVATION['openai_input']}"
    )


def test_limits_are_unchanged():
    assert eng.MAX_MODEL_CALLS == 4 and eng.MAX_TOOL_CALLS == 6
    assert eng.TURN_RESERVATION == {"openai_input": 108_000, "openai_output": 2_400}


@pytest.mark.parametrize("heard", [0, 200, 900])
def test_an_interrupted_reply_in_the_window_never_increases_the_input(store, world, heard):  # noqa: F811
    """Dynamic context in Talk: an interruption notice shortens what the model is sent."""
    from diski9.lucy.sessions import Turn

    from . import demo_store as D

    q = "And the second swap?"
    sizes = []
    for interrupted in (False, True):
        p = T.Provider("Fine.")
        orig_full = T.full_history

        def full(session, _i=interrupted, orig_full=orig_full):
            w = orig_full(session)
            if _i:
                session.thread().add(Turn("notice", "Lucy was interrupted here.", D.NOW,
                                          checked=(eng.heard_mark(heard),)))  # fmt: skip
            return w

        T.full_history = full
        try:
            res, _ = T.turn(store, world, p, history=True, question=q)
        finally:
            T.full_history = orig_full
        assert res.status == "completed"
        sizes.append(p.seen[0]["input"])
    assert sizes[1] <= sizes[0], sizes


# ------------------------------------------------------------------ CP9.8 B3: 108,000
from decimal import Decimal  # noqa: E402

from diski9.lucy.model import FunctionCall, ModelFailure, ModelStep, ScriptedModel  # noqa: E402
from diski9.research_providers import pricing  # noqa: E402

PER = eng.TURN_RESERVATION["openai_input"] // eng.MAX_MODEL_CALLS  # 27,000


def scripted_turn(store, steps, *, ceiling=None, talk=False, repo=None):  # noqa: F811
    from diski9.lucy.demo import demo_owner, demo_runtime
    from diski9.lucy.service import LucyService
    from diski9.match_research.lifecycle import InMemoryRepository

    from . import demo_store as D

    repo = repo if repo is not None else InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    if ceiling is not None:
        import dataclasses

        rt.config = dataclasses.replace(rt.config, monthly_ceiling_usd=Decimal(ceiling))
    model = ScriptedModel(list(steps))
    svc = LucyService(store=store, runtime=rt, model=model, principal=lambda: demo_owner(D.NOW))
    _, owner = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    kw = {"sink": Sink(), "superseded": lambda: False, "owner_marks": (eng.SPOKEN_MARK,)} \
        if talk else {}  # fmt: skip
    res = eng.run_turn(rt, owner, s, "Who is stronger?", model=model, store=store, **kw)
    return res, [r for r in repo.ledger if r["operation"] == "lookup"], model, repo


def tool_step(inp):
    return ModelStep(calls=(FunctionCall("c1", "team_ratings", {}),),
                     usage={"openai_input": inp, "openai_output": 50})  # fmt: skip


def reply(inp=1_000):
    return ModelStep(text="Arsenal.", usage={"openai_input": inp, "openai_output": 50})


def test_the_revised_reservation_is_one_authority_for_chat_and_talk(store):  # noqa: F811
    assert pricing.reservation_amounts(eng.TURN_RESERVATION) == (Decimal("0.240000"),
                                                                Decimal("0.300000"))  # fmt: skip
    for talk in (False, True):
        res, rows, *_ = scripted_turn(store, [reply()], talk=talk)
        (r,) = [x for x in rows if x["units"]["kind"] == "reservation"]
        assert r["units"]["reserved"] == {"openai_input": 108_000, "openai_output": 2_400}
        assert r["units"]["reserved_usd"] == "0.300000" and res.status == "completed"


def test_the_exact_boundary_dispatches_and_one_token_over_is_refused_before_dispatch(store):  # noqa: F811
    at = eng.TURN_RESERVATION["openai_input"] - PER  # 81,000 used + 27,000 = 108,000
    res, rows, model, _ = scripted_turn(store, [tool_step(at), reply()])
    assert res.status == "completed" and len(model.calls) == 2
    res, rows, model, _ = scripted_turn(store, [tool_step(at + 1), reply()])
    assert res.reason == "turn_limit" and res.detail == "turn_limit:reserved_room_call_2"
    assert len(model.calls) == 1  # the over-limit call was never sent
    st = [x for x in rows if x["units"]["kind"] == "settlement"][0]
    assert st["units"]["charge_basis"] == "reported"  # charged on usage, not 0.30


def test_settlement_is_on_usage_not_the_reservation(store):  # noqa: F811
    res, rows, *_ = scripted_turn(store, [reply(2_000)])
    st = [x for x in rows if x["units"]["kind"] == "settlement"][0]
    want = (pricing.estimate({"openai_input": 2_000, "openai_output": 50})
            * pricing.SAFETY_FACTOR).quantize(Decimal("0.000001"))  # fmt: skip
    assert Decimal(str(st["cap_relevant_usd"])) == want < Decimal("0.01")


def test_unknown_usage_after_dispatch_is_charged_the_full_revised_reservation(store):  # noqa: F811
    res, rows, *_ = scripted_turn(store, [ModelFailure("provider_error:Timeout")])
    st = [x for x in rows if x["units"]["kind"] == "settlement"][0]
    assert st["units"]["charge_basis"] == "unreported_reservation"
    assert Decimal(str(st["cap_relevant_usd"])) == Decimal("0.300000")


def test_insufficient_headroom_refuses_before_any_dispatch(store):  # noqa: F811
    res, rows, model, _ = scripted_turn(store, [reply()], ceiling="0.29")
    assert res.status == "refused" and res.reason == "budget" and model.calls == []
    assert rows == []


def test_open_voice_reservations_and_a_revised_turn_share_the_one_ceiling(store):  # noqa: F811
    from diski9.lucy.demo import demo_owner
    from diski9.lucy.voice_budget import VoiceMeter
    from diski9.match_research import budget
    from diski9.match_research.lifecycle import InMemoryRepository
    from diski9.research_providers import voice_pricing as vp

    from . import demo_store as D

    repo = InMemoryRepository()
    owner = demo_owner(D.NOW).user_id
    m = VoiceMeter(repo=repo, config=budget.BudgetConfig(monthly_ceiling_usd=Decimal("0.40")),
                   clock=lambda: D.NOW, monotonic=lambda: 0.0, owner_id=owner, assistant="lucy",
                   pricing=vp.VoicePricing(vp.TEST_FIXTURE), authorise=lambda: None)  # fmt: skip
    m.start_listening()
    assert m.authorise_tts(100)  # 0.01525 + 0.0975 open
    res, rows, model, _ = scripted_turn(store, [reply()], ceiling="0.40", repo=repo)
    assert res.reason == "budget" and model.calls == []  # 0.11275 + 0.30 > 0.40
    m.close()
    res, *_ = scripted_turn(store, [reply()], ceiling="0.40", repo=repo)
    assert res.status == "completed"  # settled voice leaves room for the turn


def test_an_abandoned_revised_reservation_is_swept_at_its_full_amount():
    from datetime import UTC, datetime, timedelta

    from diski9.match_research import budget
    from diski9.match_research.lifecycle import InMemoryRepository

    repo = InMemoryRepository()
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal("20"))
    t0 = datetime(2026, 12, 16, 10, tzinfo=UTC)
    est, res = pricing.reservation_amounts(eng.TURN_RESERVATION)

    def r(at):
        return budget.Reservation("lookup", res, est, at, cfg, pricing.PRICING_VERSION, "openai",
                                  "gpt-6.2-sol", dict(eng.TURN_RESERVATION),
                                  activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip

    repo.reserve_lookup("t1", r(t0), user_id="u", assistant="lucy", reconcile=None)
    repo.reserve_lookup("t2", r(t0 + timedelta(seconds=400)), user_id="u", assistant="lucy",
                        reconcile=None)  # fmt: skip
    (swept,) = [x for x in repo.ledger if x["units"].get("charge_basis") == "abandoned"]
    assert swept["units"]["lookup_id"] == "t1" and swept["cap_relevant_usd"] == Decimal("0.3")


def test_existing_ledger_rows_are_classified_as_before_and_no_migration_is_added():
    from pathlib import Path

    from diski9.lucy import accounting

    old = {"kind": "reservation", "reserved": {"openai_input": 64000, "openai_output": 2400}}
    new = {"kind": "reservation", "reserved": dict(eng.TURN_RESERVATION)}
    assert accounting.classify(old) == accounting.classify(new) == "conversation"
    versions = sorted(p.name for p in (Path(__file__).resolve().parents[1] / "migrations_app"
                                       / "versions").glob("app_*.py"))  # fmt: skip
    assert versions[-1] == "app_0016_your_view_applications.py"


def test_the_busiest_turn_fits_with_the_revised_room(store, world):  # noqa: F811
    p = T.Provider([T.snapshot()], [T.what_if(world, 1)], [T.what_if(world, 2)], "Both.")
    res, rows = T.turn(store, world, p, history=True, question="Compare both swaps.")
    seen = [x["input"] for x in p.seen]
    room = eng.TURN_RESERVATION["openai_input"] - PER - sum(seen[:3])
    assert res.status == "completed" and len(seen) == 4
    assert room > 4_000 and sum(seen) <= eng.TURN_RESERVATION["openai_input"]
    print(
        f"\nRevised busiest turn: per-call {seen}; room before the fourth call {room}; total "
        f"{sum(seen)} of {eng.TURN_RESERVATION['openai_input']} "
        f"({sum(seen) / eng.TURN_RESERVATION['openai_input']:.2%})"
    )
