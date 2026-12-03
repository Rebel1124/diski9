"""Strict JSON output schema for research providers, per baseline state (CP9.2-B).

Generated from the parser's own field lists and enumerations in ``contracts`` and
``policy``, so the contract has one definition: tests check that every field the
parser knows appears here with the same required/optional status and the same
allowed values. Shaped for strict structured outputs (every property listed in
``required``, ``additionalProperties: false``; optional fields are nullable).

The schema shapes the response; it does not replace validation. The parser and the
validator still reject anything invalid (no clamping).
"""

from __future__ import annotations

from . import contracts as c
from . import policy
from .framework import EVIDENCE_CLASSES, RESEARCH_KEYS, SIDES

STR = {"type": "string"}
NSTR = {"type": ["string", "null"]}
BOOL = {"type": "boolean"}


def _enum(values, nullable=False) -> dict:
    vals = list(values) + ([None] if nullable else [])
    return {"type": ["string", "null"] if nullable else "string", "enum": vals}


def _obj(props: dict, required_fields: tuple, optional_fields: tuple) -> dict:
    assert set(props) == set(required_fields) | set(optional_fields), sorted(
        set(props) ^ (set(required_fields) | set(optional_fields))
    )
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": props,
        "required": list(required_fields) + list(optional_fields),
    }


ALL_MECHANISMS = sorted({m for ms in policy.MECHANISMS.values() for m in ms})

SOURCE = _obj(
    {
        "url": STR,
        "publisher": STR,
        "publisher_type": _enum(policy.PUBLISHER_TYPES),
        "published_at": {"type": ["string", "null"], "format": "date-time"},
        "retrieved_at": {"type": "string", "format": "date-time"},
        "title": NSTR,
        "derived_from": NSTR,
    },
    c.SOURCE_FIELDS,
    ("title", "derived_from"),
)

EVIDENCE = _obj(
    {
        "id": STR,
        "claim": {"type": "string", "maxLength": policy.MAX_CLAIM},
        "team": _enum(c.TEAMS),
        "claim_type": _enum(policy.CLAIM_TYPES),
        "categories": {"type": "array", "items": _enum(RESEARCH_KEYS)},
        "event_key": STR,
        "evidence_class": _enum(EVIDENCE_CLASSES),
        "sources": {"type": "array", "items": SOURCE},
        "event_date": {"type": ["string", "null"], "format": "date"},
        "credibility_tier": {"type": "integer", "enum": [1, 2, 3, 4]},
        "fixture_relevant": BOOL,
        "baseline_incorporation": _enum(c.INCORPORATION),
        "fact_confidence": _enum(policy.CONFIDENCE),
        "impact_confidence": _enum(policy.CONFIDENCE),
        "conflicts_with": {"type": "array", "items": STR},
        "credibility_note": NSTR,
        "applicability_note": NSTR,
        "relevance_note": NSTR,
        "incorporation_basis": NSTR,
        "conflict_resolution": NSTR,
        "uncertainty": NSTR,
        "scheduled_event": BOOL,
    },
    c.EVIDENCE_FIELDS,
    c.EVIDENCE_OPTIONAL,
)

EFFECT = _obj(
    {
        "side": _enum(SIDES),
        "value": {"type": "number"},
        "mechanism": _enum(ALL_MECHANISMS),
        "evidence_ids": {"type": "array", "items": STR},
        "relation": _enum(c.RELATIONS),
        "incremental_justification": STR,
        "distinct_effect": NSTR,
        "magnitude_basis": NSTR,
        "exceptional_justification": NSTR,
        "market_assessment": _enum(policy.MARKET_ASSESSMENTS, nullable=True),
        "market_rationale": NSTR,
    },
    c.EFFECT_FIELDS,
    c.EFFECT_OPTIONAL,
)


def category(state: str) -> dict:
    numeric = state in ("A", "B")
    value = {"type": "number"} if numeric else {"type": "null"}
    effects = {"type": "array", "items": EFFECT}
    if not numeric:
        effects["maxItems"] = 0
    return _obj(
        {
            "key": _enum(RESEARCH_KEYS),
            "home": value,
            "away": value,
            "direction_home": _enum(c.DIRECTIONS),
            "direction_away": _enum(c.DIRECTIONS),
            "zero_reason_home": _enum(policy.ZERO_REASONS, nullable=True),
            "zero_reason_away": _enum(policy.ZERO_REASONS, nullable=True),
            "effects": effects,
            "rationale": {"type": "string", "maxLength": policy.MAX_RATIONALE},
        },
        c.CATEGORY_FIELDS,
        (),
    )


def output_schema(state: str) -> dict:
    """The strict output schema for research against a State A, B or C baseline."""
    if state not in c.STATES:
        raise ValueError(f"unknown state {state!r}")
    return _obj(
        {
            "state": _enum([state]),
            "categories": {
                "type": "array",
                "items": category(state),
                "minItems": len(RESEARCH_KEYS),
                "maxItems": len(RESEARCH_KEYS),
            },
            "evidence": {"type": "array", "items": EVIDENCE},
            "overlap_note": STR,
            "summary": {"type": "string", "maxLength": policy.MAX_SUMMARY},
            "uncertainty": STR,
            "exceptional": BOOL,
        },
        c.PROPOSAL_FIELDS,
        (),
    )
