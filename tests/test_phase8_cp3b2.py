"""Phase 8 CP3B-2: Match Lab education. The model-baseline scoreline grid and its
market reconciliation (checked independently of the production formulas), the market-
implied state left unchanged, Training Ground links, the EV wording, the methodology
expander link and, in a browser at 390 / 768 / 1280 px, the grid, Your View, the 390 px
value-box fix and the links."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import threading

import pytest

from diski9.app import education, lab, methodology, scoreline
from diski9.screener import goal_model as gm

from .test_app import EPL_FIX, data, populated  # noqa: F401  (fixtures)
from .test_challenge_ui import jtext

PAIRS = [(1.93, 0.96), (0.2, 3.8), (4.5, 4.5), (1.0, 1.0), (0.0, 2.3), (2.71, 0.33)]
BIG = 80  # brute-force grid, far beyond any visible probability

# Reference market conditions, written here independently of scoreline.OUTCOMES
# (home goals h, away goals a)
REFERENCE = {
    "home": lambda h, a: h - a > 0,
    "draw": lambda h, a: h - a == 0,
    "away": lambda h, a: a - h > 0,
    "btts_yes": lambda h, a: min(h, a) >= 1,
    "btts_no": lambda h, a: min(h, a) == 0,
    "over": lambda h, a: h + a > 2.5,
    "under": lambda h, a: h + a < 2.5,
}


def _pmf(lam, k):  # an independent Poisson implementation
    return math.exp(-lam) * lam**k / math.factorial(k) if lam > 0 else float(k == 0)


def _brute(lh, la):
    return {(i, j): _pmf(lh, i) * _pmf(la, j) for i in range(BIG) for j in range(BIG)}


@pytest.mark.parametrize("lh,la", PAIRS)
def test_grid_cells_are_the_correct_joint_probabilities(lh, la):
    cells = scoreline.grid(lh, la)
    assert len(cells) == 6 and all(len(r) == 6 for r in cells)
    for i in range(6):
        for j in range(6):
            assert cells[i][j] == pytest.approx(_pmf(lh, i) * _pmf(la, j), rel=1e-12, abs=1e-15)


@pytest.mark.parametrize("lh,la", PAIRS)
def test_nothing_is_discarded_or_renormalised(lh, la):
    a = scoreline.analyse(lh, la)
    joint = _brute(lh, la)
    outside = sum(p for (i, j), p in joint.items() if i > 5 or j > 5)
    assert a["inside"] + a["other"] == pytest.approx(1.0, abs=1e-12)
    assert a["other"] == pytest.approx(outside, abs=1e-12)  # independently summed tail
    assert a["inside"] == pytest.approx(sum(map(sum, scoreline.grid(lh, la))), abs=0)


@pytest.mark.parametrize("lh,la", PAIRS)
def test_market_classification_and_reconciliation_are_independently_correct(lh, la):
    a = scoreline.analyse(lh, la)
    joint = _brute(lh, la)
    production = gm.markets(lh, la)
    assert set(REFERENCE) == set(scoreline.OUTCOMES) == set(production)
    for key, rule in REFERENCE.items():
        shown = sum(p for (i, j), p in joint.items() if i <= 5 and j <= 5 and rule(i, j))
        other = sum(p for (i, j), p in joint.items() if (i > 5 or j > 5) and rule(i, j))
        row = a["rows"][key]
        assert row["shown"] == pytest.approx(shown, abs=1e-12), key  # right cells counted
        assert row["other"] == pytest.approx(other, abs=1e-12), key  # tail split per outcome
        assert row["other"] >= -1e-12, key  # never negative
        assert row["total"] == production[key]  # the production figure, unchanged
        assert shown + other == pytest.approx(production[key], abs=1e-12), key
    for group in (("home", "draw", "away"), ("btts_yes", "btts_no"), ("over", "under")):
        assert sum(a["rows"][k]["total"] for k in group) == pytest.approx(1.0, abs=1e-12)
        assert sum(a["rows"][k]["other"] for k in group) == pytest.approx(a["other"], abs=1e-12)
        assert sum(a["rows"][k]["shown"] for k in group) == pytest.approx(a["inside"], abs=1e-12)
    assert a["rows"]["under"]["other"] == pytest.approx(0.0, abs=1e-15)  # under 2.5 is all shown


def test_every_cell_belongs_to_exactly_one_outcome_per_market():
    for i in range(6):
        for j in range(6):
            for group in (("home", "draw", "away"), ("btts_yes", "btts_no"), ("over", "under")):
                assert sum(REFERENCE[k](i, j) for k in group) == 1, (i, j, group)
            for k in REFERENCE:  # the implementation classifies every cell the same way
                assert bool(scoreline.OUTCOMES[k](i, j)) == REFERENCE[k](i, j), (i, j, k)


def test_most_likely_displayed_score():
    a = scoreline.analyse(1.93, 0.96)
    cells = a["cells"]
    assert a["top"] == (1, 0)
    assert cells[1][0] == max(max(r) for r in cells)


def test_grid_section_copy_and_labels():
    sec = scoreline.section("Home FC", "Away FC", 1.93, 0.96)
    text = jtext(sec)
    for phrase in (
        "Scoreline chances - Diski 9 model baseline",
        "not on any Your View adjustment",
        "treats the two teams' goals as independent",
        '"Home ',  # the row axis ("Home" + arrow)
        "Away goals",
        "Home FC win",
        "Away FC win",
        "Most likely score",
        "Other scores (6 or more goals for either team)",
        "not a prediction of the result",
        "A displayed 0.0% may represent a very small probability rather than an impossible outcome",
        "Displayed percentages may not add up exactly due to rounding",
        "Scores shown",
        "Model total",
        "Both teams to score",
        "Over 2.5",
    ):
        assert phrase in text, phrase
    assert "/learn#tg-probabilities" in json.dumps(sec.to_plotly_json(), default=str)
    cells = []

    def walk(n):
        if getattr(n, "className", "") and "sc-cell" in n.className:
            cells.append(n)
        ch = getattr(n, "children", None)
        for c in ch if isinstance(ch, list | tuple) else [ch]:
            if c is not None and not isinstance(c, str | int | float):
                walk(c)

    walk(sec)
    assert len(cells) == 36 and sum("sc-top" in c.className for c in cells) == 1


def test_model_baseline_shows_the_grid_and_market_implied_does_not(data):  # noqa: F811
    r, _, _ = data.detail(EPL_FIX)
    g = r["goal_model"]
    assert g["available"]
    lh, la = g["estimated_goals"]["home"], g["estimated_goals"]["away"]
    production = gm.markets(lh, la)
    for k, v in g["probabilities"].items():  # the figures the Match Lab already shows
        assert v == pytest.approx(production[k], abs=1e-12)
    text = jtext(lab.baseline_section(r, "1X2"))
    assert "Scoreline chances - Diski 9 model baseline" in text
    # market-implied (no independent model): existing behaviour, no grid, no new link
    mi = dict(r)
    mi["goal_model"] = {**g, "available": False}
    mi["_starting_point"] = {"source": "market", "label": "Market-implied",
                             "estimated_goals": g["estimated_goals"],
                             "probabilities": g["probabilities"],
                             "quality": next(iter(lab.FIT_NOTE))}  # fmt: skip
    assert lab.is_market_implied(mi)
    sec = lab.baseline_section(mi, "1X2")
    assert "Scoreline chances" not in jtext(sec)
    assert "tg-estimated-goals" not in json.dumps(sec.to_plotly_json(), default=str)


def test_training_ground_links_and_ev_wording(data):  # noqa: F811
    r, _, _ = data.detail(EPL_FIX)
    dumped = json.dumps(lab.baseline_section(r, "1X2").to_plotly_json(), default=str)
    assert "/learn#tg-estimated-goals" in dumped and "/learn#tg-probabilities" in dumped
    # CP9.6-B/C Decide: the long explainers moved to the Training Ground links; the EV
    # popover and the conditional wording stay on the page
    _, ov, _ = data.detail(EPL_FIX)
    decide = lab.decide_view("1X2", ov, r["goal_model"]["probabilities"], None)
    dumped = json.dumps([c.to_plotly_json() for c in decide], default=str)
    assert "/learn#tg-odds" in dumped and "/learn#tg-probabilities" in dumped
    assert "Positive estimated EV does not guarantee a profit" in jtext(lab.decide_help())
    assert "does not guarantee a profit" in education.short("ev")  # caution kept
    assert "probability × decimal odds − 1" in education.long("ev")  # definition unchanged
    meth = json.dumps(methodology.methodology_section().to_plotly_json(), default=str)
    assert "/learn#tg-estimated-goals" in meth and "/learn#tg-probabilities" in meth
    for kept in ("Technical detail (formulas)", "Goal Model 1.1"):  # reference content kept
        assert kept in jtext(methodology.methodology_section())


BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 } });
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const r = {};
    const overflow = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await p.goto(BASE + 'lab?fixture=' + FID);
    await p.waitForSelector('.lab-tabs', { timeout: 20000 });  // CP9.6-B/C: opens on Identify
    await p.locator('summary', { hasText: "How it's calculated" }).first().click();
    await p.waitForSelector('.sc-grid', { state: 'visible' });
    r.cells = await p.locator('.sc-grid td.sc-cell').count();
    r.top = await p.locator('.sc-grid td.sc-top').count();
    r.fits = await p.evaluate(() => { const el = document.querySelector('.sc-wrap');
      return el.scrollWidth <= el.clientWidth + 0.5; });
    r.fontPx = await p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.sc-grid td')).fontSize));
    r.overflow = await overflow();
    const gridText = () => p.locator('.sc-section').innerText();
    r.gridBefore = await gridText();
    if (SHOTS) { await p.addStyleTag({ content: 'header, .site-nav { position: static !important; }' });
      await p.locator('.sc-section').screenshot({ path: `${SHOTS}/cp3b2_grid_${w}.png` }); }
    // Your View active: the grid stays the labelled model baseline
    const compare = () => p.evaluate(() => (document.querySelector('#lab-output') || {}).innerText || '');
    const cmpBefore = await compare();
    await p.locator('.lab-tab.t-evaluate').click();  // the adjustments are in Evaluate
    const inp = p.locator('input#lab-home-input, #lab-home-input input').first();
    await inp.waitFor({ state: 'visible' });
    await inp.fill('3.00'); await inp.press('Enter');
    await p.waitForFunction((t) => ((document.querySelector('#lab-output') || {}).innerText || '') !== t,
      cmpBefore, { timeout: 15000 });
    r.yourViewChanged = (await compare()) !== cmpBefore;
    await p.locator('.lab-tab.t-identify').click();  // the grid is the model baseline (Identify)
    r.gridAfter = await gridText();
    r.overflowYourView = await overflow();
    if (SHOTS) { await p.locator('.sc-section').screenshot({ path: `${SHOTS}/cp3b2_grid_yourview_${w}.png` });
      await p.locator('.lab-tab.t-evaluate').click();
      await p.locator('#lab-output').screenshot({ path: `${SHOTS}/cp3b2_yourview_output_${w}.png` }); }
    // the 390 px value-box fix: a signed value fits every adjustment box (the grid steppers)
    await p.locator('.lab-tab.t-evaluate').click();
    r.boxes = await p.evaluate(() => [...document.querySelectorAll('.stepper input')].map(el => {
      const old = el.value; el.value = '+0.30'; const fit = el.scrollWidth <= el.clientWidth + 0.5;
      el.value = old; return fit; }));
    if (SHOTS) { const box = p.locator('.stepper').first(); await box.scrollIntoViewIfNeeded();
      await p.evaluate(() => { const el = document.querySelector('.stepper input'); el.value = '+0.30'; });
      await box.screenshot({ path: `${SHOTS}/cp3b2_valuebox_${w}.png` }); }
    r.overflowAllOpen = await overflow();
    await p.locator('.lab-tab.t-identify').click();
    // Training Ground link from the Match Lab grid opens topic 7
    await p.locator(".sc-section a[href='/learn#tg-probabilities']").click();
    await p.waitForFunction(() => { const d = document.getElementById('tg-probabilities'); return d && d.open; });
    r.labLink = new URL(p.url()).pathname;
    // Portfolio Build methodology expander link opens topic 6
    await p.goto(BASE);
    await p.waitForSelector('.pb-compete');
    const meth = p.locator('summary', { hasText: 'How Diski 9 Calculates Probabilities' });
    r.methodology = await meth.count();
    if (r.methodology) {
      await meth.first().click();
      await p.locator(".meth-intro a[href='/learn#tg-estimated-goals']").click();
      await p.waitForFunction(() => { const d = document.getElementById('tg-estimated-goals'); return d && d.open; });
      r.methLink = new URL(p.url()).pathname;
    }
    out.widths[w] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_match_lab_education_in_a_browser(data):  # noqa: F811
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    from diski9.app import create_app

    from .test_app import _free_port

    port = _free_port()
    server = make_server("127.0.0.1", port, create_app(data).server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    head = (f"const BASE = 'http://127.0.0.1:{port}/'; const FID = {EPL_FIX}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + BROWSER], capture_output=True, text=True,
                             timeout=300)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        server.shutdown()
    assert out["errors"] == []
    for w, r in out["widths"].items():
        assert r["cells"] == 36 and r["top"] == 1, w
        assert r["fits"], (w, "grid needs its own scroll")  # whole grid within the width
        assert r["fontPx"] >= 12, w
        assert r["yourViewChanged"] and r["gridAfter"] == r["gridBefore"], w  # baseline only
        assert "Diski 9 model baseline" in r["gridAfter"], w
        assert r["boxes"] and all(r["boxes"]), (w, r["boxes"])  # +0.30 fits every box
        assert r["overflow"] == r["overflowYourView"] == r["overflowAllOpen"] == 0, (w, r)
        assert r["labLink"] == "/learn", w
        if r["methodology"]:
            assert r["methLink"] == "/learn", w
