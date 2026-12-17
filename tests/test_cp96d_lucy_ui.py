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
        assert lucy_ui.USAGE_NOTE in t and "US$30.00" in t  # K6: the demo shows the US$30 authority
        assert "Scripted demo replies (offline, no AI)" in t
        log = _find(page, lambda c: getattr(c, "role", None) == "log")
        assert len(log) == 1 and getattr(log[0], "aria-live") == "polite"


def _by_type(tree, kind):
    return _find(tree, lambda c: isinstance(getattr(c, "id", None), dict)
                 and c.id.get("type") == kind)  # fmt: skip


def test_identity_palette_and_navigation_icon_follow_the_conventions():
    """Lucy's identity is the Training Ground's blue (Intermediate) and gold (Advanced)
    tokens; the earlier violet is gone and the nav icon has no colour of its own."""
    import pathlib

    css = (pathlib.Path(lucy_ui.__file__).parent / "assets" / "style.css").read_text()
    lucy = css[css.index("CP9.6-D: Lucy workspace") :]
    assert "--lucy: var(--tg-l2)" in lucy and "--lucy-gold: var(--tg-l3)" in lucy
    assert "--tg-l2: #60a5fa" in css and "--tg-l3: #f2b84b" in css
    assert "#a78bfa" not in lucy and "167, 139, 250" not in lucy
    assert ".nav-lucy .nav-ic" not in css  # grey, gold when selected: the shared rules


def test_analyse_match_and_talk_are_placeholders_only(env):
    """Analyse Match is live from CP9.6-E (confirmation first); Talk is a visual placeholder with
    no microphone, voice session, speech recognition or synthesis anywhere."""
    import pathlib

    app = _owner_app(env)
    svc = app.server.config["DISKI9_LUCY"]
    with app.server.test_request_context("/lucy"):
        svc.set_context(None, D.MAIN)
        page = lucy_ui.page()
        btn = _by_type(page, "lucy-r-analyse")[0]  # CP9.6-E: live (confirmation first)
        assert not getattr(btn, "disabled", False) and "Analyse Match" in _text(btn)
        t = _text(page)
        assert all(a in t for a in lucy_ui.RESEARCH_AREAS)
        modes = _by_type(page, "lucy-mode")
        assert [m.id["m"] for m in modes] == ["chat", "talk", "chat-back"]
        assert (
            lucy_ui.TALK_SOON in t and "This Week's Matches" in t
        )  # weekly history (Stage 2 name)
    root = pathlib.Path(lucy_ui.__file__).parent
    # CP9.6-F: the LiveKit *text* client is loaded in live mode (lucy_static/lucy_live.js);
    # no voice API anywhere in the interface or the live client
    code = "".join(p.read_text() for p in [*root.glob("assets/*.js"), root / "lucy_ui.py",
                                           root / "lucy_reference.py",
                                           root / "lucy_static" / "lucy_live.js"])  # fmt: skip
    for api in ("getUserMedia", "mediaDevices", "SpeechRecognition", "speechSynthesis",
                "setMicrophoneEnabled", "AudioContext"):  # fmt: skip
        assert api not in code, api


def test_kickoff_uses_the_match_lab_time_convention(env):
    data, _ = env
    app = _owner_app(env)
    svc = app.server.config["DISKI9_LUCY"]
    r, _, _ = data.detail(D.MAIN)
    with app.server.test_request_context("/lucy"):
        svc.set_context(None, D.MAIN)
        card = _text(_by_type(lucy_ui.page(), "lucy-match")[0])
        assert f"{data.local(r['fixture']['kickoff'])} SAST" in card and "UTC" not in card
        # CP9.6 enhancement C: directly under the heading, above the match picker
        assert card.index("Talking about") < card.index("Open in Match Lab") < card.index("SAST")


def test_allowance_status_disables_paid_messages(env):
    """When no further turn can be authorised the composer is disabled with one persistent
    status (insufficient or exhausted); the demo allowance is labelled as simulated."""
    data, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    svc.runtime.config = dataclasses.replace(svc.runtime.config,
                                             monthly_ceiling_usd=Decimal("0.05"))  # fmt: skip
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        svc.set_context(None, D.MAIN)
        page = lucy_ui.page()
        assert _by_type(page, "lucy-input")[0].disabled is True
        assert _by_type(page, "lucy-send")[0].disabled is True
        assert all(c.disabled for c in _by_type(page, "lucy-chip"))
        status = _text(_by_type(page, "lucy-status")[0])
        assert "less than one reply can need" in status
        t = _text(page)
        assert "Demonstration allowance (simulated)" in t and lucy_ui.DEMO_USAGE_NOTE in t
    with _owner_app(env).server.test_request_context("/lucy"):
        page = lucy_ui.page()
        assert _by_type(page, "lucy-input")[0].disabled is False
        assert _text(_by_type(page, "lucy-status")[0]) == ""


def test_match_reference_uses_the_match_lab_sources(env):
    """Every reference figure is the Match Lab's: the Goal Model payload, the CP4R market
    baseline and ``compare`` (margin removed); no odds column (CP9.6 enhancement B)."""
    from diski9.app.lab import market_value
    from diski9.app.lucy_reference import reference

    data, _ = env
    r, ov, _ = data.detail(D.MAIN)
    with _owner_app(env).server.test_request_context("/lucy"):
        t = _text(reference(data, D.MAIN))
    eg = r["goal_model"]["estimated_goals"]
    assert f"{eg['home']:.2f}" in t and f"{eg['away']:.2f}" in t
    assert f"{eg['home'] + eg['away']:.2f}" in t
    mb = data.market_baseline(D.MAIN).payload()["estimated_goals"]
    assert f"{mb['home']:.2f}" in t and f"{mb['away']:.2f}" in t
    mv = market_value("1X2", ov, r["goal_model"]["probabilities"])
    for o in mv.outcomes:
        assert f"{o.probability * 100:.1f}%" in t and f"{o.market_probability * 100:.1f}%" in t
    # CP9.6 enhancement B: the Lucy card is "Probabilities" with no odds column (the Match
    # Lab and Home keep the observed odds)
    from diski9.app.lucy_reference import probabilities_block

    with _owner_app(env).server.test_request_context("/lucy"):
        pb = _text(probabilities_block(data, r, ov, "1X2"))
    for o in mv.outcomes:
        assert f"{float(o.odds):.2f}" not in pb
    assert "Odds" not in pb and "margin included" not in pb
    for words in ("Match Reference", "Estimated goals", "Probabilities",
                  "Power & Tempo", "How they compare", "margin removed", "SAST"):  # fmt: skip
        assert words in t, words
    assert "Probabilities and odds" not in t
    # owner simplification: the rest stays in the Match Lab (and in Lucy's tools)
    for gone in ("Recent form", "League positions", "Last 5 meetings", "Last five matches",
                 "League Power & Tempo"):  # fmt: skip
        assert gone not in t, gone
    from diski9.lucy.context import resolve_context
    from diski9.lucy.registry import build_registry

    names = build_registry(env[1], resolve_context(env[1], D.MAIN)).names
    assert {"team_matches", "head_to_head", "standings", "team_ratings"} <= set(names)
    assert "Edge" not in t and " EV" not in t  # reference only: no value verdicts


def test_match_reference_unavailable_states_never_invent_values(env):
    from diski9.app.lucy_reference import probabilities_block, reference

    data, _ = env
    r, _, _ = data.detail(D.MAIN)
    no_model = {**r, "goal_model": {"available": False, "message": "No model for this league."}}
    with _owner_app(env).server.test_request_context("/lucy"):
        t = _text(probabilities_block(data, no_model, None, "BTTS"))
        assert "No model or market-implied estimate" in t
        assert "No bookmaker prices stored for this market" in t and "%" not in t
        assert "Choose a match" in _text(reference(data, None))
        assert "unavailable" in _text(reference(data, 999999))


def test_match_reference_makes_no_paid_or_provider_calls(env, monkeypatch):
    """Rendering, switching and changing market read stored data only: no ledger row,
    no provider client, no API-Football request."""
    import ast
    import pathlib

    app = _owner_app(env)
    svc = app.server.config["DISKI9_LUCY"]
    owner = __import__("diski9.research_service.settings", fromlist=["TrustedOwner"])
    repo = svc.runtime.repo_for(owner.TrustedOwner(demo_owner(D.NOW).user_id,
                                                   established_by="server_session"))  # fmt: skip
    before = len(repo.ledger_rows()) if hasattr(repo, "ledger_rows") else None
    with app.server.test_request_context("/lucy"):
        for fid in (D.MAIN, D.OTHER, D.MAIN):
            svc.set_context(None, fid)
            lucy_ui.page()
    if before is not None:
        assert len(repo.ledger_rows()) == before
    assert svc.usage()["used_usd"] == 0
    src = (pathlib.Path(lucy_ui.__file__).parent / "lucy_reference.py").read_text()
    names = {n.module or "" for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)}
    names |= {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import)
              for a in n.names}  # fmt: skip
    assert not any(x in m for m in names for x in ("api_football", "research_providers",
                                                    "openai", "match_research", "lucy"))  # fmt: skip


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
    await p.waitForFunction(() => (document.querySelector('.lucy-ref .ref-goals') || {}).innerText);
    r.refFirst = await p.locator('.lucy-ref').innerText();
    // the reference's market selector: Both Teams to Score
    await p.locator('.lucy-ref .ref-markets label', { hasText: 'Both Teams to Score' }).click();
    await p.waitForFunction(() => document.querySelector('.lucy-ref .ref-probs').innerText.includes('Yes'));
    r.refBtts = await p.locator('.lucy-ref .ref-probs').innerText();
    // Chat | Talk: Talk replaces the composer with the voice placeholder; same conversation
    await p.locator('.lucy-mode', { hasText: 'Talk' }).click();
    await p.waitForSelector('.lucy-convo.mode-talk .lucy-talk', { state: 'visible' });
    r.talk = await p.evaluate(() => ({
      composer: getComputedStyle(document.querySelector('.lucy-page .lucy-composer')).display,
      pressed: document.querySelector('.lucy-mode[aria-pressed="true"]').innerText }));
    await shot('talk');
    await p.locator('.lucy-talk button', { hasText: 'Continue in Chat' }).click();
    await p.waitForFunction(() => !document.querySelector('.lucy-convo.mode-talk'));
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
    r.align = await p.evaluate(() => {
      const c = document.querySelector('.lucy-convo').getBoundingClientRect();
      const s = document.querySelector('.lucy-side').getBoundingClientRect();
      const t = document.querySelector('.lucy-page .lucy-transcript');
      const comp = document.querySelector('.lucy-page .lucy-composer').getBoundingClientRect();
      return { diff: Math.abs(c.bottom - s.bottom), stacked: s.top >= c.bottom - 1,
               scrolls: t.scrollHeight >= t.clientHeight, composerIn: comp.bottom <= c.bottom + 1 }; });
    await shot('conversation');
    await p.locator('.lucy-ref').scrollIntoViewIfNeeded();
    r.refLayout = await p.evaluate(() => {
      const g = document.querySelector('.lucy-ref .ref-goals-card').getBoundingClientRect();
      const q = document.querySelector('.lucy-ref .ref-probs-card').getBoundingClientRect();
      const t = document.querySelector('.lucy-ref .ref-pt-card').getBoundingClientRect();
      const grid = document.querySelector('.lucy-ref .ref-grid').getBoundingClientRect();
      return { sideBySide: Math.abs(g.top - q.top) < 2 && q.left > g.right,
               ptFull: Math.abs(t.width - grid.width) < 2, ptBelow: t.top >= Math.max(g.bottom, q.bottom) - 1 }; });
    if (SHOTS) await p.locator('.lucy-ref').screenshot({ path: `${SHOTS}/lucy_reference_${w}.png` });
    // switch match: a fresh thread, nothing of the first match
    await p.locator('.lucy-pick').click();
    await p.getByText('Glenmoor v Carrow · Premier League').last().click();
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Glenmoor v Carrow'));
    await p.waitForTimeout(300);
    r.switched = await p.locator('.lucy-page .lucy-transcript').innerText();
    await p.waitForFunction(() => document.querySelector('.lucy-ref').innerText.includes('Glenmoor'));
    r.refSwitched = await p.locator('.lucy-ref').innerText();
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
    r.colours = await p.evaluate(() => {
      const cs = (sel, prop) => { const e = document.querySelector(sel); return e ? getComputedStyle(e)[prop] : ''; };
      return [cs('.lucy-dock', 'borderTopColor'), cs('.lucy-fab', 'borderTopColor'),
              cs('.lucy-ask-card', 'borderTopColor'), cs('.lucy-ask', 'backgroundColor'),
              cs('.lucy-dock .lucy-body', 'borderTopColor'), cs('.lucy-dock .lucy-msg.owner .lucy-text', 'borderTopColor'),
              cs('.lucy-dock .lucy-send', 'backgroundImage'), cs('.lucy-dock .lucy-orb-core', 'backgroundImage')].join(' | '); });
    r.overflow.lab = await overflow();
    await shot('dock', false);
    // the dock closes, and survives navigation (same session)
    await p.locator('.lucy-dock-close').click();
    // closing runs two chained clientside callbacks: wait for the closed class, then read it
    await p.waitForFunction(() => !document.querySelector('.lucy-dock.open'), null, { timeout: 5000 });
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
    // allowance: too little left for a reply - one persistent status, paid messages off
    await p.goto(BUDGET + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.waitForSelector('.lucy-page .lucy-status:not(:empty)');
    const budget = { status: await p.locator('.lucy-page .lucy-status').innerText(),
      input: await p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first().isDisabled(),
      send: await p.locator('.lucy-page .lucy-send').isDisabled(),
      notices: await p.locator('.lucy-page .lucy-notice').count() };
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
        assert "stronger side" in t and "L W W L W" in t and r["checked"] >= 2, (w, t)
        assert r["usage"].startswith("US$0.0") and "US$30.00" in r["usage"], (w, r["usage"])
        assert "stronger side" not in r["switched"] and "Glenmoor v Carrow" in r["switched"], w
        # the reference follows the match: nothing of the first match remains
        assert "Brookvale" in r["refFirst"] and "Estimated goals" in r["refFirst"], w
        assert "Glenmoor" in r["refSwitched"] and "Brookvale" not in r["refSwitched"], w
        lay = r["refLayout"]
        assert lay["ptFull"] and lay["ptBelow"], (w, lay)
        assert lay["sideBySide"] == (int(w) >= 1000), (w, lay)
        assert "Yes" in r["refBtts"] and "No" in r["refBtts"], (w, r["refBtts"])
        assert r["talk"] == {"composer": "none", "pressed": "Talk\nSoon"} or (
            r["talk"]["composer"] == "none" and r["talk"]["pressed"].startswith("Talk")
        ), r["talk"]
        a = r["align"]
        assert a["scrolls"] and a["composerIn"], (w, a)
        if int(w) >= 1000:  # side by side: the bottoms align
            assert a["diff"] <= 2, (w, a)
        else:
            assert a["stacked"], (w, a)
        assert any("Brookvale v Ashford" in x for x in r["recent"]), (w, r["recent"])
        assert "stronger side" in r["resumed"] and "L W W L W" in r["resumed"], w
        assert r["fabVisible"] and "Glenmoor v Carrow" in r["dockCtx"], (w, r)
        assert "met" in r["dockReply"] or "earlier meetings" in r["dockReply"], (w, r["dockReply"])
        assert r["dockClosed"] and "Glenmoor" in r["dockAfterNav"], w
        # Lucy's blue and gold everywhere (dock, button, Ask Lucy, bubbles, send, orb);
        # no legacy violet or Lucy teal
        col = r["colours"]
        assert col.count("96, 165, 250") >= 5 and "242, 184, 75" in col, (w, col)
        assert "167, 139, 250" not in col and "45, 212, 191" not in col, (w, col)
        assert all(v <= 0 for v in r["overflow"].values()), (w, r["overflow"])


def test_browser_error_and_refusal_states(env):
    data, store = env
    budget_svc = build_demo_service(store, lambda: D.NOW)
    budget_svc.runtime.config = dataclasses.replace(budget_svc.runtime.config,
                                                    monthly_ceiling_usd=Decimal("0.05"))  # fmt: skip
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
        b = r["budget"]
        assert "less than one reply can need" in b["status"] and b["input"] and b["send"], (w, b)
        assert b["notices"] == 0, (w, b)
        assert lucy_ui.OWNER_ONLY in r["guest"]["text"], (w, r)
        assert r["guest"]["tab"] == 0 and r["guest"]["fab"] == 0, (w, r)
