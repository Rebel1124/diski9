"""The structured-research context of one fixture (CP9.4-A).

A controlled internal service for the research workflow, not a conversational tool.
It maps the stored data onto the accepted CP9.2 structures and calls the unchanged
``match_research.projection.build_research_input`` and ``fingerprint``; it adds no
parallel research format and cannot reach market comparison or EV (CP9.4-B, after
the seal only).

**Baseline (live research baseline, D-A6; CP9.5-D).** The same provider-free State
A/B/C selection the Match Lab uses over the same inputs:

* the cached Engine 3.0 payload of the current engine version (State A when its
  Goal Model prediction is available), never recomputed or refreshed here, and only
  when it belongs to the fixture's current matchup period
  (``db.fixture_history.payload_current``);
* otherwise a reliable fresh **or historical** market-implied fit from the shared
  resolver ``screener.market_baseline.resolve`` (Option 1B identity window, quality,
  kickoff and search safeguards), State B, with its original observation window;
* otherwise State C, with the resolver's reason code (``no_odds`` and
  ``no_reliable_fit`` are genuine; others are disclosed);
* prices that cannot be attributed to the current pairing (``matchup_unverified``) are
  refused, never turned into State C.

Every baseline records its verified matchup (``MatchupProvenance``) under the
``research.stamp/2`` contract: the stamp carries the period's marker when the identity
history starts late (the Your View context stamp format, P8-IDENT).

Baseline conditions: ``valid``; ``stale`` - State A whose competition's fixture data
changed after its cached statistics were last verified (competition-specific, an
intentional difference from the Match Lab's app-wide banner, P9-CP94A-REFINE): usable
and actionable, as in the Match Lab, and disclosed; ``invalid`` - no cached statistics
of the current engine version (the Match Lab does not show such a fixture) or a payload that fails
the baseline contract: no research context; ``unavailable`` - no numerical baseline
(State C), qualitative research and factual statistics only.

Published Weekly Challenge editions keep their own frozen baselines; this service
always uses the live research baseline and says so (CP9.4-C / CP9.7 question).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Connection, and_, exists, func, or_, select

from diski9.api_football.markets import Market
from diski9.db.fixture_history import load as load_history
from diski9.db.fixture_history import payload_current, payload_identity
from diski9.db.schema import fixtures, odds_quotes, screener_results, teams
from diski9.match_research.contracts import (
    MODEL_VERSION_RE,
    PARAMS_HASH_RE,
    Baseline,
    MatchupProvenance,
    ResearchContext,
)
from diski9.match_research.framework import SIDES
from diski9.match_research.projection import (
    FixtureRef,
    Form,
    Freshness,
    HeadToHead,
    InputError,
    Position,
    ScheduleEntry,
    assert_market_free,
    build_research_input,
    fingerprint,
)
from diski9.odds.consensus import load_bookmakers
from diski9.odds.display import display_consensus
from diski9.screener import goal_model as gm
from diski9.screener import market_baseline, ratings
from diski9.screener.engine import ENGINE_VERSION
from diski9.screener.starting_point import starting_point

from . import envelope as env
from .store import (
    EXCLUDED_STATUS_REASONS,
    FINAL_STATUSES,
    UPCOMING_STATUSES,
    FootballStore,
    competition_names,
    coverage_block,
    freshness_block,
    latest_standings,
    visible,
)

SCHEDULE_DAYS = 14
H2H_LIMIT = 6
LIVE_BASELINE = "live_research_baseline"
NO_MARKET_BASELINE = "No reliable market-implied baseline is available."
# neutral State C wording per resolver reason (no prices, bookmakers or payouts)
NEUTRAL_UNAVAILABLE = {
    market_baseline.HISTORY_UNCERTAIN: "No reliable market-implied baseline could be "
    "confirmed from the stored history.",
    market_baseline.SEARCH_LIMIT: "No reliable market-implied baseline was found in the "
    "history searched; older history was not searched.",
}
# Disclosures when stored fixture data in the competition changed after the cached
# statistics were last verified (competition-specific rule, P9-CP94A-REFINE).
STALE_NOTE = {
    "A": "Newer stored fixture data in this competition arrived after the cached "
    "statistics were last verified, so the Goal Model baseline and the form figures may "
    "not reflect it. They remain usable, as in the Match Lab.",
    "B": "Newer stored fixture data in this competition arrived after the cached form and "
    "goal figures were last verified, so they may not reflect it. The market-implied "
    "baseline is unaffected: it follows its own freshness rules.",
    "C": "Newer stored fixture data in this competition arrived after the cached form and "
    "goal figures were last verified, so they may not reflect it.",
}
_FIT_MARKETS = {"1x2": Market.MATCH_RESULT, "btts": Market.BTTS, "ou25": Market.OVER_UNDER_25}


@dataclass(frozen=True)
class _OddsView:  # the two attributes ``market_fit.live_fit`` reads (``app.data.OddsView``)
    markets: dict
    league_has_odds: bool


def cached_payload(conn: Connection, fixture_id: int):
    """The active cached Engine result of the current engine version (the row the
    Match Lab reads through ``screener.cache.cached``), or None."""
    t = screener_results
    return conn.execute(
        select(t.c.payload, t.c.calculated_at, t.c.verified_at).where(
            t.c.fixture_id == fixture_id,
            t.c.basis == "overall",
            t.c.engine_version == ENGINE_VERSION,
            t.c.superseded_at.is_(None),
        )
    ).first()


def _other_version_exists(conn: Connection, fixture_id: int) -> bool:
    t = screener_results
    return conn.execute(
        select(
            exists().where(
                t.c.fixture_id == fixture_id,
                t.c.engine_version != ENGINE_VERSION,
                t.c.superseded_at.is_(None),
            )
        )
    ).scalar()


def statistics_stale(conn: Connection, competition_id: int, verified_at) -> bool:
    """Competition-specific staleness for structured research (P9-CP94A-REFINE): a
    fixture row of the **same competition** changed after this fixture's cached
    statistics were last verified. Deliberately narrower than the Match Lab's app-wide
    banner (``app.data.Snapshot.stale``, which compares all displayed competitions with
    the oldest verified row), so an update in one competition never makes another
    competition's baseline stale. No elapsed-time threshold; the banner is unchanged."""
    updated = conn.execute(
        select(func.max(fixtures.c.updated_at)).where(fixtures.c.competition_id == competition_id)
    ).scalar()
    return bool(verified_at and updated and updated > verified_at)


def live_odds_view(conn: Connection, fixture_id: int, competition_id: int, now) -> _OddsView:
    """The same latest display consensus the Match Lab passes to ``live_fit``."""
    has_odds = conn.execute(
        select(
            exists().where(
                odds_quotes.c.fixture_id == fixtures.c.id,
                fixtures.c.competition_id == competition_id,
            )
        )
    ).scalar()
    markets = display_consensus(conn, fixture_id, now, books=load_bookmakers(conn))
    return _OddsView(markets, bool(has_odds))


def model_provenance(payload: dict) -> tuple[str, str] | None:
    """``(goal_model_version, params_hash)`` recorded in a cached Engine payload's Goal
    Model block - the identity of the model that actually produced the estimate - or
    None when it is missing, malformed, or not the current Goal Model version and its
    parameter hash (``goal_model.params_hash()`` of the current parameters, the
    authoritative expected value). Never filled in from the current constant
    (P9-CP95-GMV-PROVENANCE)."""
    g = payload.get("goal_model") if isinstance(payload, dict) else None
    model = g.get("model") if isinstance(g, dict) else None
    version = model.get("goal_model_version") if isinstance(model, dict) else None
    params = g.get("params_hash") if isinstance(g, dict) else None
    if not (isinstance(version, str) and MODEL_VERSION_RE.match(version)):
        return None
    if not (isinstance(params, str) and PARAMS_HASH_RE.match(params)):
        return None
    if version != gm.GOAL_MODEL_VERSION or params != gm.params_hash():
        return None
    return version, params


def _payload_valid(r: dict) -> bool:
    g = r.get("goal_model") or {}
    if not g.get("available"):
        return True
    eg, probs = g.get("estimated_goals") or {}, g.get("probabilities")
    try:
        return (
            set(eg) >= set(SIDES)
            and all(math.isfinite(float(eg[s])) and float(eg[s]) > 0 for s in SIDES)
            and isinstance(probs, dict)
            and bool(probs)
        )
    except (TypeError, ValueError):
        return False


def _schedule_status(row) -> str:
    s = row.status_short
    if s in FINAL_STATUSES and row.is_final:
        return "played"
    if s in ("PST", "SUSP", "INT"):
        return "postponed"
    if s in EXCLUDED_STATUS_REASONS:
        return EXCLUDED_STATUS_REASONS[s]
    return "scheduled" if s in UPCOMING_STATUSES else "unknown"


def _form(payload: dict, side: str) -> Form:
    matches = ((payload.get("teams") or {}).get(side) or {}).get("form", {}).get("matches") or []
    goals = [tuple(int(x) for x in m["score"].split("-")) for m in matches]
    return Form(
        results=tuple(m["result"] for m in matches),
        goals_for=sum(g[0] for g in goals),
        goals_against=sum(g[1] for g in goals),
        matches=len(matches),
    )


def _names(conn: Connection, ids) -> dict[int, str]:
    return dict(conn.execute(select(teams.c.id, teams.c.name).where(teams.c.id.in_(ids))).all())


def research_context(store: FootballStore, fixture_id: int) -> env.ToolResult:
    """The market-free CP9.2 research input for one upcoming fixture, as of now."""
    if not isinstance(fixture_id, int):
        return env.fail(env.REFUSED, "invalid_parameter", "fixture_id must be an integer")
    now = store.now()
    with store.read() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
        if row is None or not visible(row):
            return env.fail(
                env.NOT_FOUND, "fixture_not_found", "No research-visible fixture has that id."
            )
        if row.status_short in EXCLUDED_STATUS_REASONS:
            return env.fail(
                env.REFUSED,
                f"fixture_{EXCLUDED_STATUS_REASONS[row.status_short]}",
                "Research is only available for a scheduled, upcoming fixture.",
            )
        if row.kickoff_utc <= now or row.status_short not in UPCOMING_STATUSES:
            return env.fail(env.REFUSED, "not_pre_match", "Research is pre-match only.")
        comp = row.competition_id
        coverage = coverage_block(conn, [comp])
        fresh = freshness_block(conn, [comp])
        cached = cached_payload(conn, fixture_id)
        if cached is None:
            invalid = _other_version_exists(conn, fixture_id)
            return env.fail(
                env.UNAVAILABLE,
                "baseline_invalid" if invalid else "statistics_not_cached",
                "The fixture's statistics were calculated with an earlier method; research "
                "waits for the next scheduled recalculation."
                if invalid
                else "No statistics are cached for this fixture yet.",
                data={"baseline_condition": "invalid" if invalid else "unavailable"},
                coverage=coverage,
                freshness=fresh,
            )
        payload = json.loads(cached.payload)
        if not _payload_valid(payload):
            return env.fail(
                env.UNAVAILABLE,
                "baseline_invalid",
                "The cached baseline fails its integrity checks; no research context.",
                data={"baseline_condition": "invalid"},
                coverage=coverage,
                freshness=fresh,
            )
        # CP9.5-D (replaces the temporary P8-IDENT boundary): the cached payload must
        # belong to the fixture's current matchup period - the same identity, and
        # computed or re-verified by a cache refresh within the period
        # (``fixture_history.payload_current``; a return to an earlier pairing is not
        # enough). Otherwise the baseline is invalid until the next scheduled refresh:
        # never relabelled, never replaced by another state.
        hist = load_history(conn, fixture_id)
        if payload_identity(payload) != hist.current or not payload_current(
            payload, hist, cached.verified_at
        ):
            return env.fail(
                env.UNAVAILABLE,
                "baseline_invalid",
                "The cached baseline was calculated for a different matchup or an earlier "
                "pairing of these teams; research waits for the next scheduled recalculation.",
                data={"baseline_condition": "invalid"},
                coverage=coverage,
                freshness=fresh,
            )
        matchup = MatchupProvenance.from_history(hist)
        stale = statistics_stale(conn, comp, cached.verified_at)
        ov = live_odds_view(conn, fixture_id, comp, now)
        resolved = None  # State B/C: the shared resolver's result
        if (payload.get("goal_model") or {}).get("available"):
            r = payload  # State A has priority; no market lookup
        else:
            # the one shared fresh-then-historical resolver (Option 1B identity window,
            # quality, kickoff and search safeguards); no competing resolver
            resolved = market_baseline.resolve(conn, fixture_id, now, view=ov)
            if resolved.reason == market_baseline.MATCHUP_UNVERIFIED:
                return env.fail(
                    env.UNAVAILABLE,
                    "matchup_unverified",
                    "The stored prices for this match cannot be confirmed to belong to the "
                    "current pairing of teams, so no research baseline can be established "
                    "until prices are observed for the current pairing.",
                    data={"baseline_condition": "invalid", "matchup_cause": hist.identity_cause()},
                    coverage=coverage,
                    freshness=fresh,
                )
            r = market_baseline.with_baseline(payload, resolved)
        sp = starting_point(r)
        window_end = None  # State B only
        provenance = None  # State A only
        code = None  # State C only
        if sp is None:
            # the Goal Model's own reason, plus a neutral market statement: the Match
            # Lab's market message names bookmakers and prices, which original research
            # never sees (State C stays qualitative)
            code = resolved.reason if resolved is not None else None
            market_text = NEUTRAL_UNAVAILABLE.get(code, NO_MARKET_BASELINE)
            reasons = [(payload.get("goal_model") or {}).get("message"), market_text]
            cutoff, unavailable = None, " ".join(m for m in reasons if m)
        elif sp["source"] == "model":
            cutoff, unavailable = datetime.fromisoformat(payload["cutoff"]), None
            # State A: the model identity recorded with the estimate (P9-CP95-GMV-PROVENANCE).
            # Missing, malformed or mismatched provenance makes the baseline invalid; it
            # never falls back to State B or C and never takes the current constant.
            prov = model_provenance(payload)
            if prov is None:
                return env.fail(
                    env.UNAVAILABLE,
                    "baseline_invalid",
                    "The cached Goal Model estimate has missing or mismatched model provenance; "
                    "no research context.",
                    data={"baseline_condition": "invalid"},
                    coverage=coverage,
                    freshness=fresh,
                )
            provenance = (*prov, row.id)
        else:
            # the ORIGINAL observation window of the selected fit (P9-CP94A-WINDOW,
            # CP9.5-D): the oldest and newest of OUR retrievals that saw a contributing
            # price, over the markets and groups the accepted fit used - at the
            # reconstructed retrieval for a historical fit, never a later retrieval.
            # Provider update times are not used.
            fms = resolved.markets
            complete = bool(fms) and all(m.seen_oldest and m.seen_latest for m in fms)
            cutoff = min(m.seen_oldest for m in fms) if complete else None
            window_end = max(m.seen_latest for m in fms) if complete else None
            unavailable = None
            if cutoff is None:
                return env.fail(
                    env.UNAVAILABLE,
                    "baseline_invalid",
                    "The market-implied baseline has no complete observation window; no "
                    "research context.",
                    data={"baseline_condition": "invalid"},
                    coverage=coverage,
                    freshness=fresh,
                )
        try:
            baseline = Baseline.from_starting_point(
                sp,
                information_cutoff=cutoff,
                unavailable_reason=unavailable,
                observation_window_end=window_end,
                model_provenance=provenance,
                matchup=matchup,
                unavailable_code=code,
            )
        except (KeyError, TypeError, ValueError):
            return env.fail(
                env.UNAVAILABLE,
                "baseline_invalid",
                "The baseline fails the research contract; no research context.",
                data={"baseline_condition": "invalid"},
                coverage=coverage,
                freshness=fresh,
            )
        state = baseline.state
        condition = (
            "unavailable" if state == "C" else ("stale" if stale and state == "A" else "valid")
        )
        # CP9.5-C3-C: the State A Power & Tempo profile, computed in THIS read transaction
        # from the same store as the cached payload and guarded against it (design c3a
        # §5.4, §7.1). B and C original research carry no ratings (D8, D9).
        profile = None
        if state == "A":
            try:
                snap = ratings.read_snapshot(conn, comp, row.season)
                cut = datetime.fromisoformat(payload["cutoff"])
                league = ratings.league_ratings(snap, cut)
                mu = ratings.matchup(league, row.home_team_id, row.away_team_id, payload)
                profile = ratings.statistical_profile(
                    league, mu, row.home_team_id, row.away_team_id
                )
            except Exception:  # noqa: BLE001 - ratings never block research (D22)
                profile = ratings.unavailable_profile("ratings_unavailable")

        k = row.kickoff_utc
        span = timedelta(days=SCHEDULE_DAYS)
        sides = {"home": row.home_team_id, "away": row.away_team_id}
        nearby = [
            x
            for x in conn.execute(
                select(fixtures).where(
                    or_(*(fixtures.c.home_team_id == t for t in sides.values()),
                        *(fixtures.c.away_team_id == t for t in sides.values())),
                    fixtures.c.kickoff_utc >= k - span,
                    fixtures.c.kickoff_utc <= k + span,
                    fixtures.c.id != row.id,
                )
            ).all()
            if visible(x)
        ]  # fmt: skip
        pair = or_(
            and_(
                fixtures.c.home_team_id == sides["home"], fixtures.c.away_team_id == sides["away"]
            ),
            and_(
                fixtures.c.home_team_id == sides["away"], fixtures.c.away_team_id == sides["home"]
            ),
        )
        h2h_rows = [
            x
            for x in conn.execute(
                select(fixtures)
                .where(pair, fixtures.c.is_final.is_(True), fixtures.c.kickoff_utc < now)
                .order_by(fixtures.c.kickoff_utc.desc(), fixtures.c.id.desc())
            ).all()
            if visible(x)
        ][:H2H_LIMIT]
        ids = {*sides.values()} | {
            t for x in nearby + h2h_rows for t in (x.home_team_id, x.away_team_id)
        }
        names = _names(conn, ids)
        comps = competition_names(conn, {comp} | {x.competition_id for x in nearby + h2h_rows})
        table = latest_standings(conn, comp, row.season, now)

    schedule = []
    for side, tid in sides.items():
        for x in nearby:
            if tid not in (x.home_team_id, x.away_team_id):
                continue
            home = x.home_team_id == tid
            status = _schedule_status(x)
            result = None
            if status == "played":
                gf, ga = (x.ft_home, x.ft_away) if home else (x.ft_away, x.ft_home)
                result = f"{gf}-{ga}"
            schedule.append(
                ScheduleEntry(
                    team=side,
                    fixture_id=x.id,
                    kickoff_at=x.kickoff_utc,
                    opponent=names.get(x.away_team_id if home else x.home_team_id, "?"),
                    venue="neutral"
                    if x.venue_classification == "neutral"
                    else ("home" if home else "away"),
                    competition=comps.get(x.competition_id, str(x.competition_id)),
                    known_at=x.first_seen_at,
                    status=status,
                    extra_time=x.et_home is not None,
                    result=result,
                )
            )
    positions = None
    if all(sides[s] in table for s in SIDES):
        positions = {
            s: Position(
                rank=table[sides[s]]["rank"],
                played=table[sides[s]]["played"],
                points=table[sides[s]]["points"],
                teams=len(table),
            )
            for s in SIDES
        }
    head_to_head = tuple(
        HeadToHead(
            played_on=x.kickoff_utc.date(),
            home_team=names[x.home_team_id],
            away_team=names[x.away_team_id],
            home_goals=x.ft_home,
            away_goals=x.ft_away,
            competition=comps.get(x.competition_id, str(x.competition_id)),
        )
        for x in h2h_rows
    )
    research_coverage = {
        "schedule_scope": "stored_fixtures_only",
        "complete_schedule": False,
        "not_included": coverage["not_included"],
        "rest_and_congestion": "stored_fixtures_only_real_schedule_may_be_busier",
        "absence_of_records_is_not_evidence": True,
        "competitions_searched": sorted({comps[c] for c in comps}),
        "seasons_stored": {c["competition"]: c["seasons_stored"] for c in coverage["competitions"]},
        "positions": "official_snapshot" if positions else "unavailable",
        "statistics_condition": "stale" if stale else "current",
        "baseline_kind": LIVE_BASELINE,
    }
    try:
        research_input = build_research_input(
            FixtureRef(
                fixture_id=row.id,
                competition_id=comp,
                competition=comps.get(comp, str(comp)),
                home_team=names[sides["home"]],
                away_team=names[sides["away"]],
                kickoff_at=k,
                venue=row.venue_name,
            ),
            baseline,
            now,
            freshness=Freshness(fresh["latest_result_kickoff"], fresh["latest_fixture_ingestion"]),
            form={s: _form(payload, s) for s in SIDES},
            positions=positions,
            head_to_head=head_to_head,
            schedule=tuple(schedule),
            coverage=research_coverage,
            statistical_profile=profile,
        )
    except InputError as e:
        return env.fail(env.REFUSED, "input_rejected", str(e))
    assert_market_free(research_input)
    data = {
        "fixture_id": row.id,
        "state": state,
        "baseline_condition": condition,
        "baseline_source": {
            "kind": LIVE_BASELINE,
            "source": research_input["baseline"].get("source"),
            "information_cutoff": research_input["information_cutoff"],
            "stamp": baseline.stamp,
            # CP9.5-D: the stamp contract, matchup marker, State B freshness and whether
            # the baseline's own prices could support a current market comparison
            "stamp_contract": baseline.stamp_contract,
            "matchup_marker": baseline.matchup_marker,
            "freshness": baseline.freshness,
            "current_market_actionable": baseline.current_market_actionable,
        },
        "research_input": research_input,
        "fingerprint": fingerprint(research_input),
    }
    notes = [
        "Live research baseline: a published Weekly Challenge edition keeps its own frozen "
        "baseline, which this context does not use.",
        "Schedules list stored fixtures only and are not a team's complete schedule.",
    ]
    if stale:
        notes.append(STALE_NOTE[state])
    return env.ok(
        data,
        coverage=coverage,
        freshness={**fresh, "statistics_verified_at": cached.verified_at},
        notes=tuple(notes),
        provenance={
            # internal only (never model-facing): the validator's context for the
            # lifecycle, so a run is started with exactly this baseline (CP9.4-B)
            "research_context": ResearchContext(
                fixture_id=row.id,
                home_team=names[sides["home"]],
                away_team=names[sides["away"]],
                kickoff_at=k,
                as_of=now,
                baseline=baseline,
            ),
            "engine_version": ENGINE_VERSION,
            "statistics_calculated_at": cached.calculated_at,
            "odds_markets_considered": len(ov.markets),
        },
    )


def prepare_research(store: FootballStore, fixture_id: int):
    """``(result, context)``: the research context tool result and, when it is ``ok``,
    the matching ``ResearchContext`` for ``lifecycle.ResearchService.start``."""
    result = research_context(store, fixture_id)
    return result, result.provenance.get("research_context")


__all__ = [
    "LIVE_BASELINE",
    "cached_payload",
    "prepare_research",
    "research_context",
    "statistics_stale",
]
