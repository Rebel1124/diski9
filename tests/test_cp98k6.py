"""CP9.8 K6: the revised evaluation financial configuration (P9-CP98-K6), offline.

Each value is exercised through the code that enforces it, not only compared:

* the shared application ceiling (US$30) and its informational review point (US$24);
* the evaluation programme (US$16.50: US$10 more of the same programme, never replenished
  by a new month);
* the session allowance: explicit (``--cap``), at most US$10.00, never a default, exact to
  the ledger's precision, and still limited by the programme, the month and open
  reservations;
* the evaluation synthesis allowance (50,000 characters, launcher-only, capped), counted
  across the session's Talk rooms from the ledger, always behind the monetary gate;
* reconciliation reports the session's own allowance and its synthesis characters.

The PostgreSQL side (concurrency, the programme read across a month boundary, the
synthesis rows) is in ``tests/backend/test_backend_cp98k6.py``.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.lucy import live_session as L
from diski9.lucy import voice_budget as VB
from diski9.lucy.voice_budget import VoiceLimits, VoiceMeter
from diski9.match_research import budget
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_providers import voice_pricing as vp
from tests.test_cp98b_voice_controller import secret  # noqa: F401 - autouse fixture

OWNER = "00000000-0000-0000-0000-0000000000c6"
PRICING = vp.VoicePricing(vp.TEST_FIXTURE)
T0 = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


# ================================================================== authoritative values
def test_the_revised_values_and_what_stays_unchanged():
    from diski9.lucy import engine as E
    from diski9.research_providers import pricing

    # P9-CP98-AUTH-25-35 (owner) superseded K6's US$30 and US$16.50; the rest is K6's
    assert Decimal("35") == budget.APPLICATION_CEILING_USD
    assert Decimal("24") == budget.MONTHLY_REVIEW_POINT_USD
    assert Decimal("25.00") == L.PROGRAMME_MAX_USD
    assert Decimal("10.00") == L.SESSION_CAP_USD
    assert Decimal("6.00") == L.REPRESENTATIVE_TALK_ALLOWANCE_USD
    assert L.EVALUATION_SESSION_TTS_CHARS == VB.MAX_SESSION_TTS_CHARS == 50_000
    # unchanged: the analytical reservation, call/tool/output bounds, the multiplier,
    # the historical programme anchor, frequency limits and every lower default
    assert E.TURN_RESERVATION == {"openai_input": 108_000, "openai_output": 2_400}
    assert (E.MAX_MODEL_CALLS, E.MAX_TOOL_CALLS) == (4, 6)
    assert Decimal(str(pricing.SAFETY_FACTOR)) == Decimal("1.25") == vp.SAFETY_FACTOR
    assert L.PROGRAMME_ANCHOR == "2026-12-14T10:37:12+00:00"
    assert Decimal("1.023722") == L.PROGRAMME_BEFORE_ANCHOR_USD
    assert L.SESSION_DAILY_LOOKUPS == 108 and L.SESSION_LIMITS_PROFILE == "dev"
    p = budget.LIMITS_PROFILES["dev"]
    assert (p["runaway_max_calls"], p["talk_runaway_max_calls"], p["runaway_window_s"]) == (
        30, 45, 600)  # fmt: skip
    assert VoiceLimits().session_tts_chars == 20_000  # every runtime but the launcher's
    assert budget.BudgetConfig().daily_fact_checks == 40
    with pytest.raises(budget.CeilingNotAuthorised):  # the US$50 dataclass default
        budget.require_authorised_ceiling(str(budget.BudgetConfig().monthly_ceiling_usd))


# ================================================================== session allowance
@pytest.mark.parametrize("raw,ok", [("10.00", True), ("10", True), ("6.00", True),
                                    ("4.00", True), ("0.01", True), ("10.01", False),
                                    ("10.001", False), ("0", False), ("-1", False),
                                    ("inf", False), ("nan", False), ("ten", False)])  # fmt: skip
def test_valid_and_invalid_session_allowances(raw, ok):
    if ok:
        assert L.probe_cap(raw) <= L.SESSION_CAP_USD
    else:
        with pytest.raises(ValueError):
            L.probe_cap(raw)


def test_the_launcher_parser_requires_an_explicit_allowance_for_a_session(monkeypatch):
    got = []
    monkeypatch.setattr(L, "checks", lambda *a, **k: got.append(k) or None)
    assert L.main(["preflight"]) == 1 and "cap" not in got[-1]  # refused in checks()
    with pytest.raises(SystemExit):
        L.main(["start", "--cap", "10.01"])
    assert L.main(["preflight", "--cap", "6.00", "--voice"]) == 1
    assert got[-1]["cap"] == Decimal("6.00") and got[-1]["voice"] is True


def _ceiling_check(committed, cap, reserve):
    """The in-session enforcement: the processes' monthly ceiling is month-to-date + the
    allowance; every reservation is checked against it with what is committed."""
    ceiling = L.session_ceiling(Decimal(committed), Decimal(cap))
    c = budget.BudgetConfig(monthly_ceiling_usd=budget.require_authorised_ceiling(str(ceiling)))
    r = budget.Reservation("lookup", Decimal(reserve), Decimal(reserve), T0, c, "v", "openai",
                           "m", activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip
    budget.check(budget.BudgetState(month_cap_used=Decimal(committed)), r)


def test_the_session_allowance_holds_exactly_and_one_millionth_more_is_refused():
    _ceiling_check("15.599742", "4.00", "4.00")  # the whole allowance: admitted
    with pytest.raises(budget.BudgetRefused):
        _ceiling_check("15.599742", "4.00", "4.000001")
    # before K6 the ceiling was rounded to cents, here UP: 19.599742 -> 19.60 would have
    # admitted 4.000258 (more than the allowance)
    assert L.session_ceiling(Decimal("15.599742"), Decimal("4.00")) == Decimal("19.599742")


def test_open_reservations_count_against_the_session_and_the_month():
    c = budget.BudgetConfig(monthly_ceiling_usd=L.session_ceiling(Decimal("10"), Decimal("1")))
    r = budget.Reservation("lookup", Decimal("0.30"), Decimal("0.24"), T0, c, "v", "openai",
                           "m", activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip
    budget.check(budget.BudgetState(month_cap_used=Decimal("10"),
                                    open_lookup_reserved=Decimal("0.70")), r)  # fmt: skip
    with pytest.raises(budget.BudgetRefused):
        budget.check(budget.BudgetState(month_cap_used=Decimal("10"),
                                        open_lookup_reserved=Decimal("0.700001")), r)  # fmt: skip


def test_the_allowance_never_overrides_the_programme_the_month_or_the_authority():
    # programme: US$25.00 - 14.50 spent - 0.60 open = 9.90 < 10.00
    _, problems = L.programme_check(Decimal("10.00"), programme_spent=Decimal("14.50"),
                                    open_usd=Decimal("0.60"), month_committed=Decimal("0"),
                                    running_research=0)  # fmt: skip
    assert problems and "programme allowance" in problems[0]
    # month: 35 - 29.000001 committed = 5.999999 < 6.00
    _, problems = L.programme_check(Decimal("6.00"), programme_spent=Decimal("1"),
                                    open_usd=Decimal("0"),
                                    month_committed=Decimal("29.000001"),
                                    running_research=0)  # fmt: skip
    assert problems and "month allowance" in problems[0]
    # the authority: month to date + allowance can never pass US$35
    assert L.session_ceiling(Decimal("30"), Decimal("10.00")) == Decimal("35")
    assert L.session_ceiling(Decimal("25"), Decimal("10.00")) == Decimal("35")


def test_a_new_month_never_replenishes_the_programme():
    """The programme is read from the ledger since its anchor, whatever the month: on
    1 January the month restarts at zero but what the programme has left does not."""
    spent = Decimal("24.40")
    figures, problems = L.programme_check(Decimal("1.00"), programme_spent=spent,
                                          open_usd=Decimal("0"),
                                          month_committed=Decimal("0"),  # a new month
                                          running_research=0)  # fmt: skip
    assert figures["month_left_usd"] == "35.000000"
    assert figures["programme_left_usd"] == "0.600000" and problems
    src = L.programme_position.__code__.co_consts
    assert not any("month" in str(x).lower() for x in src)  # no month bound in the read


# ================================================================== review point
def test_the_review_point_is_a_notice_never_a_refusal(tmp_path, monkeypatch, capsys):
    from tests.test_cp98l1_prep import _checks_env

    _checks_env(tmp_path, monkeypatch)
    monkeypatch.setattr(L, "_owner_and_month", lambda url: ("owner-1", Decimal("20.00")))
    c = L.checks(cap=Decimal("4.00"))  # 24.00: the review point is reached
    out = capsys.readouterr().out
    assert c is not None  # admitted: informational only
    assert "NOTICE the US$24 monthly review point could be reached" in out
    assert "never above US$35" in out and "US$30" not in out.replace("US$30.00", "")
    c = L.checks(cap=Decimal("3.99"))
    assert c is not None and "review point" not in capsys.readouterr().out


# ================================================================== synthesis allowance
def test_the_synthesis_override_is_launcher_only_and_capped():
    assert VB.limits_from_env({}).session_tts_chars == 20_000
    assert VB.limits_from_env({VB.SESSION_TTS_ENV: "50000"}).session_tts_chars == 50_000
    assert VB.limits_from_env({VB.SESSION_TTS_ENV: " 1200 "}).session_tts_chars == 1_200
    for bad in ("50001", "0", "-5", "5e4", "abc", "1.5"):
        with pytest.raises(ValueError):
            VB.limits_from_env({VB.SESSION_TTS_ENV: bad})


def test_only_a_talk_session_gets_the_synthesis_allowance_and_the_shell_cannot_set_it():
    common = dict(creds={}, auth={}, appdb_url="u", store_url="s", secret="x",
                  ceiling=Decimal("1"), session_started=T0.isoformat())  # fmt: skip
    shell = {"LUCY_SESSION_TTS_CHARS": "999999", "LUCY_EVAL_SESSION_STARTED_AT": "x"}
    chat = L.child_env(shell, **common)
    talk = L.child_env(shell, **common, voice_creds={"DEEPGRAM_API_KEY": "k"})
    assert "LUCY_SESSION_TTS_CHARS" not in chat and "LUCY_EVAL_SESSION_STARTED_AT" not in chat
    assert talk["LUCY_SESSION_TTS_CHARS"] == "50000"
    assert talk["LUCY_EVAL_SESSION_STARTED_AT"] == T0.isoformat()
    assert "LUCY_VOICE_ENABLED" not in chat and "DEEPGRAM_API_KEY" not in chat


class Clock:
    def __init__(self):
        self.t = 0.0

    def mono(self):
        return self.t

    def now(self):
        return T0 + timedelta(seconds=self.t)


def meter(repo, *, ceiling="30", chars=50_000, prior=0, clock=None):
    clock = clock or Clock()
    return VoiceMeter(repo=repo, config=budget.BudgetConfig(monthly_ceiling_usd=Decimal(ceiling)),
                      clock=clock.now, monotonic=clock.mono, owner_id=OWNER, assistant="lucy",
                      pricing=PRICING, authorise=lambda: None,
                      limits=VoiceLimits(session_tts_chars=chars),
                      prior_tts_chars=prior)  # fmt: skip


def test_the_synthesis_allowance_boundary():
    m = meter(InMemoryRepository())
    for _ in range(41):
        assert m.authorise_tts(1_200)  # 49,200
    assert m.authorise_tts(800)  # exactly 50,000
    assert not m.authorise_tts(1)  # one more character: refused, nothing sent
    m.close()
    assert VB.session_tts_used(m.repo, OWNER, T0.isoformat()) == 50_000


def test_money_refuses_before_characters_and_settles_exactly_once():
    """The character allowance is not a promise of money: with almost nothing left in the
    session's monetary allowance, synthesis is refused although characters remain."""
    repo = InMemoryRepository()
    chunk = PRICING.reservation_amounts({"cartesia_characters": 1_200})[1]
    m = meter(repo, ceiling=str(chunk * Decimal("1.5")))  # room for one chunk, not two
    assert m.authorise_tts(1_200)
    assert not m.authorise_tts(1_200)  # the reservation is refused by the ceiling
    assert m.tts_sent == 1_200  # only what was covered counts
    m.close()
    m.close()  # idempotent
    res = [r for r in repo.ledger if r["units"]["kind"] == "reservation"]
    st = [r for r in repo.ledger if r["units"]["kind"] == "settlement"]
    assert len(res) == len(st) == 1  # every reservation settled, once
    assert st[0]["units"]["reported"]["cartesia_characters"] == 1_200


def test_a_new_talk_room_continues_the_sessions_synthesis_count():
    """End Talk and start again (or a lost connection that needs a new room): the new room's
    meter starts from what the session's ledger already accounts for - never from zero."""
    repo = InMemoryRepository()
    first = meter(repo)
    for _ in range(25):
        assert first.authorise_tts(1_200)  # 30,000 characters sent
    first.close()
    prior = VB.session_tts_used(repo, OWNER, T0.isoformat())
    assert prior == 30_000
    second = meter(repo, prior=prior)
    for _ in range(16):
        assert second.authorise_tts(1_200)  # 49,200
    assert second.authorise_tts(800) and not second.authorise_tts(1)  # 50,000 in all


def test_open_abandoned_and_unsent_synthesis_are_counted_conservatively():
    def row(lid, kind, **u):
        return {"operation": "tts", "units": {"kind": kind, "lookup_id": lid, **u}}

    rows = [
        row("a", "reservation", reserved={"cartesia_characters": 1200}),  # still open
        row("b", "reservation", reserved={"cartesia_characters": 1200}),
        row("b", "settlement", charge_basis="abandoned", reported=None),  # charged in full
        row("c", "reservation", reserved={"cartesia_characters": 1200}),
        row("c", "settlement", charge_basis="reported",
            reported={"cartesia_characters": 300}),
        row("d", "reservation", reserved={"cartesia_characters": 1200}),
        row("d", "settlement", charge_basis="not_sent", reported=None),  # never sent
        {"operation": "stt", "units": {"kind": "reservation", "lookup_id": "e",
                                       "reserved": {"deepgram_stt_seconds": 120}}},
    ]  # fmt: skip
    assert budget.tts_characters(rows) == 1200 + 1200 + 300


def test_rows_from_before_the_session_are_not_counted():
    repo = InMemoryRepository()
    clock = Clock()
    clock.t = -3600  # an earlier session
    old = meter(repo, clock=clock)
    assert old.authorise_tts(1_200)
    old.close()
    assert VB.session_tts_used(repo, OWNER, T0.isoformat()) == 0
    assert VB.session_tts_used(repo, OWNER, None) == 0  # outside a launcher session
    with pytest.raises(ValueError):
        VB.session_tts_used(repo, OWNER, "2026-12-18T10:00:00")  # no time zone


def test_an_unreadable_ledger_means_no_talk(monkeypatch):
    from diski9.lucy import voice_worker as VW

    class Repo(InMemoryRepository):
        def tts_rows_since(self, *a, **k):
            raise RuntimeError("database unavailable")

    rt = type("Rt", (), {"repo_for": lambda self, o: Repo(), "config": budget.BudgetConfig(),
                         "clock": lambda self: T0})()  # fmt: skip
    handler = type("H", (), {"runtime": rt, "assistant": type("A", (), {"key": "lucy"})()})()
    owner = type("O", (), {"user_id": OWNER})()
    monkeypatch.setattr(vp, "approved", lambda d: PRICING)
    monkeypatch.setenv(VB.SESSION_STARTED_ENV, T0.isoformat())
    with pytest.raises(VB.VoiceRefused):
        VW.meter_for(handler, None, owner, VoiceLimits(session_tts_chars=50_000))
    monkeypatch.delenv(VB.SESSION_STARTED_ENV)
    assert VW.meter_for(handler, None, owner, VoiceLimits()).tts_sent == 0


def test_mode_switches_and_recovery_never_reset_the_count():
    """Within one room the meter is the session's: switching to Chat and back, or an
    automatic recovery (``session.say``), goes through the same gate and the same count."""
    import asyncio

    from tests.test_cp98b_voice_controller import Script, collect, controller

    async def go():
        m = meter(InMemoryRepository(), chars=2_000)
        c, *_ = controller(Script(), meter=m)
        await c.set_mode("talk")
        assert m.authorise_tts(1_500)
        await c.set_mode("chat")
        await c.set_mode("talk")
        before = m.tts_sent
        out = await collect(c.respond("Talk me through Newcastle."))
        return m, before, out

    m, before, out = asyncio.run(go())
    assert before == 1_500 and m.tts_sent == 1_500  # unchanged by the mode switches
    assert not m.authorise_tts(501)  # the same allowance: 2,000 in all


def test_concurrent_synthesis_never_passes_the_allowance():
    m = meter(InMemoryRepository(), chars=12_000)
    got = []

    def one():
        got.append(m.authorise_tts(1_000))

    ts = [threading.Thread(target=one) for _ in range(30)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sum(got) == 12 and m.tts_sent == 12_000


# ================================================================== reconciliation
def _summary(**kw):
    base = {"unsettled_lookups": [], "unsettled_voice": [], "charged_usd": "3.10",
            "synthesis_characters": 40_000}  # fmt: skip
    return base | kw


ACC = {"missing_or_partial": [], "missing_usd": "0"}
PROG = {"programme_spent": Decimal("9.0"), "open_usd": Decimal("0")}


def test_reconciliation_uses_the_sessions_own_allowance_and_synthesis():
    marker = {"session_cap_usd": "6.00", "synthesis_chars_allowance": 50_000}
    checks = {c["name"]: c for c in L.reconcile_checks(_summary(), ACC, PROG, None, None, marker)}
    assert checks["within_session_cap"]["ok"]
    assert "of the US$6.00 session cap" in checks["within_session_cap"]["detail"]
    assert checks["within_synthesis_allowance"]["ok"]
    assert checks["within_programme_max"]["detail"].endswith("of US$25.00")
    over = {c["name"]: c for c in L.reconcile_checks(
        _summary(charged_usd="6.000001", synthesis_characters=50_001), ACC, PROG, None, None,
        marker)}  # fmt: skip
    assert not over["within_session_cap"]["ok"] and not over["within_synthesis_allowance"]["ok"]
    chat = {
        c["name"]: c
        for c in L.reconcile_checks(
            _summary(synthesis_characters=0), ACC, PROG, None, None, {"session_cap_usd": "4.00"}
        )
    }
    assert chat["within_synthesis_allowance"]["ok"]  # a Chat session has none to check


def test_the_session_summary_counts_synthesis_from_the_ledger():
    rows = [
        {"operation": "tts", "cap_relevant_usd": 0,
         "units": {"kind": "reservation", "lookup_id": "t1",
                   "reserved": {"cartesia_characters": 1200}}},
        {"operation": "tts", "cap_relevant_usd": "0.01",
         "units": {"kind": "settlement", "lookup_id": "t1", "charge_basis": "reported",
                   "reported": {"cartesia_characters": 700}}},
    ]  # fmt: skip
    assert L.summarise(rows)["synthesis_characters"] == 700


def test_a_chat_session_also_needs_a_settled_ledger(tmp_path, monkeypatch, capsys):
    """K6 preview readiness: open reservations refuse a Chat session too (not only Talk)."""
    from tests.test_cp98l1_prep import _checks_env

    _checks_env(tmp_path, monkeypatch)
    monkeypatch.setattr(L, "_programme", lambda url, owner: {
        "programme_spent": Decimal("5.715722"), "open_usd": Decimal("0.30"),
        "running_research": 0})  # fmt: skip
    assert L.checks(cap=Decimal("4.00")) is None
    assert "no open reservations in the ledger" in capsys.readouterr().out
    monkeypatch.setattr(L, "_programme", lambda url, owner: {
        "programme_spent": Decimal("5.715722"), "open_usd": Decimal("0"),
        "running_research": 0})  # fmt: skip
    assert L.checks(cap=Decimal("4.00")) is not None
