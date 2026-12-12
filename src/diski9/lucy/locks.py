"""The in-flight guard for Lucy's paid assessments (CP9.6 Stage 3, plan §4A G2).

At most one paid assessment attempt per argument may be in flight at a time. The guard is
a non-blocking named lock held for the whole attempt (reservation, call, settlement and
the appended assessment):

* :class:`LocalLocks` - one process (offline demonstration and tests);
* :class:`PgLocks` - PostgreSQL **session** advisory locks on a dedicated connection, so
  the guard holds across web processes and is released if a process dies (its
  connection closes).

This is separate from single-use confirmation: a confirmation can reserve at most once
for ever (the ledger identifier derived from its nonce), whereas this guard stops two
different confirmations (for example a retry racing the original) from paying at once.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, text


class LocalLocks:
    def __init__(self):
        self._held: set[str] = set()
        self._lock = threading.Lock()

    @contextmanager
    def hold(self, key: str) -> Iterator[bool]:
        with self._lock:
            got = key not in self._held
            if got:
                self._held.add(key)
        try:
            yield got
        finally:
            if got:
                with self._lock:
                    self._held.discard(key)


class PgLocks:
    def __init__(self, engine: Engine):
        self.engine = engine

    @contextmanager
    def hold(self, key: str) -> Iterator[bool]:
        conn = self.engine.connect()
        try:
            got = bool(conn.execute(text("SELECT pg_try_advisory_lock(hashtext(:k))"),
                                    {"k": key}).scalar())  # fmt: skip
            conn.commit()
            try:
                yield got
            finally:
                if got:
                    conn.execute(text("SELECT pg_advisory_unlock(hashtext(:k))"), {"k": key})
                    conn.commit()
        finally:
            conn.close()


__all__ = ["LocalLocks", "PgLocks"]
