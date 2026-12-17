"""CP9.8 K5 refinements in a real browser (offline): the compact conversation-first Talk
layout (vertical usability at 390, 768 and 1280 px, one animated status orb, the composer
usable while Talk is on), recognition that will not finish, disconnection and obsolete
rooms, and truthful failure presentation.

The real app (Talk switched on) serves the real Talk and Chat clients; the stand-in
LiveKit room of the C4 caption test, extended to fire room events and record typed
messages, plays LiveKit's transcription streams and the worker's states and replies. No
LiveKit server, microphone, provider or paid call. Screenshots (for the report) are
written when ``DISKI9_SHOTS`` names a directory.
"""

from __future__ import annotations

import os

from .test_cp96d_lucy_ui import _node, _serve
from .test_cp96s1_context import env  # noqa: F401 - fixture
from .test_cp98k5_browser import HARNESS, _app

ROOM = (
    HARNESS.replace(
        "on() {}",
        "on(e, f) { this.ev = this.ev || {}; (this.ev[e] = this.ev[e] || []).push(f); } "
        "fire(e) { ((this.ev || {})[e] || []).forEach(f => f()); }",
    )
    .replace(
        "setMicrophoneEnabled: () => Promise.resolve(), sendText: () => Promise.resolve() };",
        "setMicrophoneEnabled: (on) => { window.__mic.push(!!on); return Promise.resolve(); }, "
        "sendText: (t, o) => { window.__sent.push([o && o.topic, JSON.parse(t)]); "
        "return window.__sendFail ? Promise.reject(new Error('send')) : Promise.resolve(); } };",
    )
    .replace(
        "window.__rpc = []; window.__delivered = [];",
        "window.__rpc = []; window.__delivered = []; window.__sent = []; window.__mic = []; "
        "window.__sendFail = false;",
    )
)
assert "fire(e)" in ROOM and "__sent.push" in ROOM

FLOW = (
    ROOM
    + r"""
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
  const metrics = () => p.evaluate(() => {
    const q = (s) => document.querySelector(s);
    const box = (s) => { const e = q(s); if (!e) { return null; } const r = e.getBoundingClientRect();
      return { h: Math.round(r.height), top: Math.round(r.top), bottom: Math.round(r.bottom),
               shown: getComputedStyle(e).display !== 'none' && r.height > 0 }; };
    const orbs = [...document.querySelectorAll('.lucy-convo [data-lucy-orb]')].filter(o => o.getBoundingClientRect().height > 0);
    return { convo: box('.lucy-convo'), transcript: box('.lucy-page .lucy-transcript'), talk: box('.lucy-page .lucy-talk'),
             composer: box('.lucy-page .lucy-composer'), paused: box('.lucy-page [data-lucy-paused]'),
             note: box('.lucy-page .lucy-talk-note'), orbsInConvo: orbs.length,
             orbSize: orbs.map(o => Math.round(o.getBoundingClientRect().width)),
             animated: orbs.filter(o => getComputedStyle(o.querySelector('.lucy-orb-core')).animationName !== 'none').length,
             viewport: window.innerHeight, overflow: document.documentElement.scrollWidth - window.innerWidth }; });
  out.chat = await metrics();
  await p.locator('.lucy-page').getByRole('button', { name: 'Talk', exact: true }).click();
  await p.waitForFunction(() => !!window.diski9LucyTalk, null, { timeout: 20000 });
  await p.evaluate(() => { const b = document.createElement('b'); b.id = 'chip'; b.setAttribute('data-lucy-fixture', '9001'); document.body.appendChild(b);
    const orig = window.dash_clientside.set_props;
    window.dash_clientside.set_props = (id, props) => { if (id === 'lucy-live-in') { window.__delivered.push(props.data);
      if (!(props.data && props.data.rid)) { return; } } return orig(id, props); }; });  // typed replies reach the page
  await fetch(BASE + 'test/approve');
  out.talkOff = await metrics();  // before Talk starts: the privacy note in full
  out.storageBefore = await p.evaluate(() => [Object.keys(localStorage).sort(), Object.keys(sessionStorage).sort()]);
  const btn = (k) => p.locator(`.lucy-page [data-lucy-talk="${k}"]`).first();
  const orb = () => p.evaluate(() => [document.querySelector('.lucy-bar-top [data-lucy-orb]').dataset.state,
                                     document.querySelector('[data-lucy-orb-label]').textContent]);
  const live = () => p.evaluate(() => [...document.querySelectorAll('.lucy-live-bubbles .lucy-msg')].map(e => [e.className, e.innerText.replace(/\s+/g, ' ').trim()]));
  const enabled = () => p.evaluate(() => Object.fromEntries([...document.querySelectorAll('.lucy-page [data-lucy-talk]')].map(b => [b.dataset.lucyTalk, !b.disabled])));
  const stateLine = () => p.evaluate(() => { const e = document.querySelector('[data-lucy-talk-state]'); return [e.dataset.state, e.innerText]; });
  const voice = (o) => p.evaluate((o) => window.__json('lucy.voice', o), o);
  const you = (seg, text, fin) => p.evaluate(([s, t, f]) => window.__emit('lk.transcription', [t], { 'lk.segment_id': s, 'lk.transcription_final': f ? 'true' : 'false' }, 'owner-identity'), [seg, text, fin]);
  await btn('start').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'listening', null, { timeout: 20000 });
  out.talkOn = await metrics();
  // ---- the composer while Talk is on: a typed message goes through the Talk room
  await p.locator('.lucy-page .lucy-composer input').fill('Typed while talking');
  await p.locator('.lucy-page .lucy-send').click();
  await p.waitForFunction(() => window.__sent.length > 0, null, { timeout: 10000 });
  out.typedSent = await p.evaluate(() => window.__sent.map(x => [x[0], x[1].text]));
  out.typedOrb = await orb();
  const rid = await p.evaluate(() => window.__sent[0][1].rid);
  await p.evaluate((rid) => window.__json('lucy.reply', { rid: rid, status: 'completed', text: 'Typed reply.', fixture_id: 9001, saved: true }), rid);
  await p.waitForTimeout(200); out.typedSettled = await orb();
  // ---- recognition that will not finish
  await you('u1', 'Who is', false); await p.waitForTimeout(60);
  out.r1 = { orb: await orb(), live: await live() };
  await you('u2', 'What about Leeds', false); await p.waitForTimeout(60);   // a newer segment
  out.r2 = { orb: await orb(), live: await live() };
  await you('u2', 'What about Leeds?', true); await p.waitForTimeout(60);
  out.r3 = { orb: await orb(), live: await live() };
  await you('u3', 'And then', false); await p.waitForTimeout(60);
  await btn('mute').click(); await p.waitForTimeout(120);                     // microphone off
  out.r4 = { orb: await orb(), live: await live() };
  await btn('mute').click(); await p.waitForTimeout(120);
  await you('u3', 'And then Arsenal', false); await p.waitForTimeout(60);    // more words: live again
  out.r5 = { orb: await orb(), live: await live() };
  await you('u3', 'And then Arsenal?', true); await p.waitForTimeout(60);
  await p.evaluate(() => window.__json('lucy.reply', { status: 'completed', channel: 'voice', turn: 1, fixture_id: 9001, text: 'Leeds next.', saved: true }));
  await voice({ state: 'listening', detail: 'listening', mode: 'talk', turn: 1, playback: 'done' });
  await p.waitForTimeout(300);
  out.r6 = { orb: await orb(), live: await live(), delivered: await p.evaluate(() => window.__delivered.map(d => d.text)) };
  // ---- a turn that fails: truthful words, the orb not stuck
  await voice({ state: 'thinking', detail: 'thinking', mode: 'talk' }); await p.waitForTimeout(60);
  out.f1 = await orb();
  await p.evaluate(() => window.__json('lucy.reply', { status: 'failed', channel: 'voice', fixture_id: 9001, text: 'Lucy could not finish that answer.', stage: 'model' }));
  await voice({ state: 'listening', detail: 'listening', mode: 'talk' }); await p.waitForTimeout(1900);
  out.f2 = { orb: await orb(), delivered: await p.evaluate(() => window.__delivered.slice(-1)[0]) };
  // a refusal that pauses Talk (e.g. the allowance): the words say why
  await voice({ state: 'paused', detail: 'paused', mode: 'talk', reason: 'budget', message: 'Talk has paused: the allowance is used up. Chat still works.' });
  await p.waitForTimeout(80); out.f3 = { orb: await orb(), line: await stateLine() };
  await voice({ state: 'listening', detail: 'listening', mode: 'talk' }); await p.waitForTimeout(60);
  // a typed message that cannot be sent: the orb settles back to Talk's own state
  await p.evaluate(() => { window.__sendFail = true; });
  // (the harness keeps replies from Dash, so the composer stays busy: send directly)
  await p.evaluate(() => window.diski9LucyLive.send('This one fails', 9001).catch(() => null));
  await p.waitForTimeout(200);
  out.f4 = await orb();
  await p.evaluate(() => { window.__sendFail = false; });
  // ---- paused, for the layout and the screenshot
  await voice({ state: 'listening', detail: 'paused_stop', mode: 'talk' }); await p.waitForTimeout(100);
  out.paused = await metrics();
  if (SHOT) { await p.locator('.lucy-convo').screenshot({ path: SHOT }); }
  await voice({ state: 'listening', detail: 'listening', mode: 'talk' }); await p.waitForTimeout(60);
  // ---- disconnection: the current room is lost
  await you('u9', 'Half a thou', false); await p.waitForTimeout(60);
  const rpcsBefore = await p.evaluate(() => window.__rpc.length);
  const first = await p.evaluate(() => { window.__old = window.__room; return true; });
  await p.evaluate(() => window.__old.fire('dc'));
  await p.waitForTimeout(100);
  out.d1 = { orb: await orb(), line: await stateLine(), buttons: await enabled(), live: await live(),
             rpcsAfter: await p.evaluate((n) => window.__rpc.slice(n).map(x => x[0]), rpcsBefore),
             active: await p.evaluate(() => window.diski9LucyTalk.active()) };
  // a late state or words from the lost room change nothing
  await p.evaluate(() => { const r = window.__old; const f = r.h['lucy.voice'];
    f({ info: { attributes: {} }, readAll: async () => JSON.stringify({ state: 'speaking', detail: 'speaking', mode: 'talk' }) }, { identity: 'lucy-agent' }); });
  await you('u10', 'late words', false);
  await p.waitForTimeout(100);
  out.d2 = { orb: await orb(), line: await stateLine(), live: await live() };
  if (SHOT) { await p.locator('.lucy-convo').screenshot({ path: SHOT.replace('.png', '_disconnected.png') }); }
  // start again: a new room; the old room's late disconnect never touches it
  await btn('start').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'listening', null, { timeout: 20000 });
  out.d3 = await orb();
  await p.evaluate(() => window.__old.fire('dc')); await p.waitForTimeout(100);
  out.d4 = { orb: await orb(), active: await p.evaluate(() => window.diski9LucyTalk.active()), line: await stateLine() };
  out.storage = await p.evaluate(() => [Object.keys(localStorage).sort(), Object.keys(sessionStorage).sort()]);
  out.storageText = await p.evaluate(() => JSON.stringify([Object.values(localStorage), Object.values(sessionStorage)]));
  await btn('end').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'off', null, { timeout: 20000 });
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
)


def _run(env, monkeypatch, width, shot=""):  # noqa: F811
    app = _app(env, monkeypatch)
    srv, base = _serve(app)
    try:
        return _node(FLOW, f"const BASE = '{base}'; const W = {width}; const RM = false; "
                           f"const SHOT = {shot!r};\n")  # fmt: skip
    finally:
        srv.shutdown()


def _layout(r, width):
    if os.environ.get("DISKI9_SHOTS"):  # the report's numbers (heights only)
        print("METRICS", width, {k: r[k] for k in ("chat", "talkOn", "paused")})
    on, paused, chat = r["talkOn"], r["paused"], r["chat"]
    # conversation first: the transcript keeps at least its Chat height minus a small strip
    assert on["talk"]["shown"] and on["composer"]["shown"], width  # typing stays possible
    assert on["talk"]["h"] <= (130 if width < 600 else 80), (width, on["talk"])
    assert on["transcript"]["h"] >= 0.75 * chat["transcript"]["h"], (width, on, chat)
    assert on["transcript"]["h"] >= 2 * on["talk"]["h"], (width, on)
    # order: conversation, the Talk strip, the composer
    assert on["transcript"]["bottom"] <= on["talk"]["top"] <= on["composer"]["top"], width
    # one animated status orb in the conversation card (no competing large orb)
    assert on["orbsInConvo"] == 1 and on["animated"] == 1 and on["orbSize"] == [32], (width, on)
    assert chat["orbSize"] == [26], width
    # the privacy note: in full before Talk starts, not repeated once it is on
    assert r["talkOff"]["note"]["shown"] and not on["note"]["shown"], width
    # the paused banner is prominent (shown, inside the strip) and the strip stays compact
    assert paused["paused"]["shown"] and paused["talk"]["h"] <= (
        220 if width < 600 else 150 if width < 1000 else 130
    )
    for m in (chat, on, paused):
        assert m["overflow"] <= 0, (width, m)


def _behaviour(r):
    assert r["errors"] == []
    # typing while Talk is on: the Talk room carries it (one room, one lock)
    assert r["typedSent"] == [["lk.chat", "Typed while talking"]]
    assert r["typedOrb"] == ["thinking", "Thinking"] and r["typedSettled"] == [
        "listening",
        "Listening",
    ]
    # recognition that will not finish
    assert r["r1"]["orb"] == ["recognising", "Hearing you"]
    l2 = r["r2"]["live"]
    assert "incomplete" in l2[0][0] and "not finished" in l2[0][1] and "provisional" not in l2[0][0]
    assert "provisional" in l2[1][0] and r["r2"]["orb"] == ["recognising", "Hearing you"]
    assert r["r3"]["orb"] == ["listening", "Listening"]  # the unfinished one is not "hearing"
    assert "incomplete" in r["r4"]["live"][-1][0] and r["r4"]["orb"] == [
        "muted",
        "Microphone muted",
    ]
    assert "provisional" in r["r5"]["live"][-1][0] and "not finished" not in r["r5"]["live"][-1][1]
    assert r["r5"]["orb"] == ["recognising", "Hearing you"]
    # the saved exchange replaces the finished bubbles and the unfinished one goes (never a
    # message: only the worker's saved reply was delivered)
    assert r["r6"]["live"] == [] and r["r6"]["orb"] == ["listening", "Listening"]
    assert r["r6"]["delivered"][-1] == "Leeds next." and not any(
        d and "Who is" in d for d in r["r6"]["delivered"]
    )
    # failures: truthful words; the orb never stuck in an active state
    assert r["f1"] == ["thinking", "Thinking"]
    assert r["f2"]["orb"] == ["listening", "Listening"]
    assert r["f2"]["delivered"]["status"] == "failed"
    assert r["f3"]["orb"] == ["unavailable", "Talk unavailable"]
    assert r["f3"]["line"] == [
        "paused",
        "Talk has paused: the allowance is used up. Chat still works.",
    ]
    assert r["f4"] == ["listening", "Listening"]
    # disconnection
    d1 = r["d1"]
    assert d1["orb"] == ["disconnected", "Disconnected"] and d1["active"] is False
    assert d1["line"][0] == "off" and "disconnected" in d1["line"][1]
    assert d1["buttons"] == {"start": True, "mute": False, "stop": False, "wait": False,
                             "end": False, "resume": False}  # fmt: skip
    assert d1["live"] == [] and d1["rpcsAfter"] == []  # nothing restarted, no analysis
    assert r["d2"] == {"orb": ["disconnected", "Disconnected"], "line": d1["line"], "live": []}
    assert r["d3"] == ["listening", "Listening"]
    assert r["d4"]["orb"] == ["listening", "Listening"] and r["d4"]["active"] is True
    # nothing of Talk in browser storage (only the page's existing UI preferences)
    assert r["storage"] == r["storageBefore"] and r["storage"][0] == []
    assert not any(w in r["storageText"] for w in ("Who is", "Leeds", "Arsenal", "late words"))


def test_compact_talk_layout_and_lifecycle_refinements_at_1280(env, monkeypatch):  # noqa: F811
    shots = os.environ.get("DISKI9_SHOTS", "")
    r = _run(env, monkeypatch, 1280, os.path.join(shots, "k5r_1280.png") if shots else "")
    _behaviour(r)
    _layout(r, 1280)


def test_compact_talk_layout_at_768_and_390(env, monkeypatch):  # noqa: F811
    shots = os.environ.get("DISKI9_SHOTS", "")
    for width in (768, 390):
        r = _run(env, monkeypatch, width,
                 os.path.join(shots, f"k5r_{width}.png") if shots else "")  # fmt: skip
        _behaviour(r)
        _layout(r, width)
