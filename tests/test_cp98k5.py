"""CP9.8 K5 (offline): one conversation's saved rendering, the Wait and Resume controls,
and approval-card integrity when a saved conversation is redrawn. The browser behaviour
(live bubbles, the orb, the paused banner, reduced motion, widths) is in
``test_cp98k5_browser.py``."""

from __future__ import annotations

import asyncio
import json

from diski9.app import lucy_ui as U
from diski9.lucy import voice as V
from diski9.lucy.engine import SPOKEN_MARK, heard_mark
from diski9.lucy.sessions import Turn
from tests import demo_store as D
from tests.test_cp98b_voice_controller import (
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)
from tests.test_cp98k2_closure import Binding


def text_of(node) -> str:
    out = []

    def walk(n):
        if isinstance(n, str):
            out.append(n)
            return
        kids = getattr(n, "children", None)
        if isinstance(kids, (list, tuple)):
            for k in kids:
                walk(k)
        elif kids is not None:
            walk(kids)

    walk(node)
    return " ".join(out)


def find(node, cls):
    hits = []

    def walk(n):
        if n is None or isinstance(n, str):
            return
        if cls in (getattr(n, "className", "") or "").split():
            hits.append(n)
        kids = getattr(n, "children", None)
        for k in kids if isinstance(kids, (list, tuple)) else [kids]:
            walk(k)

    walk(node)
    return hits


# ================================================================== saved rendering
def test_a_spoken_owner_message_is_marked_said_and_a_typed_one_is_not():
    said = U._bubble(Turn("owner", "Who wins?", D.NOW, (SPOKEN_MARK,)), "ws")
    typed = U._bubble(Turn("owner", "Who wins?", D.NOW), "ws")
    assert "spoken" in said.className and "said" in text_of(said)
    assert "spoken" not in typed.className and "said" not in text_of(typed)


def test_a_reply_shows_what_was_spoken_and_collapses_the_rest():
    reply = "Newcastle's press has dropped. Their midfield is stretched."
    full = U._bubble(Turn("lucy", reply, D.NOW), "ws")
    part = U._bubble(Turn("lucy", reply, D.NOW), "ws", heard=30)
    none = U._bubble(Turn("lucy", reply, D.NOW), "ws", heard=0)
    assert not find(full, "lucy-unspoken")  # typed or fully heard: shown as said
    (det,) = find(part, "lucy-unspoken")
    assert det.children[0].children == U.UNSPOKEN_REST
    assert "midfield" in text_of(det) and "midfield" not in text_of(part.children[1].children[0])
    (det0,) = find(none, "lucy-unspoken")
    assert det0.children[0].children == U.UNSPOKEN_ALL and "midfield" in text_of(det0)
    assert not getattr(det0, "open", False)  # collapsed: never presented as said


def test_the_transcript_uses_the_saved_heard_records(store):  # noqa: F811
    from diski9.lucy.demo import build_demo_service

    svc = build_demo_service(store, lambda: D.NOW)
    s = svc.open()
    th = s.thread(None)
    th.add(Turn("owner", "Talk me through Newcastle.", D.NOW, (SPOKEN_MARK,)))
    th.add(Turn("lucy", "Newcastle's press has dropped. Their midfield is stretched.", D.NOW))
    th.add(Turn("notice", "Lucy was interrupted.", D.NOW, (heard_mark(30),)))
    out = U.transcript(svc, "ws")
    dets = [d for n in out for d in find(n, "lucy-unspoken")]
    assert len(dets) == 1 and "midfield" in text_of(dets[0])


def test_the_talk_panel_and_the_conversation_are_one_and_accessible(monkeypatch):
    monkeypatch.setattr(U, "talk_offered", lambda: True)
    panel = U.talk_panel("ws")
    kinds = [getattr(b, "data-lucy-talk", None) or b.to_plotly_json()["props"].get("data-lucy-talk")
             for b in find(panel, "ch-btn")]  # fmt: skip
    assert {"start", "mute", "stop", "wait", "resume", "end"} <= set(filter(None, kinds))
    props = json.dumps(panel.to_plotly_json(), default=str)
    assert "data-lucy-captions" not in props  # the separate caption box is gone
    paused = [n for n in find(panel, "lucy-paused")][0]
    assert paused.hidden is True and paused.role == "status"
    st = U.orb_status("ws")
    o = st.children[0].to_plotly_json()["props"]
    assert o["aria-hidden"] == "true" and o["data-state"] == "idle"
    assert st.children[1].role == "status" and st.children[1].children == "Ready"


# ================================================================== Wait and Resume
class SayBinding(Binding):
    pass


def _talk(*scripts):
    c, h, room, *_ = controller(*scripts)
    vehicles = []

    def say(gen):
        vehicles.append(gen)
        return SayBinding()

    c.say_fn = say
    return c, h, room, vehicles


async def _drain(gen):
    return "".join([x async for x in gen])


def test_resume_delivers_the_owed_answer_from_its_first_unheard_sentence_without_analysis():
    async def go():
        c, h, room, vehicles = _talk(Script())
        await c.set_mode("talk")
        b = Binding()
        first = await collect(c.respond("Talk me through Newcastle.", binding=b), stop_after=1)
        c.wait_control()
        b.cb(True, len(first[0]), True)  # the first sentence was heard
        await settle()
        calls = len(h.calls)
        assert c.pause == "wait"
        ok = c.resume_control()
        spoken = await _drain(vehicles[-1])
        return c, h, ok, spoken, first, calls

    c, h, ok, spoken, first, calls = run(go())
    assert ok and c.pause is None
    assert first[0].strip() not in spoken and spoken.strip()  # from the first unheard one
    assert len(h.calls) == calls  # no new analysis


def test_resume_with_nothing_owed_says_so_truthfully():
    async def go():
        c, h, room, vehicles = _talk(Script())
        await c.set_mode("talk")
        c.wait_control()
        ok = c.resume_control()
        return ok, await _drain(vehicles[-1]), h

    ok, spoken, h = run(go())
    assert ok and spoken.strip() == V.shape(V.NOTHING_PENDING) and h.calls == []


def test_resume_never_exceeds_the_attempt_bound():
    async def go():
        c, h, room, vehicles = _talk(Script())
        await c.set_mode("talk")
        b = Binding()
        await collect(c.respond("Talk me through Newcastle.", binding=b), stop_after=1)
        c.stop_speaking()
        b.cb(True, 0, False)
        c.questions[0].attempts = V.MAX_ATTEMPTS
        c.resume_control()
        out = await _drain(vehicles[-1])
        return c, out

    c, out = run(go())
    assert c.questions[0].outcome == "delivery_exhausted" and "Newcastle" not in out


def test_resume_needs_a_transport_and_talk():
    async def go():
        c, *_ = controller(Script())
        return c.resume_control()

    assert run(go()) is False


def test_the_worker_offers_wait_and_resume():
    from diski9.lucy import voice_worker as W

    assert {"lucy.wait", "lucy.resume"} <= set(W.RPC)


# ================================================================== approval cards on redraw
def test_redrawing_a_saved_conversation_never_reauthorises_a_withdrawn_card(env):  # noqa: F811
    import tests.demo_store as Dm
    from diski9.lucy import confirm
    from diski9.lucy.demo import demo_owner
    from tests.test_cp96s3 import CONCRETE, researched
    from tests.test_cp98k2_verification import _worker_notice

    svc = researched(env[1])
    svc.send(None, CONCRETE.replace("Please reassess.", "What do you think?"),
             bound=svc.binding())  # fmt: skip
    seq = svc.sessions.history.bind(demo_owner().user_id, "lucy").latest_reply_seq(Dm.MAIN)
    run_id = svc.research_view(Dm.MAIN)["run_id"]
    tok = confirm.mint(act="challenge", user_id=demo_owner().user_id, fixture_id=Dm.MAIN,
                       reply_seq=seq, run_id=run_id, nonce="k5-redraw", spoken=True,
                       draft={"run_id": run_id, "point": "Their squad is weaker.",
                              "side": "home", "area": "squad", "value": "-0.25",
                              "semantics": "replace", "current": "-0.15",
                              "direction": "down"})  # fmt: skip
    assert svc.accept_card(tok, Dm.MAIN)  # a spoken card, kept for a click

    def drawn():
        out = U.transcript(svc, "ws")
        return " ".join(text_of(n) for n in out), [b for n in out for b in find(n, "lucy-r-go")]

    text, go = drawn()
    assert go and U.CARD_STATE["stale"] not in text  # actionable before the correction
    _worker_notice(svc, env[1], V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))
    text, go = drawn()
    assert U.CARD_STATE["stale"] in text and not go  # redrawn: out of date, no button
    assert svc.run_action(tok, bound=svc.binding())["outcome"] == "stale"  # and refused


from tests.test_cp96d_lucy_core import store  # noqa: E402, F401 - fixture
from tests.test_cp98k2_verification import env  # noqa: E402, F401 - fixture

asyncio.get_event_loop_policy()
