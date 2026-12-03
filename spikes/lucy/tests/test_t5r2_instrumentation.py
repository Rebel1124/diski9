"""Test 5 run 2 review: usage accounting and instrumentation (offline)."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from lucy_spike import agent, budget, core, metrics_log

SPIKE = Path(__file__).resolve().parents[1]


def make_agent(ledger, tmp_path):
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    return agent.LucyAgent(core.LucyCore(ledger=ledger), panel=None, metrics=log, ledger=ledger)


def run_llm_node(a, chunks, interrupt_after=None, monkeypatch=None):
    async def fake_default(self, chat_ctx, tools, model_settings):
        for c in chunks:
            yield c

    monkeypatch.setattr(agent.Agent.default, "llm_node", fake_default)

    async def go():
        gen = a.llm_node(None, [], None)
        n = 0
        async for _ in gen:
            n += 1
            if interrupt_after is not None and n >= interrupt_after:
                await gen.aclose()  # what LiveKit does when the user interrupts
                break

    asyncio.run(go())


def test_interrupted_chat_generation_is_charged_conservatively(ledger, tmp_path, monkeypatch):
    a = make_agent(ledger, tmp_path)
    a.last_prompt_tokens = 9000
    chunks = [SimpleNamespace(usage=None, delta="Hi") for _ in range(5)]
    run_llm_node(a, chunks, interrupt_after=2, monkeypatch=monkeypatch)
    expected = budget.cost(
        {"openai_input": 9000, "openai_output": budget.LIMITS["max_output_tokens_chat"]}
    )
    assert ledger.committed == expected
    assert ledger.data["by_label"]["chat-unmetered"]["n"] == 1
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert rows[-1]["event"] == "llm_unmetered" and rows[-1]["prompt_tokens"] == 9000


def test_metered_generation_is_not_double_counted(ledger, tmp_path, monkeypatch):
    a = make_agent(ledger, tmp_path)
    chunks = [SimpleNamespace(usage=None), SimpleNamespace(usage=SimpleNamespace(prompt_tokens=1))]
    run_llm_node(a, chunks, monkeypatch=monkeypatch)
    assert ledger.committed == 0  # charged from LiveKit's LLM metrics instead


def test_supported_turn_metrics_interface_logged(tmp_path, ledger):
    handlers = {}
    session = SimpleNamespace(
        on=lambda ev: lambda f: handlers.setdefault(ev, f), agent_state="idle"
    )
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    agent._attach_metrics(session, log, ledger, "lucy")
    item = SimpleNamespace(
        role="assistant",
        metrics={"e2e_latency": 1.8, "llm_node_ttft": 0.9, "tts_node_ttfb": 0.3, "x": "text"},
        text_content="this text must never be read",
    )
    handlers["conversation_item_added"](SimpleNamespace(item=item))
    handlers["conversation_item_added"](
        SimpleNamespace(item=SimpleNamespace(role="user", metrics={}))
    )
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert rows == [
        {
            "event": "turn_msg",
            "t": rows[0]["t"],
            "session": "s",
            "label": "cold",
            "e2e_latency": 1.8,
            "llm_node_ttft": 0.9,
            "tts_node_ttfb": 0.3,
        }
    ]
    s = metrics_log.summarise(tmp_path / "m.jsonl")
    assert s["livekit_message_e2e_cold_s"]["median"] == 1.8


def test_browser_transcript_keyed_by_segment_not_stream():
    js = (SPIKE / "client" / "app.js").read_text()
    assert 'attrs["lk.segment_id"]' in js and "transcriptKey(" in js
    assert "interim.get(key)" in js and "interim.get(id)" not in js


def test_panel_distinguishes_operation_states():
    js = (SPIKE / "client" / "app.js").read_text()
    for s in ("pending", "running", "completed", "failed", "cancelled"):
        assert f"{s}:" in js
    assert "No findings, adjustments or probabilities were produced" in js
    assert "msg.status?.error" not in js  # raw error text is no longer shown


def test_lookup_tool_registered():
    assert hasattr(agent.LucyAgent, "fact_check")
