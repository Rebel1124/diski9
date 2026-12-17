"""CP9.6-F (G): financial and privacy verification for the whole Lucy journey, offline.

One owner journey - a conversation turn, an investigation, a paid discussion check - on
the existing reservation and settlement paths: every reservation is settled once,
charges never exceed what was reserved, the allowance is checked before anything is
dispatched, and the approved US$20 application ceiling stays the only authority (the
US$25 OpenAI project limit is an external backstop above it). Privacy: no transcript,
history or research text in logs; no audio anywhere; Jenkins never sees Lucy's history.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import logging
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy.demo import build_demo_service, demo_owner, ticking
from diski9.lucy.history import InMemoryConversationStore
from diski9.match_research.budget import (
    APPLICATION_CEILING_USD,
    CeilingNotAuthorised,
    require_authorised_ceiling,
)
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D

TARGET = {"category": "squad", "side": "home", "event_key": "event-e1"}


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_fin") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def owner():
    return TrustedOwner(demo_owner(D.NOW).user_id, established_by="server_session")


def journey(store, *, ceiling=None):
    clock = ticking(lambda: D.NOW)
    svc = build_demo_service(store, clock, history=InMemoryConversationStore(clock))
    if ceiling is not None:
        set_ceiling(svc, Decimal(ceiling))
    svc.judge.run_in_thread = False
    return svc


def set_ceiling(svc, value):
    """A lower monthly ceiling for the test (the runtime is shared by desk and judge)."""
    cfg = dataclasses.replace(svc.runtime.config, monthly_ceiling_usd=value)
    object.__setattr__(svc.runtime, "config", cfg)


def ledger(svc):
    return svc.runtime.repo_for(owner()).ledger


def test_the_ceiling_authority_is_unchanged():
    # P9-CP98-AUTH-25-35 (owner): US$35; US$30 from K6, US$20 before
    assert Decimal("35") == APPLICATION_CEILING_USD
    assert require_authorised_ceiling("35") == Decimal("35")
    assert require_authorised_ceiling("20") == Decimal("20")  # a lower explicit value
    for bad in (None, "", "0", "-1", "40", "35.01", "35.000001", "NaN", "abc"):
        with pytest.raises(CeilingNotAuthorised):
            require_authorised_ceiling(bad)


def test_one_full_journey_reserves_and_settles_everything_once(store):
    svc = journey(store)
    s, _ = svc.set_context(None, D.MAIN)
    svc.send(s.session_id, "Who's the favourite?")  # conversation turn
    assert svc.research_start(D.MAIN, confirmed=True) == "started"  # investigation
    svc.desk._jobs[(owner().user_id, D.MAIN)].thread.join(15)
    run_id = svc.research_view(D.MAIN)["run_id"]
    assert svc.research_challenge(run_id, "His replacement rarely gets into the box.",
                                  target=TARGET, confirmed=True) == "started"  # fmt: skip
    rows = ledger(svc)
    lookups = [r for r in rows if r["operation"] == "lookup"]
    reserved = {r["units"]["lookup_id"]: r for r in lookups if r["units"]["kind"] == "reservation"}
    settled = {r["units"]["lookup_id"]: r for r in lookups if r["units"]["kind"] == "settlement"}
    assert set(reserved) == set(settled) and len(reserved) == 2  # conversation + assessment
    # the assessment is a conversation-activity lookup (accepted C3-M design); the two are
    # told apart by their reservations: a turn (US$0.19 since the CP9.7 Stage 4A
    # correction) and an assessment (US$0.085)
    assert {r["units"].get("activity") for r in reserved.values()} == {"conversation"}
    amounts = sorted(r["units"]["reserved_usd"] for r in reserved.values())
    assert amounts == ["0.085000", "0.300000"], amounts  # CP9.8: turn 0.19 -> 0.30
    for lid, st in settled.items():
        assert st["units"]["exceeded_reservation"] is False, lid
    research = [r for r in rows if r["operation"] == "research"]
    assert [r["units"]["kind"] for r in research] == ["settlement"]  # the run is the reservation
    run = svc.runtime.repo_for(owner()).get(run_id)
    assert run.status == "succeeded"
    used = svc.usage()["used_usd"]
    assert Decimal("0") < Decimal(str(used)) < Decimal("1.00")  # well inside US$20


def test_allowance_is_checked_before_anything_is_dispatched(store):
    svc = journey(store, ceiling="0.50")  # less than one investigation (up to US$0.78)
    assert svc.research_start(D.MAIN, confirmed=True) == "insufficient_allowance"
    repo = svc.runtime.repo_for(owner())
    assert repo.running_for(owner().user_id, "lucy", D.MAIN) is None
    assert [r for r in ledger(svc) if r["operation"] == "research"] == []
    tight = journey(store, ceiling="0.05")  # less than one turn (US$0.19)
    s, _ = tight.set_context(None, D.MAIN)
    _, res = tight.send(s.session_id, "Hello")
    assert res.status == "refused" and res.reason == "budget"
    assert tight.model.calls == [] if hasattr(tight.model, "calls") else True
    assert ledger(tight) == []


def test_assessment_refused_when_the_rest_of_the_month_cannot_cover_it(store):
    svc = journey(store)
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(owner().user_id, D.MAIN)].thread.join(15)
    run_id = svc.research_view(D.MAIN)["run_id"]
    used = Decimal(str(svc.usage()["used_usd"]))
    set_ceiling(svc, used + Decimal("0.05"))  # US$0.05 left
    before = len(ledger(svc))
    assert svc.research_challenge(run_id, "Not convinced.", target=TARGET,
                                  confirmed=True) == "insufficient_allowance"  # fmt: skip
    assert len(ledger(svc)) == before  # nothing reserved, nothing sent


def test_no_conversation_or_research_text_reaches_the_logs(store, caplog):
    caplog.set_level(logging.DEBUG)
    svc = journey(store)
    s, _ = svc.set_context(None, D.MAIN)
    secret = "MY-PRIVATE-THOUGHT-7731"
    svc.send(s.session_id, f"Between us: {secret}. Who wins?")
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(owner().user_id, D.MAIN)].thread.join(15)
    run_id = svc.research_view(D.MAIN)["run_id"]
    svc.research_challenge(run_id, f"Also {secret}", target=TARGET, confirmed=True)
    text = caplog.text
    assert secret not in text
    summary = svc.research_view(D.MAIN)["summary"] or ""
    assert not summary or summary not in text


def test_history_is_lucy_only_and_holds_no_audio(store):
    clock = ticking(lambda: D.NOW)
    hist = InMemoryConversationStore(clock)
    svc = build_demo_service(store, clock, history=hist)
    s, _ = svc.set_context(None, D.MAIN)
    svc.send(s.session_id, "Hello")
    assert hist.bind(owner().user_id, "jenkins").load_week() == {}
    row = hist.bind(owner().user_id).load_week()[D.MAIN][0]
    assert set(row) == {"user_id", "assistant", "fixture_id", "week_start", "seq", "role",
                        "body", "checked", "status", "created_at"}  # fmt: skip
    from pathlib import Path

    path = (Path(__file__).resolve().parents[1] / "migrations_app" / "versions"
            / "app_0015_lucy_conversations.py")  # fmt: skip
    spec = importlib.util.spec_from_file_location("app_0015", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sql = mod.UP.lower()
    for word in ("audio", "bytea", "recording", "blob", "oid"):
        assert word not in sql, word


def test_an_overrun_is_recorded_in_full_and_flagged(store):
    """Accepted policy (CP9.5-B, C3-M): reported usage is charged in full even above the
    reservation and flagged; the recorded cost is never capped at the reservation."""
    from diski9.lucy.demo_research import demo_assessment
    from diski9.research_eval.dry_run import scripted_response
    from diski9.research_providers.openai_responses import (
        ASSESSMENT,
        OpenAIResponsesProvider,
    )
    from diski9.research_service.authorisation import register_offline_transport

    @register_offline_transport
    class Heavy:
        dry_run = True

        def __init__(self):
            self.responses = self

        def with_options(self, **kw):
            return self

        def create(self, **payload):  # far more tokens than the US$0.085 reservation
            return scripted_response(demo_assessment(payload), usage={
                "input_tokens": 200_000, "input_tokens_details": {"cached_tokens": 0},
                "output_tokens": 20_000})  # fmt: skip

    svc = journey(store)
    svc.judge.provider = OpenAIResponsesProvider(Heavy(), ASSESSMENT, clock=svc.runtime.clock)
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(owner().user_id, D.MAIN)].thread.join(15)
    run_id = svc.research_view(D.MAIN)["run_id"]
    assert svc.research_challenge(run_id, "Not convinced.", target=TARGET,
                                  confirmed=True) == "started"  # fmt: skip
    st = [r for r in ledger(svc) if r["operation"] == "lookup"
          and r["units"]["kind"] == "settlement"][-1]  # fmt: skip
    assert st["units"]["exceeded_reservation"] is True
    assert st["units"]["charge_basis"] == "reported"
    assert Decimal(str(st["cap_relevant_usd"])) > Decimal(st["units"]["reserved_usd"])
