"""CP9.8 K5 in a real browser (offline): one conversation for Chat and Talk, the orb's
truthful states, the paused state with Resume, reduced motion, accessibility and the
supported widths.

The real app (Talk switched on) serves the real Talk client; the stand-in LiveKit room of
the C4 caption test records RPCs and plays LiveKit's transcription streams, Lucy's replies
and the worker's states. A saved spoken exchange (interrupted) is seeded in the
conversation. No LiveKit server, microphone, provider or paid call. Screenshots (for the
report) are written when ``DISKI9_SHOTS`` names a directory.
"""

from __future__ import annotations

import dataclasses
import json
import os

from diski9.lucy import web
from diski9.lucy.engine import SPOKEN_MARK, heard_mark
from diski9.lucy.sessions import Turn
from diski9.research_providers import voice_pricing as vp
from tests import demo_store as D

from .test_cp96d_lucy_ui import _node, _serve
from .test_cp96s1_context import env  # noqa: F401 - fixture
from .test_cp96s1_session_boundary import LK_KEY, LK_SECRET, SECRET, live_service
from .test_cp98l1_captions_browser import CAPTIONS, voice_owner

HARNESS = CAPTIONS.split("const p = await ctx.newPage();")[0].replace(
    "const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });",
    "const ctx = await b.newContext({ viewport: { width: W, height: 900 }, "
    "reducedMotion: RM ? 'reduce' : 'no-preference' });",
)

FLOW = (
    HARNESS
    + r"""
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
  out.layout = await p.evaluate(() => {
    const t = document.querySelector('.lucy-page .lucy-transcript');
    const live = document.querySelector('.lucy-page .lucy-live-bubbles');
    return { liveAfterTranscript: !!live && t.nextElementSibling === live,
             liveInConvo: !!live && !!live.closest('.lucy-convo'),
             liveAria: live ? live.getAttribute('aria-live') : null,
             captionsInTalkPanel: document.querySelectorAll('.lucy-talk [data-lucy-captions]').length,
             orbs: [...document.querySelectorAll('.lucy-page [data-lucy-orb]')].map(o => [o.getAttribute('aria-hidden'), o.dataset.state]),
             label: (document.querySelector('[data-lucy-orb-label]') || {}).textContent,
             labelRole: (document.querySelector('[data-lucy-orb-label]') || {getAttribute: () => null}).getAttribute('role'),
             saved: [...t.querySelectorAll('.lucy-msg')].map(m => ({ cls: m.className, text: m.innerText })),
             unspoken: [...t.querySelectorAll('details.lucy-unspoken')].map(d => ({ open: d.open, summary: d.querySelector('summary').innerText })) }; });
  await p.locator('.lucy-page').getByRole('button', { name: 'Talk', exact: true }).click();
  await p.waitForFunction(() => !!window.diski9LucyTalk, null, { timeout: 20000 });
  await p.evaluate(() => { const b = document.createElement('b'); b.id = 'chip'; b.setAttribute('data-lucy-fixture', '9001'); document.body.appendChild(b);
    const orig = window.dash_clientside.set_props;
    window.dash_clientside.set_props = (id, props) => { if (id === 'lucy-live-in') { window.__delivered.push(props.data); return; } return orig(id, props); }; });
  await fetch(BASE + 'test/approve');
  const btn = (k) => p.locator(`.lucy-page [data-lucy-talk="${k}"]`).first();
  const orb = () => p.evaluate(() => [document.querySelector('.lucy-bar-top [data-lucy-orb]').dataset.state,
                                     document.querySelector('[data-lucy-orb-label]').textContent]);
  const live = () => p.evaluate(() => [...document.querySelectorAll('.lucy-live-bubbles .lucy-msg')].map(e => e.className));
  out.names = await p.evaluate(() => [...document.querySelectorAll('.lucy-talk button')].map(b => b.innerText.trim()));
  await btn('start').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'listening', null, { timeout: 20000 });
  const seq = [];
  seq.push(['start', await orb()]);
  await p.evaluate(() => window.__emit('lk.transcription', ['Who wins'], { 'lk.segment_id': 'u1', 'lk.transcription_final': 'false' }, 'owner-identity'));
  await p.waitForTimeout(80); seq.push(['hearing', await orb()]); out.liveOwner = await live();
  await p.evaluate(() => window.__emit('lk.transcription', ['Who wins on Saturday?'], { 'lk.segment_id': 'u1', 'lk.transcription_final': 'true' }, 'owner-identity'));
  await p.waitForTimeout(80); seq.push(['heard', await orb()]);
  for (const [s, d] of [['thinking', 'thinking'], ['checking', 'checking'], ['thinking', 'preparing_voice'], ['speaking', 'speaking']]) {
    await p.evaluate(([s, d]) => window.__json('lucy.voice', { state: s, detail: d, mode: 'talk' }), [s, d]);
    await p.waitForTimeout(60); seq.push([d, await orb()]);
  }
  out.reduced = await p.evaluate(() => getComputedStyle(document.querySelector('.lucy-bar-top [data-lucy-orb] .lucy-orb-core')).animationName);
  await p.evaluate(() => window.__emit('lk.transcription', ['Ashford, narrowly.'], { 'lk.segment_id': 'a1', 'lk.transcription_final': 'false' }, 'lucy-agent', 30));
  await p.waitForTimeout(150); out.liveBoth = await live();
  await p.evaluate(() => window.__json('lucy.reply', { status: 'completed', channel: 'voice', turn: 1, fixture_id: 9001, text: 'Ashford, narrowly.', saved: true }));
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', detail: 'listening', mode: 'talk', turn: 1, playback: 'done' }));
  await p.waitForTimeout(250); out.afterSaved = { live: await live(), delivered: await p.evaluate(() => window.__delivered.length) };
  seq.push(['after', await orb()]);
  // Wait, the paused state and Resume
  out.waitEnabled = await btn('wait').isEnabled(); out.resumeEnabledBefore = await btn('resume').isEnabled();
  await btn('wait').click(); await p.waitForTimeout(80);
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', detail: 'paused_wait', mode: 'talk' }));
  await p.waitForTimeout(80); seq.push(['wait', await orb()]);
  out.pausedWait = await p.evaluate(() => { const b = document.querySelector('[data-lucy-paused]'); return [b.hidden, b.innerText]; });
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', detail: 'paused_stop', mode: 'talk' }));
  await p.waitForTimeout(80); seq.push(['stop', await orb()]);
  out.pausedStop = await p.evaluate(() => { const b = document.querySelector('[data-lucy-paused]'); return [b.hidden, b.innerText]; });
  out.resumeEnabled = await btn('resume').isEnabled(); out.waitEnabledWhilePaused = await btn('wait').isEnabled();
  await btn('resume').click(); await p.waitForTimeout(80);
  await p.evaluate(() => window.__json('lucy.voice', { state: 'speaking', detail: 'speaking', mode: 'talk' }));
  await p.waitForTimeout(80); seq.push(['resumed', await orb()]);
  out.bannerAfterResume = await p.evaluate(() => document.querySelector('[data-lucy-paused]').hidden);
  await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', detail: 'listening', mode: 'talk', turn: 2, playback: 'interrupted' }));
  await p.waitForTimeout(60); seq.push(['interrupted', await orb()]);
  await p.evaluate(() => window.__json('lucy.voice', { state: 'muted', detail: 'muted', mode: 'talk' }));
  await p.waitForTimeout(60); seq.push(['muted', await orb()]);
  out.rpcs = await p.evaluate(() => window.__rpc.map(x => x[0]));
  out.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (SHOT) { await p.evaluate(() => window.__json('lucy.voice', { state: 'listening', detail: 'paused_stop', mode: 'talk' }));
              await p.waitForTimeout(100);
              await p.locator('.lucy-convo').screenshot({ path: SHOT }); }
  await btn('end').click();
  await p.waitForFunction(() => document.querySelector('[data-lucy-talk-state]').dataset.state === 'off', null, { timeout: 20000 });
  seq.push(['end', await orb()]);
  out.seq = seq; out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
)


def _app(env, monkeypatch):  # noqa: F811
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
    monkeypatch.setattr(web, "livekit_token", lambda *a, **k: "lk-token-placeholder")
    svc = live_service(store, principal=voice_owner)
    s = svc.open()  # a saved spoken exchange, interrupted (synthetic), in the conversation
    th = s.thread(None)
    th.add(Turn("owner", "Talk me through Newcastle.", D.NOW, (SPOKEN_MARK,)))
    th.add(Turn("lucy", "Newcastle's press has dropped. Their midfield is stretched.", D.NOW))
    th.add(Turn("notice", "Lucy was interrupted.", D.NOW, (heard_mark(30),)))
    th.add(Turn("owner", "Typed: and Leeds?", D.NOW))
    app = create_app(data, lucy=svc)

    @app.server.get("/test/approve")
    def _approve():
        vp.APPROVED = dataclasses.replace(vp.TEST_FIXTURE, source="offline browser test")
        return "ok"

    return app


def _run(env, monkeypatch, width, reduced=False, shot=""):  # noqa: F811
    app = _app(env, monkeypatch)
    srv, base = _serve(app)
    try:
        return _node(FLOW, f"const BASE = '{base}'; const W = {width}; const RM = "
                           f"{json.dumps(reduced)}; const SHOT = {json.dumps(shot)};\n")  # fmt: skip
    finally:
        srv.shutdown()


def test_one_conversation_truthful_orb_and_paused_resume(env, monkeypatch):  # noqa: F811
    shots = os.environ.get("DISKI9_SHOTS", "")
    r = _run(env, monkeypatch, 1280, shot=os.path.join(shots, "k5_1280.png") if shots else "")
    assert r["errors"] == []
    lay = r["layout"]
    # one conversation: the live words sit directly under the saved transcript, inside it
    assert lay["liveAfterTranscript"] and lay["liveInConvo"] and lay["liveAria"] == "off"
    assert lay["captionsInTalkPanel"] == 0  # the separate caption box is gone
    assert all(a == "true" for a, _ in lay["orbs"])  # decorative; the words carry the state
    assert lay["label"] == "Ready" and lay["labelRole"] == "status"
    # the saved spoken exchange: said, the heard part, the unspoken rest collapsed
    owner_spoken = [m for m in lay["saved"] if "owner" in m["cls"] and "spoken" in m["cls"]]
    assert owner_spoken and "said" in owner_spoken[0]["text"]
    lucy = [m for m in lay["saved"] if m["cls"].startswith("lucy-msg lucy") and
            "Newcastle" in m["text"]][0]  # fmt: skip
    assert lucy["text"].startswith("Newcastle's press has dropped.")
    assert lay["unspoken"] == [{"open": False, "summary": "The rest wasn't spoken - read it here"}]
    typed = [m for m in lay["saved"] if "Typed: and Leeds?" in m["text"]][0]
    assert "spoken" not in typed["cls"]
    # controls: names and states
    # K5 refinement: the compact strip (the Chat | Talk switch above replaces "Continue
    # in Chat"; the paused banner, with Resume, follows the controls row)
    assert r["names"] == ["Start talking", "Mute", "Stop speaking", "Wait", "End Talk", "Resume"]
    assert r["waitEnabled"] and not r["resumeEnabledBefore"]
    assert r["resumeEnabled"] and not r["waitEnabledWhilePaused"]
    assert "lucy.wait" in r["rpcs"] and "lucy.resume" in r["rpcs"]
    assert r["pausedWait"][0] is False and "Press Resume" in r["pausedWait"][1]
    assert r["pausedStop"][0] is False and "Lucy has stopped" in r["pausedStop"][1]
    assert r["bannerAfterResume"] is True
    # live bubbles: dimmed while provisional; replaced once by the saved exchange
    assert r["liveOwner"] == ["lucy-msg owner lucy-live lucy-caption lucy-caption-you provisional"]
    assert any("lucy-caption-lucy" in c for c in r["liveBoth"])
    assert r["afterSaved"]["delivered"] == 1 and r["afterSaved"]["live"] == []
    # the orb follows the authoritative states only
    seq = dict((k, v) for k, v in r["seq"])
    assert seq["start"] == ["listening", "Listening"]
    assert seq["hearing"] == ["recognising", "Hearing you"]
    assert seq["heard"] == ["listening", "Listening"]
    assert seq["thinking"] == ["thinking", "Thinking"]
    assert seq["checking"] == ["checking", "Checking the data"]
    assert seq["preparing_voice"] == ["preparing", "Getting ready to speak"]
    assert seq["speaking"] == ["speaking", "Speaking"]
    assert seq["after"] == ["listening", "Listening"]  # not stuck after the turn
    assert seq["wait"] == ["paused-wait", "Waiting"] and seq["stop"] == ["paused-stop", "Stopped"]
    assert seq["resumed"] == ["speaking", "Speaking"]
    assert seq["interrupted"] == ["interrupted", "Interrupted"]
    assert seq["muted"] == ["muted", "Microphone muted"]
    assert seq["end"] == ["idle", "Ready"]
    assert r["reduced"] != "none"  # animated without the reduced-motion preference
    assert r["overflow"] <= 0


def test_reduced_motion_stops_the_animation_and_narrow_widths_fit(env, monkeypatch):  # noqa: F811
    shots = os.environ.get("DISKI9_SHOTS", "")
    for width in (390, 768):
        r = _run(env, monkeypatch, width, reduced=True,
                 shot=os.path.join(shots, f"k5_{width}.png") if shots else "")  # fmt: skip
        assert r["errors"] == [] and r["reduced"] == "none", width
        assert r["overflow"] <= 0, width
        assert dict(r["seq"])["speaking"] == ["speaking", "Speaking"]  # words still change
