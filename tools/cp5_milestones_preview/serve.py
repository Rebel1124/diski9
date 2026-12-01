"""CP5 milestone preview (development tool, not production; record §15.77).

Renders the real Current-card milestone strip and History summary from read-service objects
(no database) with the app's own assets, for screenshots and the browser checks in
``check.js``. Usage:

  .venv/bin/python tools/cp5_milestones_preview/serve.py \
      zero,exact,all,completed,review,history 8774
  NODE_PATH=$(npm root -g) node tools/cp5_milestones_preview/check.js   # expects port 8774
"""

import sys
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import dash
from dash import html

from diski9.app.challenge import history_ui as hu
from diski9.app.challenge import pages, persist
from diski9.backend.services import challenge_history as ch
from diski9.backend.services import leaderboards as lb

START, AT = date(2026, 12, 6), datetime(2026, 12, 6, 10, tzinfo=UTC)
ASSETS = str(Path(__file__).resolve().parents[2] / "src" / "diski9" / "app" / "assets")


def row(pts, rank=4, played=6, rec=4, top10=2):
    return lb.ChampionshipRow(rank, False, "dsg", played, rec, top10, pts, Decimal("0.6"), True)


BASE = lb.ChampionshipBoard(
    stream="beta", name="Championship Dec-26", status="in_progress", start_date=START,
    counted_rounds=6, rounds_required=10, under_review=False, review_reasons=(),
    corrected_after_completion=False, corrected_with_fewer_rounds=False, version=6,
    published_at=AT, champions=(), no_champion=False, pending_assignment=0, rows=(),
    total=1, page=1, pages=1, page_size=1, me=row(225), me_page=1, me_status="ranked",
    championships=(),
)  # fmt: skip

STATES = {
    "upcoming": ("Upcoming: no championship yet", replace(BASE, name=None, status=None,
                 start_date=None, me=None, me_status=None, counted_rounds=0)),
    "zero": ("Active, zero points (no ranked round yet)", replace(BASE, counted_rounds=1,
             me=None, me_status="not_entered")),
    "below": ("Below Milestone I (90)", replace(BASE, counted_rounds=2, me=row(90, 6, 2, 1, 1))),
    "exact": ("Exactly on Milestone II (300)", replace(BASE, counted_rounds=5,
              me=row(300, 4, 5, 3, 2))),
    "between": ("Between milestones (225)", BASE),
    "all": ("All three reached (640)", replace(BASE, counted_rounds=9, me=row(640, 1, 9, 7, 6))),
    "completed": ("Completed championship (410)", replace(BASE, name="Championship Oct-26",
                  status="completed", counted_rounds=10, me=row(410, 4, 10, 6, 4))),
    "review": ("Under review: last published (360)", replace(BASE, counted_rounds=7,
               under_review=True, me=row(360, 5, 7, 4, 3))),
}  # fmt: skip


def card(cb):
    persist.backend_of = lambda s: SimpleNamespace(engine=None, show_development=False)
    persist.participant = lambda s: object()
    lb.championship_board = lambda *a, **k: cb
    return pages.current_championship_card(None, None)


def history():
    s = ch.PersonalStats(
        stream="beta", scope=None, counted_rounds=24, played=20, missed=4, recoveries=8,
        recovery_rate=Decimal("0.4000"), qualifying_top10=5, allocated=Decimal("2000.00"),
        returned=Decimal("1712.40"), net=Decimal("-287.60"), roi=Decimal("-0.1438"),
        refunded_entries=0, void_rounds=0, not_counted_entries=0, awaiting_results=0,
        practice_entries=0, practice_recoveries=0, under_review=False, standings=(
            ch.ChampionshipStanding("Championship Dec-26", "in_progress", 3, False, 225, 6, START),
            ch.ChampionshipStanding("Championship Oct-26", "completed", 4, False, 520, 10,
                                    date(2026, 10, 3)),
            ch.ChampionshipStanding("Championship Aug-26", "completed", 11, False, 135, 9,
                                    date(2026, 8, 1)),
            ch.ChampionshipStanding("Championship Jun-26", "completed", 6, False, 310, 10,
                                    date(2026, 6, 6)),
        ), allocation_series=(), points_championship=None, points_series=())  # fmt: skip
    return hu.summary(s)


keys = sys.argv[1].split(",") if len(sys.argv) > 1 else list(STATES)
blocks = []
for k in keys:
    if k == "history":
        blocks += [
            html.Div("History: milestone beside each championship", className="shot-label"),
            history(),
        ]
    else:
        label, cb = STATES[k]
        blocks += [html.Div(label, className="shot-label"), card(cb)]
app = dash.Dash(__name__, assets_folder=ASSETS)
app.layout = html.Div(blocks, className="ch-page", style={"maxWidth": "860px", "margin": "0 auto",
                                                          "padding": "16px"})  # fmt: skip
app.index_string = app.index_string.replace(
    "</head>",
    "<style>.shot-label{font:600 11px system-ui;color:#8b98a5;text-transform:"
    "uppercase;letter-spacing:.06em;margin:16px 0 6px}</style></head>",
)
if __name__ == "__main__":
    app.run(port=int(sys.argv[2]) if len(sys.argv) > 2 else 8765, debug=False)
