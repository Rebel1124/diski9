"""CP9.8 Stage B corrections (section 9): Gate L1 financial feasibility, simulated through
the REAL reservation, settlement and ceiling code (no provider, no network).

The proposed L1 scope is one continuous ~12-minute Talk session with 22 owner utterances,
at least 10 of them interrupting a reply. Prices are the PROPOSED conservative table from
the official provider pages read on 15 Dec 2026 (``PROPOSED`` below; not approved, so
production voice stays fail-closed): Deepgram Nova-3 streaming at the regular (not
promotional) $0.0077/min plus keyterms $0.0013/min; Cartesia at the Pro overage rate of
$65 per 1M characters (ledger-equivalent, whatever the plan's credits); LiveKit WebRTC at
the Ship overage rate of $0.0005 per participant-minute (the Build page does not state a
hard stop). OpenAI at the code's table ($2 / $0.10 cached / $10 per 1M), which matches the
official page.

Every step's reservation passes ``budget.check`` against a ceiling of the probe cap (the
launcher sets month-to-date + cap; month-to-date is 0 here), so a refusal in this
simulation is exactly what would happen live.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.lucy import engine as eng
from diski9.lucy.voice_budget import VoiceMeter
from diski9.match_research import budget
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_providers import pricing
from diski9.research_providers import voice_pricing as vp

OWNER = "00000000-0000-0000-0000-00000000aa01"
PROPOSED = vp.VoicePriceTable(
    prices={
        "deepgram_stt_seconds": (Decimal("0.0077") + Decimal("0.0013")) / 60,
        "cartesia_characters": Decimal("65") / 1_000_000,
        "livekit_participant_seconds": Decimal("0.0005") / 60,
    },
    verified_on=date(2026, 12, 15),
    source="PROPOSED, not approved: deepgram.com/pricing, cartesia.ai/pricing, "
    "livekit.com/pricing (official pages, 15 Dec 2026)",
    livekit_plan="build (no hard stop stated; priced at the Ship overage rate)",
    livekit_hard_cap_verified=False,
    cartesia_plan="unknown until the owner confirms",
)

# (kind, model calls, input, cached input, output, spoken characters) per utterance
ORDINARY = ("ordinary", 11_500, 8_400, 300, 450)
ANALYTICAL = ("analytical", 26_400, 16_800, 400, 650)
DEEP = ("analytical", 43_800, 25_200, 500, 650)
INTERRUPTED = ("interrupted", 11_500, 8_400, 300, 450)  # the call finishes; full text sent
SCRIPT = [ORDINARY, ORDINARY, ANALYTICAL, INTERRUPTED, ORDINARY, INTERRUPTED, DEEP,
          INTERRUPTED, ORDINARY, INTERRUPTED, ANALYTICAL, INTERRUPTED, ORDINARY, INTERRUPTED,
          ANALYTICAL, INTERRUPTED, DEEP, INTERRUPTED, ORDINARY, INTERRUPTED, ANALYTICAL,
          INTERRUPTED]  # fmt: skip
SESSION_S = 720
ACK_CHARS, NOTICE_CHARS = 6 * 35, 3 * 60


def simulate(cap: str):
    repo = InMemoryRepository()
    cfg = budget.BudgetConfig(monthly_ceiling_usd=Decimal(cap))
    t0 = datetime(2026, 12, 16, 10, tzinfo=UTC)
    clock = {"s": 0.0}

    def now():
        return t0 + timedelta(seconds=clock["s"])

    meter = VoiceMeter(repo=repo, config=cfg, clock=now, monotonic=lambda: clock["s"],
                       owner_id=OWNER, assistant="lucy", pricing=vp.VoicePricing(PROPOSED),
                       authorise=lambda: None)  # fmt: skip
    est, res = pricing.reservation_amounts(eng.TURN_RESERVATION)
    rows, refusals, peak_open = [], [], Decimal(0)
    meter.start_listening()
    step = SESSION_S / len(SCRIPT)
    extra_chars = iter([ACK_CHARS / 6] * 6 + [NOTICE_CHARS / 3] * 3)
    for i, (kind, inp, cached, out, chars) in enumerate(SCRIPT):
        lid = f"turn-{i}"
        r = budget.Reservation("lookup", res, est, now(), cfg, pricing.PRICING_VERSION, "openai",
                               "gpt-6.2-sol", dict(eng.TURN_RESERVATION),
                               activity="conversation", charge_model=budget.USAGE_V2)  # fmt: skip
        try:
            repo.reserve_lookup(lid, r, user_id=OWNER, assistant="lucy", reconcile=None)
        except budget.BudgetRefused as exc:
            refusals.append((i, "turn", exc.reason))
            break
        s = repo.usage_summary(now(), cfg, user_id=OWNER)
        peak_open = max(peak_open, s["committed_usd"] - s["buffered_cap_relevant_usd"])
        usage = {"openai_input": inp - cached, "openai_cached_input": cached,
                 "openai_output": out}  # fmt: skip
        st = budget.settle(pricing, res, est, operation="lookup", sent=True, usage=usage,
                           provider="openai", model="gpt-6.2-sol", lookup_id=lid,
                           charge_model=budget.USAGE_V2)  # fmt: skip
        repo.settle_lookup(lid, st, user_id=OWNER, assistant="lucy", at=now())
        spoken = chars + int(next(extra_chars, 0))
        if not meter.authorise_tts(spoken):
            refusals.append((i, "speech", "budget"))
        for _ in range(int(step)):
            meter.admit_audio(1.0)
            clock["s"] += 1
            if meter.tick() == "stop_audio":
                refusals.append((i, "audio", meter.stop_reason))
                break
        s = repo.usage_summary(now(), cfg, user_id=OWNER)
        rows.append({"t": round(clock["s"]), "utterance": i + 1, "kind": kind,
                     "settled": s["buffered_cap_relevant_usd"],
                     "open": s["committed_usd"] - s["buffered_cap_relevant_usd"],
                     "headroom": s["headroom_usd"]})  # fmt: skip
        if refusals:
            break
    meter.close()
    final = repo.usage_summary(now(), cfg, user_id=OWNER)
    return rows, refusals, final, peak_open


def table(rows) -> str:
    out = ["t(s) utt kind         settled   open     headroom"]
    for r in rows:
        out.append(f"{r['t']:>4} {r['utterance']:>3} {r['kind']:<12} {r['settled']:>8} "
                   f"{r['open']:>8} {r['headroom']:>8}")  # fmt: skip
    return "\n".join(out)


def test_one_dollar_does_not_fit_the_l1_scope_and_the_ceiling_stops_it_safely():
    rows, refusals, final, _ = simulate("1.00")
    assert refusals, "a $1.00 cap would have to fit the full scope"
    assert final["committed_usd"] <= Decimal("1.00")  # never passed, even when refusing
    print(
        f"\n$1.00 cap: stopped at utterance {refusals[0][0] + 1} of {len(SCRIPT)} "
        f"({refusals[0][1]}: {refusals[0][2]}); charged {final['committed_usd']}\n" + table(rows)
    )


@pytest.mark.parametrize("cap", ["2.50"])
def test_the_recommended_cap_completes_the_full_scope_with_headroom(cap):
    rows, refusals, final, peak_open = simulate(cap)
    assert not refusals and len(rows) == len(SCRIPT)
    spent = final["committed_usd"]
    assert spent < Decimal(cap) - Decimal("0.50")  # room for one unknown-usage turn and more
    unknown_worst = spent + max(Decimal(0), pricing.reservation_amounts(
        eng.TURN_RESERVATION)[1] - min(r["settled"] for r in rows[:1]))  # fmt: skip
    voice = final["voice"]["settled_cap_relevant_usd"]
    print(
        f"\n${cap} cap: full scope; expected charge {spent} (voice {voice}); peak open "
        f"reservations {peak_open}; minimum headroom {min(r['headroom'] for r in rows)}; "
        f"one turn's usage unknown -> about {unknown_worst}\n" + table(rows)
    )


def test_the_simulation_prices_are_the_approved_prices():
    # P9-CP98-PRICES (16 Dec 2026) approved exactly the rates this simulation assumed
    assert vp.APPROVED.prices == PROPOSED.prices
    assert vp.APPROVED.version == vp.approved(date(2026, 12, 16)).PRICING_VERSION
    assert sum(k == INTERRUPTED for k in SCRIPT) == 10  # the agreed minimum of samples


def test_interruptions_spoken_as_their_own_utterances_still_fit(monkeypatch):
    # Gate L1 readiness: each interruption is an owner utterance and so a paid turn of its
    # own; 22 numbered prompts + 10 cut-ins = 32 turns over about 13 minutes
    cut = ("cut_in", 11_500, 8_400, 300, 300)
    script = []
    for k in SCRIPT:
        script.append(k)
        if k is INTERRUPTED:
            script.append(cut)
    monkeypatch.setitem(globals(), "SCRIPT", script)
    monkeypatch.setitem(globals(), "SESSION_S", 780)
    rows, refusals, final, peak_open = simulate("2.50")
    assert not refusals and len(rows) == 32
    assert final["committed_usd"] < Decimal("2.00")
    assert min(r["headroom"] for r in rows) > Decimal("0.50")
    print(f"\n32 turns: charged {final['committed_usd']}; peak open {peak_open}; minimum "
          f"headroom {min(r['headroom'] for r in rows)}")  # fmt: skip
