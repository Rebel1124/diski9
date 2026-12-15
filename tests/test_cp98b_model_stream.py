"""CP9.8 Stage B: the conversation model's configuration (D9) and safe streaming (4.1).

Offline only: the scripted transport records the exact request body and replays provider
events. Nothing here establishes live model behaviour, latency or judgement (those are
Gate L1 and integrated acceptance).
"""

from __future__ import annotations

import json

import pytest

from diski9.lucy import engine as eng
from diski9.lucy.demo import demo_owner, demo_runtime
from diski9.lucy.model import (
    REASONING_EFFORT,
    SERVICE_TIER,
    ModelFailure,
    OpenAIConversationModel,
    StreamSink,
    usage_units,
)
from diski9.lucy.service import LucyService
from diski9.lucy.sessions import Turn
from diski9.match_research.lifecycle import InMemoryRepository

from . import demo_store as D
from .research_fakes import FakeClient

TOOLS = [{"name": "team_ratings", "description": "d", "parameters": {
    "type": "object", "properties": {}, "required": [], "additionalProperties": False}}]  # fmt: skip
USAGE = {"input_tokens": 1000, "output_tokens": 300,
         "input_tokens_details": {"cached_tokens": 200},
         "output_tokens_details": {"reasoning_tokens": 120}}  # fmt: skip


def response(text=None, calls=(), status="completed", usage=USAGE, why=None):
    out = [{"type": "function_call", "call_id": f"c{i}", "name": n, "arguments": json.dumps(a)}
           for i, (n, a) in enumerate(calls)]  # fmt: skip
    if text is not None:
        out.insert(0, {"type": "message", "content": [{"type": "output_text", "text": text}]})
    r = {"status": status, "usage": usage, "output": out}
    if why:
        r["incomplete_details"] = {"reason": why}
    return r


def stream(resp, *, deltas=(), tool_names=(), terminal=True, break_after=None):
    """Provider events for ``resp``: text deltas, function-call announcements, the
    terminal event carrying the whole response."""
    evs = [{"type": "response.created"}]
    evs += [{"type": "response.output_item.added", "item": {"type": "message"}}]
    evs += [{"type": "response.output_text.delta", "delta": d} for d in deltas]
    evs += [{"type": "response.output_item.added", "item": {"type": "function_call", "name": n}}
            for n in tool_names]  # fmt: skip
    if terminal:
        evs.append({"type": f"response.{resp['status']}", "response": resp})

    def gen():
        for i, e in enumerate(evs):
            if break_after is not None and i >= break_after:
                raise ConnectionError("stream closed")
            yield e

    return gen()


class Sink(StreamSink):
    def __init__(self):
        self.events = []

    def tool_started(self, name):
        self.events.append(("tool", name))

    def reply_delta(self, text):
        self.events.append(("delta", text))

    def discard(self):
        self.events.append(("discard",))

    def reply(self, text):
        self.events.append(("reply", text))


# ------------------------------------------------------------------ D9 configuration
def test_the_request_carries_the_accepted_configuration_explicitly():
    client = FakeClient(response("Hello."))
    m = OpenAIConversationModel(client)
    m.respond("instr", [{"role": "user", "content": "hi"}], TOOLS)
    (payload,) = client.responses.calls
    assert payload["model"] == "gpt-6.2-sol"
    assert payload["reasoning"] == {"effort": "low"} and REASONING_EFFORT == "low"
    assert payload["service_tier"] == "default" and SERVICE_TIER == "default"
    assert payload["store"] is False
    assert payload["max_output_tokens"] == 700  # unchanged (D3: no Talk reduction)
    assert "tool_choice" not in payload and "stream" not in payload  # text: unstreamed


def test_the_values_are_ones_the_installed_sdk_accepts():
    """Configuration correctness against the pinned SDK's own types (openai 3.62.2)."""
    import typing

    from openai.types.responses import response_create_params as rc
    from openai.types.shared import reasoning_effort

    assert REASONING_EFFORT in typing.get_args(typing.get_args(reasoning_effort.ReasoningEffort)[0])
    tiers = typing.get_args(typing.get_args(rc.ServiceTier)[0])
    assert SERVICE_TIER in tiers and "default" in tiers


def test_the_final_call_keeps_tools_listed_and_forbids_them():
    client = FakeClient(response("Done."))
    OpenAIConversationModel(client).respond("i", [], TOOLS, final=True)
    assert client.responses.calls[0]["tool_choice"] == "none"
    assert client.responses.calls[0]["tools"][0]["name"] == "team_ratings"


def test_reasoning_tokens_are_counted_once_inside_output():
    """``output_tokens`` already includes reasoning tokens; they are not added again."""
    assert usage_units(USAGE) == {"openai_input": 800, "openai_output": 300,
                                  "openai_cached_input": 200}  # fmt: skip


# ------------------------------------------------------------------ streaming integrity
def test_text_before_a_tool_call_on_a_non_final_call_is_never_released():
    """4.1: the first text delta does not prove there is no tool call after it."""
    resp = response("Let me look... Arsenal are clear favourites.", [("team_ratings", {})])
    sink = Sink()
    step = OpenAIConversationModel(FakeClient(stream(
        resp, deltas=["Let me look... ", "Arsenal are clear favourites."],
        tool_names=["team_ratings"]))).respond("i", [], TOOLS, sink=sink)  # fmt: skip
    assert step.wants_tools and step.calls[0].name == "team_ratings"
    assert ("tool", "team_ratings") in sink.events
    assert not [e for e in sink.events if e[0] == "delta"]


def test_a_non_final_reply_is_held_until_the_response_completes():
    resp = response("Arsenal by a distance.")
    sink = Sink()
    step = OpenAIConversationModel(FakeClient(stream(resp, deltas=["Arsenal ", "by a distance."]))
                                   ).respond("i", [], TOOLS, sink=sink)  # fmt: skip
    assert step.text == "Arsenal by a distance." and not step.calls
    assert sink.events == []  # nothing streamed; the engine hands over the complete reply


def test_a_reply_only_call_streams_its_text():
    resp = response("Both swaps lower the recovery chance.")
    sink = Sink()
    client = FakeClient(stream(resp, deltas=["Both swaps ", "lower the recovery chance."]))
    step = OpenAIConversationModel(client).respond("i", [], TOOLS, final=True, sink=sink)
    assert [e for e in sink.events if e[0] == "delta"] == [
        ("delta", "Both swaps "), ("delta", "lower the recovery chance.")]  # fmt: skip
    assert step.text == "Both swaps lower the recovery chance."
    assert client.responses.calls[0]["stream"] is True


@pytest.mark.parametrize("status", ["incomplete", "failed"])
def test_an_incomplete_or_failed_stream_discards_what_was_streamed(status):
    resp = response("A long answer that was cut", status=status, why="max_output_tokens")
    sink = Sink()
    with pytest.raises(ModelFailure) as exc:
        OpenAIConversationModel(FakeClient(stream(resp, deltas=["A long answer ", "that was cut"]))
                                ).respond("i", [], TOOLS, final=True, sink=sink)  # fmt: skip
    assert exc.value.reason in ("incomplete", "provider_failed")
    assert sink.events[-1] == ("discard",)
    assert exc.value.usage  # usage still reported, so the turn settles exactly


def test_a_broken_or_unterminated_stream_is_a_provider_error_and_discards():
    resp = response("Text")
    for kw in ({"terminal": False}, {"break_after": 3}):
        sink = Sink()
        with pytest.raises(ModelFailure) as exc:
            OpenAIConversationModel(FakeClient(stream(resp, deltas=["Te", "xt"], **kw))
                                    ).respond("i", [], TOOLS, final=True, sink=sink)  # fmt: skip
        assert exc.value.reason.startswith("provider_error")
        assert sink.events[-1] == ("discard",)


def test_streamed_and_unstreamed_results_parse_identically():
    for resp in (response("Plain."), response(None, [("team_ratings", {})]),
                 response("Why", [("team_ratings", {})])):  # fmt: skip
        a = OpenAIConversationModel(FakeClient(resp)).respond("i", [], TOOLS)
        b = OpenAIConversationModel(FakeClient(stream(resp))).respond("i", [], TOOLS, sink=Sink())
        assert a == b


# ------------------------------------------------------------------ the engine (Talk)
@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from diski9.football_tools import FootballStore

    path = tmp_path_factory.mktemp("cp98b") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def run(store, client, text="How do Arsenal look?", **kw):
    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    svc = LucyService(store=store, runtime=rt, model=OpenAIConversationModel(client),
                      principal=lambda: demo_owner(D.NOW))  # fmt: skip
    _, owner = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    pre = kw.pop("pre", None)
    if pre:
        pre(s)
    res = eng.run_turn(rt, owner, s, text, model=svc.model, store=store, **kw)
    rows = [r for r in repo.ledger if r["operation"] == "lookup"]
    return res, rows, s


def settlement(rows):
    (st,) = [r for r in rows if r["units"]["kind"] == "settlement"]
    return st


def test_talk_turn_streams_hands_over_the_validated_reply_and_marks_the_owner_turn(store):
    sink = Sink()
    resp = response("Arsenal look strong.")
    res, rows, s = run(store, FakeClient(stream(resp, deltas=["Arsenal ", "look strong."])),
                       sink=sink, owner_marks=(eng.SPOKEN_MARK,))  # fmt: skip
    assert res.status == "completed" and res.reply == "Arsenal look strong."
    assert sink.events == [("reply", "Arsenal look strong.")]  # call 1 is not reply-only
    owner_turn = [t for t in s.thread().turns if t.role == "owner"][-1]
    assert eng.SPOKEN_MARK in owner_turn.checked and eng.lookup_of(owner_turn) == res.lookup_id
    assert settlement(rows)["units"]["charge_basis"] == "reported"


def test_superseded_before_the_first_dispatch_sends_nothing_and_charges_nothing(store):
    client = FakeClient(response("never sent"))
    res, rows, s = run(store, client, superseded=lambda: True, sink=Sink())
    assert res.status == "failed" and res.reason == "superseded"
    assert client.responses.calls == []
    st = settlement(rows)
    assert st["units"]["charge_basis"] == "not_sent" and float(st["cap_relevant_usd"]) == 0


def test_superseded_after_a_dispatched_call_runs_no_tool_and_settles_its_usage_exactly(store):
    flag = {"v": False}

    def first(payload):
        flag["v"] = True  # the owner speaks while this call is in flight
        return stream(response(None, [("team_ratings", {"team": "Arsenal"})]),
                      tool_names=["team_ratings"])  # fmt: skip

    client = FakeClient(first, response("never sent"))
    sink = Sink()
    res, rows, s = run(store, client, superseded=lambda: flag["v"], sink=sink)
    assert res.status == "failed" and res.reason == "superseded"
    assert len(client.responses.calls) == 1  # no second dispatch
    assert res.checked == ()  # no tool executed for the superseded turn
    st = settlement(rows)
    assert st["units"]["charge_basis"] == "reported"  # the in-flight call's usage is known
    assert st["units"]["reported"] == usage_units(USAGE)
    assert not [e for e in sink.events if e[0] == "reply"]  # stale output never handed over


def test_a_reply_completed_after_supersession_is_not_handed_to_speech(store):
    flag = {"v": False}

    def first(payload):
        flag["v"] = True
        return stream(response("Old answer."), deltas=["Old answer."])

    sink = Sink()
    res, rows, s = run(store, FakeClient(first), superseded=lambda: flag["v"], sink=sink)
    assert res.status == "completed"  # paid for and persisted, shown as text
    assert ("reply", "Old answer.") not in sink.events


def test_text_mode_is_unchanged_by_the_new_parameters(store):
    client = FakeClient(response("Fine."))
    res, rows, s = run(store, client)
    assert res.status == "completed" and "stream" not in client.responses.calls[0]
    owner_turn = [t for t in s.thread().turns if t.role == "owner"][-1]
    assert owner_turn.checked == (eng.lookup_mark(res.lookup_id),)


# ------------------------------------------------------------------ heard history (D5)
def test_the_model_is_told_only_what_was_heard_of_an_interrupted_reply(store):
    reply = "First point about the press. " * 10 + "The conclusion you never heard."

    def pre(s):
        th = s.thread()
        th.add(Turn("owner", "Tell me about their press.", D.NOW))
        th.add(Turn("lucy", reply, D.NOW))
        th.add(Turn("notice", "Lucy was interrupted here.", D.NOW,
                    checked=(eng.heard_mark(60),)))  # fmt: skip

    client = FakeClient(response("OK."))
    run(store, client, pre=pre)
    items = client.responses.calls[0]["input"]
    (said,) = [i["content"] for i in items if i.get("role") == "assistant"]
    assert said.startswith(reply[:40]) and "conclusion you never heard" not in said
    assert said.endswith(eng.INTERRUPTED_NOTE) and len(said) <= len(reply)


@pytest.mark.parametrize("heard", [0, 5, 10_000])
def test_heard_rendering_never_grows_the_window(heard):
    for text in ("Short.", "x" * 70, "y" * 2000):
        out = eng._as_heard(text, heard)
        assert len(out) <= len(text)
        if heard >= len(text):
            assert out == text


def test_a_heard_mark_applies_only_to_the_reply_it_follows():
    t1, t2 = Turn("lucy", "a" * 100, D.NOW), Turn("lucy", "b" * 100, D.NOW)
    n = Turn("notice", "interrupted", D.NOW, checked=(eng.heard_mark(10),))
    m = eng._heard_map([t1, n, Turn("owner", "q", D.NOW), t2])
    assert m == {id(t1): 10}
