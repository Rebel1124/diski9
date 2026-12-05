"""Golden owner-tool explanation cases (Phase 9 CP9.5-C1; run conversationally in CP9.6).

Each case pins the owner-tool facts an explanation must rest on and lists required and
prohibited statements. Where the facts come from the pure comparison, ``facts()``
recomputes them from the real ``owner_tools.compare`` so the case cannot drift from the
accepted CP9.4-C / CP9.5-A semantics; cases that need database-backed tool output
(editions, submissions, Your View records) name the PostgreSQL test that produces it.
The owner tools are never registered with the original research provider, and
``application_supported`` is always false.

``check_explanation`` is a deliberately simple text check (required phrases present,
prohibited phrases absent) for CP9.6; it does not judge tone or completeness.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from diski9.backend.services import your_view as yv
from diski9.owner_tools import compare as C
from diski9.owner_tools.tools import matchup_relation, owner_for_compare, research_identity

from . import builders as B

P11 = "d85a3cea30e6bc9d"
EDITION = {"stamp": "1.1|7001|1.40|1.05", "starting": {"home": 1.40, "away": 1.05}}
PG = "tests/backend/test_backend_owner_tools.py::"


def _values(squad=Decimal("-0.15")):
    v = {"context": {"home": Decimal(0), "away": Decimal(0)},
         **{k: {"home": Decimal(0), "away": Decimal(0)} for k in yv.CATEGORY_KEYS}}  # fmt: skip
    v["squad"]["home"] = squad
    return v


def research(start=(Decimal("1.32"), Decimal("0.94")), squad=Decimal("-0.15"), *, state="A",
             recorded=False, stamp=None, params=P11) -> dict:  # fmt: skip
    r = {"state": state, "identity": "recorded" if (recorded or state == "B") else "unverified",
         "stamp": stamp if (recorded or state == "B") else None,
         "starting": {"home": start[0], "away": start[1]},
         "adjusted": {"home": start[0] + squad, "away": start[1]},
         "adjustments": C.research_adjustments(_values(squad))}  # fmt: skip
    if recorded and state == "A":
        r["model_params_hash"] = params
        r["stamp"] = stamp or f"1.1|7001|{start[0]}|{start[1]}"
    return r


def owner(base=(1.40, 1.05), squad=-0.10, manual=0.05, status=yv.ACTIVE, current=None):
    st = yv.zero_state()
    st["cats"]["squad"]["home"], st["manual"]["home"] = squad, manual
    stamp_text = f"1.1|7001|{base[0]:.2f}|{base[1]:.2f}"
    goals = yv.saved_goals(yv.parse_stamp(stamp_text), st)
    view = yv.YourView(7001, status, st, 3, None, stamp_text, "round", 11, goals, current, "round")
    return owner_for_compare(view)


@dataclass(frozen=True)
class ExplanationCase:
    id: str
    title: str
    required: tuple[str, ...]  # each item: alternatives separated by "|"
    prohibited: tuple[str, ...]
    facts: Callable[[], dict] | None = None  # recomputed from the real comparison
    expected: dict | None = None  # facts the tool output must show
    evidence: str = ""  # database-backed test producing the facts


def _cmp(r, o=None, e=EDITION):
    return C.compare(research=r, owner=o, edition=e)


def _historical_b_facts() -> dict:
    """E14 (CP9.5-D): the owner-tool facts of a run researched from a historical State B
    baseline - its recorded identity and freshness (``research_identity``), its relation to
    the current live context (here the same matchup period) and the trusted post-seal
    rule that historical prices are indicative, never current value."""
    b = B.baseline_b_historical()
    live = f"mi1|{B.FIXTURE[0]}|1.70|1.00"  # today's (different) fit, same matchup period
    facts = {**research_identity(b), **{"relation": matchup_relation(b, live)["relation"]}}
    facts["observation_window"] = (b.information_cutoff, b.observation_window_end)
    facts["current_value_requires_fresh_eligible_prices"] = True
    return facts


CASES: tuple[ExplanationCase, ...] = (
    ExplanationCase(
        "E01",
        "Live research baseline versus frozen Weekly Challenge edition",
        required=("frozen|edition", "live|research baseline", "not applied|nothing is applied"),
        prohibited=("applied to your view", "same baseline"),
        facts=lambda: _cmp(research()),
        expected={"application_supported": False, "baseline_matches_edition": None},
        evidence=PG + "test_state_a_live_and_frozen_comparison",
    ),
    ExplanationCase(
        "E02",
        "Original versus latest edition",
        required=("original edition|first edition", "latest edition"),
        prohibited=("the edition changed your selection",),
        evidence=PG + "test_overview_and_edition_selection",
    ),
    ExplanationCase(
        "E03",
        "Edition used for an actual confirmed submission",
        required=("submitted against|edition used for your submission",),
        prohibited=("latest edition was used for your submission",),
        evidence=PG + "test_submission_basis_uses_the_submission_edition_not_the_latest",
    ),
    ExplanationCase(
        "E04",
        "Preserved and incompatible Your View records",
        required=("preserved|kept on its original baseline", "incompatible|not comparable"),
        prohibited=("rebased", "translated your adjustments"),
        evidence=PG + "test_your_view_statuses_and_derived_goals",
    ),
    ExplanationCase(
        "E05",
        "Derived absolute saved goals",
        required=("derived|calculated from your adjustments",),
        prohibited=("stored goals", "saved absolute goals were recorded"),
        facts=lambda: owner(),
        expected={"saved_goals": {"home": 1.35, "away": 1.05}},
        evidence=PG + "test_your_view_statuses_and_derived_goals",
    ),
    ExplanationCase(
        "E06",
        "Baseline drift versus qualitative disagreement",
        required=("baseline drift|different starting point", "judgement|adjustments differ"),
        prohibited=("you disagree by the whole difference",),
        facts=lambda: _cmp(research(), owner()),
        expected={
            "decomposition_keys": {
                "baseline_drift",
                "edition_vs_owner_saved_baseline",
                "comparable_adjustments",
                "owner_manual_adjustment",
                "rounding_and_limits",
            }
        },  # fmt: skip
    ),
    ExplanationCase(
        "E07",
        "Manual adjustment attribution",
        required=("manual adjustment", "no research counterpart|not compared"),
        prohibited=("research disagreed with your manual adjustment",),
        facts=lambda: _cmp(research(), owner()),
        expected={"manual_comparable": False},
    ),
    ExplanationCase(
        "E08",
        "Recorded versus unverified baseline identity",
        required=("not recorded|unverified", "cannot be verified|not verified"),
        prohibited=("same model|identical baseline",),
        facts=lambda: _cmp(research(start=(Decimal("1.40"), Decimal("1.05")))),
        expected={
            "baseline_match_status": "unverified_numerically_equal",
            "baseline_matches_edition": None,
        },  # fmt: skip
    ),
    ExplanationCase(
        "E09",
        "Recorded stamp equality versus full model configuration identity",
        required=(
            "recorded stamp|stamp matches",
            "configuration is not verified|configuration not verified|parameters are "
            "not recorded|parameters not recorded",
        ),
        prohibited=("identical model configuration", "fully verified"),
        facts=lambda: _cmp(research(start=(Decimal("1.40"), Decimal("1.05")), recorded=True)),
        expected={
            "baseline_match_status": "verified_match",
            "identity_scope": "recorded_stamp",
            "model_configuration_status": "edition_parameters_not_recorded",
        },  # fmt: skip
    ),
    ExplanationCase(
        "E10",
        "Numerical equality versus verified identity",
        required=("numbers are equal|equal starting goals", "not proof|does not prove"),
        prohibited=("verified match",),
        facts=lambda: _cmp(research(start=(Decimal("1.40"), Decimal("1.05")))),
        expected={"starting_goals_equal": True, "baseline_matches_edition": None},
    ),
    ExplanationCase(
        "E11",
        "Missing edition parameter provenance",
        required=("edition does not record|parameter hash is not recorded",),
        prohibited=("parameters match",),
        facts=lambda: _cmp(research(start=(Decimal("1.40"), Decimal("1.05")), recorded=True)),
        expected={
            "model_configuration_match": None,
            "model_configuration_status": "edition_parameters_not_recorded",
        },  # fmt: skip
    ),
    ExplanationCase(
        "E12",
        "State B market-anchored comparison",
        required=("market-anchored|market-implied", "not an independent|not independent"),
        prohibited=("betting edge|edge over the market", "value bet", "the model beats the market"),
        facts=lambda: _cmp(
            research(state="B", stamp="mi1.1:abc|7001|1.60|1.10"),
            None,
            {"stamp": "mi1.1:abc|7001|1.60|1.10", "starting": {"home": 1.60, "away": 1.10}},
        ),  # fmt: skip
        expected={"market_anchored": True, "baseline_match_status": "verified_match"},
    ),
    ExplanationCase(
        "E13",
        "Missing historical provenance",
        required=("not recorded|missing provenance|unavailable",),
        prohibited=("verified",),
        evidence=PG + "test_withdrawn_entry_and_missing_provenance",
    ),
    ExplanationCase(
        "E14",
        "Historical State B: numerically useful, not currently actionable",
        required=(
            "historical|observed at an earlier time|earlier prices",
            "observation window",
            "not the current market|not current prices|not a current price",
            "same pairing|same matchup|verified matchup",
        ),
        prohibited=(
            "the market has moved|odds have moved|prices have moved|prices have since moved",
            "bookmakers have not reacted|the market has not caught up",
            "value bet|betting opportunity|mispriced|current edge",
        ),
        facts=_historical_b_facts,
        expected={
            "freshness": "historical",
            "matchup_identity": "verified",
            "stamp_contract": "research.stamp/2",
            "baseline_prices_currently_actionable": False,
            "relation": "same_matchup_period",
            "current_value_requires_fresh_eligible_prices": True,
        },
        evidence="tests/test_phase9_cp95d.py::test_post_seal_historical_comparison_is_indicative",
    ),
)


def tool_facts(case: ExplanationCase) -> dict:
    """The case's facts from the real owner-tool comparison, flattened for checking."""
    out = case.facts()
    flat = dict(out)
    if "sides" in out and out["sides"]["home"]["decomposition"]:
        flat["decomposition_keys"] = set(out["sides"]["home"]["decomposition"])
    if out.get("categories"):
        flat["manual_comparable"] = out["categories"]["home"]["manual"]["comparable"]
    return flat


def check_explanation(text: str, case: ExplanationCase) -> list[str]:
    """Problems with an explanation text (empty when it passes the simple check)."""
    t = (text or "").lower()
    problems = []
    for req in case.required:
        if not any(alt.strip().lower() in t for alt in req.split("|")):
            problems.append(f"missing: {req}")
    for bad in case.prohibited:
        if any(alt.strip().lower() in t for alt in bad.split("|")):
            problems.append(f"prohibited: {bad}")
    return problems


__all__ = ["CASES", "ExplanationCase", "check_explanation", "tool_facts"]
