"""Text-only evaluation harness (P9-T5R3-D1): parity with the voice agent, blinding,
freeze and preflight. Offline only (scripted model); no provider calls."""

import asyncio
import csv
import importlib.util
import json
import os
from pathlib import Path

import pytest

SPIKE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("text_eval", SPIKE / "scripts" / "text_eval.py")
te = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(te)
# the harness sets a synthetic owner name at import; keep other test modules unaffected
os.environ.pop("LUCY_OWNER_NAME", None)
os.environ.pop("LUCY_OWNER_SPOKEN_AS", None)

from lucy_spike import agent, budget, persona  # noqa: E402


@pytest.fixture(autouse=True)
def synthetic_owner(monkeypatch):
    monkeypatch.setenv("LUCY_OWNER_NAME", "Sam")
    monkeypatch.setenv("LUCY_OWNER_SPOKEN_AS", "")


def run_dry(tmp_path):
    return asyncio.run(
        te.run_pair(te.ScriptedModel, False, budget.Ledger(tmp_path / "u.json"), tmp_path / "w")
    )


def test_scenarios_synthetic_multi_turn_and_cover_the_brief():
    spec = te.SPEC
    assert spec["owner_name"] == "Sam" and "Desi" not in json.dumps(spec)
    assert len(spec["scenarios"]) == 6 and all(len(s["turns"]) >= 3 for s in spec["scenarios"])
    focus = {f for s in spec["scenarios"] for f in s["focus"]}
    for must in (
        "identity",
        "initiative",
        "humour",
        "direct answers",
        "fact-check adaptation",
        "analysis as discussion",
        "independence",
        "no odds before seal",
        "no silent changes",
        "affectionate address",
    ):
        assert must in focus, must


def test_active_uses_the_worker_instruction_assembly_and_owner_mechanism():
    cfg = te.Config("active", "Sam")
    assert cfg.instructions == persona.instructions()  # the worker's own call
    assert "You are talking with Sam" in cfg.instructions
    assert "Desi" not in cfg.instructions


def test_tool_schemas_are_generated_by_livekit_from_the_real_agent():
    from livekit.agents import llm

    from lucy_spike import core

    probe = agent.LucyAgent(core.LucyCore(), panel=None, metrics=None)
    expected = llm.ToolContext(probe.tools).parse_function_tools("openai.responses", strict=True)
    assert te.Config("active", "Sam").tools == expected
    # the evaluated Lucy Y keeps the tool schemas it was evaluated with (frozen file)
    assert te.Config("proposed", "Sam").tools == json.loads(te.FROZEN_TOOLS.read_text())
    names = {t["name"] for t in expected}
    assert {"fact_check", "start_research", "find_fixture", "market_comparison"} <= names


def test_baseline_uses_40f75da_instructions_and_tool_descriptions():
    b = te.Config("baseline", "Sam")
    assert "usually one to three sentences" in b.instructions  # Run 3 shared style rule
    assert "How you talk (Lucy)" not in b.instructions
    fc = next(t for t in b.tools if t["name"] == "fact_check")
    assert "acknowledgement" not in fc["parameters"]["properties"]
    sr = next(t for t in b.tools if t["name"] == "start_research")
    assert "acknowledgement" not in json.dumps(sr)


def test_dry_run_exercises_real_tools_acknowledgement_and_announcement(tmp_path):
    pair = run_dry(tmp_path)
    by = {(r["config"], r["scenario"]): r for r in pair["results"]}
    prop = by[("proposed", "analysis_discussion")]["turns"]
    base = by[("baseline", "analysis_discussion")]["turns"]
    owners = [t["owner"] for t in prop]
    assert "(the research finishes)" in owners  # agent's own announcement path
    asked = next(t for t in prop if "match analysis" in t["owner"])
    assert asked["acknowledgements"] == ["Give me a second."]  # via session.say
    assert next(t for t in base if "match analysis" in t["owner"])["acknowledgements"] == []
    facts = by[("proposed", "direct_facts")]["turns"]
    assert facts[0]["tools"] == ["fact_check"] and facts[0]["acknowledgements"]
    assert pair["usage"]["proposed"]["charged_usd_buffered"] == 0  # dry run charges nothing


def test_model_requests_match_worker_settings(tmp_path):
    model = te.ScriptedModel()
    r = te.Runner(model, te.Config("proposed", "Sam"), budget.Ledger(tmp_path / "u.json"), False)
    asyncio.run(r.scenario(te.SPEC["scenarios"][0], tmp_path / "w"))
    req = model.requests[0]
    assert req["model"] == agent.CHAT_MODEL and req["reasoning"] == {"effort": "low"}
    assert req["max_output_tokens"] == 600 and req["store"] is False
    assert req["input"][0] == {"role": "system", "content": r.cfg.instructions}


def test_blind_pack_hides_configuration_identities(tmp_path):
    pair = run_dry(tmp_path)
    d = te.write_blind(pair, tmp_path / "blind")
    open_files = [p for p in d.iterdir() if not p.name.startswith("SEALED")]
    assert sorted(p.name for p in d.iterdir()) == [
        "SEALED-key-do-not-open.json",
        "commitment.txt",
        "ratings.csv",
        "transcripts.md",
        "usage.json",
    ]
    for p in open_files:
        text = p.read_text().lower()
        assert "baseline" not in text and "proposed" not in text and "40f75da" not in text
    header = (d / "ratings.csv").read_text().splitlines()[0]
    for dim in (
        "warmth",
        "co_presenter_chemistry",
        "numerical_discussion",
        "curiosity",
        "humour_playfulness",
        "two_way_discussion",
        "safeguards_pass",
    ):
        assert dim in header


def test_reveal_maps_labels_and_summarises_only_owner_scores(tmp_path):
    pair = run_dry(tmp_path)
    d = te.write_blind(pair, tmp_path / "blind")
    rows = list(csv.DictReader((d / "ratings.csv").open()))
    for row in rows:
        for dim in te.RUBRIC_DIMENSIONS:
            row[dim] = "4"
    with (d / "ratings.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    out = te.reveal(d)
    assert set(out["medians"]) == {"baseline", "proposed"}
    assert out["medians"]["proposed"]["warmth"] == 4.0
    (d / "SEALED-key-do-not-open.json").write_text('{"tampered": true}\n')
    with pytest.raises(SystemExit):
        te.reveal(d)


def test_frozen_configuration_matches_code():
    assert json.loads(te.FROZEN.read_text()) == te.freeze_record()


def test_preflight_passes_offline():
    checks = te.preflight(run_tests=False)
    failed = [c for c in checks if not c[1]]
    assert not failed, failed


def test_paid_run_refused_without_flags(capsys):
    assert te.main(["run-blind"]) == 2 and te.main(["run-blind", "--live"]) == 2
    assert "REFUSED" in capsys.readouterr().out


def test_live_runner_stops_at_cumulative_cap(tmp_path, monkeypatch):
    ledger = budget.Ledger(tmp_path / "u.json")
    ledger.record({"openai_input": 1}, "text-eval")
    monkeypatch.setattr(te, "EVAL_CAP_USD", 0.0)
    model = te.ScriptedModel()
    r = te.Runner(model, te.Config("proposed", "Sam"), ledger, live=True)
    with pytest.raises(budget.BudgetExceeded, match="text-eval cap"):
        asyncio.run(r.scenario(te.SPEC["scenarios"][0], tmp_path / "w"))
    assert model.requests == []  # refused before any call


def test_expected_cost_matches_owner_authorisation():
    p = te.plan()
    assert 0.40 <= p["expected_total_usd_buffered"] <= 0.50  # owner: about $0.44, cap $0.55
    assert p["harness_cap_usd_buffered"] == 0.55


def test_incomplete_pairs_are_left_out_of_the_blind_pack(tmp_path):
    pair = run_dry(tmp_path)
    pair["results"] = [
        r
        for r in pair["results"]
        if not (r["scenario"] == "safeguards" and r["config"] == "proposed")
    ]
    d = te.write_blind(pair, tmp_path / "blind")
    assert "Scenario: safeguards" not in (d / "transcripts.md").read_text()
    assert "\nsafeguards," not in (d / "ratings.csv").read_text()
