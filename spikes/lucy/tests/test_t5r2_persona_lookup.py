"""Test 5 run 2 review: personality profile, owner profile, forms of address and the
targeted fact-check (offline; scripted OpenAI client, no network, no cost)."""

import asyncio
import copy
import json
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import FIXTURE_A, FakeOpenAI

from lucy_spike import agent, budget, core, leakage, lookup, persona, profiles, research

SPIKE = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------ profile architecture
def test_shared_rules_are_identical_for_any_personality():
    jenkins = profiles.Personality(
        key="jenkins",
        name="Jenkins",
        identity="Identity (Jenkins)\n- Your name is Jenkins.\n",
        character="Character (Jenkins)\n- Measured, dry, formal.\n",
        address_and_banter="Address (Jenkins)\n- Formal; no nicknames.\n",
        greeting="Greet formally.",
    )
    owner = profiles.OwnerProfile()
    lucy_text = profiles.instructions(profiles.LUCY, owner)
    jenkins_text = profiles.instructions(jenkins, owner)
    assert profiles.SHARED_RULES in lucy_text and profiles.SHARED_RULES in jenkins_text
    assert "sweetheart" in lucy_text and "sweetheart" not in jenkins_text
    assert "Jenkins" in jenkins_text and "Lucy" not in jenkins_text.split("Character")[1]


def test_shared_rules_hold_no_personality_or_owner_details():
    s = profiles.SHARED_RULES.lower()
    for word in ("lucy", "jenkins", "sweetheart", "darling", "nickname", "handsome", "desi"):
        assert word not in s, word


def test_no_owner_name_hardcoded_in_spike_code():
    """The owner's name lives only in the git-ignored local profile, never in code."""
    for p in (SPIKE / "lucy_spike").glob("*.py"):
        assert not re.search(r"\bDesi\b", p.read_text()), p.name


def test_lucy_personality_covers_owner_requirements():
    t = profiles.LUCY.character + profiles.LUCY.address_and_banter
    for must in (
        "independent",
        "warm",
        "cheeky",
        "banter",
        "disagree",
        "uncertainty",
        "correct yourself",
        "lecturer",
        "customer",
        "love",
        "sweetheart",
        "my dear",
        "darling",
        "no name or wake word",
        "never team names",
        "Don't comment on the term",
        "plenty of replies need none",
        "professor",
        "Mr Expert",
        "football genius",
        "boss",
        "no quota, count or rotation",
        "never",
        "rotation",
        "sarcasm",
        "comeback",
        "Read the room",
        "romantic roleplay",
        "Entertainment never outranks accuracy",
    ):
        assert must in t, must


def test_persona_compat_layer_has_no_owner():
    assert "You are talking with" not in persona.PERSONA
    assert "has not been configured" in persona.PERSONA


# ------------------------------------------------------------ owner profile
def test_owner_block_with_name(tmp_path):
    o = profiles.OwnerProfile(display_name="Desi")
    b = o.block()
    assert "You are talking with Desi (spelled D-E-S-I)" in b
    assert "never ask them to introduce themselves" in b and "naturally" in b
    assert "not in consecutive replies as a habit" in b and "Not in every reply" in b
    full = profiles.instructions(profiles.LUCY, o)
    assert full.count("Desi") >= 2


def test_owner_profile_file_and_env(tmp_path, monkeypatch):
    p = tmp_path / "owner_profile.json"
    monkeypatch.delenv("LUCY_OWNER_NAME", raising=False)
    assert profiles.load_owner(p).display_name == ""
    profiles.save_owner(profiles.OwnerProfile("Desi", "Dezzy"), p)
    o = profiles.load_owner(p)
    assert (o.display_name, o.spoken_as, o.keyterm) == ("Desi", "Dezzy", True)
    monkeypatch.setenv("LUCY_OWNER_NAME", "Someone <script>")
    assert profiles.load_owner(p).display_name == "Someone script"


def test_set_owner_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(profiles, "OWNER_PROFILE", tmp_path / "o.json")
    monkeypatch.delenv("LUCY_OWNER_NAME", raising=False)
    assert profiles.main(["set-owner", "Desi"]) == 0
    assert json.loads((tmp_path / "o.json").read_text())["display_name"] == "Desi"
    assert profiles.main(["show"]) == 0 and '"Desi"' in capsys.readouterr().out


def test_owner_profile_location_is_git_ignored():
    assert profiles.OWNER_PROFILE.parent.name == "local"
    assert "local/" in (SPIKE / ".gitignore").read_text()


def test_owner_name_added_to_speech_keyterms():
    o = profiles.OwnerProfile("Desi")
    kt = agent.stt_keyterms(True, o)
    assert "Desi" in kt and "Sundowns" in kt or "Mamelodi Sundowns" in kt
    assert agent.stt_keyterms(False, o) == []
    assert "Desi" not in agent.stt_keyterms(True, replace(o, keyterm=False))


def test_pronunciation_affects_audio_text_only():
    o = profiles.OwnerProfile("Desi", spoken_as="Dezzy")
    assert agent.pronounce(o, "Nice try, Desi.") == "Nice try, Dezzy."
    assert agent.pronounce(o, "Desirable") == "Desirable"
    assert agent.pronounce(profiles.OwnerProfile("Desi"), "Desi") == "Desi"


# ------------------------------------------------------------ forms of address
@pytest.fixture
def lucy(tmp_path, ledger):
    base = core.LucyCore().extract(FIXTURE_A)
    d = tmp_path / "fx"
    d.mkdir()
    for fid, home, away in (
        (1557500, "Chelsea", "Liverpool"),
        (1600388, "Mamelodi Sundowns", "Polokwane City"),
        (1700001, "Darlington", "Hartlepool United"),
        (1700002, "Lovech", "Levski Sofia"),
    ):
        e = copy.deepcopy(base)
        e.pop("synthetic", None)
        e["fixture"].update(id=fid, home=home, away=away, competition="Test League")
        (d / f"{fid}.json").write_text(json.dumps(e))
    return core.LucyCore(fixtures_dir=d, ledger=ledger, openai_client=FakeOpenAI())


@pytest.mark.parametrize(
    "q",
    [
        "Can you please give me the match analysis, my dear?",
        "Analyse the match for me, love",
        "Have a look at this game, sweetheart",
        "Give me your analysis of the match, darling",
    ],
)
def test_affectionate_contextual_requests_resolve_to_fixture_under_discussion(lucy, q):
    r = lucy.resolve_fixture(q, context_fixture_id="1557500")
    assert r["status"] == "resolved" and r["match"] == "context" and r["fixture_id"] == "1557500"


@pytest.mark.parametrize(
    "q",
    [
        "What do you think, darling?",
        "That's a good point, love.",
        "I think you're wrong, sweetheart.",
        "Come on, love, surely you don't believe that!",
        "Thanks dear",
    ],
)
def test_terms_of_endearment_are_never_fixture_references(lucy, q):
    r = lucy.resolve_fixture(q)
    assert r["status"] != "resolved", r  # darling must not match Darlington, love Lovech
    assert not any(c.get("fixture_id") in ("1700001", "1700002") for c in r.get("candidates", []))


@pytest.mark.parametrize(
    "q,fid",
    [
        ("analyse the Sundowns game, sweetheart", "1600388"),
        ("my dear, what about Chelsea against Liverpool?", "1557500"),
        ("Darlington, love", "1700001"),
    ],
)
def test_named_fixture_still_resolves_with_endearment(lucy, q, fid):
    r = lucy.resolve_fixture(q, context_fixture_id="1600388")
    assert r["status"] == "resolved" and r["fixture_id"] == fid


def test_address_terms_come_from_the_personality(ledger):
    neutral = core.LucyCore(ledger=ledger, address_terms=frozenset())
    assert neutral.address_words == set()
    assert "darling" in core.LucyCore(ledger=ledger).address_words


# ------------------------------------------------------------ targeted fact-check
def lookup_response(status="verified", searches=2, text=None, resp_status="completed"):
    answer = {
        "status": status,
        "answer": "Mamelodi Sundowns lead the Betway Premiership.",
        "as_of": "3 December 2026",
        "sources": [
            {"url": "https://www.psl.co.za/table", "title": "PSL log", "date": "2 Dec 2026"}
        ],
        "conflicts": "",
        "stored_data_note": "The stored snapshot is from 16 November.",
    }
    out = [{"type": "web_search_call", "action": {"sources": []}}] * searches
    out = out + [
        {
            "type": "message",
            "content": [
                {"type": "output_text", "text": text or json.dumps(answer), "annotations": []}
            ],
        }
    ]
    return {
        "status": resp_status,
        "incomplete_details": {"reason": "max_output_tokens"}
        if resp_status == "incomplete"
        else None,
        "output": out,
        "usage": {
            "input_tokens": 9000,
            "output_tokens": 400,
            "input_tokens_details": {"cached_tokens": 0},
        },
    }


class LookupClient:
    def __init__(self, *responses):
        self.responses_list = list(responses) or [lookup_response()]
        self.requests = []
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **req):
        self.requests.append(req)
        return (
            self.responses_list.pop(0) if len(self.responses_list) > 1 else self.responses_list[0]
        )


def test_lookup_request_is_narrow_capped_and_private():
    req = lookup.build_request("Who is leading the PSL?")
    assert req["store"] is False and req["stream"] is False
    assert req["max_tool_calls"] == lookup.LOOKUP_SEARCHES <= 3
    assert req["max_output_tokens"] == lookup.LOOKUP_MAX_OUTPUT
    assert req["reasoning"] == {"effort": "low"}
    assert req["tools"][0]["search_context_size"] == "low"
    assert req["tools"][0]["filters"]["blocked_domains"] == list(leakage.BLOCKED_DOMAINS)
    assert req["text"]["format"]["strict"] is True
    assert "Never invent" in req["instructions"] and "odds" in req["instructions"]


@pytest.mark.parametrize(
    "q", ["What are the odds on Chelsea?", "Which bookmaker has the best price?", "", "x" * 400]
)
def test_lookup_refuses_odds_empty_and_broad_questions_before_any_request(ledger, q):
    s = lookup.LookupSession(LookupClient(), ledger)
    with pytest.raises(lookup.LookupRefused):
        asyncio.run(s.ask(q))
    assert s.client.requests == [] and ledger.committed == 0


def test_lookup_answer_cached_and_tracked_separately(ledger):
    s = lookup.LookupSession(LookupClient(), ledger)
    r1 = asyncio.run(s.ask("Who is currently leading the PSL?"))
    r2 = asyncio.run(s.ask("who is currently leading the PSL"))
    assert r1["status"] == "verified" and r1["sources"][0]["date"] == "2 Dec 2026"
    assert r1["as_of"] and "not match research" in r1["kind"]
    assert r2["reused"] is True and r2["cost_usd_estimate"] == 0.0
    assert len(s.client.requests) == 1 and s.paid == 1
    assert ledger.data["by_label"]["lookup"]["n"] == 1
    assert ledger.data["by_label"]["lookup"]["usd"] == pytest.approx(r1["cost_usd_estimate"])
    assert r1["cost_usd_estimate"] < budget.cost(lookup.reservation()) < 0.20


def test_lookup_session_limit_and_spend_cap(ledger, monkeypatch):
    monkeypatch.setattr(lookup, "MAX_LOOKUPS_PER_SESSION", 2)
    s = lookup.LookupSession(LookupClient(), ledger)
    asyncio.run(s.ask("Who won the PSL last season?"))
    asyncio.run(s.ask("Is Ruben Dias injured?"))
    with pytest.raises(lookup.LookupRefused, match="limit"):
        asyncio.run(s.ask("How many goals has Haaland scored?"))
    monkeypatch.setattr(lookup, "MAX_LOOKUPS_PER_SESSION", 99)
    monkeypatch.setattr(lookup, "LOOKUP_SESSION_USD", 0.05)
    with pytest.raises(lookup.LookupRefused, match="spending cap"):
        asyncio.run(s.ask("Who are the defending champions?"))


def test_lookup_conflicting_and_unavailable_are_reported(ledger):
    for status in ("conflicting", "unavailable"):
        s = lookup.LookupSession(LookupClient(lookup_response(status)), ledger)
        assert asyncio.run(s.ask(f"Question {status}?"))["status"] == status


def test_lookup_failure_is_sanitised_and_charged(ledger):
    s = lookup.LookupSession(
        LookupClient(lookup_response(text='{"status": "ver', resp_status="incomplete")), ledger
    )
    with pytest.raises(research.ResearchFailed) as e:
        asyncio.run(s.ask("Is Saka fit?"))
    assert e.value.reason == "incomplete:max_output_tokens" and s.failed == 1
    assert ledger.committed > 0 and "Saka" not in json.dumps(e.value.as_dict())


def test_lookup_never_changes_research_findings_or_starts_research(ledger):
    c = core.LucyCore(ledger=ledger, openai_client=FakeOpenAI())

    async def go():
        await c.start_research(FIXTURE_A)
        run_id = await c.wait()
        before = json.dumps(c.findings(run_id), sort_keys=True, default=str)
        c.lookups.client = LookupClient()
        await c.lookups.ask("Is the home striker fit?")
        return run_id, before

    run_id, before = asyncio.run(go())
    assert json.dumps(c.findings(run_id), sort_keys=True, default=str) == before
    assert c.runs.get(run_id).verify() and c.research_started == 1
    assert len(c.operations) == 1


def test_routing_rules_distinguish_three_interaction_types():
    r = profiles.SHARED_RULES
    for must in (
        "A. Conversation and stored data",
        "B. Targeted fact-check (fact_check)",
        "C. Full match research",
        "never starts full research",
        "propose a specific revision",
        "No double counting, not a blanket ban",
        "never present a stored snapshot as current",
    ):
        assert must in r, must
