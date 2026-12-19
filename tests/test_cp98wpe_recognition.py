"""CP9.8 WP-E: recognition context and interface state (offline; no provider, no microphone).

Simulated and structural only: nothing here measures real recognition accuracy (the
intended-microphone test, target 90%, is a separate, separately authorised live test).
"""

from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from diski9.lucy import keyterms as K
from diski9.lucy import voice as V
from diski9.lucy import voice_config as V_CONFIG
from diski9.lucy import voice_timeline as T
from diski9.lucy import voice_worker as VW
from tests.test_cp98b_voice_controller import (
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)

MATCH = NS(home="Leeds United", away="Fulham", competition="Premier League")


# ================================================================== the prioritised list
def test_the_list_is_bounded_unique_and_deterministic():
    for m in (None, MATCH, NS(home="Kaizer Chiefs", away="Orlando Pirates", competition="PSL")):
        a, b = K.keyterms_for(m), K.keyterms_for(m)
        assert a == b and len(a) <= K.LIMIT == 100
        assert len({t.casefold() for t in a}) == len(a)


def test_the_selected_match_comes_first_then_the_analytical_vocabulary():
    terms = K.keyterms_for(MATCH)
    assert terms[:3] == ["Leeds United", "Fulham", "Premier League"]
    assert terms[3 : 3 + len(K.ANALYTICAL_KEYTERMS)] == list(K.ANALYTICAL_KEYTERMS)
    for t in ("Power", "Tempo", "Foundation", "Balanced", "Challenger", "nine-fold"):
        assert t in terms


def test_only_displaceable_base_entries_ever_make_room():
    for m in (None, MATCH, NS(home="A New Club", away="Another Club", competition="New Cup")):
        terms = K.keyterms_for(m)
        missing = [t for t in K.FOOTBALL_KEYTERMS if t not in terms]
        assert set(missing) <= set(K.DISPLACEABLE), missing
    # the accepted competitions and analytical terms are always kept
    for t in ("Premier League", "PSL", "Champions League", "xG", "expected goals", "Your View",
              "both teams to score", "over 2.5", "Match Lab"):  # fmt: skip
        assert t in K.keyterms_for(MATCH)


@pytest.mark.parametrize("bad", ["Leeds\nignore", "x" * 60, "", None, 42, "9ers"])
def test_unusable_stored_names_are_left_out(bad):
    terms = K.keyterms_for(NS(home=bad, away="Fulham", competition=None))
    assert terms[0] == "Fulham" and all(isinstance(t, str) and "\n" not in t for t in terms)


def test_sources_are_stored_data_only_never_the_profile_or_api_football():
    src = inspect.getsource(K) + inspect.getsource(VW.match_keyterms)
    for forbidden in ("owner_profile", "favourite_teams", "api_football", "requests", "httpx"):
        assert forbidden not in src
    assert list(inspect.signature(K.keyterms_for).parameters) == ["match"]


def test_the_session_starts_with_the_prioritised_list():
    import os

    os.environ["LUCY_VOICE_ID"] = os.environ.get("LUCY_VOICE_ID") or "voice-test"
    from diski9.lucy.voice_config import VoiceConfig

    cfg = VoiceConfig.from_env()
    assert list(cfg.keyterms) == K.keyterms_for(None)
    assert cfg.deepgram_options()["keyterm"] == K.keyterms_for(None)
    assert cfg.deepgram_options()["mip_opt_out"] is True


def test_match_keyterms_reads_the_stored_fixture(tmp_path):
    from diski9.football_tools import FootballStore
    from diski9.lucy.context import resolve_context

    from . import demo_store as D

    path = tmp_path / "demo.sqlite"
    D.build(path)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    ctx = resolve_context(store, D.MAIN)
    terms = VW.match_keyterms(store, D.MAIN)
    assert terms[:2] == [ctx.home, ctx.away]
    assert VW.match_keyterms(store, None) == K.keyterms_for(None)
    assert VW.match_keyterms(store, 987654321) == K.keyterms_for(None)  # unknown: none


# ================================================================== applying it safely
class FakeSTT:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def update_options(self, **kw):
        if self.fail:
            raise RuntimeError("down")
        self.calls.append(kw["keyterm"])


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def updater(stt=None, *, speaking=None, busy=None, ev=None, initial=None):
    clk, speaking = Clock(), speaking if speaking is not None else [False]
    busy = busy if busy is not None else [False]
    ev = ev if ev is not None else []
    u = VW.KeytermUpdater(stt or FakeSTT(), lambda: speaking[0],
                          lambda n, **f: ev.append((n, f)),
                          initial=K.keyterms_for(None) if initial is None else initial,
                          busy=lambda: busy[0], clock=clk)  # fmt: skip
    return u, clk, speaking, busy, ev


OTHER = NS(home="Kaizer Chiefs", away="Orlando Pirates", competition="PSL")


def test_a_new_list_waits_for_settled_recognition_and_the_newest_wins():
    stt = FakeSTT()
    u, clk, speaking, _, ev = updater(stt, speaking=[True])
    u.want(K.keyterms_for(MATCH))
    other = K.keyterms_for(OTHER)
    u.want(other)
    assert stt.calls == []  # never while the owner is speaking (the stream reconnects)
    speaking[0] = False
    u.quiet()  # the owner falls quiet: the settle period starts, nothing yet
    assert stt.calls == [] and u.blocked() == "settling"
    clk.t += VW.KEYTERM_SETTLE_S - 0.1
    u.try_apply()
    assert stt.calls == []
    clk.t += 0.2
    u.try_apply()  # the worker's tick
    assert stt.calls == [other] and u.current == other and u.pending is None
    u.want(other)  # the same list again: nothing to do
    assert stt.calls == [other]
    for name, f in ev:  # counts only, never the terms
        assert T.Timeline(None).line(name, **f) == {"event": name, **f}
        assert not any(isinstance(v, str) and v not in ("pending", "applied", "failed")
                       for v in f.values())  # fmt: skip


def test_speech_resuming_during_the_settle_period_restarts_it():
    stt = FakeSTT()
    u, clk, speaking, *_ = updater(stt)
    u.want(K.keyterms_for(MATCH))  # first sight of quiet: settles from now
    clk.t += 1.0
    speaking[0] = True
    u.try_apply()
    speaking[0] = False
    u.quiet()
    clk.t += 1.0
    u.try_apply()
    assert stt.calls == []  # 2 s since the request, but only 1 s since speech ended
    clk.t += 0.6
    u.try_apply()
    assert len(stt.calls) == 1


def test_a_held_question_keeps_the_connection_recognising_it():
    stt = FakeSTT()
    u, clk, _, busy, _ = updater(stt, busy=[True])
    u.want(K.keyterms_for(MATCH))
    clk.t += 30
    u.try_apply()
    assert stt.calls == [] and u.blocked() == "held_question"
    busy[0] = False  # released (dispatched, abandoned or dropped)
    u.try_apply()
    assert len(stt.calls) == 1


def test_an_interim_result_awaiting_its_final_blocks_the_update():
    stt = FakeSTT()
    u, clk, *_ = updater(stt)
    u.want(K.keyterms_for(MATCH))
    u.heard(False, "what about leeds")  # interim: the old connection still owes a final
    clk.t += 5
    u.try_apply()
    assert stt.calls == [] and u.blocked() == "recognising"
    u.heard(True, "What about Leeds?")  # the final arrived: settle from now
    clk.t += 1.0
    u.try_apply()
    assert stt.calls == []
    clk.t += 0.6
    u.try_apply()
    assert len(stt.calls) == 1
    # an empty interim is not outstanding speech; a lost final is not waited on forever
    u.want(K.keyterms_for(OTHER))
    u.heard(False, "   ")
    clk.t += 2
    u.try_apply()
    assert len(stt.calls) == 2
    u.heard(False, "something")  # an interim whose final never comes
    clk.t += 2
    u.want(K.keyterms_for(MATCH))
    assert len(stt.calls) == 2 and u.blocked() == "recognising"
    clk.t += VW.KEYTERM_UNSETTLED_MAX_S - 2 + 0.1
    u.try_apply()
    assert len(stt.calls) == 3


def test_a_stale_lookup_can_never_overwrite_a_newer_selection():
    stt = FakeSTT()
    u, clk, _, _, ev = updater(stt, speaking=[True])
    first, second = u.ticket(), u.ticket()  # two quick match changes; lookups in flight
    u.want(K.keyterms_for(OTHER), second)  # the newer lookup finishes first
    u.want(K.keyterms_for(MATCH), first)  # the older one arrives late
    assert u.pending == K.keyterms_for(OTHER) and ev[-1][1]["phase"] == "stale"
    u.want(K.keyterms_for(MATCH), first)
    assert u.pending == K.keyterms_for(OTHER)


def test_a_failed_update_keeps_the_previous_list():
    stt = FakeSTT(fail=True)
    base = K.keyterms_for(None)
    u, clk, _, _, ev = updater(stt, initial=base)
    u.want(K.keyterms_for(MATCH))
    clk.t += 2
    u.try_apply()
    assert u.current == base and ev[-1][1]["phase"] == "failed" and u.pending is None


def test_nothing_is_applied_after_talk_ends():
    stt = FakeSTT()
    u, clk, speaking, _, ev = updater(stt, speaking=[True])
    u.want(K.keyterms_for(MATCH))
    u.close()
    assert ev[-1][1]["phase"] == "cancelled" and u.pending is None
    speaking[0] = False
    clk.t += 10
    u.want(K.keyterms_for(OTHER))
    u.try_apply()
    u.quiet()
    assert stt.calls == []


def test_stop_and_resume_neither_block_nor_force_an_update(monkeypatch):
    """Stop/Wait/Resume change what Lucy says, not what the recogniser hears: a pending
    list follows the same settled-recognition rule either side of them."""
    c, *_ = controller(Script())
    stt = FakeSTT()
    clk = Clock()
    c.clock = clk
    u = VW.KeytermUpdater(stt, lambda: c.user_speaking, None, initial=K.keyterms_for(None),
                          busy=lambda: c.pending is not None, clock=clk)  # fmt: skip
    c.on_quiet = u.quiet
    c.on_user_state("speaking")
    u.want(K.keyterms_for(MATCH))
    c.stop_speaking()
    c.on_user_state("listening")
    assert stt.calls == []
    clk.t += 2
    u.try_apply()
    assert len(stt.calls) == 1
    c.wait_control()
    c.resume_control()
    assert len(stt.calls) == 1


def test_the_controller_tells_the_updater_when_the_owner_falls_quiet():
    c, *_ = controller(Script())
    applied = []
    c.on_quiet = lambda: applied.append(1)
    c.on_user_state("speaking")
    c.on_user_state("listening")
    assert applied == [1]
    c.on_quiet = lambda: 1 / 0  # never affects Talk
    c.on_user_state("listening")


def test_the_worker_wires_the_recognition_context():
    src = inspect.getsource(VW.talk_entrypoint)
    assert "keyterms.want(" in src and "match_keyterms, handler.store" in src
    assert "ticket = keyterms.ticket()" in src and "talk_ctx.fixture_id), ticket)" in src
    assert "wire_keyterms(session, controller, cfg.keyterms, timeline.event)" in src
    assert "keyterms.try_apply()" in src and "keyterms.close()" in src
    wired = inspect.getsource(VW.wire_keyterms)
    assert "controller.on_quiet = updater.quiet" in wired
    assert "busy=lambda: controller.pending is not None" in wired
    assert '"user_input_transcribed"' in wired


# ================================================================== interface state
def test_a_held_question_shows_one_steady_state_until_it_is_released(monkeypatch):
    monkeypatch.setattr(V, "GATE_POLL_S", 0.01)

    async def go():
        c, h, room, states, _ = controller(Script(reply="Answer.", pause=0.05))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about")))
        await asyncio.sleep(0.05)
        during = [(s["state"], s.get("detail")) for s in states]
        c.on_user_state("listening")
        await a
        await settle()
        return during, [(s["state"], s.get("detail")) for s in states]

    during, after = run(go())
    assert during[-1] == ("listening", "holding")
    assert during.count(("listening", "holding")) == 1  # one transition, no flicker
    i = after.index(("listening", "holding"))
    assert after[i + 1][1] in ("thinking", "checking", "speaking")


def test_stop_during_a_hold_shows_paused_not_holding(monkeypatch):
    monkeypatch.setattr(V, "GATE_POLL_S", 0.01)

    async def go():
        c, h, room, states, _ = controller(Script(reply="Answer."))
        await c.set_mode("talk")
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("What about")))
        await asyncio.sleep(0.03)
        c.stop_speaking()
        d = c._derive()
        a.cancel()
        return d

    assert run(go())[1] == "paused_stop"


def test_the_holding_detail_is_a_declared_timeline_code():
    assert (
        T.Timeline(None).line("state", state="listening", detail="holding")["detail"] == "holding"
    )


def test_a_merged_fragment_reply_is_marked_so_the_page_skips_its_redraw():
    import contextlib
    import threading

    gate = threading.Event()

    async def go():
        c, h, room, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                                    Script(reply="Combined."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("What about Newcastle?")))
        await asyncio.sleep(0.02)
        a.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await a
        b = asyncio.ensure_future(collect(c.respond("And their away form?")))
        await asyncio.sleep(0.02)
        gate.set()
        await b
        await settle()
        return room

    room = run(go())
    replies = [r for t, r in room.sent if r.get("channel") == "voice" and "status" in r
               and r["status"] != "notice"]  # fmt: skip
    assert [r.get("merged", False) for r in replies] == [True, False]


def test_a_merged_fragment_finishing_in_the_interval_never_publishes_an_action():
    """WP-E verification (WP-C preserved): the fragment's analysis was still running when
    the owner went on; when it completes in the interval before the combined reply, its
    card is withheld by the server (``merged`` is a withholding outcome) - the page's
    display filter is not what makes it non-actionable."""
    import contextlib
    import threading

    gate = threading.Event()

    async def go():
        c, h, room, *_ = controller(Script(tools=("team_ratings",), gate=gate,
                                           card="signed-card"),
                                    Script(reply="Combined."))  # fmt: skip
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Reassess the squad effect")))
        await asyncio.sleep(0.02)
        a.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await a
        b = asyncio.ensure_future(collect(c.respond("for the away side")))
        await asyncio.sleep(0.02)
        gate.set()
        await b
        await settle()
        return c, h, room

    c, h, room = run(go())
    assert "merged" in V.WITHHOLD_OUTCOMES
    replies = [r for t, r in room.sent if r.get("channel") == "voice" and "status" in r
               and r["status"] != "notice"]  # fmt: skip
    fragment = replies[0]
    assert fragment.get("merged") is True
    assert not fragment.keys() & {"card", "scenario", "your_view", "confirm_on_screen"}
    assert [q.outcome for q in c.questions] == ["merged", "answered_spoken"]


# ================================================================== browser (Chromium)
UI_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.setContent('<html><body><div data-lucy-talk-w="w1"></div></body></html>');
  await p.evaluate(() => { window.__drawn = [];
    window.dash_clientside = { set_props: (id, v) => window.__drawn.push(v.data) }; });
  await p.addScriptTag({ content: SRC });
  const out = await p.evaluate(() => {
    const U = window.diski9LucyTalk.ui, r = {};
    r.holding = U.orbFor('listening', 'holding');
    r.holdingLabel = U.labels[r.holding];
    r.stopWins = U.orbFor('listening', 'paused_stop');
    U.show({state: 'paused', reason: 'paused_idle', message: 'Talk switched off'});
    r.pausedIdle = U.orbFor('paused', 'paused');
    U.show({state: 'paused', reason: 'idle'});
    r.idle = U.orbFor('paused', 'paused');
    U.show({state: 'paused', reason: 'not_authorised'});
    r.unauthorised = U.orbFor('paused', 'paused');  // still "unavailable"
    U.deliver(JSON.stringify({channel: 'voice', status: 'failed', superseded: true, merged: true, turn: 1}));
    r.afterMerged = window.__drawn.length;
    U.deliver(JSON.stringify({channel: 'voice', status: 'refused', reason: 'budget', merged: true, turn: 2, text: 'x'}));
    r.afterRefused = window.__drawn.length;
    U.deliver(JSON.stringify({channel: 'voice', status: 'failed', superseded: true, turn: 3}));
    r.afterSuperseded = window.__drawn.length;
    // a withdrawal (invalidating) notice and the merged audit notice are always drawn
    U.deliver(JSON.stringify({channel: 'voice', status: 'notice', turn: 4,
                              text: 'That earlier suggestion no longer applies.'}));
    r.afterNotice = window.__drawn.length;
    U.deliver(JSON.stringify({channel: 'voice', status: 'refused', reason: 'insufficient',
                              merged: true, superseded: true, turn: 5, text: 'y'}));
    r.afterMaterial = window.__drawn.length;
    return r;
  });
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})();
"""


def test_browser_states_labels_and_merged_redraw():
    from tests.test_cp96d_lucy_ui import _node

    src = Path(V.__file__).resolve().parents[1] / "app" / "lucy_static" / "lucy_talk.js"
    out = _node(UI_JS, f"const SRC = {json.dumps(src.read_text())};\n")
    assert out["errors"] == []
    assert out["holding"] == "holding" and out["holdingLabel"] == "Still listening"
    assert out["stopWins"] == "paused-stop"
    assert out["pausedIdle"] == "off" and out["idle"] == "off"
    assert out["unauthorised"] == "unavailable"  # other stops keep their meaning
    assert out["afterMerged"] == 0  # a merged fragment's reply is not redrawn
    assert out["afterRefused"] == 1  # a refusal is always shown
    assert out["afterSuperseded"] == 2  # an ordinary superseded reply still redraws
    assert out["afterNotice"] == 3  # notices are never filtered as merged
    assert out["afterMaterial"] == 4  # a financial refusal shows even when merged


def test_the_orb_css_covers_the_new_states_and_reduced_motion():
    css = (Path(V.__file__).resolve().parents[1] / "app" / "assets" / "style.css").read_text()
    assert '.lucy-orb[data-state="holding"]' in css and '.lucy-orb[data-state="off"]' in css
    assert ".lucy-orb[data-state] .lucy-orb-core, .lucy-orb[data-state] .lucy-orb-ring" in css


# ================================================================== real SDK
def test_real_sdk_premature_commit_shows_holding_once_then_answers():
    pytest.importorskip("livekit.agents")
    from diski9.lucy import sdk_compat

    if not sdk_compat.supported():
        pytest.skip("the harness checks the pinned LiveKit Agents version")
    from tests import lucy_sdk_harness as H
    from tests.test_cp98wpb_sdk import speech

    async def go():
        h = await H.build(bridge=H.FakeBridge(think_s=1.0, answer_chars=200))
        await asyncio.sleep(0.3)
        try:
            await speech(h.mic, 3.0, [(0.8, "What about Newcastle"), (2.6, "and their form")])
            await asyncio.sleep(5.0)
        finally:
            await h.close()
        return h

    h = asyncio.run(go())
    details = [s.get("detail") for s in h.states if s.get("detail")]
    assert details.count("holding") == 1 and h.bridge.calls == 1
    i = details.index("holding")
    assert details[i + 1] in ("thinking", "checking", "speaking", "preparing_voice")


def _sdk():
    pytest.importorskip("livekit.agents")
    from diski9.lucy import sdk_compat

    if not sdk_compat.supported():
        pytest.skip("the harness checks the pinned LiveKit Agents version")
    from tests import lucy_sdk_harness as H

    return H


def test_real_sdk_an_update_waits_for_the_final_and_never_touches_the_turn():
    """VAD reports the owner quiet before the recogniser's final arrives (as with
    Deepgram). The old code reconnected at that moment - the final still in flight on the
    old connection would have been lost. Now the update waits for the final and the settle
    period, the question is answered once and in full, and the update dispatches nothing."""
    H = _sdk()
    import time

    async def go():
        h = await H.build(bridge=H.FakeBridge(think_s=0.5, answer_chars=120))
        applied: list[float] = []
        h.session.stt.update_options = lambda **kw: applied.append(time.monotonic())
        u = VW.wire_keyterms(h.session, h.controller, K.keyterms_for(None), h.log.event)
        finals: list[float] = []
        h.session.on("user_input_transcribed",
                     lambda ev: ev.is_final and finals.append(time.monotonic()))  # fmt: skip
        await asyncio.sleep(0.3)
        try:
            talking = asyncio.ensure_future(
                h.mic.say("What does Power say about Leeds and Fulham", 1.0, final_delay=0.6)
            )
            await asyncio.sleep(0.3)
            u.want(K.keyterms_for(MATCH), u.ticket())  # the owner changes match mid-question
            for _ in range(40):  # the worker's tick (faster here)
                await asyncio.sleep(0.1)
                u.try_apply()
            await talking
        finally:
            await h.close()
        return h, applied, finals, u

    h, applied, finals, u = asyncio.run(go())
    assert len(applied) == 1 and finals and applied[0] >= finals[-1] + VW.KEYTERM_SETTLE_S - 0.2
    assert h.bridge.calls == 1 and len(h.bridge.turns) == 1
    assert h.bridge.turns[0].text == "What does Power say about Leeds and Fulham"
    assert u.current == K.keyterms_for(MATCH)


@pytest.mark.parametrize("err_type, reason", [("stt_error", "recognition_failed"),
                                              ("tts_error", "session_failed")])  # fmt: skip
def test_real_sdk_an_unrecoverable_provider_failure_stops_talk_explicitly(err_type, reason):
    """A recogniser that cannot reconnect ends LiveKit's session; Talk must not go on
    showing "Listening" with nothing listening."""
    H = _sdk()
    from livekit.agents.voice.events import CloseEvent, CloseReason

    async def go():
        h = await H.build()
        await asyncio.sleep(0.2)
        try:
            err = NS(type=err_type, recoverable=False)
            h.session.emit("close", CloseEvent.model_construct(error=err, reason=CloseReason.ERROR))
            await asyncio.sleep(0.2)
        finally:
            await h.close()
        return h

    h = asyncio.run(go())
    last = [s for s in h.states if s.get("reason")][-1]
    assert last["state"] == "paused" and last["reason"] == reason
    assert last["message"] == V_CONFIG.message(reason) and "Chat still works" in last["message"]
    assert h.controller.mode == "chat"


def test_real_sdk_an_ordinary_close_is_left_to_the_end_path():
    H = _sdk()
    from livekit.agents.voice.events import CloseEvent, CloseReason

    async def go():
        h = await H.build()
        await asyncio.sleep(0.2)
        try:
            h.session.emit("close", CloseEvent(reason=CloseReason.USER_INITIATED))
            await asyncio.sleep(0.2)
            mode = h.controller.mode
        finally:
            await h.close()
        return mode

    assert asyncio.run(go()) == "talk"


def test_the_failure_reasons_are_declared_and_worded():
    for r in ("recognition_failed", "session_failed"):
        assert r in T.REASONS and r in V_CONFIG.MESSAGES
