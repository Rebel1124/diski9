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
