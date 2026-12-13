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


# ---------------------------------------------------- CP9.6-B/C final UI refinements
def test_scoreline_grid_and_reconciliation_form_one_section(demo):
    from diski9.app import scoreline

    r, _, _ = demo.detail(D.MAIN)
    lh, la = r["goal_model"]["estimated_goals"]["home"], r["goal_model"]["estimated_goals"]["away"]
    sec = scoreline.section("Brookvale", "Ashford", lh, la)
    pair = _find(sec, lambda c: getattr(c, "className", "") == "sc-pair")
    assert len(pair) == 1
    grid_col, recon_col = pair[0].children
    assert "sc-col-grid" in grid_col.className and "sc-col-recon" in recon_col.className
    assert _find(grid_col, lambda c: "sc-grid" in str(getattr(c, "className", "")))
    assert _find(recon_col, lambda c: "sc-recon" in str(getattr(c, "className", "")))
    t = _text(sec)
    assert t.count("Displayed percentages may not add up exactly due to rounding") == 1
    assert "-0.0%" not in t  # a float residue is shown as 0.0%
    # still inside the collapsed model calculation in Identify (not visible by default)
    d = lab.render_detail(r, *demo.detail(D.MAIN)[1:], "1X2", demo)
    calc = [c for c in _find(L.panel(d, "identify"), lambda c: isinstance(c, html.Details))
            if _text(c.children[0]) == "How it's calculated"]  # fmt: skip
    assert len(calc) == 1 and not getattr(calc[0], "open", False)
    assert _find(calc[0], lambda c: getattr(c, "className", "") == "sc-section")


def test_investigate_cards_share_one_layout_and_matches_are_separate(demo):
    r, ov, off = demo.detail(D.MAIN)
    inv = L.panel(lab.render_detail(r, ov, off, "1X2", demo), "investigate")
    for cls in ("inv-positions", "inv-h2h"):
        card = _find(inv, lambda c, k=cls: k in str(getattr(c, "className", "")).split())[0]
        kinds = [str(getattr(k, "className", "")) for k in card.children]
        assert "ml-card-title" in kinds[0] and "card-sub" in kinds[1] and "card-foot" in kinds[-1]
    h2h = _text(_find(inv, lambda c: "inv-h2h" in str(getattr(c, "className", "")).split())[0])
    assert "Last 5 meetings" in h2h and "older" in h2h and "'Older': more than one season" in h2h
    form = _find(inv, lambda c: "inv-form" in str(getattr(c, "className", "")).split())[0]
    titles = [_text(c.children[0]) for c in form.children if isinstance(c, html.Details)]
    # CP9.6-D: the Form Score "Calculation and detail" is retired; the match list stays
    assert titles == ["Matches used for recent form"]


def test_stage_navigation_bar(demo):
    r, ov, off = demo.detail(D.MAIN)
    d = lab.render_detail(r, ov, off, "1X2", demo)
    nav = _find(d.children[L.STICKY], lambda c: getattr(c, "className", "") == "lab-nav")[0]
    assert _text(nav.children[0]) == "Analyse this match"
    tabs = _find(nav, lambda c: getattr(c, "role", None) == "tab")
    icons = [_find(t, lambda c: "ic-" in str(getattr(c, "className", "")))[0].className
             for t in tabs]  # fmt: skip
    assert [i.split()[1] for i in icons] == [f"ic-{stages.ICONS[k]}" for k in stages.KEYS]
    assert all(getattr(t, "type", None) == "button" for t in tabs)  # real buttons


def test_write_back_never_returns_a_box_the_server_agrees_with():
    from diski9.app.app import _write_back, triggered_edits

    out = _write_back(
        {"ctx-home": "0.00", "lab-home-input": "1.51", "ctx-away": "-0,4"},
        {"ctx-home": "0.00", "lab-home-input": "1.56", "ctx-away": "-0.40"},
    )
    assert out == {"ctx-home": no_update, "lab-home-input": "1.56", "ctx-away": "-0.40"}
    trig = [{"prop_id": '{"cat":"squad","side":"home","type":"cat-adj"}.value', "value": "0.10"},
            {"prop_id": "ctx-home.value", "value": "+0.05"},
            {"prop_id": '{"k":0,"type":"lab-gate"}.data', "value": 1}]  # fmt: skip
    assert triggered_edits(trig) == [({"cat": "squad", "side": "home", "type": "cat-adj"},
                                      "0.10"), ("ctx-home", "+0.05")]  # fmt: skip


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
    // the scoreline grid and the market totals: side by side on desktop, stacked on phones
    const calc = p.locator('#lab-p-identify details.acc', { hasText: "How it's calculated" }).first();
    await calc.locator('summary').focus(); await p.keyboard.press('Enter');  // keyboard opens it
    r.calcOpen = await calc.evaluate(d => d.open);
    r.scPair = await p.evaluate(() => { const [g, m] = document.querySelectorAll('.sc-pair > .sc-col');
      const a = g.getBoundingClientRect(), b = m.getBoundingClientRect();
      return { side: b.left >= a.right - 1, stacked: b.top >= a.bottom - 1 }; });
    r.overflow.scoreline = await overflow();
    await shot('scoreline');
    await calc.locator('summary').click();
    // Investigate
    await tab('investigate'); r.overflow.investigate = await overflow(); await shot('investigate');
    const heights = (sel) => p.evaluate((sel) => [...document.querySelectorAll(sel)]
      .map(e => Math.round(e.getBoundingClientRect().height)), sel);
    r.invHeights = await heights('#lab-p-investigate .inv-positions, #lab-p-investigate .inv-h2h');
    // Evaluate: two quick + presses on Squad & Availability (home)
    await tab('evaluate');
    const inc = p.locator('[id*="cat-inc"][id*="squad"][id*="home"]');
    await inc.click(); await inc.click();
    await p.waitForFunction(() => document.querySelector('#lab-summary').innerText.toLowerCase().includes('your view probabilities'));
    r.boxAfter = await p.locator('input[id*="cat-adj"][id*="squad"][id*="home"]').inputValue();
    // screenshots show the settled state: Your View has caught up with both steps
    await p.waitForFunction(() => document.querySelector('#lab-output').innerText.includes('+0.10'));
    r.summaryAdjusted = await summary();
    r.pp = (await p.locator('#lab-output').innerText()).includes('Change (pp)');
    r.overflow.evaluate = await overflow(); await shot('evaluate');
    r.evalHeights = await heights('#lab-p-evaluate .adj-card, #lab-p-evaluate .view-card');
    // rapid edits across several boxes all converge: inputs, Your View and the summary
    const tac = p.locator('[id*="cat-inc"][id*="tactics"][id*="away"]');
    for (let i = 0; i < 3; i++) await inc.click();       // squad (home) 0.10 -> 0.25
    for (let i = 0; i < 3; i++) await tac.click();       // tactics (away) 0.15
    await p.locator('[id*="cat-dec"][id*="tactics"][id*="away"]').click();  // 0.10
    await p.locator('#ctx-home-inc').click();            // context (home) +0.05
    await p.waitForTimeout(2500);
    r.converged = {
      squad: await p.locator('input[id*="cat-adj"][id*="squad"][id*="home"]').inputValue(),
      tactics: await p.locator('input[id*="cat-adj"][id*="tactics"][id*="away"]').inputValue(),
      ctx: await p.locator('#ctx-home').inputValue(),
      goals: [await p.locator('#lab-home-input').inputValue(), await p.locator('#lab-away-input').inputValue()],
      built: (await p.locator('#lab-output table').first().innerText()).replace(/\s+/g, ' '),
      summary: (await summary()).replace(/\s+/g, ' '),
    };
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
    // ... recording every frame: the new match never shows the previous stage (no flash)
    await p.evaluate(() => { window.__frames = []; const tick = () => {
      const h = document.querySelector('.detail-header h2');
      window.__frames.push([h ? h.innerText.slice(0, 8) : '', [...document.querySelectorAll('.lab-panel')]
        .filter(e => e.offsetParent !== null).map(e => e.id.replace('lab-p-', '')).join()]);
      if (window.__frames.length < 600) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
    await p.evaluate((u) => { history.pushState({}, '', u); dispatchEvent(new PopStateEvent('popstate')); },
                     '/lab?fixture=' + OTHER + '&ctx=research');
    await p.waitForFunction(() => document.querySelector('.detail-header h2').innerText.startsWith('Glenmoor'));
    await p.waitForTimeout(300);
    r.other = { stage: await visible(), summary: await summary() };
    r.newMatchFrames = await p.evaluate(() => [...new Set(window.__frames
      .filter(f => f[0].startsWith('Glenmoor')).map(f => f[1]))]);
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
        # CP9.6-B/C final refinements
        assert r["calcOpen"], w  # the expander opens from the keyboard
        assert r["scPair"]["side"] == (w == "1280"), (w, r["scPair"])  # side by side on desktop
        assert r["scPair"]["stacked"] == (w != "1280"), (w, r["scPair"])
        if w == "1280":  # equal heights side by side; natural heights when stacked
            assert len(set(r["invHeights"])) == 1 and len(set(r["evalHeights"])) == 1, (w, r)
        c = r["converged"]  # every rapid edit applied, and every display agrees
        assert (c["squad"], c["tactics"], c["ctx"]) == ("0.25", "0.10", "+0.05"), (w, c)
        assert c["goals"] == ["1.81", "1.48"], (w, c)
        assert "Other categories +0.25 +0.10" in c["built"], (w, c)
        assert "Match context +0.05 0.00" in c["built"], (w, c)
        assert "Your estimated goals 1.81 1.48" in c["built"], (w, c)
        assert "1.81 – 1.48" in c["summary"], (w, c)
        assert r["newMatchFrames"] == ["identify"], (w, r["newMatchFrames"])  # no flash
