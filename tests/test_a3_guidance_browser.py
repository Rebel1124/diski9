# ruff: noqa: F811  (pytest fixtures imported from other test modules are used as arguments)
"""Scenario A3, Checkpoint 3: browser checks of the educational popovers and the general
guidance on desktop, tablet and phone, with mouse, keyboard and touch; CP9.6 K: the
Model Signal pill on the Home and Match Lab outcome cards at 1280, 768 and 390 px, and
no high-risk underdog warning anywhere. Set DISKI9_SHOTS=<dir> to save the screenshots.

The Weekly Challenge demonstration round is built under ``a3-432-v1`` (since
Checkpoint 4C also the no-database default; the test-only patch of the demo
constructor keeps that explicit)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import replace

import pytest

from diski9.app.challenge import service as service_mod
from diski9.challenge.config import A3_432_V1

from .test_app import EPL_FIX, _free_port, data, populated  # noqa: F401
from .test_cp96_model_signal import _signal_portfolio
from .test_market_value import valued  # noqa: F401

NODE = shutil.which("node") is not None


def _node_ok() -> bool:
    return (
        NODE
        and not subprocess.run(
            ["node", "-e", "require('playwright')"], capture_output=True
        ).returncode
    )


def _serve(app):
    from werkzeug.serving import make_server

    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.4)
    return server, port


COMMON = r"""
const { chromium, devices } = require('playwright');
const VIEWS = [
  ['desktop', { viewport: { width: 1366, height: 900 } }, 'mouse'],
  ['tablet', { ...devices['iPad Mini'] }, 'keyboard'],
  ['phone', { ...devices['iPhone 13'] }, 'touch'],
];
async function until(p, fn, arg) {
  // wait for the expected state instead of a fixed pause; on timeout the caller's
  // assertion still runs on whatever state the page reached
  try { await p.waitForFunction(fn, arg, { timeout: 15000, polling: 50 }); } catch (e) {}
}
async function shot(p, name) { if (SHOTS) await p.screenshot({ path: `${SHOTS}/${name}.png` }); }
async function openTerm(p, summary, how) {
  // open one popover with the given input method and report its geometry
  await summary.scrollIntoViewIfNeeded();
  if (how === 'mouse') await summary.click();
  else if (how === 'touch') await summary.tap();
  else { await summary.focus(); await p.keyboard.press('Enter'); }
  await summary.evaluate((s) => new Promise((ok) => {
    const t0 = Date.now();
    (function poll() { if (s.parentElement.open || Date.now() - t0 > 15000) ok(); else setTimeout(poll, 50); })();
  }));
  await p.waitForTimeout(150);  // let the positioning script settle
  return await summary.evaluate((s) => {
    const d = s.parentElement, pop = d.querySelector('.info-pop').getBoundingClientRect();
    return { open: d.open, left: pop.left, right: pop.right, top: pop.top, bottom: pop.bottom,
             w: window.innerWidth, h: window.innerHeight, text: d.querySelector('.info-pop').innerText };
  });
}
async function escapeClose(p) {
  await p.keyboard.press('Escape');
  await until(p, () => !document.querySelector('details.term-info[open]'));
  return await p.evaluate(() => ({
    open: document.querySelectorAll('details.term-info[open]').length,
    focusOnIcon: document.activeElement && document.activeElement.tagName === 'SUMMARY',
  }));
}
async function targets(p, scope) {
  // rendered size of every visible educational button in scope, and the smallest
  // gap between two buttons on the same line (negative = overlap)
  return await p.evaluate((scope) => {
    const els = [...document.querySelectorAll(scope + ' details.term-info > summary')]
      .filter((e) => e.offsetParent !== null);
    const rs = els.map((e) => e.getBoundingClientRect());
    let gap = 1e9;
    for (let i = 0; i < rs.length; i++) for (let j = i + 1; j < rs.length; j++) {
      const a = rs[i], b = rs[j];
      if (a.bottom > b.top && b.bottom > a.top) gap = Math.min(gap, Math.max(b.left - a.right, a.left - b.right));
    }
    return { n: rs.length, minW: Math.min(...rs.map((r) => r.width)), minH: Math.min(...rs.map((r) => r.height)),
             maxW: Math.max(...rs.map((r) => r.width)), maxH: Math.max(...rs.map((r) => r.height)), gap };
  }, scope);
}
async function legend(p) {
  // each label + button + colon group renders on one line; the sentence itself may wrap
  return await p.evaluate(() => {
    const el = document.querySelector('.ch-legend');
    const groups = [...el.querySelectorAll('.term-keep')];
    const lh = parseFloat(getComputedStyle(el).lineHeight) || 18;
    return { groups: groups.length, text: groups.map((g) => g.innerText.replace(/\s+/g, '')),
             split: groups.filter((g) => g.getClientRects().length !== 1).length,
             overflow: el.scrollWidth - el.clientWidth, lines: Math.round(el.getBoundingClientRect().height / lh),
             page: document.documentElement.scrollWidth - window.innerWidth };
  });
}
"""

CHALLENGE = r"""
const sel = (o) => `[id='${JSON.stringify(o)}']`;
(async () => {
  const b = await chromium.launch();
  const res = {};
  for (const [name, opts, how] of VIEWS) {
    const ctx = await b.newContext(opts);
    const p = await ctx.newPage();
    const r = { errors: [] };
    p.on('pageerror', e => r.errors.push(e.message));
    const idle = async () => { await p.waitForTimeout(350); await p.waitForLoadState('networkidle'); };
    const press = async (loc) => { if (how === 'touch') await loc.tap(); else await loc.click(); };
    await p.goto(BASE);  // CP3A-2: open the challenge list (Research only OFF)
    await p.locator('.pb-rules .ch-howto > summary').click(); await p.locator('#pb-demo').click();  /* R4: inside How to play */ await p.waitForSelector('#ch-root .ch-page', { state: 'visible' });  // R4: the demonstration round from Home
    await p.waitForSelector('text=Demonstration round.'); await idle();
    await p.locator('.ch-legend').scrollIntoViewIfNeeded();
    await shot(p, `${name}-builder-closed`);
    r.legendTerms = await p.locator('.ch-legend details.term-info').count();
    r.targets = await targets(p, '.ch-legend');
    r.legend = await legend(p);
    if (name === 'phone') {  // narrow-width sweep of the legend
      r.sweep = [];
      for (const w of [320, 340, 360, 375, 390, 414, 430, 480]) {
        await p.setViewportSize({ width: w, height: 844 }); await p.waitForTimeout(120);
        r.sweep.push({ w, ...(await legend(p)) });
      }
      await p.setViewportSize({ width: 390, height: 664 }); await p.waitForTimeout(150);
      await p.locator('.ch-legend').scrollIntoViewIfNeeded();
    }
    r.guidance = await p.locator('.model-guidance').count();
    r.mkt = await openTerm(p, p.locator('.ch-legend details.term-info > summary').first(), how);
    await shot(p, `${name}-builder-popover-open`);
    r.closed = await escapeClose(p);
    // the second term then the first: only one open at a time
    await press(p.locator('.ch-legend details.term-info > summary').nth(1));
    await until(p, () => document.querySelectorAll('.ch-legend details.term-info')[1].open);
    await press(p.locator('.ch-legend details.term-info > summary').nth(0));
    await until(p, () => document.querySelectorAll('.ch-legend details.term-info')[0].open
      && !document.querySelectorAll('.ch-legend details.term-info')[1].open);
    r.oneOpen = await p.locator('details.term-info[open]').count();
    await p.keyboard.press('Escape');
    await until(p, () => !document.querySelector('details.term-info[open]'));
    await press(p.locator('.model-guidance > summary'));
    await until(p, () => document.querySelector('.model-guidance').open);
    r.guidanceText = await p.locator('.model-guidance').innerText();
    await shot(p, `${name}-builder-guidance-open`);
    await press(p.locator('.model-guidance > summary'));
    // select a valid portfolio (it includes outcomes that carry a Model Signal)
    for (let i = 0; i < KEYS.length; i++) {
      await press(p.locator(sel({ k: KEYS[i], t: 'pick' }))); await idle();
      await until(p, (n) => (document.querySelector('.ch-total') || {}).innerText === `${n}/9`, i + 1);
    }
    r.total = await p.locator('.ch-total').innerText();
    // CP9.6 K: the high-risk underdog warning is retired; the tracker shows no signal
    r.riskEls = await p.locator('.ch-risk-tag, .ch-risk-panel').count();
    r.trackerSig = await p.locator('.ch-side .ch-sig').count();
    r.trackerText = await p.locator('.ch-side').first().innerText();
    r.overflowBuilder = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    // final review
    await press(p.locator(sel({ i: 'stepper', t: 'nav', to: 'review' }))); await idle();
    await p.waitForSelector('.ch-table th details.term-info');
    r.reviewRisk = await p.locator('.ch-risk-tag, .ch-risk-panel, .ch-sig').count();
    r.reviewText = await p.locator('#ch-root').innerText();
    r.reviewTerms = await p.locator('.ch-table th details.term-info').count();
    r.reviewTargets = await targets(p, '.ch-table');
    await p.locator('.ch-table').first().scrollIntoViewIfNeeded();
    await shot(p, `${name}-review-closed`);
    r.reviewPop = await openTerm(p, p.locator('.ch-table th details.term-info > summary').first(), how);
    await shot(p, `${name}-review-popover-open`);
    await p.keyboard.press('Escape');
    r.overflowReview = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    res[name] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(res));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""

LAB = r"""
(async () => {
  const b = await chromium.launch();
  const res = {};
  for (const [name, opts, how] of VIEWS) {
    const ctx = await b.newContext(opts);
    const p = await ctx.newPage();
    const r = { errors: [] };
    p.on('pageerror', e => r.errors.push(e.message));
    await p.goto(BASE); await p.waitForSelector('#direction', { timeout: 20000 });
    await p.waitForTimeout(800);
    r.rankTerms = await p.locator('label details.term-info').count();
    await shot(p, `${name}-screener-closed`);
    r.rank = await openTerm(p, p.locator('label details.term-info > summary').first(), how);
    await shot(p, `${name}-screener-popover-open`);
    r.rankClosed = await escapeClose(p);
    r.rankTargets = await targets(p, 'label');  // CP3A-3: measured on the research list
    const row = p.locator('table.results tr.row').first();
    // wait for the list itself (table on wider screens, cards on phones): isVisible() does
    // not wait, and under load the check could run before the table had rendered
    await p.waitForFunction(() => [...document.querySelectorAll('table.results tr.row, .fx-card')]
      .some(e => e.offsetParent !== null), null, { timeout: 20000 });
    if (await row.isVisible()) await row.click(); else await p.locator('.fx-card').first().click();
    // CP9.6-B/C: the market comparison is the Decide stage; its five glossary popovers
    // sit in the help line under the table (no popovers inside the narrow table)
    await p.waitForSelector('.lab-tabs', { timeout: 20000 });
    await p.locator('.lab-tab.t-decide').click();
    await p.waitForSelector('#lab-compare table', { state: 'visible', timeout: 20000 });
    await p.waitForTimeout(500);
    r.labTerms = await p.locator('#lab-compare .decide-help details.term-info').count();
    r.labTableTerms = await p.locator('#lab-compare th details.term-info').count();
    r.labTargets = await targets(p, '#lab-compare .decide-help');
    r.labHeads = await p.$$eval('#lab-compare th', (ths) => ths.map((t) => t.innerText.replace(/\s+/g, ' ').trim()));
    r.compareScroll = await p.evaluate(() => {
      const el = document.querySelector('#lab-compare .scroll-x');
      return el.scrollWidth - el.clientWidth; });
    r.labGuidance = await p.locator('.model-guidance').count();
    await p.locator('#lab-compare').scrollIntoViewIfNeeded();
    await shot(p, `${name}-matchlab-closed`);
    const terms = p.locator('#lab-compare .decide-help details.term-info > summary');
    r.labPops = [];
    for (let i = 0; i < 5; i++) {
      r.labPops.push(await openTerm(p, terms.nth(i), how));
      if (i === 2) await shot(p, `${name}-matchlab-odds-popover-open`);  // Odds
      if (i === 4) await shot(p, `${name}-matchlab-popover-open`);  // EV
      await p.keyboard.press('Escape'); await p.waitForTimeout(100);
    }
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    res[name] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(res));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


# CP9.6 K: the Model Signal pill on the Home and Match Lab outcome cards
SIGNAL = r"""
const { chromium } = require('playwright');
const SVIEWS = [
  ['1280', { viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2, hasTouch: true }],
  ['768', { viewport: { width: 768, height: 1024 }, deviceScaleFactor: 2, hasTouch: true }],
  ['390', { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true }],
];
const btnSel = (t) => `[id='${JSON.stringify({ k: KEY, t })}']`;
async function shot(p, name) { if (SHOTS) await p.screenshot({ path: `${SHOTS}/${name}.png` }); }
async function geometry(p, scope) {
  // every visible pill against every text element of the outcome cards and the
  // fixture header (name, odds, numbers, bucket tag, market label): no overlap
  return await p.evaluate((scope) => {
    const root = document.querySelector(scope);
    const hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
    const vis = (e) => e.offsetParent !== null;
    const pills = [...root.querySelectorAll('details.ch-sig > summary')].filter(vis);
    const texts = [...root.querySelectorAll('.ch-out-name, .ch-odds, .ch-out-nums > span, .ch-tag-s, ' +
      '.ch-mkt, .ch-lab-link, .ch-fx-teams, .ch-fx-meta')].filter(vis);
    const out = { pills: pills.length, overlaps: [], minW: 1e9, minH: 1e9, outside: 0, target: 0, inView: 0 };
    for (const s of pills) {
      const r = s.getBoundingClientRect();
      out.minW = Math.min(out.minW, r.width); out.minH = Math.min(out.minH, r.height);
      if (r.left < 0 || r.right > window.innerWidth) out.outside++;
      for (const t of texts) {
        if (hit(r, t.getBoundingClientRect())) out.overlaps.push(t.className + ': ' + t.innerText);
      }
      for (const q of pills) if (q !== s && hit(r, q.getBoundingClientRect())) out.overlaps.push('pill');
      // the 24 px touch target extends upwards, away from the card text
      if (r.top < 8 || r.bottom > window.innerHeight) continue;  // checked where on screen
      out.inView++;
      const top = document.elementFromPoint((r.left + r.right) / 2, r.bottom - 23);
      if (top && top.closest('summary') === s) out.target++;
    }
    return out;
  }, scope);
}
async function state(p, scope) {
  return await p.evaluate((scope) => JSON.stringify({
    cards: [...document.querySelectorAll(scope + ' .ch-out')].map((b) => b.id + '=' + b.className + (b.disabled ? ':d' : '')),
    total: [...document.querySelectorAll('.ch-total, .ch-strip-total')].map((e) => e.innerText),
  }), scope);
}
async function act(p, pill, how) {
  if (how === 'mouse') await pill.click();
  else if (how === 'touch') await pill.tap();
  else { await pill.focus(); await p.keyboard.press(how === 'space' ? 'Space' : 'Enter'); }
  await p.waitForTimeout(450);  // an (unwanted) selection callback would have run by now
}
async function popBox(pill) {
  return await pill.evaluate((s) => {
    const d = s.parentElement, pop = d.querySelector('.info-pop'), r = pop.getBoundingClientRect();
    return { open: d.open, left: r.left, right: r.right, top: r.top, bottom: r.bottom,
             w: window.innerWidth, h: window.innerHeight, text: pop.innerText };
  });
}
async function methods(p, pill, scope, name, where) {
  const out = {};
  for (const how of ['mouse', 'keyboard', 'space', 'touch']) {
    await pill.scrollIntoViewIfNeeded();
    const before = await state(p, scope);
    await act(p, pill, how);
    const box = await popBox(pill);
    const mid = await state(p, scope);
    if (how === 'mouse') await shot(p, `${where}-${name}-open`);
    if (how === 'mouse' || how === 'touch') await act(p, pill, how);
    else { await p.keyboard.press('Escape'); await p.waitForTimeout(450); }
    const after = await state(p, scope);
    out[how] = { box, closed: !(await pill.evaluate((s) => s.parentElement.open)),
                 same: before === mid && mid === after,
                 focus: await p.evaluate(() => (document.activeElement || {}).tagName) };
  }
  return out;
}
(async () => {
  const b = await chromium.launch();
  const res = {};
  for (const [name, opts] of SVIEWS) {
    const ctx = await b.newContext(opts);
    const p = await ctx.newPage();
    const r = { errors: [] };
    p.on('pageerror', e => r.errors.push(e.message));
    const idle = async () => { await p.waitForTimeout(350); await p.waitForLoadState('networkidle'); };
    await p.goto(BASE);  // the open competitive round's builder on Home
    await p.waitForSelector(btnSel('pick'), { state: 'visible', timeout: 20000 }); await idle();
    const fx = p.locator('.ch-fx').filter({ has: p.locator(btnSel('pick')) }).first();
    const sigs = async (el) => await el.evaluate((e) => [...e.querySelectorAll('.ch-sig-wrap')].map(
      (w) => JSON.parse(w.querySelector('.ch-out').id).k + '=' + w.querySelector('details').className));
    r.homeSigs = await sigs(fx);
    r.homeAll = await p.locator('#ch-root .ch-sig-wrap').count();
    await fx.scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -60));
    await shot(p, `home-${name}-closed`);
    r.home = await geometry(p, '#ch-root');
    const pill = p.locator(`.ch-sig-wrap:has(${btnSel('pick')}) details.ch-sig > summary`);
    r.homeMethods = await methods(p, pill, '#ch-root', name, 'home');
    // on a selected card: opening and closing the explanation keeps the selection
    await p.locator(btnSel('pick')).click(); await idle();
    await p.waitForFunction((s) => document.querySelector(s).classList.contains('is-selected'), btnSel('pick'));
    r.selectedMethods = await methods(p, pill, '#ch-root', name, 'selected');
    r.stillSelected = await p.locator(btnSel('pick')).evaluate((e) => e.classList.contains('is-selected'));
    // a tap outside closes an open pill, without selecting anything
    const before = await state(p, '#ch-root');
    await pill.click(); await p.waitForTimeout(200);
    await fx.locator('.ch-fx-teams').click(); await p.waitForTimeout(450);
    r.outsideClosed = !(await pill.evaluate((s) => s.parentElement.open));
    r.outsideSame = before === (await state(p, '#ch-root'));
    r.selectedSig = await p.locator(`.ch-sig-wrap:has(${btnSel('pick')})`).count();
    await p.locator(btnSel('pick')).click(); await idle();  // deselect again
    r.overflowHome = await p.evaluate(() => document.scrollingElement.scrollWidth - window.innerWidth);
    // the same match in the Match Lab (Decide stage)
    await fx.locator('.ch-lab-link').click();
    await p.waitForURL(/lab/);
    await p.locator('.lab-tab.t-decide').click();
    await p.waitForSelector(`#lab-challenge ${btnSel('labpick')}`, { state: 'visible', timeout: 20000 });
    await idle();
    r.labSigs = await sigs(p.locator('#lab-challenge'));
    await p.locator('#lab-challenge .ch-mkts').scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -40));
    await shot(p, `lab-${name}-closed`);
    r.lab = await geometry(p, '#lab-challenge');
    const lpill = p.locator(`.ch-sig-wrap:has(${btnSel('labpick')}) details.ch-sig > summary`);
    r.labMethods = await methods(p, lpill, '#lab-challenge', name, 'lab');
    r.overflowLab = await p.evaluate(() => document.scrollingElement.scrollWidth - window.innerWidth);
    res[name] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(res));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _inside(pop) -> bool:
    return (
        pop["open"]
        and pop["left"] >= 0
        and pop["right"] <= pop["w"]
        and pop["top"] >= 0
        and (pop["bottom"] <= pop["h"])
    )


MIN_TARGET = 24  # CSS px, WCAG 2.2 target size (minimum)


def _target_ok(t: dict, n: int, where: str) -> None:
    """Every educational button renders at least 24 x 24 CSS px and no two overlap."""
    assert t["n"] == n, (where, t)
    assert t["minW"] >= MIN_TARGET and t["minH"] >= MIN_TARGET, (where, t)
    assert t["gap"] >= 0, (where, t)


def _run(script: str) -> dict:
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=420)
    assert res.returncode == 0, res.stderr[-3000:]
    out = json.loads(res.stdout.strip().splitlines()[-1])
    if os.environ.get("DISKI9_MEASURE"):  # optional: append the raw measurements
        with open(os.environ["DISKI9_MEASURE"], "a") as fh:
            fh.write(json.dumps(out) + "\n")
    return out


@pytest.mark.skipif(not NODE, reason="node not available")
def test_browser_challenge_guidance_terms_and_no_underdog_warning(data, monkeypatch):
    if not _node_ok():
        pytest.skip("playwright for node not available")
    from diski9.app import create_app
    from diski9.app.challenge.service import ChallengeService

    monkeypatch.setattr(service_mod, "DEFAULT_CONFIG", A3_432_V1)  # demo round only (test)

    snap = ChallengeService(data).demo()
    assert snap.config is A3_432_V1
    keys = _signal_portfolio(snap, {f.fixture_id for f in snap.fixtures[:10]})
    server, port = _serve(create_app(data))
    shots = os.environ.get("DISKI9_SHOTS", "")
    try:
        head = (
            f"const BASE = 'http://127.0.0.1:{port}/'; const SHOTS = {json.dumps(shots)};\n"
            f"const KEYS = {json.dumps(keys)};\n"
        )
        out = _run(head + COMMON + CHALLENGE)
    finally:
        server.shutdown()
    for name in ("desktop", "tablet", "phone"):
        r = out[name]
        assert r["errors"] == [], (name, r["errors"])
        assert r["legendTerms"] == 2 and r["guidance"] == 1, name
        _target_ok(r["targets"], 2, name)
        _target_ok(r["reviewTargets"], 2, name)
        lg = r["legend"]
        assert lg["groups"] == 2 and lg["text"] == ["Mkti:", "D9i:"], (name, lg)
        assert lg["split"] == 0 and lg["overflow"] <= 0 and lg["page"] <= 0, (name, lg)
        assert _inside(r["mkt"]), (name, r["mkt"])  # never clipped, mouse/keyboard/touch
        assert "Market Probability" in r["mkt"]["text"]
        assert r["closed"] == {"open": 0, "focusOnIcon": True}, name  # Escape returns focus
        assert r["oneOpen"] == 1, name
        assert "explore the Match Lab" in r["guidanceText"]
        assert r["total"] == "9/9", name
        assert r["riskEls"] == 0 and r["trackerSig"] == 0 and r["reviewRisk"] == 0, name
        for t in (r["trackerText"], r["reviewText"]):
            assert not re.search(r"high[- ]risk|underdog|Model Signal", t, re.I), name
        assert r["reviewTerms"] == 2, name
        assert _inside(r["reviewPop"]), (name, r["reviewPop"])
        assert r["overflowBuilder"] <= 0 and r["overflowReview"] <= 0, name
    phone = out["phone"]
    assert len(phone["sweep"]) == 8
    for lg in phone["sweep"]:  # label, button and colon stay together; the text wraps
        assert lg["split"] == 0 and lg["overflow"] <= 0 and lg["page"] <= 0, lg
    assert min(lg["lines"] for lg in phone["sweep"]) >= 2  # wraps naturally on phones


@pytest.mark.skipif(not NODE, reason="node not available")
def test_browser_screener_and_match_lab_terms(valued):
    if not _node_ok():
        pytest.skip("playwright for node not available")
    from diski9.app import create_app

    server, port = _serve(create_app(valued))
    shots = os.environ.get("DISKI9_SHOTS", "")
    try:
        head = f"const BASE = 'http://127.0.0.1:{port}/'; const SHOTS = {json.dumps(shots)};\n"
        out = _run(head + COMMON + LAB)
    finally:
        server.shutdown()
    for name in ("desktop", "tablet", "phone"):
        r = out[name]
        assert r["errors"] == [], (name, r["errors"])
        assert r["rankTerms"] == 1, name
        assert (
            _inside(r["rank"])
            and "Edge" in r["rank"]["text"]
            and "Expected Value" in r["rank"]["text"]
        ), (name, r["rank"])
        assert r["rankClosed"]["open"] == 0, name
        # one popover per concept (Model, Market, Odds, Edge, EV); the guidance dropdown
        # was removed with the explainers (Training Ground links instead)
        assert r["labTerms"] == 5 and r["labTableTerms"] == 0 and r["labGuidance"] == 0, name
        assert r["labHeads"] == ["Outcome · odds", "Model", "Market", "Edge", "EV"], name
        _target_ok(r["labTargets"], 5, name)
        _target_ok(r["rankTargets"], 1, name)
        assert r["compareScroll"] <= 0, (name, r["compareScroll"])  # every column visible
        for pop in r["labPops"]:
            assert _inside(pop), (name, pop)  # inside the scrolling table, still on screen
        assert r["overflow"] <= 0, name


@pytest.mark.skipif(not NODE, reason="node not available")
def test_browser_model_signal_pill_on_home_and_match_lab(data, monkeypatch):
    """CP9.6 K: the pill never covers the odds, the outcome name or the bucket tag (390,
    768 and 1280 px); it opens and closes by mouse, keyboard (Enter, Space, Escape) and
    touch without selecting or deselecting the outcome; the explanation stays in the
    viewport; Home and the Match Lab show the same signals; no horizontal scroll."""
    if not _node_ok():
        pytest.skip("playwright for node not available")
    from diski9.app import create_app
    from diski9.challenge.signal import EXPLANATION

    from .test_cp96_model_signal import bucket_of, flagged

    monkeypatch.setattr(service_mod, "DEFAULT_CONFIG", A3_432_V1)  # demo round only (test)
    app = create_app(data)
    svc = app.server.config["DISKI9_CHALLENGE"]
    demo, live = svc.demo(), svc.live()
    # an open competitive round: the test data's own EPL match (so the Match Lab has its
    # detail and shows the round's outcome cards for it) plus the demonstration pool
    outs = tuple(replace(o, latest_observation_at=live.snapshot_at) for o in demo.outcomes)
    snap = replace(live, fixtures=live.fixtures + demo.fixtures, outcomes=live.outcomes + outs)
    monkeypatch.setattr(svc, "live", lambda: snap)
    assert svc.availability("live").playable
    o = next(o for o in flagged(snap) if o.fixture_id == EPL_FIX and str(o.market) == "1X2")
    assert bucket_of(snap, o) is not None
    key = f"{o.fixture_id}|{o.market}|{o.outcome}"
    direction = "higher" if o.model_probability > o.market_probability else "lower"
    server, port = _serve(app)
    shots = os.environ.get("DISKI9_SHOTS", "")
    try:
        head = (
            f"const BASE = 'http://127.0.0.1:{port}/'; const SHOTS = {json.dumps(shots)};\n"
            f"const KEY = {json.dumps(key)};\n"
        )
        out = _run(head + SIGNAL)
    finally:
        server.shutdown()
    for name in ("1280", "768", "390"):
        r = out[name]
        assert r["errors"] == [], (name, r["errors"])
        assert any(s.startswith(key + "=") for s in r["homeSigs"]), (name, r["homeSigs"])
        assert f"{key}=ch-sig sig-{direction}" in r["homeSigs"], name
        assert sorted(r["homeSigs"]) == sorted(r["labSigs"]), name  # Home = Match Lab
        assert r["selectedSig"] == 1, name  # a selected card keeps its signal
        for where in ("home", "lab"):
            g = r[where]
            assert g["pills"] >= 1 and g["overlaps"] == [], (name, where, g)
            assert g["outside"] == 0 and g["minH"] >= 18, (name, where, g)
            # the 24 px touch target, checked on screen
            assert g["inView"] >= 1 and g["target"] == g["inView"], (name, where, g)
        for group in ("homeMethods", "selectedMethods", "labMethods"):
            for how, m in r[group].items():
                assert _inside(m["box"]), (name, group, how, m)  # opened, in the viewport
                assert m["box"]["text"] == EXPLANATION[direction], (name, group, how)
                assert m["closed"] and m["same"], (name, group, how, m)  # selection unchanged
                if how in ("keyboard", "space"):
                    assert m["focus"] == "SUMMARY", (name, group, how)  # Escape returns focus
        assert r["stillSelected"] and r["outsideClosed"] and r["outsideSame"], name
        assert r["overflowHome"] <= 0 and r["overflowLab"] <= 0, name
