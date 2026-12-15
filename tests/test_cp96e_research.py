"""CP9.6-E: Analyse Match, research findings, revisions and agreement (offline, scripted).

The demonstration research transport (``lucy.demo_research.DemoResearchClient``) answers
the production ``investigate`` workflow offline, so these tests exercise the real
reservation, worker, validation, sealing, settlement, reuse, summary, revision and
judgement code. No provider, API-Football request, refresh or Your View write.
"""

from __future__ import annotations

import ast
import dataclasses
import json
import pathlib
import time
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.app import create_app, lucy_ui
from diski9.app.data import ScreenerData
from diski9.app.lucy_reference import reference
from diski9.app.lucy_research_ui import findings, research_card
from diski9.backend.auth.permissions import GUEST
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy.context import resolve_context
from diski9.lucy.demo import build_demo_service, demo_owner, demo_runtime
from diski9.lucy.demo_research import DemoResearchClient, demo_output
from diski9.lucy.registry import build_registry
from diski9.lucy.research import ResearchDesk
from diski9.lucy.service import LucyRefused
from diski9.match_research import calculation, projection, scenario
from diski9.match_research.lifecycle import LifecycleError
from diski9.research_eval.builders import auto_findings
from diski9.research_service.settings import TrustedOwner
from diski9.screener import goal_model

from . import demo_store as D
from .test_app import _find, _text

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "diski9"


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_e") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def owner():
    return TrustedOwner(demo_owner(D.NOW).user_id, established_by="server_session")


def desk(store, **kw):
    rt = demo_runtime(store, lambda: D.NOW, **kw)
    return ResearchDesk(rt, run_in_thread=False), rt


def ledger(rt, op="research"):
    """Research reservations are the run rows (reserved under the ledger lock); the
    ledger holds their settlements."""
    repo = rt.repo_for(owner())
    runs = [r for f in (D.MAIN, D.OTHER) for r in repo.runs_for_fixture(owner().user_id,
                                                                        "lucy", f)]  # fmt: skip
    return ["reservation"] * len(runs) + [
        r["units"]["kind"] for r in repo.ledger if r["operation"] == op
    ]


def research_once(d, fid=D.MAIN):
    assert d.start(owner(), fid, confirmed=True) == "started"
    pr = d.progress(owner(), fid)
    assert pr["status"] == "completed", pr
    return pr["run_id"]


# ------------------------------------------------------------ the workflow
def test_explicit_confirmation_and_one_settled_reservation(env):
    _, store = env
    d, rt = desk(store)
    assert d.start(owner(), D.MAIN, confirmed=False) == "not_confirmed"
    assert ledger(rt) == []  # nothing reserved, nothing sent
    run_id = research_once(d)
    assert ledger(rt) == ["reservation", "settlement"]  # exactly one each
    run = rt.repo_for(owner()).get(run_id)
    assert run.sealed and run.outcome.kind == "proposal_accepted"
    assert d.start(owner(), D.MAIN, confirmed=True, remaining_usd=Decimal("0.10")) == (
        "insufficient_allowance"
    )
    assert ledger(rt) == ["reservation", "settlement"]  # refused before any reservation


def test_reuse_first_offers_the_existing_research(env):
    _, store = env
    d, _ = desk(store)
    assert d.overview(owner(), D.MAIN)["reuse"] is None
    run_id = research_once(d)
    ov = d.overview(owner(), D.MAIN)
    cand = ov["reuse"]
    assert cand["run_id"] == run_id and cand["option_only"] and cand["fresh_research_available"]
    assert ov["latest_run_id"] == run_id and ov["latest_accepted"]


def test_progress_and_cancellation(env):
    _, store = env
    rt = demo_runtime(store, lambda: D.NOW, research_delay_s=1.5)
    d = ResearchDesk(rt)
    assert d.start(owner(), D.OTHER, confirmed=True) == "started"
    assert d.start(owner(), D.OTHER, confirmed=True) == "already_running"
    repo = rt.repo_for(owner())
    deadline = time.time() + 5  # wait until the run is reserved and the call is under way
    while repo.running_for(owner().user_id, "lucy", D.OTHER) is None and time.time() < deadline:
        time.sleep(0.02)
    pr = d.progress(owner(), D.OTHER)
    assert pr["status"] == "running" and "stage" not in pr  # plain indicator (CP9.6-F E)
    assert pr["elapsed_s"] >= 0
    assert d.cancel(owner(), D.OTHER)
    deadline = time.time() + 10
    while d.progress(owner(), D.OTHER)["status"] == "running" and time.time() < deadline:
        time.sleep(0.05)
    assert d.progress(owner(), D.OTHER)["status"] in ("cancelled", "completed")
    kinds = ledger(rt)
    assert kinds.count("reservation") == 1 and kinds.count("settlement") == 1


def test_rejected_research_is_never_shown_as_findings(env, monkeypatch):
    _, store = env
    import diski9.lucy.demo_research as dr

    def bad(mv):
        raw, urls = demo_output(mv)
        raw["categories"][1]["home"] = 5.0  # an out-of-range adjustment
        return raw, urls

    monkeypatch.setattr(dr, "demo_output", bad)
    d, _ = desk(store)
    d.start(owner(), D.MAIN, confirmed=True)
    assert d.progress(owner(), D.MAIN)["status"] in ("rejected", "failed")
    assert d.overview(owner(), D.MAIN)["reuse"] is None


# ------------------------------------------------------------- the findings
def test_findings_view_uses_the_sealed_summary_and_the_goal_model(env):
    _, store = env
    d, rt = desk(store)
    run_id = research_once(d)
    v = d.view(owner(), run_id)
    assert v["available"] and v["source"] == "original" and v["state"] == "A"
    assert "first-choice striker" in v["summary"]
    (f,) = v["factors"]
    assert f["area"] == "Squad & Availability" and f["side"] == "home" and f["value"] == "-0.15"
    assert f["evidence"][0]["url"].endswith(".example/news/team-news")
    run = rt.repo_for(owner()).get(run_id)
    base = run.context.baseline.estimated_goals
    assert v["finals"]["home"]["final"] == f"{base['home'] - Decimal('0.15'):.2f}"
    expect = goal_model.markets(float(base["home"]) - 0.15, float(base["away"]))
    assert v["probabilities"]["research"] == pytest.approx(expect)
    assert set(v["nothing_material"]) == {"Match Context", "Fitness & Scheduling",
                                          "Tactics & Management",
                                          "Match Conditions & Motivation"}  # fmt: skip


def test_state_c_findings_stay_in_words(env):
    data, store = env
    app = create_app(data, lucy=build_demo_service(store, lambda: D.NOW))
    c = dataclasses.replace(resolve_context(store, D.MAIN), state="C")
    view = {"available": True, "run_id": "r", "state": "C", "summary": "Words only.",
            "uncertainty": None, "nothing_material": [], "sealed_at": D.NOW,
            "source": "original", "seq": None, "revisions": [], "agreed": False,
            "factors": [{"area": "Squad & Availability", "side": "home", "value": None,
                         "direction": "down", "mechanism": "a key player's availability",
                         "rationale": "", "evidence": []}]}  # fmt: skip
    svc = app.server.config["DISKI9_LUCY"]
    with app.server.test_request_context("/lucy"):
        svc.research_view = lambda fid: view
        t = _text(findings(svc, c))
    assert (
        "Brookvale Squad & Availability:" in t
        and "works against Brookvale" in t
        and "words rather than numbers" in t
    )
    # no numbers in words-only research; the saved-research date (CP9.6 Stage 1) is a
    # completion time, not an estimate, so it is left out of the check
    from diski9.app.lucy_research_ui import saved_line

    words = t.replace(saved_line(view.get("sealed_at")), "")
    assert "Impact" not in t and not any(ch.isdigit() for ch in words.split("sealed")[0])


# ----------------------------------------------------- revisions and agreement
def _revision_raw(rt, run_id, value):
    run = rt.repo_for(owner()).get(run_id)
    raw, _ = demo_output(projection.model_view(run.research_input))
    for c in raw["categories"]:
        if c["key"] == "squad":
            c["home"] = value
            c["effects"][0]["value"] = value
    raw["structured_findings"] = auto_findings(raw)
    return raw


def test_legacy_conversation_revision_is_pending_and_decline_only(env):
    """Option B (D-4): a revision Lucy proposed in conversation (the retired path) is
    superseded by her current assessment - it can only be declined, enforced by the
    server; ownership and decide-once are unchanged."""
    from diski9.lucy.research import RevisionSuperseded

    _, store = env
    d, rt = desk(store)
    run_id = research_once(d)
    seq = d.propose_revision(owner(), run_id, _revision_raw(rt, run_id, -0.05),
                             reason="The replacement scores at a similar rate.",
                             at=D.NOW + timedelta(minutes=5))  # fmt: skip
    v = d.view(owner(), run_id)
    assert v["source"] == "original" and v["revisions"][0]["decision"] is None
    assert v["finals"]["home"]["categories"] == "-0.15"  # pending: not in the current view
    with pytest.raises(LifecycleError):  # someone else can never decide it
        d.decide(TrustedOwner("00000000-0000-4000-8000-000000000bad"), run_id, seq, "approved")
    with pytest.raises(RevisionSuperseded):  # approval refused by the server
        d.decide(owner(), run_id, seq, "approved")
    v = d.view(owner(), run_id)
    assert v["source"] == "original" and v["finals"]["home"]["categories"] == "-0.15"
    assert d.decide(owner(), run_id, seq, "declined") == "declined"
    assert d.view(owner(), run_id)["revisions"][0]["decision"] == "declined"
    with pytest.raises(LifecycleError):  # decided once
        d.decide(owner(), run_id, seq, "declined")


def test_only_the_owner_can_record_agreement(env):
    """CP9.6-F: agreement is an owner-only round in the accepted collaboration service;
    Lucy's actor can never record it."""
    _, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(demo_owner().user_id, D.MAIN)].thread.join(10)
    run_id = svc.research_view(D.MAIN)["run_id"]
    assert not svc.research_view(D.MAIN)["agreed"]
    svc.research_agree(run_id)
    assert svc.research_view(D.MAIN)["agreed"]
    rt = svc.runtime
    run = rt.repo_for(owner()).get(run_id)
    th = scenario.open_thread(run, [])
    snap = scenario.current_snapshot(th)["snapshot_hash"]
    with pytest.raises(scenario.JudgementRejected):  # Lucy can never record agreement
        scenario.append(th, run, [], kind="agreement", actor="assistant",
                        content={"kind": "agreement", "snapshot_hash": snap,
                                 "conditional": False, "condition_ids": []})  # fmt: skip


# ------------------------------------------------------------- the interface
def test_card_states_confirmation_and_reuse(env):
    data, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        _, c = svc.set_context(None, D.MAIN)
        t = _text(research_card(svc, c))
        assert "Analyse Match" in t and "five areas" in t
        t = _text(research_card(svc, c, mode="confirm"))
        # CP9.6 Stage 1: the confirmation names the match being authorised
        assert "Start a new investigation of Brookvale v Ashford?" in t and "US$0.78" in t
        assert svc.research_start(D.MAIN, confirmed=True) == "started"
        svc.desk._jobs[(demo_owner().user_id, D.MAIN)].thread.join(10)
        t = _text(research_card(svc, c))
        # CP9.6 Stage 1: stored research is labelled as saved and free to view
        assert "Saved research · Completed" in t and "Run fresh research" in t
        assert "does not use your AI allowance" in t
        f = _text(findings(svc, c))
        assert "Lucy's research" in f and "Original research" in f
        # CP9.6 Stage 3: no agreement action without a discussed view; the conversation is
        # where the owner challenges or discusses (the Discuss form and chip are gone)
        assert "Not applied to Your View" in f and "I agree" not in f
        assert "Continue the conversation with her in the chat." in f
        # CP9.6 Stage 2 (A): one recommendation card; the numbers live in the Match Reference
        assert "Discuss further" not in f and "Lucy's recommendation" in f and "Impact" not in f
        assert "What changed" not in f and "Supporting evidence" in f
        ref = _text(reference(data, D.MAIN, research=svc.research_view(D.MAIN)))
        assert "Lucy's research (original research)" in ref
        assert "her current analytical position" in ref and "a proposal only" not in ref


def test_guests_and_other_accounts_are_refused(env):
    data, store = env
    guest = build_demo_service(store, lambda: D.NOW, principal=lambda: GUEST)
    with pytest.raises(LucyRefused):
        guest.research_overview(D.MAIN)
    with pytest.raises(LucyRefused):
        guest.research_start(D.MAIN, confirmed=True)
    d, _ = desk(store)
    run_id = research_once(d)
    with pytest.raises(LifecycleError):
        d.view(TrustedOwner("00000000-0000-4000-8000-000000000bad"), run_id)


# ------------------------------------------------------ conversation and tools
def test_research_tool_is_pinned_and_follows_the_state(env):
    _, store = env
    ctx = resolve_context(store, D.MAIN)
    seen = []
    view = {"available": True, "summary": "S", "factors": [
        {"area": "Squad & Availability", "side": "home", "mechanism": "m", "direction": "down",
         "value": "-0.15", "evidence": []}], "finals": {"home": {"baseline": "1.51",
         "final": "1.36"}, "away": {"baseline": "1.38", "final": "1.38"}}, "revisions": []}  # fmt: skip
    reg = build_registry(store, ctx, research=lambda fid: seen.append(fid) or view)
    out = reg.call("research_findings", {})
    assert seen == [D.MAIN] and out["factors"][0]["value"] == "-0.15"
    assert out["estimated_goals"]["home"] == {"before": "1.51", "after": "1.36"}
    c_state = build_registry(store, dataclasses.replace(ctx, state="C"), research=lambda f: view)
    out = c_state.call("research_findings", {})
    assert "value" not in out["factors"][0] and "estimated_goals" not in out
    assert "research_findings" not in build_registry(store, None, research=lambda f: view).names
    assert reg.call("research_findings", {"fixture_id": D.OTHER})["status"] == "refused"


def test_owner_tools_are_offered_only_when_supplied_and_pinned(env):
    _, store = env
    ctx = resolve_context(store, D.MAIN)
    calls = []

    class Tools:  # stands in for owner_tools.OwnerTools (PostgreSQL-tested separately)
        def __getattr__(self, name):
            def call(*args):
                calls.append((name, args))
                from diski9.football_tools import envelope as env

                return env.ToolResult(status="ok", data={"tool": name})

            return call

    assert "my_selections" not in build_registry(store, ctx).names
    reg = build_registry(store, ctx, owner_tools=Tools())
    assert {"challenge_overview", "my_selections", "my_portfolio_review",
            "my_your_view"} <= set(reg.names)  # fmt: skip
    reg.call("my_your_view", {"view_context": "live"})
    assert calls[-1] == ("my_your_view", (D.MAIN, "live"))  # pinned to the match in context
    assert reg.call("my_your_view", {"view_context": "live", "fixture_id": 1})["status"] == (
        "refused"
    )


def test_demo_conversation_discusses_research(env):
    _, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, "What did your research find?")
    assert "haven't researched this match yet" in res.reply and "confirm" in res.reply
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(demo_owner().user_id, D.MAIN)].thread.join(10)
    _, res = svc.send(s.session_id, "What did your research find?")
    assert "first-choice striker" in res.reply and "your research" in res.checked


# ------------------------------------------------------------- boundaries
def test_no_your_view_selection_or_portfolio_writes():
    """The Lucy package and the research interface import no writer of Your View,
    drafts, selections, entries or portfolios."""
    forbidden = ("your_view", "drafts", "submissions", "portfolios", "adoption", "persist")
    files = [*(SRC / "lucy").glob("*.py"), SRC / "app" / "lucy_research_ui.py",
             SRC / "app" / "lucy_reference.py"]  # fmt: skip
    for path in files:
        tree = ast.parse(path.read_text())
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(f in m for m in mods for f in forbidden), (path.name, mods)


def test_demo_research_transport_is_offline_and_never_production(env, monkeypatch):
    from diski9.research_service.authorisation import offline_provider

    _, store = env
    rt = demo_runtime(store, lambda: D.NOW)
    assert offline_provider(rt.provider) and isinstance(rt.provider.client, DemoResearchClient)
    monkeypatch.setenv("DISKI9_ENV", "production")
    with pytest.raises(RuntimeError):
        build_demo_service(store, lambda: D.NOW)


def test_page_wires_the_research_panel(env):
    data, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        svc.set_context(None, D.MAIN)
        page = lucy_ui.page()
        ids = [c.id for c in _find(page, lambda c: isinstance(getattr(c, "id", None), dict))]
        kinds = {i.get("type") for i in ids}
        assert {"lucy-research", "lucy-findings", "lucy-r-poll", "lucy-ref",
                "lucy-r-analyse"} <= kinds  # fmt: skip
    _ = json, calculation  # imported for parity references in this module


# ---------------------------------------------------------------- browser
BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of WIDTHS) {
    const p = await (await b.newContext({ viewport: { width: w, height: 900 } })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(w + ': ' + m.text()); });
    const r = {};
    const shot = async (name, full = false) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/lucy_${name}_${w}.png`, fullPage: full }); };
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-pick').click();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.waitForSelector('.lucy-research .lucy-analyse:not([disabled])');
    await p.locator('.lucy-research .lucy-analyse').click();
    await p.waitForSelector('.lucy-r-confirm');
    r.confirm = await p.locator('.lucy-r-confirm').innerText();
    await p.locator('.lucy-r-confirm').scrollIntoViewIfNeeded();
    await shot('research_confirm');
    await p.locator('.lucy-r-confirm button', { hasText: 'Start research' }).click();
    await p.waitForSelector('.lucy-r-progress', { timeout: 8000 });
    r.progress = await p.locator('.lucy-research').innerText();
    await shot('research_running');
    await p.waitForSelector('.lucy-findings .lucy-f-summary', { timeout: 30000 });
    await p.waitForTimeout(400);
    r.card = await p.locator('.lucy-research').innerText();
    r.findings = await p.locator('.lucy-findings').innerText();
    r.reference = await p.locator('.lucy-ref').innerText();
    await p.locator('.lucy-findings').scrollIntoViewIfNeeded();
    await shot('research_findings', true);
    r.continue = await p.locator('.lucy-findings .lucy-continue').innerText();
    r.discussButtons = await p.locator('.lucy-findings button', { hasText: /Discuss|I agree/ }).count();
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_analyse_match_journey(env):
    import os

    from .test_cp96d_lucy_ui import _node, _serve

    data, store = env
    shots = os.environ.get("DISKI9_SHOTS", "")
    widths = {}
    for w in (390, 768, 1280):
        svc = build_demo_service(store, lambda: D.NOW, delay_s=0.3, research_delay_s=1.2)
        srv, base = _serve(create_app(data, lucy=svc))
        try:
            out = _node(BROWSER, f"const BASE = '{base}'; const WIDTHS = [{w}]; "
                                 f"const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
        finally:
            srv.shutdown()
        assert out["errors"] == [], out["errors"]
        widths.update(out["widths"])
    for w, r in widths.items():
        assert "Start a new investigation of" in r["confirm"] and "US$0.78" in r["confirm"], w
        assert "Analysing match" in r["progress"], (w, r["progress"])
        assert "Run fresh research" in r["card"], (w, r["card"])
        f = r["findings"]
        assert "first-choice striker" in f and "Original research" in f, (w, f)
        assert (
            "Not applied to Your View" in f and "Brookvale Squad & Availability: \u22120.15 xG" in f
        ), w
        assert "Lucy's assessment (original research)" in r["reference"], w
        assert "Continue the conversation with her in the chat." in r["continue"], w
        assert r["discussButtons"] == 0, w  # Stage 3: no Discuss form, chip or bare agree
        assert r["overflow"] <= 0, (w, r["overflow"])
