"""Phase 8 CP2B.2 in a real browser (record §15.62): European research rows and the
Match Lab, signed out and signed in (the test authentication provider), at 390, 768
and 1280 px, on synthetic data in disposable databases. No provider request.

* Home: the existing layout and cards; the Learn & Research count includes the
  European matches; the research list shows them as UCL / UEL rows.
* Match Lab: State B for a fresh, three-group European match (market-implied
  starting point, no edge or EV, Your View available; signed in, the research view
  is saved as an ordinary live research row); State C for a European match without
  prices (the production reason, no Your View).
* With the competition switched off (the shipped default) nothing European shows.

Screenshots only when ``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from auth_helpers import FakeProvider, make_settings
from test_backend_phase8_cp3a5 import SwitchableBackend, _football, research_kickoff
from test_backend_phase8_r4ab_browser import _browser_ready
from test_backend_phase8_r4c_browser import _user_id

from diski9 import leagues
from diski9.backend.db import transaction

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "correct horse battery 42"
UCL_B, UCL_C, UEL_B = 7101, 7102, 7201

pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")


def _book(lh, la, margin):
    from diski9.screener import goal_model as gm

    p = gm.markets(lh, la)

    def o(q):
        return f"{1 / (q * margin):.2f}"

    return {"1": [("Home", o(p["home"])), ("Draw", o(p["draw"])), ("Away", o(p["away"]))],
            "8": [("Yes", o(p["btts_yes"])), ("No", o(p["btts_no"]))],
            "5": [("Over 2.5", o(p["over"])), ("Under 2.5", o(p["under"]))]}  # fmt: skip


FIRST_PAGE_CAP = timedelta(hours=12)  # before the shared store's first match (now + 1 day)


def european_kickoffs(now: datetime) -> tuple[float, datetime, datetime]:
    """(seconds to wait first, Champions League kick-off, Europa League kick-off) for the
    synthetic European matches (record §15.69). The CP3A-5 helper keeps them upcoming
    and inside the research week; capped at 12 hours ahead they sort before the store's
    own matches (from now + 1 day), so they are on the research list's first page on any
    day (on a Monday the helper alone chose Thursday, behind 16 domestic matches). The
    Europa League match follows by up to 30 minutes, never past the week's end."""
    from diski9.app.challenge.home import research_week

    wait, kickoff = research_kickoff(now)
    start = now + timedelta(seconds=wait)
    kickoff = min(kickoff, start + FIRST_PAGE_CAP)
    end = research_week(start)[1]
    return wait, kickoff, kickoff + min(timedelta(minutes=30), (end - kickoff) / 2)


def _european(store, now: datetime, kickoff: datetime, uel_kickoff: datetime) -> None:
    from diski9.ingestion.fixtures import store_fixtures
    from diski9.odds.collect import OddsPage, reconcile_pages
    from diski9.screener import cache
    from tests.factories import fixture_item, odds_item, seed_competition

    seen = now - timedelta(minutes=30)
    good = {b: _book(1.55, 1.15, m) for b, m in ((8, 1.05), (11, 1.06), (4, 1.04))}
    with store.begin() as conn:
        seed_competition(conn, 2, years=(2026,), name="UEFA Champions League")
        seed_competition(conn, 3, years=(2026,), name="UEFA Europa League")
        store_fixtures(conn, [
            fixture_item(UCL_B, 1, 10, league=2, kickoff=kickoff, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UCL_C, 2, 11, league=2, kickoff=kickoff, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UEL_B, 10, 2, league=3, kickoff=uel_kickoff,
                         status="NS", round_name="League Stage - 6"),
        ], lambda: now)  # fmt: skip
        for lg, fid, k in ((2, UCL_B, kickoff), (3, UEL_B, uel_kickoff)):
            page = OddsPage(seen, [odds_item(fid, good, league=lg, kickoff=k,
                                             update=seen.isoformat())], 1, 2)  # fmt: skip
            reconcile_pages(conn, lg, 2026, [page], clock=lambda: seen)
        cache.refresh(conn, [UCL_B, UCL_C, UEL_B], now, now)


@pytest.fixture
def stack(engine, tmp_path, monkeypatch):
    from werkzeug.serving import make_server

    from diski9.app import ScreenerData, create_app
    from diski9.app import app as appmod
    from diski9.backend.auth.web import AuthRuntime
    from tests.test_app import _free_port

    wait, kickoff, uel_kickoff = european_kickoffs(datetime.now(UTC))
    if wait:
        time.sleep(wait)  # the week's last minutes: use the new week (as CP3A-5)
    base = datetime.now(UTC).replace(microsecond=0)
    store = _football(tmp_path, base)
    _european(store, base, kickoff, uel_kickoff)
    backend = SwitchableBackend(engine, None)  # no published round: the research list
    monkeypatch.setattr(appmod, "competition_backend", lambda auth: backend)
    provider = FakeProvider()
    app = create_app(ScreenerData(store, ttl_seconds=0),
                     auth=AuthRuntime.create(engine, make_settings(), provider))  # fmt: skip
    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {"base": f"http://127.0.0.1:{port}/", "engine": engine, "provider": provider}
    finally:
        server.shutdown()


def enable(monkeypatch, on: bool):
    for cid, cfg in list(leagues.EUROPEAN_COMPETITIONS.items()):
        monkeypatch.setitem(leagues.EUROPEAN_COMPETITIONS, cid,
                            dataclasses.replace(cfg, research_enabled=on))  # fmt: skip


SCRIPT = r"""
const { chromium } = require('playwright');
const idle = async (p, ms = 400) => { await p.waitForTimeout(ms);
  await p.waitForFunction(() => !document.querySelector('._dash-loading-callback'), null,
                          { timeout: 20000 }).catch(() => {}); };
const overflow = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
const label = async (p) => p.evaluate(() => {
  if (document.getElementById('synthetic-label')) return;
  const b = document.createElement('div'); b.id = 'synthetic-label';
  b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
  b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
  document.body.appendChild(b); });
const shot = async (p, name, w, full) => { if (!SHOTS) return; await label(p);
  await p.waitForTimeout(250);
  await p.screenshot({ path: `${SHOTS}/cp2b2_${name}_${w}.png`, fullPage: !!full }); };
// CP9.6-B/C: the Match Lab text across all four stages (only one is shown at a time)
const stagesText = async (p) => { let t = '';
  for (const k of ['identify', 'investigate', 'evaluate', 'decide']) {
    await p.locator('.lab-tab.t-' + k).click(); await p.waitForTimeout(150);
    t += '\n' + await p.locator('#lab-root').innerText(); }
  return t; };
const lab = async (p, fid) => { await p.goto(BASE + `lab?fixture=${fid}&ctx=research`);
  await p.waitForFunction(() => ((document.querySelector('#lab-root') || {}).innerText || '')
    .toLowerCase().includes('model calculated'), null, { timeout: 25000 }); await idle(p, 800); };
(async () => {
  const b = await chromium.launch(); const out = { errors: [], runs: {} };
  let state;
  if (SIGNED_IN) {
    const c0 = await b.newContext(); const p0 = await c0.newPage();
    await p0.goto(BASE + 'auth/sign-in'); await p0.fill('#email', EMAIL);
    await p0.fill('#password', PASSWORD); await p0.click('button[type=submit]');
    await p0.waitForURL(/welcome/); await p0.fill('#username', USERNAME);
    await p0.check('input[name=age_confirmed]'); await p0.check('input[name=accept_terms]');
    await p0.click('button[type=submit]');
    await p0.waitForURL(u => !/\/account\/welcome|\/auth\/sign-in/.test(String(u)), { timeout: 15000 });
    state = await c0.storageState(); await c0.close();
  }
  const tag = SIGNED_IN ? 'signed_in' : 'guest';
  for (const w of [390, 768, 1280]) {
    const c = await b.newContext({ viewport: { width: w, height: w === 390 ? 844 : (w === 768 ? 1024 : 900) },
                                   deviceScaleFactor: 2, storageState: state });
    const p = await c.newPage(); p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const r = {};
    await p.goto(BASE); await p.waitForSelector('.pb-compete'); await idle(p, 1500);
    r.cards = await p.locator('.pb-card').count();
    r.research = await p.locator('.pb-learn, .pb-card').first().innerText();
    r.list = await p.locator('#screener-root').innerText().catch(() => '');
    r.overflowHome = await overflow(p);
    await shot(p, `home_${tag}`, w);
    await p.locator('#screener-root').scrollIntoViewIfNeeded().catch(() => {});
    await shot(p, `list_${tag}`, w);
    if (CHECK_LAB) {
      await lab(p, UCL_B);
      r.labB = await stagesText(p);
      r.yourView = await p.locator('#lab-reset').count();
      r.overflowB = await overflow(p);
      await shot(p, `lab_state_b_${tag}`, w);
      if (SIGNED_IN && w === 1280) {
        await p.locator('.lab-tab.t-evaluate').click();
        await p.locator('#ctx-home').waitFor({ state: 'visible' });
        await p.locator('#ctx-home').fill('0.30'); await p.locator('#ctx-home').press('Tab');
        await idle(p, 2000);
        r.adjusted = await p.locator('#lab-home-input').inputValue();
        await shot(p, `lab_your_view_${tag}`, w);
      }
      await lab(p, UCL_C);
      r.labC = await stagesText(p);
      r.resetC = await p.locator('#lab-reset').count();
      r.overflowC = await overflow(p);
      await shot(p, `lab_state_c_${tag}`, w);
    }
    out.runs[w] = r; await c.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run(stack, signed_in: bool, check_lab: bool = True) -> dict:
    email, username = f"cp2b2-{os.getpid()}@example.com", f"euro{os.getpid() % 100000}"
    if signed_in:
        stack["provider"].add_user(email, PASSWORD)
    head = "".join(f"const {k} = {json.dumps(v)};\n" for k, v in {
        "BASE": stack["base"], "SHOTS": os.environ.get("DISKI9_SHOTS", ""),
        "SIGNED_IN": signed_in, "CHECK_LAB": check_lab, "EMAIL": email,
        "PASSWORD": PASSWORD, "USERNAME": username, "UCL_B": UCL_B, "UCL_C": UCL_C}.items())  # fmt: skip
    res = subprocess.run(["node", "-e", head + SCRIPT], capture_output=True, text=True,
                         timeout=600, cwd=ROOT)  # fmt: skip
    assert res.returncode == 0, res.stderr[-4000:]
    out = json.loads(res.stdout.strip().splitlines()[-1])
    out["username"] = username
    if os.environ.get("DISKI9_SHOTS"):
        with Path(os.environ["DISKI9_SHOTS"], "cp2b2_results.json").open("a") as f:
            f.write(json.dumps(out) + "\n")
    return out


def _check_lab(r):
    b, c = r["labB"], r["labC"]
    assert "UCL" in b and "Market-implied Model" in b, b[:600]
    assert "not an independent advantage" in b or "No edge" in b or "edge" in b.lower()
    assert "Your value check" not in b and r["yourView"] == 1
    assert "Diski 9 model probabilities are not available for European competitions." in c
    assert "No bookmaker prices are available for this match." in c and r["resetC"] == 0
    assert r["overflowB"] <= 0 and r["overflowC"] <= 0


@pytest.mark.parametrize("signed_in", [False, True], ids=["guest", "signed_in"])
def test_european_research_rows_and_match_lab(stack, monkeypatch, signed_in):
    enable(monkeypatch, True)
    out = _run(stack, signed_in)
    assert out["errors"] == [], out["errors"]
    for w, r in out["runs"].items():
        assert r["cards"] == 2, (w, r["cards"])  # the existing two informational cards
        assert r["overflowHome"] <= 0, w
        assert "UCL" in r["list"] and "UEL" in r["list"], (w, r["list"][:800])
        _check_lab(r)
    if signed_in:
        # the market-implied baseline (1.55, the synthetic prices' goals) plus 0.30
        assert float(out["runs"]["1280"]["adjusted"]) == pytest.approx(1.85, abs=0.011)
        uid = _user_id(stack["engine"], out["username"])
        with transaction(stack["engine"]) as conn:
            rows = conn.execute(sa.text(
                "SELECT context_kind, snapshot_id, model_context FROM app.your_view_adjustments"
                " WHERE user_id = :u AND fixture_id = :f"), {"u": uid, "f": UCL_B}).all()  # fmt: skip
        assert len(rows) == 1 and rows[0].snapshot_id is None, rows  # ordinary live research
        assert rows[0].model_context.startswith("mi"), rows  # the market-implied baseline
        # opening the State C match afterwards (record §15.62) loaded and saved nothing
        with transaction(stack["engine"]) as conn:
            c_rows = conn.execute(sa.text(
                "SELECT count(*) FROM app.your_view_adjustments WHERE user_id = :u AND "
                "fixture_id = :f"), {"u": uid, "f": UCL_C}).scalar_one()  # fmt: skip
        assert c_rows == 0


def test_nothing_european_shows_while_switched_off(stack, monkeypatch):
    enable(monkeypatch, False)  # switched off for this test (CP4C: on in the code); data cached
    out = _run(stack, False, check_lab=False)
    assert out["errors"] == [], out["errors"]
    for w, r in out["runs"].items():
        assert "UCL" not in r["list"] and "UEL" not in r["list"], (w, r["list"][:800])
