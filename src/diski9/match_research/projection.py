"""Market-free research input and its fingerprint (CP9.2-B).

``build_research_input`` assembles the exact analytical input a research run receives
from typed, application-supplied facts (assembled from the stored football data in
CP9.4; nothing is fetched here and no API-Football client is reachable). Every field
is allowlisted:

* fixture identity and scheduled kickoff;
* the baseline as ``Baseline.research_view()`` (State A model, State B derived
  market-implied estimated goals only, State C none) with its information cutoff;
* stored-data freshness;
* recent form, league positions and head-to-head results (factual numbers, allowed
  in every state);
* the previous and upcoming 14-day schedules of both teams, as known at the research
  time: entries first recorded after the research time are dropped, and when a
  fixture was rescheduled the latest version known at the research time is used.
* optionally (CP9.4-A), a machine-readable coverage statement under
  ``stored_data.coverage``: what the stored data does and does not cover.

``fingerprint`` is a SHA-256 of the canonical input, binding a run to exactly what it
saw. ``assert_market_free`` re-checks the assembled input (defence in depth).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from . import policy, sealing
from .contracts import Baseline
from .framework import SIDES

PREVIOUS_DAYS = policy.FRESHNESS["fitness"]  # 14 days back
UPCOMING_DAYS = policy.SCHEDULE_LOOKAHEAD  # 14 days ahead
MARKET_KEYS = frozenset(
    {
        "odds",
        "price",
        "prices",
        "consensus",
        "bookmaker",
        "bookmakers",
        "payout",
        "payouts",
        "expected_value",
        "ev",
        "edge",
        "value",
        "implied_probability",
        "market_probabilities",
        "max_abs_residual",
        "markets_used",
        "overround",
    }
)
INPUT_VERSION_V1 = "match_research.input/1"
# CP9.5-C3-C: /2 adds the optional State A ``statistical_profile`` (Power & Tempo,
# design c3a §7.1). /1 inputs, fingerprints and seals keep their exact meaning; reuse
# never crosses versions because the fingerprint covers ``input_version``.
INPUT_VERSION = "match_research.input/2"
INPUT_VERSIONS = (INPUT_VERSION_V1, INPUT_VERSION)


@dataclass(frozen=True)
class FixtureRef:
    fixture_id: int
    competition_id: int
    competition: str
    home_team: str
    away_team: str
    kickoff_at: datetime
    venue: str | None = None


@dataclass(frozen=True)
class Freshness:
    latest_result_kickoff: datetime | None
    latest_ingestion: datetime | None


@dataclass(frozen=True)
class Form:
    results: tuple[str, ...]  # most recent first, "W" / "D" / "L"
    goals_for: int
    goals_against: int
    matches: int


@dataclass(frozen=True)
class Position:
    rank: int
    played: int
    points: int
    teams: int


@dataclass(frozen=True)
class HeadToHead:
    played_on: date
    home_team: str
    away_team: str
    home_goals: int
    away_goals: int
    competition: str


@dataclass(frozen=True)
class ScheduleEntry:
    team: str  # "home" or "away": which side of this fixture the entry belongs to
    fixture_id: int
    kickoff_at: datetime
    opponent: str
    venue: str  # "home" / "away" / "neutral"
    competition: str
    known_at: datetime  # when this version of the entry was first recorded
    status: str = "scheduled"  # scheduled / played / postponed
    extra_time: bool = False
    result: str | None = None  # "2-1" for played matches


class InputError(ValueError):
    pass


def _schedule(entries, fixture: FixtureRef, as_of: datetime) -> dict:
    known = [e for e in entries if e.known_at <= as_of and e.fixture_id != fixture.fixture_id]
    latest: dict[tuple[str, int], ScheduleEntry] = {}
    for e in sorted(known, key=lambda e: e.known_at):
        latest[(e.team, e.fixture_id)] = e  # the version known at the research time
    start = fixture.kickoff_at - PREVIOUS_DAYS
    end = fixture.kickoff_at + UPCOMING_DAYS
    out = {s: {"previous_14_days": [], "upcoming_14_days": []} for s in SIDES}
    for e in sorted(latest.values(), key=lambda e: (e.team, e.kickoff_at)):
        if e.team not in SIDES:
            raise InputError(f"schedule entry team must be home or away, got {e.team!r}")
        if not start <= e.kickoff_at <= end:
            continue
        row = {
            "fixture_id": e.fixture_id,
            "kickoff_at": e.kickoff_at,
            "opponent": e.opponent,
            "venue": e.venue,
            "competition": e.competition,
            "status": e.status,
        }
        if e.kickoff_at < fixture.kickoff_at:
            if e.kickoff_at > as_of:
                continue  # cannot have been played yet
            row.update(extra_time=e.extra_time, result=e.result)
            out[e.team]["previous_14_days"].append(row)
        else:
            out[e.team]["upcoming_14_days"].append(row)
    return out


def build_research_input(
    fixture: FixtureRef,
    baseline: Baseline,
    as_of: datetime,
    *,
    freshness: Freshness,
    form: dict[str, Form] | None = None,
    positions: dict[str, Position] | None = None,
    head_to_head: tuple[HeadToHead, ...] = (),
    schedule: tuple[ScheduleEntry, ...] = (),
    coverage: dict | None = None,
    statistical_profile: dict | None = None,
) -> dict:
    """The exact, market-free analytical input for one research run.

    ``coverage`` (CP9.4-A, D-A3; optional and backward compatible) is a
    machine-readable statement of what the stored data covers, for example that the
    schedules list stored fixtures only and are not a team's complete real-world
    schedule. It is placed at ``stored_data.coverage`` only when given, so inputs
    built without it, and their fingerprints, are unchanged."""
    if as_of >= fixture.kickoff_at:
        raise InputError("research is pre-match only")
    if coverage is not None and not isinstance(coverage, dict):
        raise InputError("coverage must be a mapping")
    if statistical_profile is not None and (
        baseline.state != "A" or not isinstance(statistical_profile, dict)
    ):  # D7/D8/D9: the ratings profile exists in State A original research only
        raise InputError("a statistical profile is allowed in State A only")
    if baseline.observation_window_end is not None and (
        baseline.observation_window_end > as_of or baseline.information_cutoff > as_of
    ):  # a new-shape State B window must lie before the research time; never corrected
        raise InputError("market observations later than the research time")
    if baseline.snapshot_at is not None and baseline.snapshot_at > as_of:
        raise InputError("a historical snapshot later than the research time")
    if baseline.change_recorded_at is not None and baseline.change_recorded_at > as_of:
        raise InputError("a fixture change recorded after the research time")
    data = {
        "input_version": INPUT_VERSION,
        "as_of": as_of,
        "fixture": {
            "fixture_id": fixture.fixture_id,
            "competition_id": fixture.competition_id,
            "competition": fixture.competition,
            "home_team": fixture.home_team,
            "away_team": fixture.away_team,
            "kickoff_at": fixture.kickoff_at,
            "venue": fixture.venue,
        },
        "baseline": baseline.research_view(as_of),
        "information_cutoff": baseline.information_cutoff,
        "stored_data": {
            "latest_result_kickoff": freshness.latest_result_kickoff,
            "latest_ingestion": freshness.latest_ingestion,
        },
        "form": {s: vars(form[s]) for s in SIDES} if form else None,
        "positions": {s: vars(positions[s]) for s in SIDES} if positions else None,
        "head_to_head": [vars(h) for h in head_to_head if h.played_on < as_of.date()],
        "schedule": _schedule(schedule, fixture, as_of),
    }
    if coverage is not None:
        data["stored_data"]["coverage"] = coverage
    if statistical_profile is not None:
        data["statistical_profile"] = statistical_profile
    out = sealing.plain(data)
    assert_market_free(out)
    return out


def assert_market_free(obj, path: str = "input") -> None:
    """Raise if any key in the input names market information."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in MARKET_KEYS:
                raise InputError(f"market information is not allowed in research input: {path}.{k}")
            assert_market_free(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            assert_market_free(v, f"{path}[{i}]")


def fingerprint(research_input: dict) -> str:
    return sealing.digest(research_input)


PROFILE_HIDDEN_KEYS = ("identity",)  # sealed with the input, never shown to the model


def model_view(research_input: dict) -> dict:
    """The research input exactly as the model sees it: the sealed input minus the
    statistical profile's identity block (contracts, rating id, digests; design c3a
    §7.1). Inputs without a profile (all /1 inputs) are returned unchanged."""
    profile = research_input.get("statistical_profile")
    if not isinstance(profile, dict):
        return research_input
    shown = {k: v for k, v in profile.items() if k not in PROFILE_HIDDEN_KEYS}
    return {**research_input, "statistical_profile": shown}


__all__ = [
    "FixtureRef",
    "Form",
    "Freshness",
    "HeadToHead",
    "InputError",
    "Position",
    "ScheduleEntry",
    "build_research_input",
    "fingerprint",
    "model_view",
]
