"""CP9.7 Stage 4C: the S3b hypothetical-comparison failure (R-4C-5) and its corrections.

Live evidence (readiness record §21.1e): a portfolio_snapshot, a resolve_fixture that found
no team ("Coventry City" for a stored "Coventry"), a second resolve_fixture and a
successful portfolio_what_if used all four model calls, so no call was left for the reply.

Corrections tested here (no provider is contacted; the real engine, Responses adapter,
registry, instructions and reservation are used):

* package B - the turn's last permitted call is sent with ``tool_choice: none`` and a
  closing note, with the same instructions and tools (the cached prefix is unchanged);
  a tool requested on that call is never run;
* package A - a club suffix ("Coventry City") resolves to the stored short name; the
  comparison may name the replaced selection's own match without a fixture lookup;
  the guidance and the tool description put the snapshot and the match in context first.

The limits are unchanged: four model calls, six tool calls, 64,000 input tokens.
"""

from __future__ import annotations

import json

from diski9.football_tools.resolve import Team, match_team
from diski9.lucy import assistant, registry
from diski9.lucy import engine as eng

from . import test_cp97_stage4a_turn_capacity as cap
from .test_cp97_stage4a_turn_capacity import store, world  # noqa: F401 - fixtures


class Recording(cap.Provider):
    """The Stage 4A provider, keeping every payload the adapter built."""

    def __call__(self, payload):
        self.payloads = [*getattr(self, "payloads", []), payload]
        return super().__call__(payload)


def resolve(query):
    return ("resolve_fixture", {"query": query})


def test_limits_are_unchanged():
    assert (eng.MAX_MODEL_CALLS, eng.MAX_TOOL_CALLS) == (4, 6)
    # CP9.8 Stage B: input 64,000 -> 108,000 (owner decision); other limits unchanged
    assert eng.TURN_RESERVATION == {"openai_input": 108_000, "openai_output": 2_400}


def test_s3b_sequence_now_ends_with_a_reply_from_the_final_call(store, world):  # noqa: F811
    """The live S3b order of tools. The fourth call is the reply-only call: the model is
    told no tool may be used and answers from what it has, instead of a turn failure."""
    reply = ("I couldn't finish that comparison in this reply: I read your portfolio and "
             "found the match, but the comparison itself hasn't run yet.")  # fmt: skip
    p = Recording([cap.snapshot()], [resolve("Coventry City v Bournemouth")],
                  [resolve("Bournemouth v Coventry")], reply)  # fmt: skip
    res, rows = cap.turn(store, world, p, history=True,
                         question="What if I took Bournemouth to win instead of BTTS?")  # fmt: skip
    assert res.status == "completed", (res.reason, res.detail)
    assert res.model_calls == 4 and res.reply == reply
    first, *_, last = p.payloads
    assert last["tool_choice"] == "none"
    assert all("tool_choice" not in x for x in p.payloads[:-1])
    # the cached prefix is unchanged: the same instructions and tools on every call
    assert all(x["instructions"] == first["instructions"] for x in p.payloads)
    assert all(x["tools"] == first["tools"] for x in p.payloads)
    assert last["input"][-1] == eng.FINAL_CALL_NOTE
    assert all(eng.FINAL_CALL_NOTE not in x["input"] for x in p.payloads[:-1])
    assert "never give figures you did not receive" in eng.FINAL_CALL_NOTE["content"]
    assert "same question again" in eng.FINAL_CALL_NOTE["content"]
    cap._check_settlement(res, rows)


def test_two_comparisons_still_fit_with_the_reply_on_the_final_call(store, world):  # noqa: F811
    p = Recording([cap.snapshot()], [cap.what_if(world, 1)], [cap.what_if(world, 2)],
                  "Both compared.")  # fmt: skip
    res, rows = cap.turn(store, world, p, question="Compare swapping my second, then my third.")
    assert res.status == "completed" and res.model_calls == 4
    assert p.payloads[-1]["tool_choice"] == "none"
    cap._check_settlement(res, rows)


def test_a_tool_requested_on_the_final_call_is_never_run(store, world):  # noqa: F811
    """A provider that ignored tool_choice: the requested tool does not run and the turn
    ends at the limit, settled on reported usage (nothing extra is executed or charged)."""
    ran = []

    class Tools(cap._Tools):
        def portfolio_what_if(self, round_code, **kw):
            ran.append(kw)
            return super().portfolio_what_if(round_code, **kw)

    p = Recording([cap.snapshot()], [resolve("a")], [resolve("b")], [cap.what_if(world, 1)])
    repo_res = _turn_with(store, world, p, Tools(world))
    res, rows = repo_res
    assert res.status == "failed" and res.reason == "turn_limit"
    assert res.detail == "turn_limit:final_call_tool_request"
    assert ran == []
    cap._check_settlement(res, rows)


def _turn_with(store, st, provider, tools):  # noqa: F811
    from diski9.lucy.demo import demo_owner, demo_runtime
    from diski9.lucy.model import OpenAIConversationModel
    from diski9.lucy.service import LucyService
    from diski9.match_research.lifecycle import InMemoryRepository

    from . import demo_store as D

    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    svc = LucyService(store=store, runtime=rt, model=OpenAIConversationModel(provider.client()),
                      principal=lambda: demo_owner(D.NOW))  # fmt: skip
    _, owner = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    res = eng.run_turn(rt, owner, s, "Compare it.", model=svc.model, store=store,
                       research=lambda fid: None, owner_tools=tools,
                       drafts=lambda *a: {}, scenarios=lambda *a: {},
                       fact_check=lambda a: {}, your_view=lambda *a: {})  # fmt: skip
    return res, [r for r in repo.ledger if r["operation"] == "lookup"]


def test_the_preferred_path_is_three_calls(store, world):  # noqa: F811
    p = Recording([cap.snapshot()], [cap.what_if(world, 1)], "Here is the comparison.")
    res, _ = cap.turn(store, world, p, history=True, question="What if I swapped my second?")
    assert res.status == "completed" and res.model_calls == 3
    assert all("tool_choice" not in x for x in p.payloads)  # the reply came before the last


# ------------------------------------------------------------------ package A
def test_club_suffixes_resolve_to_the_stored_short_name():
    u = {1: Team(1, "Coventry", None), 2: Team(2, "Manchester City", None),
         3: Team(3, "Manchester United", None), 4: Team(4, "Hull City", None),
         5: Team(5, "Leeds", None)}  # fmt: skip
    assert match_team("Coventry City", u)[:2] == ("exact", [u[1]])
    assert match_team("Leeds United", u)[:2] == ("exact", [u[5]])
    assert match_team("Hull City", u)[:2] == ("exact", [u[4]])  # its own full name
    assert match_team("Manchester City", u)[:2] == ("exact", [u[2]])
    assert match_team("Manchester", u)[0] == "ambiguous"  # unchanged
    assert match_team("City", u)[0] == "ambiguous"  # a suffix alone never resolves
    assert match_team("Coventry Rovers Athletic", u)[:2] == ("exact", [u[1]])
    assert match_team("Coventry Spartans", u)[0] == "none"  # not a club suffix


def test_a_suffix_never_picks_between_two_teams():
    u = {1: Team(1, "Bristol", None), 2: Team(2, "Bristol Rovers", None)}
    assert match_team("Bristol Rovers", u)[:2] == ("exact", [u[2]])  # exact name first
    v = {1: Team(1, "Sheffield", None), 2: Team(2, "Sheffield Wednesday", None)}
    assert match_team("Sheffield City", v)[:2] == ("exact", [v[1]])


def test_comparison_tool_accepts_the_replaced_selections_own_match():
    schema = registry._what_if_schema()["properties"]
    assert schema["fixture_id_1"]["type"] == ["integer", "string", "null"]  # Stage 4F names
    seen = []

    class OT:
        def portfolio_what_if(self, code, **kw):
            seen.append(kw["replacements"])
            from diski9.football_tools import envelope as env

            return env.ok({"status": "invalid", "issues": [], "snapshot": {"fingerprint": "f"}})

    def run(a):  # a fresh turn's runner each time (two comparisons per reply)
        return registry._what_if_runner(OT())(a)

    base = {"round_code": None, "portfolio": "draft", "basis": "market", "replaced_1": "44|BTTS|BTTS_YES",
            "fixture_id_1": None, "market_1": "1X2", "outcome_1": "home",
            "replaced_2": None, "fixture_id_2": None, "market_2": None, "outcome_2": None,
            "snapshot_fingerprint": None}  # fmt: skip
    run(base)
    assert seen[-1] == [("44|BTTS|BTTS_YES", None, "1X2", "home")]
    run(base | {"replaced_2": "55|1X2|DRAW", "market_2": "BTTS", "outcome_2": "yes"})
    assert seen[-1][1] == ("55|1X2|DRAW", None, "BTTS", "yes")
    bad = run(base | {"replaced_2": "55|1X2|DRAW", "market_2": None, "outcome_2": "yes"})
    assert bad["reason"] == "invalid_arguments"
    bad = run(base | {"fixture_id_2": 7})  # a match without a position
    assert bad["reason"] == "invalid_arguments"


def test_guidance_puts_the_snapshot_and_context_before_a_lookup():
    for text in (assistant.WHAT_IF_RULES, registry.PORTFOLIO_WHAT_IF_DESCRIPTION):
        flat = " ".join(text.split())
        # Stage 4F (C1) supersedes: no lookup at all - the tool finds both in the edition
        assert "found in the compared edition" in flat or "no snapshot or lookup first" \
            in flat  # fmt: skip
    assert "a snapshot row or resolve_fixture" not in assistant.WHAT_IF_RULES


def test_final_note_is_json_safe():
    json.dumps(eng.FINAL_CALL_NOTE)


# ------------------------------------------------------------------ package E (server side)
def _bridge(store, monkeypatch, texts, delay=0.0):  # noqa: F811
    import time

    from diski9.lucy.history import InMemoryConversationStore
    from diski9.lucy.worker import TextBridge

    from . import test_cp96f_worker as W

    monkeypatch.setenv("LUCY_SESSION_SECRET", W.SECRET)
    h = W.handler(store, texts, InMemoryConversationStore(lambda: cap.D.NOW))
    real = h.on_text

    def slow(*a, **k):
        time.sleep(delay)
        return real(*a, **k)

    h.on_text = slow
    room = W.Room()
    return TextBridge(h, W.meta(), room.send), h, room


def _msg(text, rid, fid=None):
    return json.dumps({"text": text, "fixture_id": fid or cap.D.MAIN, "rid": rid})


def test_a_repeated_request_id_is_never_answered_twice(store, monkeypatch):  # noqa: F811
    import asyncio

    from diski9.lucy.demo import demo_owner

    bridge, h, room = _bridge(store, monkeypatch, ["First answer.", "Second answer."])
    me = demo_owner().user_id
    first = asyncio.run(bridge.on_message(me, _msg("Who wins?", "r1")))
    again = asyncio.run(bridge.on_message(me, _msg("Who wins?", "r1")))
    assert first["status"] == "completed"
    assert again["status"] == "refused" and again["reason"] == "duplicate"
    assert len(h.model.calls) == 1  # no second turn, nothing charged


def test_the_same_text_while_it_is_being_answered_is_not_run(store, monkeypatch):  # noqa: F811
    """The S3b duplicate: the same question 8 s later, while the first was in flight."""
    import asyncio

    from diski9.lucy.demo import demo_owner

    bridge, h, room = _bridge(store, monkeypatch, ["The answer.", "Unused."], delay=0.5)
    me = demo_owner().user_id

    async def both():
        a = asyncio.create_task(bridge.on_message(me, _msg("Confirm what we saved?", "r1")))
        await asyncio.sleep(0.1)
        b = await bridge.on_message(me, _msg("  confirm what WE saved? ", "r2"))
        return await a, b

    first, second = asyncio.run(both())
    assert first["status"] == "completed" and first["text"] == "The answer."
    assert second["reason"] == "duplicate" and second["rid"] == "r2"
    assert len(h.model.calls) == 1


def test_a_different_question_in_flight_and_a_later_repeat_both_run(store, monkeypatch):  # noqa: F811
    import asyncio

    from diski9.lucy.demo import demo_owner

    bridge, h, room = _bridge(store, monkeypatch, ["One.", "Two.", "Three."], delay=0.3)
    me = demo_owner().user_id

    async def flow():
        a = asyncio.create_task(bridge.on_message(me, _msg("Who wins?", "r1")))
        await asyncio.sleep(0.05)
        b = await bridge.on_message(me, _msg("And the draw?", "r2"))  # queued, then runs
        await a
        c = await bridge.on_message(me, _msg("Who wins?", "r3"))  # a legitimate repeat
        return (await a), b, c

    a, b, c = asyncio.run(flow())
    assert [x["status"] for x in (a, b, c)] == ["completed"] * 3
    assert len(h.model.calls) == 3


def test_the_page_keeps_the_original_thinking_for_a_duplicate_refusal():
    import inspect

    from diski9.app import lucy_ui

    src = inspect.getsource(lucy_ui.register)
    assert 'reply.get("reason") == "duplicate"' in src
    assert "const busy = (transcripts || [])" in lucy_ui.SEND_JS


# ------------------------------------------------------------------ G / H (R-4C-2, R-4C-3)
def test_rejections_are_classified_by_code_only():
    from diski9.lucy import collaboration as co
    from diski9.match_research import scenario as sc

    class R:
        def __init__(self, code):
            self.code = code

    safe = co.rejection(
        sc.JudgementRejected([R("aggregate_substantial"), R("inference_without_premises")])
    )
    assert safe == {
        "class": "safeguard",
        "codes": ["aggregate_substantial", "inference_without_premises"],
    }
    bad = co.rejection(sc.JudgementRejected([R("unknown_element"), R("aggregate_substantial")]))
    assert bad["class"] == "invalid_response"
    assert co.rejection(co.CollaborationError("thread moved"))["class"] == "conflict"
    assert co.rejection(KeyError("x")) == {"class": "defect", "codes": ["key_error"]}
    odd = co.rejection(sc.JudgementRejected([R("Free text; with spaces")]))
    assert odd["codes"] == ["unclassified"]  # never free text in a diagnostic
    marks = co.diagnostic_marks({"rejection": safe, "argument_id": "A2"})
    assert marks == (
        "diagnostic:safeguard:aggregate_substantial",
        "diagnostic:safeguard:inference_without_premises",
        "diagnostic:argument:A2",
    )
    assert co.diagnostic_marks({"outcome": "assessed"}) == ()


def test_failure_notices_speak_with_one_voice_and_never_invite_a_futile_repeat():
    from diski9.lucy import cards

    role, text, status = cards.result_turn({"outcome": "rejected", "charged_usd": "0.02"})
    assert (role, status) == ("notice", "failed")
    assert "Lucy's reassessment didn't pass the research checks" in text
    assert "my reassessment" not in text and "her reply" not in text
    assert "try again" not in text.lower() and "new evidence or new reasoning" in text
    _, t2, _ = cards.result_turn({"outcome": "failed", "reason": "timeout"})
    assert "Lucy's reassessment didn't complete (it took too long)" in t2
    assert "my reassessment" not in t2
    for reason in ("turn_limit", "incomplete"):
        msg = eng.MESSAGES[reason]
        assert "send it again" not in msg and "send your question again" not in msg
        assert "one part at a time" in msg


def test_notice_diagnostics_are_never_shown_or_sent_to_the_model():
    from diski9.app import lucy_ui
    from diski9.lucy.sessions import Turn

    t = Turn(
        "notice",
        "Your point is recorded.",
        None,
        ("diagnostic:safeguard:aggregate_substantial",),
        status="failed",
    )
    html_text = str(lucy_ui._bubble(t, "lw"))
    assert "diagnostic" not in html_text
    import inspect

    assert "t.text" in inspect.getsource(eng._items) and "checked" not in inspect.getsource(
        eng._items
    )
