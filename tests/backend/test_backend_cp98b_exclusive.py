"""CP9.8 Stage B correction B1 on real PostgreSQL: the Talk claim and the turn lock are
session-level advisory locks, so they hold across separate connections (as across worker
processes), take over newest-wins, refuse simultaneous newcomers, and are released at once
when a holder's connection dies (a crashed worker)."""

from __future__ import annotations

import threading
import time

import pytest

from diski9.lucy import exclusive as X

OWNER = "00000000-0000-0000-0000-0000000000f1"


def test_the_claim_is_exclusive_across_connections_and_newest_wins(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    assert isinstance(locks, X._PostgresLocks)
    first = X.claim_talk(locks, OWNER)
    assert first is not None and first.alive() and not first.superseded()
    assert X.claim_talk(locks, OWNER, wait_s=0.2) is None  # the holder did not let go
    got = {}
    t = threading.Thread(target=lambda: got.setdefault("c", X.claim_talk(locks, OWNER,
                                                                         wait_s=5)))  # fmt: skip
    t.start()
    for _ in range(200):
        if first.superseded():
            break
        time.sleep(0.02)
    assert first.superseded()
    first.release()
    t.join()
    assert got["c"] is not None and got["c"].alive() and not first.alive()
    got["c"].release()


def test_a_crashed_holder_releases_the_claim_immediately(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    holder = X.claim_talk(locks, OWNER)
    holder.handle[1].invalidate()  # the worker's connection dies without unlocking
    assert not holder.alive() and holder.superseded()
    again = X.claim_talk(locks, OWNER, wait_s=1)
    assert again is not None and again.alive()
    again.release()


def test_the_turn_lock_holds_across_connections(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    with X.owner_turn(locks, OWNER):
        with pytest.raises(X.TurnBusy):
            X.owner_turn(locks, OWNER, wait_s=0.1).__enter__()
    with X.owner_turn(locks, OWNER):
        pass


def test_simultaneous_newcomers_never_create_two_claims(engine):
    locks = X.locks_for(type("R", (), {"engine": engine})())
    out = []
    go = threading.Barrier(5)

    def newcomer():
        go.wait()
        out.append(X.claim_talk(locks, OWNER, wait_s=1))

    ts = [threading.Thread(target=newcomer) for _ in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    held = [c for c in out if c is not None]
    assert len(held) == 1  # nobody held it: exactly one newcomer obtained it
    held[0].release()
