# ruff: noqa: F811  (pytest fixtures imported from test_app are used as arguments)
"""Detail layout. CP9.6-B/C: the four stages (Identify, Investigate, Evaluate, Decide)
replace Sections A-D; the Bookmaker Market Reference card follows (shown with Decide)."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time

import pytest
from dash import html

from diski9.app import create_app
from diski9.app.views import render_detail

from . import lab_layout as L
from .test_app import (  # noqa: F401
    EPL_FIX,
    PSL_FIX,
    _find,
    _free_port,
    _text,
    data,
    payload,
    populated,
)

MARKETS = ("1X2", "BTTS", "OU25")


def cards(d):
    """(stage panels, bookmaker reference card)."""
    return d.children[L.PANELS], L.reference(d)


def card_titles(panel):
    return [
        _text(h) for h in _find(panel, lambda c: getattr(c, "className", "") == "ml-card-title")
    ]


@pytest.mark.parametrize("market", MARKETS)
def test_match_lab_then_bookmaker_card_in_every_market(data, market):
    r, ov, official = data.detail(EPL_FIX, "overall")
    d = render_detail(r, ov, official, market, data)
    panels, market_card = cards(d)
    assert [p.id for p in panels.children] == [
        "lab-p-identify", "lab-p-investigate", "lab-p-evaluate", "lab-p-decide"]  # fmt: skip
    tabs = [
        _text(t) for t in _find(d.children[L.STICKY], lambda c: getattr(c, "role", "") == "tab")
    ]
    assert [t.split()[0] for t in tabs] == ["Identify", "Investigate", "Evaluate", "Decide"]
    assert " ".join(_text(L.panel(d, "identify")).split()).startswith("Model estimate")
    assert _text(market_card).startswith(
        "Bookmaker Market Reference Market-implied probabilities are derived from bookmaker "
        "prices, not Diski 9 predictions."
    )
    # context lives in Investigate (visible cards); nothing duplicated in the odds card
    titles = [t.split(" (")[0] for t in card_titles(L.panel(d, "investigate"))]
    assert titles[0] == "Recent form" and "Head-to-head" in titles and "League positions" in titles
    if market != "1X2":
        assert any(t.startswith("Recent ") and "record" in t for t in titles)
    assert not _find(
        market_card, lambda c: getattr(c, "className", "") == "acc-group context-group"
    )
    assert len(d.children) == 4  # heading, summary + tabs, stage panels, bookmaker card


def test_baseline_shows_estimated_goals_and_selected_market(data):
    r, ov, official = data.detail(EPL_FIX, "overall")
    g = r["goal_model"]
    for market, labels in (
        ("1X2", ["Home win", "Draw", "Away win"]),
        ("BTTS", ["Yes", "No"]),
        ("OU25", ["Over 2.5", "Under 2.5"]),
    ):
        base = L.panel(render_detail(r, ov, official, market, data), "identify").children[0]
        t = _text(base)
        assert f"{g['estimated_goals']['home']:.2f} estimated goals" in t
        assert f"{g['estimated_goals']['away']:.2f} estimated goals" in t
        bars = _find(base, lambda c: getattr(c, "className", "") == "bar-label")
        assert [_text(b) for b in bars] == labels


def test_calculation_details_preserved(data):
    r, ov, official = data.detail(EPL_FIX, "overall")
    lab, _ = cards(render_detail(r, ov, official, "1X2", data))
    text = _text(lab)  # every stage panel
    for phrase in (
        "Won · drawn · lost",
        "Points part = 2.5 × points ÷ 3N",
        "Goal-difference part",
        "Diski Form Score (0–5)",
        "Only matches played before kickoff",
        "Strength (1.00 = league average)",
        "Goal tempo (1.00 = league average)",
        "Poisson distribution",
        "Goal Model 1.1",
    ):
        assert phrase in text, phrase
    b = r["teams"]["home"]["form"]["breakdown"]
    assert f"2.5 × {b['points']}/{b['max_points']} = {b['points_component_display']}" in text
    btts, _ = cards(render_detail(r, ov, official, "BTTS", data))
    t = _text(btts)
    assert "League BTTS baseline" in t and "current-season matches in this competition" in t


def test_form_tiles_and_results_in_matches_used(data):
    r, ov, official = data.detail(EPL_FIX, "overall")
    d = render_detail(r, ov, official, "1X2", data)
    form = _find(L.panel(d, "investigate"),
                 lambda c: "inv-form" in str(getattr(c, "className", "")))[0]  # fmt: skip
    assert _text(form.children[0]).startswith("Recent form")
    tiles = _find(form, lambda c: getattr(c, "className", "") == "tiles")[0].children
    for tile in tiles:
        assert "out of 5" in _text(tile) and "/ 5" not in _text(tile)
    matches = [
        a
        for a in _find(form, lambda c: isinstance(c, html.Details))
        if _text(a.children[0]) == "Matches used for recent form"
    ][0]
    tables = _find(matches, lambda c: isinstance(c, html.Table))
    assert len(tables) == 2
    for side, table in zip(("home", "away"), tables, strict=True):
        badges = [
            _text(b)
            for b in _find(table, lambda c: str(getattr(c, "className", "")).startswith("res res-"))
        ]
        assert badges == r["teams"][side]["form"]["sequence"].split("-")


def test_psl_market_card_is_small_and_honest(data):
    r, ov, official = data.detail(PSL_FIX, "overall")
    for market in MARKETS:
        d = render_detail(r, ov, official, market, data)
        _, card = cards(d)
        assert "compact" in card.className
        assert "No bookmaker odds are available for the PSL" in _text(card)
        odds_part = _text(card)  # the reference card holds no comparison now
        assert "%" not in odds_part and "bookmaker group" not in odds_part
        decide = _text(L.panel(d, "decide"))  # the comparison moved to Decide
        assert "Market data unavailable" in decide
        assert "no bookmaker prices to compare with" in decide


BROWSER = """
const { chromium, devices } = require('playwright');
const visible = (p) => p.evaluate(() =>
  [...document.querySelectorAll('.lab-panel')].filter(e => e.offsetParent !== null).map(e => e.id));
(async () => {
  const b = await chromium.launch();
  const out = {};
  const views = [['desktop', { viewport: { width: 1400, height: 1000 } }],
                 ['phone', devices['iPhone 13']]];
  for (const [name, opts] of views) {
    const ctx = await b.newContext(opts);
    const p = await ctx.newPage();
    await p.goto(BASE);  // CP3A-3: the research list (Portfolio Build)
    await p.waitForSelector('tr.row, .fx-card', { timeout: 20000, state: 'attached' });
    if (name === 'desktop') await p.locator('tr.row').first().click();
    else await p.locator('.fx-card').first().tap();
    await p.waitForSelector('.lab-tabs', { timeout: 20000 });
    const r = {};
    r.tabs = await p.evaluate(() => [...document.querySelectorAll('.lab-tab b')].map(b => b.innerText));
    r.first = await visible(p);  // a newly opened match starts on Identify
    await p.locator('.lab-tab.t-investigate').click();
    r.investigate = await visible(p);
    r.cards = await p.evaluate(() => [...document.querySelectorAll('#lab-p-investigate .ml-card-title')]
      .filter(e => e.offsetParent !== null).map(e => e.innerText));
    r.closedAccordions = await p.evaluate(() =>
      document.querySelectorAll('#lab-p-investigate .inv-grid > details').length);
    // keyboard: arrow keys move between the stage tabs
    await p.locator('.lab-tab.t-investigate').focus(); await p.keyboard.press('ArrowRight');
    await p.waitForFunction(() => document.querySelector('#lab-p-evaluate').offsetParent !== null,
                            null, { timeout: 5000 }).catch(() => {});
    r.keyboard = await visible(p);
    await p.locator('.lab-tab.t-decide').click();
    r.titles = await p.evaluate(() =>
      [...document.querySelectorAll('.detail-ref .card-head h3')].filter(e => e.offsetParent !== null).map(h => h.innerText));
    r.tabHeight = await p.locator('.lab-tab').first().evaluate(e => e.getBoundingClientRect().height);
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out[name] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_browser_lab_stages_and_mobile(data):
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    port = _free_port()
    server = make_server("127.0.0.1", port, create_app(data).server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        time.sleep(0.5)
        script = f"const BASE = 'http://127.0.0.1:{port}/';\n" + BROWSER
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=180)
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
        for name in ("desktop", "phone"):
            r = out[name]
            assert r["tabs"] == ["Identify", "Investigate", "Evaluate", "Decide"]
            assert r["first"] == ["lab-p-identify"] and r["investigate"] == ["lab-p-investigate"]
            assert r["cards"][0].startswith("Recent form") and "Head-to-head" in " ".join(
                r["cards"]
            )
            assert r["closedAccordions"] == 0  # context cards are visible, not collapsed
            assert r["keyboard"] == ["lab-p-evaluate"]
            assert r["titles"] == ["Bookmaker Market Reference"]  # with Decide
            assert r["tabHeight"] >= 44  # comfortable touch target
            assert r["overflow"] <= 0
    finally:
        server.shutdown()
