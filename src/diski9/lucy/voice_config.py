"""Talk availability and configuration (CP9.8 Stage B). Fails closed.

Talk (voice) is available only when **all** of these hold, checked on the server for every
session, renewal and paid voice reservation:

* ``LUCY_VOICE_ENABLED=1`` in the trusted runtime configuration (off by default);
* the signed-in principal holds ``lucy.voice`` (as well as ``lucy.research`` for Lucy);
* an approved, current voice price table exists (``voice_pricing.approved``; none today,
  so paid voice is refused until the owner approves verified prices - P9-CP98-D6).

Chat is never affected by any of this. The accepted CP9.1(b) provider configuration is
recorded here as data (P9-CP91B-CLOSE; owner decision D8 keeps the local turn detector);
the worker builds the plugins from it. No provider is contacted by this module.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date

VOICE_FEATURE = "lucy.voice"
RESEARCH_FEATURE = "lucy.research"


class VoiceUnavailable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# owner-facing wording (no codes); Chat always continues
MESSAGES = {
    "voice_off": "Talk isn't switched on. Chat still works.",
    "not_entitled": "Talk isn't available on this account.",
    "prices_not_approved": "Talk is waiting for approved voice prices, so it can't start yet. "
    "Chat still works.",
    "budget": "This month's AI allowance doesn't cover Talk right now. Chat may still work.",
    "session_limit": "That's the end of this Talk session's time limit. You can start "
    "another or carry on in Chat.",
    "idle": "Talk stopped after a quiet spell. Start it again whenever you like.",
    # CP9.8 WP-B: Talk paused with Stop for two minutes (the microphone is not kept open)
    "paused_idle": "Talk switched off after two minutes paused, so your microphone isn't "
    "left listening. Start Talk again whenever you like; the conversation is kept.",
    "not_renewed": "Talk paused because the session couldn't be renewed. Start it again to "
    "carry on.",
    "not_authorised": "Talk stopped because the session is no longer authorised.",
    "voice_busy": "Talk is already running elsewhere for this account and couldn't be moved "
    "here just now. Try again in a moment.",
    "superseded": "Talk moved to another window, so it stopped here. Chat still works.",
    "disconnected": "Talk stopped because this window lost its connection.",
    "unavailable": "Talk is unavailable just now. Chat still works.",
    # CP9.8 C2
    "turn_detector": "Talk stopped because Lucy can't reliably tell when you've finished "
    "speaking just now. Chat still works.",
    # CP9.8 WP-E verification: speech recognition could not be restored
    "recognition_failed": "Talk stopped because speech recognition stopped working, so "
    "Lucy can't hear you just now. Chat still works.",
    "session_failed": "Talk stopped because of a voice service problem. Chat still works.",
    "turn_detector_degraded": "Lucy is having trouble telling when you've finished "
    "speaking, so she'll wait a little longer before answering.",
}


def message(reason: str | None) -> str:
    return MESSAGES.get(reason or "", MESSAGES["unavailable"])


def voice_enabled() -> bool:
    return os.environ.get("LUCY_VOICE_ENABLED", "").strip() == "1"


def require_talk(principal, today: date, *, table=None) -> None:
    """Raise :class:`VoiceUnavailable` unless Talk may start for ``principal`` now."""
    from diski9.research_providers import voice_pricing

    if not voice_enabled():
        raise VoiceUnavailable("voice_off")
    features = getattr(principal, "features", None) or ()
    if VOICE_FEATURE not in features or RESEARCH_FEATURE not in features:
        raise VoiceUnavailable("not_entitled")
    try:
        voice_pricing.approved(today, table)
    except voice_pricing.VoicePricesNotApproved:
        raise VoiceUnavailable("prices_not_approved") from None


# Football-v2 keyterms (CP9.1(b) Test 4, accepted 55/58): the static base
# (``lucy.keyterms``). Dynamic prioritised keyterms are Stage D.
KEYTERM_LIMIT = 100


@dataclass(frozen=True)
class VoiceConfig:
    """The accepted provider configuration (P9-CP91B-CLOSE), as data."""

    stt_model: str = "nova-3"
    stt_language: str = "en"
    mip_opt_out: bool = True  # Deepgram model-improvement opt-out (asserted at build)
    tts_model: str = "sonic-3.6"
    tts_language: str = "en"
    voice_id: str = ""  # Anele - Bright Presenter, from LUCY_VOICE_ID (never hard-coded)
    turn_detector: str = "local-multilingual"  # D8: pinned local detector (deprecated)
    interruption_mode: str = "vad"  # accepted in CP9.1(b); tuned in Stage C
    min_interruption_s: float = 0.5
    min_endpointing_s: float = 0.5  # LiveKit defaults; tuned in Stage C
    max_endpointing_s: float = 3.0
    record: bool = False  # never record (no egress)
    keyterms: tuple = field(default_factory=tuple)

    @classmethod
    def from_env(cls) -> VoiceConfig:
        voice = os.environ.get("LUCY_VOICE_ID", "").strip()
        if not voice:
            raise VoiceUnavailable("unavailable")  # no voice configured: fail closed
        from .keyterms import keyterms_for

        # WP-E: the prioritised list with no match selected (the selected match's terms
        # are added when the page names it: ``voice_worker.KeytermUpdater``)
        return cls(voice_id=voice, keyterms=tuple(keyterms_for(None)))

    def deepgram_options(self) -> dict:
        """The recognition options passed to the plugin; ``mip_opt_out`` is mandatory."""
        if not self.mip_opt_out:
            raise VoiceUnavailable("unavailable")
        return {"model": self.stt_model, "language": self.stt_language, "smart_format": True,
                "mip_opt_out": True, "keyterm": list(self.keyterms[:KEYTERM_LIMIT])}  # fmt: skip


def football_keyterms() -> list[str]:
    """The accepted ``football-v2`` list (static base; dynamic lists are Stage D)."""
    from .keyterms import FOOTBALL_KEYTERMS

    return list(FOOTBALL_KEYTERMS)[:KEYTERM_LIMIT]


__all__ = ["KEYTERM_LIMIT", "MESSAGES", "RESEARCH_FEATURE", "VOICE_FEATURE", "VoiceConfig",
           "VoiceUnavailable", "football_keyterms", "message", "require_talk",
           "voice_enabled"]  # fmt: skip
