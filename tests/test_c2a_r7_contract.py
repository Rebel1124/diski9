"""CP9.5-C2a R7 contract refinement (P9-C2A-R7-CONTRACT).

Offline and deterministic. Owner-approved after the R7 review:

* weather timing: the forecast issue time is source information (unknown allowed; after the
  research time it cannot support a material finding or an adjustment); the weather
  ``retrieved_at`` is a model-reported diagnostic that never rejects live research; weather
  evidence with an unknown issue time is capped at Small. Runs without application-observed
  provider timing (legacy and test providers) keep the earlier rules unchanged;
* comparative coverage: a team entry may also cite correctly attributed opponent evidence
  (informational flag) provided at least one cited usable item concerns its own side;
* partial incorporation: ``partially_reflected`` needs a basis, is capped at Small and does
  not raise the date-contradiction flag.

None of this measures research quality."""

from __future__ import annotations

import copy
from datetime import timedelta

from diski9.match_research import policy
from diski9.match_research.contracts import INCORPORATION
from diski9.match_research.provider import ObservedTiming
from diski9.match_research.schema import output_schema
from diski9.match_research.validation import validate
from diski9.research_eval import structured_examples as X


def _case(mutate=None, *, live=True):
    # the R7 weather contract is the /1 findings contract, kept for /1 records
    # (P9-C2A-WEATHER); the /2 weather rules are tested in test_c2a_weather_optional.py
    raw, ctx, _ = X.case("A", v1=True)
    if mutate:
        mutate(raw)
    observed = None
    if live:
        start = ctx.as_of + timedelta(seconds=1)
        observed = ObservedTiming(start, start + timedelta(minutes=3))
    return validate(raw, ctx, observed=observed), raw, ctx


def _w(raw):
    return raw["structured_findings"]["weather"]


def _cov(raw, factor, side):
    sf = raw["structured_findings"]
    return next(c for c in sf["coverage"] if c["factor"] == factor and c["side"] == side)


def _ev(raw, eid):
    return next(e for e in raw["evidence"] if e["id"] == eid)


def _iso(t):
    return t.isoformat()


def _material_weather_effect(raw, value="0.05"):
    """Turn the example's weather into a material finding with a home conditions effect
    supported by the forecast w1 (everything else unchanged)."""
    _w(raw)["status"] = "investigated_material"
    _cov(raw, "weather", "fixture")["status"] = "investigated_material"
    cat = next(c for c in raw["categories"] if c["key"] == "conditions")
    template = copy.deepcopy(
        next(c for c in raw["categories"] if c["key"] == "squad")["effects"][0]
    )
    template.update(side="home", value=value, mechanism="weather_pitch", evidence_ids=["w1"])
    cat.update(home=value, direction_home="up", zero_reason_home=None, effects=[template])


def test_baseline_example_is_accepted_live_and_legacy():
    for live in (True, False):
        o, _, _ = _case(live=live)
        assert o.kind == "proposal_accepted", (live, o.reasons)


# ------------------------------------------------------------------ weather (W1-W7)
def test_w1_live_retrieval_after_the_research_time_is_not_rejected():
    # R7 shape: the model reports a retrieval 54 s after as_of, inside the request window
    _, _, ctx = _case()
    o, _, _ = _case(lambda r: _w(r).update(retrieved_at=_iso(ctx.as_of + timedelta(seconds=54))))
    assert o.kind == "proposal_accepted", o.reasons
    assert "weather_after_research_time" not in o.codes()
    assert "weather_retrieved_at_outside_request_window" not in o.flag_codes()


def test_w1_live_implausible_retrieval_time_is_flagged_not_rejected():
    o, _, ctx = _case()
    far = _iso(ctx.as_of + timedelta(days=5))
    o, _, _ = _case(lambda r: _w(r).update(retrieved_at=far))
    assert o.kind == "proposal_accepted", o.reasons
    assert "weather_retrieved_at_outside_request_window" in o.flag_codes()


def test_w2_live_unknown_retrieval_time_is_disclosed_not_rejected():
    o, _, _ = _case(lambda r: _w(r).update(retrieved_at=None))
    assert o.kind == "proposal_accepted", o.reasons
    assert "weather_retrieval_time_unknown" in o.flag_codes()
    assert "weather_incomplete" not in o.codes()


def test_w2_other_weather_fields_stay_required():
    o, _, _ = _case(lambda r: _w(r).update(reported_conditions=None))
    assert "weather_incomplete" in o.codes()


def test_w3_post_cutoff_forecast_is_context_only():
    _, _, ctx = _case()
    late = _iso(ctx.as_of + timedelta(seconds=30))

    def nothing_material(raw):
        _w(raw).update(forecast_issued_at=late, retrieved_at=late)

    o, _, _ = _case(nothing_material)
    assert o.kind == "proposal_accepted", o.reasons
    assert "weather_issued_after_research_time" in o.flag_codes()

    def material(raw):
        _material_weather_effect(raw)
        _w(raw).update(forecast_issued_at=late, retrieved_at=late)

    o, _, _ = _case(material)
    assert o.kind == "proposal_rejected"
    assert "weather_effect_inadmissible" in o.codes()


def test_w3_post_cutoff_forecast_cannot_support_an_effect_even_if_not_marked_material():
    _, _, ctx = _case()
    late = _iso(ctx.as_of + timedelta(seconds=30))

    def m(raw):
        _material_weather_effect(raw)
        _w(raw).update(forecast_issued_at=late)

    o, _, _ = _case(m)
    assert any(r.code.startswith("weather_effect_inadmissible") for r in o.reasons)


def test_w4_issue_after_reported_retrieval_is_flagged_live():
    _, _, ctx = _case()

    def m(raw):
        _w(raw).update(forecast_issued_at=_iso(ctx.as_of - timedelta(hours=1)),
                       retrieved_at=_iso(ctx.as_of - timedelta(hours=2)))  # fmt: skip

    o, _, _ = _case(m)
    assert o.kind == "proposal_accepted", o.reasons
    assert "weather_times_inconsistent" in o.flag_codes()


def test_w5_admissible_weather_effect_is_accepted_and_unknown_issue_time_caps_at_small():
    o, _, _ = _case(_material_weather_effect)
    assert o.kind == "proposal_accepted", o.reasons

    def above_small(raw):
        _material_weather_effect(raw, value="0.30")
        _w(raw)["forecast_issued_at"] = None

    o, _, _ = _case(above_small)
    assert o.kind == "proposal_rejected"
    assert any("weather forecast issue time unknown" in r.text for r in o.reasons), o.reasons


def test_w6_honest_weather_gap_is_accepted():
    def gap(raw):
        w = _w(raw)
        w.update(status="insufficient_evidence", note="No reliable venue forecast was found.",
                 measurements=[], evidence_ids=[], retrieved_at=None,
                 forecast_issued_at=None)  # fmt: skip
        c = _cov(raw, "weather", "fixture")
        c.update(status="insufficient_evidence", evidence_ids=[], note="No reliable forecast.")

    o, _, _ = _case(gap)
    assert o.kind == "proposal_accepted", o.reasons


def test_w7_legacy_runs_without_observed_timing_keep_the_earlier_rules():
    _, _, ctx = _case()
    late = _iso(ctx.as_of + timedelta(seconds=54))
    o, _, _ = _case(lambda r: _w(r).update(retrieved_at=late), live=False)
    assert "weather_after_research_time" in o.codes()
    o, _, _ = _case(lambda r: _w(r).update(retrieved_at=None), live=False)
    assert "weather_incomplete" in o.codes()


# ------------------------------------------------------------- comparative coverage
def test_comparative_coverage_keeps_attribution_and_is_informational():
    def m(raw):
        _cov(raw, "availability", "away")["affects"] = []
        _cov(raw, "availability", "home")["evidence_ids"] = ["e1", "e3"]

    o, raw, _ = _case(m)
    assert o.kind == "proposal_accepted", o.reasons
    assert "coverage_comparative_evidence" in o.flag_codes()
    assert (_ev(raw, "e1")["team"], _ev(raw, "e3")["team"]) == ("home", "away")


def test_coverage_without_own_side_evidence_is_still_rejected():
    def m(raw):
        _cov(raw, "availability", "away")["affects"] = []
        _cov(raw, "availability", "home")["evidence_ids"] = ["e3"]

    o, _, _ = _case(m)
    assert "coverage_wrong_team" in o.codes()


def test_comparative_coverage_does_not_relax_effect_alignment():
    def m(raw):
        # the home effect cites evidence that no material squad coverage entry cites
        cat = next(c for c in raw["categories"] if c["key"] == "squad")
        cat["effects"][0]["evidence_ids"] = ["e2"]

    o, _, _ = _case(m)
    assert o.kind == "proposal_rejected"


# ------------------------------------------------------------- partial incorporation
def test_partially_reflected_is_a_schema_value():
    assert "partially_reflected" in INCORPORATION
    enum = output_schema("A")["properties"]["evidence"]["items"]["properties"][
        "baseline_incorporation"
    ]["enum"]
    assert "partially_reflected" in enum


def test_partially_reflected_needs_a_basis():
    def m(raw):
        _ev(raw, "e1").update(baseline_incorporation="partially_reflected",
                              incorporation_basis="")  # fmt: skip

    o, _, _ = _case(m)
    assert "incorporation_basis_missing" in o.codes()


def test_partially_reflected_with_basis_supports_a_small_effect_without_the_date_flag():
    def m(raw):
        _ev(raw, "e1").update(
            baseline_incorporation="partially_reflected",
            incorporation_basis="Reflected: the result; incremental: the rest it creates.",
        )

    o, _, _ = _case(m)
    assert o.kind == "proposal_accepted", o.reasons
    assert "incorporation_contrary_to_dates" not in o.flag_codes()


def test_partially_reflected_is_capped_at_small():
    def m(raw):
        _ev(raw, "e1").update(
            baseline_incorporation="partially_reflected",
            incorporation_basis="Reflected: the result; incremental: the rest it creates.",
            impact_confidence="high",
        )
        cat = next(c for c in raw["categories"] if c["key"] == "squad")
        cat["effects"][0]["value"] = "-0.40"
        cat["home"] = "-0.30"

    o, _, _ = _case(m)
    assert o.kind == "proposal_rejected"
    assert any("baseline incorporation partial" in r.text for r in o.reasons), o.reasons


def test_policy_identity_includes_the_r7_rules():
    before = policy._version()
    saved = dict(policy.C2A_R7_RULES)
    try:
        policy.C2A_R7_RULES["weather_cap"] = "changed"
        assert policy._version() != before
    finally:
        policy.C2A_R7_RULES.clear()
        policy.C2A_R7_RULES.update(saved)


# ------------------------------------------------------------------ offline replay
def _synthetic_report(tmp_path, mutate=None):
    """A C2a-report-shaped file sealing a synthetic proposal (fixture and baseline from
    the structured examples; grounding consulting every cited source)."""
    import hashlib
    import json

    from diski9.match_research import sealing
    from diski9.match_research.grounding import Grounding, normalise_url

    raw, ctx, _ = X.case("A")
    if mutate:
        mutate(raw)
    urls = sorted({normalise_url(s["url"]) for e in raw["evidence"] for s in e["sources"]})
    g = Grounding("reported", 1, tuple(urls))
    start = ctx.as_of + timedelta(seconds=1)
    rec = {
        "run_id": "synthetic",
        "fixture_id": ctx.fixture_id,
        "kickoff_at": ctx.kickoff_at.isoformat(),
        "as_of": ctx.as_of.isoformat(),
        "baseline": json.loads(json.dumps(sealing.plain(ctx.baseline), default=str)),
        "grounding": json.loads(json.dumps(g.record(), default=str)),
        "timing": {"provider_request_started_at": start.isoformat(),
                   "provider_response_received_at": (start + timedelta(minutes=3)).isoformat()},
        "proposal": None,
        "rejected_proposal_diagnostic": {"actionable": False, "proposal": raw},
        "outcome_kind": "proposal_rejected", "reasons": [], "flags": [], "excluded": [],
        "findings": [], "policy_version": "sealed-elsewhere",
    }  # fmt: skip
    report = {"sealed_record": rec, "outcome": {"record_hash": "h"},
              "fixture": {"home_team": ctx.home_team, "away_team": ctx.away_team}}  # fmt: skip
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_replay_refuses_a_report_with_the_wrong_checksum(tmp_path):
    import pytest

    from diski9.research_eval import replay

    path, _ = _synthetic_report(tmp_path)
    with pytest.raises(SystemExit):
        replay.load_report(str(path), "0" * 64)


def test_replay_validates_the_unchanged_proposal_and_reports_review_probabilities(tmp_path):
    from diski9.research_eval import replay

    path, sha = _synthetic_report(tmp_path)
    report = replay.load_report(str(path), sha)
    before = path.read_bytes()
    res = replay.replay(report)
    assert res["kind"] == "proposal_accepted", res["reasons"]
    assert res["finals"] == {"home": str(X.case("A")[1].baseline.estimated_goals["home"]
                                         - __import__("decimal").Decimal("0.05")),
                             "away": str(X.case("A")[1].baseline.estimated_goals["away"])}  # fmt: skip
    pr = res["probabilities"]["replayed"]["markets"]
    assert abs(pr["home"] + pr["draw"] + pr["away"] - 1) < 1e-3
    assert path.read_bytes() == before  # the sealed input is never modified
    # sealed outcome differs (synthetic record says rejected): never silently equal
    assert replay.sealed_outcome(report)["kind"] != res["kind"]


def test_replay_reports_rejections_without_suppressing_them(tmp_path):
    from diski9.research_eval import replay

    def m(raw):
        _cov(raw, "availability", "home")["evidence_ids"] = ["e3"]

    path, sha = _synthetic_report(tmp_path, m)
    res = replay.replay(replay.load_report(str(path), sha))
    assert res["kind"] == "proposal_rejected"
    assert ["coverage_wrong_team", "structured_findings.coverage.availability.home"] in (
        res["reasons"]
    )
    assert res["probabilities"] is None


# ------------------------------------------------- R8 wind units (P9-C2A-R8-UNITS)
def _wind(raw, unit, label, value="13", metric="wind_gust"):
    m = copy.deepcopy(_w(raw)["measurements"][0])
    m.update(id="W.wind", metric=metric, value=value, unit=unit, unit_label=label)
    _w(raw)["measurements"].append(m)


def test_wind_as_published_in_mph_is_accepted_in_both_representations():
    for unit, label in (
        ("miles_per_hour", None),
        ("other_unit", "mph"),
        ("other_unit", "Miles per hour"),
    ):
        o, raw, _ = _case(lambda r, u=unit, lab=label: _wind(r, u, lab))
        assert o.kind == "proposal_accepted", (unit, label, o.reasons)
        # the measurement keeps its reported unit and label
        m = next(x for x in o.proposal.structured_findings.weather.measurements if x.id == "W.wind")
        assert (m.unit, m.unit_label) == (unit, label)


def test_unknown_or_unlabelled_wind_units_are_still_rejected():
    for unit, label in (("other_unit", "knots"), ("count", None), ("other_unit", "mph per hour")):
        o, _, _ = _case(lambda r, u=unit, lab=label: _wind(r, u, lab))
        assert "stat_unit_mismatch" in o.codes(), (unit, label)


def test_mph_alias_applies_only_to_metrics_that_list_mph():
    o, _, _ = _case(lambda r: _wind(r, "other_unit", "mph", value="7", metric="temperature"))
    assert "stat_unit_mismatch" in o.codes()


def test_weather_is_optional_and_qualitative_in_the_instructions():
    from diski9.match_research import methodology

    for s in ("A", "B", "C"):  # P9-C2A-WEATHER: optional and materiality-driven
        text = methodology.methodology_text(s)
        assert "mandatory weather check" not in text and "Weather (mandatory)" not in text
        assert "Weather (optional, materiality-driven)" in text
        assert "any figures as published" in text
