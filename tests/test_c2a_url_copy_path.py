"""CP9.5-C2a API-Football renderer-safe URL copy-path correction (offline; no network).

Original defect (R6 retrospective, section 5; owner decision in the R6 closure): the R5 paid
block set ``DISKI9_API_FOOTBALL_BASE_URL="http://127.0.0.1:9/"`` in the shell. A Markdown
renderer can autolink that URL (GitHub-Flavoured Markdown extended autolinks need only a
contiguous ``http://`` followed by a domain), and copying the rendered text can paste a
link-formatted value such as ``[http://127.0.0.1:9/](http://127.0.0.1:9/)`` inside the
quotes, which zsh accepts silently. It was a procedural copy-path defect: the runtime
isolation (key deletion and closed-port overwrite, preflight check 13) was unaffected.

Correction: procedures keep a shell representation, but in a renderer-safe form
(``c2a.CLOSED_PORT_URL_SHELL``, ``"http""://127.0.0.1:9/"``) that evaluates to exactly the
closed-port URL and contains no linkable scheme; the runtime safeguards are unchanged.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from diski9.research_eval import c2a

from . import football_tools_store as S
from .test_c2a_runner import env, make, pf

ROOT = Path(__file__).resolve().parents[1]
VAR = "DISKI9_API_FOOTBALL_BASE_URL"
LINK_FORM = "[http://127.0.0.1:9/](http://127.0.0.1:9/)"
LIVE = "https://v3.football.api-sports.io/"
CHECK_13 = "API-Football unreachable from this process"

# GFM extended URL autolink precondition: a scheme immediately followed by a domain, or www.
_DOMAIN = r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+"
_LINKABLE = re.compile(r"(?i)(?:(?:https?|ftp)://" + _DOMAIN + r"|\bwww\." + _DOMAIN + ")")


def linkable(text: str) -> bool:
    return bool(_LINKABLE.search(text))


def shells():
    found = [s for s in ("bash", "zsh") if shutil.which(s)]
    assert "bash" in found, "bash is required for the shell-quoting check"
    return found


def evaluate(shell: str, assignment: str) -> str:
    """The value a shell assigns for ``VAR=<assignment>`` (no profile, no network)."""
    flags = ["-f"] if shell == "zsh" else ["--norc", "--noprofile"]
    out = subprocess.run([shell, *flags, "-c", f'{VAR}={assignment}; printf "%s" "${VAR}"'],
                         capture_output=True, text=True, timeout=30, env={"PATH": os.defpath})  # fmt: skip
    assert out.returncode == 0, out.stderr
    return out.stdout


# ============================================================ the defect (negative controls)
def test_the_original_shell_form_is_linkable_and_a_pasted_link_is_accepted_silently():
    assert linkable(f'{VAR}="{c2a.CLOSED_PORT_URL}"')
    for sh in shells():  # what a renderer copy could paste: accepted, exit 0, value corrupted
        assert evaluate(sh, f'"{LINK_FORM}"') == LINK_FORM


# ============================================================ the renderer-safe representation
def test_renderer_safe_form_evaluates_to_exactly_the_closed_port_url():
    for sh in shells():
        assert evaluate(sh, c2a.CLOSED_PORT_URL_SHELL) == c2a.CLOSED_PORT_URL


def test_renderer_safe_form_is_not_linkable_and_carries_nothing_else():
    safe = c2a.CLOSED_PORT_URL_SHELL
    assert not linkable(safe) and not linkable(f"export {VAR}={safe}")
    assert c2a.CLOSED_PORT_URL == "http://127.0.0.1:9/"  # the runtime constant is unchanged
    # only quotes, the scheme split and the loopback closed port: no variable expansion,
    # command substitution, history expansion, glob or credential
    assert re.fullmatch(r'"http""://127\.0\.0\.1:9/"', safe)
    assert not set(safe) & set("$`!*?[]{}\\'; ")


def _shell_blocks(md: str):
    """Contents of fenced code blocks that are shell (or untagged), tracked line by line."""
    blocks, current, fence = [], None, None
    for line in md.splitlines():
        stripped = line.strip()
        if current is None:
            m = re.match(r"(`{3,}|~{3,})\s*([\w+-]*)", stripped)
            if m:
                fence = m.group(1)
                current = (
                    [] if m.group(2) in ("", "bash", "zsh", "sh", "shell", "console") else False
                )
        elif stripped.startswith(fence) and stripped.strip(fence[0]) == "":
            if current is not False:
                blocks.append("\n".join(current))
            current = None
        elif current is not False:
            current.append(line)
    return blocks


def test_repository_procedures_set_the_base_url_only_in_the_renderer_safe_form():
    """Every shell assignment of the API-Football base URL in the repository's procedures uses
    the renderer-safe form; no shell block carries a linkable closed-port URL."""
    seen = 0
    for path in sorted((ROOT / "docs").rglob("*.md")):
        for block in _shell_blocks(path.read_text(encoding="utf-8")):
            for value in re.findall(VAR + r"=(\S+)", block):
                seen += 1
                assert value == c2a.CLOSED_PORT_URL_SHELL, f"{path.relative_to(ROOT)}: {value}"
            assert c2a.CLOSED_PORT_URL not in block, f"{path.relative_to(ROOT)}: linkable URL"
    assert seen >= 1  # the football runbook's step 9 sets it


# ============================================================ runtime safeguards unchanged
@pytest.mark.parametrize("inherited", [LINK_FORM, LIVE, "", '"http""://127.0.0.1:9/"',
                                       "http://127.0.0.1:9"])  # fmt: skip
def test_runtime_overwrite_neutralises_any_inherited_value_and_deletes_keys(inherited):
    e = {VAR: inherited, "DISKI9_API_FOOTBALL_KEY": "af-NEVER-PRINT",
         "api_football_key": "af2-NEVER-PRINT", "X_API_FOOTBALL_API_KEY": "af3-NEVER-PRINT",
         "OTHER": "1"}  # fmt: skip
    c2a.isolate_process_environment(e)
    assert e == {VAR: c2a.CLOSED_PORT_URL, "OTHER": "1"}


@pytest.mark.parametrize("value", [LINK_FORM, LIVE, "", '"http""://127.0.0.1:9/"'])
def test_preflight_check_13_refuses_anything_but_the_closed_port(store, value):
    d = make(store)
    p = pf(store, d, env=env(**{VAR: value}))
    assert not p.ready and not {c.name: c.ok for c in p.checks}[CHECK_13]


def test_preflight_check_13_refuses_a_present_key_and_never_reports_it(store):
    d = make(store)
    p = pf(store, d, env=env(DISKI9_API_FOOTBALL_KEY="af-key-NEVER-PRINT"))
    assert not {c.name: c.ok for c in p.checks}[CHECK_13]
    dumped = json.dumps({"facts": p.facts, "checks": [c.__dict__ for c in p.checks]}, default=str)
    assert "NEVER-PRINT" not in dumped


def test_preflight_check_13_passes_for_the_closed_port_without_a_key(store):
    p = pf(store, make(store))
    assert {c.name: c.ok for c in p.checks}[CHECK_13] and p.ready


def test_cli_context_overwrites_the_base_url_before_anything_else(monkeypatch):
    """``_context`` isolates the process first, whatever the shell passed in."""
    monkeypatch.setenv(VAR, LINK_FORM)
    monkeypatch.setenv("DISKI9_API_FOOTBALL_KEY", "af-NEVER-PRINT")
    seen = {}

    class Stop(Exception):
        pass

    def first_step(path):
        seen["url"] = os.environ.get(VAR)
        seen["keys"] = [k for k in os.environ if "API_FOOTBALL" in k and k.endswith("KEY")]
        raise Stop

    monkeypatch.setattr(c2a, "load_openai_key", first_step)

    class Args:
        credentials_file = None

    with pytest.raises(Stop):
        c2a._context(Args())
    assert seen == {"url": c2a.CLOSED_PORT_URL, "keys": []}


def test_the_correction_adds_no_api_football_dependency():
    code = ("import sys; import diski9.research_eval.c2a as c; c.isolate_process_environment();"
            "print(c.CLOSED_PORT_URL_SHELL); print('diski9.api_football' in sys.modules)")  # fmt: skip
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         env={**os.environ, VAR: LIVE})  # fmt: skip
    assert out.returncode == 0, out.stderr
    assert out.stdout.splitlines() == ['"http""://127.0.0.1:9/"', "False"]


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("urlfix") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    from diski9.football_tools import FootballStore

    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()
