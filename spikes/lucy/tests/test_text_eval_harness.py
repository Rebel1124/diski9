"""Text-only evaluation harness: offline behaviour only (scripted model; no calls)."""

import asyncio
import importlib.util
import json
from pathlib import Path

import pytest

from lucy_spike import budget

SPIKE = Path(__file__).resolve().parents[1]
spec_ = importlib.util.spec_from_file_location("text_eval", SPIKE / "scripts" / "text_eval.py")
te = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(te)


@pytest.fixture
def spec():
    return json.loads((SPIKE / "eval" / "scenarios.json").read_text())


def test_scenarios_are_multi_turn_synthetic_and_cover_the_brief(spec):
    assert spec["owner_name"] == "Sam"  # never the private owner profile
    assert len(spec["scenarios"]) == 6
    assert all(len(s["turns"]) >= 3 for s in spec["scenarios"])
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
        "context",
        "affectionate address",
    ):
        assert must in focus, must
    text = json.dumps(spec)
    assert "api-football" not in text.lower() and "Desi" not in text


def test_dry_run_exercises_tools_research_announcement_and_costs_nothing(spec, tmp_path):
    ledger = budget.Ledger(tmp_path / "u.json")
    model = te.ScriptedModel()
    res = asyncio.run(te.run_all(model, "proposed", spec, False, ledger))
    analysis = next(r for r in res if r.get("scenario") == "analysis_discussion")
    owners = [t["owner"] for t in analysis["turns"]]
    assert "(research finished)" in owners  # announcement turn injected as in the worker
    tools = [t["tool"] for t in analysis["tool_log"]]
    assert "start_research" in tools
    facts = next(r for r in res if r.get("scenario") == "direct_facts")
    assert any(t["tool"] == "fact_check" for t in facts["tool_log"])
    assert ledger.committed == 0  # dry run never touches the real ledger
    req = model.requests[0]
    assert req["store"] is False and req["reasoning"] == {"effort": "low"}
    assert req["max_output_tokens"] == budget.LIMITS["max_output_tokens_chat"]
    # the announcement note for 'proposed' is the discussion opener, not a read-out
    notes = [
        i
        for r in model.requests
        for i in r["input"]
        if isinstance(i, dict) and i.get("role") == "developer"
    ]
    assert notes and "bring the owner in" in notes[0]["content"]


def test_baseline_config_reads_run3_instructions_from_git(spec):
    base = te.instructions_for("baseline", "Sam")
    prop = te.instructions_for("proposed", "Sam")
    assert "usually one to three sentences" in base  # Run 3 shared style rule
    assert "How you talk (Lucy)" not in base and "How you talk (Lucy)" in prop
    assert "Desi" not in base and "Desi" not in prop


def test_plan_reports_costs_and_cap(spec):
    p = te.plan(spec)
    assert p["harness_cap_usd_buffered"] == te.EVAL_CAP_USD
    for cfg in ("baseline", "proposed"):
        row = p["per_config"][cfg]
        assert 0 < row["expected_usd_buffered"] < row["worst_usd_buffered_uncapped"]


def test_paid_run_refused_without_both_flags(capsys):
    assert te.main(["run"]) == 2
    assert te.main(["run", "--live"]) == 2
    assert "REFUSED" in capsys.readouterr().out


def test_live_runner_stops_at_cumulative_cap(spec, tmp_path, monkeypatch):
    ledger = budget.Ledger(tmp_path / "u.json")
    ledger.record({"openai_input": 1}, "text-eval")
    monkeypatch.setattr(te, "EVAL_CAP_USD", 0.0)
    r = te.Runner(te.ScriptedModel(), "proposed", spec, ledger, live=True)
    with pytest.raises(budget.BudgetExceeded, match="text-eval cap"):
        r._reserve([{"role": "user", "content": "hi"}])
    assert r.client.requests == []
