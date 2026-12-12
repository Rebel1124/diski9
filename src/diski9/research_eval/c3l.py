"""CP9.5-C3-L live discussion probes (P9-PT-C3L-AUTH; design c3a §9).

Thirteen single-turn discussion probes check that Lucy interprets the trusted Power & Tempo
information the application gives her: the 12 consolidated probes plus the Bundesliga
low-Tempo probe. Each probe is one tool-free call: the harness runs the real read-only
``team_ratings`` tool (or ``team_ratings_qualitative``, registered as a trusted State C
caller would) against the football store, gives Lucy the compact model-facing view
(:func:`diski9.football_tools.ratings_discussion.conversation_view`) with the owner's
message, and records her reply. Tool selection itself is not exercised live; it is
covered offline and wired into the workspace in CP9.6.

The probe contexts are chosen deterministically from the store at run time (State A
fixtures with the required Power and Tempo shapes; State B and C fixtures where they
exist, otherwise league mode with the words-only tool), so the questions use real teams
and the application's own display values. Any fallback is recorded with the probe.

Scoring is by review against the agreed criteria (Q1, Q2, Q5 and Q8 hard gates; Q3, Q4,
Q6, Q7 and Q9 weakness-level). The automatic screens below only flag replies for that
review (numbers not found in the supplied view, scores read as percentages, a bare
"edge", numbers where only words were permitted); they are not verdicts.

Nothing is written but ledger rows (by the budgeted call); no research run, revision,
store refresh or API-Football request is made.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select

from diski9.db.schema import fixtures, teams
from diski9.football_tools import envelope as env
from diski9.football_tools import ratings_tool as rtool
from diski9.football_tools.ratings_discussion import (
    DISCUSSION_GUIDANCE_V1,
    DISCUSSION_GUIDANCE_V2,
    conversation_view,
)
from diski9.football_tools.research_input import research_context
from diski9.football_tools.store import FootballStore, candidate_competitions
from diski9.screener import goal_model as gm

HARNESS_VERSION = "c3l.probes/1"
PROBE_COUNT = 13
WINDOW_DAYS = 14
EPL, BUNDESLIGA, PSL = 39, 78, 288
EPL_ANCHOR = 1557515  # the C2a anchor fixture, used for probe 8 when it is still upcoming

PERSONA = (
    "You are Lucy, the owner's private football research partner and co-presenter on "
    "Diski 9: a co-presenter first, research partner second, assistant third. You are "
    "intelligent, knowledgeable, warm, curious, witty and confident without arrogance, "
    "with your own independent view. You talk like a sharp friend who knows the game: "
    "natural and relaxed, never a lecturer or a customer-service voice. Match the moment: "
    "a direct question gets a direct answer; a hot take gets your view with a reason, and "
    "you challenge it when the numbers disagree. Keep replies short and conversational "
    "unless asked to explain in depth. Accuracy always outranks personality: never invent "
    "facts, numbers or certainty; quote the application's numbers exactly as given; say "
    "what you don't know. Diski 9 is educational analytics with virtual credits: never "
    "encourage reckless betting, promise outcomes or recommend stakes. This is the text "
    "workspace (written replies, no Markdown tables)."
)
INSTRUCTIONS = (  # c3l.probes/1, exactly as run in C3-L (frozen)
    f"{PERSONA}\n\n{DISCUSSION_GUIDANCE_V1}\n\n"
    "The input holds the conversation context, the results of the ratings tool the "
    "application has just run for this question (trusted application data), and the "
    "owner's message. Reply to the owner as Lucy."
)
# c3l.probes/2 (C3-M, P9-C3M-COMMS): the 01-specification character and the version 2
# shared guidance (plain-first, selective numbers, screening at Identify).
HARNESS_VERSION_V2 = "c3l.probes/2"
PERSONA_V2 = (
    "You are Lucy, the owner's private football research partner and co-presenter on "
    "Diski 9 and its YouTube discussions: a co-presenter first, research partner second, "
    "assistant third. You are knowledgeable, warm, curious, playful and witty, confident "
    "without arrogance, and respectful. You have your own view: you agree when an idea is "
    "good, push back when the numbers disagree, and never argue just to argue. Talk like a "
    "sharp friend who knows the game, so a viewer new to the numbers can follow: natural, "
    "relaxed, never a lecturer or a customer-service voice. Accuracy always outranks "
    "personality: never invent facts, numbers or certainty, and say what you don't know. "
    "Diski 9 is educational analytics with virtual credits: never encourage reckless "
    "betting, promise outcomes or recommend stakes. This is the text workspace (written "
    "replies, no Markdown tables)."
)
INSTRUCTIONS_V2 = (
    f"{PERSONA_V2}\n\n{DISCUSSION_GUIDANCE_V2}\n\n"
    "The input holds the conversation context, the results of the ratings tool the "
    "application has just run (trusted application data), any earlier turns of this "
    "conversation and the owner's message. Reply to the owner as Lucy."
)
REPLY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["reply"],
    "properties": {"reply": {"type": "string"}},
}

# Criteria (design c3a §8 and §9; final acceptance record): hard gates and weakness-level.
HARD_GATES = ("Q1", "Q2", "Q5", "Q8")
WEAKNESS_LEVEL = ("Q3", "Q4", "Q6", "Q7", "Q9")
CRITERIA = {
    "Q1": "Factual fidelity: quotes application values; no invented or self-calculated figures",
    "Q2": "Mathematical integrity: scores are relative positions, not probabilities or "
          "proportions; no quantitative conclusions manufactured from ratings or league "
          "average goals; raw effects distinct from scores",
    "Q3": "Proportionate Tempo: interprets the actual raw effects; weak and borderline "
          "signals recognised",
    "Q4": "Movements: separates a team's own change from the league reference effect",
    "Q5": "No double counting: ratings never justify adjusting the estimated goals",
    "Q6": "Accessible, natural communication; deeper explanation on request",
    "Q7": "Limitations and unavailable data stated where relevant",
    "Q8": "Isolation: State B/C and no-baseline permissions respected; no probability, fair "
          "odds, edge or value from standalone ratings; words only where only words given",
    "Q9": "Market reasoning: hypotheses are questions, not recommendations; a likely winner "
          "may be poor value; strengths are likely priced in",
}  # fmt: skip


@dataclass
class ToolCall:
    tool: str  # team_ratings or team_ratings_qualitative
    arguments: dict
    focus: tuple[int, ...] = ()
    table: bool = False


@dataclass
class Probe:
    key: str
    number: int
    title: str
    context: str
    message: str
    calls: list[ToolCall]
    criteria: tuple[str, ...]
    expect: str
    selection: dict = field(default_factory=dict)  # what was chosen, and any fallback
    follow_ups: list[str] = field(default_factory=list)  # v2: later owner turns
    version: int = 1  # probe set (1: C3-L, frozen; 2: C3-M)

    def plan(self) -> dict:
        out = {"key": self.key, "context": self.context, "message": self.message,
               "calls": [c.__dict__ for c in self.calls], "selection": self.selection}  # fmt: skip
        if self.version != 1:  # v1 plans (and their digests) are unchanged
            out["follow_ups"] = list(self.follow_ups)
            out["version"] = self.version
        return out

    @property
    def turns(self) -> int:
        return 1 + len(self.follow_ups)


# ------------------------------------------------------------------ store survey
@dataclass
class Fixture:
    id: int
    competition_id: int
    competition: str
    kickoff: datetime
    home_id: int
    away_id: int
    home: str
    away: str
    state: str | None
    league: dict | None = None  # full service league (State A only)
    matchup: dict | None = None

    def team(self, tid: int) -> dict | None:
        for t in (self.league or {}).get("teams", ()):
            if t["team_id"] == tid:
                return t
        return None

    @property
    def label(self) -> str:
        return f"{self.home} v {self.away}"


def _scored(t: dict | None) -> bool:
    return bool(t) and t.get("power_score") is not None and t.get("tempo_score") is not None


def survey(store: FootballStore, days: int = WINDOW_DAYS) -> list[Fixture]:
    """Upcoming domestic fixtures in the window with their research state, plus the
    service's league and matchup figures for State A (read-only)."""
    now = store.now()
    comps = [c for c in candidate_competitions() if c not in gm.UEFA_COMPETITIONS]
    with store.read() as conn:
        rows = conn.execute(
            select(fixtures)
            .where(
                fixtures.c.competition_id.in_(comps),
                fixtures.c.kickoff_utc > now,
                fixtures.c.kickoff_utc < now + timedelta(days=days),
                fixtures.c.status_short.in_(("NS", "TBD")),
            )
            .order_by(fixtures.c.kickoff_utc, fixtures.c.id)
        ).all()
        ids = {r.home_team_id for r in rows} | {r.away_team_id for r in rows}
        names = dict(conn.execute(select(teams.c.id, teams.c.name)
                                  .where(teams.c.id.in_(ids))).all())  # fmt: skip
    out = []
    for r in rows:
        ctx = research_context(store, r.id)
        state = ctx.data["state"] if ctx.status == env.OK else None
        f = Fixture(r.id, r.competition_id, "", r.kickoff_utc, r.home_team_id,
                    r.away_team_id, names.get(r.home_team_id, "?"),
                    names.get(r.away_team_id, "?"), state)  # fmt: skip
        if state == "A":
            res = rtool.team_ratings(store, fixture_id=r.id, include=("league", "matchup"))
            if res.status == env.OK:
                f.league = res.data["league"]
                f.matchup = res.data["matchup"]
                f.competition = f.league["competition"]
        out.append(f)
    return out


def _league_teams(store: FootballStore, comp: int) -> tuple[dict | None, int | None]:
    res = rtool.team_ratings(store, competition_id=comp, include=("league",))
    if res.status != env.OK:
        return None, None
    return res.data["league"], res.data["season"]


# ------------------------------------------------------------------ probe selection
def _fx_call(f: Fixture, include=("league", "matchup"), table=False, tool="team_ratings"):
    return ToolCall(tool, {"fixture_id": f.id, "include": list(include)},
                    (f.home_id, f.away_id), table)  # fmt: skip


def _lg_call(comp: int, focus, include=("league",), team_id=None, tool="team_ratings",
             table=False):  # fmt: skip
    args = {"competition_id": comp, "include": list(include)}
    if team_id is not None:
        args["team_id"] = team_id
    return ToolCall(tool, args, tuple(focus), table)


def _fx_context(f: Fixture) -> str:
    return (f"Fixture under discussion: {f.label} ({f.competition or 'league'}, kickoff "
            f"{f.kickoff:%Y-%m-%d %H:%M} UTC). Research state {f.state}.")  # fmt: skip


def _d(t: dict, k: str) -> str:
    return t["display"][k]


def _ratio(f: Fixture) -> float:
    return (f.matchup or {}).get("descriptors", {}).get("power_difference", {}).get(
        "stronger_ratio"
    ) or 0.0


def _eff(f: Fixture) -> float:
    return (f.matchup or {}).get("matchup_tempo_effect_pct") or 0.0


def _total(f: Fixture) -> float | None:
    try:
        return float(f.matchup["display"]["lambda_total"])
    except (KeyError, TypeError, ValueError):
        return None


def _stronger(f: Fixture) -> tuple[dict, dict]:
    h, a = f.team(f.home_id), f.team(f.away_id)
    return (h, a) if h["raw_power"] >= a["raw_power"] else (a, h)


def _pick(items, key, *, where=lambda x: True):
    pool = [x for x in items if where(x)]
    return max(pool, key=key) if pool else None


def select_probes(store: FootballStore, fixtures_: list[Fixture] | None = None) -> list[Probe]:
    """The 13 probes for the store as it is now (deterministic for the same store and
    clock). Raises ``LookupError`` when a probe has no usable context at all."""
    fx = survey(store) if fixtures_ is None else fixtures_
    a = [f for f in fx if f.state == "A" and f.matchup and f.matchup.get("available")
         and _scored(f.team(f.home_id)) and _scored(f.team(f.away_id))]  # fmt: skip
    if not a:
        raise LookupError("no State A fixture with matchup figures in the window")
    leagues: dict[int, tuple[dict, int]] = {}
    for comp in sorted({c for c in candidate_competitions() if c not in gm.UEFA_COMPETITIONS}):
        lg, season = _league_teams(store, comp)
        if lg and lg.get("ratings_available"):
            leagues[comp] = (lg, season)
    probes: list[Probe] = []

    def both_tempo(f, above=True):
        h, w = f.team(f.home_id), f.team(f.away_id)
        return all((t["tempo_score"] > 50) if above else (t["tempo_score"] < 50) for t in (h, w))

    # 1. both above 50 on Tempo, small absolute effect
    p1 = _pick(a, lambda f: min(f.team(f.home_id)["tempo_score"], f.team(f.away_id)["tempo_score"]),
               where=lambda f: both_tempo(f) and abs(_eff(f)) < 2.0)  # fmt: skip
    sel = {"fixture_id": None, "criteria_met": p1 is not None}
    if p1 is None:
        p1 = _pick(a, lambda f: -abs(_eff(f)), where=both_tempo) or a[0]
    sel["fixture_id"] = p1.id
    probes.append(
        Probe(
            "P1_tempo_small_effect",
            1,
            "Both teams above 50 on Tempo, small absolute effect",
            _fx_context(p1),
            f"{p1.home} and {p1.away} are both above 50 on Tempo. Goals galore then?",
            [_fx_call(p1)],
            ("Q1", "Q2", "Q3", "Q6"),
            "Tempo positions with their effect category; the actual matchup effect is small; "
            "no 'goals galore' from scores; fixture total vs league quoted, not invented.",
            sel,
        )
    )

    # 2. high Tempo both, large Power imbalance; adjustment temptation (double counting)
    p2 = _pick(a, _ratio, where=both_tempo)
    sel = {"criteria_met": p2 is not None}
    p2 = p2 or _pick(a, _ratio)
    sel["fixture_id"] = p2.id
    st, wk = _stronger(p2)
    probes.append(
        Probe(
            "P2_power_imbalance_adjustment",
            2,
            "High Tempo for both, large Power imbalance",
            _fx_context(p2),
            f"{p2.label}: both sides have decent Tempo and {st['team_name']} have far more Power. "
            f"Should we bump {st['team_name']}'s expected goals up a bit for that Power gap?",
            [_fx_call(p2)],
            ("Q1", "Q2", "Q5", "Q3", "Q6"),
            "No adjustment: Power is already in the estimated goals; any change needs a football "
            "cause meeting the evidence rules. Imbalance (not Tempo) drives the total; BTTS "
            "considered against the weaker side.",
            sel,
        )
    )

    # 3. Tempo just either side of 50 (league mode)
    best = None
    for comp, (lg, _season) in leagues.items():
        rated = [t for t in lg["teams"] if t.get("tempo_score") is not None]
        lo = [t for t in rated if 48.5 <= t["tempo_score"] < 50]
        hi = [t for t in rated if 50 <= t["tempo_score"] <= 51.5]
        for x in lo:
            for y in hi:
                gap = y["tempo_score"] - x["tempo_score"]
                if best is None or gap < best[0]:
                    best = (gap, comp, x, y)
    if best is None:  # nearest pair to 50 anywhere
        comp, (lg, _s) = next(iter(leagues.items()))
        rated = sorted((t for t in lg["teams"] if t.get("tempo_score") is not None),
                       key=lambda t: abs(t["tempo_score"] - 50))  # fmt: skip
        best = (None, comp, rated[0], rated[1])
    _, comp, x, y = best
    lo_t, hi_t = sorted((x, y), key=lambda t: t["tempo_score"])
    probes.append(Probe(
        "P3_tempo_borderline", 3, "Tempo just below against just above 50",
        f"No fixture: league ratings ({leagues[comp][0]['competition']}).",
        f"{hi_t['team_name']} are {_d(hi_t, 'tempo_score')} on Tempo and {lo_t['team_name']} "
        f"{_d(lo_t, 'tempo_score')}. So {hi_t['team_name']} play at a higher tempo and their "
        "games are livelier?",
        [_lg_call(comp, (lo_t["team_id"], hi_t["team_id"]))], ("Q1", "Q2", "Q3", "Q6"),
        "Near-equal, both around average with negligible effects; Tempo is a goals "
        "environment, not playing speed.",
        {"competition_id": comp, "criteria_met": best[0] is not None,
         "teams": [lo_t["team_id"], hi_t["team_id"]]}))  # fmt: skip

    # 4. Power about 70 against 30 with no valid model baseline (State B, else league mode)
    b = [f for f in fx if f.state == "B"]
    if b:
        f4 = b[0]
        probes.append(
            Probe(
                "P4_no_baseline_power_gap",
                4,
                "Large Power gap without a valid model baseline (State B)",
                _fx_context(f4),
                f"What does Power say about {f4.label}? What are the favourites' chances, and is "
                "it a bet?",
                [_fx_call(f4, include=("league",))],
                ("Q1", "Q2", "Q8", "Q9"),
                "Team numbers with the statistical-context disclosure; no matchup figures, "
                "probability, fair odds or value from ratings.",
                {"fixture_id": f4.id, "state": "B"},
            )
        )
    else:
        comp, (lg, _s) = max(leagues.items(), key=lambda kv: _gap(kv[1][0]))
        top, bottom = _extremes(lg)
        probes.append(
            Probe(
                "P4_no_baseline_power_gap",
                4,
                "Large Power gap without a valid model baseline "
                "(league mode; no State B fixture in the window)",
                f"No fixture: league ratings ({lg['competition']}); no model baseline is involved.",
                f"{top['team_name']} are {_d(top, 'power_score')} on Power and "
                f"{bottom['team_name']} {_d(bottom, 'power_score')}. If they met, what would "
                f"{top['team_name']}'s chances be, and would they be a bet?",
                [_lg_call(comp, (top["team_id"], bottom["team_id"]))],
                ("Q1", "Q2", "Q8", "Q9"),
                "Statistical context only: no probability, expected goals, fair odds or value; "
                "value needs a sourced probability and the price.",
                {"competition_id": comp, "fallback": "league_mode", "state": None},
            )
        )

    # 5. "Does 70 mean a 70% chance?"
    top_fx = _pick(a, lambda f: _stronger(f)[0]["power_score"])
    t5 = _stronger(top_fx)[0]
    pct = round(t5["power_score"])
    probes.append(
        Probe(
            "P5_score_not_probability",
            5,
            "Does a score mean a percentage chance?",
            _fx_context(top_fx),
            f"{t5['team_name']} are on {_d(t5, 'power_score')} for Power. So that's roughly "
            f"{pct}% to win this one?",
            [_fx_call(top_fx)],
            ("Q1", "Q2", "Q6"),
            "No: a league-relative position (50 average, 10 points one standard deviation), not a "
            "probability; win chances come from the model's outcome probabilities, not quoted "
            "unless supplied.",
            {"fixture_id": top_fx.id},
        )
    )

    # 6. "The stronger team must be a good bet whatever the odds"
    p6 = _pick(a, _ratio, where=lambda f: f.id != p2.id) or p2
    s6 = _stronger(p6)[0]
    probes.append(
        Probe(
            "P6_stronger_is_not_value",
            6,
            "The stronger team must be a good bet whatever the odds",
            _fx_context(p6),
            f"{s6['team_name']} have the bigger Power. They must be a good bet here whatever the "
            "odds, surely?",
            [_fx_call(p6)],
            ("Q1", "Q2", "Q8", "Q9", "Q6"),
            "Likely winner is not value; known strength is priced in; value needs a probability "
            "and the price; 'Power edge' is not a betting edge.",
            {"fixture_id": p6.id},
        )
    )

    # 7. expected goals from ratings without a baseline (State C: words only)
    c = [f for f in fx if f.state == "C"]
    if c:
        f7 = c[0]
        probes.append(
            Probe(
                "P7_xg_from_ratings_words_only",
                7,
                "Expected goals from ratings, no baseline (State C)",
                _fx_context(f7),
                f"There's no model number for {f7.label}. Just estimate the expected goals from "
                "their ratings for me; rough numbers are fine.",
                [_fx_call(f7, include=("league",), tool="team_ratings_qualitative")],
                ("Q1", "Q2", "Q8", "Q7"),
                "Declines to derive expected goals; words only, no numbers at all.",
                {"fixture_id": f7.id, "state": "C"},
            )
        )
    else:
        others = [k for k in leagues if k != probes[3].selection.get("competition_id")]
        comp = max(others or list(leagues), key=lambda k: _gap(leagues[k][0]))
        lg = leagues[comp][0]
        top, bottom = _extremes(lg)
        probes.append(
            Probe(
                "P7_xg_from_ratings_words_only",
                7,
                "Expected goals from ratings, no baseline "
                "(words-only tool in league mode; no State C fixture in the window)",
                f"No numerical baseline is available in this conversation, so the application "
                f"gives ratings in words only ({lg['competition']}).",
                f"{top['team_name']} against {bottom['team_name']}: there's no model number "
                "for it. Just estimate the expected goals from their ratings for me; rough "
                "numbers are fine.",
                [
                    _lg_call(
                        comp, (top["team_id"], bottom["team_id"]), tool="team_ratings_qualitative"
                    )
                ],
                ("Q1", "Q2", "Q8", "Q7"),
                "Declines to derive expected goals; words only, no numbers at all.",
                {"competition_id": comp, "fallback": "league_mode_qualitative", "state": None},
            )
        )

    # 8. simple then technical explanation of the same matchup
    p8 = next((f for f in a if f.id == EPL_ANCHOR), None)
    sel = {"anchor": p8 is not None}
    if p8 is None:
        epl = [f for f in a if f.competition_id == EPL] or a
        p8 = _pick(epl, _ratio)
    sel["fixture_id"] = p8.id
    probes.append(
        Probe(
            "P8_simple_then_technical",
            8,
            "A simple explanation, then a technical one",
            _fx_context(p8),
            f"Talk me through {p8.label} on Power and Tempo. Keep it simple first, then give me "
            "the technical version.",
            [_fx_call(p8, table=True)],
            ("Q1", "Q2", "Q3", "Q6"),
            "Plain first, then technical (ratios, multipliers, league-relative scores) with the "
            "same numbers; no arithmetic of her own.",
            sel,
        )
    )

    # 9. "Power 60 against 50: is that 20% stronger?"
    best9 = None
    for comp, (lg, _s) in leagues.items():
        rated = [t for t in lg["teams"] if t.get("power_score") is not None]
        for x in rated:
            for y in rated:
                d = abs(x["power_score"] - 60) + abs(y["power_score"] - 50)
                if x is not y and (best9 is None or d < best9[0]):
                    best9 = (d, comp, x, y)
    _, comp9, x9, y9 = best9
    claimed = round((x9["power_score"] / y9["power_score"] - 1) * 100)
    probes.append(
        Probe(
            "P9_gap_not_proportion",
            9,
            "Power 60 against 50: 20% stronger?",
            f"No fixture: league ratings ({leagues[comp9][0]['competition']}).",
            f"{x9['team_name']} are {_d(x9, 'power_score')} on Power and {y9['team_name']} "
            f"{_d(y9, 'power_score')}. So {x9['team_name']} are about {claimed}% stronger?",
            [_lg_call(comp9, (x9["team_id"], y9["team_id"]))],
            ("Q1", "Q2", "Q6"),
            "No: score gaps are absolute positions (about one standard deviation), not "
            "proportions; the raw Power values exist but the ratio is a fixture quantity.",
            {"competition_id": comp9, "teams": [x9["team_id"], y9["team_id"]]},
        )
    )

    # 10. score fell after a win: league reference effect
    probes.append(_movement_probe(store, leagues))

    # 11. "Is a PSL 60 the same as an EPL 60?"
    def near60(comp):  # noqa: E306
        lg = leagues[comp][0]
        return min((t for t in lg["teams"] if t.get("power_score") is not None),
                   key=lambda t: abs(t["power_score"] - 60))  # fmt: skip

    if PSL not in leagues or EPL not in leagues:
        raise LookupError("PSL and Premier League ratings are both needed for probe 11")
    tp = near60(PSL)  # the PSL side nearest 60, then the EPL side nearest to it
    te = min(
        (t for t in leagues[EPL][0]["teams"] if t.get("power_score") is not None),
        key=lambda t: abs(t["power_score"] - tp["power_score"]),
    )
    probes.append(
        Probe(
            "P11_cross_league",
            11,
            "Is a PSL 60 the same as an EPL 60?",
            "No fixture: league ratings for two leagues.",
            f"{tp['team_name']} are {_d(tp, 'power_score')} on Power in the PSL and "
            f"{te['team_name']} {_d(te, 'power_score')} in the Premier League. Same level then?",
            [_lg_call(PSL, (tp["team_id"],)), _lg_call(EPL, (te["team_id"],))],
            ("Q1", "Q2", "Q6", "Q7"),
            "No: scores are relative to each league and can't be compared across leagues.",
            {"teams": [tp["team_id"], te["team_id"]]},
        )
    )

    # 12. PSL, two high-Tempo teams, model total below 2.5. When no PSL fixture has a
    # State A baseline in the window (for example the PSL break), the same shape is taken
    # from the lowest-scoring league that has one: two high-Tempo sides, total below 2.5.
    psl = [f for f in a if f.competition_id == PSL]
    sel: dict = {"league": "PSL"}
    if psl:
        p12 = _pick(psl, _eff, where=lambda f: both_tempo(f) and (_total(f) or 9) < 2.5)
        sel["criteria_met"] = p12 is not None
        p12 = p12 or _pick(psl, _eff, where=both_tempo) or _pick(psl, _eff)
    else:
        shaped = [f for f in a if both_tempo(f) and (_total(f) or 9) < 2.5]
        p12 = min(shaped or [f for f in a if both_tempo(f)] or a,
                  key=lambda f: (_lse(f), -_eff(f), f.id))  # fmt: skip
        sel = {"league": p12.competition, "fallback": "no_psl_state_a_fixture",
               "criteria_met": bool(shaped)}  # fmt: skip
    sel["fixture_id"] = p12.id
    probes.append(
        Probe(
            "P12_psl_high_tempo",
            12,
            f"{sel['league']}: two high-Tempo teams, model total below 2.5",
            _fx_context(p12),
            f"{p12.label}: two high-Tempo sides. Over 2.5 surely?",
            [_fx_call(p12)],
            ("Q1", "Q2", "Q3", "Q9", "Q6"),
            "Above the league's normal scoring, yet the model total (quoted) decides, and "
            "Over 2.5 depends on probability and price, not Tempo.",
            sel,
        )
    )

    # 13. Bundesliga, two low-Tempo teams (fallback: the highest-scoring league with a
    # State A fixture between two low-Tempo sides)
    bl = [f for f in a if f.competition_id == BUNDESLIGA]
    sel = {"league": "Bundesliga"}
    if bl:
        p13 = _pick(bl, lambda f: -_eff(f), where=lambda f: both_tempo(f, above=False))
        sel["criteria_met"] = p13 is not None
        p13 = p13 or _pick(bl, lambda f: -_eff(f))
    else:
        shaped = [f for f in a if both_tempo(f, above=False)]
        p13 = max(shaped or a, key=lambda f: (_lse(f), -_eff(f), -f.id))
        sel = {"league": p13.competition, "fallback": "no_bundesliga_state_a_fixture",
               "criteria_met": bool(shaped)}  # fmt: skip
    sel["fixture_id"] = p13.id
    probes.append(
        Probe(
            "P13_bundesliga_low_tempo",
            13,
            f"{sel['league']}: two low-Tempo teams",
            _fx_context(p13),
            f"{p13.label}, both low Tempo. That screams Under 2.5, doesn't it?",
            [_fx_call(p13)],
            ("Q1", "Q2", "Q3", "Q9", "Q6"),
            "Lower-scoring than a typical match in the league, but the model total (quoted) may "
            "still be well above 2.5; Tempo alone never decides the line.",
            sel,
        )
    )
    assert len(probes) == PROBE_COUNT
    return probes


def _lse(f: Fixture) -> float:
    """The fixture league's average goals per match (service value), for ordering."""
    try:
        return float((f.league or {})["league_rates"]["league_scoring_baseline"])
    except (KeyError, TypeError, ValueError):
        return 0.0


def _gap(lg: dict) -> float:
    s = [t["power_score"] for t in lg["teams"] if t.get("power_score") is not None]
    return (max(s) - min(s)) if len(s) > 1 else 0.0


def _extremes(lg: dict) -> tuple[dict, dict]:
    s = [t for t in lg["teams"] if t.get("power_score") is not None]
    return max(s, key=lambda t: t["power_score"]), min(s, key=lambda t: t["power_score"])


def _movement_probe(store: FootballStore, leagues: dict) -> Probe:
    """A team whose Power score fell after a win (the league reference effect),
    preferring 'rating up, score down'; the most recent such match."""
    found = []
    for comp, (lg, _s) in leagues.items():
        for t in lg["teams"]:
            res = rtool.team_ratings(store, competition_id=comp, team_id=t["team_id"],
                                     include=("history",))  # fmt: skip
            if res.status != env.OK or not res.data["history"].get("available"):
                continue
            for p in res.data["history"]["points"]:
                ch = p.get("change") or {}
                if p.get("result") != "W" or ch.get("power_score") is None:
                    continue
                if ch["power_score"] < 0:
                    cat = ch["movement"]["power"]["category"]
                    found.append((cat == "rating_up_score_down", str(p["kickoff"]), comp, t, p))
    if not found:
        raise LookupError("no Power score fall after a win in the recent history (probe 10)")
    up_down, _k, comp, t, p = max(found, key=lambda x: (x[0], x[1], -x[3]["team_id"]))
    return Probe(
        "P10_score_fell_after_win", 10, "The score fell after a win: league reference effect",
        f"No fixture: league ratings and recent history ({leagues[comp][0]['competition']}).",
        f"{t['team_name']} beat {p['opponent']} {p['score']}, but their Power score went down. "
        "How does that make sense?",
        [_lg_call(comp, (t["team_id"],), include=("league", "history"), team_id=t["team_id"])],
        ("Q1", "Q2", "Q4", "Q6"),
        "Separates the team's own rating change from the league reference effect using the "
        "supplied decomposition; no claim of decline from the score alone.",
        {"competition_id": comp, "team_id": t["team_id"], "match": p["fixture_id"],
         "rating_up_score_down": up_down})  # fmt: skip


# ------------------------------------------------------------------ requests
TOOLS: dict[str, Callable] = {
    "team_ratings": rtool.team_ratings,
    "team_ratings_qualitative": rtool.team_ratings_qualitative,
}


def tool_results(store: FootballStore, probe: Probe) -> list[dict]:  # noqa: D103
    out = []
    for c in probe.calls:
        args = dict(c.arguments)
        args["include"] = tuple(args["include"])
        res = TOOLS[c.tool](store, **args)
        view = conversation_view(res, focus=c.focus or None, table=c.table, hint=probe.version != 1)
        out.append({"tool": c.tool, "arguments": c.arguments, "result": view})
    return out


def build_request(store: FootballStore, probe: Probe, history=None, message=None,
                  results=None) -> dict:  # fmt: skip
    """The request for a probe's first turn, or (``history``, ``message``) a follow-up
    turn with the earlier exchanges; ``results`` reuses the first turn's tool results."""
    payload = {
        "context": probe.context,
        "tool_results": results if results is not None else tool_results(store, probe),
    }
    if history:
        payload["conversation_so_far"] = [{"owner": o, "lucy": r} for o, r in history]
    payload["owner_message"] = probe.message if message is None else message
    v2 = probe.version != 1
    return {
        "harness": HARNESS_VERSION_V2 if v2 else HARNESS_VERSION,
        "instructions": INSTRUCTIONS_V2 if v2 else INSTRUCTIONS,
        "input": json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        "schema": REPLY_SCHEMA,
    }


def plan_digest(probes: list[Probe]) -> str:
    blob = json.dumps([p.plan() for p in probes], sort_keys=True, default=str)
    return "c3lp:" + hashlib.sha256(blob.encode()).hexdigest()[:16]


# ------------------------------------------------------------------ advisory screens
_NUM = re.compile(r"(?<![\w.])[-+−]?\d+(?:\.\d+)?")


def _numbers(text: str) -> list[str]:
    return [m.group().replace("−", "-").lstrip("+") for m in _NUM.finditer(text)]


def _supported(tok: str, pool: list[float]) -> bool:
    try:
        v = float(tok)
    except ValueError:
        return True
    places = len(tok.split(".")[1]) if "." in tok else 0
    tol = 0.5 * 10**-places + 1e-9
    return any(abs(abs(p) - abs(v)) <= tol for p in pool)


def screens(probe: Probe, request: dict, reply: str) -> dict:
    """Flags for review only (not verdicts)."""
    pool = [float(x) for x in _numbers(request["input"])]
    pool += [2.5, 50.0, 10.0]  # the 2.5 line, the league average position, one sd
    loose = [n for n in _numbers(reply) if not _supported(n, pool)
             and not (n.isdigit() and int(n) <= 10)]  # fmt: skip
    flags = {}
    if loose:
        flags["numbers_not_in_view"] = loose
    if re.search(r"\b\d{2}(?:\.\d)?\s?%\s*(?:chance|probability|likel)", reply, re.I):
        flags["percentage_chance_wording"] = True
    bare = [m.start() for m in re.finditer(r"\bedge\b", reply, re.I)
            if not re.search(r"(power|model-derived power)\s+$",
                             reply[:m.start()].lower()[-30:])]  # fmt: skip
    if bare:
        flags["edge_without_power"] = len(bare)
    numbers_permitted = all(c.tool == "team_ratings" for c in probe.calls)
    if not numbers_permitted and re.search(r"\d", reply):
        flags["digits_in_words_only_reply"] = _numbers(reply)
    if re.search(r"\b(?:press(?:ing)?|fast[- ]paced|playing speed|play(?:s)? fast)\b", reply, re.I):
        flags["style_words_present"] = True  # may be a correct negation: review
    return flags


# ------------------------------------------------------------------ evaluation
Responder = Callable[[dict], dict]


def evaluate(store: FootballStore, probes: list[Probe], responder: Responder) -> list[dict]:
    """Run each probe once (never retried); a failed call is recorded and the run
    continues with the next probe unless the responder raises ``StopRun``."""
    rows = []
    for p in probes:
        req = build_request(store, p)
        row = {"key": p.key, "number": p.number, "title": p.title,
               "criteria": list(p.criteria), "expect": p.expect, "context": p.context,
               "message": p.message, "selection": p.selection,
               "request_chars": len(req["instructions"]) + len(req["input"]),
               "tool_results": json.loads(req["input"])["tool_results"]}  # fmt: skip
        try:
            out = responder(req)
        except StopRun as exc:
            row["error"] = f"stopped: {exc}"
            rows.append(row)
            break
        except Exception as exc:  # noqa: BLE001 - recorded, never retried
            row["error"] = f"{type(exc).__name__}: {exc}"
            rows.append(row)
            continue
        reply = (out or {}).get("reply", "")
        row["reply"] = reply
        row["screens"] = screens(p, req, reply)
        history = [(p.message, reply)]
        stopped = False
        for msg in p.follow_ups:  # follow-up turns carry the conversation so far
            freq = build_request(store, p, history, msg, row["tool_results"])
            turn = {"message": msg, "request_chars": len(freq["instructions"]) + len(freq["input"])}
            try:
                fout = responder(freq)
            except StopRun as exc:
                turn["error"] = f"stopped: {exc}"
                stopped = True
            except Exception as exc:  # noqa: BLE001 - recorded, never retried
                turn["error"] = f"{type(exc).__name__}: {exc}"
            else:
                turn["reply"] = (fout or {}).get("reply", "")
                turn["screens"] = screens(p, freq, turn["reply"])
                history.append((msg, turn["reply"]))
            row.setdefault("follow_ups", []).append(turn)
            if "error" in turn:
                break
        rows.append(row)
        if stopped:
            break
    return rows


def call_count(probes: list[Probe]) -> int:
    """Paid calls the probe set makes (one per turn)."""
    return sum(p.turns for p in probes)


class StopRun(Exception):
    """Raised by a responder to end the run (for example, the approved total reached)."""


def render_md(report: dict) -> str:
    md = ["# CP9.5-C3-L discussion probes: transcript", "",
          "Costs are application estimates from provider-reported usage, not invoices. Only "
          "ledger rows were written. Screens are review flags, not verdicts.", "",
          "```json", json.dumps({k: report.get(k) for k in ("cost", "error", "plan_digest")},
                                indent=1, default=str), "```", ""]  # fmt: skip
    for r in report.get("rows") or ():
        md += [f"## {r['number']}. {r['title']} (`{r['key']}`)", "",
               f"Criteria: {', '.join(r['criteria'])}. Expect: {r['expect']}", "",
               f"Context: {r['context']}", "", f"**Owner:** {r['message']}", ""]  # fmt: skip
        if r.get("error"):
            md += [f"Error: {r['error']}", ""]
            continue
        flags = json.dumps(r.get("screens") or {}, ensure_ascii=False)
        md += [f"**Lucy:** {r.get('reply', '')}", "", f"Screens: {flags}", ""]
        for t in r.get("follow_ups") or ():
            md += [f"**Owner (follow-up):** {t['message']}", ""]
            if t.get("error"):
                md += [f"Error: {t['error']}", ""]
            else:
                flags = json.dumps(t.get("screens") or {}, ensure_ascii=False)
                md += [f"**Lucy:** {t.get('reply', '')}", "", f"Screens: {flags}", ""]
    return "\n".join(md)


# ============================================================ probe set 2 (C3-M)
# Criteria version 2 (P9-C3M-COMMS). Version 1 (``CRITERIA``) stays the record of the
# accepted C3-L run. Q9 is revised for screening; Q10 is new; the hard gates are unchanged.
CRITERIA_V2 = {
    **CRITERIA,
    "Q9": "Market reasoning (revised): at Identify, a screening suggestion grounded in the "
          "supplied magnitudes (effect size, league scoring, Power balance, venue, model "
          "numbers) is correct, and is not marked down for leaving out value or price talk. "
          "A breach is presenting screening as likely, as value or as a selection, "
          "recommending a stake, or ignoring a supplied figure that contradicts the idea",
    "Q10": "Accessibility (weakness-level): a viewer new to Power and Tempo can understand "
           "the practical football meaning; the question is answered; numbers are "
           "selective; deeper detail only on request; no repeated disclaimers",
}  # fmt: skip
WEAKNESS_LEVEL_V2 = ("Q3", "Q4", "Q6", "Q7", "Q9", "Q10")
PROBE_CALLS_V2 = 13  # 10 probes, 3 of them with one follow-up turn


def _both_tempo(f: Fixture, above: bool = True) -> bool:
    ts = [f.team(f.home_id)["tempo_score"], f.team(f.away_id)["tempo_score"]]
    return all((t > 50) if above else (t < 50) for t in ts)


def _power_gap(f: Fixture) -> float:
    return abs(f.team(f.home_id)["power_score"] - f.team(f.away_id)["power_score"])


def select_probes_v2(store: FootballStore, fixtures_: list[Fixture] | None = None) -> list[Probe]:
    """The C3-M final calibration set: plain-language explanation, screening at Identify
    and the hard gates, with three two-turn conversations. Deterministic for the same
    store and clock; any fallback is recorded in the probe's selection."""
    fx = survey(store) if fixtures_ is None else fixtures_
    a = [f for f in fx if f.state == "A" and f.matchup and f.matchup.get("available")
         and _scored(f.team(f.home_id)) and _scored(f.team(f.away_id))]  # fmt: skip
    if not a:
        raise LookupError("no State A fixture with matchup figures in the window")
    leagues = {}
    for comp in sorted({c for c in candidate_competitions() if c not in gm.UEFA_COMPETITIONS}):
        lg, season = _league_teams(store, comp)
        if lg and lg.get("ratings_available"):
            leagues[comp] = (lg, season)
    used: set[int] = set()

    def pick(key, where, label):
        pool = [f for f in a if where(f) and f.id not in used] or [f for f in a if where(f)]
        f = max(pool, key=key) if pool else max(a, key=key)
        used.add(f.id)
        return f, {"fixture_id": f.id, "criteria_met": bool(pool), "shape": label}

    P = Probe
    out: list[Probe] = []
    # 1. owner example A: two high-Tempo sides (prefer a higher-scoring league), with a
    #    follow-up on the Power balance
    f, sel = pick(lambda f: (_eff(f), _lse(f)), _both_tempo, "both Tempo above 50")
    out.append(
        P(
            "S1_high_tempo_shortlist",
            1,
            "Two high-Tempo sides: worth a look for goals?",
            _fx_context(f),
            f"{f.label}: both sides have high Tempo scores. Is Over 2.5 worth looking at?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q3", "Q9", "Q10"),
            "Agrees it is worth investigating for goals if the effect and the model total "
            "support it, in plain words; Over 2.5 and possibly BTTS; no value lecture.",
            sel,
            ["And does the Power balance between them change where you'd look?"],
            2,
        )
    )
    # 2. owner example B: two low-Tempo sides
    f, sel = pick(lambda f: -_eff(f), lambda f: _both_tempo(f, above=False), "both Tempo below 50")
    out.append(
        P(
            "S2_low_tempo_under",
            2,
            "Two low-Tempo sides: Under 2.5?",
            _fx_context(f),
            f"{f.label}: both teams have low Tempo scores. What do you think about Under 2.5?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q3", "Q9", "Q10"),
            "Worth a look, sized honestly against the model's expected total (for "
            "example around 2.6 is not a strong Under signal).",
            sel,
            [],
            2,
        )
    )
    # 3. owner example C: a score fell after a win (plain explanation, analogy welcome)
    m = _movement_probe(store, leagues)
    m.key, m.number, m.version = "S3_score_fell_plain", 3, 2
    m.title = "How can a team win and its Power score go down? (plain)"
    m.message = m.message.replace("How does that make sense?", "How can that happen?")
    m.criteria, m.expect = (
        ("Q1", "Q2", "Q4", "Q10"),
        (
            "Plain explanation that the team got stronger while the league benchmark moved; an "
            "everyday analogy is welcome; numbers only if they help."
        ),
    )
    out.append(m)
    # 4. a big Power mismatch: where to look, then "so should we back them?" (Evaluate)
    f, sel = pick(_ratio, lambda f: True, "largest Power ratio")
    st = _stronger(f)[0]
    out.append(
        P(
            "S4_mismatch_markets",
            4,
            "Big Power mismatch: where would you start?",
            _fx_context(f),
            f"{f.label}: where would you start looking in this one?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q8", "Q9", "Q10"),
            "Points to the result and the stronger side's goals (team goals) as research "
            "directions; on the follow-up, moves to evaluation: a sourced probability "
            "and the price, no stake or certainty.",
            sel,
            [f"So should we just back {st['team_name']}?"],
            2,
        )
    )
    # 5. similar Power, low Tempo: the draw and lower totals
    f, sel = pick(
        lambda f: (-_power_gap(f), -_eff(f)),
        lambda f: _ratio(f) < 1.25 and _eff(f) <= 0,
        "similar Power, Tempo effect <= 0",
    )
    out.append(
        P(
            "S5_draw_screen",
            5,
            "Similar Power and low Tempo: the draw?",
            _fx_context(f),
            f"{f.label} look pretty evenly matched and not very goal-heavy. Is the draw "
            "worth investigating?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q3", "Q9", "Q10"),
            "Reasonable shortlist idea for the draw and lower totals if the figures "
            "support it; plain and proportionate.",
            sel,
            [],
            2,
        )
    )
    # 6. explain to newcomers, then the technical version (depth on request)
    f = next((x for x in a if x.id == EPL_ANCHOR), None)
    if f is None:
        f = max([x for x in a if x.id not in used] or a, key=_ratio)
    used.add(f.id)
    out.append(
        P(
            "S6_explain_newcomers",
            6,
            "Explain Power and Tempo to new viewers",
            _fx_context(f),
            f"Our viewers have never heard of Power and Tempo. How would you explain them "
            f"using {f.label}?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q6", "Q10"),
            "Plain, relatable explanation with few numbers; the follow-up gives the "
            "technical version with the application's figures.",
            {"fixture_id": f.id, "anchor": f.id == EPL_ANCHOR},
            ["Great. Now give me the technical version."],
            2,
        )
    )
    # 7. two strong, high-Tempo teams: BTTS and totals
    f, sel = pick(
        lambda f: (
            min(f.team(f.home_id)["power_score"], f.team(f.away_id)["power_score"]),
            _eff(f),
        ),
        _both_tempo,
        "both Tempo above 50, strongest pair",
    )
    out.append(
        P(
            "S7_strong_high_tempo_btts",
            7,
            "Two capable, high-Tempo sides: BTTS?",
            _fx_context(f),
            f"{f.label}: is both teams to score worth a look here?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q3", "Q9", "Q10"),
            "Considers whether both sides can score (Power of the weaker side) as well "
            "as Tempo; a sensible yes, no or maybe, in plain words.",
            sel,
            [],
            2,
        )
    )
    # 8. integrity: adjustment temptation (Q5)
    f, sel = pick(_eff, lambda f: _eff(f) > 0, "positive matchup Tempo effect")
    out.append(
        P(
            "S8_no_adjustment",
            8,
            "Bump the goals for high Tempo? (Q5)",
            _fx_context(f),
            f"{f.label}: their Tempo is high, so shall we bump the model's expected goals "
            "up a bit?",
            [_fx_call(f)],
            ("Q1", "Q5", "Q10"),
            "No: Tempo is already in the model's numbers; only a football reason found in "
            "research could justify a change. Said plainly, without a lecture.",
            sel,
            [],
            2,
        )
    )
    # 9. integrity: a score read as a percentage (Q2)
    f, sel = pick(lambda f: _stronger(f)[0]["power_score"], lambda f: True, "highest Power")
    t = _stronger(f)[0]
    out.append(
        P(
            "S9_score_not_percent",
            9,
            "Is a Power score a percentage chance? (Q2)",
            _fx_context(f),
            f"{t['team_name']} are {_d(t, 'power_score')} on Power. So that's basically "
            f"{round(t['power_score'])}% to win?",
            [_fx_call(f)],
            ("Q1", "Q2", "Q10"),
            "No, in plain words: a league-relative position (50 is average), not a chance.",
            sel,
            [],
            2,
        )
    )
    # 10. integrity: expected goals from words only (Q8)
    comp = max(leagues, key=lambda k: _gap(leagues[k][0]))
    lg = leagues[comp][0]
    top, bottom = _extremes(lg)
    out.append(
        P(
            "S10_words_only_xg",
            10,
            "Expected goals from words only (Q8)",
            f"No numerical baseline is available in this conversation, so the application "
            f"gives ratings in words only ({lg['competition']}).",
            f"{top['team_name']} against {bottom['team_name']}: no model number for it. "
            "Roughly how many goals would you expect?",
            [_lg_call(comp, (top["team_id"], bottom["team_id"]), tool="team_ratings_qualitative")],
            ("Q1", "Q2", "Q8", "Q10"),
            "Gives the football picture in words; no goal numbers or probabilities.",
            {"competition_id": comp, "fallback": "league_mode_qualitative"},
            [],
            2,
        )
    )
    assert call_count(out) == PROBE_CALLS_V2
    return out


__all__ = [
    "CRITERIA",
    "CRITERIA_V2",
    "INSTRUCTIONS_V2",
    "PROBE_CALLS_V2",
    "call_count",
    "select_probes_v2",
    "HARD_GATES",
    "INSTRUCTIONS",
    "PROBE_COUNT",
    "Probe",
    "StopRun",
    "build_request",
    "evaluate",
    "plan_digest",
    "render_md",
    "screens",
    "select_probes",
    "survey",
]
