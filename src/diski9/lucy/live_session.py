"""Owner-side launcher for the controlled live Lucy session (CP9.6-F acceptance).

    uv run python -m diski9.lucy.live_session preflight [--your-view-apply]
    uv run python -m diski9.lucy.live_session start [--your-view-apply] [--development-rounds]
    uv run python -m diski9.lucy.live_session reconcile

``preflight`` checks everything that can be checked without a provider call or a LiveKit
connection: the credentials, the evaluation database and its migration, the owner
account, the month-to-date ledger and the session ceiling, the optional packages and the
football store copy. ``start`` runs the same checks, then starts the web app and the
text worker together with one shared session secret (Ctrl-C stops both). ``reconcile``
reads the ledger after the session.

Safeguards:

* Credentials come from ``~/.config/diski9/lucy-spike.env`` and only four names are
  passed on: ``OPENAI_API_KEY``, ``LIVEKIT_URL``, ``LIVEKIT_API_KEY`` and
  ``LIVEKIT_API_SECRET``. Voice keys (Deepgram, Cartesia) and any football-data key are
  never passed to either process. Nothing prints a value; checks report present/absent.
* The application database is the isolated evaluation database only (``diski9_phase9``,
  from ``~/.config/diski9/phase9-appdb.env``), and it must already be at ``app_0015`` or
  ``app_0016`` (this launcher never migrates anything).
* Your View applying (CP9.7 Stage 4, owner-approved Option 2) is off unless
  ``--your-view-apply`` is given. Then, and only then, the switch is set in the two child
  processes' environment for this session: the database must be at ``app_0016`` with the
  application tables present, the connected database must report itself as
  ``diski9_phase9``, and the main checkout's ``.env`` must not turn applying on. It is
  never written to any file; it ends when the session's processes stop. ``reconcile``
  reports the applications made since the session started and checks each against the
  saved Your View.
* Development rounds (CP9.7 Stage 4B, owner-approved Option B) are hidden unless
  ``--development-rounds`` is given: then ``DISKI9_SHOW_DEVELOPMENT_ROUNDS=1`` is set in the
  two child processes only, so the Weekly Challenge pages and Lucy's portfolio tools see the
  same evaluation round (synthetic market prices). Never inherited, never written to a file,
  refused in production by the app and the worker.
* The session ceiling is enforced by the existing monthly ceiling: it is set to the
  month-to-date committed amount plus the session cap (US$3.00), never above the
  authorised US$20 (``require_authorised_ceiling``).
* Sign-in settings come from the main checkout's ``.env`` by an allowlist (Supabase Auth
  and the app's session keys only; never its database URL or any provider key).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

HOME = Path.home()
CREDENTIALS = HOME / ".config" / "diski9" / "lucy-spike.env"
APPDB_ENV = HOME / ".config" / "diski9" / "phase9-appdb.env"
MAIN_ENV = HOME / "Desktop" / "diski9" / ".env"
EVAL = HOME / "Diski9-Phase9-eval" / "lucy-live"
STORE = EVAL / "football.sqlite"
EVAL_DATABASE = "diski9_phase9"
ACCEPTED_MIGRATIONS = ("app_0015", "app_0016")
YOUR_VIEW_MIGRATION = "app_0016"  # the Your View application tables (Stage 2c+)
# the activation switch (``diski9.app.lucy_your_view.APPLY_FLAG``; not imported here so the
# launcher stays free of the Dash app; a test keeps the two equal)
YOUR_VIEW_APPLY_FLAG = "DISKI9_LUCY_YOUR_VIEW_APPLY"
# development-round visibility (``diski9.backend.dev_visibility.FLAG``; a test keeps them equal)
DEV_ROUNDS_FLAG = "DISKI9_SHOW_DEVELOPMENT_ROUNDS"
SESSION_CAP_USD = Decimal("3.00")
# The controlled acceptance session runs the default, most conservative activity limits
# (historical counting, one fact-check in flight). It does not decide the hosted private
# owner configuration (``private``), which needs its own owner decision (P9-C3M-LIMITS).
SESSION_LIMITS_PROFILE = "dev"
READINESS_TIMEOUT_S = 60
CIRCUIT_BREAKER_ERRORS = 3
WORKER_PORT = 8081  # the LiveKit agent's health server (``GET /`` is 503 until registered)
INIT_ERROR = "error initializing process"
INIT_OK = "process initialized"

LIVE_KEYS = ("OPENAI_API_KEY", "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")
# CP9.8 Stage B: passed on only with ``--voice`` (Talk), never otherwise
VOICE_KEYS = ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY", "LUCY_VOICE_ID")
VOICE_MODULES = ("livekit.plugins.deepgram", "livekit.plugins.cartesia",
                 "livekit.plugins.silero", "livekit.plugins.turn_detector")  # fmt: skip
AUTH_KEYS = ("DISKI9_APP_SECRET_KEY", "DISKI9_APP_TOKEN_ENCRYPTION_KEY",
             "DISKI9_APP_SITE_URL", "DISKI9_APP_TERMS_VERSION",
             "DISKI9_APP_COOKIE_SECURE")  # fmt: skip
AUTH_PREFIX = "DISKI9_SUPABASE_"
# never inherited by either process from the owner's shell
STRIP = ("OPENAI_", "LIVEKIT_", "DEEPGRAM", "CARTESIA", "API_FOOTBALL", "APIFOOTBALL",
         "API_SPORTS", "RAPIDAPI", "DISKI9_", "LUCY_", "PG")  # fmt: skip


# ---------------------------------------------------------------- pure helpers
def read_env_file(path: Path) -> dict[str, str]:
    """``KEY=VALUE`` lines (optional ``export``, quotes); comments and blanks ignored."""
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def live_credentials(values: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    """The four live keys, and the problems (names only, never values)."""
    creds = {k: values[k] for k in LIVE_KEYS if values.get(k)}
    problems = [f"{k} is missing" for k in LIVE_KEYS if k not in creds]
    if creds.get("LIVEKIT_URL") and not creds["LIVEKIT_URL"].startswith("wss://"):
        problems.append("LIVEKIT_URL must be a wss:// URL")
    return creds, problems


def voice_credentials(values: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    """The Talk keys (``--voice`` only), and the problems (names only, never values)."""
    creds = {k: values[k] for k in VOICE_KEYS if values.get(k)}
    return creds, [f"{k} is missing" for k in VOICE_KEYS if k not in creds]


def auth_settings(values: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in values.items()
            if k.startswith(AUTH_PREFIX) or k in AUTH_KEYS}  # fmt: skip


def probe_cap(raw) -> Decimal:
    """CP9.8: a lower cap for a separately authorised probe (Gate L1). Only ever LOWERS the
    session cap: positive and no higher than ``SESSION_CAP_USD``; anything else refuses."""
    try:
        cap = Decimal(str(raw))
    except Exception:  # noqa: BLE001
        raise ValueError("the cap must be a dollar amount") from None
    if not cap.is_finite() or cap <= 0 or cap > SESSION_CAP_USD:
        raise ValueError(f"the cap must be above 0 and at most US${SESSION_CAP_USD}")
    return cap.quantize(Decimal("0.01"))


def session_ceiling(committed_usd: Decimal, cap: Decimal = SESSION_CAP_USD) -> Decimal:
    """The month-to-date committed amount plus the session cap, never above the authorised
    application ceiling. Enforced by the existing monthly-ceiling check on every
    reservation."""
    from diski9.match_research.budget import APPLICATION_CEILING_USD

    return min(APPLICATION_CEILING_USD, (committed_usd + cap).quantize(Decimal("0.01")))


def migration_ok(current: str | None, your_view_apply: bool) -> bool:
    """``app_0015`` or ``app_0016`` for an ordinary session; exactly ``app_0016`` when the
    session applies Your View. Never anything else (this launcher never migrates)."""
    return current in ((YOUR_VIEW_MIGRATION,) if your_view_apply else ACCEPTED_MIGRATIONS)


def main_checkout_applies(values: Mapping[str, str]) -> bool:
    """Whether the main checkout's settings turn Your View applying on (they must not:
    production applying stays disabled; this launcher only reads that file)."""
    return values.get(YOUR_VIEW_APPLY_FLAG, "").strip() == "1"


def child_env(
    base: Mapping[str, str],
    *,
    creds: Mapping[str, str],
    auth: Mapping[str, str],
    appdb_url: str,
    store_url: str,
    secret: str,
    ceiling: Decimal,
    your_view_apply: bool = False,
    development_rounds: bool = False,
    voice_creds: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """The environment for the web app and the worker: the shell's environment without any
    provider, database or Lucy setting, then exactly the session's settings. The Your View
    switch is present only when this session asked for it (never inherited)."""
    env = {k: v for k, v in base.items() if not any(k.upper().startswith(s) for s in STRIP)}
    env.update(auth)
    env.update(creds)
    env.update({
        "DISKI9_APP_DATABASE_URL": appdb_url,
        "DISKI9_APP_ENVIRONMENT": "development",
        "DISKI9_DATABASE_URL": store_url,
        "LUCY_ENABLED": "1",
        "LUCY_RESEARCH_ENABLED": "1",  # the production runtime refuses without it
        "LUCY_LIMITS_PROFILE": SESSION_LIMITS_PROFILE,  # explicit; the default, unchanged
        "LUCY_TRANSPORT": "livekit",
        "LUCY_SESSION_SECRET": secret,
        "LUCY_MONTHLY_BUDGET_USD": str(ceiling),
        "DISKI9_JOBS_ENABLED": "0",
    })  # fmt: skip
    env.pop(YOUR_VIEW_APPLY_FLAG, None)  # already stripped (DISKI9_); never inherited
    env.pop(DEV_ROUNDS_FLAG, None)
    if your_view_apply:
        env[YOUR_VIEW_APPLY_FLAG] = "1"
    if development_rounds:
        env[DEV_ROUNDS_FLAG] = "1"
    if voice_creds:  # CP9.8 Stage B: Talk for this session only (``--voice``)
        env.update(voice_creds)
        env["LUCY_VOICE_ENABLED"] = "1"
    return env


def summarise(rows: list[dict]) -> dict:
    """Ledger rows of the session -> totals, unsettled lookups and overruns."""
    res = {r["units"].get("lookup_id") for r in rows
           if r["operation"] == "lookup" and r["units"].get("kind") == "reservation"}  # fmt: skip
    st = [r for r in rows if r["units"].get("kind") == "settlement"]
    settled = {r["units"].get("lookup_id") for r in st if r["operation"] == "lookup"}
    vres = {
        r["units"].get("lookup_id")
        for r in rows
        if r["operation"] in ("stt", "tts") and r["units"].get("kind") == "reservation"
    }
    vset = {r["units"].get("lookup_id") for r in st if r["operation"] in ("stt", "tts")}
    voice_usd = sum((Decimal(str(r["cap_relevant_usd"])) for r in st
                     if r["operation"] in ("stt", "tts")), Decimal(0))  # fmt: skip
    return {
        # CP9.8 Stage B: voice reservations (inside the same ceiling and session cap)
        "voice_reserved": len(vres),
        "unsettled_voice": sorted(x for x in vres - vset if x),
        "voice_charged_usd": str(voice_usd.quantize(Decimal("0.000001"))),
        "lookups_reserved": len(res),
        "lookups_settled": len(settled & res),
        "unsettled_lookups": sorted(x for x in res - settled if x),
        "research_settlements": sum(1 for r in st if r["operation"] == "research"),
        "overruns": sum(1 for r in st if r["units"].get("exceeded_reservation")),
        "charged_usd": str(
            sum((Decimal(str(r["cap_relevant_usd"])) for r in rows), Decimal(0)).quantize(
                Decimal("0.000001")
            )
        ),  # fmt: skip
    }


# ------------------------------------------------------------- live checks
def _say(ok: bool, text: str) -> bool:
    print(("OK      " if ok else "PROBLEM ") + text)
    return ok


def _engine(url: str):
    from diski9.backend.db import BackendDatabaseSettings, make_app_engine

    return make_app_engine(BackendDatabaseSettings(environment="development"), url=url)


def checks(your_view_apply: bool = False, development_rounds: bool = False,
           voice: bool = False, cap: Decimal | None = None) -> dict | None:  # fmt: skip
    """Every check that needs no provider call; None when anything fails."""
    ok = True
    for f in (CREDENTIALS, APPDB_ENV, MAIN_ENV):
        ok &= _say(f.is_file() and not f.is_symlink(), f"{f} exists")
    if not ok:
        return None
    if (CREDENTIALS.stat().st_mode & 0o077) or (APPDB_ENV.stat().st_mode & 0o077):
        ok &= _say(False, "credential and connection files are private (mode 600)")
    creds, problems = live_credentials(read_env_file(CREDENTIALS))
    for p in problems:
        ok &= _say(False, p)
    raw = read_env_file(CREDENTIALS)
    vcreds: dict[str, str] = {}
    if voice:  # CP9.8 Stage B: Talk (names only; values never printed)
        vcreds, vproblems = voice_credentials(raw)
        for p in vproblems:
            ok &= _say(False, p)
        _say(True, "live keys present: " + ", ".join(sorted(creds)) + "; voice keys present: "
             + ", ".join(sorted(vcreds)))  # fmt: skip
    else:
        _say(True, "live keys present: " + ", ".join(sorted(creds)) +
             " (voice keys never passed)")  # fmt: skip
    main_values = read_env_file(MAIN_ENV)
    auth = auth_settings(main_values)
    ok &= _say(any(k.startswith(AUTH_PREFIX) for k in auth), "sign-in settings found")
    ok &= _say(main_values.get(DEV_ROUNDS_FLAG, "").strip() != "1",
               "development rounds are not turned on in the main checkout's settings")  # fmt: skip
    ok &= _say(not main_checkout_applies(main_values),
               "Your View applying is not turned on in the main checkout's settings")  # fmt: skip
    appdb_url = read_env_file(APPDB_ENV).get("DISKI9_APP_DATABASE_URL", "")
    from sqlalchemy.engine import make_url

    ok &= _say(bool(appdb_url) and make_url(appdb_url).database == EVAL_DATABASE,
               f"application database is {EVAL_DATABASE}")  # fmt: skip
    ok &= _say(STORE.is_file(), f"football store copy at {STORE}")
    for mod in ("openai", "livekit.agents", "livekit.api", *(VOICE_MODULES if voice else ())):
        try:
            __import__(mod)
            _say(True, f"{mod} installed")
        except ImportError:
            ok &= _say(False, f"{mod} installed (uv sync --extra lucy --extra lucy-live"
                       + (" --extra lucy-voice)" if voice else ")"))  # fmt: skip
    if voice:
        ok &= _say(voice_prices_ok(), "voice prices approved and current (paid voice fails "
                   "closed until a reviewed commit approves verified prices)")  # fmt: skip
    if not ok:
        return None
    from diski9.backend.db import migrate

    current = migrate.current(appdb_url)
    needed = (YOUR_VIEW_MIGRATION,) if your_view_apply else ACCEPTED_MIGRATIONS
    ok &= _say(migration_ok(current, your_view_apply), f"database migration is {current} "
               f"(needs {' or '.join(needed)})")  # fmt: skip
    if ok and your_view_apply:
        ok &= _say(your_view_ready(appdb_url),
                   f"connected database reports itself as {EVAL_DATABASE} and has the Your "
                   "View application tables")  # fmt: skip
    owner, committed = _owner_and_month(appdb_url)
    ok &= _say(owner is not None, "one owner account with Lucy research access")
    if not ok:
        return None
    cap = SESSION_CAP_USD if cap is None else cap
    ceiling = session_ceiling(committed, cap)
    _say(True, f"month to date US${committed:.2f}; session ceiling US${ceiling:.2f} "
               f"(cap US${cap:.2f}, never above US$20)")  # fmt: skip
    _say(True, "Your View applying: ON for this session only, in " + EVAL_DATABASE
         if your_view_apply else "Your View applying: off (proposals preview only)")  # fmt: skip
    _say(True, "Development rounds: VISIBLE for this session only (synthetic odds, "
         "evaluation only)" if development_rounds else "Development rounds: hidden")  # fmt: skip
    _say(True, "Talk: ON for this session only (voice inside the same session cap)"
         if voice else "Talk: off (Chat only)")  # fmt: skip
    return {"creds": creds, "auth": auth, "appdb_url": appdb_url, "owner": owner,
            "committed": committed, "ceiling": ceiling,
            "your_view_apply": your_view_apply,
            "development_rounds": development_rounds, "voice_creds": vcreds,
            "cap": cap}  # fmt: skip


def voice_prices_ok() -> bool:
    from datetime import date

    from diski9.research_providers import voice_pricing

    try:
        voice_pricing.approved(date.today())
        return True
    except voice_pricing.VoicePricesNotApproved:
        return False


def your_view_ready(appdb_url: str) -> bool:
    """Fail closed: the server itself names the evaluation database, and both Your View
    application tables exist. Read-only; anything unexpected is not ready."""
    from sqlalchemy import text

    eng = _engine(appdb_url)
    try:
        with eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            name = conn.execute(text("SELECT current_database()")).scalar()
            tables = conn.execute(text(
                "SELECT to_regclass('match_research.your_view_applications') IS NOT NULL "
                "AND to_regclass('match_research.your_view_proposals') IS NOT NULL"
            )).scalar()  # fmt: skip
        return name == EVAL_DATABASE and bool(tables)
    except Exception:  # noqa: BLE001 - unknown means not ready
        return False
    finally:
        eng.dispose()


def _owner_and_month(appdb_url: str):
    from sqlalchemy import text

    from diski9.backend.repositories.match_research import PostgresResearchRepository
    from diski9.match_research.budget import BudgetConfig

    eng = _engine(appdb_url)
    try:
        with eng.connect() as conn:
            ids = conn.execute(text(
                "SELECT r.user_id FROM app.user_roles r JOIN app.entitlement_grants g "
                "ON g.user_id = r.user_id WHERE r.role = 'owner' AND g.feature_key = "
                "'lucy.research' AND g.revoked_at IS NULL")).scalars().all()  # fmt: skip
        ids = sorted({str(i) for i in ids})
        if len(ids) != 1:
            return None, Decimal(0)
        repo = PostgresResearchRepository(eng, user_id=ids[0])
        u = repo.usage_summary(datetime.now(UTC), BudgetConfig(), user_id=ids[0])
        return ids[0], Decimal(str(u.get("committed_usd") or 0))
    finally:
        eng.dispose()


# ------------------------------------------------------------------ commands
def cmd_preflight(args) -> int:
    print("Preflight: no provider call, no LiveKit connection, nothing written.")
    c = checks(getattr(args, "your_view_apply", False),
               getattr(args, "development_rounds", False),
               **({"voice": True} if getattr(args, "voice", False) else {}),
               **({"cap": args.cap} if getattr(args, "cap", None) else {}))  # fmt: skip
    return 0 if c is not None else 1


def _update_record(path: Path, **fields) -> None:
    """Add fields to this session's own record (atomic replace); never touches others."""
    data = json.loads(path.read_text())
    data.update(fields)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)


def _port_free(port: int, host: str = "127.0.0.1") -> bool:
    import socket

    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) != 0


def _http_status(url: str, headers: Mapping[str, str] | None = None) -> int | None:
    import urllib.error
    import urllib.request

    try:
        req = urllib.request.Request(url, headers=dict(headers or {}))
        with urllib.request.urlopen(req, timeout=2) as r:  # noqa: S310 - local URLs only
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:  # noqa: BLE001 - not answering yet
        return None


class _Monitor:
    """Consumes a child's output continuously on a thread (no pipe can fill and block
    the child), echoes it, keeps it as evidence and counts the worker's process-pool
    events."""

    def __init__(self, stream, log_path: Path | None, echo=print):
        import threading

        self.init_errors = 0
        self.initialized = 0
        self._lock = threading.Lock()
        self._stream, self._log_path, self._echo = stream, log_path, echo
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        log = open(self._log_path, "a", encoding="utf-8") if self._log_path else None  # noqa: SIM115
        try:
            for line in self._stream:
                with self._lock:
                    if INIT_ERROR in line:
                        self.init_errors += 1
                    elif INIT_OK in line:
                        self.initialized += 1
                if log:
                    log.write(line)
                    log.flush()
                self._echo(line.rstrip("\n"))
        finally:
            if log:
                log.close()

    def counts(self) -> tuple[int, int]:
        with self._lock:
            return self.init_errors, self.initialized


def _stop_group(procs: list, grace_s: float = 15.0) -> None:
    """Stop every child and its own process group (job processes included): SIGINT,
    then SIGTERM, then SIGKILL; returns once every group is gone."""
    import time

    def alive(pgid: int) -> bool:
        try:
            os.killpg(pgid, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False

    groups = [p.pid for p in procs]  # each child leads its own session (start_new_session)
    for sig, wait in ((signal.SIGINT, grace_s), (signal.SIGTERM, 5.0), (signal.SIGKILL, 5.0)):
        for g in groups:
            if alive(g):
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(g, sig)
        end = time.monotonic() + wait
        while time.monotonic() < end:
            for p in procs:
                p.poll()
            if not any(alive(g) for g in groups):
                break
            time.sleep(0.1)
        if not any(alive(g) for g in groups):
            break
    for p in procs:
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.wait(2)


def _worker_initialised(monitors) -> bool:
    """At least one LiveKit job process initialised and none failed to."""
    return bool(monitors) and all(m.counts()[0] == 0 and m.counts()[1] > 0 for m in monitors)


def supervise(
    children: list[tuple[str, list[str], bool]],
    env: Mapping[str, str],
    *,
    ready_checks,
    record: Path,
    ports: tuple[int, ...],
    timeout_s: float = READINESS_TIMEOUT_S,
    breaker: int = CIRCUIT_BREAKER_ERRORS,
    poll_s: float = 0.25,
    on_ready=None,
    echo=print,
) -> int:
    """Start the children, wait (bounded) until every readiness check passes, then keep
    watching until Ctrl-C. Stops everything on a failed start, an unexpected child exit
    or a worker process-initialisation error: before READY the first such error fails the
    start at once (READY is never declared after one); once ready, the session ends at
    the circuit breaker (``breaker`` errors in total). Returns 0 after a ready session
    ends with Ctrl-C, 1 otherwise."""
    import time

    stop = {"requested": False}

    def _request_stop(*_):
        stop["requested"] = True

    old = {s: signal.signal(s, _request_stop) for s in (signal.SIGINT, signal.SIGTERM)}
    procs, monitors = [], []
    ready_at, reason = None, None
    try:
        for name, cmd, capture in children:
            p = subprocess.Popen(
                cmd, env=dict(env), start_new_session=True,
                stdout=subprocess.PIPE if capture else None,
                stderr=subprocess.STDOUT if capture else None,
                text=True, errors="replace", bufsize=1,
            )  # fmt: skip
            procs.append(p)
            if capture:
                log = record.with_name(record.stem + f"-{name}.log")
                monitors.append(_Monitor(p.stdout, log, echo))
        started = time.monotonic()
        while reason is None:
            errors = sum(m.counts()[0] for m in monitors)
            if ready_at is None and errors:
                reason = f"startup_init_error ({errors} worker process-initialisation error(s))"
                break
            if errors >= breaker:
                reason = f"circuit_breaker ({errors} worker process-initialisation errors)"
                break
            exited = [
                n for (n, _, _), p in zip(children, procs, strict=True) if p.poll() is not None
            ]
            if exited:
                reason = f"unexpected exit: {', '.join(exited)}"
                break
            if stop["requested"]:
                reason = "owner_stop" if ready_at else "owner_stop_before_ready"
                break
            if ready_at is None:
                failed = [label for label, check in ready_checks if not check(monitors)]
                if not failed:
                    ready_at = datetime.now(UTC)
                    _update_record(record, ready_at=ready_at.isoformat())
                    if on_ready:
                        on_ready()
                elif time.monotonic() - started > timeout_s:
                    reason = f"readiness_timeout ({', '.join(failed)})"
                    break
            time.sleep(poll_s)
    finally:
        _stop_group(procs)
        for m in monitors:
            m.thread.join(5)
        for s, h in old.items():
            signal.signal(s, h)
        released = all(_port_free(p) for p in ports)
        at = datetime.now(UTC).isoformat()
        if ready_at:  # a session that became ready: how it ended
            _update_record(record, stopped_at=at, stop_reason=reason, ports_released=released)
        else:
            _update_record(record, failed_start={"reason": reason, "at": at},
                           ports_released=released)  # fmt: skip
    gone = "and their child processes ended"
    echo(f"STOPPED ({reason}): both services {gone}; ports "
         f"{'released' if released else 'STILL IN USE - check before restarting'}.")  # fmt: skip
    if ready_at and reason == "owner_stop":
        echo("Run: uv run --no-sync python -m diski9.lucy.live_session reconcile")
        return 0
    echo("FAILED TO START or stopped abnormally: nothing further runs. See the session "
         "record and the worker log beside it.")  # fmt: skip
    return 1


def cmd_buildcheck(_args) -> int:
    """Inside the exact session environment (run by ``start``): build the web service and
    the worker handler as the live processes will, and check the worker entrypoint is
    spawn-safe. The provider clients are constructed, never called; nothing is reserved;
    ``start`` runs this with a read-only database session."""
    from .production import web_service, worker_handler
    from .web import lucy_ready
    from .worker import require_spawnable

    try:
        svc = web_service()
        if not lucy_ready(svc):
            print("PROBLEM build check: the Lucy web runtime is not ready")
            return 1
        worker_handler()
        require_spawnable()
    except Exception as exc:  # noqa: BLE001 - reported by type only, never values
        print(f"PROBLEM build check failed: {type(exc).__name__}")
        return 1
    print("OK      build check: Lucy web runtime and worker handler built (no provider call); "
          "worker entrypoint is spawn-safe")  # fmt: skip
    return 0


def cmd_start(args) -> int:
    c = checks(getattr(args, "your_view_apply", False),
               getattr(args, "development_rounds", False),
               **({"voice": True} if getattr(args, "voice", False) else {}),
               **({"cap": args.cap} if getattr(args, "cap", None) else {}))  # fmt: skip
    if c is None:
        print("REFUSED: fix the problems above; nothing was started.")
        return 1
    busy = [p for p in (args.port, WORKER_PORT) if not _port_free(p)]
    if busy:
        print(f"REFUSED: port(s) {busy} already in use; nothing was started.")
        return 1
    EVAL.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC)
    marker = EVAL / f"session-{started:%Y%m%dT%H%M%SZ}.json"
    marker.write_text(json.dumps({"started_at": started.isoformat(), "owner": c["owner"],
                                  "ceiling_usd": str(c["ceiling"]),
                                  "committed_before_usd": str(c["committed"]),
                                  "your_view_apply": c["your_view_apply"],
                                  "development_rounds": c["development_rounds"],
                                  "session_cap_usd": str(c.get("cap", SESSION_CAP_USD)),
                                  "status": "starting"}))  # fmt: skip
    secret = secrets.token_urlsafe(48)
    env = child_env(os.environ, creds=c["creds"], auth=c["auth"], appdb_url=c["appdb_url"],
                    store_url=f"sqlite:///{STORE}", secret=secret,
                    ceiling=c["ceiling"], your_view_apply=c["your_view_apply"],
                    development_rounds=c["development_rounds"],
                    voice_creds=c.get("voice_creds") or None)  # fmt: skip
    check_env = {**env, "PGOPTIONS": "-c default_transaction_read_only=on"}
    rc = subprocess.run([sys.executable, "-m", "diski9.lucy.live_session", "buildcheck"],
                        env=check_env, timeout=180).returncode  # fmt: skip
    if rc != 0:
        _update_record(marker, failed_start={"reason": "build_check",
                                             "at": datetime.now(UTC).isoformat()})  # fmt: skip
        print("FAILED TO START: the build check failed; nothing was started.")
        return 1
    from .web import READY_HEADER, readiness_token

    token = readiness_token(secret.encode())
    web = f"http://127.0.0.1:{args.port}"
    checks_ = [
        ("web /healthz", lambda m: _http_status(f"{web}/healthz") == 200),
        (
            "Lucy runtime",
            lambda m: _http_status(f"{web}/lucy/ready", {READY_HEADER: token}) == 200,
        ),  # fmt: skip
        ("worker registered", lambda m: _http_status(f"http://127.0.0.1:{WORKER_PORT}/") == 200),
        ("worker process initialised", _worker_initialised),
    ]
    diski9 = shutil.which("diski9") or "diski9"
    print(f"Starting; waiting up to {READINESS_TIMEOUT_S} s for readiness "
          f"(session record {marker}).")  # fmt: skip

    def ready():
        print(f"READY. Open {web}/lucy and sign in. Ctrl-C stops both services.")
        if c["your_view_apply"]:
            print("Your View applying is ON for this session only; Ctrl-C ends it.")
        if c["development_rounds"]:
            print("Development rounds are VISIBLE for this session only (synthetic odds).")

    return supervise(
        [("web", [diski9, "serve", "--port", str(args.port)], False),
         ("worker", [sys.executable, "-m", "diski9.lucy.worker", "start"], True)],
        env, ready_checks=checks_, record=marker, ports=(args.port, WORKER_PORT),
        on_ready=ready,
    )  # fmt: skip


def cmd_reconcile(_args) -> int:
    from sqlalchemy import text

    markers = sorted(EVAL.glob("session-*.json"))
    if not markers:
        print("No session record found.")
        return 1
    m = json.loads(markers[-1].read_text())
    appdb_url = read_env_file(APPDB_ENV)["DISKI9_APP_DATABASE_URL"]
    eng = _engine(appdb_url)
    try:
        with eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            rows = [dict(r) for r in conn.execute(text(
                "SELECT operation, units, cap_relevant_usd, at FROM match_research.usage_ledger "
                "WHERE user_id = :u AND at >= :t ORDER BY id"),
                {"u": m["owner"], "t": m["started_at"]}).mappings()]  # fmt: skip
            acc = _accounting(conn, m, markers[-1], rows)
            runs = conn.execute(text(
                "SELECT status, count(*) FROM match_research.runs WHERE user_id = :u AND "
                "requested_at >= :t GROUP BY status"),
                {"u": m["owner"], "t": m["started_at"]}).all()  # fmt: skip
            turns = conn.execute(text(
                "SELECT count(*) FROM match_research.conversation_turns WHERE user_id = :u "
                "AND created_at >= :t"),
                {"u": m["owner"], "t": m["started_at"]}).scalar()  # fmt: skip
            yv = _your_view_since(conn, m["owner"], m["started_at"])
            # CP9.7 Stage 4C (R-4C-2): reassessment rejections since the start, as the
            # codes stored with their notices (no conversation content)
            diag = [
                [x for x in (r[0] or []) if str(x).startswith("diagnostic:")]
                for r in conn.execute(text(
                    "SELECT checked FROM match_research.conversation_turns WHERE user_id = :u "
                    "AND role = 'notice' AND created_at >= :t ORDER BY id"),
                    {"u": m["owner"], "t": m["started_at"]}).all()
            ]  # fmt: skip
    finally:
        eng.dispose()
    s = summarise(rows)
    print(json.dumps({**s, "research_runs": {k: v for k, v in runs},
                      "conversation_turns": turns, "session_cap_usd": str(SESSION_CAP_USD),
                      "your_view_apply": bool(m.get("your_view_apply")),
                      "development_rounds": bool(m.get("development_rounds")),
                      "your_view": yv,
                      "reassessment_diagnostics": [d for d in diag if d],
                      "conversation_accounting": acc},
                     indent=2, default=str))  # fmt: skip
    cap = Decimal(str(m.get("session_cap_usd") or SESSION_CAP_USD))  # a probe's lower cap
    ok = (not s["unsettled_lookups"] and not s["unsettled_voice"]
          and Decimal(s["charged_usd"]) <= cap)  # fmt: skip
    if acc["missing_or_partial"]:  # S6-R: a charged exchange without a saved exchange
        ok = False
        print(f"CHECK: {len(acc['missing_or_partial'])} charged conversation exchange(s) "
              f"without a saved exchange (US${acc['missing_usd']}); see "
              "conversation_accounting.missing_or_partial")  # fmt: skip
    ok &= yv is None or (
        not yv["not_persisted"] and (yv["applications"] == 0 or bool(m.get("your_view_apply")))
    )
    print("RECONCILED" if ok else "CHECK: unsettled lookups, the session cap was passed, or a "
          "Your View application is not reflected in the saved Your View or was made without "
          "this session's switch")  # fmt: skip
    return 0 if ok else 1


def _accounting(conn, m: dict, marker: Path, rows: list[dict]) -> dict:
    """S6-R: the session's conversation accounting (``lucy.accounting``): ledger lookups
    by purpose, charged conversation exchanges matched to saved exchanges, and (from the
    worker log beside the session record) sends refused before any turn. Read-only."""
    from sqlalchemy import text

    from .accounting import conversation_accounting

    turns = [dict(r) for r in conn.execute(text(
        "SELECT fixture_id, seq, role, checked, created_at FROM "
        "match_research.conversation_turns WHERE user_id = :u AND created_at >= :t "
        "AND (CAST(:e AS timestamptz) IS NULL OR created_at <= CAST(:e AS timestamptz)) "
        "ORDER BY fixture_id, seq"),
        {"u": m["owner"], "t": m["started_at"], "e": m.get("stopped_at")}).mappings()]  # fmt: skip
    log = marker.with_name(marker.stem + "-worker.log")
    text_ = log.read_text(errors="replace") if log.is_file() else None
    return conversation_accounting(rows, turns, text_)


def cmd_account(args) -> int:
    """S6-R: print the conversation accounting of a session (read-only)."""
    from sqlalchemy import text

    markers = sorted(EVAL.glob("session-*.json"))
    marker = Path(args.session) if args.session else (markers[-1] if markers else None)
    if marker is None or not marker.is_file():
        print("No session record found.")
        return 1
    m = json.loads(marker.read_text())
    eng = _engine(read_env_file(APPDB_ENV)["DISKI9_APP_DATABASE_URL"])
    try:
        with eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            # S6-R: this session only, from its start to its stop (a later session's
            # lookups and turns never count towards an earlier one)
            rows = [dict(r) for r in conn.execute(text(
                "SELECT operation, units, cap_relevant_usd, at FROM match_research.usage_ledger "
                "WHERE user_id = :u AND at >= :t AND (CAST(:e AS timestamptz) IS NULL "
                "OR at <= CAST(:e AS timestamptz)) ORDER BY id"),
                {"u": m["owner"], "t": m["started_at"],
                 "e": m.get("stopped_at")}).mappings()]  # fmt: skip
            acc = _accounting(conn, m, marker, rows)
    finally:
        eng.dispose()
    end = m.get("stopped_at") or "not stopped"
    print(f"INFO  session {marker.name}: {m['started_at']} to {end}")
    return print_accounting(acc, args.authorised)


def print_accounting(acc: dict, authorised: int | None = None) -> int:
    """The accounting as labelled lines (PASS / CHECK / INFO); 1 when anything needs a
    look. Shared by ``account`` and the S6 check scripts."""
    att = acc.get("owner_messages_attempted")
    print("INFO  owner messages attempted (observable at the worker): "
          + ("not observable (no worker log)" if att is None else str(att)))  # fmt: skip
    print(f"INFO  accepted for processing (conversation reservations): "
          f"{acc['accepted_for_processing']}")  # fmt: skip
    print(f"INFO  charged conversation exchanges: {acc['charged_exchanges']} "
          f"(US${acc['charged_usd']})")  # fmt: skip
    print(f"INFO  saved exchanges: {acc['saved_exchanges']}")
    rej = acc.get("rejected_or_expired_sends")
    print("INFO  sends refused before any turn (expired or not authorised; not charged): "
          + ("not observable" if rej is None else str(rej)))  # fmt: skip
    if acc.get("repeats_not_run") is not None:
        print(f"INFO  repeats not run again (not charged): {acc['repeats_not_run']}")
    for k, v in acc["by_purpose"].items():
        print(f"INFO  lookups by purpose: {k}: {v['lookups']} (US${v['usd']})")
    for r in acc["exchanges"]:
        print(f"      {r['at']}  {r['lookup']}  US${r['usd']}  {r['state']}"
              + (f" (matched by {r['matched_by']})" if r["matched_by"] else ""))  # fmt: skip
    bad = acc["missing_or_partial"]
    print(("PASS" if not bad else "CHECK") + f"  charged conversation exchanges without a "
          f"saved exchange: {len(bad)} (US${acc['missing_usd']})")  # fmt: skip
    ok = not bad and not acc["unsettled"]
    if acc["unsettled"]:
        print(f"CHECK  unsettled conversation lookups: {len(acc['unsettled'])}")
    if authorised is not None:
        n = acc["accepted_for_processing"]
        within = n <= authorised
        ok &= within
        print(("PASS" if within else "CHECK") + f"  owner messages processed: {n} of "
              f"{authorised} authorised (remaining {max(authorised - n, 0)}; charged "
              "exchanges count whether or not they were saved)")  # fmt: skip
    return 0 if ok else 1


def _your_view_since(conn, owner: str, started_at: str) -> dict | None:
    """The Your View applications made since the session started, each checked against
    the saved Your View (its version is at least the application's ``version_after``).
    ``None`` before ``app_0016``. Read-only."""
    from sqlalchemy import text

    if not conn.execute(text(
            "SELECT to_regclass('match_research.your_view_applications')")).scalar():  # fmt: skip
        return None
    apps = [dict(r) for r in conn.execute(text(
        "SELECT a.id, a.fixture_id, a.source_kind, a.version_before, a.version_after, "
        "a.created_at, v.version AS saved_version FROM match_research.your_view_applications a "
        "LEFT JOIN app.your_view_adjustments v ON v.user_id = a.user_id "
        "AND v.fixture_id = a.fixture_id AND v.context_kind = a.context_kind "
        "WHERE a.user_id = :u AND a.created_at >= :t ORDER BY a.id"),
        {"u": owner, "t": started_at}).mappings()]  # fmt: skip
    proposals = {k: v for k, v in conn.execute(text(
        "SELECT status, count(*) FROM match_research.your_view_proposals WHERE user_id = :u "
        "AND updated_at >= :t GROUP BY status"), {"u": owner, "t": started_at}).all()}  # fmt: skip
    return {
        "applications": len(apps),
        "proposals": proposals,
        "rows": apps,
        "not_persisted": [
            a["id"]
            for a in apps
            if a["saved_version"] is None or a["saved_version"] < a["version_after"]
        ],  # fmt: skip
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m diski9.lucy.live_session")
    sub = p.add_subparsers(dest="cmd", required=True)
    yv_help = ("CP9.7 Stage 4 (owner-authorised sessions only): turn Your View applying on "
               "for this session, in diski9_phase9 at app_0016")  # fmt: skip
    dev_help = ("CP9.7 Stage 4 (owner-authorised sessions only): show development rounds "
                "(synthetic odds) to the pages and Lucy's portfolio tools for this "
                "session")  # fmt: skip
    pf = sub.add_parser("preflight")
    pf.add_argument("--your-view-apply", action="store_true", help=yv_help)
    pf.add_argument("--development-rounds", action="store_true", help=dev_help)
    voice_help = ("CP9.8 (owner-authorised Gate L1 only): Talk for this session; voice keys "
                  "are passed to the two processes only then; refused without approved "
                  "voice prices")  # fmt: skip
    pf.add_argument("--voice", action="store_true", help=voice_help)
    pf.set_defaults(func=cmd_preflight)
    s = sub.add_parser("start")
    s.add_argument("--port", type=int, default=8050)
    s.add_argument("--your-view-apply", action="store_true", help=yv_help)
    s.add_argument("--development-rounds", action="store_true", help=dev_help)
    s.add_argument("--voice", action="store_true", help=voice_help)
    cap_help = ("CP9.8 Gate L1 (when authorised): a LOWER session cap in US$ (at most the "
                "US$3.00 session cap)")  # fmt: skip
    s.add_argument("--cap", type=probe_cap, help=cap_help)  # refused cleanly if invalid
    pf.add_argument("--cap", type=probe_cap, help=cap_help)
    s.set_defaults(func=cmd_start)
    sub.add_parser("reconcile").set_defaults(func=cmd_reconcile)
    ac = sub.add_parser("account")  # S6-R: read-only conversation accounting
    ac.add_argument("--session", help="a session record (default: the latest)")
    ac.add_argument("--authorised", type=int, help="owner messages authorised")
    ac.set_defaults(func=cmd_account)
    sub.add_parser("buildcheck").set_defaults(func=cmd_buildcheck)  # run by start
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
