"""Optional voice SDK detection for tests (CP9.8; CI #246 correction).

Integrated CI installs no voice extras (Stage A §12), so SDK-dependent tests skip there and
run where the ``lucy-voice`` extra is installed. ``installed`` checks the package path from
the top down with ``importlib.util.find_spec``: an ABSENT package is ``False`` (skip),
never an exception, while an installed but BROKEN package still raises while its parent is
imported - it is never mistaken for an absent optional dependency (unlike
``pytest.importorskip``, which would skip on any ``ImportError``).
"""

from __future__ import annotations

import importlib.util

import pytest


def installed(dotted: str) -> bool:
    parts = dotted.split(".")
    for i in range(1, len(parts) + 1):
        if importlib.util.find_spec(".".join(parts[:i])) is None:
            return False
    return True


LUCY_VOICE = "livekit.plugins.deepgram"  # present only with the lucy-voice extra

needs_voice_sdk = pytest.mark.skipif(
    not installed(LUCY_VOICE), reason="the optional lucy-voice extra is not installed here"
)
