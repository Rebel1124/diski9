"""Read-only access to the stored football data (CP9.4-A).

The football store is the SQLite file named by ``DISKI9_DATABASE_URL``. Every tool
connection is opened through :class:`FootballStore`, which enforces read-only access
**in SQLite itself**: the file is opened with the URI parameter ``mode=ro`` and every
connection runs ``PRAGMA query_only = ON``. A write attempt fails with
"attempt to write a readonly database" whatever the calling code does. The store
never creates, migrates or repairs the file, and nothing here can start a provider
request, a refresh, an ingestion run or a scheduled job.

Also here: the research-visibility gate (``leagues.research_visible``, applied to
every fixture-bearing answer), the coverage statement and source-data freshness.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Connection, Engine, create_engine, event, func, or_, select
from sqlalchemy.pool import NullPool

from diski9.db.schema import competitions, fixtures, ingestion_runs, seasons, standings_snapshots
from diski9.leagues import COMPETITIONS, european_research_competitions, research_visible

# Fixture status groups. Copied from ``diski9.ingestion.classify`` (the football
# tools may not import the ingestion package, A-API); a test keeps them identical.
FINAL_STATUSES = frozenset({"FT", "AET", "PEN"})
UPCOMING_STATUSES = frozenset({"TBD", "NS"})
EXCLUDED_STATUS_REASONS = {
    "PST": "postponed",
    "CANC": "cancelled",
    "ABD": "abandoned",
    "AWD": "awarded",
    "WO": "walkover",
    "SUSP": "suspended",
    "INT": "interrupted",
}

# What the stored data never covers (machine-readable; D-A3). Missing fixtures can
# only make a team's real schedule busier than the stored one, never lighter.
NOT_INCLUDED = (
    "domestic_cups",
    "european_competitions",
    "international_matches",
    "friendlies",
    "other_competitions_not_ingested",
)
NOT_STORED = ("players", "squads", "injuries", "suspensions", "line_ups", "scorers", "shot_xg")


class StoreError(RuntimeError):
    """The football store cannot be opened read-only."""


def _sqlite_path(url: str) -> Path:
    if not url.startswith("sqlite:///") or url.startswith("sqlite:///:memory:"):
        raise StoreError("the football store must be a SQLite file")
    raw = url.removeprefix("sqlite:///").split("?", 1)[0]
    if raw.startswith("file:"):
        raise StoreError("give the football store as a plain sqlite:/// path")
    return Path(raw)


class FootballStore:
    """A read-only handle on the football store, shared by every tool."""

    def __init__(self, url: str | None = None, *, clock=None):
        if url is None:
            from diski9.config import get_settings

            url = get_settings().database_url
        path = _sqlite_path(url)
        if not path.is_file():
            raise StoreError("the football store file does not exist")
        self.path = path.resolve()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.engine: Engine = create_engine(
            f"sqlite:///file:{self.path}?mode=ro&uri=true", poolclass=NullPool
        )

        @event.listens_for(self.engine, "connect")
        def _read_only(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA query_only = ON")
            cur.close()

    def now(self) -> datetime:
        return self.clock()

    @contextmanager
    def read(self) -> Iterator[Connection]:
        """A read-only connection; anything left open is rolled back."""
        with self.engine.connect() as conn:
            try:
                yield conn
            finally:
                conn.rollback()

    def dispose(self) -> None:
        self.engine.dispose()


# ------------------------------------------------------------------ visibility
def candidate_competitions() -> tuple[int, ...]:
    """Competitions that can hold research-visible fixtures: the domestic leagues
    and the European competitions the owner has switched on (none today)."""
    return tuple(sorted({*COMPETITIONS, *european_research_competitions()}))


def visible(row) -> bool:
    """The research-visibility gate for one fixture row (``leagues.research_visible``)."""
    return research_visible(row.competition_id, row.round_name)


def visible_competition(competition_id: int) -> bool:
    return competition_id in candidate_competitions()


def competition_names(conn: Connection, ids: Iterable[int] | None = None) -> dict[int, str]:
    ids = tuple(ids) if ids is not None else candidate_competitions()
    rows = conn.execute(
        select(competitions.c.id, competitions.c.name).where(competitions.c.id.in_(ids))
    )
    return dict(rows.all())


# -------------------------------------------------------------------- coverage
def seasons_stored(conn: Connection, competition_ids: Iterable[int]) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for comp, year in conn.execute(
        select(seasons.c.competition_id, seasons.c.year)
        .where(seasons.c.competition_id.in_(tuple(competition_ids)))
        .order_by(seasons.c.competition_id, seasons.c.year)
    ):
        out.setdefault(comp, []).append(year)
    return out


def coverage_block(conn: Connection, competition_ids: Iterable[int] | None = None) -> dict:
    """Machine-readable coverage of an answer (D-A3, D-A4)."""
    ids = tuple(competition_ids) if competition_ids is not None else candidate_competitions()
    names = competition_names(conn, ids)
    stored = seasons_stored(conn, ids)
    return {
        "competitions": [
            {"competition": names[c], "seasons_stored": stored.get(c, [])}
            for c in sorted(names, key=lambda c: names[c])
        ],
        "not_included": list(NOT_INCLUDED),
        "not_stored": list(NOT_STORED),
        "complete_schedule": False,
        "absence_of_records_is_not_evidence": True,
        "historical_basis": "as_currently_recorded",
    }


def freshness_block(conn: Connection, competition_ids: Iterable[int]) -> dict:
    """Timestamps of the source data (never the time of the request)."""
    ids = tuple(competition_ids)
    f = fixtures
    latest = conn.execute(
        select(
            func.max(f.c.kickoff_utc).filter(f.c.is_final.is_(True)),
            func.max(f.c.result_recorded_at),
            func.max(f.c.updated_at),
        ).where(f.c.competition_id.in_(ids))
    ).one()
    ingested = conn.execute(
        select(func.max(ingestion_runs.c.finished_at)).where(
            ingestion_runs.c.job == "ingest_fixtures",
            ingestion_runs.c.status == "complete",
            or_(
                ingestion_runs.c.competition_id.in_(ids), ingestion_runs.c.competition_id.is_(None)
            ),
        )
    ).scalar()
    return {
        "latest_result_kickoff": latest[0],
        "latest_result_recorded_at": latest[1],
        "latest_fixture_update": latest[2],
        "latest_fixture_ingestion": ingested,
    }


def standings_retrieved_at(conn: Connection, competition_id: int, season: int, at=None):
    t = standings_snapshots
    q = select(func.max(t.c.retrieved_at)).where(
        t.c.competition_id == competition_id, t.c.season == season
    )
    if at is not None:
        q = q.where(t.c.retrieved_at <= at)
    return conn.execute(q).scalar()


def latest_standings(conn: Connection, competition_id: int, season: int, at=None) -> dict:
    """Latest official snapshot retrieved at or before ``at`` (team_id -> row).

    The same query as ``diski9.ingestion.reference.latest_standings`` (which the
    football tools may not import, A-API); a parity test keeps them identical."""
    when = standings_retrieved_at(conn, competition_id, season, at)
    if when is None:
        return {}
    t = standings_snapshots
    rows = conn.execute(
        select(t).where(
            t.c.competition_id == competition_id, t.c.season == season, t.c.retrieved_at == when
        )
    ).all()
    return {r.team_id: r._asdict() for r in rows}


def current_season(conn: Connection, competition_id: int) -> int | None:
    row = conn.execute(
        select(seasons.c.year)
        .where(seasons.c.competition_id == competition_id)
        .order_by(seasons.c.is_current.desc(), seasons.c.year.desc())
        .limit(1)
    ).first()
    return row[0] if row else None


__all__ = [
    "EXCLUDED_STATUS_REASONS",
    "FINAL_STATUSES",
    "NOT_INCLUDED",
    "NOT_STORED",
    "UPCOMING_STATUSES",
    "FootballStore",
    "StoreError",
    "candidate_competitions",
    "competition_names",
    "coverage_block",
    "current_season",
    "freshness_block",
    "latest_standings",
    "seasons_stored",
    "standings_retrieved_at",
    "visible",
    "visible_competition",
]
