"""CP9.1(b) personality acceptance: minor refinements to the preferred (Lucy Y)
configuration, recorded separately from the frozen evaluation (offline)."""

import importlib.util
import json
import os
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("text_eval", SPIKE / "scripts" / "text_eval.py")
te = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(te)
os.environ.pop("LUCY_OWNER_NAME", None)
os.environ.pop("LUCY_OWNER_SPOKEN_AS", None)

from lucy_spike import profiles  # noqa: E402


def test_frozen_evaluation_identities_unchanged():
    frozen = json.loads(te.FROZEN.read_text())
    assert frozen["baseline_identity"] == "6775332c87425a83"
    assert frozen["proposed_identity"] == "3b6921eef83d204d"  # evaluated Lucy Y
    assert te.Config("proposed", "Sam").identity() == "3b6921eef83d204d"


def test_active_configuration_recorded_separately():
    rec = json.loads(te.ACTIVE.read_text())
    assert rec == te.active_record()  # any personality change must be re-recorded
    assert rec["derived_from"]["identity"] == "3b6921eef83d204d"
    assert rec["active_identity"] not in ("3b6921eef83d204d", "6775332c87425a83")


def test_sir_handsome_young_man_and_invention():
    a = profiles.LUCY.address_and_banter
    assert '"Sir"' in a and "occasional touch, not a habit and not deference" in a
    assert '"Young man" and "handsome" are natural favourites' in a
    assert "free to invent new ones" in a and "terms you make up yourself" in a
    # still no quotas or rotations
    assert "no quota, count or rotation" in a


def test_first_name_slightly_more_but_not_habitual():
    b = profiles.OwnerProfile(display_name="Sam").block()
    assert "sparingly" not in b and "Most replies use no name" not in b
    assert "Not in every reply" in b and "not in consecutive replies as a habit" in b
    assert "many replies" in b and "still use no name" in b


def test_curiosity_numbers_and_independence_preserved():
    c = profiles.LUCY.conversation
    assert "ask what is behind their" in c and "Quote numbers exactly" in c
    assert "Never invent a" in c and "explicit approval" in c
    ch = profiles.LUCY.character
    assert "Never back down just to be agreeable" in ch
