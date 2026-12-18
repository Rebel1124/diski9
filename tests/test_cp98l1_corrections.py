"""CP9.8 Gate L1 corrections C1-C6 (P9-CP98-L1-CORR-AUTH), offline.

No LiveKit server, no provider, no paid call. The real turn engine, ``TextHandler``,
``TextBridge``, ``VoiceController``, budget check and in-memory ledger run over the demo
football store and a scripted model. The budget configuration is the launcher's
evaluation profile (``LUCY_LIMITS_PROFILE=dev`` through ``BudgetConfig.from_env``), never
the permissive code default.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

import tests.demo_store as D
from diski9.football_tools import FootballStore
from diski9.lucy import live_session as L
from diski9.lucy import voice as V
from diski9.lucy.demo import demo_owner, demo_runtime, ticking
from diski9.lucy.engine import SPOKEN_MARK, TurnResult
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.model import FunctionCall, ModelStep, ScriptedModel
from diski9.lucy.sessions import SessionStore
from diski9.lucy.talk_context import NOT_READY, Snapshot, TalkContext, stored_fixture
from diski9.lucy.utterance import classify, passes_over_speech
from diski9.lucy.web import signed_metadata
from diski9.lucy.worker import REPLY_TOPIC, TextBridge, TextHandler
from diski9.match_research import budget
from tests.optional_sdk import needs_voice_sdk

SECRET = "s" * 40


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    for k in ("LUCY_RUNAWAY_MAX_CALLS", "LUCY_TALK_RUNAWAY_MAX_CALLS", "LUCY_RUNAWAY_WINDOW_S"):
        monkeypatch.delenv(k, raising=False)
    launcher_limits(monkeypatch)  # the launcher's profile and daily allowance


def launcher_limits(monkeypatch):
    """Exactly the limits the launcher gives its two processes (``child_env``)."""
    env = L.child_env({}, creds={}, auth={}, appdb_url="u", store_url="s", secret="x" * 40,
                      ceiling=Decimal("16.50"))  # fmt: skip
    for k in ("LUCY_LIMITS_PROFILE", "LUCY_DAILY_FACT_CHECKS"):
        monkeypatch.setenv(k, env[k])


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp98l1c") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def evaluation_config() -> budget.BudgetConfig:
    """What the launcher's worker runs: ``BudgetConfig.from_env`` with the dev profile."""
    import dataclasses

    c = budget.BudgetConfig.from_env()
    return dataclasses.replace(c, monthly_ceiling_usd=Decimal("16.50"))


class Meter:
    listening = False
    stop_reason = None

    def start_listening(self):
        self.listening = True

    def stop_listening(self):
        self.listening = False

    def tick(self):
        return "ok"

    def authorise_tts(self, n):
        return True


def reply(text):
    return ModelStep(text=text, usage={"openai_input": 1200, "openai_output": 80})


def tool(name, args=None):
    return ModelStep(calls=(FunctionCall("c1", name, args or {}),),
                     usage={"openai_input": 1100, "openai_output": 30})  # fmt: skip


class Stack:
    """The real worker stack for one Talk room over the demo store."""

    def __init__(self, store, script, *, config=None, clock=None):
        self.clock = clock or ticking(lambda: D.NOW)
        self.rt = demo_runtime(store, self.clock)
        if config is not None:
            import dataclasses

            self.rt = dataclasses.replace(self.rt, config=config)
        self.model = ScriptedModel(script)
        self.history = InMemoryConversationStore(self.clock)
        self.h = TextHandler(self.rt, self.model, store,
                             sessions=SessionStore(self.clock, history=self.history))  # fmt: skip
        self.sent: list = []
        self.states: list = []
        m = signed_metadata(demo_owner().user_id, "sid", "lucy", room="lucy-r", mode="talk")
        self.bridge = TextBridge(self.h, m, self.send)
        self.ctx = TalkContext(stored_fixture(store))
        self.c = V.VoiceController(bridge=self.bridge, meter=Meter(),
                                   publish_state=self.states.append,
                                   set_audio_input=lambda on: None, context=self.ctx)  # fmt: skip
        self.meta = m

    async def send(self, text, topic):
        self.sent.append((topic, json.loads(text)))

    def replies(self):
        return [r for t, r in self.sent if t == REPLY_TOPIC]

    def session(self):
        return self.h.sessions.open(demo_owner().user_id, "lucy")

    def ledger(self):
        from diski9.research_service.settings import TrustedOwner

        owner = TrustedOwner(demo_owner().user_id, established_by="server_session")
        return self.rt.repo_for(owner).ledger


async def say(stack, text, *, settle=40):
    out = [x async for x in stack.c.respond(text)]
    for _ in range(settle):
        await asyncio.sleep(0.01)
    return "".join(out).strip()


# ================================================================== C1: the context
def test_context_updates_are_ordered_validated_and_explicit():
    ctx = TalkContext(lambda fid: fid in (11, 12))
    assert ctx.snapshot() == Snapshot("unset", None, -1) and not ctx.snapshot().admitted
    assert ctx.update({"kind": "match", "fixture_id": 11, "seq": 1})["ok"]
    assert ctx.snapshot() == Snapshot("match", 11, 1)
    # stale or replayed messages never overwrite a newer selection
    assert ctx.update({"kind": "match", "fixture_id": 12, "seq": 1}) | {} == {
        "ok": False,
        "state": "match",
        "fixture_id": 11,
        "seq": 1,
        "reason": "stale",
    }
    assert not ctx.update({"kind": "none", "seq": 0})["ok"] and ctx.fixture_id == 11
    # malformed messages change nothing
    for bad in (
        {},
        {"kind": "match", "seq": "2", "fixture_id": 12},
        {"kind": "match", "seq": True, "fixture_id": 12},
        {"kind": "match", "seq": 2, "fixture_id": True},
        {"kind": "elsewhere", "seq": 2},
        "x",
        None,
        {"kind": "match", "seq": -1},
    ):
        assert ctx.update(bad)["reason"] == "malformed"
    assert ctx.snapshot() == Snapshot("match", 11, 1)
    # an invalid newer selection is refused AND the older match is no longer used
    r = ctx.update({"kind": "match", "fixture_id": 999, "seq": 2})
    assert r["ok"] is False and r["reason"] == "invalid"
    assert ctx.snapshot() == Snapshot("invalid", None, 2) and not ctx.snapshot().admitted
    assert ctx.update({"kind": "none", "seq": 3})["ok"]
    assert ctx.snapshot() == Snapshot("none", None, 3) and ctx.snapshot().admitted
    assert ctx.update({"kind": "pending", "seq": 4})["ok"] and not ctx.snapshot().admitted


def test_a_validator_error_refuses_the_context():
    def boom(fid):
        raise RuntimeError("store unavailable")

    ctx = TalkContext(boom)
    assert ctx.update({"kind": "match", "fixture_id": 5, "seq": 1})["reason"] == "invalid"


def test_the_store_validator_accepts_stored_fixtures_only(store):
    ok = stored_fixture(store)
    assert ok(D.MAIN) and ok(D.OTHER) and not ok(123456789)


def test_a_snapshot_is_immutable_once_taken():
    ctx = TalkContext(lambda fid: True)
    ctx.update({"kind": "match", "fixture_id": 1, "seq": 1})
    snap = ctx.snapshot()
    ctx.update({"kind": "match", "fixture_id": 2, "seq": 2})
    assert snap.fixture_id == 1
    with pytest.raises(AttributeError):
        snap.fixture_id = 2  # frozen


def test_a_turn_waits_for_a_loading_match_then_uses_it():
    async def go():
        ctx = TalkContext(lambda fid: True)
        ctx.update({"kind": "pending", "seq": 1})

        async def later():
            await asyncio.sleep(0.05)
            ctx.update({"kind": "match", "fixture_id": 7, "seq": 2})

        asyncio.ensure_future(later())
        return await ctx.settled(timeout=2)

    assert asyncio.run(go()) == Snapshot("match", 7, 2)


def test_a_match_still_loading_after_the_wait_is_not_admitted():
    async def go():
        ctx = TalkContext(lambda fid: True)
        ctx.update({"kind": "pending", "seq": 1})
        t = time.monotonic()
        snap = await ctx.settled(timeout=0.1)
        return snap, time.monotonic() - t

    snap, took = asyncio.run(go())
    assert snap.state == "pending" and not snap.admitted and took < 1


def test_spoken_turns_use_the_selected_match_are_saved_and_remember_history(store):
    """R1 corrected: the selected match reaches the engine, the exchange is saved to that
    match and the next spoken turn's model input carries the earlier exchange."""

    async def go():
        st = Stack(store, [reply("Brookvale look slightly stronger at home."),
                           reply("As I said, Brookvale, but only just.")])  # fmt: skip
        assert st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})["ok"]
        await st.c.set_mode("talk")
        await say(st, "Who do you fancy in this one?")
        await say(st, "And how confident are you?")
        return st

    st = asyncio.run(go())
    first, second = st.replies()
    assert first["fixture_id"] == D.MAIN and first["saved"] is True
    assert second["fixture_id"] == D.MAIN and second["saved"] is True
    turns = st.session().thread(D.MAIN).turns
    assert [t.role for t in turns] == ["owner", "lucy", "owner", "lucy"]
    assert all(SPOKEN_MARK in t.checked for t in turns if t.role == "owner")
    # persisted in the week's history for that match (survives a reload)
    saved = st.history.bind(demo_owner().user_id, "lucy").load_week()[D.MAIN]
    assert [r["role"] for r in saved] == ["owner", "lucy", "owner", "lucy"]
    # the second model call saw the first exchange (conversation continuity)
    text = json.dumps(st.model.calls[1]["items"])
    assert "Brookvale look slightly stronger at home." in text
    assert "Who do you fancy in this one?" in text
    ctx = json.loads(json.dumps(st.model.calls[0]["items"][0]))
    assert str(D.MAIN) in json.dumps(ctx)  # the match in context was given to the model


def test_a_spoken_turn_retrieves_fixture_specific_power_and_tempo(store):
    """The Power and Tempo tool is offered for the selected match and returns that match's
    two teams (the evidence R1 prevented: one resolve_fixture and no ratings)."""

    async def go():
        st = Stack(
            store,
            [tool("team_ratings"), reply("Ashford rate higher on Power; Brookvale are slower.")],
        )
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        spoken = await say(st, "What do Power and Tempo say about this match?")
        return st, spoken

    st, spoken = asyncio.run(go())
    assert "team_ratings" in st.model.calls[0]["tools"]
    result = json.dumps(st.model.calls[1]["items"])
    assert "Ashford" in result and "Brookvale" in result and "power_score" in result
    (r,) = st.replies()
    assert r["status"] == "completed" and "team ratings" in r["checked"] and r["saved"]
    assert spoken.startswith("Ashford rate higher on Power")


def test_no_match_is_explicit_and_never_reuses_an_earlier_match(store):
    async def go():
        st = Stack(store, [reply("Typed answer about Brookvale."),
                           reply("Generally speaking, home sides do better.")])  # fmt: skip
        # a typed message about MAIN first: the session's current match becomes MAIN
        await st.bridge.on_message(
            demo_owner().user_id, json.dumps({"text": "Who wins?", "fixture_id": D.MAIN})
        )
        st.ctx.update({"kind": "none", "seq": 1})  # the page now shows no match
        await st.c.set_mode("talk")
        await say(st, "Do home teams usually win?")
        return st

    st = asyncio.run(go())
    typed, spoken = st.replies()
    assert typed["fixture_id"] == D.MAIN
    assert spoken["fixture_id"] is None and spoken["status"] == "completed"
    assert 'match_in_context": null' in json.dumps(st.model.calls[1]["items"][0]).replace(
        '\\"', '"'
    ) or '"match_in_context": null' in json.dumps(st.model.calls[1]["items"])
    # nothing from the no-match turn reached MAIN's conversation
    roles = [t.role for t in st.session().thread(D.MAIN).turns]
    assert roles == ["owner", "lucy"]
    assert "team_ratings" not in st.model.calls[1]["tools"]


def test_changing_match_during_a_turn_keeps_its_answer_on_the_match_it_was_asked_about(store):
    gate = threading.Event()

    def script(instructions, items, tools):
        n = len(st_ref[0].model.calls)
        if n == 1:
            gate.wait(3)  # the owner changes match while this answer is being prepared
            return reply("Brookvale, narrowly.")
        return reply("Glenmoor look the stronger side.")

    st_ref = []

    async def go():
        st = Stack(store, script)
        st_ref.append(st)
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        first = asyncio.ensure_future(say(st, "Who wins this one?"))
        await asyncio.sleep(0.1)
        st.ctx.update({"kind": "match", "fixture_id": D.OTHER, "seq": 2})  # changed
        gate.set()
        await first
        await say(st, "And this one?")
        return st

    st = asyncio.run(go())
    a, b = st.replies()
    assert a["fixture_id"] == D.MAIN and b["fixture_id"] == D.OTHER
    assert [t.text for t in st.session().thread(D.MAIN).turns] == [
        "Who wins this one?",
        "Brookvale, narrowly.",
    ]
    assert [t.text for t in st.session().thread(D.OTHER).turns] == [
        "And this one?",
        "Glenmoor look the stronger side.",
    ]
    assert "Brookvale, narrowly." not in json.dumps(st.model.calls[1]["items"])


def test_no_spoken_turn_runs_before_the_match_is_known_and_the_owner_is_told_once(store):
    async def go():
        st = Stack(store, [reply("unused")])
        await st.c.set_mode("talk")
        a = await say(st, "Who wins?")
        b = await say(st, "Who wins on Saturday?")
        return st, a, b

    st, a, b = asyncio.run(go())
    assert a == V.shape(NOT_READY["unset"]) and b == ""  # spoken once per context state
    assert st.model.calls == [] and st.replies() == []
    assert [r for r in st.ledger() if r["operation"] == "lookup"] == []  # nothing reserved
    notes = [s for s in st.states if s.get("notice")]
    assert len(notes) == 2 and notes[0]["context"] == "unset"  # always shown on screen


def test_an_invalid_selection_refuses_spoken_turns(store):
    async def go():
        st = Stack(store, [reply("unused")])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        assert st.ctx.update({"kind": "match", "fixture_id": 424242, "seq": 2})["reason"] \
            == "invalid"  # fmt: skip
        await st.c.set_mode("talk")
        return st, await say(st, "Who wins?")

    st, spoken = asyncio.run(go())
    assert spoken == V.shape(NOT_READY["invalid"]) and st.model.calls == []


def test_the_bridge_refuses_a_spoken_turn_without_an_admitted_context(store):
    async def go():
        st = Stack(store, [reply("unused")])
        r1 = await st.bridge.on_voice("Who wins?", sink=None, superseded=lambda: False)
        r2 = await st.bridge.on_voice("Who wins?", sink=None, superseded=lambda: False,
                                      context=Snapshot("pending", None, 3))  # fmt: skip
        return st, r1, r2

    st, r1, r2 = asyncio.run(go())
    assert r1["reason"] == r2["reason"] == "no_context" and st.model.calls == []


def test_context_survives_a_renewal_and_a_resend_is_ordered(store):
    async def go():
        st = Stack(store, [reply("Still Brookvale.")])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        from diski9.lucy.web import renewed_metadata

        renewed = renewed_metadata(st.meta, demo_owner(), now=time.time() + 1)
        assert st.bridge.renew(renewed)
        ack = st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 2})  # the page
        stale = st.ctx.update({"kind": "match", "fixture_id": D.OTHER, "seq": 2})
        await st.c.set_mode("talk")
        await say(st, "Remind me who you fancied?")
        return st, ack, stale

    st, ack, stale = asyncio.run(go())
    assert ack["ok"] and stale["reason"] == "stale"
    (r,) = st.replies()
    assert r["fixture_id"] == D.MAIN and r["context_seq"] == 2


def test_an_interruption_notice_goes_to_the_turns_own_match(store):
    async def go():
        st = Stack(store, [reply("Brookvale. " * 3)])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        speech = None
        out = []
        async for chunk in st.c.respond("Who wins?"):
            out.append(chunk)
            speech = st.c.current
            break
        for _ in range(40):
            await asyncio.sleep(0.01)
        st.ctx.update({"kind": "match", "fixture_id": D.OTHER, "seq": 2})
        st.c.stop_speaking(source="match_switch")  # what the lucy.context RPC does (K2)
        st.session().active = D.OTHER  # a later typed turn moved the session on
        await st.c.on_playback_finished(speech, interrupted=True, spoken_chars=5)
        for _ in range(40):
            await asyncio.sleep(0.01)
        return st

    st = asyncio.run(go())
    main = [t.role for t in st.session().thread(D.MAIN).turns]
    assert main == ["owner", "lucy", "notice"]
    assert st.session().thread(D.OTHER).turns == []


# ================================================================== C3: the guard
def lookup_reservation(at, *, channel="text", settled=None):
    lid = f"l{at.timestamp()}{channel}"
    rows = [
        {
            "user_id": "u",
            "operation": "lookup",
            "at": at,
            "cap_relevant_usd": Decimal(0),
            "units": {
                "kind": "reservation",
                "lookup_id": lid,
                "charge_model": "usage_v2",
                "activity": "conversation",
                "reserved_usd": "0.30",
                **({"channel": channel} if channel != "text" else {}),
            },
        }
    ]
    if settled:
        rows.append({"user_id": "u", "operation": "lookup", "at": at, "cap_relevant_usd":
                     Decimal(0), "units": {"kind": "settlement", "lookup_id": lid,
                                           "charge_basis": settled}})  # fmt: skip
    return rows


def state_for(rows, now, cfg):
    from diski9.match_research.lifecycle import InMemoryRepository

    repo = InMemoryRepository()
    repo.ledger.extend(rows)
    r = budget.Reservation(
        "lookup",
        Decimal("0.30"),
        Decimal("0.24"),
        now,
        cfg,
        "v",
        "openai",
        "m",
        activity="conversation",
        charge_model=budget.USAGE_V2,
    )
    st = repo._budget_state("u", r)
    st.inflight_fact_checks = 0  # these tests isolate the frequency guard
    return st


def conv(now, cfg, channel):
    return budget.Reservation("lookup", Decimal("0.30"), Decimal("0.24"), now, cfg, "v",
                              "openai", "m", activity="conversation",
                              charge_model=budget.USAGE_V2, channel=channel)  # fmt: skip


def test_the_evaluation_profile_has_the_approved_thresholds():
    cfg = evaluation_config()
    assert cfg.profile == "dev" and cfg.runaway_window_s == 600
    assert cfg.runaway_max_calls == 30 and cfg.talk_runaway_max_calls == 45
    for name in ("dev", "private", "beta"):
        p = budget.LIMITS_PROFILES[name]
        assert p["runaway_max_calls"] == 30 and p["talk_runaway_max_calls"] == 45
    assert budget.BudgetConfig().talk_runaway_max_calls is None  # code default: historical


def test_one_owner_count_two_admission_thresholds():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    rows = [
        x
        for i in range(30)
        for x in lookup_reservation(now - timedelta(seconds=10 * i + 1), channel="voice")
    ]
    st = state_for(rows, now, cfg)
    assert st.recent_lookups == 30
    budget.check(st, conv(now, cfg, "voice"))  # Talk: 30 < 45 admitted
    with pytest.raises(budget.BudgetRefused) as e:  # Chat: the aggregate is 30: refused
        budget.check(st, conv(now, cfg, "text"))
    assert e.value.reason == "runaway_guard"
    rows += [
        x
        for i in range(15)
        for x in lookup_reservation(now - timedelta(seconds=10 * i + 5), channel="text")
    ]
    st = state_for(rows, now, cfg)
    assert st.recent_lookups == 45  # chat and talk counted together
    with pytest.raises(budget.BudgetRefused):
        budget.check(st, conv(now, cfg, "voice"))  # no combination passes 45


def test_never_dispatched_reservations_do_not_count_but_zero_cost_dispatches_do():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    rows = []
    for i in range(10):
        rows += lookup_reservation(now - timedelta(seconds=i + 1), settled="not_sent")
    for i in range(5):
        rows += lookup_reservation(now - timedelta(seconds=30 + i), settled="reported")
    for i in range(3):  # unsettled: always counted (unknown)
        rows += lookup_reservation(now - timedelta(seconds=60 + i))
    for i in range(2):  # sent with unknown usage, charged the reservation: counted
        rows += lookup_reservation(
            now - timedelta(seconds=90 + i), settled="unreported_reservation"
        )
    st = state_for(rows, now, cfg)
    assert st.recent_lookups == 10
    assert len(st.recent_lookup_times) == 10


def test_a_reported_zero_charge_still_counts():
    """A dispatched call whose reported charge happens to be zero is not 'never sent'."""
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    rows = lookup_reservation(now - timedelta(seconds=1), settled="reported")
    rows[1]["cap_relevant_usd"] = Decimal(0)
    assert state_for(rows, now, cfg).recent_lookups == 1


def test_the_resume_time_is_when_the_count_falls_below_the_threshold():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    times = [now - timedelta(seconds=500 - 10 * i) for i in range(30)]  # oldest first
    rows = [x for t in times for x in lookup_reservation(t)]
    st = state_for(rows, now, cfg)
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(st, conv(now, cfg, "text"))
    assert e.value.resume_at == times[0] + timedelta(seconds=600)
    # 32 counted against Chat's 30: three must leave the window
    rows += [
        x
        for t in (now - timedelta(seconds=2), now - timedelta(seconds=1))
        for x in lookup_reservation(t, channel="voice")
    ]
    st = state_for(rows, now, cfg)
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(st, conv(now, cfg, "text"))
    assert e.value.resume_at == times[2] + timedelta(seconds=600)


def test_a_fact_check_inside_a_spoken_turn_uses_the_talk_threshold():
    from diski9.lucy import fact_tool

    rt = type("RT", (), {"fact_provider": object()})()
    assert fact_tool.make(rt, object(), "voice").channel == "voice"
    assert fact_tool.make(rt, object()).channel == "text"
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    rows = [x for i in range(31) for x in lookup_reservation(now - timedelta(seconds=i + 1))]
    st = state_for(rows, now, cfg)
    fc = budget.Reservation("lookup", Decimal("0.05"), Decimal("0.04"), now, cfg, "v",
                            "openai", "m", activity="fact_check",
                            charge_model=budget.USAGE_V2, nested_in_turn=True,
                            channel="voice")  # fmt: skip
    st.inflight_fact_checks = 0
    budget.check(st, fc)  # 31 < 45


def test_an_unknown_channel_fails_closed():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    with pytest.raises(ValueError):
        budget.check(budget.BudgetState(), conv(now, cfg, "carrier-pigeon"))


def test_the_channel_is_recorded_only_for_spoken_reservations():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    assert "channel" not in budget.lookup_reservation_units("a", conv(now, cfg, "text"))
    assert budget.lookup_reservation_units("a", conv(now, cfg, "voice"))["channel"] == "voice"


def test_the_launcher_sets_the_owner_daily_allowance_and_strips_any_other():
    """P9-CP98-DAILY-108: 108 lookups a day in the launcher's two processes, through the
    existing trusted override; a value in the owner's shell is never inherited."""
    env = L.child_env({"LUCY_DAILY_FACT_CHECKS": "999"}, creds={}, auth={}, appdb_url="u",
                      store_url="s", secret="x" * 40, ceiling=Decimal("16.50"))  # fmt: skip
    assert env["LUCY_DAILY_FACT_CHECKS"] == "108" and env["LUCY_LIMITS_PROFILE"] == "dev"
    cfg = evaluation_config()
    assert cfg.daily_fact_checks == 108 and cfg.count_conversation_lookups is True
    assert (cfg.runaway_max_calls, cfg.talk_runaway_max_calls, cfg.runaway_window_s) == (
        30, 45, 600)  # fmt: skip


@pytest.mark.parametrize("profile", ["dev", "private", "beta"])
def test_other_runtimes_keep_the_code_default(monkeypatch, profile):
    """Without the launcher's setting every profile keeps 40: production and public-user
    limits are not changed by this decision."""
    monkeypatch.delenv("LUCY_DAILY_FACT_CHECKS", raising=False)
    monkeypatch.setenv("LUCY_LIMITS_PROFILE", profile)
    assert budget.BudgetConfig.from_env().daily_fact_checks == 40
    assert budget.BudgetConfig().daily_fact_checks == 40


def daily_state(today, *, month_used="0"):
    return budget.BudgetState(fact_checks_today=today, month_cap_used=Decimal(month_used),
                              conversation_lookups_today=today)  # fmt: skip


@pytest.mark.parametrize("channel", ["text", "voice"])
def test_the_108th_lookup_is_admitted_and_the_109th_refused(channel):
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    budget.check(daily_state(107), conv(now, cfg, channel))  # the 108th
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(daily_state(108), conv(now, cfg, channel))  # the 109th
    assert e.value.reason == "daily_limit"


def test_chat_talk_and_fact_checks_share_the_daily_allowance():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    rows = []
    for i in range(108):  # through the day, outside the rolling window
        rows += lookup_reservation(now - timedelta(seconds=700 + 60 * i),
                                   channel="voice" if i % 2 else "text")  # fmt: skip
    st = state_for(rows, now, cfg)
    assert st.fact_checks_today == 108 and st.recent_lookups == 0
    for ch in ("voice", "text"):
        with pytest.raises(budget.BudgetRefused) as e:
            budget.check(st, conv(now, cfg, ch))
        assert e.value.reason == "daily_limit"
    fc = budget.Reservation(
        "lookup",
        Decimal("0.05"),
        Decimal("0.04"),
        now,
        cfg,
        "v",
        "openai",
        "m",
        activity="fact_check",
        charge_model=budget.USAGE_V2,
    )
    with pytest.raises(budget.BudgetRefused):
        budget.check(st, fc)


def test_the_day_resets_as_before():
    """Reservations of the previous local day (Africa/Johannesburg) do not count."""
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 0, 30, tzinfo=UTC)  # 02:30 SAST
    rows = [
        x
        for i in range(108)
        for x in lookup_reservation(now - timedelta(hours=3, seconds=i), settled="reported")
    ]
    st = state_for(rows, now, cfg)
    assert st.fact_checks_today == 0
    budget.check(st, conv(now, cfg, "voice"))


def test_the_rolling_window_still_refuses_well_before_the_daily_allowance():
    cfg = evaluation_config()
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    rows = [
        x
        for i in range(45)
        for x in lookup_reservation(now - timedelta(seconds=i + 1), channel="voice")
    ]
    st = state_for(rows, now, cfg)
    assert st.fact_checks_today == 45 < 108
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(st, conv(now, cfg, "voice"))
    assert e.value.reason == "runaway_guard"


def test_the_money_still_refuses_before_the_daily_allowance():
    import dataclasses

    cfg = dataclasses.replace(evaluation_config(), monthly_ceiling_usd=Decimal("2.50"))
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    with pytest.raises(budget.BudgetRefused) as e:
        budget.check(daily_state(10, month_used="2.30"), conv(now, cfg, "voice"))
    assert e.value.reason == "budget"


def test_the_guard_refusal_is_spoken_once_then_shown_with_the_resume_time(store):
    """Through the real engine with the real profile's frequency guard (the daily limit
    raised for this test only, to isolate the guard): 45 admitted spoken turns, then the
    46th is refused; its notice is spoken once; later refusals are on screen only."""
    import dataclasses

    clock = ticking(lambda: D.NOW)

    async def go():
        cfg = dataclasses.replace(evaluation_config(), daily_fact_checks=1000)
        st = Stack(store, lambda *a: reply("Noted."), config=cfg, clock=clock)
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        st.c.wall = lambda: clock().timestamp()
        await st.c.set_mode("talk")
        spoken = []
        for i in range(48):
            spoken.append(await say(st, f"Point number {i}.", settle=3))
        return st, spoken

    st, spoken = asyncio.run(go())
    statuses = [(r["status"], r.get("reason")) for r in st.replies()]
    assert statuses[:45] == [("completed", None)] * 45
    assert statuses[45:] == [("refused", "runaway_guard")] * 3
    assert spoken[45].startswith("That's a lot of messages in a few minutes")
    assert "about 10 minutes" in spoken[45]
    assert spoken[46] == spoken[47] == ""  # not spoken again in the restriction period
    resume = [r.get("resume_at") for r in st.replies()[45:]]
    assert all(resume) and len(set(resume)) == 1
    shown = [s for s in st.states if s.get("reason") == "runaway_guard" and s.get("notice")]
    assert len(shown) == 3 and shown[0]["resume_at"] == resume[0]
    reservations = [r for r in st.ledger() if r["units"].get("kind") == "reservation"]
    assert len(reservations) == 45  # refusals reserve and charge nothing
    assert all(r["units"].get("channel") == "voice" for r in reservations)


def test_chat_after_heavy_talk_is_held_to_its_own_threshold(store):
    import dataclasses

    async def go():
        cfg = dataclasses.replace(evaluation_config(), daily_fact_checks=1000)
        st = Stack(store, lambda *a: reply("Noted."), config=cfg)
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        for i in range(31):
            await say(st, f"Spoken point {i}.", settle=2)
        typed = await st.bridge.on_message(demo_owner().user_id,
                                           json.dumps({"text": "Typed one", "rid": "t1",
                                                       "fixture_id": D.MAIN}))  # fmt: skip
        return typed

    typed = asyncio.run(go())
    assert typed["status"] == "refused" and typed["reason"] == "runaway_guard"
    assert typed["resume_at"]


# ================================================================== C3: utterances
@pytest.mark.parametrize(
    "text",
    [
        "yeah",
        "Yeah.",
        "mm-hmm",
        "uh-huh",
        "right",
        "okay",
        "OK",
        "yeah yeah",
        "Got it.",
        "I see",
        "fair enough",
        "sure",
        "mm",
        "oh right",
        "that's true",
    ],
)
def test_acknowledgements(text):
    assert classify(text) == "ack" and passes_over_speech(text)


@pytest.mark.parametrize("text", ["go on", "Carry on.", "keep going", "go ahead"])
def test_continuation_requests(text):
    assert classify(text) == "continue" and passes_over_speech(text)


@pytest.mark.parametrize("text", ["Stop", "stop.", "stop talking", "be quiet"])
def test_commands(text):
    assert classify(text) == "stop" and not passes_over_speech(text)


@pytest.mark.parametrize("text", ["wait", "Wait!", "hold on", "hang on", "one second"])
def test_wait_commands(text):
    """K2 (review s.6.2): Wait / Hold on is its own class: a temporary pause."""
    assert classify(text) == "wait" and not passes_over_speech(text)


@pytest.mark.parametrize(
    "text",
    [
        "Why?",
        "Which team?",
        "I disagree",
        "No",
        "no.",
        "yes",
        "Right?",
        "Really?",
        "Okay but why?",
        "yeah but Newcastle",
        "Newcastle",
        "wait, what about Brentford",
        "stop the press",
        "",
        "...",
        "yeah right",
        "and?",
        "Go on then, why?",
    ],
)
def test_substantive_or_ambiguous_utterances_are_ordinary_turns(text):
    assert classify(text) == "turn" and not passes_over_speech(text)


def test_stop_command_stops_speech_without_a_paid_turn(store):
    async def go():
        st = Stack(store, [reply("unused")])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        return st, await say(st, "Stop.")

    st, spoken = asyncio.run(go())
    assert spoken == "" and st.model.calls == [] and st.replies() == []


def test_an_acknowledgement_that_reached_the_controller_after_overlap_starts_no_turn(store):
    async def go():
        st = Stack(store, [reply("unused")])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        await st.c.on_interrupt()
        return st, await say(st, "yeah")

    st, spoken = asyncio.run(go())
    assert spoken == "" and st.model.calls == []


def test_an_acknowledgement_after_lucy_has_finished_is_an_answer(store):
    """'Yeah' in reply to Lucy's question (not over her speech) is an ordinary turn."""

    async def go():
        st = Stack(store, [reply("Shall I compare them?"), reply("Right, comparing now.")])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        await say(st, "Look at both teams.")
        return st, await say(st, "Yeah.")

    st, spoken = asyncio.run(go())
    assert spoken == "Right, comparing now." and len(st.model.calls) == 2


# ---- the transport's back-channel gate (LiveKit end-of-turn hook)
class FakeSpeech:
    def __init__(self, interrupted=False):
        self.interrupted = interrupted


class FakeActivity:
    def __init__(self):
        self._current_speech = None
        self.committed, self.cancelled = [], 0

    def on_end_of_turn(self, info):
        self.committed.append(info.new_transcript)
        return True

    def _cancel_preemptive_generation(self):
        self.cancelled += 1


class Info:
    def __init__(self, text):
        self.new_transcript = text


def test_the_gate_lets_lucy_carry_on_over_acknowledgements_only():
    from diski9.lucy.voice_worker import install_backchannel_gate

    act = FakeActivity()
    sess = type("S", (), {"_activity": act})()
    passed = []
    assert install_backchannel_gate(sess, passes_over_speech, lambda: passed.append(1))
    act._current_speech = FakeSpeech()  # Lucy speaking or preparing
    assert sess._activity.on_end_of_turn(Info("yeah")) is False  # she carries on
    assert sess._activity.on_end_of_turn(Info("go on")) is False
    assert sess._activity.on_end_of_turn(Info("stop")) is True  # commands take the turn
    assert sess._activity.on_end_of_turn(Info("Why?")) is True
    assert sess._activity.on_end_of_turn(Info("I disagree")) is True
    act._current_speech = None  # Lucy finished: "yeah" is an answer
    assert sess._activity.on_end_of_turn(Info("yeah")) is True
    act._current_speech = FakeSpeech(interrupted=True)
    assert sess._activity.on_end_of_turn(Info("yeah")) is True
    assert act.committed == ["stop", "Why?", "I disagree", "yeah", "yeah"]
    assert len(passed) == 2 and act.cancelled == 2


def test_the_gate_never_blocks_a_turn_on_its_own_error():
    from diski9.lucy.voice_worker import install_backchannel_gate

    act = FakeActivity()
    sess = type("S", (), {"_activity": act})()

    def broken(text):
        raise RuntimeError("bug")

    install_backchannel_gate(sess, broken)
    act._current_speech = FakeSpeech()
    assert sess._activity.on_end_of_turn(Info("yeah")) is True


def test_the_gate_reports_when_the_sdk_shape_is_not_there():
    from diski9.lucy.voice_worker import install_backchannel_gate

    assert install_backchannel_gate(type("S", (), {})(), passes_over_speech) is False


@needs_voice_sdk  # CI #246: needs the pinned SDK
def test_the_gate_matches_the_pinned_livekit_end_of_turn_hook():
    """The installed SDK still has the hook, the current-speech attribute and the
    preemptive-cancel method the gate relies on, and its own min-words branch returns
    False from the same hook (the behaviour the gate reuses). Pinned: 1.9.1."""
    import inspect

    from livekit.agents.version import __version__
    from livekit.agents.voice.agent_activity import AgentActivity

    assert __version__ == "1.9.1"
    src = inspect.getsource(AgentActivity.on_end_of_turn)
    assert "min_words" in src and "return False" in src
    assert hasattr(AgentActivity, "_cancel_preemptive_generation")
    init = inspect.getsource(AgentActivity.__init__)
    assert "self._current_speech" in init


# ================================================================== C2: turn detection
@needs_voice_sdk  # CI #246: needs the pinned SDK
def test_the_worker_registers_the_detector_before_the_server_starts(monkeypatch):
    """R2 corrected: ``prepare_worker`` (called by ``worker.run`` with Talk on) registers
    the runner, so LiveKit's server creates the inference executor; ``prewarm`` is the
    job-process setup function."""
    import subprocess
    import sys

    code = (
        "from livekit.agents.inference_runner import _InferenceRunner as R\n"
        "import diski9.lucy.worker\n"
        "before = sorted(R.registered_runners)\n"
        "from diski9.lucy import voice_worker as VW\n"
        "class S: setup_fnc = None\n"
        "s = S(); VW.prepare_worker(s)\n"
        "print(before, sorted(R.registered_runners), s.setup_fnc is VW.prewarm)\n"
    )
    r = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", code],
        capture_output=True,
        text=True,
        env={**__import__("os").environ, "LIVEKIT_REMOTE_EOT_URL": ""},
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == (
        "[] ['lk_end_of_utterance_en', 'lk_end_of_utterance_multilingual'] True"
    )


@needs_voice_sdk  # CI #246: needs the pinned SDK
def test_the_real_livekit_server_creates_the_executor_once_registered():
    """The SDK's own rule (worker.py): an inference executor exists only for runners
    registered when the server is built. Checked against the installed source."""
    import inspect

    from livekit.agents import worker as lkw

    src = inspect.getsource(lkw)
    assert "if len(_InferenceRunner.registered_runners) > 0:" in src


def test_worker_run_prepares_the_detector_only_with_talk_on():
    import inspect

    from diski9.lucy import worker as W

    src = inspect.getsource(W.run)
    assert src.index("prepare_worker(server)") < src.index("cli.run_app(server)")
    assert "voice_enabled()" in src


def test_a_remote_end_of_turn_service_is_refused(monkeypatch):
    from diski9.lucy import voice_worker as VW
    from diski9.lucy.voice_config import VoiceUnavailable

    monkeypatch.setenv("LIVEKIT_REMOTE_EOT_URL", "https://example.invalid")
    with pytest.raises(VoiceUnavailable):
        VW.turn_detector_ready()


def test_the_launcher_never_passes_a_remote_end_of_turn_setting():
    assert any("LIVEKIT_REMOTE_EOT_URL".startswith(p) for p in L.STRIP)


def test_detector_health_degrades_then_stops_talk():
    from diski9.lucy.voice_worker import DETECTOR_MAX_FAILURES, DetectorHealth

    told, stopped = [], []
    h = DetectorHealth(lambda: told.append(1), lambda: stopped.append(1))
    h.failed()
    h.ok()
    h.failed()
    assert told == [1] and stopped == []  # told once, recovered in between
    for _ in range(DETECTOR_MAX_FAILURES):
        h.failed()
    assert stopped and h.total_failures == DETECTOR_MAX_FAILURES + 2


@needs_voice_sdk  # CI #246: needs the pinned SDK
def test_a_failed_prediction_is_answered_not_finished_never_a_silent_commit():
    from diski9.lucy import voice_worker as VW

    async def go():
        from livekit.agents import llm

        told, stopped = [], []
        health = VW.DetectorHealth(lambda: told.append(1), lambda: stopped.append(1))
        GTD = VW.classes()["GuardedTurnDetector"]
        d = GTD.__new__(GTD)  # no job context offline: the parent's model is replaced
        d.health = health

        async def boom(self, chat_ctx, *, timeout=3):
            raise RuntimeError("no inference executor")

        import livekit.plugins.turn_detector.multilingual as M

        orig = M.MultilingualModel.predict_end_of_turn
        M.MultilingualModel.predict_end_of_turn = boom
        try:
            chat = llm.ChatContext()
            chat.add_message(role="user", content="So if we look at the")
            p = await d.predict_end_of_turn(chat)
        finally:
            M.MultilingualModel.predict_end_of_turn = orig
        return p, told, stopped

    p, told, stopped = asyncio.run(go())
    assert p == 0.0 and told == [1] and stopped == []


def _model_files_present() -> bool:
    try:
        from huggingface_hub import try_to_load_from_cache

        return isinstance(try_to_load_from_cache("livekit/turn-detector", "model_q8.onnx",
                                                 revision="v0.4.1-intl"), str) or \
            isinstance(try_to_load_from_cache("livekit/turn-detector", "onnx/model_q8.onnx",
                                              revision="v0.4.1-intl"), str)  # fmt: skip
    except Exception:  # noqa: BLE001
        return False


needs_model = pytest.mark.skipif(
    not _model_files_present(), reason="turn-detector model files not on this machine"
)


@needs_model
def test_the_preflight_selfcheck_runs_the_real_model_locally():
    from diski9.lucy.voice_worker import detector_selfcheck

    out = detector_selfcheck()
    assert out["complete"] > 0.011 > out["unfinished"]


@needs_model
def test_the_real_detector_through_livekits_inference_process():
    """The executor the worker creates (``InferenceProcExecutor`` with the registered
    runners), started as LiveKit starts it, answering the guarded detector: unfinished
    sentences fall below the model's threshold (LiveKit then waits the maximum delay -
    no 0.5 s fragmentation), complete ones are above it. Synthetic text only."""
    from diski9.lucy import voice_worker as VW

    async def go():
        import multiprocessing as mp

        from livekit.agents import llm
        from livekit.agents.inference_runner import _InferenceRunner
        from livekit.agents.ipc.inference_proc_executor import InferenceProcExecutor

        VW.turn_detector_ready()
        ex = InferenceProcExecutor(runners=_InferenceRunner.registered_runners,
                                   initialize_timeout=120, close_timeout=5,
                                   memory_warn_mb=2000, memory_limit_mb=0, ping_interval=5,
                                   ping_timeout=60, high_ping_threshold=2.5,
                                   mp_ctx=mp.get_context("spawn"),
                                   loop=asyncio.get_running_loop(),
                                   http_proxy=None)  # fmt: skip
        await ex.start()
        await ex.initialize()
        try:
            health = VW.DetectorHealth(lambda: None, lambda: None)
            GTD = VW.classes()["GuardedTurnDetector"]
            import livekit.plugins.turn_detector.base as B

            d = GTD.__new__(GTD)
            B.EOUModelBase.__init__(d, model_type="multilingual", inference_executor=ex)
            d.health = health
            await VW.detector_probe(d, health)  # the Talk start probe passes

            async def p(text):
                chat = llm.ChatContext()
                chat.add_message(role="assistant", content="What would you like to know?")
                chat.add_message(role="user", content=text)
                return await d.predict_end_of_turn(chat)

            out = {t: await p(t) for t in UNFINISHED + FINISHED}
            return out, health.total_failures
        finally:
            await ex.aclose()

    out, failures = asyncio.run(go())
    assert failures == 0
    for t in UNFINISHED:
        assert out[t] < 0.011, (t, out[t])
    for t in FINISHED:
        assert out[t] > 0.011, (t, out[t])


UNFINISHED = [
    "What do Power and Tempo say about Brentford against",
    "I think the thing about Newcastle is that",
    "So if we look at the",
    "Could you compare the two teams and",
]
FINISHED = [
    "What do Power and Tempo say about Brentford against Newcastle?",
    "I disagree.",
    "Tell me about the tempo rating for this match.",
    "Why do you rate Newcastle higher?",
]


# ================================================================== C5: timings
def test_each_stage_is_measured_separately_and_labelled():
    tl = V.TurnTimeline(clock=lambda: 0)
    for name, at in (
        ("speech_end", 10.0),
        ("turn_start", 10.6),
        ("engine_start", 10.61),
        ("reply_released", 12.0),
        ("first_audio", 12.4),
        ("engine_done", 13.1),
        ("interrupt", 14.0),
        ("playback_stopped", 14.3),
        ("playout_end", 14.3),
    ):
        tl.mark(name, at)
    m = tl.measures()
    assert m["commit_delay_server_s"] == 0.6
    assert m["engine_s"] == 2.49
    assert m["first_audio_server_s"] == 2.4
    assert m["first_substantive_release_proxy_s"] == 2.0
    assert m["interruption_server_s"] == 0.3
    assert m["playout_end_server_s"] == 4.3
    assert not any(k.startswith("browser") for k in m)  # never inferred from the server


def test_the_controller_fills_speech_end_and_engine_marks(store):
    async def go():
        st = Stack(store, [reply("Brookvale.")])
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        st.c.user_speech_end = time.time() - 0.4
        tl = V.TurnTimeline(clock=time.time)
        out = [x async for x in st.c.respond("Who wins?", timeline=tl)]
        for _ in range(30):
            await asyncio.sleep(0.01)
        return tl, out

    tl, out = asyncio.run(go())
    for k in ("speech_end", "turn_start", "engine_start", "engine_done", "reply_released"):
        assert tl.has(k), k  # WP-A: the speech end is a wall-clock (LiveKit) mark
    m = tl.measures()
    assert 0.3 < m["commit_delay_server_s"] < 2 and m["engine_s"] is not None


def test_the_worker_wires_session_events_for_timings():
    import inspect

    from diski9.lucy import voice_worker as VW

    # K1: the handlers moved to ``watch_session_states`` (shared with the real-SDK harness)
    assert "watch_session_states(session, controller)" in inspect.getsource(VW.talk_entrypoint)
    src = inspect.getsource(VW.watch_session_states)
    assert '@session.on("agent_state_changed")' in src and "user_speech_end" in src


# ================================================================== C6: reconcile
def summary(**over):
    s = {"unsettled_lookups": [], "unsettled_voice": [], "charged_usd": "0.680914"}
    return s | over


def acc(missing=0):
    return {
        "missing_or_partial": [{"lookup": str(i)} for i in range(missing)],
        "missing_usd": "0.311629" if missing else "0",
    }


PROG = {"programme_spent": Decimal("3.595470"), "open_usd": Decimal(0)}


def test_reconcile_shows_the_sessions_own_cap():
    assert L.session_cap({"session_cap_usd": "2.50"}) == Decimal("2.50")
    # older records (before C6 recorded the cap) had the US$3.00 cap of the time - never
    # today's maximum (K6)
    assert L.session_cap({}) == L.HISTORICAL_SESSION_CAP_USD == Decimal("3.00")


def test_a_settled_session_that_lost_exchanges_names_the_functional_failure():
    checks = L.reconcile_checks(summary(), acc(25), PROG, None, None,
                                {"session_cap_usd": "2.50"})  # fmt: skip
    lines = L.verdict_lines(checks)
    assert lines[0].startswith("CHECK FAILED (functional): charged_exchanges_saved - 25 ")
    assert lines[-1].startswith("FINANCIAL: SETTLED within every limit. FUNCTIONAL: CHECK "
                                "FAILED")  # fmt: skip
    assert all("financial" not in x for x in lines[:-1])


def test_financial_failures_are_named():
    checks = L.reconcile_checks(summary(charged_usd="2.60", unsettled_voice=["v"]), acc(0),
                                PROG, None, None, {"session_cap_usd": "2.50"})  # fmt: skip
    lines = L.verdict_lines(checks)
    assert "CHECK FAILED (financial): voice_reservations_settled - 1 unsettled" in lines[0]
    assert "within_session_cap - charged US$2.60 of the US$2.50 session cap" in lines[1]
    assert lines[-1] == "FINANCIAL: CHECK FAILED (see above). Not reconciled."


def test_a_clean_session_reconciles_and_the_timeline_is_diagnostic_only():
    checks = L.reconcile_checks(summary(), acc(0), PROG, None, {"matches_ledger": False},
                                {"session_cap_usd": "2.50"})  # fmt: skip
    lines = L.verdict_lines(checks)
    assert lines[-1] == "RECONCILED" and lines[0].startswith("NOTE (diagnostic)")


def test_the_retry_session_figures_reconcile_financially_but_not_functionally():
    """The Gate L1 retry record (P9-CP98-L1-RETRY1): US$0.680914 under its US$2.50 cap,
    everything settled, 30 charged exchanges unsaved (R1). Not rewritten - re-read."""
    checks = L.reconcile_checks(summary(), acc(30), PROG, None, {"matches_ledger": True},
                                {"session_cap_usd": "2.50"})  # fmt: skip
    fin = [c for c in checks if c["kind"] == "financial"]
    assert all(c["ok"] for c in fin)
    assert "US$2.50 session cap" in fin[2]["detail"]


def test_reconcile_prints_the_marker_cap_not_the_default():
    import inspect

    src = inspect.getsource(L.cmd_reconcile)
    assert '"session_cap_usd": str(cap)' in src and "str(SESSION_CAP_USD)" not in src


# ================================================================== the Gate L1 fixture
def test_fixture_check_reports_power_and_tempo_readiness(store):
    rows = L.fixture_report(store, "Brookvale", "Ashford")
    (r,) = rows
    assert r["fixture_id"] == D.MAIN and r["research_state"] == "A" and r["ready"] is True
    assert sorted(r["teams_with_values"]) == ["Ashford", "Brookvale"]
    assert L.fixture_report(store, "Brentford", "Newcastle") == []


def test_fixture_check_is_read_only_and_calls_nothing(store, monkeypatch):
    import socket

    def no_network(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    assert L.fixture_report(store, "Glenmoor", "Carrow")[0]["ready"] in (True, False)


def test_turn_result_resume_time_reaches_the_reply_json():
    from diski9.lucy.worker import _resume

    at = datetime(2026, 12, 20, 12, 5, tzinfo=UTC)
    assert _resume(TurnResult("refused", reason="runaway_guard", resume_at=at)) == {
        "resume_at": "2026-12-20T12:05:00+00:00"
    }
    assert _resume(TurnResult("completed")) == {}


# ================================================================== readiness review
async def _turn_with_transport_cut(st, text, gate, *, change_to=None):
    """Lucy is answering; the owner presses Stop (or changes match): the controller
    silences the turn and LiveKit cuts its speech (the consumer goes away)."""
    task = asyncio.ensure_future(st.c.respond(text).__anext__())
    for _ in range(30):
        await asyncio.sleep(0.01)
    if change_to is not None:
        st.ctx.update({"kind": "match", "fixture_id": change_to, "seq": st.ctx.seq + 1})
    st.c.stop_speaking()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
        await task
    gate.set()
    for _ in range(80):
        await asyncio.sleep(0.01)


def _gated_script(gate, first, *rest):
    steps = [tool("team_ratings"), first, *rest]

    def script(instructions, items, tools):
        if not gate.is_set() and len(steps) == 2 + len(rest):
            gate.wait(3)
        return steps.pop(0)

    return script


def test_the_stop_control_silences_but_the_analysis_completes_and_is_saved(store):
    gate = threading.Event()

    async def go():
        st = Stack(store, _gated_script(gate, reply("Ashford are first on Power.")))
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        await _turn_with_transport_cut(st, "What do Power and Tempo say?", gate)
        return st

    st = asyncio.run(go())
    (r,) = st.replies()
    assert r["status"] == "completed" and r["saved"] is True and r["fixture_id"] == D.MAIN
    assert len(st.model.calls) == 2  # the analysis finished (tool, then reply)
    # K2 (review s.6.1): Stop keeps the answer; nothing is spoken or recorded as lost
    # until the owner re-engages ("go on" delivers it; something new releases it)
    assert st.c.pause == "stop" and st.c.questions[0].outcome is None
    turns = st.session().thread(D.MAIN).turns
    assert [t.role for t in turns] == ["owner", "lucy"]


def test_after_the_stop_control_go_on_delivers_the_kept_answer_without_a_new_call(store):
    gate = threading.Event()

    async def go():
        st = Stack(store, _gated_script(gate, reply("Ashford are first on Power.")))
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        await _turn_with_transport_cut(st, "What do Power and Tempo say?", gate)
        out = "".join([c async for c in st.c.respond("go on")])
        return st, out

    st, out = asyncio.run(go())
    assert "Ashford are first on Power." in out and len(st.model.calls) == 2
    assert st.c.pause is None and st.c.questions[0].outcome == "answered_spoken"


def test_after_the_stop_control_a_new_question_releases_the_kept_answer(store):
    gate = threading.Event()

    async def go():
        st = Stack(store, _gated_script(gate, reply("Ashford are first on Power."),
                                        reply("Brookvale.")))  # fmt: skip
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        await _turn_with_transport_cut(st, "What do Power and Tempo say?", gate)
        out = "".join([c async for c in st.c.respond("Who wins it?")])
        for _ in range(40):
            await asyncio.sleep(0.01)
        return st, out

    st, out = asyncio.run(go())
    assert "Ashford" not in out and "Brookvale." in out  # not played (review s.6.2)
    assert st.c.questions[0].outcome == "stopped"
    turns = st.session().thread(D.MAIN).turns
    assert turns[2].role == "notice" and turns[2].text == V.UNSPOKEN_NOTICE


def test_a_match_change_mid_answer_keeps_it_on_its_match_and_history_says_unheard(store):
    gate = threading.Event()

    async def go():
        st = Stack(store, _gated_script(gate, reply("Ashford are first on Power."),
                                        reply("Glenmoor are the stronger side."),
                                        reply("Brookvale, as before.")))  # fmt: skip
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        await _turn_with_transport_cut(st, "What do Power and Tempo say?", gate,
                                       change_to=D.OTHER)  # fmt: skip
        await say(st, "And this match?")
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": st.ctx.seq + 1})
        await say(st, "Back to the first one: who wins?")
        return st

    st = asyncio.run(go())
    first, second, third = [r for r in st.replies() if r["status"] != "notice"]
    assert first["fixture_id"] == D.MAIN and first["saved"] is True
    assert second["fixture_id"] == D.OTHER and third["fixture_id"] == D.MAIN
    other_items = json.dumps(st.model.calls[2]["items"])
    assert "Ashford are first on Power." not in other_items  # nothing stale on the new match
    assert "team ratings" not in json.dumps(second["checked"])
    back = json.dumps(st.model.calls[3]["items"])
    assert "Ashford are first on Power." not in back  # the unheard reply is not implied
    from diski9.lucy.engine import UNHEARD_NOTE

    assert UNHEARD_NOTE[:20] in back


def test_a_transport_cut_alone_no_longer_supersedes_the_running_turn(store):
    """K2 (was: a barge-in by voice activity and a cut superseded the turn). The
    controller owns the question: the analysis completes once and the answer is owed."""
    gate = threading.Event()

    async def go():
        st = Stack(store, _gated_script(gate, reply("unused")))
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        task = asyncio.ensure_future(st.c.respond("Who wins?").__anext__())
        for _ in range(30):
            await asyncio.sleep(0.01)
        await st.c.on_interrupt()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
            await task
        gate.set()
        for _ in range(80):
            await asyncio.sleep(0.01)
        return st

    st = asyncio.run(go())
    (r,) = st.replies()
    assert r["status"] == "completed" and len(st.model.calls) == 2
    assert st.c.questions[0].outcome is None  # still owed


def test_lasting_refusals_are_spoken_once_then_shown(store):
    import dataclasses

    async def go():
        cfg = dataclasses.replace(evaluation_config(), daily_fact_checks=1)
        st = Stack(store, lambda *a: reply("Noted."), config=cfg)
        st.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        await st.c.set_mode("talk")
        return st, [await say(st, f"Point {i}.") for i in range(4)]

    st, spoken = asyncio.run(go())
    assert spoken[0] == "Noted."
    assert spoken[1].startswith("Today's conversation limit has been reached")
    assert spoken[2] == spoken[3] == ""  # no further synthesis for the same refusal
    shown = [s for s in st.states if s.get("reason") == "daily_limit"]
    assert len(shown) == 3 and all(s["notice"] for s in shown)


def test_speech_end_source_is_labelled():
    tl = V.TurnTimeline(clock=lambda: 0)
    assert tl.measures()["speech_end_source"] is None
    tl.mark("speech_end", 1.0)
    assert tl.measures()["speech_end_source"] == "message_metrics"
    tl.speech_end_source = "vad_speech_end"
    assert tl.measures()["speech_end_source"] == "vad_speech_end"


def test_the_worker_uses_the_vad_speech_end_not_the_event_time():
    import inspect

    from diski9.lucy import voice_worker as VW

    src = inspect.getsource(VW.watch_session_states)  # K1: moved from talk_entrypoint
    assert 'getattr(ev, "speech_timestamp", None)' in src and '"state_change"' in src


def test_preflight_states_the_evaluation_profile():
    ep = L.evaluation_profile()
    assert ep == {
        "profile": "dev",
        "chat_admission": 30,
        "talk_admission": 45,
        "window_s": 600,
        "daily_lookups": 108,
        "conversation_counts_daily": True,
    }


def test_preflight_requires_enough_lookups_left_today_and_never_relaxes():
    # the owner's position on 16 Dec 2026: 30 used of 108 leaves 78
    assert L.daily_check(30, 108) == (78, [])
    assert L.daily_check(73, 108) == (35, [])
    assert L.daily_check(74, 108)[1]  # 34 left: refused (35 still required)
    assert L.daily_check(0, 40) == (40, [])
    assert L.daily_check(5, 40) == (35, [])
    left, problems = L.daily_check(6, 40)
    assert left == 34 and "only 34 of today's 40 lookups are left" in problems[0]
    assert "not raised" in problems[0]
    assert L.daily_check(50, 40)[0] == 0


def test_fixture_ranking_prefers_ready_researched_portfolio_matches():
    rows = [
        {"fixture_id": 1, "ready": False, "kickoff": "a"},
        {"fixture_id": 2, "ready": True, "research_runs": 0, "kickoff": "b"},
        {
            "fixture_id": 3,
            "ready": True,
            "research_runs": 2,
            "research_current": True,
            "in_portfolio": True,
            "kickoff": "c",
        },
        {"fixture_id": 4, "ready": True, "research_runs": 1, "kickoff": "a"},
    ]
    assert [r["fixture_id"] for r in L.rank_fixtures(rows)] == [3, 4, 2, 1]


def test_fixture_list_covers_every_upcoming_stored_fixture(store):
    rows = L.fixture_report(store, "", "")
    assert len(rows) >= 2 and {D.MAIN, D.OTHER} <= {r["fixture_id"] for r in rows}
