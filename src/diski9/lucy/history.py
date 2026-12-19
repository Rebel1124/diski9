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
from contextlib import contextmanager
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


class StaleReply(RuntimeError):
    """A confirmation's originating reply is no longer the newest in its match thread."""


REPLY_ROLES = ("lucy", "notice")
# CP9.8 WP-C: an explicitly informational notice - one that only describes how a reply was
# delivered (interrupted, not spoken, delivery unknown) or that a spoken fragment was
# merged into the owner's combined question. It is marked when written, never inferred
# from its wording. It does not count as a newer Lucy-side turn, so on its own it never
# makes a confirmation card stale; every other notice (refusals, failures, corrections and
# withdrawals, recorded reassessment requests, unmarked notices) still does, as does every
# newer reply. The same rule is used by the card's display and by the confirmation guard.
INFO_MARK = "notice:informational"


def counts_as_reply(row) -> bool:
    """A newer row of this kind makes an older confirmation card stale."""
    if row["role"] == "lucy":
        return True
    if row["role"] != "notice":
        return False
    return INFO_MARK not in (row.get("checked") or ())


def _latest(rows) -> int | None:
    return max((r["seq"] for r in rows if counts_as_reply(r)), default=None)


class InMemoryConversationStore:
    """Offline mirror of ``app_0015`` (shared rows; ``bind`` returns a per-user view)."""

    def __init__(self, clock: Callable[[], datetime]):
        self.clock = clock
        self._rows: list[dict] = []
        self._lock = threading.RLock()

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

    def _mine(self, fixture_id: int, wk) -> list[dict]:
        return [r for r in self.store._rows if r["user_id"] == self.user_id
                and r["assistant"] == self.assistant and r["fixture_id"] == int(fixture_id)
                and r["week_start"] == wk]  # fmt: skip

    def append(self, fixture_id: int, turns) -> list[int]:
        """Append turns to this week's thread for ``fixture_id`` (the week is decided at
        write time, as the database does). Returns the sequence numbers assigned."""
        s = self.store
        now = s.clock()
        wk = week_start(now)
        out: list[int] = []
        with s._lock:
            seq = max((r["seq"] for r in self._mine(fixture_id, wk)), default=0)
            for t in turns:
                seq += 1
                out.append(seq)
                s._rows.append({
                    "user_id": self.user_id, "assistant": self.assistant,
                    "fixture_id": int(fixture_id), "week_start": wk, "seq": seq,
                    "role": t.role, "body": t.text, "checked": list(t.checked),
                    "status": None if t.status == "ok" else t.status, "created_at": now,
                })  # fmt: skip
        return out

    def append_once(self, fixture_id: int, turns, mark: str) -> list[int] | None:
        """S6-R: append an exchange unless this week's thread already holds an owner turn
        carrying ``mark`` (its lookup id); ``None`` when it does. When that owner turn is
        the thread's last turn (its reply was never saved), only the rest is appended.
        Check and write hold the same writer lock, so a repeated delivery never saves an
        exchange twice."""
        with self.store._lock:
            rows = self._mine(fixture_id, week_start(self.store.clock()))
            owner = next((r for r in rows if r["role"] == "owner"
                          and mark in (r["checked"] or ())), None)  # fmt: skip
            if owner is None:
                return self.append(fixture_id, turns)
            # a partly saved exchange (its owner turn only, nothing after it) is completed
            if max(r["seq"] for r in rows) == owner["seq"]:
                return self.append(fixture_id, list(turns)[1:])
            return None

    def claim_once(self, fixture_id: int, turn, mark: str) -> int | None:
        """CP9.8 Stage D: append ``turn`` unless this week's thread already holds any turn
        carrying ``mark`` (a single-use action's identity); ``None`` when it does. Check
        and write hold the same writer lock, so the action is claimed at most once - across
        processes, tabs, restarts and replays (the database is the record)."""
        with self.store._lock:
            rows = self._mine(fixture_id, week_start(self.store.clock()))
            if any(mark in (r["checked"] or ()) for r in rows):
                return None
            return self.append(fixture_id, [turn])[0]

    def claimed(self, fixture_id: int, mark: str) -> list | None:
        """The marks of the turn that claimed ``mark`` this week (None: unclaimed)."""
        with self.store._lock:
            rows = self._mine(fixture_id, week_start(self.store.clock()))
            row = next((r for r in rows if mark in (r["checked"] or ())), None)
            return list(row["checked"] or ()) if row is not None else None

    def latest_reply_seq(self, fixture_id: int) -> int | None:
        """The newest Lucy-side turn (a reply or a notice) of this week's thread."""
        with self.store._lock:
            return _latest(self._mine(fixture_id, week_start(self.store.clock())))

    @contextmanager
    def guard(self, fixture_id: int, reply_seq: int):
        """Hold the thread's writer lock (the one ``append`` takes) while a confirmation
        runs, after checking that ``reply_seq`` is still the newest Lucy-side turn. Raises
        :class:`StaleReply` otherwise. No conversation write can interleave."""
        with self.store._lock:
            if (_latest(self._mine(fixture_id, week_start(self.store.clock()))) or 0) != reply_seq:
                raise StaleReply("a newer reply exists")
            yield

    @contextmanager
    def hold(self, fixture_id: int):
        """K6 readiness (C4): this thread's writer lock (the one ``append`` takes) without
        the newest-reply check, for a confirmation that is bound to state (Your View): a
        correction notice is recorded either before it (and refuses it) or after it."""
        with self.store._lock:
            yield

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


__all__ = [
    "INFO_MARK",
    "REPLY_ROLES",
    "counts_as_reply",
    "InMemoryConversationStore",
    "StaleReply",
    "week_start",
]
