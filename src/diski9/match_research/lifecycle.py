"""Research run lifecycle, sealing, market reveal and revisions (CP9.2-B).

States: ``running`` -> exactly one terminal state:

* ``succeeded``: an accepted numerical proposal (State A/B) or accepted qualitative
  research (State C);
* ``rejected``: research succeeded, the numerical proposal broke a rule (findings kept,
  rejected values kept only as non-actionable diagnostics);
* ``failed``: provider failure or structurally unusable output (no findings, no
  numbers; stage and reason code only);
* ``cancelled``.

Every terminal record is sealed (SHA-256 over the fields listed in ``SEALED_FIELDS``).
A seal proves record **integrity**, not analytical validity: a rejected run is sealed
and still never previewable, approvable or applicable (``actionable`` is False).

Market reveal (States A and B, owner clarification 3 Dec 2026): permitted once, after a
valid numerical proposal was sealed; it sets ``revealed_at`` and never touches the
sealed record. The original research never sees prices: State A is market-independent;
State B is market-anchored (only the derived market-implied estimated goals). State C,
rejected, failed and cancelled runs are never compared with the market. Revisions are
append-only, validated by the same rules, hash-chained to the seal, labelled when made
after the reveal, and need explicit approval by the run's own user. Approval never
applies anything: application to Your View is CP9.7.

``InMemoryRepository`` is the offline store; it enforces the same immutability the
CP9.2-C database triggers will. No persistence, retries or provider calls of its own.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Protocol
from uuid import uuid4

from . import methodology, policy, projection, sealing
from .contracts import ResearchContext, ResearchProposal
from .provider import ProviderFailure, ProviderRequest, ProviderResult, ResearchProvider
from .schema import output_schema
from .validation import Outcome, validate

STATUSES = ("running", "succeeded", "rejected", "failed", "cancelled")
TERMINAL = frozenset(STATUSES[1:])
RUN_SCHEMA = "match_research.run/1"
REVISION_SCHEMA = "match_research.revision/1"
# The fields of a terminal run record that participate in its seal. Not sealed:
# ``revealed_at`` (lifecycle metadata, set once after the seal) and the revisions
# (each sealed in its own hash chain). The research input itself is bound through
# ``input_fingerprint``.
SEALED_FIELDS = (
    "schema",
    "run_id",
    "user_id",
    "assistant",
    "origin",
    "fixture_id",
    "kickoff_at",
    "as_of",
    "baseline",
    "input_fingerprint",
    "methodology_version",
    "policy_version",
    "provider",
    "status",
    "outcome_kind",
    "reasons",
    "flags",
    "excluded",
    "findings",
    "proposal",
    "rejected_proposal_diagnostic",
    "failure",
    "timing",
    "usage",
)
REVISION_SEALED_FIELDS = (
    "schema",
    "run_id",
    "seq",
    "proposed_by_kind",
    "proposed_by",
    "reason",
    "proposal",
    "policy_version",
    "revised_after_reveal",
    "created_at",
)


class LifecycleError(RuntimeError):
    pass


class RevisionRejected(LifecycleError):
    def __init__(self, outcome: Outcome):
        self.outcome = outcome
        super().__init__("revision rejected: " + ", ".join(sorted(outcome.codes())))


@dataclass(frozen=True)
class Revision:
    run_id: str
    seq: int
    content: dict  # the sealed fields (REVISION_SEALED_FIELDS)
    proposal: ResearchProposal
    previous_hash: str
    revision_hash: str
    decision: str | None = None  # approved / declined, set once
    decided_by: str | None = None
    decided_at: datetime | None = None

    @property
    def revised_after_reveal(self) -> bool:
        return self.content["revised_after_reveal"]


@dataclass
class Run:
    id: str
    user_id: str
    assistant: str
    origin: str
    context: ResearchContext
    research_input: dict
    input_fingerprint: str
    methodology_version: str
    provider: dict
    requested_at: datetime
    status: str = "running"
    outcome: Outcome | None = None
    record: dict | None = None
    record_hash: str | None = None
    completed_at: datetime | None = None
    revealed_at: datetime | None = None
    revisions: list[Revision] = field(default_factory=list)

    @property
    def sealed(self) -> bool:
        return self.record_hash is not None

    @property
    def actionable(self) -> bool:
        """Only a succeeded State A/B run with an accepted numerical proposal."""
        return (
            self.status == "succeeded"
            and self.outcome is not None
            and self.outcome.kind == "proposal_accepted"
        )


class Repository(Protocol):
    def insert(self, run: Run) -> None: ...
    def get(self, run_id: str) -> Run: ...
    def update(self, run: Run) -> None: ...
    def running_for(self, user_id: str, assistant: str, fixture_id: int) -> Run | None: ...


class InMemoryRepository:
    """Offline store with the immutability rules of the future database."""

    def __init__(self):
        self._rows: dict[str, Run] = {}

    def insert(self, run: Run) -> None:
        if run.id in self._rows:
            raise LifecycleError("run already exists")
        self._rows[run.id] = copy.deepcopy(run)

    def get(self, run_id: str) -> Run:
        if run_id not in self._rows:
            raise LifecycleError(f"unknown run {run_id}")
        return copy.deepcopy(self._rows[run_id])

    def running_for(self, user_id, assistant, fixture_id):
        for r in self._rows.values():
            if (r.user_id, r.assistant, r.context.fixture_id, r.status) == (
                user_id,
                assistant,
                fixture_id,
                "running",
            ):
                return copy.deepcopy(r)
        return None

    def update(self, run: Run) -> None:
        old = self._rows.get(run.id)
        if old is None:
            raise LifecycleError(f"unknown run {run.id}")
        if old.status in TERMINAL:
            same = (
                old.status == run.status
                and old.record == run.record
                and old.record_hash == run.record_hash
                and old.research_input == run.research_input
                and old.completed_at == run.completed_at
            )
            if not same:
                raise LifecycleError("a terminal run record cannot be modified")
            if old.revealed_at is not None and run.revealed_at != old.revealed_at:
                raise LifecycleError("the market reveal time is set once")
            if len(run.revisions) < len(old.revisions):
                raise LifecycleError("revisions are append-only")
            for a, b in zip(old.revisions, run.revisions, strict=False):
                if (a.content, a.revision_hash, a.previous_hash) != (
                    b.content,
                    b.revision_hash,
                    b.previous_hash,
                ):
                    raise LifecycleError("an existing revision cannot be modified")
                if a.decision is not None and (a.decision, a.decided_by, a.decided_at) != (
                    b.decision,
                    b.decided_by,
                    b.decided_at,
                ):
                    raise LifecycleError("a revision decision is set once")
        elif run.revisions or run.revealed_at:
            raise LifecycleError("a running research has no revisions or reveal")
        self._rows[run.id] = copy.deepcopy(run)


@dataclass(frozen=True)
class CurrentProposal:
    source: str  # "original" or "revision"
    seq: int | None
    revised_after_reveal: bool
    proposal: ResearchProposal


def methodology_version(state: str) -> str:
    return sealing.digest(methodology.methodology_text(state))[:16]


class ResearchService:
    def __init__(self, repository: Repository):
        self.repo = repository

    # -------------------------------------------------------------- start and finish
    def start(
        self,
        *,
        user_id: str,
        assistant: str,
        origin: str,
        context: ResearchContext,
        research_input: dict,
        provider: dict,
        requested_at: datetime,
    ) -> Run:
        if origin not in ("button", "text", "voice"):
            raise LifecycleError(f"unknown origin {origin!r}")
        if requested_at >= context.kickoff_at or context.as_of >= context.kickoff_at:
            raise LifecycleError("research is pre-match only")
        if research_input.get("fixture", {}).get("fixture_id") != context.fixture_id:
            raise LifecycleError("research input does not belong to this fixture")
        if research_input.get("baseline", {}).get("state") != context.baseline.state:
            raise LifecycleError("research input baseline state does not match")
        projection.assert_market_free(research_input)
        if self.repo.running_for(user_id, assistant, context.fixture_id):
            raise LifecycleError("research for this fixture is already running")
        if any(k in str(provider).lower() for k in ("api_key", "secret", "token=")):
            raise LifecycleError("provider metadata must not contain credentials")
        run = Run(
            id=str(uuid4()),
            user_id=user_id,
            assistant=assistant,
            origin=origin,
            context=context,
            research_input=copy.deepcopy(research_input),
            input_fingerprint=projection.fingerprint(research_input),
            methodology_version=methodology_version(context.baseline.state),
            provider=dict(provider),
            requested_at=requested_at,
        )
        self.repo.insert(run)
        return self.repo.get(run.id)

    def execute(self, run_id: str, provider: ResearchProvider, *, completed_at: datetime) -> Run:
        """One provider call, then completion or failure. Never retried."""
        run = self._running(run_id)
        request = ProviderRequest(
            methodology=methodology.methodology_text(run.context.baseline.state),
            research_input=run.research_input,
            output_schema=output_schema(run.context.baseline.state),
            input_fingerprint=run.input_fingerprint,
        )
        try:
            result = provider.research(request)
        except ProviderFailure as failure:
            return self.fail(run_id, failure, completed_at=completed_at)
        return self.complete(run_id, result, completed_at=completed_at)

    def complete(self, run_id: str, result: ProviderResult, *, completed_at: datetime) -> Run:
        run = self._running(run_id)
        outcome = validate(result.output, run.context)
        status = {
            "proposal_accepted": "succeeded",
            "qualitative_accepted": "succeeded",
            "proposal_rejected": "rejected",
            "output_invalid": "failed",
        }[outcome.kind]
        failure = None
        if outcome.kind == "output_invalid":
            failure = {
                "stage": "validating",
                "reason": "schema",
                "reason_text": "the findings did not match the research contract",
                "codes": sorted(outcome.codes()),
            }
        return self._finish(run, status, outcome, completed_at, result.usage, failure)

    def fail(self, run_id: str, failure: ProviderFailure, *, completed_at: datetime) -> Run:
        run = self._running(run_id)
        outcome = Outcome.failed(failure.stage, failure.reason)
        return self._finish(run, "failed", outcome, completed_at, {}, failure.diagnostics())

    def cancel(self, run_id: str, *, completed_at: datetime) -> Run:
        run = self._running(run_id)
        outcome = Outcome.failed("request", "cancelled")
        diag = {"stage": "request", "reason": "cancelled", "reason_text": "cancelled"}
        return self._finish(run, "cancelled", outcome, completed_at, {}, diag)

    def _running(self, run_id: str) -> Run:
        run = self.repo.get(run_id)
        if run.status != "running":
            raise LifecycleError(f"run is already {run.status}; it cannot change")
        return run

    def _finish(self, run, status, outcome, completed_at, usage, failure) -> Run:
        b = run.context.baseline
        record = {
            "schema": RUN_SCHEMA,
            "run_id": run.id,
            "user_id": run.user_id,
            "assistant": run.assistant,
            "origin": run.origin,
            "fixture_id": run.context.fixture_id,
            "kickoff_at": run.context.kickoff_at,
            "as_of": run.context.as_of,
            "baseline": {
                "state": b.state,
                "source": b.source,
                "label": b.label,
                "estimated_goals": b.estimated_goals,
                "stamp": b.stamp,
                "information_cutoff": b.information_cutoff,
                "quality": b.quality,
                # the State B observation window end, only when present: legacy runs keep
                # the record shape (and seal) they were sealed with (P9-CP94A-WINDOW)
                **(
                    {"observation_window_end": b.observation_window_end}
                    if b.observation_window_end is not None
                    else {}
                ),
                # State A Goal Model provenance, only when recorded (P9-CP95-GMV-PROVENANCE):
                # runs sealed before CP9.5-A keep their record shape and seal
                **(
                    {"model_version": b.model_version, "model_params_hash": b.model_params_hash}
                    if b.model_version is not None
                    else {}
                ),
            },
            "input_fingerprint": run.input_fingerprint,
            "methodology_version": run.methodology_version,
            "policy_version": policy.POLICY_VERSION,
            "provider": run.provider,
            "status": status,
            "outcome_kind": outcome.kind,
            "reasons": outcome.reasons,
            "flags": outcome.flags,
            "excluded": outcome.excluded,
            "findings": outcome.findings,
            "proposal": outcome.proposal,
            # integrity of the record, not validity: kept for diagnosis, never actionable
            "rejected_proposal_diagnostic": (
                {"actionable": False, "proposal": outcome.rejected_proposal}
                if outcome.rejected_proposal is not None
                else None
            ),
            "failure": failure,
            "timing": {
                "requested_at": run.requested_at,
                "completed_at": completed_at,
                "elapsed_s": round((completed_at - run.requested_at).total_seconds(), 3),
            },
            "usage": usage or {},
        }
        record = sealing.plain(record)
        assert tuple(record) == SEALED_FIELDS
        run.status, run.outcome, run.completed_at = status, outcome, completed_at
        run.record, run.record_hash = record, sealing.digest(record)
        self.repo.update(run)
        return self.repo.get(run.id)

    # ------------------------------------------------------------------ market reveal
    def market_comparison_allowed(self, run_id: str) -> bool:
        run = self.repo.get(run_id)
        return run.context.baseline.state in ("A", "B") and run.sealed and run.actionable

    def reveal_market(self, run_id: str, *, at: datetime) -> Run:
        """Record that market prices were revealed after the sealed State A/B research.
        The comparison and EV themselves belong to later checkpoints (CP9.4)."""
        run = self.repo.get(run_id)
        if run.context.baseline.state not in ("A", "B"):
            raise LifecycleError("State C research has no numerical proposal to compare")
        if not (run.sealed and run.actionable):
            raise LifecycleError("market prices stay hidden until a valid proposal is sealed")
        if run.revealed_at is not None:
            raise LifecycleError("the market has already been revealed for this run")
        if at < run.completed_at:
            raise LifecycleError("the market is revealed only after the research is sealed")
        run.revealed_at = at
        self.repo.update(run)
        return self.repo.get(run_id)

    # ----------------------------------------------------------------------- revisions
    def propose_revision(
        self,
        run_id: str,
        raw_proposal,
        *,
        reason: str,
        proposed_by_kind: str,
        proposed_by: str,
        at: datetime,
    ) -> Revision:
        run = self.repo.get(run_id)
        if not run.actionable:
            raise LifecycleError("only a sealed, accepted numerical proposal can be revised")
        if proposed_by_kind not in ("assistant", "user"):
            raise LifecycleError("proposed_by_kind is assistant or user")
        if not reason.strip() or len(reason) > policy.MAX_RATIONALE:
            raise LifecycleError("a revision needs a reason (at most 1,000 characters)")
        if at <= run.completed_at:
            raise LifecycleError("a revision follows the sealed research")
        ctx = replace(run.context, as_of=at)
        outcome = validate(raw_proposal, ctx)
        if outcome.kind != "proposal_accepted":
            raise RevisionRejected(outcome)
        seq = len(run.revisions) + 1
        previous = run.revisions[-1].revision_hash if run.revisions else run.record_hash
        content = sealing.plain(
            {
                "schema": REVISION_SCHEMA,
                "run_id": run.id,
                "seq": seq,
                "proposed_by_kind": proposed_by_kind,
                "proposed_by": proposed_by,
                "reason": reason,
                "proposal": outcome.proposal,
                "policy_version": policy.POLICY_VERSION,
                "revised_after_reveal": run.revealed_at is not None,
                "created_at": at,
            }
        )
        assert tuple(content) == REVISION_SEALED_FIELDS
        rev = Revision(
            run.id, seq, content, outcome.proposal, previous, sealing.chain(previous, content)
        )
        run.revisions.append(rev)
        self.repo.update(run)
        return rev

    def decide_revision(
        self, run_id: str, seq: int, *, user_id: str, decision: str, at: datetime
    ) -> Revision:
        run = self.repo.get(run_id)
        if user_id != run.user_id:
            raise LifecycleError("only the owner of the research run can decide a revision")
        if decision not in ("approved", "declined"):
            raise LifecycleError("decision is approved or declined")
        if not 1 <= seq <= len(run.revisions):
            raise LifecycleError(f"unknown revision {seq}")
        rev = run.revisions[seq - 1]
        if rev.decision is not None:
            raise LifecycleError(f"revision {seq} was already {rev.decision}")
        run.revisions[seq - 1] = replace(rev, decision=decision, decided_by=user_id, decided_at=at)
        self.repo.update(run)
        return run.revisions[seq - 1]

    def current_proposal(self, run_id: str) -> CurrentProposal | None:
        """The latest approved revision, else the original accepted proposal. Applying
        it is a separate, explicit user action (CP9.7); nothing is applied here."""
        run = self.repo.get(run_id)
        if not run.actionable:
            return None
        for rev in reversed(run.revisions):
            if rev.decision == "approved":
                return CurrentProposal("revision", rev.seq, rev.revised_after_reveal, rev.proposal)
        return CurrentProposal("original", None, False, run.outcome.proposal)

    # -------------------------------------------------------------------- verification
    def verify(self, run_id: str) -> list[str]:
        """Integrity problems (empty when the record, input and revision chain verify)."""
        run = self.repo.get(run_id)
        problems = []
        if projection.fingerprint(run.research_input) != run.input_fingerprint:
            problems.append("research input does not match its fingerprint")
        if run.status not in TERMINAL:
            return problems + ["run is not sealed"]
        if sealing.digest(run.record) != run.record_hash:
            problems.append("run record does not match its seal")
        if run.record.get("input_fingerprint") != run.input_fingerprint:
            problems.append("sealed fingerprint does not match the run")
        previous = run.record_hash
        for rev in run.revisions:
            if rev.previous_hash != previous:
                problems.append(f"revision {rev.seq} is not linked to its predecessor")
            if sealing.chain(rev.previous_hash, rev.content) != rev.revision_hash:
                problems.append(f"revision {rev.seq} does not match its hash")
            if sealing.plain(rev.proposal) != rev.content["proposal"]:
                problems.append(f"revision {rev.seq} proposal differs from its sealed content")
            previous = rev.revision_hash
        return problems
