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

from diski9 import matchup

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
        return _tag(self.current, since)

    def marker(self) -> str | None:
        """The readable matchup marker of the current period for Your View context
        stamps (``diski9.matchup``); None when the identity held throughout."""
        return matchup.marker(self.identity_tag())

    def periods(self) -> list[dict]:
        """The recorded matchup periods in order: consecutive versions with the same
        identity. ``complete``: the first period, when its details held from the
        fixture's first sighting (its views carry no marker). Each period's marker is
        the one its views were stamped with, so a saved marker names its period."""
        out: list[dict] = []
        for v in self.versions:
            if out and tuple(out[-1]["identity"]) == v.identity:
                continue
            complete = not out and v.origin in COMPLETE_ORIGINS
            out.append({
                "identity": list(v.identity),
                "start": v.recorded_at.isoformat(),
                "complete": complete,
                "marker": None if complete else matchup.marker(_tag(v.identity, v.recorded_at)),
            })  # fmt: skip
        return out

    def context(self) -> dict:
        """What the Match Lab needs to judge and explain saved-view compatibility."""
        return {
            "marker": self.marker(),
            "recorded": True,
            "identity": list(self.current),
            "periods": self.periods(),
            "cause": self.identity_cause(),
        }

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


def _tag(identity: Identity, since: datetime) -> str:
    return matchup.identity_tag(identity, since)


def payload_identity(payload: dict) -> Identity | None:
    """The matchup a cached Screener payload was computed for (it records competition,
    season and both team ids), or None when the payload does not record it."""
    try:
        f, t = payload["fixture"], payload["teams"]
        return (int(f["competition_id"]), int(f["season"]),
                int(t["home"]["team_id"]), int(t["away"]["team_id"]))  # fmt: skip
    except (KeyError, TypeError, ValueError):
        return None


def payload_current(payload: dict, hist: FixtureHistory, verified_at: datetime | None) -> bool:
    """Whether a cached Screener payload belongs to the fixture's **current matchup
    period** (CP9.5-D cached-forecast verification, register P9-CP95D-CACHE).

    Matching the current team ids is necessary but not sufficient: after a return to an
    earlier pairing (or a competition or season reassignment and back) a payload computed
    in the earlier period records the same identity. The payload must also have been
    computed or re-verified by a cache refresh at or after the start of the current
    period (``verified_at >= identity_since``). A refresh recomputes from the current
    fixture row and only re-verifies a row whose full content hash is unchanged, so such
    a row is the current period's own result, not a numerical coincidence. A refresh in
    the same instant as the recorded change follows it (store, then refresh). When the
    identity has held throughout (``identity_since`` is None) the identity check alone
    applies, exactly as before."""
    mine = payload_identity(payload)
    if mine is None:
        return hist.identity_since() is None  # unchanged rule for unrecorded payloads
    if mine != hist.current:
        return False
    since = hist.identity_since()
    return since is None or (verified_at is not None and verified_at >= since)


def current_identities(conn: Connection, fixture_ids) -> dict[int, Identity]:
    """The current matchup identity of each fixture (one query)."""
    ids = list(fixture_ids)
    if not ids:
        return {}
    rows = conn.execute(
        select(fixtures.c.id, fixtures.c.competition_id, fixtures.c.season,
               fixtures.c.home_team_id, fixtures.c.away_team_id)
        .where(fixtures.c.id.in_(ids))
    ).all()  # fmt: skip
    return {r.id: (r.competition_id, r.season, r.home_team_id, r.away_team_id) for r in rows}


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
    "current_identities",
    "last_change_at",
    "load",
    "observed_before_change",
    "payload_current",
    "payload_identity",
]
