"""CP9.8 K2 closure addendum: C1 corrections, C3 resumption window, C4 actionable results.

(C2, explicit stream closure, is in ``test_cp98k2_clarifications``.) Controller-level tests
use the real ``TextBridge`` over the scripted engine; the settlement and persistence
tests use the real engine, budget and in-memory research repository.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading

import pytest

from diski9.lucy import cards
from diski9.lucy import voice as V
from diski9.lucy.utterance import classify
from tests.test_cp98b_voice_controller import (
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)

Q1 = "What about Newcastle's chances, assuming their striker is available?"
FIX = "Actually, assume he's unavailable."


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


def ev_of(c):
    out = []
    c._event = lambda n, **f: out.append((n, f))
    return out


# ================================================================== C1 classification
@pytest.mark.parametrize("text", [
    "Actually, assume he's unavailable.", "No, I meant Leeds, not Newcastle.",
    "Sorry, that should be 0.10, not 0.05.", "Make that the away team rather than the home team.",
    "I meant Isak, not Gordon.", "Leeds, not Newcastle.", "Let's assume a fit squad.",
])  # fmt: skip
def test_material_corrections_are_recognised(text):
    assert classify(text) == "correction"


@pytest.mark.parametrize("text", [
    "And suppose their striker is unavailable, how would that change things?",
    "Let's also assume the weather is poor and compare both scenarios.",
    "I mean, that's interesting. What about their Tempo rating?",
    "Actually, what are their recent results?", "Actually their away form has been poor.",
    "Suppose they draw?", "I think Newcastle, not Leeds, will win.",
    "Who wins, not who scores first?", "Instead, how about the draw?",
])  # fmt: skip
def test_additions_hypotheticals_and_ambiguity_are_never_corrections(text):
    assert classify(text) == "turn"


# ================================================================== C1 lifecycle
def correction_flow(*, completed_first=False, card=None, second=FIX, follow=None,
                    corrected=None, after_change=None):  # fmt: skip
    """Q1 is being prepared (or has completed, unspoken); optionally an addition; then the
    owner's ``second``. Returns (controller, handler, room, spoken, events)."""
    gate = threading.Event()

    async def go():
        scripts = [Script(tools=("draft_challenge",), gate=gate, reply="Original answer.",
                          card=card)]  # fmt: skip
        scripts.append(corrected or Script(reply="Corrected answer."))
        if follow:
            scripts.append(Script(reply="Follow-up answer."))
        c, h, room, *_ = controller(*scripts)
        ev = ev_of(c)
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond(Q1)))
        await asyncio.sleep(0.02)
        await cut(a)
        if follow:
            b = asyncio.ensure_future(collect(c.respond(follow)))
            await asyncio.sleep(0.02)
            await cut(b)
        if completed_first:
            gate.set()
            await asyncio.sleep(0.1)
        if after_change:
            after_change(c)
        out = asyncio.ensure_future(collect(c.respond(second)))
        await asyncio.sleep(0.02)
        gate.set()
        spoken = "".join(await out)
        for _ in range(3):
            await settle()
        return c, h, room, spoken, ev

    return run(go())


def test_a_correction_before_completion_supersedes_the_running_operation():
    c, h, room, spoken, ev = correction_flow(card="signed-card")
    assert "Original answer." not in spoken
    assert spoken.startswith(V.shape(V.CORRECTION_ACK)) and spoken.endswith("Corrected answer. ")
    assert c.questions[0].outcome == "corrected_by_owner" and c.questions[0].superseded
    first = room.sent[0][1]
    assert "card" not in first  # obsolete actionable result withheld
    assert [x[0] for x in h.calls] == [Q1, f"{Q1} {FIX}"]  # owner's words, combined
    assert ("supersede", {"upto": 1, "cause": "correction"}) in ev


def test_a_correction_after_completion_keeps_the_record_and_never_speaks_it():
    c, h, room, spoken, ev = correction_flow(completed_first=True)
    assert "Original answer." not in spoken and "Corrected answer." in spoken
    assert room.sent[0][1]["status"] == "completed"  # saved and published once
    assert not c.questions[0].superseded  # completed work is not discarded
    assert h.notices[0][0] == V.CORRECTED_NOTICE  # marked: the earlier assumption
    assert len(h.calls) == 2


def test_a_correction_after_audible_delivery_is_a_barge_in_with_the_full_question():
    async def go():
        c, h, room, *_ = controller(Script(), Script(reply="Corrected answer."))
        await c.set_mode("talk")
        b = Binding()
        first = await collect(c.respond(Q1, binding=b), stop_after=1)
        c.questions[0].audible = True
        b.cb(True, len(first[0]), True)
        out = "".join(await collect(c.respond(FIX)))
        await settle()
        return c, h, out

    c, h, out = run(go())
    assert c.questions[0].outcome == "answered_partial"
    assert h.calls[1][0] == f"{Q1} {FIX}"  # the assumption corrected, with its question
    assert h.notices[0][0] == V.INTERRUPTED_NOTICE  # only what was heard counts as heard


def test_pending_additions_survive_a_correction_and_follow_the_corrected_answer(monkeypatch):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    c, h, room, spoken, ev = correction_flow(follow="And how do Power and Tempo compare?")
    assert spoken.index("Corrected answer.") < spoken.index("Follow-up answer.")
    assert [x[0] for x in h.calls] == [Q1, f"{Q1} {FIX}", "And how do Power and Tempo compare?"]
    assert ("followup", "kept") in [(n, f.get("action")) for n, f in ev]


def test_repeated_corrections_combine_and_are_bounded():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                              Script(tools=("team_ratings",), gate=gate),
                              Script(reply="Twice corrected."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond(Q1)))
        await asyncio.sleep(0.02)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond(FIX)))
        await asyncio.sleep(0.02)
        await cut(b)
        d = asyncio.ensure_future(collect(c.respond("No, I meant Isak, not Gordon.")))
        await asyncio.sleep(0.02)
        await cut(d)
        big = await collect(c.respond("Let's assume " + "x " * 320))
        gate.set()
        await settle()
        return c, h, big

    c, h, big = run(go())
    assert h.calls[2][0] == f"{Q1} {FIX} No, I meant Isak, not Gordon."
    assert [q.outcome for q in c.questions[:2]] == ["corrected_by_owner"] * 2
    assert "".join(big).startswith(V.shape(V.CORRECTION_OVERFLOW)) and len(h.calls) == 3


def test_a_refused_corrected_turn_says_so_and_never_falls_back_to_the_outdated_answer():
    c, h, room, spoken, ev = correction_flow(
        completed_first=True, corrected=Script(status="refused", reason="budget")
    )
    assert "Original answer." not in spoken
    assert spoken.rstrip().endswith(V.shape(V.CORRECTED_REFUSED))
    assert len(h.calls) == 2


def test_a_failed_corrected_turn_is_said_once_and_never_retried():
    c, h, room, spoken, ev = correction_flow(
        completed_first=True, corrected=Script(status="failed", reason="model_failed")
    )
    assert "couldn't get an answer" in spoken and "Original answer." not in spoken
    assert len(h.calls) == 2 and c.questions[1].kind == "corrected"


def test_after_a_match_switch_a_correction_is_an_ordinary_turn_on_the_new_match():
    c, h, room, spoken, ev = correction_flow(
        after_change=lambda c: c.stop_speaking(source="match_switch")
    )
    assert c.questions[0].outcome == "match_switched"
    assert h.calls[1][0] == FIX  # nothing from the switched-away question is combined


# ================================================================== C3 resumption window
def test_a_long_answer_interrupted_late_keeps_a_full_window_for_go_on():
    clock = Clock()

    async def go():
        c, h, *_ = controller(Script(), clock=clock)
        await c.set_mode("talk")
        b = Binding()
        first = await collect(c.respond("Talk me through Newcastle.", binding=b),
                              stop_after=1)  # fmt: skip
        clock.t += 80  # a long answer: 80 s into it when the owner says stop
        await collect(c.respond("stop"))
        b.cb(True, len(first[0]), True)  # its first sentence was heard
        clock.t += 60  # 140 s after admission, 60 s after the last delivery
        await c.tick()
        mid = c.questions[0].outcome
        rest = await collect(c.respond("go on"))
        return c, mid, rest

    c, mid, rest = run(go())
    assert mid is None and rest  # still resumable
    assert c.questions[0].outcome == "answered_spoken"


def test_the_window_is_not_refreshed_by_presence_checks_or_empty_attempts():
    clock = Clock()

    async def go():
        c, h, *_ = controller(Script(pause=0.1, tools=("team_ratings",)), clock=clock)
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        b = Binding()
        a = asyncio.ensure_future(collect(c.respond("Who wins?", binding=b)))
        await asyncio.sleep(0.02)
        await cut(a)
        b.cb(True, 0, False)  # cut before audio: empty, refreshes nothing
        await collect(c.respond("stop"))
        for _ in range(3):
            clock.t += 30
            await collect(c.respond("Lucy?"))  # presence replies refresh nothing
        await c.tick()
        await settle()
        return c

    c = run(go())
    assert c.questions[0].outcome == "expired"


def test_a_stale_report_of_an_older_attempt_does_not_refresh_the_window():
    clock = Clock()

    async def go():
        c, h, *_ = controller(Script(), clock=clock)
        await c.set_mode("talk")
        b1 = Binding()
        first = await collect(c.respond("Talk me through Newcastle.", binding=b1),
                              stop_after=1)  # fmt: skip
        b2 = Binding()
        await collect(c.respond("yeah", binding=b2), stop_after=1)
        await collect(c.respond("stop"))
        clock.t += 85
        b1.cb(True, len(first[0]), True)  # a late report of the OLDER attempt
        clock.t += 10
        await c.tick()
        return c

    c = run(go())
    assert c.questions[0].outcome == "expired"


def test_go_on_with_nothing_pending_is_truthful_and_starts_no_analysis():
    async def go():
        c, h, *_ = controller(Script())
        await c.set_mode("talk")
        await collect(c.respond("stop"))  # paused with nothing owed
        out = await collect(c.respond("carry on"))
        again = await collect(c.respond("go on"))
        return c, h, out, again

    c, h, out, again = run(go())
    assert "".join(out).strip() == V.shape(V.NOTHING_PENDING)  # never "timed out"
    assert "".join(again).strip() == V.shape(V.NOTHING_PENDING)
    assert h.calls == [] and c.pause is None  # the pause ends; nothing revived or paid


# ================================================================== C4 actionable results
def card_flow(action):
    """A spoken reassessment request with a card; ``action`` happens while it runs."""
    gate = threading.Event()
    clock = Clock()

    async def go():
        c, h, room, *_ = controller(
            Script(tools=("draft_challenge",), gate=gate, card="signed-card"),
            Script(reply="Something else."), clock=clock)  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("I think Newcastle deserve +0.1.")))
        await asyncio.sleep(0.02)
        await cut(a)
        await action(c, clock)
        gate.set()
        await settle()
        return c, h, room

    return run(go())


async def _stop(c, clock):
    await collect(c.respond("stop"))


async def _match(c, clock):
    c.stop_speaking(source="match_switch")


async def _expire(c, clock):
    await collect(c.respond("stop"))
    clock.t += V.OWED_EXPIRY_S + 1
    await c.tick()


async def _new_after_stop(c, clock):
    await collect(c.respond("stop"))
    await collect(c.respond("Who wins at Leeds?"))


async def _end(c, clock):
    await c.set_mode("chat")


@pytest.mark.parametrize("action,keeps", [
    (_stop, True), (_match, False), (_expire, False), (_new_after_stop, False), (_end, False),
])  # fmt: skip
def test_actionable_results_are_kept_only_while_their_question_is_valid(action, keeps):
    (
        c,
        h,
        room,
    ) = card_flow(action)
    first = room.sent[0][1]
    assert ("card" in first) is keeps, action.__name__
    assert first["status"] in ("completed", "failed")  # settled and published once
    assert sum(1 for _, r in room.sent if r.get("card")) <= 1  # never duplicated


def test_a_stopped_answer_resumed_deliberately_keeps_its_card():
    async def resume(c, clock):
        await collect(c.respond("stop"))

    c, h, room = card_flow(resume)
    assert room.sent[0][1].get("card") == "signed-card"


def test_a_card_published_before_its_question_became_obsolete_is_refused_server_side():
    """Post-publication: hiding is not the protection. The authoritative checks refuse a
    card once a newer Lucy reply exists in that match (a correction or replacement always
    produces one), and every token expires (10 minutes) and is re-checked on confirm."""
    claims = {"act": "challenge", "seq": 4, "f": 7}
    assert cards.current_state(claims, {}, latest_seq=5) == "stale"
    assert cards.current_state(claims, {}, latest_seq=4) is None
    from diski9.lucy import confirm

    assert confirm.TTL_S == 600


def test_c1_and_c4_settle_once_on_the_real_engine(tmp_path_factory):
    """Real engine, budget and in-memory ledger: a correction while the original runs
    settles both operations once, each with its own reservation; nothing duplicated."""
    import tests.demo_store as D
    from diski9.football_tools import FootballStore
    from diski9.lucy.model import FunctionCall, ModelStep
    from tests.test_cp98l1_simulation import Session, usage

    path = tmp_path_factory.mktemp("k2c") / "demo.sqlite"
    D.build(path)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    gate = threading.Event()

    def script(*a):
        step = steps.pop(0)
        if step == "WAIT":
            gate.wait(3)
            return steps.pop(0)
        return step

    steps = [ModelStep(calls=(FunctionCall("c1", "team_ratings", {}),),
                       usage=usage(12_000, 8_400, 60)), "WAIT",
             ModelStep(text="Unused.", usage=usage(14_000, 8_400, 100)),
             ModelStep(text="Corrected: Brookvale edge it.", usage=usage(11_500, 8_400, 300))]  # fmt: skip

    async def go():
        s = Session(store)
        s.model.script = script
        await s.c.set_mode("talk")
        a = asyncio.ensure_future(collect(s.c.respond("Who wins at Brookvale?")))
        await asyncio.sleep(0.2)
        await cut(a)
        out = asyncio.ensure_future(collect(s.c.respond("Actually, assume a fit squad.")))
        await asyncio.sleep(0.2)
        gate.set()
        text = "".join(await out)
        for _ in range(5):
            await settle()
        s.meter.close()
        return s, text

    s, text = asyncio.run(go())
    lk = [r for r in s.repo.ledger if r["operation"] == "lookup"]
    res = [r for r in lk if r["units"]["kind"] == "reservation"]
    st = [r for r in lk if r["units"]["kind"] == "settlement"]
    assert len(res) == 2 and len(st) == 2  # each operation reserved and settled once
    assert "Corrected: Brookvale edge it." in text and "Unused." not in text
    assert s.c.questions[0].outcome == "corrected_by_owner"
    replies = [r for r in s.replies() if r.get("status") in ("completed", "failed")]
    assert len(replies) == 2 and not any(r.get("card") for r in replies)
