"""The mirrored constants must equal src/diski9/app/lab.py exactly (no import of lab.py,
which loads Dash and the API-Football package)."""

import ast

from conftest import REPO

from lucy_spike import framework

NAMES = (
    "ADJUST_MAX",
    "SLIDER_STEP",
    "CATEGORY_MAX",
    "CONTEXT_MAX",
    "SIDES",
    "CATEGORIES",
    "CATEGORY_GUIDANCE",
    "FACTORS_NOTE",
    "FACTORS_CAUTION",
    "CONTEXT_ADJUST_NOTE",
)


def lab_constants():
    tree = ast.parse((REPO / "src/diski9/app/lab.py").read_text())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id in NAMES:
                out[t.id] = ast.literal_eval(node.value)
    return out


def test_constants_match_lab():
    lab = lab_constants()
    assert set(lab) == set(NAMES)
    for n in NAMES:
        mine = getattr(framework, n)
        theirs = lab[n]
        if n == "CATEGORIES":
            mine = [(k, label, list(fs)) for k, label, fs in mine]
            theirs = [(k, label, list(fs)) for k, label, fs in theirs]
        assert mine == theirs, n
