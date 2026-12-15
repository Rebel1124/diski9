"""Privacy-safe logging for Talk (CP9.8 Stage B, owner decision D5; Stage B 4.4).

Recognised speech, interim transcripts and reply text must never reach a diagnostic log.
LiveKit Agents attaches conversation content to log records as ``extra`` fields named
``lk.pii.*`` (for example ``lk.pii.user_input``) and, with OpenTelemetry content capture,
as GenAI attributes. The spike redacted them by monkey-patching ``Logger.callHandlers``;
production uses a standard :class:`logging.Filter` instead, attached to every handler of
the root logger and to the LiveKit loggers, so it applies to records from any library.

The filter:

* replaces the value of any record attribute whose name has a ``pii`` segment, or is a
  known content attribute (``transcript``, ``text``, ``user_input``, ``content``, GenAI
  prompt/completion attributes), with ``[redacted]``;
* drops the message arguments of LiveKit records below WARNING (their format arguments
  can carry content) and keeps only the static message;
* sets the LiveKit loggers to WARNING (content-bearing debug output is never produced).

It never adds content and never raises.
"""

from __future__ import annotations

import logging
import re

REDACTED = "[redacted]"
_CONTENT_KEYS = {
    "transcript", "text", "user_input", "content", "message_text", "utterance",
    "gen_ai.prompt", "gen_ai.completion", "gen_ai.input.messages", "gen_ai.output.messages",
}  # fmt: skip
_PII = re.compile(r"(^|[._])pii([._]|$)")
_STANDARD = set(vars(logging.LogRecord("n", 0, "p", 0, "m", None, None))) | {"message",
                                                                             "asctime"}  # fmt: skip
LIVEKIT_LOGGERS = ("livekit", "livekit.agents", "livekit.plugins", "livekit.rtc")


class SpeechRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            for key in list(vars(record)):
                if key in _STANDARD:
                    continue
                if _PII.search(key) or key.lower() in _CONTENT_KEYS:
                    setattr(record, key, REDACTED)
            if record.name.startswith("livekit") and record.levelno < logging.WARNING:
                record.args = None
        except Exception:  # noqa: BLE001 - a filter never breaks logging
            pass
        return True


_FILTER = SpeechRedactingFilter()


def install(root: logging.Logger | None = None) -> SpeechRedactingFilter:
    """Attach the filter to the root logger's handlers and the LiveKit loggers (idempotent)
    and raise the LiveKit loggers to WARNING. Called by the worker before Talk starts."""
    root = root or logging.getLogger()
    for h in root.handlers:
        if _FILTER not in h.filters:
            h.addFilter(_FILTER)
    for name in LIVEKIT_LOGGERS:
        lg = logging.getLogger(name)
        if _FILTER not in lg.filters:
            lg.addFilter(_FILTER)
        if lg.level == logging.NOTSET or lg.level < logging.WARNING:
            lg.setLevel(logging.WARNING)
    return _FILTER


__all__ = ["LIVEKIT_LOGGERS", "REDACTED", "SpeechRedactingFilter", "install"]
