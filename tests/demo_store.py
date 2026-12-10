"""A small demonstration store for the four-stage Match Lab (CP9.6-B/C).

The hypothetical Example League's eight rounds (``screener.example_league``: ten fictional
teams, forty results) loaded as the Premier League's current season through the real
ingestion, odds reconciliation and screener cache, so every stage renders as in
production: a fully rated league (Power & Tempo scores and charts), Goal Model
estimates, bookmaker prices, form, positions and head-to-head.

Hypothetical teams and results, for tests and screenshots only. Clock: ``NOW``, just
after round 8; round 9 (Brookvale v Ashford and four more) is upcoming.
"""

from __future__ import annotations

from datetime import timedelta

from diski9.db import make_engine, upgrade
from diski9.ingestion.fixtures import store_fixtures
from diski9.odds.collect import OddsPage, reconcile_pages
from diski9.screener import cache
from diski9.screener import example_league as ex

from .factories import fixture_item, full_book, odds_item, seed_competition

EPL = 39
NOW = ex.CUTOFF + timedelta(hours=2)
ROUND9 = (("Brookvale", "Ashford"), ("Glenmoor", "Carrow"), ("Harwick", "Lowmoor"),
          ("Fairhaven", "Elmstead"), ("Dunmere", "Kestrel"))  # fmt: skip
FIXTURES = {pair: 9001 + i for i, pair in enumerate(ROUND9)}
MAIN = FIXTURES[("Brookvale", "Ashford")]
OTHER = FIXTURES[("Glenmoor", "Carrow")]
# earlier meetings for the head-to-head card (previous seasons; never used by the Goal
# Model, form or Power & Tempo, which read the current season only)
PAST = (  # (season, days before the season start, home, away, home goals, away goals)
    (2025, 110, "Ashford", "Brookvale", 2, 1),
    (2025, 230, "Brookvale", "Ashford", 1, 1),
    (2024, 120, "Brookvale", "Ashford", 0, 2),
    (2024, 250, "Ashford", "Brookvale", 3, 2),
    (2023, 120, "Brookvale", "Ashford", 2, 0),
    (2025, 140, "Carrow", "Glenmoor", 1, 0),
)
PRICES = {  # (home, draw, away), plausible prices per round-9 match
    MAIN: ("2.55", "3.60", "2.70"),
    OTHER: ("1.95", "3.70", "3.80"),
}


def _named(item: dict) -> dict:
    for side in ("home", "away"):
        t = item["teams"][side]
        t["name"] = ex.NAMES[t["id"] - 1]
    return item


def build(path) -> str:
    """Create the store at ``path`` and return its URL."""
    url = f"sqlite:///{path}"
    upgrade(url)
    eng = make_engine(url)
    items = [
        _named(
            fixture_item(
                m.fixture_id,
                m.home_id,
                m.away_id,
                league=EPL,
                season=2026,
                kickoff=m.kickoff,
                ft=(m.home_goals, m.away_goals),
                round_name=f"Regular Season - {m.round_name.split()[-1]}",
            )
        )  # fmt: skip
        for m in ex.matches()
    ]
    for k, (season, back, h, a, hg, ag) in enumerate(PAST):
        items.append(_named(fixture_item(8001 + k, ex.ID[h], ex.ID[a], league=EPL,
                                         season=season,
                                         kickoff=ex.START - timedelta(days=back + 365 * (2025 - season)),
                                         ft=(hg, ag), round_name="Regular Season - 20")))  # fmt: skip
    ko = ex.START + timedelta(days=7 * 8)
    for (h, a), fid in FIXTURES.items():
        items.append(_named(fixture_item(fid, ex.ID[h], ex.ID[a], league=EPL, season=2026,
                                         kickoff=ko, status="NS",
                                         round_name="Regular Season - 9")))  # fmt: skip
    pages = [
        OddsPage(
            NOW - timedelta(hours=1),
            [
                odds_item(
                    fid,
                    {b: full_book(home=p[0], draw=p[1], away=p[2]) for b in (8, 11, 4)},
                    league=EPL,
                    season=2026,
                    kickoff=ko,
                    update=(NOW - timedelta(hours=1)).isoformat(),
                )  # fmt: skip
                for fid, p in PRICES.items()
            ],
        )
    ]
    with eng.begin() as conn:
        seed_competition(conn, EPL, years=(2023, 2024, 2025, 2026), name="Premier League")
        store_fixtures(conn, items, lambda: NOW - timedelta(hours=2))
        reconcile_pages(conn, EPL, 2026, pages, clock=lambda: NOW - timedelta(hours=1))
        cache.refresh(conn, list(FIXTURES.values()), NOW, NOW)
    return url
