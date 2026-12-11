"""Phase 8 R5: the integrated Match Lab journey in a real browser on real PostgreSQL
(record §15.39, refined §15.40), carried forward from R4-C. A signed-in participant
(the test authentication provider; no provider request) and a rolling-entry round on
the approved window (this or next weekend, Friday 00:00 - Monday 00:00 SAST, close
Sunday 14:00) whose synthetic matches are analysed from a controlled football store
with the round's own names and kick-offs. Chronological on the real clock:

1. research in the live Match Lab **before the round exists**: a saved absolute
   Your View (the database row precedes the round's publication);
2. Friday publication; the same match from the competition list: the research estimate is carried
   unchanged (absolute goals), the latest published prices, no frozen/latest switch;
3. a voluntary revision in the competition context; back to the builder with the draft
   preserved; the research view untouched;
4. a new price edition: the saved estimate kept, the price time updated;
5. review and final submission; a later revision (still allowed) never changes the
   submitted views;
6. phones and tablets (390, 768 px): the same estimates in both contexts, no overflow.

Screenshots only when ``DISKI9_SHOTS`` names a directory."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from auth_helpers import FakeProvider, make_settings
from rolling_helpers import bump, keys_excluding, now_of, reprice
from svc_helpers import principal
from test_backend_phase8_cp3a5 import Data, SwitchableBackend, _football
from test_backend_phase8_r4ab_browser import _browser_ready
from test_backend_phase8_r4c_brand_browser import publish_representative, representative_snapshot
from test_backend_phase8_r4c_browser import _user_id

from diski9.backend.db import transaction
from diski9.backend.services import drafts, editions, entries
from diski9.backend.services import rounds as rsvc
from diski9.backend.services import your_view as yv

ROOT = Path(__file__).resolve().parents[2]
SAST = ZoneInfo("Africa/Johannesburg")
PASSWORD = "correct horse battery 42"

pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright needed")

SCRIPT = r"""
const { chromium } = require('playwright');
const fs = require('fs');
const wait = async (name) => { console.log('READY ' + name);
  while (!fs.existsSync(FLAGS + '/' + name)) await new Promise(r => setTimeout(r, 200)); };
const sel = (o) => `[id='${JSON.stringify(o)}']`;
const idle = async (p, ms = 400) => { await p.waitForTimeout(ms);
  await p.waitForFunction(() => !document.querySelector('._dash-loading-callback'), null,
                          { timeout: 20000 }).catch(() => {}); };
const until = (p, s) => p.waitForFunction((t) => ((document.querySelector('#lab-root') || {})
  .innerText || '').toLowerCase().includes(t), s.toLowerCase(), { timeout: 25000 });
const overflow = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
const abs = async (p) => parseFloat(await p.locator('#lab-home-input').inputValue());
const label = async (p) => p.evaluate(() => {
  if (document.getElementById('synthetic-label')) return;
  const b = document.createElement('div'); b.id = 'synthetic-label';
  b.textContent = 'SYNTHETIC TEST DATA (disposable database)';
  b.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:9999;padding:3px 8px;font:600 11px sans-serif;background:#f2b84b;color:#111;border-radius:4px;opacity:.9';
  document.body.appendChild(b); });
const shot = async (p, name, w) => { if (!SHOTS) return; await label(p);
  await p.waitForTimeout(250); await p.screenshot({ path: `${SHOTS}/r5_lab_${name}_${w}.png` }); };
// CP9.6-B/C: the match context box is in the Evaluate stage (no accordion)
const evaluate = async (p) => { await p.locator('.lab-tab.t-evaluate').click();
  await p.locator('#ctx-home').waitFor({ state: 'visible' }); };
const setCtxHome = async (p, v) => {
  await evaluate(p);
  await p.locator('#ctx-home').fill(v); await p.locator('#ctx-home').press('Tab'); await idle(p, 1500); };
const research = async (p) => { await p.goto(BASE + `lab?fixture=${FID}&ctx=research`);
  await until(p, 'model calculated'); await idle(p, 800); };
const builder = async (p) => { await p.goto(BASE);
  try { await p.waitForSelector('#ch-root .ch-builder', { timeout: 30000 }); }
  catch (err) { throw new Error('no builder at ' + p.url() + ': ' +
    (await p.locator('body').innerText()).slice(0, 1500)); } };
const fromList = async (p) => { await builder(p);
  await idle(p, 1200);
  for (let i = 0; i < 3 && !(await p.locator(`.ch-lab-link:visible[href*="fixture=${FID}&"]`).count()); i++) {
    await p.locator(sel({ d: 'next', t: 'fxpg' })).click(); await idle(p, 600); }
  await p.locator(`.ch-lab-link:visible[href*="fixture=${FID}&"]`).first().click();
  await p.waitForURL(/ctx=challenge/); await until(p, 'prices updated'); await idle(p, 800); };
// after submission the builder gives way to the submitted portfolio: the match's
// competition link (as the list and My Challenge build it)
const roundLab = async (p) => { await p.goto(BASE + `lab?fixture=${FID}&ctx=challenge&round=${ROUND}`);
  await until(p, 'prices updated'); await idle(p, 800); };
// the fixture line under the teams: "<league> · <kick-off> SAST"
const kickoff = async (p) => { const t = await p.locator('#lab-root').innerText();
  const m = t.match(/· ([A-Z][a-z]{2} \d{2} [A-Z][a-z]{2}, \d{2}:\d{2}) SAST/); return m ? m[1] : null; };
const picks = (p) => p.evaluate(() => document.querySelectorAll('.ch-tracker .ch-x').length);
(async () => {
  const b = await chromium.launch(); const out = { errors: [], steps: {} };
  const ctx0 = await b.newContext(); const p0 = await ctx0.newPage();
  await p0.goto(BASE + 'auth/sign-in'); await p0.fill('#email', EMAIL);
  await p0.fill('#password', PASSWORD); await p0.click('button[type=submit]');
  await p0.waitForURL(/welcome/); await p0.fill('#username', USERNAME);
  await p0.check('input[name=age_confirmed]'); await p0.check('input[name=accept_terms]');
  await p0.click('button[type=submit]');
  await p0.waitForURL(u => !/\/account\/welcome|\/auth\/sign-in/.test(String(u)), { timeout: 15000 });
  const state = await ctx0.storageState();
  await wait('signed_in');
  const w = 1280;
  const ctx = await b.newContext({ viewport: { width: w, height: 900 }, deviceScaleFactor: 2,
                                   storageState: state });
  const p = await ctx.newPage(); p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
  const s = {};
  // 1. research before publication: the live Match Lab, a saved absolute estimate
  await research(p);
  s.researchBase = await abs(p);
  await setCtxHome(p, '0.40');
  s.researchAbs = await abs(p);
  s.researchKick = await kickoff(p);
  s.researchNames = (await p.locator('#lab-root').innerText()).includes(NAMES);
  s.builderBefore = await (async () => { await p.goto(BASE); await idle(p, 1500);
    return p.locator('#ch-root .ch-builder').count(); })();
  await research(p);
  await shot(p, 'research', w);
  await wait('published');
  // 2. Friday publication: the same match from the competition list
  await builder(p); await idle(p, 1200);
  s.picksBefore = await picks(p);
  await fromList(p);
  s.roundAbs = await abs(p);
  s.roundKick = await kickoff(p);
  s.roundNames = (await p.locator('#lab-root').innerText()).includes(NAMES);
  s.context = await p.locator('.lab-context').first().innerText();
  s.latestSwitch = await p.locator('#lab-latest-wrap').isVisible().catch(() => false);
  s.overflowRound = await overflow(p);
  await shot(p, 'competition_carried', w);
  // 3. a voluntary revision in the competition context; back to the builder
  await setCtxHome(p, '0.80');
  s.revisedAbs = await abs(p);
  await p.locator('#lab-back').click(); await p.waitForSelector('#ch-root .ch-builder');
  await idle(p, 1200);
  s.picksAfter = await picks(p);
  s.backUrl = p.url();
  await research(p);
  s.researchAfterRevision = await abs(p);
  out.steps.first = s;
  // 4. a new price edition
  await wait('edition2');
  const e = {};
  await fromList(p);
  e.abs = await abs(p);
  e.context = await p.locator('.lab-context').first().innerText();
  await shot(p, 'after_edition', w);
  out.steps.edition = e;
  // 5. review and final submission
  const r = {};
  await builder(p); await idle(p, 1200);
  await p.click(`[id='{"i":"stepper","t":"nav","to":"review"}']`);
  await p.waitForSelector('.ch-basis'); await idle(p, 800);
  r.basis = await p.locator('.ch-basis').allInnerTexts();
  await p.click(`[id='{"i":0,"t":"submit"}']`);
  await p.waitForSelector('.ch-modal-title', { timeout: 20000 }); await idle(p, 800);
  r.modal = await p.locator('.ch-modal').innerText();
  out.steps.submit = r;
  await wait('submitted');
  // a later revision in the competition context
  await roundLab(p);
  await evaluate(p);
  const locked = await p.locator('#ctx-home').isDisabled();
  if (!locked) await setCtxHome(p, '0.95');
  out.steps.later = { abs: await abs(p), locked,
                      text: await p.locator('#lab-root').innerText() };
  await shot(p, 'after_submission', w);
  await ctx.close();
  // 6. tablets and phones: the same estimates in both contexts
  for (const wd of [768, 390]) {
    const c2 = await b.newContext({ viewport: { width: wd, height: wd === 390 ? 844 : 1024 },
                                    deviceScaleFactor: 2, storageState: state });
    const q = await c2.newPage(); q.on('pageerror', e => out.errors.push(wd + ': ' + e.message));
    const m = {};
    await research(q); m.research = await abs(q); m.overflowResearch = await overflow(q);
    await shot(q, 'research', wd);
    await roundLab(q); m.round = await abs(q); m.overflowRound = await overflow(q);
    m.context = await q.locator('.lab-context').first().innerText();
    await shot(q, 'competition', wd);
    await evaluate(q); await q.locator('#ctx-home').scrollIntoViewIfNeeded(); await shot(q, 'your_view', wd);
    out.steps['mobile_' + wd] = m; await c2.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.fixture
def stack(engine, tmp_path, monkeypatch):
    from werkzeug.serving import make_server

    from diski9.app import ScreenerData, create_app
    from diski9.app import app as appmod
    from diski9.backend.auth.web import AuthRuntime
    from tests.test_app import _free_port

    op = principal(engine, role="operator")
    prepared = representative_snapshot(engine, seed=5301)  # not yet published
    snap = prepared[5]
    backend = SwitchableBackend(engine, None)  # no published round until Friday
    backend.ttl = 0.5
    monkeypatch.setattr(appmod, "competition_backend", lambda auth: backend)
    base = datetime.now(UTC).replace(microsecond=0)
    data = RoundData(ScreenerData(_football(tmp_path, base), ttl_seconds=0), snap)
    provider = FakeProvider()
    app = create_app(data, auth=AuthRuntime.create(engine, make_settings(), provider))
    port = _free_port()
    server = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {"base": f"http://127.0.0.1:{port}/", "engine": engine, "op": op,
               "prepared": prepared, "snap": snap, "backend": backend, "provider": provider,
               "flags": tmp_path}  # fmt: skip
    finally:
        server.shutdown()


class RoundData(Data):
    """The controlled analysis (``Data``), with each round match's own kick-off as well
    as its names, so the Match Lab shows the round's synthetic fixture consistently."""

    def detail(self, fixture_id, basis="overall"):
        r, ov, st = super().detail(fixture_id, basis)
        hit = self._map.get(int(fixture_id)) if fixture_id else None
        if r is not None and hit is not None:
            fx = hit[1]
            r["fixture"].update(kickoff=fx.kickoff.isoformat(), home=fx.home, away=fx.away)
        return r, ov, st


def _research_rows(engine, uid, fid):
    with transaction(engine) as conn:
        return conn.execute(sa.text(
            "SELECT context_kind, snapshot_id, updated_at FROM app.your_view_adjustments "
            "WHERE user_id = :u AND fixture_id = :f ORDER BY id"), {"u": uid, "f": fid}).all()  # fmt: skip


def _views(engine, view, uid):
    with transaction(engine) as conn:
        return conn.execute(sa.text(
            "SELECT v.position, v.view_kind, v.saved_goals_home, v.saved_goals_away, "
            "v.personal_prob FROM app.submission_views v JOIN app.submissions s ON "
            "s.id = v.submission_id WHERE s.round_id = :r AND s.user_id = :u ORDER BY "
            "v.position"), {"r": view.id, "u": uid}).all()  # fmt: skip


def test_match_lab_journey_research_to_submission(stack):
    engine, snap = stack["engine"], stack["snap"]
    _, _, start, end, close, _ = stack["prepared"]
    # the approved window: Friday 00:00 - Monday 00:00 SAST, close Sunday 14:00 SAST
    ls, le, lc = (x.astimezone(SAST) for x in (start, end, close))
    assert (ls.strftime("%a %H:%M"), le.strftime("%a %H:%M"), lc.strftime("%a %H:%M")) == (
        "Fri 00:00", "Mon 00:00", "Sun 14:00")  # fmt: skip
    assert le - ls == timedelta(days=3)
    assert all(start <= f.kickoff < end for f in snap.fixtures), "fixture outside the window"
    fx = snap.fixtures[0]  # analysed from the controlled store's modelled fixture
    keys = keys_excluding(snap)
    if not any(k["fixture_id"] == fx.fixture_id for k in keys):
        o = next(o for o in snap.outcomes if o.fixture_id == fx.fixture_id)
        cfg = snap.config
        swap = next(k for k in keys if cfg.classify(snap.outcome((k["fixture_id"], k["market"],
                    k["outcome"])).market_probability) == cfg.classify(o.market_probability))  # fmt: skip
        keys[keys.index(swap)] = {"fixture_id": o.fixture_id, "market": str(o.market),
                                  "outcome": str(o.outcome)}  # fmt: skip
    email, username = f"r5lab-{os.getpid()}@example.com", f"rfive{os.getpid() % 100000}"
    stack["provider"].add_user(email, PASSWORD)
    flags = stack["flags"]
    head = (f"const BASE = {json.dumps(stack['base'])}; const FLAGS = {json.dumps(str(flags))}; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))}; "
            f"const EMAIL = {json.dumps(email)}; const PASSWORD = {json.dumps(PASSWORD)}; "
            f"const USERNAME = {json.dumps(username)}; const FID = {fx.fixture_id}; "
            f"const ROUND = {json.dumps(snap.round_id)}; "
            f"const NAMES = {json.dumps(f'{fx.home} v {fx.away}')};\n")  # fmt: skip
    proc = subprocess.Popen(["node", "-e", head + SCRIPT], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, cwd=ROOT)  # fmt: skip

    def until(name):
        for line in proc.stdout:
            if line.strip() == f"READY {name}":
                return
            if line.startswith("{"):
                raise AssertionError("journey ended early: " + line)
        raise AssertionError(proc.stderr.read())

    def go(name):
        time.sleep(1.0)  # past the backend cache
        (flags / name).write_text("go")

    until("signed_in")
    p = principal(engine, user_id=_user_id(engine, username))
    go("signed_in")
    until("published")
    # research happened before the round existed: one live row, no snapshot
    research_rows = _research_rows(engine, p.user_id, fx.fixture_id)
    assert len(research_rows) == 1 and research_rows[0].snapshot_id is None, research_rows
    with transaction(engine) as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM app.rounds WHERE code = :c"),
                            {"c": snap.round_id}).scalar_one() == 0  # fmt: skip
    view = publish_representative(engine, stack["op"], stack["prepared"])  # Friday
    stack["backend"].round_id = view.id
    with transaction(engine) as conn:
        published_at = conn.execute(sa.text("SELECT published_at FROM app.rounds WHERE id = :r"),
                                    {"r": view.id}).scalar_one()  # fmt: skip
    assert research_rows[0].updated_at < published_at
    drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    go("published")
    until("edition2")
    o = next(o for o in snap.outcomes if o.fixture_id == fx.fixture_id)
    cfg = snap.config
    moved = bump(o.market_probability, 0.01)
    assert cfg.classify(moved) == cfg.classify(o.market_probability)
    time.sleep(1.1)  # a visibly later price time (minute resolution is not required)
    editions.publish_edition(engine, rsvc.SYSTEM, view.id,
                             reprice(snap, now_of(engine), changes={o.key: moved}),
                             source="development")  # fmt: skip
    go("edition2")
    until("submitted")
    submitted = _views(engine, view, p.user_id)
    go("submitted")
    stdout, stderr = proc.communicate(timeout=400)
    assert proc.returncode == 0, stderr[-4000:]
    out = json.loads(stdout.strip().splitlines()[-1])
    assert out["errors"] == [], out["errors"]
    s, e = out["steps"]["first"], out["steps"]["edition"]
    # before publication there was no competition to build; the Match Lab showed the
    # round's synthetic fixture with its own kick-off, inside the window, in both contexts
    assert s["builderBefore"] == 0, s
    want = fx.kickoff.astimezone(SAST).strftime("%a %d %b, %H:%M")
    assert s["researchNames"] and s["roundNames"], s  # the round's own match names
    assert s["researchKick"] == want and s["roundKick"] == want, (want, s["researchKick"],
                                                                  s["roundKick"])  # fmt: skip
    # research: an absolute estimate (model baseline + 0.40)
    assert s["researchAbs"] == pytest.approx(s["researchBase"] + 0.40, abs=0.005), s
    # the competition context carries the same absolute estimated goals
    assert s["roundAbs"] == pytest.approx(s["researchAbs"], abs=0.005), s
    assert "Prices updated" in s["context"] and "snapshot" not in s["context"].lower(), s
    assert not s["latestSwitch"] and s["overflowRound"] == 0, s
    # a voluntary revision: a different estimate; the draft and the research untouched
    assert abs(s["revisedAbs"] - s["roundAbs"]) > 0.1, s
    assert s["picksAfter"] == s["picksBefore"] == 9, s
    assert s["researchAfterRevision"] == pytest.approx(s["researchAbs"], abs=0.005), s
    # a new edition keeps the saved estimate
    assert e["abs"] == pytest.approx(s["revisedAbs"], abs=0.005), e
    # the account holds the round's own row: its latest revision (after submission)
    rnd = yv.get_your_view(engine, p, yv.RoundContext(view.id, fx.fixture_id))
    assert rnd.origin == "round" and rnd.saved_goals["home"] == pytest.approx(
        out["steps"]["later"]["abs"], abs=0.005)  # fmt: skip
    # submission: the revised estimate recorded for that match; immutable afterwards
    r = out["steps"]["submit"]
    assert len(r["basis"]) == 9 and any(x.startswith("Your") for x in r["basis"]), r
    assert "You're in!" in r["modal"], r
    personal = [v for v in submitted if v.view_kind == "personal"]
    assert personal and any(v.saved_goals_home == pytest.approx(s["revisedAbs"], abs=0.005)
                            for v in personal), submitted  # fmt: skip
    # after the final submission Your View stays editable (analysis continues, R3), and
    # a later revision never changes the submitted views
    later = out["steps"]["later"]
    assert not later["locked"] and later["abs"] == pytest.approx(s["revisedAbs"] + 0.15,
                                                                abs=0.005), later["abs"]  # fmt: skip
    later = later["abs"]
    assert _views(engine, view, p.user_id) == submitted
    assert entries.get_entry(engine, p, view.id).state == "confirmed"
    # tablets and phones: the same estimates, no overflow
    for wd in ("768", "390"):
        m = out["steps"]["mobile_" + wd]
        assert m["research"] == pytest.approx(s["researchAbs"], abs=0.005), (wd, m)
        assert m["round"] == pytest.approx(later, abs=0.005), (wd, m)
        assert "Prices updated" in m["context"], (wd, m)
        assert m["overflowResearch"] == 0 and m["overflowRound"] == 0, (wd, m)
