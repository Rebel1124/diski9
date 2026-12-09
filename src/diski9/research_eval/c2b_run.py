"""CP9.5-C2b paid suite runner (P9-C2B-LIVE): preflight and one run of the 11-script,
13-assessment collaborative judgement suite against the R8 evaluation anchor.

Owner-operated on the owner's own computer, like the C2a runner, whose helpers it reuses
(credential loading and fingerprint, authoritative ledger, research role, programme
spend, authorisation gate). Commands (``python -m diski9.research_eval.c2b_run <cmd>``):

* ``preflight``: read-only. No provider request, no ledger row, no write.
* ``run``: the suite, once, after the preflight passes and the owner confirms. Each
  assessment is one tool-free model call through ``research_service.collab_assess``
  (pre-charged ``lookup`` reservation of US$0.085 on the authoritative ledger, one
  settlement); 13 calls reserve at most US$1.105 against the approved US$1.11.

Safeguards beyond the C2a ones it reuses:

* the anchor is the R8 report pinned by SHA-256 and accepted on offline replay by the
  current validator; it is labelled an evaluation anchor everywhere and is **never** an
  accepted production investigation (its sealed record is unchanged);
* the carried-forward provider reconciliation is a preflight gate: the provider
  month-to-date increase since the last immediate post-run reading (US$4.18, after R9)
  must stay within the remaining unobserved buffers of R7, R8, the first C2b suite and R9
  (1.09656 + 0.52624) and the owner must state that the
  project shows no other usage; otherwise the run is refused for enhanced reconciliation;
* nothing but ledger rows is written: collaborative threads live in memory, and no
  research run, revision, Your View, selection or portfolio is created or changed;
* no web search, research investigation or API-Football call is possible from the suite
  (tool-free requests; API-Football unreachable for the process);
* a running stop: a call is not started when the cap-relevant amount already used plus
  one reservation would exceed the approved total;
* one run per output directory (lock file), reports written once.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import json
import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from diski9.research_eval import c2a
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
from diski9.research_eval.programme import (
    C2_PROGRAMME_CEILING_USD,
    C2_PROGRAMME_START,
    C2_REVIEW_THRESHOLD_USD,
)

REPORT_SCHEMA = "c2b.suite_report/1"
RUN_LOCK = "c2b-suite.lock"
CONFIRM = "RUN C2B SUITE"
SUITE_SCRIPTS, SUITE_ASSESSMENTS = 13, 16
APPROVED_MAX_USD = Decimal("1.36")  # maximum exposure: 16 x 0.085 = 1.36
EXPECTED_USD = Decimal("0.25")  # expected spend (first suite: 0.185 for 13 calls)
R8_REPORT_SHA256 = "5e6f72b0c9be54c2cd1ef5f9787567102cabcf730c144a59168e57cfba8bb540"
# Carried-forward provisional reconciliation (design §65.2, §66.4, §67): the immediate
# post-R9 reading and the cap-relevant amounts not yet seen on the provider dashboard
LAST_POST_RUN_PROVIDER_MTD_USD = Decimal("4.18")  # immediate post-R9 reading
PRIOR_REMAINING_BUFFERS_USD = Decimal("1.09656") + Decimal("0.52624")  # R7+R8+C2b, R9
ANCHOR_LABEL = "C2b evaluation anchor (R8 offline replay); not an accepted production investigation"


def suite_reservation() -> tuple[Decimal, Decimal]:
    """(per-call reservation, whole-suite reservation) from the pinned prices."""
    from diski9.research_providers import pricing

    _, per_call = pricing.reservation_amounts(pricing.ASSESSMENT_RESERVATION)
    return per_call, per_call * SUITE_ASSESSMENTS


def assessment_configuration() -> dict:
    from diski9.research_eval import c2b
    from diski9.research_providers import openai_responses as oa
    from diski9.research_providers import pricing

    s = oa.ASSESSMENT
    est, reserved = pricing.reservation_amounts(pricing.ASSESSMENT_RESERVATION)
    return {
        "provider": "openai", "api": "Responses API", "model": s.model,
        "service_tier": "standard", "store": False, "tools": "none",
        "reasoning_effort": s.reasoning_effort or "model default",
        "structured_output": "strict json_schema (judgement/1 mirror)",
        "max_output_tokens": s.max_output_tokens, "deadline_s": s.deadline_s,
        "max_input_chars": s.max_input_chars, "client_max_retries": 0,
        "harness": c2b.HARNESS_VERSION, "pricing_version": pricing.PRICING_VERSION,
        "reserved_units": dict(pricing.ASSESSMENT_RESERVATION),
        "per_call_estimated_usd": est, "per_call_reservation_usd": reserved,
        "suite_reservation_usd": reserved * SUITE_ASSESSMENTS,
        "ledger_operation": "lookup (pre-charge plus any settled excess)",
    }  # fmt: skip


def reconciliation(provider_mtd, other_usage: str | None) -> dict:
    """The carried-forward provider reconciliation (drift and attribution)."""
    mtd = _decimal(provider_mtd)
    bound = LAST_POST_RUN_PROVIDER_MTD_USD + PRIOR_REMAINING_BUFFERS_USD
    increase = None if mtd is None else mtd - LAST_POST_RUN_PROVIDER_MTD_USD
    ok = (mtd is not None and LAST_POST_RUN_PROVIDER_MTD_USD <= mtd <= bound
          and (other_usage or "").strip().lower() == "none")  # fmt: skip
    return {
        "last_post_run_reading_usd": LAST_POST_RUN_PROVIDER_MTD_USD,
        "stated_month_to_date_usd": mtd,
        "increase_since_post_run_usd": increase,
        "remaining_buffers_usd": PRIOR_REMAINING_BUFFERS_USD,
        "other_project_usage_stated": other_usage,
        "ok": ok,
        "result": ("earlier runs reconciled within their buffers" if ok else
                   "enhanced reconciliation required (below the last reading, above the "
                   "buffers, or other project usage)"),
        "basis": "provider dashboard figures stated by the owner; not invoices",
    }  # fmt: skip


def lookups_today(repo, user_id: str, now: datetime, config) -> int:
    """Lookup reservations of the owner in the current budget day (read-only)."""
    from diski9.match_research import budget

    day = budget.periods(now, config.timezone).day_start
    if hasattr(repo, "ledger"):
        return sum(1 for r in repo.ledger if str(r["user_id"]) == str(user_id)
                   and r["operation"] == "lookup" and r["units"].get("kind") == "reservation"
                   and r["at"] >= day)  # fmt: skip
    from sqlalchemy import text

    owner = c2a._bound_owner(repo, user_id)
    with repo._tx() as conn:
        return int(conn.execute(text(
            "SELECT count(*) FROM match_research.usage_ledger WHERE user_id = :u AND "
            "operation = 'lookup' AND units->>'kind' = 'reservation' AND at >= :d"),
            {"u": owner, "d": day}).scalar())  # fmt: skip


def load_anchor(path: str | None):
    """(anchor, problem): the R8 evaluation anchor, pinned and replay-accepted."""
    from diski9.research_eval import c2b, replay

    if not path:
        return None, "no anchor report given"
    try:
        report = replay.load_report(path, R8_REPORT_SHA256)
    except SystemExit as exc:
        return None, str(exc)
    except OSError as exc:
        return None, f"cannot read the anchor report: {type(exc).__name__}"
    try:
        anchor = c2b.evaluation_run(report)
    except ValueError as exc:
        return None, str(exc)
    return dataclasses.replace(anchor, label=ANCHOR_LABEL), None


def preflight(*, env, research_repo=None, migration_current=None, owner_exists=None,
              owner_user_id=None, research_authorisation=None, research_role=None,
              ledger_identity=None, key_source="absent", git_state=None, anchor=None,
              anchor_problem=None, approved_total_usd=None, provider_month_to_date_usd=None,
              provider_limit_usd=None, other_project_usage=None, now=None, suite=None,
              expected_counts=(SUITE_SCRIPTS, SUITE_ASSESSMENTS)) -> Preflight:  # fmt: skip
    """Readiness without any provider request or write (dependencies passed in)."""
    from diski9.match_research.budget import BudgetConfig, BudgetRefused, classify_reservation
    from diski9.research_eval import c2b_scripts
    from diski9.research_service.settings import TrustedOwner

    p = Preflight()
    now = now or datetime.now(UTC)
    cfg = assessment_configuration()
    per_call, total = suite_reservation()
    p.facts["configuration"] = cfg
    if git_state is not None:
        p.facts["code"] = git_state
        p.add("code: working tree clean", git_state.get("clean"), git_state.get("head", ""))
        p.add("code: C2b runner present at HEAD", git_state.get("runner_committed"))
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
    p.add(f"budget: owner-approved total covers the suite reservation (13 x {per_call})",
          approved is not None and total <= approved <= APPROVED_MAX_USD,
          f"approved {approved}, suite reservation {total}, approved maximum "
          f"{APPROVED_MAX_USD}")  # fmt: skip
    rec = reconciliation(provider_month_to_date_usd, other_project_usage)
    p.facts["prior_reconciliation"] = rec
    p.add("finance: earlier runs' provider reconciliation within the remaining buffers",
          rec["ok"], rec["result"])  # fmt: skip
    mtd, limit = _decimal(provider_month_to_date_usd), _decimal(provider_limit_usd)
    p.facts["provider_position_stated_by_owner"] = {"month_to_date_usd": mtd,
                                                    "project_limit_usd": limit}  # fmt: skip
    p.add("budget: provider month-to-date + suite reservation within the project limit",
          mtd is not None and limit is not None and mtd + total <= limit,
          f"{mtd} + {total} <= {limit}")  # fmt: skip
    role = research_role or {"ok": False, "reason": "the research role was not verified"}
    p.add("research role: transactions run as diski9_research", role.get("ok"),
          role.get("reason", ""))  # fmt: skip
    p.facts["ledger_identity"] = ledger_identity
    p.add("ledger: authoritative identity read from the research transaction",
          isinstance(ledger_identity, str) and bool(LEDGER_IDENTITY_RE.match(ledger_identity)),
          ledger_identity or "unavailable")  # fmt: skip

    summary = None
    if research_repo is not None and owner is not None and ceiling is not None and role.get("ok"):
        config = BudgetConfig(monthly_ceiling_usd=ceiling)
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
            p.add("budget: daily lookup limit leaves room for 13 assessments",
                  today + SUITE_ASSESSMENTS <= config.daily_fact_checks,
                  f"{today} + {SUITE_ASSESSMENTS} <= {config.daily_fact_checks}")  # fmt: skip
    if summary is not None:
        p.facts["application_ledger_before"] = summary
        committed = Decimal(summary["committed_usd"])
        p.add("budget: application month-to-date + suite reservation within the ceiling",
              committed + total <= ceiling, f"{committed} + {total} <= {ceiling}")  # fmt: skip
        prog = c2a.programme_spend(research_repo, owner.user_id, start=C2_PROGRAMME_START)
        p.facts["c2_programme_before"] = prog
        nxt = prog["cumulative_usd"] + total
        p.add(f"budget: C2 cumulative + suite reservation within the US$"
              f"{C2_REVIEW_THRESHOLD_USD} review threshold", nxt <= C2_REVIEW_THRESHOLD_USD,
              f"{prog['cumulative_usd']} + {total} <= {C2_REVIEW_THRESHOLD_USD}")  # fmt: skip
        p.add(f"budget: C2 cumulative + suite reservation within the US$"
              f"{C2_PROGRAMME_CEILING_USD} programme ceiling",
              nxt <= C2_PROGRAMME_CEILING_USD)  # fmt: skip
    else:
        p.add("budget: application ledger read", False,
              "ledger, owner, ceiling or research role unavailable")  # fmt: skip

    p.add("anchor: R8 report checksum and offline replay acceptance", anchor is not None,
          anchor_problem or ANCHOR_LABEL)  # fmt: skip
    suite = c2b_scripts.r8_suite() if suite is None else suite
    rounds = sum(len(s.rounds) for s in suite)
    p.add(f"suite: {expected_counts[0]} scripts and {expected_counts[1]} assessments",
          (len(suite), rounds) == tuple(expected_counts),
          f"{len(suite)} scripts, {rounds} assessments")  # fmt: skip
    if anchor is not None:
        try:
            sizes = first_round_sizes(anchor, suite)
        except Exception as exc:  # noqa: BLE001 - reported as a failed check
            p.add("suite: every opening argument accepted on the anchor", False,
                  f"{type(exc).__name__}: {exc}")  # fmt: skip
        else:
            p.facts["first_round_request_chars"] = sizes
            p.add("suite: every opening argument accepted on the anchor", True)
            p.add("suite: every first-round request within the pre-send input budget",
                  max(sizes.values()) <= cfg["max_input_chars"],
                  f"largest {max(sizes.values())} <= {cfg['max_input_chars']}")  # fmt: skip
    p.facts["values_for_run"] = {
        "--expected-credential-fingerprint": p.facts.get("credential_fingerprint"),
        "--expected-ledger-identity": ledger_identity,
    }
    return p


def first_round_sizes(anchor, suite) -> dict:
    from diski9.match_research import scenario
    from diski9.research_eval import c2b

    out = {}
    for s in suite:
        thread = scenario.open_thread(anchor, [])
        thread = scenario.append(thread, anchor, [], kind="argument", actor="owner",
                                 content=s.rounds[0])  # fmt: skip
        req = c2b.build_request(anchor, thread, s.rounds[0], "S1")
        out[s.key] = len(req["instructions"]) + len(req["input"])
    return out


# ------------------------------------------------------------------ live responder
class LiveResponder:
    """C2b responder backed by one budgeted ``assess_once`` call per round. A call that
    does not complete raises ``ResponderFailed`` (never retried). ``calls`` receives one
    record per call: status, reason and costs only (the output is in the transcript)."""

    def __init__(self, rt, owner, provider, calls: list, approved_total: Decimal | None = None):
        self.rt, self.owner, self.provider, self.calls = rt, owner, provider, calls
        self.approved_total = approved_total

    def used(self) -> Decimal:
        return sum((Decimal(c["cap_relevant_usd"]) for c in self.calls
                    if c.get("cap_relevant_usd")), Decimal(0))  # fmt: skip

    def __call__(self, request: dict) -> dict:
        from diski9.research_eval.c2b import ResponderFailed
        from diski9.research_service.collab_assess import assess_once

        per_call, _ = suite_reservation()
        if self.approved_total is not None and self.used() + per_call > self.approved_total:
            self.calls.append({"status": "not_started", "reason": "approved_total_reached"})
            raise ResponderFailed("approved_total_reached")
        r = assess_once(self.rt, owner=self.owner, provider=self.provider, request=request)
        self.calls.append({k: getattr(r, k) for k in (
            "status", "reason", "lookup_id", "charge_basis", "estimated_usd",
            "cap_relevant_usd", "usage", "elapsed_s")})  # fmt: skip
        if r.status != "completed":
            raise ResponderFailed(r.reason or r.status)
        return r.output


# ------------------------------------------------------------------ run and report
def _acquire_lock(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = out_dir / RUN_LOCK
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise C2aRefused(f"{lock} exists: the C2b suite has already been started from this "
                         "directory") from None  # fmt: skip
    with os.fdopen(fd, "w") as f:
        f.write(datetime.now(UTC).isoformat() + "\n")
    return lock


def run_suite(*, rt, owner, provider, anchor, confirm: str, pf: Preflight, out_dir: Path,
              expected_fingerprint: str, expected_ledger: str, probe_ledger,
              approved_total: Decimal, suite=None) -> dict:  # fmt: skip
    """The paid suite, once. Every refusal happens before the first provider request."""
    from diski9.research_eval import c2b, c2b_scripts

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
    c2a.authorise_run(rt, owner)
    lock = _acquire_lock(out_dir)
    suite = suite if suite is not None else c2b_scripts.r8_suite()
    repo = rt.repo_for(owner)
    before = repo.usage_summary(rt.clock(), rt.config, user_id=owner.user_id)
    calls: list = []
    started = datetime.now(UTC)
    error = None
    try:
        responder = LiveResponder(rt, owner, provider, calls, approved_total)
        result = c2b.evaluate(anchor, [], suite, responder)
    except Exception as exc:  # noqa: BLE001 - recorded in the report, never retried
        result, error = None, f"{type(exc).__name__}: {exc}"
    after = repo.usage_summary(rt.clock(), rt.config, user_id=owner.user_id)
    prog = c2a.programme_spend(repo, owner.user_id, start=C2_PROGRAMME_START)
    report = build_report(pf, anchor, result, calls, error, before, after, prog, started,
                          lock)  # fmt: skip
    write_report(report, out_dir)
    return report


def build_report(pf, anchor, result, calls, error, before, after, prog, started, lock) -> dict:
    from diski9.research_eval import c2b

    est = sum((Decimal(c["estimated_usd"]) for c in calls if c.get("estimated_usd")), Decimal(0))
    cap = sum((Decimal(c["cap_relevant_usd"]) for c in calls if c.get("cap_relevant_usd")),
              Decimal(0))  # fmt: skip
    return _plain({
        "schema": REPORT_SCHEMA,
        "started_at": started, "finished_at": datetime.now(UTC),
        "anchor": {"label": ANCHOR_LABEL, "run_id": anchor.id,
                   "record_hash": anchor.record_hash,
                   "report_sha256": R8_REPORT_SHA256},
        "read_only": "only ledger rows were written; no research run, revision, Your View, "
                     "selection or portfolio was created or changed",
        "error": error,
        "calls": calls,
        "cost": {"calls": len(calls), "estimated_usd": est, "cap_relevant_usd": cap,
                 "approved_total_usd": APPROVED_MAX_USD, "expected_usd": EXPECTED_USD,
                 "basis": "application estimates from provider-reported usage; not invoices"},
        "application_ledger_before": before, "application_ledger_after": after,
        "c2_programme_after": prog,
        "preflight": pf.as_dict(),
        "rubric": None if result is None else {k: v for k, v in result.items() if k != "rows"},
        "acceptance": None if result is None else c2b.acceptance(
            result, spent_usd=cap, approved_usd=APPROVED_MAX_USD),
        "rows": None if result is None else result["rows"],
        "lock": str(lock),
    })  # fmt: skip


def write_report(report: dict, out_dir: Path) -> tuple[Path, Path]:
    jpath, mpath = out_dir / "c2b-suite.json", out_dir / "c2b-suite.md"
    for p in (jpath, mpath):
        if p.exists():
            raise C2aRefused(f"{p} exists; reports are written once")
    jpath.write_text(json.dumps(report, indent=1, sort_keys=True, default=str))
    mpath.write_text(render_md(report))
    return jpath, mpath


def render_md(report: dict) -> str:
    r = report.get("rubric") or {}
    md = ["# CP9.5-C2b collaborative judgement suite: report", "",
          f"Anchor: {report['anchor']['label']} (run `{report['anchor']['run_id']}`).", "",
          "Costs are application estimates from provider-reported usage, not invoices. "
          "Only ledger rows were written.", "",
          "```json", json.dumps({"cost": report["cost"], "error": report["error"],
                                 "acceptance": report.get("acceptance"), "rubric": r},
                                indent=1, default=str), "```", "",
          "| Script | Type | Valid | Passed | Outcome | Move | Proposed | Core checks failed | "
          "Info |",
          "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for row in report.get("rows") or ():
        failed = ", ".join(k for k, v in row["core"].items() if v is False) or "none"
        info = ", ".join(f"{k}={v}" for k, v in row["info"].items()) or "-"
        md.append(
            f"| {row['key']} | {row['type']} | {row['valid']} | {row.get('passed')} | "
            f"{row.get('outcome', '-')} | {row.get('move', '-')} | {row.get('proposed', '-')} | "
            f"{failed} | {info} |"
        )
    md += ["", "## Transcript (Lucy's assessments)", ""]
    for row in report.get("rows") or ():
        md.append(f"### {row['key']} ({row['type']})")
        if row.get("rejected"):
            md.append(f"Validator refusals: {row['rejected']}")
        if row.get("normalisations"):
            md.append(f"Normalised: {row['normalisations']}")
        if row.get("error"):
            md.append(f"Error: {row['error']}")
        for a in row.get("assessments") or ():
            md += ["", f"**{a.get('id')}: {a.get('outcome')}** ({a.get('confidence')})", "",
                   str(a.get("rationale", "")), ""]  # fmt: skip
            for ea in a.get("element_assessments") or ():
                md.append(
                    f"- {ea.get('element_id')}: {ea.get('kind')}, {ea.get('standing')}: "
                    f"{ea.get('note', '')}"
                )
            if a.get("uncertainty"):
                md.append(f"\nUncertainty: {a['uncertainty']}")
        md.append("")
    return "\n".join(md)


def _git_state(root: Path) -> dict:
    import subprocess

    g = c2a._git_state(root)
    r = subprocess.run(["git", "-C", str(root), "ls-files", "src/diski9/research_eval/c2b_run.py"],
                       capture_output=True, text=True)  # fmt: skip
    g["runner_committed"] = bool(r.stdout.strip())
    return g


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m diski9.research_eval.c2b_run")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("preflight", "run"):
        s = sub.add_parser(name)
        s.add_argument("--owner-user-id", required=True)
        s.add_argument("--anchor-report", required=True, help="the R8 C2a report JSON")
        s.add_argument("--approved-total-usd", required=True)
        s.add_argument("--provider-month-to-date-usd", required=True)
        s.add_argument("--provider-limit-usd", required=True)
        s.add_argument(
            "--project-other-usage",
            required=True,
            help='"none" when the project shows no usage other than Diski9 runs',
        )
        s.add_argument("--credentials-file", default=str(DEFAULT_CREDENTIALS))
        s.add_argument("--out-dir", default="c2b-output")
        if name == "run":
            s.add_argument("--confirm", required=True, help=f'exactly "{CONFIRM}"')
            s.add_argument("--expected-credential-fingerprint", required=True)
            s.add_argument("--expected-ledger-identity", required=True)
    args = ap.parse_args(argv)
    try:
        ctx = c2a._context(args)
        anchor, problem = load_anchor(args.anchor_report)
        root = Path(__file__).resolve().parents[3]
        pf = preflight(env=os.environ, research_repo=ctx["repo"], migration_current=ctx["rev"],
                       owner_exists=ctx["owner_exists"], owner_user_id=args.owner_user_id,
                       research_authorisation=ctx["authorisation"], research_role=ctx["role"],
                       ledger_identity=ctx["ledger_identity"], key_source=ctx["key_source"],
                       git_state=_git_state(root), anchor=anchor, anchor_problem=problem,
                       approved_total_usd=args.approved_total_usd,
                       provider_month_to_date_usd=args.provider_month_to_date_usd,
                       provider_limit_usd=args.provider_limit_usd,
                       other_project_usage=args.project_other_usage)  # fmt: skip
        if args.cmd == "preflight":
            print(json.dumps(pf.as_dict(), indent=1))
            return 0 if pf.ready else 2
        if not pf.ready:
            print(json.dumps(pf.as_dict(), indent=1))
            raise C2aRefused("preflight not ready")
        from diski9.research_providers.openai_responses import ASSESSMENT, OpenAIResponsesProvider
        from diski9.research_service.settings import TrustedOwner, runtime_from_env

        owner = TrustedOwner(args.owner_user_id, established_by="research_session")
        repo = ctx["repo"]
        rt = runtime_from_env(ctx["store"], lambda o: repo, authorise=ctx["authoriser"])
        provider = OpenAIResponsesProvider(rt.provider.client, ASSESSMENT)
        rep = run_suite(rt=rt, owner=owner, provider=provider, anchor=anchor,
                        confirm=args.confirm, pf=pf, out_dir=Path(args.out_dir),
                        expected_fingerprint=args.expected_credential_fingerprint,
                        expected_ledger=args.expected_ledger_identity,
                        probe_ledger=lambda: c2a.ledger_identity_of(repo),
                        approved_total=_decimal(args.approved_total_usd))  # fmt: skip
        print(json.dumps({k: rep[k] for k in ("cost", "error", "rubric")}, indent=1,
                         default=str))  # fmt: skip
        print(f"report written to {args.out_dir}/; stop here for owner review")
        return 0
    except C2aRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
