"""CP9.6 enhancement package, Lucy stream (workstreams B, C, F, G, H, I and J).

* B: the Lucy "Probabilities" card - no odds column, fixed equal numeric columns, one
  foreground colour, every view label and caveat kept, at most two short footnotes.
* C: "Open in Match Lab" directly under the Talking About heading (same link; disabled
  without a match; the navbar is independent).
* F/H: safe links (http/https only, known tracking parameters removed from the presented
  link, never a full URL as text), "source" references for recognised evidence ids, the
  current fixture's name for its internal id, defensive wrapping, the sources rule for the
  conversation model, and "What could change this?" as a popover inside Lucy's
  recommendation. Sealed records stay byte-identical.
* G: This Week's Matches keeps the names of matches that have kicked off or finished.
* I: one zero format ("0.00 xG"; never "±0.00" or "−0.00").
* J: a message held while a match loads says so, is never sent by itself, and a change of
  match during the hold is stated and needs a deliberate Send.

Browser checks use the existing node + Playwright harness; screenshots are written when
``DISKI9_SHOTS`` names a directory. No provider call anywhere: scripted demo models,
in-memory ledgers, the offline demonstration research.
"""

from __future__ import annotations

import copy
import json
import os
import pathlib
import time
from decimal import Decimal

import pytest
from dash import dcc, html

from diski9.app import create_app, lucy_ui
from diski9.app.lucy_markdown import REL, Refs, inline, link, render, safe_href
from diski9.football_tools import FootballStore
from diski9.lucy.demo import build_demo_service, demo_owner, ticking
from diski9.lucy.sessions import Turn
from diski9.lucy.xg_text import signed_xg

from . import demo_store as D
from .test_app import _find, _text
from .test_cp96d_lucy_ui import _node, _serve

LONG_URL = (
    "https://www.bbc.co.uk/sport/football/articles/"
    "c9x7k2averyveryverylongpathsegmentwithoutanybreaks0123456789abcdefghijklmnopqrstuvwxyz"
    "?utm_source=chatgpt.com&utm_medium=referral&page=2"
)
CLEAN_LONG = LONG_URL.split("?")[0] + "?page=2"
LONG_TOKEN = "Unbroken" + "x" * 180
LONG_SOURCE = "The Brookvale and District Evening Chronicle Sports Desk Supplementary Edition"


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    path = tmp_path_factory.mktemp("lucy_enh") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    return data, FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def _rich_output(orig):
    """The offline demonstration research, with prose that cites its evidence id, links a
    source (with tracking parameters), names the fixture id and carries a long URL, a long
    unbroken token and a long source name (the phone-overflow cases)."""

    def rich(mv):
        raw, urls = orig(mv)
        ev = raw["evidence"][0]
        eid = ev["id"]
        ev["sources"][0]["publisher"] = LONG_SOURCE
        fid = mv["fixture"]["fixture_id"]
        raw["summary"] += (f" According to [BBC Sport]({LONG_URL}) ({eid}), he misses "
                           f"fixture {fid}; match 424242 is another game.")  # fmt: skip
        raw["uncertainty"] += (f" Line-ups land an hour before kick-off ({eid}, E99). See "
                               f"{LONG_URL} and {LONG_TOKEN}.")  # fmt: skip
        return raw, urls

    return rich


def _researched(store, fid=D.MAIN, clock=None):
    from diski9.lucy import demo_research as DR

    mp = pytest.MonkeyPatch()
    mp.setattr(DR, "demo_output", _rich_output(DR.demo_output))
    try:
        svc = build_demo_service(store, clock or ticking(lambda: D.NOW))
        svc.judge.run_in_thread = False
        svc.research_start(fid, confirmed=True)
        svc.desk._jobs[(demo_owner().user_id, fid)].thread.join(20)
    finally:
        mp.undo()
    svc.set_context(None, fid)
    return svc


def _plain(x):
    return json.loads(json.dumps(x, default=lambda o: o.to_plotly_json()))


def _anchors(nodes):
    return [a for n in nodes if not isinstance(n, str)
            for a in _find(n, lambda c: isinstance(c, html.A))]  # fmt: skip


# ------------------------------------------------------------------ I: zero format
@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0, "0.00 xG"), (-0.0, "0.00 xG"), (0.0, "0.00 xG"), ("0", "0.00 xG"),
        (Decimal("0"), "0.00 xG"), (Decimal("-0"), "0.00 xG"), (Decimal("-0.00"), "0.00 xG"),
        (0.004, "0.00 xG"), (-0.004, "0.00 xG"), (Decimal("0.004"), "0.00 xG"),
        (Decimal("-0.004"), "0.00 xG"), (0.005, "+0.01 xG"), (-0.005, "−0.01 xG"),
        (Decimal("0.005"), "+0.01 xG"), (Decimal("-0.005"), "−0.01 xG"),
        (0.1, "+0.10 xG"), (-0.05, "−0.05 xG"), (Decimal("0.25"), "+0.25 xG"),
        (Decimal("-1.00"), "−1.00 xG"), ("−0.15", "−0.15 xG"), (0.015, "+0.02 xG"),
    ],
)  # fmt: skip
def test_signed_xg_rounds_first_and_never_shows_a_signed_zero(value, text):
    assert signed_xg(value) == text
    assert "±" not in signed_xg(value) and "−0.00" not in signed_xg(value)


def test_every_adjustment_formatter_uses_the_one_zero_format():
    from diski9.app import lucy_research_ui as R
    from diski9.lucy import challenges, owner_scenario
    from diski9.lucy.context import MatchContext

    c = MatchContext(1, "Glenmoor", "Carrow", "L", "2026-01-01", 1, 2, 3, 2026, "A", None)
    for v in (Decimal("0"), Decimal("-0"), Decimal("0.004"), Decimal("-0.004")):
        assert challenges._xg(v) == owner_scenario._xg(v) == "0.00 xG"
    assert challenges._xg(Decimal("-0.25")) == owner_scenario._xg(Decimal("-0.25")) == (
        "−0.25 xG")  # fmt: skip
    for value, tone, words in (("0", "zero", "0.00 xG"), ("-0.0", "zero", "0.00 xG"),
                               ("0.004", "zero", "0.00 xG"), ("-0.004", "zero", "0.00 xG"),
                               ("0.005", "pos", "+0.01 xG"), ("-0.10", "neg", "−0.10 xG")):  # fmt: skip
        f = {"side": "home", "value": value}
        assert R._effect_words(f, c, True) == words
        assert R._direction(f, True) == tone  # the colour follows the shown amount
    # removed adjustments in the validation details: same format, no negative zero
    v = {"recovery": {"areas": {"squad": {"effects_removed": [
        {"side": "home", "value": "-0.0", "because": "x"},
        {"side": "away", "value": "-0.20", "because": "y"}]}}}}  # fmt: skip
    t = _text(R._validation(v, c))
    assert "(0.00 xG)" in t and "(−0.20 xG)" in t
    assert "±" not in t and "−0.00" not in t and "-0.00" not in t


# ------------------------------------------------------------------ F: safe links
def test_markdown_links_and_bare_urls_render_as_safe_anchors():
    out = inline(f"Per [BBC Sport]({LONG_URL}), and see https://www.example.org/a?x=1&fbclid=z.")
    a = _anchors(out)
    assert [x.children for x in a] == ["BBC Sport", "example.org"]
    assert a[0].href == CLEAN_LONG  # tracking removed, the functional parameter kept
    assert a[1].href == "https://www.example.org/a?x=1"
    for x in a:
        assert x.target == "_blank" and x.rel == REL == "noopener noreferrer nofollow"
    plain = "".join(s for s in out if isinstance(s, str))
    assert "http" not in plain and plain.endswith(".")  # sentence punctuation stays text
    # every known tracking parameter goes; every other parameter stays, in order
    url = ("https://a.example/p?utm_source=x&UTM_Medium=y&fbclid=1&gclid=2&mc_cid=3&mc_eid=4"
           "&ref_src=5&igshid=6&msclkid=7&_hsenc=8&_hsmi=9&yclid=10&id=7&ref=home&q=a%20b"
           "#frag")  # fmt: skip
    assert safe_href(url) == "https://a.example/p?id=7&ref=home&q=a%20b#frag"
    # a link whose text is itself a URL shows the site name, never the full address
    assert link("https://evil.example/x", "https://good.example/y").children == "good.example"
    assert link("bbc.co.uk/sport/football", "https://bbc.co.uk/x").children == "bbc.co.uk"


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)", "JaVaScRiPt:alert(1)", " javascript:alert(1)",
        "java\tscript:alert(1)", "java\nscript:alert(1)", "%6Aavascript:alert(1)",
        "&#106;avascript:alert(1)", "data:text/html;base64,PHNjcmlwdD4=", "vbscript:msgbox(1)",
        "//evil.example/x", "///evil.example", "http:evil.example", "https:/evil.example",
        "https:\\\\evil.example", "https://user:pw@evil.example/", "https://evil",
        'https://ok.example/"onmouseover="alert(1)', "https://ok.example/<script>",
        "https://ok.example/‮", "ftp://ok.example/file", "https://ok.example:99999/",
        "", None,
    ],
)  # fmt: skip
def test_only_http_and_https_with_a_real_host_are_ever_linked(url):
    assert safe_href(url) is None
    assert link("x", url) is None
    if url:
        # as text, nothing unsafe is ever linked (a safe prefix such as "https://ok.example/"
        # before "<script>" may be linked on its own; the rest stays plain text)
        for a in _anchors(inline(f"[click]({url})") + inline(url)):
            assert safe_href(a.href) == a.href and a.href.startswith("https://ok.example/")
            assert not any(ch in a.href for ch in '<>"\u202e')


def test_adversarial_markdown_stays_literal_and_escaped():
    cases = [
        "[x](javascript:alert(1))",
        "[x](JaVaScRiPt:alert(1))",
        "[x](data:text/html,<script>alert(1)</script>)",
        "[x](vbscript:msgbox(1))",
        "[x](//evil.example)",
        '<a href="javascript:alert(1)">x</a>',
        "<script>alert(1)</script>",
    ]
    for case in cases:
        out = _plain(render(case))
        flat = json.dumps(out)
        assert '"A"' not in flat, case
        assert out == [{"props": {"children": [case]}, "type": "P",
                        "namespace": "dash_html_components"}], case  # fmt: skip
    # HTML or script in link text is plain text inside a safe anchor
    a = _anchors(inline("[<img src=x onerror=alert(1)>](https://ok.example/a)"))
    assert a[0].children == "<img src=x onerror=alert(1)>" and a[0].href == "https://ok.example/a"
    # nested brackets and parentheses in a URL
    a = _anchors(inline("[the [official] page](https://en.wikipedia.org/wiki/Foo_(bar))."))
    assert (a[0].children, a[0].href) == ("the [official] page",
                                          "https://en.wikipedia.org/wiki/Foo_(bar)")  # fmt: skip
    # quotes in a URL never reach an attribute unescaped: such a URL is not linked
    assert _anchors(inline('see https://ok.example/a"b'))[0].href == "https://ok.example/a"
    # emphasis still works around links, and underscores inside a URL stay in the URL
    out = _plain(inline("**read [this](https://a.example/_x_)** now"))
    assert out[0]["type"] == "Strong"
    assert out[0]["props"]["children"][1]["props"]["href"] == "https://a.example/_x_"
    assert '"Em"' not in json.dumps(out)


def test_no_html_rendering_route_exists_in_the_lucy_interface():
    root = pathlib.Path(lucy_ui.__file__).parent
    code = "".join((root / n).read_text() for n in (
        "lucy_ui.py", "lucy_markdown.py", "lucy_research_ui.py", "lucy_reference.py"))  # fmt: skip
    code += (root / "assets" / "diski9.js").read_text()
    for banned in ("dangerously_allow_html", "dcc.Markdown", "innerHTML", "insertAdjacentHTML",
                   "outerHTML", "document.write"):  # fmt: skip
        assert banned not in code, banned


def test_evidence_references_and_the_current_fixture_id_only():
    refs = Refs(evidence={"E7": {"url": "https://bbc.co.uk/a?utm_source=x", "title": "BBC, 12 Dec"},
                          "e1": {"url": None, "title": "Club site"}},
                fixture=(1557512, "Hull City v Tottenham"))  # fmt: skip
    t = ("Injuries worsened (E7). Also E7, E9 and [E7] and [e1]; E12 and E7a stay; "
         "fixture 1557512 and match 1557512 and Match 1557512, but fixture 99 and "
         "match 1557513 and 1557512 alone stay; 3 points from 7 games.")  # fmt: skip
    out = inline(t, refs)
    chips = [n for n in out if not isinstance(n, str)]
    assert [c.children for c in chips] == ["source"] * 4
    linked = [c for c in chips if isinstance(c, html.A)]
    assert {c.href for c in linked} == {"https://bbc.co.uk/a"}
    assert {c.rel for c in linked} == {REL}
    assert linked[0].title == "BBC, 12 Dec" and getattr(linked[0], "data-evidence") == "E7"
    assert isinstance(chips[-1], html.Span)  # no safe URL: a chip, not a link
    text = "".join(n for n in out if isinstance(n, str))
    assert "(E7)" not in text and "[E7]" not in text and "[e1]" not in text
    assert "E9" in text and "E12" in text and "E7a" in text  # unknown ids stay as written
    assert text.count("Hull City v Tottenham") == 3
    assert "fixture 99" in text and "match 1557513" in text and "1557512 alone" in text
    assert "3 points from 7 games." in text
    # a mixed group keeps its unknown id and brackets
    mixed = inline("(E7, E99)", refs)
    assert mixed[0] == "(" and mixed[-1] == ", E99)"
    # without references (a conversation reply), ids are untouched
    assert inline("(E7) fixture 1557512") == ["(E7) fixture 1557512"]


# ------------------------------------------------------------------ F: research panel
def test_research_prose_is_rendered_and_the_sealed_record_is_unchanged(env):
    from diski9.app.lucy_research_ui import findings
    from diski9.research_service.settings import TrustedOwner

    _, store = env
    svc = _researched(store)
    owner = TrustedOwner(demo_owner().user_id, established_by="server_session")
    run = svc.desk.latest_sealed(owner, D.MAIN)
    before = json.dumps(run.record, sort_keys=True, default=str)
    view = svc.research_view(D.MAIN)
    view_before = copy.deepcopy(view)
    c = svc.context(svc.open())
    with create_app(env[0], lucy=svc).server.test_request_context("/lucy"):
        out = findings(svc, c)
    # byte-identical record and an unchanged view after rendering (ids, URLs, hashes)
    after = svc.desk.latest_sealed(owner, D.MAIN)
    assert json.dumps(after.record, sort_keys=True, default=str) == before
    assert svc.research_view(D.MAIN) == view_before
    assert LONG_URL in view["summary"] and "(e1)" in view["summary"]
    t = _text(out)
    assert LONG_URL not in t and "utm_" not in t and "http" not in t
    assert "(e1)" not in t and "fixture 9001" not in t and "Brookvale v Ashford" in t
    assert "match 424242" in t  # another number stays as written
    anchors = [a for n in out for a in _find(n, lambda x: isinstance(x, html.A))]
    hrefs = {a.href for a in anchors}
    assert CLEAN_LONG in hrefs and all("utm_" not in (h or "") for h in hrefs)
    cites = [a for a in anchors if a.className == "lucy-cite"]
    assert cites and all(a.href == "https://brookvale.example/news/team-news" for a in cites)
    assert LONG_SOURCE in cites[0].title
    assert all(a.rel == REL and a.target == "_blank" for a in anchors)


def test_what_could_change_this_is_a_popover_inside_the_recommendation(env):
    from diski9.app.lucy_research_ui import WHAT_COULD_CHANGE, findings

    _, store = env
    svc = _researched(store)
    view = svc.research_view(D.MAIN)
    c = svc.context(svc.open())
    with create_app(env[0], lucy=svc).server.test_request_context("/lucy"):
        out = findings(svc, c)
    body = out[1]
    card = body.children[0]
    kids = [k for k in card.children if k is not None]
    kinds = [getattr(k, "className", "") or "" for k in kids]
    i_pop = next(i for i, k in enumerate(kinds) if k == "lucy-wcc")
    i_inv = next(i for i, k in enumerate(kinds) if "lucy-invite" in k)
    assert i_inv == i_pop + 1  # immediately above the gold invitation
    assert kinds[0] == "ml-card-title" and "lucy-f-summary" in kinds[1]
    assert i_pop > next(i for i, k in enumerate(kinds) if k == "lucy-f-list")
    pop = kids[i_pop]
    assert isinstance(pop, html.Details) and not getattr(pop, "open", None)  # collapsed
    assert getattr(pop, "id", None) is None  # no callback can listen to it
    summary = pop.children[0]
    assert isinstance(summary, html.Summary) and WHAT_COULD_CHANGE in _text(summary)
    assert _find(summary, lambda x: "ic-info" in (getattr(x, "className", "") or ""))
    # the full original text, rendered with the F improvements, nothing truncated
    panel = _text(pop.children[1])
    plain_view = " ".join(view["uncertainty"].replace(LONG_URL, "bbc.co.uk")
                          .replace("(e1, E99)", "( source , E99)").split())  # fmt: skip
    assert " ".join(panel.split()) == plain_view
    assert LONG_TOKEN in panel
    # the standalone paragraph is gone; the Match Reference sentence stays outside
    outside = _text(body.children[1:])
    assert "What could change" not in outside
    assert "The resulting estimated goals and probabilities are in the Match Reference below." in (
        outside)  # fmt: skip
    # nothing that must stay visible lives only in the popover
    assert "lucy-f-integrity" not in json.dumps(_plain(pop))


def test_conversation_rule_on_sources_follows_the_written_replies_rule():
    # CP9.8 K3: the written-format rules moved to the Chat layer; the shared rule still names
    # sources in words, and the Chat layer's link rule follows its written-replies rule
    from diski9.lucy.assistant import CHAT_LAYER, LUCY, WORKSPACE_RULES

    lines = CHAT_LAYER.split("\n")
    k = next(i for i, x in enumerate(lines) if x.startswith("- Written replies"))
    assert lines[k + 1].startswith("- Sources: if a link is genuinely needed")
    rule = next(x for x in WORKSPACE_RULES.split("\n") if x.startswith("- Sources:"))
    assert rule.startswith("- Sources: name them in words")
    for words in ("evidence numbers (such as E7)", "internal fixture ids", "raw URLs"):
        assert words in rule
    assert "[source name](url)" in CHAT_LAYER
    assert rule in LUCY.instructions and rule in LUCY.instructions_for("talk")
    assert "[source name](url)" not in LUCY.instructions_for("talk")  # never spoken
    # the research methodology is not part of this change
    from diski9.match_research import methodology

    src = pathlib.Path(methodology.__file__).read_text()
    assert "source name](url)" not in src


def test_conversation_replies_link_safely_and_name_the_current_match(env):
    data, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    s, c = svc.set_context(None, D.MAIN, seq=1)
    s.thread(D.MAIN).add(Turn("owner", f"Is fixture {D.MAIN} close?", D.NOW))
    s.thread(D.MAIN).add(Turn("lucy", f"Yes: [BBC Sport]({LONG_URL}) says fixture {D.MAIN} "
                              "is tight (E7).", D.NOW))  # fmt: skip
    with create_app(data, lucy=svc).server.test_request_context("/lucy"):
        tr = lucy_ui.transcript(svc, lucy_ui.WORKSPACE)
    lucy_msg = [m for m in tr if getattr(m, "className", "") == "lucy-msg lucy"][-1]
    t = _text(lucy_msg)
    assert "Brookvale v Ashford" in t and str(D.MAIN) not in t and "http" not in t
    assert "(E7)" in t  # no evidence list in a conversation: left as written
    a = _find(lucy_msg, lambda x: isinstance(x, html.A))
    assert [(x.children, x.href) for x in a] == [("BBC Sport", CLEAN_LONG)]
    owner = [m for m in tr if getattr(m, "className", "") == "lucy-msg owner"][-1]
    assert str(D.MAIN) in _text(owner)  # the owner's own text stays exactly as typed


def test_wrapping_rules_cover_every_lucy_text_container():
    css = (pathlib.Path(lucy_ui.__file__).parent / "assets" / "style.css").read_text()
    rule = css[css.index(".lucy-text, .lucy-md, .lucy-f-summary") :]
    rule = rule[: rule.index("}")]
    for cls in (".lucy-text", ".lucy-md", ".lucy-f-summary", ".lucy-f-why", ".lucy-f-unc",
                ".lucy-f-evidence", ".lucy-wcc-pop"):  # fmt: skip
        assert cls in rule, cls
    assert "overflow-wrap: anywhere" in rule
    assert ".lucy-body { min-width: 0; }" in css
    assert "max-height: 60vh" in css and "calc(100vw - 32px)" in css
    assert "--accent-line: rgba(45, 212, 191, 0.38)" in css
    assert "rgba(45, 212, 191, 0.38)" not in css.replace("--accent-line: rgba(45, 212, 191, 0.38)",
                                                         "")  # fmt: skip


# ------------------------------------------------------------------ B: Probabilities
def _views(v):
    from diski9.app.lucy_views import select

    base = select(v, "research")
    return {
        "Lucy's assessment": base,
        "Not yet accepted": {**base, "view_value": "discussed",
                             "view_label": "Latest reassessment (not yet accepted)"},
        "If scenario": {**base, "view_value": "c0", "view_label": "Conditional scenario: if x"},
        "Your scenario": {**base, "view_value": "own",
                          "view_label": "Your scenario (not endorsed by Lucy): change"},
    }  # fmt: skip


def test_probabilities_card_has_no_odds_and_equal_fixed_columns(env):
    from diski9.app.lucy_reference import probabilities_block, probabilities_card

    data, store = env
    svc = _researched(store)
    r, ov, _ = data.detail(D.MAIN)
    with create_app(data, lucy=svc).server.test_request_context("/lucy"):
        card = probabilities_card(data, r, ov, "1X2", research=_views(svc.research_view(D.MAIN))[
            "Lucy's assessment"])  # fmt: skip
        assert card.children[0].children[0].children == "Probabilities"
        for market in ("1X2", "BTTS", "OU25"):
            for short, research in _views(svc.research_view(D.MAIN)).items():
                block = probabilities_block(data, r, ov, market, research=research)
                table = block[0]
                cols = table.children[0].children
                assert [c.style["width"] for c in cols] == ["34%", "22%", "22%", "22%"]
                head = [_text(th) for th in table.children[1].children.children]
                assert head == ["", "Diski 9 model", short, "Market"], (market, head)
                flat = json.dumps(_plain(block))
                assert "col-lucy" not in flat and "Odds" not in flat
                notes = [p for p in block[1:] if isinstance(p, html.P)]
                assert 1 <= len(notes) <= 2
                t = _text(block)
                assert (
                    "the Goal Model applied to these estimated goals" in t
                    and "proposal only" not in t
                    and "margin removed" in t
                    and "SAST" in t
                )
                label = research.get("view_label")  # Option B: always the selected label
                assert label in t
        # without research: two numeric columns, still equal
        block = probabilities_block(data, r, ov, "1X2")
        assert [c.style["width"] for c in block[0].children[0].children] == ["34%", "33%", "33%"]
        # State B keeps the fitted caveat, within the two lines
        from diski9.app import lab

        mp = pytest.MonkeyPatch()
        mp.setattr(lab, "is_market_implied", lambda _r: True)
        try:
            b = probabilities_block(data, r, ov, "1X2", research=_views(
                svc.research_view(D.MAIN))["Lucy's assessment"])  # fmt: skip
        finally:
            mp.undo()
        t = _text(b)
        assert "Market-implied (fitted)" in t and "not independent" in t
        assert len([p for p in b[1:] if isinstance(p, html.P)]) == 2
    css = (pathlib.Path(lucy_ui.__file__).parent / "assets" / "style.css").read_text()
    assert (
        ".ref-table .col-lucy" not in css and ".ref-table.ref-probs { table-layout: fixed; }" in css
    )


# ------------------------------------------------------------------ C: Open in Match Lab
def test_open_in_match_lab_sits_under_the_heading_and_keeps_its_link(env):
    data, store = env
    svc = build_demo_service(store, lambda: D.NOW)
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        none = lucy_ui.match_card(svc, None)
        assert none[0].children == "Talking about"
        off = none[1]
        assert isinstance(off, html.Div) and "disabled" in off.className
        assert getattr(off, "aria-disabled") == "true" and not hasattr(off, "href")
        _, c = svc.set_context(None, D.MAIN, seq=1)
        kids = lucy_ui.match_card(svc, c)
        assert kids[0].children == "Talking about"
        btn = kids[1]
        assert isinstance(btn, dcc.Link) and btn.href == f"/lab?fixture={D.MAIN}&ctx=research"
        assert isinstance(kids[2], dcc.Dropdown)  # the picker comes after the button
        assert "Open in Match Lab" in _text(btn) and "→" in _text(btn)
        assert _find(btn, lambda x: "ic-tactics" in (getattr(x, "className", "") or ""))
        assert len(_find(html.Div(kids), lambda x: isinstance(x, dcc.Link))) == 1
    from diski9.app.challenge.callbacks import nav_links

    with app.server.test_request_context("/lucy"):
        nav = [x for x in _find(html.Div(nav_links("/lucy")), lambda x: hasattr(x, "href"))]
    assert any(getattr(x, "href", "") == "/lab" for x in nav)  # the navbar keeps its own link
    from diski9.app.lucy_reference import reference

    with app.server.test_request_context("/lucy"):
        assert "(Open in Match Lab, under Talking About)" in _text(reference(data, D.MAIN))


# ------------------------------------------------------------------ G: week labels
def _finished(store):
    from sqlalchemy import select

    from diski9.db.schema import fixtures

    with store.read() as conn:
        return conn.execute(select(fixtures.c.id).where(fixtures.c.status_short == "FT")
                            .order_by(fixtures.c.kickoff_utc.desc())).scalars().first()  # fmt: skip


def test_week_list_keeps_names_of_played_and_unlisted_matches(env, monkeypatch):
    import socket

    data, store = env
    played = _finished(store)
    assert played is not None
    svc = build_demo_service(store, lambda: D.NOW)
    s, _ = svc.set_context(None, D.MAIN, seq=1)
    for fid in (played, 424242, D.OTHER):
        s.thread(fid).add(Turn("owner", "Who won?", D.NOW))
        s.thread(fid).add(Turn("lucy", "Here is what I found.", D.NOW))

    def no_network(*a, **k):
        raise AssertionError("no network call is allowed")

    monkeypatch.setattr(socket, "create_connection", no_network)
    with create_app(data, lucy=svc).server.test_request_context("/lucy"):
        rows = lucy_ui.recent_card(svc)[1].children
    by_name = {_text(r.children[0]): r for r in rows}
    from diski9.lucy.context import stored_fixtures

    names = stored_fixtures(store, [played])[played]
    label = f"{names['home_team']} v {names['away_team']}"
    assert label in by_name and "played" in _text(by_name[label])
    assert "Match no longer listed (ref 424242)" in by_name
    assert "Glenmoor v Carrow" in by_name and "played" not in _text(by_name["Glenmoor v Carrow"])
    assert not any(n.startswith("Match ") and "no longer" not in n for n in by_name)
    # opening the played match still loads its own conversation
    s2, c2 = svc.set_context(None, played, seq=2)
    assert c2.fixture_id == played and [t.text for t in s2.thread().turns][:1] == ["Who won?"]


def test_week_list_falls_back_to_the_saved_research_names(env, monkeypatch):
    data, store = env
    svc = _researched(store, fid=D.OTHER)
    monkeypatch.setattr(lucy_ui, "stored_fixtures", lambda *_a, **_k: {})
    monkeypatch.setattr(lucy_ui, "upcoming_fixtures", lambda *_a, **_k: [])
    with create_app(data, lucy=svc).server.test_request_context("/lucy"):
        labels, played = lucy_ui.week_labels(svc, [D.OTHER, 777])
    assert labels == {D.OTHER: "Glenmoor v Carrow", 777: "Match no longer listed (ref 777)"}
    assert played == set()


# ------------------------------------------------------------------ J: composer hold
def test_composer_has_a_hold_notice_and_the_send_guard_never_dispatches_while_loading():
    page_js = lucy_ui.SEND_JS
    guard = page_js[page_js.index("lucyLoading === '1'") : page_js.index("let text = ''")]
    assert "return none;" in guard and "hold(t.w)" in guard  # held: nothing returned
    js = (pathlib.Path(lucy_ui.__file__).parent / "assets" / "diski9.js").read_text()
    for words in ("Your message hasn't been sent; ", "press Send when it's ready.",
                  " is ready. Press Send.", "You changed match to ",
                  "to ask about "):  # fmt: skip
        assert words in js, words
    hold = js[js.index("window.diski9LucyHold = {") : js.index("function sync()")]
    for banned in ("click(", "lucy-outbox", "set_props('lucy-outbox'", "innerHTML", "fetch("):
        assert banned not in hold, banned
    note = lucy_ui.hold_note("lw")
    assert note.role == "status" and getattr(note, "aria-live") == "polite"


BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = { widths: {}, errors: [] };
  const fs = require('fs'); if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  for (const W of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: W, height: 900 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage(); const r = {};
    p.on('pageerror', e => out.errors.push(W + ': ' + e.message));
    const posts = []; p.on('request', q => { if (q.method() === 'POST') posts.push(q.url()); });
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-f-card');
    await p.waitForSelector('.ref-probs-card');
    await p.waitForTimeout(600);
    r.phone = W <= 600;  // CP9.7: phones show the four perspectives two by two
    const shot = async (sel, name) => { if (!SHOTS) return;
      const el = p.locator(sel).first(); await el.scrollIntoViewIfNeeded();
      await el.screenshot({ path: SHOTS + '/' + name + '_' + W + '.png' }); };
    const over = () => p.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth);
    r.overflow = [await over()];
    // C: Talking About
    r.talk = await p.evaluate(() => {
      const card = document.querySelector('.lucy-page [id*="lucy-match"]');
      const k = [...card.children].map(e => e.className || e.tagName);
      const a = card.querySelector('a.lucy-open-lab');
      const cs = getComputedStyle(a);
      return { order: k.slice(0, 3), href: a.getAttribute('href'), width: a.getBoundingClientRect().width,
               cardWidth: card.getBoundingClientRect().width, color: cs.color, bg: cs.backgroundColor,
               navLab: !!document.querySelector('a[href="/lab"]') };
    });
    await shot('.lucy-page [id*="lucy-match"]', 'talking_about');
    await p.focus('.lucy-page a.lucy-open-lab');
    r.talk.focusOutline = await p.evaluate(() => getComputedStyle(document.activeElement).outlineStyle);
    await p.evaluate(() => document.activeElement.blur());
    // B: Probabilities, each market
    const geom = () => p.evaluate(() => {
      const t = document.querySelector('.ref-probs');
      const ths = [...t.querySelectorAll('thead th')];
      const row = [...t.querySelector('tbody tr').children];
      return { widths: ths.map(x => Math.round(x.getBoundingClientRect().width * 10) / 10),
               align: row.map(x => getComputedStyle(x).textAlign),
               headAlign: ths.map(x => getComputedStyle(x).textAlign),
               colors: row.slice(1).map(x => getComputedStyle(x).color),
               weights: row.slice(1).map(x => getComputedStyle(x).fontWeight),
               sizes: row.slice(1).map(x => getComputedStyle(x).fontSize),
               layout: getComputedStyle(t).tableLayout,
               headings: ths.map(x => x.innerText.trim()),
               overflowCard: t.closest('.ref-card').scrollWidth <= t.closest('.ref-card').clientWidth + 1 };
    });
    r.probs = {};
    for (const [label, key] of [['Match Result', '1X2'], ['Both Teams to Score', 'BTTS'], ['Over/Under 2.5', 'OU25']]) {
      await p.locator('.ref-probs-card label', { hasText: label }).click();
      await p.waitForFunction((k) => {
        const t = document.querySelector('.ref-probs tbody'); if (!t) return false;
        return t.querySelectorAll('tr').length === (k === '1X2' ? 3 : 2); }, key, { timeout: 10000 });
      await p.waitForTimeout(250);
      r.probs[key] = r.phone ? await p.evaluate(() => {
        const g = document.querySelector('.ref-2x2'); const card = g.closest('.ref-card');
        return { cells: [...g.querySelectorAll('.ref-2x2-cell')].map(c => c.querySelector('.ref-2x2-head').innerText.trim()),
                 visible: getComputedStyle(g).display === 'grid',
                 tableHidden: getComputedStyle(document.querySelector('.ref-probs')).display === 'none',
                 overflowCard: card.scrollWidth <= card.clientWidth + 1 }; }) : await geom();
      await shot('.ref-probs-card', 'probabilities_' + key);
    }
    r.overflow.push(await over());
    // F: the recommendation card, popover closed then open
    await p.locator('.lucy-f-card').first().scrollIntoViewIfNeeded();
    const card = () => p.evaluate(() => {
      const d = document.querySelector('details.lucy-wcc');
      const pop = d.querySelector('.lucy-wcc-pop'); const rc = pop.getBoundingClientRect();
      const next = d.nextElementSibling;
      return { open: d.open, popVisible: pop.checkVisibility() && rc.height > 0, right: rc.right, left: rc.left,
               maxH: getComputedStyle(pop).maxHeight, ovy: getComputedStyle(pop).overflowY,
               popW: rc.width, inner: innerWidth, nextIsInvite: next.classList.contains('lucy-invite'),
               links: [...pop.querySelectorAll('a')].map(a => [a.innerText, a.getAttribute('href'), a.getAttribute('rel'), a.getAttribute('target')]),
               popOverflow: pop.scrollWidth <= pop.clientWidth + 1,
               // owner refinement: the open panel spans the recommendation card's content
               // width, edge to edge with the teal summary and the gold invitation
               edges: (() => { const card = d.closest('.lucy-f-card');
                 const box = (sel) => { const e = card.querySelector(sel); if (!e) return null;
                   const b = e.getBoundingClientRect(); return [b.left, b.right]; };
                 const cs = getComputedStyle(card); const cr = card.getBoundingClientRect();
                 return { pop: [rc.left, rc.right], summary: box('.lucy-f-summary'), invite: box('.lucy-invite'),
                          content: [cr.left + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft),
                                    cr.right - parseFloat(cs.borderRightWidth) - parseFloat(cs.paddingRight)],
                          cardOverflow: card.scrollWidth <= card.clientWidth + 1 }; })(),
               active: document.activeElement === d.querySelector('summary') };
    });
    r.closed = await card();
    await shot('.lucy-f-card', 'recommendation_closed');
    const before = posts.length;
    await p.locator('details.lucy-wcc > summary').click();
    r.clicked = await card();
    await shot('.lucy-f-card', 'recommendation_open');
    r.overflow.push(await over());
    // a click inside the panel keeps it open; outside closes it
    await p.locator('.lucy-wcc-pop p').click({ position: { x: 4, y: 4 } });
    r.insideKeeps = (await card()).open;
    await p.locator('.lucy-page h1').click();
    r.outsideCloses = !(await card()).open;
    // keyboard: Enter opens, Escape closes and returns focus to the summary
    await p.focus('details.lucy-wcc > summary'); await p.keyboard.press('Enter');
    r.keyOpen = (await card()).open;
    await p.keyboard.press('Tab');
    r.focusInLink = await p.evaluate(() => !!document.activeElement.closest('.lucy-wcc-pop'));
    await p.keyboard.press('Escape');
    const k = await card(); r.escClosed = !k.open; r.escFocus = k.active;
    // touch-style tap opens it too; the summary again closes it
    await p.locator('details.lucy-wcc > summary').dispatchEvent('click');
    r.tapOpen = (await card()).open;
    await p.locator('details.lucy-wcc > summary').click();
    r.summaryCloses = !(await card()).open;
    await p.waitForTimeout(400);
    r.postsDuringPopover = posts.length - before;
    // the supporting evidence (a long source name) wraps inside the card
    await p.locator('.lucy-f .lucy-details > summary').first().click();
    r.evidence = await p.evaluate(() => {
      const ul = document.querySelector('.lucy-f-evidence');
      return { text: ul.innerText, fits: ul.scrollWidth <= ul.clientWidth + 1 };
    });
    r.overflow.push(await over());
    // the conversation reply with a rendered link
    r.reply = await p.evaluate(() => {
      const m = [...document.querySelectorAll('.lucy-page .lucy-msg.lucy .lucy-md')].pop();
      return { text: m.innerText, links: [...m.querySelectorAll('a')].map(a => [a.innerText, a.getAttribute('href')]),
               fits: m.scrollWidth <= m.clientWidth + 1 };
    });
    await shot('.lucy-page .lucy-msg.lucy >> nth=-1', 'reply_link');
    // G: This Week's Matches with a played match recovered from the store
    r.week = await p.locator('.lucy-page .lucy-resumes').innerText();
    await shot('.lucy-page .lucy-resumes', 'week_played');
    r.overflow.push(await over());
    out.widths[W] = r; await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _shots() -> str:
    return os.environ.get("DISKI9_SHOTS", "")


def test_browser_probabilities_talking_about_popover_reply_and_week(env):
    data, store = env
    played = _finished(store)
    svc = _researched(store)
    s = svc.open()
    s.thread(D.MAIN).add(Turn("owner", "Any team news?", D.NOW))
    s.thread(D.MAIN).add(Turn("lucy", f"Yes. [BBC Sport]({LONG_URL}) reports the striker is "
                              f"out for fixture {D.MAIN}. Also {LONG_TOKEN}.", D.NOW))  # fmt: skip
    s.thread(played).add(Turn("owner", "How did that go?", D.NOW))
    s.thread(played).add(Turn("lucy", "They drew.", D.NOW))
    srv, base = _serve(create_app(data, lucy=svc))
    try:
        r = _node(BROWSER, f"const BASE = '{base}'; const SHOTS = {json.dumps(_shots())};\n")
    finally:
        srv.shutdown()
    assert r["errors"] == [], r["errors"]
    for w, x in r["widths"].items():
        assert all(x["overflow"]), (w, x["overflow"])
        # C
        t = x["talk"]
        assert "lucy-card-k" in t["order"][0] and "lucy-open-lab" in t["order"][1], (w, t)
        assert "dash-dropdown" in t["order"][2], (w, t)  # the match picker
        assert t["href"] == f"/lab?fixture={D.MAIN}&ctx=research" and t["navLab"]
        assert t["width"] >= t["cardWidth"] - 40 and t["color"] == "rgb(45, 212, 191)"
        assert t["focusOutline"] == "solid"
        # B: equal numeric widths, centred, one colour/weight/size, in every market
        for key, g in x["probs"].items():
            if x["phone"]:  # CP9.7: two by two on phones, the table hidden
                assert g["visible"] and g["tableHidden"] and g["overflowCard"], (w, key, g)
                assert g["cells"] == ["Diski 9 model", "Lucy's assessment", "Your View",
                                      "Market"], (w, g)  # fmt: skip
                continue
            nums = g["widths"][1:]
            assert len(nums) == 4 and max(nums) - min(nums) <= 1.0, (w, key, g["widths"])
            assert abs(g["widths"][0] - sum(g["widths"]) * 0.34) <= 2.0, (w, key, g["widths"])
            assert g["layout"] == "fixed" and g["overflowCard"], (w, key)
            assert g["align"][0] in ("left", "start") and set(g["align"][1:]) == {"center"}
            assert g["headAlign"][1:] == ["center"] * 4
            assert len(set(g["colors"])) == 1 and len(set(g["weights"])) == 1
            assert len(set(g["sizes"])) == 1
            assert g["colors"][0] == "rgb(230, 237, 243)"  # --text, no Lucy blue
            assert g["headings"][1:] == ["Diski 9 model", "Lucy's assessment", "Your View",
                                         "Market"]  # fmt: skip
        # F: the popover
        assert not x["closed"]["open"] and not x["closed"]["popVisible"]
        assert x["closed"]["nextIsInvite"]
        o = x["clicked"]
        assert o["open"] and o["popVisible"] and o["popOverflow"], (w, o)
        assert o["left"] >= 0 and o["right"] <= o["inner"] and o["maxH"].endswith("px")
        assert o["ovy"] == "auto"
        e = o["edges"]  # full card content width, aligned with the summary and invitation
        for other in (e["summary"], e["invite"], e["content"]):
            assert abs(e["pop"][0] - other[0]) <= 1 and abs(e["pop"][1] - other[1]) <= 1, (w, e)
        assert e["cardOverflow"], (w, e)
        hrefs = [lk[1] for lk in o["links"]]
        assert CLEAN_LONG in hrefs and "https://brookvale.example/news/team-news" in hrefs
        assert all(lk[2] == REL and lk[3] == "_blank" for lk in o["links"])
        assert all("http" not in lk[0] for lk in o["links"])
        assert x["insideKeeps"] and x["outsideCloses"], w
        assert x["keyOpen"] and x["focusInLink"] and x["escClosed"] and x["escFocus"], w
        assert x["tapOpen"] and x["summaryCloses"], w
        assert x["postsDuringPopover"] == 0, w  # no Dash callback, no request of any kind
        assert LONG_SOURCE in x["evidence"]["text"] and x["evidence"]["fits"], w
        # the reply: anchors with names, never a full URL; the fixture id is a name
        rep = x["reply"]
        assert ["BBC Sport", CLEAN_LONG] in rep["links"] and rep["fits"], (w, rep)
        assert "http" not in rep["text"] and str(D.MAIN) not in rep["text"]
        assert "Brookvale v Ashford" in rep["text"]
        # G
        assert "played" in x["week"] and "Match " not in x["week"].replace("Matches", "")


HOLD = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = { errors: [], widths: {} };
  const fs = require('fs'); if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  for (const W of WIDTHS) {
    const ctx = await b.newContext({ viewport: { width: W, height: 900 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage(); const r = {};
    p.on('pageerror', e => out.errors.push(W + ': ' + e.message));
    const pick = async (label) => { await p.locator('.lucy-page .lucy-pick').click();
                                    await p.getByRole('option', { name: label }).click(); };
    const loaded = (name) => p.waitForFunction((n) => document.body.dataset.lucyLoading === '0'
        && document.querySelector('.lucy-page .lucy-ctx').innerText.includes(n), name, { timeout: 20000 });
    const note = () => p.locator('.lucy-page .lucy-hold').innerText();
    const owned = () => p.locator('.lucy-page .lucy-msg.owner').count();
    const input = '.lucy-page .lucy-composer input';
    const shot = async (name) => { if (!SHOTS) return;
      const el = p.locator('.lucy-page .lucy-convo'); await el.scrollIntoViewIfNeeded();
      const box = await el.boundingBox();
      await p.screenshot({ path: SHOTS + '/' + name + '_' + W + '.png',
        clip: { x: box.x, y: Math.max(0, box.y + box.height - 260), width: box.width, height: 260 } }); };
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await pick(A); await loaded('Brookvale v Ashford');
    const startTurns = await owned();
    // 1. typed, then a slow change of match; Send while it loads is held and says so
    await p.fill(input, 'How do they set up away from home?');
    await pick(B);
    await p.waitForFunction(() => document.body.dataset.lucyLoading === '1', null, { timeout: 5000 });
    r.ariaDuring = await p.locator('.lucy-page .lucy-send').getAttribute('aria-disabled');
    r.loadingAtPress = await p.evaluate(() => document.body.dataset.lucyLoading);
    // a real press: Playwright itself would wait for an aria-disabled button to enable
    await p.locator('.lucy-page .lucy-send').click({ force: true });
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-hold').innerText.length > 0, null, { timeout: 5000 });
    r.waiting = await note();
    await shot('composer_waiting');
    r.waitingInput = await p.inputValue(input);
    r.ownedWhileLoading = (await owned()) - startTurns;
    // 2. the match arrives: the notice changes and nothing is sent by itself
    await loaded('Glenmoor v Carrow');
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-hold').innerText.includes('is ready'), null, { timeout: 5000 });
    r.ready = await note();
    r.ariaAfter = await p.locator('.lucy-page .lucy-send').getAttribute('aria-disabled');
    await p.waitForTimeout(2500);
    r.ownedAfterLoad = (await owned()) - startTurns; r.inputAfterLoad = await p.inputValue(input);
    // 3. Enter while another change loads (keyboard path), then the match changes again
    await pick(A);
    await p.waitForFunction(() => document.body.dataset.lucyLoading === '1', null, { timeout: 5000 });
    r.changedWhileLoading = await note();
    await p.focus(input); await p.keyboard.press('Enter');
    r.enterHeld = (await owned()) - startTurns;
    await loaded('Brookvale v Ashford');
    await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-hold').innerText.includes('press Send to ask about'), null, { timeout: 5000 });
    r.changed = await note();
    await shot('composer_match_changed');
    await p.waitForTimeout(2000);
    r.ownedAfterChange = (await owned()) - startTurns; r.inputAfterChange = await p.inputValue(input);
    // 4. the deliberate send goes with the match on screen, and the notice clears
    await p.locator('.lucy-page .lucy-send').click();
    await p.waitForFunction(() => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.typing)').length > 1, null, { timeout: 20000 });
    await p.waitForTimeout(800);
    r.afterSend = await note(); r.inputAfterSend = await p.inputValue(input);
    r.overflow = await p.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth);
    out.widths[W] = r; await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_held_message_waits_says_so_and_never_sends_itself(env):
    data, store = env
    widths = {}
    for w in (390, 768, 1280):  # a fresh service per width: its own threads and ledger
        svc = build_demo_service(store, ticking(lambda: D.NOW))
        real = svc.set_context
        sent = []
        real_send = svc.send

        def slowed(session_id, fixture_id, _real=real, **kw):
            time.sleep(1.5)  # every change of match loads slowly: time to press Send
            return _real(session_id, fixture_id, **kw)

        def recording(*a, _real=real_send, _sent=sent, **kw):
            _sent.append((a[1] if len(a) > 1 else kw.get("text"), kw.get("bound")))
            return _real(*a, **kw)

        svc.set_context = slowed
        svc.send = recording
        srv, base = _serve(create_app(data, lucy=svc))
        try:
            head = (f"const BASE = '{base}'; const WIDTHS = [{w}]; "
                    f"const SHOTS = {json.dumps(_shots())}; "
                    "const A = 'Brookvale v Ashford · Premier League'; "
                    "const B = 'Glenmoor v Carrow · Premier League';\n")  # fmt: skip
            r = _node(HOLD, head)
        finally:
            srv.shutdown()
        assert r["errors"] == [], r["errors"]
        widths[w] = (r["widths"][str(w)], sent, svc)
    for w, (r, sent, svc) in widths.items():
        text = "How do they set up away from home?"
        assert r["ariaDuring"] == "true" and r["ariaAfter"] is None, w
        assert r["loadingAtPress"] == "1", w
        assert r["waiting"] == ("Waiting for Glenmoor v Carrow to finish loading. Your message "
                                "hasn't been sent; press Send when it's ready."), (w, r)  # fmt: skip
        assert r["waitingInput"] == text and r["ownedWhileLoading"] == 0
        assert r["ready"] == "Glenmoor v Carrow is ready. Press Send.", w
        assert r["ownedAfterLoad"] == 0 and r["inputAfterLoad"] == text  # no automatic send
        assert r["changedWhileLoading"].startswith("You changed match to Brookvale v Ashford.")
        assert "Waiting for Brookvale v Ashford" in r["changedWhileLoading"]
        assert r["enterHeld"] == 0
        assert r["changed"] == ("You changed match to Brookvale v Ashford. Your message hasn't "
                                "been sent; press Send to ask about Brookvale v Ashford."), w  # fmt: skip
        assert r["ownedAfterChange"] == 0 and r["inputAfterChange"] == text
        assert r["afterSend"] == "" and r["inputAfterSend"] == "" and r["overflow"]
        # exactly one dispatch, made deliberately, bound to the match then on screen
        assert len(sent) == 1, (w, sent)
        assert sent[0][0] == text and sent[0][1]["f"] == D.MAIN
        s = svc.open()
        assert [t.text for t in s.thread(D.MAIN).turns if t.role == "owner"] == [text]
        assert [t for t in s.thread(D.OTHER).turns if t.role == "owner"] == []


def test_shortened_reason_never_cuts_inside_a_link():
    """The default one-line reason (about 220 characters) moves its cut before a link
    rather than splitting it; the full text is unchanged one click away."""
    from diski9.app.lucy_research_ui import _first_sentence

    link = "[BBC Sport](https://www.bbc.co.uk/sport/football/articles/abc?utm_source=x)"
    text = "Lineups are due later " + "x" * 180 + " per " + link + " and more after."
    short = _first_sentence(text)
    assert short.endswith("…") and "](" not in short and "https://" not in short
    # a full stop inside a URL is not a sentence end
    assert _first_sentence("See https://example.com/a.b. c then. Next.").endswith("then.")
    assert _first_sentence("Short one. Second.") == "Short one."
