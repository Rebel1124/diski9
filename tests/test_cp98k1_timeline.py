"""CP9.8 K1: the content-free Talk timeline, schema version 2 (D-TIMELINE correction).

D-TIMELINE (Gate L1 run 3): ``Timeline.event`` silently discarded every event whose name
was not in its fixed list, so six names the code emitted (``utterance``, ``context``,
``refusal``, ``guard``, ``turn_detector``, ``backchannel_gate``) never reached the file.
K1 gives every event its own field schema, writes an unknown name as ``schema_miss``
(without the name), and checks statically and at run time that every emitted event and
field is declared.
"""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path

import pytest

from diski9.lucy import voice_timeline as T
from tests.optional_sdk import needs_voice_sdk

SRC = Path(__file__).resolve().parents[1] / "src" / "diski9" / "lucy"
# the receivers that reach a Timeline (controller.event, timeline.event, meter._emit ...)
EMITTERS = {"event", "_emit", "_event"}


def emitted_events() -> list[tuple[str, str, set[str], bool]]:
    """(file, event name, keyword field names, has **kwargs) for every literal call
    ``<x>.event("name", ...)`` / ``<x>._emit("name", ...)`` in ``diski9.lucy``."""
    out = []
    for path in sorted(SRC.glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            if name not in EMITTERS:
                continue
            first = node.args[0]
            if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                continue
            fields = {k.arg for k in node.keywords if k.arg is not None}
            star = any(k.arg is None for k in node.keywords)
            out.append((path.name, first.value, fields, star))
    return out


def test_the_scan_finds_the_known_emitters():
    names = {n for _, n, _, _ in emitted_events()}
    # the six names run 3 lost, and the K1 additions, are all emitted somewhere
    for n in ("utterance", "context", "refusal", "guard", "turn_detector", "backchannel_gate",
              "admission", "delivery", "supersede", "binding", "speech", "state",
              "voice_reserved", "voice_settled", "turn_result", "turn", "stop_speaking",
              "question", "attempt", "followup", "pause", "recovery", "lifecycle"):  # fmt: skip
        assert n in names, n


def test_every_emitted_event_and_field_is_in_the_schema():
    """Static coverage: an event the schema does not know, or a field it does not declare,
    fails here instead of disappearing from a live session's timeline."""
    for file, name, fields, star in emitted_events():
        assert name in T.SCHEMA, f"{file}: event {name!r} is not in the timeline schema"
        undeclared = fields - set(T.SCHEMA[name])
        assert not undeclared, f"{file}: {name} fields {undeclared} are not declared"
        if star:  # only the turn measures, and one admission flag (K2), use **kwargs
            assert name in ("turn", "admission"), (file, name)


def test_the_turn_measures_are_all_declared():
    from diski9.lucy.voice import TurnTimeline

    t = TurnTimeline(clock=lambda: 1.0)
    for m in ("speech_end", "turn_start", "engine_start", "engine_done", "reply_released",
              "first_audio", "reply_audio", "playout_end", "interrupt", "playback_stopped"):  # fmt: skip
        t.mark(m)
    assert set(t.measures()) <= set(T.SCHEMA["turn"])


def test_the_six_events_run_3_lost_are_now_written(tmp_path):
    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p, clock=lambda: 1.0)
    tl.event("utterance", kind="stop", turn=3)
    tl.event("context", state="match", ok=True, reason=None)
    tl.event("refusal", reason="daily_limit", spoken=True)
    tl.event("guard", spoken=False)
    tl.event("turn_detector", state="degraded")
    tl.event("backchannel_gate", installed=True)
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    assert [r["event"] for r in rows] == ["utterance", "context", "refusal", "guard",
                                          "turn_detector", "backchannel_gate"]  # fmt: skip
    assert [r["seq"] for r in rows] == [1, 2, 3, 4, 5, 6]
    assert tl.misses == 0 and tl.dropped == 0


def test_an_unknown_event_is_counted_and_marked_without_its_name(tmp_path):
    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p, clock=lambda: 1.0)
    tl.event("Newcastle deserve more credit", x="secret")
    row = json.loads(p.read_text())
    assert row == {"at": 1.0, "seq": 1, "event": "schema_miss", "name": "other"}
    assert tl.misses == 1 and "Newcastle" not in p.read_text()
    # the summary reports misses, so a reconciliation shows that something was lost
    assert T.summarise(T.read(p))["schema_misses"] == 1


ADVERSARIAL = [
    "What do you think about Newcastle's chances, Desi?",
    "x" * 49,
    "sk-proj-abcdefghijklmnopqrstuvwxyz0123456789",
    "https://example.com/?token=abc",
    {"text": "secret"},
    ["secret"],
    float("nan"),
    float("inf"),
    -1e12,
    10**12,
    b"secret",
]


@pytest.mark.parametrize("event", sorted(T.SCHEMA))
def test_no_field_accepts_text_or_out_of_range_values(event):
    """Privacy: whatever value a field is given, only a bounded number, a boolean, None,
    a listed code (or "other") or a generated identifier is written."""
    tl = T.Timeline(None)
    for field in T.SCHEMA[event]:
        for bad in ADVERSARIAL:
            row = tl.line(event, **{field: bad})
            if field in row:
                v = row[field]
                assert v is None or isinstance(v, bool) or v == "other" or (
                    isinstance(v, int | float) and math.isfinite(v) and abs(v) <= 1e10
                ), (event, field, bad, v)  # fmt: skip


def test_every_listed_code_is_code_shaped():
    """The closed lists themselves contain codes only (no prose can be configured in)."""
    for codes in (T.REASONS, T.STATUSES, T.AGENT_STATES, T.USER_STATES, T.CONTROLLER_STATES,
                  T.CONTEXT_STATES, T.TURN_KINDS, T.SPEECH_END_SOURCES, T.BROWSER_MEASURES):  # fmt: skip
        for code in codes:
            assert T.CODE.match(code), code


def test_codes_outside_their_list_are_written_as_other():
    tl = T.Timeline(None)
    assert tl.line("talk", state="off", reason="made_up_reason")["reason"] == "other"
    assert tl.line("admission", outcome="admitted", words=2, overlapped=False,
                   previous_running=False)["outcome"] == "admitted"  # fmt: skip
    assert tl.line("admission", outcome="whatever", words=2)["outcome"] == "other"


def test_identifiers_are_generated_ids_only():
    tl = T.Timeline(None)
    assert tl.line("speech", phase="created", handle="speech_0b311aee6b1f")["handle"] == \
        "speech_0b311aee6b1f"  # fmt: skip
    # K2: only LiveKit's generator shape (speech_/item_ + 12 hex digits) is trusted
    for bad in (
        "What about Newcastle?",
        "speech 123",
        "a" * 60,
        "speech_",
        "_abc",
        "speech_newcastlewin",
        "item_0b311aee6b1",
        "speech_0B311AEE6B1F",
        "token_0b311aee6b1f",
        "speech_0b311aee6b1f0",
    ):
        assert "handle" not in tl.line("speech", phase="created", handle=bad), bad


def test_the_summary_reports_the_k1_outcomes(tmp_path):
    p = tmp_path / "t.jsonl"
    tl = T.Timeline(p, clock=lambda: 1.0)
    tl.event("admission", outcome="admitted", turn=1, words=3, overlapped=False,
             previous_running=False)  # fmt: skip
    tl.event("delivery", turn=1, outcome="cancelled_before_audio", chunks=0,
             engine_running=True)  # fmt: skip
    tl.event("supersede", upto=1, cause="transport")
    tl.event("admission", outcome="duplicate", words=3)
    tl.event("binding", turn=None, route="reply", status="fifo_mismatch",
             handle="speech_0123456789ab", oldest=None)  # fmt: skip
    tl.event("stop_speaking", source="match_switch", turn=1, audio_started=False)
    tl.event("turn_result", status="completed", reason=None, tools=0, turn=1, replied=False)
    s = T.summarise(T.read(p))
    assert s["admissions"] == {"admitted": 1, "duplicate": 1}
    assert s["deliveries"] == {"cancelled_before_audio": 1}
    assert s["supersede_causes"] == {"transport": 1}
    assert s["bindings"] == {"fifo_mismatch": 1}
    assert s["stop_sources"] == {"match_switch": 1}
    assert s["schema_misses"] == 0


def test_a_version_1_timeline_still_summarises(tmp_path):
    """Run 3's timeline (schema version 1, no ``seq``) still reads and summarises."""
    p = tmp_path / "t.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in [
        {"at": 1.0, "event": "talk", "state": "on"},
        {"at": 2.0, "event": "turn_result", "status": "completed", "tools": 0},
        {"at": 3.0, "event": "browser", "measure": "end_to_audible_s", "s": 8.7},
    ]) + "\n")  # fmt: skip
    s = T.summarise(T.read(p))
    assert s["talk"]["on"] == 1 and s["turn_results"] == {"completed": 1}
    assert s["admissions"] == {} and s["schema_misses"] == 0


@needs_voice_sdk  # CI #246: needs the pinned SDK
def test_the_header_records_schema_and_sdk_versions(tmp_path):
    from diski9.lucy.voice_worker import timeline_header

    p = tmp_path / "t.jsonl"
    timeline_header(T.Timeline(p, clock=lambda: 1.0))
    row = json.loads(p.read_text())
    assert row["event"] == "timeline" and row["schema"] == T.SCHEMA_VERSION == 2
    assert row["sdk"] == "1.9.1" and row["sdk_supported"] is True


@needs_voice_sdk  # CI #246: needs the pinned SDK
def test_the_sdk_adapter_fails_safe_on_another_version(monkeypatch):
    from diski9.lucy import sdk_compat

    assert sdk_compat.supported()
    assert sdk_compat.context_speech_handle() == (None, "unavailable")  # outside a speech
    monkeypatch.setattr(sdk_compat, "sdk_version", lambda: "1.10.0")
    assert sdk_compat.context_speech_handle() == (None, "unsupported")


def test_stop_sources_are_distinguished_in_the_worker():
    """K1 (run 3: two stop events coincided with the match switch, source unknown)."""
    import inspect

    from diski9.lucy import voice_worker as VW

    src = inspect.getsource(VW.talk_entrypoint)
    assert 'controller.stop_speaking(source="match_switch")' in src
    assert 'controller.stop_speaking(source="owner_control")' in src
