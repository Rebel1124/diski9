"""CP9.7 S6-R: the live text client's connection renewal and late replies, run for real
(Node executes ``lucy_live.js`` against a fake LiveKit room and a controllable clock;
``tests/js/lucy_live_harness.js``). No network.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from diski9.lucy import web

ROOT = Path(__file__).resolve().parents[1]
JS = Path(web.STATIC_DIR) / "lucy_live.js"
HARNESS = ROOT / "tests" / "js" / "lucy_live_harness.js"


def run(src: Path = JS) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    out = subprocess.run([node, str(HARNESS), str(src)], capture_output=True, text=True,
                         timeout=60, check=True)  # fmt: skip
    return {d["name"]: d for d in map(json.loads, out.stdout.splitlines())}


@pytest.fixture(scope="module")
def results():
    return run()


def test_no_renewal_within_the_session(results):
    r = results["fresh"]
    assert (r["sessions"], r["rooms"], r["sent"], r["disconnects"]) == (1, 1, [1, 1], 0)
    assert results["before_margin"]["sessions"] == 1


def test_idle_renewal_drops_the_old_room_before_sending(results):
    r = results["idle_renewal"]
    assert r["sessions"] == 2 and r["rooms"] == 2 and r["first_room_state"] == "disconnected"
    # the message went once, through the new room only: never dispatched on both
    assert r["sent"] == [[1, "one"], [2, "two"]] and r["reply"] == "ok:two"


def test_no_renewal_while_a_reply_is_pending(results):
    r = results["pending_no_renewal"]
    assert r["rooms_mid"] == 1 and r["state_mid"] == "connected"
    assert r["reply"] == "ok:slow" and r["third"] == "ok:third" and r["sessions"] == 1


def test_failed_renewal_sends_nothing(results):
    r = results["renewal_fails"]
    assert r["stage"] == "session" and r["sent"] == ["one"]  # "two" went nowhere


def test_expired_refusal_keeps_the_existing_path(results):
    r = results["expired_refusal"]
    assert r["stage"] == "expired" and r["unsent"] == "one" and r["sent"] == 1
    assert r["state"] == "disconnected"  # the client never resends by itself


def test_late_replies_reach_the_page(results):
    assert results["late_reply"]["late"] == ["late answer"]


def test_session_endpoint_states_its_lifetime():
    src = (Path(web.__file__)).read_text()
    assert 'out["expires_in"] = SESSION_TTL_S' in src and web.SESSION_TTL_S == 600


def test_credential_lifetimes_unchanged():
    js = JS.read_text()
    assert "RENEW_MARGIN_S = 90" in js and "DEFAULT_TTL_S = 600" in js
    assert "setInterval" not in js  # no background activity while idle
