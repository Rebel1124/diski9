"""CP9.5-C2a Candidate D: limits authority, monotonic deadline anchoring, historical
reservation compatibility and the C2a gates (offline; no network, no provider call).

Owner decisions U1-U6 (CP9.5-C2a capacity reconciliation):

* U1 the local execution budget counts on a monotonic clock from the reservation, and no
  dispatch can be committed after it expires;
* U2 operating safeguards are procedural (not tested here);
* U3 C2a refuses any running research row, at preflight and at the final gate under the
  budget lock, without reconciling it;
* U4 sealed reservations are never revalued; recognised legacy rows use the historical
  0.60; unknown reservation provenance fails closed;
* U5 every allowed hosted tool call is reserved as a billable search;
* U6 the C2a application ceiling is exactly US$10.
"""

from __future__ import annotations

import socket
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research import budget, projection
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository, ResearchService
from diski9.match_research.limits import INVESTIGATION_LIMITS, InvestigationLimits
from diski9.research_eval import c2a
from diski9.research_providers import openai_responses as oa
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import CancelToken, ExecutionHandle, ProviderWorkers
from diski9.research_service.authorisation import SyntheticAuthoriser
from diski9.research_service.investigate import investigate, reconcile_abandoned
from diski9.research_service.settings import (
    ConfigurationMismatch,
    ResearchRuntime,
    TrustedOwner,
    investigation_config_problems,
    require_runtime,
)

from . import football_tools_store as S
from . import match_research_examples as X
from .research_fakes import FakeClient, FakeStream, final_response, stream_events
from .test_c2a_runner import AUTH_OK, LEDGER, ROLE_OK, expected_from, make, pf, script
from .test_football_tools_analytics import single
from .test_match_research_input_schema import FIX

D_RESERVED = Decimal("0.775000")
R5_PROVIDER = {  # an R5-era sealed reservation (owner R5: 0.60 reserved, 0.316922 settled)
    "provider": "openai", "model": "gpt-6.2-sol", "reserved_usd": "0.600000",
    "reserved_estimated_usd": "0.480000", "safety_factor": "1.25",
    "pricing_version": "e8d3a6d993aa451e",
    "reserved_units": {"openai_input": 150_000, "openai_output": 6000,
                       "openai_web_search_call": 12},
}  # fmt: skip


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("cand_d") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


class Mono:
    """A controllable monotonic clock (seconds)."""

    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def runtime(store, *, mono=None, client=None, repo=None, authorise=None, clock=None):
    client = client or FakeClient()
    repo = repo if repo is not None else InMemoryRepository()
    clock = clock or (lambda: S.NOW)
    workers = ProviderWorkers(2, clock=clock, poll_s=0.01,
                              **({"monotonic": mono} if mono is not None else {}))  # fmt: skip
    rt = ResearchRuntime(store, lambda o: repo,
                         OpenAIResponsesProvider(client, INVESTIGATION, clock=clock),
                         OpenAIResponsesProvider(client, FACT_CHECK, clock=clock),
                         workers, BudgetConfig(), clock, enabled=True,
                         authorise=authorise or SyntheticAuthoriser())  # fmt: skip
    return rt, client, repo


def good(client):
    client.responses.script.append(
        FakeStream(stream_events(final_response(single("A", "home", -0.15)))))  # fmt: skip


def settlements(repo, op="research"):
    return [r for r in repo.ledger if r["operation"] == op and r["units"]["kind"] == "settlement"]


def owner():
    return TrustedOwner(str(uuid.uuid4()))


# ============================================================ configuration (U5, limits)
def test_candidate_d_values_and_derivations():
    L = INVESTIGATION_LIMITS
    assert (L.max_output_tokens, L.deadline_s, L.max_tool_calls, L.input_allowance_tokens,
            L.abandon_grace_s, L.abandon_after_s) == (20_000, 600.0, 12, 150_000, 120, 720)  # fmt: skip
    assert (INVESTIGATION.max_output_tokens, INVESTIGATION.deadline_s,
            INVESTIGATION.max_tool_calls) == (20_000, 600.0, 12)  # fmt: skip
    # model-default reasoning, Standard tier, streaming, medium search context unchanged
    assert (INVESTIGATION.reasoning_effort, INVESTIGATION.service_tier, INVESTIGATION.stream,
            INVESTIGATION.search_context_size, INVESTIGATION.model) == (
        None, "default", True, "medium", "gpt-6.2-sol")  # fmt: skip
    # U5: every allowed tool call reserved as a billable search; input allowance 150k
    assert (
        pricing.INVESTIGATION_RESERVATION
        == L.reservation_units()
        == {"openai_input": 150_000, "openai_output": 20_000, "openai_web_search_call": 12}
    )
    assert pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION) == (
        Decimal("0.620000"), D_RESERVED)  # fmt: skip
    assert BudgetConfig().abandon_after_s == 720
    assert pricing.PRICING_VERSION == "e8d3a6d993aa451e" and Decimal(
        "1.25") == pricing.SAFETY_FACTOR  # fmt: skip


def test_fact_check_settings_and_reservation_are_unchanged():
    assert (FACT_CHECK.reasoning_effort, FACT_CHECK.max_tool_calls, FACT_CHECK.max_output_tokens,
            FACT_CHECK.deadline_s, FACT_CHECK.search_context_size, FACT_CHECK.stream,
            FACT_CHECK.max_input_chars) == ("low", 3, 1500, 45.0, "low", False, 6000)  # fmt: skip
    assert pricing.FACT_CHECK_RESERVATION == {"openai_input": 40_000, "openai_output": 1500,
                                              "openai_web_search_call": 3}  # fmt: skip
    assert pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION) == (
        Decimal("0.125000"), Decimal("0.156250"))  # fmt: skip
    assert BudgetConfig().fact_check_inflight_s == 120


def test_per_request_timeouts_follow_each_deadline_and_the_client_default_is_unchanged(
        monkeypatch):  # fmt: skip
    inv = OpenAIResponsesProvider(None, INVESTIGATION)._timeout()
    fcs = OpenAIResponsesProvider(None, FACT_CHECK)._timeout()
    assert (inv.read, inv.connect, inv.write, inv.pool) == (600.0, 10.0, 30.0, 10.0)
    assert fcs.read == 45.0
    # the shared client default stays 180 s with no retries (constructing the client opens
    # no connection; the key is a dummy)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    client = oa.build_client()
    assert client.timeout.read == 180.0 and client.max_retries == 0


def test_limits_authority_refuses_invalid_values():
    for bad in (dict(max_output_tokens=0), dict(max_tool_calls=-1), dict(deadline_s=0),
                dict(deadline_s=600.5), dict(abandon_grace_s=0), dict(input_allowance_tokens=0)):  # fmt: skip
        kw = dict(max_output_tokens=20_000, deadline_s=600.0, max_tool_calls=12,
                  input_allowance_tokens=150_000, abandon_grace_s=120) | bad  # fmt: skip
        with pytest.raises(ValueError):
            InvestigationLimits(**kw)


def _providers():
    return (OpenAIResponsesProvider(None, INVESTIGATION),
            OpenAIResponsesProvider(None, FACT_CHECK))  # fmt: skip


def test_consistent_configuration_has_no_problems():
    inv, fcs = _providers()
    assert investigation_config_problems(inv, fcs, BudgetConfig()) == []
    assert c2a.static_config_problems() == []


@pytest.mark.parametrize("change, expect", [
    ("deadline", "deadline_s"), ("output", "max_output_tokens"), ("tools", "max_tool_calls"),
    ("reasoning", "reasoning"), ("abandon", "abandon_after_s"), ("units", "reservation units"),
    ("fact", "fact-check provider settings"), ("fact_units", "fact-check reservation"),
    ("retries", "retries"),
])  # fmt: skip
def test_configuration_mismatch_is_reported(monkeypatch, change, expect):
    inv_cfg, fcs_cfg, cfg = INVESTIGATION, FACT_CHECK, BudgetConfig()
    client = None
    if change == "deadline":
        inv_cfg = oa.ProviderSettings(**{**INVESTIGATION.__dict__, "deadline_s": 540.0})
    elif change == "output":
        inv_cfg = oa.ProviderSettings(**{**INVESTIGATION.__dict__, "max_output_tokens": 16_000})
    elif change == "tools":
        inv_cfg = oa.ProviderSettings(**{**INVESTIGATION.__dict__, "max_tool_calls": 20})
    elif change == "reasoning":
        inv_cfg = oa.ProviderSettings(**{**INVESTIGATION.__dict__, "reasoning_effort": "high"})
    elif change == "abandon":
        cfg = BudgetConfig(abandon_after_s=300)  # the pre-Candidate-D literal
    elif change == "units":
        monkeypatch.setattr(
            pricing,
            "INVESTIGATION_RESERVATION",
            {**pricing.INVESTIGATION_RESERVATION, "openai_output": 6000},
        )
    elif change == "fact":
        fcs_cfg = oa.ProviderSettings(**{**FACT_CHECK.__dict__, "deadline_s": 600.0})
    elif change == "fact_units":
        monkeypatch.setattr(
            pricing,
            "FACT_CHECK_RESERVATION",
            {**pricing.FACT_CHECK_RESERVATION, "openai_output": 20_000},
        )
    elif change == "retries":
        client = type("C", (), {"max_retries": 2})()
    problems = investigation_config_problems(OpenAIResponsesProvider(client, inv_cfg),
                                             OpenAIResponsesProvider(client, fcs_cfg), cfg)  # fmt: skip
    assert problems and any(expect in p for p in problems), problems
    with monkeypatch.context() as m:  # the C2a static check sees the same drift
        if change == "abandon":
            m.setattr(budget.BudgetConfig, "__init__", _abandon_300_init())
        if change in ("abandon", "units", "fact_units"):
            assert c2a.static_config_problems()


def _abandon_300_init():
    orig = budget.BudgetConfig.__init__

    def init(self, *a, **k):
        k.setdefault("abandon_after_s", 300)
        orig(self, *a, **k)

    return init


def test_production_runtime_refuses_a_mismatched_configuration(store, monkeypatch):
    from diski9.research_service.authorisation import EntitlementAuthoriser
    from diski9.research_service.settings import runtime_from_env

    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")

    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "20")  # CP9.6 guard
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setattr(budget.BudgetConfig, "from_env",
                        classmethod(lambda cls: cls(abandon_after_s=300)))  # fmt: skip
    with pytest.raises(ConfigurationMismatch, match="abandon_after_s"):
        runtime_from_env(store, lambda o: InMemoryRepository(),
                         authorise=EntitlementAuthoriser(object()))  # fmt: skip


def test_a_production_runtime_is_rechecked_at_every_entry(store):
    rt, client, repo = runtime(store)
    rt.production = True
    rt.config = BudgetConfig(abandon_after_s=300)
    with pytest.raises(ConfigurationMismatch):
        require_runtime(rt, owner())
    assert client.responses.calls == [] and repo.ledger == []


# ============================================================ U1: monotonic deadline anchoring
def test_handle_never_commits_dispatch_after_its_deadline():
    mono = Mono(100.0)
    h = ExecutionHandle(CancelToken(), monotonic=mono, deadline_at=105.0)
    mono.t = 105.0  # deadline reached; the caller has not stopped yet
    assert h.commit_dispatch() is False and not h.sent and h.deadline_expired
    h2 = ExecutionHandle(CancelToken(), monotonic=mono, deadline_at=106.0)
    assert h2.commit_dispatch() is True and h2.sent  # before the deadline: committed


def test_slot_uses_the_reservation_anchor_not_worker_start():
    mono = Mono(1000.0)
    pool = ProviderWorkers(1, poll_s=0.01, monotonic=mono)
    slot = pool.acquire()
    called = []
    out = slot.run(lambda h: called.append(1), deadline_s=600.0, started_monotonic=400.0)
    # 1000 - 400 >= 600: the budget was used before the worker started; nothing ran
    assert out.status == "timeout" and called == [] and not out.handle.sent
    assert pool.active == 0  # the slot is released


def test_slot_deadline_instant_is_anchor_plus_budget():
    mono = Mono(1000.0)
    pool = ProviderWorkers(1, poll_s=0.01, monotonic=mono)
    seen = {}

    def fn(h):
        seen["deadline_at"] = h.deadline_at
        return "ok"

    out = pool.acquire().run(fn, deadline_s=600.0, started_monotonic=950.0)
    assert out.status == "completed" and seen["deadline_at"] == 1550.0


def test_wall_clock_changes_cannot_extend_the_budget():
    """The wall clock runs backwards by an hour per read; the monotonic budget still ends."""
    state = {"t": datetime(2026, 12, 9, 12, tzinfo=UTC)}

    def clock():
        state["t"] -= timedelta(hours=1)
        return state["t"]

    pool = ProviderWorkers(1, clock=clock, poll_s=0.01)
    stop = threading.Event()
    t0 = time.monotonic()
    out = pool.acquire().run(lambda h: stop.wait(5), deadline_s=0.2)
    stop.set()
    assert out.status == "timeout" and time.monotonic() - t0 < 2.0


def test_reservation_processing_and_worker_setup_consume_the_budget(store):
    """The reservation is taken at monotonic 0; by the time the worker starts the 600 s
    budget is gone: no dispatch, settled not_sent at zero."""
    mono = Mono(0.0)
    rt, client, repo = runtime(store, mono=mono)
    good(client)
    orig = rt.repo_for

    def slow_repo(o):  # repository retrieval and worker setup take "601 s"
        r = orig(o)
        return r

    rt.repo_for = slow_repo
    orig_run = rt.workers.acquire

    def acquire():
        slot = orig_run()
        real = slot.run

        def run(*a, **k):
            mono.t = 601.0
            return real(*a, **k)

        slot.run = run
        return slot

    rt.workers.acquire = acquire
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert r.worker_status == "timeout" and r.run.status == "failed"
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "not_sent" and s["cap_relevant_usd"] == 0
    assert client.responses.calls == []
    assert r.run.record["provider"]["reserved_usd"] == "0.775000"


def test_delayed_pre_dispatch_authorisation_cannot_dispatch_after_the_deadline(store):
    mono = Mono(0.0)
    calls = []

    def decide(uid):
        calls.append(uid)
        if len(calls) == 2:  # gate D allows; the pre-dispatch gate (C1) takes "650 s"
            mono.t = 650.0
        return None

    rt, client, repo = runtime(store, mono=mono, authorise=SyntheticAuthoriser(decide))
    good(client)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert len(calls) == 2 and client.responses.calls == []  # never dispatched
    assert r.run.status == "failed" and r.run.record["failure"]["reason"] == "timeout"
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "not_sent" and s["cap_relevant_usd"] == 0


def test_dispatched_timeout_without_usage_charges_the_sealed_reservation(store):
    rt, client, repo = runtime(store)
    rt.provider = OpenAIResponsesProvider(
        client, oa.ProviderSettings(**{**INVESTIGATION.__dict__, "deadline_s": 0.3}),
        clock=lambda: S.NOW)  # fmt: skip
    client.responses.script.append(FakeStream([], stall=True))
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert r.worker_status == "timeout" and r.run.record["failure"]["reason"] == "timeout"
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "unreported_reservation"
    assert s["cap_relevant_usd"] == D_RESERVED == Decimal(r.run.record["provider"]["reserved_usd"])


def test_incomplete_response_with_usage_keeps_reported_settlement(store):
    rt, client, repo = runtime(store)
    client.responses.script.append(FakeStream([{"type": "response.incomplete", "response": {
        "incomplete_details": {"reason": "max_output_tokens"},
        "usage": {"input_tokens": 61_769, "output_tokens": 20_000,
                  "output_tokens_details": {"reasoning_tokens": 1195}}}}]))  # fmt: skip
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert r.run.status == "failed"
    assert r.run.record["failure"]["reason"] == "incomplete:max_output_tokens"
    (s,) = settlements(repo)
    assert s["units"]["charge_basis"] == "reported"
    # 61,769 x $2/M + 20,000 x $10/M = 0.323538, x1.25 = 0.4044225 -> 0.404422 (6 dp,
    # half-even); reasoning tokens are billed as output
    assert s["cap_relevant_usd"] == Decimal("0.404422")


# ============================================================ abandonment boundary and concurrency
KICK = X.KICKOFF
T0 = X.AS_OF - timedelta(hours=4)


def _ctx_input(as_of):
    b = X.baseline_a()
    ctx = X.ctx(b, as_of=as_of)
    inp = projection.build_research_input(FIX, b, ctx.as_of,
                                          freshness=projection.Freshness(X.CUTOFF_A, None))  # fmt: skip
    return ctx, inp


def _reservation(kind, at, cfg=None, **kw):
    units = (
        pricing.INVESTIGATION_RESERVATION if kind == "research" else pricing.FACT_CHECK_RESERVATION
    )
    est, reserved = pricing.reservation_amounts(units)
    return budget.Reservation(kind, reserved, est, at, cfg or BudgetConfig(),
                              pricing.PRICING_VERSION, "openai", "gpt-6.2-sol", dict(units),
                              **kw)  # fmt: skip


def _reserved_run(repo, user, at):
    svc = ResearchService(repo)
    ctx, inp = _ctx_input(at - timedelta(minutes=1))
    run = svc.start_reserved(reservation=_reservation("research", at), user_id=user,
                             assistant="lucy", origin="button", context=ctx,
                             research_input=inp, provider={"provider": "openai", "model": "gpt-6.2-sol"},
                             requested_at=at)  # fmt: skip
    return svc, run


def _unreserved_run(repo, user, at, provider):
    svc = ResearchService(repo)
    ctx, inp = _ctx_input(at - timedelta(minutes=1))
    return svc, svc.start(user_id=user, assistant="lucy", origin="button", context=ctx,
                          research_input=inp, provider=provider, requested_at=at)  # fmt: skip


def _lookup(repo, user, at, svc):
    """A fact-check reservation (which reconciles abandoned runs first), then its
    not-sent settlement so the next fact-check is not refused as in flight."""
    lid = str(uuid.uuid4())
    repo.reserve_lookup(lid, _reservation("lookup", at), user_id=user, assistant="lucy",
                        reconcile=svc.seal_abandoned)  # fmt: skip
    repo.settle_lookup(lid, budget.settle(pricing, Decimal("0.15625"), Decimal("0.125"),
                                          operation="lookup", sent=False, usage=None,
                                          provider="openai", model="m", lookup_id=lid),
                       user_id=user, assistant="lucy", at=at)  # fmt: skip


@pytest.mark.parametrize("trigger", ["investigation", "fact_check", "maintenance"])
def test_boundary_719_not_abandoned_720_abandoned_at_the_sealed_reservation(trigger):
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, run = _reserved_run(repo, user, T0)

    def fire(at):
        if trigger == "investigation":
            with pytest.raises(budget.BudgetRefused) as e:
                _reserved_run(repo, user, at)
            return e.value.reason
        if trigger == "fact_check":
            _lookup(repo, user, at, svc)
            return "fact_check_reserved"
        return repo.reconcile_abandoned(at, BudgetConfig(), user_id=user,
                                        reconcile=svc.seal_abandoned)  # fmt: skip

    before = fire(T0 + timedelta(seconds=719))
    assert repo.get(run.id).status == "running"  # healthy: never abandoned before 720 s
    if trigger == "investigation":
        assert before == "investigation_running"  # a second investigation cannot bypass
    if trigger == "maintenance":
        assert before == []
    fire(T0 + timedelta(seconds=720)) if trigger != "investigation" else None
    if trigger == "investigation":  # at 720 s the next reservation reconciles, then proceeds
        _svc, second = _reserved_run(repo, user, T0 + timedelta(seconds=720))
        assert second.status == "running"
    done = repo.get(run.id)
    assert done.status == "failed" and done.record["failure"]["reason"] == "abandoned"
    (row,) = [x for x in repo.ledger if x["run_id"] == run.id]
    # the run's own sealed reservation: never the fact-check's 0.15625
    assert row["units"]["charge_basis"] == "abandoned" and row["cap_relevant_usd"] == D_RESERVED


def test_a_fact_check_never_prematurely_abandons_a_healthy_investigation():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, run = _reserved_run(repo, user, T0)
    for s in (1, 300, 600, 700, 719):
        _lookup(repo, user, T0 + timedelta(seconds=s, microseconds=1), svc)
        assert repo.get(run.id).status == "running"
    assert not [r for r in repo.ledger if r["run_id"] == run.id]


@pytest.mark.parametrize("trigger", ["investigation", "fact_check", "maintenance"])
def test_legacy_rows_are_reconciled_at_the_historical_reservation_whatever_the_trigger(trigger):
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, legacy = _unreserved_run(repo, user, T0, {"provider": "fake", "model": "scripted"})
    assert budget.classify_reservation(legacy.provider) == ("legacy", Decimal("0.60"))
    at = T0 + timedelta(seconds=720)
    if trigger == "investigation":
        _reserved_run(repo, user, at)
    elif trigger == "fact_check":
        _lookup(repo, user, at, svc)
    else:
        repo.reconcile_abandoned(at, BudgetConfig(), user_id=user, reconcile=svc.seal_abandoned)
    (row,) = [x for x in repo.ledger if x["run_id"] == legacy.id]
    assert row["cap_relevant_usd"] == Decimal("0.600000")  # never 0.775 or 0.15625


def test_r5_style_sealed_reservation_keeps_its_original_accounting():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, r5 = _unreserved_run(repo, user, T0, dict(R5_PROVIDER))
    assert budget.classify_reservation(r5.provider) == ("sealed", Decimal("0.600000"))
    s = repo.usage_summary(T0 + timedelta(seconds=1), BudgetConfig(), user_id=user)
    assert s["open_investigation_reservations"]["usd"] == Decimal("0.600000")
    assert c2a.programme_spend(repo, user, start=T0 - timedelta(days=1))[
        "open_reservations"]["usd"] == Decimal("0.600000")  # fmt: skip
    repo.reconcile_abandoned(T0 + timedelta(seconds=720), BudgetConfig(), user_id=user,
                             reconcile=svc.seal_abandoned)  # fmt: skip
    (row,) = [x for x in repo.ledger if x["run_id"] == r5.id]
    assert row["cap_relevant_usd"] == Decimal("0.600000")
    assert row["estimated_usd"] == Decimal("0.480000")
    assert svc.verify(r5.id) == []  # the sealed record still verifies


def test_settled_historical_values_are_never_revalued():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    repo._ledger_row(user, "lucy", "r5", "research", "openai", "gpt-6.2-sol",
                     {"kind": "settlement", "charge_basis": "reported", "reserved_usd": "0.600000",
                      "reported": {"openai_input": 61_769, "openai_output": 6000,
                                   "openai_web_search_call": 7}, "exceeded_reservation": False,
                      "pricing_version": "e8d3a6d993aa451e"},
                     Decimal("0.253538"), Decimal("1.25"), Decimal("0.316922"), T0)  # fmt: skip
    s = repo.usage_summary(T0, BudgetConfig(monthly_ceiling_usd=Decimal("10")), user_id=user)
    assert s["committed_usd"] == Decimal("0.316922")
    assert s["headroom_usd"] == Decimal("9.683078")
    prog = c2a.programme_spend(repo, user, start=T0 - timedelta(days=1))
    assert prog["cumulative_usd"] == Decimal("0.316922")
    # against the revised US$12 review threshold (the historical US$8 gave 7.683078,
    # as recorded at the time; that record is not rewritten)
    assert prog["remaining_to_review_threshold_usd"] == Decimal("11.683078")


@pytest.mark.parametrize("provider", [
    {"provider": "openai", "reserved_usd": "0.775000"},  # partial
    {"provider": "fake", "reserved_units": {"openai_output": 20_000}},  # partial
    {**R5_PROVIDER, "reserved_usd": "NaN"},
    {**R5_PROVIDER, "reserved_usd": "-0.60"},
    {**R5_PROVIDER, "reserved_usd": "0", "reserved_estimated_usd": "0"},  # zero reservation
    {**R5_PROVIDER, "reserved_usd": "not-a-number"},
    {**R5_PROVIDER, "reserved_units": {}},
    {**R5_PROVIDER, "reserved_estimated_usd": "0.90"},  # estimate above the reservation
    {"provider": "openai", "model": "gpt-6.2-sol"},  # a paid run without reservation metadata
])  # fmt: skip
def test_unknown_reservation_provenance_fails_closed(provider):
    with pytest.raises(budget.ReservationUnknown):
        budget.classify_reservation(provider)
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, bad = _unreserved_run(repo, user, T0, provider)
    for at in (T0 + timedelta(seconds=10), T0 + timedelta(seconds=720)):
        with pytest.raises(budget.ReservationUnknown):
            _reserved_run(repo, user, at)  # refused, never guessed
        with pytest.raises(budget.ReservationUnknown):
            _lookup(repo, user, at, svc)
        with pytest.raises(budget.ReservationUnknown):
            repo.usage_summary(at, BudgetConfig(), user_id=user)
    assert repo.get(bad.id).status == "running" and repo.ledger == []  # nothing written
    with pytest.raises(budget.ReservationUnknown):
        c2a.programme_spend(repo, user, start=T0 - timedelta(days=1))


def test_non_object_provider_metadata_fails_closed():
    with pytest.raises(budget.ReservationUnknown):
        budget.classify_reservation(["not", "an", "object"])
    # targeted correction A: missing or empty provider metadata is not legacy
    for missing in (None, {}):
        with pytest.raises(budget.ReservationUnknown):
            budget.classify_reservation(missing)


def test_new_candidate_d_investigations_seal_0775(store):
    rt, client, repo = runtime(store)
    good(client)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    p = r.run.record["provider"]
    assert (p["reserved_usd"], p["reserved_estimated_usd"]) == ("0.775000", "0.620000")
    assert p["reserved_units"] == pricing.INVESTIGATION_RESERVATION
    assert p["pricing_version"] == "e8d3a6d993aa451e"
    assert budget.classify_reservation(p) == ("sealed", D_RESERVED)


# ============================================================ U3: the exclusive final gate
@pytest.mark.parametrize("age", [10, 720, 3600])
def test_exclusive_reservation_refuses_any_running_row_and_never_reconciles_it(store, age):
    rt, client, repo = runtime(store)
    good(client)
    o = owner()
    _svc, old = _unreserved_run(repo, o.user_id, S.NOW - timedelta(seconds=age),
                                dict(R5_PROVIDER))  # fmt: skip
    r = investigate(rt, owner=o, fixture_id=S.FIX_A, exclusive=True)
    assert r.status == "refused" and r.reason == "running_research_present"
    assert repo.get(old.id).status == "running"  # not reconciled, even when stale
    assert repo.ledger == [] and client.responses.calls == [] and rt.workers.active == 0


def test_without_exclusive_a_stale_row_is_still_reconciled_as_before(store):
    rt, client, repo = runtime(store)
    good(client)
    o = owner()
    _svc, old = _unreserved_run(repo, o.user_id, S.NOW - timedelta(seconds=721),
                                dict(R5_PROVIDER))  # fmt: skip
    r = investigate(rt, owner=o, fixture_id=S.FIX_A)
    assert repo.get(old.id).status == "failed" and r.status == "completed"


def test_maintenance_reconcile_uses_sealed_reservations(store):
    clock = {"t": T0}
    rt, client, repo = runtime(store, clock=lambda: clock["t"])
    o = owner()
    _svc, old = _unreserved_run(repo, o.user_id, T0, dict(R5_PROVIDER))
    clock["t"] = T0 + timedelta(seconds=720)
    assert reconcile_abandoned(rt, owner=o) == [old.id]
    (row,) = repo.ledger
    assert row["cap_relevant_usd"] == Decimal("0.600000")


# ============================================================ C2a preflight and run gates (U3, U6)
@pytest.mark.parametrize("ceiling", [None, "", "abc", "9.99", "10.01", "50", "-10"])
def test_preflight_requires_exactly_the_c2a_ceiling(store, ceiling):
    from .test_c2a_runner import env

    d = make(store)
    p = pf(store, d, env=env(LUCY_MONTHLY_BUDGET_USD=ceiling))
    assert not p.ready
    assert not [c for c in p.checks if c.name.startswith("budget: application ceiling exactly")][
        0].ok  # fmt: skip


def test_preflight_accepts_exactly_10_and_the_candidate_d_reservation(store):
    d = make(store)
    p = pf(store, d)
    assert p.ready
    assert p.facts["configuration"]["reservation_usd"] == D_RESERVED
    assert not pf(store, d, approved_reservation_usd="0.774").ready
    assert pf(store, d, approved_reservation_usd="0.775").ready


def test_preflight_refuses_a_running_row_and_unknown_provenance(store):
    d = make(store)
    _unreserved_run(d.repo, d.owner.user_id, T0, dict(R5_PROVIDER))
    p = pf(store, d)
    assert not p.ready and not [c for c in p.checks if c.name == c2a.RUNNING_CHECK][0].ok
    d2 = make(store)
    _unreserved_run(d2.repo, d2.owner.user_id, T0, {"provider": "openai", "reserved_usd": "1"})
    p2 = pf(store, d2)
    assert not p2.ready and "budget: every running research reservation can be established" in {
        c.name for c in p2.checks if not c.ok}  # fmt: skip


def test_preflight_refuses_when_the_configuration_drifts(store, monkeypatch):
    d = make(store)
    monkeypatch.setattr(
        pricing,
        "INVESTIGATION_RESERVATION",
        {**pricing.INVESTIGATION_RESERVATION, "openai_output": 6000},
    )
    p = pf(store, d)
    assert not p.ready and not [c for c in p.checks if c.name == c2a.CONFIG_CHECK][0].ok


def test_programme_checks_use_the_candidate_d_reservation(store):
    d = make(store)
    user = d.owner.user_id
    at = S.NOW - timedelta(hours=1)
    d.repo._ledger_row(user, "lucy", None, "research", "openai", "m",
                       {"kind": "settlement"}, Decimal("5.8"), Decimal("1.25"),
                       Decimal("7.25"), at)  # fmt: skip
    # 7.25 + 0.775 = 8.025: past the historical US$8 stop, inside the revised US$12
    p = pf(store, d)
    assert p.ready and p.facts["c2_programme_before"]["review_threshold_usd"] == Decimal("12.00")
    assert not [c for c in p.checks if not c.ok]


def _run(store, d, tmp_path, p, **kw):
    return c2a.run_one(runtime=d.runtime, owner=d.owner, fixture_id=S.FIX_A,
                       confirm="Liverpool v Chelsea", preflight_result=p, out_dir=tmp_path,
                       expected=expected_from(p), probe_ledger=lambda: LEDGER,
                       probe_role=lambda: ROLE_OK, **kw)  # fmt: skip


def test_final_gate_refuses_a_running_row_created_after_preflight(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    assert p.ready
    _unreserved_run(
        d.repo, d.owner.user_id, S.NOW - timedelta(seconds=30), dict(R5_PROVIDER)
    )  # appears after review
    with pytest.raises(c2a.C2aRefused, match="running research row"):
        _run(store, d, tmp_path, p)
    assert not (tmp_path / c2a.RUN_LOCK).exists()  # refused before the lock and reservation
    assert d.client.responses.calls == [] and [r for r in d.repo.ledger] == []


def test_final_gate_under_the_lock_refuses_a_row_racing_the_pre_lock_check(store, tmp_path,
                                                                          monkeypatch):  # fmt: skip
    d = make(store)
    p = pf(store, d)
    assert p.ready
    monkeypatch.setattr(c2a, "_final_running_gate", lambda rt, o: None)  # pre-lock check passes
    _unreserved_run(
        d.repo, d.owner.user_id, S.NOW - timedelta(seconds=30), dict(R5_PROVIDER)
    )  # the race
    rep = _run(store, d, tmp_path, p)
    assert (rep["outcome"]["service_status"], rep["outcome"]["reason"]) == (
        "refused", "running_research_present")  # fmt: skip
    assert d.client.responses.calls == [] and not [
        r for r in d.repo.ledger if r["units"].get("kind") == "settlement"]  # fmt: skip


def test_run_refuses_a_runtime_whose_configuration_drifted(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    d.runtime.config = BudgetConfig(monthly_ceiling_usd=Decimal("10"), abandon_after_s=300)
    with pytest.raises(c2a.C2aRefused, match="configuration"):
        _run(store, d, tmp_path, p)
    assert d.client.responses.calls == [] and not (tmp_path / c2a.RUN_LOCK).exists()


def test_run_refuses_a_ceiling_other_than_10(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    p.facts["application_ledger_before"]["ceiling_usd"] = "11"
    d.runtime.config = BudgetConfig(monthly_ceiling_usd=Decimal("11"))
    with pytest.raises(c2a.C2aRefused, match="exactly US\\$10"):
        _run(store, d, tmp_path, p)


def test_successful_candidate_d_run_seals_and_reports_0775(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    script(d, usage={"input_tokens": 52_000, "output_tokens": 9000,
                     "output_tokens_details": {"reasoning_tokens": 2600}})  # fmt: skip
    rep = _run(store, d, tmp_path, p)
    assert rep["configuration"]["max_output_tokens"] == 20_000
    assert str(rep["configuration"]["reservation_usd"]) == "0.775000"
    assert rep["outcome"]["service_status"] == "completed"
    (run_row,) = [r for r in d.repo._rows.values()]
    assert run_row.provider["reserved_usd"] == "0.775000"
    assert AUTH_OK["ok"] is True


def test_open_candidate_d_and_r5_rows_each_count_their_own_sealed_reservation():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    _reserved_run(repo, user, T0)  # Candidate D: sealed 0.775
    ctx_other, inp = _ctx_input(T0 - timedelta(minutes=2))
    other = ResearchService(repo)._new_run(
        user_id=user, assistant="lucy", origin="button", context=ctx_other,
        research_input=inp, provider=dict(R5_PROVIDER), requested_at=T0)  # fmt: skip
    repo.insert(other)  # an R5-era row (sealed 0.60) alongside it
    prog = c2a.programme_spend(repo, user, start=T0 - timedelta(days=1))
    assert prog["open_reservations"] == {"count": 2, "usd": Decimal("1.375000")}
    s = repo.usage_summary(T0 + timedelta(seconds=1), BudgetConfig(), user_id=user)
    assert s["open_investigation_reservations"]["usd"] == Decimal("1.375000")


def test_an_unknown_row_refuses_before_any_stale_row_is_finalised():
    """In memory as in PostgreSQL: every due row is classified before anything is
    written, so a stale legacy row is not settled when another row is unknown."""
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, legacy = _unreserved_run(repo, user, T0, {"provider": "fake"})
    ctx, inp = _ctx_input(T0)
    bad = svc._new_run(user_id=user, assistant="lucy", origin="button", context=ctx,
                       research_input=inp, provider={"provider": "openai", "reserved_usd": "1"},
                       requested_at=T0 + timedelta(seconds=1))  # fmt: skip
    repo.insert(bad)
    with pytest.raises(budget.ReservationUnknown):
        repo.reconcile_abandoned(T0 + timedelta(seconds=900), BudgetConfig(), user_id=user,
                                 reconcile=svc.seal_abandoned)  # fmt: skip
    assert repo.get(legacy.id).status == "running" and repo.ledger == []
