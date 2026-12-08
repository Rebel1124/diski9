"""Full match investigation: reserve, call, validate, seal, settle (Phase 9 CP9.5-B).

Order of steps and who performs them (all inside this trusted server-side workflow):

1. market-free input preparation - ``football_tools.prepare_research`` on the read-only
   football store (no application database, prices, analytics or owner tools);
2. pre-send input budget check (no cost) and a bounded provider-worker slot;
3. reservation and run insert - one transaction under the per-owner budget lock
   (``ResearchService.start_reserved``); refused requests make no provider call;
4. provider execution - a supervised worker thread that receives only the methodology,
   research input, strict schema and web search;
5. validation (grounding required, exposure, timing) and sealing - pure
   ``match_research`` code in this process;
6. settlement - in the same transaction as finalisation, exactly once.

Post-seal analytics and the market reveal are separate trusted workflows. No automatic
retry: a retry is a new, owner-initiated request.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from diski9.football_tools.research_input import prepare_research
from diski9.match_research import budget, methodology, projection
from diski9.match_research.lifecycle import LifecycleError, ResearchService, Run
from diski9.match_research.provider import ObservedTiming, ProviderFailure, ProviderRequest
from diski9.match_research.schema import output_schema
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import InputTooLarge, classify
from diski9.research_providers.workers import CancelToken, ProviderBusy

from .settings import (
    ResearchRuntime,
    TrustedOwner,
    authorise_before_dispatch,
    check_authoriser,
    require_repository_owner,
    require_runtime,
)

ASSISTANT = "lucy"


@dataclass
class InvestigationResult:
    status: str  # completed, refused, unavailable
    run: Run | None = None
    reason: str | None = None
    detail: str = ""
    worker_status: str | None = None  # completed, failed, timeout, cancelled
    # CP9.5-E: the provider call's diagnostic usage telemetry when available (in memory
    # only, for evaluation reports; not part of the sealed record)
    telemetry: dict | None = None


def _reservation(rt: ResearchRuntime, kind: str, units: dict, model: str, *,
                 exclusive: bool = False) -> budget.Reservation:  # fmt: skip
    est, reserved = pricing.reservation_amounts(units)
    # U1: the wall-clock ``now`` (persisted as requested_at; abandonment is measured from
    # it) and the monotonic starting point of the local execution budget, taken together
    now, started = rt.clock(), rt.workers.monotonic()
    return budget.Reservation(kind, reserved, est, now, rt.config,
                              pricing.PRICING_VERSION, "openai", model, dict(units),
                              pricing.SAFETY_FACTOR, started_monotonic=started,
                              refuse_if_running=exclusive)  # fmt: skip


def investigate(
    rt: ResearchRuntime,
    *,
    owner: TrustedOwner,
    fixture_id: int,
    origin: str = "button",
    cancel: CancelToken | None = None,
    exclusive: bool = False,
) -> InvestigationResult:
    """One explicitly requested, fresh investigation (never replaced by reuse).

    ``exclusive`` (the CP9.5-C2a final execution gate, U3): refuse under the budget lock,
    before any reconciliation, if the owner has any running research row.

    The local execution budget (``rt.provider.cfg.deadline_s``) counts on a monotonic
    clock from the reservation (U1), so reservation processing, repository retrieval,
    worker setup and pre-dispatch authorisation all consume it, and no dispatch can be
    committed after it expires."""
    require_runtime(rt, owner)
    cancel = cancel or CancelToken()
    res, ctx = prepare_research(rt.store, fixture_id)
    if res.status != "ok":
        return InvestigationResult("unavailable", reason=res.reason)
    state = ctx.baseline.state
    research_input = res.data["research_input"]
    request = ProviderRequest(
        methodology=methodology.methodology_text(state),
        research_input=research_input,
        output_schema=output_schema(state),
        input_fingerprint=projection.fingerprint(research_input),
    )
    try:
        rt.provider.check_input(request)
    except InputTooLarge as exc:
        return InvestigationResult("refused", reason="input_too_large", detail=str(exc))
    if cancel.cancelled:
        return InvestigationResult("refused", reason="cancelled")
    try:
        slot = rt.workers.acquire()
    except ProviderBusy:
        return InvestigationResult("refused", reason="provider_busy")
    try:
        repo = rt.repo_for(owner)
        require_repository_owner(repo, owner, check_authoriser(rt))
    except Exception:
        slot.release_unused()
        raise
    svc = ResearchService(repo)
    reservation = _reservation(rt, "research", pricing.INVESTIGATION_RESERVATION,
                               rt.provider.model, exclusive=exclusive)  # fmt: skip
    try:
        run = svc.start_reserved(
            reservation=reservation, user_id=owner.user_id, assistant=ASSISTANT,
            origin=origin, context=ctx, research_input=research_input,
            provider=rt.provider.metadata(), requested_at=reservation.now,
        )  # fmt: skip
    except budget.BudgetRefused as exc:
        slot.release_unused()
        return InvestigationResult("refused", reason=exc.reason, detail=exc.detail)
    except Exception:
        slot.release_unused()
        raise

    # --- no provider call above this line: the reservation is committed ---
    def call(h):
        authorise_before_dispatch(rt, owner)  # C1: refusal is settled not_sent
        return rt.provider.research(request, handle=h)

    out = slot.run(call, deadline_s=rt.provider.cfg.deadline_s, cancel=cancel,
                   started_monotonic=reservation.started_monotonic)  # fmt: skip
    return _finish(rt, svc, run, reservation, out)


def _finish(rt, svc: ResearchService, run: Run, reservation, out) -> InvestigationResult:
    h = out.handle
    ended = out.ended_at or rt.clock()

    def settlement(usage):
        return budget.settle(pricing, reservation.reserved_usd, reservation.estimated_usd,
                             operation="research", sent=h.sent, usage=usage,
                             provider="openai", model=rt.provider.model)  # fmt: skip

    status = out.status
    if (status == "failed" and isinstance(out.error, ProviderFailure)
            and out.error.reason == "cancelled"):  # fmt: skip
        status = "cancelled"  # the call stopped itself on the cancellation request
    try:
        if status == "completed":
            result = out.value
            if result.timing is None:  # observed by the application around the call
                result = dataclasses.replace(
                    result, timing=ObservedTiming(h.sent_at, out.finished_at or ended)
                )
            final = svc.complete(run.id, result, completed_at=ended, require_grounding=True,
                                 settlement=settlement(result.usage or None))  # fmt: skip
        elif status == "failed":
            err = out.error
            failure = err if isinstance(err, ProviderFailure) else ProviderFailure(
                h.stage if h.stage in _STAGES else "request", classify(err))  # fmt: skip
            if failure.timing is None:
                failure.timing = ObservedTiming(h.sent_at, None, ended)
            final = svc.fail(run.id, failure, completed_at=ended,
                             settlement=settlement(failure.usage))  # fmt: skip
        elif status == "timeout":
            failure = ProviderFailure(h.stage if h.stage in _STAGES else "request", "timeout",
                                      elapsed_s=out.elapsed_s, searches=h.searches,
                                      timing=ObservedTiming(h.sent_at, None, ended))  # fmt: skip
            final = svc.fail(run.id, failure, completed_at=ended, settlement=settlement(None))
        else:  # cancelled
            usage = out.error.usage if isinstance(out.error, ProviderFailure) else None
            final = svc.cancel(run.id, completed_at=ended, settlement=settlement(usage),
                               observed=ObservedTiming(h.sent_at, None, ended),
                               usage=usage)  # fmt: skip
    except LifecycleError as exc:
        # finalised elsewhere (e.g. reconciled as abandoned): no overwrite, no duplicate
        return InvestigationResult("completed", svc.repo.get(run.id), "already_finalised",
                                   str(exc), out.status)  # fmt: skip
    return InvestigationResult("completed", final, worker_status=status,
                               telemetry=_telemetry(out))  # fmt: skip


def _telemetry(out) -> dict | None:
    t = (getattr(out.value, "telemetry", None) if out.status == "completed"
         else getattr(out.error, "telemetry", None))  # fmt: skip
    evidence = getattr(out.handle, "evidence", None)
    if evidence is None:
        return t
    # dispatch commitment (the settlement basis) kept apart from the observed call
    return dict(t or {}) | {"dispatch": evidence()}


_STAGES = ("request", "thinking", "searching", "writing", "awaiting_final", "parsing",
           "validating")  # fmt: skip


def reconcile_abandoned(rt: ResearchRuntime, *, owner: TrustedOwner) -> list[str]:
    """Maintenance: finalise this owner's abandoned runs (no provider call)."""
    if not isinstance(owner, TrustedOwner):
        raise TypeError("research needs a server-established TrustedOwner")
    repo = rt.repo_for(owner)
    svc = ResearchService(repo)
    # each abandoned run is charged its own sealed reservation (legacy rows: 0.60)
    return repo.reconcile_abandoned(rt.clock(), rt.config, user_id=owner.user_id,
                                    reconcile=svc.seal_abandoned)  # fmt: skip


def usage_summary(rt: ResearchRuntime, *, owner: TrustedOwner) -> dict:
    return rt.repo_for(owner).usage_summary(rt.clock(), rt.config, user_id=owner.user_id)


__all__ = ["InvestigationResult", "investigate", "reconcile_abandoned", "usage_summary"]
