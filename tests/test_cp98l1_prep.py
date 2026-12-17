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
import contextlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.lucy import exclusive as X
from diski9.lucy import live_session as L
from diski9.lucy import voice as V
from diski9.lucy import voice_budget as VB
from diski9.lucy import voice_timeline as T

CAP = Decimal("2.00")  # K6: every preflight names its own allowance (--cap)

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
    # K1 (D-TIMELINE): an unknown event is no longer discarded without trace; it is written
    # as ``schema_miss`` without its name or fields. Content is still never written.
    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p, clock=lambda: 5.0)
    tl.event("turn", first_audio_server_s=1.2, kind="analytical", reply="secret words")
    tl.event("anything_else", x=1)
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    assert rows == [{"at": 5.0, "seq": 1, "event": "turn", "first_audio_server_s": 1.2,
                     "kind": "analytical"},
                    {"at": 5.0, "seq": 2, "event": "schema_miss", "name": "other"}]  # fmt: skip
    assert "secret" not in p.read_text() and "anything_else" not in p.read_text()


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
def check(cap, spent="5.715722", open_="0", month="15.599742", running=0):
    # The last reported settled position (programme US$5.715722, December US$15.599742),
    # under the US$25.00 programme maximum and the US$35 ceiling (P9-CP98-AUTH-25-35; US$16.50
    # and US$30 from K6).
    # Planning figures only: the preflight reads the real ledger.
    return L.programme_check(Decimal(cap), programme_spent=Decimal(spent),
                             open_usd=Decimal(open_), month_committed=Decimal(month),
                             running_research=running)  # fmt: skip


def test_the_programme_maximum_is_the_approved_twenty_five():
    # P9-CP98-AUTH-25-35 (owner); earlier maxima kept for the records only
    assert Decimal("25.00") == L.PROGRAMME_MAX_USD
    assert (Decimal("5.5675"), Decimal("6.50"), Decimal("16.50")) == L.PREVIOUS_PROGRAMME_MAX_USD
    assert L.PROGRAMME_ANCHOR == "2026-12-14T10:37:12+00:00"  # the same programme
    assert Decimal("1.023722") == L.PROGRAMME_BEFORE_ANCHOR_USD


def test_the_last_reported_position_leaves_room_for_the_evaluation_allowances():
    figures, problems = check("5.00")  # the comprehensive Chat allowance
    assert problems == []
    assert figures["programme_left_usd"] == "19.284278"  # 25.00 - 5.715722: the same programme
    assert figures["month_left_usd"] == "19.400258"  # 35 - 15.599742
    assert figures["effective_allowance_usd"] == "5.00"
    assert check("10.00")[1] == [] and check("6.00")[1] == []  # Talk; representative Talk
    # Talk after a Chat session that spent its whole US$5.00: both still fit exactly enough
    figures, problems = check("10.00", spent="10.715722", month="20.599742")
    assert problems == []
    assert (figures["programme_left_usd"], figures["month_left_usd"]) == ("14.284278", "14.400258")


def test_a_cap_above_the_programme_left_is_refused_not_lowered():
    _, problems = check("10.00", spent="15.50")  # 25.00 - 15.50 = 9.50 left
    assert problems and "programme allowance" in problems[0]


def test_open_reservations_count_at_their_full_amount():
    assert check("6.00", spent="18.50", open_="0.50")[1] == []  # exactly 6.00 left
    _, problems = check("6.00", spent="18.50", open_="0.500001")
    assert problems  # 25.00 - 18.50 - 0.500001 = 5.999999 < 6.00


def test_the_month_left_also_binds():
    assert check("5.50", spent="1.0", month="29.50")[1] == []  # exactly the month left (35)
    _, problems = check("5.51", spent="1.0", month="29.50")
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


# ------------------------------------------------------------------ Deepgram idle time (readiness)
class ListenMeter:
    def __init__(self):
        self.listening = False
        self.admit = True

    def admit_audio(self, seconds):
        return self.admit


class Frame:
    samples_per_channel, sample_rate = 160, 16000


def test_the_recognition_stream_is_open_only_while_listening():
    opened, closed, sent = [], [], []

    async def inner(frames):
        # like LiveKit's default node: the provider stream does NOT end when its input
        # ends (it stays open, sending KeepAlive); only closing the node closes it
        opened.append(1)
        try:
            async for f in frames:
                sent.append(f)
                yield "event"
            await asyncio.Event().wait()
        finally:
            closed.append(1)

    async def go():
        m = ListenMeter()
        q: asyncio.Queue = asyncio.Queue()

        async def audio():
            while True:
                yield await q.get()

        events = []

        async def consume():
            async for ev in V.listening_stt(audio(), m, inner, lambda: None, poll_s=0.02):
                events.append(ev)

        task = asyncio.ensure_future(consume())
        q.put_nowait(Frame())  # not listening: dropped, no stream
        await asyncio.sleep(0.1)
        assert opened == [] and sent == []
        m.listening = True
        q.put_nowait(Frame())
        await asyncio.sleep(0.1)
        assert opened == [1] and len(sent) == 1 and events == ["event"]
        m.listening = False  # no frame or event arrives: the stream still closes
        await asyncio.sleep(0.1)
        assert closed == [1]
        m.listening = True  # a new listening period opens a fresh stream
        await asyncio.sleep(0.1)
        assert opened == [1, 1]
        m.admit = False  # a frame the meter refuses never reaches the stream
        q.put_nowait(Frame())
        await asyncio.sleep(0.1)
        assert len(sent) == 1
        task.cancel()
        with contextlib.suppress(BaseException):
            await task
        assert closed == [1, 1]

    asyncio.run(go())


def test_leaving_talk_connected_and_silent_is_charged_and_bounded():
    from tests.test_cp98b_voice_budget import meter as make

    m, c = make(ceiling="2.50")
    m.start_listening()
    for _ in range(4000):  # silent, connected, never ended
        c.advance(1)
        if m.tick() == "stop_audio":
            break
    m.close()
    st = [r for r in m.repo.ledger if r["operation"] == "stt"
          and r["units"]["kind"] == "settlement"]  # fmt: skip
    seconds = sum(
        r["units"]["reported"]["deepgram_stt_seconds"] for r in st if r["units"].get("reported")
    )
    usd = sum(r["cap_relevant_usd"] for r in st)
    assert m.stop_reason == "session_limit" and not m.listening
    assert 3600 <= seconds <= 3600 + 30 * VB.STT_CLOSE_MARGIN_S  # the time, not the audio
    assert usd <= Decimal("0.80")  # the bounded maximum for an hour connected (§4)


# ------------------------------------------------------------------ isolation (readiness)
def test_other_lucy_processes_are_found_and_the_session_s_own_are_not():
    ps = ["  11  11 /usr/bin/python3 -m diski9.lucy.live_session start --voice",
          "  12  12 uv run --no-sync python -m diski9.lucy.live_session preflight",
          "  20  20 /x/.venv/bin/python -m diski9.lucy.worker start",
          "  21  21 /x/.venv/bin/diski9 serve --port 8050",
          "  22  21 /x/.venv/bin/diski9 serve --port 8050",  # a forked web worker
          "  30  30 /usr/bin/python3 -m pytest tests", "garbage"]  # fmt: skip
    assert L.foreign_lucy_processes(ps, {11, 12}) == [20, 21, 22]
    assert L.foreign_lucy_processes(ps, {11, 12}, frozenset({20, 21})) == []


def test_a_competing_process_appearing_during_the_session_stops_it(tmp_path):
    rec = tmp_path / "session-w.json"
    rec.write_text("{}")
    seen = []

    def watch(groups):
        seen.append(groups)
        return [999]

    rc = L.supervise([("sleeper", ["sleep", "30"], False)], {"PATH": "/usr/bin:/bin"},
                     ready_checks=[], record=rec, ports=(), poll_s=0.05, echo=lambda *_: None,
                     watch=watch, watch_every_s=0.2)  # fmt: skip
    assert json.loads(rec.read_text())["stop_reason"] == "competing_process" and rc == 1
    assert seen and len(seen[0]) == 1  # the session's own process group is excluded


def _checks_env(tmp_path, monkeypatch, main_extra=""):
    from tests.test_cp97_stage4a_launcher import _db, _files

    _files(tmp_path, monkeypatch, main_extra=main_extra)
    _db(monkeypatch, "app_0016")


def test_a_competing_lucy_process_refuses_the_session(tmp_path, monkeypatch, capsys):
    _checks_env(tmp_path, monkeypatch)
    assert L.checks(cap=CAP) is not None
    monkeypatch.setattr(L, "_foreign_now", lambda: [4242])
    assert L.checks(cap=CAP) is None
    assert "no other Lucy launcher, worker or web app is running (found: [4242])" in \
        capsys.readouterr().out  # fmt: skip
    monkeypatch.setattr(L, "_foreign_now", lambda: None)  # could not check: refuse
    assert L.checks(cap=CAP) is None


def test_the_main_checkout_must_not_use_the_evaluation_database(tmp_path, monkeypatch):
    _checks_env(tmp_path, monkeypatch,
                main_extra="DISKI9_APP_DATABASE_URL=postgresql+psycopg://u@h/diski9_phase9\n")  # fmt: skip
    assert L.checks(cap=CAP) is None


# ------------------------------------------------------------------ LiveKit lifecycle (readiness)
class Room:
    def __init__(self):
        self.handlers, self.remote_participants = {}, {}

    def on(self, name, fn):
        self.handlers[name] = fn


def test_the_worker_leaves_a_room_the_owner_has_left_after_the_grace():
    from diski9.lucy import worker as Wk

    async def go():
        ctx = type("Ctx", (), {"room": Room()})()
        gone = []

        async def on_gone():
            gone.append(1)

        Wk.leave_when_owner_gone(ctx, OWNER, on_gone, grace_s=0.01)
        left = ctx.room.handlers["participant_disconnected"]
        left(type("P", (), {"identity": "someone-else"})())
        await asyncio.sleep(0.05)
        assert gone == []  # only the owner leaving counts
        ctx.room.remote_participants[OWNER] = object()  # left and came back in time
        left(type("P", (), {"identity": OWNER})())
        await asyncio.sleep(0.05)
        assert gone == []
        del ctx.room.remote_participants[OWNER]
        left(type("P", (), {"identity": OWNER})())
        await asyncio.sleep(0.05)
        assert gone == [1]

    asyncio.run(go())


def test_the_chat_page_leaves_an_expired_idle_room():
    from pathlib import Path

    js = (Path(L.__file__).parents[1] / "app" / "lucy_static" / "lucy_live.js").read_text()
    assert "scheduleIdleDrop(r, ttl);" in js
    assert "if (pending()) { setTimeout(check, 15000); return; }" in js and "drop(r);" in js


def test_both_pages_leave_a_room_the_worker_has_left():
    from pathlib import Path

    base = Path(L.__file__).parents[1] / "app" / "lucy_static"
    for name in ("lucy_live.js", "lucy_talk.js"):
        js = (base / name).read_text()
        assert "RoomEvent.ParticipantDisconnected" in js, name
        assert "remoteParticipants.size === 0" in js, name


def test_k6_a_session_without_an_explicit_allowance_is_refused(tmp_path, monkeypatch, capsys):
    """CP9.8 K6: the US$10.00 maximum is never allocated by default."""
    _checks_env(tmp_path, monkeypatch)
    assert L.checks() is None
    assert "explicitly authorised session allowance is given (--cap" in capsys.readouterr().out
    assert L.checks(cap=CAP) is not None
