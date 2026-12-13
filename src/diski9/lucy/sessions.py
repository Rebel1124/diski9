"""Conversation sessions (CP9.6-D; weekly history CP9.6-F).

Without a history store (demonstration default before CP9.6-F, tests) the conversation
lives only in the session. With one (``lucy.history``; decision P9-CP96-WEEKLY, D-3a) each
match thread is loaded from the current research week's history when a session opens,
every new turn is persisted after the turn, and at the Monday 00:00 SAST boundary the
session's threads are dropped and reloaded (the new week starts empty).

A session belongs to one user and one assistant (one active session per user); it holds
one thread per match, so switching the match in context switches the thread and nothing
of one match's conversation reaches another. Earlier match threads can be resumed while
the session lives; sessions end after ``IDLE_TTL`` without use or when the process
restarts (with a history store, the week's threads are reloaded on the next session).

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
    seq: int | None = None  # the turn's sequence number in the weekly history, once saved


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
    week_start: datetime | None = None  # the research week the threads belong to
    # CP9.6 Stage 1 match-context binding: every accepted change of the match in context
    # bumps ``ctx_gen`` (so A -> B -> A is a new generation, not the old A again), and
    # ``ctx_seq`` is the browser's ordering of the request that made it (an older request
    # arriving late is ignored). Actions carry the (match, generation) they were drawn
    # for and are refused when it is no longer current.
    ctx_gen: int = 0
    ctx_seq: int = 0
    # CP9.6 Stage 3: confirmation cards offered under saved Lucy-side turns,
    # ``(fixture_id, seq) -> [signed token, ...]``. Held in memory only: an unconfirmed
    # card is never persisted and may expire on restart (owner decision D5).
    cards: dict = field(default_factory=dict)
    card_state: dict = field(default_factory=dict)  # nonce -> what became of the card
    # fixture_id -> the owner's own scenario (R4): in memory only, bound to the research
    # run and anchor and to the context generation it was made in
    owner_scenarios: dict = field(default_factory=dict)
    # (fixture_id, revision seq) -> what a revision Lucy proposed here changes (card words)
    revision_info: dict = field(default_factory=dict)
    view_choice: dict = field(default_factory=dict)  # fixture_id -> research | discussed | cN
    # CP9.7 Stage 2c: Your View proposal cards, ``(fixture_id, seq) -> card`` (in memory,
    # like the Stage 3 cards; nothing is saved until the owner applies one)
    your_view_cards: dict = field(default_factory=dict)

    def thread(self, fixture_id: int | None = None) -> Thread:
        key = self.active if fixture_id is None else fixture_id
        if key not in self.threads:
            self.threads[key] = Thread(key)
        return self.threads[key]

    def recent_matches(self) -> list[int]:
        """Matches discussed (this session, or this week with history), latest first."""
        live = [(t.turns[-1].at, k) for k, t in self.threads.items() if k is not None and t.turns]
        return [k for _, k in sorted(live, key=lambda x: x[0], reverse=True)]


def _turn(row: dict) -> Turn:
    return Turn(row["role"], row["body"], row["created_at"], tuple(row.get("checked") or ()),
                row.get("status") or "ok", row.get("seq"))  # fmt: skip


class SessionStore:
    """In-process sessions keyed by an unguessable id and bound to one user, optionally
    backed by the weekly history store."""

    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(UTC),
                 history=None):  # fmt: skip
        self._clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()
        self.history = history
        self._purged_week = None  # the research week this process last cleaned up

    @property
    def persistent(self) -> bool:
        return self.history is not None

    def _roll(self, s: Session, now: datetime) -> None:
        """Load this week's threads; at a new research week, start again from history."""
        if self.history is None:
            return
        from .history import week_start

        wk = week_start(now)
        if s.week_start == wk:
            return
        self._purge_once(wk)
        threads = {}
        for fid, rows in self.history.bind(s.user_id, s.assistant).load_week().items():
            t = Thread(fid)
            for r in rows:
                t.add(_turn(r))
            threads[fid] = t
        s.threads, s.week_start = threads, wk

    def _purge_once(self, wk) -> None:
        """Delete expired turns once per research week per process (the first session to
        enter a new week); the scheduled ``diski9 lucy-purge-conversations`` is the
        second trigger. Access to a previous week ends at the boundary regardless."""
        if self._purged_week == wk or not hasattr(self.history, "purge_expired"):
            return
        self._purged_week = wk
        try:
            self.history.purge_expired()
        except Exception:  # noqa: BLE001 - cleanup never blocks the conversation
            import logging

            logging.getLogger(__name__).warning("lucy: conversation cleanup failed",
                                                exc_info=True)  # fmt: skip

    def reload(self, s: Session) -> None:
        """Reload the week's threads from history (another process - the Lucy worker -
        wrote turns). No-op without a store."""
        if self.history is None:
            return
        with s.lock:
            s.week_start = None
            self._roll(s, self._clock())

    def persist(self, s: Session, fixture_id: int | None, turns) -> list[int]:
        """Store new turns of a match thread in this week's history (no-op without one).
        The saved turns carry their sequence numbers afterwards; returns them."""
        if self.history is None or fixture_id is None or not turns:
            return []
        turns = list(turns)
        seqs = self.history.bind(s.user_id, s.assistant).append(fixture_id, turns) or []
        if len(seqs) == len(turns):
            from dataclasses import replace

            thread = s.thread(fixture_id)
            for t, q in zip(turns, seqs, strict=True):
                for i, x in enumerate(thread.turns):
                    if x is t:
                        thread.turns[i] = replace(t, seq=q)
        return list(seqs)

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
                    self._roll(s, now)
                    return s
            s = Session(secrets.token_urlsafe(24), user_id, assistant, now, now)
            self._roll(s, now)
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
            self._roll(s, now)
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
