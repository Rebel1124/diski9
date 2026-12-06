"""Collaborative analytical judgement contracts, ``judgement/1`` (CP9.5-F3).

P9-CP95F-F0 sections 6 to 9 and 20.5 to 20.8 (decisions D4 to D6). This module holds the
structured contracts and their strict parsing; :mod:`.scenario` holds the collaborative
numerical policy, the scenario operations, snapshots and thread replay.

Four things stay separate concepts:

1. **Lucy's original independent sealed research** (the run record, never changed).
2. **Formally validated research revisions** (the revision chain, never changed).
3. **Collaborative analytical judgement** (this module): owner arguments, Lucy's
   assessments and the scenario they lead to, anchored to (1) or to one approved (2).
4. **The owner's explicitly approved Your View** (CP9.7; nothing here writes it).

An owner argument is broken into **elements**. Lucy classifies each element herself
(the owner's suggested kind is kept separately and never governs) and gives it a
standing. Her assessment may agree fully, partly or conditionally, offer an alternative
interpretation or recommendation, or disagree respectfully; no rule pushes her towards
agreement or disagreement. Lucy may contribute her own elements (for example a research
fact that cuts the other way) so that an alternative recommendation has a stated basis.

In CP9.5-F the contracts are structured inputs (synthetic in tests); generating them
from conversation is CP9.6 and judging their quality is C2b. ``rationale``, ``note``,
``uncertainty`` and ``alternative`` are authored user-facing text: provider reasoning
content is never requested, read, logged or stored.

No market fields exist in any contract (strict parsing refuses unknown fields), so odds,
prices, expected value or edge can never be stored as part of a judgement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from . import policy
from .contracts import Reason
from .framework import RESEARCH_KEYS, SIDES

CONTRACT = "judgement/1"

ELEMENT_KINDS = (
    "verified_fact",  # supported by usable sealed research evidence (traceable, cited)
    "credible_observation",  # plausible, from a credible but unverified source
    "owner_observation",  # the owner's own first-hand viewing or knowledge
    "inference",  # a reasoned conclusion drawn from named premises
    "subjective_judgement",  # analytical opinion where reasonable people differ
    "assumption",  # a premise taken as given for the scenario
    "uncertainty",  # an explicit statement of what is unknown
    "speculation",  # unsupported conjecture
)
STANDINGS = ("accepted", "accepted_with_reservations", "not_accepted", "unresolved")
# how an element bears on the argued conclusion (Lucy's view): supporting, countervailing
# or context; recorded for transparent reasoning, not used numerically
BEARINGS = ("supports", "counters", "context")
ACCEPTED = ("accepted", "accepted_with_reservations")
OUTCOMES = (
    "full_agreement",
    "partial_agreement",
    "conditional_agreement",
    "constructive_disagreement",
)
CONDITION_KINDS = ("factual_resolvable", "assumption")
OPS = ("add", "replace", "withdraw", "override")
RELATIONS = ("adds_to_research", "overrides_research_effect")
ROUND_KINDS = ("argument", "assessment", "agreement", "agreement_withdrawn", "carry_forward")
# who may author each round kind (trusted server-side identity in F4; structural here)
ROUND_ACTORS = {
    "argument": "owner",
    "assessment": "assistant",
    "agreement": "owner",
    "agreement_withdrawn": "owner",
    "carry_forward": "owner",
}
ID_RX = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,31}$")
VALUE_RX = re.compile(r"^-?\d{1,2}(\.\d{1,2})?$")
REF_RX = re.compile(r"^categories\.([a-z]+)\.effects\[(\d+)\]$")
MAX_TEXT = policy.MAX_RATIONALE
MAX_SHORT = 200
MAX_ELEMENTS = 12
MAX_OPS = 10


class JudgementInvalid(ValueError):
    """Structural problems in a judgement contract (all reasons collected)."""

    def __init__(self, reasons: list[Reason]):
        self.reasons = tuple(reasons)
        super().__init__("; ".join(f"{r.code} at {r.where}" for r in reasons))


# ------------------------------------------------------------------------------ types
@dataclass(frozen=True)
class Element:
    id: str
    text: str
    evidence_ids: tuple[str, ...]  # sealed research evidence ids: traceability only
    premises: tuple[str, ...]  # element ids an inference draws on
    external_reference: str | None  # owner-supplied, never fetched in CP9.5-F
    suggested_kind: str | None  # the owner's suggestion; never governs
    confidence: str | None  # the author's own confidence, informative only
    kind: str | None = None  # Lucy's classification (her own elements only)
    bearing: str | None = None  # Lucy's own elements: supports, counters or context


@dataclass(frozen=True)
class Argument:
    id: str
    category: str | None  # None with general=True
    side: str | None
    event_key: str | None
    general: bool
    claim_summary: str
    suggested_value: Decimal | None  # the owner's suggested scenario change, if any
    elements: tuple[Element, ...]


@dataclass(frozen=True)
class ElementAssessment:
    element_id: str
    kind: str  # Lucy's classification
    standing: str
    note: str
    market_basis: bool  # relies on market prices, movement or EV as its reason
    bearing: str = "supports"  # Lucy's view of how the element bears on the claim


@dataclass(frozen=True)
class Condition:
    id: str
    text: str
    kind: str
    excludes: tuple[str, ...] = ()  # conditions it cannot hold together with


@dataclass(frozen=True)
class Adjustment:
    id: str
    category: str
    side: str
    event_key: str
    mechanism: str
    value: Decimal
    relation: str
    research_ref: str | None
    basis: tuple[str, ...]
    conditional: bool
    condition_ids: tuple[str, ...]
    magnitude_basis: str | None
    incorporation_basis: str | None  # State B only
    # what the analytical anchor does not already reflect (required when the same
    # underlying event already carries a research effect, and for every override)
    incremental_rationale: str | None = None


@dataclass(frozen=True)
class Op:
    op: str
    target_id: str | None
    adj: Adjustment | None


@dataclass(frozen=True)
class Assessment:
    id: str
    argument_id: str
    outcome: str
    reconsiders: str | None
    element_assessments: tuple[ElementAssessment, ...]
    elements: tuple[Element, ...]  # Lucy's own contributed elements (classified)
    rationale: str
    alternative: str | None  # Lucy's alternative interpretation or recommendation
    conditions: tuple[Condition, ...]
    uncertainty: str
    confidence: str
    ops: tuple[Op, ...] | None  # None: discussion without numbers


@dataclass(frozen=True)
class Agreement:
    snapshot_hash: str
    conditional: bool
    condition_ids: tuple[str, ...]


@dataclass(frozen=True)
class AgreementWithdrawn:
    agreement_seq: int


# ------------------------------------------------------------------------------ parser
class _P:
    def __init__(self):
        self.reasons: list[Reason] = []

    def bad(self, code, where, text):
        self.reasons.append(Reason(code, where, text))

    def obj(self, v, where, required, optional=()):
        if not isinstance(v, dict):
            self.bad("not_an_object", where, "expected an object")
            return {}
        for k in sorted(set(v) - set(required) - set(optional)):
            self.bad("unknown_field", f"{where}.{k}", "field not in the judgement contract")
        for k in required:
            if k not in v:
                self.bad("missing_field", f"{where}.{k}", "required")
        return v

    def text(self, d, k, where, *, limit=MAX_TEXT, allow_empty=False, optional=False):
        v = d.get(k)
        if v is None and optional:
            return None
        if not isinstance(v, str) or (not allow_empty and not v.strip()) or len(v) > limit:
            self.bad("invalid_text", f"{where}.{k}", f"text of 1-{limit} characters")
            return ""
        return v

    def ident(self, v, where):
        if not isinstance(v, str) or not ID_RX.match(v):
            self.bad("invalid_id", where, "an identifier (letters, digits, . _ -)")
            return ""
        return v

    def enum(self, v, where, allowed, *, optional=False):
        if v is None and optional:
            return None
        if v not in allowed:
            self.bad("invalid_value", where, f"one of {', '.join(allowed)}")
            return allowed[0]
        return v

    def ids(self, v, where, *, optional=True):
        if v is None and optional:
            return ()
        if not isinstance(v, list):
            self.bad("not_a_list", where, "expected a list of identifiers")
            return ()
        return tuple(self.ident(x, f"{where}[{i}]") for i, x in enumerate(v))

    def boolean(self, v, where):
        if not isinstance(v, bool):
            self.bad("invalid_value", where, "true or false")
            return False
        return v

    def value(self, v, where, *, optional=False):
        if v is None and optional:
            return None
        if not isinstance(v, str) or not VALUE_RX.match(v):
            self.bad("invalid_value", where, "a decimal string with at most two places")
            return None
        try:
            return Decimal(v)
        except InvalidOperation:  # pragma: no cover - the pattern prevents it
            self.bad("invalid_value", where, "not a number")
            return None

    def done(self):
        if self.reasons:
            raise JudgementInvalid(self.reasons)


ELEMENT_FIELDS = ("id", "text")
ELEMENT_OPTIONAL = (
    "evidence_ids",
    "premises",
    "external_reference",
    "suggested_kind",
    "confidence",
)


def _element(p: _P, d, where, *, lucy: bool) -> Element:
    d = p.obj(
        d,
        where,
        ELEMENT_FIELDS + (("kind",) if lucy else ()),
        ELEMENT_OPTIONAL + (("bearing",) if lucy else ()),
    )
    return Element(
        id=p.ident(d.get("id"), f"{where}.id"),
        text=p.text(d, "text", where, limit=policy.MAX_CLAIM),
        evidence_ids=p.ids(d.get("evidence_ids"), f"{where}.evidence_ids"),
        premises=p.ids(d.get("premises"), f"{where}.premises"),
        external_reference=p.text(d, "external_reference", where, limit=MAX_SHORT, optional=True),
        suggested_kind=p.enum(
            d.get("suggested_kind"), f"{where}.suggested_kind", ELEMENT_KINDS, optional=True
        ),
        confidence=p.enum(
            d.get("confidence"), f"{where}.confidence", policy.CONFIDENCE, optional=True
        ),
        kind=p.enum(d.get("kind"), f"{where}.kind", ELEMENT_KINDS) if lucy else None,
        bearing=(
            p.enum(d.get("bearing", "supports"), f"{where}.bearing", BEARINGS) if lucy else None
        ),
    )


def _elements(p: _P, v, where, *, lucy: bool, required: bool) -> tuple[Element, ...]:
    if v is None and not required:
        return ()
    if not isinstance(v, list) or (required and not v) or len(v) > MAX_ELEMENTS:
        p.bad("invalid_elements", where, f"a list of 1-{MAX_ELEMENTS} elements")
        return ()
    out = tuple(_element(p, e, f"{where}[{i}]", lucy=lucy) for i, e in enumerate(v))
    ids = [e.id for e in out]
    if len(set(ids)) != len(ids):
        p.bad("duplicate_id", where, "element ids must be unique")
    return out


def parse_argument(raw) -> Argument:
    p = _P()
    d = p.obj(
        raw, "argument", ("kind", "id", "target", "claim_summary", "elements"), ("suggested_value",)
    )
    if d.get("kind") != "argument":
        p.bad("invalid_value", "argument.kind", "argument")
    t = d.get("target")
    general = isinstance(t, dict) and t.get("general") is True
    if general:
        p.obj(t, "argument.target", ("general",))
        category = side = event_key = None
    else:
        t = p.obj(t, "argument.target", ("category", "side"), ("event_key",))
        category = p.enum(t.get("category"), "argument.target.category", RESEARCH_KEYS)
        side = p.enum(t.get("side"), "argument.target.side", SIDES)
        event_key = p.text(t, "event_key", "argument.target", limit=MAX_SHORT, optional=True)
    arg = Argument(
        id=p.ident(d.get("id"), "argument.id"),
        category=category,
        side=side,
        event_key=event_key,
        general=general,
        claim_summary=p.text(d, "claim_summary", "argument", limit=policy.MAX_CLAIM),
        suggested_value=p.value(
            d.get("suggested_value"), "argument.suggested_value", optional=True
        ),
        elements=_elements(p, d.get("elements"), "argument.elements", lucy=False, required=True),
    )
    if general and arg.suggested_value is not None:
        p.bad(
            "suggested_value_without_target",
            "argument.suggested_value",
            "a suggested value needs a category and side",
        )
    p.done()
    return arg


ADJ_FIELDS = ("id", "category", "side", "event_key", "mechanism", "value", "relation", "basis")
ADJ_OPTIONAL = (
    "research_ref",
    "conditional",
    "condition_ids",
    "magnitude_basis",
    "incorporation_basis",
    "incremental_rationale",
)


def _or_zero(v: Decimal | None) -> Decimal:
    """Keep a parsed zero as written (Decimal("0.00") is falsy, so never use ``or``)."""
    return Decimal(0) if v is None else v


def _adjustment(p: _P, d, where) -> Adjustment:
    d = p.obj(d, where, ADJ_FIELDS, ADJ_OPTIONAL)
    category = p.enum(d.get("category"), f"{where}.category", RESEARCH_KEYS)
    mechanism = d.get("mechanism")
    if mechanism not in policy.MECHANISMS.get(category, ()):
        p.bad(
            "mechanism_not_in_category",
            f"{where}.mechanism",
            f"one of {', '.join(policy.MECHANISMS.get(category, ()))}",
        )
    return Adjustment(
        id=p.ident(d.get("id"), f"{where}.id"),
        category=category,
        side=p.enum(d.get("side"), f"{where}.side", SIDES),
        event_key=p.text(d, "event_key", where, limit=MAX_SHORT),
        mechanism=mechanism if isinstance(mechanism, str) else "",
        value=_or_zero(p.value(d.get("value"), f"{where}.value")),
        relation=p.enum(d.get("relation"), f"{where}.relation", RELATIONS),
        research_ref=p.text(d, "research_ref", where, limit=MAX_SHORT, optional=True),
        basis=p.ids(d.get("basis"), f"{where}.basis", optional=False),
        conditional=p.boolean(d.get("conditional", False), f"{where}.conditional"),
        condition_ids=p.ids(d.get("condition_ids"), f"{where}.condition_ids"),
        magnitude_basis=p.text(d, "magnitude_basis", where, optional=True),
        incorporation_basis=p.text(d, "incorporation_basis", where, optional=True),
        incremental_rationale=p.text(d, "incremental_rationale", where, optional=True),
    )


def _ops(p: _P, v, where) -> tuple[Op, ...] | None:
    if v is None:
        return None
    d = p.obj(v, where, ("ops",))
    ops = d.get("ops")
    if not isinstance(ops, list) or not ops or len(ops) > MAX_OPS:
        p.bad("invalid_ops", f"{where}.ops", f"a list of 1-{MAX_OPS} operations")
        return ()
    out = []
    for i, o in enumerate(ops):
        w = f"{where}.ops[{i}]"
        kind = o.get("op") if isinstance(o, dict) else None
        if kind == "withdraw":
            o = p.obj(o, w, ("op", "target_id"))
            out.append(Op("withdraw", p.ident(o.get("target_id"), f"{w}.target_id"), None))
        elif kind == "replace":
            o = p.obj(o, w, ("op", "target_id", "adj"))
            out.append(
                Op(
                    "replace",
                    p.ident(o.get("target_id"), f"{w}.target_id"),
                    _adjustment(p, o.get("adj"), f"{w}.adj"),
                )
            )
        elif kind in ("add", "override"):
            o = p.obj(o, w, ("op", "adj"))
            out.append(Op(kind, None, _adjustment(p, o.get("adj"), f"{w}.adj")))
        else:
            p.bad("invalid_value", f"{w}.op", f"one of {', '.join(OPS)}")
    return tuple(out)


def parse_assessment(raw) -> Assessment:
    p = _P()
    d = p.obj(
        raw,
        "assessment",
        (
            "kind",
            "id",
            "argument_id",
            "outcome",
            "element_assessments",
            "rationale",
            "uncertainty",
            "confidence",
        ),
        ("reconsiders", "elements", "alternative", "conditions", "proposal"),
    )
    if d.get("kind") != "assessment":
        p.bad("invalid_value", "assessment.kind", "assessment")
    eas = d.get("element_assessments")
    if not isinstance(eas, list) or not eas:
        p.bad(
            "invalid_element_assessments",
            "assessment.element_assessments",
            "every element of the argument is assessed",
        )
        eas = []
    parsed_eas = []
    for i, e in enumerate(eas):
        w = f"assessment.element_assessments[{i}]"
        e = p.obj(e, w, ("element_id", "kind", "standing", "note"), ("market_basis", "bearing"))
        parsed_eas.append(
            ElementAssessment(
                element_id=p.ident(e.get("element_id"), f"{w}.element_id"),
                kind=p.enum(e.get("kind"), f"{w}.kind", ELEMENT_KINDS),
                standing=p.enum(e.get("standing"), f"{w}.standing", STANDINGS),
                note=p.text(e, "note", w, limit=policy.MAX_NOTE),
                market_basis=p.boolean(e.get("market_basis", False), f"{w}.market_basis"),
                bearing=p.enum(e.get("bearing", "supports"), f"{w}.bearing", BEARINGS),
            )
        )
    conds = d.get("conditions") or []
    parsed_conds = []
    if not isinstance(conds, list):
        p.bad("not_a_list", "assessment.conditions", "expected a list")
        conds = []
    for i, c in enumerate(conds):
        w = f"assessment.conditions[{i}]"
        c = p.obj(c, w, ("id", "text", "kind"), ("excludes",))
        parsed_conds.append(
            Condition(
                p.ident(c.get("id"), f"{w}.id"),
                p.text(c, "text", w, limit=policy.MAX_NOTE),
                p.enum(c.get("kind"), f"{w}.kind", CONDITION_KINDS),
                p.ids(c.get("excludes"), f"{w}.excludes"),
            )
        )
    a = Assessment(
        id=p.ident(d.get("id"), "assessment.id"),
        argument_id=p.ident(d.get("argument_id"), "assessment.argument_id"),
        outcome=p.enum(d.get("outcome"), "assessment.outcome", OUTCOMES),
        reconsiders=(
            None
            if d.get("reconsiders") is None
            else p.ident(d.get("reconsiders"), "assessment.reconsiders")
        ),
        element_assessments=tuple(parsed_eas),
        elements=_elements(p, d.get("elements"), "assessment.elements", lucy=True, required=False),
        rationale=p.text(d, "rationale", "assessment"),
        alternative=p.text(d, "alternative", "assessment", optional=True),
        conditions=tuple(parsed_conds),
        uncertainty=p.text(d, "uncertainty", "assessment", allow_empty=True),
        confidence=p.enum(d.get("confidence"), "assessment.confidence", policy.CONFIDENCE),
        ops=_ops(p, d.get("proposal"), "assessment.proposal"),
    )
    p.done()
    return a


def parse_agreement(raw) -> Agreement:
    p = _P()
    d = p.obj(raw, "agreement", ("kind", "snapshot_hash", "conditional"), ("condition_ids",))
    if d.get("kind") != "agreement":
        p.bad("invalid_value", "agreement.kind", "agreement")
    h = d.get("snapshot_hash")
    if not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h):
        p.bad("invalid_value", "agreement.snapshot_hash", "a snapshot hash")
    a = Agreement(
        h if isinstance(h, str) else "",
        p.boolean(d.get("conditional"), "agreement.conditional"),
        p.ids(d.get("condition_ids"), "agreement.condition_ids"),
    )
    p.done()
    return a


def parse_agreement_withdrawn(raw) -> AgreementWithdrawn:
    p = _P()
    d = p.obj(raw, "agreement_withdrawn", ("kind", "agreement_seq"))
    if d.get("kind") != "agreement_withdrawn":
        p.bad("invalid_value", "agreement_withdrawn.kind", "agreement_withdrawn")
    seq = d.get("agreement_seq")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        p.bad("invalid_value", "agreement_withdrawn.agreement_seq", "a round number")
        seq = 0
    p.done()
    return AgreementWithdrawn(seq)


__all__ = [
    "ACCEPTED",
    "BEARINGS",
    "CONTRACT",
    "ELEMENT_KINDS",
    "OUTCOMES",
    "ROUND_ACTORS",
    "ROUND_KINDS",
    "STANDINGS",
    "Adjustment",
    "Agreement",
    "AgreementWithdrawn",
    "Argument",
    "Assessment",
    "Condition",
    "Element",
    "ElementAssessment",
    "JudgementInvalid",
    "Op",
    "parse_agreement",
    "parse_agreement_withdrawn",
    "parse_argument",
    "parse_assessment",
]
