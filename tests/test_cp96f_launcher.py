"""CP9.6-F launcher corrections (failed live start, 11 Dec 2026): bounded readiness,
continuous worker-output monitoring, the circuit breaker, whole-group shutdown, port
release and session records. Offline: fake web and worker children on local ports; no
provider, LiveKit or database is touched.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from diski9.lucy import live_session as L

FAKE = textwrap.dedent(
    r"""
    import http.server, os, subprocess, sys, threading, time
    role, port = os.environ["FAKE_ROLE"], int(os.environ["FAKE_PORT"])
    E = os.environ.get

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if role == "web" and self.path == "/healthz":
                code = 200
            elif role == "web" and self.path == "/lucy/ready":
                if self.headers.get("X-Lucy-Readiness") != E("FAKE_TOKEN"):
                    code = 404
                else:
                    code = 200 if E("FAKE_LUCY") == "ready" else 503
            elif role == "worker" and self.path == "/":
                code = int(E("FAKE_REGISTERED", "200"))
            else:
                code = 404
            self.send_response(code)
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if E("FAKE_GRANDCHILD"):
        g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        open(E("FAKE_GRANDCHILD"), "w").write(str(g.pid))
    if role == "worker":
        for i in range(int(E("FAKE_FLOOD", "0"))):
            print(f"flood line {i} " + "x" * 80, flush=False)
        for _ in range(int(E("FAKE_INIT_ERRORS", "0"))):
            print('{"message": "error initializing process", "level": "ERROR"}', flush=True)
        for _ in range(int(E("FAKE_INIT_OK", "1"))):
            print('{"message": "process initialized", "level": "INFO"}', flush=True)
    start = time.monotonic()
    late = float(E("FAKE_LATE_ERRORS_AFTER", "0") or 0)
    exit_after = float(E("FAKE_EXIT_AFTER", "0") or 0)
    while True:
        t = time.monotonic() - start
        if late and t > late:
            for _ in range(int(E("FAKE_LATE_ERROR_COUNT", "5"))):
                print('{"message": "error initializing process"}', flush=True)
            late = 0
        if exit_after and t > exit_after:
            sys.exit(1)
        time.sleep(0.05)
    """
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


@pytest.fixture
def world(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    web, worker = free_port(), free_port()
    record = tmp_path / "session-20261211T120000Z.json"
    record.write_text(json.dumps({"started_at": "x", "status": "starting"}))
    old = tmp_path / "session-20261211T080841Z.json"  # the earlier failed start
    old.write_text('{"started_at": "2026-12-11T08:08:41Z"}')
    token = "t" * 64

    def run(web_env=None, worker_env=None, *, timeout_s=8.0, breaker=3, on_ready="stop"):
        # By default a run that reaches READY is stopped at once, so a scenario that must
        # never become ready fails its assertions promptly instead of hanging (M7).
        if on_ready == "stop":
            on_ready = stop_soon(0.05)
        env = {"PATH": os.environ.get("PATH", ""), "FAKE_TOKEN": token}
        wenv = {**env, "FAKE_ROLE": "web", "FAKE_PORT": str(web), "FAKE_LUCY": "ready",
                **(web_env or {})}  # fmt: skip
        kenv = {**env, "FAKE_ROLE": "worker", "FAKE_PORT": str(worker), **(worker_env or {})}
        checks = [
            ("web /healthz", lambda m: L._http_status(f"http://127.0.0.1:{web}/healthz") == 200),
            ("Lucy runtime", lambda m: L._http_status(f"http://127.0.0.1:{web}/lucy/ready",
                                                      {"X-Lucy-Readiness": token}) == 200),
            ("worker registered", lambda m: L._http_status(f"http://127.0.0.1:{worker}/") == 200),
            ("worker process initialised", L._worker_initialised),
        ]  # fmt: skip
        out: list[str] = []
        children = [
            ("web", ["env", *[f"{k}={v}" for k, v in wenv.items()], sys.executable, str(script)],
             False),
            ("worker", ["env", *[f"{k}={v}" for k, v in kenv.items()], sys.executable,
                        str(script)], True),
        ]  # fmt: skip
        t0 = time.monotonic()
        rc = L.supervise(children, env, ready_checks=checks, record=record, ports=(web, worker),
                         timeout_s=timeout_s, breaker=breaker, poll_s=0.05,
                         on_ready=on_ready, echo=out.append)  # fmt: skip
        return rc, json.loads(record.read_text()), out, time.monotonic() - t0

    def stop_soon(delay=0.3):
        def go():
            time.sleep(delay)
            os.kill(os.getpid(), signal.SIGINT)

        import threading

        return lambda: threading.Thread(target=go, daemon=True).start()

    return {"run": run, "stop_soon": stop_soon, "record": record, "old": old, "web": web,
            "worker": worker, "tmp": tmp_path}  # fmt: skip


def test_ready_only_when_every_condition_holds_then_clean_owner_stop(world):
    gpid = world["tmp"] / "grandchild.pid"
    rc, rec, out, _ = world["run"](worker_env={"FAKE_GRANDCHILD": str(gpid)},
                                   on_ready=world["stop_soon"]())  # fmt: skip
    assert rc == 0
    assert rec["ready_at"] and rec["stop_reason"] == "owner_stop" and rec["ports_released"]
    assert "failed_start" not in rec
    assert not alive(int(gpid.read_text()))  # the worker's own child process ended too
    assert L._port_free(world["web"]) and L._port_free(world["worker"])
    assert any("process initialized" in x for x in out)  # worker output consumed
    assert (world["record"].with_name(world["record"].stem + "-worker.log")).is_file()
    assert world["old"].read_text() == '{"started_at": "2026-12-11T08:08:41Z"}'  # untouched


def test_dash_healthy_but_lucy_unavailable_is_not_ready(world):
    rc, rec, out, took = world["run"](web_env={"FAKE_LUCY": "unavailable"}, timeout_s=2)
    assert rc == 1 and "ready_at" not in rec
    assert rec["failed_start"]["reason"].startswith("readiness_timeout")
    assert "Lucy runtime" in rec["failed_start"]["reason"] and rec["ports_released"]
    assert "READY" not in " ".join(out)


def test_worker_not_registered_is_not_ready(world):
    rc, rec, _, _ = world["run"](worker_env={"FAKE_REGISTERED": "503"}, timeout_s=2)
    assert rc == 1 and "worker registered" in rec["failed_start"]["reason"]


def test_no_initialised_job_process_is_not_ready(world):
    rc, rec, _, _ = world["run"](worker_env={"FAKE_INIT_OK": "0"}, timeout_s=2)
    assert rc == 1 and "worker process initialised" in rec["failed_start"]["reason"]


def test_circuit_breaker_stops_a_failing_start_promptly(world):
    rc, rec, _, took = world["run"](worker_env={"FAKE_INIT_ERRORS": "2000", "FAKE_INIT_OK": "0"},
                                    timeout_s=60)  # fmt: skip
    assert rc == 1 and rec["failed_start"]["reason"].startswith("startup_init_error")
    assert took < 20  # not the 60 s readiness window
    assert rec["ports_released"]


def test_a_single_initialisation_error_fails_the_start_without_ready(world):
    # every other readiness condition holds (a process also initialised): one error
    # during startup is still a failed start, promptly, and READY is never declared
    rc, rec, out, took = world["run"](worker_env={"FAKE_INIT_ERRORS": "1"}, timeout_s=60)
    assert rc == 1 and "ready_at" not in rec
    assert rec["failed_start"]["reason"].startswith("startup_init_error (1 ")
    assert took < 20 and rec["ports_released"]
    assert not any(x.startswith("READY") for x in out)


@pytest.mark.parametrize("late", [1, 2])
def test_fewer_than_three_errors_during_the_session_do_not_stop_it(world, late):
    rc, rec, _, _ = world["run"](worker_env={"FAKE_LATE_ERRORS_AFTER": "0.5",
                                             "FAKE_LATE_ERROR_COUNT": str(late)},
                                 on_ready=world["stop_soon"](2.0), timeout_s=8)  # fmt: skip
    assert rc == 0 and rec["ready_at"] and rec["stop_reason"] == "owner_stop"


def test_the_third_error_during_the_session_trips_the_breaker(world):
    rc, rec, _, _ = world["run"](worker_env={"FAKE_LATE_ERRORS_AFTER": "0.5",
                                             "FAKE_LATE_ERROR_COUNT": "3"},
                                 on_ready=None, timeout_s=8)  # fmt: skip
    assert rc == 1 and rec["ready_at"]
    assert rec["stop_reason"].startswith("circuit_breaker (3 ")


def test_circuit_breaker_during_the_session(world):
    rc, rec, _, _ = world["run"](worker_env={"FAKE_LATE_ERRORS_AFTER": "1.5"}, timeout_s=8,
                                 on_ready=None)  # fmt: skip
    assert rc == 1 and rec["ready_at"]  # it was ready first
    assert rec["stop_reason"].startswith("circuit_breaker") and rec["ports_released"]


def test_unexpected_child_exit_stops_everything(world):
    rc, rec, _, _ = world["run"](worker_env={"FAKE_EXIT_AFTER": "0.5", "FAKE_INIT_OK": "0"},
                                 timeout_s=8)  # fmt: skip
    assert rc == 1 and rec["failed_start"]["reason"] == "unexpected exit: worker"
    assert L._port_free(world["web"])


def test_large_worker_output_never_blocks(world):
    rc, rec, out, took = world["run"](worker_env={"FAKE_FLOOD": "200000"},
                                      on_ready=world["stop_soon"](), timeout_s=30)  # fmt: skip
    assert rc == 0 and rec["ready_at"] and took < 30
    assert sum(1 for x in out if x.startswith("flood line")) == 200000


def test_launcher_refuses_busy_ports_and_strips_provider_keys(tmp_path, monkeypatch):
    env = L.child_env(
        {"PATH": "/bin", "DEEPGRAM_API_KEY": "d", "CARTESIA_API_KEY": "c",
         "DISKI9_API_FOOTBALL_KEY": "f", "LUCY_RESEARCH_ENABLED": "0", "LUCY_LIMITS_PROFILE": "private"},
        creds={"OPENAI_API_KEY": "o", "LIVEKIT_URL": "wss://x", "LIVEKIT_API_KEY": "k",
               "LIVEKIT_API_SECRET": "s" * 40},
        auth={}, appdb_url="postgresql+psycopg://u@h/diski9_phase9", store_url="sqlite:///f",
        secret="x" * 48, ceiling=L.session_ceiling(L.Decimal("9.029403"), L.Decimal("3.00")),
    )  # fmt: skip
    assert env["LUCY_RESEARCH_ENABLED"] == "1" and env["LUCY_LIMITS_PROFILE"] == "dev"
    # K6: exact to the ledger precision (was "12.03": rounded UP, 0.000597 above the cap)
    assert env["LUCY_MONTHLY_BUDGET_USD"] == "12.029403"
    for k in ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY", "DISKI9_API_FOOTBALL_KEY"):
        assert k not in env
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        assert not L._port_free(s.getsockname()[1])


def test_session_cap_and_application_ceiling_unchanged():
    # maximum session allowance US$10.00 (never a default; --cap is required; US$3.00 before
    # K6) and application ceiling US$35 (P9-CP98-AUTH-25-35; US$30 from K6, US$20 before)
    from diski9.match_research.budget import APPLICATION_CEILING_USD

    assert L.Decimal("10.00") == L.SESSION_CAP_USD and L.Decimal("35") == APPLICATION_CEILING_USD
    assert L.session_ceiling(L.Decimal("34.5"), L.Decimal("3.00")) == L.Decimal("35")
    assert (L.READINESS_TIMEOUT_S, L.CIRCUIT_BREAKER_ERRORS, L.WORKER_PORT) == (60, 3, 8081)


def test_start_prints_no_url_before_ready():
    src = Path(L.__file__).read_text()
    start = src[src.index("def cmd_start") :]
    assert "Started." not in start
    assert start.index("READY. Open") > start.index("def ready()")


def test_ctrl_c_on_the_launcher_process_stops_every_child(tmp_path):
    """End to end through a real launcher process: READY, then SIGINT to the launcher
    (as Ctrl-C would), and the web, worker and grandchild are gone, ports released."""
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    web, worker = free_port(), free_port()
    gpid = tmp_path / "g.pid"
    record = tmp_path / "session-x.json"
    record.write_text("{}")
    driver = tmp_path / "driver.py"
    driver.write_text(
        textwrap.dedent(f"""
        import sys
        from diski9.lucy import live_session as L
        env = {{"PATH": "/usr/bin:/bin", "FAKE_TOKEN": "t"}}
        def kid(role, port, extra):
            e = {{**env, "FAKE_ROLE": role, "FAKE_PORT": str(port), "FAKE_LUCY": "ready", **extra}}
            return ["env", *[f"{{k}}={{v}}" for k, v in e.items()], sys.executable, {str(script)!r}]
        checks = [("web", lambda m: L._http_status("http://127.0.0.1:{web}/healthz") == 200),
                  ("worker", lambda m: L._http_status("http://127.0.0.1:{worker}/") == 200),
                  ("init", L._worker_initialised)]
        sys.exit(L.supervise([("web", kid("web", {web}, {{}}), False),
                              ("worker", kid("worker", {worker}, {{"FAKE_GRANDCHILD": {str(gpid)!r}}}), True)],
                             env, ready_checks=checks, record=__import__("pathlib").Path({str(record)!r}),
                             ports=({web}, {worker}), timeout_s=10, poll_s=0.05,
                             on_ready=lambda: print("READY", flush=True)))
    """)
    )
    p = subprocess.Popen([sys.executable, str(driver)], stdout=subprocess.PIPE, text=True)
    for line in p.stdout:
        if line.strip() == "READY":
            break
    p.send_signal(signal.SIGINT)
    rest = p.communicate(timeout=40)[0]
    assert p.returncode == 0, rest
    rec = json.loads(record.read_text())
    assert rec["stop_reason"] == "owner_stop" and rec["ports_released"]
    assert not alive(int(gpid.read_text()))
    assert L._port_free(web) and L._port_free(worker)


def test_lucy_readiness_endpoint(monkeypatch):
    """``GET /lucy/ready``: 404 without the launcher's proof; 200 only when the running
    web process holds the production Lucy service on LiveKit; 503 otherwise."""
    from types import SimpleNamespace

    from flask import Flask

    from diski9.lucy import web as W

    monkeypatch.setenv("LUCY_SESSION_SECRET", "z" * 48)
    monkeypatch.setenv("LUCY_TRANSPORT", "livekit")
    holder = {"svc": None}
    app = Flask(__name__)
    W.register(app, lambda: holder["svc"])
    c = app.test_client()
    good = {W.READY_HEADER: W.readiness_token()}
    assert c.get("/lucy/ready").status_code == 404
    assert c.get("/lucy/ready", headers={W.READY_HEADER: "wrong"}).status_code == 404
    assert c.get("/lucy/ready", headers=good).status_code == 503  # Lucy unavailable
    live = SimpleNamespace(demo=False, runtime=SimpleNamespace(enabled=True, production=True))
    holder["svc"] = live
    r = c.get("/lucy/ready", headers=good)
    assert r.status_code == 200 and r.get_json() == {"lucy": "ready"}
    holder["svc"] = SimpleNamespace(demo=True, runtime=live.runtime)  # the demonstration
    assert c.get("/lucy/ready", headers=good).status_code == 503
    holder["svc"] = SimpleNamespace(
        demo=False, runtime=SimpleNamespace(enabled=False, production=True)
    )
    assert c.get("/lucy/ready", headers=good).status_code == 503
    monkeypatch.setenv("LUCY_TRANSPORT", "local")
    holder["svc"] = live
    assert c.get("/lucy/ready", headers=good).status_code == 503
