"""Helpers for the four-stage Match Lab layout (CP9.6-B/C) used across the test suite.

``render_detail`` children: [header, sticky summary + tabs, stage panels, bookmaker
reference]. The ``adjust`` callback's outputs, in order: store, home box, away box,
category boxes, Your View (lab-output), Decide (lab-compare), match-context home and away
boxes, summary.
"""

from __future__ import annotations

HEADER, STICKY, PANELS, REFERENCE = 0, 1, 2, 3
OUT_STORE, OUT_HOME, OUT_AWAY, OUT_CATS, OUT_VIEW, OUT_COMPARE = 0, 1, 2, 3, 4, 5
OUT_CTX_HOME, OUT_CTX_AWAY, OUT_SUMMARY = 6, 7, 8
ADJUST_INPUTS = 7  # home box, away box, reset, category boxes, ctx home, ctx away, gate


def panel(detail, key: str):
    """The stage panel (identify, investigate, evaluate or decide) of a rendered detail."""
    return next(p for p in detail.children[PANELS].children if p.id == f"lab-p-{key}")


def reference(detail):
    """The bookmaker market reference card (shown with Decide)."""
    return detail.children[REFERENCE]


def outputs_list():
    """The adjust callback's pattern-matching output lists, as Dash passes them."""
    from diski9.app.lab import CATEGORY_KEYS

    cats = [{"id": {"type": "cat-adj", "cat": k, "side": s}} for k in CATEGORY_KEYS
            for s in ("home", "away")]  # fmt: skip
    return [None] * 3 + [cats] + [None] * 5


def adjust_args():
    """Placeholder input values for a direct call of the adjust callback."""
    return (None, None, 0, [], None, None, [])


def cat_index(cat: str, side: str) -> int:
    from diski9.app.lab import CATEGORY_KEYS

    keys = [(k, s) for k in CATEGORY_KEYS for s in ("home", "away")]
    return keys.index((cat, side))
