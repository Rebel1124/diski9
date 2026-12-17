"""The match in context, resolved on the server (CP9.6-D).

Set from the Match Lab ("Ask Lucy") or the workspace picker; never from model output. The
research state (A, B or C) decides which tools the registry offers.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from diski9.db.schema import fixtures, teams
from diski9.football_tools import research_context, resolve_fixture
from diski9.football_tools.resolve import _fixture_label, _upcoming_for, team_universe
from diski9.football_tools.store import FINAL_STATUSES, competition_names

STATE_WORDS = {
    "A": "Model estimate available",
    "B": "Market-implied starting point",
    "C": "No model estimate (words only)",
}


@dataclass(frozen=True)
class MatchContext:
    fixture_id: int
    home: str
    away: str
    competition: str
    kickoff: str
    home_id: int
    away_id: int
    competition_id: int
    season: int
    state: str | None  # A, B, C; None when research context is unavailable
    unavailable_reason: str | None = None

    @property
    def label(self) -> str:
        return f"{self.home} v {self.away}"

    @property
    def numbers_permitted(self) -> bool:
        return self.state in ("A", "B")

    def model_view(self) -> dict:
        """What the model is told about the match in context (trusted application data)."""
        out = {
            "match": self.label,
            "fixture_id": self.fixture_id,
            "competition": self.competition,
            "kickoff_utc": self.kickoff,
            "home_team": {"name": self.home, "team_id": self.home_id},
            "away_team": {"name": self.away, "team_id": self.away_id},
            "research_state": self.state or "unavailable",
        }
        if self.state is None:
            out["note"] = "Research context unavailable: facts only, no ratings."
        return out


class ContextError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def resolve_context(store, fixture_id) -> MatchContext:
    """The match in context for ``fixture_id`` (an integer chosen by the owner)."""
    try:
        fid = int(fixture_id)
    except (TypeError, ValueError):
        raise ContextError("invalid_fixture") from None
    if fid <= 0:  # K4 closure: 0 is the general conversation's reserved number, never a match
        raise ContextError("invalid_fixture")
    label = resolve_fixture(store, str(fid))
    if label.status != "ok":
        raise ContextError(label.reason or "fixture_not_found")
    with store.read() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fid)).first()
    if row is None:
        raise ContextError("fixture_not_found")
    rc = research_context(store, fid)
    state = rc.data.get("state") if rc.status == "ok" and rc.data else None
    d = label.data
    return MatchContext(
        fixture_id=fid,
        home=d["home_team"],
        away=d["away_team"],
        competition=d["competition"],
        kickoff=str(d["kickoff"]),
        home_id=row.home_team_id,
        away_id=row.away_team_id,
        competition_id=row.competition_id,
        season=row.season,
        state=state,
        unavailable_reason=None if state else (rc.reason or "research_context_unavailable"),
    )


def upcoming_fixtures(store) -> list[dict]:
    """Every upcoming research-visible fixture (the resolver's own universe, labels and
    chronological order), for the workspace's match picker: ``[{"fixture_id",
    "home_team", "away_team", ...}]``. The resolver's supported competitions and date
    window are the only bounds: CP9.7 Stage 4B removed an arbitrary 40-fixture cap that
    hid later matches in a busy week, whatever their research state."""
    now = store.now()
    with store.read() as conn:
        universe = team_universe(conn)
        names = {t.team_id: t.name for t in universe.values()}
        comps = competition_names(conn)
        rows = _upcoming_for(conn, [], now)
        return [_fixture_label(r, names, comps) for r in rows]


def stored_fixtures(store, fixture_ids) -> dict[int, dict]:
    """Team names for fixtures by id from the local football store, whatever their date
    or status (CP9.6 enhancement G: a match discussed earlier in the week keeps its name
    after kick-off). ``{fixture_id: {"home_team", "away_team", "played"}}``; ids not in
    the store are left out. Stored data only: no provider call."""
    ids = sorted({int(i) for i in fixture_ids if i is not None})
    if not ids:
        return {}
    with store.read() as conn:
        rows = conn.execute(select(fixtures).where(fixtures.c.id.in_(ids))).all()
        team_ids = {t for r in rows for t in (r.home_team_id, r.away_team_id)}
        q = select(teams.c.id, teams.c.name).where(teams.c.id.in_(team_ids))
        names = dict(conn.execute(q).all()) if team_ids else {}
    out = {}
    for r in rows:
        if r.home_team_id not in names or r.away_team_id not in names:
            continue
        f = _fixture_label(r, names, {})  # the resolver's own labelling
        out[int(r.id)] = {"home_team": f["home_team"], "away_team": f["away_team"],
                          "played": f["status"] in FINAL_STATUSES}  # fmt: skip
    return out


__all__ = [
    "STATE_WORDS",
    "ContextError",
    "MatchContext",
    "resolve_context",
    "stored_fixtures",
    "upcoming_fixtures",
]
