"""Signed estimated-goals adjustments in words (CP9.6 enhancement I).

One helper for every place that writes an adjustment such as "+0.10 xG": the research
panel, Lucy's reassessment drafts and the owner's scenario. The value is rounded to two
decimal places first and the sign chosen after, so a value that rounds to zero reads
"0.00 xG" (never "±0.00" or "−0.00"). Display text only: values, validation and stored
records are unchanged. Standard library only, so the app and the Lucy package can both
import it without new import cycles.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MINUS = "−"
_CENT = Decimal("0.01")


def signed_xg(value) -> str:
    """``value`` (Decimal, float, int or numeric text) as "+0.10 xG", "−0.05 xG" or
    "0.00 xG". Rounded half away from zero to the cent from its decimal text, so a float
    and the same Decimal read identically."""
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value).replace(MINUS, "-"))
        r = d.quantize(_CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return f"{value} xG"
    if r == 0:
        return "0.00 xG"
    return f"{'+' if r > 0 else MINUS}{abs(r):.2f} xG"


__all__ = ["MINUS", "signed_xg"]
