"""CP9.8 Gate L1 preparation (P9-CP98-L1-PREP), offline.

* Claim-loss fencing: a Talk claim is a lease; recognition, synthesis and reservations need
  a current lease (in memory, never blocking); a newcomer waits out the fence; a hung or
  failed confirmation stops Talk.
* The content-free timeline: only numbers, booleans and short codes are ever written, and
  ``reconcile`` summarises it.
* The evaluation programme check: the cap must fit the remaining programme (open
  reservations at their full amount) and the remaining month, or nothing starts.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.lucy import exclusive as X
from diski9.lucy import live_session as L
from diski9.lucy import voice as V
from diski9.lucy import voice_timeline as T

OWNER = "00000000-0000-0000-0000-0000000000a1"


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)


@pytest.fixture(autouse=True)
def clean():
    X._MemoryLocks.reset()
    yield
    X._MemoryLocks.reset()


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class DyingLocks(X._MemoryLocks):
    """A memory backend whose holder's connection can die (PostgreSQL releases the lock;
    the holder is not told) or hang."""

    dead: set = set()
    hang = threading.Event()

    def alive(self, handle):
        if self.hang.is_set():
            time.sleep(5)  # a partitioned connection never answers in time
        return handle[1] not in self.dead and super().alive(handle)

    def kill(self, handle):
        self.dead.add(handle[1])
        self.unlock(handle)  # the server released it


# ------------------------------------------------------------------ lease and fence
def test_a_claim_is_held_only_within_its_lease_after_a_successful_confirmation():
    clk = Clock()
    c = X.claim_talk(X._MemoryLocks(), OWNER, sleep=clk.sleep, clock=clk)
    assert c is not None and c.held()
    clk.t += X.LEASE_S - 0.1
    assert c.held()
    clk.t += 0.2
    assert not c.held()  # not confirmed: authority lapses by itself
    assert c.alive() and c.held()  # a confirmation renews it


def test_a_failed_confirmation_loses_the_claim_for_good():
    clk = Clock()
    locks = DyingLocks()
    c = X.claim_talk(locks, OWNER, sleep=clk.sleep, clock=clk)
    locks.kill(c.handle)
    assert not c.alive() and c.lost and not c.held()
    assert c.superseded()


def test_the_newcomer_waits_out_the_fence_so_a_dead_holder_has_stopped_first():
    clk = Clock()
    locks = DyingLocks()
    holder = X.claim_talk(locks, OWNER, sleep=clk.sleep, clock=clk)
    clk.t += 0.9
    assert holder.alive()  # its last confirmation before the connection dies
    locks.kill(holder.handle)  # PostgreSQL releases it; the holder does not know yet
    assert holder.held()  # still within its lease ...
    newcomer = X.claim_talk(locks, OWNER, sleep=clk.sleep, clock=clk)
    assert newcomer is not None and newcomer.held()
    assert not holder.held()  # ... but never once the newcomer has authority
    assert X.FENCE_S > X.LEASE_S


def test_claim_talk_always_sleeps_the_fence_before_granting():
    waits = []
    X.claim_talk(X._MemoryLocks(), OWNER, sleep=waits.append)
    assert waits == [X.FENCE_S]


def test_release_is_immediate_even_when_the_connection_hangs():
    locks = DyingLocks()
    c = X.claim_talk(locks, OWNER, sleep=lambda s: None)
    DyingLocks.hang.set()
    try:
        began = time.monotonic()
        held = c.held()
        c.release()
        assert held and not c.held()
        assert time.monotonic() - began < X.CONFIRM_TIMEOUT_S + 0.5
    finally:
        DyingLocks.hang.clear()


# ------------------------------------------------------------------ the meter honours the lease
def meter(authority):
    from tests.test_cp98b_voice_budget import meter as make

    m, _ = make()
    m.exclusive = authority
    return m


def test_audio_and_synthesis_stop_when_the_lease_lapses_even_inside_a_reserved_block():
    held = {"v": True}
    m = meter(lambda: held["v"])
    m.start_listening()
    assert m.admit_audio(0.5) and m.authorise_tts(50)
    held["v"] = False  # lease lapsed: the block and the allowance are still open
    assert not m.admit_audio(0.5)
    assert not m.authorise_tts(10)
    assert not m.exhausted  # not mistaken for the block running out
    held["v"] = True
    assert m.admit_audio(0.5)


# ------------------------------------------------------------------ the controller
def controller(claim, events):
    from tests.test_cp98b_voice_controller import Script
    from tests.test_cp98b_voice_controller import controller as make

    c, *_ = make(Script(reply="ok"))
    c.claim_fn = lambda: claim
    c.meter.exclusive = c.holds_claim
    c._event = lambda name, **f: events.append((name, f))
    return c


def test_a_hung_claim_check_stops_talk_and_is_recorded(monkeypatch):
    monkeypatch.setattr(V, "CLAIM_CHECK_TIMEOUT_S", 0.2)
    locks = DyingLocks()
    claim = X.claim_talk(locks, OWNER, sleep=lambda s: None)
    events = []

    async def go():
        c = controller(claim, events)
        assert await c.set_mode("talk")
        DyingLocks.hang.set()
        began = time.monotonic()
        await c.tick()
        return c, time.monotonic() - began

    try:
        c, took = asyncio.run(go())
    finally:
        DyingLocks.hang.clear()
    assert c.mode == "chat" and took < 1.0
    assert ("claim", {"state": "lost"}) in events
    assert not claim.held() and not c.holds_claim()


def test_a_dead_claim_connection_stops_talk_on_the_next_tick():
    locks = DyingLocks()
    claim = X.claim_talk(locks, OWNER, sleep=lambda s: None)
    events = []

    async def go():
        c = controller(claim, events)
        assert await c.set_mode("talk")
        locks.kill(claim.handle)
        await c.tick()
        return c

    c = asyncio.run(go())
    assert c.mode == "chat" and ("claim", {"state": "lost"}) in events


# ------------------------------------------------------------------ the timeline
def test_only_numbers_booleans_and_short_codes_are_kept():
    out = T.clean({"ok": True, "n": 3, "s": 1.23456789, "code": "not_renewed", "none": None,
                   "text": "Newcastle deserve more credit", "long": "x" * 49,
                   "Bad Key": 1, "nan": float("nan"), "obj": {"a": 1}})  # fmt: skip
    assert out == {"ok": True, "n": 3, "s": 1.234568, "code": "not_renewed", "none": None}


def test_the_timeline_writes_known_events_only(tmp_path):
    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p, clock=lambda: 5.0)
    tl.event("turn", first_audio_server_s=1.2, kind="analytical", reply="secret words")
    tl.event("anything_else", x=1)
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    assert rows == [{"at": 5.0, "event": "turn", "first_audio_server_s": 1.2,
                     "kind": "analytical"}]  # fmt: skip


def test_browser_measures_are_validated():
    tl = T.Timeline(None)
    assert tl.browser({"m": "end_to_audible_s", "s": 1.5})
    for bad in ({"m": "end_to_audible_s", "s": "1.5"}, {"m": "other", "s": 1},
                {"m": "barge_to_silence_s", "s": -1}, {"m": "barge_to_silence_s", "s": 999},
                {"m": "end_to_audible_s", "s": True}, {}):  # fmt: skip
        assert not tl.browser(bad)


def test_a_talk_turn_leaves_no_words_in_the_timeline(tmp_path):
    from tests.test_cp98b_voice_controller import Script, collect, settle
    from tests.test_cp98b_voice_controller import controller as make

    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p)
    reply = "Brentford's pressing is the deciding factor tonight."

    async def go():
        c, *_ = make(Script(reply=reply))
        c._event = tl.event
        c.meter.on_event = tl.event
        await c.set_mode("talk")
        await c.set_muted(True)
        await c.set_muted(False)
        await collect(c.respond("What decides Brentford against Newcastle?"))
        await settle()
        await c.on_interrupt()
        c.stop_speaking()
        await c.set_mode("chat")

    asyncio.run(go())
    raw = p.read_text()
    for word in ("Brentford", "Newcastle", "pressing", "decides", "tonight"):
        assert word not in raw
    names = [json.loads(x)["event"] for x in raw.splitlines()]
    for n in ("talk", "mute", "turn_result", "interrupt", "stop_speaking"):
        assert n in names


def test_the_summary_reports_medians_maxima_and_slow_turns():
    rows = [{"at": i, "event": "turn", "kind": "ordinary", "interrupted": i == 2,
             "first_audio_server_s": v, "playout_end_server_s": v + 9}
            for i, v in enumerate([1.0, 2.0, 3.0, 4.0])]  # fmt: skip
    rows += [{"at": 9, "event": "browser", "measure": "end_to_audible_s", "s": 1.7},
             {"at": 9, "event": "voice_reserved", "op": "stt", "usd": 0.02},
             {"at": 9, "event": "voice_settled", "op": "stt", "used": 41, "usd": 0.01},
             {"at": 9, "event": "renewal", "ok": True},
             {"at": 9, "event": "turn_result", "status": "refused", "reason": "budget"}]  # fmt: skip
    s = T.summarise(rows)
    fa = s["server_measures_by_kind"]["ordinary"]["first_audio_server_s"]
    assert fa == {"n": 4, "median": 2.5, "p90": 4.0, "max": 4.0}
    assert s["turns_interrupted"] == 1 and len(s["turns_over_10_s"]) == 3
    assert s["browser_measures"]["end_to_audible_s"]["n"] == 1
    assert s["voice"]["admitted_audio_s"] == 41 and s["renewals"] == {"True": 1}
    assert s["turn_refusals"] == {"budget": 1}


def test_worker_accepts_the_playout_rpc():
    from diski9.lucy import voice_worker as W

    assert "lucy.playout" in W.RPC


def test_reconcile_cross_checks_the_timeline_against_the_ledger(tmp_path):
    marker = tmp_path / "session-x.json"
    (tmp_path / "session-x-timeline.jsonl").write_text(
        json.dumps({"at": 1, "event": "voice_reserved", "op": "stt"}) + "\n"
    )
    assert L.timeline_summary(marker, {"voice_reserved": 1})["matches_ledger"]
    assert not L.timeline_summary(marker, {"voice_reserved": 2})["matches_ledger"]
    assert L.timeline_summary(tmp_path / "session-y.json", {"voice_reserved": 0}) is None


def test_the_timeline_path_is_given_to_talk_sessions_only():
    common = dict(creds={}, auth={}, appdb_url="u", store_url="s", secret="x",
                  ceiling=Decimal("1"))  # fmt: skip
    talk = L.child_env({}, **common, voice_creds={"DEEPGRAM_API_KEY": "k"},
                       timeline_path="/tmp/t.jsonl")  # fmt: skip
    chat = L.child_env({"LUCY_TIMELINE_PATH": "/inherited"}, **common, timeline_path="/x")
    assert talk["LUCY_TIMELINE_PATH"] == "/tmp/t.jsonl"
    assert "LUCY_TIMELINE_PATH" not in chat


# ------------------------------------------------------------------ the programme check
def check(cap, spent="2.914556", open_="0", month="12.798576", running=0):
    return L.programme_check(Decimal(cap), programme_spent=Decimal(spent),
                             open_usd=Decimal(open_), month_committed=Decimal(month),
                             running_research=running)  # fmt: skip


def test_the_last_recorded_programme_leaves_room_for_the_approved_cap():
    figures, problems = check("2.50")
    assert problems == []
    assert figures["programme_left_usd"] == "2.652944"
    assert figures["effective_allowance_usd"] == "2.50"
    assert figures["month_left_usd"] == "7.201424"


def test_a_cap_above_the_programme_left_is_refused_not_lowered():
    _, problems = check("3.00")
    assert problems and "programme allowance" in problems[0]


def test_open_reservations_count_at_their_full_amount():
    _, problems = check("2.50", open_="0.20")
    assert problems  # 5.5675 - 2.914556 - 0.20 = 2.452944 < 2.50


def test_the_month_left_also_binds():
    _, problems = check("2.50", spent="1.0", month="18.00")
    assert problems and "month allowance" in problems[0]


def test_running_research_refuses():
    _, problems = check("1.00", running=1)
    assert "research run" in problems[0]


def test_sessions_never_start_close_to_the_budget_month_end():
    end = L.month_end(datetime(2026, 12, 16, 12, tzinfo=UTC))
    assert L.month_ok(end - timedelta(hours=L.MONTH_MARGIN_H, minutes=1))
    assert not L.month_ok(end - timedelta(hours=L.MONTH_MARGIN_H - 1))


def test_supervise_stops_at_the_month_deadline(tmp_path):
    rec = tmp_path / "session-z.json"
    rec.write_text("{}")
    rc = L.supervise([("sleeper", ["sleep", "30"], False)], {"PATH": "/usr/bin:/bin"},
                     ready_checks=[], record=rec, ports=(), poll_s=0.05, echo=lambda *_: None,
                     deadline=datetime.now(UTC) + timedelta(seconds=0.3))  # fmt: skip
    data = json.loads(rec.read_text())
    assert data["stop_reason"] == "month_boundary" and rc == 0
