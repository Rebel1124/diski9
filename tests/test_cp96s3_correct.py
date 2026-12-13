"""CP9.6 Stage 3 corrective checkpoint after the R1-R6 live session (13 Dec 2026).

1. R5 wording: Lucy's active instructions describe the automatic reassessment (no card,
   no further confirmation) and no longer tell her to mention a card.
2. Adding where nothing exists: a clear request for a value in an area where Lucy has no
   adjustment is a new effect (``add``), never a clarification turn; replacing an existing
   adjustment and genuine ambiguity are unchanged.
3. The silent send: a message the worker refuses before any turn (its signed handoff has
   lapsed) is answered without a turn or charge and is logged; the browser side is covered
   end to end in ``test_cp96s1_context.test_browser_live_client_recovers_and_reaches_the_worker``.
"""

from __future__ import annotations

import asyncio
import copy
import inspect
import json
import logging
import time

import pytest

from diski9.lucy import challenges as drafts
from diski9.lucy import registry, web
from diski9.lucy.assistant import LUCY
from diski9.lucy.demo import demo_runtime, ticking
from diski9.lucy.model import ModelStep, ScriptedModel
from diski9.lucy.sessions import SessionStore
from diski9.lucy.worker import TextBridge, TextHandler

from . import demo_store as D
from .test_cp96s1_session_boundary import OWNER_TEXT, SECRET
from .test_cp96s3 import _args, _view, assessments, researched


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.football_tools import FootballStore

    path = tmp_path_factory.mktemp("lucy_s3fix") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    return data, FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


# ------------------------------------------------------------------ 1. R5 wording
def test_instructions_describe_the_automatic_reassessment_without_a_card():
    text = LUCY.instructions
    assert "starts automatically after this reply" in text
    assert "no card or further confirmation" in text
    assert "confirming the card" not in text and "on a card" not in text
    assert "A repeated point with nothing new is not a new request" in text
    note = inspect.getsource(registry)
    assert "confirm it on a card" not in note and "starts automatically after your reply" in note
    # the tool says the reassessment runs automatically, and when to use 'add'
    assert "run automatically after your reply" in drafts.DESCRIPTION
    assert "If you have no adjustment on that area and side, use 'add'" in drafts.DESCRIPTION


# ------------------------------------------------------------------ 2. add vs replace
def test_a_clear_request_where_lucy_has_no_adjustment_is_a_new_effect(env):
    _, store = env
    _, v = _view(store)
    for value in ("-0.25", None):  # with and without a stated value
        out = drafts.validate(_args(side="away", value=value), v, fixture_id=D.MAIN,
                              numbers=True)  # fmt: skip
        assert out.problem is None and out.draft["semantics"] == "add"
        assert out.draft["current"] is None and out.draft["research_ref"] is None
    # stated as 'add' it is the same draft
    same = drafts.validate(_args(side="away", semantics="add"), v, fixture_id=D.MAIN,
                           numbers=True)  # fmt: skip
    conv = drafts.validate(_args(side="away"), v, fixture_id=D.MAIN, numbers=True)
    assert same.draft == conv.draft


def test_replacing_an_existing_adjustment_is_unchanged(env):
    _, store = env
    _, v = _view(store)
    out = drafts.validate(_args(), v, fixture_id=D.MAIN, numbers=True)
    assert out.draft["semantics"] == "replace" and out.draft["current"] == "-0.15"
    assert drafts.validate(_args(value="-0.15"), v, fixture_id=D.MAIN,
                           numbers=True).problem == "same_value"  # fmt: skip


def test_genuine_ambiguity_still_asks(env):
    _, store = env
    _, v = _view(store)
    v = copy.deepcopy(v)
    twin = next(f for f in v["factors"] if f["category"] == "squad" and f["side"] == "home")
    v["factors"].append({**twin, "ref": "categories.squad.effects[1]"})
    out = drafts.validate(_args(), v, fixture_id=D.MAIN, numbers=True)
    assert (out.draft, out.problem) == (None, "ambiguous_effect")
    assert "ask the owner which one they mean" in out.model_view()["message"]


def test_hypotheticals_and_bare_insistence_never_start_a_reassessment(env):
    svc = researched(env[1])
    before = assessments(svc)
    for text in ("What if Brookvale's squad adjustment were -0.30?",
                 "I still think you're wrong. I'm confident. Please change it."):  # fmt: skip
        _, r = svc.send(None, text, bound=svc.binding())
        assert r.status == "completed"
    assert assessments(svc) == before  # no paid reassessment from either


# ------------------------------------------------------------------ 3. silent send
def test_a_lapsed_handoff_is_refused_before_any_turn_and_logged(env, monkeypatch, caplog):
    _, store = env
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    clock = ticking(lambda: D.NOW)
    rt = demo_runtime(store, clock)
    model = ScriptedModel([ModelStep(text="should not be used", usage={})])
    h = TextHandler(rt, model, store, sessions=SessionStore(clock))
    lapsed = web.signed_metadata(OWNER_TEXT, "sid", "lucy", now=time.time() - 660)
    sent = []

    async def send(text, topic):
        sent.append(json.loads(text))

    with caplog.at_level(logging.WARNING, logger="diski9.lucy.worker"):
        asyncio.run(TextBridge(h, lapsed, send).on_message(
            OWNER_TEXT, json.dumps({"text": "And the draw?", "rid": "r-1"})))  # fmt: skip
    assert sent == [{"status": "refused", "reason": "not_authorised", "rid": "r-1",
                     "text": sent[0]["text"]}]  # fmt: skip
    assert "refused before any turn" in caplog.text
    assert "And the draw?" not in caplog.text  # no message text in the log
    # no turn: the model was never called, so no reservation or charge could follow
    assert model.calls == []


def test_live_client_marks_the_lapsed_handoff_and_never_retries():
    from pathlib import Path

    js = (Path(web.STATIC_DIR) / "lucy_live.js").read_text()
    assert 'msg.reason === "not_authorised"' in js and "drop(r)" in js
    assert 'stage: "expired", unsent: text' in js  # the typed message goes back
    assert "nothing was charged" in js and "send it again to reconnect" in js
    assert "retry" not in js.lower().replace("never retries", "").replace(
        "nothing is retried", "")  # fmt: skip
