"""Phase 8 R4-B in a real browser on real PostgreSQL (record §15.29): Home's two cards
and the one list in each participation state, at 390, 768 and 1280 px.

* preparation (no round; the schedule's opening ahead): the countdown in blue, the
  research list;
* open (a published rolling-entry round): the countdown in teal, the challenge list
  with a research-only fixture and a universe fixture that is not currently eligible;
* closing soon (under two hours): the countdown in amber;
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
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from auth_helpers import FakeProvider, make_settings
from rolling_helpers import now_of, publish_rolling, reprice
from svc_helpers import principal
from test_backend_phase8_cp3a5 import SwitchableBackend, _football

from diski9.backend.services import editions
from diski9.backend.services import rounds as rsvc

ROOT = Path(__file__).resolve().parents[2]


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
      [await p.locator('#pb-countdown').innerText(), await p.locator('#pb-countdown').getAttribute('class')] : null;
    r.actions = await p.locator('.pb-compete .pb-actions > *').allInnerTexts();
    r.research = await p.locator('#screener-root').isVisible();
    r.builder = await p.locator('#ch-root').isVisible();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (SHOTS) await p.screenshot({ path: `${SHOTS}/r4b_${STATE}_${w}.png` });
    if (r.builder) {
      r.count = await p.locator(`[id='{"i":0,"t":"fx-count"}']`).innerText();
      r.ineligibleCards = await p.locator('.ch-fx-ineligible').count();
      const tag = p.locator('.ch-fx-info').first();
      if (await tag.count()) {
        await tag.scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
        if (SHOTS) await p.screenshot({ path: `${SHOTS}/r4b_${STATE}_list_${w}.png` });
      }
    } else if (r.research) {
      await p.locator('#screener-root').scrollIntoViewIfNeeded(); await p.waitForTimeout(300);
      r.week = await p.locator('#research-week').innerText();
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
    data = ScreenerData(_football(tmp_path, base), ttl_seconds=0)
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

    # preparation: no round, the opening 2 days 14 hours 32 minutes ahead
    backend.round_id = None
    now = now_of(engine)
    target = now + timedelta(days=2, hours=14, minutes=32)
    monkeypatch.setattr(home, "schedule_target", lambda b: (now, target))
    for w, r in check("preparation").items():
        assert r["state"] == "Upcoming" and r["research"] and not r["builder"], (w, r)
        assert r["countdown"][0].startswith("Scheduled to open in 2d 14h"), (w, r)
        assert "pb-cd-upcoming" in r["countdown"][1], (w, r)
        assert r["actions"] == ["How to play", "Try the demonstration round"], (w, r)

    # open: a rolling round with one universe fixture unpriced in its latest edition
    def unpriced(snap):
        gone = min(snap.fixtures, key=lambda f: f.kickoff).fixture_id  # on the first page
        return dataclasses.replace(snap, outcomes=tuple(o for o in snap.outcomes
                                                        if o.fixture_id != gone))  # fmt: skip

    view, snap, _ = publish_rolling(engine, op, seed=4501, close_in=timedelta(days=1),
                                    first_kickoff_in=timedelta(hours=3), transform=unpriced)  # fmt: skip
    backend.round_id = view.id
    for w, r in check("open").items():
        assert r["state"] == "Open" and r["builder"] and not r["research"], (w, r)
        assert r["countdown"][0].startswith("Time remaining: 1d") or \
            r["countdown"][0].startswith("Time remaining: 23h"), (w, r)  # fmt: skip
        assert "pb-cd-open" in r["countdown"][1], (w, r)
        assert r["actions"] == ["Build your portfolio"], (w, r)
        assert "research only" in r["count"] and r["ineligibleCards"] == 1, (w, r)

    # closing soon: under two hours, amber
    soon, ssnap, _ = publish_rolling(engine, op, seed=4502, close_in=timedelta(minutes=95),
                                     first_kickoff_in=timedelta(hours=3))  # fmt: skip
    backend.round_id = soon.id
    for w, r in check("closing_soon").items():
        assert r["countdown"][0].startswith("Time remaining: 1h 3"), (w, r)
        assert "pb-cd-soon" in r["countdown"][1], (w, r)

    # temporarily unavailable: every price in the latest edition observed 7 hours ago
    editions.publish_edition(engine, rsvc.SYSTEM, soon.id,
                             reprice(ssnap, now_of(engine),
                                     observed=now_of(engine) - timedelta(hours=7)),
                             source="development")  # fmt: skip
    for w, r in check("stale").items():
        assert r["state"] == "Paused" and r["status"] == home.MSG_STALE, (w, r)
        assert r["builder"] and r["countdown"] is None and r["actions"] == [], (w, r)

    # closed: the lock step has run; research after the close
    closed, _, _ = publish_rolling(engine, op, seed=4503, close_in=timedelta(seconds=5),
                                   first_kickoff_in=timedelta(hours=3))  # fmt: skip
    from svc_helpers import wait_until

    wait_until(engine, rsvc.get_round(engine, closed.id).deadline_at)
    rsvc.lock_round(engine, rsvc.SYSTEM, closed.id)
    backend.round_id = closed.id
    for w, r in check("closed").items():
        assert r["state"] == "Entries closed" and r["research"] and not r["builder"], (w, r)
        assert r["status"] == home.MSG_CLOSED and r["countdown"] is None, (w, r)

    # no challenge this weekend: nothing published and the publication day has passed
    backend.round_id = None
    monkeypatch.setattr(home, "schedule_target", lambda b: (now, now - timedelta(days=1)))
    for w, r in check("none").items():
        assert r["state"] == "No challenge" and r["status"] == home.MSG_NONE, (w, r)
        assert r["research"] and r["countdown"] is None, (w, r)
