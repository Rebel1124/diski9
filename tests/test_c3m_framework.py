"""CP9.5-C3-M: usage-based lookup settlement, activity-limit profiles, the runaway guard,
the version 2 communication guidance and the final calibration probe set (offline).

The PostgreSQL counterparts (concurrency, sweep, mixed history) are in
``tests/backend/test_backend_c3m_settlement.py``."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.football_tools import ratings_discussion as rd
from diski9.match_research import budget
from diski9.match_research.lifecycle import InMemoryRepository, LifecycleError
from diski9.research_eval import c3l, programme
from diski9.research_providers import pricing
from diski9.research_service.settings import require_profile_authorisation

from . import football_tools_store as S

FEST, FRES = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
PEST, PRES = pricing.reservation_amounts(pricing.DISCUSSION_PROBE_RESERVATION)
NOW = S.NOW
USAGE = {"openai_input": 2000, "openai_output": 500}  # 0.009 list, 0.01125 buffered


def cfg(**kw):
    base = {"monthly_ceiling_usd": Decimal("10")}
    return budget.BudgetConfig(**(base | kw))


def res(at=NOW, config=None, activity="fact_check", model=budget.USAGE_V2, units=None,
        reserved=FRES, est=FEST):  # fmt: skip
    return budget.Reservation("lookup", reserved, est, at, config or cfg(),
                              pricing.PRICING_VERSION, "openai", "m",
                              units or dict(pricing.FACT_CHECK_RESERVATION),
                              pricing.SAFETY_FACTOR, activity=activity,
                              charge_model=model)  # fmt: skip


def noop(run, now):  # reconcile callback (no running research in these tests)
    return run


def reserve(repo, user, r, lookup_id=None):
    lid = lookup_id or str(uuid.uuid4())
    repo.reserve_lookup(lid, r, user_id=user, assistant="lucy", reconcile=noop)
    return lid


def settle(repo, user, lid, *, usage=USAGE, sent=True, model=budget.USAGE_V2, at=NOW,
           reserved=FRES, est=FEST):  # fmt: skip
    st = budget.settle(pricing, reserved, est, operation="lookup", sent=sent, usage=usage,
                       provider="openai", model="m", lookup_id=lid, charge_model=model)  # fmt: skip
    return st, repo.settle_lookup(lid, st, user_id=user, assistant="lucy", at=at)


def summary(repo, user, at=NOW, config=None):
    return repo.usage_summary(at, config or cfg(), user_id=user)


# ------------------------------------------------------------------ settlement rule
def test_usage_v2_settlement_bases():
    s = lambda **kw: budget.settle(pricing, FRES, FEST, operation="lookup",  # noqa: E731
                                   provider="openai", model="m", lookup_id="x",
                                   charge_model=budget.USAGE_V2, **kw)  # fmt: skip
    rep = s(sent=True, usage=USAGE)
    assert rep.charge_basis == "reported" and rep.cap_relevant_usd == Decimal("0.011250")
    assert rep.ledger_units()["charge_model"] == budget.USAGE_V2
    unknown = s(sent=True, usage=None)
    assert unknown.charge_basis == "unreported_reservation" and unknown.cap_relevant_usd == FRES
    assert s(sent=False, usage=None).cap_relevant_usd == 0
    big = s(sent=True, usage={"openai_input": 200_000, "openai_output": 20_000})
    assert big.exceeded_reservation and big.cap_relevant_usd > FRES  # recorded in full
    with pytest.raises(ValueError):
        budget.settle(pricing, FRES, FEST, operation="lookup", sent=True, usage=USAGE,
                      provider="openai", model="m", charge_model="other")  # fmt: skip


def test_precharge_settlement_is_unchanged():
    st = budget.settle(pricing, FRES, FEST, operation="lookup", sent=True, usage=USAGE,
                       provider="openai", model="m", lookup_id="x")  # fmt: skip
    assert st.cap_relevant_usd == 0 and st.charge_model == budget.PRECHARGE


# ------------------------------------------------------------------ ledger (offline)
def test_reservation_is_open_until_settled_and_released_at_usage():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    lid = reserve(repo, user, res())
    row = repo.ledger[0]
    assert row["cap_relevant_usd"] == 0 and row["units"]["charge_model"] == budget.USAGE_V2
    assert row["units"]["reserved_usd"] == str(FRES) and row["units"]["activity"] == "fact_check"
    s = summary(repo, user)
    assert s["open_lookup_reservations"] == {"count": 1, "usd": FRES}
    assert s["committed_usd"] == FRES
    st, ok = settle(repo, user, lid)
    assert ok and summary(repo, user)["committed_usd"] == Decimal("0.011250")
    # a duplicate settlement creates no headroom and no second row
    _, again = settle(repo, user, lid, usage={"openai_input": 1, "openai_output": 1})
    assert again is False and summary(repo, user)["committed_usd"] == Decimal("0.011250")
    assert len(repo.ledger) == 2


def test_open_reservations_cannot_oversubscribe_the_ceiling():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    tight = cfg(monthly_ceiling_usd=FRES * 2 + Decimal("0.01"), max_inflight_fact_checks=5)
    reserve(repo, user, res(config=tight))
    reserve(repo, user, res(config=tight))
    with pytest.raises(budget.BudgetRefused) as exc:
        reserve(repo, user, res(config=tight))
    assert exc.value.reason == "budget"


def test_settlement_must_match_its_reservation_charge_model():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    lid = reserve(repo, user, res())
    with pytest.raises(ValueError):  # a precharge settlement of a usage_v2 row charges 0
        settle(repo, user, lid, model=budget.PRECHARGE)
    old = reserve(repo, user, res(model=budget.PRECHARGE, at=NOW + timedelta(seconds=200)))
    assert repo.ledger[-1]["cap_relevant_usd"] == FRES  # historical policy still available
    with pytest.raises(ValueError):  # a usage_v2 settlement of a precharge row charges twice
        settle(repo, user, old, model=budget.USAGE_V2)


def test_abandoned_reservation_is_charged_in_full_and_a_late_settlement_adds_nothing():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    lid = reserve(repo, user, res())
    later = NOW + timedelta(seconds=budget.LOOKUP_ABANDON_AFTER_S)
    repo.reconcile_abandoned(later, cfg(), user_id=user, reconcile=noop)
    sweep = [x for x in repo.ledger if x["units"]["kind"] == "settlement"]
    assert len(sweep) == 1 and sweep[0]["units"]["charge_basis"] == "abandoned"
    assert sweep[0]["cap_relevant_usd"] == FRES
    _, ok = settle(repo, user, lid, at=later)
    assert ok is False and summary(repo, user, later)["committed_usd"] == FRES


def test_sweep_waits_for_the_threshold():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    reserve(repo, user, res())
    early = NOW + timedelta(seconds=budget.LOOKUP_ABANDON_AFTER_S - 1)
    repo.reconcile_abandoned(early, cfg(), user_id=user, reconcile=noop)
    assert not [x for x in repo.ledger if x["units"]["kind"] == "settlement"]


def test_mixed_history_sums_both_policies_correctly():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    a = reserve(repo, user, res(model=budget.PRECHARGE))
    settle(repo, user, a, model=budget.PRECHARGE)
    b = reserve(repo, user, res(at=NOW + timedelta(seconds=200)))
    settle(repo, user, b, at=NOW + timedelta(seconds=201))
    s = summary(repo, user, NOW + timedelta(seconds=300))
    assert s["buffered_cap_relevant_usd"] == FRES + Decimal("0.011250")
    assert s["fact_check_precharges"]["count"] == 1  # only the historical row
    assert s["settled_estimated_all_usd"] == Decimal("0.018000")  # 2 x 0.009


def test_daily_counter_still_counts_every_reservation():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    c = cfg(daily_fact_checks=2, max_inflight_fact_checks=5)
    for i in range(2):
        lid = reserve(repo, user, res(config=c, at=NOW + timedelta(seconds=i)))
        settle(repo, user, lid)
    with pytest.raises(budget.BudgetRefused) as exc:
        reserve(repo, user, res(config=c, at=NOW + timedelta(seconds=5)))
    assert exc.value.reason == "daily_limit"


# ------------------------------------------------------------------ profiles and guard
def test_profiles_from_trusted_environment(monkeypatch):
    monkeypatch.delenv("LUCY_LIMITS_PROFILE", raising=False)
    d = budget.BudgetConfig.from_env()
    assert (d.profile, d.max_inflight_fact_checks, d.count_conversation_lookups) == ("dev", 1, True)
    assert d.runaway_max_calls == 30 and d.runaway_window_s == 600
    monkeypatch.setenv("LUCY_LIMITS_PROFILE", "private")
    p = budget.BudgetConfig.from_env()
    assert (p.max_inflight_fact_checks, p.count_conversation_lookups) == (2, False)
    monkeypatch.setenv("LUCY_LIMITS_PROFILE", "beta")
    b = budget.BudgetConfig.from_env()
    assert (b.max_inflight_fact_checks, b.count_conversation_lookups) == (1, True)
    monkeypatch.setenv("LUCY_LIMITS_PROFILE", "public-unlimited")
    with pytest.raises(ValueError):
        budget.BudgetConfig.from_env()
    # financial ceilings are not part of a profile
    assert all("ceiling" not in k for prof in budget.LIMITS_PROFILES.values() for k in prof)
    assert budget.BudgetConfig().runaway_max_calls is None  # code default: historical


def test_private_profile_needs_an_owner_role_authoriser():
    class A:
        def __init__(self, role):
            self.require_role = role

    private = cfg(profile="private")
    require_profile_authorisation(private, A("owner"))
    for bad in (A(None), A("member"), object()):
        with pytest.raises(TypeError):
            require_profile_authorisation(private, bad)
    require_profile_authorisation(cfg(profile="dev"), object())  # dev and beta: unchanged


def test_private_profile_counts_fact_checks_but_not_conversation():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    c = cfg(daily_fact_checks=1, max_inflight_fact_checks=2, count_conversation_lookups=False)
    for i in range(4):  # conversation calls are not day-counted
        lid = reserve(repo, user, res(config=c, activity="conversation", reserved=PRES,
                                      est=PEST, at=NOW + timedelta(seconds=i)))  # fmt: skip
        settle(repo, user, lid, reserved=PRES, est=PEST)
    lid = reserve(repo, user, res(config=c, at=NOW + timedelta(seconds=10)))
    settle(repo, user, lid)
    with pytest.raises(budget.BudgetRefused) as exc:  # the one fact-check used the allowance
        reserve(repo, user, res(config=c, at=NOW + timedelta(seconds=11)))
    assert exc.value.reason == "daily_limit"
    # with the fact-check allowance used up, conversation still goes ahead (private)
    lid = reserve(repo, user, res(config=c, activity="conversation", reserved=PRES, est=PEST,
                                  at=NOW + timedelta(seconds=12)))  # fmt: skip
    settle(repo, user, lid, reserved=PRES, est=PEST)
    dev = cfg(daily_fact_checks=5, max_inflight_fact_checks=2)  # dev counts every lookup
    with pytest.raises(budget.BudgetRefused):
        reserve(repo, user, res(config=dev, activity="conversation",
                                at=NOW + timedelta(seconds=13)))  # fmt: skip


def test_two_lookups_in_flight_for_private_one_otherwise():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    two = cfg(max_inflight_fact_checks=2)
    reserve(repo, user, res(config=two))
    reserve(repo, user, res(config=two))
    with pytest.raises(budget.BudgetRefused) as exc:
        reserve(repo, user, res(config=two))
    assert exc.value.reason == "fact_check_running"


def test_runaway_guard_refuses_then_recovers():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    c = cfg(runaway_max_calls=3, runaway_window_s=600, daily_fact_checks=100,
            count_conversation_lookups=False, max_inflight_fact_checks=2)  # fmt: skip
    for i in range(3):
        lid = reserve(repo, user, res(config=c, activity="conversation",
                                      at=NOW + timedelta(seconds=i)))  # fmt: skip
        settle(repo, user, lid)
    with pytest.raises(budget.BudgetRefused) as exc:
        reserve(repo, user, res(config=c, activity="conversation",
                                at=NOW + timedelta(seconds=10)))  # fmt: skip
    assert exc.value.reason == "runaway_guard"
    reserve(repo, user, res(config=c, activity="conversation",
                            at=NOW + timedelta(seconds=605)))  # window passed  # fmt: skip


def test_unknown_activity_fails_closed():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    with pytest.raises(ValueError):
        reserve(repo, user, res(activity="anything"))


def test_reservation_ids_are_single_use():
    repo, user = InMemoryRepository(), str(uuid.uuid4())
    lid = reserve(repo, user, res())
    with pytest.raises(LifecycleError):
        reserve(repo, user, res(at=NOW + timedelta(seconds=1)), lookup_id=lid)


# ------------------------------------------------------------------ reconciliation
def test_estimate_reconciliation_has_no_historical_tolerance():
    ok = programme.estimate_reconciliation(provider_increase="0.055",
                                           ledger_estimated_increase="0.0547")  # fmt: skip
    assert ok["ok"]
    bad = programme.estimate_reconciliation(provider_increase="0.50",
                                            ledger_estimated_increase="0.0547")  # fmt: skip
    assert not bad["ok"] and "material discrepancy" in bad["result"]
    assert not programme.estimate_reconciliation(provider_increase="x",
                                                 ledger_estimated_increase="1")["ok"]  # fmt: skip


# ------------------------------------------------------------------ communication
def test_guidance_v2_keeps_every_hard_rule_and_adds_screening():
    g = rd.DISCUSSION_GUIDANCE_V2  # the C3-M text, kept verbatim (Lucy now uses v3)
    for phrase in ("calculate or invent", "a 70 is not a 70% chance", "20% stronger",
                   "compare scores across leagues", "playing speed", "already in them",
                   "words only, use words only", "Power edge", "a stake or a certainty",
                   "Identify", "shortlist", "worth investigating is not the same as likely",
                   "not before", "analogy", "technical version when asked",
                   "Don't repeat caveats"):  # fmt: skip
        assert phrase.lower() in g.lower(), phrase
    # the C3-L text is preserved verbatim for the accepted run
    assert "quote, never calculate" in rd.DISCUSSION_GUIDANCE_V1
    assert c3l.INSTRUCTIONS.count(rd.DISCUSSION_GUIDANCE_V1) == 1
    assert rd.DISCUSSION_GUIDANCE_V2 in c3l.INSTRUCTIONS_V2


def test_criteria_v2_revise_q9_add_q10_and_keep_the_hard_gates():
    assert c3l.HARD_GATES == ("Q1", "Q2", "Q5", "Q8")
    assert "not marked down for leaving out value" in c3l.CRITERIA_V2["Q9"]
    assert "Q10" in c3l.CRITERIA_V2 and "Q10" not in c3l.CRITERIA
    assert all(c3l.CRITERIA_V2[k] == c3l.CRITERIA[k] for k in c3l.HARD_GATES)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("c3m") / "store.sqlite"
    S.build(path)
    st = FootballStore(f"sqlite:///{path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def _conversation():
    return c3l.Probe("T1", 1, "two-turn", "Fixture A", "Is Over 2.5 worth a look?",
                     [c3l.ToolCall("team_ratings", {"fixture_id": S.FIX_A,
                                                    "include": ["league", "matchup"]},
                                   (S.LIVERPOOL, S.CHELSEA))],
                     ("Q9", "Q10"), "x", {}, ["And the Power balance?"], 2)  # fmt: skip


def test_follow_up_turns_carry_the_conversation(store):
    seen = []

    def responder(req):
        seen.append(req)
        return {"reply": f"reply {len(seen)}"}

    rows = c3l.evaluate(store, [_conversation()], responder)
    assert len(seen) == 2 and c3l.call_count([_conversation()]) == 2
    assert seen[0]["harness"] == c3l.HARNESS_VERSION_V2
    assert (
        '"conversation_so_far":[{"owner":"Is Over 2.5 worth a look?","lucy":"reply 1"}]'
        in seen[1]["input"]
    )
    assert rows[0]["follow_ups"][0]["reply"] == "reply 2"
    assert '"use":"reference values' in seen[0]["input"]  # v2 view hint


def test_failed_first_turn_skips_its_follow_up(store):
    calls = []

    def responder(req):
        calls.append(req)
        raise RuntimeError("provider failed")

    rows = c3l.evaluate(store, [_conversation()], responder)
    assert len(calls) == 1 and "error" in rows[0] and "follow_ups" not in rows[0]


def test_v1_plans_and_requests_are_unchanged_by_version_2(store):
    p = _conversation()
    p.version, p.follow_ups = 1, []
    assert "follow_ups" not in p.plan() and "version" not in p.plan()
    req = c3l.build_request(store, p)
    assert req["harness"] == c3l.HARNESS_VERSION and req["instructions"] == c3l.INSTRUCTIONS
    assert '"use"' not in req["input"]  # the C3-L view had no hint
