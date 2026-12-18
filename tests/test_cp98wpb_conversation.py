"""CP9.8 WP-B: conversational mechanics (offline; no LiveKit server, no provider).

B1 - the speech-state gate (no paid dispatch while LiveKit reports the owner speaking;
consolidation and deduplication before dispatch; margin, bound and ceiling);
B2 - bounded supersession (one combined question before any audio; at most two per chain);
audible attribution; persistence and heard-only recall of merged fragments; idempotent
match switching; the paused-microphone idle limit; oversized typed messages.
Real-SDK reproductions are in ``test_cp98wpb_sdk.py``.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from datetime import UTC, datetime

import pytest

from diski9.lucy import voice as V
from diski9.lucy import voice_timeline as T
from diski9.lucy.sessions import MERGED_LOOKUP, MERGED_MARK, Thread, Turn
from diski9.lucy.speech import shape
from diski9.lucy.talk_context import TalkContext
from tests.test_cp98b_voice_controller import (
    LONG,
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)
from tests.test_cp98l1_simulation import env, store  # noqa: F401


def events(c):
    out = []
    c._event = lambda n, **f: out.append((n, f))
    return out


async def cut(task):
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def texts(h):
    return [x[0] for x in h.calls]


@pytest.fixture
def fast_gate(monkeypatch):
    monkeypatch.setattr(V, "GATE_POLL_S", 0.01)


# ================================================================== consolidation (absorb)
CHAIN7 = "So looking at the Leeds against Fulham match, how much weight would you put on recent"


def test_chain_7_cumulative_transcripts_replace_never_duplicate():
    """Chain 7: additions of 105, 110 (= 105 + " form") and 209 characters, each repeating
    the earlier words and extending them, became three extra paid turns."""
    a = CHAIN7 + " results at home and"  # stands for the 105-character commit
    b = a + " form"  # 110: the same words plus one
    c = b + ", and do you think Fulham's away record should move the totals line at all?"
    parts, act = V.absorb([], a)
    assert (parts, act) == ([a], "added")
    parts, act = V.absorb(parts, b)
    assert (parts, act) == ([b], "cumulative")
    parts, act = V.absorb(parts, c)
    assert (parts, act) == ([c], "cumulative") and len(parts) == 1


def test_duplicates_and_additions():
    parts, _ = V.absorb([], "What about Newcastle?")
    assert V.absorb(parts, "what about newcastle") == (parts, "duplicate")
    assert V.absorb(parts, "Newcastle?") == (parts, "duplicate")  # a tail already held
    parts2, act = V.absorb(parts, "And their away form.")
    assert act == "added" and parts2 == ["What about Newcastle?", "And their away form."]
    assert V.absorb(parts2, "and their away form, mostly")[1] == "cumulative"
    assert V.absorb(parts, "  ")[1] == "duplicate"


def test_limits_are_explicit_never_truncated():
    big = "x" * 2001
    assert V.absorb([], big) == ([], "overflow")  # over the per-message capacity
    parts = ["Q " * 400]  # an 800-character question
    for i in range(3):
        parts, act = V.absorb(parts, f"addition number {i} here")
        assert act == "added"
    assert V.absorb(parts, "a fourth addition")[1] == "overflow"  # three additions at most
    assert V.absorb(["Q"], "y" * 601)[1] == "overflow"  # additions: 600 characters
    assert V.absorb(["Q " * 900], "z" * 250)[1] == "overflow"  # merged at most 2,000


# ================================================================== B1: the gate
def gate_controller(*scripts, **kw):
    c, h, room, states, audio = controller(*scripts, **kw)
    return c, h, room, states, audio


def test_a_clean_question_is_never_held(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Brookvale."))
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        c.on_user_state("listening")  # the owner stopped before LiveKit committed
        out = await collect(c.respond("Who wins?"))
        await settle()
        return h, out, ev

    h, out, ev = run(go())
    assert texts(h) == ["Who wins?"] and "".join(out).strip() == shape("Brookvale.")
    assert not [f for n, f in ev if n == "gate"]


def test_a_short_complete_question_keeps_its_responsiveness(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Because of their press."))
        await c.set_mode("talk")
        c.on_user_state("listening")
        t0 = asyncio.get_running_loop().time()
        out = await collect(c.respond("Why?"))
        return h, out, asyncio.get_running_loop().time() - t0

    h, out, took = run(go())
    assert texts(h) == ["Why?"] and out and took < 0.5


def test_a_premature_commit_is_held_until_the_owner_stops_plus_the_margin(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="One answer."))
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        await asyncio.sleep(0.4)
        calls_while_speaking = len(h.calls)
        c.on_user_state("listening")
        await asyncio.sleep(0.15)
        calls_in_margin = len(h.calls)
        out = await a
        await settle()
        return c, h, out, ev, calls_while_speaking, calls_in_margin

    c, h, out, ev, during, margin = run(go())
    assert during == 0 and margin == 0  # nothing reserved or dispatched while speaking
    assert texts(h) == ["What about Newcastle"] and "".join(out).strip() == shape("One answer.")
    phases = [f["phase"] for n, f in ev if n == "gate"]
    assert phases == ["hold", "released"]
    rel = next(f for n, f in ev if n == "gate" and f["phase"] == "released")
    assert rel["held_s"] >= V.GATE_MARGIN_S and rel["outcome"] == "admitted"
    m = c.questions[-1].speech.timeline.measures()
    assert m["gate_outcome"] == "released" and m["gate_commits"] == 1
    assert m["admitted_while_speaking"] is False


def test_further_finals_are_consolidated_into_one_paid_question(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Combined answer."))
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        await asyncio.sleep(0.05)
        await cut(a)  # LiveKit interrupted the first vehicle when the owner carried on
        b = asyncio.ensure_future(collect(c.respond("and their away form")))
        await asyncio.sleep(0.05)
        c.on_user_state("listening")
        out = await b
        await settle()
        return h, out, ev

    h, out, ev = run(go())
    assert texts(h) == ["What about Newcastle and their away form"]  # one paid dispatch
    assert "".join(out).strip() == shape("Combined answer.")
    assert [f.get("action") for n, f in ev if n == "gate" and f["phase"] == "consolidated"] \
        == ["added"]  # fmt: skip


def test_cumulative_and_duplicate_finals_during_the_hold(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        tasks = []
        for t in (CHAIN7, CHAIN7 + " form", CHAIN7 + " form", CHAIN7 + " form at home?"):
            tasks.append(asyncio.ensure_future(collect(c.respond(t))))
            await asyncio.sleep(0.03)
        c.on_user_state("listening")
        outs = await asyncio.gather(*tasks)
        await settle()
        return h, outs

    h, outs = run(go())
    assert texts(h) == [CHAIN7 + " form at home?"]  # one question, no duplication
    assert sum(1 for o in outs if o) == 1  # only the newest vehicle speaks


def test_the_margin_restarts_when_the_owner_resumes(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about")))
        await asyncio.sleep(0.05)
        c.on_user_state("listening")
        await asyncio.sleep(0.15)  # inside the margin
        c.on_user_state("speaking")  # resumes
        await asyncio.sleep(0.4)  # longer than the margin, but speaking
        during = len(h.calls)
        c.on_user_state("listening")
        await a
        await settle()
        return h, during

    h, during = run(go())
    assert during == 0 and texts(h) == ["What about"]


def test_past_the_bound_it_is_never_dispatched_while_the_owner_still_speaks(fast_gate, monkeypatch):
    monkeypatch.setattr(V, "GATE_HOLD_S", 0.2)
    monkeypatch.setattr(V, "GATE_CEILING_S", 5.0)

    async def go():
        c, h, *_ = gate_controller(Script(reply="Answer."))
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("A long question that keeps")))
        await asyncio.sleep(0.6)  # past the 0.2 s bound, still speaking
        during = len(h.calls)
        c.on_user_state("listening")
        out = await a
        await settle()
        return h, ev, during, out

    h, ev, during, out = run(go())
    assert during == 0 and texts(h) == ["A long question that keeps"] and out
    phases = [f["phase"] for n, f in ev if n == "gate"]
    assert phases == ["hold", "extended", "released"]


def test_at_the_ceiling_the_question_is_set_aside_with_a_notice_not_lost_silently(
    fast_gate, monkeypatch
):
    monkeypatch.setattr(V, "GATE_HOLD_S", 0.1)
    monkeypatch.setattr(V, "GATE_CEILING_S", 0.3)

    async def go():
        c, h, room, states, _ = gate_controller(Script(reply="Answer."))
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        out = await asyncio.wait_for(collect(c.respond("Never ending")), 3.0)
        await settle()
        return c, h, states, ev, out

    c, h, states, ev, out = run(go())
    assert h.calls == [] and out == [] and c.pending is None  # nothing dispatched or charged
    assert any(s.get("notice") == V.GATE_ABANDONED for s in states)  # said on screen
    assert [f["phase"] for n, f in ev if n == "gate"][-1] == "abandoned"


def test_acknowledgements_during_the_hold_start_nothing_presence_is_answered(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        await asyncio.sleep(0.03)
        ack = await collect(c.respond("yeah"))
        here = await collect(c.respond("Lucy, are you there?"))
        c.on_user_state("listening")
        out = await a
        await settle()
        return h, ack, here, out

    h, ack, here, out = run(go())
    assert ack == [] and "".join(here).strip().startswith("I'm here")
    assert texts(h) == ["What about Newcastle"] and out


def test_a_change_of_intention_during_the_hold_replaces_what_was_held(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Leeds answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        await asyncio.sleep(0.03)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("Forget that, what about Leeds?")))
        await asyncio.sleep(0.03)
        c.on_user_state("listening")
        await b
        await settle()
        return h

    h = run(go())
    assert texts(h) == ["Forget that, what about Leeds?"]


def test_stop_during_the_hold_keeps_the_question_and_speaks_nothing(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        await asyncio.sleep(0.03)
        c.stop_speaking()  # the Stop control
        c.on_user_state("listening")
        out = await a
        await settle()
        return c, h, out

    c, h, out = run(go())
    assert texts(h) == ["What about Newcastle"]  # the question stands (K2: Stop keeps it)
    assert out == [] and c.pause == "stop"  # nothing spoken while paused


@pytest.mark.parametrize("how", ["end", "match", "context_mismatch"])
def test_end_or_a_match_change_drops_the_held_question_unpaid(fast_gate, how):
    async def go():
        c, h, room, states, _ = gate_controller(Script(reply="Answer."),
                                                Script(reply="Other."))  # fmt: skip
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        await asyncio.sleep(0.03)
        if how == "end":
            await c.set_mode("chat")
        elif how == "match":
            c.stop_speaking(source="match_switch")
        else:  # the next words arrive under another match: the held one is not sent
            c.context.update({"kind": "none", "seq": 99})
            await cut(a)
            a = asyncio.ensure_future(collect(c.respond("and generally?")))
            await asyncio.sleep(0.03)
        c.on_user_state("listening")
        out = await asyncio.wait_for(a, 3.0)
        await settle()
        return c, h, states, ev, out

    c, h, states, ev, out = run(go())
    drops = [f for n, f in ev if n == "gate" and f["phase"] == "dropped"]
    assert drops and c.pending is None
    assert "What about Newcastle" not in texts(h)  # never dispatched for the old context
    if how != "end":
        assert any(s.get("notice") == V.GATE_DROPPED for s in states)  # not silent


def test_a_stale_gate_timer_ends_quietly(fast_gate):
    async def go():
        c, h, *_ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about")))
        await asyncio.sleep(0.03)
        p = c.pending
        await c.set_mode("chat")  # dropped
        await asyncio.sleep(0.1)
        return c, h, p, await a

    c, h, p, out = run(go())
    assert p.outcome == "dropped" and p.task.done() and h.calls == [] and out == []


# ================================================================== B2: bounded supersession
def test_an_addition_before_audio_merges_into_one_question_and_one_answer():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                              Script(reply="Combined."))  # fmt: skip
        ev = events(c)
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.02)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("And their away form?")))
        await asyncio.sleep(0.02)
        gate.set()
        out = await b
        await settle()
        return c, h, out, ev

    c, h, out, ev = run(go())
    assert texts(h) == ["What about Newcastle?", "What about Newcastle? And their away form?"]
    assert "".join(out).strip() == shape("Combined.")  # one audible answer, no fragment's
    assert [q.outcome for q in c.questions] == ["merged", "answered_spoken"]
    assert c.questions[0].superseded and c.questions[1].merges == 1
    assert ("supersede", {"upto": 1, "cause": "merge"}) in ev


def test_at_most_two_supersessions_then_the_existing_follow_up():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                              Script(tools=("team_ratings",), gate=gate),
                              Script(tools=("team_ratings",), gate=gate),
                              Script(reply="Follow-up answer."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Question one.")))
        await asyncio.sleep(0.02)
        for t in ("Addition one.", "Addition two.", "Addition three."):
            await cut(a)
            a = asyncio.ensure_future(collect(c.respond(t)))
            await asyncio.sleep(0.02)
        gate.set()
        await a
        await settle()
        return c, h

    c, h = run(go())
    assert texts(h)[:3] == ["Question one.", "Question one. Addition one.",
                            "Question one. Addition one. Addition two."]  # fmt: skip
    assert texts(h)[3] == "Addition three."  # the follow-up past the bound
    kinds = [(q.kind, q.outcome) for q in c.questions]
    assert kinds[:3] == [("ordinary", "merged"), ("merged", "merged"),
                         ("merged", "answered_spoken")]  # fmt: skip
    assert kinds[3][0] == "follow_up"


def test_no_merge_once_the_answer_is_audible_it_is_a_barge_in():
    async def go():
        c, h, *_ = controller(Script(reply=LONG), Script(reply="New."))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Who wins?"), stop_after=1))
        await asyncio.sleep(0.05)
        c.on_agent_state("speaking")  # the first reply sentence is playing
        await a
        out = await collect(c.respond("And Leeds?"))
        await settle()
        return c, h, out

    c, h, out = run(go())
    assert c.questions[0].audible and c.questions[0].outcome == "answered_partial"
    assert texts(h) == ["Who wins?", "And Leeds?"]  # never merged after audio


def test_uncertain_audio_blocks_a_merge():
    """A question whose reply joined a delivery already playing may be audible: never
    merged on an invented attribution."""
    q = V.Question(1, None, 0.0)  # type: ignore[arg-type]
    assert not V.VoiceController._audio_started(q)
    q.audio_uncertain = True
    assert V.VoiceController._audio_started(q)
    q2 = V.Question(2, None, 0.0)  # type: ignore[arg-type]
    q2.partial.add(0)
    assert V.VoiceController._audio_started(q2)


def test_a_correction_and_a_change_keep_their_own_semantics():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                              Script(reply="Corrected."), Script(reply="Leeds."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Newcastle, assuming Isak plays?")))
        await asyncio.sleep(0.02)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("Actually, assume he's out.")))
        await asyncio.sleep(0.02)
        gate.set()
        out = await b
        await settle()
        change = await collect(c.respond("Forget that, what about Leeds?"))
        await settle()
        return c, h, out, change

    c, h, out, change = run(go())
    assert c.questions[0].outcome == "corrected_by_owner"  # not "merged"
    assert c.questions[1].kind == "corrected"
    assert "".join(out).startswith(shape(V.CORRECTION_ACK))
    assert texts(h)[-1] == "Forget that, what about Leeds?"


def test_a_duplicate_final_while_preparing_starts_nothing():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle at home?")))
        await asyncio.sleep(0.02)
        await cut(a)
        b = asyncio.ensure_future(collect(c.respond("Newcastle at home?")))
        await asyncio.sleep(0.02)
        gate.set()
        out = await b
        await settle()
        return c, h, out

    c, h, out = run(go())
    assert texts(h) == ["What about Newcastle at home?"] and out  # answered once


def test_a_merge_never_crosses_matches():
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                              Script(reply="General."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.02)
        await cut(a)
        c.context.update({"kind": "none", "seq": 50})
        b = asyncio.ensure_future(collect(c.respond("And in general?")))
        await asyncio.sleep(0.02)
        gate.set()
        await b
        await settle()
        return c, h

    c, h = run(go())
    assert "What about Newcastle? And in general?" not in texts(h)
    assert c.questions[0].outcome != "merged"


# ================================================================== audible attribution
def _q(qid, kinds):
    sp = V.TurnSpeech(asyncio.get_event_loop_policy().new_event_loop(), lambda: True,
                      V.Acknowledger(), V.TurnTimeline())  # fmt: skip
    for k in kinds:
        sp.segments.append(V.Segment(f"{k} text", f"{k} text", k))
    q = V.Question(qid, sp, 0.0)
    return q


def test_delivery_onset_marks_only_the_first_item_audible():
    c, *_ = controller(Script())
    q1, q2 = _q(1, ["ack", "reply"]), _q(2, ["reply"])
    a = V.Attempt(1, "follow_on")
    a.items = [(q1, 0, "ack"), (q1, 1, "reply"), (q2, 0, "reply")]
    c.questions = [q1, q2]
    c.attempt = a
    c.on_agent_state("speaking")
    assert not q1.audible and q1.audio_uncertain  # its acknowledgement is what plays
    assert not q2.audible and q2.audio_uncertain  # queued behind: may be playing
    q3 = _q(3, ["reply"])
    b = V.Attempt(2, "reply")
    b.items = [(q3, 0, "reply")]
    c.questions, c.attempt, c.agent_speaking = [q3], b, False
    c.on_agent_state("speaking")
    assert q3.audible  # its own reply sentence is the first item


def test_reports_distinguish_heard_partly_heard_and_unheard():
    c, *_ = controller(Script())
    q = _q(1, ["reply", "reply", "reply"])
    a = V.Attempt(1, "reply")
    a.items = [(q, 0, "aaaa"), (q, 1, "bbbb"), (q, 2, "cccc")]
    q.attempt_list.append(a)
    c.questions = [q]
    c._attempt_report(a, True, 7, True)  # "aaaa " heard, "bb" of the second
    assert q.heard == {0} and q.partial == {1} and q.audible


# ================================================================== persistence and recall
def _turns(lookup="L1"):
    now = datetime.now(UTC)
    return [
        Turn("owner", "Earlier question", now, ("lookup:L0",)),
        Turn("lucy", "Earlier answer", now),
        Turn("owner", "What about Newcastle", now, (f"lookup:{lookup}", "voice:spoken")),
        Turn("notice", "You moved on...", now, status="failed"),
        Turn("notice", "Lucy was interrupted here...", now, ("voice:heard:5",)),
        Turn("owner", "What about Newcastle and their form", now, ("lookup:L2",)),
        Turn("lucy", "Combined answer", now),
    ]


def test_a_merged_fragment_leaves_the_working_conversation_but_not_the_audit_record():
    t = Thread(7)
    stored = _turns()
    for x in stored:
        t.add(x)
    t.add(Turn("notice", V.MERGED_NOTICE, datetime.now(UTC),
               (MERGED_MARK, f"{MERGED_LOOKUP}L1")))  # fmt: skip
    shown = [x.text for x in t.turns]
    assert "What about Newcastle" not in shown and "You moved on..." not in shown
    assert V.MERGED_NOTICE not in shown
    assert "Lucy was interrupted here..." in shown  # other notices are never touched
    assert [x.text for x in t.history()] == ["Earlier question", "Earlier answer",
                                             "What about Newcastle and their form",
                                             "Combined answer"]  # fmt: skip
    assert len(stored) == 7  # the stored rows themselves are untouched (audit)
    assert t.added == 8  # counted, so ``since`` stays correct


def test_a_merged_completed_but_unheard_reply_is_never_recalled_as_said():
    from diski9.lucy.recall import render

    now = datetime.now(UTC)
    t = Thread(7)
    for x in [Turn("owner", "What about", now, ("lookup:F1", "voice:spoken")),
              Turn("lucy", "Go on, I'm listening.", now),
              Turn("owner", "What about Leeds at home", now, ("lookup:F2", "voice:spoken")),
              Turn("lucy", "Leeds are strong at home.", now)]:  # fmt: skip
        t.add(x)
    t.add(Turn("notice", V.MERGED_NOTICE, now, (MERGED_MARK, f"{MERGED_LOOKUP}F1")))
    out = render(t.turns)
    assert [r["text"] for r in out] == ["What about Leeds at home", "Leeds are strong at home."]


def test_reloading_history_applies_the_same_rule():
    from diski9.lucy.sessions import _turn

    rows = [{"role": x.role, "body": x.text, "created_at": x.at, "checked": list(x.checked),
             "status": x.status, "seq": i} for i, x in enumerate(_turns())]  # fmt: skip
    rows.append(
        {
            "role": "notice",
            "body": V.MERGED_NOTICE,
            "created_at": datetime.now(UTC),
            "checked": [MERGED_MARK, f"{MERGED_LOOKUP}L1"],
            "status": "ok",
            "seq": 9,
        }
    )
    t = Thread(7)
    for r in rows:
        t.add(_turn(r))
    assert "What about Newcastle" not in [x.text for x in t.turns]


def test_the_controller_records_the_merged_audit_notice_with_the_lookup():
    async def go():
        c, h, *_ = controller(Script(reply="Fragment answer."))
        await c.set_mode("talk")
        q = V.Question(1, V.TurnSpeech(asyncio.get_running_loop(), lambda: True,
                                       V.Acknowledger(), V.TurnTimeline()), 0.0)  # fmt: skip
        q.speech.result = {"status": "failed", "lookup": "abc123", "fixture_id": 7}
        q.outcome, q.merged = "merged", True
        recorded = []

        async def rn(text, marks, *, fixture_id=None, required=False):
            recorded.append((text, marks, fixture_id))
            return True

        c.bridge.record_notice = rn
        await c._record(q)
        return recorded

    recorded = run(go())
    # WP-C: also marked informational (never makes a confirmation card stale by itself)
    assert recorded == [(V.MERGED_NOTICE, (MERGED_MARK, f"{MERGED_LOOKUP}abc123", V.INFO_MARK), 7)]


# ================================================================== match switching
def ctx():
    return TalkContext(lambda fid: fid in (7, 8, 9))


def upd(c, **body):
    return c.update(body)


def test_one_stop_per_genuine_change_none_for_redraw_or_its_acknowledgement():
    c = ctx()
    upd(c, kind="match", fixture_id=7, seq=1)
    assert c.stop_needed(True) is False  # the session's first context
    upd(c, kind="pending", target=7, seq=2)
    assert c.stop_needed(True) is False  # a redraw of the match shown
    upd(c, kind="match", fixture_id=7, seq=3)
    assert c.stop_needed(True) is False
    upd(c, kind="pending", target=8, seq=4)
    assert c.stop_needed(True) is True  # a genuine change: one stop, at once
    upd(c, kind="match", fixture_id=8, seq=5)
    assert c.stop_needed(True) is False  # its acknowledgement: no second stop
    upd(c, kind="none", seq=6)
    assert c.stop_needed(True) is True  # a change without a pending first
    upd(c, kind="pending", seq=7)  # an unknown target: conservative
    assert c.stop_needed(True) is True
    upd(c, kind="match", fixture_id=9, seq=8)
    assert c.stop_needed(True) is False


def test_late_messages_are_rejected_and_change_nothing():
    c = ctx()
    upd(c, kind="match", fixture_id=7, seq=10)
    c.stop_needed(True)
    ack = upd(c, kind="match", fixture_id=8, seq=9)
    assert ack["ok"] is False and ack["reason"] == "stale" and c.fixture_id == 7


def test_nothing_live_means_no_stop_but_the_transition_is_followed():
    c = ctx()
    upd(c, kind="match", fixture_id=7, seq=1)
    c.stop_needed(False)
    upd(c, kind="pending", target=8, seq=2)
    assert c.stop_needed(False) is False
    upd(c, kind="match", fixture_id=8, seq=3)
    assert c.stop_needed(True) is True  # speech about the old match still live: stopped


def test_admissions_wait_while_a_match_is_loading():
    async def go():
        c, h, room, states, _ = controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.context.update({"kind": "pending", "target": 8, "seq": 500})
        await collect(c.respond("Who wins?"))
        return h, states

    h, states = run(go())
    assert h.calls == [] and any(s.get("context") == "pending" for s in states)


def test_the_worker_stops_once_per_transition():
    import inspect

    from diski9.lucy import voice_worker as VW

    src = inspect.getsource(VW.talk_entrypoint)
    assert "talk_ctx.stop_needed(" in src and 'stop_speaking(source="match_switch")' in src


# ================================================================== paused idle
class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class SettlingMeter:
    def __init__(self):
        self.listening, self.stopped, self.settled = False, 0, 0
        self.exclusive = None
        self.stop_reason = None

    def start_listening(self):
        self.listening = True

    def stop_listening(self):
        self.listening = False
        self.stopped += 1
        self.settled += 1  # the open recognition block settles on what was used

    def tick(self):
        return None

    def authorise_tts(self, chars):
        return True


def test_paused_with_stop_talk_ends_after_120_s_and_settles():
    async def go():
        clock, meter = Clock(), SettlingMeter()
        c, h, room, states, audio = controller(clock=clock, meter=meter)
        ev = events(c)
        await c.set_mode("talk")
        c.stop_speaking()  # Stop
        clock.t += 119
        await c.tick()
        before = (c.mode, meter.stopped)
        clock.t += 2
        await c.tick()
        return c, states, ev, meter, before, audio

    c, states, ev, meter, before, audio = run(go())
    assert before == ("talk", 0)
    assert c.mode == "chat" and meter.stopped == 1 and audio[-1] is False
    last = states[-1]
    assert last["state"] == "paused" and last["reason"] == "paused_idle" and last["message"]
    assert ("pause", {"kind": "stop", "action": "expired", "source": "idle"}) in ev


def test_resume_cancels_the_countdown_and_repeated_stop_does_not_restart_it():
    async def go():
        clock = Clock()
        c, *_ = controller(clock=clock)
        c.say_fn = lambda gen: None
        await c.set_mode("talk")
        c.stop_speaking()
        clock.t += 100
        c.resume_control()  # Resume
        clock.t += 100
        await c.tick()
        resumed_alive = c.mode
        c.stop_speaking()
        clock.t += 60
        c.stop_speaking()  # repeated Stop: the countdown keeps its start
        clock.t += 61
        await c.tick()
        return resumed_alive, c.mode

    alive, after = run(go())
    assert alive == "talk" and after == "chat"


def test_wait_and_ordinary_conversation_keep_the_normal_idle_limit():
    async def go():
        clock = Clock()
        c, *_ = controller(clock=clock)
        await c.set_mode("talk")
        c.wait_control()
        clock.t += 200
        await c.tick()
        return c.mode

    assert run(go()) == "talk"


def test_paused_idle_waits_for_a_running_analysis():
    gate = threading.Event()

    async def go():
        clock = Clock()
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate), clock=clock)
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.02)
        c.stop_speaking()
        clock.t += 130
        await c.tick()
        running = c.mode
        gate.set()
        await cut(a)
        await settle()
        await c.tick()
        return running, c.mode

    running, after = run(go())
    assert running == "talk" and after == "chat"


def test_no_automatic_reconnection_after_expiry():
    async def go():
        clock, meter = Clock(), SettlingMeter()
        c, *_ = controller(clock=clock, meter=meter)
        await c.set_mode("talk")
        c.stop_speaking()
        clock.t += 121
        await c.tick()
        for _ in range(3):
            clock.t += 60
            await c.tick()
        return c.mode, meter.listening

    assert run(go()) == ("chat", False)


# ================================================================== oversized typed messages
def test_an_oversized_typed_message_is_refused_explicitly_not_truncated():
    from diski9.lucy.engine import MESSAGES
    from diski9.lucy.worker import parse_message

    text, _ = parse_message("x" * 5000)
    assert len(text) == 2001  # refused by the engine ("message_too_long"), never cut short
    text2, fid = parse_message('{"text": "' + "y" * 3000 + '", "fixture_id": 7}')
    assert len(text2) == 2001 and fid == 7
    assert parse_message("x" * 2000)[0] == "x" * 2000  # at the limit: unchanged
    assert "too long" in MESSAGES["message_too_long"]


# ================================================================== schema
def test_every_new_event_is_schema_clean():
    tl = T.Timeline(None)
    rows = [
        ("gate", {"phase": "hold", "speaking": True, "commits": 1, "parts": 1, "chars": 20}),
        (
            "gate",
            {
                "phase": "consolidated",
                "action": "cumulative",
                "commits": 2,
                "parts": 1,
                "chars": 30,
            },
        ),
        (
            "gate",
            {
                "phase": "released",
                "outcome": "merged",
                "commits": 2,
                "parts": 1,
                "chars": 30,
                "held_s": 0.42,
                "extended": False,
            },
        ),
        ("gate", {"phase": "dropped", "reason": "context_changed", "commits": 1, "parts": 1}),
        ("merge", {"action": "added", "of": 3, "turn": 4, "merges": 1, "running": True}),
        (
            "admission",
            {"outcome": "held_cumulative", "words": 9, "overlapped": False, "while_speaking": True},
        ),
        ("question", {"turn": 4, "phase": "admitted", "kind": "merged"}),
        ("pause", {"kind": "stop", "action": "expired", "source": "idle"}),
        ("supersede", {"upto": 3, "cause": "merge"}),
    ]
    for name, f in rows:
        assert tl.line(name, **f) == {"event": name, **f}, name
    assert tl.dropped == 0
    assert T.Timeline(None).line("gate", phase="hold", action="What about Newcastle")\
        .get("action") is None  # fmt: skip


# ================================================================== real stack: finance + history
def test_a_merge_on_the_real_stack_charges_the_dispatched_call_and_keeps_an_audit_trail(
    store,  # noqa: F811
):
    """The real engine, budget, history store and voice meter (scripted model). The first
    question's first call is sent, then the owner adds to it before any audio: that call
    is settled at its reported usage (never free), nothing further is dispatched for it,
    the combined question is one ordinary reserved turn, the fragment's rows stay stored
    for audit and are left out of the conversation, recall and the screen."""
    from tests.test_cp98k2_integration import Binding, lookups
    from tests.test_cp98l1_simulation import ANALYTICAL, ORDINARY, Session

    released = threading.Event()

    class Steps(list):
        def pop(self, i=0):
            step = super().pop(i)
            if step is ANALYTICAL[0]:
                released.wait(5)  # the first call is in flight while the owner goes on
            return step

    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.steps = Steps([ANALYTICAL[0], ORDINARY[0]])
        s.model.script = lambda *a: s.steps.pop(0)
        b1 = Binding()
        a = asyncio.ensure_future(collect(s.c.respond("Who wins at Brookvale?", binding=b1)))
        await asyncio.sleep(0.2)
        await cut(a)  # LiveKit cut the first vehicle for the new words (nothing audible)
        if b1.cb is not None:
            b1.cb(True, 0, False)  # and reported it: interrupted, nothing played
        b2 = Binding()
        b = asyncio.ensure_future(collect(s.c.respond("And at home?", binding=b2)))
        await asyncio.sleep(0.1)
        released.set()
        out = await asyncio.wait_for(b, 10)
        if b2.cb is not None:
            b2.cb(False, len("".join(out)), True)  # played in full
        for _ in range(100):
            await asyncio.sleep(0.02)
        s.meter.close()
        return s, out

    s, out = asyncio.run(go())
    assert [q.outcome for q in s.c.questions] == ["merged", "answered_spoken"]
    assert len(s.model.calls) == 2  # the fragment's one sent call + the combined question
    res = lookups(s, "reservation")
    settle = lookups(s, "settlement")
    assert len(res) == 2 and len(settle) == 2
    first = settle[0]  # the fragment's call: sent, so charged on what it reported
    assert first["units"]["charge_basis"] == "reported"
    assert first["units"]["reported"]["openai_output"] == 60  # the call that was sent
    assert first["cap_relevant_usd"] > 0  # never free
    assert settle[1]["units"]["charge_basis"] == "reported" and settle[1]["cap_relevant_usd"] > 0
    assert {r["units"]["lookup_id"] for r in settle} == {r["units"]["lookup_id"] for r in res}
    # stored: the fragment's owner row, its "moved on" notice and the audit notice
    rows = s.h.sessions.history.bind(s.owner, "lucy").load_week()[s.ctx.fixture_id]
    roles = [(r["role"], tuple(r.get("checked") or ())) for r in rows]
    assert any(r == "owner" and any(c == "voice:spoken" for c in ck) for r, ck in roles)
    assert any(r == "notice" and MERGED_MARK in ck for r, ck in roles)
    # the conversation (as the web process reloads it): one combined question, one answer
    sess = s.h.sessions.open(s.owner, "lucy")
    s.h.sessions.reload(sess)
    th = sess.thread(s.ctx.fixture_id)
    assert [(t.role, t.text) for t in th.turns if t.role == "owner"] == [
        ("owner", "Who wins at Brookvale? And at home?")]  # fmt: skip
    assert [t.role for t in th.turns] == ["owner", "lucy"]
    assert "".join(out).startswith("Brookvale edge it")


# ================================================================== orb and browser context
def test_the_orb_stays_listening_while_a_question_is_held(fast_gate):
    """18 Dec: 8 orb changes in 10 s while the owner was still speaking (thinking,
    preparing, listening...). A held question is not being worked on, so the state stays
    "listening" until it is released."""

    async def go():
        c, h, room, states, _ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle")))
        for t in ("and their", "and their away form"):
            await asyncio.sleep(0.05)
            await cut(a)
            a = asyncio.ensure_future(collect(c.respond(f"What about Newcastle {t}")))
        await asyncio.sleep(0.05)
        held = [s["state"] for s in states[1:]]
        c.on_user_state("listening")
        await a
        await settle()
        return held, h

    held, h = run(go())
    assert set(held) <= {"listening"} and len(texts(h)) == 1


CTX_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.setContent('<html><body><div data-lucy-fixture="7"></div></body></html>');
  await p.addScriptTag({ content: SRC });
  const out = await p.evaluate(() => {
    const C = window.diski9LucyTalk.context;
    const shown = C();
    document.body.dataset.lucyLoading = '1';
    window.__lucyCtxWant = 8;
    const change = C();
    window.__lucyCtxWant = 7;
    const redraw = C();
    delete window.__lucyCtxWant;
    const unknown = C();
    return {shown, change, redraw, unknown};
  });
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})();
"""


def test_browser_pending_names_the_match_being_loaded():
    import json
    from pathlib import Path

    from tests.test_cp96d_lucy_ui import _node

    src = Path(V.__file__).resolve().parents[1] / "app" / "lucy_static" / "lucy_talk.js"
    out = _node(CTX_JS, f"const SRC = {json.dumps(src.read_text())};\n")
    assert out["errors"] == []
    assert out["shown"] == {"kind": "match", "fixture_id": 7}
    assert out["change"] == {"kind": "pending", "target": 8}
    assert out["redraw"] == {"kind": "pending", "target": 7}
    assert out["unknown"] == {"kind": "pending"}


def test_hiding_takes_only_the_fragments_own_row_never_an_interleaved_notice():
    """Rows written by another process (a heard mark, a correction withdrawal) can land
    right after the fragment's owner row: they are kept; only the engine's own row (the
    generated reply or the failure notice) goes with the fragment."""
    now = datetime.now(UTC)
    t = Thread(7)
    for x in [Turn("owner", "Earlier", now, ("lookup:E",)),
              Turn("lucy", "Earlier reply", now),
              Turn("owner", "Fragment", now, ("lookup:F", "voice:spoken")),
              Turn("notice", "Lucy was interrupted here.", now, ("voice:heard:4",)),
              Turn("notice", "You corrected the question...", now, (V.CORRECTED_MARK,)),
              Turn("owner", "Combined", now, ("lookup:G",))]:  # fmt: skip
        t.add(x)
    t.add(Turn("notice", V.MERGED_NOTICE, now, (MERGED_MARK, f"{MERGED_LOOKUP}F")))
    assert [x.text for x in t.turns] == ["Earlier", "Earlier reply",
                                         "Lucy was interrupted here.",
                                         "You corrected the question...", "Combined"]  # fmt: skip


# ================================================================== WP-B final verification
def test_a_long_question_that_keeps_progressing_is_never_set_aside(fast_gate, monkeypatch):
    """Decision 1: the ceiling is about an unresolved premature admission that stopped
    progressing, never a limit on a long spoken argument whose words keep arriving."""
    monkeypatch.setattr(V, "GATE_HOLD_S", 0.1)
    monkeypatch.setattr(V, "GATE_CEILING_S", 0.3)

    async def go():
        c, h, room, states, _ = gate_controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        text = "My argument is"
        a = asyncio.ensure_future(collect(c.respond(text)))
        for i in range(6):  # 6 x 0.2 s = 1.2 s of speech, four times the ceiling
            await asyncio.sleep(0.2)
            text += f" point {i}"
            await cut(a)
            a = asyncio.ensure_future(collect(c.respond(text)))
        c.on_user_state("listening")
        out = await a
        await settle()
        return h, states, out, text

    h, states, out, text = run(go())
    assert texts(h) == [text] and out  # the whole argument, once, after the owner stopped
    assert not any(s.get("notice") == V.GATE_ABANDONED for s in states)


def test_after_the_ceiling_the_rest_of_that_utterance_never_becomes_a_paid_question(
    fast_gate, monkeypatch
):
    monkeypatch.setattr(V, "GATE_HOLD_S", 0.1)
    monkeypatch.setattr(V, "GATE_CEILING_S", 0.3)

    async def go():
        c, h, room, states, _ = gate_controller(Script(reply="Next."))
        ev = events(c)
        await c.set_mode("talk")
        c.on_user_state("speaking")
        first = await asyncio.wait_for(collect(c.respond("Stuck words")), 3.0)
        p = c.pending
        # LiveKit commits the rest of the same utterance, while and after it ends
        late_speaking = await collect(c.respond("Stuck words and the tail"))
        c.on_user_state("listening")
        late_quiet = await collect(c.respond("Stuck words and the tail end"))
        await settle()
        calls_after_tail = list(texts(h))
        # a fresh utterance after that is a question as usual
        c.on_user_state("speaking")
        c.on_user_state("listening")
        fresh = await collect(c.respond("What about Leeds?"))
        await settle()
        return h, ev, first, late_speaking, late_quiet, calls_after_tail, fresh, p

    h, ev, first, late_s, late_q, after_tail, fresh, p = run(go())
    assert first == [] and late_s == [] and late_q == [] and after_tail == []  # no charge
    assert p is None  # nothing left held to be resurrected by a stale timer
    assert [f["phase"] for n, f in ev if n == "gate"].count("residual") == 2
    assert texts(h) == ["What about Leeds?"] and fresh


@pytest.mark.parametrize("seq", ["resume_just_before", "stop_resume_cycles", "restart"])
def test_a_resumed_or_restarted_session_is_never_ended_by_an_old_countdown(seq):
    """The surviving paused-countdown mutation (Resume not clearing ``paused_at``) is
    equivalent: expiry is evaluated on each tick, requires the Stop pause, and entering
    Stop always restarts the countdown, so an old start time is never read."""

    async def go():
        clock = Clock()
        c, *_ = controller(clock=clock)
        c.say_fn = lambda gen: None
        await c.set_mode("talk")
        if seq == "resume_just_before":
            c.stop_speaking()
            clock.t += 119.9
            c.resume_control()
            clock.t += 5  # past the old expiry
            await c.tick()
        elif seq == "stop_resume_cycles":
            for _ in range(3):  # (the ordinary 600 s idle limit is not reached)
                c.stop_speaking()
                clock.t += 100
                c.resume_control()
                clock.t += 10
            c.stop_speaking()
            clock.t += 100  # 100 s into this pause, 430 s after the first Stop
            await c.tick()
        else:
            c.stop_speaking()
            clock.t += 100
            await c.set_mode("chat")  # End / disconnect
            await c.set_mode("talk")  # restart
            clock.t += 60
            await c.tick()
        return c.mode

    assert run(go()) == "talk"
