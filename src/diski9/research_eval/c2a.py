"""CP9.5-C2a single-investigation runner: preflight, candidates and one live run.

Owner-operated on the owner's own computer (P9-CP95C2A-PREP). It drives the
**production** research path (``research_service.investigate`` with the production
``OpenAIResponsesProvider``, the ``PostgresResearchRepository`` and its usage ledger)
and writes a review report. It adds no table, provider integration or setting.

Commands (``python -m diski9.research_eval.c2a <command>``):

* ``preflight``: read-only readiness report. No provider request, no network call, no
  database write, no ledger row, no change to application state.
* ``candidates``: upcoming State A fixtures in a named competition (default Premier
  League) from the read-only football store, with their Goal Model baselines. No prices.
* ``owners``: application users (id and username) for choosing the owner identity.
* ``run``: exactly one investigation of one explicitly confirmed fixture, after the full
  preflight passes, then a report. Never retried, never repeated: a lock file in the
  output directory refuses any second run until the owner removes it deliberately.

Safeguards:

* The provider configuration is the accepted ``INVESTIGATION`` setting (``gpt-6.2-sol``,
  Standard tier, ``store=false``, default reasoning, strict structured output, 12
  searches, 6,000 output tokens, 180 s, medium search context, ``max_retries=0``). The
  runner cannot change it.
* The ledger is the application research ledger in the database named by
  ``DISKI9_APP_DATABASE_URL``. A test environment or a ``*_test`` database is refused, so
  a disposable ledger is never silently used.
* The monthly application ceiling must be set explicitly (``LUCY_MONTHLY_BUDGET_USD``);
  the built-in US$50 default is never used implicitly. The owner also states the
  provider-side position (month-to-date spend and the project limit from the provider
  dashboard), which the runner records and checks; it never treats an empty
  application ledger as evidence of available provider budget.
* The key is read from the environment or one explicit credentials file (``0600``,
  outside any Git worktree); only ``OPENAI_API_KEY`` is read and it is never printed,
  logged or written to the report.
* API-Football is unreachable for the process: its key is removed from the process
  environment and its base URL points at a closed local port. The research path uses
  only the read-only football store.
* Nothing is applied to Your View, selections or portfolios; no market comparison is
  produced (a post-seal comparison stays a separate, later step).

Report bases are kept distinct: provider-reported usage, locally measured values,
derived values and application cost estimates (never invoices). Unavailable telemetry is
reported as unavailable. Hidden reasoning content is never requested or stored; only
the provider-reported reasoning token count appears.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

REPORT_SCHEMA = "c2a.investigation_report/1"
RUN_LOCK = "c2a-single-run.lock"
MIN_MIGRATION = "app_0013"
CLOSED_PORT_URL = "http://127.0.0.1:9/"
DEFAULT_CREDENTIALS = Path("~/.config/diski9/lucy-spike.env").expanduser()
TRUTHY = ("1", "true", "yes")
# SDK settings that could silently redirect requests or bill another organisation/project
PROVIDER_ROUTING_OVERRIDES = ("OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID")

# Owner-approved cumulative C2 programme controls (P9-CP95C2A-BUDGET, 6 Dec 2026), across
# C2a and C2b and across calendar months. The start is fixed in code (00:00 SAST on the
# approval date), so it can only change through a reviewed commit, never by a run option.
C2_PROGRAMME_START = datetime(2026, 12, 5, 22, 0, tzinfo=UTC)
C2_REVIEW_THRESHOLD_USD = Decimal("8.00")
C2_PROGRAMME_CEILING_USD = Decimal("10.00")


class C2aRefused(RuntimeError):
    """A refusal before any provider request (message names conditions, never values)."""


# ------------------------------------------------------------------ process isolation
def isolate_process_environment(env=None) -> None:
    """No API-Football from this process: drop the key, point the base URL nowhere."""
    env = os.environ if env is None else env
    for k in [k for k in env if "API_FOOTBALL" in k.upper() and k.upper().endswith("KEY")]:
        del env[k]
    env["DISKI9_API_FOOTBALL_BASE_URL"] = CLOSED_PORT_URL


def _inside_git_worktree(path: Path) -> bool:
    probe = path.parent
    while not probe.exists():
        probe = probe.parent
    try:
        r = subprocess.run(["git", "-C", str(probe), "rev-parse", "--is-inside-work-tree"],
                           capture_output=True, text=True, timeout=5)  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


def load_openai_key(path: Path | None, env=None) -> str:
    """Make ``OPENAI_API_KEY`` available to this process only; returns where it came from
    (``file``, ``environment`` or ``absent``). Reads only that one key from the file.

    When a credentials file is given it is the **only** source: its key replaces any
    already-exported ``OPENAI_API_KEY`` for this process, and a missing file or key is
    ``absent`` (never a silent fallback to the environment). The exported key is used
    only when no file is given (``--credentials-file ''``)."""
    env = os.environ if env is None else env
    if path is None:
        return "environment" if env.get("OPENAI_API_KEY") else "absent"
    env.pop("OPENAI_API_KEY", None)  # the file decides; no exported key survives
    if not path.exists():
        return "absent"
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise C2aRefused(f"credentials file {path} must be readable by its owner only (0600)")
    if _inside_git_worktree(path):
        raise C2aRefused(f"credentials file {path} must not be inside a Git worktree")
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].strip()
        if line.startswith("OPENAI_API_KEY="):
            value = line.split("=", 1)[1].strip().strip("'\"")
            if value:
                env["OPENAI_API_KEY"] = value
                return "file"
    return "absent"


def key_fingerprint(key: str | None) -> str | None:
    """A short, non-reversible identifier of a credential (12 hex characters of its
    SHA-256): confirms that two steps used the same key; it does not identify or verify
    the provider project that owns it."""
    if not key:
        return None
    return "sha256:" + hashlib.sha256(key.encode()).hexdigest()[:12]


def client_key_fingerprint(provider) -> str | None:
    """The fingerprint of the key actually held by the provider's client."""
    return key_fingerprint(getattr(getattr(provider, "client", None), "api_key", None))


# ------------------------------------------------------------------------- checks
@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Preflight:
    checks: list[Check] = field(default_factory=list)
    facts: dict = field(default_factory=dict)

    def add(self, name, ok, detail=""):
        self.checks.append(Check(name, bool(ok), detail))

    @property
    def ready(self) -> bool:
        return all(c.ok for c in self.checks)

    def as_dict(self) -> dict:
        return {"ready": self.ready, "checks": [c.__dict__ for c in self.checks],
                "facts": _plain(self.facts)}  # fmt: skip


def _plain(x):
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, datetime):
        return x.isoformat()
    return x


def _decimal(v) -> Decimal | None:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return d if d.is_finite() and d >= 0 else None


def research_configuration() -> dict:
    """The effective, fixed investigation configuration and versions (no secrets)."""
    from diski9.match_research import lifecycle, policy

    FINDINGS_SCHEMA = policy.FINDINGS_SCHEMA
    from diski9.research_providers import openai_responses as oa
    from diski9.research_providers import pricing

    s = oa.INVESTIGATION
    est, reserved = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
    return {
        "provider": "openai",
        "api": "Responses API",
        "model": s.model,
        "service_tier": "standard",
        "store": False,
        "reasoning_effort": s.reasoning_effort or "model default",
        "structured_output": "strict json_schema",
        "max_tool_calls": s.max_tool_calls,
        "max_output_tokens": s.max_output_tokens,
        "deadline_s": s.deadline_s,
        "search_context_size": s.search_context_size,
        "client_max_retries": 0,
        "methodology_versions": {st: lifecycle.methodology_version(st) for st in "ABC"},
        "policy_version": policy.POLICY_VERSION,
        "findings_contract": FINDINGS_SCHEMA,
        "pricing_version": pricing.PRICING_VERSION,
        "safety_factor": str(pricing.SAFETY_FACTOR),
        "reservation_estimated_usd": est,
        "reservation_usd": reserved,
        "reservation_note": "a conservative budget reservation, not a guaranteed maximum "
        "cost: hosted search input is not capped by the provider",
    }


def programme_spend(repo, user_id: str, *, start: datetime = C2_PROGRAMME_START) -> dict:
    """Cumulative C2 programme expenditure for one owner since ``start``, from the
    existing ledger and running rows (no table). Conservative by design:

    * every ledger row of the owner since the start counts, whatever its operation
      (research and fact-checks, and any C2b ``conversation`` rows), so evaluation and
      non-evaluation spend in this ledger are not told apart: both count;
    * cap-relevant amounts are used: reported usage in full (overruns included), failed,
      timed-out and cancelled calls without usage and abandoned runs at the full
      reservation, unsent requests at zero, fact-check pre-charges plus only their excess;
    * open investigations add their reservation; once settled, a run is no longer
      running and only its settlement row counts, so nothing is counted twice.

    Spending outside this ledger (the spike ledger, other databases or projects) is not
    visible here; the owner's provider-dashboard figures cover that separately."""
    from diski9.match_research import budget

    if hasattr(repo, "ledger"):  # offline repository
        rows = [r for r in repo.ledger if str(r["user_id"]) == str(user_id) and r["at"] >= start]
        running = [r.provider for r in repo._rows.values()
                   if str(r.user_id) == str(user_id) and r.status == "running"
                   and r.requested_at >= start]  # fmt: skip
        settled = sum((Decimal(r["cap_relevant_usd"]) for r in rows), Decimal(0))
        count = len(rows)
    else:
        from sqlalchemy import text

        with repo._tx() as conn:
            settled, count = conn.execute(text(
                "SELECT coalesce(sum(cap_relevant_usd), 0), count(*) FROM "
                "match_research.usage_ledger WHERE user_id = :u AND at >= :s"),
                {"u": str(user_id), "s": start}).one()  # fmt: skip
            running = [p for (p,) in conn.execute(text(
                "SELECT provider FROM match_research.runs WHERE user_id = :u AND "
                "status = 'running' AND requested_at >= :s"),
                {"u": str(user_id), "s": start})]  # fmt: skip
        settled = Decimal(settled)
    open_res = sum((budget.legacy_reserved(p, Decimal("0.6")) for p in running), Decimal(0))
    cumulative = budget.q6(settled + open_res)
    return {
        "programme_start": start,
        "settled_cap_relevant_usd": budget.q6(settled),
        "ledger_rows": count,
        "open_reservations": {"count": len(running), "usd": budget.q6(open_res)},
        "cumulative_usd": cumulative,
        "review_threshold_usd": C2_REVIEW_THRESHOLD_USD,
        "programme_ceiling_usd": C2_PROGRAMME_CEILING_USD,
        "remaining_to_review_threshold_usd": C2_REVIEW_THRESHOLD_USD - cumulative,
        "basis": "all of this owner's ledger rows since the programme start (conservative), "
        "cap-relevant estimates, plus open reservations; not invoices",
    }


def check_ledger_database(url: str | None, environment: str | None) -> tuple[bool, str]:
    """The authoritative application ledger, never a disposable test database."""
    if not url:
        return False, "DISKI9_APP_DATABASE_URL is not set"
    from sqlalchemy.engine import make_url

    try:
        u = make_url(url)
    except Exception:  # noqa: BLE001 - never echo the URL (it may hold a password)
        return False, "DISKI9_APP_DATABASE_URL is not a valid database URL"
    where = f"{u.host or 'local socket'}:{u.port or 5432}/{u.database}"
    if (environment or "").lower() == "test":
        return False, f"{where}: DISKI9_APP_ENVIRONMENT=test (a disposable ledger)"
    if (u.database or "").endswith("_test"):
        return False, f"{where}: a *_test database is a disposable ledger"
    return True, where


def preflight(
    *,
    env,
    store=None,
    research_repo=None,
    migration_current=None,
    owner_exists=None,
    owner_user_id: str | None,
    fixture_id: int | None = None,
    approved_reservation_usd=None,
    provider_month_to_date_usd=None,
    provider_limit_usd=None,
    key_source: str = "absent",
    git_state: dict | None = None,
    now: datetime | None = None,
    programme_start: datetime | None = None,
) -> Preflight:
    """Readiness without any provider request or write. Dependencies are passed in so
    the same logic runs against the owner's databases or offline test doubles."""
    from diski9.match_research.budget import BudgetConfig
    from diski9.research_service.settings import TrustedOwner

    p = Preflight()
    cfg = research_configuration()
    p.facts["configuration"] = cfg
    now = now or datetime.now(UTC)

    if git_state is not None:
        p.facts["code"] = git_state
        p.add("code: working tree clean", git_state.get("clean"), git_state.get("head", ""))
        p.add("code: C2a runner present at HEAD", git_state.get("runner_committed"))

    ok, where = check_ledger_database(env.get("DISKI9_APP_DATABASE_URL"),
                                      env.get("DISKI9_APP_ENVIRONMENT"))  # fmt: skip
    p.add("ledger: authoritative application database", ok, where)
    rev = migration_current
    p.add("ledger: migrated to at least app_0013", bool(rev) and str(rev) >= MIN_MIGRATION,
          f"current revision {rev or 'unknown'}")  # fmt: skip

    p.add("store: DISKI9_DATABASE_URL set", bool(env.get("DISKI9_DATABASE_URL")))
    p.add("store: opened read-only", store is not None)

    owner = None
    with contextlib.suppress(ValueError, TypeError):
        owner = TrustedOwner(owner_user_id, established_by="research_session")
    p.add("owner: valid user id", owner is not None)
    p.add("owner: exists in the application database", bool(owner_exists))

    p.add("credential: OPENAI_API_KEY available (value not shown)", key_source != "absent",
          key_source)  # fmt: skip
    p.facts["credential_fingerprint"] = key_fingerprint(env.get("OPENAI_API_KEY"))
    routing = [k for k in PROVIDER_ROUTING_OVERRIDES if env.get(k)]
    p.add("provider routing: OPENAI_BASE_URL, OPENAI_ORG_ID, OPENAI_PROJECT_ID not set",
          not routing, ", ".join(routing) or "none set")  # fmt: skip
    p.add("research enabled: LUCY_RESEARCH_ENABLED",
          (env.get("LUCY_RESEARCH_ENABLED") or "").strip().lower() in TRUTHY)  # fmt: skip
    p.add("API-Football unreachable from this process",
          env.get("DISKI9_API_FOOTBALL_BASE_URL") == CLOSED_PORT_URL
          and not any("API_FOOTBALL" in k.upper() and k.upper().endswith("KEY")
                      for k in env))  # fmt: skip

    ceiling_raw = env.get("LUCY_MONTHLY_BUDGET_USD")
    ceiling = _decimal(ceiling_raw)
    p.add("budget: LUCY_MONTHLY_BUDGET_USD set explicitly (no implicit US$50 default)",
          ceiling is not None and ceiling > 0,
          f"{ceiling} USD" if ceiling else "not set")  # fmt: skip
    approved = _decimal(approved_reservation_usd)
    p.add("budget: owner-approved amount covers the reservation",
          approved is not None and approved >= cfg["reservation_usd"],
          f"approved {approved}, reservation {cfg['reservation_usd']}")  # fmt: skip
    mtd, limit = _decimal(provider_month_to_date_usd), _decimal(provider_limit_usd)
    p.facts["provider_position_stated_by_owner"] = {
        "month_to_date_usd": mtd, "project_limit_usd": limit,
        "basis": "read by the owner from the provider dashboard; not verified by the runner",
    }  # fmt: skip
    p.add("budget: provider month-to-date + reservation within the stated project limit",
          mtd is not None and limit is not None and mtd + cfg["reservation_usd"] <= limit,
          f"{mtd} + {cfg['reservation_usd']} <= {limit}")  # fmt: skip

    if research_repo is not None and owner is not None and ceiling is not None:
        summary = research_repo.usage_summary(
            now, BudgetConfig(monthly_ceiling_usd=ceiling), user_id=owner.user_id
        )
        p.facts["application_ledger_before"] = summary
        committed = Decimal(summary["committed_usd"])
        p.add("budget: application month-to-date + reservation within the ceiling",
              committed + cfg["reservation_usd"] <= ceiling,
              f"{committed} + {cfg['reservation_usd']} <= {ceiling}")  # fmt: skip
        p.add("budget: no open investigation", summary["open_investigation_reservations"]
              ["count"] == 0)  # fmt: skip
        prog = programme_spend(research_repo, owner.user_id,
                               start=programme_start or C2_PROGRAMME_START)  # fmt: skip
        p.facts["c2_programme_before"] = prog
        nxt = prog["cumulative_usd"] + cfg["reservation_usd"]
        p.add("budget: C2 cumulative + reservation within the US$8 review threshold",
              nxt <= C2_REVIEW_THRESHOLD_USD,
              f"{prog['cumulative_usd']} + {cfg['reservation_usd']} <= "
              f"{C2_REVIEW_THRESHOLD_USD}")  # fmt: skip
        p.add(
            "budget: C2 cumulative + reservation within the US$10 programme ceiling",
            nxt <= C2_PROGRAMME_CEILING_USD,
        )
    else:
        p.add("budget: application ledger read", False, "ledger, owner or ceiling unavailable")

    if fixture_id is not None and store is not None:
        fx = fixture_facts(store, fixture_id, now)
        p.facts["fixture"] = fx
        p.add("fixture: State A with a valid Goal Model baseline", fx.get("state") == "A",
              fx.get("unavailable_reason") or fx.get("state") or "")  # fmt: skip
        p.add("fixture: kickoff not passed", fx.get("kickoff_in_future"))
    return p


def fixture_facts(store, fixture_id: int, now: datetime) -> dict:
    from diski9.football_tools.research_input import prepare_research

    res, ctx = prepare_research(store, fixture_id)
    if ctx is None:
        return {"fixture_id": fixture_id, "state": None, "unavailable_reason": res.reason}
    b = ctx.baseline
    return {
        "fixture_id": fixture_id,
        "home_team": ctx.home_team,
        "away_team": ctx.away_team,
        "kickoff": ctx.kickoff_at,
        "kickoff_in_future": ctx.kickoff_at > now,
        "state": b.state,
        "baseline_label": b.label,
        "estimated_goals": {k: str(v) for k, v in (b.estimated_goals or {}).items()},
        "goal_model_version": b.model_version,
        "model_params_hash": b.model_params_hash,
        "stamp": b.stamp,
    }


def candidates(store, competition: str = "Premier League", now: datetime | None = None):
    """Upcoming State A fixtures of one competition (exact name), soonest first."""
    from diski9.research_eval.survey import survey

    now = now or store.now()
    rows = [r for r in survey(store) if r["state"] == "A" and r["competition"] == competition]
    out = [fixture_facts(store, r["fixture_id"], now) | {"competition": competition}
           for r in sorted(rows, key=lambda r: r["kickoff"])]  # fmt: skip
    return [r for r in out if r.get("kickoff_in_future")]


# --------------------------------------------------------------------------- run
def _acquire_run_lock(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = out_dir / RUN_LOCK
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise C2aRefused(
            f"{lock} exists: one authorised investigation has already been started from this "
            "directory. Remove it only after the owner authorises another investigation."
        ) from None
    with os.fdopen(fd, "w") as f:
        f.write(datetime.now(UTC).isoformat() + "\n")
    return lock


def _ledger_rows(repo, run_id: str) -> list[dict]:
    if hasattr(repo, "ledger"):  # offline repository
        return [dict(r) for r in repo.ledger if r.get("run_id") == run_id]
    from sqlalchemy import text

    with repo._tx() as conn:  # read-only query in the repository's own transaction
        return [dict(r) for r in conn.execute(
            text("SELECT * FROM match_research.usage_ledger WHERE run_id = :r ORDER BY id"),
            {"r": run_id}).mappings()]  # fmt: skip


def run_one(*, runtime, owner, fixture_id: int, confirm: str, preflight_result: Preflight,
            out_dir: Path, clock=time.monotonic) -> dict:  # fmt: skip
    """Exactly one investigation. Refuses unless the preflight is ready and ``confirm``
    names the fixture as ``Home v Away``; never retries; always writes a report."""
    from diski9.match_research.budget import BudgetConfig
    from diski9.research_service.investigate import investigate

    if not preflight_result.ready:
        failed = [c.name for c in preflight_result.checks if not c.ok]
        raise C2aRefused("preflight not ready: " + "; ".join(failed))
    fx = preflight_result.facts.get("fixture") or {}
    expected = f"{fx.get('home_team')} v {fx.get('away_team')}"
    if fx.get("fixture_id") != fixture_id or confirm.strip() != expected:
        raise C2aRefused(f"confirmation must be exactly {expected!r} for fixture {fixture_id}")
    from diski9.research_providers.openai_responses import INVESTIGATION

    if (getattr(runtime.provider, "model", None) != preflight_result.facts["configuration"][
        "model"] or getattr(runtime.provider, "cfg", None) != INVESTIGATION):  # fmt: skip
        raise C2aRefused("the provider is not the accepted investigation configuration")
    used = client_key_fingerprint(runtime.provider)
    if used is None or used != preflight_result.facts.get("credential_fingerprint"):
        raise C2aRefused("the provider client's credential is not the one checked in preflight")
    ceiling = Decimal(preflight_result.facts["application_ledger_before"]["ceiling_usd"])
    if runtime.config.monthly_ceiling_usd != ceiling:
        raise C2aRefused("the runtime ceiling differs from the preflight ceiling")
    _acquire_run_lock(out_dir)
    repo = runtime.repo_for(owner)
    started_at = datetime.now(UTC)
    t0 = clock()
    error = None
    try:
        result = investigate(runtime, owner=owner, fixture_id=fixture_id, origin="text")
    except Exception as exc:  # noqa: BLE001 - reported, never retried
        result, error = None, type(exc).__name__
    elapsed = clock() - t0
    after = repo.usage_summary(runtime.clock(), BudgetConfig(monthly_ceiling_usd=ceiling),
                               user_id=owner.user_id)  # fmt: skip
    rows = _ledger_rows(repo, result.run.id) if result and result.run else []
    start = preflight_result.facts["c2_programme_before"]["programme_start"]
    prog = programme_spend(repo, owner.user_id, start=start)
    report = build_report(preflight_result, result, error, elapsed, started_at, after, rows,
                          programme_after=prog, credential_fingerprint=used)  # fmt: skip
    write_report(report, result, out_dir)
    return report


def _odds(p: float) -> str | None:
    return f"{1 / p:.2f}" if p > 0 else None  # from the full-precision probability


MARKETS = (("home", "Home win"), ("draw", "Draw"), ("away", "Away win"),
           ("btts_yes", "BTTS Yes"), ("btts_no", "BTTS No"),
           ("over", "Over 2.5 goals"), ("under", "Under 2.5 goals"))  # fmt: skip


def deterministic_analytics(run) -> dict:
    """Original and adjusted estimated goals, probabilities and fair odds for all seven
    outcomes, from the trusted deterministic calculation (``calculation.preview``: the
    sealed baseline and the Goal Model). Only for an accepted State A/B proposal."""
    from diski9.match_research import calculation
    from diski9.match_research.contracts import parse_proposal

    rec = run.record if run is not None else None
    if not rec or rec.get("outcome_kind") != "proposal_accepted" or not rec.get("proposal"):
        reason = "no accepted numerical proposal (failed, rejected or State C)"
        return {"calculated": False, "reason": reason}
    pv = calculation.preview(run.context.baseline, parse_proposal(rec["proposal"]).values())
    base, adj = pv.baseline_probabilities, pv.probabilities
    rows = [{"outcome": k, "label": label,
             "original_probability": f"{base[k]:.4f}", "adjusted_probability": f"{adj[k]:.4f}",
             "original_fair_odds": _odds(base[k]), "adjusted_fair_odds": _odds(adj[k])}
            for k, label in MARKETS if k in base and k in adj]  # fmt: skip

    def sums(pr):
        return {"home_draw_away": round(pr["home"] + pr["draw"] + pr["away"], 6),
                "btts": round(pr["btts_yes"] + pr["btts_no"], 6),
                "over_under_2_5": round(pr["over"] + pr["under"], 6)}  # fmt: skip

    return {
        "calculated": True,
        "source": "match_research.calculation.preview (sealed baseline + Goal Model)",
        "estimated_goals": {
            s: {
                "original": str(sp.base),
                "adjusted": str(sp.final),
                "context": str(sp.context),
                "categories": str(sp.categories),
            }
            for s, sp in pv.sides.items()
        },  # fmt: skip
        "outcomes": rows,
        "reconciliation": {"original": sums(base), "adjusted": sums(adj)},
        "fair_odds_basis": "1 / probability at full precision, shown to 2 decimals; none at 0",
        "applied": False,
    }


def build_report(pf: Preflight, result, error, elapsed_s, started_at, after, ledger_rows,
                 *, programme_after=None, credential_fingerprint=None):  # fmt: skip
    run = result.run if result is not None else None
    rec = run.record if run is not None else None
    tel = result.telemetry if result is not None else None
    before = pf.facts.get("application_ledger_before") or {}
    settlement = next((r for r in ledger_rows
                       if (r.get("units") or {}).get("kind") == "settlement"), None)  # fmt: skip
    units = (settlement or {}).get("units") or {}
    out = {
        "schema": REPORT_SCHEMA,
        "started_at": started_at,
        "fixture": pf.facts.get("fixture"),
        "configuration": pf.facts.get("configuration"),
        "code": pf.facts.get("code"),
        "outcome": {
            "service_status": result.status if result is not None else "exception",
            "reason": result.reason if result is not None else error,
            "worker_status": result.worker_status if result is not None else None,
            "run_id": run.id if run is not None else None,
            "run_status": rec.get("status") if rec else None,
            "outcome_kind": rec.get("outcome_kind") if rec else None,
            "sealed": bool(run is not None and run.sealed),
            "record_hash": run.record_hash if run is not None else None,
            "validation_reasons": [r["code"] for r in (rec or {}).get("reasons", [])],
            "validation_warnings": [f["code"] for f in (rec or {}).get("flags", [])],
            "failure": (rec or {}).get("failure"),
        },
        "telemetry": {
            "provider_reported": (tel or {}).get("provider_reported"),
            "completion": (tel or {}).get("completion"),
            "measured_by_provider_adapter": (tel or {}).get("measured"),
            "derived": (tel or {}).get("derived"),
            "estimated": (tel or {}).get("estimated"),
            "unavailable": (tel or {}).get("unavailable") if tel else ["all provider telemetry"],
            "measured_locally": {
                "elapsed_s": round(elapsed_s, 3),
                "basis": "monotonic clock around the single service call, "
                "including reservation and sealing",
            },  # fmt: skip
            "observed_timing": (rec or {}).get("timing"),
        },
        "cost": {
            "basis": "application estimates priced from the versioned table; not invoices",
            "reservation_usd": (pf.facts.get("configuration") or {}).get("reservation_usd"),
            "charge_basis": units.get("charge_basis"),
            "estimated_provider_usd": settlement.get("estimated_usd") if settlement else None,
            "cap_relevant_usd": settlement.get("cap_relevant_usd") if settlement else None,
            "exceeded_reservation": units.get("exceeded_reservation"),
            "ledger_rows": len(ledger_rows),
        },
        "budget": {
            "application_ceiling_usd": after.get("ceiling_usd"),
            "committed_before_usd": before.get("committed_usd"),
            "committed_after_usd": after.get("committed_usd"),
            "ledger_movement_usd": (
                Decimal(str(after.get("committed_usd", 0)))
                - Decimal(str(before.get("committed_usd", 0)))
            ),  # fmt: skip
            "remaining_application_headroom_usd": after.get("headroom_usd"),
            "provider_position_stated_by_owner": pf.facts.get("provider_position_stated_by_owner"),
        },
        "c2_programme": {
            "before": pf.facts.get("c2_programme_before"),
            "after": programme_after,
        },  # fmt: skip
        "credential_fingerprint": {
            "preflight": pf.facts.get("credential_fingerprint"),
            "provider_client": credential_fingerprint,
            "note": "confirms the same key was checked and used; not verified project ownership",
        },
        "deterministic_analytics": deterministic_analytics(run),
        "privacy": "no reasoning content, credentials or database URLs are recorded",
    }
    return _plain(out)


def write_report(report: dict, result, out_dir: Path) -> tuple[Path, Path]:
    from diski9.research_eval import report as report_md

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"c2a-fixture{(report.get('fixture') or {}).get('fixture_id')}"
    jpath, mpath = out_dir / f"{stem}.json", out_dir / f"{stem}.md"
    full = dict(report)
    run = result.run if result is not None else None
    if run is not None and run.record is not None:
        full["sealed_record"] = run.record  # the complete permitted research output
    jpath.write_text(json.dumps(full, indent=1, sort_keys=True, default=str))
    md = ["# CP9.5-C2a first live investigation: calibration report", "",
          "Provider-reported, locally measured, derived and estimated values are labelled. "
          "Costs are application estimates, not invoices.", "",
          "```json", json.dumps({k: report[k] for k in ("outcome", "telemetry", "cost", "budget",
                                                          "c2_programme",
                                                          "credential_fingerprint")},
                                indent=1, default=str),
          "```", ""]  # fmt: skip
    md += _analytics_md(report["deterministic_analytics"])
    if run is not None and run.record is not None:
        md.append(report_md.render(run, title="Research output (sealed record)"))
    else:
        md.append("No research record was produced; see the outcome above.")
    mpath.write_text("\n".join(md))
    return jpath, mpath


def _analytics_md(a: dict) -> list[str]:
    out = ["## Deterministic analytics (original vs adjusted; nothing applied)", ""]
    if not a.get("calculated"):
        return out + [f"Not calculated: {a.get('reason')}.", ""]
    for side, g in a["estimated_goals"].items():
        out.append(f"- **{side} estimated goals:** {g['original']} -> **{g['adjusted']}** "
                   f"(context {g['context']}, categories {g['categories']})")  # fmt: skip
    out += ["", "| Outcome | Original probability | Adjusted probability | Original fair odds "
            "| Adjusted fair odds |", "|---|---|---|---|---|"]  # fmt: skip
    for r in a["outcomes"]:
        out.append(f"| {r['label']} | {float(r['original_probability']):.2%} | "
                   f"{float(r['adjusted_probability']):.2%} | {r['original_fair_odds'] or '-'} "
                   f"| {r['adjusted_fair_odds'] or '-'} |")  # fmt: skip
    rc = a["reconciliation"]
    out += ["", f"Reconciliation (sums): original {rc['original']}; adjusted {rc['adjusted']}. "
            f"{a['fair_odds_basis']}.", ""]  # fmt: skip
    return out


# --------------------------------------------------------------------------- CLI
def _git_state(repo_root: Path) -> dict:
    def git(*a):
        r = subprocess.run(["git", "-C", str(repo_root), *a], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""

    return {
        "head": git("rev-parse", "HEAD"),
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "clean": git("status", "--porcelain", "--untracked-files=no") == "",
        "runner_committed": bool(git("ls-files", "src/diski9/research_eval/c2a.py")),
    }


def _context(args):
    """Real dependencies on the owner's machine (read-only until ``run``)."""
    from sqlalchemy import text

    from diski9.backend.db import BackendDatabaseSettings, make_app_engine, migrate
    from diski9.backend.repositories.match_research import PostgresResearchRepository
    from diski9.football_tools.store import FootballStore

    isolate_process_environment()
    key_source = load_openai_key(Path(args.credentials_file).expanduser()
                                 if args.credentials_file else None)  # fmt: skip
    store = FootballStore() if os.environ.get("DISKI9_DATABASE_URL") else None
    ok, _ = check_ledger_database(os.environ.get("DISKI9_APP_DATABASE_URL"),
                                  os.environ.get("DISKI9_APP_ENVIRONMENT"))  # fmt: skip
    engine = rev = owner_exists = repo = None
    role = None
    if ok:
        engine = make_app_engine(BackendDatabaseSettings())
        rev = migrate.current(os.environ["DISKI9_APP_DATABASE_URL"])
        with engine.connect() as conn:
            has_role = conn.execute(text(
                "SELECT has_table_privilege('diski9_research', 'match_research.runs', 'INSERT') "
                "FROM pg_roles WHERE rolname = 'diski9_research'")).scalar()  # fmt: skip
            if getattr(args, "owner_user_id", None):
                owner_exists = conn.execute(text("SELECT count(*) FROM app.users WHERE "
                                                 "id::text = :u"), {"u": args.owner_user_id}
                                            ).scalar() == 1  # fmt: skip
        role = "diski9_research" if has_role else None
        if getattr(args, "owner_user_id", None) and owner_exists:
            repo = PostgresResearchRepository(engine, user_id=args.owner_user_id, db_role=role)
    return {"store": store, "engine": engine, "rev": rev, "owner_exists": owner_exists,
            "repo": repo, "role": role, "key_source": key_source}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m diski9.research_eval.c2a")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("preflight", "run"):
        s = sub.add_parser(name)
        s.add_argument("--owner-user-id", required=True)
        s.add_argument("--fixture-id", type=int, required=(name == "run"))
        s.add_argument("--approved-reservation-usd", required=True)
        s.add_argument("--provider-month-to-date-usd", required=True)
        s.add_argument("--provider-limit-usd", required=True)
        s.add_argument("--credentials-file", default=str(DEFAULT_CREDENTIALS))
        s.add_argument("--out-dir", default="c2a-output")
        if name == "run":
            s.add_argument("--confirm", required=True, help='exactly "Home v Away"')
    c = sub.add_parser("candidates")
    c.add_argument("--competition", default="Premier League")
    sub.add_parser("owners")
    args = ap.parse_args(argv)
    if args.cmd in ("candidates", "owners"):
        args.credentials_file, args.owner_user_id = None, None
    try:
        ctx = _context(args)
        if args.cmd == "candidates":
            if ctx["store"] is None:
                raise C2aRefused("DISKI9_DATABASE_URL is not set")
            print(json.dumps(_plain(candidates(ctx["store"], args.competition)), indent=1))
            return 0
        if args.cmd == "owners":
            from sqlalchemy import text

            if ctx["engine"] is None:
                raise C2aRefused("no authoritative application database configured")
            with ctx["engine"].connect() as conn:
                rows = conn.execute(text(
                    "SELECT u.id, p.username FROM app.users u LEFT JOIN app.profiles p "
                    "ON p.user_id = u.id ORDER BY 2")).all()  # fmt: skip
            print(json.dumps([{"user_id": str(i), "username": n} for i, n in rows], indent=1))
            return 0
        root = Path(__file__).resolve().parents[3]
        pf = preflight(env=os.environ, store=ctx["store"], research_repo=ctx["repo"],
                       migration_current=ctx["rev"], owner_exists=ctx["owner_exists"],
                       owner_user_id=args.owner_user_id, fixture_id=args.fixture_id,
                       approved_reservation_usd=args.approved_reservation_usd,
                       provider_month_to_date_usd=args.provider_month_to_date_usd,
                       provider_limit_usd=args.provider_limit_usd,
                       key_source=ctx["key_source"], git_state=_git_state(root))  # fmt: skip
        pf.facts["research_database_role"] = ctx["role"] or "connecting user (local owner)"
        if args.cmd == "preflight":
            print(json.dumps(pf.as_dict(), indent=1))
            return 0 if pf.ready else 2
        from diski9.research_service.settings import TrustedOwner, runtime_from_env

        owner = TrustedOwner(args.owner_user_id, established_by="research_session")
        if not pf.ready:  # refuse before building any client
            print(json.dumps(pf.as_dict(), indent=1))
            raise C2aRefused("preflight not ready")
        rt = runtime_from_env(ctx["store"], lambda o: ctx["repo"])
        rep = run_one(runtime=rt, owner=owner, fixture_id=args.fixture_id, confirm=args.confirm,
                      preflight_result=pf, out_dir=Path(args.out_dir))  # fmt: skip
        print(json.dumps({k: rep[k] for k in ("outcome", "cost", "budget")}, indent=1))
        print(f"report written to {args.out_dir}/; stop here for owner review")
        return 0
    except C2aRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
