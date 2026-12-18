"""CP9.8 K2: the owed-answer lifecycle against the REAL pinned LiveKit AgentSession.

Same harness as K1 (``tests/lucy_sdk_harness.py``; its stand-ins and limits apply), now
with LiveKit's own ``TranscriptSynchronizer`` wired as RoomIO wires it, so an interrupted
reply reports only the text played. Tests marked "inverts K1" deliberately reverse a K1
characterisation test: the defect K1 reproduced is now corrected, and the mutation run
(K2 report section 13) shows each would be caught again if reintroduced.
"""

from __future__ import annotations

import asyncio
import time

import pytest

pytest.importorskip("livekit.agents")

from diski9.lucy import sdk_compat  # noqa: E402
from diski9.lucy import voice as V  # noqa: E402
from tests import lucy_sdk_harness as H  # noqa: E402

pytestmark = pytest.mark.skipif(not sdk_compat.supported(),
                                reason="the harness checks the pinned LiveKit Agents version")  # fmt: skip

SETTLE = 0.3
WARM = "Good evening, shall we start"


def run(script, *, think_s: float = 3.0, answer_chars: int = 250, patch=None, **build):
    async def go():
        h = await H.build(bridge=H.FakeBridge(think_s=think_s, answer_chars=answer_chars),
                          **build)  # fmt: skip
        if patch is not None:
            patch(h)
        await asyncio.sleep(SETTLE)
        try:
            await script(h)
        finally:
            h.final_state = (h.controller.state, h.controller.detail)
            await h.close()
        return h

    return asyncio.run(go())


def ev(h, name):
    return [f for n, f in h.log.events if n == name]


def outcomes(h):
    return [q.outcome for q in h.controller.questions if q.kind == "ordinary"]


async def warm_up(h):
    """One exchange first: LiveKit's AEC warm-up covers only the first 3 s of agent speech
    in a session (``_DEFAULT_AEC_WARMUP_DURATION``)."""
    h.bridge.think_for[WARM] = 0.5
    await h.mic.say(WARM, 0.6)
    await asyncio.sleep(3.5)


# ================================================================ binding (inverts K1)
def test_playback_is_bound_and_reported_and_state_returns_to_listening():
    """Inverts K1 D-PLAYBACK and D-STATE."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(6.0)

    h = run(script)
    assert [b["status"] for b in ev(h, "binding")] == ["bound"]
    assert ev(h, "binding")[0]["route"] == "reply"
    reports = [a for a in ev(h, "attempt") if a["phase"] == "report"]
    assert len(reports) == 1 and reports[0]["interrupted"] is False
    assert outcomes(h) == ["answered_spoken"] and len(ev(h, "turn")) == 1
    assert h.final_state == ("listening", "listening")
    assert h.bridge.notices == []


# ================================================================ owed answers (inverts K1)
def test_a_duplicate_commit_still_delivers_the_answer_once():
    """Inverts K1: the duplicate's own speech handle carries the owed answer; one call."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("What about Newcastle?", 0.7)
        await asyncio.sleep(6.0)

    h = run(script)
    assert [a["outcome"] for a in ev(h, "admission")] == ["admitted", "duplicate"]
    assert h.bridge.calls == 1 and outcomes(h) == ["answered_spoken"]
    # delivered by the duplicate's own vehicle, not by a later automatic recovery
    assert ev(h, "recovery") == []
    assert [a["vehicle"] for a in ev(h, "attempt") if a["phase"] == "start"][-1] == "follow_on"
    assert len(h.speaker.segments) == 1 and not h.speaker.segments[0].interrupted
    assert h.final_state == ("listening", "listening")


def test_an_acknowledgement_while_preparing_never_loses_the_answer():
    """Inverts K1: LiveKit still cancels the pending reply at the transcript (that is its
    behaviour, unchanged); the controller keeps the question and the acknowledgement's
    vehicle delivers it."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(6.0)

    h = run(script)
    assert [a["outcome"] for a in ev(h, "admission")] == ["admitted", "ack"]
    assert ev(h, "delivery")[0]["outcome"] in ("empty", "cancelled_before_audio")
    assert h.bridge.calls == 1 and outcomes(h) == ["answered_spoken"]
    assert ev(h, "recovery") == []  # the acknowledgement's own vehicle delivered it


def test_a_presence_check_while_preparing_is_answered_and_keeps_the_answer():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.8)
        await h.mic.say("Lucy, are you there?", 0.8)
        await asyncio.sleep(6.0)

    h = run(script)
    assert h.tts.synthesised[0].startswith("I'm here, just working")  # K3 wording, truthful
    assert h.bridge.calls == 1 and outcomes(h) == ["answered_spoken"]


def test_an_acknowledgement_during_playback_resumes_the_rest():
    """Inverts K1 ("an acknowledgement cuts Lucy off"): she resumes from the first
    sentence not confirmed heard by LiveKit's synchronised transcript."""

    async def script(h):
        await warm_up(h)
        h.bridge.answer_chars = 1250
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 1.5)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(9.0)

    h = run(script)
    q = [q for q in h.controller.questions if q.kind == "ordinary"][-1]
    assert q.outcome == "answered_spoken" and h.bridge.calls == 2  # warm-up + question
    reports = [a for a in ev(h, "attempt") if a["phase"] == "report"]
    cut, resumed = reports[-2], reports[-1]
    assert cut["interrupted"] and 0 < cut["heard"] < cut["items"]
    assert not resumed["interrupted"] and cut["heard"] + resumed["heard"] >= len(q.speech.segments)
    assert h.bridge.notices == []  # heard in full across two attempts


def test_a_follow_up_before_audio_is_answered_after_the_original():
    """Inverted by CP9.8 WP-B (B2): an addition before any of the answer is audible now
    replaces the question with ONE combined question - one coherent audible answer, no
    answer to the fragment. The first call was already running: it is superseded (nothing
    further dispatched) and still counted as a dispatched call."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("Their away form has been poor.", 0.8)
        await asyncio.sleep(10.0)

    h = run(script)
    assert [a["outcome"] for a in ev(h, "admission")] == ["admitted", "merged"]
    first, second = h.bridge.turns
    assert not first.replied and second.replied and h.bridge.calls == 2
    assert [q.kind for q in h.controller.questions] == ["ordinary", "merged"]
    assert [q.outcome for q in h.controller.questions] == ["merged", "answered_spoken"]
    assert second.text == "What about Newcastle? Their away form has been poor."
    assert len(h.speaker.segments) == 1  # one audible answer


def test_a_follow_up_before_audio_past_the_merge_bound_is_answered_after_the_original(
    monkeypatch,
):
    """The K2 behaviour, still used once a chain reached the B2 merge bound."""
    monkeypatch.setattr(V, "MAX_MERGES", 0)

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("Their away form has been poor.", 0.8)
        await asyncio.sleep(10.0)

    h = run(script)
    assert [a["outcome"] for a in ev(h, "admission")] == ["admitted", "addition"]
    first, second = h.bridge.turns
    assert first.replied and second.replied and h.bridge.calls == 2
    assert [q.kind for q in h.controller.questions] == ["ordinary", "follow_up"]
    assert [q.outcome for q in h.controller.questions] == ["answered_spoken"] * 2
    assert h.bridge.turns[1].text == "Their away form has been poor."


def test_an_explicit_change_of_intention_replaces_the_question():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("Actually, forget that. Let's talk about my portfolio.", 1.0)
        await asyncio.sleep(8.0)

    h = run(script)
    assert outcomes(h) == ["superseded_by_owner", "answered_spoken"]
    assert len(h.speaker.segments) == 1  # only the new answer is spoken


# ================================================================ Stop and Wait
def test_stop_while_preparing_keeps_the_question_and_go_on_delivers_it():
    """Inverts K1 ("Stop drops the question"): no automatic resumption, no prompt; the
    answer is delivered only on the owner's "go on", without another call."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("stop", 0.6)
        await asyncio.sleep(4.0)
        h.after_stop = len(h.speaker.segments)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(2.5)
        h.after_ack = len(h.speaker.segments)
        await h.mic.say("go on", 0.6)
        await asyncio.sleep(4.0)

    h = run(script)
    assert h.after_stop == 0 and h.after_ack == 0  # nothing until deliberate re-engagement
    assert h.bridge.calls == 1 and outcomes(h) == ["answered_spoken"]
    assert ev(h, "pause")[0] == {"kind": "stop", "action": "start", "source": "phrase"}


def test_the_stop_control_during_the_first_reply_is_effective_within_aec_warm_up():
    """Review s.7: the on-screen Stop works while voice interruptions are suppressed."""

    async def script(h):
        h.bridge.answer_chars = 1000
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 1.0)
        assert h.session._aec_warmup_remaining > 0  # inside the warm-up
        t0 = time.time()
        h.controller.stop_speaking(source="owner_control")
        h.session.interrupt()  # what the lucy.stop_speaking RPC does
        await asyncio.sleep(1.0)
        h.stop_latency = h.speaker.segments[0].finished_at - t0

    h = run(script)
    assert h.speaker.segments[0].interrupted and h.stop_latency < 0.3
    assert h.controller.pause is None or h.controller.pause == "stop"


def test_wait_ignores_an_aside_and_resumes_on_go_on():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("hold on", 0.6)
        await asyncio.sleep(3.5)
        await h.mic.say("For everyone watching, Power is about strength.", 1.2)
        await asyncio.sleep(2.5)
        h.calls_after_aside = h.bridge.calls
        await h.mic.say("carry on", 0.6)
        await asyncio.sleep(4.0)

    h = run(script)
    assert h.calls_after_aside == 1 and h.bridge.calls == 1
    assert "ignored_while_paused" in [a["outcome"] for a in ev(h, "admission")]
    assert outcomes(h) == ["answered_spoken"]


# ================================================================ barge-in, failure, match
def test_a_barge_in_records_what_was_heard_once():
    """Inverts K1 ("missing heard accounting after a barge-in")."""

    async def script(h):
        await warm_up(h)
        h.bridge.answer_chars = 1250
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 1.5)
        h.bridge.answer_chars = 250  # the Leeds answer: about a second of speech
        await h.mic.say("Hang on, what about Leeds?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 4.0)

    h = run(script)
    qs = [q for q in h.controller.questions if q.kind == "ordinary"]
    assert qs[-2].outcome == "answered_partial" and qs[-1].outcome == "answered_spoken"
    ((text, marks, _fixture),) = h.bridge.notices
    assert text == V.INTERRUPTED_NOTICE and h.speaker.pauses >= 1


def test_a_provider_failure_is_spoken_once_and_never_retried():
    async def script(h):
        h.bridge.fail["What about Newcastle?"] = "failed"
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(5.0)

    h = run(script)
    assert h.bridge.calls == 1 and outcomes(h) == ["failed"]
    assert any("couldn't get an answer" in s for s in h.tts.synthesised)


def test_a_match_switch_while_preparing_speaks_nothing_obsolete():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        h.controller.stop_speaking(source="match_switch")
        h.session.interrupt()
        await asyncio.sleep(5.0)

    h = run(script)
    assert outcomes(h) == ["match_switched"] and h.speaker.segments == []
    assert ev(h, "stop_speaking")[0]["source"] == "match_switch"


def test_end_talk_while_preparing_ends_the_question():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.controller.set_mode("chat")
        await asyncio.sleep(4.0)

    h = run(script)
    assert outcomes(h) == ["ended"] and h.speaker.segments == []


# ================================================================ recovery (say)
def test_a_cut_with_no_new_words_is_recovered_by_say_and_bounded():
    """LiveKit cancels the delivery and nobody speaks: the controller redelivers the
    already generated text through ``session.say`` (bound by its returned handle), at
    most twice, then ends the question as ``delivery_exhausted``. One analytical call."""

    async def script(h):
        h.bridge.answer_chars = 1000
        await warm_up(h)
        await h.mic.say("What about Newcastle?", 0.8)
        for _ in range(3):  # each delivery cut once it is playing
            for _ in range(80):
                await asyncio.sleep(0.1)
                if h.session.agent_state == "speaking":
                    break
            await asyncio.sleep(0.5)
            h.session.interrupt()
        await asyncio.sleep(5.0)

    h = run(script, think_s=1.5)
    q = [q for q in h.controller.questions if q.kind == "ordinary"][-1]
    assert q.outcome == "delivery_exhausted" and q.recoveries == V.MAX_AUTO_RECOVERIES
    assert [b["route"] for b in ev(h, "binding")][-2:] == ["say", "say"]
    assert h.bridge.calls == 2  # warm-up + question: never a model call to recover
    assert ev(h, "recovery")[-1]["action"] == "exhausted"


# ================================================================ AEC warm-up (review s.7)
def test_aec_warm_up_is_one_shot_per_session_and_not_reapplied_by_talk_toggles():
    """Characterisation (retained, not changed): the warm-up applies to the session's
    first spoken reply only; Chat->Talk toggles and renewal (no SDK effect) do not
    reapply it; a participant re-link (reconnection) does."""

    async def script(h):
        h.bridge.think_for[WARM] = 0.5
        await h.mic.say(WARM, 0.6)
        await asyncio.sleep(4.0)
        h.after_first = h.session._aec_warmup_remaining
        await h.controller.set_mode("chat")
        await h.controller.set_mode("talk")
        h.after_toggle = h.session._aec_warmup_remaining
        participant = type("P", (), {"kind": 0, "attributes": {}, "identity": "owner"})()
        h.session._on_room_io_participant_linked(participant)
        h.after_relink = h.session._aec_warmup_remaining

    h = run(script)
    assert h.after_first == 0 and h.after_toggle == 0
    assert h.after_relink == 3.0  # reconnection re-arms it (LiveKit's own behaviour)


# ================================================================ K2 closure C1 (real SDK)
def test_a_correction_while_preparing_never_speaks_the_outdated_answer():
    async def script(h):
        await h.mic.say("What about Newcastle, assuming their striker plays?", 1.0)
        await asyncio.sleep(0.8)
        await h.mic.say("Actually, assume he's unavailable.", 1.0)
        await asyncio.sleep(8.0)

    h = run(script)
    assert [a["outcome"] for a in ev(h, "admission")] == ["admitted", "correction"]
    assert outcomes(h)[0] == "corrected_by_owner"
    assert h.tts.synthesised[0].startswith("Got it")
    assert h.bridge.turns[1].text.endswith("Actually, assume he's unavailable.")
    assert len(h.speaker.segments) == 1  # only the corrected answer was played
