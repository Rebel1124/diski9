"""CP9.8 Stage B (D6): voice prices fail closed; voice reservations are bounded, covered
before dispatch, settled once and counted against the one monthly ceiling."""

from __future__ import annotations

import threading
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.lucy import voice_budget as VB
from diski9.lucy.voice_budget import VoiceLimits, VoiceMeter, VoiceRefused, worst_case
from diski9.match_research import budget
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_providers import pricing as oa_pricing
from diski9.research_providers import voice_pricing as vp

OWNER = "00000000-0000-0000-0000-0000000000a1"
PRICING = vp.VoicePricing(vp.TEST_FIXTURE)


class Clock:
    def __init__(self):
        self.t = 0.0
        self.base = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)

    def mono(self):
        return self.t

    def now(self):
        return self.base + timedelta(seconds=self.t)

    def advance(self, s):
        self.t += s


def meter(repo=None, *, ceiling="20", clock=None, authorise=lambda: None, limits=None,
          config=None):  # fmt: skip
    clock = clock or Clock()
    cfg = config or budget.BudgetConfig(monthly_ceiling_usd=Decimal(ceiling))
    m = VoiceMeter(repo=repo or InMemoryRepository(), config=cfg, clock=clock.now,
                   monotonic=clock.mono, owner_id=OWNER, assistant="lucy", pricing=PRICING,
                   authorise=authorise, limits=limits or VoiceLimits())  # fmt: skip
    return m, clock


def rows(m, op=None, kind=None):
    return [r for r in m.repo.ledger if (op is None or r["operation"] == op)
            and (kind is None or r["units"]["kind"] == kind)]  # fmt: skip


# ------------------------------------------------------------------ prices fail closed
def test_no_approved_voice_prices_means_paid_voice_is_refused(monkeypatch):
    # P9-CP98-PRICES approved a table on 16 Dec 2026; without one, paid voice still refuses
    monkeypatch.setattr(vp, "APPROVED", None)
    with pytest.raises(vp.VoicePricesNotApproved):
        vp.approved(date(2026, 12, 16))


def test_the_owner_approved_table_is_exactly_the_approved_rates_and_expires():
    t = vp.APPROVED
    assert t is not None and t is not vp.TEST_FIXTURE
    assert t.prices["deepgram_stt_seconds"] * 60 == Decimal("0.0090")
    assert t.prices["cartesia_characters"] * 1_000_000 == Decimal("65")
    assert t.prices["livekit_participant_seconds"] * 60 == Decimal("0.0005")
    assert t.verified_on == date(2026, 12, 16) and Decimal("1.25") == vp.SAFETY_FACTOR
    assert t.version == vp.approved(date(2027, 1, 30)).PRICING_VERSION  # day 45
    with pytest.raises(vp.VoicePricesNotApproved):
        vp.approved(date(2027, 1, 31))  # day 46: re-verify
    with pytest.raises(vp.VoicePricesNotApproved):
        vp.approved(date(2026, 12, 15))  # before verification
    from diski9.research_providers import pricing  # OpenAI's approved rates, unchanged

    assert pricing.PRICES["openai_input"] * 1_000_000 == Decimal("2.00")
    assert pricing.PRICES["openai_cached_input"] * 1_000_000 == Decimal("0.10")
    assert pricing.PRICES["openai_output"] * 1_000_000 == Decimal("10.00")


def test_a_stale_or_future_dated_table_is_refused_and_a_fresh_one_accepted():
    with pytest.raises(vp.VoicePricesNotApproved):
        vp.approved(date(2027, 3, 1), vp.TEST_FIXTURE)
    with pytest.raises(vp.VoicePricesNotApproved):
        vp.approved(date(2026, 11, 1), vp.TEST_FIXTURE)
    assert vp.approved(date(2026, 12, 16), vp.TEST_FIXTURE).PRICING_VERSION.startswith("voice-")


def test_a_zero_livekit_price_needs_a_verified_hard_cap_and_prices_are_complete():
    p = dict(vp.TEST_FIXTURE.prices)
    with pytest.raises(ValueError):
        vp.VoicePriceTable(p, date(2026, 12, 16), "x", "ship", False, "pro")
    with pytest.raises(ValueError):
        vp.VoicePriceTable({"cartesia_characters": Decimal(1)}, date(2026, 12, 16), "x",
                           "build", True, "pro")  # fmt: skip
    with pytest.raises(ValueError):
        vp.VoicePriceTable(p | {"deepgram_stt_seconds": Decimal(0)}, date(2026, 12, 16), "x",
                           "build", True, "pro")  # fmt: skip


def test_the_openai_price_table_is_unchanged():
    assert set(oa_pricing.PRICES) == {"openai_input", "openai_cached_input", "openai_output",
                                      "openai_web_search_call"}  # fmt: skip


# ------------------------------------------------------------------ worked maximum exposures
def test_worked_maximum_exposures_at_the_fixture_prices():
    w = worst_case(PRICING)
    assert w["stt_block_usd"] == Decimal("0.015250")  # 120 s x $0.0061/60 x 1.25
    assert w["tts_chunk_usd"] == Decimal("0.097500")  # 1,200 chars x $65/1M x 1.25
    assert w["max_open_usd"] == Decimal("0.128000")
    assert w["session_stt_max_usd"] == Decimal("0.457500")  # 60 min of recognition
    assert w["session_tts_max_usd"] == Decimal("1.625000")  # 20,000 characters
    assert w["session_max_usd"] < Decimal("3")  # inside the evaluation session cap


# ------------------------------------------------------------------ recognition blocks
def speak(m, c, seconds, step=1.0, tick=True):
    """``seconds`` of audio frames offered to recognition, ticking like the worker."""
    admitted = 0.0
    for _ in range(int(seconds / step)):
        if m.admit_audio(step):
            admitted += step
        c.advance(step)
        if tick:
            m.tick()
    return admitted


def test_a_block_is_reserved_before_audio_and_rotated_ahead_of_its_end():
    m, c = meter()
    assert not m.listening and m.admit_audio(0.02) is False  # nothing covered yet
    m.start_listening()
    (r,) = rows(m, "stt", "reservation")
    assert r["cap_relevant_usd"] == 0 and r["units"]["reserved_usd"] == "0.015250"
    assert r["units"]["activity"] == "voice" and r["units"]["charge_model"] == "usage_v2"
    speak(m, c, 89)
    assert m.next is None
    speak(m, c, 2)  # 30 s of block audio left: the next block is reserved ahead
    assert m.next is not None
    assert speak(m, c, 40) == 40  # continuous audio across the rotation
    (st,) = rows(m, "stt", "settlement")
    assert st["units"]["reported"] == {"deepgram_stt_seconds": 120,
                                       "livekit_participant_seconds": 240}  # fmt: skip


def test_a_refused_renewal_drops_uncovered_audio_at_the_dispatch_point():
    m, c = meter(ceiling="0.02")  # room for exactly one block
    m.start_listening()
    assert speak(m, c, 95) == 95 and m.stop_reason == "budget"  # warned early
    assert speak(m, c, 40, tick=False) == 25  # only the covered 25 s were admitted
    assert m.tick() == "stop_audio" and not m.listening
    assert len(rows(m, "stt", "reservation")) == 1  # nothing billable beyond the block
    (st,) = rows(m, "stt", "settlement")
    assert st["units"]["reported"]["deepgram_stt_seconds"] == 120


def test_a_stalled_control_loop_cannot_let_uncovered_audio_through():
    """6.1: with no tick at all (a stalled loop), audio beyond the reserved block is
    dropped where it would be dispatched; the block is never exceeded."""
    m, c = meter()
    m.start_listening()
    assert speak(m, c, 500, step=0.02, tick=False) == pytest.approx(120, abs=0.03)
    assert m.exhausted and m.tick() == "stop_audio"


def test_stopping_early_settles_the_audio_admitted_and_releases_a_block_reserved_ahead():
    m, c = meter()
    m.start_listening()
    speak(m, c, 100.2, step=0.2)  # reserves the next block ahead
    assert m.next is not None
    m.stop_listening()
    settled = {r["units"]["lookup_id"]: r["units"] for r in rows(m, "stt", "settlement")}
    bases = sorted(u["charge_basis"] for u in settled.values())
    assert bases == ["not_sent", "reported"]
    (rep,) = [u for u in settled.values() if u["charge_basis"] == "reported"]
    # whole seconds, rounded up, plus the stream's closing margin (Gate L1 readiness:
    # blocks are charged on connection time; here audio and time coincide)
    assert rep["reported"]["deepgram_stt_seconds"] == 101 + VB.STT_CLOSE_MARGIN_S


def test_muted_connected_time_is_charged_and_blocks_follow_the_clock():
    # Gate L1 readiness (was: an idle block settled on its admitted audio only). The
    # recognition stream is open while listening, muted or not, so blocks are consumed by
    # time; they are renewed ahead and settled well inside the abandoned sweep.
    m, c = meter()
    m.start_listening()
    speak(m, c, 10)
    for _ in range(235):  # muted: no audio, but the connection stays open
        c.advance(1)
        assert m.tick() == "ok"
    assert m.listening
    st = rows(m, "stt", "settlement")
    # 245 s in: two full blocks settled on their 120 s each, the third active
    assert [r["units"]["reported"]["deepgram_stt_seconds"] for r in st] == [120, 120]
    assert len(rows(m, "stt", "reservation")) == 3


def test_an_unrenewed_block_stops_listening_when_its_time_is_up_even_without_audio():
    m, c = meter()
    m.start_listening()
    c.advance(121)  # no tick could renew it (refused or stalled): time alone ends it
    assert not m.admit_audio(0.02)
    assert m.tick() == "stop_audio" and not m.listening


def test_the_session_duration_limit_stops_audio():
    m, c = meter(limits=VoiceLimits(session_max_s=200))
    m.start_listening()
    for _ in range(200):
        c.advance(1)
        if m.tick() == "stop_audio":
            break
    assert m.stop_reason == "session_limit" and not m.listening
    with pytest.raises(VoiceRefused):
        m.start_listening()


def test_start_is_idempotent_so_a_reconnect_reserves_nothing_new():
    m, c = meter()
    m.start_listening()
    m.start_listening()
    assert len(rows(m, "stt", "reservation")) == 1


def test_lost_authorisation_refuses_the_next_block_and_writes_nothing():
    ok = {"v": True}

    def authorise():
        if not ok["v"]:
            raise VoiceRefused("not_authorised")

    m, c = meter(authorise=authorise)
    m.start_listening()
    ok["v"] = False
    speak(m, c, 95)
    assert m.stop_reason == "not_authorised" and m.next is None
    assert speak(m, c, 30, tick=False) == 25
    assert m.tick() == "stop_audio"
    m2, _ = meter(authorise=authorise)
    with pytest.raises(VoiceRefused):
        m2.start_listening()
    assert m2.repo.ledger == []


# ------------------------------------------------------------------ synthesis allowance
def test_synthesis_is_covered_before_dispatch_and_counted_when_sent():
    m, c = meter()
    assert m.authorise_tts(400) and m.authorise_tts(700)
    assert len(rows(m, "tts", "reservation")) == 1
    assert m.authorise_tts(300)  # exceeds the chunk: settle 1,100 and reserve another
    res = rows(m, "tts", "reservation")
    st = rows(m, "tts", "settlement")
    assert len(res) == 2 and st[0]["units"]["reported"] == {"cartesia_characters": 1100}
    m.close()
    st = rows(m, "tts", "settlement")
    assert st[-1]["units"]["reported"] == {"cartesia_characters": 300}


def test_synthesis_refused_by_budget_or_session_limit_sends_nothing():
    m, c = meter(ceiling="0.05")  # less than one 1,200-character allowance
    assert m.authorise_tts(50) is False and rows(m, "tts") == []
    m2, _ = meter(limits=VoiceLimits(session_tts_chars=1000))
    assert m2.authorise_tts(900) and not m2.authorise_tts(200)


def test_an_old_allowance_is_settled_before_the_abandoned_sweep():
    m, c = meter()
    m.authorise_tts(10)
    c.advance(121)
    m.tick()
    assert rows(m, "tts", "settlement")[0]["units"]["reported"] == {"cartesia_characters": 10}


# ------------------------------------------------------------------ lost meter, idempotency
def test_a_lost_meter_is_settled_in_full_once_by_the_sweep():
    repo = InMemoryRepository()
    m, c = meter(repo)
    m.start_listening()
    m.authorise_tts(100)
    # the worker dies: nothing is settled. Later, any reservation sweeps them.
    c.advance(400)
    m2, _ = meter(repo, clock=c)
    m2.authorise_tts(10)
    swept = [r for r in rows(m2, kind="settlement") if r["units"]["charge_basis"] == "abandoned"]
    assert {r["operation"] for r in swept} == {"stt", "tts"}
    assert sum(r["cap_relevant_usd"] for r in swept) == Decimal("0.015250") + Decimal("0.097500")
    m.close()  # the late meter's settlements find them settled: nothing added
    assert (
        len(
            [
                r
                for r in rows(m2, kind="settlement")
                if r["units"]["lookup_id"] in {x["units"]["lookup_id"] for x in swept}
            ]
        )
        == 2
    )


def test_close_is_idempotent():
    m, c = meter()
    m.start_listening()
    m.authorise_tts(5)
    m.close()
    n = len(m.repo.ledger)
    m.close()
    assert len(m.repo.ledger) == n and m.authorise_tts(5) is False


# ------------------------------------------------------------------ one ceiling, concurrency
def _lookup(repo, now, cfg, activity="conversation"):
    est, res = oa_pricing.reservation_amounts({"openai_input": 64_000, "openai_output": 2_400})
    r = budget.Reservation("lookup", res, est, now, cfg, oa_pricing.PRICING_VERSION, "openai",
                           "gpt-6.2-sol", {"openai_input": 64_000, "openai_output": 2_400},
                           activity=activity, charge_model=budget.USAGE_V2)  # fmt: skip
    repo.reserve_lookup(f"t-{now.timestamp()}-{activity}", r, user_id=OWNER, assistant="lucy",
                        reconcile=lambda run, now: run)  # fmt: skip


def test_open_voice_reservations_count_against_the_ceiling_with_a_text_turn():
    repo = InMemoryRepository()
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal("0.20"))
    m, c = meter(repo, config=cfg)
    m.start_listening()  # 0.01525 open
    with pytest.raises(budget.BudgetRefused) as exc:
        _lookup(repo, c.now(), cfg)  # 0.19 more would pass 0.20
    assert exc.value.reason == "budget"


def test_voice_rows_never_consume_text_turn_counters():
    repo = InMemoryRepository()
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal("20"), daily_fact_checks=1,
                              runaway_max_calls=1, max_inflight_fact_checks=1)  # fmt: skip
    m, c = meter(repo, config=cfg)
    for _ in range(5):
        m.authorise_tts(1_200)  # five allowances reserved and settled
    m.start_listening()
    _lookup(repo, c.now(), cfg)  # daily 1, runaway 1, in-flight 1: still allowed


def test_at_most_three_open_voice_reservations_per_owner():
    repo = InMemoryRepository()
    a, c = meter(repo)
    b, _ = meter(repo, clock=c)
    d, _ = meter(repo, clock=c)
    a.start_listening()
    b.start_listening()
    d.authorise_tts(10)
    e, _ = meter(repo, clock=c)
    with pytest.raises(VoiceRefused) as exc:
        e.start_listening()
    assert exc.value.reason == "voice_busy"


def test_concurrent_synthesis_cannot_overspend_the_ceiling():
    repo = InMemoryRepository()
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal("0.30"),
                              max_open_voice_reservations=50)  # fmt: skip
    clock = Clock()
    meters = [meter(repo, config=cfg, clock=clock)[0] for _ in range(12)]
    go = threading.Barrier(len(meters))

    def speak(m):
        go.wait()
        for _ in range(3):
            m.authorise_tts(1_200)

    ts = [threading.Thread(target=speak, args=(m,)) for m in meters]
    [t.start() for t in ts]
    [t.join() for t in ts]
    open_res = sum(
        Decimal(r["units"]["reserved_usd"])
        for r in rows(meters[0], kind="reservation")
        if r["units"]["lookup_id"]
        not in {x["units"]["lookup_id"] for x in rows(meters[0], kind="settlement")}
    )
    used = sum(r["cap_relevant_usd"] for r in rows(meters[0], kind="settlement"))
    assert used + open_res <= Decimal("0.30")


def test_the_usage_summary_reports_voice_inside_the_one_ceiling():
    repo = InMemoryRepository()
    m, c = meter(repo)
    m.start_listening()
    m.authorise_tts(100)
    s = repo.usage_summary(c.now(), m.config, user_id=OWNER)
    assert s["voice"]["open_count"] == 2
    assert s["voice"]["open_usd"] == Decimal("0.015250") + Decimal("0.097500")
    assert s["committed_usd"] == s["voice"]["open_usd"]
    m.close()
    s = repo.usage_summary(c.now(), m.config, user_id=OWNER)
    assert s["voice"]["open_count"] == 0 and s["voice"]["settled_count"] == 2
    assert s["committed_usd"] == s["voice"]["settled_cap_relevant_usd"] > 0
