"""Side-by-side comparison of a sealed research proposal with the owner's own views
(Phase 9 CP9.4-C, D-C5 and D-C8). Pure: no database, no prices, no reveal.

Two baseline contexts are kept apart and never merged, translated, rebased or applied:

* ``live_research`` - the sealed run's own baseline (the live research baseline at the
  research reference time) and its proposal(s);
* ``challenge_edition`` - a published edition's frozen starting goals and the owner's
  saved Your View, whose absolute goals are **derived** from the stored relative
  adjustments and their original baseline stamp (``your_view.saved_goals``; nothing
  absolute is persisted).

Every number keeps its own baseline identity. Differences are reported, never used to
move one view onto another baseline. ``application_supported`` is always False in
CP9.4-C: a matching baseline stamp is a compatibility fact, not permission to apply
anything (application eligibility, editability and owner approval are CP9.7).

The owner's manual (Section D) adjustment has no research counterpart and is never
mapped into a research category. Where the owner's saved baseline differs from the
edition's, that difference is reported on its own and is not attributed to judgement.
"""

from __future__ import annotations

from decimal import Decimal

from diski9.backend.services.your_view import CATEGORY_KEYS, SIDES
from diski9.match_research.framework import CONTEXT_KEY

CENT = Decimal("0.01")
COMPARABLE = ("match_context", *CATEGORY_KEYS)  # Lucy's five qualitative categories
APPLICATION_NOTE = (
    "Review only. Nothing is applied, translated or rebased; a matching baseline is a "
    "compatibility check, not permission to apply a proposal. Applying proposals needs "
    "a separate, explicitly approved workflow."
)
MANUAL_NOTE = (
    "The owner's manual adjustment has no research counterpart and is not mapped into "
    "any research category."
)
OWNER_BASELINE_NOTE = (
    "The owner's view was saved against a different baseline from this edition's; that "
    "difference is a baseline difference, not a difference in judgement."
)
UNVERIFIED_NOTE = (
    "The research baseline's model identity was not recorded in the sealed run, so it "
    "cannot be verified against this edition. Numerical equality of starting goals is "
    "not proof of identical baseline provenance."
)
CONFIGURATION_NOTE = (
    "A verified baseline match covers the recorded stamp (Goal Model version, fixture and "
    "rounded goals). The edition does not record the Goal Model parameter hash, so the full "
    "model configuration is not verified."
)
MATCH_STATUSES = (
    "verified_match",
    "verified_mismatch",
    "unverified_numerically_equal",
    "unverified_numerically_different",
    "unknown",
)
MARKET_ANCHORED_NOTE = (
    "Market-anchored: a market-implied baseline reflects market prices, not independent "
    "football analysis; differences from it are not an independent statistical edge."
)


def d2(x) -> Decimal | None:
    """A value as a 2-decimal Decimal (display precision of estimated goals)."""
    if x is None:
        return None
    return Decimal(str(x)).quantize(CENT)


def _diff(a, b) -> Decimal | None:
    return None if a is None or b is None else (d2(a) - d2(b))


def owner_adjustments(state: dict) -> dict:
    """The owner's stored relative adjustments per side: the five comparable categories
    (Match Context and the four factors) and the separate manual adjustment."""
    return {
        side: {
            "match_context": d2(state["context"][side]),
            **{k: d2(state["cats"][k][side]) for k in CATEGORY_KEYS},
            "manual": d2(state["manual"][side]),
        }
        for side in SIDES
    }


def research_adjustments(values: dict) -> dict:
    """A proposal's adjustments per side in the same five comparable categories."""
    return {
        side: {
            "match_context": d2(values[CONTEXT_KEY][side]),
            **{k: d2(values[k][side]) for k in CATEGORY_KEYS},
        }
        for side in SIDES
    }


def _sum(adj: dict, keys) -> Decimal:
    return sum((adj[k] for k in keys), Decimal(0))


def compare(*, research: dict, owner: dict | None, edition: dict | None) -> dict:
    """One proposal against the owner's view and (optionally) an edition baseline.

    ``research``: ``{"state", "identity", "stamp", "starting": {side},
    "adjusted": {side}, "adjustments": research_adjustments(...)}``. ``identity`` is
    ``"recorded"`` (a stamp sealed with the run: State B) or ``"unverified"`` (State A: no
    model version was sealed, so ``stamp`` is None and no derived stamp is ever used for
    identity).
    ``owner``: None, or ``{"status", "stamp", "baseline": {side}, "saved_goals": {side},
    "adjustments": owner_adjustments(...)}`` (only views with usable adjustments).
    ``edition``: None, or ``{"stamp", "starting": {side} | None}``.
    """
    per_side = {}
    for s in SIDES:
        r_start, r_adj = d2(research["starting"][s]), d2(research["adjusted"][s])
        e_start = d2(edition["starting"][s]) if edition and edition.get("starting") else None
        o_base = d2(owner["baseline"][s]) if owner else None
        o_goals = d2(owner["saved_goals"][s]) if owner else None
        row = {
            "frozen_edition_start": e_start,
            "owner_saved_baseline": o_base,
            "owner_saved_goals": o_goals,
            "research_start": r_start,
            "research_adjusted": r_adj,
            "baseline_drift": _diff(r_start, e_start),
            "owner_baseline_vs_edition": _diff(o_base, e_start),
            "total_difference": _diff(r_adj, o_goals),
            "decomposition": None,
        }
        if owner:
            ra, oa = research["adjustments"][s], owner["adjustments"][s]
            parts = {}
            if e_start is not None:
                parts["baseline_drift"] = r_start - e_start
                parts["edition_vs_owner_saved_baseline"] = e_start - o_base
            else:
                parts["baseline_difference"] = r_start - o_base
            parts["comparable_adjustments"] = _sum(ra, COMPARABLE) - _sum(oa, COMPARABLE)
            parts["owner_manual_adjustment"] = -oa["manual"]
            parts["rounding_and_limits"] = row["total_difference"] - sum(parts.values())
            row["decomposition"] = parts
        per_side[s] = row
    categories = None
    if owner:
        categories = {
            s: {
                **{
                    k: {
                        "owner": owner["adjustments"][s][k],
                        "research": research["adjustments"][s][k],
                        "difference": research["adjustments"][s][k] - owner["adjustments"][s][k],
                    }
                    for k in COMPARABLE
                },
                "manual": {
                    "owner": owner["adjustments"][s]["manual"],
                    "research": None,
                    "comparable": False,
                },
            }
            for s in SIDES
        }
    e_stamp = edition.get("stamp") if edition else None
    o_stamp = owner.get("stamp") if owner else None
    notes = [APPLICATION_NOTE]
    if owner:
        notes.append(MANUAL_NOTE)
        if e_stamp is not None and o_stamp != e_stamp:
            notes.append(OWNER_BASELINE_NOTE)
    market = research["state"] == "B" or any(
        (st or "").startswith("mi") for st in (e_stamp, o_stamp)
    )
    if market:
        notes.append(MARKET_ANCHORED_NOTE)
    match, status, equal = baseline_match(research, edition)
    config_match, config_status = model_configuration(research, edition)
    if config_match is False and match is True:  # same stamp, different parameters
        match, status = False, "verified_mismatch"
    if research.get("identity") != "recorded":
        notes.append(UNVERIFIED_NOTE)
    elif match is not None and config_status == "edition_parameters_not_recorded":
        notes.append(CONFIGURATION_NOTE)
    return {
        "sides": per_side,
        "categories": categories,
        "baseline_matches_edition": match,
        "baseline_match_status": status,
        # what a verified match covers: the recorded stamp (State A: Goal Model version,
        # fixture and rounded goals; State B: the fit identity), not full configuration
        "identity_scope": "recorded_stamp" if match is not None else None,
        "model_configuration_match": config_match,
        "model_configuration_status": config_status,
        "starting_goals_equal": equal,
        "owner_baseline_matches_edition": (
            None if e_stamp is None or o_stamp is None else o_stamp == e_stamp
        ),
        "reviewable": bool(owner) or (edition is not None and edition.get("starting") is not None),
        "application_supported": False,
        "market_anchored": market,
        "notes": notes,
    }


def baseline_match(research: dict, edition: dict | None) -> tuple[bool | None, str, bool | None]:
    """``(baseline_matches_edition, baseline_match_status, starting_goals_equal)``.

    Conservative: ``True``/``False`` only when both identities are recorded (a verified
    match or mismatch); ``None`` whenever identity cannot be verified or a baseline is
    unavailable. Numerical equality never establishes identity; it is reported only as
    the separate descriptive ``starting_goals_equal`` (None unless both starting points
    exist)."""
    e_stamp = edition.get("stamp") if edition else None
    e_start = edition.get("starting") if edition else None
    r_start = research.get("starting")
    equal = None
    if e_start is not None and r_start is not None:
        equal = all(d2(r_start[s]) == d2(e_start[s]) for s in SIDES)
    if e_stamp is None or e_start is None:
        return None, "unknown", equal
    if research.get("identity") == "recorded" and research.get("stamp") is not None:
        same = research["stamp"] == e_stamp
        return same, "verified_match" if same else "verified_mismatch", equal
    if equal is None:
        return None, "unknown", None
    return None, ("unverified_numerically_equal" if equal
                  else "unverified_numerically_different"), equal  # fmt: skip


CONFIGURATION_STATUSES = (
    "verified_same_parameters",
    "verified_different_parameters",
    "edition_parameters_not_recorded",
    "research_parameters_not_recorded",
    "not_applicable",
    "unknown",
)


def model_configuration(research: dict, edition: dict | None) -> tuple[bool | None, str]:
    """``(model_configuration_match, model_configuration_status)`` for State A: whether
    the Goal Model **parameter hash** recorded with the research equals the edition's.
    True/False only when both hashes are recorded. Only editions published since
    CP9.7 Stage 2d record one (K-7: from the payloads actually used, and only when
    they agree); earlier editions never do, so a recorded-stamp match is never
    presented as a verified full model-configuration match. State B (a
    market fit, no Goal Model parameters) is not applicable."""
    if research.get("state") != "A":
        return None, "not_applicable"
    if not edition or edition.get("stamp") is None:
        return None, "unknown"
    if research.get("identity") != "recorded" or not research.get("model_params_hash"):
        return None, "research_parameters_not_recorded"
    if not edition.get("params_hash"):
        return None, "edition_parameters_not_recorded"
    same = research["model_params_hash"] == edition["params_hash"]
    return same, "verified_same_parameters" if same else "verified_different_parameters"


__all__ = [
    "APPLICATION_NOTE",
    "COMPARABLE",
    "CONFIGURATION_NOTE",
    "CONFIGURATION_STATUSES",
    "MATCH_STATUSES",
    "UNVERIFIED_NOTE",
    "baseline_match",
    "compare",
    "d2",
    "model_configuration",
    "owner_adjustments",
    "research_adjustments",
]
