"""Complete synthetic research outputs under the CP9.5-F1 structured findings contract.

Clearly fictional (the CP9.5-C1 synthetic fixture, ``.example`` URLs). One output per
analytical case - State A, fresh State B, historical State B and State C - with
both-team player profiles and descriptive statistics (one derived per-90 figure),
an evidence-backed and an inferred matchup, an optional weather evidence item, every
coverage item and discussion insights. Current research uses findings /2 (P9-C2A-WEATHER:
no structured weather section, no weather coverage item); ``complete_output_v1`` keeps the
/1 form (a fully specified kickoff-specific weather investigation) for compatibility tests.
The State A and B outputs include a cross-team mechanism: an away defender's suspension supporting a
home increase, declared through ``affects``. Used by the F1 tests, the effective-prompt
document and the output-size estimate; never sent to a provider.
"""

from __future__ import annotations

import copy
from datetime import timedelta

from . import builders as b

STATS_HOME = "https://statszone.example/teams/harbour-city/players"
STATS_AWAY = "https://statszone.example/teams/ridgeway-rovers/players"
AWAY_CLUB = "https://ridgewayrovers.example/news/team-news"
WEATHER = "https://weather.example/forecast/harbour-stadium"
LOCAL_KICKOFF = "2026-12-12T17:00:00+02:00"  # 15:00 UTC, synthetic venue time zone
TIMEZONE = "Africa/Johannesburg"


def _evidence(state: str) -> list[dict]:
    numeric = state in ("A", "B")
    stats_src = lambda url: b.source(url, "StatsZone (fictional)", "statistics_provider")  # noqa: E731
    ev = [
        b.evidence("e1", "Harbour City's first-choice striker is ruled out with a hamstring "
                   "injury, club update.", event_key="home:injury:striker",
                   sources=[b.source(published_at=b.ago(1))]),
        b.evidence("e2", "Harbour City expected line-up otherwise unchanged; not yet "
                   "confirmed.", event_key="home:lineup", baseline_incorporation="uncertain",
                   incorporation_basis="expected line-up; confirmation pending",
                   impact_confidence="low"),
        b.evidence("e3", "Ridgeway Rovers' first-choice centre-back is suspended after a "
                   "red card, club statement.", team="away", event_key="away:suspension:cb",
                   sources=[b.source(AWAY_CLUB, "Ridgeway Rovers FC", "official",
                                     published_at=b.ago(1))]),
        b.evidence("f1", "Harbour City have won four of their last five league matches.",
                   claim_type="results_standings_h2h", categories=["context"],
                   event_key="home:form", baseline_incorporation="reflected",
                   incorporation_basis="recent results are in the baseline's data",
                   impact_confidence="low"),
        b.evidence("s1", "Harbour City player statistics for the 2026/27 Synthetic League "
                   "season.", claim_type="other", categories=["squad"],
                   event_key="player:home:statistics", evidence_class="credible_report",
                   sources=[stats_src(STATS_HOME)], credibility_tier=3,
                   baseline_incorporation="reflected",
                   incorporation_basis="season output is in the results",
                   impact_confidence="low"),
        b.evidence("s2", "Ridgeway Rovers player and set-piece statistics for the 2026/27 "
                   "Synthetic League season.", team="away", claim_type="other",
                   categories=["squad", "tactics"], event_key="player:away:statistics",
                   evidence_class="credible_report", sources=[stats_src(STATS_AWAY)],
                   credibility_tier=3, baseline_incorporation="reflected",
                   incorporation_basis="season output is in the results",
                   impact_confidence="low"),
        b.evidence("w1", "Venue forecast for kickoff: 24C, dry (10% chance of rain), wind "
                   "18 km/h, humidity 60%; issued this morning.", team="both",
                   claim_type="weather", categories=["conditions"],
                   event_key="weather:matchday",
                   sources=[b.source(WEATHER, "National Weather Service (fictional)",
                                     "specialist_authority", published_at=b.ago(6))],
                   event_date=b.KICKOFF.date().isoformat(),
                   relevance_note="Harbour Stadium, 17:00 local kickoff; hourly forecast",
                   baseline_incorporation="not_reflected", impact_confidence="low"),
    ]  # fmt: skip
    if not numeric:
        for e in ev:
            e["baseline_incorporation"] = "uncertain"
            e["incorporation_basis"] = "no numerical baseline (State C)"
    return ev


def _stat(id, metric, value, unit, period, evidence, *, scope="player", label=None,
          derivation="reported", operation=None, derived_from=(), precision="exact",
          as_of="2026-12-10", unit_label=None) -> dict:  # fmt: skip
    return {"id": id, "metric": metric, "label": label, "value": value, "unit": unit,
            "unit_label": unit_label, "period": period, "scope": scope, "as_of": as_of,
            "evidence_ids": list(evidence), "derivation": derivation, "operation": operation,
            "derived_from": list(derived_from), "precision": precision}  # fmt: skip


def season(competition: str | None = "Synthetic League") -> dict:
    kind = "competition_season" if competition else "season"
    return {"kind": kind, "season": "2026/27", "competition": competition, "n": None,
            "start": None, "end": None}  # fmt: skip


def last_n(n: int) -> dict:
    return {"kind": "last_n_matches", "season": None, "competition": None, "n": n,
            "start": None, "end": None}  # fmt: skip


def forecast() -> dict:
    return {"kind": "forecast_at_kickoff", "season": None, "competition": None, "n": None,
            "start": None, "end": None}  # fmt: skip


def _players() -> list[dict]:
    return [
        {"id": "P1", "team": "home", "name": "Striker H (fictional)", "position": "forward",
         "role_note": "lone striker, first presser", "profile_kind": "established",
         "availability": "unavailable",
         "summary": "Leading scorer; ruled out with a hamstring injury.",
         "strengths": ["penalty-box movement", "aerial threat"], "tactical_importance": "high",
         "importance_note": "main focal point of a direct attack",
         "stats": [
             _stat("P1.s1", "goals", "9", "count", season(), ["s1"]),
             _stat("P1.s2", "minutes", "1260", "minutes", season(), ["s1"]),
             _stat("P1.s3", "goals", "0.643", "per_90", season(), ["s1"],
                   derivation="derived", operation="per_90", derived_from=["P1.s1", "P1.s2"]),
         ],
         "evidence_ids": ["e1", "s1"], "related_categories": ["squad"], "uncertainty": None},
        {"id": "P2", "team": "home", "name": "Playmaker H (fictional)",
         "position": "midfielder", "role_note": "creative eight", "profile_kind": "established",
         "availability": "available", "summary": "Main chance creator.",
         "strengths": ["through balls", "set-piece delivery"], "tactical_importance": "high",
         "importance_note": None,
         "stats": [_stat("P2.s1", "assists", "6", "count", season(), ["s1"])],
         "evidence_ids": ["s1"], "related_categories": ["squad", "tactics"],
         "uncertainty": None},
        {"id": "P3", "team": "away", "name": "Winger A (fictional)", "position": "forward",
         "role_note": "left winger who cuts inside", "profile_kind": "emerging",
         "availability": "available",
         "summary": "Twenty-year-old with four assists in his last six starts.",
         "strengths": ["one-v-one dribbling"], "tactical_importance": "medium",
         "importance_note": None,
         "stats": [_stat("P3.s1", "assists", "4", "count", last_n(6), ["s2"])],
         "evidence_ids": ["s2"], "related_categories": ["tactics"], "uncertainty": None},
        {"id": "P4", "team": "away", "name": "Centre-back A (fictional)",
         "position": "defender", "role_note": "organiser of a high line",
         "profile_kind": "noteworthy", "availability": "suspended",
         "summary": "First-choice centre-back, suspended after a red card.",
         "strengths": ["aerial duels", "recovery pace"], "tactical_importance": "high",
         "importance_note": "replacement has two league starts this season",
         "stats": [_stat("P4.s1", "appearances", "15", "count", season(), ["s2"])],
         "evidence_ids": ["e3", "s2"], "related_categories": ["squad"], "uncertainty": None},
    ]  # fmt: skip


def _matchups() -> list[dict]:
    return [
        {"id": "M1", "kind": "individual", "home_element": "Home right-back",
         "away_element": "Winger A (P3)",
         "insight": "The home right-back faces a direct winger in form; a watch point, not "
         "an adjustment.", "significance": "medium", "evidence_ids": ["s2"],
         "inference": False, "premises": [], "related_categories": ["tactics"],
         "uncertainty": None},
        {"id": "M2", "kind": "tactical", "home_element": "Home attack without its striker",
         "away_element": "Away back line without its organiser",
         "insight": "Both absences weaken the aerial game at each end; set pieces may matter "
         "more.", "significance": "medium", "evidence_ids": [], "inference": True,
         "premises": ["P1", "P4"], "related_categories": ["tactics"],
         "uncertainty": "depends on the replacements chosen"},
    ]  # fmt: skip


def _weather() -> dict:
    start = (b.KICKOFF - timedelta(minutes=30)).isoformat()
    end = (b.KICKOFF + timedelta(minutes=90)).isoformat()
    return {
        "status": "investigated_nothing_material", "venue": "Harbour Stadium (fictional)",
        "kickoff_local": LOCAL_KICKOFF, "timezone": TIMEZONE,
        "forecast_issued_at": b.ago(6), "retrieved_at": b.ago(1),
        "forecast_target": {"kind": "kickoff_hour", "start": start, "end": end},
        "forecast_scope": "venue_specific",
        "reported_conditions": "Warm and dry with a light breeze.",
        "measurements": [
            _stat("W.s1", "temperature", "24", "degrees_celsius", forecast(), ["w1"],
                  scope="fixture", precision="forecast", as_of="2026-12-11"),
            _stat("W.s2", "precipitation_probability", "10", "percent", forecast(), ["w1"],
                  scope="fixture", precision="forecast", as_of="2026-12-11"),
            _stat("W.s3", "wind_speed", "18", "km_per_hour", forecast(), ["w1"],
                  scope="fixture", precision="forecast", as_of="2026-12-11"),
            _stat("W.s4", "humidity", "60", "percent", forecast(), ["w1"],
                  scope="fixture", precision="forecast", as_of="2026-12-11"),
        ],
        "forecast_uncertainty": "one day out; light showers possible but unlikely",
        "football_implications": "Ordinary conditions for this venue: no material mechanism "
        "expected for either side.",
        "evidence_ids": ["w1"], "note": None,
    }  # fmt: skip


def _coverage(state: str, v1: bool = False) -> list[dict]:
    numeric = state in ("A", "B")
    c = b.coverage_entry
    form = (
        c("form_standings_h2h", "home", "already_reflected", ["f1"])
        if numeric
        else c("form_standings_h2h", "home", "investigated_material", ["f1"])
    )
    return [
        c("availability", "home", "investigated_material", ["e1"]),
        # cross-team mechanism: the away suspension concerns the home side's scoring
        c("availability", "away", "investigated_material", ["e3"], affects=["home"]),
        c("expected_lineup", "home", "investigated_nothing_material", ["e2"]),
        c("expected_lineup", "away", "insufficient_evidence",
          note="no away line-up reporting found yet"),
        c("key_players", "home", "investigated_material", ["s1", "e1"]),
        c("key_players", "away", "investigated_material", ["s2", "e3"]),
        c("fitness_schedule", "home", "investigated_nothing_material"),
        c("fitness_schedule", "away", "not_investigated",
          note="search budget used on availability"),
        c("managerial_tactical", "home", "investigated_nothing_material"),
        c("managerial_tactical", "away", "investigated_nothing_material"),
        c("matchups", "fixture", "investigated_material", ["s2"]),
        *([c("weather", "fixture", "investigated_nothing_material", ["w1"])] if v1 else []),
        c("venue_pitch", "fixture", "investigated_nothing_material"),
        c("motivation", "home", "investigated_nothing_material"),
        c("motivation", "away", "investigated_nothing_material"),
        form,
        c("form_standings_h2h", "away", "investigated_nothing_material"),
    ]  # fmt: skip


def _insights() -> list[dict]:
    return [
        {"id": "I1", "topic": "set pieces",
         "insight": "Ridgeway Rovers have conceded five league goals from corners.",
         "basis": "evidence", "evidence_ids": ["s2"], "premises": [],
         "stats": [_stat("I1.s1", "other", "5", "count", season(), ["s2"], scope="team",
                         label="goals conceded from corners")],
         "related_categories": ["tactics"]},
        {"id": "I2", "topic": "aerial duels",
         "insight": "With both aerial specialists missing, second balls may decide more "
         "than first contacts.", "basis": "inference", "evidence_ids": [],
         "premises": ["P1", "P4", "I1"], "stats": [], "related_categories": ["tactics"]},
    ]  # fmt: skip


def structured_findings(state: str) -> dict:
    """Current findings (/2): no structured weather section (P9-C2A-WEATHER)."""
    return {"schema": "match_research.structured_findings/2", "players": _players(),
            "matchups": _matchups(), "coverage": _coverage(state),
            "insights": _insights()}  # fmt: skip


def structured_findings_v1(state: str) -> dict:
    """The /1 form, as sealed before P9-C2A-WEATHER (compatibility tests)."""
    return {"schema": "match_research.structured_findings/1", "players": _players(),
            "matchups": _matchups(), "weather": _weather(),
            "coverage": _coverage(state, v1=True), "insights": _insights()}  # fmt: skip


def _categories(state: str) -> list[dict]:
    if state == "C":
        dirs = {"squad": ("down", "unclear"), "context": ("up", "none")}
        return [
            b.category(k, None, None, direction_home=dirs.get(k, ("none", "none"))[0],
                       direction_away=dirs.get(k, ("none", "none"))[1],
                       rationale=f"{k}: qualitative assessment of the cited evidence.")
            for k in ("context", "squad", "fitness", "tactics", "conditions")
        ]  # fmt: skip
    b_kw = ({"market_assessment": "undercompensated",
             "market_rationale": "The market-implied baseline may undercompensate a late "
             "confirmed absence."} if state == "B" else {})  # fmt: skip
    zr = "market_priced_appropriately" if state == "B" else "immaterial"
    squad = b.category(
        "squad", -0.05, 0.0,
        effects=[b.effect("home", -0.15, "availability_quality", ["e1"], **b_kw),
                 b.effect("home", 0.10, "availability_quality", ["e3"], **b_kw)],
        zero_reason_away=zr, direction_home="down",
        rationale="Home striker out (e1); the away centre-back's suspension (e3) helps the "
        "home attack. Away squad: nothing material for Ridgeway Rovers' own scoring.",
    )  # fmt: skip
    context = b.category("context", 0.0, 0.0, zero_reason_home="already_reflected",
                         zero_reason_away=zr,
                         rationale="Home form already reflected; away nothing material.",
                         )  # fmt: skip
    fitness = b.category("fitness", 0.0, 0.0, zero_reason_home=zr,
                         zero_reason_away="insufficient_evidence",
                         rationale="Home: nothing material. Away: not investigated.")  # fmt: skip
    tactics = b.category("tactics", 0.0, 0.0, zero_reason_home=zr, zero_reason_away=zr,
                         rationale="Matchups are discussion material; no adjustment.",
                         )  # fmt: skip
    conditions = b.category("conditions", 0.0, 0.0, zero_reason_home=zr, zero_reason_away=zr,
                            rationale="Ordinary forecast conditions for the venue (w1).",
                            )  # fmt: skip
    return [context, squad, fitness, tactics, conditions]


def complete_output(state: str, *, v1: bool = False) -> dict:
    """A complete synthetic research output for State A, B or C (findings /2, or the /1
    form with ``v1``)."""
    return b.proposal(
        state, _categories(state), _evidence(state),
        structured_findings=structured_findings_v1(state) if v1 else structured_findings(state),
        summary="Synthetic structured research: both teams' availability, key players, "
        "matchups and coverage recorded.",
        uncertainty="Line-ups expected, not confirmed. Not investigated: away fitness and "
        "schedule (search budget).",
    )  # fmt: skip


CASES = {
    "A": (b.baseline_a, "proposal_accepted"),
    "B_fresh": (b.baseline_b_fresh_current, "proposal_accepted"),
    "B_historical": (b.baseline_b_historical, "proposal_accepted"),
    "C": (b.baseline_c, "qualitative_accepted"),
}


def case(name: str, *, v1: bool = False):
    """(raw output, context, expected outcome kind) for one named case (findings /2, or
    the /1 form with ``v1``)."""
    make, kind = CASES[name]
    baseline = make()
    return copy.deepcopy(complete_output(baseline.state, v1=v1)), b.context(baseline), kind


__all__ = ["CASES", "case", "complete_output", "structured_findings", "structured_findings_v1"]
