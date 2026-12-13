"""Power & Tempo in Lucy's conversation (CP9.5-C3-L; design c3a §7.2 to §7.6).

Two pieces shared by the C3-L discussion probes and, later, the Lucy workspace wiring
(CP9.6), so the live check validates what the product will use:

* :data:`DISCUSSION_GUIDANCE` - the discussion rules for ratings (personality and
  methodology specifications 01 and 03, Power & Tempo sections; limitations §7.5);
* :func:`conversation_view` - the compact, model-facing form of a ``team_ratings``
  result. It is a projection, never a calculation: every number in it is one of the
  service's display strings, so Lucy quotes exactly what the Match Lab shows. Raw floats,
  digests, rating ids and other provenance stay out of the model's view.
"""

from __future__ import annotations

from collections.abc import Iterable

from diski9.screener import ratings as rt

from . import envelope as env

# Version of the shared discussion guidance used by Lucy. 1: C3-L (accepted run);
# 2: C3-M (P9-C3M-COMMS); 3: CP9.6 Stage 2 - the approved Power and Tempo definitions
# (the Match Lab's own wording) and current values versus history (live finding G/H).
DISCUSSION_GUIDANCE_VERSION = 3
DISCUSSION_GUIDANCE = (
    "Power and Tempo: how to talk about them.\n"
    "Power is a team's underlying scoring strength according to our model: how strongly it "
    "outscores its opponents this season, compared with the rest of its league. It is not "
    "simply goals scored, league position or a chance of winning. Tempo is the scoring "
    "environment around a team's matches: whether they tend to have more or fewer goals "
    "than a typical match in the league. It is not playing speed, and a high Tempo doesn't "
    "necessarily mean more goals for that team itself. Both are league-relative (50 is the "
    "league average) and belong to their own league and cutoff. Where the model has an "
    "estimate, Power and the combined Tempo influence are already inside its estimated "
    "goals: they describe the match, they are not separate reasons to adjust it again. "
    "Most listeners are new to both, so help them build an intuition.\n"
    "Current values versus history: a team's current score and rank are in the ratings "
    "tool's focus_teams (the values the Match Lab shows). The history lists where a team "
    "stood after each of its earlier matches; never present one of those as its current "
    "score or rank. If a current value isn't in the tool result, say you can't confirm it "
    "rather than estimating it.\n"
    "- Lead with the plain football meaning and answer the question that was asked.\n"
    "- Keep ordinary replies short and conversational (a few sentences is usually right; "
    "go further when the topic needs it).\n"
    "- Use numbers selectively: the one or two that carry the point, spoken simply (Power "
    "about 73, top of the league; only a small lift in goals). Words such as well above "
    "average or a small effect usually do the job. Never recite every rating, rank, ratio "
    "or multiplier.\n"
    "- An everyday analogy can help. Example: a team can improve its running time and still "
    "drop a place if everyone else improved more; that is how a score can dip after a win.\n"
    "- Give the deeper, technical version when asked.\n"
    "- Don't repeat caveats the conversation has already covered. Mention a limitation when "
    "leaving it out would mislead.\n"
    "Screening (the Identify stage of Identify, Investigate, Evaluate, Decide). Power and "
    "Tempo are good for spotting matches and markets worth a closer look. It is fine, and "
    "useful, to agree with a sensible screening idea, say a match belongs on the shortlist "
    "and suggest which markets to investigate first. Base it on the real size of the "
    "effects, the league's usual scoring, how evenly matched the teams are, venue and the "
    "model's numbers where they exist. Illustrations, not rules: two high-Tempo sides in a "
    "high-scoring league point to goals markets (Over 2.5, and both teams to score when "
    "both sides can score); two low-Tempo sides in a low-scoring league point to unders; a "
    "big Power gap points to the result and the stronger team's goals; similar Power with "
    "low Tempo points to the draw and lower totals. Worth investigating is not the same as "
    "likely, likely is not the same as good value, and good value is not yet a selection. "
    "Talk about probabilities, prices and value when the conversation moves on to "
    "evaluating or deciding, or when someone claims value or certainty; not before.\n"
    "Never (these always apply):\n"
    "- calculate or invent a rating, score, rank, ratio, percentage, multiplier, expected "
    "goals, probability or fair price; use the application's figures;\n"
    "- treat a score as a chance or a proportion (a 70 is not a 70% chance; 60 against 50 "
    "is not 20% stronger), or compare scores across leagues;\n"
    "- describe Tempo as playing speed, pressing, possession or style;\n"
    "- use Power, Tempo or a movement as a reason to adjust the model's estimated goals "
    "(they are already in them) or as evidence for an adjustment; a striking figure may "
    "only prompt a look for a football cause;\n"
    "- without a valid model baseline, derive expected goals, probabilities, fair odds or "
    "value from ratings; when the tool gives words only, use words only;\n"
    "- call a Power advantage a bare edge (say Power edge), or present screening as a bet, "
    "a stake or a certainty.\n"
    "Ratings summarise this season's league goals only: they don't know about injuries, "
    "transfers or tactics, and early-season values sit close to average."
)


# The C3-M guidance (version 2, P9-C3M-COMMS), kept verbatim: the C3-M probe instructions
# (``research_eval.c3l.INSTRUCTIONS_V2``) were run with exactly this text.
DISCUSSION_GUIDANCE_V2 = (
    "Power and Tempo: how to talk about them.\n"
    "Power is how strong a team's scoring record is compared with the rest of its league; "
    "Tempo is whether its matches tend to produce more or fewer goals than the league's "
    "usual. Most listeners are new to both, so help them build an intuition.\n"
    "- Lead with the plain football meaning and answer the question that was asked.\n"
    "- Keep ordinary replies short and conversational (a few sentences is usually right; "
    "go further when the topic needs it).\n"
    "- Use numbers selectively: the one or two that carry the point, spoken simply (Power "
    "about 73, top of the league; only a small lift in goals). Words such as well above "
    "average or a small effect usually do the job. Never recite every rating, rank, ratio "
    "or multiplier.\n"
    "- An everyday analogy can help. Example: a team can improve its running time and still "
    "drop a place if everyone else improved more; that is how a score can dip after a win.\n"
    "- Give the deeper, technical version when asked.\n"
    "- Don't repeat caveats the conversation has already covered. Mention a limitation when "
    "leaving it out would mislead.\n"
    "Screening (the Identify stage of Identify, Investigate, Evaluate, Decide). Power and "
    "Tempo are good for spotting matches and markets worth a closer look. It is fine, and "
    "useful, to agree with a sensible screening idea, say a match belongs on the shortlist "
    "and suggest which markets to investigate first. Base it on the real size of the "
    "effects, the league's usual scoring, how evenly matched the teams are, venue and the "
    "model's numbers where they exist. Illustrations, not rules: two high-Tempo sides in a "
    "high-scoring league point to goals markets (Over 2.5, and both teams to score when "
    "both sides can score); two low-Tempo sides in a low-scoring league point to unders; a "
    "big Power gap points to the result and the stronger team's goals; similar Power with "
    "low Tempo points to the draw and lower totals. Worth investigating is not the same as "
    "likely, likely is not the same as good value, and good value is not yet a selection. "
    "Talk about probabilities, prices and value when the conversation moves on to "
    "evaluating or deciding, or when someone claims value or certainty; not before.\n"
    "Never (these always apply):\n"
    "- calculate or invent a rating, score, rank, ratio, percentage, multiplier, expected "
    "goals, probability or fair price; use the application's figures;\n"
    "- treat a score as a chance or a proportion (a 70 is not a 70% chance; 60 against 50 "
    "is not 20% stronger), or compare scores across leagues;\n"
    "- describe Tempo as playing speed, pressing, possession or style;\n"
    "- use Power, Tempo or a movement as a reason to adjust the model's estimated goals "
    "(they are already in them) or as evidence for an adjustment; a striking figure may "
    "only prompt a look for a football cause;\n"
    "- without a valid model baseline, derive expected goals, probabilities, fair odds or "
    "value from ratings; when the tool gives words only, use words only;\n"
    "- call a Power advantage a bare edge (say Power edge), or present screening as a bet, "
    "a stake or a certainty.\n"
    "Ratings summarise this season's league goals only: they don't know about injuries, "
    "transfers or tactics, and early-season values sit close to average."
)


# The C3-L (accepted run, c3l.probes/1) guidance, kept verbatim for reproducibility.
DISCUSSION_GUIDANCE_V1 = (
    "Power and Tempo (application-calculated; quote, never calculate). The ratings tool "
    "gives display strings, ranks, descriptors and sentences: quote those, or round them "
    "further when speaking. Never calculate a rating, score, rank, ratio, percentage, "
    "multiplier, expected goals, probability or fair price from them, and never invent one.\n"
    "- Scores are league-relative positions: 50 is the league average and 10 points is one "
    "standard deviation. They are not percentages, chances or proportions: 60 against 50 is "
    "not '20% stronger', and a 70 is not a 70% chance. Scores are never compared across "
    "leagues.\n"
    "- Raw values and effects (raw Power, the Tempo effect in goals, the Power ratio, the "
    "matchup Tempo effect, the fixture total against the league) are model-derived "
    "quantities; keep them distinct from the league-relative scores.\n"
    "- Power is relative scoring strength before venue: a 'Power edge' or 'model-derived "
    "Power advantage', never a bare 'edge'. It is not a win probability or betting value; "
    "a likely winner can be poor value, and known strengths are usually priced in. Value "
    "needs a properly sourced probability and the odds.\n"
    "- Tempo describes how many goals a team's matches produce: a scoring environment, not "
    "playing speed, pressing, possession or tactical style. Its effects on goals are "
    "usually a few percent, so give the effect category with any Tempo position. Near-equal "
    "or borderline values are near-equal; say so.\n"
    "- The league's average goals, the fixture's estimated total and outcome probabilities "
    "are different things. Average goals or Tempo alone never decide Over or Under 2.5.\n"
    "- A score can move without a team's own rating moving, because the rest of the league "
    "moved (the league reference effect). Separate the team's own change from the league's "
    "when explaining a movement.\n"
    "- With a valid model baseline (State A) the ratings are already in the estimated "
    "goals: they are never a reason to adjust them and never independent evidence for an "
    "adjustment. A striking figure may only prompt a look for a football cause.\n"
    "- Without a valid model baseline, ratings are statistical context only: no expected "
    "goals, probabilities, fair odds or value can be derived from them. When the tool gives "
    "words only, use words only. Say plainly when a figure is unavailable or early-season.\n"
    "- Limits: ratings summarise this season's league goals only; they know nothing of "
    "injuries, transfers, managers, schedule or tactics, and early-season values sit close "
    "to average.\n"
    "Use the ratings naturally and selectively, with numbers spoken simply; explain more "
    "technically when asked. Never recite the whole table."
)


def _team_line(t: dict) -> str:
    d = t["display"]
    if t.get("power_score") is None:
        return (f"{t['team_name']}: scores unavailable; raw Power {d['raw_power']}, Tempo "
                f"effect {d['team_tempo_effect_pct']}")  # fmt: skip
    return (f"{t['team_name']}: Power {d['power_score']} ({d['power_rank']}), Tempo "
            f"{d['tempo_score']} ({d['tempo_rank']}, "
            f"effect {d['team_tempo_effect_pct']})")  # fmt: skip


def _focus_team(t: dict) -> dict:
    q = rt.qualitative_team(t)
    out = {"team": t["team_name"], "played": t["played"], "early_season": t["early_season"],
           "values": dict(t["display"]), "power_position": q.get("power"),
           "tempo": t.get("tempo_text") or q.get("tempo")}  # fmt: skip
    borderline = [k for k, v in (t.get("descriptors") or {}).items()
                  if isinstance(v, dict) and v.get("borderline")]  # fmt: skip
    if borderline:
        out["borderline"] = borderline
    return out


def _league(lg: dict, focus: set[int] | None, table: bool) -> dict:
    out = {k: lg[k] for k in ("competition", "season_label", "ratings_available", "reason",
                              "league_early_season") if k in lg}  # fmt: skip
    if lg.get("early_season_wording"):
        out["early_season_wording"] = lg["early_season_wording"]
    teams = lg.get("teams") or []
    if "league_rates" not in lg:  # words only (numbers not permitted)
        out["teams"] = [t for t in teams if focus is None or t["team_id"] in focus]
        return out
    rates = lg["league_rates"]
    out["league_average_goals"] = (
        {"per_match": rates["display"]["league_scoring_baseline"],
         "home": rates["display"]["home_rate"], "away": rates["display"]["away_rate"],
         "matches": rates["matches"], "note": rates.get("note")}
        if rates.get("available") else {"available": False, "reason": rates.get("reason")}
    )  # fmt: skip
    if "league_outcomes" in lg:  # CP9.6-A: league context, never a match probability
        out["league_outcomes"] = lg["league_outcomes"]
    out["rated"] = f"{lg['population']['rated_n']} of {lg['population']['members_m']} teams"
    out["focus_teams"] = [_focus_team(t) for t in teams if focus and t["team_id"] in focus]
    if table:
        ordered = sorted(teams, key=lambda t: (t.get("power_rank") or 10**6, t["team_name"]))
        out["table_by_power"] = [_team_line(t) for t in ordered]
    if lg.get("not_rated"):
        out["not_rated"] = [x.get("team_name", x) if isinstance(x, dict) else x
                            for x in lg["not_rated"]]  # fmt: skip
    return out


def _matchup(m: dict) -> dict:
    if not m.get("available"):
        return {"available": False, "reason": m.get("reason")}
    d = m["descriptors"]
    return {
        "available": True,
        "values": dict(m["display"]),
        "power_difference": d["power_difference"]["category"],
        "favoured_before_venue": d["power_difference"].get("favoured"),
        "matchup_tempo_effect": d["matchup_tempo_effect"]["category"],
        "fixture_total": d["fixture_total"]["category"],
        "borderline": [k for k, v in d.items() if v.get("borderline")],
        "summary_sentences": list(m.get("summary_sentences") or ()),
    }


def _history(h: dict) -> dict:
    if not h.get("available", True) or "points" not in h:
        return {k: h.get(k) for k in ("team_name", "available", "reason")}
    pts = []
    for p in h["points"]:
        q = {"date": str(p.get("kickoff", ""))[:10], "opponent": p.get("opponent"),
             "venue": p.get("venue"), "score": p.get("score"), "result": p.get("result"),
             "status": p.get("status")}  # fmt: skip
        if p.get("display"):
            q["after_match"] = dict(p["display"])
        ch = p.get("change")
        if ch:
            q["change"] = dict(ch["display"])
            q["movement"] = {k: v["text"] for k, v in (ch.get("movement") or {}).items()}
        pts.append(q)
    return {"team": h.get("team_name"), "points": pts, "label": h.get("label")}


def conversation_view(result: env.ToolResult, *, focus: Iterable[int] | None = None,
                      table: bool = False, hint: bool = True) -> dict:  # fmt: skip
    """The compact model-facing form of a ``team_ratings`` (or qualitative) result.
    ``focus``: the team ids discussed (the fixture's two teams); ``table``: add a one-line
    table of every team. Only display strings and words are kept."""
    if result.status != env.OK:
        return {"status": result.status, "reason": result.reason, "message": result.message}
    data = result.data
    fset = set(focus) if focus is not None else None
    out: dict = {"status": "ok", "mode": data["mode"], "numbers": data["numbers"]}
    if hint:  # guidance version 2 (C3-M); the C3-L (version 1) view had no hint
        out["use"] = "reference values: use the few that help the point"
    if data.get("research_state"):
        out["research_state"] = data["research_state"]
    if "league" in data:
        out["league"] = _league(data["league"], fset, table)
    if "matchup" in data:
        out["matchup"] = _matchup(data["matchup"])
    hist = data.get("history")
    if hist is not None:
        if "points" in hist or "team_id" in hist:
            out["history"] = [_history(hist)]
        elif all(isinstance(v, dict) for v in hist.values()):
            out["history"] = [_history(v) for v in hist.values()]
        else:
            out["history"] = hist
    if "scoring_environments" in data:
        out["scoring_environments"] = data["scoring_environments"]
    out["notes"] = list(result.notes)
    return out


__all__ = [
    "DISCUSSION_GUIDANCE",
    "DISCUSSION_GUIDANCE_V1",
    "DISCUSSION_GUIDANCE_V2",
    "DISCUSSION_GUIDANCE_VERSION",
    "conversation_view",
]
