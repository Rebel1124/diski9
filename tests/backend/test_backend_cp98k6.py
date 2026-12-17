"""CP9.8 K6 on real PostgreSQL (P9-CP98-K6): the revised evaluation configuration.

* The synthesis rows of an evaluation session are read back exactly (open in full, settled
  at what was reported), only from the session's start: a new Talk room continues the count.
* The programme is read from the ledger since its anchor across a month boundary: January
  does not replenish it.
* Concurrent reservations at the session's boundary never pass month-to-date + allowance.
* Everything here only reads the ledger: no historical row changes.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

from diski9.lucy import live_session as L
from diski9.lucy import voice_budget as VB
from diski9.match_research import budget

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_cp98b_voice_ledger import P, cfg, vres  # noqa: E402
from tests.backend.test_backend_research_budget import (  # noqa: E402
    in_threads,
    ledger,
    now,
    owner,  # noqa: F401 - fixture
    repo,
)


def reserve(engine, user, r, vid):
    repo(engine, user).reserve_voice(vid, r, user_id=user, assistant="lucy")
    return vid


def settle(engine, user, vid, r, used, at):
    units = {"cartesia_characters": used} if used else None
    st = budget.settle(P, r.reserved_usd, r.estimated_usd, operation="tts", sent=bool(used),
                       usage=units, provider=r.provider, model=r.model, lookup_id=vid,
                       charge_model=budget.USAGE_V2)  # fmt: skip
    assert repo(engine, user).settle_voice(vid, st, user_id=user, assistant="lucy", at=at)


def test_a_new_talk_room_reads_the_sessions_synthesis_from_the_ledger(engine, owner):  # noqa: F811
    c = cfg(monthly_ceiling_usd=Decimal("30"), max_open_voice_reservations=10)
    start = now()
    before = vres(c, "tts", at=start - timedelta(hours=1))  # an earlier session
    reserve(engine, owner, before, "voice-tts-before")
    settle(engine, owner, "voice-tts-before", before, 1_200, start - timedelta(minutes=50))
    a = vres(c, "tts", at=start + timedelta(seconds=5))
    reserve(engine, owner, a, "voice-tts-a")
    settle(engine, owner, "voice-tts-a", a, 700, start + timedelta(seconds=30))
    b = vres(c, "tts", at=start + timedelta(seconds=40))
    reserve(engine, owner, b, "voice-tts-b")  # still open: counted in full (1,200)
    rows = repo(engine, owner).tts_rows_since(start, user_id=owner)
    assert {r["units"]["lookup_id"] for r in rows} == {"voice-tts-a", "voice-tts-b"}
    assert VB.session_tts_used(repo(engine, owner), owner, start.isoformat()) == 700 + 1_200
    snapshot = ledger(engine, owner)
    repo(engine, owner).tts_rows_since(start, user_id=owner)
    assert ledger(engine, owner) == snapshot  # read only


def test_january_never_replenishes_the_programme(engine, owner):  # noqa: F811
    """Ledger amounts on both sides of a month boundary all count towards the programme;
    the month-to-date restarts, the programme does not."""
    c = cfg(monthly_ceiling_usd=Decimal("30"))
    dec = datetime(2026, 12, 31, 12, tzinfo=UTC)
    jan = datetime(2027, 1, 2, 12, tzinfo=UTC)
    for i, at in enumerate((dec, jan)):
        r = vres(c, "tts", at=at)
        reserve(engine, owner, r, f"voice-tts-m{i}")
        settle(engine, owner, f"voice-tts-m{i}", r, 1_200, at + timedelta(seconds=5))
    with engine.connect() as conn:
        charged = conn.execute(text(
            "SELECT sum(cap_relevant_usd) FROM match_research.usage_ledger WHERE user_id = :u"),
            {"u": owner}).scalar()  # fmt: skip
        pos = L.programme_position(conn, owner)
    assert charged > 0
    assert pos["programme_spent"] == L.PROGRAMME_BEFORE_ANCHOR_USD + charged  # both months
    jan_month = repo(engine, owner).usage_summary(jan + timedelta(hours=1), c, user_id=owner)
    assert Decimal(str(jan_month["committed_usd"])) < charged  # the month restarted


def test_concurrent_reservations_never_pass_the_session_boundary(engine, owner):  # noqa: F811
    """Ten simultaneous synthesis reservations against month-to-date + a small allowance:
    exactly as many as fit are admitted; the committed total never passes the boundary."""
    one = vres(cfg(), "tts").reserved_usd
    allowance = one * 3 + Decimal("0.000001")  # room for exactly three
    ceiling = L.session_ceiling(Decimal("0"), allowance)
    c = cfg(monthly_ceiling_usd=budget.require_authorised_ceiling(str(ceiling)),
            max_open_voice_reservations=20)  # fmt: skip

    def go(i):
        return reserve(engine, owner, vres(c, "tts"), f"voice-tts-c{i}")

    results = in_threads(10, go)
    admitted = [r for r in results if r[0] == "ok"]
    assert len(admitted) == 3
    summary = repo(engine, owner).usage_summary(now(), c, user_id=owner)
    assert Decimal(str(summary["committed_usd"])) <= ceiling


def test_k6_reads_never_change_historical_rows(engine, owner):  # noqa: F811
    c = cfg(monthly_ceiling_usd=Decimal("30"))
    r = vres(c, "tts", at=now() - timedelta(days=2))
    reserve(engine, owner, r, "voice-tts-h")
    settle(engine, owner, "voice-tts-h", r, 900, now() - timedelta(days=2))
    snapshot = ledger(engine, owner)
    with engine.connect() as conn:
        L.programme_position(conn, owner)
    VB.session_tts_used(repo(engine, owner), owner, (now() - timedelta(days=3)).isoformat())
    repo(engine, owner).usage_summary(now(), c, user_id=owner)
    assert ledger(engine, owner) == snapshot
