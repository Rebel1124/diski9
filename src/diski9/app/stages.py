"""The four analysis stages (owner, CP9.6-B/C: one framework across Diski 9).

Identify, Investigate, Evaluate and Decide, with the same names and one-line meanings
everywhere: the Match Lab tabs, the Training Ground, and (CP9.6-D/E) Lucy's interfaces.
Users move between stages freely; this is a framework, not a sequential wizard.
"""

from __future__ import annotations

IDENTIFY, INVESTIGATE, EVALUATE, DECIDE = "identify", "investigate", "evaluate", "decide"

# (key, name, meaning)
STAGES: tuple[tuple[str, str, str], ...] = (
    (IDENTIFY, "Identify", "Understand the matchup"),
    (INVESTIGATE, "Investigate", "Research the football"),
    (EVALUATE, "Evaluate", "Form your own view"),
    (DECIDE, "Decide", "Compare with the market"),
)
# a simple icon per stage (diski9.app.icons names)
ICONS = {IDENTIFY: "target", INVESTIGATE: "search", EVALUATE: "sliders", DECIDE: "scale"}
NAV_TITLE = "Analyse this match"
KEYS = tuple(k for k, _, _ in STAGES)
NAMES = {k: name for k, name, _ in STAGES}
DEFAULT = IDENTIFY


def valid(tab) -> str:
    """A known stage key, or the default (Identify)."""
    return tab if tab in KEYS else DEFAULT


__all__ = ["DECIDE", "DEFAULT", "EVALUATE", "ICONS", "IDENTIFY", "INVESTIGATE", "KEYS", "NAMES",
           "NAV_TITLE", "STAGES", "valid"]  # fmt: skip
