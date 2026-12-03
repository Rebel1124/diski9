"""Credential loading for the spike.

* Reads ONE explicit file (default ``~/.config/diski9/lucy-spike.env``) with
  ``dotenv_values``: the process environment and shell configuration are not changed.
* ``presence()`` reports present/absent only; values are never printed or logged.
* Refuses to start when the file holds an API-Football key or a Diski 9 database
  credential (P9-D5, design record section 5), or sits inside a Git worktree.
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ENV_FILE = Path("~/.config/diski9/lucy-spike.env").expanduser()
REQUIRED = (
    "OPENAI_API_KEY",
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "DEEPGRAM_API_KEY",
    "CARTESIA_API_KEY",
)
# Names (upper-cased) that must never appear in the spike's credential file.
FORBIDDEN_FRAGMENTS = ("API_FOOTBALL", "APIFOOTBALL", "API_SPORTS", "APISPORTS", "RAPIDAPI")
FORBIDDEN_EXACT = ("DATABASE_URL", "DISKI9_DATABASE_URL", "DISKI9_APP_DATABASE_URL", "PGPASSWORD")


class ConfigError(RuntimeError):
    """Start-up refusal. Messages name keys and paths, never values."""


@dataclass(frozen=True)
class Credentials:
    path: Path
    _values: dict = field(repr=False)

    def get(self, name: str) -> str:
        v = self._values.get(name) or ""
        if not v:
            raise ConfigError(f"{name} is not set in {self.path}")
        return v

    def __repr__(self) -> str:  # never show values
        return f"Credentials(path={str(self.path)!r}, keys={sorted(self._values)})"


def env_path() -> Path:
    return Path(os.environ.get("LUCY_ENV_FILE", DEFAULT_ENV_FILE)).expanduser()


def _inside_git_worktree(path: Path) -> bool:
    probe = path.parent
    while not probe.exists():
        probe = probe.parent
    try:
        r = subprocess.run(
            ["git", "-C", str(probe), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


def forbidden_keys(keys) -> list[str]:
    bad = []
    for k in keys:
        u = k.upper()
        if u in FORBIDDEN_EXACT or any(f in u for f in FORBIDDEN_FRAGMENTS):
            bad.append(k)
    return sorted(bad)


def read_values(path: Path) -> dict:
    from dotenv import dotenv_values  # local import: only needed at runtime

    return {k: (v or "") for k, v in dotenv_values(path).items()}


def load(path: Path | None = None, *, require_all: bool = True) -> Credentials:
    path = path or env_path()
    if not path.is_file():
        raise ConfigError(f"credential file not found: {path} (run scripts/init_env.sh)")
    if _inside_git_worktree(path):
        raise ConfigError(f"credential file is inside a Git worktree: {path}")
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise ConfigError(f"credential file permissions are {oct(mode)}; run: chmod 600 {path}")
    values = read_values(path)
    bad = forbidden_keys(values)
    if bad:
        raise ConfigError(f"refusing to start: forbidden credential names present: {bad}")
    # Also refuse if the running process inherited an API-Football key.
    bad_env = forbidden_keys(os.environ)
    if bad_env:
        raise ConfigError(f"refusing to start: forbidden variables in the environment: {bad_env}")
    if require_all:
        missing = [k for k in REQUIRED if not values.get(k)]
        if missing:
            raise ConfigError(f"missing values in {path}: {missing}")
    return Credentials(path, values)


def presence(path: Path | None = None) -> dict[str, bool]:
    path = path or env_path()
    values = read_values(path) if path.is_file() else {}
    return {k: bool(values.get(k)) for k in REQUIRED}


def main() -> int:
    path = env_path()
    print(f"credential file: {path}")
    if not path.is_file():
        print("  not found - run scripts/init_env.sh")
        return 1
    mode = stat.S_IMODE(path.stat().st_mode)
    print(f"  permissions: {oct(mode)} ({'ok' if not mode & 0o077 else 'TOO OPEN'})")
    print(f"  outside Git worktrees: {not _inside_git_worktree(path)}")
    for k, ok in presence(path).items():
        print(f"  {k:20s} {'present' if ok else 'ABSENT'}")
    bad = forbidden_keys(read_values(path))
    print(f"  forbidden names: {bad or 'none'}")
    try:
        load(path)
    except ConfigError as e:
        print(f"NOT READY: {e}")
        return 1
    print("READY (values not shown)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
