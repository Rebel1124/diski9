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


def signed_metadata(
    user_id: str,
    session_id: str,
    assistant: str,
    *,
    now: float | None = None,
    secret: bytes | None = None,
) -> str:
    """Compact signed metadata ``payload.signature`` (HMAC-SHA256) for the worker."""
    now = time.time() if now is None else now
    if not isinstance(session_id, str) or not isinstance(assistant, str):
        raise TypeError("session and assistant must be text")
    payload = {"u": owner_identity(user_id), "s": session_id, "a": assistant,
               "exp": int(now) + SESSION_TTL_S}  # fmt: skip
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
    return payload


def register(server, get_service) -> None:
    """Add ``/lucy/session`` to the Flask server. ``get_service()`` returns the configured
    :class:`~diski9.lucy.service.LucyService` or ``None`` (Lucy not configured)."""
    from flask import jsonify

    from .service import LucyRefused

    @server.post("/lucy/session")
    def lucy_session():
        svc = get_service()
        if svc is None:
            return jsonify({"status": "unavailable", "message": "Lucy is unavailable."}), 503
        try:
            s = svc.open()
        except LucyRefused as exc:
            code = 401 if exc.reason == "not_signed_in" else 403
            return jsonify({"status": "refused", "reason": exc.reason}), code
        except Exception:  # noqa: BLE001 - JSON for the browser, the cause in the log
            log.exception("lucy: the conversation session could not be opened")
            return jsonify({"status": "failed", "stage": "session",
                            "message": FAILED_TO_PREPARE}), 500  # fmt: skip
        mode = "local" if svc.demo else transport()  # the demonstration is always local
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
                out["metadata"] = signed_metadata(owner, s.session_id, svc.assistant.key)
                out["token"] = livekit_token(owner, out["metadata"])
                out["url"] = livekit_url()
                out["expires_in"] = SESSION_TTL_S  # S6-R: the client renews before this
            except LucyUnavailable:
                return jsonify({"status": "unavailable", "message": "Lucy is unavailable."}), 503
            except Exception:  # noqa: BLE001 - nothing was dispatched: say so, log the cause
                # The traceback names the failing step only (no token, secret or message).
                log.exception("lucy: the conversation session could not be prepared")
                return jsonify({"status": "failed", "stage": "session",
                                "message": FAILED_TO_PREPARE}), 500  # fmt: skip
        return jsonify(out)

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
        resp = send_from_directory(STATIC_DIR, name, mimetype="text/javascript")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp


STATIC_FILES = ("livekit-client.umd.js", "lucy_live.js")
STATIC_DIR = str(Path(__file__).resolve().parents[1] / "app" / "lucy_static")


def transport() -> str:
    """``local`` (in-process offline turns) or ``livekit`` (the production worker)."""
    return os.environ.get("LUCY_TRANSPORT", "local").strip().lower()


def livekit_url() -> str:
    url = os.environ.get("LIVEKIT_URL", "")
    if not url.startswith("wss://"):
        raise LucyUnavailable("LiveKit is not configured")
    return url


def livekit_token(user_id: str, metadata: str) -> str:
    """A short-lived LiveKit join token (requires the optional ``livekit-api`` package).

    The token names the owner as the participant identity, lets the browser publish
    data (text) only - no audio or video tracks - and dispatches the Lucy worker to the
    room with the signed handoff metadata, which the worker verifies before it joins."""
    try:
        from livekit import api  # type: ignore[import-not-found]
    except ImportError:
        raise LucyUnavailable("LiveKit is not installed") from None
    key, secret = os.environ.get("LIVEKIT_API_KEY"), os.environ.get("LIVEKIT_API_SECRET")
    if not key or not secret:
        raise LucyUnavailable("LiveKit is not configured")
    from .worker import AGENT_NAME

    room = "lucy-" + base64.urlsafe_b64encode(os.urandom(9)).decode()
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
    "owner_identity",
    "register",
    "signed_metadata",
    "transport",
    "verify_metadata",
]
