"""Test 2 tooling: dashboard reconciliation and the offline privacy report."""

import subprocess
import sys

import pytest
from conftest import SPIKE

from lucy_spike import budget, config


def test_reconcile_flags_underestimates(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    led.settle(None, {"openai_input": 10_000, "openai_output": 1_000})  # list 0.03 -> 0.0375
    led.settle(None, {"deepgram_second": 60})
    budget.record_vendor(led, "openai-usd", 0.03)
    budget.record_vendor(led, "deepgram-usd", 0.02)  # more than counted locally
    rows = {r["provider"]: r for r in budget.reconcile(led)}
    assert rows["openai"]["local_list_price"] == pytest.approx(0.03)
    assert rows["openai"]["verdict"].startswith("ok")
    assert rows["deepgram"]["verdict"].startswith("UNDERESTIMATE")


def test_cartesia_dashboard_balance_becomes_baseline(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "CARTESIA_CREDIT_MARGIN", 1.0)  # exact arithmetic here
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    led.set_cartesia_remaining(19_298)
    led.settle(None, {"cartesia_char": 90})
    assert led.cartesia_remaining() == 19_208
    budget.record_vendor(led, "cartesia-remaining", 19_150)  # vendor counted 58 more
    row = next(r for r in budget.reconcile(led) if r["provider"] == "cartesia")
    assert row["local_estimate_remaining"] == 19_208 and row["difference_credits"] == -58
    assert row["verdict"].startswith("UNDERESTIMATE")
    assert led.cartesia_remaining() == 19_150  # actual balance now governs voice


def test_record_vendor_validation(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    with pytest.raises(ValueError):
        budget.record_vendor(led, "api-football-usd", 1)
    with pytest.raises(ValueError):
        budget.record_vendor(led, "openai-usd", -1)


def test_budget_cli_reconcile(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(budget.Ledger.__init__, "__defaults__", (tmp_path / "u.json", 10.0))
    assert budget.main(["record-vendor", "openai-usd", "0.08"]) == 0
    assert budget.main(["reconcile"]) == 0
    assert '"provider": "openai"' in capsys.readouterr().out


def test_privacy_report_offline(tmp_path):
    env = tmp_path / "lucy.env"
    env.write_text("\n".join(f"{k}=sk-NEVER-SHOWN" for k in config.REQUIRED) + "\n")
    env.chmod(0o600)
    import os

    e = {k: v for k, v in os.environ.items() if not config.forbidden_keys([k])}
    e["LUCY_ENV_FILE"] = str(env)
    out = subprocess.run(
        [sys.executable, str(SPIKE / "scripts/privacy_report.py")],
        capture_output=True,
        text=True,
        env=e,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert "sk-NEVER-SHOWN" not in out.stdout
    for must in (
        "CONFIRMED   OpenAI conversation: store=false",
        "CONFIRMED   Deepgram worker: mip_opt_out=true",
        "CONFIRMED   LiveKit: session.start(record=False)",
        "OPEN        Cartesia default retention",
        "CONFIRMED   Credential file and API-Football guard",
    ):
        assert must in out.stdout
    assert "FAIL" not in out.stdout
