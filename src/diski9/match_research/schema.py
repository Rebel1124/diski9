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
from . import findings as fd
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


# ------------------------------------------------- structured findings (CP9.5-F1)
NINT = {"type": ["integer", "null"]}
NDATE = {"type": ["string", "null"], "format": "date"}
NDATETIME = {"type": ["string", "null"], "format": "date-time"}
IDS = {"type": "array", "items": STR}


def _arr(items: dict, max_items: int | None = None) -> dict:
    out = {"type": "array", "items": items}
    if max_items is not None:
        out["maxItems"] = max_items
    return out


PERIOD = _obj(
    {
        "kind": _enum(policy.STAT_PERIOD_KINDS),
        "season": NSTR,
        "competition": NSTR,
        "n": NINT,
        "start": NDATE,
        "end": NDATE,
    },
    fd.PERIOD_FIELDS,
    (),
)

STAT = _obj(
    {
        "id": STR,
        "metric": _enum(tuple(policy.STAT_METRICS)),
        "label": NSTR,
        "value": STR,  # decimal text: never a float, never quantised
        "unit": _enum(policy.STAT_UNITS),
        "unit_label": NSTR,
        "period": PERIOD,
        "scope": _enum(policy.STAT_SCOPES),
        "as_of": {"type": "string", "format": "date"},
        "evidence_ids": IDS,
        "derivation": _enum(policy.STAT_DERIVATIONS),
        "operation": _enum(policy.STAT_OPERATIONS, nullable=True),
        "derived_from": IDS,
        "precision": _enum(policy.STAT_PRECISION),
    },
    fd.STAT_FIELDS,
    (),
)

CATS = {"type": "array", "items": _enum(RESEARCH_KEYS)}
CAPS = policy.FINDINGS_CAPS

PROFILE = _obj(
    {
        "id": STR,
        "team": _enum(fd.TEAM_SIDES),
        "name": STR,
        "position": _enum(policy.PLAYER_POSITIONS),
        "role_note": NSTR,
        "profile_kind": _enum(policy.PROFILE_KINDS),
        "availability": _enum(policy.PLAYER_AVAILABILITY),
        "summary": {"type": "string", "maxLength": policy.MAX_CLAIM},
        "strengths": _arr(STR, CAPS["strengths"]),
        "tactical_importance": _enum(policy.IMPORTANCE),
        "importance_note": NSTR,
        "stats": _arr(STAT, CAPS["stats_per_profile"]),
        "evidence_ids": IDS,
        "related_categories": CATS,
        "uncertainty": NSTR,
    },
    fd.PROFILE_FIELDS,
    (),
)

MATCHUP = _obj(
    {
        "id": STR,
        "kind": _enum(policy.MATCHUP_KINDS),
        "home_element": STR,
        "away_element": STR,
        "insight": {"type": "string", "maxLength": policy.MAX_CLAIM},
        "significance": _enum(policy.IMPORTANCE),
        "evidence_ids": IDS,
        "inference": BOOL,
        "premises": IDS,
        "related_categories": CATS,
        "uncertainty": NSTR,
    },
    fd.MATCHUP_FIELDS,
    (),
)

TARGET = _obj(
    {
        "kind": _enum(policy.FORECAST_TARGET_KINDS),
        "start": {"type": "string", "format": "date-time"},
        "end": {"type": "string", "format": "date-time"},
    },
    fd.TARGET_FIELDS,
    (),
)


def weather(state: str) -> dict:
    statuses = policy.COVERAGE_STATUSES if state in ("A", "B") else policy.COVERAGE_STATUSES_C
    return _obj(
        {
            "status": _enum(statuses),
            "venue": NSTR,
            "kickoff_local": NSTR,
            "timezone": NSTR,
            "forecast_issued_at": NDATETIME,
            "retrieved_at": NDATETIME,
            "forecast_target": {"anyOf": [TARGET, {"type": "null"}]},
            "forecast_scope": _enum(policy.FORECAST_SCOPES, nullable=True),
            "reported_conditions": NSTR,
            "measurements": _arr(STAT, CAPS["weather_measurements"]),
            "forecast_uncertainty": NSTR,
            "football_implications": NSTR,
            "evidence_ids": IDS,
            "note": NSTR,
        },
        fd.WEATHER_FIELDS,
        (),
    )


INSIGHT = _obj(
    {
        "id": STR,
        "topic": STR,
        "insight": {"type": "string", "maxLength": policy.MAX_CLAIM},
        "basis": _enum(policy.INSIGHT_BASES),
        "evidence_ids": IDS,
        "premises": IDS,
        "stats": _arr(STAT, CAPS["stats_per_insight"]),
        "related_categories": CATS,
    },
    fd.INSIGHT_FIELDS,
    (),
)


def coverage_entry(state: str) -> dict:
    statuses = policy.COVERAGE_STATUSES if state in ("A", "B") else policy.COVERAGE_STATUSES_C
    return _obj(
        {
            "factor": _enum(tuple(fd.FACTOR_CATEGORY)),
            "side": _enum((*fd.TEAM_SIDES, "fixture")),
            "status": _enum(statuses),
            "evidence_ids": IDS,
            "affects": {"type": "array", "items": _enum(fd.TEAM_SIDES)},
            "note": NSTR,
        },
        fd.COVERAGE_FIELDS,
        (),
    )


def structured_findings(state: str) -> dict:
    n = len(fd.MANDATORY_COVERAGE)
    return _obj(
        {
            "schema": _enum([policy.FINDINGS_SCHEMA]),
            "players": _arr(PROFILE, 2 * CAPS["players_per_team"]),
            "matchups": _arr(MATCHUP, CAPS["matchups"]),
            "weather": weather(state),
            "coverage": {
                "type": "array",
                "items": coverage_entry(state),
                "minItems": n,
                "maxItems": n,
            },  # fmt: skip
            "insights": _arr(INSIGHT, CAPS["insights"]),
        },
        fd.FINDINGS_FIELDS,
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
            # mandatory for new research (CP9.5-F1); optional only when reading records
            "structured_findings": structured_findings(state),
        },
        c.PROPOSAL_FIELDS,
        c.PROPOSAL_OPTIONAL,
    )
