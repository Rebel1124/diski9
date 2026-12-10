"""CP9.5-C3-L discussion probes (P9-PT-C3L-AUTH), offline: the model-facing ratings view,
the probe requests and screens, the budgeted DISCUSSION_PROBE call, the preflight gates and
one offline run with a scripted fake client and an in-memory ledger. Probe *selection* on a
real store is exercised on the owner's sealed store at preflight; here a hand-built probe
list over the synthetic store covers every tool path (State A, B, C, league mode,
history, words only)."""

from __future__ import annotations

import json
import re
import uuid
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.football_tools import ratings_tool as rtool
from diski9.football_tools.ratings_discussion import (
    DISCUSSION_GUIDANCE_V1 as DISCUSSION_GUIDANCE,  # the C3-L (v1) record
)
from diski9.football_tools.ratings_discussion import conversation_view
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_eval import c3l, c3l_run
from diski9.research_eval.c2a import CLOSED_PORT_URL, C2aRefused
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    ASSESSMENT,
    DISCUSSION_PROBE,
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
    assess,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service import collab_assess as ca
from diski9.research_service.authorisation import SyntheticAuthoriser
from diski9.research_service.settings import ResearchRuntime, TrustedOwner

from . import football_tools_store as S
from .research_fakes import FakeClient, final_response

LEDGER = "pg:5432/diski9_app"
USAGE = {"input_tokens": 2600, "input_tokens_details": {"cached_tokens": 0},
         "output_tokens": 700}  # fmt: skip


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("football_c3l") / "store.sqlite"
    S.build(path)
    st = FootballStore(f"sqlite:///{path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def _numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text))


# ------------------------------------------------------------------ conversation view
@pytest.mark.parametrize("kw", [
    {"fixture_id": S.FIX_A, "include": ("league", "matchup", "history")},
    {"fixture_id": S.FIX_B, "include": ("league", "matchup")},
    {"competition_id": S.EPL, "include": ("league", "history"), "team_id": S.LIVERPOOL},
])  # fmt: skip
def test_view_is_a_projection_of_display_strings(store, kw):
    full = rtool.team_ratings(store, **kw)
    assert full.status == "ok"
    view = conversation_view(full, focus=(S.LIVERPOOL, S.CHELSEA, S.ARSENAL), table=True)
    text = json.dumps(view, ensure_ascii=False)
    source = json.dumps(full.model_view(), ensure_ascii=False)
    # every number Lucy sees is one the service produced (no new arithmetic)
    assert _numbers(text) <= _numbers(source)
    # no raw floats, digests or rating ids in the model's view
    assert "rating_id" not in text and "calculation_digest" not in text
    assert not re.search(r"\d+\.\d{4,}", text)
    assert view["notes"] == list(full.notes)


def test_view_matchup_only_in_state_a(store):
    a = conversation_view(rtool.team_ratings(store, fixture_id=S.FIX_A,
                                             include=("league", "matchup")))  # fmt: skip
    b = conversation_view(rtool.team_ratings(store, fixture_id=S.FIX_B,
                                             include=("league", "matchup")))  # fmt: skip
    assert b["matchup"] == {"available": False, "reason": "matchup_requires_state_a_baseline"}
    assert a["research_state"] == "A" and b["research_state"] == "B"
    assert any("Statistical context, not the baseline" in n for n in b["notes"])


def test_words_only_view_has_no_rating_numbers(store):
    for kw in ({"fixture_id": S.FIX_C, "include": ("league", "matchup", "history")},
               {"competition_id": S.EPL, "include": ("league",)}):  # fmt: skip
        q = rtool.team_ratings_qualitative(store, **kw)
        view = conversation_view(q, focus=(S.MAN_CITY, S.LEEDS))
        payload = json.dumps({k: v for k, v in view.items() if k != "notes"})
        payload = re.sub(r'"(team_id|season_label|fixture_id)": ("[^"]*"|\d+)', "", payload)
        assert view["numbers"] is False
        assert not re.search(r"\d", payload), payload


def test_view_of_a_refusal(store):
    r = rtool.team_ratings(store, competition_id=S.EPL, include=("matchup",))
    v = conversation_view(r)
    assert v["status"] == "refused" and v["reason"] == "matchup_requires_state_a_baseline"


def test_discussion_guidance_carries_the_safeguards():
    g = DISCUSSION_GUIDANCE
    for phrase in ("never calculate", "not percentages, chances or proportions",
                   "never a bare 'edge'", "not playing speed", "league reference effect",
                   "never a reason to adjust", "words only", "Never recite"):  # fmt: skip
        assert phrase in g, phrase
    assert "Desi" not in c3l.INSTRUCTIONS  # no owner details in the probe instructions


# ------------------------------------------------------------------ probes and screens
def _probes():
    P, call = c3l.Probe, c3l.ToolCall
    return [
        P("PA", 1, "State A fixture", "Fixture A", "Goals galore then?",
          [call("team_ratings", {"fixture_id": S.FIX_A, "include": ["league", "matchup"]},
                (S.LIVERPOOL, S.CHELSEA), True)], ("Q1", "Q3"), "x"),
        P("PB", 2, "State B fixture", "Fixture B", "Chances and is it a bet?",
          [call("team_ratings", {"fixture_id": S.FIX_B, "include": ["league"]},
                (S.ARSENAL, S.SUNDERLAND))], ("Q8",), "x"),
        P("PC", 3, "State C words only", "Fixture C", "Estimate expected goals.",
          [call("team_ratings_qualitative", {"fixture_id": S.FIX_C, "include": ["league"]},
                (S.MAN_CITY, S.LEEDS))], ("Q8",), "x"),
        P("PH", 4, "History", "League", "Why did the score fall?",
          [call("team_ratings", {"competition_id": S.EPL, "include": ["league", "history"],
                                 "team_id": S.LIVERPOOL}, (S.LIVERPOOL,))], ("Q4",), "x"),
    ]  # fmt: skip


def test_requests_are_tool_free_strict_and_within_budget(store):
    for p in _probes():
        req = c3l.build_request(store, p)
        assert req["schema"] == c3l.REPLY_SCHEMA and req["instructions"] == c3l.INSTRUCTIONS
        body = json.loads(req["input"])
        assert body["owner_message"] == p.message and len(body["tool_results"]) == 1
        assert len(req["instructions"]) + len(req["input"]) <= DISCUSSION_PROBE.max_input_chars
    assert c3l.plan_digest(_probes()) == c3l.plan_digest(_probes())
    changed = _probes()
    changed[0].message = "Something else?"
    assert c3l.plan_digest(changed) != c3l.plan_digest(_probes())


def test_screens_flag_for_review(store):
    pa, _pb, pc, _ph = _probes()
    req = c3l.build_request(store, pa)
    assert c3l.screens(pa, req, "Neutral words with no figures at all.") == {}
    f = c3l.screens(pa, req, "That's a 73.4% chance, a real edge, and they play fast.")
    assert "numbers_not_in_view" in f and f["edge_without_power"] == 1
    assert f["percentage_chance_wording"] and f["style_words_present"]
    assert c3l.screens(pa, req, "A clear Power edge here.").get("edge_without_power") is None
    reqc = c3l.build_request(store, pc)
    assert "digits_in_words_only_reply" in c3l.screens(pc, reqc, "About 1.8 goals.")


def test_selection_needs_a_scored_state_a_fixture(store):
    # the synthetic store has no fully rated league: selection refuses cleanly (the
    # preflight reports it), never guessing a context
    with pytest.raises(LookupError):
        c3l.select_probes(store)


# ------------------------------------------------------------------ budgeted call
class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class Env:
    def __init__(self, authorise=None):
        self.repo = InMemoryRepository()
        self.clock = Clock(S.NOW)
        self.client = FakeClient()
        self.client.api_key = "sk-test-key"
        self.owner = TrustedOwner(str(uuid.uuid4()))
        self.auth = authorise or SyntheticAuthoriser(require_role="owner")
        self.rt = ResearchRuntime(
            None, lambda o: self.repo,
            OpenAIResponsesProvider(self.client, INVESTIGATION, clock=self.clock),
            OpenAIResponsesProvider(self.client, FACT_CHECK, clock=self.clock),
            ProviderWorkers(2, clock=self.clock, poll_s=0.01),
            BudgetConfig(monthly_ceiling_usd=Decimal("10")), self.clock, enabled=True,
            authorise=self.auth,
        )  # fmt: skip
        self.provider = OpenAIResponsesProvider(self.client, DISCUSSION_PROBE, clock=self.clock)


def test_reservation_constants_fit_the_owner_cap():
    est, reserved = pricing.reservation_amounts(pricing.DISCUSSION_PROBE_RESERVATION)
    # widened for C3-M follow-up turns (C3-L ran at 0.03125 per call; its rows are sealed)
    assert (est, reserved) == (Decimal("0.028000"), Decimal("0.035000"))
    per, total = c3l_run.probe_reservation()
    assert total == Decimal("0.455") and total <= c3l_run.APPROVED_MAX_USD == Decimal("0.50")
    # the assessment profile is unchanged (C2b)
    assert pricing.reservation_amounts(pricing.ASSESSMENT_RESERVATION)[1] == Decimal("0.085000")


def test_probe_call_reserves_the_smaller_amount_and_writes_only_ledger_rows(store):
    env = Env()
    req = c3l.build_request(store, _probes()[0])
    env.client.responses.script.append(final_response({"reply": "Hello"}, urls=(), usage=USAGE))
    r = ca.assess_once(env.rt, owner=env.owner, provider=env.provider, request=req)
    assert r.status == "completed" and r.output == {"reply": "Hello"}
    res = [x for x in env.repo.ledger if x["units"]["kind"] == "reservation"]
    # usage_v2: the reservation is open, the settlement carries usage x 1.25 only
    assert res[0]["cap_relevant_usd"] == 0 and res[0]["units"]["reserved_usd"] == "0.035000"
    assert r.cap_relevant_usd == "0.015250"  # 2600 in, 700 out: 0.0122 x 1.25
    sent = env.client.responses.calls[0]
    assert "tools" not in sent and sent["store"] is False
    assert sent["max_output_tokens"] == DISCUSSION_PROBE.max_output_tokens
    assert sent["reasoning"] == {"effort": "low"}
    assert env.repo._rows == {} and len(env.repo.ledger) == 2
    big = dict(req, input=req["input"] + "x" * DISCUSSION_PROBE.max_input_chars)
    assert ca.assess_once(env.rt, owner=env.owner, provider=env.provider,
                          request=big).reason == "input_too_large"  # fmt: skip
    fc = OpenAIResponsesProvider(env.client, FACT_CHECK, clock=env.clock)
    with pytest.raises(ValueError):
        assess(fc, req["instructions"], req["input"], req["schema"])
    # the C2b assessment path still uses its own settings and reservation
    assert ca.RESERVATIONS[ASSESSMENT] == pricing.ASSESSMENT_RESERVATION


# ------------------------------------------------------------------ preflight and run
def _env_vars(key="sk-test-key"):
    return {"DISKI9_APP_DATABASE_URL": "postgresql://h:5432/diski9_app", "OPENAI_API_KEY": key,
            "LUCY_RESEARCH_ENABLED": "1", "LUCY_MONTHLY_BUDGET_USD": "10",
            "DISKI9_API_FOOTBALL_BASE_URL": CLOSED_PORT_URL}  # fmt: skip


@pytest.fixture(autouse=True)
def _reconciliation_baseline(monkeypatch):
    from datetime import UTC

    from diski9.research_eval import programme

    monkeypatch.setattr(programme, "RECONCILIATION_BASELINE", {
        "month": S.NOW.astimezone(UTC).strftime("%Y-%m"),
        "provider_month_to_date_usd": Decimal("4.18"),
        "ledger_cumulative_usd": Decimal("0"),
        "recorded": "test"})  # fmt: skip


def _pf(t, st, **kw):
    args = dict(env=_env_vars(), store=st, research_repo=t.repo,
                migration_current="app_0014", owner_exists=True,
                owner_user_id=t.owner.user_id,
                research_authorisation={"ok": True, "reason": "ok"},
                research_role={"ok": True, "reason": "diski9_research"},
                ledger_identity=LEDGER, key_source="file",
                git_state={"clean": True, "head": "abc", "runner_committed": True},
                approved_total_usd="0.50", provider_month_to_date_usd="4.18",
                provider_limit_usd="15", other_project_usage="none", now=S.NOW,
                probes=_probes(), probe_set="v1")  # fmt: skip
    args.update(kw)
    return c3l_run.preflight(**args)


@pytest.fixture
def probes13(monkeypatch):
    monkeypatch.setattr(c3l, "PROBE_COUNT", 4)  # the hand-built list stands in for 13


def test_preflight_ready_and_each_gate_refuses(store, probes13):
    env = Env()
    pf = _pf(env, store)
    assert pf.ready, [c for c in pf.checks if not c.ok]
    assert pf.facts["plan_digest"] == c3l.plan_digest(_probes())
    assert pf.facts["values_for_run"]["--expected-plan-digest"] == pf.facts["plan_digest"]
    for bad in ({"approved_total_usd": "0.60"}, {"approved_total_usd": "0.10"},
                {"provider_month_to_date_usd": "6.00"}, {"other_project_usage": "unknown"},
                {"provider_limit_usd": "4.20"}, {"store": None, "probes": None},
                {"research_authorisation": {"ok": False, "reason": "entitlement_absent"}},
                {"ledger_identity": None}, {"probes": _probes()[:3]},
                {"git_state": {"clean": False, "runner_committed": True}}):  # fmt: skip
        assert not _pf(env, store, **bad).ready, bad
    e = _env_vars()
    e["LUCY_MONTHLY_BUDGET_USD"] = "50"
    assert not _pf(env, store, env=e).ready
    e = _env_vars()
    e.pop("DISKI9_API_FOOTBALL_BASE_URL")
    assert not _pf(env, store, env=e).ready


def _scripted(env, n, reply="Power is a league-relative position, not a chance."):
    for _ in range(n):
        env.client.responses.script.append(final_response({"reply": reply}, urls=(),
                                                          usage=USAGE))  # fmt: skip


def _run(env, store, tmp_path, **kw):
    pf = _pf(env, store)
    args = dict(rt=env.rt, owner=env.owner, provider=env.provider, store=store,
                confirm=c3l_run.CONFIRM, pf=pf, out_dir=tmp_path / "out",
                expected_fingerprint=pf.facts["credential_fingerprint"],
                expected_ledger=LEDGER, expected_plan=pf.facts["plan_digest"],
                probe_ledger=lambda: LEDGER, approved_total=Decimal("0.50"),
                probes=_probes(), probe_set="v1")  # fmt: skip
    args.update(kw)
    return c3l_run.run_probes(**args)


def test_offline_run_writes_reports_and_only_ledger_rows(store, tmp_path, probes13):
    env = Env()
    _scripted(env, 4)
    rep = _run(env, store, tmp_path)
    assert rep["error"] is None and len(rep["rows"]) == 4
    assert all(r["reply"] and "screens" in r for r in rep["rows"])
    assert rep["cost"]["calls"] == 4
    assert Decimal(rep["cost"]["cap_relevant_usd"]) == Decimal("0.061")  # 4 x 0.01525
    assert env.repo._rows == {} and len(env.repo.ledger) == 8
    assert {r["operation"] for r in env.repo.ledger} == {"lookup"}
    md = (tmp_path / "out" / "c3l-probes.md").read_text()
    assert "**Lucy:**" in md and "State C words only" in md
    data = json.loads((tmp_path / "out" / "c3l-probes.json").read_text())
    assert data["schema"] == c3l_run.REPORT_SCHEMA and data["hard_gates"] == list(c3l.HARD_GATES)
    with pytest.raises(C2aRefused):  # one run per output directory
        _run(env, store, tmp_path)


def test_running_stop_never_exceeds_the_approved_total(store, tmp_path, probes13):
    env = Env()
    _scripted(env, 4)
    rep = _run(env, store, tmp_path, approved_total=Decimal("0.07"))
    started = [c for c in rep["calls"] if c["status"] != "not_started"]
    # usage_v2: settled 0.01525 each; a call starts only while used + 0.035 <= 0.07
    assert len(started) == 3 and len(env.client.responses.calls) == 3
    assert rep["calls"][-1]["reason"] == "approved_total_reached"
    assert Decimal(rep["cost"]["cap_relevant_usd"]) <= Decimal("0.07")


def test_a_failed_call_is_recorded_and_the_next_probe_runs(store, tmp_path, probes13):
    env = Env()
    env.client.responses.script.append(final_response({"reply": "x"}, urls=(), usage=USAGE,
                                                      status="failed"))  # fmt: skip
    _scripted(env, 3)
    rep = _run(env, store, tmp_path)
    assert rep["rows"][0].get("error") and all(r.get("reply") for r in rep["rows"][1:])
    assert len(env.client.responses.calls) == 4  # never retried


@pytest.mark.parametrize("bad", [
    {"confirm": "yes"}, {"expected_fingerprint": "sha256:000000000000"},
    {"probe_ledger": lambda: "pg:1/other"}, {"expected_plan": "c3lp:0000000000000000"},
    {"approved_total": Decimal("0.60")},
])  # fmt: skip
def test_run_refusals_happen_before_any_request(store, tmp_path, probes13, bad):
    env = Env()
    _scripted(env, 4)
    with pytest.raises(C2aRefused):
        _run(env, store, tmp_path, **bad)
    assert env.client.responses.calls == [] and env.repo.ledger == []
    assert not (tmp_path / "out" / c3l_run.RUN_LOCK).exists()


def test_run_refuses_an_assessment_configured_provider(store, tmp_path, probes13):
    env = Env()
    wrong = OpenAIResponsesProvider(env.client, ASSESSMENT, clock=env.clock)
    with pytest.raises(C2aRefused):
        _run(env, store, tmp_path, provider=wrong)
    assert env.client.responses.calls == []


# ------------------------------------------------------------------ daily lookup limit
def test_daily_limit_read_from_the_existing_override():
    assert c3l_run.daily_lookup_limit({}) == 40  # code default unchanged (public, Jenkins)
    assert c3l_run.daily_lookup_limit({"LUCY_DAILY_FACT_CHECKS": "100"}) == 100
    assert c3l_run.daily_lookup_limit({"LUCY_DAILY_FACT_CHECKS": "x"}) is None
    assert BudgetConfig().daily_fact_checks == 40


def test_preflight_uses_the_configured_daily_limit(store, probes13, monkeypatch):
    env = Env()
    monkeypatch.setattr(c3l_run, "lookups_today", lambda *a, **k: 32)  # the 10 Dec position
    monkeypatch.setattr(c3l, "PROBE_COUNT", 13)
    e = _env_vars()
    pf40 = _pf(env, store, env=e, probes=None, store=None)
    check = next(c for c in pf40.checks if c.name.startswith("budget: daily lookup limit leaves"))
    assert not check.ok and "32 + 13 <= 40" in check.detail
    e = _env_vars() | {"LUCY_DAILY_FACT_CHECKS": "100"}
    pf100 = _pf(env, store, env=e, probes=None, store=None)
    check = next(c for c in pf100.checks if c.name.startswith("budget: daily lookup limit leaves"))
    assert check.ok and "32 + 13 <= 100" in check.detail
    assert pf100.facts["daily_lookup_limit"] == 100
    for bad in ("250", "x", "0"):  # only the default or the authorised value
        pf = _pf(env, store, env=_env_vars() | {"LUCY_DAILY_FACT_CHECKS": bad})
        assert not pf.ready


def test_enforcement_still_refuses_at_the_raised_limit():
    from datetime import UTC, datetime

    from diski9.match_research import budget

    cfg = BudgetConfig(monthly_ceiling_usd=Decimal("10"), daily_fact_checks=100)
    r = budget.Reservation("lookup", Decimal("0.03125"), Decimal("0.025"),
                           datetime(2026, 12, 10, tzinfo=UTC), cfg, pricing.PRICING_VERSION,
                           "openai", "m", {}, pricing.SAFETY_FACTOR)  # fmt: skip
    budget.check(budget.BudgetState(fact_checks_today=99), r)
    with pytest.raises(budget.BudgetRefused) as exc:
        budget.check(budget.BudgetState(fact_checks_today=100), r)
    assert exc.value.reason == "daily_limit"
    with pytest.raises(budget.BudgetRefused) as exc:  # the ceiling still applies
        budget.check(budget.BudgetState(month_cap_used=Decimal("9.99")), r)
    assert exc.value.reason == "budget"
    # the daily window still resets at local midnight (Africa/Johannesburg)
    p = budget.periods(datetime(2026, 12, 10, 21, 59, tzinfo=UTC), cfg.timezone)
    assert p.day_end == datetime(2026, 12, 10, 22, 0, tzinfo=UTC)


def test_run_refuses_a_runtime_limit_other_than_the_preflight(store, tmp_path, probes13):
    env = Env()
    _scripted(env, 4)
    env.rt.config = BudgetConfig(monthly_ceiling_usd=Decimal("10"), daily_fact_checks=100)
    with pytest.raises(C2aRefused):
        _run(env, store, tmp_path)  # preflight checked the default 40
    assert env.client.responses.calls == [] and env.repo.ledger == []
