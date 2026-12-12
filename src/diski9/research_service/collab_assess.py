"""Budgeted collaborative assessment call for C2b (CP9.5-C2b, P9-C2B-LIVE).

One paid model call that turns a C2b harness request (sealed research, the collaborative
thread so far and one owner argument) into a raw ``judgement/1`` assessment. It follows the
fact-check pattern exactly:

* the owner's research authorisation is checked before anything else and again
  immediately before dispatch (refusal there is settled ``not_sent``);
* a ``lookup`` reservation (``pricing.ASSESSMENT_RESERVATION``: 0.085) is committed under
  the per-owner lock on the authoritative ledger before any provider request (activity
  limits, monthly ceiling); since C3-M it is a ``usage_v2`` reservation of activity
  ``conversation``, settled at reported usage x 1.25 (full reservation if unknown);
* the request is tool-free (no web search, no research or football-data call), strict
  schema, ``store=false``;
* settlement happens at most once per ``lookup_id``.

The call writes nothing but ledger rows: no research run, revision, collaborative thread,
Your View, selection or portfolio is created or changed here (the harness keeps threads
in memory). Provider content is returned to the caller and never persisted by this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from diski9.match_research import budget
from diski9.match_research.lifecycle import LifecycleError, ResearchService
from diski9.match_research.provider import ProviderFailure
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    ASSESSMENT,
    DISCUSSION_PROBE,
    InputTooLarge,
    assess,
)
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
# the tool-free call profiles and their pre-charged reservations (pinned prices)
RESERVATIONS = {
    ASSESSMENT: pricing.ASSESSMENT_RESERVATION,
    DISCUSSION_PROBE: pricing.DISCUSSION_PROBE_RESERVATION,  # C3-L probes (P9-PT-C3L-AUTH)
}


@dataclass
class AssessmentCall:
    status: str  # completed, refused, failed
    output: dict | None = None  # the raw assessment (completed only)
    reason: str | None = None
    lookup_id: str | None = None
    charge_basis: str | None = None
    estimated_usd: str | None = None  # list-price estimate of this call
    cap_relevant_usd: str | None = None  # pre-charge plus any settled excess
    usage: dict | None = None
    telemetry: dict | None = None
    elapsed_s: float | None = None


def assess_once(
    rt: ResearchRuntime,
    *,
    owner: TrustedOwner,
    provider,
    request: dict,
    cancel: CancelToken | None = None,
    lookup_id: str | None = None,
) -> AssessmentCall:
    """One budgeted tool-free call (a collaborative assessment, or a C3-L discussion probe
    with the ``DISCUSSION_PROBE`` settings and their smaller reservation). Every refusal
    happens before any provider request; nothing is retried.

    ``lookup_id`` (CP9.6 Stage 3): a caller-chosen ledger identifier, derived from a
    confirmation's nonce. The ledger accepts one reservation per identifier for ever
    (checked under the per-owner lock), so a confirmation can reserve, and therefore
    dispatch, at most once, even after its first attempt settled or failed; a second
    attempt is refused ``already_used`` before any provider request."""
    require_runtime(rt, owner)
    cancel = cancel or CancelToken()
    cfg = getattr(provider, "cfg", None)
    if cfg not in RESERVATIONS:
        return AssessmentCall("refused", reason="provider_not_assessment_configured")
    units = RESERVATIONS[cfg]
    payload_size = len(request.get("instructions", "")) + len(request.get("input", ""))
    if payload_size > cfg.max_input_chars:
        return AssessmentCall("refused", reason="input_too_large")
    if cancel.cancelled:
        return AssessmentCall("refused", reason="cancelled")
    try:
        slot = rt.workers.acquire()
    except ProviderBusy:
        return AssessmentCall("refused", reason="provider_busy")
    try:
        repo = rt.repo_for(owner)
        require_repository_owner(repo, owner, check_authoriser(rt))
    except Exception:
        slot.release_unused()
        raise
    svc = ResearchService(repo)
    est, reserved = pricing.reservation_amounts(units)
    reservation = budget.Reservation("lookup", reserved, est, rt.clock(), rt.config,
                                     pricing.PRICING_VERSION, "openai", provider.model,
                                     dict(units), pricing.SAFETY_FACTOR,
                                     activity="conversation",
                                     charge_model=budget.USAGE_V2)  # fmt: skip
    lookup_id = lookup_id or str(uuid4())
    try:
        repo.reserve_lookup(lookup_id, reservation, user_id=owner.user_id,
                            assistant=ASSISTANT, reconcile=svc.seal_abandoned)  # fmt: skip
    except budget.BudgetRefused as exc:
        slot.release_unused()
        return AssessmentCall("refused", reason=exc.reason)
    except LifecycleError as exc:
        slot.release_unused()
        if "already used" in str(exc):  # this confirmation has already reserved once
            return AssessmentCall("refused", reason="already_used")
        raise
    except Exception:
        slot.release_unused()
        raise

    # --- no provider call above this line: the pre-charge is committed ---
    def call(h):
        authorise_before_dispatch(rt, owner)  # refusal here is settled not_sent
        return assess(provider, request["instructions"], request["input"], request["schema"],
                      handle=h)  # fmt: skip

    out = slot.run(call, deadline_s=cfg.deadline_s, cancel=cancel)
    h = out.handle
    usage = None
    if out.status == "completed":
        usage = out.value.usage or None
    elif out.status == "failed" and isinstance(out.error, ProviderFailure):
        usage = out.error.usage
    st = budget.settle(pricing, reserved, est, operation="lookup", sent=h.sent, usage=usage,
                       provider="openai", model=provider.model, lookup_id=lookup_id,
                       charge_model=reservation.charge_model)  # fmt: skip
    repo.settle_lookup(lookup_id, st, user_id=owner.user_id, assistant=ASSISTANT,
                       at=out.ended_at or rt.clock())  # fmt: skip
    common = {
        "lookup_id": lookup_id,
        "charge_basis": st.charge_basis,
        "estimated_usd": str(st.estimated_usd),
        # the whole cap-relevant charge of this call under its charge model
        "cap_relevant_usd": str(budget.lookup_reservation_cap(reservation) + st.cap_relevant_usd),
        "usage": usage,
    }
    if out.status != "completed":
        reason = (
            out.status
            if out.status in ("timeout", "cancelled")
            else (out.error.reason if isinstance(out.error, ProviderFailure) else "unexpected")
        )
        return AssessmentCall("failed", reason=reason, **common)
    return AssessmentCall("completed", output=out.value.output, telemetry=out.value.telemetry,
                          elapsed_s=out.value.elapsed_s, **common)  # fmt: skip


__all__ = ["AssessmentCall", "InputTooLarge", "assess_once"]
