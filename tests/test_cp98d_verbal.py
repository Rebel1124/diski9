"""CP9.8 Stage D: verbal confirmation of the two approved paid actions (full research and
the bounded reassessment) and background completion announcements. Offline: scripted
engine, demonstration research runtime, no provider call; synthetic owner and fixtures.

Groups: the deterministic grammar; the offer book (read-back delivery, the window, exact
offer binding); the signed relay grant; the announcement queue; the controller (relay,
refusals, held and duplicate speech, match and Talk changes, timeouts); the web service
(the click's path for voice, room authority, single use across restart and races,
withdrawal, capacity, click-only boundaries, completion events)."""

from __future__ import annotations

import asyncio
import threading
import time
from decimal import Decimal
from pathlib import Path

import pytest

from diski9.lucy import cards, confirm
from diski9.lucy import verbal as VB
from diski9.lucy import voice as V
from diski9.lucy.demo import demo_owner
from diski9.lucy.history import INFO_MARK
from diski9.lucy.sessions import Turn

from . import demo_store as D
from .test_cp96s3 import assessments, researched
from .test_cp96s3 import env as env  # noqa: F401 - module fixture
from .test_cp98b_voice_controller import OWNER, Script, collect, controller, run, settle
from .test_cp98k2_integration import Binding
from .test_cp98wpc_cards import spoken_card


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)


# ================================================================== the grammar
ACCEPTED = [
    ("Confirm research.", "research"),
    ("Confirm reassessment.", "reassessment"),
    ("Lucy, confirm research.", "research"),
    ("Please confirm research.", "research"),
    ("Yes, confirm reassessment.", "reassessment"),
    ("Yes, Lucy, confirm research please.", "research"),
    ("Confirm reassessment, please.", "reassessment"),
    ("confirm research lucy", "research"),
    ("CONFIRM RESEARCH", "research"),
    ("Confirm re-assessment.", "reassessment"),
    ("Confirm re assessment", "reassessment"),
    ("  confirm   research  ", "research"),
    ("Yes please, confirm research", "research"),
    ("Lucy please confirm reassessment", "reassessment"),
]
NEVER = [  # never authorise expenditure (verdict is not "confirm")
    "Yes.", "Yeah.", "Go on.", "Carry on.", "Do it.", "Go ahead.", "I agree.", "Sure.",
    "Fair enough.", "That sounds interesting.", "Love you, Lucy.", "Okay.",
    "Start research.", "Start reassessment.", "Start the research.",
    "Don't confirm research.", "Do not confirm the reassessment.", "No, not the research.",
    "Never confirm research.",
    "If I said confirm research, what would it cost?", "Should I confirm the reassessment?",
    "Would you confirm research?", "Confirm research?", "Can you confirm research",
    "She told me to confirm research.", 'He said "confirm research"', "\u201cConfirm research\u201d",
    "Confirm research and the reassessment.", "Confirm research for Arsenal.",
    "Confirm research and then tell me about Fulham.", "Confirm the research.",
    "Confirm", "Confirm.", "Yes, confirm.", "Confirm it.", "Confirm the", "Confirm resear",
    "confirmed research", "confirming the reassessment", "Okay confirm research",
    "Yeah confirm research", "Confirm research please please", "Please confirm research please",
    "Confirm research, Lucy, please, now", "Research.", "Reassessment, yes.",
    "confirm research confirm research", "Lucy Lucy confirm research",
]  # fmt: skip


@pytest.mark.parametrize("text,kind", ACCEPTED)
def test_the_only_authorising_phrases_are_the_enumerated_ones(text, kind):
    assert VB.match(text) == VB.Match("confirm", kind)


@pytest.mark.parametrize("text", NEVER)
def test_ordinary_agreement_requests_negations_questions_and_compounds_never_confirm(text):
    assert VB.match(text).verdict != "confirm"


@pytest.mark.parametrize("text,reason", [
    ("Confirm research?", "question"), ('"confirm research"', "quoted"),
    ("Don't confirm research", "negation"), ("If you confirm the research", "conditional"),
    ("Confirm research and the reassessment", "compound"),
    ("Start reassessment", "start_phrase"), ("Confirm the research now", "extra_words"),
    ("Confirm.", "no_object"),
])  # fmt: skip
def test_near_misses_are_classified_and_fail_closed(text, reason):
    m = VB.match(text)
    assert m.verdict == "near" and m.reason == reason


def test_requests_and_cancellations_are_separate_from_confirmation():
    assert VB.match("Start research") == VB.Match("request", "research")
    assert VB.match("Lucy, start full research") == VB.Match("request", "research")
    assert VB.match("Cancel research") == VB.Match("cancel", "research")
    assert VB.match("Cancel reassessment please") == VB.Match("cancel", "reassessment")
    assert VB.match("Start reassessment").verdict == "near"  # no spoken reassessment request
    assert VB.match("What do Power and Tempo say?").verdict == "none"


def test_question_punctuation_is_only_ever_an_extra_refusal():
    """A recogniser's punctuation is not relied on: the grammar admits no question words,
    and a question mark on an otherwise exact phrase only ever refuses."""
    assert VB.match("confirm research") == VB.Match("confirm", "research")
    assert VB.match("confirm research?").verdict == "near"
    assert VB.match("should confirm research").verdict == "near"


# ================================================================== offers
class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def offer(kind="reassessment", oid="n1", fid=7, ttl=600.0, clk=None, version="v1"):
    now = clk() if clk else 0.0
    return VB.Offer(kind=kind, oid=oid, version=version, fixture_id=fid,
                    reserved_usd=Decimal("0.085"), label="Leeds United v Fulham",
                    expires_at=now + ttl, registered_at=now)  # fmt: skip


def test_an_offer_is_eligible_only_after_its_read_back_was_delivered():
    clk = Clock()
    b = VB.OfferBook(clk)
    b.register(offer(clk=clk))
    snap = b.snapshot()
    assert b.check("reassessment", snap, 7)[1] == "not_read_back"  # generated/queued only
    assert b.delivered("n1")
    assert b.check("reassessment", snap, 7)[1] == "ok"


def test_the_window_is_three_minutes_from_delivery_never_extended_never_past_expiry():
    clk = Clock()
    b = VB.OfferBook(clk)
    b.register(offer(clk=clk))
    snap = b.snapshot()
    clk.t += 50
    b.delivered("n1")
    clk.t += 170
    assert not b.delivered("n1")  # a repeated read-back opens nothing new
    clk.t += 9.9
    assert b.check("reassessment", snap, 7)[1] == "ok"
    clk.t += 0.2  # 180 s after delivery
    assert b.check("reassessment", snap, 7)[1] == "window_expired"
    # an offer expiring sooner than the window caps it
    clk2 = Clock()
    b2 = VB.OfferBook(clk2)
    b2.register(offer(clk=clk2, ttl=100))
    s2 = b2.snapshot()
    b2.delivered("n1")
    clk2.t += 100
    assert b2.check("reassessment", s2, 7)[1] == "offer_expired"


def test_a_confirmation_binds_to_the_offer_present_when_the_owner_began_speaking():
    clk = Clock()
    b = VB.OfferBook(clk)
    before = b.snapshot()  # owner started speaking before any offer existed
    b.register(offer(clk=clk))
    b.delivered("n1")
    assert b.check("reassessment", before, 7)[1] == "changed"
    snap = b.snapshot()
    b.register(offer(clk=clk, oid="n2", version="v2"))  # replaced while speaking
    assert b.check("reassessment", snap, 7)[1] == "changed"  # never the newer offer
    b.delivered("n2")
    assert b.check("reassessment", b.snapshot(), 7)[1] == "ok"
    assert b.find("n1").ended == "replaced"


def test_other_match_cancel_relay_and_settlement():
    clk = Clock()
    b = VB.OfferBook(clk)
    b.register(offer(clk=clk))
    b.delivered("n1")
    snap = b.snapshot()
    assert b.check("reassessment", snap, 8)[1] == "other_match"
    o, why = b.check("reassessment", snap, 7)
    b.relaying(o, "grant")
    assert b.check("reassessment", snap, 7)[1] == "busy"
    assert b.end_other_matches(8) == []  # a relayed offer reports its outcome
    b.settle("n1", "challenge_started")
    assert b.check("reassessment", snap, 7)[1] == "settled"
    b.register(offer(kind="research", oid="r1", clk=clk))
    assert [o.oid for o in b.end_other_matches(9)] == ["r1"]
    assert b.check("research", b.snapshot(), 7)[1] == "match_changed"


def test_reads_back_identify_action_match_reservation_not_started_phrase_and_screen():
    for kind, phrase in (("research", "confirm research"),
                         ("reassessment", "confirm reassessment")):  # fmt: skip
        o = offer(kind=kind)
        o.reserved_usd = Decimal("0.775") if kind == "research" else Decimal("0.085")
        t = VB.read_back(o)
        assert "Leeds United v Fulham" in t and "hasn't started" in t
        assert phrase in t and "on screen" in t
        assert ("US$0.78" if kind == "research" else "US$0.09") in t
        assert "reserve" in t and "usually lower" in t  # a reservation, not a cash maximum
        assert "maximum" not in t


# ================================================================== the relay grant
def test_the_grant_is_signed_bound_and_short_lived():
    g = VB.mint_grant(user_id=OWNER, nonce="n1", version="v1", room="lucy-r1", kind="research")
    c = VB.verify_grant(g, user_id=OWNER)
    assert (c["n"], c["o"], c["r"], c["k"]) == ("n1", "v1", "lucy-r1", "research")
    with pytest.raises(VB.GrantInvalid, match="owner"):
        VB.verify_grant(g, user_id="00000000-0000-0000-0000-00000000dead")
    with pytest.raises(VB.GrantInvalid, match="expired"):
        VB.verify_grant(g, user_id=OWNER, now=time.time() + VB.GRANT_TTL_S + 2)
    body, sig = g.split(".")
    forged = VB._b64(VB._unb64(body).replace(b"lucy-r1", b"lucy-r9")) + "." + sig
    with pytest.raises(VB.GrantInvalid, match="signature"):
        VB.verify_grant(forged, user_id=OWNER)
    with pytest.raises(VB.GrantInvalid):
        VB.verify_grant("nonsense", user_id=OWNER)


# ================================================================== announcements
def test_announcements_are_deduplicated_spaced_combined_and_never_lost():
    clk = Clock()
    a = VB.Announcements(clock=clk)
    ev = [{"id": "e1", "kind": "research", "outcome": "completed", "label": "A v B"}]
    assert a.add(ev) == 1 and a.add(ev) == 0  # duplicate completion event
    assert a.add([{"id": "e0", "kind": "research", "outcome": "started", "label": "x"}]) == 0
    items, text = a.take()
    assert "research on A v B is finished" in text
    a.add([{"id": f"e{i}", "kind": "reassessment", "outcome": "completed", "label": "C v D"}
           for i in range(2, 7)])  # fmt: skip
    assert a.take() is None  # 30 s spacing
    clk.t += VB.SPACING_S
    items, text = a.take()
    assert len(items) == 5 and "2 more finished; they're on screen" in text
    a.requeue(items)
    clk.t += VB.SPACING_S
    items2, _ = a.take()
    a.requeue(items2)  # offered at most twice
    assert a.queue == []


# ================================================================== the controller
class FakeSay:
    """``session.say``: consumes the controller's stream; the test reports playback."""

    def __init__(self):
        self.texts, self.bindings = [], []

    def __call__(self, gen):
        b = Binding()
        self.bindings.append(b)

        async def drain():
            out = []
            async for c in gen:
                out.append(c)
            self.texts.append("".join(out).strip())

        asyncio.ensure_future(drain())
        return b


def sp_card(fid=7, nonce=None):
    return confirm.mint(act="challenge", user_id=OWNER, fixture_id=fid, reply_seq=1,
                        run_id="run-1", spoken=True, nonce=nonce)  # fmt: skip


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(V, "LINE_QUIET_S", 0.0)
    monkeypatch.setattr(V, "ANNOUNCE_QUIET_S", 0.0)
    monkeypatch.setattr(VB, "RELAY_TIMEOUT_S", 0.3)


async def offered(card=None, *scripts, deliver=True):
    """A Talk reply that published a spoken reassessment card; its read-back played."""
    c, h, room, states, audio = controller(Script(reply="That's worth testing.",
                                                  card=card or sp_card()), *scripts)  # fmt: skip
    await c.set_mode("talk")
    c.acks.last_turn_acked = True
    c.say_fn = FakeSay()
    b = Binding()
    out = await collect(c.respond("Reassess the squad effect", binding=b))
    await settle()
    if deliver:
        b.cb(False, None, True)  # LiveKit: played to the end on a bound handle
    return c, h, room, out, b


def verbal_sent(room):
    return [m for t, m in room.sent if m.get("channel") == "verbal"]


def test_the_application_reads_back_and_a_delivered_read_back_opens_the_window(fast):
    async def go():
        c, h, room, out, _ = await offered()
        return c, out

    c, out = run(go())
    text = "".join(out)
    assert "confirm reassessment" in text and "hasn't started" in text  # Lucy's voice
    o = c.offers.get("reassessment")
    assert o.state == "eligible"
    assert o.window_until - o.read_back_at == pytest.approx(VB.WINDOW_S)  # clock floats


@pytest.mark.parametrize("report", ["interrupted", "unknown", "refused", "none"])
def test_an_incomplete_or_unknown_read_back_never_activates_spoken_confirmation(fast, report):
    async def go():
        c, h, room, out, b = await offered(deliver=False)
        if report == "interrupted":
            b.cb(True, 12, True)
        elif report == "unknown":
            b.bound, b.status = False, "unavailable"
            b.cb(False, None, True)
        elif report == "refused":
            c.attempt = c.questions[-1].attempt_list[-1]
            c.on_synthesis_refused()
            b.cb(False, None, True)
        c.note_speech_start(None)
        line = await collect(c.respond("Confirm reassessment", binding=Binding()))
        await settle()
        return c, room, line

    c, room, line = run(go())
    assert c.offers.get("reassessment").state == "offered"
    assert verbal_sent(room) == []
    assert "haven't finished reading" in "".join(line) or report == "none"


def test_a_spoken_confirmation_is_relayed_once_and_never_reaches_the_model(fast):
    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        said = await collect(c.respond("Yes, Lucy, confirm reassessment please",
                                       binding=Binding()))  # fmt: skip
        again = await collect(c.respond("Confirm reassessment.", binding=Binding()))
        await settle()
        return c, h, room, said, again

    c, h, room, said, again = run(go())
    assert len(h.calls) == 1  # only the original question went to the engine
    (relay,) = verbal_sent(room)
    o = c.offers.find(relay["n"])
    assert relay["k"] == "reassessment" and o is not None and o.grant == relay["g"]
    g = VB.verify_grant(relay["g"], user_id=OWNER)
    assert g["r"] == "lucy-r1" and g["o"] == o.version
    assert said == [] and "already confirming" in "".join(again)


def test_the_outcome_said_is_the_authoritative_one_and_a_duplicate_report_is_ignored(fast):
    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        await collect(c.respond("Confirm reassessment", binding=Binding()))
        await asyncio.sleep(0.05)  # the page reports well within the relay timeout
        oid = verbal_sent(room)[0]["n"]
        assert c.on_verbal_result(oid, "challenge_started") is True
        assert c.on_verbal_result(oid, "challenge_started") is False  # duplicate
        assert c.on_verbal_result("unknown-nonce", "challenge_started") is False
        for _ in range(20):
            await asyncio.sleep(0.05)
        c.say_fn.bindings[-1].cb(False, None, True)
        await settle()
        return c

    c = run(go())
    assert c.say_fn.texts == [V.shape(VB.OUTCOME["challenge_started"])]


def test_a_relay_without_an_answer_never_claims_an_outcome_and_a_late_one_is_said(fast):
    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        await collect(c.respond("Confirm reassessment", binding=Binding()))
        for _ in range(20):
            await asyncio.sleep(0.05)
        for b in c.say_fn.bindings:
            b.cb(False, None, True)
        oid = verbal_sent(room)[0]["n"]
        late = c.on_verbal_result(oid, "insufficient_allowance")
        for _ in range(20):
            await asyncio.sleep(0.05)
        for b in c.say_fn.bindings:
            if b.cb:
                b.cb(False, None, True)
        await settle()
        return c, late

    c, late = run(go())
    assert c.say_fn.texts[0] == V.shape(VB.RELAY_TIMEOUT)
    assert "started" not in VB.RELAY_TIMEOUT.replace("whether it started", "")
    assert late and c.say_fn.texts[1] == V.shape(VB.OUTCOME["insufficient_allowance"])


@pytest.mark.parametrize("utterance,expect", [
    ("Yes.", "ordinary"), ("Go on.", "ordinary"), ("Do it.", "ordinary"),
    ("I agree.", "ordinary"), ("Go ahead.", "ordinary"), ("Carry on.", "ordinary"),
    ("Confirm research.", "none"), ("Start reassessment.", "near"),
    ("Don't confirm the reassessment.", "negated"), ("Confirm reassessment?", "near"),
    ("Confirm.", "near"),
])  # fmt: skip
def test_nothing_but_the_exact_phrase_for_the_offer_relays(fast, utterance, expect):
    async def go():
        c, h, room, *_ = await offered(None, Script(reply="Happy to help."))
        c.note_speech_start(None)
        said = await collect(c.respond(utterance, binding=Binding()))
        await settle()
        return h, room, "".join(said)

    h, room, said = run(go())
    assert verbal_sent(room) == []
    if expect == "ordinary":
        assert len(h.calls) <= 2  # a conversational turn or a resumption: never a relay
    else:
        assert len(h.calls) == 1  # handled deterministically, nothing sent to the model
        if expect == "near":  # a reminder of the exact phrase and the screen
            assert "Nothing has started yet" in said and "confirm reassessment" in said
        elif expect == "negated":  # acknowledged, never an invitation to confirm again
            assert "I'll leave it" in said and "confirm" not in said
        else:
            assert "nothing waiting" in said


def test_a_phrase_inside_a_held_or_longer_utterance_is_not_a_confirmation(fast, monkeypatch):
    monkeypatch.setattr(V, "GATE_POLL_S", 0.01)

    async def go():
        c, h, room, *_ = await offered(None, Script(reply="Sure."))
        c.note_speech_start(None)
        c.on_user_state("speaking")  # the owner is still speaking when LiveKit commits
        a = asyncio.ensure_future(collect(c.respond("Confirm reassessment", binding=Binding())))
        await asyncio.sleep(0.05)
        b = asyncio.ensure_future(collect(c.respond("and then tell me about Fulham's press",
                                                    binding=Binding())))  # fmt: skip
        await asyncio.sleep(0.05)
        c.on_user_state("listening")
        await asyncio.wait_for(asyncio.gather(a, b), 5)
        await settle()
        return h, room

    h, room = run(go())
    assert verbal_sent(room) == []
    assert len(h.calls) == 2  # the whole consolidated sentence went to Lucy as a question


def test_a_phrase_completed_while_held_is_judged_once_released(fast, monkeypatch):
    monkeypatch.setattr(V, "GATE_POLL_S", 0.01)

    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        c.on_user_state("speaking")
        a = asyncio.ensure_future(collect(c.respond("Confirm", binding=Binding())))
        await asyncio.sleep(0.05)
        assert verbal_sent(room) == []  # never while the owner is still speaking
        b = asyncio.ensure_future(collect(c.respond("reassessment", binding=Binding())))
        await asyncio.sleep(0.05)
        assert verbal_sent(room) == []
        c.on_user_state("listening")
        await asyncio.wait_for(asyncio.gather(a, b), 5)
        await settle()
        return h, room

    h, room = run(go())
    assert len(verbal_sent(room)) == 1 and len(h.calls) == 1


def test_duplicate_finals_relay_at_most_once(fast):
    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        await collect(c.respond("Confirm reassessment", segment_id="s9", binding=Binding()))
        await collect(c.respond("Confirm reassessment", segment_id="s9", binding=Binding()))
        await collect(c.respond("confirm  reassessment", binding=Binding()))
        await settle()
        return room

    assert len(verbal_sent(run(go()))) == 1


def test_match_change_withdrawal_newer_reply_and_talk_off_end_verbal_eligibility(fast):
    async def go():
        out = {}
        c, h, room, *_ = await offered()
        c.on_context(8)
        c.note_speech_start(None)
        out["match"] = "".join(await collect(c.respond("Confirm reassessment",
                                                       binding=Binding())))  # fmt: skip
        c2, *_ = await offered()
        c2._withdraw_published(None, None)
        out["withdrawn"] = c2.offers.find(c2.questions[0].readback_oid).ended
        c3, h3, *_ = await offered(None, Script(reply="A newer answer."))
        c3.note_speech_start(None)
        await collect(c3.respond("What about their away form?", binding=Binding()))
        await settle()
        out["newer"] = c3.offers.find(c3.questions[0].readback_oid).ended
        c4, *_ = await offered()
        await c4.stop("idle")
        out["off"] = c4.offers.find(c4.questions[0].readback_oid).ended
        return out

    out = run(go())
    assert "no longer applies" in out["match"]
    assert out == {**out, "withdrawn": "withdrawn", "newer": "replaced", "off": "talk_off"}


def test_the_window_expires_and_never_restarts(fast):
    async def go():
        c, h, room, *_ = await offered()
        clk_base = c.offers.clock
        c.offers.clock = lambda: clk_base() + VB.WINDOW_S + 1
        c.note_speech_start(None)
        late = "".join(await collect(c.respond("Confirm reassessment", binding=Binding())))
        await settle()
        return room, late

    room, late = run(go())
    assert verbal_sent(room) == []
    assert "time for a spoken confirmation has passed" in late


@pytest.mark.parametrize("server,line", [
    ("cancelled", "I've cancelled it"),
    ("already_confirmed", "already been confirmed, so it wasn't cancelled"),
    ("already_cancelled", "already cancelled"),
])  # fmt: skip
def test_cancel_relays_a_signed_withdrawal_and_says_what_actually_happened(fast, server, line):
    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        first = await collect(c.respond("Cancel reassessment", binding=Binding()))
        await asyncio.sleep(0.05)
        (relay,) = verbal_sent(room)
        busy = "".join(await collect(c.respond("Confirm reassessment", binding=Binding())))
        assert c.on_verbal_result(relay["n"], server)
        for _ in range(20):
            await asyncio.sleep(0.05)
        for b in c.say_fn.bindings:
            if b.cb:
                b.cb(False, None, True)
        c.note_speech_start(None)  # (other words: the same words would be a duplicate)
        after = "".join(await collect(c.respond("Lucy, confirm reassessment please",
                                                binding=Binding())))  # fmt: skip
        await settle()
        return c, h, room, relay, first, busy, after

    c, h, room, relay, first, busy, after = run(go())
    g = VB.verify_grant(relay["g"], user_id=OWNER)
    assert g["a"] == "cancel" and relay["k"] == "reassessment" and first == []
    assert len(verbal_sent(room)) == 1 and len(h.calls) == 1  # no confirm relay, no model
    assert "already confirming" in busy  # spoken eligibility ended when cancel was sent
    assert line in c.say_fn.texts[0]
    if server == "already_confirmed":
        assert "already confirmed" in after
    else:
        assert "cancelled that offer" in after


def test_cancel_never_touches_an_offer_that_changed_or_another_kind(fast):
    async def go():
        c, h, room, *_ = await offered()
        early = dict(c._offer_snap or {})  # taken before the offer existed
        nothing = "".join(await collect(c.respond("Cancel research", binding=Binding())))
        c._offer_snap = early
        changed = "".join(await collect(c.respond("Cancel reassessment", binding=Binding())))
        await settle()
        return c, room, nothing, changed

    c, room, nothing, changed = run(go())
    assert verbal_sent(room) == [] and c.offers.get("reassessment").state == "eligible"
    assert "nothing waiting to cancel" in nothing and "nothing was cancelled" in changed


def test_an_expired_talk_handoff_refuses_before_any_relay(fast):
    async def go():
        c, h, room, *_ = await offered()
        c.renew_check = lambda: False
        c.note_speech_start(None)
        said = "".join(await collect(c.respond("Confirm reassessment", binding=Binding())))
        await settle()
        return room, said

    room, said = run(go())
    assert verbal_sent(room) == [] and "can't take a spoken confirmation" in said


def test_a_superseded_reply_registers_no_offer(fast):
    gate = threading.Event()

    async def go():
        c, h, room, states, audio = controller(
            Script(reply="Worth testing.", card=sp_card(), tools=("team_ratings",), gate=gate)
        )
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        a = asyncio.ensure_future(collect(c.respond("Reassess the squad effect",
                                                    binding=Binding())))  # fmt: skip
        await asyncio.sleep(0.05)
        c.supersede("owner")
        gate.set()
        await a
        await settle()
        return c

    assert run(go()).offers.get("reassessment") is None


# ---------------------------------------------------------------- research by request
class ResearchBridge:
    """The worker's research-offer step, scripted (the real one signs a token)."""

    def __init__(self, c, refused=None):
        self.c, self.refused, self.calls = c, refused, 0

    async def research_offer(self, fid):
        self.calls += 1
        if self.refused:
            return {"refused": self.refused}
        return {"kind": "research", "oid": "rn1", "version": "rv1", "fixture_id": fid,
                "exp": int(time.time()) + 600, "reserved_usd": Decimal("0.775"),
                "label": "Leeds United v Fulham"}  # fmt: skip


def test_start_research_leads_to_a_read_back_then_confirm_research_relays(fast):
    async def go():
        c, h, room, *_ = controller(Script())
        await c.set_mode("talk")
        c.say_fn = FakeSay()
        rb = ResearchBridge(c)
        c.bridge.research_offer = rb.research_offer
        c.note_speech_start(None)
        first = await collect(c.respond("Lucy, start research", binding=Binding()))
        for _ in range(20):
            await asyncio.sleep(0.05)
        assert c.offers.get("research").state == "offered"
        c.say_fn.bindings[-1].cb(False, None, True)  # the read-back played in full
        await settle()
        c.note_speech_start(None)
        await collect(c.respond("Start research", binding=Binding()))  # no second offer
        await collect(c.respond("Confirm research", binding=Binding()))
        await settle()
        return c, h, room, rb, first

    c, h, room, rb, first = run(go())
    assert first == [] and rb.calls == 1 and h.calls == []  # never the model
    assert "confirm research" in c.say_fn.texts[0] and "US$0.78" not in c.say_fn.texts[0]
    assert "78 US cents" in c.say_fn.texts[0]  # speech-shaped reservation
    (relay,) = verbal_sent(room)
    assert relay["k"] == "research" and relay["n"] == "rn1"


@pytest.mark.parametrize("why", ["already_running", "insufficient_allowance", "unavailable"])
def test_a_research_request_that_cannot_be_offered_says_why_and_offers_nothing(fast, why):
    async def go():
        c, h, room, *_ = controller(Script())
        await c.set_mode("talk")
        c.say_fn = FakeSay()
        c.bridge.research_offer = ResearchBridge(c, refused=why).research_offer
        c.note_speech_start(None)
        await collect(c.respond("Start research", binding=Binding()))
        for _ in range(20):
            await asyncio.sleep(0.05)
        return c

    c = run(go())
    assert c.offers.get("research") is None
    assert c.say_fn.texts == [V.shape(VB.REQUEST_REFUSED[why])]


# ---------------------------------------------------------------- announcements
def test_announcements_wait_for_quiet_and_unpaused_talk_and_stop_when_talk_ends(fast):
    async def go():
        c, h, room, *_ = controller()
        await c.set_mode("talk")
        c.say_fn = FakeSay()
        c.on_user_state("speaking")
        c.announce([{"id": "x1", "kind": "research", "outcome": "completed",
                     "label": "Leeds United v Fulham"}])  # fmt: skip
        for _ in range(8):
            await asyncio.sleep(0.05)
        during_speech = list(c.say_fn.texts)
        c.on_user_state("listening")
        c.wait_control()
        for _ in range(8):
            await asyncio.sleep(0.05)
        during_pause = list(c.say_fn.texts)
        c.resume_control()
        for _ in range(12):
            await asyncio.sleep(0.05)
        spoken = [t for t in c.say_fn.texts if "research" in t]
        for b in c.say_fn.bindings:
            if b.cb:
                b.cb(False, None, True)
        c.announce([{"id": "x1", "kind": "research", "outcome": "completed", "label": "x"}])
        await c.stop("idle")
        c.announce([{"id": "x2", "kind": "research", "outcome": "failed", "label": "y"}])
        await settle()
        return during_speech, during_pause, spoken, c

    during_speech, during_pause, spoken, c = run(go())
    assert during_speech == [] and during_pause == []
    assert spoken == [V.shape("The research on Leeds United v Fulham is finished. "
                              "It's on screen.")]  # fmt: skip
    assert c.announcements.queue == []
    assert len([t for t in c.say_fn.texts if "research" in t]) == 1


# ================================================================== the web service
def research_token(svc, *, run_id="__latest__", fid=D.MAIN, seq=1):
    owner = demo_owner()
    if run_id == "__latest__":
        latest = svc.desk.latest_sealed(svc._owner()[1], fid)
        run_id = latest.id if latest else None
    tok = confirm.mint(act="research", user_id=owner.user_id, fixture_id=fid, reply_seq=seq,
                       run_id=run_id)  # fmt: skip
    assert svc.accept_card(tok, fid) is True  # shown as a card; never started on arrival
    return tok


def grant_for(svc, tok, *, room="lucy-r7", kind=None):
    c = confirm.verify(tok, user_id=demo_owner().user_id)
    k = kind or ("research" if c["act"] == "research" else "reassessment")
    s = svc.open()
    with s.lock:
        s.talk_room = s.talk_room or room
    return c["n"], VB.mint_grant(user_id=demo_owner().user_id, nonce=c["n"],
                                 version=VB.offer_version(tok), room=room, kind=k)  # fmt: skip


def research_jobs(svc):
    return [k for k, j in svc.desk._jobs.items()]


def wait_research(svc, fid=D.MAIN):
    j = svc.desk._jobs.get((demo_owner().user_id, fid))
    if j is not None and j.thread is not None:
        j.thread.join(10)


def test_a_research_offer_is_a_card_that_starts_nothing_until_confirmed(env):
    _, store = env
    svc = researched(store)
    before = svc.desk.sealed_run_ids(svc._owner()[1], D.MAIN)
    tok = research_token(svc)
    wait_research(svc)
    assert svc.desk.sealed_run_ids(svc._owner()[1], D.MAIN) == before
    s = svc.open()
    shown = [w for _, lst in svc.cards_for(s, D.MAIN).items() for t, _c, w, st in lst if t == tok]
    assert shown and shown[0]["go"] == "Confirm research" and "Reserves US$0.78" in shown[0]["cost"]


def test_spoken_research_confirmation_runs_the_click_path_once(env):
    _, store = env
    svc = researched(store)
    tok = research_token(svc)
    n, g = grant_for(svc, tok)
    out = svc.confirm_verbal(n, g, bound=svc.binding())
    wait_research(svc)
    assert out["outcome"] == "research_started"
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "research_used"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "research_used"  # click
    marks = [
        r
        for r in svc.sessions.history.bind(demo_owner().user_id, "lucy").load_week()[D.MAIN]
        if f"lucy:research_offer:{n}" in (r["checked"] or ())
    ]
    assert len(marks) == 1 and INFO_MARK in marks[0]["checked"]


def test_restart_and_replay_cannot_revive_a_used_research_offer(env, monkeypatch):
    """A restart loses every in-memory record (card states, jobs) and, here, the research
    state is unchanged (the first run produced nothing, as a failed run would): only the
    durable claim in the conversation history stands between a replay and a second paid
    run - and it refuses it."""
    _, store = env
    svc = researched(store)
    starts = []
    monkeypatch.setattr(svc.desk, "start", lambda *a, **k: starts.append(1) or "started")
    tok = research_token(svc)
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "research_started"
    s = svc.open()
    s.card_state.clear()  # the process restarted
    svc.desk._jobs.clear()
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "research_used"
    n, g = grant_for(svc, tok)
    s.card_state.clear()
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "research_used"
    assert starts == [1]


def test_a_research_offer_on_changed_or_running_research_is_refused(env):
    _, store = env
    svc = researched(store)
    old = research_token(svc, run_id="some-earlier-run")
    assert svc.confirm_card(old, bound=svc.binding())["outcome"] == "stale"
    tok = research_token(svc)
    svc.research_start(D.MAIN, confirmed=True)  # started from the panel meanwhile
    out = svc.confirm_card(tok, bound=svc.binding())
    wait_research(svc)
    assert out["outcome"] in ("already_running", "stale")


def test_research_capacity_unavailable_after_display_starts_nothing(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = research_token(svc)
    jobs = dict(svc.desk._jobs)
    monkeypatch.setattr(svc, "usage", lambda: {"remaining_usd": Decimal("0.50")})
    out = svc.confirm_card(tok, bound=svc.binding())
    assert out["outcome"] == "insufficient_allowance" and "US$0.78" in out["message"]
    assert svc.desk._jobs == jobs  # nothing new started
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "insufficient_allowance"


def test_the_relay_is_checked_by_the_server_not_the_page(env):
    _, store = env
    svc = researched(store)
    tok = research_token(svc)
    n, g = grant_for(svc, tok, room="lucy-r7")
    bound = svc.binding()
    jobs = dict(svc.desk._jobs)
    s = svc.open()
    # an older Talk room (another tab took over): refused
    with s.lock:
        s.talk_room = "lucy-r8"
    assert svc.confirm_verbal(n, g, bound=bound)["outcome"] == "relay_refused"
    with s.lock:
        s.talk_room = "lucy-r7"
    # a grant for another offer, a forged grant, an expired grant
    other = research_token(svc, seq=2)
    _, g_other = grant_for(svc, other)
    assert svc.confirm_verbal(n, g_other, bound=bound)["outcome"] == "relay_refused"
    assert svc.confirm_verbal(n, g[:-3] + "AAA", bound=bound)["outcome"] == "relay_refused"
    # a replacement offer with the same nonce but different content: the version differs
    c = confirm.verify(tok, user_id=demo_owner().user_id)
    swapped = confirm.mint(act="research", user_id=demo_owner().user_id, fixture_id=D.MAIN,
                           reply_seq=3, run_id=c["run"], nonce=c["n"])  # fmt: skip
    s.cards.clear()
    svc.accept_card(swapped, D.MAIN)
    assert svc.confirm_verbal(n, g, bound=bound)["outcome"] == "stale"
    # no Talk room known (the web process restarted): refused
    with s.lock:
        s.talk_room = None
    assert svc.confirm_verbal(n, g, bound=bound)["outcome"] == "relay_refused"
    assert svc.desk._jobs == jobs  # nothing started by any of them


def test_another_screen_refuses_the_relayed_confirmation(env):
    _, store = env
    svc = researched(store)
    tok = research_token(svc)
    n, g = grant_for(svc, tok)
    stale = dict(svc.binding())
    svc.set_context(None, D.MAIN)  # a new generation of the same match
    assert svc.confirm_verbal(n, g, bound=stale)["outcome"] == "context_changed"


def test_spoken_reassessment_confirmation_is_the_click_path_with_one_paid_check(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, g = grant_for(svc, tok)
    out = svc.confirm_verbal(n, g, bound=svc.binding())
    assert out["outcome"] == "challenge_started", out
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "challenge_returned"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "challenge_returned"
    assert assessments(svc) == ["reservation", "settlement"]


def test_simultaneous_click_and_voice_execute_once(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, g = grant_for(svc, tok)
    bound = svc.binding()
    go = threading.Barrier(2)
    outs = []

    def click():
        go.wait()
        outs.append(svc.confirm_card(tok, bound=bound)["outcome"])

    def voice():
        go.wait()
        outs.append(svc.confirm_verbal(n, g, bound=bound)["outcome"])

    ts = [threading.Thread(target=click), threading.Thread(target=voice)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    assert sorted(outs) == ["challenge_returned", "challenge_started"]
    assert assessments(svc) == ["reservation", "settlement"]  # one paid check


def test_simultaneous_research_confirmations_start_one_run(env):
    _, store = env
    svc = researched(store)
    tok = research_token(svc)
    n, g = grant_for(svc, tok)
    bound = svc.binding()
    go = threading.Barrier(3)
    outs = []

    def one(f):
        go.wait()
        outs.append(f()["outcome"])

    fs = [lambda: svc.confirm_card(tok, bound=bound),
          lambda: svc.confirm_verbal(n, g, bound=bound),
          lambda: svc.confirm_verbal(n, g, bound=bound)]  # fmt: skip
    ts = [threading.Thread(target=one, args=(f,)) for f in fs]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    wait_research(svc)
    assert sorted(outs) == ["research_started", "research_used", "research_used"]


def test_a_withdrawal_racing_the_spoken_confirmation_wins(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, g = grant_for(svc, tok)
    svc.sessions.persist(svc.open(), D.MAIN, [Turn("notice", V.CORRECTION_WITHDRAWN, D.NOW,
                                                   (V.CORRECTED_MARK,))])  # fmt: skip
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "stale"
    assert assessments(svc) == []


def test_reassessment_capacity_gone_after_display_starts_nothing(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, g = grant_for(svc, tok)
    monkeypatch.setattr(svc, "usage", lambda: {"remaining_usd": Decimal("0.01")})
    out = svc.confirm_verbal(n, g, bound=svc.binding())
    assert out["outcome"] == "insufficient_allowance" and assessments(svc) == []


def test_click_only_actions_can_never_be_confirmed_by_voice(env, monkeypatch):
    """An acceptance (agree), a revision decision, a Your View approval or a typed
    reassessment card has no spoken route: a grant naming its nonce never reaches the
    confirmation path, and the path itself refuses them when told it is spoken."""
    _, store = env
    svc = researched(store)
    s = svc.open()
    owner = demo_owner().user_id
    reached = []
    real = svc.confirm_card
    monkeypatch.setattr(svc, "confirm_card", lambda *a, **k: reached.append(1) or real(*a, **k))
    toks = [confirm.mint(act=act, user_id=owner, fixture_id=D.MAIN, reply_seq=1,
                         run_id="r", revision=1, decision="declined")
            for act in ("agree", "decide")]  # fmt: skip
    toks.append(
        confirm.mint(act="challenge", user_id=owner, fixture_id=D.MAIN, reply_seq=1, run_id="r")
    )  # typed (no spoken mark): never by voice
    for tok in toks:
        with s.lock:
            s.cards.setdefault((D.MAIN, 1), []).append(tok)
        n = confirm.verify(tok, user_id=owner)["n"]
        for kind in ("research", "reassessment"):
            _, g = grant_for(svc, tok, kind=kind)
            out = svc.confirm_verbal(n, g, bound=svc.binding())
            assert out["outcome"] in ("stale", "invalid")
    assert reached == []  # the spoken route never reaches the confirmation path for them
    monkeypatch.setattr(svc, "confirm_card", real)
    for tok in toks:
        assert real(tok, bound=svc.binding(), via="voice")["outcome"] == "invalid"
    assert set(VB.KINDS) == {"research", "reassessment"}
    assert assessments(svc) == []


def test_completion_events_are_recorded_for_announcements(env, monkeypatch):
    _, store = env
    svc = researched(store)
    events, cur = svc.action_events_since(None)
    tok = research_token(svc)
    svc.confirm_card(tok, bound=svc.binding())
    wait_research(svc)
    new, cur2 = svc.action_events_since(cur)
    assert [(e["kind"], e["outcome"]) for e in new][-1] == ("research", "completed")
    assert "label" in new[-1] and cur2 > cur
    assert svc.action_events_since(cur2) == ([], cur2)


def test_the_research_card_wording_and_states():
    c = {"act": "research", "f": 1, "n": "x", "run": None}
    w = cards.describe(c, home="Leeds United", away="Fulham", view=None)
    assert w["title"] == "Run full research on Leeds United v Fulham?"
    assert "hasn't started" in w["change"] and w["go"] == "Confirm research"
    assert cards.current_state(c, None, 99) is None  # bound to state, not the newest reply


def test_a_confirmed_research_start_uses_the_exclusive_gate_and_reports_completion(env):
    """Across processes, the existing database gate refuses a second running research
    row (``exclusive``); the panel's own start is unchanged."""
    _, store = env
    svc = researched(store)
    seen = []
    real = svc.desk.start

    def spy(*a, **k):
        seen.append({x: k.get(x) for x in ("exclusive", "confirmed")} | {
            "on_done": k.get("on_done") is not None})  # fmt: skip
        return real(*a, **k)

    svc.desk.start = spy
    tok = research_token(svc)
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "research_started"
    wait_research(svc)
    svc.research_start(D.MAIN, confirmed=True)  # the research panel
    wait_research(svc)
    assert seen[0] == {"exclusive": True, "confirmed": True, "on_done": True}
    assert seen[1]["exclusive"] in (None, False) and seen[1]["on_done"] is True


def test_a_grant_of_one_kind_never_confirms_an_offer_of_the_other(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, g = grant_for(svc, tok, kind="research")  # the right nonce and version, wrong kind
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "stale"
    assert assessments(svc) == []


# ================================================================== E1-E5 refinements
def cancel_grant(svc, tok, room="lucy-r7"):
    c = confirm.verify(tok, user_id=demo_owner().user_id)
    k = "research" if c["act"] == "research" else "reassessment"
    s = svc.open()
    with s.lock:
        s.talk_room = s.talk_room or room
    return c["n"], VB.mint_grant(user_id=demo_owner().user_id, nonce=c["n"],
                                 version=VB.offer_version(tok), room=room, kind=k,
                                 action="cancel")  # fmt: skip


def test_e1_cancelling_a_reassessment_withdraws_it_for_voice_and_screen(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, g = cancel_grant(svc, tok)
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "cancelled"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "offer_cancelled"
    _, cg = grant_for(svc, tok)
    assert svc.confirm_verbal(n, cg, bound=svc.binding())["outcome"] == "offer_cancelled"
    s = svc.open()
    s.card_state.clear()  # a restart: the durable claim still says cancelled
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "offer_cancelled"
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "already_cancelled"
    assert assessments(svc) == []


def test_e1_cancelling_research_and_a_late_confirmation_never_revives_it(env):
    _, store = env
    svc = researched(store)
    jobs = dict(svc.desk._jobs)
    tok = research_token(svc)
    n, g = cancel_grant(svc, tok)
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "cancelled"
    shown = [st for _, lst in svc.cards_for(svc.open(), D.MAIN).items()
             for t, _c, _w, st in lst if t == tok]  # fmt: skip
    assert shown == ["cancelled"]  # the screen no longer offers it
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "offer_cancelled"
    svc.open().card_state.clear()  # a restart
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "offer_cancelled"
    assert svc.desk._jobs == jobs


def test_e1_cancel_after_confirmation_reports_the_truth_and_changes_nothing(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "challenge_started"
    n, g = cancel_grant(svc, tok)
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "already_confirmed"
    assert assessments(svc) == ["reservation", "settlement"]


def test_e1_concurrent_cancel_and_confirm_resolve_to_one_consistent_outcome(env):
    _, store = env
    svc = researched(store)
    starts = []
    real = svc.desk.start
    svc.desk.start = lambda *a, **k: starts.append(1) or real(*a, **k)
    tok = research_token(svc)
    n, g = grant_for(svc, tok)
    _, cg = cancel_grant(svc, tok)
    bound = svc.binding()
    go = threading.Barrier(2)
    outs = {}

    def run_(name, f):
        go.wait()
        outs[name] = f()["outcome"]

    ts = [threading.Thread(target=run_, args=("confirm", lambda: svc.confirm_verbal(
              n, g, bound=bound))),
          threading.Thread(target=run_, args=("cancel", lambda: svc.confirm_verbal(
              n, cg, bound=bound)))]  # fmt: skip
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    wait_research(svc)
    assert (outs, len(starts)) in (
        ({"confirm": "research_started", "cancel": "already_confirmed"}, 1),
        ({"confirm": "offer_cancelled", "cancel": "cancelled"}, 0),
    ), (outs, starts)


def test_e1_cancel_withdraws_only_its_own_offer(env, monkeypatch):
    _, store = env
    svc = researched(store)
    research = research_token(svc, seq=2)
    card = spoken_card(svc, monkeypatch)
    n, g = cancel_grant(svc, research)
    assert svc.confirm_verbal(n, g, bound=svc.binding())["outcome"] == "cancelled"
    assert svc.confirm_card(card, bound=svc.binding())["outcome"] == "challenge_started"


def test_e1_a_grant_for_cancel_cannot_confirm_and_vice_versa(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    n, cg = cancel_grant(svc, tok)
    body, sig = cg.split(".")
    forged = VB._b64(VB._unb64(body).replace(b'"a":"cancel"', b'"a":"confirm"')) + "." + sig
    assert svc.confirm_verbal(n, forged, bound=svc.binding())["outcome"] == "relay_refused"
    assert assessments(svc) == []


def test_e2_negation_screen_and_near_miss_have_distinct_lines():
    assert VB.match("I'll confirm the research on screen").reason == "screen"
    assert VB.NEAR.format(phrase="confirm research") != VB.NEAR_NEGATED
    assert "confirm" not in VB.NEAR_NEGATED and "say exactly" in VB.NEAR
    assert "Nothing has started" in VB.NEAR_SCREEN and "say" not in VB.NEAR_SCREEN


@pytest.mark.parametrize("text", [
    "Lucy, could you do some research on this match?",
    "Can you undertake your full research for Brentford versus Newcastle?",
    "I'd like you to run your full research on this fixture.",
    "Please carry out the research",
    "Start research",
    "Start full research",
])  # fmt: skip
def test_e3_natural_requests_lead_to_an_offer_never_consent(text):
    assert VB.match(text) == VB.Match("request", "research")


@pytest.mark.parametrize("text", [
    "What does your research say?", "Do you have research on this?",
    "Did you do any research on Saka?", "If you ran research what would it cost?",
    "Don't run research", "Your research was interesting",
    "Run the research and then tell me who wins and why the press matters so much now",
])  # fmt: skip
def test_e3_questions_hypotheticals_negations_and_long_analysis_are_not_requests(text):
    assert VB.match(text).verdict == "none"


def test_e3_a_request_naming_another_match_is_clarified_not_offered():
    label = "Leeds United v Fulham"
    assert VB.names_other_match("Can you run your full research for Brentford versus "
                                "Newcastle?", label)  # fmt: skip
    assert not VB.names_other_match("Run your full research on Leeds versus Fulham", label)
    assert not VB.names_other_match("Could you do some research on this match?", label)


def test_e3_a_natural_request_reaches_the_offer_path_once_and_never_the_model(fast):
    async def go():
        c, h, room, *_ = controller(Script())
        await c.set_mode("talk")
        c.say_fn = FakeSay()
        rb = ResearchBridge(c)
        c.bridge.research_offer = rb.research_offer
        c.bridge.match_label = lambda fid: "Leeds United v Fulham"
        c.note_speech_start(None)
        other = "".join(await collect(c.respond(
            "Can you undertake your full research for Brentford versus Newcastle?",
            binding=Binding())))  # fmt: skip
        mine = await collect(c.respond("Lucy, could you do some research on this match?",
                                       binding=Binding()))  # fmt: skip
        for _ in range(20):
            await asyncio.sleep(0.05)
        return c, h, rb, other, mine

    c, h, rb, other, mine = run(go())
    assert "the match on screen" in other and rb.calls == 1 and mine == [] and h.calls == []
    assert c.offers.get("research") is not None


def test_e4_offer_and_claim_notes_are_informational(env, monkeypatch):
    _, store = env
    svc = researched(store)
    card = spoken_card(svc, monkeypatch)
    from .test_cp98wpc_cards import shown_state

    research = research_token(svc, seq=2)
    from diski9.lucy.history import INFO_MARK as INFO

    svc.sessions.persist(svc.open(), D.MAIN, [Turn("notice", "Full research offer…", D.NOW,
                                                   (INFO, "voice:research_offer"))])  # fmt: skip
    n, g = cancel_grant(svc, research)
    svc.confirm_verbal(n, g, bound=svc.binding())  # writes the informational claim note
    assert shown_state(svc, card) is None  # the reassessment card is still actionable
    assert svc.confirm_card(card, bound=svc.binding())["outcome"] == "challenge_started"


@pytest.mark.parametrize("before_s,expected", [(60, "stale"), (-60, "research_started")])
def test_e5_an_offer_from_the_previous_research_week_is_refused(env, monkeypatch,
                                                                before_s, expected):  # fmt: skip
    """Issued one minute before the research-week boundary and confirmed two minutes
    after it (still within its 10-minute expiry): refused. One issued after the
    boundary is accepted."""
    from types import SimpleNamespace

    from diski9.lucy.history import week_start

    _, store = env
    svc = researched(store)
    latest = svc.desk.latest_sealed(svc._owner()[1], D.MAIN)
    boundary = week_start(svc.runtime.clock()).timestamp()
    monkeypatch.setattr(confirm, "time", SimpleNamespace(time=lambda: boundary + 120))
    tok = confirm.mint(act="research", user_id=demo_owner().user_id, fixture_id=D.MAIN,
                       reply_seq=1, run_id=latest.id, now=boundary - before_s)  # fmt: skip
    svc.accept_card(tok, D.MAIN)
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == expected
    wait_research(svc)


# ================================================================== narrow verification
def test_a_crash_after_the_claim_but_before_research_starts_fails_closed(env, monkeypatch):
    _, store = env
    svc = researched(store)

    def boom(*a, **k):
        raise RuntimeError("worker died")

    monkeypatch.setattr(svc.desk, "start", boom)
    tok = research_token(svc)
    out = svc.confirm_card(tok, bound=svc.binding())
    assert out["outcome"] == "research_refused"  # nothing started; said
    svc.open().card_state.clear()
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "research_used"


def test_the_single_use_record_cannot_be_removed_while_its_offer_is_executable():
    """Conversation rows are insert-only for the web role, and the only cleanup deletes
    previous research weeks, whose offers are already refused (E5). Model-context
    trimming never deletes rows."""
    src = (Path(__file__).resolve().parents[1] / "migrations_app" / "versions"
           / "app_0015_lucy_conversations.py").read_text()  # fmt: skip
    assert "insert-only for the web role (no UPDATE, DELETE or TRUNCATE grants)" in src
    assert "WHERE week_start < match_research.current_research_week_start()" in src


def test_after_a_relay_timeout_a_repeat_neither_relays_nor_claims_an_outcome(fast):
    async def go():
        c, h, room, *_ = await offered()
        c.note_speech_start(None)
        await collect(c.respond("Confirm reassessment", binding=Binding()))
        for _ in range(12):
            await asyncio.sleep(0.05)  # the relay times out
        again = "".join(await collect(c.respond("Lucy, confirm reassessment",
                                                binding=Binding())))  # fmt: skip
        await settle()
        return room, again

    room, again = run(go())
    assert len(verbal_sent(room)) == 1  # no second relay, no automatic retry
    assert "still waiting to hear whether that one started" in again
