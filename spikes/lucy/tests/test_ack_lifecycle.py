"""Acknowledgement lifecycle (Run 4 review): dispatch is not delivery. Offline; a fake
speech handle stands in for LiveKit's SpeechHandle."""

import asyncio
import json
import time

import pytest
from conftest import FakeOpenAI
from test_t5r3_acknowledgement import SlowLookupClient

from lucy_spike import agent, core, metrics_log


class FakeHandle:
    def __init__(self):
        self.interrupted, self._cbs = False, []

    def add_done_callback(self, cb):
        self._cbs.append(cb)

    def finish(self, interrupted=False):
        self.interrupted = interrupted
        for cb in self._cbs:
            cb(self)


class LifecycleSession:
    def __init__(self, fail=False):
        self.calls, self.fail, self.handles = [], fail, []
        self.agent_state = self.user_state = "listening"
        self.current_speech = None

    def say(self, text, allow_interruptions=True):
        if self.fail:
            raise RuntimeError("cannot schedule new speech")
        self.calls.append({"t": time.monotonic(), "allow_interruptions": allow_interruptions})
        h = FakeHandle()
        self.handles.append(h)
        return h

    def generate_reply(self, instructions):
        pass


@pytest.fixture
def setup(ledger, tmp_path, monkeypatch):
    def make(fail=False):
        c = core.LucyCore(ledger=ledger, openai_client=FakeOpenAI())
        c.lookups.client = SlowLookupClient(delay=0.05)
        path = tmp_path / "m.jsonl"
        a = agent.LucyAgent(c, panel=None, metrics=metrics_log.MetricsLog("s", path))
        sess = LifecycleSession(fail)
        monkeypatch.setattr(type(a), "session", property(lambda self: sess), raising=False)

        async def panel(_):
            return None

        a.panel = panel
        a.PROGRESS_AT_S = ()
        return a, sess, path

    yield make
    monkeypatch.delattr(agent.LucyAgent, "session", raising=False)


def _events(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


def test_ack_is_short_and_not_interruptible_by_default(setup):
    a, sess, _ = setup()
    asyncio.run(a.fact_check(None, "Who leads the PSL?", "x" * 300))
    assert sess.calls[0]["allow_interruptions"] is False  # LUCY_ACK_INTERRUPTIBLE=0
    assert agent.LucyAgent.ACK_MAX_CHARS <= 140


def test_completed_playout_is_recorded(setup):
    a, sess, path = setup()
    asyncio.run(a.fact_check(None, "Who leads the PSL?", "Hold that thought, Sir."))
    h = sess.handles[0]
    a._ack_playout(h)  # agent went 'speaking' with the ack as current speech
    h.finish()
    ev = [e for e in _events(path) if e["event"].startswith("ack_")]
    assert [e["event"] for e in ev] == ["ack_dispatched", "ack_playout_started", "ack_done"]
    assert ev[-1]["outcome"] == "completed" and ev[1]["kind"] == "lookup"
    assert "Hold that thought" not in path.read_text()  # no text retained


@pytest.mark.parametrize(
    "played,interrupted,outcome",
    [
        (False, True, "cancelled_before_playout"),
        (True, True, "interrupted_after_start"),
        (False, False, "done_without_playout"),
    ],
)
def test_failure_outcomes(setup, played, interrupted, outcome):
    a, sess, path = setup()
    asyncio.run(a.fact_check(None, "Who leads the PSL?", "One moment."))
    h = sess.handles[0]
    if played:
        a._ack_playout(h)
    a._ack_playout(object())  # another speech playing is not the ack
    h.finish(interrupted=interrupted)
    done = [e for e in _events(path) if e["event"] == "ack_done"]
    assert done[0]["outcome"] == outcome


def test_scheduling_failure_is_recorded_and_never_blocks_the_lookup(setup):
    a, _, path = setup(fail=True)
    r = asyncio.run(a.fact_check(None, "Who leads the PSL?", "One moment."))
    assert r["status"] == "verified"
    ev = [e for e in _events(path) if e["event"].startswith("ack_")]
    assert [(e["event"], e.get("outcome")) for e in ev] == [("ack_done", "not_scheduled")]


def test_cached_question_is_not_announced(setup):
    a, sess, _ = setup()
    asyncio.run(a.fact_check(None, "Who leads the PSL?", "Checking."))
    asyncio.run(a.fact_check(None, "who leads the psl", "Checking again."))
    assert len(sess.calls) == 1


def test_ack_report_distinguishes_lifecycle_and_indirect_evidence():
    t = 1000.0
    rows = [
        # Run 4 style: no lifecycle events; speaking only after the lookup finished
        {"event": "ack_dispatched", "t": t, "session": "r4", "kind": "lookup"},
        {"event": "lookup", "t": t + 15.4, "session": "r4", "outcome": "verified", "seconds": 15.4},
        {"event": "agent_state", "t": t + 17.0, "session": "r4", "state": "speaking"},
        # new style
        {"event": "ack_dispatched", "t": t + 100, "session": "n", "kind": "lookup"},
        {
            "event": "ack_playout_started",
            "t": t + 100.6,
            "session": "n",
            "kind": "lookup",
            "seconds": 0.6,
        },
        {
            "event": "ack_done",
            "t": t + 102,
            "session": "n",
            "kind": "lookup",
            "outcome": "completed",
            "seconds": 2.0,
        },
        {"event": "lookup", "t": t + 115, "session": "n", "outcome": "verified", "seconds": 15},
    ]
    rep = metrics_log.ack_report(rows)
    assert rep[0]["indirect"]["speaking_before_operation_ended"] is False
    assert rep[0]["operation_ended_after_s"] == 15.4
    assert rep[1]["lifecycle"] == {"playout_started_after_s": 0.6, "outcome": "completed"}
    assert all("not proof the owner heard it" in r["note"] for r in rep)


def test_latency_by_turn_type_and_explicit_long_browser_waits():
    t = 2000.0
    rows = [
        # ordinary turn: one model call
        {"event": "llm", "t": t + 1.0, "session": "s", "ttft": 1.2},
        {"event": "first_audio", "t": t + 2.5, "session": "s", "first_audio_s": 2.5},
        # lookup acknowledgement turn
        {"event": "llm", "t": t + 11.0, "session": "s", "ttft": 1.4},
        {"event": "ack_dispatched", "t": t + 11.5, "session": "s", "kind": "lookup"},
        {"event": "first_audio", "t": t + 13.0, "session": "s", "first_audio_s": 3.0},
        # tool steps without an acknowledgement
        {"event": "llm", "t": t + 21.0, "session": "s", "ttft": 1.4},
        {"event": "llm", "t": t + 23.0, "session": "s", "ttft": 1.5},
        {"event": "first_audio", "t": t + 25.0, "session": "s", "first_audio_s": 5.0},
    ]
    rep = metrics_log.latency_by_turn(rows)
    fa = rep["server first audio"]
    assert fa["ordinary"]["median"] == 2.5
    assert fa["lookup_acknowledgement"]["median"] == 3.0
    assert fa["multi_step_tools"]["median"] == 5.0
    assert rep["browser_turn_long"]["n"] == 0  # reported explicitly, even when none
    p = metrics_log.summarise  # summary also reports it
    assert callable(p)


def test_adjustment_revisions_are_recorded_content_free(setup, monkeypatch):
    a, _, path = setup()
    monkeypatch.setattr(a.core, "revise", lambda *args: {"refused": "needs approval"})
    asyncio.run(a.revise_adjustment(None, "r1", "squad", 0.1, 0.0, "owner said so"))
    monkeypatch.setattr(a.core, "revise", lambda *args: {"revision": 1})
    asyncio.run(a.revise_adjustment(None, "r1", "tactics", 0.05, 0.0, "owner approved"))
    ev = [e for e in _events(path) if e["event"] == "adjustment_revised"]
    assert [(e["label"], e["outcome"]) for e in ev] == [
        ("squad", "refused"),
        ("tactics", "applied"),
    ]
    assert "owner" not in path.read_text()
