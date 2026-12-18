"""CP9.8 Stage B: the Talk controller, offline (no LiveKit, no provider).

The real ``TextBridge`` (room lock, publication) runs over a scripted handler that behaves
like the turn engine towards the speech sink: it announces tool starts, hands over the
validated reply, honours ``superseded`` before every further step, and records notices.
Covers the D7 interruption cases, the 4.3 concurrency cases, selective acknowledgements,
duplicate finals, streaming integrity and the heard-content mapping (D5).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time

import pytest

from diski9.lucy import voice as V
from diski9.lucy.engine import TurnResult, heard_of
from diski9.lucy.sessions import SessionStore
from diski9.lucy.speech import shape
from diski9.lucy.web import signed_metadata
from diski9.lucy.worker import REPLY_TOPIC, TextBridge

SECRET = "s" * 40
OWNER = "00000000-0000-0000-0000-0000000000b2"
LONG = ("Newcastle's press has dropped off since the international break. "
        "Their midfield is stretched without Guimaraes. "
        "I'd still lean to them, but only slightly.")  # fmt: skip


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)


def meta(mode="talk"):
    return signed_metadata(OWNER, "sid", "lucy", room="lucy-r1", mode=mode)


class Script:
    """One scripted turn: optional tool rounds, a reply (or failure), and pauses."""

    def __init__(self, reply=LONG, tools=(), pause=0.0, status="completed", reason=None,
                 card=None, gate=None, deltas=(), discard=False):  # fmt: skip
        self.reply, self.tools, self.pause = reply, tools, pause
        self.status, self.reason, self.card, self.gate = status, reason, card, gate
        self.deltas, self.discard = deltas, discard


class Handler:
    """Stands in for ``TextHandler`` at the bridge boundary (same signature)."""

    def __init__(self, *scripts):
        self.scripts = list(scripts)
        self.calls, self.notices, self.dispatches = [], [], []
        self.active_turns = 0
        self.max_active = 0
        self.sessions = SessionStore(lambda: None)
        self.assistant = type("A", (), {"key": "lucy"})()
        self._mx = threading.Lock()

    def verify(self, metadata):
        from diski9.lucy.web import verify_metadata

        try:
            return verify_metadata(metadata)
        except ValueError:
            return TurnResult("refused", reason="not_authorised")

    def on_text(self, metadata, text, *, fixture_id=None, sink=None, superseded=None,
                owner_marks=(), explicit_fixture=False):  # fmt: skip
        self.fixtures = getattr(self, "fixtures", []) + [(fixture_id, explicit_fixture)]
        with self._mx:
            self.active_turns += 1
            self.max_active = max(self.max_active, self.active_turns)
        try:
            self.calls.append((text, owner_marks, sink is not None))
            sc = self.scripts.pop(0) if self.scripts else Script()
            for name in sc.tools:
                if superseded and superseded():
                    return TurnResult("failed", reason="superseded", message="stopped")
                self.dispatches.append(name)
                if sink:
                    sink.tool_started(name)
                if sc.gate:
                    sc.gate.wait(2)
                time.sleep(sc.pause)
            if superseded and superseded():
                return TurnResult("failed", reason="superseded", message="stopped")
            self.dispatches.append("reply")
            for d in sc.deltas:  # a reply-only call streaming its text
                sink.reply_delta(d)
            if sc.deltas:
                time.sleep(0.05)  # the transport plays what was released meanwhile
            if sc.discard:  # the stream then ended incomplete
                sink.discard()
            if sc.status != "completed":
                return TurnResult(sc.status, reason=sc.reason, message="Lucy couldn't get an "
                                  "answer from the AI service just now.")  # fmt: skip
            if sink:
                sink.reply(sc.reply)
            stale = superseded is not None and superseded()
            return TurnResult("completed", reply=sc.reply,
                              fixture_id=fixture_id if fixture_id is not None else 7,
                              card=None if stale else sc.card)  # fmt: skip
        finally:
            with self._mx:
                self.active_turns -= 1

    notice_ok = True  # K6 readiness: whether an authoritative notice is recorded

    def record_notice(self, metadata, text, marks, *, fixture_id=None, required=False):
        if required and not self.notice_ok:
            return False
        self.notices.append((text, marks))
        return True


class Room:
    def __init__(self):
        self.sent = []

    async def send(self, text, topic):
        self.sent.append((topic, json.loads(text)))


class Meter:
    def __init__(self, tts_ok=True, tick="ok"):
        self.listening, self.tts_ok, self._tick = False, tts_ok, tick
        self.stop_reason = None
        self.stopped = 0

    def start_listening(self):
        self.listening = True

    def stop_listening(self):
        self.listening = False
        self.stopped += 1

    def tick(self):
        if self._tick == "stop_audio":
            self.stop_reason = "budget"
        return self._tick

    def authorise_tts(self, n):
        return self.tts_ok


def talk_context(fixture=7):
    """CP9.8 C1: the room's context, as the page establishes it before Talk starts."""
    from diski9.lucy.talk_context import TalkContext

    ctx = TalkContext(lambda fid: fid in (7, 8))
    if fixture is not None:
        assert ctx.update({"kind": "match", "fixture_id": fixture, "seq": 1})["ok"]
    return ctx


def controller(*scripts, meter=None, renew=None, clock=None, context="default"):
    h = Handler(*scripts)
    room = Room()
    bridge = TextBridge(h, meta(), room.send)
    states, audio = [], []
    ctx = talk_context() if context == "default" else context
    c = V.VoiceController(bridge=bridge, meter=meter or Meter(),
                          publish_state=states.append, set_audio_input=audio.append,
                          renew_check=renew, context=ctx,
                          **({"clock": clock} if clock else {}))  # fmt: skip
    return c, h, room, states, audio


async def collect(agen, stop_after=None, on_stop=None):
    out = []
    async for chunk in agen:
        out.append(chunk)
        if stop_after is not None and len(out) >= stop_after:
            if on_stop:
                await on_stop()
            break
    return out


def run(coro):
    return asyncio.run(coro)


async def settle():
    for _ in range(50):
        await asyncio.sleep(0.01)


# ------------------------------------------------------------------ ordinary turns
def test_an_ordinary_spoken_turn_runs_the_shared_engine_and_speaks_the_shaped_reply():
    async def go():
        c, h, room, states, audio = controller(Script(reply="Market 52% vs model 45%."))
        assert await c.set_mode("talk") and audio == [True]
        out = await collect(c.respond("How does it look?"))
        await settle()
        return c, h, room, states, out

    c, h, room, states, out = run(go())
    assert "".join(out).strip() == shape("Market 52% vs model 45%.")
    assert h.calls == [("How does it look?", ("voice:spoken",), True)]  # the engine path
    ((topic, reply),) = room.sent
    assert topic == REPLY_TOPIC and reply["channel"] == "voice" and reply["status"] == "completed"
    assert [s["state"] for s in states][:3] == ["listening", "thinking", "speaking"]


def test_talk_input_is_ignored_in_chat_mode_and_duplicate_finals_run_once():
    async def go():
        c, h, *_ = controller(Script(), Script())
        assert await collect(c.respond("hello")) == []  # Chat: no spoken turn
        await c.set_mode("talk")
        a = await collect(c.respond("Who wins?", segment_id="s1"))
        b = await collect(c.respond("Who wins?", segment_id="s1"))  # same final again
        d = await collect(c.respond("who  wins?"))  # same words within the window
        await settle()
        return h, a, b, d

    h, a, b, d = run(go())
    assert a and b == [] and d == [] and len(h.calls) == 1


# ------------------------------------------------------------------ acknowledgements
def test_acknowledgements_are_selective_and_never_repetitive():
    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",)), Script(tools=("portfolio_snapshot",)),
                              Script(tools=("portfolio_snapshot",)), Script(tools=("portfolio_snapshot",)))  # fmt: skip
        await c.set_mode("talk")
        outs = []
        for q in ("Power?", "My portfolio?", "And now?", "Once more?"):
            outs.append(await collect(c.respond(q)))
            await settle()
        return outs

    outs = run(go())
    acks = [o[0].strip() for o in outs if o and o[0].strip() in
            {p for ps in V.ACK_PHRASES.values() for p in ps}]  # fmt: skip
    assert outs[0][0].strip() not in str(V.ACK_PHRASES)  # quick read: no filler
    assert outs[1][0].strip() in V.ACK_PHRASES["portfolio"]  # slow tool: acknowledged
    assert outs[2][0].strip() not in str(V.ACK_PHRASES)  # never two turns running
    assert outs[3][0].strip() in V.ACK_PHRASES["portfolio"]
    assert len(set(acks)) == len(acks)  # never the same phrase twice in a row


# ------------------------------------------------------------------ interruptions (D7)
def test_interrupting_a_spoken_answer_stops_speech_and_records_what_was_heard():
    """K2: a barge-in with a new question, once part of the answer was heard, ends that
    answer as partly heard (the D7 policy) and records what was heard, exactly once."""

    async def go():
        c, h, room, *_ = controller(Script(), Script(reply="On Leeds: a draw."))
        await c.set_mode("talk")
        speech_ref = {}

        async def interrupt():
            speech_ref["s"] = c.current
            c.questions[-1].audible = True  # the transport was playing it
            await c.on_interrupt()

        out = await collect(c.respond("Talk me through Newcastle."), stop_after=1,
                            on_stop=interrupt)  # fmt: skip
        await settle()
        s = speech_ref["s"]
        await c.on_playback_finished(s, interrupted=True, spoken_chars=len(out[0]) - 1)
        await collect(c.respond("Hang on, what about Leeds?"))
        await settle()
        return c, h, s, out

    c, h, s, out = run(go())
    assert len(out) == 1
    ((text, marks),) = h.notices
    heard = heard_of(type("T", (), {"checked": marks})())
    first_sentence = LONG.split(". ")[0] + ". "
    assert text == V.INTERRUPTED_NOTICE and 0 <= heard <= len(first_sentence)
    assert c.questions[0].outcome == "answered_partial"


def test_a_transport_cut_during_the_acknowledgement_keeps_the_question_owed():
    """K2 (was: the cut stopped the turn before its next dispatch). The controller owns
    the question; LiveKit cutting the speech is not the owner withdrawing it: the analysis
    finishes once, and the answer is still owed (nothing recorded as heard or lost)."""
    gate = threading.Event()

    async def go():
        c, h, room, *_ = controller(Script(tools=("portfolio_snapshot", "portfolio_what_if"),
                                           gate=gate))  # fmt: skip

        async def interrupt():
            await c.on_interrupt()
            gate.set()

        await c.set_mode("talk")
        out = await collect(c.respond("Compare my swaps."), stop_after=1, on_stop=interrupt)
        await settle()
        await asyncio.sleep(0.2)
        return c, h, room, out

    c, h, room, out = run(go())
    assert out[0].strip() in V.ACK_PHRASES["portfolio"]
    assert h.dispatches == ["portfolio_snapshot", "portfolio_what_if", "reply"]
    ((_, reply),) = room.sent
    assert reply["status"] == "completed"
    assert c.questions[0].outcome is None  # still owed: delivered on the next vehicle
    assert h.notices == []


def test_a_clarification_before_any_audio_is_a_follow_up_after_the_answer(monkeypatch):
    """K2 (review s.8): a continuation before any of the answer was heard keeps the
    question; one combined follow-up turn answers it after the original answer."""
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)

    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("portfolio_snapshot",)),
                                    Script(reply="The second swap lowers it."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True  # no acknowledgement: nothing audible yet
        first = c.respond("Compare both swaps.")
        a = asyncio.ensure_future(collect(first))
        await asyncio.sleep(0.02)
        await c.on_interrupt()
        a.cancel()  # the transport cut the first vehicle for the new words
        with contextlib.suppress(asyncio.CancelledError):
            await a
        b = await collect(c.respond("And what about the second one on its own?"))
        await settle()
        return c, h, room, b

    c, h, room, b = run(go())
    spoken = "".join(b)
    assert spoken.index(shape(LONG).split(".")[0]) < spoken.index("The second swap lowers it.")
    assert h.max_active == 1  # single flight
    assert [x[0] for x in h.calls] == ["Compare both swaps.",
                                       "And what about the second one on its own?"]  # fmt: skip
    assert [q.kind for q in c.questions] == ["ordinary", "follow_up"]


def test_an_explicit_change_of_intention_replaces_the_waiting_question():
    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("portfolio_snapshot",)),
                                    Script(reply="Your portfolio looks balanced."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Compare both swaps.")))
        await asyncio.sleep(0.02)
        a.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await a
        b = await collect(c.respond("Actually, forget that. Let's talk about my portfolio."))
        await settle()
        return c, room, b

    c, room, b = run(go())
    assert "".join(b).strip() == "Your portfolio looks balanced."
    assert c.questions[0].outcome == "superseded_by_owner"
    assert room.sent[0][1]["reason"] == "superseded" or room.sent[0][1].get("superseded")


def test_a_false_interruption_from_noise_is_not_lost_the_rest_is_delivered():
    """K2 (was: recorded as interrupted). A cut with no new question keeps the answer owed;
    the next vehicle (here an acknowledgement) delivers the rest from the first sentence
    not confirmed heard - nothing recorded as lost."""

    async def go():
        c, h, room, states, _ = controller(Script())
        await c.set_mode("talk")
        ref = {}

        async def noise():
            ref["s"] = c.current
            await c.on_interrupt()

        first = await collect(c.respond("Tell me more."), stop_after=1, on_stop=noise)
        await settle()
        await c.on_playback_finished(ref["s"], interrupted=True, spoken_chars=10)
        rest = await collect(c.respond("yeah"))
        await settle()
        return c, h, states, first, rest

    c, h, states, first, rest = run(go())
    assert h.notices == []
    assert "".join(first + rest).count(shape(LONG).split(".")[0]) == 2  # repeated, not lost
    assert c.questions[0].outcome == "answered_spoken"
    assert states[-1]["state"] == "listening"


def test_a_superseded_reply_never_offers_its_action_card():
    """The owner explicitly replaced the question before it completed: no card (D7).
    (K2: a transport cut alone no longer supersedes; see the next test.)"""

    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("draft_challenge",),
                                           card="signed-card"), Script(reply="Sure."))  # fmt: skip
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("I think Newcastle deserve +0.1.")))
        await asyncio.sleep(0.02)
        await barge(c, a)
        await collect(c.respond("Never mind, let's talk about Leeds."))
        await settle()
        return room

    room = run(go())
    first = room.sent[0][1]
    assert "card" not in first


def test_a_transport_cut_alone_still_offers_the_card_of_the_owed_answer():
    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("draft_challenge",),
                                           card="signed-card"))  # fmt: skip
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("I think Newcastle deserve +0.1.")))
        await asyncio.sleep(0.02)
        await barge(c, a)
        await settle()
        await asyncio.sleep(0.2)
        return room

    room = run(go())
    ((_, reply),) = room.sent
    assert reply.get("card") == "signed-card"  # once, from the one analytical operation


async def barge(c, task):
    """A real barge-in (CP9.8 C3): voice activity over Lucy, then the transport cuts her
    reply off (it stops consuming the turn's speech). Voice activity alone no longer
    supersedes - it may be only an acknowledgement."""
    await c.on_interrupt()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def test_voice_activity_alone_does_not_cancel_the_turn():
    """C3: the owner says "yeah" over Lucy; the transport's back-channel gate keeps it from
    taking the turn, so the turn finishes, offers its card and is spoken in full."""

    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("draft_challenge",),
                                           card="signed-card"))  # fmt: skip
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("I think Newcastle deserve +0.1.")))
        await asyncio.sleep(0.02)
        await c.on_interrupt()  # voice activity only
        out = await a
        await settle()
        return room, out

    room, out = run(go())
    ((_, reply),) = room.sent
    assert reply["status"] == "completed" and reply.get("card") == "signed-card"
    assert "".join(out).strip().startswith(shape(LONG).split(".")[0])


def test_rapid_follow_ups_combine_into_one_follow_up_turn(monkeypatch):
    """K2 (was: only the last answer spoken, three paid turns). Two follow-ups before any
    audio join the pending follow-up: two analytical turns in all, both answers spoken."""
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)

    async def go():
        c, h, room, *_ = controller(*[Script(reply=f"Answer {i}.", pause=0.03,
                                             tools=("team_ratings",)) for i in range(3)])  # fmt: skip
        await c.set_mode("talk")
        tasks = []
        for i in range(3):
            tasks.append(asyncio.ensure_future(collect(c.respond(f"Question {i}"))))
            await asyncio.sleep(0.005)
            if i < 2:
                await c.on_interrupt()
                tasks[-1].cancel()
        outs = []
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                outs.append(await t)
        await settle()
        return c, h, outs

    c, h, outs = run(go())
    assert [x[0] for x in h.calls] == ["Question 0", "Question 1 Question 2"]
    assert "".join(outs[-1]).split() == ["Answer", "0.", "Answer", "1."]
    assert h.max_active == 1


def test_interruption_during_a_provider_failure_speaks_nothing_stale():
    async def go():
        c, h, room, *_ = controller(Script(status="failed", reason="model_failed", pause=0.05,
                                           tools=("team_ratings",)))  # fmt: skip
        await c.set_mode("talk")
        out = []

        async def consume():
            async for chunk in c.respond("Who wins?"):
                out.append(chunk)

        a = asyncio.ensure_future(consume())
        await asyncio.sleep(0.02)
        await barge(c, a)
        await settle()
        return h, out

    h, out = run(go())
    assert out == [] and h.notices == []


def test_a_failure_the_owner_did_not_interrupt_is_spoken_as_a_notice():
    async def go():
        c, h, *_ = controller(Script(status="failed", reason="model_failed"))
        await c.set_mode("talk")
        return await collect(c.respond("Who wins?"))

    out = run(go())
    assert "".join(out).strip() == shape(
        "Lucy couldn't get an answer from the AI service just now."
    )


def test_near_the_ceiling_synthesis_stops_without_dispatching_uncovered_text():
    async def go():
        refused = []

        async def text():
            for t in ("One. ", "Two. ", "Three. "):
                yield t

        class M:
            n = 0

            def authorise_tts(self, chars):
                self.n += 1
                return self.n == 1  # only the first piece is covered

        out = [x async for x in V.authorised_text(text(), M(), lambda: refused.append(1))]
        return out, refused

    out, refused = run(go())
    assert out == ["One. "] and refused == [1]


# ------------------------------------------------------------------ mode, limits, renewal
def test_mode_switch_during_a_turn_supersedes_it_and_stops_audio_and_metering():
    async def go():
        m = Meter()
        c, h, room, states, audio = controller(Script(pause=0.05, tools=("team_ratings",)),
                                               meter=m)  # fmt: skip
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.02)
        await c.set_mode("chat")
        out = await a
        await settle()
        return m, audio, out, states

    m, audio, out, states = run(go())
    assert out == [] and audio == [True, False] and not m.listening and m.stopped == 1
    assert states[-1]["state"] == "off"


def test_budget_refusal_during_active_audio_pauses_talk_with_a_visual_notice():
    async def go():
        m = Meter(tick="stop_audio")
        c, h, room, states, audio = controller(meter=m)
        await c.set_mode("talk")
        await c.tick()
        return c, states, audio

    c, states, audio = run(go())
    assert c.mode == "chat" and audio[-1] is False
    assert states[-1]["state"] == "paused" and states[-1]["reason"] == "budget"
    assert "allowance" in states[-1]["message"]


def test_talk_refused_before_any_audio_when_no_block_can_be_reserved():
    class Refusing(Meter):
        def start_listening(self):
            raise V.VoiceRefused("prices_not_approved")

    async def go():
        c, h, room, states, audio = controller(meter=Refusing())
        ok = await c.set_mode("talk")
        return ok, states, audio

    ok, states, audio = run(go())
    assert ok is False and audio == [] and states[-1]["reason"] == "prices_not_approved"


def test_idle_and_lost_authorisation_stop_talk():
    t = {"now": 0.0}

    async def go(renew):
        c, *_ = controller(renew=renew, clock=lambda: t["now"])
        await c.set_mode("talk")
        t["now"] += 601
        await c.tick()
        return c

    assert run(go(None)).mode == "chat"
    t["now"] = 0.0

    async def go2():
        c, h, room, states, audio = controller(renew=lambda: False)
        await c.set_mode("talk")
        await c.tick()
        return states

    assert run(go2())[-1]["reason"] == "not_authorised"


def test_typed_and_spoken_input_share_one_lock_and_one_conversation():
    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("team_ratings",)), Script())
        await c.set_mode("talk")
        spoken = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        typed = asyncio.ensure_future(c.bridge.on_message(OWNER, json.dumps(
            {"text": "And the draw?", "rid": "r1"})))  # fmt: skip
        await spoken
        await typed
        return h

    h = run(go())
    assert h.max_active == 1 and [x[0] for x in h.calls] == ["Who wins?", "And the draw?"]


def test_renewal_during_an_active_turn_is_accepted_and_used_by_the_next_turn():
    from diski9.lucy.web import renewed_metadata

    async def go():
        c, h, room, *_ = controller(Script(pause=0.05, tools=("team_ratings",)), Script())
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Who wins?")))
        await asyncio.sleep(0.01)
        principal = type("P", (), {"user_id": OWNER})()
        fresh = renewed_metadata(c.bridge.metadata, principal, now=time.time() + 1)
        ok = c.bridge.renew(fresh)
        await a
        return ok, c.bridge.metadata == fresh

    assert run(go()) == (True, True)


# ------------------------------------------------------------------ integrity, heard mapping
def test_streamed_text_that_disagrees_with_the_validated_reply_stops_speech():
    async def go():
        loop = asyncio.get_running_loop()
        s = V.TurnSpeech(loop, lambda: True, V.Acknowledger())
        s.reply_delta("Arsenal by a mile. ")
        s.reply("Arsenal by a whisker. Honestly close.")
        s.finish()
        return [x async for x in s.chunks()], s.stopped

    out, stopped = run(go())
    assert stopped and out == []  # even the sentence already queued is withheld


def test_heard_mapping_is_monotonic_and_complete():
    async def go():
        s = V.TurnSpeech(asyncio.get_running_loop(), lambda: True, V.Acknowledger())
        s.tool_started("portfolio_snapshot")
        s.reply(LONG)
        return s

    s = run(go())
    total = sum(len(x.spoken) + 1 for x in s.segments)
    vals = [s.heard_reply_chars(k) for k in range(0, total + 5, 7)]
    assert vals == sorted(vals) and s.heard_reply_chars(0) == 0
    assert s.heard_reply_chars(total) == s.reply_chars == len(LONG)
    ack = len(s.segments[0].spoken) + 1
    assert s.heard_reply_chars(ack) == 0  # hearing the acknowledgement is not the reply


def test_actually_alone_is_an_addition_not_a_change_of_intention(monkeypatch):
    """Review s.3.2: "Actually, ..." alone never cancels the waiting question; the first
    question's analysis completes and the addition is answered after it."""
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    gate = threading.Event()

    async def go():
        c, h, room, *_ = controller(
            Script(tools=("portfolio_snapshot", "portfolio_what_if"), gate=gate,
                   reply="First answer."),
            Script(reply="Second answer."),
        )  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        first = asyncio.ensure_future(collect(c.respond("Compare both swaps.")))
        await asyncio.sleep(0.02)
        first.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await first
        second = asyncio.ensure_future(collect(c.respond("Actually, just the first one.")))
        await asyncio.sleep(0.02)
        gate.set()
        b = await second
        await settle()
        return h, b

    h, b = run(go())
    assert "".join(b).split() == ["First", "answer.", "Second", "answer."]
    assert h.dispatches.count("portfolio_what_if") == 1


def test_a_repeated_segment_id_is_refused_even_after_the_text_window():
    t = {"now": 0.0}
    gate = V.UtteranceGate(window_s=3.0, clock=lambda: t["now"])
    assert gate.admit("Who wins?", "seg-1")
    t["now"] += 60
    assert not gate.admit("Who wins?", "seg-1")  # the same final delivered again
    assert gate.admit("Who wins?", "seg-2")  # a new utterance with the same words


# ------------------------------------------------------------------ section 7 notices
def test_an_answer_cut_short_after_part_was_heard_is_followed_by_a_spoken_notice():
    async def go():
        c, h, room, *_ = controller(Script(deltas=("Newcastle should edge it. ", "Becau"),
                                           discard=True, status="failed",
                                           reason="incomplete"))  # fmt: skip
        await c.set_mode("talk")
        return await collect(c.respond("Who wins?"))

    out = run(go())
    assert out[0].strip() == "Newcastle should edge it."  # already heard: not withdrawn
    assert out[-1].strip() == shape(V.CUT_SHORT)


def test_streamed_speech_that_disagrees_with_the_final_answer_is_corrected_aloud():
    async def go():
        c, h, room, *_ = controller(Script(deltas=("Arsenal by a mile. ",),
                                           reply="Arsenal by a whisker. Honestly close."))  # fmt: skip
        await c.set_mode("talk")
        return await collect(c.respond("Who wins?"))

    out = run(go())
    assert out[0].strip() == "Arsenal by a mile." and out[-1].strip() == shape(V.CORRECTED)
    assert "whisker" not in "".join(out)  # the rest is on screen, not spoken


def test_measure_names_never_claim_audible_latency():
    t = V.TurnTimeline(clock=lambda: 0.0)
    for k, at in (("speech_end", 0.0), ("reply_released", 1.2), ("first_audio", 1.5),
                  ("playout_end", 4.0)):  # fmt: skip
        t.mark(k, at)
    m = t.measures()
    assert m["first_audio_server_s"] == 1.5 and m["first_substantive_server_s"] is None
    assert m["first_substantive_release_proxy_s"] == 1.2 and m["playout_end_server_s"] == 4.0
    assert not [k for k in m if "audible" in k]


def test_audio_reaches_recognition_only_while_covered():
    class M:
        def __init__(self):
            self.left = 0.05

        def admit_audio(self, s):
            if self.left + 1e-9 >= s:
                self.left -= s
                return True
            return False

    class F:
        sample_rate, samples_per_channel = 16_000, 320  # 20 ms

    async def go():
        gaps = []

        async def frames():
            for _ in range(6):
                yield F()

        out = [f async for f in V.covered_audio(frames(), M(), lambda: gaps.append(1))]
        return out, gaps

    out, gaps = run(go())
    assert len(out) == 2 and gaps == [1]  # 40 ms admitted; the rest dropped, told once


def test_no_cut_short_notice_when_nothing_of_the_reply_was_played():
    async def go():
        loop = asyncio.get_running_loop()
        sp = V.TurnSpeech(loop, lambda: True, V.Acknowledger())
        sp.reply_delta("Newcastle should edge it. ")
        sp.discard()  # before the transport took anything
        sp.result = {"status": "failed", "reason": "incomplete", "text": "Cut."}
        return sp

    sp = run(go())
    assert sp.reply_yielded == 0  # so the notice is the ordinary failure message only
