"""Power & Tempo ratings service (CP9.5-C3-B; design ``c3a_detailed_design_20261210``).

A pure, read-only presentation layer over Goal Model 1.1. It re-expresses information
already inside the model; it is **not** a predictive model and changes no estimated
goals, probabilities, odds, edge or EV.

* Raw Power = 100*S^2 and raw Tempo = 100*T, with S and T taken verbatim from
  ``goal_model.strength_tempo`` (k_s 12, k_t 96). Raw values alone drive every matchup
  quantity.
* League-relative scores = 50 + 10*(raw - mean)/sd (population sd, equal weights) per
  metric and competition-season at the cutoff. **Presentation only: a score is never an
  input to any calculation in this module or elsewhere.**
* Ranks use unrounded raw values (standard competition ranking, exact-equality ties).
* Matchup quantities exist only alongside a valid State A payload that passes the
  consistency guard; otherwise they are unavailable (never reconstructed).
* History: the team's cumulative season ratings after each of its last matches, each at
  its own cutoff (kickoff + 1 microsecond), standardised against that date's league, with
  an exact split into a team rating effect and a league reference effect. Reconstructed
  from results as currently stored.
* Rounding happens only in :func:`display`.

No storage, no cache, no writes, no provider or API-Football imports.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Connection, select

from diski9.db.schema import competitions, fixtures, teams

from . import goal_model as gm
from .engine import Match, MatchStore

RATINGS_CONTRACT = "diski9.ratings/1"
STANDARDISATION_CONTRACT = "diski9.ratings.std/1"
DESCRIPTOR_CONTRACT = "diski9.ratings.descriptors/1"
DISPLAY_CONTRACT = "diski9.ratings.display/1"

SCORE_MIN_TEAMS = 10  # D17: N >= 10
SPREAD_FLOOR = 1e-9  # D17: sigma > 1e-9 * max(1, |mu|) (numerical guard only)
GUARD_TOLERANCE = 1e-12  # payload consistency guard
HISTORY_N = 5
OBSERVATION_OFFSET = timedelta(microseconds=1)  # D5: "after match X" = kickoff + 1 us
PROVENANCE_CLASSES = ("current", "reconstructed")  # "sealed" is only ever read from a seal

EARLY_SEASON_WORDING = (
    "Early-season ratings: based on limited match data. Ratings may change substantially "
    "as more results become available."
)
LSE_NOTE = (
    "Average goals alone don't set the chance of over or under 2.5 goals in a particular match."
)

# ------------------------------------------------------------- descriptors (P1)
POSITION_BANDS = ((40.0, "well_below"), (45.0, "below"), (55.0, "around"), (60.0, "above"))
POSITION_TOP = "well_above"
POSITION_WORDS = {
    "well_below": "well below the league average",
    "below": "below the league average",
    "around": "around the league average",
    "above": "above the league average",
    "well_above": "well above the league average",
}
POWER_EDGE_BOUNDS = (1.25, 2.0)  # evenly matched < 1.25 <= clear < 2.0 <= strong
TEMPO_EFFECT_BOUNDS = (2.0, 5.0)  # |effect| in percent: negligible < 2 <= modest < 5 <= notable
FIXTURE_TOTAL_BOUNDS = (0.95, 1.05)  # lower < 0.95 <= typical <= 1.05 < higher
SIMILAR_POWER_SCORE = 5.0  # |score difference| below this: similar Power
SIMILAR_TEMPO_EFFECT = 1.0  # |team tempo effect difference| below this (pp): similar Tempo
MOVEMENT_LITTLE = 0.5  # score points
BORDERLINE = {
    "position": 1.0,  # score points
    "power_ratio": 0.03,  # relative
    "tempo_effect": 0.25,  # percentage points
    "fixture_total": 0.005,
}

REASONS = {
    "european_competition": "Power and Tempo are within-league ratings, so they aren't shown "
    "for European competitions.",
    "competition_matches_insufficient": "Power and Tempo appear once this league has "
    f"{gm.COMPETITION_MIN} eligible matches this season.",
    "competition_goals_zero": "Ratings are unavailable: no goals have been recorded yet in "
    "eligible league matches.",
    "team_matches_insufficient": f"A team needs at least {gm.TEAM_MIN} eligible league matches "
    "this season to be rated.",
    "team_not_in_season": "This team is not in this league season.",
    "population_incomplete": "League-relative scores appear once every team has played at least "
    "twice.",
    "population_too_small": f"League-relative scores need at least {SCORE_MIN_TEAMS} rated teams.",
    "invalid_inputs": "League-relative scores are temporarily unavailable.",
    "insufficient_spread": "League-relative scores are temporarily unavailable.",
    "matchup_requires_state_a_baseline": "Matchup figures need the Diski 9 Goal Model estimate "
    "for this fixture, which isn't available.",
    "ratings_inconsistent": "Statistics updating: matchup figures will reappear after the next "
    "recalculation.",
}


# ===================================================================== display
def _half_up(value: float, places: int) -> Decimal:
    q = Decimal(1).scaleb(-places)
    return Decimal(repr(float(value))).quantize(q, rounding=ROUND_HALF_UP)


def _fixed(value: float, places: int) -> str:
    d = _half_up(value, places)
    return format(abs(d) if d == 0 else d, "f")  # never "-0.0"


def _signed_fixed(value: float, places: int) -> str:
    text = _fixed(value, places)
    return text if text.startswith("-") or not any(c in "123456789" for c in text) else f"+{text}"


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def display(value, kind: str) -> str | None:
    """The ONE formatter (``diski9.ratings.display/1``). Half-up on the shortest decimal
    representation. ``rank`` takes ``(rank, n, tied)``."""
    if value is None:
        return None
    if kind == "rank":
        rank, n, tied = value
        return f"{'=' if tied else ''}{_ordinal(rank)} of {n}"
    if kind == "score":
        return _fixed(value, 1)
    if kind == "score_change":
        return _signed_fixed(value, 1)
    if kind in ("raw_power", "raw_tempo", "population_power"):
        return _fixed(value, 1)
    if kind == "population_tempo":
        return _fixed(value, 2)
    if kind == "tempo_effect_pct":
        return _signed_fixed(value, 1) + "%"
    if kind == "ratio":
        return _fixed(value, 2) + "×"
    if kind == "multiplier":
        return _fixed(value, 3)
    if kind in ("goals_per_match", "goals"):
        return _fixed(value, 2)
    raise ValueError(f"unknown display kind {kind!r}")


# ============================================================ descriptors
def _near(x: float, bounds: Iterable[float], margin: float, relative: bool = False) -> bool:
    return any(abs(x / b - 1) <= margin if relative else abs(x - b) <= margin for b in bounds)


def position_descriptor(score: float | None) -> dict | None:
    if score is None:
        return None
    category = POSITION_TOP
    for bound, name in POSITION_BANDS:
        if score < bound:
            category = name
            break
    bounds = [b for b, _ in POSITION_BANDS]
    return {"category": category, "borderline": _near(score, bounds, BORDERLINE["position"])}


def power_difference_descriptor(power_ratio: float) -> dict:
    """Venue-free model-derived Power advantage. ``favoured`` names the side with the
    higher raw Power (None when evenly matched)."""
    r = max(power_ratio, 1 / power_ratio)
    lo, hi = POWER_EDGE_BOUNDS
    category = "evenly_matched" if r < lo else "clear_power_edge" if r < hi else "strong_power_edge"
    favoured = None
    if category != "evenly_matched":
        favoured = "home" if power_ratio > 1 else "away"
    return {
        "category": category,
        "favoured": favoured,
        "stronger_ratio": r,
        "borderline": _near(r, POWER_EDGE_BOUNDS, BORDERLINE["power_ratio"], relative=True),
    }


def tempo_effect_descriptor(effect_pct: float) -> dict:
    """Category on the ABSOLUTE effect; direction kept separately (P1)."""
    a = abs(effect_pct)
    lo, hi = TEMPO_EFFECT_BOUNDS
    category = "negligible" if a < lo else "modest" if a < hi else "notable"
    direction = "increase" if effect_pct > 0 else "decrease" if effect_pct < 0 else "none"
    return {
        "category": category,
        "direction": direction,
        "borderline": _near(a, TEMPO_EFFECT_BOUNDS, BORDERLINE["tempo_effect"]),
    }


def fixture_total_descriptor(ratio: float) -> dict:
    lo, hi = FIXTURE_TOTAL_BOUNDS
    category = "lower_scoring" if ratio < lo else "higher_scoring" if ratio > hi else "typical"
    return {
        "category": category,
        "borderline": _near(ratio, FIXTURE_TOTAL_BOUNDS, BORDERLINE["fixture_total"]),
    }


def similar_power(score_a: float, score_b: float) -> bool:
    return abs(score_a - score_b) < SIMILAR_POWER_SCORE


def similar_tempo(effect_a_pct: float, effect_b_pct: float) -> bool:
    return abs(effect_a_pct - effect_b_pct) < SIMILAR_TEMPO_EFFECT


def tempo_text(tempo_score: float | None, team_tempo_effect_pct: float) -> str:
    """A Tempo position word is NEVER emitted without the effect category (P1)."""
    eff = tempo_effect_descriptor(team_tempo_effect_pct)
    prep = "on" if eff["category"] == "negligible" else "in"
    pct = display(team_tempo_effect_pct, "tempo_effect_pct")
    effect = f"{_effect_words(eff)} {prep} goals ({pct})"
    if tempo_score is None:
        return f"Tempo has a {effect}"
    pos = POSITION_WORDS[position_descriptor(tempo_score)["category"]]
    return f"Tempo {pos}, with a {effect}"


def _effect_words(eff: dict) -> str:
    if eff["category"] == "negligible":
        return "negligible effect"
    return f"{eff['category']} {eff['direction']}"


def movement_category(team_effect: float, league_effect: float) -> str:
    total = team_effect + league_effect
    if abs(team_effect) < MOVEMENT_LITTLE and abs(league_effect) < MOVEMENT_LITTLE:
        return "little_change"
    if abs(team_effect) < MOVEMENT_LITTLE:
        return "mostly_league"
    if abs(total) < MOVEMENT_LITTLE:
        return "rating_moved_score_steady"
    if (total > 0) == (team_effect > 0):
        return "same_direction"
    return "rating_up_score_down" if team_effect > 0 else "rating_down_score_up"


MOVEMENT_TEXT = {
    "little_change": "Little change.",
    "mostly_league": "Mostly league movement: the team's own rating barely changed.",
    "rating_moved_score_steady": (
        "Rating {dir}, but its league-relative score barely changed because the league moved."
    ),
    "same_direction": "Rating {dir} and its league-relative score {sdir}.",
    "rating_up_score_down": (
        "Rating improved, but the rest of the league moved, so its league-relative score dipped."
    ),
    "rating_down_score_up": (
        "Rating fell, but its league-relative score rose because the league moved."
    ),
}


def movement_text(team_effect: float, league_effect: float) -> str:
    cat = movement_category(team_effect, league_effect)
    total = team_effect + league_effect
    return MOVEMENT_TEXT[cat].format(
        dir="improved" if team_effect > 0 else "fell", sdir="rose" if total > 0 else "fell"
    )


# =============================================================== mathematics
def raw_ratings(rec: gm.TeamRecord, H: float, A: float) -> dict:
    """Goal Model 1.1 factors verbatim, plus raw Power and raw Tempo (full precision)."""
    s, t, f = gm.strength_tempo(rec, H, A)
    return {
        "attack_strength_k_s": f[0],
        "defence_strength_k_s": f[1],
        "attack_tempo_k_t": f[2],
        "defence_tempo_k_t": f[3],
        "strength": s,
        "tempo": t,
        "raw_power": 100 * s * s,
        "raw_tempo": 100 * t,
        "team_tempo_effect_pct": 100 * (t - 1),
    }


def standardise(values: dict[int, float], members: int) -> dict:
    """D16/D17 for ONE metric. ``values`` maps team id -> raw value for the rated teams;
    ``members`` is the season list size M. Returns availability, reason, n, m, mean, sd
    and scores (None when unavailable: never 50, NaN or infinity)."""
    n = len(values)
    out = {"available": False, "reason": None, "n": n, "m": members, "mean": None, "sd": None}
    out["scores"] = None
    if n < members:
        out["reason"] = "population_incomplete"
        return out
    if n < SCORE_MIN_TEAMS:
        out["reason"] = "population_too_small"
        return out
    xs = [values[k] for k in sorted(values)]
    if not all(math.isfinite(x) and x > 0 for x in xs):
        out["reason"] = "invalid_inputs"
        out["invalid_team_ids"] = sorted(
            k for k, x in values.items() if not (math.isfinite(x) and x > 0)
        )
        return out
    mu = math.fsum(xs) / n
    sd = math.sqrt(math.fsum((x - mu) ** 2 for x in xs) / n)
    out.update(mean=mu, sd=sd)
    if not sd > SPREAD_FLOOR * max(1.0, abs(mu)):
        out["reason"] = "insufficient_spread"
        return out
    out["available"] = True
    out["scores"] = {k: 50 + 10 * ((values[k] - mu) / sd) for k in sorted(values)}
    return out


def competition_ranks(values: dict[int, float]) -> dict[int, tuple[int, bool]]:
    """Standard competition ranking ("1224"), descending, on unrounded values; exact
    equality ties. Returns team id -> (rank, tied)."""
    ordered = sorted(values.values(), reverse=True)
    out = {}
    for k, v in values.items():
        rank = 1 + sum(1 for o in ordered if o > v)
        out[k] = (rank, sum(1 for o in ordered if o == v) > 1)
    return out


def decomposition(x0: float, mu0: float, sd0: float, x1: float, mu1: float, sd1: float):
    """D20, fixed convention: team = 10*(x1 - x0)/sd1; league = the remainder of the score
    change, 10*[(x0 - mu1)/sd1 - (x0 - mu0)/sd0]."""
    team = 10 * (x1 - x0) / sd1
    league = 10 * ((x0 - mu1) / sd1 - (x0 - mu0) / sd0)
    return team, league


# ================================================================ snapshot
@dataclass
class RatingsSnapshot:
    """Every input for one competition-season, read once. ``rows`` are all fixtures as
    read (any status, for the source digest); ``store`` holds the final matches."""

    competition_id: int
    season: int
    competition: str | None
    store: MatchStore
    season_teams: frozenset[int]
    rows: tuple = field(default=())

    @classmethod
    def from_matches(
        cls,
        competition_id: int,
        season: int,
        matches: list[Match],
        team_names: dict[int, str],
        *,
        competition: str | None = None,
        season_teams: Iterable[int] | None = None,
        unplayed: Iterable[tuple] = (),
    ) -> RatingsSnapshot:
        """Build from in-memory matches (tests and golden fixtures). ``season_teams``
        defaults to the teams of the eligible matches; ``unplayed`` adds schedule rows
        (fixture_id, kickoff, home, away) that count towards the season list."""
        own = [m for m in matches if m.competition_id == competition_id and m.season == season]
        store = MatchStore.from_matches(own, team_names, {competition_id: competition or ""})
        unplayed = tuple(unplayed)
        if season_teams is None:
            teams_ = {t for m in own if m.stats_eligible for t in (m.home_id, m.away_id)}
            teams_ |= {t for u in unplayed for t in (u[2], u[3])}
        else:
            teams_ = set(season_teams)
        rows = tuple(
            [
                (
                    m.fixture_id,
                    m.kickoff.isoformat(),
                    m.home_id,
                    m.away_id,
                    m.home_goals,
                    m.away_goals,
                    True,
                    m.stats_eligible,
                    m.venue_classification,
                    m.status,
                )
                for m in own
            ]
            + [
                (u[0], u[1].isoformat(), u[2], u[3], None, None, False, True, None, "NS")
                for u in unplayed
            ]
        )
        return cls(
            competition_id, season, competition, store, frozenset(teams_), tuple(sorted(rows))
        )


def read_snapshot(conn: Connection, competition_id: int, season: int) -> RatingsSnapshot:
    """Read one competition-season from the football store. The caller runs this, and any
    cached-payload read for the same response, inside ONE read transaction (design §5.4)."""
    rows = conn.execute(
        select(
            fixtures.c.id,
            fixtures.c.kickoff_utc,
            fixtures.c.home_team_id,
            fixtures.c.away_team_id,
            fixtures.c.ft_home,
            fixtures.c.ft_away,
            fixtures.c.is_final,
            fixtures.c.stats_exclusion_reason,
            fixtures.c.venue_classification,
            fixtures.c.status_short,
            fixtures.c.round_name,
            fixtures.c.venue_name,
            fixtures.c.content_hash,
        )
        .where(fixtures.c.competition_id == competition_id, fixtures.c.season == season)
        .order_by(fixtures.c.kickoff_utc, fixtures.c.id)
    ).all()
    ids = {t for r in rows for t in (r.home_team_id, r.away_team_id)}
    names = dict(conn.execute(select(teams.c.id, teams.c.name).where(teams.c.id.in_(ids))).all())
    comp = conn.execute(
        select(competitions.c.name).where(competitions.c.id == competition_id)
    ).scalar()
    matches = [
        Match(
            r.id,
            r.kickoff_utc,
            competition_id,
            season,
            r.home_team_id,
            r.away_team_id,
            r.ft_home,
            r.ft_away,
            r.venue_classification,
            r.stats_exclusion_reason is None,
            r.round_name,
            r.venue_name,
            r.status_short,
            r.content_hash,
        )
        for r in rows
        if r.is_final
    ]
    store = MatchStore.from_matches(matches, names, {competition_id: comp or ""})
    season_teams = {  # MatchStore's rule: eligible or not yet final (schedule only)
        t
        for r in rows
        if r.stats_exclusion_reason is None or not r.is_final
        for t in (r.home_team_id, r.away_team_id)
    }
    source = tuple(
        (
            r.id,
            r.kickoff_utc.isoformat(),
            r.home_team_id,
            r.away_team_id,
            r.ft_home,
            r.ft_away,
            bool(r.is_final),
            r.stats_exclusion_reason is None,
            r.venue_classification,
            r.status_short,
        )
        for r in rows
    )
    return RatingsSnapshot(competition_id, season, comp, store, frozenset(season_teams), source)


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


# ================================================ league outcome statistics (CP9.6-A)
def _whole_pct(k: int, n: int) -> int:
    """k/n as a whole-number percentage, half-up, in exact integer arithmetic."""
    return (200 * k + n) // (2 * n)


def league_outcomes(current: list, competition_id: int) -> dict:
    """Home win / draw / away win over ``current``, the same eligible league matches
    before the cutoff that produce the league goals figure, through the Goal Model's own
    ``league_frequencies`` (one implementation, minimum ``COMPETITION_MIN``). Counts are
    exact; whole-number percentages are rounded independently (never rebalanced, so they
    can total 99 or 101). Descriptive league context, never a probability for a match."""
    n = len(current)
    out: dict = {"available": False, "reason": None, "matches": n,
                 "minimum": gm.COMPETITION_MIN}  # fmt: skip
    if competition_id in gm.UEFA_COMPETITIONS:
        out["reason"] = "european_competition"
        return out
    freq = gm.league_frequencies(current)
    if freq is None:
        out["reason"] = "competition_matches_insufficient"
        return out
    counts = {k: round(freq[k] * n) for k in ("home", "draw", "away")}
    out.update(
        available=True,
        counts=counts,
        home=freq["home"],
        draw=freq["draw"],
        away=freq["away"],
        percent={k: _whole_pct(c, n) for k, c in counts.items()},
    )
    return out


# =========================================================== league ratings
def league_ratings(snap: RatingsSnapshot, cutoff: datetime, provenance: str = "current") -> dict:
    """Ratings, scores, ranks and availability for one competition-season at ``cutoff``."""
    if provenance not in PROVENANCE_CLASSES:
        raise ValueError(f"provenance must be one of {PROVENANCE_CLASSES}")
    comp, season, store = snap.competition_id, snap.season, snap.store
    names = store.team_names
    current = store.league_matches(comp, season, cutoff)
    counts: dict[int, int] = {}
    records: dict[int, gm.TeamRecord] = {}
    for t in sorted(snap.season_teams):
        rec = gm.TeamRecord.of(
            store.team_window(t, cutoff, None, 10_000, competition_id=comp, season=season)
        )
        records[t], counts[t] = rec, rec.played
    eligible = [m for m in store.by_comp_season.get((comp, season), []) if m.kickoff < cutoff]
    out: dict = {
        "competition_id": comp,
        "competition": snap.competition,
        "season": season,
        "season_label": f"{season}/{str(season + 1)[-2:]}",
        "cutoff": cutoff,
        "league_early_season": bool(counts) and min(counts.values()) < gm.EARLY_SEASON_MATCHES,
        "early_season_wording": None,
    }
    if out["league_early_season"]:
        out["early_season_wording"] = EARLY_SEASON_WORDING
    # league rates (L1: the Goal Model's own function, no second implementation)
    n, hg, ag = len(current), sum(m.home_goals for m in current), sum(m.away_goals for m in current)
    lr = None if comp in gm.UEFA_COMPETITIONS else gm.league_rates(current)
    if comp in gm.UEFA_COMPETITIONS:
        lr_reason = "european_competition"
    elif lr is None:
        lr_reason = (
            "competition_matches_insufficient"
            if n < gm.COMPETITION_MIN
            else "competition_goals_zero"
        )
    else:
        lr_reason = None
    league = {
        "available": lr is not None,
        "reason": lr_reason,
        "matches": n,
        "home_goals": hg,
        "away_goals": ag,
        "home_rate": lr.home if lr else None,
        "away_rate": lr.away if lr else None,
        "league_scoring_baseline": (lr.home + lr.away) if lr else None,
    }
    league["display"] = {
        "league_scoring_baseline": display(league["league_scoring_baseline"], "goals_per_match"),
        "home_rate": display(league["home_rate"], "goals_per_match"),
        "away_rate": display(league["away_rate"], "goals_per_match"),
    }
    league["note"] = LSE_NOTE
    out["league_rates"] = league
    # CP9.6-A: home win / draw / away win over the SAME ``current`` list. A sibling key,
    # never inside ``league_rates`` (its ``display`` is copied into the sealed profile).
    out["outcomes"] = league_outcomes(current, comp)
    out["ratings_available"] = lr is not None
    out["ratings_reason"] = lr_reason
    rated: dict[int, dict] = {}
    not_rated = []
    if lr is not None:
        for t in sorted(snap.season_teams):
            if counts[t] < gm.TEAM_MIN:
                not_rated.append(
                    {
                        "team_id": t,
                        "team_name": names.get(t),
                        "played": counts[t],
                        "reason": "team_matches_insufficient",
                    }
                )
                continue
            rec = records[t]
            rated[t] = {
                "team_id": t,
                "team_name": names.get(t),
                "played": rec.played,
                "home_played": rec.home_played,
                "away_played": rec.away_played,
                "early_season": rec.played < gm.EARLY_SEASON_MATCHES,
                **raw_ratings(rec, lr.home, lr.away),
            }
    members = len(snap.season_teams)
    std = {}
    for metric, key in (("power", "raw_power"), ("tempo", "raw_tempo")):
        s = standardise({t: r[key] for t, r in rated.items()}, members)
        if lr is None:
            s.update(reason=lr_reason, available=False)
        std[metric] = s
        ranks = competition_ranks({t: r[key] for t, r in rated.items()})
        for t, r in rated.items():
            r[f"{metric}_score"] = s["scores"][t] if s["available"] else None
            rank, tied = ranks[t]
            r[f"{metric}_rank"] = rank
            r[f"{metric}_rank_tied"] = tied
    members_n = len(snap.season_teams)

    def rank_text(rank: int, tied: bool) -> str:
        # ranks always describe the rated teams; say so when not every team is rated
        text = display((rank, len(rated), tied), "rank")
        return text if len(rated) == members_n else f"{text} rated"

    for r in rated.values():
        r["display"] = {
            "raw_power": display(r["raw_power"], "raw_power"),
            "raw_tempo": display(r["raw_tempo"], "raw_tempo"),
            "team_tempo_effect_pct": display(r["team_tempo_effect_pct"], "tempo_effect_pct"),
            "power_score": display(r["power_score"], "score"),
            "tempo_score": display(r["tempo_score"], "score"),
            "power_rank": rank_text(r["power_rank"], r["power_rank_tied"]),
            "tempo_rank": rank_text(r["tempo_rank"], r["tempo_rank_tied"]),
        }
        r["descriptors"] = {
            "power_position": position_descriptor(r["power_score"]),
            "tempo_position": position_descriptor(r["tempo_score"]),
            "tempo_effect": tempo_effect_descriptor(r["team_tempo_effect_pct"]),
        }
        r["tempo_text"] = tempo_text(r["tempo_score"], r["team_tempo_effect_pct"])
    out["population"] = {
        "members_m": members,
        "rated_n": len(rated),
        "rank_population": "rated_teams",
    }
    out["standardisation"] = {
        metric: {
            **{k: v for k, v in s.items() if k != "scores"},
            "display": {
                "mean": display(s["mean"], f"population_{metric}"),
                "sd": display(s["sd"], f"population_{metric}"),
            },
        }
        for metric, s in std.items()
    }
    out["teams"] = [rated[t] for t in sorted(rated)]
    out["not_rated"] = not_rated
    # identity (design §2.10): effective inputs only; source digest is diagnostics only
    calc = {
        "matches": [
            (
                m.fixture_id,
                m.kickoff.isoformat(),
                m.home_id,
                m.away_id,
                m.home_goals,
                m.away_goals,
                m.venue_classification,
                m.stats_eligible,
            )
            for m in sorted(eligible, key=lambda m: m.fixture_id)
        ],
        "population": [(t, counts[t], t in rated) for t in sorted(snap.season_teams)],
    }
    calculation_digest = _digest(calc)
    ident = {
        "calculation_digest": calculation_digest,
        "goal_model_version": gm.GOAL_MODEL_VERSION,
        "params_hash": gm.params_hash(),
        "ratings_contract": RATINGS_CONTRACT,
        "standardisation_contract": STANDARDISATION_CONTRACT,
        "cutoff": cutoff.isoformat(),
    }
    out["provenance"] = {
        "class": provenance,
        "cutoff": cutoff,
        **{k: v for k, v in ident.items() if k != "cutoff"},
        "descriptor_contract": DESCRIPTOR_CONTRACT,
        "display_contract": DISPLAY_CONTRACT,
        "source_digest": _digest(list(snap.rows)),
        "rating_id": "ptr1:" + _digest(ident)[:32],
    }
    return out


def team(league: dict, team_id: int) -> dict | None:
    return next((t for t in league["teams"] if t["team_id"] == team_id), None)


# ================================================================== matchup
def _payload_team(gb: dict, side: str) -> dict:
    return gb[f"{side}_team"]


def matchup(league: dict, home_id: int, away_id: int, payload: dict | None) -> dict:
    """State A matchup quantities, from raw values only, guarded against the cached
    payload (design §5.4). Without a valid State A payload: unavailable, never
    reconstructed from standalone ratings (D22)."""
    base = {"home_team_id": home_id, "away_team_id": away_id}
    gb = (payload or {}).get("goal_model") or {}
    if not gb.get("available"):
        return {**base, "available": False, "reason": "matchup_requires_state_a_baseline"}
    h, a = team(league, home_id), team(league, away_id)
    lr = league["league_rates"]
    checks: list[tuple[str, float, float]] = []
    if h is None or a is None or not lr["available"]:
        return {**base, "available": False, "reason": "ratings_inconsistent", "consistency": None}
    H, A = lr["home_rate"], lr["away_rate"]
    pl = gb["league"]
    checks += [
        ("H", H, pl["home"]),
        ("A", A, pl["away"]),
        ("matches", lr["matches"], pl["current_matches"]),
    ]
    for side, t in (("home", h), ("away", a)):
        pt = _payload_team(gb, side)
        for k in (
            "attack_strength_k_s",
            "defence_strength_k_s",
            "attack_tempo_k_t",
            "defence_tempo_k_t",
            "strength",
            "tempo",
        ):
            checks.append((f"{side}.{k}", t[k], pt[k]))
    r = h["strength"] / a["strength"]
    mult = h["tempo"] * a["tempo"]
    lh_fresh, la_fresh = H * r * mult, A / r * mult
    lh, la = gb["lambda_home"], gb["lambda_away"]
    checks += [("lambda_home", lh_fresh, lh), ("lambda_away", la_fresh, la)]
    power_ratio = h["raw_power"] / a["raw_power"]
    dominance = (H / A) * power_ratio
    stm = (H * r + A / r) / (H + A)
    ftl = (lh + la) / (H + A)
    checks += [
        ("dominance_venue=lambda_ratio", dominance, lh / la),
        ("tempo_multiplier=sqrt(lh*la/(H*A))", mult, math.sqrt(lh * la / (H * A))),
        ("fixture_total_vs_league=identity", ftl, mult * stm),
    ]
    errors = [abs(x - y) for _, x, y in checks]
    try:  # compare instants, not strings: equal times may be written differently
        cutoff_ok = datetime.fromisoformat(str(payload.get("cutoff"))) == league["cutoff"]
    except (TypeError, ValueError):
        cutoff_ok = False
    consistency = {
        "checks": [c[0] for c in checks] + ["cutoff"],
        "max_abs_error": max(errors),
        "cutoff_equal": cutoff_ok,
    }
    if max(errors) > GUARD_TOLERANCE or not cutoff_ok:
        return {
            **base,
            "available": False,
            "reason": "ratings_inconsistent",
            "consistency": consistency,
        }
    out = {
        **base,
        "available": True,
        "reason": None,
        "power_ratio": power_ratio,
        "power_ratio_pct": 100 * (power_ratio - 1),
        "venue_ratio": H / A,
        "dominance_venue": dominance,
        "dominance_venue_pct": 100 * (dominance - 1),
        "matchup_tempo_multiplier": mult,
        "matchup_tempo_effect_pct": 100 * (mult - 1),
        "strength_total_multiplier": stm,
        "strength_total_minimum_ratio": math.sqrt(A / H),
        "lambda_home": lh,
        "lambda_away": la,
        "lambda_total": lh + la,
        "fixture_total_vs_league": ftl,
        "consistency": consistency,
    }
    out["display"] = {
        "power_ratio": display(power_ratio, "ratio"),
        "venue_ratio": display(H / A, "ratio"),
        "dominance_venue": display(dominance, "ratio"),
        "matchup_tempo_multiplier": display(mult, "multiplier"),
        "matchup_tempo_effect_pct": display(out["matchup_tempo_effect_pct"], "tempo_effect_pct"),
        "strength_total_multiplier": display(stm, "multiplier"),
        "lambda_home": display(lh, "goals"),
        "lambda_away": display(la, "goals"),
        "lambda_total": display(lh + la, "goals"),
        "fixture_total_vs_league": display(ftl, "ratio"),
    }
    out["descriptors"] = {
        "power_difference": power_difference_descriptor(power_ratio),
        "matchup_tempo_effect": tempo_effect_descriptor(out["matchup_tempo_effect_pct"]),
        "fixture_total": fixture_total_descriptor(ftl),
    }
    out["summary_sentences"] = summary_sentences(
        out, h["team_name"], a["team_name"], lr["league_scoring_baseline"]
    )
    return out


def summary_sentences(m: dict, home: str, away: str, lse: float) -> list[str]:
    """Deterministic descriptive sentences (design §4.2). Never recommendations."""
    d = m["descriptors"]
    pdx = d["power_difference"]
    near_lo = abs(pdx["stronger_ratio"] / POWER_EDGE_BOUNDS[0] - 1) <= BORDERLINE["power_ratio"]
    out = []
    if pdx["category"] == "evenly_matched":
        s = "The teams are evenly matched on Power"
        s += ", close to a clear model-derived Power edge." if pdx["borderline"] else "."
    else:
        fav = home if pdx["favoured"] == "home" else away
        size = "clear" if pdx["category"] == "clear_power_edge" else "strong"
        s = f"{fav} has a {size} model-derived Power edge before venue"
        if not pdx["borderline"]:
            s += "."
        elif size == "clear":
            s += ", close to evenly matched." if near_lo else ", close to a strong Power edge."
        else:
            s += ", close to a clear Power edge."
    out.append(s)
    dv = m["dominance_venue"]
    power_side = pdx["favoured"]
    venue_side = "home" if dv > 1 else "away" if dv < 1 else None
    if venue_side and (power_side is None or venue_side != power_side):
        x, y, ratio = (home, away, dv) if venue_side == "home" else (away, home, 1 / dv)
        out.append(
            f"With venue taken into account, the model expects {x} to score "
            f"{display(ratio, 'ratio')} as many goals as {y}."
        )
    te = d["matchup_tempo_effect"]
    eff = display(m["matchup_tempo_effect_pct"], "tempo_effect_pct")
    word = "negligible" if te["category"] == "negligible" else _effect_words(te)
    if word != "negligible":
        word = "a " + word
    out.append(
        f"The combined Tempo effect is {word} ({eff} goals for both teams compared with "
        "neutral Tempo)."
    )
    ft = d["fixture_total"]
    words = {
        "typical": "typical",
        "higher_scoring": "higher-scoring",
        "lower_scoring": "lower-scoring",
    }
    if ft["borderline"]:
        side = "higher-scoring" if m["fixture_total_vs_league"] > 1 else "lower-scoring"
        lead = f"a match on the border of typical and {side}"
    else:
        lead = f"a {words[ft['category']]} match"
    s = (
        f"The model expects {lead} for this league "
        f"({display(m['fixture_total_vs_league'], 'ratio')} the league average of "
        f"{display(lse, 'goals_per_match')} goals)"
    )
    if ft["category"] != "typical" and abs(m["strength_total_multiplier"] - 1) > abs(
        m["matchup_tempo_multiplier"] - 1
    ):
        s += ", mainly because of the Power imbalance, not Tempo"
    out.append(s + ".")
    return out


# ================================================================== history
def team_history(snap: RatingsSnapshot, team_id: int, before: datetime, n: int = HISTORY_N) -> dict:
    """The team's ratings after each of its last ``n`` eligible league matches of this
    season that kicked off before ``before`` (reconstructed; design §2.11, §3.5)."""
    comp, season = snap.competition_id, snap.season
    if team_id not in snap.season_teams:
        return {
            "team_id": team_id,
            "available": False,
            "reason": "team_not_in_season",
            "points": [],
        }
    window = snap.store.team_window(
        team_id, before, None, n + 1, competition_id=comp, season=season
    )
    window = list(reversed(window))  # oldest first; one extra for the oldest change
    cache: dict[datetime, dict] = {}
    points = []
    prev = None
    for tm in window:
        cutoff = tm.match.kickoff + OBSERVATION_OFFSET
        if cutoff not in cache:
            cache[cutoff] = league_ratings(snap, cutoff, "reconstructed")
        lg = cache[cutoff]
        t = team(lg, team_id)
        m = tm.match
        p = {
            "fixture_id": m.fixture_id,
            "kickoff": m.kickoff,
            "opponent_id": tm.opponent_id,
            "opponent": snap.store.team_names.get(tm.opponent_id),
            "venue": "neutral"
            if m.venue_classification == "neutral"
            else ("home" if tm.is_home else "away"),
            "score": f"{tm.goals_for}–{tm.goals_against}",
            "result": tm.result,
            "cutoff": cutoff,
            "league_early_season": lg["league_early_season"],
            "rated_n": lg["population"]["rated_n"],
            "change": None,
        }
        if not lg["ratings_available"]:
            p["status"] = "league_not_yet_rated"
        elif t is None:
            p["status"] = "team_not_yet_rated"
        else:
            p["status"] = (
                "rated"
                if t["power_score"] is not None and t["tempo_score"] is not None
                else "scores_unavailable"
            )
            for k in (
                "raw_power",
                "raw_tempo",
                "team_tempo_effect_pct",
                "power_score",
                "tempo_score",
                "power_rank",
                "tempo_rank",
            ):
                p[k] = t[k]
            p["display"] = dict(t["display"])
            if prev is not None:
                p["change"] = _change(prev, t, cache[prev["cutoff"]], lg)
        points.append(p)
        if t is not None:
            prev = {**t, "cutoff": cutoff}
    points = points[-n:]
    return {
        "team_id": team_id,
        "team_name": snap.store.team_names.get(team_id),
        "competition_id": comp,
        "season": season,
        "available": True,
        "reason": None,
        "points": points,
        "provenance": {
            "class": "reconstructed",
            "goal_model_version": gm.GOAL_MODEL_VERSION,
            "params_hash": gm.params_hash(),
            "ratings_contract": RATINGS_CONTRACT,
            "standardisation_contract": STANDARDISATION_CONTRACT,
            "label": "Reconstructed from results as currently stored; not "
            "necessarily what was available at the time.",
        },
    }


def _change(t0: dict, t1: dict, lg0: dict, lg1: dict) -> dict:
    """Changes from the previous rated point. Rank changes are new minus old, so a
    positive value means the team moved DOWN the rating ranks (e.g. 9th -> 10th = +1)."""
    c = {
        "raw_power": t1["raw_power"] - t0["raw_power"],
        "raw_tempo": t1["raw_tempo"] - t0["raw_tempo"],
        "team_tempo_effect_pct": t1["team_tempo_effect_pct"] - t0["team_tempo_effect_pct"],
        "power_rank": t1["power_rank"] - t0["power_rank"],
        "tempo_rank": t1["tempo_rank"] - t0["tempo_rank"],
    }
    disp, text = {}, {}
    for metric in ("power", "tempo"):
        s0, s1 = lg0["standardisation"][metric], lg1["standardisation"][metric]
        sc0, sc1 = t0[f"{metric}_score"], t1[f"{metric}_score"]
        if sc0 is None or sc1 is None:
            c[f"{metric}_score"] = c[f"{metric}_team_effect"] = c[f"{metric}_league_effect"] = None
            continue
        x0, x1 = t0[f"raw_{metric}"], t1[f"raw_{metric}"]
        te, le = decomposition(x0, s0["mean"], s0["sd"], x1, s1["mean"], s1["sd"])
        c[f"{metric}_score"] = sc1 - sc0
        c[f"{metric}_team_effect"] = te
        c[f"{metric}_league_effect"] = le
        for k in ("score", "team_effect", "league_effect"):
            disp[f"{metric}_{k}"] = display(c[f"{metric}_{k}"], "score_change")
        text[metric] = {"category": movement_category(te, le), "text": movement_text(te, le)}
    c["display"] = disp
    c["movement"] = text
    return c


# ================================================ League Scoring Environment
def league_scoring_environments(snapshots: Iterable[RatingsSnapshot], cutoff: datetime) -> dict:
    """The cross-league absolute comparison (D26, U4). The caller supplies the eligible
    domestic pool, read in one transaction; UEFA competitions are excluded here.
    Available leagues sorted highest first; unavailable leagues listed with a reason,
    never 0 or omitted."""
    avail, unavail = [], []
    for snap in snapshots:
        if snap.competition_id in gm.UEFA_COMPETITIONS:
            continue
        lg = league_ratings(snap, cutoff)
        lr = lg["league_rates"]
        entry = {
            "competition_id": snap.competition_id,
            "competition": snap.competition,
            "season": snap.season,
            "season_label": lg["season_label"],
            "available": lr["available"],
            "reason": lr["reason"],
            "matches": lr["matches"],
            "home_rate": lr["home_rate"],
            "away_rate": lr["away_rate"],
            "league_scoring_baseline": lr["league_scoring_baseline"],
            "league_early_season": lg["league_early_season"],
            "display": lr["display"],
            "calculation_digest": lg["provenance"]["calculation_digest"],
        }
        (avail if lr["available"] else unavail).append(entry)
    avail.sort(key=lambda e: (-e["league_scoring_baseline"], e["competition_id"]))
    unavail.sort(key=lambda e: e["competition_id"])
    return {
        "cutoff": cutoff,
        "entries": avail + unavail,
        "note": "Scoring environment only: not a ranking of league quality or team strength.",
        "excluded": "European competitions are not included.",
        "reference_line": 2.5,
        "reference_note": LSE_NOTE,
    }


def seasons_of(matches: Iterable[Match]) -> dict[tuple[int, int], list[Match]]:
    """Group matches by (competition, season) (test and tooling helper)."""
    out: dict[tuple[int, int], list[Match]] = defaultdict(list)
    for m in matches:
        out[(m.competition_id, m.season)].append(m)
    return out


# ======================================================= sealed research profile (C3-C)
PROFILE_CONTRACT = "match_research.statistical_profile/1"
PROFILE_NOTE = (
    "This profile re-expresses the baseline's own inputs. It is already reflected in the "
    "estimated goals and is not evidence for an adjustment. Scores are league-relative "
    "positions (50 = league average), not probabilities or proportions. Tempo describes a "
    "scoring environment, not playing speed or style. Power is relative scoring strength, "
    "not a win probability or betting value."
)
# sealed with the input but never shown to the model (design §7.1)
PROFILE_HIDDEN_KEYS = ("identity",)
_PROFILE_TEAM_KEYS = (
    "team_name", "played", "early_season", "raw_power", "raw_tempo", "team_tempo_effect_pct",
    "power_score", "tempo_score", "power_rank", "tempo_rank", "power_rank_tied",
    "tempo_rank_tied", "display", "descriptors", "tempo_text",
)  # fmt: skip
_PROFILE_MATCHUP_KEYS = (
    "power_ratio", "power_ratio_pct", "venue_ratio", "dominance_venue", "dominance_venue_pct",
    "matchup_tempo_multiplier", "matchup_tempo_effect_pct", "strength_total_multiplier",
    "strength_total_minimum_ratio", "fixture_total_vs_league", "display", "descriptors",
    "summary_sentences",
)  # fmt: skip


def _identity(league: dict) -> dict:
    p = league["provenance"]
    return {
        k: p[k]
        for k in ("rating_id", "calculation_digest", "goal_model_version", "params_hash",
                  "ratings_contract", "standardisation_contract", "descriptor_contract",
                  "display_contract")
    }  # fmt: skip


def statistical_profile(league: dict, matchup_: dict, home_id: int, away_id: int) -> dict:
    """The compact State A profile sealed in research input ``/2`` (design §7.1).

    Only from a matchup that passed the consistency guard: otherwise the profile carries
    the reason and no numbers (never mixed values). History and the cross-league list
    are excluded (D7). The identity block is sealed but hidden from the model."""
    base = {"contract": PROFILE_CONTRACT, "provenance": "current", "note": PROFILE_NOTE}
    if not matchup_.get("available"):
        return {**base, "available": False, "reason": matchup_.get("reason"),
                "identity": _identity(league)}  # fmt: skip
    lr = league["league_rates"]
    teams_ = {}
    for side, tid in (("home", home_id), ("away", away_id)):
        t = team(league, tid)
        teams_[side] = {k: t[k] for k in _PROFILE_TEAM_KEYS}
    stdz = league["standardisation"]
    return {
        **base,
        "available": True,
        "reason": None,
        "cutoff": league["cutoff"],
        "league": {
            "competition": league["competition"],
            "season_label": league["season_label"],
            "matches": lr["matches"],
            "home_rate": lr["home_rate"],
            "away_rate": lr["away_rate"],
            "league_scoring_baseline": lr["league_scoring_baseline"],
            "league_scoring_note": LSE_NOTE,
            "display": lr["display"],
            "league_early_season": league["league_early_season"],
            "early_season_wording": league["early_season_wording"],
            "rated_teams": league["population"]["rated_n"],
            "season_teams": league["population"]["members_m"],
            "scores": {
                m: {k: stdz[m][k] for k in ("available", "reason", "mean", "sd", "display")}
                for m in ("power", "tempo")
            },
        },
        "teams": teams_,
        "matchup": {k: matchup_[k] for k in _PROFILE_MATCHUP_KEYS},
        "identity": _identity(league),
    }


def unavailable_profile(reason: str) -> dict:
    """A State A profile that carries only its reason (no numbers, no identity)."""
    return {"contract": PROFILE_CONTRACT, "provenance": "current", "note": PROFILE_NOTE,
            "available": False, "reason": reason}  # fmt: skip


def profile_model_view(profile: dict) -> dict:
    """The profile as shown to the model: the sealed identity block removed."""
    return {k: v for k, v in profile.items() if k not in PROFILE_HIDDEN_KEYS}


# ============================================= qualitative-only view (State C, O1)
def qualitative_team(t: dict) -> dict:
    """Words only, no numbers (State C discussion, O1). The Tempo position is always
    paired with its effect category (P1)."""
    d = t["descriptors"]
    out = {"team_id": t["team_id"], "team_name": t["team_name"]}
    if d["power_position"]:
        out["power"] = "Power " + POSITION_WORDS[d["power_position"]["category"]]
    eff = d["tempo_effect"]
    effect = _effect_words(eff) + (" on" if eff["category"] == "negligible" else " in") + " goals"
    if d["tempo_position"]:
        out["tempo"] = f"Tempo {POSITION_WORDS[d['tempo_position']['category']]}, with a {effect}"
    else:
        out["tempo"] = f"Tempo has a {effect}"
    out["early_season"] = t["early_season"]
    return out
