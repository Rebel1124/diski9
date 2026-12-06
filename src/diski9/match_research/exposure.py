"""Graded market-exposure policy for original research (Phase 9 CP9.5-B, refined D-5-6).

Original research is market-free: prices, payouts, bookmakers and betting opportunities
are never provided and must never be sought or used. State B's market-implied baseline
is a derived estimate, and State B's relative-market vocabulary (market-implied,
priced in, under- or overcompensated, market assessment) is legitimate.

Categories (detected only in model-written text and provider metadata; page contents
are never visible to the application):

* **M0 incidental** - narrow, exact sponsor and competition names (``Betway
  Premiership``, ``Hollywoodbets Super League``). Only the name itself is neutralised
  before scanning; surrounding text, domains and explicit market content are still
  checked.
* **M1 suspicious phrase** outside adjustment reasoning - flag ``possible_market_exposure``
  (owner review); numbers stay actionable.
* **M1b suspicious phrase inside a non-zero effect's reasoning** - numbers withheld.
* **M2 known betting or odds domain among consulted URLs** - numbers withheld (A, B);
  flag (C, fact-check).
* **M3 betting domain cited as evidence** - the item is excluded (``blocked_domain``)
  and the M2 action applies.
* **M4 explicit prices or payouts**, **M5 EV, edge, value-bet or mispricing claims**,
  **M6 odds or market movement as justification** - numbers withheld (A, B); the
  qualitative result is rejected (C); a fact-check answer is withheld.

Withholding reuses the existing ``proposal_rejected`` outcome: factual findings not
themselves carrying market content are kept; numbers survive only as the existing
non-actionable diagnostic. Detection is best effort: unlisted betting domains,
paraphrased prices, pages the provider does not report and the model's prior knowledge
can escape it. Independence is intended and checked, never guaranteed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import leakage
from .contracts import Reason

SPONSOR_NAMES = ("Betway Premiership", "Hollywoodbets Super League")
_SPONSOR_RX = re.compile(
    r"\b(?:" + "|".join(re.escape(n) for n in SPONSOR_NAMES) + r")\b", re.IGNORECASE
)
# State B relative-market vocabulary (permitted; neutralised before the M1 scan only)
_STATE_B_PERMITTED = re.compile(
    r"\b(?:market[- ]implied|priced (?:in|into)|(?:under|over)-?compensat\w*|"
    r"market assessment|the market (?:has |had )?(?:already )?priced)\b",
    re.IGNORECASE,
)
M1_RX = re.compile(
    r"\b(?:betting odds|odds[- ]on|odds (?:on|against) (?:a |the )?(?:home|away|draw|win)|"
    r"evens|short[- ]priced|bookmakers?|bookies|sportsbooks?|"
    r"betting (?:market|preview|tips?)|market price|best price|tips?ters?|accumulators?|"
    r"acca|implied probabilit\w*|favourites? (?:at|with) the bookmakers|"
    r"price[sd]? (?:in|out))\b",
    re.IGNORECASE,
)
M4_RX = re.compile(
    r"(?:\b\d{1,3}\.\d{1,2}\s*(?:odds|to win|for (?:a|the) (?:home|away) win|"
    r"with (?:the )?bookmakers?|on the draw)\b"
    r"|\b(?:odds|price[sd]?|quoted|available|priced) (?:of|at) \d{1,3}(?:\.\d{1,2}|/\d{1,3})\b"
    r"|\b\d{1,3}/\d{1,3}\s*(?:odds|to win|favourites?|shot|on the draw)\b"
    r"|@\s?\d{1,3}\.\d{1,2}\b"
    r"|\b(?:pays?|paying|payouts?|returns?)\s+(?:of\s+)?(?:R|\$|£|€|ZAR\s?)\s?\d"
    r"|(?:\bR|\$|£|€)\s?\d+(?:\.\d+)?\s+(?:bet|stake|wager)\b)",
    re.IGNORECASE,
)
M5_RX = re.compile(
    r"\b(?:expected value|value bets?|betting value|positive ev|negative ev|\+ev|"
    r"edge (?:over|against) the (?:market|bookmakers?|bookies)|mispric\w*|"
    r"(?:over|under)-?priced|betting opportunit\w*)\b",
    re.IGNORECASE,
)
# M6 (CP9.5-D, matrix v2): also bookmaker or market reactions, "the market has not
# caught up" and predicted price movement - dynamics research never observes (a
# historical State B baseline is prices observed at an earlier time)
M6_RX = re.compile(
    r"\b(?:(?:odds|price|prices|line|lines) (?:have |has |had )?(?:since )?(?:shortened|"
    r"drifted|lengthened|moved|tumbled|crashed|collapsed|been cut|shifted|reacted)|money "
    r"(?:has |have )?(?:come|came|coming|poured) (?:in|for)|steam(?:ed)? (?:move|on)|"
    r"market (?:move|moves|movement|has moved|moved|has shifted|shifted|reaction|"
    r"reacted|has reacted)|backed (?:heavily )?in the market|"
    r"shortened (?:in|to) \d|drifted (?:out )?to \d|"
    r"bookmakers? (?:have |has |had )?(?:not |yet to |failed to )?(?:reacted|react|"
    r"adjusted|adjust|responded|respond|caught up|cut|slashed|moved)|"
    r"(?:market|bookmakers?) (?:has |have )?(?:not |yet to )?(?:yet )?caught up|"
    r"(?:odds|prices?|lines?) (?:will|must|should|are likely to) (?:move|shorten|drift|"
    r"lengthen))\b",
    re.IGNORECASE,
)
STRONG = (("M4", M4_RX, "explicit_market_prices"), ("M5", M5_RX, "market_ev_or_edge"),
          ("M6", M6_RX, "market_movement_justification"))  # fmt: skip
CATEGORIES = ("M0", "M1", "M1b", "M2", "M3", "M4", "M5", "M6")


def neutralise(text: str, state: str | None = None, *, permitted: bool = True) -> str:
    """Remove only exact sponsor names (and, for State B's M1 scan, the permitted
    relative-market vocabulary); everything else is scanned as written."""
    out = _SPONSOR_RX.sub(" [sponsor] ", text or "")
    if state == "B" and permitted:
        out = _STATE_B_PERMITTED.sub(" [market-relative] ", out)
    return out


def strong_hits(text: str) -> dict[str, list[str]]:
    t = neutralise(text)
    found = {}
    for cat, rx, _ in STRONG:
        hits = sorted({m.group(0).lower() for m in rx.finditer(t)})
        if hits:
            found[cat] = hits
    return found


def m1_hits(text: str, state: str | None) -> list[str]:
    t = neutralise(text, state)
    return sorted({m.group(0).lower() for m in M1_RX.finditer(t)})


def has_sponsor_name(text: str) -> bool:
    return bool(_SPONSOR_RX.search(text or ""))


@dataclass
class Exposure:
    categories: set[str] = field(default_factory=set)
    phrases: dict[str, list[str]] = field(default_factory=dict)
    consulted_betting_domains: list[str] = field(default_factory=list)
    cited_betting_domains: list[str] = field(default_factory=list)
    evidence_with_market_content: list[str] = field(default_factory=list)
    reasons: list[Reason] = field(default_factory=list)  # withhold numbers / reject
    flags: list[Reason] = field(default_factory=list)
    action: str = "none"  # none, flag, withhold_numbers, reject_qualitative

    def record(self) -> dict:
        return {
            "schema": "match_research.market_exposure/1",
            "categories": sorted(self.categories),
            "action": self.action,
            "phrases": {k: v for k, v in sorted(self.phrases.items())},
            "consulted_betting_domains": self.consulted_betting_domains,
            "cited_betting_domains": self.cited_betting_domains,
            "evidence_with_market_content": self.evidence_with_market_content,
            "detection": "best_effort",
        }


def _add(exp: Exposure, cat: str, hits) -> None:
    exp.categories.add(cat)
    exp.phrases.setdefault(cat, [])
    exp.phrases[cat] = sorted(set(exp.phrases[cat]) | set(hits))


def assess_proposal(proposal, state: str, grounding=None) -> Exposure:
    """The graded exposure of one parsed proposal (complete text and metadata)."""
    exp = Exposure()
    general = [proposal.summary, proposal.overlap_note, proposal.uncertainty]
    adjustment: list[str] = []  # reasoning attached to non-zero values
    for c in proposal.categories:
        nonzero = any(v not in (None, 0) for v in (c.home, c.away)) or bool(c.effects)
        (adjustment if nonzero else general).append(c.rationale)
        for f in c.effects:
            adjustment += [f.incremental_justification, f.distinct_effect or "",
                           f.magnitude_basis or "", f.exceptional_justification or "",
                           f.market_rationale or ""]  # fmt: skip
    for e in proposal.evidence:
        item = [e.claim, e.uncertainty or "", e.applicability_note or "",
                e.relevance_note or "", e.incorporation_basis or "", e.credibility_note or "",
                e.conflict_resolution or ""] + [s.title or "" for s in e.sources]  # fmt: skip
        if strong_hits("\n".join(item)):
            exp.evidence_with_market_content.append(e.id)
        general += item
    sf = getattr(proposal, "structured_findings", None)
    if sf is not None:  # CP9.5-F1: every finding text is scanned like the rest
        general += sf.texts()
    everything = "\n".join(t for t in general + adjustment if t)
    for cat, hits in strong_hits(everything).items():
        _add(exp, cat, hits)
    adj_m1 = m1_hits("\n".join(t for t in adjustment if t), state)
    gen_m1 = m1_hits("\n".join(t for t in general if t), state)
    if adj_m1:
        _add(exp, "M1b", adj_m1)
    if gen_m1:
        _add(exp, "M1", gen_m1)
    if has_sponsor_name(everything):
        exp.categories.add("M0")
    cited = sorted({leakage.domain(s.url) for e in proposal.evidence for s in e.sources
                    if leakage.blocked(s.url)})  # fmt: skip
    if cited:
        exp.categories.add("M3")
        exp.cited_betting_domains = cited
    if grounding is not None:
        consulted = sorted({d for d in grounding.consulted_domains()
                            if leakage.blocked("https://" + d + "/")})  # fmt: skip
        if consulted:
            exp.categories.add("M2")
            exp.consulted_betting_domains = consulted
    _decide(exp, state)
    return exp


def _decide(exp: Exposure, state: str) -> None:
    c = exp.categories
    strong = [(cat, code) for cat, _, code in STRONG if cat in c]
    detail = lambda cat: ", ".join(exp.phrases.get(cat, []))  # noqa: E731
    domains = exp.consulted_betting_domains + exp.cited_betting_domains
    if state in ("A", "B"):
        for cat, code in strong:
            exp.reasons.append(Reason(code, "market_exposure", detail(cat)))
        if "M1b" in c:
            exp.reasons.append(
                Reason("market_reasoning_in_adjustment", "market_exposure", detail("M1b"))
            )
        if "M2" in c or "M3" in c:
            exp.reasons.append(
                Reason(
                    "betting_source_consulted", "market_exposure", ", ".join(sorted(set(domains)))
                )
            )
        if exp.reasons:
            exp.action = "withhold_numbers"
    else:  # State C: qualitative only
        for cat, code in strong:
            exp.reasons.append(Reason(code, "market_exposure", detail(cat)))
        if exp.reasons:
            exp.action = "reject_qualitative"
    flagged = {"M1", "M1b", "M2", "M3"} & c
    if flagged or exp.reasons:
        parts = [p for k in sorted(c - {"M0"}) for p in exp.phrases.get(k, [])] + domains
        exp.flags.append(Reason("possible_market_exposure", "proposal", ", ".join(parts)))
        if exp.action == "none":
            exp.action = "flag"


def assess_text(text: str, consulted_domains=()) -> Exposure:
    """Fact-check answers: strong categories withhold the answer; others flag."""
    exp = Exposure()
    for cat, hits in strong_hits(text).items():
        _add(exp, cat, hits)
    m1 = m1_hits(text, None)
    if m1:
        _add(exp, "M1", m1)
    if has_sponsor_name(text):
        exp.categories.add("M0")
    bad = sorted({d for d in consulted_domains if leakage.blocked("https://" + d + "/")})
    if bad:
        exp.categories.add("M2")
        exp.consulted_betting_domains = bad
    if {"M4", "M5", "M6"} & exp.categories:
        exp.action = "withhold_answer"
        exp.reasons.append(Reason("market_content_withheld", "answer", "market content"))
    elif {"M1", "M2"} & exp.categories:
        exp.action = "flag"
    if exp.action != "none":
        exp.flags.append(Reason("possible_market_exposure", "answer",
                                ", ".join(m1 + bad)))  # fmt: skip
    return exp


__all__ = [
    "CATEGORIES",
    "SPONSOR_NAMES",
    "Exposure",
    "assess_proposal",
    "assess_text",
    "has_sponsor_name",
    "m1_hits",
    "neutralise",
    "strong_hits",
]
