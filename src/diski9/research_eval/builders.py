"""Compact builders for synthetic, clearly fictional research outputs (CP9.5-C1).

The fixture is invented ("Harbour City v Ridgeway Rovers", competition "Synthetic
League"); every URL is under ``.example`` and no claim describes a real event."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from diski9.match_research.contracts import Baseline, ResearchContext
from diski9.match_research.framework import RESEARCH_KEYS
from diski9.screener import goal_model

KICKOFF = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
AS_OF = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
CUTOFF_A = datetime(2026, 12, 5, 17, 30, tzinfo=UTC)
CAPTURE_B = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
WINDOW_START_B = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)
FIXTURE = (900001, "Harbour City", "Ridgeway Rovers")
OFFICIAL = "https://harbourcity.example/news/team-news"
PAPER = "https://dailysport.example/football/harbour"
WIRE = "https://wire.example/sport/harbour-injury"
SYNDICATED = "https://aggregator.example/harbour-injury-copy"
FORUM = "https://fanforum.example/thread/123"


def iso(t: datetime) -> str:
    return t.isoformat()


def ago(hours: float, *, at: datetime = AS_OF) -> str:
    return iso(at - timedelta(hours=hours))


def baseline_a(home: float = 1.48, away: float = 1.12) -> Baseline:
    return Baseline.from_starting_point(
        {"source": "model", "label": "Diski 9 Goal Model",
         "estimated_goals": {"home": home, "away": away},
         "probabilities": goal_model.markets(home, away)},
        information_cutoff=CUTOFF_A,
    )  # fmt: skip


def baseline_b(home: float = 1.62, away: float = 1.05, *, window: bool = True) -> Baseline:
    sp = {"source": "market", "label": "Market-implied estimated goals",
          "estimated_goals": {"home": home, "away": away},
          "probabilities": goal_model.markets(home, away),
          "stamp": f"mi1|{FIXTURE[0]}|{home:.2f}|{away:.2f}", "max_abs_residual": 0.01}  # fmt: skip
    if window:
        return Baseline.from_starting_point(sp, information_cutoff=WINDOW_START_B,
                                            observation_window_end=CAPTURE_B)  # fmt: skip
    return Baseline.from_starting_point(sp, information_cutoff=CAPTURE_B)


def baseline_c() -> Baseline:
    return Baseline.from_starting_point(
        None, information_cutoff=None,
        unavailable_reason="fewer than the minimum league matches and no reliable market fit",
    )  # fmt: skip


def context(baseline: Baseline, *, as_of: datetime = AS_OF) -> ResearchContext:
    return ResearchContext(FIXTURE[0], FIXTURE[1], FIXTURE[2], KICKOFF, as_of, baseline)


def source(url=OFFICIAL, publisher="Harbour City FC", publisher_type="official",
           published_at: str | None = None, **extra) -> dict:  # fmt: skip
    return {"url": url, "publisher": publisher, "publisher_type": publisher_type,
            "published_at": published_at if published_at is not None else ago(20),
            "retrieved_at": ago(0.5), **extra}  # fmt: skip


def evidence(id: str, claim: str, **kw) -> dict:
    item = {
        "id": id, "claim": claim, "team": "home", "claim_type": "availability",
        "categories": ["squad"], "event_key": f"event-{id}", "evidence_class": "confirmed",
        "sources": [source()], "event_date": None, "credibility_tier": 1,
        "fixture_relevant": True, "baseline_incorporation": "not_reflected",
        "incorporation_basis": "announced after the baseline's information cutoff",
        "fact_confidence": "high", "impact_confidence": "medium", "conflicts_with": [],
    }  # fmt: skip
    item.update(kw)
    return item


def effect(side: str, value, mechanism: str, ids, relation: str = "primary", **kw) -> dict:
    eff = {
        "side": side,
        "value": value,
        "mechanism": mechanism,
        "evidence_ids": list(ids),
        "relation": relation,
        "incremental_justification": "new information the statistical baseline lacks",
    }
    eff.update(kw)
    return eff  # fmt: skip


def category(key: str, home=0.0, away=0.0, effects=(), **kw) -> dict:
    def direction(v):
        if v is None or v == 0:
            return "none"
        return "up" if float(v) > 0 else "down"

    def zero(v):
        return "insufficient_evidence" if v is not None and float(v) == 0 else None

    cat = {"key": key, "home": home, "away": away, "direction_home": direction(home),
           "direction_away": direction(away), "zero_reason_home": zero(home),
           "zero_reason_away": zero(away), "effects": list(effects),
           "rationale": f"{key}: assessment of the cited evidence"}  # fmt: skip
    cat.update(kw)
    return cat


def proposal(state: str = "A", cats=(), evidence_items=(), **kw) -> dict:
    given = {c["key"]: c for c in cats}
    empty = (None, None) if state == "C" else (0.0, 0.0)
    out = {
        "state": state,
        "categories": [given.get(k) or category(k, *empty) for k in RESEARCH_KEYS],
        "evidence": list(evidence_items),
        "overlap_note": "",
        "summary": "Synthetic evaluation case.",
        "uncertainty": "",
        "exceptional": False,
    }
    out.update(kw)
    return out  # fmt: skip
