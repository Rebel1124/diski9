"""The Lucy session endpoint (CP9.6-D; design record: ``POST /lucy/session``).

``POST /lucy/session`` opens (or returns) the signed-in owner's session. It is refused for
guests and for accounts without ``lucy.research`` (401 / 403), whatever the interface
shows. Unsafe-method protection (the Origin/Referer check on every POST) comes from the
application's auth layer.

Transports:

* ``local`` - turns run in-process with an offline model (the CP9.6-D demonstration and
  tests; see ``service``);
* ``livekit`` - the production text runtime (CP9.6-F): the response carries HMAC-signed
  session metadata that the Lucy worker verifies (``signed_metadata``). The LiveKit room
  token is minted only when the optional LiveKit packages are installed; otherwise the
  endpoint answers 503 "Lucy is unavailable" and the rest of Diski 9 is unaffected.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from datetime import timedelta
from pathlib import Path

SESSION_TTL_S = 600  # join window for a transport session (design record: about 10 min)

log = logging.getLogger(__name__)


def owner_identity(user_id) -> str:
    """The canonical text form of an account id at the transport boundary (signed
    handoff, LiveKit participant identity): the same strict conversion as
    ``TrustedOwner`` (a ``UUID`` from the signed-in session, or its text). Anything that
    is not a valid account id raises ``ValueError``; there is no general fallback."""
    from ..research_service.settings import TrustedOwner

    return TrustedOwner(user_id, established_by="server_session").user_id


class LucyUnavailable(Exception):
    pass


FAILED_TO_PREPARE = (
    "Lucy couldn't start the conversation. Nothing was sent and nothing was charged."
)


def _secret() -> bytes:
    key = os.environ.get("LUCY_SESSION_SECRET", "")
    if len(key) < 32:
        raise LucyUnavailable("no session secret configured")
    return key.encode()


READY_HEADER = "X-Lucy-Readiness"


def readiness_token(secret: bytes | None = None) -> str:
    """The launcher's proof for ``GET /lucy/ready`` (CP9.6-F startup readiness): an HMAC of
    a fixed label with the session secret, so only the process that set the secret can
    ask, and the answer reveals nothing to anyone else."""
    return hmac.new(secret or _secret(), b"lucy-readiness/1", hashlib.sha256).hexdigest()


def lucy_ready(svc) -> bool:
    """True when the running web process holds the production Lucy service: built (the
    research runtime enabled with its key, the authoritative owner-only authoriser, the
    ceiling and configuration checks passed) and on the LiveKit transport. No provider
    call and nothing written; ``False`` for the offline demonstration."""
    rt = getattr(svc, "runtime", None)
    return (
        svc is not None
        and not getattr(svc, "demo", False)
        and transport() == "livekit"
        and bool(getattr(rt, "enabled", False))
        and bool(getattr(rt, "production", False))
    )


MODES = ("chat", "talk")


def signed_metadata(
    user_id: str,
    session_id: str,
    assistant: str,
    *,
    now: float | None = None,
    secret: bytes | None = None,
    room: str | None = None,
    mode: str | None = None,
) -> str:
    """Compact signed metadata ``payload.signature`` (HMAC-SHA256) for the worker.

    CP9.8 Stage B: a Talk handoff (``mode``) also binds its LiveKit ``room`` and carries a
    random nonce ``n``, so every issued Talk handoff (including each renewal) is distinct
    and can be accepted at most once. Without ``mode`` the handoff is exactly the CP9.6
    Chat handoff (deterministic, unchanged)."""
    now = time.time() if now is None else now
    if not isinstance(session_id, str) or not isinstance(assistant, str):
        raise TypeError("session and assistant must be text")
    payload = {"u": owner_identity(user_id), "s": session_id, "a": assistant,
               "exp": int(now) + SESSION_TTL_S}  # fmt: skip
    if mode is not None:
        if mode not in MODES:
            raise ValueError("unknown mode")
        payload["m"] = mode
        payload["n"] = base64.urlsafe_b64encode(os.urandom(9)).decode()
        if room is not None:
            payload["r"] = str(room)
    body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).rstrip(b"=")
    sig = hmac.new(secret or _secret(), body, hashlib.sha256).digest()
    return body.decode() + "." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()


def verify_metadata(token: str, *, now: float | None = None, secret: bytes | None = None) -> dict:
    """The payload of valid, unexpired metadata; ``ValueError`` otherwise."""
    try:
        body, sig = token.split(".", 1)
    except (AttributeError, ValueError):
        raise ValueError("malformed") from None
    want = hmac.new(secret or _secret(), body.encode(), hashlib.sha256).digest()
    pad = "=" * (-len(sig) % 4)
    if not hmac.compare_digest(want, base64.urlsafe_b64decode(sig + pad)):
        raise ValueError("bad signature")
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    exp = payload.get("exp") if isinstance(payload, dict) else None
    if not isinstance(exp, int) or isinstance(exp, bool):
        raise ValueError("malformed")
    if not all(isinstance(payload.get(k), str) for k in ("u", "s", "a")):
        raise ValueError("malformed")
    if payload["u"] != owner_identity(payload["u"]):
        raise ValueError("malformed")  # only the canonical account id is ever signed
    if (time.time() if now is None else now) > exp:
        raise ValueError("expired")
    if payload.get("m") not in (None, *MODES):
        raise ValueError("malformed")
    return payload


def renewed_metadata(current: str, principal, *, now: float | None = None,
                     secret: bytes | None = None, talk_check=None) -> str:  # fmt: skip
    """CP9.8 Stage B (4.2): a fresh handoff for the SAME owner, assistant, session, room
    and mode, issued only while ``current`` is still valid (an expired or forged handoff is
    never extended) and only to the signed-in ``principal`` it names. ``talk_check`` (the
    Talk availability check, run on every renewal of a Talk handoff) raises when Talk is
    no longer allowed - entitlement revoked, voice switched off, prices withdrawn.
    ``ValueError`` for anything else that does not match."""
    old = verify_metadata(current, now=now, secret=secret)  # signature and expiry
    if owner_identity(principal.user_id) != old["u"]:
        raise ValueError("not the handoff's owner")
    if old.get("m") == "talk" and talk_check is not None:
        talk_check(principal)
    return signed_metadata(old["u"], old["s"], old["a"], now=now, secret=secret,
                           room=old.get("r"), mode=old.get("m"))  # fmt: skip


def accept_renewal(current: dict, offered: str, *, seen: set, now: float | None = None,
                   secret: bytes | None = None) -> dict:  # fmt: skip
    """The worker's side of a renewal: ``offered`` must be a valid handoff naming exactly
    the current owner, assistant, session, room and mode, expiring later than the current
    one, and never seen before (``seen`` holds accepted nonces). Returns its payload;
    ``ValueError`` otherwise (replayed, stale, mismatched or forged)."""
    new = verify_metadata(offered, now=now, secret=secret)
    for k in ("u", "a", "s", "r", "m"):
        if new.get(k) != current.get(k):
            raise ValueError("renewal does not match this session")
    if not isinstance(new.get("n"), str) or new["n"] in seen:
        raise ValueError("renewal already used")
    if new["exp"] <= current["exp"]:
        raise ValueError("renewal is not newer")
    seen.add(new["n"])
    return new


def register(server, get_service) -> None:
    """Add ``/lucy/session`` to the Flask server. ``get_service()`` returns the configured
    :class:`~diski9.lucy.service.LucyService` or ``None`` (Lucy not configured)."""
    from flask import jsonify

    from .service import LucyRefused

    def _talk_check(svc):
        from datetime import UTC, datetime

        from .voice_config import require_talk

        def check(principal):
            require_talk(principal, datetime.now(UTC).date())

        return check

    @server.post("/lucy/session")
    def lucy_session():
        from flask import request

        from .voice_config import VoiceUnavailable
        from .voice_config import message as voice_message

        svc = get_service()
        if svc is None:
            return jsonify({"status": "unavailable", "message": "Lucy is unavailable."}), 503
        body = request.get_json(silent=True) or {}
        talk = body.get("mode") == "talk" if isinstance(body, dict) else False
        try:
            s = svc.open()
            principal, _ = svc._owner() if talk else (None, None)
        except LucyRefused as exc:
            code = 401 if exc.reason == "not_signed_in" else 403
            return jsonify({"status": "refused", "reason": exc.reason}), code
        except Exception:  # noqa: BLE001 - JSON for the browser, the cause in the log
            log.exception("lucy: the conversation session could not be opened")
            return jsonify({"status": "failed", "stage": "session",
                            "message": FAILED_TO_PREPARE}), 500  # fmt: skip
        mode = "local" if svc.demo else transport()  # the demonstration is always local
        if talk:  # CP9.8 Stage B: Talk is checked on the server for every session
            if mode != "livekit":
                return jsonify({"status": "refused", "reason": "voice_off",
                                "message": voice_message("voice_off")}), 403  # fmt: skip
            try:
                _talk_check(svc)(principal)
            except VoiceUnavailable as exc:
                return jsonify({"status": "refused", "reason": exc.reason,
                                "message": voice_message(exc.reason)}), 403  # fmt: skip
        out = {
            "status": "ok",
            "session_id": s.session_id,
            "assistant": svc.assistant.key,
            "transport": mode,
            "demo": bool(svc.demo),
        }
        if mode == "livekit":
            try:
                owner = owner_identity(s.user_id)
                if talk:  # bound to its room, with a nonce (renewable, single use)
                    room = new_room()
                    out["metadata"] = signed_metadata(owner, s.session_id, svc.assistant.key,
                                                      room=room, mode="talk")  # fmt: skip
                    # CP9.8 Stage D: only this room may relay a spoken confirmation (an
                    # older room is refused). A session without its lock fails the start.
                    with s.lock:
                        s.talk_room = room
                    out["token"] = livekit_token(owner, out["metadata"], room=room, talk=True)
                else:  # the CP9.6 Chat handoff, unchanged
                    out["metadata"] = signed_metadata(owner, s.session_id, svc.assistant.key)
                    out["token"] = livekit_token(owner, out["metadata"])
                out["url"] = livekit_url()
                out["expires_in"] = SESSION_TTL_S  # S6-R: the client renews before this
                out["mode"] = "talk" if talk else "chat"
            except LucyUnavailable:
                return jsonify({"status": "unavailable", "message": "Lucy is unavailable."}), 503
            except Exception:  # noqa: BLE001 - nothing was dispatched: say so, log the cause
                # The traceback names the failing step only (no token, secret or message).
                log.exception("lucy: the conversation session could not be prepared")
                return jsonify({"status": "failed", "stage": "session",
                                "message": FAILED_TO_PREPARE}), 500  # fmt: skip
        return jsonify(out)

    @server.post("/lucy/session/renew")
    def lucy_session_renew():
        """CP9.8 Stage B (4.2): renew the handoff of a live session without leaving its
        room. Re-establishes the signed-in owner and their entitlement now (and Talk's
        availability for a Talk session); refuses an expired, forged or foreign handoff.
        No LiveKit token is issued: the room connection is unchanged."""
        from flask import request

        from .voice_config import VoiceUnavailable
        from .voice_config import message as voice_message

        svc = get_service()
        if svc is None or svc.demo or transport() != "livekit":
            return jsonify({"status": "unavailable", "message": "Lucy is unavailable."}), 503
        body = request.get_json(silent=True) or {}
        current = body.get("metadata") if isinstance(body, dict) else None
        try:
            principal, _ = svc._owner()
            fresh = renewed_metadata(str(current or ""), principal, talk_check=_talk_check(svc))
        except LucyRefused as exc:
            code = 401 if exc.reason == "not_signed_in" else 403
            return jsonify({"status": "refused", "reason": exc.reason}), code
        except VoiceUnavailable as exc:
            return jsonify({"status": "refused", "reason": exc.reason,
                            "message": voice_message(exc.reason)}), 403  # fmt: skip
        except (ValueError, LucyUnavailable):
            return jsonify({"status": "refused", "reason": "not_renewable"}), 403
        return jsonify({"status": "ok", "metadata": fresh, "expires_in": SESSION_TTL_S})

    @server.get("/lucy/ready")
    def lucy_readiness():
        """Startup readiness for the controlled launcher only (404 without its proof)."""
        from flask import abort, request

        try:
            want = readiness_token()
        except LucyUnavailable:
            abort(404)
        if not hmac.compare_digest(want, request.headers.get(READY_HEADER, "")):
            abort(404)
        ok = lucy_ready(get_service())
        return jsonify({"lucy": "ready" if ok else "unavailable"}), 200 if ok else 503

    @server.get("/lucy/static/<name>")
    def lucy_static(name):
        """The live text client, only when the LiveKit transport is configured."""
        from flask import abort, send_from_directory

        if transport() != "livekit" or name not in STATIC_FILES:
            abort(404)
        if name == TALK_FILE:  # CP9.8: the Talk client only when Talk is switched on
            from .voice_config import voice_enabled

            if not voice_enabled():
                abort(404)
        resp = send_from_directory(STATIC_DIR, name, mimetype="text/javascript")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp


TALK_FILE = "lucy_talk.js"
STATIC_FILES = ("livekit-client.umd.js", "lucy_live.js", TALK_FILE)
STATIC_DIR = str(Path(__file__).resolve().parents[1] / "app" / "lucy_static")


def transport() -> str:
    """``local`` (in-process offline turns) or ``livekit`` (the production worker)."""
    return os.environ.get("LUCY_TRANSPORT", "local").strip().lower()


def livekit_url() -> str:
    url = os.environ.get("LIVEKIT_URL", "")
    if not url.startswith("wss://"):
        raise LucyUnavailable("LiveKit is not configured")
    return url


def new_room() -> str:
    return "lucy-" + base64.urlsafe_b64encode(os.urandom(9)).decode()


def livekit_token(user_id: str, metadata: str, *, room: str | None = None,
                  talk: bool = False) -> str:  # fmt: skip
    """A short-lived LiveKit join token (requires the optional ``livekit-api`` package).

    The token names the owner as the participant identity and dispatches the Lucy worker
    to the room with the signed handoff metadata, which the worker verifies before it
    joins. Chat: the browser publishes data (text) only - no tracks. Talk (CP9.8 Stage B,
    only after the server-side Talk check): it may also publish its **microphone** and
    nothing else (no camera, no screen share)."""
    try:
        from livekit import api  # type: ignore[import-not-found]
    except ImportError:
        raise LucyUnavailable("LiveKit is not installed") from None
    key, secret = os.environ.get("LIVEKIT_API_KEY"), os.environ.get("LIVEKIT_API_SECRET")
    if not key or not secret:
        raise LucyUnavailable("LiveKit is not configured")
    from .worker import AGENT_NAME

    room = room or new_room()
    if talk:
        grants = api.VideoGrants(room_join=True, room=room, can_publish=True,
                                 can_publish_sources=["microphone"],
                                 can_publish_data=True)  # fmt: skip
    else:
        grants = api.VideoGrants(room_join=True, room=room, can_publish=False,
                                 can_publish_data=True)  # fmt: skip
    dispatch = api.RoomConfiguration(
        agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME, metadata=metadata)]
    )
    return (
        api.AccessToken(key, secret)
        .with_identity(owner_identity(user_id))
        .with_metadata(metadata)
        .with_ttl(timedelta(seconds=SESSION_TTL_S))
        .with_grants(grants)
        .with_room_config(dispatch)
        .to_jwt()
    )


__all__ = [
    "SESSION_TTL_S",
    "LucyUnavailable",
    "livekit_token",
    "livekit_url",
    "accept_renewal",
    "new_room",
    "owner_identity",
    "renewed_metadata",
    "register",
    "signed_metadata",
    "transport",
    "verify_metadata",
]
