"""A deterministic synthetic football store for the CP9.4-A football tools tests.

Built with the real migrations, the real fixture ingestion (``store_fixtures``), the
real odds reconciliation and the real screener cache refresh, exactly as production
fills it - so the tools read rows of the production shape. Writes happen only while
building; the tools then open the file read-only.

Clock: ``NOW`` = 2026-11-15 12:00 UTC (``factories.T0``).

Golden fixtures:

* ``FIX_A`` Liverpool v Chelsea (EPL, +3 d): Goal Model available -> **State A**;
  priced too, but State A wins (never both).
* ``FIX_B`` Arsenal v Sunderland (EPL, +4 d): Sunderland has one current-season
  match, so no Goal Model prediction; fresh three-group consensus -> **State B**.
* ``FIX_C`` Manchester City v Leeds United (EPL, +5 d): no prediction, no prices ->
  **State C**.

Also: a Kaizer Chiefs v Orlando Pirates PSL fixture (aliases), a hidden Champions
League fixture Liverpool v Real Madrid (switch off), a postponed and a past fixture
whose result was never recorded, and two official standings snapshots.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import insert

from diski9.db import make_engine, upgrade
from diski9.db.schema import ingestion_runs, standings_snapshots
from diski9.ingestion.fixtures import store_fixtures
from diski9.odds.collect import OddsPage, reconcile_pages
from diski9.screener import cache

from .factories import T0, fixture_item, full_book, odds_item, seed_competition

NOW = T0
DAY = timedelta(days=1)
EPL, PSL, UCL = 39, 288, 2

LIVERPOOL, CHELSEA, ARSENAL, MAN_UTD, MAN_CITY, SPURS = 40, 49, 42, 33, 50, 47
SUNDERLAND, LEEDS, REAL_MADRID = 746, 63, 541
CHIEFS, PIRATES = 2690, 2699
NAMES = {
    LIVERPOOL: "Liverpool",
    CHELSEA: "Chelsea",
    ARSENAL: "Arsenal",
    MAN_UTD: "Manchester United",
    MAN_CITY: "Manchester City",
    SPURS: "Tottenham",
    SUNDERLAND: "Sunderland",
    LEEDS: "Leeds United",
    REAL_MADRID: "Real Madrid",
    CHIEFS: "Kaizer Chiefs",
    PIRATES: "Orlando Pirates",
}
FILLERS = list(range(901, 911))  # other EPL clubs, for the league average
PSL_FILLERS = list(range(951, 957))

FIX_A, FIX_B, FIX_C = 7001, 7002, 7003
FIX_PSL, FIX_UCL = 7004, 7005
FIX_POSTPONED, FIX_UNRECORDED = 7006, 7007
FIX_A_LATER = 7008  # Liverpool's next EPL match after FIX_A (upcoming schedule)
H2H_IDS = (7101, 7102)  # earlier Liverpool v Chelsea meetings (last season)


def _named(item: dict) -> dict:
    for side in ("home", "away"):
        t = item["teams"][side]
        t["name"] = NAMES.get(t["id"], f"Club {t['id']}")
    return item


def build(path) -> str:
    """Create the store at ``path`` and return its URL."""
    url = f"sqlite:///{path}"
    upgrade(url)
    eng = make_engine(url)
    items: list[dict] = []
    fid = 1

    def add(h, a, hg, ag, when, league=EPL, season=2026, status="FT", rnd=None):
        nonlocal fid
        items.append(
            _named(
                fixture_item(
                    fid,
                    h,
                    a,
                    league=league,
                    season=season,
                    kickoff=when,
                    ft=(hg, ag),
                    status=status,
                    round_name=rnd or "Regular Season - 1",
                )
            )
        )
        fid += 1

    # current-season EPL results: each named club plays fillers (home and away)
    t = NOW - 120 * DAY
    named = [LIVERPOOL, CHELSEA, ARSENAL, MAN_UTD, MAN_CITY, SPURS]
    for i in range(6):
        for j, club in enumerate(named):
            f = FILLERS[(i + j) % len(FILLERS)]
            hg, ag = ((2, 1), (1, 1), (0, 1), (3, 0))[(i + j) % 4]
            add(club, f, hg, ag, t)
            t += timedelta(hours=7)
            add(f, club, ag, hg, t)
            t += timedelta(hours=7)
    for i in range(10):  # filler-v-filler matches, for the league average
        add(FILLERS[i], FILLERS[(i + 3) % 10], (1, 2, 0, 3)[i % 4], (1, 0, 2, 1)[i % 4], t)
        t += DAY
    add(SUNDERLAND, FILLERS[0], 1, 0, NOW - 20 * DAY)  # promoted: one EPL match only
    # Liverpool's recent run: three matches inside FIX_A's preceding 14 days
    add(LIVERPOOL, FILLERS[1], 2, 0, NOW - 9 * DAY)
    add(FILLERS[2], LIVERPOOL, 1, 1, NOW - 6 * DAY)
    add(LIVERPOOL, FILLERS[3], 3, 1, NOW - 3 * DAY)
    # last-season meetings and league results (Goal Model prior)
    for k, (hid, (hg, ag)) in enumerate(zip(H2H_IDS, ((2, 2), (1, 0)), strict=True)):
        h, a = (LIVERPOOL, CHELSEA) if k == 0 else (CHELSEA, LIVERPOOL)
        items.append(
            _named(
                fixture_item(hid, h, a, league=EPL, season=2025,
                             kickoff=NOW - (300 - 60 * k) * DAY, ft=(hg, ag))
            )
        )  # fmt: skip
    for i in range(20):
        add(FILLERS[i % 10], FILLERS[(i + 1) % 10], (2, 1, 0)[i % 3], (0, 1, 1)[i % 3],
            NOW - (400 - i) * DAY, season=2025)  # fmt: skip
    # PSL
    for i in range(6):
        add(CHIEFS, PSL_FILLERS[i], 1, 0, NOW - (60 - i) * DAY, league=PSL)
        add(PSL_FILLERS[i], PIRATES, 0, 2, NOW - (50 - i) * DAY, league=PSL)

    upcoming = [
        (FIX_A, LIVERPOOL, CHELSEA, EPL, NOW + 3 * DAY, "NS"),
        (FIX_B, ARSENAL, SUNDERLAND, EPL, NOW + 4 * DAY, "NS"),
        (FIX_C, MAN_CITY, LEEDS, EPL, NOW + 5 * DAY, "NS"),
        (FIX_PSL, CHIEFS, PIRATES, PSL, NOW + 6 * DAY, "NS"),
        (FIX_A_LATER, SPURS, LIVERPOOL, EPL, NOW + 10 * DAY, "NS"),
        (FIX_POSTPONED, LIVERPOOL, ARSENAL, EPL, NOW - 1 * DAY, "PST"),
        (FIX_UNRECORDED, MAN_UTD, LIVERPOOL, EPL, NOW - 2 * DAY, "NS"),
    ]
    for f, h, a, league, when, status in upcoming:
        items.append(_named(fixture_item(f, h, a, league=league, season=2026, kickoff=when,
                                         status=status)))  # fmt: skip
    items.append(
        _named(fixture_item(FIX_UCL, LIVERPOOL, REAL_MADRID, league=UCL, season=2026,
                            kickoff=NOW + 1 * DAY, status="NS", round_name="League Stage - 5"))
    )  # fmt: skip

    with eng.begin() as conn:
        seed_competition(conn, EPL, years=(2025, 2026), name="English Premier League")
        seed_competition(conn, PSL, years=(2025, 2026), name="South African Premiership")
        seed_competition(conn, UCL, years=(2026,), name="UEFA Champions League")
        store_fixtures(conn, items, lambda: NOW - 2 * timedelta(hours=1))
        books = {b: full_book(home=h) for b, h in ((8, "2.10"), (11, "2.15"), (4, "2.05"))}
        pages = [
            OddsPage(
                NOW - timedelta(hours=1),
                [
                    odds_item(FIX_A, books, kickoff=NOW + 3 * DAY,
                              update="2026-11-15T10:00:00+00:00"),
                    odds_item(FIX_B, books, kickoff=NOW + 4 * DAY,
                              update="2026-11-15T10:00:00+00:00"),
                ],
            )
        ]  # fmt: skip
        reconcile_pages(conn, EPL, 2026, pages, clock=lambda: NOW - timedelta(hours=1))
        cache.refresh(conn, [FIX_A, FIX_B, FIX_C, FIX_PSL, FIX_A_LATER], NOW, NOW)
        for retrieved, shift in ((NOW - 30 * DAY, 1), (NOW - 1 * DAY, 0)):
            order = [LIVERPOOL, ARSENAL, CHELSEA, MAN_CITY, MAN_UTD, SPURS, SUNDERLAND, LEEDS]
            if shift:
                order = order[1:2] + order[:1] + order[2:]  # Arsenal top a month ago
            for rank, team in enumerate(order, start=1):
                conn.execute(
                    insert(standings_snapshots).values(
                        competition_id=EPL, season=2026, team_id=team, rank=rank,
                        points=40 - 3 * rank, played=13, won=12 - rank, drawn=1,
                        lost=rank, goals_for=30 - rank, goals_against=10 + rank,
                        goal_difference=20 - 2 * rank, form="WWDLW", description=None,
                        group_name=None, provider_updated_at=retrieved,
                        retrieved_at=retrieved, snapshot_hash=f"h{shift}",
                    )
                )  # fmt: skip
        conn.execute(
            insert(ingestion_runs).values(
                job="ingest_fixtures", competition_id=EPL, season=2026,
                started_at=NOW - 3 * timedelta(hours=1), finished_at=NOW - 2 * timedelta(hours=1),
                status="complete",
            )
        )  # fmt: skip
    eng.dispose()
    return url


__all__ = [name for name in dir() if name.isupper() or name == "build"]
_ = Decimal  # kept for callers composing expected decimals
