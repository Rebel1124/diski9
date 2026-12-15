"""CP9.8 Stage B (D6) voice reservations on real PostgreSQL, as the research worker role.

The ``stt`` and ``tts`` operations already exist in ``match_research.usage_ledger``
(``app_0013``); no migration. Checked here: a voice reservation row carries no charge and
counts as open against the one ceiling; concurrent voice and text reservations never pass
the ceiling; settlement is exactly once and keeps its operation; the abandoned sweep
charges an unsettled voice reservation in full, once; voice rows never touch the daily,
in-flight or runaway lookup counters; the open-voice limit holds.
"""

from __future__ import annotations

import sys
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from diski9.match_research import budget
from diski9.research_providers import voice_pricing as vp

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_c3m_settlement import res as lookup_res  # noqa: E402
from tests.backend.test_backend_c3m_settlement import reserve as reserve_lookup  # noqa: E402
from tests.backend.test_backend_research_budget import (  # noqa: E402
    in_threads,
    ledger,
    now,
    owner,  # noqa: F401 - fixture
    repo,
)

P = vp.VoicePricing(vp.TEST_FIXTURE)
STT = {"deepgram_stt_seconds": 120, "livekit_participant_seconds": 240}
TTS = {"cartesia_characters": 1200}


def vres(c, op="stt", at=None):
    units = STT if op == "stt" else TTS
    est, reserved = P.reservation_amounts(units)
    return budget.Reservation(budget.VOICE, reserved, est, at or now(), c, P.PRICING_VERSION,
                              "deepgram" if op == "stt" else "cartesia", "m", units,
                              P.SAFETY_FACTOR, activity=budget.VOICE,
                              charge_model=budget.USAGE_V2, voice_operation=op)  # fmt: skip


def vreserve(engine, user, r):
    vid = f"voice-{r.voice_operation}-{uuid.uuid4()}"
    repo(engine, user).reserve_voice(vid, r, user_id=user, assistant="lucy")
    return vid


def vsettle(engine, user, vid, r, used):
    units = {k: int(v * used) for k, v in r.units.items()}
    st = budget.settle(P, r.reserved_usd, r.estimated_usd, operation=r.voice_operation,
                       sent=bool(used), usage=units if used else None, provider=r.provider,
                       model=r.model, lookup_id=vid, charge_model=budget.USAGE_V2)  # fmt: skip
    return repo(engine, user).settle_voice(vid, st, user_id=user, assistant="lucy", at=now())


def cfg(**kw):
    return budget.BudgetConfig(**({"monthly_ceiling_usd": Decimal("10")} | kw))


def committed(engine, user, c):
    return repo(engine, user).usage_summary(now(), c, user_id=user)["committed_usd"]


def test_voice_reservation_is_open_until_settled_once_with_its_operation(engine, owner):  # noqa: F811
    c = cfg()
    r = vres(c, "stt")
    vid = vreserve(engine, owner, r)
    (row,) = ledger(engine, owner)
    assert row["operation"] == "stt" and row["cap_relevant_usd"] == 0
    assert row["units"]["activity"] == "voice"
    assert committed(engine, owner, c) == r.reserved_usd == Decimal("0.015250")
    assert vsettle(engine, owner, vid, r, 0.5)
    assert not vsettle(engine, owner, vid, r, 1.0)  # exactly once
    rows = ledger(engine, owner)
    assert [x["operation"] for x in rows] == ["stt", "stt"]
    assert rows[1]["units"]["reported"]["deepgram_stt_seconds"] == 60
    assert committed(engine, owner, c) == rows[1]["cap_relevant_usd"] > 0


def test_concurrent_voice_and_text_reservations_never_pass_the_ceiling(engine, owner):  # noqa: F811
    c = cfg(monthly_ceiling_usd=Decimal("0.40"), max_open_voice_reservations=20,
            max_inflight_fact_checks=20)  # fmt: skip

    def one(i):
        if i % 2:
            return reserve_lookup(engine, owner, lookup_res(c))
        return vreserve(engine, owner, vres(c, "tts"))

    in_threads(10, one)
    assert committed(engine, owner, c) <= c.monthly_ceiling_usd


def test_the_sweep_charges_a_lost_voice_meter_in_full_once(engine, owner):  # noqa: F811
    c = cfg()
    r = vres(c, "tts", at=now() - timedelta(seconds=400))
    vid = vreserve(engine, owner, r)
    vreserve(engine, owner, vres(c, "stt"))  # any later reservation sweeps it
    swept = [x for x in ledger(engine, owner) if x["units"].get("charge_basis") == "abandoned"]
    assert len(swept) == 1 and swept[0]["operation"] == "tts"
    assert swept[0]["cap_relevant_usd"] == Decimal("0.097500")
    assert not vsettle(engine, owner, vid, r, 1.0)  # the late meter adds nothing


def test_voice_rows_do_not_touch_lookup_counters(engine, owner):  # noqa: F811
    c = cfg(daily_fact_checks=1, runaway_max_calls=1, max_inflight_fact_checks=1)
    for _ in range(2):
        vreserve(engine, owner, vres(c, "tts"))
    reserve_lookup(engine, owner, lookup_res(c))  # still the first lookup of the day


def test_the_open_voice_limit_holds(engine, owner):  # noqa: F811
    import pytest

    c = cfg()
    for _ in range(3):
        vreserve(engine, owner, vres(c, "stt"))
    with pytest.raises(budget.BudgetRefused) as exc:
        vreserve(engine, owner, vres(c, "stt"))
    assert exc.value.reason == "voice_busy"


def test_a_settlement_must_match_its_voice_reservation(engine, owner):  # noqa: F811
    import pytest

    from diski9.match_research.lifecycle import LifecycleError

    c = cfg()
    r = vres(c, "stt")
    vid = vreserve(engine, owner, r)
    wrong = budget.settle(P, r.reserved_usd, r.estimated_usd, operation="tts", sent=True,
                          usage={"cartesia_characters": 5}, provider="cartesia", model="m",
                          lookup_id=vid, charge_model=budget.USAGE_V2)  # fmt: skip
    with pytest.raises(LifecycleError):
        repo(engine, owner).settle_voice(vid, wrong, user_id=owner, assistant="lucy", at=now())
