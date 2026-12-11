# ruff: noqa: E501
# fmt: off
"""Evidence (CI 229 investigation, 11 Dec 2026): rapid builder taps with a slowed selection
callback. Not collected by pytest. To rerun: copy into tests/ as test_zz_probe.py and run
`pytest -s tests/test_zz_probe.py`; delete it afterwards."""

from __future__ import annotations

import json
import subprocess
import threading
import time

import pytest

from diski9.app.challenge.service import ChallengeService

from .test_app import data, populated  # noqa: F401
from .test_challenge_ui import _Data, valid_keys
from .test_phase8_cp2a import _parse, strip_models

SCEN = [
    # (server delay per callback request in s, gap between taps in ms, wait for idle)
    (0.4, 900, False),   # control: each tap after the previous response
    (0.4, 300, False),   # second tap while the first is in flight
    (0.2, 400, True),    # the test's own pattern, callback 200 ms
    (0.5, 400, True),    # the test's own pattern, callback 500 ms
]


@pytest.mark.parametrize("delay,gap,idle", SCEN)
def test_probe(data, monkeypatch, delay, gap, idle):  # noqa: F811
    from flask import request
    from werkzeug.serving import make_server

    from diski9.app import create_app

    from .test_app import _free_port

    base = ChallengeService(_Data()).demo()
    keys = valid_keys(base, {f.fixture_id for f in base.fixtures[:10]})
    outs = [base.outcome(tuple(_parse(k))) for k in keys]
    stripped = strip_models(base, [o.fixture_id for o in outs[:4]])
    monkeypatch.setattr(ChallengeService, "demo", lambda self: stripped)
    app = create_app(data).server
    log = []

    @app.before_request
    def slow():
        if request.path.endswith("_dash-update-component"):
            body = request.get_json(silent=True) or {}
            out = body.get("output", "")
            log.append(out[:80])
            if "ch-session.data" in out and "ch-flash.data" in out:
                time.sleep(delay)

    port = _free_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    script = f"""
    const {{ chromium, devices }} = require('playwright');
    const KEYS = {json.dumps(keys)};
    const sel = (o) => `[id='${{JSON.stringify(o)}}']`;
    (async () => {{
      const b = await chromium.launch();
      const p = await (await b.newContext({{ ...devices['iPhone 13'] }})).newPage();
      const idle = async () => {{ await p.waitForTimeout(400); await p.waitForLoadState('networkidle'); }};
      await p.goto('http://127.0.0.1:{port}/');
      await p.locator('.pb-rules .ch-howto > summary').click(); await p.locator('#pb-demo').click();
      await p.waitForSelector('#ch-root .ch-page', {{ state: 'visible' }});
      await p.waitForSelector('text=Demonstration round.'); await idle();
      const totals = [];
      for (const k of KEYS) {{
        await p.locator(sel({{k, t: 'pick'}})).tap();
        if ({str(idle).lower()}) await idle(); else if ({gap}) await p.waitForTimeout({gap});
        totals.push(await p.locator('.ch-total').innerText());
      }}
      // settle completely, then read the final state
      await p.waitForTimeout(3000 + {int(delay * 1000)} * 12); await p.waitForLoadState('networkidle');
      const total = await p.locator('.ch-total').innerText();
      const selected = await p.locator('.is-selected').count();
      const which = await p.locator('.is-selected').evaluateAll(es => es.map(e => JSON.parse(e.id).k));
      console.log(JSON.stringify({{ totals, total, selected, which, first: KEYS[0], last: KEYS[KEYS.length-1] }}));
      await b.close();
    }})().catch(e => {{ console.error(e); process.exit(1); }});
    """
    try:
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=300)
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
        reduce_calls = sum(1 for o in log if "ch-session.data" in o and "ch-flash.data" in o)
        print(f"\nPROBE delay={delay} gap={gap} idle={idle} -> final {out['total']}, "
              f"selected={out['selected']}, after-each={out['totals']}, reduce_requests={reduce_calls} survivor={'first' if out['which']==[out['first']] else 'last' if out['which']==[out['last']] else out['which']}")
    finally:
        server.shutdown()
