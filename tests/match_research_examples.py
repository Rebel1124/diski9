"""Synthetic research fixtures for CP9.2-A (no real teams, people, sources or dates).

Builders produce raw, provider-shaped research output (plain JSON-compatible dicts) so
every test exercises the strict parser as well as the validator. The seven worked
examples follow docs/architecture/phase9_cp92_research_framework_design.md §16.

Fixture: Harbour City (home) v Ridgeway Rovers (away), kickoff Saturday 12 Dec 2026
15:00 UTC, research requested Friday 11 Dec 12:00 UTC.
"""

from __future__ import annotations

from datetime import UTC, datetime

from diski9.match_research.contracts import Baseline, ResearchContext
from diski9.match_research.framework import RESEARCH_KEYS
from diski9.screener import goal_model

KICKOFF = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
AS_OF = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
CUTOFF_A = datetime(2026, 12, 5, 17, 30, tzinfo=UTC)  # latest stored result's kickoff
CAPTURE_B = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)  # market-price capture time
THU = "2026-12-10T10:00:00+00:00"
FRI = "2026-12-11T09:00:00+00:00"
RETRIEVED = "2026-12-11T11:30:00+00:00"


# ------------------------------------------------------------------------- baselines
def baseline_a(home: float = 1.48, away: float = 1.12) -> Baseline:
    return Baseline.from_starting_point(
        {
            "source": "model",
            "label": "Diski 9 Goal Model",
            "estimated_goals": {"home": home, "away": away},
            "probabilities": goal_model.markets(home, away),
        },
        information_cutoff=CUTOFF_A,
    )


def market_starting_point(home: float = 1.62, away: float = 1.05) -> dict:
    """Shaped like ``screener.market_fit.payload``: includes prices that must never
    reach research."""
    return {
        "source": "market",
        "label": "Market-implied Model",
        "quality": "good",
        "estimated_goals": {"home": home, "away": away},
        "probabilities": goal_model.markets(home, away),
        "consensus": {"home": 1.95, "draw": 3.60, "away": 4.20, "btts_yes": 1.90},
        "max_abs_residual": 0.011,
        "markets_used": ["1x2", "btts", "ou25"],
        "stamp": "mi1:abc123def456|1001|1.62|1.05",
        "context": {"bookmakers": 6},
    }


def baseline_b() -> Baseline:
    return Baseline.from_starting_point(market_starting_point(), information_cutoff=CAPTURE_B)


def baseline_c() -> Baseline:
    return Baseline.from_starting_point(
        None,
        information_cutoff=None,
        unavailable_reason="fewer than the minimum league matches and no reliable market fit",
    )


def ctx(baseline: Baseline, *, as_of: datetime = AS_OF) -> ResearchContext:
    return ResearchContext(1001, "Harbour City", "Ridgeway Rovers", KICKOFF, as_of, baseline)


# -------------------------------------------------------------------- output builders
def source(
    url: str = "https://harbourcity.example/news/team-news",
    publisher: str = "Harbour City FC",
    publisher_type: str = "official",
    published_at: str | None = THU,
    **extra,
) -> dict:
    return {
        "url": url,
        "publisher": publisher,
        "publisher_type": publisher_type,
        "published_at": published_at,
        "retrieved_at": RETRIEVED,
        **extra,
    }


def journalist(n: int = 1, published_at: str | None = THU, **extra) -> dict:
    return source(
        f"https://paper{n}.example/football/story-{n}",
        f"Daily Paper {n}",
        "journalist_publication",
        published_at,
        **extra,
    )


def fan(published_at: str | None = FRI) -> dict:
    return source(
        "https://social.example/ridgeway_fan/status/1",
        "Fan account",
        "unverified_social_fan",
        published_at,
    )


def evidence(id: str, claim: str, **kw) -> dict:
    item = {
        "id": id,
        "claim": claim,
        "team": "home",
        "claim_type": "availability",
        "categories": ["squad"],
        "event_key": f"event-{id}",
        "evidence_class": "confirmed",
        "sources": [source()],
        "event_date": None,
        "credibility_tier": 1,
        "fixture_relevant": True,
        "baseline_incorporation": "not_reflected",
        "incorporation_basis": "happened after the baseline's information cutoff",
        "fact_confidence": "high",
        "impact_confidence": "medium",
        "conflicts_with": [],
    }
    item.update(kw)
    return item


def effect(side: str, value, mechanism: str, ids, relation: str = "primary", **kw) -> dict:
    eff = {
        "side": side,
        "value": value,
        "mechanism": mechanism,
        "evidence_ids": list(ids),
        "relation": relation,
        "incremental_justification": "not in the baseline's inputs and material to the match",
    }
    eff.update(kw)
    return eff


def category(key: str, home=0.0, away=0.0, effects=(), **kw) -> dict:
    def direction(v):
        if v is None or v == 0:
            return "none"
        return "up" if float(v) > 0 else "down"

    def zero(v):
        return "insufficient_evidence" if v is not None and float(v) == 0 else None

    cat = {
        "key": key,
        "home": home,
        "away": away,
        "direction_home": direction(home),
        "direction_away": direction(away),
        "zero_reason_home": zero(home),
        "zero_reason_away": zero(away),
        "effects": list(effects),
        "rationale": f"assessment of {key}",
    }
    cat.update(kw)
    return cat


def proposal(state: str = "A", cats=(), evidence_items=(), *, findings: bool = True,
             **kw) -> dict:  # fmt: skip
    """``findings`` (CP9.5-F1): attach structured findings consistent with the effects
    unless given explicitly; ``findings=False`` builds a legacy-shaped output."""
    given = {c["key"]: c for c in cats}
    empty = (None, None) if state == "C" else (0.0, 0.0)
    out = {
        "state": state,
        "categories": [given.get(k) or category(k, *empty) for k in RESEARCH_KEYS],
        "evidence": list(evidence_items),
        "overlap_note": "",
        "summary": "Synthetic research summary.",
        "uncertainty": "Synthetic uncertainty note.",
        "exceptional": False,
    }
    out.update(kw)
    if findings and "structured_findings" not in kw:
        from diski9.research_eval.builders import auto_findings

        out["structured_findings"] = auto_findings(out)
    return out


# ------------------------------------------------------------- worked examples (§16)
def ex1_confirmed_injury(value: float = -0.15, **effect_kw) -> dict:
    """§16.1 Confirmed injury, uncertain numerical impact (State A, 1.48 v 1.12)."""
    e1 = evidence(
        "e1",
        "Harbour City's first-choice striker is out for three weeks with a hamstring "
        "injury sustained in Wednesday training.",
        event_key="home:injury:first-choice-striker",
        event_date="2026-12-09",
        impact_confidence="low",
        incorporation_basis="injured after the cutoff; he started every league match",
    )
    squad = category(
        "squad",
        home=value,
        effects=[effect("home", value, "availability_quality", ["e1"], **effect_kw)],
    )
    return proposal("A", [squad], [e1])


def ex2_event_two_categories(split_double_count: bool = False) -> dict:
    """§16.2 One event (a suspension) affecting Squad and Tactics (State A, 1.60 v 1.24)."""
    key = "away:suspension:captain"
    e2 = evidence(
        "e2",
        "Ridgeway's captain and holding midfielder is suspended after a fifth booking.",
        team="away",
        categories=["squad", "tactics"],
        event_key=key,
        sources=[
            source(
                "https://league.example/discipline/list",
                "League disciplinary list",
                "official",
                THU,
            )
        ],
    )
    e3 = evidence(
        "e3",
        "The caretaker manager said he will 'stay compact' without the captain.",
        team="away",
        claim_type="tactical",
        categories=["tactics"],
        event_key=key,
        evidence_class="credible_report",
        sources=[journalist(1, FRI)],
        credibility_tier=2,
    )
    if split_double_count:
        squad = category(
            "squad",
            home=0.30,
            effects=[
                effect("home", 0.30, "availability_quality", ["e2"], magnitude_basis="captain")
            ],
        )
        tactics = category(
            "tactics",
            home=0.30,
            effects=[effect("home", 0.30, "tactical_setup", ["e2"], magnitude_basis="captain")],
        )
        return proposal("A", [squad, tactics], [e2, e3])
    squad = category(
        "squad", home=0.15, effects=[effect("home", 0.15, "availability_quality", ["e2"])]
    )
    tactics = category(
        "tactics",
        home=-0.10,
        away=-0.05,
        effects=[
            effect(
                "home",
                -0.10,
                "tactical_setup",
                ["e2", "e3"],
                relation="distinct_incremental",
                distinct_effect=(
                    "squad covers the lost defensive quality; this is the deeper, compact "
                    "set-up that reduces open play"
                ),
            ),
            effect("away", -0.05, "tactical_setup", ["e3"]),
        ],
    )
    return proposal(
        "A",
        [squad, tactics],
        [e2, e3],
        overlap_note="The captain's suspension informs both Squad and Tactics.",
    )


def ex3_conflicting_news(use_fan_account: bool = False) -> dict:
    """§16.3 Conflicting team news about Harbour's goalkeeper (State A)."""
    e4 = evidence(
        "e4",
        "Harbour's goalkeeper trained fully and is expected to start.",
        event_key="home:goalkeeper-fitness",
        evidence_class="speculative_or_conflicting",
        sources=[journalist(1, THU)],
        credibility_tier=2,
        conflicts_with=["e5"],
    )
    e5 = evidence(
        "e5",
        "Keeper out, back-up starts.",
        event_key="home:goalkeeper-fitness",
        evidence_class="credible_report" if use_fan_account else "speculative_or_conflicting",
        sources=[fan()],
        credibility_tier=4,
        conflicts_with=["e4"],
    )
    e6 = evidence(
        "e6",
        "The manager said the goalkeeper will have a late fitness test.",
        event_key="home:goalkeeper-fitness",
        sources=[source(published_at=FRI)],
    )
    if use_fan_account:
        squad = category(
            "squad",
            away=0.40,
            effects=[effect("away", 0.40, "availability_quality", ["e5"], magnitude_basis="x")],
        )
    else:
        squad = category(
            "squad",
            direction_away="unclear",
            zero_reason_away="conflicting_evidence",
            rationale="Reports conflict; if the keeper is ruled out Ridgeway's estimated "
            "goals would rise, but his status is unresolved.",
        )
    return proposal("A", [squad], [e4, e5, e6])


def ex4_already_reflected(use_reflected: bool = False) -> dict:
    """§16.4 Information already in the baseline (State A)."""
    e7 = evidence(
        "e7",
        "Ridgeway have won their last five league matches.",
        team="away",
        claim_type="results_standings_h2h",
        categories=["context"],
        event_key="away:form:five-wins",
        sources=[
            source(
                "https://stats.example/ridgeway/results",
                "Stats Provider",
                "statistics_provider",
                "2026-12-04T20:00:00+00:00",
            )
        ],
        baseline_incorporation="reflected",
        incorporation_basis="league results up to the cutoff are model inputs",
    )
    e8 = evidence(
        "e8",
        "Ridgeway's winger remains out with the knee injury he suffered in September.",
        team="away",
        event_key="away:injury:winger",
        sources=[journalist(2, THU)],
        credibility_tier=2,
        evidence_class="credible_report",
        baseline_incorporation="reflected",
        incorporation_basis="published after the cutoff, but eleven league matches without "
        "him are already in the results",
    )
    e9 = evidence(
        "e9",
        "Ridgeway won a midweek cup tie against lower-league opposition.",
        team="away",
        claim_type="results_standings_h2h",
        categories=["context"],
        event_key="away:cup-win",
        event_date="2026-12-09",
        sources=[
            source(
                "https://stats.example/ridgeway/cup", "Stats Provider", "statistics_provider", THU
            )
        ],
        incorporation_basis="cup matches are not Goal Model inputs",
    )
    if use_reflected:
        context = category(
            "context", away=0.20, effects=[effect("away", 0.20, "form_trend", ["e7"])]
        )
    else:
        context = category(
            "context",
            zero_reason_away="already_reflected",
            rationale="The winning run is in the model; the cup win is immaterial.",
        )
    squad = category("squad", zero_reason_away="already_reflected")
    return proposal("A", [context, squad], [e7, e8, e9])


def ex5_all_zero() -> dict:
    """§16.5 Research where all five adjustments remain zero (State A)."""
    e = evidence(
        "e1",
        "Both clubs report no new absences.",
        team="both",
        categories=list(RESEARCH_KEYS[1:]),
        event_key="both:no-news",
        impact_confidence="low",
    )
    cats = [
        category(k, zero_reason_home=r, zero_reason_away=r)
        for k, r in (
            ("context", "already_reflected"),
            ("squad", "insufficient_evidence"),
            ("fitness", "immaterial"),
            ("tactics", "insufficient_evidence"),
            ("conditions", "not_applicable"),
        )
    ]
    return proposal("A", cats, [e])


def ex6_market_baseline(use_pre_capture: bool = False, leak: bool = False) -> dict:
    """§16.6 Market-implied baseline (State B, 1.62 v 1.05 captured Fri 10:00)."""
    e10 = evidence(
        "e10",
        "A Harbour winger is ill and doubtful.",
        event_key="home:illness:winger",
        evidence_class="credible_report",
        sources=[journalist(3, THU)],
        credibility_tier=2,
        baseline_incorporation="not_reflected" if use_pre_capture else "uncertain",
        incorporation_basis="reported before the market-price capture",
        impact_confidence="medium",
    )
    e11 = evidence(
        "e11",
        "Ridgeway's first-choice centre-back has been ruled out.",
        team="away",
        event_key="away:injury:centre-back",
        sources=[
            source(
                "https://ridgeway.example/news",
                "Ridgeway Rovers FC",
                "official",
                "2026-12-11T10:45:00+00:00",
            )
        ],
        incorporation_basis="announced after the market-price capture",
    )
    if use_pre_capture:
        squad = category(
            "squad",
            home=-0.30,
            effects=[
                effect(
                    "home",
                    -0.30,
                    "availability_quality",
                    ["e10"],
                    magnitude_basis="winger",
                    market_assessment="undercompensated",
                    market_rationale="the illness may be under-weighted in the market",
                )
            ],
        )
    else:
        squad = category(
            "squad",
            home=0.20,
            effects=[
                effect(
                    "home",
                    0.20,
                    "availability_quality",
                    ["e11"],
                    market_assessment="undercompensated",
                    market_rationale="announced after the price capture, so the market-implied "
                    "baseline cannot include it; the correction is the absence's incremental "
                    "effect",
                )
            ],
        )
    summary = (
        "Bookmakers make Harbour odds-on after the news, so there is value."
        if leak
        else "A late centre-back absence for Ridgeway."
    )
    return proposal("B", [squad], [e10, e11], summary=summary)


def ex7_no_baseline(with_numbers: bool = False) -> dict:
    """§16.7 No valid numerical baseline (State C): qualitative only."""
    e12 = evidence(
        "e12",
        "Harbour's first-choice striker is suspended for this match.",
        event_key="home:suspension:striker",
        sources=[
            source("https://league.example/discipline/list", "League disciplinary list", "official")
        ],
    )
    e13 = evidence(
        "e13",
        "Harbour have scored 9 goals in 4 league matches and sit 3rd of 16.",
        claim_type="results_standings_h2h",
        categories=["context"],
        event_key="home:early-form",
        sources=[source("https://stats.example/harbour", "Stats Provider", "statistics_provider")],
        baseline_incorporation="uncertain",
        incorporation_basis="there is no numerical baseline",
    )
    squad = category(
        "squad",
        home=-0.20 if with_numbers else None,
        away=None,
        direction_home="down",
        zero_reason_home=None,
        zero_reason_away=None,
        effects=[effect("home", -0.20, "availability_quality", ["e12"])] if with_numbers else [],
    )
    return proposal("C", [squad], [e12, e13])
