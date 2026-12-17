"""CP9.8 K4 targeted closure (owner review of K4).

* General (no-match) conversation is saved in the research week's history under the
  reserved match number 0, recalled across sessions and across the separate Chat and Talk
  processes, with the same owner isolation, week boundary and cleanup as match threads;
  0 can never be a match in context or reach an analytical tool.
* Live correction parity across modes: typed->typed, spoken->spoken, spoken->typed and
  typed->spoken all record the authoritative withdrawal first.

Synthetic conversations only; the real worker handler (which reloads the week's history at
every turn), engine and in-memory store. PostgreSQL: ``tests/backend/test_backend_cp98k4.py``.
"""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import timedelta

import pytest

from diski9.lucy import engine as eng
from diski9.lucy import recall as R
from diski9.lucy import voice as V
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.model import FunctionCall, ModelStep, ScriptedModel
from diski9.lucy.sessions import GENERAL_THREAD_ID, SessionStore, Turn
from tests import demo_store as D
from tests.test_cp96d_lucy_core import store  # noqa: F401 - fixture
from tests.test_cp98b_voice_controller import (
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)
from tests.test_cp98k2_closure import FIX


class Clock:
    def __init__(self, t=None):
        self.t = t or D.NOW

    def __call__(self):
        return self.t


def reply(text="Fine."):
    return ModelStep(text=text, usage={"openai_input": 1000, "openai_output": 50})


def recall_call(match):
    return ModelStep(calls=(FunctionCall("r1", "earlier_discussion", {"match": match, "page": 1}),),
                     usage={"openai_input": 900, "openai_output": 20})  # fmt: skip


def worker(store, hist, clock):  # noqa: F811
    """One room's process: its own sessions over the shared history store."""
    from diski9.lucy.demo import demo_owner, demo_runtime
    from diski9.lucy.web import signed_metadata
    from diski9.lucy.worker import TextHandler

    steps = []
    model = ScriptedModel(lambda *a: steps.pop(0))
    rt = demo_runtime(store, clock)
    h = TextHandler(rt, model, store, sessions=SessionStore(clock, history=hist))
    return h, model, steps, signed_metadata(demo_owner().user_id, "sid", "lucy"), rt


def owner():
    from diski9.lucy.demo import demo_owner

    return demo_owner().user_id


def tool_out(model):
    return [json.loads(x["output"]) for x in model.calls[-1]["items"]
            if x.get("type") == "function_call_output"]  # fmt: skip


# ================================================================== persistence and recall
def test_general_chat_is_saved_once_and_recalled_in_a_later_session(store):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    h, model, steps, m, rt = worker(store, hist, clock)
    steps += [reply("Ha, classic."), reply("Sure.")]
    h.on_text(m, "Why did the goalkeeper bring string? To tie the game.")
    h.on_text(m, "Anyway, how are you?")
    rows = hist.bind(owner(), "lucy").load_week()
    assert list(rows) == [GENERAL_THREAD_ID]
    assert [r["role"] for r in rows[GENERAL_THREAD_ID]] == ["owner", "lucy", "owner", "lucy"]
    assert [r["seq"] for r in rows[GENERAL_THREAD_ID]] == [1, 2, 3, 4]  # no duplicates
    s = h.sessions.open(owner(), "lucy")
    assert len(s.threads[None].turns) == 4 and GENERAL_THREAD_ID not in s.threads
    # a new session (a new process): the general chat is there, and recallable from a match
    h2, model2, steps2, m2, _ = worker(store, hist, clock)
    steps2 += [recall_call("general"), reply("You told me the goalkeeper one.")]
    h2.on_text(m2, "Remember my joke?", fixture_id=D.MAIN)
    ctx = json.loads(model2.calls[0]["items"][0]["content"].split(": ", 1)[1])
    assert [e["ref"] for e in ctx["earlier_discussions"]] == ["general"]
    out = tool_out(model2)[0]
    assert out["status"] == "ok" and "goalkeeper" in json.dumps(out["turns"])
    assert out["match"] == "general conversation (no match)"


@pytest.mark.parametrize("first_spoken", [False, True])
def test_chat_and_talk_processes_share_the_general_chat(store, first_spoken):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    chat, cm, cs, m1, _ = worker(store, hist, clock)
    talk, tm, ts, m2, _ = worker(store, hist, clock)
    first, second = (talk, chat) if first_spoken else (chat, talk)
    (ts if first_spoken else cs).append(reply("Noted."))
    (cs if first_spoken else ts).append(reply("Yes, you said so."))
    first.on_text(m2 if first_spoken else m1, "My dog is called Pirlo.",
                  owner_marks=(eng.SPOKEN_MARK,) if first_spoken else ())  # fmt: skip
    second.on_text(m1 if first_spoken else m2, "What's my dog called?",
                   owner_marks=() if first_spoken else (eng.SPOKEN_MARK,))  # fmt: skip
    window = json.dumps((cm if first_spoken else tm).calls[-1]["items"])
    assert "My dog is called Pirlo." in window  # the other mode's message is shared


def test_concurrent_general_turns_from_two_processes_keep_one_ordered_thread(store):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    a, am, as_, ma, _ = worker(store, hist, clock)
    b, bm, bs, mb, _ = worker(store, hist, clock)
    as_ += [reply("A.")] * 5
    bs += [reply("B.")] * 5

    def go(h, m, tag):
        for i in range(5):
            h.on_text(m, f"{tag} {i}")

    ts = [threading.Thread(target=go, args=(a, ma, "a")),
          threading.Thread(target=go, args=(b, mb, "b"))]  # fmt: skip
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)
    rows = hist.bind(owner(), "lucy").load_week()[GENERAL_THREAD_ID]
    assert [r["seq"] for r in rows] == list(range(1, len(rows) + 1))  # contiguous, no loss
    owner_rows = [r["body"] for r in rows if r["role"] == "owner"]
    assert sorted(owner_rows) == sorted([f"a {i}" for i in range(5)] + [f"b {i}" for i in range(5)])


def test_week_boundary_cleanup_and_isolation(store):  # noqa: F811
    from diski9.lucy.history import week_start

    clock = Clock(week_start(D.NOW) + timedelta(days=7, minutes=-30))
    hist = InMemoryConversationStore(clock)
    hist.bind("someone-else", "lucy").append(GENERAL_THREAD_ID,
                                             [Turn("owner", "OTHER OWNER", clock())])  # fmt: skip
    h, model, steps, m, _ = worker(store, hist, clock)
    steps += [reply("Ha."), recall_call("general"), reply("Nothing kept from last week.")]
    h.on_text(m, "A joke about goalkeepers.")
    assert "OTHER OWNER" not in json.dumps(model.calls)
    clock.t += timedelta(hours=1)  # the next research week
    h.on_text(m, "Remember my joke?")
    assert "goalkeepers" not in json.dumps(model.calls[-1]["items"])
    out = tool_out(model)[0]
    assert out["status"] in ("not_found", "ok") and "goalkeepers" not in json.dumps(out)
    hist.purge_expired()  # (the session's first load in the new week already ran it)
    assert not any("goalkeepers" in r["body"] for r in hist._rows)  # removed, not just hidden


def test_jenkins_never_sees_lucys_memory(store):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    h, model, steps, m, _ = worker(store, hist, clock)
    steps.append(reply("Ok."))
    h.on_text(m, "Private general chat.")
    assert hist.bind(owner(), "jenkins").load_week() == {}  # another assistant's view
    import dataclasses

    from diski9.lucy.assistant import LUCY

    jenkins = dataclasses.replace(LUCY, key="jenkins")
    from diski9.lucy.sessions import Session

    s = Session("sid", owner(), "jenkins", D.NOW, D.NOW)
    reg_calls = []
    real = eng.build_registry
    eng.build_registry = lambda *a, **k: reg_calls.append(k.get("recall")) or real(*a, **k)
    try:
        eng._locked_turn(h.runtime, type("O", (), {"user_id": owner()})(), s, "hi",
                         ScriptedModel([reply("x")]), store, jenkins, eng.CancelToken(),
                         history=hist)  # fmt: skip
    except Exception:  # noqa: BLE001 - only the registry's recall argument matters here
        pass
    finally:
        eng.build_registry = real
    assert reg_calls and reg_calls[0] is None  # no recall for anyone but Lucy


# ================================================================== reserved number
def test_the_reserved_number_is_never_a_match_or_an_analytical_input(store):  # noqa: F811
    from diski9.lucy.context import ContextError, resolve_context
    from diski9.lucy.sessions import Session
    from diski9.lucy.worker import parse_message

    with pytest.raises(ContextError):
        resolve_context(store, GENERAL_THREAD_ID)
    assert parse_message(json.dumps({"text": "x", "fixture_id": 0}))[1] is None
    assert parse_message(json.dumps({"text": "x", "fixture_id": "0"}))[1] is None
    sessions = SessionStore(lambda: D.NOW, history=InMemoryConversationStore(lambda: D.NOW))
    s = Session("sid", "u", "lucy", D.NOW, D.NOW)
    with pytest.raises(ValueError):
        sessions.persist(s, GENERAL_THREAD_ID, [Turn("owner", "x", D.NOW)])  # only via None
    with pytest.raises(ValueError):
        sessions.persist(s, -5, [Turn("owner", "x", D.NOW)])
    from diski9.lucy.registry import build_registry

    names = build_registry(store, None, research=lambda f: {}, drafts=lambda *a: {},
                           scenarios=lambda *a: {}, your_view=lambda *a: {},
                           fact_check=lambda a: {}).names  # fmt: skip
    for analytical in (
        "research_findings",
        "draft_challenge",
        "explore_scenario",
        "propose_your_view",
        "fact_check",
        "team_ratings",
    ):
        assert analytical not in names  # nothing analytical without a real match


def test_a_typed_message_claiming_match_zero_lands_in_general_chat_not_a_match(store):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    h, model, steps, m, rt = worker(store, hist, clock)
    steps.append(reply("Ok."))
    res = h.on_text(m, "hello", fixture_id=0)
    assert res.status == "completed" and res.card is None and res.your_view is None
    ctx = json.loads(model.calls[0]["items"][0]["content"].split(": ", 1)[1])
    assert ctx["match_in_context"] is None
    assert list(hist.bind(owner(), "lucy").load_week()) == [GENERAL_THREAD_ID]


def test_saving_general_chat_adds_no_paid_operation_and_changes_nothing_else(store, tmp_path):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    h, model, steps, m, rt = worker(store, hist, clock)
    steps += [reply("Ok."), recall_call("general"), reply("Yes.")]
    from diski9.research_service.settings import TrustedOwner

    repo = rt.repo_for(TrustedOwner(owner(), established_by="server_session"))
    h.on_text(m, "Just chatting.")
    h.on_text(m, "What did I say?")
    res = [r for r in repo.ledger if r["units"].get("kind") == "reservation"]
    assert len(res) == 2  # one per turn; saving and recall cost nothing
    assert all(r["operation"] == "lookup" for r in repo.ledger)  # no research or fact-check
    rows = hist.bind(owner(), "lucy").load_week()[GENERAL_THREAD_ID]
    assert {r["role"] for r in rows} <= {"owner", "lucy", "notice"}  # final turns only


def test_heard_and_unheard_general_replies_are_saved_with_their_marks(store):  # noqa: F811
    clock = Clock()
    hist = InMemoryConversationStore(clock)
    h, model, steps, m, _ = worker(store, hist, clock)
    steps.append(reply("A long general answer that was cut off early."))
    h.on_text(m, "Tell me something.", owner_marks=(eng.SPOKEN_MARK,))
    assert h.record_notice(m, "Lucy was interrupted.", (eng.heard_mark(6),), fixture_id=None)
    rows = hist.bind(owner(), "lucy").load_week()[GENERAL_THREAD_ID]
    shown = R.render([Turn(r["role"], r["body"], r["created_at"], tuple(r["checked"]),
                           r["status"] or "ok") for r in rows])  # fmt: skip
    assert shown[0]["how"] == "said" and "interrupted here" in shown[1]["text"]
    assert "cut off early" not in shown[1]["text"]


# ================================================================== cross-mode parity
def _room(*scripts):
    c, h, room, *_ = controller(*scripts)
    order = []
    real_text, real_notice = h.on_text, h.record_notice

    def on_text(*a, **k):
        order.append(("turn", a[1]))
        return real_text(*a, **k)

    def record_notice(meta, text, marks, **k):
        order.append(("notice", text))
        return real_notice(meta, text, marks, **k)

    h.on_text, h.record_notice = on_text, record_notice
    return c, h, room, order


async def _typed(c, text):
    owner_id = c.bridge.owner_id()
    return await c.bridge.on_message(owner_id, json.dumps({"text": text, "fixture_id": 7}))


W = ("notice", V.CORRECTION_WITHDRAWN)


@pytest.mark.parametrize("second,withdraws", [
    (FIX, True), ("I meant Leeds, not Newcastle.", True),
    ("I think Newcastle, not Leeds, will win.", False),
    ("And suppose their striker is unavailable, how would that change things?", False),
])  # fmt: skip
def test_typed_card_then_spoken_correction(second, withdraws):
    async def go():
        c, h, room, order = _room(Script(reply="Typed answer.", card="signed-card"),
                                  Script(reply="Spoken answer."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await _typed(c, "Please reassess Newcastle.")
        await collect(c.respond(second))
        for _ in range(3):
            await settle()
        return order

    order = run(go())
    if withdraws:
        assert order.count(W) == 1 and order.index(W) < len(order) - 1
        assert order[order.index(W) + 1][0] == "turn"  # the corrected turn comes after
    else:
        assert W not in order


def test_spoken_card_then_typed_correction_and_never_twice():
    async def go():
        c, h, room, order = _room(Script(reply="Spoken answer.", card="signed-card"),
                                  Script(reply="Typed corrected answer."),
                                  Script(reply="Spoken again."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await collect(c.respond("Please reassess Newcastle."))
        await settle()
        await _typed(c, "Actually, assume he's unavailable.")
        await collect(c.respond("Actually, assume he's fit after all."))
        for _ in range(3):
            await settle()
        return order

    order = run(go())
    assert order.count(W) == 1  # withdrawn once; the later reply had nothing actionable
    assert order.index(W) < order.index(("turn", "Actually, assume he's unavailable."))


def test_a_failed_cross_mode_withdrawal_never_sends_the_spoken_correction():
    async def go():
        c, h, room, order = _room(Script(reply="Typed answer.", card="signed-card"),
                                  Script(reply="Spoken answer."))  # fmt: skip
        h.notice_ok = False
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await _typed(c, "Please reassess Newcastle.")
        spoken = "".join(await collect(c.respond(FIX)))
        for _ in range(3):
            await settle()
        return order, spoken, room

    order, spoken, room = run(go())
    assert ("turn", FIX) not in order
    assert V.shape(V.WITHDRAWAL_FAILED) in spoken
    assert any(r.get("reason") == "withdrawal_failed" for _, r in room.sent)


def test_a_spoken_correction_on_another_match_leaves_the_typed_card_alone():
    async def go():
        c, h, room, order = _room(Script(reply="Typed answer.", card="signed-card"),
                                  Script(reply="Spoken answer."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await _typed(c, "Please reassess Newcastle.")
        assert c.context.update({"kind": "match", "fixture_id": 8, "seq": 2})["ok"]
        await collect(c.respond(FIX))
        for _ in range(3):
            await settle()
        return order, c

    order, c = run(go())
    assert W not in order and c.bridge._actionable.get(7) is True  # still valid on match 7


def test_withdrawn_cards_are_refused_server_side_whichever_mode_corrected():
    """The withdrawal both modes record is the same notice the real service refuses on
    (``test_cp98k2_verification``: cards stale, Your View refused and retired, Apply under
    the writer lock); this checks the two modes record exactly that notice."""

    async def go():
        c, h, room, order = _room(Script(reply="Typed answer.", card="signed-card"),
                                  Script(reply="Spoken answer."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await _typed(c, "Please reassess Newcastle.")
        await collect(c.respond(FIX))
        for _ in range(3):
            await settle()
        return h

    h = run(go())
    assert (V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,)) in h.notices
    asyncio.get_event_loop_policy()  # (no event loop left running)


def test_a_spoken_withdrawal_is_not_repeated_by_a_later_typed_correction():
    async def go():
        c, h, room, order = _room(Script(reply="Typed answer.", card="signed-card"),
                                  Script(reply="Spoken corrected."),
                                  Script(reply="Typed again."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await _typed(c, "Please reassess Newcastle.")
        await collect(c.respond(FIX))
        for _ in range(3):
            await settle()
        await _typed(c, "Actually, assume he's fit after all.")
        return order

    order = run(go())
    assert order.count(W) == 1


def test_a_withdrawal_stands_even_when_the_corrected_spoken_turn_fails():
    async def go():
        c, h, room, order = _room(Script(reply="Typed answer.", card="signed-card"),
                                  Script(status="failed", reason="model_failed"),
                                  Script(reply="Typed again."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await _typed(c, "Please reassess Newcastle.")
        await collect(c.respond(FIX))
        for _ in range(3):
            await settle()
        await _typed(c, "Actually, assume he's fit after all.")
        return order

    order = run(go())
    assert order.count(W) == 1  # already withdrawn: not recorded again
