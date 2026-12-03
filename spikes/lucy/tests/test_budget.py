import pytest

from lucy_spike import budget


def test_reserve_refuses_past_stop(ledger):
    r = ledger.reserve(budget.research_reservation(), "research")
    assert ledger.outstanding == pytest.approx(r.usd)
    with pytest.raises(budget.BudgetExceeded, match="local stop"):
        ledger.reserve({"openai_output": 10_000_000}, "huge")


def test_settle_persists_counts_only(tmp_path):
    p = tmp_path / "u.json"
    led = budget.Ledger(p, stop_at=10)
    led.settle(None, {"cartesia_char": 1000, "deepgram_second": 600})
    again = budget.Ledger(p, stop_at=10)
    s = again.summary()
    assert s["cartesia_credits_used_locally"] == 1000 and s["deepgram_minutes"] == 10
    assert set(again.data) == {
        "committed_usd",
        "by_provider",
        "by_label",
        "quantities",
        "events",
        "created",
    }
    assert again.data["by_label"] == {"other": {"usd": again.committed, "n": 1}}


def test_stop_is_below_cap_and_safety_factor():
    assert budget.STOP_AT_USD < budget.SPIKE_CAP_USD and budget.SAFETY_FACTOR > 1
    worst = budget.cost(budget.research_reservation())
    assert worst < 1.0  # pessimistic reservation per investigation


def test_check_open(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=0.001)
    led.settle(None, {"openai_output": 1000})
    with pytest.raises(budget.BudgetExceeded):
        led.check_open()


def test_stop_cannot_be_raised_above_10(monkeypatch):
    import importlib

    monkeypatch.setenv("LUCY_SPIKE_STOP_USD", "14")
    assert importlib.reload(budget).STOP_AT_USD == 10.0
    monkeypatch.setenv("LUCY_SPIKE_STOP_USD", "6")
    assert importlib.reload(budget).STOP_AT_USD == 6.0
    monkeypatch.delenv("LUCY_SPIKE_STOP_USD")
    importlib.reload(budget)


def test_cumulative_across_processes_and_restarts(tmp_path):
    p = tmp_path / "u.json"
    a, b = budget.Ledger(p, stop_at=10), budget.Ledger(p, stop_at=10)  # e.g. worker + script
    a.settle(None, {"openai_output": 100_000})  # $1.25 with safety factor
    b.settle(None, {"openai_output": 100_000})  # b had a stale view; must not overwrite a
    assert budget.Ledger(p, stop_at=10).committed == pytest.approx(2.5)
    c = budget.Ledger(p, stop_at=3.0)
    with pytest.raises(budget.BudgetExceeded):
        c.reserve({"openai_output": 50_000}, "x")  # 2.5 + 0.625 > 3.0


def test_voice_requires_recorded_cartesia_balance(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "CARTESIA_CREDIT_MARGIN", 1.0)  # exact arithmetic here
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    assert led.cartesia_remaining() is None and not led.voice_allowed()
    with pytest.raises(budget.BudgetExceeded, match="not recorded"):
        led.require_voice()
    led.settle(None, {"cartesia_char": 500})  # used before the balance was recorded
    led.set_cartesia_remaining(5000)
    assert led.cartesia_remaining() == 5000
    led.settle(None, {"cartesia_char": 2900})
    assert led.cartesia_remaining() == 2100 and led.voice_allowed()
    assert not led.voice_allowed(chars=200)  # would cross the 2,000 reserve
    with pytest.raises(budget.BudgetExceeded, match="reserve"):
        led.require_voice(200)
    assert budget.Ledger(tmp_path / "u.json").cartesia_remaining() == 2100  # persisted


def test_budget_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(budget, "DEFAULT_LEDGER", tmp_path / "u.json")
    monkeypatch.setattr(budget.Ledger.__init__, "__defaults__", (tmp_path / "u.json", 10.0))
    assert budget.main(["set-cartesia-remaining", "18,450"]) == 0
    assert '"cartesia_remaining_estimate": 18450' in capsys.readouterr().out
    assert budget.main(["bogus"]) == 2
