"""Phase 8 CP7.2 in a real browser (Chromium via Playwright) over the real app, a
disposable database seeded through the real services with synthetic development data
(``cp7_browser_helpers``) and real application sessions (mock identity provider).

Journeys at 1280 and 390 px: the mixed Weekly Leaderboard (Computer label, counts,
links only for eligible portfolios), a computer portfolio (strategy, personality and
the fixed statement, published results), the Championship Leaderboard, the unranked
Confirmed portfolios list after the deadline and before results (a private human not
named), a shared human portfolio, a historical round, the Account sharing switch,
guests (no links, sign-in prompt) and layout (no horizontal overflow).
``DISKI9_SHOTS=<dir>`` also saves the visual review screenshots."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest
from cp7_browser_helpers import seed
from werkzeug.serving import make_server

from diski9.app import app as appmod

ROOT = Path(__file__).resolve().parents[2]
NAMES_THANDI = "Thandi Synthetic"
DB = "diski9_cp72_browser_test"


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
    world = seed(pg_url, DB, port, tmp_path_factory.mktemp("cp72"))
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
const settle = async (p, ms = 1200) => { await p.waitForTimeout(ms);
  await p.waitForFunction(() => !document.querySelector('._dash-loading-callback'), null, { timeout: 30000 }).catch(() => {}); };
const overflow = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
const body = (p) => p.locator('#ch-root').innerText().catch(() => '');
async function open(b, who, w, h, extra = {}) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: SHOTS ? 2 : 1, ...extra });
  if (who) await ctx.addCookies([{ name: NAME, value: COOKIES[who], url: BASE }]);
  const p = await ctx.newPage();
  p.on('pageerror', e => out.errors.push(who + ': ' + e.message));
  p.on('console', m => { if (m.type() === 'error') out.errors.push(who + ' console: ' + m.text()); });
  return [ctx, p];
}
async function board(p) { await p.goto(BASE + '/leaderboards'); await settle(p, 2500);
  await p.waitForSelector(`[id*='"t":"lb-stream"']`, { timeout: 30000 });
  await p.locator(`[id*='"t":"lb-stream"']`).first().click();
  await p.getByRole('option', { name: 'Development', exact: true }).first().click();
  await settle(p, 2000); await p.waitForSelector('.lb-head', { timeout: 30000 }); }
async function chooseRound(p, code) {
  const opt = p.getByRole('option', { name: code, exact: false }).first();
  for (let i = 0; i < 4 && !(await opt.isVisible().catch(() => false)); i++) {
    await p.keyboard.press('Escape'); await p.locator(`[id*='"t":"lb-round"']`).first().click();
    await opt.waitFor({ state: 'visible', timeout: 4000 }).catch(() => {}); }
  await opt.click(); await p.keyboard.press('Escape'); await p.locator('.lb-page h1.ch-h1:visible').first().click();
  await settle(p, 2000); await p.waitForFunction((c) => document.querySelector('.lb-code')?.innerText.includes(c), code, { timeout: 30000 });
}
async function tab(p, label) { await p.locator('.ch-view label', { hasText: label }).click(); await settle(p, 2000); }
async function completedChampionship(p) {  // R1 and R2 completed the first (two-round) one
  const opt = p.getByRole('option').filter({ hasText: /^\s*Championship .*/ }).filter({ hasNotText: '(current)' }).first();
  for (let i = 0; i < 4 && !(await opt.isVisible().catch(() => false)); i++) {
    await p.keyboard.press('Escape'); await p.locator(`[id*='"t":"lb-round"']`).first().click();
    await opt.waitFor({ state: 'visible', timeout: 4000 }).catch(() => {}); }
  await opt.click(); await p.keyboard.press('Escape'); await p.locator('.lb-page h1.ch-h1:visible').first().click();
  await settle(p, 2000); await p.waitForSelector('table.lb-champ', { timeout: 30000 });
}
// selecting a name brings its card into view (the card replaces any earlier one)
async function openPortfolio(p, name) {
  await p.locator('.lb-pf-link:visible', { hasText: name }).first().click();
  await p.locator('.lb-pf-card', { hasText: name }).first().waitFor({ timeout: 30000 });
  await settle(p, 1200);
  return p.evaluate(() => { const r = document.querySelector('.lb-pf-card').getBoundingClientRect();
    return { inView: r.top >= -2 && r.top < window.innerHeight, cards: document.querySelectorAll('.lb-pf-card').length,
             scrollY: window.scrollY }; });
}
async function shot(p, name, sel) {
  if (!SHOTS) return;
  if (sel) await p.locator(sel).first().screenshot({ path: `${SHOTS}/cp72_${name}.png` });
  else await p.screenshot({ path: `${SHOTS}/cp72_${name}.png`, fullPage: true });
}
const links = (p) => p.locator('.lb-pf-link').allInnerTexts();
// the names whose links carry the selection highlight (the displayed portfolio)
const selected = (p) => p.locator('.lb-pf-link.selected').allInnerTexts();
// the badges after a name, in DOM order: [name, ...badges] for the first row matching
const nameRow = (p, sel) => p.evaluate((s) => { const c = document.querySelector(s);
  return c ? [...c.querySelectorAll('.lb-name, .lb-you-badge, .lb-computer')].map(e => e.className.split(' ')[0]) : null; }, sel);

(async () => {
  const b = await chromium.launch();
  // desktop, signed in (no entry of their own)
  { const [ctx, p] = await open(b, 'viewer', 1280, 900); await board(p);
    await chooseRound(p, CODES.r2);
    ok('no scroll on load', await p.evaluate(() => window.scrollY));
    const t = await body(p);
    ok('weekly counts', t.includes('23 entries · 3 humans · 20 computers'));
    ok('weekly computer labels', await p.locator('table.lb .lb-computer').count());
    const l = await links(p);
    ok('weekly links', l);
    ok('weekly approved names', ['Rusk & Research', 'Pap & Points', "Sho't Left Sindi"].every(n => t.includes(n)));
    ok('weekly private not linked', !l.includes(NAMES.sipho) && t.includes(NAMES.sipho));
    ok('weekly anonymous name hidden', !t.includes(NAMES.lerato));
    await shot(p, 'weekly_desktop_1280');
    ok('no selection on load', await selected(p));
    ok('desktop open scrolls', await openPortfolio(p, 'Rusk & Research'));
    ok('selected after first', await selected(p));
    const c = await p.locator('.lb-pf-card').innerText();
    ok('computer card', { strategy: c.includes('Strategy'), personality: c.includes('Personality'),
      footnote: c.includes('Computer opponents follow fixed selection rules and have no extra information.'),
      result: c.includes('Official result'), credits: c.includes('100 virtual (40 / 30 / 20 / 10)') });
    await shot(p, 'computer_portfolio_desktop_1280', '.lb-pf-card');
    await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(300);
    ok('desktop second selection replaces', await openPortfolio(p, 'Pap & Points'));
    ok('selected after second', await selected(p));
    await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(300);
    await shot(p, 'weekly_selected_desktop_1280');
    await tab(p, 'Championship'); await completedChampionship(p);
    const ct = await body(p);
    ok('championship counts', ct.match(/\d+ ranked participants · \d+ humans · 20 computers/) !== null);
    ok('championship computer labels', await p.locator('table.lb .lb-computer').count());
    await shot(p, 'championship_desktop_1280');
    await tab(p, 'Weekly'); await chooseRound(p, CODES.r3);
    ok('round change clears selection', [await selected(p), await p.locator('.lb-pf-card').count()]);
    const r3 = await body(p);
    ok('confirmed list shown', r3.includes('Confirmed portfolios'));
    ok('confirmed counts', r3.includes('23 entries · 3 humans · 20 computers · 1 not shared'));
    ok('confirmed private not named', !r3.includes(NAMES.sipho) && !r3.includes(NAMES.lerato));
    ok('confirmed no ranks', (await p.locator('.lb-confirmed').innerText()).match(/Rank|#\d|pts/) === null);
    ok('desktop list shown, expander hidden', [await p.locator('.lb-confirmed-desk').isVisible(),
      await p.locator('.lb-confirmed-more').isVisible()]);
    await shot(p, 'confirmed_desktop_1280', '.lb-confirmed');
    await openPortfolio(p, NAMES.thandi);
    ok('confirmed selected', await p.locator('.lb-confirmed-desk .lb-pf-link.selected').allInnerTexts());
    await shot(p, 'confirmed_selected_desktop_1280', '.lb-confirmed');
    const h = await p.locator('.lb-pf-card').innerText();
    ok('shared human card', { strategy: h.includes('Strategy'), pending: h.includes('Results appear here once') });
    await shot(p, 'human_portfolio_desktop_1280', '.lb-pf-card');
    await chooseRound(p, CODES.r1);
    await openPortfolio(p, 'Stoep Sitter Sam');
    const hist = await p.locator('.lb-pf-card').innerText();
    ok('historical card', hist.includes('Official result') && hist.includes('Stoep Sitter Sam'));
    await shot(p, 'historical_portfolio_desktop_1280');
    ok('desktop overflow', await overflow(p));
    await p.goto(BASE + '/account'); await p.waitForTimeout(800);
    ok('account sharing', (await p.locator('body').innerText()).includes('Portfolio sharing'));
    await shot(p, 'sharing_controls_desktop_1280', 'form[action="/account/portfolio-sharing"]');
    await ctx.close(); }
  // mobile, signed in (an entrant who shares)
  { const [ctx, p] = await open(b, 'thandi', 390, 844); await board(p);
    await chooseRound(p, CODES.r2);
    ok('mobile overflow board', await overflow(p));
    ok('mobile you badge after name', await nameRow(p, 'table.lb tr.me td.lb-name-cell'));
    ok('mobile podium badges', await p.locator('.ch-pod-rank ~ div .lb-computer, .ch-podium .lb-computer').count());
    await shot(p, 'weekly_mobile_390');
    ok('mobile open scrolls', await openPortfolio(p, 'Vuvuzela Vibes'));
    ok('mobile overflow card', await overflow(p));
    await shot(p, 'computer_portfolio_mobile_390', '.lb-pf-card');
    await chooseRound(p, CODES.r3);
    const more = p.locator('.lb-confirmed-more');
    ok('mobile expander', { collapsed: !(await more.evaluate(d => d.open)), desk: await p.locator('.lb-confirmed-desk').isVisible(),
      summary: (await more.locator('summary').innerText()).trim() });
    ok('mobile counts kept', (await p.locator('.lb-confirmed').innerText()).includes('23 entries · 3 humans · 20 computers'));
    await shot(p, 'confirmed_mobile_390', '.lb-confirmed');
    await more.locator('summary').click(); await p.waitForTimeout(400);
    ok('mobile summary open', (await more.locator('summary').innerText()).trim());
    ok('mobile own entry listed', await nameRow(p, '.lb-confirmed-more .lb-confirmed-item:has(.lb-you-badge)'));
    await shot(p, 'confirmed_mobile_open_390', '.lb-confirmed');
    ok('mobile list open scrolls', await openPortfolio(p, NAMES.thandi));
    ok('mobile selected', await p.locator('.lb-confirmed-more .lb-pf-link.selected').allInnerTexts());
    await p.evaluate(() => document.querySelector('.lb-confirmed').scrollIntoView());
    await shot(p, 'confirmed_mobile_selected_390', '.lb-confirmed');
    await shot(p, 'human_portfolio_mobile_390', '.lb-pf-card');
    await tab(p, 'Championship'); await completedChampionship(p); await shot(p, 'championship_mobile_390');
    ok('mobile overflow championship', await overflow(p));
    await p.goto(BASE + '/account'); await p.waitForTimeout(800);
    await shot(p, 'sharing_controls_mobile_390', 'form[action="/account/portfolio-sharing"]');
    await ctx.close(); }
  // desktop, signed in as the participant who shares (Thandi): the YOU badge (with its
  // person icon) follows their own name; it marks the signed-in participant, and the gold
  // selection marks the displayed portfolio, independently
  { const [ctx, p] = await open(b, 'thandi', 1280, 900); await board(p);
    await chooseRound(p, CODES.r2);
    ok('desktop you row', await nameRow(p, 'table.lb tr.me td.lb-name-cell'));
    ok('desktop you icon', await p.locator('table.lb tr.me .lb-you-badge .ic-user').count());
    await openPortfolio(p, NAMES.thandi);
    ok('desktop own selected with badge', [await selected(p),
      await p.locator('table.lb tr.me .lb-pf-link.selected ~ .lb-you-badge').count()]);
    await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(300);
    await shot(p, 'weekly_you_desktop_1280');
    await tab(p, 'Championship'); await completedChampionship(p);
    ok('championship you row', await nameRow(p, 'table.lb tr.me td.lb-name-cell'));
    await shot(p, 'championship_you_desktop_1280');
    await tab(p, 'Weekly'); await chooseRound(p, CODES.r3);
    await openPortfolio(p, NAMES.thandi);
    ok('desktop list you', await nameRow(p, '.lb-confirmed-desk .lb-confirmed-item:has(.lb-you-badge)'));
    await p.evaluate(() => document.querySelector('.lb-confirmed').scrollIntoView());
    await shot(p, 'confirmed_you_desktop_1280', '.lb-confirmed');
    await ctx.close(); }
  // reduced motion: the card is still brought into view (an instant jump)
  { const [ctx, p] = await open(b, 'viewer', 1280, 900, { reducedMotion: 'reduce' }); await board(p);
    await chooseRound(p, CODES.r2);
    ok('reduced motion no scroll on load', await p.evaluate(() => window.scrollY));
    ok('reduced motion open scrolls', await openPortfolio(p, 'Kasi Codebook'));
    await ctx.close(); }
  // guest
  { const [ctx, p] = await open(b, null, 1280, 900); await board(p);
    await chooseRound(p, CODES.r2);
    ok('guest no links', (await links(p)).length);
    ok('guest computer labels', await p.locator('table.lb .lb-computer').count());
    await chooseRound(p, CODES.r3);
    ok('guest sign-in prompt', (await body(p)).includes('Sign in to view confirmed portfolios'));
    ok('guest no list items', await p.locator('.lb-confirmed-item').count());
    await ctx.close(); }
  await b.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


def _run(stack) -> dict:
    consts = {"BASE": stack["base"], "COOKIES": stack["cookies"], "NAME": stack["cookie_name"],
              "SHOTS": os.environ.get("DISKI9_SHOTS", ""), "CODES": stack["codes"],
              "NAMES": stack["names"]}  # fmt: skip
    head = "".join(f"const {k} = {json.dumps(v)};\n" for k, v in consts.items())
    res = subprocess.run(["node", "-e", head + SCRIPT], capture_output=True, text=True,
                         timeout=900, cwd=ROOT)  # fmt: skip
    assert res.returncode == 0, res.stderr[-4000:]
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_portfolio_journeys_in_a_real_browser(stack):
    out = _run(stack)
    c = out["checks"]
    assert out["errors"] == [], out["errors"]
    assert c["weekly counts"] and c["weekly computer labels"] >= 20, c
    assert c["no scroll on load"] == 0 and c["reduced motion no scroll on load"] == 0, c
    for k in ("desktop open scrolls", "mobile open scrolls", "mobile list open scrolls",
              "reduced motion open scrolls"):  # fmt: skip
        assert c[k]["inView"] and c[k]["scrollY"] > 0 and c[k]["cards"] == 1, (k, c[k])
    second = c["desktop second selection replaces"]
    assert second["inView"] and second["cards"] == 1, second  # replaced, never added
    assert c["desktop list shown, expander hidden"] == [True, False], c
    assert c["mobile expander"] == {"collapsed": True, "desk": False,
                                    "summary": "Show 22 confirmed portfolios"}, c  # fmt: skip
    assert c["mobile counts kept"], c
    assert c["weekly approved names"] and c["weekly private not linked"], c
    assert c["weekly anonymous name hidden"], c
    links = set(c["weekly links"])
    assert {"Rusk & Research", "Thandi Synthetic"} <= links and "Sipho Synthetic" not in links
    assert len(links) == 22  # 20 computers, Thandi, Lerato's alias; never Sipho
    assert c["computer card"] == {"strategy": True, "personality": True, "footnote": True,
                                  "result": True, "credits": True}  # fmt: skip
    assert c["championship computer labels"] >= 20 and c["championship counts"], c
    assert c["confirmed list shown"] and c["confirmed counts"], c
    assert c["confirmed private not named"] and c["confirmed no ranks"], c
    assert c["shared human card"] == {"strategy": False, "pending": True}, c
    assert c["historical card"] and c["account sharing"], c
    assert c["mobile own entry listed"] == ["lb-name", "lb-you-badge"], c
    assert c["desktop you row"] == ["lb-name", "lb-you-badge"] and c["desktop you icon"] == 1, c
    assert c["desktop own selected with badge"] == [[NAMES_THANDI], 1], c
    assert c["championship you row"] == ["lb-name", "lb-you-badge"], c
    assert c["desktop list you"] == ["lb-name", "lb-you-badge"], c
    assert c["mobile summary open"] == "Hide confirmed portfolios", c
    assert c["mobile you badge after name"] == ["lb-name", "lb-you-badge"], c
    assert c["mobile podium badges"] >= 1, c  # the Computer label on podium cards
    assert c["no selection on load"] == [] and c["selected after first"] == ["Rusk & Research"], c
    assert c["selected after second"] == ["Pap & Points"], c  # the highlight moves
    assert c["round change clears selection"] == [[], 0], c
    assert c["confirmed selected"] == [NAMES_THANDI], c
    assert c["mobile selected"] == [NAMES_THANDI], c
    for k in ("desktop overflow", "mobile overflow board", "mobile overflow card",
              "mobile overflow championship"):  # fmt: skip
        assert c[k] <= 0, (k, c[k])
    assert c["guest no links"] == 0 and c["guest computer labels"] >= 20, c
    assert c["guest sign-in prompt"] and c["guest no list items"] == 0, c
