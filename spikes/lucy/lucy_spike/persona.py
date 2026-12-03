"""Lucy's conversation instructions (compatibility layer over lucy_spike.profiles).

The shared rules, Lucy's personality and the private owner profile live in
``profiles.py``; this module keeps the names the worker and tests already use.
"""

from __future__ import annotations

from . import profiles

NAME = profiles.LUCY.name
GREETING_INSTRUCTIONS = profiles.LUCY.greeting
# Lucy's instructions WITHOUT any owner details (the owner block is added at runtime)
PERSONA = profiles.instructions(profiles.LUCY, profiles.OwnerProfile())


def instructions(extra: str = "") -> str:
    """Active personality + the locally configured owner profile + shared rules."""
    return profiles.instructions(extra=extra)
