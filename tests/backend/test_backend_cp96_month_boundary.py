"""CP9.6 focused month-boundary review on real PostgreSQL (P9-CEILING-20, owner item 7).

A usage_v2 lookup reserved in one month and settled (or swept) in the next must not create
headroom in the earlier month, must not be charged twice, must not disappear from the
accounting, and must not let either month's ceiling be bypassed. The month is the
application's Africa/Johannesburg month (UTC+2)."""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.match_research import budget
from diski9.research_providers import pricing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_research_budget import (  # noqa: E402
    FEST,
    FRES,
    ledger,
    owner,  # noqa: F401 - fixture
    repo,
)

USAGE = {"openai_input": 2000, "openai_output": 500}  # 0.01125 buffered
JAN_LATE = datetime(2027, 1, 31, 21, 58, tzinfo=UTC)  # 23:58 SAST
FEB_EARLY = datetime(2027, 1, 31, 22, 2, tzinfo=UTC)  # 00:02 SAST
FEB_LATER = datetime(2027, 1, 31, 22, 10, tzinfo=UTC)  # past the 300 s sweep


def res(c, at):
    return budget.Reservation("lookup", FRES, FEST, at, c, pricing.PRICING_VERSION, "openai",
                              "gpt-6.2-sol", dict(pricing.FACT_CHECK_RESERVATION),
                              pricing.SAFETY_FACTOR, activity="fact_check",
                              charge_model=budget.USAGE_V2)  # fmt: skip


def reserve(engine, user, c, at):
    lid = str(uuid.uuid4())
    repo(engine, user).reserve_lookup(lid, res(c, at), user_id=user, assistant="lucy",
                                      reconcile=None)  # fmt: skip
    return lid


def settle(engine, user, lid, at):
    st = budget.settle(pricing, FRES, FEST, operation="lookup", sent=True, usage=USAGE,
                       provider="openai", model="gpt-6.2-sol", lookup_id=lid,
                       charge_model=budget.USAGE_V2)  # fmt: skip
    return st, repo(engine, user).settle_lookup(lid, st, user_id=user, assistant="lucy", at=at)


def summary(engine, user, c, at):
    return repo(engine, user).usage_summary(at, c, user_id=user)


def test_no_extra_headroom_and_next_month_sees_the_open_reservation(engine, owner):  # noqa: F811
    c = budget.BudgetConfig(monthly_ceiling_usd=FRES + Decimal("0.000001"),
                            max_inflight_fact_checks=5)  # fmt: skip
    reserve(engine, owner, c, JAN_LATE)
    for at in (JAN_LATE, FEB_EARLY):  # neither month can be oversubscribed
        with pytest.raises(budget.BudgetRefused) as e:
            reserve(engine, owner, c, at)
        assert e.value.reason == "budget"
    s = summary(engine, owner, c, FEB_EARLY)
    assert s["open_lookup_reservations"] == {"count": 1, "usd": FRES}
    assert s["headroom_usd"] == c.monthly_ceiling_usd - FRES


def test_settled_once_in_the_settlement_month_and_nothing_disappears(engine, owner):  # noqa: F811
    c = budget.BudgetConfig(monthly_ceiling_usd=Decimal("20"))
    lid = reserve(engine, owner, c, JAN_LATE)
    st, first = settle(engine, owner, lid, FEB_EARLY)
    _, dup = settle(engine, owner, lid, FEB_EARLY)
    assert first is True and dup is False
    jan, feb = summary(engine, owner, c, JAN_LATE), summary(engine, owner, c, FEB_EARLY)
    assert jan["buffered_cap_relevant_usd"] == 0
    assert feb["buffered_cap_relevant_usd"] == st.cap_relevant_usd
    assert feb["open_lookup_reservations"]["count"] == 0
    rows = ledger(engine, owner)
    assert sum(Decimal(r["cap_relevant_usd"]) for r in rows) == st.cap_relevant_usd


def test_abandoned_across_the_boundary_is_swept_once(engine, owner):  # noqa: F811
    c = budget.BudgetConfig(monthly_ceiling_usd=Decimal("20"), max_inflight_fact_checks=5)
    lid = reserve(engine, owner, c, JAN_LATE)
    reserve(engine, owner, c, FEB_LATER)  # the sweep runs under the owner lock
    _, late = settle(engine, owner, lid, FEB_LATER)
    assert late is False
    swept = [r for r in ledger(engine, owner) if r["units"].get("lookup_id") == lid
             and r["units"].get("kind") == "settlement"]  # fmt: skip
    assert len(swept) == 1 and Decimal(swept[0]["cap_relevant_usd"]) == FRES
    assert summary(engine, owner, c, FEB_LATER)["buffered_cap_relevant_usd"] == FRES
