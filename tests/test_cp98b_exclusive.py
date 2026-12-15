"""CP9.8 Stage B correction B1: one active Talk session per owner and one turn at a time
per owner across rooms (in-memory backend; the PostgreSQL backend is tested in
``tests/backend/test_backend_cp98b_exclusive.py``)."""

from __future__ import annotations

import asyncio
import threading
import time

import pytest

from diski9.lucy import exclusive as X
from diski9.lucy import voice as V

OWNER = "00000000-0000-0000-0000-0000000000e1"
OTHER = "00000000-0000-0000-0000-0000000000e2"


@pytest.fixture(autouse=True)
def clean():
    X._MemoryLocks.reset()
    yield
    X._MemoryLocks.reset()


def locks():
    return X._MemoryLocks()


# ------------------------------------------------------------------ the claim protocol
def test_a_newcomer_takes_over_and_the_holder_is_told_to_stop():
    first = X.claim_talk(locks(), OWNER)
    assert first is not None and first.alive() and not first.superseded()
    got = {}

    def newcomer():
        got["c"] = X.claim_talk(locks(), OWNER, wait_s=3)

    t = threading.Thread(target=newcomer)
    t.start()
    for _ in range(100):  # the holder's tick notices the request
        if first.superseded():
            break
        time.sleep(0.01)
    assert first.superseded()
    first.release()
    t.join()
    assert got["c"] is not None and got["c"].alive() and not first.alive()


def test_simultaneous_newcomers_cannot_both_proceed_and_a_holder_that_stays_wins():
    holder = X.claim_talk(locks(), OWNER)
    out = []
    go = threading.Barrier(4)

    def newcomer():
        go.wait()
        out.append(X.claim_talk(locks(), OWNER, wait_s=0.3))

    ts = [threading.Thread(target=newcomer) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out == [None] * 4  # the holder never let go: nobody else became active
    assert holder.alive()


def test_owners_are_independent_and_release_is_idempotent():
    a, b = X.claim_talk(locks(), OWNER), X.claim_talk(locks(), OTHER)
    assert a and b
    a.release()
    a.release()
    assert not a.alive() and b.alive()
    assert X.claim_talk(locks(), OWNER, wait_s=0) is not None


def test_a_lost_claim_reads_as_superseded():
    c = X.claim_talk(locks(), OWNER)
    X._MemoryLocks.reset()  # the backend lost it (as a dropped connection would)
    assert not c.alive() and c.superseded()


def test_the_turn_lock_refuses_a_second_room_and_frees_after_the_turn():
    with X.owner_turn(locks(), OWNER):
        with pytest.raises(X.TurnBusy):
            X.owner_turn(locks(), OWNER, wait_s=0.05).__enter__()
        with X.owner_turn(locks(), OTHER):  # another owner is unaffected
            pass
    with X.owner_turn(locks(), OWNER):
        pass


# ------------------------------------------------------------------ the controller
class Meter:
    def __init__(self):
        self.listening, self.stop_reason, self.exclusive, self.stopped = False, None, None, 0

    def start_listening(self):
        if self.exclusive is not None and not self.exclusive():
            raise V.VoiceRefused("superseded")
        self.listening = True

    def stop_listening(self):
        self.listening = False
        self.stopped += 1

    def tick(self):
        return "ok"

    def authorise_tts(self, n):
        return True


def controller(meter, claim):
    states, audio = [], []
    c = V.VoiceController(bridge=None, meter=meter, publish_state=states.append,
                          set_audio_input=audio.append, claim=claim)  # fmt: skip
    return c, states, audio


def test_talk_takes_the_claim_before_audio_and_releases_it_when_talk_ends():
    async def go():
        m = Meter()
        c, states, audio = controller(m, lambda: X.claim_talk(locks(), OWNER))
        assert await c.set_mode("talk") and c.holds_claim() and audio == [True]
        assert m.exclusive() is True
        await c.set_mode("chat")
        return c, m, audio

    c, m, audio = asyncio.run(go())
    assert not c.holds_claim() and audio == [True, False] and m.stopped == 1
    assert X.claim_talk(locks(), OWNER, wait_s=0) is not None  # free again


def test_a_second_window_supersedes_the_first_which_stops_and_is_told():
    async def go():
        m1, m2 = Meter(), Meter()
        c1, s1, a1 = controller(m1, lambda: X.claim_talk(locks(), OWNER, wait_s=3))
        c2, s2, a2 = controller(m2, lambda: X.claim_talk(locks(), OWNER, wait_s=3))
        await c1.set_mode("talk")
        second = asyncio.ensure_future(c2.set_mode("talk"))
        for _ in range(50):
            await asyncio.sleep(0.02)
            await c1.tick()  # the worker's one-second tick
            if c1.mode == "chat":
                break
        ok = await second
        return c1, s1, a1, m1, c2, ok

    c1, s1, a1, m1, c2, ok = asyncio.run(go())
    assert ok and c2.holds_claim()
    assert c1.mode == "chat" and not c1.holds_claim() and a1[-1] is False and m1.stopped == 1
    assert s1[-1]["reason"] == "superseded" and "another window" in s1[-1]["message"]


def test_a_refused_claim_starts_nothing_billable():
    async def go():
        m = Meter()
        c, states, audio = controller(m, lambda: None)
        ok = await c.set_mode("talk")
        return ok, m, states, audio

    ok, m, states, audio = asyncio.run(go())
    assert ok is False and not m.listening and audio == []
    assert states[-1]["reason"] == "voice_busy"


def test_a_superseded_or_lost_session_cannot_reserve_further_voice():
    from decimal import Decimal

    from diski9.lucy.voice_budget import VoiceMeter
    from diski9.match_research import budget
    from diski9.match_research.lifecycle import InMemoryRepository
    from diski9.research_providers import voice_pricing as vp

    m = VoiceMeter(repo=InMemoryRepository(), config=budget.BudgetConfig(
        monthly_ceiling_usd=Decimal("20")), clock=lambda: __import__("datetime").datetime(
        2026, 12, 16, tzinfo=__import__("datetime").UTC), monotonic=lambda: 0.0, owner_id=OWNER,
        assistant="lucy", pricing=vp.VoicePricing(vp.TEST_FIXTURE), authorise=lambda: None)  # fmt: skip
    held = {"v": True}
    m.exclusive = lambda: held["v"]
    m.start_listening()
    held["v"] = False
    assert m.authorise_tts(10) is False  # no synthesis allowance for a stale session
    m.current = None
    with pytest.raises(V.VoiceRefused):
        m.start_listening()


def test_the_transport_stop_releases_the_claim_even_outside_talk():
    async def go():
        c, *_ = controller(Meter(), lambda: X.claim_talk(locks(), OWNER))
        await c.set_mode("talk")
        await c.stop("disconnected")
        return c

    c = asyncio.run(go())
    assert c.mode == "chat" and not c.holds_claim()
    assert X.claim_talk(locks(), OWNER, wait_s=0) is not None


# ------------------------------------------------------------------ turns across rooms
def test_a_turn_in_another_room_is_refused_while_one_is_running(tmp_path, monkeypatch):
    from diski9.football_tools import FootballStore
    from diski9.lucy import worker as Wk
    from diski9.lucy.demo import demo_owner, demo_runtime, ticking
    from diski9.lucy.engine import TurnResult
    from diski9.lucy.model import ScriptedModel
    from diski9.lucy.sessions import SessionStore
    from diski9.lucy.web import signed_metadata

    from . import demo_store as D

    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)
    path = tmp_path / "demo.sqlite"
    D.build(path)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    inside, release = threading.Event(), threading.Event()

    def slow(*a, **k):
        inside.set()
        release.wait(3)
        return TurnResult("completed", reply="ok", lookup_id="l")

    monkeypatch.setattr(Wk, "run_turn", slow)
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    rooms = [Wk.TextHandler(rt, ScriptedModel([]), store, sessions=SessionStore(clock))
             for _ in range(2)]  # two rooms, one owner  # fmt: skip
    m = signed_metadata(demo_owner().user_id, "sid", "lucy")
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("a", rooms[0].on_text(m, "Who wins?")))
    t.start()
    inside.wait(3)
    out["b"] = rooms[1].on_text(m, "And the draw?")
    release.set()
    t.join()
    assert out["a"].status == "completed"
    assert out["b"].status == "refused" and out["b"].reason == "busy"
    assert rooms[1].on_text(m, "And now?").status == "completed"  # free after the turn
