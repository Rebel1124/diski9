"""CP9.6 workstream K: the Model Signal on Home and Match Lab outcome cards, and the
complete retirement of the high-risk underdog warning (presentation only: no
eligibility, scoring, configuration or fingerprint changes).

Browser checks (pill placement at 390 / 768 / 1280 px, mouse / keyboard / touch,
selection unchanged): tests/test_a3_guidance_browser.py."""

from __future__ import annotations

import copy
import json
import math
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from diski9.app.challenge import callbacks as cb
from diski9.app.challenge import components as c
from diski9.app.challenge import integration, pages
from diski9.app.challenge.service import ChallengeService, key_str
from diski9.app.data import LEAGUE_SHORT
from diski9.challenge import signal as sig
from diski9.challenge.config import A3_432_V1, BROAD60_432_V1, DEFAULT_CONFIG
from diski9.challenge.roundsheet import snapshot_from_research_pool
from diski9.challenge.signal import model_signal
from diski9.challenge.structured import SelectionBlock, assess_outcome, selection_blocks

from .test_a3_guidance import classes, text, walk
from .test_challenge_ui import POOL, _Data, _DataWithResults

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src/diski9"
LOCAL = lambda d, f="": ""  # noqa: E731
HIGHER = (
    "The Diski 9 model estimates a materially higher probability than the market for this "
    "outcome. Explore the Match Lab to understand why."
)
LOWER = (
    "The Diski 9 model estimates a materially lower probability than the market for this "
    "outcome. Explore the Match Lab to understand why."
)
RESEARCH = Path(
    "/tmp/claude-0/-home-user-diski9/eb3c3bc5-da1c-503c-83fc-865d7cfe873d/scratchpad/msig/"
    "outcomes.json"
)


# =================================================================== the rule
@pytest.mark.parametrize(
    ("model", "market", "expected"),
    [
        # exactly 10 pp (inclusive; 0.6 - 0.5 == 0.09999999999999998 in binary)
        (0.6, 0.5, "higher"),
        (0.4, 0.5, "lower"),
        (0.4, 0.3, "higher"),
        (0.2, 0.3, "lower"),
        # 9.99 pp
        (0.5999, 0.5, None),
        (0.4001, 0.5, None),
        (0.3999, 0.3, None),
        # exactly 20% of the market: 14 pp at 0.70, 18 pp at 0.90
        (0.84, 0.70, "higher"),
        (0.56, 0.70, "lower"),
        (0.8399, 0.70, None),
        (0.8401, 0.70, "higher"),
        (0.5601, 0.70, None),
        (0.5599, 0.70, "lower"),
        (0.72, 0.90, "lower"),
        (0.7201, 0.90, None),
        (0.7199, 0.90, "lower"),
        (1.0, 0.90, None),  # 10 pp is not enough at 0.90
        # only the absolute rule met (11 pp < 14 pp): no signal
        (0.81, 0.70, None),
        (0.59, 0.70, None),
        # only the relative rule met (25% of the market, but 5 pp < 10 pp): no signal
        (0.25, 0.20, None),
        (0.15, 0.20, None),
        # both met
        (0.40, 0.15, "higher"),
        (0.30, 0.60, "lower"),
    ],
)
def test_threshold_boundaries_and_direction(model, market, expected):
    assert model_signal(model, market, True) == expected
    assert model_signal(model, market, False) is None  # ineligible: never


def test_threshold_is_the_larger_of_10pp_and_20_percent():
    assert sig.threshold(0.30) == 0.10 and sig.threshold(0.50) == 0.10
    assert sig.threshold(0.70) == pytest.approx(0.14) and sig.threshold(0.90) == pytest.approx(0.18)
    assert 0.6 - 0.5 < 0.10  # why the inclusive boundary needs the tolerance
    assert sig.TOLERANCE == 1e-9


def test_full_precision_never_the_rounded_display():
    # 59.96% vs 50.0% displays as "60.0%" and "50.0%" (10.0 pp) but is 9.96 pp: no signal
    assert f"{0.5996 * 100:.1f}" == "60.0"
    assert model_signal(0.5996, 0.5, True) is None
    # 83.96% vs 70.0% displays as a 14.0 pp gap but is below 14 pp: no signal
    assert f"{0.8396 * 100:.1f}" == "84.0"
    assert model_signal(0.8396, 0.70, True) is None
    # identical rounded displays (44.5% vs 34.5%), different full-precision answers
    assert {f"{x * 100:.1f}" for x in (0.4451, 0.4449)} == {"44.5"}
    assert {f"{x * 100:.1f}" for x in (0.3449, 0.3451)} == {"34.5"}
    assert model_signal(0.4451, 0.3449, True) == "higher"  # 10.02 pp
    assert model_signal(0.4449, 0.3451, True) is None  # 9.98 pp
    # the tolerance is far below display precision
    assert model_signal(0.5 + 0.1 - 2e-9, 0.5, True) is None


@pytest.mark.parametrize(
    ("model", "market", "expected"),
    [
        (0.20, 0.0, None),  # zero market: never
        (0.0, 0.30, "lower"),  # zero model: valid and evaluated
        (0.0, 0.05, None),  # evaluated, 5 pp
        (None, 0.30, None),  # State C
        (math.nan, 0.30, None),
        (0.5, math.nan, None),
        (math.inf, 0.30, None),
        (0.5, math.inf, None),
        (-math.inf, 0.30, None),
        (1.2, 0.30, None),
        (-0.1, 0.30, None),
        (0.0, -0.3, None),
        (0.5, 1.2, None),
        (1.0, 1.0, None),
        (0.5, 1.0, "lower"),  # market 1 is in range
        (True, 0.30, None),  # booleans are not probabilities
        ("0.6", 0.30, None),
        (0.6, None, None),
    ],
)
def test_edge_inputs(model, market, expected):
    assert model_signal(model, market, True) == expected


def test_tolerance_applies_to_the_threshold_only_never_to_validity():
    assert model_signal(0.0, 1.0 + 1e-12, True) is None  # market just above 1
    assert model_signal(-1e-12, 0.30, True) is None  # model just below 0
    assert model_signal(0.4, 1e-12, True) == "higher"  # tiny but positive market is valid
    assert model_signal(0.4, 0.0, True) is None


def test_outcome_signal_reads_only_the_model_and_market_probabilities():
    o = SimpleNamespace(model_probability=0.6, market_probability=0.5)
    assert sig.outcome_signal(o, "B") == "higher"
    assert sig.outcome_signal(o, None) is None
    src = (SRC / "challenge/signal.py").read_text()
    code = re.sub(r'""".*?"""', "", src, flags=re.S)  # docstrings mention Your View
    assert "personal" not in code and "lucy" not in code.lower() and "import diski9" not in code


def test_owner_wording_verbatim():
    assert sig.EXPLANATION == {"higher": HIGHER, "lower": LOWER}
    assert sig.SIGNAL_LABEL == "Model Signal"
    assert sig.SHORT["higher"] == (
        "Model Signal: the Diski 9 model is materially higher than the market"
    )
    assert (
        sig.SHORT["lower"] == "Model Signal: the Diski 9 model is materially lower than the market"
    )


# ------------------------------------------------------------ research figures (K4)
@pytest.mark.skipif(not RESEARCH.exists(), reason="saved research rows not available")
def test_reproduces_the_research_figures():
    d = json.loads(RESEARCH.read_text())
    assert d["config"] == "a3-432-v1"
    rows = d["rows"]
    eligible = [r for r in rows if r["eligible"]]
    flags = [r for r in rows if model_signal(r["model"], r["mkt"], r["eligible"])]
    dirs = Counter(model_signal(r["model"], r["mkt"], True) for r in flags)
    assert (len(rows), len(eligible), len(flags)) == (525, 516, 46)
    assert len({r["fixture"] for r in flags}) == 25
    assert len({(r["fixture"], r["market"]) for r in flags}) == 27
    assert dirs == {"higher": 23, "lower": 23}


# ================================================================= the cards
@pytest.fixture(scope="module")
def svc():
    return ChallengeService(_Data())


@pytest.fixture(scope="module")
def snap(svc):
    s = svc.demo()
    assert s.config is DEFAULT_CONFIG is A3_432_V1
    return s


def bucket_of(snap, o):
    a = assess_outcome(o, snap.snapshot_at, snap.config)
    return a.bucket if a.eligible else None


def flagged(snap, direction=None):
    return [
        o
        for o in snap.outcomes
        if (d := sig.outcome_signal(o, bucket_of(snap, o))) and direction in (None, d)
    ]


def card_signals(node) -> dict:
    """{outcome key: direction} for every wrapped card in a rendered tree."""
    out = {}
    for w in classes(node, "ch-sig-wrap"):
        btn, det = w.children
        d = det.className.split()[1].removeprefix("sig-")
        out[btn.id["k"]] = d
    return out


def card_buttons(node) -> dict:
    return {
        n.id["k"]: n
        for n in walk(node)
        if type(n).__name__ == "Button" and isinstance(getattr(n, "id", None), dict)
        and n.id.get("t") in ("pick", "labpick", "labreplace")
    }  # fmt: skip


def test_demo_round_has_signals_in_both_directions(snap):
    assert flagged(snap, "higher") and flagged(snap, "lower")


def test_card_with_signal_is_wrapped_with_a_separate_native_disclosure(snap):
    for direction, wording in (("higher", HIGHER), ("lower", LOWER)):
        o = flagged(snap, direction)[0]
        b = bucket_of(snap, o)
        card = c.outcome_button(o, b, None, False, config=snap.config)
        assert type(card).__name__ == "Div" and card.className == "ch-sig-wrap"
        btn, det = card.children
        assert type(btn).__name__ == "Button" and btn.id == {"t": "pick", "k": key_str(o.key)}
        assert type(det).__name__ == "Details" and det.className == f"ch-sig sig-{direction}"
        summary, pop = det.children
        assert type(summary).__name__ == "Summary" and "Model Signal" in text(summary)
        assert classes(summary, "ch-sig-dot")  # the dot icon, plus the words
        assert text(pop) == wording and "info-pop" in pop.className
        # nothing interactive inside the button
        assert not [n for n in walk(btn) if type(n).__name__ in ("Details", "Summary", "Button")
                    and n is not btn]  # fmt: skip
        assert sig.SHORT[direction] in btn.title and sig.SHORT[direction] in getattr(
            btn, "aria-label"
        )
        assert "arrow" not in json.dumps(card.to_plotly_json(), default=str)  # no arrows
        _, _, title = c.outcome_state(o, b, None, False, config=snap.config)
        assert title == btn.title  # in-place refreshes keep the same title


def test_card_without_signal_is_the_unchanged_button(snap):
    o = next(o for o in snap.outcomes if bucket_of(snap, o) and o not in flagged(snap))
    card = c.outcome_button(o, bucket_of(snap, o), None, False, config=snap.config)
    assert type(card).__name__ == "Button"
    assert "Model Signal" not in card.title and not classes(card, "ch-sig")
    # ineligible outcomes never carry it, even with a large gap
    big = next(
        o for o in snap.outcomes
        if o.model_probability is not None and abs(o.model_probability - o.market_probability) > 0.2
    )  # fmt: skip
    assert type(c.outcome_button(big, None, None, False, config=snap.config)).__name__ == "Button"


@pytest.mark.parametrize(
    "block",
    [SelectionBlock.FIXTURE_TAKEN, SelectionBlock.BUCKET_FULL,
     SelectionBlock.WOULD_BLOCK_COMPLETION, SelectionBlock.SELECTED],
)  # fmt: skip
def test_blocked_but_eligible_cards_show_it_and_stay_blocked(snap, block):
    o = flagged(snap)[0]
    b = bucket_of(snap, o)
    plain_cls, plain_dis, _ = c.outcome_state(o, b, block, False, config=snap.config)
    card = c.outcome_button(o, b, block, False, config=snap.config)
    btn = card.children[0]
    assert card.className == "ch-sig-wrap"
    assert btn.className == plain_cls and btn.disabled is plain_dis
    if block is not SelectionBlock.SELECTED:
        assert btn.disabled  # every restriction still enforced
    locked = c.outcome_button(o, b, None, True, config=snap.config)
    assert locked.className == "ch-sig-wrap" and locked.children[0].disabled


def test_replace_mode_card_keeps_the_signal(snap):
    o = flagged(snap)[0]
    card = c.outcome_button(o, bucket_of(snap, o), SelectionBlock.FIXTURE_TAKEN, False,
                            id_type="labreplace", show_you=True, replace_from="Home win",
                            config=snap.config)  # fmt: skip
    btn = card.children[0]
    assert btn.id["t"] == "labreplace" and "st-replace" in btn.className and not btn.disabled
    assert "Model Signal: the Diski 9 model is materially" in btn.title


def test_your_view_never_changes_the_signal(snap):
    for o in flagged(snap)[:6]:
        b = bucket_of(snap, o)
        base = card_signals(html_div([c.outcome_button(o, b, None, False, config=snap.config)]))
        for personal in (o.market_probability, 0.0, 0.999, o.model_probability):
            card = c.outcome_button(o, b, None, False, personal, show_you=True, config=snap.config)
            assert card_signals(html_div([card])) == base
    calm = next(o for o in snap.outcomes if bucket_of(snap, o) and o not in flagged(snap))
    card = c.outcome_button(calm, bucket_of(snap, calm), None, False, 0.999, show_you=True,
                            config=snap.config)  # fmt: skip
    assert type(card).__name__ == "Button"  # a far-away Your View adds no signal


def html_div(children):
    from dash import html

    return html.Div(children)


def test_eligibility_and_selection_state_identical_with_and_without_signals(snap, monkeypatch):
    blocks_cases = [None, SelectionBlock.SELECTED, SelectionBlock.FIXTURE_TAKEN,
                    SelectionBlock.BUCKET_FULL]  # fmt: skip
    with_sig = {}
    for o in snap.outcomes:
        for blk in blocks_cases:
            card = c.outcome_button(o, bucket_of(snap, o), blk, False, config=snap.config)
            btn = card.children[0] if card.className == "ch-sig-wrap" else card
            with_sig[(o.key, blk)] = (btn.id, btn.className, btn.disabled, btn.title)
    monkeypatch.setattr(c, "outcome_signal", lambda o, b: None)
    for o in snap.outcomes:
        for blk in blocks_cases:
            btn = c.outcome_button(o, bucket_of(snap, o), blk, False, config=snap.config)
            assert type(btn).__name__ == "Button"
            bid, cls, dis, title = with_sig[(o.key, blk)]
            assert (bid, cls, dis) == (btn.id, btn.className, btn.disabled)
            assert title.split(" · Model Signal")[0] == btn.title


# ------------------------------------------------- Home, Match Lab and freshness
def _home(svc, snap, fixture, sels=()):
    cards, _ = pages.fixture_list(svc, snap, list(sels), {"search": fixture.home}, LOCAL, False)
    return html_div(cards)


def test_home_and_match_lab_show_the_same_signals(svc, snap):
    data = _DataWithResults(snap)
    state, _ = cb.apply_action(svc, None, "mode", "demo")
    fids = sorted({o.fixture_id for o in flagged(snap)})
    assert len(fids) >= 10
    for fid in fids:
        fx = snap.fixture(fid)
        home = _home(svc, snap, fx)
        lab = integration.lab_panel(svc, data, state, fid, {}, None)
        expected = {
            key_str(o.key): sig.outcome_signal(o, bucket_of(snap, o))
            for o in flagged(snap)
            if o.fixture_id == fid
        }
        home_sigs = {k: d for k, d in card_signals(home).items() if k.startswith(f"{fid}|")}
        assert home_sigs == expected, fid
        assert card_signals(lab) == expected, fid


def test_a_new_price_edition_turns_the_signal_on_and_off(svc, snap):
    """Computed at render from the current snapshot: nothing is stored."""
    o = flagged(snap, "higher")[0]
    pool = copy.deepcopy(POOL)
    fx = next(f for f in pool["fixtures"] if f["fixture_id"] == o.fixture_id)
    row = next(r for r in fx["outcomes"] if r["market"] == str(o.market)
               and r["outcome"] == str(o.outcome))  # fmt: skip
    # the next edition prices the outcome close to the model: the signal goes
    row["p_market"] = o.model_probability - 0.02
    later = snapshot_from_research_pool(pool, snap.round_id, LEAGUE_SHORT, A3_432_V1)
    o2 = later.outcome(o.key)
    assert bucket_of(later, o2) is not None  # still eligible
    key = key_str(o.key)
    assert card_signals(_home(svc, snap, snap.fixture(o.fixture_id))).get(key) == "higher"
    assert key not in card_signals(_home(svc, later, later.fixture(o.fixture_id)))
    # and back again in a further edition (a model above the new price by 12 pp)
    row["p_market"] = o.model_probability - 0.12
    again = snapshot_from_research_pool(pool, snap.round_id, LEAGUE_SHORT, A3_432_V1)
    o3 = again.outcome(o.key)
    assert bucket_of(again, o3) is not None
    assert card_signals(_home(svc, again, again.fixture(o.fixture_id))).get(key) == "higher"
    # the outcome itself (a dataclass) decides; the same card follows any new values
    b = bucket_of(snap, o)
    assert type(c.outcome_button(replace(o, model_probability=o.market_probability), b, None,
                                 False, config=snap.config)).__name__ == "Button"  # fmt: skip
    assert type(c.outcome_button(replace(o, model_probability=None), b, None, False,
                                 config=snap.config)).__name__ == "Button"  # fmt: skip


def test_in_place_refresh_titles_match_the_full_render(svc, snap):
    keys = [o.key for o in flagged(snap)]
    states = pages.outcome_states(svc, snap, [], keys, False)
    for o, (cls, dis, title) in zip(flagged(snap), states, strict=True):
        btn = c.outcome_button(o, bucket_of(snap, o), None, False, config=snap.config).children[0]
        assert (cls, dis, title) == (btn.className, btn.disabled, btn.title)
        assert "Model Signal" in title


# ------------------------------------------------ tracker and final review: neither
def _signal_portfolio(snap, only=None) -> list[str]:
    """A deterministic valid 4/3/2 portfolio (optionally from the fixture ids in
    ``only``) that takes outcomes carrying a Model Signal first (test helper)."""
    marked = {o.key for o in flagged(snap)}
    pool = [o for o in snap.outcomes if only is None or o.fixture_id in only]
    pool.sort(key=lambda o: o.key not in marked)  # stable: signals first
    sel, need = [], {"A": 4, "B": 3, "C": 2}
    for code in "CAB":
        for o in pool:
            if (
                need[code]
                and bucket_of(snap, o) == code
                and o.key not in selection_blocks(sel, snap.outcomes, snap.snapshot_at, snap.config)
            ):
                sel.append(o)
                need[code] -= 1
    assert not any(need.values()) and marked & {o.key for o in sel}
    return [key_str(o.key) for o in sel]


def test_tracker_and_final_review_show_no_signal_and_no_high_risk(svc, snap):
    keys = _signal_portfolio(snap)
    assert set(keys) & {key_str(o.key) for o in flagged(snap)}
    state = dict(pages.DEFAULT_STATE, mode="demo", fp=snap.fingerprint, selections=keys)
    t = pages.tracker_view(svc, snap, keys, False)
    r = pages.review(svc, snap, keys, svc.availability("demo"), state, LOCAL)
    for view in (t, r):
        s = json.dumps(view.to_plotly_json(), default=str)
        assert "ch-sig" not in s and "Model Signal" not in s
        assert not re.search(r"high[- ]risk|underdog|ch-risk", s, re.I)


# =================================================================== retirement
ACTIVE = [SRC / "app", SRC / "challenge"]
# computer-opponent personalities (a nickname and a bio line) are not the warning
ALLOWED = {SRC / "challenge/opponents.py"}


def test_no_high_risk_text_anywhere_active():
    hits = []
    for root in ACTIVE:
        for p in root.rglob("*"):
            if p.suffix not in (".py", ".css", ".js") or p in ALLOWED:
                continue
            for i, line in enumerate(p.read_text().splitlines(), 1):
                if re.search(r"high[- _]?risk|underdog|ch-risk", line, re.I):
                    hits.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()}")
    assert hits == []
    assert not (SRC / "challenge/guidance.py").exists()
    assert "underdog" in (SRC / "challenge/opponents.py").read_text()  # left alone


def test_signal_css_tokens_and_no_risk_styles():
    css = (SRC / "app/assets/style.css").read_text()
    root = css[css.index(":root {") : css.index("}", css.index(":root {"))]
    assert "--signal: #f4a08a;" in root
    assert "--signal-dim: rgba(240, 128, 104, 0.14);" in root
    assert "--signal-line: rgba(240, 128, 104, 0.55);" in root
    assert "details.ch-sig" in css and ".ch-sig-wrap" in css
    assert ".ch-risk" not in css
    js = (SRC / "app/assets/diski9.js").read_text()
    assert "details.ch-sig" in js  # shares the term popovers' Escape / one-open handling


def test_configuration_and_fingerprints_unchanged():
    assert DEFAULT_CONFIG is A3_432_V1
    assert A3_432_V1.fingerprint().startswith("91dba48a002a")
    assert BROAD60_432_V1.fingerprint().startswith("b8cb7c0372e6")
    cfg_src = (SRC / "challenge/config.py").read_text()
    assert "signal" not in cfg_src.lower()
