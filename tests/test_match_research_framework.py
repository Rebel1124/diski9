"""CP9.2-A: shared framework definitions, Match Lab compatibility, methodology and
dependency isolation of ``diski9.match_research``."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.app import lab
from diski9.match_research import framework, methodology, policy

PKG = Path(framework.__file__).parent
SHARED = (
    "ADJUST_MAX",
    "SLIDER_STEP",
    "SIDES",
    "CATEGORIES",
    "CATEGORY_KEYS",
    "CATEGORY_GUIDANCE",
    "CATEGORY_MAX",
    "FACTORS_NOTE",
    "FACTORS_CAUTION",
    "CONTEXT_MAX",
    "CONTEXT_ADJUST_NOTE",
)


# ---------------------------------------------------------------- exact definitions
def test_category_names_order_and_factors_unchanged():
    assert framework.CATEGORIES == [
        (
            "squad",
            "Squad & Availability",
            [
                "Injuries",
                "Suspensions",
                "Expected starting line-ups",
                "Transfers and squad changes",
            ],
        ),
        (
            "fitness",
            "Fitness & Scheduling",
            ["Fixture congestion", "Rest days", "Travel demands", "Squad rotation"],
        ),
        (
            "tactics",
            "Tactics & Management",
            [
                "Managerial changes",
                "Tactical changes",
                "Changes in playing style",
                "Relevant tactical matchups",
            ],
        ),
        (
            "conditions",
            "Match Conditions & Motivation",
            [
                "Weather and playing conditions",
                "Unusual venues or home advantage",
                "Title or relegation circumstances",
                "Competition motivation and other match-specific circumstances",
            ],
        ),
    ]
    assert framework.CATEGORY_KEYS == ("squad", "fitness", "tactics", "conditions")
    assert framework.RESEARCH_KEYS == ("context", "squad", "fitness", "tactics", "conditions")
    assert framework.LABELS["context"] == "Match Context"


def test_limits_increment_range_and_defaults_unchanged():
    assert framework.CONTEXT_MAX == 1.0 and framework.CATEGORY_MAX == 2.0
    assert framework.SLIDER_STEP == 0.05 and Decimal("0.05") == framework.STEP
    assert framework.ADJUST_MAX == 10.0
    assert framework.SIDES == ("home", "away")
    assert framework.LIMITS == {
        "context": 1.0,
        "squad": 2.0,
        "fitness": 2.0,
        "tactics": 2.0,
        "conditions": 2.0,
    }
    # Match Lab defaults: every adjustment starts at zero
    state = lab.new_state()
    assert state["context"] == {"home": 0.0, "away": 0.0}
    assert state["cats"] == {k: {"home": 0.0, "away": 0.0} for k in framework.CATEGORY_KEYS}
    assert state["manual"] == {"home": 0.0, "away": 0.0}


def test_guidance_texts_unchanged():
    blob = json.dumps(
        {
            "g": framework.CATEGORY_GUIDANCE,
            "fn": framework.FACTORS_NOTE,
            "fc": framework.FACTORS_CAUTION,
            "cn": framework.CONTEXT_ADJUST_NOTE,
        },
        sort_keys=True,
    )
    # pinned from lab.py at 2656e34, before the move (CP9.2 decision D2)
    assert (
        hashlib.sha256(blob.encode()).hexdigest()
        == "b9d5d75695a9d31f20f462ac23748a66ef6673cf7db1a2260f14137774cd855d"
    )


def test_lab_uses_the_shared_definitions():
    # CP9.6-B/C: the sliders are gone, so lab no longer imports SLIDER_STEP; the steppers
    # move by the same framework step (checked in tests/test_ui_edge_refine.py)
    assert framework.SLIDER_STEP == 0.05
    for name in (n for n in SHARED if n != "SLIDER_STEP"):
        assert getattr(lab, name) is getattr(framework, name), name
    # lab.py no longer defines them itself
    tree = ast.parse(Path(lab.__file__).read_text())
    defined = {
        t.id
        for n in tree.body
        if isinstance(n, ast.Assign)
        for t in n.targets
        if isinstance(t, ast.Name)
    }
    assert not defined & set(SHARED)


def test_match_lab_breakdown_behaviour_unchanged():
    state = lab.new_state()
    state["context"]["home"] = 0.25
    state["cats"]["squad"]["home"] = -0.4
    state["cats"]["tactics"]["away"] = 0.15
    state["manual"]["away"] = 0.1
    b = lab.breakdown({"home": 1.48, "away": 1.12}, state)
    assert b["home"] == {
        "base": 1.48,
        "context": 0.25,
        "cats": -0.4,
        "manual": 0.0,
        "raw": 1.33,
        "final": 1.33,
        "clipped": False,
    }
    assert b["away"]["final"] == 1.37
    big = lab.new_state()
    big["manual"]["home"] = 9.9
    assert lab.breakdown({"home": 1.0, "away": 1.0}, big)["home"]["clipped"] is True
    assert lab.ADJUST_MAX is framework.ADJUST_MAX  # the final estimate's upper limit


def test_on_step_is_exact():
    assert framework.on_step(Decimal("0.15")) and framework.on_step(Decimal("-1.95"))
    assert not framework.on_step(Decimal("0.07")) and not framework.on_step(Decimal("0.051"))


# ---------------------------------------------------------------------- methodology
# CP9.5-E (P9-CP95E-PROMPTS): the numerical assertions now apply to States A and B
# only. Document 3 (owner-approved) forbids numerical limits, bands and incorporation
# guidance in the effective State C prompt; State C keeps the framework labels and
# factors and is checked for the absence of the numerical text instead.
@pytest.mark.parametrize("state", ["A", "B", "C"])
def test_methodology_is_generated_from_the_framework(state):
    text = methodology.methodology_text(state)
    for _, label, factors in framework.CATEGORIES:
        assert label in text and all(f in text for f in factors)
    assert "Section D" in text
    assert "not shot-based xG" in text
    numeric = (
        "limit +/-1.00",
        "limit +/-2.00",
        "0.00 is valid",
        "Tier 4 alone never supports a number",
        "opposite effects do not cancel",
        framework.FACTORS_CAUTION,
    )
    for phrase in numeric:
        assert (phrase in text) == (state != "C"), (state, phrase)


def test_methodology_state_framing():
    assert "do not propose adjustments" in methodology.methodology_text("C")
    assert "Prices, payouts, bookmakers" in methodology.methodology_text("B")
    a, b = methodology.methodology_text("A"), methodology.methodology_text("B")
    assert "missing from the statistical baseline" in a and "incremental impact" in a
    assert "relative correction to the market's" in b and "never the full standalone" in b
    for word in ("undercompensated", "overcompensated", "appropriate", "uncertain"):
        assert word in b


def test_methodology_is_personality_neutral():
    for state in "ABC":
        text = methodology.methodology_text(state).lower()
        for word in ("lucy", "jenkins", "banter", "darling", "sir"):
            assert f" {word} " not in f" {text} "


def test_policy_version_is_stable_and_short():
    assert len(policy.POLICY_VERSION) == 16
    assert policy._version() == policy.POLICY_VERSION


# ---------------------------------------------------------- dependency isolation
STDLIB = set(sys.stdlib_module_names)
# CP9.5-D: the shared matchup identity rule (pure; checked below to stay stdlib-only)
ALLOWED = {"diski9.screener.goal_model", "diski9.matchup"}


def _imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            out.add(node.module)
            if node.module == "diski9.screener":
                out |= {f"diski9.screener.{a.name}" for a in node.names}
    return out


def test_package_imports_only_stdlib_and_the_goal_model():
    for path in sorted(PKG.glob("*.py")):
        for mod in _imports(path):
            top = mod.split(".")[0]
            if top in STDLIB or mod in ALLOWED or mod == "diski9.screener":
                continue
            pytest.fail(f"{path.name} imports {mod}")


def test_the_shared_matchup_module_stays_stdlib_only():
    path = PKG.parent / "matchup.py"
    assert {m.split(".")[0] for m in _imports(path)} <= STDLIB


def test_importing_the_package_loads_no_forbidden_modules():
    code = (
        "import sys\n"
        "import diski9.match_research.validation, diski9.match_research.methodology\n"
        "import diski9.match_research.calculation, diski9.match_research.lifecycle\n"
        "import diski9.match_research.projection, diski9.match_research.schema\n"
        "import diski9.match_research.provider, diski9.match_research.sealing\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] in "
        "{'dash','flask','httpx','requests','openai','livekit','psycopg','sqlalchemy',"
        "'numpy','scipy','deepgram','cartesia'} or m.startswith(("
        "'diski9.api_football','diski9.app','diski9.odds','diski9.ingestion',"
        "'diski9.backend','diski9.db')))\n"
        "print(','.join(bad))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""


def test_no_api_football_reference_anywhere_in_the_package():
    for path in PKG.glob("*.py"):
        text = path.read_text()
        assert "api_football" not in text and "api-sports" not in text, path.name
