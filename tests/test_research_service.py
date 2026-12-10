"""CP9.5-B: trusted research workflows end to end, offline (synthetic football store,
in-memory repository, scripted fake OpenAI client). PostgreSQL concurrency, RLS and
crash/period evidence: ``tests/backend/test_backend_research_budget.py``."""

from __future__ import annotations

import ast
import dataclasses
import json
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research import policy, projection
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository, LifecycleError, ResearchService
from diski9.match_research.provider import FakeProvider
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import CancelToken, ProviderWorkers
from diski9.research_service import fact_check as fc
from diski9.research_service import reuse as ru
from diski9.research_service.authorisation import EntitlementAuthoriser, SyntheticAuthoriser
from diski9.research_service.investigate import investigate, usage_summary
from diski9.research_service.settings import (
    ResearchDisabled,
    ResearchRuntime,
    ResearchSettings,
    TrustedOwner,
    runtime_from_env,
)

from . import football_tools_store as S
from .research_fakes import (
    CONSULTED_URL,
    FakeClient,
    FakeStream,
    final_response,
    stream_events,
)
from .test_football_tools_analytics import single

SRC = Path(__file__).resolve().parents[1] / "src" / "diski9"


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("research_service") / "store.sqlite"
    S.build(path)
    return path


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def env(store_path):
    store = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield Env(store)
    store.dispose()


class Env:
    def __init__(self, store, config=None, inv=INVESTIGATION, fcs=FACT_CHECK):
        self.store = store
        self.repo = InMemoryRepository()
        self.clock = Clock(S.NOW)
        self.client = FakeClient()
        self.owner = TrustedOwner(str(uuid.uuid4()))
        self.rt = ResearchRuntime(
            store, lambda o: self.repo,
            OpenAIResponsesProvider(self.client, inv, clock=self.clock),
            OpenAIResponsesProvider(self.client, fcs, clock=self.clock),
            ProviderWorkers(2, clock=self.clock, poll_s=0.01), config or BudgetConfig(),
            self.clock, enabled=True, authorise=SyntheticAuthoriser(),
        )  # fmt: skip

    def script(self, *items):
        self.client.responses.script.extend(items)

    def good(self, raw=None, **kw):
        self.script(FakeStream(stream_events(final_response(raw or single("A", "home", -0.15),
                                                            **kw))))  # fmt: skip

    def investigate(self, fixture=S.FIX_A, **kw):
        return investigate(self.rt, owner=self.owner, fixture_id=fixture, **kw)

    def settlements(self, op="research"):
        return [r for r in self.repo.ledger
                if r["operation"] == op and r["units"]["kind"] == "settlement"]  # fmt: skip


# ============================================================ enablement and identity
def test_disabled_by_default(env, monkeypatch):
    monkeypatch.delenv("LUCY_RESEARCH_ENABLED", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert not ResearchSettings.from_env().active
    with pytest.raises(ResearchDisabled):
        runtime_from_env(env.store, lambda o: env.repo, authorise=EntitlementAuthoriser(object()))
    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")
    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "20")  # CP9.6 guard
    with pytest.raises(ResearchDisabled):  # enabled but no key: still refused
        runtime_from_env(env.store, lambda o: env.repo, authorise=EntitlementAuthoriser(object()))
    env.rt.enabled = False
    with pytest.raises(ResearchDisabled):
        env.investigate()
    assert env.client.responses.calls == []


def test_owner_identity_must_be_server_established(env):
    with pytest.raises(TypeError):
        investigate(env.rt, owner=env.owner.user_id, fixture_id=S.FIX_A)
    with pytest.raises(ValueError):
        TrustedOwner("not-a-uuid")
    with pytest.raises(ValueError):
        TrustedOwner(str(uuid.uuid4()), established_by="model_argument")


# ============================================================ investigation
def test_grounded_investigation_is_sealed_and_settled_once(env):
    env.good()
    r = env.investigate()
    assert r.status == "completed" and r.run.status == "succeeded" and r.run.actionable
    rec = r.run.record
    assert rec["grounding"]["metadata_status"] == "reported"
    # Candidate D: the sealed reservation and units of a new investigation
    assert rec["provider"]["reserved_usd"] == "0.775000"
    assert rec["provider"]["reserved_units"] == {
        "openai_input": 150_000,
        "openai_output": 20_000,
        "openai_web_search_call": 12,
    }
    assert rec["provider"]["settings"]["max_tool_calls"] == 12
    assert rec["provider"]["settings"]["max_output_tokens"] == 20_000
    assert {"provider_request_started_at", "provider_response_received_at"} <= set(rec["timing"])
    (row,) = env.settlements()
    assert row["run_id"] == r.run.id and row["units"]["charge_basis"] == "reported"
    assert ResearchService(env.repo).verify(r.run.id) == []
    assert env.rt.workers.active == 0


def test_provider_receives_only_the_approved_market_free_request(env):
    env.good()
    env.investigate()
    (payload,) = env.client.responses.calls
    data = json.loads(payload["input"].split("\n", 1)[1])
    projection.assert_market_free(data)
    assert [t["type"] for t in payload["tools"]] == ["web_search"]
    text = json.dumps(payload).lower()
    for banned in ("consensus", 'bookmaker"', "payout", "expected_value", "user_id", "owner"):
        assert banned not in text


def test_ungrounded_provider_answer_is_not_actionable(env):
    env.good(urls=("https://somewhere-else.example/x",))
    r = env.investigate()
    assert r.run.status == "rejected" and not r.run.actionable
    assert "excluded_evidence_used" in {x["code"] for x in r.run.record["reasons"]}


def test_missing_metadata_fails_closed(env):
    env.good(sources_missing=True)
    r = env.investigate()
    assert r.run.status == "rejected"
    assert "grounding_unavailable" in {x["code"] for x in r.run.record["reasons"]}


def test_refusals_make_no_provider_call(env):
    env.rt.config = BudgetConfig(monthly_ceiling_usd=Decimal("0.5"))
    r = env.investigate()
    assert (r.status, r.reason) == ("refused", "budget")
    assert env.client.responses.calls == [] and env.repo.ledger == []
    assert env.rt.workers.active == 0
    tok = CancelToken()
    tok.cancel()
    env.rt.config = BudgetConfig()
    assert env.investigate(cancel=tok).reason == "cancelled"
    assert env.client.responses.calls == []


def test_one_running_investigation_per_owner_across_fixtures(env):
    gate = threading.Event()

    def slow(payload):
        gate.wait(5)
        return FakeStream(stream_events(final_response(single("A", "home", -0.15))))

    env.script(slow)
    results = {}
    t = threading.Thread(target=lambda: results.setdefault("a", env.investigate(S.FIX_A)))
    t.start()
    assert _wait(lambda: len(env.client.responses.calls) == 1)
    other = env.investigate(S.FIX_B)  # a different fixture: still refused
    assert (other.status, other.reason) == ("refused", "investigation_running")
    gate.set()
    t.join(5)
    assert results["a"].run.status == "succeeded"


def test_daily_limit_counts_failed_requests(env):
    env.rt.config = BudgetConfig(daily_investigations=2)
    env.script(
        FakeStream([{"type": "response.created"}]), FakeStream([{"type": "error", "code": "x"}])
    )
    assert env.investigate().run.status == "failed"
    assert env.investigate().run.status == "failed"
    r = env.investigate()
    assert (r.status, r.reason) == ("refused", "daily_limit")
    assert len(env.client.responses.calls) == 2


def test_timeout_is_charged_at_reservation(store_path):
    store = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    env = Env(store, inv=dataclasses.replace(INVESTIGATION, deadline_s=0.2))
    env.script(FakeStream([], stall=True))
    r = env.investigate()
    assert r.worker_status == "timeout" and r.run.status == "failed"
    assert r.run.record["failure"]["reason"] == "timeout"
    (row,) = env.settlements()
    assert row["units"]["charge_basis"] == "unreported_reservation"
    # a dispatched timeout without usage is charged the full sealed reservation
    assert row["cap_relevant_usd"] == Decimal(r.run.record["provider"]["reserved_usd"])
    assert row["cap_relevant_usd"] == Decimal("0.775000")
    assert "provider_ended_at" in r.run.record["timing"]
    store.dispose()


def test_cancellation_before_send_costs_nothing_and_during_read_is_conservative(env):
    # CP9.5-C2a trust-boundary refinement: the synthetic authoriser accepts only
    # positively offline providers, so the "running but never sent" case drives the real
    # adapter (registered scripted client): the owner cancels while the worker is running,
    # at the pre-dispatch gate, before the adapter commits to dispatch.
    tok = CancelToken()
    seen = []

    def cancel_in_worker(uid):
        seen.append(uid)
        if len(seen) == 2:  # C1, in the worker: running, nothing sent yet
            tok.cancel()

    env.good()  # would be the response, were the request ever sent
    saved, env.rt.authorise = env.rt.authorise, SyntheticAuthoriser(cancel_in_worker)
    r = env.investigate(cancel=tok)
    env.rt.authorise = saved
    assert env.client.responses.calls == []  # never dispatched
    env.client.responses.script.clear()
    assert r.run.status == "cancelled"
    assert env.settlements()[-1]["units"]["charge_basis"] == "not_sent"
    assert env.settlements()[-1]["cap_relevant_usd"] == 0

    reading = threading.Event()

    def slow_stream(payload):
        reading.set()
        return FakeStream(stream_events(final_response(single("A", "home", -0.15))), delay=0.1)

    env.script(slow_stream)
    tok2 = CancelToken()
    threading.Thread(target=lambda: reading.wait(5) and time.sleep(0.05) is None
                     and tok2.cancel()).start()  # fmt: skip
    r2 = env.investigate(cancel=tok2)
    assert r2.run.status == "cancelled" and r2.run.record["findings"] == []
    assert env.settlements()[-1]["units"]["charge_basis"] == "unreported_reservation"


def test_missing_and_excessive_usage(env):
    env.rt.config = BudgetConfig(monthly_ceiling_usd=Decimal("2.0"))
    env.good(usage={})
    env.investigate()
    assert env.settlements()[-1]["units"]["charge_basis"] == "unreported_reservation"
    env.good(usage={"input_tokens": 500_000, "output_tokens": 6000})
    r = env.investigate()
    row = env.settlements()[-1]
    assert row["units"]["exceeded_reservation"] and row["cap_relevant_usd"] > Decimal("0.6")
    s = usage_summary(env.rt, owner=env.owner)
    assert s["exceeded_reservation"] == 1 and s["unreported_charged_at_reservation"][
        "investigations"] == 1  # fmt: skip
    assert r.run.status == "succeeded"
    refused = env.investigate()  # ceiling exhausted by the over-reservation usage
    assert (refused.status, refused.reason) == ("refused", "budget")


def test_abandoned_run_reconciled_and_late_completion_rejected(env):
    svc = ResearchService(env.repo)
    from diski9.football_tools.research_input import prepare_research  # noqa: PLC0415
    from diski9.research_providers import pricing  # noqa: PLC0415
    from diski9.research_service.investigate import _reservation  # noqa: PLC0415

    res, ctx = prepare_research(env.store, S.FIX_A)
    resv = _reservation(env.rt, "research", pricing.INVESTIGATION_RESERVATION, "gpt-6.2-sol")
    run = svc.start_reserved(reservation=resv, user_id=env.owner.user_id, assistant="lucy",
                             origin="button", context=ctx,
                             research_input=res.data["research_input"],
                             provider=env.rt.provider.metadata(), requested_at=S.NOW)  # fmt: skip
    # Candidate D: the threshold is deadline 600 + grace 120 = 720 s from requested_at
    env.clock.t = S.NOW + timedelta(seconds=719)
    from diski9.research_service.investigate import reconcile_abandoned  # noqa: PLC0415

    assert reconcile_abandoned(env.rt, owner=env.owner) == []  # not yet: still active
    env.clock.t = S.NOW + timedelta(seconds=720)
    assert reconcile_abandoned(env.rt, owner=env.owner) == [run.id]
    done = env.repo.get(run.id)
    assert done.status == "failed" and done.record["failure"]["reason"] == "abandoned"
    late = FakeProvider(single("A", "home", -0.15)).research(None)
    with pytest.raises(LifecycleError):
        svc.complete(run.id, late, completed_at=env.clock.t, settlement=object())
    rows = [x for x in env.repo.ledger if x["run_id"] == run.id]
    assert len(rows) == 1 and rows[0]["units"]["charge_basis"] == "abandoned"
    assert rows[0]["cap_relevant_usd"] == Decimal("0.775000")  # its sealed reservation
    assert svc.verify(run.id) == []


def test_open_reservation_survives_the_month_boundary():
    """Reserved at 23:59 SAST on 30 November, settled after midnight: the open
    reservation counts in December until settlement, then the settlement does."""
    from diski9.match_research import budget  # noqa: PLC0415
    from diski9.research_providers import pricing  # noqa: PLC0415

    from . import match_research_examples as X  # noqa: PLC0415
    from .test_match_research_input_schema import FIX  # noqa: PLC0415

    late = datetime(2026, 11, 30, 21, 59, tzinfo=UTC)
    repo = InMemoryRepository()
    svc = ResearchService(repo)
    cfg = BudgetConfig()
    b = X.baseline_a()
    ctx = X.ctx(b, as_of=late - timedelta(minutes=1))
    inp = projection.build_research_input(
        FIX, b, ctx.as_of, freshness=projection.Freshness(X.CUTOFF_A, None)
    )
    est, reserved = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
    resv = budget.Reservation(
        "research",
        reserved,
        est,
        late,
        cfg,
        pricing.PRICING_VERSION,
        "openai",
        "gpt-6.2-sol",
        dict(pricing.INVESTIGATION_RESERVATION),
    )
    run = svc.start_reserved(reservation=resv, user_id="u", assistant="lucy", origin="button",
                             context=ctx, research_input=inp,
                             provider={"provider": "openai", "model": "gpt-6.2-sol"},
                             requested_at=late)  # fmt: skip
    dec = late + timedelta(minutes=2)
    s = repo.usage_summary(dec, cfg, user_id="u")
    assert s["month_start"].month == 12 and s["open_investigation_reservations"]["count"] == 1
    assert s["committed_usd"] == reserved == Decimal("0.775000")  # its sealed reservation
    res = FakeProvider(X.ex1_confirmed_injury()).research(None)
    st = budget.settle(
        pricing,
        reserved,
        est,
        operation="research",
        sent=True,
        usage={"openai_input": 10_000},
        provider="openai",
        model="m",
    )
    svc.complete(run.id, res, completed_at=dec, settlement=st)
    s2 = repo.usage_summary(dec, cfg, user_id="u")
    assert s2["open_investigation_reservations"]["count"] == 0
    assert s2["settled_estimated_provider_usd"] == Decimal("0.020000")
    assert repo.usage_summary(late, cfg, user_id="u")["buffered_cap_relevant_usd"] == 0
    assert repo.ledger[0]["at"] == dec


# ============================================================ fact-checks
def fc_answer(status="verified", sources=None, answer="Harbour City lead the league.", **kw):
    return {"status": status, "answer": answer, "as_of": "after matchday 14",
            "sources": sources if sources is not None else [
                {"url": CONSULTED_URL, "title": "Table", "date": "2026-12-03"}],
            "conflicts": kw.get("conflicts", ""), "stored_data_note": ""}  # fmt: skip


def ask(env, q="Who leads the Betway Premiership?", **kw):
    return fc.fact_check(env.rt, owner=env.owner, question=q, **kw)


def test_fact_check_verified_with_grounded_source(env):
    env.script(final_response(fc_answer()))
    r = ask(env)
    assert r.status == "verified" and r.sources[0]["basis"] == "consulted"
    assert r.sources[0]["date_basis"] == "model_reported_unverified"
    kinds = [x["units"]["kind"] for x in env.repo.ledger]
    assert kinds == ["reservation", "settlement"]
    # C3-M usage_v2: the reservation is open (no charge); the settlement carries the charge
    assert env.repo.ledger[0]["cap_relevant_usd"] == 0
    assert env.repo.ledger[0]["units"]["charge_model"] == "usage_v2"
    assert env.repo.ledger[0]["units"]["reserved_usd"] == "0.156250"
    assert env.repo.ledger[1]["cap_relevant_usd"] > 0
    assert "question" not in json.dumps(env.repo.ledger, default=str).lower()
    assert "Betway" not in json.dumps(env.repo.ledger, default=str)


def test_fact_check_grounding_rules(env):
    env.script(final_response(fc_answer(sources=[{"url": "https://made-up.example/x",
                                                  "title": "t", "date": "d"}])))  # fmt: skip
    assert ask(env).status == "unavailable"
    env.script(final_response(fc_answer(sources=[]), annotations=(CONSULTED_URL,), urls=()))
    assert ask(env).status == "unavailable"
    two_urls_same_site = [
        {"url": CONSULTED_URL, "title": "a", "date": "d"},
        {"url": CONSULTED_URL + "?page=2", "title": "b", "date": "d"},
    ]
    env.script(final_response(fc_answer("conflicting", two_urls_same_site, conflicts="x"),
                              urls=(CONSULTED_URL, CONSULTED_URL + "?page=2")))  # fmt: skip
    assert ask(env).reason == "conflict_not_established"
    two_sites = [
        {"url": CONSULTED_URL, "title": "a", "date": "d"},
        {"url": "https://news.example/b", "title": "b", "date": "d"},
    ]
    env.script(final_response(fc_answer("conflicting", two_sites, conflicts="Sites disagree."),
                              urls=(CONSULTED_URL, "https://news.example/b")))  # fmt: skip
    assert ask(env).status == "conflicting"
    env.script(final_response(fc_answer("conflicting", two_sites, conflicts=""),
                              urls=(CONSULTED_URL, "https://news.example/b")))  # fmt: skip
    assert ask(env).status == "unavailable"


@pytest.mark.parametrize(
    "q", ["What are the odds on Harbour?", "Is there value bet on the away side?",
          "What does a R100 bet return?", "Which bookmakers price Harbour favourites?",
          "What is the expected value of a draw?"],
)  # fmt: skip
def test_market_questions_refused_before_any_reservation(env, q):
    r = ask(env, q)
    assert r.status == "refused" and r.reason == "market_question"
    assert env.repo.ledger == [] and env.client.responses.calls == []


@pytest.mark.parametrize(
    "q", ["Who leads the Betway Premiership?", "Who won the Hollywoodbets Super League?",
          "Is the Harbour City striker suspended?"],
)  # fmt: skip
def test_sponsor_and_football_questions_are_allowed(q):
    assert fc.check_question(q) == q


def test_fact_check_market_answer_withheld_and_betting_sources_dropped(env):
    env.script(final_response(fc_answer(answer="Harbour are 1.80 to win the title.")))
    r = ask(env)
    assert (r.status, r.reason, r.answer) == ("unavailable", "market_content_withheld", "")
    srcs = [
        {"url": CONSULTED_URL, "title": "Table", "date": "d"},
        {"url": "https://www.oddschecker.com/football", "title": "x", "date": "d"},
    ]
    env.script(
        final_response(
            fc_answer(sources=srcs), urls=(CONSULTED_URL, "https://www.oddschecker.com/football")
        )
    )
    r2 = ask(env)
    assert r2.status == "verified" and len(r2.sources) == 1
    assert "possible_market_exposure" in r2.flags


def test_fact_check_settlement_is_idempotent_and_needs_a_reservation(env):
    from diski9.match_research import budget  # noqa: PLC0415
    from diski9.research_providers import pricing  # noqa: PLC0415

    env.script(final_response(fc_answer()))
    ask(env)
    lookup_id = env.repo.ledger[0]["units"]["lookup_id"]
    st = budget.settle(pricing, Decimal("0.15625"), Decimal("0.125"), operation="lookup",
                       sent=True, usage={"openai_input": 1}, provider="openai", model="m",
                       lookup_id=lookup_id, charge_model=budget.USAGE_V2)  # fmt: skip
    assert env.repo.settle_lookup(lookup_id, st, user_id=env.owner.user_id, assistant="lucy",
                                  at=S.NOW) is False  # fmt: skip
    assert len(env.repo.ledger) == 2
    s = usage_summary(env.rt, owner=env.owner)
    assert s["fact_check_precharges"]["count"] == 0  # usage_v2: no pre-charge rows
    assert s["open_lookup_reservations"]["count"] == 0  # settled
    with pytest.raises(LifecycleError):
        env.repo.settle_lookup("unknown", st, user_id=env.owner.user_id, assistant="lucy",
                               at=S.NOW)  # fmt: skip


def test_fact_check_limits_and_timeout(store_path):
    store = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    env = Env(store, config=BudgetConfig(daily_fact_checks=2),
              fcs=dataclasses.replace(FACT_CHECK, deadline_s=0.2))  # fmt: skip
    env.script(lambda p: (threading.Event().wait(1), final_response(fc_answer()))[1])
    r = ask(env)
    assert r.reason == "timeout" and r.settlement == "unreported_reservation"
    rows = env.repo.ledger
    assert rows[-1]["cap_relevant_usd"] == Decimal("0.156250")  # usage unknown: full reservation
    env.script(final_response(fc_answer()))
    ask(env)
    assert ask(env).reason == "daily_limit"
    store.dispose()


def test_cache_keys_do_not_collapse_different_questions():
    k = fc.cache_key
    assert k("Who leads the PSL?") == k("  who leads the   PSL ") == k("Who leads the PSL")
    assert k("Did Harbour win 2-1?") != k("Did Harbour win 21?")
    assert k("Is X out?") != k("Is X not out?")
    assert k("Chiefs' captain") != k("Chiefs captain")
    assert fc.CACHE_TTL_S == 1800


# ============================================================ reuse
def test_reuse_offered_later_for_genuinely_unchanged_inputs(store_path, env):
    env.good()
    first = env.investigate()
    later = S.NOW + timedelta(hours=1)
    env.rt.store = FootballStore(f"sqlite:///{store_path}", clock=lambda: later)
    env.clock.t = later
    from diski9.football_tools.research_input import prepare_research  # noqa: PLC0415

    now_inp = prepare_research(env.rt.store, S.FIX_A)[0].data["research_input"]
    assert projection.fingerprint(now_inp) != first.run.input_fingerprint  # as_of differs
    assert ru.reuse_digest(now_inp) == ru.reuse_digest(first.run.research_input)
    out = ru.reuse_candidate(env.rt, owner=env.owner, fixture_id=S.FIX_A)
    c = out.candidate
    assert c["run_id"] == first.run.id and c["option_only"] and c["fresh_research_available"]
    assert "grounding_completeness_not_guaranteed" in c["qualifications"]
    assert c["age_minutes"] == 60.0
    # explicitly requested fresh research is never replaced by reuse
    env.good()
    fresh = env.investigate()
    assert fresh.run.id != first.run.id and len(env.client.responses.calls) == 2
    env.rt.store.dispose()


def test_reuse_negative_cases(store_path, env, monkeypatch):
    env.good()
    first = env.investigate()

    def reasons(**patch):
        out = ru.reuse_candidate(env.rt, owner=patch.get("owner", env.owner), fixture_id=S.FIX_A)
        return out.candidate, dict(out.ineligible).get(first.run.id, [])

    assert reasons()[0] is not None
    other = TrustedOwner(str(uuid.uuid4()))
    assert ru.reuse_candidate(env.rt, owner=other, fixture_id=S.FIX_A).candidate is None
    env.clock.t = S.NOW + timedelta(hours=6, minutes=1)
    assert "expired" in reasons()[1]
    env.clock.t = S.NOW
    monkeypatch.setattr(policy, "POLICY_VERSION", "0" * 16)
    assert "policy_changed" in reasons()[1]
    monkeypatch.undo()
    orig = ru.prepare_research

    def changed(store, fid):
        res, ctx = orig(store, fid)
        res.data["research_input"] = {**res.data["research_input"], "form": {"changed": True}}
        return res, ctx

    monkeypatch.setattr(ru, "prepare_research", changed)
    assert "inputs_changed" in reasons()[1]
    monkeypatch.undo()

    def moved(store, fid):
        res, ctx = orig(store, fid)
        return res, dataclasses.replace(ctx, kickoff_at=ctx.kickoff_at + timedelta(hours=2))

    monkeypatch.setattr(ru, "prepare_research", moved)
    assert "kickoff_changed" in reasons()[1]


def test_reuse_refuses_rejected_legacy_and_ungrounded_runs(env):
    env.good(urls=("https://elsewhere.example/x",))  # rejected (ungrounded evidence)
    rejected = env.investigate().run
    svc = ResearchService(env.repo)
    from diski9.football_tools.research_input import prepare_research  # noqa: PLC0415

    res, ctx = prepare_research(env.store, S.FIX_A)
    legacy_ctx = dataclasses.replace(ctx, baseline=dataclasses.replace(
        ctx.baseline, model_version=None, model_params_hash=None, stamp=None,
            matchup=None))  # fmt: skip
    for c in (ctx, legacy_ctx):  # not grounded (fake provider), and legacy identity
        run = svc.start(user_id=env.owner.user_id, assistant="lucy", origin="button",
                        context=c, research_input=res.data["research_input"],
                        provider={"provider": "fake"}, requested_at=S.NOW)  # fmt: skip
        svc.execute(run.id, FakeProvider(single("A", "home", -0.15)), completed_at=S.NOW)
    out = ru.reuse_candidate(env.rt, owner=env.owner, fixture_id=S.FIX_A)
    assert out.candidate is None
    why = dict(out.ineligible)
    assert why[rejected.id] == ["not_accepted:rejected"]
    flat = [w for ws in why.values() for w in ws]
    assert "not_grounded" in flat and "legacy_unverified_identity" in flat


# ============================================================ isolation
FORBIDDEN = ("diski9.football_tools.analytics", "diski9.owner_tools", "diski9.odds",
             "diski9.api_football", "diski9.backend.services")  # fmt: skip


@pytest.mark.parametrize("pkg", ["research_service", "research_providers"])
def test_research_workflow_never_imports_analytics_owner_tools_or_markets(pkg):
    for path in (SRC / pkg).glob("*.py"):
        tree = ast.parse(path.read_text())
        names = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module]
        names += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        for name in names:
            assert not name.startswith(FORBIDDEN), (path.name, name)


def test_adapter_holds_no_database_or_tools():
    p = OpenAIResponsesProvider(FakeClient(), INVESTIGATION)
    assert set(vars(p)) == {"client", "cfg", "model", "clock"}
    assert "api_key" not in json.dumps(p.metadata()).lower()


def _wait(pred, timeout=5.0):
    import time  # noqa: PLC0415

    t0 = time.monotonic()
    while not pred():
        if time.monotonic() - t0 > timeout:
            return False
        time.sleep(0.01)
    return True
