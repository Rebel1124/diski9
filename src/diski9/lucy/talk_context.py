"""Talk's selected-match context (CP9.8 Gate L1 correction C1, P9-CP98-L1-CORR-AUTH).

Gate L1 retry finding R1: spoken turns reached the engine with no match and no history,
because the page's selected match travelled only with typed messages. Talk now has its own
authenticated context channel: the page sends ``lucy.context`` over RPC (only the
participant the signed handoff names; only while the handoff is valid for Talk), the
worker validates it against the stored fixtures and acknowledges it, and every spoken turn
captures an immutable snapshot when it is admitted.

* ``match``: a validated stored fixture. Spoken turns run on that fixture, its thread and
  history, and are saved to it.
* ``none``: the page shows no match. Spoken turns run explicitly without a match (general
  conversation; nothing is saved to a match conversation) and never fall back to an
  earlier match held in the session.
* ``pending``: a change of match is loading on the page. A turn waits briefly for it.
* ``unset`` (nothing acknowledged yet) and ``invalid`` (the newest selection was refused):
  no spoken turn is admitted - nothing paid starts and the owner is told why.

Ordering: each update carries the page's sequence number; an update older than (or equal
to) the newest accepted one is refused as stale, so a late message never overwrites a
newer selection. A refused (invalid) update still advances the sequence: the older match
is never silently kept in use once the page has moved away from it.

Content-free: nothing here sees or stores what the owner says.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

STATES = ("unset", "match", "none", "pending", "invalid")
ADMITTED = ("match", "none")  # states in which a spoken turn may run
SETTLE_WAIT_S = 3.0  # how long a turn waits for a loading match before saying why not
MAX_SEQ = 2**53  # the page's counter is a JavaScript number


@dataclass(frozen=True)
class Snapshot:
    """The context a spoken turn was admitted under (never changes for that turn)."""

    state: str
    fixture_id: int | None
    seq: int

    @property
    def admitted(self) -> bool:
        return self.state in ADMITTED


# owner-facing wording (spoken once per context state; always shown on screen)
NOT_READY = {
    "unset": "I can't see which match you've selected yet. Choose it on screen, then ask me again.",
    "pending": "The match you picked is still loading. Ask me again once it's on screen.",
    "invalid": "I couldn't confirm the match you selected, so I haven't answered. Choose it "
    "again on screen, then ask me again.",
}
NO_MATCH_NOTE = ("No match is selected, so Lucy is talking generally and this conversation "
                 "isn't saved to a match.")  # fmt: skip


class TalkContext:
    def __init__(self, validate: Callable[[int], bool]):
        self._validate = validate  # True when ``fixture_id`` is a stored fixture
        self.state = "unset"
        self.fixture_id: int | None = None
        self.seq = -1
        self._changed = asyncio.Event() if _loop_running() else None
        # CP9.8 WP-B: idempotent transitions. ``target`` is the match a ``pending``
        # message says is loading (the page knows it; a redraw names the match already
        # shown). ``settled`` is the last admitted context, the one Lucy's speech belongs
        # to; ``stopped`` says speech was already stopped for the transition under way
        self.target: int | None = None
        self.settled_ctx: tuple | None = None
        self.stopped = False

    def snapshot(self) -> Snapshot:
        return Snapshot(self.state, self.fixture_id, self.seq)

    def update(self, body) -> dict:
        """Apply one ``lucy.context`` message. Returns the acknowledgement for the page."""
        body = body if isinstance(body, dict) else {}
        seq, kind = body.get("seq"), body.get("kind")
        if not _is_int(seq) or not 0 <= seq <= MAX_SEQ or kind not in ("match", "none",
                                                                        "pending"):  # fmt: skip
            return self._ack(False, "malformed")
        fid = body.get("fixture_id")
        if kind == "match" and not (_is_int(fid) and 0 < fid <= MAX_SEQ):
            return self._ack(False, "malformed")  # changes nothing
        if seq <= self.seq:
            return self._ack(False, "stale")  # a late message never overwrites a newer one
        if kind == "match":
            try:
                ok = bool(self._validate(fid))
            except Exception:  # noqa: BLE001 - unknown means refused (fail closed)
                ok = False
            self.seq = seq
            if not ok:
                self.state, self.fixture_id = "invalid", None
                self._notify()
                return self._ack(False, "invalid")
            self.state, self.fixture_id = "match", int(fid)
        else:
            self.seq = seq
            self.state, self.fixture_id = kind, None
            tgt = body.get("target")
            self.target = int(tgt) if kind == "pending" and _is_int(tgt) and \
                0 < tgt <= MAX_SEQ else None  # fmt: skip
        self._notify()
        return self._ack(True, None)

    def stop_needed(self, speaking: bool) -> bool:
        """WP-B: whether this (accepted) update must stop Lucy's speech: exactly once per
        genuine change of match, at its first sign - a ``pending`` for another match (or
        for an unknown one), or a different match or "no match" acknowledged without a
        ``pending`` first. Never for a redraw of the match already shown, never again when
        the transition's own acknowledgement arrives. ``speaking``: speech is live now
        (nothing to stop otherwise; the transition is still followed)."""
        if self.settled_ctx is None:  # the first context of the session
            if self.state in ADMITTED:
                self.settled_ctx = (self.state, self.fixture_id)
            return False
        if self.state == "pending":
            if self.target is not None and ("match", self.target) == self.settled_ctx:
                return False  # a redraw of the match already shown
            need = speaking and not self.stopped
        elif self.state in ADMITTED:
            here = (self.state, self.fixture_id)
            need = speaking and not self.stopped and here != self.settled_ctx
            self.settled_ctx, self.stopped = here, False
            return need
        else:  # invalid: the page moved away from the settled match
            need = speaking and not self.stopped
        if need:
            self.stopped = True
        return need

    def _ack(self, ok: bool, reason: str | None) -> dict:
        out = {"ok": ok, "state": self.state, "fixture_id": self.fixture_id, "seq": self.seq}
        return out | ({"reason": reason} if reason else {})

    def _notify(self) -> None:
        ev = self._changed
        if ev is not None:
            ev.set()
            self._changed = asyncio.Event()

    async def settled(self, timeout: float = SETTLE_WAIT_S) -> Snapshot:
        """The current snapshot; while a match is loading, wait up to ``timeout`` for it."""
        if self._changed is None:
            self._changed = asyncio.Event()
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while self.state == "pending":
            left = end - loop.time()
            if left <= 0:
                break
            ev = self._changed
            try:
                await asyncio.wait_for(ev.wait(), left)
            except TimeoutError:
                break
        return self.snapshot()


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _loop_running() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


def stored_fixture(store) -> Callable[[int], bool]:
    """The validator used by the worker: the fixture resolves against the football store
    exactly as a typed message's match does (``lucy.context.resolve_context``). A match
    that cannot be resolved is refused."""
    from .context import ContextError, resolve_context

    def ok(fid: int) -> bool:
        try:
            resolve_context(store, int(fid))
            return True
        except ContextError:
            return False

    return ok


__all__ = ["ADMITTED", "NOT_READY", "NO_MATCH_NOTE", "SETTLE_WAIT_S", "STATES", "Snapshot",
           "TalkContext", "stored_fixture"]  # fmt: skip
