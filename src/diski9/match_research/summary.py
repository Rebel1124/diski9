"""Presentation-independent research summary, ``research.summary/1`` (CP9.5-F2).

P9-CP95F-F0 sections 5 and 20.10. A pure, read-only function of a verified sealed run
record and its sealed revision chain. It is not stored, makes no provider or database
call and writes nothing; the same inputs give byte-identical canonical output. CP9.6
(conversation) and CP9.9 (Presenter Mode) render from it; it has no prose formatting,
locale or layout.

What it keeps apart:

* **Lucy's original independent sealed research** (``original_research``) and the formal
  **revisions** of its numbers (``revisions``, each with its owner decision). The
  current scenario (``current``) is the latest *approved* revision, else the original.
  Revisions never carry structured findings: the findings shown are always the
  original sealed findings, labelled ``origin: original``; nothing implies they were
  revised (findings corrections are deferred, P9-CP95F-D10).
* **Facts** (reported evidence claims and stated profile facts), **reported** and
  **derived statistics**, **interpretations** (summaries, strengths, matchup and
  discussion insights, football implications) and **uncertainty**, each labelled.
* **Legacy research** sealed without structured findings: ``findings_status:
  not_recorded`` and no findings at all. Nothing is inferred or backfilled from old
  evidence items.
* **State restrictions.** State A: incremental to the Goal Model baseline. State B:
  a correction relative to the market-implied baseline (fresh or historical). State C:
  qualitative only, so no adjustments, values or final estimated goals, only
  directions and the (descriptive) findings.

No market data: no odds, prices, expected value, edge or market comparison (post-seal
market views stay with the existing analytics service in its authorised context). The
State B baseline estimated goals are the sealed research baseline, not prices.

Revision coverage departures (F1 refinement) are not sealed in revision content; they
are recomputed here with :func:`findings.revision_departures`, the function the
validator uses when the revision is proposed. Recomputation is authoritative only for
revisions sealed under a policy version whose revision-alignment rules this code
implements (:data:`REVISION_ALIGNMENT_RULESETS`); for any other policy version the
departures are reported as ``not_reproducible`` rather than recomputed under rules
the revision was never validated against.
"""

from __future__ import annotations

from decimal import Decimal

from . import findings as structured
from . import sealing
from .contracts import Reason, parse_proposal
from .framework import CATEGORY_KEYS, CONTEXT_KEY, SIDES

SCHEMA = "research.summary/1"

# Policy versions whose revision coverage-alignment rules are implemented by the current
# ``findings.revision_departures`` (P9-CP95F-F2). A future policy that changes those
# rules must either keep the earlier implementation under its own ruleset or leave the
# older versions mapped to a retired ruleset, so their departures read as not
# reproducible instead of being silently recomputed under different rules. The
# pre-refinement F1 policy (``28ab02661eaf56ff``, never pushed) rejected departures,
# so no revision sealed under it can carry one; it is deliberately not listed.
CURRENT_ALIGNMENT_RULESET = "cp95f1-revision-alignment/1"
# The C2a R7 refinement (P9-C2A-R7-CONTRACT, ``7120690edd8b702e``) changes coverage,
# weather and incorporation checks but not ``check_alignment``, so revision departures
# recorded under the F1 policy stay reproducible under the same ruleset.
REVISION_ALIGNMENT_RULESETS = {
    "014415ac9f495137": CURRENT_ALIGNMENT_RULESET,
    "7120690edd8b702e": CURRENT_ALIGNMENT_RULESET,
    # P9-C2A-R8-UNITS (wind units, weather wording): check_alignment unchanged
    "81ec885a49576778": CURRENT_ALIGNMENT_RULESET,
    # P9-C2A-WEATHER / P9-C2A-STATS (optional weather, /2 findings, statistic recovery):
    # check_alignment unchanged
    "4db6a218caa4db52": CURRENT_ALIGNMENT_RULESET,
    # CP9.5-C3-C (ratings never an adjustment basis): check_alignment unchanged
    "3c1b25caaf8bfc49": CURRENT_ALIGNMENT_RULESET,
    # C3-C review: ratings vocabulary narrowed to the profile's own terms; unchanged
    "a7e3cd18947de2d6": CURRENT_ALIGNMENT_RULESET,
}

ANALYTICAL_FRAME = {
    "goal_model": "incremental_to_goal_model_baseline",
    "market_fresh": "correction_relative_to_market_implied_baseline",
    "market_historical": "correction_relative_to_market_implied_baseline",
    "none": "qualitative_only",
}
INVESTIGATED = ("investigated_material", "investigated_nothing_material", "already_reflected")
ALL_KEYS = (CONTEXT_KEY, *CATEGORY_KEYS)


# --------------------------------------------------------------------------- helpers
def _two(x: Decimal) -> str:
    return f"{x.quantize(sealing.TWO)}"


def baseline_kind(baseline: dict) -> str:
    state = baseline.get("state")
    if state == "A":
        return "goal_model"
    if state == "B":
        # records sealed before CP9.5-D carry no freshness; they were fresh at sealing
        return "market_historical" if baseline.get("freshness") == "historical" else "market_fresh"
    return "none"


def _decision(rev) -> str:
    return rev.decision or "pending"


# ----------------------------------------------------------------- findings views
def _stat(s: dict) -> dict:
    derived = s.get("derivation") == "derived"
    return {
        "id": s["id"],
        "nature": "derived_statistic" if derived else "reported_statistic",
        "metric": s["metric"],
        "label": s.get("label"),
        "value": s["value"],
        "unit": s["unit"],
        "unit_label": s.get("unit_label"),
        "period": s["period"],
        "scope": s["scope"],
        "as_of": s["as_of"],
        "precision": s["precision"],
        "operation": s.get("operation") if derived else None,
        "derived_from": list(s.get("derived_from") or ()) if derived else [],
        "evidence_ids": list(s.get("evidence_ids") or ()),
    }


def _profile(p: dict) -> dict:
    return {
        "id": p["id"],
        "origin": "original",
        "name": p["name"],
        "position": p["position"],
        "profile_kind": p["profile_kind"],
        "facts": {"availability": p["availability"], "role_note": p.get("role_note")},
        "statistics": [_stat(s) for s in p.get("stats") or ()],
        "interpretation": {
            "summary": p["summary"],
            "strengths": list(p.get("strengths") or ()),
            "tactical_importance": p["tactical_importance"],
            "importance_note": p.get("importance_note"),
        },
        "uncertainty": p.get("uncertainty"),
        "evidence_ids": list(p.get("evidence_ids") or ()),
        "related_categories": list(p.get("related_categories") or ()),
    }


def _matchup(m: dict) -> dict:
    return {
        "id": m["id"],
        "origin": "original",
        "kind": m["kind"],
        "home_element": m["home_element"],
        "away_element": m["away_element"],
        # observed: reported pattern; predicted: an inference from stated premises
        "basis": "predicted" if m.get("inference") else "observed",
        "interpretation": {"insight": m["insight"], "significance": m["significance"]},
        "premises": list(m.get("premises") or ()),
        "uncertainty": m.get("uncertainty"),
        "evidence_ids": list(m.get("evidence_ids") or ()),
        "related_categories": list(m.get("related_categories") or ()),
    }


def _weather(w: dict) -> dict:
    return {
        "origin": "original",
        "status": w["status"],
        "venue": w.get("venue"),
        "kickoff_local": w.get("kickoff_local"),
        "timezone": w.get("timezone"),
        "forecast": {
            "issued_at": w.get("forecast_issued_at"),
            "retrieved_at": w.get("retrieved_at"),
            "target": w.get("forecast_target"),
            "scope": w.get("forecast_scope"),
        },
        "facts": {
            "reported_conditions": w.get("reported_conditions"),
            "measurements": [_stat(s) for s in w.get("measurements") or ()],
        },
        "interpretation": {"football_implications": w.get("football_implications")},
        "uncertainty": w.get("forecast_uncertainty"),
        "evidence_ids": list(w.get("evidence_ids") or ()),
        "note": w.get("note"),
    }


def _insight(i: dict) -> dict:
    return {
        "id": i["id"],
        "origin": "original",
        "nature": "interpretation",
        "topic": i["topic"],
        "insight": i["insight"],
        "basis": i["basis"],
        "premises": list(i.get("premises") or ()),
        "statistics": [_stat(s) for s in i.get("stats") or ()],
        "evidence_ids": list(i.get("evidence_ids") or ()),
        "related_categories": list(i.get("related_categories") or ()),
    }


def _coverage(c: dict, usable: set[str]) -> dict:
    ev = list(c.get("evidence_ids") or ())
    affects = list(c.get("affects") or ())
    if not affects:
        affects = ["home", "away"] if c["side"] == "fixture" else [c["side"]]
    return {
        "factor": c["factor"],
        "side": c["side"],
        "category": structured.FACTOR_CATEGORY.get(c["factor"]),
        "status": c["status"],
        "affected_sides": affects,
        "evidence_ids": ev,
        # backed: an investigated status citing evidence that is all usable in the sealed
        # record. The status itself remains the research's own report (self-reported).
        "evidence_backed": c["status"] in INVESTIGATED and bool(ev) and set(ev) <= usable,
        "note": c.get("note"),
    }


def structured_view(sf: dict, usable: set[str]) -> dict:
    players = sf.get("players") or ()
    return {
        "schema": sf["schema"],
        "players": {
            side: [_profile(p) for p in players if p["team"] == side] for side in ("home", "away")
        },
        "matchups": [_matchup(m) for m in sf.get("matchups") or ()],
        # /1 records only; /2 (P9-C2A-WEATHER) has no structured weather section
        "weather": _weather(sf["weather"]) if sf.get("weather") else None,
        "coverage": [_coverage(c, usable) for c in sf.get("coverage") or ()],
        "insights": [_insight(i) for i in sf.get("insights") or ()],
    }


# ----------------------------------------------------------------- numbers and views
def _effects(c: dict, state: str) -> list[dict]:
    out = []
    for f in c.get("effects") or ():
        e = {
            "side": f["side"],
            "value": f["value"],
            "mechanism": f["mechanism"],
            "relation": f["relation"],
            "evidence_ids": list(f.get("evidence_ids") or ()),
        }
        if state == "B":  # the research's own market-relative reasoning (no prices)
            e["market_assessment"] = f.get("market_assessment")
            e["market_rationale"] = f.get("market_rationale")
        out.append(e)
    return out


def adjustments_view(proposal: dict, state: str) -> dict | None:
    if state == "C":
        return None
    out = {}
    for c in proposal["categories"]:
        out[c["key"]] = {
            "home": c["home"],
            "away": c["away"],
            "direction_home": c["direction_home"],
            "direction_away": c["direction_away"],
            "zero_reason_home": c.get("zero_reason_home"),
            "zero_reason_away": c.get("zero_reason_away"),
            "rationale": c["rationale"],
            "effects": _effects(c, state),
        }
    return out


def qualitative_view(proposal: dict, state: str) -> dict | None:
    if state != "C":
        return None
    return {
        c["key"]: {
            "direction_home": c["direction_home"],
            "direction_away": c["direction_away"],
            "rationale": c["rationale"],
        }
        for c in proposal["categories"]
    }


def finals_view(baseline: dict, proposal: dict, state: str) -> dict | None:
    goals = baseline.get("estimated_goals")
    if state == "C" or goals is None:
        return None
    vals = {c["key"]: c for c in proposal["categories"]}
    out = {}
    for s in SIDES:
        base = Decimal(goals[s])
        context = Decimal(vals[CONTEXT_KEY][s])
        cats = sum((Decimal(vals[k][s]) for k in CATEGORY_KEYS), Decimal(0))
        out[s] = {
            "baseline": _two(base),
            "context": _two(context),
            "categories": _two(cats),
            "final": _two(base + context + cats),
        }
    return out


def evidence_index(proposal: dict, record: dict) -> dict:
    usable = {e["id"] for e in record.get("findings") or ()}
    excluded = {
        str(r.get("where", "")).split(".", 1)[1]: r.get("code")
        for r in record.get("excluded") or ()
        if str(r.get("where", "")).startswith("evidence.")
    }
    out = {}
    for e in proposal.get("evidence") or ():
        out[e["id"]] = {
            "nature": "reported_claim",
            "claim": e["claim"],
            "claim_type": e["claim_type"],
            "team": e["team"],
            "categories": list(e.get("categories") or ()),
            "event_date": e.get("event_date"),
            "credibility_tier": e["credibility_tier"],
            "fact_confidence": e["fact_confidence"],
            "impact_confidence": e["impact_confidence"],
            "baseline_incorporation": e.get("baseline_incorporation"),
            "uncertainty": e.get("uncertainty"),
            "status": "usable" if e["id"] in usable else "excluded",
            "excluded_reason": excluded.get(e["id"]),
            "sources": [
                {
                    k: src.get(k)
                    for k in ("publisher", "publisher_type", "url", "published_at", "retrieved_at")
                }  # fmt: skip
                for src in e.get("sources") or ()
            ],
        }
    return out


# ---------------------------------------------------------------- revision departures
def revision_coverage_departures(record: dict, content: dict) -> dict:
    """Recompute a revision's coverage departures from the immutable original findings
    and the sealed revision (``content``: its sealed fields)."""
    original = (record.get("proposal") or {}).get("structured_findings")
    if original is None:
        return {"status": "not_applicable", "reason": "original_findings_not_recorded",
                "ruleset": None, "departures": [], "alignment_flags": []}  # fmt: skip
    ruleset = REVISION_ALIGNMENT_RULESETS.get(content.get("policy_version"))
    if ruleset != CURRENT_ALIGNMENT_RULESET:
        return {"status": "not_reproducible", "reason": "revision_policy_rules_not_implemented",
                "ruleset": ruleset, "departures": None, "alignment_flags": None}  # fmt: skip
    reference = parse_proposal(record["proposal"]).structured_findings
    revision = parse_proposal(content["proposal"])
    flags = structured.revision_departures(reference, revision, revision.state, Reason)
    dep = [f for f in flags if f.code == structured.REVISION_DEPARTURE]
    other = [f for f in flags if f.code != structured.REVISION_DEPARTURE]
    return {
        "status": "recomputed",
        "reason": None,
        "ruleset": ruleset,
        "departures": [
            {"code": f.code, "where": f.where, "rule": f.text.split(":", 1)[0], "detail": f.text}
            for f in dep
        ],
        "alignment_flags": [{"code": f.code, "where": f.where, "detail": f.text} for f in other],
    }


# ------------------------------------------------------------------------- summary
def withheld(run, problems: list[str]) -> dict:
    """No authoritative summary: the seal or revision chain does not verify (or the
    run is not sealed). Nothing from the record is presented."""
    return sealing.plain({
        "schema": SCHEMA,
        "run_id": run.id,
        "record_hash": run.record_hash,
        "integrity": {"verified": False, "problems": list(problems)},
        "authoritative": False,
    })  # fmt: skip


def build(run, problems: list[str]) -> dict:
    """``research.summary/1`` for ``run`` given its verification ``problems`` (from
    ``ResearchService.verify``). Pure: reads only the sealed record, the fingerprinted
    research input and the sealed revisions."""
    if problems or run.record is None:
        return withheld(run, problems or ["run is not sealed"])
    record = run.record
    baseline = record["baseline"]
    state = baseline["state"]
    kind = baseline_kind(baseline)
    proposal = record.get("proposal")  # None unless the research was accepted
    fixture = (run.research_input or {}).get("fixture") or {}
    sf = (proposal or {}).get("structured_findings")
    usable = {e["id"] for e in record.get("findings") or ()}
    if proposal is None:
        findings_status = "not_available"
    else:
        findings_status = "recorded" if sf is not None else "not_recorded"

    original = None
    if proposal is not None:
        original = {
            "label": "original_independent_sealed_research",
            "summary": proposal["summary"],
            "uncertainty": proposal["uncertainty"],
            "overlap_note": proposal["overlap_note"],
            "exceptional": proposal["exceptional"],
            "structured_findings": structured_view(sf, usable) if sf is not None else None,
            "adjustments": adjustments_view(proposal, state),
            "qualitative": qualitative_view(proposal, state),
            "finals": finals_view(baseline, proposal, state),
        }

    revisions, current = [], None
    if proposal is not None and state != "C":
        current = {
            "source": "original",
            "seq": None,
            "adjustments": original["adjustments"],
            "finals": original["finals"],
        }
        for rev in run.revisions:
            c = rev.content
            view = {
                "seq": rev.seq,
                "decision": _decision(rev),
                "decided_at": rev.decided_at,
                "proposed_by_kind": c["proposed_by_kind"],
                "proposed_by": c["proposed_by"],
                "reason": c["reason"],
                "created_at": c["created_at"],
                "revised_after_reveal": c["revised_after_reveal"],
                "policy_version": c["policy_version"],
                "revision_hash": rev.revision_hash,
                # revisions adjust numbers only; the findings stay the original sealed ones
                "structured_findings": "original_unchanged",
                "adjustments": adjustments_view(c["proposal"], state),
                "finals": finals_view(baseline, c["proposal"], state),
                "coverage_departures": revision_coverage_departures(record, c),
            }
            revisions.append(view)
            if view["decision"] == "approved":
                current = {
                    "source": "revision",
                    "seq": rev.seq,
                    "adjustments": view["adjustments"],
                    "finals": view["finals"],
                }

    limitations = []
    if findings_status == "recorded":
        limitations += ["coverage_self_reported", "evidence_support_not_verified"]
    elif findings_status == "not_recorded":
        limitations.append("findings_not_recorded")
    else:
        limitations.append("no_accepted_research")
    if state == "C":
        limitations.append("qualitative_only")
    if revisions:
        limitations.append("revision_departures_recomputed_not_sealed")
    if any(r["coverage_departures"]["status"] == "not_reproducible" for r in revisions):
        limitations.append("revision_departures_not_reproducible")
    if kind == "market_historical":
        limitations.append("historical_market_baseline")

    matchup = baseline.get("matchup") or {}
    return sealing.plain({
        "schema": SCHEMA,
        "run_id": run.id,
        "record_hash": run.record_hash,
        "integrity": {"verified": True, "problems": []},
        "authoritative": True,
        "status": record["status"],
        "outcome_kind": record["outcome_kind"],
        "fixture": {
            "fixture_id": record["fixture_id"],
            "home": fixture.get("home_team"),
            "away": fixture.get("away_team"),
            "kickoff_at": record["kickoff_at"],
            "matchup_identity": list(matchup["identity"]) if matchup.get("identity") else None,
        },
        "state": state,
        "baseline_kind": kind,
        "analytical_frame": ANALYTICAL_FRAME[kind],
        "baseline": {
            "source": baseline.get("source"),
            "label": baseline.get("label"),
            "estimated_goals": baseline.get("estimated_goals"),
            "information_cutoff": baseline.get("information_cutoff"),
        },
        "versions": {
            "run_schema": record["schema"],
            "methodology": record["methodology_version"],
            "policy": record["policy_version"],
            "findings_schema": sf["schema"] if sf is not None else None,
        },
        "provenance": {
            "assistant": record["assistant"],
            "origin": record["origin"],
            "provider": {k: record["provider"].get(k) for k in ("provider", "model")},
            "input_fingerprint": record["input_fingerprint"],
            "research_as_of": record["as_of"],
            "completed_at": record["timing"]["completed_at"],
        },
        "findings_status": findings_status,
        "findings_revised": False,
        "original_research": original,
        "revisions": revisions,
        "current": current,
        "evidence_index": evidence_index(proposal, record) if proposal is not None else {},
        "limitations": limitations,
    })  # fmt: skip


def digest(summary: dict) -> str:
    return sealing.digest(summary)


__all__ = [
    "CURRENT_ALIGNMENT_RULESET",
    "REVISION_ALIGNMENT_RULESETS",
    "SCHEMA",
    "build",
    "digest",
    "revision_coverage_departures",
]
