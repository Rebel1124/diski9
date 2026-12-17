"""CP9.6-D: the Lucy core (``diski9.lucy``), offline with scripted models.

Covers the plan's CP9.6-D test list (§10): tool choice per research state, State C words
only, refusals (guest, non-entitled, not onboarded), context across follow-ups and match
isolation, ambiguous fixtures, one per-turn reservation and settlement, the runaway guard
counting turns, the ceiling refusal, "Lucy unavailable" isolation, no write path, and the
app building without the optional Lucy extra.
"""

from __future__ import annotations

import ast
import dataclasses
import json
import pathlib
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.backend.auth.permissions import GUEST
from diski9.football_tools import FootballStore
from diski9.lucy import engine as eng
from diski9.lucy import registry as reg
from diski9.lucy.context import ContextError, resolve_context, upcoming_fixtures
from diski9.lucy.demo import build_demo_service, demo_owner, demo_runtime
from diski9.lucy.demo_model import demo_model
from diski9.lucy.model import (
    FunctionCall,
    ModelFailure,
    ModelStep,
    OpenAIConversationModel,
    ScriptedModel,
    is_offline,
)
from diski9.lucy.service import LucyRefused, LucyService
from diski9.lucy.sessions import SessionStore
from diski9.lucy.web import signed_metadata, verify_metadata
from diski9.lucy.worker import TextHandler
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D
from .research_fakes import FakeClient

SECRET = b"x" * 40


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def clock():
    return D.NOW


def reply(text="Fine.", usage=None):
    return ModelStep(text=text, usage=usage or {"openai_input": 1000, "openai_output": 50})


def calls(*pairs, usage=None):
    return ModelStep(calls=tuple(FunctionCall(f"c{i}", n, a) for i, (n, a) in enumerate(pairs)),
                     usage=usage or {"openai_input": 900, "openai_output": 20})  # fmt: skip


def service(store, model, *, repo=None, decide=None, principal=None, config=None):
    rt = demo_runtime(store, clock, repo, decide=decide)
    if config:
        rt.config = dataclasses.replace(rt.config, **config)
    return LucyService(store=store, runtime=rt, model=model,
                       principal=principal or (lambda: demo_owner(D.NOW)))  # fmt: skip


# ------------------------------------------------------------- the registry
def test_registry_follows_the_research_state(store):
    ctx = resolve_context(store, D.MAIN)
    assert ctx.state == "A" and ctx.label == "Brookvale v Ashford"
    r = reg.build_registry(store, ctx)
    assert set(r.names) >= {"team_ratings", "fixture_facts", "head_to_head", "standings"}
    out = r.call("team_ratings", {})
    assert out["status"] == "ok" and out["numbers"] is True and out["research_state"] == "A"
    # State C: the qualitative tool under the same name, words only
    c = reg.build_registry(store, dataclasses.replace(ctx, state="C"))
    out = c.call("team_ratings", {})
    assert out["numbers"] is False and "matchup" not in json.dumps(out).split('"numbers"')[0]
    assert "Words only" in c.specs["team_ratings"].description
    # no research context: no ratings tool at all; no match: general tools only
    assert (
        "team_ratings" not in reg.build_registry(store, dataclasses.replace(ctx, state=None)).names
    )
    assert set(reg.build_registry(store, None).names) == {
        "resolve_fixture", "resolve_team", "team_matches", "store_coverage"}  # fmt: skip


def test_registry_cannot_be_widened_by_the_model(store):
    r = reg.build_registry(store, resolve_context(store, D.MAIN))
    # a tool that was not offered, a different fixture, wrong types: all refused
    assert r.call("research_summary", {})["reason"] == "tool_not_available"
    assert r.call("team_ratings", {"fixture_id": D.OTHER})["reason"] == "invalid_arguments"
    assert r.call("head_to_head", {"limit": "5"})["reason"] == "invalid_arguments"
    assert r.call("head_to_head", {"limit": 50})["reason"] == "invalid_arguments"
    assert r.call("team_matches", {"team_id": 2, "direction": "sideways",
                                   "limit": 3})["reason"] == "invalid_arguments"  # fmt: skip
    for spec in r.specs.values():  # strict schemas: no extra properties, all required
        p = spec.parameters
        assert p["additionalProperties"] is False and set(p["required"]) == set(p["properties"])


def test_ambiguous_or_unknown_references_reach_the_model_as_questions(store):
    r = reg.build_registry(store, None)
    assert r.call("resolve_fixture", {"query": "Brookvle v Ashfrd"})["status"] == "ambiguous"
    assert r.call("resolve_fixture", {"query": "this match"})["reason"] == "no_fixture_in_context"
    with pytest.raises(ContextError):
        resolve_context(store, 123456)
    assert [f["fixture_id"] for f in upcoming_fixtures(store)][:2] == [D.MAIN, D.OTHER]


# ------------------------------------------------------------------ turns
def test_one_reservation_per_turn_covers_every_call(store):
    repo = InMemoryRepository()
    model = ScriptedModel([calls(("team_ratings", {}), ("head_to_head", {"limit": 3})),
                           reply("Ashford look the stronger side.")])  # fmt: skip
    svc = service(store, model, repo=repo)
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, "Who is stronger?")
    assert res.status == "completed" and res.model_calls == 2
    assert res.checked == ("team ratings", "head-to-head")
    assert res.usage == {"openai_input": 1900, "openai_output": 70}  # both calls settled
    led = [r for r in repo.ledger if r["units"].get("lookup_id") == res.lookup_id]
    assert [r["units"]["kind"] for r in led] == ["reservation", "settlement"], led
    assert led[0]["units"]["charge_model"] == "usage_v2"
    assert led[0]["units"]["activity"] == "conversation"
    assert led[0]["assistant"] == "lucy"
    assert res.charge_basis == "reported"


def test_runaway_guard_counts_turns_not_internal_calls(store):
    model = ScriptedModel(lambda i, items, t: calls(("team_ratings", {}))
                          if items[-1].get("role") == "user" else reply())  # fmt: skip
    svc = service(store, model, config={"runaway_max_calls": 3})
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    results = [svc.send(s.session_id, f"Question {i}")[1] for i in range(4)]
    assert [r.status for r in results[:3]] == ["completed"] * 3
    assert all(r.model_calls == 2 for r in results[:3])  # two model calls, one guard count
    assert results[3].status == "refused" and results[3].reason == "runaway_guard"


def test_ceiling_and_authorisation_refuse_before_any_model_call(store):
    model = ScriptedModel([reply()])
    svc = service(store, model, config={"monthly_ceiling_usd": Decimal("0.01")})
    s = svc.open()
    _, res = svc.send(s.session_id, "Hello")
    assert res.status == "refused" and res.reason == "budget" and model.calls == []
    assert "allowance" in s.thread().turns[-1].text  # the owner sees why
    model2 = ScriptedModel([reply()])
    svc2 = service(store, model2, decide=lambda uid: "not_entitled")
    _, res = svc2.send(svc2.open().session_id, "Hello")
    assert res.reason == "not_authorised" and model2.calls == []


def test_allowance_status_distinguishes_exhausted_from_insufficient(store):
    """The persistent status: nothing left vs less than one turn's reservation; and a
    refused attempt adds its notice once, not once per attempt."""
    from diski9.lucy.service import ALLOWANCE_EXHAUSTED

    ok = service(store, ScriptedModel([reply()]))
    assert ok.allowance()["state"] == "ok" and ok.allowance()["needed_usd"] == Decimal("0.30")
    low = service(store, ScriptedModel([]), config={"monthly_ceiling_usd": Decimal("0.05")})
    a = low.allowance()
    assert a["state"] == "insufficient" and "US$0.05" in a["message"] and "US$0.30" in a["message"]
    s = low.open()
    for _ in range(3):
        _, res = low.send(s.session_id, "Hello")
        assert res.reason == "budget"
    notices = [t for t in s.thread().turns if t.role == "notice"]
    assert len(notices) == 1 and notices[0].text == a["message"]
    none = service(store, ScriptedModel([]), config={"monthly_ceiling_usd": Decimal("0")})
    assert none.allowance() == {**none.allowance(), "state": "exhausted",
                                "message": ALLOWANCE_EXHAUSTED}  # fmt: skip


def test_demo_explains_unavailable_ratings_and_uses_sast(store):
    """Asked about Power and Tempo where the research state offers no ratings, the demo
    says so and names what remains; it never invents ratings. Kick-off is in SAST."""
    from diski9.lucy.demo_model import demo_policy

    ctx = {"match_in_context": {"match": "Venezia v Sassuolo", "research_state": "unavailable",
                                "home_team": {"name": "Venezia", "team_id": 1},
                                "away_team": {"name": "Sassuolo", "team_id": 2}},
           "tools_available": ["team_matches", "head_to_head", "fixture_facts"]}  # fmt: skip
    items = [
        {"role": "developer", "content": "Application context (trusted): " + json.dumps(ctx)},
        {"role": "user", "content": "Who's stronger on Power and Tempo?"},
    ]
    tools = [{"name": n} for n in ctx["tools_available"]]
    step = demo_policy("", items, tools)  # no ratings tool: straight to the reply
    assert not step.calls
    t = step.text
    assert "can't give you a Power and Tempo comparison for Venezia v Sassuolo" in t
    assert "recent form, head-to-head and the fixture details" in t
    assert "Ask me about Power and Tempo" not in t and not any(c.isdigit() for c in t)
    svc = build_demo_service(store, clock)
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, "When is kick-off?")
    assert "SAST" in res.reply and "UTC" not in res.reply


def test_demo_usage_never_reaches_the_live_ledger(store, monkeypatch):
    """The demonstration runs on its own in-memory ledger and synthetic authoriser, and
    refuses to start in production."""
    svc = build_demo_service(store, clock)
    assert isinstance(svc.runtime.repo_for(TrustedOwner(demo_owner(D.NOW).user_id,
                                                        established_by="server_session")),
                      InMemoryRepository)  # fmt: skip
    assert svc.demo is True
    monkeypatch.setenv("DISKI9_ENV", "production")
    with pytest.raises(RuntimeError):
        build_demo_service(store, clock)


def test_failures_are_settled_and_shown(store):
    repo = InMemoryRepository()
    svc = service(store, ScriptedModel([ModelFailure("provider_error:Timeout",
                                                     {"openai_input": 500})]), repo=repo)  # fmt: skip
    s = svc.open()
    _, res = svc.send(s.session_id, "Hello")
    assert res.status == "failed" and res.reason == "model_failed"
    assert res.charge_basis == "reported" and res.usage == {"openai_input": 500}
    assert s.thread().turns[-1].role == "notice" and s.thread().turns[-1].status == "failed"
    # a model that only ever asks for tools is stopped at the turn limit
    loop = ScriptedModel(lambda i, items, t: calls(("store_coverage", {})))
    _, res = service(store, loop).send(None, "Loop")
    assert res.reason == "turn_limit" and res.model_calls <= eng.MAX_MODEL_CALLS


def test_switching_match_never_carries_context(store):
    model = ScriptedModel(lambda i, items, t: reply("Noted."))
    svc = service(store, model)
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    svc.send(s.session_id, "Brookvale secret note")
    svc.set_context(s.session_id, D.OTHER)
    svc.send(s.session_id, "Now this one")
    last = json.dumps(model.calls[-1]["items"])
    assert "Brookvale secret note" not in last and "Glenmoor v Carrow" in last
    # CP9.8 K4: the earlier match is only listed in the index (a label, no content), never
    # as context of the active match; its content comes only when the owner names it
    ctx = json.loads(model.calls[-1]["items"][0]["content"].split(": ", 1)[1])
    assert [e["match"] for e in ctx["earlier_discussions"]] == ["Brookvale v Ashford"]
    assert last.count("Brookvale v Ashford") == 1
    # coming back resumes that match's own thread
    svc.set_context(s.session_id, D.MAIN)
    svc.send(s.session_id, "Back again")
    back = json.dumps(model.calls[-1]["items"])
    assert "Brookvale secret note" in back and "Now this one" not in back
    assert sorted(s.recent_matches()) == [D.MAIN, D.OTHER]


def test_demo_replies_use_application_figures(store):
    svc = build_demo_service(store, clock)
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, "Who is stronger on Power?")
    assert res.status == "completed" and res.checked == ("team ratings",)
    # football meaning first, with the application's own figures (estimated goals)
    assert res.reply.startswith("Ashford are the stronger side on Power")
    assert "1.51" in res.reply and "1.38" in res.reply and "value" not in res.reply
    _, res = svc.send(s.session_id, "Is Ashford a banker?")
    assert "nothing here is a sure thing" in res.reply
    assert svc.usage()["used_usd"] > 0  # conversation is accounted against the ceiling


# ----------------------------------------------------------- entitlement
def test_only_the_entitled_owner_may_use_lucy(store):
    owner = demo_owner(D.NOW)
    cases = {
        "not_signed_in": GUEST,
        "not_entitled": dataclasses.replace(owner, features=frozenset()),
        "not_onboarded": dataclasses.replace(owner, onboarded=False),
    }
    for reason, principal in cases.items():
        svc = service(store, ScriptedModel([reply()]), principal=lambda p=principal: p)
        assert svc.entitlement() == reason
        for action in (svc.open, lambda s=svc: s.send(None, "hi"), svc.usage):
            with pytest.raises(LucyRefused):
                action()
    assert service(store, ScriptedModel([])).entitled()


def test_sessions_are_bound_to_their_user():
    st = SessionStore(clock=clock)
    a = st.open("u1", "lucy")
    assert st.open("u1", "lucy") is a  # one active session per user
    assert st.get(a.session_id, "u2") is None and st.get(a.session_id, "u1") is a
    later = SessionStore(clock=lambda: D.NOW + timedelta(hours=13))
    later._sessions = st._sessions
    assert later.get(a.session_id, "u1") is None  # idle sessions end


def test_web_process_refuses_models_that_can_reach_a_provider(store):
    class RealishClient:  # not a registered offline transport
        pass

    live = OpenAIConversationModel(RealishClient())
    assert not is_offline(live) and is_offline(demo_model())
    assert is_offline(OpenAIConversationModel(FakeClient()))
    with pytest.raises(ValueError, match="offline"):
        service(store, live)


# ------------------------------------------------- adapter, worker, endpoint
def test_responses_adapter_sends_strict_function_tools(store):
    resp = {"output": [{"type": "function_call", "call_id": "x1", "name": "team_ratings",
                        "arguments": "{}"}],
            "usage": {"input_tokens": 1200, "output_tokens": 30,
                      "input_tokens_details": {"cached_tokens": 200}}}  # fmt: skip
    client = FakeClient(resp)
    m = OpenAIConversationModel(client)
    tools = reg.build_registry(store, resolve_context(store, D.MAIN)).describe()
    step = m.respond("instr", [{"role": "user", "content": "hi"}], tools)
    assert step.calls[0].name == "team_ratings" and step.calls[0].arguments == {}
    assert step.usage == {"openai_input": 1000, "openai_output": 30, "openai_cached_input": 200}
    payload = client.responses.calls[0]
    assert payload["store"] is False and all(t["strict"] for t in payload["tools"])


def test_signed_metadata_and_worker_handler(store, monkeypatch):
    tok = signed_metadata(demo_owner().user_id, "sid", "lucy", now=1000, secret=SECRET)
    assert verify_metadata(tok, now=1100, secret=SECRET)["u"] == demo_owner().user_id
    for bad, now in ((tok[:-2] + "AA", 1100), (tok, 1000 + 601)):
        with pytest.raises(ValueError):
            verify_metadata(bad, now=now, secret=SECRET)
    h = TextHandler(demo_runtime(store, clock), ScriptedModel([reply("Hi from the worker.")]),
                    store)  # fmt: skip
    assert h.on_text("forged.token", "hi").reason == "disabled"  # no secret: unavailable
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET.decode())
    assert h.on_text("forged.token", "hi").reason == "not_authorised"
    good = signed_metadata(demo_owner().user_id, "sid", "lucy")
    res = h.on_text(good, "hi", fixture_id=D.MAIN)
    assert res.status == "completed" and res.reply == "Hi from the worker."


def test_session_endpoint_refuses_guests_and_non_owners(store, monkeypatch):
    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    data = ScreenerData(make_engine(f"sqlite:///{store.path}"), ttl_seconds=0, clock=clock)
    for principal, code in ((lambda: demo_owner(D.NOW), 200), (lambda: GUEST, 401),
                            (lambda: dataclasses.replace(demo_owner(D.NOW),
                                                         features=frozenset()), 403)):  # fmt: skip
        lucy = build_demo_service(store, clock, principal=principal)
        resp = create_app(data, lucy=lucy).server.test_client().post("/lucy/session")
        assert resp.status_code == code, (code, resp.json)
    resp = create_app(data).server.test_client().post("/lucy/session")
    assert resp.status_code == 503  # not configured: unavailable, the app is unaffected


def test_no_write_path_from_the_lucy_package():
    """Lucy writes only usage-ledger rows: no import of any service that writes Your View,
    drafts, selections, entries, portfolios or research runs."""
    forbidden = ("your_view", "drafts", "entries", "portfolios", "adoption", "lab_persist",
                 "lifecycle.ResearchService.start", "persist")  # fmt: skip
    root = pathlib.Path(__file__).resolve().parents[1] / "src" / "diski9" / "lucy"
    for f in root.glob("*.py"):
        tree = ast.parse(f.read_text())
        mods = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        mods += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        for m in mods:
            assert not any(part in m.split(".") for part in forbidden[:-2]), (f.name, m)
            assert "challenge" not in m.split("."), (f.name, m)


def test_owner_identity_is_server_established():
    with pytest.raises(ValueError):
        TrustedOwner(demo_owner().user_id, established_by="model")
