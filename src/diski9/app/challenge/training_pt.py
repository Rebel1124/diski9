"""Training Ground topics 8-10: Power & Tempo (CP9.6-C).

Plain football language by default; an optional "How it's calculated" section gives the
exact formulas of the accepted methodology. The complete Brookvale v Ashford worked
example was removed from the user-facing page after the owner's local review (CP9.6-B/C
refinement 3); its data (``screener.example_league``), reconciliation tests and the
technical documentation remain for internal use.

Every number comes from ``screener.example_league``, which runs the PRODUCTION Goal Model
and ratings service on the example results. Nothing is computed or restated here; this
module only formats. Hypothetical educational data, clearly labelled.
"""

from __future__ import annotations

from dash import dcc, html

from diski9.screener import example_league as ex
from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt

from .. import power_tempo as pt
from .. import stages

HYPOTHETICAL = "Hypothetical example league: fictional teams and results, for learning only."
# break-even example (formatting of exact arithmetic; no model involved)
BREAK_EVEN = "83.333...%"  # 1 / 1.20 = 0.8333... recurring
LOSS_AT_80 = f"{100 * (1 - 0.80 * 1.20):.0f}"  # 0.80 x 1.20 - 1 = -0.04 per unit staked


# ------------------------------------------------------------------ formatting only
def n(x: float, places: int = 3) -> str:
    return f"{x:.{places}f}"


def pc(x: float, places: int = 1) -> str:
    return f"{100 * x:.{places}f}%"


def _p(*children, cls: str | None = None) -> html.P:
    return html.P(list(children), className=cls)


def key_idea(text: str) -> html.P:
    return html.P([html.Strong("Key idea: "), text], className="tg-key")


def formula(*lines: str) -> html.Div:
    return html.Div([html.Code(line) for line in lines], className="tg-formula")


def level(summary: str, *children, cls: str = "tg-level") -> html.Details:
    return html.Details(
        [html.Summary(summary), html.Div(list(children), className="section-body")],
        className=f"more tg-more {cls}",
    )


def table(head: list[str], rows: list[list], num_from: int = 1) -> html.Div:
    return html.Div(
        html.Table(
            [
                html.Thead(
                    html.Tr(
                        [
                            html.Th(h, className="num" if i >= num_from else None)
                            for i, h in enumerate(head)
                        ]
                    )
                ),
                html.Tbody(
                    [
                        html.Tr(
                            [
                                html.Td(c, className="num" if i >= num_from else None)
                                for i, c in enumerate(r)
                            ]
                        )
                        for r in rows
                    ]
                ),
            ],
            className="grid compact tg-table",
        ),
        className="tg-table-wrap",
    )


def note(text: str) -> html.P:
    return html.P(text, className="muted small")


def learn(text: str, anchor: str) -> dcc.Link:
    return dcc.Link(text, href=f"#{anchor}", className="ch-lab-link")


def _w() -> dict:
    return ex.worked_example()


def scatter() -> dcc.Graph:
    fig = pt.scatter_figure(ex.scatter_view_model())
    fig.update_layout(height=330)
    return dcc.Graph(
        figure=fig,
        config={"staticPlot": True, "responsive": True},
        className="tg-graph",
        style={"width": "100%"},
    )


# ------------------------------------------------------------------ topic 8
def topic_power() -> list:
    w = _w()
    h, a = w["home"], w["away"]
    p = w["probabilities"]
    return [
        _p(
            html.Strong("Power"),
            " is a team's underlying scoring strength according to our model: how strongly "
            "it outscores its opponents this season, compared with the rest of its league.",
        ),
        html.H4("50 is the league average", className="tg-sub"),
        _p(
            "Scores are league-relative. 50 is this league's average, around 60 is clearly "
            "above average and around 40 clearly below. A score is a position in the league, "
            "not a percentage or a chance, and a 60 in one league is not the same as a 60 in "
            "another.",
        ),
        html.H4("Score, ranking and size of the effect", className="tg-sub"),
        _p(
            f"In our example league, {a['team_name']} have Power {a['display']['power_score']} "
            f"({a['display']['power_rank']}) and {h['team_name']} "
            f"{h['display']['power_score']} ({h['display']['power_rank']}). The ranking tells "
            "you the order; the score tells you how far above or below average a team is. "
            "What that means for goals in a particular match is shown separately in the Match "
            "Lab, because it also depends on the opponent and the venue.",
        ),
        html.H4("Power is not a win probability", className="tg-sub"),
        _p(
            f"{a['team_name']} are stronger on Power, yet when they visit {h['team_name']} the "
            f"model gives the home side {pc(p['home'])} and {a['team_name']} {pc(p['away'])}, "
            "because home advantage also matters. Win chances come from estimated goals, "
            "never from Power alone.",
        ),
        key_idea(
            "Power describes a team's season so far, relative to its league. It helps you "
            "spot interesting matchups; it is not a prediction or a betting signal."
        ),
        level(
            "How Power is calculated",
            _p(
                "Power comes straight from the Goal Model's team strength. For each team, "
                "using the league matches played so far this season:"
            ),
            html.Ol(
                [
                    html.Li(
                        [
                            "League scoring rates: ",
                            html.Strong("H"),
                            " = home goals per match and ",
                            html.Strong("A"),
                            " = away goals per match. ",
                            html.Strong("g"),
                            " = (H + A) ÷ 2.",
                        ]
                    ),
                    html.Li(
                        [
                            "Expected goals for and against, given where the team played: ",
                            html.Code("E_for = home matches × H + away matches × A"),
                            " and ",
                            html.Code("E_against = home matches × A + away matches × H"),
                            ".",
                        ]
                    ),
                    html.Li(
                        [
                            "Attack and defence, pulled towards average by k = 12 imaginary "
                            "average matches (so a few results can't dominate): ",
                            html.Code("attack = (scored + 12g) ÷ (E_for + 12g)"),
                            ", ",
                            html.Code("defence = (conceded + 12g) ÷ (E_against + 12g)"),
                            ".",
                        ]
                    ),
                    html.Li(
                        [
                            "Strength ",
                            html.Code("S = √(attack ÷ defence)"),
                            " and ",
                            html.Strong("raw Power = 100 × S²"),
                            ". A team that scores and concedes exactly as expected has raw "
                            "Power 100.",
                        ]
                    ),
                    html.Li(
                        [
                            "League-relative score: ",
                            html.Code(
                                "Power score = 50 + 10 × (raw Power − league mean) ÷ league SD"
                            ),
                            ", using the mean and standard deviation of every rated team's raw "
                            "Power in the league.",
                        ]
                    ),
                    html.Li(
                        "Ranking: teams in order of unrounded raw Power; equal values share "
                        'a rank (shown as "=3rd").'
                    ),
                ]
            ),
            level(
                "Why the average is 50, and what the standard deviation does",
                _p(
                    "The league mean is the plain average of the rated teams' raw Power. "
                    "The standard deviation (SD) measures how spread out they are: "
                    "√(average of (raw Power − mean)²), dividing by the number of teams. "
                    "Subtracting the mean puts the average team at 0, dividing by the SD "
                    "puts every league on the same statistical scale, and 50 + 10 × ... turns "
                    "that into a score where the league average is exactly 50 and one SD is "
                    "10 points."
                ),
                _p(
                    "A common statistical scale does not make leagues comparable: a 60 in one "
                    "league and a 60 in another are each 'one SD above their own league', but "
                    "the underlying football strength and scoring environments can differ a "
                    "lot between the two leagues."
                ),
                _p(
                    f"Ratings appear once the league has {gm.COMPETITION_MIN} eligible matches "
                    f"this season and a team has played at least {gm.TEAM_MIN} of them. "
                    "League-relative scores additionally need every team in the league to be "
                    f"rated and at least {rt.SCORE_MIN_TEAMS} rated teams; until then the "
                    "Match Lab explains why."
                ),
                cls="tg-level tg-level-3",
            ),
            note(
                "k = 12 (strength) and k = 96 (Tempo, below) are fixed Goal Model "
                f"{gm.GOAL_MODEL_VERSION} parameters chosen by historical research "
                f"({w['model_info']['calibrated_on']}). They are taken as given, not "
                "calculated from a league's results."
            ),
        ),
    ]


# ------------------------------------------------------------------ topic 9
def topic_tempo() -> list:
    w = _w()
    h, a = w["home"], w["away"]
    m = w["matchup"]
    top = max(w["league"]["teams"], key=lambda t: t["tempo_score"])
    return [
        _p(
            html.Strong("Tempo"),
            " describes the scoring environment associated with a team: whether its matches "
            "tend to have more or fewer goals than a typical match in its league, counting "
            "goals scored and conceded. It is not physical playing speed, pressing, possession "
            "or tactical style.",
        ),
        html.H4("A high score can mean a small effect", className="tg-sub"),
        _p(
            f"{top['team_name']} have the league's highest Tempo score, "
            f"{top['display']['tempo_score']}, yet that means only about "
            f"{top['display']['team_tempo_effect_pct'].lstrip('+')} more goals than a neutral "
            "Tempo. Teams' Tempo values are usually close together, so small real differences "
            "spread out into large score differences. That's why the Match Lab describes the "
            "size of the effect in words (slightly, moderately or clearly higher- or "
            "lower-scoring) alongside the score.",
        ),
        html.H4("Two teams together", className="tg-sub"),
        _p(
            f"{h['team_name']} lean lower-scoring ({h['display']['team_tempo_effect_pct']}) and "
            f"{a['team_name']} higher-scoring ({a['display']['team_tempo_effect_pct']}). In "
            "their match the two effects multiply and almost cancel out: the combined effect is "
            f"{m['display']['matchup_tempo_effect_pct']}, which is negligible. Each team's "
            "effect applies to the goals of both sides, not just its own.",
        ),
        key_idea(
            "Tempo is already part of the estimated goals. A high or low Tempo is a reason to "
            "look more closely at goals markets, never a reason to add goals again."
        ),
        level(
            "How Tempo is calculated",
            html.Ol(
                [
                    html.Li(
                        [
                            "The same attack and defence calculation as Power, but pulled towards "
                            "average much more strongly, with k = 96 imaginary average matches: ",
                            html.Code("attack_T = (scored + 96g) ÷ (E_for + 96g)"),
                            ", ",
                            html.Code("defence_T = (conceded + 96g) ÷ (E_against + 96g)"),
                            ". Tempo therefore changes slowly.",
                        ]
                    ),
                    html.Li(
                        [
                            html.Code("T = √(attack_T × defence_T)"),
                            " and ",
                            html.Strong("raw Tempo = 100 × T"),
                            ". Scoring a lot AND conceding a lot both push Tempo up.",
                        ]
                    ),
                    html.Li(
                        [
                            "A team's Tempo effect: ",
                            html.Code("100 × (T − 1)"),
                            " per cent. T = 1.014 means about 1.4% more goals than neutral.",
                        ]
                    ),
                    html.Li(
                        [
                            "The match's combined Tempo effect: ",
                            html.Code("100 × (T_home × T_away − 1)"),
                            " per cent. It multiplies BOTH teams' estimated goals.",
                        ]
                    ),
                    html.Li(
                        [
                            "The Tempo score uses the same standardisation as Power: ",
                            html.Code("50 + 10 × (raw Tempo − league mean) ÷ league SD"),
                            ".",
                        ]
                    ),
                ]
            ),
            note(
                f"In the example league the Tempo SD is only "
                f"{w['league']['standardisation']['tempo']['display']['sd']} raw points "
                f"(Power: {w['league']['standardisation']['power']['display']['sd']}), so a "
                "one-point raw difference is worth almost ten score points."
            ),
        ),
    ]


# ------------------------------------------------------------------ topic 10
# the shared stage names and meanings (``stages``) with a Power & Tempo example for each
STEP_DETAIL = {
    stages.IDENTIFY: "Power and Tempo point to a match or market worth a closer look.",
    stages.INVESTIGATE: "Team news, injuries, motivation, context.",
    stages.EVALUATE: "Adjust the estimated goals for what the model hasn't captured.",
    stages.DECIDE: "Your probabilities against the odds; no selection is always valid.",
}
SCREENING = (
    ("Similar Power, high Tempo", "Over 2.5 goals and Both Teams to Score may be worth a look."),
    ("Similar Power, low Tempo", "Under 2.5 goals and the draw may be worth a look."),
    (
        "Large Power difference",
        "The stronger team's goals and the match result may be worth a look.",
    ),
    (
        "Large Power difference, high Tempo",
        "The stronger team's goals and total goals may be worth a look.",
    ),
)


def topic_together() -> list:
    w = _w()
    hist = w["history_ashford"]["points"]
    r5 = next(p for p in hist if p["fixture_id"] and p["opponent"] == "Fairhaven")
    return [
        html.Div(
            [
                html.Div(
                    [
                        html.Strong(f"{i} {name}"),
                        html.Span(meaning),
                        html.Span(STEP_DETAIL[key], className="muted small"),
                    ],
                    className="tg-step tg-step-on" if key == stages.IDENTIFY else "tg-step",
                )  # fmt: skip
                for i, (key, name, meaning) in enumerate(stages.STAGES, 1)
            ],
            className="tg-steps",
        ),
        _p(
            "Power and Tempo are screening tools for the Identify stage: they help you find "
            "matches and markets worth investigating. You form your own view at Evaluate, and "
            "whether a price offers any value is checked at Decide, by comparing probabilities "
            "with the market. The Match Lab uses the same four stages."
        ),
        html.H4("Reading the league chart", className="tg-sub"),
        _p(
            "Higher up means more Power; further right means a higher-scoring environment. "
            "The dashed lines mark the average of 50. Two teams far apart vertically differ in "
            "underlying scoring strength, but venue and the rest of the model can change the "
            "actual matchup a lot, so check the estimated goals. Two teams on the right point "
            "to a higher-scoring environment, but high Tempo scores are screening signals: "
            "check the actual size of the effect, which is often small."
        ),
        scatter(),
        note(HYPOTHETICAL),
        html.H4("Screening ideas", className="tg-sub"),
        table(
            ["What you see", "What might be worth investigating"],
            [[a, b] for a, b in SCREENING],
            num_from=9,
        ),
        note(
            "These are hypotheses to investigate, not predictions or selections. Always check "
            "the size of the effects, the venue, the league's scoring level, the estimated "
            "goals and the model probabilities."
        ),
        html.H4("When a team improves but its score barely moves", className="tg-sub"),
        _p(
            "Think of a runner who gets faster while the rest of the field speeds up even "
            "more: their time improved, but their place hardly changed. A team's own rating can "
            "rise while its league-relative score barely moves, or even dips, because the "
            "whole league moved. It happens in real leagues too: a leading team can keep "
            "getting stronger while its Power score stalls, because the gaps between the other "
            "teams grow as the season settles."
        ),
        _p(
            f"In our example league, Ashford won 4-1 at Fairhaven and their own rating rose, yet "
            f"their Power score moved by only {r5['change']['display']['power_score']}: a limited "
            "improvement, because the rest of the league moved too."
        ),
        html.H4("A likely winner is not necessarily a good bet", className="tg-sub"),
        _p(
            f"At decimal odds of 1.20 the break-even probability is 1 ÷ 1.20 = {BREAK_EVEN}: "
            "at exactly that chance you break even, and only a higher true chance gives a "
            f"positive expected value. If the true chance were 80%, every 100 staked would "
            f"lose about {LOSS_AT_80} on average. A strong team or an interesting scoring "
            "environment does not automatically mean value."
        ),
        html.H4("Why we don't add them to estimated goals", className="tg-sub"),
        _p(
            "Power and Tempo are built from the same results and the same model as the "
            "estimated goals. They are already inside those figures, so adding them again "
            "would count the same evidence twice."
        ),
        key_idea(
            "Identify with Power and Tempo, investigate the football, evaluate by forming your "
            "own view, then decide by comparing with the market - and making no selection is "
            "always a valid decision."
        ),
    ]


# ------------------------------------------------------------------ topic 8
# CP9.6-B/C refinement (owner): Power and Tempo in one topic, each in its own subsection.
# The Tempo subsection keeps the anchor ``tg-tempo``, so existing links still open it.
def _without_key_idea(kids: list) -> list:
    return [k for k in kids if getattr(k, "className", None) != "tg-key"]


def topic_power_tempo() -> list:
    return [
        _p(
            "Power and Tempo are two league-relative scores built from this season's results "
            "by the same Goal Model that produces the estimated goals. Power is about how "
            "strong a team is; Tempo is about how many goals tend to happen around it."
        ),
        html.Div(
            [html.H3("Power", className="tg-part-title"), *_without_key_idea(topic_power())],
            id="tg-power-part",
            className="tg-part",
        ),
        html.Div(
            [html.H3("Tempo", className="tg-part-title"), *_without_key_idea(topic_tempo())],
            id="tg-tempo",
            className="tg-part",
        ),
        html.H4("Already part of the estimated goals", className="tg-sub"),
        _p(
            "Both scores come from the same results and the same model as the estimated goals, "
            "so they are already reflected in them. Adding them again would count the same "
            "evidence twice."
        ),
        key_idea(
            "Power describes a team's season so far, relative to its league; Tempo describes "
            "the scoring environment around it, not playing speed. Use them as screening tools "
            "to spot matches worth a closer look - never as a prediction, a selection signal "
            "or a reason to add goals again."
        ),
    ]


TOPICS = (
    (
        "tg-power",
        "Understanding Power & Tempo",
        "Underlying scoring strength and the scoring environment, compared with the league "
        "(50 is average) - not playing speed.",
        topic_power_tempo,
    ),
    (
        "tg-power-tempo",
        "Using Power & Tempo together",
        "Spot matches worth investigating, then evaluate, then decide.",
        topic_together,
    ),
)
# Training Ground anchors that now live inside another topic (old link -> its topic card)
ALIASES = {"tg-tempo": "tg-power"}

__all__ = ["ALIASES", "TOPICS", "topic_power", "topic_power_tempo", "topic_tempo",
           "topic_together"]  # fmt: skip
