"""Team and fixture resolution (CP9.4-A, D-A5; ported from the spike, P9-CLAR-1).

Read-only. Only teams and fixtures inside the research-visible universe can be
resolved, so a hidden competition is never reachable through this path.

* **Teams.** Exact (normalised) names, unique team codes and a small curated alias
  list resolve directly (status ``ok``). Anything fuzzy, or matching more than one
  team, is ``ambiguous`` with candidates: the assistant must confirm. The first
  candidate is never selected silently.
* **Fixtures.** A fixture id, a contextual reference ("this match") with the
  fixture under discussion, or one or two team references. One team with several
  upcoming fixtures, or a fuzzy team, is ``ambiguous``.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import Connection, or_, select

from diski9.db.schema import fixtures, teams

from . import envelope as env
from .store import FINAL_STATUSES, FootballStore, candidate_competitions, competition_names, visible

FUZZY_MIN = 0.82  # SequenceMatcher ratio for a fuzzy candidate
FIXTURE_WINDOW = timedelta(days=60)  # upcoming fixtures considered by fixture resolution
MAX_CANDIDATES = 5
_STOP = {"fc", "afc", "cf", "sc", "ac", "the", "club", "de"}
_SPLIT = re.compile(r"\s+(?:v|vs|versus|against|and|-|x)\s+|\s+v\.\s+", re.I)
# CP9.7 Stage 4C (R-4C-5): club suffixes people add to a stored short name
# ("Coventry City" for a stored "Coventry", "Hull City" for "Hull")
_SUFFIXES = {"city", "town", "united", "utd", "athletic", "rovers", "albion", "county",
             "wanderers", "hotspur", "rangers", "wednesday", "orient"}  # fmt: skip
_DEICTIC = re.compile(r"^(?:this|that|the)\s+(?:match|game|fixture|one)$|^(?:it|this|that)$", re.I)

# Curated aliases (D-A5): familiar names and abbreviations -> the provider's stored
# team name, normalised. An alias whose target is not in the store is ignored.
ALIASES = {
    "man utd": "manchester united",
    "man united": "manchester united",
    "man u": "manchester united",
    "man city": "manchester city",
    "spurs": "tottenham",
    "wolves": "wolves",
    "forest": "nottingham forest",
    "villa": "aston villa",
    "palace": "crystal palace",
    "toon": "newcastle",
    "hammers": "west ham",
    "saints": "southampton",
    "gunners": "arsenal",
    "chiefs": "kaizer chiefs",
    "amakhosi": "kaizer chiefs",
    "pirates": "orlando pirates",
    "bucs": "orlando pirates",
    "sundowns": "mamelodi sundowns",
    "downs": "mamelodi sundowns",
    "masandawana": "mamelodi sundowns",
    "psg": "paris saint germain",
    "bayern": "bayern munchen",
    "bayern munich": "bayern munchen",
    "bvb": "borussia dortmund",
    "dortmund": "borussia dortmund",
    "leverkusen": "bayer leverkusen",
    "barca": "barcelona",
    "atleti": "atletico madrid",
    "juve": "juventus",
}


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9& ]+", " ", text).replace("&", " ")
    return " ".join(text.split())


def _core(text: str) -> str:
    words = [w for w in normalise(text).split() if w not in _STOP]
    return " ".join(words) or normalise(text)


@dataclass(frozen=True)
class Team:
    team_id: int
    name: str
    code: str | None


def team_universe(conn: Connection) -> dict[int, Team]:
    """Teams with at least one research-visible stored fixture."""
    f = fixtures
    rows = conn.execute(
        select(f.c.competition_id, f.c.round_name, f.c.home_team_id, f.c.away_team_id).where(
            f.c.competition_id.in_(candidate_competitions())
        )
    ).all()
    ids = {tid for r in rows if visible(r) for tid in (r.home_team_id, r.away_team_id)}
    if not ids:
        return {}
    return {
        r.id: Team(r.id, r.name, r.code)
        for r in conn.execute(
            select(teams.c.id, teams.c.name, teams.c.code).where(teams.c.id.in_(ids))
        )
    }


def _team_view(t: Team) -> dict:
    return {"team_id": t.team_id, "team": t.name}


def match_team(query: str, universe: dict[int, Team]) -> tuple[str, list[Team], str | None]:
    """(kind, candidates, how): kind is ``exact`` (one), ``fuzzy``, ``ambiguous`` or
    ``none``."""
    q = (query or "").strip()
    if q.isdigit() and int(q) in universe:
        return "exact", [universe[int(q)]], "id"
    nq, cq = normalise(q), _core(q)
    if not nq:
        return "none", [], None
    exact = [t for t in universe.values() if normalise(t.name) == nq or _core(t.name) == cq]
    if len(exact) == 1:
        return "exact", exact, "name"
    if len(exact) > 1:
        return "ambiguous", exact, "name"
    codes = [t for t in universe.values() if t.code and t.code.lower() == nq]
    if len(codes) == 1:
        return "exact", codes, "code"
    target = ALIASES.get(nq)
    if target:
        hits = [t for t in universe.values() if normalise(t.name) == target]
        if len(hits) == 1:
            return "exact", hits, "alias"
    # a stored short name plus a familiar club suffix ("Coventry City" -> "Coventry"):
    # exact only when exactly one team's whole name is the query without suffixes
    words = set(cq.split())
    if words & _SUFFIXES:
        bare = [t for t in universe.values()
                if (tw := set(_core(t.name).split())) and tw < words
                and not (words - tw) - _SUFFIXES]  # fmt: skip
        if len(bare) == 1:
            return "exact", bare, "suffix"
    # whole-word containment ("Manchester" -> both Manchester clubs) and fuzzy spelling
    contain = [t for t in universe.values() if words and words <= set(_core(t.name).split())]
    if len(contain) > 1:
        return "ambiguous", contain, "partial"
    scored = sorted(
        ((difflib.SequenceMatcher(None, cq, _core(t.name)).ratio(), t) for t in universe.values()),
        key=lambda x: (-x[0], x[1].name),
    )
    fuzzy = [t for score, t in scored if score >= FUZZY_MIN]
    if contain and contain[0] not in fuzzy:
        fuzzy = [contain[0], *fuzzy]
    if len(fuzzy) == 1:
        return "fuzzy", fuzzy, "fuzzy"
    if fuzzy:
        return "ambiguous", fuzzy, "fuzzy"
    return "none", [], None


def resolve_team(store: FootballStore, query: str) -> env.ToolResult:
    with store.read() as conn:
        universe = team_universe(conn)
    kind, cands, how = match_team(query, universe)
    prov = {"universe_size": len(universe), "match": how}
    if kind == "exact":
        return env.ok({"match": how, **_team_view(cands[0])}, provenance=prov)
    if kind in ("fuzzy", "ambiguous"):
        return env.fail(
            env.AMBIGUOUS,
            "confirmation_required" if kind == "fuzzy" else "several_teams_match",
            "Confirm which team is meant before using it.",
            data={
                "query": query[:80],
                "candidates": [_team_view(t) for t in cands[:MAX_CANDIDATES]],
            },
            provenance=prov,
        )
    return env.fail(
        env.NOT_FOUND,
        "team_not_found",
        "No team in the stored research competitions matches that name.",
        data={"query": query[:80]},
        provenance=prov,
    )


# -------------------------------------------------------------------- fixtures
def _fixture_label(row, names: dict[int, str], comps: dict[int, str]) -> dict:
    return {
        "fixture_id": row.id,
        "home_team": names.get(row.home_team_id, str(row.home_team_id)),
        "away_team": names.get(row.away_team_id, str(row.away_team_id)),
        "competition": comps.get(row.competition_id, str(row.competition_id)),
        "kickoff": row.kickoff_utc,
        "status": row.status_short,
    }


def _upcoming_for(conn, team_ids: list[int], now) -> list:
    f = fixtures
    q = (
        select(f)
        .where(
            f.c.competition_id.in_(candidate_competitions()),
            f.c.kickoff_utc > now,
            f.c.kickoff_utc <= now + FIXTURE_WINDOW,
            f.c.status_short.not_in(FINAL_STATUSES),
        )
        .order_by(f.c.kickoff_utc, f.c.id)
    )
    for tid in team_ids:
        q = q.where(or_(f.c.home_team_id == tid, f.c.away_team_id == tid))
    return [r for r in conn.execute(q).all() if visible(r)]


def resolve_fixture(
    store: FootballStore, query: str, context_fixture_id: int | None = None
) -> env.ToolResult:
    """Resolve a natural reference to ONE upcoming research-visible fixture."""
    q = (query or "").strip()
    now = store.now()
    with store.read() as conn:
        universe = team_universe(conn)
        names = {t.team_id: t.name for t in universe.values()}
        comps = competition_names(conn)

        def by_id(fid: int):
            row = conn.execute(select(fixtures).where(fixtures.c.id == fid)).first()
            return row if row is not None and visible(row) else None

        if _DEICTIC.match(q):
            row = by_id(int(context_fixture_id)) if context_fixture_id else None
            if row is None:
                return env.fail(
                    env.NOT_FOUND,
                    "no_fixture_in_context",
                    "No fixture is under discussion; ask which match is meant.",
                )
            return env.ok({"match": "context", **_fixture_label(row, names, comps)})
        if q.isdigit():
            row = by_id(int(q))
            if row is None:
                return env.fail(
                    env.NOT_FOUND, "fixture_not_found", "No research-visible fixture has that id."
                )
            return env.ok({"match": "id", **_fixture_label(row, names, comps)})

        parts = [p for p in _SPLIT.split(q) if p.strip()][:2]
        matched, confirm = [], False
        for part in parts:
            kind, cands, _ = match_team(part, universe)
            if kind == "none":
                return env.fail(
                    env.NOT_FOUND,
                    "team_not_found",
                    "No team in the stored research competitions matches that name.",
                    data={"query": part[:80]},
                )
            if kind == "ambiguous":
                return env.fail(
                    env.AMBIGUOUS,
                    "several_teams_match",
                    "Confirm which team is meant before choosing a fixture.",
                    data={
                        "query": part[:80],
                        "candidates": [_team_view(t) for t in cands[:MAX_CANDIDATES]],
                    },
                )
            confirm |= kind == "fuzzy"
            matched.append(cands[0].team_id)
        rows = _upcoming_for(conn, matched, now)
        labels = [_fixture_label(r, names, comps) for r in rows[:MAX_CANDIDATES]]
    if not rows:
        return env.fail(
            env.NOT_FOUND,
            "no_upcoming_fixture",
            "No upcoming research-visible fixture in the stored data matches.",
            data={"teams": [names[t] for t in matched]},
            notes=("Only stored fixtures in the next 60 days are searched.",),
        )
    if len(rows) > 1 or confirm:
        return env.fail(
            env.AMBIGUOUS,
            "confirmation_required" if len(rows) == 1 else "several_fixtures_match",
            "Confirm which fixture is meant before continuing.",
            data={"query": q[:80], "candidates": labels},
        )
    return env.ok({"match": "teams", **labels[0]})


__all__ = [
    "ALIASES",
    "FUZZY_MIN",
    "Team",
    "match_team",
    "normalise",
    "resolve_fixture",
    "resolve_team",
    "team_universe",
]
