"""Phase 8 CP2B.2: European research coverage validation (record §15.62).

Offline tooling only; it makes no provider request itself. On the separately
authorised validation day the counted ``/fixtures`` and ``/odds`` requests are
made with ``ApiFootballClient(request_budget=12)``, whose existing guard refuses any
attempt (pages, retries, failures) beyond the hard maximum before it is sent; the
two quota-free ``/status`` checks use a separate client.

* :func:`seed_reference` copies the Champions League / Europa League competition and
  season rows from the recorded research store into a **disposable** football store,
  checking that they are the expected competitions and season.
* :func:`evaluate` measures one competition's matchday against the owner's MVP
  acceptance thresholds, using the production definitions unchanged: the display
  consensus (24-hour freshness, eligible independent bookmaker groups), the live
  market-implied fit (``screener.market_fit.live_fit``), the research gate
  (``leagues.research_visible``) and the domestic Weekly Challenge pool builder.
  It never relaxes a rule to reach a threshold.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select

from diski9.api_football.markets import Market
from diski9.db.schema import competitions, fixtures, seasons
from diski9.leagues import EUROPEAN_COMPETITIONS, european_main_stage

SEASON = 2026
MATCHDAY = "League Stage - 6"
EXPECTED_FIXTURES = 18  # 36 teams: 18 matches per league-phase matchday
# The owner's proposed MVP acceptance thresholds (29 Nov 2026), per competition.
THRESHOLDS = {
    "coverage": 1.0,  # expected main-stage matchday fixtures stored
    "fresh_match_result": 0.80,  # usable, fresh Match Result consensus
    "state_b": 0.50,  # reliable market-implied fit (good or approximate)
}


class ReferenceMismatch(RuntimeError):
    """The recorded rows are not the expected competitions or season."""


def seed_reference(source, target, season: int = SEASON) -> dict[str, Any]:
    """Copy the European competition rows and their ``season`` rows from the recorded
    store (``source``) into a disposable football store (``target``). Both are
    SQLAlchemy engines. Rows already present are left unchanged. No provider request."""
    ids = sorted(EUROPEAN_COMPETITIONS)
    with source.connect() as s:
        comps = {r.id: r for r in s.execute(select(competitions).where(competitions.c.id.in_(ids)))}
        seas = {
            r.competition_id: r
            for r in s.execute(
                select(seasons).where(seasons.c.competition_id.in_(ids), seasons.c.year == season)
            )
        }
    for cid in ids:
        want = EUROPEAN_COMPETITIONS[cid].name
        if cid not in comps or comps[cid].name != want:
            got = comps[cid].name if cid in comps else None
            raise ReferenceMismatch(f"competition {cid}: expected {want!r}, found {got!r}")
        if cid not in seas:
            raise ReferenceMismatch(f"competition {cid}: no season {season} row recorded")
    copied = {"competitions": 0, "seasons": 0}
    with target.begin() as t:
        have_c = set(
            t.execute(select(competitions.c.id).where(competitions.c.id.in_(ids))).scalars()
        )
        have_s = set(
            t.execute(
                select(seasons.c.competition_id).where(
                    seasons.c.competition_id.in_(ids), seasons.c.year == season
                )
            ).scalars()
        )
        for cid in ids:
            if cid not in have_c:
                t.execute(competitions.insert().values(**comps[cid]._mapping))
                copied["competitions"] += 1
            if cid not in have_s:
                t.execute(seasons.insert().values(**seas[cid]._mapping))
                copied["seasons"] += 1
    return {"ids": ids, "season": season, **copied}


@dataclass
class CompetitionReport:
    competition_id: int
    name: str
    matchday: str
    expected: int
    stored: int = 0
    fresh_match_result: int = 0
    state_b_good: int = 0
    state_b_approximate: int = 0
    rejections: Counter = field(default_factory=Counter)
    market_complete: Counter = field(default_factory=Counter)  # fresh markets per fixture
    groups: list[int] = field(default_factory=list)  # 1X2 independent groups per fixture
    bookmakers: list[int] = field(default_factory=list)  # quoting bookmakers per fixture
    ages_hours: list[float] = field(default_factory=list)  # 1X2 observation age
    wrongly_visible: list[int] = field(default_factory=list)  # excluded stages shown
    in_challenge: list[int] = field(default_factory=list)  # in a Weekly Challenge pool

    @property
    def state_b(self) -> int:
        return self.state_b_good + self.state_b_approximate

    def share(self, n: int) -> float:
        return n / self.expected if self.expected else 0.0

    def checks(self) -> dict[str, bool]:
        return {
            "coverage": self.share(self.stored) >= THRESHOLDS["coverage"],
            "fresh_match_result": self.share(self.fresh_match_result)
            >= THRESHOLDS["fresh_match_result"],
            "state_b": self.share(self.state_b) >= THRESHOLDS["state_b"],
            "no_excluded_stage_visible": not self.wrongly_visible,
            "no_challenge_pathway": not self.in_challenge,
        }

    @property
    def meets_thresholds(self) -> bool:
        return all(self.checks().values())


def evaluate(
    engine,
    competition_id: int,
    now: datetime,
    matchday: str = MATCHDAY,
    expected: int = EXPECTED_FIXTURES,
    season: int = SEASON,
    *,
    config,
) -> CompetitionReport:
    """Measure one competition's matchday at ``now`` (read-only). ``config`` is the
    challenge configuration the pool check is built with (the bound schedule's)."""
    from diski9.app.data import LEAGUE_SHORT
    from diski9.challenge.roundsheet import build_live_snapshot
    from diski9.leagues import research_visible
    from diski9.odds.consensus import load_bookmakers
    from diski9.odds.display import display_consensus
    from diski9.screener import market_fit

    cfg = EUROPEAN_COMPETITIONS[competition_id]
    rep = CompetitionReport(competition_id, cfg.name, matchday, expected)
    with engine.connect() as conn:
        books = load_bookmakers(conn)
        rows = conn.execute(
            select(fixtures.c.id, fixtures.c.round_name, fixtures.c.kickoff_utc).where(
                fixtures.c.competition_id == competition_id, fixtures.c.season == season
            )
        ).all()
        day = [r for r in rows if r.round_name == matchday]
        rep.stored = len(day)
        for r in day:
            markets = display_consensus(conn, r.id, now, books=books)
            fresh = [m for m, dm in markets.items() if dm.status == "fresh"]
            rep.market_complete[len(fresh)] += 1
            dm = markets.get(Market.MATCH_RESULT)
            if dm is not None and dm.status == "fresh" and dm.consensus is not None:
                rep.fresh_match_result += dm.challenge_eligible
                rep.groups.append(dm.consensus.sources)
                rep.bookmakers.append(
                    len({b for o in dm.consensus.outcomes.values() for b in o.bookmaker_ids})
                )
                if dm.age_hours is not None:
                    rep.ages_hours.append(round(dm.age_hours, 2))
            fit = market_fit.live_fit(r.id, _View(markets, bool(markets)))
            if fit.reliable:
                if fit.status == "good":
                    rep.state_b_good += 1
                else:
                    rep.state_b_approximate += 1
            else:
                rep.rejections[fit.reason or "unknown"] += 1
        # a stage outside the allowlist must never be shown, whatever the switch says
        rep.wrongly_visible = [
            r.id
            for r in rows
            if not european_main_stage(r.round_name)
            and research_visible(competition_id, r.round_name)
        ]
    if day:
        start = min(r.kickoff_utc for r in day) - timedelta(days=1)
        end = max(r.kickoff_utc for r in day) + timedelta(days=1)
        ids = {r.id for r in rows}
        for comps in (None, [competition_id]):
            snap = build_live_snapshot(
                engine,
                now,
                start,
                end,
                "CP2B2-CHECK",
                LEAGUE_SHORT,
                config,  # the caller's (bound schedule's); it never admits a league
                competitions=comps,
                include_unpriced=True,
            )
            rep.in_challenge += [f.fixture_id for f in snap.fixtures if f.fixture_id in ids]
    return rep


@dataclass(frozen=True)
class _View:  # the shape ``market_fit.live_fit`` reads (``app.data.OddsView``)
    markets: dict
    league_has_odds: bool


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else f"{n}/0"


def report_markdown(
    reports: list[CompetitionReport], requests: dict[str, int] | None = None
) -> str:
    """The validation report: counts, denominators and percentages per competition."""
    out = [
        "| Measure | " + " | ".join(r.name for r in reports) + " |",
        "|---|" + "---|" * len(reports),
    ]

    def row(label, fn):
        out.append(f"| {label} | " + " | ".join(fn(r) for r in reports) + " |")

    row("Expected matchday fixtures", lambda r: str(r.expected))
    row("Stored (coverage, needs 100%)", lambda r: _pct(r.stored, r.expected))
    row(
        "Fresh Match Result consensus (needs 80%)", lambda r: _pct(r.fresh_match_result, r.expected)
    )
    row("State B, good + approximate (needs 50%)", lambda r: _pct(r.state_b, r.expected))
    row("  of which good", lambda r: str(r.state_b_good))
    row("  of which approximate", lambda r: str(r.state_b_approximate))
    row(
        "State C reasons",
        lambda r: ", ".join(f"{k} {v}" for k, v in sorted(r.rejections.items())) or "none",
    )
    row(
        "Fresh markets per fixture (of 3)",
        lambda r: ", ".join(f"{k}: {v}" for k, v in sorted(r.market_complete.items())) or "-",
    )
    row("Independent groups, 1X2 (min / median / max)", lambda r: _spread(r.groups))
    row("Bookmakers quoting 1X2 (min / median / max)", lambda r: _spread(r.bookmakers))
    row("1X2 observation age, hours (max)", lambda r: str(max(r.ages_hours, default="-")))
    row("Excluded stages visible (needs 0)", lambda r: str(len(r.wrongly_visible)))
    row("In a Weekly Challenge pool (needs 0)", lambda r: str(len(r.in_challenge)))
    row("Meets all thresholds", lambda r: "yes" if r.meets_thresholds else "no")
    if requests:
        out += ["", "Requests: " + ", ".join(f"{k} {v}" for k, v in requests.items())]
    return "\n".join(out)


def _spread(xs: list[int]) -> str:
    if not xs:
        return "-"
    s = sorted(xs)
    return f"{s[0]} / {s[len(s) // 2]} / {s[-1]}"
