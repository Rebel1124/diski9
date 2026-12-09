"""P9-C2A-WEATHER: weather is an optional, materiality-driven consideration.

New research (findings /2) needs no weather research, structured weather section, weather
coverage item or forecast measurements. Material weather is ordinary evidence in Match
Conditions & Motivation, covered under ``venue_pitch``, with every evidence, materiality,
magnitude, double-counting, freshness and forecast-timing safeguard unchanged. /1 records
keep their original weather contract (replay and review)."""

from __future__ import annotations

import copy
from datetime import timedelta
from decimal import Decimal

from diski9.match_research import findings, methodology, policy, sealing
from diski9.match_research.contracts import parse_proposal
from diski9.match_research.provider import ObservedTiming
from diski9.match_research.schema import output_schema
from diski9.match_research.validation import validate
from diski9.research_eval import builders as b
from diski9.research_eval import structured_examples as X


def _case(mutate=None, *, v1=False, live=True):
    raw, ctx, _ = X.case("A", v1=v1)
    if mutate:
        mutate(raw)
    observed = None
    if live:
        start = ctx.as_of + timedelta(seconds=1)
        observed = ObservedTiming(start, start + timedelta(minutes=3))
    return validate(raw, ctx, observed=observed), raw, ctx


def _ev(raw, eid):
    return next(e for e in raw["evidence"] if e["id"] == eid)


def _cov(raw, factor, side):
    return next(c for c in raw["structured_findings"]["coverage"]
                if c["factor"] == factor and c["side"] == side)  # fmt: skip


def _no_weather(raw):
    """An ordinary match: no weather evidence at all."""
    raw["evidence"] = [e for e in raw["evidence"] if e["id"] != "w1"]
    cat = next(c for c in raw["categories"] if c["key"] == "conditions")
    cat["rationale"] = "Ordinary conditions for the venue."


def _weather_effect(raw, value="0.05", *, coverage=True):
    """A material weather finding: a home conditions effect supported by forecast w1,
    covered under venue_pitch (Match Conditions & Motivation)."""
    if coverage:
        c = _cov(raw, "venue_pitch", "fixture")
        c.update(status="investigated_material", evidence_ids=["w1"], note=None)
    cat = next(c for c in raw["categories"] if c["key"] == "conditions")
    effect = copy.deepcopy(next(c for c in raw["categories"] if c["key"] == "squad")["effects"][0])
    effect.update(side="home", value=value, mechanism="weather_pitch", evidence_ids=["w1"])
    cat.update(home=value, direction_home="up", zero_reason_home=None, effects=[effect])


# --------------------------------------------------------------- ordinary matches
def test_ordinary_match_needs_no_weather_research_section_or_coverage():
    o, raw, _ = _case(_no_weather)
    assert o.kind == "proposal_accepted", o.reasons
    sf = raw["structured_findings"]
    assert sf["schema"] == policy.FINDINGS_SCHEMA == "match_research.structured_findings/2"
    assert "weather" not in sf
    assert "weather" not in {c["factor"] for c in sf["coverage"]}
    assert not any(e["claim_type"] == "weather" for e in raw["evidence"])
    assert o.proposal.structured_findings.weather is None


def test_new_research_schema_and_instructions_require_no_weather():
    for state in ("A", "B", "C"):
        f = output_schema(state)["properties"]["structured_findings"]
        assert "weather" not in f["properties"] and "weather" not in f["required"]
        cov = f["properties"]["coverage"]["items"]["properties"]["factor"]
        assert "weather" not in cov["enum"]
        stat = f["properties"]["players"]["items"]["properties"]["stats"]["items"]
        metrics = stat["properties"]["metric"]["enum"]
        assert not {"temperature", "wind_speed", "precipitation_probability"} & set(metrics)
        periods = stat["properties"]["period"]["properties"]["kind"]["enum"]
        assert not set(policy.WEATHER_PERIOD_KINDS) & set(periods)
        text = methodology.methodology_text(state)
        assert "Weather (optional, materiality-driven)" in text
        assert "Weather (mandatory)" not in text and "structured_findings.weather" not in text
    assert ("weather", "fixture") not in findings.MANDATORY_COVERAGE
    assert ("venue_pitch", "fixture") in findings.MANDATORY_COVERAGE


# ------------------------------------------------------ material weather supported
def test_material_weather_evidence_supports_a_small_conditions_effect():
    o, _, _ = _case(_weather_effect)
    assert o.kind == "proposal_accepted", o.reasons
    assert o.proposal.values()["conditions"]["home"] == Decimal("0.05")


def test_weather_evidence_without_an_effect_is_valid_context():
    o, _, _ = _case()  # the example keeps w1 as optional context with no effect
    assert o.kind == "proposal_accepted", o.reasons


# ---------------------------------------------- unsupported weather still prohibited
def test_weather_effect_needs_material_venue_pitch_coverage():
    o, _, _ = _case(lambda r: _weather_effect(r, coverage=False))
    assert o.kind == "proposal_rejected"
    assert "effect_without_material_coverage" in o.codes(), o.reasons


def test_forecast_published_after_the_research_time_cannot_support_an_effect():
    def late(raw):
        _weather_effect(raw)
        _ev(raw, "w1")["sources"][0]["published_at"] = b.ago(-1)  # after the research time

    o, _, _ = _case(late)
    assert o.kind == "proposal_rejected"
    assert "weather_effect_inadmissible" in o.codes(), o.reasons


def test_unknown_issue_time_keeps_a_weather_effect_small():
    def unknown(raw):
        _weather_effect(raw, value="0.30")
        _ev(raw, "w1")["sources"][0]["published_at"] = None

    o, _, _ = _case(unknown)
    assert o.kind == "proposal_rejected"
    assert any("weather forecast issue time unknown" in r.text for r in o.reasons), o.reasons

    # the same effect at Small is accepted
    def small(raw):
        _weather_effect(raw, value="0.05")
        _ev(raw, "w1")["sources"][0]["published_at"] = None

    assert _case(small)[0].kind == "proposal_accepted"


def test_weather_evidence_for_another_day_cannot_support_an_effect():
    def other_day(raw):
        _weather_effect(raw)
        _ev(raw, "w1")["event_date"] = (b.KICKOFF + timedelta(days=3)).date().isoformat()

    o, _, _ = _case(other_day)
    assert o.kind == "proposal_rejected"


def test_a_stray_weather_coverage_item_is_disclosed_never_a_rejection():
    def stray(raw):
        raw["structured_findings"]["coverage"].append(
            b.coverage_entry("weather", "fixture", "investigated_nothing_material", ["w1"])
        )

    o, _, _ = _case(stray)
    assert o.kind == "proposal_accepted", o.reasons
    assert "weather_coverage_ignored" in o.flag_codes()


# ----------------------------------------------------------- historical records (/1)
def test_v1_records_keep_their_weather_contract_and_canonical_form():
    o, raw, _ = _case(v1=True)
    assert o.kind == "proposal_accepted", o.reasons
    sf = o.proposal.structured_findings
    assert sf.schema == policy.FINDINGS_SCHEMA_V1 and sf.weather is not None
    assert sf.weather.measurements
    plain = sealing.plain(parse_proposal(copy.deepcopy(raw)))["structured_findings"]
    assert "weather" in plain and plain["schema"].endswith("/1")

    # the /1 contract still applies to /1 records: measurements on a gap are refused
    def gap(r):
        r["structured_findings"]["weather"].update(status="insufficient_evidence", note="n")
        _cov(r, "weather", "fixture").update(status="insufficient_evidence", evidence_ids=[],
                                             note="n")  # fmt: skip

    assert "weather_measurements_unsupported" in _case(gap, v1=True)[0].codes()


def test_v2_canonical_form_has_no_weather_key():
    _, raw, _ = _case()
    plain = sealing.plain(parse_proposal(copy.deepcopy(raw)))["structured_findings"]
    assert "weather" not in plain and plain["schema"].endswith("/2")


def test_unknown_findings_schema_is_still_invalid():
    def bad(raw):
        raw["structured_findings"]["schema"] = "match_research.structured_findings/3"

    assert _case(bad)[0].kind == "output_invalid"
