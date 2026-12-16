"""CP9.8 Stage B: the Talk adapter and the one-engine proof (D1).

* Every analytical voice turn reaches the existing engine: a recognised utterance handed to
  the agent's ``llm_node`` runs ``engine.run_turn`` through the real ``TextHandler`` and
  ``TextBridge`` (scripted model, real reservation and settlement, spoken mark).
* No independent LiveKit LLM or tool path exists: the session's LLM is an inert marker that
  raises if used, the agent has no tools or instructions, no LiveKit LLM plugin is a
  dependency or imported, and preemptive (speculative) generation is off.
* Dependency isolation: Chat and the web app import nothing from the voice packages.

The LiveKit-dependent tests skip where the optional ``lucy-voice`` extra is absent (CI);
the engine-path and isolation tests always run. No LiveKit server, no provider.
"""

from __future__ import annotations

import asyncio
import importlib.util
import pathlib
import subprocess
import sys

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy import voice as V
from diski9.lucy.demo import demo_owner, demo_runtime, ticking
from diski9.lucy.model import ModelStep, ScriptedModel
from diski9.lucy.sessions import SessionStore
from diski9.lucy.web import signed_metadata
from diski9.lucy.worker import TextBridge, TextHandler

from . import demo_store as D

SECRET = "s" * 40
ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp98b_w") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


class Meter:
    listening = False
    stop_reason = None

    def start_listening(self):
        self.listening = True

    def stop_listening(self):
        self.listening = False

    def tick(self):
        return "ok"

    def authorise_tts(self, n):
        return True


def stack(store, texts):
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    model = ScriptedModel([ModelStep(text=t, usage={"openai_input": 900, "openai_output": 60})
                           for t in texts])  # fmt: skip
    h = TextHandler(rt, model, store, sessions=SessionStore(clock))
    sent = []

    async def send(text, topic):
        sent.append((topic, text))

    m = signed_metadata(demo_owner().user_id, "sid", "lucy", room="lucy-r", mode="talk")
    bridge = TextBridge(h, m, send)
    from diski9.lucy.talk_context import TalkContext, stored_fixture

    ctx = TalkContext(stored_fixture(store))  # CP9.8 C1: validated against the store
    assert ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})["ok"]
    c = V.VoiceController(bridge=bridge, meter=Meter(), publish_state=lambda s: None,
                          set_audio_input=lambda on: None, context=ctx)  # fmt: skip
    return c, h, rt, model, sent


def test_a_spoken_utterance_runs_the_existing_engine_with_its_reservation(store):
    from diski9.research_service.settings import TrustedOwner

    async def go():
        c, h, rt, model, sent = stack(store, ["Brookvale are slight favourites."])
        await c.set_mode("talk")  # C1: the match comes from the Talk context, not the session
        out = [x async for x in c.respond("Who wins on Saturday?")]
        for _ in range(30):
            await asyncio.sleep(0.01)
        return out, h, rt, model

    out, h, rt, model = asyncio.run(go())
    assert "".join(out).strip() == "Brookvale are slight favourites."
    assert len(model.calls) == 1  # the engine's model call (the only model)
    repo = rt.repo_for(TrustedOwner(demo_owner().user_id, established_by="server_session"))
    kinds = [(r["units"]["kind"], r["units"].get("activity")) for r in repo.ledger
             if r["operation"] == "lookup"]  # fmt: skip
    assert kinds == [("reservation", "conversation"), ("settlement", None)]
    s = h.sessions.open(demo_owner().user_id, "lucy")
    owner_turn = [t for t in s.thread(D.MAIN).turns if t.role == "owner"][-1]
    assert "voice:spoken" in owner_turn.checked


def test_chat_and_the_web_never_import_voice_packages():
    """Dependency isolation: importing the app, the text worker and the Talk controller
    loads no LiveKit plugin (the extras are optional; Chat works without them)."""
    code = ("import sys, diski9.app, diski9.lucy.worker, diski9.lucy.voice, diski9.lucy.web; "
            "bad = [m for m in sys.modules if m.startswith(('livekit.plugins', 'onnxruntime', "
            "'transformers'))]; print(bad); sys.exit(1 if bad else 0)")  # fmt: skip
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


def test_no_livekit_llm_plugin_is_a_dependency_or_imported():
    py = (ROOT / "pyproject.toml").read_text()
    assert "livekit-plugins-openai" not in py and "livekit-agents[openai" not in py
    for f in (ROOT / "src").rglob("*.py"):
        src = f.read_text()
        assert "plugins.openai" not in src and "plugins import openai" not in src, f
        assert "preemptive_generation=True" not in src, f


# ------------------------------------------------------------------ with LiveKit installed
lk = pytest.mark.skipif(importlib.util.find_spec("livekit.plugins.deepgram") is None,
                        reason="the optional lucy-voice extra is not installed here")  # fmt: skip


@lk
def test_the_session_llm_is_inert_and_the_agent_has_no_tools():
    from livekit.agents import llm

    from diski9.lucy import voice_worker as W

    cls = W.classes()
    e = cls["EngineLLM"]()
    assert isinstance(e, llm.LLM) and e.model == "lucy-engine"
    with pytest.raises(RuntimeError):
        e.chat(chat_ctx=None)
    agent = cls["LucyVoiceAgent"](controller=None, meter=Meter(), on_refused=lambda: None)
    assert agent.tools == [] and agent.instructions == ""


@lk
def test_the_session_uses_the_accepted_configuration_and_no_speculative_turns(monkeypatch):
    from livekit.plugins.turn_detector import multilingual

    from diski9.lucy import voice_worker as W
    from diski9.lucy.voice_budget import VoiceLimits
    from diski9.lucy.voice_config import VoiceConfig

    class Detector:  # the real one loads its model files from the local cache at start
        pass

    monkeypatch.setattr(multilingual, "MultilingualModel", Detector)
    cfg = VoiceConfig(voice_id="voice-x", keyterms=("Arsenal",))

    async def build():  # the plugins need a running event loop; nothing connects
        return W.build_session(cfg, vad=None, limits=VoiceLimits(),
                               keys={"DEEPGRAM_API_KEY": "k", "CARTESIA_API_KEY": "k"})  # fmt: skip

    s = asyncio.run(build())
    assert type(s.llm).__name__ == "EngineLLM"
    assert s.options.preemptive_generation in (False, {"enabled": False}) or \
        getattr(s.options.preemptive_generation, "enabled", False) is False  # fmt: skip
    assert s.stt.model == "nova-3" and s.stt._opts.mip_opt_out is True
    assert s.tts.model == "sonic-3.6"
    assert s.conn_options.tts_conn_options.max_retry == 0  # 6.2: never resend text


@lk
def test_llm_node_delegates_to_the_controller_and_tts_node_is_gated(store):
    from livekit.agents import Agent, llm

    from diski9.lucy import voice_worker as W

    async def go():
        c, h, rt, model, sent = stack(store, ["Fine."])
        await c.set_mode("talk")
        h.sessions.open(demo_owner().user_id, "lucy").active = D.MAIN
        agent = W.classes()["LucyVoiceAgent"](c, Meter(), lambda: None)
        ctx = llm.ChatContext()
        ctx.add_message(role="user", content="Who wins?")
        out = [x async for x in agent.llm_node(ctx, [], None)]
        return out, model

    out, model = asyncio.run(go())
    assert "".join(out).strip() == "Fine." and len(model.calls) == 1

    seen = []

    async def fake_tts(self, text, settings):
        async for t in text:
            seen.append(t)
            yield b"frame"

    class Refuse(Meter):
        def authorise_tts(self, n):
            return False

    async def go2(monkeypatch_target):
        agent = W.classes()["LucyVoiceAgent"](None, Refuse(), lambda: seen.append("refused"))

        async def text():
            yield "Spoken words."

        return [f async for f in agent.tts_node(text(), None)]

    import unittest.mock as um

    with um.patch.object(Agent.default, "tts_node", fake_tts):
        frames = asyncio.run(go2(None))
    assert seen == ["refused"] and frames == []  # nothing uncovered reached synthesis


def test_a_superseded_turn_never_offers_an_actionable_result(store, monkeypatch):
    """D7 on the real handler: a card, a scenario or a Your View proposal produced by a turn
    the owner talked over is never offered (the reply itself is still saved and shown)."""
    from diski9.lucy import worker as Wk
    from diski9.lucy.engine import TurnResult

    class Collector:
        def __init__(self, *a, **k):
            self.draft, self.retry, self.args = {"point": "x"}, None, {"slot": 1}

    monkeypatch.setattr(Wk, "DraftCollector", Collector)
    monkeypatch.setattr(Wk, "ScenarioCollector", Collector)
    monkeypatch.setattr(Wk, "YourViewCollector", Collector)
    monkeypatch.setattr(Wk.cards, "action_token", lambda *a, **k: "signed-card")
    monkeypatch.setattr(Wk, "run_turn", lambda *a, **k: TurnResult("completed", reply="ok",
                                                                  lookup_id="l1"))  # fmt: skip
    from diski9.lucy.history import InMemoryConversationStore

    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    h = TextHandler(rt, ScriptedModel([]), store,
                    sessions=SessionStore(clock, history=InMemoryConversationStore(clock)),
                    desk=object(), judge=object(), principal_for=lambda u: object(),
                    owner_tools_factory=lambda p: object())  # fmt: skip
    h._research = lambda owner, principal: lambda fid: {"available": True}
    monkeypatch.setattr(h.sessions, "persist", lambda s, f, new: [1, 2])
    m = signed_metadata(demo_owner().user_id, "sid", "lucy", room="lucy-r", mode="talk")
    live = h.on_text(m, "Reconsider Newcastle.", fixture_id=D.MAIN, superseded=lambda: False)
    stale = h.on_text(m, "Reconsider Newcastle.", fixture_id=D.MAIN, superseded=lambda: True)
    assert live.card == "signed-card" and live.scenario and live.your_view
    assert stale.card is None and stale.scenario is None and stale.your_view is None
    assert stale.reply == "ok"
