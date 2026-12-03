"""Post-Run 5 refinement (offline): the personality change is Lucy-only and leaves
tools, shared analytical rules and budget enforcement untouched; background findings
wait for a conversational gap."""

import asyncio
import importlib.util
import json
import subprocess
import time
from types import ModuleType

from conftest import SPIKE

from lucy_spike import agent, budget, profiles


def _load(name):
    """Load a script module without leaking the owner variables text_eval sets."""
    import os

    keys = ("LUCY_OWNER_NAME", "LUCY_OWNER_SPOKEN_AS")
    saved = {k: os.environ.get(k) for k in keys}
    try:
        spec = importlib.util.spec_from_file_location(name, SPIKE / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _at(commit, path):
    return subprocess.run(
        ["git", "show", f"{commit}:spikes/lucy/{path}"],
        cwd=SPIKE,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_tools_unchanged_since_run5():
    te = _load("text_eval")
    assert te.Config("active", "Sam").tools == json.loads(te.FROZEN_TOOLS_RUN5.read_text())


def test_shared_rules_unchanged_since_run5():
    mod = ModuleType("profiles_ad91796")
    import sys

    sys.modules["profiles_ad91796"] = mod
    mod.__file__ = str(SPIKE / "lucy_spike" / "profiles.py")
    exec(compile(_at("ad91796", "lucy_spike/profiles.py"), "p", "exec"), mod.__dict__)  # noqa: S102
    assert mod.SHARED_RULES == profiles.SHARED_RULES


def test_budget_limits_unchanged():
    assert (budget.SPIKE_CAP_USD, budget.STOP_CEILING_USD, budget.BILLING_BUFFER_USD) == (
        25.0,
        20.0,
        5.0,
    )
    assert budget.SAFETY_FACTOR == 1.25 and budget.LIMITS["cartesia_reserve"] == 2000


def test_love_not_primed_and_repertoire_balanced():
    a = profiles.LUCY.address_and_banter
    flat = " ".join(a.split())
    assert "That's a good point, love" not in flat
    for term in ("Sir", "handsome", "young man", "darling", "sweetheart", "love"):
        assert term in flat, term


class _Sess:
    def __init__(self, states):
        self._states = list(states)
        self.replies = []

    @property
    def agent_state(self):
        return self._states[0][0] if len(self._states) == 1 else self._states.pop(0)[0]

    @property
    def user_state(self):
        return self._states[0][1]

    def generate_reply(self, instructions):
        self.replies.append(instructions)


def test_findings_wait_for_a_gap_and_are_bounded(monkeypatch):
    a = agent.LucyAgent.__new__(agent.LucyAgent)
    a._last_activity = 0.0
    sess = _Sess([("speaking", "listening")] * 3 + [("listening", "listening")])
    monkeypatch.setattr(agent.LucyAgent, "session", property(lambda self: sess), raising=False)
    a.ANNOUNCE_POLL_S = 0.01
    waited = asyncio.run(a._wait_for_gap())
    assert 0 < waited < 1.0
    # never waits forever: a conversation that never pauses still gets the transition
    busy = _Sess([("speaking", "speaking")])
    monkeypatch.setattr(agent.LucyAgent, "session", property(lambda self: busy), raising=False)
    a.ANNOUNCE_MAX_WAIT_S = 0.05
    t0 = time.monotonic()
    asyncio.run(a._wait_for_gap())
    assert time.monotonic() - t0 < 0.5
    monkeypatch.delattr(agent.LucyAgent, "session", raising=False)


def test_findings_instruction_offers_transition_when_topic_moved():
    op = {"fixture": "Chelsea v Liverpool"}
    findings = {"assessment": {"spoken_summary": "x", "categories": []}}
    monkey_numbers = agent.key_numbers
    try:
        agent.key_numbers = lambda f, p: "none"
        text = agent.research_done_instructions(op, "r1", findings)
    finally:
        agent.key_numbers = monkey_numbers
    assert "If the conversation has moved on" in text
    assert "don't launch into the findings" in text
    assert "ask whether he wants them now or after this" in text


def test_preflight_run6_profile_exists():
    pf = _load("run4_preflight")
    assert pf.PROFILES["run6"] == {
        "research": 0,
        "lookups": 1,
        "lookup_usd": 0.20,
        "session_usd": 1.30,
    }
