"""Keep conversation content out of local logs (Test 5 run 2 review).

LiveKit Agents logs conversational content at DEBUG level through ``extra`` fields
marked with a ``pii`` segment: ``lk.pii.text`` (every chat item and every text sent to
TTS), ``lk.pii.user_transcript``, ``lk.pii.input`` (turn-detector input),
``lk.pii.arguments`` (tool arguments) and others. In ``dev`` mode the console
formatter prints every extra field, so run 2's terminal showed the full conversation.

This module removes those fields from every log record before any handler sees it,
in this process and in LiveKit's job processes (records forwarded from a job process
are scrubbed again in the parent). It also lowers the default log level to INFO.
Both are on by default; ``LUCY_LOG_LEVEL=DEBUG`` restores LiveKit's debug detail, but
the content fields stay scrubbed. Nothing is written to disk by this module.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re

REDACTED = "[redacted]"
DEFAULT_LEVEL = os.environ.get("LUCY_LOG_LEVEL", "INFO").upper()

# GenAI semantic-convention attributes that carry content without a pii marker
_GENAI_CONTENT = {
    "gen_ai.input.messages",
    "gen_ai.output.messages",
    "gen_ai.system_instructions",
    "gen_ai.tool.call.arguments",
    "gen_ai.tool.call.result",
    "gen_ai.prompt",
    "gen_ai.completion",
}
# extra fields we never want printed even without a marker
_CONTENT_NAMES = {"transcript", "user_transcript", "text", "instructions", "chat_ctx", "input"}
_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]{8,})")


def is_sensitive(key: str) -> bool:
    if not isinstance(key, str):
        return False
    parts = key.split(".")
    return (
        "pii" in parts
        or key in _GENAI_CONTENT
        or key.startswith("gen_ai.prompt.")
        or (len(parts) > 1 and parts[-1] in _CONTENT_NAMES)
    )


def scrub(record: logging.LogRecord) -> logging.LogRecord:
    for key in list(record.__dict__):
        if is_sensitive(key):
            record.__dict__[key] = REDACTED
    # an API key or bearer token must never reach a log line, whatever its source
    if isinstance(record.msg, str) and _SECRET_RE.search(record.msg):
        record.msg = _SECRET_RE.sub(REDACTED, record.msg)
    if record.args:
        try:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    _SECRET_RE.sub(REDACTED, a) if isinstance(a, str) else a for a in record.args
                )
        except Exception:  # never break logging
            pass
    return record


_original_call_handlers = logging.Logger.callHandlers


def _call_handlers(self: logging.Logger, record: logging.LogRecord) -> None:
    _original_call_handlers(self, scrub(record))


def install() -> None:
    """Idempotent. Every record passes through Logger.callHandlers (local records and
    records LiveKit forwards from job processes), so scrubbing there covers all
    handlers, including ones LiveKit's CLI adds later."""
    if getattr(logging.Logger.callHandlers, "_lucy_scrub", False):
        return
    _call_handlers._lucy_scrub = True  # type: ignore[attr-defined]
    logging.Logger.callHandlers = _call_handlers  # type: ignore[method-assign]


def installed() -> bool:
    return bool(getattr(logging.Logger.callHandlers, "_lucy_scrub", False))


# LiveKit log messages worth keeping as content-free metrics notices (message prefix ->
# fixed code). Only the code is written; never the message, its arguments or extras.
NOTICE_CODES = {
    "adaptive interruption disabled due to unrecoverable error": "interruption_vad_fallback",
    "TranscriptSynchronizer audio output was detached": "transcript_sync_paused_audio_off",
    "metrics_collected is deprecated": "deprecated_metrics_collected",
    "adaptive interruption is disabled by default in production": "adaptive_off_production",
    "failed to create AdaptiveInterruptionDetector": "adaptive_unavailable",
    # evidence that a hosted LiveKit detector was in use (must never appear with the
    # approved local configuration), and late transcripts (Run 3 latency investigation)
    "adaptive interruption detector initialized": "adaptive_detector_created",
    "turn detection transport latency is too high": "cloud_turn_detector_in_use",
    "transcript arrives after turn has been committed": "transcript_after_turn_commit",
}


class NoticeHandler(logging.Handler):
    def __init__(self, metrics) -> None:
        super().__init__(level=logging.INFO)
        self.metrics = metrics

    def emit(self, record: logging.LogRecord) -> None:
        msg = record.msg if isinstance(record.msg, str) else ""
        for prefix, code in NOTICE_CODES.items():
            if msg.startswith(prefix):
                with contextlib.suppress(Exception):  # never break logging
                    self.metrics.write("lk_notice", label=code)
                return


_notice_handler: NoticeHandler | None = None


def attach_notices(metrics) -> NoticeHandler:
    """Write a fixed code to the timing log when LiveKit logs one of NOTICE_CODES.
    Re-attaching (a new session in the same process) points it at the new log."""
    global _notice_handler
    lk = logging.getLogger("livekit.agents")
    if _notice_handler is None:
        _notice_handler = NoticeHandler(metrics)
        lk.addHandler(_notice_handler)
    _notice_handler.metrics = metrics
    return _notice_handler
