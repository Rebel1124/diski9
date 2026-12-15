"""Durable Your View approval records and the shared current proposal (CP9.7 Stage 2c+).

* ``PostgresApprovalRecorder``: the insert-only application record
  (``match_research.your_view_applications``, ``app_0016``; Stage 1 addendum B.1). It is
  written **inside** the application transaction, after the Your View write, so the two
  commit or roll back together. ``receipt`` returns the original record by nonce, scoped
  to the trusted owner (row-level security plus an explicit owner filter): it is never
  inferred from the current Your View values.
* ``SharedProposalBook``: the one proposal per owner and match that may still be applied
  (``match_research.your_view_proposals``; D-1, T-2). Every web worker reads the same
  row, the expiry is the database clock's, and the apply transaction checks and consumes
  the pointer under a row lock, so a superseded, cancelled, consumed or expired proposal
  cannot be applied in any worker or after a restart.

The canonical text below must match ``match_research.your_view_application_canonical``;
the database recomputes the hash on insert and refuses a mismatch.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from ..db.engine import transaction

SCHEMA = "your_view.application/1"


def _uid(user_id) -> str:
    return str(UUID(str(user_id)))


def set_owner(conn: Connection, user_id) -> None:
    """The transaction-local trusted identity the row-level security policies use."""
    conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"),
                 {"u": _uid(user_id)})  # fmt: skip


def canonical(row: dict) -> str:
    slots = ";".join(
        f"{s['category']}:{s['side']}:{s['before']}:{s['after']}" for s in row["slots"]["selected"]
    )
    d = row["slots"]["section_d"]
    return "\n".join(
        [
            SCHEMA,
            _uid(row["user_id"]),
            str(int(row["fixture_id"])),
            row["context_kind"],
            row["source_kind"],
            str(UUID(str(row["run_id"]))),
            "" if row["revision_seq"] is None else str(int(row["revision_seq"])),
            "" if row["thread_id"] is None else str(UUID(str(row["thread_id"]))),
            row["source_hash"],
            "true" if row["superseded_original_acknowledged"] else "false",
            "true" if row["exceptional_acknowledged"] else "false",
            slots,
            str(d.get("home", "")),
            str(d.get("away", "")),
            str(int(row["version_before"])),
            str(int(row["version_after"])),
            row["baseline_state"],
            row["baseline_stamp"],
            row["baseline_params"] or "",
            row["preview_hash"],
            row["nonce"],
            row["outcome"],
        ]
    )


def record_hash(row: dict) -> str:
    return hashlib.sha256(canonical(row).encode("utf-8")).hexdigest()


SOURCE_KIND = {"original": "research", "revision": "revision", "judgement": "judgement"}


def application_row(user_id, rec: dict) -> dict:
    """The application record for ``rec`` (the desk's record of the approval plus the
    versions the transaction produced)."""
    src = rec["source"]
    row = {
        "user_id": _uid(user_id),
        "fixture_id": int(rec["fixture_id"]),
        "context_kind": "live",
        "source_kind": SOURCE_KIND[src["origin"]],
        "run_id": str(src["run"]),
        "revision_seq": src.get("seq") if src["origin"] != "original" else None,
        "thread_id": src.get("thread"),
        "source_hash": src["hash"],
        "superseded_original_acknowledged": bool(
            (rec.get("acks") or {}).get("superseded_original")
        ),
        "exceptional_acknowledged": bool((rec.get("acks") or {}).get("exceptional")),
        "slots": {
            "selected": [
                {"category": k, "side": s, "before": str(b), "after": str(a)}
                for k, s, b, a in rec["slots_before_after"]
            ],
            "section_d": {s: str(v) for s, v in rec["section_d"].items()},
            "section_d_unchanged": True,
        },
        "version_before": int(rec["version_before"]),
        "version_after": int(rec["version_after"]),
        "baseline_state": rec["baseline_state"],
        "baseline_stamp": rec["baseline_stamp"],
        "baseline_params": rec.get("params"),
        "preview_hash": rec["preview_hash"],
        "nonce": rec["nonce"],
        "outcome": "applied",
    }
    row["record_hash"] = record_hash(row)
    return row


def _receipt(m) -> dict:
    """The original application, as recorded (never the current Your View)."""
    return {
        "fixture_id": int(m["fixture_id"]),
        "source_kind": m["source_kind"],
        "slots": m["slots"]["selected"],
        "version_before": int(m["version_before"]),
        "version_after": int(m["version_after"]),
        "preview_hash": m["preview_hash"].strip(),
        "applied_at": m["created_at"],
    }


class PostgresApprovalRecorder:
    """Stage 2c+ durable approval record (the desk's ``recorder``)."""

    def __init__(self, engine: Engine):
        self.engine = engine

    def receipt(self, principal, nonce: str) -> dict | None:
        """The original receipt of the approval ``nonce`` for this owner, or None (also
        for another owner's nonce: no existence is disclosed)."""
        with transaction(self.engine) as conn:
            set_owner(conn, principal.user_id)
            m = (
                conn.execute(
                    text(
                        "SELECT * FROM match_research.your_view_applications "
                        "WHERE nonce = :n AND user_id = :u"
                    ),
                    {"n": str(nonce), "u": _uid(principal.user_id)},
                )
                .mappings()
                .one_or_none()
            )
        return None if m is None else _receipt(m)

    def record(self, conn: Connection, principal, rec: dict) -> dict:
        """Insert the application record inside the caller's (application) transaction;
        a duplicate nonce raises and so rolls back the Your View write with it."""
        row = application_row(principal.user_id, rec)
        conn.execute(
            text(
                "INSERT INTO match_research.your_view_applications (user_id, fixture_id, "
                "context_kind, source_kind, run_id, revision_seq, thread_id, source_hash, "
                "superseded_original_acknowledged, exceptional_acknowledged, slots, "
                "version_before, version_after, baseline_state, baseline_stamp, "
                "baseline_params, preview_hash, nonce, outcome, record_hash) VALUES (:user_id, "
                ":fixture_id, :context_kind, :source_kind, :run_id, :revision_seq, :thread_id, "
                ":source_hash, :superseded_original_acknowledged, :exceptional_acknowledged, "
                "CAST(:slots AS jsonb), :version_before, :version_after, :baseline_state, "
                ":baseline_stamp, :baseline_params, :preview_hash, :nonce, :outcome, "
                ":record_hash)"
            ),
            {**row, "slots": json.dumps(row["slots"])},
        )
        return row


class ProposalRefused(Exception):
    """The approval is not the owner's current open proposal (``reason``)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class SharedProposalBook:
    """The current proposal per (owner, match), shared by every web worker (D-1)."""

    shared = True

    def __init__(self, engine: Engine):
        self.engine = engine

    @contextmanager
    def _tx(self, user_id) -> Iterator[Connection]:
        with transaction(self.engine) as conn:
            set_owner(conn, user_id)
            yield conn

    def issue(self, user_id, fixture_id, nonce: str) -> int:
        """Make ``nonce`` the current proposal (superseding any other); its generation."""
        with self._tx(user_id) as conn:
            return int(
                conn.execute(
                    text(
                        "INSERT INTO match_research.your_view_proposals AS p (user_id, "
                        "fixture_id, context_kind, nonce, generation, status, expires_at) "
                        "VALUES (:u, :f, 'live', :n, 1, 'open', now()) "
                        "ON CONFLICT (user_id, fixture_id, context_kind) DO UPDATE SET "
                        "nonce = EXCLUDED.nonce, generation = p.generation + 1, "
                        "status = 'open' WHERE p.nonce <> EXCLUDED.nonce "
                        "RETURNING generation"
                    ),
                    {"u": _uid(user_id), "f": int(fixture_id), "n": str(nonce)},
                ).scalar_one()
            )

    def _row(self, conn, user_id, fixture_id, *, lock: bool):
        return (
            conn.execute(
                text(
                    "SELECT nonce, status, generation, expires_at <= now() AS expired "
                    "FROM match_research.your_view_proposals "
                    "WHERE user_id = :u AND fixture_id = :f AND context_kind = 'live'"
                    + (" FOR UPDATE" if lock else "")
                ),
                {"u": _uid(user_id), "f": int(fixture_id)},
            )
            .mappings()
            .one_or_none()
        )

    @staticmethod
    def _verdict(m, nonce: str) -> str | None:
        if m is None or m["nonce"] != nonce:
            return "superseded"
        if m["status"] != "open":
            return m["status"]  # cancelled | consumed
        if m["expired"]:
            return "expired"
        return None

    def verdict(self, user_id, fixture_id, nonce: str) -> str | None:
        """None when ``nonce`` is the open, unexpired current proposal; otherwise why not
        (``superseded``, ``cancelled``, ``consumed`` or ``expired``). Not locking: the
        application transaction checks again under the row lock."""
        with self._tx(user_id) as conn:
            return self._verdict(self._row(conn, user_id, fixture_id, lock=False), nonce)

    def is_current(self, user_id, fixture_id, nonce: str) -> bool:
        with self._tx(user_id) as conn:
            return self._verdict(self._row(conn, user_id, fixture_id, lock=False), nonce) is None

    def retire(self, user_id, fixture_id, nonce: str) -> bool:
        """Cancel ``nonce`` if it is still the open current proposal."""
        with self._tx(user_id) as conn:
            n = conn.execute(
                text(
                    "UPDATE match_research.your_view_proposals SET status = 'cancelled' "
                    "WHERE user_id = :u AND fixture_id = :f AND context_kind = 'live' "
                    "AND nonce = :n AND status = 'open'"
                ),
                {"u": _uid(user_id), "f": int(fixture_id), "n": str(nonce)},
            ).rowcount
        return bool(n)

    # ------------------------------------------------- inside the apply transaction
    def check(self, conn: Connection, user_id, fixture_id, nonce: str) -> None:
        """Lock the pointer and require ``nonce`` to be the open, unexpired proposal."""
        why = self._verdict(self._row(conn, user_id, fixture_id, lock=True), nonce)
        if why is not None:
            raise ProposalRefused(why)

    def consume(self, conn: Connection, user_id, fixture_id, nonce: str) -> None:
        conn.execute(
            text(
                "UPDATE match_research.your_view_proposals SET status = 'consumed' "
                "WHERE user_id = :u AND fixture_id = :f AND context_kind = 'live' "
                "AND nonce = :n AND status = 'open'"
            ),
            {"u": _uid(user_id), "f": int(fixture_id), "n": str(nonce)},
        )


def lock_run(conn: Connection, run_id, user_id=None) -> None:
    """Take the run row lock that every source writer conflicts with (revision insert and
    decision take FOR SHARE in ``revisions_guard``; discussion threads and rounds take FOR
    NO KEY UPDATE in their guards). Held until the application commits: a concurrent
    revision decision or discussion round is ordered entirely before (then seen by the
    re-check) or entirely after the application."""
    try:
        UUID(str(run_id))
    except ValueError:
        raise ProposalRefused("source") from None
    # owner filter (defence in depth over RLS): a source never locks another owner's run
    owner = "" if user_id is None else " AND user_id = :u"
    found = conn.execute(
        text(f"SELECT 1 FROM match_research.runs WHERE id = :r{owner} FOR NO KEY UPDATE"),
        {"r": str(run_id), **({} if user_id is None else {"u": _uid(user_id)})},
    ).first()
    if found is None:
        raise ProposalRefused("source")


__all__ = [
    "PostgresApprovalRecorder",
    "ProposalRefused",
    "SharedProposalBook",
    "application_row",
    "canonical",
    "lock_run",
    "record_hash",
    "set_owner",
]
