"""CP9.8 WP-A against the REAL pinned LiveKit AgentSession (offline harness).

The harness (``tests/lucy_sdk_harness.py``) drives LiveKit's own turn handling with
scripted voice activity and transcripts. It reproduces the live trigger of RC2: a final
transcript arriving while voice activity still reports speech makes LiveKit commit the
turn while the owner is speaking (its own turn metrics then carry no speech end). Before
WP-A the controller filled that gap with the previous utterance's speech end.
"""

from __future__ import annotations

import asyncio
import time

import pytest

pytest.importorskip("livekit.agents")

from livekit.agents import stt, vad  # noqa: E402

from diski9.lucy import sdk_compat  # noqa: E402
from tests import lucy_sdk_harness as H  # noqa: E402

pytestmark = pytest.mark.skipif(not sdk_compat.supported(),
                                reason="the harness checks the pinned LiveKit Agents version")  # fmt: skip


async def final_mid_speech(mic, text, dur=3.0, at=0.8):
    """Speech for ``dur`` s with the recogniser's final transcript ``at`` s in (as
    Deepgram does after a short pause), voice activity continuing throughout."""
    mic._vad(vad.VADEvent(type=vad.VADEventType.START_OF_SPEECH, samples_index=0,
                          timestamp=time.time(), speech_duration=0.0, silence_duration=0.0,
                          speaking=True))  # fmt: skip
    mic._stt(stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH))
    el, sent = 0.0, False
    while el < dur:
        await asyncio.sleep(H.VAD_STEP_S)
        el += H.VAD_STEP_S
        mic._vad(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, samples_index=0,
                              timestamp=time.time(), speech_duration=el, silence_duration=0.0,
                              speaking=True, probability=0.9))  # fmt: skip
        if not sent and el >= at:
            sent = True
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


def run(script):
    async def go():
        h = await H.build(bridge=H.FakeBridge(think_s=1.0, answer_chars=200))
        await asyncio.sleep(0.3)
        try:
            await script(h)
        finally:
            await h.close()
        return h

    return asyncio.run(go())


def measures(h):
    return [q.speech.timeline.measures() for q in h.controller.questions]


def test_a_clean_question_measures_its_own_commit_delay():
    async def script(h):
        await h.mic.say("What about Newcastle?", 0.8)
        await asyncio.sleep(4.0)

    (m,) = measures(run(script))
    assert m["admitted_while_speaking"] is False and m["speech_end_source"] == "vad_speech_end"
    assert 0.0 <= m["commit_delay_server_s"] < 3.5
    assert m["first_audio_server_s"] is not None and m["null_reasons"] is None


def test_rc2_reproduced_commit_while_speaking_never_takes_the_earlier_speech_end():
    """An earlier exchange ends 10+ s before; LiveKit commits the second question while
    the owner is still speaking. Pre-WP-A its 'commit delay' was the gap back to the
    earlier utterance's end (the 21-118 s figures).

    CP9.8 WP-B: the speech-state gate now holds it (unpaid) until the owner stops plus the
    margin, so it is admitted after the owner's own speech end: every measure comes from
    this utterance, and the hold is recorded."""

    async def script(h):
        await h.mic.say("Good evening", 0.6)
        await asyncio.sleep(6.0)
        h.earlier_end = h.controller.user_speech_end
        await final_mid_speech(h.mic, "What about Newcastle", dur=3.0, at=0.8)
        await asyncio.sleep(5.0)

    h = run(script)
    first, second = measures(h)
    assert first["admitted_while_speaking"] is False
    assert second["admitted_while_speaking"] is False  # held until the owner stopped
    assert second["speech_end_source"] in ("vad_speech_end", "state_change")
    assert 0.0 <= second["commit_delay_server_s"] < 1.0  # own end; includes the margin
    assert 1.5 < second["gate_hold_s"] < 3.5 and second["gate_commits"] == 1
    turn_start = h.controller.questions[1].speech.timeline.walls["turn_start"]
    assert turn_start - h.earlier_end > 6.0  # the earlier end was never used
    for k in ("first_audio_server_s", "playout_end_server_s"):
        assert second[k] is None or second[k] < 6.0, (k, second[k])
    assert h.bridge.calls == 2  # one paid call per question, none while speaking


def test_admission_events_record_speech_state_and_turn_rows_are_schema_clean():
    from diski9.lucy import voice_timeline as T

    async def script(h):
        await final_mid_speech(h.mic, "What about Newcastle", dur=2.0, at=0.6)
        await asyncio.sleep(4.0)

    h = run(script)
    adm = [f for n, f in h.log.events if n == "admission"]
    assert adm[0]["outcome"] == "held" and adm[0]["while_speaking"] is True
    q = [f for n, f in h.log.events if n == "question" and f.get("phase") == "admitted"]
    assert q[0]["while_speaking"] is False  # WP-B: admitted only once the owner stopped
    tl = T.Timeline(None)
    for name in ("turn", "admission", "gate", "question"):
        for f in [f for n, f in h.log.events if n == name]:
            tl.line(name, **f)
    assert tl.dropped == 0
