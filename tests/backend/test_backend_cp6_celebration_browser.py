"""Phase 8 CP6.2: the celebration card in a real browser (Chromium via Playwright) over
the real app, a disposable database seeded through the real services
(``cp6_browser_helpers``: synthetic results) and real application sessions (mock identity
provider). Journeys at 390, 768 and 1280 px: Home presentation, refresh before
acknowledgement, Dismiss, no repeat after reload or on another device, an excluded page
first then the fallback page, View in My Challenge, Escape, account change, guests,
reduced motion, layout (no horizontal overflow, the navigation stays usable).
``DISKI9_SHOTS=<dir>`` also saves the owner-review screenshots."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from datetime import timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from cp6_browser_helpers import seed
from werkzeug.serving import make_server

from diski9.app import app as appmod

ROOT = Path(__file__).resolve().parents[2]
DB = "diski9_cp6_browser_test"


def _browser_ready() -> bool:
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True, cwd=ROOT
    ).returncode == 0  # fmt: skip


pytestmark = pytest.mark.skipif(not _browser_ready(), reason="node with playwright not available")


@pytest.fixture(scope="module")
def stack(pg_url, tmp_path_factory):
    from champ_helpers import drop

    from tests.test_app import _free_port

    port = _free_port()
    original = appmod.competition_backend
    world = seed(pg_url, DB, port, tmp_path_factory.mktemp("cp6"))
    server = make_server("127.0.0.1", port, world["app"].server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {**world, "base": f"http://127.0.0.1:{port}"}
    finally:
        server.shutdown()
        appmod.competition_backend = original
        world["engine"].dispose()
        drop(pg_url, DB)


SCRIPT = r"""
const { chromium } = require('playwright');
const out = { errors: [], checks: {} };
const ok = (k, v) => { out.checks[k] = v; };
const card = '.cel-card';
const shown = (p) => p.evaluate(() => { const c = document.querySelector('.cel-card');
  return !!c && c.getClientRects().length > 0; });
const settle = async (p, ms = 1500) => { await p.waitForTimeout(ms);
  await p.waitForFunction(() => !document.querySelector('._dash-loading-callback'), null, { timeout: 20000 }).catch(() => {}); };
const overflow = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
async function open(b, who, w, h, extra = {}) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: SHOTS ? 2 : 1, ...extra });
  if (who) await ctx.addCookies([{ name: NAME, value: COOKIES[who], url: BASE }]);
  const p = await ctx.newPage();
  p.on('pageerror', e => out.errors.push(who + ': ' + e.message));
  return [ctx, p];
}
async function home(p, path = '/') { await p.goto(BASE + path); await settle(p); }
async function waitCard(p) { await p.waitForSelector(card, { state: 'visible', timeout: 30000 }); await p.waitForTimeout(1700); }
async function shot(p, name, crop) {
  if (!SHOTS) return;
  if (crop) { await p.locator(card).screenshot({ path: `${SHOTS}/cp6_${name}.png` }); }
  else { await p.screenshot({ path: `${SHOTS}/cp6_${name}.png` }); }
}
(async () => {
  const b = await chromium.launch();
  // guests and an account with nothing new: no card
  for (const who of [null, 'none']) {
    const [ctx, p] = await open(b, who, 1280, 860); await home(p, '/'); await settle(p, 2500);
    ok(`no card ${who || 'guest'}`, !(await shown(p))); await ctx.close();
  }
  // every type, three widths: placement, no overflow, navigation usable, screenshots
  for (const [w, h] of [[1280, 860], [768, 1024], [390, 844]]) {
    const [ctx, p] = await open(b, 'all', w, h); await home(p); await waitCard(p);
    const box = await p.locator(card).boundingBox();
    const nav = await p.locator('.site-nav').boundingBox();
    ok(`all ${w} overflow`, await overflow(p));
    ok(`all ${w} inside viewport`, box.x >= 0 && box.x + box.width <= w + 0.5 && box.y + box.height <= h + 0.5);
    ok(`all ${w} below navigation`, w > 720 ? box.y >= nav.y + nav.height - 1 : box.y + box.height >= h - 9);
    ok(`all ${w} height`, Math.round(box.height));
    ok(`all ${w} text`, (await p.locator(card).innerText()).replace(/\s+/g, ' '));
    ok(`all ${w} confetti pointer`, await p.evaluate(() => getComputedStyle(document.querySelector('.cel-confetti')).pointerEvents));
    await shot(p, w === 1280 ? 'home_desktop_all_four_1280' : `all_four_${w}`, false);
    if (w === 1280) await shot(p, 'card_all_four_1280', true);
    await ctx.close();
  }
  // the other scenarios (cards only); points and badges on mobile Home
  for (const [who, w, h, name] of [['pb', 390, 844, 'home_mobile_points_badges_390'],
      ['pb', 1280, 860, 'card_points_badges_1280'], ['badges', 1280, 860, 'card_badge_only_1280'],
      ['level', 1280, 860, 'card_level_1280'], ['ms', 1280, 860, 'card_milestone_1280']]) {
    const [ctx, p] = await open(b, who, w, h); await home(p); await waitCard(p);
    ok(`${who} ${w} text`, (await p.locator(card).innerText()).replace(/\s+/g, ' '));
    ok(`${who} ${w} overflow`, await overflow(p));
    await shot(p, name, name.startsWith('card_')); await ctx.close();
  }
  // reduced motion: no confetti, no animation
  { const [ctx, p] = await open(b, 'all', 1280, 860, { reducedMotion: 'reduce' }); await home(p); await waitCard(p);
    ok('reduced motion confetti', await p.evaluate(() => getComputedStyle(document.querySelector('.cel-confetti')).display));
    ok('reduced motion star', await p.evaluate(() => getComputedStyle(document.querySelector('.cel-star')).animationName));
    await ctx.close(); }
  // the navigation stays usable while the card is open (the card persists)
  { const [ctx, p] = await open(b, 'all', 1280, 860); await home(p); await waitCard(p);
    await p.locator('#site-nav-links a', { hasText: 'Leaderboard' }).click(); await settle(p);
    ok('nav click while open', p.url().endsWith('/leaderboards') && await shown(p)); await ctx.close(); }
  // journey: refresh before acknowledgement, Dismiss, reload, another device
  { const [ctx, p] = await open(b, 'journey', 1280, 860); await home(p); await waitCard(p);
    await p.reload(); await settle(p); await waitCard(p);
    ok('journey shown again after refresh', await shown(p));
    ok('journey live region', await p.locator('#cel-live').innerText());
    await p.locator('#cel-dismiss').click(); await settle(p);
    ok('journey gone after dismiss', !(await shown(p)));
    await p.reload(); await settle(p, 2500);
    ok('journey no repeat after reload', !(await shown(p))); await ctx.close();
    const [c2, p2] = await open(b, 'journey', 390, 844); await home(p2); await settle(p2, 2500);
    ok('journey no repeat on another device', !(await shown(p2))); await c2.close(); }
  // an excluded page first (Match Lab), then the fallback; View in My Challenge
  { const [ctx, p] = await open(b, 'fallback', 1280, 860); await home(p, '/lab'); await settle(p, 2500);
    ok('fallback not on Match Lab', !(await shown(p)));
    await p.locator('#site-nav-links a', { hasText: 'Leaderboard' }).click(); await waitCard(p);
    ok('fallback shown on Leaderboard', await shown(p));
    await p.locator('#cel-view').click(); await settle(p);
    ok('fallback view navigates', p.url().endsWith('/challenge/me') && !(await shown(p)));
    await p.reload(); await settle(p, 2500);
    ok('fallback no repeat', !(await shown(p))); await ctx.close(); }
  // one milestone displayed; Dismiss acknowledges every milestone in the token (refinement)
  { const [ctx, p] = await open(b, 'ms', 1280, 860); await home(p); await waitCard(p);
    ok('ms rows', await p.locator('.cel-ms').count());
    await p.locator('#cel-dismiss').click(); await settle(p);
    await p.reload(); await settle(p, 2500);
    ok('ms no later celebration of the suppressed milestone', !(await shown(p))); await ctx.close(); }
  // Escape dismisses (and acknowledges) without moving focus elsewhere first
  { const [ctx, p] = await open(b, 'pb', 768, 1024); await home(p); await waitCard(p);
    ok('focus not stolen', await p.evaluate(() => !document.activeElement || !document.activeElement.closest('.cel-card')));
    await p.keyboard.press('Escape'); await settle(p);
    ok('escape closes', !(await shown(p)));
    await p.reload(); await settle(p, 2500);
    ok('escape acknowledged', !(await shown(p))); await ctx.close(); }
  // account change: the next account never sees the previous account's celebration
  { const [ctx, p] = await open(b, 'switch', 1280, 860); await home(p); await waitCard(p);
    await ctx.clearCookies(); await ctx.addCookies([{ name: NAME, value: COOKIES['none'], url: BASE }]);
    await p.reload(); await settle(p, 2500);
    ok('account change isolation', !(await shown(p))); await ctx.close();
    const [c2, p2] = await open(b, 'switch', 1280, 860); await home(p2); await waitCard(p2);
    ok('switch still pending for its owner', await shown(p2)); await c2.close(); }
  await b.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


PRELUDE = SCRIPT[: SCRIPT.index("(async () => {")]

#: Portfolio Build open (CP6.3): the second phase, after an open development round is
#: published, so Home's list mode is ``builder`` (Portfolio Build, review, confirmation)
PHASE2 = r"""
(async () => {
  const b = await chromium.launch();
  const sel = (o) => `[id='${JSON.stringify(o)}']`;
  const pageLabel = async (p) => ((await p.locator('#ch-root .pager:visible .muted').first().innerText().catch(() => '')) || '').trim();
  const flip = async (p, d) => { const before = await pageLabel(p);
    await p.locator(sel({ d, t: 'fxpg' })).click();
    await p.waitForFunction((bf) => [...document.querySelectorAll('#ch-root .pager')]
      .some(e => e.offsetParent !== null && e.querySelector('.muted').innerText.trim() !== bf), before, { timeout: 20000 });
    await settle(p, 300); };
  const pick = async (p, k) => {
    const t = () => p.locator(sel({ k, t: 'pick' }));
    if (!(await t().count())) {
      while (await p.locator(sel({ d: 'prev', t: 'fxpg' })).isEnabled().catch(() => false)) await flip(p, 'prev');
      while (!(await t().count()) && await p.locator(sel({ d: 'next', t: 'fxpg' })).isEnabled()) await flip(p, 'next');
    }
    await t().click(); await settle(p, 500);
  };
  // a pending celebration is never shown while Portfolio Build is open: building,
  // review and confirmation; it is not acknowledged, and appears on a fallback page
  { const [ctx, p] = await open(b, 'pbuild', 1280, 860); await p.goto(BASE + '/');
    await p.waitForSelector('.pb-compete', { state: 'visible', timeout: 30000 }); await settle(p, 2500);
    ok('pb home builder no card', !(await shown(p)));
    for (const k of KEYS) { await pick(p, k); if (await shown(p)) ok('pb card during build', true); }
    ok('pb building no card', !(await shown(p)));
    await p.locator(sel({ i: 'tracker', t: 'nav', to: 'review' })).click(); await settle(p);
    ok('pb review text', (await p.locator('#ch-root').innerText()).slice(0, 400));
    ok('pb review no card', !(await shown(p)));
    await p.locator(sel({ i: 0, t: 'submit' })).click(); await p.waitForSelector('.ch-modal', { timeout: 20000 });
    ok('pb confirmation modal', (await p.locator('.ch-modal').innerText()).replace(/\s+/g, ' ').slice(0, 300));
    ok('pb confirmation no card', !(await shown(p)));
    await p.locator(sel({ i: 0, t: 'modalclose' })).click(); await settle(p);
    ok('pb after confirmation no card', !(await shown(p)));
    await p.locator('#site-nav-links a', { hasText: 'Leaderboard' }).click(); await waitCard(p);
    ok('pb fallback shows the pending card', await shown(p));
    await p.locator('#cel-dismiss').click(); await settle(p);
    await p.reload(); await settle(p, 2500);
    ok('pb no repeat after acknowledgement', !(await shown(p))); await ctx.close(); }
  // a card already shown on an eligible page is hidden on entering Portfolio Build and
  // shown again (still unacknowledged) on returning to an eligible page
  { const [ctx, p] = await open(b, 'pbuild2', 1280, 860); await p.goto(BASE + '/leaderboards'); await waitCard(p);
    await p.locator('#site-nav-links a', { hasText: 'Home' }).click();
    await p.waitForSelector('.pb-compete', { state: 'visible', timeout: 30000 }); await settle(p);
    ok('pb2 hidden on Portfolio Build', !(await shown(p)));
    await p.locator('#site-nav-links a', { hasText: 'My Challenge' }).click(); await settle(p);
    ok('pb2 shown again on My Challenge', await shown(p));
    await p.reload(); await settle(p, 2500);
    ok('pb2 still pending after reload', await shown(p)); await ctx.close(); }
  await b.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run(stack, body: str, **extra) -> dict:
    consts = {"BASE": stack["base"], "COOKIES": stack["cookies"], "NAME": stack["cookie_name"],
              "SHOTS": os.environ.get("DISKI9_SHOTS", ""), **extra}  # fmt: skip
    head = "".join(f"const {k} = {json.dumps(v)};\n" for k, v in consts.items())
    res = subprocess.run(["node", "-e", head + PRELUDE + body], capture_output=True, text=True,
                         timeout=900, cwd=ROOT)  # fmt: skip
    assert res.returncode == 0, res.stderr[-4000:]
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_celebration_journeys_in_a_real_browser(stack):
    shots = os.environ.get("DISKI9_SHOTS", "")
    out = _run(stack, SCRIPT[len(PRELUDE) :])
    c = out["checks"]
    if shots:
        Path(shots, "cp6_results.json").write_text(json.dumps(out, indent=2))
    assert out["errors"] == []
    assert c["no card guest"] and c["no card none"]
    for w in (1280, 768, 390):
        assert c[f"all {w} overflow"] == 0 and c[f"all {w} inside viewport"]
        assert c[f"all {w} below navigation"] and c[f"all {w} confetti pointer"] == "none"
        t = c[f"all {w} text"]
        for s in (
            "Congratulations!",
            "Championship Points Earned",
            "Credits returned",
            "=1",
            "+150",
            "Also +300 points from 2 earlier rounds",
            "NEW BADGES EARNED",
            "Promoted to Semi-Pro",
            "Stadium Strategist",
        ):
            assert s.lower() in t.lower(), (w, s)
        assert "×" not in t and "Terrace Thinker" not in t  # one milestone shown
    assert "Championship Points Earned" in c["pb 390 text"] and "Promoted" not in c["pb 390 text"]
    badge = c["badges 1280 text"]
    assert "New Badges Earned" in badge and "Credits returned" not in badge
    assert "Level Promotion" in c["level 1280 text"] and "Semi-Pro" in c["level 1280 text"]
    ms_text = c["ms 1280 text"]
    assert "Championship Milestone Reached" in ms_text and "Stadium Strategist" in ms_text
    assert "Terrace Thinker" not in ms_text and c["ms rows"] == 1
    assert c["ms no later celebration of the suppressed milestone"]
    with stack["engine"].connect() as conn:  # both milestones were acknowledged
        acked = conn.execute(sa.text(
            "SELECT milestones FROM app.celebration_acks WHERE user_id = :u AND stream = "
            "'development'"), {"u": stack["uids"]["ms"]}).scalar_one()  # fmt: skip
    assert sorted(acked.values()) == [1, 2]
    assert c["reduced motion confetti"] == "none" and c["reduced motion star"] == "none"
    assert c["nav click while open"]
    for k in ("journey shown again after refresh", "journey gone after dismiss",
              "journey no repeat after reload", "journey no repeat on another device",
              "fallback not on Match Lab", "fallback shown on Leaderboard",
              "fallback view navigates", "fallback no repeat", "focus not stolen",
              "escape closes", "escape acknowledged", "account change isolation",
              "switch still pending for its owner"):  # fmt: skip
        assert c[k], k
    assert c["journey live region"].startswith("Congratulations!")


def test_celebration_never_interrupts_an_open_portfolio_build(stack):
    """CP6.3: an open development round makes Home Portfolio Build. A participant with
    a pending celebration builds, reviews and confirms an entry without the card; it is
    not acknowledged meanwhile and appears on the fallback page; a card already open is
    hidden on Portfolio Build and shown again on an eligible page."""
    from svc_helpers import publish_dev, valid_keys

    _view, snap = publish_dev(stack["engine"], stack["op"], deadline_in=timedelta(hours=3),
                              seed=6301)  # fmt: skip
    stack["backend"].refresh()
    keys = [f"{k['fixture_id']}|{k['market']}|{k['outcome']}" for k in valid_keys(snap, 9)]
    out = _run(stack, PHASE2, KEYS=keys)
    c = out["checks"]
    if os.environ.get("DISKI9_SHOTS"):
        Path(os.environ["DISKI9_SHOTS"], "cp6_portfolio_build.json").write_text(
            json.dumps(out, indent=2)
        )
    assert out["errors"] == []
    assert "pb card during build" not in c
    for k in ("pb home builder no card", "pb building no card", "pb review no card",
              "pb confirmation no card", "pb after confirmation no card",
              "pb fallback shows the pending card", "pb no repeat after acknowledgement",
              "pb2 hidden on Portfolio Build", "pb2 shown again on My Challenge",
              "pb2 still pending after reload"):  # fmt: skip
        assert c[k], k
    assert c["pb confirmation modal"]
