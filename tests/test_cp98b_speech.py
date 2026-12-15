"""CP9.8 Stage B (D3/C1): deterministic speech shaping and streaming integrity."""

from __future__ import annotations

import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from diski9.lucy.speech import SentenceStreamer, segments, shape, shape_segment

CASES = [
    ("Newcastle +0.10 (0.97 → 1.07 goals).",
     "Newcastle plus 0 point 1 0 (0 point 9 7 to 1 point 0 7 goals)."),
    ("Market 52.4% vs model 45%: a +7.1 pp gap.",
     "Market 52 point 4 percent versus model 45 percent: a plus 7 point 1 percentage points gap."),
    ("Odds of 2.10 imply ~47.6%.", "Odds of 2 point 1 0 imply about 47 point 6 percent."),
    ("They won 2-0 and drew 1-1.", "They won 2 nil and drew 1 1."),
    ("Estimated goals 1.5-2.5.", "Estimated goals 1 point 5 to 2 point 5."),
    ("**Brentford v Newcastle** looks tight.", "Brentford versus Newcastle looks tight."),
    ("xG was 1.4 and EV −0.03.", "expected goals was 1 point 4 and expected value minus 0 point 0 3."),
    ("BTTS and DNB, e.g. at 1.90.", "both teams to score and draw no bet, for example at 1 point 9 0."),
    ("See [the report](https://example.com/x).", "See the report."),
    ("Source: https://example.com/a?b=c", "Source: the link shown on screen."),
]  # fmt: skip


@pytest.mark.parametrize("text,spoken", CASES)
def test_notation_is_spoken_and_values_kept(text, spoken):
    assert shape(text) == spoken


def test_markdown_lists_headings_and_tables_become_sentences():
    text = "## Summary\n- Power favours Arsenal\n- Tempo is low\n\n| Team | Power |\n|---|---|\n| Arsenal | 1.32 |"
    assert shape(text) == ("Summary. Power favours Arsenal. Tempo is low. Team, Power. "
                           "Arsenal, 1 point 3 2.")  # fmt: skip


def test_qualifications_and_uncertainty_pass_through_unchanged():
    text = (
        "I'd probably lean to Newcastle, but only if Isak is confirmed fit; otherwise "
        "I'm not convinced. It's close, and I could be wrong."
    )
    assert shape(text) == text


def test_abbreviations_and_decimals_do_not_end_a_sentence():
    assert segments("Mr. J. Smith said e.g. 2.5 goals. Then more.") == [
        "Mr. J. Smith said for example 2 point 5 goals.", "Then more."]  # fmt: skip


def test_no_markup_or_address_survives():
    out = shape("**Bold** _it_ `code` [x](http://a.b/c) http://evil.example/p")
    assert not re.search(r"[*`_\[\]]|https?://", out)


def _digits(s: str) -> str:
    return "".join(re.findall(r"\d", re.sub(r"\bnil\b", "0", s)))


NUMS = st.one_of(
    st.integers(0, 99).map(str),
    st.tuples(st.integers(0, 9), st.integers(0, 99)).map(lambda t: f"{t[0]}.{t[1]:02d}"),
    st.tuples(st.integers(0, 9), st.integers(0, 9)).map(lambda t: f"{t[0]}-{t[1]}"),
    st.integers(0, 99).map(lambda n: f"{n}%"),
    st.tuples(st.sampled_from("+-"), st.integers(0, 3)).map(lambda t: f"{t[0]}0.{t[1]}5"),
)
WORDS = st.sampled_from(["Arsenal", "goals", "probably", "the", "market", "if", "xG", "v",
                         "Power", "e.g.", "Tempo", "**key**", "(about)", "odds"])  # fmt: skip
TERMS = st.sampled_from([". ", "? ", "! ", "\n", " ", ", ", "; "])
TEXT = st.lists(st.tuples(st.one_of(NUMS, WORDS), TERMS), min_size=1, max_size=30).map(
    lambda xs: "".join(a + b for a, b in xs)
)


@settings(max_examples=300, deadline=None)
@given(TEXT, st.data())
def test_streaming_any_chunking_speaks_exactly_the_whole_reply(text, data):
    """Integrity across chunk boundaries: what the streamer releases equals the shaping
    of the complete reply, however the deltas are split."""
    cuts = sorted(set(data.draw(st.lists(st.integers(0, len(text)), max_size=12))))
    pieces = [text[a:b] for a, b in zip([0, *cuts], [*cuts, len(text)], strict=True)]
    s = SentenceStreamer()
    out = []
    for p in pieces:
        out += s.feed(p)
    out += s.flush()
    assert out == segments(text)
    assert "".join(s.released_raw) == text  # every character released, once, in order


@settings(max_examples=300, deadline=None)
@given(TEXT)
def test_every_number_survives_in_order(text):
    """Values are never changed or dropped (a scoreline nought is spoken "nil")."""
    assert _digits(shape(text)) == _digits(text)


def test_shaping_is_pure_and_idempotent_on_spoken_text():
    once = shape_segment("Odds 2.10, +0.05 and 52%.")
    assert shape_segment(once) == once
