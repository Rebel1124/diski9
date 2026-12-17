"""CP9.6 financial configuration (P9-CEILING-20): the single US$20 ceiling authority, the
fail-closed runtime guard, the informational review point, the closed C2/C3 programme, and
the focused month-boundary review of lookup reservations (offline; the PostgreSQL
counterpart is ``tests/backend/test_backend_cp96_month_boundary.py``)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from diski9.match_research import budget
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_eval import c2a, programme
from diski9.research_providers import pricing

FEST, FRES = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
USAGE = {"openai_input": 2000, "openai_output": 500}  # 0.01125 buffered
# Africa/Johannesburg is UTC+2: local month end 31 Jan 24:00 = 31 Jan 22:00 UTC
JAN_LATE = datetime(2027, 1, 31, 21, 58, tzinfo=UTC)  # 23:58 SAST, January
FEB_EARLY = datetime(2027, 1, 31, 22, 2, tzinfo=UTC)  # 00:02 SAST, February
FEB_LATER = datetime(2027, 1, 31, 22, 10, tzinfo=UTC)  # 00:10 SAST, after the 300 s sweep
USER = str(uuid.uuid4())


# ------------------------------------------------------------------ ceiling authority
def test_single_authority_values():
    # P9-CP98-AUTH-25-35 (owner): US$35, the US$24 review point retained by the owner
    # (US$30 from K6, US$20 before; the review point is no longer tied to 80 % of the ceiling)
    assert Decimal("35") == budget.APPLICATION_CEILING_USD
    assert (Decimal("20"), Decimal("30")) == budget.PREVIOUS_APPLICATION_CEILINGS_USD
    assert Decimal("10") == budget.HISTORICAL_APPLICATION_CEILING_USD
    assert Decimal("24") == budget.MONTHLY_REVIEW_POINT_USD
    assert budget.MONTHLY_REVIEW_POINT_USD < budget.APPLICATION_CEILING_USD
    assert budget.BudgetConfig().monthly_ceiling_usd == Decimal("50")  # P9-D7 default kept
    # the closed C2/C3 runners keep their historical pin, read from the authority
    assert c2a.C2A_APPLICATION_CEILING_USD is budget.HISTORICAL_APPLICATION_CEILING_USD
    assert (Decimal("12.00"), Decimal("15.00")) == (
        programme.C2_REVIEW_THRESHOLD_USD,
        programme.C2_PROGRAMME_CEILING_USD,
    )  # historical, records unchanged


@pytest.mark.parametrize("raw", ["35", "30", "20", "10", "0.50", " 35 "])
def test_guard_accepts_explicit_values_up_to_the_authority(raw):
    assert budget.require_authorised_ceiling(raw) == Decimal(raw.strip())


@pytest.mark.parametrize(
    "raw", [None, "", "abc", "0", "-1", "NaN", "Infinity", "35.01", "35.000001", "50"]
)
def test_guard_fails_closed(raw):
    with pytest.raises(budget.CeilingNotAuthorised):
        budget.require_authorised_ceiling(raw)


def test_production_runtime_refuses_an_unset_or_excessive_ceiling(monkeypatch):
    from diski9.research_service import authorisation, settings

    monkeypatch.setenv("LUCY_RESEARCH_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-dummy-not-real")
    auth = type("Auth", (), {"feature": authorisation.FEATURE_RESEARCH})()
    monkeypatch.setattr(authorisation, "is_authoritative", lambda a: True)
    monkeypatch.setattr(
        "diski9.research_providers.openai_responses.build_client",
        lambda: pytest.fail("must refuse before building a client"),
    )
    for value in (None, "50", "35.01"):
        if value is None:
            monkeypatch.delenv("LUCY_MONTHLY_BUDGET_USD", raising=False)
        else:
            monkeypatch.setenv("LUCY_MONTHLY_BUDGET_USD", value)
        with pytest.raises(budget.CeilingNotAuthorised):
            settings.runtime_from_env(object(), lambda o: None, authorise=auth)


def test_review_point_is_informational_not_a_cutoff():
    c = budget.BudgetConfig(monthly_ceiling_usd=Decimal("30"))
    state = budget.BudgetState(month_cap_used=Decimal("25"))  # past the review point
    budget.check(state, _res(JAN_LATE, c))  # still admitted: only the ceiling refuses
    assert budget.review_point_reached(Decimal("24")) and not budget.review_point_reached(
        Decimal("23.99")
    )


# ------------------------------------------------------------------ month boundary
def _res(at, config, reserved=FRES):
    return budget.Reservation("lookup", reserved, FEST, at, config, pricing.PRICING_VERSION,
                              "openai", "m", dict(pricing.FACT_CHECK_RESERVATION),
                              pricing.SAFETY_FACTOR, activity="fact_check",
                              charge_model=budget.USAGE_V2)  # fmt: skip


def _reserve(repo, at, config):
    lid = str(uuid.uuid4())
    repo.reserve_lookup(lid, _res(at, config), user_id=USER, assistant="lucy",
                        reconcile=lambda run, now: run)  # fmt: skip
    return lid


def _settle(repo, lid, at, usage=USAGE):
    st = budget.settle(pricing, FRES, FEST, operation="lookup", sent=True, usage=usage,
                       provider="openai", model="m", lookup_id=lid,
                       charge_model=budget.USAGE_V2)  # fmt: skip
    return st, repo.settle_lookup(lid, st, user_id=USER, assistant="lucy", at=at)


def _ceiling_just_above(n_reservations):
    return FRES * n_reservations + Decimal("0.000001")


def test_open_reservation_creates_no_extra_headroom_in_the_earlier_month():
    c = budget.BudgetConfig(monthly_ceiling_usd=_ceiling_just_above(1))
    repo = InMemoryRepository()
    _reserve(repo, JAN_LATE, c)
    with pytest.raises(budget.BudgetRefused):  # January has no room for a second one
        _reserve(repo, JAN_LATE, c)


def test_still_open_reservation_counts_against_the_next_month():
    c = budget.BudgetConfig(monthly_ceiling_usd=_ceiling_just_above(1), max_inflight_fact_checks=5)
    repo = InMemoryRepository()
    _reserve(repo, JAN_LATE, c)
    with pytest.raises(budget.BudgetRefused) as e:  # February enforcement sees it too
        _reserve(repo, FEB_EARLY, c)
    assert e.value.reason == "budget"
    s = repo.usage_summary(FEB_EARLY, c, user_id=USER)  # and so does the summary
    assert s["open_lookup_reservations"] == {"count": 1, "usd": FRES}
    assert s["headroom_usd"] == c.monthly_ceiling_usd - FRES


def test_cross_month_settlement_is_charged_once_in_the_settlement_month():
    c = budget.BudgetConfig(monthly_ceiling_usd=Decimal("20"))
    repo = InMemoryRepository()
    lid = _reserve(repo, JAN_LATE, c)
    st, first = _settle(repo, lid, FEB_EARLY)
    _, dup = _settle(repo, lid, FEB_EARLY)
    assert first is True and dup is False  # no double charge
    jan = repo.usage_summary(JAN_LATE, c, user_id=USER)
    feb = repo.usage_summary(FEB_EARLY, c, user_id=USER)
    assert jan["buffered_cap_relevant_usd"] == 0 and jan["open_lookup_reservations"]["count"] == 0
    assert feb["buffered_cap_relevant_usd"] == st.cap_relevant_usd == Decimal("0.011250")
    # nothing disappears: the total across both months is exactly the one settlement
    assert sum(x["cap_relevant_usd"] for x in repo.ledger) == st.cap_relevant_usd


def test_abandoned_cross_month_reservation_is_swept_once_into_the_next_month():
    c = budget.BudgetConfig(monthly_ceiling_usd=Decimal("20"), max_inflight_fact_checks=5)
    repo = InMemoryRepository()
    lid = _reserve(repo, JAN_LATE, c)
    _reserve(repo, FEB_LATER, c)  # the sweep runs under the owner lock at this reservation
    abandoned = [x for x in repo.ledger if x["units"].get("lookup_id") == lid
                 and x["units"].get("kind") == "settlement"]  # fmt: skip
    assert len(abandoned) == 1 and abandoned[0]["cap_relevant_usd"] == FRES
    _, late = _settle(repo, lid, FEB_LATER)
    assert late is False  # late usage adds nothing (accepted conservative limitation)
    feb = repo.usage_summary(FEB_LATER, c, user_id=USER)
    assert (
        feb["buffered_cap_relevant_usd"] == FRES and feb["open_lookup_reservations"]["count"] == 1
    )


def test_historical_us10_pin_cannot_reach_normal_operation():
    """The closed calibration runners (research_eval) keep the US$10 pin; no application,
    research-service or budget module imports them, so normal private Lucy operation is
    governed only by the US$20 authority and the runtime guard."""
    import ast
    import pathlib

    src = pathlib.Path(__file__).resolve().parents[1] / "src" / "diski9"
    for pkg in ("app", "research_service", "match_research", "football_tools", "owner_tools",
                "research_providers", "backend", "screener"):  # fmt: skip
        for f in (src / pkg).rglob("*.py"):
            tree = ast.parse(f.read_text())
            for node in ast.walk(tree):
                mods = []
                if isinstance(node, ast.ImportFrom) and node.module:
                    mods = [node.module]
                elif isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                assert not any("research_eval" in m for m in mods), f
