"""CP9.8 Stage B correction B2 (temporary until Stage D): a reassessment drafted from a
SPOKEN request never starts by itself - it waits for an on-screen click. Typed requests keep
the accepted R5 behaviour. Lucy's conversation is not restricted: only the separate paid
reassessment operation needs the click."""

from __future__ import annotations

import asyncio

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy import confirm
from diski9.lucy import voice as V
from diski9.lucy.demo import build_demo_service, demo_owner

from . import demo_store as D

DRAFT = {"run_id": "run-1", "point": "Newcastle's press", "slot": "away_xg", "value": "1.10"}


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp98b_b2") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def token(spoken, act="challenge"):
    kw = {"draft": DRAFT} if act == "challenge" else {"argument_id": "a1"}
    return confirm.mint(act=act, user_id=demo_owner().user_id, fixture_id=D.MAIN, reply_seq=4,
                        run_id="run-1", nonce=f"n-{act}-{spoken}", spoken=spoken, **kw)  # fmt: skip


def test_the_spoken_marker_is_signed_and_only_for_paid_reassessment_actions():
    c = confirm.verify(token(True), user_id=demo_owner().user_id)
    assert c["sp"] == 1
    assert "sp" not in confirm.verify(token(False), user_id=demo_owner().user_id)
    with pytest.raises(ValueError):
        confirm.mint(act="agree", user_id="u", fixture_id=1, reply_seq=1, run_id="r",
                     spoken=True)  # fmt: skip
    # stripping the marker from a spoken token breaks its signature
    import base64
    import json

    body, sig = token(True).split(".")
    raw = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    raw.pop("sp")
    forged = base64.urlsafe_b64encode(confirm.canonical(raw).encode()).rstrip(b"=").decode()
    with pytest.raises(confirm.TokenInvalid):
        confirm.verify(forged + "." + sig, user_id=demo_owner().user_id)


@pytest.mark.parametrize("act", ["challenge", "retry"])
def test_a_spoken_card_is_kept_for_a_click_and_a_typed_one_starts_as_before(store, act):
    svc = build_demo_service(store, lambda: D.NOW)
    started = []
    svc.run_action = lambda tok, bound=None: started.append(tok)
    spoken, typed = token(True, act), token(False, act)
    assert svc.accept_card(spoken, D.MAIN) is True
    assert started == []  # never started by the server
    s = svc.open()
    assert spoken in s.cards.get((D.MAIN, 4), [])  # shown as a card to confirm
    assert svc.accept_card(typed, D.MAIN) is True
    assert started == [typed]  # typed: the accepted R5 behaviour


def test_the_real_handler_marks_drafts_from_spoken_turns_only(store, monkeypatch):
    from diski9.lucy import worker as Wk
    from diski9.lucy.demo import demo_runtime, ticking
    from diski9.lucy.engine import SPOKEN_MARK, TurnResult
    from diski9.lucy.history import InMemoryConversationStore
    from diski9.lucy.model import ScriptedModel
    from diski9.lucy.sessions import SessionStore
    from diski9.lucy.web import signed_metadata

    class Drafts:
        def __init__(self, *a, **k):
            self.draft, self.retry = dict(DRAFT), None

    monkeypatch.setattr(Wk, "DraftCollector", Drafts)
    monkeypatch.setattr(Wk, "run_turn", lambda *a, **k: TurnResult("completed", reply="ok",
                                                                  lookup_id="l"))  # fmt: skip
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    h = Wk.TextHandler(rt, ScriptedModel([]), store,
                       sessions=SessionStore(clock, history=InMemoryConversationStore(clock)),
                       desk=object(), judge=object())  # fmt: skip
    h._research = lambda owner, principal: lambda fid: {"available": True, "discussion": {}}
    monkeypatch.setattr(h.sessions, "persist", lambda s, f, new: [3, 4])
    m = signed_metadata(demo_owner().user_id, "sid", "lucy")
    typed = h.on_text(m, "Please reconsider Newcastle.", fixture_id=D.MAIN)
    spoken = h.on_text(m, "Please reconsider Newcastle.", fixture_id=D.MAIN,
                       owner_marks=(SPOKEN_MARK,))  # fmt: skip
    assert "sp" not in confirm.verify(typed.card, user_id=demo_owner().user_id)
    assert confirm.verify(spoken.card, user_id=demo_owner().user_id)["sp"] == 1


def test_lucy_says_the_reassessment_needs_confirming_on_screen():
    from .test_cp98b_voice_controller import Script, collect, controller, settle

    async def go():
        c, h, room, *_ = controller(Script(reply="Fair point. I'd reconsider that.",
                                           card="signed-card"))  # fmt: skip
        await c.set_mode("talk")
        out = await collect(c.respond("I think Newcastle deserve more."))
        await settle()
        return out, room

    out, room = asyncio.run(go())
    assert "".join(out).strip().endswith(V.CONFIRM_ON_SCREEN)
    assert room.sent[-1][1]["confirm_on_screen"] is True
