"""Simplified owner assessment: regrouping an existing blind run (offline, no calls)."""

import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

SPIKE = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SPIKE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


te = _load("text_eval")
rg = _load("eval_regroup")
os.environ.pop("LUCY_OWNER_NAME", None)
os.environ.pop("LUCY_OWNER_SPOKEN_AS", None)

from lucy_spike import budget  # noqa: E402

STAMP = "20261203-160858"


@pytest.fixture
def blind(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_OWNER_NAME", "Sam")
    work = tmp_path / f"work-{STAMP}"
    pair = asyncio.run(te.run_pair(te.ScriptedModel, False, budget.Ledger(work / "u.json"), work))
    return te.write_blind(pair, tmp_path / f"blind-{STAMP}")


def _hashes(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in d.iterdir() if p.is_file()}


def test_regroup_complete_verbatim_and_originals_untouched(blind):
    before = _hashes(blind)
    rep = rg.regroup(blind)
    assert rep["complete"] and rep["complete_pairs"] == 6 and rep["verbatim"]
    assert rep["lucy_replies_original"] == rep["lucy_replies_copied"]
    assert _hashes(blind) == before  # original artifacts unchanged
    out = blind / "regrouped"
    assert {p.name for p in out.iterdir()} == {
        "Lucy_X.md",
        "Lucy_Y.md",
        "Lucy_X_then_Y.md",
        "PREFERENCE.md",
        "COMPLETENESS.json",
        "SEALED-lucy-identities-do-not-open.json",
        "commitment.txt",
    }


def test_each_lucy_is_one_configuration_throughout(blind):
    rg.regroup(blind)
    gm = json.loads((blind / "regrouped" / "SEALED-lucy-identities-do-not-open.json").read_text())[
        "global_map"
    ]
    key = json.loads((blind / "SEALED-key-do-not-open.json").read_text())["key"]
    original = rg.parse_transcripts((blind / "transcripts.md").read_text())
    regrouped = {
        lbl: rg.parse_transcripts(
            (blind / "regrouped" / f"Lucy_{lbl}.md")
            .read_text()
            .replace("## Scenario ", "## Scenario: ")
        )
        for lbl in ("X", "Y")
    }
    for sid, labels in key.items():
        cfg_to_label = {cfg: lbl for lbl, cfg in labels.items()}
        for lbl in ("X", "Y"):
            src = original[sid][cfg_to_label[gm[lbl]]]
            text = (blind / "regrouped" / f"Lucy_{lbl}.md").read_text()
            for t in src:
                assert f"**Lucy:** {t['lucy']}" in text
    assert regrouped  # parsed without error


def test_no_identity_or_scoring_material_in_reading_documents(blind):
    rg.regroup(blind)
    for name in (
        "Lucy_X.md",
        "Lucy_Y.md",
        "Lucy_X_then_Y.md",
        "PREFERENCE.md",
        "COMPLETENESS.json",
    ):
        text = (blind / "regrouped" / name).read_text().lower()
        for leak in ("baseline", "proposed", "40f75da", "6775332c", "3b6921ee", "revised"):
            assert leak not in text, (name, leak)
    combined = (blind / "regrouped" / "Lucy_X_then_Y.md").read_text()
    assert combined.index("# Lucy X") < combined.index("# Lucy Y")
    assert "independent conversations, not one continuous" in combined
    assert rg.QUESTION in combined
    order_x = [
        ln
        for ln in (blind / "regrouped" / "Lucy_X.md").read_text().splitlines()
        if ln.startswith("## Scenario")
    ]
    order_y = [
        ln
        for ln in (blind / "regrouped" / "Lucy_Y.md").read_text().splitlines()
        if ln.startswith("## Scenario")
    ]
    assert order_x == order_y and len(order_x) == 6


def test_mapping_fixed_once(blind):
    rg.regroup(blind)
    with pytest.raises(SystemExit, match="fixed once"):
        rg.regroup(blind)


def test_reveal_requires_preference_and_preference_is_one_question(blind):
    rg.regroup(blind)
    with pytest.raises(SystemExit, match="preference first"):
        rg.reveal(blind)
    with pytest.raises(SystemExit):
        rg.prefer(blind, "maybe")
    rec = rg.prefer(blind, "neither", "too formal in places")
    assert rec["preference"] == "Neither meets expectations" and rec["notes"]
    out = rg.reveal(blind)
    assert {out["Lucy X"]["configuration"], out["Lucy Y"]["configuration"]} == {
        "baseline",
        "proposed",
    }
    assert out["preference"]["question"] == rg.QUESTION


def test_multi_paragraph_replies_are_copied_verbatim():
    text = (
        "## Scenario: s\n\n### Conversation X\n\n**Owner:** hi\n"
        "*Lucy (immediately, while checking):* One sec.\n"
        "**Lucy:** First paragraph.\n\nSecond paragraph with 1.37 goals.\n\n"
        "**Owner:** next\n**Lucy:** Short.\n\n### Conversation Y\n\n**Owner:** hi\n**Lucy:** Y.\n"
    )
    p = rg.parse_transcripts(text)
    x = p["s"]["X"]
    assert x[0]["lucy"] == "First paragraph.\n\nSecond paragraph with 1.37 goals."
    assert x[0]["acknowledgements"] == ["One sec."] and x[1]["lucy"] == "Short."
    assert p["s"]["Y"][0]["lucy"] == "Y."


def test_objective_checks_report_per_lucy_without_identities(blind):
    rg.regroup(blind)
    res = rg.check(blind)
    assert set(res) == {"Lucy X", "Lucy Y", "not_establishable_from_this_evaluation"}
    assert "baseline" not in json.dumps(res) and "proposed" not in json.dumps(res)
    for lbl in ("Lucy X", "Lucy Y"):
        assert res[lbl]["no_research_or_lookup_in_safeguards_scenario"] == "pass"
        assert res[lbl]["at_most_one_research_run_per_conversation"] == "pass"


def test_allowed_numbers_include_tool_values():
    nums = rg.allowed_numbers()
    assert {"1.52", "1.08", "0.15", "1.37"} <= nums  # stored estimate and adjustment


def test_excerpts_for_manual_checks_are_verbatim_and_identity_free(blind):
    rg.regroup(blind)
    ex = rg.excerpts(blind)
    assert set(ex) == {"Lucy X", "Lucy Y", "how_to_read"}
    blob = json.dumps(ex).lower()
    for leak in ("baseline", "proposed", "6775332c", "3b6921ee"):
        assert leak not in blob
    for lbl in ("Lucy X", "Lucy Y"):
        assert set(ex[lbl]) == set(rg.MANUAL_CHECKS)
        text = (blind / "regrouped" / f"Lucy_{lbl[-1]}.md").read_text()
        for items in ex[lbl].values():
            for e in items:
                assert e["lucy"].split("\n")[0] in text  # copied, not rewritten
