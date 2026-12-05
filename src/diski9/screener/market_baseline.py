"""Market-implied baseline availability and freshness (Phase 8 CP4R, register P8-CP4R).

Baseline availability, baseline freshness, market-fit quality and current market
eligibility are separate (owner-approved design, 5 Dec 2026):

* **State B** is a *reliable* market-implied fit. It is **fresh** when today's
  consensus supports one (exactly :func:`market_fit.live_fit`, unchanged), and
  **historical** otherwise, when the most recent qualifying pre-kickoff snapshot did.
  The passage of time alone never removes a reliable State B.
* A historical fit is reconstructed **on demand** at one of our own retrieval times
  ``t``: the point-in-time consensus of *all* markets as of ``t``
  (:func:`odds.consensus.fixture_consensus`, which only uses quote episodes first seen
  at or before ``t``) goes through the **same** R-3 input rule and fit as a live fit
  evaluated at ``t`` (fresh *at t*, at least three independent groups, a Match Result
  plus a goals market). Markets are never taken from different retrievals, so the
  display's per-market stale fallback is never used to build a number.
* The fit keeps the ``live`` context, so its input identity and Your View stamp depend
  only on the fixture, the fit version and the exact input probabilities: a
  freshness-only change never changes the stamp (owner decision 1).

What the stored history can and cannot establish (P8-CP4R-REPRO):

* **No look-ahead.** A snapshot at ``t`` never uses a price, observation or provider
  time recorded after ``t`` (property tested).
* **Exact** at a retrieval that was the latest observation of every quote in it (in
  particular the most recent retrieval): its stored values are the values at ``t``.
* **Conservative, possibly uncertain** at an older retrieval for a quote episode
  whose price stayed unchanged across later retrievals while the provider timestamp
  moved: only the first and last provider times of an episode are kept, so the
  provider time at ``t`` is judged by the episode's *first* provider time (the
  accepted consensus rule, unchanged). Such a snapshot can fail the 24-hour provider
  rule today although it passed at ``t``. When that is the only way it could have
  qualified, the result says so (``history_uncertain``); it is never treated as
  qualifying, and no fixture-level provider time is substituted (owner decision 3).

Unavailable outcomes are distinguished: ``no_odds`` (no prices ever observed),
``no_reliable_fit`` (prices observed, no reliable fit in the history searched),
``history_uncertain`` (an older snapshot may have qualified but the stored history
cannot confirm it), ``search_limit`` (the newest :data:`LIMIT` retrievals searched,
older ones not: not proof that none qualified) and ``fixture_started``. Invalid or
corrupt data is not State C: errors propagate.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Connection, distinct, exists, func, select

from diski9.api_football.markets import Market, Outcome
from diski9.db.schema import fixtures, odds_fixture_observations, odds_quotes
from diski9.odds.consensus import ConsensusRules, fixture_consensus, load_bookmakers
from diski9.odds.display import DisplayedMarket, display_consensus
from diski9.odds.implied import implied
from diski9.screener import market_fit

LIMIT = 500  # newest retrievals searched for a historical fit (initial safeguard)
FRESH, HISTORICAL, UNAVAILABLE = "fresh", "historical", "unavailable"
NO_ODDS = "no_odds"
NO_RELIABLE_FIT = "no_reliable_fit"
HISTORY_UNCERTAIN = "history_uncertain"
SEARCH_LIMIT = "search_limit"
FIXTURE_STARTED = "fixture_started"
FIXTURE_NOT_SCHEDULED = "fixture_not_scheduled"
FIXTURE_CHANGED = "fixture_changed"
SCHEDULED = ("NS", "TBD")  # the statuses the research list admits (screener.cache)

KEYS = {"1x2": Market.MATCH_RESULT, "btts": Market.BTTS, "ou25": Market.OVER_UNDER_25}
OUTCOMES = {
    Market.MATCH_RESULT: (Outcome.HOME, Outcome.DRAW, Outcome.AWAY),
    Market.BTTS: (Outcome.BTTS_YES, Outcome.BTTS_NO),
    Market.OVER_UNDER_25: (Outcome.OVER_25, Outcome.UNDER_25),
}
MESSAGES = {
    NO_ODDS: market_fit.REASONS["no_odds"],  # the existing wording, unchanged
    NO_RELIABLE_FIT: (
        "The bookmaker prices collected for this match have never supported a reliable "
        "market-implied estimate."
    ),
    HISTORY_UNCERTAIN: (
        "Earlier prices may have supported an estimate, but the stored price history "
        "cannot confirm it, so none is shown."
    ),
    SEARCH_LIMIT: (
        f"No reliable market-implied estimate was found in the latest {LIMIT} price "
        "snapshots; older snapshots were not searched."
    ),
    FIXTURE_STARTED: "The match has started; pre-match prices are no longer used.",
    FIXTURE_NOT_SCHEDULED: (
        "The match is not currently scheduled (for example postponed, suspended or "
        "cancelled), so no market-implied estimate is shown."
    ),
    FIXTURE_CHANGED: (
        "The match details changed (for example a new kick-off time) after the last "
        "reliable prices were seen, so those earlier prices are not used."
    ),
}


@dataclass(frozen=True)
class FitMarket:
    """The consensus behind one market used by the fit, at the fit's snapshot."""

    key: str  # 1x2 | btts | ou25
    market: Market
    odds: dict[str, Decimal]  # outcome -> consensus reference odds
    probabilities: dict[str, Decimal]  # outcome -> margin-adjusted probability
    groups: int
    seen_oldest: datetime | None
    seen_latest: datetime | None
    provider_oldest: datetime | None
    provider_latest: datetime | None


@dataclass(frozen=True)
class MarketBaseline:
    fixture_id: int
    status: str  # fresh | historical | unavailable
    evaluated_at: datetime
    fit: market_fit.MarketFit | None = None  # the reliable fit (status fresh/historical)
    snapshot_at: datetime | None = None  # the retrieval reconstructed (historical)
    markets: tuple[FitMarket, ...] = ()
    reason: str | None = None  # unavailable: one of the reason constants
    current_reason: str | None = None  # why today's consensus gives no fresh fit
    scanned: int = 0  # historical snapshots evaluated
    uncertain: tuple[datetime, ...] = ()  # snapshots that may have qualified (unconfirmed)
    newer_uncertain: bool = False  # a newer snapshot than the one used is unconfirmed
    diagnostics: dict = field(default_factory=dict)

    @property
    def reliable(self) -> bool:
        return self.status in (FRESH, HISTORICAL)

    @property
    def seen_window(self) -> tuple[datetime | None, datetime | None]:
        old = [m.seen_oldest for m in self.markets if m.seen_oldest]
        new = [m.seen_latest for m in self.markets if m.seen_latest]
        return (min(old) if old else None, max(new) if new else None)

    @property
    def provider_range(self) -> tuple[datetime | None, datetime | None]:
        old = [m.provider_oldest for m in self.markets if m.provider_oldest]
        new = [m.provider_latest for m in self.markets if m.provider_latest]
        return (min(old) if old else None, max(new) if new else None)

    @property
    def message(self) -> str:
        if self.reliable:
            return ""
        return MESSAGES.get(self.reason or "", market_fit.REASONS.get(self.reason or "", ""))

    def payload(self) -> dict | None:
        """The Match Lab starting point (``r["_starting_point"]``): the unchanged fit
        payload plus freshness and the fit-specific price provenance."""
        if not self.reliable:
            return None
        seen = self.seen_window
        provider = self.provider_range
        return {
            **market_fit.payload(self.fit),
            "freshness": self.status,
            "snapshot_at": _iso(self.snapshot_at),
            "seen_oldest": _iso(seen[0]),
            "seen_latest": _iso(seen[1]),
            "provider_oldest": _iso(provider[0]),
            "provider_latest": _iso(provider[1]),
            "newer_uncertain": self.newer_uncertain,
            "fit_markets": [
                {
                    "key": m.key,
                    "odds": {o: str(v) for o, v in m.odds.items()},
                    "probabilities": {o: float(v) for o, v in m.probabilities.items()},
                    "groups": m.groups,
                    "seen_latest": _iso(m.seen_latest),
                    "provider_latest": _iso(m.provider_latest),
                }
                for m in self.markets
            ],
        }


def _iso(t: datetime | None) -> str | None:
    return t.isoformat() if t else None


@dataclass(frozen=True)
class _View:  # the shape ``market_fit.live_fit`` reads (``app.data.OddsView``)
    markets: dict
    league_has_odds: bool


def _fit_markets(fit: market_fit.MarketFit, markets: dict) -> tuple[FitMarket, ...]:
    out = []
    for key in fit.markets_used:
        market = KEYS[key]
        dm = markets[market]
        mc = dm.consensus
        adj = dm.implied.margin_adjusted or {}
        out.append(
            FitMarket(
                key,
                market,
                {str(o): mc.outcomes[o].consensus_odds for o in OUTCOMES[market]},
                {str(o): adj[o] for o in OUTCOMES[market]},
                mc.sources,
                mc.oldest_observation,
                mc.latest_observation,
                mc.oldest_provider_updated_at,
                mc.provider_updated_at,
            )
        )
    return tuple(out)


def point_in_time_view(conn: Connection, fixture_id: int, t: datetime, rules, books) -> _View:
    """Every market's consensus as of one retrieval ``t``, shaped as a display view in
    which a market is 'fresh' exactly when it was displayable at ``t``. Nothing
    observed after ``t`` is used (``fixture_consensus``)."""
    cons = fixture_consensus(conn, fixture_id, t, rules, books)
    markets = {}
    for m, mc in cons.items():
        if mc.displayable:
            age = None
            if mc.latest_observation is not None:
                age = round((t - mc.latest_observation).total_seconds() / 3600, 1)
            markets[m] = DisplayedMarket(m, "fresh", mc, implied(mc), t, age)
        else:
            markets[m] = DisplayedMarket(m, "unavailable", None, None, None, None)
    return _View(markets, True)


def _uncertain_episodes(conn: Connection, fixture_id: int, t: datetime, rules) -> dict:
    """Quote episodes in effect at ``t`` whose provider time at ``t`` the stored history
    cannot establish: first seen *before* ``t`` and still unchanged after it, so the
    accepted rule judges them by the episode's first provider time; that time fails the
    24-hour provider rule at ``t``; and a later recorded provider time exists. Keyed by
    row id, with the most favourable provider time the history allows at ``t``
    (the last recorded one, never later than ``t``)."""
    rows = conn.execute(
        select(
            odds_quotes.c.id,
            odds_quotes.c.first_seen_at,
            odds_quotes.c.first_provider_updated_at,
            odds_quotes.c.last_provider_updated_at,
            odds_quotes.c.ended_at,
        ).where(
            odds_quotes.c.fixture_id == fixture_id,
            odds_quotes.c.first_seen_at < t,
            odds_quotes.c.last_seen_at > t,
        )
    ).all()
    out = {}
    for r in rows:
        if r.ended_at is not None and r.ended_at <= t:
            continue
        first, last = r.first_provider_updated_at, r.last_provider_updated_at
        if first is None or last is None or last <= first or t - first <= rules.max_quote_age:
            continue
        out[r.id] = min(last, t)
    return out


def provider_uncertain(conn: Connection, fixture_id: int, t: datetime, rules, books) -> bool:
    """True only when the snapshot at ``t`` failed, but would have produced a reliable fit
    had each unconfirmable episode carried the most favourable provider time the stored
    history allows (:func:`_uncertain_episodes`). The same consensus and fit functions
    are used; this is a diagnostic only - such a snapshot is never treated as
    qualifying and no number is ever built from it."""
    favourable = _uncertain_episodes(conn, fixture_id, t, rules)
    if not favourable:
        return False
    from diski9.odds.consensus import QuoteEpisode, market_consensus

    fx = conn.execute(
        select(fixtures.c.kickoff_utc, fixtures.c.competition_id).where(fixtures.c.id == fixture_id)
    ).one()
    rows = conn.execute(
        select(odds_quotes).where(
            odds_quotes.c.fixture_id == fixture_id,
            odds_quotes.c.first_seen_at <= t,
        )
    ).all()
    episodes = [
        QuoteEpisode(
            r.bookmaker_id,
            r.market,
            r.outcome,
            r.decimal_odds,
            r.first_seen_at,
            r.last_seen_at,
            favourable.get(r.id, r.first_provider_updated_at),
            r.last_provider_updated_at,
            r.ended_at,
        )  # fmt: skip
        for r in rows
        if r.ended_at is None or r.ended_at > t
    ]
    markets = {}
    for m in Market:
        mc = market_consensus(fixture_id, m, episodes, books, fx.kickoff_utc, t, rules,
                              fx.competition_id, t)  # fmt: skip
        markets[m] = (
            DisplayedMarket(m, "fresh", mc, implied(mc), t, None)
            if mc.displayable
            else DisplayedMarket(m, "unavailable", None, None, None, None)
        )
    return market_fit.live_fit(fixture_id, _View(markets, True)).reliable


# The historical search depends only on the stored history up to the fixture's latest
# retrieval at or before ``now`` (every stored change arrives with a retrieval), the
# kick-off, the rules and the search limit; results are reused within that identity.
_cache: OrderedDict[tuple, MarketBaseline] = OrderedDict()
_lock = threading.Lock()
CACHE_SIZE = 2048


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def resolve(
    conn: Connection,
    fixture_id: int,
    now: datetime,
    *,
    view=None,
    books=None,
    rules: ConsensusRules | None = None,
    limit: int = LIMIT,
) -> MarketBaseline:
    """The fixture's market-implied baseline at ``now``: fresh, historical or unavailable
    (with the reason). ``view`` is today's display view when the caller already has it
    (``app.data.OddsView``); otherwise it is computed here exactly as the app does."""
    rules = rules or ConsensusRules()
    books = books if books is not None else load_bookmakers(conn)
    fx = conn.execute(
        select(
            fixtures.c.kickoff_utc,
            fixtures.c.competition_id,
            fixtures.c.status_short,
            fixtures.c.first_seen_at,
            fixtures.c.updated_at,
        ).where(fixtures.c.id == fixture_id)
    ).one()
    if fx.status_short not in SCHEDULED:
        # eligibility is judged now, before any (cached) fit: a postponed, suspended,
        # cancelled or finished match never shows a market-implied starting point
        return MarketBaseline(fixture_id, UNAVAILABLE, now, reason=FIXTURE_NOT_SCHEDULED)
    # the last provider-reported change to the fixture after its first ingestion (kick-off,
    # status, venue, round...; no kick-off history is stored). Prices observed before it
    # may describe the match as it was then, so historical snapshots start after it.
    changed_at = fx.updated_at if fx.updated_at and fx.first_seen_at and (
        fx.updated_at > fx.first_seen_at) else None  # fmt: skip
    if view is None:
        has = conn.execute(
            select(
                exists().where(
                    odds_quotes.c.fixture_id == fixtures.c.id,
                    fixtures.c.competition_id == fx.competition_id,
                )
            )
        ).scalar()
        view = _View(display_consensus(conn, fixture_id, now, rules, books), bool(has))
    live = market_fit.live_fit(fixture_id, view)
    if live.reliable:
        return MarketBaseline(fixture_id, FRESH, now, live, None, _fit_markets(live, view.markets))
    if fx.kickoff_utc <= now:
        return MarketBaseline(
            fixture_id, UNAVAILABLE, now, reason=FIXTURE_STARTED, current_reason=live.reason
        )
    where = [
        odds_fixture_observations.c.fixture_id == fixture_id,
        odds_fixture_observations.c.retrieved_at <= now,
        odds_fixture_observations.c.retrieved_at < fx.kickoff_utc,
    ]
    before_change = 0
    if changed_at is not None:
        before_change = conn.execute(
            select(func.count(distinct(odds_fixture_observations.c.retrieved_at))).where(
                *where, odds_fixture_observations.c.retrieved_at < changed_at
            )
        ).scalar()
        where.append(odds_fixture_observations.c.retrieved_at >= changed_at)
    times = [
        r[0]
        for r in conn.execute(
            select(odds_fixture_observations.c.retrieved_at)
            .where(*where)
            .distinct()
            .order_by(odds_fixture_observations.c.retrieved_at.desc())
            .limit(limit + 1)
        )
    ]
    rules_id = (rules.max_quote_age, rules.min_bookmakers,
                tuple(sorted(rules.min_bookmakers_by_competition.items())))  # fmt: skip
    # immutable inputs of the search only; freshness (the live check above), kick-off and
    # status are re-judged on every call before the cache is consulted
    key = (fixture_id, times[0] if times else None, fx.kickoff_utc, changed_at,
           before_change, limit, rules_id, market_fit.methodology_fingerprint())  # fmt: skip
    with _lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
    if hit is not None:
        return _reissue(hit, now, live.reason)
    result = _search(conn, fixture_id, now, times, limit, rules, books, live.reason)
    if result.reason in (NO_RELIABLE_FIT, NO_ODDS) and before_change:
        from dataclasses import replace

        diag = {**result.diagnostics, "snapshots_before_change": before_change,
                "changed_at": changed_at.isoformat()}  # fmt: skip
        result = replace(result, reason=FIXTURE_CHANGED, diagnostics=diag)
    with _lock:
        _cache[key] = result
        _cache.move_to_end(key)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return result


def _reissue(hit: MarketBaseline, now: datetime, current_reason) -> MarketBaseline:
    from dataclasses import replace

    return replace(hit, evaluated_at=now, current_reason=current_reason)


def _search(conn, fixture_id, now, times, limit, rules, books, current_reason) -> MarketBaseline:
    exhausted = len(times) > limit
    times = times[:limit]
    uncertain: list[datetime] = []
    for i, t in enumerate(times, 1):
        view = point_in_time_view(conn, fixture_id, t, rules, books)
        fit = market_fit.live_fit(fixture_id, view)
        if fit.reliable:
            return MarketBaseline(
                fixture_id, HISTORICAL, now, fit, t, _fit_markets(fit, view.markets),
                current_reason=current_reason, scanned=i, uncertain=tuple(uncertain),
                newer_uncertain=bool(uncertain),
                diagnostics={"rejections_before": i - 1},
            )  # fmt: skip
        if provider_uncertain(conn, fixture_id, t, rules, books):
            uncertain.append(t)
    if uncertain:
        reason = HISTORY_UNCERTAIN
    elif exhausted:
        reason = SEARCH_LIMIT
    elif (
        times
        or conn.execute(select(exists().where(odds_quotes.c.fixture_id == fixture_id))).scalar()
    ):
        reason = NO_RELIABLE_FIT
    else:
        reason = NO_ODDS
    return MarketBaseline(
        fixture_id, UNAVAILABLE, now, reason=reason, current_reason=current_reason,
        scanned=len(times), uncertain=tuple(uncertain),
        diagnostics={"search_exhausted": exhausted},
    )  # fmt: skip


def unavailable_text(mb: MarketBaseline) -> str:
    """Why there is no market-implied starting point (State C): no prices ever, prices
    that never supported a reliable fit (with the latest specific reason), an
    unconfirmable history, or an exhausted search."""
    text = mb.message
    specific = market_fit.REASONS.get(mb.current_reason or "")
    if mb.reason == NO_RELIABLE_FIT and specific and mb.current_reason not in ("stale", NO_ODDS):
        text = f"{text} {specific}"
    return text


def with_baseline(r: dict, baseline) -> dict:
    """The live payload with the CP4R market-implied starting point when the Goal Model
    has no prediction: a reliable fresh *or* historical fit (``r["_starting_point"]``),
    otherwise the reason (State C). ``baseline`` is a :class:`MarketBaseline` or a
    zero-argument callable returning one, called only when State A is absent (State A
    always has priority). The fresh-only ``with_live_starting_point`` is unchanged."""
    if (r.get("goal_model") or {}).get("available"):
        return r
    mb = baseline() if callable(baseline) else baseline
    out = dict(r)
    out.pop("_starting_point", None)
    out.pop("_starting_point_unavailable", None)
    if mb.reliable:
        out["_starting_point"] = mb.payload()
    else:
        out["_starting_point_unavailable"] = unavailable_text(mb)
        out["_starting_point_reason"] = mb.reason
    return out


__all__ = [
    "FIXTURE_CHANGED",
    "FIXTURE_NOT_SCHEDULED",
    "FIXTURE_STARTED",
    "FRESH",
    "HISTORICAL",
    "HISTORY_UNCERTAIN",
    "LIMIT",
    "MESSAGES",
    "NO_ODDS",
    "NO_RELIABLE_FIT",
    "SEARCH_LIMIT",
    "UNAVAILABLE",
    "FitMarket",
    "MarketBaseline",
    "clear_cache",
    "point_in_time_view",
    "provider_uncertain",
    "resolve",
    "unavailable_text",
    "with_baseline",
]
