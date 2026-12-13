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
    # P9-C2A-R7-CONTRACT: partially_reflected added to the incorporation enum
    # P9-C2A-R8-UNITS: miles_per_hour added to the statistic units
    # P9-C2A-WEATHER: findings /2 (no weather section, weather coverage item or weather
    # statistics)
    "A": "b9a30948fcf0f1c61cc02ad1936064f066d22fc55a1f57da89fd7dd11ad98c53",
    "B": "8e789d0396e0fd6d6832a4e9d4802d0d7b2741c574e13931b82fb741bca2a94f",
    "C": "3f2fc9da857dfca3dafc51d935a92a537783cc3b3e3af02eff3584d37171ce8c",
}
METHODOLOGY_SHA256 = {
    # P9-C2A-R7-CONTRACT: weather times, comparative coverage, partial incorporation
    # P9-C2A-R8-UNITS: optional, qualitative weather; wind units
    # P9-C2A-WEATHER: optional, materiality-driven weather within Match Conditions
    # CP9.5-C3-C: State A Power & Tempo guidance (B and C unchanged)
    # CP9.7 Stage 2a (owner decision T-4): the shared sizing principle and the research
    # balancing sentence in State A and B (C, qualitative, unchanged). Was A d7abb83b...,
    # B 193b52a0...
    "A": "8dff271e0eff24908fadc9c7f111c6e3f2953e12a3a02bcada80f5d07347a65f",
    "B": "20a7c78d9037e0e16ca13096a773305da3ce708a68dbc661520ff0b583220c7e",
    "C": "8c4818f96f98018edb15b84b5e7f10ca89e18772f9794851466a27513e240312",
}
# measured in the capacity assessment (strict-schema shape, compact JSON)
# P9-C2A-WEATHER: re-measured without the structured weather section (was 28,951 /
# 39,616 / 49,689)
MEASURED_CHARS = {"A1": 26_704, "A2": 37_381, "A3": 47_454}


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
    assert len(sf["coverage"]) == 16 and "weather" not in sf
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
