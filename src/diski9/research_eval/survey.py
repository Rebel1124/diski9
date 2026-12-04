"""Read-only survey of stored upcoming fixtures by baseline state (CP9.5-C1, for C2).

Uses only the read-only football store (``FootballStore`` connections are opened
read-only) and the existing CP9.4-A builder ``prepare_research``. It makes no provider,
API-Football or network call, triggers no ingestion, refresh or recalculation, and never
changes a fixture's classification: State A, B or C is whatever the stored data yields
now. Market prices are never returned (only the state and a reason code). If the stored
data offers no fixture in a given state, the survey says so; nothing is manufactured.
"""

from __future__ import annotations

from collections import Counter

from diski9.football_tools.research_input import prepare_research
from diski9.football_tools.resolve import _fixture_label, _upcoming_for
from diski9.football_tools.store import FootballStore


def survey(store: FootballStore) -> list[dict]:
    from diski9.db.schema import competitions, teams  # read-only lookups

    now = store.now()
    with store.read() as conn:
        rows = _upcoming_for(conn, [], now)
        names = {t.id: t.name for t in conn.execute(teams.select()).all()}
        comps = {c.id: c.name for c in conn.execute(competitions.select()).all()}
    out = []
    for row in rows:
        label = _fixture_label(row, names, comps)
        res, ctx = prepare_research(store, row.id)
        state = ctx.baseline.state if ctx is not None else None
        out.append({**label, "state": state,
                    "unavailable_reason": None if ctx is not None else res.reason})  # fmt: skip
    return out


def summary(rows: list[dict]) -> dict:
    counts = Counter(r["state"] or "unavailable" for r in rows)
    return {"A": counts.get("A", 0), "B": counts.get("B", 0), "C": counts.get("C", 0),
            "unavailable": counts.get("unavailable", 0)}  # fmt: skip


__all__ = ["summary", "survey"]
