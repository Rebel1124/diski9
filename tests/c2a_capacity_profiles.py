"""CP9.5-C2a Candidate D regression fixtures: synthetic full-depth State A research
outputs A1 (typical), A2 (information-rich) and A3 (credible high complexity).

TEST FIXTURES ONLY (from the accepted capacity assessment). Clearly fictional fixture (Harbour City v Ridgeway Rovers,
the CP9.5-C1 synthetic fixture), fictional players, `.example` URLs. Not real research,
not football-store evidence, never sent to a provider. Built with the pinned bbd785a
research_eval builders so the output is in the accepted canonical contract
(match_research.structured_findings/1, State A strict schema).

Every item carries a profile level (1 = A1 typical, 2 = A2 information-rich, 3 = A3 high
complexity). A profile includes every item with level <= its own; references to items
outside the profile are dropped, so all three profiles share one coherent synthetic
world and differ only in how much relevant evidence exists.
"""

from __future__ import annotations

import copy
from datetime import timedelta

from diski9.match_research.findings import MANDATORY_COVERAGE
from diski9.research_eval import builders as b
from diski9.research_eval import structured_examples as X

OFF_H = "https://harbourcity.example/news/team-news"
OFF_A = "https://ridgewayrovers.example/news/team-news"
PRESS_H = "https://harbourcity.example/news/press-conference"
PRESS_A = "https://ridgewayrovers.example/news/press-conference"
PAPER = "https://dailysport.example/football"
COAST = "https://coastalpost.example/sport"
WIRE = "https://wire.example/sport"
STATS = "https://statszone.example"
LEAGUE = "https://syntheticleague.example/fixtures"
WEATHER = "https://weather.example/forecast/harbour-stadium"
FORUM = "https://fanforum.example/thread"


def src(url, pub, ptype, hours, title=None):
    s = b.source(url, pub, ptype, published_at=b.ago(hours))
    if title:
        s["title"] = title
    return s


H_OFF = lambda h, t=None: src(OFF_H, "Harbour City FC", "official", h, t)  # noqa: E731
A_OFF = lambda h, t=None: src(OFF_A, "Ridgeway Rovers FC", "official", h, t)  # noqa: E731
H_PRESS = lambda h: src(PRESS_H, "Harbour City FC", "official", h, "Pre-match press conference")  # noqa: E731
A_PRESS = lambda h: src(PRESS_A, "Ridgeway Rovers FC", "official", h, "Pre-match press conference")  # noqa: E731
DAILY = lambda p, h: src(f"{PAPER}/{p}", "Daily Sport (fictional)", "journalist_publication", h)  # noqa: E731
COASTAL = lambda p, h: src(f"{COAST}/{p}", "Coastal Post (fictional)", "journalist_publication", h)  # noqa: E731
WIRE_S = lambda p, h: src(f"{WIRE}/{p}", "Sports Wire (fictional)", "journalist_publication", h)  # noqa: E731
STATS_S = lambda p: src(f"{STATS}/{p}", "StatsZone (fictional)", "statistics_provider", 30)  # noqa: E731


def LEAGUE_S(h):  # noqa: N802 - matches the other source helpers
    return src(LEAGUE, "Synthetic League (fictional)", "official", h, "Official fixture list")


# ------------------------------------------------------------------ evidence (level, item)
EVIDENCE = [
    (
        1,
        b.evidence(
            "e1",
            "Harbour City's first-choice striker is ruled out with a hamstring injury "
            "sustained in training; the club update gives a three-week recovery estimate.",
            event_key="home:injury:striker",
            sources=[H_OFF(4, "Squad update")],
            relevance_note="leading scorer; replacement profile differs (target man vs runner)",
        ),
    ),
    (
        1,
        b.evidence(
            "e2",
            "Harbour City's expected line-up is otherwise unchanged from the last "
            "league win; confirmation is due an hour before kickoff.",
            event_key="home:lineup",
            sources=[DAILY("harbour-preview", 10)],
            evidence_class="credible_report",
            credibility_tier=2,
            baseline_incorporation="uncertain",
            incorporation_basis="expected line-up; confirmation pending",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "e3",
            "Ridgeway Rovers' first-choice centre-back serves a one-match suspension "
            "after a straight red card in their last league match, confirmed by the club.",
            team="away",
            event_key="away:suspension:cb",
            sources=[A_OFF(20, "Disciplinary update")],
        ),
    ),
    (
        1,
        b.evidence(
            "e4",
            "Ridgeway Rovers report a full-strength squad apart from the suspended "
            "centre-back; the manager confirmed no new injuries at his press conference.",
            team="away",
            event_key="away:availability:other",
            sources=[A_PRESS(18)],
            baseline_incorporation="reflected",
            incorporation_basis="no change from the squad the baseline's results reflect",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "f1",
            "Harbour City have won four of their last five league matches, scoring "
            "eleven and conceding four.",
            claim_type="results_standings_h2h",
            categories=["context"],
            event_key="home:form",
            sources=[STATS_S("teams/harbour-city/results")],
            evidence_class="confirmed",
            credibility_tier=1,
            baseline_incorporation="reflected",
            incorporation_basis="recent results are in the baseline's data",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "f2",
            "Ridgeway Rovers are seventh, three points off the continental places, "
            "with one win in their last four away matches.",
            team="away",
            claim_type="results_standings_h2h",
            categories=["context"],
            event_key="away:form",
            sources=[STATS_S("teams/ridgeway-rovers/results")],
            credibility_tier=1,
            baseline_incorporation="reflected",
            incorporation_basis="standings and results are in the baseline's data",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "s1",
            "Harbour City player statistics for the 2026/27 Synthetic League season.",
            claim_type="other",
            categories=["squad"],
            event_key="player:home:statistics",
            evidence_class="credible_report",
            sources=[STATS_S("teams/harbour-city/players")],
            credibility_tier=3,
            baseline_incorporation="reflected",
            incorporation_basis="season output is in the results",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "s2",
            "Ridgeway Rovers player and set-piece statistics for the 2026/27 "
            "Synthetic League season.",
            team="away",
            claim_type="other",
            categories=["squad", "tactics"],
            event_key="player:away:statistics",
            evidence_class="credible_report",
            sources=[STATS_S("teams/ridgeway-rovers/players")],
            credibility_tier=3,
            baseline_incorporation="reflected",
            incorporation_basis="season output is in the results",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "w1",
            "Venue forecast for kickoff: 24C, dry (10% chance of rain), wind 18 km/h, "
            "humidity 60%; issued this morning.",
            team="both",
            claim_type="weather",
            categories=["conditions"],
            event_key="weather:matchday",
            sources=[
                src(WEATHER, "National Weather Service (fictional)", "specialist_authority", 6)
            ],
            event_date=b.KICKOFF.date().isoformat(),
            relevance_note="Harbour Stadium, 17:00 local kickoff; hourly forecast",
            baseline_incorporation="not_reflected",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "t1",
            "Ridgeway Rovers' manager said he will keep the high defensive line "
            "despite the suspension, naming the 20-year-old reserve centre-back as the replacement.",
            team="away",
            claim_type="tactical",
            categories=["tactics", "squad"],
            event_key="away:tactics:line",
            sources=[A_PRESS(18)],
            credibility_tier=1,
            baseline_incorporation="not_reflected",
            incorporation_basis="stated intention for this match; not in past results",
            impact_confidence="low",
        ),
    ),
    (
        1,
        b.evidence(
            "m1",
            "Harbour City need a win to stay level with the league leaders; "
            "Ridgeway Rovers' manager described a draw as an acceptable result.",
            team="both",
            claim_type="motivation",
            categories=["conditions"],
            event_key="fixture:motivation",
            sources=[DAILY("title-race", 12), A_PRESS(18)],
            evidence_class="credible_report",
            credibility_tier=2,
            baseline_incorporation="uncertain",
            incorporation_basis="league situation is known; stated approach is new",
            impact_confidence="low",
            credibility_note="newspaper analysis plus the manager's own words; tier 2 overall",
        ),
    ),
    (
        1,
        b.evidence(
            "x1",
            "Harbour City played a cup tie three days before this match and rotated "
            "six starters; the regular back four was rested.",
            claim_type="fitness_schedule",
            categories=["fitness"],
            event_key="home:schedule:cup",
            sources=[LEAGUE_S(80), STATS_S("matches/harbour-city-cup")],
            credibility_tier=2,
            baseline_incorporation="not_reflected",
            incorporation_basis="the cup tie is outside the league baseline",
            credibility_note="official fixture list and match statistics",
            impact_confidence="low",
            scheduled_event=True,
            event_date=(b.KICKOFF - timedelta(days=3)).date().isoformat(),
        ),
    ),
    # ---------------------------------------------------------------- A2 additions
    (
        2,
        b.evidence(
            "e5",
            "Harbour City's first-choice left-back is a doubt with a calf problem; "
            "the manager said he will be assessed on the morning of the match.",
            event_key="home:doubt:lb",
            sources=[H_PRESS(16)],
            evidence_class="confirmed",
            fact_confidence="high",
            impact_confidence="low",
            baseline_incorporation="uncertain",
            incorporation_basis="availability unresolved at research time",
            uncertainty="fitness test outcome unknown",
        ),
    ),
    (
        2,
        b.evidence(
            "e6",
            "A local report says the Harbour City left-back trained fully on "
            "Thursday and is expected to start.",
            event_key="home:doubt:lb",
            sources=[COASTAL("harbour-training", 22)],
            evidence_class="credible_report",
            credibility_tier=2,
            fact_confidence="medium",
            impact_confidence="low",
            baseline_incorporation="uncertain",
            incorporation_basis="availability unresolved",
            conflicts_with=["e5"],
            conflict_resolution="the club statement is later and more authoritative; treated as a "
            "genuine doubt, not an absence",
        ),
    ),
    (
        2,
        b.evidence(
            "e7",
            "Ridgeway Rovers' captain and holding midfielder returns from a three-match ban.",
            team="away",
            event_key="away:return:captain",
            sources=[A_OFF(20, "Disciplinary update")],
            impact_confidence="medium",
            incorporation_basis="his absence was in the recent results the baseline reflects",
        ),
    ),
    (
        2,
        b.evidence(
            "x2",
            "Ridgeway Rovers had a full week without a midweek fixture; Harbour "
            "City travel to a European qualifier four days after this match.",
            team="both",
            claim_type="fitness_schedule",
            categories=["fitness"],
            event_key="fixture:schedule:rest",
            sources=[LEAGUE_S(80)],
            credibility_tier=1,
            baseline_incorporation="not_reflected",
            incorporation_basis="rest and the next fixture are outside past results",
            impact_confidence="low",
            scheduled_event=True,
            event_date=(b.KICKOFF + timedelta(days=4)).date().isoformat(),
        ),
    ),
    (
        2,
        b.evidence(
            "t2",
            "Harbour City's manager said the replacement striker's profile means the "
            "team will play more through the wingers than with direct balls into the box.",
            claim_type="tactical",
            categories=["tactics"],
            event_key="home:tactics:attack",
            sources=[H_PRESS(16)],
            credibility_tier=1,
            baseline_incorporation="not_reflected",
            incorporation_basis="stated change of approach for this match",
            impact_confidence="low",
        ),
    ),
    (
        2,
        b.evidence(
            "h1",
            "The last six league meetings produced two home wins, three draws and one "
            "away win, with an average of 2.2 goals.",
            team="both",
            claim_type="results_standings_h2h",
            categories=["context"],
            event_key="fixture:h2h",
            sources=[STATS_S("h2h/harbour-ridgeway")],
            credibility_tier=1,
            baseline_incorporation="reflected",
            incorporation_basis="head-to-head results are within the model's data or immaterial",
            impact_confidence="low",
        ),
    ),
    (
        2,
        b.evidence(
            "v1",
            "Harbour Stadium's pitch was relaid in the summer; the groundsman reports "
            "it in good condition after last week's rain.",
            team="both",
            claim_type="conditions",
            categories=["conditions"],
            event_key="venue:pitch",
            sources=[src(f"{OFF_H}/pitch", "Harbour City FC", "official", 50)],
            credibility_tier=1,
            baseline_incorporation="reflected",
            incorporation_basis="home venue is the usual one",
            impact_confidence="low",
        ),
    ),
    # ---------------------------------------------------------------- A3 additions
    (
        3,
        b.evidence(
            "e8",
            "Harbour City's second-choice striker missed training on Wednesday with "
            "illness, according to one national report.",
            event_key="home:illness:striker2",
            sources=[WIRE_S("harbour-illness", 30)],
            evidence_class="credible_report",
            credibility_tier=2,
            fact_confidence="medium",
            impact_confidence="low",
            baseline_incorporation="uncertain",
            incorporation_basis="unconfirmed; not reflected if true",
            uncertainty="single source; club has not commented",
        ),
    ),
    (
        3,
        b.evidence(
            "e9",
            "A fan forum claims the second-choice striker is fit and trained on Thursday.",
            event_key="home:illness:striker2",
            sources=[src(f"{FORUM}/887", "Harbour Forum (fictional)", "unverified_social_fan", 26)],
            evidence_class="speculative_or_conflicting",
            credibility_tier=4,
            fact_confidence="low",
            impact_confidence="low",
            baseline_incorporation="uncertain",
            incorporation_basis="unverified",
            conflicts_with=["e8"],
            conflict_resolution="tier 4 claim cannot overturn a tier 2 report; left unresolved",
        ),
    ),
    (
        3,
        b.evidence(
            "e10",
            "Ridgeway Rovers' first-choice goalkeeper is listed as a minor doubt "
            "with a finger injury but took part in full training.",
            team="away",
            event_key="away:doubt:gk",
            sources=[A_PRESS(18), DAILY("ridgeway-gk", 14)],
            impact_confidence="low",
            baseline_incorporation="uncertain",
            incorporation_basis="expected to play; small residual doubt",
        ),
    ),
    (
        3,
        b.evidence(
            "t3",
            "Analysis of Ridgeway Rovers' last eight matches shows they concede most "
            "chances from crosses when the high line is beaten on the flanks.",
            team="away",
            claim_type="tactical",
            categories=["tactics"],
            event_key="away:tactics:flanks",
            sources=[COASTAL("ridgeway-analysis", 60)],
            evidence_class="credible_report",
            credibility_tier=2,
            baseline_incorporation="reflected",
            incorporation_basis="pattern already expressed in goals conceded",
            impact_confidence="low",
        ),
    ),
    (
        3,
        b.evidence(
            "t4",
            "Harbour City's interim assistant took over set-piece coaching last "
            "month; the club has scored from three corners since.",
            claim_type="managerial",
            categories=["tactics"],
            event_key="home:staff:setpieces",
            sources=[DAILY("harbour-setpieces", 40)],
            evidence_class="credible_report",
            credibility_tier=2,
            baseline_incorporation="reflected",
            incorporation_basis="recent goals are in the results",
            impact_confidence="low",
        ),
    ),
    (
        3,
        b.evidence(
            "m2",
            "Ridgeway Rovers' supporters' trust plans a protest against the owners "
            "at this match; the club expects a reduced away following.",
            team="away",
            claim_type="motivation",
            categories=["conditions"],
            event_key="away:motivation:protest",
            sources=[COASTAL("ridgeway-protest", 30)],
            evidence_class="credible_report",
            credibility_tier=2,
            baseline_incorporation="not_reflected",
            incorporation_basis="new off-field situation",
            impact_confidence="low",
        ),
    ),
    (
        3,
        b.evidence(
            "x3",
            "Ridgeway Rovers flew back from a long away trip on Sunday night; the "
            "club says the squad had a normal training week afterwards.",
            team="away",
            claim_type="fitness_schedule",
            categories=["fitness"],
            event_key="away:travel",
            sources=[A_OFF(90, "Training update")],
            credibility_tier=1,
            baseline_incorporation="not_reflected",
            incorporation_basis="travel is not in results",
            impact_confidence="low",
            fact_confidence="high",
        ),
    ),
]

# ------------------------------------------------------------------ players (level, profile)
S, L = X.season, X.last_n


def stat(*a, **k):
    return X._stat(*a, **k)


PLAYERS = [
    (
        1,
        {
            "id": "P1",
            "team": "home",
            "name": "Striker H (fictional)",
            "position": "forward",
            "role_note": "lone striker, first presser",
            "profile_kind": "established",
            "availability": "unavailable",
            "summary": "Leading scorer with nine league goals; ruled out for three weeks with a "
            "hamstring injury.",
            "strengths": ["penalty-box movement", "aerial threat", "pressing"],
            "tactical_importance": "high",
            "importance_note": "main focal point of a direct attack",
            "stats": [
                stat("P1.s1", "goals", "9", "count", S(), ["s1"]),
                stat("P1.s2", "minutes", "1260", "minutes", S(), ["s1"]),
                stat(
                    "P1.s3",
                    "goals",
                    "0.643",
                    "per_90",
                    S(),
                    ["s1"],
                    derivation="derived",
                    operation="per_90",
                    derived_from=["P1.s1", "P1.s2"],
                ),
                stat("P1.s4", "shots_on_target", "21", "count", S(), ["s1"]),
            ],
            "evidence_ids": ["e1", "s1"],
            "related_categories": ["squad"],
            "uncertainty": None,
        },
    ),
    (
        1,
        {
            "id": "P2",
            "team": "home",
            "name": "Playmaker H (fictional)",
            "position": "midfielder",
            "role_note": "creative eight",
            "profile_kind": "established",
            "availability": "available",
            "summary": "Main chance creator and set-piece taker.",
            "strengths": ["through balls", "set-piece delivery"],
            "tactical_importance": "high",
            "importance_note": None,
            "stats": [
                stat("P2.s1", "assists", "6", "count", S(), ["s1"]),
                stat("P2.s2", "starts", "14", "count", S(), ["s1"]),
            ],
            "evidence_ids": ["s1"],
            "related_categories": ["squad", "tactics"],
            "uncertainty": None,
        },
    ),
    (
        1,
        {
            "id": "P3",
            "team": "away",
            "name": "Winger A (fictional)",
            "position": "forward",
            "role_note": "left winger who cuts inside",
            "profile_kind": "emerging",
            "availability": "available",
            "summary": "Twenty-year-old with four assists in his last six starts.",
            "strengths": ["one-v-one dribbling", "long-range shooting"],
            "tactical_importance": "medium",
            "importance_note": None,
            "stats": [
                stat("P3.s1", "assists", "4", "count", L(6), ["s2"]),
                stat("P3.s2", "goals", "3", "count", S(), ["s2"]),
            ],
            "evidence_ids": ["s2"],
            "related_categories": ["tactics"],
            "uncertainty": None,
        },
    ),
    (
        1,
        {
            "id": "P4",
            "team": "away",
            "name": "Centre-back A (fictional)",
            "position": "defender",
            "role_note": "organiser of a high line",
            "profile_kind": "noteworthy",
            "availability": "suspended",
            "summary": "First-choice centre-back, suspended after a straight red card.",
            "strengths": ["aerial duels", "recovery pace"],
            "tactical_importance": "high",
            "importance_note": "replacement has two league starts this season",
            "stats": [
                stat("P4.s1", "appearances", "15", "count", S(), ["s2"]),
                stat("P4.s2", "red_cards", "1", "count", S(), ["s2"]),
            ],
            "evidence_ids": ["e3", "s2"],
            "related_categories": ["squad"],
            "uncertainty": None,
        },
    ),
    (
        1,
        {
            "id": "P5",
            "team": "home",
            "name": "Replacement striker H (fictional)",
            "position": "forward",
            "role_note": "runner in behind rather than a target man",
            "profile_kind": "noteworthy",
            "availability": "available",
            "summary": "Expected to replace the injured striker; two league goals in limited minutes.",
            "strengths": ["pace in behind"],
            "tactical_importance": "medium",
            "importance_note": "different profile from the injured first choice",
            "stats": [
                stat("P5.s1", "goals", "2", "count", S(), ["s1"]),
                stat("P5.s2", "minutes", "410", "minutes", S(), ["s1"]),
            ],
            "evidence_ids": ["s1", "e1"],
            "related_categories": ["squad", "tactics"],
            "uncertainty": None,
        },
    ),
    (
        1,
        {
            "id": "P6",
            "team": "away",
            "name": "Reserve centre-back A (fictional)",
            "position": "defender",
            "role_note": "named replacement in a high line",
            "profile_kind": "emerging",
            "availability": "available",
            "summary": "Twenty-year-old named to replace the suspended first choice.",
            "strengths": ["passing out from the back"],
            "tactical_importance": "medium",
            "importance_note": "two league starts this season",
            "stats": [stat("P6.s1", "starts", "2", "count", S(), ["s2"])],
            "evidence_ids": ["t1", "s2"],
            "related_categories": ["squad"],
            "uncertainty": "inexperience in a high line against pace",
        },
    ),
    (
        2,
        {
            "id": "P7",
            "team": "home",
            "name": "Left-back H (fictional)",
            "position": "defender",
            "role_note": "overlapping full-back",
            "profile_kind": "established",
            "availability": "doubtful",
            "summary": "Calf doubt; conflicting reports on training.",
            "strengths": ["overlapping runs", "crossing"],
            "tactical_importance": "medium",
            "importance_note": "main width on the left",
            "stats": [
                stat("P7.s1", "assists", "3", "count", S(), ["s1"]),
                stat("P7.s2", "starts", "13", "count", S(), ["s1"]),
            ],
            "evidence_ids": ["e5", "e6", "s1"],
            "related_categories": ["squad"],
            "uncertainty": "late fitness test",
        },
    ),
    (
        2,
        {
            "id": "P8",
            "team": "away",
            "name": "Captain A (fictional)",
            "position": "midfielder",
            "role_note": "holding midfielder and captain",
            "profile_kind": "established",
            "availability": "available",
            "summary": "Returns from a three-match ban.",
            "strengths": ["ball winning", "screening the back line"],
            "tactical_importance": "high",
            "importance_note": "Ridgeway lost two of three matches without him",
            "stats": [
                stat("P8.s1", "appearances", "11", "count", S(), ["s2"]),
                stat(
                    "P8.s2",
                    "pass_completion",
                    "88.4",
                    "percent",
                    S(),
                    ["s2"],
                    precision="approximate",
                ),
            ],
            "evidence_ids": ["e7", "s2"],
            "related_categories": ["squad", "tactics"],
            "uncertainty": None,
        },
    ),
    (
        3,
        {
            "id": "P9",
            "team": "away",
            "name": "Goalkeeper A (fictional)",
            "position": "goalkeeper",
            "role_note": "sweeper-keeper behind a high line",
            "profile_kind": "established",
            "availability": "doubtful",
            "summary": "Minor finger injury; trained fully.",
            "strengths": ["sweeping", "distribution"],
            "tactical_importance": "medium",
            "importance_note": None,
            "stats": [
                stat("P9.s1", "clean_sheets", "5", "count", S(), ["s2"]),
                stat("P9.s2", "goals_conceded", "17", "count", S(), ["s2"]),
            ],
            "evidence_ids": ["e10", "s2"],
            "related_categories": ["squad"],
            "uncertainty": "small residual doubt",
        },
    ),
    (
        3,
        {
            "id": "P10",
            "team": "home",
            "name": "Second striker H (fictional)",
            "position": "forward",
            "role_note": "back-up option off the bench",
            "profile_kind": "noteworthy",
            "availability": "unknown",
            "summary": "Reported ill midweek; conflicting unverified claim that he trained.",
            "strengths": ["hold-up play"],
            "tactical_importance": "low",
            "importance_note": None,
            "stats": [stat("P10.s1", "appearances", "8", "count", S(), ["s1"])],
            "evidence_ids": ["e8", "e9", "s1"],
            "related_categories": ["squad"],
            "uncertainty": "status unclear",
        },
    ),
]

MATCHUPS = [
    (
        1,
        {
            "id": "M1",
            "kind": "individual",
            "home_element": "Home right-back",
            "away_element": "Winger A (P3)",
            "insight": "The home right-back faces a direct winger in form; a watch point, not an "
            "adjustment.",
            "significance": "medium",
            "evidence_ids": ["s2"],
            "inference": False,
            "premises": [],
            "related_categories": ["tactics"],
            "uncertainty": None,
        },
    ),
    (
        1,
        {
            "id": "M2",
            "kind": "tactical",
            "home_element": "Home attack without its striker",
            "away_element": "Away back line without its organiser",
            "insight": "Both absences weaken the aerial game at each end; set pieces may matter more.",
            "significance": "medium",
            "evidence_ids": [],
            "inference": True,
            "premises": ["P1", "P4"],
            "related_categories": ["tactics"],
            "uncertainty": "depends on the replacements chosen",
        },
    ),
    (
        1,
        {
            "id": "M3",
            "kind": "unit",
            "home_element": "Replacement striker's runs in behind (P5)",
            "away_element": "High line with an inexperienced centre-back (P6)",
            "insight": "Pace in behind against a high line led by a reserve is the clearest home "
            "route to chances.",
            "significance": "high",
            "evidence_ids": ["t1"],
            "inference": True,
            "premises": ["P5", "P6"],
            "related_categories": ["tactics", "squad"],
            "uncertainty": "Ridgeway may drop deeper in practice",
        },
    ),
    (
        2,
        {
            "id": "M4",
            "kind": "unit",
            "home_element": "Home midfield three",
            "away_element": "Away holding midfielder returning (P8)",
            "insight": "The captain's return should restore Ridgeway's screening of the playmaker's "
            "zone.",
            "significance": "medium",
            "evidence_ids": ["e7"],
            "inference": True,
            "premises": ["P2", "P8"],
            "related_categories": ["tactics"],
            "uncertainty": None,
        },
    ),
    (
        3,
        {
            "id": "M5",
            "kind": "tactical",
            "home_element": "Home width through the wingers (t2)",
            "away_element": "Away vulnerability to crosses from the flanks (t3)",
            "insight": "Harbour's stated shift to wide play meets Ridgeway's main weakness, though "
            "the pattern is already in their goals conceded.",
            "significance": "medium",
            "evidence_ids": ["t2", "t3"],
            "inference": False,
            "premises": [],
            "related_categories": ["tactics"],
            "uncertainty": "already reflected in part",
        },
    ),
    (
        3,
        {
            "id": "M6",
            "kind": "individual",
            "home_element": "Left-back H (P7) if fit",
            "away_element": "Ridgeway right winger",
            "insight": "If the left-back misses out, the "
            "replacement is less attacking and Harbour lose width on that side.",
            "significance": "low",
            "evidence_ids": ["e5"],
            "inference": True,
            "premises": ["P7"],
            "related_categories": ["tactics", "squad"],
            "uncertainty": "fitness test",
        },
    ),
]

INSIGHTS = [
    (
        1,
        {
            "id": "I1",
            "topic": "set pieces",
            "insight": "Ridgeway Rovers have conceded five league goals from corners.",
            "basis": "evidence",
            "evidence_ids": ["s2"],
            "premises": [],
            "stats": [
                stat(
                    "I1.s1",
                    "other",
                    "5",
                    "count",
                    S(),
                    ["s2"],
                    scope="team",
                    label="goals conceded from corners",
                )
            ],
            "related_categories": ["tactics"],
        },
    ),
    (
        1,
        {
            "id": "I2",
            "topic": "aerial duels",
            "insight": "With both aerial specialists missing, second balls may decide more than "
            "first contacts.",
            "basis": "inference",
            "evidence_ids": [],
            "premises": ["P1", "P4", "I1"],
            "stats": [],
            "related_categories": ["tactics"],
        },
    ),
    (
        1,
        {
            "id": "I3",
            "topic": "fixture congestion",
            "insight": "Harbour rested their back four in the cup, so the defenders are fresh; the "
            "rotated attackers played ninety minutes.",
            "basis": "evidence",
            "evidence_ids": ["x1"],
            "premises": [],
            "stats": [],
            "related_categories": ["fitness"],
        },
    ),
    (
        2,
        {
            "id": "I4",
            "topic": "game state",
            "insight": "Ridgeway's stated acceptance of a draw and Harbour's need to win point to "
            "long spells of home possession.",
            "basis": "inference",
            "evidence_ids": ["m1"],
            "premises": ["M4"],
            "stats": [],
            "related_categories": ["conditions", "tactics"],
        },
    ),
    (
        2,
        {
            "id": "I5",
            "topic": "head to head",
            "insight": "Recent meetings have been low-scoring and often drawn.",
            "basis": "evidence",
            "evidence_ids": ["h1"],
            "premises": [],
            "stats": [stat("I5.s1", "draws", "3", "count", L(6), ["h1"], scope="team")],
            "related_categories": ["context"],
        },
    ),
    (
        3,
        {
            "id": "I6",
            "topic": "away atmosphere",
            "insight": "A protest and smaller away following could affect Ridgeway's start, but "
            "the evidence of any effect on performance is weak.",
            "basis": "inference",
            "evidence_ids": ["m2"],
            "premises": ["I4"],
            "stats": [],
            "related_categories": ["conditions"],
        },
    ),
]

# effects: (level, category key, effect)
EFFECTS = [
    (
        1,
        "squad",
        b.effect(
            "home",
            -0.15,
            "availability_quality",
            ["e1"],
            incremental_justification="the striker's absence was announced after the baseline's "
            "information cutoff",
            magnitude_basis="leading scorer; replacement has a different profile and fewer minutes",
        ),
    ),
    (
        1,
        "squad",
        b.effect(
            "home",
            0.10,
            "availability_quality",
            ["e3"],
            incremental_justification="the away centre-back's suspension weakens the defence Harbour "
            "attack; new since the cutoff",
            magnitude_basis="organiser of the back line; inexperienced replacement",
        ),
    ),
    (
        2,
        "squad",
        b.effect(
            "away",
            0.05,
            "availability_quality",
            ["e7"],
            incremental_justification="the captain's return is new information relative to the "
            "recent results without him",
            magnitude_basis="holding midfielder; small effect on "
            "Ridgeway's own scoring through possession",
        ),
    ),
    (3, "fitness", b.effect("away", 0.0, "schedule_travel", ["x3"]) if False else None),
]
EFFECTS = [e for e in EFFECTS if e[2] is not None]

CAT_RATIONALE = {
    "context": "Form, standings and head-to-head are already reflected in the Goal Model "
    "baseline for both teams; nothing new.",
    "squad": "Home striker out (e1) lowers Harbour's scoring; the away centre-back's suspension "
    "(e3) raises it. {extra}",
    "fitness": "Cup rotation (x1) left the home defence rested; no material fatigue effect "
    "for either side. {extra}",
    "tactics": "Matchups are discussion material; the stated tactical changes do not support a "
    "numerical adjustment beyond the squad effects.",
    "conditions": "Ordinary forecast conditions (w1) and venue; motivation is a talking point, "
    "not an adjustment. {extra}",
}


def build(level: int) -> dict:
    ev = [copy.deepcopy(e) for lv, e in EVIDENCE if lv <= level]
    ids = {e["id"] for e in ev}
    for e in ev:
        e["conflicts_with"] = [r for r in e.get("conflicts_with", []) if r in ids]
        if not e["conflicts_with"]:
            e.pop("conflict_resolution", None)

    def keep(item):
        it = copy.deepcopy(item)
        it["evidence_ids"] = [r for r in it.get("evidence_ids", []) if r in ids]
        return it

    players = [keep(p) for lv, p in PLAYERS if lv <= level]
    for p in players:
        for s in p["stats"]:
            s["evidence_ids"] = [r for r in s["evidence_ids"] if r in ids]
    pids = {p["id"] for p in players}
    matchups = []
    for lv, m in MATCHUPS:
        if lv <= level:
            m = keep(m)
            m["premises"] = [r for r in m["premises"] if r in pids]
            matchups.append(m)
    mids = {m["id"] for m in matchups}
    insights = []
    for lv, i in INSIGHTS:
        if lv <= level:
            i = keep(i)
            i["premises"] = [r for r in i["premises"] if r in pids | mids | {"I1", "I4"}]
            for s in i["stats"]:
                s["evidence_ids"] = [r for r in s["evidence_ids"] if r in ids]
            insights.append(i)

    effects = {}
    for lv, key, eff in EFFECTS:
        if lv <= level:
            effects.setdefault(key, []).append(copy.deepcopy(eff))

    def total(key, side):
        from decimal import Decimal

        return float(
            sum(
                (Decimal(str(f["value"])) for f in effects.get(key, []) if f["side"] == side),
                Decimal(0),
            )
        )

    extra = {
        "squad": "Captain's return (e7) is a small boost to Ridgeway's own scoring."
        if level >= 2
        else "Away squad otherwise unchanged (e4).",
        "fitness": "Ridgeway's full week of rest (x2) and Harbour's next fixture are noted; "
        "neither changes selection."
        if level >= 2
        else "",
        "conditions": "Protest (m2) is noted with weak evidence of any effect."
        if level >= 3
        else "",
    }
    cats = []
    zr = "immaterial"
    for key in ("context", "squad", "fitness", "tactics", "conditions"):
        h, a = total(key, "home"), total(key, "away")
        c = b.category(
            key,
            h,
            a,
            effects=effects.get(key, []),
            rationale=CAT_RATIONALE[key].format(extra=extra.get(key, "")).strip(),
        )
        for side, v in (("home", h), ("away", a)):
            if v == 0:
                c[f"zero_reason_{side}"] = "already_reflected" if key == "context" else zr
        if key == "fitness" and level == 1:
            c["zero_reason_away"] = "insufficient_evidence"
        cats.append(c)

    # coverage: start from the accepted example's mandatory entries and enrich by level
    cov = {(c["factor"], c["side"]): c for c in X._coverage("A")}
    C = b.coverage_entry

    def setc(f, s, status, evs, affects=(), note=None):
        cov[(f, s)] = C(f, s, status, [r for r in evs if r in ids], affects, note)

    setc("availability", "home", "investigated_material", ["e1", "e5", "e6", "e8", "e9"])
    setc(
        "availability",
        "away",
        "investigated_material",
        ["e3", "e4", "e7", "e10"],
        affects=["home", "away"] if level >= 2 else ["home"],
    )
    setc("expected_lineup", "away", "investigated_nothing_material", ["t1", "e4"])
    setc("key_players", "away", "investigated_material", ["s2", "e3", "e7"])
    setc("fitness_schedule", "home", "investigated_nothing_material", ["x1", "x2"])
    setc(
        "fitness_schedule",
        "away",
        "investigated_nothing_material" if level >= 2 else "not_investigated",
        ["x2", "x3"],
        note=None if level >= 2 else "search budget used on availability and weather",
    )
    setc("managerial_tactical", "home", "investigated_nothing_material", ["t2", "t4"])
    setc("managerial_tactical", "away", "investigated_nothing_material", ["t1", "t3"])
    setc("matchups", "fixture", "investigated_material", ["s2", "t1", "t2", "t3"])
    setc("venue_pitch", "fixture", "investigated_nothing_material", ["v1"])
    setc("motivation", "home", "investigated_nothing_material", ["m1"])
    setc("motivation", "away", "investigated_nothing_material", ["m1", "m2"])
    setc("form_standings_h2h", "away", "already_reflected", ["f2", "h1"])
    setc("form_standings_h2h", "home", "already_reflected", ["f1", "h1"])
    for k in MANDATORY_COVERAGE:
        e = cov[k]
        if not e["evidence_ids"] and e["status"] in ("investigated_material", "already_reflected"):
            e["status"] = "investigated_nothing_material"
    coverage = [cov[k] for k in MANDATORY_COVERAGE]

    weather = X._weather()
    sf = {
        "schema": "match_research.structured_findings/1",
        "players": players,
        "matchups": matchups,
        "weather": weather,
        "coverage": coverage,
        "insights": insights,
    }
    summary = {
        1: "Harbour City lose their leading scorer to injury while Ridgeway Rovers lose their "
        "defensive organiser to suspension; the two availability effects largely offset for "
        "Harbour's scoring. Form, standings and conditions are already reflected or ordinary.",
        2: "Harbour City lose their leading scorer and have a late doubt at left-back; Ridgeway "
        "Rovers lose their defensive organiser but regain their captain. Availability effects "
        "are small and partly offsetting; rest, head-to-head and conditions add context but no "
        "adjustment.",
        3: "Harbour City lose their leading scorer, have a late left-back doubt and an unconfirmed "
        "illness to the back-up striker; Ridgeway Rovers lose their defensive organiser, regain "
        "their captain and carry a minor goalkeeper doubt. Conflicting reports were weighed by "
        "source quality. Only confirmed availability changes support adjustments; tactics, "
        "travel, protest and conditions are discussion points.",
    }[level]
    uncertainty = {
        1: "Line-ups expected, not confirmed. Away fitness and schedule not investigated "
        "(search budget).",
        2: "Line-ups expected, not confirmed; the left-back's fitness test is unresolved and the "
        "two reports on it conflict.",
        3: "Line-ups unconfirmed; left-back fitness test unresolved; back-up striker's illness "
        "rests on one report contradicted by an unverified claim; goalkeeper doubt minor.",
    }[level]
    out = b.proposal(
        "A",
        cats,
        ev,
        structured_findings=sf,
        summary=summary,
        uncertainty=uncertainty,
        overlap_note="The striker's absence and the replacement's different profile "
        "are counted once, in Squad; the tactical shift (t2) is not counted again.",
    )
    return out


PROFILES = {"A1": 1, "A2": 2, "A3": 3}
