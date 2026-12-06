"""Factual football tools over the stored data (CP9.4-A).

Typed, bounded and read-only. Every answer:

* uses research-visible fixtures only (``leagues.research_visible``);
* states its coverage - competitions and seasons stored, and what is never stored
  (domestic cups, European competitions while switched off, players, injuries ...);
* reports facts **as currently recorded** (D-A4): the store overwrites rescheduled
  kickoffs, corrected scores and changed statuses, so an answer about an earlier
  date is the current record of that date, not what was known then;
* treats missing records as unknown, never as zero (D-A3): stored rest days and
  match counts are a minimum-knowledge view of the real schedule.

Deterministic derivations (form strings, W/D/L counts, rest days) are labelled.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import Connection, and_, or_, select

from diski9.db.schema import fixtures, standings_snapshots, teams

from . import envelope as env
from .resolve import team_universe
from .store import (
    EXCLUDED_STATUS_REASONS,
    FINAL_STATUSES,
    UPCOMING_STATUSES,
    FootballStore,
    candidate_competitions,
    competition_names,
    coverage_block,
    current_season,
    freshness_block,
    latest_standings,
    standings_retrieved_at,
    visible,
    visible_competition,
)

MAX_LIMIT = 20
MAX_DAYS = 400
MAX_H2H = 10
SCHEDULE_DAYS = 14  # the accepted CP9.2 preceding / upcoming window

HISTORICAL_NOTE = (
    "Facts are as currently recorded. Kickoff times, scores and statuses can have been "
    "corrected since, so this is not a reconstruction of what was known at that date."
)
SCHEDULE_NOTE = (
    "Stored fixtures only: the supported domestic leagues and the main stage of any "
    "European competition accepted for research, where its fixtures are stored. Domestic "
    "cups, other competitions and any fixture missing from the store are not included, so "
    "the real schedule can be busier and real rest shorter than shown; rest days are upper "
    "bounds when fixtures are missing."
)


# --------------------------------------------------------------------- helpers
def status_label(row, now: datetime) -> str:
    s = row.status_short
    if s in FINAL_STATUSES and row.is_final:
        return "played"
    if s in EXCLUDED_STATUS_REASONS:
        return EXCLUDED_STATUS_REASONS[s]
    if s in UPCOMING_STATUSES:
        if row.kickoff_utc <= now:
            return "result_not_recorded"
        return "scheduled_time_to_be_confirmed" if s == "TBD" else "scheduled"
    if s in FINAL_STATUSES:
        return "result_not_recorded"  # final status without a stored score
    return "in_progress_or_unknown"


def match_view(row, team_id: int, names: dict[int, str], comps: dict[int, str], now) -> dict:
    home = row.home_team_id == team_id
    opp = row.away_team_id if home else row.home_team_id
    out = {
        "fixture_id": row.id,
        "kickoff": row.kickoff_utc,
        "competition": comps.get(row.competition_id, str(row.competition_id)),
        "season": row.season,
        "round": row.round_name,
        "venue": "home" if home else "away",
        "neutral_venue": row.venue_classification == "neutral",
        "opponent": names.get(opp, str(opp)),
        "status": status_label(row, now),
    }
    if out["status"] == "played":
        gf, ga = (row.ft_home, row.ft_away) if home else (row.ft_away, row.ft_home)
        out.update(
            score=f"{gf}-{ga}",
            result="W" if gf > ga else "D" if gf == ga else "L",
            extra_time=row.et_home is not None,
            penalties=row.pen_home is not None,
        )
    return out


def summary(played: list[dict]) -> dict:
    """Deterministic derivation over the listed played matches (labelled)."""

    def count(rows):
        return {
            "played": len(rows),
            "won": sum(r["result"] == "W" for r in rows),
            "drawn": sum(r["result"] == "D" for r in rows),
            "lost": sum(r["result"] == "L" for r in rows),
        }

    goals = [tuple(int(x) for x in r["score"].split("-")) for r in played]
    return {
        "derived_from": "the played matches listed",
        **count(played),
        "goals_for": sum(g[0] for g in goals),
        "goals_against": sum(g[1] for g in goals),
        "form_recent_first": "".join(r["result"] for r in played),
        "home": count([r for r in played if r["venue"] == "home"]),
        "away": count([r for r in played if r["venue"] == "away"]),
    }


def rest_days(rows: list[dict], before: datetime | None = None) -> dict:
    """Days between consecutive stored matches (and from the last one to ``before``).
    Missing fixtures can only shorten real rest, so these are upper bounds."""
    kicks = sorted(r["kickoff"] for r in rows if r["status"] == "played")
    gaps = [(b.date() - a.date()).days for a, b in zip(kicks, kicks[1:], strict=False)]
    out = {
        "basis": "stored_fixtures_only",
        "confirmed_actual_rest": False,
        "between_stored_matches": gaps,
    }
    if before is not None and kicks:
        out["since_last_stored_match"] = (before.date() - kicks[-1].date()).days
    return out


def _team_filter(team_id: int):
    return or_(fixtures.c.home_team_id == team_id, fixtures.c.away_team_id == team_id)


def _visible_rows(conn: Connection, *where) -> list:
    q = select(fixtures).where(fixtures.c.competition_id.in_(candidate_competitions()), *where)
    return [r for r in conn.execute(q).all() if visible(r)]


def _check_team(conn: Connection, team_id) -> tuple[dict[int, str], env.ToolResult | None]:
    universe = team_universe(conn)
    names = {t.team_id: t.name for t in universe.values()}
    if not isinstance(team_id, int) or team_id not in universe:
        return names, env.fail(
            env.NOT_FOUND,
            "team_not_found",
            "That team is not in the stored research competitions; resolve it first.",
        )
    return names, None


def _all_team_names(conn: Connection, ids) -> dict[int, str]:
    if not ids:
        return {}
    return dict(conn.execute(select(teams.c.id, teams.c.name).where(teams.c.id.in_(ids))).all())


def _bad(reason: str, message: str) -> env.ToolResult:
    return env.fail(env.REFUSED, reason, message)


# ------------------------------------------------------------------ team_matches
def team_matches(
    store: FootballStore,
    team_id: int,
    *,
    direction: str = "previous",
    limit: int = 5,
    days: int | None = None,
    competition_id: int | None = None,
    venue: str | None = None,
    as_of: datetime | None = None,
) -> env.ToolResult:
    """A team's previous (played) or upcoming stored matches, newest-relevant first."""
    if direction not in ("previous", "upcoming"):
        return _bad("invalid_parameter", "direction must be 'previous' or 'upcoming'")
    if not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        return _bad("invalid_parameter", f"limit must be between 1 and {MAX_LIMIT}")
    if days is not None and (not isinstance(days, int) or not 1 <= days <= MAX_DAYS):
        return _bad("invalid_parameter", f"days must be between 1 and {MAX_DAYS}")
    if venue not in (None, "home", "away"):
        return _bad("invalid_parameter", "venue must be 'home', 'away' or omitted")
    if competition_id is not None and not visible_competition(competition_id):
        return env.fail(env.NOT_FOUND, "competition_not_found", "No such research competition.")
    now = store.now()
    at = as_of or now
    with store.read() as conn:
        names, err = _check_team(conn, team_id)
        if err:
            return err
        where = [_team_filter(team_id)]
        if competition_id is not None:
            where.append(fixtures.c.competition_id == competition_id)
        if venue == "home":
            where.append(fixtures.c.home_team_id == team_id)
        elif venue == "away":
            where.append(fixtures.c.away_team_id == team_id)
        if direction == "previous":
            where.append(fixtures.c.kickoff_utc < at)
            if days is not None:
                where.append(fixtures.c.kickoff_utc >= at - timedelta(days=days))
        else:
            where.append(fixtures.c.kickoff_utc >= at)
            if days is not None:
                where.append(fixtures.c.kickoff_utc <= at + timedelta(days=days))
        rows = _visible_rows(conn, *where)
        comps = competition_names(conn)
        opp_names = _all_team_names(
            conn, {r.home_team_id for r in rows} | {r.away_team_id for r in rows}
        )
        views = [match_view(r, team_id, {**opp_names, **names}, comps, now) for r in rows]
        comp_ids = {r.competition_id for r in rows} or set(candidate_competitions())
        coverage = coverage_block(conn, comp_ids)
        freshness = freshness_block(conn, comp_ids)
    if direction == "previous":
        views.sort(key=lambda v: (v["kickoff"], v["fixture_id"]), reverse=True)
        played = [v for v in views if v["status"] == "played"][:limit]
        oldest = played[-1]["kickoff"] if len(played) == limit else None
        not_played = [
            v
            for v in views
            if v["status"] != "played" and (oldest is None or v["kickoff"] >= oldest)
        ]
        data = {
            "team_id": team_id,
            "team": names[team_id],
            "direction": "previous",
            "as_of": at,
            "matches": played,
            "not_played_in_same_period": not_played,
            "summary": summary(played),
            "rest_days": rest_days(played, before=at),
        }
    else:
        views.sort(key=lambda v: (v["kickoff"], v["fixture_id"]))
        data = {
            "team_id": team_id,
            "team": names[team_id],
            "direction": "upcoming",
            "as_of": at,
            "matches": views[:limit],
        }
    notes = [SCHEDULE_NOTE]
    if as_of is not None and as_of < now:
        notes.append(HISTORICAL_NOTE)
    if not data["matches"]:
        return env.fail(
            env.UNAVAILABLE,
            "no_stored_matches",
            "No matching matches are stored; this does not mean none were played or scheduled.",
            data=data,
            coverage=coverage,
            freshness=freshness,
            notes=tuple(notes),
        )
    return env.ok(
        data,
        coverage=coverage,
        freshness=freshness,
        notes=tuple(notes),
        provenance={"table": "fixtures", "rows": len(rows), "filters": len(where)},
    )


# ----------------------------------------------------------------- head_to_head
def head_to_head(
    store: FootballStore,
    team_a: int,
    team_b: int,
    *,
    limit: int = 6,
    as_of: datetime | None = None,
) -> env.ToolResult:
    """Stored finished meetings between two teams, newest first."""
    if not isinstance(limit, int) or not 1 <= limit <= MAX_H2H:
        return _bad("invalid_parameter", f"limit must be between 1 and {MAX_H2H}")
    if team_a == team_b:
        return _bad("invalid_parameter", "two different teams are needed")
    now = store.now()
    at = as_of or now
    with store.read() as conn:
        names, err = _check_team(conn, team_a)
        if err is None:
            names, err = _check_team(conn, team_b)
        if err:
            return err
        pair = or_(
            and_(fixtures.c.home_team_id == team_a, fixtures.c.away_team_id == team_b),
            and_(fixtures.c.home_team_id == team_b, fixtures.c.away_team_id == team_a),
        )
        rows = _visible_rows(conn, pair, fixtures.c.kickoff_utc < at)
        comps = competition_names(conn)
        views = sorted(
            (match_view(r, team_a, names, comps, now) for r in rows),
            key=lambda v: (v["kickoff"], v["fixture_id"]),
            reverse=True,
        )
        played = [v for v in views if v["status"] == "played"][:limit]
        comp_ids = {r.competition_id for r in rows} or set(candidate_competitions())
        coverage = coverage_block(conn, comp_ids)
        freshness = freshness_block(conn, comp_ids)
    meetings = [
        {
            "fixture_id": v["fixture_id"],
            "kickoff": v["kickoff"],
            "competition": v["competition"],
            "season": v["season"],
            "home_team": names[team_a] if v["venue"] == "home" else names[team_b],
            "away_team": names[team_b] if v["venue"] == "home" else names[team_a],
            "score_home_away": v["score"] if v["venue"] == "home" else v["score"][::-1],
            "extra_time": v["extra_time"],
            "penalties": v["penalties"],
            "result_for_team_a": v["result"],
        }
        for v in played
    ]
    data = {"team_a": names[team_a], "team_b": names[team_b], "meetings": meetings}
    notes = ["Only stored seasons and competitions are searched."]
    if as_of is not None and as_of < now:
        notes.append(HISTORICAL_NOTE)
    if not meetings:
        return env.fail(
            env.UNAVAILABLE,
            "no_stored_meetings",
            "No meetings are stored; earlier or other-competition meetings may exist.",
            data=data,
            coverage=coverage,
            freshness=freshness,
            notes=tuple(notes),
        )
    s = summary(played)
    data["summary_for_team_a"] = {
        k: s[k]
        for k in ("derived_from", "played", "won", "drawn", "lost", "goals_for", "goals_against")
    }
    return env.ok(data, coverage=coverage, freshness=freshness, notes=tuple(notes))


# -------------------------------------------------------------------- standings
def standings(
    store: FootballStore,
    competition_id: int,
    *,
    season: int | None = None,
    team_id: int | None = None,
    as_of: datetime | None = None,
) -> env.ToolResult:
    """The official league table as last retrieved (at or before ``as_of``)."""
    if not visible_competition(competition_id):
        return env.fail(env.NOT_FOUND, "competition_not_found", "No such research competition.")
    with store.read() as conn:
        season = season or current_season(conn, competition_id)
        if season is None:
            return env.fail(env.UNAVAILABLE, "no_season", "No season is stored for it.")
        table = latest_standings(conn, competition_id, season, as_of)
        comps = competition_names(conn, [competition_id])
        names = _all_team_names(conn, set(table))
        coverage = coverage_block(conn, [competition_id])
    notes = [
        "The official table as retrieved at the time shown; it is not recomputed and "
        "not reconstructed for other dates."
    ]
    if not table:
        return env.fail(
            env.UNAVAILABLE,
            "no_standings_snapshot",
            "No official table is stored for that competition, season and date.",
            coverage=coverage,
            notes=tuple(notes),
        )
    rows = sorted(table.values(), key=lambda r: (r["group_name"] or "", r["rank"]))
    retrieved = rows[0]["retrieved_at"]
    if as_of is not None:
        notes.append(
            "This is the latest snapshot retrieved before the requested date; the table "
            "may have changed between retrievals."
        )
    keys = ("rank", "points", "played", "won", "drawn", "lost", "goals_for", "goals_against",
            "goal_difference", "form", "description", "group_name")  # fmt: skip
    teams_out = [
        {"team_id": r["team_id"], "team": names.get(r["team_id"]), **{k: r[k] for k in keys}}
        for r in rows
    ]
    data = {
        "competition": comps.get(competition_id),
        "season": season,
        "teams_in_table": len(teams_out),
        "table": teams_out,
    }
    if team_id is not None:
        row = next((t for t in teams_out if t["team_id"] == team_id), None)
        if row is None:
            return env.fail(
                env.NOT_FOUND,
                "team_not_in_table",
                "That team is not in the stored table for this competition and season.",
                coverage=coverage,
                notes=tuple(notes),
            )
        data["team_row"] = row
    freshness = {
        "standings_retrieved_at": retrieved,
        "provider_updated_at": max(
            (r["provider_updated_at"] for r in rows if r["provider_updated_at"]), default=None
        ),
    }
    return env.ok(
        data,
        coverage=coverage,
        freshness=freshness,
        notes=tuple(notes),
        provenance={"table": standings_snapshots.name, "rows": len(rows)},
    )


# ---------------------------------------------------------------- fixture_facts
def schedule_rows(conn: Connection, row, team_id: int, names, comps, now) -> dict:
    """One team's stored fixtures in the 14 days before and after ``row``'s kickoff."""
    k = row.kickoff_utc
    span = timedelta(days=SCHEDULE_DAYS)
    rows = _visible_rows(
        conn,
        _team_filter(team_id),
        fixtures.c.kickoff_utc >= k - span,
        fixtures.c.kickoff_utc <= k + span,
        fixtures.c.id != row.id,
    )
    views = sorted(
        (match_view(r, team_id, names, comps, now) for r in rows),
        key=lambda v: (v["kickoff"], v["fixture_id"]),
    )
    previous = [v for v in views if v["kickoff"] < k]
    return {
        "previous_14_days": previous,
        "upcoming_14_days": [v for v in views if v["kickoff"] > k],
        "rest_days_before_fixture": rest_days(previous, before=k),
        "stored_matches_previous_14_days": sum(v["status"] == "played" for v in previous),
    }


def fixture_facts(store: FootballStore, fixture_id: int) -> env.ToolResult:
    """Kickoff, status, venue and both teams' stored 14-day schedules."""
    if not isinstance(fixture_id, int):
        return _bad("invalid_parameter", "fixture_id must be an integer")
    now = store.now()
    with store.read() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
        if row is None or not visible(row):
            return env.fail(
                env.NOT_FOUND, "fixture_not_found", "No research-visible fixture has that id."
            )
        k = row.kickoff_utc
        span = timedelta(days=SCHEDULE_DAYS)
        nearby = _visible_rows(
            conn,
            or_(_team_filter(row.home_team_id), _team_filter(row.away_team_id)),
            fixtures.c.kickoff_utc >= k - span,
            fixtures.c.kickoff_utc <= k + span,
        )
        names = _all_team_names(
            conn, {r.home_team_id for r in nearby} | {r.away_team_id for r in nearby}
        )
        comps = competition_names(conn)
        sides = {
            side: {"team": names[tid], **schedule_rows(conn, row, tid, names, comps, now)}
            for side, tid in (("home", row.home_team_id), ("away", row.away_team_id))
        }
        comp_ids = {r.competition_id for r in nearby}
        coverage = coverage_block(conn, comp_ids)
        freshness = freshness_block(conn, comp_ids)
    data = {
        "fixture_id": row.id,
        "competition": comps.get(row.competition_id),
        "season": row.season,
        "round": row.round_name,
        "kickoff": k,
        "status": status_label(row, now),
        "home_team": names[row.home_team_id],
        "away_team": names[row.away_team_id],
        "venue": row.venue_name,
        "venue_city": row.venue_city,
        "venue_classification": row.venue_classification,
        "schedules": sides,
    }
    if data["status"] == "played":
        data["score_home_away"] = f"{row.ft_home}-{row.ft_away}"
    return env.ok(data, coverage=coverage, freshness=freshness, notes=(SCHEDULE_NOTE,))


# ---------------------------------------------------------------- store_coverage
def store_coverage(store: FootballStore) -> env.ToolResult:
    """What the football store covers, and how fresh each competition's data is."""
    with store.read() as conn:
        comps = competition_names(conn)
        block = coverage_block(conn, comps)
        per = []
        for cid in sorted(comps, key=lambda c: comps[c]):
            season = current_season(conn, cid)
            f = freshness_block(conn, [cid])
            retrieved = standings_retrieved_at(conn, cid, season) if season else None
            per.append(
                {
                    "competition": comps[cid],
                    "current_season": season,
                    **f,
                    "standings_retrieved_at": retrieved,
                }
            )
    return env.ok(
        {"competitions": per, "european_competitions": "not available for research"},
        coverage=block,
        notes=(
            "Only research-visible competitions are listed. Player, squad, injury and "
            "line-up information is not stored.",
        ),
    )


__all__ = [
    "fixture_facts",
    "head_to_head",
    "match_view",
    "rest_days",
    "standings",
    "status_label",
    "store_coverage",
    "summary",
    "team_matches",
]
