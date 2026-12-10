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
import os
import time

SESSION_TTL_S = 600  # join window for a transport session (design record: about 10 min)


class LucyUnavailable(Exception):
    pass


def _secret() -> bytes:
    key = os.environ.get("LUCY_SESSION_SECRET", "")
    if len(key) < 32:
        raise LucyUnavailable("no session secret configured")
    return key.encode()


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
    payload = {"u": user_id, "s": session_id, "a": assistant, "exp": int(now) + SESSION_TTL_S}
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
    if (time.time() if now is None else now) > payload.get("exp", 0):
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
        transport = os.environ.get("LUCY_TRANSPORT", "local").strip().lower()
        out = {
            "status": "ok",
            "session_id": s.session_id,
            "assistant": svc.assistant.key,
            "transport": transport,
            "demo": bool(svc.demo),
        }
        if transport == "livekit":
            try:
                out["metadata"] = signed_metadata(s.user_id, s.session_id, svc.assistant.key)
                out["token"] = livekit_token(s.user_id, out["metadata"])
            except LucyUnavailable:
                return jsonify({"status": "unavailable", "message": "Lucy is unavailable."}), 503
        return jsonify(out)


def livekit_token(user_id: str, metadata: str) -> str:
    """A short-lived LiveKit join token (requires the optional ``livekit-api`` package)."""
    try:
        from livekit import api  # type: ignore[import-not-found]
    except ImportError:
        raise LucyUnavailable("LiveKit is not installed") from None
    key, secret = os.environ.get("LIVEKIT_API_KEY"), os.environ.get("LIVEKIT_API_SECRET")
    if not key or not secret:
        raise LucyUnavailable("LiveKit is not configured")
    room = "lucy-" + base64.urlsafe_b64encode(os.urandom(9)).decode()
    return (
        api.AccessToken(key, secret)
        .with_identity(user_id)
        .with_metadata(metadata)
        .with_ttl(SESSION_TTL_S)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )


__all__ = [
    "SESSION_TTL_S",
    "LucyUnavailable",
    "livekit_token",
    "register",
    "signed_metadata",
    "verify_metadata",
]
