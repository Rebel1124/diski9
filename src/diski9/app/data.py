"""Read-only data service for the Dash app.

Reads the screener cache, the odds tables and official standings from the local
database. It never calls API-Football, so page interactions (tabs, ranking,
filters, pagination, expanding details) cost no requests. Loaded data is kept in
memory for ``ttl_seconds`` (default 5 minutes).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, false, func, select

from diski9.api_football.markets import Market, Outcome
from diski9.db.schema import competitions, fixtures, odds_quotes, screener_results
from diski9.ingestion.reference import latest_standings
from diski9.odds.consensus import load_bookmakers
from diski9.odds.display import FIXTURE_CHANGE_NOTE, DisplayedMarket, display_consensus
from diski9.odds.value import (
    MarketValue,
    OutcomeValue,
    compare,
    edge_text,
    ev_text,
    positive_edge,
    positive_ev,
    sign_class,
)
from diski9.screener import cache
from diski9.screener.engine import ENGINE_VERSION
from diski9.screener.rank import DEFAULT_DIRECTION, VALUE_DIRECTIONS, rank, rank_by_value

PAGE_SIZE = 10
LEAGUE_SHORT = {
    39: "EPL",
    40: "Championship",
    288: "PSL",
    289: "PSL 1st Div",
    140: "La Liga",
    61: "Ligue 1",
    78: "Bundesliga",
    135: "Serie A",
    2: "UCL",  # Phase 8 CP2B.2: European research only (leagues.EUROPEAN_COMPETITIONS)
    3: "UEL",
}
MARKET_OF = {"1X2": Market.MATCH_RESULT, "BTTS": Market.BTTS, "OU25": Market.OVER_UNDER_25}
MARKET_OUTCOME_ORDER = {
    Market.MATCH_RESULT: (Outcome.HOME, Outcome.DRAW, Outcome.AWAY),
    Market.BTTS: (Outcome.BTTS_YES, Outcome.BTTS_NO),
    Market.OVER_UNDER_25: (Outcome.OVER_25, Outcome.UNDER_25),
}
OUTCOME_LABEL = {
    Outcome.HOME: "Home",
    Outcome.DRAW: "Draw",
    Outcome.AWAY: "Away",
    Outcome.BTTS_YES: "Yes",
    Outcome.BTTS_NO: "No",
    Outcome.OVER_25: "Over 2.5",
    Outcome.UNDER_25: "Under 2.5",
}
KICKOFF_OPTIONS = [
    ("kickoff_earliest", "Kickoff: earliest first"),
    ("kickoff_latest", "Kickoff: latest first"),
]
# Model vs market rankings (model baseline vs fresh consensus odds; see odds/value.py)
VALUE_OPTIONS = [
    ("edge", "Highest model vs market edge"),
    ("ev", "Highest expected value (EV)"),
]
DIRECTIONS = {
    # Engine 3.0: ranked by the Goal Model 1.0 probability of the outcome
    "1X2": KICKOFF_OPTIONS
    + [
        ("home_win", "Highest home-win probability"),
        ("draw", "Highest draw probability"),
        ("away_win", "Highest away-win probability"),
    ]
    + VALUE_OPTIONS,
    "BTTS": KICKOFF_OPTIONS
    + [
        ("btts_yes", "Highest BTTS Yes probability"),
        ("btts_no", "Highest BTTS No probability"),
    ]
    + VALUE_OPTIONS,
    "OU25": KICKOFF_OPTIONS
    + [
        ("over", "Highest Over 2.5 probability"),
        ("under", "Highest Under 2.5 probability"),
    ]
    + VALUE_OPTIONS,
}
MARKET_KEYS = {  # model probability keys per market, in display order
    "1X2": (("home", "Home win"), ("draw", "Draw"), ("away", "Away win")),
    "BTTS": (("btts_yes", "Yes"), ("btts_no", "No")),
    "OU25": (("over", "Over 2.5"), ("under", "Under 2.5")),
}


def pct1(p: float | None) -> str:
    """Probability as a percentage with one decimal (e.g. 60.1%)."""
    return "—" if p is None else f"{p * 100:.1f}%"


def goals2(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}"


def record_short(rate: dict | None) -> str:
    """'7/10' for a team record; '—' when the team has no current-season history."""
    if not rate or not rate["matches"]:
        return "—"
    return f"{rate['hits']}/{rate['matches']}"


# Outcome identity colours (style.css --out-home / --out-draw / --out-away). They name
# the outcome; they never signal that a value is positive or profitable.
OUTCOME_COLOUR_KEY = {Outcome.HOME: "home", Outcome.DRAW: "draw", Outcome.AWAY: "away"}
_ODDS_ORDER = {"1X2": "home · draw · away", "BTTS": "yes · no", "OU25": "over · under"}


def valid_direction(market: str, direction: str | None) -> str:
    return direction if direction in dict(DIRECTIONS[market]) else DEFAULT_DIRECTION


@dataclass
class OddsView:
    markets: dict[Market, DisplayedMarket]
    league_has_odds: bool


@dataclass
class Snapshot:
    loaded_at: datetime
    results: dict[str, dict[int, dict]]  # basis -> fixture_id -> payload
    odds: dict[int, OddsView]
    standings: dict[int, dict]  # competition_id -> team_id -> official row
    cache_calculated_at: datetime | None
    cache_verified_at: datetime | None
    fixtures_updated_at: datetime | None
    leagues: dict[int, str] = field(default_factory=dict)
    outdated_rows: int = 0  # active cache rows from another engine version
    # Phase 8 CP4R: market-implied baselines resolved on demand for this snapshot's time
    baselines: dict = field(default_factory=dict)
    # Phase 8 identity correction (P8-IDENT): cached payloads left out because they
    # were computed for a matchup the fixture no longer has (awaiting recalculation)
    stale_identity: int = 0
    matchups: dict = field(default_factory=dict)  # fixture -> matchup context, on demand

    @property
    def stale(self) -> bool:
        """True when fixtures were ingested after the cache was last refreshed."""
        return bool(
            self.cache_verified_at
            and self.fixtures_updated_at
            and self.fixtures_updated_at > self.cache_verified_at
        )


@dataclass(frozen=True)
class Page:
    results: list[dict]
    page: int
    pages: int
    total: int
    first: int  # 1-based index of the first fixture on the page (0 if empty)
    last: int

    @property
    def summary(self) -> str:
        if not self.total:
            return ""
        noun = "fixture" if self.total == 1 else "fixtures"
        return f"Showing {self.first}–{self.last} of {self.total} {noun}"


def _identity_gate(conn, results: dict[str, dict[int, dict]]) -> int:
    """Phase 8 identity correction (P8-IDENT): leave out every cached payload computed
    for a matchup the fixture no longer has (teams, home/away order, competition or
    season changed since the cache was refreshed). The payload records the identity it
    was computed for; the current fixture row is authoritative. Such a fixture is shown
    again once the next cache refresh recomputes it - never with the earlier matchup's
    teams, form or estimated goals, and never with another state standing in for it.
    A payload that does not record its identity is kept only while the fixture's
    identity has held throughout its stored life. Since CP9.5-D (P9-CP95D-CACHE) a
    payload of the current identity must also have been computed or re-verified within
    the fixture's current matchup period (``fixture_history.payload_current``)."""
    from diski9.db import fixture_history as fh

    ids = {fid for rows in results.values() for fid in rows}
    current = fh.current_identities(conn, ids)
    verified = cache.verified_times(conn, "overall")
    drop = set()
    for rows in results.values():
        for fid, r in rows.items():
            mine = fh.payload_identity(r)
            if fid not in current or (mine is not None and current[fid] != mine):
                drop.add(fid)
            elif not fh.payload_current(r, fh.load(conn, fid), verified.get(fid)):
                # CP9.5-D: same teams, but computed in an earlier matchup period (a
                # return to an earlier pairing before the next refresh)
                drop.add(fid)
    for rows in results.values():
        for fid in drop:
            rows.pop(fid, None)
    return len(drop)


def _research_gate(conn, results: dict[str, dict[int, dict]]) -> None:
    """Phase 8 CP2B.2: keep only fixtures research may show (``research_visible``):
    the domestic leagues and the main stage of European competitions the owner has
    accepted. Ingested or cached data alone never makes a competition visible."""
    from diski9.leagues import COMPETITIONS, research_visible

    other = {
        fid
        for rows in results.values()
        for fid, r in rows.items()
        if r["fixture"]["competition_id"] not in COMPETITIONS
    }
    stage = (
        dict(conn.execute(select(fixtures.c.id, fixtures.c.round_name)
                          .where(fixtures.c.id.in_(sorted(other)))).all())
        if other else {}
    )  # fmt: skip
    for rows in results.values():
        for fid in [
            f
            for f, r in rows.items()
            if not research_visible(r["fixture"]["competition_id"], stage.get(f))
        ]:
            del rows[fid]  # fmt: skip


def paginate(results: list[dict], page: int, size: int = PAGE_SIZE) -> Page:
    total = len(results)
    pages = max(1, -(-total // size))
    page = min(max(1, page), pages)
    start = (page - 1) * size
    chunk = results[start : start + size]
    return Page(chunk, page, pages, total, start + 1 if chunk else 0, start + len(chunk))


def fill_value_cell(cell: dict, market: str, mv, pick, mode: str, model_available: bool) -> dict:
    """The Screener's model-versus-market cell text for one fixture and market, from a
    :class:`~diski9.odds.value.MarketValue` and its highlighted outcome. Shared by
    "All upcoming matches" (live consensus) and the Weekly Challenge view (the
    frozen round snapshot), so both read identically."""
    if mv is None:
        cell["main"] = "No model" if not model_available else "—"
        return cell
    if mode == "edge" and not mv.complete:
        cell.update(main="Incomplete market", sub="Edge unavailable")
        return cell
    if pick is None:
        cell.update(main="No positive edge" if mode == "edge" else "No positive EV")
        cell["cls"] = "zero"
        return cell
    label = OUTCOME_LABEL[pick.outcome]
    if market == "1X2":  # Home / Draw / Away colours identify the outcome only
        cell["outcome"] = OUTCOME_COLOUR_KEY.get(pick.outcome)
    if mode == "edge":
        cell.update(
            main=f"{label} {edge_text(pick.edge)}",
            sub=f"Market {pct1(pick.market_probability)}",
            cls=sign_class(pick.edge, positive_edge),
        )
    else:
        cell.update(
            main=f"{label} {ev_text(pick.ev)} EV",
            sub=f"at {pick.odds}",
            cls=sign_class(pick.ev, positive_ev),
        )
    return cell


class ScreenerData:
    def __init__(
        self,
        engine: Engine,
        ttl_seconds: float = 300,
        tz: str = "Africa/Johannesburg",
        clock=None,
    ):
        self.engine = engine
        self.clock = clock or (lambda: datetime.now(UTC))
        self.ttl = ttl_seconds
        self.tz = ZoneInfo(tz)
        self._snap: Snapshot | None = None
        self._loaded_monotonic = 0.0
        self._lock = threading.Lock()

    # ------------------------------------------------------------- loading
    def snapshot(self, force: bool = False) -> Snapshot:
        with self._lock:
            if force or self._snap is None or time.monotonic() - self._loaded_monotonic > self.ttl:
                self._snap = self._load()
                self._loaded_monotonic = time.monotonic()
            return self._snap

    def _load(self) -> Snapshot:
        now = self.clock()
        with self.engine.connect() as conn:
            results = {
                basis: {
                    r["fixture"]["id"]: r
                    for r in cache.cached(conn, basis)
                    if datetime.fromisoformat(r["fixture"]["kickoff"]) > now
                }
                for basis in ("overall",)  # Engine 3.0 computes the overall basis only
            }
            _research_gate(conn, results)
            stale_identity = _identity_gate(conn, results)
            ids = set(results["overall"])
            books = load_bookmakers(conn)
            comps_with_odds = {
                r[0]
                for r in conn.execute(
                    select(fixtures.c.competition_id)
                    .join(odds_quotes, odds_quotes.c.fixture_id == fixtures.c.id)
                    .distinct()
                )
            }
            odds: dict[int, OddsView] = {}
            seasons: set[tuple[int, int]] = set()
            for fid in ids:
                payload = results["overall"][fid]
                comp = payload["fixture"]["competition_id"]
                seasons.add((comp, payload["fixture"]["season"]))
                odds[fid] = OddsView(
                    display_consensus(conn, fid, now, books=books), comp in comps_with_odds
                )
            standings = {comp: latest_standings(conn, comp, season) for comp, season in seasons}
            meta = conn.execute(
                select(
                    func.max(screener_results.c.calculated_at),
                    func.min(screener_results.c.verified_at),
                ).where(
                    screener_results.c.superseded_at.is_(None),
                    screener_results.c.engine_version == ENGINE_VERSION,
                    screener_results.c.fixture_id.in_(ids) if ids else false(),
                )
            ).one()
            comp_ids = {c for c, _ in seasons}
            fx_updated = (
                conn.execute(
                    select(func.max(fixtures.c.updated_at)).where(
                        fixtures.c.competition_id.in_(comp_ids)
                    )
                ).scalar()
                if comp_ids
                else None
            )
            leagues = dict(conn.execute(select(competitions.c.id, competitions.c.name)).all())
            outdated = conn.execute(
                select(func.count()).where(
                    screener_results.c.superseded_at.is_(None),
                    screener_results.c.engine_version != ENGINE_VERSION,
                )
            ).scalar()
        return Snapshot(
            now,
            results,
            odds,
            standings,
            meta[0],
            meta[1],
            fx_updated,
            leagues,
            outdated or 0,
            stale_identity=stale_identity,
        )

    # ------------------------------------------------------------ formatting
    def local(self, dt: datetime | str | None, fmt: str = "%a %d %b, %H:%M") -> str:
        """Readable local time, e.g. 'Sat 21 Nov, 14:30' (UTC values are unchanged)."""
        if dt is None:
            return "—"
        if isinstance(dt, str):
            dt = datetime.fromisoformat(dt)
        return dt.astimezone(self.tz).strftime(fmt)

    @property
    def tz_label(self) -> str:
        return self.clock().astimezone(self.tz).strftime("%Z") or str(self.tz)

    def available_leagues(self) -> list[tuple[int, str]]:
        snap = self.snapshot()
        comps = sorted({r["fixture"]["competition_id"] for r in snap.results["overall"].values()})
        return [(c, LEAGUE_SHORT.get(c, snap.leagues.get(c, str(c)))) for c in comps]

    # ------------------------------------------------------------------ rows
    def filtered(
        self,
        market: str,
        leagues: list[int] | None,
        start: date | None,
        end: date | None,
        basis: str,
        direction: str,
        threshold: float | None,
    ) -> list[dict]:
        """Filter first, then rank (deterministic). Fixtures without bookmaker odds
        are kept (they show "No odds"); odds are never a filter."""
        snap = self.snapshot()
        results = list(snap.results.get("overall", {}).values())
        if leagues is not None:
            results = [r for r in results if r["fixture"]["competition_id"] in leagues]
        if start or end:

            def in_range(r: dict) -> bool:
                d = datetime.fromisoformat(r["fixture"]["kickoff"]).astimezone(self.tz).date()
                return (start is None or d >= start) and (end is None or d <= end)

            results = [r for r in results if in_range(r)]
        if threshold is not None:  # Minimum Market Probability, before any ranking
            results = [r for r in results if self.meets_market(market, r, threshold)]
        direction = valid_direction(market, direction)
        if direction in VALUE_DIRECTIONS:
            return self.rank_value(market, results, direction, threshold)
        return rank(results, direction)  # model ranks only order; model-absent last

    def meets_market(self, market: str, r: dict, minimum: float) -> bool:
        """Phase 8 CP3A-3 (OD-4): at least one outcome of the selected market has a
        fresh margin-adjusted consensus probability of at least ``minimum``
        (inclusive). Fixtures without fresh consensus do not qualify; model or
        market-implied estimates are never substituted."""
        ov = self.snapshot().odds.get(r["fixture"]["id"])
        if ov is None:
            return False
        dm = ov.markets[MARKET_OF[market]]
        adj = dm.implied.margin_adjusted if (dm.actionable and dm.implied) else None
        if not adj:
            return False
        return any(
            o in adj and float(adj[o]) >= minimum - 1e-12 for o in MARKET_OUTCOME_ORDER[market]
        )

    # --------------------------------------------------- model vs market value
    def market_value(self, market: str, r: dict, fresh_only: bool = True) -> MarketValue | None:
        """Model baseline vs consensus odds for the fixture's market. The Screener uses
        fresh consensus only (``fresh_only``); the match detail also shows stale prices."""
        gm = r.get("goal_model") or {}
        if not gm.get("available"):
            return None
        ov = self.snapshot().odds.get(r["fixture"]["id"])
        if ov is None:
            return None
        dm = ov.markets[MARKET_OF[market]]
        # Option 1B: prices observed before a recorded fixture change are not actionable
        if dm.status == "unavailable" or (fresh_only and not dm.actionable):
            return None
        return compare(MARKET_OF[market], gm["probabilities"], dm.consensus)

    def value_pick(
        self, market: str, r: dict, direction: str, threshold: float | None
    ) -> tuple[MarketValue | None, OutcomeValue | None]:
        """(market comparison, highlighted outcome). Edge and EV are chosen
        independently over the outcomes whose market probability meets the Minimum
        Market Probability ``threshold`` (all outcomes without one)."""
        mv = self.market_value(market, r)
        if mv is None:
            return None, None
        return mv, (mv.best_ev(threshold) if direction == "ev" else mv.best_edge(threshold))

    def rank_value(
        self, market: str, results: list[dict], direction: str, threshold: float | None
    ) -> list[dict]:
        """Edge / EV ranking over the full filtered set (before pagination). The
        Minimum Market Probability has already filtered the fixtures; here it limits
        which outcomes are considered. Without an independent model no edge or EV
        exists (CP2B.1), so such fixtures go last."""

        def value_of(r: dict) -> tuple[bool, float | None]:
            mv, pick = self.value_pick(market, r, direction, threshold)
            has = mv is not None and (mv.complete if direction == "edge" else True)
            if pick is None:
                return has, None
            return True, pick.ev if direction == "ev" else pick.edge

        return rank_by_value(results, value_of)

    def value_cell(
        self, market: str, r: dict, direction: str, threshold: float | None = None
    ) -> dict[str, Any]:
        """The compact final column: the single strongest outcome (best edge, or best
        EV when ranking by EV). Two short lines plus a hover title with the odds."""
        ov = self.snapshot().odds.get(r["fixture"]["id"])
        status, odds_text = self.odds_summary(ov, MARKET_OF[market])
        mode = "ev" if direction == "ev" else "edge"
        cell: dict[str, Any] = {
            "mode": mode,
            "status": status,
            "main": None,
            "sub": None,
            "cls": "na",
            "title": None,
            "outcome": None,  # 1X2 outcome colour key, set only for a positive value
        }
        if status == "unavailable":
            cell["main"] = odds_text  # "No odds" (league without odds) or "—"
            return cell
        cell["title"] = (
            f"Consensus odds {odds_text} ({_ODDS_ORDER[market]}). Market % has the bookmaker "
            "margin removed. Reference prices, not an offer from any single bookmaker."
        )
        if status == "stale":
            cell.update(main="Prices stale", sub="Not ranked")
            return cell
        dm = ov.markets[MARKET_OF[market]] if ov is not None else None
        if dm is not None and dm.pre_change:  # Option 1B: fresh but not actionable
            cell.update(main="Fixture changed", sub="Not ranked", pre_change=True)
            cell["title"] += " " + FIXTURE_CHANGE_NOTE
            return cell
        mv, pick = self.value_pick(market, r, mode, threshold)
        model_ok = bool((r.get("goal_model") or {}).get("available"))
        return fill_value_cell(cell, market, mv, pick, mode, model_ok)

    def row(self, market: str, r: dict) -> dict[str, Any]:
        """Display-ready values for one fixture row/card (Goal Model 1.0)."""
        snap = self.snapshot()
        f = r["fixture"]
        gm = r.get("goal_model") or {}
        ov = snap.odds.get(f["id"])
        available = bool(gm.get("available"))
        probs = gm.get("probabilities") or {}
        eg = gm.get("estimated_goals") or {}
        out: dict[str, Any] = {
            "id": f["id"],
            "kickoff": self.local(f["kickoff"]),
            "league": LEAGUE_SHORT.get(f["competition_id"], f["competition"]),
            "home": f["home"],
            "away": f["away"],
            "available": available,
            "unavailable_reason": None if available else gm.get("message", "Not available"),
            "estimated_goals": f"{goals2(eg.get('home'))} – {goals2(eg.get('away'))}"
            if available
            else "—",
            "limited": bool(gm.get("early_season")),
        }
        for key, _ in MARKET_KEYS[market]:
            out[f"p_{key}"] = pct1(probs.get(key)) if available else "—"
        mstatus, mtext = self.market_summary(ov, MARKET_OF[market])
        status, odds_text = self.odds_summary(ov, MARKET_OF[market])
        out.update(market=mtext, market_status=mstatus, odds=odds_text, odds_status=status)
        return out

    def odds_summary(self, ov: OddsView | None, market: Market) -> tuple[str, str]:
        if ov is None:
            return "unavailable", "—"
        dm = ov.markets[market]
        if dm.status == "unavailable":
            return "unavailable", "No odds" if not ov.league_has_odds else "—"
        prices = " · ".join(
            str(dm.consensus.outcomes[o].consensus_odds)
            if dm.consensus.outcomes[o].consensus_odds
            else "—"
            for o in MARKET_OUTCOME_ORDER[market]
        )
        return dm.status, prices

    def market_summary(self, ov: OddsView | None, market: Market) -> tuple[str, str]:
        """Market-implied probabilities for the table (same consensus as the odds strip)."""
        if ov is None:
            return "unavailable", "—"
        dm = ov.markets[market]
        if dm.status == "unavailable":
            return "unavailable", "No odds" if not ov.league_has_odds else "—"
        adj = dm.implied.margin_adjusted if dm.implied else None
        if not adj:
            return "unavailable", "—"
        return dm.status, " · ".join(
            f"{float(adj[o]) * 100:.0f}%" for o in MARKET_OUTCOME_ORDER[market]
        )

    def market_baseline(self, fixture_id: int):
        """Phase 8 CP4R: the fixture's market-implied baseline (fresh, historical or
        unavailable) at this snapshot's time, resolved once per snapshot and fixture
        (``screener.market_baseline``). Read-only."""
        from diski9.screener import market_baseline

        snap = self.snapshot()
        hit = snap.baselines.get(fixture_id)
        if hit is None:
            with self.engine.connect() as conn:
                hit = market_baseline.resolve(
                    conn, fixture_id, snap.loaded_at, view=snap.odds.get(fixture_id)
                )
            snap.baselines[fixture_id] = hit
        return hit

    def matchup(self, fixture_id: int) -> dict | None:
        """The fixture's recorded matchup identity context (P8-IDENT): current marker,
        identity and periods (``FixtureHistory.context``), once per snapshot. Read-only."""
        from diski9.db import fixture_history

        snap = self.snapshot()
        if fixture_id not in snap.matchups:
            try:
                with self.engine.connect() as conn:
                    snap.matchups[fixture_id] = fixture_history.load(conn, fixture_id).context()
            except Exception:  # noqa: BLE001 - unknown fixture: identity not established
                snap.matchups[fixture_id] = None
        return snap.matchups[fixture_id]

    def detail(
        self, fixture_id: int, basis: str = "overall"
    ) -> tuple[dict | None, OddsView | None, dict]:
        snap = self.snapshot()
        r = snap.results.get("overall", {}).get(fixture_id)
        if r is None:
            return None, None, {}
        return r, snap.odds.get(fixture_id), snap.standings.get(r["fixture"]["competition_id"], {})
