"""CP9.6 Stage 1: the authenticated session boundary with realistic identity types.

The second live attempt failed because a signed-in account's id is a ``UUID`` object,
while every earlier test used the demonstration owner's id as text and never ran the
LiveKit branch of ``POST /lucy/session``. These tests drive the real endpoint with a
``UUID`` principal on the LiveKit transport, hand the signed metadata to the real worker
handler and bridge, and check refusals, failures and that nothing is reserved when the
session cannot be prepared. Offline throughout: no LiveKit server, no provider call.

The LiveKit token is minted by the real ``livekit-api`` package when it is importable
(the owner's Mac, or a ``--extra lucy-live`` environment) and decoded and verified
locally; where the optional package is absent the endpoint test records the identity the
token step receives instead, and the real-package test is skipped.
"""

from __future__ import annotations

import asyncio
import base64
import dataclasses
import json
import logging
from uuid import UUID

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy import web
from diski9.lucy.demo import DEMO_OWNER_ID, build_demo_service, demo_owner, ticking
from diski9.lucy.model import ModelStep, ScriptedModel
from diski9.lucy.research import ResearchDesk
from diski9.lucy.sessions import SessionStore
from diski9.lucy.worker import TextBridge, TextHandler
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D

SECRET = "s" * 40
LK_KEY, LK_SECRET = "devkey", "x" * 40
OWNER = UUID(DEMO_OWNER_ID)  # the type the signed-in session really carries
OWNER_TEXT = str(OWNER)


def _real_livekit() -> bool:
    try:
        from livekit import api  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_s1") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


@pytest.fixture
def live_env(monkeypatch):
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.invalid")
    monkeypatch.setenv("LIVEKIT_API_KEY", LK_KEY)
    monkeypatch.setenv("LIVEKIT_API_SECRET", LK_SECRET)


def uuid_owner():
    """The production principal shape: ``user_id`` is a ``UUID``, not text."""
    p = dataclasses.replace(demo_owner(D.NOW), user_id=OWNER)
    assert isinstance(p.user_id, UUID)
    return p


def live_service(store, principal=uuid_owner):
    """The demonstration wiring with ``demo`` off, so the endpoint takes the LiveKit
    branch exactly as the production service does."""
    return dataclasses.replace(build_demo_service(store, lambda: D.NOW, principal=principal),
                               demo=False)  # fmt: skip


def client(store, svc):
    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    data = ScreenerData(make_engine(f"sqlite:///{store.path}"), ttl_seconds=0,
                        clock=lambda: D.NOW)  # fmt: skip
    return create_app(data, lucy=svc).server.test_client()


def ledger(svc):
    repo = svc.runtime.repo_for(TrustedOwner(OWNER_TEXT, established_by="server_session"))
    return list(repo.ledger)


@pytest.fixture
def token_step(monkeypatch):
    """Without the optional package: record what the token step receives (the identity
    must already be canonical text) and return a placeholder. With it: the real call."""
    seen = []
    if _real_livekit():
        real = web.livekit_token

        def spy(user_id, metadata):
            seen.append((user_id, metadata))
            return real(user_id, metadata)

        monkeypatch.setattr(web, "livekit_token", spy)
    else:

        def fake(user_id, metadata):
            seen.append((user_id, metadata))
            return "lk-token-placeholder"

        monkeypatch.setattr(web, "livekit_token", fake)
    return seen


def scripted_handler(store, *texts):
    clock = ticking(lambda: D.NOW)
    from diski9.lucy.demo import demo_runtime

    rt = demo_runtime(store, clock)
    steps = [ModelStep(text=t, usage={"openai_input": 900, "openai_output": 60}) for t in texts]
    return TextHandler(rt, ScriptedModel(steps), store, sessions=SessionStore(clock),
                       desk=ResearchDesk(rt))  # fmt: skip


# ------------------------------------------------------------------ the session endpoint
def test_uuid_principal_opens_a_live_session_and_the_worker_accepts_it(store, live_env, token_step):
    svc = live_service(store)
    resp = client(store, svc).post("/lucy/session")
    assert resp.status_code == 200, resp.get_data(as_text=True)
    body = resp.get_json()
    assert body["status"] == "ok" and body["transport"] == "livekit" and body["token"]
    # the token step got the canonical text id, never the UUID object
    [(ident, metadata)] = token_step
    assert ident == OWNER_TEXT and isinstance(ident, str)
    meta = web.verify_metadata(body["metadata"])
    assert meta["u"] == OWNER_TEXT  # correct account
    assert meta["s"] == body["session_id"]  # bound to this session
    assert meta["a"] == "lucy" == body["assistant"]  # correct assistant
    assert metadata == body["metadata"]
    # the worker verifies it and answers for that owner (scripted model, no provider)
    h = scripted_handler(store, "Hello from the worker.")
    res = h.on_text(body["metadata"], "How are City shaping up?", fixture_id=D.MAIN)
    assert res.status == "completed" and res.reply == "Hello from the worker."
    assert [x.user_id for x in h.sessions._sessions.values()] == [OWNER_TEXT]


def test_suggested_question_and_typed_message_reach_the_worker_through_the_bridge(
    store, live_env, token_step
):
    body = client(store, live_service(store)).post("/lucy/session").get_json()
    h = scripted_handler(store, "Typed reply.", "Chip reply.")
    sent = []

    async def send(text, topic):
        sent.append(json.loads(text))

    bridge = TextBridge(h, body["metadata"], send)
    typed = json.dumps({"text": "Who is favourite?", "fixture_id": D.MAIN})
    chip = json.dumps({"text": "What did your research find?", "fixture_id": D.MAIN})
    asyncio.run(bridge.on_message(OWNER_TEXT, typed))
    asyncio.run(bridge.on_message(OWNER_TEXT, chip))
    asyncio.run(bridge.on_message("someone-else", typed))  # only the named participant
    assert [m["status"] for m in sent] == ["completed", "completed", "refused"]
    assert [m.get("text") for m in sent[:2]] == ["Typed reply.", "Chip reply."]
    assert len(h.model.calls) == 2  # the impostor's message never reached the model


@pytest.mark.parametrize(
    "principal, code",
    [
        (lambda: __import__("diski9.backend.auth.permissions", fromlist=["x"]).GUEST, 401),
        (lambda: dataclasses.replace(uuid_owner(), features=frozenset()), 403),
    ],
)
def test_guests_and_non_entitled_accounts_are_refused_on_the_live_transport(
    store, live_env, token_step, principal, code
):
    svc = live_service(store, principal=principal)
    resp = client(store, svc).post("/lucy/session")
    assert resp.status_code == code and resp.is_json
    assert "metadata" not in resp.get_json() and "token" not in resp.get_json()
    assert token_step == []  # nothing was minted


def test_a_failed_preparation_answers_json_logs_safely_and_reserves_nothing(
    store, live_env, monkeypatch, caplog
):
    svc = live_service(store)

    def broken(user_id, metadata):
        raise RuntimeError("token service exploded")

    monkeypatch.setattr(web, "livekit_token", broken)
    with caplog.at_level(logging.ERROR, logger="diski9.lucy.web"):
        resp = client(store, svc).post("/lucy/session")
    assert resp.status_code == 500 and resp.is_json  # never an HTML error page
    body = resp.get_json()
    assert body == {"status": "failed", "stage": "session", "message": web.FAILED_TO_PREPARE}
    assert "could not be prepared" in caplog.text
    assert SECRET not in caplog.text and LK_SECRET not in caplog.text
    assert ledger(svc) == []  # no reservation, no paid dispatch

    def open_fails():
        raise RuntimeError("store down")

    c = client(store, svc)
    c.get("/_dash-layout")  # Dash sets up on the first request (it renders the dock)
    monkeypatch.setattr(svc, "open", open_fails)
    resp = c.post("/lucy/session")
    assert resp.status_code == 500 and resp.get_json()["status"] == "failed"


# ------------------------------------------------------------------ the signed handoff
def test_signed_metadata_rejects_tampering_expiry_and_non_canonical_identities(monkeypatch):
    s = SECRET.encode()
    tok = web.signed_metadata(OWNER, "sid", "lucy", now=1000, secret=s)
    assert web.verify_metadata(tok, now=1100, secret=s)["u"] == OWNER_TEXT
    assert web.signed_metadata(OWNER_TEXT, "sid", "lucy", now=1000, secret=s) == tok
    for bad, now in ((tok[:-2] + "AA", 1100), (tok, 1000 + web.SESSION_TTL_S + 1),
                     ("garbage", 1100), (tok, 1100)):  # fmt: skip
        key = s if bad is not tok or now != 1100 else b"t" * 40  # last: wrong secret
        with pytest.raises(ValueError):
            web.verify_metadata(bad, now=now, secret=key)
    with pytest.raises(ValueError):  # not an account id: refused, no fallback
        web.signed_metadata("not-a-uuid", "sid", "lucy", secret=s)
    with pytest.raises(TypeError):
        web.signed_metadata(OWNER, UUID(int=1), "lucy", secret=s)

    def forge(payload):
        b = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=")
        import hashlib
        import hmac

        sig = hmac.new(s, b, hashlib.sha256).digest()
        return b.decode() + "." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()

    for payload in (
        {"u": OWNER_TEXT.upper(), "s": "sid", "a": "lucy", "exp": 2000},  # non-canonical
        {"u": OWNER_TEXT, "s": "sid", "a": "lucy", "exp": "2000"},  # wrong type
        {"u": OWNER_TEXT, "s": 7, "a": "lucy", "exp": 2000},
        ["not", "an", "object"],
    ):
        with pytest.raises(ValueError):
            web.verify_metadata(forge(payload), now=1100, secret=s)


def test_owner_identity_is_strict():
    assert web.owner_identity(OWNER) == OWNER_TEXT == web.owner_identity(OWNER_TEXT.upper())
    for bad in (None, 7, "", "00000000"):
        with pytest.raises((ValueError, TypeError)):
            web.owner_identity(bad)


# ------------------------------------------------------------------ the real package
@pytest.mark.skipif(not _real_livekit(), reason="livekit-api is not installed here")
def test_real_livekit_token_carries_the_canonical_identity_and_signed_dispatch(live_env):
    from livekit import api

    from diski9.lucy.worker import AGENT_NAME

    metadata = web.signed_metadata(OWNER, "sid", "lucy")
    tok = web.livekit_token(OWNER, metadata)  # the UUID object, as the session holds it
    claims = api.TokenVerifier(LK_KEY, LK_SECRET).verify(tok)
    assert claims.identity == OWNER_TEXT and claims.metadata == metadata
    assert claims.video.room_join is True and claims.video.can_publish is False
    assert claims.video.can_publish_data is True
    [dispatch] = claims.room_config.agents
    assert dispatch.agent_name == AGENT_NAME and dispatch.metadata == metadata
    # the worker's binding: the participant identity is exactly the signed owner
    assert web.verify_metadata(dispatch.metadata)["u"] == claims.identity
