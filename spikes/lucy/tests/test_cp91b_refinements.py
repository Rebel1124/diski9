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
    assert rec["derived_from"]["identity"] == "e6a1a9f1beda760d"  # Run 5 configuration
    assert te.Config("run5", "Sam").identity() == "e6a1a9f1beda760d"  # recoverable
    assert rec["lineage"]["lucy_y_evaluated"]["identity"] == "3b6921eef83d204d"
    assert te.Config("run4", "Sam").identity() == "8b3c6f34fa639dea"  # recoverable
    assert rec["active_identity"] not in (
        "3b6921eef83d204d",
        "6775332c87425a83",
        "8b3c6f34fa639dea",
        "e6a1a9f1beda760d",
    )


def test_sir_handsome_young_man_and_invention():
    a = " ".join(profiles.LUCY.address_and_banter.split())
    assert '"Sir" (playful, with a wink, never deferential)' in a
    for term in ('"handsome"', '"young man"', '"darling"', '"sweetheart"', '"love"'):
        assert term in a
    assert "something the moment invents" in a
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


def test_post_run5_banter_consolidated_varied_and_unscripted():
    a = " ".join(profiles.LUCY.address_and_banter.split())
    assert "Start the fun as often as you answer it" in a
    for move in ("callback", "mock triumph", "changes his mind", "finally agrees"):
        assert move in a, move
    assert "entertaining without any term of address" in a
    assert "glance back at your last few replies" in a
    assert "never use the same term twice in a row" in a
    assert "never by just echoing his word back" in a
    assert "not necessarily a pet name" in a
    assert "When he overrules you, accept his decision fully" in a
    assert "Never re-argue or sulk" in a and "More personality, not more words" in a
    assert "no quota, count or rotation" in a
    # the only full-sentence pet-name example that primed 'love' is gone
    assert "That's a good point, love" not in a
    # the owner's illustrations are not embedded as templates
    for line in ("finally come around", "breaking news now", "Back to the numbers, young man"):
        assert line not in a
    # consolidated, not appended: fewer bullets than before (12)
    assert a.count(" - ") <= 9 or profiles.LUCY.address_and_banter.count("\n- ") <= 8
    c = " ".join(profiles.LUCY.conversation.split())
    assert "ALWAYS fill the tool's acknowledgement field" in c
    assert "never addresses the owner the same way twice running" in profiles.LUCY.closing
    assert profiles.LUCY.role.startswith("the owner's football co-presenter")


def test_identity_unchanged_for_other_personalities():
    other = profiles.Personality("jenkins", "Jenkins", "Identity\n", "C\n", "A\n", "G")
    t = profiles.instructions(other, profiles.OwnerProfile())
    assert t.startswith("You are Jenkins, the private football research assistant for Diski 9.")


def test_shared_safeguards_unchanged_by_personality_work():
    s = profiles.SHARED_RULES
    assert "explicit" in s and "approval" in s
