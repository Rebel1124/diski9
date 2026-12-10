"""CP9.6-B/C: the four-stage Match Lab (Identify, Investigate, Evaluate, Decide).

Owner requirements (CP9.6-B/C restructure approval): free navigation between the four
stages, one terminology everywhere (Match Lab, Training Ground, future Lucy), a
persistent summary that says whether the probabilities are the model's or Your View's,
the adjustment grid with − / + steppers, percentage-point changes, decision neutrality
(no selection is valid; positive EV conditional; no automatic Weekly Challenge choice),
and the existing calculations, safeguards and persistence unchanged.

Browser checks use the demonstration store (``demo_store``: the hypothetical Example
League as a fully rated league) at 390, 768 and 1280 px.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading

import pytest
from dash import html, no_update

from diski9.app import create_app, lab, stages
from diski9.app.challenge import training_pt
from diski9.app.data import ScreenerData
from diski9.db import make_engine
from diski9.screener import example_league as ex
from diski9.screener import goal_model as gm

from . import demo_store as D
from . import lab_layout as L
from .test_app import _find, _free_port, _text


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    path = tmp_path_factory.mktemp("demo") / "demo.sqlite"
    D.build(path)
    return ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)


def _update_detail(app):
    return next(v for k, v in app.callback_map.items() if "detail.children" in k)[
        "callback"
    ].__wrapped__


# ---------------------------------------------------------------- structure
def test_four_stage_tabs_and_panels_use_the_shared_names(demo):
    r, ov, off = demo.detail(D.MAIN)
    d = lab.render_detail(r, ov, off, "1X2", demo, None, None, "evaluate")
    tabs = _find(d.children[L.STICKY], lambda c: getattr(c, "role", None) == "tab")
    assert [_text(t.children[1]) for t in tabs] == [n for _, n, _ in stages.STAGES]
    assert [_text(t.children[2]) for t in tabs] == [m for _, _, m in stages.STAGES]
    assert [t.id["t"] for t in tabs] == list(stages.KEYS)
    assert [getattr(t, "aria-selected") for t in tabs] == ["false", "false", "true", "false"]
    assert [p.id for p in d.children[L.PANELS].children] == [f"lab-p-{k}" for k in stages.KEYS]
    assert stages.NAMES == {"identify": "Identify", "investigate": "Investigate",
                            "evaluate": "Evaluate", "decide": "Decide"}  # fmt: skip
    assert "Research" not in [_text(t.children[1]) for t in tabs]


def test_training_ground_uses_the_same_four_stages():
    txt = _text(training_pt.topic_together())
    for _, name, meaning in stages.STAGES:
        assert name in txt and meaning in txt
    steps = _find(html.Div(training_pt.topic_together()),
                  lambda c: str(getattr(c, "className", "")).split()[:1] == ["tg-step"])  # fmt: skip
    assert [_text(s.children[0]) for s in steps] == [f"{i} {n}" for i, (_, n, _) in
                                                     enumerate(stages.STAGES, 1)]  # fmt: skip


def test_training_ground_limited_improvement_wording():
    txt = _text(training_pt.topic_together())
    assert "When a team improves but its score barely moves" in txt
    assert "moved by only +0.2: a limited improvement" in txt
    assert "When a stronger team's score falls" not in txt


def test_summary_says_whose_probabilities_are_shown(demo):
    r, _, _ = demo.detail(D.MAIN)
    model = _text(lab.summary_content(r, "1X2", None))
    assert "Model probabilities" in model and "No adjustments" in model
    assert "Your View" not in model  # no duplicate Your View while it equals the model
    st = lab.normalise_state({"cats": {"squad": {"home": 0.2, "away": 0}}})
    mine = _text(lab.summary_content(r, "1X2", st))
    assert "Your View probabilities" in mine and "Adjusted by you" in mine
    est = lab.user_estimates(r, st)
    p = gm.markets(est["home"], est["away"])
    assert f"{p['home'] * 100:.1f}%" in mine  # the same calculation as Evaluate and Decide
    assert "Both teams to score" in _text(lab.summary_content(r, "BTTS", st))


def test_power_and_tempo_card_is_in_identify(demo):
    app = create_app(demo)
    out = _update_detail(app)({"fixture": D.MAIN, "ctx": "research"}, "1X2", "/lab", [],
                              None, {})  # fmt: skip
    body = out[0]
    identify = next(p for p in body.children[2].children if p.id == "lab-p-identify")
    assert _find(identify, lambda c: getattr(c, "id", None) == "pt-card")
    # (a newly opened match starting on Identify needs a real request: browser test)
    # the same match after a market change keeps the stage the user chose
    again = _update_detail(app)({"fixture": D.MAIN, "ctx": "research"}, "BTTS", "/lab", [],
                                {"fixture": D.MAIN, "ctx": "research"}, {}, "decide")  # fmt: skip
    assert again[8] is no_update
    decide = [p for p in again[0].children[2].children if p.id == "lab-p-decide"][0]
    assert decide is not None


def test_decision_neutrality_in_every_state(demo):
    r, ov, off = demo.detail(D.MAIN)
    for st in (None, lab.normalise_state({"manual": {"home": 0.6, "away": 0}})):
        d = lab.render_detail(r, ov, off, "1X2", demo, st)
        t = _text(L.panel(d, "decide"))
        assert "Making no selection is always a valid decision" in t
        assert "not a recommendation" in t or "No positive estimated EV" in t
    # no starting point (State C): still neutral, no adjustments
    c = dict(r, goal_model={"available": False, "message": "No estimate."})
    d = lab.render_detail(c, None, off, "1X2", demo, None)
    assert "Making no selection is always a valid decision" in _text(L.panel(d, "decide"))
    assert "Adjustments need a model baseline" in _text(L.panel(d, "evaluate"))
    # nothing on the page can select an outcome by itself (the challenge panel is
    # separate and needs an explicit click; no element here is a selection control)
    assert not _find(d, lambda c: "labpick" in str(getattr(c, "id", "")))


def test_no_lucy_interface_yet(demo):
    r, ov, off = demo.detail(D.MAIN)
    d = lab.render_detail(r, ov, off, "1X2", demo)
    assert "Lucy" not in _text(d)  # CP9.6-D/E not started


def test_demo_store_reconciles_with_the_worked_example(demo):
    r, _, _ = demo.detail(D.MAIN)
    w = ex.worked_example()
    assert r["goal_model"]["estimated_goals"]["home"] == pytest.approx(w["lambda_home"], 1e-12)
    assert r["goal_model"]["estimated_goals"]["away"] == pytest.approx(w["lambda_away"], 1e-12)


# ---------------------------------------------------------------- browser
BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of [390, 768, 1280]) {
    const p = await (await b.newContext({ viewport: { width: w, height: 900 } })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const r = {};
    const overflow = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    const visible = () => p.evaluate(() => [...document.querySelectorAll('.lab-panel')]
      .filter(e => e.offsetParent !== null).map(e => e.id.replace('lab-p-', '')));
    const summary = async () => (await p.locator('#lab-summary').innerText()).toLowerCase();
    const tab = async (k) => { await p.locator('.lab-tab.t-' + k).click();
      await p.waitForFunction((k) => document.getElementById('lab-page').className.includes('stage-' + k), k); };
    const shot = async (name) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/stage_${name}_${w}.png`, fullPage: true }); };
    await p.goto(BASE + 'lab?fixture=' + MAIN + '&ctx=research');
    await p.waitForSelector('#pt-card .js-plotly-plot');
    await p.waitForTimeout(600);
    r.first = await visible();
    r.tabsFit = await p.evaluate(() => [...document.querySelectorAll('.lab-tab')]
      .every(t => t.getBoundingClientRect().right <= window.innerWidth + 1));
    r.overflow = { identify: await overflow() };
    await shot('identify');
    // Investigate
    await tab('investigate'); r.overflow.investigate = await overflow(); await shot('investigate');
    // Evaluate: two quick + presses on Squad & Availability (home)
    await tab('evaluate');
    const inc = p.locator('[id*="cat-inc"][id*="squad"][id*="home"]');
    await inc.click(); await inc.click();
    await p.waitForFunction(() => document.querySelector('#lab-summary').innerText.toLowerCase().includes('your view probabilities'));
    r.boxAfter = await p.locator('input[id*="cat-adj"][id*="squad"][id*="home"]').inputValue();
    r.summaryAdjusted = await summary();
    r.pp = (await p.locator('#lab-output').innerText()).includes('Change (pp)');
    r.overflow.evaluate = await overflow(); await shot('evaluate');
    // Decide: Yours in the comparison; the challenge panel and reference only here
    await tab('decide');
    r.decide = await p.locator('#lab-compare').innerText();
    r.referenceVisible = await p.locator('#detail-reference').evaluate(e => e.offsetParent !== null);
    r.overflow.decide = await overflow(); await shot('decide');
    // a market change keeps the stage and the adjustments
    await p.locator('#lab-market label', { hasText: 'Both Teams' }).click();
    await p.waitForFunction(() => document.querySelector('.match-meta').innerText.includes('Both teams'));
    r.afterMarket = { stage: await visible(), summary: await summary() };
    // back to Identify: the previously hidden charts are laid out to their panels
    await tab('identify'); await p.waitForTimeout(400);
    r.chartsFit = await p.evaluate(() => [...document.querySelectorAll('#lab-p-identify .js-plotly-plot')]
      .filter(g => g.offsetParent !== null).every(g => {
        const s = g.querySelector('.main-svg'); const pw = g.parentElement.getBoundingClientRect().width;
        return s && s.getBoundingClientRect().width > 100 && s.getBoundingClientRect().width <= pw + 1; }));
    r.referenceHiddenOutsideDecide = await p.locator('#detail-reference').evaluate(e => e.offsetParent === null);
    // keyboard: arrow keys move between stages
    await p.locator('.lab-tab.t-identify').focus(); await p.keyboard.press('ArrowRight');
    await p.waitForFunction(() => document.getElementById('lab-page').className.includes('stage-investigate'));
    r.keyboard = await visible();
    // another match: starts on Identify with its own (empty) Your View - nothing carried over
    await p.evaluate((u) => { history.pushState({}, '', u); dispatchEvent(new PopStateEvent('popstate')); },
                     '/lab?fixture=' + OTHER + '&ctx=research');
    await p.waitForFunction(() => document.querySelector('.detail-header h2').innerText.startsWith('Glenmoor'));
    await p.waitForTimeout(300);
    r.other = { stage: await visible(), summary: await summary() };
    // and back: the first match's adjustments are restored
    await p.evaluate((u) => { history.pushState({}, '', u); dispatchEvent(new PopStateEvent('popstate')); },
                     '/lab?fixture=' + MAIN + '&ctx=research');
    await p.waitForFunction(() => document.querySelector('.detail-header h2').innerText.startsWith('Brookvale'));
    await p.waitForTimeout(300);
    r.back = await summary();
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_browser_four_stages_at_three_widths(demo):
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    port = _free_port()
    srv = make_server("127.0.0.1", port, create_app(demo).server, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    shots = os.environ.get("DISKI9_SHOTS", "")
    head = (f"const BASE = 'http://127.0.0.1:{port}/'; const MAIN = {D.MAIN}; "
            f"const OTHER = {D.OTHER}; const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + BROWSER], capture_output=True, text=True,
                             timeout=400)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        srv.shutdown()
    assert out["errors"] == []
    for w, r in out["widths"].items():
        assert r["first"] == ["identify"], (w, r)
        assert r["tabsFit"], w
        assert all(v <= 0 for v in r["overflow"].values()), (w, r["overflow"])
        assert r["boxAfter"] == "0.10", (w, r)  # both quick steps applied
        assert "your view probabilities" in r["summaryAdjusted"], w
        assert r["pp"], w
        assert "Yours" in r["decide"] and "Making no selection" in r["decide"], w
        assert r["referenceVisible"] and r["referenceHiddenOutsideDecide"], w
        assert r["afterMarket"]["stage"] == ["decide"], (w, r)
        assert "your view probabilities" in r["afterMarket"]["summary"], w
        assert r["chartsFit"], w
        assert r["keyboard"] == ["investigate"], w
        assert r["other"]["stage"] == ["identify"], (w, r["other"])
        assert "model probabilities" in r["other"]["summary"], (w, r["other"])  # its own view
        assert "your view probabilities" in r["back"], w  # restored, never lost or crossed
