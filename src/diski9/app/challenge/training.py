"""Training Ground (Phase 8 CP3B-1, route ``/learn``): seven short topic cards.

Level 1 of the approved educational material (record §15.50): simple fundamentals
for a football fan. The full CP3B-0 research stays in ``docs/research`` (Level 3).
The page is static apart from its worked numbers, which are computed here by the
existing production functions - the challenge engine (``structured.evaluate_groups``),
margin removal (``odds.implied.normalise``), edge and EV (``odds.value``) and the Goal
Model (``methodology.worked_example``) - so the lessons always agree with the app.

Every card reads on its own when collapsed: a number, a title and a one-line takeaway.
Direct links use ``/learn#tg-<topic>``; ``assets/diski9.js`` opens the linked card.
"""

from __future__ import annotations

from decimal import Decimal

from dash import dcc, html

from diski9.api_football.markets import Outcome
from diski9.challenge.config import A3_432_V1
from diski9.challenge.portfolio import Precision
from diski9.challenge.structured import evaluate_groups
from diski9.odds.implied import normalise
from diski9.odds.value import edge_pp, expected_value

from ..methodology import worked_example
from . import components as c

# ---------------------------------------------------------------- worked numbers
# The CP3B-0 illustrative portfolio (a valid A3 portfolio with one high-risk underdog)
EXAMPLE = (0.85, 0.80, 0.75, 0.65, 0.55, 0.50, 0.45, 0.25, 0.15)
SIZES = tuple(b.selections for b in A3_432_V1.buckets)  # 4 / 3 / 2
STAKES = tuple(b.credits for b in A3_432_V1.buckets)  # 40 / 30 / 20
NINE = A3_432_V1.nine_fold_credits  # 10
DISADVANTAGE = 0.05  # hypothetical per-pick pricing disadvantage (not an observed margin)
LADDER_CHANCE = 0.75
LADDER = (1, 2, 3, 4, 9)
TWO_WAY_ODDS = Decimal("1.90")
VIEWS = (0.52, 0.55)
LONGSHOT = (0.15, 0.12)  # estimated, actual (optional detail in topic 7)


def example_odds(q: float, d: float = DISADVANTAGE) -> Decimal:
    """Reference odds with a hypothetical uniform per-pick disadvantage: (1 - d) / q
    (the CP3B-0 research construction)."""
    return Decimal(repr(round(1.0 - d, 12))) / Decimal(repr(q))


def portfolio_example() -> dict:
    """A (100 on the nine-fold) against B (40/30/20/10) on the same nine picks, from the
    production engine with the approved settlement rounding."""
    legs = [(q, example_odds(q)) for q in EXAMPLE]
    groups, k = [], 0
    for n in SIZES:
        groups.append(legs[k : k + n])
        k += n
    b = evaluate_groups(groups, STAKES, NINE, Decimal("100.00"), Precision.SETTLEMENT)
    a = evaluate_groups(groups, (0, 0, 0), 100, Decimal("100.00"), Precision.SETTLEMENT)

    def stats(ev) -> dict:
        return {
            "any": sum(s.probability for s in ev.states if s.gross > 0),
            "recover": sum(s.probability for s in ev.states if s.gross >= 100),
            "ahead": sum(s.probability for s in ev.states if s.gross > 100),
        }

    return {
        "A": stats(a),
        "B": stats(b),
        "payouts": [x.payout for x in b.buckets],
        "nine_a": a.nine_fold.payout,
        "p_nine": a.nine_fold.win_probability,
    }


def odds_example() -> dict:
    """1.90 / 1.90: break-even probability per side, and the margin-adjusted market
    probability from the production margin removal."""
    prices = {Outcome.BTTS_YES: TWO_WAY_ODDS, Outcome.BTTS_NO: TWO_WAY_ODDS}
    market = normalise(prices, frozenset(prices))[Outcome.BTTS_YES]
    be = 1 / float(TWO_WAY_ODDS)
    return {"break_even": be, "book": 2 * be, "market": float(market)}


def view_example() -> list[dict]:
    """Edge (production: against the margin-adjusted market) and EV at 1.90."""
    m = odds_example()["market"]
    return [{"view": v, "edge": edge_pp(v, m), "ev": expected_value(v, TWO_WAY_ODDS)}
            for v in VIEWS]  # fmt: skip


def longshot_example() -> dict:
    est, actual = LONGSHOT
    odds = example_odds(est, -0.05)  # priced to look like +5% at the estimate
    return {
        "odds": float(odds),
        "est": est,
        "actual": actual,
        "ev_est": expected_value(est, odds),
        "ev_actual": expected_value(actual, odds),
    }


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def signed_pct(x: float) -> str:
    return f"{100 * x:+.1f}%"


def one_in(p: float) -> str:
    return f"about 1 week in {round(1 / p, -1):,.0f}"


# ------------------------------------------------------------------- building blocks
def _p(*children, cls: str = "") -> html.P:
    return html.P(list(children), className=cls or None)


def key_idea(text: str) -> html.P:
    return html.P([html.Strong("Key idea: "), text], className="tg-key")


def more(*children) -> html.Details:
    return html.Details([html.Summary("More detail"), html.Div(list(children),
                                                               className="section-body")],
                        className="more tg-more")  # fmt: skip


def bar_row(label, value: float, text: str, cls: str = "") -> html.Div:
    """A labelled horizontal bar (0-100%)."""
    width = max(0.0, min(1.0, value)) * 100
    return html.Div(
        [
            html.Span(label, className="tg-bar-label"),
            html.Span(
                html.Span(className=f"tg-bar-fill {cls}".strip(), style={"width": f"{width:.2f}%"}),
                className="tg-bar-track",
            ),  # fmt: skip
            html.Span(text, className="tg-bar-value"),
        ],
        className="tg-bar",
    )


def gauge(p: float, label: str) -> html.Div:
    """A static copy of the recovery tracker's gauge (no id: purely illustrative)."""
    return html.Div(
        [
            html.Div(
                [
                    html.Div(className="ch-rec-ring", style={"--p": f"{100 * p:.2f}%"}),
                    html.Span(pct(p, 0), className="ch-rec-value"),
                ],
                className="ch-rec-gauge",
                role="img",
                **{"aria-label": f"{pct(p, 0)} chance of getting 100 or more back"},
            ),  # fmt: skip
            html.Span(label, className="small"),
        ],
        className="tg-gauge",
    )


def link(text: str, href: str) -> dcc.Link:
    return dcc.Link(text, href=href, className="ch-lab-link")


# ------------------------------------------------------------------------ topics
def topic_how_it_works() -> list:
    return [
        _p(
            "Each week you make ",
            html.Strong("nine predictions"),
            " with ",
            html.Strong("100 free virtual credits"),
            ". The predictions go into three groups, "
            "chosen by how likely the market thinks each one is:",
        ),  # fmt: skip
        c.structure_table(A3_432_V1),
        _p(
            "Each group pays only if all its predictions are right. The Diski 9 nine-fold "
            "pays only if all nine are right. You get a fresh 100 credits every week; "
            "the credits have no monetary value."
        ),  # fmt: skip
        key_idea(
            "More likely predictions go together in bigger groups; less likely ones in "
            "smaller groups."
        ),  # fmt: skip
        link("Rules and scoring: How to play on Home", "/"),
    ]


def topic_odds() -> list:
    o = odds_example()
    return [
        _p(
            "Decimal odds and chances are two ways of saying the same thing. Odds of 2.00 "
            "pay back twice your stake, so they break even if the outcome happens half "
            "the time: ",
            html.Strong("1 ÷ odds"),
            " is the ",
            html.Strong("break-even probability"),
            ".",
        ),  # fmt: skip
        _p(
            "Bookmakers build in a margin. Take a two-way market priced ",
            html.Strong("1.90 and 1.90"),
            ": each side breaks even at ",
            html.Strong(pct(o["break_even"])),
            ", and the two add up to ",
            html.Strong(pct(o["book"])),
            ", not 100%. Removing that extra gives the ",
            html.Strong("market probability"),
            " of ",
            html.Strong(pct(o["market"], 0)),
            " each.",
        ),  # fmt: skip
        key_idea(
            "The market probability is the market's estimate after removing the "
            "margin. Neither number is the true chance - nobody knows that for sure."
        ),
        more(
            _p(
                "Market probability = (1 ÷ odds) ÷ the sum of 1 ÷ odds over every outcome "
                "of the market. Diski 9 uses the median price of several independent "
                "bookmakers (the reference odds)."
            ),  # fmt: skip
            _p(
                "Later, in topic 7, you compare your own probability with the market's.",
                cls="muted small",
            ),
        ),
    ]


def topic_combining() -> list:
    rows = [bar_row(f"{k} pick{'s' if k > 1 else ''}", LADDER_CHANCE**k,
                    pct(LADDER_CHANCE**k)) for k in LADDER]  # fmt: skip
    return [
        _p(
            f"If each prediction has a {pct(LADDER_CHANCE, 0)} chance, the chance that "
            "they all come in shrinks with every pick you add:"
        ),
        html.Div(rows, className="tg-bars"),
        _p(
            "We multiply the chances, which assumes the matches don't affect each other "
            "(independence).",
            cls="muted small",
        ),
        _p(
            "The odds of a combined prediction multiply too - and so does any price "
            "disadvantage built into each pick."
        ),
        key_idea(
            "More picks in one combination means a much smaller chance that everything comes in."
        ),  # fmt: skip
    ]


def topic_diversify() -> list:
    ex = portfolio_example()
    a, b = ex["A"], ex["B"]
    return [
        _p(
            "Take the same nine predictions and the same 100 credits, two ways: ",
            html.Strong("A"),
            " puts all 100 on one nine-fold; ",
            html.Strong("B"),
            " splits them the Diski 9 way (40 / 30 / 20 / 10). Our example assumes a "
            f"hypothetical {pct(DISADVANTAGE, 0)} price disadvantage on every pick.",
        ),
        html.Div(
            [
                html.P("Weeks with some payout", className="tg-bars-title"),
                bar_row("A: one nine-fold", a["any"], one_in(a["any"]), "is-a"),
                bar_row(
                    "B: Diski 9 split", b["any"], f"about {round(100 * b['any'])} in 100", "is-b"
                ),
                html.P("Weeks with all 100 credits back (or more)", className="tg-bars-title"),
                bar_row("A: one nine-fold", a["recover"], one_in(a["recover"]), "is-a"),
                bar_row(
                    "B: Diski 9 split",
                    b["recover"],
                    f"about {round(100 * b['recover'])} in 100",
                    "is-b",
                ),
            ],
            className="tg-bars",
        ),  # fmt: skip
        _p(
            "Something comes back much more often with B, but ",
            html.Strong("some payout is not the same as getting everything back"),
            f": the Foundation group alone pays {ex['payouts'][0]:.2f}, less than the 100 staked.",
        ),  # fmt: skip
        key_idea(
            "Splitting changes how often you see a return. It does not make your "
            "predictions better, guarantee a profit or remove the uncertainty."
        ),
        more(
            _p(
                "With fair prices, A and B have the same average result; with a price "
                "disadvantage, both lose on average. B loses less on average only because "
                "short combinations multiply fewer disadvantages together."
            ),
            _p(
                f"The nine-fold paid {ex['nine_a']:,.2f} when it came in - "
                f"{one_in(ex['p_nine'])}. B gives up that rare big win for more frequent, "
                "smaller returns."
            ),  # fmt: skip
        ),
    ]


def topic_recovery() -> list:
    ex = portfolio_example()
    found, bal = ex["payouts"][0], ex["payouts"][1]
    return [
        _p("Three different things can happen in a week:"),
        html.Ul(
            [
                html.Li(
                    [
                        html.Strong("A payout: "),
                        "some credits come back. Example: only "
                        f"Foundation wins and pays {found:.2f}.",
                    ]
                ),
                html.Li(
                    [
                        html.Strong("Credit recovery: "),
                        "100 or more come back - your "
                        f"whole allocation. Example: only Balanced wins and pays {bal:.2f}.",
                    ]
                ),
                html.Li(
                    [
                        html.Strong("A positive return: "),
                        "more than 100 comes back. "
                        f"The Balanced example finishes {bal - 100:.2f} ahead.",
                    ]
                ),
            ]
        ),  # fmt: skip
        html.Div(
            [
                gauge(ex["B"]["recover"], "Our example's chance of getting 100 or more back"),
                _p(
                    "In Portfolio Build, the Credit Recovery tracker shows this chance for your "
                    "own nine predictions, using the Market, Diski 9 or Your View probabilities.",
                    cls="small",
                ),
            ],
            className="tg-gauge-row",
        ),  # fmt: skip
        key_idea(
            "A payout is not always a recovery, and a recovery is not a guaranteed "
            "profit. More frequent payouts do not make you profitable."
        ),
        _p(
            "Diski 9 is free: you can enjoy football analysis and competition without "
            "risking real money. If you are ever tempted to risk real money, keeping or "
            "saving it instead is always a meaningful alternative.",
            cls="tg-note",
        ),
    ]


def topic_estimated_goals() -> list:
    return [
        _p(
            html.Strong("Estimated Goals"),
            " is how many goals a team is expected to score "
            "in a particular match, on average. Diski 9's Goal Model builds it from this "
            "season's results:",
        ),  # fmt: skip
        html.Ul(
            [
                html.Li("the league's average number of goals,"),
                html.Li("how strongly the team attacks,"),
                html.Li("how much the opponent tends to concede,"),
                html.Li("and whether the team plays at home or away."),
            ]
        ),
        _p(
            "For example, 1.93 for the home team and 0.96 for the away team does not mean "
            "1.93 goals will be scored - it is an average over many similar matches."
        ),
        key_idea(
            "Estimated Goals are estimates, not predictions of the exact score. In "
            "the Match Lab, Your View lets you change them if you see the match "
            "differently."
        ),  # fmt: skip
        more(
            _p(
                "Early in the season there is little data, so team strengths are pulled "
                "towards the league average until enough matches are played. Each team "
                "needs at least 2 league matches. The Match Lab shows the full calculation "
                'for every match under "How it\'s calculated".'
            ),
        ),
        link("Explore a match in the Match Lab", "/lab"),
    ]


def topic_probabilities() -> list:
    o = odds_example()
    views = view_example()
    ls = longshot_example()
    return [
        html.H4("From goals to chances", className="tg-sub"),
        worked_example(),
        html.H4("Your view against the market", className="tg-sub"),
        _p(
            "Your probability can differ from the market's. The gap is your ",
            html.Strong("edge"),
            ": how much more likely you think something is than the "
            f"market does. In the 1.90 market from topic 2, the market says "
            f"{pct(o['market'], 0)}.",
        ),  # fmt: skip
        _p(
            html.Strong("Expected value (EV)"),
            " is what the odds would pay back on "
            "average, per credit, if your probability were right: probability × odds − 1.",
        ),
        html.Table(
            [
                html.Thead(
                    html.Tr(
                        [
                            html.Th("Your view"),
                            html.Th("Edge", className="num"),
                            html.Th("EV at 1.90", className="num"),
                        ]
                    )
                ),
                html.Tbody(
                    [
                        html.Tr(
                            [
                                html.Td(pct(v["view"], 0)),
                                html.Td(f"{v['edge']:+.1f} pp", className="num"),
                                html.Td(signed_pct(v["ev"]), className="num"),
                            ]
                        )
                        for v in views
                    ]
                ),
            ],
            className="grid compact tg-table",
        ),  # fmt: skip
        _p(
            f"At {pct(views[0]['view'], 0)} you are ahead of the market, yet the EV is "
            f"negative: the price only breaks even at {pct(o['break_even'])}. ",
            html.Strong("A positive edge does not automatically beat the margin."),
        ),
        key_idea(
            "Your probability is a view, not proof. A positive edge or EV only "
            "matters if your estimate is genuinely more accurate than the market - "
            "and even then results vary from week to week."
        ),
        more(
            _p(
                f"Small errors matter most on long shots. Odds of {ls['odds']:.2f} look like "
                f"{signed_pct(ls['ev_est'])} EV if the chance is {pct(ls['est'], 0)}, but if "
                f"it is really {pct(ls['actual'], 0)} the EV is {signed_pct(ls['ev_actual'])}."
            ),
            _p(
                "Even a genuine advantage would still bring losing weeks and losing "
                "seasons: a positive EV does not guarantee a positive result."
            ),
        ),
        link("Try your own view in the Match Lab", "/lab"),
    ]


TOPICS = (
    ("tg-how-it-works", "How Diski 9 works",
     "Nine predictions, three groups and 100 free credits every week.", topic_how_it_works),
    ("tg-odds", "Understanding odds and probabilities",
     "Odds and chances are two views of the same thing; bookmakers add a margin.",
     topic_odds),
    ("tg-combining", "Combining predictions",
     "Every extra pick makes it less likely that everything comes in.", topic_combining),
    ("tg-diversify", "Why diversify?",
     "Splitting changes how often something comes back - not whether you profit.",
     topic_diversify),
    ("tg-recovery", "Understanding credit recovery",
     "A payout, getting 100 back and finishing ahead are three different things.",
     topic_recovery),
    ("tg-estimated-goals", "Understanding Estimated Goals",
     "How many goals a team is expected to score - an estimate, not a forecast score.",
     topic_estimated_goals),
    ("tg-probabilities", "From goals to match probabilities",
     "Goals become chances; comparing your chance with the market's gives edge and EV.",
     topic_probabilities),
)  # fmt: skip


def topic_card(i: int, anchor: str, title: str, takeaway: str, body) -> html.Details:
    return html.Details(
        [
            html.Summary(
                [
                    html.Span(str(i), className="tg-num"),
                    html.Span(
                        [
                            html.Span(title, className="tg-title"),
                            html.Span(takeaway, className="tg-take"),
                        ],
                        className="tg-head",
                    ),  # fmt: skip
                ]
            ),
            html.Div(body(), className="section-body tg-body"),
        ],
        id=anchor,
        className="more tg-card",
    )


def page() -> html.Div:
    return html.Div(
        [
            c.page_header("Training Ground"),
            html.P(
                "Short guides to how Diski 9 works and the ideas behind it. Each topic "
                "builds on the one before; open any card to read more.",
                className="muted",
            ),
            html.Nav(
                [
                    html.A(
                        [html.Span(str(i), className="tg-num"), html.Span(title)],
                        href=f"#{anchor}",
                        className="tg-chip",
                    )
                    for i, (anchor, title, _, _) in enumerate(TOPICS, 1)
                ],
                className="tg-nav",
                **{"aria-label": "Training Ground topics"},
            ),  # fmt: skip
            html.Div([topic_card(i, *t) for i, t in enumerate(TOPICS, 1)], className="tg-cards"),
            html.P(
                [
                    "Diski 9 is a free football analysis competition. Virtual credits have "
                    "no monetary value. ",
                    dcc.Link("Go to Home", href="/", className="ch-lab-link"),
                ],
                className="muted small tg-foot",
            ),
        ],
        className="ch-page tg-page",
    )
