"""CP9.8 K2/K3 targeted closure verification (owner review of K3, sections 3.1 and 3.2).

C3: what may and may not refresh an owed answer's resumption window, and what it never
changes (the preparation deadline, Stop/Wait, the recovery and attempt bounds).

C4 after publication: an actionable result already published when its question is
explicitly corrected is withdrawn before any replacement reply exists (scenarios A-C);
expiry, an ordinary move to another question or match, and decisions already applied are
not withdrawals (D-F). Controller-level tests use the scripted handler; the authoritative
refusals use the real service, worker handler and conversation store.
"""

from __future__ import annotations

import asyncio
import threading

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
from tests.test_cp98k2_closure import FIX, Binding, Clock, cut

Q1 = "What about Newcastle's chances, assuming their striker is available?"


# ================================================================== C3
def _owed_answer(clock, *, heard_first: bool):
    """An answer stopped after its first sentence; ``heard_first``: LiveKit confirmed it."""

    async def go():
        c, h, *_ = controller(Script(), clock=clock)
        await c.set_mode("talk")
        b = Binding()
        first = await collect(c.respond("Talk me through Newcastle.", binding=b),
                              stop_after=1)  # fmt: skip
        clock.t += 60
        await collect(c.respond("stop"))
        b.cb(True, len(first[0]) if heard_first else 0, heard_first)
        return c

    return go


def test_genuine_delivery_of_the_answer_refreshes_its_window_for_exactly_90_s():
    clock = Clock()

    async def go():
        c = await _owed_answer(clock, heard_first=True)()
        q = c.questions[0]
        assert q.last_delivery_end == clock.t  # confirmed voicing of a reply sentence
        clock.t += V.OWED_EXPIRY_S - 1  # 150 s after admission, 89 s after delivery
        await c.tick()
        alive = q.outcome is None
        clock.t += 2
        await c.tick()
        return c, alive

    c, alive = run(go())
    assert alive and c.questions[0].outcome == "expired"
    assert c.pause == "stop"  # expiry never ends Stop


def test_notices_acks_presence_and_progress_never_refresh_and_preparation_is_not_extended():
    """Nothing of the answer exists yet: the delay notice is voiced and confirmed, the
    owner asks "Lucy?" twice. The deadline stays 90 s from admission."""
    clock = Clock()

    async def go():  # the engine works for 4 s of real time: no answer exists meanwhile
        c, h, *_ = controller(Script(tools=("team_ratings",), pause=4.0), clock=clock)
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        b = Binding()
        a = asyncio.ensure_future(collect(c.respond("Who wins?", binding=b)))
        await asyncio.sleep(0.05)
        clock.t += V.DELAY_NOTICE_S + 1
        for _ in range(40):  # the stream wakes within a second and voices the notice
            await asyncio.sleep(0.05)
            if any(it[0] is None for it in c.questions[0].attempt_list[-1].items):
                break
        await cut(a)
        b.cb(False, None, True)  # the notice was played in full and confirmed
        q = c.questions[0]
        refreshed_by_notice = q.last_delivery_end
        for said in ("Lucy?", "yeah", "Lucy?"):  # presence replies and an acknowledgement,
            pb = Binding()  # each a vehicle of its own, played and confirmed, then the next
            t = asyncio.ensure_future(collect(c.respond(said, binding=pb)))
            await asyncio.sleep(0.1)
            await cut(t)
            pb.cb(False, None, True)
        await collect(c.respond("wait"))
        clock.t = q.admitted_at + V.OWED_EXPIRY_S + 0.5
        await c.tick()
        running = q.running
        await asyncio.sleep(4.5)
        await settle()
        return c, q, refreshed_by_notice, running

    c, q, refreshed, running = run(go())
    assert refreshed is None and q.last_delivery_end is None
    assert running and q.outcome == "expired" and q.delay_noticed
    assert c.pause == "wait"  # Wait persists; nothing revived


def test_lucy_s_own_acknowledgement_filler_never_refreshes_the_window():
    """The engine's opening filler ("Let me check...") is a segment of the answer's
    stream but not the answer: voiced and confirmed, it refreshes nothing."""
    clock = Clock()

    async def go():
        c, h, *_ = controller(Script(tools=("my_selections",), pause=1.0), clock=clock)
        await c.set_mode("talk")
        b = Binding()
        first = await collect(c.respond("How are my picks doing?", binding=b), stop_after=1)
        q = c.questions[0]
        kinds = [s.kind for s in q.speech.segments]
        b.cb(False, None, True)
        await asyncio.sleep(1.5)
        await settle()
        return q, first, kinds

    q, first, kinds = run(go())
    assert kinds[:1] == ["ack"] and first  # the filler was released and played
    assert q.last_delivery_end is None


def test_a_refused_synthesis_never_refreshes_the_window():
    clock = Clock()

    async def go():
        c, h, *_ = controller(Script(), clock=clock)
        await c.set_mode("talk")
        b = Binding()
        await collect(c.respond("Talk me through Newcastle.", binding=b), stop_after=1)
        c.on_synthesis_refused()  # the meter refused this attempt's text
        await collect(c.respond("stop"))
        b.cb(False, None, True)  # LiveKit reports it "played": not counted (review s.4.2)
        return c

    c = run(go())
    q = c.questions[0]
    assert q.last_delivery_end is None and not q.heard
    assert q.outcome == "delivery_exhausted"  # no retry after a meter refusal


def test_refreshing_the_window_never_resets_the_recovery_or_attempt_bounds():
    assert (V.MAX_AUTO_RECOVERIES, V.MAX_ATTEMPTS, V.OWED_EXPIRY_S) == (2, 4, 90.0)
    clock = Clock()

    async def go():
        c = await _owed_answer(clock, heard_first=True)()
        q = c.questions[0]
        before = (q.attempts, q.recoveries)
        q.attempts = V.MAX_ATTEMPTS  # every attempt used
        out = await collect(c.respond("go on"))
        return c, q, before, out

    c, q, before, out = run(go())
    assert before == (1, 0)
    assert q.outcome == "delivery_exhausted"  # the attempt bound still decides
    assert "Newcastle" not in "".join(out)


# ================================================================== C4 after publication
def _published(*, card="signed-card", heard=True, third=None, then=None, gated=True):
    """Q1 is answered and published with ``card`` (heard in full unless ``heard`` is False),
    then ``then(c)`` (optional) and the owner's correction or other utterance ``third``.
    Returns (controller, handler, room, order, spoken) - ``order`` interleaves notices and
    turn dispatches as the handler saw them."""
    gate = threading.Event()

    async def go():
        nxt = third[1] if third else Script(reply="Corrected answer.")
        if gated:
            nxt.gate, nxt.tools = gate, ("team_ratings",)
        c, h, room, *_ = controller(Script(reply="Original answer.", card=card), nxt)
        order = []
        real_text, real_notice = h.on_text, h.record_notice

        def on_text(*a, **k):
            order.append(("turn", a[1]))
            return real_text(*a, **k)

        def record_notice(meta, text, marks, **k):
            order.append(("notice", text, tuple(marks)))
            return real_notice(meta, text, marks, **k)

        h.on_text, h.record_notice = on_text, record_notice
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        b = Binding()
        if heard:
            await collect(c.respond(Q1, binding=b))
            await settle()
            b.cb(False, None, True)
        else:
            a = asyncio.ensure_future(collect(c.respond(Q1, binding=b)))
            for _ in range(40):
                await asyncio.sleep(0.02)
                if room.sent:
                    break
            await cut(a)
            b.cb(True, 0, False)
        await settle()
        assert room.sent and room.sent[0][1]["status"] == "completed"  # published
        if then:
            await then(c)
        out = asyncio.ensure_future(collect(c.respond(third[0] if third else FIX)))
        await settle()
        running = list(order)  # while the corrected/next turn is still running (A)
        gate.set()
        spoken = "".join(await out)
        for _ in range(3):
            await settle()
        return c, h, room, order, running, spoken

    return run(go())


WITHDRAWN = ("notice", V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))


def test_a_corrected_running_turn_published_card_withdrawn_before_the_turn_starts():
    """A: published, heard in full; the owner corrects the assumption; the corrected turn
    is still running. The withdrawal is recorded first, so no replacement reply is needed
    for the card to be refused (the real refusal is tested below)."""
    c, h, room, order, running, spoken = _published()
    assert running.index(WITHDRAWN) < running.index(("turn", FIX))  # before dispatch
    assert room.sent[0][1].get("card") == "signed-card"  # it had been published
    assert "Original answer." not in spoken.split(V.shape(V.CORRECTION_ACK))[-1]
    assert order.count(WITHDRAWN) == 1


@pytest.mark.parametrize("status", ["refused", "failed"])
def test_b_c_a_refused_or_failed_corrected_turn_still_leaves_the_card_withdrawn(status):
    """B/C: the corrected turn is refused before dispatch, or fails. The withdrawal does
    not depend on it: it was recorded before the turn was even handed to the engine."""
    c, h, room, order, running, spoken = _published(
        third=(FIX, Script(status=status, reason="budget")), gated=False)  # fmt: skip
    assert order.index(WITHDRAWN) < order.index(("turn", FIX))
    assert "Original answer." not in spoken  # never a fallback to the outdated answer
    assert room.sent[-1][1]["status"] == status


def test_a_correction_of_an_owed_published_answer_withdraws_it_too():
    """Published but cut before any of it was heard (still owed): the C1 path. The card is
    withdrawn before the combined corrected turn starts; the earlier-assumption notice is
    still recorded for the unheard reply."""
    c, h, room, order, running, spoken = _published(heard=False)
    assert running.index(WITHDRAWN) < running.index(("turn", f"{Q1} {FIX}"))
    assert c.questions[0].outcome == "corrected_by_owner"
    assert any(n[1] == V.CORRECTED_NOTICE for n in order if n[0] == "notice")
    assert "Original answer." not in spoken


async def _stop_and_expire(c):
    await collect(c.respond("stop"))
    c.clock = (lambda t: lambda: t)(c.clock() + V.OWED_EXPIRY_S + 1)
    await c.tick()


async def _switch(c):
    assert c.context.update({"kind": "match", "fixture_id": 8, "seq": 2})["ok"]


@pytest.mark.parametrize("then,third", [
    (None, ("Who wins at Leeds on Saturday?", None)),  # E: an ordinary new question
    (_switch, ("Who wins this one?", None)),  # E: a match switch, then a new question
    (_switch, (FIX, None)),  # a correction on ANOTHER match does not concern that reply
    (_stop_and_expire, ("Who wins at Leeds on Saturday?", None)),  # D: expiry after it
])  # fmt: skip
def test_d_e_expiry_and_moving_on_are_not_withdrawals(then, third):
    c, h, room, order, running, spoken = _published(
        then=then, third=(third[0], Script(reply="Next answer.")))  # fmt: skip
    assert WITHDRAWN not in order
    assert room.sent[0][1].get("card") == "signed-card"


def test_a_correction_after_a_reply_without_an_actionable_result_records_nothing():
    c, h, room, order, running, spoken = _published(card=None)
    assert WITHDRAWN not in order


# ---------------------------------------------- the authoritative refusals (real stores)
@pytest.fixture(scope="module")
def env(tmp_path_factory):
    import tests.demo_store as D
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.football_tools import FootballStore

    path = tmp_path_factory.mktemp("k2v") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    return data, FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def _worker_notice(svc, store, text, marks):
    """The real worker handler's ``record_notice`` (what the voice controller calls),
    writing to the same conversation store the web process confirms against."""
    import tests.demo_store as D
    from diski9.lucy import worker as Wk
    from diski9.lucy.demo import demo_owner, demo_runtime, ticking
    from diski9.lucy.model import ScriptedModel
    from diski9.lucy.sessions import SessionStore
    from diski9.lucy.web import signed_metadata

    clock = ticking(lambda: D.NOW)
    h = Wk.TextHandler(demo_runtime(store, clock), ScriptedModel([]), store,
                       sessions=SessionStore(clock, history=svc.sessions.history),
                       desk=object(), judge=object())  # fmt: skip
    m = signed_metadata(demo_owner().user_id, "sid", "lucy")
    assert h.record_notice(m, text, marks, fixture_id=D.MAIN)


def test_a_c_the_server_refuses_the_withdrawn_card_before_any_replacement_reply(env):
    import tests.demo_store as D
    from diski9.lucy import cards, confirm
    from diski9.lucy.demo import demo_owner
    from tests.test_cp96s3 import assessments, challenge, researched

    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)  # a published, still-actionable reassessment card
    claims = confirm.verify(tok, user_id=demo_owner().user_id)
    conv = svc.sessions.history.bind(demo_owner().user_id, "lucy")
    assert cards.current_state(claims, {}, conv.latest_reply_seq(D.MAIN)) is None
    _worker_notice(svc, store, V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))
    # no corrected reply exists (A: running; B: refused; C: failed - none adds a reply)
    assert cards.current_state(claims, {}, conv.latest_reply_seq(D.MAIN)) == "stale"
    assert svc.run_action(tok, bound=svc.binding())["outcome"] == "stale"
    assert assessments(svc) == []  # nothing started, nothing charged


def test_f_a_reassessment_already_started_is_never_reversed_by_a_correction(env):
    import tests.demo_store as D
    from tests.test_cp96s3 import assessments, challenge, researched

    _, store = env
    svc = researched(store)
    challenge(svc, run=True)  # the owner's action already happened
    done, view = assessments(svc), svc.research_view(D.MAIN)["discussion"]
    _worker_notice(svc, store, V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))
    assert assessments(svc) == done and done
    assert svc.research_view(D.MAIN)["discussion"] == view


def _yv(env):
    from tests.test_cp97_stage2c import _yv_service

    svc = _yv_service(env)
    reached = []
    svc.your_view.apply = lambda *a, **k: reached.append(1) or {"outcome": "applied"}
    return svc, reached


def test_a_your_view_proposal_followed_by_a_correction_is_refused_and_retired(env):
    import tests.demo_store as D
    from diski9.lucy.demo import demo_owner
    from diski9.lucy.view_proposal import WORDS

    svc, reached = _yv(env)
    seq = svc.sessions.history.bind(demo_owner().user_id, "lucy").latest_reply_seq(D.MAIN) or 0
    card = svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=seq)  # fmt: skip
    _worker_notice(svc, env[1], V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))
    res = svc.apply_your_view(D.MAIN, seq, bound=svc.binding())
    assert res == {"outcome": "corrected", "message": WORDS["corrected"]}
    assert reached == []  # the desk never saw it: nothing saved
    assert not svc.your_view.book.is_current(demo_owner(D.NOW).user_id, D.MAIN, card["nonce"])
    assert svc.your_view_cards_for(svc.open(), D.MAIN)[seq]["outcome"]["outcome"] == "corrected"


def test_e_f_an_ordinary_newer_turn_or_a_settled_card_keeps_the_existing_your_view_rules(env):
    """T-2 is unchanged: a newer ordinary reply or notice does not retire a proposal (it is
    bound to state); a card already settled is never re-labelled by a later correction."""
    import tests.demo_store as D
    from diski9.lucy.demo import demo_owner

    svc, reached = _yv(env)
    seq = svc.sessions.history.bind(demo_owner().user_id, "lucy").latest_reply_seq(D.MAIN) or 0
    svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                          reply_seq=seq)  # fmt: skip
    _worker_notice(svc, env[1], "Lucy was interrupted.", ("voice:heard:10",))
    assert svc.apply_your_view(D.MAIN, seq, bound=svc.binding())["outcome"] == "applied"
    assert reached == [1]
    _worker_notice(svc, env[1], V.CORRECTION_WITHDRAWN, (V.CORRECTED_MARK,))
    res = svc.apply_your_view(D.MAIN, seq, bound=svc.binding())
    assert res["outcome"] != "corrected" and reached == [1, 1]  # the desk's own authority


def test_an_unreadable_conversation_never_applies_a_proposal(env):
    import tests.demo_store as D

    svc, reached = _yv(env)
    svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                          reply_seq=0)  # fmt: skip

    class Broken:
        def bind(self, *a):
            raise RuntimeError("database unavailable")

    svc.sessions.history = Broken()
    assert svc.apply_your_view(D.MAIN, 0, bound=svc.binding())["outcome"] == "unavailable"
    assert reached == []


def test_the_withdrawal_is_recorded_before_the_turn_even_when_the_write_is_slow():
    """The corrected turn waits for the withdrawal itself (not only for the room's lock),
    so a slow conversation write can never let the turn start first."""
    gate = threading.Event()

    async def go():
        c, h, room, *_ = controller(Script(reply="Original answer.", card="signed-card"),
                                    Script(reply="Corrected answer."))  # fmt: skip
        order = []
        real_text, real_notice = h.on_text, c.bridge.record_notice

        def on_text(*a, **k):
            order.append("turn")
            return real_text(*a, **k)

        async def slow_notice(*a, **k):
            await asyncio.sleep(0.3)  # e.g. a slow database before the lock is taken
            order.append("notice")
            return await real_notice(*a, **k)

        h.on_text, c.bridge.record_notice = on_text, slow_notice
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        await collect(c.respond(Q1))
        await settle()
        order.clear()
        await collect(c.respond(FIX))
        gate.set()
        await settle()
        return order

    order = run(go())
    assert order[:2] == ["notice", "turn"]


def test_a_reply_sentence_released_but_cut_before_audio_never_refreshes_the_window():
    clock = Clock()

    async def go():
        c, h, *_ = controller(Script(), clock=clock)
        await c.set_mode("talk")
        b = Binding()
        first = await collect(c.respond("Talk me through Newcastle.", binding=b),
                              stop_after=1)  # fmt: skip
        await collect(c.respond("stop"))
        b.cb(True, 0, False)  # released to LiveKit, cut before any audio
        return c, first

    c, first = run(go())
    q = c.questions[0]
    assert first and q.speech.segments[0].kind == "reply"
    assert q.last_delivery_end is None and not q.heard


# ================================================================== private profile setup
def test_profile_init_creates_an_owner_only_neutral_template_and_never_overwrites(
    tmp_path, monkeypatch, capsys
):
    import json
    import os
    import stat

    from diski9.lucy import live_session as L
    from diski9.lucy import owner_profile as OP

    monkeypatch.setattr(L, "EVAL", tmp_path / "eval" / "lucy-live")
    monkeypatch.setattr(L, "_profile_owner", lambda: "owner-uuid-1")
    before = os.umask(0o022)  # a typical shell umask: the file is still created 600
    try:
        assert L.cmd_profile_init(None) == 0
    finally:
        assert os.umask(before) == 0o022  # the helper restored the process umask
    out = capsys.readouterr().out
    assert "owner-uuid-1" not in out  # the id is written to the file only
    p = L.profile_path()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert stat.S_IMODE(p.parent.stat().st_mode) & 0o077 == 0
    prof = OP.load(p, "owner-uuid-1")
    assert prof.status == "loaded" and prof.preferred_name is None
    assert not prof.forms_of_address and prof.familiarity == "friendly"
    edited = json.loads(p.read_text()) | {"preferred_name": "Sam"}
    p.write_text(json.dumps(edited))  # the owner's edit (nano keeps the mode)
    assert L.cmd_profile_init(None) == 1  # an existing profile is never replaced
    assert json.loads(p.read_text())["preferred_name"] == "Sam"
    assert "NOT changed" in capsys.readouterr().out


def test_profile_init_never_follows_a_symlink(tmp_path, monkeypatch):
    from diski9.lucy import live_session as L

    monkeypatch.setattr(L, "EVAL", tmp_path / "eval" / "lucy-live")
    target = tmp_path / "elsewhere.json"
    target.write_text("{}")
    L.profile_path().parent.mkdir(parents=True)
    L.profile_path().symlink_to(target)
    assert L.create_profile(L.profile_path(), "owner-uuid-1") == "exists"
    assert target.read_text() == "{}"


def test_profile_check_prints_the_status_only(tmp_path, monkeypatch, capsys):
    import json
    import os

    from diski9.lucy import live_session as L

    monkeypatch.setattr(L, "EVAL", tmp_path / "eval" / "lucy-live")
    monkeypatch.setattr(L, "_profile_owner", lambda: "owner-uuid-1")
    assert L.cmd_profile_check(None) == 1
    assert capsys.readouterr().out.strip() == ("owner profile: missing (Lucy uses neutral "
                                               "settings)")  # fmt: skip
    L.create_profile(L.profile_path(), "owner-uuid-1")
    p = L.profile_path()
    p.write_text(
        json.dumps(
            json.loads(p.read_text()) | {"preferred_name": "Sam", "favourite_teams": ["Leeds"]}
        )
    )
    assert L.cmd_profile_check(None) == 0
    out = capsys.readouterr().out
    assert out.strip() == "owner profile: loaded" and "Sam" not in out and "Leeds" not in out
    os.chmod(p, 0o644)  # e.g. an editor that saved a fresh copy
    assert L.cmd_profile_check(None) == 1
    assert "invalid:permissions" in capsys.readouterr().out


def test_a_typed_chat_turn_on_the_preview_path_gets_the_profile_and_the_chat_layer(
    tmp_path, monkeypatch
):
    """The Chat-only preview runs typed turns through the same worker handler and engine:
    the launcher's profile path reaches Chat, not only Talk."""
    import json
    import os

    import tests.demo_store as D
    from diski9.football_tools import FootballStore
    from diski9.lucy import owner_profile as OP
    from diski9.lucy.assistant import CHAT_LAYER, TALK_LAYER
    from diski9.lucy.demo import demo_owner
    from diski9.lucy.web import signed_metadata
    from tests.test_cp98l1_simulation import ORDINARY, Session

    path = tmp_path / "demo.sqlite"
    D.build(path)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    prof = tmp_path / "owner_profile.json"
    prof.write_text(json.dumps({"version": 1, "owner_user_id": demo_owner().user_id,
                                "preferred_name": "Sam"}))  # fmt: skip
    os.chmod(prof, 0o600)
    monkeypatch.setenv(OP.ENV, str(prof))
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)
    s = Session(store)
    s.steps[:] = list(ORDINARY)
    m = signed_metadata(demo_owner().user_id, "sid", "lucy")  # the Chat handoff
    res = s.h.on_text(m, "Who wins at Brookvale?", fixture_id=D.MAIN)
    assert res.status == "completed"
    instr = s.model.calls[0]["instructions"]
    assert '"Sam"' in instr and CHAT_LAYER in instr and TALK_LAYER not in instr
