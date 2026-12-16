"""CP9.8 Gate L1 preparation on real PostgreSQL (P9-CP98-L1-PREP).

* Claim loss: when the server ends the claim's connection (the holder is not told), a
  newcomer gets the lock, but only after the fence, and by then the stale holder no longer
  holds authority; a holder that keeps confirming loses its claim on its next check.
* One evaluation session at a time: the launcher's session lock holds across connections.
* The programme position: cap-relevant amounts since the anchor plus open reservations at
  their full amount, read-only.
"""

from __future__ import annotations

import sys
import threading
import time
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

from diski9.lucy import exclusive as X
from diski9.lucy import live_session as L

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_cp98b_voice_ledger import (  # noqa: E402
    cfg,
    vres,
    vreserve,
    vsettle,
)
from tests.backend.test_backend_research_budget import owner  # noqa: E402, F401

OWNER = "00000000-0000-0000-0000-0000000000f7"


def kill(engine, conn):
    """The server ends the holder's connection (as when PostgreSQL detects it is gone)."""
    pid = conn.execute(text("SELECT pg_backend_pid()")).scalar()
    conn.commit()
    with engine.connect() as other:
        assert other.execute(text("SELECT pg_terminate_backend(:p)"), {"p": pid}).scalar()


def test_a_stale_holder_has_lost_authority_before_a_newcomer_gets_it(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    holder = X.claim_talk(locks, OWNER)
    assert holder is not None and holder.held()
    kill(engine, holder.handle[1])  # the lock is released; the holder has not noticed
    began = time.monotonic()
    newcomer = X.claim_talk(locks, OWNER, wait_s=2)
    assert newcomer is not None and newcomer.held()
    assert time.monotonic() - began >= X.FENCE_S
    assert not holder.held()  # its lease ran out during the fence
    assert not holder.alive() and holder.lost  # and its next check says so
    newcomer.release()


def test_a_holder_that_keeps_confirming_notices_the_loss_at_its_next_check(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    holder = X.claim_talk(locks, OWNER, fence_s=0)
    assert holder.alive() and not holder.superseded()
    kill(engine, holder.handle[1])
    assert holder.superseded() and not holder.held()


def test_a_newcomer_waits_while_the_holder_is_healthy(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    holder = X.claim_talk(locks, OWNER, fence_s=0)
    got = {}
    t = threading.Thread(target=lambda: got.setdefault(
        "c", X.claim_talk(locks, OWNER, wait_s=0.5, fence_s=0)))  # fmt: skip
    t.start()
    t.join()
    assert got["c"] is None and holder.held()  # nothing granted while it holds
    holder.release()


def test_one_evaluation_session_at_a_time(engine, pg_url, monkeypatch):
    from diski9.backend.db import BackendDatabaseSettings, make_app_engine

    monkeypatch.setattr(L, "_engine", lambda url: make_app_engine(
        BackendDatabaseSettings(environment="test"), url=url))  # fmt: skip
    first = L.session_lock(pg_url)
    assert first is not None
    assert L.session_lock(pg_url) is None  # a second start is refused
    L.release_lock(first)
    again = L.session_lock(pg_url)
    assert again is not None
    L.release_lock(again)


def test_the_programme_position_counts_settled_and_open_amounts(engine, owner):  # noqa: F811
    c = cfg()
    settled = vres(c, "stt")
    vid = vreserve(engine, owner, settled)
    vsettle(engine, owner, vid, settled, 0.5)
    still_open = vres(c, "tts")
    vreserve(engine, owner, still_open)
    with engine.connect() as conn:
        charged = conn.execute(text(
            "SELECT sum(cap_relevant_usd) FROM match_research.usage_ledger WHERE user_id = :u"),
            {"u": owner}).scalar()  # fmt: skip
        pos = L.programme_position(conn, owner)
    assert pos["programme_spent"] == L.PROGRAMME_BEFORE_ANCHOR_USD + charged
    assert pos["open_usd"] == still_open.reserved_usd and pos["running_research"] == 0
    figures, problems = L.programme_check(Decimal("2.50"), month_committed=Decimal("0"),
                                          **pos)  # fmt: skip
    assert Decimal(figures["programme_left_usd"]) == (
        L.PROGRAMME_MAX_USD - pos["programme_spent"] - pos["open_usd"]
    )
    assert problems == []
