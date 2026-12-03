"""Speech-recognition test phrases (Stage 2 test C) and scoring.

Each phrase carries one or more target terms. A phrase scores a hit for each target
term found in the final transcript after normalisation (case, punctuation, hyphens,
"x G" -> "xg"). Only hit/miss per term is stored; transcripts are not persisted.
"""

from __future__ import annotations

import re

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

KEYTERMS = sorted(
    {t for _, ts in PHRASES for t in ts if len(t) > 3 and t[0].isupper()}
    | {"Diski 9", "xG", "PSL", "Your View", "Match Lab"}
)


def norm(s: str) -> str:
    s = s.lower().replace("ø", "o").replace("ü", "u").replace("é", "e")
    s = re.sub(r"\bx\s*g\b", "xg", s)
    s = re.sub(r"\bdiski\s*(9|nine)\b", "diski 9", s)
    s = re.sub(r"[-'’.,!?]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def score(transcript: str, targets: list[str]) -> list[tuple[str, bool]]:
    t = f" {norm(transcript)} "
    return [(term, f" {norm(term)} " in t) for term in targets]


def term_count() -> int:
    return sum(len(ts) for _, ts in PHRASES)


class TermScorer:
    """Scores spoken test phrases in order. A phrase can arrive split over several user
    turns (a pause mid-sentence ends a turn); fragments are joined until the text has at
    least MIN_WORD_SHARE of the phrase's words, or MAX_FRAGMENTS turns, then scored."""

    MIN_WORD_SHARE = 0.6
    MAX_FRAGMENTS = 3

    def __init__(self, phrases=PHRASES):
        self.phrases = list(phrases)
        self.i = 0
        self._buf: list[str] = []

    @property
    def done(self) -> bool:
        return self.i >= len(self.phrases)

    @property
    def current(self) -> str | None:
        return None if self.done else self.phrases[self.i][0]

    def feed(self, text: str) -> dict | None:
        """Add one final user turn; return a result dict when the phrase is scored."""
        if self.done or not text.strip():
            return None
        self._buf.append(text.strip())
        phrase, targets = self.phrases[self.i]
        heard = " ".join(self._buf)
        enough = len(norm(heard).split()) >= self.MIN_WORD_SHARE * len(norm(phrase).split())
        if not enough and len(self._buf) < self.MAX_FRAGMENTS:
            return None
        result = {
            "index": self.i,
            "phrase": phrase,
            "heard": heard,
            "fragments": len(self._buf),
            "results": score(heard, targets),
        }
        self.i += 1
        self._buf = []
        return result
