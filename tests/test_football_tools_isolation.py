"""CP9.4-A isolation guards: API-Football (A-API, D-A1), read-only store access, no
cache refresh or ingestion, and unchanged public imports of the provider package."""

from __future__ import annotations

import ast
import hashlib
import json
import socket
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import OperationalError

from diski9.db.schema import ingestion_runs, screener_results, teams

from . import football_tools_store as S


@pytest.fixture(autouse=True)
def _ucl_research_switch_off(monkeypatch):
    """These tests use the Champions League as the hidden competition. Since CP4C
    (P8-CP4C-ENABLE) the owner has enabled it for research, so the precondition is set
    explicitly here: its switch off in this module only (the production switch is
    unchanged and is exercised by the visibility test)."""
    import dataclasses

    from diski9 import leagues

    off = {**leagues.EUROPEAN_COMPETITIONS}
    off[2] = dataclasses.replace(off[2], research_enabled=False)
    monkeypatch.setattr(leagues, "EUROPEAN_COMPETITIONS", off)


SRC = Path(__file__).resolve().parents[1] / "src" / "diski9"
PACKAGE = SRC / "football_tools"
FORBIDDEN_PREFIXES = (
    "httpx",
    "requests",
    "dash",
    "flask",
    "openai",
    "livekit",
    "psycopg",
    "diski9.api_football.client",
    "diski9.api_football.errors",
    "diski9.api_football.ratelimit",
    "diski9.ingestion",
    "diski9.jobs",
    "diski9.backend",
    "diski9.app",
    "diski9.odds.collect",
    "diski9.odds.monitor",
    "diski9.odds.coverage",
    "diski9.workflow",
    "diski9.cli",
)


def _loaded_after(stmt: str) -> list[str]:
    code = (
        "import sys\n"
        f"{stmt}\n"
        f"bad = sorted(m for m in sys.modules if m.startswith({FORBIDDEN_PREFIXES!r}))\n"
        "print('\\n'.join(bad))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=120
    )
    return [line for line in out.stdout.splitlines() if line]


# ------------------------------------------------------------- import isolation
def test_football_tools_import_loads_no_provider_client_or_forbidden_module():
    assert _loaded_after("import diski9.football_tools") == []


def test_market_enums_import_without_the_client():
    assert _loaded_after("import diski9.api_football.markets") == []
    assert _loaded_after("import diski9.api_football") == []


def test_provider_free_readers_used_by_the_tools_stay_provider_free():
    stmt = (
        "import diski9.odds.display, diski9.odds.consensus, diski9.screener.market_fit, "
        "diski9.screener.cache, diski9.screener.starting_point"
    )
    assert _loaded_after(stmt) == []


def test_running_every_tool_loads_no_forbidden_module(tmp_path):
    """Exercise every tool in a fresh interpreter, then inspect ``sys.modules``."""
    path = tmp_path / "s.sqlite"
    S.build(path)
    # the builder (which uses ingestion) is not imported: constants are passed in
    stmt = (
        "from datetime import datetime\n"
        "import diski9.football_tools as ft\n"
        f"now = datetime.fromisoformat({S.NOW.isoformat()!r})\n"
        f"st = ft.FootballStore({f'sqlite:///{path}'!r}, clock=lambda: now)\n"
        "ft.resolve_team(st, 'Spurs'); ft.resolve_fixture(st, 'Liverpool v Chelsea')\n"
        f"ft.team_matches(st, {S.LIVERPOOL}); "
        f"ft.team_matches(st, {S.LIVERPOOL}, direction='upcoming')\n"
        f"ft.head_to_head(st, {S.LIVERPOOL}, {S.CHELSEA}); ft.standings(st, {S.EPL})\n"
        f"ft.fixture_facts(st, {S.FIX_A}); ft.store_coverage(st)\n"
        f"rs = [ft.research_context(st, f) for f in ({S.FIX_A}, {S.FIX_B}, {S.FIX_C})]\n"
        "assert [r.data['state'] for r in rs] == ['A', 'B', 'C'], rs"
    )
    assert _loaded_after(stmt) == []


def test_package_source_has_no_provider_ingestion_or_write_path():
    banned = (
        "api_football.client",
        "ApiFootballClient",
        "api-sports",
        "cache.refresh",
        "forecasts.record",
        "begin()",
        "exec_driver_sql",
    )
    allowed_sqlalchemy = {"Connection", "Engine", "and_", "create_engine", "event", "exists",
                          "func", "or_", "select"}  # fmt: skip
    for path in PACKAGE.glob("*.py"):
        source = path.read_text()
        for word in banned:
            assert word not in source, f"{path.name}: {word}"
        tree = ast.parse(source)
        tables: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "sqlalchemy":
                names = {a.name for a in node.names}
                assert names <= allowed_sqlalchemy, (path.name, names - allowed_sqlalchemy)
            if isinstance(node, ast.ImportFrom) and node.module == "diski9.db.schema":
                tables |= {a.asname or a.name for a in node.names}
            if isinstance(node, ast.Import | ast.ImportFrom):
                mods = (
                    [node.module or ""] if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names]
                )  # fmt: skip
                for mod in mods:
                    assert not mod.startswith(FORBIDDEN_PREFIXES), (path.name, mod)
        for node in ast.walk(tree):  # no table.insert() / .update() / .delete()
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"insert", "update", "delete"}
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in tables
            ):
                pytest.fail(f"{path.name}: write call on table {node.func.value.id}")


def test_only_the_pure_market_enums_come_from_the_provider_package():
    for path in PACKAGE.glob("*.py"):
        for line in path.read_text().splitlines():
            if "api_football" in line and line.lstrip().startswith(("from ", "import ")):
                assert line.strip() == "from diski9.api_football.markets import Market", line


# ------------------------------------------------------- provider compatibility
def test_public_provider_imports_are_unchanged():
    import diski9.api_football as pkg
    from diski9.api_football import (
        ApiFootballAuthError,
        ApiFootballClient,
        ApiFootballError,
        ApiFootballHTTPError,
        ApiFootballQuotaExceededError,
        ApiFootballRateLimitError,
        ApiFootballResponseError,
        ApiResponse,
        ForbiddenEndpointError,
        QuotaGuardError,
        client,
        errors,
    )

    assert ApiFootballClient is client.ApiFootballClient and ApiResponse is client.ApiResponse
    for exc in (
        ApiFootballAuthError,
        ApiFootballHTTPError,
        ApiFootballQuotaExceededError,
        ApiFootballRateLimitError,
        ApiFootballResponseError,
        ForbiddenEndpointError,
        QuotaGuardError,
    ):
        assert exc is getattr(errors, exc.__name__) and issubclass(exc, ApiFootballError)
    assert sorted(pkg.__all__) == sorted(
        [
            "ApiFootballAuthError",
            "ApiFootballClient",
            "ApiFootballError",
            "ApiFootballHTTPError",
            "ApiFootballQuotaExceededError",
            "ApiFootballRateLimitError",
            "ApiFootballResponseError",
            "ApiResponse",
            "ForbiddenEndpointError",
            "QuotaGuardError",
        ]
    )
    assert set(pkg.__all__) <= set(dir(pkg))
    with pytest.raises(AttributeError):
        pkg.NoSuchName  # noqa: B018


def test_star_import_and_monkeypatching_still_work(monkeypatch):
    import diski9.api_football as pkg

    ns: dict = {}
    exec("from diski9.api_football import *", ns)
    assert ns["ApiFootballClient"] is pkg.ApiFootballClient
    sentinel = object()
    monkeypatch.setattr(pkg, "ApiFootballClient", sentinel)
    from diski9.api_football import ApiFootballClient

    assert ApiFootballClient is sentinel


def test_ingestion_and_cli_paths_still_import_the_client():
    out = _loaded_after("import diski9.ingestion.fixtures")
    assert "diski9.api_football.client" in out and "httpx" in out


# ---------------------------------------------------------------- runtime proof
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    path = tmp_path_factory.mktemp("iso") / "store.sqlite"
    S.build(path)
    return path


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_all(st) -> list:
    import diski9.football_tools as ft

    return [
        ft.resolve_team(st, "Liverpool"),
        ft.resolve_team(st, "Manchester"),
        ft.resolve_fixture(st, "Liverpool v Chelsea"),
        ft.resolve_fixture(st, "this match", context_fixture_id=S.FIX_A),
        ft.team_matches(st, S.LIVERPOOL),
        ft.team_matches(st, S.LIVERPOOL, direction="upcoming"),
        ft.team_matches(st, S.LEEDS),
        ft.head_to_head(st, S.LIVERPOOL, S.CHELSEA),
        ft.standings(st, S.EPL, team_id=S.LIVERPOOL),
        ft.fixture_facts(st, S.FIX_A),
        ft.store_coverage(st),
        ft.research_context(st, S.FIX_A),
        ft.research_context(st, S.FIX_B),
        ft.research_context(st, S.FIX_C),
        ft.research_context(st, S.FIX_UCL),
    ]


def test_tools_make_no_provider_call_refresh_or_ingestion(built, monkeypatch):
    import httpx

    from diski9.api_football import client as provider
    from diski9.football_tools import FootballStore
    from diski9.screener import cache, forecasts

    calls: list[str] = []

    def refuse(name):
        def _f(*a, **k):
            calls.append(name)
            raise AssertionError(f"{name} must not be called by a football tool")

        return _f

    monkeypatch.setattr(provider.ApiFootballClient, "get", refuse("provider get"))
    monkeypatch.setattr(httpx.Client, "send", refuse("httpx send"))
    monkeypatch.setattr(httpx.AsyncClient, "send", refuse("httpx async send"))
    monkeypatch.setattr(socket.socket, "connect", refuse("socket connect"))
    monkeypatch.setattr(cache, "refresh", refuse("cache refresh"))
    monkeypatch.setattr(forecasts, "record", refuse("forecast record"))
    before = _digest(built)
    st = FootballStore(f"sqlite:///{built}", clock=lambda: S.NOW)
    with st.read() as conn:
        runs = conn.execute(select(func.count()).select_from(ingestion_runs)).scalar()
        cached = conn.execute(select(func.count()).select_from(screener_results)).scalar()
    results = _run_all(st)
    with st.read() as conn:
        assert conn.execute(select(func.count()).select_from(ingestion_runs)).scalar() == runs
        assert conn.execute(select(func.count()).select_from(screener_results)).scalar() == cached
    st.dispose()
    assert calls == []
    assert [r.status for r in results[-4:]] == ["ok", "ok", "ok", "not_found"]
    assert _digest(built) == before  # the store file is byte-for-byte unchanged


def test_missing_or_stale_data_triggers_nothing(built, monkeypatch, tmp_path):
    """An uncached fixture and a stale cache only produce disclosed answers."""
    import shutil

    from diski9.db import make_engine
    from diski9.football_tools import FootballStore, research_context
    from diski9.screener import cache

    copy = tmp_path / "c.sqlite"
    shutil.copy(built, copy)
    eng = make_engine(f"sqlite:///{copy}")
    with eng.begin() as conn:
        conn.execute(screener_results.delete().where(screener_results.c.fixture_id == S.FIX_B))
    eng.dispose()
    monkeypatch.setattr(cache, "refresh", lambda *a, **k: pytest.fail("refresh called"))
    st = FootballStore(f"sqlite:///{copy}", clock=lambda: S.NOW)
    assert research_context(st, S.FIX_B).reason == "statistics_not_cached"


# ------------------------------------------------------------------- read-only
def test_every_connection_is_read_only_in_sqlite(built):
    from diski9.football_tools import FootballStore

    st = FootballStore(f"sqlite:///{built}", clock=lambda: S.NOW)
    before = _digest(built)
    with st.read() as conn:
        assert conn.execute(text("PRAGMA query_only")).scalar() == 1
        with pytest.raises(OperationalError, match="readonly|read-only|query_only"):
            conn.execute(insert(teams).values(id=1, name="X", updated_at=S.NOW))
    # even with query_only switched off, the file itself is opened read-only
    with st.engine.connect() as conn:
        conn.execute(text("PRAGMA query_only = OFF"))
        with pytest.raises(OperationalError, match="readonly"):
            conn.execute(insert(teams).values(id=2, name="Y", updated_at=S.NOW))
    with pytest.raises(OperationalError), st.engine.begin() as conn:
        conn.execute(screener_results.delete())
    st.dispose()
    assert _digest(built) == before


def test_the_store_never_creates_or_migrates_a_file(tmp_path):
    from diski9.football_tools import FootballStore, StoreError

    target = tmp_path / "new.sqlite"
    with pytest.raises(StoreError):
        FootballStore(f"sqlite:///{target}")
    assert not target.exists()


def test_model_views_are_json_and_free_of_provenance(built):
    from diski9.football_tools import FootballStore

    st = FootballStore(f"sqlite:///{built}", clock=lambda: S.NOW)
    for r in _run_all(st):
        view = r.model_view()
        json.dumps(view)
        assert "provenance" not in view
    st.dispose()


# ------------------------------------------------------------- CP9.4-B analytics
def test_analytics_import_loads_no_provider_client_or_forbidden_module():
    assert _loaded_after("import diski9.football_tools.analytics") == []


def test_market_tools_are_not_conversational_tools():
    import diski9.football_tools as ft

    names = set(ft.CONVERSATIONAL_TOOLS)
    assert not names & {"market_comparison", "run_scenario", "scenario", "market_rows"}


def test_analytics_make_no_provider_call_and_leave_the_store_unchanged(built, monkeypatch):
    import httpx

    from diski9.api_football import client as provider
    from diski9.football_tools import FootballStore
    from diski9.football_tools.analytics import ResearchAnalytics
    from diski9.football_tools.research_input import prepare_research
    from diski9.match_research.lifecycle import InMemoryRepository, ResearchService
    from diski9.match_research.provider import FakeProvider
    from diski9.screener import cache
    from tests.test_football_tools_analytics import POST_SEAL, UNDER, single

    def refuse(*a, **k):
        raise AssertionError("no provider call, refresh or network access")

    for target, name in ((provider.ApiFootballClient, "get"), (httpx.Client, "send"),
                         (socket.socket, "connect"), (cache, "refresh")):  # fmt: skip
        monkeypatch.setattr(target, name, refuse)
    before = _digest(built)
    st = FootballStore(f"sqlite:///{built}", clock=lambda: S.NOW)
    svc = ResearchService(InMemoryRepository())
    an = ResearchAnalytics(
        st, svc, "u", context=POST_SEAL, clock=lambda: S.NOW + timedelta(hours=1)
    )
    for fid, raw in ((S.FIX_A, single("A", "home", -0.15)),
                     (S.FIX_B, single("B", "away", 0.10, **UNDER))):  # fmt: skip
        res, ctx = prepare_research(st, fid)
        run = svc.start(user_id="u", assistant="lucy", origin="button", context=ctx,
                        research_input=res.data["research_input"], provider={},
                        requested_at=S.NOW)  # fmt: skip
        run = svc.execute(run.id, FakeProvider(raw), completed_at=S.NOW + timedelta(minutes=2))
        assert an.run_scenario(run.id).status == "ok"
        for basis in ("current", "research_time"):
            assert an.market_comparison(run.id, basis=basis).status == "ok"
    st.dispose()
    assert _digest(built) == before
