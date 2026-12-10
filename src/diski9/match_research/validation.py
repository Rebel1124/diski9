"""Deterministic validation of research output (CP9.2).

``validate(raw, context)`` parses and checks a research proposal. It never clamps,
rounds or corrects a value: an invalid numerical proposal is rejected with explicit
reasons (decision D4), while structurally sound factual findings stay available.

Outcome kinds:

* ``proposal_accepted``: State A/B, every rule satisfied; a deterministic preview is
  attached. The only actionable kind (application still needs the owner's explicit
  confirmation, CP9.7).
* ``qualitative_accepted``: State C, evidence and directions only, no numbers.
* ``proposal_rejected``: research succeeded but the numerical proposal (or a number
  in State C) broke a rule. Findings stay available for discussion; the rejected
  values are kept only as diagnostics and never previewed or applied.
* ``output_invalid``: the output is structurally unusable; nothing is kept.
* ``research_failed``: the research operation itself failed (provider, timeout);
  constructed by the caller with ``Outcome.failed``. No numbers.

What validation does not do: it cannot establish that a claim is true in the world or
that an adjustment is empirically right. It checks that each number is backed by
evidence of the required kind, recency, credibility and incorporation status, that
related evidence is not counted twice by structure, and that the arithmetic is valid.
Whether two declared effects are genuinely distinct footballing effects remains the
owner's judgement at review.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from decimal import Decimal

from . import calculation, exposure, leakage, policy, sealing
from . import findings as structured
from .contracts import (
    CategoryAssessment,
    Effect,
    EvidenceItem,
    Reason,
    ResearchContext,
    ResearchProposal,
    StructureError,
    parse_proposal_noted,
)
from .framework import CONTEXT_KEY, RESEARCH_KEYS, SIDES, limit, on_step
from .grounding import ANNOTATED, CONSULTED, Grounding

KINDS = (
    "proposal_accepted",
    "qualitative_accepted",
    "proposal_rejected",
    "output_invalid",
    "research_failed",
)


@dataclass(frozen=True)
class Outcome:
    kind: str
    reasons: tuple[Reason, ...] = ()
    flags: tuple[Reason, ...] = ()
    proposal: ResearchProposal | None = None  # accepted only
    findings: tuple[EvidenceItem, ...] = ()  # usable factual findings
    excluded: tuple[Reason, ...] = ()  # evidence withheld from findings, and why
    rejected_proposal: ResearchProposal | None = None  # diagnostics only, never actionable
    preview: calculation.Preview | None = None
    policy_version: str = policy.POLICY_VERSION
    # CP9.5-B audit metadata (sealed when present): graded market exposure, and the
    # grounding of the provider call (production research only)
    exposure: dict | None = None
    grounding: dict | None = None
    # P9-C2A-RELIABILITY: the recovery record (recovered or refused), sealed when present
    recovery: dict | None = None

    @property
    def actionable(self) -> bool:
        return self.kind == "proposal_accepted"

    def codes(self) -> set[str]:
        return {r.code for r in self.reasons}

    def flag_codes(self) -> set[str]:
        return {f.code for f in self.flags}

    @classmethod
    def failed(cls, stage: str, reason: str) -> Outcome:
        return cls("research_failed", (Reason(f"failed:{stage}", stage, reason),))


# ------------------------------------------------------------------ evidence assessment
def timing_class(baseline, first_public) -> str:
    """When evidence first became public relative to the baseline's information time.

    Evidence, not proof, in every case. Without an observation window (State A, or a
    legacy or degenerate State B window) the single cutoff applies as before: earlier
    is ``before``, at or after is ``after``. With a State B window whose newest
    observation is later than its oldest (P9-CP94A-WINDOW): earlier than the oldest is
    ``before``; from the oldest to the newest, both endpoints included, is ``within``;
    later than the newest is ``after``. Undated evidence is ``unknown``."""
    start = baseline.information_cutoff
    if not start or not first_public:
        return "unknown"
    end = baseline.observation_window_end
    if baseline.state == "B" and end is not None and end > start:
        if first_public < start:
            return "before"
        return "within" if first_public <= end else "after"
    return "before" if first_public < start else "after"


@dataclass
class ItemInfo:
    item: EvidenceItem
    # post_kickoff, published_after_analysis_cutoff, implausible_date, blocked_domain,
    # ungrounded_source, market_content
    excluded: str | None = None
    info_time: datetime | None = None  # most recent dated information
    first_public: datetime | None = None  # earliest publication or event date
    cutoff_relation: str = "unknown"  # before / within / after / unknown (evidence, not proof)
    tier: int = 4  # gating tier (the stricter of policy and stated)
    tier_sources: list[int] = field(default_factory=list)
    class_problem: str | None = None
    capped: list[str] = field(default_factory=list)  # reasons limiting it to Small
    # P9-C2A-R7-CONTRACT: why this item may not support any adjustment (still usable as
    # context, e.g. a forecast issued after the research time)
    inadmissible: str | None = None
    # sources that may support numbers: all sources (legacy, no grounding) or only
    # provider-reported consulted sources (CP9.5-B)
    support: list = field(default_factory=list)
    weak_provenance: bool = False  # annotation-only: context, never adjustment support

    @property
    def undated(self) -> bool:
        return self.info_time is None

    @property
    def unresolved_conflict(self) -> bool:
        return bool(self.item.conflicts_with) and not self.item.conflict_resolution

    def lines(self, max_tier: int) -> int:
        """Independent lines of reporting among sources at or above ``max_tier``.
        Sources relaying the same original report (``derived_from``) or sharing a
        domain count once: syndication and repeated quotes are not corroboration."""
        keys = set()
        for s, t in zip(self.support, self.tier_sources, strict=True):
            if t <= max_tier:
                keys.add((s.derived_from or "").strip().lower() or leakage.domain(s.url))
        return len(keys)


def _end_of_day(d, cap: datetime) -> datetime:
    return min(datetime.combine(d, time(23, 59, 59), tzinfo=cap.tzinfo), cap)


def _start_of_day(d, tz) -> datetime:
    return datetime.combine(d, time(0, 0), tzinfo=tz)


def _assess(
    e: EvidenceItem,
    ctx: ResearchContext,
    flags: list[Reason],
    grounding: Grounding | None = None,
    observed=None,
) -> ItemInfo:
    info = ItemInfo(e)
    tz = ctx.as_of.tzinfo
    published = [s.published_at for s in e.sources if s.published_at is not None]
    received = getattr(observed, "response_received_at", None)
    started = getattr(observed, "request_started_at", None)
    for s in e.sources:
        if s.published_at and s.published_at >= ctx.kickoff_at:
            info.excluded = "post_kickoff"
        elif s.published_at and s.published_at > ctx.as_of:
            # first available after the analysis cutoff (the research time): never usable,
            # whatever it describes (a new fixture, a rescheduling, team news)
            info.excluded = info.excluded or "published_after_analysis_cutoff"
        elif received is not None and s.published_at and s.published_at > received:
            # published after the application received the provider's answer
            info.excluded = info.excluded or "implausible_date"
        elif observed is None and s.published_at and s.published_at > s.retrieved_at:
            # legacy rule (no application-observed timing): unchanged
            info.excluded = info.excluded or "implausible_date"
        if observed is not None:
            # model-reported retrieval times are unverified diagnostics (D-5-5): they
            # never exclude otherwise eligible evidence
            if s.published_at and s.published_at > s.retrieved_at:
                flags.append(Reason("model_retrieved_at_inconsistent", f"evidence.{e.id}",
                                    "publication later than the model-reported retrieval "
                                    "time (unverified)"))  # fmt: skip
            if (
                started is not None
                and received is not None
                and not (
                    (started - timedelta(days=1)).date()
                    <= s.retrieved_at.date()
                    <= (received + timedelta(days=1)).date()
                )
            ):
                flags.append(Reason("model_retrieved_at_outside_request_window",
                                    f"evidence.{e.id}",
                                    "model-reported retrieval time outside the observed "
                                    "provider request window (unverified)"))  # fmt: skip
        if leakage.blocked(s.url):
            info.excluded = "blocked_domain"
    if grounding is None:
        info.support = list(e.sources)
    else:
        bases = [grounding.basis(s.url) for s in e.sources]
        info.support = [s for s, b in zip(e.sources, bases, strict=True) if b == CONSULTED]
        if e.sources and not info.support:
            if ANNOTATED in bases:
                info.weak_provenance = True
            else:
                info.excluded = info.excluded or "ungrounded_source"
    if e.event_date and e.event_date > ctx.kickoff_at.date() and not e.scheduled_event:
        info.excluded = info.excluded or "post_kickoff"
    # A past event date is information about when something happened; a future one
    # (a scheduled match, a forecast for match day) says nothing about how recent the
    # information is, so only publication dates count then.
    past_event = e.event_date if e.event_date and e.event_date <= ctx.as_of.date() else None
    times = list(published)
    if past_event:
        times.append(_end_of_day(past_event, ctx.as_of))
    info.info_time = max(times) if times else None
    firsts = list(published) + ([_start_of_day(past_event, tz)] if past_event else [])
    info.first_public = min(firsts) if firsts else None
    info.cutoff_relation = timing_class(ctx.baseline, info.first_public)

    # credibility: per source, claim-relative; gating uses the stricter of the policy
    # tier and the stated tier, so a stated upgrade is recorded but never relaxes a gate
    for s in info.support:
        t = policy.default_tier(s.publisher_type, e.claim_type)
        if any(
            leakage.domain(s.url) == d or leakage.domain(s.url).endswith("." + d)
            for d in policy.TIER4_DOMAINS
        ):
            t = 4
        info.tier_sources.append(t)
    best = min(info.tier_sources) if info.tier_sources else 4
    info.tier = max(best, e.credibility_tier)
    if e.credibility_tier != best and not e.credibility_note:
        flags.append(
            Reason(
                "credibility_note_missing",
                f"evidence.{e.id}",
                f"stated tier {e.credibility_tier}, policy tier {best}, no note",
            )
        )
    if e.credibility_tier < best:
        flags.append(
            Reason(
                "credibility_upgrade_not_applied",
                f"evidence.{e.id}",
                f"stated tier {e.credibility_tier} is above the policy tier {best}; "
                "governance uses the policy tier",
            )
        )

    # evidence-class consistency with the sources (D6)
    if e.evidence_class == "confirmed" and not (1 in info.tier_sources or info.lines(2) >= 2):
        info.class_problem = "confirmed needs a Tier 1 source or two independent Tier 2 sources"
    elif (
        e.evidence_class in ("confirmed", "credible_report")
        and info.tier_sources
        and min(info.tier_sources) == 4
    ):
        info.class_problem = "Tier 4 sources alone are at most speculative_or_conflicting"
    elif info.unresolved_conflict and e.evidence_class != "speculative_or_conflicting":
        info.class_problem = "conflicting evidence without a stated resolution"

    # conservative Small-band caps (D5)
    if e.baseline_incorporation == "uncertain":
        info.capped.append("baseline incorporation uncertain")
    if e.baseline_incorporation == "partially_reflected":
        # P9-C2A-R7-CONTRACT: conservative default for this checkpoint
        info.capped.append("baseline incorporation partial")
    if info.undated:
        info.capped.append("undated evidence")
    if ctx.baseline.state == "B" and info.cutoff_relation == "before":
        info.capped.append("State B evidence predating market-price capture")
    if ctx.baseline.state == "B" and info.cutoff_relation == "within":
        info.capped.append("State B evidence published within the market observation window")
    if ctx.baseline.state == "B" and e.baseline_incorporation == "reflected":
        # a relative correction of information the market has already priced
        info.capped.append("State B correction of information the market already reflects")
    return info


def _freshness(
    info: ItemInfo, key: str, ctx: ResearchContext, freshness_at: datetime | None = None
) -> str | None:
    """None if fresh or demonstrably applicable; otherwise a reason it cannot support."""
    e = info.item
    if e.claim_type == "weather":
        if not e.relevance_note:
            return "weather evidence must state the match location and kickoff"
        if (
            e.event_date is None
            or abs(
                _start_of_day(e.event_date, ctx.kickoff_at.tzinfo)
                - _start_of_day(ctx.kickoff_at.date(), ctx.kickoff_at.tzinfo)
            )
            > policy.WEATHER_KICKOFF_TOLERANCE
        ):
            return "weather evidence must concern the scheduled match day"
        window = policy.WEATHER_FRESHNESS
    else:
        window = policy.FRESHNESS[key]
    if (
        e.scheduled_event
        and e.event_date
        and (
            _start_of_day(e.event_date, ctx.kickoff_at.tzinfo)
            > ctx.kickoff_at + policy.SCHEDULE_LOOKAHEAD
        )
    ):
        return "scheduled fixture more than 14 days after kickoff"
    if window is None or info.undated:
        return None  # undated evidence is capped at Small instead
    if (freshness_at or ctx.as_of) - info.info_time <= window:
        return None
    if e.applicability_note:
        return None  # dated but demonstrably applicable
    return f"older than the {key} freshness guideline without an applicability note"


# --------------------------------------------------------------------------- governance
def _weather_admissibility(infos: dict, sf, ctx) -> None:
    """P9-C2A-R7-CONTRACT (observed timing only): weather evidence follows the forecast
    issue time: the structured weather section's (/1) or, with no such section (/2,
    P9-C2A-WEATHER), the item's latest stated source publication time. Unknown: capped at
    Small. After the research time: never adjustment support (it stays usable context)."""
    if sf is None:
        return
    wx = getattr(sf, "weather", None)
    for i in infos.values():
        if i.item.claim_type not in structured.WEATHER_EVIDENCE_TYPES:
            continue
        if wx is not None:  # /1: the structured weather section's issue time
            issued = wx.forecast_issued_at
        else:  # /2 (P9-C2A-WEATHER): the item's own sources' publication times
            known = [s.published_at for s in i.item.sources if s.published_at is not None]
            issued = max(known) if known else None
        if issued is None:
            i.capped.append("weather forecast issue time unknown")
        elif issued > ctx.as_of:
            i.inadmissible = "forecast issued after the research time"


def _unmet(info: ItemInfo, band: str) -> list[str]:
    """Conditions an item fails for supporting an adjustment in ``band``."""
    e, out = info.item, []
    cls = e.evidence_class
    if band == "small":
        if cls not in ("confirmed", "credible_report"):
            out.append(f"class {cls}")
        if info.tier > 3:
            out.append(f"tier {info.tier}")
        return out
    if info.capped:
        out.append("capped at Small: " + ", ".join(info.capped))
    if e.baseline_incorporation != "not_reflected":
        out.append(f"incorporation {e.baseline_incorporation}")
    need_impact = "high" if band == "exceptional" else "medium"
    if not policy.at_least(e.impact_confidence, need_impact):
        out.append(f"impact confidence {e.impact_confidence} (needs {need_impact})")
    if band == "moderate":
        ok = cls == "confirmed" or (
            cls == "credible_report" and (info.tier <= 2 or info.lines(3) >= 2)
        )
        if not ok:
            out.append(f"class {cls} / tier {info.tier} without corroboration")
    elif band == "substantial":
        ok = (cls == "confirmed" and e.fact_confidence == "high") or (
            cls == "credible_report" and info.lines(2) >= 2
        )
        if not ok:
            out.append(
                "needs confirmed with high fact confidence, or two independent Tier 1-2 reports"
            )
    elif band == "exceptional" and not (
        cls == "confirmed" and info.tier == 1 and e.fact_confidence == "high"
    ):
        out.append("needs confirmed Tier 1 evidence with high fact confidence")
    if band in ("substantial", "exceptional") and info.unresolved_conflict:
        out.append("unresolved conflicting evidence")
    return out


def _band_check(
    band: str | None,
    infos: list[ItemInfo],
    *,
    effect: Effect,
    proposal: ResearchProposal,
    key: str,
    where: str,
    code: str,
) -> list[Reason]:
    """Requirements for an adjustment (or an event group) of a given band."""
    if band is None:
        return []
    if band == "beyond_limits":
        return [Reason(code + ":beyond_limits", where, "larger than the 2.00 maximum band")]
    out = []
    if band == "exceptional":
        failing = {i.item.id: _unmet(i, band) for i in infos if _unmet(i, band)}
        if failing or not infos:
            out.append(
                Reason(
                    f"{code}:exceptional",
                    where,
                    "every supporting item must meet the Exceptional requirements: "
                    + "; ".join(f"{k}: {', '.join(v)}" for k, v in failing.items()),
                )
            )
    else:
        unmet = {i.item.id: _unmet(i, band) for i in infos}
        if not any(not v for v in unmet.values()):
            out.append(
                Reason(
                    f"{code}:{band}",
                    where,
                    "no supporting item qualifies: "
                    + "; ".join(f"{k}: {', '.join(v)}" for k, v in unmet.items()),
                )
            )
    if band in ("moderate", "substantial", "exceptional") and not effect.magnitude_basis:
        out.append(
            Reason("magnitude_basis_missing", where, f"a {band} adjustment needs a magnitude basis")
        )
    if policy.cites_ratings(effect.magnitude_basis, effect.incremental_justification):
        out.append(
            Reason(
                "ratings_as_adjustment_basis",
                where,
                "Power and Tempo ratings are already reflected in the baseline; they cannot be "
                "the basis of an adjustment (double counting)",
            )
        )
    if band == "exceptional":
        if key == CONTEXT_KEY:
            out.append(
                Reason("exceptional_in_section_b", where, "Match Context is limited to 1.00")
            )
        if not effect.exceptional_justification:
            out.append(
                Reason(
                    "exceptional_justification_missing",
                    where,
                    "an exceptional adjustment needs an explicit justification",
                )
            )
        if not proposal.exceptional:
            out.append(
                Reason(
                    "exceptional_not_declared",
                    where,
                    "the proposal must identify the exceptional adjustment",
                )
            )
    return out


# ------------------------------------------------------------------------- the pipeline
def validate(
    raw,
    ctx: ResearchContext,
    *,
    grounding: Grounding | None = None,
    observed=None,
    freshness_at: datetime | None = None,
    findings_mode: str = "required",
    findings_reference=None,
    recover: bool = False,
) -> Outcome:
    """Validate research output (see ``_validate``). ``recover`` (P9-C2A-RELIABILITY),
    fixed by trusted code and used for new research only: when the output is invalid or
    rejected solely because of individually invalid evidence and its dependent content,
    ``recovery.attempt`` excludes that evidence, removes or downgrades what depended on
    it, recalculates the values and accepts the result only if the full validator accepts
    it. Revisions never recover."""
    kw = dict(grounding=grounding, observed=observed, freshness_at=freshness_at,
              findings_mode=findings_mode, findings_reference=findings_reference)  # fmt: skip
    out = _validate(raw, ctx, **kw)
    if (
        not recover
        or findings_mode != "required"
        or out.kind
        not in (
            "output_invalid",
            "proposal_rejected",
        )
    ):
        return out
    from . import recovery

    return recovery.attempt(raw, out, lambda r: _validate(r, ctx, **kw))


def _validate(
    raw,
    ctx: ResearchContext,
    *,
    grounding: Grounding | None = None,
    observed=None,
    freshness_at: datetime | None = None,
    findings_mode: str = "required",
    findings_reference=None,
) -> Outcome:
    """``grounding`` (CP9.5-B): the provider call's grounding; None only for legacy and
    test providers (every source then counts as before). Production callers always
    pass one (``Grounding.unavailable()`` when the provider reported nothing), so an
    absent field can never bypass grounding. ``observed``: application-observed
    provider timing (``provider.ObservedTiming``); None keeps the legacy timing rules.
    ``freshness_at`` (CP9.5-B reuse refinement): measure evidence age for the freshness
    guidelines at this time instead of ``ctx.as_of``; every cutoff, exclusion, timing and
    schedule-known rule stays anchored at ``ctx.as_of``. None: unchanged behaviour.

    ``findings_mode`` (CP9.5-F1, P9-CP95F-F0 section 20.10) is fixed by trusted code,
    never by the output or a stored record: ``"required"`` (the default: new research,
    reuse revalidation, offline evaluation) makes ``structured_findings`` mandatory
    under the current contract (``policy.FINDINGS_REQUIRED``); ``"revision"`` (formal
    revisions) forbids them, because findings stay immutable, and checks adjustment
    coverage against ``findings_reference``, the original run's sealed findings (None
    for runs sealed before CP9.5-F1). A revision may repeat the original findings
    unchanged (the copy is dropped, not sealed again); changed findings, or findings on
    a revision of a run sealed without them (no backfill), are rejected."""
    if findings_mode not in ("required", "revision"):
        raise ValueError(f"unknown findings mode {findings_mode!r}")
    try:
        proposal, narrative_notes = parse_proposal_noted(raw)
    except StructureError as exc:
        return Outcome("output_invalid", reasons=exc.reasons)
    if (
        findings_mode == "revision"
        and proposal.structured_findings is not None
        and findings_reference is not None
        and sealing.plain(proposal.structured_findings) == sealing.plain(findings_reference)
    ):
        # an unchanged copy of the original findings: accepted and not sealed again
        # (findings stay immutable; any difference, or findings added to a run sealed
        # without them, is rejected below)
        proposal = replace(proposal, structured_findings=None)
    if (
        findings_mode == "required"
        and policy.FINDINGS_REQUIRED
        and proposal.structured_findings is None
    ):
        return Outcome(
            "output_invalid",
            reasons=(
                Reason(
                    "missing_field",
                    "proposal.structured_findings",
                    "structured findings are required under the current research contract",
                ),
            ),
        )

    reasons: list[Reason] = []
    flags: list[Reason] = list(narrative_notes)
    state = ctx.baseline.state
    if grounding is not None and not grounding.usable:
        # fail closed: no consulted-source metadata, no actionable result
        reasons.append(Reason("grounding_unavailable", "grounding", grounding.metadata_status))

    if ctx.as_of >= ctx.kickoff_at:
        reasons.append(Reason("research_after_kickoff", "context", "research is pre-match only"))
    if proposal.state != state:
        reasons.append(
            Reason(
                "baseline_mismatch",
                "proposal.state",
                f"proposal is State {proposal.state}, baseline is State {state}",
            )
        )

    infos = {e.id: _assess(e, ctx, flags, grounding, observed) for e in proposal.evidence}
    if observed is not None:
        _weather_admissibility(infos, proposal.structured_findings or findings_reference, ctx)
    exp = exposure.assess_proposal(proposal, state, grounding)
    for eid in exp.evidence_with_market_content:
        infos[eid].excluded = infos[eid].excluded or "market_content"
    reasons += exp.reasons
    for i in infos.values():
        if i.weak_provenance:
            flags.append(Reason("annotation_only_provenance", f"evidence.{i.item.id}",
                                "sources only in citation annotations: context, not "
                                "adjustment support"))  # fmt: skip
    excluded = [
        Reason(i.excluded, f"evidence.{i.item.id}", "withheld from findings")
        for i in infos.values()
        if i.excluded
    ]
    for i in infos.values():
        if i.excluded == "post_kickoff":
            flags.append(
                Reason(
                    "post_match_information_found",
                    f"evidence.{i.item.id}",
                    "information dated at or after kickoff",
                )
            )
        if i.class_problem:
            flags.append(
                Reason("class_inconsistent_with_sources", f"evidence.{i.item.id}", i.class_problem)
            )
        if (
            i.item.baseline_incorporation == "partially_reflected"
            and not (i.item.incorporation_basis or "").strip()
        ):
            reasons.append(
                Reason(
                    "incorporation_basis_missing",
                    f"evidence.{i.item.id}",
                    "partially_reflected needs a basis naming what the baseline already "
                    "captures and what is incremental",
                )
            )
        if i.item.baseline_incorporation == "not_reflected" and i.cutoff_relation == "before":
            flags.append(
                Reason(
                    "incorporation_contrary_to_dates",
                    f"evidence.{i.item.id}",
                    "dated before the baseline cutoff but stated not reflected",
                )
            )

    # per category: values, steps, limits, zero reasons, directions, effect sums
    numeric = state in ("A", "B") and proposal.state == state
    values_ok = numeric
    for c in proposal.categories:
        where = f"categories.{c.key}"
        if state == "C" or proposal.state == "C":
            if c.home is not None or c.away is not None or c.effects:
                reasons.append(
                    Reason(
                        "numbers_in_state_c",
                        where,
                        "State C research is qualitative: no adjustments",
                    )
                )
            continue
        for s in SIDES:
            v = c.value(s)
            if v is None:
                reasons.append(
                    Reason("numbers_missing", f"{where}.{s}", "States A and B need all ten values")
                )
                values_ok = False
                continue
            if abs(v) > limit(c.key):
                reasons.append(
                    Reason(
                        "outside_category_limit", f"{where}.{s}", f"{v} exceeds +/-{limit(c.key)}"
                    )
                )
                values_ok = False
            if not on_step(v):
                reasons.append(Reason("off_step", f"{where}.{s}", f"{v} is not a multiple of 0.05"))
                values_ok = False
            zr = c.zero_reason_home if s == "home" else c.zero_reason_away
            d = c.direction_home if s == "home" else c.direction_away
            if v == 0:
                if zr is None:
                    reasons.append(
                        Reason("zero_without_reason", f"{where}.{s}", "a 0.00 value needs a reason")
                    )
            else:
                if zr is not None:
                    reasons.append(
                        Reason(
                            "zero_reason_on_nonzero",
                            f"{where}.{s}",
                            "zero reason given for a non-zero value",
                        )
                    )
                if d != ("up" if v > 0 else "down"):
                    reasons.append(
                        Reason(
                            "direction_mismatch", f"{where}.{s}", f"direction {d} contradicts {v}"
                        )
                    )
            total = sum((f.value for f in c.effects if f.side == s), Decimal(0))
            if total != v:
                reasons.append(
                    Reason(
                        "effects_do_not_sum", f"{where}.{s}", f"effects total {total}, value {v}"
                    )
                )
        for i, f in enumerate(c.effects):
            reasons += _effect_checks(
                c, f, f"{where}.effects[{i}]", infos, proposal, ctx, freshness_at
            )

    # cross-category double counting: per event and team (D8)
    if numeric:
        reasons += _event_groups(proposal, infos, state)
        if state == "B":
            for c in proposal.categories:
                for f in c.effects:
                    cited = [infos[r] for r in f.evidence_ids]
                    if (
                        f.market_assessment == "overcompensated"
                        and cited
                        and all(i.cutoff_relation == "after" for i in cited)
                    ):
                        flags.append(
                            Reason(
                                "market_assessment_contrary_to_timing",
                                f"categories.{c.key}",
                                "overcompensation claimed for information published after the "
                                "market-price capture",
                            )
                        )

    # exceptional declaration consistency
    if (
        numeric
        and proposal.exceptional
        and not any(
            policy.band(abs(f.value)) == "exceptional"
            for c in proposal.categories
            for f in c.effects
        )
        and not any(r.code.endswith(":exceptional") for r in reasons)
    ):
        flags.append(
            Reason(
                "exceptional_flag_unused",
                "proposal.exceptional",
                "declared exceptional but no exceptional adjustment found",
            )
        )

    # structured findings (CP9.5-F1): descriptive, never a calculation input
    sf = proposal.structured_findings
    if findings_mode == "required" and sf is not None:
        r, fl = structured.check_findings(
            sf, proposal, ctx, infos, state, Reason, observed=observed
        )
        reasons += r
        flags += fl
        r, fl = structured.check_alignment(sf, proposal, state, Reason)
        reasons += r
        flags += fl
    elif findings_mode == "revision":
        if sf is not None:
            reasons.append(
                Reason(
                    "structured_findings_in_revision",
                    "proposal.structured_findings",
                    "revisions adjust numbers; the original structured findings stay immutable "
                    "(omit them, or repeat them unchanged)",
                )
            )
        if findings_reference is not None:
            # The original coverage records what the sealed research investigated; it
            # never limits a revision the existing revision contract permits (a later
            # reassessment of the same evidence). Departures are flagged, not rejected;
            # evidence, grounding, freshness, band, double-counting, market and revision
            # guard rules apply unchanged (F1 refinement, P9-CP95F-F1-REFINE).
            flags += structured.revision_departures(findings_reference, proposal, state, Reason)

    # final estimated goals: mathematically valid scenario (never clipped)
    preview = None
    if values_ok:
        sides = calculation.finals(ctx.baseline.estimated_goals, proposal.values())
        for s, p in sides.items():
            if not calculation.in_range(p.final):
                reasons.append(
                    Reason(
                        "final_outside_0_10",
                        f"final.{s}",
                        f"{p.base} + adjustments = {p.final}, outside 0-10",
                    )
                )
        flags += _aggregate_flags(proposal)

    flags += exp.flags
    audit = {
        # the exposure audit is sealed for production (grounded) runs and whenever
        # anything was detected; other runs keep the CP9.2 record shape
        "exposure": exp.record() if grounding is not None or exp.action != "none" else None,
        "grounding": None
        if grounding is None
        else grounding.record(_grounding_bases(grounding, proposal.evidence)),
    }
    findings = tuple(i.item for i in infos.values() if not i.excluded)
    if reasons:
        return Outcome(
            "proposal_rejected",
            tuple(reasons),
            tuple(flags),
            None,
            findings,
            tuple(excluded),
            proposal,
            **audit,
        )
    if state == "C":
        return Outcome(
            "qualitative_accepted",
            (),
            tuple(flags),
            proposal,
            findings,
            tuple(excluded),
            **audit,
        )
    preview = calculation.preview(ctx.baseline, proposal.values())
    return Outcome(
        "proposal_accepted",
        (),
        tuple(flags),
        proposal,
        findings,
        tuple(excluded),
        None,
        preview,
        **audit,
    )


def _effect_checks(
    c: CategoryAssessment,
    f: Effect,
    where: str,
    infos: dict,
    proposal: ResearchProposal,
    ctx: ResearchContext,
    freshness_at: datetime | None = None,
) -> list[Reason]:
    out: list[Reason] = []
    if f.value == 0:
        out.append(Reason("zero_effect", where, "an effect must be non-zero"))
        return out
    if abs(f.value) > limit(c.key):
        out.append(
            Reason("effect_outside_category_limit", where, f"{f.value} exceeds +/-{limit(c.key)}")
        )
    if not on_step(f.value):
        out.append(Reason("off_step", where, f"{f.value} is not a multiple of 0.05"))
    if f.relation == "distinct_incremental" and not f.distinct_effect:
        out.append(
            Reason(
                "distinct_effect_missing",
                where,
                "an additional effect must say what is genuinely distinct",
            )
        )
    state = ctx.baseline.state
    relative = state == "B" and f.market_assessment in ("undercompensated", "overcompensated")
    if state == "A" and (f.market_assessment or f.market_rationale):
        out.append(
            Reason(
                "market_assessment_in_state_a",
                where,
                "State A adjustments are incremental to the model, not market corrections",
            )
        )
    if state == "B":
        if f.market_assessment is None:
            out.append(
                Reason(
                    "market_assessment_missing",
                    where,
                    "a State B adjustment must state whether the market under- or "
                    "overcompensated for the information",
                )
            )
        elif not relative:
            out.append(
                Reason(
                    "market_assessment_requires_zero",
                    where,
                    f"market assessed as {f.market_assessment}: the correction is "
                    "0.00 (use a zero reason, not an effect)",
                )
            )
        if not f.market_rationale:
            out.append(
                Reason(
                    "market_rationale_missing",
                    where,
                    "a State B adjustment needs the rationale for the correction to "
                    "the market-implied baseline",
                )
            )
    usable: list[ItemInfo] = []
    for ref in f.evidence_ids:
        i = infos[ref]
        e = i.item
        problems = []
        if i.excluded:
            problems.append(("excluded_evidence_used", i.excluded))
        if e.evidence_class == "unavailable":
            problems.append(("unavailable_evidence_used", "no evidence"))
        if e.baseline_incorporation == "reflected" and not relative:
            problems.append(("reflected_evidence_used", "already reflected in the baseline"))
        if i.inadmissible:
            problems.append(("weather_effect_inadmissible", i.inadmissible))
        if not e.fixture_relevant:
            problems.append(
                ("irrelevant_evidence_used", "relevance to the fixture not established")
            )
        if c.key not in e.categories:
            problems.append(("evidence_category_mismatch", f"evidence not tagged {c.key}"))
        if not e.incorporation_basis:
            problems.append(("incorporation_basis_missing", "no basis for baseline incorporation"))
        if i.class_problem:
            problems.append(("class_inconsistent_with_sources", i.class_problem))
        if i.weak_provenance:
            problems.append(
                ("ungrounded_evidence_used", "annotation-only sources cannot support a number")
            )
        stale = _freshness(i, c.key, ctx, freshness_at)
        if stale:
            problems.append(("stale_evidence_used", stale))
        for code, text in problems:
            out.append(Reason(code, f"{where}:{ref}", text))
        if not problems:
            usable.append(i)
    cited = [infos[r] for r in f.evidence_ids]
    for i in cited:
        if i.item.scheduled_event and not any(
            src.published_at and src.published_at <= ctx.as_of for src in i.item.sources
        ):
            out.append(
                Reason(
                    "schedule_not_known_at_research",
                    f"{where}:{i.item.id}",
                    "a scheduled fixture needs a dated source showing it was "
                    "known before the research began",
                )
            )
    if cited and all(i.item.scheduled_event for i in cited):
        out.append(
            Reason(
                "schedule_alone_insufficient",
                where,
                "a fixture list alone does not justify an adjustment: evidence of "
                "its effect on this match (selection, rotation, workload, "
                "priorities) is required",
            )
        )
    if cited and all(i.tier == 4 for i in cited):
        out.append(
            Reason(
                "tier4_only_support",
                where,
                "Tier 4 evidence cannot independently justify an adjustment",
            )
        )
    out += _band_check(
        policy.band(abs(f.value)),
        usable,
        effect=f,
        proposal=proposal,
        key=c.key,
        where=where,
        code="band_requirement_unmet",
    )
    return out


def _event_groups(proposal: ResearchProposal, infos: dict, state: str = "A") -> list[Reason]:
    """Same underlying event, same team: one primary effect; any further effect must be
    declared distinct and incremental; the band applies to the combined magnitude.

    Magnitudes are summed as absolute values: opposite-signed effects from one event
    never cancel for governance (a +0.60 and a -0.60 need the evidence for 1.20).
    Nets are used only for the category value, the limits and the final estimate."""
    out: list[Reason] = []
    groups: dict[tuple[str, str], list[tuple[str, Effect]]] = defaultdict(list)
    for c in proposal.categories:
        for f in c.effects:
            for ek in {infos[r].item.event_key for r in f.evidence_ids}:
                groups[(ek, f.side)].append((c.key, f))
    for (ek, side), members in sorted(groups.items()):
        where = f"event[{ek}].{side}"
        primaries = [f for _, f in members if f.relation == "primary"]
        if not primaries:
            out.append(Reason("event_without_primary", where, "one effect must be primary"))
        elif len(primaries) > 1:
            out.append(
                Reason(
                    "shared_event_without_distinct_effect",
                    where,
                    "the same event is counted as primary more than once ("
                    + ", ".join(k for k, f in members if f.relation == "primary")
                    + "); further effects must be distinct and incremental",
                )
            )
        if len(members) < 2:
            continue
        magnitude = sum((abs(f.value) for _, f in members), Decimal(0))
        refs = {r for _, f in members for r in f.evidence_ids}
        usable = [
            infos[r]
            for r in sorted(refs)
            if not infos[r].excluded
            and (state == "B" or infos[r].item.baseline_incorporation != "reflected")
        ]
        lead = primaries[0] if primaries else members[0][1]
        key = next(k for k, f in members if f is lead)
        out += _band_check(
            policy.band(magnitude),
            usable,
            effect=lead,
            proposal=proposal,
            key=key,
            where=f"{where} combined {magnitude}",
            code="event_group_band_unmet",
        )
    return out


def _aggregate_flags(proposal: ResearchProposal) -> list[Reason]:
    out = []
    for s in SIDES:
        net = sum((c.value(s) for c in proposal.categories), Decimal(0))
        gross = sum(
            (abs(f.value) for c in proposal.categories for f in c.effects if f.side == s),
            Decimal(0),
        )
        if abs(net) > policy.AGGREGATE_EXCEPTIONAL:
            out.append(
                Reason(
                    "aggregate_exceptional",
                    s,
                    f"net {net}: requires explicit acknowledgement at approval",
                )
            )
        elif abs(net) > policy.AGGREGATE_SUBSTANTIAL:
            out.append(Reason("aggregate_substantial", s, f"net {net}"))
        if gross >= policy.OFFSETTING_TOTAL and abs(net) <= policy.OFFSETTING_NET:
            out.append(
                Reason("offsetting_adjustments", s, f"effects total {gross} in size but net {net}")
            )
    return out


def _grounding_bases(grounding: Grounding, evidence) -> list[dict]:
    from .grounding import evidence_bases

    return evidence_bases(grounding, evidence)


__all__ = ["KINDS", "RESEARCH_KEYS", "Outcome", "validate"]
