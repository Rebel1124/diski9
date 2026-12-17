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
  month-to-date committed amount plus the session's explicitly authorised allowance
  (``--cap``, required; at most ``SESSION_CAP_USD``, US$10.00 since K6), never above the
  authorised application ceiling (US$30 since K6; ``require_authorised_ceiling``).
* Sign-in settings come from the main checkout's ``.env`` by an allowlist (Supabase Auth
  and the app's session keys only; never its database URL or any provider key).
* CP9.8 Gate L1 preparation - the evaluation programme (P9-CP98-L1-CAP). The programme
  maximum (US$5.5675, P9-CP97-4C-ACCEPT; US$6.50 from P9-CP98-L1-CORR-AUTH) was managed
  by session caps and reconciliation;
  ``preflight`` and ``start`` now establish it from the ledger, read-only: the recorded
  total (US$1.023722 before 14 Dec 2026 10:37:12 UTC, the CP9.7 programme anchor, plus every
  cap-relevant ledger amount since), every still-open reservation at its full amount (the
  most an unknown-usage settlement can charge) and any running research. The session's
  allowance (``--cap``) must fit inside both the remaining programme allowance and the
  remaining month (the application ceiling less month-to-date commitments); otherwise
  nothing starts and the owner decides. Programme maximum US$25.00 (P9-CP98-AUTH-25-35). The cap
  becomes the session ceiling as before, so the lowest
  applicable allowance is what every reservation is checked against.
* One evaluation session at a time: ``start`` holds a PostgreSQL advisory lock on the
  evaluation database for the whole session; a second ``start`` is refused, so no
  concurrent session can raise the ceiling for itself. A session never crosses a budget
  month (Africa/Johannesburg): ``start`` refuses within ``MONTH_MARGIN_H`` hours of the
  month end and stops the session ``MONTH_STOP_MIN`` minutes before it (month-to-date
  resets at the boundary, which would otherwise widen the ceiling).
* Talk sessions write a content-free timeline (``lucy.voice_timeline``) beside the
  session record; ``reconcile`` summarises it with the ledger.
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
# CP9.8 K6 (P9-CP98-K6, owner): the MAXIMUM allowance one evaluation session may be given
# (US$3.00 until K6). Never a default: every ``preflight`` and ``start`` names its own
# explicitly authorised allowance with ``--cap`` (at most this), and that allowance is also
# limited by what is left of the programme and of the month.
SESSION_CAP_USD = Decimal("10.00")
# the allowance approved for the standard representative Talk evaluation (US$2.50 until K6);
# it is passed as ``--cap 6.00`` when that evaluation is separately authorised
REPRESENTATIVE_TALK_ALLOWANCE_USD = Decimal("6.00")
# CP9.8 K6: the synthesis allowance of one evaluation session (``LUCY_SESSION_TTS_CHARS``,
# set only with ``--voice``; at most ``voice_budget.MAX_SESSION_TTS_CHARS``). Every chunk is
# still reserved against the session's monetary allowance first.
EVALUATION_SESSION_TTS_CHARS = 50_000
# CP9.7 evaluation programme (P9-CP97-4C-ACCEPT; carried into CP9.8 by P9-CP98-L1-CAP):
# the total recorded before the anchor plus every cap-relevant ledger amount since.
# US$5.5675 until 16 Dec 2026; US$6.50 from P9-CP98-L1-CORR-AUTH (owner); US$16.50 from
# P9-CP98-K6 (owner, 17 Dec 2026: US$10.00 more of programme capacity, the same programme -
# the anchor and every charge since it still count; a new month never replenishes it).
# US$25.00 from P9-CP98-AUTH-25-35 (owner, 17 Dec 2026: the same programme again - anchor,
# history and every charge since unchanged). Raising it does not authorise a paid session:
# each evaluation still needs its own authorisation and preflight.
PROGRAMME_MAX_USD = Decimal("25.00")
# earlier programme maxima, for the records only (never enforced again)
PREVIOUS_PROGRAMME_MAX_USD = (Decimal("5.5675"), Decimal("6.50"), Decimal("16.50"))
PROGRAMME_ANCHOR = "2026-12-14T10:37:12+00:00"
PROGRAMME_BEFORE_ANCHOR_USD = Decimal("1.023722")
SESSION_LOCK = "diski9.evaluation.session"  # one launcher session at a time
MONTH_MARGIN_H = 3  # start refused this close to the budget month end
MONTH_STOP_MIN = 10  # a running session stops this long before the month end
# The controlled acceptance session runs the default, most conservative activity limits
# (historical counting, one fact-check in flight). It does not decide the hosted private
# owner configuration (``private``), which needs its own owner decision (P9-C3M-LIMITS).
SESSION_LIMITS_PROFILE = "dev"
# CP9.8 (P9-CP98-DAILY-108, owner): the owner development and evaluation daily lookup
# allowance, set in this launcher's two processes through the existing trusted
# ``LUCY_DAILY_FACT_CHECKS`` override (the code default, 40, and every other runtime are
# unchanged). Ongoing for development and evaluation; not a production or public limit.
SESSION_DAILY_LOOKUPS = 108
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
    """CP9.8 (K6): the session's explicitly authorised allowance: positive and no higher than
    the ``SESSION_CAP_USD`` maximum; anything else refuses."""
    try:
        cap = Decimal(str(raw))
    except Exception:  # noqa: BLE001
        raise ValueError("the cap must be a dollar amount") from None
    if not cap.is_finite() or cap <= 0 or cap > SESSION_CAP_USD:
        raise ValueError(f"the cap must be above 0 and at most US${SESSION_CAP_USD}")
    return cap.quantize(Decimal("0.01"))


def session_ceiling(committed_usd: Decimal, cap: Decimal) -> Decimal:
    """The month-to-date committed amount plus the session's allowance, never above the
    authorised application ceiling. Enforced by the existing monthly-ceiling check on every
    reservation. K6: rounded DOWN to the ledger's precision, so the session can never be
    allowed even a fraction of a cent more than its allowance."""
    from decimal import ROUND_DOWN

    from diski9.match_research.budget import APPLICATION_CEILING_USD

    exact = (committed_usd + cap).quantize(Decimal("0.000001"), rounding=ROUND_DOWN)
    return min(APPLICATION_CEILING_USD, exact)


def programme_check(
    cap: Decimal,
    *,
    programme_spent: Decimal,
    open_usd: Decimal,
    month_committed: Decimal,
    running_research: int,
) -> tuple[dict, list[str]]:
    """Fail closed (P9-CP98-L1-CAP): the session cap must fit inside the remaining programme
    allowance (open reservations counted at their full amount) and the remaining month.
    Returns the figures and the problems (empty: the cap fits everything)."""
    from diski9.match_research.budget import APPLICATION_CEILING_USD

    q = Decimal("0.000001")
    prog_left = (PROGRAMME_MAX_USD - programme_spent - open_usd).quantize(q)
    month_left = (APPLICATION_CEILING_USD - month_committed).quantize(q)
    allowed = min(cap, prog_left, month_left, APPLICATION_CEILING_USD)
    problems = []
    if running_research:
        problems.append(f"{running_research} research run(s) still running")
    if cap > prog_left:
        problems.append(f"the cap US${cap:.2f} is more than the programme allowance left "
                        f"(US${prog_left})")  # fmt: skip
    if cap > month_left:
        problems.append(f"the cap US${cap:.2f} is more than the month allowance left "
                        f"(US${month_left})")  # fmt: skip
    figures = {"programme_max_usd": str(PROGRAMME_MAX_USD),
               "programme_spent_usd": str(programme_spent.quantize(q)),
               "open_reservations_usd": str(open_usd.quantize(q)),
               "programme_left_usd": str(prog_left), "month_committed_usd":
               str(month_committed.quantize(q)), "month_left_usd": str(month_left),
               "cap_usd": str(cap),
               "effective_allowance_usd": str(max(allowed, Decimal(0)))}  # fmt: skip
    return figures, problems


_FOREIGN = ("diski9.lucy.live_session", "diski9.lucy.worker", "diski9 serve")


def foreign_lucy_processes(ps_lines: list[str], own: set[int],
                           own_groups: frozenset[int] = frozenset()) -> list[int]:  # fmt: skip
    """Process ids of any other Lucy launcher, worker or web app (``ps -eo pid=,pgid=,args=``
    lines). ``own`` is this launcher and its parent; ``own_groups`` the process groups of the
    session's own children (each leads its own group, job processes included). Gate L1
    readiness: no competing process may spend from the evaluation ledger under a ceiling of
    its own."""
    out = []
    for line in ps_lines:
        parts = line.split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit() or not parts[1].isdigit():
            continue
        pid, pgid, args = int(parts[0]), int(parts[1]), parts[2]
        if pid in own or pgid in own_groups:
            continue
        if any(m in args for m in _FOREIGN):
            out.append(pid)
    return out


def _foreign_now(own_groups: frozenset[int] = frozenset()) -> list[int] | None:
    try:
        ps = subprocess.run(["ps", "-eo", "pid=,pgid=,args="], capture_output=True, text=True,
                            timeout=10, check=True).stdout.splitlines()  # fmt: skip
    except Exception:  # noqa: BLE001 - unknown means refuse
        return None
    return foreign_lucy_processes(ps, {os.getpid(), os.getppid()}, own_groups)


def month_end(now: datetime) -> datetime:
    """The end of the budget month containing ``now`` (the ledger's own month)."""
    from diski9.match_research.budget import BudgetConfig, periods

    return periods(now, BudgetConfig().timezone).month_end


def month_ok(now: datetime) -> bool:
    from datetime import timedelta

    return month_end(now) - now >= timedelta(hours=MONTH_MARGIN_H)


def migration_ok(current: str | None, your_view_apply: bool) -> bool:
    """``app_0015`` or ``app_0016`` for an ordinary session; exactly ``app_0016`` when the
    session applies Your View. Never anything else (this launcher never migrates)."""
    return current in ((YOUR_VIEW_MIGRATION,) if your_view_apply else ACCEPTED_MIGRATIONS)


def main_checkout_applies(values: Mapping[str, str]) -> bool:
    """Whether the main checkout's settings turn Your View applying on (they must not:
    production applying stays disabled; this launcher only reads that file)."""
    return values.get(YOUR_VIEW_APPLY_FLAG, "").strip() == "1"


def owner_profile_path() -> str | None:
    """CP9.8 K3: the owner's private profile, if one exists beside the evaluation records
    (``~/Diski9-Phase9-eval/owner_profile.json``). Only the path is passed on; the worker
    and web app validate it (``lucy.owner_profile``) and fall back to neutral."""
    from .owner_profile import DEFAULT_NAME

    p = EVAL.parent / DEFAULT_NAME
    return str(p) if p.is_file() else None  # validated (and refused) by the processes


# K2/K3 verification (owner review s.5): the owner's private profile, created and checked by
# the owner on the Mac. The template names no preference (a neutral profile until the owner
# edits it); the owner's user id is read from the evaluation database and written into the
# file only - never printed, logged or asked for.
PROFILE_TEMPLATE = {
    "preferred_name": None,
    "forms_of_address": [],
    "familiarity": "friendly",
    "banter": "light",
    "favourite_teams": [],
    "football_interests": [],
}


def profile_path() -> Path:
    from .owner_profile import DEFAULT_NAME

    return EVAL.parent / DEFAULT_NAME


def create_profile(path: Path, owner_user_id: str) -> str:
    """Create ``path`` owner-only from the outset (mode 600, exclusive create, no symlink
    followed), never replacing anything already there. Returns ``created`` or ``exists``."""
    from .owner_profile import SCHEMA_VERSION

    body = json.dumps({"version": SCHEMA_VERSION, "owner_user_id": owner_user_id,
                       **PROFILE_TEMPLATE}, indent=2) + "\n"  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    old = os.umask(0o077)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0), 0o600)  # fmt: skip
    except FileExistsError:
        return "exists"
    finally:
        os.umask(old)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(body)
    return "created"


def _profile_owner() -> str | None:
    if not APPDB_ENV.is_file():
        _say(False, f"{APPDB_ENV} exists")
        return None
    url = read_env_file(APPDB_ENV).get("DISKI9_APP_DATABASE_URL", "")
    from sqlalchemy.engine import make_url

    if not url or make_url(url).database != EVAL_DATABASE:
        _say(False, f"application database is {EVAL_DATABASE}")
        return None
    try:
        owner, _ = _owner_and_month(url)
    except Exception:  # noqa: BLE001 - unknown: nothing is written
        owner = None
    if owner is None:
        _say(False, "one owner account with Lucy research access")
    return owner


def cmd_profile_init(_args) -> int:
    """Create the private profile template (neutral: no name, no forms of address). Prints
    the path and status only; never the owner's id or any preference."""
    owner = _profile_owner()
    if owner is None:
        print("REFUSED: nothing was written.")
        return 1
    path = profile_path()
    if create_profile(path, owner) == "exists":
        print(f"{path} already exists; it was NOT changed. Check it with profile-check.")
        return 1
    print(f"Created {path} (owner-only, mode 600) with neutral settings. Edit it with "
          "nano, then run profile-check.")  # fmt: skip
    return 0


def cmd_profile_check(_args) -> int:
    """The profile's status only (``loaded``, ``missing`` or ``invalid:<reason>``)."""
    from .owner_profile import load

    owner = _profile_owner()
    if owner is None:
        return 1
    status = load(profile_path(), owner).status
    print(f"owner profile: {status}" + ("" if status == "loaded" else
                                       " (Lucy uses neutral settings)"))  # fmt: skip
    return 0 if status == "loaded" else 1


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
    timeline_path: str | None = None,
    owner_profile: str | None = None,
    session_started: str | None = None,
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
        "LUCY_DAILY_FACT_CHECKS": str(SESSION_DAILY_LOOKUPS),  # P9-CP98-DAILY-108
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
    if owner_profile is None:
        owner_profile = owner_profile_path()
    if owner_profile:  # CP9.8 K3: the private profile's location only (never its content)
        env["LUCY_OWNER_PROFILE"] = owner_profile
    if voice_creds:  # CP9.8 Stage B: Talk for this session only (``--voice``)
        env.update(voice_creds)
        env["LUCY_VOICE_ENABLED"] = "1"
        # K6: the evaluation synthesis allowance, counted across the session's Talk rooms
        env["LUCY_SESSION_TTS_CHARS"] = str(EVALUATION_SESSION_TTS_CHARS)
        if session_started:
            env["LUCY_EVAL_SESSION_STARTED_AT"] = session_started
        if timeline_path:  # Gate L1: the content-free timeline beside the session record
            env["LUCY_TIMELINE_PATH"] = timeline_path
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
    from diski9.match_research.budget import tts_characters

    return {
        # K6: synthesis characters the session's ledger accounts for (open ones in full)
        "synthesis_characters": tts_characters(rows),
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

    # Gate L1 readiness: the evaluation ledger is spent only by this session's processes
    main_db = main_values.get("DISKI9_APP_DATABASE_URL", "")
    ok &= _say(not main_db or make_url(main_db).database != EVAL_DATABASE,
               "the main checkout's settings do not use the evaluation database")  # fmt: skip
    foreign = _foreign_now()
    found = "" if foreign == [] else f" (found: {foreign or 'could not check'})"
    ok &= _say(foreign == [], "no other Lucy launcher, worker or web app is running" + found)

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
    if voice:  # CP9.8 Gate L1 readiness: the evaluation profile, stated
        ep = evaluation_profile()
        ok &= _say(ep["profile"] == "dev" and ep["chat_admission"] == 30
                   and ep["talk_admission"] == 45 and ep["daily_lookups"] == 108,
                   f"evaluation profile {ep['profile']}: Chat admitted below 30 and Talk below "
                   f"45 of one count per {ep['window_s']} s; {ep['daily_lookups']} lookups a "
                   "day")  # fmt: skip
        ok &= _say(voice_prices_ok(), "voice prices approved and current (paid voice fails "
                   "closed until a reviewed commit approves verified prices)")  # fmt: skip
        ok &= _say(turn_detector_ok(), "local turn detector registered, its model files on "
                   "this Mac, and it tells a finished question from an unfinished one "
                   "(synthetic sentences; no provider call)")  # fmt: skip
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
    if cap is None:  # K6: never a default allocation of the maximum
        _say(False, f"an explicitly authorised session allowance is given (--cap, at most "
             f"US${SESSION_CAP_USD})")  # fmt: skip
        return None
    try:
        pos = _programme(appdb_url, owner)
    except Exception:  # noqa: BLE001 - unknown means refuse
        _say(False, "evaluation programme read from the ledger")
        return None
    figures, pproblems = programme_check(cap, month_committed=committed, **pos)
    _say(True, f"programme US${figures['programme_spent_usd']} spent + US$"
               f"{figures['open_reservations_usd']} open of US${PROGRAMME_MAX_USD}: "
               f"US${figures['programme_left_usd']} left; month left US$"
               f"{figures['month_left_usd']}")  # fmt: skip
    for pr in pproblems:
        ok &= _say(False, pr + " - nothing starts; the owner decides (no limit is raised)")
    # K6 (preview readiness): every session, Chat or Talk, starts from a settled ledger
    ok &= _say(pos["open_usd"] == 0, "no open reservations in the ledger (every earlier "
               f"reservation settled; open US${pos['open_usd']})")  # fmt: skip
    if voice:  # CP9.8 Gate L1 readiness: today's lookups
        try:
            used = _lookups_today(appdb_url, owner)
        except Exception:  # noqa: BLE001 - unknown means refuse
            used = None
        if used is None:
            ok &= _say(False, "today's lookups read from the ledger")
        else:
            left, dproblems = daily_check(used, evaluation_profile()["daily_lookups"])
            ok &= _say(not dproblems, dproblems[0] if dproblems else
                       f"{left} of today's lookups left (Gate L1 needs "
                       f"{GATE_L1_MIN_LOOKUPS}; {used} used today)")  # fmt: skip
    if not pproblems:
        eff = figures["effective_allowance_usd"]
        _say(True, f"the cap US${cap:.2f} fits the programme, the month and the session "
                   f"cap (effective allowance US${eff})")  # fmt: skip
    now = datetime.now(UTC)
    ok &= _say(month_ok(now), f"at least {MONTH_MARGIN_H} h before the budget month ends "
               f"({month_end(now).isoformat()})")  # fmt: skip
    from diski9.match_research.budget import (
        APPLICATION_CEILING_USD,
        MONTHLY_REVIEW_POINT_USD,
        review_point_reached,
    )

    if review_point_reached(committed + cap):
        _say(True, f"NOTICE the US${MONTHLY_REVIEW_POINT_USD} monthly review point could be "
             "reached in this session (a notice, not a limit)")  # fmt: skip
    if not ok:
        return None
    ceiling = session_ceiling(committed, cap)
    _say(True, f"month to date US${committed:.6f}; session ceiling US${ceiling} "
               f"(allowance US${cap:.2f}, never above US${APPLICATION_CEILING_USD})")  # fmt: skip
    _say(True, "Your View applying: ON for this session only, in " + EVAL_DATABASE
         if your_view_apply else "Your View applying: off (proposals preview only)")  # fmt: skip
    _say(True, "Development rounds: VISIBLE for this session only (synthetic odds, "
         "evaluation only)" if development_rounds else "Development rounds: hidden")  # fmt: skip
    _say(True, "Talk: ON for this session only (voice inside the same allowance; synthesis "
         f"at most {EVALUATION_SESSION_TTS_CHARS:,} characters this session)"
         if voice else "Talk: off (Chat only: no recognition or synthesis; Chat still uses "
         "LiveKit's data channel)")  # fmt: skip
    return {"creds": creds, "auth": auth, "appdb_url": appdb_url, "owner": owner,
            "committed": committed, "ceiling": ceiling,
            "your_view_apply": your_view_apply,
            "development_rounds": development_rounds, "voice_creds": vcreds,
            "cap": cap, "programme": figures}  # fmt: skip


def turn_detector_ok() -> bool:
    """CP9.8 C2: ``voice_worker.detector_selfcheck`` (local only; never downloads)."""
    try:
        from .voice_worker import detector_selfcheck

        detector_selfcheck()
        return True
    except Exception:  # noqa: BLE001 - any failure: Talk must not start
        return False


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


def programme_position(conn, owner: str) -> dict:
    """Read-only ledger figures for :func:`programme_check`."""
    from sqlalchemy import text

    from diski9.match_research.budget import open_reserved

    def one(sql, **kw):
        return conn.execute(text(sql), {"u": owner, **kw}).scalar_one()

    since = Decimal(str(one(
        "SELECT coalesce(sum(cap_relevant_usd), 0) FROM match_research.usage_ledger "
        "WHERE user_id = :u AND at >= CAST(:t AS timestamptz)", t=PROGRAMME_ANCHOR)))  # fmt: skip
    open_ledger = Decimal(str(one(
        "SELECT coalesce(sum((r.units->>'reserved_usd')::numeric), 0) FROM "
        "match_research.usage_ledger r WHERE r.user_id = :u AND r.units->>'kind' = "
        "'reservation' AND r.units->>'charge_model' = 'usage_v2' AND NOT EXISTS (SELECT 1 "
        "FROM match_research.usage_ledger s WHERE s.user_id = :u AND s.units->>'kind' = "
        "'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id')")))  # fmt: skip
    running = [pv for (pv,) in conn.execute(text(
        "SELECT provider FROM match_research.runs WHERE status = 'running' AND user_id = :u"),
        {"u": owner})]  # fmt: skip
    return {"programme_spent": PROGRAMME_BEFORE_ANCHOR_USD + since,
            "open_usd": open_ledger + Decimal(str(open_reserved(running))),
            "running_research": len(running)}  # fmt: skip


def lookups_today(conn, owner: str, now: datetime | None = None) -> int:
    """CP9.8 Gate L1 readiness: the owner's lookup reservations today (Africa/Johannesburg),
    counted exactly as the daily limit counts them (``BudgetState.fact_checks_today``)."""
    from sqlalchemy import text

    from diski9.match_research.budget import BudgetConfig, periods

    per = periods(now or datetime.now(UTC), BudgetConfig().timezone)
    return int(conn.execute(text(
        "SELECT count(*) FROM match_research.usage_ledger WHERE user_id = :u AND "
        "operation = 'lookup' AND units->>'kind' = 'reservation' AND at >= :a AND at < :b"),
        {"u": owner, "a": per.day_start, "b": per.day_end}).scalar_one())  # fmt: skip


# Gate L1 needs this many lookups left today: the card's 32 turns, one spoken
# reassessment confirmed on screen and two fact-checks (P9-CP98-L1-READY2)
GATE_L1_MIN_LOOKUPS = 35


def evaluation_profile() -> dict:
    """The activity limits the session's two processes will run (the launcher sets
    ``LUCY_LIMITS_PROFILE`` and ``LUCY_DAILY_FACT_CHECKS`` and strips every other
    ``LUCY_*`` from the owner's shell)."""
    from diski9.match_research.budget import LIMITS_PROFILES

    p = LIMITS_PROFILES[SESSION_LIMITS_PROFILE]
    return {"profile": SESSION_LIMITS_PROFILE, "chat_admission": p["runaway_max_calls"],
            "talk_admission": p["talk_runaway_max_calls"], "window_s": p["runaway_window_s"],
            "daily_lookups": SESSION_DAILY_LOOKUPS,
            "conversation_counts_daily": p["count_conversation_lookups"]}  # fmt: skip


def daily_check(used: int, daily: int, need: int = GATE_L1_MIN_LOOKUPS) -> tuple[int, list]:
    """Lookups left today and the problem when fewer than ``need`` remain (never relaxed)."""
    left = max(0, daily - used)
    if left < need:
        return left, [f"only {left} of today's {daily} lookups are left (Gate L1 needs "
                      f"{need}); try another day - the daily limit is not raised"]  # fmt: skip
    return left, []


def _programme(appdb_url: str, owner: str) -> dict:
    from sqlalchemy import text

    eng = _engine(appdb_url)
    try:
        with eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            return programme_position(conn, owner)
    finally:
        eng.dispose()


def _lookups_today(appdb_url: str, owner: str) -> int:
    from sqlalchemy import text

    eng = _engine(appdb_url)
    try:
        with eng.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            return lookups_today(conn, owner)
    finally:
        eng.dispose()


def session_lock(appdb_url: str):
    """Take the one-evaluation-session lock (a PostgreSQL advisory lock on a dedicated
    connection, held until :func:`release_lock` or the process ends). None: another
    session holds it (or the database cannot say: refuse)."""
    from sqlalchemy import text

    eng = _engine(appdb_url)
    try:
        conn = eng.connect()
        got = conn.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:k, 0))"),
                           {"k": SESSION_LOCK}).scalar()  # fmt: skip
        conn.commit()
    except Exception:  # noqa: BLE001 - unknown means refuse
        eng.dispose()
        return None
    if not got:
        conn.close()
        eng.dispose()
        return None
    return (eng, conn)


def release_lock(lock) -> None:
    if lock is None:
        return
    eng, conn = lock
    with contextlib.suppress(Exception):
        conn.close()  # a session-level advisory lock ends with its connection
    with contextlib.suppress(Exception):
        eng.dispose()


# ------------------------------------------------------------------ commands
def cmd_preflight(args) -> int:
    print("Preflight: no provider call, no LiveKit connection, nothing written.")
    c = checks(getattr(args, "your_view_apply", False),
               getattr(args, "development_rounds", False),
               **({"voice": True} if getattr(args, "voice", False) else {}),
               **({"cap": args.cap} if getattr(args, "cap", None) else {}))  # fmt: skip
    if c is None:
        return 1
    lock = session_lock(c["appdb_url"])
    _say(lock is not None, "no other evaluation session is running (session lock free)")
    release_lock(lock)
    return 0 if lock is not None else 1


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
    deadline: datetime | None = None,
    watch=None,
    watch_every_s: float = 5.0,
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
        groups = frozenset(p.pid for p in procs)
        watched = started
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
            if deadline is not None and datetime.now(UTC) >= deadline:
                reason = "month_boundary"  # never cross a budget month (ceiling would widen)
                break
            if watch is not None and time.monotonic() - watched >= watch_every_s:
                watched = time.monotonic()
                found = watch(groups)
                if found != []:  # another Lucy process (or unknown): stop, fail closed
                    reason = "competing_process"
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
    if ready_at and reason in ("owner_stop", "month_boundary"):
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
    lock = session_lock(c["appdb_url"])
    if lock is None:
        print("REFUSED: another evaluation session holds the session lock (or the database "
              "could not confirm it is free); nothing was started.")  # fmt: skip
        return 1
    try:
        return _start(args, c)
    finally:
        release_lock(lock)


def _start(args, c: dict) -> int:
    from datetime import timedelta

    EVAL.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC)
    marker = EVAL / f"session-{started:%Y%m%dT%H%M%SZ}.json"
    marker.write_text(json.dumps({"started_at": started.isoformat(), "owner": c["owner"],
                                  "ceiling_usd": str(c["ceiling"]),
                                  "committed_before_usd": str(c["committed"]),
                                  "your_view_apply": c["your_view_apply"],
                                  "development_rounds": c["development_rounds"],
                                  "session_cap_usd": str(c["cap"]),
                                  "synthesis_chars_allowance": EVALUATION_SESSION_TTS_CHARS
                                  if c.get("voice_creds") else 0,
                                  "programme_before": c.get("programme"),
                                  "status": "starting"}))  # fmt: skip
    timeline = marker.with_name(marker.stem + "-timeline.jsonl")
    secret = secrets.token_urlsafe(48)
    env = child_env(os.environ, creds=c["creds"], auth=c["auth"], appdb_url=c["appdb_url"],
                    store_url=f"sqlite:///{STORE}", secret=secret,
                    ceiling=c["ceiling"], your_view_apply=c["your_view_apply"],
                    development_rounds=c["development_rounds"],
                    voice_creds=c.get("voice_creds") or None,
                    timeline_path=str(timeline) if c.get("voice_creds") else None,
                    session_started=started.isoformat())  # fmt: skip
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
        on_ready=ready, deadline=month_end(started) - timedelta(minutes=MONTH_STOP_MIN),
        watch=_foreign_now,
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
            prog_after = programme_position(conn, m["owner"])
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
    tl = timeline_summary(markers[-1], s)
    cap = session_cap(m)
    print(json.dumps({**s, "research_runs": {k: v for k, v in runs},
                      "programme_after": {
                          "spent_usd": str(prog_after["programme_spent"]),
                          "open_reservations_usd": str(prog_after["open_usd"]),
                          "max_usd": str(PROGRAMME_MAX_USD),
                          "within_max": prog_after["programme_spent"] + prog_after["open_usd"]
                          <= PROGRAMME_MAX_USD},
                      "voice_timeline": tl,
                      "conversation_turns": turns, "session_cap_usd": str(cap),
                      "synthesis_chars_allowance": int(m.get("synthesis_chars_allowance") or 0),
                      "your_view_apply": bool(m.get("your_view_apply")),
                      "development_rounds": bool(m.get("development_rounds")),
                      "your_view": yv,
                      "reassessment_diagnostics": [d for d in diag if d],
                      "conversation_accounting": acc},
                     indent=2, default=str))  # fmt: skip
    checks = reconcile_checks(s, acc, prog_after, yv, tl, m)
    for line in verdict_lines(checks):
        print(line)
    return 0 if all(c["ok"] for c in checks) else 1


# the session cap that applied to every record written before C6 recorded each session's own
HISTORICAL_SESSION_CAP_USD = Decimal("3.00")


def session_cap(marker: dict) -> Decimal:
    """CP9.8 C6: the allowance this session was started with (``--cap``), from its record.
    K6: records written before the cap was recorded had the US$3.00 cap of the time, never
    today's maximum."""
    return Decimal(str(marker.get("session_cap_usd") or HISTORICAL_SESSION_CAP_USD))


def reconcile_checks(s: dict, acc: dict, prog_after: dict, yv, tl, marker: dict) -> list[dict]:
    """CP9.8 C6: each check named, with its kind - ``financial`` (settlement and the
    authorised limits) or ``functional`` (what the session was meant to keep) - so a
    session that settled correctly but lost an exchange says exactly that. ``timeline`` is
    diagnostic only (the ledger is authoritative) and never fails the reconciliation."""
    cap = session_cap(marker)
    charged = Decimal(s["charged_usd"])
    allowance = int(marker.get("synthesis_chars_allowance") or 0)
    tts_chars = int(s.get("synthesis_characters") or 0)
    spent = prog_after["programme_spent"] + prog_after["open_usd"]
    out = [
        {"name": "conversation_reservations_settled", "kind": "financial",
         "ok": not s["unsettled_lookups"],
         "detail": f"{len(s['unsettled_lookups'])} unsettled conversation reservation(s)"},
        {"name": "voice_reservations_settled", "kind": "financial",
         "ok": not s["unsettled_voice"],
         "detail": f"{len(s['unsettled_voice'])} unsettled voice reservation(s)"},
        {"name": "within_session_cap", "kind": "financial", "ok": charged <= cap,
         "detail": f"charged US${charged} of the US${cap} session cap"},
        {"name": "within_programme_max", "kind": "financial", "ok": spent <= PROGRAMME_MAX_USD,
         "detail": f"programme US${spent} of US${PROGRAMME_MAX_USD}"},
        {"name": "within_synthesis_allowance", "kind": "financial",
         "ok": not allowance or tts_chars <= allowance,
         "detail": f"{tts_chars} synthesis characters of the session's {allowance}"},
        {"name": "charged_exchanges_saved", "kind": "functional",
         "ok": not acc["missing_or_partial"],
         "detail": f"{len(acc['missing_or_partial'])} charged conversation exchange(s) without "
                   f"a saved exchange (US${acc['missing_usd']}); see "
                   "conversation_accounting.missing_or_partial"},
        {"name": "your_view_consistent", "kind": "functional",
         "ok": yv is None or (not yv["not_persisted"] and (
             yv["applications"] == 0 or bool(marker.get("your_view_apply")))),
         "detail": "a Your View application is not reflected in the saved Your View, or was "
                   "made without this session's switch"},
    ]  # fmt: skip
    if tl is not None and not tl["matches_ledger"]:
        out.append(
            {
                "name": "timeline_matches_ledger",
                "kind": "diagnostic",
                "ok": True,
                "warning": True,
                "detail": "the voice timeline and the ledger disagree on "
                "voice reservations (diagnostic only; the ledger is authoritative)",
            }
        )
    return out


def verdict_lines(checks: list[dict]) -> list[str]:
    """The closing lines: every failed check by name and kind, then one verdict that keeps
    financial settlement apart from functional acceptance."""
    lines = []
    for c in checks:
        if not c["ok"]:
            lines.append(f"CHECK FAILED ({c['kind']}): {c['name']} - {c['detail']}")
        elif c.get("warning"):
            lines.append(f"NOTE ({c['kind']}): {c['name']} - {c['detail']}")
    fin = all(c["ok"] for c in checks if c["kind"] == "financial")
    fun = all(c["ok"] for c in checks if c["kind"] == "functional")
    if fin and fun:
        lines.append("RECONCILED")
    elif fin:
        lines.append("FINANCIAL: SETTLED within every limit. FUNCTIONAL: CHECK FAILED "
                     "(see above). Not reconciled.")  # fmt: skip
    else:
        lines.append(
            "FINANCIAL: CHECK FAILED (see above)"
            + ("" if fun else "; FUNCTIONAL: CHECK FAILED")
            + ". Not reconciled."
        )
    return lines


def timeline_summary(marker: Path, ledger: dict) -> dict | None:
    """The Talk timeline beside a session record, summarised (None: no Talk timeline),
    with a cross-check of its voice reservations against the ledger's."""
    from .voice_timeline import read
    from .voice_timeline import summarise as summarise_timeline

    path = marker.with_name(marker.stem + "-timeline.jsonl")
    if not path.is_file():
        return None
    out = summarise_timeline(read(path))
    out["matches_ledger"] = sum(out["voice"]["reserved"].values()) == ledger["voice_reserved"]
    out["d2_reference"] = {"first_audio_target_s": 2.0, "exception": "open",
                           "interruption_target_s": 0.5}  # fmt: skip
    return out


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


def fixture_report(store, home: str, away: str) -> list[dict]:
    """CP9.8 C1: for each upcoming stored fixture whose team names contain ``home`` and
    ``away``, what Lucy's tools will have: the research state, whether the Power and Tempo
    tool is offered, and whether it returns values for both teams. The football store copy
    only (opened read-only); no provider or API-Football call, nothing written."""
    from diski9.football_tools.ratings_discussion import conversation_view
    from diski9.football_tools.ratings_tool import team_ratings, team_ratings_qualitative

    from .context import ContextError, resolve_context, upcoming_fixtures

    out = []
    for f in upcoming_fixtures(store):
        if home.casefold() not in str(f["home_team"]).casefold() \
                or away.casefold() not in str(f["away_team"]).casefold():  # fmt: skip
            continue
        row = {
            "fixture_id": f["fixture_id"],
            "match": f"{f['home_team']} v {f['away_team']}",
            "competition": f.get("competition"),
            "kickoff": str(f.get("kickoff")),
        }
        try:
            c = resolve_context(store, f["fixture_id"])
        except ContextError as exc:
            out.append(row | {"context": f"refused ({exc.reason})", "ready": False})
            continue
        offered = c.state in ("A", "B", "C")
        row |= {
            "context": "ok",
            "research_state": c.state or "unavailable",
            "power_and_tempo_tool": offered,
            "numbers_permitted": bool(c.numbers_permitted),
        }
        if offered:
            fn = team_ratings if c.numbers_permitted else team_ratings_qualitative
            v = conversation_view(fn(store, fixture_id=c.fixture_id), focus=(c.home_id, c.away_id))
            teams = [t.get("team") for t in ((v.get("league") or {}).get("focus_teams") or [])]
            row |= {"ratings_status": v.get("status"), "teams_with_values": teams}
        row["ready"] = bool(offered and row.get("ratings_status") == "ok"
                            and len(row.get("teams_with_values") or []) == 2)  # fmt: skip
        out.append(row)
    return out


def research_coverage(conn, owner: str, fixture_ids) -> dict[int, dict]:
    """Read-only (Gate L1 readiness): per fixture, the owner's succeeded research runs and
    whether the newest uses the current methodology, and whether the fixture is in the
    owner's portfolio (a confirmed submission or a saved draft). Nothing is written."""
    from sqlalchemy import text

    from diski9.match_research.lifecycle import methodology_version

    ids = sorted({int(f) for f in fixture_ids})
    out = {f: {"research_runs": 0, "research_current": False, "in_portfolio": False}
           for f in ids}  # fmt: skip
    if not ids:
        return out
    rows = conn.execute(text(
        "SELECT fixture_id, baseline_state, methodology_version, completed_at FROM "
        "match_research.runs WHERE user_id = :u AND status = 'succeeded' AND fixture_id = "
        "ANY(:f) ORDER BY completed_at"), {"u": owner, "f": ids}).all()  # fmt: skip
    for fid, state, mv, _ in rows:
        o = out[int(fid)]
        o["research_runs"] += 1
        o["research_current"] = str(mv).strip() == methodology_version(state)  # the newest
    picked = conn.execute(text(
        "SELECT DISTINCT ss.fixture_id FROM app.submission_selections ss JOIN app.submissions "
        "s ON s.id = ss.submission_id WHERE s.user_id = :u AND ss.fixture_id = ANY(:f)"),
        {"u": owner, "f": ids}).scalars().all()  # fmt: skip
    drafted = conn.execute(text(
        "SELECT f FROM unnest(CAST(:f AS bigint[])) AS f WHERE EXISTS (SELECT 1 FROM "
        "app.portfolio_drafts d WHERE d.user_id = :u AND jsonb_path_exists(d.selections, "
        "'$.** ? (@.fixture_id == $x)', jsonb_build_object('x', f)))"),
        {"u": owner, "f": ids}).scalars().all()  # fmt: skip
    for f in {int(x) for x in [*picked, *drafted]}:
        out[f]["in_portfolio"] = True
    return out


def _coverage(fixture_ids) -> dict[int, dict] | None:
    """Research and portfolio coverage from the evaluation database, read-only (None when
    it cannot be read: the football-side check still stands)."""
    from sqlalchemy import text

    try:
        appdb_url = read_env_file(APPDB_ENV)["DISKI9_APP_DATABASE_URL"]
        owner, _ = _owner_and_month(appdb_url)
        if owner is None:
            return None
        eng = _engine(appdb_url)
        try:
            with eng.connect() as conn:
                conn.execute(text("SET TRANSACTION READ ONLY"))
                return research_coverage(conn, owner, fixture_ids)
        finally:
            eng.dispose()
    except Exception:  # noqa: BLE001 - reported as unavailable, never guessed
        return None


def rank_fixtures(rows: list[dict]) -> list[dict]:
    """Ready fixtures first; then current research, any research, portfolio relevance."""

    def key(r):
        return (not r["ready"], not r.get("research_current"), not r.get("research_runs"),
                not r.get("in_portfolio"), str(r.get("kickoff")))  # fmt: skip

    return sorted(rows, key=key)


def cmd_fixture_check(args) -> int:
    """``fixture-check --home Brentford --away Newcastle`` (one match) or ``fixture-check
    --list`` (every upcoming stored fixture, ranked for Gate L1): the read-only checks above
    on the evaluation football store copy and, read-only, the evaluation database. No
    refresh, no provider or API-Football call, nothing written; the normal resolver and
    its cutoffs decide what is eligible."""
    if not STORE.is_file():
        print(f"PROBLEM: no football store copy at {STORE}")
        return 1
    if not args.list and not (args.home and args.away):
        print("PROBLEM: give --home and --away, or --list")
        return 2
    from diski9.football_tools import FootballStore

    store = FootballStore(f"sqlite:///{STORE}")
    try:
        rows = fixture_report(store, args.home or "", args.away or "")
    finally:
        store.dispose()
    cov = _coverage([r["fixture_id"] for r in rows]) if rows else {}
    for r in rows:
        r.update((cov or {}).get(r["fixture_id"], {"research": "not read"}))
    rows = rank_fixtures(rows)
    if args.list:
        for r in rows:
            print(f"{'READY  ' if r['ready'] else 'not ready'} {r['fixture_id']:>9}  "
                  f"{r['match']:<40} {str(r.get('kickoff'))[:16]}  state "
                  f"{r.get('research_state', '-')}  research {r.get('research_runs', '?')}"
                  f"{' (current)' if r.get('research_current') else ''}  portfolio "
                  f"{'yes' if r.get('in_portfolio') else 'no'}")  # fmt: skip
        ready = [r for r in rows if r["ready"]]
        print(f"{len(ready)} of {len(rows)} upcoming stored fixtures have Power and Tempo "
              "values for both teams" + ("" if cov is not None else
                                         "; research and portfolio not read"))  # fmt: skip
        return 0 if ready else 1
    print(json.dumps(rows, indent=2, default=str))
    if not rows:
        print(f"PROBLEM: no upcoming stored fixture matches {args.home!r} v {args.away!r} "
              "(played, outside the resolver's window or not in the store); run "
              "fixture-check --list for the eligible matches")  # fmt: skip
        return 1
    ok = any(r["ready"] for r in rows)
    print("READY: Power and Tempo values for both teams are available to Lucy for this "
          "match" if ok else "PROBLEM: Lucy's Power and Tempo tool would not have values "
          "for both teams of this match")  # fmt: skip
    return 0 if ok else 1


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
    cap_help = ("CP9.8 K6: REQUIRED - this session's explicitly authorised allowance in US$ "
                f"(at most US${SESSION_CAP_USD}; e.g. {REPRESENTATIVE_TALK_ALLOWANCE_USD} for "
                "the representative Talk evaluation)")  # fmt: skip
    s.add_argument("--cap", type=probe_cap, help=cap_help)  # refused cleanly if invalid
    pf.add_argument("--cap", type=probe_cap, help=cap_help)
    s.set_defaults(func=cmd_start)
    sub.add_parser("reconcile").set_defaults(func=cmd_reconcile)
    ac = sub.add_parser("account")  # S6-R: read-only conversation accounting
    ac.add_argument("--session", help="a session record (default: the latest)")
    ac.add_argument("--authorised", type=int, help="owner messages authorised")
    ac.set_defaults(func=cmd_account)
    sub.add_parser("buildcheck").set_defaults(func=cmd_buildcheck)  # run by start
    fc = sub.add_parser("fixture-check")  # CP9.8 C1: read-only Power and Tempo check
    fc.add_argument("--home", help="part of the home team's name")
    fc.add_argument("--away", help="part of the away team's name")
    fc.add_argument("--list", action="store_true", help="every eligible upcoming fixture")
    fc.set_defaults(func=cmd_fixture_check)
    sub.add_parser("profile-init").set_defaults(func=cmd_profile_init)  # K3 owner profile
    sub.add_parser("profile-check").set_defaults(func=cmd_profile_check)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
