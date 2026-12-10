"""Read-only football tools over the stored football data (Phase 9 CP9.4-A).

Personality-neutral (D-A2): Lucy and, later, Jenkins use the same tools, contracts
and deterministic calculations. Every tool is typed, bounded and read-only, returns
a :class:`~diski9.football_tools.envelope.ToolResult`, and reads only the football
store through :class:`~diski9.football_tools.store.FootballStore` (SQLite opened
read-only). No tool can issue an API-Football request, refresh a cache, run an
ingestion or a scheduled job (A-API): this package imports none of them, and the
only provider module on its import path is the pure market enum definitions
(``diski9.api_football.markets``, D-A1).

* :data:`CONVERSATIONAL_TOOLS` - for factual football questions.
* :func:`research_context` - the controlled internal service that prepares the
  market-free CP9.2 research input; not a conversational tool.
"""

from __future__ import annotations

from .envelope import STATUSES, ToolResult
from .facts import fixture_facts, head_to_head, standings, store_coverage, team_matches
from .ratings_tool import team_ratings
from .research_input import research_context
from .resolve import resolve_fixture, resolve_team
from .store import FootballStore, StoreError

CONVERSATIONAL_TOOLS = {
    "resolve_team": resolve_team,
    "resolve_fixture": resolve_fixture,
    "team_matches": team_matches,
    "head_to_head": head_to_head,
    "standings": standings,
    "fixture_facts": fixture_facts,
    "store_coverage": store_coverage,
    "team_ratings": team_ratings,
}

__all__ = [
    "CONVERSATIONAL_TOOLS",
    "STATUSES",
    "FootballStore",
    "StoreError",
    "ToolResult",
    "fixture_facts",
    "head_to_head",
    "research_context",
    "resolve_fixture",
    "resolve_team",
    "standings",
    "store_coverage",
    "team_matches",
    "team_ratings",
]
