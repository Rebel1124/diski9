"""CP9.8 WP-D: personality and communication (offline, structural).

These tests check how the instructions are assembled and what they guarantee; they cannot
show that a live model will sound warmer or funnier (that is the later live evaluation).
No test requires a particular endearment, joke or reply. No private owner value is used:
the profiles here are synthetic.
"""

from __future__ import annotations

import dataclasses
import inspect
import re

import pytest

from diski9.lucy import assistant as A
from diski9.lucy import owner_profile as OP
from diski9.lucy.speech import segments, shape

SYNTH = OP.OwnerProfile("loaded", "Sam", ("young man", "darling", "love"), "familiar", "playful",
                        ("Example FC",), ("tactics",))  # fmt: skip


# ================================================================== assembly and order
@pytest.mark.parametrize("mode", ["chat", "talk"])
def test_order_persona_first_character_last_rules_in_between(mode):
    text = A.LUCY.instructions_for(mode, SYNTH)
    order = [A.LUCY.persona, SYNTH.render(), A.COMMUNICATION, A.LUCY.guidance,
             A.WORKSPACE_RULES, A.LUCY_CHARACTER]  # fmt: skip
    pos = [text.index(x) for x in order]
    assert pos == sorted(pos)
    assert text.endswith(A.LUCY_CHARACTER)  # the last thing Lucy reads every turn


def test_chat_and_talk_share_everything_but_the_mode_layer():
    chat = A.LUCY.instructions_for("chat", SYNTH)
    talk = A.LUCY.instructions_for("talk", SYNTH)
    for shared in (A.LUCY.persona, SYNTH.render(), A.COMMUNICATION, A.LUCY.guidance,
                   A.WORKSPACE_RULES, A.LUCY_CHARACTER):  # fmt: skip
        assert shared in chat and shared in talk
    assert A.CHAT_LAYER in chat and A.TALK_LAYER not in chat
    assert A.TALK_LAYER in talk and A.CHAT_LAYER not in talk


def test_the_character_block_holds_no_private_value_and_no_quota():
    c = A.LUCY_CHARACTER
    for word in ("Sam", "Example FC", "darling", "young man", "handsome", "sweetheart"):
        assert word not in c
    assert "nothing is required in any reply" in c
    assert "None of this changes a figure, a rule, a limit or an approval" in c


def test_the_approved_persona_is_unchanged():
    from diski9.lucy import persona_v1

    assert A.LUCY.persona == persona_v1.SHARED and A.LUCY.talk_persona == persona_v1.VOICE


# ================================================================== warmth and address
def test_name_and_forms_are_one_pool_with_reciprocity():
    t = SYNTH.render()
    assert '"Sam", "young man", "darling", "love"' in t and "the name is not the default" in t
    assert "reciprocate in kind" in t
    assert "Use it occasionally" not in t and "sparingly" not in t  # duplicated restraints
    assert "close and affectionate" in t and "analysis included" in t


def test_reserved_or_no_forms_get_no_reciprocity_prompt():
    reserved = dataclasses.replace(SYNTH, familiarity="reserved")
    assert "reciprocate" not in reserved.render()
    bare = dataclasses.replace(SYNTH, forms_of_address=())
    t = bare.render()
    assert "No familiar forms of address or endearments." in t and "reciprocate" not in t
    assert '"Sam"' in t


@pytest.mark.parametrize("status", ["missing", "not_configured", "invalid:schema"])
def test_missing_or_invalid_profile_falls_back_to_neutral(status):
    p = OP.OwnerProfile(status)
    assert p.render() == OP.NEUTRAL
    text = A.LUCY.instructions_for("talk", p)
    assert OP.NEUTRAL in text and "Ways the owner is happy to be addressed" not in text
    assert A.LUCY_CHARACTER in text  # the character stays; only the address is neutral


def test_every_familiarity_and_banter_value_is_explained():
    assert set(OP.FAMILIARITY_MEANS) == set(OP.FAMILIARITY)
    assert set(OP.BANTER_MEANS) == set(OP.BANTER)


# ================================================================== contradictions removed
def test_the_talk_layer_no_longer_contradicts_the_persona_or_the_shaper():
    t = A.TALK_LAYER
    assert "'great question' habit" not in t  # the persona's own example uses it
    assert "forty-five per cent" not in t  # numbers are no longer spelled out
    assert "write them as figures" in t and "never spelled out in words" in t
    assert "Each with its referent" in t


def test_football_analysis_is_not_where_banter_stops():
    assert "Football analysis is not one of the 'serious answers'" in A.LUCY_CHARACTER
    assert "money and paid checks" in A.LUCY_CHARACTER  # restraint kept where it matters


# ================================================================== safeguards preserved
@pytest.mark.parametrize("mode", ["chat", "talk"])
def test_analytical_collaborative_and_paid_check_rules_are_all_still_there(mode):
    text = A.LUCY.instructions_for(mode, SYNTH)
    assert A.COLLABORATION_RULES in text and A.SIZING_PRINCIPLE in text
    assert "evidence-led, not evidence-restricted" in text
    assert "Never mechanically split the difference" in text  # persona (judgement)
    assert "Never say a paid check has started, is running or has finished" in text
    if mode == "talk":
        assert "never starts from speech" in text and "is not that confirmation" in text
    else:
        assert "starts automatically after this reply" in text
    assert "Never invent a past conversation, memory or fact for a joke" in text


# ================================================================== Jenkins isolation
def test_another_assistant_inherits_neither_the_character_nor_the_profile():
    jenkins = dataclasses.replace(A.LUCY, key="jenkins", display_name="Jenkins",
                                  persona="Jenkins persona.", talk_persona="",
                                  character="")  # fmt: skip
    text = jenkins.instructions_for("chat", SYNTH)
    assert A.LUCY_CHARACTER not in text
    assert inspect.signature(A.Assistant).parameters["character"].default == ""
    from diski9.lucy import engine

    src = inspect.getsource(engine)  # the profile is read for Lucy's key only
    block = ('if assistant.key == "lucy":\n        from .owner_profile import for_owner\n\n'
             "        profile = for_owner(owner.user_id)")  # fmt: skip
    assert block in src


# ================================================================== size
def test_instruction_growth_is_small_and_bounded():
    for mode, before in (("chat", 32_519), ("talk", 33_759)):  # WP-C baseline (synthetic)
        now = len(A.LUCY.instructions_for(mode, SYNTH))
        assert now - before < 2_000, (mode, now - before)


# ================================================================== spoken numbers
def _digits(s: str) -> list[str]:
    return re.findall(r"\d+", s)


@pytest.mark.parametrize("text,spoken", [
    ("A 1/420 chance of landing all nine.", "A 1 in 420 chance of landing all nine."),
    ("The probability is 1/45, or 1/1,000 at worst.",
     "The probability is 1 in 45, or 1 in 1,000 at worst."),
    ("That check costs about US$0.30.", "That check costs about 30 US cents."),
    ("We have US$16.62 left of $25.", "We have 16 US dollars 62 left of 25 dollars."),
    ("US$1.00 and US$0.01.", "1 US dollar and 1 US cent."),
])  # fmt: skip
def test_new_spoken_forms(text, spoken):
    assert shape(text) == spoken


@pytest.mark.parametrize("text", [
    "Kick-off 18/12/2026.", "On 1/12 they play.", "1/2 the time.",
    "Leeds 58.0 against Fulham 45.8.",
    "They are 1/16 favourites.",  # fractional odds: never said as a chance
    "Your nine-fold is now 1/389.",  # no explicit chance word: left as written
    "Odds of 5/2 and 11/4.",
    "The 1/12 chance date.",  # 1/12 may be a date even beside the word chance
])  # fmt: skip
def test_ambiguous_fractions_dates_and_odds_are_left_as_written(text):
    out = shape(text)
    assert " in " not in out.replace("in the", "") and "dollar" not in out
    assert re.findall(r"\d+/\d+", text) == re.findall(r"\d+/\d+", out)


@pytest.mark.parametrize("text,must", [
    ("Leeds 1.92 to win.", "1 point 9 2"),  # decimal odds keep every digit
    ("Fatigue -0.05 goals, \u22120.10 at most.", "minus 0 point 0 5 goals, minus 0 point 1 0"),
    ("A 3.2pp gap; the draw at 27.7%.", "3 point 2 percentage points gap; the draw at 27 point 7 percent"),
])  # fmt: skip
def test_meaning_preserving_forms_for_odds_signs_and_percent_versus_points(text, must):
    assert must in shape(text)


def test_talk_asks_for_explicit_chances_and_decimal_odds():
    assert "Write a one-in-N chance as '1 in 420'" in A.TALK_LAYER
    assert "1/420," not in A.TALK_LAYER.split("Write a one-in-N")[0]


@pytest.mark.parametrize("text", [
    "Leeds 1.92, the draw 22.0% and Fulham 19.7%; Power 64.5 vs 45.6.",
    "Your Foundation goes from 19.5% to about 21.1%; the nine-fold's chance from 1/420 to 1/389.",
    "Fatigue -0.05 goals, maybe -0.10; a 3.2pp gap.",
])  # fmt: skip
def test_spoken_form_keeps_every_digit_in_order(text):
    """No value is changed for speech: the digits of the screen text survive, in order
    (money is checked case by case above)."""
    out = shape(text)
    assert "".join(_digits(text)) == "".join(_digits(out))


def test_streaming_still_equals_whole_reply_shaping_with_the_new_rules():
    text = ("The nine-fold's chance is 1/389. That check costs US$0.30. Leeds 1.92 and Fulham "
            "19.7%. We have US$16.62 left. They are 1/16 favourites.")  # fmt: skip
    assert " ".join(segments(text)) == shape(text)
    for cut in range(1, len(text)):
        from diski9.lucy.speech import SentenceStreamer

        st = SentenceStreamer()
        out = st.feed(text[:cut]) + st.feed(text[cut:]) + st.flush()
        assert " ".join(out) == shape(text), cut
