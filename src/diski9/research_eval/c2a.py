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
  Standard tier, ``store=false``, default reasoning, strict structured output, medium
  search context, ``max_retries=0``), with its output ceiling, deadline and tool-call
  allowance taken from ``match_research.limits.INVESTIGATION_LIMITS`` (CP9.5-C2a
  Candidate D: 20,000 output tokens including reasoning, 600 s, 12 hosted tool calls;
  abandoned-run threshold 720 s; reservation US$0.775 under the pinned prices). The
  runner cannot change it, and refuses unless every derived value agrees with the
  limits (``research_service.settings.investigation_config_problems``).
* The ledger is the application research ledger in the database named by
  ``DISKI9_APP_DATABASE_URL``. A test environment or a ``*_test`` database is refused, so
  a disposable ledger is never silently used.
* The monthly application ceiling must be set explicitly (``LUCY_MONTHLY_BUDGET_USD``)
  and equal exactly the C2a ceiling (US$10, CP9.5-C2a U6); the built-in US$50 default is
  never used, and the runtime ceiling must equal the preflight's.
* No research row of the owner may be ``running`` (any period, recognised legacy rows
  included), at preflight and again at the final execution gate under the budget lock
  (U3). Nothing is reconciled automatically to make this pass. The owner also states the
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
* ``run`` is bound to the owner-reviewed preflight (P9-CP95C2A-BIND): the expected
  credential fingerprint, authoritative ledger identity, canonical baseline stamp and
  baseline fingerprint (the exact forecast record, P9-CP95C2A-BASELINE-RECORD) are
  required. They are compared with the in-run preflight before any provider client is
  built, and again immediately before the request, on the client's own key, a fresh
  ledger-identity read and a fresh baseline. Research transactions must run as
  ``diski9_research`` (verified on the transaction; no owner or superuser fallback). Any
  missing, malformed or mismatched value refuses before a request is sent.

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
import re
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from diski9.match_research import budget as _budget

# Cumulative C2 programme controls across C2a and C2b: single authority in
# ``research_eval.programme`` (US$12 review threshold, US$15 ceiling since 8 Dec 2026)
from diski9.research_eval.programme import (
    C2_PROGRAMME_CEILING_USD,
    C2_PROGRAMME_START,
    C2_REVIEW_THRESHOLD_USD,
)

REPORT_SCHEMA = "c2a.investigation_report/1"
RUN_LOCK = "c2a-single-run.lock"
MIN_MIGRATION = "app_0013"
CLOSED_PORT_URL = "http://127.0.0.1:9/"
# The renderer-safe shell representation of CLOSED_PORT_URL for procedures (CP9.5-C2a URL
# copy-path correction; R6 retrospective section 5). It evaluates to exactly CLOSED_PORT_URL
# in POSIX shells (zsh, bash) but contains no contiguous "http://", so Markdown renderers
# cannot autolink it and a rendered copy cannot paste a link-formatted value. Documentation
# only: the runtime always overwrites the base URL (isolate_process_environment) and
# preflight check 13 verifies it, whatever the shell passed in.
CLOSED_PORT_URL_SHELL = '"http""://127.0.0.1:9/"'
DEFAULT_CREDENTIALS = Path("~/.config/diski9/lucy-spike.env").expanduser()
TRUTHY = ("1", "true", "yes")
# SDK settings that could silently redirect requests or bill another organisation/project
PROVIDER_ROUTING_OVERRIDES = ("OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID")

# CP9.5-C2a U6: the effective application monthly ceiling for C2a calibration (exact).
# CP9.6 (P9-CEILING-20): the C2/C3 calibration programme is closed; its runners (c2a,
# c2b_run, c3l_run) keep the historical US$10 pin, now read from the single budget
# authority, so they reproduce their records and are not reused for future verification
# (which runs under the US$20 ceiling, a per-run owner cap and the informational review
# point, ``budget.MONTHLY_REVIEW_POINT_USD``).
C2A_APPLICATION_CEILING_USD = _budget.HISTORICAL_APPLICATION_CEILING_USD
CONFIG_CHECK = ("configuration: investigation limits, reservation, abandonment threshold "
                "and timeouts agree with the limits authority")  # fmt: skip
RUNNING_CHECK = ("budget: no running research row for the owner (any period, legacy "
                 "included)")  # fmt: skip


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


# ------------------------------------------- bindings to the owner-reviewed preflight
# (R4 credential fingerprint, R5 authoritative ledger identity, R6 research role, and the
# canonical baseline stamp; owner-approved 6 Dec 2026, P9-CP95C2A-BIND)
RESEARCH_ROLE = "diski9_research"
LEDGER_SWITCH = (
    "the ledger database is not the authoritative ledger of the reviewed preflight; "
    "switching ledgers needs owner approval and reconciliation"
)
FINGERPRINT_RE = re.compile(r"^sha256:[0-9a-f]{12}$")
LEDGER_IDENTITY_RE = re.compile(r"^pg:[0-9]+/[A-Za-z0-9_]+$")
STAMP_RE = re.compile(
    r"^[0-9]+(\.[0-9]+)*\|([0-9]+)\|([0-9]+\.[0-9]{2})\|([0-9]+\.[0-9]{2})(\|[^|]+)?$"
)
# Binding to the exact reviewed forecast record (owner decision 6 Dec 2026,
# P9-CP95C2A-BASELINE-RECORD). Versioned: a change to the material is a new contract.
BASELINE_BINDING = "c2a.baseline-binding/1"
BASELINE_FP_RE = re.compile(r"\Abfp1:[0-9a-f]{64}\Z")  # \Z: no trailing newline
CONTENT_HASH_RE = re.compile(r"\A[0-9a-f]{64}\Z")
# CP9.5-C2a runtime safeguard correction (G1, owner decision D1): the evaluation requires an
# active account, the effective lucy.research entitlement and the owner role
C2A_FEATURE = "lucy.research"
C2A_ROLE = "owner"
AUTHORISATION_CHECK = ("authorisation: active account with effective lucy.research "
                       "entitlement and owner role")  # fmt: skip
BASELINE_CHANGED = ("the fixture baseline differs from the reviewed preflight; a new "
                    "owner-reviewed preflight is required")  # fmt: skip


@dataclass(frozen=True)
class Expected:
    """Values copied by the owner from the reviewed preflight. All three are required."""

    credential_fingerprint: str
    ledger_identity: str
    baseline_stamp: str
    baseline_fingerprint: str


def parse_expected(fingerprint, ledger_identity, baseline_stamp, baseline_fingerprint,
                   fixture_id) -> Expected:  # fmt: skip
    """Fail closed on any missing or malformed expected value (no value is echoed)."""
    problems = []
    if not isinstance(fingerprint, str) or not FINGERPRINT_RE.match(fingerprint):
        problems.append("--expected-credential-fingerprint is missing or malformed "
                        "(sha256: and 12 lower-case hex characters)")  # fmt: skip
    if not isinstance(ledger_identity, str) or not LEDGER_IDENTITY_RE.match(ledger_identity):
        problems.append("--expected-ledger-identity is missing or malformed (pg:<id>/<db>)")
    m = STAMP_RE.match(baseline_stamp) if isinstance(baseline_stamp, str) else None
    if m is None:
        problems.append("--expected-baseline-stamp is missing or malformed "
                        "(version|fixture|home|away)")  # fmt: skip
    elif str(fixture_id) != m.group(2):
        problems.append("--expected-baseline-stamp names a different fixture")
    if not isinstance(baseline_fingerprint, str) or not BASELINE_FP_RE.match(baseline_fingerprint):
        problems.append("--expected-baseline-fingerprint is missing or malformed "
                        "(bfp1: and 64 lower-case hex characters)")  # fmt: skip
    if problems:
        raise C2aRefused("; ".join(problems))
    return Expected(fingerprint, ledger_identity, baseline_stamp, baseline_fingerprint)


def stamp_goals(stamp: str) -> tuple[Decimal, Decimal] | None:
    m = STAMP_RE.match(stamp or "")
    return (Decimal(m.group(3)), Decimal(m.group(4))) if m else None


def compare_with_preflight(expected: Expected, pf: Preflight) -> None:
    """The in-run preflight must reproduce exactly what the owner reviewed."""
    if pf.facts.get("credential_fingerprint") != expected.credential_fingerprint:
        raise C2aRefused("the credential resolved for this run is not the one in the reviewed "
                         "preflight; a new owner-reviewed preflight is required")  # fmt: skip
    if pf.facts.get("ledger_identity") != expected.ledger_identity:
        raise C2aRefused(LEDGER_SWITCH)
    fx = pf.facts.get("fixture") or {}
    if (fx.get("stamp") != expected.baseline_stamp
            or fx.get("baseline_fingerprint") != expected.baseline_fingerprint):  # fmt: skip
        raise C2aRefused(BASELINE_CHANGED)


# ------------------------------------------ the exact forecast record behind State A
def rounded_goals(x) -> Decimal:
    """Two-place goals exactly as ``Baseline.from_starting_point`` rounds them."""
    return Decimal(str(round(float(x), 2)))


def forecast_record(store, fixture_id: int) -> dict:
    """The one active Goal Model forecast record behind the fixture's State A baseline:
    the football store's ``screener_results`` row that ``research_input.cached_payload``
    reads. Rows are append-only (a changed result supersedes the row and inserts a new
    one; only ``verified_at`` and ``superseded_at`` are ever updated), so the row id
    identifies one immutable calculation.

    Verified on every read, failing closed: exactly one active row; its stored content
    hash is well formed, equals the hash recorded inside the content **and** the hash
    recomputed from the content (``screener.engine.inputs_hash``); the content names this
    fixture; its request and data-cutoff times agree with the row's; the Goal Model
    provenance is present and current; and the estimate is complete. ``verified_at`` is
    deliberately excluded (a re-verification of identical content is not a new forecast).
    Returns ``{"ok", "reason", "record", "probabilities", "data_cutoff"}``; ``record`` is
    the human-readable binding material."""
    import math

    from sqlalchemy import select

    from diski9.db.schema import screener_results as t
    from diski9.football_tools.research_input import model_provenance
    from diski9.screener.engine import ENGINE_VERSION, inputs_hash

    def bad(why):
        return {"ok": False, "reason": why}

    try:
        with store.read() as conn:
            rows = conn.execute(select(
                t.c.id, t.c.basis, t.c.engine_version, t.c.as_of, t.c.cutoff,
                t.c.calculated_at, t.c.inputs_hash, t.c.payload).where(
                t.c.fixture_id == fixture_id, t.c.basis == "overall",
                t.c.engine_version == ENGINE_VERSION,
                t.c.superseded_at.is_(None))).all()  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - the type only
        return bad(f"the forecast record could not be read ({type(exc).__name__})")
    if len(rows) != 1:
        return bad("there is no single active forecast record for the fixture")
    r = rows[0]
    try:
        payload = json.loads(r.payload)
    except (TypeError, ValueError):
        return bad("the forecast record content is unreadable")
    if not isinstance(payload, dict):
        return bad("the forecast record content is malformed")
    if not (isinstance(r.inputs_hash, str) and CONTENT_HASH_RE.match(r.inputs_hash)):
        return bad("the forecast record content hash is missing or malformed")
    try:
        recomputed = inputs_hash(payload)
    except (TypeError, ValueError):
        recomputed = None
    if payload.get("inputs_hash") != r.inputs_hash or recomputed != r.inputs_hash:
        return bad("the forecast record content does not match its content hash")
    fx = payload.get("fixture")
    if not isinstance(fx, dict) or fx.get("id") != fixture_id:
        return bad("the forecast record belongs to another fixture")
    try:
        p_cutoff = datetime.fromisoformat(payload["cutoff"])
        p_as_of = datetime.fromisoformat(payload["as_of"])
    except (KeyError, TypeError, ValueError):
        return bad("the forecast record times are missing or malformed")
    times = (r.as_of, r.cutoff, r.calculated_at, p_cutoff, p_as_of)
    if any(not isinstance(x, datetime) or x.tzinfo is None for x in times):
        return bad("the forecast record times are missing or not timezone-aware")
    if p_cutoff != r.cutoff or p_as_of != r.as_of or not (
            r.cutoff <= r.as_of <= r.calculated_at):  # fmt: skip
        return bad("the forecast record times are inconsistent")
    prov = model_provenance(payload)
    if prov is None:
        return bad("the forecast record has missing or mismatched Goal Model provenance")
    g = payload.get("goal_model")
    eg = g.get("estimated_goals") if isinstance(g, dict) else None
    probs = g.get("probabilities") if isinstance(g, dict) else None
    if not (isinstance(g, dict) and g.get("available") is True and isinstance(eg, dict)
            and isinstance(probs, dict) and probs):  # fmt: skip
        return bad("the forecast record has no complete Goal Model estimate")
    goals = {}
    for side in ("home", "away"):
        v = eg.get(side)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            return bad("the forecast record estimated goals are missing or malformed")
        goals[side] = float(v)
    try:
        probabilities = {k: float(v) for k, v in probs.items()}
    except (TypeError, ValueError):
        return bad("the forecast record probabilities are malformed")
    record = {
        "contract": BASELINE_BINDING,
        "fixture_id": fixture_id,
        "record_id": r.id,
        "basis": r.basis,
        "engine_version": r.engine_version,
        "content_hash": r.inputs_hash,
        "as_of": r.as_of.isoformat(),
        "data_cutoff": r.cutoff.isoformat(),
        "calculated_at": r.calculated_at.isoformat(),
        "goal_model_version": prov[0],
        "params_hash": prov[1],
        # stored precision: the shortest exact representation of the stored float
        "estimated_goals": {s: repr(goals[s]) for s in ("home", "away")},
    }
    return {"ok": True, "reason": "ok", "record": record, "probabilities": probabilities,
            "data_cutoff": r.cutoff}  # fmt: skip


def baseline_fingerprint(record: dict, stamp: str) -> str:
    """``bfp1:`` + SHA-256 of the canonical JSON of the binding material (the verified
    record and the research stamp)."""
    material = dict(record, stamp=stamp)
    body = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return "bfp1:" + hashlib.sha256(body.encode()).hexdigest()


def bind_baseline(store, fixture_id: int, baseline) -> dict:
    """Read and verify the forecast record, check that the research baseline actually
    derives from it (version, parameter hash, two-place goals from the stored values,
    probabilities at stored precision, information cutoff) and fingerprint it.
    ``{"fingerprint": str | None, "record": dict | None, "problem": str | None, ...}``."""
    if getattr(baseline, "state", None) != "A":
        return {"fingerprint": None, "record": None,
                "problem": "the baseline is not State A"}  # fmt: skip
    rec = forecast_record(store, fixture_id)
    if not rec["ok"]:
        return {"fingerprint": None, "record": None, "problem": rec["reason"]}
    m = rec["record"]
    expected_goals = {s: rounded_goals(m["estimated_goals"][s]) for s in ("home", "away")}
    if (baseline.model_version != m["goal_model_version"]
            or baseline.model_params_hash != m["params_hash"]
            or dict(baseline.estimated_goals or {}) != expected_goals
            or dict(baseline.probabilities or {}) != rec["probabilities"]
            or baseline.information_cutoff != rec["data_cutoff"]
            or not isinstance(baseline.stamp, str) or not baseline.stamp):  # fmt: skip
        why = "the research baseline does not derive from the forecast record"
        return {"fingerprint": None, "record": m, "problem": why}
    return {"fingerprint": baseline_fingerprint(m, baseline.stamp), "record": m, "problem": None,
            "probabilities": rec["probabilities"], "data_cutoff": rec["data_cutoff"]}  # fmt: skip


def ledger_identity_of(repo) -> str | None:
    """The identity of the database the research transactions actually use: the cluster's
    system identifier and the database name, read inside a research transaction (the same
    repository, engine, role and connection path as budget checks, reservation and
    persistence), never inferred from the URL."""
    from sqlalchemy import text

    try:
        with repo._tx() as conn:
            sid, db = conn.execute(
                text("SELECT system_identifier, current_database() FROM pg_control_system()")
            ).one()
    except Exception:  # noqa: BLE001 - reported as unavailable; fails closed
        return None
    return f"pg:{sid}/{db}"


def research_role_probe(repo, user_id) -> dict:
    """Verify on an actual research transaction that it runs as ``diski9_research``
    (``SET LOCAL ROLE`` taken, not the connecting owner or a superuser), with the owner's
    row-level-security setting, the ledger privileges it needs, and a usable ledger read."""
    from sqlalchemy import text

    if getattr(repo, "db_role", None) != RESEARCH_ROLE:
        return {"ok": False, "effective_role": None,
                "reason": "the research repository is not bound to diski9_research"}  # fmt: skip
    try:
        with repo._tx() as conn:
            r = conn.execute(text(
                "SELECT current_user, r.rolsuper, r.rolbypassrls, "
                "has_table_privilege('match_research.usage_ledger', 'INSERT'), "
                "has_table_privilege('match_research.usage_ledger', 'SELECT'), "
                "has_table_privilege('match_research.runs', 'INSERT'), "
                "current_setting('match_research.user_id', true) "
                "FROM pg_roles r WHERE r.rolname = current_user")).one()  # fmt: skip
            conn.execute(text("SELECT count(*) FROM match_research.usage_ledger")).scalar()
    except Exception as exc:  # noqa: BLE001 - the type only; never a URL or value
        why = f"the research role could not be assumed or used ({type(exc).__name__})"
        return {"ok": False, "effective_role": None, "reason": why}
    role, sup, bypass, ins_l, sel_l, ins_r, uid = r
    problems = []
    if role != RESEARCH_ROLE:
        problems.append("the transaction does not run as diski9_research")
    if sup or bypass:
        problems.append("the effective role is a superuser or bypasses row-level security")
    if not (ins_l and sel_l and ins_r):
        problems.append("the research role lacks its ledger or run privileges")
    if uid != str(user_id):
        problems.append("the row-level-security owner setting is not the owner")
    return {"ok": not problems, "effective_role": role, "reason": "; ".join(problems) or "ok"}


class _PreSendGuard:
    """Wraps the investigation provider for the single run: immediately before the request
    it re-checks the client's credential fingerprint and that the request carries exactly
    the reviewed fixture and baseline. With the store, it also re-reads and re-verifies
    the forecast record, requires its fingerprint to be the reviewed one, and checks the
    baseline actually in the request against that record (two-place goals derived from
    the stored values, probabilities in the research input's canonical form of the stored
    values, information cutoff) and the
    request's own input fingerprint. Nothing is sent on a mismatch. Its last step (C2)
    re-authorises the owner from the application database; a refusal is a
    ``ProviderFailure("request", "not_authorised")``, settled ``not_sent``."""

    def __init__(self, inner, expected: Expected, fixture: dict, store=None, clock=None,
                 *, authorise=None, owner=None):  # fmt: skip
        self._inner, self._expected, self._fixture = inner, expected, fixture
        self._store, self._clock = store, clock
        self._authorise, self._owner = authorise, owner

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def research(self, request, *args, **kwargs):
        if client_key_fingerprint(self._inner) != self._expected.credential_fingerprint:
            raise C2aRefused("pre-send: the provider client's credential changed")
        ri = getattr(request, "research_input", None) or {}
        fx, base = ri.get("fixture") or {}, ri.get("baseline") or {}
        goals = stamp_goals(self._expected.baseline_stamp)
        try:
            eg = (Decimal(str(base["estimated_goals"]["home"])),
                  Decimal(str(base["estimated_goals"]["away"])))  # fmt: skip
        except (KeyError, TypeError, InvalidOperation):
            eg = None
        if (fx.get("fixture_id") != self._fixture.get("fixture_id")
                or fx.get("home_team") != self._fixture.get("home_team")
                or fx.get("away_team") != self._fixture.get("away_team")
                or base.get("state") != "A" or eg != goals):  # fmt: skip
            raise C2aRefused("pre-send: the request does not carry the reviewed fixture baseline")
        self._check_record(request, ri, base)
        self._reauthorise()  # C2: after the binding checks, immediately before dispatch
        result = self._inner.research(request, *args, **kwargs)
        # held in memory only, for the operator-local diagnostic (P9-C2A-RELIABILITY)
        self.original_output = getattr(result, "output", None)
        return result

    def _reauthorise(self) -> None:
        from diski9.match_research.provider import ProviderFailure
        from diski9.research_service.authorisation import ResearchNotAuthorised

        if self._authorise is None or self._owner is None:
            raise C2aRefused("pre-send: the owner's authorisation cannot be re-verified")
        try:
            self._authorise(self._owner)
        except ResearchNotAuthorised:
            raise ProviderFailure("request", "not_authorised") from None

    def _check_record(self, request, ri: dict, base: dict) -> None:
        from diski9.match_research import projection, sealing

        if self._store is None or self._clock is None:
            raise C2aRefused("pre-send: the forecast record cannot be re-verified")
        now = self._clock()
        fresh = fixture_facts(self._store, self._fixture.get("fixture_id"), now)
        got = fresh.get("baseline_fingerprint")
        if got is None or got != self._expected.baseline_fingerprint:
            raise C2aRefused("pre-send: the forecast record is not the reviewed one")
        rec = forecast_record(self._store, self._fixture.get("fixture_id"))
        m = fresh.get("forecast_record") or {}
        try:
            same = (
                rec["ok"] and rec["record"] == m
                and base.get("estimated_goals") == {
                    s: str(rounded_goals(m["estimated_goals"][s])) for s in ("home", "away")}
                # the research input's canonical form of the stored values (12 places)
                and base.get("probabilities") == sealing.plain(rec["probabilities"])
                and datetime.fromisoformat(base["information_cutoff"]) == rec["data_cutoff"]
                and request.input_fingerprint == projection.fingerprint(ri)
            )  # fmt: skip
        except (KeyError, TypeError, ValueError, AttributeError):
            same = False
        if not same:
            raise C2aRefused("pre-send: the request baseline is not the reviewed forecast record")


def _register_guard() -> None:
    """The guard performs no request itself: the synthetic authoriser's offline check
    examines the provider it wraps (the production path always uses the authoritative
    authoriser, which needs no offline check)."""
    from diski9.research_service.authorisation import register_provider_wrapper

    register_provider_wrapper(_PreSendGuard, "_inner")


_register_guard()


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
    from diski9.match_research.budget import BudgetConfig
    from diski9.match_research.limits import INVESTIGATION_LIMITS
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
        "max_output_tokens_note": "a ceiling including reasoning tokens, not a target",
        "deadline_s": s.deadline_s,
        "deadline_basis": "monotonic, from the reservation (reservation processing, worker "
        "setup and pre-dispatch authorisation included)",
        "abandon_after_s": BudgetConfig().abandon_after_s,
        "abandon_grace_s": INVESTIGATION_LIMITS.abandon_grace_s,
        "http_read_timeout_s": s.deadline_s,
        "limits_source": "diski9.match_research.limits.INVESTIGATION_LIMITS",
        "reserved_units": dict(pricing.INVESTIGATION_RESERVATION),
        "input_allowance_tokens": INVESTIGATION_LIMITS.input_allowance_tokens,
        "input_allowance_note": "a budgeting allowance for the reservation, not an "
        "enforceable provider input limit",
        "tool_call_reservation_note": "every allowed hosted tool call is reserved as a "
        "billable search (conservative assumption; billing semantics unverified)",
        "search_context_size": s.search_context_size,
        "client_max_retries": 0,
        "methodology_versions": {st: lifecycle.methodology_version(st) for st in "ABC"},
        "policy_version": policy.POLICY_VERSION,
        "findings_contract": FINDINGS_SCHEMA,
        "pricing_version": pricing.PRICING_VERSION,
        "safety_factor": str(pricing.SAFETY_FACTOR),
        "reservation_estimated_usd": est,
        "reservation_usd": reserved,
        "reservation_note": "a reservation calculated from the pinned assumptions, not a "
        "maximum provider charge: hosted search input is not capped by the provider, "
        "and reported costs above it are settled in full and flagged",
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

        user_id = _bound_owner(repo, user_id)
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
    open_res = budget.open_reserved(running)  # sealed reservations; legacy rows 0.60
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


def running_research(repo, user_id: str) -> list:
    """Provider metadata of every ``running`` research row of the owner, any period
    (read-only; nothing is reconciled)."""
    if hasattr(repo, "ledger"):  # offline repository
        return [r.provider for r in repo._rows.values()
                if str(r.user_id) == str(user_id) and r.status == "running"]  # fmt: skip
    from sqlalchemy import text

    owner = _bound_owner(repo, user_id)
    with repo._tx() as conn:  # explicit owner predicate, in addition to row-level security
        return [p for (p,) in conn.execute(text(
            "SELECT provider FROM match_research.runs WHERE status = 'running' "
            "AND user_id = :u"), {"u": owner})]  # fmt: skip


def _bound_owner(repo, user_id: str) -> str:
    """The repository's authenticated owner, which must be the owner asked about (never
    an identity supplied only by the caller)."""
    bound = getattr(repo, "user_id", None)
    if bound is None or str(user_id) != str(bound):
        raise C2aRefused("the research repository is not bound to this owner")
    return str(bound)


def static_config_problems() -> list[str]:
    """The fixed investigation configuration agrees with the limits authority (no runtime
    or client needed): settings, reservation units, abandonment threshold, the
    per-request timeouts the providers would apply, and the unchanged fact-check."""
    from diski9.match_research.budget import BudgetConfig
    from diski9.research_providers.openai_responses import (
        FACT_CHECK,
        INVESTIGATION,
        OpenAIResponsesProvider,
    )
    from diski9.research_service.settings import investigation_config_problems

    return investigation_config_problems(OpenAIResponsesProvider(None, INVESTIGATION),
                                         OpenAIResponsesProvider(None, FACT_CHECK),
                                         BudgetConfig())  # fmt: skip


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
    research_role: dict | None = None,
    ledger_identity: str | None = None,
    research_authorisation: dict | None = None,
    other_project_usage: str | None = None,
) -> Preflight:
    """Readiness without any provider request or write. Dependencies are passed in so
    the same logic runs against the owner's databases or offline test doubles.
    ``other_project_usage`` (P9-C2-RECONCILE): when stated, the live provider
    reconciliation against the ledger is a further gate (``programme.live_reconciliation``)."""
    from diski9.match_research.budget import BudgetConfig
    from diski9.research_service.settings import TrustedOwner

    p = Preflight()
    cfg = research_configuration()
    p.facts["configuration"] = cfg
    now = now or datetime.now(UTC)
    problems = static_config_problems()
    p.add(CONFIG_CHECK, not problems, "; ".join(problems) or "consistent")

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
    auth = research_authorisation if isinstance(research_authorisation, dict) else None
    p.facts["research_authorisation"] = auth
    p.add(AUTHORISATION_CHECK, bool(auth) and auth.get("ok") is True,
          (auth or {}).get("reason") or "not resolved")  # fmt: skip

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
    p.add(f"budget: application ceiling exactly the C2a US${C2A_APPLICATION_CEILING_USD}",
          ceiling is not None and ceiling == C2A_APPLICATION_CEILING_USD,
          f"{ceiling} USD" if ceiling is not None else "missing or invalid")  # fmt: skip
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

    role = research_role or {"ok": False, "effective_role": None,
                             "reason": "the research role was not verified"}  # fmt: skip
    p.facts["research_database_role"] = role.get("effective_role")
    p.add("research role: transactions run as diski9_research (no owner or superuser fallback)",
          role.get("ok"), role.get("reason", ""))  # fmt: skip
    p.facts["ledger_identity"] = ledger_identity
    p.add("ledger: authoritative identity read from the research transaction",
          isinstance(ledger_identity, str) and bool(LEDGER_IDENTITY_RE.match(ledger_identity)),
          ledger_identity or "unavailable")  # fmt: skip

    summary = None
    if research_repo is not None and owner is not None and ceiling is not None and role.get("ok"):
        from diski9.match_research.budget import BudgetRefused, classify_reservation

        try:
            running = running_research(research_repo, owner.user_id)
            for prov in running:
                classify_reservation(prov)  # fails closed on unknown provenance
            summary = research_repo.usage_summary(
                now, BudgetConfig(monthly_ceiling_usd=ceiling), user_id=owner.user_id
            )
        except BudgetRefused as exc:
            p.add("budget: every running research reservation can be established", False,
                  exc.detail or exc.reason)  # fmt: skip
        except C2aRefused as exc:
            p.add("budget: research repository bound to the authenticated owner", False,
                  str(exc))  # fmt: skip
        else:
            p.facts["running_research_rows"] = len(running)
            p.add(RUNNING_CHECK, not running, f"{len(running)} running")
    if summary is not None:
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
        p.add(f"budget: C2 cumulative + reservation within the US${C2_REVIEW_THRESHOLD_USD} "
              "review threshold",
              nxt <= C2_REVIEW_THRESHOLD_USD,
              f"{prog['cumulative_usd']} + {cfg['reservation_usd']} <= "
              f"{C2_REVIEW_THRESHOLD_USD}")  # fmt: skip
        p.add(
            f"budget: C2 cumulative + reservation within the US${C2_PROGRAMME_CEILING_USD} "
            "programme ceiling",
            nxt <= C2_PROGRAMME_CEILING_USD,
        )
        if other_project_usage is not None:
            from diski9.research_eval.programme import live_reconciliation

            rec = live_reconciliation(provider_month_to_date=provider_month_to_date_usd,
                                      other_usage=other_project_usage, programme=prog,
                                      now=now, ledger_identity=ledger_identity)  # fmt: skip
            p.facts["provider_reconciliation"] = rec
            p.add("finance: live provider reconciliation against the ledger", rec["ok"],
                  rec["result"])  # fmt: skip
    else:
        p.add("budget: application ledger read", False,
              "ledger, owner, ceiling or research role unavailable")  # fmt: skip

    if fixture_id is not None and store is not None:
        fx = fixture_facts(store, fixture_id, now)
        p.facts["fixture"] = fx
        p.add("fixture: State A with a valid Goal Model baseline", fx.get("state") == "A",
              fx.get("unavailable_reason") or fx.get("state") or "")  # fmt: skip
        p.add("fixture: kickoff not passed", fx.get("kickoff_in_future"))
        bfp = fx.get("baseline_fingerprint")
        p.add("fixture: baseline bound to one verified forecast record (fingerprint)",
              bool(bfp), fx.get("baseline_binding_problem") or bfp or "")  # fmt: skip
    p.facts["values_for_run"] = {  # copied by the owner into ``run`` after review
        "--expected-credential-fingerprint": p.facts.get("credential_fingerprint"),
        "--expected-ledger-identity": ledger_identity,
        "--expected-baseline-stamp": (p.facts.get("fixture") or {}).get("stamp"),
        "--expected-baseline-fingerprint": (p.facts.get("fixture") or {}).get(
            "baseline_fingerprint"
        ),
    }
    return p


def fixture_facts(store, fixture_id: int, now: datetime) -> dict:
    from diski9.football_tools.research_input import prepare_research

    res, ctx = prepare_research(store, fixture_id)
    if ctx is None:
        return {"fixture_id": fixture_id, "state": None, "unavailable_reason": res.reason}
    b = ctx.baseline
    bound = bind_baseline(store, fixture_id, b)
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
        # the exact forecast record and its fingerprint (P9-CP95C2A-BASELINE-RECORD)
        "forecast_record": bound["record"],
        "baseline_fingerprint": bound["fingerprint"],
        "baseline_binding_problem": bound["problem"],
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


def authorise_run(runtime, owner):
    """Gate B: the runtime carries the C2a policy (lucy.research and the owner role) and
    the owner is authorised now, from the application database; the repository is bound
    to the same owner. Refuses (``C2aRefused``) before any lock, row or reservation."""
    from diski9.research_service.authorisation import ResearchNotAuthorised
    from diski9.research_service.settings import check_authoriser, require_repository_owner

    auth = getattr(runtime, "authorise", None)
    if (
        getattr(auth, "feature", None) != C2A_FEATURE
        or getattr(auth, "require_role", None) != C2A_ROLE
    ):
        raise C2aRefused("authorisation: the C2a runtime must require lucy.research and the "
                         "owner role")  # fmt: skip
    try:
        require_repository_owner(runtime.repo_for(owner), owner, check_authoriser(runtime))
    except ResearchNotAuthorised as exc:
        raise C2aRefused(f"authorisation: {exc.reason}") from None
    result = auth.check(owner)
    if not result.ok:
        raise C2aRefused(f"authorisation: {result.reason}")
    return result


def _final_running_gate(runtime, owner) -> None:
    """U3: refuse (never reconcile) when any research row of the owner is running or a
    running row's reservation cannot be established. Repeated under the budget lock by
    ``investigate(exclusive=True)``."""
    from diski9.match_research.budget import BudgetRefused, classify_reservation

    try:
        running = running_research(runtime.repo_for(owner), owner.user_id)
        for prov in running:
            classify_reservation(prov)
    except BudgetRefused as exc:
        raise C2aRefused(f"running research reservation cannot be established: "
                         f"{exc.detail or exc.reason}") from None  # fmt: skip
    if running:
        raise C2aRefused(f"{len(running)} running research row(s) for the owner: separate "
                         "review is required (nothing is reconciled automatically)")  # fmt: skip


def run_one(*, runtime, owner, fixture_id: int, confirm: str, preflight_result: Preflight,
            out_dir: Path, expected: Expected, probe_ledger, probe_role,
            clock=time.monotonic) -> dict:  # fmt: skip
    """Exactly one investigation. Refuses unless the preflight is ready, ``confirm`` names
    the fixture as ``Home v Away`` and every value bound to the owner-reviewed preflight
    (credential fingerprint, ledger identity, baseline stamp, baseline fingerprint of the
    exact forecast record) still holds, with the research
    role in effect; never retries; always writes a report. Every refusal happens before
    any provider request."""
    from diski9.match_research.budget import BudgetConfig
    from diski9.research_service.investigate import investigate

    if not preflight_result.ready:
        failed = [c.name for c in preflight_result.checks if not c.ok]
        raise C2aRefused("preflight not ready: " + "; ".join(failed))
    fx = preflight_result.facts.get("fixture") or {}
    wanted = f"{fx.get('home_team')} v {fx.get('away_team')}"
    if fx.get("fixture_id") != fixture_id or confirm.strip() != wanted:
        raise C2aRefused(f"confirmation must be exactly {wanted!r} for fixture {fixture_id}")
    from diski9.research_providers.openai_responses import INVESTIGATION

    if (getattr(runtime.provider, "model", None) != preflight_result.facts["configuration"][
        "model"] or getattr(runtime.provider, "cfg", None) != INVESTIGATION):  # fmt: skip
        raise C2aRefused("the provider is not the accepted investigation configuration")
    from diski9.research_service.settings import investigation_config_problems

    problems = investigation_config_problems(runtime.provider,
                                             getattr(runtime, "fact_provider", None),
                                             runtime.config)  # fmt: skip
    if problems:
        raise C2aRefused("configuration: " + "; ".join(problems))
    if not isinstance(expected, Expected):
        raise C2aRefused("the values from the owner-reviewed preflight are required")
    compare_with_preflight(expected, preflight_result)
    used = client_key_fingerprint(runtime.provider)
    if used is None or used != preflight_result.facts.get("credential_fingerprint"):
        raise C2aRefused("the provider client's credential is not the one checked in preflight")
    if used != expected.credential_fingerprint:
        raise C2aRefused("the provider client's credential is not the one in the reviewed "
                         "preflight")  # fmt: skip
    ceiling = Decimal(preflight_result.facts["application_ledger_before"]["ceiling_usd"])
    if runtime.config.monthly_ceiling_usd != ceiling:
        raise C2aRefused("the runtime ceiling differs from the preflight ceiling")
    if ceiling != C2A_APPLICATION_CEILING_USD:
        raise C2aRefused(f"the application ceiling is not exactly US${C2A_APPLICATION_CEILING_USD}")
    role = probe_role()
    if not role.get("ok"):
        raise C2aRefused("research role: " + role.get("reason", "not verified"))
    identity_before = probe_ledger()
    if identity_before != expected.ledger_identity:
        raise C2aRefused(LEDGER_SWITCH)
    now = runtime.clock()
    fx_now = fixture_facts(runtime.store, fixture_id, now)
    if (fx_now.get("state") != "A" or fx_now.get("stamp") != expected.baseline_stamp
            or fx_now.get("baseline_fingerprint") is None
            or fx_now.get("baseline_fingerprint") != expected.baseline_fingerprint
            or fx_now.get("model_params_hash") != fx.get("model_params_hash")
            or fx_now.get("goal_model_version") != fx.get("goal_model_version")
            or not fx_now.get("kickoff_in_future")):  # fmt: skip
        raise C2aRefused(
            "the fixture baseline no longer matches the reviewed preflight (or "
            "kickoff has passed); a new owner-reviewed preflight is required"
        )
    authorisation = authorise_run(runtime, owner)  # B: before lock, row and reservation
    _final_running_gate(runtime, owner)  # U3: fresh read before the lock and reservation
    _acquire_run_lock(out_dir)
    repo = runtime.repo_for(owner)
    started_at = datetime.now(UTC)
    t0 = clock()
    error = None
    inner = runtime.provider
    guard = _PreSendGuard(inner, expected, fx_now, runtime.store, runtime.clock,
                          authorise=runtime.authorise, owner=owner)  # fmt: skip
    runtime.provider = guard
    try:
        # exclusive: the running-row gate is repeated under the budget lock, before any
        # reconciliation and before the reservation is inserted (U3)
        result = investigate(runtime, owner=owner, fixture_id=fixture_id, origin="text",
                             exclusive=True)  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - reported, never retried
        result, error = None, type(exc).__name__
    finally:
        runtime.provider = inner
    elapsed = clock() - t0
    after = repo.usage_summary(runtime.clock(), BudgetConfig(monthly_ceiling_usd=ceiling),
                               user_id=owner.user_id)  # fmt: skip
    rows = _ledger_rows(repo, result.run.id) if result and result.run else []
    start = preflight_result.facts["c2_programme_before"]["programme_start"]
    prog = programme_spend(repo, owner.user_id, start=start)
    sealed = (result.run.record or {}) if result is not None and result.run else {}
    sealed_base = sealed.get("baseline") or {}
    sealed_stamp = sealed_base.get("stamp")
    sealed_params = sealed_base.get("model_params_hash")
    fx_after = fixture_facts(runtime.store, fixture_id, runtime.clock())
    bindings = {
        "credential_fingerprint": {"expected": expected.credential_fingerprint,
                                   "in_run_preflight": preflight_result.facts.get(
                                       "credential_fingerprint"),
                                   "provider_client": used},
        "ledger_identity": {"expected": expected.ledger_identity, "before": identity_before,
                            "after": probe_ledger()},
        "baseline_stamp": {"expected": expected.baseline_stamp, "sealed": sealed_stamp,
                           "sealed_matches": sealed_stamp in (None, expected.baseline_stamp)},
        "baseline_fingerprint": {
            "expected": expected.baseline_fingerprint,
            "in_run_preflight": fx.get("baseline_fingerprint"),
            "before_investigation": fx_now.get("baseline_fingerprint"),
            "after_run": fx_after.get("baseline_fingerprint"),
            "forecast_record": fx_now.get("forecast_record"),
            "sealed_params_hash": sealed_params,
            "sealed_params_hash_matches": sealed_params in (
                None, (fx_now.get("forecast_record") or {}).get("params_hash")),
        },
        "research_role": role.get("effective_role"),
        "research_authorisation": {"preflight": preflight_result.facts.get(
            "research_authorisation"), "before_run": authorisation.facts()},
        "note": "the fingerprint shows credential consistency, not the OpenAI project identity",
    }  # fmt: skip
    report = build_report(preflight_result, result, error, elapsed, started_at, after, rows,
                          programme_after=prog, credential_fingerprint=used)  # fmt: skip
    report["bindings"] = _plain(bindings)
    report["original_response_diagnostic"] = write_original_response(
        getattr(guard, "original_output", None), sealed, out_dir, fixture_id
    )
    write_report(report, result, out_dir)
    return report


ORIGINAL_RESPONSE_MAX_BYTES = 200_000
ORIGINAL_RESPONSE_LABEL = ("ORIGINAL PROVIDER RESPONSE: private diagnostic only, not research "
                           "and never actionable")  # fmt: skip


def write_original_response(output, sealed: dict, out_dir: Path, fixture_id) -> dict:
    """Operator-local copy of the original provider response (P9-C2A-RELIABILITY), written
    only when the run was not accepted cleanly (invalid, rejected or recovered): a new
    0600 file beside the report, capped at 200 KB, identified by the digest the sealed
    record carries. No database or other copy is kept; delete it once reviewed."""
    from diski9.match_research.recovery import canonical, output_digest

    kind = (sealed or {}).get("outcome_kind")
    rec = (sealed or {}).get("recovery") or {}
    if output is None:
        return {"written": False, "reason": "no provider output was received"}
    if kind == "proposal_accepted" and not rec:
        return {
            "written": False,
            "reason": "accepted without recovery: the sealed proposal is the response",
        }
    digest = output_digest(output)
    sealed_digest = (((sealed or {}).get("invalid_output_diagnostic") or {}).get("output")
                     or (rec.get("original") or {}).get("output") or {}).get("sha256")  # fmt: skip
    text = canonical(output)
    data = text.encode()
    truncated = len(data) > ORIGINAL_RESPONSE_MAX_BYTES
    body = {
        "label": ORIGINAL_RESPONSE_LABEL,
        "run_id": (sealed or {}).get("run_id"),
        "outcome_kind": kind,
        "recovery_status": rec.get("status"),
        "sha256": digest["sha256"],
        "bytes": digest["bytes"],
        "truncated": truncated,
        "content": (
            data[:ORIGINAL_RESPONSE_MAX_BYTES].decode(errors="ignore") if truncated else output
        ),  # fmt: skip
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"c2a-fixture{fixture_id}.original-response.json"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return {"written": False, "reason": f"{path.name} already exists (not overwritten)",
                "sha256": digest["sha256"]}  # fmt: skip
    with os.fdopen(fd, "w") as f:
        json.dump(body, f, indent=1, sort_keys=True, default=str)
    return {"written": True, "file": path.name, "mode": "0600", "sha256": digest["sha256"],
            "bytes": digest["bytes"], "truncated": truncated,
            "matches_sealed_digest": sealed_digest == digest["sha256"] if sealed_digest else None,
            "retention": "operator-local only; delete once reviewed; never uploaded with the "
            "report unless the owner chooses to"}  # fmt: skip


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
            "recovery": _recovery_summary((rec or {}).get("recovery")),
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
            "dispatch": (tel or {}).get("dispatch"),
        },
        "research_authorisation": pf.facts.get("research_authorisation"),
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


def _recovery_summary(rc) -> dict | None:
    if not rc:
        return None
    return {"status": rc.get("status"), "refusal": rc.get("refusal"),
            "repairs": len(rc.get("repairs") or []),
            "removed_effects": rc.get("removed_effects"),
            "excluded_evidence": rc.get("excluded_evidence"),
            "evidence_total": rc.get("evidence_total"),
            "original_reason_codes": (rc.get("original") or {}).get("reason_codes"),
            "parameters": rc.get("parameters")}  # fmt: skip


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
    md += _recovery_md(report)
    md += _analytics_md(report["deterministic_analytics"])
    if run is not None and run.record is not None:
        md.append(report_md.render(run, title="Research output (sealed record)"))
    else:
        md.append("No research record was produced; see the outcome above.")
    mpath.write_text("\n".join(md))
    return jpath, mpath


def _recovery_md(report: dict) -> list[str]:
    rc = ((report.get("outcome") or {}).get("recovery")) or None
    diag = report.get("original_response_diagnostic") or {}
    out = []
    if rc:
        out += ["## Recovery", "",
                f"Status: **{rc['status']}**"
                + (f" (refused: {rc['refusal']})" if rc.get("refusal") else ""), "",
                f"Original reason codes: {', '.join(rc.get('original_reason_codes') or [])}",
                f"Repairs: {rc['repairs']}; effects removed: {rc['removed_effects']}; evidence "
                f"excluded: {', '.join(rc.get('excluded_evidence') or []) or 'none'} of "
                f"{rc.get('evidence_total')} items.",
                "The sealed proposal is the recovered proposal; every repair is listed in the "
                "sealed record's recovery section.", ""]  # fmt: skip
    if diag.get("written"):
        out += [f"Original provider response (diagnostic only, not research): {diag['file']} "
                f"(0600, sha256 {diag['sha256'][:12]}..., matches sealed digest: "
                f"{diag.get('matches_sealed_digest')}). Delete it once reviewed.", ""]  # fmt: skip
    return out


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
    engine = rev = owner_exists = repo = identity = authoriser = authorisation = None
    role = {"ok": False, "effective_role": None, "reason": "no application database or owner"}
    if ok:
        engine = make_app_engine(BackendDatabaseSettings())
        rev = migrate.current(os.environ["DISKI9_APP_DATABASE_URL"])
        with engine.connect() as conn:
            if getattr(args, "owner_user_id", None):
                owner_exists = conn.execute(text("SELECT count(*) FROM app.users WHERE "
                                                 "id::text = :u"), {"u": args.owner_user_id}
                                            ).scalar() == 1  # fmt: skip
        if getattr(args, "owner_user_id", None):
            from diski9.research_service.authorisation import EntitlementAuthoriser

            # the authoritative authoriser (application engine, fresh read-only
            # transaction per check); never a synthetic one on this path
            authoriser = EntitlementAuthoriser(engine, feature=C2A_FEATURE,
                                               require_role=C2A_ROLE)  # fmt: skip
            authorisation = authoriser.check(args.owner_user_id).facts()
        if getattr(args, "owner_user_id", None) and owner_exists:
            # always the research role: there is no fallback to the connecting owner (R6)
            repo = PostgresResearchRepository(engine, user_id=args.owner_user_id,
                                              db_role=RESEARCH_ROLE)  # fmt: skip
            role = research_role_probe(repo, args.owner_user_id)
            identity = ledger_identity_of(repo) if role["ok"] else None
    return {"store": store, "engine": engine, "rev": rev, "owner_exists": owner_exists,
            "repo": repo, "role": role, "ledger_identity": identity,
            "key_source": key_source, "authoriser": authoriser,
            "authorisation": authorisation}  # fmt: skip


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
        s.add_argument(
            "--other-project-usage",
            default=None,
            help="'none' when the provider project shows no other usage; enables "
            "the live provider reconciliation gate",
        )
        s.add_argument("--credentials-file", default=str(DEFAULT_CREDENTIALS))
        s.add_argument("--out-dir", default="c2a-output")
        if name == "run":
            s.add_argument("--confirm", required=True, help='exactly "Home v Away"')
            s.add_argument(
                "--expected-credential-fingerprint",
                default=None,
                help="from the owner-reviewed preflight (values_for_run)",
            )
            s.add_argument(
                "--expected-ledger-identity",
                default=None,
                help="from the owner-reviewed preflight (values_for_run)",
            )
            s.add_argument(
                "--expected-baseline-stamp",
                default=None,
                help="from the owner-reviewed preflight (values_for_run)",
            )
            s.add_argument(
                "--expected-baseline-fingerprint",
                default=None,
                help="from the owner-reviewed preflight (values_for_run)",
            )
    c = sub.add_parser("candidates")
    c.add_argument("--competition", default="Premier League")
    sub.add_parser("owners")
    args = ap.parse_args(argv)
    if args.cmd in ("candidates", "owners"):
        args.credentials_file, args.owner_user_id = None, None
    try:
        expected = None
        if args.cmd == "run":  # fail closed before anything else is loaded
            expected = parse_expected(args.expected_credential_fingerprint,
                                      args.expected_ledger_identity,
                                      args.expected_baseline_stamp,
                                      args.expected_baseline_fingerprint,
                                      args.fixture_id)  # fmt: skip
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
                       key_source=ctx["key_source"], git_state=_git_state(root),
                       research_role=ctx["role"],
                       ledger_identity=ctx["ledger_identity"],
                       research_authorisation=ctx["authorisation"],
                       other_project_usage=args.other_project_usage)  # fmt: skip
        if args.cmd == "preflight":
            print(json.dumps(pf.as_dict(), indent=1))
            return 0 if pf.ready else 2
        from diski9.research_service.settings import TrustedOwner, runtime_from_env

        owner = TrustedOwner(args.owner_user_id, established_by="research_session")
        if not pf.ready:  # refuse before building any client
            print(json.dumps(pf.as_dict(), indent=1))
            raise C2aRefused("preflight not ready")
        compare_with_preflight(expected, pf)  # before any provider client is built
        repo = ctx["repo"]
        rt = runtime_from_env(ctx["store"], lambda o: repo, authorise=ctx["authoriser"])
        rep = run_one(runtime=rt, owner=owner, fixture_id=args.fixture_id, confirm=args.confirm,
                      preflight_result=pf, out_dir=Path(args.out_dir), expected=expected,
                      probe_ledger=lambda: ledger_identity_of(repo),
                      probe_role=lambda: research_role_probe(repo, owner.user_id))  # fmt: skip
        print(json.dumps({k: rep[k] for k in ("outcome", "cost", "budget")}, indent=1))
        print(f"report written to {args.out_dir}/; stop here for owner review")
        return 0
    except C2aRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
