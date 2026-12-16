"""CP9.8 K1: Gate L1 run 3 defects reproduced against the REAL pinned LiveKit AgentSession.

These tests drive LiveKit Agents 1.9.1's own ``AgentSession`` (speech scheduling,
endpointing, VAD-mode interruption with the room output's pause capability, the user-turn
cancellation of the current reply) with Diski 9's real ``LucyVoiceAgent``,
``VoiceController`` and worker session wiring. The owner's microphone, recognition, turn
detector, synthesis, audio output and the turn engine are offline stand-ins
(``tests/lucy_sdk_harness.py`` lists what each does and does not show).

K2 note: eight K1 characterisation tests (D-PLAYBACK, D-STATE, the orphaned cancellations,
the follow-up replacing the answer, Stop dropping the question, acknowledgements cutting
Lucy off, missing heard accounting, and the binding sensitivity check) were deliberately
inverted when K2 corrected those defects; their inverted forms are in
``test_cp98k2_sdk_harness``, and the K2 mutation run shows each defect is still caught if
reintroduced. Kept here: the SDK event order, the noise control case, the AEC warm-up
(retained behaviour) and runtime timeline coverage.

No network, provider, room or paid call: the session is started without a room and every
plugin is local.
"""

from __future__ import annotations

import asyncio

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
# ================================================================ pre-audio cancellation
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


# ================================================================ during playback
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
