"""Research contracts: frozen data structures and a strict parser (CP9.2).

Two kinds of input:

* **Application-built** (trusted, typed): ``Baseline`` and ``ResearchContext``. The
  baseline comes from the existing Match Lab starting point (State A/B/C, decided on
  the server by ``lab.starting_point``), never from the research model.
* **Research output** (untrusted, from a provider or a test fixture): parsed by
  ``parse_proposal`` with no coercion, defaulting or clamping. Unknown fields, wrong
  types and missing fields raise ``StructureError`` listing every problem.

Adjustments are ``Decimal`` estimated-goal values (the Diski 9 model's expected goals,
not shot-based xG). Ranges, the 0.05 step and governance are checked by
``validation``, so that a structurally sound but numerically invalid proposal can be
rejected while its factual findings stay available (decision D4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from . import policy
from .framework import EVIDENCE_CLASSES, RESEARCH_KEYS, SIDES

STATES = ("A", "B", "C")
MODEL_VERSION_RE = re.compile(r"^[0-9]+(\.[0-9]+){0,3}$")
PARAMS_HASH_RE = re.compile(r"^[0-9a-f]{16}$")
TEAMS = ("home", "away", "both", "neither")
INCORPORATION = ("reflected", "not_reflected", "uncertain")
DIRECTIONS = ("up", "down", "none", "unclear")
RELATIONS = ("primary", "distinct_incremental")


def stamp_goals(value: Any) -> str | None:
    """The canonical stamp text of one baseline estimated-goals value: exactly two
    decimal places, as the Match Lab / Your View stamp writes it (``lab.model_context``,
    ``f"{x:.2f}"``), so 1.40 is ``"1.40"``, never ``str(Decimal)``'s ``"1.4"``
    (P9-CP95A-STAMP-FIX). Only a finite ``Decimal`` already rounded to 0.01 has one;
    anything else returns None and is refused - this never rounds or tolerates."""
    if not isinstance(value, Decimal) or not value.is_finite():
        return None
    if value != value.quantize(Decimal("0.01")):
        return None
    return f"{value:.2f}"


@dataclass(frozen=True)
class Reason:
    """A rejection reason, a non-blocking flag or a structural error."""

    code: str
    where: str
    text: str


class StructureError(ValueError):
    def __init__(self, reasons: list[Reason]):
        self.reasons = tuple(reasons)
        super().__init__("; ".join(f"{r.where}: {r.code}" for r in reasons[:10]))


# ------------------------------------------------------------- application-built inputs
@dataclass(frozen=True)
class Baseline:
    """The fixture's quantitative starting point.

    State A: Diski 9 Goal Model. State B: market-implied estimated goals (a reliable
    fit), with its capture time as ``information_cutoff``. State C: none.
    Prices, consensus, bookmakers and fit residuals are never kept here.

    ``observation_window_end`` (State B only, optional; CP9.4-A, P9-CP94A-WINDOW): with
    it, ``information_cutoff`` is the **oldest** and this the **newest** of our own
    retrieval observations that contributed to the accepted fit (never provider update
    times). Neither proves market incorporation. Without it (legacy inputs), the single
    capture time behaves exactly as before.

    ``model_version`` and ``model_params_hash`` (State A only, optional; CP9.5-A,
    P9-CP95-GMV-PROVENANCE): the Goal Model version and parameter hash recorded in the
    cached Engine payload that produced the estimate, together with the matching recorded
    ``stamp`` (``version|fixture|home|away``, the Match Lab / Your View format). Sealed
    with the run when present; never shown to the research model. Runs recorded before
    CP9.5-A carry neither, and their identity stays unverified.
    """

    state: str
    source: str | None
    label: str | None
    estimated_goals: dict[str, Decimal] | None
    probabilities: dict[str, float] | None
    stamp: str | None
    information_cutoff: datetime | None
    quality: str | None = None
    unavailable_reason: str | None = None
    observation_window_end: datetime | None = None
    model_version: str | None = None
    model_params_hash: str | None = None

    def __post_init__(self):
        if self.state not in STATES:
            raise ValueError(f"unknown baseline state {self.state!r}")
        self._check_model_provenance()
        end = self.observation_window_end
        if end is not None:  # invalid windows are rejected, never corrected
            if self.state != "B":
                raise ValueError("an observation window applies to State B only")
            start = self.information_cutoff
            if start is None:
                raise ValueError("an observation window needs its oldest observation")
            if end.tzinfo is None or start.tzinfo is None:
                raise ValueError("observation times must be timezone-aware")
            if end < start:
                raise ValueError("observation window end precedes its start")
        numeric = self.estimated_goals is not None
        if (self.state == "C") == numeric:
            raise ValueError("estimated goals are required in states A and B and absent in C")
        if self.state == "C" and self.probabilities is not None:
            raise ValueError("state C has no probabilities")
        if numeric:
            if set(self.estimated_goals) != set(SIDES):
                raise ValueError("estimated goals need home and away")
            for v in self.estimated_goals.values():
                if v != v.quantize(Decimal("0.01")):
                    raise ValueError("baseline estimated goals are rounded to 0.01")

    def _check_model_provenance(self) -> None:
        """Both provenance fields or neither; State A only; well-formed; and a recorded
        stamp naming exactly that version and the baseline's own rounded goals. Invalid
        provenance is rejected, never corrected."""
        v, h = self.model_version, self.model_params_hash
        if v is None and h is None:
            return
        if v is None or h is None:
            raise ValueError("model version and parameter hash are recorded together")
        if self.state != "A":
            raise ValueError("Goal Model provenance applies to State A only")
        if not (isinstance(v, str) and MODEL_VERSION_RE.match(v)):
            raise ValueError("malformed Goal Model version")
        if not (isinstance(h, str) and PARAMS_HASH_RE.match(h)):
            raise ValueError("malformed Goal Model parameter hash")
        parts = (self.stamp or "").split("|")
        eg = self.estimated_goals or {}
        home, away = stamp_goals(eg.get("home")), stamp_goals(eg.get("away"))
        if (
            len(parts) != 4
            or parts[0] != v
            or not parts[1].isdigit()
            or home is None
            or away is None
            or parts[2] != home
            or parts[3] != away
        ):
            raise ValueError("the recorded stamp must name the model version and baseline goals")

    @classmethod
    def from_starting_point(
        cls,
        sp: dict | None,
        *,
        information_cutoff: datetime | None,
        unavailable_reason: str | None = None,
        observation_window_end: datetime | None = None,
        model_provenance: tuple[str, str, int] | None = None,
    ) -> Baseline:
        """Build from ``lab.starting_point(r)`` (the dict, or None for State C).
        Rounds estimated goals to 0.01 exactly as ``lab.baseline_rounded``. Only
        allowlisted keys are read, so consensus prices never enter."""
        if not sp:
            return cls("C", None, None, None, None, None, None, None, unavailable_reason)
        source = sp["source"]
        state = {"model": "A", "market": "B"}[source]
        eg = {s: Decimal(str(round(float(sp["estimated_goals"][s]), 2))) for s in SIDES}
        probs = {k: float(v) for k, v in (sp.get("probabilities") or {}).items()}
        stamp, version, params = sp.get("stamp"), None, None
        if model_provenance is not None:  # State A: (version, params hash, fixture id)
            version, params, fixture_id = model_provenance
            stamp = f"{version}|{fixture_id}|{stamp_goals(eg['home'])}|{stamp_goals(eg['away'])}"
        return cls(
            state,
            source,
            sp.get("label"),
            eg,
            probs or None,
            stamp,
            information_cutoff,
            sp.get("quality"),
            observation_window_end=observation_window_end,
            model_version=version,
            model_params_hash=params,
        )

    def research_view(self) -> dict[str, Any]:
        """The baseline as given to qualitative research (allowlist per state, D9).

        A: model estimated goals and probabilities. B: the derived market-implied
        estimated goals only, labelled, with quality, capture time and limitations; no
        prices, payouts, bookmakers, probabilities or EV. C: no numbers."""
        cutoff = self.information_cutoff.isoformat() if self.information_cutoff else None
        if self.state == "C":
            return {"state": "C", "numerical_baseline": None, "reason": self.unavailable_reason}
        eg = {s: str(self.estimated_goals[s]) for s in SIDES}
        if self.state == "A":
            return {
                "state": "A",
                "source": "Diski 9 Goal Model",
                "estimated_goals": eg,
                "probabilities": self.probabilities,
                "information_cutoff": cutoff,
                "incorporates": BASELINE_INCORPORATES["A"],
            }
        view = {
            "state": "B",
            "source": "Market-implied estimated goals",
            "estimated_goals": eg,
            "fit_quality": self.quality,
            "captured_at": cutoff,
            "incorporates": BASELINE_INCORPORATES["B"],
            "limitations": (
                "Derived from market prices at capture time; it reflects the market's "
                "view, not football analysis. Prices and betting opportunities are "
                "deliberately not provided."
            ),
        }
        if self.observation_window_end is not None:  # absent: the legacy shape, unchanged
            view["observation_window"] = {
                "start": cutoff,
                "end": self.observation_window_end.isoformat(),
                "basis": "our_retrieval_observations",
                "note": OBSERVATION_WINDOW_NOTE,
            }
        return view


OBSERVATION_WINDOW_NOTE = (
    "Oldest and newest of our own retrievals that saw the prices used; not provider "
    "update times. Neither proves when, or whether, information was incorporated into "
    "the market."
)

BASELINE_INCORPORATES = {
    "A": (
        "This season's league goals scored and conceded by each team, the league's home "
        "and away scoring rates, and results up to the information cutoff. Injuries, "
        "suspensions, managerial changes and schedule are not inputs, but their effects "
        "may already show in results played since they began."
    ),
    "B": (
        "Market prices at the capture time, presumed to reflect public information "
        "available before capture."
    ),
}


@dataclass(frozen=True)
class ResearchContext:
    """What the validator needs about the request (application-built)."""

    fixture_id: int
    home_team: str
    away_team: str
    kickoff_at: datetime
    as_of: datetime
    baseline: Baseline

    def __post_init__(self):
        for t in (self.kickoff_at, self.as_of):
            if t.tzinfo is None:
                raise ValueError("research times must be timezone-aware")


# --------------------------------------------------------------- research output types
@dataclass(frozen=True)
class Source:
    url: str
    publisher: str
    publisher_type: str
    published_at: datetime | None  # None when not stated: never inferred
    retrieved_at: datetime
    title: str | None = None
    # The original reporting this source relays (agency copy, the same press
    # conference, another outlet's report). None = the source's own reporting.
    derived_from: str | None = None


@dataclass(frozen=True)
class EvidenceItem:
    id: str
    claim: str
    team: str
    claim_type: str
    categories: tuple[str, ...]
    event_key: str
    evidence_class: str
    sources: tuple[Source, ...]
    event_date: date | None
    credibility_tier: int
    credibility_note: str | None
    applicability_note: str | None
    fixture_relevant: bool
    relevance_note: str | None
    baseline_incorporation: str
    incorporation_basis: str | None
    fact_confidence: str
    impact_confidence: str
    conflicts_with: tuple[str, ...]
    conflict_resolution: str | None
    uncertainty: str | None
    # True when the item describes a scheduled fixture (past or upcoming) rather than
    # something that has happened: an upcoming match after kickoff is pre-match
    # information, not post-match leakage. ``event_date`` is then the fixture date.
    scheduled_event: bool = False


@dataclass(frozen=True)
class Effect:
    side: str
    value: Decimal
    mechanism: str
    evidence_ids: tuple[str, ...]
    relation: str
    incremental_justification: str
    distinct_effect: str | None
    magnitude_basis: str | None
    exceptional_justification: str | None
    # State B only: how the market-implied baseline has incorporated the information,
    # and why the proposed value is the incremental correction to it. Not used in
    # State A (where the value is the incremental impact the model lacks).
    market_assessment: str | None = None
    market_rationale: str | None = None


@dataclass(frozen=True)
class CategoryAssessment:
    key: str
    home: Decimal | None
    away: Decimal | None
    direction_home: str
    direction_away: str
    zero_reason_home: str | None
    zero_reason_away: str | None
    effects: tuple[Effect, ...]
    rationale: str

    def value(self, side: str) -> Decimal | None:
        return self.home if side == "home" else self.away


@dataclass(frozen=True)
class ResearchProposal:
    state: str
    categories: tuple[CategoryAssessment, ...]
    evidence: tuple[EvidenceItem, ...]
    overlap_note: str
    summary: str
    uncertainty: str
    exceptional: bool

    def category(self, key: str) -> CategoryAssessment:
        return next(c for c in self.categories if c.key == key)

    def values(self) -> dict[str, dict[str, Decimal]] | None:
        if self.state == "C":
            return None
        return {c.key: {"home": c.home, "away": c.away} for c in self.categories}


# ------------------------------------------------------------------------------ parser
class _Parser:
    def __init__(self):
        self.errors: list[Reason] = []

    def err(self, code: str, where: str, text: str) -> None:
        self.errors.append(Reason(code, where, text))

    def obj(self, d: Any, where: str, required: tuple, optional: tuple = ()) -> dict | None:
        if not isinstance(d, dict):
            self.err("wrong_type", where, "expected an object")
            return None
        for k in d:
            if k not in required and k not in optional:
                self.err("unknown_field", f"{where}.{k}", "field is not part of the contract")
        for k in required:
            if k not in d:
                self.err("missing_field", f"{where}.{k}", "required field is missing")
        return d

    def text(self, v, where, limit, *, optional=False, nonempty=True) -> str | None:
        if v is None and optional:
            return None
        if not isinstance(v, str):
            self.err("wrong_type", where, "expected text")
            return None
        if nonempty and not v.strip():
            if optional:
                return None
            self.err("empty_text", where, "text must not be empty")
        if len(v) > limit:
            self.err("field_too_long", where, f"at most {limit} characters")
        return v

    def enum(self, v, where, choices) -> str | None:
        if v not in choices:
            self.err("bad_value", where, f"expected one of {', '.join(map(str, choices))}")
            return None
        return v

    def boolean(self, v, where) -> bool:
        if not isinstance(v, bool):
            self.err("wrong_type", where, "expected true or false")
            return False
        return v

    def dec(self, v, where, *, optional=False) -> Decimal | None:
        if v is None and optional:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            self.err("wrong_type", where, "expected a number")
            return None
        try:
            d = Decimal(str(v))
        except InvalidOperation:
            self.err("wrong_type", where, "expected a number")
            return None
        if not d.is_finite():
            self.err("wrong_type", where, "expected a finite number")
            return None
        return d

    def when(self, v, where, *, optional=True) -> datetime | None:
        if v is None and optional:
            return None
        try:
            t = datetime.fromisoformat(v)
        except (TypeError, ValueError):
            self.err("bad_date", where, "expected an ISO 8601 date-time")
            return None
        if t.tzinfo is None:
            self.err("bad_date", where, "date-time must include a time zone")
            return None
        return t

    def day(self, v, where) -> date | None:
        if v is None:
            return None
        try:
            return date.fromisoformat(v)
        except (TypeError, ValueError):
            self.err("bad_date", where, "expected an ISO 8601 date")
            return None

    def strings(self, v, where, *, choices=None, min_items=0) -> tuple[str, ...]:
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            self.err("wrong_type", where, "expected a list of text values")
            return ()
        if len(v) < min_items:
            self.err("missing_field", where, f"at least {min_items} required")
        if choices is not None:
            for x in v:
                self.enum(x, where, choices)
        if len(set(v)) != len(v):
            self.err("duplicate_value", where, "values must be unique")
        return tuple(v)


SOURCE_FIELDS = ("url", "publisher", "publisher_type", "published_at", "retrieved_at")
EVIDENCE_FIELDS = (
    "id",
    "claim",
    "team",
    "claim_type",
    "categories",
    "event_key",
    "evidence_class",
    "sources",
    "event_date",
    "credibility_tier",
    "fixture_relevant",
    "baseline_incorporation",
    "fact_confidence",
    "impact_confidence",
    "conflicts_with",
)
EVIDENCE_OPTIONAL = (
    "credibility_note",
    "applicability_note",
    "relevance_note",
    "incorporation_basis",
    "conflict_resolution",
    "uncertainty",
    "scheduled_event",
)
EFFECT_FIELDS = (
    "side",
    "value",
    "mechanism",
    "evidence_ids",
    "relation",
    "incremental_justification",
)
EFFECT_OPTIONAL = (
    "distinct_effect",
    "magnitude_basis",
    "exceptional_justification",
    "market_assessment",
    "market_rationale",
)
CATEGORY_FIELDS = (
    "key",
    "home",
    "away",
    "direction_home",
    "direction_away",
    "zero_reason_home",
    "zero_reason_away",
    "effects",
    "rationale",
)
PROPOSAL_FIELDS = (
    "state",
    "categories",
    "evidence",
    "overlap_note",
    "summary",
    "uncertainty",
    "exceptional",
)


def _source(p: _Parser, d, where) -> Source | None:
    d = p.obj(d, where, SOURCE_FIELDS, ("title", "derived_from"))
    if d is None:
        return None
    url = p.text(d.get("url"), f"{where}.url", 2000)
    if url and not url.startswith(("https://", "http://")):
        p.err("bad_value", f"{where}.url", "expected an http(s) URL")
    return Source(
        url=url or "",
        publisher=p.text(d.get("publisher"), f"{where}.publisher", 200) or "",
        publisher_type=p.enum(
            d.get("publisher_type"), f"{where}.publisher_type", policy.PUBLISHER_TYPES
        )
        or "unknown",
        published_at=p.when(d.get("published_at"), f"{where}.published_at"),
        retrieved_at=p.when(d.get("retrieved_at"), f"{where}.retrieved_at", optional=False),
        title=p.text(d.get("title"), f"{where}.title", 300, optional=True),
        derived_from=p.text(d.get("derived_from"), f"{where}.derived_from", 300, optional=True),
    )


def _evidence(p: _Parser, d, where) -> EvidenceItem | None:
    d = p.obj(d, where, EVIDENCE_FIELDS, EVIDENCE_OPTIONAL)
    if d is None:
        return None
    tier = d.get("credibility_tier")
    if isinstance(tier, bool) or tier not in (1, 2, 3, 4):
        p.err("bad_value", f"{where}.credibility_tier", "expected 1, 2, 3 or 4")
        tier = 4
    sources = d.get("sources")
    if not isinstance(sources, list):
        p.err("wrong_type", f"{where}.sources", "expected a list")
        sources = []
    note = lambda k: p.text(d.get(k), f"{where}.{k}", policy.MAX_NOTE, optional=True)  # noqa: E731
    return EvidenceItem(
        id=p.text(d.get("id"), f"{where}.id", 20) or "",
        claim=p.text(d.get("claim"), f"{where}.claim", policy.MAX_CLAIM) or "",
        team=p.enum(d.get("team"), f"{where}.team", TEAMS) or "neither",
        claim_type=p.enum(d.get("claim_type"), f"{where}.claim_type", policy.CLAIM_TYPES)
        or "other",
        categories=p.strings(
            d.get("categories"), f"{where}.categories", choices=RESEARCH_KEYS, min_items=1
        ),
        event_key=p.text(d.get("event_key"), f"{where}.event_key", 120) or "",
        evidence_class=p.enum(d.get("evidence_class"), f"{where}.evidence_class", EVIDENCE_CLASSES)
        or "unavailable",
        sources=tuple(
            s
            for i, x in enumerate(sources)
            if (s := _source(p, x, f"{where}.sources[{i}]")) is not None
        ),
        event_date=p.day(d.get("event_date"), f"{where}.event_date"),
        credibility_tier=tier,
        credibility_note=note("credibility_note"),
        applicability_note=note("applicability_note"),
        fixture_relevant=p.boolean(d.get("fixture_relevant"), f"{where}.fixture_relevant"),
        relevance_note=note("relevance_note"),
        baseline_incorporation=p.enum(
            d.get("baseline_incorporation"), f"{where}.baseline_incorporation", INCORPORATION
        )
        or "uncertain",
        incorporation_basis=note("incorporation_basis"),
        fact_confidence=p.enum(
            d.get("fact_confidence"), f"{where}.fact_confidence", policy.CONFIDENCE
        )
        or "low",
        impact_confidence=p.enum(
            d.get("impact_confidence"), f"{where}.impact_confidence", policy.CONFIDENCE
        )
        or "low",
        conflicts_with=p.strings(d.get("conflicts_with"), f"{where}.conflicts_with"),
        conflict_resolution=note("conflict_resolution"),
        uncertainty=note("uncertainty"),
        scheduled_event=(
            p.boolean(d["scheduled_event"], f"{where}.scheduled_event")
            if "scheduled_event" in d
            else False
        ),
    )


def _effect(p: _Parser, d, where, key) -> Effect | None:
    d = p.obj(d, where, EFFECT_FIELDS, EFFECT_OPTIONAL)
    if d is None:
        return None
    note = lambda k: p.text(d.get(k), f"{where}.{k}", policy.MAX_NOTE, optional=True)  # noqa: E731
    value = p.dec(d.get("value"), f"{where}.value")
    return Effect(
        side=p.enum(d.get("side"), f"{where}.side", SIDES) or "home",
        value=value if value is not None else Decimal(0),
        mechanism=p.enum(d.get("mechanism"), f"{where}.mechanism", policy.MECHANISMS.get(key, ()))
        or "",
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids", min_items=1),
        relation=p.enum(d.get("relation"), f"{where}.relation", RELATIONS) or "primary",
        incremental_justification=p.text(
            d.get("incremental_justification"),
            f"{where}.incremental_justification",
            policy.MAX_NOTE,
        )
        or "",
        distinct_effect=note("distinct_effect"),
        magnitude_basis=note("magnitude_basis"),
        exceptional_justification=note("exceptional_justification"),
        market_assessment=(
            None
            if d.get("market_assessment") is None
            else p.enum(
                d.get("market_assessment"), f"{where}.market_assessment", policy.MARKET_ASSESSMENTS
            )
        ),
        market_rationale=note("market_rationale"),
    )


def _category(p: _Parser, d, where) -> CategoryAssessment | None:
    d = p.obj(d, where, CATEGORY_FIELDS)
    if d is None:
        return None
    key = p.enum(d.get("key"), f"{where}.key", RESEARCH_KEYS) or ""
    effects = d.get("effects")
    if not isinstance(effects, list):
        p.err("wrong_type", f"{where}.effects", "expected a list")
        effects = []
    zr = lambda k: (  # noqa: E731
        None if d.get(k) is None else p.enum(d.get(k), f"{where}.{k}", policy.ZERO_REASONS)
    )
    return CategoryAssessment(
        key=key,
        home=p.dec(d.get("home"), f"{where}.home", optional=True),
        away=p.dec(d.get("away"), f"{where}.away", optional=True),
        direction_home=p.enum(d.get("direction_home"), f"{where}.direction_home", DIRECTIONS)
        or "unclear",
        direction_away=p.enum(d.get("direction_away"), f"{where}.direction_away", DIRECTIONS)
        or "unclear",
        zero_reason_home=zr("zero_reason_home"),
        zero_reason_away=zr("zero_reason_away"),
        effects=tuple(
            e
            for i, x in enumerate(effects)
            if (e := _effect(p, x, f"{where}.effects[{i}]", key)) is not None
        ),
        rationale=p.text(d.get("rationale"), f"{where}.rationale", policy.MAX_RATIONALE) or "",
    )


def parse_proposal(raw: Any) -> ResearchProposal:
    """Strictly parse research output. Raises ``StructureError`` with every problem.

    Checks structure only: types, enums, required and unknown fields, the five
    categories exactly once (Section D never), unique evidence ids and references to
    known evidence. Numbers are range-checked by ``validation``."""
    p = _Parser()
    d = p.obj(raw, "proposal", PROPOSAL_FIELDS)
    if d is None:
        raise StructureError(p.errors)
    cats_raw = d.get("categories")
    if not isinstance(cats_raw, list):
        p.err("wrong_type", "proposal.categories", "expected a list")
        cats_raw = []
    ev_raw = d.get("evidence")
    if not isinstance(ev_raw, list):
        p.err("wrong_type", "proposal.evidence", "expected a list")
        ev_raw = []
    cats = [
        c for i, x in enumerate(cats_raw) if (c := _category(p, x, f"categories[{i}]")) is not None
    ]
    evidence = [
        e for i, x in enumerate(ev_raw) if (e := _evidence(p, x, f"evidence[{i}]")) is not None
    ]
    if isinstance(cats_raw, list):
        if any(isinstance(x, dict) and x.get("key") == "manual" for x in cats_raw):
            p.err("section_d_present", "categories", "Section D (manual) is never proposed")
        keys = [c.key for c in cats]
        for k in RESEARCH_KEYS:
            n = keys.count(k)
            if n == 0:
                p.err("missing_category", f"categories.{k}", "each category must appear once")
            elif n > 1:
                p.err("duplicate_category", f"categories.{k}", "each category must appear once")
    ids = [e.id for e in evidence]
    if len(set(ids)) != len(ids):
        p.err("duplicate_evidence_id", "evidence", "evidence ids must be unique")
    known = set(ids)
    for e in evidence:
        for c in e.conflicts_with:
            if c not in known or c == e.id:
                p.err("unknown_evidence_ref", f"evidence.{e.id}.conflicts_with", c)
        if e.evidence_class == "unavailable" and e.sources:
            p.err("bad_value", f"evidence.{e.id}.sources", "unavailable evidence has no sources")
        if e.scheduled_event and e.event_date is None:
            p.err(
                "missing_field", f"evidence.{e.id}.event_date", "a scheduled fixture needs its date"
            )
        if e.evidence_class != "unavailable" and not e.sources:
            p.err("missing_field", f"evidence.{e.id}.sources", "at least one source required")
    for c in cats:
        for i, f in enumerate(c.effects):
            for ref in f.evidence_ids:
                if ref not in known:
                    p.err("unknown_evidence_ref", f"{c.key}.effects[{i}]", ref)
    state = p.enum(d.get("state"), "proposal.state", STATES) or "C"
    overlap = p.text(d.get("overlap_note"), "overlap_note", policy.MAX_RATIONALE, nonempty=False)
    summary = p.text(d.get("summary"), "summary", policy.MAX_SUMMARY)
    uncertainty = p.text(d.get("uncertainty"), "uncertainty", policy.MAX_RATIONALE, nonempty=False)
    exceptional = p.boolean(d.get("exceptional"), "exceptional")
    if p.errors:
        raise StructureError(p.errors)
    return ResearchProposal(
        state=state,
        categories=tuple(cats),
        evidence=tuple(evidence),
        overlap_note=overlap or "",
        summary=summary or "",
        uncertainty=uncertainty or "",
        exceptional=exceptional,
    )
