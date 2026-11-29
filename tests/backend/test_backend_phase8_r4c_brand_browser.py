"""Phase 8 R4-C refinement in a real browser (record §15.35): the owner-approved amber
branding (hero shield, tagline, navbar brand, active navigation item) at 390, 768 and
1280 px, the active tab on every page (desktop and the phone grid), and the functional
colours left unchanged (heading, the two cards, countdown, stepper, primary button,
inactive tabs). Guest, an open rolling round; no provider request. Screenshots only when
``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from rolling_helpers import now_of, rolling_schedule
from test_backend_phase8_r4ab_browser import _browser_ready, stack  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

AMBER, AMBER_DIM = "rgb(242, 184, 75)", "rgba(242, 184, 75, 0.14)"
TEAL, BLUE = "rgb(45, 212, 191)", "rgb(121, 168, 255)"

SCRIPT = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = { errors: [], widths: {} };
  const sizes = { 390: 844, 768: 1024, 1280: 900 };
  const pages = ['/', '/lab', '/challenge/me', '/learn', '/leaderboards'];
  for (const w of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: w, height: sizes[w] }, deviceScaleFactor: 2 });
    const p = await ctx.newPage(); p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    await p.goto(BASE); await p.waitForSelector('.pb-compete'); await p.waitForTimeout(1500);
    const cs = (sel, prop) => p.evaluate(([s, pr]) => { const e = document.querySelector(s);
      return e ? getComputedStyle(e)[pr] : null; }, [sel, prop]);
    const r = {};
    r.shield = await p.locator('.pb-hero .ic-shield.pb-ball').count();
    r.football = await p.locator('.pb-hero .ic-football').count();
    r.iconColor = await cs('.pb-hero .pb-ball', 'backgroundColor');
    r.iconSize = await p.evaluate(() => document.querySelector('.pb-hero .pb-ball').getBoundingClientRect().height);
    r.tagline = await cs('.pb-h2', 'color');
    r.heading = await cs('.pb-h1', 'color');
    r.brand = await cs('.nav-brand', 'color');
    r.learnTitle = await cs('.pb-learn .ch-h2', 'color');
    r.competeShadow = await cs('.pb-compete', 'boxShadow');
    r.learnShadow = await cs('.pb-learn', 'boxShadow');
    r.countdown = await cs('#pb-countdown-line', 'color');
    r.step = await cs('.ch-step.on', 'color');
    r.primary = await cs('.ch-btn.primary:not([disabled])', 'backgroundColor');
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (SHOTS) {
      await p.evaluate(() => { const b = document.createElement('div');
        b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
        b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
        document.body.appendChild(b); });
      await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(200);
      await p.screenshot({ path: `${SHOTS}/r4c_brand_home_${w}.png` });
    }
    r.nav = {};
    for (const path of pages) {
      await p.goto(BASE.replace(/\/$/, '') + path); await p.waitForTimeout(1200);
      r.nav[path] = await p.evaluate(() => {
        const on = [...document.querySelectorAll('.nav-link.on')];
        const off = [...document.querySelectorAll('.nav-link:not(.on)')];
        const st = e => { const s = getComputedStyle(e);
          return { text: e.innerText.trim(), color: s.color, bg: s.backgroundColor, border: s.borderColor }; };
        return { on: on.map(st), off: off.map(st) };
      });
      if (SHOTS && w === 390 && path === '/learn') await p.screenshot({ path: `${SHOTS}/r4c_brand_nav_learn_390.png` });
    }
    out.widths[w] = r; await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def representative_snapshot(engine, seed=4801):
    """The synthetic data of a rolling round on the approved schedule v4 window, as the
    scheduler would create it, **before** publication: this weekend's Friday 00:00 -
    Monday 00:00 SAST window and Sunday 14:00 close when at least three hours remain,
    otherwise next weekend's; 20 synthetic fixtures spread from an hour from now (or
    the window start) to before the window end (internally consistent: every
    competitive fixture lies in the window and in that weekend's research week).
    Returns ``(schedule code, round code, window start, window end, close, snapshot)``."""
    import sqlalchemy as sa
    from pg_helpers import unique

    from diski9.backend.db import transaction
    from diski9.backend.db.schema import round_schedules
    from diski9.backend.devdata import dev_snapshot
    from diski9.backend.services import rolling
    from diski9.backend.services import rounds as svc
    from diski9.challenge.config import get_config

    now = now_of(engine)
    for weeks in (0, 1, 2):
        iso = (now + timedelta(days=7 * weeks)).isocalendar()
        start, end = svc.weekly_window(rolling.ROLLING_WINDOW_RULE, iso.year, iso.week)
        close = rolling.entry_close(rolling.ROLLING_PUBLISH_RULE, start)
        if close - now >= timedelta(hours=3):
            break
    first = max(start, now) + timedelta(hours=1)
    spacing = (end - timedelta(minutes=30) - first) / 19
    code = rolling_schedule(engine, close_at=close.astimezone(ZoneInfo("UTC")))
    with transaction(engine) as conn:
        cfg = conn.execute(sa.select(round_schedules.c.config_version)
                           .where(round_schedules.c.code == code)).scalar_one()  # fmt: skip
    rcode = unique("dev-r4cb")
    snap = dev_snapshot(rcode, now, first, seed=seed, spacing=spacing, config=get_config(cfg))
    assert all(start <= f.kickoff < end for f in snap.fixtures)
    return code, rcode, start, end, close, snap


def publish_representative(engine, op, prepared):
    """Publish a round prepared by :func:`representative_snapshot` (Friday publication)."""
    from diski9.backend.services import rounds as svc

    code, rcode, start, end, close, snap = prepared
    v = svc.create_round(engine, op, code=rcode, window_start=start, window_end=end,
                         schedule_code=code, development=True)  # fmt: skip
    view = svc.publish_round(engine, op, v.id, snap, source="development")
    assert view.deadline_at == close and view.window_end_at == end
    return view


def representative_round(engine, op):
    """A representative rolling round (:func:`representative_snapshot`), published."""
    return publish_representative(engine, op, representative_snapshot(engine))


def test_amber_branding_and_unchanged_functional_colours(stack):  # noqa: F811
    engine, op, backend, base = stack["engine"], stack["op"], stack["backend"], stack["base"]
    view = representative_round(engine, op)
    backend.round_id = view.id
    head = (f"const BASE = {json.dumps(base)}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    res = subprocess.run(["node", "-e", head + SCRIPT], capture_output=True, text=True,
                         timeout=300, cwd=ROOT)  # fmt: skip
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["errors"] == [], out["errors"]
    labels = {"/": "Home", "/lab": "Match Lab", "/challenge/me": "My Challenge",
              "/learn": "Training Ground", "/leaderboards": "Leaderboard"}  # fmt: skip
    inactive = None
    for w, r in out["widths"].items():
        # the four approved changes
        assert r["shield"] == 1 and r["football"] == 0 and r["iconColor"] == AMBER, (w, r)
        assert r["iconSize"] >= 56, (w, r)  # same size as before (clamp 56-72 px)
        assert r["tagline"] == AMBER and r["brand"] == AMBER, (w, r)
        for path, nav in r["nav"].items():
            assert [x["text"] for x in nav["on"]] == [labels[path]], (w, path, nav)
            on = nav["on"][0]
            assert on["color"] == AMBER and on["bg"] == AMBER_DIM, (w, path, on)
            if w == "390":  # the phone grid's active border is amber too
                assert on["border"] == "rgb(242, 184, 75)" or "242, 184, 75" in on["border"], on
            for off in nav["off"]:  # inactive tabs: unchanged, never amber
                assert off["color"] != AMBER and off["bg"] != AMBER_DIM, (w, path, off)
                inactive = inactive or off["color"]
                assert off["color"] == inactive, (w, path, off)
        # functional colours unchanged
        assert r["heading"] == "rgb(230, 237, 243)", (w, r)  # the white heading (--text)
        assert r["learnTitle"] == BLUE and BLUE in r["learnShadow"], (w, r)
        assert TEAL in r["competeShadow"] and r["step"] == TEAL, (w, r)
        assert r["countdown"] == AMBER, (w, r)  # the countdown was already amber (P8-R4AB-FINAL)
        assert r["primary"] in (TEAL, None), (w, r)  # teal primary buttons, where shown
        assert r["overflow"] == 0, (w, r)
