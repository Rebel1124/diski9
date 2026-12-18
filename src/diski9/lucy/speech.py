"""Deterministic speech shaping for Talk (CP9.8 Stage B, owner decision D3 / C1).

Lucy writes one reply. The screen shows it as written; Talk speaks the same reply after
this module has turned screen notation into spoken form. It never calls a model, never
summarises, never drops a word of substance and never changes a value: it removes
formatting (markdown, tables, links) and spells notation the way a presenter would say
it (percentages, percentage points, signed adjustments, decimal odds and estimated goals,
scorelines, ranges, common abbreviations). Qualifications, uncertainty and conclusions
pass through unchanged because only notation is touched.

Streaming integrity (Stage B 4.1). :class:`SentenceStreamer` releases text one complete
sentence at a time. A boundary is decided from the text alone (a terminator followed by
whitespace, outside a number or a known abbreviation; or a line break), so the segments -
and therefore what is spoken - are the same however the provider splits its deltas. Every
shaping rule acts within one segment, so a number, a scoreline or a link is never cut
across two pieces of speech. :func:`shape` of a whole reply equals the joined shaping of
its streamed segments (tested as a property).
"""

from __future__ import annotations

import re

# ------------------------------------------------------------------ vocabulary
# Football and betting abbreviations a listener would hear spelled out. Whole words only,
# case-sensitive where the lower-case form is an ordinary word.
ABBREVIATIONS = {
    "xG": "expected goals",
    "xGA": "expected goals against",
    "EV": "expected value",
    "pp": "percentage points",
    "H2H": "head to head",
    "BTTS": "both teams to score",
    "DNB": "draw no bet",
    "1X2": "home, draw or away",
    "vs": "versus",
    "vs.": "versus",
    "e.g.": "for example",
    "i.e.": "that is",
    "approx.": "approximately",
    "etc.": "and so on",
    "Man Utd": "Man United",
}
# a single "v" between two capitalised names: "Brentford v Newcastle"
_V = re.compile(r"(?<=[A-Za-z]) v\.? (?=[A-Z])")
_ABBR_RES = [
    (re.compile(r"(?<![\w.])" + re.escape(k) + r"(?![\w])" if not k.endswith(".")
                else r"(?<![\w.])" + re.escape(k)), v)
    for k, v in sorted(ABBREVIATIONS.items(), key=lambda kv: -len(kv[0]))
]  # fmt: skip
# words after which a full stop is not a sentence end
_NO_BREAK = ("e.g", "i.e", "approx", "etc", "vs", "v", "St", "Mr", "Mrs", "Dr", "No", "Ltd")

_SYMBOLS = [
    ("≈", " about "), ("~", " about "), ("→", " to "), ("->", " to "), ("&", " and "),
    ("≥", " at least "), ("≤", " at most "), ("×", " times "), ("…", "..."),
]  # fmt: skip
_URL = re.compile(r"https?://\S+")
_LINK = re.compile(r"\[([^\]]+)\]\((?:https?://)?[^)]*\)")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", re.M)
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}.*$", re.M)
_EMPHASIS = re.compile(r"(\*{1,3}|_{2,3}|`+|(?<!\w)_(?=\w)|(?<=\w)_(?!\w))")
_SIGN = re.compile(r"(?<![\w.])([+\-−])(?=\d)")
_PP = re.compile(r"(\d)\s?pp\b")
_PCT = re.compile(r"(\d)\s?%")
# a scoreline: small whole numbers joined by a hyphen or dash, not part of a decimal
_SCORE = re.compile(r"(?<!\d)(?<!\d\.)(\d{1,2})\s?[-–](\s?)(\d{1,2})(?!\d)(?!\.\d)")
# a numeric range with decimals: "1.5-2.5", "0.97–1.07"
_RANGE = re.compile(r"(?<![\d.])(\d+\.\d+|\d+(?=\s?[-–]\s?\d+\.\d))\s?[-–]\s?(\d+(?:\.\d+)?)")
_DECIMAL = re.compile(r"(\d+)\.(\d+)")
# CP9.8 WP-D: "1/420" said as "1 in 420" ONLY where the sentence says it is a chance
# (chance, probability, likelihood): a bare "1/16" may be fractional betting odds (a heavy
# favourite) or "1/12" a date, so without that it is left exactly as written. A 1 over a
# whole number of two or more digits (13 and above), not part of a date or longer fraction
_ONE_IN = re.compile(
    r"(?<![\d/.])1\s?/\s?(\d{1,3}(?:,\d{3})+|\d{3,}|1[3-9]|[2-9]\d)(?![\d/]|[.,]\d)"
)  # 10, 11 and 12 are left alone: "1/12" may be a date
_CHANCE = re.compile(r"\b(?:chance|chances|probability|likelihood)\b", re.I)
# CP9.8 WP-D: US dollar amounts ("US$0.30", "$16.62"): said as money, the value unchanged
_USD = re.compile(r"(?<![\w$])(?:US)?\$\s?(\d+(?:,\d{3})*)(?:\.(\d{2}))?(?!\d)")


def _usd(m: re.Match) -> str:
    """Money said as money; "US$" keeps its currency ("30 US cents"), "$" says dollars."""
    words = _usd_words(m.group(1), m.group(2))
    if m.group(0).startswith("US"):
        words = re.sub(r" (dollars?|cents?)\b", r" US \1", words, count=1)
    return words


def _usd_words(whole: str, cents: str | None) -> str:
    if cents is None or cents == "00":
        return f"{whole} dollar" + ("" if whole == "1" else "s")
    if whole == "0":
        c = str(int(cents))
        return f"{c} cent" + ("" if c == "1" else "s")
    return f"{whole} dollar" + ("" if whole == "1" else "s") + f" {cents}"


def _spell_decimal(m: re.Match) -> str:
    """``2.10`` -> ``2 point 1 0``: every fractional digit kept and spoken."""
    return f"{m.group(1)} point {' '.join(m.group(2))}"


def _score(m: re.Match) -> str:
    a, b = m.group(1), m.group(3)
    say = lambda n: "nil" if n == "0" else n  # noqa: E731 - football reading of nought
    return f"{say(a)} {say(b)}"


def _table_row(line: str) -> str:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return ", ".join(c for c in cells if c) + "."


def shape_segment(text: str) -> str:
    """One segment (a sentence or a line) in spoken form. Pure, deterministic, local."""
    s = text
    if "|" in s and s.strip().startswith("|"):
        s = _table_row(s)
    s = _LINK.sub(r"\1", s)
    s = _URL.sub("the link shown on screen", s)
    s = _HEADING.sub("", s)
    s = _BULLET.sub("", s)
    s = _EMPHASIS.sub("", s)
    for a, b in _SYMBOLS:
        s = s.replace(a, b)
    s = _V.sub(" versus ", s)
    for rx, words in _ABBR_RES:
        s = rx.sub(words, s)
    s = _USD.sub(_usd, s)
    if _CHANCE.search(s):
        s = _ONE_IN.sub(r"1 in \1", s)
    s = _PP.sub(r"\1 percentage points", s)
    s = _PCT.sub(r"\1 percent", s)
    s = _RANGE.sub(r"\1 to \2", s)
    s = _SCORE.sub(_score, s)
    s = _SIGN.sub(lambda m: "plus " if m.group(1) == "+" else "minus ", s)
    s = _DECIMAL.sub(_spell_decimal, s)
    s = re.sub(r"\s+", " ", s).strip()
    if s and s[-1] not in ".!?:;,":
        s += "."  # a bullet or heading becomes a spoken sentence
    return s if re.search(r"[A-Za-z0-9]", s) else ""


# ------------------------------------------------------------------ segmentation
def _is_boundary(text: str, i: int) -> bool:
    """Is the terminator at ``text[i]`` a sentence end? Needs ``text[i + 1]`` (known)."""
    ch = text[i]
    if ch == "\n":
        return True
    if ch not in ".!?":
        return False
    nxt = text[i + 1]
    if not nxt.isspace():
        return False  # "2.10", "e.g.x", "?!"
    if ch == ".":
        word = re.search(r"([A-Za-z.]+)$", text[:i])
        if word and word.group(1).rstrip(".") in _NO_BREAK:
            return False
        if re.search(r"(?:^|\s)[A-Z]$", text[:i]):
            return False  # an initial: "J. Smith"
    return True


class SentenceStreamer:
    """Turns arbitrary text deltas into complete, shaped sentences.

    ``feed(delta)`` returns the sentences that became complete; ``flush()`` returns the
    rest at the end of the reply. ``spoken`` accumulates the raw (unshaped) text released,
    so the voice layer can check it against the validated reply."""

    def __init__(self):
        self._buf = ""
        self._scan = 0
        self.released_raw: list[str] = []
        self.pairs: list[tuple[str, str]] = []  # (raw segment, spoken form or "")

    def feed(self, delta: str) -> list[str]:
        self._buf += delta or ""
        out = []
        i = self._scan
        while i < len(self._buf) - 1:  # the character after a terminator must be known
            if _is_boundary(self._buf, i):
                seg, self._buf = self._buf[: i + 1], self._buf[i + 1 :]
                i = 0
                self._emit(seg, out)
            else:
                i += 1
        self._scan = max(0, len(self._buf) - 1)
        return out

    def flush(self) -> list[str]:
        out = []
        seg, self._buf, self._scan = self._buf, "", 0
        self._emit(seg, out)
        return out

    def _emit(self, seg: str, out: list) -> None:
        if seg:
            self.released_raw.append(seg)  # every character, whitespace included, once
        spoken = shape_segment(seg) if seg.strip() else ""
        if seg:
            self.pairs.append((seg, spoken))
        if spoken:
            out.append(spoken)


def segments(text: str) -> list[str]:
    """The shaped segments of a whole reply (as the streamer would release them)."""
    st = SentenceStreamer()
    return st.feed(text) + st.flush()


def shape(text: str) -> str:
    """A whole reply in spoken form."""
    return " ".join(segments(text))


__all__ = ["ABBREVIATIONS", "SentenceStreamer", "segments", "shape", "shape_segment"]
