"""Regression tests for the Test 1b finding: gpt-6.2-sol + function tools on Chat
Completions require an explicit reasoning_effort="none" (HTTP 400 otherwise)."""

import asyncio
import json

import httpx2 as httpx
import openai as openai_sdk
import pytest
from livekit.agents import APIConnectOptions
from livekit.agents import llm as lkllm
from livekit.agents.types import NOT_GIVEN
from livekit.plugins import openai as lk_openai

from lucy_spike import agent, config, persona
from lucy_spike.core import LucyCore


class Creds:
    def get(self, k):
        return f"dummy-{k.lower()}"


def test_root_cause_plugin_does_not_default_gpt_6_2_sol():
    # LiveKit 1.9.1 auto-sets reasoning_effort only for model names it knows (gpt-5.x).
    # If a future plugin version adds gpt-6.2-sol this fails, prompting a review.
    llm = lk_openai.LLM(model="gpt-6.2-sol", api_key="dummy")
    assert llm._opts.reasoning_effort is NOT_GIVEN


def test_worker_default_is_chat_completions_with_reasoning_none():
    assert agent.llm_variant() == ("chat", "none")
    llm = agent.build_llm(Creds())
    assert isinstance(llm, lk_openai.LLM)
    assert llm._opts.reasoning_effort == "none" and llm._opts.store is False
    assert llm.model == "gpt-6.2-sol"


def test_chat_completions_with_reasoning_is_refused_up_front():
    for effort in ("minimal", "low", "medium"):
        with pytest.raises(config.ConfigError, match="reasoning 'none'"):
            agent.llm_variant("chat", effort)
    with pytest.raises(config.ConfigError):
        agent.llm_variant("chat", "turbo")
    with pytest.raises(config.ConfigError):
        agent.llm_variant("realtime", "none")


@pytest.mark.parametrize("effort", ["none", "low"])
def test_responses_variant(effort):
    llm = agent.build_llm(Creds(), "responses", effort)
    assert isinstance(llm, lk_openai.responses.LLM)
    assert llm._opts.reasoning == {"effort": effort} and llm._opts.store is False


def _sse(*objs):
    return "".join(f"data: {json.dumps(o)}\n\n" for o in objs) + "data: [DONE]\n\n"


def test_chat_completions_wire_payload_and_tool_call():
    """Run one turn through the worker's real LiveKit LLM object against a mocked HTTP
    transport: the request must carry reasoning_effort=none, store=false, the Standard
    tier and Lucy's tools; the streamed tool call must be parsed."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        base = {"id": "c1", "object": "chat.completion.chunk", "created": 0, "model": "gpt-6.2-sol"}
        body = _sse(
            base
            | {
                "choices": [
                    {
                        "index": 0,
                        "delta": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {"name": "list_fixtures", "arguments": "{}"},
                                }
                            ],
                        },
                        "finish_reason": None,
                    }
                ]
            },
            base | {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
            base
            | {
                "choices": [],
                "usage": {"prompt_tokens": 1200, "completion_tokens": 12, "total_tokens": 1212},
            },
        )
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    llm = agent.build_llm(Creds())
    llm._client = openai_sdk.AsyncClient(
        api_key="dummy",
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    tools = agent.LucyAgent(LucyCore(), panel=None, metrics=None).tools

    async def go():
        ctx = lkllm.ChatContext.empty()
        ctx.add_message(role="system", content=persona.instructions())
        ctx.add_message(role="user", content="Lucy, which fixtures do you have?")
        calls = []
        stream = llm.chat(chat_ctx=ctx, tools=tools, conn_options=APIConnectOptions(max_retry=0))
        async with stream:
            async for ch in stream:
                if ch.delta and ch.delta.tool_calls:
                    calls += [tc.name for tc in ch.delta.tool_calls]
        return calls

    assert asyncio.run(go()) == ["list_fixtures"]
    b = seen["body"]
    assert seen["path"].endswith("/chat/completions")
    assert b["model"] == "gpt-6.2-sol" and b["reasoning_effort"] == "none"
    assert b["store"] is False and b["service_tier"] == "default"
    names = {t["function"]["name"] for t in b["tools"]}
    assert {"list_fixtures", "start_research", "market_comparison"} <= names


def test_connectivity_variants_validated_before_any_call(monkeypatch):
    import sys

    from conftest import SPIKE

    sys.path.insert(0, str(SPIKE / "scripts"))
    import connectivity

    assert "lucy_llm" in connectivity.CHECKS
    assert "openai_tools" not in connectivity.CHECKS  # replaced by the worker-path check
    called = []
    monkeypatch.setattr(connectivity.config, "load", lambda: called.append(1) or Creds())

    class L:
        def check_open(self):
            pass

    monkeypatch.setattr(connectivity.budget, "Ledger", L)
    with pytest.raises(config.ConfigError):
        asyncio.run(connectivity.run(["lucy_llm"], ["chat:low"]))


def test_research_reasoning_explicit_only_when_set(monkeypatch):
    from lucy_spike import research

    e = LucyCore().extract("900001")
    assert "reasoning" not in research.build_request(e)  # validated live with the default
    monkeypatch.setattr(research, "RESEARCH_REASONING", "low")
    assert research.build_request(e)["reasoning"] == {"effort": "low"}
