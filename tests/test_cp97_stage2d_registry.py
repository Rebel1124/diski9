"""CP9.7 Stage 2d correction: the strict tool-argument check accepts arrays.

Found by the Stage 2d authenticated browser journey: ``propose_your_view`` takes a
required ``areas`` array, and the registry's strict check (``registry._validate``) had no
array case, so every call through the turn engine (web process and worker alike) was
refused with "invalid value for areas" and no card was ever prepared. Stage 2c's tests
called ``LucyService.propose_your_view`` directly, which bypasses the registry. The
correction keeps the check strict: strings from the item enum, no repeats, within
``maxItems``.
"""

from __future__ import annotations

import pytest

from diski9.lucy import registry
from diski9.lucy import view_proposal as vp


def _registry(seen):
    spec = registry.ToolSpec("propose_your_view", vp.DESCRIPTION, vp.PARAMETERS,
                             lambda a: seen.append(a) or {"status": "prepared"})  # fmt: skip
    return registry.Registry([spec], None)


@pytest.mark.parametrize("areas", [[], ["squad"], ["squad", "fitness"],
                                   ["context", "squad", "fitness", "tactics", "conditions"]])  # fmt: skip
def test_valid_area_lists_reach_the_tool(areas):
    seen = []
    out = _registry(seen).call("propose_your_view", {"source": "research", "areas": areas,
                                                     "side": None, "values": None})  # fmt: skip
    assert out == {"status": "prepared"} and seen[0]["areas"] == areas


@pytest.mark.parametrize("areas", [["Squad"], ["squad", "squad"], ["squad", 1], "squad", None,
                                   ["morale"], ["squad"] * 6, [["squad"]]])  # fmt: skip
def test_invalid_area_lists_are_still_refused(areas):
    seen = []
    out = _registry(seen).call("propose_your_view", {"source": "research", "areas": areas,
                                                     "side": None, "values": None})  # fmt: skip
    assert out["status"] == "refused" and out["reason"] == "invalid_arguments" and not seen


def test_other_argument_rules_are_unchanged():
    seen = []
    reg = _registry(seen)
    for bad in ({"source": "research", "areas": []},  # missing side
                {"source": "mine", "areas": [], "side": None},
                {"source": "research", "areas": [], "side": "both"},
                {"source": "research", "areas": [], "side": None, "extra": 1}):  # fmt: skip
        assert reg.call("propose_your_view", bad)["reason"] == "invalid_arguments"
    assert not seen
