"""CP9.8 K2: the owed-answer lifecycle in the controller (offline, no LiveKit).

The real ``TextBridge`` over the scripted engine of ``test_cp98b_voice_controller``. The
real-SDK behaviour (LiveKit's cancellation, pause and playback reports) is covered in
``test_cp98k2_sdk_harness``; financial and persistence effects with the real engine and
meter in ``test_cp98k2_integration``.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading

from diski9.lucy import voice as V
from diski9.lucy.speech import shape
from tests.test_cp98b_voice_controller import (
    LONG,
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def events(c):
    out = []
    c._event = lambda n, **f: out.append((n, f))
    return out


def outcomes(c):
    return [q.outcome for q in c.questions]


async def cut(task):
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


# ------------------------------------------------------------------ presence checks
def test_a_presence_check_with_nothing_owed_is_a_fixed_reply_and_no_paid_turn():
    async def go():
        c, h, *_ = controller()
        await c.set_mode("talk")
        return h, await collect(c.respond("Lucy, are you there?"))

    h, out = run(go())
    assert "".join(out).strip() == shape(V.PRESENCE_IDLE) and h.calls == []


def test_a_presence_check_while_preparing_keeps_the_owed_answer():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.02)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("Are you there?")))
        await asyncio.sleep(0.02)
        gate.set()
        return c, h, await b

    c, h, out = run(go())
    text = "".join(out)
    assert text.startswith(shape(V.PRESENCE_WORKING)) and shape(LONG).split(".")[0] in text
    assert len(h.calls) == 1 and outcomes(c) == ["answered_spoken"]


# ------------------------------------------------------------------ Stop and Wait (s.6)
def test_stop_keeps_the_answer_acknowledgements_do_not_resume_go_on_does():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.02)
        await cut(a)
        assert await collect(c.respond("stop")) == []
        gate.set()
        await settle()  # the analysis completes while stopped: nothing is spoken
        after_ack = await collect(c.respond("yeah"))
        after_noise = await collect(c.respond("Lucy?"))  # presence: a short reply only
        resumed = await collect(c.respond("carry on"))
        return c, h, after_ack, after_noise, resumed

    c, h, after_ack, after_noise, resumed = run(go())
    assert after_ack == []
    assert "".join(after_noise).strip() == shape(V.PRESENCE_READY)
    assert shape(LONG).split(".")[0] in "".join(resumed)
    assert len(h.calls) == 1 and outcomes(c) == ["answered_spoken"]


def test_wait_ignores_speech_not_for_lucy_and_resumes_on_go_on():
    async def go():
        c, h, *_ = controller(Script(pause=0.1, tools=("team_ratings",)))
        await c.set_mode("talk")
        ev = events(c)
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.01)
        await cut(a)
        await collect(c.respond("hold on"))
        await settle()
        aside = await collect(c.respond("So for everyone watching, Power is about strength."))
        resumed = await collect(c.respond("go on"))
        return c, h, ev, aside, resumed

    c, h, ev, aside, resumed = run(go())
    assert aside == [] and len(h.calls) == 1  # the aside started no paid turn
    assert ("admission", "ignored_while_paused") in [(n, f.get("outcome")) for n, f in ev]
    assert shape(LONG).split(".")[0] in "".join(resumed)


def test_wait_then_a_question_to_lucy_releases_the_kept_answer_without_playing_it():
    async def go():
        c, h, room, *_ = controller(
            Script(pause=0.1, tools=("team_ratings",)), Script(reply="Leeds look stronger.")
        )
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.01)
        await cut(a)
        await collect(c.respond("wait"))
        await settle()
        out = await collect(c.respond("Lucy, what about Leeds?"))
        await settle()
        return c, h, out

    c, h, out = run(go())
    assert "".join(out).strip() == "Leeds look stronger."
    assert outcomes(c) == ["stopped", "answered_spoken"]
    assert h.notices[0][0] == V.UNSPOKEN_NOTICE  # recorded once: nothing of it was heard


def test_the_stop_control_pauses_like_the_phrase():
    async def go():
        c, h, *_ = controller(Script(pause=0.1, tools=("team_ratings",)))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        c.stop_speaking(source="owner_control")
        await cut(a)
        await settle()
        return c

    c = run(go())
    assert c.pause == "stop" and outcomes(c) == [None]
    assert c.detail == "paused_stop" and c.state == "listening"  # not "thinking"


# ------------------------------------------------------------------ follow-ups (s.8)
def test_overflow_is_bounded_and_said_and_starts_no_extra_turn(monkeypatch):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    gate = threading.Event()

    async def go():
        c, h, room, states, _ = controller(Script(tools=("team_ratings",), gate=gate),
                                           Script(reply="Combined."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Question.")))
        await asyncio.sleep(0.01)
        outs = []
        for i in range(4):
            await cut(a)
            a = asyncio.ensure_future(collect(c.respond(f"Addition number {i}.")))
            await asyncio.sleep(0.01)
        gate.set()
        outs.append(await a)
        await settle()
        return c, h, states, outs

    c, h, states, outs = run(go())
    assert [x[0] for x in h.calls] == [
        "Question.", "Addition number 0. Addition number 1. Addition number 2."]  # fmt: skip
    assert "".join(outs[-1]).startswith(shape(V.OVERFLOW_NOTICE))  # the fourth, said
    assert any(s.get("notice") == V.OVERFLOW_NOTICE for s in states)


def test_a_long_addition_over_600_characters_is_not_truncated_silently():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Question.")))
        await asyncio.sleep(0.01)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("x " * 400)))
        await asyncio.sleep(0.01)
        gate.set()
        return c, h, await b

    c, h, out = run(go())
    assert "".join(out).startswith(shape(V.OVERFLOW_NOTICE)) and len(h.calls) == 1


def test_a_refused_follow_up_still_delivers_the_original_and_says_it_is_not_covered(monkeypatch):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)

    async def go():
        c, h, *_ = controller(Script(pause=0.1, tools=("team_ratings",)),
                              Script(status="refused", reason="budget"))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        await cut(a)
        out = await collect(c.respond("And on Tempo?"))
        await settle()
        return c, h, out

    c, h, out = run(go())
    text = "".join(out)
    assert text.index(shape(LONG).split(".")[0]) < text.index(shape(V.FOLLOWUP_REFUSED))
    assert outcomes(c)[0] == "answered_spoken" and len(h.calls) == 2


# ------------------------------------------------------------------ failure and expiry
def test_a_provider_failure_is_said_once_and_never_retried():
    async def go():
        c, h, *_ = controller(Script(status="failed", reason="model_failed", pause=0.1,
                                     tools=("team_ratings",)))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.005)
        await cut(a)
        out = await collect(c.respond("yeah"))  # delivers the failure notice, no retry
        again = await collect(c.respond("yeah"))
        await settle()
        return c, h, out, again

    c, h, out, again = run(go())
    assert "couldn't get an answer" in "".join(out) and again == []
    assert len(h.calls) == 1 and outcomes(c) == ["failed"]


def test_late_completion_after_expiry_is_never_spoken():
    gate = threading.Event()
    clock = Clock()

    async def go():
        c, h, room, states, _ = controller(Script(tools=("team_ratings",), gate=gate),
                                           clock=clock)  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        await cut(a)
        await collect(c.respond("stop"))
        clock.t += V.OWED_EXPIRY_S + 1
        await c.tick()
        gate.set()  # the analysis completes after expiry: it settles, nothing is spoken
        await settle()
        await collect(c.respond("go on"))
        return c, h, states

    c, h, states = run(go())
    assert outcomes(c) == ["expired"] and len(h.calls) == 1
    # K3: truthful - the reply was not yet published when it expired
    assert any(s.get("notice") == V.EXPIRED_UNPUBLISHED for s in states)
    assert h.notices and h.notices[0][0] == V.UNSPOKEN_NOTICE


def test_still_working_is_shown_only_while_the_engine_runs():
    gate = threading.Event()
    clock = Clock()

    async def go():
        c, h, room, states, _ = controller(Script(tools=("team_ratings",), gate=gate),
                                           clock=clock)  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        clock.t += V.STILL_WORKING_S + 0.5
        await c.tick()
        working = [s for s in states if s.get("working") == "still"]
        gate.set()
        await a
        await settle()
        return working, states

    working, states = run(go())
    assert working and working[-1]["state"] in ("thinking", "checking")
    assert states[-1]["state"] == "listening" and "working" not in states[-1]


# ------------------------------------------------------------------ match, end, shutdown
def test_a_match_switch_invalidates_pending_speech_and_drops_the_follow_up(monkeypatch):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("And at home?")))
        await asyncio.sleep(0.01)
        c.stop_speaking(source="match_switch")
        gate.set()
        out = await b
        await settle()
        return c, h, out

    c, h, out = run(go())
    assert out == [] and outcomes(c) == ["match_switched"] and len(h.calls) == 1
    assert c.followup is None


def test_end_talk_and_disconnection_end_every_owed_question():
    for how in ("chat", "disconnected"):

        async def go(how=how):
            c, h, *_ = controller(Script(pause=0.1, tools=("team_ratings",)))
            await c.set_mode("talk")
            a = asyncio.ensure_future(collect(c.respond("Who wins?")))
            await asyncio.sleep(0.01)
            if how == "chat":
                await c.set_mode("chat")
            else:
                await c.stop("disconnected")
            await cut(a)
            await settle()
            return c

        c = run(go())
        assert outcomes(c) == ["ended"] and c.followup is None


# ------------------------------------------------------------------ recovery (s.4.3)
class FakeBinding:
    """A bound handle the test reports on, as LiveKit would."""

    def __init__(self):
        self.bound, self.status, self.handle_id = True, "bound", None
        self.cb = None

    def on_done(self, cb):
        self.cb = cb


def test_recovery_is_bounded_and_exhaustion_is_a_clear_outcome():
    """LiveKit keeps cutting a delivery with no new words: at most two automatic
    redeliveries (``session.say``), then a terminal outcome and an on-screen notice."""

    async def go():
        c, h, room, states, _ = controller(Script())
        await c.set_mode("talk")
        says = []

        def say(stream):
            b = FakeBinding()
            says.append(b)

            async def consume():  # the transport takes one sentence, then cuts it off
                agen = stream.__aiter__()
                with contextlib.suppress(StopAsyncIteration):
                    await agen.__anext__()
                await agen.aclose()
                b.cb(True, 0, False)

            asyncio.ensure_future(consume())
            return b

        c.say_fn = say
        c.user_quiet_since = -1e9
        first = FakeBinding()
        a = asyncio.ensure_future(collect(c.respond("Who wins?", binding=first), stop_after=1))
        await a
        first.cb(True, 0, False)
        for _ in range(60):
            await asyncio.sleep(0.25)
            if c.questions[0].terminal:
                break
        return c, h, states, says

    c, h, states, says = run(go())
    assert len(says) == V.MAX_AUTO_RECOVERIES and outcomes(c) == ["delivery_exhausted"]
    assert len(h.calls) == 1  # never another analytical call
    assert any(s.get("notice") == V.EXHAUSTED_SCREEN for s in states)
    assert h.notices[0][0] == V.UNSPOKEN_NOTICE  # recorded once, nothing claimed heard


def test_refused_synthesis_counts_nothing_as_heard_and_is_not_retried():
    async def go():
        c, h, *_ = controller(Script())
        await c.set_mode("talk")
        c.say_fn = lambda stream: (_ for _ in ()).throw(AssertionError("no recovery"))
        b = FakeBinding()
        out = await collect(c.respond("Who wins?", binding=b))
        c.attempt = None
        c.questions[0].attempt_list[-1].refused = True  # the gate refused its text
        b.cb(False, len("".join(out)), True)  # LiveKit's transcript says it all "played"
        await settle()
        return c, h

    c, h = run(go())
    assert outcomes(c) == ["delivery_exhausted"] and c.questions[0].heard == set()
    assert len(h.calls) == 1


# ------------------------------------------------------------------ accounting
def test_heard_accounting_spans_attempts_and_is_recorded_once():
    async def go():
        c, h, *_ = controller(Script(), Script(reply="Leeds."))
        await c.set_mode("talk")
        b1 = FakeBinding()
        first = await collect(c.respond("Talk me through Newcastle.", binding=b1),
                              stop_after=2)  # fmt: skip
        c.questions[0].audible = True
        b1.cb(True, len(first[0]), True)  # the first sentence was heard in full
        b2 = FakeBinding()
        rest = await collect(c.respond("yeah", binding=b2), stop_after=1)
        b2.cb(True, len(rest[0]) - 3, True)  # cut part-way through the next sentence
        await collect(c.respond("Hang on, what about Leeds?"))
        await settle()
        return c, h, first, rest

    c, h, first, rest = run(go())
    q = c.questions[0]
    assert q.outcome == "answered_partial" and q.heard == {0}
    ((text, marks),) = [n for n in h.notices]
    assert text == V.INTERRUPTED_NOTICE
    assert rest[0] == first[1]  # the cut sentence was repeated, nothing skipped


def test_no_question_is_left_thinking_after_any_terminal_outcome():
    async def go():
        c, h, room, states, _ = controller(Script(status="failed", reason="model_failed"))
        await c.set_mode("talk")
        await collect(c.respond("Who wins?"))
        await settle()
        return states

    states = run(go())
    assert states[-1]["state"] == "listening"


def test_an_acknowledgement_or_duplicate_delivers_on_its_own_vehicle_without_recovery():
    """No ``say_fn``: nothing can recover automatically, so the answer must come from the
    acknowledgement's (or duplicate's) own stream."""
    for second in ("yeah", "What about Newcastle?"):
        gate = threading.Event()

        async def go(second=second, gate=gate):
            c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
            await c.set_mode("talk")
            c.acks.last_turn_acked = True
            a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
            await asyncio.sleep(0.02)
            await cut(a)
            b = asyncio.ensure_future(collect(c.respond(second)))
            await asyncio.sleep(0.02)
            gate.set()
            return c, h, await b

        c, h, out = run(go())
        assert shape(LONG).split(".")[0] in "".join(out), second
        assert len(h.calls) == 1 and outcomes(c) == ["answered_spoken"]


def test_the_stop_control_halts_a_stream_mid_answer_before_livekit_cuts_it():
    """Stop takes effect at once in the controller, whatever the transport does next."""

    async def go():
        c, h, *_ = controller(Script())
        await c.set_mode("talk")
        agen = c.respond("Talk me through Newcastle.").__aiter__()
        first = await agen.__anext__()
        c.stop_speaking(source="owner_control")
        rest = [x async for x in agen]
        return c, first, rest

    c, first, rest = run(go())
    assert first and rest == [] and c.pause == "stop"
