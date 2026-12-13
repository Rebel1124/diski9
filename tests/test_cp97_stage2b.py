"""CP9.7 Stage 2b: the State B value rule in the Match Lab (CP9.7-A; P9-D4, P9-D4-R1).

In State B the starting point is market-implied, so there is never an independent Model
Edge or Model EV. When Your View changes the estimated goals, the Match Lab now shows Your
View fair odds, Your View Probability Difference (against the actual margin-adjusted
market probability) and Your View Estimated EV (at the consensus reference odds), with
the fit quality and the subjective-assessment note. The subtraction-only split of the
difference stays in the analytics and its tests but is not shown on the card (owner-approved
simplification). Every number comes from Lucy's deterministic analytics
(``football_tools.analytics.scenario_probabilities`` and ``market_rows``): one
calculation, not two.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from diski9.app import education, lab
from diski9.app.challenge import training
from diski9.challenge import analysis as pa
from diski9.football_tools import analytics as fta
from diski9.match_research.framework import CATEGORY_KEYS, CONTEXT_KEY
from diski9.odds.value import edge_pp, edge_text, ev_text, expected_value
from diski9.screener import goal_model as gm

from .test_app import EPL_FIX, data, populated  # noqa: F401  (fixtures)
from .test_phase8_cp2b1 import STATE_B, STATE_C, _add_state_b_odds, _detail, _text
from .test_phase8_cp2b2 import UCL_B, UEL_B, enable, euro  # noqa: F401  (fixture)
from .test_phase8_cp2b2 import _data as euro_data
from .test_phase8_cp2b2 import _detail as euro_detail


def _state(**kw):
    st = lab.new_state()
    for path, v in kw.items():
        if path == "manual_home":
            st["manual"]["home"] = v
        elif path == "context_home":
            st["context"]["home"] = v
        else:
            cat, side = path.rsplit("_", 1)
            st["cats"][cat][side] = v
    return st


@pytest.fixture
def b(data):  # noqa: F811
    _add_state_b_odds(data.engine)
    lc, _ = _detail(data, STATE_B)
    _, ov, _ = data.detail(STATE_B)
    return lc.r, ov


# ======================================================================= worked example
def test_authoritative_worked_example():
    """Design §9.1, with its own inputs: market fair probability 46.7%, reference odds
    2.05, Your View 53.8%. The same functions the Match Lab and Lucy use."""
    diff = edge_pp(0.538, 0.467)
    ev = expected_value(0.538, 2.05)
    assert diff == pytest.approx(7.1) and edge_text(diff) == "+7.1 pp"
    assert ev == pytest.approx(0.1029, abs=1e-12)  # +10.29% at full precision
    assert ev_text(ev) == "+10.3%"  # the existing EV display convention (one decimal)
    assert fta.fair_odds(0.538) == pytest.approx(1 / 0.538) and f"{1 / 0.538:.2f}" == "1.86"
    # EV is never calculated at fair odds as though they were a price
    assert expected_value(0.538, fta.fair_odds(0.538)) == pytest.approx(0.0)


# ============================================================ parity with Lucy's analytics
def _lucy_rows(r, ov, st):
    """Lucy's own path: calculation.preview through analytics.scenario, then market_rows,
    on the same baseline (rounded starting goals, fitted probabilities) and adjustments."""
    sp = lab.starting_point(r)
    base = lab.baseline_rounded(r)
    baseline = SimpleNamespace(state="B",
                               estimated_goals={s: Decimal(str(base[s])) for s in ("home", "away")},
                               probabilities=sp["probabilities"])  # fmt: skip
    values = {CONTEXT_KEY: {s: Decimal(str(st["context"][s])) for s in ("home", "away")}}
    values |= {k: {s: Decimal(str(st["cats"][k][s])) for s in ("home", "away")}
               for k in CATEGORY_KEYS}  # fmt: skip
    sc = fta.scenario(baseline, values)
    dm = lab.displayed_market(ov, "1X2")
    return fta.market_rows("B", lab.MARKET_OF["1X2"], dm, sc, "fitting_residual"), sc


def test_match_lab_and_lucy_produce_identical_rows(b):
    r, ov = b
    st = _state(squad_home=0.20, fitness_away=-0.10)
    mine = lab.state_b_rows(r, "1X2", ov, st)
    lucy, sc = _lucy_rows(r, ov, st)
    assert mine["attribution_basis"] == "fitting_residual"
    assert mine["outcomes"] == lucy["outcomes"]  # every cell, at full precision
    assert lab.state_b_scenario(r, st)["probabilities"] == sc["probabilities"]
    assert not mine["unadjusted"] and not sc["unadjusted"]


def test_difference_ev_fair_odds_and_split_use_the_authoritative_inputs(b):
    r, ov = b
    st = _state(squad_home=0.20)
    rows = lab.state_b_rows(r, "1X2", ov, st)
    sc = lab.state_b_scenario(r, st)
    probs = sc["probabilities"]
    for o in rows["outcomes"]:
        k, c, a = o["outcome"], o["adjusted"], o["attribution_pp"]
        mp = o["market_probability"]
        assert mp is not None and mp != probs["stored_baseline"][k]  # actual, not fitted
        # Probability Difference against the actual margin-adjusted market probability
        assert c["total_difference_pp"] == edge_pp(probs["adjusted"][k], mp)
        # Estimated EV at the consensus reference odds, never at the fair odds
        assert c["ev"] == expected_value(probs["adjusted"][k], o["consensus_odds"])
        assert c["fair_odds"] == 1 / probs["adjusted"][k]
        # the parts reconcile with the total at full precision
        parts = a["fitting_residual"] + a["rounding_of_starting_goals"] + \
            a["qualitative_adjustments"]  # fmt: skip
        assert abs(parts - a["total"]) < 1e-9 and a["total"] == c["total_difference_pp"]
        assert a["fitting_residual"] == edge_pp(probs["stored_baseline"][k], mp)
        assert a["qualitative_adjustments"] == edge_pp(
            probs["adjusted"][k], probs["starting_from_rounded_goals"][k]
        )
        # display rounding happens in the text only
        assert c["total_difference_display"] == edge_text(c["total_difference_pp"])
        assert c["ev_display"] == ev_text(c["ev"])
        assert c["fair_odds_display"] == f"{c['fair_odds']:.2f}"


def _find_all(node, pred, out=None):
    out = [] if out is None else out
    if isinstance(node, (list, tuple)):
        for k in node:
            _find_all(k, pred, out)
        return out
    if pred(node):
        out.append(node)
    kids = getattr(node, "children", None)
    for k in kids if isinstance(kids, (list, tuple)) else ([kids] if kids is not None else []):
        _find_all(k, pred, out)
    return out


def _classes(node) -> str:
    return getattr(node, "className", None) or ""


def test_adjusted_view_shows_your_view_only_with_note_and_fit(b):
    r, ov = b
    _, cmp = lab.lab_outputs(r, "1X2", ov, _state(squad_home=0.20))
    text = _text(cmp)
    for s in (lab.STATE_B_VALUE_NOTE, "Yours", "Market", "Difference", "Your EV", "Fair odds",
              "not an independent edge", lab.NO_EDGE_NOTE,
              "Bookmaker consensus (actual)", "What these mean",
              "The two rows may differ because one pair of estimated goals",
              "Making no selection"):  # fmt: skip
        assert s in text, s
    assert "The two rows differ because" not in text  # "may differ" (owner refinement)
    # no independent model column or Model EV (only the note saying there is none)
    assert "col-model" not in str(cmp)
    assert "Model EV" not in text.replace(lab.NO_EDGE_NOTE, "")
    assert "Positive estimated EV based on your view" in text
    rows = lab.state_b_rows(r, "1X2", ov, _state(squad_home=0.20))
    assert all("model" not in o for o in rows["outcomes"])


def test_the_split_is_not_on_the_card_but_stays_in_the_analytics(b):
    """Owner-approved simplification: no "How the difference splits" section, table,
    paragraph or expander, and nothing in its place; the split itself is unchanged."""
    r, ov = b
    st = _state(squad_home=0.20)
    _, cmp = lab.lab_outputs(r, "1X2", ov, st)
    text, raw = _text(cmp), str(cmp)
    for gone in ("How the difference splits", "Rounding of the starting goals", "Fit residual",
                 "sb-split", "sb-attribution"):  # fmt: skip
        assert gone not in raw and gone not in text, gone
    # the only expanders left are the existing glossary popovers ("What these mean")
    help_ = str(lab.state_b_help())
    for d in _find_all(cmp, lambda n: type(n).__name__ == "Details"):
        assert str(d) in help_, _text(d)
    assert not hasattr(lab, "state_b_attribution")
    # one value table only (plus the fitted-vs-actual table); no replacement component
    tables = _find_all(cmp, lambda n: type(n).__name__ == "Table")
    assert sorted(_classes(t) for t in tables) == sorted([
        "grid compact value-table decide-table sb-value adjusted",
        "grid compact lab-table fitted-cmp"])  # fmt: skip
    # the analytics still split and reconcile the difference at full precision
    rows = lab.state_b_rows(r, "1X2", ov, st)
    assert rows["attribution_withheld"] is None
    for o in rows["outcomes"]:
        a = o["attribution_pp"]
        assert abs(a["fitting_residual"] + a["rounding_of_starting_goals"]
                   + a["qualitative_adjustments"] - a["total"]) < 1e-9  # fmt: skip


def test_the_fit_note_is_beside_the_goals_not_on_the_value_card(b):
    """Owner refinement (P9-CP97-2B-ACCEPT): the card does not show the estimated goals, so
    it carries no fit-quality sentence about them, in any State B presentation. The note
    (good or approximate) stays beside the estimated goals in Identify; the fit itself, the
    quality classification and the fitted-vs-actual table are unchanged."""
    r, ov = b
    sp = lab.starting_point(r)
    assert sp["quality"] == "good"
    store, fid, _ = _saved_earlier(r, _state(squad_home=0.20))
    kept = lab.stored_adjustment(store, fid, r)
    for st in (_state(squad_home=0.20), _state(), kept):  # adjusted, unadjusted, preserved
        for odds in (ov, None):
            _, cmp = lab.lab_outputs(r, "1X2", odds, st)
            text = _text(cmp)
            assert not any(note in text for note in lab.FIT_NOTE.values())
            assert "fit-note" not in str(cmp)
            assert "Bookmaker consensus (actual)" in text and "may differ" in text
    assert lab.FIT_NOTE["good"] in _text(lab.baseline_section(r, "1X2"))
    # an approximate fit keeps its warning beside the goals
    approx = {**r, "_starting_point": {**sp, "quality": "approximate"}}
    assert lab.FIT_NOTE["approximate"] in _text(lab.baseline_section(approx, "1X2"))
    _, cmp = lab.lab_outputs(approx, "1X2", ov, _state(squad_home=0.20))
    assert lab.FIT_NOTE["approximate"] not in _text(cmp)


def test_colour_classes_carry_meaning_only(b):
    """Yours, Market and Fair odds are ordinary numbers; green and red only for the signed
    difference and EV; the verdict uses the table's positive green, not an outcome
    identity colour (the computed colours are checked in the browser test)."""
    r, ov = b
    _, cmp = lab.lab_outputs(r, "1X2", ov, _state(squad_home=0.20))
    table = _find_all(cmp, lambda n: "sb-value" in _classes(n))[0]
    for tr in _find_all(table, lambda n: type(n).__name__ == "Tr")[1:]:
        cells = tr.children
        assert _classes(cells[1]) == "num strong"  # Yours: the .sb-value foreground rule
        assert _classes(cells[2]) == "num" and _classes(cells[5]) == "num sb-fair"
        assert _classes(cells[3]).startswith("num val-") and _classes(cells[4]).startswith(
            "num val-")  # fmt: skip
    verdict = _find_all(cmp, lambda n: "val-pos-text" in _classes(n))[0]
    strong = _find_all(verdict, lambda n: type(n).__name__ == "Strong")[0]
    assert not _classes(strong)  # .val-pos-text strong: the positive green
    css = (Path(lab.__file__).parent / "assets" / "style.css").read_text()
    assert ".decide-table.sb-value td.strong { color: var(--text); }" in css
    assert css.index(".decide-table.sb-value td.strong") > css.index(
        ".decide-table td.strong { color: var(--accent); }")  # fmt: skip
    assert (
        ".val-pos-text strong { color: #56d364; }" in css
        and ".value-cell.v-pos .v-main, .val-pos, .card-value.v-pos { color: #56d364; }" in css
    )


# ========================================================== the unadjusted rule (P9-D4-R1)
@pytest.mark.parametrize("st", [
    _state(),  # all zero
    _state(squad_home=0.20, fitness_home=-0.20),  # offsetting non-zero adjustments
    _state(manual_home=0.004),  # removed by the rounding to 0.01
])  # fmt: skip
def test_unadjusted_views_withhold_every_value(b, st):
    r, ov = b
    sc = lab.state_b_scenario(r, st)
    assert sc["unadjusted"] and sc["probabilities"]["adjusted"] == lab.starting_point(r)[
        "probabilities"]  # fmt: skip
    rows = lab.state_b_rows(r, "1X2", ov, st)
    assert all(o["adjusted"] is None for o in rows["outcomes"])
    assert {o["adjusted_unavailable_reason"] for o in rows["outcomes"]} == {
        "unadjusted_market_implied_view"
    }
    _, cmp = lab.lab_outputs(r, "1X2", ov, st)
    text = _text(cmp)
    assert lab.STATE_B_UNADJUSTED_NOTE in text and "Your EV" not in text
    assert "Fair odds" not in text and "How the difference splits" not in text


def test_fit_residual_alone_never_unlocks_values(b):
    """The fitted probabilities differ from the market (the residual is not zero), yet an
    unadjusted view shows no difference."""
    r, ov = b
    sp = lab.starting_point(r)
    dm = lab.displayed_market(ov, "1X2")
    from diski9.odds.value import compare

    residuals = [
        abs(o.edge) for o in compare(dm.market, sp["probabilities"], dm.consensus).outcomes
    ]
    assert max(residuals) > 0
    assert all(o["adjusted"] is None for o in lab.state_b_rows(r, "1X2", ov, _state())["outcomes"])


def test_clipping_that_removes_a_change_is_unadjusted_and_one_team_change_is_adjusted():
    sp = {
        "source": "market",
        "label": "Market-implied Model",
        "quality": "good",
        "estimated_goals": {"home": 10.0, "away": 1.15},
        "probabilities": gm.markets(10.0, 1.15),
        "consensus": {},
        "stamp": "x",
    }
    r = {"goal_model": {"available": False}, "_starting_point": sp, "fixture": {"id": 1}}
    assert lab.state_b_scenario(r, _state(manual_home=1.0))["unadjusted"]  # 11 -> held at 10
    one = lab.state_b_scenario(r, _state(squad_away=0.10))
    assert not one["unadjusted"]
    assert one["probabilities"]["adjusted"] == gm.markets(10.0, 1.25)


def test_missing_market_data_fabricates_nothing(b):
    r, _ = b
    assert lab.state_b_rows(r, "1X2", None, _state(squad_home=0.2)) is None
    _, cmp = lab.lab_outputs(r, "1X2", None, _state(squad_home=0.2))
    text = _text(cmp)
    assert "Market data unavailable" in text and "Your EV" not in text and "%" not in \
        text.split("Bookmaker consensus")[0]  # fmt: skip
    _, cmp0 = lab.lab_outputs(r, "1X2", None, _state())
    assert lab.STATE_B_UNADJUSTED_NOTE in _text(cmp0)


def _saved_earlier(r, st, home_shift=-0.10):
    """A Match Lab store with Your View saved against an earlier starting point of the
    same fixture and matchup (the home baseline ``home_shift`` from today's)."""
    method, fid, home, away = lab.model_context(r).split("|")
    stamp = f"{method}|{fid}|{float(home) + home_shift:.2f}|{away}"
    return {fid: st, lab.CONTEXT_KEY: {fid: stamp}}, fid, stamp


def test_a_preserved_view_is_kept_unchanged_and_compared_with_the_current_market(b):
    """Owner decision (Stage 2b refinement): a saved view from an earlier starting point
    keeps its saved estimated goals (never rebased) and is compared with the market of
    this context as it stands, with a short disclosure; no split is invented."""
    r, ov = b
    store, fid, _ = _saved_earlier(r, _state(squad_home=0.20))
    kept = lab.stored_adjustment(store, fid, r)
    assert kept is not None and kept.get(lab.KEPT_KEY)
    base = lab.baseline_rounded(r)
    saved_home = round(base["home"] - 0.10 + 0.20, 2)  # earlier baseline + its adjustment
    est = lab.user_estimates(r, kept)
    assert est["home"] == pytest.approx(saved_home) and est["away"] == pytest.approx(base["away"])
    assert store[fid] == _state(squad_home=0.20)  # the saved assessment is untouched
    rows = lab.state_b_rows(r, "1X2", ov, kept)
    dm = lab.displayed_market(ov, "1X2")
    from diski9.odds.value import compare

    current = {o.key: o for o in compare(dm.market, gm.markets(saved_home, base["away"]),
                                         dm.consensus).outcomes}  # fmt: skip
    for o in rows["outcomes"]:
        c, k = o["adjusted"], o["outcome"]
        assert c["probability"] == pytest.approx(gm.markets(saved_home, base["away"])[k])
        assert o["market_probability"] == current[k].market_probability  # today's market
        assert c["ev"] == expected_value(c["probability"], o["consensus_odds"])
        assert o["attribution_pp"] is None  # the move cannot be separated: none invented
    assert rows["attribution_withheld"] == "preserved_view"
    _, cmp = lab.lab_outputs(r, "1X2", ov, kept)
    text = _text(cmp)
    assert lab.PRESERVED_VIEW_NOTE in text and "Your EV" in text
    # an ordinary active view (current starting point) has no such disclosure
    same = {fid: _state(squad_home=0.20), lab.CONTEXT_KEY: {fid: lab.model_context(r)}}
    active = lab.stored_adjustment(same, fid, r)
    assert not active.get(lab.KEPT_KEY)
    _, plain = lab.lab_outputs(r, "1X2", ov, active)
    assert lab.PRESERVED_VIEW_NOTE not in _text(plain)
    assert lab.state_b_rows(r, "1X2", ov, active)["attribution_withheld"] is None


def test_frozen_and_incompatible_views_are_never_carried_over(b):
    r, ov = b
    store, fid, stamp = _saved_earlier(r, _state(squad_home=0.20))
    # a frozen round key keeps its identity rule: another starting point is never applied
    frozen = {f"r:7:{fid}": store[fid], lab.CONTEXT_KEY: {f"r:7:{fid}": stamp}}
    assert lab.stored_adjustment(frozen, f"r:7:{fid}", r) is None
    # another fixture's stamp (incompatible) is never applied or re-expressed
    method, _, home, away = stamp.split("|")
    other = {fid: store[fid], lab.CONTEXT_KEY: {fid: f"{method}|999999|{home}|{away}"}}
    assert lab.stored_adjustment(other, fid, r) is None


def test_lucy_sees_preserved_adjustments_against_their_own_baseline():
    """Lucy's Your View tool reports a preserved view's own adjustments relative to its
    original baseline and says a later baseline move is not the owner's judgement."""
    from diski9.owner_tools import tools as ot

    note = ot.STATUS_NOTES[ot.yv.PRESERVED]
    assert "nothing was rebased" in note and "not part of the owner's judgement" in note


def test_basis_is_the_fit_residual_only_when_the_prices_are_the_fit_inputs(b):
    r, ov = b
    sp = lab.starting_point(r)
    dm = lab.displayed_market(ov, "1X2")
    assert lab.state_b_basis(sp, dm) == "reproduced"
    assert lab.state_b_basis({**sp, "freshness": "historical"}, dm) == "current"
    moved = {**sp, "consensus": {**sp["consensus"], "home": sp["consensus"]["home"] + 0.01}}
    assert lab.state_b_basis(moved, dm) == "current"


# ========================================================== State A and State C unchanged
def test_state_a_decide_is_unchanged(data):  # noqa: F811
    lc, _ = _detail(data, EPL_FIX)
    r, ov, _ = data.detail(EPL_FIX)
    r = lc.r
    st = _state(squad_home=0.20)
    _, cmp = lab.lab_outputs(r, "1X2", ov, st)
    sp = lab.starting_point(r)
    mine = lab.adjusted_probabilities(lab.user_estimates(r, st))
    assert str(cmp) == str(lab.decide_view("1X2", ov, sp["probabilities"], mine))
    assert "col-model" in str(cmp) and lab.STATE_B_VALUE_NOTE not in _text(cmp)


def test_state_c_has_no_numerical_pathway(data):  # noqa: F811
    lc, _ = _detail(data, STATE_C)
    _, ov, _ = data.detail(STATE_C)
    assert lab.starting_point(lc.r) is None
    out, cmp = lab.lab_outputs(lc.r, "1X2", ov, _state(squad_home=0.2))
    assert out == [] and "Your EV" not in _text(cmp) and "Difference" not in _text(cmp)


def test_lucy_state_b_rows_unchanged_and_now_carry_fair_odds():
    """D-B8: fair odds were deferred to CP9.7-A; every value cell now has them (1 / p)."""
    cells = fta._value_cells(0.25, SimpleNamespace(edge=1.0, ev=0.1))
    assert cells["fair_odds"] == 4.0 and cells["fair_odds_display"] == "4.00"
    assert fta.fair_odds(0) is None and fta.fair_odds(None) is None


# ======================================================================== European
def test_european_state_b_gets_the_value_check_when_adjusted(euro, monkeypatch):  # noqa: F811
    enable(monkeypatch, 2, 3)
    d = euro_data(euro)
    for fid in (UCL_B, UEL_B):
        lc, _ = euro_detail(d, fid)
        _, ov, _ = d.detail(fid)
        assert lc.r["goal_model"]["reason"] == "european_competition"
        _, cmp = lab.lab_outputs(lc.r, "1X2", ov, _state(squad_home=0.20))
        text = _text(cmp)
        assert lab.STATE_B_VALUE_NOTE in text and "Your EV" in text, fid
        # the same refined presentation: foreground Yours, plain verdict, no split
        assert "sb-value" in str(cmp) and "How the difference splits" not in text, fid
        assert not any(note in text for note in lab.FIT_NOTE.values()), fid
        for v in _find_all(cmp, lambda n: "val-pos-text" in _classes(n)):
            assert not any(_classes(s_) for s_ in _find_all(
                v, lambda n: type(n).__name__ == "Strong")), fid  # fmt: skip
        assert "col-model" not in str(cmp)
        assert "Model EV" not in text.replace(lab.NO_EDGE_NOTE, "")
        _, cmp0 = lab.lab_outputs(lc.r, "1X2", ov, _state())
        assert lab.STATE_B_UNADJUSTED_NOTE in _text(cmp0) and "Your EV" not in _text(cmp0)
        assert "_ctx" not in lc.r and lc.kind == "live"  # latest data only, never frozen


# ========================================================= terminology and portfolio labels
def test_glossary_and_training_ground_describe_state_b_consistently():
    for key in ("market_implied", "probability_difference"):
        g = education.GLOSSARY[key]
        assert g["title"] and "independent" in g["short"]
    text = _text(training.topic_probabilities())
    # owner refinement: "your probability difference", not "your edge"; the example stays
    assert (
        "The gap is your  probability difference" in text
        and "how much more likely you think something is than the market does" in text
    )
    assert "your edge" not in text.lower() and "Difference (pp)" in text
    assert "A positive probability difference does not automatically beat the margin" in text
    assert (
        "Market-implied starting points." in text
        and "not an independent statistical edge" in text
        and "Without a change to the estimated goals, none of them are shown" in text
    )
    labels = [label for label, _ in lab.STATE_B_HELP]  # no Model or Edge popover in State B
    assert "Difference" in labels and not {"Model", "Edge"} & set(labels)
    assert "Market-implied Estimate" in _text(lab.state_b_help())


def test_portfolio_labels_are_explicit_and_the_hierarchy_is_unchanged():
    assert pa.PERSONAL_SOURCES == ("adjusted", "model", "implied", "market")
    assert "your adjustment" in pa.PERSONAL_SOURCE_NOTE and "not an independent edge" in (
        pa.PERSONAL_SOURCE_NOTE
    )
    o = SimpleNamespace(key=("f", "1X2", "home"), model_probability=None,
                        market_probability=0.4)  # fmt: skip
    assert pa.personal_probability({}, {o.key: 0.45})(o) == 0.45  # market-implied tier
    assert pa.personal_probability({o.key: 0.5}, {o.key: 0.45})(o) == 0.5  # adjusted first
    assert pa.personal_probability(None, None)(o) == 0.4  # market consensus last


# ======================================================================= browser
BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  const colourOf = (p, sel) => p.evaluate((sel) => { const e = document.querySelector(sel);
    return e ? getComputedStyle(e).color : null; }, sel);
  const token = (p, v) => p.evaluate((v) => { const d = document.createElement('div');
    d.style.color = `var(${v})`; document.body.appendChild(d);
    const c = getComputedStyle(d).color; d.remove(); return c; }, v);
  const all = (p, sel) => p.evaluate((sel) => [...document.querySelectorAll(sel)]
    .map(e => getComputedStyle(e).color), sel);
  // screenshots only: sticky bars would cover the card in an element capture
  const unstick = (p) => p.evaluate(() => [...document.querySelectorAll('*')].forEach(e => {
    const pos = getComputedStyle(e).position;
    if (pos === 'sticky' || pos === 'fixed') e.style.position = 'static'; }));
  const overflow = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  for (const w of WIDTHS) {
    const r = {};
    // ---- an ordinary active view: adjust from the current starting point
    let ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
    let p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    await p.goto(BASE + 'lab?fixture=' + FID + '&ctx=research');
    await p.waitForSelector('.lab-source.market', { timeout: 30000 });
    await p.setViewportSize({ width: w, height: 900 });
    await p.locator('.lab-tab.t-evaluate').click();
    const inc = p.locator('[id*="cat-inc"][id*="squad"][id*="home"]');
    for (let i = 0; i < 4; i++) await inc.click();
    await p.waitForFunction(() => document.querySelector('#lab-output') &&
      document.querySelector('#lab-output').innerText.includes('+0.20'), null, { timeout: 30000 });
    await p.locator('.lab-tab.t-decide').click();
    await p.waitForSelector('#lab-compare .sb-value', { timeout: 30000 });
    r.text = await p.locator('#lab-compare').innerText();
    r.colours = {
      text: await token(p, '--text'), accent: await token(p, '--accent'),
      yours: await all(p, '#lab-compare .sb-value tbody td.strong'),
      market: await all(p, '#lab-compare .sb-value tbody td:nth-child(3)'),
      fair: await all(p, '#lab-compare .sb-value tbody td.sb-fair'),
      pos: await all(p, '#lab-compare .sb-value td.val-pos'),
      neg: await all(p, '#lab-compare .sb-value td.val-neg'),
      verdict: await colourOf(p, '#lab-compare .val-pos-text strong'),
      link: await colourOf(p, '#lab-compare a'),
      weight: await p.evaluate(() => getComputedStyle(document.querySelector(
        '#lab-compare .sb-value tbody td.strong')).fontWeight),
      align: await p.evaluate(() => getComputedStyle(document.querySelector(
        '#lab-compare .sb-value tbody td.strong')).textAlign),
    };
    r.details = await p.locator('#lab-compare details.sb-split').count();
    r.overflow = await overflow(p);
    if (SHOTS) { await unstick(p); await p.locator('#lab-compare').screenshot({ path: `${SHOTS}/b_adjusted_${w}.png` }); }
    // ---- State A: unchanged. Its exact Decide table markup (decide_view), measured under
    // the live stylesheet: its Yours column keeps the existing accent styling
    r.stateA = await p.evaluate(() => { const t = document.createElement('table');
      t.className = 'grid compact value-table decide-table adjusted';
      t.innerHTML = '<tbody><tr><td class="num strong">50.0%</td></tr></tbody>';
      document.querySelector('#lab-compare').appendChild(t);
      const c = getComputedStyle(t.querySelector('td')).color; t.remove(); return c; });
    await ctx.close();
    // ---- a preserved view: saved against an earlier starting point (session store)
    ctx = await b.newContext({ viewport: { width: 1280, height: 900 } });
    await ctx.addInitScript((s) => { if (!sessionStorage.getItem('lab-store-seeded')) {
      sessionStorage.setItem('lab-store', JSON.stringify(s));
      sessionStorage.setItem('lab-store-timestamp', String(Date.now()));
      sessionStorage.setItem('lab-store-seeded', '1'); } }, STORE);
    p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ' kept: ' + e.message));
    await p.goto(BASE + 'lab?fixture=' + FID + '&ctx=research');
    await p.waitForSelector('.lab-source.market', { timeout: 30000 });
    await p.setViewportSize({ width: w, height: 900 });
    await p.locator('.lab-tab.t-decide').click();
    await p.waitForSelector('#lab-compare .sb-preserved', { timeout: 30000 });
    r.kept = { text: await p.locator('#lab-compare').innerText(),
               note: await p.locator('#lab-compare .sb-preserved').innerText(),
               overflow: await overflow(p) };
    if (SHOTS) { await unstick(p); await p.locator('#lab-compare').screenshot({ path: `${SHOTS}/b_preserved_${w}.png` }); }
    await ctx.close();
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(__import__("shutil").which("node") is None, reason="node not available")
def test_browser_state_b_card_colours_and_preserved_view(data):  # noqa: F811
    """The computed colours of the State B card (not only its classes), the removed split,
    State A unchanged and a preserved view's disclosure, at 390, 768 and 1280 px."""
    import json
    import os
    import subprocess
    import threading

    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    from diski9.app import create_app

    from .test_app import _free_port

    _add_state_b_odds(data.engine)
    lc, _ = _detail(data, STATE_B)
    store, fid, _ = _saved_earlier(lc.r, _state(squad_home=0.20))
    port = _free_port()
    srv = make_server("127.0.0.1", port, create_app(data).server, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    shots = os.environ.get("DISKI9_SHOTS", "")
    head = (f"const BASE = 'http://127.0.0.1:{port}/'; const FID = {STATE_B}; "
            f"const AFID = {EPL_FIX}; const STORE = {json.dumps(store)}; "
            f"const SHOTS = {json.dumps(shots)}; const WIDTHS = [390, 768, 1280];\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + BROWSER], capture_output=True, text=True,
                             timeout=500)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        srv.shutdown()
    green, red = "rgb(86, 211, 100)", "rgb(212, 122, 117)"  # the existing semantic colours
    assert out["errors"] == []
    for w, r in out["widths"].items():
        c = r["colours"]
        assert c["text"] != c["accent"], w
        # Yours, Market and Fair odds: the ordinary foreground; weight and alignment kept
        assert c["yours"] and set(c["yours"]) == {c["text"]}, (w, c)
        assert set(c["market"]) == {c["text"]} and set(c["fair"]) == {c["text"]}, (w, c)
        assert int(c["weight"]) >= 600 and c["align"] == "right", (w, c)
        # green and red only for the signed difference and EV; the verdict is the same green
        assert c["pos"] and set(c["pos"]) == {green}, (w, c)
        assert c["neg"] and set(c["neg"]) == {red}, (w, c)
        assert c["verdict"] == green, (w, c)
        assert c["link"] == c["accent"], (w, c)  # links stay teal
        assert r["details"] == 0 and "How the difference splits" not in r["text"], w
        assert "may differ" in r["text"] and lab.PRESERVED_VIEW_NOTE not in r["text"], w
        assert "Good fit" not in r["text"] and "Good fit" not in r["kept"]["text"], w
        assert r["overflow"] <= 0 and r["kept"]["overflow"] <= 0, w
        # State A: unchanged (its Yours column keeps the existing accent styling)
        assert r["stateA"] == c["accent"], (w, r["stateA"])
        # the preserved view: disclosed, and compared with the market
        assert r["kept"]["note"] == lab.PRESERVED_VIEW_NOTE, (w, r["kept"])
        assert "Your EV" in r["kept"]["text"], w
