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
* Retest (CP9.1(b)): the production keyterm list ``football-v2`` (benchmark targets plus
  general football vocabulary) and a separately reported supplementary phrase set.

Only hit/miss per term is stored; transcripts are not persisted.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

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

# Historical keyterm list (Test 4 runs 1-2): exactly the benchmark targets.
BENCHMARK_KEYTERMS = sorted({t for _, ts in PHRASES for t in ts} | {"Diski 9", "xG", "PSL"})

# Production football vocabulary (keyterm list "football-v2", CP9.1(b) Test 4 retest).
# Built by category for real conversations, not from the benchmark misses (the per-term
# Run 2 misses were not available when it was written). Principles, following
# Deepgram's keyterm guidance: proper nouns and domain phrases the general model is
# likely to miss; written as they should appear in a formatted transcript; at most 100
# terms per request (the owner's name is added at runtime, so 99 here at most). The
# benchmark targets are kept so the retest stays comparable with Run 2.
_FOOTBALL_ADDITIONS = {
    # South African clubs and competitions beyond the benchmark
    "AmaZulu",
    "Golden Arrows",
    "SuperSport United",
    "Sekhukhune United",
    "Polokwane City",
    "TS Galaxy",
    "Cape Town City",
    "Richards Bay",
    "Nedbank Cup",
    "Carling Knockout",
    "MTN8",
    "CAF Champions League",
    "AFCON",
    # European clubs and competitions Lucy will discuss
    "Real Madrid",
    "Atlético Madrid",
    "Barcelona",
    "Celta Vigo",
    "Manchester City",
    "Manchester United",
    "Arsenal",
    "Tottenham",
    "Newcastle",
    "Aston Villa",
    "Juventus",
    "AC Milan",
    "Napoli",
    "Borussia Dortmund",
    "Bayer Leverkusen",
    "Marseille",
    "PSG",
    "Champions League",
    "Europa League",
    "Premier League",
    "La Liga",
    # analysis and market vocabulary (single everyday words such as "edge" or "Inter"
    # are left out: a boost on a common word risks false substitutions)
    "set piece",
    "goal difference",
    "draw no bet",
    "Asian handicap",
    "over 2.5",
    "under 2.5",
}
FOOTBALL_KEYTERMS = sorted(set(BENCHMARK_KEYTERMS) | _FOOTBALL_ADDITIONS)
KEYTERM_LIST = "football-v2"
KEYTERM_LIMIT = 100  # Deepgram: at most 100 keyterms per request
KEYTERMS = FOOTBALL_KEYTERMS

# ---------------------------------------------------------------- CP9.8 WP-E Option A
# "wpe-dynamic": the production list (``keyterms_for`` for one match), read from a file the
# production command ``python -m diski9.lucy.keyterm_export`` writes. The spike imports
# nothing from production: this format is the whole hand-over, validated strictly here.
# A missing or invalid export is an error, never a fallback to another list.
KEYTERM_LISTS = ("football-v2", "benchmark-v1", "wpe-dynamic")
EXPORT_LIST = "wpe-dynamic"
EXPORT_FORMAT = "diski9-keyterm-export"
EXPORT_FORMAT_VERSION = 1
EXPORT_MAX_BYTES = 64 * 1024
_EXPORT_FIELDS = frozenset({
    "format", "format_version", "list_id", "created_at", "vocabulary_version",
    "source_commit", "base_list", "limit", "match", "count", "terms", "terms_sha256",
})  # fmt: skip
_MATCH_FIELDS = frozenset({"mode", "fixture_id", "home", "away", "competition"})
_EXPORT_TERM = re.compile(r"^[^\W\d_][\w .'&-]{0,47}$")  # production's name rule


class KeytermExportError(Exception):
    """The production export is missing or invalid (the test must not run)."""


def export_digest(terms: list[str]) -> str:
    blob = json.dumps(list(terms), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_keyterm_export(path) -> dict:
    """The validated export document, or :class:`KeytermExportError`."""
    if not path:
        raise KeytermExportError("LUCY_KEYTERM_EXPORT is not set")
    p = Path(path)
    if not p.is_file():
        raise KeytermExportError("export file not found")
    if p.stat().st_size > EXPORT_MAX_BYTES:
        raise KeytermExportError("export file too large")
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise KeytermExportError("export file is not valid JSON") from None
    if not isinstance(doc, dict) or set(doc) != _EXPORT_FIELDS:
        raise KeytermExportError("unexpected export fields")  # nothing else may ride along
    if (doc["format"], doc["format_version"], doc["list_id"]) != (
        EXPORT_FORMAT,
        EXPORT_FORMAT_VERSION,
        EXPORT_LIST,
    ):
        raise KeytermExportError("not a wpe-dynamic export of a supported format")
    if doc["base_list"] != KEYTERM_LIST or doc["limit"] != KEYTERM_LIMIT:
        raise KeytermExportError("export built on another base list or limit")
    vv = doc["vocabulary_version"]
    if not (isinstance(vv, str) and re.fullmatch(r"[0-9a-f]{16}", vv)):
        raise KeytermExportError("invalid vocabulary version")
    sc = doc["source_commit"]
    if not (isinstance(sc, str) and re.fullmatch(r"[0-9a-f]{7,40}(\+modified)?|unknown", sc)):
        raise KeytermExportError("invalid source commit")
    m = doc["match"]
    if (not isinstance(m, dict) or not set(m) <= _MATCH_FIELDS
            or m.get("mode") not in ("stored", "given", "none")
            or (m["mode"] == "none") != ("home" not in m)):  # fmt: skip
        raise KeytermExportError("invalid match")
    terms = doc["terms"]
    if not isinstance(terms, list) or not 1 <= len(terms) <= KEYTERM_LIMIT:
        raise KeytermExportError("term count out of bounds")
    if doc["count"] != len(terms):
        raise KeytermExportError("count does not match")
    seen = set()
    for t in terms:
        if (not isinstance(t, str) or any(not ch.isprintable() for ch in t)
                or not _EXPORT_TERM.match(t) or t.casefold() in seen):  # fmt: skip
            raise KeytermExportError("invalid or duplicate term")
        seen.add(t.casefold())
    if doc["terms_sha256"] != export_digest(terms):
        raise KeytermExportError("digest does not match the terms")
    for k in ("home", "away", "competition"):
        if k in m and m[k].casefold() not in seen:
            raise KeytermExportError("the match is not in the exported list")
    return doc


# CP9.8 WP-E phrases (term set "wpe"): the analytical vocabulary production added, and
# the exported match. Reported separately ("term_wpe"), never pooled with the 58-term
# benchmark or its 90 % acceptance.
WPE_PHRASES = [
    ("What does Power say, and does Tempo agree?", ["Power", "Tempo"]),
    (
        "Is the Power edge bigger than the estimated goals suggest?",
        ["Power edge", "estimated goals"],
    ),  # fmt: skip
    (
        "Should this go in Foundation, Balanced or Challenger?",
        ["Foundation", "Balanced", "Challenger"],
    ),  # fmt: skip
    (
        "Is it worth a place in The Diski 9 nine-fold accumulator?",
        ["The Diski 9", "nine-fold", "accumulator"],
    ),  # fmt: skip
    ("Run a reassessment once the team news is out.", ["reassessment"]),
]


def wpe_phrases(match: dict | None) -> list[tuple[str, list[str]]]:
    """The WP-E phrases, plus one for the exported match (if any)."""
    out = list(WPE_PHRASES)
    if match and match.get("home"):
        h, a, c = match["home"], match["away"], match["competition"]
        out.append((f"{h} against {a} in the {c}.", [h, a, c]))
    return out


def wpe_coverage(match: dict | None) -> dict[str, str]:
    cov = {t[:40]: "analytical" for _, ts in WPE_PHRASES for t in ts}
    if match and match.get("home"):
        cov |= {match[k][:40]: "match" for k in ("home", "away", "competition")}
    return cov


# Supplementary generalisation phrases (retest only; reported separately, never pooled
# with the 58-term benchmark and not part of its 90 % acceptance). "keyterm" terms are in
# the production list but not in the benchmark; "uncovered" terms are in neither, to show
# how recognition generalises to vocabulary that was never prompted.
SUPPLEMENTARY = [
    (
        "Golden Arrows drew with AmaZulu at Kings Park.",
        [("Golden Arrows", "keyterm"), ("AmaZulu", "keyterm"), ("Kings Park", "uncovered")],
    ),
    (
        "SuperSport United and Sekhukhune United meet on Sunday.",
        [("SuperSport United", "keyterm"), ("Sekhukhune United", "keyterm")],
    ),
    (
        "Real Madrid against Atlético Madrid at the Bernabéu.",
        [("Real Madrid", "keyterm"), ("Atletico Madrid", "keyterm"), ("Bernabeu", "uncovered")],
    ),
    (
        "Borussia Dortmund pressed high against Bayer Leverkusen.",
        [("Borussia Dortmund", "keyterm"), ("Bayer Leverkusen", "keyterm")],
    ),
    (
        "Relebohile Mofokeng scored from a set piece.",
        [("Relebohile Mofokeng", "uncovered"), ("set piece", "keyterm")],
    ),
    (
        "Their goal difference and shots on target both improved.",
        [("goal difference", "keyterm"), ("shots on target", "uncovered")],
    ),
    (
        "Kvaratskhelia and Lamine Yamal started on the bench.",
        [("Kvaratskhelia", "uncovered"), ("Lamine Yamal", "uncovered")],
    ),
    (
        "The Nedbank Cup quarter-final is at Moses Mabhida Stadium.",
        [
            ("Nedbank Cup", "keyterm"),
            ("quarter-final", "uncovered"),
            ("Moses Mabhida", "uncovered"),
        ],
    ),
    (
        "Is there value in draw no bet or the Asian handicap?",
        [("draw no bet", "keyterm"), ("Asian handicap", "keyterm")],
    ),
    (
        "Napoli conceded on the counter-attack in the Champions League.",
        [("Napoli", "keyterm"), ("counter-attack", "uncovered"), ("Champions League", "keyterm")],
    ),
    (
        "Polokwane City and TS Galaxy are fighting relegation.",
        [("Polokwane City", "keyterm"), ("TS Galaxy", "keyterm"), ("relegation", "uncovered")],
    ),
]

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


def miss_kind(transcript: str, term: str) -> str:
    """Content-free diagnosis of a missed term: 'partial' when some of the term's content
    words were heard (a misrecognised part, or a split across turns), 'absent' when none
    were (substituted, dropped or never finalised)."""
    heard = set(tokens(transcript))
    words = [t for t in tokens(term) if t not in _STOP] or tokens(term)
    return "partial" if any(w in heard for w in words) else "absent"


def retest_phrases() -> list[tuple[str, list[str]]]:
    """Benchmark (28 phrases, 58 terms) followed by the supplementary set."""
    return list(PHRASES) + [(p, [t for t, _ in ts]) for p, ts in SUPPLEMENTARY]


def supplementary_coverage() -> dict[str, str]:
    return {t[:40]: c for _, ts in SUPPLEMENTARY for t, c in ts}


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
        self._times: list[float] = []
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
            # longest silence between final fragments of this phrase (endpointing
            # evidence); None when the phrase arrived as one final turn or untimed
            "max_gap_s": max(
                (b - a for a, b in zip(self._times, self._times[1:], strict=False)), default=None
            ),
        }
        result["misses"] = {t: miss_kind(heard, t) for t, hit in result["results"] if not hit}
        self.i += 1
        self._buf = []
        self._times = []
        self._closing_until = None
        return result

    def feed(self, text: str, now: float | None = None) -> dict | None:
        """Add one FINAL user turn; return a result when the phrase completes."""
        if self.done or not text.strip():
            return None
        if self._buf and norm(text) == norm(self._buf[-1]):
            return None  # repeated identical final turn
        self._buf.append(text.strip())
        if now is not None:
            self._times.append(now)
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
