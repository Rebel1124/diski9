"""Run 3 conditional approval: Lucy's identity, "young lady" / "young man", context-sensitive
handling of forms of address, the evidence-not-proof cutoff wording and per-run metrics.
These are offline checks of the configuration only; Lucy's live personality is judged by
the owner in Run 3."""

import copy
import importlib
import json

import pytest
from conftest import FIXTURE_A, FakeOpenAI

from lucy_spike import core, metrics_log, profiles


def norm(t: str) -> str:
    return " ".join(t.split())


# ------------------------------------------------------------ identity
def test_lucy_knows_her_name_role_and_is_distinct():
    i = norm(profiles.LUCY.identity)
    for must in (
        "Your name is Lucy",
        "never need to be told",
        "female AI football research assistant",
        "co-presenter",
        "challenge the owner's opinions",
        "banter",
        "Introduce yourself as Lucy naturally when it fits",
        "You are Lucy and only Lucy",
        "never speak as one",
        "private assistant",
    ):
        assert must in i, must
    full = profiles.instructions(profiles.LUCY, profiles.OwnerProfile("Desi"))
    assert full.index("Identity (Lucy)") < full.index("Character (Lucy)")
    assert "You are talking with Desi (spelled D-E-S-I)" in full


def test_identity_and_owner_preferences_not_in_shared_layer():
    shared = profiles.SHARED_RULES.lower()
    for w in ("young lady", "young man", "lucy", "desi", "co-presenter", "nickname"):
        assert w not in shared, w
    # a second personality gets the shared rules but none of Lucy's identity or banter
    other = profiles.Personality("jenkins", "Jenkins", "Identity (Jenkins)\n", "C\n", "A\n", "G")
    text = profiles.instructions(other, profiles.OwnerProfile("Desi")).lower()
    assert "young lady" not in text and "young man" not in text and "lucy" not in text


def test_young_lady_and_reciprocal_young_man_are_guidance_not_script():
    a = norm(profiles.LUCY.address_and_banter)
    assert '"young lady"' in a and '"young man"' in a
    assert "not every time it is said" in a
    assert "never repeat these lines word for word" in a
    assert "never fall into a pattern or rotation" in a
    assert "young lady" in profiles.LUCY.address_terms


# ------------------------------------------------------------ forms of address in context
@pytest.fixture
def lucy(tmp_path, ledger):
    base = core.LucyCore().extract(FIXTURE_A)
    d = tmp_path / "fx"
    d.mkdir()
    for fid, home, away, comp in (
        (1557500, "Chelsea", "Liverpool", "Premier League"),
        (1600388, "Mamelodi Sundowns", "Polokwane City", "Premier Soccer League"),
        (1800001, "BSC Young Boys", "FC Basel", "Super League"),
        (1800002, "Lady Bay Rovers", "Dear Valley FC", "Test League"),
    ):
        e = copy.deepcopy(base)
        e.pop("synthetic", None)
        e["fixture"].update(id=fid, home=home, away=away, competition=comp)
        (d / f"{fid}.json").write_text(json.dumps(e))
    return core.LucyCore(fixtures_dir=d, ledger=ledger, openai_client=FakeOpenAI())


@pytest.mark.parametrize(
    "q",
    [
        "What do you think about that, young lady?",
        "Young lady, I think you've got this one completely wrong.",
        "I'm not convinced by your analysis, young lady.",
        "Lucy, what do you reckon?",
    ],
)
def test_young_lady_is_address_not_a_fixture(lucy, q):
    r = lucy.resolve_fixture(q)
    assert r["status"] != "resolved"
    assert not any(c["fixture_id"] in ("1800001", "1800002") for c in r.get("candidates", []))


@pytest.mark.parametrize(
    "q,fid",
    [
        ("Who are Young Boys playing, young lady?", "1800001"),
        ("young lady, tell me about Young Boys", "1800001"),
        ("Lady Bay Rovers, love?", "1800002"),
        ("is Dear Valley in the list, my dear?", "1800002"),
        ("What about the Sundowns game, young lady?", "1600388"),
    ],
)
def test_football_entities_survive_address_removal(lucy, q, fid):
    r = lucy.resolve_fixture(q)
    assert r["status"] == "resolved" and r["fixture_id"] == fid, r


def test_contextual_request_with_young_lady(lucy):
    r = lucy.resolve_fixture("Can you analyse the match please, young lady?", "1557500")
    assert r["match"] == "context" and r["fixture_id"] == "1557500"


def test_meaningful_words_kept(lucy):
    s = lucy._strip_address("my dear, what does my model say about the young lady's team")
    assert s.startswith("what does my model say")  # 'my' kept unless it precedes a term


# ------------------------------------------------------------ per-run metrics
def test_run_label_separates_runs(tmp_path, monkeypatch):
    p = tmp_path / "m.jsonl"
    old = metrics_log.MetricsLog("s2", p)
    old.write("turn", e2e_latency=3.0, label="warm")
    monkeypatch.setenv("LUCY_RUN_LABEL", "Run3")
    ml = importlib.reload(metrics_log)
    try:
        ml.MetricsLog("s3", p).write("turn", e2e_latency=1.5, label="warm")
        ml.record_audio_condition("headset", p)
        with pytest.raises(ValueError):
            ml.record_audio_condition("assumed-headphones", p)
        s3 = ml.summarise(p, run="run3")
        allrows = ml.summarise(p)
    finally:
        monkeypatch.delenv("LUCY_RUN_LABEL")
        importlib.reload(metrics_log)
    assert s3["time_to_first_speech_warm_s"]["n"] == 1
    assert s3["time_to_first_speech_warm_s"]["median"] == 1.5
    assert s3["audio_condition_recorded"] == ["headset"] and s3["run_filter"] == "run3"
    assert allrows["time_to_first_speech_warm_s"]["n"] == 2
