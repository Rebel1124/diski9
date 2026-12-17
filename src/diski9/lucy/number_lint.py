"""Unlabelled-number lint for Lucy's replies (CP9.8 K3; review s.9). A DIAGNOSTIC aid only.

It flags runs of two or more numbers whose clauses carry no referent (whose or what they
are), such as "45%, 28% and 27%" or "1.6 goals, 1.1 goals". It never changes, blocks or
regenerates a reply and makes no model call; the count goes to the content-free timeline.
Its absence is not proof that every material number has a clear referent: the spoken
guidance in the instructions is the actual requirement.

Not flagged: scores ("2-1"), years, clock times, dates with a month name, and any number
whose clause names something ("Newcastle 45%", "the draw 28%", "over 2.5 at 1.90").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?%?(?!\w|\.\d)")
_SCORE = re.compile(r"\b\d{1,2}\s?[-–]\s?\d{1,2}\b")
_TIME = re.compile(r"\b\d{1,2}:\d{2}\b")
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_MARKET = re.compile(r"\b(over|under)\s+\d+(?:\.\d+)?\b", re.I)  # "over 2.5" names a market
_CLAUSE = re.compile(r"[,;:]| and | or | to | versus | vs\.? | then | against ", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
# words that say nothing about WHOSE or WHAT a number is
FILLER = frozenset({
    "per", "cent", "percent", "pc", "about", "around", "roughly", "approximately", "just",
    "nearly", "almost", "only", "some", "goals", "goal", "points", "point", "the", "a",
    "an", "at", "is", "are", "was", "were", "be", "on", "of", "with", "by", "it", "its",
    "that", "this", "so", "here", "there", "now", "then", "and", "or", "plus", "minus",
    "percentage", "probability", "chance", "odds", "price", "rating", "ratings",
})  # fmt: skip


@dataclass(frozen=True)
class Finding:
    runs: int  # runs of 2+ consecutive unlabelled numbers
    numbers: int  # numbers in those runs


def _strip(text: str) -> str:
    text = _MARKET.sub(r"\1 line", text)
    for pat in (_SCORE, _TIME, _YEAR):
        text = pat.sub(" ", text)
    return text


def _labelled(clause: str) -> bool:
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", clause)
    return any(w.casefold() not in FILLER for w in words)


def check(text: str) -> Finding:
    """A run: numbers in consecutive clauses where only the first (if any) carries a
    label - "45%, 28% and 27%", "Power 68 against 54", "by 0.05, then 0.10"."""
    runs = numbers = 0

    def close(streak: int) -> None:
        nonlocal runs, numbers
        if streak >= 2:
            runs, numbers = runs + 1, numbers + streak

    for sentence in _SENTENCE.split(_strip(text or "")):
        streak = 0
        for clause in _CLAUSE.split(sentence):
            n = len(_NUM.findall(clause))
            if n == 0:
                continue  # a clause without numbers neither breaks nor extends a run
            if _labelled(clause):
                close(streak)
                streak = n  # its own number is labelled; any more in it are not
            else:
                streak += n
        close(streak)
    return Finding(runs, numbers)


__all__ = ["FILLER", "Finding", "check"]
