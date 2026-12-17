"""CP9.6-F failed live start, cause A (11 Dec 2026): the launcher's child environment
must build the production Lucy web runtime. Run against the disposable PostgreSQL with a
dummy key and an unreachable provider address: no provider call, no reservation, and the
build check's database session is read-only.
"""

from __future__ import annotations

import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import football_tools_store as S  # noqa: E402

DEAD = "http://127.0.0.1:9/"  # nothing listens: any provider call would fail loudly


@pytest.fixture(scope="module")
def store_file(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp96f_launcher") / "football.sqlite"
    S.build(path)
    return path


def launcher_env(pg_url: str, store_file: Path) -> dict[str, str]:
    from diski9.lucy import live_session as L

    base = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "/tmp"),
            "DEEPGRAM_API_KEY": "voice", "DISKI9_API_FOOTBALL_KEY": "football"}  # fmt: skip
    env = L.child_env(
        base,
        creds={"OPENAI_API_KEY": "sk-offline-dummy", "LIVEKIT_URL": "wss://offline.invalid",
               "LIVEKIT_API_KEY": "k", "LIVEKIT_API_SECRET": "s" * 40},
        auth={}, appdb_url=pg_url, store_url=f"sqlite:///{store_file}", secret="x" * 48,
        ceiling=L.session_ceiling(Decimal("9.029403"), Decimal("3.00")),
    )  # fmt: skip
    env["OPENAI_BASE_URL"] = DEAD
    return env


def counts(engine) -> tuple:
    with engine.connect() as c:
        return tuple(
            c.execute(sa.text(f"SELECT count(*) FROM {t}")).scalar()
            for t in ("match_research.usage_ledger", "match_research.runs",
                      "match_research.conversation_turns")
        )  # fmt: skip


def buildcheck(env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "diski9.lucy.live_session", "buildcheck"],
        env={**env, "PGOPTIONS": "-c default_transaction_read_only=on"},
        capture_output=True, text=True, timeout=180,
    )  # fmt: skip


def test_build_check_passes_in_the_real_launcher_environment(pg_url, engine, store_file):
    before = counts(engine)
    r = buildcheck(launcher_env(pg_url, store_file))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK      build check" in r.stdout and "spawn-safe" in r.stdout
    assert counts(engine) == before  # nothing written, nothing reserved
    assert "sk-offline-dummy" not in r.stdout + r.stderr  # no credential value printed


def test_build_check_refuses_without_the_research_flag(pg_url, store_file):
    env = launcher_env(pg_url, store_file)
    del env["LUCY_RESEARCH_ENABLED"]  # the original defect
    r = buildcheck(env)
    assert r.returncode == 1 and "ResearchDisabled" in r.stdout


def test_web_runtime_is_owner_only_production_and_ready(pg_url, store_file, monkeypatch):
    for k in list(os.environ):
        if k.startswith(("OPENAI_", "LIVEKIT_", "LUCY_", "DISKI9_", "DEEPGRAM", "CARTESIA")):
            monkeypatch.delenv(k, raising=False)
    for k, v in launcher_env(pg_url, store_file).items():
        monkeypatch.setenv(k, v)
    from diski9.lucy.production import web_service
    from diski9.lucy.web import lucy_ready
    from diski9.research_service.authorisation import is_authoritative

    svc = web_service()
    rt = svc.runtime
    assert lucy_ready(svc) and rt.enabled and rt.production
    assert is_authoritative(rt.authorise) and rt.authorise.require_role == "owner"
    assert rt.config.monthly_ceiling_usd == Decimal("12.029403")  # month to date + US$3, exact (K6)
    assert rt.config.profile == "dev"
    assert "DEEPGRAM_API_KEY" not in os.environ and "DISKI9_API_FOOTBALL_KEY" not in os.environ
