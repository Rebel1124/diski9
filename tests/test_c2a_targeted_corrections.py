"""CP9.5-C2a Candidate D targeted corrections (offline; no network, no provider call).

* A: historical reservation classification fails closed unless a running row is a valid
  sealed record or a recognised offline legacy row; sealed settlement metadata is
  validated under the historical contract, never against Candidate D's values;
* B/E3: dispatch commitment, the final application entry check, SDK invocation, network
  transmission and provider processing are distinct; a deadline or stop observed by the
  final check refuses SDK invocation while settlement stays conservative (a window after
  that check remains and is not claimed to be closed);
* C: mixed-age reconciliation (a valid stale row with a younger malformed row) refuses
  with no partial mutation, whichever operation triggers it;
* programme: the revised US$12 review threshold and US$15 programme ceiling (owner
  decision, 8 Dec 2026) and the unchanged independent controls.

Owner scoping on PostgreSQL (D) is in ``tests/backend/test_backend_c2a_candidate_d.py``.
"""

from __future__ import annotations

import socket
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research import budget
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.match_research.provider import ProviderFailure
from diski9.research_eval import c2a, dry_run, programme
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import FACT_CHECK, INVESTIGATION
from diski9.research_providers.workers import CancelToken, ExecutionHandle
from diski9.research_service.fact_check import fact_check
from diski9.research_service.investigate import investigate, reconcile_abandoned

from . import football_tools_store as S
from .research_fakes import FakeClient
from .test_c2a_candidate_d import (
    D_RESERVED,
    R5_PROVIDER,
    T0,
    Mono,
    _lookup,
    _reserved_run,
    _unreserved_run,
    good,
    owner,
    runtime,
    settlements,
)
from .test_c2a_runner import failed, make, pf

D_PROVIDER = {
    "provider": "openai", "model": "gpt-6.2-sol", "settings": {"kind": "investigation"},
    "reserved_usd": "0.775000", "reserved_estimated_usd": "0.620000", "safety_factor": "1.25",
    "pricing_version": pricing.PRICING_VERSION,
    "reserved_units": dict(pricing.INVESTIGATION_RESERVATION),
}  # fmt: skip


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("cand_d_corr") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


# ============================================================ A: classification
@pytest.mark.parametrize("provider", [
    {"provider": "fake"},
    {"provider": "fake", "model": "scripted"},
    {"provider": "fake", "model": "fake-model", "settings": {}},
])  # fmt: skip
def test_recognised_offline_rows_are_legacy_at_the_historical_060(provider):
    r = budget.reservation_record(provider)
    assert (r.kind, r.reserved_usd) == ("legacy", Decimal("0.60"))
    s = budget.abandoned_settlement(provider)
    assert (s.cap_relevant_usd, s.estimated_usd, s.safety_factor) == (
        Decimal("0.600000"), Decimal("0.480000"), Decimal("1.25"))  # fmt: skip
    assert s.provider == "fake"


def test_r5_style_sealed_record_keeps_its_own_metadata():
    r = budget.reservation_record(dict(R5_PROVIDER))
    assert (r.kind, r.reserved_usd, r.estimated_usd) == ("sealed", Decimal("0.600000"),
                                                         Decimal("0.480000"))  # fmt: skip
    s = budget.abandoned_settlement(dict(R5_PROVIDER))
    assert (s.cap_relevant_usd, s.estimated_usd, s.pricing_version, s.model) == (
        Decimal("0.600000"), Decimal("0.480000"), "e8d3a6d993aa451e", "gpt-6.2-sol")  # fmt: skip
    # R5's 6,000 output units are valid under the historical contract (never compared
    # with Candidate D's 20,000)
    assert R5_PROVIDER["reserved_units"]["openai_output"] == 6000


def test_candidate_d_sealed_record():
    r = budget.reservation_record(dict(D_PROVIDER))
    assert (r.kind, r.reserved_usd, r.estimated_usd) == ("sealed", D_RESERVED, Decimal("0.62"))


def test_historical_unit_names_are_the_pinned_price_table():
    assert set(pricing.PRICES) == budget.RESERVATION_UNIT_NAMES
    assert pricing.PRICING_VERSION == "e8d3a6d993aa451e"


# ============================================================ E1: historical pricing contract
def test_the_historical_contract_is_the_cp95b_price_table():
    """The only recognised contract is the one table used since CP9.5-B: its prices and
    safety factor hash to its version exactly as ``pricing.PRICING_VERSION`` is derived."""
    import hashlib
    import json

    assert list(budget.HISTORICAL_PRICING_CONTRACTS) == ["e8d3a6d993aa451e"]
    prices, sf = budget.HISTORICAL_PRICING_CONTRACTS["e8d3a6d993aa451e"]
    digest = hashlib.sha256(json.dumps({k: str(v) for k, v in prices.items()} | {"sf": str(sf)},
                                       sort_keys=True).encode()).hexdigest()[:16]  # fmt: skip
    assert digest == "e8d3a6d993aa451e" == pricing.PRICING_VERSION
    assert prices == pricing.PRICES and sf == pricing.SAFETY_FACTOR
    assert set(prices) == budget.RESERVATION_UNIT_NAMES


def test_r5_and_candidate_d_reconcile_to_the_contract_and_stay_as_sealed():
    for prov, est, res in ((R5_PROVIDER, "0.480000", "0.600000"),
                           (D_PROVIDER, "0.620000", "0.775000")):  # fmt: skip
        r = budget.reservation_record(dict(prov))
        # the sealed values are returned as sealed (validation never revalues them)
        assert (str(r.estimated_usd), str(r.reserved_usd)) == (est, res)
        assert r.kind == "sealed" and r.safety_factor == Decimal("1.25")
    # R5's recorded settlement is untouched by classification
    assert budget.abandoned_settlement(dict(R5_PROVIDER)).cap_relevant_usd == Decimal("0.600000")


def test_contract_rounding_is_the_original_half_even_6dp():
    # 1 cached-input unit adds US$0.0000001: below the 6 dp rounding of both amounts, so
    # R5's sealed amounts still reconcile (the original rounding, not a tolerance)
    prov = {**R5_PROVIDER, "reserved_units": {**R5_PROVIDER["reserved_units"],
                                              "openai_cached_input": 1}}  # fmt: skip
    assert budget.reservation_record(prov).reserved_usd == Decimal("0.600000")
    # 10 cached units add US$0.000001 to the estimate: it no longer reconciles
    prov = {**R5_PROVIDER, "reserved_units": {**R5_PROVIDER["reserved_units"],
                                              "openai_cached_input": 10}}  # fmt: skip
    with pytest.raises(budget.ReservationUnknown):
        budget.reservation_record(prov)


BAD_PROVENANCE = [
    # E1: recognised historical pricing contract and exact reconciliation
    (
        {**R5_PROVIDER, "pricing_version": "0123456789abcdef"},
        "unknown valid-format pricing version",
    ),
    ({**D_PROVIDER, "pricing_version": "ffffffffffffffff"}, "unknown version on a D record"),
    (
        {**R5_PROVIDER, "reserved_units": dict(pricing.INVESTIGATION_RESERVATION)},
        "valid units inconsistent with the sealed estimate (D units on R5 amounts)",
    ),
    (
        {**D_PROVIDER, "reserved_units": dict(R5_PROVIDER["reserved_units"])},
        "valid units inconsistent with the sealed estimate (R5 units on D amounts)",
    ),
    (
        {
            **R5_PROVIDER,
            "reserved_units": {
                "openai_input": 150_000,
                "openai_output": 6000,
                "openai_web_search_call": 11,
            },
        },
        "one search short",
    ),
    (
        {**R5_PROVIDER, "safety_factor": "1.30", "reserved_usd": "0.624000"},
        "inconsistent historical safety factor (self-consistent amounts)",
    ),
    ({**R5_PROVIDER, "reserved_usd": "0.600001"}, "reservation off by one micro-dollar"),
    ({**R5_PROVIDER, "reserved_estimated_usd": "0.480001"}, "estimate off by one micro-dollar"),
    # quantities of the right value but the wrong type would otherwise reconcile
    (
        {
            **R5_PROVIDER,
            "reserved_units": {**R5_PROVIDER["reserved_units"], "openai_input": "150000"},
        },
        "string quantity that would reconcile",
    ),
    (
        {
            **R5_PROVIDER,
            "reserved_units": {**R5_PROVIDER["reserved_units"], "openai_input": 150000.0},
        },
        "float quantity that would reconcile",
    ),
    # E1: extreme finite decimals fail closed
    ({**R5_PROVIDER, "reserved_usd": "1E+999999"}, "extreme reservation"),
    ({**R5_PROVIDER, "reserved_estimated_usd": "1E-999999"}, "extreme small estimate"),
    ({**R5_PROVIDER, "safety_factor": "1E+999999"}, "extreme safety factor"),
    ({**R5_PROVIDER, "reserved_usd": "9" * 60}, "60-digit reservation"),
    ({**R5_PROVIDER, "reserved_units": {"openai_output": 10**50}}, "quantity beyond precision"),
    ({**R5_PROVIDER, "reserved_units": {"openai_input": 10**4000}}, "4,000-digit quantity"),
    # missing or empty provider metadata, missing or unrecognised identity
    (None, "missing"),
    ({}, "missing"),
    ({"model": "scripted"}, "missing identity"),
    ({"provider": None, "model": "m"}, "missing identity"),
    ({"provider": "", "model": "m"}, "empty identity"),
    ({"provider": "anthropic", "model": "m"}, "unrecognised identity"),
    ({"provider": "OpenAI", "model": "m"}, "unrecognised identity (case)"),
    ({"provider": "x"}, "unrecognised identity"),
    ({**R5_PROVIDER, "provider": "mystery"}, "sealed metadata, unrecognised identity"),
    ({k: v for k, v in R5_PROVIDER.items() if k != "provider"}, "sealed, no identity"),
    ({"provider": "openai", "model": "gpt-6.2-sol"}, "paid row without metadata"),
    # partial sealing metadata (including on an offline identity)
    ({"provider": "fake", "safety_factor": "1.25"}, "offline row, partial metadata"),
    ({k: v for k, v in R5_PROVIDER.items() if k != "safety_factor"}, "no safety factor"),
    ({k: v for k, v in R5_PROVIDER.items() if k != "pricing_version"}, "no pricing version"),
    # malformed reservation units
    ({**R5_PROVIDER, "reserved_units": {"bogus_unit": 10}}, "unknown unit name"),
    ({**R5_PROVIDER, "reserved_units": {"openai_output": -1}}, "negative quantity"),
    ({**R5_PROVIDER, "reserved_units": {"openai_output": 6000.5}}, "non-integer quantity"),
    ({**R5_PROVIDER, "reserved_units": {"openai_output": "6000"}}, "string quantity"),
    ({**R5_PROVIDER, "reserved_units": {"openai_output": True}}, "boolean quantity"),
    ({**R5_PROVIDER, "reserved_units": {"openai_output": 0}}, "reserves nothing"),
    ({**R5_PROVIDER, "reserved_units": [["openai_output", 6000]]}, "units not an object"),
    # invalid settlement metadata
    ({**R5_PROVIDER, "safety_factor": "abc"}, "safety factor not a number"),
    ({**R5_PROVIDER, "safety_factor": "NaN"}, "safety factor NaN"),
    ({**R5_PROVIDER, "safety_factor": "0.5"}, "safety factor below 1"),
    # below 1 yet consistent with estimate == reservation: only the sf >= 1 rule refuses it
    (
        {**R5_PROVIDER, "reserved_estimated_usd": "0.600000", "safety_factor": "0.9999999"},
        "safety factor just below 1, otherwise consistent",
    ),
    ({**R5_PROVIDER, "safety_factor": True}, "safety factor boolean"),
    ({**R5_PROVIDER, "safety_factor": "2"}, "estimate x safety factor != reservation"),
    ({**R5_PROVIDER, "reserved_estimated_usd": "0.40"}, "estimate inconsistent"),
    ({**R5_PROVIDER, "pricing_version": "v1"}, "pricing version not 16-hex"),
    ({**R5_PROVIDER, "pricing_version": 123}, "pricing version not a string"),
    ({**R5_PROVIDER, "pricing_version": "E8D3A6D993AA451E"}, "pricing version upper case"),
    ({k: v for k, v in R5_PROVIDER.items() if k != "model"}, "sealed row without a model"),
    ({**R5_PROVIDER, "model": ""}, "empty model"),
    ({**R5_PROVIDER, "model": 7}, "non-string model"),
    ({"provider": "fake", "model": 7}, "offline row, non-string model"),
]


@pytest.mark.parametrize("provider,why", BAD_PROVENANCE, ids=[w for _, w in BAD_PROVENANCE])
def test_unknown_or_malformed_provenance_fails_closed(provider, why):
    with pytest.raises(budget.ReservationUnknown):
        budget.reservation_record(provider)
    with pytest.raises(budget.ReservationUnknown):
        budget.abandoned_settlement(provider)  # never a guessed or invalid settlement
    with pytest.raises(budget.ReservationUnknown):
        budget.open_reserved([provider])


@pytest.mark.parametrize("provider", [
    "openai", 0, 1.5, ["provider", "fake"], {"provider": ["fake"]},
    {"provider": "openai", "reserved_usd": object(), "reserved_estimated_usd": None,
     "reserved_units": None, "safety_factor": {}, "pricing_version": None, "model": "m"},
    {**R5_PROVIDER, "reserved_usd": float("inf")},
    {**R5_PROVIDER, "reserved_units": {1: 6000}},
])  # fmt: skip
def test_hostile_metadata_never_raises_an_uncontrolled_exception(provider):
    with pytest.raises(budget.ReservationUnknown):
        budget.abandoned_settlement(provider)


def test_malformed_running_rows_stop_every_trigger_in_memory():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, bad = _unreserved_run(repo, user, T0, {"model": "scripted"})  # no identity
    at = T0 + timedelta(seconds=800)
    for fire in (lambda: _reserved_run(repo, user, at), lambda: _lookup(repo, user, at, svc),
                 lambda: repo.reconcile_abandoned(at, BudgetConfig(), user_id=user,
                                                  reconcile=svc.seal_abandoned),
                 lambda: repo.usage_summary(at, BudgetConfig(), user_id=user)):  # fmt: skip
        with pytest.raises(budget.ReservationUnknown):
            fire()
    assert repo.get(bad.id).status == "running" and repo.ledger == []


# ============================================================ B: commitment vs SDK entry
def test_handle_entry_is_refused_after_a_deadline_crossed_since_commitment():
    mono = Mono(100.0)
    h = ExecutionHandle(CancelToken(), monotonic=mono, deadline_at=105.0)
    assert h.commit_dispatch() is True and h.sent
    mono.t = 105.0  # the deadline passes after commitment, before SDK entry
    assert h.enter_provider_call() is False
    assert h.sent and not h.call_started and h.entry_refused and h.deadline_expired
    assert h.evidence() == {"dispatch_committed": True, "provider_call_started": False,
                            "provider_call_entry_refused": True,
                            "provider_responded": False}  # fmt: skip


@pytest.mark.parametrize("how", ["stop", "cancel"])
def test_handle_entry_is_refused_after_a_stop_since_commitment(how):
    cancel = CancelToken()
    h = ExecutionHandle(cancel, monotonic=Mono(0.0), deadline_at=600.0)
    assert h.commit_dispatch()
    h.stop() if how == "stop" else cancel.cancel()
    assert h.enter_provider_call() is False and h.entry_refused and not h.deadline_expired


def test_handle_entry_is_recorded_before_the_deadline():
    mono = Mono(0.0)
    h = ExecutionHandle(CancelToken(), monotonic=mono, deadline_at=600.0)
    assert h.commit_dispatch()
    mono.t = 599.999
    assert h.enter_provider_call() is True and h.call_started and not h.entry_refused


def _cross_after_commit(monkeypatch, mono, to):
    """Advance the monotonic clock to ``to`` right after a successful commitment: a
    deterministic stand-in for a scheduling delay between commitment and SDK entry."""
    seen = []
    real = ExecutionHandle.commit_dispatch

    def commit(self):
        ok = real(self)
        if ok:
            seen.append(self)
            mono.t = to
        return ok

    monkeypatch.setattr(ExecutionHandle, "commit_dispatch", commit)
    return seen


def test_adapter_never_enters_the_sdk_after_a_post_commit_deadline(monkeypatch):
    from diski9.research_providers.openai_responses import OpenAIResponsesProvider

    mono, client = Mono(0.0), FakeClient()
    seen = _cross_after_commit(monkeypatch, mono, 600.0)
    h = ExecutionHandle(CancelToken(), monotonic=mono, deadline_at=600.0)
    with pytest.raises(ProviderFailure) as e:
        OpenAIResponsesProvider(client, INVESTIGATION)._create({}, h)
    assert e.value.reason == "timeout" and seen == [h]
    assert client.responses.calls == []  # the final check refused SDK invocation
    assert h.sent and h.entry_refused  # committed: settled conservatively


def test_investigation_crossing_the_deadline_after_commitment_settles_conservatively(
    store, monkeypatch
):
    mono = Mono(0.0)
    rt, client, repo = runtime(store, mono=mono)
    good(client)
    seen = _cross_after_commit(monkeypatch, mono, 600.0)
    r = investigate(rt, owner=owner(), fixture_id=S.FIX_A)
    assert len(seen) == 1 and seen[0].entry_refused
    assert client.responses.calls == []  # the final check refused SDK invocation
    assert r.run.status == "failed" and r.run.record["failure"]["reason"] == "timeout"
    (s,) = settlements(repo)  # exactly once
    # dispatch was committed, so transmission cannot be ruled out by the settlement
    # basis: the sealed reservation is charged (never not_sent)
    assert s["units"]["charge_basis"] == "unreported_reservation"
    assert s["cap_relevant_usd"] == D_RESERVED


def test_fact_check_crossing_the_deadline_after_commitment_settles_conservatively(
    store, monkeypatch
):
    mono = Mono(0.0)
    rt, client, repo = runtime(store, mono=mono)
    seen = _cross_after_commit(monkeypatch, mono, FACT_CHECK.deadline_s)
    fact_check(rt, owner=owner(), question="Who leads the Betway Premiership?")
    assert len(seen) == 1 and seen[0].entry_refused and client.responses.calls == []
    (res,) = [x for x in repo.ledger if x["units"]["kind"] == "reservation"]
    (st,) = settlements(repo, "lookup")
    # C3-M usage_v2: the reservation row is open; usage unknown, so the settlement carries
    # the full reservation (the same conservative total as the historical pre-charge)
    assert res["cap_relevant_usd"] == 0 and res["units"]["charge_model"] == "usage_v2"
    assert st["units"]["charge_basis"] == "unreported_reservation"
    assert st["cap_relevant_usd"] == Decimal("0.156250")


# ============================================================ C: mixed-age reconciliation
def _second_running(repo, user, at, provider):
    """A second running row for the same owner and fixture (the in-memory repository
    refuses a duplicate fixture on insert; a stored second row is still possible in a
    database that predates that check, so it is placed directly)."""
    tmp = str(uuid.uuid4())
    _svc, run = _unreserved_run(repo, tmp, at, provider)
    repo._rows[run.id].user_id = user
    return run


MALFORMED_YOUNG = [
    {**R5_PROVIDER, "reserved_units": {"bogus_unit": 1}},
    {"provider": "mystery", "model": "m"},
    {"model": "scripted"},
]


@pytest.mark.parametrize("bad", MALFORMED_YOUNG)
@pytest.mark.parametrize("trigger", ["investigation", "fact_check", "maintenance"])
def test_mixed_age_reconciliation_refuses_without_partial_mutation(trigger, bad):
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, stale = _unreserved_run(repo, user, T0, dict(R5_PROVIDER))  # valid, will be > 720 s
    young = _second_running(repo, user, T0 + timedelta(seconds=500), bad)
    at = T0 + timedelta(seconds=800)  # stale is 800 s old (due); young is 300 s (not due)
    with pytest.raises(budget.ReservationUnknown):
        if trigger == "investigation":
            _reserved_run(repo, user, at)
        elif trigger == "fact_check":
            _lookup(repo, user, at, svc)
        else:
            repo.reconcile_abandoned(at, BudgetConfig(), user_id=user,
                                     reconcile=svc.seal_abandoned)  # fmt: skip
    # the valid stale row was not finalised first: nothing changed (as PostgreSQL rolls
    # back the whole transaction)
    assert repo.get(stale.id).status == "running" and repo.get(young.id).status == "running"
    assert repo.ledger == []


def test_mixed_age_through_the_service_maintenance_entry(store):
    clock = {"t": T0}
    rt, client, repo = runtime(store, clock=lambda: clock["t"])
    o = owner()
    _unreserved_run(repo, o.user_id, T0, dict(R5_PROVIDER))
    _second_running(repo, o.user_id, T0 + timedelta(seconds=500), {"provider": "x"})
    clock["t"] = T0 + timedelta(seconds=800)
    with pytest.raises(budget.ReservationUnknown):
        reconcile_abandoned(rt, owner=o)
    assert repo.ledger == []


def test_valid_mixed_ages_still_reconcile_only_the_due_row():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    svc, stale = _unreserved_run(repo, user, T0, dict(R5_PROVIDER))
    young = _second_running(repo, user, T0 + timedelta(seconds=500), dict(D_PROVIDER))
    done = repo.reconcile_abandoned(T0 + timedelta(seconds=800), BudgetConfig(), user_id=user,
                                    reconcile=svc.seal_abandoned)  # fmt: skip
    assert done == [stale.id] and repo.get(young.id).status == "running"
    (row,) = repo.ledger
    assert row["cap_relevant_usd"] == Decimal("0.600000")  # R5's own sealed reservation


# ============================================================ programme thresholds
def test_revised_programme_thresholds_have_one_authority():
    assert Decimal("12.00") == programme.C2_REVIEW_THRESHOLD_USD
    assert Decimal("15.00") == programme.C2_PROGRAMME_CEILING_USD
    assert programme.C2_PROGRAMME_CEILING_USD * Decimal("0.8") == programme.C2_REVIEW_THRESHOLD_USD
    assert c2a.C2_REVIEW_THRESHOLD_USD is programme.C2_REVIEW_THRESHOLD_USD
    assert c2a.C2_PROGRAMME_CEILING_USD is programme.C2_PROGRAMME_CEILING_USD
    assert dry_run.EVALUATION_STOP_USD is programme.C2_REVIEW_THRESHOLD_USD
    assert dry_run.EVALUATION_CAP_USD is programme.C2_PROGRAMME_CEILING_USD
    # the historical values that applied to R5 and R6 are kept for reading those records
    assert Decimal("8.00") == programme.C2_HISTORICAL_REVIEW_THRESHOLD_USD
    assert Decimal("10.00") == programme.C2_HISTORICAL_PROGRAMME_CEILING_USD
    assert c2a.C2_PROGRAMME_START == programme.C2_PROGRAMME_START  # unchanged start


def test_independent_financial_controls_are_unchanged():
    assert Decimal("10") == c2a.C2A_APPLICATION_CEILING_USD
    assert BudgetConfig().monthly_ceiling_usd == Decimal("50")  # global default
    assert Decimal("1.25") == pricing.SAFETY_FACTOR
    assert pricing.PRICING_VERSION == "e8d3a6d993aa451e"
    assert pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION) == (
        Decimal("0.620000"), D_RESERVED)  # fmt: skip
    assert pricing.FACT_CHECK_RESERVATION == {"openai_input": 40_000, "openai_output": 1500,
                                              "openai_web_search_call": 3}  # fmt: skip
    assert pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)[1] == Decimal("0.156250")
    assert (FACT_CHECK.max_output_tokens, FACT_CHECK.deadline_s, FACT_CHECK.max_tool_calls,
            FACT_CHECK.reasoning_effort) == (1500, 45.0, 3, "low")  # fmt: skip


REVIEW = (f"budget: C2 cumulative + reservation within the US${c2a.C2_REVIEW_THRESHOLD_USD} "
          "review threshold")  # fmt: skip
CEILING = (f"budget: C2 cumulative + reservation within the US${c2a.C2_PROGRAMME_CEILING_USD} "
           "programme ceiling")  # fmt: skip
APP = "budget: application month-to-date + reservation within the ceiling"


def _programme_preflight(store, cumulative):
    """Programme spend placed in an earlier month (inside the programme, outside the
    application month), so only the programme checks are exercised."""
    d = make(store)
    d.repo._ledger_row(d.owner.user_id, "lucy", None, "research", "openai", "m",
                       {"kind": "settlement"}, Decimal(cumulative) / Decimal("1.25"),
                       Decimal("1.25"), Decimal(cumulative), S.NOW - timedelta(days=40))  # fmt: skip
    p = pf(store, d, programme_start=S.NOW - timedelta(days=60))
    assert p.facts["c2_programme_before"]["cumulative_usd"] == Decimal(cumulative)
    return p, {c.name: c.ok for c in p.checks}


@pytest.mark.parametrize("cumulative,review_ok,ceiling_ok", [
    ("11.224999", True, True),   # next 11.999999
    ("11.225", True, True),      # next exactly 12.00: allowed (inclusive, as before)
    ("11.225001", False, True),  # next 12.000001: the review threshold refuses
    ("14.225", False, True),     # next exactly 15.00: within the ceiling
    ("14.225001", False, False),  # next 15.000001: the ceiling refuses too
])  # fmt: skip
def test_programme_boundaries_below_at_and_above(store, cumulative, review_ok, ceiling_ok):
    p, checks = _programme_preflight(store, cumulative)
    assert checks[REVIEW] is review_ok and checks[CEILING] is ceiling_ok
    assert checks[APP] is True  # nothing in the application month
    assert p.ready is (review_ok and ceiling_ok)
    assert p.facts["c2_programme_before"]["programme_ceiling_usd"] == Decimal("15.00")


def test_the_application_ceiling_binds_before_the_programme_threshold(store):
    d = make(store)
    d.repo._ledger_row(d.owner.user_id, "lucy", None, "research", "openai", "m",
                       {"kind": "settlement"}, Decimal("7.44"), Decimal("1.25"),
                       Decimal("9.30"), S.NOW - timedelta(hours=1))  # fmt: skip
    p = pf(store, d)
    checks = {c.name: c.ok for c in p.checks}
    # 9.30 + 0.775 = 10.075: past the exact US$10 application ceiling, while the same
    # amount is well inside the US$12 programme review threshold
    assert checks[APP] is False and checks[REVIEW] is True and checks[CEILING] is True
    assert not p.ready and APP in failed(p)


def test_preflight_check_count_is_unchanged(store):
    assert len(pf(store, make(store)).checks) == 28


def test_programme_replay_under_the_revised_thresholds():
    exposure = dry_run.reservation_exposure()[-1]["cumulative_usd"]
    worst = dry_run.simulate_programme("worst_unreported")
    assert exposure == worst["cap_relevant_usd"] == Decimal("10.550000")
    assert programme.C2_PROGRAMME_CEILING_USD - exposure == Decimal("4.450000")
    assert programme.C2_REVIEW_THRESHOLD_USD - exposure == Decimal("1.450000")
    assert worst["stopped"] is None and worst["completed"] == 20
