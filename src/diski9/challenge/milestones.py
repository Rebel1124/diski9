"""Championship Milestones (Phase 8 CP5): personal targets within one championship.

A participant's milestone is derived from their authoritative published championship
points; nothing is stored. Milestones award nothing: no points, credits, prizes or
competitive advantage, and they are not a measure of profitability or skill. Thresholds
are inclusive and apply to the cumulative points of one championship, so progress starts
again with every new championship. Below the first threshold the participant carries the
definition's *starting title* (Armchair Analyst): a default display title, not a milestone
or achievement.

**Versioning.** A definition (numerals, thresholds and names together) applies to the
championships whose immutable ``app.championships.start_date`` is on or after its
``effective_from``; the latest applicable definition wins. Version 1 takes effect from
``date.min`` and therefore covers every championship. A later version is appended with a
later date and applies prospectively, so historical recognition is never rewritten, and a
corrected standing is re-evaluated with its own championship's definition.

Record: ``docs/architecture/phase8_implementation.md`` §15.74; design
``docs/architecture/phase8_cp5_design.md``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Milestone:
    numeral: str  # "I", "II", "III"
    points: int  # inclusive threshold
    name: str


@dataclass(frozen=True)
class Definition:
    version: str
    effective_from: date  # applies to championships starting on or after this date
    milestones: tuple[Milestone, ...]  # ascending thresholds
    starting_title: str  # shown below the first threshold; a title, not a milestone

    @property
    def top(self) -> int:
        """The highest threshold: the end of the progress track."""
        return self.milestones[-1].points


#: owner decision, 1 Dec 2026 (P8-CP5-MS, final: 150 / 300 / 500); append new versions,
#: never edit old ones
DEFINITIONS: tuple[Definition, ...] = (
    Definition("milestones-v1", date.min, (
        Milestone("I", 150, "Terrace Thinker"),
        Milestone("II", 300, "Stadium Strategist"),
        Milestone("III", 500, "Touchline Tactician"),
    ), "Armchair Analyst"),
)  # fmt: skip


@dataclass(frozen=True)
class Progress:
    definition: Definition
    points: int  # the championship points, unaltered
    reached: Milestone | None  # the highest milestone reached
    next: Milestone | None  # the next milestone, or None when all are reached
    remaining: int | None  # points still needed for ``next``

    @property
    def title(self) -> str:
        """The display title: the highest milestone reached, or the starting title."""
        return self.reached.name if self.reached is not None else self.definition.starting_title

    @property
    def all_reached(self) -> bool:
        return self.next is None

    @property
    def track_points(self) -> int:
        """Points for the progress track: visually capped at the top threshold."""
        return min(self.points, self.definition.top)

    def is_reached(self, m: Milestone) -> bool:
        return self.points >= m.points


def _check(definitions: Sequence[Definition]) -> None:
    if not definitions:
        raise ValueError("No milestone definitions")
    dates = [d.effective_from for d in definitions]
    if dates != sorted(dates) or len(set(dates)) != len(dates):
        raise ValueError("Milestone definitions must have strictly increasing effective dates")
    for d in definitions:
        pts = [m.points for m in d.milestones]
        if not pts or pts != sorted(pts) or len(set(pts)) != len(pts) or pts[0] <= 0:
            raise ValueError(f"{d.version}: thresholds must be positive and strictly increasing")
        if not d.starting_title.strip():
            raise ValueError(f"{d.version}: a starting title is required")


_check(DEFINITIONS)


def definition_for(start_date: date, definitions: Sequence[Definition] = DEFINITIONS) -> Definition:
    """The latest definition effective on or before the championship's start date."""
    _check(definitions)
    applicable = [d for d in definitions if d.effective_from <= start_date]
    if not applicable:
        raise ValueError(f"No milestone definition applies to a championship starting {start_date}")
    return applicable[-1]


def progress(points: int, start_date: date,
             definitions: Sequence[Definition] = DEFINITIONS) -> Progress:  # fmt: skip
    """Milestone progress for ``points`` in a championship starting on ``start_date``."""
    if isinstance(points, bool) or not isinstance(points, int) or points < 0:
        raise ValueError("points must be a non-negative integer")
    d = definition_for(start_date, definitions)
    reached = [m for m in d.milestones if points >= m.points]
    nxt = next((m for m in d.milestones if points < m.points), None)
    return Progress(d, points, reached[-1] if reached else None, nxt,
                    nxt.points - points if nxt else None)  # fmt: skip


__all__ = ["DEFINITIONS", "Definition", "Milestone", "Progress", "definition_for", "progress"]
