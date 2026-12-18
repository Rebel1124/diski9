"""CP9.8 K2 clarification gate (owner review of K2, section 2): evidence for each question.

Offline, the real ``TextBridge`` over the scripted engine. Tests named ``..._current_gap``
characterise behaviour the clarification report proposes to change (corrections; a stream
closed between chunks); they are to be inverted only if the proposed corrections are
approved. Everything else documents semantics that already hold.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading

from diski9.lucy import voice as V
from tests.test_cp98b_voice_controller import (
    LONG,
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)

FIRST = "What about Newcastle's chances, assuming their main striker is available?"


class Binding:
    bound, status, handle_id = True, "bound", None

    def __init__(self):
        self.cb = None

    def on_done(self, cb):
        self.cb = cb


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


async def cut(task):
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def while_preparing(second):
    """The owner adds ``second`` before any of the first answer is heard."""
    gate = threading.Event()

    async def go():
        c, h, room, *_ = controller(
            Script(tools=("team_ratings",), gate=gate, reply="Original answer."),
            Script(reply="Second answer."),
        )
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond(FIRST)))
        await asyncio.sleep(0.02)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond(second)))
        await asyncio.sleep(0.02)
        gate.set()
        out = "".join(await b)
        await settle()
        return c, h, out

    return run(go())


# ------------------------------------------------------------------ 2.1
def test_an_additional_question_is_answered_after_the_original(monkeypatch):  # Example A
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    c, h, out = while_preparing("And how do their Power and Tempo ratings compare?")
    assert out.split() == ["Original", "answer.", "Second", "answer."]
    assert [q.kind for q in c.questions] == ["ordinary", "follow_up"]


def test_an_explicit_change_of_intention_replaces_the_question():
    c, h, out = while_preparing("Actually, forget that. Let's talk about my portfolio.")
    assert out.strip() == "Second answer." and c.questions[0].outcome == "superseded_by_owner"


def test_a_material_correction_is_never_answered_with_the_outdated_answer():
    """Inverted by K2 closure C1 (was ``..._treated_as_an_addition_current_gap``): the
    outdated answer is not spoken; one combined turn (original + correction) answers."""
    for second in ("Actually, assume he's unavailable for this discussion.",
                   "No, I meant Leeds, not Newcastle.",
                   "Sorry, that should be 0.1, not 0.05."):  # fmt: skip
        c, h, out = while_preparing(second)
        assert "Original answer." not in out and out.strip().endswith("Second answer."), second
        assert c.questions[0].outcome == "corrected_by_owner", second
        assert h.calls[1][0] == f"{FIRST} {second}", second


# ------------------------------------------------------------------ 2.2
def paused_then_expired(kind):
    clock = Clock()

    async def go():
        c, h, room, states, _ = controller(Script(), clock=clock)
        await c.set_mode("talk")
        b = Binding()
        a = asyncio.ensure_future(collect(c.respond("Talk me through Newcastle.", binding=b),
                                          stop_after=1))  # fmt: skip
        first = await a
        c.questions[0].audible = True
        await collect(c.respond(kind))  # Stop/Wait closes the vehicle
        b.cb(True, len(first[0]), True)  # partly delivered: one sentence heard
        clock.t += V.OWED_EXPIRY_S + 1
        await c.tick()
        await settle()
        paused = c.pause
        after = await collect(c.respond("go on"))
        return c, h, paused, after

    return run(go())


def test_a_partly_delivered_answer_paused_by_stop_expires_and_never_revives():
    c, h, paused, after = paused_then_expired("stop")
    assert c.questions[0].outcome == "expired" and paused == "stop"  # pause persists
    # C3: "go on" revives nothing and starts no analysis; one truthful line instead
    assert "".join(after).strip() == V.shape(V.RESUME_EXPIRED) and len(h.calls) == 1
    ((text, _),) = h.notices
    assert text == V.INTERRUPTED_NOTICE  # what was heard is recorded once


def test_a_partly_delivered_answer_paused_by_wait_expires_and_wait_persists():
    c, h, paused, after = paused_then_expired("wait")
    assert c.questions[0].outcome == "expired" and paused == "wait"
    assert "".join(after).strip() == V.shape(V.RESUME_EXPIRED) and len(h.calls) == 1


def test_a_completed_operation_awaiting_resumption_expires_but_still_settled():
    gate = threading.Event()
    clock = Clock()

    async def go():
        c, h, room, *_ = controller(Script(tools=("team_ratings",), gate=gate), clock=clock)
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.02)
        await cut(a)
        await collect(c.respond("stop"))
        gate.set()
        await settle()  # the operation completes while stopped
        clock.t += V.OWED_EXPIRY_S + 1
        await c.tick()
        return c, room

    c, room = run(go())
    assert c.questions[0].outcome == "expired"
    assert room.sent[0][1]["status"] == "completed"  # settled and published once


def test_a_stream_closed_between_chunks_closes_its_attempt_at_once():
    """Inverted by K2 closure C2 (was ``..._only_via_gc_current_gap``): closing the reply
    stream closes the inner delivery stream explicitly, whatever the garbage collector
    does; the attempt's outcome is recorded once."""
    import gc

    async def go():
        c, h, *_ = controller(Script())
        ev = []
        c._event = lambda n, **f: ev.append((n, f))
        await c.set_mode("talk")
        gc.disable()  # no help from the collector
        try:
            agen = c.respond("Talk me through Newcastle.", binding=Binding()).__aiter__()
            await agen.__anext__()
            await agen.aclose()
            closed_at_once = c.attempt is None
        finally:
            gc.enable()
        await settle()
        return closed_at_once, ev

    closed_at_once, ev = run(go())
    assert closed_at_once
    assert [f["outcome"] for n, f in ev if n == "delivery"] == ["cancelled_before_audio"]


# ------------------------------------------------------------------ 2.3
def test_a_follow_up_is_never_dispatched_once_stop_arrives_before_the_original_is_released(
    monkeypatch,
):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate, reply="One. Two."),
                              Script(reply="Follow-up."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Q1?")))
        await asyncio.sleep(0.02)
        await cut(a)
        agen = c.respond("And at home?", binding=Binding()).__aiter__()
        gate.set()
        await agen.__anext__()  # "One." released; "Two." not yet
        c.stop_speaking(source="owner_control")
        rest = [x async for x in agen]
        await settle()
        return c, h, rest

    c, h, rest = run(go())
    assert rest == [] and [x[0] for x in h.calls] == ["Q1?"]  # follow-up never dispatched
    assert c.followup is not None and c.pause == "stop"  # kept for a deliberate "go on"


def test_every_dropped_follow_up_is_attributable(monkeypatch):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    for how, reason in (("match", "match_switch"), ("change", "change_of_intention"),
                        ("end", "talk_off")):  # fmt: skip
        gate = threading.Event()

        async def go(how=how, gate=gate):
            c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                                  Script(reply="New."))  # fmt: skip
            ev = []
            c._event = lambda n, **f: ev.append((n, f))  # noqa: B023 - the lambda arguments, not the loop
            await c.set_mode("talk")
            a = asyncio.ensure_future(collect(c.respond("Q1?")))
            await asyncio.sleep(0.02)
            await cut(a)
            b = asyncio.ensure_future(collect(c.respond("And at home?")))
            await asyncio.sleep(0.02)
            if how == "match":
                c.stop_speaking(source="match_switch")
            elif how == "change":
                await cut(b)
                b = asyncio.ensure_future(collect(c.respond("Never mind, let's talk about Leeds.")))
            else:
                await c.set_mode("chat")
            gate.set()
            await b
            await settle()
            return h, ev

        h, ev = run(go())
        drops = [f for n, f in ev if n == "followup" and f["action"] == "dropped"]
        assert drops and drops[0]["reason"] == reason, how
        assert "And at home?" not in [x[0] for x in h.calls], how


# ------------------------------------------------------------------ 2.4
def test_worst_case_synthesis_per_question_is_bounded_by_the_attempt_limit():
    """Every vehicle counts (deliberate resumption included): a question is voiced at
    most MAX_ATTEMPTS times in full, then ends delivery_exhausted."""

    async def go():
        c, h, *_ = controller(Script())
        await c.set_mode("talk")
        sent = 0
        b = Binding()
        out = await collect(c.respond("Talk me through Newcastle.", binding=b))
        sent += len("".join(out))
        b.cb(True, 0, False)  # cut before any of it was heard
        for _ in range(6):
            b = Binding()
            out = await collect(c.respond("go on", binding=b))
            sent += len("".join(out))
            if b.cb:
                b.cb(True, 0, False)
        await settle()
        return c, h, sent

    c, h, sent = run(go())
    full = len(" ".join(V.shape(s) for s in LONG.split(". "))) + 3
    assert c.questions[0].outcome == "delivery_exhausted" and c.questions[0].attempts == 4
    assert sent <= V.MAX_ATTEMPTS * full and len(h.calls) == 1


def test_question_and_attempt_ids_are_unique_and_increasing_in_a_session():
    async def go():
        c, h, *_ = controller(Script(reply="A."), Script(reply="B."), Script(reply="C."))
        ev = []
        c._event = lambda n, **f: ev.append((n, f))
        await c.set_mode("talk")
        for q in ("One?", "Two?", "Three?"):
            await collect(c.respond(q))
            await settle()
        return ev

    ev = run(go())
    qids = [f["turn"] for n, f in ev if n == "question" and f["phase"] == "admitted"]
    aids = [f["attempt"] for n, f in ev if n == "attempt" and f["phase"] == "start"]
    assert qids == [1, 2, 3] and aids == sorted(set(aids)) and len(aids) == 3
