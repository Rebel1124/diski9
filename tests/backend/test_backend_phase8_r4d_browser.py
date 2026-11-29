"""Phase 8 R4-D in a real browser (record §15.37): the Credit Recovery tracker in the
portfolio sidebar at 390, 768 and 1280 px on a representative rolling round (the approved
window), for a complete portfolio held in the tab: Market by default, then Diski 9 and
Your View, each equal to the Portfolio Analyser's figure on the same page; the neutral
state after removing a pick; no page-level overflow. Guest; no provider request.
Screenshots only when ``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from rolling_helpers import keys_excluding
from test_backend_phase8_r4ab_browser import _browser_ready, stack  # noqa: F401
from test_backend_phase8_r4c_brand_browser import representative_round

from diski9.backend.services import rounds as rsvc

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

SCRIPT = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = { errors: [], widths: {} };
  const sizes = { 390: 844, 768: 1024, 1280: 900 };
  for (const w of [1280, 768, 390]) {
    const ctx = await b.newContext({ viewport: { width: w, height: sizes[w] }, deviceScaleFactor: 2 });
    await ctx.addInitScript(s => { if (!sessionStorage.getItem('ch-session')) {
      sessionStorage.setItem('ch-session', JSON.stringify(s));
      sessionStorage.setItem('ch-session-timestamp', String(Date.now())); } }, STATE);
    const p = await ctx.newPage(); p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    await p.goto(BASE); await p.waitForSelector('#ch-recovery'); await p.waitForTimeout(1500);
    const read = async () => ({
      value: await p.locator('#ch-recovery .ch-rec-value').innerText(),
      text: await p.locator('#ch-recovery').innerText(),
      fill: await p.evaluate(() => { const r = document.querySelector('#ch-recovery .ch-rec-ring');
        return r ? r.style.getPropertyValue('--p') : null; }) });
    const analyser = async () => {
      await p.locator('label:has-text("Portfolio analysis")').click(); await p.waitForTimeout(1500);
      const t = await p.locator(`[id='{"i":0,"t":"analysis-view"}']`).innerText();
      await p.locator('label:has-text("Choose matches")').click(); await p.waitForTimeout(800);
      return t; };
    const shot = async (name) => { if (!SHOTS) return;
      await p.evaluate(() => { if (document.getElementById('synthetic-label')) return;
        const b = document.createElement('div'); b.id = 'synthetic-label';
        b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
        b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
        document.body.appendChild(b); });
      await p.locator('#ch-recovery').scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
      await p.screenshot({ path: `${SHOTS}/r4d_${name}_${w}.png` }); };
    const r = {};
    r.market = await read(); r.marketAnalyser = await analyser(); await shot('market');
    for (const [name, label] of [['model', 'Diski 9'], ['personal', 'Your View']]) {
      await p.locator(`.ch-source label:has-text("${label}")`).click(); await p.waitForTimeout(1500);
      r[name] = await read(); r[name + 'Analyser'] = await analyser();
    }
    await shot('your_view');
    await p.locator('.ch-source label:has-text("Market")').click(); await p.waitForTimeout(800);
    await p.locator('.ch-tracker .ch-x').first().click(); await p.waitForTimeout(1500);
    r.pending = await read(); await shot('incomplete');
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    r.ring = await p.evaluate(() => { const g = document.querySelector('#ch-recovery .ch-rec-gauge').getBoundingClientRect();
      return [Math.round(g.width), Math.round(g.height)]; });
    // the value fits inside the ring's hole (58 px)
    await p.locator('.ch-source label:has-text("Market")').click();
    r.fits = await p.evaluate(() => { const v = document.querySelector('#ch-recovery .ch-rec-value');
      const range = document.createRange(); range.selectNodeContents(v);
      return range.getBoundingClientRect().width <= 56; });
    out.widths[w] = r; await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_recovery_tracker_in_the_browser_at_three_widths(stack):  # noqa: F811
    engine, op, backend, base = stack["engine"], stack["op"], stack["backend"], stack["base"]
    view = representative_round(engine, op)
    backend.round_id = view.id
    snap = rsvc.current_snapshot(engine, view.id)
    keys = [f"{k['fixture_id']}|{k['market']}|{k['outcome']}" for k in keys_excluding(snap)]
    state = {"selections": keys, "fp": snap.fingerprint, "round_id": snap.round_id, "meta": {},
             "stage": "build", "mode": None}  # fmt: skip
    head = (f"const BASE = {json.dumps(base)}; const STATE = {json.dumps(state)}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    res = subprocess.run(["node", "-e", head + SCRIPT], capture_output=True, text=True,
                         timeout=300, cwd=ROOT)  # fmt: skip
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["errors"] == [], out["errors"]
    for w, r in out["widths"].items():
        assert r["market"]["value"].endswith("%") and "Market estimate" in r["market"]["text"]
        assert r["market"]["value"] in r["marketAnalyser"], (w, r["market"])
        assert "Your View estimate" in r["personal"]["text"], (w, r["personal"])
        assert r["personal"]["value"] in r["personalAnalyser"], (w, r["personal"])
        model = r["model"]
        if model["value"] == "—":  # a pick without an independent Diski 9 estimate
            assert "Diski 9 estimate unavailable" in model["text"], (w, model)
        else:
            assert "Diski 9 estimate" in model["text"] and model["value"] in r["modelAnalyser"]
        assert r["pending"]["value"] == "—" and not r["pending"]["fill"], (w, r["pending"])
        assert "complete, valid portfolio" in r["pending"]["text"], (w, r["pending"])
        assert r["ring"] == [76, 76] and r["fits"] and r["overflow"] == 0, (w, r)
