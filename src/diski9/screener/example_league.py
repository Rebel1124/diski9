"""The hypothetical "Example League" (C3-A design, Appendix A) for education (CP9.6-C).

Ten fictional teams, eight rounds of results and the round 9 fixture Brookvale v Ashford.
Every figure the Training Ground shows is produced here by calling the PRODUCTION
functions (``goal_model`` and ``screener.ratings``) on these results; nothing is
restated by hand, so the lesson always reconciles with the accepted model. The same
data is the C3-B golden fixture (``tests/test_c3b_ratings.py``), which pins the figures.

Hypothetical educational data only: these are not real teams or results.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from . import goal_model as gm
from . import ratings as rt
from .engine import Match

NAMES = (
    "Ashford",  # noqa: E501
    "Brookvale",  # noqa: E501
    "Carrow",  # noqa: E501
    "Dunmere",  # noqa: E501
    "Elmstead",  # noqa: E501
    "Fairhaven",  # noqa: E501
    "Glenmoor",  # noqa: E501
    "Harwick",  # noqa: E501
    "Kestrel",  # noqa: E501
    "Lowmoor",  # noqa: E501
)
ID = {n: i + 1 for i, n in enumerate(NAMES)}
COMPETITION_ID, SEASON, LEAGUE = 999, 2026, "Example League"
START = datetime(2026, 8, 8, 14, 0, tzinfo=UTC)
ROUNDS = (  # noqa: E501 - one round per line, as in the C3-A design
    "Ashford 4-0 Lowmoor; Kestrel 1-1 Brookvale; Carrow 0-1 Harwick; Glenmoor 1-0 Dunmere; Elmstead 1-0 Fairhaven",  # noqa: E501
    "Kestrel 0-2 Ashford; Lowmoor 3-2 Harwick; Brookvale 5-2 Glenmoor; Fairhaven 1-3 Carrow; Dunmere 3-1 Elmstead",  # noqa: E501
    "Harwick 2-2 Ashford; Glenmoor 3-0 Kestrel; Lowmoor 1-2 Fairhaven; Elmstead 1-1 Brookvale; Carrow 2-2 Dunmere",  # noqa: E501
    "Ashford 2-2 Glenmoor; Harwick 1-1 Fairhaven; Elmstead 1-0 Kestrel; Dunmere 3-0 Lowmoor; Brookvale 2-0 Carrow",  # noqa: E501
    "Fairhaven 1-4 Ashford; Glenmoor 3-1 Elmstead; Harwick 0-5 Dunmere; Carrow 3-0 Kestrel; Lowmoor 1-0 Brookvale",  # noqa: E501
    "Ashford 2-1 Elmstead; Fairhaven 0-0 Dunmere; Carrow 2-2 Glenmoor; Brookvale 1-0 Harwick; Kestrel 2-1 Lowmoor",  # noqa: E501
    "Dunmere 1-4 Ashford; Elmstead 0-3 Carrow; Fairhaven 0-2 Brookvale; Lowmoor 0-2 Glenmoor; Harwick 3-0 Kestrel",  # noqa: E501
    "Ashford 1-0 Carrow; Dunmere 2-0 Brookvale; Lowmoor 2-2 Elmstead; Kestrel 3-0 Fairhaven; Glenmoor 4-0 Harwick",  # noqa: E501
)
HOME, AWAY = "Brookvale", "Ashford"  # round 9
CUTOFF = START + timedelta(days=7 * 7, microseconds=1)  # just after round 8


def matches() -> list[Match]:
    out, fid = [], 1000
    for r, line in enumerate(ROUNDS):
        ko = START + timedelta(days=7 * r)
        for part in line.split("; "):
            m = re.fullmatch(r"(\w+) (\d+)-(\d+) (\w+)", part)
            fid += 1
            out.append(
                Match(
                    fid,
                    ko,
                    COMPETITION_ID,
                    SEASON,
                    ID[m[1]],
                    ID[m[4]],
                    int(m[2]),
                    int(m[3]),
                    "home_ground",
                    True,
                    f"Round {r + 1}",
                    None,
                    "FT",
                    None,
                )
            )
    return out


def snapshot() -> rt.RatingsSnapshot:
    names = {i: n for n, i in ID.items()}
    return rt.RatingsSnapshot.from_matches(
        COMPETITION_ID, SEASON, matches(), names, competition=LEAGUE
    )


def _record(snap, team_id) -> gm.TeamRecord:
    return gm.TeamRecord.of(
        snap.store.team_window(
            team_id, CUTOFF, None, 10_000, competition_id=COMPETITION_ID, season=SEASON
        )
    )


def _steps(rec: gm.TeamRecord, H: float, A: float) -> dict:
    """The intermediate quantities of ``goal_model.factors`` and ``strength_tempo``."""
    p = gm.PARAMS
    g = (H + A) / 2
    a_s, d_s = gm.factors(rec, H, A, p.k_s)
    a_t, d_t = gm.factors(rec, H, A, p.k_t)
    s, t, _ = gm.strength_tempo(rec, H, A)
    return {
        "record": asdict(rec),
        "played": rec.played,
        "scored": rec.scored,
        "conceded": rec.conceded,
        "g": g,
        "e_for": rec.home_played * H + rec.away_played * A,
        "e_against": rec.home_played * A + rec.away_played * H,
        "k_s": p.k_s,
        "k_t": p.k_t,
        "kg_s": p.k_s * g,
        "kg_t": p.k_t * g,
        "a_s": a_s,
        "d_s": d_s,
        "a_t": a_t,
        "d_t": d_t,
        "strength": s,
        "tempo": t,
        "raw_power": 100 * s * s,
        "raw_tempo": 100 * t,
        "tempo_effect_pct": 100 * (t - 1),
    }


@lru_cache(maxsize=1)
def worked_example() -> dict:
    """Everything the Training Ground worked example shows, at full precision."""
    snap = snapshot()
    current = snap.store.league_matches(COMPETITION_ID, SEASON, CUTOFF)
    lr = gm.league_rates(current)
    H, A = lr.home, lr.away
    league = rt.league_ratings(snap, CUTOFF)
    h_id, a_id = ID[HOME], ID[AWAY]
    recs = {n: _record(snap, ID[n]) for n in NAMES}
    est = gm.estimate(recs[HOME], recs[AWAY], lr)
    payload = {
        "cutoff": CUTOFF.isoformat(),
        "goal_model": {"available": True, "league": asdict(lr), **est},
    }
    mu = rt.matchup(league, h_id, a_id, payload)
    lh, la = est["lambda_home"], est["lambda_away"]
    size = 6
    return {
        "league": league,
        "league_rates": lr,
        "H": H,
        "A": A,
        "params": asdict(gm.PARAMS),
        "model_info": gm.MODEL_INFO,
        "steps": {n: _steps(recs[n], H, A) for n in NAMES},
        "home": rt.team(league, h_id),
        "away": rt.team(league, a_id),
        "matchup": mu,
        "estimate": est,
        "lambda_home": lh,
        "lambda_away": la,
        "poisson_home": gm.poisson_pmf(lh, size),
        "poisson_away": gm.poisson_pmf(la, size),
        "probabilities": est["probabilities"],
        "history_ashford": rt.team_history(snap, a_id, CUTOFF),
        "check_lambda": math.isclose(
            lh,
            H
            * (est["home_team"]["strength"] / est["away_team"]["strength"])
            * est["home_team"]["tempo"]
            * est["away_team"]["tempo"],
            rel_tol=0,
            abs_tol=1e-12,
        ),
    }


def scatter_view_model() -> dict:
    """The shape the Match Lab chart builder takes (static educational figure)."""
    w = worked_example()
    return {"league": w["league"], "home": w["home"], "away": w["away"]}


__all__ = [
    "AWAY",  # noqa: E501
    "CUTOFF",  # noqa: E501
    "HOME",  # noqa: E501
    "LEAGUE",  # noqa: E501
    "NAMES",  # noqa: E501
    "ROUNDS",  # noqa: E501
    "matches",
    "scatter_view_model",
    "snapshot",
    "worked_example",
]
