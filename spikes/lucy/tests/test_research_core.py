import asyncio
import json

import pytest
from conftest import FIXTURE_A, FIXTURE_C, FakeOpenAI, good_assessment

from lucy_spike import budget, core, leakage, research

MARKET_WORDS = ("odds", "bookmaker", "market", "price", "implied", "consensus")


def extract(fid):
    return core.LucyCore().extract(fid)


def test_request_is_market_free_and_clean():
    req = research.build_request(extract(FIXTURE_A))
    payload = req["input"].split("\n", 1)[1]
    for w in MARKET_WORDS:
        assert w not in payload.lower(), w
    assert req["store"] is False and req["service_tier"] == "default"
    assert req["max_tool_calls"] == 12
    assert req["text"]["format"]["strict"] is True
    assert req["tools"] == [
        {
            "type": "web_search",
            "search_context_size": "medium",
            "filters": {"blocked_domains": list(leakage.BLOCKED_DOMAINS)},
        }
    ]
    assert "web_search_call.action.sources" in req["include"]
    assert "Section D" in req["instructions"]


def test_projection_drops_unknown_keys():
    e = dict(extract(FIXTURE_A))
    e["odds"] = {"home": 2.0}
    e["market_probabilities"] = {"home": 0.5}
    assert "odds" not in json.dumps(research.projection_for_research(e))


def test_strict_schema_shape():
    def walk(s):
        if s.get("type") == "object":
            assert s["additionalProperties"] is False
            assert set(s["required"]) == set(s["properties"])
            for v in s["properties"].values():
                walk(v)
        if s.get("type") == "array":
            walk(s["items"])

    walk(research.SCHEMA)


def test_state_c_refused():
    with pytest.raises(research.ResearchError, match="State C"):
        research.build_request(extract(FIXTURE_C))


def test_run_end_to_end_with_fake(ledger):
    client = FakeOpenAI()
    msgs = []
    res = asyncio.run(research.run(client, extract(FIXTURE_A), ledger, progress=msgs.append))
    assert res.breakdown["home"]["final"] == 1.37 and res.searches == 3
    assert msgs[0] == "started" and "searching (3)" in msgs and msgs[-1] == "done"
    assert res.usage == {
        "openai_input": 35_000,
        "openai_cached_input": 5_000,
        "openai_output": 2_000,
        "openai_web_search_call": 3,
    }
    expected = budget.cost(res.usage)
    assert res.cost_usd == pytest.approx(expected) and ledger.committed == pytest.approx(expected)
    assert res.cost_usd < 0.60  # spike target per investigation at this usage
    assert not res.leakage["possible_market_exposure"]
    assert ledger.outstanding == 0


def test_invalid_proposal_refused_and_charged_measured_usage(ledger):
    bad = good_assessment()
    bad["categories"][0]["home"] = 1.5  # context limit is 1.0
    with pytest.raises(research.ResearchFailed, match="exceeds") as e:
        asyncio.run(research.run(FakeOpenAI(bad), extract(FIXTURE_A), ledger))
    assert e.value.reason == "invalid_proposal" and e.value.stage == "validating"
    # the provider reported usage for the completed response: charge that, not the maximum
    measured = {
        "openai_input": 35_000,
        "openai_cached_input": 5_000,
        "openai_output": 2_000,
        "openai_web_search_call": 3,
    }
    assert e.value.usage_reported is True
    assert ledger.committed == pytest.approx(budget.cost(measured))


def test_missing_category_refused(ledger):
    bad = good_assessment()
    bad["categories"] = bad["categories"][:4]
    with pytest.raises(research.ResearchError, match="five categories"):
        asyncio.run(research.run(FakeOpenAI(bad), extract(FIXTURE_A), ledger))


def test_blocked_domains_fallback_to_flag(ledger):
    client = FakeOpenAI(reject_blocked=True, urls=("https://www.oddschecker.com/x",))
    res = asyncio.run(research.run(client, extract(FIXTURE_A), ledger))
    assert res.blocked_domains_mode == "flag" and len(client.requests) == 2
    assert "filters" not in client.requests[1]["tools"][0]
    assert res.leakage["blocked_domains_cited"] == ["oddschecker.com"]
    assert res.leakage["possible_market_exposure"] is True


def test_timeout(ledger):
    with pytest.raises(research.ResearchFailed) as e:
        asyncio.run(research.run(FakeOpenAI(delay=0.2), extract(FIXTURE_A), ledger, timeout_s=0.3))
    assert e.value.reason == "timeout" and e.value.stage == "thinking"
    assert e.value.usage_reported is False
    assert ledger.committed == pytest.approx(budget.cost(budget.research_reservation()))


def test_budget_refuses_before_any_request(tmp_path):
    tiny = budget.Ledger(tmp_path / "u.json", stop_at=0.10)
    client = FakeOpenAI()
    with pytest.raises(research.ResearchFailed) as e:
        asyncio.run(research.run(client, extract(FIXTURE_A), tiny))
    assert e.value.reason == "budget" and e.value.stage == "reserve"
    assert client.requests == [] and tiny.committed == 0


# ---------------------------------------------------------------- core tools
def make_core(ledger, client=None):
    return core.LucyCore(ledger=ledger, openai_client=client or FakeOpenAI())


def test_core_research_seals_then_compares(ledger):
    c = make_core(ledger)

    async def go():
        r = await c.start_research(FIXTURE_A)
        assert r["started"]
        with pytest.raises(core.ToolError, match="already running"):
            await c.start_research(FIXTURE_A)
        return await c.wait()

    run_id = asyncio.run(go())
    st = c.research_status()
    assert st["state"] == "completed" and st["run_id"] == run_id
    run = c.runs.get(run_id)
    assert run.sealed and run.verify() and run.revealed_at is None
    mc = c.market_comparison(run_id, "1X2")
    assert mc["revealed_after_seal"] and c.runs.get(run_id).revealed_at
    assert mc["lucy_adjusted"] and mc["diski9_model"]
    assert "SYNTHETIC" in mc["price_source"]


def test_market_comparison_refused_before_seal(ledger):
    c = make_core(ledger)
    run = c.runs.create(FIXTURE_A, "A", "stamp", {"adjustments": {}})
    with pytest.raises(core.ToolError, match="not sealed"):
        c.market_comparison(run.id)


def test_revision_after_reveal_is_labelled_and_original_kept(ledger):
    c = make_core(ledger)

    async def go():
        await c.start_research(FIXTURE_A)
        return await c.wait()

    run_id = asyncio.run(go())
    original = c.runs.get(run_id).seal_hash
    c.market_comparison(run_id)
    r = c.revise(run_id, "squad", 0.0, 0.0, "Owner showed the striker is fit")
    assert r["label"] == "revised after market reveal" and r["preview"]["unadjusted"] is True
    assert c.runs.get(run_id).seal_hash == original and c.runs.get(run_id).verify()
    mc = c.market_comparison(run_id)
    assert mc["lucy_adjusted"] is None  # unadjusted view: no Lucy edge/EV (P9-D4-R1 spirit)
    with pytest.raises(core.ToolError, match="Section D"):
        c.revise(run_id, "manual", 0.1, 0.0, "x")
    with pytest.raises(core.ToolError, match="needs a reason"):
        c.revise(run_id, "squad", 0.1, 0.0, " ")
    with pytest.raises(core.ToolError, match="exceeds"):
        c.revise(run_id, "context", 1.5, 0.0, "too big")


def test_cancel(ledger):
    c = make_core(ledger, FakeOpenAI(delay=0.2))

    async def go():
        await c.start_research(FIXTURE_A)
        await asyncio.sleep(0.05)
        assert c.cancel_research()["cancelled"]
        with pytest.raises(asyncio.CancelledError):
            await c.wait()

    asyncio.run(go())
    assert c.research_status()["state"] == "cancelled"
    assert c.cancel_research()["cancelled"] is False


def test_state_c_and_unknown_fixture(ledger):
    c = make_core(ledger)
    assert c.research_context(FIXTURE_C)["refused"] is True
    with pytest.raises(core.ToolError, match="State C"):
        asyncio.run(c.start_research(FIXTURE_C))
    with pytest.raises(core.ToolError, match="not in the spike"):
        c.fixture_facts("123")


def test_no_client_means_no_research(ledger):
    c = core.LucyCore(ledger=ledger)
    with pytest.raises(core.ToolError, match="not available"):
        asyncio.run(c.start_research(FIXTURE_A))


def test_find_and_facts(ledger):
    c = make_core(ledger)
    assert c.find_fixture("Synthetic Athletic v Synthetic United")["fixture"]["id"] == 900001
    f = c.fixture_facts(FIXTURE_A)
    assert f["synthetic"] and f["rest_from_stored_matches"]["home"]["days_since"] == 13
    assert "latest_ingestion" in c.store_coverage()


def test_leakage_scan():
    assert leakage.scan("Arsenal are 2.10 odds to win at the bookmakers")[
        "possible_market_exposure"
    ]
    assert not leakage.scan("Saka is doubtful after a hamstring strain")["possible_market_exposure"]
    assert leakage.blocked("https://sports.bet365.com/x") and not leakage.blocked(
        "https://bbc.co.uk"
    )
