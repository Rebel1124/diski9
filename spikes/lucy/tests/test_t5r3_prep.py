"""Run 3 preparation (owner review of the Run 2 remediation): Section B double-counting
principle, budget display and report, failed-research accounting, lookup budget."""

import asyncio
import json
from pathlib import Path

import pytest
from conftest import FIXTURE_A, FakeOpenAI

from lucy_spike import budget, core, framework, lookup, profiles, research

SPIKE = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------ Section B principle
def test_research_input_carries_baseline_information_cutoff():
    e = core.LucyCore().extract(FIXTURE_A)
    bi = research.projection_for_research(e)["baseline_information"]
    assert bi["source"] == "model"
    assert bi["information_cutoff"] == e["freshness"]["latest_result_kickoff"]
    req = research.build_request(e)
    assert '"information_cutoff"' in req["input"]


def norm(t: str) -> str:
    return " ".join(t.split())


def test_research_rules_prevent_double_counting_without_blanket_ban():
    r = norm(research.INDEPENDENCE_RULES)
    for must in (
        "No double counting, not a blanket ban",
        "information_cutoff",
        "never count again information already reflected in the baseline",
        "The cutoff is evidence of what is incremental, not proof",
        "AFTER the cutoff",
        "does not automatically warrant",
        "incremental",
        "material",
        "within the normal limits",
    ):
        assert must in r, must


def test_conversation_rules_match_principle_and_baseline_types():
    s = norm(profiles.SHARED_RULES)
    assert "they are not grounds for an adjustment" not in s  # the old blanket wording
    for must in (
        "No double counting, not a blanket ban",
        "information cutoff",
        "market-implied baseline reflects public information up to its capture time",
        "does not automatically warrant",
        "normal limits and increments",
        "never changes research, probabilities or",
        "information already reflected in the selected baseline is never counted again",
        "The cutoff is evidence about what is incremental, not proof",
    ):
        assert must in s, must


def test_approved_section_b_limits_unchanged():
    assert framework.CONTEXT_MAX == 1.0 and framework.CATEGORY_MAX == 2.0
    assert "partly reflected" in framework.CONTEXT_ADJUST_NOTE  # approved lab.py text


# ------------------------------------------------------------ budget display/report
def enforced_ledger(tmp_path):
    led = budget.Ledger(tmp_path / "u.json", stop_at=10.0)
    budget.record_commitment(led, "cartesia-pro", 5.0, "monthly", "2027-01-03")
    budget.set_commitments_enforced(led, True)
    led.record({"openai_input": 100_000, "cartesia_char": 10_000}, "chat")
    return led


def test_report_shows_enforced_headroom_only_as_enforced(tmp_path):
    led = enforced_ledger(tmp_path)
    sb = budget.report(led)["spike_budget"]
    assert "headroom_to_local_stop_current_usd" not in sb
    assert "headroom_to_local_stop_if_enforced_usd" not in sb
    assert sb["stop_basis"] == "cap_relevant"
    assert sb["stop_basis_usd"] == pytest.approx(led.cap_relevant_usd)
    assert sb["headroom_to_local_stop_usd"] == round(10.0 - led.cap_relevant_usd, 2)
    cmp_ = sb["not_enforced_comparison"]
    assert cmp_["basis"] == "all_variable_estimates" and "NOT stop" in cmp_["note"]


def test_footer_summary_uses_enforced_basis(tmp_path):
    led = enforced_ledger(tmp_path)
    s = led.summary()
    assert s["stop_basis"] == "cap_relevant"
    assert s["stop_basis_usd"] == pytest.approx(led.cap_relevant_usd)
    assert s["headroom_usd"] == round(10.0 - led.cap_relevant_usd, 2)
    assert s["committed_usd_estimate"] != s["stop_basis_usd"]
    js = (SPIKE / "client" / "app.js").read_text()
    assert "Counted against stop" in js and "u.stop_basis_usd" in js and "u.headroom_usd" in js


# ------------------------------------------------------------ failed-research accounting
def test_timed_out_research_charges_full_reservation_including_searches(ledger):
    """Run 2: the failed run was charged 150k input, 6k output and 12 searches (about
    $0.48 before the factor), which explains the OpenAI over-estimate (finding 22)."""
    with pytest.raises(research.ResearchFailed):
        asyncio.run(
            research.run(
                FakeOpenAI(delay=0.2), core.LucyCore().extract(FIXTURE_A), ledger, timeout_s=0.3
            )
        )
    q = ledger.data["quantities"]
    assert q["openai_web_search_call"] == 12 and q["openai_input"] == 150_000
    assert ledger.committed == pytest.approx(0.48 * budget.SAFETY_FACTOR)


# ------------------------------------------------------------ lookup budget interaction
def test_lookup_costs_include_factor_and_respect_ledger_stop(tmp_path):
    tiny = budget.Ledger(tmp_path / "u.json", stop_at=0.10)  # below one lookup's reservation
    worst = budget.cost(lookup.reservation())
    assert worst == pytest.approx(0.125 * budget.SAFETY_FACTOR)
    calls = []

    class Client:
        class responses:  # noqa: N801
            @staticmethod
            async def create(**req):
                calls.append(req)

    s = lookup.LookupSession(Client(), tiny)
    with pytest.raises(research.ResearchFailed) as e:
        asyncio.run(s.ask("Who leads the PSL?"))
    assert e.value.reason == "budget" and calls == [] and tiny.committed == 0


def test_run3_lookup_limits_bound_session_spend(ledger, monkeypatch):
    monkeypatch.setattr(lookup, "LOOKUP_SESSION_USD", 0.60)
    monkeypatch.setattr(lookup, "MAX_LOOKUPS_PER_SESSION", 6)
    s = lookup.LookupSession(None, ledger)
    s.client = object()
    s.reserved_usd = 0.60 - budget.cost(lookup.reservation()) + 0.001
    with pytest.raises(lookup.LookupRefused, match="spending cap"):
        asyncio.run(s.ask("Is anyone suspended?"))
    assert json.dumps(s.status())


def test_unavailable_fixtures_recorded_separately_from_ambiguous(tmp_path):
    from lucy_spike import metrics_log

    path = tmp_path / "m.jsonl"
    for i in range(10):
        metrics_log.record_understanding("clear", "resolved", f"c{i}", path)
    metrics_log.record_understanding("ambiguous", "clarified", "Manchester game", path)
    metrics_log.record_understanding("ambiguous", "clarified", "English game", path)
    metrics_log.record_understanding("unavailable", "identified", "Barcelona", path)
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    u = metrics_log.understanding_summary(rows)
    assert u["ambiguous"] == 2 and u["unavailable"] == 1 and u["unavailable_identified"] == 1
    assert u["pass"] is True
    with pytest.raises(ValueError):
        metrics_log.record_understanding("unavailable", "clarified", "x", path)
