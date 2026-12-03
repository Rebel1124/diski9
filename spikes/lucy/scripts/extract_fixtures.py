"""Write market-free JSON research extracts for upcoming fixtures (read-only).

Opens the local football store READ-ONLY (SQLite URI ``mode=ro``) with the standard
library only, takes the stored Screener payload (computed by the app at the last
ingestion) and keeps an ALLOWLIST of fields: fixture, independent Goal Model estimate
and probabilities, form, goals record, positions, head-to-head and freshness. Odds,
bookmakers and any market field are never selected (design record 6.2).

No API-Football call, no refresh, no write to the store.

    .venv/bin/python scripts/extract_fixtures.py --db ../../data/diski9.sqlite \
        --fixture 1557500 --fixture 1550218 --fixture 1600385
    .venv/bin/python scripts/extract_fixtures.py --db ... --list   # upcoming fixtures

Output: spikes/lucy/local/fixtures/<id>.json (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "local" / "fixtures"
FORM_KEEP = ("score", "display", "sequence", "matches", "venue_context")
GOALS_KEEP = (
    "btts",
    "over_2_5",
    "avg_goals_for",
    "avg_goals_against",
    "avg_total_goals",
    "clean_sheets",
    "failed_to_score",
    "matches",
)
MATCH_KEEP = ("date", "opponent", "competition", "venue", "score", "result")


def connect(db: Path) -> sqlite3.Connection:
    if not db.is_file():
        sys.exit(f"store not found: {db}")
    return sqlite3.connect(f"file:{db.resolve()}?mode=ro", uri=True)


def _matches(rows):
    return [{k: m.get(k) for k in MATCH_KEEP} for m in (rows or [])]


def project(payload: dict, freshness: dict) -> dict:
    gm = payload.get("goal_model") or {}
    teams = payload.get("teams") or {}
    side = {}
    for s in ("home", "away"):
        t = teams.get(s) or {}
        form = {k: (t.get("form") or {}).get(k) for k in FORM_KEEP}
        form["matches"] = _matches(form.get("matches"))
        goals = {k: (t.get("goals") or {}).get(k) for k in GOALS_KEEP}
        goals["matches"] = _matches(goals.get("matches"))
        side[s] = {
            "team": t.get("team"),
            "form": form,
            "goals": goals,
            "position": (payload.get("league_position") or {}).get(s),
        }
    available = bool(gm.get("available"))
    return {
        "extract_version": 1,
        "fixture": payload.get("fixture"),
        "state": "A" if available else "C",
        "starting_point": {
            "source": "model",
            "label": "Diski 9 Goal Model",
            "model_version": (gm.get("model") or {}).get("goal_model_version"),
            "estimated_goals": gm.get("estimated_goals"),
            "probabilities": gm.get("probabilities"),
        }
        if available
        else None,
        "league_baseline": payload.get("league_baseline"),
        "teams": side,
        "head_to_head": [
            {k: h.get(k) for k in ("date", "competition", "home", "away", "score")}
            for h in (payload.get("head_to_head") or [])
        ],
        "limited_data": payload.get("limited_data"),
        "as_of": payload.get("as_of"),
        "freshness": freshness,
        "notes": [
            "Stored data only: no players, line-ups, injuries, xG or managers.",
            "Use cited web research for anything beyond this extract.",
        ],
    }


def freshness(c: sqlite3.Connection, competition_id: int) -> dict:
    last_result = c.execute(
        "select max(kickoff_utc) from fixtures where competition_id=? and ft_home is not null",
        (competition_id,),
    ).fetchone()[0]
    last_ingestion = c.execute("select max(finished_at) from ingestion_runs").fetchone()[0]
    return {
        "latest_result_kickoff": last_result,
        "latest_ingestion": last_ingestion,
        "extracted_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def extract(c: sqlite3.Connection, fixture_id: int) -> dict:
    row = c.execute(
        "select s.payload, f.competition_id, f.status_short from screener_results s "
        "join fixtures f on f.id = s.fixture_id where s.fixture_id=? and s.superseded_at is null "
        "and s.basis='overall' order by s.id desc limit 1",
        (fixture_id,),
    ).fetchone()
    if not row:
        sys.exit(f"no stored Screener payload for fixture {fixture_id}")
    payload, comp, status = row
    if status != "NS":
        sys.exit(f"fixture {fixture_id} is not upcoming (status {status})")
    return project(json.loads(payload), freshness(c, comp))


def list_upcoming(c: sqlite3.Connection, limit: int = 30) -> None:
    now = datetime.now(UTC).isoformat()
    q = (
        "select f.id, c.name, f.kickoff_utc, th.name, ta.name from fixtures f "
        "join competitions c on c.id=f.competition_id join teams th on th.id=f.home_team_id "
        "join teams ta on ta.id=f.away_team_id where f.status_short='NS' and f.kickoff_utc>? "
        "order by f.kickoff_utc limit ?"
    )
    for r in c.execute(q, (now, limit)):
        print(f"{r[0]:>9}  {r[2][:16]}  {r[1]:<24} {r[3]} v {r[4]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--fixture", type=int, action="append", default=[])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    c = connect(a.db)
    if a.list:
        list_upcoming(c)
        return
    a.out.mkdir(parents=True, exist_ok=True)
    for fid in a.fixture:
        data = extract(c, fid)
        path = a.out / f"{fid}.json"
        path.write_text(json.dumps(data, indent=2))
        fx = data["fixture"]
        print(
            f"wrote {path}  ({fx['home']} v {fx['away']}, {fx['kickoff']}, state {data['state']})"
        )


if __name__ == "__main__":
    main()
