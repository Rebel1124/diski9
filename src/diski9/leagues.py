"""Supported competitions. Extend this registry to add leagues."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CompetitionConfig:
    id: int
    name: str
    tier: int
    parent_id: int | None = None  # top-flight competition this division feeds
    odds_enabled: bool = False  # collect pre-match odds (Phase 5A: all eight leagues on)
    # Seasons that `setup` backfills; None = BACKFILL_SEASONS. Engine 3.0 needs the
    # previous season (league-average prior) and the current season.
    backfill_seasons: tuple[int, ...] | None = None
    screener: bool = True  # domestic league shown in the Screener with Goal Model 1.0


COMPETITIONS: dict[int, CompetitionConfig] = {
    39: CompetitionConfig(39, "English Premier League", tier=1, odds_enabled=True),
    40: CompetitionConfig(40, "English Championship", tier=2, parent_id=39, odds_enabled=True),
    288: CompetitionConfig(288, "South African Premiership", tier=1, odds_enabled=True),
    289: CompetitionConfig(
        289, "South African 1st Division", tier=2, parent_id=288, odds_enabled=True
    ),
    # Engine 3.0: independently validated with frozen Goal Model 1.0 parameters
    # (docs/goal_model_crossleague_validation.md).
    140: CompetitionConfig(
        140, "Spanish La Liga", tier=1, backfill_seasons=(2025, 2026), odds_enabled=True
    ),
    61: CompetitionConfig(
        61, "French Ligue 1", tier=1, backfill_seasons=(2025, 2026), odds_enabled=True
    ),
    78: CompetitionConfig(
        78, "German Bundesliga", tier=1, backfill_seasons=(2025, 2026), odds_enabled=True
    ),
    135: CompetitionConfig(
        135, "Italian Serie A", tier=1, backfill_seasons=(2025, 2026), odds_enabled=True
    ),
}

# The approved odds monitoring trial (Milestone 3) keeps its original scope, whatever
# leagues collect odds: `monitor-odds` defaults to these competitions.
ODDS_TRIAL_COMPETITIONS = (39, 288)

CURRENT_SEASON = 2026
HISTORICAL_SEASONS = (2023, 2024, 2025)
BACKFILL_SEASONS = (*HISTORICAL_SEASONS, CURRENT_SEASON)


def seasons_for(competition_id: int) -> tuple[int, ...]:
    cfg = COMPETITIONS.get(competition_id)
    return cfg.backfill_seasons if cfg and cfg.backfill_seasons else BACKFILL_SEASONS


def odds_competitions() -> list[int]:
    """Leagues whose pre-match odds are collected (Phase 5A: all eight)."""
    return [c.id for c in COMPETITIONS.values() if c.odds_enabled]


def screener_competitions() -> list[int]:
    """All supported domestic leagues (Engine 3.0 Screener and Goal Model 1.0)."""
    return [c.id for c in COMPETITIONS.values() if c.screener]


# ---------------------------------------------------------------- European research
# Phase 8 CP2B.2 (P8-EURO): the Champions League and Europa League are research only.
# They are deliberately **outside** ``COMPETITIONS``: every competitive path (Weekly
# Challenge pools, editions, publication, the weekend refresh sweeps, setup) reads
# only the domestic registry, so a European fixture can never reach it, whatever its
# odds. No independent Goal Model is ever computed for them (``goal_model``).
@dataclass(frozen=True)
class EuropeanCompetition:
    id: int
    name: str
    short: str  # the label in the fixture list and the Screener (UCL / UEL)
    # The owner's acceptance switch (P8-EURO-VIS): a competition is shown for research
    # only when True, so ingested or cached data alone never makes it visible. Turned
    # on per competition, by a reviewed commit, after the provider validation.
    research_enabled: bool = False


# Both accepted for research by the owner after the CP4B validation (P8-CP4C-ENABLE,
# 5 Dec 2026; evidence P8-CP4B-EARLY). Research only: never in any Weekly Challenge pool,
# main stage only, no independent model.
EUROPEAN_COMPETITIONS: dict[int, EuropeanCompetition] = {
    2: EuropeanCompetition(2, "UEFA Champions League", "UCL", research_enabled=True),
    3: EuropeanCompetition(3, "UEFA Europa League", "UEL", research_enabled=True),
}

# Main stage only (P8-EURO, owner 29 Nov 2026): the provider's exact stage names. The
# qualifying rounds, the August "Play-offs" and any unknown name are excluded.
EUROPEAN_MAIN_STAGES = frozenset(
    {*(f"League Stage - {n}" for n in range(1, 9)), "Round of 32", "Round of 16",
     "Quarter-finals", "Semi-finals", "Final"}
)  # fmt: skip
EUROPEAN_FINAL = "Final"  # played at a pre-selected neutral venue


def european_main_stage(round_name: str | None) -> bool:
    """True only for an allowlisted main-stage name (exact match; unknown refused)."""
    return round_name in EUROPEAN_MAIN_STAGES


def european_research_competitions() -> list[int]:
    """European competitions the owner has accepted for research (may be empty)."""
    return [c.id for c in EUROPEAN_COMPETITIONS.values() if c.research_enabled]


def research_visible(competition_id: int, round_name: str | None) -> bool:
    """Whether a fixture may appear in the research list and the Match Lab: every
    supported domestic league, or an accepted European competition's main stage."""
    if competition_id in COMPETITIONS:
        return COMPETITIONS[competition_id].screener
    cfg = EUROPEAN_COMPETITIONS.get(competition_id)
    return bool(cfg and cfg.research_enabled and european_main_stage(round_name))


def european_final(competition_id: int, round_name: str | None) -> bool:
    """A European competition's final (neutral venue)."""
    return competition_id in EUROPEAN_COMPETITIONS and round_name == EUROPEAN_FINAL
