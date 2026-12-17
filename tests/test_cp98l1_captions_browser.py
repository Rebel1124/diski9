"""CP9.8 Gate L1 corrections C1 and C4 in a real browser (offline).

The real app (Talk switched on) serves the real Talk client; a stand-in LiveKit room
records RPCs and lets the test play LiveKit's own transcription streams
("lk.transcription": the owner's interim and final words, Lucy's words streamed in step
with her voice), Lucy's replies ("lucy.reply") and the worker's states ("lucy.voice").
No LiveKit server, no microphone, no provider, no paid call.
"""

from __future__ import annotations

import dataclasses

from diski9.lucy import web
from diski9.research_providers import voice_pricing as vp

from .test_cp96d_lucy_ui import _node, _serve
from .test_cp96s1_context import env  # noqa: F401 - fixture
from .test_cp96s1_session_boundary import LK_KEY, LK_SECRET, SECRET, live_service, uuid_owner


def voice_owner():
    p = uuid_owner()
    return dataclasses.replace(p, features=frozenset(p.features | {"lucy.voice"}))


CAPTIONS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  await ctx.route('**/lucy/static/livekit-client.umd.js', r => r.fulfill({ contentType: 'text/javascript', body: `
    window.__rpc = []; window.__delivered = []; window.__ctxReply = null; window.__console = [];
    const sleep = (ms) => new Promise(r => setTimeout(r, ms));
    function reader(chunks, attrs, gapMs) {
      const info = { id: 's' + Math.random(), attributes: Object.assign({}, attrs) };
      return { info: info,
        [Symbol.asyncIterator]: async function* () { for (const c of chunks) { await sleep(gapMs || 0); yield c; } },
        readAll: async () => chunks.join('') };
    }
    window.__emit = (topic, chunks, attrs, identity, gapMs) => {
      const room = window.__room; const f = room && room.h[topic];
      if (f) { f(reader(chunks, attrs || {}, gapMs), { identity: identity }); }
    };
    window.__json = (topic, obj) => window.__emit(topic, [JSON.stringify(obj)], {}, 'lucy-agent', 0);
    window.LivekitClient = { RoomEvent: { ParticipantConnected: 'pc', Disconnected: 'dc', TrackSubscribed: 'ts', ParticipantDisconnected: 'pd' },
      Room: class { constructor() { this.remoteParticipants = new Map([['lucy-agent', {}]]); this.h = {}; window.__room = this; const room = this;
        const state = (s) => setTimeout(() => window.__json('lucy.voice', s), 0);
        this.localParticipant = { identity: 'owner-identity',
          performRpc: (o) => { const body = JSON.parse(o.payload); window.__rpc.push([o.method, body]);
            if (o.method === 'lucy.context') {
              const r = window.__ctxReply || { ok: true, state: body.kind, fixture_id: body.fixture_id || null, seq: body.seq };
              return Promise.resolve(JSON.stringify(r)); }
            if (o.method === 'lucy.set_mode') { state({ state: 'listening', mode: 'talk', muted: false }); }
            return Promise.resolve(JSON.stringify({ ok: true, mode: 'talk' })); },
          setMicrophoneEnabled: () => Promise.resolve(), sendText: () => Promise.resolve() }; }
        registerTextStreamHandler(topic, f) { this.h[topic] = f; }
        on() {}
        disconnect() {}
        connect() { return Promise.resolve(); } } };` }));
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  const logs = []; p.on('console', m => logs.push(m.text()));
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
  await p.locator('.lucy-page').getByRole('button', { name: 'Talk', exact: true }).click();
  await p.waitForFunction(() => !!window.diski9LucyTalk, null, { timeout: 20000 });
  const storageBefore = await p.evaluate(() => [Object.keys(localStorage), Object.keys(sessionStorage)]);
  // the selected match the page shows (the chip's data attribute)
  await p.evaluate(() => { const b = document.createElement('b'); b.id = 'chip'; b.setAttribute('data-lucy-fixture', '9001'); document.body.appendChild(b);
    const orig = window.dash_clientside.set_props;
    window.dash_clientside.set_props = (id, props) => { if (id === 'lucy-live-in') { window.__delivered.push(props.data); return; } return orig(id, props); }; });
  await fetch(BASE + 'test/approve');
  const btn = (k) => p.locator(`.lucy-page [data-lucy-talk="${k}"]`).first();
  await btn('start').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'listening', null, { timeout: 20000 });
  out.start = await p.evaluate(() => window.__rpc.map(x => x));
  const caps = () => p.evaluate(() => [...document.querySelectorAll('.lucy-page [data-lucy-captions] .lucy-caption')].map(e => ({ cls: e.className, text: e.textContent })));
  // ---- 1. the owner's words, provisional then final, replaced in place
  await p.evaluate(() => window.__emit('lk.transcription', ['What do'], { 'lk.segment_id': 'u1', 'lk.transcription_final': 'false' }, 'owner-identity'));
  await p.waitForTimeout(60); out.interim1 = await caps();
  await p.evaluate(() => window.__emit('lk.transcription', ['What do Power and'], { 'lk.segment_id': 'u1', 'lk.transcription_final': 'false' }, 'owner-identity'));
  await p.waitForTimeout(60); out.interim2 = await caps();
  await p.evaluate(() => window.__emit('lk.transcription', ['What do Power and Tempo say?'], { 'lk.segment_id': 'u1', 'lk.transcription_final': 'true' }, 'owner-identity'));
  await p.waitForTimeout(60); out.final1 = await caps();
  await p.evaluate(() => window.__emit('lk.transcription', ['What do Power'], { 'lk.segment_id': 'u1', 'lk.transcription_final': 'false' }, 'owner-identity'));
  await p.waitForTimeout(60); out.staleIgnored = await caps();
  // ---- 2. Lucy's words streamed in step with her voice; the final reply held until played
  await p.evaluate(() => window.__json('lucy.voice', { state: 'speaking', mode: 'talk' }));
  await p.evaluate(() => window.__emit('lk.transcription', ['Ashford ', 'rate higher ', 'on Power.'], { 'lk.segment_id': 'a1', 'lk.transcription_final': 'false' }, 'lucy-agent', 150));
  await p.waitForTimeout(220); out.lucyPartial = await caps();
  await p.evaluate(() => window.__json('lucy.reply', { status: 'completed', channel: 'voice', turn: 1, fixture_id: 9001, text: 'Ashford rate higher on Power.', saved: true }));
  await p.waitForTimeout(400); out.heldWhileSpeaking = await p.evaluate(() => window.__delivered.length);
  out.lucyDone = await caps();
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', mode: 'talk', turn: 1, playback: 'done' }));
  await p.waitForTimeout(200);
  out.afterPlayback = { delivered: await p.evaluate(() => window.__delivered.map(d => [d.turn, d.text])), caps: await caps() };
  // ---- 3. an interrupted answer: only what was heard stays, marked; the reply is drawn once
  await p.evaluate(() => window.__emit('lk.transcription', ['Why Newcastle?'], { 'lk.segment_id': 'u2', 'lk.transcription_final': 'true' }, 'owner-identity'));
  await p.evaluate(() => window.__json('lucy.voice', { state: 'speaking', mode: 'talk' }));
  await p.evaluate(() => window.__emit('lk.transcription', ["Newcastle's press ", 'has dropped'], { 'lk.segment_id': 'a2', 'lk.transcription_final': 'false' }, 'lucy-agent', 50));
  await p.waitForTimeout(200);
  await p.evaluate(() => window.__json('lucy.reply', { status: 'completed', channel: 'voice', turn: 2, fixture_id: 9001, text: "Newcastle's press has dropped off since the break. Their midfield is stretched.", saved: true }));
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', mode: 'talk', turn: 2, playback: 'interrupted' }));
  await p.waitForTimeout(300);
  out.interrupted = { delivered: await p.evaluate(() => window.__delivered.length), caps: await caps() };
  // ---- 4. a superseded reply is not held (nothing of it will be played)
  await p.evaluate(() => window.__json('lucy.reply', { status: 'failed', reason: 'superseded', superseded: true, channel: 'voice', turn: 3, text: 'You moved on.' }));
  await p.waitForTimeout(100); out.superseded = await p.evaluate(() => window.__delivered.length);
  // ---- 5. a refusal with nothing spoken is released once Lucy is quiet
  await p.evaluate(() => window.__json('lucy.reply', { status: 'refused', reason: 'runaway_guard', channel: 'voice', turn: 4, resume_at: '2026-12-20T12:05:00+00:00', text: "That's a lot of messages in a few minutes." }));
  await p.waitForTimeout(2300); out.quietRelease = await p.evaluate(() => window.__delivered.length);
  // ---- 6. the frequency notice with the resume time in local time
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', mode: 'talk', notice: "That's a lot of messages in a few minutes, so Lucy is pausing briefly.", resume_at: '2026-12-20T12:05:00+00:00', reason: 'runaway_guard' }));
  await p.waitForTimeout(100);
  out.notice = await p.locator('.lucy-page [data-lucy-talk-notice]').first().innerText();
  // ---- 7. only this room's agent and this browser may caption
  await p.evaluate(() => window.__emit('lk.transcription', ['injected'], { 'lk.segment_id': 'x1', 'lk.transcription_final': 'true' }, 'someone-else'));
  await p.evaluate(() => window.__emit('lk.transcription', ['no segment'], {}, 'lucy-agent'));
  await p.waitForTimeout(100); out.foreign = (await caps()).some(c => c.text.includes('injected') || c.text.includes('no segment'));
  // ---- 8. match changes: ordered, loading is "pending", a refusal is shown
  const before = await p.evaluate(() => window.__rpc.filter(x => x[0] === 'lucy.context').length);
  await p.evaluate(() => window.__emit('lk.transcription', ['Brookvale look ', 'stronger at home'], { 'lk.segment_id': 'a5', 'lk.transcription_final': 'false' }, 'lucy-agent', 20));
  await p.waitForTimeout(150);
  out.capsBeforeChange = await caps();
  await p.evaluate(() => document.getElementById('chip').setAttribute('data-lucy-fixture', '9002'));
  await p.waitForTimeout(400);
  await p.evaluate(() => { document.body.dataset.lucyLoading = '1'; });
  await p.waitForTimeout(400);
  await p.evaluate(() => { document.body.dataset.lucyLoading = '0'; });
  await p.waitForTimeout(400);
  out.capsAfterChange = await caps();
  out.ctxChanges = await p.evaluate((n) => window.__rpc.filter(x => x[0] === 'lucy.context').slice(n).map(x => x[1]), before);
  await p.evaluate(() => { window.__ctxReply = { ok: false, state: 'invalid', fixture_id: null, seq: 99, reason: 'invalid' }; document.getElementById('chip').setAttribute('data-lucy-fixture', '9003'); });
  await p.waitForTimeout(400);
  out.ctxRefused = await p.locator('.lucy-page [data-lucy-talk-notice]').first().innerText();
  await p.evaluate(() => { window.__ctxReply = null; });
  // ---- 9. renewal confirms the selected match again
  await p.waitForFunction(() => window.__rpc.some(x => x[0] === 'lucy.renew'), null, { timeout: 20000 });
  await p.waitForTimeout(300);
  const names = await p.evaluate(() => window.__rpc.map(x => x[0]));
  out.renewThenContext = names.lastIndexOf('lucy.context') > names.indexOf('lucy.renew');
  // ---- 10. End Talk: captions gone; nothing afterwards; nothing stored or logged
  await btn('end').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'off', null, { timeout: 20000 });
  out.afterEnd = await caps();
  await p.evaluate(() => window.__emit('lk.transcription', ['late words'], { 'lk.segment_id': 'u9', 'lk.transcription_final': 'true' }, 'owner-identity'));
  await p.waitForTimeout(100); out.lateAfterEnd = await caps();
  out.storage = [storageBefore, await p.evaluate(() => [Object.keys(localStorage), Object.keys(sessionStorage)])];
  out.storedText = await p.evaluate(() => JSON.stringify([Object.values(localStorage), Object.values(sessionStorage)]));
  out.logs = logs; out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_live_captions_and_selected_match(env, monkeypatch):  # noqa: F811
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
    monkeypatch.setattr(web, "SESSION_TTL_S", 100)  # renewal falls due after about 10 s
    monkeypatch.setattr(web, "livekit_token", lambda *a, **k: "lk-token-placeholder")
    svc = live_service(store, principal=voice_owner)
    app = create_app(data, lucy=svc)

    @app.server.get("/test/approve")
    def _approve():
        vp.APPROVED = dataclasses.replace(vp.TEST_FIXTURE, source="offline browser test")
        return "ok"

    srv, base = _serve(app)
    try:
        r = _node(CAPTIONS, f"const BASE = '{base}';")
    finally:
        srv.shutdown()
    assert r["errors"] == []
    # C1: the match is sent first and acknowledged before Talk listens
    assert r["start"][0] == ["lucy.context", {"kind": "match", "seq": 1, "fixture_id": 9001}]
    assert [m for m, _ in r["start"]] == ["lucy.context", "lucy.set_mode"]
    # C4: the owner's words, one caption, replaced in place, provisional until final
    # (K5: the live words are chat bubbles in the conversation; the speaker is named for
    # screen readers)
    assert r["interim1"] == [{"cls": "lucy-msg owner lucy-live lucy-caption lucy-caption-you provisional",
                              "text": "You, being heard: What do"}]  # fmt: skip
    assert r["interim2"] == [{"cls": "lucy-msg owner lucy-live lucy-caption lucy-caption-you provisional",
                              "text": "You, being heard: What do Power and"}]  # fmt: skip
    assert r["final1"] == [{"cls": "lucy-msg owner lucy-live lucy-caption lucy-caption-you",
                            "text": "You, being heard: What do Power and Tempo say?"}]  # fmt: skip
    assert r["staleIgnored"] == r["final1"]  # a late interim never reopens a final caption
    # Lucy's words appear progressively, in step with her (stand-in) voice
    lucy = [c for c in r["lucyPartial"] if "lucy-caption-lucy" in c["cls"]]
    assert lucy and lucy[0]["text"] in (
        "Lucy, speaking: Ashford ",
        "Lucy, speaking: Ashford rate higher ",
    )
    # the final reply is held while she is still speaking, then drawn once; no duplicates
    assert r["heldWhileSpeaking"] == 0
    assert any(c["text"] == "Lucy, speaking: Ashford rate higher on Power." for c in r["lucyDone"])
    assert r["afterPlayback"]["delivered"] == [[1, "Ashford rate higher on Power."]]
    assert r["afterPlayback"]["caps"] == []  # the conversation now shows the exchange
    # interrupted: the reply is drawn once; K5: its live bubble then goes too (the saved
    # reply shows the heard part with the unspoken rest collapsed: never shown twice)
    caps = r["interrupted"]["caps"]
    assert r["interrupted"]["delivered"] == 2
    assert not any("lucy-caption-lucy" in c["cls"] for c in caps)
    assert not any("midfield" in c["text"] for c in caps)  # never the unspoken remainder
    assert r["superseded"] == 3  # not held: nothing of it will be played
    assert r["quietRelease"] == 4  # held briefly, released when nothing was spoken
    assert r["notice"].startswith("That's a lot of messages in a few minutes, so Lucy is "
                                  "pausing briefly. She can carry on from ")  # fmt: skip
    assert r["foreign"] is False
    # a new match: the previous match's captions go (its answer stays saved to it)
    assert any("lucy-caption-lucy" in c["cls"] for c in r["capsBeforeChange"])
    assert r["capsAfterChange"] == []
    # C1: match changes are sent in order; loading is "pending"; a refusal is shown
    assert r["ctxChanges"][:3] == [{"kind": "match", "seq": 2, "fixture_id": 9002},
                                   {"kind": "pending", "seq": 3},
                                   {"kind": "match", "seq": 4, "fixture_id": 9002}]  # fmt: skip
    assert r["ctxRefused"].startswith("Lucy couldn't confirm which match is selected")
    assert r["renewThenContext"] is True
    # ephemeral: gone at End, nothing after it, nothing stored, nothing logged
    assert r["afterEnd"] == [] and r["lateAfterEnd"] == []
    assert r["storage"][0] == r["storage"][1]
    for words in ("Power and Tempo", "Newcastle's press", "Ashford rate"):
        assert words not in r["storedText"]
        assert not any(words in line for line in r["logs"])
