"""Reuse of the production goal model; odds arithmetic parity with production source."""

import ast
import math
import subprocess
import sys
from decimal import Decimal

import pytest
from conftest import REPO, SPIKE

from lucy_spike import markets as m


def test_goal_model_is_the_production_function():
    from diski9.screener import goal_model

    assert m._gm_markets is goal_model.markets
    p = m.probabilities(1.52, 1.08)
    assert abs(p["home"] + p["draw"] + p["away"] - 1) < 1e-12


def test_api_football_package_never_loaded():
    code = (
        f"import sys; sys.path.insert(0, {str(SPIKE)!r}); import lucy_spike.markets, lucy_spike.core, "
        "lucy_spike.research; bad=[m for m in sys.modules if m.startswith('diski9') and m not in "
        "('diski9','diski9.screener','diski9.screener.goal_model')]; print(bad)"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def _production_functions():
    ns = {"math": math, "Decimal": Decimal, "InvalidOperation": ArithmeticError}
    for path, names in (
        ("src/diski9/odds/value.py", {"edge_pp", "expected_value"}),
        ("src/diski9/odds/implied.py", {"normalise"}),
    ):
        tree = ast.parse((REPO / path).read_text())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                node.returns = None
                for a in node.args.args:
                    a.annotation = None
                exec(compile(ast.Module([node], []), path, "exec"), ns)
    return ns


@pytest.mark.parametrize("p,mp,odds", [(0.538, 0.467, 2.05), (0.31, 0.29, 3.6), (0.5, 0.52, 1.9)])
def test_edge_and_ev_parity(p, mp, odds):
    prod = _production_functions()
    assert m.edge_pp(p, mp) == pytest.approx(prod["edge_pp"](p, mp))
    assert m.expected_value(p, odds) == pytest.approx(prod["expected_value"](p, odds))
    assert m.expected_value(p, 1.0) is None and prod["expected_value"](p, 1.0) is None


def test_normalise_parity():
    prod = _production_functions()
    prices = {"home": 2.05, "draw": 3.4, "away": 3.9}
    mine = m.normalise(prices)
    theirs = prod["normalise"](prices, set(prices))
    for k in prices:
        assert mine[k] == pytest.approx(float(theirs[k]), abs=1e-12)
    assert m.normalise({"home": 2.0, "draw": None, "away": 3.0}) is None


def test_worked_example_from_design_record():
    # market fair 46.7%, odds 2.05, view 53.8% -> +7.1 pp, EV +10.29%
    assert round(m.edge_pp(0.538, 0.467), 1) == 7.1
    assert round(m.expected_value(0.538, 2.05) * 100, 2) == 10.29


def test_preview_and_compare():
    pv = m.preview({"home": 1.52, "away": 1.08}, {"home": 1.37, "away": 1.08})
    assert pv["revised"]["home"] < pv["start"]["home"]
    assert pv["fair_odds"]["home"] == round(1 / m.probabilities(1.37, 1.08)["home"], 2)
    rows = m.compare("1X2", m.probabilities(1.52, 1.08), {"home": 2.05, "draw": 3.4, "away": 3.9})
    assert [r["outcome"] for r in rows] == ["home", "draw", "away"]
    assert abs(sum(r["market_probability"] for r in rows) - 1) < 1e-3
