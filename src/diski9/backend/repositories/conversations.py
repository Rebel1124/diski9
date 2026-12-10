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

    def append(self, fixture_id: int, turns) -> None:
        with self.store._tx(self.user_id) as conn:
            # one writer per user and match at a time (sequence numbers stay contiguous)
            conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
                         {"k": f"lucy-conv:{self.user_id}:{int(fixture_id)}"})  # fmt: skip
            seq = conn.execute(text(
                "SELECT coalesce(max(seq), 0) FROM match_research.conversation_turns "
                "WHERE user_id = :u AND assistant = :a AND fixture_id = :f "
                "AND week_start = match_research.current_research_week_start()"),
                {"u": self.user_id, "a": self.assistant, "f": int(fixture_id)},
            ).scalar()  # fmt: skip
            for t in turns:
                seq += 1
                conn.execute(text(
                    "INSERT INTO match_research.conversation_turns "
                    "(user_id, assistant, fixture_id, seq, role, body, checked, status) "
                    "VALUES (:u, :a, :f, :s, :r, :b, CAST(:c AS jsonb), :st)"),
                    {"u": self.user_id, "a": self.assistant, "f": int(fixture_id), "s": seq,
                     "r": t.role, "b": t.text[:8000], "c": json.dumps(list(t.checked)),
                     "st": None if t.status == "ok" else t.status})  # fmt: skip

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
