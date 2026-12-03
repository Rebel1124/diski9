"""Test 5 run 2 review: conversation content must not reach terminal logs (offline)."""

import io
import logging
import pickle

import pytest

from lucy_spike import agent, privacy_log

CONTENT = "I think Chelsea are going to walk this one"


@pytest.fixture
def captured():
    """A handler using LiveKit's own dev-mode console formatter (prints all extras)."""
    from livekit.agents.cli.log import ColoredFormatter

    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(ColoredFormatter("%(name)s %(message)s %(extra)s"))
    lg = logging.getLogger("livekit.agents")
    old = lg.level
    lg.addHandler(h)
    lg.setLevel(logging.DEBUG)
    yield buf
    lg.removeHandler(h)
    lg.setLevel(old)


def test_installed_on_agent_import():
    assert privacy_log.installed()


@pytest.mark.parametrize(
    "key",
    [
        "lk.pii.text",
        "lk.pii.user_transcript",
        "lk.pii.input",
        "lk.pii.arguments",
        "lk.pii.instructions",
        "gen_ai.input.messages",
    ],
)
def test_livekit_content_fields_are_scrubbed(captured, key):
    logging.getLogger("livekit.agents").debug(
        "conversation_item_added", extra={"role": "user", key: CONTENT}
    )
    out = captured.getvalue()
    assert "conversation_item_added" in out and "role" in out  # metadata kept
    assert CONTENT not in out and privacy_log.REDACTED in out


def test_records_forwarded_from_job_processes_are_scrubbed(captured):
    """LiveKit's LogQueueListener unpickles a child's record and calls callHandlers."""
    rec = logging.LogRecord(
        "livekit.agents", logging.DEBUG, __file__, 1, "eou prediction", (), None
    )
    rec.__dict__["lk.pii.input"] = CONTENT
    rec = pickle.loads(pickle.dumps(rec))
    logging.getLogger("livekit.agents").callHandlers(rec)
    assert CONTENT not in captured.getvalue()


def test_real_livekit_call_sites_emit_no_content(captured):
    """The modules that printed run 2's conversation, through their own loggers."""
    from livekit.agents import log as lk_log

    lk_log.logger.debug("sent text to tts", extra={"lk.pii.text": CONTENT, "remaining_audio": 1})
    lk_log.logger.debug("received user transcript", extra={"lk.pii.user_transcript": CONTENT})
    assert CONTENT not in captured.getvalue()
    assert "remaining_audio" in captured.getvalue()


def test_secrets_in_messages_are_scrubbed(captured):
    logging.getLogger("livekit.agents").warning(
        "request failed with key %s", "sk-proj-abcdefghijklmnop1234"
    )
    out = captured.getvalue()
    assert "sk-proj-abcdefghijklmnop1234" not in out and privacy_log.REDACTED in out


def test_operational_metadata_is_not_scrubbed():
    for k in ("function", "speech_id", "role", "language", "remaining_audio", "call_id"):
        assert not privacy_log.is_sensitive(k)


def test_default_log_level_is_info():
    assert privacy_log.DEFAULT_LEVEL == "INFO"
    lvl = agent.server.log_level
    assert getattr(lvl, "dev_default", lvl) == "INFO"


def test_install_is_idempotent():
    before = logging.Logger.callHandlers
    privacy_log.install()
    assert logging.Logger.callHandlers is before
