"""The one place Lucy reads LiveKit Agents internals (CP9.8 K1, owner review section 3.1).

The public ``speech_created`` event is the primary way to learn which speech handle a reply
belongs to (K2). This adapter offers only a defensive cross-check: the speech handle LiveKit
runs the current ``llm_node`` under, read from the SDK's private context variable. It is
version-guarded - on any SDK version other than the pinned one, or if the internal name is
missing, it answers "unsupported" and returns no handle, so callers fail safe (delivery
unknown, never "heard"). Upgrading LiveKit Agents requires re-running the real-SDK harness
tests (``tests/test_cp98k1_sdk_harness.py``), which check this adapter against the SDK.

K1 uses it for diagnostics only (the ``binding`` timeline event); it changes no behaviour.
"""

from __future__ import annotations

PINNED_SDK = "1.9.1"


def sdk_version() -> str | None:
    try:
        from livekit.agents import __version__
    except Exception:  # noqa: BLE001 - voice packages absent
        return None
    return str(__version__)


def supported() -> bool:
    return sdk_version() == PINNED_SDK


def context_speech_handle():
    """(handle, status): the speech handle the calling task runs under, by the pinned SDK's
    private context variable. ``status`` is "ok", "unsupported" (another SDK version) or
    "unavailable" (the internal name is missing or not set here). Never raises."""
    if not supported():
        return None, "unsupported"
    try:
        from livekit.agents.voice.agent_activity import _SpeechHandleContextVar
    except Exception:  # noqa: BLE001 - the internal name moved
        return None, "unavailable"
    try:
        handle = _SpeechHandleContextVar.get(None)
    except Exception:  # noqa: BLE001
        return None, "unavailable"
    return (handle, "ok") if handle is not None else (None, "unavailable")


__all__ = ["PINNED_SDK", "context_speech_handle", "sdk_version", "supported"]
