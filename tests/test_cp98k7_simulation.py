# ruff: noqa: F811
"""CP9.8 K7: representative 20-, 25- and 30-minute Talk sessions, offline, on the REAL stack.

``VoiceController`` + ``TextBridge`` + ``TextHandler`` + the turn engine (K4 recall, K7
output bounds) + ``budget`` reservations and settlement + a real ``VoiceMeter`` at the
approved voice prices, with the launcher's evaluation profile (frequency 30 Chat / 45 Talk
per 600 s on one count, 108 lookups a day) and the K6 evaluation configuration: the session
ceiling is month-to-date + the session allowance (US$6.00 representative Talk; US$10.00
the session maximum), the synthesis allowance is 50,000 characters. Speech goes through
the worker's own synthesis gate (``authorised_text``) and a binding that reports playback
as LiveKit would; a nested fact-check goes through the real fact-check service and budget
over an offline Responses transport.

A session is a natural sequence: questions, analysis with one to three calls, match
switches, general conversation, earlier-discussion recall, subjective disagreement, a
bounded fact-check, typed messages while Talk is on, cut-ins and corrections, Stop and
Resume, Wait and "go on", a room renewal, a switch to Chat and back.

Time is SIMULATED (a controlled clock: listening seconds plus Lucy's speech at about 14
characters a second); it is not measured latency or playback. Token usage per call is a
planning figure (the K3/K4 payloads; Run 3's observed cache share), not provider counts.
No provider, no network, no paid call.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import time
from decimal import Decimal

import pytest

import tests.demo_store as D
from diski9.lucy.model import FunctionCall, ModelStep
from diski9.lucy.voice import authorised_text
from diski9.research_providers.openai_responses import FACT_CHECK, OpenAIResponsesProvider
from diski9.research_providers.workers import ProviderWorkers
from tests.research_fakes import FakeClient, final_response
from tests.test_cp98k2_integration import Binding, vehicle
from tests.test_cp98l1_simulation import Session, env, store  # noqa: F401 - fixtures

PROGRAMME_LEFT = Decimal("10.784278")  # last REPORTED planning positions (not re-verified)
DECEMBER_LEFT = Decimal("14.400258")
SPEECH_CPS = 14.0  # simulated speaking rate (characters a second)
SENT = "Ashford rate higher on Power, while Brookvale are the slowest side on Tempo. "


def spoken(chars):
    return (SENT * (chars // len(SENT) + 1))[:chars].rsplit(" ", 1)[0] + "."


@dataclasses.dataclass(frozen=True)
class Profile:
    """Planning figures for one call (K3/K4 payloads). ``base`` is the first call's input
    with an empty window; each earlier exchange in the window adds ``per_exchange`` up to
    the 12 exchanges Talk keeps; ``cached`` is Run 3's observed cache share."""

    name: str
    base: int = 12_000
    per_exchange: int = 330
    cached: int = 3_100
    tool_tokens: int = 2_400
    recall_tokens: int = 1_000
    reply_chars: int = 350
    out_reply: int = 350
    out_tool: int = 80


REPRESENTATIVE = Profile("representative")
CONSERVATIVE = Profile("conservative", base=14_400, per_exchange=400, cached=0,
                       tool_tokens=2_900, recall_tokens=1_300, reply_chars=600,
                       out_reply=550, out_tool=120)  # fmt: skip


def u(inp, cached, out):
    cached = min(cached, inp)
    return {"openai_input": inp - cached, "openai_cached_input": cached, "openai_output": out}


class Work:
    """The scripted model's steps for one turn (counts each step's tool calls)."""

    def __init__(self, p: Profile):
        self.p, self.n = p, 0

    def _base(self):
        return self.p.base + min(self.n, 12) * self.p.per_exchange

    def _reply(self, extra=0, chars=None):
        b = self._base()
        return ModelStep(text=spoken(chars or self.p.reply_chars),
                         usage=u(b + extra, self.p.cached, self.p.out_reply))  # fmt: skip

    def _tool(self, name, args, extra=0, cid="c1"):
        return ModelStep(calls=(FunctionCall(cid, name, args),),
                         usage=u(self._base() + extra, self.p.cached, self.p.out_tool))  # fmt: skip

    def turn(self, kind):
        p = self.p
        if kind == "ordinary":
            steps = [self._reply()]
        elif kind == "short":
            steps = [self._reply(chars=120)]
        elif kind == "disagree":  # a subjective point: a fuller reply, no new evidence
            steps = [self._reply(chars=int(p.reply_chars * 1.4))]
        elif kind == "analytical":
            steps = [self._tool("team_ratings", {}), self._reply(p.tool_tokens)]
        elif kind == "deep":  # two tools, three calls
            steps = [self._tool("team_ratings", {}),
                     self._tool("standings", {"team_id": None}, p.tool_tokens, "c2"),
                     self._reply(int(p.tool_tokens * 1.75))]  # fmt: skip
        elif kind == "recall":
            steps = [self._tool("earlier_discussion", {"match": None, "page": 1}),
                     self._reply(p.recall_tokens)]  # fmt: skip
        elif kind == "fact":
            steps = [self._tool("fact_check", {"question": "Has their striker trained?"}),
                     self._reply(600)]  # fmt: skip
        else:
            raise ValueError(kind)
        self.n += 1
        return steps


class K7Session(Session):
    """The L1 simulation session with the K6 evaluation configuration and a fact-check
    provider over an offline transport (the real fact-check service and budget)."""

    def __init__(self, store, *, cap, profile):
        super().__init__(store, cap=cap)
        from diski9.lucy import fact_tool

        fact_tool._cache.clear()  # module-wide (30 minutes): each simulated session is new
        self.meter.limits = dataclasses.replace(self.meter.limits, session_tts_chars=50_000)
        self.fact_client = FakeClient()
        self.rt = dataclasses.replace(
            self.rt,
            fact_provider=OpenAIResponsesProvider(self.fact_client, FACT_CHECK, clock=self.now),
            workers=ProviderWorkers(max_active=2, clock=self.now, poll_s=0.01),
        )
        self.h.runtime = self.rt
        self.work = Work(profile)
        self.profile = profile
        self.log = []  # (simulated s, event, outcome)
        self.listened = 0
        self.mode = "talk"
        self.say = []
        self.c.say_fn = lambda gen: self.say.append((gen, Binding())) or self.say[-1][1]
        self.rid = 0
        self.unpaid = {"resume": 0, "renew": 0}
        self.tool_calls = 0
        self.model.script = self._next

    def _next(self, *a):
        step = self.steps.pop(0)
        self.tool_calls += len(step.calls)
        return step

    # ---- time
    def advance(self, seconds):
        """Listening (Talk) or reading (Chat) for ``seconds`` of simulated time."""
        if self.mode != "talk":
            self.t["s"] += seconds
            return True
        self.listened += int(seconds)
        return self.listen(seconds)

    def saved_rows(self):
        """The research week's saved history rows (all matches and general chat)."""
        week = self.h.sessions.history.bind(self.owner).load_week()
        return sum(len(v) for v in week.values())

    def reservations(self):
        return sum(1 for r in self.repo.ledger
                   if r["operation"] == "lookup" and r["units"]["kind"] == "reservation")  # fmt: skip

    # ---- the owner
    async def speak(self, text, kind=None, *, cut_after=None, fact=False, pre_audio=False):
        if fact:
            self.fact_client.responses.script.append(final_response(
                {"status": "verified", "answer": "He trained on Thursday.", "as_of": "12 Dec",
                 "sources": [{"url": "https://club.example/news", "title": "Club news",
                              "date": "2026-12-11"}], "conflicts": "", "stored_data_note": ""},
                urls=("https://club.example/news",),
                usage={"input_tokens": 12_000, "output_tokens": 600,
                       "input_tokens_details": {"cached_tokens": 0}}))  # fmt: skip
        self.steps[:] = self.work.turn(kind) if kind else []
        before = len(self.replies())
        voiced, refused = await vehicle(self, text, cut_after=cut_after, before_audio=pre_audio)
        new = self.replies()[before:]
        outcome = (new[-1].get("reason") or new[-1]["status"]) if new else "no_reply"
        self.log.append((self.t["s"], kind or text, outcome))
        self.advance(len("".join(voiced)) / SPEECH_CPS)  # Lucy speaking (mic still open)
        return outcome

    async def type(self, text, kind):
        self.steps[:] = self.work.turn(kind)
        self.rid += 1
        out = await self.bridge.on_message(self.owner, json.dumps(
            {"text": text, "fixture_id": self.ctx.fixture_id, "rid": f"r{self.rid}"}))  # fmt: skip
        self.log.append((self.t["s"], f"typed:{kind}", out.get("reason") or out["status"]))
        return out

    async def resume(self):
        """The on-screen Resume: the owed answer, or one truthful line; never analysis."""
        before, calls, rows = self.reservations(), len(self.model.calls), self.saved_rows()
        ok = self.c.resume_control()
        voiced = []
        if ok and self.say:
            gen, b = self.say.pop()
            voiced = [c async for c in authorised_text(gen, self.meter,
                                                        self.c.on_synthesis_refused)]  # fmt: skip
            if b.cb is not None:
                n = len("".join(voiced))
                b.cb(False, n, bool(n))
            for _ in range(10):
                await asyncio.sleep(0.01)
        assert self.reservations() == before and len(self.model.calls) == calls
        assert self.saved_rows() == rows  # nothing written, nothing re-authorised
        self.unpaid["resume"] += 1
        self.log.append((self.t["s"], "resume", "spoken" if voiced else "nothing"))
        self.advance(len("".join(voiced)) / SPEECH_CPS)

    def renew(self):
        from diski9.lucy.demo import demo_owner
        from diski9.lucy.web import renewed_metadata

        before, rows = self.reservations(), self.saved_rows()
        fresh = renewed_metadata(self.bridge.metadata, demo_owner(), now=time.time() + 1)
        assert self.bridge.renew(fresh)
        assert self.reservations() == before and self.saved_rows() == rows
        self.unpaid["renew"] += 1
        self.log.append((self.t["s"], "renew", "ok"))

    async def mute(self, on):
        before = self.reservations()
        await self.c.set_muted(on)
        self.mode = "muted" if on else "talk"  # muted: no audio admitted
        assert self.reservations() == before
        self.log.append((self.t["s"], f"mute:{on}", "ok"))

    async def mode_to(self, mode):
        assert await self.c.set_mode(mode)
        self.mode = mode
        self.log.append((self.t["s"], f"mode:{mode}", "ok"))

    def switch(self, fixture_id, seq):
        if fixture_id is None:
            self.ctx.update({"kind": "none", "seq": seq})
        else:
            self.ctx.update({"kind": "match", "fixture_id": fixture_id, "seq": seq})
        self.c.match_switched()
        self.log.append((self.t["s"], f"context:{fixture_id}", "ok"))


# ---------------------------------------------------------------------- the sessions
OTHER = [f for f in D.FIXTURES.values() if f != D.MAIN]


def plan(minutes: int, *, brisk=False):
    """A natural sequence of about ``minutes`` simulated minutes. Repeating blocks of
    conversation (about 5 minutes each), with the session-level events spread through."""
    block = [
        ("say", 25, "How do you read this match?", "analytical"),
        ("say", 14, "Interesting. Why the away side?", "ordinary"),
        ("ack", 0, "yeah"),  # over Lucy's speech: the C3 gate carries on, no turn
        ("say", 20, "I think you're underrating their home form.", "disagree"),
        ("say", 22, "Walk me through the table and the ratings together.", "deep"),
        ("cut", 18, "And the draw?", "ordinary"),  # cut into after one sentence
        ("say", 4, "Sorry, what about the keeper?", "ordinary"),
        ("say", 16, "What did we say about the other match earlier?", "recall"),
        ("type", 20, "Typed: and the second half trends?", "ordinary"),
        ("say", 12, "Fair enough.", "short"),
    ]
    events, t, k, seq = [], 0.0, 0, 1
    budget_s = minutes * 60
    while t < budget_s:
        b = list(block)
        if k % 2 == 1:  # every other block: switch match, then come back to general chat
            seq += 1
            b.insert(0, ("ctx", 0, OTHER[k % len(OTHER)], seq))
            b.insert(6, ("say", 15, f"Quick one: has striker number {k} trained this week?",
                         "fact"))  # fmt: skip
        if k % 3 == 2:
            seq += 1
            b.insert(2, ("ctx", 0, None, seq))  # general conversation
            b.insert(3, ("say", 15, "Who's your favourite manager right now, honestly?",
                         "ordinary"))  # fmt: skip
            seq += 1
            b.insert(4, ("ctx", 0, D.MAIN, seq))
        if k == 1:  # Stop over speech, then Resume (the owed answer, no analysis); renewal
            b += [
                ("cut", 20, "Tell me everything about their midfield.", "deep"),
                ("say", 3, "Stop.", None),
                ("resume",),
                ("say", 10, "Thanks.", "short"),
                ("renew",),
            ]
        if k == 1:  # Wait, then "go on"
            b += [("say", 4, "Wait.", None), ("say", 25, "Go on.", None)]
        if k == 2:
            b += [("mode", "chat"), ("type", 40, "Typed: summarise for me.",
                                                 "ordinary"), ("mode", "talk")]  # fmt: skip
        if k == 0:  # a correction; a cut-in before any audio; muting for a while
            b += [
                ("say", 12, "No, I meant the home side.", "ordinary"),
                ("pre", 15, "What's the best bet here?", "ordinary"),
                ("say", 3, "Never mind, what about the corners?", "ordinary"),
                ("mute", True),
                ("type", 30, "Typed: muted for a moment.", "short"),
                ("mute", False),
            ]
        if brisk:  # rapid short exchanges (a burst, not a natural pace)
            b = [(e[0], 2, *e[2:]) if e[0] in ("say", "cut", "type", "pre") else e for e in b]
        for e in b:
            events.append(e)
            t += (e[1] if e[0] in ("say", "cut", "type", "pre") else 0) + 12  # + speaking
            if t >= budget_s:
                break
        k += 1
    return events


def simulate(store, minutes, profile, *, cap=Decimal("6.00"), brisk=False):
    async def go():
        s = K7Session(store, cap=cap, profile=profile)
        await s.c.set_mode("talk")
        s.ctx.update({"kind": "match", "fixture_id": D.MAIN, "seq": 1})
        end = minutes * 60
        for e in plan(minutes, brisk=brisk):
            if s.t["s"] >= end:
                break
            kind = e[0]
            if kind in ("say", "cut", "type", "pre") and not s.advance(e[1]):
                break  # the recognition allowance stopped audio
            if kind == "ack":
                from diski9.lucy.utterance import passes_over_speech

                assert passes_over_speech(e[2])
                s.log.append((s.t["s"], e[2], "carried_on"))
            elif kind == "say":
                await s.speak(e[2], e[3], fact=e[3] == "fact")
            elif kind == "cut":
                await s.speak(e[2], e[3], cut_after=1)
            elif kind == "pre":
                await s.speak(e[2], e[3], cut_after=1, pre_audio=True)
            elif kind == "mute":
                await s.mute(e[1])
            elif kind == "type":
                await s.type(e[2], e[3])
            elif kind == "ctx":
                s.switch(e[2], e[3])
            elif kind == "resume":
                await s.resume()
            elif kind == "renew":
                s.renew()
            elif kind == "mode":
                await s.mode_to(e[1])
        return s, report(s, cap)

    return asyncio.run(go())


def report(s, cap):
    s.meter.close()
    import os

    if os.environ.get("K7_DEBUG"):
        print("LOG", [e for e in s.log if e[2] not in ("completed", "ok", "carried_on")])
    led = s.repo.ledger
    look = [r for r in led if r["operation"] == "lookup"]
    res = [r for r in look if r["units"]["kind"] == "reservation"]
    sets = [r for r in look if r["units"]["kind"] == "settlement"]

    def lid(r):
        return r["units"]["lookup_id"]

    fc_ids = {lid(r) for r in res if r["units"].get("activity") == "fact_check"}

    def usd(rows):
        return sum((Decimal(str(r["cap_relevant_usd"])) for r in rows), Decimal(0))

    conv_set = [r for r in sets if lid(r) not in fc_ids]
    fc_set = [r for r in sets if lid(r) in fc_ids]
    voice = [
        r for r in led if r["operation"] in ("stt", "tts") and r["units"]["kind"] == "settlement"
    ]
    tts_set = [r for r in voice if r["operation"] == "tts"]
    units = {"openai_input": 0, "openai_cached_input": 0, "openai_output": 0}
    for r in conv_set:
        for k, v in (r["units"].get("reported") or {}).items():
            if k in units:
                units[k] += int(v)
    replies = s.replies()
    spent = usd(sets) + usd(voice)
    return {
        "simulated_minutes": round(s.t["s"] / 60, 1),
        "events": len(s.log),
        "turns_admitted": len(res) - len(fc_ids),
        "turns_completed": sum(1 for r in replies if r["status"] == "completed"),
        "turns_refused": sorted(r.get("reason") for r in replies if r["status"] == "refused"),
        "turns_failed": sum(1 for r in replies if r["status"] == "failed"),
        "superseded": sum(1 for r in replies if r.get("superseded")),
        "model_calls": len(s.model.calls),
        "tool_calls": s.tool_calls,
        "input_tokens": units["openai_input"] + units["openai_cached_input"],
        "cached_tokens": units["openai_cached_input"],
        "output_tokens": units["openai_output"],
        "fact_checks": len(fc_ids),
        "fact_check_usd": usd(fc_set),
        "recognition_s": s.listened,
        "synthesis_chars": s.meter.tts_sent,
        "conversation_usd": usd(conv_set),
        "voice_usd": usd(voice),
        "settled_usd": spent,
        "reservation_estimate_usd": sum(
            (Decimal(str(r["estimated_usd"])) for r in res), Decimal(0)
        ),  # fmt: skip
        "session_left_usd": cap - spent,
        "programme_left_usd": PROGRAMME_LEFT - spent,
        "december_left_usd": DECEMBER_LEFT - spent,
        "open_lookups": len({lid(r) for r in res} - {lid(r) for r in sets}),
        "settled_twice": len(sets) - len({lid(r) for r in sets}),
        "tts_unsettled": sum(
            1 for r in led if r["operation"] == "tts" and r["units"]["kind"] == "reservation"
        )
        - len(tts_set),  # fmt: skip
        "unpaid_controls": dict(s.unpaid),
        "audio_stops": s.audio_stops,
        "state": s.c.state,
        "owed_running": sum(1 for q in s.c.questions if not q.terminal and q.running),
        "saved_rows": s.saved_rows(),
    }


def _coherent(s, r, cap):
    assert r["settled_usd"] <= cap  # never past the session allowance
    assert r["open_lookups"] == 0 and r["settled_twice"] == 0 and r["tts_unsettled"] == 0
    assert r["synthesis_chars"] <= 50_000
    # not stuck: listening (or muted) in Talk; "off" only when the session ended in Chat
    assert r["owed_running"] == 0
    assert r["state"] == ("off" if s.mode == "chat" else r["state"]) and r["state"] in (
        "listening", "muted", "off")  # fmt: skip
    # the saved conversation holds every completed exchange (owner + reply) and each
    # refusal's notice; controls (Resume, renewal, mute, mode switches) add nothing
    assert r["saved_rows"] >= 2 * r["turns_completed"] + len(r["turns_refused"])
    assert r["unpaid_controls"]["resume"] >= 1 and r["unpaid_controls"]["renew"] >= 1
    # every paid turn answered or truthfully refused; nothing silently lost
    assert (
        r["turns_completed"] + len(r["turns_refused"]) + r["turns_failed"]
        >= r["turns_admitted"] - r["superseded"]
    )


@pytest.mark.parametrize("minutes", [20, 25, 30])
def test_representative_talk_sessions_stay_coherent_inside_the_allowance(store, minutes):
    s, r = simulate(store, minutes, REPRESENTATIVE)
    print(f"\nK7 {minutes} min representative:", r)
    _coherent(s, r, Decimal("6.00"))
    assert r["simulated_minutes"] >= minutes - 1
    assert r["turns_refused"] == [] and r["turns_failed"] == 0 and not r["audio_stops"]
    assert r["fact_checks"] >= 1 and r["settled_usd"] < Decimal("6.00")
    # synthesis and recognition are metered and charged (never free, never reset)
    assert r["synthesis_chars"] > 5_000 and r["voice_usd"] > Decimal("0.5")


@pytest.mark.parametrize("minutes", [30])
def test_conservative_thirty_minutes_stays_inside_the_allowance(store, minutes):
    s, r = simulate(store, minutes, CONSERVATIVE)
    print(f"\nK7 {minutes} min conservative:", r)
    _coherent(s, r, Decimal("6.00"))
    assert r["turns_failed"] == 0


BURST = dataclasses.replace(REPRESENTATIVE, name="burst", reply_chars=60, out_reply=60)


def test_a_burst_meets_the_talk_frequency_guard_truthfully(store):
    s, r = simulate(store, 20, BURST, brisk=True)
    print("\nK7 burst:", r)
    _coherent(s, r, Decimal("6.00"))
    # the brisk pace passes 45 counted calls in 600 s: refused truthfully, never charged
    assert "runaway_guard" in r["turns_refused"]


def test_a_small_allowance_is_refused_truthfully_and_never_exceeded(store):
    cap = Decimal("1.00")
    s, r = simulate(store, 20, CONSERVATIVE, cap=cap)
    print("\nK7 small allowance:", r)
    _coherent(s, r, cap)
    assert "budget" in r["turns_refused"] or r["audio_stops"]


def test_a_spoken_turns_check_is_attributed_to_talk_through_the_worker(store):  # noqa: F811
    """The worker's mapping (not only the tool's): a fact-check inside a spoken turn is
    reserved on the voice channel, so it admits on the Talk threshold of the one count."""
    s, r = simulate(store, 12, REPRESENTATIVE)
    fc = [
        x
        for x in s.repo.ledger
        if x["operation"] == "lookup"
        and x["units"]["kind"] == "reservation"
        and x["units"]["activity"] == "fact_check"
    ]
    assert fc and {x["units"]["channel"] for x in fc} == {"voice"}
    assert all(x["units"].get("nested_in_turn", True) for x in fc)
