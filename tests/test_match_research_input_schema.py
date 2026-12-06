"""CP9.2-B: market-free research input, fingerprint, fixture-schedule temporal
safeguards, and provider schema / parser consistency across the three states."""

from __future__ import annotations

import copy
from datetime import UTC, date, datetime, timedelta

import pytest

from diski9.match_research import contracts, policy, projection, schema
from diski9.match_research.contracts import parse_proposal
from diski9.match_research.projection import (
    FixtureRef,
    Form,
    Freshness,
    HeadToHead,
    InputError,
    Position,
    ScheduleEntry,
    build_research_input,
    fingerprint,
)
from diski9.match_research.validation import validate

from . import match_research_examples as X
from .match_research_examples import FRI, category, effect, evidence, proposal, source

FIX = FixtureRef(
    1001, 39, "Premier Division", "Harbour City", "Ridgeway Rovers", X.KICKOFF, "Harbour Park"
)
EARLY = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)


def entry(team, fid, days, known=EARLY, **kw):
    return ScheduleEntry(
        team, fid, X.KICKOFF + timedelta(days=days), f"Opp {fid}", "away", "League", known, **kw
    )


def build(baseline=None, schedule=(), as_of=X.AS_OF, **kw):
    return build_research_input(
        FIX,
        baseline or X.baseline_a(),
        as_of,
        freshness=Freshness(X.CUTOFF_A, X.CUTOFF_A + timedelta(hours=3)),
        form={"home": Form(("W", "D", "L", "W", "W"), 8, 5, 5), "away": Form(("W",) * 5, 11, 2, 5)},
        positions={"home": Position(6, 15, 24, 20), "away": Position(2, 15, 33, 20)},
        head_to_head=(
            HeadToHead(date(2025, 4, 2), "Ridgeway Rovers", "Harbour City", 2, 1, "League"),
        ),
        schedule=schedule,
        **kw,
    )


# --------------------------------------------------------------------- research input
def test_input_contains_the_agreed_facts():
    inp = build(
        schedule=(
            entry("home", 2, -4, extra_time=True, status="played", result="2-2"),
            entry("away", 3, 3),
        )
    )
    assert inp["fixture"]["fixture_id"] == 1001
    assert inp["fixture"]["kickoff_at"] == X.KICKOFF.isoformat()
    assert inp["baseline"]["state"] == "A"
    assert inp["information_cutoff"] == X.CUTOFF_A.isoformat()
    assert inp["stored_data"]["latest_result_kickoff"] == X.CUTOFF_A.isoformat()
    assert inp["form"]["away"]["goals_for"] == 11 and inp["positions"]["home"]["rank"] == 6
    assert inp["head_to_head"][0]["home_goals"] == 2
    prev = inp["schedule"]["home"]["previous_14_days"][0]
    assert prev["extra_time"] is True and prev["result"] == "2-2"
    assert inp["schedule"]["away"]["upcoming_14_days"][0]["fixture_id"] == 3


def test_fingerprint_is_deterministic_and_binds_the_input():
    a, b = build(), build()
    assert fingerprint(a) == fingerprint(b) and len(fingerprint(a)) == 64
    changed = copy.deepcopy(a)
    changed["form"]["home"]["goals_for"] = 9
    assert fingerprint(changed) != fingerprint(a)
    assert fingerprint(build(as_of=X.AS_OF - timedelta(hours=1))) != fingerprint(a)


def test_input_is_market_free_in_every_state():
    for b in (X.baseline_a(), X.baseline_b(), X.baseline_c()):
        inp = build(b)
        projection.assert_market_free(inp)
        text = repr(inp).lower()
        for banned in ("consensus", "1.95", "4.2", "bookmaker", "residual", "markets_used"):
            assert banned not in text
    assert "probabilities" not in build(X.baseline_b())["baseline"]
    c = build(X.baseline_c())
    assert c["baseline"]["numerical_baseline"] is None
    assert c["form"]["home"]["goals_for"] == 8  # factual numbers stay in State C


def test_market_keys_are_refused_even_if_injected():
    inp = build()
    inp["fixture"]["odds"] = {"home": 1.9}
    with pytest.raises(InputError):
        projection.assert_market_free(inp)


def test_research_input_is_pre_match_only_and_ignores_future_head_to_head():
    with pytest.raises(InputError):
        build(as_of=X.KICKOFF)
    inp = build_research_input(
        FIX,
        X.baseline_a(),
        X.AS_OF,
        freshness=Freshness(None, None),
        head_to_head=(HeadToHead(date(2026, 12, 20), "a", "b", 1, 0, "Cup"),),
    )
    assert inp["head_to_head"] == []


# ------------------------------------------------------- schedule temporal safeguards
def test_schedule_windows_back_and_forward_14_days():
    inp = build(
        schedule=(
            entry("home", 2, -13),
            entry("home", 4, -16),
            entry("home", 5, 13),
            entry("home", 6, 15),
        )
    )
    s = inp["schedule"]["home"]
    assert [r["fixture_id"] for r in s["previous_14_days"]] == [2]
    assert [r["fixture_id"] for r in s["upcoming_14_days"]] == [5]


def test_future_fixture_known_before_analysis_is_included():
    inp = build(schedule=(entry("home", 7, 3, known=EARLY),))
    assert [r["fixture_id"] for r in inp["schedule"]["home"]["upcoming_14_days"]] == [7]


def test_future_fixture_announced_after_the_cutoff_is_excluded():
    late = X.AS_OF + timedelta(hours=1)
    inp = build(schedule=(entry("home", 8, 3, known=late),))
    assert inp["schedule"]["home"]["upcoming_14_days"] == []


def test_fixture_rescheduled_after_the_cutoff_uses_the_version_known_at_research():
    original = entry("home", 9, 3, known=EARLY)
    moved = entry("home", 9, 2, known=X.AS_OF + timedelta(hours=2))
    inp = build(schedule=(original, moved))
    rows = inp["schedule"]["home"]["upcoming_14_days"]
    assert len(rows) == 1 and rows[0]["kickoff_at"] == (X.KICKOFF + timedelta(days=3)).isoformat()
    moved_early = entry("home", 9, 2, known=X.AS_OF - timedelta(hours=2))
    rows = build(schedule=(original, moved_early))["schedule"]["home"]["upcoming_14_days"]
    assert rows[0]["kickoff_at"] == (X.KICKOFF + timedelta(days=2)).isoformat()


# evidence-level counterparts (validator)
def _sched(published, date="2026-12-15"):
    return evidence(
        "s1",
        "Harbour play a continental tie on Tuesday.",
        claim_type="fitness_schedule",
        categories=["fitness"],
        event_key="home:upcoming",
        scheduled_event=True,
        event_date=date,
        sources=[source("https://league.example/fixtures", "Competition", "official", published)],
    )


def _plan():
    return evidence(
        "s2",
        "The manager confirmed he will rest regulars before Tuesday.",
        claim_type="fitness_schedule",
        categories=["fitness"],
        event_key="home:upcoming",
        sources=[source(published_at=FRI)],
    )


def _use(items, ids):
    return proposal(
        "A",
        [category("fitness", home=-0.10, effects=[effect("home", -0.10, "fatigue_rotation", ids)])],
        items,
    )


A = X.ctx(X.baseline_a())


def test_evidence_future_fixture_known_before_analysis_supports_with_impact_evidence():
    assert validate(_use([_sched(FRI), _plan()], ["s1", "s2"]), A).kind == "proposal_accepted"


def test_evidence_fixture_announced_after_the_cutoff_is_excluded():
    after = (X.AS_OF + timedelta(minutes=30)).isoformat()
    o = validate(_use([_sched(after), _plan()], ["s1", "s2"]), A)
    assert [r.code for r in o.excluded] == ["published_after_analysis_cutoff"]
    assert "excluded_evidence_used" in o.codes()


def test_evidence_rescheduling_published_after_the_cutoff_is_excluded():
    moved = _sched((X.AS_OF + timedelta(hours=2)).isoformat(), date="2026-12-14")
    moved["claim"] = "The tie has been moved to Monday."
    o = validate(_use([moved, _plan()], ["s1", "s2"]), A)
    assert "published_after_analysis_cutoff" in {r.code for r in o.excluded}


def test_evidence_undated_schedule_is_not_shown_to_be_known():
    o = validate(_use([_sched(None), _plan()], ["s1", "s2"]), A)
    assert "schedule_not_known_at_research" in o.codes()


def test_evidence_fixture_beyond_lookahead_and_fixture_list_alone():
    o = validate(_use([_sched(FRI, "2026-12-30"), _plan()], ["s1", "s2"]), A)
    assert "stale_evidence_used" in o.codes()
    assert "schedule_alone_insufficient" in validate(_use([_sched(FRI)], ["s1"]), A).codes()


# ---------------------------------------------------- provider schema <-> parser
def _check(instance, sch, path="$"):
    """A minimal JSON-schema checker for the subset the generated schema uses."""
    types = sch.get("type")
    types = types if isinstance(types, list) else [types] if types else []
    py = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}

    def ok_type(t):
        if t == "number":
            return isinstance(instance, (int, float)) and not isinstance(instance, bool)
        if t == "integer":
            return isinstance(instance, int) and not isinstance(instance, bool)
        return isinstance(instance, py[t])

    if types and not any(ok_type(t) for t in types):
        raise AssertionError(f"{path}: type {type(instance).__name__} not in {types}")
    if "enum" in sch and instance not in sch["enum"]:
        raise AssertionError(f"{path}: {instance!r} not in enum")
    if isinstance(instance, dict) and "properties" in sch:
        assert set(instance) <= set(sch["properties"]), (
            f"{path}: extra {set(instance) - set(sch['properties'])}"
        )
        assert set(sch["required"]) <= set(instance), (
            f"{path}: missing {set(sch['required']) - set(instance)}"
        )
        for k, v in instance.items():
            _check(v, sch["properties"][k], f"{path}.{k}")
    if isinstance(instance, list):
        assert len(instance) >= sch.get("minItems", 0) and len(instance) <= sch.get(
            "maxItems", 10**9
        ), path
        for i, v in enumerate(instance):
            _check(v, sch["items"], f"{path}[{i}]")
    if isinstance(instance, str) and "maxLength" in sch:
        assert len(instance) <= sch["maxLength"], path


def _strict(raw):
    """Fill optional fields with null so the output has the strict-schema shape."""
    out = copy.deepcopy(raw)
    for e in out["evidence"]:
        for k in contracts.EVIDENCE_OPTIONAL:
            e.setdefault(k, False if k == "scheduled_event" else None)
        for s in e["sources"]:
            s.setdefault("title", None)
            s.setdefault("derived_from", None)
    for c in out["categories"]:
        for f in c["effects"]:
            for k in contracts.EFFECT_OPTIONAL:
                f.setdefault(k, None)
    return out


EXAMPLES = [
    ("A", X.ex1_confirmed_injury),
    ("A", X.ex2_event_two_categories),
    ("A", X.ex3_conflicting_news),
    ("A", X.ex4_already_reflected),
    ("A", X.ex5_all_zero),
    ("B", X.ex6_market_baseline),
    ("C", X.ex7_no_baseline),
]


@pytest.mark.parametrize(("state", "make"), EXAMPLES)
def test_worked_examples_conform_to_the_schema_and_parse(state, make):
    raw = _strict(make())
    _check(raw, schema.output_schema(state))
    assert parse_proposal(raw).state == state


def test_schema_and_parser_share_fields_and_values():
    a = schema.output_schema("A")
    ev = a["properties"]["evidence"]["items"]
    assert set(ev["properties"]) == set(contracts.EVIDENCE_FIELDS) | set(
        contracts.EVIDENCE_OPTIONAL
    )
    src = ev["properties"]["sources"]["items"]
    assert set(src["properties"]) == set(contracts.SOURCE_FIELDS) | {"title", "derived_from"}
    cat = a["properties"]["categories"]["items"]
    assert set(cat["properties"]) == set(contracts.CATEGORY_FIELDS)
    eff = cat["properties"]["effects"]["items"]
    assert set(eff["properties"]) == set(contracts.EFFECT_FIELDS) | set(contracts.EFFECT_OPTIONAL)
    # CP9.5-F1: structured_findings is optional for the parser (stored records) and
    # required in the provider schema (new research)
    assert set(a["properties"]) == set(contracts.PROPOSAL_FIELDS) | set(contracts.PROPOSAL_OPTIONAL)
    assert ev["properties"]["evidence_class"]["enum"] == list(contracts.EVIDENCE_CLASSES)
    assert cat["properties"]["key"]["enum"] == list(contracts.RESEARCH_KEYS)
    assert "manual" not in cat["properties"]["key"]["enum"]
    assert eff["properties"]["mechanism"]["enum"] == schema.ALL_MECHANISMS
    for obj in (a, ev, src, cat, eff):
        assert obj["additionalProperties"] is False and set(obj["required"]) == set(
            obj["properties"]
        )
    assert not {"probabilities", "odds", "expected_value"} & set(a["properties"])


def test_state_specific_schema_shapes():
    for st in "AB":
        cat = schema.output_schema(st)["properties"]["categories"]["items"]
        assert cat["properties"]["home"] == {"type": "number"}
    c = schema.output_schema("C")["properties"]["categories"]["items"]
    assert (
        c["properties"]["home"] == {"type": "null"} and c["properties"]["effects"]["maxItems"] == 0
    )
    assert schema.output_schema("B")["properties"]["state"]["enum"] == ["B"]
    with pytest.raises(ValueError):
        schema.output_schema("D")


def test_schema_does_not_replace_validation():
    raw = _strict(X.ex1_confirmed_injury(-0.07))  # schema-valid number, off the 0.05 step
    _check(raw, schema.output_schema("A"))
    o = validate(raw, A)
    assert o.kind == "proposal_rejected" and "off_step" in o.codes()
    big = _strict(X.ex1_confirmed_injury(5.0))  # out of range: rejected, not clamped
    o = validate(big, A)
    assert "outside_category_limit" in o.codes()
    assert o.rejected_proposal.category("squad").home == 5


def test_policy_lookahead_matches_projection():
    assert projection.UPCOMING_DAYS == policy.SCHEDULE_LOOKAHEAD == timedelta(days=14)
    assert timedelta(days=14) == projection.PREVIOUS_DAYS
