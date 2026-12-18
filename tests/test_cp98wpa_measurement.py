"""CP9.8 WP-A: measurement integrity (offline; no LiveKit server, no provider).

Reproduces the 18 Dec 2026 Talk diagnostics (content-free) and checks that each measure
now comes from its own utterance, on one clock domain, or is an honest null with a reason:

- RC2: a turn committed while LiveKit still reported the owner speaking took the previous
  utterance's speech end (21-118 s "commit delays");
- follow-ups compared the monotonic controller clock with a wall-clock speech end (null);
- a combined delivery stamped one first-audio time on every question it carried;
- the interruption measure was never closed (``playback_stopped`` was never marked);
- the terminal "heard" diagnostic was written before the playback report it depended on;
- the browser barge probe could start in Lucy's silence tail and report an unrelated stop.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time

import pytest

from diski9.lucy import voice as V
from diski9.lucy import voice_timeline as T
from tests.test_cp98b_voice_controller import (
    Script,
    collect,
    controller,
    run,
    secret,  # noqa: F401 - autouse fixture
    settle,
)


def events(c):
    out = []
    c._event = lambda n, **f: out.append((n, f))
    return out


async def cut(task):
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def wall_tl(**kw):
    """The production timeline: monotonic durations, wall-clock correlation."""
    return V.TurnTimeline(clock=time.monotonic, wall=time.time, **kw)


# ================================================================== TurnTimeline domains
def test_durations_never_cross_clock_domains():
    tl = V.TurnTimeline(clock=lambda: 5.0, wall=lambda: 1_800_000_000.0)
    tl.mark_wall("speech_end", 1_799_999_999.4)  # LiveKit (wall)
    tl.mark("turn_start")  # local: both domains
    tl.marks["engine_start"] = 5.0
    tl.marks["engine_done"] = 8.25  # local only (clock domain)
    assert tl.gap("speech_end", "turn_start") == 0.6  # wall against wall
    assert tl.gap("engine_start", "engine_done") == 3.25  # clock against clock
    tl.mark_wall("first_audio", 1_800_000_009.0)
    # an external wall time never meets a clock-only mark
    assert tl.gap("engine_start", "first_audio") is None


def test_mixed_clock_reproduction_follow_up_before_and_after():
    """Before WP-A a controller-made timeline was monotonic while LiveKit's speech end was
    wall-clock: the guard ``end <= turn_start`` failed and the measure was silently null,
    or (for interrupts) a wall time was subtracted from a monotonic one."""
    mono = time.monotonic()
    wall = time.time()
    assert wall - mono > 1e6  # the two clocks really are different domains here
    tl = wall_tl()
    tl.mark_wall("speech_end", wall - 0.7)
    tl.mark("turn_start")
    m = tl.measures()
    assert 0.6 < m["commit_delay_server_s"] < 2.0  # measured, on the wall domain


def test_explicit_marks_keep_the_pre_wpa_contract():
    tl = V.TurnTimeline(clock=lambda: 0)
    for name, at in (("speech_end", 10.0), ("turn_start", 10.6), ("first_audio", 12.4)):
        tl.mark(name, at)
    m = tl.measures()
    assert m["commit_delay_server_s"] == 0.6 and m["first_audio_server_s"] == 2.4
    assert m["null_reasons"] is None or "commit_delay_server_s" not in m["null_reasons"]


# ================================================================== RC2 stale attribution
def _speaking_controller():
    c, h, *_ = controller(Script(reply="Brookvale."))
    return c, h


@pytest.mark.parametrize("stale_by", [21.192, 32.385, 52.5, 117.848])
def test_rc2_a_turn_committed_while_speaking_never_takes_the_previous_speech_end(
    stale_by, monkeypatch
):
    """Turn 20 shape: admitted at 531.610 s while LiveKit still reported speech; the
    speech-end report came at 531.621 s; the recorded delay was the previous utterance's
    (32.4 s). Now: null with a reason, then the late end as its own measure.

    CP9.8 WP-B: the speech-state gate now holds such a turn until the owner stops (see
    tests/test_cp98wpb_*.py); the measurement layer is checked here with the gate off."""
    monkeypatch.setattr(V.VoiceController, "_gate_needed", lambda self: False)

    async def go():
        c, h = _speaking_controller()
        ev = events(c)
        await c.set_mode("talk")
        now = time.time()
        c.note_speech_end(now - stale_by, "vad_speech_end")  # the previous utterance
        c.note_speech_start(now - 3.0)  # this utterance began
        c.on_user_state("speaking")  # and LiveKit still reports speech
        tl = wall_tl()
        out = await collect(c.respond("Who wins on Saturday", timeline=tl))
        before = tl.measures()
        await asyncio.sleep(0.011)
        c.note_speech_end(time.time(), "vad_speech_end")  # this utterance's own end
        c.on_user_state("listening")
        await settle()
        return tl, before, out, ev

    tl, before, out, ev = run(go())
    assert out  # the turn itself is unchanged (no behavioural change in WP-A)
    assert before["commit_delay_server_s"] is None
    assert before["null_reasons"]["commit_delay_server_s"] == "admitted_while_speaking"
    assert before["admitted_while_speaking"] is True
    after = tl.measures()
    assert after["commit_delay_server_s"] is None  # never negative, never stale
    assert after["speech_end_source"] == "after_commit"
    assert 0.0 <= after["speech_end_after_commit_s"] < 1.0
    assert ("endpointing", {"phase": "speech_end_after_commit",
                            "lag_s": after["speech_end_after_commit_s"]}) in ev  # fmt: skip
    assert all(v is None or v < stale_by for k, v in after.items()
               if k.endswith("_s") and isinstance(v, float))  # fmt: skip


def test_a_genuine_long_delay_is_recorded_not_rejected():
    async def go():
        c, h = _speaking_controller()
        await c.set_mode("talk")
        now = time.time()
        c.note_speech_start(now - 15.0)
        c.note_speech_end(now - 12.0, "vad_speech_end")  # the owner stopped 12 s ago
        tl = wall_tl()
        await collect(c.respond("Who wins?", timeline=tl))
        await settle()
        return tl.measures()

    m = run(go())
    assert 11.9 < m["commit_delay_server_s"] < 13.0
    assert m["admitted_while_speaking"] is False and m["speech_end_source"] == "vad_speech_end"


def test_an_end_before_the_latest_start_is_stale_not_used():
    async def go():
        c, h = _speaking_controller()
        await c.set_mode("talk")
        now = time.time()
        c.note_speech_end(now - 40.0, "vad_speech_end")
        c.note_speech_start(now - 2.0)  # a later start whose end was never reported
        tl = wall_tl()
        await collect(c.respond("Who wins?", timeline=tl))
        await settle()
        return tl.measures()

    m = run(go())
    assert m["commit_delay_server_s"] is None
    assert m["null_reasons"]["commit_delay_server_s"] == "stale_speech_end"


def test_a_missing_speech_end_is_null_with_a_reason():
    async def go():
        c, h = _speaking_controller()
        await c.set_mode("talk")
        tl = wall_tl()
        await collect(c.respond("Who wins?", timeline=tl))
        await settle()
        return tl.measures()

    m = run(go())
    assert m["commit_delay_server_s"] is None and m["first_audio_server_s"] is None
    assert m["null_reasons"]["commit_delay_server_s"] == "no_speech_end"


def test_livekit_message_metrics_win_over_the_controller_fallback():
    async def go():
        c, h = _speaking_controller()
        await c.set_mode("talk")
        now = time.time()
        c.note_speech_end(now - 50.0, "state_change")  # older; must not be used
        tl = wall_tl()
        tl.mark_wall("speech_end", now - 0.8)  # the message's own stopped_speaking_at
        await collect(c.respond("Who wins?", timeline=tl))
        await settle()
        return tl.measures()

    m = run(go())
    assert 0.7 < m["commit_delay_server_s"] < 2 and m["speech_end_source"] == "message_metrics"


# ================================================================== follow-ups and combined
def _fragment_flow(addition_end_offset=0.5):
    # CP9.8 WP-B: the follow-up and combined delivery as they still occur past the B2
    # merge bound (before it, an addition before any audio merges into one question)
    V_MAX, V.MAX_MERGES = V.MAX_MERGES, 0
    try:
        return _fragment_flow_inner(addition_end_offset)
    finally:
        V.MAX_MERGES = V_MAX


def _fragment_flow_inner(addition_end_offset):
    gate = threading.Event()

    async def go():
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate),
                              Script(reply="Combined."))  # fmt: skip
        ev = events(c)
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        now = time.time()
        c.note_speech_start(now - 4)
        c.note_speech_end(now - 1.0, "vad_speech_end")
        a = asyncio.ensure_future(collect(c.respond("Question.", timeline=wall_tl())))
        await asyncio.sleep(0.01)
        await cut(a)
        add_tl = wall_tl()
        add_tl.mark_wall("speech_end", time.time() - addition_end_offset)
        b = asyncio.ensure_future(collect(c.respond("And at home?", timeline=add_tl)))
        await asyncio.sleep(0.01)
        gate.set()
        for _ in range(200):  # LiveKit reports speaking once released text is voiced
            if c.attempt is not None and c.attempt.items:
                break
            await asyncio.sleep(0.005)
        c.on_agent_state("speaking")  # the original answer starts playing
        out = await b
        await settle()
        c.on_agent_state("listening")
        c.add_tl = add_tl
        return c, h, out, ev

    return run(go())


def test_a_follow_up_is_measured_from_its_own_last_addition_on_one_clock():
    c, h, out, ev = _fragment_flow()
    assert [x[0] for x in h.calls] == ["Question.", "And at home?"]
    fu = next(q for q in c.questions if q.kind == "follow_up")
    m = fu.speech.timeline.measures()
    assert m["follow_up"] is True and m["speech_end_source"] == "follow_up_addition"
    assert m["commit_delay_server_s"] is None
    assert m["null_reasons"]["commit_delay_server_s"] == "deferred_follow_up"
    assert m["followup_deferral_s"] is not None and 0.4 < m["followup_deferral_s"] < 30
    # exactly from the addition's own speech end (not the controller's latest one)
    tl = fu.speech.timeline
    assert tl.walls["speech_end"] == c.add_tl.walls["speech_end"]
    assert m["followup_deferral_s"] == round(tl.walls["turn_start"] - tl.walls["speech_end"], 3)


def test_a_combined_delivery_has_one_first_audio_and_the_rest_marked_shared():
    c, h, out, ev = _fragment_flow()
    head = next(q for q in c.questions if q.kind == "ordinary")
    fu = next(q for q in c.questions if q.kind == "follow_up")
    mh, mf = head.speech.timeline.measures(), fu.speech.timeline.measures()
    assert mh["first_audio_server_s"] is not None and mh["first_audio_attempt"] is not None
    assert mh["shared_with"] is None
    assert mf["first_audio_server_s"] is None and mf["shared_with"] == head.qid
    assert mf["null_reasons"]["first_audio_server_s"] == "shared_delivery"


def test_the_question_event_carries_its_match_and_speech_state():
    c, h, out, ev = _fragment_flow()
    adm = [f for n, f in ev if n == "question" and f.get("phase") == "admitted"]
    assert adm and all("fixture" in f and "while_speaking" in f for f in adm)
    rows = [T.Timeline(None).line("question", **f) for f in adm]
    assert all(isinstance(r.get("fixture"), int | type(None)) for r in rows)


# ================================================================== interruption
def test_an_interruption_over_audio_is_closed_when_playback_stops():
    async def go():
        c, h = _speaking_controller()
        gate = threading.Event()
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Who wins?", timeline=wall_tl())))
        await asyncio.sleep(0.01)
        q = c.questions[-1]
        c.on_agent_state("speaking")
        await c.on_interrupt(time.time())  # LiveKit's wall time
        await asyncio.sleep(0.05)
        c.on_agent_state("listening")
        gate.set()
        await cut(a)
        await settle()
        return q.speech.timeline.measures()

    m = run(go())
    assert m["interruption_server_s"] is not None and 0.0 <= m["interruption_server_s"] < 1.0


def test_an_interruption_while_thinking_is_not_an_audio_stop():
    async def go():
        gate = threading.Event()
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Who wins?", timeline=wall_tl())))
        await asyncio.sleep(0.01)
        q = c.questions[-1]
        await c.on_interrupt(time.time())  # agent not speaking
        gate.set()
        await cut(a)
        await settle()
        return q.speech.timeline.measures()

    m = run(go())
    assert m["interruption_server_s"] is None
    assert m["null_reasons"]["interruption_server_s"] == "no_audio"


def test_playback_ending_long_after_an_interruption_is_not_its_stop(monkeypatch):
    monkeypatch.setattr(V, "INTERRUPT_STOP_WINDOW_S", 0.02)

    async def go():
        gate = threading.Event()
        c, h, *_ = controller(Script(tools=("team_ratings",), gate=gate))
        await c.set_mode("talk")
        a = asyncio.ensure_future(collect(c.respond("Who wins?", timeline=wall_tl())))
        await asyncio.sleep(0.01)
        q = c.questions[-1]
        c.on_agent_state("speaking")
        await c.on_interrupt(time.time())
        await asyncio.sleep(0.1)  # Lucy carried on (an acknowledgement)
        c.on_agent_state("listening")
        gate.set()
        await cut(a)
        await settle()
        return q.speech.timeline.measures()

    m = run(go())
    assert m["interruption_server_s"] is None
    assert m["null_reasons"]["interruption_server_s"] == "playback_not_stopped"


# ================================================================== heard ordering
def test_the_settled_heard_count_follows_a_late_playback_report():
    """488.966 s: questions closed with heard 0 before the 488.970 s report showed 8 of 10
    chunks heard. The terminal event now says reports were pending and a ``heard`` event
    gives the settled count."""

    class Bound:
        bound = True

    async def go():
        c, h, *_ = controller(Script(reply="One. Two. Three."))
        ev = events(c)
        await c.set_mode("talk")
        out = await collect(c.respond("Who wins?", timeline=wall_tl()))
        q = c.questions[-1]
        a = q.attempt_list[-1]
        a.binding = Bound()  # bound to a LiveKit handle whose report is still due
        a.reported = False
        q.heard.clear()
        q.outcome = None  # unit level: as if still playing when the switch arrives
        c._terminal(q, "match_switched")  # the switch closes it first
        await asyncio.sleep(0.05)
        c._attempt_report(a, True, sum(len(t) + 1 for _, _, t in a.items[:2]), True)
        await asyncio.sleep(0.3)
        return q, ev, out

    q, ev, out = run(go())
    term = [f for n, f in ev if n == "question" and f.get("phase") == "terminal"]
    heard = [f for n, f in ev if n == "question" and f.get("phase") == "heard"]
    assert term[-1]["reports_pending"] is True and term[-1]["heard"] == 0
    assert heard and heard[-1]["heard"] == 2 and heard[-1]["reports_pending"] is False
    assert heard[-1]["outcome"] == "match_switched"
    assert T.Timeline(None).line("question", **heard[-1])["phase"] == "heard"


def test_no_heard_event_when_nothing_was_pending():
    async def go():
        c, h, *_ = controller(Script(reply="One."))
        ev = events(c)
        await c.set_mode("talk")
        await collect(c.respond("Who wins?", timeline=wall_tl()))
        q = c.questions[-1]
        c._terminal(q, "stopped")
        await asyncio.sleep(0.2)
        return ev

    ev = run(go())
    assert not [f for n, f in ev if n == "question" and f.get("phase") == "heard"]


# ================================================================== endpointing probe
def test_the_endpointing_probe_derives_the_sdk_path_and_is_consumed_per_commit():
    from diski9.lucy.voice_worker import EndpointingProbe

    rows = []
    t = [100.0]
    p = EndpointingProbe(event=lambda n, **f: rows.append((n, f)), clock=lambda: t[0])
    p.predicted(0.12, 0.031)
    p.threshold(0.25)
    assert rows[-1] == ("endpointing", {"phase": "prediction", "probability": 0.12,
                                        "threshold": 0.25, "path": "max_delay",
                                        "inference_s": 0.031})  # fmt: skip
    p.predicted(0.91, 0.02)
    p.threshold(0.25)
    t[0] = 100.6
    got = p.take(t[0])
    assert got == {"probability": 0.91, "threshold": 0.25, "path": "min_delay", "age_s": 0.6}
    assert p.take(t[0])["path"] == "no_prediction"  # consumed
    p.predicted(None, 0.5, failed=True)
    assert p.take(t[0])["path"] == "failed"
    for _, f in rows:
        assert T.Timeline(None).line("endpointing", **f) == {"event": "endpointing", **f}


def test_the_controller_attaches_the_latest_prediction_to_the_turn():
    from diski9.lucy.voice_worker import EndpointingProbe

    async def go():
        c, h = _speaking_controller()
        await c.set_mode("talk")
        c.endpointing = EndpointingProbe(clock=c.clock)
        c.endpointing.predicted(0.4, 0.01)
        c.endpointing.threshold(0.2)
        tl = wall_tl()
        await collect(c.respond("Who wins?", timeline=tl))
        await settle()
        return tl.measures()

    m = run(go())
    assert m["eot_probability"] == 0.4 and m["eot_threshold"] == 0.2
    assert m["eot_path"] == "min_delay" and m["eot_age_s"] is not None


def test_the_guarded_detector_reports_to_the_probe():
    pytest.importorskip("livekit.plugins.turn_detector")
    from diski9.lucy import voice_worker as VW

    probe = VW.EndpointingProbe()
    cls = VW.classes()["GuardedTurnDetector"]
    base = cls.__mro__[1]

    async def fake_predict(self, chat_ctx, *, timeout=3):
        return 0.07

    async def fake_threshold(self, language):
        return 0.3

    det = cls.__new__(cls)
    det.health, det.probe = VW.DetectorHealth(lambda: None, lambda: None), probe
    orig = base.predict_end_of_turn, base.unlikely_threshold
    base.predict_end_of_turn, base.unlikely_threshold = fake_predict, fake_threshold
    try:
        p = asyncio.run(det.predict_end_of_turn(None))
        t = asyncio.run(det.unlikely_threshold("en"))
    finally:
        base.predict_end_of_turn, base.unlikely_threshold = orig
    assert (p, t) == (0.07, 0.3) and probe.take(time.monotonic())["path"] == "max_delay"


# ================================================================== schema and summary
def test_turn_rows_keep_null_reasons_as_codes_only():
    tl = wall_tl()
    tl.null_reasons["speech_end"] = "admitted_while_speaking"
    tl.mark("turn_start")
    m = tl.measures()
    row = T.Timeline(None).line("turn", turn=1, interrupted=False, **m)
    assert row["null_reasons"]["commit_delay_server_s"] == "admitted_while_speaking"
    bad = T.Timeline(None).line(
        "turn",
        null_reasons={"commit_delay_server_s": "Hello there", "text": "admitted_while_speaking"},
    )
    assert "null_reasons" not in bad or bad["null_reasons"] is None


def test_the_summary_reports_valid_measures_and_attribution(tmp_path):
    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p, clock=lambda: 1.0)
    tl.event("turn", turn=1, kind="ordinary", commit_delay_server_s=0.74, engine_s=3.2,
             admitted_while_speaking=False, eot_path="min_delay")  # fmt: skip
    tl.event("turn", turn=2, kind="ordinary", commit_delay_server_s=None,
             speech_end_after_commit_s=2.1, admitted_while_speaking=True,
             eot_path="min_delay",
             null_reasons={"commit_delay_server_s": "admitted_while_speaking"})  # fmt: skip
    tl.event("turn", turn=3, kind="ordinary", follow_up=True, shared_with=2,
             null_reasons={"first_audio_server_s": "shared_delivery"})  # fmt: skip
    tl.event("question", turn=2, phase="heard", heard=8, segments=10)
    s = T.summarise(T.read(p))
    assert s["server_measures_by_kind"]["ordinary"]["commit_delay_server_s"]["n"] == 1
    assert s["server_measures_by_kind"]["ordinary"]["speech_end_after_commit_s"]["n"] == 1
    assert s["admitted_while_speaking"] == 1 and s["shared_deliveries"] == 1
    assert s["eot_paths"] == {"min_delay": 2}
    assert s["null_reasons"] == {"commit_delay_server_s:admitted_while_speaking": 1,
                                 "first_audio_server_s:shared_delivery": 1}  # fmt: skip
    assert s["heard_settled_later"] == 1


def test_browser_measures_are_linked_by_turn_id_and_bounded():
    tl = T.Timeline(None)
    rows = []
    tl.event = lambda n, **f: rows.append((n, f))
    assert tl.browser({"m": "barge_to_silence_s", "s": 0.42, "turn": 12})
    assert tl.browser({"m": "barge_not_stopped_s", "s": 3.0, "turn": "Hi"})
    assert not tl.browser({"m": "barge_to_silence_s", "s": -0.2})
    assert rows == [
        ("browser", {"measure": "barge_to_silence_s", "s": 0.42, "turn": 12}),
        ("browser", {"measure": "barge_not_stopped_s", "s": 3.0, "turn": None}),
    ]


# ================================================================== worker wiring
def test_the_worker_uses_monotonic_durations_and_wall_clock_speech_end():
    import inspect

    from diski9.lucy import voice_worker as VW

    src = inspect.getsource(VW.classes)
    assert "TurnTimeline(clock=time.monotonic, wall=time.time)" in src
    assert 'tl.mark_wall("speech_end", ended)' in src
    ws = inspect.getsource(VW.watch_session_states)
    assert "controller.note_speech_start(" in ws and "controller.note_speech_end(" in ws
    ep = inspect.getsource(VW.talk_entrypoint)
    assert "controller.endpointing = probe" in ep and "probe.last = None" in ep


def test_timeline_rows_stay_content_free_for_every_new_field():
    tl = T.Timeline(None)
    for field in ("followup_deferral_s", "speech_end_after_commit_s", "eot_probability",
                  "eot_threshold", "eot_age_s", "first_audio_attempt", "shared_with"):  # fmt: skip
        assert field not in tl.line("turn", **{field: "Newcastle"})
    assert tl.line("turn", eot_path="newcastle")["eot_path"] == "other"
    assert (
        json.dumps(tl.line("endpointing", phase="prediction", probability=2.0))
        == '{"event": "endpointing", "phase": "prediction"}'
    )


# ================================================================== browser probe (Chromium)
PROBE_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.setContent('<html><body></body></html>');
  await p.addScriptTag({ content: SRC });
  const out = await p.evaluate(() => {
    const P = window.diski9LucyTalk.probe, L = P.limits;
    // ticks: [t, micLoud, lucyLoud] on one browser clock; returns the reports
    function runSeq(seq) {
      const s = P.fresh(); const rep = [];
      for (const [t, m, l] of seq) { for (const r of P.step(s, t, m, l)) { rep.push(r); } }
      return rep;
    }
    const ticks = (from, to, m, l) => { const a = []; for (let t = from; t <= to; t += 20) { a.push([t, m, l]); } return a; };
    return {
      limits: L,
      // 1. a genuine barge: Lucy loud, the owner speaks over her at 1000, she stops at 1300
      stop: runSeq([...ticks(0, 980, false, true), ...ticks(1000, 1280, true, true),
                    ...ticks(1300, 1700, true, false)]),
      // 2. the owner already speaking when Lucy starts (previously never measured)
      already: runSeq([...ticks(0, 200, true, false), ...ticks(220, 600, true, true),
                       ...ticks(620, 1000, true, false)]),
      // 3. the owner speaks in Lucy's silence tail (not over her): no barge
      tail: runSeq([...ticks(0, 500, false, true), ...ticks(520, 600, false, false),
                    ...ticks(520 + 100, 900, true, false)].sort((a, b) => a[0] - b[0])),
      // 4. Lucy carries on (an acknowledgement): bounded, reported as not stopped
      carry: runSeq([...ticks(0, 480, false, true), ...ticks(500, 700, true, true),
                     ...ticks(720, 5000, false, true), ...ticks(5020, 5400, false, false)]),
      // 5. end of the owner's speech to Lucy audible (unchanged)
      audible: runSeq([...ticks(0, 400, true, false), ...ticks(420, 1400, false, false),
                       ...ticks(1420, 1600, false, true)]),
    };
  });
  out.errors = errors;
  console.log(JSON.stringify(out)); await b.close();
})();
"""


def test_browser_barge_probe_measures_only_real_overlaps():
    from pathlib import Path

    from tests.test_cp96d_lucy_ui import _node

    src = Path(V.__file__).resolve().parents[1] / "app" / "lucy_static" / "lucy_talk.js"
    out = _node(PROBE_JS, f"const SRC = {json.dumps(src.read_text())};\n")
    assert out["errors"] == []
    assert out["stop"] == [["barge_to_silence_s", 280]]  # 1000 -> last loud 1280 (ms)
    assert out["already"] == [["barge_to_silence_s", 380]]  # overlap began at 220
    assert all(r[0] != "barge_to_silence_s" for r in out["tail"])
    assert out["carry"] == [["barge_not_stopped_s", out["limits"]["bargeMaxMs"]]]
    assert len(out["audible"]) == 1 and out["audible"][0][0] == "end_to_audible_s"
    assert out["audible"][0][1] == 1420 - 400
