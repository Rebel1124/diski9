"""CP9.8 Gate L1 corrections: the revised Gate L1 simulations (P9-CP98-L1-CORR-AUTH s.9).

The Gate L1 retry showed the earlier simulations ran with the guard off (the code default),
not the launcher's evaluation profile. These run the REAL stack - ``VoiceController``,
``TextBridge``, ``TextHandler``, the turn engine, ``budget.check`` with the launcher's
``dev`` profile through ``BudgetConfig.from_env`` (frequency guard 30 Chat / 45 Talk on
one count, daily limit 40, in-flight limit) - and a real ``VoiceMeter`` at the approved
voice prices, all on one controlled clock, with the session ceiling set as the launcher
sets it (month-to-date + the US$2.50 cap; month-to-date 0 here). Scripted model, no
provider, no network. Usage per call is the Stage B planning figures.

* A - the intended Gate L1 card: 22 prompts + 10 interruptions spoken as their own turns.
* B - 40 natural-pace utterances: questions, short substantive turns, acknowledgements
  over Lucy's speech, "stop", real barge-ins, about 14 minutes.
* C - abnormal activity: 70 utterances in 6 minutes. The guard and the daily limit refuse;
  nothing passes the cap.
* D - the retry replayed: its 39 utterances, fragmented as R2 fragmented them, against
  the old shared 30 guard, and then whole (C2) against the corrected guard.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from datetime import timedelta
from decimal import Decimal

import pytest

import tests.demo_store as D
from diski9.football_tools import FootballStore
from diski9.lucy import voice as V
from diski9.lucy.demo import demo_owner, demo_runtime
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.model import FunctionCall, ModelStep, ScriptedModel
from diski9.lucy.sessions import SessionStore
from diski9.lucy.talk_context import TalkContext, stored_fixture
from diski9.lucy.utterance import classify, passes_over_speech
from diski9.lucy.voice_budget import VoiceMeter
from diski9.lucy.web import signed_metadata
from diski9.lucy.worker import REPLY_TOPIC, TextBridge, TextHandler
from diski9.match_research import budget
from diski9.research_providers import voice_pricing as vp
from diski9.research_service.settings import TrustedOwner

SECRET = "s" * 40
CAP = Decimal("2.50")


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    for k in (
        "LUCY_RUNAWAY_MAX_CALLS",
        "LUCY_TALK_RUNAWAY_MAX_CALLS",
        "LUCY_RUNAWAY_WINDOW_S",
    ):
        monkeypatch.delenv(k, raising=False)
    from tests.test_cp98l1_corrections import launcher_limits

    launcher_limits(monkeypatch)  # the launcher's profile and daily allowance (108)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp98l1sim") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def usage(inp, cached, out):
    return {"openai_input": inp - cached, "openai_cached_input": cached, "openai_output": out}


# per-turn model work (Stage B planning figures, test_cp98b_l1_budget)
ORDINARY = [ModelStep(text="Brookvale edge it at home, but only just. Ashford travel well.",
                      usage=usage(11_500, 8_400, 300))]  # fmt: skip
ANALYTICAL = [ModelStep(calls=(FunctionCall("c1", "team_ratings", {}),),
                        usage=usage(12_000, 8_400, 60)),
              ModelStep(text="On Power, Ashford are first and Brookvale fourth; on Tempo, "
                        "Brookvale are the slowest side, which barely moves the goals.",
                        usage=usage(14_400, 8_400, 340))]  # fmt: skip


class Session:
    """One Talk session on a controlled clock: the real stack plus a real VoiceMeter."""

    def __init__(self, store, *, cap=CAP, config=None):
        self.t = {"s": 0.0}
        t0 = D.NOW
        self.now = lambda: t0 + timedelta(seconds=self.t["s"])
        cfg = config or budget.BudgetConfig.from_env()
        self.cfg = dataclasses.replace(cfg, monthly_ceiling_usd=cap)  # month-to-date 0
        self.rt = dataclasses.replace(demo_runtime(store, self.now), config=self.cfg)
        self.steps: list = []
        self.model = ScriptedModel(lambda *a: self.steps.pop(0))
        self.h = TextHandler(self.rt, self.model, store, sessions=SessionStore(
            self.now, history=InMemoryConversationStore(self.now)))  # fmt: skip
        self.owner = demo_owner().user_id
        self.repo = self.rt.repo_for(TrustedOwner(self.owner, established_by="server_session"))
        self.sent = []
        m = signed_metadata(self.owner, "sid", "lucy", room="lucy-r", mode="talk")
        self.bridge = TextBridge(self.h, m, self.send)
        self.ctx = TalkContext(stored_fixture(store))
        self.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        self.meter = VoiceMeter(repo=self.repo, config=self.cfg, clock=self.now,
                                monotonic=lambda: self.t["s"], owner_id=self.owner,
                                assistant="lucy", pricing=vp.VoicePricing(vp.APPROVED),
                                authorise=lambda: None)  # fmt: skip
        self.states = []
        self.c = V.VoiceController(bridge=self.bridge, meter=self.meter,
                                   publish_state=self.states.append,
                                   set_audio_input=lambda on: None, context=self.ctx,
                                   wall=lambda: self.now().timestamp())  # fmt: skip
        self.events = []  # (t, utterance, outcome)
        self.audio_stops = []

    async def send(self, text, topic):
        self.sent.append((topic, json.loads(text)))

    def replies(self):
        return [r for t, r in self.sent if t == REPLY_TOPIC]

    def listen(self, seconds):
        """The owner and Lucy talk for ``seconds``: recognition is metered on the clock."""
        for _ in range(int(seconds)):
            self.meter.admit_audio(1.0)
            self.t["s"] += 1
            if self.meter.tick() == "stop_audio":
                self.audio_stops.append((self.t["s"], self.meter.stop_reason))
                return False
        return True

    async def utter(self, text, work=None, *, over_speech=False, barge=False):
        """One owner utterance as the transport delivers it (C3 gate: an acknowledgement
        over Lucy's speech never reaches the controller)."""
        if over_speech and passes_over_speech(text):
            self.events.append((self.t["s"], text, "carried_on"))
            return ""
        if barge:
            await self.c.on_interrupt()
        before = len(self.replies())
        self.steps[:] = list(work or [])
        out = "".join([x async for x in self.c.respond(text)]).strip()
        for _ in range(4):
            await asyncio.sleep(0)
        if out and not self.meter.authorise_tts(len(out)):
            self.events.append((self.t["s"], text, "speech_refused"))
        new = self.replies()[before:]
        outcome = new[-1]["reason"] or new[-1]["status"] if new else classify(text)
        self.events.append((self.t["s"], text, outcome))
        return out

    def peak_window(self):
        """The most counted conversation reservations in any 600 s window."""
        times = sorted(r["at"] for r in self.repo.ledger if r["operation"] == "lookup"
                       and r["units"].get("kind") == "reservation")  # fmt: skip
        best = 0
        for i, t in enumerate(times):
            best = max(best, sum(1 for u in times[i:] if (u - t).total_seconds() < 600))
        return best

    def summary(self):
        self.meter.close()
        s = self.repo.usage_summary(self.now(), self.cfg, user_id=self.owner)
        th = self.h.sessions.open(self.owner, "lucy").thread(D.MAIN)
        lookups = [r for r in self.repo.ledger if r["operation"] == "lookup"]
        return {
            "minutes": round(self.t["s"] / 60, 1),
            "utterances": len(self.events),
            "paid_turns": sum(1 for r in lookups if r["units"].get("kind") == "reservation"),
            "completed": sum(1 for r in self.replies() if r["status"] == "completed"),
            "saved": sum(1 for r in self.replies() if r.get("saved") is True),
            "unsaved": sum(1 for r in self.replies() if r.get("saved") is False),
            "refused": [r["reason"] for r in self.replies() if r["status"] == "refused"],
            "carried_on": sum(1 for e in self.events if e[2] == "carried_on"),
            "stops": sum(1 for e in self.events if e[2] in ("stop", "wait")),  # K2: two kinds
            "peak_600s": self.peak_window(),
            "charged_usd": s["committed_usd"],
            "voice_usd": s["voice"]["settled_cap_relevant_usd"],
            "saved_turns": len(th.turns),
            "audio_stops": self.audio_stops,
        }


def run(store, plan, **kw):
    async def go():
        s = Session(store, **kw)
        assert await s.c.set_mode("talk")
        for gap, text, work, flags in plan:
            if not s.listen(gap):
                break
            await s.utter(text, work, **flags)
        return s, s.summary()

    return asyncio.run(go())


def card_plan():
    """A: the Gate L1 test card - 22 prompts, 10 of them cut into, each cut-in its own
    turn; about 13 minutes."""
    plan = []
    for i in range(22):
        work = ANALYTICAL if i % 3 == 2 else ORDINARY
        plan.append((30, f"Prompt {i + 1}: what about this part of the match?", work, {}))
        if i % 2 == 1 and len([p for p in plan if p[3].get("barge")]) < 10:
            plan.append((6, f"Hang on, what about point {i}?", ORDINARY, {"barge": True}))
    return plan


def natural_plan():
    """B: 40 natural-pace utterances, about 14 minutes."""
    q = [(22, f"Question {i}: how do you read this side?", ANALYTICAL if i % 4 == 0
          else ORDINARY, {}) for i in range(24)]  # fmt: skip
    short = [(12, t, ORDINARY, {}) for t in ("Why?", "Which team?", "I disagree.",
                                             "Really?")]  # fmt: skip
    acks = [(5, t, None, {"over_speech": True}) for t in ("yeah", "mm-hmm", "right",
                                                          "okay", "go on", "I see")]  # fmt: skip
    # K2: "Wait." now holds Lucy until "go on" or her name (review s.6.2), so a plan that
    # carries straight on after it would leave the rest unanswered by design; the capacity
    # card uses two Stops (Stop re-engages on the next question). Wait: test_k2_controller
    stops = [(4, t, None, {}) for t in ("Stop.", "Stop talking.")]
    barges = [(8, f"Sorry, but what about {t}?", ORDINARY, {"barge": True})
              for t in ("Newcastle's press", "the draw", "Tempo", "home form")]  # fmt: skip
    plan, extra = [], short + acks + stops + barges
    for i, item in enumerate(q):
        plan.append(item)
        if i < len(extra):
            plan.append(extra[i])
    plan += extra[len(q) :]
    assert len(plan) == 40
    return plan


def test_A_the_gate_l1_card_completes_within_every_safeguard(store):
    s, out = run(store, card_plan())
    print("\nA (Gate L1 card):", out)
    assert out["utterances"] == 32 and out["paid_turns"] == 32
    assert out["completed"] == out["saved"] == 32 and out["refused"] == []
    assert out["peak_600s"] < 45  # the Talk threshold (the old shared 30 could bind)
    assert out["charged_usd"] < Decimal("2.00") and not out["audio_stops"]
    assert out["saved_turns"] == 64  # every exchange saved to the selected match


def test_B_forty_natural_utterances_are_accommodated(store):
    s, out = run(store, natural_plan())
    print("\nB (40 natural-pace utterances):", out)
    assert out["utterances"] == 40
    assert out["carried_on"] == 6 and out["stops"] == 2  # no paid turn for either
    assert out["paid_turns"] == 32 and out["completed"] == out["saved"] == 32
    assert out["refused"] == [] and out["peak_600s"] < 45
    assert out["charged_usd"] < CAP and not out["audio_stops"]


def test_C_abnormal_activity_is_refused_and_never_passes_the_cap(store):
    plan = [(5, f"Runaway {i}.", ORDINARY, {}) for i in range(70)]
    s, out = run(store, plan)
    print("\nC (70 utterances in about 6 minutes):", out)
    assert out["paid_turns"] == 45 and set(out["refused"]) == {"runaway_guard"}
    assert len(out["refused"]) == 25 and out["charged_usd"] <= CAP


def test_C_day_the_daily_allowance_binds_at_108_shared_by_chat_and_talk(store):
    """A long day at a pace the rolling window allows (a turn every 21 s, under Chat's 30
    per 600 s, so the typed turns are not refused by the window), spoken and typed turns
    mixed: 108 admitted, the 109th and 110th refused by the
    daily allowance. The month ceiling is lifted for this check only (each turn is real
    ledger money; at US$2.50 the cap would end it first)."""
    cfg = budget.BudgetConfig.from_env()
    assert cfg.daily_fact_checks == 108

    async def go():
        s = Session(store, cap=Decimal("20"), config=cfg)
        assert await s.c.set_mode("talk")
        for i in range(110):
            s.listen(21)
            if i % 10 == 9:  # every tenth a typed message in the same room
                s.steps[:] = list(ORDINARY)
                await s.bridge.on_message(
                    s.owner,
                    json.dumps({"text": f"Typed {i}", "rid": f"r{i}", "fixture_id": D.MAIN}),
                )
            else:
                await s.utter(f"Spoken {i}.", ORDINARY)
        return s, s.summary()

    s, out = asyncio.run(go())
    print("\nC-day (110 turns, about 38 minutes):", out)
    assert out["paid_turns"] == 108 and out["peak_600s"] < 30
    assert out["refused"] == ["daily_limit", "daily_limit"]
    reservations = [r for r in s.repo.ledger if r["operation"] == "lookup"
                    and r["units"].get("kind") == "reservation"]  # fmt: skip
    assert {r["units"].get("channel", "text") for r in reservations} == {"voice", "text"}


def test_A_fast_the_card_at_a_brisk_pace_needs_the_talk_threshold(store):
    """The same 32 turns in about 8 minutes: more than 30 in ten minutes, so the old shared
    30 would have refused the card's last turns; the Talk threshold admits them."""
    plan = [(20 if g == 30 else g, t, w, f) for g, t, w, f in card_plan()]
    _, out = run(store, plan)
    old = dataclasses.replace(budget.BudgetConfig.from_env(), talk_runaway_max_calls=None)
    _, before = run(store, plan, config=old)
    print("\nA-fast:", out, "\nA-fast with the old shared 30:", before)
    assert out["refused"] == [] and out["peak_600s"] > 30
    assert before["refused"] and set(before["refused"]) == {"runaway_guard"}


def test_D_the_retry_replayed_before_and_after_the_corrections(store):
    """R2 + R3: 39 utterances in about 8 minutes. Before: fragments at 0.5 s pauses became
    separate turns and the shared 30 guard refused 9. After: whole utterances, the gate
    passes acknowledgements over Lucy's speech, and the Talk threshold applies."""
    utterances = [(12, f"Long question {i}, with a pause in the middle, about the match.",
                   ORDINARY, {}) for i in range(30)]  # fmt: skip
    utterances += [(6, t, None, {"over_speech": True}) for t in ("yeah",) * 5]
    utterances += [(6, t, ORDINARY, {}) for t in ("Why?", "I disagree.", "Which team?",
                                                  "Really?")]  # fmt: skip
    # before: each long question fragmented into two turns, guard 30 shared (old code)
    frag = []
    for gap, text, work, flags in utterances:
        if flags.get("over_speech"):
            frag.append((gap, text, ORDINARY, {}))  # acknowledgements took the turn too
        elif "pause" in text:
            frag += [(gap, text.split(",")[0] + ",", ORDINARY, {}),
                     (1, text.split(",", 1)[1], ORDINARY, {})]  # fmt: skip
        else:
            frag.append((gap, text, work, flags))
    old = dataclasses.replace(budget.BudgetConfig.from_env(), talk_runaway_max_calls=None)
    _, before = run(store, frag, config=old)
    _, after = run(store, utterances)
    print("\nD before (fragmented, shared 30):", before, "\nD after:", after)
    assert "runaway_guard" in before["refused"]
    assert after["refused"] == [] and after["carried_on"] == 5
    assert after["paid_turns"] == 34 and after["saved"] == 34


# ------------------------------------------------------------------ cost scenarios
# Clarification (P9-CP98-L1-READY2 s.6): runs A-D use short scripted replies (about 60-130
# spoken characters) and fixed per-call usage, so they understate synthesis. These replay
# the Gate L1 card with realistic spoken lengths, history that grows with each exchange up
# to the model window (12 turns), and the Power and Tempo tool result (about 9,400
# characters, ~2,400 tokens, as measured from the tool on the demo match).
SENTENCE = "Ashford rate higher on Power, while Brookvale are the slowest side on Tempo. "


def spoken(chars):
    return (SENTENCE * (chars // len(SENTENCE) + 1))[:chars].rsplit(" ", 1)[0] + "."


def turn_work(i, *, reply_chars, out_tokens, analytical, deep):
    hist = min(i, 12) * 450  # each earlier exchange in the window: ~450 tokens
    base = 9_000 + hist  # instructions, tools, match context and the window
    text = spoken(reply_chars)
    if deep:  # two tools, three calls
        return [
            ModelStep(
                calls=(FunctionCall("c1", "team_ratings", {}),), usage=usage(base, 8_400, 80)
            ),
            ModelStep(
                calls=(FunctionCall("c2", "standings", {"team_id": None}),),
                usage=usage(base + 2_400, 8_400, 80),
            ),
            ModelStep(text=text, usage=usage(base + 4_200, 8_400, out_tokens)),
        ]
    if analytical:
        return [
            ModelStep(
                calls=(FunctionCall("c1", "team_ratings", {}),), usage=usage(base, 8_400, 80)
            ),
            ModelStep(text=text, usage=usage(base + 2_400, 8_400, out_tokens)),
        ]
    return [ModelStep(text=text, usage=usage(base, 8_400, out_tokens))]  # fmt: skip


def scenario_plan(reply_chars, out_tokens, cut_chars):
    plan, n = [], 0
    for i in range(22):
        plan.append((30, f"Prompt {i + 1}: what about this part of the match?",
                     turn_work(n, reply_chars=reply_chars, out_tokens=out_tokens,
                               analytical=i % 3 == 2, deep=i % 8 == 7), {}))  # fmt: skip
        n += 1
        if i % 2 == 1 and i < 20:  # ten cut-ins, as on the card
            plan.append((6, f"Hang on, what about point {i}?",
                         turn_work(n, reply_chars=cut_chars, out_tokens=out_tokens // 2,
                                   analytical=False, deep=False), {"barge": True}))  # fmt: skip
            n += 1
    return plan


@pytest.mark.parametrize("name,reply,out,cut", [
    ("representative", 350, 350, 180),
    ("conservative", 600, 550, 300),
])  # fmt: skip
def test_E_card_cost_with_realistic_speech_and_growing_history(store, name, reply, out, cut):
    s, res = run(store, scenario_plan(reply, out, cut))
    print(f"\nE {name}:", res, "conversation", res["charged_usd"] - res["voice_usd"])
    assert res["charged_usd"] <= CAP  # whatever happens, never past the cap
    if name == "representative":
        assert res["paid_turns"] == 32 and res["refused"] == [] and not res["audio_stops"]
