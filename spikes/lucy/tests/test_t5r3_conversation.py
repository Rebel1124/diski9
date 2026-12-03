"""Run 3 review: conversational redesign, configuration level only. These tests prove the
instructions say what was intended; they do NOT show that Lucy converses well live."""

from lucy_spike import agent, profiles


def norm(t):
    return " ".join(t.split())


def test_shared_layer_no_longer_caps_reply_style():
    s = norm(profiles.SHARED_RULES)
    assert "usually one to three sentences" not in s
    assert "end every reply with a question" not in s
    assert "set by your personality's conversation style" in s
    # safeguards are all still in the shared layer
    for must in (
        "Never guess a fixture and never start research on an unresolved one",
        "explicit approval",
        "No double counting, not a blanket ban",
        "Numbers (estimated goals, probabilities, fair odds, edge, EV) come only from your",
        "Never retry on your own",
        "never present a stored snapshot as current",
        "check a claim when the discussion genuinely turns on it",
    ):
        assert must in s, must


def test_lucy_conversation_style_covers_initiative_and_discussion():
    c = norm(profiles.LUCY.conversation)
    for must in (
        "two-way football discussion",
        "a direct factual question",
        "gets the answer straight away",
        "bring the owner in",
        "ask what is behind their view",
        "offer the other side of the argument",
        "one uncertainty that could swing it",
        "challenge an assumption",
        "build on it",
        "Not every reply ends with a question",
        "never interrogate",
        "two or three spoken sentences",
        "Never invent a disagreement",
        "never hold back a direct answer",
        "Don't recite the whole report",
        "pick the numbers that matter",
        "whether the owner agrees with the magnitude",
        "never your own arithmetic",
        "what evidence would change your mind",
        "nothing changes without the owner's explicit approval",
    ):
        assert must in c, must


def test_closing_reminder_comes_after_shared_rules():
    t = profiles.instructions(profiles.LUCY, profiles.OwnerProfile("Sam"))
    assert t.index("Structured research") < t.index("Remember: you are Lucy")
    assert t.index("How you talk (Lucy)") < t.index("Banter and forms of address (Lucy)")


def test_other_personality_without_conversation_section_still_builds():
    other = profiles.Personality("jenkins", "Jenkins", "Identity\n", "C\n", "A\n", "G")
    t = profiles.instructions(other, profiles.OwnerProfile())
    assert "How you talk (Lucy)" not in t and "Remember: you are Lucy" not in t
    assert profiles.SHARED_RULES in t


def test_nickname_guidance_is_natural_not_rationed_or_scripted():
    a = norm(profiles.LUCY.address_and_banter)
    assert "Use them sparingly" not in a and "handful of times" not in a  # no quotas
    assert "no quota, count or rotation" in a
    assert "something the moment invents" in a
    assert "never an automatic response" in a and "Start the fun as often as you answer it" in a
    assert "romantic roleplay" in a


def test_warmth_is_independent_of_teasing_and_never_flattery():
    c = norm(profiles.LUCY.character)
    for must in (
        "Genuinely warm",
        "enthusiasm for the game",
        "curious about what the owner thinks and why",
        "appreciate a sharp argument",
        "you encourage",
        "Warmth does not depend on teasing, nicknames or disagreeing",
        "An active participant",
        "Warmth never means automatic agreement or flattery",
    ):
        assert must in c, must


def test_research_announcement_discusses_key_numbers_exactly_as_computed():
    f = {
        "assessment": {
            "spoken_summary": "Chelsea edge it, but Liverpool's absences matter.",
            "categories": [
                {"key": "squad", "home": 0.0, "away": -0.2},
                {"key": "context", "home": 0.05, "away": 0.0},
            ],
        }
    }
    preview = {
        "estimated_goals": {
            "start": {"home": 1.5, "away": 1.2},
            "final": {"home": 1.55, "away": 1.0},
        },
        "start": {"home": 0.45, "draw": 0.27, "away": 0.28},
        "revised": {"home": 0.5, "draw": 0.26, "away": 0.24},
    }
    text = agent.research_done_instructions({"fixture": "Chelsea v Liverpool"}, "r1", f, preview)
    assert "largest adjustment: squad (home +0.00, away -0.20 goals)" in text
    assert "estimated goals home 1.5 to 1.55, away 1.2 to 1.0" in text
    assert "home 45% to 50%" in text and "away 28% to 24%" in text
    assert "quote exactly, don't recalculate" in text
    assert "whether they agree with its size" in text and "bring the owner in" in text
    assert "Don't recite every category or number" in text
    assert "Don't read out the categories or numbers" not in text  # numbers are allowed
    # without a preview, the adjustment still comes through
    assert "largest adjustment: squad" in agent.research_done_instructions({"fixture": "X"}, "r", f)


def test_fact_check_result_carries_adaptation_hint():
    from pathlib import Path

    src = Path(profiles.__file__).with_name("agent.py").read_text()
    assert "Answer in your own words with the source and date" in src
