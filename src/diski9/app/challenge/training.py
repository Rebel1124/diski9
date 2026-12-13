"""Training Ground (Phase 8 CP3B-1, route ``/learn``): short topic cards.

CP9.6-B/C refinement (owner): nine topics in three learning levels (Foundation,
Intermediate, Advanced), three topics each; Power and Tempo are one topic. Every topic
is open to explore in any order (no locked levels or progress tracking).

Level 1 of the approved educational material (record §15.50): simple fundamentals
for a football fan. The full CP3B-0 research stays in ``docs/research`` (Level 3).
The page is static apart from its worked numbers, which are computed here by the
existing production functions - the challenge engine (``structured.evaluate_groups``),
margin removal (``odds.implied.normalise``), edge and EV (``odds.value``) and the Goal
Model (``methodology.worked_example``) - so the lessons always agree with the app.

Every card reads on its own when collapsed: a number, a title and a one-line takeaway.
Direct links use ``/learn#tg-<topic>``; ``assets/diski9.js`` opens the linked card (and
the card that contains an anchor inside it, such as ``#tg-tempo``).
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

from ..icons import icon
from ..methodology import worked_example
from . import components as c
from . import training_pt

# ---------------------------------------------------------------- worked numbers
# The CP3B-0 illustrative portfolio (a valid A3 portfolio)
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
FAVOURITE = (0.85, 0.82)  # the same 3-point error on a short price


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
        "nine_b": b.nine_fold.payout,
        "p_nine": a.nine_fold.win_probability,
        "grosses": sorted({s.gross for s in b.states}),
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
    """The same 3-point error at long odds and at short odds (each priced to look like
    +5% EV at the estimate)."""

    def one(est, actual):
        odds = example_odds(est, -0.05)
        return {
            "odds": float(odds),
            "est": est,
            "actual": actual,
            "ev_est": expected_value(est, odds),
            "ev_actual": expected_value(actual, odds),
        }

    return {**one(*LONGSHOT), "favourite": one(*FAVOURITE)}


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
            "Odds tell you about chances, but three different probabilities are worth "
            "keeping apart:"
        ),
        html.Ul(
            [
                html.Li(
                    [
                        html.Strong("Break-even probability"),
                        " = 1 ÷ odds: how often "
                        "the outcome must happen for the price to pay its way. Odds of "
                        "2.00 break even at 50%.",
                    ]
                ),
                html.Li(
                    [
                        html.Strong("Market probability"),
                        ": the market's estimate, once the bookmaker's margin is removed.",
                    ]
                ),
                html.Li(
                    [
                        html.Strong("True probability"),
                        ": the real chance - which nobody knows for certain.",
                    ]
                ),
            ]
        ),  # fmt: skip
        _p(
            "Take a two-way market priced ",
            html.Strong("1.90 and 1.90"),
            ". Each side breaks even at ",
            html.Strong(pct(o["break_even"])),
            ", and the two add up to ",
            html.Strong(pct(o["book"])),
            ", not 100% - that extra is the margin. Removing it gives a market probability of ",
            html.Strong(pct(o["market"], 0)),
            " each.",
        ),  # fmt: skip
        key_idea(
            "A price gives you a break-even chance and, after removing the margin, the "
            "market's estimate. Neither is the true chance."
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
            f"Suppose each prediction has a {pct(LADDER_CHANCE, 0)} chance and the matches "
            "don't affect each other (we call this independence). Then the chance that "
            "they all come in is found by multiplying, and it falls with every pick you add:"
        ),
        html.Div(rows, className="tg-bars"),
        _p(
            "Real matches are not always independent, so treat this as a simplified picture.",
            cls="muted small",
        ),
        _p(
            "The odds of a combined prediction multiply too - and so does any price "
            "disadvantage built into each pick."
        ),
        key_idea(
            "With independent picks, each extra uncertain pick lowers the chance that "
            "everything comes in."
        ),  # fmt: skip
    ]


def _example_groups() -> html.Div:
    rows, k = [], 0
    for b in A3_432_V1.buckets:
        picks = EXAMPLE[k : k + b.selections]
        k += b.selections
        rows.append(html.Div([c.chip(b.code), html.Span(", ".join(pct(q, 0) for q in picks))],
                             className="tg-group"))  # fmt: skip
    return html.Div(rows, className="tg-groups")


def topic_diversify() -> list:
    ex = portfolio_example()
    a, b = ex["A"], ex["B"]
    return [
        _p(
            "Take the same nine predictions and the same 100 credits, two ways: ",
            html.Strong("A"),
            " puts all 100 on one nine-fold; ",
            html.Strong("B"),
            " splits them the Diski 9 way (40 / 30 / 20 / 10). The example assumes "
            "independent outcomes and a ",
            html.Strong(f"hypothetical {pct(DISADVANTAGE, 0)} price disadvantage on every pick"),
            ".",
        ),  # fmt: skip
        html.Div(
            [
                html.P("Chance of any payout in a week", className="tg-bars-title"),
                bar_row("A: one nine-fold", a["any"], pct(a["any"], 2), "is-a"),
                bar_row("B: Diski 9 split", b["any"], pct(b["any"]), "is-b"),
                html.P(
                    "Chance of getting all 100 credits back (or more)", className="tg-bars-title"
                ),
                bar_row("A: one nine-fold", a["recover"], pct(a["recover"], 2), "is-a"),
                bar_row("B: Diski 9 split", b["recover"], pct(b["recover"]), "is-b"),
            ],
            className="tg-bars",
        ),  # fmt: skip
        _p(
            f"A's {pct(a['any'], 2)} is {one_in(a['any'])}. With B, something comes back "
            "far more often and results go up and down less from week to week, because no "
            "single week depends on all nine picks. But ",
            html.Strong("some payout is not the same as getting everything back"),
            f": the Foundation group alone pays {ex['payouts'][0]:.2f}, less than the 100 staked.",
        ),  # fmt: skip
        key_idea(
            "Splitting changes how often you see a return and how much results swing. It "
            "does not make your predictions better, guarantee a profit or remove the "
            "uncertainty."
        ),
        more(
            _p("The nine example predictions:"),
            _example_groups(),
            _p(
                "Under this example's assumptions (independent outcomes, the same price "
                "adjustment on every pick): with fair prices, A and B have the same average "
                f"result; with the {pct(DISADVANTAGE, 0)} disadvantage, both lose on "
                "average, and B loses less only because shorter combinations multiply "
                "fewer disadvantages together."
            ),
            _p(
                f"If all nine came in, A's 100-credit nine-fold would pay "
                f"{ex['nine_a']:,.2f} - {one_in(ex['p_nine'])}. B keeps a smaller "
                f"10-credit nine-fold, which would pay {ex['nine_b']:,.2f}, so it reduces "
                "its exposure to that rare outcome rather than giving it up entirely."
            ),  # fmt: skip
        ),
    ]


def topic_recovery() -> list:
    ex = portfolio_example()
    found, bal = ex["payouts"][0], ex["payouts"][1]
    return [
        _p("When some credits come back, compare them with the 100 you put in:"),
        html.Ul(
            [
                html.Li(
                    [
                        html.Strong("Partial recovery: "),
                        f"{found:.2f} credits back - a "
                        f"loss of {100 - found:.2f}. (Only Foundation wins in our example.)",
                    ]
                ),
                html.Li(
                    [
                        html.Strong("Break-even: "),
                        "exactly 100 back - neither a gain "
                        "nor a loss. (A simple illustration, not an outcome of our example.)",
                    ]
                ),
                html.Li(
                    [
                        html.Strong("Positive return: "),
                        f"{bal:.2f} back - a gain of "
                        f"{bal - 100:.2f}. (Only Balanced wins in our example.)",
                    ]
                ),
            ]
        ),  # fmt: skip
        _p(
            html.Strong("Full credit recovery"),
            " means getting at least 100 back, so it includes both break-even and a "
            "positive return.",
        ),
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
    fav = ls["favourite"]
    return [
        html.H4("From goals to chances", className="tg-sub"),
        worked_example(),
        html.H4("Your view against the market", className="tg-sub"),
        _p(
            "Your probability can differ from the market's. The gap is your ",
            html.Strong("probability difference"),
            ": how much more likely you think something is than the "
            "market does, measured in percentage points (pp) - 52% against 50% is +2 pp. "
            "In the "
            f"1.90 market from topic 2, the market says {pct(o['market'], 0)}.",
        ),  # fmt: skip
        _p(
            html.Strong("Expected value (EV)"),
            " is the average gain or loss you would expect per credit if your "
            "probability estimate were correct: probability × odds − 1.",
        ),
        html.Table(
            [
                html.Thead(
                    html.Tr(
                        [
                            html.Th("Your view"),
                            html.Th("Difference (pp)", className="num"),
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
            html.Strong(
                "A positive probability difference does not automatically beat the margin."
            ),
        ),
        key_idea(
            "Your probability is an estimate, not proof. A positive estimated EV does "
            "not establish a genuine advantage, and even a genuine advantage cannot "
            "guarantee a positive result."
        ),
        more(
            _p(
                "The same probability error has a bigger effect on EV at higher odds. "
                f"Odds of {ls['odds']:.2f} look like {signed_pct(ls['ev_est'])} if the "
                f"chance is {pct(ls['est'], 0)}; if it is really {pct(ls['actual'], 0)}, "
                f"the EV is {signed_pct(ls['ev_actual'])}. At odds of "
                f"{fav['odds']:.2f}, the same 3-point error ({pct(fav['est'], 0)} really "
                f"{pct(fav['actual'], 0)}) only moves the EV from "
                f"{signed_pct(fav['ev_est'])} to {signed_pct(fav['ev_actual'])}."
            ),
            _p(
                "Even a genuine advantage would still bring losing weeks and losing "
                "seasons: a positive EV does not guarantee a positive result."
            ),
            # CP9.7 Stage 2b (P9-D4): the State B distinction, briefly
            _p(
                html.Strong("Market-implied starting points. "),
                "When Diski 9's Goal Model has no prediction, the Match Lab can start from "
                "estimated goals fitted to the bookmakers' own prices. There is no model "
                "edge then. If you adjust them, the Match Lab shows Your View Probability "
                "Difference, estimated EV and fair odds, but these come from your subjective "
                "view of the market's own numbers: not an independent statistical edge. "
                "Without a change to the estimated goals, none of them are shown.",
            ),
        ),
        link("Try your own view in the Match Lab", "/lab"),
    ]


TOPICS = (
    ("tg-how-it-works", "How Diski 9 works",
     "Nine predictions, three groups and 100 free credits every week.", topic_how_it_works),
    ("tg-odds", "Understanding odds and probabilities",
     "A price shows a break-even chance; remove the margin for the market's estimate.",
     topic_odds),
    ("tg-combining", "Combining predictions",
     "With independent picks, each extra uncertain pick makes it less likely that "
     "everything comes in.", topic_combining),
    ("tg-diversify", "Why diversify?",
     "In our example, splitting brought more frequent returns and smaller swings - "
     "but no guaranteed profit.",
     topic_diversify),
    ("tg-recovery", "Understanding credit recovery",
     "Partial recovery, break-even and a positive return are different things.",
     topic_recovery),
    ("tg-estimated-goals", "Understanding Estimated Goals",
     "How many goals a team is expected to score - an estimate, not a forecast score.",
     topic_estimated_goals),
    ("tg-probabilities", "From goals to match probabilities",
     "Goals become chances; comparing your chance with the market's gives edge and EV.",
     topic_probabilities),
) + training_pt.TOPICS  # CP9.6-C: topics 8-9, Power & Tempo  # fmt: skip

# CP9.6-B/C refinement (owner): three learning levels of three topics each. Free to explore
# in any order - no locked levels, progression, completion tracking or quizzes.
# (anchor, number, name, subtitle, css key, icon, topic anchors)
LEVELS = (
    ("tg-foundation", 1, "Foundation", "Learn the fundamentals.", "l1", "sprout",
     ("tg-how-it-works", "tg-odds", "tg-combining")),
    ("tg-intermediate", 2, "Intermediate", "Develop your analytical skills.", "l2", "chart",
     ("tg-diversify", "tg-recovery", "tg-estimated-goals")),
    ("tg-advanced", 3, "Advanced", "Put your knowledge into practice.", "l3", "award",
     ("tg-probabilities", "tg-power", "tg-power-tempo")),
)  # fmt: skip
ALIASES = training_pt.ALIASES  # old anchors inside another topic (e.g. tg-tempo)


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


def level_of(anchor: str) -> tuple | None:
    """The level a topic (or an aliased anchor such as ``tg-tempo``) belongs to."""
    anchor = ALIASES.get(anchor, anchor)
    return next((lv for lv in LEVELS if anchor in lv[6]), None)


def level_section(level: tuple, numbers: dict) -> html.Section:
    anchor, n, name, subtitle, key, ic, topics = level
    by_anchor = {t[0]: t for t in TOPICS}
    return html.Section(
        [
            html.Div(
                [
                    html.Span(icon(ic), className="tg-lvl-icon"),
                    html.Div(
                        [
                            html.H2(
                                [html.Span(f"Level {n}", className="tg-lvl-n"), f" {name}"],
                                className="tg-lvl-title",
                            ),  # fmt: skip
                            html.P(subtitle, className="tg-lvl-sub"),
                        ]
                    ),
                ],
                className="tg-lvl-head",
            ),
            html.Div([topic_card(numbers[a], *by_anchor[a]) for a in topics], className="tg-cards"),
        ],
        id=anchor,
        className=f"tg-lvl tg-{key}",
    )


def page() -> html.Div:
    order = [a for lv in LEVELS for a in lv[6]]
    numbers = {a: i for i, a in enumerate(order, 1)}
    return html.Div(
        [
            c.page_header("Training Ground", page_icon="cone"),
            html.P(
                "Short guides to how Diski 9 works and the ideas behind it, in three levels. "
                "Start wherever you like and open any card to read more.",
                className="muted",
            ),
            html.Nav(
                [
                    html.A(
                        [
                            html.Span(icon(ic), className="tg-lvl-icon"),
                            html.Span(
                                [
                                    html.Span(f"Level {n} · {name}", className="tg-jump-title"),
                                    html.Span(subtitle, className="tg-jump-sub"),
                                ],
                                className="tg-jump-text",
                            ),
                        ],
                        href=f"#{anchor}",
                        className=f"tg-jump tg-{key}",
                    )
                    for anchor, n, name, subtitle, key, ic, _ in LEVELS
                ],
                className="tg-levels-nav",
                **{"aria-label": "Training Ground levels"},
            ),  # fmt: skip
            *[level_section(lv, numbers) for lv in LEVELS],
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
