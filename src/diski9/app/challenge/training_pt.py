"""Training Ground topics 8-10: Power & Tempo (CP9.6-C).

Three levels (owner, CP9.6-A acceptance and the calculation-transparency addition):
Level 1 explains the idea in plain football terms; Level 2 ("How it's calculated")
gives the exact formulas of the accepted methodology; Level 3 (topic 10) is a complete,
static worked example from the hypothetical Example League, Brookvale v Ashford.

Every number comes from ``screener.example_league``, which runs the PRODUCTION Goal Model
and ratings service on the example results. Nothing is computed or restated here; this
module only formats. Hypothetical educational data, clearly labelled.
"""

from __future__ import annotations

import re

from dash import dcc, html

from diski9.screener import example_league as ex
from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt

from .. import power_tempo as pt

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
                "using this season's league matches before the cutoff:"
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
                "k = 12 (strength) and k = 96 (Tempo, topic 9) are fixed Goal Model "
                f"{gm.GOAL_MODEL_VERSION} parameters chosen by historical research "
                f"({w['model_info']['calibrated_on']}). They are taken as given, not "
                "calculated from a league's results."
            ),
            learn("Follow the complete worked example in topic 10", "tg-power-tempo"),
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
            learn("Follow the complete worked example in topic 10", "tg-power-tempo"),
        ),
    ]


# ------------------------------------------------------------------ topic 10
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
                        html.Strong("1 Identify"),
                        html.Span("Power and Tempo point to a match or market worth a closer look"),
                    ],
                    className="tg-step tg-step-on",
                ),
                html.Div(
                    [
                        html.Strong("2 Investigate"),
                        html.Span("Team news, injuries, motivation, context"),
                    ],
                    className="tg-step",
                ),
                html.Div(
                    [
                        html.Strong("3 Evaluate"),
                        html.Span("Estimated goals and probabilities against the odds"),
                    ],
                    className="tg-step",
                ),
                html.Div(
                    [html.Strong("4 Decide"), html.Span("Your call, including not to bet at all")],
                    className="tg-step",
                ),
            ],
            className="tg-steps",
        ),
        _p(
            "Power and Tempo are screening tools: they help you find matches and markets worth "
            "investigating. Whether there is any value is decided later, at the Evaluate stage, "
            "by comparing probabilities with prices."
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
        html.H4("When a stronger team's score falls", className="tg-sub"),
        _p(
            "Think of a runner who gets faster while the rest of the field speeds up even "
            "more: their time improved, but their place didn't. A team's own rating can rise "
            "while its league-relative score falls, because the whole league moved. In the C3 "
            "Barcelona example, the team's underlying strength improved while its Power score "
            "declined, because the league spread out as the season matured."
        ),
        _p(
            f"In our example, after the 4-1 win at Fairhaven Ashford's raw Power rose from "
            f"{n(r5['raw_power'] - r5['change']['raw_power'], 1)} to {r5['display']['raw_power']}"
            f", yet its score moved only {r5['change']['display']['power_score']} "
            f"({r5['change']['display']['power_team_effect']} from its own rating, "
            f"{r5['change']['display']['power_league_effect']} from the league moving)."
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
            "Identify with Power and Tempo, investigate the football, evaluate prices with "
            "probabilities, then decide - and deciding not to bet is always an option."
        ),
        worked_example_section(),
    ]


# ------------------------------------------------------------------ the worked example
def _results_list() -> html.Div:
    return html.Div(
        [
            html.P(
                [
                    html.Strong(f"Round {i}: "),
                    re.sub(r"(\d)-(\d)", "\\1\u2011\\2", line).replace("; ", " · "),
                ],
                className="small",
            )
            for i, line in enumerate(ex.ROUNDS, 1)
        ],
        className="tg-results",
    )


def worked_example_section() -> html.Details:
    w = _w()
    H, A = w["H"], w["A"]
    lr = w["league_rates"]
    hs, as_ = w["steps"][ex.HOME], w["steps"][ex.AWAY]
    h, a = w["home"], w["away"]
    m = w["matchup"]
    std = w["league"]["standardisation"]
    teams = sorted(w["league"]["teams"], key=lambda t: t["power_rank"])
    p = w["probabilities"]
    lh, la = w["lambda_home"], w["lambda_away"]
    ph, pa = w["poisson_home"], w["poisson_away"]
    s = w["steps"]
    records = [
        [
            t,
            str(s[t]["record"]["home_played"]),
            str(s[t]["record"]["away_played"]),
            str(s[t]["scored"]),
            str(s[t]["conceded"]),
        ]
        for t in ex.NAMES
    ]

    def team_rows(keys):
        return [[label, fn(hs), fn(as_)] for label, fn in keys]

    steps = [
        level(
            "1. The football data",
            _p(
                f"The example league has 10 teams and {lr.current_matches} matches after 8 "
                f"rounds. Round 9 brings {ex.HOME} (home) against {ex.AWAY} (away)."
            ),
            table(["Team", "Home played", "Away played", "Scored", "Conceded"], records),
            level("All 40 results", _results_list(), cls="tg-level tg-level-3"),
        ),
        level(
            "2. League scoring rates",
            formula(
                f"H = home goals ÷ matches = {lr.current_home_goals} ÷ "
                f"{lr.current_matches} = {n(H)}",
                f"A = away goals ÷ matches = {lr.current_away_goals} ÷ "
                f"{lr.current_matches} = {n(A)}",
                f"g = (H + A) ÷ 2 = {n(hs['g'], 4)}",
                f"League scoring environment = H + A = {n(H + A)} goals per match",
            ),
            note(
                "Fixed model parameters taken as given (Goal Model "
                f"{gm.GOAL_MODEL_VERSION}): k_s = {n(hs['k_s'], 0)} for strength and "
                f"k_t = {n(hs['k_t'], 0)} for Tempo, chosen by historical research, not "
                "calculated from this league."
            ),
        ),
        level(
            "3. Each team's attack and defence",
            table(
                [" ", ex.HOME, ex.AWAY],
                team_rows(
                    [
                        ("Scored / conceded", lambda x: f"{x['scored']} / {x['conceded']}"),
                        ("E_for (expected scored)", lambda x: n(x["e_for"], 4)),
                        ("E_against (expected conceded)", lambda x: n(x["e_against"], 4)),
                        (
                            "Attack, k = 12 (fixed parameter): (scored + 12g) ÷ (E_for + 12g)",
                            lambda x: n(x["a_s"], 6),
                        ),
                        ("Defence, k = 12", lambda x: n(x["d_s"], 6)),
                        ("Attack, k = 96 (fixed parameter)", lambda x: n(x["a_t"], 6)),
                        ("Defence, k = 96", lambda x: n(x["d_t"], 6)),
                    ]
                ),
            ),
            note(
                f"For {ex.AWAY}: 12g = {n(as_['kg_s'], 2)}, so attack = ({as_['scored']} + "
                f"{n(as_['kg_s'], 2)}) ÷ ({n(as_['e_for'], 2)} + {n(as_['kg_s'], 2)}) = "
                f"{n(as_['a_s'], 6)}."
            ),
        ),
        level(
            "4. Raw Power",
            formula(
                "S = √(attack_k12 ÷ defence_k12)        raw Power = 100 × S²",
                f"{ex.HOME}: S = √({n(hs['a_s'], 6)} ÷ {n(hs['d_s'], 6)}) = "
                f"{n(hs['strength'], 6)} → raw Power {n(hs['raw_power'], 2)}",
                f"{ex.AWAY}: S = √({n(as_['a_s'], 6)} ÷ {n(as_['d_s'], 6)}) = "
                f"{n(as_['strength'], 6)} → raw Power {n(as_['raw_power'], 2)}",
            ),
        ),
        level(
            "5. Raw Tempo",
            formula(
                "T = √(attack_k96 × defence_k96)        raw Tempo = 100 × T",
                f"{ex.HOME}: T = √({n(hs['a_t'], 6)} × {n(hs['d_t'], 6)}) = "
                f"{n(hs['tempo'], 6)} → raw Tempo {n(hs['raw_tempo'], 2)} "
                f"(effect {hs['tempo_effect_pct']:+.2f}%)",
                f"{ex.AWAY}: T = √({n(as_['a_t'], 6)} × {n(as_['d_t'], 6)}) = "
                f"{n(as_['tempo'], 6)} → raw Tempo {n(as_['raw_tempo'], 2)} "
                f"(effect {as_['tempo_effect_pct']:+.2f}%)",
            ),
        ),
        level(
            "6. League mean and standard deviation",
            table(
                ["Team", "Raw Power", "Raw Tempo"],
                [[t["team_name"], n(t["raw_power"], 2), n(t["raw_tempo"], 2)] for t in teams],
            ),
            formula(
                f"Power: mean = {n(std['power']['mean'], 4)}, SD = {n(std['power']['sd'], 4)}",
                f"Tempo: mean = {n(std['tempo']['mean'], 4)}, SD = {n(std['tempo']['sd'], 4)}",
            ),
            note(
                "The SD divides by the number of teams (10). The average raw Power is not "
                "100: an average team in this league is not the same as a neutral team."
            ),
        ),
        level(
            "7. League-relative scores",
            formula(
                "score = 50 + 10 × (raw − mean) ÷ SD",
                f"{ex.AWAY} Power = 50 + 10 × ({n(as_['raw_power'], 4)} − "
                f"{n(std['power']['mean'], 4)}) ÷ {n(std['power']['sd'], 4)} = "
                f"{a['display']['power_score']}",
                f"{ex.HOME} Power = 50 + 10 × ({n(hs['raw_power'], 4)} − "
                f"{n(std['power']['mean'], 4)}) ÷ {n(std['power']['sd'], 4)} = "
                f"{h['display']['power_score']}",
                f"{ex.AWAY} Tempo = {a['display']['tempo_score']}, {ex.HOME} Tempo = "
                f"{h['display']['tempo_score']}",
            ),
        ),
        level(
            "8. Rankings",
            table(
                ["Team", "Power score", "Power rank", "Tempo score", "Tempo rank"],
                [
                    [
                        t["team_name"],
                        t["display"]["power_score"],
                        t["display"]["power_rank"],
                        t["display"]["tempo_score"],
                        t["display"]["tempo_rank"],
                    ]
                    for t in teams
                ],
            ),
            note(
                "Ranks use the unrounded values, so two teams showing the same rounded "
                "number can still be ranked apart."
            ),
        ),
        level(
            "9. The league chart",
            scatter(),
            note(
                f"{ex.AWAY} sit top right: the most Power and a higher-scoring environment. "
                f"{ex.HOME} are above average on Power but have the lowest Tempo."
            ),
        ),
        level(
            "10. The Power balance",
            formula(
                f"Power ratio = raw Power {ex.HOME} ÷ raw Power {ex.AWAY} = "
                f"{n(hs['raw_power'], 2)} ÷ {n(as_['raw_power'], 2)} = {n(m['power_ratio'], 4)}",
                f"so {ex.AWAY} are {n(1 / m['power_ratio'], 2)}× as strong before venue",
            ),
            _p(
                "Because raw Power is 100 × S², this ratio equals (S_home ÷ S_away)²: how many "
                "times as many goals one side would be expected to score as the other on "
                "neutral ground, before Tempo (which affects both sides equally)."
            ),
        ),
        level(
            "11. The influence of venue",
            formula(
                f"Venue ratio = H ÷ A = {n(H)} ÷ {n(A)} = {n(m['venue_ratio'], 4)}",
                f"With venue = venue ratio × Power ratio = {n(m['venue_ratio'], 4)} × "
                f"{n(m['power_ratio'], 4)} = {n(m['dominance_venue'], 4)}",
            ),
            _p(
                f"Home advantage more than offsets {ex.AWAY}'s Power edge: the model expects "
                f"{ex.HOME} to score {m['display']['dominance_venue']} as many goals as "
                f"{ex.AWAY}. Scoring balance is not the same as a win probability."
            ),
        ),
        level(
            "12. Tempo effects",
            formula(
                f"{ex.HOME}: {hs['tempo_effect_pct']:+.3f}%    {ex.AWAY}: "
                f"{as_['tempo_effect_pct']:+.3f}%",
                f"Combined multiplier = T_home × T_away = {n(hs['tempo'], 6)} × "
                f"{n(as_['tempo'], 6)} = {n(m['matchup_tempo_multiplier'], 6)}",
                f"Combined effect = {m['matchup_tempo_effect_pct']:+.3f}% for both teams",
            ),
            _p(
                "The contrasting Tempos almost cancel out, so Tempo hardly changes this "
                "match's goals."
            ),
        ),
        level(
            "13. Estimated goals",
            formula(
                "λ_home = H × (S_home ÷ S_away) × T_home × T_away",
                "λ_away = A × (S_away ÷ S_home) × T_home × T_away",
                f"λ_{ex.HOME} = {n(H)} × ({n(hs['strength'], 6)} ÷ {n(as_['strength'], 6)}) "
                f"× {n(m['matchup_tempo_multiplier'], 6)} = {n(lh, 4)}",
                f"λ_{ex.AWAY} = {n(A)} × ({n(as_['strength'], 6)} ÷ {n(hs['strength'], 6)}) "
                f"× {n(m['matchup_tempo_multiplier'], 6)} = {n(la, 4)}",
                f"Total {n(lh + la, 4)} against the league's {n(H + A, 3)}: "
                f"{n(m['fixture_total_vs_league'], 3)}× (a typical match)",
            ),
            _p(
                "This is exactly how Power, Tempo and venue enter the model, once. ",
                learn("Topic 6 explains estimated goals", "tg-estimated-goals"),
                ".",
            ),
        ),
        level(
            "14. Match probabilities",
            _p(
                "Each team's goals follow a Poisson distribution with its estimated goals; "
                "combining every scoreline gives the market probabilities."
            ),
            note(
                "The goals table stops at 5: higher scores carry the remaining probability, so "
                "each row adds up to a little under 100%. The model uses every scoreline."
            ),
            table(
                ["Goals", "0", "1", "2", "3", "4", "5"],
                [[ex.HOME, *[pc(x) for x in ph]], [ex.AWAY, *[pc(x) for x in pa]]],
            ),
            table(
                ["Market", "Model probability"],
                [
                    ["Home win", pc(p["home"])],
                    ["Draw", pc(p["draw"])],
                    ["Away win", pc(p["away"])],
                    ["Both teams to score: yes", pc(p["btts_yes"])],
                    ["Over 2.5 goals", pc(p["over"])],
                    ["Under 2.5 goals", pc(p["under"])],
                ],
            ),
            note(
                f"Home, draw and away add up to exactly 100% at full precision; rounded to one "
                f"decimal place they show {pc(p['home'])} + {pc(p['draw'])} + {pc(p['away'])} = "
                f"{sum(round(100 * p[k], 1) for k in ('home', 'draw', 'away')):.1f}%, which is "
                "rounding only."
            ),
            _p(learn("Topic 7 explains how goals become probabilities", "tg-probabilities"), "."),
        ),
        level(
            "15. Interpreting the result",
            _p(
                f"{ex.AWAY} are the stronger side, but {ex.HOME}'s home advantage makes this an "
                "evenly balanced match, and the contrasting Tempos cancel out, so the model "
                "expects a typical scoring match for this league."
            ),
            _p(
                f"Identify: with both teams expected to score more than once on average, "
                f"Both Teams to Score (model {pc(p['btts_yes'])}) and the match result "
                f"(model {pc(p['home'])} / {pc(p['draw'])} / {pc(p['away'])}) could be worth "
                "investigating. Totals look less interesting here because the environment is "
                "typical."
            ),
            _p(
                "Next: investigate team news and context, then evaluate these probabilities "
                "against the market's prices before deciding, which can include not betting."
            ),
        ),
    ]
    return html.Details(
        [
            html.Summary("Complete worked example: Brookvale v Ashford"),
            html.Div(
                [
                    html.P(HYPOTHETICAL, className="tg-hypo"),
                    _p(
                        "Follow every step from the results to the probabilities. Each value is "
                        "calculated at full precision by the same code that powers the Match "
                        "Lab, and rounded only for display."
                    ),
                    note(
                        "Intermediate values are shown to 4–6 decimal places. Recalculating a "
                        "step from the rounded figures shown can differ in the last digit; "
                        "the results shown come from the unrounded values. The only inputs "
                        "not calculated from the results are the two fixed model parameters "
                        "(k = 12 and k = 96), marked where they are used."
                    ),
                    *steps,
                ],
                className="section-body",
            ),
        ],
        id="tg-worked-example",
        className="more tg-more tg-worked",
    )


TOPICS = (
    (
        "tg-power",
        "Understanding Power",
        "Underlying scoring strength according to our model, compared with the league (50 is "
        "average).",
        topic_power,
    ),
    (
        "tg-tempo",
        "Understanding Tempo",
        "The scoring environment around a team's matches - not playing speed.",
        topic_tempo,
    ),
    (
        "tg-power-tempo",
        "Using Power and Tempo together",
        "Spot matches worth investigating, then evaluate, then decide.",
        topic_together,
    ),
)

__all__ = ["TOPICS", "topic_power", "topic_tempo", "topic_together", "worked_example_section"]
