"""Scenario A3, Checkpoint 3: user guidance and the educational popovers (presentation
only: no calculation, eligibility, scoring or configuration changes).

The high-risk underdog warning was retired in CP9.6 (workstream K) and replaced by the
Model Signal: tests/test_cp96_model_signal.py."""

from __future__ import annotations

import json
import math
import types
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.app import education, lab, views
from diski9.app.challenge import pages
from diski9.app.challenge.service import DEMO_POOL, DEMO_ROUND_ID, ChallengeService
from diski9.app.data import LEAGUE_SHORT
from diski9.challenge.config import A3_432_V1, BROAD60_432_V1, DEFAULT_CONFIG
from diski9.challenge.roundsheet import snapshot_from_research_pool
from diski9.odds.implied import normalise
from diski9.odds.value import edge_pp, expected_value

POOL = json.loads(Path(DEMO_POOL).read_text())
down, up = (lambda x: math.nextafter(x, 0.0)), (lambda x: math.nextafter(x, 1.0))


def walk(node):
    yield node
    kids = getattr(node, "children", None)
    if kids is None:
        return
    for k in kids if isinstance(kids, list | tuple) else [kids]:
        if k is not None and not isinstance(k, str | int | float):
            yield from walk(k)


def classes(node, cls):
    return [n for n in walk(node) if cls in (getattr(n, "className", "") or "").split()]


def text(node) -> str:
    out = []
    for n in walk(node):
        kids = getattr(n, "children", None)
        for k in kids if isinstance(kids, list | tuple) else [kids]:
            if isinstance(k, str):
                out.append(k)
    return " ".join(out)


# ======================================================================= copy
APPROVED = {
    "market_probability": "The market’s estimated chance of an outcome occurring, after "
    "adjusting for the bookmaker’s margin.",
    "model_probability": "Diski 9’s estimated chance of an outcome occurring, based on its "
    "statistical football model. This is an estimate, not a guarantee.",
    "edge": "The difference between your estimated probability (using Diski 9’s model or your "
    "own adjusted view) and the market probability, measured in percentage points. A positive "
    "estimated edge does not prove a genuine advantage.",
    "ev": "The estimated average net return per unit staked over many similar selections, using "
    "the estimated probability and Diski 9’s reference odds. Positive estimated EV does not "
    "guarantee a profit.",
    "reference_odds": "Decimal odds derived from the median odds across qualifying independent "
    "bookmaker groups. These are reference odds used for calculations and may differ from the "
    "odds offered by an individual bookmaker.",
}


def test_glossary_holds_the_approved_definitions():
    for key, wording in APPROVED.items():
        assert education.short(key) == wording
    assert education.GLOSSARY["model_probability"]["title"] == "Goal Model Probability (D9)"
    assert education.GLOSSARY["reference_odds"]["title"] == "Reference Odds"
    # Checkpoint 3.1 added only Reference Odds; CP9.7 Stage 2b (P9-D4 terminology) adds the
    # two State B terms (their wording is pinned in test_cp97_stage2b)
    assert set(education.GLOSSARY) == set(APPROVED) | {"market_implied", "probability_difference"}


def test_approved_guidance_wording():
    assert education.GUIDANCE_TITLE == "Understanding Model Probabilities"
    assert education.GUIDANCE_P1.startswith(
        "Goal Model probabilities are estimates, not guarantees."
    )
    assert "genuine advantage (Edge) or positive Expected Value (EV)" in education.GUIDANCE_P1
    assert "explore the Match Lab for additional factors" in education.GUIDANCE_P2
    assert "review the match factors on this page" in education.GUIDANCE_P2_LAB
    # CP9.6 K: the high-risk underdog warning is retired (no text, no component)
    assert not [n for n in dir(education) if "UNDERDOG" in n.upper()]


def test_glossary_is_the_single_source_for_decide_help():
    """CP9.6-B/C Decide: one popover per concept from the central glossary."""
    help_text = text(lab.decide_help())
    for k in ("model_probability", "market_probability", "edge", "ev", "reference_odds"):
        assert education.short(k) in help_text and education.GLOSSARY[k]["title"] in help_text
    assert views.info is education.info  # the existing popover, re-exported


# ------------------------------------------------- explanations match the calculations
def test_market_probability_is_proportional_margin_removal():
    probs = normalise({"H": "2.00", "D": "3.40", "A": "4.00"}, {"H", "D", "A"})
    raw = {"H": 1 / 2.0, "D": 1 / 3.4, "A": 1 / 4.0}
    total = sum(raw.values())
    assert total > 1  # the bookmaker margin
    for k in raw:
        assert float(probs[k]) == pytest.approx(raw[k] / total, abs=1e-12)
    assert float(sum(probs.values())) == pytest.approx(1.0)  # "after adjusting for the margin"


def test_edge_is_percentage_points_and_ev_is_per_unit_staked_with_reference_odds():
    assert edge_pp(0.55, 0.48) == pytest.approx(7.0)  # "measured in percentage points"
    assert expected_value(0.55, Decimal("2.10")) == pytest.approx(0.155)  # p x odds - 1
    # EV uses the displayed reference odds (with margin), not the margin-free market price
    assert expected_value(0.476, Decimal("2.10")) == pytest.approx(0.476 * 2.10 - 1)
    assert expected_value(0.5, None) is None and expected_value(0.5, "1.00") is None


# ===================================================================== components
def test_term_renders_one_accessible_popover():
    t = education.term("Edge", "edge")
    det = classes(t, "term-info")
    assert len(det) == 1 and type(det[0]).__name__ == "Details"  # native disclosure
    summary = det[0].children[0]
    assert type(summary).__name__ == "Summary"
    assert getattr(summary, "aria-label") == "What is Edge?"
    assert education.short("edge") in text(det[0])
    both = education.term("Rank by", "edge", "ev")
    assert education.short("edge") in text(both) and education.short("ev") in text(both)


def test_term_suffix_keeps_label_button_and_punctuation_together():
    t = education.term("D9", "model_probability", suffix=":")
    assert t.className == "term-keep"  # white-space: nowrap (style.css)
    assert t.children[1] == ":" and t.children[0].className == "term"
    assert classes(t, "term-info") and education.term("D9", "model_probability").className == "term"
    css = (Path(education.__file__).parent / "assets" / "style.css").read_text()
    assert ".term-keep { white-space: nowrap; }" in css
    assert "details.term-info > summary { position: relative; width: 24px; height: 24px;" in css


# ----------------------------------------------------------- application views
def _service(snap):
    data = types.SimpleNamespace(clock=lambda: snap.snapshot_at + timedelta(hours=1), engine=None)
    return ChallengeService(data=data)


@pytest.fixture(scope="module")
def snaps():
    v1 = snapshot_from_research_pool(POOL, DEMO_ROUND_ID, LEAGUE_SHORT, BROAD60_432_V1)
    a3 = snapshot_from_research_pool(POOL, DEMO_ROUND_ID, LEAGUE_SHORT, A3_432_V1)
    return v1, a3


# ------------------------------------------------------ one explanation per view
def test_builder_legend_terms_and_guidance_once(snaps):
    _, a3 = snaps
    svc = _service(a3)
    state = dict(pages.DEFAULT_STATE, mode="demo", fp=a3.fingerprint, selections=[])
    b = pages.builder(svc, a3, [], svc.availability("demo"), {"source": "market"},
                      lambda d, f="": "", None, state)  # fmt: skip
    assert len(classes(b, "model-guidance")) == 1
    legend = classes(b, "ch-legend")[0]
    assert len(classes(legend, "term-info")) == 2  # Mkt and D9, once each
    keep = classes(legend, "term-keep")  # label, button and colon stay together
    assert [k.children[1] for k in keep] == [":", ":"]
    assert education.GUIDANCE_P2 in text(classes(b, "model-guidance")[0])


def test_review_headers_have_one_term_each(snaps):
    _, a3 = snaps
    head = pages.picks_table([])
    assert len(classes(head, "term-info")) == 2  # Market and Diski 9


def test_match_lab_comparison_has_five_terms_and_lab_guidance():
    # the rendered table is checked in tests/test_a3_guidance_browser.py
    # CP9.6-B/C Decide: one popover per concept, in the help line under the table
    src = Path(lab.__file__).read_text()
    assert lab.HELP_KEYS == ("model_probability", "market_probability", "reference_odds",
                             "edge", "ev")  # fmt: skip
    help_ = lab.decide_help()
    assert len(classes(help_, "term-info")) == 5
    for label in ("Model", "Market", "Odds", "Edge", "EV"):
        assert label in text(help_), label
    assert 'html.Th("Outcome · odds")' in src  # no popover inside the table header
    g = education.model_guidance("lab")
    assert education.GUIDANCE_P2_LAB in text(g) and education.GUIDANCE_P2 not in text(g)


def test_configuration_and_fingerprints_unchanged():
    assert DEFAULT_CONFIG is A3_432_V1  # A3 is the launch default (Checkpoint 4C)
    assert BROAD60_432_V1.fingerprint().startswith("b8cb7c0372e6")
    assert A3_432_V1.fingerprint().startswith("91dba48a002a")
    assert replace(A3_432_V1) == A3_432_V1
