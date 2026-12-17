"""CP9.8 P9-CP98-AUTH-25-35 (owner, 17 Dec 2026): the evaluation programme maximum is
US$25.00 and the monthly application ceiling US$35, enforced through the EXISTING
mechanisms only - the launcher's programme check and preflight, ``session_ceiling``,
``require_authorised_ceiling`` and ``budget.check`` - with the session maximum (US$10.00),
the review point (US$24), the programme anchor and every reservation unchanged. Synthetic
ledger positions only; no historical record is touched.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from diski9.lucy import live_session as L
from diski9.match_research import budget
from tests.test_cp98l1_prep import _checks_env


def _turn(ceiling):
    from datetime import UTC, datetime

    c = budget.BudgetConfig(monthly_ceiling_usd=ceiling)
    return budget.Reservation("lookup", Decimal("0.30"), Decimal("0.24"),
                              datetime(2026, 12, 18, 10, tzinfo=UTC), c, "v", "openai", "m",
                              activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip


def _check(cap, spent, month, open_="0"):
    return L.programme_check(Decimal(cap), programme_spent=Decimal(spent),
                             open_usd=Decimal(open_), month_committed=Decimal(month),
                             running_research=0)  # fmt: skip


def test_the_authorities_and_what_stays_unchanged():
    assert Decimal("25.00") == L.PROGRAMME_MAX_USD
    assert Decimal("35") == budget.APPLICATION_CEILING_USD
    assert Decimal("10.00") == L.SESSION_CAP_USD  # unchanged
    assert Decimal("24") == budget.MONTHLY_REVIEW_POINT_USD  # unchanged (owner)
    assert Decimal("6.00") == L.REPRESENTATIVE_TALK_ALLOWANCE_USD  # unchanged planning value
    # ordinary runtimes: the BudgetConfig default and the dev/private/beta profiles carry no
    # ceiling and are unchanged; nothing but the authority moved
    assert budget.BudgetConfig().monthly_ceiling_usd == Decimal("50")
    assert set(budget.LIMITS_PROFILES) == {"dev", "private", "beta"}
    assert all("monthly_ceiling_usd" not in p for p in budget.LIMITS_PROFILES.values())
    # the earlier authorities stay recorded, never enforced
    assert Decimal("30") in budget.PREVIOUS_APPLICATION_CEILINGS_USD
    assert Decimal("16.50") in L.PREVIOUS_PROGRAMME_MAX_USD


def test_the_programme_boundary_is_exactly_twenty_five():
    assert _check("5.00", spent="20.00", month="0")[1] == []  # exactly 25.00
    _, problems = _check("5.00", spent="20.000001", month="0")
    assert problems and "programme allowance" in problems[0]
    assert _check("5.00", spent="19.50", month="0", open_="0.50")[1] == []  # open in full
    assert _check("5.00", spent="19.50", month="0", open_="0.500001")[1]


def test_the_monthly_boundary_is_exactly_thirty_five():
    assert _check("5.00", spent="0", month="30.00")[1] == []  # exactly 35
    _, problems = _check("5.00", spent="0", month="30.000001")
    assert problems and "month allowance" in problems[0]
    # the session ceiling never passes the authority, rounded down to the millionth
    assert L.session_ceiling(Decimal("30"), Decimal("5.00")) == Decimal("35")
    assert L.session_ceiling(Decimal("30.000001"), Decimal("5.00")) == Decimal("35")
    assert L.session_ceiling(Decimal("10.1234567"), Decimal("5.00")) == Decimal("15.123456")
    assert budget.require_authorised_ceiling("35") == Decimal("35")
    with pytest.raises(budget.CeilingNotAuthorised):
        budget.require_authorised_ceiling("35.000001")


def test_admission_under_a_session_ceiling_at_the_new_authority():
    ceiling = L.session_ceiling(Decimal("29.70"), Decimal("10.00"))  # min(39.70, 35)
    assert ceiling == Decimal("35")
    budget.check(budget.BudgetState(month_cap_used=Decimal("34.70")), _turn(ceiling))
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(budget.BudgetState(month_cap_used=Decimal("34.700001")), _turn(ceiling))
    assert e.value.reason == "budget"


def test_the_session_maximum_is_unchanged():
    assert L.probe_cap("10.00") == Decimal("10.00") and L.probe_cap("5.00") == Decimal("5.00")
    for bad in ("10.01", "15", "0", "-1", "abc"):
        with pytest.raises(ValueError):
            L.probe_cap(bad)


def test_chat_then_talk_with_the_actual_remaining_capacity():
    """Last reported position (planning only): programme US$5.715722, December
    US$15.599742. Chat US$5.00 then Talk US$10.00, each checked on what is actually left."""
    f, p = _check("5.00", spent="5.715722", month="15.599742")
    assert p == [] and (f["programme_left_usd"], f["month_left_usd"]) == ("19.284278", "19.400258")
    # Chat spends its whole allowance: Talk still fits, with 4.284278 / 4.400258 to spare
    f, p = _check("10.00", spent="10.715722", month="20.599742")
    assert p == [] and (f["programme_left_usd"], f["month_left_usd"]) == ("14.284278", "14.400258")
    # had the programme been nearer its maximum, Talk would be refused, never lowered
    _, p = _check("10.00", spent="15.000001", month="20.599742")
    assert p and "programme allowance" in p[0]


def test_the_preflight_applies_the_new_authorities(tmp_path, monkeypatch, capsys):
    _checks_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        L,
        "_programme",
        lambda url, owner: {
            "programme_spent": Decimal("15.00"),
            "open_usd": Decimal("0"),
            "running_research": 0,
        },
    )
    monkeypatch.setattr(L, "_owner_and_month", lambda url: ("owner-1", Decimal("25.00")))
    assert L.checks(cap=Decimal("10.00")) is not None  # 25.00 and 35 exactly
    out = capsys.readouterr().out
    assert "of US$25.00" in out and "never above US$35" in out
    monkeypatch.setattr(L, "_owner_and_month", lambda url: ("owner-1", Decimal("25.000001")))
    assert L.checks(cap=Decimal("10.00")) is None  # the month refuses
    monkeypatch.setattr(L, "_owner_and_month", lambda url: ("owner-1", Decimal("0")))
    monkeypatch.setattr(L, "_programme", lambda url, owner: {
        "programme_spent": Decimal("15.000001"), "open_usd": Decimal("0"),
        "running_research": 0})  # fmt: skip
    assert L.checks(cap=Decimal("10.00")) is None  # the programme refuses


def test_reconciliation_keeps_each_sessions_own_historical_allowance():
    from tests.test_cp98k6 import ACC, _summary

    prog = {"programme_spent": Decimal("17.00"), "open_usd": Decimal("0")}
    old = {"session_cap_usd": "3.00", "synthesis_chars_allowance": 20_000}  # an earlier session
    checks = {c["name"]: c for c in L.reconcile_checks(_summary(), ACC, prog, None, None, old)}
    assert "of the US$3.00 session cap" in checks["within_session_cap"]["detail"]
    # spending above the earlier US$16.50 programme maximum is within the current US$25.00
    assert checks["within_programme_max"]["ok"]
    assert checks["within_programme_max"]["detail"].endswith("of US$25.00")
    over = {"programme_spent": Decimal("25.000001"), "open_usd": Decimal("0")}
    checks = {c["name"]: c for c in L.reconcile_checks(_summary(), ACC, over, None, None, old)}
    assert not checks["within_programme_max"]["ok"]
