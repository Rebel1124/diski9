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
    assert s["cartesia_free_credits_used"] == 1000 and s["deepgram_minutes"] == 10
    assert set(again.data) == {"committed_usd", "by_provider", "quantities", "events", "created"}


def test_stop_is_below_cap_and_safety_factor():
    assert budget.STOP_AT_USD < budget.SPIKE_CAP_USD and budget.SAFETY_FACTOR > 1
    worst = budget.cost(budget.research_reservation())
    assert worst < 1.0  # pessimistic reservation per investigation


def test_check_open(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=0.001)
    led.settle(None, {"openai_output": 1000})
    with pytest.raises(budget.BudgetExceeded):
        led.check_open()


def test_voice_pauses_before_cartesia_free_allowance(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    assert budget.LIMITS["cartesia_voice_stop"] < budget.LIMITS["cartesia_chars_monthly_free"]
    led.settle(None, {"cartesia_char": budget.LIMITS["cartesia_voice_stop"] - 1})
    assert led.voice_allowed()
    led.settle(None, {"cartesia_char": 1})
    assert not led.voice_allowed()
