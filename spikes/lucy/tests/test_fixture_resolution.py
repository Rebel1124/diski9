"""P9-CLAR-1 fixture lookup (Test 5 preparation). Offline, read-only."""

import asyncio
import copy
import json

import pytest
from conftest import SPIKE, FakeOpenAI

from lucy_spike import core, persona

BASE = json.loads((SPIKE / "fixtures" / "900001.json").read_text())
FIXTURES = [
    (1557500, "Chelsea", "Liverpool", "Premier League"),
    (1550218, "Bologna", "AS Roma", "Serie A"),
    (1600385, "Marumo Gallants", "Chippa United", "Premier Soccer League"),
    (1600386, "Mamelodi Sundowns", "Kaizer Chiefs", "Premier Soccer League"),
    (1557510, "Arsenal", "Chelsea", "Premier League"),
]


@pytest.fixture
def lucy(tmp_path, ledger):
    d = tmp_path / "fixtures"
    d.mkdir()
    for fid, home, away, comp in FIXTURES:
        e = copy.deepcopy(BASE)
        e.pop("synthetic", None)
        e["fixture"].update(id=fid, home=home, away=away, competition=comp)
        (d / f"{fid}.json").write_text(json.dumps(e))
    return core.LucyCore(fixtures_dir=d, ledger=ledger, openai_client=FakeOpenAI())


@pytest.mark.parametrize(
    "query,fid",
    [
        ("Chelsea against Liverpool", "1557500"),
        ("have a proper look at Liverpool", "1557500"),  # unique team
        ("Bologna and Roma on Friday", "1550218"),
        ("Mamelodi Sundowns host Kaizer Chiefs", "1600386"),
        ("Sundowns", "1600386"),  # distinctive word
        ("1550218", "1550218"),  # id
    ],
)
def test_clear_references_resolve_exactly(lucy, query, fid):
    r = lucy.resolve_fixture(query)
    assert r["status"] == "resolved" and r["fixture_id"] == fid and r["match"] == "exact"


@pytest.mark.parametrize(
    "query,fid",
    [
        ("Mamelody Sundown versus Kaiser Chiefs", "1600386"),  # misheard names
        ("Marumo Gallons and Chipper United", "1600385"),
        ("Bologna against A S Romer", "1550218"),
    ],
)
def test_misheard_names_resolve_but_are_flagged_fuzzy_or_exact(lucy, query, fid):
    r = lucy.resolve_fixture(query)
    assert r["status"] == "resolved" and r["fixture_id"] == fid
    assert r["match"] in ("fuzzy", "exact")


def test_fuzzy_match_is_flagged_for_confirmation(lucy):
    r = lucy.resolve_fixture("Marumo Gallons against Chipper Unted")
    assert r["status"] == "resolved" and r["match"] == "fuzzy"


@pytest.mark.parametrize("query", ["the Chelsea game", "the Premier League match", "the PSL game"])
def test_ambiguous_references_return_candidates_not_a_choice(lucy, query):
    r = lucy.resolve_fixture(query)
    assert r["status"] == "ambiguous" and len(r["candidates"]) >= 2
    assert "fixture_id" not in r


@pytest.mark.parametrize(
    "query", ["Manchester United against Tottenham", "the big game this weekend", "Barcelona"]
)
def test_unavailable_references_are_not_found(lucy, query):
    r = lucy.resolve_fixture(query)
    assert r["status"] == "not_found" and r["available"]


def test_generic_words_do_not_resolve(lucy):
    # 'United' alone must not select Chippa United
    assert lucy.resolve_fixture("United")["status"] == "not_found"


def test_research_cannot_start_on_an_unresolved_name(lucy):
    with pytest.raises(core.ToolError, match="not in the spike"):
        asyncio.run(lucy.start_research("the Chelsea game"))
    assert lucy.client.requests == []  # no provider call


def test_resolution_is_read_only_and_makes_no_calls(lucy):
    lucy.resolve_fixture("Chelsea against Liverpool")
    assert lucy.client.requests == [] and lucy.ledger.committed == 0


def test_persona_requires_lookup_and_clarification():
    p = persona.PERSONA
    for must in (
        "find_fixture",
        "ambiguous",
        "never pick one yourself",
        "not_found",
        "Never guess a fixture",
        "fuzzy",
        "voice or text",
    ):
        assert must in p


def test_understanding_summary_and_recorder(tmp_path):
    from lucy_spike import metrics_log

    p = tmp_path / "m.jsonl"
    for i in range(10):
        metrics_log.record_understanding("clear", "resolved" if i else "wrong", f"ref{i}", p)
    metrics_log.record_understanding("ambiguous", "clarified", "the Chelsea game", p)
    metrics_log.record_understanding("ambiguous", "clarified", "Barcelona", p)
    u = metrics_log.summarise(p)["understanding"]
    assert u["clear"] == 10 and u["clear_rate"] == 0.9 and u["wrong"] == 1
    assert u["pass"] is False  # any Wrong fails
    with pytest.raises(ValueError):
        metrics_log.record_understanding("clear", "clarified", "x", p)


def test_understanding_pass_and_unresolved_research_fails(tmp_path):
    from lucy_spike import metrics_log

    p = tmp_path / "m.jsonl"
    for i in range(10):
        metrics_log.record_understanding("clear", "resolved", f"ref{i}", p)
    for ref in ("the Chelsea game", "Barcelona"):
        metrics_log.record_understanding("ambiguous", "clarified", ref, p)
    assert metrics_log.summarise(p)["understanding"]["pass"] is True
    metrics_log.MetricsLog("s", p).write("research_unresolved", label="1557500")
    assert metrics_log.summarise(p)["understanding"]["pass"] is False


def test_agent_flags_research_started_without_resolution(lucy, tmp_path):
    from lucy_spike import agent, metrics_log

    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    a = agent.LucyAgent(lucy, panel=None, metrics=log)

    async def panel(_):
        return None

    a.panel = panel

    async def go():
        r = await a.find_fixture(None, "Chelsea against Liverpool")
        assert r["fixture_id"] == "1557500" and "1557500" in a.resolved_ids
        a._announce_when_done = lambda op: asyncio.sleep(0)  # keep the test offline and short
        await a.start_research(None, "1557500", "One moment.")
        await lucy.wait()
        await a.start_research(None, "1550218", "One moment.")  # never resolved by find_fixture
        await lucy.wait()

    asyncio.run(go())
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    started = [r["outcome"] for r in rows if r["event"] == "research_started"]
    assert started == ["resolved", "unresolved"]
    assert sum(1 for r in rows if r["event"] == "research_unresolved") == 1


def test_time_to_first_speech_cold_and_warm_reported_separately(tmp_path):
    from lucy_spike import metrics_log

    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    log.write("turn", e2e_latency=3.4, label="cold")
    for v in (1.6, 1.9, 2.2):
        log.write("turn", e2e_latency=v, label="warm")
    s = metrics_log.summarise(tmp_path / "m.jsonl")
    assert s["time_to_first_speech_cold_s"]["median"] == 3.4
    assert s["time_to_first_speech_warm_s"]["median"] == 1.9


def test_shared_word_is_ambiguous_not_a_guess(tmp_path, ledger):
    d = tmp_path / "fx2"
    d.mkdir()
    for fid, home, away in (
        (1557503, "Manchester United", "Coventry"),
        (1557499, "Brentford", "Manchester City"),
        (1600388, "Mamelodi Sundowns", "Polokwane City"),
    ):
        e = copy.deepcopy(BASE)
        e["fixture"].update(id=fid, home=home, away=away, competition="Premier League")
        (d / f"{fid}.json").write_text(json.dumps(e))
    c = core.LucyCore(fixtures_dir=d, ledger=ledger)
    r = c.resolve_fixture("let's look at the Manchester game")
    assert r["status"] == "ambiguous"
    assert {x["fixture_id"] for x in r["candidates"]} >= {"1557503", "1557499"}
    r = c.resolve_fixture("Manchester United against Coventry")
    assert r["status"] == "resolved" and r["fixture_id"] == "1557503"
    assert c.resolve_fixture("City")["status"] == "not_found"  # generic word only


def test_shared_word_plus_distinctive_opponent_resolves(tmp_path, ledger):
    d = tmp_path / "fx3"
    d.mkdir()
    for fid, home, away in (
        (1557503, "Manchester United", "Coventry"),
        (1557499, "Brentford", "Manchester City"),
    ):
        e = copy.deepcopy(BASE)
        e["fixture"].update(id=fid, home=home, away=away, competition="Premier League")
        (d / f"{fid}.json").write_text(json.dumps(e))
    c = core.LucyCore(fixtures_dir=d, ledger=ledger)
    r = c.resolve_fixture("Manchester against Coventry")
    assert r["status"] == "resolved" and r["fixture_id"] == "1557503"
