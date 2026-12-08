"""CP9.5-C2a single-investigation runner (offline).

The production research path with the scripted client of the CP9.5-C1 dry run and the
offline repository: no real client, credential, network, provider or API-Football call.
"""

from __future__ import annotations

import json
import os
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research.budget import BudgetConfig
from diski9.research_eval import c2a, dry_run
from diski9.research_service.authorisation import SyntheticAuthoriser

from . import football_tools_store as S
from .test_football_tools_analytics import single

KEY = "sk-test-NEVER-PRINT-0123456789"
DB = "postgresql+psycopg://owner:db-password-NEVER-PRINT@localhost:5432/diski9"
EPL = "English Premier League"  # the synthetic store's name (the real store: Premier League)
LEDGER = "pg:7716135477018523559/diski9"  # the authoritative ledger identity (R5)
ROLE_OK = {"ok": True, "effective_role": "diski9_research", "reason": "ok"}  # R6
# CP9.5-C2a runtime safeguard correction: the preflight authorisation facts (gate A) as the
# authoritative resolver reports them for an active, entitled owner
AUTH_OK = {"ok": True, "reason": "ok", "account_status": "active", "entitled": True,
           "role_ok": True}  # fmt: skip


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
         "LUCY_MONTHLY_BUDGET_USD": "10", "DISKI9_API_FOOTBALL_BASE_URL": c2a.CLOSED_PORT_URL,
         "OPENAI_API_KEY": KEY}  # fmt: skip
    e.update(over)
    return {k: v for k, v in e.items() if v is not None}


def make(store):
    d = dry_run.DryRun(store, clock=lambda: S.NOW,
                       config=BudgetConfig(monthly_ceiling_usd=Decimal("10")))  # fmt: skip
    d.client.api_key = KEY  # the key the provider client holds (scripted; never sent)
    # offline: the C2a policy (lucy.research and the owner role), synthetic decisions
    d.runtime.authorise = SyntheticAuthoriser(feature=c2a.C2A_FEATURE, require_role=c2a.C2A_ROLE)
    return d


def pf(st, d, **over):
    kw = dict(env=env(), store=st, research_repo=d.repo, migration_current="app_0014",
              owner_exists=True, owner_user_id=d.owner.user_id, fixture_id=S.FIX_A,
              approved_reservation_usd="0.775", provider_month_to_date_usd="2.86",
              provider_limit_usd="15", key_source="file",
              git_state={"head": "abc", "clean": True, "runner_committed": True}, now=S.NOW,
              programme_start=S.NOW - timedelta(days=1), research_role=ROLE_OK,
              ledger_identity=LEDGER, research_authorisation=AUTH_OK)  # fmt: skip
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
        "gpt-6.2-sol", False, 12, 20_000, 600.0, "medium", 0)  # fmt: skip
    assert cfg["reservation_usd"] == "0.775000" and "not a maximum provider charge" in cfg[
        "reservation_note"]  # fmt: skip
    assert (cfg["abandon_after_s"], cfg["abandon_grace_s"], cfg["http_read_timeout_s"]) == (
        720, 120, 600.0)  # fmt: skip
    assert cfg["reserved_units"] == {"openai_input": 150_000, "openai_output": 20_000,
                                     "openai_web_search_call": 12}  # fmt: skip
    assert "not an enforceable provider input limit" in cfg["input_allowance_note"]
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


def expected_from(p, **over):
    """What the owner copies from the reviewed preflight (``values_for_run``)."""
    v = p.facts["values_for_run"]
    kw = dict(credential_fingerprint=v["--expected-credential-fingerprint"],
              ledger_identity=v["--expected-ledger-identity"],
              baseline_stamp=v["--expected-baseline-stamp"],
              baseline_fingerprint=v["--expected-baseline-fingerprint"])  # fmt: skip
    kw.update(over)
    return c2a.Expected(**kw)


def run(store, d, tmp_path, **kw):
    p = kw.pop("preflight_result", None) or pf(store, d)
    kw.setdefault("expected", expected_from(p))
    kw.setdefault("probe_ledger", lambda: LEDGER)
    kw.setdefault("probe_role", lambda: ROLE_OK)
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
    # no usage reported: charged the run's sealed Candidate D reservation
    assert Decimal(rep["cost"]["cap_relevant_usd"]) == Decimal("0.775")


# ============================================================ credentials, isolation
def test_credentials_file_reads_only_the_openai_key(tmp_path, monkeypatch):
    monkeypatch.setattr(c2a, "_inside_git_worktree", lambda p: False)
    f = tmp_path / "lucy.env"
    f.write_text(f"DEEPGRAM_API_KEY=other\nexport OPENAI_API_KEY='{KEY}'\n")
    f.chmod(0o600)
    e = {}
    assert c2a.load_openai_key(f, e) == "file" and e == {"OPENAI_API_KEY": KEY}
    e2 = {"OPENAI_API_KEY": "exported-other-project"}  # the file wins over an exported key
    assert c2a.load_openai_key(f, e2) == "file" and e2 == {"OPENAI_API_KEY": KEY}
    e3 = {"OPENAI_API_KEY": "exported"}  # a given but missing file never falls back
    assert c2a.load_openai_key(tmp_path / "missing.env", e3) == "absent" and e3 == {}
    assert c2a.load_openai_key(None, {"OPENAI_API_KEY": "x"}) == "environment"  # only on request
    assert c2a.load_openai_key(None, {}) == "absent"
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


# ================================================= F-C2A refinements (owner-approved)
def test_routing_overrides_refuse(store):
    for var in c2a.PROVIDER_ROUTING_OVERRIDES:
        p = pf(store, make(store), env=env(**{var: "x"}))
        assert not p.ready and (
            "provider routing: OPENAI_BASE_URL, OPENAI_ORG_ID, OPENAI_PROJECT_ID not set"
            in failed(p)
        )


def test_fingerprint_is_short_non_reversible_and_matches_the_client(store, tmp_path):
    fp = c2a.key_fingerprint(KEY)
    assert fp.startswith("sha256:") and len(fp) == 19 and KEY not in fp
    assert c2a.key_fingerprint(None) is None and c2a.key_fingerprint("") is None
    d = make(store)
    p = pf(store, d)
    assert p.facts["credential_fingerprint"] == fp == c2a.client_key_fingerprint(d.runtime.provider)
    names = p.facts["fixture"]
    good = f"{names['home_team']} v {names['away_team']}"
    d.client.api_key = "a-different-key"  # the client holds another project's key
    with pytest.raises(c2a.C2aRefused, match="credential is not the one checked"):
        run(store, d, tmp_path, confirm=good, preflight_result=p)
    del d.client.api_key  # no key visible on the client
    with pytest.raises(c2a.C2aRefused, match="credential is not the one checked"):
        run(store, d, tmp_path, confirm=good, preflight_result=p)
    assert d.client.responses.calls == [] and not (tmp_path / c2a.RUN_LOCK).exists()
    d.client.api_key = KEY
    script(d)
    rep = run(store, d, tmp_path, confirm=good, preflight_result=p)
    assert rep["credential_fingerprint"]["preflight"] == rep["credential_fingerprint"][
        "provider_client"] == fp  # fmt: skip
    assert KEY not in json.dumps(rep)


def test_a_changed_provider_configuration_is_refused(store, tmp_path):
    import dataclasses

    d = make(store)
    p = pf(store, d)
    names = p.facts["fixture"]
    d.runtime.provider.cfg = dataclasses.replace(d.runtime.provider.cfg, max_output_tokens=9000)
    with pytest.raises(c2a.C2aRefused, match="accepted investigation configuration"):
        run(store, d, tmp_path, confirm=f"{names['home_team']} v {names['away_team']}",
            preflight_result=p)  # fmt: skip


def test_complete_deterministic_analytics(store, tmp_path):
    from diski9.screener import goal_model

    d = make(store)
    p = pf(store, d)
    names = p.facts["fixture"]
    script(d)
    rep = run(store, d, tmp_path, confirm=f"{names['home_team']} v {names['away_team']}",
              preflight_result=p)  # fmt: skip
    a = rep["deterministic_analytics"]
    assert a["calculated"] and a["applied"] is False
    assert [r["outcome"] for r in a["outcomes"]] == [
        "home", "draw", "away", "btts_yes", "btts_no", "over", "under"]  # fmt: skip
    g = a["estimated_goals"]
    assert g["home"]["original"] != g["home"]["adjusted"]  # the -0.15 squad effect applied
    adj = goal_model.markets(float(g["home"]["adjusted"]), float(g["away"]["adjusted"]))
    for r in a["outcomes"]:  # fair odds from the full-precision probability, not the rounded one
        assert r["adjusted_probability"] == f"{adj[r['outcome']]:.4f}"
        assert r["adjusted_fair_odds"] == f"{1 / adj[r['outcome']]:.2f}"
    for view in ("original", "adjusted"):
        rc = a["reconciliation"][view]
        assert abs(rc["btts"] - 1) < 1e-6 and abs(rc["over_under_2_5"] - 1) < 1e-6
        assert abs(rc["home_draw_away"] - 1) < 1e-3
    md = (tmp_path / f"c2a-fixture{S.FIX_A}.md").read_text()
    for label in ("Home win", "Draw", "Away win", "BTTS Yes", "BTTS No", "Over 2.5 goals",
                  "Under 2.5 goals", "Original fair odds", "Adjusted fair odds"):  # fmt: skip
        assert label in md, label


def test_fair_odds_handle_zero_and_use_full_precision():
    assert c2a._odds(0.0) is None and c2a._odds(-0.1) is None
    assert c2a._odds(0.33333) == "3.00" and c2a._odds(0.004999) == f"{1 / 0.004999:.2f}"
    assert c2a._odds(1.0) == "1.00"


def test_analytics_not_calculated_without_an_accepted_proposal():
    a = c2a.deterministic_analytics(None)
    assert a == {"calculated": False, "reason": a["reason"]} and "no accepted" in a["reason"]


# ------------------------------------------------------------- cumulative programme
def _row(uid, at, cap, op="research", kind="settlement"):
    return {"user_id": uid, "at": at, "operation": op, "cap_relevant_usd": Decimal(cap),
            "units": {"kind": kind}}  # fmt: skip


def test_programme_spend_is_cumulative_across_months_and_operations(store):
    from datetime import UTC, datetime

    d = make(store)
    uid = d.owner.user_id
    start = datetime(2026, 12, 5, 22, tzinfo=UTC)
    d.repo.ledger += [
        _row(uid, start - timedelta(days=1), "5.00"),             # before the programme
        _row(uid, start + timedelta(days=3), "0.31"),             # December investigation
        _row(uid, datetime(2027, 1, 3, tzinfo=UTC), "0.60"),     # January: no reset
        _row(uid, datetime(2027, 1, 4, tzinfo=UTC), "0.15625", op="lookup", kind="reservation"),
        _row(uid, datetime(2027, 1, 4, tzinfo=UTC), "0.04", op="lookup"),  # excess only
        _row(uid, datetime(2027, 2, 1, tzinfo=UTC), "0.20", op="conversation"),  # C2b
        _row("someone-else", start + timedelta(days=3), "9.00"),  # another owner
    ]  # fmt: skip
    s = c2a.programme_spend(d.repo, uid, start=start)
    assert s["ledger_rows"] == 5 and s["settled_cap_relevant_usd"] == Decimal("1.306250")
    assert s["cumulative_usd"] == Decimal("1.306250") and s["open_reservations"]["count"] == 0
    # revised programme review threshold (owner decision, 8 Dec 2026): US$12
    assert s["review_threshold_usd"] == Decimal("12.00") == c2a.C2_REVIEW_THRESHOLD_USD
    assert s["programme_ceiling_usd"] == Decimal("15.00") == c2a.C2_PROGRAMME_CEILING_USD
    assert s["remaining_to_review_threshold_usd"] == Decimal("12.00") - Decimal("1.306250")
    assert start == c2a.C2_PROGRAMME_START  # fixed in code, not a run option


def test_programme_threshold_refuses_and_counts_overruns_failures_and_open_runs(store, tmp_path):
    d = make(store)
    uid = d.owner.user_id
    t = S.NOW - timedelta(hours=1)
    d.repo.ledger += [
        _row(uid, t, "4.95"),  # includes an overrun in full
        _row(uid, t, "0.60"),
    ]  # failed call: full reservation
    # the application month holds 5.55 (+0.775 stays inside the US$10 ceiling); an earlier
    # month inside the programme brings the programme total to 11.55, which the revised
    # US$12 review threshold refuses (the programme spans months, the ceiling does not)
    d.repo.ledger += [_row(uid, S.NOW - timedelta(days=40), "6.00")]
    start = S.NOW - timedelta(days=60)
    p = pf(store, d, programme_start=start)
    assert p.facts["c2_programme_before"]["cumulative_usd"] == Decimal("11.550000")
    assert not p.ready and "budget: C2 cumulative + reservation within the US$12.00 review " \
        "threshold" in failed(p)  # fmt: skip
    del d.repo.ledger[-2]  # drop the failed call: 4.95 + 6.00 + 0.775 = 11.725 <= 12
    assert pf(store, d, programme_start=start).ready


def test_settled_runs_are_not_counted_twice(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    names = p.facts["fixture"]
    script(d)
    rep = run(store, d, tmp_path, confirm=f"{names['home_team']} v {names['away_team']}",
              preflight_result=p)  # fmt: skip
    after = rep["c2_programme"]["after"]
    assert after["open_reservations"]["count"] == 0  # the reservation was released
    assert Decimal(after["cumulative_usd"]) == Decimal(rep["cost"]["cap_relevant_usd"])
    assert Decimal(rep["c2_programme"]["before"]["cumulative_usd"]) == 0


def test_open_investigations_count_their_reservation(store):
    from datetime import UTC, datetime

    d = make(store)

    class R:
        user_id, status = d.owner.user_id, "running"
        requested_at = datetime(2026, 12, 7, tzinfo=UTC)
        # an R5-era sealed reservation keeps its own 0.60 under Candidate D
        provider = {
            "provider": "openai",
            "reserved_usd": "0.600000",
            "reserved_estimated_usd": "0.480000",
            "safety_factor": "1.25",
            "pricing_version": "e8d3a6d993aa451e",
            "model": "gpt-6.2-sol",
            "reserved_units": {
                "openai_input": 150_000,
                "openai_output": 6000,
                "openai_web_search_call": 12,
            },
        }

    d.repo._rows["r1"] = R()
    s = c2a.programme_spend(d.repo, d.owner.user_id)
    assert s["open_reservations"] == {"count": 1, "usd": Decimal("0.600000")}
    assert s["cumulative_usd"] == Decimal("0.600000")


# ============= R4/R5/R6 and baseline binding to the owner-reviewed preflight (P9-CP95C2A-BIND)
def _good(p):
    return f"{p.facts['fixture']['home_team']} v {p.facts['fixture']['away_team']}"


def _untouched(d, tmp_path):
    """No provider request, no lock, no ledger row: refused before anything was sent."""
    assert d.client.responses.calls == []
    assert not (tmp_path / c2a.RUN_LOCK).exists()
    assert d.repo.ledger == [] and d.repo._rows == {}


BFP = "bfp1:" + "0a" * 32  # a well-formed baseline fingerprint


def test_parse_expected_accepts_exact_values_only():
    fp, stamp = "sha256:0123456789ab", f"1.1|{S.FIX_A}|1.32|0.94"
    e = c2a.parse_expected(fp, LEDGER, stamp, BFP, S.FIX_A)
    assert (e.credential_fingerprint, e.ledger_identity, e.baseline_stamp,
            e.baseline_fingerprint) == (fp, LEDGER, stamp, BFP)  # fmt: skip
    marker = f"1.1|{S.FIX_A}|1.32|0.94|m2026-11-02"  # research.stamp/2 period marker
    assert c2a.parse_expected(fp, LEDGER, marker, BFP, S.FIX_A).baseline_stamp == marker


@pytest.mark.parametrize(("fp", "ledger", "stamp", "msg"), [
    (None, LEDGER, f"1.1|{S.FIX_A}|1.32|0.94", "fingerprint is missing or malformed"),
    ("sha256:0123", LEDGER, f"1.1|{S.FIX_A}|1.32|0.94", "fingerprint is missing or malformed"),
    ("sha256:0123456789AB", LEDGER, f"1.1|{S.FIX_A}|1.32|0.94", "fingerprint"),
    ("0123456789ab", LEDGER, f"1.1|{S.FIX_A}|1.32|0.94", "fingerprint"),
    ("sha256:0123456789ab", None, f"1.1|{S.FIX_A}|1.32|0.94", "ledger-identity"),
    ("sha256:0123456789ab", "diski9", f"1.1|{S.FIX_A}|1.32|0.94", "ledger-identity"),
    ("sha256:0123456789ab", "pg:x/diski9", f"1.1|{S.FIX_A}|1.32|0.94", "ledger-identity"),
    ("sha256:0123456789ab", LEDGER, None, "baseline-stamp is missing"),
    ("sha256:0123456789ab", LEDGER, f"1.1|{S.FIX_A}|1.3|0.94", "baseline-stamp is missing"),
    ("sha256:0123456789ab", LEDGER, "1.1|999|1.32|0.94", "different fixture"),
])  # fmt: skip
def test_parse_expected_fails_closed(fp, ledger, stamp, msg):
    with pytest.raises(c2a.C2aRefused, match=msg) as exc:
        c2a.parse_expected(fp, ledger, stamp, BFP, S.FIX_A)
    assert "0123456789ab" not in str(exc.value) and "7716135477018523559" not in str(exc.value)


@pytest.mark.parametrize("bfp", [
    None, "", "bfp1:", "bfp1:" + "0a" * 31, "bfp1:" + "0A" * 32, "bfp2:" + "0a" * 32,
    "0a" * 32, "sha256:" + "0a" * 32, "bfp1:" + "0a" * 32 + "\n", " bfp1:" + "0a" * 32,
])  # fmt: skip
def test_missing_or_malformed_baseline_fingerprint_fails_closed(bfp):
    with pytest.raises(c2a.C2aRefused, match="baseline-fingerprint is missing or malformed"):
        c2a.parse_expected("sha256:0123456789ab", LEDGER, f"1.1|{S.FIX_A}|1.32|0.94", bfp,
                           S.FIX_A)  # fmt: skip


def test_cli_run_refuses_without_expected_values_before_loading_anything(monkeypatch, capsys):
    monkeypatch.setattr(c2a, "_context", lambda a: pytest.fail("nothing may be loaded"))
    rc = c2a.main(["run", "--owner-user-id", "00000000-0000-0000-0000-000000000001",
                   "--fixture-id", str(S.FIX_A), "--confirm", "A v B",
                   "--approved-reservation-usd", "0.775", "--provider-month-to-date-usd", "0",
                   "--provider-limit-usd", "15"])  # fmt: skip
    assert rc == 2 and "expected-credential-fingerprint" in capsys.readouterr().err


def test_preflight_publishes_the_values_for_the_run(store):
    p = pf(store, make(store))
    assert p.ready, failed(p)
    v = p.facts["values_for_run"]
    assert v == {"--expected-credential-fingerprint": c2a.key_fingerprint(KEY),
                 "--expected-ledger-identity": LEDGER,
                 "--expected-baseline-stamp": p.facts["fixture"]["stamp"],
                 "--expected-baseline-fingerprint": p.facts["fixture"]["baseline_fingerprint"]}  # fmt: skip
    assert c2a.BASELINE_FP_RE.match(v["--expected-baseline-fingerprint"])
    assert p.facts["research_database_role"] == "diski9_research"
    assert KEY not in json.dumps(p.as_dict())


@pytest.mark.parametrize("role", [
    None,  # never verified
    {"ok": False, "effective_role": None, "reason": "the research role could not be assumed"},
    {"ok": False, "effective_role": "diski9", "reason": "not diski9_research (owner fallback)"},
])  # fmt: skip
def test_preflight_fails_without_a_usable_research_role_and_skips_ledger_reads(store, role):
    d = make(store)
    d.repo.usage_summary = lambda *a, **k: pytest.fail("no ledger read without the role")
    p = pf(store, d, research_role=role)
    assert not p.ready
    assert ("research role: transactions run as diski9_research (no owner or superuser "
            "fallback)") in failed(p)  # fmt: skip
    assert "budget: application ledger read" in failed(p)


@pytest.mark.parametrize("identity", [None, "", "diski9", "pg:/diski9"])
def test_preflight_fails_without_a_ledger_identity(store, identity):
    p = pf(store, make(store), ledger_identity=identity)
    assert not p.ready and "ledger: authoritative identity read from the research transaction" in (
        failed(p))  # fmt: skip


def test_run_requires_the_reviewed_values(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    with pytest.raises(c2a.C2aRefused, match="values from the owner-reviewed preflight"):
        run(store, d, tmp_path, confirm=_good(p), preflight_result=p, expected=None)
    _untouched(d, tmp_path)


def test_credential_changed_between_preflight_and_run_is_refused(store, tmp_path):
    d = make(store)
    reviewed = pf(store, d)  # the owner reviews this preflight
    other = "sk-test-OTHER-PROJECT-NEVER-PRINT"
    in_run = pf(store, d, env=env(OPENAI_API_KEY=other))  # the file changed before ``run``
    with pytest.raises(c2a.C2aRefused, match="not the one in the reviewed preflight"):
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=in_run,
            expected=expected_from(reviewed))  # fmt: skip
    d.client.api_key = other  # even if the client holds the new key consistently
    with pytest.raises(c2a.C2aRefused, match="reviewed preflight"):
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=in_run,
            expected=expected_from(reviewed))  # fmt: skip
    _untouched(d, tmp_path)


def test_mismatched_expected_fingerprint_and_client_key_are_refused(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    with pytest.raises(c2a.C2aRefused, match="reviewed preflight"):
        run(store, d, tmp_path, confirm=_good(p), preflight_result=p,
            expected=expected_from(p, credential_fingerprint="sha256:000000000000"))  # fmt: skip
    d.client.api_key = "sk-another"
    with pytest.raises(c2a.C2aRefused, match="credential"):
        run(store, d, tmp_path, confirm=_good(p), preflight_result=p)
    _untouched(d, tmp_path)


def test_database_switching_is_refused(store, tmp_path):
    d = make(store)
    reviewed = pf(store, d)
    switched = "pg:1111111111111111111/diski9"  # same name, another cluster
    in_run = pf(store, d, ledger_identity=switched)
    with pytest.raises(c2a.C2aRefused, match="authoritative ledger"):
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=in_run,
            expected=expected_from(reviewed))  # fmt: skip
    with pytest.raises(c2a.C2aRefused, match="authoritative ledger"):  # switched mid-run
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=reviewed,
            probe_ledger=lambda: switched)  # fmt: skip
    with pytest.raises(c2a.C2aRefused, match="authoritative ledger"):  # unreadable identity
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=reviewed,
            probe_ledger=lambda: None)  # fmt: skip
    _untouched(d, tmp_path)


def test_a_lost_research_role_at_run_time_is_refused(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    for role in ({"ok": False, "effective_role": "diski9", "reason": "owner fallback"},
                 {"ok": False, "effective_role": None, "reason": "role missing"}):  # fmt: skip
        with pytest.raises(c2a.C2aRefused, match="research role"):
            run(store, d, tmp_path, confirm=_good(p), preflight_result=p,
                probe_role=lambda r=role: r)  # fmt: skip
    _untouched(d, tmp_path)


def test_baseline_changed_between_preflight_and_run_is_refused(store, tmp_path, monkeypatch):
    d = make(store)
    reviewed = pf(store, d)
    stamp = reviewed.facts["fixture"]["stamp"]
    recalculated = stamp.rsplit("|", 1)[0] + "|1.99"
    with pytest.raises(c2a.C2aRefused, match="baseline differs from the reviewed"):
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=reviewed,
            expected=expected_from(reviewed, baseline_stamp=recalculated))  # fmt: skip
    real = c2a.fixture_facts

    def changed(st, fid, now):  # a new calculation appears after the in-run preflight
        return real(st, fid, now) | {"stamp": recalculated}

    monkeypatch.setattr(c2a, "fixture_facts", changed)
    with pytest.raises(c2a.C2aRefused, match="no longer matches the reviewed preflight"):
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=reviewed)
    monkeypatch.setattr(c2a, "fixture_facts",
                        lambda st, fid, now: real(st, fid, now) | {"model_params_hash": "x"})  # fmt: skip
    with pytest.raises(c2a.C2aRefused, match="no longer matches"):
        run(store, d, tmp_path, confirm=_good(reviewed), preflight_result=reviewed)
    _untouched(d, tmp_path)


class _Inner:
    def __init__(self, key):
        self.client = type("C", (), {"api_key": key})()
        self.sent = []

    def research(self, request, handle=None):
        self.sent.append(request)
        return "sent"


class _Req:
    def __init__(self, fid, home, away, goals, state="A"):
        self.research_input = {
            "fixture": {"fixture_id": fid, "home_team": home, "away_team": away},
            "baseline": {"state": state,
                         "estimated_goals": {"home": goals[0], "away": goals[1]}},
        }  # fmt: skip


def test_pre_send_guard_checks_request_baseline_and_client_key():
    fx = {"fixture_id": 7, "home_team": "Home", "away_team": "Away"}
    exp = c2a.Expected(c2a.key_fingerprint(KEY), LEDGER, "1.1|7|1.40|0.90", BFP)
    inner = _Inner(KEY)
    g = c2a._PreSendGuard(inner, exp, fx)
    # numerically right (1.4 == 1.40), but without the store the forecast record cannot be
    # re-verified: fail closed
    with pytest.raises(c2a.C2aRefused, match="cannot be re-verified"):
        g.research(_Req(7, "Home", "Away", ("1.4", "0.9")))
    for bad in (_Req(8, "Home", "Away", ("1.4", "0.9")), _Req(7, "Away", "Home", ("1.4", "0.9")),
                _Req(7, "Home", "Away", ("1.41", "0.9")), _Req(7, "Home", "Away", ("1.4", "0.9"),
                                                                 state="B")):  # fmt: skip
        with pytest.raises(c2a.C2aRefused, match="pre-send"):
            g.research(bad)
    inner.client.api_key = "sk-changed"
    with pytest.raises(c2a.C2aRefused, match="credential changed"):
        g.research(_Req(7, "Home", "Away", ("1.4", "0.9")))
    assert inner.sent == []  # nothing was sent


def test_successful_run_reports_every_binding(store, tmp_path):
    d = make(store)
    p = pf(store, d)
    script(d)
    rep = run(store, d, tmp_path, confirm=_good(p), preflight_result=p)
    assert len(d.client.responses.calls) == 1
    b = rep["bindings"]
    fp = c2a.key_fingerprint(KEY)
    assert b["credential_fingerprint"] == {"expected": fp, "in_run_preflight": fp,
                                           "provider_client": fp}  # fmt: skip
    assert b["ledger_identity"] == {"expected": LEDGER, "before": LEDGER, "after": LEDGER}
    assert b["baseline_stamp"]["sealed"] == p.facts["fixture"]["stamp"]
    assert b["baseline_stamp"]["sealed_matches"] and b["research_role"] == "diski9_research"
    assert "not the OpenAI project identity" in b["note"]
    assert "NEVER-PRINT" not in json.dumps(rep)
    assert (tmp_path / c2a.RUN_LOCK).exists()  # the single-investigation lock is unchanged


class _Conn:
    def __init__(self, row):
        self.row = row

    def execute(self, *a, **k):
        row = self.row
        return type("R", (), {"one": lambda s: row, "scalar": lambda s: 0})()


class _Repo:
    def __init__(self, row, db_role="diski9_research", fail=False):
        self.db_role, self.row, self.fail = db_role, row, fail

    def _tx(self):
        import contextlib

        @contextlib.contextmanager
        def cm():
            if self.fail:
                raise RuntimeError("permission denied to set role")
            yield _Conn(self.row)

        return cm()


UID = "11111111-1111-1111-1111-111111111111"


@pytest.mark.parametrize(("repo", "ok", "why"), [
    (_Repo(("diski9_research", False, False, True, True, True, UID)), True, "ok"),
    (_Repo(("diski9_research", False, False, True, True, True, UID), db_role=None), False,
     "not bound to diski9_research"),  # the connecting owner, no SET ROLE
    (_Repo(("diski9", True, True, True, True, True, UID)), False,
     "does not run as diski9_research"),  # owner or superuser fallback
    (_Repo(("diski9_research", False, True, True, True, True, UID)), False,
     "superuser or bypasses"),
    (_Repo(("diski9_research", False, False, True, False, True, UID)), False, "lacks"),
    (_Repo(("diski9_research", False, False, True, True, True, "someone-else")), False,
     "owner setting"),
    (_Repo(None, fail=True), False, "could not be assumed or used (RuntimeError)"),
])  # fmt: skip
def test_research_role_probe(repo, ok, why):
    r = c2a.research_role_probe(repo, UID)
    assert r["ok"] is ok and why in r["reason"]


def test_ledger_identity_comes_from_the_research_transaction():
    assert c2a.ledger_identity_of(_Repo((7716135477018523559, "diski9_phase9"))) == (
        "pg:7716135477018523559/diski9_phase9")  # fmt: skip
    assert c2a.ledger_identity_of(_Repo(None, fail=True)) is None
