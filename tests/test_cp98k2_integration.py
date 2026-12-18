"""CP9.8 K2: financial and persistence effects of the owed-answer lifecycle, on the REAL
stack (owner review section 11).

``VoiceController`` + ``TextBridge`` + ``TextHandler`` + the turn engine + ``budget``
reservations and settlement (the in-memory research repository; PostgreSQL in
``tests/backend/test_backend_cp98_k2_voice``) + a real ``VoiceMeter`` at the approved voice
prices. The transport is the worker's own synthesis gate (``authorised_text``) and a
binding that reports playback as LiveKit would. Scripted model: no provider, no network.

Shown here: redelivery calls no model and makes no analytical reservation; the original
operation settles once; the exchange is saved once; additional synthesis is reserved and
metered like any other; a refused synthesis is never retried and never counted as heard;
automatic recovery cannot create unbounded synthesis.
"""

from __future__ import annotations

import asyncio
import dataclasses

import pytest

from diski9.lucy import voice as V
from diski9.lucy.voice import authorised_text
from tests.test_cp98l1_simulation import ORDINARY, Session, env, store  # noqa: F401

LONG = [
    dataclasses.replace(
        ORDINARY[0],
        text=" ".join(f"Point {i}: Brookvale edge it at home, but only just." for i in range(8)),
    )
]


class Binding:
    bound, status, handle_id = True, "bound", None

    def __init__(self):
        self.cb = None

    def on_done(self, cb):
        self.cb = cb


async def vehicle(s, text, *, cut_after: int | None = None, before_audio: bool = False):
    """One utterance's speech: the controller's stream through the real synthesis gate;
    optionally cut by LiveKit after ``cut_after`` sentences (reported as interrupted with
    exactly the text that was voiced, or with nothing when ``before_audio``)."""
    b = Binding()
    refused = []

    def on_refused():
        refused.append(1)
        s.c.on_synthesis_refused()

    inner = s.c.respond(text, binding=b)
    gated = authorised_text(inner, s.meter, on_refused)
    voiced = []
    async for chunk in gated:
        voiced.append(chunk)
        if cut_after is not None and len(voiced) >= cut_after:
            break
    await gated.aclose()
    await inner.aclose()
    if b.cb is not None:
        played = 0 if before_audio else len("".join(voiced))
        b.cb(cut_after is not None, played, bool(played))
    for _ in range(20):
        await asyncio.sleep(0.01)
    return voiced, refused


def lookups(s, kind):
    return [r for r in s.repo.ledger if r["operation"] == "lookup" and r["units"]["kind"] == kind]


def tts_rows(s, kind):
    return [r for r in s.repo.ledger if r["operation"] == "tts" and r["units"]["kind"] == kind]


def test_redelivery_after_a_cut_calls_no_model_and_reserves_only_synthesis(store):  # noqa: F811
    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.steps[:] = list(LONG)
        first, _ = await vehicle(s, "Who wins at Brookvale?", cut_after=2)
        rest, _ = await vehicle(s, "yeah")  # an acknowledgement: the vehicle delivers
        s.meter.close()
        return s, first, rest

    s, first, rest = asyncio.run(go())
    assert len(s.model.calls) == 1  # one analytical call, never repeated
    assert len(lookups(s, "reservation")) == 1 and len(lookups(s, "settlement")) == 1
    th = s.h.sessions.open(s.owner, "lucy").thread(s.ctx.fixture_id)
    assert [t.role for t in th.turns] == ["owner", "lucy"]  # saved once; nothing lost
    assert len(first) == 2 and len(first) + len(rest) == 8  # resumed at sentence 3
    voiced = sum(len(x) for x in first + rest)
    assert s.meter.tts_sent == voiced  # every character sent was covered first
    assert tts_rows(s, "settlement") and len(tts_rows(s, "settlement")) == len(
        tts_rows(s, "reservation")
    )  # each synthesis reservation settled exactly once
    assert s.c.questions[0].outcome == "answered_spoken"
    replies = [r for r in s.replies() if r["status"] == "completed"]
    assert len(replies) == 1  # one published reply: no duplicate cards or actions


def test_a_duplicate_utterance_never_creates_a_second_exchange(store):  # noqa: F811
    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.steps[:] = list(ORDINARY)
        await vehicle(s, "Who wins at Brookvale?", cut_after=1, before_audio=True)
        out, _ = await vehicle(s, "Who wins at Brookvale?")  # the same final again
        s.meter.close()
        return s, out

    s, out = asyncio.run(go())
    assert len(s.model.calls) == 1 and len(lookups(s, "reservation")) == 1
    assert "".join(out).startswith("Brookvale edge it")
    th = s.h.sessions.open(s.owner, "lucy").thread(s.ctx.fixture_id)
    assert [t.role for t in th.turns] == ["owner", "lucy"]


def test_refused_synthesis_is_not_bypassed_retried_or_counted_as_heard(store):  # noqa: F811
    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.meter.limits = dataclasses.replace(s.meter.limits, session_tts_chars=60)
        s.c.say_fn = lambda stream: pytest.fail("no automatic recovery against a refusal")
        s.steps[:] = list(LONG)
        out, refused = await vehicle(s, "Who wins at Brookvale?")
        for _ in range(40):  # no automatic recovery is attempted (say_fn would fail)
            await asyncio.sleep(0.05)
        s.meter.close()
        return s, out, refused

    s, out, refused = asyncio.run(go())
    assert refused and s.meter.tts_sent <= 60  # the gate held
    assert s.c.questions[0].outcome == "delivery_exhausted"
    assert s.c.questions[0].heard == set()
    assert len(s.model.calls) == 1
    th = s.h.sessions.open(s.owner, "lucy").thread(s.ctx.fixture_id)
    assert th.turns[-1].role == "notice"  # recorded: nothing of it counted as heard


def test_automatic_recovery_cannot_create_unbounded_synthesis(store):  # noqa: F811
    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.c.user_quiet_since = -1e9
        says = []

        def say(stream):  # each recovery is cut after its first sentence
            b = Binding()
            says.append(b)

            async def consume():
                gated = authorised_text(stream, s.meter, s.c.on_synthesis_refused)
                agen = gated.__aiter__()
                n = 0
                async for chunk in agen:
                    n += len(chunk)
                    break
                await gated.aclose()
                await stream.aclose()
                b.cb(True, n, True)

            asyncio.ensure_future(consume())
            return b

        s.c.say_fn = say
        s.steps[:] = list(LONG)
        await vehicle(s, "Who wins at Brookvale?", cut_after=1)
        for _ in range(80):
            await asyncio.sleep(0.1)
            s.t["s"] += 1  # the controller's clock is the session's monotonic time
            if s.c.questions[0].terminal:
                break
        s.meter.close()
        return s, says

    s, says = asyncio.run(go())
    q = s.c.questions[0]
    assert len(says) == V.MAX_AUTO_RECOVERIES and q.outcome == "delivery_exhausted"
    assert len(s.model.calls) == 1 and len(lookups(s, "reservation")) == 1
    reply = len(LONG[0].text) + 8
    assert s.meter.tts_sent <= reply * (1 + V.MAX_AUTO_RECOVERIES)  # bounded


def test_a_combined_follow_up_is_an_ordinary_reserved_turn(store, monkeypatch):  # noqa: F811
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)

    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.steps[:] = list(ORDINARY) + list(ORDINARY)
        await vehicle(s, "Who wins at Brookvale?", cut_after=1, before_audio=True)
        out, _ = await vehicle(s, "And their away form?")
        for _ in range(30):
            await asyncio.sleep(0.01)
        s.meter.close()
        return s, out

    s, out = asyncio.run(go())
    assert len(s.model.calls) == 2  # the original + one follow-up, each its own call
    assert len(lookups(s, "reservation")) == 2 and len(lookups(s, "settlement")) == 2
    assert [q.kind for q in s.c.questions] == ["ordinary", "follow_up"]
    assert "".join(out).count("Brookvale edge it") == 2  # both answers, in order


def test_a_follow_up_refused_by_the_frequency_guard_still_delivers_the_original(
    store,  # noqa: F811
    monkeypatch,
):
    # CP9.8 WP-B: the K2 follow-up, exercised past the B2 merge bound (MAX_MERGES reached);
    # before the bound an addition before any audio merges (tests/test_cp98wpb_*.py)
    monkeypatch.setattr(V, "MAX_MERGES", 0)
    monkeypatch.setenv("LUCY_TALK_RUNAWAY_MAX_CALLS", "1")

    async def go():
        s = Session(store)
        await s.c.set_mode("talk")
        s.steps[:] = list(ORDINARY)
        await vehicle(s, "Who wins at Brookvale?", cut_after=1, before_audio=True)
        out, _ = await vehicle(s, "And their away form?")
        for _ in range(30):
            await asyncio.sleep(0.01)
        s.meter.close()
        return s, out

    s, out = asyncio.run(go())
    text = "".join(out)
    assert text.startswith("Brookvale edge it")  # the original answer, delivered
    assert "That's a lot of messages" in text  # the refusal, said once
    assert len(s.model.calls) == 1 and len(lookups(s, "reservation")) == 1
    assert s.c.questions[1].kind == "follow_up" and s.c.questions[1].outcome == "refused"
