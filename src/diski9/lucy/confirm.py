"""Signed confirmation tokens for Lucy's inline cards (CP9.6 Stage 3, plan §4 and §4A C/G).

A card under one of Lucy's replies offers one consequential action: a paid reassessment
of a drafted challenge, an explicitly authorised retry of an unanswered one, a recorded
agreement with the discussed view, or a decision on a formal revision. The server builds
the token when it offers the card; the browser only hands it back.

The token binds, under an HMAC with the Lucy session secret:

* the owner, the match, the action, the research run and the discussion thread;
* the **displayed authoritative state**: the thread's last-round hash (``parent``), the
  snapshot hash an agreement names, or the revision seq a decision applies to;
* the **originating reply**: the sequence number of the Lucy-side turn that carried the
  card (valid only while it is still the newest one in that match's thread, checked under
  the conversation writer lock at confirmation);
* for a challenge, the **canonical draft** itself and its SHA-256 (the argument is built
  from the token's draft, never from client fields);
* CP9.7 Stage 2c: for a Your View approval (``your_view``), the exact proposal
  (``x``: live stamp and parameter hash, saved version and state identity, source
  identity and hash, the discussion's snapshot, the selected slots and values, the
  acknowledgements and the preview hash); the newest-reply rule does not apply to it
  (T-2: it is bound to state, and superseded proposals are refused by the service);
* CP9.8 Stage D: for a full-research offer (``research``), the research state it was
  offered on (``run``: the newest sealed run of the match, or none) and the informational
  notice it is shown under (``seq``); the newest-reply rule does not apply to it;
* an expiry and a random nonce. The nonce is the argument round's idempotency key and
  derives the ledger identifier of the paid call, so a confirmation is single-use in the
  database, across tabs, processes and restarts.

Nothing here touches storage. Verification failures carry a short reason code.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid

VERSION = 1
TTL_S = 600  # ten minutes
ACTIONS = ("challenge", "retry", "agree", "decide", "your_view", "research")
_LOCAL = secrets.token_bytes(32)  # only when no session secret is configured (one process)


class TokenInvalid(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _key(secret: bytes | None) -> bytes:
    if secret is not None:
        return secret
    from .web import LucyUnavailable, _secret

    try:
        return _secret()
    except LucyUnavailable:
        return _LOCAL


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def draft_hash(draft: dict) -> str:
    return hashlib.sha256(canonical(draft).encode()).hexdigest()


def action_nonce(*parts) -> str:
    """The deterministic nonce of an automatic action (R5): the owner, match, the saved
    reply it follows and what it acts on (the draft hash or the waiting argument)."""
    return hashlib.sha256("\x00".join(str(p) for p in parts).encode()).hexdigest()[:32]


def lookup_id(nonce: str) -> str:
    """The ledger identifier of the paid call a confirmation may make (one, ever)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"diski9:lucy:confirm:{nonce}"))


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def mint(
    *,
    act: str,
    user_id: str,
    fixture_id: int,
    reply_seq: int,
    run_id: str,
    thread_id: str | None = None,
    parent: str | None = None,
    draft: dict | None = None,
    argument_id: str | None = None,
    snapshot: str | None = None,
    revision: int | None = None,
    decision: str | None = None,
    now: float | None = None,
    ttl_s: int = TTL_S,
    secret: bytes | None = None,
    nonce: str | None = None,
    bind: dict | None = None,
    spoken: bool = False,
) -> str:
    """A signed confirmation. ``nonce`` (R5): a deterministic nonce for an action the
    server starts itself after Lucy's reply is saved, so a repeated delivery of the same
    reply resolves to the same argument and the same single-use ledger identifier."""
    if act not in ACTIONS:
        raise ValueError("unknown action")
    body = {
        "v": VERSION,
        "act": act,
        "u": str(user_id),
        "f": int(fixture_id),
        "seq": int(reply_seq),
        "run": run_id,
        "thr": thread_id,
        "parent": parent,
        "draft": draft,
        "dh": draft_hash(draft) if draft is not None else None,
        "arg": argument_id,
        "snap": snapshot,
        "rev": revision,
        "dec": decision,
        "exp": int((now if now is not None else time.time()) + ttl_s),
        "n": nonce or secrets.token_hex(16),
    }
    if bind is not None:  # CP9.7 Stage 2c: the exact Your View proposal (only then present,
        # so the canonical form of every other action's token is unchanged)
        if act not in ("your_view", "agree"):  # Option B: an acceptance binds its scope
            raise ValueError("only a Your View approval or an acceptance carries a binding")
        body["x"] = bind
    if spoken:  # CP9.8 B2: a paid action drafted from a SPOKEN request (signed; only then
        # present, so every other token's canonical form is unchanged)
        if act not in ("challenge", "retry"):
            raise ValueError("only a reassessment or its retry is marked spoken")
        body["sp"] = 1
    raw = canonical(body).encode()
    sig = hmac.new(_key(secret), b"lucy-confirm/1\x00" + raw, hashlib.sha256).digest()
    return f"{_b64(raw)}.{_b64(sig)}"


def verify(token, *, user_id: str, now: float | None = None,
           secret: bytes | None = None) -> dict:  # fmt: skip
    """The token's claims, or :class:`TokenInvalid` (``malformed``, ``signature``,
    ``owner``, ``expired``, ``draft``)."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 16_000:
        raise TokenInvalid("malformed")
    body, sig = token.split(".")
    try:
        raw, given = _unb64(body), _unb64(sig)
    except (ValueError, TypeError):
        raise TokenInvalid("malformed") from None
    want = hmac.new(_key(secret), b"lucy-confirm/1\x00" + raw, hashlib.sha256).digest()
    if not hmac.compare_digest(want, given):
        raise TokenInvalid("signature")
    try:
        claims = json.loads(raw)
    except ValueError:
        raise TokenInvalid("malformed") from None
    if not isinstance(claims, dict) or claims.get("v") != VERSION or \
            claims.get("act") not in ACTIONS:  # fmt: skip
        raise TokenInvalid("malformed")
    if claims.get("u") != str(user_id):
        raise TokenInvalid("owner")
    if int(claims.get("exp", 0)) < (now if now is not None else time.time()):
        raise TokenInvalid("expired")
    if claims.get("draft") is not None and draft_hash(claims["draft"]) != claims.get("dh"):
        raise TokenInvalid("draft")
    x = claims.get("x")
    if claims["act"] == "your_view" and not isinstance(x, dict):
        raise TokenInvalid("malformed")  # a Your View approval always binds its proposal
    if "x" in claims and (claims["act"] not in ("your_view", "agree")
                          or not isinstance(x, dict)):  # fmt: skip
        raise TokenInvalid("malformed")  # Option B: an acceptance may bind its scope
    if "sp" in claims and (claims["sp"] != 1 or claims["act"] not in ("challenge", "retry")):
        raise TokenInvalid("malformed")
    return claims


__all__ = ["ACTIONS", "TTL_S", "TokenInvalid", "canonical", "draft_hash", "lookup_id", "mint",
           "verify"]  # fmt: skip
