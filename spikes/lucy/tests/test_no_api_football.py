"""A-API for the spike: no code path, credential or network route to API-Football."""

import ast
import asyncio
import socket

import pytest
from conftest import FIXTURE_A, SPIKE, FakeOpenAI

from lucy_spike import core

FORBIDDEN_MODULES = (
    "diski9.api_football",
    "diski9.ingestion",
    "diski9.jobs",
    "diski9.odds",
    "diski9.refresh",
    "diski9.backend",
    "diski9.db",
    "diski9.app",
)
FORBIDDEN_TEXT = ("api-sports", "api_sports", "v3.football", "apifootball", "rapidapi")


def spike_sources():
    for p in sorted(SPIKE.rglob("*")):
        rel = p.relative_to(SPIKE).parts
        if rel[0] in (".venv", "local", "tests") or p.suffix not in (".py", ".js", ".html", ".sh"):
            continue
        if "vendor" in rel or p.name == "config.py":  # config.py holds the refusal list
            continue
        yield p


def test_no_forbidden_imports():
    for p in spike_sources():
        if p.suffix != ".py":
            continue
        for node in ast.walk(ast.parse(p.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for n in names:
                assert not n.startswith(FORBIDDEN_MODULES), f"{p}: {n}"
                if n.startswith("diski9"):
                    assert n == "diski9.screener.goal_model", f"{p}: {n}"


def test_no_provider_strings():
    for p in spike_sources():
        text = p.read_text().lower()
        for s in FORBIDDEN_TEXT:
            assert s not in text, f"{p}: {s}"


def test_tools_make_zero_network_calls(ledger, monkeypatch):
    """Exercise every core tool with a fake LLM while all sockets are blocked."""

    def refuse(*a, **k):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    c = core.LucyCore(ledger=ledger, openai_client=FakeOpenAI())
    c.list_fixtures()
    c.fixture_facts(FIXTURE_A)
    c.research_context(FIXTURE_A)
    c.store_coverage()

    async def go():
        await c.start_research(FIXTURE_A)
        return await c.wait()

    run_id = asyncio.run(go())
    c.findings(run_id)
    c.preview(run_id)
    c.market_comparison(run_id, "BTTS")
    c.revise(run_id, "fitness", 0.05, 0.0, "test")


@pytest.mark.parametrize("name", ["lucy_spike.agent", "lucy_spike.token_server"])
def test_runtime_modules_do_not_load_provider_package(name):
    import subprocess
    import sys

    code = (
        f"import sys; sys.path.insert(0, {str(SPIKE)!r}); import {name}; "
        "print([m for m in sys.modules if m.startswith(('diski9.api_football','diski9.odds',"
        "'diski9.ingestion','diski9.jobs'))])"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip().splitlines()[-1] == "[]"
