"""Test 5 Run 3 review: technical regressions (offline; no provider calls)."""

import asyncio
import importlib
import json
import logging

import pytest
from conftest import FIXTURE_A, FakeOpenAI

from lucy_spike import agent, core, metrics_log, privacy_log


def write(p, rows):
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


# ------------------------------------------------------------ A1 metrics crash
def run3_shaped_rows():
    """The Run 3 failure: turn_msg events for replies with no preceding user speech
    (typed Chat turns, research announcements, greeting) carry no e2e_latency."""
    t = 1000.0
    return [
        {"event": "session", "t": t, "session": "r3", "run": "run3", "mode": "lucy"},
        {
            "event": "turn_msg",
            "t": t + 1,
            "session": "r3",
            "run": "run3",
            "label": "cold",
            "llm_node_ttft": 0.8,
        },  # greeting: no e2e_latency  -> KeyError before the fix
        {
            "event": "turn_msg",
            "t": t + 2,
            "session": "r3",
            "run": "run3",
            "label": "warm",
            "e2e_latency": 2.1,
            "llm_node_ttft": 0.9,
        },
        {
            "event": "turn_msg",
            "t": t + 3,
            "session": "r3",
            "run": "run3",
            "label": "warm",
            "e2e_latency": None,
        },
        {
            "event": "turn_msg",
            "t": t + 4,
            "session": "r3",
            "run": "run3",
            "label": "warm",
            "e2e_latency": "n/a",
        },
        {
            "event": "turn",
            "t": t + 5,
            "session": "r3",
            "run": "run3",
            "label": "warm",
            "e2e_latency": 2.4,
        },
        {
            "event": "first_audio",
            "t": t + 6,
            "session": "r3",
            "run": "run3",
            "label": "warm",
            "first_audio_s": 3.1,
        },
        {
            "event": "browser_turn",
            "t": t + 7,
            "session": "browser",
            "run": "run3",
            "mode": "speakers",
            "label": "warm",
            "first_audio_s": 4.0,
        },
        {
            "event": "browser_turn",
            "t": t + 8,
            "session": "browser",
            "run": "run3",
            "mode": "speakers",
            "label": "warm",
        },  # no value: skipped, not zero
        {"event": "interruption", "t": t + 9, "session": "r3", "run": "run3", "stop_s": 0.6},
        {
            "event": "lk_notice",
            "t": t + 9.5,
            "session": "r3",
            "run": "run3",
            "label": "interruption_vad_fallback",
        },
        # an older run in the same file (Run 2: no run label, no mode on browser rows)
        {"event": "turn", "t": t - 500, "session": "r2", "label": "warm", "e2e_latency": 3.0},
        {"event": "browser_turn", "t": t - 400, "session": "browser", "first_audio_s": 6.0},
    ]


def test_run3_summary_no_longer_crashes_and_skips_missing_values(tmp_path):
    p = tmp_path / "m.jsonl"
    write(p, run3_shaped_rows())
    s = metrics_log.summarise(p, run="run3")
    m = s["livekit_message_e2e_warm_s"]
    assert m["n"] == 1 and m["median"] == 2.1  # None and text are not zeros
    assert s["livekit_message_e2e_cold_s"]["n"] == 0
    assert s["livekit_message_e2e_not_measured"] == 3
    assert s["time_to_first_speech_warm_s"]["median"] == 2.4  # not pooled with turn_msg
    assert s["browser_first_audio_by_condition"] == {
        "speakers_warm": {"n": 1, "median": 4.0, "p90": 4.0}
    }
    assert s["interruptions"]["worker_measured"] == 1
    assert s["interruptions"]["adaptive_detector_events"] == 0
    assert s["interruptions"]["fallback_to_vad_notices"] == 1
    assert "interruption_vad_fallback" in s["lk_notices"]


def test_unlabelled_historical_rows_still_summarise(tmp_path):
    p = tmp_path / "m.jsonl"
    write(p, run3_shaped_rows())
    s = metrics_log.summarise(p)  # whole file, both schemas
    assert s["time_to_first_speech_warm_s"]["n"] == 2
    assert "unlabelled_all" in s["browser_first_audio_by_condition"]


@pytest.mark.parametrize("v", [None, "1.2", True, float("nan"), float("inf")])
def test_invalid_values_are_not_measurements(v):
    assert metrics_log._num(v) is None
    assert metrics_log._num(0) == 0.0 and metrics_log._num(1.5) == 1.5


# ------------------------------------------------------------ A2 reuse vs retrieval
def test_findings_retrieval_is_logged_and_separate_from_reuse(ledger, tmp_path):
    c = core.LucyCore(ledger=ledger, openai_client=FakeOpenAI())
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    a = agent.LucyAgent(c, panel=None, metrics=log)

    async def panel(_):
        return None

    a.panel = panel
    a._announce_when_done = lambda op: asyncio.sleep(0)

    async def go():
        a.resolved_ids.add(FIXTURE_A)
        await a.start_research(None, FIXTURE_A, "One moment.")
        run_id = await c.wait()
        await a.get_findings(None, run_id)  # follow-up answered from the sealed run
        await a.preview(None, run_id)
        again = await a.start_research(None, FIXTURE_A, "One moment.")  # explicit repeat request
        assert again["already_researched"]

    asyncio.run(go())
    rep = metrics_log.conversation_report([tmp_path / "m.jsonl"])
    # conversation_report needs an llm/research/turn event to include the session
    s = rep[0]
    assert s["findings_retrieved"] == 2 and s["research_reused"] == 1
    assert c.research_started == 1 and len(c.operations) == 1


# ------------------------------------------------------------ A3 notices, interruption mode
def test_livekit_notices_become_fixed_codes_without_content(tmp_path):
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    privacy_log.attach_notices(log)
    lk = logging.getLogger("livekit.agents")
    old = lk.level
    lk.setLevel(logging.INFO)
    try:
        lk.info(
            "adaptive interruption disabled due to unrecoverable error, falling back to "
            "VAD-based interruption",
            extra={"error": "WebSocket 408 secret-ish detail"},
        )
        lk.warning("TranscriptSynchronizer audio output was detached while text output is x")
        lk.info("unrelated message with user words")
    finally:
        lk.setLevel(old)
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert [r["label"] for r in rows] == [
        "interruption_vad_fallback",
        "transcript_sync_paused_audio_off",
    ]
    assert "408" not in json.dumps(rows) and "user words" not in json.dumps(rows)


def test_interruption_mode_vad_is_default_and_options(monkeypatch):
    monkeypatch.setattr(agent, "MultilingualModel", lambda: "eou")
    assert agent.INTERRUPTION_MODE == "vad"  # owner-approved P9-T5R3-D2
    assert agent.turn_handling()["interruption"] == {"enabled": True, "mode": "vad"}
    monkeypatch.setattr(agent, "INTERRUPTION_MODE", "auto")
    assert agent.turn_handling()["interruption"] == {"enabled": True}  # LiveKit's choice
    monkeypatch.setattr(agent, "INTERRUPTION_MODE", "remote")
    with pytest.raises(agent.config.ConfigError):
        agent.turn_handling()


def test_vad_mode_never_creates_the_remote_adaptive_detector(monkeypatch):
    """LiveKit's own resolver returns no detector when the session mode is 'vad', so the
    hosted inference gateway is never contacted for interruptions."""
    import inspect

    from livekit.agents.voice import agent_activity

    src = inspect.getsource(agent_activity.AgentActivity)
    start = src.index('self._session.interruption_detection == "vad"')
    window = src[start : start + 200]
    assert "return None" in window
    assert src.index('interruption_detection == "vad"') < src.index(
        "inference.AdaptiveInterruptionDetector()"
    )
    # and our session passes mode 'vad' through turn_handling -> AgentSession
    from livekit.agents.voice import agent_session

    assert 'interruption.get("mode", NOT_GIVEN)' in inspect.getsource(agent_session)


# ------------------------------------------------------------ A4 Chat/Talk sync
def test_transcript_sync_pauses_in_chat_and_resumes_in_talk():
    """Switching to Chat disables audio output; LiveKit's synchronizer then passes text
    through unsynchronised (the 14:34:48 warning) and re-enables sync when Talk resumes."""
    from livekit.agents.voice.transcription.synchronizer import TranscriptSynchronizer

    async def go():
        from livekit.agents.voice import io

        class Sink(io.AudioOutput):
            async def capture_frame(self, frame): ...
            def clear_buffer(self): ...
            def flush(self): ...

        sync = TranscriptSynchronizer(
            next_in_chain_audio=Sink(
                label="t", capabilities=io.AudioOutputCapabilities(pause=False)
            ),
            next_in_chain_text=None,
        )
        assert sync.enabled
        sync._on_attachment_changed(audio_attached=False)  # Chat
        assert sync.enabled is False
        sync._warned_asymmetric_detach = True
        sync._on_attachment_changed(audio_attached=True)  # Talk again
        assert sync.enabled is True and sync._warned_asymmetric_detach is False
        await sync.aclose()

    asyncio.run(go())


def test_run_label_reload_isolated():
    importlib.reload(metrics_log)
    assert metrics_log.RUN_LABEL == ""


def test_lookup_summary_counts_paid_cached_and_durations(tmp_path):
    p = tmp_path / "m.jsonl"
    rows = [
        {"event": "lookup", "t": 1, "session": "s", "outcome": "verified", "seconds": 6.2},
        {"event": "lookup", "t": 2, "session": "s", "outcome": "conflicting", "seconds": 9.8},
        {"event": "lookup", "t": 3, "session": "s", "outcome": "reused", "seconds": 0.0},
        {"event": "lookup", "t": 4, "session": "s", "outcome": "failed", "label": "timeout"},
        {"event": "ack_dispatched", "t": 5, "session": "s", "kind": "lookup"},
    ]
    write(p, rows)
    lk = metrics_log.summarise(p)["lookups"]
    assert lk["paid"] == 2 and lk["reused_from_cache"] == 1 and lk["failed"] == 1
    assert lk["seconds"]["median"] == 8.0 and lk["acknowledgements_dispatched"] == 1


# ------------------------------------------------------------ Run 3 acceptance refinements
def test_audio_condition_reported_from_both_sources_without_merging(tmp_path):
    p = tmp_path / "m.jsonl"
    write(p, run3_shaped_rows())
    s = metrics_log.summarise(p, run="run3")
    assert s["audio_condition_browser_reported"] == ["speakers"]
    assert s["audio_condition_recorded"] == "not recorded"  # owner never recorded it


def test_pooled_stt_accuracy_marked_not_for_acceptance(tmp_path):
    p = tmp_path / "m.jsonl"
    write(
        p,
        [
            {
                "event": "term",
                "t": 1,
                "session": "s",
                "hit": True,
                "keyterms": True,
                "sv": "v2",
                "stt": "nova-3",
            }
        ],
    )
    s = metrics_log.summarise(p)
    assert "NOT used for acceptance" in s["term_accuracy_note"]
    assert (
        "Selected configuration: Nova-3, keyterms on, list football-v2" in s["term_accuracy_note"]
    )
    assert "51/58" not in s["term_accuracy_note"]  # no stale hard-coded result


def test_session_filter_isolates_historical_runs_with_browser_window(tmp_path):
    p = tmp_path / "m.jsonl"
    rows = [
        {"event": "turn", "t": 100, "session": "r1", "label": "warm", "e2e_latency": 2.0},
        {"event": "turn", "t": 200, "session": "r1", "label": "warm", "e2e_latency": 3.0},
        {"event": "browser_turn", "t": 150, "session": "browser", "first_audio_s": 4.0},
        {"event": "turn", "t": 900, "session": "r2", "label": "warm", "e2e_latency": 9.0},
        {"event": "browser_turn", "t": 950, "session": "browser", "first_audio_s": 7.0},
        {"event": "agent_state", "t": 1000, "session": "r2", "state": "listening"},
        {"event": "browser_turn", "t": 3000, "session": "browser", "first_audio_s": 1.0},
    ]
    write(p, rows)
    s1 = metrics_log.summarise(p, sessions=["r1"])
    assert s1["time_to_first_speech_warm_s"]["n"] == 2
    assert s1["browser_first_audio_by_condition"]["unlabelled_all"]["n"] == 1
    s2 = metrics_log.summarise(p, sessions=["r2"])
    assert s2["time_to_first_speech_warm_s"]["median"] == 9.0
    assert s2["browser_first_audio_by_condition"]["unlabelled_all"]["median"] == 7.0


def test_outliers_report_context_and_co_occurrence(tmp_path):
    t = 5000.0
    rows = [
        {"event": "lk_notice", "t": t - 30, "session": "r3", "label": "interruption_vad_fallback"},
        {"event": "agent_state", "t": t - 10, "session": "r3", "state": "speaking"},
        {"event": "eou", "t": t, "session": "r3", "end_of_utterance_delay": 42.8181},
        {"event": "llm", "t": t + 6, "session": "r3", "ttft": 5.958},
        {"event": "turn", "t": t + 6.3, "session": "r3", "label": "warm", "e2e_latency": 49.0976},
        {"event": "eou", "t": t + 300, "session": "r3", "end_of_utterance_delay": 0.7},
    ]
    o = metrics_log.outliers(rows, top=1)
    eou = next(x for x in o["outliers"] if x["series"] == "end-of-turn delay")
    assert eou["value_s"] == 42.8181
    assert any(n["event"] == "lk_notice" for n in eou["nearby_events"])
    assert "speaking" in eou["agent_states_prev_15s"]
    g = o["co_occurring_groups"][0]["series"]
    assert ("end-of-turn delay", 42.8181) in g and ("legacy first speech", 49.0976) in g
