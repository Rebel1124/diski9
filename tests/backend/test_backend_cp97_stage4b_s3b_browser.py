"""CP9.7 Stage 4B C1/C4 (owner, 14 Dec 2026): the browser-to-database-to-Lucy portfolio
workflow on an evaluation-style development round, in a real browser on the disposable
PostgreSQL database.

The round mirrors the S3 evaluation round: 16 fixtures in two leagues (EPL and PSL),
synthetic odds, published under the recorded development two-league exception. A
synthetic account signs in through Diski 9's own pages (in-memory test identity provider:
no Supabase, no network) and:

1. opens the Weekly Challenge: the round is open (not "unavailable"), with the
   development ribbon and the 16 fixtures;
2. clicks nine picks: they save to the account automatically (checked in the database);
3. Lucy's own read-only portfolio tool reads exactly those nine picks, for the same round
   and edition (the tool Lucy calls; no model, no provider call);
4. confirms the portfolio on Review & Submit, then Lucy's tool reads the submission;
5. My Challenge labels the round as a development round with synthetic odds.

Screenshots are written only when ``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from auth_helpers import FakeProvider, make_settings
from pg_helpers import unique
from svc_helpers import principal, this_week, weekend_config
from test_app_persistence import PinnedBackend
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    no_provider_calls,
    store,
    store_path,
)
from test_backend_owner_tools import tools as owner_tools
from test_backend_phase8_cp3a5 import _football
from test_backend_phase8_r4ab_browser import _browser_ready
from test_backend_phase8_r4c_browser import _user_id

from diski9.backend.db import db_now, transaction
from diski9.backend.devdata import dev_snapshot
from diski9.backend.services import drafts
from diski9.backend.services import entries as es
from diski9.backend.services import rounds as svc
from diski9.challenge.structured import make_outcome

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "correct horse battery 42"
LEAGUES = {39: "EPL", 288: "PSL"}

pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

SCRIPT = r"""
const { chromium } = require('playwright');
const fs = require('fs');
const wait = async (name) => { console.log('READY ' + name);
  while (!fs.existsSync(FLAGS + '/' + name)) await new Promise(r => setTimeout(r, 200)); };
const shot = async (p, name) => { if (!SHOTS) return;
  await p.screenshot({ path: `${SHOTS}/s3b_${name}.png`, fullPage: false }); };
(async () => {
  const b = await chromium.launch(); const out = { errors: [] };
  const ctx0 = await b.newContext(); const p0 = await ctx0.newPage();
  await p0.goto(BASE + 'auth/sign-in'); await p0.fill('#email', EMAIL);
  await p0.fill('#password', PASSWORD); await p0.click('button[type=submit]');
  await p0.waitForURL(/welcome/); await p0.fill('#username', USERNAME);
  await p0.check('input[name=age_confirmed]'); await p0.check('input[name=accept_terms]');
  await p0.click('button[type=submit]');
  await p0.waitForURL(u => !/\/account\/welcome|\/auth\/sign-in/.test(String(u)), { timeout: 15000 });
  const state = await ctx0.storageState();
  const ctx = await b.newContext({ storageState: state, viewport: { width: 1280, height: 1000 } });
  const p = await ctx.newPage(); p.on('pageerror', e => out.errors.push(e.message));
  // 1. the round is open, labelled, with its 16 fixtures
  await p.goto(BASE); await p.waitForSelector('#ch-root .ch-builder', { state: 'attached', timeout: 30000 });
  await p.waitForTimeout(2500);
  if (!(await p.locator('#ch-root .ch-builder').isVisible())) {
    await shot(p, 'debug_hidden');
    throw new Error('builder hidden; page: ' + (await p.locator('body').innerText()).slice(0, 2500)); }
  out.devRibbon = await p.locator('.ch-dev-ribbon').allInnerTexts();
  out.demoRibbon = await p.locator('.ch-demo-ribbon').count();
  out.root = await p.locator('#ch-root').innerText();
  out.fixtures = await p.locator('.ch-fixture, .ch-fx').count();
  await shot(p, 'builder_open');
  // 2. nine picks by click (chosen by Python from the buttons shown); saved automatically
  const shown = await p.evaluate(() => [...document.querySelectorAll('button[id]')]
    .map(b => b.id).filter(i => i.includes('"t":"pick"')));
  console.log('PICKABLE ' + JSON.stringify(shown));
  await wait('picks');
  const PICKS = JSON.parse(fs.readFileSync(FLAGS + '/picks', 'utf8'));
  for (const id of PICKS) {
    const btn = p.locator(`[id='${id}']`); await btn.scrollIntoViewIfNeeded();
    await btn.click(); await p.waitForTimeout(500); }
  await p.waitForTimeout(2500);
  out.saveNote = await p.locator('#ch-root').innerText();
  await shot(p, 'nine_picks');
  await wait('saved');
  // 4. the owner confirms on Review & Submit
  await p.click(`[id='{"i":"stepper","t":"nav","to":"review"}']`);
  await p.waitForSelector(`[id='{"i":0,"t":"submit"}']`, { timeout: 30000 });
  await p.waitForTimeout(800); await shot(p, 'review');
  out.review = await p.locator('#ch-root').innerText();
  await p.click(`[id='{"i":0,"t":"submit"}']`);
  await p.waitForSelector('.ch-modal-title', { timeout: 30000 }); await p.waitForTimeout(800);
  out.modal = await p.locator('.ch-modal').innerText(); await shot(p, 'confirmed');
  await wait('confirmed');
  // 5. My Challenge
  await p.goto(BASE + 'challenge/me'); await p.waitForTimeout(3000);
  out.mine = await p.locator('#ch-root').innerText(); await shot(p, 'my_challenge');
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _now(engine):
    with transaction(engine) as conn:
        return db_now(conn)


def _evaluation_round(engine, op):
    """16 fixtures, EPL and PSL alternately, synthetic odds; published with the recorded
    development two-league exception (as ``dev-open --allow-two-leagues``)."""
    code = unique("dev-s3b-eval")
    now = _now(engine)
    snap = dev_snapshot(code, now, now + timedelta(hours=4), fixtures=16, seed=4512,
                        config=weekend_config(engine))  # fmt: skip
    ids = list(LEAGUES)
    lg = {f.fixture_id: ids[i % 2] for i, f in enumerate(snap.fixtures)}
    outs = tuple(
        make_outcome(
            o.fixture_id,
            o.market,
            o.outcome,
            o.market_probability,
            o.reference_odds,
            o.model_probability,
            o.bookmaker_groups,
            o.latest_observation_at,
            lg[o.fixture_id],
        )  # fmt: skip
        for o in snap.outcomes
    )
    fx = tuple(replace(f, league_id=lg[f.fixture_id], league=LEAGUES[lg[f.fixture_id]])
               for f in snap.fixtures)  # fmt: skip
    snap = replace(snap, outcomes=outs, fixtures=fx)
    start, end = this_week(snap.window, now)  # this research week's round (as publish_dev)
    rv = svc.create_round(engine, op, code=code, window_start=start, window_end=end,
                          development=True)  # fmt: skip
    view = svc.publish_round(engine, op, rv.id, snap, source="development",
                             development_two_leagues=True)  # fmt: skip
    return view, snap


@pytest.fixture
def stack(engine, tmp_path, monkeypatch):
    from werkzeug.serving import make_server

    from diski9.app import ScreenerData, create_app
    from diski9.app import app as appmod
    from diski9.backend.auth.web import AuthRuntime
    from tests.test_app import _free_port

    op = principal(engine, role="operator")
    view, snap = _evaluation_round(engine, op)
    backend = PinnedBackend(engine, view.id)
    monkeypatch.setattr(appmod, "competition_backend", lambda auth: backend)
    from datetime import UTC, datetime

    base = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=20)
    data = ScreenerData(_football(tmp_path, base), ttl_seconds=0)
    provider = FakeProvider()
    app = create_app(data, auth=AuthRuntime.create(engine, make_settings(), provider))
    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {"base": f"http://127.0.0.1:{port}/", "engine": engine, "view": view,
               "snap": snap, "provider": provider, "flags": tmp_path}  # fmt: skip
    finally:
        server.shutdown()


def _shown_keys(snap, shown: list) -> list[dict]:
    """Nine completable picks among the buttons the builder shows, chosen with the
    builder's own blocking rules."""
    from diski9.challenge.structured import selection_blocks

    keys = {json.loads(i)["k"] for i in shown}
    pool = [o for o in snap.outcomes if "|".join(map(str, o.key)) in keys]
    from diski9.challenge.structured import assess_outcome

    cfg = snap.config
    need = dict(zip(cfg.bucket_codes, cfg.sizes, strict=True))
    by_bucket: dict = {}
    for o in pool:
        a = assess_outcome(o, snap.snapshot_at, cfg)
        if a.eligible:
            by_bucket.setdefault(a.bucket, []).append(o)
    chosen, used = [], set()
    # the scarcest bucket first, one pick per fixture; every step checked by the builder
    for code in sorted(need, key=lambda c: len(by_bucket.get(c, []))):
        for o in by_bucket.get(code, []):
            if sum(1 for c in chosen if assess_outcome(c, snap.snapshot_at, cfg).bucket
                   == code) == need[code]:  # fmt: skip
                break
            if o.fixture_id in used:
                continue
            if selection_blocks(chosen, snap.outcomes, snap.snapshot_at, cfg).get(o.key) is None:
                chosen.append(o)
                used.add(o.fixture_id)
    assert len(chosen) == 9, (len(shown), len(pool))
    return [{"fixture_id": o.fixture_id, "market": str(o.market), "outcome": str(o.outcome)}
            for o in chosen]  # fmt: skip


def test_browser_to_database_to_lucy_portfolio_workflow(stack, store):  # noqa: F811
    engine, view, snap = stack["engine"], stack["view"], stack["snap"]
    email, username = f"s3b-{os.getpid()}@example.com", f"sthreeb{os.getpid() % 100000}"
    stack["provider"].add_user(email, PASSWORD)
    flags = stack["flags"]
    head = (f"const BASE = {json.dumps(stack['base'])}; const FLAGS = {json.dumps(str(flags))}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))}; "
            f"const EMAIL = {json.dumps(email)}; const PASSWORD = {json.dumps(PASSWORD)}; "
            f"const USERNAME = {json.dumps(username)};\n")  # fmt: skip
    proc = subprocess.Popen(["node", "-e", head + SCRIPT], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, cwd=ROOT)  # fmt: skip

    shown: list = []

    def until(name):
        for line in proc.stdout:
            if line.startswith("PICKABLE "):
                shown.extend(json.loads(line[len("PICKABLE ") :]))
                continue
            if line.strip() == f"READY {name}":
                return
            if line.startswith("{"):
                raise AssertionError("journey ended early: " + line)
        raise AssertionError(proc.stderr.read())

    until("picks")
    keys = _shown_keys(snap, shown)
    picks = [json.dumps({"k": f"{k['fixture_id']}|{k['market']}|{k['outcome']}", "t": "pick"},
                        separators=(",", ":"), sort_keys=True) for k in keys]  # fmt: skip
    (flags / "picks").write_text(json.dumps(picks))
    until("saved")
    p = principal(engine, user_id=_user_id(engine, username))
    p = replace(p, features=frozenset({"lucy.research"}))
    # 2. the nine clicked picks are saved to this account, for this round
    d = drafts.get_draft(engine, p, view.id)
    saved = [(s["fixture_id"], s["market"], s["outcome"]) for s in d.selections]
    assert saved == [(k["fixture_id"], k["market"], k["outcome"]) for k in keys]
    # 3. Lucy's tool reads exactly those picks, same round code and edition
    t = owner_tools(engine, p, store, include_development=True)
    res = t.portfolio_snapshot(view.code)
    assert res.status == "ok", (res.reason, res.message)
    assert res.data["round"]["code"] == view.code and res.data["round"]["development"]
    assert [r["selection_key"] for r in res.data["draft"]["rows"]] == \
        [f"{k['fixture_id']}|{k['market']}|{k['outcome']}" for k in keys]  # fmt: skip
    assert svc.current_snapshot(engine, view.id).fingerprint == snap.fingerprint
    (flags / "saved").write_text("go")
    until("confirmed")
    entry = es.get_entry(engine, p, view.id)
    assert entry.current is not None and len(entry.current.selections) == 9
    after = t.portfolio_snapshot(view.code).data
    assert after["submission"]["submission_version"] == entry.current.version
    (flags / "confirmed").write_text("go")
    stdout, stderr = proc.communicate(timeout=300)
    assert proc.returncode == 0, stderr
    out = json.loads(stdout.strip().splitlines()[-1])
    assert out["errors"] == [], out["errors"]
    # 1. open, labelled, 16 fixtures, never the demonstration round
    assert out["devRibbon"] and "synthetic odds, evaluation only" in out["devRibbon"][0]
    assert out["demoRibbon"] == 0
    assert "Not enough eligible fixtures" not in out["root"]
    assert "16 in 2 leagues" in out["root"], out["root"][:1500]
    assert "Saved to your account" in out["saveNote"]
    assert "development round" in out["review"].lower()
    # 5. My Challenge: development label, not "unavailable"
    assert "Development · synthetic odds, evaluation only" in out["mine"], out["mine"][:1500]
    assert "UNAVAILABLE" not in out["mine"].upper().split("THIS ROUND", 1)[-1][:200]
    time.sleep(0)
