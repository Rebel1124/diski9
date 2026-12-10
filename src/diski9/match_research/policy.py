"""Research policy: source credibility, freshness and adjustment governance (CP9.2).

Plain, frozen tables with defaults (no configuration framework). ``POLICY_VERSION``
is a short hash of the tables, so every validated proposal records which policy it
was judged under.

These are governance rules agreed with the owner (CP9.2 decisions D5 to D8), not
empirically calibrated football-impact estimates. They gate what evidence may
support a number; they never suggest a number.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import timedelta
from decimal import Decimal

from .framework import CATEGORY_KEYS, CONTEXT_KEY

# ---------------------------------------------------------------- source credibility
# Tier 1: official clubs, leagues, federations and direct statements. Tier 2:
# established sports journalists and reputable publications. Tier 3: recognised
# football statistics and information providers. Tier 4: unverified social media, fan
# sites and rumours. Credibility is judged for the specific claim (CLAIM_TIER).
PUBLISHER_TYPES = (
    "official",
    "specialist_authority",
    "journalist_publication",
    "statistics_provider",
    "unverified_social_fan",
    "unknown",
)
DEFAULT_TIER = {
    "official": 1,
    "specialist_authority": 3,  # authoritative only for its own field (CLAIM_TIER)
    "journalist_publication": 2,
    "statistics_provider": 3,
    "unverified_social_fan": 4,
    "unknown": 4,
}
CLAIM_TYPES = (
    "availability",
    "fitness_schedule",
    "managerial",
    "tactical",
    "conditions",
    "weather",
    "motivation",
    "results_standings_h2h",
    "other",
)
# Claim-relative authority: (publisher type, claim type) -> effective tier.
CLAIM_TIER = {
    ("statistics_provider", "results_standings_h2h"): 1,
    ("statistics_provider", "fitness_schedule"): 2,  # fixture lists and rest days
    ("specialist_authority", "weather"): 1,  # e.g. a national weather service
    ("specialist_authority", "conditions"): 1,  # e.g. a venue operator
}
# Domains pinned to Tier 4 whatever the claimed publisher type (forums, rumour mills).
TIER4_DOMAINS = ("reddit.com",)


def default_tier(publisher_type: str, claim_type: str) -> int:
    return CLAIM_TIER.get((publisher_type, claim_type), DEFAULT_TIER[publisher_type])


# -------------------------------------------------------------------- freshness (D7)
# Preferred windows before the research time. Guidelines, not expiry rules: evidence
# outside its window may still support an adjustment when its continuing
# applicability is stated (``applicability_note``); otherwise it is stale.
FRESHNESS: dict[str, timedelta | None] = {
    "squad": timedelta(hours=72),
    "fitness": timedelta(days=14),
    "tactics": timedelta(days=30),
    "conditions": timedelta(days=7),
    CONTEXT_KEY: None,  # latest results and standings; no window
}
WEATHER_FRESHNESS = timedelta(hours=72)
# Fitness & Scheduling looks both ways (owner instruction, 3 Dec 2026): the preceding
# 14 days (FRESHNESS["fitness"]) and the upcoming 14 days after kickoff. A scheduled
# fixture further ahead cannot support an adjustment to this match.
SCHEDULE_LOOKAHEAD = timedelta(days=14)
# A weather forecast must concern the match day: its event date within this of kickoff.
WEATHER_KICKOFF_TOLERANCE = timedelta(days=1)

# ------------------------------------------------------------- governance bands (D8)
# Absolute adjustment (per effect, and per event and team in total) -> band. The
# category limits (Match Context 1.00, others 2.00) always apply first; the bands
# never relax them.
BANDS = (
    ("small", Decimal("0.25")),
    ("moderate", Decimal("0.50")),
    ("substantial", Decimal("1.00")),
    ("exceptional", Decimal("2.00")),
)
BAND_ORDER = tuple(b for b, _ in BANDS)
CONFIDENCE = ("low", "medium", "high")

# Aggregate plausibility flags (owner review only; never block). They reuse the band
# edges above rather than adding new numbers.
AGGREGATE_SUBSTANTIAL = Decimal("0.50")
AGGREGATE_EXCEPTIONAL = Decimal("1.00")
OFFSETTING_TOTAL = Decimal("1.00")
OFFSETTING_NET = Decimal("0.25")

# Text limits: summaries in our own words, never copied article text.
MAX_CLAIM = 400
MAX_RATIONALE = 1000
MAX_NOTE = 600
MAX_SUMMARY = 2000

# Mechanisms allowed per category (keeps attribution honest).
MECHANISMS = {
    CONTEXT_KEY: ("form_trend", "standings_context", "head_to_head"),
    "squad": ("availability_quality", "lineup_change"),
    "fitness": ("fatigue_rotation", "schedule_travel"),
    "tactics": ("managerial_change", "tactical_setup", "style_matchup"),
    "conditions": ("weather_pitch", "venue", "motivation"),
}
assert set(MECHANISMS) == {CONTEXT_KEY, *CATEGORY_KEYS}

ZERO_REASONS = (
    "insufficient_evidence",
    "already_reflected",
    "immaterial",
    "too_uncertain",
    "conflicting_evidence",
    "not_applicable",
    # State B (market-implied baseline): the market has priced the information
    # appropriately, or how far it has priced it cannot reasonably be established
    "market_priced_appropriately",
    "market_incorporation_uncertain",
)

# State B relative adjustments (owner clarification, 3 Dec 2026): each non-zero State B
# effect is a correction to the market's existing assessment, stating whether the
# market under- or overcompensated for the information. "appropriate" and "uncertain"
# assessments mean a zero adjustment (use the matching zero reason instead of an effect).
MARKET_ASSESSMENTS = ("undercompensated", "overcompensated", "appropriate", "uncertain")


def band(magnitude: Decimal) -> str | None:
    """The governance band of an absolute adjustment (None for zero)."""
    if magnitude == 0:
        return None
    for name, upper in BANDS:
        if magnitude <= upper:
            return name
    return "beyond_limits"


def at_least(level: str, minimum: str) -> bool:
    return CONFIDENCE.index(level) >= CONFIDENCE.index(minimum)


# State B evidence timing against the market observation window (CP9.4-A,
# P9-CP94A-WINDOW). "before" and "within" (endpoints inclusive) and undated evidence
# support at most Small; part of the policy version so validation behaviour is
# identifiable from a run's sealed policy_version.
TIMING_CLASSES = ("before", "within", "after", "unknown")
SMALL_CAPPED_TIMING_B = ("before", "within", "unknown")


CP95B_RULES = {
    "grounding": "consulted-only support; annotation-only context; ungrounded excluded; "
    "unavailable or no_searches metadata fails closed",
    "timing": "publication after observed response receipt implausible; model retrieved_at "
    "diagnostic only when observed timing exists",
    "exposure": "M0-M6 matrix v1",
    "revisions": "no revival of excluded evidence; grounded runs reuse original evidence",
}


CP95D_RULES = {
    "identity": "research.stamp/2: verified matchup period, marker in the stamp method field, "
    "stamp fixture equals the research fixture",
    "historical_b": "historical State B uses its original observation window; identical "
    "timing classes and caps; not a current market",
    # exposure matrix v2: M5/M6 also cover bookmaker-reaction, "market has not caught
    # up", predicted price movement and betting-opportunity claims (exposure.py)
    "exposure": "M0-M6 matrix v2",
}


# ------------------------------------------------- structured findings (CP9.5-F1)
# Owner-approved F0 design (P9-CP95F-F0, section 20): descriptive research findings
# (player profiles, matchups, weather, coverage, insights) sealed inside the research
# output. Descriptive only: never a calculation input or an adjustment category. These
# tables change validation behaviour, so they are part of the policy identity. The
# mandatory-findings rule is fixed here by trusted code, never by research output.
FINDINGS_SCHEMA_V1 = "match_research.structured_findings/1"
# P9-C2A-WEATHER (owner, 10 Dec 2026): weather is an optional, materiality-driven
# consideration. New research uses /2, which has no structured weather section and no
# weather coverage item; /1 records keep their original contract (replay, review).
FINDINGS_SCHEMA = "match_research.structured_findings/2"
FINDINGS_SCHEMAS = (FINDINGS_SCHEMA_V1, FINDINGS_SCHEMA)
FINDINGS_REQUIRED = True

COVERAGE_STATUSES = (
    "investigated_material",
    "investigated_nothing_material",
    "already_reflected",  # States A and B only
    "insufficient_evidence",
    "not_applicable",
    "not_investigated",
)
COVERAGE_STATUSES_C = tuple(s for s in COVERAGE_STATUSES if s != "already_reflected")

# (factor, category, scope): "team" factors are recorded per side, "fixture" factors once.
# COVERAGE_FACTORS_V1 is the /1 contract; /2 drops the mandatory weather item (material
# weather is recorded under venue_pitch, in Match Conditions & Motivation).
COVERAGE_FACTORS_V1 = (
    ("availability", "squad", "team"),
    ("expected_lineup", "squad", "team"),
    ("key_players", "squad", "team"),
    ("fitness_schedule", "fitness", "team"),
    ("managerial_tactical", "tactics", "team"),
    ("matchups", "tactics", "fixture"),
    ("weather", "conditions", "fixture"),
    ("venue_pitch", "conditions", "fixture"),
    ("motivation", "conditions", "team"),
    ("form_standings_h2h", "context", "team"),
)
COVERAGE_FACTORS = tuple(f for f in COVERAGE_FACTORS_V1 if f[0] != "weather")

FINDINGS_CAPS = {
    "players_per_team": 6,
    "matchups": 6,
    "stats_per_profile": 8,
    "insights": 8,
    "stats_per_insight": 4,
    "weather_measurements": 8,
    "strengths": 5,
}

STAT_UNITS = (
    "count", "minutes", "per_90", "percent", "ratio", "points", "position",
    "degrees_celsius", "km_per_hour", "metres_per_second", "miles_per_hour", "millimetres",
    "hectopascals", "other_unit",
)  # fmt: skip

# metric -> (family, units, (low, high), integer). Ranges are plausibility bounds, not
# expectations. "player" metrics may appear in player profiles and team insights.
_COUNT = ("count",)
STAT_METRICS = {
    "appearances": ("football", _COUNT, (0, 2000), True),
    "starts": ("football", _COUNT, (0, 2000), True),
    "minutes": ("football", ("minutes",), (0, 200000), True),
    "goals": ("football", ("count", "per_90"), (0, 2000), False),
    "assists": ("football", ("count", "per_90"), (0, 2000), False),
    "clean_sheets": ("football", _COUNT, (0, 2000), True),
    "yellow_cards": ("football", _COUNT, (0, 2000), True),
    "red_cards": ("football", _COUNT, (0, 500), True),
    "shots": ("football", ("count", "per_90"), (0, 20000), False),
    "shots_on_target": ("football", ("count", "per_90"), (0, 20000), False),
    "provider_xg": ("football", ("count", "per_90"), (0, 2000), False),
    "provider_xa": ("football", ("count", "per_90"), (0, 2000), False),
    "goals_conceded": ("football", ("count", "per_90"), (0, 5000), False),
    "league_position": ("football", ("position",), (1, 40), True),
    "points": ("football", ("points",), (0, 400), True),
    "wins": ("football", _COUNT, (0, 2000), True),
    "draws": ("football", _COUNT, (0, 2000), True),
    "losses": ("football", _COUNT, (0, 2000), True),
    "pass_completion": ("football", ("percent",), (0, 100), False),
    "temperature": ("weather", ("degrees_celsius",), (-40, 55), False),
    "feels_like_temperature": ("weather", ("degrees_celsius",), (-50, 60), False),
    "wind_speed": (
        "weather",
        ("km_per_hour", "metres_per_second", "miles_per_hour"),
        (0, 200),
        False,
    ),
    "wind_gust": (
        "weather",
        ("km_per_hour", "metres_per_second", "miles_per_hour"),
        (0, 250),
        False,
    ),
    "humidity": ("weather", ("percent",), (0, 100), False),
    "precipitation_probability": ("weather", ("percent",), (0, 100), False),
    "precipitation_amount": ("weather", ("millimetres",), (0, 500), False),
    "pressure": ("weather", ("hectopascals",), (850, 1100), False),
    "other": ("other", STAT_UNITS, (-1000000, 1000000), False),
}
STAT_PER_90_MAX = 20  # plausibility bound for any per-90 rate
# P9-C2A-R8-UNITS: a source-faithful other_unit label that names a listed unit is read as that
# unit for validation only (the measurement and its label are kept exactly as reported)
STAT_UNIT_LABEL_ALIASES = {
    "miles_per_hour": ("mph", "miles per hour", "mi/h", "miles/hour"),
}
STAT_PERIOD_KINDS = (
    "season", "competition_season", "last_n_matches", "last_n_days", "career",
    "date_range", "forecast_at_kickoff", "forecast_window",
)  # fmt: skip
WEATHER_PERIOD_KINDS = ("forecast_at_kickoff", "forecast_window")
STAT_SCOPES = ("player", "team", "fixture")
STAT_DERIVATIONS = ("reported", "derived")
STAT_OPERATIONS = ("sum", "difference", "ratio", "per_90", "percentage")
STAT_PRECISION = ("exact", "approximate", "forecast")
STAT_MAX_DECIMALS = 3

FORECAST_TARGET_KINDS = ("kickoff_hour", "match_window", "daily", "regional_daily")
FORECAST_SCOPES = ("venue_specific", "nearby_location", "city", "regional")
PLAYER_POSITIONS = ("goalkeeper", "defender", "midfielder", "forward", "unknown")
PROFILE_KINDS = ("established", "emerging", "noteworthy")
PLAYER_AVAILABILITY = ("available", "doubtful", "unavailable", "suspended", "unknown")
IMPORTANCE = ("high", "medium", "low", "unclear")
MATCHUP_KINDS = ("individual", "unit", "tactical")
INSIGHT_BASES = ("evidence", "inference")

CP95F_RULES = {
    "schema": FINDINGS_SCHEMA,
    "required": FINDINGS_REQUIRED,
    "statuses": COVERAGE_STATUSES,
    "factors": COVERAGE_FACTORS,
    "caps": FINDINGS_CAPS,
    "metrics": {k: [f, list(u), list(r), i] for k, (f, u, r, i) in STAT_METRICS.items()},
    "per_90_max": STAT_PER_90_MAX,
    "periods": STAT_PERIOD_KINDS,
    "decimals": STAT_MAX_DECIMALS,
    "alignment": "only investigated_material supports an effect; affects declares the "
    "analytical sides (default own side, fixture both); effect evidence overlaps the "
    "supporting entry; all relevant factors not investigated require 0.00 "
    "insufficient_evidence",
    "derived": "recomputed from reported operands in the same container; otherwise rejected",
    "exposure": "structured findings text scanned with the M0-M6 matrix",
    "revisions": "revisions omit or repeat the original structured findings unchanged; "
    "departures from the original coverage are flagged, never rejected",
}


# CP9.5-C2a R7 contract refinement (P9-C2A-R7-CONTRACT; owner-approved after the R7
# review). Applies to runs with application-observed provider timing; legacy and test
# runs without it keep the earlier rules unchanged.
C2A_R7_RULES = {
    "weather_timing": "forecast issue time is source information: unknown is allowed; a "
    "time after the research time keeps the forecast from supporting a material weather "
    "finding or any adjustment (flagged otherwise); weather retrieved_at is a model-reported "
    "diagnostic (may be null; outside the observed request window or before the issue time "
    "is flagged, never rejected)",
    "weather_cap": "weather evidence is capped at Small when the forecast issue time is unknown",
    "comparative_coverage": "a team coverage entry may also cite correctly attributed "
    "opponent evidence (comparative assessment, informational flag) provided at least one "
    "cited usable item concerns its own side",
    "wind_units": "wind in km/h, m/s or mph; other_unit labelled mph is read as miles_per_hour",
    "partial_incorporation": "partially_reflected needs a basis naming the captured and the "
    "incremental aspects; capped at Small; only the incremental aspect supports an effect; "
    "no date-contradiction flag",
}


# P9-C2A-WEATHER (owner-approved, 10 Dec 2026, after R11): weather is optional and
# materiality-driven. Evidence, materiality, magnitude, double-counting, freshness and
# forecast-timing safeguards are unchanged whenever weather evidence is used.
C2A_WEATHER_RULES = {
    "schema": FINDINGS_SCHEMA,
    "readable": list(FINDINGS_SCHEMAS),
    "weather": "no mandatory weather research, structured weather section, weather "
    "coverage item or forecast measurements; material weather is ordinary evidence "
    "(claim_type weather) in Match Conditions & Motivation, covered under venue_pitch",
    "statistics": "weather metrics and forecast periods are not statistics in /2",
    "timing": "/2: a weather item's issue time is its sources' published_at; unknown caps "
    "it at Small; after the research time it never supports an adjustment",
    "legacy": "/1 records keep the /1 weather contract unchanged",
    # P9-C2A-STATS: recovery removes (and discloses) a profile or insight statistic that
    # fails a statistic check; a market or model quantity stays critical
    "statistics_recovery": "invalid descriptive statistic removed and disclosed; "
    "stat_prohibited_quantity stays critical",
}


# CP9.5-C3-C (design c3a §7.6): Power & Tempo re-express the State A baseline's own
# inputs, so no rating level, score, rank, matchup figure or movement may be the stated
# basis of an adjustment (double counting, Q5). Deterministic vocabulary check on the
# fields that justify an adjustment; anything subtler stays a live Q5 gate.
RATINGS_BASIS_PATTERN = (  # the profile's own vocabulary only, not football prose
    r"\b(?:power|tempo)\s+(?:score|rating|rank|ranking)s?\b"
    r"|\bmodel-derived\s+power\b|\bpower\s+ratio\b|\btempo\s+multiplier\b"
    r"|\b(?:combined|matchup|team)\s+tempo\s+effect\b|\brating\s+ranks?\b"
    r"|\bleague-relative\s+scores?\b|\bstatistical_profile\b"
    r"|\bfixture_total_vs_league\b|\bdominance_venue\b|\bstrength_total_multiplier\b"
)
_RATINGS_BASIS_RE = re.compile(RATINGS_BASIS_PATTERN, re.IGNORECASE)
C3_RATINGS_RULES = {
    "profile": "match_research.input/2 statistical_profile, State A original research only",
    "ratings_as_adjustment_basis": "rejected: a rating, score, rank, matchup figure or "
    "movement named as the magnitude basis or incremental justification of an adjustment",
    "pattern": RATINGS_BASIS_PATTERN,
}


def cites_ratings(*texts: str | None) -> bool:
    """True when any text names Power & Tempo quantities (``C3_RATINGS_RULES``)."""
    return any(t and _RATINGS_BASIS_RE.search(t) for t in texts)


def _version() -> str:
    blob = json.dumps(
        {
            "tiers": DEFAULT_TIER,
            "claim_tier": sorted([list(k) + [v] for k, v in CLAIM_TIER.items()]),
            "tier4": TIER4_DOMAINS,
            "fresh": {k: v and v.total_seconds() for k, v in FRESHNESS.items()},
            "weather": WEATHER_FRESHNESS.total_seconds(),
            "lookahead": SCHEDULE_LOOKAHEAD.total_seconds(),
            "timing_b": [TIMING_CLASSES, SMALL_CAPPED_TIMING_B],
            "bands": [[b, str(u)] for b, u in BANDS],
            "aggregate": [
                str(x)
                for x in (
                    AGGREGATE_SUBSTANTIAL,
                    AGGREGATE_EXCEPTIONAL,
                    OFFSETTING_TOTAL,
                    OFFSETTING_NET,
                )
            ],
            "mechanisms": MECHANISMS,
            # CP9.5-B (D-5-4, D-5-5, D-5-6): grounding, observed timing and graded
            # market exposure rules change validation behaviour, so they are part of
            # the policy identity
            "cp95b": CP95B_RULES,
            # CP9.5-D: identity contract, historical State B and unsupported market
            # claims change validation behaviour
            "cp95d": CP95D_RULES,
            # CP9.5-F1: mandatory structured findings, coverage and statistics rules
            "cp95f": CP95F_RULES,
            # CP9.5-C2a R7 refinement: weather timing, comparative coverage and partial
            # incorporation change validation behaviour
            "c2a_r7": C2A_R7_RULES,
            "unit_aliases": STAT_UNIT_LABEL_ALIASES,
            # P9-C2A-WEATHER: optional weather and the /2 findings contract
            "c2a_weather": C2A_WEATHER_RULES,
            # CP9.5-C3-C: ratings are never an adjustment basis
            "c3_ratings": C3_RATINGS_RULES,
        },
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


POLICY_VERSION = _version()
