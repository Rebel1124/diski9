"""Frozen Weekly Challenge round snapshots (Phase 6B).

A :class:`RoundSnapshot` is the complete, immutable input of one round: fixture
details, every candidate outcome (market probability, Goal Model probability or None,
consensus reference odds, bookmaker-group count, observation time) and the
snapshot time and configuration version. Everything downstream - classification,
feasibility, evaluation, submission checks - is assessed **against the snapshot's
own timestamp**, never the wall clock, so a historical demonstration snapshot is
judged exactly as it was when it was taken.

Two sources:

* :func:`build_live_snapshot` - read-only, point-in-time, from the local database.
  It applies the existing strict Challenge consensus unchanged
  (``challenge_consensus``: fresh within 24 hours, at least three independent
  bookmaker groups, complete market, pre-kickoff) and the existing margin
  adjustment (``implied``), plus the Goal Model probability from the screener
  cache **when the model is available**. Outcomes failing the strict consensus are
  left out of the sheet. Since Goal Model 1.1 (Phase 8 CP1-6) a fixture without an
  independent model estimate is **not** excluded: its model probability and
  estimated goals are frozen as None (NULL), never filled from market values.
  ``competitions`` (the bound schedule's ``eligible_competitions``) limits the
  fixtures considered; :func:`restrict_competitions` applies the same limit to a
  built snapshot. No API request is made.
* :func:`snapshot_from_research_pool` - a frozen research pool (for example
  ``docs/research/weekly_challenge_risk/pool_weekend.json``), used only for the
  explicitly labelled **demonstration** round.

The snapshot carries a content fingerprint so a participant's selections can
never be silently carried across snapshots.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from diski9.challenge.config import DEFAULT_CONFIG, ChallengeConfig, get_config
from diski9.challenge.structured import (
    ChallengeOutcome,
    RoundOpeningReport,
    make_outcome,
    round_opening_report,
)

DEADLINE_BUFFER = timedelta(minutes=15)  # D-06 recommendation: earliest kickoff - 15 min


class SnapshotKind(StrEnum):
    LIVE = "live"
    DEMO = "demo"  # historical research snapshot; never presented as an open competition


@dataclass(frozen=True)
class RoundFixture:
    fixture_id: int | str
    league_id: int
    league: str
    home: str
    away: str
    kickoff: datetime
    # Goal Model expected goals (home, away) frozen with the snapshot, for display in
    # the Weekly Challenge view; None when the model was unavailable (Goal Model 1.1:
    # such fixtures can still be eligible) or the source did not record them
    estimated_goals: tuple[float, float] | None = None


@dataclass(frozen=True)
class RoundSnapshot:
    round_id: str
    kind: SnapshotKind
    snapshot_at: datetime
    config_version: str
    window: tuple[datetime, datetime]
    fixtures: tuple[RoundFixture, ...]
    outcomes: tuple[ChallengeOutcome, ...]
    source_note: str = ""
    diagnostics: dict | None = None  # live builder: why markets were left out
    # Phase 8 identity correction (P8-IDENT): {fixture id: matchup marker} for the
    # fixtures whose recorded identity history starts late when the edition was built
    # (``diski9.matchup``); {} when none does; None when the edition does not record
    # matchup identity (stored before P8-IDENT). Not part of the fingerprint, so every
    # stored edition keeps its fingerprint.
    matchup: dict | None = None
    # CP9.7 Stage 2d (K-7, P9-CP97-EDITION-PARAMS): {fixture id: Goal Model parameter
    # hash (or None when unrecorded)} of the independently modelled fixtures (State A,
    # ``goal_model.available``) as read from the payloads actually used by the live
    # builder; None when not recorded (stored editions, demonstrations). State B
    # market-implied fixtures never appear. Not part of the fingerprint.
    model_params: dict | None = None

    def matchup_marker(self, fixture_id) -> tuple[bool, str | None]:
        """``(recorded, marker)`` of one fixture in this edition."""
        if self.matchup is None:
            return False, None
        try:
            return True, self.matchup.get(int(fixture_id))
        except (TypeError, ValueError):  # a demonstration key: never a recorded change
            return True, None

    @property
    def fingerprint(self) -> str:
        blob = json.dumps(
            [
                self.round_id,
                str(self.kind),
                self.snapshot_at.isoformat(),
                self.config_version,
                [
                    o.key
                    + (
                        repr(o.market_probability),
                        str(o.reference_odds),
                        repr(o.model_probability),
                        o.bookmaker_groups,
                        o.latest_observation_at.isoformat() if o.latest_observation_at else None,
                    )
                    for o in self.outcomes
                ],
            ],
            separators=(",", ":"),
        )
        return hashlib.sha256(blob.encode()).hexdigest()[:16]

    @property
    def is_demo(self) -> bool:
        return self.kind is SnapshotKind.DEMO

    @property
    def config(self) -> ChallengeConfig:
        """The registered configuration this snapshot was frozen under. An unknown
        version raises :class:`~diski9.challenge.config.ConfigError`; it never falls
        back to the default configuration."""
        return get_config(self.config_version)

    def fixture(self, fixture_id) -> RoundFixture:
        return self._fixtures()[fixture_id]

    def _fixtures(self) -> dict:
        return {f.fixture_id: f for f in self.fixtures}

    def outcome(self, key: tuple) -> ChallengeOutcome | None:
        for o in self.outcomes:
            if o.key == key:
                return o
        return None

    @property
    def earliest_kickoff(self) -> datetime | None:
        return min((f.kickoff for f in self.fixtures), default=None)

    @property
    def deadline(self) -> datetime | None:
        k = self.earliest_kickoff
        return k - DEADLINE_BUFFER if k else None

    def opening_report(self, config: ChallengeConfig | None = None) -> RoundOpeningReport:
        """D-28 opening checks under ``config``, by default the snapshot's own."""
        return round_opening_report(self.outcomes, self.snapshot_at, config or self.config)


def _aware(dt: datetime | None) -> datetime | None:
    """Database timestamps are UTC; SQLite returns them naive."""
    return None if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=UTC))


def _split_match(match: str) -> tuple[str, str]:
    home, sep, away = match.partition(" v ")
    return (home, away) if sep else (match, "")


def snapshot_from_research_pool(
    pool: dict,
    round_id: str,
    league_names: dict[int, str],
    config: ChallengeConfig = DEFAULT_CONFIG,
) -> RoundSnapshot:
    """A demonstration snapshot from a frozen research pool.

    Only outcomes the research flagged as strict-consensus eligible with a Goal
    Model forecast are included. The pool records no per-outcome observation
    time; its strict consensus was evaluated *as of* the pool timestamp, so that
    timestamp is used as the observation time (documented limitation)."""
    as_of = datetime.fromisoformat(pool["as_of"])
    start, end = (datetime.fromisoformat(x) for x in pool["window"])
    fixtures, outcomes = [], []
    for f in pool["fixtures"]:
        chosen = [o for o in f["outcomes"] if o.get("eligible") and o.get("odds")]
        if not chosen:
            continue
        home, away = _split_match(f.get("match", str(f["fixture_id"])))
        lam = f.get("lambda_model")
        fixtures.append(
            RoundFixture(
                f["fixture_id"],
                f["league_id"],
                league_names.get(f["league_id"], str(f["league_id"])),
                home,
                away,
                datetime.fromisoformat(f["kickoff"]),
                (float(lam[0]), float(lam[1])) if lam and f.get("model_available", True) else None,
            )
        )
        for o in chosen:
            outcomes.append(
                make_outcome(
                    f["fixture_id"],
                    o["market"],
                    o["outcome"],
                    o["p_market"],
                    o["odds"],
                    o["p_model"],
                    o["groups"],
                    as_of,
                    f["league_id"],
                )
            )
    return RoundSnapshot(
        round_id,
        SnapshotKind.DEMO,
        as_of,
        config.version,
        (start, end),
        tuple(sorted(fixtures, key=lambda x: (x.kickoff, str(x.fixture_id)))),
        tuple(outcomes),
        pool.get("note", ""),
        matchup={},  # static demonstration data: no recorded identity changes
    )


def _team_names(conn, teams, home_id, away_id) -> tuple[str, str] | None:
    from sqlalchemy import select

    rows = dict(conn.execute(select(teams.c.id, teams.c.name)
                             .where(teams.c.id.in_([home_id, away_id]))).all())  # fmt: skip
    if home_id not in rows or away_id not in rows:
        return None
    return rows[home_id], rows[away_id]


def build_live_snapshot(
    engine,
    as_of: datetime,
    start: datetime,
    end: datetime,
    round_id: str,
    league_names: dict[int, str],
    config: ChallengeConfig = DEFAULT_CONFIG,
    competitions: Iterable[int] | None = None,
    *,
    include_unpriced: bool = False,
) -> RoundSnapshot:
    """Read-only, point-in-time round snapshot from the local database.
    ``competitions``: the bound schedule's eligible competitions (default: every
    odds-collecting domestic league); fixtures elsewhere are never considered.

    ``include_unpriced`` (rolling-entry rounds only, Phase 8 R2 owner decision
    P8-MEMBER: *freeze fixture membership, not fixture eligibility*): a scheduled
    upcoming fixture in the window and competitions that has no eligible offer yet is
    kept as a fixture **without outcomes**, so it belongs to the published universe and
    a later price edition may offer it once its coverage qualifies. It is never
    selectable while it has no eligible offer. Default False: every other round keeps
    the original rule (a fixture without an eligible offer is left out).

    R5 (the same rule, applied to the Screener cache gap): with ``include_unpriced``, a
    scheduled fixture whose Screener payload is missing is also kept as a member
    without outcomes (team names from the football store; no model, no estimated
    goals); it is never priced while the payload is missing, and a later edition
    prices it normally once the cache holds its payload. Still counted in
    ``fixtures_without_screener_payload``. Default False: still left out."""
    from sqlalchemy import select

    from diski9.api_football.markets import Market
    from diski9.db.fixture_history import (
        last_change_at,
        observed_before_change,
        payload_current,
        payload_identity,
    )
    from diski9.db.fixture_history import load as load_history
    from diski9.db.schema import fixtures as fx_table
    from diski9.db.schema import teams as teams_table
    from diski9.ingestion.classify import UPCOMING_STATUSES
    from diski9.leagues import odds_competitions
    from diski9.odds.consensus import fixture_consensus, load_bookmakers
    from diski9.odds.implied import implied
    from diski9.odds.value import MARKET_ORDER, OUTCOME_KEY
    from diski9.screener import cache

    fixtures, outcomes = [], []
    diag = {
        "fixtures_in_window": 0,
        "fixtures_with_model": 0,
        "fixtures_without_model": 0,
        # excluded before any market check: no Screener cache payload (teams, model
        # state) for a not-yet-started fixture - a data-preparation gap, not a model rule
        "fixtures_without_screener_payload": 0,
        # P8-IDENT: the cached payload was computed for a matchup the fixture no longer
        # has (teams, order, competition or season changed before the cache refresh)
        "fixtures_with_stale_screener_payload": 0,
        "fixtures_unpriced": 0,  # no eligible offer at the snapshot time
        "markets_checked": 0,
        "markets_eligible": 0,
        "exclusions": {},
    }
    with engine.connect() as conn:
        books = load_bookmakers(conn)
        payloads = {r["fixture"]["id"]: r for r in cache.cached(conn, "overall")}
        verified = cache.verified_times(conn, "overall")
        allowed = set(odds_competitions())
        if competitions is not None:
            allowed &= {int(c) for c in competitions}
        rows = conn.execute(
            select(
                fx_table.c.id,
                fx_table.c.competition_id,
                fx_table.c.kickoff_utc,
                fx_table.c.home_team_id,
                fx_table.c.away_team_id,
                fx_table.c.season,
            )  # fmt: skip
            .where(
                fx_table.c.competition_id.in_(sorted(allowed)),
                fx_table.c.status_short.in_(UPCOMING_STATUSES),
                fx_table.c.kickoff_utc >= start,
                fx_table.c.kickoff_utc < end,
            )
            .order_by(fx_table.c.kickoff_utc, fx_table.c.id)
        ).all()
        markers: dict[int, str] = {}
        params: dict[int, str | None] = {}
        for row in rows:
            diag["fixtures_in_window"] += 1
            payload = payloads.get(row.id)
            kickoff = _aware(row.kickoff_utc)
            if kickoff <= as_of:
                continue  # already started
            identity = (row.competition_id, row.season, row.home_team_id, row.away_team_id)
            hist = load_history(conn, row.id)
            if payload is not None and (
                payload_identity(payload) != identity
                or not payload_current(payload, hist, verified.get(row.id))
            ):
                # never freeze another matchup's (or an earlier matchup period's) teams
                # or estimated goals: treated as a missing payload until the cache
                # refresh recomputes or re-verifies it (CP9.5-D, P9-CP95D-CACHE)
                diag["fixtures_with_stale_screener_payload"] += 1
                payload = None
            mark = hist.marker()
            if payload is None:  # cache not refreshed since the fixture was ingested
                diag["fixtures_without_screener_payload"] += 1
                if include_unpriced:  # R5: a member without outcomes until it is cached
                    names = _team_names(conn, teams_table, row.home_team_id, row.away_team_id)
                    if names is not None:
                        fixtures.append(RoundFixture(
                            row.id, row.competition_id,
                            league_names.get(row.competition_id, str(row.competition_id)),
                            names[0], names[1], kickoff, None))  # fmt: skip
                        if mark is not None:
                            markers[row.id] = mark
                continue
            gm = payload.get("goal_model") or {}
            has_model = bool(gm.get("available"))
            if has_model:  # K-7: the parameters this payload's estimates were built with
                params[row.id] = gm.get("params_hash")
            diag["fixtures_with_model" if has_model else "fixtures_without_model"] += 1
            # identical to challenge_consensus (strict, no stale fallback), but keeps the
            # exclusion reasons so the UI can explain an unavailable round
            consensus = fixture_consensus(conn, row.id, as_of, books=books)
            # Option 1B (P8-OPT1B): prices observed at or before the fixture's last recorded
            # change are not eligible until a retrieval after it
            changed = last_change_at(conn, row.id, as_of)
            chosen = []
            for m in (Market.MATCH_RESULT, Market.BTTS, Market.OVER_UNDER_25):
                mc = consensus.get(m)
                diag["markets_checked"] += 1
                if (
                    mc is not None
                    and mc.challenge_eligible
                    and observed_before_change(mc.oldest_observation, changed)
                ):
                    diag["exclusions"]["observed_before_fixture_change"] = (
                        diag["exclusions"].get("observed_before_fixture_change", 0) + 1
                    )
                    continue
                if mc is None or not mc.challenge_eligible:
                    for reason, n in ((mc.exclusions if mc else {}) or {"no_prices": 1}).items():
                        diag["exclusions"][reason] = diag["exclusions"].get(reason, 0) + n
                    continue
                diag["markets_eligible"] += 1
                adj = implied(mc).margin_adjusted
                if not adj:
                    continue
                for o in MARKET_ORDER[m]:
                    oc = mc.outcomes.get(o)
                    if oc is None or oc.consensus_odds is None:
                        continue
                    chosen.append(
                        make_outcome(
                            row.id,
                            m,
                            o,
                            float(adj[o]),
                            oc.consensus_odds,
                            float(gm["probabilities"][OUTCOME_KEY[o]]) if has_model else None,
                            mc.sources,
                            _aware(mc.latest_observation),
                            row.competition_id,
                            oldest_observation_at=_aware(mc.oldest_observation),
                            provider_updated_at=_aware(mc.oldest_provider_updated_at),
                        )
                    )
            if not chosen:
                diag["fixtures_unpriced"] += 1
                if not include_unpriced:
                    continue
            eg = (gm.get("estimated_goals") or {}) if has_model else {}
            fixtures.append(
                RoundFixture(
                    row.id,
                    row.competition_id,
                    league_names.get(row.competition_id, str(row.competition_id)),
                    payload["fixture"]["home"],
                    payload["fixture"]["away"],
                    kickoff,
                    (float(eg["home"]), float(eg["away"]))
                    if eg.get("home") is not None and eg.get("away") is not None
                    else None,
                )
            )
            outcomes.extend(chosen)
            if mark is not None:
                markers[row.id] = mark
    return RoundSnapshot(
        round_id,
        SnapshotKind.LIVE,
        as_of,
        config.version,
        (start, end),
        tuple(fixtures),
        tuple(outcomes),
        "Strict Challenge consensus at the snapshot time; read-only.",
        diag,
        matchup=markers,
        model_params=params,
    )


PARAMS_HASH_RE = re.compile(r"[0-9a-f]{16}")


def edition_params_hash(snap: RoundSnapshot) -> tuple[str | None, dict]:
    """K-7 (P9-CP97-EDITION-PARAMS, addendum C.2): the Goal Model parameter hash of an
    edition and its provenance diagnostic, from the payloads that actually produced
    its frozen model estimates - never the currently configured parameters.

    Over the fixtures that contributed offers and were independently modelled (State
    A): one verified value -> that value; any missing or malformed -> None
    (``missing``); two or more values -> None (``conflict``); none such (all State B
    or no model) -> None (``not_applicable``). An edition without recorded payload
    provenance (``model_params`` None) -> None (``missing``)."""
    if snap.model_params is None:
        return None, {"status": "missing", "reason": "not_recorded"}
    contributing = {o.fixture_id for o in snap.outcomes}
    seen = {f: snap.model_params[f] for f in sorted(contributing) if f in snap.model_params}
    if not seen:
        return None, {"status": "not_applicable", "fixtures": 0}
    missing = [
        f for f, h in seen.items() if not (isinstance(h, str) and PARAMS_HASH_RE.fullmatch(h))
    ]
    if missing:
        return None, {"status": "missing", "fixtures": len(seen), "missing": len(missing)}
    values = sorted(set(seen.values()))
    if len(values) > 1:
        return None, {"status": "conflict", "fixtures": len(seen), "values": len(values)}
    return values[0], {"status": "recorded", "fixtures": len(seen)}


def restrict_competitions(snapshot: RoundSnapshot, allowed: Iterable[int]) -> RoundSnapshot:
    """The snapshot limited to the bound schedule's eligible competitions (Phase 8
    CP1-6). Unchanged (the same object) when nothing is outside the set."""
    keep = {int(c) for c in allowed}
    fixtures = tuple(f for f in snapshot.fixtures if int(f.league_id) in keep)
    if len(fixtures) == len(snapshot.fixtures):
        return snapshot
    ids = {f.fixture_id for f in fixtures}
    diag = dict(snapshot.diagnostics or {})
    diag["excluded_competition_fixtures"] = len(snapshot.fixtures) - len(fixtures)
    return dataclasses.replace(
        snapshot,
        fixtures=fixtures,
        outcomes=tuple(o for o in snapshot.outcomes if o.fixture_id in ids),
        diagnostics=diag,
    )


# ------------------------------------------------------------ round states
class RoundStatus(StrEnum):
    OPEN = "open"  # live round accepting (prototype) submissions
    LOCKED = "locked"  # live round past its deadline
    DEMO = "demo"  # historical demonstration round
    NO_ROUND = "no_round"  # no fixtures in the round window
    MISSING_MARKETS = "missing_markets"  # fixtures, but no qualifying market data
    STALE_ODDS = "stale_odds"  # prices exist but are not fresh enough
    INSUFFICIENT = "insufficient"  # fewer than 15 eligible fixtures or 3 leagues
    INFEASIBLE = "infeasible"  # no strict 4/3/2 portfolio can be built


@dataclass(frozen=True)
class RoundAvailability:
    status: RoundStatus
    title: str
    message: str
    report: RoundOpeningReport | None

    @property
    def playable(self) -> bool:
        return self.status in (RoundStatus.OPEN, RoundStatus.DEMO)


_STALE = {"stale_observation", "stale_provider_update"}


def assess_round(
    snapshot: RoundSnapshot | None, now: datetime, config: ChallengeConfig | None = None
) -> RoundAvailability:
    """The round's status for display. Opening checks use the snapshot time; only
    the live deadline compares with ``now``. ``config`` defaults to the snapshot's own
    configuration (never the global default)."""
    if snapshot is None or (
        not snapshot.outcomes and not (snapshot.diagnostics or {}).get("fixtures_in_window")
    ):
        return RoundAvailability(
            RoundStatus.NO_ROUND,
            "No round this week",
            "There are no supported fixtures in the next round window.",
            None,
        )
    config = config or snapshot.config
    report = snapshot.opening_report(config)
    if not report.eligible_outcomes:
        exclusions = (snapshot.diagnostics or {}).get("exclusions", {})
        stale = sum(n for r, n in exclusions.items() if r in _STALE)
        if stale and stale >= sum(exclusions.values()) / 2:
            return RoundAvailability(
                RoundStatus.STALE_ODDS,
                "Reference odds are out of date",
                "The bookmaker prices have not been verified within the "
                "last 24 hours, so no round can open.",
                report,
            )
        return RoundAvailability(
            RoundStatus.MISSING_MARKETS,
            "Not enough market data",
            "No fixture has complete, independently priced markets yet.",
            report,
        )
    if not (report.checks["min_eligible_fixtures"] and report.checks["min_eligible_leagues"]):
        return RoundAvailability(
            RoundStatus.INSUFFICIENT,
            "Not enough eligible fixtures",
            f"{report.eligible_fixtures} eligible fixtures in "
            f"{report.eligible_leagues} leagues; a round needs at least "
            f"{config.opening.min_eligible_fixtures} fixtures in "
            f"{config.opening.min_eligible_leagues} leagues.",
            report,
        )
    if not report.portfolio_feasible:
        return RoundAvailability(
            RoundStatus.INFEASIBLE,
            "A full portfolio is not possible",
            "The eligible fixtures cannot fill four Foundation, three "
            "Balanced and two Challenger predictions.",
            report,
        )
    if snapshot.is_demo:
        return RoundAvailability(
            RoundStatus.DEMO,
            "Demonstration round",
            "Historical fixtures and prices, for practice only.",
            report,
        )
    deadline = snapshot.deadline
    if deadline is not None and now >= deadline:
        return RoundAvailability(
            RoundStatus.LOCKED, "Round locked", "The submission deadline has passed.", report
        )
    return RoundAvailability(
        RoundStatus.OPEN, "Round open", "Build your portfolio before the deadline.", report
    )
