"""CP9.5-C2b budgeted collaborative assessment (P9-C2B-LIVE), offline: scripted fake OpenAI
client, in-memory repository. The call follows the fact-check pattern (pre-charged
``lookup`` reservation, authorisation before dispatch, one settlement) and writes nothing
but ledger rows."""

from __future__ import annotations

import copy
import json
import uuid
from datetime import UTC
from decimal import Decimal

import pytest

from diski9.match_research import scenario
from diski9.match_research.budget import BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_eval import c2b, c2b_scripts
from diski9.research_eval import judgement_examples as J
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    ASSESSMENT,
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
    assess,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service import collab_assess as ca
from diski9.research_service.authorisation import ResearchNotAuthorised, SyntheticAuthoriser
from diski9.research_service.settings import ResearchRuntime, TrustedOwner

from . import football_tools_store as S
from .research_fakes import FakeClient, final_response
from .test_c2b_harness import _strict


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class Env:
    def __init__(self, authorise=None, config=None):
        self.repo = InMemoryRepository()
        self.clock = Clock(S.NOW)
        self.client = FakeClient()
        self.owner = TrustedOwner(str(uuid.uuid4()))
        self.auth = authorise or SyntheticAuthoriser()
        self.rt = ResearchRuntime(
            None, lambda o: self.repo,
            OpenAIResponsesProvider(self.client, INVESTIGATION, clock=self.clock),
            OpenAIResponsesProvider(self.client, FACT_CHECK, clock=self.clock),
            ProviderWorkers(2, clock=self.clock, poll_s=0.01), config or BudgetConfig(),
            self.clock, enabled=True, authorise=self.auth,
        )  # fmt: skip
        self.provider = OpenAIResponsesProvider(self.client, ASSESSMENT, clock=self.clock)

    def call(self, request, provider=None):
        return ca.assess_once(self.rt, owner=self.owner, provider=provider or self.provider,
                              request=request)  # fmt: skip

    def rows(self, kind=None):
        return [r for r in self.repo.ledger
                if r["operation"] == "lookup" and (kind is None or r["units"]["kind"] == kind)]  # fmt: skip


def _request():
    svc, run = J.sealed("A")
    problems = svc.verify(run.id)
    script, answers = next(x for x in c2b_scripts.synthetic_suite() if x[0].key == "subjective")
    thread = scenario.open_thread(run, problems)
    thread = scenario.append(thread, run, problems, kind="argument", actor="owner",
                             content=copy.deepcopy(script.rounds[0]))  # fmt: skip
    return c2b.build_request(run, thread, script.rounds[0], "S1"), _strict(answers[0])


USAGE = {"input_tokens": 3600, "input_tokens_details": {"cached_tokens": 0},
         "output_tokens": 1500}  # fmt: skip


def test_reservation_constants():
    est, reserved = pricing.reservation_amounts(pricing.ASSESSMENT_RESERVATION)
    assert (est, reserved) == (Decimal("0.068000"), Decimal("0.085000"))
    assert reserved * 13 == Decimal("1.105")  # the approved maximum exposure (<= 1.11)


def test_completed_call_reserves_settles_and_writes_only_ledger_rows():
    env = Env()
    request, answer = _request()
    env.client.responses.script.append(final_response(answer, urls=(), usage=USAGE))
    r = env.call(request)
    assert r.status == "completed" and r.output == answer
    kinds = [x["units"]["kind"] for x in env.rows()]
    assert kinds == ["reservation", "settlement"]
    # C3-M usage_v2: the 0.085 reservation is open, then released to usage x 1.25
    res = env.rows("reservation")[0]
    assert res["cap_relevant_usd"] == 0 and res["units"]["reserved_usd"] == "0.085000"
    assert res["units"]["activity"] == "conversation"
    assert r.cap_relevant_usd == "0.027750" and r.charge_basis == "reported"
    assert Decimal(r.estimated_usd) == Decimal("0.022200")  # 3600 in, 1500 out
    # nothing but ledger rows: no research run, thread, Your View or portfolio
    assert env.repo._rows == {} and len(env.repo.ledger) == 2
    # the ledger never holds the argument or the research text
    blob = json.dumps(env.repo.ledger, default=str)
    assert "Rovers" not in blob and "owner_argument" not in blob
    # the request: tool-free, strict schema, not stored
    sent = env.client.responses.calls[0]
    assert "tools" not in sent and "include" not in sent and "max_tool_calls" not in sent
    assert sent["store"] is False and sent["text"]["format"]["strict"] is True
    assert sent["max_output_tokens"] == ASSESSMENT.max_output_tokens
    assert len(env.auth.calls) == 2  # at entry and immediately before dispatch


def test_refused_before_any_request_for_the_wrong_provider_or_oversized_input():
    env = Env()
    request, _ = _request()
    fc = OpenAIResponsesProvider(env.client, FACT_CHECK, clock=env.clock)
    assert env.call(request, provider=fc).reason == "provider_not_assessment_configured"
    big = dict(request, input=request["input"] + "x" * ASSESSMENT.max_input_chars)
    assert env.call(big).reason == "input_too_large"
    assert env.client.responses.calls == [] and env.repo.ledger == []
    with pytest.raises(ValueError):
        assess(fc, request["instructions"], request["input"], request["schema"])


def test_unauthorised_owner_is_refused_at_entry():
    env = Env(SyntheticAuthoriser(lambda uid: "entitlement_absent"))
    request, _ = _request()
    with pytest.raises(ResearchNotAuthorised):
        env.call(request)
    assert env.client.responses.calls == [] and env.repo.ledger == []
    assert env.rt.workers.active == 0


def test_authorisation_lost_before_dispatch_is_settled_not_sent():
    seen = []

    def decide(uid):
        seen.append(uid)
        return None if len(seen) == 1 else "account_suspended"

    env = Env(SyntheticAuthoriser(decide))
    request, _ = _request()
    r = env.call(request)
    assert r.status == "failed" and r.reason == "not_authorised"
    assert env.client.responses.calls == []
    st = env.rows("settlement")
    assert len(st) == 1 and st[0]["units"]["charge_basis"] == "not_sent"


def test_budget_refusal_happens_before_the_request():
    env = Env(config=BudgetConfig(daily_fact_checks=0))
    request, _ = _request()
    r = env.call(request)
    assert r.status == "refused" and env.client.responses.calls == []
    assert env.rows("reservation") == []


def test_provider_failure_is_settled_once_and_reported():
    env = Env()
    request, _ = _request()
    env.client.responses.script.append(final_response("not json", urls=(), usage=USAGE))
    r = env.call(request)
    assert r.status == "failed" and r.reason == "invalid_json"
    assert [x["units"]["kind"] for x in env.rows()] == ["reservation", "settlement"]


def test_live_responder_contract():
    """The C2b runner turns a non-completed call into ResponderFailed (the round is
    recorded as unanswered and nothing is retried)."""
    env = Env()
    request, answer = _request()
    env.client.responses.script.append(final_response(answer, urls=(), usage=USAGE))
    from diski9.research_eval import c2b_run

    calls = []
    responder = c2b_run.LiveResponder(env.rt, env.owner, env.provider, calls)
    assert responder(request) == answer
    with pytest.raises(c2b.ResponderFailed):
        responder(dict(request, input=request["input"] + "x" * ASSESSMENT.max_input_chars))
    assert [c["status"] for c in calls] == ["completed", "refused"]
    assert "output" not in calls[0]  # per-call record: costs and status only


# ------------------------------------------------------------------ suite runner
from diski9.research_eval import c2b_run  # noqa: E402
from diski9.research_eval.c2a import C2aRefused  # noqa: E402

LEDGER = "pg:5432/diski9_app"
SYN = [s for s, _ in c2b_scripts.synthetic_suite()]


def _env_vars(key="sk-test-key"):
    return {"DISKI9_APP_DATABASE_URL": "postgresql://h:5432/diski9_app", "OPENAI_API_KEY": key,
            "LUCY_RESEARCH_ENABLED": "1", "LUCY_MONTHLY_BUDGET_USD": "10",
            "DISKI9_API_FOOTBALL_BASE_URL": c2b_run.CLOSED_PORT_URL}  # fmt: skip


def _pf(t, **kw):
    args = dict(env=_env_vars(), research_repo=t.repo, migration_current="app_0014",
                owner_exists=True, owner_user_id=t.owner.user_id,
                research_authorisation={"ok": True, "reason": "ok"},
                research_role={"ok": True, "reason": "diski9_research"},
                ledger_identity=LEDGER, key_source="file",
                git_state={"clean": True, "head": "abc", "runner_committed": True},
                anchor=None, approved_total_usd="1.36", provider_month_to_date_usd="4.18",
                provider_limit_usd="12", other_project_usage="none", now=S.NOW,
                suite=SYN, expected_counts=(len(SYN), sum(len(x.rounds) for x in SYN)))  # fmt: skip
    args.update(kw)
    return c2b_run.preflight(**args)


def _anchor():
    svc, run = J.sealed("A")
    return run


def test_suite_reservation_within_the_approved_maximum():
    per, total = c2b_run.suite_reservation()
    assert per == Decimal("0.085000") and total == Decimal("1.360000")
    assert total <= c2b_run.APPROVED_MAX_USD


@pytest.fixture(autouse=True)
def _reconciliation_baseline(monkeypatch):
    """The synthetic ledger starts empty in the test clock's month: a baseline pair of
    (provider 4.18, ledger 0) in that month keeps the live rule meaningful offline."""
    from diski9.research_eval import programme

    monkeypatch.setattr(programme, "RECONCILIATION_BASELINE", {
        "month": S.NOW.astimezone(UTC).strftime("%Y-%m"),
        "provider_month_to_date_usd": Decimal("4.18"),
        "ledger_cumulative_usd": Decimal("0"),
        "recorded": "test"})  # fmt: skip


def _prog(settled="0", open_count=0):
    from diski9.research_eval.programme import C2_PROGRAMME_START

    return {"settled_cap_relevant_usd": Decimal(settled), "programme_start": C2_PROGRAMME_START,
            "open_reservations": {"count": open_count}}  # fmt: skip


@pytest.mark.parametrize("mtd, other, settled, ok", [
    ("4.18", "none", "0", True), ("4.68", "None", "0.5", True), ("4.50", "none", "0.5", True),
    ("4.69", "none", "0.5", False),  # unexplained provider expenditure
    ("4.10", "none", "0.5", False),  # below the baseline reading
    ("4.50", "yes", "0.5", False),  # other usage
    (None, "none", "0", False), ("abc", "none", "0", False),
])  # fmt: skip
def test_live_reconciliation_gate(mtd, other, settled, ok):
    assert c2b_run.reconciliation(mtd, other, _prog(settled), S.NOW)["ok"] is ok


def test_live_reconciliation_refuses_month_boundary_open_runs_identity_and_scope():
    from datetime import timedelta

    from diski9.research_eval.programme import live_reconciliation

    base = dict(provider_month_to_date="4.18", other_usage="none", programme=_prog(), now=S.NOW)
    assert live_reconciliation(**base)["ok"]
    assert not live_reconciliation(**(base | {"now": S.NOW + timedelta(days=40)}))["ok"]
    assert not live_reconciliation(**(base | {"programme": _prog(open_count=1)}))["ok"]
    assert not live_reconciliation(**(base | {"programme": None}))["ok"]
    assert not live_reconciliation(
        **(base | {"ledger_identity": "pg:1/x", "expected_ledger_identity": "pg:2/x"})
    )["ok"]
    bad_scope = _prog() | {"programme_start": S.NOW}
    assert not live_reconciliation(**(base | {"programme": bad_scope}))["ok"]
    assert not live_reconciliation(**(base | {"previous_month_to_date": "4.50"}))["ok"]
    r = live_reconciliation(**(base | {"provider_month_to_date": "4.20",
                                       "programme": _prog("0.5")}))  # fmt: skip
    assert r["ok"] and r["unobserved_buffer_usd"] == Decimal("0.48")


def test_recorded_baseline_reproduces_the_post_r9_position():
    """The real baseline pair: after R9 the ledger shows 2.929722 and the dashboard 4.18;
    the rule passes with a 1.6228 unobserved buffer (R7 + R8 + C2b + R9), as recorded."""
    from datetime import datetime

    from diski9.research_eval import programme

    real = {"month": "2026-12", "provider_month_to_date_usd": Decimal("3.19"),
            "ledger_cumulative_usd": Decimal("0.316922"), "recorded": "x"}  # fmt: skip
    r = programme.live_reconciliation(
        provider_month_to_date="4.18",
        other_usage="none",
        programme=_prog("2.929722"),
        now=datetime(2026, 12, 9, 15, 0, tzinfo=UTC),
        baseline=real,
    )
    assert r["ok"] and r["unobserved_buffer_usd"] == Decimal("1.622800")


def test_preflight_ready_and_each_gate_refuses():
    env = Env()
    pf = _pf(env, anchor=_anchor())
    assert pf.ready, [c for c in pf.checks if not c.ok]
    sizes = pf.facts["first_round_request_chars"]
    assert len(sizes) == len(SYN) and max(sizes.values()) <= ASSESSMENT.max_input_chars
    for bad in ({"provider_month_to_date_usd": "6.00"}, {"other_project_usage": "unknown"},
                {"approved_total_usd": "1.00"}, {"approved_total_usd": "2.00"},
                {"provider_limit_usd": "4.50"}, {"anchor": None, "anchor_problem": "checksum"},
                {"research_authorisation": {"ok": False, "reason": "entitlement_absent"}},
                {"ledger_identity": None},
                {"git_state": {"clean": False, "runner_committed": True}}):  # fmt: skip
        assert not _pf(env, **({"anchor": _anchor()} | bad)).ready, bad
    e = _env_vars()
    e["LUCY_MONTHLY_BUDGET_USD"] = "50"
    assert not _pf(env, anchor=_anchor(), env=e).ready
    e = _env_vars()
    e["OPENAI_BASE_URL"] = "http://elsewhere"
    assert not _pf(env, anchor=_anchor(), env=e).ready


def test_anchor_loader_refuses_a_different_report(tmp_path):
    p = tmp_path / "r.json"
    p.write_text("{}")
    anchor, problem = c2b_run.load_anchor(str(p))
    assert anchor is None and "checksum" in problem
    assert c2b_run.load_anchor(None) == (None, "no anchor report given")


def _suite_env():
    env = Env(SyntheticAuthoriser(require_role="owner"))
    env.client.api_key = "sk-test-key"
    env.rt.config = BudgetConfig(monthly_ceiling_usd=Decimal("10"))
    suite = c2b_scripts.synthetic_suite()
    for _s, answers in suite:
        for a in answers:
            env.client.responses.script.append(final_response(_strict(a), urls=(),
                                                              usage=USAGE))  # fmt: skip
    return env, [s for s, _ in suite]


def _run(env, scripts, tmp_path, **kw):
    anchor = _anchor()
    pf = _pf(env, anchor=anchor)
    args = dict(rt=env.rt, owner=env.owner, provider=env.provider, anchor=anchor,
                confirm=c2b_run.CONFIRM, pf=pf, out_dir=tmp_path / "out",
                expected_fingerprint=pf.facts["credential_fingerprint"],
                expected_ledger=LEDGER, probe_ledger=lambda: LEDGER,
                approved_total=Decimal("1.11"), suite=scripts)  # fmt: skip
    args.update(kw)
    return c2b_run.run_suite(**args)


def test_offline_suite_run_writes_reports_and_only_ledger_rows(tmp_path):
    env, scripts = _suite_env()
    rep = _run(env, scripts, tmp_path)
    n = sum(len(s.rounds) for s in scripts)
    assert rep["error"] is None and rep["rubric"]["scripts_passed"] == len(scripts)
    assert rep["cost"]["calls"] == n and len(env.client.responses.calls) == n
    assert Decimal(rep["cost"]["cap_relevant_usd"]) == Decimal("0.02775") * n  # usage_v2
    assert "not an accepted production investigation" in rep["anchor"]["label"]
    assert env.repo._rows == {}
    assert {r["operation"] for r in env.repo.ledger} == {"lookup"}
    assert len(env.repo.ledger) == 2 * n
    md = (tmp_path / "out" / "c2b-suite.md").read_text()
    assert "evaluation anchor" in md and "Transcript" in md
    assert (
        json.loads((tmp_path / "out" / "c2b-suite.json").read_text())["schema"]
        == c2b_run.REPORT_SCHEMA
    )
    with pytest.raises(C2aRefused):  # one run per output directory
        _run(env, scripts, tmp_path)


def test_running_stop_never_exceeds_the_approved_total(tmp_path):
    env, scripts = _suite_env()
    rep = _run(env, scripts, tmp_path, approved_total=Decimal("0.17"))
    started = [c for c in rep["calls"] if c["status"] != "not_started"]
    # usage_v2: each call settles at 0.02775, and a call starts only while used + one 0.085
    # reservation fits: 0, 0.028, 0.056 and 0.083 fit; 0.111 does not
    assert len(started) == 4 and len(env.client.responses.calls) == 4
    assert any(c.get("reason") == "approved_total_reached" for c in rep["calls"])
    assert Decimal(rep["cost"]["cap_relevant_usd"]) <= Decimal("0.17")


@pytest.mark.parametrize("bad", [
    {"confirm": "yes"}, {"expected_fingerprint": "sha256:000000000000"},
    {"probe_ledger": lambda: "pg:1/other"}, {"expected_ledger": "pg:1/other"},
])  # fmt: skip
def test_run_refusals_happen_before_any_request(tmp_path, bad):
    env, scripts = _suite_env()
    with pytest.raises(C2aRefused):
        _run(env, scripts, tmp_path, **bad)
    assert env.client.responses.calls == [] and env.repo.ledger == []
    assert not (tmp_path / "out" / c2b_run.RUN_LOCK).exists()


def test_run_refuses_a_runtime_without_the_owner_role(tmp_path):
    env, scripts = _suite_env()
    env.rt.authorise = SyntheticAuthoriser()
    with pytest.raises(C2aRefused):
        _run(env, scripts, tmp_path)
    assert env.client.responses.calls == []
