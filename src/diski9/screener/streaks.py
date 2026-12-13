"""Winning and losing streaks (CP9.6 enhancement E, owner-approved 13 Dec 2026).

A streak is the leading run of wins, or of losses, in a team's completed, eligible league
matches of the fixture's competition and season, most recent first, before the cutoff.
A draw, or the start of the season window, ends the run. Only runs of
:data:`MIN_LENGTH` or more are reported, at their true length (no 8-match cap).

The window is exactly the one the ratings service uses
(``store.team_window(team, cutoff, None, all, competition_id, season)``): postponed,
cancelled, abandoned, awarded and void matches and play-off rounds never enter it, so
they neither count nor break a run; cup and European matches are other competitions.

Coverage assumption: the window is this season of this competition only, so a run that
began last season is described only by this season's matches ("Won last 3" after three
matches this season); nothing is carried across seasons. The football store has no
per-season completeness signal; the stored season's completed league results are taken
as the season record, the same assumption the Goal Model, the ratings and the league
table make. A streak describes the past, never the next result, and is never an input
to any model, ranking, flag or adjustment.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

MIN_LENGTH = 3
KINDS = {"W": "won", "L": "lost"}
LABEL = {"won": "Won last {n}", "lost": "Lost last {n}"}
ALL_MATCHES = 10_000  # the ratings service's "whole season" window size


def streak(results_most_recent_first: Sequence[str]) -> tuple[str, int] | None:
    """``("won" | "lost", n)`` for a leading run of at least :data:`MIN_LENGTH` wins or
    losses, else None. ``results_most_recent_first`` holds "W", "D" or "L"."""
    if not results_most_recent_first:
        return None
    first = results_most_recent_first[0]
    if first not in KINDS:
        return None
    n = 0
    for r in results_most_recent_first:
        if r != first:
            break
        n += 1
    return (KINDS[first], n) if n >= MIN_LENGTH else None


def label(kind: str, length: int) -> str:
    """The label: "Won last N" or "Lost last N" (no draw or unbeaten wordings)."""
    return LABEL[kind].format(n=length)


def consistent_with_sequence(s: dict, sequence: str | None, window: int = 8) -> bool:
    """True when a full-season streak agrees with a cached results window (``"W-D-L"``,
    most recent first, at most ``window`` results): the window's leading results are the
    streak's, a shorter streak ends where the window shows a different result, and a
    longer one only extends a full window. Callers show no streak otherwise (a later
    store read is never mixed with the cached results)."""
    seq = [x for x in (sequence or "").split("-") if x]
    letter = {v: k for k, v in KINDS.items()}[s["kind"]]
    n = s["length"]
    head = seq[:n]
    if not head or any(x != letter for x in head):
        return False
    if n > len(seq):
        return len(seq) >= window
    return n == len(seq) or seq[n] != letter


def team_streak(store, team_id: int, competition_id: int, season: int,
                cutoff: datetime) -> dict | None:  # fmt: skip
    """The team's streak at ``cutoff`` from its full current-season league window, as
    ``{kind, length, matches_considered, as_of}``, or None when there is none."""
    window = store.team_window(
        team_id, cutoff, None, ALL_MATCHES, competition_id=competition_id, season=season
    )
    s = streak([tm.result for tm in window])
    if s is None:
        return None
    return {
        "kind": s[0],
        "length": s[1],
        "matches_considered": len(window),
        "as_of": cutoff.isoformat(),
    }


def fixture_streaks(conn, payload: dict) -> dict:
    """Both teams' streaks for a cached screener payload, at the payload's own cutoff and
    from its competition and season (the same window the Match Lab payload uses), read
    from the football store in one read."""
    from . import ratings as rt  # local: ratings imports the engine

    fx = payload["fixture"]
    cutoff = datetime.fromisoformat(str(payload["cutoff"]))
    snap = rt.read_snapshot(conn, int(fx["competition_id"]), int(fx["season"]))
    teams = payload["teams"]
    return {
        side: team_streak(
            snap.store, int(teams[side]["team_id"]), snap.competition_id, snap.season, cutoff
        )
        for side in ("home", "away")
    }


__all__ = ["MIN_LENGTH", "fixture_streaks", "label", "streak", "team_streak"]
