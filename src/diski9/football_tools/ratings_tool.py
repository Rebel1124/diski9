"""Read-only Power & Tempo discussion tool (CP9.5-C3-C; design c3a §5, §7.2).

``team_ratings`` serves Lucy's discussion, the presenter and (later) Jenkins from the one
ratings service (:mod:`diski9.screener.ratings`). It calculates nothing itself: every
rating, rank, matchup figure, description and display string is the service's.

Permissions (D22, O1), resolved here from the stored data, never from model arguments:

* fixture, **State A** (valid cached Goal Model payload): team and league ratings, the
  guarded matchup quantities and histories;
* fixture, **State B**: team and league numbers with the "statistical context, not the
  baseline" disclosure; never matchup quantities;
* fixture, **State C**: qualitative words only (``numbers_not_permitted``);
* fixture whose research context is missing or invalid: refused
  (``research_context_unavailable``) - Match Lab shows ratings there, Lucy does not;
* league/team mode (no fixture): ratings with the disclosure; never matchup quantities.

A trusted caller (for example a State C conversation) registers
:func:`team_ratings_qualitative` instead of :func:`team_ratings`; the words-only choice is
never a model-supplied argument. Existing research runs are discussed from
their sealed profile first (:func:`sealed_ratings`); a recomputation is labelled
``reconstructed`` and differences are attributed by component (:func:`attribute`).

No writes, no provider or API-Football access (A-API).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from diski9.db.schema import fixtures
from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt

from . import envelope as env
from .research_input import research_context
from .store import (
    FootballStore,
    candidate_competitions,
    current_season,
    visible,
    visible_competition,
)

INCLUDE = ("league", "matchup", "history", "scoring_environments")
DEFAULT_INCLUDE = ("league", "matchup", "history")
TEAM_KEYS = ("team_id",) + rt._PROFILE_TEAM_KEYS

STATISTICAL_CONTEXT_NOTE = (
    "Statistical context, not the baseline: Power and Tempo summarise this season's league "
    "goals and are already reflected in the Goal Model where it applies. They are not "
    "evidence of market mispricing and never a reason on their own to adjust estimated goals."
)
STATE_C_NOTE = (
    "Qualitative only: no numerical baseline exists for this fixture, so ratings are "
    "described in words, as contextual statistics rather than a probability baseline."
)
RECONSTRUCTED_NOTE = (
    "History is reconstructed from results as currently stored, at each match's cutoff; it "
    "is not necessarily what was available at the time and may change after corrections."
)
CROSS_LEAGUE_NOTE = "Scores are league-relative and can't be compared between leagues."
LEAGUE_OUTCOMES_NOTE = (
    "League outcomes (home win, draw, away win) describe this season's completed league "
    "matches before the cutoff, the same matches as the league goal rates. They are league "
    "context only: never a probability for this match and never a reason to adjust it."
)
SEALED_OUTCOMES_NOTE = (
    "League outcome statistics were not part of the sealed profile, so none are given for "
    "this research: a later calculation is never mixed into an earlier research context."
)


def _team_view(t: dict) -> dict:
    return {k: t[k] for k in TEAM_KEYS}


def _outcomes_view(lg: dict) -> dict:
    """The league's home win / draw / away win figures exactly as the Match Lab shows them
    (the service's ``outcomes``, the same matches and cutoff as ``league_rates``)."""
    o = lg["outcomes"]
    as_of = lg["cutoff"].isoformat() if isinstance(lg["cutoff"], datetime) else lg["cutoff"]
    if not o["available"]:
        return {"available": False, "reason": o["reason"], "matches": o["matches"],
                "minimum": o["minimum"], "as_of": as_of}  # fmt: skip
    pct, c = o["percent"], o["counts"]
    return {
        "available": True,
        "matches": o["matches"],
        "home_win": f"{pct['home']}%",
        "draw": f"{pct['draw']}%",
        "away_win": f"{pct['away']}%",
        "counts": {"home_wins": c["home"], "draws": c["draw"], "away_wins": c["away"]},
        "as_of": as_of,
        "note": LEAGUE_OUTCOMES_NOTE,
    }


def _league_view(lg: dict, numbers: bool) -> dict:
    if not numbers:
        return {
            "competition": lg["competition"],
            "season_label": lg["season_label"],
            "ratings_available": lg["ratings_available"],
            "reason": lg["ratings_reason"],
            "league_early_season": lg["league_early_season"],
            "teams": [rt.qualitative_team(t) for t in lg["teams"]],
        }
    return {
        "competition": lg["competition"],
        "season_label": lg["season_label"],
        "cutoff": lg["cutoff"],
        "ratings_available": lg["ratings_available"],
        "reason": lg["ratings_reason"],
        "league_rates": lg["league_rates"],
        "league_outcomes": _outcomes_view(lg),
        "league_early_season": lg["league_early_season"],
        "early_season_wording": lg["early_season_wording"],
        "population": lg["population"],
        "standardisation": lg["standardisation"],
        "teams": [_team_view(t) for t in lg["teams"]],
        "not_rated": lg["not_rated"],
        "provenance": {k: lg["provenance"][k] for k in ("class", "cutoff", "rating_id",
                                                         "goal_model_version")},
    }  # fmt: skip


def _history_view(h: dict) -> dict:
    return {
        "team_id": h["team_id"],
        "team_name": h.get("team_name"),
        "available": h["available"],
        "reason": h["reason"],
        "points": [{k: v for k, v in p.items() if k != "cutoff"} for p in h.get("points", [])],
        "label": (h.get("provenance") or {}).get("label"),
    }


def _bad(reason: str, message: str) -> env.ToolResult:
    return env.fail(env.REFUSED, reason, message)


def team_ratings(
    store: FootballStore,
    *,
    fixture_id: int | None = None,
    competition_id: int | None = None,
    season: int | None = None,
    team_id: int | None = None,
    include=DEFAULT_INCLUDE,
    post_match: bool = False,
) -> env.ToolResult:
    """Power & Tempo for a fixture or for a league (optionally one team)."""
    return _team_ratings(store, fixture_id, competition_id, season, team_id, include,
                         post_match, numbers_permitted=True)  # fmt: skip


def team_ratings_qualitative(
    store: FootballStore,
    *,
    fixture_id: int | None = None,
    competition_id: int | None = None,
    season: int | None = None,
    team_id: int | None = None,
    include=DEFAULT_INCLUDE,
    post_match: bool = False,
) -> env.ToolResult:
    """The words-only variant, registered by a trusted caller instead of
    :func:`team_ratings` (for example in a State C conversation, O1). The choice is
    made by which function is registered, never by a model-supplied argument."""
    return _team_ratings(store, fixture_id, competition_id, season, team_id, include,
                         post_match, numbers_permitted=False)  # fmt: skip


def _team_ratings(store, fixture_id, competition_id, season, team_id, include, post_match,
                  *, numbers_permitted: bool) -> env.ToolResult:  # fmt: skip
    inc = tuple(include or ())
    if not inc or any(i not in INCLUDE for i in inc):
        return _bad("invalid_parameter", f"include must be drawn from {list(INCLUDE)}")
    if (fixture_id is None) == (competition_id is None):
        return _bad("invalid_parameter", "give either fixture_id or competition_id")
    for v in (fixture_id, competition_id, season, team_id):
        if v is not None and (not isinstance(v, int) or isinstance(v, bool)):
            return _bad("invalid_parameter", "identifiers must be integers")
    now = store.now()
    if fixture_id is not None:
        return _fixture(store, fixture_id, inc, now, post_match, numbers_permitted)
    return _league(store, competition_id, season, team_id, inc, now, numbers_permitted)


def _fixture(store, fixture_id, inc, now, post_match, numbers_permitted) -> env.ToolResult:
    with store.read() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
    if row is None or not visible(row):
        return env.fail(env.NOT_FOUND, "fixture_not_found", "No such research fixture.")
    if row.competition_id in gm.UEFA_COMPETITIONS:
        return env.fail(env.UNAVAILABLE, "european_competition", rt.REASONS["european_competition"])
    pre_match = row.kickoff_utc > now
    notes = [CROSS_LEAGUE_NOTE]
    state = None
    profile = None
    if pre_match:
        ctx = research_context(store, fixture_id)
        if ctx.status != env.OK:
            return env.fail(
                env.UNAVAILABLE,
                "research_context_unavailable",
                "There is no valid research context for this fixture, so ratings are not "
                f"discussed here ({ctx.reason}). The Match Lab still shows them.",
            )
        state = ctx.data["state"]
        profile = ctx.data["research_input"].get("statistical_profile")
        cutoff = (
            datetime.fromisoformat(profile["cutoff"])
            if profile and profile.get("available")
            else now
        )
    elif post_match:
        cutoff = row.kickoff_utc  # strictly before kickoff: no in-match information
        notes.append("Post-match analysis: ratings as they stood before kickoff, reconstructed.")
    else:
        return _bad(
            "after_kickoff_not_permitted",
            "This fixture has kicked off; ask explicitly for post-match analysis.",
        )
    numbers = numbers_permitted and state != "C"
    with store.read() as conn:
        snap = rt.read_snapshot(conn, row.competition_id, row.season)
    provenance = "current" if pre_match else "reconstructed"
    lg = rt.league_ratings(snap, cutoff, provenance)
    data: dict = {"mode": "fixture", "fixture_id": fixture_id, "research_state": state,
                  "numbers": numbers}  # fmt: skip
    if "league" in inc:
        data["league"] = _league_view(lg, numbers)
        sealed = (profile or {}).get("identity", {}).get("calculation_digest")
        if numbers and sealed and sealed != lg["provenance"]["calculation_digest"]:
            # the research context's matches differ from this read: never mix two snapshots
            data["league"]["league_outcomes"] = {"available": False,
                                                 "reason": "ratings_inconsistent"}  # fmt: skip
    if "matchup" in inc:
        data["matchup"] = _matchup_part(state, numbers, profile, lg)
    if "history" in inc:
        if numbers:
            data["history"] = {
                side: _history_view(rt.team_history(snap, tid, cutoff))
                for side, tid in (("home", row.home_team_id), ("away", row.away_team_id))
            }
            notes.append(RECONSTRUCTED_NOTE)
        else:
            data["history"] = {"available": False, "reason": "numbers_not_permitted"}
    if "scoring_environments" in inc:
        data["scoring_environments"] = _environments(store, now, numbers)
    if state == "C" or not numbers_permitted:
        notes.append(STATE_C_NOTE)
    else:
        notes.append(STATISTICAL_CONTEXT_NOTE if state != "A" else rt.PROFILE_NOTE)
    if lg["early_season_wording"]:
        notes.append(lg["early_season_wording"])
    return env.ok(data, notes=tuple(notes))


def _matchup_part(state, numbers, profile, lg) -> dict:
    """Matchup quantities only from the State A profile built with the cached payload
    in the research context's read, and only while this response's league calculation
    has the same identity (no mixed values; design §5.4)."""
    if state != "A":
        return {"available": False, "reason": "matchup_requires_state_a_baseline"}
    if not profile or not profile.get("available"):
        return {"available": False,
                "reason": (profile or {}).get("reason") or "ratings_inconsistent"}  # fmt: skip
    if profile["identity"]["calculation_digest"] != lg["provenance"]["calculation_digest"]:
        return {"available": False, "reason": "ratings_inconsistent"}
    if not numbers:
        return {"available": False, "reason": "numbers_not_permitted"}
    return {"available": True, **profile["matchup"]}


def _league(store, competition_id, season, team_id, inc, now, numbers) -> env.ToolResult:
    if not visible_competition(competition_id):
        return env.fail(env.NOT_FOUND, "competition_not_found", "No such research competition.")
    if competition_id in gm.UEFA_COMPETITIONS:
        return env.fail(env.UNAVAILABLE, "european_competition", rt.REASONS["european_competition"])
    if "matchup" in inc:
        return _bad(
            "matchup_requires_state_a_baseline",
            "Matchup figures exist only for a fixture with a valid Goal Model baseline.",
        )
    with store.read() as conn:
        season = season or current_season(conn, competition_id)
        if season is None:
            return env.fail(env.UNAVAILABLE, "no_season", "No season is stored for it.")
        snap = rt.read_snapshot(conn, competition_id, season)
    if team_id is not None and team_id not in snap.season_teams:
        return env.fail(env.NOT_FOUND, "team_not_in_season", rt.REASONS["team_not_in_season"])
    lg = rt.league_ratings(snap, now)
    data: dict = {"mode": "league", "competition_id": competition_id, "season": season,
                  "numbers": numbers}  # fmt: skip
    notes = [CROSS_LEAGUE_NOTE, STATISTICAL_CONTEXT_NOTE if numbers else STATE_C_NOTE]
    if "league" in inc:
        data["league"] = _league_view(lg, numbers)
    if "history" in inc:
        if team_id is None:
            return _bad("invalid_parameter", "history needs a team_id")
        if numbers:
            data["history"] = _history_view(rt.team_history(snap, team_id, now))
            notes.append(RECONSTRUCTED_NOTE)
        else:
            data["history"] = {"available": False, "reason": "numbers_not_permitted"}
    if "scoring_environments" in inc:
        data["scoring_environments"] = _environments(store, now, numbers)
    if lg["early_season_wording"]:
        notes.append(lg["early_season_wording"])
    return env.ok(data, notes=tuple(notes))


def _environments(store, now, numbers) -> dict:
    if not numbers:
        return {"available": False, "reason": "numbers_not_permitted"}
    snaps = []
    with store.read() as conn:  # every league in ONE read (U4)
        for comp in sorted(candidate_competitions()):
            if comp in gm.UEFA_COMPETITIONS:
                continue
            season = current_season(conn, comp)
            if season is not None:
                snaps.append(rt.read_snapshot(conn, comp, season))
    return rt.league_scoring_environments(snaps, now)


# ============================================ existing research: sealed first (R1, D14)
NOT_RECORDED = "not_recorded_at_the_time"


def sealed_ratings(research_input: dict) -> dict:
    """The ratings Lucy was given for an existing run: the sealed profile exactly as
    recorded. Runs sealed before input ``/2``, and State B/C runs, have none: "not
    recorded at the time" - a current value is never back-filled."""
    profile = (research_input or {}).get("statistical_profile")
    if not isinstance(profile, dict):
        return {"provenance": "sealed", "available": False, "reason": NOT_RECORDED,
                "input_version": (research_input or {}).get("input_version")}  # fmt: skip
    # read from a seal, the class is "sealed"; how it was computed at the time is kept
    return {**profile, "provenance": "sealed", "computed_as": profile.get("provenance")}


def attribute(sealed: dict, recomputed: dict) -> list[str]:
    """Component attribution of differences between a sealed profile and a
    recomputation at the same cutoff (addendum B, amendment 1 §5.3). Several components
    are listed together; no single cause is asserted. Empty list: no difference."""
    si, ri = sealed.get("identity") or {}, recomputed.get("identity") or {}
    out = []
    if (si.get("goal_model_version"), si.get("params_hash")) != (
        ri.get("goal_model_version"),
        ri.get("params_hash"),
    ):
        out.append("model_or_parameters")
    for key, name in (("ratings_contract", "ratings_contract"),
                      ("standardisation_contract", "standardisation_contract"),
                      ("descriptor_contract", "descriptor_contract")):  # fmt: skip
        if si.get(key) != ri.get(key):
            out.append(name)
    if si.get("calculation_digest") != ri.get("calculation_digest"):
        out.append("data_drift")
    st, rtm = sealed.get("teams") or {}, recomputed.get("teams") or {}
    raw_equal = all(
        abs((st.get(s) or {}).get(k, 0) - (rtm.get(s) or {}).get(k, 0)) <= 1e-9
        for s in ("home", "away")
        for k in ("raw_power", "raw_tempo")
    )
    scores_equal = all(
        (st.get(s) or {}).get(k) == (rtm.get(s) or {}).get(k)
        or (
            (st.get(s) or {}).get(k) is not None
            and (rtm.get(s) or {}).get(k) is not None
            and abs(st[s][k] - rtm[s][k]) <= 1e-9
        )
        for s in ("home", "away")
        for k in ("power_score", "tempo_score")
    )
    if raw_equal and not scores_equal:
        out.append("league_relative_only")
    display_equal = all(
        (st.get(s) or {}).get("display") == (rtm.get(s) or {}).get("display")
        for s in ("home", "away")
    )
    if not out and raw_equal and scores_equal and not display_equal:
        out.append("formatter_only")
    return out


def reconstruct_at_seal(store: FootballStore, research_input: dict, sealed: dict) -> dict:
    """Team ratings reconstructed at a sealed profile's cutoff from results as currently
    stored (explicit request only), with differences attributed by component. Matchup
    quantities are never reconstructed without the original baseline (D22)."""
    fx = research_input["fixture"]
    with store.read() as conn:
        row = conn.execute(
            select(fixtures.c.season, fixtures.c.home_team_id, fixtures.c.away_team_id).where(
                fixtures.c.id == fx["fixture_id"]
            )
        ).first()
        snap = rt.read_snapshot(conn, fx["competition_id"], row.season)
    cutoff = datetime.fromisoformat(sealed["cutoff"])
    league = rt.league_ratings(snap, cutoff, "reconstructed")
    teams = {}
    for side, tid in (("home", row.home_team_id), ("away", row.away_team_id)):
        t = rt.team(league, tid)
        teams[side] = None if t is None else {k: t[k] for k in rt._PROFILE_TEAM_KEYS}
    components = attribute(sealed, {"identity": rt._identity(league), "teams": teams})
    return {
        "provenance": "reconstructed",
        "cutoff": cutoff,
        "teams": teams,
        "matchup": {"available": False, "reason": "matchup_requires_state_a_baseline"},
        "differences": [{"component": c, "text": ATTRIBUTION_TEXT[c]} for c in components],
    }


ATTRIBUTION_TEXT = {
    "model_or_parameters": "Calculated with a different Goal Model version or parameters.",
    "ratings_contract": "The rating definitions have changed.",
    "standardisation_contract": "The league-relative score method has changed.",
    "descriptor_contract": "The descriptive categories have changed.",
    "data_drift": "The stored results or eligible matches have changed since this research.",
    "league_relative_only": "The teams' ratings are the same; other teams' results changed "
    "their league-relative scores.",
    "formatter_only": "Display formatting changed; the values are the same.",
}


__all__ = [
    "attribute",
    "reconstruct_at_seal",
    "sealed_ratings",
    "team_ratings",
    "team_ratings_qualitative",
]
