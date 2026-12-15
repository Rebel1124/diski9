"""Applying an approved Lucy proposal to the owner's live Your View (CP9.7 Stage 2c;
addendum B.2 and B.3).

The owner's explicit approval reaches this function from the authenticated web request;
Lucy's runtime has no path to it. One read-write transaction, in the agreed order:

1. the account must be active (``require_active``, ``FOR SHARE`` on the user row);
2. the context is the **live** research context only (a round or edition context is
   never written); its stamp was re-resolved by the caller from current server data;
3. the saved Your View row is locked (``FOR UPDATE``); a preserved or incompatible view
   is refused (the owner revises or resets it in the Match Lab);
4. the version and the state identity must equal the ones the approval is bound to;
5. ``recheck`` re-verifies, after the lock, that the source is still eligible and the
   baseline still compatible (it raises to refuse);
6. ``rebuild`` recomputes the proposal from the locked state and the approved slots; its
   preview identity and resulting state must equal the approved ones;
7. the state is written with the existing ``write_in`` (``expected_version``, its
   validation and its first-save race handling: ``ON CONFLICT DO NOTHING`` makes a
   concurrent first save lose with ``VersionConflict``); the row must then carry **this**
   transaction's id (``xmin``). Under READ COMMITTED a first save that committed after
   step 3 found no row is visible to ``write_in``; when it holds the same numbers
   ``write_in`` writes nothing, and without this check the request would report an
   application it did not make;
8. ``recorder.record`` writes the durable approval record in the **same** transaction
   (Stage 2c+, ``app_0016``); a failure there rolls the Your View write back. An
   owner-sourced proposal (CP9.7 C1: the owner's own values, not Lucy's) writes no
   application record (``record_application=False``); its single use is the shared
   proposal's consumption, in the same transaction.

There is no recorder in Stage 2c's production configuration, so this function refuses
(``ApplyUnavailable``) before opening a transaction: the operational application pathway
is not available until the durable approval record exists (owner instruction §21).
Offline tests supply a recorder to exercise the transaction.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import Connection, Engine, literal_column, select, text

from ..auth.permissions import Capability, Principal, authorize
from ..db import transaction
from ..repositories import your_view_approvals as approvals
from . import your_view as yv
from .common import ServiceError, map_db_errors, require_active


class ApplyUnavailable(ServiceError):
    """The application pathway is not enabled (no durable approval record yet)."""

    code = "apply_unavailable"


class ApplyRefused(ServiceError):
    """The approval no longer matches the authoritative state; nothing was written.
    ``reason``: ``version``, ``state``, ``preserved``, ``incompatible``, ``preview`` or
    the source/baseline code raised by ``recheck``."""

    code = "apply_refused"

    def __init__(self, reason: str, message: str | None = None):
        super().__init__(message or "This proposal is out of date.", code="apply_refused")
        self.reason = reason


class ProposalState(Protocol):
    """The shared current proposal (D-1): ``check`` locks and verifies it inside the
    application transaction, ``consume`` closes it there. ``shared`` must be true: a
    process-local book cannot protect a multi-worker deployment, so it never enables
    applying."""

    shared: bool

    def check(self, conn: Connection, user_id, fixture_id, nonce: str) -> None: ...

    def consume(self, conn: Connection, user_id, fixture_id, nonce: str) -> None: ...


class ApprovalRecorder(Protocol):
    """The Stage 2c+ durable approval record (``match_research.your_view_applications``).
    ``receipt`` looks up an earlier successful application by its approval nonce (the
    historical receipt, never inferred from current values); ``record`` inserts the record
    inside the caller's transaction (a duplicate nonce must fail the transaction)."""

    def receipt(self, principal: Principal, nonce: str) -> dict | None: ...

    def record(self, conn: Connection, principal: Principal, record: dict) -> None: ...


@dataclass(frozen=True)
class Applied:
    version_before: int
    version_after: int
    view: yv.YourView


def apply(
    engine: Engine,
    principal: Principal,
    ctx: yv.LiveContext,
    *,
    nonce: str,
    expected_version: int,
    expected_state_hash: str,
    expected_preview: str,
    rebuild: Callable[[dict], tuple[dict, str]],
    recheck: Callable[[Connection], None],
    recorder: ApprovalRecorder | None,
    proposals: ProposalState | None,
    record: dict,
    state_hash: Callable[[dict], str],
    record_application: bool = True,
) -> Applied:
    """Apply one approved proposal in ONE transaction (Stage 1 addendum B.2, Stage 2c+).

    Lock order: the owner's account (FOR SHARE), the current-proposal pointer (FOR
    UPDATE), the Your View row (FOR UPDATE), then the source's run row (FOR NO KEY UPDATE,
    inside ``recheck``). Every check is made after its lock; the Your View write, the
    approval record and the consumption of the proposal commit together or not at all.
    """
    authorize(principal, Capability.PERSIST_OWN_ANALYSIS)
    if proposals is None or not getattr(proposals, "shared", False):
        raise ApplyUnavailable("Applying Lucy's proposals to Your View isn't available yet.")
    if record_application and recorder is None:
        raise ApplyUnavailable("Applying Lucy's proposals to Your View isn't available yet.")
    if not isinstance(ctx, yv.LiveContext):
        raise ApplyRefused("context", "Only the live Match Lab view can take Lucy's proposals.")
    with map_db_errors(), transaction(engine) as conn:
        approvals.set_owner(conn, principal.user_id)  # the trusted identity for RLS
        require_active(conn, principal.user_id)
        try:  # T-2 / D-1: only the owner's current, open, unexpired proposal
            proposals.check(conn, principal.user_id, ctx.fixture_id, nonce)
        except approvals.ProposalRefused as exc:
            raise ApplyRefused(exc.reason) from None
        r = yv._resolve(conn, ctx)
        row = yv._row(conn, principal.user_id, r, for_update=True)
        view = yv._view(row, r)
        if view.status == yv.PRESERVED:
            raise ApplyRefused("preserved")
        if view.status == yv.INCOMPATIBLE:
            raise ApplyRefused("incompatible")
        if view.version != expected_version:
            raise ApplyRefused("version")
        current = view.state if view.state is not None else yv.zero_state()
        if state_hash(current) != expected_state_hash:
            raise ApplyRefused("state")
        try:  # source eligibility and baseline compatibility, under the run lock
            recheck(conn)
        except approvals.ProposalRefused as exc:
            raise ApplyRefused(exc.reason) from None
        target, preview = rebuild(current)
        if preview != expected_preview:
            raise ApplyRefused("preview")
        saved = yv.write_in(conn, principal.user_id, ctx, target, expected_version)
        if saved.version == expected_version:  # nothing was written (identical state)
            raise ApplyRefused("state")
        if not _written_here(conn, principal, r):  # another request's first save
            raise ApplyRefused("version")
        if record_application:  # C1 (owner-sourced values): Your View itself is the record
            recorder.record(conn, principal, {**record, "nonce": nonce,
                                              "version_before": expected_version,
                                              "version_after": saved.version,
                                              "section_d": dict(current["manual"])})  # fmt: skip
        proposals.consume(conn, principal.user_id, ctx.fixture_id, nonce)
        return Applied(expected_version, saved.version, saved)


def _written_here(conn: Connection, principal: Principal, r) -> bool:
    """Whether the live row of this context was written by the current transaction."""
    t = yv.your_view_adjustments
    q = (
        select(literal_column("xmin").op("=")(text("pg_current_xact_id()::xid")))
        .where(
            t.c.user_id == principal.user_id,
            t.c.fixture_id == r.fixture_id,
            t.c.context_kind == r.kind,
            t.c.snapshot_id.is_not_distinct_from(r.snapshot_id),
        )
        .select_from(t)
    )
    return bool(conn.execute(q).scalar())


__all__ = [
    "Applied",
    "ApplyRefused",
    "ApplyUnavailable",
    "ApprovalRecorder",
    "ProposalState",
    "apply",
]
