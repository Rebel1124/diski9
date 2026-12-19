"""CP9.8 WP-F: cross-component scenarios on the real LiveKit AgentSession harness (fake
audio, recognition and synthesis; no provider). Each one spans several work packages:
WP-B turn handling, WP-C card validity, WP-E recognition context and Stage D verbal
eligibility and announcements."""

from __future__ import annotations

import asyncio
import time

import pytest

from diski9.lucy import keyterms as K
from diski9.lucy import voice as V
from diski9.lucy import voice_worker as VW

from .test_cp98d_integration import _sdk, verbal_bridge


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)


async def _talk(H, b, **build):
    from diski9.lucy.talk_context import TalkContext

    h = await H.build(bridge=b, **build)
    ctx = TalkContext(lambda fid: fid in (7, 8))
    ctx.update({"kind": "match", "fixture_id": 7, "seq": 1})
    h.controller.context = ctx
    return h, ctx


async def _until(pred, seconds=8.0):
    for _ in range(int(seconds / 0.1)):
        if pred():
            return True
        await asyncio.sleep(0.1)
    return pred()


def test_match_change_with_an_eligible_offer_and_a_pending_vocabulary_update():
    """WP-E + Stage D: the owner switches match after the read-back. The offer for the old
    match ends, the recognition update waits for settled recognition, and the phrase then
    starts nothing and is never sent to the model."""
    H = _sdk()

    async def go():
        b = verbal_bridge(H)
        h, ctx = await _talk(H, b)
        applied = []
        h.session.stt.update_options = lambda **kw: applied.append(time.monotonic())
        u = VW.wire_keyterms(h.session, h.controller, K.keyterms_for(None), h.log.event)
        await asyncio.sleep(0.3)
        try:
            await h.mic.say("Reassess the squad effect for Leeds", 1.0)
            eligible = await _until(lambda: getattr(h.controller.offers.get("reassessment"),
                                                    "state", None) == "eligible")  # fmt: skip
            ctx.update({"kind": "match", "fixture_id": 8, "seq": 2})
            h.controller.on_context(8)
            u.want(K.keyterms_for(None), u.ticket())  # the new match's list (no names here)
            calls = b.calls
            await h.mic.say("Confirm reassessment", 0.8)
            await asyncio.sleep(2.5)
        finally:
            await h.close()
        return b, eligible, calls, applied, h

    b, eligible, calls, applied, h = asyncio.run(go())
    assert eligible
    assert b.relays == [] and b.calls == calls  # nothing relayed, nothing sent to the model
    assert h.controller.offers.find("oid-1").ended == "match_changed"


@pytest.mark.parametrize("can_pause", [False, True])
def test_talking_over_the_read_back(can_pause):
    """WP-B interruption + Stage D. Without pause support LiveKit cuts the read-back off:
    it was not delivered, so the spoken confirmation is refused (the screen still works).
    With pause support (as the room output has) LiveKit pauses under the owner's voice
    and resumes; a read-back that then plays to its end counts as delivered."""
    H = _sdk()

    async def go():
        b = verbal_bridge(H)
        b.answer_chars = 20  # a short reply, so the read-back is what is playing
        b.first = False  # no card on the warm-up answer
        h, _ = await _talk(H, b, can_pause=can_pause)
        await asyncio.sleep(0.3)
        try:
            # LiveKit's echo-cancellation warm-up: the session's first reply cannot be
            # interrupted by voice for 3 s (K1), so a first exchange comes first
            await h.mic.say("How are you today?", 0.8)
            await asyncio.sleep(4.5)
            b.first = True
            await h.mic.say("Reassess the squad effect for Leeds", 1.0)
            await _until(lambda: h.controller.agent_speaking, 6)
            await asyncio.sleep(0.4)
            await h.mic.say("Hang on, what about their press", 1.2)  # over Lucy
            await asyncio.sleep(2.0)
            offer = h.controller.offers.find("oid-1")
            segments = list(h.speaker.segments)
        finally:
            await h.close()
        return b, offer, segments

    b, offer, segments = asyncio.run(go())
    assert offer is not None and b.relays == []
    played_out = not segments[-2].interrupted  # the card reply with its read-back
    assert (offer.read_back_at is not None) == played_out  # delivered iff it played out
    if not can_pause:
        assert not played_out and offer.read_back_at is None


def test_an_announcement_never_interrupts_lucys_answer_and_follows_it(monkeypatch):
    """Stage D announcements + WP-B delivery: a completion arriving while Lucy answers is
    spoken only after her answer has finished and the room is quiet."""
    H = _sdk()
    monkeypatch.setattr(V, "ANNOUNCE_QUIET_S", 0.3)

    async def go():
        b = verbal_bridge(H)
        b.first = False  # no card: an ordinary answer
        b.answer_chars = 240
        h, _ = await _talk(H, b)
        said = []
        real = h.controller.say_fn

        def spy(gen):
            said.append((time.monotonic(), h.controller.agent_speaking))
            return real(gen)

        h.controller.say_fn = spy
        await asyncio.sleep(0.3)
        try:
            await h.mic.say("Who wins the midfield battle?", 1.0)
            await _until(lambda: h.controller.agent_speaking, 6)
            h.controller.announce([{"id": "e1", "kind": "research", "outcome": "completed",
                                    "label": "Leeds United v Fulham"}])  # fmt: skip
            await _until(lambda: not h.controller.agent_speaking, 15)
            ended = time.monotonic()
            await asyncio.sleep(2.0)
        finally:
            await h.close()
        return said, ended

    said, ended = asyncio.run(go())
    assert said and all(t >= ended - 0.05 and not speaking for t, speaking in said)
