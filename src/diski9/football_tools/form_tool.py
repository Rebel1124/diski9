"""Read-only recent results for the match in context (CP9.6 Stage 2, owner finding I).

Lucy discusses recent results with the facts the Match Lab's "Recent results" card shows,
not a calculation of her own. The results window is read from the cached Engine result of
the current engine version (``research_input.cached_payload`` - the row the Match Lab
reads through ``screener.cache.cached``): each team's recent league results (most recent
first), the match list, W/D/L counts, goals for and against and the computed league
position. Each team's winning or losing streak (CP9.6-E) comes from the one shared
streak function (:mod:`diski9.screener.streaks`) over the full current-season league
window at the payload's own cutoff, read in the same transaction - the same figures as
the Match Lab.

The Diski Form Score, the league-average Form Score and the form difference are retired
from active use (CP9.6 option D-1, 13 Dec 2026): they stay in the cached payload as
dormant legacy data and are never returned here.

No writes, no provider or API-Football access.
"""

from __future__ import annotations

import json

from sqlalchemy import select

from diski9.db.schema import fixtures
from diski9.screener import streaks as stk
from diski9.screener.ratings import _ordinal

from . import envelope as env
from .research_input import cached_payload
from .store import FootballStore, visible

ORDER_NOTE = (
    "Results are listed most recent first: each team's league matches of this season "
    "before the cutoff (up to the last eight). A streak counts every league match this "
    "season, so it can be longer than the results listed."
)
ALREADY_IN_MODEL_NOTE = (
    "These results are part of this season's league record, which the Goal Model already "
    "uses for its estimated goals. Recent results are never an automatic additional "
    "adjustment, and results the model already reflects must not be counted twice. "
    "Genuinely new, material evidence (for example the football reason behind a run of "
    "results) can still support a Match Context adjustment under the existing research and "
    "judgement rules. Recent results are not Power: Power is the model's underlying scoring "
    "strength over the season."
)
STREAK_NOTE = (
    'A streak ("Won last N" or "Lost last N", three or more) describes the past, not the '
    "next result. It counts this season's league matches only, never earlier seasons."
)
SIDES = ("home", "away")


def _side(payload: dict, side: str, streak: dict | None) -> dict:
    team = (payload.get("teams") or {}).get(side) or {}
    form = team.get("form") or {}
    sample = form.get("sample") or {}
    matches = [
        {k: m.get(k) for k in ("date", "opponent", "venue", "score", "result")}
        for m in form.get("matches") or []
    ]
    results = [m["result"] for m in matches]
    goals = [tuple(int(x) for x in str(m["score"]).split("-")) for m in matches]
    pos = ((payload.get("league_position") or {}).get(side) or {}).get("position")
    seq = form.get("sequence") or None
    window = int((payload.get("config") or {}).get("form_window") or 8)
    if streak and not stk.consistent_with_sequence(streak, seq, window):
        streak = None  # never mix a later store read with the cached results
    return {
        "team": team.get("team"),
        "results_most_recent_first": seq,
        "matches_listed": len(matches),
        "won": results.count("W"),
        "drawn": results.count("D"),
        "lost": results.count("L"),
        "goals_for": sum(g[0] for g in goals),
        "goals_against": sum(g[1] for g in goals),
        "league_position": _ordinal(int(pos)) if pos else None,
        "limited_data": bool(sample.get("limited_data")),
        "matches": matches,
        "streak": (
            {**streak, "label": stk.label(streak["kind"], streak["length"])} if streak else None
        ),
    }


def recent_form(store: FootballStore, fixture_id: int) -> env.ToolResult:
    """Both teams' recent league results (most recent first), W/D/L, goals, league
    position and streak, exactly as the Match Lab's "Recent results" shows them."""
    if not isinstance(fixture_id, int) or isinstance(fixture_id, bool):
        return env.fail(env.REFUSED, "invalid_parameter", "fixture_id must be an integer")
    with store.read() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
        if row is None or not visible(row):
            return env.fail(env.NOT_FOUND, "fixture_not_found", "No such research fixture.")
        cached = cached_payload(conn, fixture_id)
        payload = None
        streaks: dict = {}
        if cached is not None:
            try:
                payload = json.loads(cached.payload)
            except (TypeError, ValueError):
                payload = None
            if payload is not None:
                try:
                    streaks = stk.fixture_streaks(conn, payload)
                except Exception:  # noqa: BLE001 - a streak never blocks the results
                    streaks = {}
    if cached is None:
        return env.fail(env.UNAVAILABLE, "form_unavailable",
                        "The Match Lab has no current analysis for this match, so its recent "
                        "results can't be quoted.")  # fmt: skip
    if payload is None:
        return env.fail(env.UNAVAILABLE, "form_unavailable", "The stored analysis is unreadable.")
    data = {
        "fixture_id": fixture_id,
        "cutoff": payload.get("cutoff"),
        "order": "most_recent_first",
        "teams": {s: _side(payload, s, streaks.get(s)) for s in SIDES},
    }
    return env.ok(data, notes=(ORDER_NOTE, ALREADY_IN_MODEL_NOTE, STREAK_NOTE))


__all__ = ["ALREADY_IN_MODEL_NOTE", "recent_form"]
