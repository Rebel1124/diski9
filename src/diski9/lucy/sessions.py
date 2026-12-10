"""Conversation sessions (CP9.6-D).

Design record D-3: nothing of the conversation is stored in a database - it lives only in
the session. A session belongs to one user and one assistant (one active session per
user); it holds one thread per match, so switching the match in context switches the
thread and nothing of one match's conversation reaches another. Earlier match threads
can be resumed while the session lives (a week's multi-match session); sessions end after
``IDLE_TTL`` without use or when the process restarts.

Turns are transcript-shaped (role, text, time), the same shape a voice transcript will
have at CP9.8.
"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

IDLE_TTL = timedelta(hours=12)
MAX_TURNS_PER_THREAD = 80  # the thread shown to the owner
HISTORY_TURNS = 12  # the window sent to the model
HISTORY_CHARS = 12_000
MAX_MESSAGE_CHARS = 2_000


@dataclass(frozen=True)
class Turn:
    role: str  # owner | lucy | notice
    text: str
    at: datetime
    checked: tuple[str, ...] = ()  # tools consulted for a Lucy reply
    status: str = "ok"  # ok | refused | failed (for Lucy turns and notices)


@dataclass
class Thread:
    fixture_id: int | None
    turns: list[Turn] = field(default_factory=list)

    def add(self, turn: Turn) -> None:
        self.turns.append(turn)
        del self.turns[:-MAX_TURNS_PER_THREAD]

    def history(self) -> list[Turn]:
        """The model's window: the most recent owner/Lucy exchanges within the limits."""
        out, size = [], 0
        for t in reversed(
            [t for t in self.turns if t.role in ("owner", "lucy") and t.status == "ok"]
        ):
            size += len(t.text)
            if len(out) >= HISTORY_TURNS or size > HISTORY_CHARS:
                break
            out.append(t)
        return list(reversed(out))


@dataclass
class Session:
    session_id: str
    user_id: str
    assistant: str
    created: datetime
    last_used: datetime
    threads: dict = field(default_factory=dict)  # fixture_id (or None) -> Thread
    active: int | None = None  # the match in context
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def thread(self, fixture_id: int | None = None) -> Thread:
        key = self.active if fixture_id is None else fixture_id
        if key not in self.threads:
            self.threads[key] = Thread(key)
        return self.threads[key]

    def recent_matches(self) -> list[int]:
        return [k for k, t in self.threads.items() if k is not None and t.turns]


class SessionStore:
    """In-process sessions keyed by an unguessable id and bound to one user."""

    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def _expire(self, now: datetime) -> None:
        for sid in [s for s, v in self._sessions.items() if now - v.last_used > IDLE_TTL]:
            del self._sessions[sid]

    def open(self, user_id: str, assistant: str) -> Session:
        """The user's active session for this assistant, or a new one (one per user)."""
        now = self._clock()
        with self._lock:
            self._expire(now)
            for s in self._sessions.values():
                if s.user_id == user_id and s.assistant == assistant:
                    s.last_used = now
                    return s
            s = Session(secrets.token_urlsafe(24), user_id, assistant, now, now)
            self._sessions[s.session_id] = s
            return s

    def get(self, session_id: str | None, user_id: str) -> Session | None:
        """The session, only for the user it belongs to."""
        now = self._clock()
        with self._lock:
            self._expire(now)
            s = self._sessions.get(session_id or "")
            if s is None or s.user_id != user_id:
                return None
            s.last_used = now
            return s

    def end(self, session_id: str, user_id: str) -> None:
        with self._lock:
            s = self._sessions.get(session_id)
            if s is not None and s.user_id == user_id:
                del self._sessions[session_id]


__all__ = [
    "HISTORY_CHARS",
    "HISTORY_TURNS",
    "IDLE_TTL",
    "MAX_MESSAGE_CHARS",
    "Session",
    "SessionStore",
    "Thread",
    "Turn",
]
