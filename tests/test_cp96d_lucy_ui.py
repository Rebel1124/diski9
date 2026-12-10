"""CP9.6-D: the Lucy workspace, dock and Ask Lucy in the Dash app.

Entitlement is enforced by the service on the server; the interface also hides Lucy from
guests and non-entitled accounts. Browser checks at 390, 768 and 1280 px use the
demonstration store with scripted demo replies (offline, no AI); ``DISKI9_SHOTS`` saves
screenshots.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import threading
from decimal import Decimal

import pytest

from diski9.app import create_app, lucy_ui
from diski9.app.data import ScreenerData
from diski9.backend.auth.permissions import GUEST
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy.demo import build_demo_service, demo_owner

from . import demo_store as D
from .test_app import _find, _free_port, _text


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucyui") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def _owner_app(env, **kw):
    data, store = env
    return create_app(data, lucy=build_demo_service(store, lambda: D.NOW, **kw))


def _nav_labels(app):
    from diski9.app.challenge.callbacks import nav_links

    with app.server.test_request_context("/"):
        return [_text(link) for link in nav_links("/")]


def test_lucy_is_shown_to_the_entitled_owner_only(env):
    data, store = env
    assert "Lucy" in _nav_labels(_owner_app(env))[-1]
    assert not any("Lucy" in x for x in _nav_labels(create_app(data)))  # guest app
    guest = create_app(data, lucy=build_demo_service(store, lambda: D.NOW,
                                                     principal=lambda: GUEST))  # fmt: skip
    assert not any("Lucy" in x for x in _nav_labels(guest))
    with guest.server.test_request_context("/lucy"):
        page = lucy_ui.page()
        assert lucy_ui.OWNER_ONLY in _text(page) and lucy_ui.dock() == []
    no_feature = dataclasses.replace(demo_owner(D.NOW), features=frozenset())
    app = create_app(data, lucy=build_demo_service(store, lambda: D.NOW,
                                                   principal=lambda: no_feature))  # fmt: skip
    with app.server.test_request_context("/lucy"):
        assert lucy_ui.OWNER_ONLY in _text(lucy_ui.page())


def test_unavailable_when_no_lucy_service_is_configured(env, monkeypatch):
    data, _ = env
    app = create_app(data)
    monkeypatch.setattr(lucy_ui, "_principal", lambda: demo_owner(D.NOW))
    with app.server.test_request_context("/lucy"):
        assert lucy_ui.visible()  # an entitled owner, but Lucy is not running here
        assert lucy_ui.UNAVAILABLE in _text(lucy_ui.page())
        assert lucy_ui.UNAVAILABLE in _text(lucy_ui.dock())


def test_workspace_layout_and_usage_wording(env):
    app = _owner_app(env)
    with app.server.test_request_context("/lucy"):
        page = lucy_ui.page()
        t = _text(page)
        assert "Your football research companion" in t and "No match selected" in t
        assert lucy_ui.USAGE_NOTE in t and "US$20.00" in t
        assert "Scripted demo replies (offline, no AI)" in t
        log = _find(page, lambda c: getattr(c, "role", None) == "log")
        assert len(log) == 1 and getattr(log[0], "aria-live") == "polite"


def test_ask_lucy_card_in_investigate_for_the_owner_only(env):
    from diski9.app.app import lucy_entry

    data, store = env
    r, _, _ = data.detail(D.MAIN)
    with _owner_app(env).server.test_request_context("/lab"):
        card = lucy_entry(r)
        assert "Ask Lucy about this match" in _text(card)
        btn = _find(card, lambda c: isinstance(getattr(c, "id", None), dict)
                    and c.id.get("type") == "lucy-ask")  # fmt: skip
        assert btn[0].id["f"] == D.MAIN
    with create_app(data).server.test_request_context("/lab"):
        assert lucy_entry(r) is None


# ---------------------------------------------------------------- browser
BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  const lucyCount = (p, sel) => p.evaluate((s) => document.querySelectorAll(s + ' .lucy-msg.lucy:not(.welcome):not(.typing)').length, sel);
  for (const w of WIDTHS) {
    const p = await (await b.newContext({ viewport: { width: w, height: 900 } })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(w + ': ' + m.text()); });
    const r = {};
    const shot = async (name, full = true) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/lucy_${name}_${w}.png`, fullPage: full }); };
    const overflow = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    r.navLucy = await p.locator('.nav-link.nav-lucy').count();
    await shot('empty');
    // choose a match: the thread starts with Lucy's welcome for it
    await p.locator('.lucy-pick').click();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Brookvale v Ashford'));
    await p.waitForSelector('.lucy-page .lucy-chip');
    // a suggestion chip: loading state (typing indicator, thinking orb, send disabled) then the reply
    await p.locator('.lucy-page .lucy-chip').first().click();
    await p.waitForSelector('.lucy-page .lucy-msg.typing');
    r.loading = await p.evaluate(() => ({
      typing: !!document.querySelector('.lucy-page .lucy-msg.typing'),
      thinking: !!document.querySelector('.lucy-page .lucy-orb.thinking'),
      disabled: document.querySelector('.lucy-page .lucy-send').disabled }));
    await shot('loading', false);
    await p.waitForFunction(() => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length >= 1, null, { timeout: 20000 });
    // a typed question (Enter sends)
    await p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first().fill('How is the recent form?');
    await p.keyboard.press('Enter');
    await p.waitForFunction(() => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length >= 2, null, { timeout: 20000 });
    await p.waitForTimeout(300);
    r.transcript = await p.locator('.lucy-page .lucy-transcript').innerText();
    r.checked = await p.locator('.lucy-page .lucy-checked').count();
    r.usage = await p.locator('.lucy-page .lucy-use').innerText();
    r.overflow = { workspace: await overflow() };
    await shot('conversation');
    // switch match: a fresh thread, nothing of the first match
    await p.locator('.lucy-pick').click();
    await p.getByText('Glenmoor v Carrow · Premier League').last().click();
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Glenmoor v Carrow'));
    await p.waitForTimeout(300);
    r.switched = await p.locator('.lucy-page .lucy-transcript').innerText();
    r.recent = await p.locator('.lucy-resume').allInnerTexts();
    await shot('switched');
    // resume the earlier match: its own conversation comes back
    await p.locator('.lucy-resume', { hasText: 'Brookvale v Ashford' }).click();
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Brookvale v Ashford'));
    await p.waitForTimeout(300);
    r.resumed = await p.locator('.lucy-page .lucy-transcript').innerText();
    // Match Lab: Investigate -> Ask Lucy opens the dock with that match in context
    await p.goto(BASE + 'lab?fixture=' + OTHER + '&ctx=research');
    await p.waitForSelector('.lab-tab.t-investigate');
    await p.locator('.lab-tab.t-investigate').click();
    await p.waitForSelector('.lucy-ask');
    r.fabVisible = await p.locator('.lucy-fab').isVisible();
    await shot('ask_card', false);
    await p.locator('.lucy-ask').click();
    await p.waitForFunction(() => document.querySelector('.lucy-dock.open'), null, { timeout: 8000 });
    await p.waitForTimeout(400);
    r.dockCtx = await p.locator('.lucy-dock .lucy-ctx').innerText();
    await p.locator('.lucy-dock .lucy-chip').nth(2).click();
    await p.waitForFunction(() => document.querySelectorAll('.lucy-dock .lucy-msg.lucy:not(.welcome):not(.typing)').length >= 1, null, { timeout: 20000 });
    await p.waitForTimeout(300);
    r.dockReply = await p.locator('.lucy-dock .lucy-transcript').innerText();
    r.overflow.lab = await overflow();
    await shot('dock', false);
    // the dock closes, and survives navigation (same session)
    await p.locator('.lucy-dock-close').click();
    r.dockClosed = await p.evaluate(() => !document.querySelector('.lucy-dock.open'));
    await p.locator('.nav-link', { hasText: 'Training Ground' }).first().click();
    await p.locator('.lucy-fab').click();
    await p.waitForFunction(() => document.querySelector('.lucy-dock.open'));
    r.dockAfterNav = await p.locator('.lucy-dock .lucy-transcript').innerText();
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""

ERRORS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  for (const w of [390, 1280]) {
    const p = await (await b.newContext({ viewport: { width: w, height: 800 } })).newPage();
    const shot = async (name) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/lucy_${name}_${w}.png`, fullPage: false }); };
    // allowance reached: the turn is refused before any model call and the owner sees why
    await p.goto(BUDGET + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first().fill('Hello Lucy');
    await p.keyboard.press('Enter');
    await p.waitForSelector('.lucy-page .lucy-notice');
    await p.waitForTimeout(200);
    const budget = await p.locator('.lucy-page .lucy-notice').last().innerText();
    await shot('error_allowance');
    // a guest: no Lucy tab, no dock, the page refuses
    await p.goto(GUEST + 'lucy'); await p.waitForSelector('.lucy-empty-state');
    const guest = { text: await p.locator('.lucy-empty-state').innerText(),
                    tab: await p.locator('.nav-link.nav-lucy').count(),
                    fab: await p.locator('.lucy-fab').count() };
    await shot('refused_guest');
    out[w] = { budget, guest };
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _serve(app):
    from werkzeug.serving import make_server

    port = _free_port()
    srv = make_server("127.0.0.1", port, app.server, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}/"


def _node(script, head):
    if (
        shutil.which("node") is None
        or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode
    ):
        pytest.skip("node with playwright not available")
    res = subprocess.run(["node", "-e", head + script], capture_output=True, text=True,
                         timeout=400)  # fmt: skip
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_browser_workspace_dock_and_switching(env):
    shots = os.environ.get("DISKI9_SHOTS", "")
    widths = {}
    for w in (390, 768, 1280):  # a fresh owner session per width
        srv, base = _serve(_owner_app(env, delay_s=0.6))
        try:
            out = _node(BROWSER, f"const BASE = '{base}'; const OTHER = {D.OTHER}; "
                                 f"const WIDTHS = [{w}]; const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
        finally:
            srv.shutdown()
        assert out["errors"] == [], out["errors"]
        widths.update(out["widths"])
    for w, r in widths.items():
        assert r["navLucy"] == 1, w
        assert r["loading"] == {"typing": True, "thinking": True, "disabled": True}, (w, r)
        t = r["transcript"]
        assert "Power edge" in t and "L W W L W" in t and r["checked"] >= 2, (w, t)
        assert r["usage"].startswith("US$0.0") and "US$20.00" in r["usage"], (w, r["usage"])
        assert "Power edge" not in r["switched"] and "Glenmoor v Carrow" in r["switched"], w
        assert any("Brookvale v Ashford" in x for x in r["recent"]), (w, r["recent"])
        assert "Power edge" in r["resumed"] and "L W W L W" in r["resumed"], w
        assert r["fabVisible"] and "Glenmoor v Carrow" in r["dockCtx"], (w, r)
        assert "met" in r["dockReply"] or "earlier meetings" in r["dockReply"], (w, r["dockReply"])
        assert r["dockClosed"] and "Glenmoor" in r["dockAfterNav"], w
        assert all(v <= 0 for v in r["overflow"].values()), (w, r["overflow"])


def test_browser_error_and_refusal_states(env):
    data, store = env
    budget_svc = build_demo_service(store, lambda: D.NOW)
    budget_svc.runtime.config = dataclasses.replace(budget_svc.runtime.config,
                                                    monthly_ceiling_usd=Decimal("0.01"))  # fmt: skip
    b_srv, b_base = _serve(create_app(data, lucy=budget_svc))
    g_srv, g_base = _serve(create_app(data, lucy=build_demo_service(
        store, lambda: D.NOW, principal=lambda: GUEST)))  # fmt: skip
    shots = os.environ.get("DISKI9_SHOTS", "")
    try:
        out = _node(ERRORS, f"const BUDGET = '{b_base}'; const GUEST = '{g_base}'; "
                            f"const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
    finally:
        b_srv.shutdown()
        g_srv.shutdown()
    for w, r in out.items():
        assert "allowance has been reached" in r["budget"], (w, r)
        assert lucy_ui.OWNER_ONLY in r["guest"]["text"], (w, r)
        assert r["guest"]["tab"] == 0 and r["guest"]["fab"] == 0, (w, r)
