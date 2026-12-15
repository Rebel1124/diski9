"""CP9.7 Stage 2d: the authenticated Lucy-assisted Your View journey in a real browser
on the disposable PostgreSQL database (D-3 reload and stale-tab protection, Stage 2a
research reuse notice).

* **Authentication**: a synthetic account signs in and onboards through Diski 9's own
  sign-in pages, sessions, cookies and CSRF (``AuthRuntime``), with the in-memory test
  identity provider (``auth_helpers.FakeProvider``: no Supabase, no network). Every
  browser request is served for that session's principal (``current_principal``).
* **Activation**: ``DISKI9_LUCY_YOUR_VIEW_APPLY=1`` is set only in this test process
  (``monkeypatch``; removed afterwards) and ``app_0016`` exists on the disposable
  database, so ``create_app`` builds the production desk: ``PostgresApprovalRecorder``,
  ``SharedProposalBook`` and the research run lock (no test doubles).
* **Research and model**: the research is the offline demonstration investigation
  (scripted transport, no provider call) stored in PostgreSQL for the signed-in account;
  Lucy's conversation is a scripted offline model that calls ``propose_your_view`` as a
  live model would. This proves the integration, not live model behaviour.
"""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import threading
from pathlib import Path

import pytest
import sqlalchemy as sa
from auth_helpers import FakeProvider, make_settings
from test_backend_phase8_r4ab_browser import _browser_ready
from test_backend_phase8_r4c_browser import _user_id

from diski9.app import ScreenerData, create_app, lucy_your_view
from diski9.app.lucy_proposal_desk import YourViewDesk
from diski9.backend.auth import privileged as pv
from diski9.backend.db import transaction
from diski9.backend.repositories import your_view_approvals as ap
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services import your_view as yv
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy import research as lr
from diski9.lucy.collaboration import JudgementDesk
from diski9.lucy.demo import demo_runtime, ticking
from diski9.lucy.demo_research import DemoAssessmentClient
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.model import FunctionCall, ModelStep, ScriptedModel
from diski9.lucy.production import principal_loader
from diski9.lucy.service import LucyService
from diski9.lucy.sessions import SessionStore
from diski9.research_providers.openai_responses import ASSESSMENT, OpenAIResponsesProvider
from diski9.research_service import reuse
from tests import demo_store as D

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "correct horse battery 42"
APPS = "match_research.your_view_applications"

pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

COMMON = r"""
const { chromium } = require('playwright');
const fs = require('fs');
const wait = async (name) => { console.log('READY ' + name);
  while (!fs.existsSync(FLAGS + '/' + name)) await new Promise(r => setTimeout(r, 200)); };
const idle = async (p, ms = 400) => { await p.waitForTimeout(ms);
  await p.waitForFunction(() => !document.querySelector('._dash-loading-callback'), null,
                          { timeout: 20000 }).catch(() => {}); };
const label = async (p) => p.evaluate(() => {
  if (document.getElementById('synthetic-label')) return;
  const b = document.createElement('div'); b.id = 'synthetic-label';
  b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
  b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
  document.body.appendChild(b); });
const shot = async (p, name) => { if (!SHOTS) return; await label(p); await p.waitForTimeout(250);
  await p.screenshot({ path: `${SHOTS}/s2d_${name}.png`, fullPage: false }); };
const cat = (c, s) => `[id='{"cat":"${c}","side":"${s}","type":"cat-adj"}']`;
const lab = async (p) => { await p.goto(BASE + `lab?fixture=${FID}&ctx=research`);
  await p.waitForSelector('#lab-root', { timeout: 30000 }); await idle(p, 1200);
  await p.locator('.lab-tab.t-evaluate').click(); await p.waitForSelector(cat('squad', 'home'));
  await idle(p, 600); };
const values = (p) => p.evaluate(() => Object.fromEntries([...document.querySelectorAll('input')]
  .filter(i => (i.id || '').includes('cat-adj')).map(i => { const o = JSON.parse(i.id);
    return [o.cat + '.' + o.side, i.value]; })));
"""

SIGN_IN = (
    COMMON
    + r"""
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext(); const p = await ctx.newPage();
  await p.goto(BASE + 'auth/sign-in'); await p.fill('#email', EMAIL);
  await p.fill('#password', PASSWORD); await p.click('button[type=submit]');
  await p.waitForURL(/welcome/); await p.fill('#username', USERNAME);
  await p.check('input[name=age_confirmed]'); await p.check('input[name=accept_terms]');
  await p.click('button[type=submit]');
  await p.waitForURL(u => !/\/account\/welcome|\/auth\/sign-in/.test(String(u)), { timeout: 15000 });
  await ctx.storageState({ path: STATE }); await b.close(); console.log('{}');
})().catch(e => { console.error(e); process.exit(1); });
"""
)

JOURNEY = (
    COMMON
    + r"""
(async () => {
  const b = await chromium.launch(); const out = { errors: [] };
  const ctx = await b.newContext({ storageState: STATE, viewport: { width: 1280, height: 1000 } });
  ctx.on('page', pg => pg.on('pageerror', e => out.errors.push(e.message)));
  // 1. the stale tab: Match Lab open with the saved Your View (version 1)
  const stale = await ctx.newPage(); await lab(stale);
  out.staleBefore = await values(stale);
  // 2. Lucy's workspace: the owner asks; Lucy's tool prepares the card (no write)
  const w = await ctx.newPage(); await w.goto(BASE + 'lucy');
  await w.waitForSelector('.lucy-page input.lucy-input, .lucy-page .lucy-input input', { timeout: 30000 });
  await w.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first()
    .fill('Apply your research to my view, just the squad and fitness areas.');
  await w.keyboard.press('Enter');
  try { await w.waitForSelector('.lucy-page .lucy-cc-yv', { timeout: 30000 }); }
  catch (err) { throw new Error('no card: ' + (await w.locator('body').innerText()).slice(0, 3000)); }
  await idle(w, 800);
  const card = () => w.locator('.lucy-page .lucy-cc-yv').first();
  out.preview = await card().innerText();
  await shot(w, 'a_preview');
  // untick the squad away and fitness rows (each rebuilt on the server)
  const labels = card().locator('.lucy-yv-list label');
  const n = await labels.count(); const untick = [];
  for (let i = 0; i < n; i++) { const t = await labels.nth(i).innerText();
    if (t.includes('Fitness') || (t.includes('Squad') && t.includes(AWAY))) untick.push(i); }
  for (const i of untick.reverse()) {
    await card().locator('.lucy-yv-list label').nth(i).locator('input').click(); await w.waitForTimeout(900); }
  out.ticked = await card().locator('.lucy-yv-list input:checked').count();
  out.selected = await card().innerText();
  await shot(w, 'b_selected');
  await wait('before_apply');  // the database is checked: nothing written so far
  await card().locator('button', { hasText: 'Apply to Your View' }).click();
  await w.waitForSelector('.lucy-page .lucy-cc-yv .lucy-cc-done', { timeout: 30000 });
  out.receipt = await card().innerText();
  await shot(w, 'c_receipt');
  await wait('applied');
  // 3. the stale tab tries to save its old version: refused by the version check
  await stale.bringToFront();
  await stale.locator(cat('tactics', 'away')).fill('0.20');
  await stale.locator(cat('tactics', 'away')).press('Tab'); await idle(stale, 2000);
  out.staleText = await stale.locator('#lab-root').innerText();
  await shot(stale, 'd_stale_conflict');
  await wait('stale_saved');
  // 4. reload: the newly approved view
  await lab(stale); out.reloaded = await values(stale);
  await shot(stale, 'e_reloaded');
  // 5. a normal visit after the application
  const fresh = await ctx.newPage(); await lab(fresh); out.fresh = await values(fresh);
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
)

REUSE = (
    COMMON
    + r"""
(async () => {
  const b = await chromium.launch(); const out = { errors: [] };
  const ctx = await b.newContext({ storageState: STATE, viewport: { width: 1280, height: 1000 } });
  const p = await ctx.newPage(); p.on('pageerror', e => out.errors.push(e.message));
  await p.goto(BASE + 'lucy');
  await p.waitForSelector('.lucy-r-reuse-note', { timeout: 30000 }); await idle(p, 600);
  out.note = await p.locator('.lucy-r-reuse-note').first().innerText();
  out.page = await p.locator('.lucy-page').innerText();
  await p.locator('.lucy-r-reuse-note').first().scrollIntoViewIfNeeded();
  await shot(p, 'f_reuse_note');
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
)


def _model():
    """Scripted offline conversation: on the owner's request it calls the read-only
    ``propose_your_view`` tool, then replies without claiming anything was saved."""

    def step(instructions, items, tools):
        if any(i.get("type") == "function_call_output" for i in items[-3:]):
            return ModelStep(text="Here's what that would do to your view. Nothing is saved "
                                  "until you apply it.")  # fmt: skip
        assert "propose_your_view" in {t["name"] for t in tools}
        return ModelStep(calls=(FunctionCall("c1", "propose_your_view", {
            "source": "research", "areas": ["squad", "fitness"], "side": None,
            "values": None}),))  # fmt: skip

    return ScriptedModel(step)


def _owner(engine, uid):
    with transaction(engine) as conn:
        if pv.owner_count(conn) == 0:
            pv.bootstrap_owner(conn, uid, "Stage 2d synthetic owner")
            return
        actor = conn.execute(sa.text("SELECT user_id FROM app.user_roles WHERE role = 'owner' "
                                     "LIMIT 1")).scalar_one()  # fmt: skip
        pv.grant_role(conn, actor, uid, "owner", "Stage 2d synthetic owner")
        for f in pv.OWNER_FEATURES:
            pv.grant_feature(conn, actor, uid, f, "Stage 2d synthetic owner")


def _node(script, head, *, steps=None, flags=None):
    proc = subprocess.Popen(["node", "-e", head + script], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, cwd=ROOT)  # fmt: skip
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("READY "):
            name = line.split(" ", 1)[1]
            (steps or {}).get(name, lambda: None)()
            (flags / name).write_text("go")
        elif line.startswith("{"):
            proc.wait(30)
            return json.loads(line)
    raise AssertionError(proc.stderr.read())


def _count(engine, uid):
    with transaction(engine) as conn:
        return conn.execute(sa.text(f"SELECT count(*) FROM {APPS} WHERE user_id = :u"),
                            {"u": uid}).scalar_one()  # fmt: skip


def test_authenticated_application_reload_stale_tab_and_reuse_notice(engine, tmp_path,
                                                                      monkeypatch):  # fmt: skip
    from werkzeug.serving import make_server

    from diski9.backend.auth.web import AuthRuntime, current_principal
    from tests.test_app import _free_port

    # ---- the isolated environment: flag only in this process, schema on the test database
    monkeypatch.setenv(lucy_your_view.APPLY_FLAG, "1")
    assert lucy_your_view.application_schema_ready(engine)
    path = tmp_path / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    clock = ticking(lambda: D.NOW)
    rt = dataclasses.replace(demo_runtime(store, clock),
                             repo_for=lambda o: PostgresResearchRepository(
                                 engine, user_id=str(o.user_id)))  # fmt: skip
    seeding = {"p": None}  # server-side setup only; every browser request uses its session
    svc = LucyService(
        store=store, runtime=rt, model=_model(),
        principal=lambda: seeding["p"] or current_principal(),
        judge=JudgementDesk(rt, OpenAIResponsesProvider(DemoAssessmentClient(0), ASSESSMENT,
                                                        clock=clock),
                            store=lambda uid, actor: PostgresJudgementRepository(
                                engine, user_id=str(uid), actor=actor), run_in_thread=False),
        sessions=SessionStore(clock, history=InMemoryConversationStore(clock)),
    )  # fmt: skip
    provider = FakeProvider()
    app = create_app(data, auth=AuthRuntime.create(engine, make_settings(), provider), lucy=svc)
    desk = svc.your_view  # built by create_app from the flag and the schema
    assert isinstance(desk, YourViewDesk) and desk.available
    assert isinstance(desk.recorder, ap.PostgresApprovalRecorder)
    assert isinstance(desk.book, ap.SharedProposalBook) and desk.source_lock is ap.lock_run
    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    shots = os.environ.get("DISKI9_SHOTS", "")
    email, username = f"s2d-{os.getpid()}@example.com", f"stwod{os.getpid() % 100000}"
    provider.add_user(email, PASSWORD)
    lb = desk.live(D.MAIN)
    head = (f"const BASE = 'http://127.0.0.1:{port}/'; const FLAGS = {json.dumps(str(tmp_path))}; "
            f"const STATE = {json.dumps(str(tmp_path / 'state.json'))}; "
            f"const SHOTS = {json.dumps(shots)}; const EMAIL = {json.dumps(email)}; "
            f"const PASSWORD = {json.dumps(PASSWORD)}; const USERNAME = {json.dumps(username)}; "
            f"const FID = {D.MAIN}; const AWAY = {json.dumps(lb.away)};\n")  # fmt: skip
    try:
        _node(SIGN_IN, head)
        uid = _user_id(engine, username)
        _owner(engine, uid)
        p = principal_loader(engine)(str(uid))
        assert p is not None and "lucy.research" in p.features and p.onboarded
        # ---- synthetic research for this account (offline transport) and a saved view
        seeding["p"] = p
        svc.research_start(D.MAIN, confirmed=True)
        svc.desk._jobs[(str(uid), D.MAIN)].thread.join(30)
        run = svc.desk.latest_sealed(svc._owner()[1], D.MAIN)
        assert run is not None and run.sealed and run.user_id == str(uid)
        svc.set_context(None, D.MAIN)
        ctx = yv.LiveContext(D.MAIN, lb.stamp)
        st = yv.zero_state()  # typed in the Match Lab earlier
        st["cats"]["squad"]["away"] = 0.10
        st["cats"]["fitness"]["home"] = -0.05
        st["cats"]["tactics"]["away"] = 0.12
        st["manual"]["home"] = 0.03
        v1 = yv.save_your_view(engine, p, ctx, st, expected_version=0)
        seeding["p"] = None  # from here on, only the browser session acts
        jobs = dict(svc.desk._jobs)
        ledger = _ledger(engine, uid)

        def before_apply():
            # proposing, previewing and selecting wrote nothing
            assert yv.get_your_view(engine, p, ctx).version == v1.version
            assert _count(engine, uid) == 0

        checks = {}

        def applied():
            v = yv.get_your_view(engine, p, ctx)
            checks["applied"] = v
            assert v.version == v1.version + 1
            assert v.state["cats"]["squad"]["home"] == -0.15  # the one ticked row
            assert v.state["cats"]["squad"]["away"] == 0.10  # unticked: kept
            assert v.state["cats"]["fitness"]["home"] == -0.05  # unticked: kept
            assert v.state["cats"]["tactics"]["away"] == 0.12  # untouched off-grid
            assert v.state["manual"] == {"home": 0.03, "away": 0.0}  # Section D
            with transaction(engine) as conn:
                [row] = conn.execute(sa.text(f"SELECT * FROM {APPS} WHERE user_id = :u"),
                                     {"u": str(uid)}).mappings().all()  # fmt: skip
                ptr = conn.execute(sa.text(
                    "SELECT status FROM match_research.your_view_proposals WHERE user_id = :u "
                    "AND fixture_id = :f"), {"u": str(uid), "f": D.MAIN}).scalar_one()  # fmt: skip
            assert str(row["run_id"]) == run.id and row["source_kind"] == "research"
            assert row["slots"]["selected"] == [{"category": "squad", "side": "home",
                                                 "before": "0.00", "after": "-0.15"}] or \
                [(s["category"], s["side"], s["after"]) for s in row["slots"]["selected"]] == [
                    ("squad", "home", "-0.15")]  # fmt: skip
            assert (row["version_before"], row["version_after"]) == (v1.version, v1.version + 1)
            assert row["baseline_stamp"] == lb.stamp and ptr == "consumed"
            checks["row"] = dict(row)

        def stale_saved():
            v = yv.get_your_view(engine, p, ctx)
            assert v.version == checks["applied"].version and v.state == checks["applied"].state
            assert _count(engine, uid) == 1  # no misleading provenance

        r = _node(
            JOURNEY,
            head,
            flags=tmp_path,
            steps={"before_apply": before_apply, "applied": applied, "stale_saved": stale_saved},
        )
        # ---- browser evidence
        assert r["errors"] == [], r["errors"]
        assert r["staleBefore"]["squad.away"] in ("0.10", "0.1")
        assert "Nothing is saved until you apply it." in r["preview"] and "xG" not in r["preview"]
        assert r["ticked"] == 1, r["selected"]
        assert "Your View is updated" in r["receipt"] and "Open in Match Lab" in r["receipt"]
        assert "version" not in r["receipt"].lower()
        assert "changed in another tab or on another device" in r["staleText"], r["staleText"]
        for vals in (r["reloaded"], r["fresh"]):  # the authoritative saved view
            assert float(vals["squad.home"]) == -0.15 and float(vals["squad.away"]) == 0.10
            assert float(vals["fitness.home"]) == -0.05 and float(vals["tactics.away"]) == 0.12
        # ---- a duplicate of the same approval through the authenticated service path
        seeding["p"] = p
        seq = max(k[1] for k in svc.open().your_view_cards if k[0] == D.MAIN)
        again = svc.apply_your_view(D.MAIN, seq, bound=svc.binding())
        seeding["p"] = None
        assert again["outcome"] == "repeated", again
        assert yv.get_your_view(engine, p, ctx).version == v1.version + 1
        assert _count(engine, uid) == 1
        # nothing paid or new was started by proposing or applying
        assert svc.desk._jobs == jobs and _ledger(engine, uid) == ledger

        # ---- the research reuse notice: Lucy's instructions changed since this research
        monkeypatch.setattr(reuse, "methodology_version", lambda state: "stage-2d-new-text")
        monkeypatch.setattr(lr, "methodology_version", lambda state: "stage-2d-new-text")
        n = _node(REUSE, head)
        assert n["errors"] == [], n["errors"]
        assert n["note"] == lr.EARLIER_INSTRUCTIONS_NOTE
        assert svc.desk._jobs == jobs and _ledger(engine, uid) == ledger  # nothing started
        seeding["p"] = p
        view = svc.research_view(D.MAIN)
        seeding["p"] = None
        assert view["available"] and view["research_instructions"] == "earlier"
        assert view["run_id"] == run.id  # still viewable and discussable, unchanged
        with transaction(engine) as conn:
            rh = conn.execute(sa.text("SELECT record_hash FROM match_research.runs WHERE id = "
                                      ":r"), {"r": run.id}).scalar_one()  # fmt: skip
        assert rh == run.record_hash
    finally:
        server.shutdown()


def _ledger(engine, uid):
    """Usage rows other than the owner's own chat turns: the seeded demonstration
    investigation and any paid reassessment. Chat turns are recorded as ``lookup`` rows of
    the offline scripted conversation model only (asserted here)."""
    with transaction(engine) as conn:
        rows = conn.execute(sa.text(
            "SELECT operation, model, units->>'activity' AS activity FROM "
            "match_research.usage_ledger WHERE user_id = :u"), {"u": str(uid)}).all()  # fmt: skip
    chat = [r for r in rows if r.model == "scripted-offline"]
    assert all(r.operation == "lookup" for r in chat), chat
    return sorted((r.operation, r.model) for r in rows if r.model != "scripted-offline")
