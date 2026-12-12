"""CP9.6-F: structured collaborative judgement in the Lucy workspace (offline, scripted).

The owner's challenge is a recorded argument; Lucy's answer is one paid, tool-free
assessment through ``collab_assess.assess_once`` (scripted offline transport under the
production adapter), validated by the accepted F3 rules inside the accepted collaboration
service. Research-backed reassessments are offered as formal revisions (validated like
research) that only the owner can approve; owner-observation changes stay in the
discussion. No Your View, selection or portfolio writes.
"""

from __future__ import annotations

import ast
import pathlib
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.app import create_app
from diski9.app.data import ScreenerData
from diski9.app.lucy_research_ui import findings
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy.collaboration import JudgementDesk, assessment_reserved_usd
from diski9.lucy.context import resolve_context
from diski9.lucy.demo import build_demo_service, demo_owner, ticking
from diski9.lucy.demo_research import DemoAssessmentClient
from diski9.lucy.registry import build_registry
from diski9.research_providers.openai_responses import ASSESSMENT, OpenAIResponsesProvider
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D
from .test_app import _text

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "diski9"
TARGET = {"category": "squad", "side": "home", "event_key": "event-e1"}


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_f") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def owner():
    return TrustedOwner(demo_owner(D.NOW).user_id, established_by="server_session")


def researched(store, fid=D.MAIN):
    clock = ticking(lambda: D.NOW)
    svc = build_demo_service(store, clock)
    svc.judge.run_in_thread = False
    svc.research_start(fid, confirmed=True)
    svc.desk._jobs[(demo_owner().user_id, fid)].thread.join(10)
    return svc, svc.research_view(fid)["run_id"]


def lookups(svc):
    repo = svc.runtime.repo_for(owner())
    return [r["units"]["kind"] for r in repo.ledger if r["operation"] == "lookup"]


def test_challenge_needs_confirmation_and_one_settled_reservation(env):
    _, store = env
    svc, run_id = researched(store)
    assert svc.research_challenge(run_id, "x", target=TARGET, confirmed=False) == "not_confirmed"
    assert svc.research_challenge(run_id, "  ", target=TARGET, confirmed=True) == "empty"
    assert lookups(svc) == []  # nothing reserved or sent
    assert svc.research_challenge(run_id, "His replacement rarely gets into the box.",
                                  target=TARGET, confirmed=True) == "started"  # fmt: skip
    assert svc.research_challenge_status(run_id)["outcome"] == "assessed"
    assert lookups(svc) == ["reservation", "settlement"]  # exactly one paid check
    assert assessment_reserved_usd() == Decimal("0.085000")


def test_research_backed_reassessment_becomes_a_pending_revision(env):
    _, store = env
    svc, run_id = researched(store)
    svc.research_challenge(run_id, "You've underplayed it: his replacement has scored once "
                           "all season.", target=TARGET, confirmed=True)  # fmt: skip
    v = svc.research_view(D.MAIN)
    d = v["discussion"]
    assert [r["who"] for r in d["rounds"]] == ["owner", "lucy"]
    assert d["rounds"][1]["outcome"] == "Agrees" and "-0.25" in d["rounds"][1]["rationale"]
    assert d["active"][0]["relation"] == "overrides_research_effect"
    assert d["finals"]["home"] == "1.26"  # 1.51 - 0.25
    rev = v["revisions"][0]
    assert rev["decision"] is None and rev["proposed_by"] == "assistant"
    assert v["source"] == "original"  # pending: Lucy's research view unchanged
    assert v["finals"]["home"]["final"] == "1.36"
    svc.research_decide(run_id, rev["seq"], "approved")  # the owner's explicit approval
    v = svc.research_view(D.MAIN)
    assert v["source"] == "revision" and v["finals"]["home"]["final"] == "1.26"
    assert v["discussion"] is None  # the old thread is anchored to superseded research
    sealed = svc.runtime.repo_for(owner()).get(run_id)
    assert sealed.record["proposal"]["categories"][1]["home"] == "-0.15"  # never rewritten


def test_observation_based_change_stays_in_the_discussion(env):
    _, store = env
    svc, run_id = researched(store)
    svc.research_challenge(run_id, "I watched their warm-up and the striker looked sharp "
                           "otherwise.", target=TARGET, confirmed=True)  # fmt: skip
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == []  # not research evidence: no formal revision
    d = v["discussion"]
    assert d["active"][0]["relation"] == "adds_to_research" and d["finals"]["home"] == "1.31"
    assert not v["agreed"]
    svc.research_agree(run_id)  # agreement with the discussed view: a separate action
    assert svc.research_view(D.MAIN)["agreed"]


def test_invalid_assessment_changes_nothing(env, monkeypatch):
    _, store = env
    svc, run_id = researched(store)
    import diski9.lucy.demo_research as dr

    real = dr.demo_assessment

    def inconsistent(payload):
        a = real(payload)
        a["outcome"] = "partial_agreement"  # partial agreement that challenges nothing
        return a

    monkeypatch.setattr(dr, "demo_assessment", inconsistent)
    svc.research_challenge(run_id, "His replacement rarely gets into the box.", target=TARGET,
                           confirmed=True)  # fmt: skip
    assert svc.research_challenge_status(run_id)["outcome"] == "rejected"
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == [] and not (v["discussion"] or {}).get("active")
    assert lookups(svc) == ["reservation", "settlement"]  # still settled once


def test_assessment_refused_when_the_allowance_cannot_cover_it(env):
    _, store = env
    svc, run_id = researched(store)
    res = svc.judge.challenge(svc.principal(), owner(), run_id, "A point.", target=TARGET,
                              confirmed=True, remaining_usd=Decimal("0.01"))  # fmt: skip
    assert res == "insufficient_allowance" and lookups(svc) == []


def test_lucy_cannot_argue_agree_or_approve(env):
    """Lucy's handle may only assess; the conversation registry has no writer at all."""
    from diski9.backend.services.collaboration import AssistantCollaboration

    assert not any(hasattr(AssistantCollaboration, m) for m in
                   ("argue", "agree", "withdraw_agreement", "open_thread"))  # fmt: skip
    _, store = env
    reg = build_registry(store, resolve_context(store, D.MAIN), research=lambda f: None)
    for name in reg.names:
        assert not any(w in name for w in ("agree", "approve", "revision", "argue", "assess",
                                           "write", "apply"))  # fmt: skip


def test_discussion_ui_confirmation_and_implications(env):
    data, store = env
    svc, run_id = researched(store)
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        _, c = svc.set_context(None, D.MAIN)
        t = _text(findings(svc, c))
        assert "Discuss with Lucy" in t and "Ask Lucy to reassess" in t
        t = _text(findings(svc, c, confirm={"text": "A point", "target": "general"}))
        assert "separate check by Lucy" in t and "US$0.09" in t
        svc.research_challenge(run_id, "His replacement rarely gets into the box.",
                               target=TARGET, confirmed=True)  # fmt: skip
        t = _text(findings(svc, c))
        assert "What the discussion changes" in t and "After discussion" in t
        assert "becomes part of Lucy's research only through a revision you approve" in t


def test_no_your_view_or_portfolio_writer_in_collaboration():
    path = SRC / "lucy" / "collaboration.py"
    tree = ast.parse(path.read_text())
    mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any(f in m for m in mods for f in ("your_view", "drafts", "submissions",
                                                  "portfolios", "adoption", "persist"))  # fmt: skip


def test_assessment_transport_is_offline(env):
    from diski9.research_service.authorisation import offline_provider

    _, store = env
    svc, _ = researched(store)
    assert offline_provider(svc.judge.provider)
    assert isinstance(svc.judge.provider.client, DemoAssessmentClient)
    assert isinstance(svc.judge, JudgementDesk)
    _ = (timedelta, OpenAIResponsesProvider, ASSESSMENT)


# ------------------------------------------- one research anchor everywhere (F-C/E)
def _surfaces(svc, store, data):
    from diski9.app.lucy_reference import reference

    v = svc.research_view(D.MAIN)
    c = resolve_context(store, D.MAIN)
    panel = _text(findings(svc, c))
    ref = _text(reference(data, D.MAIN, research=v))
    tool = build_registry(store, c, research=lambda f: svc.research_view(f)).call(
        "research_findings", {}
    )
    return v, panel, ref, tool


def test_one_anchor_across_findings_reference_and_conversation(env):
    data, store = env
    svc, run_id = researched(store)
    v, panel, ref, tool = _surfaces(svc, store, data)
    assert v["anchor"] == {"run_id": run_id, "kind": "original", "seq": None,
                           "at": v["anchor"]["at"]}  # fmt: skip
    assert "Original research" in panel and "Lucy's research (original research)" in ref
    assert tool["based_on"]["research"] == "Original research"
    assert tool["based_on"]["run"] == run_id
    assert tool["estimated_goals"]["home"]["after"] == "1.36"
    assert set(tool["probabilities_1x2"]) == {"baseline", "research"}
    assert tool["factors"][0]["why"] and tool["factors"][0]["evidence"][0]["publisher"]

    svc.research_challenge(run_id, "You've underplayed it: his replacement has scored once "
                           "all season.", target=TARGET, confirmed=True)  # fmt: skip
    _, _, _, tool = _surfaces(svc, store, data)
    assert tool["discussion"]["changes_in_discussion"][0]["relation"]  # discussion is shown
    assert tool["based_on"]["research"] == "Original research"  # pending: anchor unchanged
    assert tool["what_could_change_it"]["pending_revisions"]
    svc.research_decide(run_id, svc.research_view(D.MAIN)["revisions"][0]["seq"], "approved")

    v, panel, ref, tool = _surfaces(svc, store, data)
    assert v["anchor"]["kind"] == "revision" and v["anchor"]["seq"] == 1
    assert "Approved revision 1" in panel
    assert "Lucy's research (approved revision 1)" in ref
    assert tool["based_on"] == {**tool["based_on"], "research": "Approved revision 1",
                                "revision": 1, "run": run_id}  # fmt: skip
    assert tool["estimated_goals"]["home"]["after"] == "1.26"  # the same numbers everywhere
    # Stage 2 (A): the numbers appear once, in the Match Reference (no Impact duplicate)
    assert "1.26" in ref and "1.26" not in panel
    assert "discussion" not in tool  # the earlier discussion rested on superseded research


def test_research_age_is_not_evidence_freshness(env):
    data, store = env
    svc, _ = researched(store)
    v = svc.research_view(D.MAIN)
    assert v["evidence_newest_at"] is not None and v["evidence_newest_at"] < v["sealed_at"]
    panel = _text(findings(svc, resolve_context(store, D.MAIN)))
    assert "researched just now" in panel or "researched 0 min" in panel
    assert "newest evidence published" in panel


def test_running_research_shows_a_plain_indicator(env):
    from diski9.app.lucy_research_ui import research_card

    _, store = env
    svc = build_demo_service(store, ticking(lambda: D.NOW), research_delay_s=2.0)
    svc.research_start(D.OTHER, confirmed=True)
    try:
        t = _text(research_card(svc, resolve_context(store, D.OTHER)))
        assert "Analysing match" in t and "Running for 0:0" in t
        assert "paid research" in t and "%" not in t  # honest: no percentage
        assert "Stop research" in t
        for words in ("Searching for team news", "Checking sources", "Writing up"):
            assert words not in t  # never implies particular areas were checked
    finally:
        svc.research_cancel(D.OTHER)


def test_disagreement_in_chat_points_to_the_formal_reassessment(env):
    _, store = env
    svc, run_id = researched(store)
    s, _ = svc.set_context(None, D.MAIN)
    s, result = svc.send(s.session_id, "I disagree, you've underplayed the injury.")
    reply = s.thread(D.MAIN).turns[-1].text
    assert "Discuss with Lucy" in reply and "approve or" in reply
    assert "original research" in reply.lower()
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == [] and v["discussion"] is None  # chat changed nothing
    repo = svc.runtime.repo_for(owner())
    activities = [r["units"].get("activity") for r in repo.ledger
                  if r["operation"] == "lookup" and r["units"]["kind"] == "reservation"]  # fmt: skip
    assert activities == ["conversation"]  # the chat turn only: no assessment from chat


# ---------------------------------------------------------------- browser
DISCUSS_BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of WIDTHS) {
    const p = await (await b.newContext({ viewport: { width: w, height: 900 } })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(w + ': ' + m.text()); });
    const r = {};
    const shot = async (name) => { if (SHOTS) { await p.locator('.lucy-j').scrollIntoViewIfNeeded(); await p.screenshot({ path: `${SHOTS}/lucy_discuss_${name}_${w}.png` }); } };
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-pick').click();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.locator('.lucy-research .lucy-analyse').click();
    await p.locator('.lucy-r-confirm button', { hasText: 'Start research' }).click();
    await p.waitForSelector('.lucy-findings .lucy-j', { timeout: 30000 });
    await p.locator('.lucy-j textarea').fill("You've underplayed it: his replacement has scored once all season.");
    await p.locator('.lucy-j button', { hasText: 'Ask Lucy to reassess' }).click();
    await p.waitForSelector('.lucy-j .lucy-r-confirm');
    r.confirm = await p.locator('.lucy-j').innerText();
    await shot('confirm');
    await p.locator('.lucy-j button.lucy-r-go').click();
    try { await p.waitForSelector('.lucy-j .lucy-j-lucy', { timeout: 20000 }); }
    catch (e) { out.errors.push(w + ' discussion: ' + (await p.locator('.lucy-findings').innerText()).slice(-600)); }
    await p.waitForTimeout(300);
    r.after = await p.locator('.lucy-findings').innerText();
    await shot('assessed');
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_discussion_journey(env):
    import json
    import os

    from .test_cp96d_lucy_ui import _node, _serve

    data, store = env
    shots = os.environ.get("DISKI9_SHOTS", "")
    widths = {}
    for w in (390, 768, 1280):
        svc = build_demo_service(store, ticking(lambda: D.NOW), delay_s=0.2,
                                 research_delay_s=0.8)  # fmt: skip
        srv, base = _serve(create_app(data, lucy=svc))
        try:
            out = _node(DISCUSS_BROWSER, f"const BASE = '{base}'; const WIDTHS = [{w}]; "
                                         f"const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
        finally:
            srv.shutdown()
        assert out["errors"] == [], out["errors"]
        widths.update(out["widths"])
    for w, r in widths.items():
        assert "US$0.09" in r["confirm"], (w, r["confirm"])
        assert "Agrees" in r["after"] and "Your point" in r["after"], (w, r["after"])
        assert "waiting" in r["after"].lower() or "approve" in r["after"].lower(), w
        assert r["overflow"] <= 0, w
