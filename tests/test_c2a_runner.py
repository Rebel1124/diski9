"""CP9.5-C2a single-investigation runner (offline).

The production research path with the scripted client of the CP9.5-C1 dry run and the
offline repository: no real client, credential, network, provider or API-Football call.
"""

from __future__ import annotations

import json
import os
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research.budget import BudgetConfig
from diski9.research_eval import c2a, dry_run

from . import football_tools_store as S
from .test_football_tools_analytics import single

KEY = "sk-test-NEVER-PRINT-0123456789"
DB = "postgresql+psycopg://owner:db-password-NEVER-PRINT@localhost:5432/diski9"
EPL = "English Premier League"  # the synthetic store's name (the real store: Premier League)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("c2a") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    import diski9.research_providers.openai_responses as oa

    monkeypatch.setattr(oa, "build_client", lambda *a: pytest.fail("no real client offline"))


def env(**over):
    e = {"DISKI9_APP_DATABASE_URL": DB, "DISKI9_APP_ENVIRONMENT": "development",
         "DISKI9_DATABASE_URL": "sqlite:///store.sqlite", "LUCY_RESEARCH_ENABLED": "1",
         "LUCY_MONTHLY_BUDGET_USD": "10", "DISKI9_API_FOOTBALL_BASE_URL": c2a.CLOSED_PORT_URL}  # fmt: skip
    e.update(over)
    return {k: v for k, v in e.items() if v is not None}


def make(store):
    return dry_run.DryRun(store, clock=lambda: S.NOW,
                          config=BudgetConfig(monthly_ceiling_usd=Decimal("10")))  # fmt: skip


def pf(st, d, **over):
    kw = dict(env=env(), store=st, research_repo=d.repo, migration_current="app_0014",
              owner_exists=True, owner_user_id=d.owner.user_id, fixture_id=S.FIX_A,
              approved_reservation_usd="0.60", provider_month_to_date_usd="2.86",
              provider_limit_usd="15", key_source="file",
              git_state={"head": "abc", "clean": True, "runner_committed": True}, now=S.NOW)  # fmt: skip
    kw.update(over)
    return c2a.preflight(**kw)


def failed(p):
    return {c.name for c in p.checks if not c.ok}


# ================================================================== preflight
def test_ready_preflight_reports_configuration_without_secrets(store):
    d = make(store)
    p = pf(store, d)
    assert p.ready, failed(p)
    f = p.as_dict()["facts"]
    cfg = f["configuration"]
    assert (cfg["model"], cfg["store"], cfg["max_tool_calls"], cfg["max_output_tokens"],
            cfg["deadline_s"], cfg["search_context_size"], cfg["client_max_retries"]) == (
        "gpt-6.2-sol", False, 12, 6000, 180.0, "medium", 0)  # fmt: skip
    assert cfg["reservation_usd"] == "0.600000" and "not a guaranteed maximum" in cfg[
        "reservation_note"]  # fmt: skip
    assert f["fixture"]["state"] == "A" and f["fixture"]["goal_model_version"] == "1.1"
    assert f["application_ledger_before"]["ceiling_usd"] == "10"
    dumped = json.dumps(p.as_dict())
    assert "NEVER-PRINT" not in dumped and "localhost:5432/diski9" in dumped


@pytest.mark.parametrize(("change", "check"), [
    (dict(env=env(DISKI9_APP_DATABASE_URL=None)), "ledger: authoritative application database"),
    (dict(env=env(DISKI9_APP_ENVIRONMENT="test")), "ledger: authoritative application database"),
    (dict(env=env(DISKI9_APP_DATABASE_URL=DB.replace("/diski9", "/diski9_test"))),
     "ledger: authoritative application database"),
    (dict(migration_current="app_0012"), "ledger: migrated to at least app_0013"),
    (dict(store=None), "store: opened read-only"),
    (dict(owner_exists=False), "owner: exists in the application database"),
    (dict(owner_user_id="not-a-uuid"), "owner: valid user id"),
    (dict(key_source="absent"), "credential: OPENAI_API_KEY available (value not shown)"),
    (dict(env=env(LUCY_RESEARCH_ENABLED=None)), "research enabled: LUCY_RESEARCH_ENABLED"),
    (dict(env=env(DISKI9_API_FOOTBALL_KEY="x")), "API-Football unreachable from this process"),
    (dict(env=env(LUCY_MONTHLY_BUDGET_USD=None)),
     "budget: LUCY_MONTHLY_BUDGET_USD set explicitly (no implicit US$50 default)"),
    (dict(approved_reservation_usd="0.50"),
     "budget: owner-approved amount covers the reservation"),
    (dict(provider_month_to_date_usd="14.50"),
     "budget: provider month-to-date + reservation within the stated project limit"),
    (dict(provider_limit_usd=None),
     "budget: provider month-to-date + reservation within the stated project limit"),
    (dict(env=env(LUCY_MONTHLY_BUDGET_USD="0.50")),
     "budget: application month-to-date + reservation within the ceiling"),
    (dict(fixture_id=S.FIX_C), "fixture: State A with a valid Goal Model baseline"),
    (dict(now=S.NOW.replace(year=S.NOW.year + 1)), "fixture: kickoff not passed"),
    (dict(git_state={"head": "abc", "clean": False, "runner_committed": True}),
     "code: working tree clean"),
])  # fmt: skip
def test_each_missing_prerequisite_refuses(store, change, check):
    p = pf(store, make(store), **change)
    assert not p.ready and check in failed(p)


def test_preflight_makes_no_request_and_writes_nothing(store):
    d = make(store)
    pf(store, d)
    assert d.client.responses.calls == [] and d.repo.ledger == [] and d.repo._rows == {}


# ======================================================================== run
def script(d, raw=None, usage=None):
    raw = raw or single("A", "home", -0.15)
    resp = dry_run.scripted_response(raw, consulted=[s["url"] for e in raw["evidence"]
                                                    for s in e["sources"]], usage=usage)  # fmt: skip
    d.client.responses.script.append(dry_run.scripted_stream(resp))


def run(store, d, tmp_path, **kw):
    p = kw.pop("preflight_result", None) or pf(store, d)
    return c2a.run_one(runtime=d.runtime, owner=d.owner, fixture_id=S.FIX_A,
                       confirm=kw.pop("confirm", "Liverpool v Chelsea"), preflight_result=p,
                       out_dir=tmp_path, **kw)  # fmt: skip


def test_one_successful_investigation_report(store, tmp_path):
    d = make(store)
    names = pf(store, d).facts["fixture"]
    script(d, usage={"input_tokens": 52000, "input_tokens_details": {"cached_tokens": 1000},
                     "output_tokens": 4100, "output_tokens_details": {"reasoning_tokens": 2600}})  # fmt: skip
    rep = run(store, d, tmp_path, confirm=f"{names['home_team']} v {names['away_team']}")
    assert len(d.client.responses.calls) == 1  # exactly one provider request
    o, t, cost, bud = rep["outcome"], rep["telemetry"], rep["cost"], rep["budget"]
    assert o["sealed"] and o["run_status"] == "succeeded" and o["record_hash"]
    pr = t["provider_reported"]
    assert (pr["input_tokens"], pr["cached_input_tokens"], pr["output_tokens"],
            pr["reasoning_tokens"]) == (52000, 1000, 4100, 2600)  # fmt: skip
    assert t["derived"]["non_reasoning_output_tokens"] == 1500
    assert t["measured_by_provider_adapter"]["search_calls"] >= 1
    assert t["measured_locally"]["elapsed_s"] >= 0
    assert cost["charge_basis"] == "reported" and cost["ledger_rows"] == 1
    assert Decimal(cost["cap_relevant_usd"]) == Decimal(cost["estimated_provider_usd"]) * Decimal(
        "1.25")  # fmt: skip
    assert Decimal(bud["ledger_movement_usd"]) == Decimal(cost["cap_relevant_usd"])
    assert Decimal(bud["remaining_application_headroom_usd"]) == Decimal("10") - Decimal(
        cost["cap_relevant_usd"])  # fmt: skip
    files = {p.name: p.read_text() for p in tmp_path.iterdir()}
    stem = f"c2a-fixture{S.FIX_A}"
    assert {f"{stem}.json", f"{stem}.md", c2a.RUN_LOCK} <= set(files)
    full = json.loads(files[f"{stem}.json"])
    assert full["sealed_record"]["run_id"] == rep["outcome"]["run_id"]
    assert "## Findings by category" in files[f"{stem}.md"]
    for text in files.values():
        assert "NEVER-PRINT" not in text and "reasoning_content" not in text


def test_refusals_before_any_request(store, tmp_path):
    d = make(store)
    names = pf(store, d).facts["fixture"]
    good = f"{names['home_team']} v {names['away_team']}"
    with pytest.raises(c2a.C2aRefused, match="preflight not ready"):
        run(store, d, tmp_path, confirm=good, preflight_result=pf(store, d, key_source="absent"))
    with pytest.raises(c2a.C2aRefused, match="confirmation must be exactly"):
        run(store, d, tmp_path, confirm="Some v Other")
    d.runtime.config = BudgetConfig()  # the implicit US$50 default never slips in
    with pytest.raises(c2a.C2aRefused, match="ceiling differs"):
        run(store, d, tmp_path, confirm=good)
    assert d.client.responses.calls == [] and not (tmp_path / c2a.RUN_LOCK).exists()


def test_a_failed_investigation_is_reported_once_and_never_retried(store, tmp_path):
    d = make(store)
    names = pf(store, d).facts["fixture"]
    good = f"{names['home_team']} v {names['away_team']}"
    d.client.responses.script.append(RuntimeError("provider went away"))
    script(d)  # a second scripted response must never be used
    rep = run(store, d, tmp_path, confirm=good)
    assert len(d.client.responses.calls) == 1
    o = rep["outcome"]  # a failed run is a sealed terminal record, with no numbers
    assert o["run_status"] == "failed" and o["outcome_kind"] in ("research_failed",
                                                                  "output_invalid")  # fmt: skip
    assert rep["cost"]["ledger_rows"] == 1  # the failure is accounted for
    assert (tmp_path / f"c2a-fixture{S.FIX_A}.md").exists()
    with pytest.raises(c2a.C2aRefused, match="already been started"):
        run(store, d, tmp_path, confirm=good)  # the lock refuses a second run
    assert len(d.client.responses.calls) == 1


def test_missing_telemetry_is_reported_as_unavailable(store, tmp_path):
    d = make(store)
    names = pf(store, d).facts["fixture"]
    script(d, usage={})
    rep = run(store, d, tmp_path, confirm=f"{names['home_team']} v {names['away_team']}")
    t = rep["telemetry"]
    assert t["provider_reported"]["input_tokens"] is None
    assert "input_tokens" in t["unavailable"] and "reasoning_tokens" in t["unavailable"]
    assert rep["cost"]["charge_basis"] == "unreported_reservation"  # charged in full
    assert Decimal(rep["cost"]["cap_relevant_usd"]) == Decimal("0.6")


# ============================================================ credentials, isolation
def test_credentials_file_reads_only_the_openai_key(tmp_path, monkeypatch):
    monkeypatch.setattr(c2a, "_inside_git_worktree", lambda p: False)
    f = tmp_path / "lucy.env"
    f.write_text(f"DEEPGRAM_API_KEY=other\nexport OPENAI_API_KEY='{KEY}'\n")
    f.chmod(0o600)
    e = {}
    assert c2a.load_openai_key(f, e) == "file" and e == {"OPENAI_API_KEY": KEY}
    assert c2a.load_openai_key(f, {"OPENAI_API_KEY": "x"}) == "environment"
    assert c2a.load_openai_key(tmp_path / "missing.env", {}) == "absent"
    f.chmod(0o644)
    with pytest.raises(c2a.C2aRefused, match="0600") as exc:
        c2a.load_openai_key(f, {})
    assert KEY not in str(exc.value)
    monkeypatch.setattr(c2a, "_inside_git_worktree", lambda p: True)
    f.chmod(0o600)
    with pytest.raises(c2a.C2aRefused, match="Git worktree"):
        c2a.load_openai_key(f, {})


def test_api_football_is_unreachable_from_the_process():
    e = {"DISKI9_API_FOOTBALL_KEY": "k", "API_FOOTBALL_KEY": "k", "OTHER": "1"}
    c2a.isolate_process_environment(e)
    assert e == {"OTHER": "1", "DISKI9_API_FOOTBALL_BASE_URL": c2a.CLOSED_PORT_URL}


def test_ledger_database_check_never_echoes_credentials():
    ok, where = c2a.check_ledger_database(DB, "development")
    assert ok and where == "localhost:5432/diski9" and "NEVER-PRINT" not in where
    assert not c2a.check_ledger_database(DB, "test")[0]
    assert not c2a.check_ledger_database(None, "development")[0]


def test_candidates_are_upcoming_state_a_fixtures_of_the_competition(store):
    rows = c2a.candidates(store, EPL, now=S.NOW)
    assert rows and all(r["state"] == "A" and r["kickoff_in_future"] for r in rows)
    assert S.FIX_A in {r["fixture_id"] for r in rows}
    assert S.FIX_C not in {r["fixture_id"] for r in rows}
    assert c2a.candidates(store, "Premier League", now=S.NOW) == []  # exact name only
    assert "odds" not in json.dumps(rows, default=str).lower()


def test_runner_module_has_no_retry_or_fallback_paths():
    from pathlib import Path

    src = Path(c2a.__file__).read_text()  # retries are also disabled in the provider client
    for banned in ("for attempt", "retry(", "fallback_provider", "while True"):
        assert banned not in src
    assert os.path.basename(c2a.__file__) == "c2a.py"
