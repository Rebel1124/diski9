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
import dataclasses
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import uuid4

from . import budget, methodology, policy, projection, sealing
from . import summary as research_summary_contract
from .contracts import Reason, ResearchContext, ResearchProposal
from .grounding import Grounding
from .provider import (
    FakeProvider,
    ObservedTiming,
    ProviderFailure,
    ProviderRequest,
    ProviderResult,
    ResearchProvider,
)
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
# Optional sealed fields (CP9.5-B, D-5B-5): present only on runs that recorded them,
# covered by the digest when present; legacy records keep their exact shape.
# P9-C2A-RELIABILITY: ``recovery`` (recovered or refused recovery, with every repair) and
# ``invalid_output_diagnostic`` (digest and size of an invalid output; never its content)
OPTIONAL_SEALED_FIELDS = ("grounding", "market_exposure", "recovery", "invalid_output_diagnostic")
TIMING_FIELDS = ("requested_at", "completed_at", "elapsed_s")
OPTIONAL_TIMING_FIELDS = (
    "provider_request_started_at",
    "provider_response_received_at",
    "provider_ended_at",
)


def record_shape_problems(record: dict) -> list[str]:
    """Shape problems of a sealed run record: missing or unknown top-level fields,
    unknown timing fields, malformed optional metadata. Legacy records pass."""
    problems = []
    keys = set(record)
    missing = set(SEALED_FIELDS) - keys
    unknown = keys - set(SEALED_FIELDS) - set(OPTIONAL_SEALED_FIELDS)
    if missing:
        problems.append("sealed record is missing " + ", ".join(sorted(missing)))
    if unknown:
        problems.append("sealed record has unknown fields " + ", ".join(sorted(unknown)))
    timing = record.get("timing")
    if (
        not isinstance(timing, dict)
        or not set(TIMING_FIELDS) <= set(timing)
        or (set(timing) - set(TIMING_FIELDS) - set(OPTIONAL_TIMING_FIELDS))
    ):
        problems.append("sealed timing is malformed")
    if "grounding" in record:
        try:
            Grounding.from_record(record["grounding"])
        except (ValueError, TypeError):
            problems.append("sealed grounding metadata is malformed")
    if "market_exposure" in record:
        me = record["market_exposure"]
        if not isinstance(me, dict) or me.get("schema") != "match_research.market_exposure/1":
            problems.append("sealed market exposure metadata is malformed")
    if "recovery" in record:
        rc = record["recovery"]
        if (not isinstance(rc, dict) or rc.get("schema") != "match_research.recovery/1"
                or rc.get("status") not in ("recovered", "refused")):  # fmt: skip
            problems.append("sealed recovery record is malformed")
    if "invalid_output_diagnostic" in record:
        dg = record["invalid_output_diagnostic"]
        if not isinstance(dg, dict) or dg.get("actionable") is not False or "content" in dg:
            problems.append("sealed invalid-output diagnostic is malformed")
    return problems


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


def _original_grounding(run) -> tuple[Grounding | None, ObservedTiming | None]:
    """The sealed grounding and observed timing of the original call (None for legacy
    runs). Revisions are validated against the same complete metadata."""
    rec = run.record or {}
    grounding = Grounding.from_record(rec["grounding"]) if "grounding" in rec else None
    t = rec.get("timing") or {}
    observed = None
    if "provider_request_started_at" in t:
        parse = lambda v: datetime.fromisoformat(v) if v else None  # noqa: E731
        observed = ObservedTiming(
            parse(t.get("provider_request_started_at")),
            parse(t.get("provider_response_received_at")),
            parse(t.get("provider_ended_at")),
        )
    return grounding, observed


def _revision_guard(run, proposal, *, grounded: bool) -> list[Reason]:
    """Revisions adjust numbers; they never revive evidence the original excluded and,
    for grounded (production) runs, never add or change evidence (new evidence could
    not be grounded in the original provider call)."""
    out: list[Reason] = []
    excluded = {
        r["where"].split(".", 1)[1]
        for r in (run.record or {}).get("excluded", [])
        if str(r.get("where", "")).startswith("evidence.")
    }
    used = {ref for c in proposal.categories for f in c.effects for ref in f.evidence_ids}
    for ref in sorted(used & excluded):
        out.append(Reason("revision_revives_excluded_evidence", f"evidence.{ref}",
                          "the original research excluded this evidence"))  # fmt: skip
    if grounded:
        original = {e.id: sealing.plain(e) for e in run.outcome.proposal.evidence}
        for e in proposal.evidence:
            if original.get(e.id) != sealing.plain(e):
                out.append(Reason("revision_evidence_changed", f"evidence.{e.id}",
                                  "a revision of grounded research reuses the original "
                                  "evidence unchanged"))  # fmt: skip
    return out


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

    # CP9.5-B budget (production paid paths; all under the per-owner budget lock)
    def reserve_and_insert(self, run: Run, reservation, *, reconcile) -> None: ...
    def finish_with_settlement(self, run: Run, settlement, *, at: datetime) -> None: ...
    def reserve_lookup(self, lookup_id, reservation, *, user_id, assistant, reconcile): ...
    def settle_lookup(self, lookup_id, settlement, *, user_id, assistant, at) -> bool: ...
    # CP9.8 Stage B voice usage (``stt``/``tts`` rows; one ceiling)
    def reserve_voice(self, voice_id, reservation, *, user_id, assistant) -> None: ...
    def settle_voice(self, voice_id, settlement, *, user_id, assistant, at) -> bool: ...
    # CP9.8 K6: the owner's synthesis rows since an evaluation session started (read only)
    def tts_rows_since(self, since: datetime, *, user_id) -> list[dict]: ...
    def reconcile_abandoned(self, now, config, *, user_id, reconcile) -> list: ...
    def usage_summary(self, now: datetime, config, *, user_id) -> dict: ...
    def runs_for_fixture(self, user_id: str, assistant: str, fixture_id: int) -> list[Run]: ...
    def researched_fixtures(
        self, user_id: str, assistant: str, since: datetime
    ) -> dict[int, datetime]: ...


class InMemoryRepository:
    """Offline store with the immutability rules of the future database."""

    def __init__(self):
        self._rows: dict[str, Run] = {}
        self.ledger: list[dict] = []  # usage_ledger rows (offline mirror)
        self._lock = threading.RLock()  # the per-owner budget lock (single owner here)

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

    # ------------------------------------------------------------- CP9.5-B budget
    def _budget_state(self, user_id, r) -> budget.BudgetState:
        cfg, now = r.config, r.now
        per = budget.periods(now, cfg.timezone)
        mine = [x for x in self._rows.values() if x.user_id == user_id]
        rows = [x for x in self.ledger if x["user_id"] == user_id]
        running = [x for x in mine if x.status == "running"]
        settled = {x["units"].get("lookup_id") for x in rows
                   if x["units"].get("kind") == "settlement"}  # fmt: skip
        never_sent = {x["units"].get("lookup_id") for x in rows
                      if x["units"].get("kind") == "settlement"
                      and x["units"].get("charge_basis") == "not_sent"}  # fmt: skip
        return budget.BudgetState(
            month_cap_used=sum((x["cap_relevant_usd"] for x in rows
                                if per.month_start <= x["at"] < per.month_end), Decimal(0)),
            open_reserved=budget.open_reserved(x.provider for x in running),
            running_investigations=len(running),
            investigations_today=sum(per.day_start <= x.requested_at < per.day_end for x in mine),
            fact_checks_today=sum(x["operation"] == "lookup"
                                  and x["units"].get("kind") == "reservation"
                                  and per.day_start <= x["at"] < per.day_end for x in rows),
            inflight_fact_checks=sum(
                x["operation"] == "lookup" and x["units"].get("kind") == "reservation"
                and x["units"].get("lookup_id") not in settled
                and x["at"] > now - timedelta(seconds=cfg.fact_check_inflight_s)
                for x in rows
            ),
            open_lookup_reserved=sum((Decimal(x["units"]["reserved_usd"]) for x in rows
                                      if x["operation"] == "lookup"
                                      and x["units"].get("kind") == "reservation"
                                      and budget.is_usage_v2(x["units"])
                                      and x["units"].get("lookup_id") not in settled),
                                     Decimal(0)),
            conversation_lookups_today=sum(
                x["operation"] == "lookup" and x["units"].get("kind") == "reservation"
                and x["units"].get("activity") == "conversation"
                and per.day_start <= x["at"] < per.day_end for x in rows),
            # CP9.8 C3: reservations settled not_sent (never dispatched) are not counted
            recent_lookups=len(recent := sorted(
                x["at"] for x in rows if x["operation"] == "lookup"
                and x["units"].get("kind") == "reservation"
                and x["at"] > now - timedelta(seconds=cfg.runaway_window_s)
                and x["units"].get("lookup_id") not in never_sent)),
            recent_lookup_times=tuple(recent),
            open_voice_reservations=len(voice_open := [
                x for x in rows if x["operation"] in budget.VOICE_OPERATIONS
                and x["units"].get("kind") == "reservation"
                and x["units"].get("lookup_id") not in settled]),
            open_voice_reserved=sum((Decimal(x["units"]["reserved_usd"]) for x in voice_open),
                                    Decimal(0)),
        )  # fmt: skip

    def _sweep_lookups_locked(self, user_id, now, cfg) -> list[str]:
        """Settle unsettled usage_v2 lookup reservations older than the lookup abandon
        threshold at their full reservation (C3-M; precharge rows need no sweep)."""
        rows = [x for x in self.ledger if x["user_id"] == user_id]
        settled = {x["units"].get("lookup_id") for x in rows
                   if x["units"].get("kind") == "settlement"}  # fmt: skip
        due = [x for x in rows if x["operation"] in budget.RESERVED_OPERATIONS
               and x["units"].get("kind") == "reservation" and budget.is_usage_v2(x["units"])
               and x["units"].get("lookup_id") not in settled
               and (now - x["at"]).total_seconds() >= cfg.lookup_abandon_after_s]  # fmt: skip
        for x in due:
            st = budget.abandoned_lookup_settlement(x)
            self._ledger_row(user_id, x["assistant"], None, st.operation, st.provider, st.model,
                             st.ledger_units(), st.estimated_usd, st.safety_factor,
                             st.cap_relevant_usd, now)  # fmt: skip
        return [x["units"]["lookup_id"] for x in due]

    def _running_locked(self, user_id) -> list:
        return [x for x in self._rows.values() if x.user_id == user_id and x.status == "running"]

    def _reconcile_locked(self, user_id, now, cfg, reconcile) -> list[str]:
        running = self._running_locked(user_id)
        # every running row (due or not) is classified before anything changes, so an
        # unknown reservation anywhere in the owner's running set refuses with no partial
        # mutation, whichever operation triggered reconciliation (the PostgreSQL
        # repository classifies the same set and rolls back the same way)
        settlements = [(x, budget.abandoned_settlement(x.provider)) for x in running]
        done = []
        for x, settlement in settlements:
            if (now - x.requested_at).total_seconds() < cfg.abandon_after_s:
                continue
            run = reconcile(copy.deepcopy(x), now=now)
            self._finish_locked(run, settlement, now)
            done.append(x.id)
        return done

    def _refuse_if_running_locked(self, user_id, reservation) -> None:
        if getattr(reservation, "refuse_if_running", False) and self._running_locked(user_id):
            raise budget.BudgetRefused(
                "running_research_present",
                "an unresolved running research row exists for this owner; it needs separate "
                "review (nothing is reconciled automatically on this path)",
            )

    def _ledger_row(self, user_id, assistant, run_id, operation, provider, model, units,
                    est, sf, cap, at) -> None:  # fmt: skip
        self.ledger.append({
            "id": len(self.ledger) + 1, "at": at, "user_id": user_id, "assistant": assistant,
            "run_id": run_id, "operation": operation, "provider": provider, "model": model,
            "units": copy.deepcopy(units), "estimated_usd": budget.q6(est),
            "safety_factor": Decimal(sf), "cap_relevant_usd": budget.q6(cap),
            "basis": "estimated",
        })  # fmt: skip

    def _finish_locked(self, run, settlement, at) -> None:
        old = self._rows.get(run.id)
        if old is None or old.status != "running":
            raise LifecycleError("run is already terminal; it cannot change")
        self._rows[run.id] = copy.deepcopy(run)
        self._ledger_row(run.user_id, run.assistant, run.id, settlement.operation,
                         settlement.provider, settlement.model, settlement.ledger_units(),
                         settlement.estimated_usd, settlement.safety_factor,
                         settlement.cap_relevant_usd, at)  # fmt: skip

    def reserve_and_insert(self, run, reservation, *, reconcile) -> None:
        with self._lock:
            self._refuse_if_running_locked(run.user_id, reservation)
            self._reconcile_locked(run.user_id, reservation.now, reservation.config, reconcile)
            budget.check(self._budget_state(run.user_id, reservation), reservation)
            if self.running_for(run.user_id, run.assistant, run.context.fixture_id):
                raise LifecycleError("research for this fixture is already running")
            self.insert(run)

    def finish_with_settlement(self, run, settlement, *, at) -> None:
        with self._lock:
            self._finish_locked(run, settlement, at)

    def reserve_lookup(self, lookup_id, reservation, *, user_id, assistant, reconcile) -> None:
        with self._lock:
            if any(x["units"].get("lookup_id") == lookup_id for x in self.ledger):
                raise LifecycleError("fact-check identifier already used")
            self._reconcile_locked(user_id, reservation.now, reservation.config, reconcile)
            self._sweep_lookups_locked(user_id, reservation.now, reservation.config)
            budget.check(self._budget_state(user_id, reservation), reservation)
            units = budget.lookup_reservation_units(lookup_id, reservation)
            self._ledger_row(user_id, assistant, None, "lookup", reservation.provider,
                             reservation.model, units, reservation.estimated_usd,
                             reservation.safety_factor,
                             budget.lookup_reservation_cap(reservation),
                             reservation.now)  # fmt: skip

    def settle_lookup(self, lookup_id, settlement, *, user_id, assistant, at) -> bool:
        with self._lock:
            mine = [x for x in self.ledger if x["user_id"] == user_id
                    and x["units"].get("lookup_id") == lookup_id]  # fmt: skip
            res = [x for x in mine if x["units"].get("kind") == "reservation"]
            if not res:
                raise LifecycleError("no reservation for this fact-check")
            if any(x["units"].get("kind") == "settlement" for x in mine):
                return False  # idempotent: already settled
            budget.require_matching_charge_model(res[0]["units"], settlement)
            self._ledger_row(user_id, assistant, None, "lookup", settlement.provider,
                             settlement.model, settlement.ledger_units(),
                             settlement.estimated_usd, settlement.safety_factor,
                             settlement.cap_relevant_usd, at)  # fmt: skip
            return True

    # ------------------------------------------------- CP9.8 Stage B voice usage
    def reserve_voice(self, voice_id, reservation, *, user_id, assistant) -> None:
        """One voice reservation row (``stt`` or ``tts``) under the owner lock, after the
        abandoned sweep and the full budget check (the one monthly ceiling)."""
        if reservation.kind != budget.VOICE:
            raise LifecycleError("not a voice reservation")
        with self._lock:
            if any(x["units"].get("lookup_id") == voice_id for x in self.ledger):
                raise LifecycleError("voice reservation identifier already used")
            self._sweep_lookups_locked(user_id, reservation.now, reservation.config)
            budget.check(self._budget_state(user_id, reservation), reservation)
            self._ledger_row(user_id, assistant, None, reservation.voice_operation,
                             reservation.provider, reservation.model,
                             budget.lookup_reservation_units(voice_id, reservation),
                             reservation.estimated_usd, reservation.safety_factor,
                             Decimal(0), reservation.now)  # fmt: skip

    def settle_voice(self, voice_id, settlement, *, user_id, assistant, at) -> bool:
        """At most one settlement per voice reservation (False when already settled)."""
        with self._lock:
            mine = [x for x in self.ledger if x["user_id"] == user_id
                    and x["units"].get("lookup_id") == voice_id]  # fmt: skip
            res = [x for x in mine if x["units"].get("kind") == "reservation"]
            if not res or res[0]["operation"] not in budget.VOICE_OPERATIONS:
                raise LifecycleError("no voice reservation for this identifier")
            if settlement.operation != res[0]["operation"]:
                raise LifecycleError("a voice settlement must match its reservation")
            if any(x["units"].get("kind") == "settlement" for x in mine):
                return False  # idempotent: already settled (by the meter or the sweep)
            budget.require_matching_charge_model(res[0]["units"], settlement)
            self._ledger_row(user_id, assistant, None, settlement.operation,
                             settlement.provider, settlement.model, settlement.ledger_units(),
                             settlement.estimated_usd, settlement.safety_factor,
                             settlement.cap_relevant_usd, at)  # fmt: skip
            return True

    def tts_rows_since(self, since, *, user_id) -> list[dict]:
        """CP9.8 K6: this owner's synthesis reservations made since ``since`` and their
        settlements (read only)."""
        with self._lock:
            mine = [x for x in self.ledger if x["user_id"] == user_id
                    and x["operation"] == "tts"]  # fmt: skip
            ids = {x["units"].get("lookup_id") for x in mine
                   if x["units"].get("kind") == "reservation" and x["at"] >= since}  # fmt: skip
            return [copy.deepcopy(x) for x in mine if x["units"].get("lookup_id") in ids]

    def reconcile_abandoned(self, now, config, *, user_id, reconcile) -> list[str]:
        with self._lock:
            done = self._reconcile_locked(user_id, now, config, reconcile)
            self._sweep_lookups_locked(user_id, now, config)  # usage_v2 lookups (C3-M)
            return done

    def usage_summary(self, now, config, *, user_id) -> dict:
        with self._lock:
            running = [x.provider for x in self._rows.values()
                       if x.user_id == user_id and x.status == "running"]  # fmt: skip
            return summarise(
                [x for x in self.ledger if x["user_id"] == user_id], running, now, config
            )

    def researched_fixtures(self, user_id, assistant, since) -> dict[int, datetime]:
        out: dict[int, datetime] = {}
        with self._lock:
            for x in self._rows.values():
                if ((x.user_id, x.assistant) == (user_id, assistant) and x.status == "succeeded"
                        and x.sealed and x.completed_at and x.completed_at >= since):  # fmt: skip
                    f = x.context.fixture_id
                    out[f] = max(out.get(f, x.completed_at), x.completed_at)
        return out

    def runs_for_fixture(self, user_id, assistant, fixture_id) -> list[Run]:
        return [copy.deepcopy(x) for x in self._rows.values()
                if (x.user_id, x.assistant, x.context.fixture_id) == (user_id, assistant,
                                                                      fixture_id)]  # fmt: skip


def summarise(rows: list[dict], running: list[dict], now: datetime, config) -> dict:
    """Usage summary for one owner and month (application estimates, not invoices)."""
    per = budget.periods(now, config.timezone)
    month = [x for x in rows if per.month_start <= x["at"] < per.month_end]
    settle = [x for x in month if x["units"].get("kind") == "settlement"]
    by = lambda b: [x for x in settle if x["units"].get("charge_basis") == b]  # noqa: E731
    total = lambda xs, k: sum((Decimal(x[k]) for x in xs), Decimal(0))  # noqa: E731
    pre = [
        x
        for x in month
        if x["operation"] == "lookup"
        and x["units"].get("kind") == "reservation"
        and not budget.is_usage_v2(x["units"])
    ]
    # CP9.6 month-boundary review: an unsettled usage_v2 reservation counts as open in
    # every month until it settles (exactly as ``budget.check`` enforces it), so the
    # summary considers reservations of any age, not only this month's
    settled_ids = {x["units"].get("lookup_id") for x in rows
                   if x["units"].get("kind") == "settlement"}  # fmt: skip
    v2_open = [x for x in rows if x["operation"] in budget.RESERVED_OPERATIONS
               and x["units"].get("kind") == "reservation" and budget.is_usage_v2(x["units"])
               and x["units"].get("lookup_id") not in settled_ids]  # fmt: skip
    v2_open_usd = sum(
        (Decimal(x["units"]["reserved_usd"]) for x in v2_open if x["operation"] == "lookup"),
        Decimal(0),
    )
    voice_open = [x for x in v2_open if x["operation"] in budget.VOICE_OPERATIONS]
    voice_open_usd = sum((Decimal(x["units"]["reserved_usd"]) for x in voice_open), Decimal(0))
    voice_settled = [x for x in settle if x["operation"] in budget.VOICE_OPERATIONS]
    open_res = budget.open_reserved(running) + v2_open_usd + voice_open_usd  # sealed
    cap = total(month, "cap_relevant_usd")
    lookup_unreported = [x for x in by("unreported_reservation") if x["operation"] == "lookup"]
    research_unreported = [x for x in by("unreported_reservation") if x["operation"] == "research"]
    return {
        "basis": "application estimates priced from a versioned table x safety factor; "
        "not provider invoices; no hard provider billing ceiling is guaranteed",
        "month_start": per.month_start,
        "ceiling_usd": config.monthly_ceiling_usd,
        "settled_estimated_provider_usd": total(by("reported"), "estimated_usd"),
        "buffered_cap_relevant_usd": cap,
        "open_investigation_reservations": {
            "count": len(running),
            "usd": open_res - v2_open_usd - voice_open_usd,
        },
        "fact_check_precharges": {"count": len(pre), "usd": total(pre, "cap_relevant_usd")},
        "open_lookup_reservations": {"count": len(v2_open) - len(voice_open), "usd": v2_open_usd},
        # CP9.8 Stage B: voice recognition and synthesis (one ceiling with everything else)
        "voice": {
            "open_count": len(voice_open),
            "open_usd": voice_open_usd,
            "settled_count": len(voice_settled),
            "settled_cap_relevant_usd": total(voice_settled, "cap_relevant_usd"),
        },
        # best estimate of provider cost: every settlement's list estimate (reported usage,
        # else the reservation's); used by the estimate-based reconciliation (C3-M)
        "settled_estimated_all_usd": sum(
            (Decimal(x.get("estimated_usd") or 0) for x in settle), Decimal(0)
        ),
        "unreported_charged_at_reservation": {
            "investigations": len(research_unreported),
            "investigations_usd": total(research_unreported, "cap_relevant_usd"),
            "fact_checks": len(lookup_unreported),
        },
        "abandoned": {
            "count": len(by("abandoned")),
            "usd": total(by("abandoned"), "cap_relevant_usd"),
        },
        "exceeded_reservation": sum(bool(x["units"].get("exceeded_reservation")) for x in settle),
        "not_sent": len(by("not_sent")),
        "committed_usd": cap + open_res,
        "headroom_usd": config.monthly_ceiling_usd - cap - open_res,
        "alerts_reached": [str(a) for a in config.alert_levels_usd if cap + open_res >= a],
        # informational only (P9-CEILING-20): never a cutoff or an authorisation gate
        "review_point_usd": budget.MONTHLY_REVIEW_POINT_USD,
        "review_point_reached": budget.review_point_reached(cap + open_res),
    }


@dataclass(frozen=True)
class CurrentProposal:
    source: str  # "original" or "revision"
    seq: int | None
    revised_after_reveal: bool
    proposal: ResearchProposal


def cp95d_provenance(b) -> dict:
    """The sealed CP9.5-D baseline provenance of a ``research.stamp/2`` baseline."""
    out = {
        "stamp_contract": b.stamp_contract,
        "matchup": {
            "identity": list(b.matchup.identity),
            "since": b.matchup.since,
            "cause": b.matchup.cause,
            "marker": b.matchup.marker,
        },
    }
    if b.state == "B":
        out.update(
            freshness=b.freshness,
            snapshot_at=b.snapshot_at,
            fixture_changed=bool(b.fixture_changed),
            change_recorded_at=b.change_recorded_at,
            changed_fields=list(b.changed_fields or ()),
        )
    if b.state == "C":
        out["unavailable_code"] = b.unavailable_code
    return out


def methodology_version(state: str) -> str:
    return sealing.digest(methodology.methodology_text(state))[:16]


class ResearchService:
    def __init__(self, repository: Repository):
        self.repo = repository

    # -------------------------------------------------------------- start and finish
    def start(self, **kwargs) -> Run:
        run = self._new_run(**kwargs)
        if self.repo.running_for(run.user_id, run.assistant, run.context.fixture_id):
            raise LifecycleError("research for this fixture is already running")
        self.repo.insert(run)
        return self.repo.get(run.id)

    def _new_run(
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
        return run

    def start_reserved(self, *, reservation, **kwargs) -> Run:
        """``start`` for a paid production request (CP9.5-B): the run row is inserted
        as the budget reservation, atomically with the per-owner lock, abandoned-run
        reconciliation and limit checks (``budget.BudgetRefused`` when refused). No
        provider call may happen unless this returns."""
        run = self._new_run(**kwargs)
        run.provider = dict(run.provider) | budget.reservation_metadata(reservation)
        self.repo.reserve_and_insert(run, reservation, reconcile=self.seal_abandoned)
        return self.repo.get(run.id)

    def execute(self, run_id: str, provider: ResearchProvider, *, completed_at: datetime) -> Run:
        """One **offline** provider call, then completion or failure. Never retried.

        Unreserved: no budget reservation, settlement or authorisation happens here, so
        it accepts only the exact offline ``FakeProvider`` (scripted output, no client,
        no network; subclasses refused). It is how tests and examples seal synthetic runs
        on either repository. Paid research goes through ``research_service`` (reserved,
        authorised, settled); no unreserved path can reach a paid provider (CP9.5-C2a
        runtime safeguard correction, G2)."""
        if type(provider) is not FakeProvider:
            raise LifecycleError(
                "unreserved execution accepts only the offline FakeProvider; "
                "paid research must use the reserved research service"
            )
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

    def complete(
        self,
        run_id: str,
        result: ProviderResult,
        *,
        completed_at: datetime,
        require_grounding: bool = False,
        settlement=None,
    ) -> Run:
        """Validate and seal a provider result. ``require_grounding`` (production)
        substitutes ``Grounding.unavailable()`` when the provider supplied none, so an
        absent optional field never bypasses grounding."""
        run = self._running(run_id)
        grounding = result.grounding
        if grounding is None and require_grounding:
            grounding = Grounding.unavailable()
        outcome = validate(
            result.output, run.context, grounding=grounding, observed=result.timing, recover=True
        )
        status = {
            "proposal_accepted": "succeeded",
            "qualitative_accepted": "succeeded",
            "proposal_rejected": "rejected",
            "output_invalid": "failed",
        }[outcome.kind]
        failure = None
        diagnostic = None
        if outcome.kind == "output_invalid":
            # private, non-actionable: identifies the original response without storing it
            from .recovery import output_digest

            if grounding is not None and outcome.grounding is None:
                # the provider call's grounding is sealed for invalid runs too, so an
                # offline replay can check sources exactly as the live validator would
                outcome = dataclasses.replace(outcome, grounding=grounding.record([]))
            diagnostic = {
                "actionable": False,
                "output": output_digest(result.output),
                "retention": "content not stored; an operator-local copy exists only where "
                "an evaluation runner wrote one",
            }
            failure = {
                "stage": "validating",
                "reason": "schema",
                "reason_text": "the findings did not match the research contract",
                "codes": sorted(outcome.codes()),
            }
        return self._finish(
            run, status, outcome, completed_at, result.usage, failure,
            observed=result.timing, settlement=settlement, diagnostic=diagnostic,
        )  # fmt: skip

    def fail(
        self, run_id: str, failure: ProviderFailure, *, completed_at: datetime, settlement=None
    ) -> Run:
        run = self._running(run_id)
        outcome = Outcome.failed(failure.stage, failure.reason)
        return self._finish(
            run, "failed", outcome, completed_at, failure.usage or {}, failure.diagnostics(),
            observed=failure.timing, settlement=settlement,
        )  # fmt: skip

    def cancel(
        self,
        run_id: str,
        *,
        completed_at: datetime,
        settlement=None,
        observed: ObservedTiming | None = None,
        usage: dict | None = None,
    ) -> Run:
        run = self._running(run_id)
        outcome = Outcome.failed("request", "cancelled")
        diag = {"stage": "request", "reason": "cancelled", "reason_text": "cancelled"}
        return self._finish(
            run, "cancelled", outcome, completed_at, usage or {}, diag,
            observed=observed, settlement=settlement,
        )  # fmt: skip

    def seal_abandoned(self, run: Run, *, now: datetime) -> Run:
        """Seal a run abandoned by a stopped process (no provider call): ``failed`` /
        ``research_failed``, reason ``abandoned``. Persisted by the repository with
        its conservative settlement inside the reservation transaction."""
        if run.status != "running":
            raise LifecycleError("only a running run can be abandoned")
        failure = ProviderFailure("request", "abandoned")
        self._seal(run, "failed", Outcome.failed("request", "abandoned"), now, {},
                   failure.diagnostics())  # fmt: skip
        return run

    def _running(self, run_id: str) -> Run:
        run = self.repo.get(run_id)
        if run.status != "running":
            raise LifecycleError(f"run is already {run.status}; it cannot change")
        return run

    def _finish(
        self, run, status, outcome, completed_at, usage, failure, *, observed=None,
        settlement=None, diagnostic=None,
    ) -> Run:  # fmt: skip
        self._seal(run, status, outcome, completed_at, usage, failure, observed=observed,
                   diagnostic=diagnostic)  # fmt: skip
        if settlement is None:
            self.repo.update(run)
        else:
            self.repo.finish_with_settlement(run, settlement, at=completed_at)
        return self.repo.get(run.id)

    def _seal(self, run, status, outcome, completed_at, usage, failure, *, observed=None,
              diagnostic=None):  # fmt: skip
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
                # CP9.5-D identity provenance (research.stamp/2), only when recorded: runs
                # sealed before CP9.5-D keep their record shape and seal, and are never
                # given an identity they did not record
                **(cp95d_provenance(b) if b.matchup is not None else {}),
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
                # application-observed provider timing (CP9.5-B), only when recorded
                **(observed.record() if observed is not None else {}),
            },
            "usage": usage or {},
        }
        if outcome.grounding is not None:
            record["grounding"] = outcome.grounding
        if outcome.exposure is not None:
            record["market_exposure"] = outcome.exposure
        if outcome.recovery is not None:
            record["recovery"] = outcome.recovery
        if diagnostic is not None:
            record["invalid_output_diagnostic"] = diagnostic
        record = sealing.plain(record)
        assert tuple(k for k in record if k not in OPTIONAL_SEALED_FIELDS) == SEALED_FIELDS
        assert not record_shape_problems(record), record_shape_problems(record)
        run.status, run.outcome, run.completed_at = status, outcome, completed_at
        run.record, run.record_hash = record, sealing.digest(record)
        return run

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
        grounding, observed = _original_grounding(run)
        original = run.outcome.proposal if run.outcome is not None else None
        outcome = validate(
            raw_proposal, ctx, grounding=grounding, observed=observed,
            findings_mode="revision",
            findings_reference=getattr(original, "structured_findings", None),
        )  # fmt: skip
        if outcome.kind != "proposal_accepted":
            raise RevisionRejected(outcome)
        guard = _revision_guard(run, outcome.proposal, grounded=grounding is not None)
        if guard:
            raise RevisionRejected(
                Outcome("proposal_rejected", tuple(guard), outcome.flags, None, outcome.findings)
            )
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

    # ------------------------------------------------------------------------ summary
    def research_summary(self, run_id: str) -> dict:
        """The read-only ``research.summary/1`` (CP9.5-F2). The seal, input fingerprint
        and revision chain are verified first; when they do not verify, the summary is
        withheld (``authoritative: False``) and nothing from the record is presented.
        Writes nothing."""
        problems = self.verify(run_id)
        return research_summary_contract.build(self.repo.get(run_id), problems)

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
        problems += record_shape_problems(run.record)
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
