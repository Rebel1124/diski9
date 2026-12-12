"""Collaborative judgement persistence service (Phase 9 CP9.5-F4).

Stores and retrieves the CP9.5-F3 collaborative threads (``match_research.scenario.Thread``)
through a
:class:`JudgementRepository` (offline :class:`InMemoryJudgementStore`, or
``diski9.backend.repositories.judgement.PostgresJudgementRepository`` on migration
``app_0014``). Pure validation, replay and snapshots stay in :mod:`.scenario`; this module
adds identity, ownership, idempotency, concurrency handling and verified retrieval. Kept in
the backend services (not the pure ``match_research`` package) because it depends on the
server-side :class:`Principal`.

Trusted identity (F4 section 4):

* The actor of a round is never taken from round content, a declared author, model
  output or a client-supplied identifier. It is fixed by **which handle** the server
  constructs: :class:`OwnerCollaboration` (the owner's authenticated web session) has
  the owner-only operations (open a thread, argue, agree, withdraw an agreement, carry
  forward); :class:`AssistantCollaboration` (Lucy, acting in the owner's private
  workspace) has only ``assess``. Neither has a generic ``append(kind, actor)``. So a
  Lucy handle has no way to record an owner agreement or approval.
* Both are bound to the server-established :class:`Principal`; the ``lucy.research``
  feature and the ``PERSIST_OWN_ANALYSIS`` capability are re-checked on every call.
* The repository is bound to the same user and actor and refuses anything else; in
  PostgreSQL the transaction settings ``match_research.user_id`` and
  ``match_research.actor`` are enforced by row-level security and the guard triggers.
  Like the existing research repository, the database trusts the process that holds the
  role credentials: these settings protect against application mistakes and mix-ups, not
  against a compromised server process.
* Ownership is also checked here (defence in depth beside row-level security): a thread
  or run whose stored owner is not the principal is reported as not found.

Retrieval verifies before returning anything: the research run's seal and revision
chain, then the thread's integrity, replay and sealed analytics
(:func:`scenario.verify_report`), and the carry-forward provenance link. Any problem
refuses the whole thread (:class:`ThreadUnverified`); nothing partially trusted is
returned.

No write path exists here to research runs, formal revisions, selections, betslips,
portfolios or Your View (CP9.7).
"""

from __future__ import annotations

import copy
import threading
import uuid
from dataclasses import dataclass
from typing import Protocol

from diski9.backend.auth.permissions import (
    Capability,
    Principal,
    authorize,
    require_feature,
)
from diski9.match_research import judgement, sealing
from diski9.match_research import scenario as sc
from diski9.match_research.lifecycle import LifecycleError, ResearchService

FEATURE = "lucy.research"
ASSISTANT = "lucy"


# ------------------------------------------------------------------------- errors
class CollaborationError(RuntimeError):
    code = "refused"


class NotFound(CollaborationError):
    code = "not_found"


class StaleParent(CollaborationError):
    """Another round was appended first (or the client's view is stale): re-read."""

    code = "stale_parent"


class IdempotencyConflict(CollaborationError):
    """The idempotency key was already used for different content."""

    code = "idempotency_conflict"


class ThreadFrozen(CollaborationError):
    """The thread's anchor has been superseded (or the thread is out of date)."""

    code = "thread_frozen"


class ThreadUnverified(CollaborationError):
    """The stored thread (or its research) does not verify: refused as a whole."""

    code = "not_verified"


class AlreadyCarriedForward(CollaborationError):
    code = "already_carried_forward"


class StoreRefused(CollaborationError):
    """The store refused the change for another reason."""


# ------------------------------------------------------------------------ records
@dataclass(frozen=True)
class StoredThread:
    id: str
    user_id: str
    run_id: str
    carried_from_thread: str | None
    thread: sc.Thread
    idempotency_key: str
    round_keys: tuple[str, ...] = ()  # idempotency key of each round, by position

    def round_for_key(self, key: str) -> sc.Round | None:
        for r, k in zip(self.thread.rounds, self.round_keys, strict=True):
            if k == key:
                return r
        return None


class JudgementRepository(Protocol):
    """Bound to one user and one actor (``owner`` or ``assistant``)."""

    user_id: str
    actor: str

    def insert_thread(self, stored: StoredThread) -> None: ...
    def append_round(self, thread_id: str, rnd: sc.Round, idempotency_key: str) -> None: ...
    def load(self, thread_id: str) -> StoredThread: ...
    def thread_for_key(self, idempotency_key: str) -> StoredThread | None: ...
    def threads_for_run(self, run_id: str) -> list[str]: ...
    def carried_from(self, source_thread_id: str) -> str | None: ...


def _key(k) -> str:
    if not isinstance(k, str) or not 1 <= len(k) <= 128:
        raise StoreRefused("an idempotency key of 1 to 128 characters is required")
    return k


def _uuid(v, what="thread") -> str:
    try:
        return str(uuid.UUID(str(v)))
    except (ValueError, TypeError):
        raise NotFound(f"unknown {what}") from None


# ------------------------------------------------------------------ offline store
class InMemoryJudgementStore:
    """Offline mirror of ``app_0014``: shared rows, with :meth:`bind` returning a
    repository bound to one user and actor. Enforces the same append-only, ownership,
    actor, contiguity, frozen-anchor, agreement, carry-forward and idempotency rules
    under one lock, so the service behaves as with PostgreSQL."""

    def __init__(self, research_repo):
        self.research = research_repo  # to read run owner and approved revisions
        self._threads: dict[str, StoredThread] = {}
        self._lock = threading.RLock()

    def bind(self, user_id: str, actor: str) -> _InMemoryBound:
        return _InMemoryBound(self, str(user_id), actor)


class _InMemoryBound:
    def __init__(self, store: InMemoryJudgementStore, user_id: str, actor: str):
        if actor not in ("owner", "assistant"):
            raise ValueError("actor must be owner or assistant")
        self.store, self.user_id, self.actor = store, user_id, actor

    def _latest(self, run) -> int:
        return max([r.seq for r in run.revisions if r.decision == "approved"], default=0)

    def insert_thread(self, stored: StoredThread) -> None:
        s = self.store
        with s._lock:
            if self.actor != "owner":
                raise StoreRefused("only the owner opens a thread")
            if stored.user_id != self.user_id:
                raise StoreRefused("a thread belongs to the authenticated user")
            if stored.thread.header.get("thread_id") != stored.id:
                raise StoreRefused("the thread id is the one in its header")
            if stored.id in s._threads or any(
                t.thread.header_hash == stored.thread.header_hash for t in s._threads.values()
            ):
                raise StoreRefused("thread already exists")
            if any(
                (t.user_id, t.idempotency_key) == (self.user_id, stored.idempotency_key)
                for t in s._threads.values()
            ):
                raise IdempotencyConflict("idempotency key already used")
            run = s.research.get(stored.run_id)
            h = stored.thread.header
            if run.user_id != self.user_id or run.status != "succeeded":
                raise StoreRefused("a thread belongs to its run's owner and sealed research")
            if h["approved_revision_at_open"] != self._latest(run):
                raise StoreRefused("stale_anchor")
            if stored.carried_from_thread is not None:
                src = s._threads.get(stored.carried_from_thread)
                if src is None or (src.run_id, src.user_id) != (run.id, self.user_id):
                    raise StoreRefused("carry-forward stays within the owner's run")
                if any(
                    t.carried_from_thread == stored.carried_from_thread for t in s._threads.values()
                ):
                    raise AlreadyCarriedForward("this thread was already carried forward")
                if (
                    src.thread.header["approved_revision_at_open"] >= self._latest(run)
                    or h["anchor"]["seq"] != self._latest(run)
                    or h["carried_from"]["thread"] != src.thread.header_hash
                ):
                    raise StoreRefused("carry-forward moves a superseded thread onto the latest")
                if not stored.thread.rounds or stored.thread.rounds[0].kind != "carry_forward":
                    raise StoreRefused("a carried thread has its carry-forward round")
            elif stored.thread.rounds:
                raise StoreRefused("a new thread has no rounds")
            s._threads[stored.id] = copy.deepcopy(stored)

    def append_round(self, thread_id: str, rnd: sc.Round, idempotency_key: str) -> None:
        s = self.store
        with s._lock:
            t = s._threads.get(thread_id)
            if t is None or t.user_id != self.user_id:
                raise NotFound("unknown thread")
            if rnd.actor != self.actor or judgement.ROUND_ACTORS.get(rnd.kind) != rnd.actor:
                raise StoreRefused(f"the {rnd.kind} round needs the trusted {rnd.actor}")
            if idempotency_key in t.round_keys:
                raise IdempotencyConflict("idempotency key already used in this thread")
            run = s.research.get(t.run_id)
            if self._latest(run) > t.thread.header["approved_revision_at_open"]:
                raise ThreadFrozen("anchor_superseded")
            if rnd.seq != len(t.thread.rounds) + 1 or rnd.previous_hash != t.thread.last_hash:
                raise StaleParent("stale_parent")
            if rnd.kind == "carry_forward":
                raise StoreRefused("carry-forward is the first round of a carried thread")
            if (
                rnd.kind == "agreement"
                and rnd.content.get("snapshot_hash")
                != (sc.current_snapshot(t.thread)["snapshot_hash"])
            ):
                raise StoreRefused("an agreement names the current snapshot")
            s._threads[thread_id] = StoredThread(
                t.id,
                t.user_id,
                t.run_id,
                t.carried_from_thread,
                sc.Thread(
                    t.thread.header,
                    t.thread.header_hash,
                    t.thread.initial_snapshot,
                    (*t.thread.rounds, copy.deepcopy(rnd)),
                ),
                t.idempotency_key,
                (*t.round_keys, idempotency_key),
            )

    def load(self, thread_id: str) -> StoredThread:
        t = self.store._threads.get(thread_id)
        if t is None or t.user_id != self.user_id:
            raise NotFound("unknown thread")
        return copy.deepcopy(t)

    def thread_for_key(self, idempotency_key: str) -> StoredThread | None:
        for t in self.store._threads.values():
            if (t.user_id, t.idempotency_key) == (self.user_id, idempotency_key):
                return copy.deepcopy(t)
        return None

    def threads_for_run(self, run_id: str) -> list[str]:
        return [
            t.id
            for t in self.store._threads.values()
            if t.run_id == run_id and t.user_id == self.user_id
        ]

    def carried_from(self, source_thread_id: str) -> str | None:
        for t in self.store._threads.values():
            if t.carried_from_thread == source_thread_id and t.user_id == self.user_id:
                return t.id
        return None


# ------------------------------------------------------------------------ service
class _Base:
    """Shared by both handles; the actor is fixed by the subclass, never a parameter."""

    _actor = ""

    def __init__(self, principal: Principal, research: ResearchService,
                 repo: JudgementRepository, current: dict | None = None):  # fmt: skip
        if not isinstance(principal, Principal) or not principal.is_authenticated:
            raise CollaborationError("collaboration needs the server-authenticated owner")
        self.principal, self.research, self.repo = principal, research, repo
        self.current = current  # current baseline fingerprint / matchup (out_of_date)
        if (str(repo.user_id), repo.actor) != (str(principal.user_id), self._actor):
            raise CollaborationError("the store must be bound to this owner and actor")
        self._check()

    # every call re-checks the entitlement (F0 10.3)
    def _check(self) -> None:
        require_feature(self.principal, FEATURE)
        authorize(self.principal, Capability.PERSIST_OWN_ANALYSIS)

    @property
    def _uid(self) -> str:
        return str(self.principal.user_id)

    def _run(self, run_id: str):
        try:
            run = self.research.repo.get(run_id)
        except LifecycleError:
            raise NotFound("unknown research run") from None
        if str(run.user_id) != self._uid:  # independent of row-level security
            raise NotFound("unknown research run")
        return run

    def _load(self, thread_id: str) -> StoredThread:
        st = self.repo.load(_uuid(thread_id))
        if str(st.user_id) != self._uid:  # independent of row-level security
            raise NotFound("unknown thread")
        return st

    def _verified(self, thread_id: str):
        """(stored, run, research problems, report): refuses unless everything verifies."""
        st = self._load(thread_id)
        run = self._run(st.run_id)
        if (str(run.id), st.id) != (
            st.thread.header.get("run_id"),
            st.thread.header.get("thread_id"),
        ):
            raise ThreadUnverified("the thread does not match its stored identity")
        problems = self.research.verify(run.id)
        if problems:
            raise ThreadUnverified("the research this thread is anchored to does not verify")
        report = sc.verify_report(st.thread, run, problems)
        if report["problems"]:
            raise ThreadUnverified("; ".join(report["problems"]))
        cf = st.thread.header.get("carried_from")
        if (cf is None) != (st.carried_from_thread is None):
            raise ThreadUnverified("carry-forward provenance is incomplete")
        if cf is not None:
            src = self._load(st.carried_from_thread)
            snaps = {src.thread.initial_snapshot["snapshot_hash"]} | {
                r.snapshot["snapshot_hash"] for r in src.thread.rounds if r.snapshot
            }
            if (
                src.thread.header_hash != cf["thread"]
                or cf["snapshot_hash"] not in snaps
                or src.run_id != st.run_id
            ):
                raise ThreadUnverified("carry-forward provenance does not verify")
        return st, run, problems, report

    # ------------------------------------------------------------------ reading
    def read(self, thread_id: str) -> dict:
        """The verified thread: rounds, current snapshot with its sealed historical
        analytics, agreements (each naming its exact snapshot and conditions, and the
        pending adjustments it does **not** cover), derived status and the verification
        report. Refused as a whole if anything fails to verify."""
        self._check()
        st, run, _, report = self._verified(thread_id)
        return _view(st, run, report, self.current)

    def threads_for_run(self, run_id: str) -> list[str]:
        self._check()
        self._run(_uuid(run_id, "research run"))
        return self.repo.threads_for_run(str(run_id))

    def recalculated(self, thread_id: str) -> dict:
        """Optional recalculation of the current snapshot's analytics under the Goal
        Model in this code; labelled, never stored, never replacing the original."""
        self._check()
        st, _, _, _ = self._verified(thread_id)
        return sc.recalculate(sc.current_snapshot(st.thread))

    # ------------------------------------------------------------------ writing
    def _append(self, thread_id: str, kind: str, content: dict, key: str, expected_parent,
                outcome: dict | None = None):  # fmt: skip
        """Append one round. ``outcome`` (optional, CP9.6 Stage 3) receives
        ``{"created": True}`` when this call stored the round and ``{"created": False}``
        when an idempotent retry returned the stored one, so a caller can act (for
        example reserve a paid assessment) only for the request that created it."""
        self._check()
        key = _key(key)
        if outcome is not None:
            outcome["created"] = False
        st, run, problems, _ = self._verified(thread_id)
        existing = st.round_for_key(key)
        if existing is not None:  # an idempotent retry returns the stored round
            return self._same(existing, kind, content, thread_id)
        if expected_parent != st.thread.last_hash:
            raise StaleParent("the thread has moved on: re-read it")
        try:
            new = sc.append(
                st.thread,
                run,
                problems,
                kind=kind,
                actor=self._actor,
                content=content,
                current=self.current,
            )
        except sc.ThreadRefused as exc:
            raise ThreadFrozen(str(exc)) from None
        rnd = new.rounds[-1]
        try:
            self.repo.append_round(st.id, rnd, key)
        except (StaleParent, IdempotencyConflict):
            again = self._load(st.id).round_for_key(key)
            if again is not None:  # a concurrent identical retry won the race
                return self._same(again, kind, content, thread_id)
            raise
        if outcome is not None:
            outcome["created"] = True
        return self.read(st.id)

    def _same(self, rnd: sc.Round, kind: str, content: dict, thread_id: str) -> dict:
        if (rnd.kind, rnd.actor, rnd.content_hash) != (
            kind,
            self._actor,
            sealing.digest(sealing.plain(content)),
        ):
            raise IdempotencyConflict("idempotency key already used for different content")
        return self.read(thread_id)


class AssistantCollaboration(_Base):
    """Lucy's handle (server-constructed for the owner's private workspace): she may
    assess and read, nothing else."""

    _actor = "assistant"

    def assess(self, thread_id: str, content: dict, *, idempotency_key: str, expected_parent):
        return self._append(thread_id, "assessment", content, idempotency_key, expected_parent)


class OwnerCollaboration(_Base):
    """The owner's handle (server-constructed from the authenticated web session)."""

    _actor = "owner"

    def open_thread(self, run_id: str, *, anchor="original", idempotency_key: str) -> dict:
        self._check()
        key = _key(idempotency_key)
        run = self._run(_uuid(run_id, "research run"))
        prior = self.repo.thread_for_key(key)
        if prior is not None:
            if (
                prior.run_id != run.id
                or prior.carried_from_thread is not None
                or (
                    prior.thread.header["anchor"]["kind"],
                    prior.thread.header["anchor"]["seq"],
                )
                != (("original", None) if anchor == "original" else ("revision", anchor))
            ):
                raise IdempotencyConflict("idempotency key already used for another thread")
            return self.read(prior.id)
        problems = self.research.verify(run.id)
        if problems:
            raise ThreadUnverified("the research does not verify")
        tid = str(uuid.uuid4())
        try:
            thread = sc.open_thread(run, problems, anchor=anchor, thread_id=tid)
        except sc.ThreadRefused as exc:
            raise CollaborationError(str(exc)) from None
        self._insert(StoredThread(tid, self._uid, run.id, None, thread, key))
        return self.read(tid)

    def _insert(self, stored: StoredThread) -> None:
        try:
            self.repo.insert_thread(stored)
        except IdempotencyConflict:
            prior = self.repo.thread_for_key(stored.idempotency_key)
            if prior is None:
                raise
            raise IdempotencyConflict("idempotency key already used") from None

    def argue(self, thread_id: str, content: dict, *, idempotency_key: str, expected_parent,
              outcome: dict | None = None):  # fmt: skip
        return self._append(thread_id, "argument", content, idempotency_key, expected_parent,
                            outcome)  # fmt: skip

    def agree(self, thread_id: str, content: dict, *, idempotency_key: str, expected_parent,
              outcome: dict | None = None):  # fmt: skip
        return self._append(thread_id, "agreement", content, idempotency_key, expected_parent,
                            outcome)  # fmt: skip

    def withdraw_agreement(
        self, thread_id: str, content: dict, *, idempotency_key: str, expected_parent
    ):
        return self._append(
            thread_id, "agreement_withdrawn", content, idempotency_key, expected_parent
        )

    def carry_forward(self, source_thread_id: str, *, idempotency_key: str) -> dict:
        """Explicit, owner-initiated carry-forward of a thread whose anchor was
        superseded by a formal revision, onto the latest approved revision (D6). Every
        carried adjustment is pending reassessment (F3, approved). At most once per
        source thread; the source stays frozen and readable."""
        self._check()
        key = _key(idempotency_key)
        prior = self.repo.thread_for_key(key)
        if prior is not None:
            if prior.carried_from_thread != _uuid(source_thread_id):
                raise IdempotencyConflict("idempotency key already used for another thread")
            return self.read(prior.id)
        src, run, problems, _ = self._verified(source_thread_id)
        if self.repo.carried_from(src.id) is not None:
            raise AlreadyCarriedForward("this thread was already carried forward")
        if sc.status(src.thread, run, self.current) != "anchor_superseded":
            raise CollaborationError("only a thread whose anchor was superseded is carried")
        latest = max(r.seq for r in run.revisions if r.decision == "approved")
        tid = str(uuid.uuid4())
        try:
            new = sc.carry_forward(src.thread, run, problems, anchor=latest, thread_id=tid)
        except (sc.ThreadRefused, sc.JudgementRejected) as exc:
            raise CollaborationError(f"carry-forward refused: {exc}") from None
        self._insert(StoredThread(tid, self._uid, run.id, src.id, new, key, (key,)))
        return self.read(tid)


# --------------------------------------------------------------------------- view
def _view(st: StoredThread, run, report: dict, current) -> dict:
    t = st.thread
    snap = sc.current_snapshot(t)
    status = sc.status(t, run, current)
    agreements = []
    for r in t.rounds:
        if r.kind == "agreement":
            agreed = next(
                (
                    s
                    for s in [t.initial_snapshot, *(x.snapshot for x in t.rounds if x.snapshot)]
                    if s["snapshot_hash"] == r.content["snapshot_hash"]
                ),
                None,
            )
            agreements.append(
                {
                    "seq": r.seq,
                    "snapshot_hash": r.content["snapshot_hash"],
                    "analytics_hash": agreed and agreed["analytics_hash"],
                    "conditional": r.content["conditional"],
                    "condition_ids": list(r.content.get("condition_ids") or ()),
                    "withdrawn": False,
                    # an agreement covers the snapshot's values only: pending
                    # carried-forward adjustments are excluded and not reassessed by it
                    "pending_not_covered": [
                        p["id"] for p in (agreed or {}).get("pending_reassessment") or ()
                    ],
                    "applies_to_your_view": False,  # CP9.7, separately authorised
                }
            )
        elif r.kind == "agreement_withdrawn":
            for a in agreements:
                if a["seq"] == r.content["agreement_seq"]:
                    a["withdrawn"] = True
    return {
        "schema": "judgement.stored_thread/1",
        "thread_id": st.id,
        "run_id": st.run_id,
        "label": "collaborative_judgement",
        "anchor": t.header["anchor"],
        "state": t.header["state"],
        "status": status,
        "appendable": status == "active" and sc.replayable(t.header),
        "carried_from": None
        if st.carried_from_thread is None
        else {"thread_id": st.carried_from_thread, **t.header["carried_from"]},
        "header_hash": t.header_hash,
        "last_hash": t.last_hash,
        "rounds": [
            {
                "seq": r.seq,
                "kind": r.kind,
                "actor": r.actor,
                "content": r.content,
                "round_hash": r.round_hash,
                "snapshot_hash": r.snapshot["snapshot_hash"] if r.snapshot else None,
            }
            for r in t.rounds
        ],
        "current_snapshot": snap,
        "agreements": agreements,
        "verification": {k: report[k] for k in ("integrity", "replay", "analytics", "notices")},
    }


__all__ = [
    "AlreadyCarriedForward",
    "AssistantCollaboration",
    "CollaborationError",
    "IdempotencyConflict",
    "InMemoryJudgementStore",
    "JudgementRepository",
    "NotFound",
    "OwnerCollaboration",
    "StaleParent",
    "StoreRefused",
    "StoredThread",
    "ThreadFrozen",
    "ThreadUnverified",
]
