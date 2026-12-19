"""CP9.8 Stage B: Talk sessions (entitlement, microphone-only grant), handoff renewal
(4.2) and privacy-safe logging (4.4). Offline: no LiveKit server, no provider."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import threading
import time
from dataclasses import replace

import pytest

from diski9.lucy import voice_config as vc
from diski9.lucy import voice_log
from diski9.lucy.web import (
    accept_renewal,
    renewed_metadata,
    signed_metadata,
    verify_metadata,
)

SECRET = "s" * 40
OWNER = "00000000-0000-0000-0000-0000000000c3"
OTHER = "00000000-0000-0000-0000-0000000000c4"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)


class P:
    def __init__(self, user=OWNER, features=("lucy.research", "lucy.voice")):
        self.user_id, self.features = user, frozenset(features)


def talk_meta(now=None):
    return signed_metadata(OWNER, "sid", "lucy", room="lucy-r1", mode="talk", now=now)


# ------------------------------------------------------------------ Talk availability
def test_talk_fails_closed_without_the_switch_the_entitlement_or_approved_prices(monkeypatch):
    from datetime import date

    from diski9.research_providers import voice_pricing as vp

    today = date(2026, 12, 16)
    monkeypatch.setattr(vp, "APPROVED", None)  # prices approved 16 Dec 2026: test without
    monkeypatch.delenv("LUCY_VOICE_ENABLED", raising=False)
    with pytest.raises(vc.VoiceUnavailable) as e:
        vc.require_talk(P(), today)
    assert e.value.reason == "voice_off"
    monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    with pytest.raises(vc.VoiceUnavailable) as e:
        vc.require_talk(P(features=("lucy.research",)), today)
    assert e.value.reason == "not_entitled"
    with pytest.raises(vc.VoiceUnavailable) as e:
        vc.require_talk(P(), today)  # no approved voice prices exist
    assert e.value.reason == "prices_not_approved"
    vc.require_talk(P(), today, table=vp.TEST_FIXTURE)  # only with an approved table
    monkeypatch.undo()
    monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    vc.require_talk(P(), today)  # P9-CP98-PRICES: the committed table is current


def test_the_accepted_provider_configuration_is_explicit_and_mip_opt_out_mandatory(monkeypatch):
    monkeypatch.delenv("LUCY_VOICE_ID", raising=False)
    with pytest.raises(vc.VoiceUnavailable):
        vc.VoiceConfig.from_env()  # no voice configured: fail closed
    monkeypatch.setenv("LUCY_VOICE_ID", "voice-id-from-env")
    cfg = vc.VoiceConfig.from_env()
    opts = cfg.deepgram_options()
    assert opts["model"] == "nova-3" and opts["mip_opt_out"] is True
    # CP9.8 WP-E: the prioritised list (bounded at Deepgram's 100), not the bare base
    from diski9.lucy.keyterms import keyterms_for

    assert opts["keyterm"] == keyterms_for(None) and len(opts["keyterm"]) <= 100
    assert cfg.record is False
    assert cfg.tts_model == "sonic-3.6" and cfg.turn_detector == "local-multilingual"
    with pytest.raises(vc.VoiceUnavailable):
        replace(cfg, mip_opt_out=False).deepgram_options()


def test_production_keyterms_equal_the_accepted_spike_list():
    import sys
    from pathlib import Path

    from diski9.lucy.keyterms import FOOTBALL_KEYTERMS

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spikes" / "lucy"))
    try:
        from lucy_spike import terms
    finally:
        sys.path.pop(0)
    assert list(FOOTBALL_KEYTERMS) == list(terms.FOOTBALL_KEYTERMS) and len(FOOTBALL_KEYTERMS) == 98


# ------------------------------------------------------------------ handoff and renewal
def test_the_handoff_binds_room_and_mode_and_each_issue_is_distinct():
    a, b = talk_meta(), talk_meta()
    pa, pb = verify_metadata(a), verify_metadata(b)
    assert pa["r"] == "lucy-r1" and pa["m"] == "talk" and pa["n"] != pb["n"]
    with pytest.raises(ValueError):
        signed_metadata(OWNER, "sid", "lucy", mode="shout")


def test_renewal_keeps_owner_session_room_and_mode_and_needs_a_valid_handoff():
    now = time.time()
    cur = talk_meta(now)
    fresh = renewed_metadata(cur, P(), now=now + 60)
    a, b = verify_metadata(cur), verify_metadata(fresh)
    assert {k: b[k] for k in "usarm"} == {k: a[k] for k in "usarm"} and b["exp"] > a["exp"]
    with pytest.raises(ValueError):
        renewed_metadata(cur, P(user=OTHER), now=now + 60)  # another account
    with pytest.raises(ValueError):
        renewed_metadata(cur, P(), now=now + 700)  # expired: never extended
    with pytest.raises(ValueError):
        renewed_metadata(cur[:-3] + "AAA", P(), now=now)  # forged


def test_renewal_rechecks_talk_and_a_revoked_entitlement_is_refused():
    def revoked(principal):
        raise vc.VoiceUnavailable("not_entitled")

    with pytest.raises(vc.VoiceUnavailable):
        renewed_metadata(talk_meta(), P(), talk_check=revoked)
    chat = signed_metadata(OWNER, "sid", "lucy")
    assert renewed_metadata(chat, P(), talk_check=revoked)  # Chat is not a Talk handoff


def test_the_worker_accepts_a_renewal_once_and_only_for_its_own_session():
    now = time.time()
    cur = verify_metadata(talk_meta(now))
    seen: set = set()
    fresh = renewed_metadata(talk_meta(now), P(), now=now + 30)
    assert accept_renewal(cur, fresh, seen=seen)["exp"] > cur["exp"]
    with pytest.raises(ValueError):
        accept_renewal(cur, fresh, seen=seen)  # replayed
    older = signed_metadata(OWNER, "sid", "lucy", room="lucy-r1", mode="talk", now=now - 30)
    with pytest.raises(ValueError):
        accept_renewal(cur, older, seen=seen)  # stale (not newer)
    for other in (signed_metadata(OWNER, "sid", "lucy", room="lucy-r2", mode="talk"),
                  signed_metadata(OWNER, "sid2", "lucy", room="lucy-r1", mode="talk"),
                  signed_metadata(OWNER, "sid", "lucy", room="lucy-r1", mode="chat"),
                  signed_metadata(OTHER, "sid", "lucy", room="lucy-r1", mode="talk")):  # fmt: skip
        with pytest.raises(ValueError):
            accept_renewal(cur, other, seen=seen)


def test_a_bridge_never_extends_an_expired_handoff(monkeypatch):
    from diski9.lucy.worker import TextBridge

    class H:
        def verify(self, m):
            return verify_metadata(m)

    old = signed_metadata(OWNER, "sid", "lucy", room="lucy-r1", mode="talk",
                          now=time.time() - 700)  # fmt: skip
    bridge = TextBridge(H(), old, lambda t, topic: None)
    fresh = signed_metadata(OWNER, "sid", "lucy", room="lucy-r1", mode="talk")
    assert bridge.renew(fresh) is False and bridge.metadata == old


# ------------------------------------------------------------------ the web endpoints
@pytest.fixture
def web(monkeypatch, tmp_path):
    from flask import Flask

    from diski9.lucy import web as W

    pytest.importorskip("livekit.api")
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.invalid")
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "x" * 40)
    state = {"p": P()}

    class Svc:
        demo = False
        assistant = type("A", (), {"key": "lucy"})()

        def open(self):
            # CP9.8 Stage D: a session has its lock, as production ``Session`` always does
            return type("S", (), {"session_id": "sid", "user_id": state["p"].user_id,
                                  "lock": threading.Lock()})()  # fmt: skip

        def _owner(self):
            return state["p"], None

    app = Flask("t")
    W.register(app, lambda: Svc())
    return app.test_client(), state


def approved_copy():
    """An approved table for the endpoint tests (the fixture itself is never accepted)."""
    from diski9.research_providers import voice_pricing as vp

    return replace(vp.TEST_FIXTURE, source="offline test approval")


def claims(token):
    body = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def test_chat_sessions_publish_no_tracks(web):
    client, _ = web
    r = client.post("/lucy/session", json={})
    assert r.status_code == 200 and r.json["mode"] == "chat"
    c = claims(r.json["token"])
    assert c["video"]["canPublish"] is False
    assert set(verify_metadata(r.json["metadata"])) == {"u", "s", "a", "exp"}  # CP9.6, unchanged


def test_talk_is_refused_on_the_server_until_every_condition_holds(web, monkeypatch):
    from diski9.research_providers import voice_pricing as vp

    client, state = web
    monkeypatch.setattr(vp, "APPROVED", None)  # prices approved 16 Dec 2026: test without
    monkeypatch.delenv("LUCY_VOICE_ENABLED", raising=False)
    assert client.post("/lucy/session", json={"mode": "talk"}).json["reason"] == "voice_off"
    monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    state["p"] = P(features=("lucy.research",))
    assert client.post("/lucy/session", json={"mode": "talk"}).json["reason"] == "not_entitled"
    state["p"] = P()
    r = client.post("/lucy/session", json={"mode": "talk"})
    assert r.status_code == 403 and r.json["reason"] == "prices_not_approved"
    monkeypatch.setattr(vp, "APPROVED", approved_copy())
    monkeypatch.setattr(vp, "MAX_AGE_DAYS", 10_000)
    r = client.post("/lucy/session", json={"mode": "talk"})
    assert r.status_code == 200 and r.json["mode"] == "talk"
    video = claims(r.json["token"])["video"]
    assert video["canPublish"] is True and video["canPublishSources"] == ["microphone"]
    assert video["room"] == verify_metadata(r.json["metadata"])["r"]  # bound to its room


def test_the_renew_endpoint_rechecks_the_owner_and_talk(web, monkeypatch):
    from diski9.research_providers import voice_pricing as vp

    client, state = web
    monkeypatch.setenv("LUCY_VOICE_ENABLED", "1")
    monkeypatch.setattr(vp, "APPROVED", approved_copy())
    monkeypatch.setattr(vp, "MAX_AGE_DAYS", 10_000)
    cur = client.post("/lucy/session", json={"mode": "talk"}).json["metadata"]
    r = client.post("/lucy/session/renew", json={"metadata": cur})
    assert (
        r.status_code == 200
        and verify_metadata(r.json["metadata"])["r"] == verify_metadata(cur)["r"]
    )
    state["p"] = P(features=("lucy.research",))  # voice entitlement revoked
    assert client.post("/lucy/session/renew", json={"metadata": cur}).status_code == 403
    state["p"] = P(user=OTHER)
    assert (
        client.post("/lucy/session/renew", json={"metadata": cur}).json["reason"] == "not_renewable"
    )
    state["p"] = P()
    assert client.post("/lucy/session/renew", json={"metadata": "junk"}).status_code == 403


# ------------------------------------------------------------------ privacy-safe logging
def test_livekit_content_fields_never_reach_a_log(caplog):
    root = logging.getLogger("cp98b-privacy")
    handler = logging.StreamHandler()
    import io

    buf = io.StringIO()
    handler.stream = buf

    class Everything(logging.Formatter):
        def format(self, record):
            return (
                record.getMessage()
                + " "
                + json.dumps({k: str(v) for k, v in vars(record).items()}, sort_keys=True)
            )

    handler.setFormatter(Everything())
    root.addHandler(handler)
    root.propagate = False
    voice_log.install(root)
    lk = logging.getLogger("livekit.agents.voice")
    lk.addHandler(handler)
    lk.propagate = False
    lk.warning("received user transcript", extra={"lk.pii.user_input": "my secret words",
                                                  "transcript": "my secret words"})  # fmt: skip
    lk.warning("agent said %s", "x", extra={"gen_ai.completion": "secret reply"})
    logging.getLogger("livekit").setLevel(logging.WARNING)
    out = buf.getvalue()
    assert "my secret words" not in out and "secret reply" not in out
    assert voice_log.REDACTED in out
    assert logging.getLogger("livekit").getEffectiveLevel() >= logging.WARNING


def test_a_spoken_turn_logs_no_speech_or_reply_text(caplog, monkeypatch):
    """Every log record of a whole spoken turn, at DEBUG, is free of the utterance and the
    reply (messages, arguments and extra fields)."""
    from tests.test_cp98b_voice_controller import Script, collect, controller, settle

    utter, reply = "my private question about Isak", "A confidential answer about Isak."
    caplog.set_level(logging.DEBUG)

    async def go():
        c, h, room, *_ = controller(Script(reply=reply, tools=("portfolio_snapshot",)))
        await c.set_mode("talk")
        await collect(c.respond(utter))
        await settle()
        await c.on_playback_finished(c.current, interrupted=True, spoken_chars=5)
        await settle()

    asyncio.run(go())
    for rec in caplog.records:
        blob = rec.getMessage() + json.dumps({k: str(v) for k, v in vars(rec).items()})
        assert "Isak" not in blob and "confidential" not in blob
