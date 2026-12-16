"""CP9.8 K1: Gate L1 run 3 defects reproduced against the REAL pinned LiveKit AgentSession.

These tests drive LiveKit Agents 1.9.1's own ``AgentSession`` (speech scheduling,
endpointing, VAD-mode interruption with the room output's pause capability, the user-turn
cancellation of the current reply) with Diski 9's real ``LucyVoiceAgent``,
``VoiceController`` and worker session wiring. The owner's microphone, recognition, turn
detector, synthesis, audio output and the turn engine are offline stand-ins
(``tests/lucy_sdk_harness.py`` lists what each does and does not show).

Most tests here are CHARACTERISATION tests: they assert the defective behaviour K1 found,
so that K2's corrections must change them deliberately (each says what K2 should make it).
``test_the_harness_detects_a_correct_binding`` shows the harness can tell a correct
playback binding from the current one, so these are not passing by accident.

No network, provider, room or paid call: the session is started without a room and every
plugin is local.
"""

from __future__ import annotations

import asyncio
import time

import pytest

pytest.importorskip("livekit.agents")

from diski9.lucy import sdk_compat  # noqa: E402
from tests import lucy_sdk_harness as H  # noqa: E402

pytestmark = pytest.mark.skipif(not sdk_compat.supported(),
                                reason="the harness checks the pinned LiveKit Agents version")  # fmt: skip

SETTLE = 0.3


def run(script, *, think_s: float = 3.0, answer_chars: int = 250, patch=None):
    """Start a real session, run ``script(h)``, return the harness (closed)."""

    async def go():
        h = await H.build(bridge=H.FakeBridge(think_s=think_s, answer_chars=answer_chars))
        if patch is not None:
            patch(h)
        await asyncio.sleep(SETTLE)
        try:
            await script(h)
        finally:
            await h.close()
        return h

    return asyncio.run(go())


def names(h, event):
    return [f for n, f in h.log.events if n == event]


async def warm_up(h):
    """LiveKit ignores voice interruptions for its first 3 s of agent speech in a session
    (AEC warm-up, ``_DEFAULT_AEC_WARMUP_DURATION``); one exchange first gets past it."""
    await h.mic.say("Hi Lucy", 0.6)
    await asyncio.sleep(h.bridge.think_s + 4.5)


# ================================================================ SDK event ordering
def test_offline_session_uses_no_network_and_the_pinned_sdk():
    h = run(lambda h: asyncio.sleep(0.1))
    assert sdk_compat.sdk_version() == sdk_compat.PINNED_SDK == "1.9.1"
    assert h.session._room_io is None  # no room: nothing is published or received
    assert h.gate_installed is True  # the C3 gate installs on the pinned SDK


def test_event_order_for_one_question():
    """Final transcript -> ``speech_created`` (synchronously) -> ``llm_node`` starts in the
    new handle's task, before LiveKit's scheduler has made it ``current_speech``."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(5.5)

    h = run(script)
    order = [r[1] for r in h.rec.rows if r[1] in ("final_transcript", "speech_created",
                                                  "llm_node_start", "speech_done")]  # fmt: skip
    assert order == ["final_transcript", "speech_created", "llm_node_start", "speech_done"]
    created = next(r for r in h.rec.rows if r[1] == "speech_created")
    node = next(r for r in h.rec.rows if r[1] == "llm_node_start")
    assert node[2] == created[2]  # the context-variable handle IS the created handle
    assert node[3] is None  # ...but the public current_speech is not yet set (D-PLAYBACK)
    assert node[0] - created[0] < 0.1


# ================================================================ D-PLAYBACK / D-STATE
def test_k1_reproduces_d_playback_no_outcome_reaches_the_controller():
    """The answer is played in full, yet the controller never hears how playback ended:
    ``llm_node`` binds to ``session.current_speech``, which is None there.
    K2: the controller is told (played in full) and returns to listening."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(6.0)
        h.final_agent_state = h.session.agent_state

    h = run(script)
    (seg,) = h.speaker.segments
    assert not seg.interrupted and abs(seg.position - seg.duration) < 0.05
    assert h.playback_reports() == []  # no 'turn' event, no heard record, no timings
    assert not names(h, "turn")
    assert names(h, "binding")[0]["match"] == "current_none"
    assert h.controller.state == "speaking"  # D-STATE: never returns to listening
    assert h.final_agent_state == "listening"  # while LiveKit itself is listening


def test_the_harness_detects_a_correct_binding():
    """Sensitivity check (not a fix): when ``current_speech`` answers with the handle
    LiveKit runs ``llm_node`` under, the playback outcome reaches the controller and its
    state returns to listening - so the harness can tell a correct binding from today's."""

    def patch(h):
        cls = type(h.session)
        h.orig_prop = cls.current_speech

        def bound(session):
            handle, _ = sdk_compat.context_speech_handle()
            return handle if handle is not None else h.orig_prop.fget(session)

        cls.current_speech = property(bound)

    async def script(h):
        try:
            await h.mic.say("What about Newcastle?", 0.8)
            await asyncio.sleep(5.5)
        finally:
            type(h.session).current_speech = h.orig_prop

    h = run(script, patch=patch)
    assert len(h.playback_reports()) == 1 and names(h, "turn")[0]["interrupted"] is False
    assert names(h, "binding")[0]["match"] == "same"
    assert h.controller.state == "listening"


# ================================================================ pre-audio cancellation
def test_k1_reproduces_the_orphaned_cancellation_by_a_duplicate_commit():
    """The same words committed twice while Lucy prepares: LiveKit cancels the pending
    reply for the second commit, the controller's duplicate filter admits nothing, and
    the completed answer is never spoken. Lucy is left showing 'thinking'.
    K2: the question is still owed and its answer is delivered once."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("What about Newcastle?", 0.7)
        await asyncio.sleep(4.5)

    h = run(script)
    adm = [a["outcome"] for a in names(h, "admission")]
    assert adm == ["admitted", "duplicate"]
    assert [d["outcome"] for d in names(h, "delivery")] == ["cancelled_before_audio"]
    assert {"upto": 1, "cause": "transport"} in names(h, "supersede")
    t = h.bridge.turns
    assert len(t) == 1 and t[0].status == "completed" and not t[0].replied
    assert h.tts.synthesised == [] and h.speaker.segments == []
    assert h.controller.state == "thinking"  # D-STATE: an indefinite Thinking indication


def test_k1_reproduces_the_orphaned_cancellation_by_an_acknowledgement():
    """'yeah' while Lucy prepares: LiveKit pauses the pending reply on the voice activity
    and its final transcript interrupts it (``_cancel_speech_pause``) before end-of-turn,
    so the C3 back-channel gate never runs; the controller then ignores the
    acknowledgement. The answer is computed and never spoken.
    K2: an acknowledgement never cancels an owed answer."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(4.0)

    h = run(script)
    assert [a["outcome"] for a in names(h, "admission")] == ["admitted", "ack_overlap"]
    assert [d["outcome"] for d in names(h, "delivery")] == ["cancelled_before_audio"]
    assert not [u for u in names(h, "utterance") if u["kind"] == "ack_over_speech"]
    assert h.bridge.turns[0].status == "completed" and not h.bridge.turns[0].replied
    assert h.tts.synthesised == []


def test_voice_activity_without_words_does_not_lose_the_answer():
    """Control case: noise (voice activity, no words) while Lucy prepares pauses the reply
    and LiveKit resumes it after its false-interruption timeout; the answer is spoken."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("", 0.7)
        await asyncio.sleep(5.0)

    h = run(script)
    assert [d["outcome"] for d in names(h, "delivery")] == ["released"]
    assert h.bridge.turns[0].replied and len(h.speaker.segments) == 1
    assert h.speaker.pauses >= 1


def test_k1_reproduces_a_follow_up_replacing_the_prepared_answer():
    """A follow-up while Lucy prepares: the first answer is computed (a paid turn in
    production) and discarded; the follow-up waits for the room lock behind it, and
    only its answer is spoken. K2: question + addition are answered together."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("And Brentford at home?", 0.8)
        await asyncio.sleep(7.0)

    h = run(script)
    adm = names(h, "admission")
    assert [a["outcome"] for a in adm] == ["admitted", "admitted"]
    assert adm[1]["previous_running"] is True  # queued behind the running turn
    first, second = h.bridge.turns
    assert first.status == "completed" and not first.replied
    assert second.replied and second.started >= first.finished - 0.01  # waited for the lock
    assert len(h.tts.synthesised) == 1 and "Brentford" in h.tts.synthesised[0]


def test_k1_stop_phrase_while_preparing_drops_the_question():
    """'stop' while Lucy prepares: today the question is dropped (superseded) and Lucy
    does not resume on her own. K2: Stop pauses delivery; the question is kept, and Lucy
    speaks again only after the owner's deliberate input (owner review, section 3.3)."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("stop", 0.6)
        await asyncio.sleep(4.0)

    h = run(script)
    assert [a["outcome"] for a in names(h, "admission")] == ["admitted", "stop"]
    assert {"upto": 1, "cause": "stop_phrase"} in names(h, "supersede")
    assert h.bridge.turns[0].status == "completed" and not h.bridge.turns[0].replied
    assert h.speaker.segments == []


# ================================================================ during playback
def test_k1_reproduces_an_acknowledgement_cutting_lucy_off():
    """'yeah' while Lucy speaks: the paused reply is interrupted at the final transcript,
    the controller ignores the acknowledgement, and Lucy does not resume.
    K2: an acknowledgement over Lucy lets her carry on."""

    async def script(h):
        await warm_up(h)
        h.bridge.answer_chars = 1250  # 5 s of audio
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 1.5)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(3.0)

    h = run(script)
    segs = h.speaker.segments
    assert len(segs) == 2 and segs[1].interrupted and segs[1].position < 4.5
    assert [a["outcome"] for a in names(h, "admission")][-1] == "ack_overlap"
    assert len(h.bridge.turns) == 2  # no third (paid) turn for the acknowledgement


def test_k1_reproduces_missing_heard_accounting_after_a_barge_in():
    """A barge-in during playback: LiveKit pauses within about half a second of voice and
    interrupts at the final transcript; the new question is answered. But the interrupted
    reply's outcome never reaches the controller, so no 'interrupted here' record is made
    (heard-versus-generated accounting is missing). K2: the record is made."""

    async def script(h):
        await warm_up(h)
        h.bridge.answer_chars = 1250
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 1.5)
        t0 = time.time()
        await h.mic.say("Hang on, what about Leeds?", 0.8)
        h.barge_at = t0
        await asyncio.sleep(h.bridge.think_s + 3.5)

    h = run(script)
    segs = h.speaker.segments
    assert segs[1].interrupted and segs[1].position < 3.5
    assert h.speaker.pauses >= 1  # paused on voice activity before the commit
    assert [t.replied for t in h.bridge.turns] == [True, True, True]
    assert h.bridge.notices == []  # nothing recorded about the cut-off reply
    assert h.playback_reports() == []


def test_k1_first_reply_is_not_interruptible_by_voice_for_three_seconds():
    """LiveKit's AEC warm-up: during the first 3 s of the session's first spoken reply,
    voice activity does not pause it; only the committed turn interrupts it."""

    async def script(h):
        h.bridge.answer_chars = 1000
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 1.2)
        await h.mic.say("Hang on, what about Leeds?", 0.8)
        await asyncio.sleep(h.bridge.think_s + 3.0)

    h = run(script)
    assert h.speaker.pauses == 0 and h.speaker.segments[0].interrupted


# ================================================================ runtime coverage
def test_every_event_emitted_in_these_scenarios_is_written_intact(tmp_path):
    """Runtime coverage: a run with admissions, duplicates, acknowledgements, Stop and a
    barge-in, written through the real Timeline, has no schema miss and no dropped field,
    and its lines contain no words of the conversation."""
    from diski9.lucy.voice_timeline import Timeline, read, summarise

    path = tmp_path / "t.jsonl"
    tl = Timeline(path)

    async def go():
        h = await H.build(bridge=H.FakeBridge(think_s=3.0), timeline=H.EventLog(tl))
        from diski9.lucy.voice_worker import timeline_header

        timeline_header(h.log)
        await asyncio.sleep(SETTLE)
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.6)
        await h.mic.say("What about Newcastle?", 0.7)
        await asyncio.sleep(4.0)
        await h.mic.say("And Brentford?", 0.8)
        await asyncio.sleep(1.0)
        await h.mic.say("yeah", 0.6)
        await asyncio.sleep(3.0)
        await h.mic.say("Lucy, are you there?", 0.8)
        await asyncio.sleep(0.8)
        await h.mic.say("stop", 0.5)
        await asyncio.sleep(2.5)
        h.controller.stop_speaking(source="owner_control")
        await h.controller.set_muted(True)
        await h.controller.set_mode("chat")
        await h.close()
        return h

    h = asyncio.run(go())
    assert tl.misses == 0 and tl.dropped == 0, (tl.misses, tl.dropped)
    text = path.read_text()
    for word in ("Newcastle", "Brentford", "yeah", "there", "Lucy", "Answer"):
        assert word not in text, word
    emitted = set(h.log.names())
    assert {"admission", "delivery", "supersede", "binding", "speech", "state",
            "agent_state", "user_state", "utterance", "turn_result", "stop_speaking",
            "mute", "talk", "timeline", "backchannel_gate"} <= emitted  # fmt: skip
    s = summarise(read(path))
    assert s["schema_misses"] == 0 and s["admissions"]["duplicate"] == 1
