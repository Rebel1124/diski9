"""Speech-recognition test phrases (Test 4) and scoring, scorer version 2.

Each phrase carries target terms. A term is a hit when it appears in what was heard for
that phrase after normalisation. Version 2 (owner-approved corrections after Test 4 run 1):

* Normalisation accepts only genuinely equivalent forms: case, accents, punctuation and
  hyphens; number words and digits ("two point five" = "2.5", "Ligue One" = "Ligue 1",
  "forty-three percent" = "43%"); and compounds written with or without a space or
  hyphen ("wing-backs" = "wingbacks" = "wing backs"). Matching is on whole tokens, so a
  term never matches inside a longer word ("odds" does not match "goddess").
* A phrase completes when its last content word is heard among the last few words
  (end anchor), or when at least as many words as the phrase contains have been heard
  (full length, any number of turns), or when the owner presses Next (with a short grace
  period so late words stay with that phrase). Word share alone never completes a
  phrase; the earlier "three fragments" limit is removed.
* Identical consecutive final turns are counted once. Only final user turns are fed in;
  interim transcripts never reach the scorer.
* Every target term is sent as a keyterm (lower-case football terms included).

Only hit/miss per term is stored; transcripts are not persisted.
"""

from __future__ import annotations

import re
import unicodedata

SCORER_VERSION = "v2"

# (phrase to read aloud, target terms)
PHRASES = [
    ("Lucy, open the Match Lab for this fixture.", ["Lucy", "Match Lab"]),
    (
        "What's my Form Score for the Diski 9 Weekly Challenge?",
        ["Form Score", "Diski 9", "Weekly Challenge"],
    ),
    ("Save this to Your View once I'm happy.", ["Your View"]),
    ("Check the Screener for the Training Ground examples.", ["Screener", "Training Ground"]),
    ("How many virtual credits are in my portfolio?", ["virtual credits", "portfolio"]),
    ("Mamelodi Sundowns host Kaizer Chiefs on Saturday.", ["Mamelodi Sundowns", "Kaizer Chiefs"]),
    ("Orlando Pirates against Stellenbosch is the late game.", ["Orlando Pirates", "Stellenbosch"]),
    ("Marumo Gallants play Chippa United in the PSL.", ["Marumo Gallants", "Chippa United", "PSL"]),
    ("Chelsea versus Liverpool at Stamford Bridge.", ["Chelsea", "Liverpool", "Stamford Bridge"]),
    ("Bologna face AS Roma in Serie A.", ["Bologna", "Roma", "Serie A"]),
    ("Bayern München against Paderborn in the Bundesliga.", ["Bayern", "Paderborn", "Bundesliga"]),
    (
        "Toulouse host Paris Saint-Germain in Ligue 1.",
        ["Toulouse", "Paris Saint-Germain", "Ligue 1"],
    ),
    ("Is Teboho Mokoena fit to start?", ["Teboho Mokoena"]),
    ("Ronwen Williams kept another clean sheet.", ["Ronwen Williams", "clean sheet"]),
    ("Martin Ødegaard and Bukayo Saka both trained today.", ["Odegaard", "Saka"]),
    ("Their expected goals are one point four.", ["expected goals"]),
    ("Their xG was well below the league average.", ["xG"]),
    ("The home win probability is forty-six percent.", ["probability"]),
    ("Is there positive expected value at those odds?", ["expected value", "odds"]),
    ("Compare the margin-removed market probability.", ["margin-removed", "market probability"]),
    (
        "Both teams to score and over two point five goals.",
        ["both teams to score", "over two point five"],
    ),
    ("They switched to a back three with wing-backs.", ["back three", "wing-backs"]),
    ("A high press and a low block in the second half.", ["high press", "low block"]),
    (
        "Fixture congestion and squad rotation matter here.",
        ["fixture congestion", "squad rotation"],
    ),
    ("Head-to-head results and league position.", ["head-to-head", "league position"]),
    (
        "The Betway Premiership and the Motsepe Foundation Championship.",
        ["Betway Premiership", "Motsepe Foundation Championship"],
    ),
    ("Bafana Bafana's assistant coach watched the derby.", ["Bafana Bafana", "derby"]),
    (
        "Suspensions after a red card and yellow card accumulation.",
        ["suspensions", "red card", "yellow card"],
    ),
]

KEYTERMS = sorted({t for _, ts in PHRASES for t in ts} | {"Diski 9", "xG", "PSL"})

_UNITS = {
    w: i
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ]
    )
}
_TENS = {
    w: 10 * i
    for i, w in enumerate(
        ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    )
    if w != "_"
}
_STOP = {
    "a",
    "an",
    "the",
    "and",
    "on",
    "in",
    "at",
    "to",
    "of",
    "for",
    "with",
    "is",
    "are",
    "was",
    "this",
    "that",
    "both",
    "my",
    "i",
    "its",
    "it",
    "s",
    "m",
    "here",
}


def _numbers(tokens: list[str]) -> list[str]:
    """Number words to digits: 'forty three' -> '43', 'one point four' -> '1.4'."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in _TENS or t in _UNITS:
            val = _TENS.get(t, _UNITS.get(t))
            j = i + 1
            if (
                t in _TENS
                and j < len(tokens)
                and tokens[j] in _UNITS
                and 0 < _UNITS[tokens[j]] < 10
            ):
                val += _UNITS[tokens[j]]
                j += 1
            num = str(val)
            if j + 1 < len(tokens) and tokens[j] == "point" and tokens[j + 1] in _UNITS:
                num += "." + str(_UNITS[tokens[j + 1]])
                j += 2
            out.append(num)
            i = j
            continue
        out.append(t)
        i += 1
    return out


def tokens(s: str) -> list[str]:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ø", "o")
    s = re.sub(r"\b(per cent|percent)\b", " % ", s)
    s = re.sub(r"(\d)\s*%", r"\1 %", s)
    s = re.sub(r"\bx\s*g\b", "xg", s)
    s = re.sub(r"(?<=\d)\.(?=\d)", "<pt>", s)  # keep decimal points
    s = re.sub(r"[^a-z0-9%<>]+", " ", s.replace("-", " "))
    toks = [t.replace("<pt>", ".") for t in s.split()]
    toks = _numbers(toks)
    out = []
    for t in toks:  # '43 %' -> '43%'
        if t == "%" and out and re.fullmatch(r"[0-9.]+", out[-1]):
            out[-1] += "%"
        else:
            out.append(t)
    return out


def norm(s: str) -> str:
    return " ".join(tokens(s))


def _match(heard: list[str], target: list[str]) -> bool:
    n = len(target)
    if n == 0:
        return False
    for i in range(len(heard)):
        if heard[i : i + n] == target:
            return True
    if n > 1 or len(target[0]) > 6:  # compounds: allow joined/split forms, token-aligned
        joined = "".join(target)
        for i in range(len(heard)):
            acc = ""
            for k in range(i, min(len(heard), i + n + 1)):
                acc += heard[k]
                if acc == joined:
                    return True
                if len(acc) >= len(joined):
                    break
    return False


def score(transcript: str, targets: list[str]) -> list[tuple[str, bool]]:
    heard = tokens(transcript)
    return [(term, _match(heard, tokens(term))) for term in targets]


def term_count() -> int:
    return sum(len(ts) for _, ts in PHRASES)


def end_anchor(phrase: str, targets: list[str] | None = None) -> str:
    """The token that marks the end of a phrase: the later of its last content token and
    the last token of its last target term ('Serie A' ends on 'a'). Two-token anchors
    ended phrases early when a word such as 'goals', 'league' or 'card' also appears
    mid-phrase."""
    toks = tokens(phrase)
    idx = max(i for i, t in enumerate(toks) if t not in _STOP)
    for term in targets or []:
        tt = tokens(term)
        for i in range(len(toks) - len(tt), -1, -1):
            if toks[i : i + len(tt)] == tt:
                idx = max(idx, i + len(tt) - 1)
                break
    return toks[idx]


class TermScorer:
    """Scores spoken test phrases in order (see module docstring for the rules)."""

    ANCHOR_WINDOW = 3  # the anchor must be among the last few words heard
    GRACE_S = 1.5

    def __init__(self, phrases=PHRASES):
        self.phrases = list(phrases)
        self.i = 0
        self._buf: list[str] = []
        self._closing_until: float | None = None

    @property
    def done(self) -> bool:
        return self.i >= len(self.phrases)

    @property
    def current(self) -> str | None:
        return None if self.done else self.phrases[self.i][0]

    @property
    def closing(self) -> bool:
        return self._closing_until is not None

    def _complete(self, how: str) -> dict:
        phrase, targets = self.phrases[self.i]
        heard = " ".join(self._buf)
        result = {
            "index": self.i,
            "phrase": phrase,
            "heard": heard,
            "fragments": len(self._buf),
            "completed_by": how,
            "results": score(heard, targets),
        }
        self.i += 1
        self._buf = []
        self._closing_until = None
        return result

    def feed(self, text: str) -> dict | None:
        """Add one FINAL user turn; return a result when the phrase completes."""
        if self.done or not text.strip():
            return None
        if self._buf and norm(text) == norm(self._buf[-1]):
            return None  # repeated identical final turn
        self._buf.append(text.strip())
        if self.closing:
            return None  # late words during the Next grace period stay with this phrase
        phrase, targets = self.phrases[self.i]
        heard = tokens(" ".join(self._buf))
        if end_anchor(phrase, targets) in heard[-self.ANCHOR_WINDOW :]:
            return self._complete("anchor")
        if len(heard) >= len(tokens(phrase)):
            return self._complete("length")
        return None

    def request_next(self, now: float) -> bool:
        """Owner pressed Next. Ignored when nothing has been heard for this phrase."""
        if self.done or not self._buf:
            return False
        self._closing_until = now + self.GRACE_S
        return True

    def finish_next(self, now: float) -> dict | None:
        if self._closing_until is None or now < self._closing_until:
            return None
        return self._complete("manual")
