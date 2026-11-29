"""Phase 8 R4-C in a real browser on real PostgreSQL (record §15.34): a signed-in
participant (fake auth provider; no provider request) in a rolling-entry round, at 390,
768 and 1280 px, in one browser tab per width while new editions are published:

1. the builder: the rolling status line (no round code, nothing "frozen"), per-fixture
   cutoff labels and a "Closed" match;
2. edition 2 (one selected price changed, one selected match no longer offered): every
   selection kept, the change listed, the held selection under "Needs attention";
3. edition 3 (the match is offered again): the draft is complete again; Review & Submit
   shows each position's basis and no replace/withdraw;
4. edition 4 (a reviewed price changes) and Submit: refused with the match named, the
   review shown again; Submit again: confirmed;
(The Match Lab's rolling context is covered without a browser in
``test_backend_phase8_r4c.py``: these synthetic fixtures have no football-store analysis.)

Python publishes the editions while the tabs stay open (a file handshake), so the
browser's own draft state meets each new edition exactly as a participant's would.
Screenshots are written only when ``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from auth_helpers import FakeProvider, make_settings
from rolling_helpers import bump, keys_excluding, now_of, publish_rolling, reprice
from svc_helpers import principal
from test_backend_phase8_cp3a5 import SwitchableBackend, _football
from test_backend_phase8_r4ab_browser import _browser_ready

from diski9.backend.services import drafts, editions, entries
from diski9.backend.services import rounds as rsvc

ROOT = Path(__file__).resolve().parents[2]
SAST = ZoneInfo("Africa/Johannesburg")
PASSWORD = "correct horse battery 42"

pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

SCRIPT = r"""
const { chromium } = require('playwright');
const fs = require('fs');
const wait = async (name) => { console.log('READY ' + name);
  while (!fs.existsSync(FLAGS + '/' + name)) await new Promise(r => setTimeout(r, 200)); };
(async () => {
  const b = await chromium.launch(); const out = { errors: [], steps: {} };
  const sizes = { 390: 844, 768: 1024, 1280: 900 };
  const label = async (p) => p.evaluate(() => {
    if (document.getElementById('synthetic-label')) return;
    const b = document.createElement('div'); b.id = 'synthetic-label';
    b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
    b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
    document.body.appendChild(b); });
  const shot = async (p, name, w) => { if (!SHOTS) return; await label(p);
    await p.screenshot({ path: `${SHOTS}/r4c_${name}_${w}.png` }); };
  const ready = async (p) => { await p.waitForSelector('#ch-root .ch-builder, #ch-root h2');
    await p.waitForTimeout(1500); };
  // sign in once (fake provider), finish set-up, share the cookies
  const ctx0 = await b.newContext(); const p0 = await ctx0.newPage();
  await p0.goto(BASE + 'auth/sign-in'); await p0.fill('#email', EMAIL);
  await p0.fill('#password', PASSWORD); await p0.click('button[type=submit]');
  await p0.waitForURL(/welcome/); await p0.fill('#username', USERNAME);
  await p0.check('input[name=age_confirmed]'); await p0.check('input[name=accept_terms]');
  await p0.click('button[type=submit]');
  await p0.waitForURL(u => !/\/account\/welcome|\/auth\/sign-in/.test(String(u)),
                      { timeout: 15000 }).catch(async e => {
    throw new Error('set-up stuck at ' + p0.url() + ': ' + (await p0.locator('body').innerText()).slice(0, 400)); });
  const state = await ctx0.storageState();
  await wait('signed_in');
  const pages = {};
  for (const w of [1280, 768, 390]) {
    const ctx = await b.newContext({ viewport: { width: w, height: sizes[w] },
                                     deviceScaleFactor: 2, storageState: state });
    const p = await ctx.newPage(); p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    await p.goto(BASE); await ready(p); pages[w] = p;
    const r = {};
    r.strip = await p.locator('.ch-rolling-strip').innerText();
    r.frozenNote = await p.locator('.ch-frozen-note:not(.ch-rolling-note)').count();
    r.cutoffs = await p.locator('.ch-cutoff').count();
    r.closed = await p.locator('.ch-fx-closed').count();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    // R4-C refinement: league, kickoff and cutoff each on one line; on phones the cutoff
    // takes its own line below the league and kickoff
    r.meta = await p.evaluate(() => {
      const m = document.querySelector('.ch-fx-meta .ch-cutoff').parentElement;
      const [lg, ko, co] = [...m.children].map(e => e.getBoundingClientRect());
      const line = parseFloat(getComputedStyle(m.children[1]).lineHeight) || 20;
      return { oneLine: [lg, ko, co].every(r => r.height < line * 1.5),
               sameRow: Math.abs(lg.top - ko.top) < 4, cutoffBelow: co.top > ko.top + 4 };
    });
    await p.locator('.ch-rolling-strip').scrollIntoViewIfNeeded(); await shot(p, 'builder', w);
    const open = p.locator('.ch-cutoff').first();
    await open.scrollIntoViewIfNeeded(); await p.waitForTimeout(300); await shot(p, 'fixture_card', w);
    const cl = p.locator('.ch-fx-closed').first();
    if (await cl.count()) { await cl.scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
      await shot(p, 'closed_match', w); }
    out.steps['builder_' + w] = r;
  }
  await wait('edition2');
  for (const w of [1280, 768, 390]) {
    const p = pages[w]; await p.reload(); await ready(p); const r = {};
    r.selected = await p.locator('#ch-root .ch-tracker, #ch-root').first().innerText();
    r.notes = await p.locator('.ch-ribbon.warn ul li').allInnerTexts();
    r.attention = await p.locator('.ch-attention .ch-attn-item').allInnerTexts();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await p.locator('.ch-ribbon.warn').first().scrollIntoViewIfNeeded(); await shot(p, 'edition_notes', w);
    await p.locator('.ch-attention').scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
    await shot(p, 'needs_attention', w);
    out.steps['edition2_' + w] = r;
  }
  await wait('edition3');
  for (const w of [1280, 768, 390]) {
    const p = pages[w]; await p.reload(); await ready(p); const r = {};
    r.attention = await p.locator('.ch-attention').count();
    await p.click(`[id='{"i":"stepper","t":"nav","to":"review"}']`);
    await p.waitForSelector('.ch-basis'); await p.waitForTimeout(800);
    r.basis = await p.locator('.ch-basis').allInnerTexts();
    r.heading = await p.locator('#ch-root .ch-row-between').first().innerText();
    r.submit = await p.locator(`[id='{"i":0,"t":"submit"}']`).innerText();
    r.submitEnabled = await p.locator(`[id='{"i":0,"t":"submit"}']`).isEnabled();
    r.withdraw = await p.locator('#ch-root button:has-text("Withdraw")').count();
    r.text = await p.locator('#ch-root').innerText();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await shot(p, 'review', w);
    await p.locator('.ch-basis').first().scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
    await shot(p, 'review_basis', w);
    out.steps['review_' + w] = r;
  }
  await wait('edition4');
  { const p = pages[1280]; const r = {};
    await p.click(`[id='{"i":0,"t":"submit"}']`);
    await p.waitForSelector('.ch-flash.warn'); await p.waitForTimeout(1500);
    r.refused = await p.locator('.ch-flash.warn').first().innerText();
    await p.locator('.ch-flash.warn').first().scrollIntoViewIfNeeded(); await shot(p, 'review_changed', 1280);
    await p.click(`[id='{"i":0,"t":"submit"}']`);
    await p.waitForSelector('.ch-modal-title'); await p.waitForTimeout(800);
    r.modal = await p.locator('.ch-modal').innerText(); await shot(p, 'confirmed', 1280);
    out.steps.submit = r; }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.fixture
def stack(engine, tmp_path, monkeypatch):
    from werkzeug.serving import make_server

    from diski9.app import ScreenerData, create_app
    from diski9.app import app as appmod
    from diski9.backend.auth.web import AuthRuntime
    from tests.test_app import _free_port

    op = principal(engine, role="operator")
    backend = SwitchableBackend(engine, None)
    backend.ttl = 0.5  # editions published by the test are seen promptly
    monkeypatch.setattr(appmod, "competition_backend", lambda auth: backend)
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=20)
    data = ScreenerData(_football(tmp_path, base), ttl_seconds=0)
    provider = FakeProvider()
    app = create_app(data, auth=AuthRuntime.create(engine, make_settings(), provider))
    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {"base": f"http://127.0.0.1:{port}/", "engine": engine, "op": op,
               "backend": backend, "provider": provider, "flags": tmp_path}  # fmt: skip
    finally:
        server.shutdown()


def _user_id(engine, username):
    import sqlalchemy as sa

    from diski9.backend.db import transaction
    from diski9.backend.db.schema import profiles

    with transaction(engine) as conn:
        return conn.execute(sa.select(profiles.c.user_id).where(
            sa.func.lower(profiles.c.username) == username.lower())).scalar_one()  # fmt: skip


def test_rolling_participant_journey_at_three_widths(stack):
    engine, op, backend = stack["engine"], stack["op"], stack["backend"]
    loc = now_of(engine).astimezone(SAST)
    close = (loc + timedelta(days=(6 - loc.weekday()) % 7)).replace(hour=14, minute=0, second=0,
                                                                   microsecond=0)  # fmt: skip
    if close - loc < timedelta(hours=3):
        close += timedelta(days=7)
    # the first match kicks off in 10 minutes: past its 15-minute cutoff from the start
    view, snap, _ = publish_rolling(engine, op, seed=4601, close_in=close - now_of(engine),
                                    first_kickoff_in=timedelta(minutes=10))  # fmt: skip
    backend.round_id = view.id
    first = min(snap.fixtures, key=lambda f: f.kickoff).fixture_id
    keys = keys_excluding(snap, exclude={first})
    email, username = f"r4c-{os.getpid()}@example.com", f"rfour{os.getpid() % 100000}"
    stack["provider"].add_user(email, PASSWORD)
    flags = stack["flags"]
    head = (f"const BASE = {json.dumps(stack['base'])}; const FLAGS = {json.dumps(str(flags))}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))}; "
            f"const EMAIL = {json.dumps(email)}; const PASSWORD = {json.dumps(PASSWORD)}; "
            f"const USERNAME = {json.dumps(username)};\n")  # fmt: skip
    proc = subprocess.Popen(["node", "-e", head + SCRIPT], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, cwd=ROOT)  # fmt: skip

    def until(name):
        for line in proc.stdout:
            if line.strip() == f"READY {name}":
                return
            if line.startswith("{"):
                raise AssertionError("journey ended early: " + line)
        raise AssertionError(proc.stderr.read())

    def go(name):
        time.sleep(1.0)  # past the backend cache
        (flags / name).write_text("go")

    def edition(**kw):
        return editions.publish_edition(
            engine, rsvc.SYSTEM, view.id, reprice(snap, now_of(engine), **kw), source="development"
        )

    until("signed_in")
    p = principal(engine, user_id=_user_id(engine, username))
    drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    go("signed_in")

    def stable(i):  # a selected outcome whose bumped price stays in its bucket
        o = snap.outcome((keys[i]["fixture_id"], keys[i]["market"], keys[i]["outcome"]))
        cfg = snap.config
        return o if cfg.classify(o.market_probability) == cfg.classify(
            bump(o.market_probability)) else None  # fmt: skip

    movers = [o for i in range(1, 9) if (o := stable(i)) is not None]
    assert len(movers) >= 2
    until("edition2")
    changed = movers[0]
    edition(drop={keys[0]["fixture_id"]}, changes={changed.key: bump(changed.market_probability)})
    go("edition2")
    until("edition3")
    edition(changes={changed.key: bump(changed.market_probability)})  # offered again
    go("edition3")
    until("edition4")
    moved = movers[1]
    edition(changes={changed.key: bump(changed.market_probability),
                     moved.key: bump(moved.market_probability)})  # fmt: skip
    go("edition4")
    stdout, stderr = proc.communicate(timeout=300)
    assert proc.returncode == 0, stderr
    out = json.loads(stdout.strip().splitlines()[-1])
    assert out["errors"] == [], out["errors"]
    s = out["steps"]
    home_of = snap.fixture(keys[0]["fixture_id"]).home
    for w in ("1280", "768", "390"):
        b = s["builder_" + w]
        assert view.code not in b["strip"] and "Frozen" not in b["strip"], b
        assert "Prices updated" in b["strip"] and "Closes" in b["strip"], b
        assert b["frozenNote"] == 0 and b["cutoffs"] > 0 and b["closed"] >= 1, b
        m = b["meta"]
        assert m["oneLine"] and m["sameRow"] and m["cutoffBelow"] is (w == "390"), (w, m)
        e = s["edition2_" + w]
        assert len(e["notes"]) == 2 and any("price updated" in n for n in e["notes"]), e
        assert any("temporarily unavailable" in n for n in e["notes"]), e
        assert len(e["attention"]) == 1 and home_of in e["attention"][0], e
        r = s["review_" + w]
        assert r["attention"] == 0 and len(r["basis"]) == 9, r
        assert all(
            x.split()[0] in ("Diski", "Market", "Market-implied", "Your") for x in r["basis"]
        )
        assert r["submit"].strip() == "Submit final portfolio" and r["submitEnabled"], r
        assert r["withdraw"] == 0 and view.code not in r["text"] and "Closes" in r["heading"], r
        for step in ("builder_", "edition2_", "review_"):
            assert s[step + w]["overflow"] == 0, (step, w, s[step + w])
    sub = s["submit"]
    assert "Affected:" in sub["refused"] and snap.fixture(moved.fixture_id).home in sub["refused"]
    assert "You're in!" in sub["modal"] and view.code not in sub["modal"], sub
    e = entries.get_entry(engine, p, view.id)
    assert e.state == "confirmed" and e.current is not None
