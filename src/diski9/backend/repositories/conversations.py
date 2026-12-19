"""PostgreSQL store for Lucy's weekly conversation history (CP9.6-F, ``app_0015``).

Same interface as ``diski9.lucy.history.InMemoryConversationStore``. Every transaction sets
``match_research.user_id``; row-level security then shows and accepts only this user's
turns of the **current** research week (database clock), so a previous week's turns are
unreadable from Monday 00:00 SAST even before cleanup. Statements: SELECT and INSERT on
``conversation_turns`` only, plus the narrow ``purge_expired_conversations()`` (deletes
expired conversation turns, nothing else).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from ..db.engine import transaction

INFO_MARK = "notice:informational"  # diski9.lucy.history.INFO_MARK (WP-C; not imported here)

WEB_ROLE = "diski9_app"


class PostgresConversationStore:
    def __init__(self, engine: Engine, *, db_role: str | None = None):
        if db_role is not None and db_role != WEB_ROLE:
            raise ValueError(f"conversation turns are written by {WEB_ROLE} only")
        self.engine, self.db_role = engine, db_role

    def bind(self, user_id, assistant: str = "lucy") -> _Bound:
        return _Bound(self, str(UUID(str(user_id))), assistant)

    @contextmanager
    def _tx(self, user_id: str | None) -> Iterator[Connection]:
        with transaction(self.engine) as conn:
            if self.db_role:
                conn.execute(text(f'SET LOCAL ROLE "{self.db_role}"'))
            if user_id:
                conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"),
                             {"u": user_id})  # fmt: skip
            yield conn

    def purge_expired(self) -> int:
        with self._tx(None) as conn:
            return int(conn.execute(text(
                "SELECT match_research.purge_expired_conversations()")).scalar())  # fmt: skip


class _Bound:
    def __init__(self, store: PostgresConversationStore, user_id: str, assistant: str):
        self.store, self.user_id, self.assistant = store, user_id, assistant

    def _lock(self, conn: Connection, fixture_id: int) -> None:
        # one writer per user and match at a time (sequence numbers stay contiguous); the
        # same lock serialises Stage 3 confirmations with conversation writes (``guard``)
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
                     {"k": f"lucy-conv:{self.user_id}:{int(fixture_id)}"})  # fmt: skip

    def _latest(self, conn: Connection, fixture_id: int) -> int | None:
        return conn.execute(text(
            "SELECT max(seq) FROM match_research.conversation_turns WHERE user_id = :u "
            "AND assistant = :a AND fixture_id = :f AND (role = 'lucy' OR (role = 'notice' "
            "AND NOT COALESCE(checked, '[]'::jsonb) @> CAST(:info AS jsonb))) "
            "AND week_start = match_research.current_research_week_start()"),
            {"u": self.user_id, "a": self.assistant, "f": int(fixture_id),
             "info": json.dumps([INFO_MARK])}).scalar()  # fmt: skip

    def append(self, fixture_id: int, turns) -> list[int]:
        with self.store._tx(self.user_id) as conn:
            self._lock(conn, fixture_id)
            return self._insert(conn, fixture_id, turns)

    def append_once(self, fixture_id: int, turns, mark: str) -> list[int] | None:
        """S6-R: append an exchange unless this week's thread already holds an owner turn
        carrying ``mark`` (its lookup id); ``None`` when it does. When that owner turn is
        the thread's last turn (its reply was never saved), only the rest is appended.
        The check and the write run under the thread's writer lock in one transaction."""
        with self.store._tx(self.user_id) as conn:
            self._lock(conn, fixture_id)
            seen = conn.execute(text(
                "SELECT seq, seq = (SELECT max(seq) FROM match_research.conversation_turns "
                "WHERE user_id = :u AND assistant = :a AND fixture_id = :f "
                "AND week_start = match_research.current_research_week_start()) AS last "
                "FROM match_research.conversation_turns WHERE user_id = :u "
                "AND assistant = :a AND fixture_id = :f AND role = 'owner' "
                "AND week_start = match_research.current_research_week_start() "
                "AND checked @> CAST(:m AS jsonb) ORDER BY seq LIMIT 1"),
                {"u": self.user_id, "a": self.assistant, "f": int(fixture_id),
                 "m": json.dumps([mark])}).first()  # fmt: skip
            if seen is None:
                return self._insert(conn, fixture_id, turns)
            if seen.last:  # partly saved (its owner turn only): the rest completes it
                return self._insert(conn, fixture_id, list(turns)[1:])
            return None

    def claim_once(self, fixture_id: int, turn, mark: str) -> int | None:
        """CP9.8 Stage D: append ``turn`` unless this week's thread already holds any turn
        carrying ``mark`` (a single-use action's identity); ``None`` when it does. The check
        and the write run under the thread's writer lock in one transaction, so concurrent
        or repeated confirmations (other tabs, processes, a restart) claim it once."""
        with self.store._tx(self.user_id) as conn:
            self._lock(conn, fixture_id)
            seen = conn.execute(text(
                "SELECT 1 FROM match_research.conversation_turns WHERE user_id = :u "
                "AND assistant = :a AND fixture_id = :f "
                "AND week_start = match_research.current_research_week_start() "
                "AND checked @> CAST(:m AS jsonb) LIMIT 1"),
                {"u": self.user_id, "a": self.assistant, "f": int(fixture_id),
                 "m": json.dumps([mark])}).first()  # fmt: skip
            if seen is not None:
                return None
            return self._insert(conn, fixture_id, [turn])[0]

    def claimed(self, fixture_id: int, mark: str) -> list | None:
        """The marks of the turn that claimed ``mark`` this week (None: unclaimed)."""
        with self.store._tx(self.user_id) as conn:
            row = conn.execute(text(
                "SELECT checked FROM match_research.conversation_turns WHERE user_id = :u "
                "AND assistant = :a AND fixture_id = :f "
                "AND week_start = match_research.current_research_week_start() "
                "AND checked @> CAST(:m AS jsonb) ORDER BY seq LIMIT 1"),
                {"u": self.user_id, "a": self.assistant, "f": int(fixture_id),
                 "m": json.dumps([mark])}).first()  # fmt: skip
            return list(row.checked or []) if row is not None else None

    def _insert(self, conn: Connection, fixture_id: int, turns) -> list[int]:
        out: list[int] = []
        seq = conn.execute(text(
            "SELECT coalesce(max(seq), 0) FROM match_research.conversation_turns "
            "WHERE user_id = :u AND assistant = :a AND fixture_id = :f "
            "AND week_start = match_research.current_research_week_start()"),
            {"u": self.user_id, "a": self.assistant, "f": int(fixture_id)},
        ).scalar()  # fmt: skip
        for t in turns:
            seq += 1
            out.append(seq)
            conn.execute(text(
                "INSERT INTO match_research.conversation_turns "
                "(user_id, assistant, fixture_id, seq, role, body, checked, status) "
                "VALUES (:u, :a, :f, :s, :r, :b, CAST(:c AS jsonb), :st)"),
                {"u": self.user_id, "a": self.assistant, "f": int(fixture_id), "s": seq,
                 "r": t.role, "b": t.text[:8000], "c": json.dumps(list(t.checked)),
                 "st": None if t.status == "ok" else t.status})  # fmt: skip
        return out

    def latest_reply_seq(self, fixture_id: int) -> int | None:
        with self.store._tx(self.user_id) as conn:
            return self._latest(conn, fixture_id)

    @contextmanager
    def guard(self, fixture_id: int, reply_seq: int) -> Iterator[None]:
        """Hold this match thread's writer lock (the advisory lock every ``append`` takes)
        for the body, after checking that ``reply_seq`` is still the newest Lucy-side turn.
        The lock is a transaction lock: it is released when the body has finished (its own
        writes, in other transactions, are committed by then), so no conversation write can
        land between the check and the confirmed action. Raises ``StaleReply``."""
        from diski9.lucy.history import StaleReply

        with self.store._tx(self.user_id) as conn:
            self._lock(conn, fixture_id)
            if (self._latest(conn, fixture_id) or 0) != reply_seq:  # 0: no reply yet
                raise StaleReply("a newer reply exists")
            yield

    @contextmanager
    def hold(self, fixture_id: int) -> Iterator[None]:
        """K6 readiness (C4): this match thread's writer lock (the advisory lock every
        ``append`` takes) for the body, without the newest-reply check - for a confirmation
        bound to state (Your View). A correction notice lands before it or after it."""
        with self.store._tx(self.user_id) as conn:
            self._lock(conn, fixture_id)
            yield

    def load_week(self) -> dict[int, list[dict]]:
        out: dict[int, list[dict]] = {}
        with self.store._tx(self.user_id) as conn:
            rows = conn.execute(text(
                "SELECT fixture_id, seq, role, body, checked, status, created_at, week_start "
                "FROM match_research.conversation_turns WHERE user_id = :u AND assistant = :a "
                "AND week_start = match_research.current_research_week_start() "
                "ORDER BY fixture_id, seq"), {"u": self.user_id, "a": self.assistant})  # fmt: skip
            for r in rows.mappings():
                out.setdefault(int(r["fixture_id"]), []).append(dict(r))
        return out


__all__ = ["PostgresConversationStore"]
