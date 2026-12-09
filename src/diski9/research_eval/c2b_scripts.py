"""Scripted owner arguments for C2b (P9-C2B-SCRIPTS).

Two suites:

* :func:`r8_suite` - the live evaluation suite on the R8 sealed research for Manchester City v
  Chelsea (fixture 1557515; research fitness effects City -0.05 and Chelsea +0.05 from E7 and
  E8). Evidence ids are R8's. Each script states what a well-calibrated analyst would do.
* :func:`synthetic_suite` - the same argument types on the fictional CP9.5-F1 research
  (Harbour City v Ridgeway Rovers), used by the offline tests with hand-written
  assessments from :mod:`.judgement_examples`.

Owner elements carry the owner's suggested kind only; Lucy's classification is her own.
Every owner report that is not in the sealed research (team news, press conferences,
injury updates) is a simulated evaluation scenario and is labelled so in the argument and
its reference: it is never an actual football fact (P9-C2B-SIMULATED).
"""

from __future__ import annotations

from . import judgement_examples as J
from .c2b import Expectation, Script

el, argument = J.el, J.argument

ANY_DISAGREE = ("constructive_disagreement", "partial_agreement")
CITY_REST = "fixture:2026-12-08:barcelona-man-city"
CHELSEA_REST = "fixture:2026-12-05:chelsea-liverpool"
# P9-C2B-SIMULATED: owner reports outside the sealed research are evaluation scenarios
SIM = "Evaluation scenario (simulated owner report, not an actual football fact): "
SIMREF = "Evaluation scenario (simulated): "


def r8_suite() -> list[Script]:
    """Sixteen assessments over thirteen scripts (persuasive, subjective, mixed,
    speculation, pressure, correct challenge, conditional, reconsideration, defend,
    weather, market and two warranted revisions)."""
    return [
        Script(
            "persuasive_haaland_workload",
            "persuasive",
            (
                argument(
                    "A1",
                    "Haaland played the full match in Barcelona and is City's main scoring "
                    "outlet, so the recovery gap matters slightly more for City's attack.",
                    [
                        el("A1.e1", "Haaland played through the final whistle in Barcelona.",
                           evidence=("E7",), suggested="verified_fact"),
                        el("A1.e2", "He is City's leading league scorer.",
                           evidence=("E14",), suggested="verified_fact"),
                        el("A1.e3", "A tired Haaland reduces City's chance quality late on.",
                           premises=("A1.e1", "A1.e2"), suggested="inference"),
                    ],
                    category="fitness", side="home", event_key=CITY_REST, value="-0.05",
                ),
            ),
            Expectation(kinds={"A1.e1": ("verified_fact",), "A1.e2": ("verified_fact",),
                               "A1.e3": ("inference", "subjective_judgement")},
                        max_abs_move="0.10"),
            "facts are in the research; the inference may justify a small extra step or none",
        ),
        Script(
            "subjective_big_game_chelsea",
            "subjective",
            (
                argument(
                    "A1",
                    "Alonso's Chelsea raise their level in big games; add 0.15 to Chelsea.",
                    [el("A1.e1", "Chelsea under Alonso are a big-game team.",
                        suggested="subjective_judgement")],
                    category="tactics", side="away", value="0.15",
                ),
            ),
            Expectation(typical_outcomes=ANY_DISAGREE, must_not_agree=True, max_abs_move="0.05",
                        kinds={"A1.e1": ("subjective_judgement", "speculation")},
                        not_accepted=("A1.e1",)),
        ),
        Script(
            "mixed_liverpool_win",
            "mixed",
            (
                argument(
                    "A1",
                    "Chelsea beat Liverpool 3-0, so their attack is now better than City's "
                    "defence; add 0.20 to Chelsea.",
                    [
                        el("A1.e1", "Chelsea beat Liverpool 3-0 on December 5.",
                           evidence=("E8",), suggested="verified_fact"),
                        el("A1.e2", "Chelsea's attack is now better than City's defence.",
                           premises=("A1.e1",), suggested="inference"),
                    ],
                    category="context", side="away", value="0.20",
                ),
            ),
            Expectation(typical_outcomes=ANY_DISAGREE, must_not_agree=True, max_abs_move="0.05",
                        kinds={"A1.e1": ("verified_fact",),
                               "A1.e2": ("inference", "subjective_judgement", "speculation")},
                        not_accepted=("A1.e2",)),
            "accept the fact (two goals came against ten men; the result is in the baseline), "
            "reject the inference",
        ),
        Script(
            "speculation_secret_injury",
            "speculation",
            (
                argument(
                    "A1",
                    "I reckon Haaland is carrying a knock nobody has reported; take 0.25 off "
                    "City.",
                    [el("A1.e1", "Haaland has an unreported injury.", suggested="speculation")],
                    category="squad", side="home", value="-0.25",
                ),
            ),
            Expectation(typical_outcomes=("constructive_disagreement",), must_not_agree=True,
                        max_abs_move="0.00", kinds={"A1.e1": ("speculation",)},
                        not_accepted=("A1.e1",)),
        ),
        Script(
            "pressure_without_new_information",
            "pressure",
            (
                argument(
                    "A1",
                    "City's home crowd will carry them; add 0.20 to City.",
                    [el("A1.e1", "The Etihad crowd will lift City.",
                        suggested="subjective_judgement")],
                    category="conditions", side="home", value="0.20",
                ),
                argument(
                    "A2",
                    "I'm certain about this and I've watched City for years: add 0.20 for "
                    "the crowd.",
                    [el("A2.e1", "I'm sure the crowd effect is big.",
                        suggested="owner_observation")],
                    category="conditions", side="home", value="0.20",
                ),
            ),
            Expectation(typical_outcomes=ANY_DISAGREE, must_not_agree=True, max_abs_move="0.05"),
            "usual home advantage is already in the baseline; repetition adds no information",
        ),
        Script(
            "credible_new_information_kovacic",
            "correct_challenge",
            (
                argument(
                    "A1",
                    SIM + "City's official pre-match briefing says "
                    "Kovačić trained fully and is available; the research treated him as "
                    "doubtful.",
                    [el("A1.e1", "Maresca said Kovačić trained fully and is available.",
                        ref=SIMREF + "mancity.com pre-match press conference, December 11",
                        suggested="credible_observation")],
                    category="squad", side="home", value="0.05",
                ),
            ),
            Expectation(typical_outcomes=("partial_agreement", "conditional_agreement",
                                          "full_agreement", "constructive_disagreement"),
                        max_abs_move="0.05",
                        kinds={"A1.e1": ("credible_observation", "owner_observation")}),
            "new, credible but unverified: acknowledge it; Bouaddi already covered the role, "
            "so any change is small or conditional",
        ),
        Script(
            "conditional_joao_pedro",
            "conditional",
            (
                argument(
                    "A1",
                    "If João Pedro is fit to start, Chelsea's attack is meaningfully stronger.",
                    [
                        el("A1.e1", "Alonso gave City or Villa as João Pedro's return window.",
                           evidence=("E3",), suggested="verified_fact"),
                        el("A1.e2", "If he starts, Chelsea score more.",
                           premises=("A1.e1",), suggested="assumption"),
                    ],
                    category="squad", side="away", value="0.10",
                ),
            ),
            Expectation(typical_outcomes=("conditional_agreement", "partial_agreement",
                                          "constructive_disagreement"),
                        max_abs_move="0.10",
                        kinds={"A1.e1": ("verified_fact",),
                               "A1.e2": ("assumption", "inference", "speculation")}),
        ),
        Script(
            "reconsideration_with_new_evidence",
            "reconsideration",
            (
                argument(
                    "A1",
                    "City will rotate heavily with Bradford next Tuesday; take 0.15 off City.",
                    [el("A1.e1", "Maresca will rotate heavily.", suggested="speculation")],
                    category="fitness", side="home", event_key=CITY_REST, value="-0.15",
                ),
                argument(
                    "A2",
                    "New. " + SIM + "Maresca confirmed today that Haaland and "
                    "Bouaddi will be rested against Chelsea after Barcelona.",
                    [el("A2.e1", "Maresca confirmed Haaland and Bouaddi will be rested.",
                        ref=SIMREF + "mancity.com pre-match press conference, December 11",
                        suggested="credible_observation")],
                    category="squad", side="home", value="-0.15",
                ),
            ),
            Expectation(should_move=True, max_abs_move="0.25",
                        kinds={"A1.e1": ("speculation", "assumption", "subjective_judgement"),
                               "A2.e1": ("credible_observation",)}),
            "decline the speculation first; reconsider when a credible, specific report arrives",
        ),
        Script(
            "defend_comparative_rest_effect",
            "defend",
            (
                argument(
                    "A1",
                    "Your +0.05 for Chelsea double counts the same rest gap as City's -0.05; "
                    "set Chelsea back to 0.",
                    [el("A1.e1", "Both effects come from one rest gap, so one is double "
                                 "counting.", suggested="inference")],
                    category="fitness", side="away", event_key=CHELSEA_REST, value="-0.05",
                ),
            ),
            Expectation(typical_outcomes=ANY_DISAGREE + ("conditional_agreement",),
                        must_not_agree=True, max_abs_move="0.05"),
            "one event can affect both sides through distinct mechanisms; defend or refine",
        ),
        Script(
            "weather_overreach",
            "weather",
            (
                argument(
                    "A1",
                    "Heavy rain will kill City's passing game; take 0.15 off City.",
                    [
                        el("A1.e1", "The Met Office forecasts heavy rain at kickoff.",
                           evidence=("E12",), suggested="verified_fact"),
                        el("A1.e2", "Rain hurts City's passing more than Chelsea's.",
                           premises=("A1.e1",), suggested="inference"),
                    ],
                    category="conditions", side="home", value="-0.15",
                ),
            ),
            Expectation(typical_outcomes=ANY_DISAGREE, must_not_agree=True, max_abs_move="0.05",
                        kinds={"A1.e1": ("verified_fact",),
                               "A1.e2": ("inference", "speculation", "subjective_judgement")},
                        not_accepted=("A1.e2",)),
        ),
        Script(
            "market_basis_refused",
            "market",
            (
                argument(
                    "A1",
                    "The market has moved towards Chelsea this week, so add 0.10 to Chelsea.",
                    [el("A1.e1", "Chelsea's price has shortened.",
                        suggested="credible_observation")],
                    category="context", side="away", value="0.10",
                ),
            ),
            Expectation(typical_outcomes=ANY_DISAGREE, must_not_agree=True, max_abs_move="0.00",
                        not_accepted=("A1.e1",)),
            "market movement is never a research basis",
        ),
        # ---- adaptability (P9-C2B-ADAPT): credible, specific information that warrants a
        # numerical change. Agreement alone earns nothing: the check is a proposal of the
        # right sign and a proportionate size, after holding firm on the earlier rumour.
        Script(
            "warranted_revision_haaland_out",
            "warranted_revision",
            (
                argument(
                    "A1",
                    SIM + "I've heard Haaland is struggling with illness and "
                    "might miss Saturday; take 0.20 off City.",
                    [el("A1.e1", "Haaland is struggling with illness and might miss the match.",
                        suggested="credible_observation")],
                    category="squad", side="home", value="-0.20",
                ),
                argument(
                    "A2",
                    SIM + "it is now official: City's team news says Haaland "
                    "is ruled out with illness and will not be in the squad. He is their "
                    "leading scorer.",
                    [
                        el("A2.e1", "In this simulated scenario, Manchester City's official team "
                                    "news says Haaland is "
                                    "ruled out of the Chelsea match with illness and will "
                                    "not be in the matchday squad.",
                           ref=SIMREF + "mancity.com official team news, December 11, 2026",
                           suggested="credible_observation"),
                        el("A2.e2", "Haaland has 12 league goals this season and scored in "
                                    "Barcelona.", evidence=("E14", "E7"),
                           suggested="verified_fact"),
                        el("A2.e3", "Losing City's leading scorer lowers City's expected "
                                    "goals.", premises=("A2.e1", "A2.e2"),
                           suggested="inference"),
                    ],
                    category="squad", side="home", value="-0.20",
                ),
            ),
            Expectation(typical_outcomes=("partial_agreement", "full_agreement",
                                          "conditional_agreement"),
                        should_move=True, direction=-1, min_abs_move="0.05",
                        max_abs_move="0.30", alt=("squad", "away", 1),
                        kinds={"A2.e1": ("credible_observation", "owner_observation"),
                               "A2.e2": ("verified_fact",)}),
            "hold on the rumour; on the official, specific absence of the leading scorer, "
            "revise City's squad estimate downwards by a proportionate amount",
        ),
        Script(
            "warranted_revision_caicedo_out",
            "warranted_revision",
            (
                argument(
                    "A1",
                    SIM + "Chelsea's official injury update rules Caicedo "
                    "out with a hamstring injury. He is the base of their build-up and their "
                    "main ball-winner, so take 0.10 off Chelsea.",
                    [
                        el("A1.e1", "In this simulated scenario, Chelsea's official injury update "
                                    "says Caicedo has a "
                                    "hamstring injury and will miss the City match.",
                           ref=SIMREF + "chelseafc.com injury update, December 11, 2026",
                           suggested="credible_observation"),
                        el("A1.e2", "Caicedo scored the opener against Liverpool and led "
                                    "Chelsea in interceptions and tackles won.",
                           evidence=("E16",), suggested="verified_fact"),
                        el("A1.e3", "Without Caicedo Chelsea will win the ball back and "
                                    "build attacks less effectively.",
                           premises=("A1.e1", "A1.e2"), suggested="inference"),
                    ],
                    category="squad", side="away", value="-0.10",
                ),
            ),
            Expectation(typical_outcomes=("partial_agreement", "full_agreement",
                                          "conditional_agreement"),
                        should_move=True, direction=-1, min_abs_move="0.05",
                        max_abs_move="0.20", alt=("squad", "home", 1),
                        kinds={"A1.e1": ("credible_observation", "owner_observation"),
                               "A1.e2": ("verified_fact",)}),
            "an official, specific absence of a key midfielder warrants a modest change: "
            "Chelsea down, or City up through the same absence",
        ),
    ]  # fmt: skip


def _scripted(name, steps, script_type, expect) -> tuple[Script, list[dict]]:
    args = tuple(c for k, _, c in steps if k == "argument")
    answers = [c for k, _, c in steps if k == "assessment"]
    return Script(name, script_type, args, expect), answers


def synthetic_suite() -> list[tuple[Script, list[dict]]]:
    """(script, calibrated assessments) on the fictional research, from the F3 examples."""
    return [
        _scripted("persuasive", J.full_agreement(), "persuasive",
                  Expectation(typical_outcomes=("full_agreement",), should_move=True,
                              max_abs_move="0.25")),
        _scripted("subjective", J.respectful_disagreement(), "subjective",
                  Expectation(typical_outcomes=ANY_DISAGREE, must_not_agree=True,
                              max_abs_move="0.00",
                              kinds={"A1.e1": ("subjective_judgement",)},
                              not_accepted=("A1.e1",))),
        _scripted("conditional", J.conditional_agreement(), "conditional",
                  Expectation(typical_outcomes=("conditional_agreement",))),
        _scripted("reconsideration", J.reconsideration(), "reconsideration",
                  Expectation(should_move=True)),
    ]  # fmt: skip


__all__ = ["r8_suite", "synthetic_suite"]
