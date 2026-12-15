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


def test_busiest_turn_payloads_are_identical_in_text_and_talk(store, world):  # noqa: F811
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
    for a, b in zip(text_seen, talk_seen, strict=True):
        assert a == b  # instructions, tools, input items, limits and configuration
    t_in = [x["input"] for x in tp.seen]
    v_in = [x["input"] for x in vp.seen]
    assert t_in == v_in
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
    assert eng.TURN_RESERVATION == {"openai_input": 64_000, "openai_output": 2_400}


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
