"""Collaborative numerical policy, scenario operations, snapshots and thread replay
(CP9.5-F3, ``judgement/1``).

P9-CP95F-F0 sections 7 and 8, refinements 20.5 to 20.8, decisions D4 to D6. Offline and
pure: every function takes the sealed run (and its verification problems) as read-only
input and returns new immutable values. Nothing here writes a research run, a formal
revision, selections, betslips, portfolios or Your View; persistence is F4 and
application to Your View is CP9.7.

Layers of a complete scenario::

    baseline + anchor research values (original sealed research, or ONE approved formal
    revision chosen when the thread is opened) + the collaborative layer (the complete
    set of active collaborative adjustments)

Hard safeguards (unchanged numbers, applied to the complete scenario every round): the
category limits (Match Context 1.00, others 2.00), the 0.05 step, final estimated goals
within 0-10 (rejected, never clipped), per-event and per-team totals within the 2.00
band maximum across research plus collaborative values (double counting), State C
qualitative only and the State B incorporation statement. The independent-research
validator is not called or relaxed here.

Collaborative bands (D4): the existing band edges 0.25 / 0.50 / 1.00 / 2.00 applied to
the *collaborative component* (the sum of active collaborative magnitudes on the same
underlying event and team), with the ceiling set by the accepted basis:

* Small: any accepted element (owner observation, subjective judgement, inference,
  assumption included) with a rationale and stated uncertainty.
* Moderate: an accepted verified fact or credible observation, or an accepted inference
  whose premises include an accepted fact and are all accepted.
* Substantial: an accepted (without reservations) verified fact whose usable research
  evidence covers the adjustment's category, and confidence medium or high.
* Exceptional: as Substantial, every cited verified fact meeting the research
  Exceptional standard (confirmed, Tier 1, high fact confidence), confidence high, and
  not Match Context.
* Speculation, uncertainty and market-based elements give no allowance; a basis made
  only of market-based elements is rejected (D5). Low confidence caps at Moderate. The
  basis is a ceiling, not an entitlement: Moderate and above also need a stated
  magnitude basis, and whether the magnitude is justified is a judgement quality
  question for C2b.
"""

from __future__ import annotations

import itertools
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal

from diski9.screener import goal_model

from . import calculation, judgement, policy, sealing
from .contracts import Reason, parse_proposal
from .framework import CONTEXT_KEY, RESEARCH_KEYS, SIDES, limit, on_step
from .judgement import ACCEPTED, REF_RX, JudgementInvalid

# F4 (historical analytics): the thread header binds the initial snapshot and its sealed
# analytics, and every round hash binds its snapshot's analytics hash (thread/2, round/2).
# The snapshot's hashed body is unchanged (snapshot/1). Nothing was stored under thread/1.
THREAD_SCHEMA = "judgement.thread/2"
SNAPSHOT_SCHEMA = "judgement.snapshot/1"
ROUND_SCHEMA = "judgement.round/2"
ANALYTICS_SCHEMA = "judgement.analytics/1"
ZERO = Decimal("0.00")
TWO = Decimal("0.01")

# The collaborative policy as data: part of its version, sealed into every thread header
# and snapshot, so a scenario records which rules validated it (P9-CP95F 20.9).
COLLAB_RULES = {
    "contract": judgement.CONTRACT,
    "bands": [[b, str(u)] for b, u in policy.BANDS],
    "no_allowance_kinds": ["speculation", "uncertainty"],
    "owner_assertion_kinds": ["owner_observation", "subjective_judgement", "assumption"],
    "moderate_kinds": ["verified_fact", "credible_observation"],
    "substantial": "accepted verified fact, usable evidence in the category, confidence >= medium",
    "exceptional": "confirmed Tier 1 high fact confidence evidence, confidence high, not context",
    "low_confidence_cap": "moderate",
    "magnitude_basis_from": "moderate",
    "market_only_basis": "rejected",
    "component": "per underlying event and team, collaborative magnitudes only",
    "complete_event_total_max": str(policy.BANDS[-1][1]),
    "aggregate_flags": [str(policy.AGGREGATE_SUBSTANTIAL), str(policy.AGGREGATE_EXCEPTIONAL)],
    # F3 refinement (owner decision): an override's collaborative magnitude is its
    # departure from the anchor's research effect, |replacement - research|
    "override_magnitude": "abs(replacement - anchor research effect)",
    "band_scope": "each effect on its own basis, and the event-team component on the union",
    "event_links": "declared key, basis evidence events, basis elements, argued slot, override",
    "incremental_rationale": "required where the event already carries a research effect",
    "max_active_conditions": 4,
    "exclusive_conditions": "never combined in one scenario",
    "carry_forward": "carried adjustments stay pending until Lucy reassesses them",
    # C2b correction (P9-C2B-CORRECT): disagreement may accept every argued element yet
    # dispute the conclusion or size, when Lucy states her own countering element
    "disagreement": "an argued element not accepted or unresolved, or an own countering element",
    "unsupported_owner_inference": "an owner inference without premises may be classified as "
    "an inference only when not accepted",
    # Consolidated C2b corrections (owner, 9 Dec 2026)
    "state_a_incorporation_note": "State A: an incorporation note is explanatory only; State B "
    "requires the market-incorporation basis",
    "conditional_supersession": "a later adjustment on the slot of earlier conditional "
    "adjustments supersedes them; never added to them",
    # P9-C2B-PREMISES (owner, 10 Dec 2026): an accepted inference with no named premises is
    # linked to usable sealed evidence it cites itself or that Lucy's assessment names
    # (disclosed); otherwise it stays qualitative (disclosed) and never supports a number
    "inference_premises": "accepted inference without premises: linked to usable cited or "
    "named sealed evidence (disclosed, no extra allowance), else qualitative only; as an "
    "adjustment basis without either it is rejected",
    # CP9.5-C3-C: Power & Tempo are already in the State A baseline
    "ratings_basis": "a Power or Tempo rating, score, rank, matchup figure or movement named "
    "as an adjustment's magnitude basis or incremental rationale is rejected",
}
MAX_ACTIVE_CONDITIONS = COLLAB_RULES["max_active_conditions"]
COLLAB_POLICY_VERSION = sealing.digest(COLLAB_RULES)[:16]

# Collaborative policies this code can replay. A thread recorded under any other policy
# or thread schema is integrity-checked but never replayed under the current rules: it is
# reported as ``not_reproducible`` and cannot be continued.
REPLAY_POLICIES = {COLLAB_POLICY_VERSION: "judgement-replay/1"}
# The C2b disagreement correction only widens what is valid, so threads recorded under
# the previous policy replay identically under the current rules.
REPLAY_POLICIES["4e32024813beac85"] = "judgement-replay/1"
# The consolidated corrections (State A incorporation note, conditional supersession) only
# widen what is valid: threads recorded under the previous policy replay identically.
REPLAY_POLICIES["9d0a5e3608e1b33c"] = "judgement-replay/1"
# P9-C2B-PREMISES only widens what is valid (a round it accepts was refused before), so
# threads recorded under the previous policy replay identically.
REPLAY_POLICIES["f6d15c9c15f9591f"] = "judgement-replay/1"
# CP9.5-C3-C: the ratings-basis rule only narrows what is valid and no thread recorded
# before it carried a ratings profile, so earlier threads replay identically.
REPLAY_POLICIES["9e2c60a3afece9fd"] = "judgement-replay/1"
SUPPORTED_THREAD_SCHEMAS = (THREAD_SCHEMA,)

# How the sealed historical analytics are calculated (F4): the Goal Model function and the
# output formatting. Its digest is the calculation version recorded beside the Goal Model
# version; recomputation is only compared when both match the running code.
CALCULATION = {
    "function": "diski9.screener.goal_model.markets",
    "inputs": "each scenario's own final estimated goals (home, away)",
    "probabilities": "4 decimal places",
    "fair_odds": "1 / probability, 2 decimal places; null when the probability is 0",
}
CALCULATION_VERSION = sealing.digest(CALCULATION)[:16]


class JudgementRejected(ValueError):
    """A round that would break the contract or the numerical policy."""

    def __init__(self, reasons):
        self.reasons = tuple(reasons)
        super().__init__("judgement rejected: " + ", ".join(sorted({r.code for r in reasons})))

    def codes(self) -> set[str]:
        return {r.code for r in self.reasons}


class ThreadRefused(RuntimeError):
    """A thread cannot be opened or continued (unverified run, invalid anchor, status)."""


# --------------------------------------------------------------------------- anchors
@dataclass(frozen=True)
class EvidenceInfo:
    id: str
    categories: tuple[str, ...]
    event_key: str
    evidence_class: str
    tier: int
    fact_confidence: str
    baseline_incorporation: str
    usable: bool  # usable in the sealed record (not excluded by validation)


@dataclass(frozen=True)
class ResearchEffect:
    ref: str
    category: str
    side: str
    value: Decimal
    event_keys: tuple[str, ...]


@dataclass(frozen=True)
class Anchor:
    run_id: str
    record_hash: str
    kind: str  # original | revision
    seq: int | None
    anchor_hash: str
    state: str
    baseline: object  # the run's sealed Baseline
    values: dict | None  # {key: {side: Decimal}}; None in State C
    effects: tuple[ResearchEffect, ...]
    evidence: dict
    baseline_fingerprint: str
    matchup_identity: tuple | None
    approved_at_open: int  # latest approved revision seq when the thread was opened

    def header(self) -> dict:
        return {"kind": self.kind, "seq": self.seq, "anchor_hash": self.anchor_hash}

    def effect(self, ref: str) -> ResearchEffect | None:
        return next((e for e in self.effects if e.ref == ref), None)


def _tier(e: dict) -> int:
    stated = int(e.get("credibility_tier") or 4)
    defaults = [
        policy.default_tier(s.get("publisher_type"), e.get("claim_type"))
        for s in e.get("sources") or ()
        if s.get("publisher_type") in policy.DEFAULT_TIER
    ]
    return max(stated, min(defaults)) if defaults else max(stated, 4)


def _approved(run) -> list[int]:
    return [r.seq for r in run.revisions if r.decision == "approved"]


def anchor_of(run, problems, anchor="original") -> Anchor:
    """The analytical starting point: the original sealed research, or one explicitly
    identified approved formal revision (``anchor`` = its seq). Collaboration never
    requires a revision to exist."""
    if problems:
        raise ThreadRefused("the research run does not verify: " + "; ".join(problems))
    record = run.record
    if record is None or record.get("proposal") is None:
        raise ThreadRefused("collaboration needs sealed, accepted research")
    state = record["baseline"]["state"]
    if anchor == "original":
        proposal_raw, kind, seq, anchor_hash = record["proposal"], "original", None, run.record_hash
    else:
        if state == "C":
            raise ThreadRefused("State C research has no formal revisions")
        rev = next((r for r in run.revisions if r.seq == anchor), None)
        if rev is None or rev.decision != "approved":
            raise ThreadRefused("the anchor revision must exist and be approved")
        proposal_raw, kind, seq, anchor_hash = (
            rev.content["proposal"],
            "revision",
            rev.seq,
            rev.revision_hash,
        )
    proposal = parse_proposal(proposal_raw)
    usable = {e["id"] for e in record.get("findings") or ()}
    evidence = {
        e["id"]: EvidenceInfo(
            e["id"],
            tuple(e.get("categories") or ()),
            e["event_key"],
            e["evidence_class"],
            _tier(e),
            e["fact_confidence"],
            e["baseline_incorporation"],
            e["id"] in usable,
        )
        for e in proposal_raw.get("evidence") or ()
    }
    effects = []
    for c in proposal.categories:
        for i, f in enumerate(c.effects):
            keys = tuple(sorted({evidence[r].event_key for r in f.evidence_ids if r in evidence}))
            effects.append(
                ResearchEffect(f"categories.{c.key}.effects[{i}]", c.key, f.side, f.value, keys)
            )
    values = None
    if state != "C":
        values = {c.key: {"home": c.home, "away": c.away} for c in proposal.categories}
    matchup = (record["baseline"].get("matchup") or {}).get("identity")
    approved = _approved(run)
    return Anchor(
        run_id=run.id,
        record_hash=run.record_hash,
        kind=kind,
        seq=seq,
        anchor_hash=anchor_hash,
        state=state,
        baseline=run.context.baseline,
        values=values,
        effects=tuple(effects),
        evidence=evidence,
        baseline_fingerprint=sealing.digest(record["baseline"]),
        matchup_identity=tuple(matchup) if matchup else None,
        approved_at_open=max(approved) if approved else 0,
    )


# -------------------------------------------------------------------- replay state
@dataclass
class ElementState:
    element: judgement.Element
    origin: str  # owner | lucy | carried
    kind: str | None = None  # Lucy's classification
    standing: str | None = None
    market_basis: bool = False
    argument_id: str | None = None  # owner elements: the argument they belong to
    bearing: str | None = None  # Lucy's view: supports, counters or context
    # P9-C2B-PREMISES: an accepted inference with no premises and no usable sealed evidence
    # stays qualitative and can never be an adjustment basis
    qualitative_only: bool = False


@dataclass
class ActiveAdjustment:
    adj: judgement.Adjustment
    confidence: str
    origin: dict  # {round, assessment}
    band: str | None = None  # the band of its event-team collaborative component
    effect_band: str | None = None  # the band of its own magnitude
    departure: Decimal | None = None  # signed change from the anchor
    pending_reasons: tuple[str, ...] = ()
    # P9-C2B-SUPERSEDE: earlier conditional adjustments on the same slot this one replaced
    supersedes: tuple[str, ...] = ()

    def record(self) -> dict:
        a = self.adj
        d = self.departure
        return {
            "id": a.id,
            "category": a.category,
            "side": a.side,
            "event_key": a.event_key,
            "mechanism": a.mechanism,
            "value": str(a.value),
            "relation": a.relation,
            "research_ref": a.research_ref,
            "basis": list(a.basis),
            "conditional": a.conditional,
            "condition_ids": list(a.condition_ids),
            "magnitude_basis": a.magnitude_basis,
            "incorporation_basis": a.incorporation_basis,
            "incremental_rationale": a.incremental_rationale,
            # value: the adjustment (or, for an override, the replacement research effect);
            # departure: signed change from the anchor; magnitude: |departure|, validated
            "departure": None if d is None else str(d),
            "magnitude": None if d is None else str(abs(d)),
            "band": self.band,
            "effect_band": self.effect_band,
            "confidence": self.confidence,
            "origin": self.origin,
            **({"pending_reasons": list(self.pending_reasons)} if self.pending_reasons else {}),
            **({"supersedes": list(self.supersedes)} if self.supersedes else {}),
        }


@dataclass
class State:
    anchor: Anchor
    elements: dict = field(default_factory=dict)
    arguments: dict = field(default_factory=dict)  # id -> Argument
    assessments: dict = field(default_factory=dict)  # id -> (round seq, Assessment)
    conditions: dict = field(default_factory=dict)  # id -> Condition
    used_ids: set = field(default_factory=set)
    layer: dict = field(default_factory=dict)  # id -> ActiveAdjustment (insertion order)
    pending: dict = field(default_factory=dict)  # carried, awaiting Lucy's reassessment
    snapshot: dict | None = None
    agreements: dict = field(default_factory=dict)  # round seq -> {"withdrawn": bool}
    last_assessment: judgement.Assessment | None = None
    # P9-C2B-PREMISES disclosures: (round seq, code, where, text); recomputed on replay,
    # never part of a hashed snapshot
    disclosures: list = field(default_factory=list)


# ------------------------------------------------------------------- classification
def _linked_evidence(st: State, e: judgement.Element, note: str | None) -> list[str]:
    """Usable sealed research evidence an inference cites itself, or that Lucy's own
    assessment note names by its exact id (P9-C2B-PREMISES). Exact anchor ids only (a
    standalone token, so "A1.e1" never names "e1"): nothing is inferred from wording, and
    nothing outside the anchor research is ever linked."""
    ev = st.anchor.evidence
    note = note or ""
    named = [r for r in ev if re.search(rf"(?<![\w.]){re.escape(r)}(?![\w.])", note)]
    out: list[str] = []
    for r in (*e.evidence_ids, *sorted(named)):
        if r in ev and ev[r].usable and r not in out:
            out.append(r)
    return out


def _check_classification(st: State, e: judgement.Element, kind: str, where: str, out: list,
                          *, standing: str | None = None, note: str | None = None,
                          notes: list | None = None):  # fmt: skip
    """Lucy's classification rules: a verified fact needs usable sealed research
    evidence (traceability, never automatic verification of anything else); a credible
    observation names its source; an inference names its premises."""
    ev = st.anchor.evidence
    unknown = [r for r in e.evidence_ids if r not in ev]
    if unknown:
        out.append(
            Reason("unknown_evidence", where, "not in the anchor research: " + ", ".join(unknown))
        )
    if kind == "verified_fact" and not any(ev[r].usable for r in e.evidence_ids if r in ev):
        out.append(
            Reason(
                "verified_fact_without_evidence",
                where,
                "a verified fact cites usable sealed research evidence",
            )
        )
    if kind == "credible_observation" and not (e.external_reference or e.evidence_ids):
        out.append(
            Reason(
                "credible_observation_without_source",
                where,
                "a credible observation names its source",
            )
        )
    if kind == "inference":
        # an owner inference Lucy does not accept may lack premises: naming it an
        # unsupported inference is the judgement (C2b correction, P9-C2B-CORRECT)
        if not e.premises and (standing is None or standing in ACCEPTED):
            linked = _linked_evidence(st, e, note)
            if notes is None:  # callers without disclosure keep the strict rule
                if not linked:
                    out.append(Reason("inference_without_premises", where,
                                      "an inference names its premises"))  # fmt: skip
            elif linked:
                notes.append(
                    (
                        "inference_premises_linked",
                        where,
                        e.id,
                        f"{e.id}: factual support linked to sealed evidence "
                        f"{', '.join(linked)} (no premises named; no extra allowance)",
                    )
                )
            else:
                notes.append(
                    (
                        "inference_qualitative_only",
                        where,
                        e.id,
                        f"{e.id}: no premises and no usable sealed evidence; kept as "
                        "qualitative commentary that cannot support a number",
                    )
                )
        for p in e.premises:
            if p not in st.elements and p != e.id:
                out.append(Reason("unknown_premise", where, p))


# ------------------------------------------------------------------------ bands
def _accepted_basis(st: State, ids) -> list[ElementState]:
    return [st.elements[i] for i in ids if i in st.elements and st.elements[i].standing in ACCEPTED]


def _allowance_elements(es: list[ElementState]) -> list[ElementState]:
    return [
        e for e in es if e.kind not in COLLAB_RULES["no_allowance_kinds"] and not e.market_basis
    ]


def _fact_evidence(st: State, e: ElementState, categories: set[str]) -> list[EvidenceInfo]:
    out = []
    for r in e.element.evidence_ids:
        info = st.anchor.evidence.get(r)
        if info is None or not info.usable:
            continue
        if st.anchor.state == "A" and info.baseline_incorporation == "reflected":
            continue  # already in the Goal Model baseline: no allowance (as in research)
        if categories & set(info.categories):
            out.append(info)
    return out


def _ceiling(st: State, adjs: list[ActiveAdjustment]) -> tuple[str, str]:
    """(band ceiling, explanation) for one collaborative event group."""
    basis = _allowance_elements(_accepted_basis(st, {b for a in adjs for b in a.adj.basis}))
    categories = {a.adj.category for a in adjs}
    conf = min((a.confidence for a in adjs), key=policy.CONFIDENCE.index)
    kinds = {e.kind for e in basis}

    def accepted_fact(i):
        x = st.elements.get(i)
        return x is not None and x.standing in ACCEPTED and x.kind in COLLAB_RULES["moderate_kinds"]

    moderate = bool(kinds & set(COLLAB_RULES["moderate_kinds"])) or any(
        e.kind == "inference"
        and e.element.premises
        and all(
            i in st.elements and st.elements[i].standing in ACCEPTED for i in e.element.premises
        )
        and any(accepted_fact(i) for i in e.element.premises)
        for e in basis
    )
    facts = [
        e
        for e in basis
        if e.kind == "verified_fact"
        and e.standing == "accepted"
        and _fact_evidence(st, e, categories)
    ]
    substantial = bool(facts) and policy.at_least(conf, "medium")
    exceptional = (
        substantial
        and conf == "high"
        and CONTEXT_KEY not in categories
        and all(
            any(
                i.evidence_class == "confirmed" and i.tier == 1 and i.fact_confidence == "high"
                for i in _fact_evidence(st, e, categories)
            )
            for e in basis
            if e.kind == "verified_fact"
        )
    )
    ceiling = (
        "exceptional"
        if exceptional
        else "substantial"
        if substantial
        else "moderate"
        if moderate
        else "small"
    )
    why = f"basis {sorted(kinds) or ['none']}, confidence {conf}"
    if conf == "low" and policy.BAND_ORDER.index(ceiling) > policy.BAND_ORDER.index("moderate"):
        ceiling, why = "moderate", why + " (low confidence caps at moderate)"
    return ceiling, why


# --------------------------------------------------------------- complete scenario
class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def _departure(anchor: Anchor, adj: judgement.Adjustment) -> Decimal:
    """The signed change from the anchor: an addition's value, or an override's
    replacement minus the anchor's research effect (owner decision, F3 refinement)."""
    if adj.relation == "overrides_research_effect":
        return adj.value - anchor.effect(adj.research_ref).value
    return adj.value


def _values(anchor: Anchor, layer) -> dict:
    vals = {k: dict(v) for k, v in anchor.values.items()}
    for a in layer:
        vals[a.adj.category][a.adj.side] += _departure(anchor, a.adj)
    return vals


def _finals(anchor: Anchor, vals: dict) -> dict:
    return calculation.finals(anchor.baseline.estimated_goals, vals)


def _two(x: Decimal) -> str:
    return f"{x.quantize(TWO)}"


def _check_values(anchor: Anchor, vals: dict, where: str, out: list) -> dict | None:
    for key in RESEARCH_KEYS:
        for s in SIDES:
            v = vals[key][s]
            if abs(v) > limit(key):
                out.append(
                    Reason(
                        "category_limit_exceeded",
                        f"{where}.{key}.{s}",
                        f"{v} beyond the {limit(key)} limit",
                    )
                )
            if not on_step(v):
                out.append(
                    Reason("off_step", f"{where}.{key}.{s}", f"{v} is not a multiple of 0.05")
                )
    fin = _finals(anchor, vals)
    for s, p in fin.items():
        if not calculation.in_range(p.final):
            out.append(
                Reason(
                    "final_outside_0_10",
                    f"{where}.final.{s}",
                    f"{p.base} + adjustments = {p.final}, outside 0-10 (never clipped)",
                )
            )
    return fin


def _groups(st: State, layer: list[ActiveAdjustment]):
    """Underlying event groups per team across research and collaborative values.
    Research effects join their evidence events; a collaborative adjustment joins its
    declared event, the events of its basis evidence, its basis elements, the slot its
    owner argument targets and any research effect it overrides. Different argument
    ids, mechanisms, categories or key names therefore cannot split one event."""
    uf = _UF()
    anchor = st.anchor
    for e in anchor.effects:
        uf.find(("R", e.ref))
        for k in e.event_keys:
            uf.union(("R", e.ref), ("K", k, e.side))
    for a in layer:
        adj, node = a.adj, ("J", a.adj.id)
        uf.union(node, ("K", adj.event_key, adj.side))
        for b in adj.basis:
            uf.union(node, ("E", b, adj.side))
            el = st.elements.get(b)
            if el is None:
                continue
            for r in el.element.evidence_ids:
                if r in anchor.evidence:
                    uf.union(node, ("K", anchor.evidence[r].event_key, adj.side))
            arg = st.arguments.get(el.argument_id) if el.argument_id else None
            if arg is not None and arg.event_key and arg.side == adj.side:
                uf.union(node, ("K", arg.event_key, adj.side))
        if adj.research_ref:
            uf.union(node, ("R", adj.research_ref))
    overridden = {a.adj.research_ref for a in layer if a.adj.research_ref}
    groups = defaultdict(lambda: {"research": [], "overridden": [], "collab": []})
    for e in anchor.effects:
        groups[uf.find(("R", e.ref))]["overridden" if e.ref in overridden else "research"].append(e)
    for a in layer:
        groups[uf.find(("J", a.adj.id))]["collab"].append(a)
    return groups


def _scenario(st: State, layer, where: str, out: list):
    """Hard limits on one complete scenario: category limits, step, finals and the
    research plus collaborative total per event and team."""
    vals = _values(st.anchor, layer)
    fin = _check_values(st.anchor, vals, where, out)
    for g in _groups(st, layer).values():
        if not g["collab"]:
            continue
        total = sum((abs(e.value) for e in g["research"]), ZERO) + sum(
            (abs(a.adj.value) for a in g["collab"]), ZERO
        )
        if policy.band(total) == "beyond_limits":
            out.append(
                Reason(
                    "event_total_beyond_limits",
                    f"{where}.layer.{g['collab'][0].adj.id}",
                    f"research plus collaborative total {total} exceeds 2.00",
                )
            )
    return vals, fin


def _subsets(conds: list[str]):
    for n in range(len(conds)):
        yield from itertools.combinations(conds, n)


def _active_under(layer, holding) -> list:
    """The adjustments that apply when exactly the conditions in ``holding`` hold."""
    return [a for a in layer if not a.adj.conditional or set(a.adj.condition_ids) <= set(holding)]


def _evaluate(
    st: State, layer: list[ActiveAdjustment], parent_hash: str | None, pending: dict | None = None
):
    """Validate the complete scenario of ``layer``; returns the snapshot or raises."""
    out: list[Reason] = []
    flags: list[Reason] = []
    anchor = st.anchor
    pending = pending or {}
    for a in layer:
        adj, w = a.adj, f"layer.{a.adj.id}"
        acc = _accepted_basis(st, adj.basis)
        missing = [b for b in adj.basis if b not in st.elements]
        if missing:
            out.append(Reason("unknown_basis_element", w, ", ".join(missing)))
        bare = [e.element.id for e in acc if e.qualitative_only]
        if bare:  # P9-C2B-PREMISES: an unsupported inference never supports a number
            out.append(Reason("inference_without_premises", w,
                              "an adjustment basis inference names its premises or cites "
                              "usable sealed evidence: " + ", ".join(bare)))  # fmt: skip
        if not adj.basis or len(acc) < len(adj.basis) - len(missing) or not acc:
            out.append(
                Reason(
                    "basis_not_accepted",
                    w,
                    "every basis element must currently be accepted by Lucy",
                )
            )
        allow = _allowance_elements(acc)
        if acc and not allow:
            code = (
                "market_circular_basis"
                if any(e.market_basis for e in acc)
                else "no_allowance_basis"
            )
            out.append(
                Reason(
                    code,
                    w,
                    "the accepted basis gives no allowance (speculation, "
                    "uncertainty or market-derived reasons only)",
                )
            )
        elif any(e.market_basis for e in acc):
            flags.append(
                Reason(
                    "market_informed_basis",
                    w,
                    "market-based elements give no allowance; football basis governs",
                )
            )
    vals = fin = unconditional = None
    condition_scenarios: list = []
    if anchor.state != "C":
        for a in layer:
            a.departure = _departure(anchor, a.adj)
        conds = sorted({c for a in layer for c in a.adj.condition_ids})

        def excl(c):
            return st.conditions[c].excludes if c in st.conditions else ()

        for c, x in itertools.combinations(conds, 2):
            if x in excl(c) or c in excl(x):
                out.append(
                    Reason(
                        "incompatible_conditions",
                        f"conditions.{c}",
                        f"{c} and {x} cannot hold together: use separate threads",
                    )
                )
        vals, fin = _scenario(st, layer, "scenario", out)
        if len(conds) > MAX_ACTIVE_CONDITIONS:
            out.append(
                Reason(
                    "too_many_active_conditions",
                    "conditions",
                    f"at most {MAX_ACTIVE_CONDITIONS} distinct conditions per scenario",
                )
            )
        elif conds:
            for holding in _subsets(conds):  # every combination short of all holding
                sub = _active_under(layer, holding)
                label = "unconditional" if not holding else "conditions[" + ",".join(holding) + "]"
                s_vals, s_fin = _scenario(st, sub, label, out)
                entry = {"values": _plain_values(s_vals), "finals": _plain_finals(s_fin)}
                if not holding:
                    unconditional = entry
                else:
                    condition_scenarios.append({"conditions_holding": list(holding), **entry})
        groups = _groups(st, layer)
        for g in groups.values():
            collab = g["collab"]
            if not collab:
                continue
            ids = ", ".join(a.adj.id for a in collab)
            if (
                g["research"]
                or g["overridden"]
                or any(a.adj.relation == "overrides_research_effect" for a in collab)
            ):
                for a in collab:
                    if not a.adj.incremental_rationale:
                        out.append(
                            Reason(
                                "incremental_rationale_required",
                                f"layer.{a.adj.id}",
                                "this event already carries a research effect: state "
                                "what the anchor does not already reflect",
                            )
                        )
            component = sum((abs(a.departure) for a in collab), ZERO)
            required = policy.band(component)
            for a in collab:
                a.band = required
            if required is None:
                continue
            if required == "beyond_limits":
                out.append(
                    Reason(
                        "collaborative_component_beyond_limits",
                        f"layer[{ids}]",
                        f"collaborative component {component} exceeds 2.00",
                    )
                )
                continue
            ceiling, why = _ceiling(st, collab)
            if policy.BAND_ORDER.index(required) > policy.BAND_ORDER.index(ceiling):
                out.append(
                    Reason(
                        f"collaborative_band_unmet:{required}",
                        f"layer[{ids}]",
                        f"component {component} needs {required}; {why} allows {ceiling}",
                    )
                )
            if required != "small" and not all(a.adj.magnitude_basis for a in collab):
                out.append(
                    Reason(
                        "magnitude_basis_missing",
                        f"layer[{ids}]",
                        f"a {required} collaborative component states its magnitude basis",
                    )
                )
        for a in layer:  # each effect on its own basis (per effect, as F0 7.2)
            if policy.cites_ratings(a.adj.magnitude_basis, a.adj.incremental_rationale):
                out.append(
                    Reason(
                        "ratings_as_adjustment_basis",
                        f"layer.{a.adj.id}",
                        "Power and Tempo ratings are already reflected in the baseline",
                    )
                )
            own = policy.band(abs(a.departure))
            a.effect_band = own
            if own in (None, "beyond_limits"):
                continue
            ceiling, why = _ceiling(st, [a])
            if policy.BAND_ORDER.index(own) > policy.BAND_ORDER.index(ceiling):
                out.append(
                    Reason(
                        f"collaborative_effect_band_unmet:{own}",
                        f"layer.{a.adj.id}",
                        f"magnitude {abs(a.departure)} needs {own}; {why} allows {ceiling}",
                    )
                )
            if own != "small" and not a.adj.magnitude_basis:
                out.append(
                    Reason(
                        "magnitude_basis_missing",
                        f"layer.{a.adj.id}",
                        f"a {own} change states its magnitude basis",
                    )
                )
        for s in SIDES:
            net = sum((vals[k][s] - anchor.values[k][s] for k in RESEARCH_KEYS), ZERO)
            if abs(net) > policy.AGGREGATE_EXCEPTIONAL:
                flags.append(Reason("aggregate_exceptional", s, f"net collaborative change {net}"))
            elif abs(net) > policy.AGGREGATE_SUBSTANTIAL:
                flags.append(Reason("aggregate_substantial", s, f"net collaborative change {net}"))
        for a in layer:
            if a.adj.relation == "overrides_research_effect":
                r = anchor.effect(a.adj.research_ref)
                if abs(a.adj.value) < abs(r.value):
                    flags.append(
                        Reason(
                            "research_effect_reduced",
                            f"layer.{a.adj.id}",
                            f"research {r.value} superseded by {a.adj.value} "
                            f"(departure {a.departure})",
                        )
                    )
    if out:
        raise JudgementRejected(out)
    body = {
        "schema": SNAPSHOT_SCHEMA,
        "parent_snapshot_hash": parent_hash,
        "anchor": {"run_id": anchor.run_id, "record_hash": anchor.record_hash, **anchor.header()},
        "baseline_fingerprint": anchor.baseline_fingerprint,
        "matchup_identity": list(anchor.matchup_identity) if anchor.matchup_identity else None,
        "state": anchor.state,
        "collaborative_policy": COLLAB_POLICY_VERSION,
        "active_layer": [a.record() for a in layer],
        "pending_reassessment": [a.record() for a in pending.values()],
        "values": _plain_values(vals) if vals is not None else None,
        "finals": _plain_finals(fin) if fin is not None else None,
        "conditional": any(a.adj.conditional for a in layer),
        "unconditional": unconditional,
        "condition_scenarios": condition_scenarios,
        "flags": [{"code": f.code, "where": f.where, "text": f.text} for f in flags],
    }
    body = sealing.plain(body)
    snap = {**body, "snapshot_hash": sealing.digest(body)}
    analytics = analytics_for(snap) if vals is not None else None
    snap["analytics"] = analytics
    snap["analytics_hash"] = sealing.digest(analytics) if analytics is not None else None
    return snap


def _plain_values(vals):
    return {k: {s: _two(vals[k][s]) for s in SIDES} for k in RESEARCH_KEYS}


def _plain_finals(fin):
    return {s: _two(p.final) for s, p in fin.items()}


def _markets(finals: dict) -> dict:
    pr = goal_model.markets(float(Decimal(finals["home"])), float(Decimal(finals["away"])))
    return {
        "probabilities": {k: f"{v:.4f}" for k, v in sorted(pr.items())},
        "fair_odds": {k: (f"{1 / v:.2f}" if v > 0 else None) for k, v in sorted(pr.items())},
    }


def analytics_for(snap: dict) -> dict:
    """The historical analytics of one snapshot: deterministic probabilities and fair
    odds for the scenario, the unconditional view and every partial-condition view, from
    each scenario's own final estimated goals through ``goal_model.markets`` (never a
    stored baseline probability, never a market price, never model or client output, no
    provider call). Calculated once by this code when the snapshot is created and then
    **sealed**: ``analytics_hash`` is bound into the round hash (or the thread header for
    the initial snapshot), so the figures Lucy calculated at the time are preserved
    exactly and a later Goal Model can never overwrite or reinterpret them. They name
    their snapshot, the Goal Model version and the calculation version."""
    body = snap
    return {
        "schema": ANALYTICS_SCHEMA,
        "snapshot_hash": snap["snapshot_hash"],
        "function": CALCULATION["function"],
        "calculation_version": CALCULATION_VERSION,
        "goal_model_version": goal_model.GOAL_MODEL_VERSION,
        "scenario": _markets(body["finals"]),
        "unconditional": _markets(body["unconditional"]["finals"])
        if body["unconditional"]
        else None,
        "condition_scenarios": [
            {"conditions_holding": c["conditions_holding"], **_markets(c["finals"])}
            for c in body["condition_scenarios"]
        ],
    }


def recalculate(snapshot: dict) -> dict | None:
    """An optional recalculation of a stored snapshot's analytics under the Goal Model
    in this code. Always labelled as a recalculation with its own versions and never a
    replacement: the sealed original analytics stay as recorded. None in State C."""
    if snapshot.get("finals") is None:
        return None
    a = analytics_for(snapshot)
    original = snapshot.get("analytics") or {}
    return {
        "label": "recalculated_not_original",
        "recalculated_under": {
            "goal_model_version": a["goal_model_version"],
            "calculation_version": a["calculation_version"],
        },
        "original_under": {
            "goal_model_version": original.get("goal_model_version"),
            "calculation_version": original.get("calculation_version"),
        },
        "same_versions_as_original": (
            original.get("goal_model_version"),
            original.get("calculation_version"),
        )
        == (a["goal_model_version"], a["calculation_version"]),
        "analytics": a,
    }


def _new_id(st: State, i: str, where: str, out: list):
    if i in st.used_ids:
        out.append(Reason("duplicate_id", where, f"{i} is already used in this thread"))
    st.used_ids.add(i)


def _argument(st: State, raw) -> None:
    arg = judgement.parse_argument(raw)
    out: list[Reason] = []
    _new_id(st, arg.id, "argument.id", out)
    for i, e in enumerate(arg.elements):
        w = f"argument.elements[{i}]"
        _new_id(st, e.id, f"{w}.id", out)
        st.elements[e.id] = ElementState(e, "owner", argument_id=arg.id)
    for i, e in enumerate(arg.elements):
        w = f"argument.elements[{i}]"
        for r in e.evidence_ids:
            if r not in st.anchor.evidence:
                out.append(Reason("unknown_evidence", w, f"{r} is not in the anchor research"))
        for p in e.premises:
            if p not in st.elements or p == e.id:
                out.append(Reason("unknown_premise", w, p))
    if out:
        raise JudgementRejected(out)
    st.arguments[arg.id] = arg


def _assessment(st: State, raw, seq: int) -> list[ActiveAdjustment] | None:
    a = judgement.parse_assessment(raw)
    out: list[Reason] = []
    _new_id(st, a.id, "assessment.id", out)
    arg = st.arguments.get(a.argument_id)
    if arg is None:
        raise JudgementRejected(
            [Reason("unknown_argument", "assessment.argument_id", a.argument_id)]
        )
    if a.reconsiders is not None and a.reconsiders not in st.assessments:
        out.append(
            Reason("unknown_reconsidered_assessment", "assessment.reconsiders", a.reconsiders)
        )
    # Lucy's own elements: classified by her, accepted as her stated basis
    for i, e in enumerate(a.elements):
        w = f"assessment.elements[{i}]"
        _new_id(st, e.id, f"{w}.id", out)
        st.elements[e.id] = ElementState(
            e, "lucy", kind=e.kind, standing="accepted", bearing=e.bearing
        )
    notes: list = []
    for i, e in enumerate(a.elements):
        _check_classification(st, e, e.kind, f"assessment.elements[{i}]", out, notes=notes)
    seen = set()
    for i, ea in enumerate(a.element_assessments):
        w = f"assessment.element_assessments[{i}]"
        if ea.element_id in seen:
            out.append(Reason("duplicate_element_assessment", w, ea.element_id))
        seen.add(ea.element_id)
        es = st.elements.get(ea.element_id)
        if es is None:
            out.append(Reason("unknown_element", w, ea.element_id))
            continue
        _check_classification(st, es.element, ea.kind, w, out, standing=ea.standing,
                              note=ea.note, notes=notes)  # fmt: skip
        es.kind, es.standing, es.market_basis = ea.kind, ea.standing, ea.market_basis
        es.bearing = ea.bearing
    target = [e.id for e in arg.elements]
    missing = [i for i in target if i not in seen]
    if missing:
        out.append(
            Reason(
                "element_not_assessed",
                "assessment.element_assessments",
                "every element of the argument is assessed: " + ", ".join(missing),
            )
        )
    standings = [st.elements[i].standing for i in target if i in st.elements]
    accepted = [s for s in standings if s in ACCEPTED]
    open_ = [s for s in standings if s in ("not_accepted", "unresolved")]
    conditional_ops = any(o.adj is not None and o.adj.conditional for o in a.ops or ())
    # the owner's suggested change on the argued slot versus Lucy's proposal for it
    proposed = None
    if arg.suggested_value is not None and arg.event_key is not None:
        for o in a.ops or ():
            if o.adj is not None and (o.adj.category, o.adj.side, o.adj.event_key) == (
                arg.category,
                arg.side,
                arg.event_key,
            ):
                proposed = o.adj.value
    magnitude_differs = proposed is not None and proposed != arg.suggested_value
    reservations = any(s == "accepted_with_reservations" for s in standings)
    if a.outcome == "full_agreement" and (
        open_ or a.conditions or conditional_ops or magnitude_differs or a.alternative
    ):
        out.append(
            Reason(
                "full_agreement_inconsistent",
                "assessment.outcome",
                "full agreement has no rejected or unresolved elements, no conditions, no "
                "alternative and does not change the owner's suggested value",
            )
        )
    if a.outcome == "partial_agreement" and not (
        accepted and (open_ or reservations or magnitude_differs or a.alternative)
    ):
        out.append(
            Reason(
                "partial_agreement_inconsistent",
                "assessment.outcome",
                "partial agreement accepts some of the argument and differs on the rest "
                "(an element, a reservation, the magnitude or an alternative)",
            )
        )
    if a.outcome == "conditional_agreement" and not a.conditions:
        out.append(
            Reason(
                "conditional_agreement_without_conditions",
                "assessment.conditions",
                "conditional agreement states at least one condition",
            )
        )
    countering = any(e.bearing == "counters" for e in a.elements)
    if a.outcome == "constructive_disagreement" and not open_ and not countering:
        out.append(
            Reason(
                "disagreement_inconsistent",
                "assessment.outcome",
                "disagreement identifies at least one element not accepted or unresolved, "
                "or states its own countering element",
            )
        )
    for i, c in enumerate(a.conditions):
        _new_id(st, c.id, f"assessment.conditions[{i}].id", out)
        st.conditions[c.id] = c
    if out:
        raise JudgementRejected(out)
    for code, where, eid, text in notes:
        if code == "inference_qualitative_only" and eid in st.elements:
            st.elements[eid].qualitative_only = True
        st.disclosures.append((seq, code, where, text))
    st.assessments[a.id] = (seq, a)
    st.last_assessment = a
    if a.ops is None:
        return None
    if st.anchor.state == "C":
        raise JudgementRejected(
            [
                Reason(
                    "state_c_no_numbers",
                    "assessment.proposal",
                    "State C collaboration is qualitative only",
                )
            ]
        )
    if not a.uncertainty.strip():
        raise JudgementRejected(
            [
                Reason(
                    "uncertainty_required",
                    "assessment.uncertainty",
                    "a numerical proposal states its uncertainty",
                )
            ]
        )
    return _apply_ops(st, a.ops, a, seq)


def _check_adj(st: State, adj: judgement.Adjustment, where: str, out: list, *, op: str):
    anchor = st.anchor
    if not on_step(adj.value):
        out.append(Reason("off_step", f"{where}.value", f"{adj.value} is not a multiple of 0.05"))
    if abs(adj.value) > limit(adj.category):
        out.append(
            Reason("category_limit_exceeded", f"{where}.value", f"beyond {limit(adj.category)}")
        )
    if adj.relation == "adds_to_research":
        if adj.research_ref is not None:
            out.append(
                Reason("research_ref_on_addition", where, "only overrides reference research")
            )
        if adj.value == 0:
            out.append(Reason("zero_adjustment", f"{where}.value", "an addition is non-zero"))
        if op == "override":
            out.append(
                Reason(
                    "override_relation_required", where, "override uses overrides_research_effect"
                )
            )
    else:
        if op == "add":
            out.append(Reason("override_requires_override_op", where, "use the override operation"))
        m = REF_RX.match(adj.research_ref or "")
        eff = anchor.effect(adj.research_ref) if m else None
        if eff is None:
            out.append(
                Reason(
                    "invalid_research_ref",
                    f"{where}.research_ref",
                    "an override names an existing research effect of the anchor",
                )
            )
        elif (eff.category, eff.side) != (adj.category, adj.side):
            out.append(
                Reason(
                    "research_ref_mismatch",
                    f"{where}.research_ref",
                    "the override has the research effect's category and side",
                )
            )
    if adj.conditional:
        if not adj.condition_ids:
            out.append(Reason("conditional_without_conditions", where, "name its condition ids"))
    elif adj.condition_ids:
        out.append(
            Reason(
                "conditions_on_unconditional", where, "only conditional adjustments name conditions"
            )
        )
    for c in adj.condition_ids:
        if c not in st.conditions:
            out.append(Reason("unknown_condition", where, c))
    if anchor.state == "B" and not adj.incorporation_basis:
        out.append(
            Reason(
                "incorporation_basis_required",
                where,
                "State B: how the market-implied baseline has incorporated it",
            )
        )
    # State A: an incorporation note is explanatory only (P9-C2B-CONSOLIDATED); it never
    # stands in for the State B market-incorporation basis and is never a reason to refuse


def _supersedable(layer: dict, pending: dict, slot, seq: int) -> bool:
    """Every adjustment on ``slot`` is conditional and from an earlier round."""
    on = [x for x in (*layer.values(), *pending.values())
          if (x.adj.category, x.adj.side, x.adj.event_key) == slot]  # fmt: skip
    return bool(on) and all(x.adj.conditional and (x.origin or {}).get("round", seq) < seq
                            for x in on)  # fmt: skip


def _apply_ops(st: State, ops, a: judgement.Assessment, seq: int):
    """Apply operations to copies of the active and pending layers. Replace and withdraw
    may target a pending (carried) adjustment: replacing it is Lucy's reassessment."""
    out: list[Reason] = []
    layer = {k: replace(v) for k, v in st.layer.items()}
    pending = {k: replace(v) for k, v in st.pending.items()}
    origin = {"round": seq, "assessment": a.id}

    def occupied(slot):
        return any(
            (x.adj.category, x.adj.side, x.adj.event_key) == slot
            for x in (*layer.values(), *pending.values())
        )

    for i, o in enumerate(ops):
        w = f"assessment.proposal.ops[{i}]"
        if (
            o.op in ("replace", "withdraw")
            and o.target_id not in layer
            and o.target_id not in pending
        ):
            out.append(
                Reason(
                    "target_not_active", w, f"{o.target_id} is not an active or pending adjustment"
                )
            )
            continue
        if o.op == "withdraw":
            layer.pop(o.target_id, None)
            pending.pop(o.target_id, None)
            continue
        adj = o.adj
        _new_id(st, adj.id, f"{w}.adj.id", out)
        _check_adj(st, adj, f"{w}.adj", out, op=o.op)
        slot = (adj.category, adj.side, adj.event_key)
        if o.op == "replace":
            old = (layer.pop(o.target_id, None) or pending.pop(o.target_id)).adj
            if (old.category, old.side, old.event_key) != slot:
                out.append(
                    Reason(
                        "replace_changes_slot",
                        w,
                        "a replacement keeps the category, side and event",
                    )
                )
        elif occupied(slot) and o.op == "add" and _supersedable(layer, pending, slot, seq):
            # a later position on the slot of earlier conditional adjustments replaces them
            gone = [k for k, x in (*layer.items(), *pending.items())
                    if (x.adj.category, x.adj.side, x.adj.event_key) == slot]  # fmt: skip
            for k in gone:
                layer.pop(k, None)
                pending.pop(k, None)
            layer[adj.id] = ActiveAdjustment(adj, a.confidence, origin, supersedes=tuple(gone))
            continue
        elif occupied(slot):
            out.append(
                Reason(
                    "implicit_accumulation",
                    w,
                    "an active or pending adjustment already covers this category, "
                    "side and event: replace it instead",
                )
            )
        if o.op == "override" and any(
            x.adj.research_ref == adj.research_ref for x in (*layer.values(), *pending.values())
        ):
            out.append(
                Reason("duplicate_override", w, "this research effect is already overridden")
            )
        layer[adj.id] = ActiveAdjustment(adj, a.confidence, origin)
    if out:
        raise JudgementRejected(out)
    return list(layer.values()), pending


# -------------------------------------------------------------------------- threads
@dataclass(frozen=True)
class Round:
    seq: int
    kind: str
    actor: str
    content: dict
    content_hash: str
    previous_hash: str
    snapshot: dict | None
    round_hash: str


@dataclass(frozen=True)
class Thread:
    header: dict
    header_hash: str
    initial_snapshot: dict
    rounds: tuple[Round, ...] = ()

    @property
    def last_hash(self) -> str:
        return self.rounds[-1].round_hash if self.rounds else self.header_hash


def _initial(anchor: Anchor) -> dict:
    return _evaluate(State(anchor), [], None)


def open_thread(
    run,
    problems,
    *,
    anchor="original",
    carried_from: dict | None = None,
    thread_id: str | None = None,
) -> Thread:
    """A new collaborative thread on the original sealed research or one approved formal
    revision. Reads the run only. ``thread_id`` (a new UUID when omitted) makes every
    thread's header, and so its hash chain, unique even when several threads share an
    anchor (F4)."""
    an = anchor_of(run, problems, anchor)
    initial = _initial(an)
    header = sealing.plain(
        {
            "schema": THREAD_SCHEMA,
            "thread_id": str(uuid.UUID(str(thread_id))) if thread_id else str(uuid.uuid4()),
            "contract": judgement.CONTRACT,
            "collaborative_policy": COLLAB_POLICY_VERSION,
            "run_id": run.id,
            "record_hash": run.record_hash,
            "state": an.state,
            "anchor": an.header(),
            "approved_revision_at_open": an.approved_at_open,
            "baseline_fingerprint": an.baseline_fingerprint,
            "matchup_identity": list(an.matchup_identity) if an.matchup_identity else None,
            "carried_from": carried_from,
            # the initial snapshot and its sealed analytics, bound into the header hash
            "initial_snapshot_hash": initial["snapshot_hash"],
            "initial_analytics_hash": initial["analytics_hash"],
        }
    )
    return Thread(header, sealing.digest(header), initial)


def _anchor_for(thread: Thread, run, problems) -> Anchor:
    h = thread.header
    an = anchor_of(
        run, problems, "original" if h["anchor"]["kind"] == "original" else h["anchor"]["seq"]
    )
    if (run.id, run.record_hash, an.anchor_hash) != (
        h["run_id"],
        h["record_hash"],
        h["anchor"]["anchor_hash"],
    ):
        raise ThreadRefused("the thread's anchor does not match the sealed research")
    return replace(an, approved_at_open=h["approved_revision_at_open"])


def status(thread: Thread, run, current: dict | None = None) -> str:
    """Derived, never stored: ``out_of_date`` when the current baseline fingerprint or
    matchup identity (supplied by the caller) differs from the thread's;
    ``anchor_superseded`` when a formal revision was approved after the thread opened;
    otherwise ``active``. Superseded and out-of-date threads stay readable."""
    h = thread.header
    if current is not None and (
        current.get("baseline_fingerprint", h["baseline_fingerprint"]) != h["baseline_fingerprint"]
        or current.get("matchup_identity", h["matchup_identity"]) != h["matchup_identity"]
    ):
        return "out_of_date"
    approved = _approved(run)
    if approved and max(approved) > h["approved_revision_at_open"]:
        return "anchor_superseded"
    return "active"


def _process(st: State, kind: str, content: dict, seq: int, parent_hash: str) -> dict | None:
    """Apply one round to the replay state; returns the new snapshot (or None)."""
    if kind == "argument":
        _argument(st, content)
        return None
    if kind == "assessment":
        result = _assessment(st, content, seq)
        if result is None:
            if st.layer:  # re-validate: a reassessment may remove an active basis
                _evaluate(st, list(st.layer.values()), parent_hash, st.pending)
            return None
        layer, pending = result
        snap = _evaluate(st, layer, parent_hash, pending)
        st.layer = {a.adj.id: a for a in layer}
        st.pending = pending
        return snap
    if kind == "agreement":
        ag = judgement.parse_agreement(content)
        out = []
        if ag.snapshot_hash != st.snapshot["snapshot_hash"]:
            out.append(
                Reason(
                    "agreement_not_current_snapshot",
                    "agreement.snapshot_hash",
                    "agreement is tied to the current snapshot",
                )
            )
        open_conditions = {c for a in st.layer.values() for c in a.adj.condition_ids}
        if st.last_assessment is not None and st.last_assessment.outcome == "conditional_agreement":
            open_conditions |= {c.id for c in st.last_assessment.conditions}
        if open_conditions and not ag.conditional:
            out.append(
                Reason(
                    "unconditional_agreement_with_open_conditions",
                    "agreement.conditional",
                    "conditional positions are never agreed as unconditional",
                )
            )
        if ag.conditional:
            if not open_conditions:
                out.append(
                    Reason(
                        "conditional_agreement_without_conditions",
                        "agreement",
                        "nothing in the scenario is conditional",
                    )
                )
            if (
                not set(ag.condition_ids)
                >= {c for a in st.layer.values() for c in a.adj.condition_ids}
                or not set(ag.condition_ids) <= open_conditions
                or not ag.condition_ids
            ):
                out.append(
                    Reason(
                        "agreement_conditions_mismatch",
                        "agreement.condition_ids",
                        "name every condition of the conditional adjustments",
                    )
                )
        if out:
            raise JudgementRejected(out)
        st.agreements[seq] = {"snapshot_hash": ag.snapshot_hash, "withdrawn": False}
        return None
    if kind == "agreement_withdrawn":
        w = judgement.parse_agreement_withdrawn(content)
        rec = st.agreements.get(w.agreement_seq)
        if rec is None or rec["withdrawn"]:
            raise JudgementRejected(
                [
                    Reason(
                        "unknown_agreement",
                        "agreement_withdrawn.agreement_seq",
                        "an active agreement round",
                    )
                ]
            )
        rec["withdrawn"] = True
        return None
    if kind == "carry_forward":
        return _carry(st, content, seq, parent_hash)
    raise JudgementRejected([Reason("invalid_round_kind", "kind", kind)])


def _carry(st: State, content: dict, seq: int, parent_hash: str) -> dict:
    """Owner-initiated carry-forward onto a new anchor (D6). The copied elements (with
    Lucy's standing) and conditions are re-validated against the new anchor, but every
    carried adjustment enters as **pending reassessment**: excluded from the values and
    never treated as substantively reassessed just because it is numerically valid. It
    becomes active only when a later Lucy assessment replaces it (re-stating its basis
    and incremental rationale against the new anchor) or is withdrawn. Reasons record
    research effects of the same event that changed between the anchors, override
    references the new anchor no longer supports and State B incorporation reviews."""
    if seq != 1:
        raise JudgementRejected(
            [Reason("carry_forward_not_first", "kind", "only as the first round")]
        )
    out: list[Reason] = []
    anchor = st.anchor
    for i, d in enumerate(content.get("elements") or ()):
        try:
            e = judgement._element(
                p := judgement._P(), d.get("element"), f"carry.elements[{i}]", lucy=False
            )
            p.done()
        except JudgementInvalid as exc:
            raise JudgementRejected(exc.reasons) from None
        _new_id(st, e.id, f"carry.elements[{i}]", out)
        es = ElementState(
            e,
            "carried",
            kind=d.get("kind"),
            standing=d.get("standing"),
            market_basis=bool(d.get("market_basis")),
            bearing=d.get("bearing"),
        )
        if es.kind not in judgement.ELEMENT_KINDS or es.standing not in judgement.STANDINGS:
            out.append(Reason("invalid_carried_element", f"carry.elements[{i}]", e.id))
        st.elements[e.id] = es
    notes: list = []
    for e in list(st.elements.values()):
        if e.kind:
            _check_classification(st, e.element, e.kind, f"carry.elements.{e.element.id}", out,
                                  standing=e.standing, notes=notes)  # fmt: skip
    for code, where, eid, text in notes:
        if code == "inference_qualitative_only" and eid in st.elements:
            st.elements[eid].qualitative_only = True
        st.disclosures.append((seq, code, where, text))
    for c in content.get("conditions") or ():
        cond = judgement.Condition(c["id"], c["text"], c["kind"], tuple(c.get("excludes") or ()))
        st.conditions[cond.id] = cond
        st.used_ids.add(cond.id)
    old = {e["ref"]: e for e in content.get("source_anchor_effects") or ()}
    pending = {}
    for i, d in enumerate(content.get("active_layer") or ()):
        p = judgement._P()
        adj = judgement._adjustment(p, d.get("adj"), f"carry.active_layer[{i}]")
        if p.reasons:
            raise JudgementRejected(p.reasons)
        _new_id(st, adj.id, f"carry.active_layer[{i}]", out)
        reasons = ["carried_requires_reassessment"]
        keys = {adj.event_key} | {
            anchor.evidence[r].event_key
            for b in adj.basis
            if b in st.elements
            for r in st.elements[b].element.evidence_ids
            if r in anchor.evidence
        }
        if adj.relation == "overrides_research_effect":
            new_eff = anchor.effect(adj.research_ref)
            before = old.get(adj.research_ref)
            if new_eff is None or (new_eff.category, new_eff.side) != (adj.category, adj.side):
                reasons.append("research_ref_invalid_in_new_anchor")
            elif before is None or str(new_eff.value) != before["value"]:
                reasons.append("anchor_research_effect_changed")
        now = sorted(
            (e.ref, str(e.value))
            for e in anchor.effects
            if e.side == adj.side and keys & set(e.event_keys)
        )
        then = sorted(
            (e["ref"], e["value"])
            for e in old.values()
            if e["side"] == adj.side and keys & set(e["event_keys"])
        )
        if now != then and "anchor_research_effect_changed" not in reasons:
            reasons.append("anchor_research_effect_changed")
        if anchor.state == "B":
            reasons.append("state_b_incorporation_review")
        pending[adj.id] = ActiveAdjustment(
            adj,
            d["confidence"],
            {"round": seq, "carried": d["origin"]},
            pending_reasons=tuple(reasons),
        )
    if out:
        raise JudgementRejected(out)
    snap = _evaluate(st, [], parent_hash, pending)
    st.layer, st.pending = {}, pending
    return snap


def _round(
    thread_hash: str,
    seq: int,
    kind: str,
    actor: str,
    content: dict,
    previous: str,
    snap: dict | None,
) -> Round:
    content = sealing.plain(content)
    ch = sealing.digest(content)
    rh = sealing.digest(
        {
            "schema": ROUND_SCHEMA,
            "header_hash": thread_hash,
            "previous_hash": previous,
            "seq": seq,
            "kind": kind,
            "actor": actor,
            "content_hash": ch,
            "snapshot_hash": snap["snapshot_hash"] if snap else None,
            "analytics_hash": snap["analytics_hash"] if snap else None,
        }
    )
    return Round(seq, kind, actor, content, ch, previous, snap, rh)


def _replay_state(thread: Thread, an: Anchor) -> State:
    st = State(an, snapshot=thread.initial_snapshot)
    for r in thread.rounds:
        snap = _process(st, r.kind, r.content, r.seq, st.snapshot["snapshot_hash"])
        if snap is not None:
            st.snapshot = snap
    return st


def disclosures(thread: Thread, run, problems) -> list[dict]:
    """The deterministic disclosures of a thread's accepted rounds (P9-C2B-PREMISES),
    recomputed by replay: never stored, never part of a hashed snapshot."""
    st = _replay_state(thread, _anchor_for(thread, run, problems))
    return [{"seq": q, "code": c, "where": w, "text": t} for q, c, w, t in st.disclosures]


def append(
    thread: Thread,
    run,
    problems,
    *,
    kind: str,
    actor: str,
    content: dict,
    current: dict | None = None,
) -> Thread:
    """Validate one new round and return the extended thread (the input is unchanged).
    Superseded or out-of-date threads, wrong actors and invalid content are refused."""
    if kind not in judgement.ROUND_KINDS:
        raise JudgementRejected([Reason("invalid_round_kind", "kind", str(kind))])
    if judgement.ROUND_ACTORS[kind] != actor:
        raise JudgementRejected(
            [
                Reason(
                    "actor_not_permitted",
                    "actor",
                    f"{kind} rounds are authored by the {judgement.ROUND_ACTORS[kind]}",
                )
            ]
        )
    if kind == "carry_forward" and thread.header.get("carried_from") is None:
        raise JudgementRejected(
            [
                Reason(
                    "carry_forward_without_source",
                    "kind",
                    "open the thread with carry_forward provenance",
                )
            ]
        )
    if not replayable(thread.header):
        raise ThreadRefused("the thread was recorded under rules this code cannot replay")
    an = _anchor_for(thread, run, problems)
    if status(thread, run, current) != "active":
        raise ThreadRefused(f"the thread is {status(thread, run, current)}: no new rounds")
    st = _replay_state(thread, an)
    seq = len(thread.rounds) + 1
    try:
        snap = _process(st, kind, content, seq, st.snapshot["snapshot_hash"])
    except JudgementInvalid as exc:
        raise JudgementRejected(exc.reasons) from None
    r = _round(thread.header_hash, seq, kind, actor, content, thread.last_hash, snap)
    return replace(thread, rounds=(*thread.rounds, r))


def replayable(header: dict) -> bool:
    """Whether this code may replay a thread recorded under ``header``'s rules."""
    return (
        header.get("schema") in SUPPORTED_THREAD_SCHEMAS
        and header.get("collaborative_policy") in REPLAY_POLICIES
    )


def _snapshot_integrity(label: str, snap: dict | None, out: list) -> None:
    """A stored snapshot matches its own hashes: the hashed body, and the sealed
    analytics (which must name that snapshot)."""
    if snap is None:
        return
    body = {k: v for k, v in snap.items() if k not in _SEALED_OUTSIDE_BODY}
    if sealing.digest(body) != snap.get("snapshot_hash"):
        out.append(f"{label} does not match its hash")
    a, ah = snap.get("analytics"), snap.get("analytics_hash")
    if (a is None) != (ah is None) or (a is None) != (snap.get("finals") is None):
        out.append(f"{label} analytics are incomplete")
    elif a is not None and (
        sealing.digest(a) != ah or a.get("snapshot_hash") != snap.get("snapshot_hash")
    ):
        out.append(f"{label} analytics do not match their seal")


_SEALED_OUTSIDE_BODY = ("snapshot_hash", "analytics", "analytics_hash")


def _integrity(thread: Thread) -> list[str]:
    """Hashes only (no replay): header, initial snapshot, every round's content,
    snapshot and analytics, and the chain. Possible for any recorded version."""
    out: list[str] = []
    h = thread.header
    if sealing.digest(h) != thread.header_hash:
        out.append("thread header does not match its hash")
    init = thread.initial_snapshot
    _snapshot_integrity("initial snapshot", init, out)
    if init is None or (h.get("initial_snapshot_hash"), h.get("initial_analytics_hash")) != (
        init.get("snapshot_hash"),
        init.get("analytics_hash"),
    ):
        out.append("initial snapshot is not the one bound into the thread header")
    previous = thread.header_hash
    for i, r in enumerate(thread.rounds, start=1):
        if r.seq != i:
            out.append(f"round {r.seq} is out of sequence")
        if r.previous_hash != previous:
            out.append(f"round {r.seq} is not linked to its predecessor")
        if judgement.ROUND_ACTORS.get(r.kind) != r.actor:
            out.append(f"round {r.seq} has an actor not permitted for {r.kind} rounds")
        _snapshot_integrity(f"round {r.seq} snapshot", r.snapshot, out)
        expect = _round(
            thread.header_hash, r.seq, r.kind, r.actor, r.content, r.previous_hash, r.snapshot
        )
        if expect.content_hash != r.content_hash or expect.round_hash != r.round_hash:
            out.append(f"round {r.seq} does not match its hash")
        previous = r.round_hash
    return out


def _analytics_check(label: str, stored: dict | None, out: list, notices: list) -> str:
    """Compare sealed analytics with a recalculation only where the recorded Goal Model
    and calculation versions are the running ones; otherwise the sealed original stands
    (integrity already verified) and is reported as preserved, never re-derived."""
    if stored is None or stored.get("analytics") is None:
        return "none"
    a = stored["analytics"]
    current = (goal_model.GOAL_MODEL_VERSION, CALCULATION_VERSION)
    if (a.get("goal_model_version"), a.get("calculation_version")) != current:
        notices.append(
            f"{label}: original analytics preserved as calculated under Goal Model "
            f"{a.get('goal_model_version')} (calculation {a.get('calculation_version')}); "
            f"not recomputed under Goal Model {current[0]} (calculation {current[1]})"
        )
        return "original_preserved"
    if analytics_for(stored) != a:
        out.append(f"{label} analytics do not reproduce under their own Goal Model")
        return "failed"
    return "reproduced"


def verify_report(thread: Thread, run, problems) -> dict:
    """Verification in four separately reported parts (F4):

    * ``integrity``: header, snapshots, sealed analytics and round chain match their
      hashes; possible for any recorded version, no replay needed.
    * ``replay``: every round re-validated from the anchor under the thread's recorded
      collaborative policy, each snapshot body reproduced exactly. A policy or thread
      schema this code does not support is ``not_reproducible`` (never interpreted
      under the current rules).
    * ``analytics``: sealed historical analytics recalculated and compared exactly when
      they were recorded under the running Goal Model and calculation versions
      (``reproduced``); otherwise ``original_preserved`` with a notice.
    * Recalculation under a newer Goal Model is never part of verification
      (:func:`recalculate`, separately labelled).

    ``problems`` empty means the thread may be trusted; any problem means it must be
    refused as a whole."""
    problems_out: list[str] = []
    notices: list[str] = []
    report = {
        "problems": problems_out,
        "notices": notices,
        "integrity": "verified",
        "replay": "not_attempted",
        "analytics": "none",
    }
    problems_out += _integrity(thread)
    if problems_out:
        report["integrity"] = "failed"
        return report
    if not replayable(thread.header):
        report["replay"] = "not_reproducible"
        notices.append(
            "recorded under thread schema "
            f"{thread.header.get('schema')} and collaborative policy "
            f"{thread.header.get('collaborative_policy')}, which this code does not replay"
        )
        return report
    try:
        an = _anchor_for(thread, run, problems)
    except ThreadRefused as exc:
        problems_out.append(str(exc))
        report["replay"] = "failed"
        return report
    body = lambda s: {k: v for k, v in s.items() if k not in _SEALED_OUTSIDE_BODY}  # noqa: E731
    statuses: list[str] = []
    initial = _initial(an)
    if body(initial) != body(thread.initial_snapshot):
        problems_out.append("initial snapshot does not reproduce")
    statuses.append(_analytics_check("initial snapshot", thread.initial_snapshot,
                                     problems_out, notices))  # fmt: skip
    st = State(an, snapshot=thread.initial_snapshot)
    for r in thread.rounds:
        try:
            snap = _process(st, r.kind, r.content, r.seq, st.snapshot["snapshot_hash"])
        except (JudgementRejected, JudgementInvalid) as exc:
            problems_out.append(f"round {r.seq} no longer validates: {exc}")
            report["replay"] = "failed"
            return report
        if (snap is None) != (r.snapshot is None) or (
            snap is not None and body(snap) != body(r.snapshot)
        ):
            problems_out.append(f"round {r.seq} snapshot does not reproduce")
        if r.snapshot is not None:
            st.snapshot = r.snapshot
            statuses.append(_analytics_check(f"round {r.seq} snapshot", r.snapshot,
                                             problems_out, notices))  # fmt: skip
    report["replay"] = "failed" if any("reproduce" in x for x in problems_out) else "reproduced"
    for s_ in ("failed", "original_preserved", "reproduced"):
        if s_ in statuses:
            report["analytics"] = s_
            break
    return report


def verify(thread: Thread, run, problems) -> list[str]:
    """All problems (integrity, replay and analytics); see :func:`verify_report`."""
    return verify_report(thread, run, problems)["problems"]


def current_snapshot(thread: Thread) -> dict:
    for r in reversed(thread.rounds):
        if r.snapshot is not None:
            return r.snapshot
    return thread.initial_snapshot


def carry_forward(source: Thread, run, problems, *, anchor, thread_id: str | None = None) -> Thread:
    """An explicit, owner-initiated new thread on ``anchor`` whose first round copies the
    source thread's active layer and the elements and conditions it relies on, fully
    re-validated against the new anchor. Never automatic; same run only."""
    if source.header["run_id"] != run.id:
        raise ThreadRefused("carry-forward stays within the same research run")
    src_anchor = _anchor_for(source, run, problems)
    st = _replay_state(source, src_anchor)
    snap = current_snapshot(source)
    carried = [*st.layer.values(), *st.pending.values()]
    needed, stack = set(), [b for a in carried for b in a.adj.basis]
    while stack:
        i = stack.pop()
        if i in needed or i not in st.elements:
            continue
        needed.add(i)
        stack += list(st.elements[i].element.premises)
    elements = [
        {
            "element": _element_record(st.elements[i].element),
            "kind": st.elements[i].kind,
            "standing": st.elements[i].standing,
            "market_basis": st.elements[i].market_basis,
            "bearing": st.elements[i].bearing,
        }
        for i in st.elements
        if i in needed
    ]
    cond_ids = {c for a in carried for c in a.adj.condition_ids}
    conditions = [
        {"id": c.id, "text": c.text, "kind": c.kind, "excludes": list(c.excludes)}
        for c in st.conditions.values()
        if c.id in cond_ids
    ]
    layer = [
        {"adj": _adj_input(a.adj), "confidence": a.confidence, "origin": a.origin} for a in carried
    ]
    source_effects = [
        {
            "ref": e.ref,
            "category": e.category,
            "side": e.side,
            "value": str(e.value),
            "event_keys": list(e.event_keys),
        }
        for e in src_anchor.effects
    ]
    new = open_thread(
        run,
        problems,
        anchor=anchor,
        carried_from={"thread": source.header_hash, "snapshot_hash": snap["snapshot_hash"]},
        thread_id=thread_id,
    )
    return append(
        new,
        run,
        problems,
        kind="carry_forward",
        actor="owner",
        content={
            "kind": "carry_forward",
            "elements": elements,
            "conditions": conditions,
            "active_layer": layer,
            "source_anchor_effects": source_effects,
        },
    )


def _element_record(e: judgement.Element) -> dict:
    d = {
        "id": e.id,
        "text": e.text,
        "evidence_ids": list(e.evidence_ids),
        "premises": list(e.premises),
    }
    if e.external_reference:
        d["external_reference"] = e.external_reference
    return d


def _adj_input(a: judgement.Adjustment) -> dict:
    d = {
        "id": a.id,
        "category": a.category,
        "side": a.side,
        "event_key": a.event_key,
        "mechanism": a.mechanism,
        "value": str(a.value),
        "relation": a.relation,
        "basis": list(a.basis),
        "conditional": a.conditional,
        "condition_ids": list(a.condition_ids),
    }
    for k in ("research_ref", "magnitude_basis", "incorporation_basis", "incremental_rationale"):
        if getattr(a, k) is not None:
            d[k] = getattr(a, k)
    return d


__all__ = [
    "COLLAB_POLICY_VERSION",
    "COLLAB_RULES",
    "CALCULATION_VERSION",
    "REPLAY_POLICIES",
    "disclosures",
    "Anchor",
    "JudgementRejected",
    "Thread",
    "ThreadRefused",
    "anchor_of",
    "append",
    "carry_forward",
    "current_snapshot",
    "analytics_for",
    "recalculate",
    "replayable",
    "open_thread",
    "status",
    "verify",
    "verify_report",
]
