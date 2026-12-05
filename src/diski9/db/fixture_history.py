"""Recorded fixture history (Phase 8 Option 1B, register P8-OPT1B).

Read side of the append-only ``fixture_versions`` table (migration 0005; rows are
written by database triggers with every fixture insert and content change).

Semantics, kept everywhere these values are used:

* ``recorded_at`` is when **Diski 9 stored** the details. It is not when the real-world
  change happened, was announced, or reached bookmakers or the market.
* The **matchup identity** is the ordered pair of teams within a competition-season:
  ``(competition_id, season, home_team_id, away_team_id)``. A reversal of home and
  away, a different team, or a reassignment to another competition or season is a
  different matchup. Kick-off, venue, status and wording changes are not.
* History is never invented. A fixture that changed before the table existed has
  details recorded only from its last change (``migration_changed``); what held
  before that is unverifiable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Connection, func, select

from .schema import fixture_versions, fixtures

CHANGE_ORIGINS = ("change", "migration_changed")
# versions whose details held since the fixture was first stored (nothing earlier exists)
COMPLETE_ORIGINS = ("insert", "migration_unchanged")

Identity = tuple[int, int, int, int]  # competition, season, home team, away team


@dataclass(frozen=True)
class Version:
    id: int
    recorded_at: datetime
    origin: str
    identity: Identity
    kickoff_utc: datetime
    venue_id: int | None
    venue_name: str | None
    status_short: str


@dataclass(frozen=True)
class FixtureHistory:
    fixture_id: int
    current: Identity
    first_seen_at: datetime
    updated_at: datetime
    versions: tuple[Version, ...]  # ordered by (recorded_at, id)

    # ------------------------------------------------------------ identity
    def identity_since(self) -> datetime | None:
        """From when the *current* matchup identity is verified by the stored history:
        ``None`` when it has held for the fixture's whole stored life; otherwise the
        start of the latest unbroken run of versions with the current identity (an
        earlier, different identity - even one equal to the current - or an unrecorded
        past is never bridged)."""
        if not self.versions:  # rows written without the recording triggers
            return None if self.updated_at <= self.first_seen_at else self.updated_at
        run: list[Version] = []
        for v in reversed(self.versions):
            if v.identity != self.current:
                break
            run.append(v)
        if not run:  # the current row's identity was never recorded
            return max(self.updated_at, self.versions[-1].recorded_at)
        oldest = run[-1]
        if len(run) == len(self.versions) and oldest.origin in COMPLETE_ORIGINS:
            return None
        return oldest.recorded_at

    def identity_cause(self) -> str | None:
        """Why the identity history starts late: ``identity_changed`` (a different
        matchup was recorded earlier) or ``history_unrecorded`` (the fixture changed
        before versions were recorded). ``None`` when verified throughout."""
        if self.identity_since() is None:
            return None
        if any(v.identity != self.current for v in self.versions):
            return "identity_changed"
        return "history_unrecorded"

    def identity_tag(self) -> str | None:
        """Matchup identity for market-fit input identities when the history does not
        start at the fixture's first sighting (``None`` otherwise, so existing Your View
        stamps are unchanged). Numerical equality alone never links two matchups."""
        since = self.identity_since()
        if since is None:
            return None
        comp, season, home, away = self.current
        return f"{comp}:{season}:{home}:{away}@{since.isoformat()}"

    # ------------------------------------------------------------ changes
    def last_change_at(self, as_of: datetime) -> datetime | None:
        """The most recent recorded fixture change at or before ``as_of`` (any content:
        kick-off, venue, status, teams, wording), or None. No look-ahead."""
        if not self.versions:
            if self.first_seen_at < self.updated_at <= as_of:
                return self.updated_at
            return None
        times = [v.recorded_at for v in self.versions
                 if v.origin in CHANGE_ORIGINS and v.recorded_at <= as_of]  # fmt: skip
        return max(times) if times else None

    def version_at(self, t: datetime) -> Version | None:
        """The details stored at ``t`` (the latest version recorded at or before it)."""
        found = None
        for v in self.versions:
            if v.recorded_at <= t:
                found = v
        return found

    def changed_fields(self, t: datetime, now: datetime) -> tuple[str, ...] | None:
        """Which of kick-off and venue differ between the details stored at ``t`` and at
        ``now``; None when the history cannot establish it."""
        then, current = self.version_at(t), self.version_at(now)
        if then is None or current is None:
            return None
        out = []
        if then.kickoff_utc != current.kickoff_utc:
            out.append("kickoff")
        if (then.venue_id, then.venue_name) != (current.venue_id, current.venue_name):
            out.append("venue")
        return tuple(out)


def load(conn: Connection, fixture_id: int) -> FixtureHistory:
    fx = conn.execute(
        select(
            fixtures.c.competition_id,
            fixtures.c.season,
            fixtures.c.home_team_id,
            fixtures.c.away_team_id,
            fixtures.c.first_seen_at,
            fixtures.c.updated_at,
        ).where(fixtures.c.id == fixture_id)
    ).one()
    rows = conn.execute(
        select(fixture_versions)
        .where(fixture_versions.c.fixture_id == fixture_id)
        .order_by(fixture_versions.c.recorded_at, fixture_versions.c.id)
    ).all()
    return FixtureHistory(
        fixture_id,
        (fx.competition_id, fx.season, fx.home_team_id, fx.away_team_id),
        fx.first_seen_at,
        fx.updated_at,
        tuple(
            Version(
                r.id,
                r.recorded_at,
                r.origin,
                (r.competition_id, r.season, r.home_team_id, r.away_team_id),
                r.kickoff_utc,
                r.venue_id,
                r.venue_name,
                r.status_short,
            )
            for r in rows
        ),
    )


def last_change_at(conn: Connection, fixture_id: int, as_of: datetime) -> datetime | None:
    """:meth:`FixtureHistory.last_change_at` in one indexed query (consensus hot path)."""
    n, latest = conn.execute(
        select(
            func.count(),
            func.max(fixture_versions.c.recorded_at).filter(
                fixture_versions.c.origin.in_(CHANGE_ORIGINS),
                fixture_versions.c.recorded_at <= as_of,
            ),
        ).where(fixture_versions.c.fixture_id == fixture_id)
    ).one()
    if n:
        if isinstance(latest, str):  # an aggregate may come back as stored text
            latest = datetime.fromisoformat(latest)
        return latest
    fx = conn.execute(
        select(fixtures.c.first_seen_at, fixtures.c.updated_at).where(fixtures.c.id == fixture_id)
    ).one()
    return fx.updated_at if fx.first_seen_at < fx.updated_at <= as_of else None


def observed_before_change(
    oldest_observation: datetime | None, changed_at: datetime | None
) -> bool:
    """True when a consensus includes an observation made at or before the fixture's last
    recorded change (an observation at the same instant counts as before it)."""
    return (
        changed_at is not None
        and oldest_observation is not None
        and (oldest_observation <= changed_at)
    )


__all__ = [
    "CHANGE_ORIGINS",
    "FixtureHistory",
    "Version",
    "last_change_at",
    "load",
    "observed_before_change",
]
