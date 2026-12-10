"""CP9.6-B/C in a real browser at 390, 768 and 1280 px (Playwright for Node).

The full Power & Tempo card is rendered from the Example League view model in a small
Dash page using the application's own stylesheets, scripts and client-side toggles
(the synthetic test store is too small for league-relative scores; the integration
with Match Lab is covered by ``test_cp96_power_tempo_ui``). Training Ground runs in the
real application. ``DISKI9_SHOTS`` saves screenshots for review.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading

import pytest
from dash import Dash, html

from diski9.app import power_tempo as pt
from diski9.app.app import ASSETS

from .test_app import _free_port, data, populated  # noqa: F401 - fixtures
from .test_cp96_power_tempo_ui import vm_a  # noqa: F401 - fixture

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not available")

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
    const shot = async (name, sel) => { if (!SHOTS) return;
      if (sel) await (await p.$(sel)).screenshot({ path: `${SHOTS}/cp96_${name}_${w}.png` });
      else await p.screenshot({ path: `${SHOTS}/cp96_${name}_${w}.png`, fullPage: true }); };
    const overflow = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    // ---- the card
    await p.goto(CARD);
    await p.waitForSelector('#pt-card .js-plotly-plot');
    await p.waitForTimeout(500);
    r.cardOverflow = await overflow();
    r.teams = await p.locator('.pt-team').count();
    r.graphs = await p.locator('#pt-card .js-plotly-plot').count();
    const vis = (sel) => p.locator(sel).evaluate(e => e.offsetParent !== null);
    r.tempoChartVisible = await vis('.pt-hist-tempo');
    r.toggleVisible = await vis('#pt-history-metric');
    if (r.toggleVisible) {
      await p.locator('#pt-history-metric label', { hasText: 'Tempo' }).click();
      await p.waitForFunction(() => document.getElementById('pt-history').className.includes('show-tempo'));
      r.afterToggle = [await vis('.pt-hist-power'), await vis('.pt-hist-tempo')];
      await p.waitForTimeout(400);
      r.tempoChartFits = await p.evaluate(() => {   // the shown chart is resized to its panel
        const panel = document.querySelector('.pt-hist-tempo');
        const svg = panel.querySelector('.main-svg');
        return svg.getBoundingClientRect().width <= panel.getBoundingClientRect().width + 1;
      });
    }
    // unused space below the scatter (desktop: beside the taller history panel)
    r.scatterGap = await p.evaluate(() => {
      const panel = document.querySelector('.pt-charts > .pt-panel');
      const used = [...panel.children].reduce((t, c) => t + c.getBoundingClientRect().height, 0);
      return Math.round(panel.getBoundingClientRect().height - used);
    });
    await shot('card', '#pt-card');
    // help: keyboard opens the popover (no hover needed)
    const help = p.locator('.pt-head details.info > summary');
    await help.focus(); await p.keyboard.press('Enter');
    r.helpOpen = await p.locator('.pt-head details.info').evaluate(d => d.open);
    r.helpText = (await p.locator('.pt-head .info-pop').innerText()).slice(0, 60);
    await shot('help', '#pt-card');
    await p.keyboard.press('Enter');
    // every level-3 section opens, table sort switches, nothing overflows
    for (const s of await p.locator('details.pt-more > summary').all()) await s.click();
    await p.locator('#pt-table-sort label', { hasText: 'Tempo' }).click();
    await p.waitForFunction(() => document.getElementById('pt-table').className.includes('sort-tempo'));
    r.firstByTempo = await p.locator('#pt-table .pt-sort-tempo tbody tr td').first().innerText();
    r.openOverflow = await overflow();
    await shot('card_open', '#pt-card');
    // ---- Training Ground (real application)
    await p.goto(BASE + 'learn#tg-power-tempo');
    await p.waitForSelector('#tg-power-tempo');
    r.cards = await p.locator('details.tg-card').count();
    r.chips = await p.locator('.tg-jump').count();
    r.opened = await p.evaluate(() => [...document.querySelectorAll('details.tg-card')].filter(d => d.open).map(d => d.id));
    for (const s of await p.locator('#tg-power-tempo details.tg-level > summary').all()) await s.click();
    await p.waitForTimeout(400);
    r.worked = await p.locator('#tg-worked-example').count();
    r.tgOverflow = await overflow();
    await shot('training_topic9', '#tg-power-tempo');
    // an old link to the former Tempo topic opens the combined topic at its Tempo part
    await p.goto('about:blank'); await p.goto(BASE + 'learn#tg-tempo');
    await p.waitForFunction(() => { const d = document.getElementById('tg-power'); return d && d.open; });
    r.tempoLink = await p.evaluate(() => ({ open: [...document.querySelectorAll('details.tg-card')].filter(d => d.open).map(d => d.id),
      top: Math.round(document.getElementById('tg-tempo').getBoundingClientRect().top) }));
    out.widths[w] = r;
    await ctx.close();
  }
  await b.close();
  console.log(JSON.stringify(out));
})();
"""


def _card_server(vm):
    app = Dash(__name__, assets_folder=str(ASSETS), title="CP9.6 card")
    app.layout = html.Div(html.Div(pt.card(vm), className="detail"), className="page")
    pt.register(app)
    return app.server


def test_card_and_training_ground_at_three_widths(data, vm_a):  # noqa: F811
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    from diski9.app import create_app

    servers = []
    ports = []
    for wsgi in (create_app(data).server, _card_server(vm_a)):
        port = _free_port()
        srv = make_server("127.0.0.1", port, wsgi, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        ports.append(port)
    head = (f"const BASE = 'http://127.0.0.1:{ports[0]}/'; "
            f"const CARD = 'http://127.0.0.1:{ports[1]}/'; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + BROWSER], capture_output=True, text=True,
                             timeout=300)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        for s in servers:
            s.shutdown()
    assert out["errors"] == []
    for w, r in out["widths"].items():
        assert r["cardOverflow"] == r["openOverflow"] == r["tgOverflow"] == 0, (w, r)
        assert r["teams"] == 2 and r["graphs"] == 3, (w, r)
        assert r["helpOpen"] and "league-relative" in r["helpText"], (w, r)
        assert r["firstByTempo"] == "Glenmoor", (w, r)  # highest Tempo in the Example League
        assert r["cards"] == 9 and r["chips"] == 3, (w, r)  # nine topics, three levels
        assert r["tempoLink"]["open"] == ["tg-power"], (w, r)
        assert 0 <= r["tempoLink"]["top"] < 300, (w, r)  # scrolled to the Tempo part
        assert r["opened"] == ["tg-power-tempo"], (w, r)
        assert r["worked"] == 0, (w, r)  # worked example removed (owner review 3)
        assert r["scatterGap"] < 90, (w, r)  # scatter balances the history charts
        if w == "390":  # phone: one history chart at a time, switched by the toggle
            assert r["toggleVisible"] and not r["tempoChartVisible"], r
            assert r["afterToggle"] == [False, True], r
            assert r["tempoChartFits"], r
        else:  # wider screens show both history charts and no toggle
            assert not r["toggleVisible"] and r["tempoChartVisible"], (w, r)


SWITCH = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  // CP9.6-B/C: the card lives in the Identify stage with the model estimate; the bookmaker
  // reference is shown with Decide
  const layout = () => p.evaluate(() => {
    const idf = document.getElementById('lab-p-identify'), pt = document.getElementById('pt-card');
    const bk = [...document.querySelectorAll('#detail-reference .card')].find(e => e.textContent.startsWith('Bookmaker'));
    return { lab: !!(idf && idf.querySelector('.card.lab')), pt: !!pt, bookmaker: !!bk,
             inIdentify: !!(idf && pt && idf.contains(pt)),
             stage: document.getElementById('lab-page').className.match(/stage-(\w+)/)?.[1] || null,
             visible: !!(pt && pt.offsetParent !== null) };
  });
  await p.goto(BASE + 'lab?fixture=' + A + '&ctx=research');
  await p.waitForSelector('#pt-card');
  const first = { text: await p.locator('#pt-card').innerText(), head: await p.locator('.detail-header h2').innerText(), layout: await layout() };
  // on another stage, then in-app navigation to another fixture (no reload)
  await p.locator('.lab-tab.t-decide').click();
  await p.waitForFunction(() => document.getElementById('lab-page').className.includes('stage-decide'));
  const decide = await layout();
  await p.evaluate((u) => { window.history.pushState({}, '', u); window.dispatchEvent(new PopStateEvent('popstate')); },
                   '/lab?fixture=' + B + '&ctx=research');
  await p.waitForFunction((h) => document.querySelector('.detail-header h2').innerText !== h, first.head);
  await p.waitForTimeout(300);
  const second = { text: await p.locator('#pt-card').innerText(), head: await p.locator('.detail-header h2').innerText(), layout: await layout() };
  console.log(JSON.stringify({ first, decide, second, errs }));
  await b.close();
})();
"""


def test_real_match_lab_route_and_fixture_switch_without_stale_card(tmp_path):
    """The card is part of the normal /lab route (not only the preview harness), sits in
    the Identify stage with the model estimate, and switching fixture in the app replaces
    it with the new fixture's card (no stale ratings)."""
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    from . import football_tools_store as S

    path = tmp_path / "store.sqlite"
    S.build(path)
    store_data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: S.NOW)
    port = _free_port()
    srv = make_server("127.0.0.1", port, create_app(store_data).server, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    head = f"const BASE = 'http://127.0.0.1:{port}/'; const A = {S.FIX_A}; const B = {S.FIX_PSL};\n"
    try:
        res = subprocess.run(["node", "-e", head + SWITCH], capture_output=True, text=True,
                             timeout=180)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        srv.shutdown()
    assert out["errs"] == []
    first, second = out["first"], out["second"]
    assert first["layout"] == {"lab": True, "pt": True, "bookmaker": True, "inIdentify": True,
                               "stage": "identify", "visible": True}  # fmt: skip
    assert out["decide"]["stage"] == "decide" and not out["decide"]["visible"]  # other stage
    assert second["head"] != first["head"] and "Kaizer Chiefs" in second["head"]
    assert "20 eligible matches this season (currently 12)" in second["text"]
    assert second["text"] != first["text"] and "Early-season" not in second["text"]
    assert second["layout"]["pt"] and second["layout"]["lab"] and second["layout"]["inIdentify"]
    # a newly opened match starts on Identify, its card shown
    assert second["layout"]["stage"] == "identify" and second["layout"]["visible"]
