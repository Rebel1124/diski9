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
* ``stop``: "stop", "wait", "hold on"... Lucy stops speaking and listens; no paid turn
  (there is nothing to answer).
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
})  # fmt: skip
STOP_PHRASES = frozenset({
    "stop", "stop it", "stop please", "please stop", "stop talking", "stop there",
    "okay stop", "ok stop", "wait", "wait wait", "wait a second", "wait a moment",
    "wait a minute", "wait a sec", "hold on", "hang on", "hold on a second",
    "hang on a second", "hold on a sec", "hang on a sec", "one moment", "one second",
    "just a second", "just a moment", "pause", "quiet", "be quiet", "shush", "shh",
    "enough", "that's enough", "lucy stop", "stop lucy", "wait lucy", "hold on lucy",
})  # fmt: skip
KINDS = ("ack", "continue", "stop", "turn")
_KEEP = re.compile(r"[^a-z0-9'\-\s]")


def normalise(text: str) -> str:
    t = (text or "").casefold().replace("’", "'")
    t = _KEEP.sub(" ", t)
    return " ".join(t.split())


def classify(text: str) -> str:
    """``ack`` | ``continue`` | ``stop`` | ``turn`` (see the module notes)."""
    raw = text or ""
    if "?" in raw:  # "right?", "and?", "really?" are questions: ordinary turns
        return "turn"
    t = normalise(raw)
    if not t:
        return "turn"  # nothing recognisable: never treated as a command
    if t in STOP_PHRASES:
        return "stop"
    if t in CONTINUE_PHRASES:
        return "continue"
    if t in ACK_PHRASES:
        return "ack"
    words = t.split()
    if len(words) <= 3 and len(set(words)) == 1 and words[0] in ACK_WORDS:
        return "ack"  # "yeah", "yeah yeah", "mm mm"
    return "turn"


def passes_over_speech(text: str) -> bool:
    """While Lucy is speaking or preparing an answer: an utterance that should not take
    the turn (she carries on). Commands and everything else do take it."""
    return classify(text) in ("ack", "continue")


__all__ = ["ACK_PHRASES", "ACK_WORDS", "CONTINUE_PHRASES", "KINDS", "STOP_PHRASES",
           "classify", "normalise", "passes_over_speech"]  # fmt: skip
