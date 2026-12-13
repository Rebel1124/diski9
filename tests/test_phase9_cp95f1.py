"""CP9.5-F1: structured research findings (P9-CP95F-F0, section 20).

Offline and deterministic. Covers the findings contract, typed descriptive statistics,
weather, coverage and adjustment alignment (including cross-team mechanisms), exposure
scanning of findings, the trusted current contract, revisions, historical seal
compatibility, versions and the methodology text. None of this measures model judgement
or research quality, which only authorised live evaluation (C2a) can assess."""

from __future__ import annotations

import copy
import json
import re
from datetime import timedelta

import pytest

from diski9.match_research import calculation, lifecycle, methodology, policy, sealing
from diski9.match_research.contracts import parse_proposal
from diski9.match_research.findings import MANDATORY_COVERAGE
from diski9.match_research.schema import output_schema
from diski9.match_research.validation import validate
from diski9.research_eval import builders as b
from diski9.research_eval import structured_examples as X

STATES = ("A", "B", "C")
# CP9.5-F1 versions (digests of the text and of the policy tables)
F1_METHODOLOGY = {"A": "42b35db55a9fe8d5", "B": "8b0809bf159480a6", "C": "65787850ec37e927"}
F1_POLICY = "014415ac9f495137"  # F1 refinement: revision departures flagged
CP95E_POLICY = "fb4f1e694e935760"
R7_METHODOLOGY = {"A": "52bee7278ccf100f", "B": "dea88f3c221cada1", "C": "eed08d23d970b813"}
R7_POLICY = "81ec885a49576778"  # C2a R7 refinement + R8 wind units (P9-C2A-R8-UNITS)
# P9-C2A-WEATHER (optional weather, findings /2) and P9-C2A-STATS (statistic recovery)
WEATHER_METHODOLOGY = {"A": "29582b5e4b3b1295", "B": "9660d5cfec905114", "C": "5ed1d5bf6db59d75"}
WEATHER_POLICY = "4db6a218caa4db52"
# CP9.5-C3-C: State A ratings guidance (A only) and ratings never an adjustment basis
C3_METHODOLOGY = {"A": "33af0cea3247ee40", "B": "9660d5cfec905114", "C": "5ed1d5bf6db59d75"}
C3_POLICY = "a7e3cd18947de2d6"  # C3-C review: narrowed ratings vocabulary
# CP9.7 Stage 2a (owner decision T-4): the shared sizing principle and the research
# balancing sentence (States A and B only; State C and the policy unchanged)
CP97_METHODOLOGY = {"A": "2305579eb7167e35", "B": "f3bab109812f1aba", "C": "5ed1d5bf6db59d75"}
A = b.context(b.baseline_a())
C = b.context(b.baseline_c())


def out(name="A", mutate=None, *, v1=False):
    raw, ctx, _ = X.case(name, v1=v1)
    if mutate:
        mutate(raw)
    return validate(raw, ctx)


def sf(raw):
    return raw["structured_findings"]


def profile(raw, pid):
    return next(p for p in sf(raw)["players"] if p["id"] == pid)


def cov(raw, factor, side):
    return next(c for c in sf(raw)["coverage"] if c["factor"] == factor and c["side"] == side)


def codes(o):
    return o.codes()


# ======================================================== complete synthetic outputs
@pytest.mark.parametrize("name", sorted(X.CASES))
def test_complete_outputs_are_accepted_in_every_case(name):
    raw, ctx, kind = X.case(name)
    o = validate(raw, ctx)
    assert o.kind == kind, o.reasons
    assert o.proposal.structured_findings is not None
    assert not [f for f in o.flags if f.code != "possible_market_exposure"]


@pytest.mark.parametrize("name", sorted(X.CASES))
def test_both_teams_profiled_with_statistics_matchups_weather_and_insights(name):
    raw, _, _ = X.case(name)
    f = sf(raw)
    assert {p["team"] for p in f["players"]} == {"home", "away"}
    assert any(s["derivation"] == "derived" for p in f["players"] for s in p["stats"])
    assert {m["inference"] for m in f["matchups"]} == {True, False}
    assert "weather" not in f and f["insights"]  # P9-C2A-WEATHER: findings /2
    keys = [(c["factor"], c["side"]) for c in f["coverage"]]
    assert sorted(keys) == sorted(MANDATORY_COVERAGE) and len(keys) == 16


def test_findings_never_change_the_calculation():
    raw, ctx, _ = X.case("A")
    with_findings = validate(raw, ctx).preview
    perturbed = copy.deepcopy(raw)
    profile(perturbed, "P2")["stats"][0]["value"] = "11"  # a reported, non-operand figure
    perturbed_preview = validate(perturbed, ctx).preview
    legacy = copy.deepcopy(raw)
    del legacy["structured_findings"]
    finals = calculation.finals(ctx.baseline.estimated_goals, parse_proposal(legacy).values())
    assert with_findings == perturbed_preview
    assert {s: p.final for s, p in finals.items()} == {
        s: p.final
        for s, p in calculation.finals(
            ctx.baseline.estimated_goals, parse_proposal(raw).values()
        ).items()
    }


def test_calculation_module_never_reads_structured_findings():
    import inspect

    assert "structured_findings" not in inspect.getsource(calculation)
    assert "findings" not in inspect.getsource(calculation)


def test_descriptive_statistics_are_permitted_in_state_c():
    raw, ctx, _ = X.case("C")
    o = validate(raw, ctx)
    assert o.kind == "qualitative_accepted"
    assert o.exposure is None or o.exposure["action"] == "none"
    stats = [s for p in o.proposal.structured_findings.players for s in p.stats]
    assert stats and all(s.metric in policy.STAT_METRICS for s in stats)


def test_state_c_still_rejects_numbers_while_keeping_statistics():
    def bad(raw):
        raw["categories"][1]["home"] = 0.0

    o = out("C", bad)
    assert o.kind == "proposal_rejected" and "numbers_in_state_c" in codes(o)


# ================================================================ trusted contract
def test_new_research_without_findings_is_invalid():
    raw, ctx, _ = X.case("A")
    del raw["structured_findings"]
    o = validate(raw, ctx)
    assert o.kind == "output_invalid"
    assert ("missing_field", "proposal.structured_findings") in {
        (r.code, r.where) for r in o.reasons
    }


def test_findings_requirement_cannot_be_disabled_by_the_output():
    raw, ctx, _ = X.case("A")
    del raw["structured_findings"]
    raw["policy_version"] = CP95E_POLICY  # an output cannot claim an older contract
    o = validate(raw, ctx)
    assert o.kind == "output_invalid" and "unknown_field" in codes(o)


def test_unknown_findings_mode_is_refused():
    raw, ctx, _ = X.case("A")
    with pytest.raises(ValueError):
        validate(raw, ctx, findings_mode="legacy")


def test_wrong_schema_identifier_is_invalid():
    def m(raw):
        sf(raw)["schema"] = "match_research.structured_findings/0"

    assert out("A", m).kind == "output_invalid"


def test_parsing_stored_records_keeps_findings_optional():
    legacy = b.proposal("A", findings=False)
    assert parse_proposal(legacy).structured_findings is None


# ============================================================ sealing compatibility
def test_absent_findings_are_omitted_from_the_canonical_form():
    from diski9.match_research.contracts import PROPOSAL_FIELDS

    legacy = b.proposal("A", findings=False)
    plain = sealing.plain(parse_proposal(legacy))
    # exactly the pre-CP9.5-F1 proposal shape, so legacy seals and revision chains that
    # are re-serialised after loading keep their digests
    assert set(plain) == set(PROPOSAL_FIELDS)


def test_present_findings_are_sealed_with_the_proposal():
    raw, _, _ = X.case("A")
    plain = sealing.plain(parse_proposal(raw))
    assert plain["structured_findings"]["schema"] == policy.FINDINGS_SCHEMA
    # statistic values are canonical text, never quantised to two places
    assert plain["structured_findings"]["players"][0]["stats"][2]["value"] == "0.643"


def test_round_trip_through_the_sealed_form_is_stable():
    raw, _, _ = X.case("B_fresh")
    once = sealing.plain(parse_proposal(raw))
    twice = sealing.plain(parse_proposal(json.loads(json.dumps(once))))
    assert once == twice


# ====================================================================== statistics
@pytest.mark.parametrize(
    ("change", "code"),
    [
        (lambda s: s.update(evidence_ids=[]), "stat_without_evidence"),
        (lambda s: s.update(unit="percent"), "stat_unit_mismatch"),
        (lambda s: s.update(metric="appearances", value="9.5"), "stat_not_whole"),
        (lambda s: s.update(value="5000"), "stat_out_of_range"),
        (lambda s: s.update(metric="temperature", unit="degrees_celsius"), "stat_wrong_container"),
        (
            lambda s: s.update(
                period={
                    "kind": "forecast_at_kickoff",
                    "season": None,
                    "competition": None,
                    "n": None,
                    "start": None,
                    "end": None,
                }
            ),
            "stat_period_mismatch",
        ),  # fmt: skip
        (lambda s: s.update(as_of="2026-12-20"), "stat_after_research_time"),
        (lambda s: s.update(scope="team"), "stat_scope_mismatch"),
        (lambda s: s.update(period=dict(X.season(), season="26/27")), "stat_period_invalid"),
        (lambda s: s.update(period=dict(X.season(), competition=None)), "stat_period_invalid"),
        (lambda s: s.update(operation="sum"), "stat_derivation_inconsistent"),
    ],
)
def test_invalid_profile_statistics_are_rejected(change, code):
    def m(raw):
        change(profile(raw, "P1")["stats"][0])

    o = out("A", m)
    assert code in codes(o), o.reasons


@pytest.mark.parametrize("value", ["NaN", "1e3", "0.1234", "", "12,5", "inf"])
def test_non_decimal_or_overprecise_values_are_structurally_invalid(value):
    def m(raw):
        profile(raw, "P1")["stats"][0]["value"] = value

    assert out("A", m).kind == "output_invalid"


def test_numeric_json_values_are_not_accepted_as_statistics():
    def m(raw):
        profile(raw, "P1")["stats"][0]["value"] = 9

    assert out("A", m).kind == "output_invalid"


@pytest.mark.parametrize(
    "label",
    ["implied probability", "fair odds", "expected goals", "EV", "edge", "price movement",
     "estimated goals", "win chance", "xG model"],
)  # fmt: skip
def test_other_metric_labels_cannot_introduce_model_or_market_quantities(label):
    def m(raw):
        sf(raw)["insights"][0]["stats"][0]["label"] = label

    assert "stat_prohibited_quantity" in codes(out("A", m))


def test_other_unit_needs_a_screened_label():
    def m(raw):
        s = sf(raw)["insights"][0]["stats"][0]
        s.update(unit="other_unit", unit_label=None)

    assert "stat_label_missing" in codes(out("A", m))

    def m2(raw):
        s = sf(raw)["insights"][0]["stats"][0]
        s.update(unit="other_unit", unit_label="odds")

    assert "stat_prohibited_quantity" in codes(out("A", m2))


def test_legitimate_other_metric_label_is_accepted():
    def m(raw):
        sf(raw)["insights"][0]["stats"][0]["label"] = "goals scored after the 75th minute"

    assert out("A", m).kind == "proposal_accepted"


def test_provider_xg_needs_a_statistics_provider_source():
    def ok(raw):
        profile(raw, "P1")["stats"].append(
            X._stat("P1.s4", "provider_xg", "7.4", "count", X.season(), ["s1"])
        )

    assert out("A", ok).kind == "proposal_accepted"

    def bad(raw):
        profile(raw, "P1")["stats"].append(
            X._stat("P1.s4", "provider_xg", "7.4", "count", X.season(), ["e1"])
        )

    assert "provider_xg_source" in codes(out("A", bad))


def test_statistic_must_cite_evidence_about_the_profiles_team():
    def m(raw):
        profile(raw, "P1")["stats"][0]["evidence_ids"] = ["s2"]  # away statistics

    assert "stat_wrong_team" in codes(out("A", m))


def test_football_statistic_cannot_rest_on_weather_evidence():
    def m(raw):
        profile(raw, "P1")["stats"][0]["evidence_ids"] = ["w1"]

    assert "stat_evidence_mismatch" in codes(out("A", m))


def test_statistic_citing_only_withheld_evidence_is_rejected():
    def m(raw):
        e = next(e for e in raw["evidence"] if e["id"] == "s1")
        e["sources"] = [b.source("https://oddschecker.com/x", "Odds site", "unknown")]

    o = out("A", m)
    assert "stat_evidence_excluded" in codes(o) or "profile_evidence_excluded" in codes(o)


# -------------------------------------------------------------- derived statistics
def test_derived_per_90_is_recomputed():
    assert out("A").kind == "proposal_accepted"

    def wrong(raw):
        profile(raw, "P1")["stats"][2]["value"] = "0.75"

    assert "stat_derivation_mismatch" in codes(out("A", wrong))


def test_derived_statistic_without_reported_operands_is_unverifiable():
    def missing(raw):
        profile(raw, "P1")["stats"][2]["derived_from"] = ["P1.s1", "P9.s9"]

    assert "stat_derivation_unverifiable" in codes(out("A", missing))

    def no_op(raw):
        profile(raw, "P1")["stats"][2]["operation"] = None

    assert "stat_derivation_unverifiable" in codes(out("A", no_op))

    def chained(raw):
        stats = profile(raw, "P1")["stats"]
        stats.append(X._stat("P1.s4", "goals", "0.643", "per_90", X.season(), ["s1"],
                             derivation="derived", operation="ratio",
                             derived_from=["P1.s3", "P1.s2"]))  # fmt: skip

    assert "stat_derivation_unverifiable" in codes(out("A", chained))


def test_derived_statistic_cannot_cite_new_evidence():
    def m(raw):
        profile(raw, "P1")["stats"][2]["evidence_ids"] = ["s1", "e1"]

    assert "stat_derivation_unverifiable" in codes(out("A", m))


def test_derived_operations_and_units():
    def pct(raw):
        stats = profile(raw, "P2")["stats"]
        stats.append(X._stat("P2.s2", "starts", "12", "count", X.season(), ["s1"]))
        stats.append(X._stat("P2.s3", "appearances", "15", "count", X.season(), ["s1"]))
        stats.append(X._stat("P2.s4", "other", "80", "percent", X.season(), ["s1"],
                             label="share of appearances started", derivation="derived",
                             operation="percentage", derived_from=["P2.s2", "P2.s3"]))  # fmt: skip

    assert out("A", pct).kind == "proposal_accepted"

    def pct_wrong_unit(raw):
        pct(raw)
        profile(raw, "P2")["stats"][-1]["unit"] = "ratio"

    assert "stat_unit_mismatch" in codes(out("A", pct_wrong_unit))


# ======================================================================== weather
# The /1 weather contract (P9-C2A-WEATHER keeps it for /1 records: replay and review)
def test_searched_but_unavailable_forecast_needs_no_evidence():
    def m(raw):
        w = sf(raw)["weather"]
        w.update(status="insufficient_evidence", measurements=[], evidence_ids=[],
                 retrieved_at=None, forecast_target=None, forecast_scope=None,
                 reported_conditions=None, forecast_issued_at=None,
                 note="no venue forecast published yet")  # fmt: skip
        c = cov(raw, "weather", "fixture")
        c.update(status="insufficient_evidence", evidence_ids=[], note="no forecast yet")

    assert out("A", m, v1=True).kind == "proposal_accepted"


@pytest.mark.parametrize("status", ["insufficient_evidence", "not_applicable", "not_investigated"])
def test_uninvestigated_weather_cannot_carry_measurements(status):
    def m(raw):
        sf(raw)["weather"].update(status=status, note="n")
        cov(raw, "weather", "fixture").update(status=status, evidence_ids=[], note="n")

    assert "weather_measurements_unsupported" in codes(out("A", m, v1=True))


def test_investigated_weather_needs_weather_evidence():
    def m(raw):
        sf(raw)["weather"]["evidence_ids"] = []
        sf(raw)["weather"]["measurements"] = []
        cov(raw, "weather", "fixture")["evidence_ids"] = []

    assert "weather_without_evidence" in codes(out("A", m, v1=True))

    def wrong_kind(raw):
        sf(raw)["weather"]["evidence_ids"] = ["e1"]
        sf(raw)["weather"]["measurements"] = []

    assert "weather_evidence_mismatch" in codes(out("A", wrong_kind, v1=True))


def test_weather_status_must_match_its_coverage_entry():
    def m(raw):
        cov(raw, "weather", "fixture")["status"] = "investigated_material"

    assert "weather_coverage_mismatch" in codes(out("A", m, v1=True))


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("kickoff_local", "2026-12-12T17:00:00+00:00", "weather_kickoff_mismatch"),
        ("kickoff_local", "2026-12-12T17:00:00", "weather_kickoff_invalid"),
        ("timezone", "Europe/London", "weather_timezone_mismatch"),
        ("timezone", "Mars/Olympus", "weather_timezone_invalid"),
        ("retrieved_at", None, "weather_incomplete"),
        ("forecast_scope", None, "weather_incomplete"),
    ],
)
def test_weather_venue_time_and_completeness(field, value, code):
    def m(raw):
        sf(raw)["weather"][field] = value

    assert code in codes(out("A", m, v1=True))


def test_forecast_target_must_include_kickoff():
    def m(raw):
        t = sf(raw)["weather"]["forecast_target"]
        t["start"] = (b.KICKOFF + timedelta(hours=1)).isoformat()
        t["end"] = (b.KICKOFF + timedelta(hours=2)).isoformat()

    assert "weather_target_mismatch" in codes(out("A", m, v1=True))


def test_daily_forecast_is_distinguished_and_accepted():
    def m(raw):
        w = sf(raw)["weather"]
        w["forecast_target"] = {"kind": "daily",
                                "start": (b.KICKOFF - timedelta(hours=15)).isoformat(),
                                "end": (b.KICKOFF + timedelta(hours=9)).isoformat()}  # fmt: skip
        w["forecast_scope"] = "city"

    assert out("A", m, v1=True).kind == "proposal_accepted"


def test_forecast_issued_after_retrieval_is_rejected():
    def m(raw):
        sf(raw)["weather"]["forecast_issued_at"] = b.ago(0.1)

    assert "weather_times_inconsistent" in codes(out("A", m, v1=True))


def test_weather_measurement_needs_weather_evidence():
    def m(raw):
        sf(raw)["weather"]["measurements"][0]["evidence_ids"] = ["e1"]

    assert "stat_evidence_mismatch" in codes(out("A", m, v1=True))


def test_weather_measurements_out_of_range():
    def m(raw):
        sf(raw)["weather"]["measurements"][1]["value"] = "140"

    assert "stat_out_of_range" in codes(out("A", m, v1=True))


# ======================================================================= coverage
def test_missing_or_duplicate_coverage_is_rejected():
    def missing(raw):
        sf(raw)["coverage"] = [c for c in sf(raw)["coverage"] if c["factor"] != "motivation"]

    assert "coverage_missing" in codes(out("A", missing))

    def duplicate(raw):
        sf(raw)["coverage"].append(copy.deepcopy(cov(raw, "venue_pitch", "fixture")))

    assert "coverage_duplicate" in codes(out("A", duplicate))


def test_already_reflected_is_not_available_in_state_c():
    def m(raw):
        cov(raw, "form_standings_h2h", "home")["status"] = "already_reflected"

    assert "already_reflected_in_state_c" in codes(out("C", m))


def test_coverage_status_rules():
    def side(raw):
        cov(raw, "venue_pitch", "fixture")["side"] = "home"

    assert "coverage_side_invalid" in codes(out("A", side))

    def ni_evidence(raw):
        cov(raw, "fitness_schedule", "away")["evidence_ids"] = ["e3"]

    assert "coverage_evidence_unexpected" in codes(out("A", ni_evidence))

    def ni_note(raw):
        cov(raw, "fitness_schedule", "away")["note"] = None

    assert "coverage_note_missing" in codes(out("A", ni_note))

    def material_no_ev(raw):
        cov(raw, "matchups", "fixture")["evidence_ids"] = []

    assert "coverage_without_evidence" in codes(out("A", material_no_ev))

    def wrong_team(raw):
        cov(raw, "availability", "home")["evidence_ids"] = ["e3"]

    assert "coverage_wrong_team" in codes(out("A", wrong_team))


def test_not_investigated_is_distinct_from_nothing_material_and_insufficient():
    statuses = {c["status"] for c in sf(X.case("A")[0])["coverage"]}
    assert {
        "not_investigated",
        "investigated_nothing_material",
        "insufficient_evidence",
    } <= statuses


# ===================================================== adjustment and coverage alignment
def test_effect_needs_investigated_material_coverage():
    def m(raw):
        cov(raw, "availability", "home")["status"] = "investigated_nothing_material"
        cov(raw, "key_players", "home").update(
            status="investigated_nothing_material", evidence_ids=[]
        )
        cov(raw, "availability", "away")["affects"] = []

    assert "effect_without_material_coverage" in codes(out("A", m))


def test_already_reflected_never_justifies_an_adjustment():
    def m(raw):
        cov(raw, "availability", "home")["status"] = "already_reflected"
        cov(raw, "key_players", "home").update(
            status="investigated_nothing_material", evidence_ids=[]
        )
        cov(raw, "availability", "away")["affects"] = []

    assert "effect_without_material_coverage" in codes(out("A", m))


def test_effect_evidence_must_be_cited_by_the_supporting_entry():
    def m(raw):
        cov(raw, "availability", "home")["evidence_ids"] = ["s1"]
        cov(raw, "key_players", "home")["evidence_ids"] = ["s1"]

    assert "effect_evidence_not_in_coverage" in codes(out("A", m))


def test_cross_team_mechanism_with_explicit_affects_is_accepted():
    o = out("A")
    eff = [f for c in o.proposal.categories for f in c.effects if "e3" in f.evidence_ids]
    assert eff and eff[0].side == "home" and o.kind == "proposal_accepted"


def test_cross_team_support_is_never_implied():
    def m(raw):
        cov(raw, "availability", "away")["affects"] = []  # default: own side only

    assert {"effect_without_material_coverage", "effect_evidence_not_in_coverage"} & codes(
        out("A", m)
    )


def test_cross_side_evidence_needs_an_own_side_anchor():
    # P9-C2A-R7-CONTRACT: correctly attributed opponent evidence may inform a comparative
    # team entry (informational flag); an entry with no evidence about its own side is
    # still rejected
    def comparative(raw):
        cov(raw, "availability", "away")["affects"] = []
        cov(raw, "availability", "home")["evidence_ids"] = ["e1", "e3"]

    o = out("A", comparative)
    assert "coverage_wrong_team" not in codes(o)
    assert "coverage_comparative_evidence" in o.flag_codes()

    def opponent_only(raw):
        cov(raw, "availability", "away")["affects"] = []
        cov(raw, "availability", "home")["evidence_ids"] = ["e3"]

    assert "coverage_wrong_team" in codes(out("A", opponent_only))


def test_immaterial_sibling_factor_or_other_team_does_not_block_an_adjustment():
    raw, ctx, _ = X.case("A")
    assert cov(raw, "expected_lineup", "home")["status"] == "investigated_nothing_material"
    assert cov(raw, "expected_lineup", "away")["status"] == "insufficient_evidence"
    assert validate(raw, ctx).kind == "proposal_accepted"


def test_not_investigated_requires_zero_with_insufficient_evidence():
    def nonzero_reason(raw):
        raw["categories"][2]["zero_reason_away"] = "immaterial"

    assert "not_investigated_requires_zero" in codes(out("A", nonzero_reason))


def test_state_b_undercompensation_is_recorded_as_material():
    o = out("B_fresh")
    assert o.kind == "proposal_accepted"
    assert {f.market_assessment for c in o.proposal.categories for f in c.effects} == {
        "undercompensated"
    }


def test_zero_reason_and_coverage_mismatches_are_flagged_not_rejected():
    def m(raw):
        raw["categories"][0]["zero_reason_away"] = "already_reflected"

    o = out("A", m)
    assert o.kind == "proposal_accepted" and "coverage_zero_reason_mismatch" in o.flag_codes()


def test_key_players_material_without_profile_is_flagged():
    def m(raw):
        sf(raw)["players"] = [p for p in sf(raw)["players"] if p["team"] == "home"]
        sf(raw)["matchups"][0]["evidence_ids"] = ["s2"]
        sf(raw)["matchups"][1]["premises"] = ["P1", "e3"]
        sf(raw)["insights"][1]["premises"] = ["P1", "I1"]

    o = out("A", m)
    assert o.kind == "proposal_accepted" and "key_players_without_profile" in o.flag_codes()


def test_state_c_direction_without_material_coverage_is_flagged():
    def m(raw):
        raw["categories"][2]["direction_home"] = "up"  # fitness: nothing material

    o = out("C", m)
    assert o.kind == "qualitative_accepted"
    assert "direction_without_material_coverage" in o.flag_codes()


# ================================================= profiles, matchups and insights
def test_material_claims_are_evidence_backed_and_inferences_name_premises():
    def profile_no_ev(raw):
        profile(raw, "P2")["evidence_ids"] = []

    assert "profile_without_evidence" in codes(out("A", profile_no_ev))

    def matchup_fact_no_ev(raw):
        sf(raw)["matchups"][0]["evidence_ids"] = []

    assert "matchup_without_evidence" in codes(out("A", matchup_fact_no_ev))

    def inference_no_premise(raw):
        sf(raw)["matchups"][1]["premises"] = []

    assert "inference_without_premises" in codes(out("A", inference_no_premise))

    def unknown_premise(raw):
        sf(raw)["insights"][1]["premises"] = ["Z9"]

    assert "unknown_premise" in codes(out("A", unknown_premise))

    def insight_no_ev(raw):
        sf(raw)["insights"][0]["evidence_ids"] = []

    assert "insight_without_evidence" in codes(out("A", insight_no_ev))

    def premises_on_fact(raw):
        sf(raw)["matchups"][0]["premises"] = ["P3"]

    assert "premises_without_inference" in codes(out("A", premises_on_fact))


def test_profile_evidence_must_concern_the_players_team():
    def m(raw):
        profile(raw, "P1")["evidence_ids"] = ["s2"]
        profile(raw, "P1")["stats"] = []

    assert "profile_wrong_team" in codes(out("A", m))


def test_unknown_evidence_reference_is_structurally_invalid():
    def m(raw):
        profile(raw, "P2")["evidence_ids"] = ["nope"]

    o = out("A", m)
    assert o.kind == "output_invalid" and "unknown_evidence_ref" in codes(o)


def test_identifiers_are_unique_and_distinct_from_evidence():
    def dup(raw):
        profile(raw, "P2")["id"] = "P1"

    assert "duplicate_finding_id" in codes(out("A", dup))

    def clash(raw):
        sf(raw)["insights"][0]["id"] = "e1"

    assert "duplicate_finding_id" in codes(out("A", clash))


def test_caps_are_bounds_not_quotas():
    def seven(raw):
        base = profile(raw, "P2")
        for i in range(5):
            p = copy.deepcopy(base)
            p["id"] = f"PX{i}"
            p["stats"] = []
            sf(raw)["players"].append(p)

    assert "findings_cap_exceeded" in codes(out("A", seven))

    def none(raw):
        sf(raw)["players"] = []
        cov(raw, "key_players", "home").update(
            status="insufficient_evidence", evidence_ids=[], note="no reliable player data found"
        )
        cov(raw, "key_players", "away").update(
            status="insufficient_evidence", evidence_ids=[], note="no reliable player data found"
        )
        sf(raw)["matchups"] = []
        sf(raw)["insights"] = [sf(raw)["insights"][0]]

    assert out("A", none).kind == "proposal_accepted"


# ============================================================== exposure scanning
def test_market_language_in_findings_is_scanned_like_other_text():
    def m(raw):
        profile(raw, "P3")["summary"] = "Looks overpriced after his transfer."

    a = out("A", m)
    assert a.kind == "proposal_rejected" and "market_ev_or_edge" in codes(a)
    c = out("C", m)
    assert c.kind == "proposal_rejected" and "market_ev_or_edge" in codes(c)


def test_invented_market_reaction_in_a_finding_is_rejected_in_state_b():
    def m(raw):
        sf(raw)["insights"][1]["insight"] = "Bookmakers have not reacted to the suspension."

    o = out("B_historical", m)
    assert o.kind == "proposal_rejected" and "market_movement_justification" in codes(o)


@pytest.mark.parametrize("name", ["C", "A", "B_fresh"])
def test_legitimate_statistics_and_weather_are_not_exposure_hits(name):
    o = out(name)
    assert o.exposure is None or o.exposure["action"] == "none"


# ====================================================================== revisions
def _sealed(raw, ctx):
    from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
    from diski9.match_research.provider import FakeProvider

    svc = lifecycle.ResearchService(lifecycle.InMemoryRepository())
    fix = FixtureRef(b.FIXTURE[0], 39, "Synthetic League", b.FIXTURE[1], b.FIXTURE[2],
                     b.KICKOFF, "Harbour Stadium")  # fmt: skip
    inp = build_research_input(fix, ctx.baseline, b.AS_OF, freshness=Freshness(b.CUTOFF_A, None))
    run = svc.start(user_id="owner", assistant="lucy", origin="voice", context=ctx,
                    research_input=inp, provider={"provider": "fake", "model": "fake"},
                    requested_at=b.AS_OF)  # fmt: skip
    done = svc.execute(run.id, FakeProvider(raw), completed_at=b.AS_OF + timedelta(seconds=80))
    return svc, done


def _revise(svc, run, raw):
    from datetime import UTC, datetime

    return svc.propose_revision(run.id, raw, reason="refined", proposed_by_kind="user",
                                proposed_by="owner",
                                at=datetime(2026, 12, 11, 13, 0, tzinfo=UTC))  # fmt: skip


@pytest.fixture
def sealed_a():
    raw, ctx, _ = X.case("A")
    svc, run = _sealed(raw, ctx)
    return svc, run, raw


def test_new_research_seals_its_structured_findings(sealed_a):
    svc, run, _ = sealed_a
    assert run.status == "succeeded"
    assert run.record["proposal"]["structured_findings"]["schema"] == policy.FINDINGS_SCHEMA
    assert run.record["policy_version"] == policy.POLICY_VERSION
    assert svc.verify(run.id) == []


def test_revision_may_omit_or_repeat_findings_unchanged(sealed_a):
    svc, run, raw = sealed_a
    omitted = copy.deepcopy(raw)
    del omitted["structured_findings"]
    rev = _revise(svc, run, omitted)
    assert "structured_findings" not in rev.content["proposal"]
    repeat = copy.deepcopy(raw)
    rev2 = _revise(svc, run, repeat)
    assert "structured_findings" not in rev2.content["proposal"]  # not sealed again
    assert svc.verify(run.id) == []


def test_revision_cannot_change_findings(sealed_a):
    from diski9.match_research.lifecycle import RevisionRejected

    svc, run, raw = sealed_a
    changed = copy.deepcopy(raw)
    profile(changed, "P2")["summary"] = "Different summary."
    with pytest.raises(RevisionRejected) as e:
        _revise(svc, run, changed)
    assert "structured_findings_in_revision" in e.value.outcome.codes()


def _revision_outcome(name, edit):
    """Validate a revision of a sealed example in revision mode (to inspect its flags)."""
    raw, ctx, _ = X.case(name)
    rev = copy.deepcopy(raw)
    del rev["structured_findings"]
    edit(rev)
    original = parse_proposal(raw).structured_findings
    return validate(rev, ctx, findings_mode="revision", findings_reference=original)


def _lineup_reassessment(rev):
    # the original coverage records home expected line-up as investigated, nothing
    # material (e2); a revision reassesses that same evidence as a small effect
    rev["categories"][1]["home"] = -0.10
    rev["categories"][1]["effects"].append(b.effect("home", -0.05, "lineup_change", ["e2"]))


def _form_reassessment(rev):
    # State B: the original records home form as already reflected (f1); a revision
    # reassesses the same evidence as an overcompensation by the market
    c = rev["categories"][0]
    c.update(home=-0.05, direction_home="down", zero_reason_home=None)
    c["effects"] = [b.effect("home", -0.05, "form_trend", ["f1"],
                             market_assessment="overcompensated",
                             market_rationale="The market-implied baseline may overweight a "
                             "short winning run.")]  # fmt: skip


def test_revision_reassessing_nothing_material_coverage_is_permitted_and_flagged(sealed_a):
    svc, run, raw = sealed_a
    rev = copy.deepcopy(raw)
    del rev["structured_findings"]
    _lineup_reassessment(rev)
    assert _revise(svc, run, rev).seq == 1  # not blocked by the original coverage
    o = _revision_outcome("A", _lineup_reassessment)
    assert o.kind == "proposal_accepted"
    assert "revision_departs_from_original_coverage" in o.flag_codes()
    assert svc.verify(run.id) == []


def test_revision_reassessing_already_reflected_coverage_in_state_b():
    raw, ctx, _ = X.case("B_fresh")
    svc, run = _sealed(raw, ctx)
    rev = copy.deepcopy(raw)
    del rev["structured_findings"]
    _form_reassessment(rev)
    assert _revise(svc, run, rev).seq == 1
    o = _revision_outcome("B_fresh", _form_reassessment)
    assert o.kind == "proposal_accepted"
    assert "revision_departs_from_original_coverage" in o.flag_codes()


def test_revision_reducing_withdrawing_or_replacing_an_adjustment(sealed_a):
    svc, run, raw = sealed_a

    def reduce_and_withdraw(rev):
        squad = rev["categories"][1]
        squad["home"] = -0.10
        squad["effects"] = [dict(squad["effects"][0], value=-0.10)]

    rev = copy.deepcopy(raw)
    del rev["structured_findings"]
    reduce_and_withdraw(rev)
    assert _revise(svc, run, rev).seq == 1
    o = _revision_outcome("A", reduce_and_withdraw)
    assert o.kind == "proposal_accepted"
    assert "revision_departs_from_original_coverage" not in o.flag_codes()

    def replace_all(rev):
        squad = rev["categories"][1]
        squad.update(home=0.0, direction_home="none", zero_reason_home="too_uncertain")
        squad["effects"] = []

    assert _revision_outcome("A", replace_all).kind == "proposal_accepted"


def test_existing_revision_safeguards_still_reject():
    def reflected_evidence(rev):  # State A may not adjust on reflected evidence
        c = rev["categories"][3]
        c.update(home=0.05, direction_home="up", zero_reason_home=None)
        c["effects"] = [b.effect("home", 0.05, "style_matchup", ["s2"])]

    o = _revision_outcome("A", reflected_evidence)
    assert o.kind == "proposal_rejected" and "reflected_evidence_used" in o.codes()

    def wrong_direction(rev):
        rev["categories"][1]["away"] = -0.05
        rev["categories"][1]["zero_reason_away"] = None
        rev["categories"][1]["effects"].append(b.effect("away", -0.05, "availability_quality",
                                                        ["e3"]))  # fmt: skip

    assert "direction_mismatch" in _revision_outcome("A", wrong_direction).codes()


def test_revision_of_a_run_sealed_without_findings_is_unrestricted_by_coverage():
    import dataclasses

    raw, ctx, _ = X.case("A")
    svc, run = _sealed(raw, ctx)
    run.outcome = dataclasses.replace(
        run.outcome,
        proposal=dataclasses.replace(run.outcome.proposal, structured_findings=None),
    )
    svc.repo.update(run)
    rev = copy.deepcopy(raw)
    del rev["structured_findings"]
    _lineup_reassessment(rev)
    assert _revise(svc, run, rev).seq == 1


def test_findings_are_never_added_to_a_run_sealed_without_them():
    from diski9.match_research.lifecycle import RevisionRejected

    raw, ctx, _ = X.case("A")
    svc, run = _sealed(raw, ctx)
    # simulate a run sealed before CP9.5-F1: no original findings to compare with
    run.outcome = run.outcome.__class__(
        run.outcome.kind, run.outcome.reasons, run.outcome.flags,
        __import__("dataclasses").replace(run.outcome.proposal, structured_findings=None),
        run.outcome.findings,
    )  # fmt: skip
    svc.repo.update(run)
    with pytest.raises(RevisionRejected) as e:
        _revise(svc, run, copy.deepcopy(raw))
    assert "structured_findings_in_revision" in e.value.outcome.codes()


# ======================================================================== schema
@pytest.mark.parametrize("state", STATES)
def test_provider_schema_requires_structured_findings(state):
    s = output_schema(state)
    assert "structured_findings" in s["required"]
    f = s["properties"]["structured_findings"]
    assert f["additionalProperties"] is False and set(f["required"]) == set(f["properties"])
    cov_status = f["properties"]["coverage"]["items"]["properties"]["status"]["enum"]
    assert ("already_reflected" in cov_status) == (state != "C")
    assert f["properties"]["coverage"]["minItems"] == len(MANDATORY_COVERAGE)
    stat = f["properties"]["players"]["items"]["properties"]["stats"]["items"]
    assert stat["properties"]["value"] == {"type": "string"}
    metrics = set(stat["properties"]["metric"]["enum"])
    assert not {"odds", "probability", "fair_odds", "ev", "edge", "estimated_goals"} & metrics


def test_schema_and_parser_share_the_findings_fields():
    from diski9.match_research import findings as fd

    f = output_schema("A")["properties"]["structured_findings"]
    assert set(f["properties"]) == set(fd.FINDINGS_FIELDS)
    p = f["properties"]
    assert set(p["players"]["items"]["properties"]) == set(fd.PROFILE_FIELDS)
    assert set(p["matchups"]["items"]["properties"]) == set(fd.MATCHUP_FIELDS)
    assert "weather" not in p  # P9-C2A-WEATHER: no structured weather section in /2
    assert set(p["insights"]["items"]["properties"]) == set(fd.INSIGHT_FIELDS)
    assert set(p["coverage"]["items"]["properties"]) == set(fd.COVERAGE_FIELDS)
    stat = p["players"]["items"]["properties"]["stats"]["items"]
    assert set(stat["properties"]) == set(fd.STAT_FIELDS)
    assert set(stat["properties"]["period"]["properties"]) == set(fd.PERIOD_FIELDS)


# ======================================================================= versions
def test_versions_are_pinned():
    # P9-C2A-WEATHER: optional weather changed the policy and the methodology text
    # CP9.7 Stage 2a: the methodology text changed again for States A and B only
    assert {s: lifecycle.methodology_version(s) for s in STATES} == CP97_METHODOLOGY
    assert all(CP97_METHODOLOGY[s] != C3_METHODOLOGY[s] for s in "AB")
    assert CP97_METHODOLOGY["C"] == C3_METHODOLOGY["C"]  # State C stays qualitative
    assert policy.POLICY_VERSION == C3_POLICY  # the policy (bands, rules) is unchanged
    # only State A's methodology changed in C3-C
    assert {s: WEATHER_METHODOLOGY[s] for s in "BC"} == {s: C3_METHODOLOGY[s] for s in "BC"}
    assert policy.POLICY_VERSION not in (CP95E_POLICY, F1_POLICY, R7_POLICY)
    assert all(lifecycle.methodology_version(s) not in (F1_METHODOLOGY[s], R7_METHODOLOGY[s])
               for s in STATES)  # fmt: skip


def test_policy_version_depends_on_the_findings_rules(monkeypatch):
    before = policy._version()
    monkeypatch.setitem(policy.CP95F_RULES, "required", False)
    assert policy._version() != before


def test_old_research_is_refused_for_reuse_after_the_contract_change():
    # CP9.5-E research carries the CP9.5-E methodology and policy: both differ now
    from diski9.research_service import reuse

    src = __import__("inspect").getsource(reuse)
    assert '"methodology_changed"' in src and '"policy_changed"' in src
    assert all(lifecycle.methodology_version(s) != v for s, v in
               {"A": "bcf46e0285ed6500", "B": "35bc53520265ba06",
                "C": "39c6105e71c811cd"}.items())  # fmt: skip


# ==================================================================== methodology
@pytest.mark.parametrize("state", STATES)
def test_methodology_carries_findings_and_statistics_guidance(state):
    t = methodology.methodology_text(state)
    assert methodology.STRUCTURED_FINDINGS_GUIDANCE in t
    assert methodology.STATISTICS_GUIDANCE in t
    assert "not Diski 9 estimated goals" in t
    assert "omit rather than estimate" in t
    assert "structured_findings.weather" not in t and "structured_findings.coverage" in t


def test_state_c_methodology_has_no_numerical_or_incorporation_guidance():
    c = methodology.methodology_text("C")
    assert "already_reflected" not in c
    assert "Only investigated_material coverage supports an adjustment" not in c
    assert not re.search(r"\b\d\.\d\d\b", c), re.findall(r"\b\d\.\d\d\b", c)
    assert "limit" not in methodology.coverage_guidance("C")


@pytest.mark.parametrize("state", STATES)
def test_instructions_fit_the_existing_input_budget(state):
    from diski9.research_providers.openai_responses import INVESTIGATION

    assert len(methodology.methodology_text(state)) < INVESTIGATION.max_input_chars // 4


def test_provider_limits_are_the_accepted_candidate_d_limits():
    """CP9.5-C2a Candidate D (owner-approved): 12 tool calls, 20,000 output tokens
    including reasoning, 600 s; search context and the fact-check unchanged."""
    from diski9.research_providers.openai_responses import FACT_CHECK, INVESTIGATION

    assert (INVESTIGATION.max_tool_calls, INVESTIGATION.max_output_tokens,
            INVESTIGATION.deadline_s, INVESTIGATION.search_context_size) == (12, 20_000, 600.0,
                                                                            "medium")  # fmt: skip
    assert (FACT_CHECK.max_tool_calls, FACT_CHECK.max_output_tokens) == (3, 1500)


# ============================================================ output-size estimate
@pytest.mark.parametrize("name", sorted(X.CASES))
def test_complete_output_size_is_estimated_not_claimed(name):
    """Visible-output size of a complete structured output (about 4 characters per
    token for English JSON). An estimate for the F1 report, not provider consumption."""
    raw, _, _ = X.case(name)
    compact = len(json.dumps(raw, separators=(",", ":")))
    findings = len(json.dumps(sf(raw), separators=(",", ":")))
    assert 10_000 < compact < 20_000 and 6_000 < findings < 12_000


# ===================================================== team evidence attribution
def _add_evidence(raw, item):
    raw["evidence"].append(item)


def _h2h():
    return b.evidence("h1", "Harbour City won three of the last five meetings with Ridgeway "
                      "Rovers.", team="both", claim_type="results_standings_h2h",
                      categories=["context"], event_key="h2h:recent",
                      baseline_incorporation="reflected",
                      incorporation_basis="past meetings are in the results",
                      impact_confidence="low")  # fmt: skip


def test_head_to_head_evidence_supports_both_teams_coverage():
    def m(raw):
        _add_evidence(raw, _h2h())
        cov(raw, "form_standings_h2h", "away").update(status="investigated_material",
                                                      evidence_ids=["h1"], note=None)  # fmt: skip
        cov(raw, "form_standings_h2h", "home")["evidence_ids"] = ["f1", "h1"]

    assert out("A", m).kind == "proposal_accepted"


def test_comparative_team_statistic_from_shared_evidence():
    def m(raw):
        _add_evidence(raw, _h2h())
        sf(raw)["insights"].append(
            {"id": "I3", "topic": "head-to-head",
             "insight": "The home side has the better recent record in this fixture.",
             "basis": "evidence", "evidence_ids": ["h1"], "premises": [],
             "stats": [X._stat("I3.s1", "wins", "3", "count", X.last_n(5), ["h1"],
                               scope="fixture")],
             "related_categories": ["context"]})  # fmt: skip

    assert out("A", m).kind == "proposal_accepted"


def test_matchups_may_cite_evidence_about_either_team():
    def m(raw):
        sf(raw)["matchups"][0]["evidence_ids"] = ["s1", "s2"]

    assert out("A", m).kind == "proposal_accepted"


def test_evidence_about_both_teams_or_neither_team_is_accepted_where_appropriate():
    def m(raw):
        _add_evidence(raw, b.evidence(
            "v1", "League confirms the match is played on the venue's natural grass pitch.",
            team="neither", claim_type="conditions", categories=["conditions"],
            event_key="venue:pitch", impact_confidence="low"))  # fmt: skip
        cov(raw, "venue_pitch", "fixture").update(
            status="investigated_material", evidence_ids=["v1"]
        )
        profile(raw, "P2")["evidence_ids"] = ["s1", "v1"]  # league item, no team attribution

    assert out("A", m).kind == "proposal_accepted"


def test_shared_weather_and_fixture_conditions_use_fixture_entries():
    raw, ctx, _ = X.case("C", v1=True)  # the /1 weather coverage item
    assert cov(raw, "weather", "fixture")["evidence_ids"] == ["w1"]
    assert next(e for e in raw["evidence"] if e["id"] == "w1")["team"] == "both"
    assert validate(raw, ctx).kind == "qualitative_accepted"


def test_unrelated_team_evidence_is_never_attributed_to_the_wrong_team():
    def coverage_mix(raw):
        cov(raw, "key_players", "home")["evidence_ids"] = ["s1", "s2"]

    # P9-C2A-R7-CONTRACT: comparative coverage keeps each item's attribution (flagged)
    o = out("A", coverage_mix)
    assert "coverage_wrong_team" not in codes(o)
    assert "coverage_comparative_evidence" in o.flag_codes()

    def coverage_opponent_only(raw):
        cov(raw, "key_players", "home")["evidence_ids"] = ["s2"]

    assert "coverage_wrong_team" in codes(out("A", coverage_opponent_only))

    def profile_mix(raw):
        profile(raw, "P2")["evidence_ids"] = ["s1", "s2"]

    assert "profile_wrong_team" in codes(out("A", profile_mix))
