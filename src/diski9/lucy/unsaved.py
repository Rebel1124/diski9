"""S6-R: a charged exchange the worker could not save (CP9.7 S6 defect follow-up).

When the worker has answered (and been charged for) an exchange but the week's history
did not accept it, the reply still reaches the owner's browser. So that the owner sees
the exchange, and the web process can save it without a second paid call, the worker
sends it back sealed: an HMAC-SHA256 over the exchange with the session secret, under a
label of its own (a handoff can never pass for one, nor one for a handoff), bound to the
owner, the match and the lookup it was charged under, and valid for a short time only.

The web process accepts a sealed exchange only for the signed-in owner it names. It is
saved at most once: the owner turn carries its lookup id, and an exchange whose lookup is
already in the week's history is never written again (repeated delivery, a second tab,
a worker whose write did land after all). If saving fails again it is held in the web
process's memory only (``SessionStore.hold_unsaved``), shown with a notice and never sent
to the model. Nothing here writes conversation content anywhere else.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time

log = logging.getLogger("diski9.lucy.exchange")

LABEL = b"diski9.lucy.unsaved/1\n"
TTL_S = 30 * 60  # the reply reaches the browser within seconds; generous for slow pages
ROLES = ("owner", "lucy", "notice")

# what the owner is told (S6-R): accurate about the charge and about what did not happen
UNSAVED_NOTICE = (
    "Lucy answered this message and it was charged, but the exchange couldn't be saved to "
    "this week's conversation. It's shown here until the app restarts. Lucy won't take it "
    "into account in later answers, and nothing she was to start from it (such as a "
    "reassessment) has started."
)
RECOVERED_NOTE = (
    "Lucy's last answer was saved on a second attempt (nothing was charged again). "
    "Nothing she was to start from it (such as a reassessment) has started: ask her again "
    "if you still want it."
)
UNVERIFIED_NOTICE = (
    "Lucy answered and it was charged, but the exchange couldn't be saved and is shown "
    "only until the page changes. Lucy won't take it into account in later answers."
)


def _key(secret: bytes | None) -> bytes:
    if secret is None:
        from .web import _secret

        secret = _secret()
    return secret


def seal(user_id: str, fixture_id: int, lookup_id: str, turns, *,
         now: float | None = None, secret: bytes | None = None) -> str:  # fmt: skip
    """``turns``: the exchange as ``Turn`` objects (owner first)."""
    now = time.time() if now is None else now
    payload = {
        "u": str(user_id),
        "f": int(fixture_id),
        "l": str(lookup_id),
        "t": [[t.role, t.text, list(t.checked or ()), t.status] for t in turns],
        "exp": int(now) + TTL_S,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).rstrip(b"=")
    sig = hmac.new(_key(secret), LABEL + body, hashlib.sha256).digest()
    return body.decode() + "." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()


def unseal(token: str, *, user_id: str, now: float | None = None,
           secret: bytes | None = None) -> dict:  # fmt: skip
    """The sealed exchange, only when valid, unexpired and for ``user_id``;
    ``ValueError`` otherwise."""
    try:
        body, sig = token.split(".", 1)
        got = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
    except (AttributeError, ValueError):
        raise ValueError("malformed") from None
    want = hmac.new(_key(secret), LABEL + body.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(want, got):
        raise ValueError("bad signature")
    try:
        p = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        raise ValueError("malformed") from None
    if not isinstance(p, dict) or not isinstance(p.get("exp"), int):
        raise ValueError("malformed")
    if (time.time() if now is None else now) > p["exp"]:
        raise ValueError("expired")
    if p.get("u") != str(user_id):
        raise ValueError("another owner")
    turns = p.get("t")
    ok = (isinstance(p.get("f"), int) and isinstance(p.get("l"), str) and p["l"]
          and isinstance(turns, list) and 1 <= len(turns) <= 3
          and all(isinstance(t, list) and len(t) == 4 and t[0] in ROLES
                  and isinstance(t[1], str) for t in turns)
          and turns[0][0] == "owner")  # fmt: skip
    if not ok:
        raise ValueError("malformed")
    return p


def exchange(text: str, result, now) -> list:
    """The exchange as the engine records it, rebuilt from the result (only when the
    thread no longer holds it)."""
    from .engine import lookup_mark, owner_message
    from .sessions import Turn

    owner = Turn("owner", text, now, checked=(lookup_mark(result.lookup_id),))
    if result.status == "completed":
        return [owner, Turn("lucy", result.reply or "", now, checked=tuple(result.checked))]
    return [owner, Turn("notice", result.message or owner_message(result.reason), now,
                        status="failed")]  # fmt: skip


def record_outcome(result, fid, new, seqs) -> bool | None:
    """S6-R: whether a charged exchange was saved, logged with its lookup id (no content).
    ``None`` for turns that ran nothing (refused before any reservation)."""
    if not result.lookup_id:
        return None
    ok = bool(new) and len(seqs) == len(new)
    if ok:
        log.info("lucy exchange saved %s", json.dumps(
            {"lookup": result.lookup_id, "fixture": fid, "status": result.status,
             "seqs": list(seqs)}, sort_keys=True))  # fmt: skip
    else:
        log.warning("lucy exchange NOT saved (charged; the owner is told) %s",
                    json.dumps({"lookup": result.lookup_id, "fixture": fid,
                                "status": result.status, "turns": len(new),
                                "saved": len(seqs)}, sort_keys=True))  # fmt: skip
    return ok


__all__ = [
    "RECOVERED_NOTE",
    "TTL_S",
    "UNSAVED_NOTICE",
    "UNVERIFIED_NOTICE",
    "exchange",
    "record_outcome",
    "seal",
    "unseal",
]
