"""Run 4 preparation: content-free end-of-turn instrumentation and outlier attribution
(offline). Reproduces the shape of the Run 3 14:20 cluster with synthetic timings."""

import json
import time

from lucy_spike import agent, metrics_log


def _t(hms: str) -> float:
    base = time.localtime(time.time())
    h, m, s = (int(v) for v in hms.split(":"))
    return time.mktime((base.tm_year, base.tm_mon, base.tm_mday, h, m, s, 0, 0, -1))


def _cluster():
    return [
        {
            "event": "user_state",
            "t": _t("14:20:00"),
            "session": "r3",
            "state": "listening",
            "old_state": "speaking",
        },
        {
            "event": "lookup",
            "t": _t("14:20:40"),
            "session": "r3",
            "outcome": "verified",
            "seconds": 38.0,
        },
        {"event": "eou", "t": _t("14:20:42"), "session": "r3", "end_of_utterance_delay": 37.8073},
        {"event": "eou", "t": _t("14:20:44"), "session": "r3", "end_of_utterance_delay": 42.8181},
        {"event": "llm", "t": _t("14:20:50"), "session": "r3", "ttft": 5.4482},
        {"event": "first_audio", "t": _t("14:20:53"), "session": "r3", "first_audio_s": 47.9754},
        {"event": "turn", "t": _t("14:20:54"), "session": "r3", "e2e_latency": 49.0976},
    ]


def test_outliers_report_a_shared_origin_and_operation_start():
    rep = metrics_log.outliers(_cluster())
    eou = [o for o in rep["outliers"] if o["series"] == "end-of-turn delay"]
    assert {o["implied_origin_at"] for o in eou} == {"14:20:04", "14:20:01"}
    grp = rep["co_occurring_groups"][0]
    assert grp["origin_spread_s"] <= 5.0  # one user turn, not several
    near = [n for o in eou for n in o["nearby_events"] if n["event"] == "lookup"]
    assert near and near[0]["seconds"] == 38.0 and "began_dt_s" in near[0]
    assert "neither proves a cause" in rep["note"]


def test_timeline_window_is_content_free():
    tl = metrics_log.timeline(_cluster(), "14:20:00", "14:20:45")
    assert [r["event"] for r in tl] == ["user_state", "lookup", "eou", "eou"]
    assert tl[0]["state"] == "listening" and tl[1]["seconds"] == 38.0
    assert all(
        set(r) <= {"at", "event", "session", *metrics_log.TIMELINE_KEYS, "end_of_utterance_delay"}
        for r in tl
    )


def test_new_run4_events_are_on_the_allowlist(tmp_path):
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    log.write("user_state", state="speaking", old_state="listening")
    log.write("stt_final")
    log.write("lookup_started")
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert [r["event"] for r in rows] == ["user_state", "stt_final", "lookup_started"]
    assert set(rows[1]) == {"event", "t", "session"}  # no text, no length


def test_local_vad_default_and_no_remote_eot():
    import os

    assert agent.INTERRUPTION_MODE == "vad"
    assert not os.environ.get("LUCY_INTERRUPTION_MODE")
    assert not os.environ.get("LIVEKIT_REMOTE_EOT_URL")


def test_long_browser_waits_recorded_separately(tmp_path, monkeypatch):
    from lucy_spike import token_server

    monkeypatch.setattr(
        token_server, "_browser_log", metrics_log.MetricsLog("browser", tmp_path / "b.jsonl")
    )
    assert token_server.record_browser_metric({"event": "browser_turn_long", "first_audio_s": 47.9})
    assert not token_server.record_browser_metric({"event": "browser_turn", "first_audio_s": 75.0})
    rows = [json.loads(x) for x in (tmp_path / "b.jsonl").read_text().splitlines()]
    assert [r["event"] for r in rows] == ["browser_turn_long"]
    js = (metrics_log.LOCAL.parent / "client" / "app.js").read_text()
    assert 'event: "browser_turn_long"' in js and "if (s < 15)" in js
