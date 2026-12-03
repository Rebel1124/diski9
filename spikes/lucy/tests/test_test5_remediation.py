"""Test 5 remediation (offline): Cartesia counting, LiveKit units, budget reporting,
research reuse and contextual fixture references."""

import asyncio
import copy
import json

import pytest
from conftest import SPIKE, FakeOpenAI

from lucy_spike import agent, budget, core, metrics_log, persona


# ---------------------------------------------------------------- Cartesia counting
def test_tts_node_charges_text_sent_even_when_interrupted(tmp_path, monkeypatch):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    a = agent.LucyAgent(core.LucyCore(), panel=None, metrics=log, ledger=led)

    async def fake_default_tts(ag, text, settings):
        async for _chunk in text:
            yield b"frame"  # one audio frame per chunk

    monkeypatch.setattr(agent.Agent.default, "tts_node", fake_default_tts)

    async def chunks():
        for c in ("Right, ", "Chelsea look ", "sharp tonight", " but Liverpool..."):
            yield c

    async def interrupted():
        gen = a.tts_node(chunks(), None)
        got = 0
        async for _ in gen:
            got += 1
            if got == 2:  # barge-in after two chunks
                break
        await gen.aclose()

    asyncio.run(interrupted())
    # the two chunks sent to synthesis are charged although playback was cut short
    assert led.cartesia_used() == len("Right, ") + len("Chelsea look ")
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert rows[-1]["event"] == "tts_sent" and rows[-1]["chars"] == 20


def test_tts_metrics_no_longer_charge_the_ledger():
    src = (SPIKE / "lucy_spike" / "agent.py").read_text()
    assert 'ledger.record({"cartesia_char": m.characters_count}' not in src


def test_cartesia_margin_and_history_preserve_discrepancy(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    led.set_cartesia_remaining(16_334)
    led.settle(None, {"cartesia_char": 11_410})
    assert led.cartesia_remaining() == int(16_334 - 11_410 * budget.CARTESIA_CREDIT_MARGIN)
    budget.record_vendor(led, "cartesia-remaining", 3_604)  # actual, before upgrade
    budget.record_vendor(led, "cartesia-remaining", 103_604)  # after Pro allocation
    hist = [h for h in led.data["vendor_history"] if h["key"] == "cartesia-remaining"]
    assert [h["value"] for h in hist] == [3_604, 103_604]  # discrepancy not hidden
    assert led.cartesia_remaining() == 103_604


# ---------------------------------------------------------------- LiveKit units
def test_livekit_participant_minutes_reconcile_with_dashboard(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    led.settle(None, {"livekit_minute": 59.0})  # Test 5 era: session minutes only
    budget.record_vendor(led, "livekit-participant-minutes", 117)
    row = next(r for r in budget.reconcile(led) if r["provider"] == "livekit")
    assert row["local_session_minutes"] == 59.0
    assert row["local_participant_minutes"] == 118.0  # 2 participants per room
    assert row["verdict"].startswith("ok")
    led.settle(None, {"livekit_minute": 10.0, "livekit_participant_minute": 20.0})
    row = next(r for r in budget.reconcile(led) if r["provider"] == "livekit")
    assert row["local_participant_minutes"] == 138.0


def test_guard_records_participant_minutes():
    src = (SPIKE / "lucy_spike" / "agent.py").read_text()
    assert '"livekit_participant_minute": 0.5 * participants' in src


# ---------------------------------------------------------------- budget reporting
def _run1_ledger(tmp_path):
    """Ledger shaped like the post-Test-5 position (by provider, with the 1.25 factor)."""
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    led.settle(None, {"openai_output": 97_446.4})  # $1.218080
    led.settle(None, {"deepgram_second": 3_306})  # about $0.33
    led.settle(None, {"cartesia_char": 14_464})  # $1.175200
    budget.record_commitment(led, "cartesia-pro", 5.0, "monthly", "2027-01-03")
    return led


def test_report_separates_cash_credit_estimate_and_commitments(tmp_path):
    led = _run1_ledger(tmp_path)
    budget.record_vendor(led, "openai-usd", 0.96)
    r = budget.report(led)
    assert r["actual_cash_expenditure_usd"]["subscriptions"] == 5.0
    assert r["credit_consumption_dashboard"]["openai_usd"] == 0.96
    assert r["credit_consumption_dashboard"]["livekit_agent_minutes"].startswith("not displayed")
    sb = r["spike_budget"]
    by = led.data["by_provider"]
    non_cartesia = sum(v for k, v in by.items() if k != "cartesia")
    # Cartesia credits are paid by the subscription: counted once (as the $5), not twice
    assert sb["cap_relevant_usd"] == round(5.0 + non_cartesia, 6)
    assert sb["remaining_under_cap_usd"] == round(25 - 5.0 - non_cartesia, 2)
    assert sb["all_variable_estimates_usd"] == round(led.committed, 6)
    assert sb["commitments_enforced"] is False and sb["stop_basis"] == "all_variable_estimates"


def test_cap_relevant_enforcement_counts_subscription_once(tmp_path):
    led = _run1_ledger(tmp_path)
    assert led.stop_at == 10.0  # base stop never changes
    before = led.headroom()  # all variable estimates incl. the Cartesia proxy
    budget.set_commitments_enforced(led, True)
    led.refresh()
    assert led.basis_usd() == led.cap_relevant_usd
    # Cartesia credit usage adds nothing to the cap basis; OpenAI research still does
    r = led.reserve({"cartesia_char": 5_000}, "tts")
    assert r.usd == 0
    r2 = led.reserve(budget.research_reservation(), "research")
    assert r2.usd == budget.cost(budget.research_reservation())
    led.settle(r, {})
    led.settle(r2, {})
    assert led.headroom() < before + 5  # subscription counted, Cartesia proxy not


def test_enforced_stop_refuses_past_10_on_cap_relevant_basis(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    budget.record_commitment(led, "cartesia-pro", 5.0, "monthly", "2027-01-03")
    led.settle(None, {"openai_output": 360_000})  # $4.50 -> cap-relevant $9.50
    budget.set_commitments_enforced(led, True)
    led.refresh()
    with pytest.raises(budget.BudgetExceeded):
        led.reserve(budget.research_reservation(), "research")  # 9.50 + 0.60 > 10


def test_summary_livekit_measured_and_derived_are_consistent(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10)
    led.settle(None, {"livekit_minute": 59.0})
    lk = led.summary()["livekit"]
    assert lk == {
        "session_minutes": 59.0,
        "participant_minutes_measured": 0.0,
        "participant_minutes_derived_historical": 118.0,
        "participant_minutes_total": 118.0,
    }
    row = next(r for r in budget.reconcile(led) if r["provider"] == "livekit")
    assert row["local_participant_minutes"] == lk["participant_minutes_total"]
    assert row["dashboard_agent_minutes"].startswith("not displayed")


# ---------------------------------------------------------------- research flow
BASE = json.loads((SPIKE / "fixtures" / "900001.json").read_text())


@pytest.fixture
def lucy(tmp_path, ledger):
    d = tmp_path / "fx"
    d.mkdir()
    for fid, home, away in (
        (1557500, "Chelsea", "Liverpool"),
        (1600388, "Mamelodi Sundowns", "Polokwane City"),
    ):
        e = copy.deepcopy(BASE)
        e.pop("synthetic", None)
        e["fixture"].update(id=fid, home=home, away=away, competition="Premier League")
        (d / f"{fid}.json").write_text(json.dumps(e))
    return core.LucyCore(fixtures_dir=d, ledger=ledger, openai_client=FakeOpenAI())


def test_repeat_request_reuses_sealed_findings_without_new_search(lucy):
    async def go():
        await lucy.start_research("1557500")
        await lucy.wait()
        n = len(lucy.client.requests)
        again = await lucy.start_research("1557500")
        assert again["already_researched"] and len(lucy.client.requests) == n
        fresh = await lucy.start_research("1557500", fresh=True)
        assert fresh["started"]
        await lucy.wait()
        assert len(lucy.client.requests) == n + 1

    asyncio.run(go())


@pytest.mark.parametrize(
    "q", ["can you analyse the match for me please", "Hey Lucy, analyse this game", "the match"]
)
def test_contextual_reference_uses_the_fixture_under_discussion(lucy, q):
    r = lucy.resolve_fixture(q, context_fixture_id="1557500")
    assert r["status"] == "resolved" and r["match"] == "context" and r["fixture_id"] == "1557500"


def test_contextual_reference_without_context_asks(lucy):
    r = lucy.resolve_fixture("can you analyse the match for me please")
    assert r["status"] == "ambiguous" and "fixture_id" not in r


def test_named_reference_ignores_context(lucy):
    r = lucy.resolve_fixture("analyse the Sundowns game", context_fixture_id="1557500")
    assert r["status"] == "resolved" and r["fixture_id"] == "1600388"


def test_agent_tracks_context_and_reuse_offline(lucy, tmp_path):
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    a = agent.LucyAgent(lucy, panel=None, metrics=log)

    async def panel(_):
        return None

    a.panel = panel
    a._announce_when_done = lambda op: asyncio.sleep(0)

    async def go():
        await a.find_fixture(None, "Chelsea against Liverpool")
        r = await a.find_fixture(None, "Hey Lucy, can you analyse the match for me please?")
        assert r["match"] == "context" and r["fixture_id"] == "1557500"
        await a.start_research(None, "1557500", "One moment.")
        await lucy.wait()
        again = await a.start_research(None, "1557500", "One moment.")
        assert again["already_researched"]

    asyncio.run(go())
    events = [json.loads(x)["event"] for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert "research_reused" in events


def test_persona_conversation_and_research_rules():
    p = persona.PERSONA
    for must in (
        "the match",
        "already researched",
        "fresh",
        "names the",
        "Don't repeat",
        "agree",
    ):
        assert must in p, must


def test_conversation_report_from_stored_events(tmp_path):
    log = metrics_log.MetricsLog("lucy1", tmp_path / "m.jsonl")
    log.write("llm", ttft=1.0)
    log.write("research", seconds=48.0, searches=9, cost_usd=0.31, outcome="done")
    log.write("research", seconds=40.0, searches=8, cost_usd=0.27, outcome="done")
    log.write("interruption", stop_s=0.4)
    log.write("interruption_detect", detection_delay=0.2, num_interruptions=2)
    log.write("tts", ttfb=0.2, characters_count=120, audio_duration=6.0)
    log.write("tts_sent", chars=180)
    log.write("research_reused", label="1557500")
    r = metrics_log.conversation_report([tmp_path / "m.jsonl"])[0]
    assert r["research_searches_total"] == 17 and len(r["research_runs"]) == 2
    assert r["interruptions_measured"] == 1 and r["interruptions_detected"] == 2
    assert r["tts_chars_reported_by_livekit"] == 120 and r["tts_chars_sent_counted"] == 180
    assert r["research_reused"] == 1


# ---------------------------------------------------------------- Run 2 preparation
def test_research_cap_per_session_does_not_block_reuse(lucy, monkeypatch):
    monkeypatch.setattr(core, "MAX_RESEARCH_PER_SESSION", 1)

    async def go():
        await lucy.start_research("1557500")
        await lucy.wait()
        again = await lucy.start_research("1557500")  # reuse is always allowed
        assert again["already_researched"]
        with pytest.raises(core.ToolError, match="research limit"):
            await lucy.start_research("1600388")

    asyncio.run(go())


def test_browser_metrics_carry_condition_and_cold_warm(tmp_path, monkeypatch):
    from lucy_spike import token_server

    monkeypatch.setattr(
        token_server, "_browser_log", metrics_log.MetricsLog("b", tmp_path / "m.jsonl")
    )
    token_server.record_browser_metric(
        {"event": "browser_turn", "first_audio_s": 3.9, "label": "cold", "mode": "speakers"}
    )
    for v in (2.4, 2.8):
        token_server.record_browser_metric(
            {"event": "browser_turn", "first_audio_s": v, "label": "warm", "mode": "speakers"}
        )
    token_server.record_browser_metric(
        {"event": "browser_turn", "first_audio_s": 9.9, "label": "bogus", "mode": "transcript"}
    )
    s = metrics_log.summarise(tmp_path / "m.jsonl")["browser_first_audio_by_condition"]
    assert s["speakers_warm"]["median"] == pytest.approx(2.6) and s["speakers_cold"]["n"] == 1
    assert s["unlabelled_all"]["n"] == 1  # invalid labels are dropped, not trusted


def test_browser_detector_has_echo_guard_and_labels():
    js = (SPIKE / "client" / "app.js").read_text()
    for must in (
        "echoWindow",
        "LAT.thr * 3",
        ">= 200",
        'label: LAT.turns === 1 ? "cold" : "warm"',
        "body.mode = audioCond()",
    ):
        assert must in js
    assert 'id="cond"' in (SPIKE / "client" / "index.html").read_text()


def test_endpointing_defaults_unchanged_unless_configured(monkeypatch):
    monkeypatch.setattr(agent, "MultilingualModel", lambda: "turn-detector")  # needs a job
    th = agent.turn_handling()
    assert "endpointing" not in th
    assert th["interruption"] == {"enabled": True, "mode": "vad"}  # P9-T5R3-D2
    monkeypatch.setattr(agent, "ENDPOINTING_MIN", "0.4")
    monkeypatch.setattr(agent, "ENDPOINTING_MAX", "2.0")
    assert agent.turn_handling()["endpointing"] == {"min_delay": 0.4, "max_delay": 2.0}


def test_persona_separates_fixture_lookup_from_paid_research():
    assert "NOT a request for research" in persona.PERSONA
