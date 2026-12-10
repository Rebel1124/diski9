"""CP9.5-C3-L paid discussion probes runner (P9-PT-C3L-AUTH): preflight and one run of the
13 probes (:mod:`diski9.research_eval.c3l`).

Owner-operated on the owner's own computer, like the C2a and C2b runners, whose helpers it
reuses unchanged (credential loading and fingerprint, authoritative ledger, research role,
owner authorisation, programme spend, live provider reconciliation, daily lookups).
Commands (``python -m diski9.research_eval.c3l_run <cmd>``):

* ``preflight``: read-only. No provider request, no ledger row, no write. Selects the 13
  probe contexts from the (sealed, read-only) football store and prints their digest.
* ``run``: the probes, once, after the preflight passes and the owner confirms. Each turn
  is one tool-free call through ``research_service.collab_assess.assess_once`` with the
  ``DISCUSSION_PROBE`` settings: a ``usage_v2`` lookup reservation of US$0.035 on the
  authoritative ledger before dispatch, settled at reported usage x 1.25 (C3-M). 13 calls
  reserve at most US$0.455 against the owner's US$0.50 cap. ``--probe-set v1`` reproduces
  the accepted C3-L set; ``v2`` (default) is the C3-M final calibration.

Safeguards: the probe plan run is the one the preflight printed (``--expected-plan-
digest``); a running stop refuses a call when the cap-relevant amount used plus one
reservation would exceed the approved total; nothing but ledger rows is written; no web
search, research investigation, store refresh or API-Football call is possible (tool-free
requests; API-Football unreachable for the process; the store opened read-only); one run
per output directory (lock file); reports written once.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from diski9.research_eval import c2a, c3l
from diski9.research_eval.c2a import (
    AUTHORISATION_CHECK,
    C2A_APPLICATION_CEILING_USD,
    CLOSED_PORT_URL,
    DEFAULT_CREDENTIALS,
    LEDGER_IDENTITY_RE,
    MIN_MIGRATION,
    PROVIDER_ROUTING_OVERRIDES,
    RUNNING_CHECK,
    TRUTHY,
    C2aRefused,
    Preflight,
    _decimal,
    _plain,
)
from diski9.research_eval.c2b_run import lookups_today, reconciliation
from diski9.research_eval.programme import (
    C2_PROGRAMME_CEILING_USD,
    C2_PROGRAMME_START,
    C2_REVIEW_THRESHOLD_USD,
)

REPORT_SCHEMA = "c3l.probe_report/1"
RUN_LOCK = "c3l-probes.lock"
CONFIRM = "RUN C3L PROBES"
APPROVED_MAX_USD = Decimal("0.50")  # owner cap (P9-PT-C3L-AUTH)
EXPECTED_USD = Decimal("0.15")  # expected provider-reported cost (design §9: 0.15 to 0.40)
# Daily lookup limit (BudgetConfig.daily_fact_checks, existing LUCY_DAILY_FACT_CHECKS override):
# the code default (40) or the owner-authorised private owner development value (100;
# P9-PT-LOOKUP-LIMIT-DEV). Any other configured value is refused by the preflight.
DAILY_LOOKUP_LIMITS_ACCEPTED = (40, 100)


def daily_lookup_limit(env) -> int | None:
    """The configured daily lookup limit, read exactly as ``BudgetConfig.from_env`` does
    (None when the value is malformed)."""
    from diski9.match_research.budget import BudgetConfig

    raw = env.get("LUCY_DAILY_FACT_CHECKS")
    if raw in (None, ""):
        return BudgetConfig().daily_fact_checks
    try:
        return int(raw)
    except ValueError:
        return None


# Probe sets: v1 = the accepted C3-L set (frozen, reproducible); v2 = the C3-M final
# calibration (10 probes, 3 with a follow-up turn). Both make 13 paid calls.
PROBE_SETS = ("v1", "v2")
FOLLOW_UP_ALLOWANCE_CHARS = 3000  # pre-send estimate per earlier exchange in a follow-up


def select(store, probe_set: str):
    if probe_set not in PROBE_SETS:
        raise C2aRefused(f"unknown probe set {probe_set!r}")
    return c3l.select_probes(store) if probe_set == "v1" else c3l.select_probes_v2(store)


def expected_calls(probe_set: str) -> int:
    return c3l.PROBE_COUNT if probe_set == "v1" else c3l.PROBE_CALLS_V2


def probe_reservation(probe_set: str = "v2") -> tuple[Decimal, Decimal]:
    """(per-call reservation, all-calls reservation) from the pinned prices."""
    from diski9.research_providers import pricing

    _, per_call = pricing.reservation_amounts(pricing.DISCUSSION_PROBE_RESERVATION)
    return per_call, per_call * expected_calls(probe_set)


def probe_configuration() -> dict:
    from diski9.research_providers import openai_responses as oa
    from diski9.research_providers import pricing

    s = oa.DISCUSSION_PROBE
    est, reserved = pricing.reservation_amounts(pricing.DISCUSSION_PROBE_RESERVATION)
    return {
        "provider": "openai", "api": "Responses API", "model": s.model,
        "service_tier": "standard", "store": False, "tools": "none",
        "reasoning_effort": s.reasoning_effort, "structured_output": "strict json_schema",
        "max_output_tokens": s.max_output_tokens, "deadline_s": s.deadline_s,
        "max_input_chars": s.max_input_chars, "client_max_retries": 0,
        "harness": c3l.HARNESS_VERSION, "pricing_version": pricing.PRICING_VERSION,
        "reserved_units": dict(pricing.DISCUSSION_PROBE_RESERVATION),
        "per_call_estimated_usd": est, "per_call_reservation_usd": reserved,
        "probes_reservation_usd": reserved * c3l.PROBE_CALLS_V2,
        "ledger_operation": "lookup (pre-charge plus any settled excess)",
    }  # fmt: skip


def preflight(*, env, store=None, research_repo=None, migration_current=None,
              owner_exists=None, owner_user_id=None, research_authorisation=None,
              research_role=None, ledger_identity=None, key_source="absent", git_state=None,
              approved_total_usd=None, provider_month_to_date_usd=None,
              provider_limit_usd=None, other_project_usage=None, now=None,
              probes=None, probe_set="v2") -> Preflight:  # fmt: skip
    """Readiness without any provider request or write (dependencies passed in)."""
    from diski9.match_research.budget import BudgetConfig, BudgetRefused, classify_reservation
    from diski9.research_service.settings import TrustedOwner

    p = Preflight()
    now = now or datetime.now(UTC)
    cfg = probe_configuration()
    per_call, total = probe_reservation(probe_set)
    n = expected_calls(probe_set)
    p.facts["probe_set"] = probe_set
    p.facts["configuration"] = cfg
    if git_state is not None:
        p.facts["code"] = git_state
        p.add("code: working tree clean", git_state.get("clean"), git_state.get("head", ""))
        p.add("code: C3-L runner present at HEAD", git_state.get("runner_committed"))
    ok, where = c2a.check_ledger_database(env.get("DISKI9_APP_DATABASE_URL"),
                                          env.get("DISKI9_APP_ENVIRONMENT"))  # fmt: skip
    p.add("ledger: authoritative application database", ok, where)
    p.add(f"ledger: migrated to at least {MIN_MIGRATION}",
          bool(migration_current) and str(migration_current) >= MIN_MIGRATION,
          f"current revision {migration_current or 'unknown'}")  # fmt: skip
    owner = None
    with contextlib.suppress(ValueError, TypeError):
        owner = TrustedOwner(owner_user_id, established_by="research_session")
    p.add("owner: valid user id", owner is not None)
    p.add("owner: exists in the application database", bool(owner_exists))
    auth = research_authorisation if isinstance(research_authorisation, dict) else None
    p.facts["research_authorisation"] = auth
    p.add(AUTHORISATION_CHECK, bool(auth) and auth.get("ok") is True,
          (auth or {}).get("reason") or "not resolved")  # fmt: skip
    p.add("credential: OPENAI_API_KEY available (value not shown)", key_source != "absent",
          key_source)  # fmt: skip
    p.facts["credential_fingerprint"] = c2a.key_fingerprint(env.get("OPENAI_API_KEY"))
    routing = [k for k in PROVIDER_ROUTING_OVERRIDES if env.get(k)]
    p.add("provider routing: OPENAI_BASE_URL, OPENAI_ORG_ID, OPENAI_PROJECT_ID not set",
          not routing, ", ".join(routing) or "none set")  # fmt: skip
    p.add("research enabled: LUCY_RESEARCH_ENABLED",
          (env.get("LUCY_RESEARCH_ENABLED") or "").strip().lower() in TRUTHY)  # fmt: skip
    p.add("API-Football unreachable from this process",
          env.get("DISKI9_API_FOOTBALL_BASE_URL") == CLOSED_PORT_URL
          and not any("API_FOOTBALL" in k.upper() and k.upper().endswith("KEY")
                      for k in env))  # fmt: skip
    ceiling = _decimal(env.get("LUCY_MONTHLY_BUDGET_USD"))
    p.add(f"budget: application ceiling exactly US${C2A_APPLICATION_CEILING_USD}",
          ceiling is not None and ceiling == C2A_APPLICATION_CEILING_USD,
          f"{ceiling} USD" if ceiling is not None else "missing or invalid")  # fmt: skip
    approved = _decimal(approved_total_usd)
    p.add(f"budget: owner-approved total covers the probes reservation ({n} x {per_call}) "
          f"and is at most US${APPROVED_MAX_USD}",
          approved is not None and total <= approved <= APPROVED_MAX_USD,
          f"approved {approved}, reservation {total}")  # fmt: skip
    mtd, limit = _decimal(provider_month_to_date_usd), _decimal(provider_limit_usd)
    p.facts["provider_position_stated_by_owner"] = {"month_to_date_usd": mtd,
                                                    "project_limit_usd": limit}  # fmt: skip
    p.add("budget: provider month-to-date + probes reservation within the project limit",
          mtd is not None and limit is not None and mtd + total <= limit,
          f"{mtd} + {total} <= {limit}")  # fmt: skip
    role = research_role or {"ok": False, "reason": "the research role was not verified"}
    p.add("research role: transactions run as diski9_research", role.get("ok"),
          role.get("reason", ""))  # fmt: skip
    p.facts["ledger_identity"] = ledger_identity
    p.add("ledger: authoritative identity read from the research transaction",
          isinstance(ledger_identity, str) and bool(LEDGER_IDENTITY_RE.match(ledger_identity)),
          ledger_identity or "unavailable")  # fmt: skip

    daily = daily_lookup_limit(env)
    p.facts["daily_lookup_limit"] = daily
    p.add(f"budget: daily lookup limit is an accepted value {DAILY_LOOKUP_LIMITS_ACCEPTED}",
          daily in DAILY_LOOKUP_LIMITS_ACCEPTED, f"{daily}")  # fmt: skip
    summary = None
    if (research_repo is not None and owner is not None and ceiling is not None
            and role.get("ok") and daily is not None):  # fmt: skip
        config = BudgetConfig(monthly_ceiling_usd=ceiling, daily_fact_checks=daily)
        try:
            running = c2a.running_research(research_repo, owner.user_id)
            for prov in running:
                classify_reservation(prov)
            summary = research_repo.usage_summary(now, config, user_id=owner.user_id)
            today = lookups_today(research_repo, owner.user_id, now, config)
        except (BudgetRefused, C2aRefused) as exc:
            p.add("budget: running reservations and the owner binding can be established",
                  False, str(getattr(exc, "detail", None) or exc))  # fmt: skip
        else:
            p.add(RUNNING_CHECK, not running, f"{len(running)} running")
            p.add(f"budget: daily lookup limit leaves room for {n} probes",
                  today + n <= config.daily_fact_checks,
                  f"{today} + {n} <= {config.daily_fact_checks}")  # fmt: skip
    if summary is not None:
        p.facts["application_ledger_before"] = summary
        committed = Decimal(summary["committed_usd"])
        p.add("budget: application month-to-date + probes reservation within the ceiling",
              committed + total <= ceiling, f"{committed} + {total} <= {ceiling}")  # fmt: skip
        prog = c2a.programme_spend(research_repo, owner.user_id, start=C2_PROGRAMME_START)
        p.facts["programme_before"] = prog
        nxt = prog["cumulative_usd"] + total
        p.add(f"budget: programme cumulative + probes reservation within the US$"
              f"{C2_REVIEW_THRESHOLD_USD} review threshold", nxt <= C2_REVIEW_THRESHOLD_USD,
              f"{prog['cumulative_usd']} + {total} <= {C2_REVIEW_THRESHOLD_USD}")  # fmt: skip
        p.add(f"budget: programme cumulative + probes reservation within the US$"
              f"{C2_PROGRAMME_CEILING_USD} programme ceiling",
              nxt <= C2_PROGRAMME_CEILING_USD)  # fmt: skip
        rec = reconciliation(provider_month_to_date_usd, other_project_usage, prog, now,
                             ledger_identity)  # fmt: skip
        p.facts["prior_reconciliation"] = rec
        p.add("finance: live provider reconciliation against the ledger", rec["ok"],
              rec["result"])  # fmt: skip
    else:
        p.add("budget: application ledger read", False,
              "ledger, owner, ceiling or research role unavailable")  # fmt: skip

    # the probe plan, from the read-only football store
    p.add("football store: configured and opened read-only", store is not None)
    if probes is None and store is not None:
        try:
            probes = select(store, probe_set)
        except Exception as exc:  # noqa: BLE001 - reported as a failed check
            p.add(f"probes: {n} calls planned from the store", False,
                  f"{type(exc).__name__}: {exc}")  # fmt: skip
            probes = None
    if probes is not None:
        calls = c3l.call_count(probes)
        p.add(f"probes: {n} calls planned from the store", calls == n,
              f"{len(probes)} probes, {calls} calls")  # fmt: skip
        sizes = {}
        try:
            for pr in probes:
                req = c3l.build_request(store, pr)
                sizes[pr.key] = (len(req["instructions"]) + len(req["input"])
                                 + FOLLOW_UP_ALLOWANCE_CHARS * len(pr.follow_ups))  # fmt: skip
        except Exception as exc:  # noqa: BLE001
            p.add("probes: every request builds", False, f"{type(exc).__name__}: {exc}")
        else:
            p.facts["request_chars"] = sizes
            p.add("probes: every request within the pre-send input budget",
                  max(sizes.values()) <= cfg["max_input_chars"],
                  f"largest {max(sizes.values())} <= {cfg['max_input_chars']}")  # fmt: skip
        p.facts["probes"] = [{"number": pr.number, "key": pr.key, "message": pr.message,
                              "selection": pr.selection} for pr in probes]  # fmt: skip
        p.facts["plan_digest"] = c3l.plan_digest(probes)
    p.facts["values_for_run"] = {
        "--expected-credential-fingerprint": p.facts.get("credential_fingerprint"),
        "--expected-ledger-identity": ledger_identity,
        "--expected-plan-digest": p.facts.get("plan_digest"),
    }
    return p


# ------------------------------------------------------------------ live responder
class LiveResponder:
    """One budgeted ``assess_once`` call per probe (never retried). ``calls`` receives
    one record per call: status, reason and costs only (the reply is in the transcript)."""

    def __init__(self, rt, owner, provider, calls: list, approved_total: Decimal):
        self.rt, self.owner, self.provider, self.calls = rt, owner, provider, calls
        self.approved_total = approved_total

    def used(self) -> Decimal:
        return sum((Decimal(c["cap_relevant_usd"]) for c in self.calls
                    if c.get("cap_relevant_usd")), Decimal(0))  # fmt: skip

    def __call__(self, request: dict) -> dict:
        from diski9.research_service.collab_assess import assess_once

        per_call, _ = probe_reservation()
        if self.used() + per_call > self.approved_total:
            self.calls.append({"status": "not_started", "reason": "approved_total_reached"})
            raise c3l.StopRun("approved_total_reached")
        r = assess_once(self.rt, owner=self.owner, provider=self.provider, request=request)
        self.calls.append({k: getattr(r, k) for k in (
            "status", "reason", "lookup_id", "charge_basis", "estimated_usd",
            "cap_relevant_usd", "usage", "elapsed_s")})  # fmt: skip
        if r.status == "refused":
            raise c3l.StopRun(r.reason or "refused")  # nothing sent; stop rather than skip
        if r.status != "completed":
            raise RuntimeError(r.reason or r.status)
        return r.output


def _acquire_lock(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = out_dir / RUN_LOCK
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise C2aRefused(f"{lock} exists: the C3-L probes have already been started from "
                         "this directory") from None  # fmt: skip
    with os.fdopen(fd, "w") as f:
        f.write(datetime.now(UTC).isoformat() + "\n")
    return lock


def run_probes(*, rt, owner, provider, store, confirm: str, pf: Preflight, out_dir: Path,
               expected_fingerprint: str, expected_ledger: str, expected_plan: str,
               probe_ledger, approved_total: Decimal, probes=None,
               probe_set: str = "v2") -> dict:  # fmt: skip
    """The paid probes, once. Every refusal happens before the first provider request."""
    from diski9.research_providers.openai_responses import DISCUSSION_PROBE

    if confirm != CONFIRM:
        raise C2aRefused(f'confirmation must be exactly "{CONFIRM}"')
    if not pf.ready:
        raise C2aRefused("preflight not ready")
    if expected_fingerprint != pf.facts.get("credential_fingerprint"):
        raise C2aRefused("credential fingerprint differs from the reviewed preflight")
    if c2a.client_key_fingerprint(provider) != expected_fingerprint:
        raise C2aRefused("the provider client holds a different key")
    if expected_ledger != pf.facts.get("ledger_identity") or probe_ledger() != expected_ledger:
        raise C2aRefused("ledger identity differs from the reviewed preflight")
    if rt.config.monthly_ceiling_usd != C2A_APPLICATION_CEILING_USD:
        raise C2aRefused("the runtime ceiling differs from the reviewed preflight")
    if rt.config.daily_fact_checks != pf.facts.get("daily_lookup_limit"):
        raise C2aRefused("the runtime daily lookup limit differs from the reviewed preflight")
    if getattr(provider, "cfg", None) != DISCUSSION_PROBE:
        raise C2aRefused("the provider is not configured for discussion probes")
    if not (approved_total is not None and approved_total <= APPROVED_MAX_USD):
        raise C2aRefused(f"the approved total must be at most US${APPROVED_MAX_USD}")
    if probe_set != pf.facts.get("probe_set"):
        raise C2aRefused("the probe set differs from the reviewed preflight")
    probes = probes if probes is not None else select(store, probe_set)
    if c3l.plan_digest(probes) != expected_plan or expected_plan != pf.facts.get("plan_digest"):
        raise C2aRefused("the probe plan differs from the reviewed preflight (run the "
                         "preflight again)")  # fmt: skip
    c2a.authorise_run(rt, owner)
    lock = _acquire_lock(out_dir)
    repo = rt.repo_for(owner)
    before = repo.usage_summary(rt.clock(), rt.config, user_id=owner.user_id)
    calls: list = []
    started = datetime.now(UTC)
    error, rows = None, None
    try:
        rows = c3l.evaluate(store, probes,
                            LiveResponder(rt, owner, provider, calls, approved_total))  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - recorded in the report, never retried
        error = f"{type(exc).__name__}: {exc}"
    after = repo.usage_summary(rt.clock(), rt.config, user_id=owner.user_id)
    prog = c2a.programme_spend(repo, owner.user_id, start=C2_PROGRAMME_START)
    report = build_report(pf, rows, calls, error, before, after, prog, started, lock,
                          expected_plan, probe_set)  # fmt: skip
    write_report(report, out_dir)
    return report


def build_report(pf, rows, calls, error, before, after, prog, started, lock, plan,
                 probe_set="v2") -> dict:  # fmt: skip
    est = sum((Decimal(c["estimated_usd"]) for c in calls if c.get("estimated_usd")), Decimal(0))
    cap = sum((Decimal(c["cap_relevant_usd"]) for c in calls if c.get("cap_relevant_usd")),
              Decimal(0))  # fmt: skip
    return _plain({
        "schema": REPORT_SCHEMA,
        "started_at": started, "finished_at": datetime.now(UTC),
        "plan_digest": plan,
        "read_only": "only ledger rows were written; no research run, revision, Your View, "
                     "selection, portfolio or store change was made",
        "error": error,
        "calls": calls,
        "cost": {"calls": len(calls), "estimated_usd": est, "cap_relevant_usd": cap,
                 "approved_total_usd": APPROVED_MAX_USD, "expected_usd": EXPECTED_USD,
                 "basis": "application estimates from provider-reported usage; not invoices"},
        "application_ledger_before": before, "application_ledger_after": after,
        "programme_after": prog,
        "probe_set": probe_set,
        "criteria": c3l.CRITERIA if probe_set == "v1" else c3l.CRITERIA_V2,
        "hard_gates": list(c3l.HARD_GATES),
        "preflight": pf.as_dict(),
        "rows": rows,
        "lock": str(lock),
    })  # fmt: skip


def write_report(report: dict, out_dir: Path) -> tuple[Path, Path]:
    jpath, mpath = out_dir / "c3l-probes.json", out_dir / "c3l-probes.md"
    for p in (jpath, mpath):
        if p.exists():
            raise C2aRefused(f"{p} exists; reports are written once")
    jpath.write_text(json.dumps(report, indent=1, sort_keys=True, default=str))
    mpath.write_text(c3l.render_md(report))
    return jpath, mpath


def _git_state(root: Path) -> dict:
    import subprocess

    g = c2a._git_state(root)
    r = subprocess.run(["git", "-C", str(root), "ls-files", "src/diski9/research_eval/c3l_run.py"],
                       capture_output=True, text=True)  # fmt: skip
    g["runner_committed"] = bool(r.stdout.strip())
    return g


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m diski9.research_eval.c3l_run")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("preflight", "run"):
        s = sub.add_parser(name)
        s.add_argument("--owner-user-id", required=True)
        s.add_argument("--approved-total-usd", required=True)
        s.add_argument("--provider-month-to-date-usd", required=True)
        s.add_argument("--provider-limit-usd", required=True)
        s.add_argument(
            "--project-other-usage",
            required=True,
            help='"none" when the project shows no usage other than Diski9 runs',
        )
        s.add_argument("--credentials-file", default=str(DEFAULT_CREDENTIALS))
        s.add_argument("--out-dir", default="c3l-output")
        s.add_argument("--probe-set", choices=PROBE_SETS, default="v2")
        if name == "run":
            s.add_argument("--confirm", required=True, help=f'exactly "{CONFIRM}"')
            s.add_argument("--expected-credential-fingerprint", required=True)
            s.add_argument("--expected-ledger-identity", required=True)
            s.add_argument("--expected-plan-digest", required=True)
    args = ap.parse_args(argv)
    try:
        ctx = c2a._context(args)
        root = Path(__file__).resolve().parents[3]
        pf = preflight(env=os.environ, store=ctx["store"], research_repo=ctx["repo"],
                       migration_current=ctx["rev"], owner_exists=ctx["owner_exists"],
                       owner_user_id=args.owner_user_id,
                       research_authorisation=ctx["authorisation"], research_role=ctx["role"],
                       ledger_identity=ctx["ledger_identity"], key_source=ctx["key_source"],
                       git_state=_git_state(root), approved_total_usd=args.approved_total_usd,
                       provider_month_to_date_usd=args.provider_month_to_date_usd,
                       provider_limit_usd=args.provider_limit_usd,
                       other_project_usage=args.project_other_usage,
                       probe_set=args.probe_set)  # fmt: skip
        if args.cmd == "preflight":
            print(json.dumps(pf.as_dict(), indent=1))
            return 0 if pf.ready else 2
        if not pf.ready:
            print(json.dumps(pf.as_dict(), indent=1))
            raise C2aRefused("preflight not ready")
        from diski9.research_providers.openai_responses import (
            DISCUSSION_PROBE,
            OpenAIResponsesProvider,
        )
        from diski9.research_service.settings import TrustedOwner, runtime_from_env

        owner = TrustedOwner(args.owner_user_id, established_by="research_session")
        repo = ctx["repo"]
        rt = runtime_from_env(ctx["store"], lambda o: repo, authorise=ctx["authoriser"])
        provider = OpenAIResponsesProvider(rt.provider.client, DISCUSSION_PROBE)
        rep = run_probes(rt=rt, owner=owner, provider=provider, store=ctx["store"],
                         confirm=args.confirm, pf=pf, out_dir=Path(args.out_dir),
                         expected_fingerprint=args.expected_credential_fingerprint,
                         expected_ledger=args.expected_ledger_identity,
                         expected_plan=args.expected_plan_digest,
                         probe_ledger=lambda: c2a.ledger_identity_of(repo),
                         probe_set=args.probe_set,
                         approved_total=_decimal(args.approved_total_usd))  # fmt: skip
        print(json.dumps({k: rep[k] for k in ("cost", "error", "plan_digest")}, indent=1,
                         default=str))  # fmt: skip
        print(f"report written to {args.out_dir}/; stop here for owner review")
        return 0
    except C2aRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
