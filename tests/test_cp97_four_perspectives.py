"""CP9.7 current assessment, Stage 3: the four-perspective Match Reference.

Diski 9 model (or market-implied fit), Lucy's selected view (her current assessment by
default), Your View and the market. Your View comes from the saved view and the Match
Lab's own arithmetic (``lab.user_estimates`` / ``lab.adjusted_probabilities``): no new
probability engine. States: active, none (the starting point), preserved (saved against an
earlier starting point), incompatible, unavailable. Phones show the probabilities two by
two; the desktop table is unchanged. The column is read fresh on every draw (after an
accepted reassessment, an Apply, or a return from the Match Lab).
"""

from __future__ import annotations

import datetime as dt
import json
import os

import pytest

from diski9.app import create_app, lab
from diski9.app.lucy_reference import (
    YV_INCOMPATIBLE,
    YV_NONE,
    YV_PRESERVED,
    YV_UNAVAILABLE,
    probabilities_block,
    reference,
    your_view_column,
)
from diski9.app.lucy_views import select
from diski9.backend.services import your_view as yv
from diski9.screener import goal_model as gm

from . import demo_store as D
from .test_app import _text
from .test_cp96_enh_lucy import _researched, env  # noqa: F401 - the shared fixture

SAVED_AT = dt.datetime(2026, 9, 26, 14, 0, tzinfo=dt.UTC)


def _state(squad_home=-0.20):
    s = yv.zero_state()
    s["cats"]["squad"]["home"] = squad_home
    return s


def saved(status, state=None, goals=None):
    return yv.YourView(D.MAIN, status, state, 3 if status != yv.NONE else 0, SAVED_AT,
                       "ctx", saved_goals=goals)  # fmt: skip


def _r(data):
    r, ov, _ = data.detail(D.MAIN)
    return r, ov


# ------------------------------------------------------------------- the column
def test_active_view_uses_the_match_lab_arithmetic(env):  # noqa: F811
    data, _ = env
    r, _ = _r(data)
    col = your_view_column(r, saved(yv.ACTIVE, _state()))
    want = lab.user_estimates(r, _state())
    assert col["status"] == "active" and col["goals"] == want and col["note"] is None
    assert col["probabilities"] == gm.markets(want["home"], want["away"])  # no new engine
    assert col["saved_at"] == SAVED_AT


@pytest.mark.parametrize("status,note", [
    (yv.NONE, YV_NONE), (yv.INCOMPATIBLE, YV_INCOMPATIBLE), ("unavailable", YV_UNAVAILABLE),
])  # fmt: skip
def test_none_incompatible_and_unavailable_say_so(env, status, note):  # noqa: F811
    data, _ = env
    r, _ = _r(data)
    col = your_view_column(r, None if status == "unavailable" else saved(status))
    assert col["note"] == note
    if status == yv.NONE:  # nothing saved: equals the starting point, shown as such
        assert col["goals"] == dict(lab.baseline_rounded(r))
    else:
        assert col["goals"] is None and col["probabilities"] is None


def test_preserved_view_shows_its_saved_goals(env):  # noqa: F811
    data, _ = env
    r, _ = _r(data)
    col = your_view_column(r, saved(yv.PRESERVED, _state(), goals={"home": 1.11, "away": 1.4}))
    assert col["goals"] == {"home": 1.11, "away": 1.4} and col["note"] == YV_PRESERVED
    assert col["probabilities"] == gm.markets(1.11, 1.4)


def test_matches_lucy_or_the_model_is_tagged(env):  # noqa: F811
    data, _ = env
    r, _ = _r(data)
    est = lab.user_estimates(r, _state())
    assert your_view_column(r, saved(yv.ACTIVE, _state()), lucy=est)["tag"] == "matches Lucy"
    assert your_view_column(r, saved(yv.ACTIVE, _state()),
                            model=est)["tag"] == "matches the model"  # fmt: skip


# ------------------------------------------------------------------- the reference
def _probs_text(block):
    return _text(block)


def test_reference_shows_four_perspectives_and_two_by_two(env):  # noqa: F811
    data, store = env
    svc = _researched(store)
    r, ov = _r(data)
    research = select(svc.research_view(D.MAIN), "research")
    col = your_view_column(r, saved(yv.ACTIVE, _state()))
    with create_app(data, lucy=svc).server.test_request_context("/lucy"):
        block = probabilities_block(data, r, ov, "1X2", research=research, your_view=col)
        table = block[0]
        assert "ref-probs-wide" in table.className
        head = [_text(th) for th in table.children[1].children.children]
        assert head == ["", "Diski 9 model", "Lucy's assessment", "Your View", "Market"]
        assert [c.style["width"] for c in table.children[0].children] == [
            "34%", "16.5%", "16.5%", "16.5%", "16.5%"]  # fmt: skip
        grid = block[1]
        assert grid.className == "ref-2x2" and len(grid.children) == 4
        names = [_text(c.children[0]) for c in grid.children]
        assert names == ["Diski 9 model", "Lucy's assessment", "Your View", "Market"]
        yvp = col["probabilities"]
        assert f"{yvp['home'] * 100:.1f}%" in _text(grid.children[2])
        page = _text(reference(data, D.MAIN, research=research,
                               saved=saved(yv.ACTIVE, _state())))  # fmt: skip
        assert "Your View" in page and "You" in page
        # without the saved-view argument (outside the Lucy workspace) nothing changes
        plain = probabilities_block(data, r, ov, "1X2", research=research)
        assert "ref-probs-wide" not in plain[0].className and len(plain) >= 2
        assert not any(getattr(b, "className", "") == "ref-2x2" for b in plain)


def test_reference_reads_the_saved_view_fresh_on_every_draw(env, monkeypatch):  # noqa: F811
    """After an Apply or a return from the Match Lab the next draw shows the new view."""
    from diski9.app import lucy_ui

    data, store = env
    svc = _researched(store)
    box = {"v": saved(yv.NONE)}
    monkeypatch.setattr(svc, "saved_your_view", lambda fid: box["v"])
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        monkeypatch.setattr(lucy_ui, "service", lambda: svc)
        c = svc.context(svc.open())
        before = _text(lucy_ui.reference_view(c))
        assert YV_NONE in before
        box["v"] = saved(yv.ACTIVE, _state())
        after = _text(lucy_ui.reference_view(c))
        assert YV_NONE not in after and "saved " in after


# ---------------------------------------------------------------- browser (3 widths)
REF_BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of WIDTHS) {
    const p = await (await b.newContext({ viewport: { width: w, height: 1000 },
                                          deviceScaleFactor: SHOTS ? 2 : 1 })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(w + ': ' + m.text()); });
    const r = {};
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-pick').click();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.waitForSelector('.lucy-ref .ref-probs-card', { timeout: 20000 });
    await p.waitForTimeout(400);
    const card = p.locator('.lucy-ref .ref-probs-card');
    r.tableVisible = await p.locator('.lucy-ref .ref-probs-wide').isVisible();
    r.gridVisible = await p.locator('.lucy-ref .ref-2x2').isVisible();
    r.cells = await p.locator('.lucy-ref .ref-2x2-cell').count();
    r.goals = await p.locator('.lucy-ref .ref-goals').innerText();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    r.cardOverflow = await card.evaluate(el => el.scrollWidth - el.clientWidth);
    if (SHOTS) {
      await p.locator('.lucy-ref .ref-grid').scrollIntoViewIfNeeded();
      await p.locator('.lucy-ref .ref-goals-card').screenshot({ path: `${SHOTS}/ca_ref_goals_${w}.png` });
      await card.screenshot({ path: `${SHOTS}/ca_ref_probs_${w}.png` });
    }
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_four_perspectives_three_widths(env, monkeypatch):  # noqa: F811
    from .test_cp96d_lucy_ui import _node, _serve

    data, store = env
    svc = _researched(store)
    monkeypatch.setattr(svc, "saved_your_view", lambda fid: saved(yv.ACTIVE, _state()))
    shots = os.environ.get("DISKI9_SHOTS", "")
    srv, base = _serve(create_app(data, lucy=svc))
    try:
        out = _node(REF_BROWSER, f"const BASE = '{base}'; const WIDTHS = [390, 768, 1280]; "
                    f"const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
    finally:
        srv.shutdown()
    assert out["errors"] == [], out["errors"]
    for w, r in out["widths"].items():
        phone = int(w) <= 600
        assert r["tableVisible"] is (not phone) and r["gridVisible"] is phone, (w, r)
        assert r["cells"] == 4, (w, r)
        assert "Your View" in r["goals"] and "Lucy's assessment" in r["goals"], (w, r)
        assert r["overflow"] <= 0 and r["cardOverflow"] <= 1, (w, r)


# ------------------------------------------- owner refinements (order and standing)
def test_the_same_order_in_goals_and_probabilities(env):  # noqa: F811
    """Diski 9 model, Lucy's assessment, Your View, then the market-derived perspective."""
    from diski9.app.lucy_reference import goals_card

    data, store = env
    svc = _researched(store)
    r, ov = _r(data)
    research = select(svc.research_view(D.MAIN), "research")
    col = your_view_column(r, saved(yv.ACTIVE, _state()))
    with create_app(data, lucy=svc).server.test_request_context("/lucy"):
        g = goals_card(data, r, research, col)
        rows = [_text(tr.children[0]) for tr in g.children[1].children[1].children]
        assert [x.split(" ")[0] for x in rows] == ["Diski", "Lucy's", "Your", "Market-implied"]
        block = probabilities_block(data, r, ov, "1X2", research=research, your_view=col)
        head = [_text(th) for th in block[0].children[1].children.children][1:]
        cells = [_text(c.children[0]) for c in block[1].children]
        assert head == cells == ["Diski 9 model", "Lucy's assessment", "Your View", "Market"]
        mp = pytest.MonkeyPatch()  # State B: the market-implied fit moves next to the market
        mp.setattr(lab, "is_market_implied", lambda _r: True)
        try:
            b = probabilities_block(data, r, ov, "1X2", research=research, your_view=col)
        finally:
            mp.undo()
        head = [_text(th) for th in b[0].children[1].children.children][1:]
        assert head == ["Lucy's assessment", "Your View", "Market-implied (fitted)", "Market"]


@pytest.mark.parametrize("value,phrase", [
    ("research", "her current analytical position"),
    ("original", "before your accepted reassessments; not her current assessment"),
    ("discussed", "not part of her current assessment unless you accept it"),
    ("c0", "applies only if its conditions hold; never part of her current assessment"),
    ("own", "not endorsed by Lucy"),
])  # fmt: skip
def test_each_view_says_what_it_is_and_none_is_a_proposal(value, phrase):
    from diski9.app.lucy_reference import standing

    assert phrase in standing({"view_value": value})
    assert "proposal" not in standing({"view_value": value})
