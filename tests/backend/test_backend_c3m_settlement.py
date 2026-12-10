"""CP9.5-C3-M usage-based lookup settlement on real PostgreSQL, as the research worker role:
atomic reservations under the owner lock (concurrent usage_v2 reservations never pass the
ceiling), exactly-once settlement (a duplicate creates no headroom), the abandoned sweep,
charge-model matching, mixed precharge and usage_v2 history, and the daily counter."""

from __future__ import annotations

import sys
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.match_research import budget
from diski9.research_providers import pricing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_research_budget import (  # noqa: E402
    FEST,
    FRES,
    in_threads,
    ledger,
    now,
    owner,  # noqa: F401 - fixture
    repo,
)

USAGE = {"openai_input": 2000, "openai_output": 500}  # 0.01125 buffered


def res(cfg, at=None, activity="fact_check", model=budget.USAGE_V2):
    return budget.Reservation("lookup", FRES, FEST, at or now(), cfg, pricing.PRICING_VERSION,
                              "openai", "gpt-6.2-sol", dict(pricing.FACT_CHECK_RESERVATION),
                              pricing.SAFETY_FACTOR, activity=activity,
                              charge_model=model)  # fmt: skip


def reserve(engine, user, r):
    lid = str(uuid.uuid4())
    repo(engine, user).reserve_lookup(lid, r, user_id=user, assistant="lucy", reconcile=None)
    return lid


def settlement(lid, model=budget.USAGE_V2, usage=USAGE):
    return budget.settle(pricing, FRES, FEST, operation="lookup", sent=True, usage=usage,
                         provider="openai", model="gpt-6.2-sol", lookup_id=lid,
                         charge_model=model)  # fmt: skip


def cfg(**kw):
    return budget.BudgetConfig(**({"monthly_ceiling_usd": Decimal("10")} | kw))


def committed(engine, user, c):
    return repo(engine, user).usage_summary(now(), c, user_id=user)["committed_usd"]


def test_reservation_row_carries_no_charge_and_counts_as_open(engine, owner):  # noqa: F811
    c = cfg()
    lid = reserve(engine, owner, res(c))
    row = ledger(engine, owner)[0]
    assert row["cap_relevant_usd"] == 0 and row["units"]["charge_model"] == "usage_v2"
    assert Decimal(row["units"]["reserved_usd"]) == FRES
    assert committed(engine, owner, c) == FRES
    ok = repo(engine, owner).settle_lookup(lid, settlement(lid), user_id=owner,
                                           assistant="lucy", at=now())  # fmt: skip
    assert ok and committed(engine, owner, c) == Decimal("0.011250")


def test_concurrent_reservations_never_pass_the_ceiling(engine, owner):  # noqa: F811
    c = cfg(monthly_ceiling_usd=FRES * 3 + Decimal("0.01"), max_inflight_fact_checks=20)
    results = in_threads(6, lambda i: reserve(engine, owner, res(c)))
    ok = [r for r in results if r[0] == "ok"]
    refused = {r[1].reason for r in results if r[0] == "err"}
    assert len(ok) == 3 and refused == {"budget"}
    assert committed(engine, owner, c) <= c.monthly_ceiling_usd


def test_concurrent_duplicate_settlements_settle_once(engine, owner):  # noqa: F811
    c = cfg()
    lid = reserve(engine, owner, res(c))
    out = in_threads(4, lambda i: repo(engine, owner).settle_lookup(
        lid, settlement(lid), user_id=owner, assistant="lucy", at=now()))  # fmt: skip
    assert sorted(r[1] for r in out if r[0] == "ok") == [False, False, False, True]
    settled = [r for r in ledger(engine, owner) if r["units"]["kind"] == "settlement"]
    assert len(settled) == 1 and committed(engine, owner, c) == Decimal("0.011250")


def test_charge_model_mismatch_is_refused_and_writes_nothing(engine, owner):  # noqa: F811
    lid = reserve(engine, owner, res(cfg()))
    with pytest.raises(ValueError):
        repo(engine, owner).settle_lookup(lid, settlement(lid, model=budget.PRECHARGE),
                                          user_id=owner, assistant="lucy", at=now())  # fmt: skip
    assert len(ledger(engine, owner)) == 1


def test_abandoned_reservation_charged_in_full_then_late_settlement_ignored(engine, owner):  # noqa: F811
    c = cfg()
    t0 = now() - timedelta(seconds=budget.LOOKUP_ABANDON_AFTER_S + 5)
    lid = reserve(engine, owner, res(c, at=t0))
    repo(engine, owner).reconcile_abandoned(now(), c, user_id=owner, reconcile=None)
    rows = [r for r in ledger(engine, owner) if r["units"]["kind"] == "settlement"]
    assert len(rows) == 1 and rows[0]["units"]["charge_basis"] == "abandoned"
    assert rows[0]["cap_relevant_usd"] == FRES
    assert repo(engine, owner).settle_lookup(lid, settlement(lid), user_id=owner,
                                             assistant="lucy", at=now()) is False  # fmt: skip
    assert committed(engine, owner, c) == FRES


def test_mixed_history_and_daily_counter(engine, owner):  # noqa: F811
    c = cfg(max_inflight_fact_checks=5, daily_fact_checks=2)
    old = reserve(engine, owner, res(c, model=budget.PRECHARGE))
    repo(engine, owner).settle_lookup(old, settlement(old, model=budget.PRECHARGE),
                                      user_id=owner, assistant="lucy", at=now())  # fmt: skip
    new = reserve(engine, owner, res(c))
    repo(engine, owner).settle_lookup(new, settlement(new), user_id=owner, assistant="lucy",
                                      at=now())  # fmt: skip
    assert committed(engine, owner, c) == FRES + Decimal("0.011250")
    with pytest.raises(budget.BudgetRefused) as exc:  # both reservations count today
        reserve(engine, owner, res(c))
    assert exc.value.reason == "daily_limit"


def test_private_profile_and_runaway_guard(engine, owner):  # noqa: F811
    c = cfg(max_inflight_fact_checks=2, daily_fact_checks=1, count_conversation_lookups=False,
            runaway_max_calls=3)  # fmt: skip
    for _ in range(3):
        lid = reserve(engine, owner, res(c, activity="conversation"))
        repo(engine, owner).settle_lookup(lid, settlement(lid), user_id=owner,
                                          assistant="lucy", at=now())  # fmt: skip
    with pytest.raises(budget.BudgetRefused) as exc:
        reserve(engine, owner, res(c, activity="conversation"))
    assert exc.value.reason == "runaway_guard"
