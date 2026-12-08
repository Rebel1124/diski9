"""CP9.5-B: budget arithmetic and periods, bounded provider workers (deadline,
cancellation, stream closure, capacity), and the OpenAI adapter's request contract.
Offline: scripted fake clients only; no network, no openai import."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from diski9.match_research import budget
from diski9.match_research.leakage import BLOCKED_DOMAINS
from diski9.match_research.provider import ProviderFailure, ProviderRequest
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    InputTooLarge,
    OpenAIResponsesProvider,
    build_client,
)
from diski9.research_providers.workers import CancelToken, ProviderBusy, ProviderWorkers

from .research_fakes import (
    CONSULTED_URL,
    APIConnectionError,
    BadRequestError,
    FakeClient,
    FakeStream,
    final_response,
    stream_events,
)

CFG = budget.BudgetConfig()
T = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


# ============================================================ pricing and settlement
def test_reservation_amounts_and_pricing_version():
    # CP9.5-C2a Candidate D: 150k input + 20,000 output + 12 searches, x1.25
    assert pricing.INVESTIGATION_RESERVATION == {
        "openai_input": 150_000,
        "openai_output": 20_000,
        "openai_web_search_call": 12,
    }
    assert pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION) == (
        Decimal("0.620000"), Decimal("0.775000"))  # fmt: skip
    # the formula itself is unchanged: the R5-era units still give exactly 0.60
    assert pricing.reservation_amounts({"openai_input": 150_000, "openai_output": 6000,
                                        "openai_web_search_call": 12}) == (
        Decimal("0.480000"), Decimal("0.600000"))  # fmt: skip
    # PRICING_VERSION covers prices and the safety factor only: unchanged by units
    assert pricing.PRICING_VERSION == "e8d3a6d993aa451e"
    assert pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION) == (
        Decimal("0.125000"), Decimal("0.156250"))  # fmt: skip
    assert Decimal("1.25") == pricing.SAFETY_FACTOR and len(pricing.PRICING_VERSION) == 16
    with pytest.raises(ValueError):
        pricing.estimate({"unknown_unit": 1})


def _settle(**kw):
    base = dict(operation="research", sent=True, usage=None, provider="openai", model="m")
    return budget.settle(pricing, Decimal("0.6"), Decimal("0.48"), **(base | kw))


def test_settlement_matrix():
    rep = _settle(usage={"openai_input": 10_000, "openai_output": 1000})
    assert (rep.charge_basis, rep.estimated_usd, rep.cap_relevant_usd) == (
        "reported", Decimal("0.030000"), Decimal("0.037500"))  # fmt: skip
    unrep = _settle()
    assert (unrep.charge_basis, unrep.cap_relevant_usd) == ("unreported_reservation",
                                                            Decimal("0.600000"))  # fmt: skip
    ns = _settle(sent=False)
    assert (ns.charge_basis, ns.cap_relevant_usd, ns.estimated_usd) == ("not_sent", 0, 0)
    ab = _settle(abandoned=True)
    assert (ab.charge_basis, ab.cap_relevant_usd) == ("abandoned", Decimal("0.600000"))
    over = _settle(usage={"openai_input": 400_000, "openai_output": 6000,
                          "openai_web_search_call": 12})  # fmt: skip
    assert over.exceeded_reservation and over.cap_relevant_usd == Decimal("1.225000")


def test_fact_check_settlement_only_charges_above_the_precharge():
    small = budget.settle(pricing, Decimal("0.15625"), Decimal("0.125"), operation="lookup",
                          sent=True, usage={"openai_input": 5000}, provider="o", model="m",
                          lookup_id="L")  # fmt: skip
    assert small.cap_relevant_usd == 0 and small.estimated_usd == Decimal("0.010000")
    big = budget.settle(pricing, Decimal("0.15625"), Decimal("0.125"), operation="lookup",
                        sent=True, usage={"openai_input": 100_000}, provider="o", model="m",
                        lookup_id="L")  # fmt: skip
    assert big.exceeded_reservation and big.cap_relevant_usd == Decimal("0.093750")
    assert (
        budget.settle(
            pricing,
            Decimal("0.15625"),
            Decimal("0.125"),
            operation="lookup",
            sent=True,
            usage=None,
            provider="o",
            model="m",
        ).cap_relevant_usd
        == 0
    )


def test_check_refusals():
    r = budget.Reservation("research", Decimal("0.6"), Decimal("0.48"), T, CFG, "v", "o", "m")
    budget.check(budget.BudgetState(), r)
    for state, reason in (
        (budget.BudgetState(running_investigations=1), "investigation_running"),
        (budget.BudgetState(investigations_today=15), "daily_limit"),
        (budget.BudgetState(month_cap_used=Decimal("49.5")), "budget"),
        (budget.BudgetState(month_cap_used=Decimal("49"), open_reserved=Decimal("0.5")), "budget"),
    ):
        with pytest.raises(budget.BudgetRefused) as e:
            budget.check(state, r)
        assert e.value.reason == reason
    lk = budget.Reservation("lookup", Decimal("0.16"), Decimal("0.13"), T, CFG, "v", "o", "m")
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(budget.BudgetState(inflight_fact_checks=1), lk)
    assert e.value.reason == "fact_check_running"
    with pytest.raises(budget.BudgetRefused):
        budget.check(budget.BudgetState(fact_checks_today=40), lk)


def test_periods_use_johannesburg_day_and_month():
    late = datetime(2026, 11, 30, 21, 59, tzinfo=UTC)  # 23:59 SAST, 30 Nov
    nxt = datetime(2026, 11, 30, 22, 0, tzinfo=UTC)  # 00:00 SAST, 1 Dec
    p1, p2 = budget.periods(late, CFG.timezone), budget.periods(nxt, CFG.timezone)
    assert p1.month_start.month == 11 and p2.month_start.month == 12
    assert p1.day_end == p2.day_start and p2.month_start == p1.month_end
    with pytest.raises(ValueError):
        budget.periods(datetime(2026, 1, 1), CFG.timezone)


def test_config_defaults_and_env(monkeypatch):
    assert (CFG.monthly_ceiling_usd, CFG.daily_investigations, CFG.daily_fact_checks,
            CFG.max_running_investigations, CFG.max_inflight_fact_checks,
            CFG.abandon_after_s) == (Decimal("50"), 15, 40, 1, 1, 720)  # fmt: skip
    # derived (deadline 600 + grace 120), never read from the environment
    monkeypatch.setenv("LUCY_DAILY_INVESTIGATIONS", "3")
    monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", "10")
    monkeypatch.setenv("LUCY_ABANDON_AFTER_S", "300")  # not a recognised setting
    c = budget.BudgetConfig.from_env()
    assert (c.daily_investigations, c.monthly_ceiling_usd) == (3, Decimal("10"))
    assert c.abandon_after_s == 720


# ============================================================ bounded workers
def _wait(pred, timeout=3.0):
    t0 = time.monotonic()
    while not pred():
        if time.monotonic() - t0 > timeout:
            return False
        time.sleep(0.01)
    return True


def test_deadline_holds_when_no_event_ever_arrives():
    pool = ProviderWorkers(2, poll_s=0.01)
    stream = FakeStream([], stall=True)

    def call(h):
        h.mark_sent()
        h.register_closer(stream.close)
        return list(stream)

    t0 = time.monotonic()
    out = pool.acquire().run(call, deadline_s=0.2)
    assert out.status == "timeout" and time.monotonic() - t0 < 1.0 and out.handle.sent
    assert _wait(lambda: pool.active == 0)  # slot released once the worker really stops
    assert stream.close_calls >= 1


def test_slow_drip_without_complete_events_times_out():
    pool = ProviderWorkers(1, poll_s=0.01)
    stream = FakeStream([], drip=0.02)

    def call(h):
        h.register_closer(stream.close)
        return list(stream)

    out = pool.acquire().run(call, deadline_s=0.15)
    assert out.status == "timeout"
    assert _wait(lambda: pool.active == 0)


def test_cancellation_during_connection_and_during_reading():
    pool = ProviderWorkers(2, poll_s=0.01)
    connecting = threading.Event()
    release = threading.Event()

    def blocked_connect(h):  # create() never returns (no closer registered yet)
        h.mark_sent()
        connecting.set()
        release.wait(5)
        return "late"

    tok = CancelToken()
    threading.Timer(0.05, tok.cancel).start()
    out = pool.acquire().run(blocked_connect, deadline_s=5, cancel=tok)
    assert out.status == "cancelled" and out.value is None
    assert pool.active == 1  # capacity held while the worker still runs
    release.set()
    assert _wait(lambda: pool.active == 0)

    stream = FakeStream(stream_events(final_response({})), delay=0.05)

    def reading(h):
        h.register_closer(stream.close)
        return list(stream)

    tok2 = CancelToken()
    threading.Timer(0.07, tok2.cancel).start()
    assert pool.acquire().run(reading, deadline_s=5, cancel=tok2).status == "cancelled"
    assert _wait(lambda: pool.active == 0)


def test_cancel_before_start_sends_nothing():
    pool = ProviderWorkers(1)
    tok = CancelToken()
    tok.cancel()
    calls = []
    out = pool.acquire().run(lambda h: calls.append(1), deadline_s=1, cancel=tok)
    assert out.status == "cancelled" and not out.handle.sent and calls == []
    assert pool.active == 0


def test_blocked_close_never_blocks_the_caller_and_keeps_capacity():
    pool = ProviderWorkers(1, poll_s=0.01)
    gate = threading.Event()
    stream = FakeStream([], stall=True, close_blocks=gate)

    def call(h):
        h.register_closer(stream.close)
        return list(stream)

    t0 = time.monotonic()
    out = pool.acquire().run(call, deadline_s=0.1)
    assert out.status == "timeout" and time.monotonic() - t0 < 1.0
    time.sleep(0.1)
    with pytest.raises(ProviderBusy):  # the slot stays held while close is blocked
        pool.acquire()
    gate.set()
    stream.closed.set()
    assert _wait(lambda: pool.active == 0)
    pool.acquire().release_unused()


def test_repeated_timeouts_cannot_accumulate_threads():
    pool = ProviderWorkers(2, poll_s=0.01)
    gate = threading.Event()
    started = 0
    busy = 0
    for _ in range(10):
        try:
            slot = pool.acquire()
        except ProviderBusy:
            busy += 1
            continue
        started += 1
        slot.run(lambda h: gate.wait(5), deadline_s=0.05)
    assert started == 2 and busy == 8
    assert pool.active == 2 and pool.live_threads <= 4  # two workers (+ closers)
    gate.set()
    assert _wait(lambda: pool.active == 0 and pool.live_threads == 0)


def test_late_result_is_discarded():
    pool = ProviderWorkers(1, poll_s=0.01)
    gate = threading.Event()
    box = {}

    def call(h):
        gate.wait(5)
        box["done"] = True
        return "late result"

    out = pool.acquire().run(call, deadline_s=0.05)
    gate.set()
    assert _wait(lambda: pool.active == 0) and box["done"]
    assert out.status == "timeout" and out.value is None


def test_worker_failure_is_reported_not_raised():
    pool = ProviderWorkers(1)

    def boom(h):
        raise RuntimeError("x")

    out = pool.acquire().run(boom, deadline_s=1)
    assert out.status == "failed" and isinstance(out.error, RuntimeError)


# ============================================================ adapter request contract
def request():
    return ProviderRequest("methodology text", {"fixture": {"fixture_id": 1}}, {"type": "object"},
                           "f" * 64)  # fmt: skip


def test_investigation_request_is_exactly_the_approved_one():
    client = FakeClient(FakeStream(stream_events(final_response({"ok": 1}))))
    p = OpenAIResponsesProvider(client, INVESTIGATION)
    res = p.research(request())
    (payload,) = client.responses.calls
    assert set(payload) == {"model", "instructions", "input", "tools", "include", "text",
                            "max_output_tokens", "max_tool_calls", "store", "service_tier",
                            "stream"}  # fmt: skip
    assert payload["model"] == "gpt-6.2-sol" and payload["service_tier"] == "default"
    assert "reasoning" not in payload  # default reasoning
    assert (payload["max_tool_calls"], payload["max_output_tokens"]) == (12, 20_000)
    assert payload["store"] is False and payload["stream"] is True
    assert payload["include"] == ["web_search_call.action.sources"]
    (tool,) = payload["tools"]
    assert tool["type"] == "web_search" and tool["search_context_size"] == "medium"
    assert tool["filters"]["blocked_domains"] == list(BLOCKED_DOMAINS)
    assert payload["text"]["format"]["strict"] is True
    assert payload["instructions"] == "methodology text"
    assert all(o["max_retries"] == 0 for o in client.options)
    assert res.output == {"ok": 1} and res.grounding.basis(CONSULTED_URL) == "consulted"
    assert res.usage["openai_input"] == 19_000 and res.usage["openai_cached_input"] == 1000


def test_fact_check_settings():
    client = FakeClient(final_response({"status": "verified"}))
    p = OpenAIResponsesProvider(client, FACT_CHECK)
    p.lookup("Who leads the Betway Premiership?")
    (payload,) = client.responses.calls
    assert payload["reasoning"] == {"effort": "low"} and payload["stream"] is False
    assert (payload["max_tool_calls"], payload["max_output_tokens"]) == (3, 1500)
    assert payload["store"] is False and FACT_CHECK.deadline_s == 45
    assert INVESTIGATION.deadline_s == 600  # Candidate D; the fact-check keeps 45 s
    timeout = client.options[0]["timeout"]
    assert getattr(timeout, "read", None) == 45 and getattr(timeout, "connect", None) == 10


def test_blocked_domain_rejection_fails_without_resend():
    client = FakeClient(BadRequestError())
    with pytest.raises(ProviderFailure) as e:
        OpenAIResponsesProvider(client, INVESTIGATION).research(request())
    assert e.value.reason == "http_400" and len(client.responses.calls) == 1
    assert "blocked_domains" not in str(e.value) and "private" not in str(e.value)


@pytest.mark.parametrize(
    "item, reason",
    [
        (APIConnectionError(), "connection_error"),
        (FakeStream([{"type": "response.created"}]), "stream_ended"),
        (FakeStream([{"type": "response.incomplete", "response": {
            "incomplete_details": {"reason": "max_output_tokens"}, "usage": {
                "input_tokens": 5, "output_tokens": 6000}}}]), "incomplete:max_output_tokens"),
        (FakeStream([{"type": "response.failed", "response": {"error": {"code": "server"}}}]),
         "provider_failed:server"),
    ],
)  # fmt: skip
def test_failures_are_classified_once(item, reason):
    client = FakeClient(item)
    with pytest.raises(ProviderFailure) as e:
        OpenAIResponsesProvider(client, INVESTIGATION).research(request())
    assert e.value.reason == reason and len(client.responses.calls) == 1
    if reason.startswith("incomplete"):
        assert e.value.usage["openai_output"] == 6000  # reported usage kept for settlement


def test_invalid_json_and_missing_output():
    for out, reason in (("not json", "invalid_json"), ("", "no_output")):
        client = FakeClient(FakeStream(stream_events(final_response(out))))
        with pytest.raises(ProviderFailure) as e:
            OpenAIResponsesProvider(client, INVESTIGATION).research(request())
        assert e.value.reason == reason


def test_pre_send_input_budget():
    p = OpenAIResponsesProvider(FakeClient(), INVESTIGATION)
    big = ProviderRequest("m", {"x": "y" * 130_000}, {}, "f" * 64)
    with pytest.raises(InputTooLarge):
        p.check_input(big)
    with pytest.raises(InputTooLarge):
        p.research(big)
    assert p.client.responses.calls == []


def test_grounding_metadata_parsed_from_actions_and_annotations():
    resp = final_response({}, urls=("https://a.example/x",), annotations=("https://b.example/y",),
                          opened=("https://c.example/z",))  # fmt: skip
    client = FakeClient(FakeStream(stream_events(resp)))
    g = OpenAIResponsesProvider(client, INVESTIGATION).research(request()).grounding
    assert g.metadata_status == "reported"
    assert g.basis("https://c.example/z") == "consulted"
    assert g.basis("https://b.example/y") == "annotated"
    missing = final_response({}, sources_missing=True)
    g2 = OpenAIResponsesProvider(FakeClient(FakeStream(stream_events(missing))),
                                 INVESTIGATION).research(request()).grounding  # fmt: skip
    assert g2.metadata_status == "unavailable"


def test_build_client_requires_key_and_openai_is_lazy(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        build_client()
    code = ("import sys, diski9.research_service.investigate, diski9.research_service.fact_check,"
            " diski9.research_service.reuse, diski9.research_providers.openai_responses;"
            " print('openai' in sys.modules)")  # fmt: skip
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"  # the optional SDK is never imported by default
