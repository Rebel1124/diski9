"""CP9.6 Stage 1: match-context binding and browser error recovery.

* Service level: every accepted change of match starts a new context generation (so
  A -> B -> A is not the old A), a late, older request changes nothing, and a turn drawn
  for an earlier context is refused before any reservation.
* Browser (real page, offline demo service, slowed match loading): rapid and
  out-of-order switching ends on the last match chosen, on screen and on the server; a
  suggestion chip or a research confirmation left over from before a switch does nothing;
  the confirmation names the match.
* Browser (live mode, the real ``lucy_live.js``): the real ``POST /lucy/session`` with a
  ``UUID`` principal, a stand-in LiveKit room that hands the message to the real worker
  bridge, and the failures the owner saw (an HTML 500, a 503, a refusal) shown as plain
  messages with the typed message kept; a reply about another match is never shown as an
  answer about this one.

No provider call anywhere: scripted models, in-memory ledgers, no LiveKit server.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import time

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy import web
from diski9.lucy.demo import build_demo_service, demo_owner, demo_runtime, ticking
from diski9.lucy.model import ModelStep, ScriptedModel
from diski9.lucy.research import ResearchDesk
from diski9.lucy.service import StaleContext
from diski9.lucy.sessions import SessionStore
from diski9.lucy.worker import TextBridge, TextHandler
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D
from .test_cp96d_lucy_ui import _node, _serve
from .test_cp96s1_session_boundary import LK_KEY, LK_SECRET, OWNER_TEXT, SECRET, uuid_owner


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    path = tmp_path_factory.mktemp("lucy_s1c") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def _ledger(svc, owner=None):
    o = TrustedOwner(owner or demo_owner().user_id, established_by="server_session")
    return list(svc.runtime.repo_for(o).ledger)


# ------------------------------------------------------------------ service level
def test_each_switch_is_a_new_generation_and_late_requests_change_nothing(env):
    _, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    s, _ = svc.set_context(None, D.MAIN, seq=10)
    a1 = svc.binding(s)
    svc.set_context(None, D.OTHER, seq=20)
    s, _ = svc.set_context(None, D.MAIN, seq=30)  # A -> B -> A
    a2 = svc.binding(s)
    assert a1["f"] == a2["f"] == D.MAIN and a1["g"] != a2["g"]
    assert svc.is_current(a2) and not svc.is_current(a1)  # the first A is not current
    with pytest.raises(StaleContext):  # the B request arriving late changes nothing
        svc.set_context(None, D.OTHER, seq=20)
    assert svc.open().active == D.MAIN and svc.is_current(a2)
    for bad in (None, {}, {"f": D.MAIN}, {"f": D.MAIN, "g": True}, {"f": D.OTHER, "g": a2["g"]}):
        assert not svc.is_current(bad)


def test_a_turn_drawn_for_an_earlier_context_is_refused_before_any_reservation(env):
    _, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    s, _ = svc.set_context(None, D.MAIN, seq=1)
    stale = svc.binding(s)
    svc.set_context(None, D.OTHER, seq=2)
    before = _ledger(svc)
    _, res = svc.send(None, "Who is the favourite?", bound=stale)
    assert res.status == "refused" and res.reason == "context_changed"
    assert _ledger(svc) == before  # nothing reserved, nothing charged
    assert svc.open().thread(D.OTHER).turns == []  # nothing written to the other match
    _, ok = svc.send(None, "Who is the favourite?", bound=svc.binding())
    assert ok.status == "completed"


# ------------------------------------------------------------------ browser: switching
SWITCHING = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  const pick = async (label) => { await p.locator('.lucy-pick').click();
                                  await p.getByRole('option', { name: label }).click(); };
  const ctxText = () => p.locator('.lucy-page .lucy-ctx').innerText();
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
  // A -> B -> A, each chosen while the previous match is still loading (A is slow)
  await pick(A); await p.waitForTimeout(150);
  await pick(B); await p.waitForTimeout(150);
  await pick(A);
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await p.waitForTimeout(2500);  // any late response has arrived by now
  out.aba = { ctx: await ctxText(), pick: await p.locator('.lucy-pick').innerText() };
  // B (slow) then A (fast) immediately: the screen ends on A, never back on B
  await pick(B); await pick(A);
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await p.waitForTimeout(2500);
  out.fastSlow = { ctx: await ctxText() };
  // while a match is loading, the composer and chips wait (nothing is sent), then return.
  // Uses the slow match (A) and waits on the loading state itself, not on elapsed time.
  const loading = () => p.evaluate(() => document.body.dataset.lucyLoading);
  // CP9.6 enhancement J: the composer stays usable (a press of Send explains the hold);
  // Send itself is marked aria-disabled while the match loads
  const blocked = () => p.evaluate(() => ({
    composer: getComputedStyle(document.querySelector('.lucy-page .lucy-composer')).pointerEvents,
    send: document.querySelector('.lucy-page .lucy-send').getAttribute('aria-disabled'),
    chips: getComputedStyle(document.querySelector('.lucy-page .lucy-chips')).pointerEvents }));
  const owned = () => p.locator('.lucy-page .lucy-msg.owner').count();
  await pick(B);
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Glenmoor v Carrow'), null, { timeout: 20000 });
  const ownedBefore = await owned();
  await pick(A);
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '1', null, { timeout: 5000 });
  out.guard = { during: await blocked() };
  // a chip pressed programmatically while loading (bypassing the pointer block) sends nothing
  await p.evaluate(() => document.querySelector('.lucy-page .lucy-chip').click());
  out.guard.stillLoading = await loading();
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Brookvale v Ashford'), null, { timeout: 20000 });
  out.guard.after = await blocked();
  out.guard.ownedDelta = (await owned()) - ownedBefore;
  // back to B for the stale-chip check below
  await pick(B);
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Glenmoor v Carrow'), null, { timeout: 20000 });
  // a chip drawn for B, after another tab moved the conversation to A: refused, no reply
  const other = await ctx.newPage();
  await other.goto(BASE + 'lucy'); await other.waitForSelector('.lucy-page .lucy-pick');
  await other.locator('.lucy-pick').click(); await other.getByRole('option', { name: A }).click();
  await other.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await other.waitForTimeout(800);
  await p.locator('.lucy-page .lucy-chip').first().click();
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('match changed'), null, { timeout: 15000 });
  out.staleChip = await p.locator('.lucy-page .lucy-transcript').innerText();
  // a research confirmation opened for A, then the other tab switches to B: Start does nothing
  await p.reload(); await p.waitForSelector('.lucy-page .lucy-research');
  await p.locator('.lucy-research button', { hasText: 'Analyse Match' }).click();
  await p.waitForSelector('.lucy-r-confirm');
  out.confirm = await p.locator('.lucy-r-confirm').innerText();
  await other.locator('.lucy-pick').click(); await other.getByRole('option', { name: B }).click();
  await other.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await other.waitForTimeout(800);
  await p.locator('.lucy-r-go').click();
  await p.waitForFunction(() => document.querySelector('.lucy-research').innerText.includes('match changed'), null, { timeout: 15000 });
  out.staleStart = await p.locator('.lucy-research').innerText();
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_switching_is_ordered_and_stale_actions_do_nothing(env):
    data, store = env
    from diski9.app import create_app

    svc = build_demo_service(store, lambda: D.NOW)
    real = svc.set_context

    def slowed(session_id, fixture_id, **kw):  # A (MAIN) loads slowly, B quickly
        time.sleep(1.2 if int(fixture_id) == D.MAIN else 0.1)
        return real(session_id, fixture_id, **kw)

    svc.set_context = slowed
    srv, base = _serve(create_app(data, lucy=svc))
    try:
        head = (f"const BASE = '{base}'; const A = 'Brookvale v Ashford · Premier League'; "
                "const B = 'Glenmoor v Carrow · Premier League';")  # fmt: skip
        r = _node(SWITCHING, head)
    finally:
        srv.shutdown()
    assert r["errors"] == []
    assert "Brookvale v Ashford" in r["aba"]["ctx"] and "Brookvale" in r["aba"]["pick"]
    assert "Brookvale v Ashford" in r["fastSlow"]["ctx"]
    g = r["guard"]
    assert g["during"] == {"composer": "auto", "send": "true", "chips": "none"}
    assert g["stillLoading"] == "1"
    assert g["after"] == {"composer": "auto", "send": None, "chips": "auto"}
    assert g["ownedDelta"] == 0
    assert "match changed" in r["staleChip"]
    assert "Start a new investigation of Brookvale v Ashford?" in r["confirm"]
    assert "match changed" in r["staleStart"]
    # nothing was started for either match, and no paid turn was taken
    assert svc.research_progress(D.MAIN) is None and svc.research_progress(D.OTHER) is None
    assert not [x for x in _ledger(svc) if x["units"].get("kind") == "reservation"]


# ------------------------------------------------------------------ browser: live client
LIVE = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
  // a stand-in LiveKit room: "sendText" goes to the real worker bridge on the test server
  await ctx.route('**/lucy/static/livekit-client.umd.js', r => r.fulfill({ contentType: 'text/javascript', body: `
    window.LivekitClient = { RoomEvent: { ParticipantConnected: 'pc', Disconnected: 'dc' },
      Room: class { constructor() { this.remoteParticipants = new Map([['lucy', {}]]); this.state = 'new'; this.h = {};
        const room = this;
        this.localParticipant = { sendText: (body, opt) => fetch('/test/worker', { method: 'POST',
          headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ payload: body }) })
          .then(r => r.text()).then(t => setTimeout(() => room.h['lucy.reply']({ readAll: () => Promise.resolve(t) }), 0)) }; }
        registerTextStreamHandler(topic, f) { this.h[topic] = f; }
        on() {}
        disconnect() { this.state = 'disconnected'; window.__lkDisconnects = (window.__lkDisconnects || 0) + 1; }
        connect(url, token) { this.state = 'connected'; return Promise.resolve(); } } };` }));
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  const input = () => p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first();
  const transcript = () => p.locator('.lucy-page .lucy-transcript').innerText();
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
  await p.locator('.lucy-pick').click(); await p.getByRole('option', { name: A }).click();
  await p.waitForFunction(() => document.body.dataset.lucyLoading === '0', null, { timeout: 20000 });
  await p.waitForFunction(() => !!window.diski9LucyLive);
  const send = async (text) => { await input().fill(text); await p.locator('.lucy-page .lucy-send').click(); };
  // 1. the session endpoint fails with an HTML page: plain message, message kept, no raw JSON error
  await fetch(BASE + 'test/mode?m=html500');
  await send('Who is the favourite?');
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes("couldn't start"), null, { timeout: 20000 });
  out.html500 = { transcript: await transcript(), kept: await input().inputValue() };
  // 2. Lucy unavailable (503 JSON)
  await fetch(BASE + 'test/mode?m=unavailable');
  await p.locator('.lucy-page .lucy-send').click();
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('unavailable at the moment'), null, { timeout: 20000 });
  out.unavailable = { kept: await input().inputValue() };
  // 3. the real endpoint: a typed message and a suggestion chip reach the worker and come back
  await fetch(BASE + 'test/mode?m=real');
  await p.locator('.lucy-page .lucy-send').click();
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('Worker reply 1'), null, { timeout: 20000 });
  out.typed = { transcript: await transcript(), cleared: await input().inputValue() };
  // 4. S3 correction: the room's signed handoff has lapsed (about ten minutes); the worker
  // refuses before any turn. The owner is told, the message is kept, the room is dropped
  await fetch(BASE + 'test/mode?m=expired');
  await send('And the draw?');
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('timed out'), null, { timeout: 20000 });
  out.expired = { transcript: await transcript(), kept: await input().inputValue(),
                  disconnects: await p.evaluate(() => window.__lkDisconnects || 0) };
  // 5. sending again prepares a fresh session and reaches the worker (one send, no retry)
  await fetch(BASE + 'test/mode?m=real');
  await p.locator('.lucy-page .lucy-send').click();
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('Worker reply 2'), null, { timeout: 20000 });
  out.again = { transcript: await transcript(), cleared: await input().inputValue() };
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_live_client_recovers_and_reaches_the_worker(env, monkeypatch):
    data, store = env
    from flask import Response, request

    from diski9.app import create_app

    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.invalid")
    monkeypatch.setenv("LIVEKIT_API_KEY", LK_KEY)
    monkeypatch.setenv("LIVEKIT_API_SECRET", LK_SECRET)
    minted = []

    def token(user_id, metadata):  # the real package where installed; recorded either way
        minted.append(metadata)
        try:
            from livekit import api  # noqa: F401
        except Exception:  # noqa: BLE001
            return "lk-token-placeholder"
        return real_token(user_id, metadata)

    real_token = web.livekit_token
    monkeypatch.setattr(web, "livekit_token", token)
    svc = dataclasses.replace(build_demo_service(store, lambda: D.NOW, principal=uuid_owner),
                              demo=False)  # fmt: skip
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    steps = [ModelStep(text=f"Worker reply {i}", usage={"openai_input": 9, "openai_output": 6})
             for i in range(1, 6)]  # fmt: skip
    handler = TextHandler(rt, ScriptedModel(steps), store, desk=ResearchDesk(rt),
                          sessions=SessionStore(clock, history=svc.sessions.history))  # fmt: skip
    app = create_app(data, lucy=svc)
    mode = {"m": "real"}
    server = app.server

    @server.get("/test/mode")
    def _mode():
        mode["m"] = request.args["m"]
        return "ok"

    @server.before_request
    def _fail_session():
        if request.path == "/lucy/session" and mode["m"] == "html500":
            return Response("<!doctype html><title>500</title>", 500, mimetype="text/html")
        if request.path == "/lucy/session" and mode["m"] == "unavailable":
            return Response(json.dumps({"status": "unavailable"}), 503,
                            mimetype="application/json")  # fmt: skip
        return None

    @server.post("/test/worker")
    def _worker():
        payload = request.get_json()["payload"]
        sent = []

        async def send(text, topic):
            sent.append(text)

        meta = minted[-1]
        if mode["m"] == "expired":  # the same handoff, signed eleven minutes ago
            m = web.verify_metadata(meta)
            meta = web.signed_metadata(m["u"], m["s"], m["a"], now=time.time() - 660)
        asyncio.run(TextBridge(handler, meta, send).on_message(OWNER_TEXT, payload))
        return Response(sent[-1], mimetype="application/json")

    srv, base = _serve(app)
    try:
        r = _node(LIVE, f"const BASE = '{base}'; const A = 'Brookvale v Ashford · Premier League';")
    finally:
        srv.shutdown()
    assert r["errors"] == []
    t = r["html500"]["transcript"]
    assert "Nothing was sent and nothing was charged" in t
    assert "Unexpected token" not in t and "doctype" not in t.lower()
    assert r["html500"]["kept"] == "Who is the favourite?"  # the typed message is kept
    assert r["unavailable"]["kept"] == "Who is the favourite?"
    assert "Worker reply 1" in r["typed"]["transcript"] and r["typed"]["cleared"] == ""
    e = r["expired"]
    assert "timed out" in e["transcript"] and "nothing was charged" in e["transcript"]
    assert e["kept"] == "And the draw?" and e["disconnects"] == 1  # kept; room dropped
    # the next send reaches the worker through a fresh session; the refused message used
    # no model step (the reply is the second one, not the third)
    assert (
        "Worker reply 2" in r["again"]["transcript"]
        and "Worker reply 3" not in r["again"]["transcript"]
    )
    assert r["again"]["cleared"] == ""
    assert len(minted) == 2  # the first session, then one fresh one after the expiry
    assert web.verify_metadata(minted[0])["u"] == OWNER_TEXT


def test_live_client_source_never_parses_html_and_echoes_request_ids():
    from pathlib import Path

    js = (Path(web.STATIC_DIR) / "lucy_live.js").read_text()
    assert 'indexOf("application/json")' in js and "rid" in js
    # no automatic retry anywhere in the client
    assert "retry" not in js.lower().replace("never retries", "")


def test_worker_echoes_the_request_id_and_ignores_malformed_ones(env, monkeypatch):
    _, store = env
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    h = TextHandler(rt, ScriptedModel([ModelStep(text="ok", usage={})] * 3), store,
                    sessions=SessionStore(clock))  # fmt: skip
    meta = web.signed_metadata(OWNER_TEXT, "sid", "lucy")
    sent = []

    async def send(text, topic):
        sent.append(json.loads(text))

    b = TextBridge(h, meta, send)
    asyncio.run(b.on_message(OWNER_TEXT, json.dumps({"text": "hi", "rid": "abc-1"})))
    asyncio.run(b.on_message(OWNER_TEXT, json.dumps({"text": "hi", "rid": "<script>"})))
    asyncio.run(b.on_message("intruder", json.dumps({"text": "hi", "rid": "abc-2"})))
    assert [m.get("rid") for m in sent] == ["abc-1", None, "abc-2"]
    assert sent[2]["status"] == "refused"


# ------------------------------------------------------------------ odds time (shared)
def test_odds_header_shows_the_observation_time_not_the_snapshot_load_time():
    """Match Lab and Lucy's Match Reference share this header (owner decision D2): it must
    show when Diski 9 last saw the prices (the card's "seen by Diski 9"), not when the
    page's data snapshot was loaded."""
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from diski9.app import lab
    from diski9.app.data import MARKET_OF

    seen = datetime(2026, 12, 11, 15, 32, tzinfo=UTC)  # 17:32 SAST, the real observation
    loaded = datetime(2026, 12, 11, 18, 35, tzinfo=UTC)  # 20:35 SAST, the page load
    market = next(iter(MARKET_OF))
    consensus = SimpleNamespace(latest_observation=seen, provider_updated_at=None)
    ov = SimpleNamespace(markets={MARKET_OF[market]: SimpleNamespace(snapshot_at=loaded,
                                                                     consensus=consensus)})  # fmt: skip
    assert lab._observed(ov, market) == seen
    ov.markets[MARKET_OF[market]].consensus = None
    assert lab._observed(ov, market) is None  # no prices: "No current bookmaker prices"
