"""CP9.6 Stage 2: Lucy usability, analytical accuracy and presentation.

* G - Lucy's ratings tool carries the match's two teams' **current** values (score, rank,
  descriptors), identical to the Match Lab's Power & Tempo card (root cause: the registry
  passed no focus, so the current values were left out and only history ranks remained);
* H - guidance version 3: the approved Power and Tempo definitions, current values versus
  history; the C3-M text is kept verbatim for its probe record;
* I - a read-only ``recent_form`` tool quoting the Match Lab's recent results (the Diski
  Form Score was retired from active use on 13 Dec 2026, CP9.6 option D-1);
* C - This Week's Matches: discussed or researched this week, once each, current marked;
* F - safe Markdown for Lucy's replies (components only; nothing executes);
* B/D/J - indicators, the out-of-order response guard and the chip path in a browser;
* K - the two odds freshness rules are distinct by design.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from diski9.app import lucy_ui
from diski9.app.lucy_markdown import render
from diski9.football_tools import ratings_discussion as rd
from diski9.football_tools.form_tool import recent_form
from diski9.football_tools.research_input import cached_payload
from diski9.football_tools.store import FootballStore
from diski9.lucy.assistant import LUCY
from diski9.lucy.context import resolve_context
from diski9.lucy.demo import build_demo_service, demo_owner, ticking
from diski9.lucy.registry import build_registry
from diski9.lucy.sessions import Turn
from diski9.research_eval import c3l

from . import demo_store as D
from .test_cp96d_lucy_ui import _node, _serve


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    path = tmp_path_factory.mktemp("lucy_s2") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def _plain(x):
    return json.loads(json.dumps(x, default=lambda o: o.to_plotly_json()))


def _text(x) -> str:
    out = []

    def walk(n):
        if isinstance(n, str):
            out.append(n)
        elif isinstance(n, list):
            for k in n:
                walk(k)
        elif isinstance(n, dict):
            walk((n.get("props") or {}).get("children"))

    walk(_plain(x))
    return " ".join(out)


# ------------------------------------------------------------------ G: current ratings
def test_ratings_tool_gives_the_current_values_the_match_lab_shows(env):
    from diski9.app import power_tempo

    data, store = env
    reg = build_registry(store, resolve_context(store, D.MAIN))
    focus = reg.call("team_ratings", {})["league"]["focus_teams"]
    assert {t["team"] for t in focus} == {"Brookvale", "Ashford"}  # the match's two teams
    with store.read() as conn:
        payload = json.loads(cached_payload(conn, D.MAIN).payload)
    vm = power_tempo.view_model(data.engine, D.MAIN, payload, D.NOW)
    card = {vm["home_name"]: vm["home"]["display"], vm["away_name"]: vm["away"]["display"]}
    for t in focus:  # same scores and ranks as the Match Lab card (same cutoff, same service)
        for k in ("power_score", "power_rank", "tempo_score", "tempo_rank"):
            assert t["values"][k] == card[t["team"]][k], (t["team"], k)
    assert any(t["values"]["tempo_rank"] == "2nd of 10" for t in focus)
    # history keeps past positions, clearly separate from the current values
    hist = reg.call("team_ratings", {})["history"]
    assert all("after_match" in p for h in hist for p in h["points"])


# ------------------------------------------------------------------ H: guidance
def test_guidance_v3_uses_the_approved_definitions_and_keeps_v2_verbatim():
    g = rd.DISCUSSION_GUIDANCE
    assert rd.DISCUSSION_GUIDANCE_VERSION == 3 and LUCY.guidance_version == 3
    assert LUCY.guidance == g and g in LUCY.instructions
    assert "scoring record" not in g  # the imprecise v2 wording (live finding H)
    for phrase in ("underlying scoring strength", "not simply goals scored, league position",
                   "scoring environment", "not playing speed",
                   "doesn't necessarily mean more goals for that team itself",
                   "already inside its estimated goals", "not separate reasons to adjust",
                   "focus_teams", "never present one of those as its current",
                   "say you can't confirm it", "calculate or invent"):  # fmt: skip
        assert phrase in g, phrase
    assert "scoring record" in rd.DISCUSSION_GUIDANCE_V2  # C3-M text unchanged
    assert rd.DISCUSSION_GUIDANCE_V2 in c3l.INSTRUCTIONS_V2 and g not in c3l.INSTRUCTIONS_V2


# --------------------------------- I: recent results (CP9.6-D: Form Score retired, D-1)
def test_recent_form_quotes_the_match_lab_recent_results(env):
    _, store = env
    with store.read() as conn:
        payload = json.loads(cached_payload(conn, D.MAIN).payload)
    res = recent_form(store, D.MAIN)
    assert res.status == "ok"
    for side in ("home", "away"):
        form = payload["teams"][side]["form"]
        mine = res.data["teams"][side]
        assert "form_score" not in mine
        assert mine["results_most_recent_first"] == form["sequence"]
        assert len(mine["matches"]) == len(form["matches"])
    assert "league_form_score_average" not in res.data
    assert "form_difference_home_minus_away" not in res.data
    notes = " ".join(res.notes)
    assert "never an automatic additional adjustment" in notes and "counted twice" in notes
    assert "can still support a Match Context adjustment" in notes  # not a blanket ban
    assert "Recent results are not Power" in notes and "Form Score" not in notes
    # offered to Lucy, pinned to the match in context, read-only
    reg = build_registry(store, resolve_context(store, D.MAIN))
    assert "recent_form" in reg.names
    assert reg.call("recent_form", {})["data"]["fixture_id"] == D.MAIN
    assert recent_form(store, 999999).status == "not_found"
    assert "recent_form" in LUCY.instructions and "Form Score" not in LUCY.instructions


# ------------------------------------------------------------------ C: This Week's Matches
def test_this_weeks_matches_lists_discussed_and_researched_once(env):
    _, store = env
    clock = ticking(lambda: D.NOW)
    svc = build_demo_service(store, clock)
    svc.judge.run_in_thread = False
    svc.research_start(D.OTHER, confirmed=True)  # researched, never discussed
    svc.desk._jobs[(demo_owner().user_id, D.OTHER)].thread.join(10)
    s, _ = svc.set_context(None, D.MAIN, seq=1)
    # the current match is listed only once it qualifies (no activity yet)
    assert [m["fixture_id"] for m in svc.week_matches()] == [D.OTHER]
    _, res = svc.send(None, "Who is the favourite?", bound=svc.binding())
    assert res.status != "refused"
    week = svc.week_matches()
    assert len(week) == len({m["fixture_id"] for m in week}) == 2  # no duplicates
    cur = next(m for m in week if m["fixture_id"] == D.MAIN)
    other = next(m for m in week if m["fixture_id"] == D.OTHER)
    assert cur["current"] and cur["talked"] and cur["researched_at"] is None
    assert not other["current"] and not other["talked"] and other["researched_at"] is not None
    t = _text(lucy_ui.recent_card(svc))
    assert "This Week's Matches" in t and "Current" in t
    assert "Researched" in t and "Conversation" in t
    # the current match is marked, not a button; the other one reopens its conversation
    ids = [x["props"]["id"] for x in _plain(lucy_ui.recent_card(svc))[1]["props"]["children"]
           if "id" in x["props"]]  # fmt: skip
    assert ids == [{"type": "lucy-resume", "f": D.OTHER}]
    # reading the list costs nothing
    led = list(svc.runtime.repo_for(svc._owner()[1]).ledger)
    svc.week_matches()
    lucy_ui.recent_card(svc)
    assert list(svc.runtime.repo_for(svc._owner()[1]).ledger) == led
    # researched AND discussed: still one row, carrying both tags
    svc.set_context(None, D.OTHER, seq=2)
    svc.send(None, "And this one?", bound=svc.binding())
    both = [m for m in svc.week_matches() if m["fixture_id"] == D.OTHER]
    assert len(both) == 1 and both[0]["talked"] and both[0]["researched_at"] is not None


def test_a_conversation_from_an_earlier_week_does_not_qualify(env):
    _, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    s = svc.open()
    s.thread(D.OTHER).add(Turn("owner", "Last week's question", D.NOW - timedelta(days=8)))
    assert svc.week_matches() == []  # an earlier week's turn is not this week's activity
    s.thread(D.OTHER).add(Turn("owner", "A new question", D.NOW))
    assert [m["fixture_id"] for m in svc.week_matches()] == [D.OTHER]  # qualifies anew


def test_research_from_a_previous_week_is_not_this_weeks(env):
    _, store = env
    svc = build_demo_service(store, ticking(lambda: D.NOW))
    svc.judge.run_in_thread = False
    svc.research_start(D.OTHER, confirmed=True)
    svc.desk._jobs[(demo_owner().user_id, D.OTHER)].thread.join(10)
    _, owner = svc._owner()
    assert D.OTHER in svc.desk.researched_since(owner, D.NOW - timedelta(days=1))
    assert svc.desk.researched_since(owner, D.NOW + timedelta(days=8)) == {}


# ------------------------------------------------------------------ F: safe Markdown
def test_markdown_renders_emphasis_and_lists_and_nothing_executes():
    out = _plain(render("**City** lead on *Power*.\n\n- one\n- **two**\n\n1. a\n2) b"))
    kinds = [b["type"] for b in out]
    assert kinds == ["P", "Ul", "Ol"]
    assert out[0]["props"]["children"][0]["type"] == "Strong"
    assert out[0]["props"]["children"][2]["type"] == "Em"
    evil = ("<script>alert(1)</script> <img src=x onerror=alert(1)> [x](javascript:alert(1)) "
            "# not a heading `code` | a | b |")  # fmt: skip
    blocks = _plain(render(evil))
    assert blocks == [{"props": {"children": [evil]}, "type": "P",
                       "namespace": "dash_html_components"}]  # fmt: skip
    flat = json.dumps(_plain(render("snake_case_name and 2*3*4 and a * b")))
    assert '"Em"' not in flat and '"Strong"' not in flat  # no false emphasis
    assert render("") == [] and render(None) == []
    # both views render Lucy's turns through the same bubble
    b = _plain(lucy_ui._bubble(Turn("lucy", "**Bold** reply", D.NOW), lucy_ui.DOCK))
    assert '"Strong"' in json.dumps(b)
    owner = _plain(lucy_ui._bubble(Turn("owner", "**typed**", D.NOW), lucy_ui.WORKSPACE))
    assert "**typed**" in json.dumps(owner)  # the owner's own text stays as typed


# ------------------------------------------------------------------ B: indicators
def test_indicators_distinguish_loading_thinking_and_research(env):
    from diski9.app.lucy_research_ui import research_card

    _, store = env
    assert "Thinking\u2026" in lucy_ui.SEND_JS and "checking the data" not in lucy_ui.SEND_JS
    chip = _text(lucy_ui.context_chip(resolve_context(store, D.MAIN)))
    assert "Loading match" in chip and "no AI charge" in chip
    svc = build_demo_service(store, ticking(lambda: D.NOW), research_delay_s=2.0)
    svc.research_start(D.OTHER, confirmed=True)
    t = _text(research_card(svc, resolve_context(store, D.OTHER)))
    assert "Analysing match" in t and "paid research" in t and "Running for" in t
    assert "%" not in t and "Stop research" in t


# ------------------------------------------------------------------ K: freshness rules
def test_odds_freshness_rules_are_distinct_by_design():
    from diski9.backend.services import editions
    from diski9.odds.consensus import ConsensusRules

    # Match Lab / Lucy display consensus: quotes seen within 24 h
    assert ConsensusRules().max_quote_age == timedelta(hours=24)
    # Weekly Challenge competitive editions: genuine observation within 6 h
    assert timedelta(hours=6) == editions.OBSERVATION_MAX_AGE
    assert timedelta(hours=24) == editions.PROVIDER_MAX_AGE


# ------------------------------------------------------------------ browser
STAGE2 = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = { errors: [] };
  const p = await (await b.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  p.on('pageerror', e => out.errors.push(e.message));
  const ctx = () => p.locator('.lucy-page .lucy-ctx').innerText();
  const week = () => p.locator('.lucy-page .lucy-recent, [id*="lucy-recent"]').first().innerText();
  const loaded = () => p.waitForFunction(() => document.body.dataset.lucyLoading !== '1', null, { timeout: 20000 });
  const pick = async (label) => { await p.locator('.lucy-pick').click();
                                  await p.getByRole('option', { name: label }).click(); };
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-chip');
  out.weekStart = await week();
  // J: the suggestion-chip click path; B: "Thinking..." while Lucy answers
  const chipText = await p.locator('.lucy-page .lucy-chip').first().innerText();
  await p.locator('.lucy-page .lucy-chip').first().click();
  await p.waitForSelector('.lucy-page .lucy-msg.typing');
  out.typing = await p.locator('.lucy-page .lucy-msg.typing').innerText();
  await p.waitForFunction(() => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length >= 1, null, { timeout: 20000 });
  out.chipSent = (await p.locator('.lucy-page .lucy-msg.owner').allInnerTexts()).includes(chipText);
  out.chipsAfter = await p.locator('.lucy-page .lucy-chip').count();
  await p.waitForFunction(() => /Conversation/.test(document.body.innerText), null, { timeout: 10000 });
  out.weekAfterTurn = await week();
  // C/F: the other match (Markdown reply) from This Week's Matches; rendered safely
  await p.locator('.lucy-resume', { hasText: 'Glenmoor v Carrow' }).click();
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Glenmoor'));
  await loaded();
  out.md = await p.evaluate(() => ({
    strong: document.querySelectorAll('.lucy-page .lucy-md strong').length,
    em: document.querySelectorAll('.lucy-page .lucy-md em').length,
    li: document.querySelectorAll('.lucy-page .lucy-md li').length,
    stars: document.querySelector('.lucy-page .lucy-transcript').innerText.includes('**'),
    scripts: document.querySelectorAll('.lucy-transcript script').length }));
  out.weekOther = await week();
  const pageMsgs = await p.evaluate(() => document.querySelectorAll('.lucy-page .lucy-msg').length);
  // the floating assistant (Match Lab) shows the same conversation, rendered the same way
  await p.goto(BASE + 'lab?fixture=' + OTHER + '&ctx=research');
  await p.waitForSelector('.lucy-fab', { state: 'visible' });
  await p.locator('.lucy-fab').first().click();
  await p.waitForSelector('.lucy-dock .lucy-transcript');
  await p.waitForFunction(() => document.querySelectorAll('.lucy-dock .lucy-md strong').length > 0, null, { timeout: 10000 });
  out.dock = await p.evaluate(() => ({
    strong: document.querySelectorAll('.lucy-dock .lucy-md strong').length,
    msgs: document.querySelectorAll('.lucy-dock .lucy-msg').length }));
  out.dock.page = pageMsgs;
  await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-resume');
  // back to the first match: its conversation is still there
  await p.locator('.lucy-resume', { hasText: 'Brookvale v Ashford' }).click();
  await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-ctx').innerText.includes('Brookvale'));
  await loaded();
  out.resumed = (await p.locator('.lucy-page .lucy-msg.owner').allInnerTexts()).includes(chipText);
  // D: an older match-loading response delivered after a newer one never stands
  let held = 0;
  await p.route(/_dash-update-component/, async (route) => {
    const body = route.request().postData() || '';
    if (!held && body.includes('"id":"lucy-ctx-req"') && body.includes('"f":' + OTHER) && !body.includes('"r":1')) {
      held = 1; const res = await route.fetch();
      await new Promise(r => setTimeout(r, 2500));
      return route.fulfill({ response: res });
    }
    return route.continue();
  });
  await pick(B); await p.waitForTimeout(250); await pick(A);
  await p.waitForTimeout(4500);  // the held (older) response has arrived by now
  await loaded();
  out.late = { held, ctx: await ctx(), loading: await p.evaluate(() => document.body.dataset.lucyLoading),
               pick: await p.locator('.lucy-pick').innerText() };
  await p.unroute(/_dash-update-component/);
  out.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_chips_week_list_markdown_and_late_responses(env):
    data, store = env
    from diski9.app import create_app

    svc = build_demo_service(store, lambda: D.NOW)
    s, _ = svc.set_context(None, D.MAIN, seq=1)
    md = "**Glenmoor** have the edge on *Tempo*.\n\n- first point\n- **second** point"
    s.thread(D.OTHER).add(Turn("owner", "Who is stronger?", D.NOW))
    s.thread(D.OTHER).add(Turn("lucy", md + "\n\n<script>window.pwned=1</script>", D.NOW))
    srv, base = _serve(create_app(data, lucy=svc))
    try:
        head = (f"const BASE = '{base}'; const OTHER = {D.OTHER}; "
                "const A = 'Brookvale v Ashford · Premier League'; "
                "const B = 'Glenmoor v Carrow · Premier League';")  # fmt: skip
        r = _node(STAGE2, head)
    finally:
        srv.shutdown()
    assert r["errors"] == []
    assert "this week's matches" in r["weekStart"].lower() and "Glenmoor" in r["weekStart"]
    assert "Current" not in r["weekStart"]  # the current match has no activity yet
    assert "Current" in r["weekAfterTurn"]  # ...and qualifies after its first exchange
    assert r["typing"].strip() == "Thinking…"
    assert r["chipSent"] and r["chipsAfter"] == 0  # the chip sent its text; chips then go
    assert "Conversation" in r["weekAfterTurn"] and "Brookvale v Ashford" in r["weekAfterTurn"]
    assert r["md"]["strong"] >= 2 and r["md"]["em"] >= 1 and r["md"]["li"] == 2
    assert not r["md"]["stars"] and r["md"]["scripts"] == 0
    assert r["dock"]["strong"] == r["md"]["strong"] and r["dock"]["msgs"] == r["dock"]["page"]
    assert "Brookvale v Ashford" in r["weekOther"]  # the first match stays listed
    assert r["resumed"]
    late = r["late"]
    assert late["held"] == 1, late  # the older response really was delivered late
    assert "Brookvale v Ashford" in late["ctx"] and "Brookvale" in late["pick"], late
    assert late["loading"] == "0", late
    assert r["overflow"] <= 0
