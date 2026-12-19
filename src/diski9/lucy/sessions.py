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
# Three separate limits (S6-R): none of them limits what is saved.
# * Saved history: every turn is written to the week's history (``lucy.history``;
#   ``app_0015``), kept for the current research week only and bounded there by the
#   application's daily allowance; there is no count limit on what is saved.
# * Working window: the most recent turns of a match thread held in memory and shown to
#   the owner (``MAX_TURNS_PER_THREAD``); older turns stay saved but are not loaded.
# * Model context: the most recent owner/Lucy exchanges sent to the model
#   (``HISTORY_TURNS`` / ``HISTORY_CHARS``, ``Thread.history``).
# New turns are identified by ``Thread.mark``/``Thread.since`` (a count of turns ever
# added), never by a position in the window: at a full window the position stays the
# same while the turns change (the S6 defect: exchanges silently not saved).
MAX_TURNS_PER_THREAD = 80  # the working window held in memory and shown to the owner
HISTORY_TURNS = 12  # the window sent to the model (Chat)
HISTORY_CHARS = 12_000
# CP9.8 K3 (R2-D2, owner-approved): a spoken conversation moves in shorter turns, so Talk
# sends a longer window of messages within a modest character bound
TALK_HISTORY_TURNS = 24
TALK_HISTORY_CHARS = 16_000
ARGUMENT_MARK = "diagnostic:argument:"  # a recorded attempt's notice mark (R-4C-4)
# CP9.8 WP-B (B2): an audit notice saying a spoken fragment was merged into the owner's
# combined question. The fragment's exchange (owner words, its generated reply or its
# "moved on" notice) stays in the stored history for audit, and is left out of the working
# conversation (the model's history, recall and the screen) wherever the history is read.
MERGED_MARK = "voice:merged"
MERGED_LOOKUP = "voice:merged_lookup:"
_LOOKUP = "lookup:"  # engine.LOOKUP_MARK (not imported: the engine imports this module)
MAX_UNSAVED = 10  # charged exchanges that could not be saved, held in memory per match
MAX_MESSAGE_CHARS = 2_000
# CP9.8 K4 closure (owner decision P9-CP98-GENERAL-PERSIST): the general conversation (no
# match in context) is saved in the week's history under this reserved match number. Real
# fixtures are positive provider ids; 0 is never a fixture, can never be the match in
# context (``resolve_context`` refuses it) and maps back to the in-memory key ``None``.
GENERAL_THREAD_ID = 0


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
    added: int = 0  # turns ever added to this thread (the window may have dropped some)
    # S6-R: the argument marks of notices ever added (``diagnostic:argument:<id>``, R-4C-4),
    # kept whatever the window drops, so a recorded rejection still guards a paid retry
    marks: set = field(default_factory=set)

    def add(self, turn: Turn) -> None:
        marks = tuple(c for c in (turn.checked or ()) if isinstance(c, str))
        if turn.role == "notice" and MERGED_MARK in marks:
            self.added += 1  # counted (``since``), never shown or sent to the model
            self._hide({m[len(MERGED_LOOKUP) :] for m in marks if m.startswith(MERGED_LOOKUP)})
            return
        self.turns.append(turn)
        self.added += 1
        if turn.role == "notice":
            self.marks.update(c for c in (turn.checked or ())
                              if isinstance(c, str) and c.startswith(ARGUMENT_MARK))  # fmt: skip
        del self.turns[:-MAX_TURNS_PER_THREAD]

    def _hide(self, lookups: set) -> None:
        """Leave a merged fragment's exchange out of the working thread: its owner turn
        (by lookup id) and the engine's own row right after it (the generated reply, or
        the failure notice of a superseded call). Other notices (heard marks, corrections,
        withdrawals) are never touched."""
        if not lookups:
            return
        out, drop_next = [], False
        for t in self.turns:
            marks = tuple(c for c in (t.checked or ()) if isinstance(c, str))
            if t.role == "owner":
                drop_next = any(m.startswith(_LOOKUP) and m[len(_LOOKUP):] in lookups
                                for m in marks)  # fmt: skip
                if drop_next:
                    continue
            elif drop_next:
                drop_next = False
                if t.role == "lucy" or (t.role == "notice" and not marks
                                        and t.status in ("failed", "refused")):  # fmt: skip
                    continue
            out.append(t)
        self.turns = out

    def mark(self) -> int:
        """A position in the thread's history of additions (``since`` reads from it)."""
        return self.added

    def since(self, mark: int) -> list[Turn]:
        """The turns added after ``mark``, oldest first, whatever the window dropped."""
        n = self.added - mark
        if n <= 0:
            return []
        if n > len(self.turns):
            raise RuntimeError("more turns were added than the working window holds")
        return list(self.turns[-n:])

    def history(self, turns: int = HISTORY_TURNS, chars: int = HISTORY_CHARS) -> list[Turn]:
        """The model's window: the most recent owner/Lucy exchanges within the limits."""
        out, size = [], 0
        for t in reversed(
            [t for t in self.turns if t.role in ("owner", "lucy") and t.status == "ok"]
        ):
            size += len(t.text)
            if len(out) >= turns or size > chars:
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
    view_choice: dict = field(default_factory=dict)  # fixture_id -> research | discussed | cN
    # CP9.7 Stage 2c: Your View proposal cards, ``(fixture_id, seq) -> card`` (in memory,
    # like the Stage 3 cards; nothing is saved until the owner applies one)
    your_view_cards: dict = field(default_factory=dict)
    # S6-R: charged exchanges whose saving failed, ``fixture_id -> {lookup_id: [Turn]}``.
    # Held in this process's memory only (never written elsewhere), shown to the owner
    # with a notice, cleared at the research-week boundary; never sent to the model.
    unsaved: dict = field(default_factory=dict)
    unsaved_week: datetime | None = None
    # CP9.8 Stage D: the LiveKit room of the newest Talk handoff issued to this owner (a
    # spoken confirmation is accepted only from it), and completion events of paid actions
    # for Talk's spoken announcements (in memory; the screen always holds the outcome)
    talk_room: str | None = None
    action_events: list = field(default_factory=list)
    action_seq: int = 0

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
            key = None if fid == GENERAL_THREAD_ID else fid  # the general conversation
            t = Thread(key)
            for r in rows:
                t.add(_turn(r))
            threads[key] = t
        if s.unsaved_week is not None and s.unsaved_week != wk:
            s.unsaved, s.unsaved_week = {}, None  # an earlier week's exchanges are gone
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
        if self.history is None or not turns:
            return []
        turns = list(turns)
        key = GENERAL_THREAD_ID if fixture_id is None else int(fixture_id)
        if key < 0 or (fixture_id is not None and key == GENERAL_THREAD_ID):
            raise ValueError("not a match number")  # only real fixtures, or the general thread
        seqs = self.history.bind(s.user_id, s.assistant).append(key, turns) or []
        if len(seqs) == len(turns):
            from dataclasses import replace

            thread = s.thread(fixture_id)
            for t, q in zip(turns, seqs, strict=True):
                for i, x in enumerate(thread.turns):
                    if x is t:
                        thread.turns[i] = replace(t, seq=q)
        return list(seqs)

    def hold_unsaved(self, s: Session, fixture_id: int, lookup_id: str, turns) -> bool:
        """Keep a charged exchange that could not be saved in this process's memory so the
        owner still sees it (S6-R). Idempotent by lookup; at most ``MAX_UNSAVED`` per
        match (the oldest goes first). Returns False when it was already held."""
        from .history import week_start

        with s.lock:
            held = s.unsaved.setdefault(int(fixture_id), {})
            if lookup_id in held:
                return False
            held[lookup_id] = list(turns)
            while len(held) > MAX_UNSAVED:
                held.pop(next(iter(held)))
            s.unsaved_week = week_start(self._clock())
            return True

    def release_unsaved(self, s: Session, fixture_id: int, lookup_id: str) -> None:
        with s.lock:
            s.unsaved.get(int(fixture_id), {}).pop(lookup_id, None)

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
    "TALK_HISTORY_CHARS",
    "TALK_HISTORY_TURNS",
    "HISTORY_TURNS",
    "IDLE_TTL",
    "MAX_MESSAGE_CHARS",
    "Session",
    "SessionStore",
    "Thread",
    "Turn",
]
