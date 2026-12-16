"""CP9.8 Stage B: the Talk controls and interaction states in a real browser (offline).

A stand-in LiveKit room records what the Talk client does (session request, RPCs to the
worker, microphone publishing) and feeds back the worker's content-free states. The
server side is the real app with Talk switched on: the session endpoint, its Talk check
and the renewal endpoint run for real. No LiveKit server, no microphone, no provider.
"""

from __future__ import annotations

import dataclasses
import json

import pytest

from diski9.lucy import web
from diski9.research_providers import voice_pricing as vp

from .test_cp96d_lucy_ui import _node, _serve
from .test_cp96s1_context import env  # noqa: F401 - fixture
from .test_cp96s1_session_boundary import LK_KEY, LK_SECRET, SECRET, live_service, uuid_owner


def voice_owner():
    p = uuid_owner()
    return dataclasses.replace(p, features=frozenset(p.features | {"lucy.voice"}))


TALK = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  await ctx.route('**/lucy/static/livekit-client.umd.js', r => r.fulfill({ contentType: 'text/javascript', body: `
    window.__rpc = []; window.__mic = []; window.__disc = 0;
    window.LivekitClient = { RoomEvent: { ParticipantConnected: 'pc', Disconnected: 'dc', TrackSubscribed: 'ts' },
      Room: class { constructor() { this.remoteParticipants = new Map([['lucy-agent', {}]]); this.state = 'new'; this.h = {}; const room = this;
        const state = (s) => setTimeout(() => room.h['lucy.voice']({ readAll: () => Promise.resolve(JSON.stringify(s)) }), 0);
        this.localParticipant = {
          performRpc: (o) => { window.__rpc.push([o.method, JSON.parse(o.payload)]);
            if (o.method === 'lucy.set_mode') { state({ state: 'listening', mode: 'talk', muted: false }); }
            if (o.method === 'lucy.mute') { state({ state: JSON.parse(o.payload).muted ? 'muted' : 'listening' }); }
            return Promise.resolve(JSON.stringify({ ok: true, mode: 'talk' })); },
          setMicrophoneEnabled: (on, opts) => { window.__mic.push([on, opts || null]); return Promise.resolve(); },
          sendText: () => Promise.resolve() }; }
        registerTextStreamHandler(topic, f) { this.h[topic] = f; }
        on() {}
        disconnect() { this.state = 'disconnected'; window.__disc += 1; }
        connect(url, token) { this.state = 'connected'; return Promise.resolve(); } } };` }));
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  const state = () => p.locator('.lucy-page [data-lucy-talk-state]').first().innerText();
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
  await p.locator('.lucy-page').getByRole('button', { name: 'Talk', exact: true }).click();
  await p.waitForFunction(() => !!window.diski9LucyTalk, null, { timeout: 20000 });
  const btn = (k) => p.locator(`.lucy-page [data-lucy-talk="${k}"]`).first();
  out.initial = { state: await state(), startEnabled: await btn('start').isEnabled(), muteEnabled: await btn('mute').isEnabled() };
  // 1. prices not approved: Talk is refused on the server; nothing is published
  await btn('start').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'unavailable', null, { timeout: 20000 });
  out.refused = { state: await state(), mic: await p.evaluate(() => window.__mic.length), rpc: await p.evaluate(() => window.__rpc.length) };
  // 2. approved: start, listen, mute, stop speaking, renew, end
  await fetch(BASE + 'test/approve');
  await btn('start').click();
  await p.waitForFunction(() => window.__mic.length > 0, null, { timeout: 20000 });
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'listening', null, { timeout: 20000 });
  out.started = { state: await state(), mic: await p.evaluate(() => window.__mic[0]), rpc: await p.evaluate(() => window.__rpc.map(x => x[0])),
                  ctx: await p.evaluate(() => window.__rpc[0][1]),
                  startEnabled: await btn('start').isEnabled(), endEnabled: await btn('end').isEnabled() };
  await btn('mute').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'muted', null, { timeout: 20000 });
  out.muted = { state: await state(), mic: await p.evaluate(() => window.__mic[window.__mic.length - 1][0]),
                pressed: await btn('mute').getAttribute('aria-pressed') };
  await btn('stop').click();
  await p.waitForFunction(() => window.__rpc.some(x => x[0] === 'lucy.stop_speaking'), null, { timeout: 20000 });
  await p.waitForFunction(() => window.__rpc.some(x => x[0] === 'lucy.renew'), null, { timeout: 20000 });
  out.renewed = await p.evaluate(() => window.__rpc.filter(x => x[0] === 'lucy.renew')[0][1].metadata);
  await btn('end').click();
  await p.waitForFunction(() => window.__rpc.some(x => x[0] === 'lucy.end'), null, { timeout: 20000 });
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'off', null, { timeout: 20000 });
  out.ended = { state: await state(), disc: await p.evaluate(() => window.__disc), startEnabled: await btn('start').isEnabled() };
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_talk_controls_states_and_renewal(env, monkeypatch):  # noqa: F811
    data, store = env
    from diski9.app import create_app

    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.invalid")
    monkeypatch.setenv("LIVEKIT_API_KEY", LK_KEY)
    monkeypatch.setenv("LIVEKIT_API_SECRET", LK_SECRET)
    monkeypatch.setattr(vp, "APPROVED", None)
    monkeypatch.setattr(vp, "MAX_AGE_DAYS", 10_000)
    monkeypatch.setattr(web, "SESSION_TTL_S", 92)  # renewal falls due after about 2 s
    talk_tokens = []

    def token(user_id, metadata, *, room=None, talk=False):
        talk_tokens.append((talk, room))
        return "lk-token-placeholder"

    monkeypatch.setattr(web, "livekit_token", token)
    svc = live_service(store, principal=voice_owner)
    app = create_app(data, lucy=svc)

    @app.server.get("/test/approve")
    def _approve():
        vp.APPROVED = dataclasses.replace(vp.TEST_FIXTURE, source="offline browser test")
        return "ok"

    srv, base = _serve(app)
    try:
        r = _node(TALK, f"const BASE = '{base}';")
    finally:
        srv.shutdown()
    assert r["errors"] == []
    assert r["initial"] == {"state": "Talk is off.", "startEnabled": True, "muteEnabled": False}
    assert "approved voice prices" in r["refused"]["state"]
    assert r["refused"]["mic"] == 0 and r["refused"]["rpc"] == 0  # nothing published or asked
    s = r["started"]
    # CP9.8 C1: the selected match is sent and acknowledged before Talk starts listening
    assert s["state"] == "Listening…" and s["rpc"] == ["lucy.context", "lucy.set_mode"]
    assert s["ctx"]["seq"] == 1 and s["ctx"]["kind"] in ("match", "none")
    assert s["mic"] == [True, {"echoCancellation": True, "noiseSuppression": True,
                               "autoGainControl": True}]  # fmt: skip
    assert s["startEnabled"] is False and s["endEnabled"] is True
    assert r["muted"] == {"state": "Microphone muted.", "mic": False, "pressed": "true"}
    renewed = web.verify_metadata(r["renewed"])
    assert renewed["m"] == "talk" and renewed["r"] == talk_tokens[-1][1]  # same room
    assert r["ended"] == {"state": "Talk is off.", "disc": 1, "startEnabled": True}
    assert talk_tokens == [(True, talk_tokens[0][1])]  # one Talk token, microphone grant


def test_the_text_client_stays_text_only_and_the_talk_client_is_gated(monkeypatch):
    from pathlib import Path

    live = (Path(web.STATIC_DIR) / "lucy_live.js").read_text()
    for word in ("setMicrophoneEnabled", "getUserMedia", "createLocalTracks", "publishTrack"):
        assert word not in live
    talk = (Path(web.STATIC_DIR) / "lucy_talk.js").read_text()
    assert "retry" not in talk.lower().replace("nothing is retried", "")
    assert "echoCancellation: true" in talk and "/lucy/session/renew" in talk
    from flask import Flask

    app = Flask("t")
    web.register(app, lambda: None)
    c = app.test_client()
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    monkeypatch.delenv("LUCY_VOICE_ENABLED", raising=False)
    assert c.get("/lucy/static/lucy_talk.js").status_code == 404
    monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    assert c.get("/lucy/static/lucy_talk.js").status_code == 200
    assert c.get("/lucy/static/lucy_live.js").status_code == 200


@pytest.mark.parametrize("enabled", [False, True])
def test_the_talk_tab_is_a_placeholder_unless_talk_is_offered(monkeypatch, enabled):
    from diski9.app import lucy_ui

    monkeypatch.setattr(lucy_ui, "live_mode", lambda: "livekit")
    if enabled:
        monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    else:
        monkeypatch.delenv("LUCY_VOICE_ENABLED", raising=False)
    panel = json.dumps(lucy_ui.talk_panel().to_plotly_json(), default=str)
    assert ("data-lucy-talk" in panel) is enabled
    assert (lucy_ui.TALK_SOON in panel) is (not enabled)
