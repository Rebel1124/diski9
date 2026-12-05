"""Research reuse eligibility (Phase 9 CP9.5-B, D-5-9).

A sealed run may be **offered** as an option instead of new paid research. It is never a
silent replacement: ``investigate`` never consults reuse, and an explicit request for
fresh research always runs fresh research (within the budget and limits).

Fingerprint finding: the canonical research input carries its own top-level ``as_of``
(the research time), so the canonical ``input_fingerprint`` necessarily differs between
two runs at different times even when nothing material changed. The canonical
fingerprint and sealed integrity contract are not changed. Reuse instead compares a
separate **reuse-equivalence digest**: the SHA-256 of the complete canonical research
input with only the top-level ``as_of`` removed. Every other field - fixture, kickoff,
baseline view, information cutoff, stored-data freshness, form, positions,
head-to-head, the schedules as known at the research time, coverage - must be identical,
so any material change (a new result, a schedule change, a refreshed baseline) makes the
run ineligible.

Every candidate must pass all of: same authenticated owner and assistant; same fixture
and unchanged kickoff; the fixture currently eligible (pre-match, research input
buildable now); the same baseline state; identical sealed provenance (State A: Goal
Model version, parameter hash and stamp, so legacy runs without recorded provenance are
ineligible; State B: fit stamp, information cutoff and observation-window end; CP9.5-D:
the recorded matchup period, fresh/historical status, snapshot and fixture-change
disclosure, so runs sealed without a recorded matchup are ineligible); equal
reuse-equivalence digest; current methodology and policy versions; an accepted sealed
outcome (``proposal_accepted`` or State C ``qualitative_accepted``); production
grounding recorded and usable; integrity verification; completed at most six hours ago.
Six hours is a maximum window, not proof that outside information is still current.
Original warnings and provenance limitations travel with the candidate.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from diski9.football_tools.research_input import prepare_research
from diski9.match_research import policy, sealing
from diski9.match_research.grounding import Grounding
from diski9.match_research.lifecycle import (
    ResearchService,
    _original_grounding,
    methodology_version,
)
from diski9.match_research.validation import validate

from .settings import TrustedOwner

REUSE_WINDOW = timedelta(hours=6)
ASSISTANT = "lucy"
FRESHNESS_NOTE = (
    "Reusable for at most six hours; this is not proof that outside information is still "
    "current. Fresh research can still be requested."
)


# Volatile display metadata excluded from equivalence (CP9.5-D, P9-CP95D-REUSE): the age
# of a State B baseline's newest observation at the request time. It is fully determined
# by the research time (``as_of``, already excluded) and the observation window end, which
# stays in the digest; the material fresh/historical status, snapshot time, window,
# fixture-change disclosure and matchup provenance all stay in the digest.
VOLATILE_BASELINE_PATHS = (("baseline", "baseline_freshness", "age_hours_at_request"),)


def reuse_digest(research_input: dict) -> str:
    """Reuse-equivalence digest: the canonical input without its top-level ``as_of`` and
    the volatile baseline age (:data:`VOLATILE_BASELINE_PATHS`)."""
    data = copy.deepcopy(research_input)
    data.pop("as_of", None)
    for path in VOLATILE_BASELINE_PATHS:
        node = data
        for key in path[:-1]:
            node = node.get(key) if isinstance(node, dict) else None
        if isinstance(node, dict):
            node.pop(path[-1], None)
    return sealing.digest(data)


@dataclass
class ReuseResult:
    candidate: dict | None = None
    ineligible: list[tuple[str, list[str]]] = field(default_factory=list)
    reason: str | None = None  # why no candidate could be considered at all


def _provenance_problems(rec_baseline: dict, current) -> list[str]:
    out = []
    if rec_baseline.get("state") != current.state:
        return ["baseline_state_changed"]
    if current.state == "A":
        if rec_baseline.get("model_version") is None:
            return ["legacy_unverified_identity"]
        if (rec_baseline.get("model_version"), rec_baseline.get("model_params_hash"),
                rec_baseline.get("stamp")) != (current.model_version, current.model_params_hash,
                                               current.stamp):  # fmt: skip
            out.append("goal_model_provenance_changed")
    elif current.state == "B":
        cur = sealing.plain({"stamp": current.stamp, "cutoff": current.information_cutoff,
                             "end": current.observation_window_end})  # fmt: skip
        rec = {"stamp": rec_baseline.get("stamp"), "cutoff": rec_baseline.get("information_cutoff"),
               "end": rec_baseline.get("observation_window_end")}  # fmt: skip
        if cur != rec:
            out.append("market_fit_provenance_changed")
    out += _identity_problems(rec_baseline, current)
    return out


def _identity_problems(rec_baseline: dict, current) -> list[str]:
    """CP9.5-D (P9-CP95D-REUSE): reuse never crosses matchups, matchup periods, fresh and
    historical State B, different snapshots or a different fixture-change disclosure.
    A run sealed before CP9.5-D recorded no matchup, so it cannot establish that it
    belongs to the current period: it is not reusable (its record is unchanged)."""
    if current.matchup is None:
        return []
    if rec_baseline.get("stamp_contract") is None or rec_baseline.get("matchup") is None:
        return ["legacy_unverified_matchup"]
    from diski9.match_research.lifecycle import cp95d_provenance

    now = sealing.plain(cp95d_provenance(current))
    then = {k: rec_baseline.get(k) for k in now}
    out = []
    if then.get("stamp_contract") != now["stamp_contract"] or then.get("matchup") != now["matchup"]:
        out.append("matchup_period_changed")
    b_keys = ("freshness", "snapshot_at")
    if any(then.get(k) != now.get(k) for k in b_keys if k in now):
        out.append("baseline_freshness_changed")
    c_keys = ("fixture_changed", "change_recorded_at", "changed_fields")
    if any(then.get(k) != now.get(k) for k in c_keys if k in now):
        out.append("fixture_change_disclosure_changed")
    return out


def assess(run, svc: ResearchService, research_input: dict, ctx, now: datetime,
           owner: TrustedOwner) -> list[str]:  # fmt: skip
    """Reasons a sealed run is not reusable now (empty when eligible)."""
    why = []
    rec = run.record or {}
    if run.user_id != owner.user_id or run.assistant != ASSISTANT:
        return ["not_owner"]
    if run.status != "succeeded" or rec.get("outcome_kind") not in (
        "proposal_accepted", "qualitative_accepted"):  # fmt: skip
        return [f"not_accepted:{run.status}"]
    if svc.verify(run.id):
        return ["integrity"]
    if "grounding" not in rec:
        why.append("not_grounded")
    else:
        try:
            if not Grounding.from_record(rec["grounding"]).usable:
                why.append("not_grounded")
        except ValueError:
            why.append("integrity")
    if run.context.fixture_id != ctx.fixture_id or run.context.kickoff_at != ctx.kickoff_at:
        why.append("kickoff_changed")
    if now >= ctx.kickoff_at:
        why.append("after_kickoff")
    if run.completed_at is None or now - run.completed_at > REUSE_WINDOW:
        why.append("expired")
    why += _provenance_problems(rec.get("baseline", {}), ctx.baseline)
    if reuse_digest(run.research_input) != reuse_digest(research_input):
        why.append("inputs_changed")
    if run.methodology_version != methodology_version(ctx.baseline.state):
        why.append("methodology_changed")
    if rec.get("policy_version") != policy.POLICY_VERSION:
        why.append("policy_changed")
    why += revalidation_problems(run, now)
    return why


def revalidation_problems(run, now: datetime) -> list[str]:
    """Current reuse eligibility under the existing validator (CP9.5-B refinement).

    The sealed proposal is validated again with the run's **original** context (research
    cutoff, State B observation window, schedule-known and availability rules), its
    sealed grounding and provider timing, and the current policy, measuring only evidence
    age against ``now`` (``freshness_at``). Read-only: nothing is resealed, written or
    changed, and a run that becomes unsuitable for current reuse remains valid historical
    research. Eligible only when the current outcome still matches the sealed outcome,
    every previously usable finding is still usable and the exclusions are unchanged
    (excluded evidence never becomes eligible). State C has no adjustments, so evidence
    age cannot change its outcome; the six-hour maximum and freshness note still apply."""
    rec = run.record or {}
    if rec.get("proposal") is None:
        return []
    grounding, observed = _original_grounding(run)
    current = validate(rec["proposal"], run.context, grounding=grounding, observed=observed,
                       freshness_at=now)  # fmt: skip
    codes = sorted(current.codes())
    findings_then = {f["id"] for f in rec.get("findings", [])}
    findings_now = {f.id for f in current.findings}
    excluded_then = {(r["code"], r["where"]) for r in rec.get("excluded", [])}
    excluded_now = {(r.code, r.where) for r in current.excluded}
    if (current.kind != rec.get("outcome_kind") or not findings_then <= findings_now
            or excluded_now != excluded_then):  # fmt: skip
        return ["revalidation_failed"] + [f"revalidation:{c}" for c in codes]
    return []


def _qualifications(rec: dict) -> list[str]:
    q = sorted({f["code"] for f in rec.get("flags", [])})
    g = rec.get("grounding") or {}
    if g.get("metadata_status") == "partial":
        q.append("grounding_partial")
    q.append("grounding_completeness_not_guaranteed")
    q.append("claim_support_not_verified")
    return q


def reuse_candidate(rt, *, owner: TrustedOwner, fixture_id: int) -> ReuseResult:
    """The newest eligible sealed run for this owner and fixture, as an option."""
    if not isinstance(owner, TrustedOwner):
        raise TypeError("research needs a server-established TrustedOwner")
    res, ctx = prepare_research(rt.store, fixture_id)
    if res.status != "ok":
        return ReuseResult(reason=f"fixture_not_eligible:{res.reason}")
    repo = rt.repo_for(owner)
    svc = ResearchService(repo)
    now = rt.clock()
    out = ReuseResult()
    runs = sorted(repo.runs_for_fixture(owner.user_id, ASSISTANT, fixture_id),
                  key=lambda r: r.completed_at or r.requested_at, reverse=True)  # fmt: skip
    for run in runs:
        why = assess(run, svc, res.data["research_input"], ctx, now, owner)
        if why:
            out.ineligible.append((run.id, why))
            continue
        rec = run.record
        quals = _qualifications(rec)
        out.candidate = {
            "run_id": run.id,
            "outcome_kind": rec["outcome_kind"],
            "completed_at": run.completed_at,
            "age_minutes": round((now - run.completed_at).total_seconds() / 60, 1),
            "qualifications": quals,
            "flags": rec.get("flags", []),
            "excluded": rec.get("excluded", []),
            "market_exposure": rec.get("market_exposure"),
            "grounding_status": rec["grounding"]["metadata_status"],
            "baseline": rec["baseline"],
            "freshness_note": FRESHNESS_NOTE,
            "option_only": True,
            "fresh_research_available": True,
        }
        break
    return out


__all__ = [
    "REUSE_WINDOW",
    "ReuseResult",
    "assess",
    "reuse_candidate",
    "reuse_digest",
    "revalidation_problems",
]
