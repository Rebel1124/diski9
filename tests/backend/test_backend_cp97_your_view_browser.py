"""CP9.7 Stage 2c: the Your View proposal card in the browser (390, 768 and 1280 px).

1. A real journey in the Lucy workspace (demo research, demo conversation, Your View on
   real PostgreSQL): the card under Lucy's reply, unticking rows (the preview is
   rebuilt on the server), then Apply - written through the transactional path with the
   **test** approval recorder (the durable record is Stage 2c+).
2. A card gallery (the same card component and stylesheet) for the cases the demo
   research can't produce: an eligible State B proposal with the market comparison, an
   exceptional total needing acknowledgement, the original research after a revision,
   and a refusal because the market moved.
"""

from __future__ import annotations

import json
import os
import uuid
from decimal import Decimal

from dash import Dash, html
from sqlalchemy import insert, select
from svc_helpers import principal
from test_backend_cp97_your_view_apply import (
    FID,
    Judge,
    Recorder,
    Research,
    make_run,
    no_source_lock,
    values,
)

from diski9.app import create_app, lucy_your_view, lucy_your_view_ui
from diski9.app import lucy_proposal as yp
from diski9.app.app import ASSETS
from diski9.app.data import ScreenerData
from diski9.app.lucy_proposal_desk import YourViewDesk
from diski9.backend.db import transaction
from diski9.backend.db.schema import users
from diski9.backend.repositories.your_view_approvals import SharedProposalBook
from diski9.backend.services import your_view as yv
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy.demo import DEMO_OWNER_ID
from diski9.odds.value import edge_text, ev_text
from diski9.screener import goal_model as gm
from tests import demo_store as D
from tests.test_cp96d_lucy_ui import _node, _serve
from tests.test_cp96s3 import researched

JOURNEY = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  // screenshots only: sticky bars would cover the card in an element capture
  const shot = async (loc, name) => {
    if (!SHOTS) return;
    await loc.page().evaluate(() => [...document.querySelectorAll('*')].forEach(e => {
      const pos = getComputedStyle(e).position;
      if (pos === 'sticky' || pos === 'fixed') e.style.position = 'static'; }));
    await loc.screenshot({ path: `${SHOTS}/${name}.png` }); };
  const measure = async (p) => p.evaluate(() => {
    const c = document.querySelector('.lucy-page .lucy-cc-yv');
    return { overflow: document.documentElement.scrollWidth - window.innerWidth,
             cardFits: c.scrollWidth <= c.clientWidth + 1,
             tables: [...c.querySelectorAll('table')].every(t => t.scrollWidth <= c.clientWidth + 1) }; });
  for (const w of [390, 768, 1280]) {
    const p = await (await b.newContext({ viewport: { width: w, height: 1100 } })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    await p.goto(BASE + 'lucy');
    await p.waitForSelector('.lucy-page .lucy-cc-yv', { timeout: 30000 });
    const card = p.locator('.lucy-page .lucy-cc-yv').first();
    out.widths[w] = { ...(await measure(p)), text: await card.innerText() };
    await shot(card, `yv_a_proposal_${w}`);
    await p.close();
  }
  // one journey: untick two rows (rebuilt on the server), then apply
  const p = await (await b.newContext({ viewport: { width: 768, height: 1100 } })).newPage();
  p.on('pageerror', e => out.errors.push('journey: ' + e.message));
  await p.goto(BASE + 'lucy');
  await p.waitForSelector('.lucy-page .lucy-cc-yv', { timeout: 30000 });
  const card = () => p.locator('.lucy-page .lucy-cc-yv').first();
  // untick the squad away row and the fitness rows
  const labels = card().locator('.lucy-yv-list label');
  const n = await labels.count();
  const untick = [];
  for (let i = 0; i < n; i++) {
    const t = await labels.nth(i).innerText();
    if (t.includes('Fitness') || (t.includes('Squad') && t.includes(AWAY))) untick.push(i);
  }
  for (const i of untick.reverse()) {
    await card().locator('.lucy-yv-list label').nth(i).locator('input').click();
    await p.waitForTimeout(900);
  }
  out.afterUntick = await card().innerText();
  // P9-CP97-2C-REFINE 1.4: a row keeps the standard foreground when focused (after a
  // click) and when hovered; proposed values are bold; keyboard focus stays visible
  const look = () => p.evaluate(() => {
    const text = getComputedStyle(document.querySelector('.lucy-page .lucy-yv-sub strong')).color;
    const lab = document.activeElement.closest('label');
    const cs = (sel) => getComputedStyle(lab.querySelector(sel));
    return { text, label: getComputedStyle(lab).color, where: cs('.lucy-yv-where').color,
             now: cs('.lucy-yv-now').color, nowWeight: cs('.lucy-yv-now').fontWeight,
             change: cs('.lucy-yv-change').color }; });
  out.focused = await look();
  await card().locator('.lucy-yv-list label').first().hover();
  out.hovered = await card().locator('.lucy-yv-list label').first().evaluate(l => ({
    label: getComputedStyle(l).color, now: getComputedStyle(l.querySelector('.lucy-yv-now')).color }));
  await p.keyboard.press('Shift+Tab');
  await p.keyboard.press('Tab');
  out.keyboard = await p.evaluate(() => { const a = document.activeElement;
    return { tag: a.tagName, ring: getComputedStyle(a).outlineStyle, width: getComputedStyle(a).outlineWidth }; });
  out.ticked = await card().locator('.lucy-yv-list input:checked').count();
  await shot(card(), 'yv_a_selected_768');
  await card().locator('button', { hasText: 'Apply to Your View' }).click();
  await p.waitForSelector('.lucy-page .lucy-cc-yv .lucy-cc-done', { timeout: 30000 });
  out.result = await card().innerText();
  out.applyGone = await card().locator('button', { hasText: 'Apply to Your View' }).count();
  await shot(card(), 'yv_a_applied_768');
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""

GALLERY = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of [390, 768, 1280]) {
    const p = await (await b.newContext({ viewport: { width: w, height: 1100 } })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    await p.goto(BASE);
    await p.waitForSelector('.lucy-cc-yv');
    const wraps = p.locator('[data-name]');
    const n = await wraps.count();
    const r = { overflow: await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), cards: [] };
    for (let i = 0; i < n; i++) {
      const name = await wraps.nth(i).getAttribute('data-name');
      const c = wraps.nth(i).locator('.lucy-cc-yv');
      // the detail section opened for the State B card, so the market comparison shows
      if (name === 'b_proposal') await c.locator('summary').click();
      r.cards.push({ name, fits: await c.evaluate(e => e.scrollWidth <= e.clientWidth + 1),
                     text: await c.innerText(),
                     applyDisabled: await c.locator('button', { hasText: 'Apply to Your View' }).evaluateAll(
                       bs => bs.map(x => x.disabled)) });
      if (SHOTS && (w === 768 || name === 'b_proposal')) await c.screenshot({ path: `${SHOTS}/yv_${name}_${w}.png` });
    }
    out.widths[w] = r;
    await p.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _demo_user(engine) -> None:
    with transaction(engine) as conn:
        uid = uuid.UUID(DEMO_OWNER_ID)
        if conn.execute(select(users.c.id).where(users.c.id == uid)).first() is None:
            conn.execute(insert(users).values(id=uid))


def test_browser_proposal_selection_and_apply(engine, tmp_path):
    shots = os.environ.get("DISKI9_SHOTS", "")
    path = tmp_path / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    svc = researched(store)
    _demo_user(engine)
    rec = Recorder()
    svc.your_view = YourViewDesk(engine, lambda fid: lucy_your_view.live_baseline(None, data, fid),
                                 recorder=rec, book=SharedProposalBook(engine),
                                 source_lock=no_source_lock)  # fmt: skip
    lb = svc.your_view.live(D.MAIN)
    p = svc.principal()
    ctx = yv.LiveContext(D.MAIN, lb.stamp)
    before = yv.get_your_view(engine, p, ctx)
    st = yv.zero_state()  # the owner's own numbers, typed in the Match Lab earlier
    st["cats"]["squad"]["away"] = 0.10
    st["cats"]["fitness"]["home"] = -0.05
    st["cats"]["tactics"]["away"] = 0.12
    st["manual"]["home"] = 0.03
    v1 = yv.save_your_view(engine, p, ctx, st, expected_version=before.version)
    svc.send(None, "Apply your research to my view, just the squad and fitness areas.",
             bound=svc.binding())  # fmt: skip
    seq = svc.open().thread(D.MAIN).turns[-1].seq
    svc.propose_your_view({"source": "research", "areas": ["squad", "fitness"], "side": None},
                          D.MAIN, reply_seq=seq)  # fmt: skip
    srv, base = _serve(create_app(data, lucy=svc))
    try:
        head = (f"const BASE = '{base}'; const SHOTS = {json.dumps(shots)}; "
                f"const AWAY = {json.dumps(lb.away)};\n")  # fmt: skip
        r = _node(JOURNEY, head)
    finally:
        srv.shutdown()
    assert r["errors"] == [], r["errors"]
    for w, m in r["widths"].items():
        assert m["overflow"] <= 0 and m["cardFits"] and m["tables"], (w, m)
        assert "Nothing is saved until you apply it." in m["text"], w
        assert "stays as it is in your view" in m["text"].lower()  # shown in capitals
        assert "Diski 9 can't tell" in m["text"]
    assert r["ticked"] == 1, r["afterUntick"]
    # refinements 1.1 and 1.3: "goals", never "xG"; unchanged rows are not offered
    for w, m in r["widths"].items():
        assert "xG" not in m["text"] and " goals" in m["text"], w
        assert "already in your view" not in m["text"], w
    f, h, k = r["focused"], r["hovered"], r["keyboard"]
    assert f["label"] == f["where"] == f["now"] == f["text"], f  # not teal after a click
    assert int(f["nowWeight"]) >= 600, f
    assert h["label"] == h["now"] == f["text"], h  # not teal on hover
    assert k["tag"] == "INPUT" and k["ring"] != "none" and k["width"] != "0px", k
    assert "Your View is updated" in r["result"] and r["applyGone"] == 0
    assert "Open in Match Lab" in r["result"]
    assert "version" not in r["result"].lower(), r["result"]  # refinement 1.2
    after = yv.get_your_view(engine, p, ctx)
    assert after.version == v1.version + 1
    assert after.state["cats"]["squad"]["home"] == -0.15  # the one ticked row
    assert after.state["cats"]["squad"]["away"] == 0.10  # unticked: kept
    assert after.state["cats"]["fitness"]["home"] == -0.05  # unticked: kept
    assert after.state["cats"]["tactics"]["away"] == 0.12 and after.state["manual"]["home"] == 0.03
    assert len(rec.rows) == 1


def _gallery_cards(engine) -> list:
    p = principal(engine)
    stamp_b = f"mi1:abcdef123456|{FID}|1.55|1.15"
    market = {"home": 0.465, "draw": 0.252, "away": 0.283}
    odds = {"home": "2.05", "draw": "3.78", "away": "3.37"}

    def compare(probs):
        out = []
        for k, label in (("home", "Home win"), ("draw", "Draw"), ("away", "Away win")):
            diff = (probs[k] - market[k]) * 100
            ev = probs[k] * float(odds[k]) - 1
            out.append({"market": "1X2", "key": k, "label": label, "odds": odds[k],
                        "market_probability": market[k], "difference_pp": diff,
                        "difference_display": edge_text(diff), "ev": ev,
                        "ev_display": ev_text(ev)})  # fmt: skip
        return out

    def lb(state="A", stamp=f"1.1|{FID}|1.55|1.15", ph="a" * 64, cmp=None):
        return yp.LiveBaseline(FID, state, stamp, {"home": Decimal("1.55"), "away": Decimal("1.15")},
                               gm.markets(1.55, 1.15), params_hash=ph, compare=cmp,
                               home="Brookvale", away="Ashford")  # fmt: skip

    seqs = iter(range(1, 100))

    def card(name, live, research, **kw):
        d = YourViewDesk(engine, lambda fid: live, recorder=Recorder(),
                         book=SharedProposalBook(engine))  # fmt: skip
        args = {"source": kw.pop("source", "research"), "areas": [], "side": None}
        c = d.propose(p, "owner", research, Judge(), FID, args, reply_seq=next(seqs), **kw)
        c["teams"] = {"home": "Brookvale", "away": "Ashford"}
        return html.Div(lucy_your_view_ui.card(c, "g"), **{"data-name": name})

    b_run = make_run(values(fitness_home="-0.15", squad_away="0.10"), state="B", stamp=stamp_b,
                     mv=None, ph=None)  # fmt: skip
    rev = type("R", (), {"seq": 1, "decision": "approved", "revision_hash": "v" * 64,
                         "proposal": type("P", (), {"values": lambda self: values(
                             fitness_home="-0.20")})()})()  # fmt: skip
    return [
        card("b_proposal", lb("B", stamp_b, None, compare), Research(b_run)),
        card(
            "exceptional", lb(), Research(make_run(values(squad_home="0.60", fitness_home="0.45")))
        ),
        card(
            "original",
            lb(),
            Research(make_run(values(fitness_home="-0.15"), revisions=[rev])),
            source="original",
        ),
        card(
            "refused",
            lb("B", f"mi1:000000000000|{FID}|1.55|1.15", None),
            Research(make_run(state="B", stamp=stamp_b, mv=None, ph=None)),
        ),
    ]


def test_browser_card_gallery(engine):
    shots = os.environ.get("DISKI9_SHOTS", "")
    app = Dash(__name__, assets_folder=str(ASSETS))
    app.layout = html.Div(_gallery_cards(engine), className="lucy-page",
                          style={"padding": "12px"})  # fmt: skip
    srv, base = _serve(app)
    try:
        r = _node(GALLERY, f"const BASE = '{base}'; const SHOTS = {json.dumps(shots)};\n")
    finally:
        srv.shutdown()
    assert r["errors"] == [], r["errors"]
    for w, m in r["widths"].items():
        assert m["overflow"] <= 0, (w, m["overflow"])
        named = {c["name"]: c for c in m["cards"]}
        assert all(c["fits"] for c in m["cards"]), (w, m["cards"])
        assert yp.WORDS["market_moved"][:40] in named["refused"]["text"]
        assert "not an independent Diski 9" in named["b_proposal"]["text"]
        assert "Your EV" in named["b_proposal"]["text"]
        assert named["exceptional"]["applyDisabled"] == [True]  # needs the acknowledgement
        assert "above 1.00 estimated goals" in named["exceptional"]["text"]
        assert "newer approved revision" in named["original"]["text"]
        assert named["original"]["applyDisabled"] == [True]
