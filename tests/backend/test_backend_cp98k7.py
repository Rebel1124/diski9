"""CP9.8 K7 on real PostgreSQL: a nested fact-check beside its admitted turn, at the
evaluation session's boundary (month-to-date + the allowance, as the launcher sets it).

* The turn's reservation never lets the nested check past the boundary: refused when only
  the turn fits; admitted when both fit to the millionth.
* Concurrent nested checks from simultaneous turns never pass it either, and never exceed
  the one extra in flight each.
* Each is settled once on its actual usage; an unknown usage settles at its reservation.
"""

from __future__ import annotations

import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.lucy import engine as eng
from diski9.lucy import live_session as L
from diski9.match_research import budget
from diski9.research_providers import pricing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_research_budget import (  # noqa: E402
    in_threads,
    now,
    owner,  # noqa: F401 - fixture
    repo,
)


def cfg(ceiling, inflight=1):
    return budget.BudgetConfig(
        monthly_ceiling_usd=budget.require_authorised_ceiling(str(ceiling)),
        max_inflight_fact_checks=inflight,
    )


def turn(c):
    est, reserved = pricing.reservation_amounts(eng.TURN_RESERVATION)
    return budget.Reservation("lookup", reserved, est, now(), c, pricing.PRICING_VERSION,
                              "openai", "m", dict(eng.TURN_RESERVATION), pricing.SAFETY_FACTOR,
                              activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip


def check(c):
    est, reserved = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
    return budget.Reservation("lookup", reserved, est, now(), c, pricing.PRICING_VERSION,
                              "openai", "m", dict(pricing.FACT_CHECK_RESERVATION),
                              pricing.SAFETY_FACTOR, activity="fact_check",
                              charge_model=budget.USAGE_V2, nested_in_turn=True)  # fmt: skip


def reserve(engine, user, r):
    lid = str(uuid.uuid4())
    repo(engine, user).reserve_lookup(lid, r, user_id=user, assistant="lucy",
                                      reconcile=lambda *a, **k: None)  # fmt: skip
    return lid


def settle(engine, user, lid, r, usage):
    st = budget.settle(pricing, r.reserved_usd, r.estimated_usd, operation="lookup", sent=True,
                       usage=usage, provider="openai", model="m", lookup_id=lid,
                       charge_model=budget.USAGE_V2)  # fmt: skip
    repo(engine, user).settle_lookup(lid, st, user_id=user, assistant="lucy", at=now())
    return st


def test_an_admitted_turn_never_carries_its_check_past_the_boundary(engine, owner):  # noqa: F811
    t_res, c_res = turn(cfg(10)).reserved_usd, check(cfg(10)).reserved_usd
    assert (t_res, c_res) == (Decimal("0.300000"), Decimal("0.156250"))
    # only the turn fits
    c = cfg(L.session_ceiling(Decimal(0), t_res + c_res - Decimal("0.000001")))
    tid = reserve(engine, owner, turn(c))
    with pytest.raises(budget.BudgetRefused) as e:
        reserve(engine, owner, check(c))
    assert e.value.reason == "budget"
    settle(engine, owner, tid, turn(c), {"openai_input": 9_000, "openai_output": 100})


def test_both_fit_to_the_millionth_and_settle_once_each(engine, owner):  # noqa: F811
    t_res, c_res = turn(cfg(10)).reserved_usd, check(cfg(10)).reserved_usd
    c = cfg(L.session_ceiling(Decimal(0), t_res + c_res))
    tid = reserve(engine, owner, turn(c))
    cid = reserve(engine, owner, check(c))  # the one extra in flight, beside its turn
    st_c = settle(engine, owner, cid, check(c), None)  # unknown usage: its reservation
    assert st_c.charge_basis == "unreported_reservation"
    st_t = settle(engine, owner, tid, turn(c), {"openai_input": 18_000, "openai_output": 300})
    assert st_t.charge_basis == "reported"
    summary = repo(engine, owner).usage_summary(now(), c, user_id=owner)
    assert Decimal(str(summary["committed_usd"])) <= c.monthly_ceiling_usd


def test_concurrent_nested_checks_never_pass_the_boundary(engine, owner):  # noqa: F811
    """Four turns already admitted (the private profile allows them in flight here), each
    asking for its nested check at once: only as many as fit are admitted."""
    t_res, c_res = turn(cfg(10)).reserved_usd, check(cfg(10)).reserved_usd
    allowance = 4 * t_res + 2 * c_res + Decimal("0.000001")  # room for two checks
    c = cfg(L.session_ceiling(Decimal(0), allowance), inflight=8)
    for _ in range(4):
        reserve(engine, owner, turn(c))

    def go(i):
        return reserve(engine, owner, check(c))

    results = in_threads(4, go)
    assert sum(1 for r in results if r[0] == "ok") == 2
    summary = repo(engine, owner).usage_summary(now(), c, user_id=owner)
    assert Decimal(str(summary["committed_usd"])) <= c.monthly_ceiling_usd
