"""CP9.8 WP-B against the REAL pinned LiveKit AgentSession (offline harness).

Representative reproductions of the fragmented 18 Dec 2026 Talk patterns (content-free;
synthetic text). The harness drives LiveKit's own turn handling with scripted voice
activity and recogniser events; the controller, gate and merge are production code.
"""

from __future__ import annotations

import asyncio
import time

import pytest

pytest.importorskip("livekit.agents")

from livekit.agents import stt, vad  # noqa: E402

from diski9.lucy import sdk_compat  # noqa: E402
from diski9.lucy import voice as V  # noqa: E402
from tests import lucy_sdk_harness as H  # noqa: E402

pytestmark = pytest.mark.skipif(not sdk_compat.supported(),
                                reason="the harness checks the pinned LiveKit Agents version")  # fmt: skip


async def speech(mic, dur: float, finals: list[tuple[float, str]]):
    """Continuous speech for ``dur`` s; the recogniser sends each (time, text) final while
    voice activity still reports speech (Deepgram after a short pause)."""
    mic._vad(vad.VADEvent(type=vad.VADEventType.START_OF_SPEECH, samples_index=0,
                          timestamp=time.time(), speech_duration=0.0, silence_duration=0.0,
                          speaking=True))  # fmt: skip
    mic._stt(stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH))
    el, todo = 0.0, list(finals)
    while el < dur:
        await asyncio.sleep(H.VAD_STEP_S)
        el += H.VAD_STEP_S
        mic._vad(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, samples_index=0,
                              timestamp=time.time(), speech_duration=el, silence_duration=0.0,
                              speaking=True, probability=0.9))  # fmt: skip
        while todo and el >= todo[0][0]:
            _, text = todo.pop(0)
            mic._stt(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT,
                                     alternatives=[stt.SpeechData(language="en", text=text,
                                                                  confidence=0.99)]))  # fmt: skip
            mic._stt(stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH))
    mic._vad(vad.VADEvent(type=vad.VADEventType.END_OF_SPEECH, samples_index=0,
                          timestamp=time.time(), speech_duration=dur, silence_duration=0.0,
                          speaking=False))  # fmt: skip
    for _ in range(4):
        await asyncio.sleep(H.VAD_STEP_S)
        mic._vad(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, samples_index=0,
                              timestamp=time.time(), speech_duration=0.0,
                              silence_duration=H.VAD_STEP_S, speaking=False,
                              raw_accumulated_silence=1.0, probability=0.0))  # fmt: skip
    return time.time()


def run(script, **bridge):
    async def go():
        h = await H.build(bridge=H.FakeBridge(**({"think_s": 1.0, "answer_chars": 200}
                                                  | bridge)))  # fmt: skip
        await asyncio.sleep(0.3)
        try:
            await script(h)
        finally:
            await h.close()
        return h

    return asyncio.run(go())


def ev(h, name):
    return [f for n, f in h.log.events if n == name]


def test_clean_question_is_not_held_and_keeps_its_latency():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(4.0)

    h = run(script)
    assert ev(h, "gate") == [] and h.bridge.calls == 1
    m = h.controller.questions[0].speech.timeline.measures()
    assert m["gate_hold_s"] is None and m["commit_delay_server_s"] < 1.0


def test_pattern_premature_final_mid_question_is_one_paid_question():
    """Chains [5,6], [11,12], [22,23], [25,26], [27,28]: LiveKit committed after a short
    pause while the owner went on speaking; the rest arrived as a second final. Before:
    two paid turns and a combined delivery. Now: held, consolidated, one dispatch, one
    audible answer, admitted after the owner's own speech end."""

    async def script(h):
        h.end = await speech(h.mic, 3.0, [(0.8, "What about Newcastle"),
                                          (2.6, "and their away form this season?")])  # fmt: skip
        await asyncio.sleep(6.0)

    h = run(script)
    assert h.bridge.calls == 1
    assert h.bridge.turns[0].text == "What about Newcastle and their away form this season?"
    assert h.bridge.turns[0].started >= h.end - 0.05  # nothing dispatched mid-speech
    assert [q.outcome for q in h.controller.questions] == ["answered_spoken"]
    assert len(h.speaker.segments) == 1
    m = h.controller.questions[0].speech.timeline.measures()
    assert m["gate_commits"] == 2 and m["admitted_while_speaking"] is False
    phases = [f["phase"] for f in ev(h, "gate")]
    assert phases[0] == "hold" and phases[-1] == "released"


def test_pattern_chain_7_cumulative_finals_are_one_question():
    """Chain 7: three commits of 105, 110 and 209 characters, each repeating the earlier
    words and extending them, became three extra paid turns. Reproduced: while the owner
    is still speaking LiveKit keeps the user turn open and each commit it makes carries
    the whole transcript so far (the recogniser's finals are disjoint; LiveKit joins
    them). Now: held and consolidated as cumulative - one question, no duplication."""
    a = "So looking at the Leeds against Fulham match how much weight would you put on recent"
    b = "form"
    c = "at home and does Fulham's away record change the totals line at all"
    texts = []

    async def script(h):
        inner = h.controller.respond

        def spy(text, **kw):
            texts.append(text)
            return inner(text, **kw)

        h.controller.respond = spy
        h.end = await speech(h.mic, 4.0, [(0.8, a), (1.6, b), (3.4, c)])
        await asyncio.sleep(6.0)

    h = run(script)
    full = f"{a} {b} {c}"
    assert texts[0] == a and texts[-1] == full  # LiveKit's own commits were cumulative
    assert all(texts[i + 1].startswith(texts[i]) for i in range(len(texts) - 1))
    assert h.bridge.calls == 1 and h.bridge.turns[0].text == full
    actions = [f.get("action") for f in ev(h, "gate") if f["phase"] == "consolidated"]
    assert actions and set(actions) == {"cumulative"}
    assert len(h.speaker.segments) == 1


def test_pattern_hesitation_after_commit_is_merged_before_audio():
    """Chains [1,2], [13,14]: the owner paused long enough for a clean commit, then went
    on before any of the answer was audible. Recovery (B2): one combined question, one
    audible answer; the first call was dispatched and is not free (two calls)."""

    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(0.7)
        await h.mic.say("I mean away from home.", 0.8)
        await asyncio.sleep(8.0)

    h = run(script, think_s=3.0)  # the first answer is still being prepared
    assert h.bridge.calls == 2  # dispatched calls (the first one superseded mid-way)
    qs = [(q.kind, q.outcome) for q in h.controller.questions]
    assert qs == [("ordinary", "merged"), ("merged", "answered_spoken")]
    assert h.bridge.turns[1].text == "What about Newcastle? I mean away from home."
    assert len(h.speaker.segments) == 1 and not h.bridge.turns[0].replied


def test_speech_beyond_the_bound_is_never_dispatched_while_speaking(monkeypatch):
    monkeypatch.setattr(V, "GATE_HOLD_S", 1.0)

    async def script(h):
        h.end = await speech(h.mic, 3.5, [(0.5, "Tell me about the totals line")])
        await asyncio.sleep(5.0)

    h = run(script)
    assert h.bridge.calls == 1 and h.bridge.turns[0].started >= h.end - 0.05
    assert [f["phase"] for f in ev(h, "gate")] == ["hold", "extended", "released"]


def test_reconcile_counts_additions_before_audio_for_the_live_baseline():
    """The live acceptance measure (53% of initial questions had additions before audio on
    18 Dec; target 15% or less) is computed from the timeline. Offline this only shows the
    measure exists and is content-free - not that the live target is met."""

    async def script(h):
        await speech(h.mic, 3.0, [(0.8, "What about Newcastle"), (2.6, "at home?")])
        await asyncio.sleep(5.0)
        await h.mic.say("And Leeds?", 0.6)
        await asyncio.sleep(5.0)

    h = run(script)
    adm = [f["outcome"] for f in ev(h, "admission")]
    initial = sum(1 for o in adm if o in ("admitted", "held"))
    additions = sum(1 for o in adm if o in ("addition", "merged"))
    assert initial == 2 and additions == 0 and h.bridge.calls == 2
