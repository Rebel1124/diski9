import os
import stat
import subprocess

import pytest
from conftest import SPIKE

from lucy_spike import config

SECRET = "sk-THIS-MUST-NEVER-BE-PRINTED"
SCRIPT = SPIKE / "scripts" / "init_env.sh"


def write_env(path, extra=""):
    path.write_text("\n".join(f"{k}={SECRET}" for k in config.REQUIRED) + "\n" + extra)
    path.chmod(0o600)
    return path


def test_init_script_creates_700_600_and_never_overwrites(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}
    env.pop("LUCY_ENV_FILE", None)
    out = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=True)
    f = home / ".config/diski9/lucy-spike.env"
    assert "CREATED" in out.stdout
    assert stat.S_IMODE(f.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    text = f.read_text()
    for k in config.REQUIRED:
        assert f"\n{k}=\n" in text
    f.write_text(text.replace("OPENAI_API_KEY=", f"OPENAI_API_KEY={SECRET}"))
    out = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=True)
    assert "not overwritten" in out.stdout and SECRET in f.read_text()
    assert SECRET not in out.stdout + out.stderr


def test_init_script_refuses_inside_git_worktree(tmp_path):
    env = {**os.environ, "LUCY_ENV_FILE": str(SPIKE / "local" / "nope" / "x.env")}
    out = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
    assert out.returncode == 2 and "REFUSED" in out.stderr
    assert not (SPIKE / "local" / "nope").exists()


def test_load_and_presence_never_expose_values(tmp_path, capsys, monkeypatch):
    p = write_env(tmp_path / "lucy.env")
    creds = config.load(p)
    assert creds.get("OPENAI_API_KEY") == SECRET
    assert SECRET not in repr(creds) and SECRET not in str(creds)
    assert config.presence(p) == {k: True for k in config.REQUIRED}
    assert "OPENAI_API_KEY" not in os.environ or os.environ["OPENAI_API_KEY"] != SECRET
    monkeypatch.setenv("LUCY_ENV_FILE", str(p))
    assert config.main() == 0
    out = capsys.readouterr().out
    assert SECRET not in out and "READY" in out and "present" in out


@pytest.mark.parametrize(
    "extra",
    [
        "DISKI9_API_FOOTBALL_KEY=x",
        "APISPORTS_KEY=x",
        "DATABASE_URL=postgres://x",
        "x_rapidapi_key=y",
    ],
)
def test_forbidden_credentials_refused(tmp_path, extra):
    p = write_env(tmp_path / "lucy.env", extra)
    with pytest.raises(config.ConfigError, match="forbidden") as e:
        config.load(p)
    assert SECRET not in str(e.value)


def test_forbidden_in_process_environment(tmp_path, monkeypatch):
    p = write_env(tmp_path / "lucy.env")
    monkeypatch.setenv("DISKI9_API_FOOTBALL_KEY", "x")
    with pytest.raises(config.ConfigError, match="environment"):
        config.load(p)


def test_permissions_missing_values_and_location(tmp_path):
    p = write_env(tmp_path / "lucy.env")
    p.chmod(0o644)
    with pytest.raises(config.ConfigError, match="permissions"):
        config.load(p)
    p.chmod(0o600)
    p.write_text("OPENAI_API_KEY=\n")
    with pytest.raises(config.ConfigError, match="missing values"):
        config.load(p)
    inside = SPIKE / "local" / "test-inside.env"
    inside.parent.mkdir(exist_ok=True)
    write_env(inside)
    try:
        with pytest.raises(config.ConfigError, match="Git worktree"):
            config.load(inside)
    finally:
        inside.unlink()
