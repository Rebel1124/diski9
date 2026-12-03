"""Test 3 tooling (offline): audition text, credit pre-flight, blind order, scoring,
selection and cleanup. No provider calls."""

import json
import subprocess
import sys

import pytest
from conftest import SPIKE

from lucy_spike import agent, budget

sys.path.insert(0, str(SPIKE / "scripts"))
import voice_audition as va  # noqa: E402


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(va, "OUT", tmp_path / "audition")
    monkeypatch.setattr(va, "SELECTION", tmp_path / "voice_selection.json")
    (tmp_path / "audition").mkdir()
    return tmp_path


def test_audition_text_covers_required_content():
    t = va.AUDITION_TEXT
    for must in (
        "Chelsea",
        "Liverpool",
        "Mohamed Salah",
        "Fernández",
        "Mamelodi Sundowns",
        "Kaizer Chiefs",
        "Teboho Mokoena",
        "expected goals",
        "forty-three percent",
        "Match Lab",
        "disagree",
    ):
        assert must in t
    assert 400 <= len(t) <= 520  # about 470 credits per voice
    assert sum(w for _, w, _ in va.CRITERIA) == 100


def test_credit_preflight_uses_recorded_balance_and_reserve(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    assert va.check_credits(led, 6)["ok"] is False  # no recorded balance -> refuse
    led.set_cartesia_remaining(19_208)
    pre = va.check_credits(led, 6)
    assert pre["credits_needed"] == 6 * len(va.AUDITION_TEXT)
    assert pre["ok"] and pre["remaining_after"] == 19_208 - pre["credits_needed"]
    led.set_cartesia_remaining(2_000 + 6 * len(va.AUDITION_TEXT) - 1)
    assert va.check_credits(led, 6)["ok"] is False  # would cross the 2,000 reserve


def test_shortlist_filters_and_ranks():
    voices = [
        {
            "id": "1",
            "name": "Ava",
            "language": "en",
            "description": "Warm, friendly British woman, conversational",
        },
        {"id": "2", "name": "Newsy", "language": "en", "description": "Clear news announcer"},
        {"id": "3", "name": "Kiddo", "language": "en", "description": "Cheerful child voice"},
        {"id": "4", "name": "Lea", "language": "fr", "description": "Warm French"},
        {"id": "5", "name": "Mia", "language": "en", "description": "Confident American woman"},
    ]
    rows = va.shortlist(voices)
    assert [r["id"] for r in rows] == ["1", "5"]
    assert rows[0]["accent"] == "british"


def test_blind_order_and_weighted_scores(out):
    manifest = [{"id": f"v{i}", "name": f"N{i}"} for i in range(4)]
    key = va.blind_order(manifest, seed=7)
    assert sorted(key) == ["A", "B", "C", "D"] and sorted(key.values()) == ["v0", "v1", "v2", "v3"]
    best = {c: 5 for c, _, _ in va.CRITERIA}
    worst = {c: 1 for c, _, _ in va.CRITERIA}
    assert va.weighted(best) == 100 and va.weighted(worst) == 0
    with pytest.raises(ValueError):
        va.weighted({**best, "warmth": 6})


def test_reveal_maps_letters_and_scores(out):
    manifest = [{"id": "vx", "name": "Xena"}, {"id": "vy", "name": "Yara"}]
    (va.OUT / "manifest.json").write_text(json.dumps(manifest))
    (va.OUT / "blind_key.json").write_text(json.dumps({"A": "vy", "B": "vx"}))
    va.write_scoresheet(["A", "B"])
    rows = list((va.OUT / "scores.csv").read_text().splitlines())
    head = rows[0].split(",")
    rows[1] = ",".join(["A", *["4"] * len(va.CRITERIA), "0", "nice"])
    (va.OUT / "scores.csv").write_text("\n".join(rows) + "\n")
    res = {r["label"]: r for r in va.reveal()}
    assert head[0] == "label" and res["A"]["name"] == "Yara" and res["A"]["weighted"] == 75.0
    assert res["B"]["weighted"] is None


def test_select_feeds_worker_and_cleanup_removes_audio_only(out, monkeypatch):
    (va.OUT / "a.wav").write_bytes(b"RIFF")
    (va.OUT / "b.wav").write_bytes(b"RIFF")
    (va.OUT / "manifest.json").write_text("[]")
    (va.OUT / "scores.csv").write_text("label\n")
    va.select("voice-123", "Candidate", "warm")
    monkeypatch.delenv("LUCY_VOICE_ID", raising=False)
    monkeypatch.setattr(agent, "VOICE_SELECTION", va.SELECTION)
    assert agent.selected_voice() == "voice-123"
    monkeypatch.setenv("LUCY_VOICE_ID", "override")
    assert agent.selected_voice() == "override"
    assert va.cleanup() == 2
    assert not list(va.OUT.glob("*.wav")) and not (va.OUT / "manifest.json").exists()
    assert (va.OUT / "scores.csv").exists() and va.SELECTION.exists()


def test_live_commands_refuse_without_flag():
    for cmd in (["list"], ["generate", "--voice", "x"]):
        r = subprocess.run(
            [sys.executable, str(SPIKE / "scripts/voice_audition.py"), *cmd],
            capture_output=True,
            text=True,
        )
        assert r.returncode != 0 and "--live" in r.stderr


def test_generate_refuses_more_than_six_voices(monkeypatch):
    import asyncio

    with pytest.raises(SystemExit, match="1-6"):
        asyncio.run(va.generate(None, [f"v{i}" for i in range(7)]))
