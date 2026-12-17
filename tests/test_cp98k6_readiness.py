"""CP9.8 K6 readiness (owner review of K6, s.4): C4 ordering and failure semantics.

* The withdrawal notice is authoritative only once saved where the web process confirms
  against; the page shows it only then.
* If it can't be saved, the corrected question is not sent (nothing reserved or charged),
  and Lucy says plainly that the earlier suggestion may still show and must not be used.
* A confirmation and a correction are serialised on the match thread's writer lock: the
  one recorded first wins. An Apply (Your View) or a confirmed reassessment that completes
  first stands; a correction recorded first refuses the obsolete proposal.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time

import pytest

from diski9.lucy import voice as V
from tests.test_cp98b_voice_controller import (
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)
from tests.test_cp98k2_closure import FIX
from tests.test_cp98k2_verification import Q1, env  # noqa: F401 - fixture


# ================================================================== controller: failure
def _correct_after_card(*, notice_ok=True, raises=False):
    async def go():
        c, h, room, *_ = controller(Script(reply="Original answer.", card="signed-card"),
                                    Script(reply="Corrected answer."))  # fmt: skip
        h.notice_ok = notice_ok
        if raises:

            def boom(*a, **k):
                raise RuntimeError("database unavailable")

            h.record_notice = boom
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await collect(c.respond(Q1))
        await settle()
        spoken = "".join(await collect(c.respond(FIX)))
        for _ in range(3):
            await settle()
        return c, h, room, spoken

    return run(go())


@pytest.mark.parametrize("raises", [False, True])
def test_a_failed_withdrawal_never_sends_the_corrected_question(raises):
    c, h, room, spoken = _correct_after_card(notice_ok=False, raises=raises)
    assert [t for t, *_ in h.calls] == [Q1]  # the corrected question was never sent
    assert V.shape(V.WITHDRAWAL_FAILED) in spoken  # truthful, bounded, said once
    assert spoken.count(V.shape(V.WITHDRAWAL_FAILED)) == 1
    sent = [r for _, r in room.sent]
    assert any(r.get("reason") == "withdrawal_failed" and r["status"] == "refused" for r in sent)
    assert not any(r.get("text") == V.CORRECTION_WITHDRAWN for r in sent)  # never claimed
    assert "Corrected answer." not in spoken and "Original answer." not in spoken.split(
        V.shape(V.CORRECTION_ACK))[-1]  # fmt: skip


def test_a_recorded_withdrawal_is_shown_and_then_the_corrected_question_runs():
    c, h, room, spoken = _correct_after_card()
    assert [t for t, *_ in h.calls] == [Q1, FIX]
    sent = [r for _, r in room.sent]
    shown = next(i for i, r in enumerate(sent) if r.get("text") == V.CORRECTION_WITHDRAWN)
    answered = next(i for i, r in enumerate(sent) if r.get("text") == "Corrected answer.")
    assert shown < answered and spoken.endswith("Corrected answer. ")


# ================================================================== the real worker side
def test_the_real_handler_reports_whether_the_withdrawal_was_saved(env, monkeypatch):  # noqa: F811
    import tests.demo_store as D
    from diski9.lucy import worker as Wk
    from diski9.lucy.demo import demo_owner, demo_runtime, ticking
    from diski9.lucy.history import InMemoryConversationStore
    from diski9.lucy.model import ScriptedModel
    from diski9.lucy.sessions import SessionStore
    from diski9.lucy.web import signed_metadata

    clock = ticking(lambda: D.NOW)
    hist = InMemoryConversationStore(clock)
    h = Wk.TextHandler(demo_runtime(env[1], clock), ScriptedModel([]), env[1],
                       sessions=SessionStore(clock, history=hist),
                       desk=object(), judge=object())  # fmt: skip
    m = signed_metadata(demo_owner().user_id, "sid", "lucy")
    marks = (V.CORRECTED_MARK,)
    assert h.record_notice(m, V.CORRECTION_WITHDRAWN, marks, fixture_id=D.MAIN, required=True)
    assert not h.record_notice(m, "x", marks, fixture_id=None, required=True)  # no match

    def broken(*a, **k):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(h.sessions, "persist", broken)
    assert not h.record_notice(m, V.CORRECTION_WITHDRAWN, marks, fixture_id=D.MAIN,
                               required=True)  # fmt: skip
    assert h.record_notice(m, "Lucy was interrupted.", (), fixture_id=D.MAIN)  # unchanged
    no_store = Wk.TextHandler(demo_runtime(env[1], clock), ScriptedModel([]), env[1],
                              sessions=SessionStore(clock), desk=object(),
                              judge=object())  # fmt: skip
    assert not no_store.record_notice(m, V.CORRECTION_WITHDRAWN, marks, fixture_id=D.MAIN,
                                      required=True)  # fmt: skip

    from diski9.lucy.worker import TextBridge

    sent = []

    async def send(text, topic):
        sent.append(json.loads(text))

    bridge = TextBridge(h, m, send)
    assert asyncio.run(bridge.record_notice("y", marks, fixture_id=D.MAIN,
                                            required=True)) is False  # fmt: skip
    assert sent == []  # never shown when not saved


# ================================================================== ordering (real service)
def _yv(env):  # noqa: F811
    from tests.test_cp97_stage2c import _yv_service

    return _yv_service(env)


def _notice_thread(svc, store, done):
    from tests.test_cp98k2_verification import _worker_notice

    def go():
        _worker_notice(svc, store, V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))
        done.append(time.monotonic())

    return threading.Thread(target=go)


def test_an_apply_that_completes_first_stands_and_the_correction_waits(env):  # noqa: F811
    import tests.demo_store as D
    from diski9.lucy.demo import demo_owner

    svc = _yv(env)
    conv = svc.sessions.history.bind(demo_owner().user_id, "lucy")
    seq = conv.latest_reply_seq(D.MAIN) or 0
    svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                          reply_seq=seq)  # fmt: skip
    inside, release, applied_at, noticed = threading.Event(), threading.Event(), [], []

    def slow_apply(*a, **k):
        inside.set()
        release.wait(5)
        applied_at.append(time.monotonic())
        return {"outcome": "applied"}

    svc.your_view.apply = slow_apply
    res = {}
    t1 = threading.Thread(target=lambda: res.update(
        svc.apply_your_view(D.MAIN, seq, bound=svc.binding())))  # fmt: skip
    t1.start()
    assert inside.wait(5)
    t2 = _notice_thread(svc, env[1], noticed)
    t2.start()
    time.sleep(0.3)
    assert noticed == []  # the correction waits for the Apply in progress
    release.set()
    t1.join(5)
    t2.join(5)
    assert res["outcome"] == "applied" and noticed and noticed[0] > applied_at[0]
    card = svc.your_view_cards_for(svc.open(), D.MAIN)[seq]
    assert card["outcome"]["outcome"] == "applied"  # never re-labelled or reversed


def test_a_correction_recorded_first_refuses_the_obsolete_proposal(env):  # noqa: F811
    import tests.demo_store as D
    from diski9.lucy.demo import demo_owner

    svc = _yv(env)
    seq = svc.sessions.history.bind(demo_owner().user_id, "lucy").latest_reply_seq(D.MAIN) or 0
    svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                          reply_seq=seq)  # fmt: skip
    noticed = []
    t = _notice_thread(svc, env[1], noticed)
    t.start()
    t.join(5)
    reached = []
    svc.your_view.apply = lambda *a, **k: reached.append(1) or {"outcome": "applied"}
    assert svc.apply_your_view(D.MAIN, seq, bound=svc.binding())["outcome"] == "corrected"
    assert reached == []


def test_a_confirmed_reassessment_in_progress_stands_and_the_correction_waits(env):  # noqa: F811
    import tests.demo_store as D
    from tests.test_cp96s3 import challenge, researched

    svc = researched(env[1])
    tok = challenge(svc, run=False)
    inside, release, noticed = threading.Event(), threading.Event(), []
    real = svc.judge.record_argument

    def slow(*a, **k):
        inside.set()
        release.wait(5)
        return real(*a, **k)

    svc.judge.record_argument = slow
    res = {}
    t1 = threading.Thread(target=lambda: res.update(svc.run_action(tok, bound=svc.binding())))
    t1.start()
    assert inside.wait(5)
    t2 = _notice_thread(svc, env[1], noticed)
    t2.start()
    time.sleep(0.3)
    assert noticed == []  # serialised on the conversation writer lock
    release.set()
    t1.join(10)
    t2.join(10)
    assert res["outcome"] != "stale" and noticed  # the owner's earlier click stands
    view = svc.research_view(D.MAIN)
    assert view["discussion"] is not None  # nothing reversed by the later correction


def test_an_unavailable_writer_lock_never_applies(env):  # noqa: F811
    import contextlib

    import tests.demo_store as D

    svc = _yv(env)
    svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                          reply_seq=0)  # fmt: skip
    reached = []
    svc.your_view.apply = lambda *a, **k: reached.append(1) or {"outcome": "applied"}
    real_bind = svc.sessions.history.bind

    class NoLock:
        def __init__(self, b):
            self.b = b

        def __getattr__(self, n):
            return getattr(self.b, n)

        @contextlib.contextmanager
        def hold(self, fid):
            raise RuntimeError("database unavailable")
            yield  # pragma: no cover

    svc.sessions.history.bind = lambda *a: NoLock(real_bind(*a))
    assert svc.apply_your_view(D.MAIN, 0, bound=svc.binding())["outcome"] == "unavailable"
    assert reached == []
