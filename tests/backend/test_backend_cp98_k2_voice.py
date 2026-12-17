"""CP9.8 K2 on real PostgreSQL: redelivered speech is reserved, metered and settled like
any other synthesis, and a ceiling refusal is never bypassed or retried.

The real ``VoiceController`` (owed-answer lifecycle) and a real ``VoiceMeter`` over the
PostgreSQL research repository (as the research worker role). The analytical operation is
the harness's scripted stand-in (no model, no lookup rows), so every ledger row here is
synthesis: the K2 question is what redelivery adds to the ledger, and that it settles.
"""

from __future__ import annotations

import asyncio
import sys
import time
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.lucy import voice as V
from diski9.lucy.voice import authorised_text
from diski9.lucy.voice_budget import VoiceMeter
from diski9.match_research import budget
from diski9.research_providers import voice_pricing as vp

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_research_budget import (  # noqa: E402
    ledger,
    now,
    owner,  # noqa: F401 - fixture
    repo,
)
from tests.optional_sdk import LUCY_VOICE, installed  # noqa: E402

if not installed(LUCY_VOICE):  # CI #246: the harness needs the voice SDK (absent: skip)
    pytest.skip("the optional lucy-voice extra is not installed here", allow_module_level=True)

from tests.lucy_sdk_harness import FakeBridge  # noqa: E402

P = vp.VoicePricing(vp.TEST_FIXTURE)


class Binding:
    bound, status, handle_id = True, "bound", None

    def __init__(self):
        self.cb = None

    def on_done(self, cb):
        self.cb = cb


def stack(engine, user, ceiling="10"):
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal(ceiling))
    meter = VoiceMeter(repo=repo(engine, user), config=cfg, clock=now, monotonic=time.monotonic,
                       owner_id=user, assistant="lucy", pricing=P, authorise=lambda: None)  # fmt: skip
    bridge = FakeBridge(think_s=0.05, answer_chars=400)
    c = V.VoiceController(bridge=bridge, meter=meter, publish_state=lambda s: None,
                          set_audio_input=lambda on: None)  # fmt: skip
    return c, meter, bridge


async def vehicle(c, meter, text, cut_after=None):
    b = Binding()
    inner = c.respond(text, binding=b)
    gated = authorised_text(inner, meter, c.on_synthesis_refused)
    voiced = []
    async for chunk in gated:
        voiced.append(chunk)
        if cut_after is not None and len(voiced) >= cut_after:
            break
    await gated.aclose()
    await inner.aclose()
    b.cb(cut_after is not None, len("".join(voiced)), bool(voiced))
    for _ in range(20):
        await asyncio.sleep(0.01)
    return voiced


def tts(rows, kind):
    return [r for r in rows if r["operation"] == "tts" and r["units"]["kind"] == kind]


def test_redelivered_speech_is_reserved_and_settled_once_on_postgres(engine, owner):  # noqa: F811
    async def go():
        c, meter, bridge = stack(engine, owner)
        meter.start_listening()
        await c.set_mode("talk")
        first = await vehicle(c, meter, "Who wins?", cut_after=2)
        rest = await vehicle(c, meter, "yeah")
        meter.close()
        return c, meter, bridge, first, rest

    c, meter, bridge, first, rest = asyncio.run(go())
    rows = ledger(engine, owner)
    assert bridge.calls == 1 and not [r for r in rows if r["operation"] == "lookup"]
    voiced = sum(len(x) for x in first + rest)
    assert meter.tts_sent == voiced  # nothing reached synthesis uncovered
    res, settled = tts(rows, "reservation"), tts(rows, "settlement")
    assert res and len(settled) == len(res)  # every reservation settled exactly once
    used = sum(r["units"]["reported"]["cartesia_characters"] for r in settled
               if r["units"].get("reported"))  # fmt: skip
    assert used == voiced
    assert c.questions[0].outcome == "answered_spoken"


def test_a_ceiling_refusal_stops_synthesis_and_is_never_retried_on_postgres(engine, owner):  # noqa: F811
    async def go():
        c, meter, bridge = stack(engine, owner, ceiling="0.10")  # covers one 1,200 block
        meter.start_listening = lambda: None  # no recognition block: synthesis only
        c.say_fn = lambda stream: (_ for _ in ()).throw(AssertionError("no recovery"))
        await c.set_mode("talk")
        bridge.answer_chars = 2600  # needs three blocks; the ceiling allows one
        out = await vehicle(c, meter, "Who wins?")
        for _ in range(40):  # no automatic recovery is attempted (say_fn would fail)
            await asyncio.sleep(0.05)
        meter.close()
        return c, meter, bridge, out

    c, meter, bridge, out = asyncio.run(go())
    rows = ledger(engine, owner)
    assert meter.tts_sent <= 1200
    assert c.questions[0].outcome == "delivery_exhausted" and c.questions[0].heard == set()
    assert len(tts(rows, "settlement")) == len(tts(rows, "reservation")) >= 1
    assert bridge.calls == 1
