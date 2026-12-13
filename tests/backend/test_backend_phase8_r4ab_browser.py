"""Phase 8 R4-B in a real browser on real PostgreSQL (record §15.29): Home's two cards
and the one list in each participation state, at 390, 768 and 1280 px.

* scheduled opening (no round; the next Friday 08:00 SAST ahead): the amber countdown
  and clock, the research list;
* open with more than two hours left (closing the next Sunday 14:00 SAST): the amber
  countdown and clock, the challenge list with a research-only fixture and a universe
  fixture that is not currently eligible;
* approaching the deadline (95 minutes): still amber (no colour change);
* temporarily unavailable (stale prices in the latest edition): the challenge list is
  kept, no action;
* closed (locked): the research list;
* no challenge this weekend.

Guest only (accounts with a fake provider); no provider request is ever made.
Screenshots are written only when ``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from auth_helpers import FakeProvider, make_settings
from rolling_helpers import now_of, publish_rolling, reprice, weekend_close
from svc_helpers import principal
from test_backend_phase8_cp3a5 import (
    SwitchableBackend,
    _football,
    add_research_fixture,
    research_kickoff,
)

from diski9.backend.services import editions
from diski9.backend.services import rounds as rsvc

ROOT = Path(__file__).resolve().parents[2]
SAST = ZoneInfo("Africa/Johannesburg")


def _browser_ready() -> bool:
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True, cwd=ROOT
    ).returncode == 0  # fmt: skip


pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

SCRIPT = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = { errors: [], widths: {} };
  const sizes = { 390: 844, 768: 1024, 1280: 900 };
  for (const w of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: w, height: sizes[w] }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const r = {};
    await p.goto(BASE); await p.waitForSelector('.pb-compete');
    await p.waitForFunction(() => {
      const s = document.querySelector('#screener-root'), c = document.querySelector('#ch-root');
      return (s && s.style.display === 'block') || (c && c.style.display === 'block');
    });
    await p.waitForTimeout(1200);
    r.state = await p.locator('.pb-state').innerText();
    r.status = await p.locator('#pb-status-line').innerText();
    r.countdown = await p.locator('#pb-countdown:visible').count() ?
      [await p.locator('#pb-countdown').innerText(), await p.locator('#pb-countdown-line').getAttribute('class')] : null;
    r.actions = await p.locator('.pb-compete .pb-actions > *').allInnerTexts();
    r.cardControls = await p.locator('.pb-card button, .pb-card a').count();
    r.demoInHowTo = await p.locator('.pb-rules #pb-demo').count() === 1;
    r.introFull = await p.evaluate(() => {
      const i = document.querySelector('.pb-intro').getBoundingClientRect();
      const c = document.querySelector('.pb-cards').getBoundingClientRect();
      return Math.abs(i.left - c.left) < 2 && Math.abs(i.width - c.width) < 2;
    });
    r.research = await p.locator('#screener-root').isVisible();
    r.builder = await p.locator('#ch-root').isVisible();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    r.learnAlways = await p.locator('.pb-learn .pb-always').innerText();
    r.howTo = await p.evaluate(() => {
      const all = [...document.querySelectorAll('details.ch-howto')];
      const vis = all.filter(d => d.offsetParent !== null);
      const cards = document.querySelector('.pb-cards'), rules = document.querySelector('.pb-rules');
      return { total: all.length, visible: vis.length, open: vis.some(d => d.open),
               afterCards: !!(cards && rules && cards.nextElementSibling === rules) };
    });
    r.cards = await p.evaluate(() => {
      const [l, c] = [...document.querySelectorAll('.pb-card')].map(e => e.getBoundingClientRect());
      const acts = [...document.querySelectorAll('.pb-card > .pb-actions')].map(e => e.getBoundingClientRect());
      return { sideBySide: Math.abs(l.top - c.top) < 2, sameHeight: Math.abs(l.height - c.height) < 2,
               actionsAligned: acts.length === 2 ? Math.abs(acts[0].bottom - acts[1].bottom) < 2 : null };
    });
    r.cdStyle = await p.evaluate(() => {
      const line = document.querySelector('#pb-countdown-line'), ic = line && line.querySelector('.ic-clock');
      if (!line || line.hidden) return null;
      const ls = getComputedStyle(line), is = getComputedStyle(ic);
      const lr = line.querySelector('#pb-countdown').getBoundingClientRect(), ir = ic.getBoundingClientRect();
      return { color: ls.color, iconColor: is.backgroundColor, size: parseFloat(ls.fontSize),
               weight: ls.fontWeight, anim: is.animationName,
               centred: Math.abs((lr.top + lr.bottom) / 2 - (ir.top + ir.bottom) / 2) < 3,
               oneLine: lr.height < parseFloat(ls.fontSize) * 1.6 };
    });
    r.statusSize = await p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('#pb-status-line')).fontSize));
    if (SHOTS) {
      await p.evaluate(() => {
        const b = document.createElement('div'); b.id = 'synthetic-label';
        b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
        b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
        document.body.appendChild(b);
      });
      await p.screenshot({ path: `${SHOTS}/r4b_${STATE}_${w}.png` });
    }
    if (r.builder) {
      r.count = await p.locator(`[id='{"i":0,"t":"fx-count"}']`).innerText();
      r.outcomeRow = await p.evaluate(() => {
        const g = document.querySelector('.ch-outs.n3');
        if (!g) return null;
        // the cards themselves (CP9.6 K: a card with a Model Signal sits in a wrapper)
        const tops = [...g.querySelectorAll('.ch-out')].map(e => Math.round(e.getBoundingClientRect().top));
        return new Set(tops).size === 1;
      });
      r.ineligibleCards = await p.locator('.ch-fx-ineligible').count();
      const tag = p.locator('.ch-fx-info').first();
      if (await tag.count()) {
        await tag.scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
        if (SHOTS) await p.screenshot({ path: `${SHOTS}/r4b_${STATE}_list_${w}.png` });
      }
    } else if (r.research) {
      await p.locator('#screener-root').scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
      r.week = await p.locator('#research-week').innerText();
      r.tableScroll = await p.evaluate(() => {
        const t = document.querySelector('#screener-root .table-wrap');
        return t && t.offsetParent !== null ? getComputedStyle(t).overflowX : 'hidden-on-phone';
      });
      if (SHOTS) await p.screenshot({ path: `${SHOTS}/r4b_${STATE}_list_${w}.png` });
    }
    out.widths[w] = r; await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run(base: str, state: str) -> dict:
    head = (f"const BASE = {json.dumps(base)}; const STATE = {json.dumps(state)}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    res = subprocess.run(["node", "-e", head + SCRIPT], capture_output=True, text=True,
                         timeout=300, cwd=ROOT)  # fmt: skip
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


@pytest.fixture
def stack(engine, tmp_path, monkeypatch):
    from werkzeug.serving import make_server

    from diski9.app import ScreenerData, create_app
    from diski9.app import app as appmod
    from diski9.backend.auth.web import AuthRuntime
    from tests.test_app import _free_port

    op = principal(engine, role="operator")
    backend = SwitchableBackend(engine, None)
    monkeypatch.setattr(appmod, "competition_backend", lambda auth: backend)
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=20)
    store = _football(tmp_path, base)
    # one research-only match inside the current research week at any start time (record
    # §15.63): the store's own matches kick off from base + 1 day = now + 4 h, which is
    # next week every Sunday from 20:00 SAST; the CP3A-5 helpers, waiting for Monday in
    # the week's last minutes
    wait, kickoff = research_kickoff(datetime.now(UTC))
    if wait:
        time.sleep(wait)
    add_research_fixture(store, datetime.now(UTC).replace(microsecond=0), kickoff)
    data = ScreenerData(store, ttl_seconds=0)
    app = create_app(data, auth=AuthRuntime.create(engine, make_settings(), FakeProvider()))
    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {"base": f"http://127.0.0.1:{port}/", "engine": engine, "op": op,
               "backend": backend}  # fmt: skip
    finally:
        server.shutdown()


def test_home_states_in_the_browser_at_three_widths(stack, monkeypatch):
    from diski9.app.challenge import home

    engine, op, backend, base = stack["engine"], stack["op"], stack["backend"], stack["base"]
    results = {}

    def check(state):
        out = _run(base, state)
        assert out["errors"] == [], out["errors"]
        for w, r in out["widths"].items():
            assert r["overflow"] == 0, (state, w, r)
        results[state] = out["widths"]
        return out["widths"]

    def common(state, r, w):
        assert r["learnAlways"] == home.LEARN_ALWAYS, (state, w)
        assert r["howTo"] == {"total": 1, "visible": 1, "open": False, "afterCards": True}, \
            (state, w, r["howTo"])  # fmt: skip
        wide = int(w) >= 768
        assert r["cards"]["sideBySide"] is wide and (not wide or r["cards"]["sameHeight"]), (w, r)
        assert r["cardControls"] == 0, (state, w)  # informational cards
        assert r["introFull"], (state, w)  # the introduction spans the content width
        assert r["statusSize"] >= (16 if w == "390" else 17), (state, w)
        if r.get("tableScroll") not in (None, "hidden-on-phone"):
            assert r["tableScroll"] == "auto", (state, w)  # confined to its own container
        if r["cdStyle"] is not None:  # the clock takes the countdown's colour; static
            cd = r["cdStyle"]
            assert cd["iconColor"] == cd["color"] and cd["anim"] == "none" and cd["centred"], cd
            assert cd["size"] >= (20 if w == "1280" else 17) and int(cd["weight"]) >= 700, cd
            assert cd["oneLine"], (state, w, cd)

    def next_sast(weekday, hh, mm, gap=timedelta(0)):
        """The next ``weekday hh:mm`` SAST at least ``gap`` from now (the representative
        Friday 08:00 publication target)."""
        loc = now_of(engine).astimezone(SAST)
        at = (loc + timedelta(days=(weekday - loc.weekday()) % 7)).replace(
            hour=hh, minute=mm, second=0, microsecond=0)  # fmt: skip
        return at if at - loc > gap else at + timedelta(days=7)

    AMBER = "rgb(242, 184, 75)"  # every countdown state (owner)

    # scheduled opening: no round yet, publication targeted for the next Friday 08:00 SAST
    backend.round_id = None
    now = now_of(engine)
    target = next_sast(4, 8, 0, timedelta(hours=1))
    monkeypatch.setattr(home, "schedule_target", lambda b: (now, target))
    for w, r in check("scheduled").items():
        common("scheduled", r, w)
        assert r["state"] == "Upcoming" and r["research"] and not r["builder"], (w, r)
        assert "Friday at 08:00 SAST" in r["status"] or "at 08:00 SAST" in r["status"], (w, r)
        assert r["countdown"][0].startswith("Scheduled to open in"), (w, r)
        assert "pb-cd-upcoming" in r["countdown"][1] and r["cdStyle"]["color"] == AMBER, (w, r)
        assert r["actions"] == [] and r["demoInHowTo"], (w, r)  # demonstration: in How to play

    # open, more than two hours left: a rolling round closing the next Sunday 14:00 SAST,
    # with one universe fixture unpriced in its latest edition
    def unpriced(snap):
        gone = min(snap.fixtures, key=lambda f: f.kickoff).fixture_id  # on the first page
        return dataclasses.replace(snap, outcomes=tuple(o for o in snap.outcomes
                                                        if o.fixture_id != gone))  # fmt: skip

    close = weekend_close(now_of(engine), timedelta(hours=3))  # the production rule
    view, snap, _ = publish_rolling(engine, op, seed=4501, close_at=close,
                                    first_kickoff_in=timedelta(hours=3), transform=unpriced)  # fmt: skip
    backend.round_id = view.id
    for w, r in check("open").items():
        common("open", r, w)
        assert r["state"] == "Open" and r["builder"] and not r["research"], (w, r)
        assert "Sunday at 14:00 SAST" in r["status"] or "today at 14:00" in r["status"], (w, r)
        assert r["countdown"][0].startswith("Time remaining:"), (w, r)
        assert "pb-cd-open" in r["countdown"][1] and r["cdStyle"]["color"] == AMBER, (w, r)
        assert r["actions"] == [] and not r["demoInHowTo"], (w, r)
        assert "research only" in r["count"] and r["ineligibleCards"] == 1, (w, r)
        if w == "390":
            assert r["outcomeRow"] is True  # the three Match Result outcomes on one row

    # approaching the deadline (95 minutes left): still amber, no colour change
    soon, ssnap, _ = publish_rolling(engine, op, seed=4502, close_in=timedelta(minutes=95),
                                     first_kickoff_in=timedelta(hours=3))  # fmt: skip
    backend.round_id = soon.id
    for w, r in check("closing_soon").items():
        common("closing_soon", r, w)
        assert r["countdown"][0].startswith("Time remaining: 1h 3"), (w, r)
        assert "pb-cd-open" in r["countdown"][1] and r["cdStyle"]["color"] == AMBER, (w, r)

    # paused: every price in the latest edition observed 7 hours ago
    editions.publish_edition(engine, rsvc.SYSTEM, soon.id,
                             reprice(ssnap, now_of(engine),
                                     observed=now_of(engine) - timedelta(hours=7)),
                             source="development")  # fmt: skip
    for w, r in check("paused").items():
        common("paused", r, w)
        assert r["state"] == "Paused" and r["status"] == home.MSG_STALE, (w, r)
        assert r["builder"] and r["countdown"] is None and r["actions"] == [], (w, r)

    # entries closed: the lock step has run; research after the close
    closed, _, _ = publish_rolling(engine, op, seed=4503, close_in=timedelta(seconds=5),
                                   first_kickoff_in=timedelta(hours=3))  # fmt: skip
    from svc_helpers import wait_until

    wait_until(engine, rsvc.get_round(engine, closed.id).deadline_at)
    rsvc.lock_round(engine, rsvc.SYSTEM, closed.id)
    backend.round_id = closed.id
    for w, r in check("closed").items():
        common("closed", r, w)
        assert r["state"] == "Entries closed" and r["research"] and not r["builder"], (w, r)
        assert r["status"] == home.MSG_CLOSED and r["countdown"] is None, (w, r)

    # no challenge this weekend: nothing published and the publication day has passed
    backend.round_id = None
    monkeypatch.setattr(home, "schedule_target", lambda b: (now, now - timedelta(days=1)))
    for w, r in check("none").items():
        common("none", r, w)
        assert r["state"] == "No challenge" and r["status"] == home.MSG_NONE, (w, r)
        assert r["research"] and r["countdown"] is None, (w, r)
