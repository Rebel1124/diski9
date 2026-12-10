"""Weekly conversation history (CP9.6-F; decision P9-CP96-WEEKLY, design record D-3a).

Lucy's **text** conversation, one thread per match, kept for the current research week
only: Monday 00:00 SAST to the following Monday 00:00 SAST, the application's existing
definition (``app.challenge.home.research_week``). From the boundary a previous week's
turns are no longer readable (even before cleanup) and the cleanup deletes only expired
conversation turns. Nothing else is touched: research, revisions, judgement threads and
recorded agreements, ledgers, Your View, selections and portfolios keep their own
retention. No audio, ever. Owner Lucy only.

Stores (same interface):

* :class:`InMemoryConversationStore` - the offline mirror (demonstration, tests, SQLite);
* ``backend.repositories.conversations.PostgresConversationStore`` - production
  (``match_research.conversation_turns``, migration ``app_0015``: insert-only, row-level
  security by user and current week, database clock).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

SAST = ZoneInfo("Africa/Johannesburg")  # no daylight saving time


def week_start(now: datetime) -> datetime:
    """Monday 00:00 SAST of ``now``'s research week: the same rule as
    ``app.challenge.home.research_week`` (tested equal) and the database's
    ``match_research.research_week_start``; the Lucy package does not import the
    Challenge package."""
    loc = now.astimezone(SAST)
    return datetime.combine(loc.date() - timedelta(days=loc.weekday()), time(0), SAST)


class InMemoryConversationStore:
    """Offline mirror of ``app_0015`` (shared rows; ``bind`` returns a per-user view)."""

    def __init__(self, clock: Callable[[], datetime]):
        self.clock = clock
        self._rows: list[dict] = []
        self._lock = threading.Lock()

    def bind(self, user_id: str, assistant: str = "lucy") -> _Bound:
        return _Bound(self, str(user_id), assistant)

    def purge_expired(self) -> int:
        """Delete conversation turns of previous weeks (nothing else exists here)."""
        current = week_start(self.clock())
        with self._lock:
            before = len(self._rows)
            self._rows = [r for r in self._rows if r["week_start"] >= current]
            return before - len(self._rows)


class _Bound:
    def __init__(self, store: InMemoryConversationStore, user_id: str, assistant: str):
        self.store, self.user_id, self.assistant = store, user_id, assistant

    def append(self, fixture_id: int, turns) -> None:
        """Append turns to this week's thread for ``fixture_id`` (the week is decided at
        write time, as the database does)."""
        s = self.store
        now = s.clock()
        wk = week_start(now)
        with s._lock:
            seq = max((r["seq"] for r in s._rows if r["user_id"] == self.user_id
                       and r["assistant"] == self.assistant and r["fixture_id"] == fixture_id
                       and r["week_start"] == wk), default=0)  # fmt: skip
            for t in turns:
                seq += 1
                s._rows.append({
                    "user_id": self.user_id, "assistant": self.assistant,
                    "fixture_id": int(fixture_id), "week_start": wk, "seq": seq,
                    "role": t.role, "body": t.text, "checked": list(t.checked),
                    "status": None if t.status == "ok" else t.status, "created_at": now,
                })  # fmt: skip

    def load_week(self) -> dict[int, list[dict]]:
        """This user's turns of the current week by fixture (previous weeks invisible)."""
        s = self.store
        wk = week_start(s.clock())
        out: dict[int, list[dict]] = {}
        with s._lock:
            for r in sorted(s._rows, key=lambda r: (r["fixture_id"], r["seq"])):
                if (r["user_id"], r["assistant"], r["week_start"]) == (
                    self.user_id, self.assistant, wk):  # fmt: skip
                    out.setdefault(r["fixture_id"], []).append(dict(r))
        return out


__all__ = ["InMemoryConversationStore", "week_start"]
