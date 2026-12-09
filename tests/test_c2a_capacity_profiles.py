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
    "A": "f7880479f082fdbe88d6bda5465d0e1cc10f0adcf0d7f24e1d58cf640f874289",
    "B": "c3168fb7c3f136f3a842dcff1b1656f1a43d0cb715aa1dd28c521a0c05edbcf5",
    "C": "edb70c21ec6d39ca7fc6bbb6610b19acb256fd53b6c8b4ebc24675d629dba914",
}
METHODOLOGY_SHA256 = {
    # P9-C2A-R7-CONTRACT: weather times, comparative coverage, partial incorporation
    "A": "34fca91c958552cfcb6f8f31fc60ca5fc371ea455d988fadc6f26f1c18432d46",
    "B": "93f1b0ca93cbd2fc05fd0957370991afdd3c8bbca657b606c91d677508ba106a",
    "C": "5c0632f51bae531e5b533abd907f18eb8cf71e333f92127af76543a5268de685",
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
