"""CP9.6-F: the production text worker, its LiveKit room bridge, the signed handoff, the
join token, the browser client and the production wiring - all offline.

No LiveKit server, no provider call: the bridge runs against an in-memory room sender,
the conversation model is the scripted model, the token is decoded locally, and the
production factory is checked to fail closed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import pathlib
import sys

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy.demo import demo_owner, demo_runtime, ticking
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.model import ModelStep, ScriptedModel
from diski9.lucy.research import ResearchDesk
from diski9.lucy.sessions import SessionStore
from diski9.lucy.web import LucyUnavailable, signed_metadata
from diski9.lucy.worker import REPLY_TOPIC, TextBridge, TextHandler, parse_message

from . import demo_store as D

SECRET = "s" * 40
ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "diski9" / "app" / "lucy_static"


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_w") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def reply(text):
    return ModelStep(text=text, usage={"openai_input": 900, "openai_output": 60})


def handler(store, texts, hist=None):
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    return TextHandler(rt, ScriptedModel([reply(t) for t in texts]), store,
                       sessions=SessionStore(clock, history=hist), desk=ResearchDesk(rt))  # fmt: skip


class Room:
    def __init__(self):
        self.sent = []

    async def send(self, text, topic):
        self.sent.append((topic, json.loads(text)))


def meta(user=None):
    return signed_metadata(user or demo_owner().user_id, "sid", "lucy")


def test_parse_message():
    assert parse_message("hello") == ("hello", None)
    assert parse_message('{"text": "hi", "fixture_id": 9001}') == ("hi", 9001)
    assert parse_message('{"text": "hi", "fixture_id": "9001"}') == ("hi", 9001)
    assert parse_message('{"text": "hi", "fixture_id": true}') == ("hi", None)
    assert parse_message('{"text": "hi", "fixture_id": "1; drop"}') == ("hi", None)
    assert parse_message("[1, 2]") == ("[1, 2]", None)
    # CP9.8 WP-B: never truncated silently - one character over is kept, so the engine
    # refuses the message explicitly ("message_too_long", nothing charged)
    assert len(parse_message("x" * 5000)[0]) == 2001


def test_bridge_answers_the_verified_owner_and_persists_the_week(store, monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    clock = ticking(lambda: D.NOW)
    hist = InMemoryConversationStore(clock)
    h = handler(store, ["Brookvale are slight favourites."], hist)
    room = Room()
    bridge = TextBridge(h, meta(), room.send)
    out = asyncio.run(bridge.on_message(demo_owner().user_id,
                                        json.dumps({"text": "Who wins?", "fixture_id": D.MAIN})))  # fmt: skip
    assert out["status"] == "completed" and out["text"] == "Brookvale are slight favourites."
    assert room.sent == [(REPLY_TOPIC, out)]
    rows = hist.bind(demo_owner().user_id).load_week()[D.MAIN]
    assert [(r["role"], r["body"]) for r in rows] == [
        ("owner", "Who wins?"),
        ("lucy", "Brookvale are slight favourites."),
    ]
    # restart: a new worker handler over the same history continues the same thread
    h2 = handler(store, ["Yes."], hist)
    s = h2.sessions.open(demo_owner().user_id, "lucy")
    assert [t.text for t in s.thread(D.MAIN).turns] == [
        "Who wins?",
        "Brookvale are slight favourites.",
    ]


def test_bridge_refuses_other_participants_and_bad_handoffs(store, monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    h = handler(store, ["never"])
    room = Room()
    out = asyncio.run(TextBridge(h, meta(), room.send).on_message("someone-else", "hi"))
    assert out["status"] == "refused" and out["reason"] == "not_authorised"
    forged = meta()[:-3] + "AAA"
    out = asyncio.run(TextBridge(h, forged, room.send).on_message(demo_owner().user_id, "hi"))
    assert out["reason"] == "not_authorised"
    jenkins = signed_metadata(demo_owner().user_id, "sid", "jenkins")
    assert h.on_text(jenkins, "hi").reason == "not_authorised"
    assert h.model.calls == []  # the model was never called: no turn ran


def test_worker_turns_are_reserved_and_settled_like_web_turns(store, monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    h = handler(store, ["Fine."])
    from diski9.research_service.settings import TrustedOwner

    res = h.on_text(meta(), "hello", fixture_id=D.MAIN)
    assert res.status == "completed"
    repo = h.runtime.repo_for(TrustedOwner(demo_owner().user_id, established_by="server_session"))
    kinds = [(r["units"]["kind"], r["units"].get("activity")) for r in repo.ledger
             if r["operation"] == "lookup"]  # fmt: skip
    assert kinds == [("reservation", "conversation"), ("settlement", None)]


def test_worker_never_touches_audio():
    src = (ROOT / "src" / "diski9" / "lucy" / "worker.py").read_text()
    assert "SUBSCRIBE_NONE" in src
    for word in ("stt", "tts", "silero", "deepgram", "cartesia", "AgentSession",
                 "publish_track", "microphone", "audio_enabled=True"):  # fmt: skip
        assert (
            word
            not in src.replace("speech-to-text", "")
            .lower()
            .replace("never subscribes to audio", "")
            or word == "stt"
            and "stt=" not in src
        ), word
    js = (STATIC / "lucy_live.js").read_text()
    for word in ("setMicrophoneEnabled", "getUserMedia", "createLocalTracks",
                 "setCameraEnabled", "publishTrack"):  # fmt: skip
        assert word not in js, word
    assert "sendText" in js and '"lk.chat"' in js and '"lucy.reply"' in js


def test_vendored_client_is_the_pinned_build():
    data = (STATIC / "livekit-client.umd.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == (
        "98f28b9999472f45fb933b1ee566fefb6abed399f8154345642fce8de4aa2494"
    )
    assert not (ROOT / "src" / "diski9" / "app" / "assets" / "livekit-client.umd.js").exists()


# ------------------------------------------------------------------ token, endpoint
LK = ROOT / "spikes" / "lucy" / ".venv" / "lib"


def _livekit_api():
    sites = sorted(LK.glob("python*/site-packages")) if LK.exists() else []
    if not sites:
        pytest.skip("livekit-api is not installed here (optional package)")
    sys.path.insert(0, str(sites[0]))
    try:
        from livekit import api  # noqa: F401
    except Exception:  # noqa: BLE001
        pytest.skip("livekit-api could not be imported")
    finally:
        sys.path.remove(str(sites[0]))


def test_token_dispatches_the_worker_with_signed_metadata_and_no_tracks(monkeypatch):
    _livekit_api()
    import base64

    from diski9.lucy.web import livekit_token
    from diski9.lucy.worker import AGENT_NAME

    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "x" * 40)
    sites = sorted(LK.glob("python*/site-packages"))
    sys.path.insert(0, str(sites[0]))
    try:
        m = meta()
        tok = livekit_token(demo_owner().user_id, m)
    finally:
        sys.path.remove(str(sites[0]))
    body = tok.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    assert claims["sub"] == demo_owner().user_id and claims["metadata"] == m
    video = claims["video"]
    assert video["roomJoin"] is True and video["canPublish"] is False
    assert video["canPublishData"] is True
    agents = claims["roomConfig"]["agents"]
    assert agents == [{"agentName": AGENT_NAME, "metadata": m}]


def test_static_client_is_served_only_in_live_mode(store, monkeypatch):
    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.lucy.demo import build_demo_service

    data = ScreenerData(make_engine(f"sqlite:///{store.path}"), ttl_seconds=0,
                        clock=lambda: D.NOW)  # fmt: skip
    app = create_app(data, lucy=build_demo_service(store, lambda: D.NOW))
    client = app.server.test_client()
    monkeypatch.delenv("LUCY_TRANSPORT", raising=False)
    assert client.get("/lucy/static/lucy_live.js").status_code == 404
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    r = client.get("/lucy/static/lucy_live.js")
    assert r.status_code == 200 and r.headers["X-Content-Type-Options"] == "nosniff"
    assert b"verify_metadata" not in client.get("/lucy/static/..%2Fweb.py").data
    assert client.get("/lucy/static/README.md").status_code == 404


def test_demonstration_stays_local_even_with_livekit_configured(store, monkeypatch):
    from diski9.app import lucy_ui
    from diski9.app.lucy_ui import live_mode
    from diski9.lucy.demo import build_demo_service

    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    svc = build_demo_service(store, lambda: D.NOW)
    monkeypatch.setattr(lucy_ui, "service", lambda: svc)
    assert live_mode() == "local"


# ------------------------------------------------------------- production wiring
def test_production_wiring_fails_closed(monkeypatch):
    from diski9.lucy import production

    for k in ("LUCY_ENABLED", "LUCY_TRANSPORT", "LUCY_SESSION_SECRET"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(LucyUnavailable, match="LUCY_ENABLED"):
        production.live_pieces()
    monkeypatch.setenv("LUCY_ENABLED", "1")
    with pytest.raises(LucyUnavailable, match="LUCY_TRANSPORT"):
        production.live_pieces()
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    with pytest.raises(LucyUnavailable):  # no session secret
        production.live_pieces()
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(Exception):  # noqa: B017 - the research runtime's own checks refuse
        production.live_pieces(engine=object(), store=object())
    assert production.maybe_web_service() is None  # misconfigured: unavailable, no crash
    monkeypatch.delenv("LUCY_ENABLED")
    assert production.maybe_web_service() is None


def test_web_never_runs_a_live_conversation_model():
    from diski9.lucy.model import OpenAIConversationModel
    from diski9.lucy.service import LucyService

    with pytest.raises(ValueError, match="worker"):
        LucyService(store=None, runtime=None, model=OpenAIConversationModel(object()),
                    principal=lambda: None)  # fmt: skip


# ------------------------------------------------------------------ browser (live mode)
LIVE_BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of WIDTHS) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 } });
    const asked = [];
    // the LiveKit hop is replaced by an in-process stand-in for the worker (no LiveKit
    // server here); everything else is the real page, callbacks and history
    await ctx.route('**/lucy/static/livekit-client.umd.js', r => r.fulfill({ contentType: 'text/javascript', body: 'window.LivekitClient = {};' }));
    await ctx.route('**/lucy/static/lucy_live.js', r => r.fulfill({ contentType: 'text/javascript', body: `
      window.diski9LucyLive = {
        fixture: () => { const el = document.querySelector('[data-lucy-fixture]'); return el ? parseInt(el.getAttribute('data-lucy-fixture'), 10) : null; },
        send: (text, fid) => fetch('/test/worker', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ text: text, fixture_id: fid }) }).then(r => r.json()),
      };` }));
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(w + ': ' + m.text()); });
    p.on('request', q => { if (q.url().includes('/test/worker')) asked.push(q.postData()); });
    const r = {};
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-pick').click();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.waitForSelector('.lucy-page [data-lucy-fixture]');
    await p.waitForFunction(() => !!window.diski9LucyLive);
    await p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first().fill('Who is the favourite?');
    await p.locator('.lucy-page .lucy-send').click();
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('Live reply from the worker'), null, { timeout: 15000 });
    r.transcript = await p.locator('.lucy-page .lucy-transcript').innerText();
    r.asked = asked;
    if (SHOTS) await p.screenshot({ path: `${SHOTS}/lucy_live_text_${w}.png` });
    await p.reload(); await p.waitForSelector('.lucy-page .lucy-transcript');
    r.afterReload = await p.locator('.lucy-page').evaluate(e => e.textContent);
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.widths[w] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_live_text_journey(store, monkeypatch):
    import os

    from flask import jsonify, request

    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.lucy.service import LucyService

    from .test_cp96d_lucy_ui import _node, _serve

    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    shots = os.environ.get("DISKI9_SHOTS", "")
    data = ScreenerData(make_engine(f"sqlite:///{store.path}"), ttl_seconds=0,
                        clock=lambda: D.NOW)  # fmt: skip
    widths = {}
    for w in (390, 768, 1280):
        clock = ticking(lambda: D.NOW)
        hist = InMemoryConversationStore(clock)  # shared by the web and the "worker"
        rt = demo_runtime(store, clock)
        web = LucyService(store=store, runtime=rt, model=ScriptedModel([]),
                          principal=lambda: demo_owner(D.NOW),
                          sessions=SessionStore(clock, history=hist))  # fmt: skip
        worker = TextHandler(rt, ScriptedModel([reply("Live reply from the worker.")]), store,
                             sessions=SessionStore(clock, history=hist))  # fmt: skip
        app = create_app(data, lucy=web)

        def fake_worker(worker=worker):
            body = request.get_json()
            out = asyncio.run(TextBridge(worker, meta(), Room().send).on_message(
                demo_owner().user_id, json.dumps(body)))  # fmt: skip
            return jsonify(out)

        app.server.add_url_rule("/test/worker", "fake_worker", fake_worker, methods=["POST"])

        srv, base = _serve(app)
        try:
            out = _node(LIVE_BROWSER, f"const BASE = '{base}'; const WIDTHS = [{w}]; "
                                      f"const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
        finally:
            srv.shutdown()
        assert out["errors"] == [], out["errors"]
        widths.update(out["widths"])
        rows = hist.bind(demo_owner().user_id).load_week()[D.MAIN]
        assert [r["role"] for r in rows] == ["owner", "lucy"]
    for w, r in widths.items():
        assert json.loads(r["asked"][0]) == {"text": "Who is the favourite?",
                                             "fixture_id": D.MAIN}, w  # fmt: skip
        assert "Who is the favourite?" in r["transcript"], w
        assert "Live reply from the worker." in r["transcript"], w
        assert "Live reply from the worker." in r["afterReload"], w  # from the week's history
        assert "This Week's Matches" in r["afterReload"], w
        assert r["overflow"] <= 0, w


# ------------------------------------------------------------------ CP9.6-F failed start, cause B
def test_entrypoint_is_module_level_and_survives_a_real_spawn():
    """LiveKit pickles the entrypoint into each job process by its importable name; the
    explicit spawn context is what macOS uses (and works the same on Linux CI)."""
    import multiprocessing as mp

    from diski9.lucy import worker as w

    assert w.entrypoint.__module__ == "diski9.lucy.worker"
    assert w.entrypoint.__qualname__ == "entrypoint"
    w.require_spawnable()
    p = mp.get_context("spawn").Process(target=w._spawn_probe, args=(w.entrypoint,))
    p.start()
    p.join(60)
    assert p.exitcode == 0


def test_a_nested_entrypoint_is_refused_before_any_process_starts():
    """The original defect: a function defined inside ``run`` cannot cross a spawn. The
    self-check refuses it up front, so the pool can never enter its retry loop."""
    import multiprocessing as mp

    from diski9.lucy import worker as w
    from diski9.lucy.web import LucyUnavailable

    def run():
        async def entrypoint(ctx):
            return None

        return entrypoint

    nested = run()
    with pytest.raises(LucyUnavailable, match="not importable"):
        w.require_spawnable(nested)
    p = mp.get_context("spawn").Process(target=w._spawn_probe, args=(nested,))
    with pytest.raises((AttributeError, Exception), match="local object"):
        p.start()


def test_worker_main_runs_through_the_importable_module():
    from pathlib import Path

    from diski9.lucy import worker as w

    src = Path(w.__file__).read_text()
    main = src[src.index('if __name__ == "__main__":') :]
    assert "from diski9.lucy.worker import run" in main
    run_src = src[src.index("def run() -> None:") : src.index('if __name__ == "__main__":')]
    assert run_src.index("require_spawnable(job)") < run_src.index("AgentServer()")
    assert "server.rtc_session(job," in run_src  # the checked function is the one registered
    assert "async def entrypoint" not in run_src  # never nested again
