"""The trusted tool registry (CP9.6-D; plan §5.3).

Built on the server for each turn from the match in context. The model sees only the
tools offered here, each with a strict JSON schema; it can never widen its permissions:

* match-scoped tools (ratings, fixture facts, standings, head-to-head) are pinned to the
  match in context - the model cannot point them at another fixture;
* the ratings tool follows the research state: State A numeric ``team_ratings``; State B
  the same with the statistical-context note (supplied by the ratings service itself);
  State C ``team_ratings_qualitative`` (words only), registered under the same name; no
  research context, no ratings tool at all;
* every tool is read-only and local (football store): no AI charge, no API-Football
  request, no write path.

Arguments are validated against the schema before a tool runs; anything unexpected is
refused, not coerced.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from diski9.football_tools import envelope as env
from diski9.football_tools import (
    fixture_facts,
    head_to_head,
    resolve_fixture,
    resolve_team,
    standings,
    store_coverage,
    team_matches,
)
from diski9.football_tools.ratings_discussion import conversation_view
from diski9.football_tools.ratings_tool import team_ratings, team_ratings_qualitative

from .context import MatchContext

# a short, human note per tool for the "checked ..." line under a reply
CHECKED = {
    "team_ratings": "team ratings",
    "fixture_facts": "fixture facts",
    "standings": "the league table",
    "head_to_head": "head-to-head",
    "team_matches": "recent matches",
    "resolve_fixture": "the fixture list",
    "resolve_team": "the team list",
    "store_coverage": "data coverage",
}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict
    run: Callable[[dict], dict]  # validated arguments -> model view (dict)

    def describe(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def _schema(props: dict) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(props),
        "properties": props,
    }


_INT = {"type": "integer"}
_STR = {"type": "string"}


def _validate(spec: ToolSpec, args) -> dict:
    """Strict check: an object with exactly the schema's keys and the declared types."""
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    props = spec.parameters["properties"]
    if set(args) != set(props):
        raise ValueError("unexpected or missing arguments")
    for k, sch in props.items():
        v, t = args[k], sch.get("type")
        types = t if isinstance(t, list) else [t]
        ok = any(
            (tt == "integer" and isinstance(v, int) and not isinstance(v, bool))
            or (tt == "string" and isinstance(v, str))
            or (tt == "null" and v is None)
            for tt in types
        )
        if not ok or ("enum" in sch and v not in sch["enum"]):
            raise ValueError(f"invalid value for {k}")
        if isinstance(v, int) and not isinstance(v, bool):
            lo, hi = sch.get("minimum"), sch.get("maximum")
            if (lo is not None and v < lo) or (hi is not None and v > hi):
                raise ValueError(f"{k} out of range")
        if isinstance(v, str) and len(v) > 120:
            raise ValueError(f"{k} too long")
    return args


def _view(result: env.ToolResult) -> dict:
    return result.model_view()


class Registry:
    """The tools of one turn. ``call(name, args)`` returns the model-facing result."""

    def __init__(self, specs: list[ToolSpec], context: MatchContext | None):
        self.specs = {s.name: s for s in specs}
        self.context = context

    def describe(self) -> list[dict]:
        return [s.describe() for s in self.specs.values()]

    @property
    def names(self) -> list[str]:
        return list(self.specs)

    def call(self, name: str, args) -> dict:
        spec = self.specs.get(name)
        if spec is None:  # the model asked for a tool it was not given
            return {
                "status": "refused",
                "reason": "tool_not_available",
                "message": "That tool is not available for this conversation.",
            }
        try:
            clean = _validate(spec, args)
        except ValueError as exc:
            return {"status": "refused", "reason": "invalid_arguments", "message": str(exc)}
        try:
            return spec.run(clean)
        except Exception:  # noqa: BLE001 - a tool failure never ends the conversation
            return {
                "status": "unavailable",
                "reason": "tool_error",
                "message": "The data could not be read just now.",
            }


def build_registry(store, context: MatchContext | None) -> Registry:
    """The tools the model may use for this turn, decided by the server."""
    ctx_id = context.fixture_id if context else None
    specs = [
        ToolSpec(
            "resolve_fixture",
            "Find one upcoming fixture from a natural reference such as 'Brookvale v "
            "Ashford' or 'this match'. Returns candidates when ambiguous.",
            _schema({"query": _STR}),
            lambda a: _view(resolve_fixture(store, a["query"], ctx_id)),
        ),
        ToolSpec(
            "resolve_team",
            "Find a team by name. Returns candidates when ambiguous.",
            _schema({"query": _STR}),
            lambda a: _view(resolve_team(store, a["query"])),
        ),
        ToolSpec(
            "team_matches",
            "A team's recent (previous) or upcoming (next) matches from the football store.",
            _schema(
                {
                    "team_id": _INT,
                    "direction": {"type": "string", "enum": ["previous", "next"]},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                }
            ),
            lambda a: _view(
                team_matches(store, a["team_id"], direction=a["direction"], limit=a["limit"])
            ),
        ),
        ToolSpec(
            "store_coverage",
            "Which competitions the football store covers and how fresh the data is.",
            _schema({}),
            lambda a: _view(store_coverage(store)),
        ),
    ]
    if context is not None:
        c = context
        specs += [
            ToolSpec(
                "fixture_facts",
                f"Kickoff, status, venue and both teams' recent schedules for {c.label} "
                "(the match in context).",
                _schema({}),
                lambda a: _view(fixture_facts(store, c.fixture_id)),
            ),
            ToolSpec(
                "head_to_head",
                f"Earlier meetings between {c.home} and {c.away}.",
                _schema({"limit": {"type": "integer", "minimum": 1, "maximum": 10}}),
                lambda a: _view(head_to_head(store, c.home_id, c.away_id, limit=a["limit"])),
            ),
            ToolSpec(
                "standings",
                f"The {c.competition} table (the competition of the match in context), "
                "optionally one team's row.",
                _schema({"team_id": {"type": ["integer", "null"]}}),
                lambda a: _view(
                    standings(store, c.competition_id, season=c.season, team_id=a["team_id"])
                ),
            ),
        ]
        if c.state in ("A", "B", "C"):
            fn = team_ratings if c.numbers_permitted else team_ratings_qualitative
            desc = (
                f"Power and Tempo ratings for {c.label}: the league picture, the matchup and "
                "recent movements."
                + ("" if c.numbers_permitted else " Words only for this match (no numbers).")
            )
            specs.append(
                ToolSpec(
                    "team_ratings",
                    desc,
                    _schema({}),
                    lambda a, fn=fn: conversation_view(fn(store, fixture_id=c.fixture_id)),
                )
            )
    return Registry(specs, context)


__all__ = ["CHECKED", "Registry", "ToolSpec", "build_registry"]
