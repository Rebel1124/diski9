# ruff: noqa: F811  (pytest fixtures imported from other test modules are used as arguments)
"""Final UI refinements to the market edge & EV enhancement: outcome colours in the
Screener, the side-by-side Section D tables and the compact Section B / C sliders.
Presentation only - model, odds, edge and EV calculations are unchanged."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest
from dash import html, no_update

from diski9.app import create_app
from diski9.app.app import lab_update, results_payload
from diski9.app.data import MARKET_OF, goals2
from diski9.app.lab import (
    CATEGORY_KEYS,
    CATEGORY_MAX,
    CONTEXT_MAX,
    baseline_rounded,
    breakdown,
    lab_outputs,
    render_detail,
    user_estimates,
)
from diski9.odds.value import edge_text, ev_text
from diski9.screener import goal_model as gm

from . import lab_layout as L
from .test_app import EPL_FIX, _find, _free_port, _text, data, populated  # noqa: F401
from .test_market_value import valued  # noqa: F401
from .test_match_lab import _call, _trigger

ASSETS = Path(__file__).parents[1] / "src/diski9/app/assets"
CSS = (ASSETS / "style.css").read_text()
OUT = {"Home": "home", "Draw": "draw", "Away": "away"}


# ------------------------------------------------------- 1. outcome colours
def test_outcome_palette_defined_and_shared():
    for name, hexv in (("home", "#60a5fa"), ("draw", "#36c9a8"), ("away", "#e5ae52")):
        assert f"--out-{name}: {hexv};" in CSS
        assert f".seg-{name} {{ background: var(--out-{name}); }}" in CSS  # market bar too
        assert (
            f".value-cell.v-pos.v-out-{name} .v-main, .card-value.v-pos.v-out-{name} "
            f"{{ color: var(--out-{name}); }}" in CSS
        )


def _cells(d, market, direction, page=1):
    p = results_payload(d, market, [39, 288], None, "2026-12-31", "overall", direction, 0, page)
    return [row.children[-1] for row in p[0].children[1].children]


@pytest.mark.parametrize("direction", ["edge", "ev", "kickoff_earliest", "home_win"])
def test_positive_1x2_picks_take_their_outcome_colour(valued, direction):
    seen = set()
    for page in (1, 2):
        for td in _cells(valued, "1X2", direction, page):
            cls, text = td.className, _text(td)
            out = re.findall(r"v-out-(\w+)", cls)
            if "v-pos" in cls:
                label = text.split()[0]
                assert out == [OUT[label]], (cls, text)  # colour = the named outcome
                seen.add(out[0])
            else:  # negative, zero, missing, incomplete or stale: neutral
                assert not out, (cls, text)
    assert seen  # the test data has positive picks


def test_two_way_markets_and_neutral_states_are_not_outcome_coloured(valued, populated):
    for market in ("BTTS", "OU25"):
        for direction in ("edge", "ev"):
            assert all("v-out-" not in td.className for td in _cells(valued, market, direction))
    from datetime import timedelta

    from diski9.app import ScreenerData

    from .factories import T0

    stale = ScreenerData(populated, ttl_seconds=0, clock=lambda: T0 + timedelta(days=2))
    cell = stale.value_cell("1X2", stale.detail(EPL_FIX)[0], "edge")
    assert cell["main"] == "Prices stale" and cell["outcome"] is None


def test_cell_values_unchanged_by_colouring(valued):
    snap = valued.snapshot()
    for r in snap.results["overall"].values():
        for direction in ("edge", "ev"):
            cell = valued.value_cell("1X2", r, direction)
            _, pick = valued.value_pick("1X2", r, direction, None)
            if pick is None:
                assert cell["outcome"] is None
                continue
            assert cell["outcome"] == pick.key  # home / draw / away
            text = edge_text(pick.edge) if direction == "edge" else ev_text(pick.ev)
            assert text in cell["main"]


def test_mobile_card_uses_outcome_colour(valued):
    from diski9.app.app import fixture_card

    r = next(
        r
        for r in valued.snapshot().results["overall"].values()
        if valued.value_pick("1X2", r, "ev", None)[1] is not None
    )
    row = valued.row("1X2", r) | {"value": valued.value_cell("1X2", r, "ev")}
    card = fixture_card("1X2", row, None)
    spans = _find(card, lambda c: "card-value" in (getattr(c, "className", "") or ""))
    assert spans and f"v-out-{row['value']['outcome']}" in spans[0].className


# ------------------------------------------- 2. Evaluate: Your View (CP9.6-B/C)
def test_your_view_breakdown_and_every_market_in_pp(data):
    r, ov, _ = data.detail(EPL_FIX)
    st, _ = lab_update(r, "lab-home-input", 2.6, None)
    out, _ = lab_outputs(r, "1X2", ov, st)
    grid = _find(html.Div(out), lambda c: getattr(c, "className", None) == "lab-tables")
    assert len(grid) == 1 and len(grid[0].children) == 2
    left, right = grid[0].children
    assert _text(left.children[0]) == "How your estimate is built"
    assert _text(right.children[0]) == "Probabilities"
    lt = _text(left)
    for label in ("Starting point", "Match context", "Other categories", "Manual adjustment",
                  "Your estimated goals"):  # fmt: skip
        assert label in lt
    head = [_text(th) for th in right.children[1].children[0].children.children]
    assert head == ["Outcome", "Model", "Yours", "Change (pp)"]
    est = user_estimates(r, st)
    mine = gm.markets(est["home"], est["away"])
    base = r["goal_model"]["probabilities"]
    rt = _text(right)
    for k in ("home", "draw", "away", "btts_yes", "btts_no", "over", "under"):  # all markets
        assert f"{mine[k] * 100:.1f}%" in rt and f"{base[k] * 100:.1f}%" in rt
    assert "percentage points" in rt and "not a 3.8% change" in rt


# ------------------------------------------- 3. the adjustment grid (CP9.6-B/C)
def test_grid_steppers_with_preserved_ranges(data):
    from diski9.app import app as appmod

    r, ov, off = data.detail(EPL_FIX)
    d = render_detail(r, ov, off, "1X2", data, None)
    grid = L.panel(d, "evaluate")
    assert not _find(grid, lambda c: "slider" in str(getattr(c, "id", "")))  # no sliders
    for side in ("home", "away"):
        assert _find(grid, lambda c, side=side: getattr(c, "id", None) == f"ctx-{side}")[0].value \
            == "0.00"  # fmt: skip
        for box in (f"ctx-{side}", f"lab-{side}-input"):
            for step in ("dec", "inc"):
                assert _find(grid, lambda c, i=f"{box}-{step}": getattr(c, "id", None) == i)
        for k in CATEGORY_KEYS:
            for step in ("cat-dec", "cat-inc"):
                sid = {"type": step, "cat": k, "side": side}
                assert _find(grid, lambda c, sid=sid: getattr(c, "id", None) == sid)
    assert (CONTEXT_MAX, CATEGORY_MAX) == (1.0, 2.0)  # existing limits, not reduced
    # the steppers move by 0.05 within the same limits the server enforces
    js = appmod.STEP_JS
    assert "0.05" in js and "[-1.0, 1.0]" in js and "[-2.0, 2.0]" in js and "[0, 10.0]" in js
    assert len(_find(grid, lambda c: getattr(c, "className", None) == "stepper")) == 12


def _cb(data, trigger, value, lab):
    _trigger(trigger if isinstance(trigger, str) else json.dumps(trigger) + ".value", value)
    return _call(lambda *a: _ADJUST(*a), data, lab, value)


_ADJUST = None


@pytest.fixture
def adjust(data):
    global _ADJUST
    app = create_app(data)
    _ADJUST = next(v for k, v in app.callback_map.items() if k.startswith("..lab-store.data"))[
        "callback"
    ].__wrapped__
    return _ADJUST


def test_context_box_typed_and_stepped(data, adjust):
    out = _cb(data, "ctx-home.value", "0.35", {})
    # typed text is reformatted by the server; the other side and the final box follow
    assert (out[L.OUT_CTX_HOME], out[L.OUT_CTX_AWAY]) == ("+0.35", "0.00")
    lab = out[0]
    out = _cb(data, "ctx-home.value", "-0,40", lab)  # decimal comma
    assert out[L.OUT_CTX_HOME] == "-0.40"
    r = data.detail(EPL_FIX)[0]
    b = breakdown(baseline_rounded(r), out[0][str(EPL_FIX)])
    assert b["home"]["final"] == round(b["home"]["base"] - 0.40, 2)  # counted once
    # a stepper sends formatted text: the box is not written back (ML-01, CP3A-4B: a late
    # echo could undo a newer step); every derived value is still updated
    out_s = _cb(data, "ctx-home.value", "-0.35", out[0])
    assert out_s[L.OUT_CTX_HOME] is no_update and out_s[L.OUT_HOME] == goals2(
        round(b["home"]["base"] - 0.35, 2)
    )
    # out of range: refused, the previous value is kept and shown
    out2 = _cb(data, "ctx-home.value", "1.5", out[0])
    assert out2[L.OUT_CTX_HOME] == "-0.40"
    assert "between -1.00 and +1.00" in _text(out2[L.OUT_VIEW])


def test_category_box_counts_once_and_reconciles_with_manual(data, adjust):
    r = data.detail(EPL_FIX)[0]
    base = baseline_rounded(r)
    key = {"type": "cat-adj", "cat": "tactics", "side": "home"}
    idx = L.cat_index("tactics", "home")
    out = _cb(data, key, "0.5", {})
    assert out[L.OUT_CATS][idx] == "0.50"  # typed: reformatted
    assert out[L.OUT_HOME] == goals2(round(base["home"] + 0.5, 2))  # once, not twice
    # a direct final estimate reconciles the manual part; the category value is kept
    out = _cb(data, "lab-home-input.value", "3.00", out[0])
    st = out[0][str(EPL_FIX)]
    assert st["manual"]["home"] == round(3.0 - base["home"] - 0.5, 2)
    assert out[L.OUT_CATS][idx] == "0.50" and out[L.OUT_HOME] is no_update  # stepped echo
    # changing the category again moves the final estimate by the same amount
    out = _cb(data, key, "0.20", out[0])
    assert out[L.OUT_HOME] == goals2(round(3.0 - 0.3, 2))
    assert out[L.OUT_CATS][idx] is no_update  # formatted text, as a stepper sends it
    out = _cb(data, key, "-1.25", out[0])
    assert st is not None and out[L.OUT_CATS][idx] is no_update
    out = _cb(data, key, "2.5", out[0])  # out of range: refused safely
    assert out[L.OUT_CATS][idx] == "-1.25"


def test_reset_clears_every_box(data, adjust):
    lab = _cb(data, "ctx-away.value", "-0.6", {})[0]
    lab = _cb(data, {"type": "cat-adj", "cat": "squad", "side": "home"}, "1.0", lab)[0]
    out = _cb(data, "lab-reset.n_clicks", 1, lab)
    assert out[L.OUT_CTX_AWAY] == "0.00" and all(v == "0.00" for v in out[L.OUT_CATS])
    assert str(EPL_FIX) not in out[0]  # nothing left to keep: the fixture's entry is removed
    assert "No adjustments" in _text(out[L.OUT_SUMMARY])


def test_market_switch_keeps_box_values(data):
    r, ov, off = data.detail(EPL_FIX)
    st, _ = lab_update(r, "ctx-home", "0.25", None)
    st, _ = lab_update(r, {"type": "cat-adj", "cat": "fitness", "side": "away"}, "-0.75", st)
    fitness_away = {"type": "cat-adj", "cat": "fitness", "side": "away"}
    for market in ("1X2", "BTTS", "OU25"):
        d = render_detail(r, ov, off, market, data, st)
        assert _find(d, lambda c: getattr(c, "id", None) == "ctx-home")[0].value == "+0.25"
        assert _find(d, lambda c: getattr(c, "id", None) == fitness_away)[0].value == "-0.75"


def test_steppers_styled_and_touch_sized():
    assert ".step-btn { width: 32px; min-height: 36px;" in CSS
    assert ".stepper .adj-input { width: 74px;" in CSS


def test_model_and_value_maths_unchanged(data):
    assert (gm.PARAMS.k_s, gm.PARAMS.k_t, gm.PARAMS.competition_min) == (12, 96, 20)  # GM 1.1
    r, ov, _ = data.detail(EPL_FIX)
    from diski9.odds.value import compare

    mv = compare(
        MARKET_OF["1X2"], r["goal_model"]["probabilities"], ov.markets[MARKET_OF["1X2"]].consensus
    )
    for o in mv.outcomes:
        assert o.ev == pytest.approx(o.probability * float(o.odds) - 1)


# ---------------------------------------------------------------- browser
BROWSER = """
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const res = {};
  const views = [['desktop', { viewport: { width: 1440, height: 1000 } }],
                 ['tablet', { viewport: { width: 900, height: 1100 } }],
                 ['phone', { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }]];
  for (const [name, opts] of views) {
    const ctx = await b.newContext(opts);
    const p = await ctx.newPage();
    await p.goto(BASE);  // CP3A-3: the research list (Portfolio Build)
    await p.waitForSelector('#direction', { timeout: 20000 });
    await p.waitForTimeout(800);
    const r = {};
    await p.locator('#direction').click();
    await p.locator('[role=option]', { hasText: 'model vs market edge' }).dispatchEvent('click');
    await p.waitForFunction(() => {
      const th = [...document.querySelectorAll('table.results th')].pop();
      return th && th.innerText.toLowerCase().includes('best edge');
    }, null, { timeout: 15000 });
    await p.waitForTimeout(400);
    r.colours = await p.evaluate(() => [...document.querySelectorAll(
      '.value-cell.v-pos .v-main, .card-value.v-pos')].filter(e => e.offsetParent)
      .map(e => [e.innerText.split(/[ :]/).filter(Boolean).slice(0, 2).join(' '), getComputedStyle(e).color]));
    r.overflowScreener = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (SHOTS) await p.screenshot({ path: `${SHOTS}/${name}-screener.png` });
    const row = p.locator('table.results tr.row').first();
    if (await row.isVisible()) await row.click(); else await p.locator('.fx-card').first().click();
    await p.waitForSelector('.lab-tabs', { timeout: 20000 });
    await p.locator('.lab-tab.t-evaluate').click();  // CP9.6-B/C: Your View is in Evaluate
    await p.waitForSelector('.lab-tables', { state: 'visible', timeout: 20000 });
    await p.waitForTimeout(500);
    r.panes = await p.evaluate(() => [...document.querySelectorAll('.lab-tables .lab-pane')]
      .map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width)]; }));
    r.tableClip = await p.evaluate(() => [...document.querySelectorAll('.lab-tables table')]
      .map(t => t.scrollWidth - t.parentElement.clientWidth));
    // the grid: three quick + presses on match context, then type in the box
    for (let i = 0; i < 3; i++) await p.locator('#ctx-home-inc').click();
    await p.waitForFunction(() => document.querySelector('#ctx-home').value === '+0.15', null, { timeout: 10000 });
    r.boxAfterSteps = await p.locator('#ctx-home').inputValue();
    await p.waitForFunction(() => document.querySelector('.breakdown').innerText.includes('+0.15'),
      null, { timeout: 10000 }).catch(() => {});
    r.breakdownAfterSteps = await p.locator('.breakdown').innerText();
    const box = p.locator('#ctx-home');
    await box.fill('-0.40'); await box.press('Enter');
    await p.waitForFunction(() => document.querySelector('.breakdown').innerText.includes('-0.40'), null, { timeout: 10000 });
    r.boxAfterTyping = await p.locator('#ctx-home').inputValue();
    // Decide: the positive-EV outcome in its identity colour (when there is one)
    await p.locator('.lab-tab.t-decide').click();
    await p.waitForTimeout(300);
    r.summary = await p.evaluate(() => { const e = document.querySelector('#lab-compare .val-pos-text strong');
      return e ? [e.innerText, getComputedStyle(e).color] : null; });
    await p.locator('.lab-tab.t-evaluate').click();
    await p.waitForTimeout(200);
    r.overflowLab = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    r.gridClip = await p.evaluate(() => { const g = document.querySelector('.adj-grid');
      return g.scrollWidth - g.parentElement.clientWidth; });
    if (SHOTS) {
      await p.locator('.adj-grid').scrollIntoViewIfNeeded();
      await p.screenshot({ path: `${SHOTS}/${name}-evaluate.png` });
    }
    res[name] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(res));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
RGB = {"Home": "rgb(96, 165, 250)", "Draw": "rgb(54, 201, 168)", "Away": "rgb(229, 174, 82)"}


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_browser_outcome_colours_your_view_and_steppers(valued):
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    port = _free_port()
    server = make_server("127.0.0.1", port, create_app(valued).server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    shots = os.environ.get("DISKI9_SHOTS", "")
    try:
        time.sleep(0.5)
        script = f"const BASE = 'http://127.0.0.1:{port}/'; const SHOTS = {json.dumps(shots)};\n"
        res = subprocess.run(
            ["node", "-e", script + BROWSER], capture_output=True, text=True, timeout=300
        )
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
        for name in ("desktop", "tablet", "phone"):
            r = out[name]
            assert r["colours"], name
            for text, colour in r["colours"]:
                label = text.replace("Edge", "").split()[0]
                assert colour == RGB[label], (name, text, colour)
            left, right = r["panes"]  # Your View: breakdown above the probabilities
            assert left[0] == right[0] and right[1] > left[1], (name, r["panes"])
            assert all(c <= 0 for c in r["tableClip"]), (name, r["tableClip"])
            if r["summary"]:  # Section D positive-EV outcome in its identity colour
                label = r["summary"][0].split()[0]
                assert r["summary"][1] == RGB[label], (name, r["summary"])
            assert r["boxAfterSteps"] == "+0.15" and r["boxAfterTyping"] == "-0.40", name
            assert "+0.15" in r["breakdownAfterSteps"], name  # every step applied
            assert r["overflowScreener"] <= 0 and r["overflowLab"] <= 0, name
            assert r["gridClip"] <= 0, (name, r["gridClip"])
    finally:
        server.shutdown()


def test_outcome_class_rules_for_every_state():
    from diski9.app.app import outcome_class

    for o in ("home", "draw", "away"):
        assert outcome_class({"outcome": o, "cls": "pos"}) == f" v-out-{o}"
        for neutral in ("neg", "zero", "na"):  # never looks like an opportunity
            assert outcome_class({"outcome": o, "cls": neutral}) == ""
    assert outcome_class({"outcome": None, "cls": "pos"}) == ""  # BTTS / Over-Under
    assert outcome_class({"cls": "pos"}) == ""


def test_draw_and_away_picks_are_coloured_too(valued):
    seen = set()
    for direction in ("edge", "ev"):
        for r in valued.snapshot().results["overall"].values():
            cell = valued.value_cell("1X2", r, direction)
            if cell["outcome"]:
                seen.add(cell["outcome"])
    assert {"home", "away"} <= seen


# ------------------------------------- Section D positive-EV summary colour
@pytest.mark.parametrize("key", ["home", "draw", "away"])
def test_value_check_summary_takes_outcome_colour(data, key):
    from diski9.app.lab import decide_view

    r, ov, _ = data.detail(EPL_FIX)
    base = r["goal_model"]["probabilities"]
    mine = {k: (0.8 if k == key else 0.1) for k in ("home", "draw", "away")}
    vc = html.Div(decide_view("1X2", ov, base, mine))
    summary = _find(vc, lambda c: "val-pos-text" in (getattr(c, "className", "") or ""))
    strong = _find(summary[0], lambda c: isinstance(c, html.Strong))
    assert len(strong) == 1 and strong[0].className == f"out-{key}"
    label = {"home": "Home win", "draw": "Draw", "away": "Away win"}[key]
    assert _text(strong[0]).startswith(label)
    # the table's EV values keep their positive/negative formatting
    cells = _find(vc, lambda c: "val-pos" in (getattr(c, "className", "") or "").split())
    assert cells


def test_value_check_summary_two_way_markets_stay_neutral(data):
    from diski9.app.lab import decide_view

    r, ov, _ = data.detail(EPL_FIX)
    vc = html.Div(
        decide_view("BTTS", ov, r["goal_model"]["probabilities"], {"btts_yes": 0.9, "btts_no": 0.1})
    )
    strong = _find(vc, lambda c: isinstance(c, html.Strong))
    assert strong and not getattr(strong[0], "className", None)
    for name in ("home", "draw", "away"):
        assert f".val-pos-text strong.out-{name} {{ color: var(--out-{name}); }}" in CSS
