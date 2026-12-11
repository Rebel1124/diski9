"""Owner-side launcher for the controlled live Lucy session (CP9.6-F acceptance).

    uv run python -m diski9.lucy.live_session preflight
    uv run python -m diski9.lucy.live_session start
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
  from ``~/.config/diski9/phase9-appdb.env``), and it must already be at ``app_0015``
  (this launcher never migrates anything).
* The session ceiling is enforced by the existing monthly ceiling: it is set to the
  month-to-date committed amount plus the session cap (US$3.00), never above the
  authorised US$20 (``require_authorised_ceiling``).
* Sign-in settings come from the main checkout's ``.env`` by an allowlist (Supabase Auth
  and the app's session keys only; never its database URL or any provider key).
"""

from __future__ import annotations

import argparse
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
REQUIRED_MIGRATION = "app_0015"
SESSION_CAP_USD = Decimal("3.00")

LIVE_KEYS = ("OPENAI_API_KEY", "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")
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


def auth_settings(values: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in values.items()
            if k.startswith(AUTH_PREFIX) or k in AUTH_KEYS}  # fmt: skip


def session_ceiling(committed_usd: Decimal, cap: Decimal = SESSION_CAP_USD) -> Decimal:
    """The month-to-date committed amount plus the session cap, never above the authorised
    application ceiling. Enforced by the existing monthly-ceiling check on every
    reservation."""
    from diski9.match_research.budget import APPLICATION_CEILING_USD

    return min(APPLICATION_CEILING_USD, (committed_usd + cap).quantize(Decimal("0.01")))


def child_env(
    base: Mapping[str, str],
    *,
    creds: Mapping[str, str],
    auth: Mapping[str, str],
    appdb_url: str,
    store_url: str,
    secret: str,
    ceiling: Decimal,
) -> dict[str, str]:
    """The environment for the web app and the worker: the shell's environment without any
    provider, database or Lucy setting, then exactly the session's settings."""
    env = {k: v for k, v in base.items() if not any(k.upper().startswith(s) for s in STRIP)}
    env.update(auth)
    env.update(creds)
    env.update({
        "DISKI9_APP_DATABASE_URL": appdb_url,
        "DISKI9_APP_ENVIRONMENT": "development",
        "DISKI9_DATABASE_URL": store_url,
        "LUCY_ENABLED": "1",
        "LUCY_TRANSPORT": "livekit",
        "LUCY_SESSION_SECRET": secret,
        "LUCY_MONTHLY_BUDGET_USD": str(ceiling),
        "DISKI9_JOBS_ENABLED": "0",
    })  # fmt: skip
    return env


def summarise(rows: list[dict]) -> dict:
    """Ledger rows of the session -> totals, unsettled lookups and overruns."""
    res = {r["units"].get("lookup_id") for r in rows
           if r["operation"] == "lookup" and r["units"].get("kind") == "reservation"}  # fmt: skip
    st = [r for r in rows if r["units"].get("kind") == "settlement"]
    settled = {r["units"].get("lookup_id") for r in st if r["operation"] == "lookup"}
    return {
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


def checks() -> dict | None:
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
    _say(True, "live keys present: " + ", ".join(sorted(creds)) + " (voice keys never passed)")
    auth = auth_settings(read_env_file(MAIN_ENV))
    ok &= _say(any(k.startswith(AUTH_PREFIX) for k in auth), "sign-in settings found")
    appdb_url = read_env_file(APPDB_ENV).get("DISKI9_APP_DATABASE_URL", "")
    from sqlalchemy.engine import make_url

    ok &= _say(bool(appdb_url) and make_url(appdb_url).database == EVAL_DATABASE,
               f"application database is {EVAL_DATABASE}")  # fmt: skip
    ok &= _say(STORE.is_file(), f"football store copy at {STORE}")
    for mod in ("openai", "livekit.agents", "livekit.api"):
        try:
            __import__(mod)
            _say(True, f"{mod} installed")
        except ImportError:
            ok &= _say(False, f"{mod} installed (uv sync --extra lucy --extra lucy-live)")
    if not ok:
        return None
    from diski9.backend.db import migrate

    current = migrate.current(appdb_url)
    ok &= _say(current == REQUIRED_MIGRATION, f"database migration is {current} "
               f"(needs {REQUIRED_MIGRATION})")  # fmt: skip
    owner, committed = _owner_and_month(appdb_url)
    ok &= _say(owner is not None, "one owner account with Lucy research access")
    if not ok:
        return None
    ceiling = session_ceiling(committed)
    _say(True, f"month to date US${committed:.2f}; session ceiling US${ceiling:.2f} "
               f"(cap US${SESSION_CAP_USD:.2f}, never above US$20)")  # fmt: skip
    return {"creds": creds, "auth": auth, "appdb_url": appdb_url, "owner": owner,
            "committed": committed, "ceiling": ceiling}  # fmt: skip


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
def cmd_preflight(_args) -> int:
    print("Preflight: no provider call, no LiveKit connection, nothing written.")
    return 0 if checks() is not None else 1


def cmd_start(args) -> int:
    c = checks()
    if c is None:
        print("REFUSED: fix the problems above; nothing was started.")
        return 1
    EVAL.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC)
    marker = EVAL / f"session-{started:%Y%m%dT%H%M%SZ}.json"
    marker.write_text(json.dumps({"started_at": started.isoformat(), "owner": c["owner"],
                                  "ceiling_usd": str(c["ceiling"]),
                                  "committed_before_usd": str(c["committed"])}))  # fmt: skip
    env = child_env(os.environ, creds=c["creds"], auth=c["auth"], appdb_url=c["appdb_url"],
                    store_url=f"sqlite:///{STORE}", secret=secrets.token_urlsafe(48),
                    ceiling=c["ceiling"])  # fmt: skip
    diski9 = shutil.which("diski9") or "diski9"
    procs = [
        subprocess.Popen([sys.executable, "-m", "diski9.lucy.worker", "start"], env=env),
        subprocess.Popen([diski9, "serve", "--port", str(args.port)], env=env),
    ]
    print(f"Started. Open http://127.0.0.1:{args.port}/lucy and sign in. Ctrl-C stops both.")
    print(f"Session record: {marker}")
    try:
        while all(p.poll() is None for p in procs):
            signal.pause() if hasattr(signal, "pause") else procs[0].wait(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
        for p in procs:
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                p.kill()
    print("Stopped. Run: uv run python -m diski9.lucy.live_session reconcile")
    return 0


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
                "SELECT operation, units, cap_relevant_usd FROM match_research.usage_ledger "
                "WHERE user_id = :u AND at >= :t ORDER BY id"),
                {"u": m["owner"], "t": m["started_at"]}).mappings()]  # fmt: skip
            runs = conn.execute(text(
                "SELECT status, count(*) FROM match_research.runs WHERE user_id = :u AND "
                "requested_at >= :t GROUP BY status"),
                {"u": m["owner"], "t": m["started_at"]}).all()  # fmt: skip
            turns = conn.execute(text(
                "SELECT count(*) FROM match_research.conversation_turns WHERE user_id = :u "
                "AND created_at >= :t"),
                {"u": m["owner"], "t": m["started_at"]}).scalar()  # fmt: skip
    finally:
        eng.dispose()
    s = summarise(rows)
    print(json.dumps({**s, "research_runs": {k: v for k, v in runs},
                      "conversation_turns": turns, "session_cap_usd": str(SESSION_CAP_USD)},
                     indent=2))  # fmt: skip
    ok = not s["unsettled_lookups"] and Decimal(s["charged_usd"]) <= SESSION_CAP_USD
    print("RECONCILED" if ok else "CHECK: unsettled lookups or the session cap was passed")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m diski9.lucy.live_session")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight").set_defaults(func=cmd_preflight)
    s = sub.add_parser("start")
    s.add_argument("--port", type=int, default=8050)
    s.set_defaults(func=cmd_start)
    sub.add_parser("reconcile").set_defaults(func=cmd_reconcile)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
