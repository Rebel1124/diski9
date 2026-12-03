"""Run 4 preflight and term-mode local turn handling (offline)."""

import ast
import importlib.util
import inspect
import json

from conftest import SPIKE

from lucy_spike import agent, budget, metrics_log, privacy_log


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SPIKE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_agent_session_passes_local_turn_handling():
    tree = ast.parse(inspect.getsource(agent))
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "AgentSession"
    ]
    assert len(calls) == 2  # Lucy and term test
    assert all("turn_handling" in {k.arg for k in c.keywords} for c in calls)
    ok, detail = _load("privacy_report").sessions_use_local_turn_handling()
    assert ok, detail


def test_hosted_detector_notices_are_recorded_as_codes():
    codes = privacy_log.NOTICE_CODES
    assert codes["adaptive interruption detector initialized"] == "adaptive_detector_created"
    assert codes["turn detection transport latency is too high"] == "cloud_turn_detector_in_use"
    assert (
        codes["transcript arrives after turn has been committed"] == "transcript_after_turn_commit"
    )


def _env(monkeypatch, tmp_path, stop_extra=3.60, **extra):
    monkeypatch.setattr(budget, "DEFAULT_LEDGER", tmp_path / "u.json")
    monkeypatch.setattr(
        budget.Ledger.__init__, "__defaults__", (tmp_path / "u.json", round(stop_extra, 4))
    )
    monkeypatch.setenv("LUCY_RUN_LABEL", "run4")
    monkeypatch.setattr(agent, "selected_voice", lambda: "072d954b-8379-4b6b-816a-bb0cd38725f8")
    from lucy_spike import core, lookup

    monkeypatch.setattr(core, "MAX_RESEARCH_PER_SESSION", 2)
    monkeypatch.setattr(lookup, "MAX_LOOKUPS_PER_SESSION", 6)
    monkeypatch.setattr(lookup, "LOOKUP_SESSION_USD", 0.60)
    monkeypatch.setattr(budget.Ledger, "voice_allowed", lambda self, chars=0: True)
    for k, v in extra.items():
        monkeypatch.setenv(k, v)


def test_preflight_passes_with_run4_settings(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    rows = _load("run4_preflight").checks()
    failed = [r for r in rows if r[0] == "FAIL"]
    assert not failed, failed


def test_preflight_blocks_term_leftovers_and_wrong_stop(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path, stop_extra=0.25, LUCY_TERM_SET="retest")
    rows = {r[1]: r[0] for r in _load("run4_preflight").checks()}
    assert rows["no term-test variables carried over"] == "FAIL"
    # a stop that leaves more than the authorised $3.60 is a blocker
    _env(monkeypatch, tmp_path, stop_extra=19.0)
    rows = {r[1]: r[0] for r in _load("run4_preflight").checks()}
    assert rows["session spending stop"] == "FAIL"  # more than the authorised $3.60


def test_unmeasured_is_not_failed_and_selected_stt_is_derived(tmp_path):
    p = tmp_path / "m.jsonl"
    rows = [
        {
            "event": "term",
            "t": i,
            "session": "b1bb1ff8",
            "hit": i >= 3,
            "keyterms": True,
            "label": f"x{i}",
            "sv": "v2",
            "stt": "nova-3",
            "ktl": "football-v2",
        }
        for i in range(58)
    ]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = metrics_log.summarise(p)
    assert "session b1bb1ff8: 55/58 = 94.83% (target >= 53/58, met)" in s["term_accuracy_note"]
    assert s["understanding"] == {"status": "not measured", "pass": None}
    assert s["research_seconds"]["status"] == "not measured"
    empty = tmp_path / "e.jsonl"
    empty.write_text(json.dumps({"event": "mode", "t": 1, "session": "s", "mode": "talk"}) + "\n")
    assert "Not measured in these records" in metrics_log.summarise(empty)["term_accuracy_note"]


def test_preflight_run5_profile(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path, stop_extra=1.80)
    monkeypatch.setenv("LUCY_RUN_LABEL", "run5")
    from lucy_spike import core, lookup

    monkeypatch.setattr(core, "MAX_RESEARCH_PER_SESSION", 1)
    monkeypatch.setattr(lookup, "MAX_LOOKUPS_PER_SESSION", 3)
    monkeypatch.setattr(lookup, "LOOKUP_SESSION_USD", 0.50)
    pf = _load("run4_preflight")
    pf.select("run5")
    rows = pf.checks()
    assert not [r for r in rows if r[0] == "FAIL"], rows
    assert ("PASS", "acknowledgements not interruptible") in [(r[0], r[1]) for r in rows]
