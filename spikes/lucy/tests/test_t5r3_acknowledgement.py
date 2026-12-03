"""Acknowledgement before slow external work (owner requirement, Run 3 review).
Mocked: a fake session records when speech is dispatched relative to the slow work."""

import asyncio
import json
import time
from types import SimpleNamespace

import pytest
from conftest import FIXTURE_A, FakeOpenAI

from lucy_spike import agent, core, lookup, metrics_log


class FakeSession:
    def __init__(self):
        self.said, self.replies = [], []
        self.agent_state, self.user_state = "listening", "listening"

    def say(self, text, allow_interruptions=True):
        self.said.append((time.monotonic(), text))
        return SimpleNamespace(done=lambda: False)  # returns at once; never awaited

    def generate_reply(self, instructions):
        self.replies.append(instructions)


def answer_resp():
    a = {
        "status": "verified",
        "answer": "A leads.",
        "as_of": "3 Dec 2026",
        "sources": [{"url": "https://e.org", "title": "t", "date": "2 Dec 2026"}],
        "conflicts": "",
        "stored_data_note": "",
    }
    return {
        "status": "completed",
        "output": [
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(a)}]}
        ],
        "usage": {"input_tokens": 100, "output_tokens": 10},
    }


class SlowLookupClient:
    def __init__(self, delay=0.2):
        self.delay, self.calls = delay, []
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **req):
        self.calls.append(time.monotonic())
        await asyncio.sleep(self.delay)
        return answer_resp()


@pytest.fixture
def lucy_agent(ledger, tmp_path, monkeypatch):
    c = core.LucyCore(ledger=ledger, openai_client=FakeOpenAI())
    c.lookups.client = SlowLookupClient()
    a = agent.LucyAgent(c, panel=None, metrics=metrics_log.MetricsLog("s", tmp_path / "m.jsonl"))
    sess = FakeSession()
    monkeypatch.setattr(type(a), "session", property(lambda self: sess), raising=False)

    async def panel(_):
        return None

    a.panel = panel
    a._announce_when_done = lambda op: asyncio.sleep(0)
    a.PROGRESS_AT_S = ()
    yield a, sess, c
    monkeypatch.delattr(type(a), "session", raising=False)


def test_ack_is_dispatched_before_slow_lookup_and_not_awaited(lucy_agent):
    a, sess, c = lucy_agent
    t0 = time.monotonic()
    r = asyncio.run(a.fact_check(None, "Who leads the PSL?", "Give me a second, love."))
    done = time.monotonic()
    assert r["status"] == "verified"
    assert [t for _, t in sess.said] == ["Give me a second, love."]
    said_at = sess.said[0][0]
    assert said_at <= c.lookups.client.calls[0] < done  # spoken before the work starts
    assert said_at - t0 < 0.05  # immediately, not after the 0.2 s lookup


def test_no_ack_for_cached_refused_or_when_model_already_spoke(lucy_agent):
    a, sess, c = lucy_agent
    asyncio.run(a.fact_check(None, "Who leads the PSL?", "Hang on."))
    asyncio.run(a.fact_check(None, "who leads the psl", "Hang on again."))  # cached
    asyncio.run(a.fact_check(None, "What are the odds on Chelsea?", "Let me see."))  # refused
    a._generation_spoke = True  # model preamble already spoken this generation
    asyncio.run(a.fact_check(None, "Is Saka fit?", "One moment."))
    assert [t for _, t in sess.said] == ["Hang on."]


def test_no_ack_when_limits_reached(lucy_agent, monkeypatch):
    a, sess, c = lucy_agent
    monkeypatch.setattr(lookup, "MAX_LOOKUPS_PER_SESSION", 0)
    r = asyncio.run(a.fact_check(None, "Who leads the PSL?", "Hang on."))
    assert "refused" in r and sess.said == []


def test_research_ack_only_when_research_really_starts(lucy_agent):
    a, sess, c = lucy_agent

    async def go():
        a.resolved_ids.add(FIXTURE_A)
        r = await a.start_research(None, FIXTURE_A, "Leave that with me, sweetheart.")
        assert r["started"] and r["acknowledged"]
        await c.wait()
        again = await a.start_research(None, FIXTURE_A, "Let me dig in again.")
        assert again["already_researched"]  # reuse: no new work, no acknowledgement

    asyncio.run(go())
    assert [t for _, t in sess.said] == ["Leave that with me, sweetheart."]


def test_ack_is_trimmed_and_empty_ack_says_nothing(lucy_agent):
    a, sess, c = lucy_agent
    assert a._acknowledge("   ", "lookup") is False
    assert a._acknowledge("x" * 500, "lookup") is True
    assert len(sess.said[0][1]) == a.ACK_MAX_CHARS


def test_progress_lines_come_from_real_state_only(lucy_agent):
    a, sess, c = lucy_agent
    op = {
        "op_id": 1,
        "fixture": "Chelsea v Liverpool",
        "state": "running",
        "stage": "searching",
        "searches": 4,
        "_t0": time.monotonic() - 61,
    }
    text = a.progress_instructions(op)
    assert "searching (4 searches so far)" in text and "61 seconds" in text
    assert "nothing about findings" in text
    op["state"] = "completed"
    assert a.progress_instructions(op) is None


def test_progress_update_skipped_while_conversation_active(lucy_agent):
    a, sess, c = lucy_agent
    a.PROGRESS_AT_S = (0.05,)
    op = {
        "op_id": 1,
        "fixture": "X v Y",
        "state": "running",
        "stage": "searching",
        "searches": 1,
        "_t0": time.monotonic(),
    }
    a._last_activity = time.monotonic()  # someone just spoke
    asyncio.run(a._progress_updates(op))
    assert sess.replies == []
    a._last_activity = 0.0
    op["_t0"] = time.monotonic()
    asyncio.run(a._progress_updates(op))
    assert len(sess.replies) == 1


def test_persona_acknowledgement_rules():
    from lucy_spike import profiles

    c = " ".join(profiles.LUCY.conversation.split())
    s = " ".join(profiles.SHARED_RULES.split())
    assert "ALWAYS fill the tool's acknowledgement field" in c
    assert "cached) questions need no acknowledgement" in c
    assert "never invent progress" in c
    assert "Never say research has started, progressed or finished unless research_status" in s
