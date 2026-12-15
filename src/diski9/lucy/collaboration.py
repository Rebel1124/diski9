"""Structured collaborative judgement in the Lucy workspace (CP9.6-F, mandatory).

Connects the accepted CP9.5 engine to the workspace; it adds no judgement logic:

* **Threads and rounds** go through ``backend.services.collaboration``: the owner's
  handle (:class:`OwnerCollaboration`: open, argue, agree) and Lucy's handle
  (:class:`AssistantCollaboration`: assess only). The actor is fixed by the handle, so
  Lucy can never record an argument, an agreement or an approval. Storage is the
  in-memory mirror offline and ``PostgresJudgementRepository`` (``app_0014``) in
  production, so recorded agreements persist.
* **Lucy's independent assessment** is one paid, tool-free call through
  ``research_service.collab_assess.assess_once`` (reservation under the ledger lock,
  authorisation before dispatch, settlement once) with the C2b request
  (``research_eval.c2b.build_request``: sealed research, the thread so far, the owner's
  argument; never market data). Her answer passes ``c2b.normalise`` (representation
  only) and then the F3 validators inside ``scenario.append``; anything inconsistent is
  refused and nothing changes.
* **No formal revisions from conversation (Option B, owner-approved 15 Dec 2026).** A
  reassessment - evidence-based or a subjective judgement - stays in the validated
  collaborative layer (its element kinds, standings, bands and limits are its
  provenance). The owner's acceptance (an agreement round on the snapshot) makes its
  unconditional values Lucy's current assessment (``lucy.current``); nothing is written
  to the sealed research. Pending revisions Lucy proposed earlier are decline-only.
* **Three distinct actions:** approving a revision (``decide_revision``), recording
  agreement with the discussed scenario (an ``agreement`` round), and applying a view
  to Your View (CP9.7; not here). Conditional scenarios are kept apart from the active
  scenario. The original sealed research is never modified.

The ordinary conversation has no tool that writes rounds, revisions or agreements: the
only path is this desk, behind the owner's explicit actions.
"""

from __future__ import annotations

import logging
import re
import threading
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from diski9.backend.services.collaboration import (
    AssistantCollaboration,
    CollaborationError,
    IdempotencyConflict,
    InMemoryJudgementStore,
    OwnerCollaboration,
)
from diski9.match_research import effect_history
from diski9.match_research import scenario as sc
from diski9.match_research.lifecycle import ResearchService
from diski9.research_eval import c2b
from diski9.research_providers import pricing
from diski9.research_service.collab_assess import assess_once
from diski9.research_service.settings import TrustedOwner

from . import current

OUTCOME_WORDS = {
    "full_agreement": "Agrees",
    "partial_agreement": "Partly agrees",
    "conditional_agreement": "Agrees, with conditions",
    "constructive_disagreement": "Disagrees",
}
STANDING_WORDS = {
    "accepted": "accepted",
    "accepted_with_reservations": "accepted with reservations",
    "challenged": "challenged",
    "rejected": "not accepted",
    "unverifiable": "couldn't be verified",
}
MESSAGES = {
    "not_confirmed": "Please confirm before Lucy reassesses (it's a separate paid check).",
    "empty": "Tell Lucy what you think she got wrong or missed.",
    "too_long": "That's a bit long; please shorten it.",
    "insufficient_allowance": "The AI allowance left this month can't cover a reassessment "
    "(up to US${needed:.2f}).",
    "busy": "Lucy is already reassessing this match.",
    "invalid_kind": "Choose how you'd describe your point, or let Lucy decide.",
    "no_research": "Lucy needs to research this match before you can challenge her view.",
    "frozen": "This discussion was based on research that has since been revised. Start a "
    "new discussion on the current view.",
    "refused": "Lucy couldn't reassess just now. Nothing was changed.",
    "rejected": "Lucy's reassessment didn't pass the research checks, so nothing was "
    "changed. You can still discuss the point with her; a new formal reassessment is only "
    "worthwhile with new evidence or reasoning.",
}
# CP9.7 Stage 4C (R-4C-2): why a reassessment was not accepted, as codes only (never the
# conversation, the argument or the generated text). ``safeguard``: the validator's
# numerical or evidential policy refused a well-formed assessment; ``invalid_response``:
# the generated assessment was malformed (references, ids, grid, structure);
# ``conflict``: the discussion changed while it ran; ``defect``: an unexpected error in
# our own code. Stored with the notice that reports it and logged with the lookup id.
SAFEGUARD_CODES = frozenset({
    "aggregate_exceptional", "aggregate_substantial", "category_limit_exceeded",
    "inference_without_premises",
})  # fmt: skip
# CP9.7 Stage 4E: a validator code may carry one lower-case qualifier (the band codes,
# collaborative_band_unmet:moderate), which was previously reported as "unclassified".
_DIAG_CODE = re.compile(r"[a-z][a-z0-9_]{0,47}(?::[a-z_]{1,16})?")
# CP9.7 Stage 4D: the codes whose reason names identifiers the answer referenced but the
# discussion does not contain. Only those identifiers are kept (the judgement/1 id syntax,
# never free text), so a repeat failure can be diagnosed without storing any conversation.
REF_CODES = frozenset({
    "unknown_basis_element", "unknown_premise", "unknown_evidence", "unknown_element",
    "unknown_condition", "unknown_reconsidered_assessment",
})  # fmt: skip
_DIAG_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,31}")
MAX_DIAG_REFS = 8
log = logging.getLogger(__name__)


def _refs(exc) -> list[str]:
    """``code=id`` for each unknown identifier a rejected answer referenced (ids only)."""
    out: list[str] = []
    for r in getattr(exc, "reasons", ()) or ():
        if getattr(r, "code", None) not in REF_CODES:
            continue
        text = str(getattr(r, "text", "") or "")
        # unknown_evidence explains itself after the id ("E9 is not in the anchor research")
        toks = text.split()[:1] if r.code == "unknown_evidence" else text.split(", ")
        for t in toks:
            t = t.strip()
            item = f"{r.code}={t}"
            if _DIAG_ID.fullmatch(t) and item not in out:
                out.append(item)
    return out[:MAX_DIAG_REFS]


def rejection(exc: BaseException) -> dict:
    """``{"class": ..., "codes": [...]}`` for a reassessment that was not accepted."""
    if isinstance(exc, sc.JudgementRejected):
        codes = sorted(c for c in exc.codes() if _DIAG_CODE.fullmatch(str(c)))[:8]
        kind = "safeguard" if codes and set(codes) <= SAFEGUARD_CODES else "invalid_response"
        out = {"class": kind, "codes": codes or ["unclassified"]}
        refs = _refs(exc)
        if refs:
            out["refs"] = refs
        return out
    if isinstance(exc, CollaborationError):
        return {"class": "conflict", "codes": ["discussion_changed"]}
    name = re.sub(r"(?<!^)(?=[A-Z])", "_", type(exc).__name__).lower()
    return {"class": "defect", "codes": [name if _DIAG_CODE.fullmatch(name) else "error"]}


def diagnostic_marks(result: dict) -> tuple[str, ...]:
    """The durable, owner-invisible marks for a notice turn: the rejection class, its
    codes and the argument they belong to (so a repeat can be recognised later)."""
    r = result.get("rejection") or {}
    if not r:
        return ()
    marks = [f"diagnostic:{r.get('class')}:{c}" for c in r.get("codes") or ()]
    marks += [f"diagnostic:ref:{x}" for x in (r.get("refs") or ())[:MAX_DIAG_REFS]]
    if result.get("argument_id"):
        marks.append(f"diagnostic:argument:{result['argument_id']}")
    return tuple(marks)


MAX_ARGUMENT_CHARS = 1500
MAX_SOURCE_CHARS = 200  # judgement/1 external_reference limit
# How the owner may describe their point (judgement/1 suggested kinds). A suggestion
# only: Lucy classifies each element herself under the accepted CP9.5 rules, and her
# classification decides what (if anything) may move the numbers.
OWNER_KINDS = {
    "credible_observation": "New information (a report or source)",
    "owner_observation": "Something I've seen or know first-hand",
    "inference": "My reasoning from what we know",
    "subjective_judgement": "Another way to read the evidence",
}


def assessment_reserved_usd() -> Decimal:
    return pricing.reservation_amounts(pricing.ASSESSMENT_RESERVATION)[1]


@dataclass
class _Job:
    thread: threading.Thread | None = None
    result: dict = field(default_factory=dict)

    @property
    def done(self) -> bool:
        return self.thread is not None and not self.thread.is_alive()


class JudgementDesk:
    """``store`` is a :class:`InMemoryJudgementStore` (offline) or a callable
    ``(user_id, actor) -> repository`` (``PostgresJudgementRepository`` in production);
    ``provider`` the tool-free ``ASSESSMENT`` provider (an offline transport in the
    demonstration and tests; the live adapter only in the authorised runtime)."""

    def __init__(self, runtime, provider, *, store=None, run_in_thread: bool = True,
                 locks=None):  # fmt: skip
        self.rt = runtime
        self.provider = provider
        # the in-flight guard for paid attempts per argument (Stage 3): in-process here,
        # PostgreSQL session advisory locks in production (``locks.PgLocks``)
        from .locks import LocalLocks

        self.locks = locks if locks is not None else LocalLocks()
        self._stores: dict[int, InMemoryJudgementStore] = {}
        self._store = store
        self.run_in_thread = run_in_thread
        self._jobs: dict[tuple[str, str], _Job] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------- handles
    def _bind(self, owner: TrustedOwner, actor: str):
        if callable(self._store) and not isinstance(self._store, InMemoryJudgementStore):
            return self._store(owner.user_id, actor)
        store = self._store
        if store is None:  # one offline mirror per research repository
            repo = self.rt.repo_for(owner)
            store = self._stores.setdefault(id(repo), InMemoryJudgementStore(repo))
        return store.bind(owner.user_id, actor)

    def _handles(self, principal, owner):
        svc = ResearchService(self.rt.repo_for(owner))
        return (
            svc,
            OwnerCollaboration(principal, svc, self._bind(owner, "owner")),
            AssistantCollaboration(principal, svc, self._bind(owner, "assistant")),
        )

    @staticmethod
    def _anchor(run):
        approved = [r.seq for r in run.revisions if r.decision == "approved"]
        return max(approved) if approved else "original"

    def thread(self, principal, owner, run_id: str, *, create: bool = False) -> dict | None:
        """The active discussion on the run's current anchor (original research or the
        latest approved revision), or None (created on request)."""
        svc, own, _ = self._handles(principal, owner)
        run = svc.repo.get(run_id)
        anchor = self._anchor(run)
        want = ("original", None) if anchor == "original" else ("revision", anchor)
        for tid in reversed(own.threads_for_run(run_id)):
            v = own.read(tid)
            if (v["anchor"]["kind"], v["anchor"]["seq"]) == want and v["status"] == "active":
                return v
        if not create:
            return None
        # one deterministic key per run and anchor: concurrent first actions (two tabs,
        # two processes) open the same thread instead of two (Stage 3)
        key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"diski9:lucy:thread:{run_id}:{anchor}"))
        try:
            return own.open_thread(run_id, anchor=anchor, idempotency_key=key)
        except IdempotencyConflict:
            # a concurrent first action (another tab or process) opened it a moment ago
            # under the same key: use that thread (the database admitted exactly one)
            found = self.thread(principal, owner, run_id, create=False)
            if found is None:
                raise
            return found

    # ------------------------------------------------------------ challenge
    def challenge(
        self,
        principal,
        owner,
        run_id: str,
        text: str,
        *,
        target: dict | None = None,
        confirmed: bool,
        remaining_usd=None,
        kind: str | None = None,
        source: str | None = None,
    ) -> str:
        """The owner's challenge: record their argument, then Lucy's independent paid
        assessment (after the owner's confirmation). Returns ``started`` or a reason."""
        text = (text or "").strip()
        if not confirmed:
            return "not_confirmed"
        if not text:
            return "empty"
        if len(text) > MAX_ARGUMENT_CHARS:
            return "too_long"
        if kind is not None and kind not in OWNER_KINDS:
            return "invalid_kind"
        source = (source or "").strip() or None
        if source is not None and len(source) > MAX_SOURCE_CHARS:
            return "too_long"
        if remaining_usd is not None and Decimal(str(remaining_usd)) < assessment_reserved_usd():
            return "insufficient_allowance"
        key = (owner.user_id, run_id)
        with self._lock:
            job = self._jobs.get(key)
            if job is not None and not job.done:
                return "busy"
            job = _Job()
            self._jobs[key] = job

        def work():
            job.result = self._round(principal, owner, run_id, text, target, kind, source)

        job.thread = threading.Thread(target=work, name="lucy-assess", daemon=True)
        job.thread.start()
        if not self.run_in_thread:
            job.thread.join()
        return "started"

    def status(self, owner, run_id: str) -> dict | None:
        job = self._jobs.get((owner.user_id, run_id))
        if job is None:
            return None
        return {"running": True} if not job.done else {"running": False, **job.result}

    def _round(self, principal, owner, run_id, text, target, kind=None, source=None) -> dict:
        try:
            svc, own, asst = self._handles(principal, owner)
            t = self.thread(principal, owner, run_id, create=True)
            n = sum(1 for r in t["rounds"] if r["kind"] == "argument") + 1
            arg = {
                "kind": "argument",
                "id": f"A{n}",
                "target": target or {"general": True},
                "claim_summary": text[:300],
                "elements": [
                    {
                        "id": f"A{n}.e1",
                        "text": text,
                        "evidence_ids": [],
                        "premises": [],
                        # the owner's own description of the point (new information, an
                        # observation, reasoning, another reading); a suggestion only -
                        # Lucy classifies every element herself (judgement/1)
                        **({"suggested_kind": kind} if kind else {}),
                        # an owner-supplied source: recorded, never fetched (CP9.5-F)
                        **({"external_reference": source} if source else {}),
                    }
                ],
            }
            t = own.argue(
                t["thread_id"],
                arg,
                idempotency_key=str(uuid.uuid4()),
                expected_parent=t["last_hash"],
            )
            st = own.repo.load(t["thread_id"]).thread
            run = svc.repo.get(run_id)
            request = c2b.build_request(run, st, arg, f"S{n}")
            call = assess_once(self.rt, owner=owner, provider=self.provider, request=request)
            if call.status != "completed":
                return {"outcome": "refused", "reason": call.reason, "thread_id": t["thread_id"]}
            content, _notes = c2b.normalise(call.output, f"S{n}", arg["id"])
            try:
                t = asst.assess(
                    t["thread_id"],
                    content,
                    idempotency_key=str(uuid.uuid4()),
                    expected_parent=t["last_hash"],
                )
            except (sc.JudgementRejected, CollaborationError) as exc:
                return {
                    "outcome": "rejected",
                    "thread_id": t["thread_id"],
                    "rejection": rejection(exc),
                }
            return {  # Option B: never a formal revision (see _assess)
                "outcome": "assessed",
                "thread_id": t["thread_id"],
                "revision": None,
                "charged_usd": call.cap_relevant_usd,
            }
        except CollaborationError as exc:
            return {
                "outcome": "frozen" if "superseded" in str(exc) else "refused",
                "reason": str(exc),
            }

    # ------------------------------------------------------------ agreement
    def agree(self, principal, owner, run_id: str) -> dict:
        """The owner's agreement with the discussed scenario (an owner-only round)."""
        svc, own, _ = self._handles(principal, owner)
        t = self.thread(principal, owner, run_id, create=True)
        thread = own.repo.load(t["thread_id"]).thread
        snap = sc.current_snapshot(thread)
        # conditional positions are only ever agreed conditionally, naming every condition
        # (accepted F3 rule); otherwise the agreement is unconditional
        conds = sorted(open_conditions(t, snap))
        return own.agree(
            t["thread_id"],
            {
                "kind": "agreement",
                "snapshot_hash": snap["snapshot_hash"],
                "conditional": bool(conds),
                "condition_ids": conds,
            },
            idempotency_key=str(uuid.uuid4()),
            expected_parent=t["last_hash"],
        )

    # ------------------------------------------------ Stage 3: bound actions
    # Each takes claims already verified by ``confirm.verify`` and runs inside the
    # conversation guard (the caller holds it). They never read the thread's state at
    # click time as the state to act on: the token's displayed state is the parent.

    def record_argument(self, principal, owner, claims: dict, *, home: str, away: str) -> dict:
        """Record the owner's argument from the token's draft (``created`` or
        ``returned``), or refuse it as ``stale``."""
        from .challenges import argument_from

        draft = claims["draft"]
        svc, own, _ = self._handles(principal, owner)
        run = svc.repo.get(claims["run"])
        anchor = self._anchor(run)
        want = {"kind": "original", "seq": None} if anchor == "original" else \
            {"kind": "revision", "seq": anchor}  # fmt: skip
        if draft.get("run_id") != claims["run"] or (
            (draft.get("anchor") or {}).get("seq") != want["seq"]
        ):
            return {"outcome": "stale"}  # the research has been revised since
        t = self.thread(principal, owner, claims["run"], create=True)
        if claims.get("thr") and t["thread_id"] != claims["thr"]:
            return {"outcome": "stale"}
        stored = own.repo.load(t["thread_id"])
        existing = stored.round_for_key(claims["n"])
        if existing is not None:  # the same confirmation again: never a second round
            return {"outcome": "returned", "thread_id": t["thread_id"],
                    "argument_id": existing.content.get("id")}  # fmt: skip
        parent = claims.get("parent") if claims.get("thr") else t["last_hash"]
        if parent != t["last_hash"]:
            return {"outcome": "stale"}
        n = sum(1 for r in t["rounds"] if r["kind"] == "argument") + 1
        arg, _ = argument_from(draft, home=home, away=away, number=n)
        done: dict = {}
        try:
            t = own.argue(t["thread_id"], arg, idempotency_key=claims["n"],
                          expected_parent=parent, outcome=done)  # fmt: skip
        except CollaborationError as exc:
            if "superseded" in str(exc):
                return {"outcome": "frozen"}
            return {"outcome": "stale"}
        return {"outcome": "created" if done.get("created") else "returned",
                "thread_id": t["thread_id"], "argument_id": arg["id"]}  # fmt: skip

    def pending_argument(self, principal, owner, claims: dict) -> dict:
        """For a retry card: the bound argument if it is still the thread's last round
        and unanswered (``pending``), ``answered``, or ``stale``."""
        _, own, _ = self._handles(principal, owner)
        t = own.read(claims["thr"])
        rounds = t["rounds"]
        mine = [r for r in rounds if r["kind"] == "argument"
                and r["content"].get("id") == claims.get("arg")]  # fmt: skip
        if not mine or mine[-1]["round_hash"] != claims.get("parent"):
            return {"outcome": "stale"}
        if rounds[-1]["round_hash"] != claims["parent"]:
            return {"outcome": "answered", "thread_id": t["thread_id"]}
        return {"outcome": "pending", "thread_id": t["thread_id"], "argument_id": claims["arg"]}

    def accepted_position(self, principal, owner, run_id: str) -> dict | None:
        """Option B: the accepted part of Lucy's current assessment on the run's active
        discussion - ``{thread_id, snapshot_hash, values, anchor}`` (unconditional values
        only) - or None when nothing accepted changes her research (Your View's
        "research" source then stays the research itself)."""
        t = self.thread(principal, owner, run_id)
        if t is None:
            return None
        _, own, _ = self._handles(principal, owner)
        thread = own.repo.load(t["thread_id"]).thread
        acc = current.accepted(thread)
        if acc is None:
            return None
        vals = current.unconditional_values(acc["snapshot"])
        if not current.scope(current.unconditional_values(thread.initial_snapshot), vals):
            return None
        return {"thread_id": t["thread_id"], "snapshot_hash": acc["snapshot_hash"],
                "values": vals, "anchor": t.get("anchor")}  # fmt: skip

    def earlier_acceptances(self, principal, owner, run_ids, current_thread_id) -> list[dict]:
        """Option B (4A): accepted reassessments that are no longer part of Lucy's current
        assessment because new research or an approved revision replaced the anchor they
        were made on. They stay in history: ``[{run_id, thread_id, anchor, changes}]``."""
        _, own, _ = self._handles(principal, owner)
        out = []
        for run_id in run_ids:
            for tid in own.threads_for_run(run_id):
                if tid == current_thread_id:
                    continue
                thread = own.repo.load(tid).thread
                acc = current.accepted(thread)
                if acc is None:
                    continue
                changes = current.scope(current.unconditional_values(thread.initial_snapshot),
                                        current.unconditional_values(acc["snapshot"]))  # fmt: skip
                if changes:
                    anchor = own.read(tid).get("anchor")
                    out.append({"run_id": run_id, "thread_id": tid, "anchor": anchor,
                                "changes": changes})  # fmt: skip
        return out

    @staticmethod
    def acceptance_scope(thread) -> list[dict]:
        """Option B: what accepting now would change in Lucy's current assessment (every
        unconditional slot of the latest snapshot that differs from her accepted value)."""
        acc = current.accepted(thread)
        before = current.unconditional_values(acc["snapshot"] if acc else thread.initial_snapshot)
        return current.scope(before, current.unconditional_values(sc.current_snapshot(thread)))

    def agree_bound(self, principal, owner, claims: dict) -> dict:
        """The owner's agreement with exactly the snapshot shown (D6): the token's
        displayed parent and snapshot, its nonce as the idempotency key."""
        svc, own, _ = self._handles(principal, owner)
        t = own.read(claims["thr"])
        thread = own.repo.load(t["thread_id"]).thread
        snap = sc.current_snapshot(thread)
        if t["last_hash"] != claims["parent"] or snap["snapshot_hash"] != claims["snap"]:
            existing = own.repo.load(t["thread_id"]).round_for_key(claims["n"])
            if existing is not None:
                return {"outcome": "returned"}
            return {"outcome": "stale"}
        bound = (claims.get("x") or {}).get("digest")
        if bound is not None and bound != current.scope_digest(self.acceptance_scope(thread)):
            return {"outcome": "stale"}  # Option B: never accept more than was disclosed
        conds = sorted(open_conditions(t, snap))
        done: dict = {}
        try:
            own.agree(t["thread_id"], {"kind": "agreement", "snapshot_hash": claims["snap"],
                                       "conditional": bool(conds), "condition_ids": conds},
                      idempotency_key=claims["n"], expected_parent=claims["parent"],
                      outcome=done)  # fmt: skip
        except CollaborationError:
            return {"outcome": "stale"}
        return {"outcome": "created" if done.get("created") else "returned",
                "conditional": bool(conds)}  # fmt: skip

    def start_assessment(self, principal, owner, *, run_id: str, thread_id: str,
                         argument_id: str, lookup_id: str, remaining_usd=None,
                         on_done=None) -> str:  # fmt: skip
        """Start Lucy's paid assessment of one recorded, unanswered argument: ``started``,
        ``busy`` (an attempt for it is already in flight here) or
        ``insufficient_allowance``. Only the request that created the argument, or that
        won an authorised retry, calls this."""
        if remaining_usd is not None and Decimal(str(remaining_usd)) < assessment_reserved_usd():
            return "insufficient_allowance"
        key = (owner.user_id, run_id)
        with self._lock:
            job = self._jobs.get(key)
            if job is not None and not job.done:
                return "busy"
            job = _Job()
            self._jobs[key] = job

        def work():
            job.result = self._assess(principal, owner, run_id, thread_id, argument_id,
                                      lookup_id)  # fmt: skip
            if on_done is not None:
                try:
                    on_done(job.result)
                except Exception:  # noqa: BLE001 - the result stays readable via status
                    import logging

                    logging.getLogger(__name__).warning("lucy: assessment result not posted",
                                                        exc_info=True)  # fmt: skip

        job.thread = threading.Thread(target=work, name="lucy-assess", daemon=True)
        job.thread.start()
        if not self.run_in_thread:
            job.thread.join()
        return "started"

    def _assess(self, principal, owner, run_id, thread_id, argument_id, lookup_id) -> dict:
        """Under the argument's in-flight guard (one paid attempt per argument at a time,
        across processes): re-check it is unanswered, reserve once under the confirmation's
        ledger identifier, call, validate and append Lucy's assessment to that argument."""
        base = {"thread_id": thread_id, "argument_id": argument_id}
        with self.locks.hold(f"lucy-assess:{owner.user_id}:{thread_id}:{argument_id}") as got:
            if not got:
                return {"outcome": "busy", **base}
            try:
                svc, own, asst = self._handles(principal, owner)
                t = own.read(thread_id)
                last = t["rounds"][-1] if t["rounds"] else None
                if last is None or last["kind"] != "argument" or \
                        last["content"].get("id") != argument_id:  # fmt: skip
                    return {"outcome": "answered", **base}
                arg = last["content"]
                n = int(str(argument_id).lstrip("A") or 0)
                st = own.repo.load(thread_id).thread
                run = svc.repo.get(run_id)
                request = c2b.build_request(run, st, arg, f"S{n}")
                call = assess_once(self.rt, owner=owner, provider=self.provider,
                                   request=request, lookup_id=lookup_id)  # fmt: skip
                if call.status != "completed":
                    return {"outcome": "refused" if call.status == "refused" else "failed",
                            "reason": call.reason, "charged_usd": call.cap_relevant_usd,
                            **base}  # fmt: skip
                try:
                    content, _notes = c2b.normalise(call.output, f"S{n}", arg["id"])
                    before = _target_value(sc.current_snapshot(st), arg)
                    t = asst.assess(thread_id, content, idempotency_key=f"assess:{lookup_id}",
                                    expected_parent=t["last_hash"])  # fmt: skip
                except Exception as exc:  # noqa: BLE001 - classified, never raised further
                    if isinstance(exc, CollaborationError) and "superseded" in str(exc):
                        raise
                    why = rejection(exc)
                    log.warning("lucy: reassessment not accepted lookup=%s class=%s codes=%s "
                                "refs=%s", lookup_id, why["class"], ",".join(why["codes"]),
                                ",".join(why.get("refs") or ()) or "-")  # fmt: skip
                    return {"outcome": "rejected", "charged_usd": call.cap_relevant_usd,
                            "rejection": why, **base}  # fmt: skip
                # Option B: a reassessment never becomes a formal research revision; it
                # stays in the validated collaborative layer, and the owner's acceptance
                # (an agreement round) makes it part of Lucy's current assessment
                thread_now = own.repo.load(thread_id).thread
                revision, changes = None, []
                number = None
                after = _target_value(sc.current_snapshot(thread_now), arg)
                if before is not None and after is not None:
                    number = {
                        **(arg.get("target") or {}),
                        "before": str(before),
                        "after": str(after),
                        "suggested": arg.get("suggested_value"),
                    }
                return {"outcome": "assessed", "revision": revision,
                        "revision_changes": changes if revision is not None else [],
                        "number": number,
                        "charged_usd": call.cap_relevant_usd,
                        "assessment": {"outcome": OUTCOME_WORDS.get(content.get("outcome"),
                                                                    content.get("outcome")),
                                       "rationale": content.get("rationale")},
                        **base}  # fmt: skip
            except CollaborationError as exc:
                return {"outcome": "frozen" if "superseded" in str(exc) else "refused",
                        "reason": "thread", **base}  # fmt: skip

    # ----------------------------------------------------------------- view
    def view(self, principal, owner, run_id: str) -> dict | None:
        """The discussion as the workspace shows it, football first."""
        t = self.thread(principal, owner, run_id)
        if t is None:
            return None
        _, own, _ = self._handles(principal, owner)
        thread = own.repo.load(t["thread_id"]).thread
        snap = sc.current_snapshot(thread)
        rounds = []
        for r in t["rounds"]:
            c = r["content"]
            if r["kind"] == "argument":
                rounds.append({"who": "owner", "text": c["elements"][0]["text"],
                               "id": c.get("id"), "target": c.get("target"),
                               "suggested": c.get("suggested_value")})  # fmt: skip
            elif r["kind"] == "assessment":
                rounds.append(
                    {
                        "who": "lucy",
                        "outcome": OUTCOME_WORDS.get(c["outcome"], c["outcome"]),
                        "rationale": c.get("rationale"),
                        "uncertainty": c.get("uncertainty"),
                        "standings": [
                            STANDING_WORDS.get(e["standing"], e["standing"])
                            for e in c.get("element_assessments") or ()
                        ],
                        # the basis Lucy judged (element kinds): provenance for the card
                        "kinds": [e.get("kind") for e in c.get("element_assessments") or ()],
                        "conditions": [x.get("text") for x in c.get("conditions") or ()],
                    }
                )
        an = snap.get("analytics") or {}
        # The snapshot's ``finals`` is the scenario with every condition holding; with
        # conditional adjustments the discussed view itself is ``unconditional`` and each
        # conditional scenario is shown separately, never as the active result.
        texts = open_conditions(t, snap)
        unc = snap.get("unconditional")
        if unc:
            finals = unc.get("finals")
            probabilities = (an.get("unconditional") or {}).get("probabilities")
            all_conds = sorted({c for a in snap.get("active_layer") or ()
                                for c in a.get("condition_ids") or ()})  # fmt: skip
            conditional = [
                {
                    "conditions": all_conds,
                    "finals": snap.get("finals"),
                    "probabilities": (an.get("scenario") or {}).get("probabilities"),
                }
            ]
            for cs, ca in zip(snap.get("condition_scenarios") or (),
                              an.get("condition_scenarios") or (), strict=False):  # fmt: skip
                conditional.append({"conditions": list(cs.get("conditions_holding") or ()),
                                    "finals": cs.get("finals"),
                                    "probabilities": ca.get("probabilities")})  # fmt: skip
            for cs in conditional:
                cs["texts"] = [texts.get(c) or c for c in cs["conditions"]]
        else:
            finals = snap.get("finals")
            probabilities = (an.get("scenario") or {}).get("probabilities")
            conditional = []
        agreements = [r for r in t["rounds"] if r["kind"] == "agreement"]
        # Option B: the acceptance in force (latest agreement not withdrawn) and what an
        # acceptance of the current snapshot would change against it (every slot)
        acc = current.accepted(thread)
        anchor_values = current.unconditional_values(thread.initial_snapshot)
        accepted_values = (current.unconditional_values(acc["snapshot"]) if acc
                           else anchor_values)  # fmt: skip
        latest_values = current.unconditional_values(snap)
        agreed_current = acc is not None and acc["snapshot_hash"] == snap["snapshot_hash"]
        last = t["rounds"][-1] if t["rounds"] else None
        waiting = last if last is not None and last["kind"] == "argument" else None
        return {
            "thread_id": t["thread_id"],
            "status": t["status"],
            "anchor": t["anchor"],
            # the displayed authoritative state (Stage 3 cards bind it)
            "last_hash": t["last_hash"],
            "snapshot_hash": snap["snapshot_hash"],
            # an owner argument still waiting for Lucy's assessment (retry only)
            "awaiting_assessment": None
            if waiting is None
            else {
                "argument_id": waiting["content"].get("id"),
                "round_hash": waiting["round_hash"],
            },  # fmt: skip
            "rounds": rounds,
            # K-9 (CP9.7 Stage 2a): each discussed effect's earlier rounds, read from the
            # thread itself (no new storage)
            "effects": list(effect_history.histories(thread).values()),
            "active": [
                {
                    k: a.get(k)
                    for k in ("id", "category", "side", "value", "relation", "conditional")
                }
                for a in snap.get("active_layer") or ()
            ],
            "finals": finals,
            "probabilities": probabilities,
            "conditional": conditional,
            "agreed_current": agreed_current,
            "agreements": len(agreements),
            "anchor_values": anchor_values,
            "accepted": None
            if acc is None
            else {
                "seq": acc["seq"],
                "snapshot_hash": acc["snapshot_hash"],
                "values": accepted_values,
                "finals": current.unconditional_finals(acc["snapshot"]),
            },  # fmt: skip
            "latest_values": latest_values,
            # the acceptance scope of the current snapshot (empty: nothing to accept)
            "scope": current.scope(accepted_values, latest_values),
            "open_conditions": [
                {"id": k, "text": v} for k, v in sorted(open_conditions(t, snap).items())
            ],  # fmt: skip
        }


def _target_value(snap: dict, arg: dict) -> Decimal | None:
    """The unconditional value of the argument's target (category and side) in a
    scenario snapshot: what Lucy's assessment kept or changed (owner refinement R3)."""
    t = arg.get("target") or {}
    try:
        v = ((snap or {}).get("values") or {})[t["category"]][t["side"]]
        return Decimal(str(v)).quantize(Decimal("0.01"))
    except (KeyError, TypeError, ArithmeticError):
        return None


def open_conditions(thread_view: dict, snap: dict) -> dict:
    """The open conditions of the current scenario ``{id: text}``: those of conditional
    adjustments in the active layer and of Lucy's latest conditional agreement."""
    texts, last = {}, None
    for r in thread_view.get("rounds") or ():
        if r["kind"] == "assessment":
            last = r["content"]
            for c in last.get("conditions") or ():
                texts[c["id"]] = c.get("text")
    ids = {c for a in snap.get("active_layer") or () for c in (a.get("adj") or a).get(
        "condition_ids") or ()}  # fmt: skip
    if last is not None and last.get("outcome") == "conditional_agreement":
        ids |= {c["id"] for c in last.get("conditions") or ()}
    return {i: texts.get(i) for i in ids}


__all__ = [
    "SAFEGUARD_CODES",
    "diagnostic_marks",
    "rejection",
    "MESSAGES",
    "OWNER_KINDS",
    "open_conditions",
    "OUTCOME_WORDS",
    "JudgementDesk",
    "assessment_reserved_usd",
]
