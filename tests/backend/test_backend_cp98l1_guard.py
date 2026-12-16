"""CP9.8 Gate L1 correction C3 on real PostgreSQL (P9-CP98-L1-CORR-AUTH): the conversation
frequency guard is one owner-level count with two admission thresholds (Talk 45, Chat and
everything else 30); a reservation settled ``not_sent`` (never dispatched) is not counted,
while unsettled and dispatched ones are (a zero reported charge still counts); the
refusal carries the time a turn can be admitted again; the channel is recorded only on
spoken reservations."""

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
    ledger,
    now,
    owner,  # noqa: F401 - fixture
    repo,
)


def cfg():
    p = budget.LIMITS_PROFILES["dev"]
    return budget.BudgetConfig(monthly_ceiling_usd=Decimal("10"), daily_fact_checks=1000,
                               max_inflight_fact_checks=100, profile="dev",
                               runaway_max_calls=p["runaway_max_calls"],
                               runaway_window_s=p["runaway_window_s"],
                               talk_runaway_max_calls=p["talk_runaway_max_calls"])  # fmt: skip


def res(c, at, channel="text"):
    return budget.Reservation("lookup", FRES, FEST, at, c, pricing.PRICING_VERSION, "openai",
                              "gpt-6.2-sol", dict(pricing.FACT_CHECK_RESERVATION),
                              pricing.SAFETY_FACTOR, activity="conversation",
                              charge_model=budget.USAGE_V2, channel=channel)  # fmt: skip


def reserve(engine, user, r):
    lid = str(uuid.uuid4())
    repo(engine, user).reserve_lookup(lid, r, user_id=user, assistant="lucy", reconcile=None)
    return lid


def settle(engine, user, lid, *, sent, usage=None, at=None):
    s = budget.settle(pricing, FRES, FEST, operation="lookup", sent=sent, usage=usage,
                      provider="openai", model="gpt-6.2-sol", lookup_id=lid,
                      charge_model=budget.USAGE_V2)  # fmt: skip
    repo(engine, user).settle_lookup(lid, s, user_id=user, assistant="lucy", at=at or now())


def test_talk_admits_to_45_chat_to_30_on_one_count(engine, owner):  # noqa: F811
    c, t0 = cfg(), now() - timedelta(seconds=300)
    for i in range(30):
        lid = reserve(engine, owner, res(c, t0 + timedelta(seconds=i), "voice"))
        settle(engine, owner, lid, sent=True, usage={"openai_input": 900, "openai_output": 40})
    with pytest.raises(budget.BudgetRefused) as e:
        reserve(engine, owner, res(c, now(), "text"))  # Chat: aggregate 30
    assert e.value.reason == "runaway_guard"
    assert e.value.resume_at == t0 + timedelta(seconds=600)
    for i in range(15):
        reserve(engine, owner, res(c, now() + timedelta(seconds=i * 0.01), "voice"))
    with pytest.raises(budget.BudgetRefused) as e:
        reserve(engine, owner, res(c, now() + timedelta(seconds=1), "voice"))  # 45
    assert e.value.reason == "runaway_guard"
    rows = [r for r in ledger(engine, owner) if r["units"].get("kind") == "reservation"]
    assert len(rows) == 45 and all(r["units"].get("channel") == "voice" for r in rows)


def test_never_dispatched_reservations_are_not_counted(engine, owner):  # noqa: F811
    c, t0 = cfg(), now() - timedelta(seconds=200)
    for i in range(40):  # superseded before dispatch: settled not_sent, nothing charged
        lid = reserve(engine, owner, res(c, t0 + timedelta(seconds=i), "voice"))
        settle(engine, owner, lid, sent=False)
    for i in range(29):  # dispatched, a zero reported charge: still counted
        lid = reserve(engine, owner, res(c, t0 + timedelta(seconds=50 + i)))
        settle(engine, owner, lid, sent=True, usage={"openai_input": 0, "openai_output": 0})
    reserve(engine, owner, res(c, now()))  # the 30th counted: admitted
    with pytest.raises(budget.BudgetRefused) as e:
        reserve(engine, owner, res(c, now() + timedelta(seconds=1)))
    assert e.value.reason == "runaway_guard"


def test_unsettled_reservations_always_count(engine, owner):  # noqa: F811
    c, t0 = cfg(), now() - timedelta(seconds=100)
    for i in range(30):
        reserve(engine, owner, res(c, t0 + timedelta(seconds=i)))
    with pytest.raises(budget.BudgetRefused):
        reserve(engine, owner, res(c, now()))


def test_the_window_rolls_on(engine, owner):  # noqa: F811
    c = cfg()
    old = now() - timedelta(seconds=601)
    for i in range(30):
        lid = reserve(engine, owner, res(c, old + timedelta(milliseconds=i)))
        settle(
            engine,
            owner,
            lid,
            sent=True,
            usage={"openai_input": 900, "openai_output": 40},
            at=old + timedelta(seconds=1),
        )
    reserve(engine, owner, res(c, now()))  # all 30 are outside the window


# ---- Gate L1 readiness (P9-CP98-L1-READY2): the read-only preflight and fixture queries
def test_preflight_counts_todays_lookups_as_the_daily_limit_does(engine, owner):  # noqa: F811
    from diski9.lucy import live_session as L

    c = cfg()
    for i in range(3):
        lid = reserve(engine, owner, res(c, now() + timedelta(milliseconds=i)))
        settle(engine, owner, lid, sent=False)  # never sent: still a lookup today
    with engine.connect() as conn:
        assert L.lookups_today(conn, owner, now=now()) == 3
        assert L.lookups_today(conn, owner, now=now() + timedelta(days=2)) == 0


def test_research_coverage_reads_without_writing(engine, owner):  # noqa: F811
    from sqlalchemy import text

    from diski9.lucy import live_session as L

    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        out = L.research_coverage(conn, owner, [9001, 9002])
    assert out == {f: {"research_runs": 0, "research_current": False, "in_portfolio": False}
                   for f in (9001, 9002)}  # fmt: skip


def test_concurrent_admissions_never_pass_the_talk_threshold(engine, owner):  # noqa: F811
    """Atomic under the owner's advisory lock: with 40 counted, 12 simultaneous spoken
    turns admit exactly 5 (to 45); 3 simultaneous Chat turns admit none."""
    from tests.backend.test_backend_research_budget import in_threads

    c, t0 = cfg(), now() - timedelta(seconds=100)
    for i in range(40):
        reserve(engine, owner, res(c, t0 + timedelta(milliseconds=i), "voice"))
    talk = in_threads(12, lambda i: reserve(engine, owner, res(c, now(), "voice")))
    assert sum(1 for k, _ in talk if k == "ok") == 5
    assert all(getattr(e, "reason", None) == "runaway_guard" for k, e in talk if k == "err")
    chat = in_threads(3, lambda i: reserve(engine, owner, res(c, now(), "text")))
    assert all(k == "err" for k, _ in chat)


def test_concurrent_admissions_never_pass_the_daily_allowance(engine, owner):  # noqa: F811
    """P9-CP98-DAILY-108, atomic under the owner's lock: with 107 lookups today (outside the
    rolling window), 6 simultaneous turns (Chat and Talk) admit exactly one."""
    import dataclasses

    from tests.backend.test_backend_research_budget import in_threads

    c = dataclasses.replace(cfg(), daily_fact_checks=108, monthly_ceiling_usd=Decimal("100"))
    n = now()
    per = budget.periods(n, c.timezone)
    first = n - timedelta(seconds=601 + 107 * 15)  # 15 s apart: under the window's 45
    if first < per.day_start:
        pytest.skip("too close to the local day start for 107 earlier lookups today")
    for i in range(107):
        at = first + timedelta(seconds=15 * i)
        lid = reserve(engine, owner, res(c, at, "voice"))
        settle(
            engine, owner, lid, sent=True, usage={"openai_input": 900, "openai_output": 40}, at=at
        )
    out = in_threads(
        6, lambda i: reserve(engine, owner, res(c, now(), "voice" if i % 2 else "text"))
    )
    assert sum(1 for k, _ in out if k == "ok") == 1
    assert {getattr(e, "reason", None) for k, e in out if k == "err"} == {"daily_limit"}
