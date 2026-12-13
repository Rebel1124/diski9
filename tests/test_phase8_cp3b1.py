"""Phase 8 CP3B-1: the Training Ground (route /learn). Content order and anchors, the
worked numbers (reconciled with production code and the accepted CP3B-0 research),
the approved wording safeguards, Home entry points and, in a browser at 390 / 768 /
1280 px, collapsed cards, chip links and direct-link anchors."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.app.challenge import home, pages, training
from diski9.odds.value import edge_pp, expected_value

from .test_app import data, populated  # noqa: F401  (fixtures)
from .test_challenge_ui import jtext

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "research" / "cp3b0" / "results.json"
ORDER = (
    "How Diski 9 works",
    "Understanding odds and probabilities",
    "Combining predictions",
    "Why diversify?",
    "Understanding credit recovery",
    "Understanding Estimated Goals",
    "From goals to match probabilities",
)


def _find(node, pred, out=None):
    out = [] if out is None else out
    if pred(node):
        out.append(node)
    children = getattr(node, "children", None)
    for ch in children if isinstance(children, list | tuple) else [children]:
        if ch is not None and not isinstance(ch, str | int | float):
            _find(ch, pred, out)
    return out


def test_seven_topics_in_the_approved_order_with_unique_anchors():
    # CP9.6-C appended Power & Tempo; the CP9.6-B/C refinement combined Power and Tempo
    # (nine topics) and grouped them in three levels. The seven keep their order and anchors.
    assert tuple(t[1] for t in training.TOPICS)[:7] == ORDER and len(training.TOPICS) == 9
    anchors = [t[0] for t in training.TOPICS]
    assert len(set(anchors)) == 9 and all(a.startswith("tg-") for a in anchors)
    cards = _find(
        training.page(), lambda n: "tg-card" in (getattr(n, "className", "") or "").split()
    )
    assert [c.id for c in cards] == anchors  # the levels keep the topic order 1-9
    assert all(not getattr(c, "open", False) for c in cards)  # collapsed by default
    assert [c.children[0].children[0].children for c in cards] == [str(i) for i in range(1, 10)]
    jumps = _find(training.page(),
                  lambda n: "tg-jump" in (getattr(n, "className", "") or "").split())  # fmt: skip
    assert [j.href for j in jumps] == ["#tg-foundation", "#tg-intermediate", "#tg-advanced"]
    assert not _find(training.page(), lambda n: getattr(n, "className", "") == "tg-chip")
    for _, title, takeaway, _ in training.TOPICS:  # readable when collapsed
        assert title in jtext(training.page()) and takeaway in jtext(training.page())


def test_three_learning_levels_of_three_topics():
    page = training.page()
    levels = _find(page, lambda n: "tg-lvl" in (getattr(n, "className", "") or "").split())
    assert [lv.id for lv in levels] == ["tg-foundation", "tg-intermediate", "tg-advanced"]
    expect = {
        "tg-foundation": ("Foundation", "Learn the fundamentals.", "tg-l1",
                          ["How Diski 9 works", "Understanding odds and probabilities",
                           "Combining predictions"]),
        "tg-intermediate": ("Intermediate", "Develop your analytical skills.", "tg-l2",
                            ["Why diversify?", "Understanding credit recovery",
                             "Understanding Estimated Goals"]),
        "tg-advanced": ("Advanced", "Put your knowledge into practice.", "tg-l3",
                        ["From goals to match probabilities", "Understanding Power & Tempo",
                         "Using Power & Tempo together"]),
    }  # fmt: skip
    for lv in levels:
        name, sub, cls, titles = expect[lv.id]
        t = jtext(lv)
        assert name in t and sub in t and cls in lv.className
        cards = _find(lv, lambda n: "tg-card" in (getattr(n, "className", "") or "").split())
        assert len(cards) == 3
        for card, title in zip(cards, titles, strict=True):
            assert title in jtext(card.children[0]), title
    # an aliased anchor (an old link) resolves to its topic's level
    assert training.level_of("tg-tempo")[0] == "tg-advanced"
    assert training.level_of("tg-odds")[0] == "tg-foundation"
    # no locks, progress, completion or quizzes
    low = jtext(page).lower()
    for word in ("locked", "complete level", "progress", "quiz", "unlock"):
        assert word not in low, word


def test_learn_route_renders_the_training_ground():
    text = jtext(pages.learn_page())
    assert "Training Ground" in text and "Go to Home" in text
    assert all(t in text for t in ORDER)


def test_portfolio_numbers_reconcile_with_the_accepted_research():
    ex = training.portfolio_example()
    r = json.loads(RESULTS.read_text())["exact"]["illustrative"]["0.05"]
    assert ex["B"]["any"] == pytest.approx(r["B"]["p_any_payout"], abs=1e-12)
    assert ex["B"]["recover"] == pytest.approx(r["B"]["p_recover_exposed"], abs=1e-12)
    assert ex["B"]["ahead"] == pytest.approx(r["B"]["p_positive_net"], abs=1e-12)
    assert ex["A"]["any"] == pytest.approx(r["A"]["p_any_payout"], abs=1e-12)
    assert [float(x) for x in ex["payouts"]] == r["B"]["payouts"][:3] == [98.28, 207.85, 481.33]
    assert float(ex["nine_a"]) == r["A"]["payouts"][3] == 40968.72
    assert round(1 / ex["p_nine"], -1) == 650
    assert float(ex["nine_b"]) == r["B"]["payouts"][3] == 4096.87  # B's smaller nine-fold
    assert Decimal("100") not in ex["grosses"]  # break-even is conceptual, not an outcome


def test_topic4_bars_use_percentages_from_production():
    ex = training.portfolio_example()
    text = jtext(html_div(training.topic_diversify()))
    for x, digits in ((ex["A"]["any"], 2), (ex["B"]["any"], 1), (ex["B"]["recover"], 1)):
        assert training.pct(x, digits) in text
    assert [training.pct(ex["A"]["any"], 2),
                                          training.pct(ex["B"]["any"]),
                                          training.pct(ex["B"]["recover"])] == ["0.15%", "43.6%", "15.7%"]  # fmt: skip
    for q in training.EXAMPLE:  # the nine illustrative probabilities in More detail
        assert training.pct(q, 0) in text
    assert "about 1 week in 650" in text and "in 100" not in text


def test_topic5_examples():
    text = jtext(html_div(training.topic_recovery()))
    assert "98.28 credits back - a loss of 1.72" in text
    assert "exactly 100 back - neither a gain nor a loss" in text
    assert "207.85 back - a gain of 107.85" in text


def html_div(children):
    from dash import html

    return html.Div(children)


def test_other_worked_numbers_use_production_definitions():
    assert [training.LADDER_CHANCE**k for k in training.LADDER] == pytest.approx(
        [0.75, 0.5625, 0.421875, 0.31640625, 0.0750847]
    )
    o = training.odds_example()
    assert o["market"] == pytest.approx(0.5) and o["break_even"] == pytest.approx(1 / 1.9)
    v52, v55 = training.view_example()
    assert v52["edge"] == pytest.approx(edge_pp(0.52, 0.5)) == pytest.approx(2.0)
    assert v52["ev"] == pytest.approx(expected_value(0.52, Decimal("1.90")))
    assert v52["ev"] < 0  # a positive edge with a negative EV
    assert v55["edge"] == pytest.approx(5.0) and v55["ev"] == pytest.approx(0.045)
    ls = training.longshot_example()
    assert ls["odds"] == pytest.approx(7.0)
    assert ls["ev_est"] == pytest.approx(0.05) and ls["ev_actual"] == pytest.approx(-0.16)
    fav = ls["favourite"]  # the same 3-point error at short odds moves EV far less
    assert fav["ev_est"] == pytest.approx(0.05) and fav["ev_actual"] == pytest.approx(
        0.0129, abs=1e-4
    )


def test_approved_wording_safeguards():
    text = jtext(training.page())
    for phrase in (
        "independence",  # multiplying chances assumes it
        "hypothetical 5% price disadvantage",  # not an observed margin
        "Break-even probability",
        "market probability",
        "Neither is the true chance",
        "True probability",
        "independent outcomes",  # topic 4's stated assumptions
        "Real matches are not always independent",
        "Partial recovery",
        "Break-even",
        "not an outcome of our example",  # the 100-credit break-even is conceptual
        "at least 100 back, so it includes both break-even and a positive return",
        "rather than giving it up entirely",  # B keeps a smaller nine-fold
        "would pay",
        "average gain or loss you would expect per credit",
        "percentage points (pp)",
        "bigger effect on EV at higher odds",
        "A positive estimated EV does not establish a genuine advantage",
        "some payout is not the same as getting everything back",
        "does not make your predictions better, guarantee a profit or remove the uncertainty",
        # CP9.7 Stage 2b (owner refinement): "your edge" became "your probability difference"
        "A positive probability difference does not automatically beat the margin",
        "Your probability is an estimate, not proof",
        "without risking real money",
        "Virtual credits have no monetary value",
    ):
        assert phrase in text, phrase
    # the portfolio-research ban applies to topics 1-7 (§15.50). CP9.6-C topics 8-10 explain
    # the Power & Tempo standard deviation by owner instruction, but only in expandable
    # Level 2/3 detail (checked in test_cp96_power_tempo_ui)
    lowered = jtext([t[3]() for t in training.TOPICS[:7]]).lower()
    for banned in ("bankroll", "monte carlo", "copula", "standard deviation", "drawdown",
                   "risk-adjusted", "optimis", "5,231", "5,480", "10% a year", "lump"):  # fmt: skip
        assert banned not in lowered, banned  # research kept for Level 2 / 3 (§15.50)
    assert "bankroll" not in text.lower() and "monte carlo" not in text.lower()
    assert "5,000" not in text  # no cumulative research balance in Training Ground


def test_home_entry_points():
    from diski9.challenge.config import A3_432_V1

    rules = pages.how_to_play(False, A3_432_V1)
    links = _find(rules, lambda n: getattr(n, "href", None) == "/learn#tg-how-it-works")
    assert links and "Start with the Training Ground" in jtext(links[0])
    # P8-R4AB-FINAL: the Home cards stay informational (no buttons or links)
    assert _find(home.learn_card(None, 0), lambda n: getattr(n, "href", None)) == []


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
    const shot = async (name, full) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/cp3b1_${name}_${w}.png`, fullPage: !!full }); };
    const openIds = () => p.evaluate(() => [...document.querySelectorAll('details.tg-card')].filter(d => d.open).map(d => d.id));
    await p.goto(BASE + 'learn');
    await p.waitForSelector('.tg-card');
    r.cards = await p.locator('details.tg-card').count();
    r.chips = await p.locator('.tg-jump').count();
    r.openAtStart = await openIds();
    r.takeawaysVisible = await p.locator('.tg-take').evaluateAll(els => els.filter(e => e.offsetParent !== null).length);
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await shot('collapsed', true);
    await p.locator('.tg-jump').nth(1).click();  // Level 2 (Intermediate)
    await p.waitForFunction(() => location.hash === '#tg-intermediate');
    await p.locator('#tg-diversify > summary').click();  // Why diversify?
    await p.waitForFunction(() => document.getElementById('tg-diversify').open);
    r.afterChip = await openIds();
    r.hashAfterChip = new URL(p.url()).hash;
    await shot('diversify');
    // a direct link opens its card
    await p.goto('about:blank');  // a fresh load (same-page hash changes keep open cards)
    await p.goto(BASE + 'learn#tg-probabilities');
    await p.waitForFunction(() => { const d = document.getElementById('tg-probabilities'); return d && d.open; });
    r.direct = await openIds();
    r.overflowOpen = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await shot('probabilities');
    // open every card for a full-page review shot
    await p.evaluate(() => document.querySelectorAll('details.tg-card').forEach(d => d.open = true));
    r.overflowAll = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await shot('all_open', true);
    await p.evaluate(() => document.querySelectorAll('details.tg-more').forEach(d => d.open = true));
    r.overflowMore = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (SHOTS) await p.addStyleTag({ content: 'header, .site-nav { position: static !important; }' });  // review shots only
    if (SHOTS) for (const id of ['tg-diversify', 'tg-recovery', 'tg-probabilities']) await p.locator('#' + id).screenshot({ path: `${SHOTS}/cp3b1_card_${id}_${w}.png` });
    // Home entry point: How to play -> /learn#tg-how-it-works (client-side navigation)
    await p.goto(BASE);
    await p.waitForSelector('.pb-compete');
    await p.locator('.pb-rules .ch-howto > summary').click();
    await p.locator("a[href='/learn#tg-how-it-works']").click();
    await p.waitForFunction(() => { const d = document.getElementById('tg-how-it-works'); return d && d.open; });
    r.fromHome = { path: new URL(p.url()).pathname, open: await openIds() };
    out.widths[w] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_training_ground_in_a_browser_at_three_widths(data):  # noqa: F811
    """Seven collapsed cards with visible takeaways, chip links and direct links open
    their card, the Home entry point lands on topic 1, nothing scrolls sideways.
    ``DISKI9_SHOTS`` saves screenshots for review."""
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    from diski9.app import create_app

    from .test_app import _free_port

    port = _free_port()
    server = make_server("127.0.0.1", port, create_app(data).server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    head = (f"const BASE = 'http://127.0.0.1:{port}/'; "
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
        assert r["cards"] == 9 and r["chips"] == 3, w  # nine topics in three levels (CP9.6-B/C)
        assert r["openAtStart"] == [] and r["takeawaysVisible"] == 9, (w, r)
        assert r["afterChip"] == ["tg-diversify"] and r["hashAfterChip"] == "#tg-intermediate", w
        assert r["direct"] == ["tg-probabilities"], (w, r["direct"])
        assert r["fromHome"] == {"path": "/learn", "open": ["tg-how-it-works"]}, (w, r)
        assert r["overflow"] == r["overflowOpen"] == r["overflowAll"] == r["overflowMore"] == 0, (
            w,
            r,
        )
