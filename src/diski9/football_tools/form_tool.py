"""Read-only recent form for the match in context (CP9.6 Stage 2, owner finding I).

Lucy discusses recent form with the **Diski Form Score** the Match Lab shows, not a
calculation of her own. Every figure here is read from the cached Engine result of the
current engine version (``research_input.cached_payload`` - the row the Match Lab reads
through ``screener.cache.cached``): each team's Form Score and its matches, the league
Form Score average and the form difference. Nothing is calculated here.

No writes, no provider or API-Football access.
"""

from __future__ import annotations

import json

from sqlalchemy import select

from diski9.db.schema import fixtures

from . import envelope as env
from .research_input import cached_payload
from .store import FootballStore, visible

FORM_SCORE_NOTE = (
    "Diski Form Score (0 to 5) measures recent performance from points earned and goal "
    "difference in each team's last eight league matches of the current season (fewer early "
    "in the season). It describes historical performance, not the probability of winning."
)
ALREADY_IN_MODEL_NOTE = (
    "These results are part of this season's league record, which the Goal Model already "
    "uses for its estimated goals. The Form Score describes recent performance; it is not "
    "an automatic additional adjustment, and recent results the model already reflects "
    "must not be counted twice. Genuinely new, material evidence (for example the football "
    "reason behind a run of results) can still support a Match Context adjustment under the "
    "existing research and judgement rules. Form is not Power: Power is the model's "
    "underlying scoring strength over the season."
)
SIMILAR_NOTE = (
    "Similar Form Scores mean similar recent performance; they do not mean a draw is likely."
)
SIDES = ("home", "away")


def _side(payload: dict, side: str) -> dict:
    team = (payload.get("teams") or {}).get(side) or {}
    form = team.get("form") or {}
    sample = form.get("sample") or {}
    return {
        "team": team.get("team"),
        "form_score": (f"{form['display']} out of 5" if form.get("display") else None),
        "results_recent_first": form.get("sequence") or None,
        "limited_data": bool(sample.get("limited_data")),
        "matches": [
            {k: m.get(k) for k in ("date", "opponent", "venue", "score", "result")}
            for m in form.get("matches") or []
        ],
    }


def recent_form(store: FootballStore, fixture_id: int) -> env.ToolResult:
    """Both teams' Diski Form Score, their recent league results and the league average,
    exactly as the Match Lab shows them for ``fixture_id``."""
    if not isinstance(fixture_id, int) or isinstance(fixture_id, bool):
        return env.fail(env.REFUSED, "invalid_parameter", "fixture_id must be an integer")
    with store.read() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
        if row is None or not visible(row):
            return env.fail(env.NOT_FOUND, "fixture_not_found", "No such research fixture.")
        cached = cached_payload(conn, fixture_id)
    if cached is None:
        return env.fail(env.UNAVAILABLE, "form_unavailable",
                        "The Match Lab has no current analysis for this match, so its Form "
                        "Scores can't be quoted.")  # fmt: skip
    try:
        payload = json.loads(cached.payload)
    except (TypeError, ValueError):
        return env.fail(env.UNAVAILABLE, "form_unavailable", "The stored analysis is unreadable.")
    mr = payload.get("match_result") or {}
    bench = mr.get("league_benchmark") or {}
    data = {
        "fixture_id": fixture_id,
        "cutoff": payload.get("cutoff"),
        "teams": {s: _side(payload, s) for s in SIDES},
        "form_difference_home_minus_away": mr.get("form_difference_display"),
        "league_form_score_average": (
            {
                "value": f"{bench['display']} out of 5",
                "competition": bench.get("competition"),
                "season": bench.get("season_label"),
            }
            if bench.get("available")
            else {"available": False}
        ),  # fmt: skip
    }
    return env.ok(data, notes=(FORM_SCORE_NOTE, ALREADY_IN_MODEL_NOTE, SIMILAR_NOTE))


__all__ = ["FORM_SCORE_NOTE", "recent_form"]
