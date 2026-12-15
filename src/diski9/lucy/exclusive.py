"""Owner-level exclusivity across rooms and worker processes (CP9.8 Stage B correction B1).

Two guarantees, without a migration:

* **One active Talk session per owner.** A room in Talk holds the owner's Talk claim for as
  long as audio may be processed. The newest request wins (design record D-7: "a new tab
  takes over and the old one is told"): a newcomer first takes the owner's *wanted* lock
  (only one newcomer at a time - simultaneous attempts cannot both proceed), then waits
  briefly for the holder to let go. The holder checks every second
  (:meth:`TalkClaim.superseded`) and, when someone wants Talk, stops listening, settles its
  voice reservations and releases the claim. A newcomer that is not given the claim in
  time is refused (nothing billable starts).
* **One conversation turn at a time per owner, across rooms.** Every Lucy turn in a worker
  holds the owner's turn lock; a turn from another room meanwhile is refused as ``busy``
  (the room's own lock already queues turns within one room).

Backends:

* **PostgreSQL** (the evaluation and production stores): session-level advisory locks
  (``pg_try_advisory_lock``) on a dedicated connection held for the claim's life. They are
  visible to every process using the database and need no privileges or tables. If the
  worker process dies or its connection drops, PostgreSQL releases the lock at once, so a
  failed worker never keeps the claim.
* **In-memory** (tests, the offline demonstration): a process-wide registry with the same
  protocol. It is exclusive across threads and rooms in one process only, which is all
  those environments have.

Keys are distinct from the budget lock's (``diski9.match_research.budget:<owner>``).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

TALK = "diski9.lucy.talk:"
WANTED = "diski9.lucy.talk-wanted:"
TURN = "diski9.lucy.turn:"
TAKEOVER_WAIT_S = 6.0  # the holder notices within about one tick (1 s) and settles
POLL_S = 0.1


# ------------------------------------------------------------------ backends
class _MemoryLocks:
    _mx = threading.Lock()
    _held: dict[str, object] = {}

    def try_lock(self, key: str):
        with self._mx:
            if key in self._held:
                return None
            token = object()
            self._held[key] = token
            return (key, token)

    def unlock(self, handle) -> None:
        key, token = handle
        with self._mx:
            if self._held.get(key) is token:
                del self._held[key]

    def alive(self, handle) -> bool:
        key, token = handle
        with self._mx:
            return self._held.get(key) is token

    def held_by_other(self, key: str, mine=None) -> bool:
        with self._mx:
            return key in self._held

    @classmethod
    def reset(cls) -> None:  # tests only
        with cls._mx:
            cls._held.clear()


class _PostgresLocks:
    """Session-level advisory locks; each handle owns one dedicated connection."""

    def __init__(self, engine):
        self.engine = engine

    def try_lock(self, key: str):
        from sqlalchemy import text

        conn = self.engine.connect()
        try:
            got = conn.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:k, 0))"),
                               {"k": key}).scalar()  # fmt: skip
            conn.commit()  # the lock is session-level: it outlives this transaction
        except Exception:
            conn.close()
            raise
        if not got:
            conn.close()
            return None
        return (key, conn)

    def unlock(self, handle) -> None:
        from sqlalchemy import text

        key, conn = handle
        try:
            conn.execute(text("SELECT pg_advisory_unlock(hashtextextended(:k, 0))"), {"k": key})
            conn.commit()
        except Exception:  # noqa: BLE001 - closing the connection releases it anyway
            pass
        finally:
            conn.close()

    def alive(self, handle) -> bool:
        from sqlalchemy import text

        key, conn = handle
        try:
            n = conn.execute(text(
                "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND granted AND "
                "pid = pg_backend_pid() AND ((classid::bigint << 32) | objid::bigint) = "
                "hashtextextended(:k, 0)"), {"k": key}).scalar()  # fmt: skip
            conn.commit()
            return bool(n)
        except Exception:  # noqa: BLE001 - a broken connection no longer holds anything
            return False

    def held_by_other(self, key: str, mine=None) -> bool:
        """Is ``key`` held by another session? (Probed on ``mine``'s connection.)"""
        from sqlalchemy import text

        conn = mine[1]
        try:
            got = conn.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:k, 0))"),
                               {"k": key}).scalar()  # fmt: skip
            if got:
                conn.execute(text("SELECT pg_advisory_unlock(hashtextextended(:k, 0))"),
                             {"k": key})  # fmt: skip
            conn.commit()
            return not got
        except Exception:  # noqa: BLE001 - cannot tell: treat as wanted (stop, fail closed)
            return True


def locks_for(repo):
    """The lock backend matching the research repository in use."""
    engine = getattr(repo, "engine", None)
    if engine is not None and getattr(engine.dialect, "name", "") == "postgresql":
        return _PostgresLocks(engine)
    return _MemoryLocks()


# ------------------------------------------------------------------ Talk claim
class TalkClaim:
    def __init__(self, locks, handle, owner: str):
        self.locks, self.handle, self.owner = locks, handle, owner
        self.released = False

    def alive(self) -> bool:
        return not self.released and self.locks.alive(self.handle)

    def superseded(self) -> bool:
        """Another session wants Talk for this owner (or this claim was lost)."""
        if not self.alive():
            return True
        return self.locks.held_by_other(WANTED + self.owner, self.handle)

    def release(self) -> None:
        if not self.released:
            self.released = True
            self.locks.unlock(self.handle)


def claim_talk(locks, owner: str, *, wait_s: float = TAKEOVER_WAIT_S,
               sleep: Callable[[float], None] = time.sleep,
               clock: Callable[[], float] = time.monotonic) -> TalkClaim | None:  # fmt: skip
    """Take the owner's Talk claim, asking a current holder to let go. ``None``: refused
    (another request is already taking over, or the holder did not let go in time)."""
    wanted = locks.try_lock(WANTED + owner)
    if wanted is None:
        return None  # a simultaneous request is already taking over
    try:
        deadline = clock() + wait_s
        while True:
            h = locks.try_lock(TALK + owner)
            if h is not None:
                return TalkClaim(locks, h, owner)
            if clock() >= deadline:
                return None
            sleep(POLL_S)
    finally:
        locks.unlock(wanted)


# ------------------------------------------------------------------ turn lock
class TurnBusy(Exception):
    pass


class owner_turn:  # noqa: N801 - used as a context manager
    """Hold the owner's turn lock for one turn (``TurnBusy`` when another room has it)."""

    def __init__(self, locks, owner: str, *, wait_s: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):  # fmt: skip
        self.locks, self.owner, self.wait_s = locks, owner, wait_s
        self.sleep, self.clock, self.handle = sleep, clock, None

    def __enter__(self):
        deadline = self.clock() + self.wait_s
        while True:
            self.handle = self.locks.try_lock(TURN + self.owner)
            if self.handle is not None:
                return self
            if self.clock() >= deadline:
                raise TurnBusy()
            self.sleep(POLL_S)

    def __exit__(self, *exc) -> None:
        if self.handle is not None:
            self.locks.unlock(self.handle)


__all__ = ["TAKEOVER_WAIT_S", "TalkClaim", "TurnBusy", "claim_talk", "locks_for", "owner_turn"]
