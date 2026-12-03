"""Conversational LLM configuration, from live Test 1b (3 Dec 2026) for gpt-6.2-sol:

* Chat Completions + function tools + reasoning  -> HTTP 400 (tools need reasoning off)
* Chat Completions reasoning_effort "none"       -> HTTP 400 (supported: low..xhigh)
* Responses reasoning "none"                     -> rejected (supported: low..max)
* Responses reasoning "low" + Lucy's tools       -> PASS (warm TTFT ~1.0 s)
"""

import asyncio
import gc
import warnings

import pytest
from livekit.agents import APIConnectOptions
from livekit.agents import llm as lkllm
from livekit.agents.types import NOT_GIVEN
from livekit.plugins import openai as lk_openai

from lucy_spike import agent, budget, config, persona
from lucy_spike.core import LucyCore


class Creds:
    def get(self, k):
        return f"dummy-{k.lower()}"


def test_root_cause_plugin_does_not_default_gpt_6_2_sol():
    # LiveKit 1.9.1 sets an effort automatically only for gpt-5.x names; if a future
    # version starts defaulting gpt-6.2-sol this fails and prompts a review.
    llm = lk_openai.LLM(model="gpt-6.2-sol", api_key="dummy")
    assert llm._opts.reasoning_effort is NOT_GIVEN


def test_worker_default_matches_successful_live_configuration():
    assert agent.CHAT_MODEL == "gpt-6.2-sol"
    assert agent.llm_variant() == ("responses", "low")
    llm = agent.build_llm(Creds())
    assert isinstance(llm, lk_openai.responses.LLM)
    assert llm._opts.reasoning == {"effort": "low"}
    assert llm._opts.store is False and llm._opts.service_tier == "default"
    assert llm._opts.max_output_tokens == budget.LIMITS["max_output_tokens_chat"]


@pytest.mark.parametrize(
    "api,effort",
    [
        ("chat", "none"),  # rejected live: effort "none" unsupported
        ("chat", "low"),  # rejected live: tools not supported with reasoning
        ("chat", "medium"),
        ("responses", "none"),  # rejected live
        ("responses", "minimal"),
    ],
)
def test_unsupported_combinations_refused_before_any_call(api, effort):
    with pytest.raises(config.ConfigError):
        agent.llm_variant(api, effort)
    with pytest.raises(config.ConfigError):
        agent.build_llm(Creds(), api, effort)


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_supported_responses_efforts(effort):
    assert agent.llm_variant("responses", effort) == ("responses", effort)


def test_unknown_model_and_bad_values_refused():
    with pytest.raises(config.ConfigError, match="no verified"):
        agent.llm_variant("responses", "low", model="gpt-unknown")
    with pytest.raises(config.ConfigError):
        agent.llm_variant("realtime", "low")
    with pytest.raises(config.ConfigError):
        agent.llm_variant("responses", "turbo")


def test_responses_request_payload_carries_tools_and_privacy(monkeypatch):
    """Capture what the worker's Responses LLM hands to its stream (no network): store
    false, reasoning low, Standard tier, output cap, and Lucy's real tools."""
    captured = {}

    class CapturingStream:
        def __init__(self, llm, **kw):
            captured.update(kw)

    monkeypatch.setattr(lk_openai.responses.llm, "LLMStream", CapturingStream)
    llm = agent.build_llm(Creds())
    tools = agent.LucyAgent(LucyCore(), panel=None, metrics=None).tools
    ctx = lkllm.ChatContext.empty()
    ctx.add_message(role="system", content=persona.instructions())
    ctx.add_message(role="user", content="Lucy, which fixtures do you have?")
    llm.chat(chat_ctx=ctx, tools=tools, conn_options=APIConnectOptions(max_retry=0))
    extra = captured["extra_kwargs"]
    assert extra["store"] is False
    assert extra["reasoning"] == {"effort": "low"}
    assert extra["service_tier"] == "default"
    assert extra["max_output_tokens"] == budget.LIMITS["max_output_tokens_chat"]
    assert captured["model"] == "gpt-6.2-sol"
    assert captured["prev_resp"] is None  # store=false: no server-side conversation state
    names = {t.info.name if hasattr(t, "info") else t.name for t in captured["tools"]}
    assert {"list_fixtures", "start_research", "market_comparison"} <= names


def test_connectivity_defaults_and_validation(monkeypatch):
    import sys

    from conftest import SPIKE

    sys.path.insert(0, str(SPIKE / "scripts"))
    import connectivity

    assert "lucy_llm" in connectivity.CHECKS
    assert connectivity.Ctx(Creds(), None).variants == ["responses:low"]
    monkeypatch.setattr(connectivity.config, "load", lambda: Creds())

    class L:
        def check_open(self):
            pass

    monkeypatch.setattr(connectivity.budget, "Ledger", L)
    for bad in ("chat:none", "responses:none", "chat:low", "low"):
        with pytest.raises(config.ConfigError):
            asyncio.run(connectivity.run(["lucy_llm"], [bad]))


def test_lucy_llm_check_closes_sessions_on_failure(monkeypatch):
    """A failing variant must still close the WebSocket model and the HTTP session
    (the live run reported 'Unclosed client session')."""
    import sys

    from conftest import SPIKE

    sys.path.insert(0, str(SPIKE / "scripts"))
    import connectivity
    from livekit.agents.utils import http_context

    closed = []

    class FakeModel:
        async def aclose(self):
            closed.append("model")

    async def boom(c, model, tools, text):
        raise RuntimeError("provider failure")

    monkeypatch.setattr(agent, "build_llm", lambda creds, api, effort: FakeModel())
    monkeypatch.setattr(connectivity, "_lucy_turn", boom)
    c = connectivity.Ctx(Creds(), None, ["responses:low"])

    async def go():
        r = await connectivity.check_lucy_llm(c)
        assert http_context._ContextVar.get(None) is None  # session context released
        return r

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        r = asyncio.run(go())
        gc.collect()
    assert r["ok"] is False and "provider failure" in r["variants"]["responses:low"]["error"]
    assert closed == ["model"]
    assert not [x for x in w if "Unclosed" in str(x.message)]


def test_shared_openai_client_closed_after_failed_check(monkeypatch, tmp_path):
    import sys

    from conftest import SPIKE

    sys.path.insert(0, str(SPIKE / "scripts"))
    import connectivity

    made = []
    real_ctx = connectivity.Ctx
    real_ledger = budget.Ledger

    def ctx(*a, **k):
        made.append(real_ctx(*a, **k))
        return made[-1]

    async def failing_check(c):
        connectivity.openai_client(c)  # creates the shared client
        raise RuntimeError("provider failure")

    monkeypatch.setattr(connectivity, "Ctx", ctx)
    monkeypatch.setattr(connectivity, "check_openai_model", failing_check)
    monkeypatch.setattr(connectivity.config, "load", lambda: Creds())
    monkeypatch.setattr(connectivity, "LOCAL", tmp_path)
    monkeypatch.setattr(
        connectivity.budget, "Ledger", lambda *a, **k: real_ledger(tmp_path / "u.json", stop_at=10)
    )
    assert asyncio.run(connectivity.run(["openai_model"])) == 1
    assert made[0].results["openai_model"]["ok"] is False
    assert made[0].openai.is_closed()


def test_research_reasoning_explicit_only_when_set(monkeypatch):
    from lucy_spike import research

    e = LucyCore().extract("900001")
    assert "reasoning" not in research.build_request(e)  # validated live with the default
    monkeypatch.setattr(research, "RESEARCH_REASONING", "low")
    assert research.build_request(e)["reasoning"] == {"effort": "low"}
