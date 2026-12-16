"""CP9.8 K2: playback binding (``lucy.voice_binding``), owner review section 3.

The binder takes LiveKit's public ``speech_created`` announcements as candidates and binds
a reply only when the handle LiveKit runs ``llm_node`` under (the pinned SDK's context,
via ``sdk_compat``) is an announced, unclaimed candidate AND the oldest live one. Queue
order alone never establishes identity. These tests use stand-in handles so every edge
case is exercised exactly; the real SDK path is in ``test_cp98k2_sdk_harness``.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from diski9.lucy import sdk_compat
from diski9.lucy.voice_binding import Binding, SpeechBinder

_n = itertools.count()


@dataclass(eq=False)
class Handle:
    id: str = field(default_factory=lambda: f"speech_{next(_n):012x}")
    _done: bool = False
    interrupted: bool = False
    chat_items: list = field(default_factory=list)
    callbacks: list = field(default_factory=list)

    def done(self):
        return self._done

    def add_done_callback(self, cb):
        self.callbacks.append(cb)

    def finish(self, *, interrupted=False, text="", started=True):
        self._done, self.interrupted = True, interrupted
        if text:
            item = type("I", (), {"role": "assistant", "text_content": text,
                                  "metrics": {"started_speaking_at": 1.0} if started else {}})()  # fmt: skip
            self.chat_items = [item]
        for cb in self.callbacks:
            cb(self)


@dataclass
class Created:
    speech_handle: Handle
    source: str = "generate_reply"
    user_initiated: bool = True


def binder(ctx):
    events = []
    b = SpeechBinder(event=lambda n, **f: events.append((n, f)), context=lambda: ctx[0])
    return b, events


def test_the_announced_oldest_handle_running_the_node_is_bound():
    h = Handle()
    ctx = [(h, "ok")]
    b, ev = binder(ctx)
    b.on_created(Created(h))
    got = b.bind_reply()
    assert got.bound and got.handle is h and got.handle_id == h.id
    assert ev[-1] == ("binding", {"turn": None, "route": "reply", "status": "bound",
                                  "handle": h.id, "oldest": h.id})  # fmt: skip


def test_multiple_created_handles_bind_in_order_and_each_once():
    h1, h2 = Handle(), Handle()
    ctx = [(h1, "ok")]
    b, _ = binder(ctx)
    b.on_created(Created(h1))
    b.on_created(Created(h2))
    assert b.bind_reply().handle is h1
    ctx[0] = (h2, "ok")
    assert b.bind_reply().handle is h2
    ctx[0] = (h2, "ok")  # the same node handle again (a stale or repeated call)
    assert b.bind_reply().status == "claimed"


def test_a_handle_cancelled_before_llm_node_is_skipped():
    h1, h2 = Handle(), Handle()
    b, _ = binder([(h2, "ok")])
    b.on_created(Created(h1))
    b.on_created(Created(h2))
    h1.finish(interrupted=True)  # cancelled before its node ever ran
    assert b.bind_reply().handle is h2


def test_a_handle_done_before_association_is_never_bound():
    h = Handle()
    b, _ = binder([(h, "ok")])
    b.on_created(Created(h))
    h.finish()
    assert b.bind_reply().status == "fifo_mismatch"


def test_fifo_order_alone_never_establishes_identity():
    """An older live candidate that is not the node's handle: fail safe, bind nothing."""
    h1, h2 = Handle(), Handle()
    b, _ = binder([(h2, "ok")])
    b.on_created(Created(h1))
    b.on_created(Created(h2))
    got = b.bind_reply()
    assert not got.bound and got.status == "fifo_mismatch" and got.handle_id is None


def test_a_handle_never_announced_is_not_bound():
    b, _ = binder([(Handle(), "ok")])
    b.on_created(Created(Handle()))
    assert b.bind_reply().status == "not_announced"


def test_say_handles_are_never_reply_candidates_and_bind_to_their_caller():
    """Interleaved notices and redeliveries: a ``say`` handle is bound to the attempt
    that started it, never to a later analytical reply."""
    say_h, reply_h = Handle(), Handle()
    b, ev = binder([(reply_h, "ok")])
    b.on_created(Created(say_h, source="say", user_initiated=False))
    bound_say = b.bind_say(say_h)
    b.on_created(Created(reply_h))
    assert bound_say.bound and bound_say.handle is say_h
    assert b.bind_reply().handle is reply_h
    assert ev[0][1]["route"] == "say"
    assert b.bind_say(say_h).status == "claimed"  # a stale second claim


def test_unsupported_sdk_and_unavailable_context_fail_safe():
    h = Handle()
    for status in ("unsupported", "unavailable"):
        b, _ = binder([(None, status)])
        b.on_created(Created(h))
        got = b.bind_reply()
        assert not got.bound and got.status == status


def test_the_real_adapter_on_another_sdk_version_gives_no_binding(monkeypatch):
    monkeypatch.setattr(sdk_compat, "sdk_version", lambda: "1.10.0")
    b = SpeechBinder()
    b.on_created(Created(Handle()))
    assert b.bind_reply().status == "unsupported"


def test_reports_come_once_per_bound_handle_and_never_for_unbound():
    h = Handle()
    b, _ = binder([(h, "ok")])
    b.on_created(Created(h))
    got = b.bind_reply()
    seen = []
    got.on_done(lambda i, s, st: seen.append((i, s, st)))
    Binding(None, "fifo_mismatch").on_done(lambda *a: seen.append("unbound"))
    h.finish(interrupted=True, text="Point one.")
    assert seen == [(True, len("Point one."), True)]


def test_a_failing_callback_never_breaks_the_handle():
    h = Handle()
    b, _ = binder([(h, "ok")])
    b.on_created(Created(h))
    got = b.bind_reply()
    got.on_done(lambda *a: 1 / 0)
    h.finish()  # no exception escapes


def test_the_candidate_list_is_bounded():
    b, _ = binder([(None, "unavailable")])
    for _ in range(100):
        b.on_created(Created(Handle()))
    assert len(b.candidates) <= 32
