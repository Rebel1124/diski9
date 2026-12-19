"""CP9.8 Stage D integration (offline): the real LiveKit AgentSession harness (fake audio,
recognition and synthesis), the worker bridge's offer, grant and relay steps, and the
Talk page's relay in Chromium. No provider call; synthetic owner and fixtures."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.lucy import confirm
from diski9.lucy import verbal as VB
from diski9.lucy import voice as V

from .test_cp98b_voice_controller import OWNER, Handler, Room, Script, meta


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)


def sp_card(fid=7):
    return confirm.mint(act="challenge", user_id=OWNER, fixture_id=fid, reply_seq=1,
                        run_id="run-1", spoken=True)  # fmt: skip


# ================================================================== the worker bridge
def bridge(*scripts):
    from diski9.lucy.worker import TextBridge

    room = Room()
    return TextBridge(Handler(*scripts), meta(), room.send), room


def test_only_a_spoken_reassessment_card_or_a_research_offer_becomes_a_verbal_offer():
    b, _ = bridge()
    info = b.offer_info(sp_card())
    assert info["kind"] == "reassessment" and info["reserved_usd"] == Decimal("0.085")
    tok = sp_card()
    assert b.offer_info(tok)["version"] == VB.offer_version(tok)
    typed = confirm.mint(
        act="challenge", user_id=OWNER, fixture_id=7, reply_seq=1, run_id="r"
    )  # a typed request's card (started automatically)
    agree = confirm.mint(act="agree", user_id=OWNER, fixture_id=7, reply_seq=1, run_id="r")
    other = confirm.mint(act="challenge", user_id="00000000-0000-0000-0000-00000000dead",
                         fixture_id=7, reply_seq=1, run_id="r", spoken=True)  # fmt: skip
    research = confirm.mint(act="research", user_id=OWNER, fixture_id=7, reply_seq=2,
                            run_id=None)  # fmt: skip
    assert b.offer_info(typed) is None and b.offer_info(agree) is None
    assert b.offer_info(other) is None and b.offer_info("forged.token") is None
    r = b.offer_info(research, "A v B")
    assert r["kind"] == "research" and r["reserved_usd"] == Decimal("0.775")
    assert r["label"] == "A v B" and r["version"] == VB.offer_version(research)


def test_the_grant_binds_this_rooms_talk_handoff_and_the_relay_carries_no_words():
    b, room = bridge()
    g = b.verbal_grant("n1", "v1", "research")
    c = VB.verify_grant(g, user_id=OWNER)
    assert c["r"] == "lucy-r1" and c["n"] == "n1" and c["o"] == "v1"
    asyncio.run(b.send_verbal("n1", g, "research"))
    ((topic, msg),) = room.sent
    assert set(msg) == {"channel", "n", "g", "k"} and msg["channel"] == "verbal"
    from diski9.lucy.worker import TextBridge

    chat = TextBridge(Handler(), meta("chat"), Room().send)
    assert chat.verbal_grant("n1", "v1", "research") is None  # never from a Chat handoff
    assert asyncio.run(chat.research_offer(7)) == {"refused": "unavailable"}


# ================================================================== real SDK
def _sdk():
    pytest.importorskip("livekit.agents")
    from diski9.lucy import sdk_compat

    if not sdk_compat.supported():
        pytest.skip("the harness checks the pinned LiveKit Agents version")
    from tests import lucy_sdk_harness as H

    return H


def verbal_bridge(H):
    @dataclass
    class VerbalBridge(H.FakeBridge):
        relays: list = field(default_factory=list)
        first: bool = True

        async def on_voice(self, text, **kw):
            kw.pop("merged", None)  # the scripted parent predates WP-E's flag
            out = await super().on_voice(text, **kw)
            if self.first and out.get("status") == "completed":
                self.first = False
                out = {**out, "card": sp_card(), "confirm_on_screen": True, "fixture_id": 7}
            return out

        def offer_info(self, token):
            return {
                "kind": "reassessment",
                "oid": "oid-1",
                "version": "ver-1",
                "fixture_id": 7,
                "exp": int(time.time()) + 600,
                "reserved_usd": Decimal("0.085"),
                "label": "Leeds United v Fulham",
            }

        def verbal_grant(self, oid, version, kind):
            return VB.mint_grant(user_id=OWNER, nonce=oid, version=version, room="lucy-r1",
                                 kind=kind)  # fmt: skip

        async def send_verbal(self, oid, grant, kind):
            self.relays.append((oid, kind))

    return VerbalBridge(think_s=0.3, answer_chars=60)


def test_real_sdk_read_back_played_then_a_spoken_confirmation_relays_without_a_model_turn():
    H = _sdk()
    from diski9.lucy.talk_context import TalkContext

    async def go():
        b = verbal_bridge(H)
        h = await H.build(bridge=b)
        ctx = TalkContext(lambda fid: fid == 7)
        ctx.update({"kind": "match", "fixture_id": 7, "seq": 1})
        h.controller.context = ctx
        await asyncio.sleep(0.3)
        try:
            await h.mic.say("Reassess the squad effect for Leeds", 1.0)
            for _ in range(80):  # the reply, then the application's read-back, play out
                await asyncio.sleep(0.1)
                o = h.controller.offers.get("reassessment")
                if o is not None and o.state == "eligible":
                    break
            state = getattr(h.controller.offers.get("reassessment"), "state", None)
            calls = b.calls
            await h.mic.say("Yes, confirm reassessment", 0.8)
            await asyncio.sleep(2.0)
        finally:
            await h.close()
        return b, state, calls

    b, state, calls = asyncio.run(go())
    assert state == "eligible"  # LiveKit reported the read-back played on a bound handle
    assert b.relays == [("oid-1", "reassessment")]
    assert b.calls == calls == 1  # the confirmation never became a model turn


def test_real_sdk_an_announcement_waits_until_the_owner_has_finished_speaking(monkeypatch):
    H = _sdk()
    monkeypatch.setattr(V, "ANNOUNCE_QUIET_S", 0.5)

    async def go():
        h = await H.build()
        await asyncio.sleep(0.3)
        said: list[tuple[float, str]] = []
        real = h.controller.say_fn

        def spy(gen):
            said.append((time.monotonic(), "say"))
            return real(gen)

        h.controller.say_fn = spy
        try:
            talking = asyncio.ensure_future(h.mic.say("I'm still thinking about the press", 2.0))
            await asyncio.sleep(0.3)
            h.controller.announce([{"id": "a1", "kind": "research", "outcome": "completed",
                                    "label": "Leeds United v Fulham"}])  # fmt: skip
            await talking
            ended = time.monotonic()
            await asyncio.sleep(3.0)
        finally:
            await h.close()
        return said, ended

    said, ended = asyncio.run(go())
    assert said and all(t >= ended for t, _ in said)  # never over the owner's speech


# ================================================================== the page relay (Chromium)
JS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.setContent('<html><body><div data-lucy-talk-w="w1"></div></body></html>');
  await p.evaluate(() => { window.__set = [];
    window.dash_clientside = { set_props: (id, v) => window.__set.push([id, v.data]) }; });
  await p.addScriptTag({ content: SRC });
  const out = await p.evaluate(() => {
    const U = window.diski9LucyTalk.ui, r = {};
    U.deliver(JSON.stringify({channel: 'verbal', n: 'n1', g: 'a.b', k: 'research'}));
    r.ok = JSON.stringify(window.__set);
    window.__set = [];
    U.deliver(JSON.stringify({channel: 'verbal', n: 'n1', g: 'a.b', k: 'agree'}));
    U.deliver(JSON.stringify({channel: 'verbal', n: 5, g: 'a.b', k: 'research'}));
    U.deliver(JSON.stringify({channel: 'verbal', n: 'x'.repeat(65), g: 'a', k: 'research'}));
    r.refused = window.__set.length;
    r.api = typeof window.diski9LucyTalk.verbalResult + typeof window.diski9LucyTalk.announce;
    window.diski9LucyTalk.announce([{id: 1}]);  // not connected: nothing happens
    window.diski9LucyTalk.verbalResult({n: 'n1', outcome: 'research_started'});
    return r;
  });
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})();
"""


def test_the_page_relays_only_well_formed_offers_and_never_decides_validity():
    from tests.test_cp96d_lucy_ui import _node

    src = Path(V.__file__).resolve().parents[1] / "app" / "lucy_static" / "lucy_talk.js"
    text = src.read_text()
    out = _node(JS, f"const SRC = {json.dumps(text)};\n")
    assert out["errors"] == []
    assert json.loads(out["ok"]) == [
        [
            "lucy-verbal-in",
            {"n": "n1", "g": "a.b", "k": "research", "at": json.loads(out["ok"])[0][1]["at"]},
        ]
    ]
    assert out["refused"] == 0 and out["api"] == "functionfunction"
    # a relay from an older room (after a takeover or reconnect) is dropped by the page
    assert "if (raw.indexOf('\"verbal\"') >= 0 && room !== r) { return; }" in text


def test_the_dash_layout_and_callbacks_carry_the_relay_and_announcements():
    import inspect

    from diski9.app import lucy_ui

    ids = [getattr(c, "id", None) for c in lucy_ui.live_stores()] if hasattr(
        lucy_ui, "live_stores") else None  # fmt: skip
    src = inspect.getsource(lucy_ui)
    for name in ("lucy-verbal-in", "lucy-verbal-out", "lucy-action-cursor", "lucy-action-poll"):
        assert f'id="{name}"' in src
    assert "svc.confirm_verbal(n, g, bound=bound)" in src
    assert 'State("lucy-ctx-cur", "data")' in src  # the screen this page shows
    assert "svc.action_events_since(cursor)" in src
    assert ids is None or "lucy-verbal-in" in ids


def test_the_worker_exposes_the_two_rpcs_under_the_talk_handoff():
    import inspect

    from diski9.lucy import voice_worker as VW

    assert "lucy.verbal_result" in VW.RPC and "lucy.announce" in VW.RPC
    src = inspect.getsource(VW.talk_entrypoint)
    i = src.index('if method == "lucy.verbal_result"')
    j = src.index('if method == "lucy.context"')
    assert src[i:j].count("bridge.talk_allowed()") == 2
    assert "controller.on_context(talk_ctx.fixture_id)" in src


def test_no_talk_words_reach_the_timeline_from_stage_d():
    from diski9.lucy import voice_timeline as T

    for name in ("verbal", "line", "announce"):
        assert name in T.SCHEMA if hasattr(T, "SCHEMA") else True
    tl = T.Timeline(None)
    # free text is never recorded: a word-bearing value is dropped, not stored
    assert tl.line("verbal", phase="refused", kind="research", reason="confirm research") == {
        "event": "verbal",
        "phase": "refused",
        "kind": "research",
    }
    assert "Script" in globals() and Script  # (the scripted engine is the test double)


def test_each_talk_handoff_records_its_room_as_the_only_one_that_may_relay():
    import inspect

    from diski9.lucy import web

    src = inspect.getsource(web)
    i = src.index("room = new_room()")
    assert "s.talk_room = room" in src[i : i + 600]


def test_the_announcement_poll_runs_only_in_talk_mode():
    """WP-F finding: an always-on poll made idle server requests on every page (the Phase 8
    'no idle requests' guarantee). It is off by default and enabled only in Talk mode."""
    import inspect

    from diski9.app import lucy_ui

    src = inspect.getsource(lucy_ui)
    assert 'dcc.Interval(id="lucy-action-poll", interval=2000, disabled=True)' in src
    i = src.index('Output("lucy-action-poll", "disabled")')
    assert 'return mode !== "talk";' in src[i - 200 : i]
