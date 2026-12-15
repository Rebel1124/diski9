"""PostgreSQL store for collaborative judgement threads (Phase 9 CP9.5-F4, ``app_0014``).

Implements ``diski9.backend.services.collaboration.JudgementRepository``.

Identity: an instance is bound to one authenticated user and one actor (``owner`` or
``assistant``), both from the server-built handle, never from round content or a
client. Every transaction sets ``match_research.user_id`` (row-level security) and
``match_research.actor`` (checked by the guard triggers against each row's actor). As
with :class:`PostgresResearchRepository`, PostgreSQL trusts the process holding the role
credentials; the settings guard against application mistakes, not a compromised process.

Statements: SELECT and INSERT on ``judgement_threads`` and ``judgement_rounds`` only (and
nothing on research runs, revisions, selections or Your View). A thread and any rounds
it carries are inserted in one transaction; a round and its snapshot are one row.
Conflicts are mapped to typed errors: a concurrent append or stale client
(``stale_parent``), a reused idempotency key, a superseded anchor, a duplicate
carry-forward.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from diski9.backend.services.collaboration import (
    AlreadyCarriedForward,
    IdempotencyConflict,
    NotFound,
    StaleParent,
    StoredThread,
    StoreRefused,
    ThreadFrozen,
)
from diski9.match_research import scenario as sc

from ..db.engine import transaction
from . import ambient

ACTORS = ("owner", "assistant")
WEB_ROLE = "diski9_app"


def _json(obj) -> str:
    return json.dumps(obj, sort_keys=True)


def _map(exc: DBAPIError) -> Exception:
    msg = str(exc.orig)
    if isinstance(exc, IntegrityError):
        if "uq_judgement_rounds_idempotency" in msg or "idempotency_key" in msg:
            return IdempotencyConflict("idempotency key already used")
        if "carried_from_thread_key" in msg:
            return AlreadyCarriedForward("this thread was already carried forward")
        if "uq_judgement_rounds_seq" in msg or "uq_judgement_rounds_parent" in msg:
            return StaleParent("stale_parent")
    if "stale_parent" in msg:
        return StaleParent("stale_parent")
    if "anchor_superseded" in msg:
        return ThreadFrozen("anchor_superseded")
    return StoreRefused(f"the judgement store refused the change: {exc.orig}")


class PostgresJudgementRepository:
    def __init__(self, engine: Engine, *, user_id, actor: str, db_role: str | None = None):
        if actor not in ACTORS:
            raise ValueError("actor must be owner or assistant")
        if db_role is not None and db_role != WEB_ROLE:
            raise ValueError(f"judgement threads are written by {WEB_ROLE} only")
        self.engine = engine
        self.user_id = str(UUID(str(user_id)))
        self.actor = actor
        self.db_role = db_role

    @contextmanager
    def _tx(self) -> Iterator[Connection]:
        joined = ambient.current(self.engine, self.db_role)  # CP9.7 Stage 2c+
        if joined is not None:
            ambient.join(joined, self.user_id)
            try:
                yield joined
            except DBAPIError as exc:
                raise _map(exc) from exc
            return
        try:
            with transaction(self.engine) as conn:
                if self.db_role:
                    conn.execute(text(f'SET LOCAL ROLE "{self.db_role}"'))
                conn.execute(
                    text(
                        "SELECT set_config('match_research.user_id', :u, true), "
                        "set_config('match_research.actor', :a, true)"
                    ),
                    {"u": self.user_id, "a": self.actor},
                )
                yield conn
        except DBAPIError as exc:
            raise _map(exc) from exc

    # ---------------------------------------------------------------- writes
    def insert_thread(self, stored: StoredThread) -> None:
        if self.actor != "owner":
            raise StoreRefused("only the owner opens a thread")
        if stored.user_id != self.user_id:
            raise StoreRefused("a thread belongs to the authenticated user")
        with self._tx() as conn:
            self._insert_thread(conn, stored)

    def _insert_thread(self, conn: Connection, stored: StoredThread) -> None:
        t = stored.thread
        h = t.header
        cf = h.get("carried_from")
        conn.execute(
            text(
                "INSERT INTO match_research.judgement_threads (id, user_id, run_id, "
                "assistant, schema, collaborative_policy, header, header_hash, record_hash, "
                "anchor_kind, anchor_revision_seq, anchor_hash, approved_revision_at_open, "
                "initial_snapshot, initial_snapshot_hash, initial_analytics_hash, "
                "carried_from_thread, carried_from_snapshot, created_by, idempotency_key) "
                "VALUES (:id, :u, :run, 'lucy', :schema, :policy, CAST(:header AS jsonb), "
                ":hh, :rh, :ak, :aseq, :ah, :aro, CAST(:init AS jsonb), :ish, :iah, :cft, "
                ":cfs, 'owner', :key)"
            ),
            {
                "id": stored.id,
                "u": self.user_id,
                "run": stored.run_id,
                "schema": h["schema"],
                "policy": h["collaborative_policy"],
                "header": _json(h),
                "hh": t.header_hash,
                "rh": h["record_hash"],
                "ak": h["anchor"]["kind"],
                "aseq": h["anchor"]["seq"],
                "ah": h["anchor"]["anchor_hash"],
                "aro": h["approved_revision_at_open"],
                "init": _json(t.initial_snapshot),
                "ish": t.initial_snapshot["snapshot_hash"],
                "iah": t.initial_snapshot["analytics_hash"],
                "cft": stored.carried_from_thread,
                "cfs": cf["snapshot_hash"] if cf else None,
                "key": stored.idempotency_key,
            },
        )
        for rnd, key in zip(t.rounds, stored.round_keys, strict=True):
            self._insert_round(conn, stored.id, rnd, key)

    def append_round(self, thread_id: str, rnd: sc.Round, idempotency_key: str) -> None:
        if rnd.actor != self.actor:
            raise StoreRefused(f"the {rnd.kind} round needs the trusted {rnd.actor}")
        with self._tx() as conn:
            self._insert_round(conn, thread_id, rnd, idempotency_key)

    def _insert_round(self, conn: Connection, thread_id: str, rnd: sc.Round, key: str) -> None:
        snap = rnd.snapshot
        conn.execute(
            text(
                "INSERT INTO match_research.judgement_rounds (thread_id, seq, kind, actor, "
                "content, content_hash, previous_hash, round_hash, snapshot, snapshot_hash, "
                "analytics_hash, idempotency_key) VALUES (:t, :seq, :kind, :actor, "
                "CAST(:content AS jsonb), :ch, :prev, :rh, CAST(:snap AS jsonb), :sh, :ah, :key)"
            ),
            {
                "t": thread_id,
                "seq": rnd.seq,
                "kind": rnd.kind,
                "actor": rnd.actor,
                "content": _json(rnd.content),
                "ch": rnd.content_hash,
                "prev": rnd.previous_hash,
                "rh": rnd.round_hash,
                "snap": _json(snap) if snap is not None else None,
                "sh": snap["snapshot_hash"] if snap else None,
                "ah": snap["analytics_hash"] if snap else None,
                "key": key,
            },
        )

    # ----------------------------------------------------------------- reads
    def load(self, thread_id: str) -> StoredThread:
        with self._tx() as conn:
            return self._load(conn, thread_id)

    def _load(self, conn: Connection, thread_id: str) -> StoredThread:
        try:
            UUID(str(thread_id))
        except ValueError:
            raise NotFound("unknown thread") from None
        row = (
            conn.execute(
                text(
                    "SELECT * FROM match_research.judgement_threads WHERE id = :i AND user_id = :u"
                ),  # owner filter: defence in depth over RLS
                {"i": thread_id, "u": self.user_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:  # absent, or another user's (row-level security)
            raise NotFound("unknown thread")
        rows = conn.execute(
            text("SELECT * FROM match_research.judgement_rounds WHERE thread_id = :i ORDER BY seq"),
            {"i": thread_id},
        ).mappings()
        rounds, keys = [], []
        for r in rows:
            rounds.append(
                sc.Round(
                    r["seq"],
                    r["kind"],
                    r["actor"],
                    r["content"],
                    r["content_hash"],
                    r["previous_hash"],
                    r["snapshot"],
                    r["round_hash"],
                )
            )
            keys.append(r["idempotency_key"])
        thread = sc.Thread(row["header"], row["header_hash"], row["initial_snapshot"],
                           tuple(rounds))  # fmt: skip
        return StoredThread(
            str(row["id"]),
            str(row["user_id"]),
            str(row["run_id"]),
            str(row["carried_from_thread"]) if row["carried_from_thread"] else None,
            thread,
            row["idempotency_key"],
            tuple(keys),
        )

    def thread_for_key(self, idempotency_key: str) -> StoredThread | None:
        with self._tx() as conn:
            tid = conn.execute(
                text(
                    "SELECT id FROM match_research.judgement_threads "
                    "WHERE user_id = :u AND idempotency_key = :k"
                ),
                {"u": self.user_id, "k": idempotency_key},
            ).scalar_one_or_none()
            return self._load(conn, str(tid)) if tid else None

    def threads_for_run(self, run_id: str) -> list[str]:
        with self._tx() as conn:
            return [
                str(i)
                for i in conn.execute(
                    text(
                        "SELECT id FROM match_research.judgement_threads "
                        "WHERE run_id = :r AND user_id = :u ORDER BY created_at, id"
                    ),
                    {"r": run_id, "u": self.user_id},
                ).scalars()
            ]

    def carried_from(self, source_thread_id: str) -> str | None:
        with self._tx() as conn:
            tid = conn.execute(
                text(
                    "SELECT id FROM match_research.judgement_threads "
                    "WHERE carried_from_thread = :s AND user_id = :u"
                ),
                {"s": source_thread_id, "u": self.user_id},
            ).scalar_one_or_none()
            return str(tid) if tid else None


__all__ = ["PostgresJudgementRepository"]
