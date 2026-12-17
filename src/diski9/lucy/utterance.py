"""Deterministic classification of short spoken utterances (CP9.8 Gate L1 correction C3,
P9-CP98-L1-CORR-AUTH). No model, no provider call, no storage.

The owner's instruction: clearly identifiable acknowledgements said while Lucy is speaking
("yeah", "mm-hmm") should not start a paid turn; meaningful commands ("stop", "wait") must
stay effective; short substantive contributions ("why?", "which team?", "I disagree",
"no") are ordinary turns; and where the intent is ambiguous nothing is discarded.

So the lists are closed and exact (whole utterance, after normalising case, spacing and
punctuation), never a length or word-count rule:

* ``ack``: a closed list of acknowledgements and their simple repetitions ("yeah yeah").
  Only while Lucy is speaking or preparing an answer is an acknowledgement passed over;
  said afterwards (for instance in answer to her question) it is an ordinary turn.
* ``continue``: "go on", "carry on", "keep going"... While Lucy is speaking, she simply
  carries on; once she has stopped, it is an ordinary turn (she continues from the
  conversation, including the "interrupted here" record).
* ``stop``: "stop", "stop talking"... Lucy stops speaking; an answer she owes is kept, and
  she speaks again only when the owner deliberately re-engages (K2, review s.6.1).
* ``wait``: "wait", "hold on", "hang on"... a temporary pause: only "go on" (and the like)
  or speech that names Lucy ends it (K2, review s.6.2).
* ``presence``: "Lucy?", "are you there?": a fixed short reply; an owed answer is kept.
* ``correction`` (K2 closure C1): a material correction or revised assumption ("Actually,
  assume he's unavailable", "No, I meant Leeds, not Newcastle", "that should be 0.10, not
  0.05", "make that the away team rather than the home team"); wording that asks for an
  additional comparison or scenario ("And suppose...", "let's also assume... compare
  both") is never one.
* ``change``: an explicit change of intention ("forget that", "never mind", "let's talk
  about ..."), optionally after a lead word; "actually" or "instead" alone is not one.
* ``turn``: everything else, including any utterance with a question mark, any
  disagreement or negation, and anything not on the lists.
"""

from __future__ import annotations

import re

ACK_WORDS = frozenset({
    "yeah", "yea", "yep", "yup", "mm", "mmm", "mhm", "mm-hmm", "mm-hm", "uh-huh", "hmm",
    "right", "okay", "ok", "alright", "sure", "cool", "nice", "great", "true", "exactly",
    "indeed", "absolutely", "definitely", "totally", "interesting", "wow", "ah", "oh",
    "aha", "uh", "um", "er", "erm",
})  # fmt: skip
ACK_PHRASES = frozenset({
    "i see", "got it", "fair enough", "makes sense", "that makes sense", "sounds good",
    "good point", "fair point", "oh okay", "ah okay", "oh ok", "ah ok", "oh right",
    "ah right", "okay sure", "yeah sure", "yeah okay", "okay yeah", "oh nice", "oh wow",
    "right okay", "okay right", "i see okay", "uh huh", "mm hmm", "that's true",
    "that's right", "that's fair", "very true", "fair", "ok cool", "okay cool",
})  # fmt: skip
CONTINUE_PHRASES = frozenset({
    "go on", "carry on", "keep going", "continue", "go ahead", "please continue",
    "please go on", "yeah go on", "yes go on", "go on then", "okay go on", "ok go on",
    "carry on please", "go on please", "keep talking", "and then", "please carry on",
    "you can carry on", "you can continue", "you can go on", "carry on lucy", "go on lucy",
    "continue lucy", "lucy go on", "lucy carry on", "lucy continue", "sorry go on",
    "sorry carry on", "okay carry on", "ok carry on", "right go on", "right carry on",
})  # fmt: skip
# K2 (owner review s.6): Stop ends speech and keeps the answer, with no automatic resumption;
# Wait / Hold on is a temporary pause (the owner may be talking to an audience).
STOP_PHRASES = frozenset({
    "stop", "stop it", "stop please", "please stop", "stop talking", "stop there",
    "okay stop", "ok stop", "quiet", "be quiet", "shush", "shh", "enough", "that's enough",
    "lucy stop", "stop lucy",
})  # fmt: skip
WAIT_PHRASES = frozenset({
    "wait", "wait wait", "wait a second", "wait a moment", "wait a minute", "wait a sec",
    "hold on", "hang on", "hold on a second", "hang on a second", "hold on a sec",
    "hang on a sec", "one moment", "one second", "just a second", "just a moment", "pause",
    "wait lucy", "hold on lucy", "hang on lucy", "lucy wait", "lucy hold on",
    "lucy hang on",
})  # fmt: skip
# "Lucy?", "are you there?": answered with a fixed short reply; an owed answer is kept
PRESENCE_PHRASES = frozenset({
    "lucy", "hello", "hello lucy", "hi lucy", "hey lucy", "are you there",
    "are you still there", "you there", "you still there", "still there",
    "lucy are you there", "are you there lucy", "lucy you there", "lucy are you still there",
    "are you still there lucy", "can you hear me", "lucy can you hear me", "anyone there",
})  # fmt: skip
# An explicit change of intention replaces the waiting question. "Actually" or "instead"
# alone never does (review s.3.2): only these openings, after an optional lead word.
CHANGE_OPENINGS = (
    "forget that", "forget it", "forget about that", "never mind", "nevermind",
    "scrap that", "ignore that", "ignore what i said", "change of subject",
    "different question", "let's talk about", "let's move on", "lets talk about",
    "lets move on", "moving on", "new question", "that's not what i asked",
)  # fmt: skip
_LEAD_WORDS = ("actually", "no", "sorry", "okay", "ok", "oh", "right", "lucy", "well")
# K2 closure C1: a material correction or revised assumption to the question Lucy is
# preparing. Closed openings after optional lead words, or the contrast form "<A>, not
# <B>" / "<A> rather than <B>". Wording that asks for an additional comparison or
# scenario is an addition, never a correction; anything ambiguous stays an addition.
CORRECTION_OPENINGS = (
    "i meant", "what i meant", "sorry i meant", "correction", "let me correct that",
    "assume", "let's assume", "lets assume", "suppose", "make that", "that should be",
    "it should be", "i should have said",
)  # fmt: skip
_CORRECTION_LEADS = ("actually", "no", "sorry", "oh", "lucy", "wait", "okay", "ok")
_ADDITIVE = re.compile(
    r"\b(also|and|both|compare|compared|comparing|comparison|scenario|scenarios|"
    r"as well|too|additionally|how would|how does|how do|what would|would that)\b"
)
# the contrast form is a correction only when the utterance IS the contrast ("Leeds, not
# Newcastle."), never inside a longer opinion ("I think Newcastle, not Leeds, will win")
_CONTRAST = re.compile(
    r"^[\w' .-]{1,40}(?:, not| rather than) [\w' .-]{1,40}$"
    r"|^not [\w' .-]{1,40}, (?:but )?[\w' .-]{1,40}$"
)
KINDS = ("ack", "continue", "stop", "wait", "presence", "change", "correction", "turn")
_KEEP = re.compile(r"[^a-z0-9'\-\s]")


def normalise(text: str) -> str:
    t = (text or "").casefold().replace("’", "'")
    t = _KEEP.sub(" ", t)
    return " ".join(t.split())


def _change(t: str) -> bool:
    words = t.split()
    while words and words[0] in _LEAD_WORDS:
        words = words[1:]
    rest = " ".join(words)
    return any(rest == o or rest.startswith(o + " ") for o in CHANGE_OPENINGS)


def _correction(raw: str, t: str) -> bool:
    words = t.split()
    while words and words[0] in _CORRECTION_LEADS:
        words = words[1:]
    rest = " ".join(words)
    if not rest or _ADDITIVE.search(rest) or "?" in (raw or ""):
        # "And suppose...", "let's also assume ... compare both", "Suppose they draw?":
        # an additional scenario or question, never a correction (ambiguity preserves)
        return False
    if any(rest == o or rest.startswith(o + " ") for o in CORRECTION_OPENINGS):
        return True
    if "?" in (raw or ""):
        return False
    words = (raw or "").casefold().replace("’", "'").strip().rstrip(".!").split()
    while words and words[0].strip(",") in _CORRECTION_LEADS:
        words = words[1:]
    return bool(_CONTRAST.match(" ".join(words)))


def classify(text: str) -> str:
    """``ack`` | ``continue`` | ``stop`` | ``wait`` | ``presence`` | ``change`` | ``turn``.

    Presence checks are recognised before the question-mark rule ("Lucy?", "are you
    there?"); otherwise a question mark makes the utterance an ordinary turn."""
    raw = text or ""
    t = normalise(raw)
    if not t:
        return "turn"  # nothing recognisable: never treated as a command
    if t in PRESENCE_PHRASES:
        return "presence"
    if _change(t):
        return "change"
    if _correction(raw, t):
        return "correction"
    if "?" in raw:  # "right?", "and?", "really?" are questions: ordinary turns
        return "turn"
    if t in STOP_PHRASES:
        return "stop"
    if t in WAIT_PHRASES:
        return "wait"
    if t in CONTINUE_PHRASES:
        return "continue"
    if t in ACK_PHRASES:
        return "ack"
    words = t.split()
    if len(words) <= 3 and len(set(words)) == 1 and words[0] in ACK_WORDS:
        return "ack"  # "yeah", "yeah yeah", "mm mm"
    return "turn"


def addressed_to_lucy(text: str) -> bool:
    """While Lucy waits (Wait / Hold on): only speech that names her is for her."""
    return "lucy" in normalise(text).split()


def passes_over_speech(text: str) -> bool:
    """While Lucy is speaking or preparing an answer: an utterance that should not take
    the turn (she carries on). Commands and everything else do take it."""
    return classify(text) in ("ack", "continue")


__all__ = ["ACK_PHRASES", "ACK_WORDS", "CHANGE_OPENINGS", "CONTINUE_PHRASES",
           "CORRECTION_OPENINGS", "KINDS",
           "PRESENCE_PHRASES", "STOP_PHRASES", "WAIT_PHRASES", "addressed_to_lucy",
           "classify", "normalise", "passes_over_speech"]  # fmt: skip
