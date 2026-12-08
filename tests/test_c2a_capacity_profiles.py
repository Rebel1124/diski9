"""CP9.5-C2a Candidate D: the A1-A3 synthetic full-depth research profiles as regression
fixtures (offline; never sent to a provider).

They validate against the unchanged canonical contract with no reasons or flags, keep both
teams, all five categories and the seventeen mandatory coverage entries, and their size
is recorded so the 20,000-token output ceiling can be compared over time. The output
schemas and methodology texts are pinned to their bbd785a values: Candidate D changes
resources only, never the representation or the methodology."""

from __future__ import annotations

import hashlib
import json

import pytest

from diski9.match_research import methodology, schema
from diski9.match_research.findings import MANDATORY_COVERAGE
from diski9.match_research.limits import INVESTIGATION_LIMITS
from diski9.match_research.validation import validate
from diski9.research_eval import builders as b

from .c2a_capacity_profiles import PROFILES, build

# bbd785a values (CP9.5-C2a capacity assessment); any change is a representation change
SCHEMA_SHA256 = {
    "A": "3123c34b59987bf31337e9bafe046edb45689721cbdb740c20bf7562e9f56e71",
    "B": "fef4a9aa6820a307b840c6cd573d31e9ca0cb1f9f1286c5eaff3970d90dda1fa",
    "C": "c4be96c27f73e62e7492a7165da2bb04ac6c81c7848a38bdb02d6796c8cb92fe",
}
METHODOLOGY_SHA256 = {
    "A": "56d1fdeb0574523dc20ee03710008f38a7af80cd4529acc134f0d63473e37c89",
    "B": "98e617df9036d69329f5747233acbd8c802e7ed3056ac4a4824d08a837917970",
    "C": "a61b66e493d5772ac36f23e8b93900c3b927b8ed270e888e3753a215b2ab9dda",
}
# measured in the capacity assessment (strict-schema shape, compact JSON)
MEASURED_CHARS = {"A1": 28_951, "A2": 39_616, "A3": 49_689}


def strict_shape(obj, sch):
    """Every property the strict schema requires, as strict structured outputs emit it."""
    if isinstance(sch, dict) and "anyOf" in sch:
        if obj is None:
            return None
        sch = next(x for x in sch["anyOf"] if x.get("type") == "object")
    if isinstance(obj, dict) and isinstance(sch, dict) and "properties" in sch:
        assert set(obj) <= set(sch["properties"])
        out = {}
        for k, sub in sch["properties"].items():
            if k in obj:
                out[k] = strict_shape(obj[k], sub)
            elif sub.get("type") == "boolean":
                out[k] = False
            else:
                out[k] = None
        return out
    if isinstance(obj, list) and isinstance(sch, dict) and "items" in sch:
        return [strict_shape(x, sch["items"]) for x in obj]
    return obj


@pytest.mark.parametrize("state", "ABC")
def test_output_schema_and_methodology_are_unchanged(state):
    s = json.dumps(schema.output_schema(state), sort_keys=True).encode()
    assert hashlib.sha256(s).hexdigest() == SCHEMA_SHA256[state]
    m = methodology.methodology_text(state).encode()
    assert hashlib.sha256(m).hexdigest() == METHODOLOGY_SHA256[state]


@pytest.mark.parametrize("name", sorted(PROFILES))
def test_profiles_validate_with_full_depth(name):
    raw = strict_shape(build(PROFILES[name]), schema.output_schema("A"))
    o = validate(raw, b.context(b.baseline_a()))
    assert o.kind == "proposal_accepted" and not o.reasons and not o.flags
    sf = raw["structured_findings"]
    assert {p["team"] for p in sf["players"]} == {"home", "away"}
    assert [c["key"] for c in raw["categories"]] == [
        "context", "squad", "fitness", "tactics", "conditions"]  # fmt: skip
    assert [(c["factor"], c["side"]) for c in sf["coverage"]] == list(MANDATORY_COVERAGE)
    assert len(sf["coverage"]) == 17 and sf["weather"]["measurements"]
    assert all(e["sources"] for e in raw["evidence"])
    size = len(json.dumps(raw, ensure_ascii=False, separators=(",", ":")))
    assert size == MEASURED_CHARS[name]


def test_profiles_grow_in_depth_and_fit_the_ceiling_estimate():
    sizes = [
        len(
            json.dumps(
                strict_shape(build(PROFILES[n]), schema.output_schema("A")),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        for n in ("A1", "A2", "A3")
    ]
    assert sizes == sorted(sizes) and len(set(sizes)) == 3
    # planning estimate only (about 3.9 characters per token, R5's observed ratio): the
    # largest profile plus a 4,000-token reasoning allowance stays inside the ceiling
    assert sizes[-1] / 3.5 + 4000 < INVESTIGATION_LIMITS.max_output_tokens
