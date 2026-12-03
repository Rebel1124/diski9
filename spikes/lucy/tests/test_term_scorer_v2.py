"""Scorer v2 (owner-approved corrections after Test 4 run 1). Offline only."""

import pytest
from conftest import SPIKE

from lucy_spike import metrics_log, terms

P = dict(terms.PHRASES)


def scorer_for(phrase, *more):
    return terms.TermScorer([(phrase, P[phrase]), *[(m, P[m]) for m in more]])


# ---------------------------------------------------------------- A: early advance
@pytest.mark.parametrize(
    "phrase,first,rest,term",
    [
        (
            "Chelsea versus Liverpool at Stamford Bridge.",
            "Chelsea versus Liverpool at",
            "Stamford Bridge.",
            "Stamford Bridge",
        ),
        (
            "Is there positive expected value at those odds?",
            "Is there positive expected value",
            "at those odds?",
            "odds",
        ),
        (
            "They switched to a back three with wing-backs.",
            "They switched to a back three",
            "with wing backs.",
            "wing-backs",
        ),
        (
            "Head-to-head results and league position.",
            "Head to head results and",
            "league position.",
            "league position",
        ),
    ],
)
def test_run1_early_advance_cases_now_wait_for_the_end(phrase, first, rest, term):
    nxt = "Bologna face AS Roma in Serie A."
    s = scorer_for(phrase, nxt)
    assert s.feed(first) is None  # no premature scoring
    r = s.feed(rest)
    assert r["completed_by"] == "anchor" and dict(r["results"])[term] is True
    # nothing carried into the next phrase
    r2 = s.feed("Bologna face AS Roma in Serie A.")
    assert r2["heard"] == "Bologna face AS Roma in Serie A." and r2["fragments"] == 1


def test_no_prefix_of_any_phrase_completes_with_a_target_unheard():
    for phrase, targets in terms.PHRASES:
        toks = terms.tokens(phrase)
        for k in range(1, len(toks)):
            r = terms.TermScorer([(phrase, targets)]).feed(" ".join(toks[:k]))
            if r:
                assert all(hit for _, hit in r["results"]), (phrase, k)


def test_many_short_fragments_do_not_force_completion():
    phrase = "Fixture congestion and squad rotation matter here."
    s = scorer_for(phrase)
    for frag in ("Fixture", "congestion", "and", "squad"):  # 4 fragments, still short
        assert s.feed(frag) is None
    r = s.feed("rotation matter here")
    assert r["completed_by"] == "anchor" and all(h for _, h in r["results"])


def test_full_length_completes_when_last_word_is_misheard():
    phrase = "Ronwen Williams kept another clean sheet."
    r = scorer_for(phrase).feed("Ronwen Williams kept another clean sheep")
    assert r["completed_by"] == "length"
    assert dict(r["results"]) == {"Ronwen Williams": True, "clean sheet": False}


def test_repeated_identical_final_turn_counted_once():
    phrase = "Chelsea versus Liverpool at Stamford Bridge."
    s = scorer_for(phrase)
    assert s.feed("Chelsea versus") is None
    assert s.feed("Chelsea versus.") is None  # duplicate final turn ignored
    r = s.feed("Liverpool at Stamford Bridge")
    assert r["heard"] == "Chelsea versus Liverpool at Stamford Bridge" and r["fragments"] == 2


# ---------------------------------------------------------------- manual Next
def test_next_ignored_when_nothing_heard():
    s = scorer_for("Ronwen Williams kept another clean sheet.")
    assert s.request_next(now=0.0) is False and s.i == 0


def test_next_grace_keeps_late_words_with_the_phrase_and_does_not_contaminate():
    a = "Ronwen Williams kept another clean sheet."
    b = "Is Teboho Mokoena fit to start?"
    s = scorer_for(a, b)
    assert s.feed("Ronwen Williams kept") is None
    assert s.request_next(now=10.0) is True
    assert s.finish_next(now=10.5) is None  # still in grace period
    assert s.feed("another clean sheep") is None  # late words stay with phrase a
    r = s.finish_next(now=11.6)
    assert r["completed_by"] == "manual" and r["index"] == 0
    assert dict(r["results"]) == {"Ronwen Williams": True, "clean sheet": False}
    assert s.current == b and s._buf == []  # next phrase starts clean
    r2 = s.feed("Is Teboho Mokoena fit to start?")
    assert r2["index"] == 1 and dict(r2["results"])["Teboho Mokoena"] is True


# ---------------------------------------------------------------- B: normalisation
@pytest.mark.parametrize(
    "heard,term",
    [
        ("both teams to score and over 2.5 goals", "over two point five"),
        ("a back three with wingbacks", "wing-backs"),
        ("a back three with wing backs", "wing-backs"),
        ("Toulouse host PSG in Ligue One", "Ligue 1"),
        ("the probability is 43%", "forty-three percent"),
        ("the probability is 43 per cent", "forty-three percent"),
        ("their expected goals are 1.4", "one point four"),
        ("Martin Ødegaard trained", "Odegaard"),
        ("Paris Saint Germain", "Paris Saint-Germain"),
        ("their x G was low", "xG"),
        ("the Diski nine weekly challenge", "Diski 9"),
    ],
)
def test_genuine_equivalents_are_hits(heard, term):
    assert terms.score(heard, [term]) == [(term, True)]


@pytest.mark.parametrize(
    "heard,term",
    [
        ("a goddess of football", "odds"),  # no match inside a longer word
        ("an aroma of coffee", "Roma"),
        ("Bologna face series A", "Serie A"),  # different word stays a miss
        ("Bayer Leverkusen", "Bayern"),
        ("Ligue 2 is lower", "Ligue 1"),  # different number stays a miss
        ("over 3.5 goals", "over two point five"),
        ("over 25 goals", "over two point five"),
        ("the back of the net three times", "back three"),
    ],
)
def test_non_equivalents_stay_misses(heard, term):
    assert terms.score(heard, [term]) == [(term, False)]


# ---------------------------------------------------------------- C: keyterms
def test_every_target_term_is_sent_as_a_keyterm():
    targets = {t for _, ts in terms.PHRASES for t in ts}
    assert targets <= set(terms.KEYTERMS)
    for lower in ("league position", "squad rotation", "odds", "over two point five", "wing-backs"):
        assert lower in terms.KEYTERMS
    assert len(" ".join(terms.KEYTERMS).split()) < 300  # well under Deepgram's 500 tokens


# ---------------------------------------------------------------- versioning
def test_run1_v1_results_kept_separate_from_v2(tmp_path):
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    for hit in [True] * 48 + [False] * 10:  # run 1 shape: no "sv" field
        log.write("term", hit=hit, keyterms=True, label="t")
    for hit in [True] * 55 + [False] * 3:
        log.write("term", hit=hit, keyterms=True, label="t", sv="v2", completed="anchor")
    s = metrics_log.summarise(tmp_path / "m.jsonl")
    assert s["term_v1_accuracy_keyterms_on"]["n"] == 58
    assert round(s["term_v1_accuracy_keyterms_on"]["rate"], 4) == 0.8276
    assert s["term_accuracy_keyterms_on"]["n"] == 58
    assert round(s["term_accuracy_keyterms_on"]["rate"], 4) == round(55 / 58, 4)
    assert s["term_completed_by_keyterms_on"]["anchor"] == 58


def test_run1_record_preserved_in_plan():
    plan = (SPIKE / "LIVE_TEST_PLAN.md").read_text()
    assert "OFF 40/58 (68.97 %), ON 48/58 (82.76 %)" in plan
