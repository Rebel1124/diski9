"""Structured research findings (CP9.5-F1, owner-approved F0 design P9-CP95F-F0).

Descriptive football findings sealed inside the research output under the proposal
field ``structured_findings`` (schema ``match_research.structured_findings/1``):
both-team player profiles, tactical and individual matchups, a structured weather
investigation, factor-by-side research coverage and discussion insights, with typed
descriptive statistics.

Invariants:

* **Single evidence collection.** Findings hold short summaries in our own words, typed
  statistics and references to ``evidence[]`` ids. Sources, publishers, tiers and dates
  live only in evidence items.
* **Descriptive, never a calculation input.** ``calculation`` never reads this module's
  objects, findings never create an effect or a category, and model or market
  quantities (estimated goals, probabilities, fair odds, EV, edge) cannot be expressed:
  metrics are enumerated and free labels are screened.
* **Permitted in every state.** Descriptive statistics are allowed in State C; the
  State C prohibition on adjustments and numerical model output is unchanged.
* **Evidence reference is not verification.** A resolvable evidence id ties a claim to
  a cited source; it does not prove that the source states the claim.

Parsing (``parse_findings``) checks structure only and is used when reading stored
records too; ``check_findings`` and ``check_alignment`` apply the current contract.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import policy
from .framework import RESEARCH_KEYS, SIDES

TEAM_SIDES = ("home", "away")
# every factor that a readable record may carry (/1 includes weather)
FACTOR_CATEGORY = {f: c for f, c, _ in policy.COVERAGE_FACTORS_V1}
FACTOR_SCOPE = {f: s for f, _, s in policy.COVERAGE_FACTORS_V1}
# the factors that new research (/2) may record
CURRENT_FACTORS = tuple(f for f, _, _ in policy.COVERAGE_FACTORS)


def _mandatory(factors) -> tuple[tuple[str, str], ...]:
    return tuple(
        (f, side) for f, _, scope in factors
        for side in (TEAM_SIDES if scope == "team" else ("fixture",))
    )  # fmt: skip


MANDATORY_COVERAGE = _mandatory(policy.COVERAGE_FACTORS)  # current contract (/2)
MANDATORY_COVERAGE_BY_SCHEMA = {
    policy.FINDINGS_SCHEMA_V1: _mandatory(policy.COVERAGE_FACTORS_V1),
    policy.FINDINGS_SCHEMA: MANDATORY_COVERAGE,
}
DECIMAL_RX = re.compile(rf"^-?\d{{1,7}}(?:\.\d{{1,{policy.STAT_MAX_DECIMALS}}})?$")
SEASON_RX = re.compile(r"^\d{4}(?:/\d{2})?$")
# model or market quantities that a free label must never introduce
PROHIBITED_LABEL_RX = re.compile(
    r"\b(?:odds|prices?|priced|implied|probabilit\w*|fair|expected value|ev|edge|stakes?|"
    r"payouts?|returns?|bookmakers?|bookies|estimated goals?|expected goals?|goal "
    r"expectations?|lambda|adjust\w*|win (?:chance|percentage|%)|chances? of "
    r"(?:winning|scoring|a win)|xg)\b",
    re.IGNORECASE,
)
MAX_SHORT = 120
WEATHER_EVIDENCE_TYPES = ("weather",)
FOOTBALL_EVIDENCE_EXCLUDED_TYPES = ("weather",)


# ------------------------------------------------------------------------------ types
@dataclass(frozen=True)
class Period:
    kind: str
    season: str | None
    competition: str | None
    n: int | None
    start: date | None
    end: date | None


@dataclass(frozen=True)
class Stat:
    id: str
    metric: str
    label: str | None
    value: str  # canonical decimal text (never quantised by sealing)
    unit: str
    unit_label: str | None
    period: Period
    scope: str
    as_of: date
    evidence_ids: tuple[str, ...]
    derivation: str
    operation: str | None
    derived_from: tuple[str, ...]
    precision: str

    @property
    def number(self) -> Decimal:
        return Decimal(self.value)


@dataclass(frozen=True)
class PlayerProfile:
    id: str
    team: str
    name: str
    position: str
    role_note: str | None
    profile_kind: str
    availability: str
    summary: str
    strengths: tuple[str, ...]
    tactical_importance: str
    importance_note: str | None
    stats: tuple[Stat, ...]
    evidence_ids: tuple[str, ...]
    related_categories: tuple[str, ...]
    uncertainty: str | None


@dataclass(frozen=True)
class Matchup:
    id: str
    kind: str
    home_element: str
    away_element: str
    insight: str
    significance: str
    evidence_ids: tuple[str, ...]
    inference: bool
    premises: tuple[str, ...]
    related_categories: tuple[str, ...]
    uncertainty: str | None


@dataclass(frozen=True)
class ForecastTarget:
    kind: str
    start: datetime
    end: datetime


@dataclass(frozen=True)
class Weather:
    status: str
    venue: str | None
    kickoff_local: str | None  # ISO 8601 with the local UTC offset, kept as written
    timezone: str | None
    forecast_issued_at: datetime | None
    retrieved_at: datetime | None
    forecast_target: ForecastTarget | None
    forecast_scope: str | None
    reported_conditions: str | None
    measurements: tuple[Stat, ...]
    forecast_uncertainty: str | None
    football_implications: str | None
    evidence_ids: tuple[str, ...]
    note: str | None


@dataclass(frozen=True)
class Insight:
    id: str
    topic: str
    insight: str
    basis: str
    evidence_ids: tuple[str, ...]
    premises: tuple[str, ...]
    stats: tuple[Stat, ...]
    related_categories: tuple[str, ...]


@dataclass(frozen=True)
class CoverageEntry:
    factor: str
    side: str
    status: str
    evidence_ids: tuple[str, ...]
    affects: tuple[str, ...]  # empty = default (own side; fixture factors both sides)
    note: str | None

    @property
    def affected_sides(self) -> tuple[str, ...]:
        if self.affects:
            return self.affects
        return TEAM_SIDES if self.side == "fixture" else (self.side,)


@dataclass(frozen=True)
class StructuredFindings:
    schema: str
    players: tuple[PlayerProfile, ...]
    matchups: tuple[Matchup, ...]
    # /1 only; /2 (P9-C2A-WEATHER) has none and leaves it out of the canonical form, so
    # /1 records keep their exact canonical form and integrity hashes
    weather: Weather | None = field(metadata={"omit_if_none": True})
    coverage: tuple[CoverageEntry, ...]
    insights: tuple[Insight, ...]

    def all_stats(self):
        """(container id, stat) pairs for every statistic."""
        for p in self.players:
            for s in p.stats:
                yield p.id, s
        for s in self.weather.measurements if self.weather else ():
            yield "weather", s
        for i in self.insights:
            for s in i.stats:
                yield i.id, s

    def texts(self) -> list[str]:
        """Every free text (exposure scanning covers all of it)."""
        out: list[str] = []
        for p in self.players:
            out += [p.name, p.role_note or "", p.summary, p.importance_note or "",
                    p.uncertainty or "", *p.strengths]  # fmt: skip
        for m in self.matchups:
            out += [m.home_element, m.away_element, m.insight, m.uncertainty or ""]
        if (w := self.weather) is not None:
            out += [w.venue or "", w.reported_conditions or "", w.forecast_uncertainty or "",
                    w.football_implications or "", w.note or ""]  # fmt: skip
        for c in self.coverage:
            out.append(c.note or "")
        for i in self.insights:
            out += [i.topic, i.insight]
        for _, s in self.all_stats():
            out += [s.label or "", s.unit_label or "", s.period.competition or ""]
        return [t for t in out if t]


# ----------------------------------------------------------------------------- fields
STAT_FIELDS = ("id", "metric", "label", "value", "unit", "unit_label", "period", "scope",
               "as_of", "evidence_ids", "derivation", "operation", "derived_from",
               "precision")  # fmt: skip
PERIOD_FIELDS = ("kind", "season", "competition", "n", "start", "end")
PROFILE_FIELDS = ("id", "team", "name", "position", "role_note", "profile_kind",
                  "availability", "summary", "strengths", "tactical_importance",
                  "importance_note", "stats", "evidence_ids", "related_categories",
                  "uncertainty")  # fmt: skip
MATCHUP_FIELDS = ("id", "kind", "home_element", "away_element", "insight", "significance",
                  "evidence_ids", "inference", "premises", "related_categories",
                  "uncertainty")  # fmt: skip
TARGET_FIELDS = ("kind", "start", "end")
WEATHER_FIELDS = ("status", "venue", "kickoff_local", "timezone", "forecast_issued_at",
                  "retrieved_at", "forecast_target", "forecast_scope", "reported_conditions",
                  "measurements", "forecast_uncertainty", "football_implications",
                  "evidence_ids", "note")  # fmt: skip
INSIGHT_FIELDS = ("id", "topic", "insight", "basis", "evidence_ids", "premises", "stats",
                  "related_categories")  # fmt: skip
COVERAGE_FIELDS = ("factor", "side", "status", "evidence_ids", "affects", "note")
FINDINGS_FIELDS_V1 = ("schema", "players", "matchups", "weather", "coverage", "insights")
FINDINGS_FIELDS = ("schema", "players", "matchups", "coverage", "insights")  # /2


# ----------------------------------------------------------------------------- parser
def _list(p, v, where) -> list:
    if not isinstance(v, list):
        p.err("wrong_type", where, "expected a list")
        return []
    return v


def _opt_text(p, d, k, where, limit=None):
    return p.text(d.get(k), f"{where}.{k}", limit or policy.MAX_NOTE, optional=True)


def _period(p, d, where) -> Period:
    d = p.obj(d, where, PERIOD_FIELDS) or {}
    n = d.get("n")
    if n is not None and (isinstance(n, bool) or not isinstance(n, int)):
        p.err("wrong_type", f"{where}.n", "expected a whole number or null")
        n = None
    return Period(
        kind=p.enum(d.get("kind"), f"{where}.kind", policy.STAT_PERIOD_KINDS) or "career",
        season=p.text(d.get("season"), f"{where}.season", 20, optional=True),
        competition=p.text(
            d.get("competition"), f"{where}.competition", MAX_SHORT, optional=True
        ),  # fmt: skip
        n=n,
        start=p.day(d.get("start"), f"{where}.start"),
        end=p.day(d.get("end"), f"{where}.end"),
    )


def _stat(p, d, where, known) -> Stat | None:
    d = p.obj(d, where, STAT_FIELDS)
    if d is None:
        return None
    value = d.get("value")
    if not isinstance(value, str) or not DECIMAL_RX.match(value.strip()):
        p.err("bad_value", f"{where}.value",
              f"expected a decimal number as text (at most {policy.STAT_MAX_DECIMALS} "
              "decimal places)")  # fmt: skip
        value = "0"
    as_of = p.day(d.get("as_of"), f"{where}.as_of")
    if as_of is None:
        p.err("missing_field", f"{where}.as_of", "a statistic needs its data date")
        as_of = date.min
    op = d.get("operation")
    stat = Stat(
        id=p.text(d.get("id"), f"{where}.id", 40) or "",
        metric=p.enum(d.get("metric"), f"{where}.metric", tuple(policy.STAT_METRICS)) or "other",
        label=p.text(d.get("label"), f"{where}.label", MAX_SHORT, optional=True),
        value=value.strip(),
        unit=p.enum(d.get("unit"), f"{where}.unit", policy.STAT_UNITS) or "other_unit",
        unit_label=p.text(d.get("unit_label"), f"{where}.unit_label", 40, optional=True),
        period=_period(p, d.get("period"), f"{where}.period"),
        scope=p.enum(d.get("scope"), f"{where}.scope", policy.STAT_SCOPES) or "fixture",
        as_of=as_of,
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids"),
        derivation=p.enum(d.get("derivation"), f"{where}.derivation", policy.STAT_DERIVATIONS)
        or "reported",
        operation=None
        if op is None
        else p.enum(op, f"{where}.operation", policy.STAT_OPERATIONS),  # fmt: skip
        derived_from=p.strings(d.get("derived_from"), f"{where}.derived_from"),
        precision=p.enum(d.get("precision"), f"{where}.precision", policy.STAT_PRECISION)
        or "approximate",
    )
    _refs(p, stat.evidence_ids, f"{where}.evidence_ids", known)
    return stat


def _refs(p, ids, where, known) -> None:
    for r in ids:
        if r not in known:
            p.err("unknown_evidence_ref", where, r)


def _stats(p, v, where, known) -> tuple[Stat, ...]:
    return tuple(
        s for i, x in enumerate(_list(p, v, where))
        if (s := _stat(p, x, f"{where}[{i}]", known)) is not None
    )  # fmt: skip


def _cats(p, d, where) -> tuple[str, ...]:
    return p.strings(d.get("related_categories"), f"{where}.related_categories",
                     choices=RESEARCH_KEYS)  # fmt: skip


def _profile(p, d, where, known) -> PlayerProfile | None:
    d = p.obj(d, where, PROFILE_FIELDS)
    if d is None:
        return None
    strengths = p.strings(d.get("strengths"), f"{where}.strengths")
    for i, s in enumerate(strengths):
        if len(s) > MAX_SHORT:
            p.err("field_too_long", f"{where}.strengths[{i}]", f"at most {MAX_SHORT} characters")
    prof = PlayerProfile(
        id=p.text(d.get("id"), f"{where}.id", 20) or "",
        team=p.enum(d.get("team"), f"{where}.team", TEAM_SIDES) or "home",
        name=p.text(d.get("name"), f"{where}.name", MAX_SHORT) or "",
        position=p.enum(d.get("position"), f"{where}.position", policy.PLAYER_POSITIONS)
        or "unknown",
        role_note=_opt_text(p, d, "role_note", where, MAX_SHORT * 2),
        profile_kind=p.enum(d.get("profile_kind"), f"{where}.profile_kind", policy.PROFILE_KINDS)
        or "noteworthy",  # fmt: skip
        availability=p.enum(
            d.get("availability"), f"{where}.availability", policy.PLAYER_AVAILABILITY
        )
        or "unknown",  # fmt: skip
        summary=p.text(d.get("summary"), f"{where}.summary", policy.MAX_CLAIM) or "",
        strengths=strengths,
        tactical_importance=p.enum(
            d.get("tactical_importance"), f"{where}.tactical_importance", policy.IMPORTANCE
        )
        or "unclear",  # fmt: skip
        importance_note=_opt_text(p, d, "importance_note", where),
        stats=_stats(p, d.get("stats"), f"{where}.stats", known),
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids"),
        related_categories=_cats(p, d, where),
        uncertainty=_opt_text(p, d, "uncertainty", where),
    )
    _refs(p, prof.evidence_ids, f"{where}.evidence_ids", known)
    return prof


def _matchup(p, d, where, known) -> Matchup | None:
    d = p.obj(d, where, MATCHUP_FIELDS)
    if d is None:
        return None
    m = Matchup(
        id=p.text(d.get("id"), f"{where}.id", 20) or "",
        kind=p.enum(d.get("kind"), f"{where}.kind", policy.MATCHUP_KINDS) or "tactical",
        home_element=p.text(d.get("home_element"), f"{where}.home_element", MAX_SHORT) or "",
        away_element=p.text(d.get("away_element"), f"{where}.away_element", MAX_SHORT) or "",
        insight=p.text(d.get("insight"), f"{where}.insight", policy.MAX_CLAIM) or "",
        significance=p.enum(d.get("significance"), f"{where}.significance", policy.IMPORTANCE)
        or "unclear",
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids"),
        inference=p.boolean(d.get("inference"), f"{where}.inference"),
        premises=p.strings(d.get("premises"), f"{where}.premises"),
        related_categories=_cats(p, d, where),
        uncertainty=_opt_text(p, d, "uncertainty", where),
    )
    _refs(p, m.evidence_ids, f"{where}.evidence_ids", known)
    return m


def _target(p, d, where) -> ForecastTarget | None:
    if d is None:
        return None
    d = p.obj(d, where, TARGET_FIELDS)
    if d is None:
        return None
    start = p.when(d.get("start"), f"{where}.start", optional=False)
    end = p.when(d.get("end"), f"{where}.end", optional=False)
    kind = p.enum(d.get("kind"), f"{where}.kind", policy.FORECAST_TARGET_KINDS)
    if start is None or end is None or kind is None:
        return None
    return ForecastTarget(kind, start, end)


def _weather(p, d, where, known) -> Weather:
    d = p.obj(d, where, WEATHER_FIELDS) or {}
    w = Weather(
        status=p.enum(d.get("status"), f"{where}.status", policy.COVERAGE_STATUSES)
        or "not_investigated",
        venue=_opt_text(p, d, "venue", where, MAX_SHORT * 2),
        kickoff_local=p.text(d.get("kickoff_local"), f"{where}.kickoff_local", 40,
                             optional=True),  # fmt: skip
        timezone=p.text(d.get("timezone"), f"{where}.timezone", 64, optional=True),
        forecast_issued_at=p.when(d.get("forecast_issued_at"), f"{where}.forecast_issued_at"),
        retrieved_at=p.when(d.get("retrieved_at"), f"{where}.retrieved_at"),
        forecast_target=_target(p, d.get("forecast_target"), f"{where}.forecast_target"),
        forecast_scope=None if d.get("forecast_scope") is None else p.enum(
            d.get("forecast_scope"), f"{where}.forecast_scope", policy.FORECAST_SCOPES),
        reported_conditions=_opt_text(p, d, "reported_conditions", where),
        measurements=_stats(p, d.get("measurements"), f"{where}.measurements", known),
        forecast_uncertainty=_opt_text(p, d, "forecast_uncertainty", where),
        football_implications=_opt_text(p, d, "football_implications", where),
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids"),
        note=_opt_text(p, d, "note", where),
    )  # fmt: skip
    _refs(p, w.evidence_ids, f"{where}.evidence_ids", known)
    return w


def _insight(p, d, where, known) -> Insight | None:
    d = p.obj(d, where, INSIGHT_FIELDS)
    if d is None:
        return None
    i = Insight(
        id=p.text(d.get("id"), f"{where}.id", 20) or "",
        topic=p.text(d.get("topic"), f"{where}.topic", MAX_SHORT) or "",
        insight=p.text(d.get("insight"), f"{where}.insight", policy.MAX_CLAIM) or "",
        basis=p.enum(d.get("basis"), f"{where}.basis", policy.INSIGHT_BASES) or "inference",
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids"),
        premises=p.strings(d.get("premises"), f"{where}.premises"),
        stats=_stats(p, d.get("stats"), f"{where}.stats", known),
        related_categories=_cats(p, d, where),
    )
    _refs(p, i.evidence_ids, f"{where}.evidence_ids", known)
    return i


def _coverage(p, d, where, known) -> CoverageEntry | None:
    d = p.obj(d, where, COVERAGE_FIELDS)
    if d is None:
        return None
    c = CoverageEntry(
        factor=p.enum(d.get("factor"), f"{where}.factor", tuple(FACTOR_CATEGORY)) or "",
        side=p.enum(d.get("side"), f"{where}.side", (*TEAM_SIDES, "fixture")) or "fixture",
        status=p.enum(d.get("status"), f"{where}.status", policy.COVERAGE_STATUSES)
        or "not_investigated",
        evidence_ids=p.strings(d.get("evidence_ids"), f"{where}.evidence_ids"),
        affects=p.strings(d.get("affects"), f"{where}.affects", choices=TEAM_SIDES),
        note=_opt_text(p, d, "note", where),
    )
    _refs(p, c.evidence_ids, f"{where}.evidence_ids", known)
    return c


def parse_findings(p, raw, known_evidence: set[str]) -> StructuredFindings | None:
    """Structural parse (types, enums, required and unknown fields, evidence ids exist).
    Used for current research and for stored records alike; ``check_findings`` applies
    the current contract."""
    where = "structured_findings"
    v1 = isinstance(raw, dict) and raw.get("schema") == policy.FINDINGS_SCHEMA_V1
    d = p.obj(raw, where, FINDINGS_FIELDS_V1 if v1 else FINDINGS_FIELDS)
    if d is None:
        return None
    if d.get("schema") not in policy.FINDINGS_SCHEMAS:
        p.err("bad_value", f"{where}.schema", f"expected {policy.FINDINGS_SCHEMA}")
    k = known_evidence
    return StructuredFindings(
        schema=policy.FINDINGS_SCHEMA_V1 if v1 else policy.FINDINGS_SCHEMA,
        players=tuple(x for i, r in enumerate(_list(p, d.get("players"), f"{where}.players"))
                      if (x := _profile(p, r, f"{where}.players[{i}]", k)) is not None),
        matchups=tuple(x for i, r in enumerate(_list(p, d.get("matchups"), f"{where}.matchups"))
                       if (x := _matchup(p, r, f"{where}.matchups[{i}]", k)) is not None),
        weather=_weather(p, d.get("weather"), f"{where}.weather", k) if v1 else None,
        coverage=tuple(x for i, r in enumerate(_list(p, d.get("coverage"), f"{where}.coverage"))
                       if (x := _coverage(p, r, f"{where}.coverage[{i}]", k)) is not None),
        insights=tuple(x for i, r in enumerate(_list(p, d.get("insights"), f"{where}.insights"))
                       if (x := _insight(p, r, f"{where}.insights[{i}]", k)) is not None),
    )  # fmt: skip


# ------------------------------------------------------------------- current contract
class _Checks:
    def __init__(self, reason_cls):
        self.reason = reason_cls
        self.reasons: list = []
        self.flags: list = []

    def no(self, code, where, text):
        self.reasons.append(self.reason(code, where, text))

    def flag(self, code, where, text):
        self.flags.append(self.reason(code, where, text))


def _decimals(text: str) -> int:
    return len(text.split(".", 1)[1]) if "." in text else 0


def _concerns(info, team: str) -> bool:
    """Evidence about this team, both teams, or neither team in particular."""
    return info.item.team in (team, "both", "neither")


def _usable(ids, infos) -> list:
    return [infos[r] for r in ids if r in infos and not infos[r].excluded]


def _effective_unit(s: Stat, units) -> str:
    """The unit a statistic is validated in (P9-C2A-R8-UNITS): other_unit whose label names a
    listed unit alias (for example "mph") counts as that unit. The sealed measurement keeps
    its reported unit and label unchanged."""
    if s.unit == "other_unit" and s.unit_label:
        label = " ".join(s.unit_label.strip().lower().split())
        for unit, aliases in policy.STAT_UNIT_LABEL_ALIASES.items():
            if unit in units and label in aliases:
                return unit
    return s.unit


def _check_stat(ck, s: Stat, where, *, container, team, infos, ctx, container_v1=True) -> None:
    family, units, (lo, hi), integer = policy.STAT_METRICS[s.metric]
    as_of_day = ctx.as_of.date()
    if container == "weather":
        if family != "weather":
            ck.no("stat_wrong_container", where, "only weather measurements belong here")
        if s.scope != "fixture":
            ck.no("stat_scope_mismatch", where, "weather measurements are fixture-scoped")
        if s.period.kind not in policy.WEATHER_PERIOD_KINDS:
            ck.no("stat_period_mismatch", where, "a weather measurement needs a forecast period")
    else:
        if family == "weather":
            # /2 (P9-C2A-WEATHER): weather figures stay in the evidence claim text
            ck.no("stat_wrong_container", where, "weather measurements belong in weather"
                  if container_v1 else "weather figures are not statistics; keep them in "
                  "the weather evidence claim")  # fmt: skip
        if s.period.kind in policy.WEATHER_PERIOD_KINDS:
            ck.no("stat_period_mismatch", where, "forecast periods are for weather only")
        expected = ("player",) if container == "profile" else ("team", "fixture")
        if s.scope not in expected:
            ck.no("stat_scope_mismatch", where,
                  f"scope {s.scope} does not fit a {container} statistic")  # fmt: skip
    if _effective_unit(s, units) not in units:
        ck.no("stat_unit_mismatch", where, f"{s.metric} is measured in {', '.join(units)}")
    v = s.number
    if s.unit == "per_90":
        hi = policy.STAT_PER_90_MAX
    if not (Decimal(lo) <= v <= Decimal(hi)):
        ck.no("stat_out_of_range", where, f"{s.metric} {s.value} outside {lo} to {hi}")
    if integer and v != v.to_integral_value():
        ck.no("stat_not_whole", where, f"{s.metric} is a whole number")
    if s.unit == "percent" and not (Decimal(0) <= v <= Decimal(100)):
        ck.no("stat_out_of_range", where, "a percentage is between 0 and 100")
    if s.metric == "other" and not s.label:
        ck.no("stat_label_missing", where, "an other metric needs a label")
    if s.unit == "other_unit" and not s.unit_label:
        ck.no("stat_label_missing", where, "other_unit needs a unit label")
    for text in (s.label, s.unit_label):
        if text and PROHIBITED_LABEL_RX.search(text):
            ck.no(
                "stat_prohibited_quantity",
                where,
                f"'{text}' names a model or market quantity, not a descriptive fact",
            )
    _check_period(ck, s.period, where, as_of_day)
    if s.as_of > as_of_day:
        ck.no("stat_after_research_time", where, "data date after the research time")
    # evidence
    if not s.evidence_ids:
        ck.no("stat_without_evidence", where, "every statistic cites evidence")
    usable = _usable(s.evidence_ids, infos)
    if s.evidence_ids and not usable:
        ck.no("stat_evidence_excluded", where, "every cited item was withheld")
    types = {i.item.claim_type for i in usable}
    if container == "weather" and usable and not types & set(WEATHER_EVIDENCE_TYPES):
        ck.no("stat_evidence_mismatch", where, "weather measurements cite weather evidence")
    if container != "weather" and usable and types <= set(FOOTBALL_EVIDENCE_EXCLUDED_TYPES):
        ck.no("stat_evidence_mismatch", where, "football statistics cite football evidence")
    if team and usable and not all(_concerns(i, team) for i in usable):
        ck.no("stat_wrong_team", where, f"cited evidence must concern the {team} team")
    if s.metric in ("provider_xg", "provider_xa") and not any(
        src.publisher_type == "statistics_provider" for i in usable for src in i.item.sources
    ):
        ck.no("provider_xg_source", where,
              "provider xG and xA need a statistics-provider source")  # fmt: skip
    # derivation
    if s.derivation == "reported" and (s.operation or s.derived_from):
        ck.no("stat_derivation_inconsistent", where, "a reported statistic has no operation")


def _check_period(ck, per: Period, where, as_of_day) -> None:
    w = f"{where}.period"
    k = per.kind
    if per.season and not SEASON_RX.match(per.season):
        ck.no("stat_period_invalid", w, "season is written 2026 or 2026/27")
    if k == "season" and not per.season:
        ck.no("stat_period_invalid", w, "a season period needs the season")
    if k == "competition_season" and not (per.season and per.competition):
        ck.no("stat_period_invalid", w, "needs the season and the competition")
    if k == "last_n_matches" and not (per.n and 1 <= per.n <= 100):
        ck.no("stat_period_invalid", w, "last_n_matches needs n between 1 and 100")
    if k == "last_n_days" and not (per.n and 1 <= per.n <= 400):
        ck.no("stat_period_invalid", w, "last_n_days needs n between 1 and 400")
    if k in ("date_range", "forecast_window"):
        if per.start is None or per.end is None or per.start > per.end:
            ck.no("stat_period_invalid", w, "needs a start no later than the end")
        elif k == "date_range" and per.end > as_of_day:
            ck.no("stat_period_invalid", w, "a reported range cannot end after the research time")
    if k not in ("last_n_matches", "last_n_days") and per.n is not None:
        ck.no("stat_period_invalid", w, "n applies only to last_n periods")


def _check_derived(ck, container_stats: dict[str, Stat], s: Stat, where) -> None:
    if s.derivation != "derived":
        return
    ops = [container_stats.get(r) for r in s.derived_from]
    if s.operation is None or not s.derived_from or None in ops:
        ck.no("stat_derivation_unverifiable", where,
              "a derived statistic names its operation and reported operands in the same "
              "profile, insight or weather object")  # fmt: skip
        return
    if any(o.derivation != "reported" for o in ops):
        ck.no("stat_derivation_unverifiable", where, "operands must be reported statistics")
        return
    vals = [o.number for o in ops]
    op = s.operation
    try:
        if op == "sum":
            got = sum(vals, Decimal(0))
        elif len(vals) != 2:
            raise ValueError("needs exactly two operands")
        elif op == "difference":
            got = vals[0] - vals[1]
        elif op == "ratio":
            got = vals[0] / vals[1]
        elif op == "per_90":
            if ops[1].metric != "minutes":
                raise ValueError("per_90 divides by a minutes statistic")
            got = vals[0] / vals[1] * 90
        else:  # percentage
            got = vals[0] / vals[1] * 100
    except (ValueError, ZeroDivisionError, InvalidOperation) as exc:
        ck.no("stat_derivation_unverifiable", where, str(exc) or "division by zero")
        return
    tolerance = Decimal(5) / Decimal(10) ** (_decimals(s.value) + 1)
    if abs(got - s.number) > tolerance:
        ck.no("stat_derivation_mismatch", where,
              f"{op} of the operands is {got:.4f}, stated {s.value}")  # fmt: skip
    expected_unit = {"per_90": "per_90", "percentage": "percent", "ratio": "ratio"}.get(op)
    if expected_unit and s.unit != expected_unit:
        ck.no("stat_unit_mismatch", where, f"a {op} is expressed in {expected_unit}")
    union = {r for o in ops for r in o.evidence_ids}
    if not set(s.evidence_ids) <= union:
        ck.no("stat_derivation_unverifiable", where,
              "a derived statistic cites only its operands' evidence")  # fmt: skip


def _premises_ok(ck, premises, where, known_evidence, finding_ids) -> None:
    if not premises:
        ck.no("inference_without_premises", where, "an inference names its premises")
    for r in premises:
        if r not in known_evidence and r not in finding_ids:
            ck.no("unknown_premise", where, r)


def _check_weather_times(ck, w: Weather, ctx, observed, where) -> None:
    """Weather times with application-observed provider timing (P9-C2A-R7-CONTRACT,
    consistent with D-5-5). The forecast issue time is source information: a time after
    the research time (``as_of``) keeps the forecast from supporting a material finding
    (and, in validation, any adjustment). The retrieval time is the model's own report:
    it is never compared with ``as_of`` (live retrieval always follows it) and an
    implausible value is flagged, never rejected."""
    issued, got = w.forecast_issued_at, w.retrieved_at
    if issued is not None and issued > ctx.as_of:
        if w.status == "investigated_material":
            ck.no("weather_effect_inadmissible", f"{where}.forecast_issued_at",
                  "a forecast issued after the research time cannot support a material "
                  "weather finding")  # fmt: skip
        else:
            ck.flag("weather_issued_after_research_time", f"{where}.forecast_issued_at",
                    "forecast issued after the research time: context only")  # fmt: skip
    if got is None:
        return
    if issued is not None and issued > got:
        ck.flag("weather_times_inconsistent", where,
                "issue time later than the model-reported retrieval time (unverified)")  # fmt: skip
    started = getattr(observed, "request_started_at", None)
    received = getattr(observed, "response_received_at", None)
    if (
        started is not None
        and received is not None
        and not (started - timedelta(days=1)).date()
        <= got.date()
        <= (received + timedelta(days=1)).date()
    ):
        ck.flag("weather_retrieved_at_outside_request_window", f"{where}.retrieved_at",
                "model-reported retrieval time outside the observed provider request "
                "window (unverified)")  # fmt: skip


def _check_weather(ck, w: Weather, ctx, infos, state, observed=None) -> None:
    where = "structured_findings.weather"
    if state == "C" and w.status == "already_reflected":
        ck.no("already_reflected_in_state_c", where, "State C has no baseline to reflect it")
    investigated = w.status in ("investigated_material", "investigated_nothing_material",
                                "already_reflected")  # fmt: skip
    if investigated:
        usable = _usable(w.evidence_ids, infos)
        if not usable:
            ck.no("weather_without_evidence", where, f"{w.status} needs usable weather evidence")
        elif not any(i.item.claim_type in WEATHER_EVIDENCE_TYPES for i in usable):
            ck.no("weather_evidence_mismatch", where, "cite at least one weather evidence item")
        for k in ("retrieved_at", "forecast_target", "forecast_scope", "reported_conditions"):
            if getattr(w, k) is None:
                if k == "retrieved_at" and observed is not None:
                    # P9-C2A-R7-CONTRACT: a model-reported retrieval time is a diagnostic,
                    # not evidence; its absence is disclosed, never a rejection
                    ck.flag("weather_retrieval_time_unknown", f"{where}.{k}",
                            "retrieval time not stated (model-reported in any case)")  # fmt: skip
                else:
                    ck.no("weather_incomplete", f"{where}.{k}", f"{w.status} needs {k}")
    else:
        if not w.note:
            ck.no("weather_note_missing", where, f"{w.status} needs a note saying what happened")
        if w.measurements:
            ck.no("weather_measurements_unsupported", where,
                  f"{w.status} cannot carry measurements")  # fmt: skip
        if w.status in ("not_applicable", "not_investigated") and w.evidence_ids:
            ck.no("weather_evidence_unexpected", where, f"{w.status} cites no evidence")
    if len(w.measurements) > policy.FINDINGS_CAPS["weather_measurements"]:
        ck.no("findings_cap_exceeded", f"{where}.measurements",
              f"at most {policy.FINDINGS_CAPS['weather_measurements']}")  # fmt: skip
    # venue time
    local = None
    if w.kickoff_local is not None:
        try:
            local = datetime.fromisoformat(w.kickoff_local)
        except ValueError:
            local = None
        if local is None or local.tzinfo is None:
            ck.no("weather_kickoff_invalid", f"{where}.kickoff_local",
                  "expected an ISO 8601 local time with its UTC offset")  # fmt: skip
            local = None
        elif local != ctx.kickoff_at:
            ck.no("weather_kickoff_mismatch", f"{where}.kickoff_local",
                  "local kickoff is not the fixture's kickoff instant")  # fmt: skip
    if w.timezone is not None:
        try:
            tz = ZoneInfo(w.timezone)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            ck.no("weather_timezone_invalid", f"{where}.timezone", "unknown IANA time zone")
        else:
            if local is not None and local.utcoffset() != ctx.kickoff_at.astimezone(tz).utcoffset():
                ck.no("weather_timezone_mismatch", f"{where}.timezone",
                      "the local offset does not match the time zone at kickoff")  # fmt: skip
    if observed is not None:
        _check_weather_times(ck, w, ctx, observed, where)
    else:
        # legacy and test runs without application-observed timing: unchanged rules
        if w.forecast_issued_at and w.retrieved_at and w.forecast_issued_at > w.retrieved_at:
            ck.no("weather_times_inconsistent", where,
                  "a forecast is issued before it is retrieved")  # fmt: skip
        for k in ("forecast_issued_at", "retrieved_at"):
            t = getattr(w, k)
            if t is not None and t > ctx.as_of:
                ck.no("weather_after_research_time", f"{where}.{k}", "after the research time")
    t = w.forecast_target
    if t is not None:
        span = t.end - t.start
        limit = (
            timedelta(hours=3)
            if t.kind == "kickoff_hour"
            else (timedelta(hours=6) if t.kind == "match_window" else timedelta(hours=36))
        )
        if t.start > t.end or not (t.start <= ctx.kickoff_at <= t.end) or span > limit:
            ck.no("weather_target_mismatch", f"{where}.forecast_target",
                  f"a {t.kind} forecast period must include kickoff and span at most "
                  f"{int(limit.total_seconds() // 3600)} hours")  # fmt: skip


def check_findings(sf: StructuredFindings, proposal, ctx, infos, state, reason_cls, observed=None):
    """Current-contract checks of one structured findings object. Returns (reasons, flags)."""
    ck = _Checks(reason_cls)
    base = "structured_findings"
    known = {e.id for e in proposal.evidence}
    caps = policy.FINDINGS_CAPS
    # unique ids across every finding and statistic (stable correction targets)
    ids = ([p.id for p in sf.players] + [m.id for m in sf.matchups]
           + [i.id for i in sf.insights] + [s.id for _, s in sf.all_stats()])  # fmt: skip
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        ck.no("duplicate_finding_id", base, ", ".join(dup))
    clash = sorted(set(ids) & known)
    if clash:
        ck.no("duplicate_finding_id", base, "ids also used by evidence: " + ", ".join(clash))
    finding_ids = set(ids)
    # caps (output bounds, not quotas)
    for side in TEAM_SIDES:
        n = sum(1 for p in sf.players if p.team == side)
        if n > caps["players_per_team"]:
            ck.no("findings_cap_exceeded", f"{base}.players",
                  f"at most {caps['players_per_team']} profiles per team")  # fmt: skip
    if len(sf.matchups) > caps["matchups"]:
        ck.no("findings_cap_exceeded", f"{base}.matchups", f"at most {caps['matchups']}")
    if len(sf.insights) > caps["insights"]:
        ck.no("findings_cap_exceeded", f"{base}.insights", f"at most {caps['insights']}")
    # player profiles: factual, evidence-backed
    for p in sf.players:
        w = f"{base}.players.{p.id}"
        if len(p.stats) > caps["stats_per_profile"]:
            ck.no("findings_cap_exceeded", w, f"at most {caps['stats_per_profile']} statistics")
        if len(p.strengths) > caps["strengths"]:
            ck.no("findings_cap_exceeded", w, f"at most {caps['strengths']} strengths")
        usable = _usable(p.evidence_ids, infos)
        if not p.evidence_ids:
            ck.no("profile_without_evidence", w, "a player profile cites its sources")
        elif not usable:
            ck.no("profile_evidence_excluded", w, "every cited item was withheld")
        elif not all(_concerns(i, p.team) for i in usable):
            ck.no("profile_wrong_team", w, f"cited evidence must concern the {p.team} team")
        stats = {s.id: s for s in p.stats}
        for s in p.stats:
            sw = f"{w}.stats.{s.id}"
            _check_stat(
                ck,
                s,
                sw,
                container="profile",
                team=p.team,
                infos=infos,
                ctx=ctx,
                container_v1=sf.weather is not None,
            )
            _check_derived(ck, stats, s, sw)
    # matchups: evidence-backed, or a declared inference with premises
    for m in sf.matchups:
        w = f"{base}.matchups.{m.id}"
        if m.inference:
            _premises_ok(ck, m.premises, w, known, finding_ids - {m.id})
        elif not m.evidence_ids:
            ck.no("matchup_without_evidence", w, "cite evidence or mark it an inference")
        elif not _usable(m.evidence_ids, infos):
            ck.no("matchup_evidence_excluded", w, "every cited item was withheld")
        if not m.inference and m.premises:
            ck.no("premises_without_inference", w, "premises belong to inferences")
    # insights
    for i in sf.insights:
        w = f"{base}.insights.{i.id}"
        if len(i.stats) > caps["stats_per_insight"]:
            ck.no("findings_cap_exceeded", w, f"at most {caps['stats_per_insight']} statistics")
        if i.basis == "evidence":
            if not i.evidence_ids:
                ck.no("insight_without_evidence", w, "an evidence-based insight cites evidence")
            elif not _usable(i.evidence_ids, infos):
                ck.no("insight_evidence_excluded", w, "every cited item was withheld")
            if i.premises:
                ck.no("premises_without_inference", w, "premises belong to inferences")
        else:
            _premises_ok(ck, i.premises, w, known, finding_ids - {i.id})
        stats = {s.id: s for s in i.stats}
        for s in i.stats:
            sw = f"{w}.stats.{s.id}"
            _check_stat(
                ck,
                s,
                sw,
                container="insight",
                team=None,
                infos=infos,
                ctx=ctx,
                container_v1=sf.weather is not None,
            )
            _check_derived(ck, stats, s, sw)
    # weather: the /1 contract only (P9-C2A-WEATHER: /2 has no structured weather section)
    if sf.weather is not None:
        _check_weather(ck, sf.weather, ctx, infos, state, observed)
        wstats = {s.id: s for s in sf.weather.measurements}
        for s in sf.weather.measurements:
            sw = f"{base}.weather.measurements.{s.id}"
            _check_stat(ck, s, sw, container="weather", team=None, infos=infos, ctx=ctx)
            _check_derived(ck, wstats, s, sw)
    _check_coverage(ck, sf, infos, state)
    return ck.reasons, ck.flags


def _check_coverage(ck, sf: StructuredFindings, infos, state) -> None:
    base = "structured_findings.coverage"
    seen: dict[tuple[str, str], int] = defaultdict(int)
    for c in sf.coverage:
        w = f"{base}.{c.factor}.{c.side}"
        seen[(c.factor, c.side)] += 1
        scope = FACTOR_SCOPE.get(c.factor)
        if (scope == "team") != (c.side in TEAM_SIDES):
            ck.no(
                "coverage_side_invalid",
                w,
                f"{c.factor} is recorded {'per team' if scope == 'team' else 'once'}",
            )
        if state == "C" and c.status == "already_reflected":
            ck.no("already_reflected_in_state_c", w, "State C has no baseline to reflect it")
        if len(set(c.affects)) != len(c.affects):
            ck.no("coverage_side_invalid", w, "affects lists each side once")
        if c.status in ("investigated_material", "already_reflected"):
            usable = _usable(c.evidence_ids, infos)
            if not usable:
                ck.no("coverage_without_evidence", w, f"{c.status} needs usable evidence")
            elif c.side in TEAM_SIDES:
                # P9-C2A-R7-CONTRACT: a team entry is anchored on its own side's evidence;
                # correctly attributed opponent evidence may inform a comparative
                # assessment (attribution is never changed; effect alignment, limits and
                # double counting apply unchanged)
                if not any(_concerns(i, c.side) for i in usable):
                    ck.no("coverage_wrong_team", w,
                          f"cites no usable evidence concerning the {c.side} team")  # fmt: skip
                opponent = [i.item.id for i in usable if not _concerns(i, c.side)]
                if opponent:
                    ck.flag(
                        "coverage_comparative_evidence",
                        w,
                        "comparative use of opponent evidence: " + ", ".join(opponent),
                    )
        if c.status == "not_investigated" and c.evidence_ids:
            ck.no("coverage_evidence_unexpected", w, "not investigated cites no evidence")
        if c.status in ("not_investigated", "insufficient_evidence") and not c.note:
            ck.no("coverage_note_missing", w, f"{c.status} needs a note")
    mandatory = MANDATORY_COVERAGE_BY_SCHEMA.get(sf.schema, MANDATORY_COVERAGE)
    for key in mandatory:
        if seen.get(key, 0) == 0:
            ck.no("coverage_missing", f"{base}.{key[0]}.{key[1]}", "mandatory coverage item")
        elif seen[key] > 1:
            ck.no("coverage_duplicate", f"{base}.{key[0]}.{key[1]}", "recorded more than once")
    unknown = [k for k in seen if k not in mandatory]
    for k in unknown:
        if k[0] == "weather" and sf.weather is None:
            # /2 has no weather item; an entry is disclosed and ignored, never a rejection
            ck.flag("weather_coverage_ignored", f"{base}.weather.fixture",
                    "weather is not a /2 coverage item; record material weather under "
                    "venue_pitch")  # fmt: skip
            continue
        if FACTOR_SCOPE.get(k[0]):
            continue  # side mismatch already reported
        ck.no("coverage_side_invalid", f"{base}.{k[0]}.{k[1]}", "unknown coverage item")
    weather_cov = [c for c in sf.coverage if c.factor == "weather"] if sf.weather else []
    if weather_cov and weather_cov[0].status != sf.weather.status:
        ck.no(
            "weather_coverage_mismatch",
            f"{base}.weather.fixture",
            f"coverage says {weather_cov[0].status}, weather says {sf.weather.status}",
        )
    elif (
        weather_cov
        and sf.weather.evidence_ids
        and weather_cov[0].evidence_ids
        and not set(weather_cov[0].evidence_ids) & set(sf.weather.evidence_ids)
    ):
        ck.no("weather_coverage_mismatch", f"{base}.weather.fixture",
              "coverage and weather cite different evidence")  # fmt: skip
    # owner-review flags: a key-players finding with no profile for that team
    for side in TEAM_SIDES:
        kp = next((c for c in sf.coverage if c.factor == "key_players" and c.side == side), None)
        if (kp is not None and kp.status == "investigated_material"
                and not any(p.team == side for p in sf.players)):  # fmt: skip
            ck.flag(
                "key_players_without_profile",
                f"{base}.key_players.{side}",
                "key players investigated as material but no profile recorded",
            )


def check_alignment(sf: StructuredFindings, proposal, state, reason_cls):
    """Adjustments against coverage (F0 section 20.4). Returns (reasons, flags).

    * Only ``investigated_material`` coverage supports an effect; ``already_reflected``
      never independently justifies an adjustment.
    * An effect on side s in category K needs a material entry of K whose affected sides
      include s (own side by default, both for fixture factors; an explicit ``affects``
      declares a cross-team mechanism), and the effect's evidence must overlap that
      entry's evidence.
    * States A and B: when every factor of K relevant to side s was not investigated, the
      value for s is 0.00 with zero reason insufficient_evidence.
    """
    ck = _Checks(reason_cls)
    numeric = state in ("A", "B")
    for c in proposal.categories:
        entries = [e for e in sf.coverage if FACTOR_CATEGORY.get(e.factor) == c.key]
        for i, f in enumerate(c.effects if numeric else ()):  # State C: no effects at all
            w = f"categories.{c.key}.effects[{i}]"
            support = [
                e
                for e in entries
                if e.status == "investigated_material" and f.side in e.affected_sides
            ]
            if not support:
                ck.no(
                    "effect_without_material_coverage",
                    w,
                    f"no investigated_material {c.key} coverage affects the {f.side} side",
                )
            elif not any(set(f.evidence_ids) & set(e.evidence_ids) for e in support):
                ck.no(
                    "effect_evidence_not_in_coverage",
                    w,
                    "the effect's evidence is not cited by the supporting coverage entry",
                )
        for s in SIDES:
            relevant = [e for e in entries if e.side in (s, "fixture")]
            material_for_s = [e for e in entries if e.status == "investigated_material"
                              and s in e.affected_sides]  # fmt: skip
            if numeric and relevant and all(e.status == "not_investigated" for e in relevant):
                v = c.value(s)
                zr = c.zero_reason_home if s == "home" else c.zero_reason_away
                if v not in (None, 0) or zr != "insufficient_evidence":
                    ck.no(
                        "not_investigated_requires_zero",
                        f"categories.{c.key}.{s}",
                        "nothing investigated: 0.00 with insufficient_evidence",
                    )
            if numeric:
                zr = c.zero_reason_home if s == "home" else c.zero_reason_away
                if zr == "insufficient_evidence" and material_for_s and c.value(s) == 0:
                    ck.flag(
                        "coverage_zero_reason_mismatch",
                        f"categories.{c.key}.{s}",
                        "material coverage but zero reason insufficient_evidence",
                    )
                if zr == "already_reflected" and not any(
                    e.status == "already_reflected" for e in relevant
                ):
                    ck.flag(
                        "coverage_zero_reason_mismatch",
                        f"categories.{c.key}.{s}",
                        "zero reason already_reflected without already_reflected coverage",
                    )
            else:
                d = c.direction_home if s == "home" else c.direction_away
                if d in ("up", "down") and not material_for_s:
                    ck.flag(
                        "direction_without_material_coverage",
                        f"categories.{c.key}.{s}",
                        f"direction {d} without investigated_material coverage",
                    )
    return ck.reasons, ck.flags


REVISION_DEPARTURE = "revision_departs_from_original_coverage"


def revision_departures(reference: StructuredFindings, proposal, state, reason_cls) -> list:
    """The flags of a formal revision measured against the original run's sealed
    coverage (F1 refinement, P9-CP95F-F1-REFINE): every alignment rule the revision
    breaks becomes a ``revision_departs_from_original_coverage`` flag carrying the rule
    and location, followed by the alignment flags. Never a rejection.

    A pure function of the original sealed findings, the revision's proposal and the
    state: the validator calls it when a revision is proposed and the research summary
    (F2) calls it to recompute the same flags from the sealed records."""
    r, fl = check_alignment(reference, proposal, state, reason_cls)
    return [reason_cls(REVISION_DEPARTURE, x.where, f"{x.code}: {x.text}") for x in r] + list(fl)


__all__ = [
    "MANDATORY_COVERAGE",
    "CoverageEntry",
    "Insight",
    "Matchup",
    "Period",
    "PlayerProfile",
    "Stat",
    "StructuredFindings",
    "Weather",
    "check_alignment",
    "check_findings",
    "parse_findings",
    "revision_departures",
]
