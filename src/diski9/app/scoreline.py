"""Match Lab scoreline grid (Phase 8 CP3B-2): the Diski 9 model baseline's chance of
each score from 0-0 to 5-5, the chance of every other score, and how the familiar
markets add up.

Presentation only. Each cell is P(home scores i) x P(away scores j) from the Goal Model's
own Poisson function (``goal_model.poisson_pmf``) - the model treats the two teams'
goals as independent. Nothing is truncated or renormalised: the probability of all other
scores (6+ goals for either team) is shown separately, and each market total is the
existing production figure (``goal_model.markets``), so the grid and the rest of the
Match Lab always agree.
"""

from __future__ import annotations

from dash import dcc, html

from diski9.screener import goal_model as gm

SIZE = 6  # goals 0..5 for each team

# which scorelines belong to each market outcome (home goals i, away goals j)
OUTCOMES = {
    "home": lambda i, j: i > j,
    "draw": lambda i, j: i == j,
    "away": lambda i, j: i < j,
    "btts_yes": lambda i, j: i > 0 and j > 0,
    "btts_no": lambda i, j: i == 0 or j == 0,
    "over": lambda i, j: i + j >= 3,
    "under": lambda i, j: i + j <= 2,
}
GROUPS = (
    ("Match result", (("home", "Home win"), ("draw", "Draw"), ("away", "Away win"))),
    ("Both teams to score", (("btts_yes", "Yes"), ("btts_no", "No"))),
    ("Goals", (("over", "Over 2.5"), ("under", "Under 2.5"))),
)


def grid(lambda_home: float, lambda_away: float) -> list[list[float]]:
    """cells[i][j] = P(home scores i) x P(away scores j), i, j = 0..5 (unrounded)."""
    ph, pa = gm.poisson_pmf(lambda_home, SIZE), gm.poisson_pmf(lambda_away, SIZE)
    return [[ph[i] * pa[j] for j in range(SIZE)] for i in range(SIZE)]


def analyse(lambda_home: float, lambda_away: float) -> dict:
    """The grid, the chance of all other scores, the most likely displayed score and, per
    market outcome, the part from displayed scores and the part from other scores. The
    total is the production market probability."""
    cells = grid(lambda_home, lambda_away)
    inside = sum(map(sum, cells))
    markets = gm.markets(lambda_home, lambda_away)
    rows = {}
    for key, rule in OUTCOMES.items():
        shown = sum(cells[i][j] for i in range(SIZE) for j in range(SIZE) if rule(i, j))
        rows[key] = {"shown": shown, "other": markets[key] - shown, "total": markets[key]}
    top = max(((i, j) for i in range(SIZE) for j in range(SIZE)), key=lambda c: cells[c[0]][c[1]])
    return {"cells": cells, "inside": inside, "other": 1.0 - inside, "top": top, "rows": rows}


def _pct(x: float) -> str:
    # display only: a float residue such as -1e-17 is shown as 0.0%, never "-0.0%"
    return f"{100 * x + 0.0:.1f}%" if round(100 * x, 1) != 0 else "0.0%"


def _cell_class(i: int, j: int, top: tuple[int, int]) -> str:
    kind = "sc-home" if i > j else ("sc-draw" if i == j else "sc-away")
    return f"num sc-cell {kind}" + (" sc-top" if (i, j) == top else "")


def section(home: str, away: str, lambda_home: float, lambda_away: float) -> html.Div:
    a = analyse(lambda_home, lambda_away)
    cells, top = a["cells"], a["top"]
    head = [
        html.Tr([html.Th(""), html.Th("Away goals →", colSpan=SIZE, className="sc-axis")]),
        html.Tr(
            [html.Th("Home ↓", className="sc-axis sc-corner")]
            + [html.Th(str(j), className="num", scope="col") for j in range(SIZE)]
        ),
    ]
    body = [
        html.Tr(
            [html.Th(str(i), className="num", scope="row")]
            + [html.Td(_pct(cells[i][j]), className=_cell_class(i, j, top)) for j in range(SIZE)]
        )
        for i in range(SIZE)
    ]
    legend = html.Div(
        [
            html.Span([html.Span(className="sc-swatch sc-home"), f"{home} win"]),
            html.Span([html.Span(className="sc-swatch sc-draw"), "Draw"]),
            html.Span([html.Span(className="sc-swatch sc-away"), f"{away} win"]),
            html.Span([html.Span(className="sc-swatch sc-top"), "Most likely score"]),
        ],
        className="sc-legend small",
    )
    recon = []
    for title, outcomes in GROUPS:
        recon.append(html.Tr(html.Td(title, colSpan=4, className="grid-sub")))
        for key, label in outcomes:
            r = a["rows"][key]
            recon.append(html.Tr([html.Td(label), html.Td(_pct(r["shown"]), className="num"),
                                  html.Td(_pct(r["other"]), className="num"),
                                  html.Td(_pct(r["total"]), className="num")]))  # fmt: skip
    ti, tj = top
    grid_col = html.Div(
        [
            html.P("5. Scoreline chances - Diski 9 model baseline", className="explain sc-title"),
            html.Div(
                html.Table([html.Thead(head), html.Tbody(body)], className="grid compact sc-grid"),
                className="sc-wrap",
            ),  # fmt: skip
            legend,
            html.P(
                [
                    "Other scores (6 or more goals for either team): ",
                    html.Strong(_pct(a["other"])),
                    ". They are counted in the market totals, not left out.",
                ],
                className="small",
            ),
        ],
        className="sc-col sc-col-grid",
    )
    recon_col = html.Div(
        [
            html.P("6. Adding up the scores gives each market", className="explain sc-title"),
            html.Table(
                [
                    html.Thead(
                        html.Tr(
                            [
                                html.Th(""),
                                html.Th("Scores shown", className="num"),
                                html.Th("Other scores", className="num"),
                                html.Th("Model total", className="num"),
                            ]
                        )
                    ),
                    html.Tbody(recon),
                ],
                className="grid compact sc-recon",
            ),
        ],
        className="sc-col sc-col-recon",
    )
    return html.Div(
        [
            html.P(
                f"Based on the model's estimated goals ({gm_goals(lambda_home)} and "
                f"{gm_goals(lambda_away)}), not on any Your View adjustment. Each cell is the "
                "chance of that exact score: the home team's chance of scoring that many goals "
                "× the away team's. This treats the two teams' goals as independent. Adding up "
                "the right cells, plus other scores, gives each market's model total.",
                className="muted small",
            ),
            html.Div([grid_col, recon_col], className="sc-pair"),
            html.P(
                f"The most likely single score is {ti}-{tj} ({_pct(cells[ti][tj])}), but that is "
                "not a prediction of the result: most of the chance is spread over other "
                "scores. A displayed 0.0% may represent a very small probability rather than an "
                "impossible outcome. Displayed percentages may not add up exactly due to "
                "rounding.",
                className="muted small",
            ),
            html.P(
                [
                    "Learn more: ",
                    dcc.Link(
                        "From goals to match probabilities",
                        href="/learn#tg-probabilities",
                        className="ch-lab-link",
                    ),
                    " in the Training Ground.",
                ],
                className="small tg-learn",
            ),  # fmt: skip
        ],
        className="sc-section",
    )


def gm_goals(x: float) -> str:
    return f"{x:.2f}"
