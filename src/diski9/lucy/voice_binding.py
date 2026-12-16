"""K2 playback binding: which LiveKit speech handle carries which delivery attempt.

D-PLAYBACK (Gate L1 run 3, reproduced in K1): ``llm_node`` bound its reply to
``session.current_speech``, which is None there, so no playback outcome ever reached the
controller. K2 (owner review, section 3):

* the public ``speech_created`` event is the primary discovery route: each user-initiated
  reply handle LiveKit announces is queued as a candidate;
* identity is never taken from queue order alone: at ``llm_node`` start the handle LiveKit
  runs the node under (the pinned SDK's context variable, read only through
  :mod:`~diski9.lucy.sdk_compat`) must be an announced, unclaimed candidate AND the oldest
  live one. Anything else - an unsupported SDK, no context, a handle never announced, one
  already claimed, an older live candidate - is a failed binding: delivery is then
  "unknown", which is never treated as heard;
* a controller-initiated delivery (``session.say``) is bound to the handle ``say`` returns;
  its ``speech_created`` (source ``say``) is never a candidate for a later reply;
* every handle is claimed once, so a stale or late callback can only ever report on the
  attempt it was bound to.

Nothing here reads or keeps conversation text: ids, flags and character counts only.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass

from .sdk_compat import context_speech_handle

MAX_CANDIDATES = 32


@dataclass(eq=False)
class Binding:
    """One delivery attempt's speech handle, or why there is none."""

    handle: object | None
    status: str  # bound | unsupported | unavailable | not_announced | claimed | fifo_mismatch

    @property
    def bound(self) -> bool:
        return self.handle is not None and self.status == "bound"

    @property
    def handle_id(self) -> str | None:
        return getattr(self.handle, "id", None) if self.bound else None

    def on_done(self, callback: Callable[[bool, int | None, bool], None]) -> None:
        """``callback(interrupted, spoken_chars, started)`` once the handle is done:
        ``spoken_chars`` is the length of the text LiveKit reports as played (its
        synchronised transcript), None when it reports none."""
        if not self.bound:
            return

        def done(h) -> None:
            interrupted = bool(getattr(h, "interrupted", False))
            spoken, started = None, False
            for item in getattr(h, "chat_items", []) or []:
                if getattr(item, "role", None) == "assistant":
                    spoken = len(getattr(item, "text_content", "") or "")
                    metrics = getattr(item, "metrics", None) or {}
                    started = started or metrics.get("started_speaking_at") is not None
            with contextlib.suppress(Exception):  # a callback never breaks the session
                callback(interrupted, spoken, started or bool(spoken))

        self.handle.add_done_callback(done)


def _live(h) -> bool:
    try:
        return not h.done() and not h.interrupted
    except Exception:  # noqa: BLE001 - an unexpected handle shape is not a candidate
        return False


class SpeechBinder:
    """The room's speech handles, as announced by ``speech_created``."""

    def __init__(self, event: Callable[..., None] | None = None,
                 context: Callable[[], tuple] = context_speech_handle):  # fmt: skip
        self.candidates: list = []  # announced user-initiated reply handles, oldest first
        self.claimed: set[str] = set()
        self._event = event
        self._context = context

    def _emit(self, name: str, /, **fields) -> None:
        if self._event is not None:
            with contextlib.suppress(Exception):
                self._event(name, **fields)

    def on_created(self, ev) -> None:
        """``speech_created``: queue a user-initiated reply handle (never a ``say``)."""
        h = getattr(ev, "speech_handle", None)
        if h is None or getattr(ev, "source", None) == "say":
            return
        if not getattr(ev, "user_initiated", False) and getattr(ev, "source", None) \
                != "generate_reply":  # fmt: skip
            return
        self.candidates = [c for c in self.candidates if _live(c)][-MAX_CANDIDATES + 1 :]
        self.candidates.append(h)

    def bind_reply(self, turn: int | None = None) -> Binding:
        """At ``llm_node`` start (inside the speech task)."""
        handle, status = self._context()
        live = [c for c in self.candidates if _live(c) and c.id not in self.claimed]
        if status != "ok" or handle is None:
            b = Binding(None, status if status != "ok" else "unavailable")
        elif handle.id in self.claimed:
            b = Binding(None, "claimed")
        elif not any(c is handle for c in self.candidates):
            b = Binding(None, "not_announced")
        elif not live or live[0] is not handle:
            b = Binding(None, "fifo_mismatch")  # queue order and identity disagree
        else:
            self.claimed.add(handle.id)
            b = Binding(handle, "bound")
        self.candidates = [c for c in self.candidates if _live(c) and c.id not in self.claimed]
        self._emit("binding", turn=turn, route="reply", status=b.status,
                   handle=getattr(handle, "id", None),
                   oldest=getattr(live[0], "id", None) if live else None)  # fmt: skip
        return b

    def bind_say(self, handle, turn: int | None = None) -> Binding:
        """A controller-initiated delivery: the handle ``session.say`` returned."""
        hid = getattr(handle, "id", None)
        if handle is None or hid is None or hid in self.claimed:
            b = Binding(None, "claimed" if hid in self.claimed else "unavailable")
        else:
            self.claimed.add(hid)
            b = Binding(handle, "bound")
        self.candidates = [c for c in self.candidates if c is not handle]
        self._emit("binding", turn=turn, route="say", status=b.status, handle=hid,
                   oldest=None)  # fmt: skip
        return b


__all__ = ["Binding", "SpeechBinder"]
