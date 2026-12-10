"""Home research list -> Match Lab: a row click always opens the match.

Regression (found during CP9.6-B/C owner review): the same click also re-rendered the
list (to move the highlight), replacing the row components whose click triggers the
navigation; Dash then discarded the navigation whenever the list response arrived first,
so roughly half of clicks did nothing. The list now only records the selection and the
highlight moves in the browser."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from datetime import timedelta

import pytest

from diski9.app import create_app
from diski9.app.data import ScreenerData
from diski9.db import make_engine

from . import football_tools_store as S
from .test_app import _free_port

ATTEMPTS = 6

SCRIPT = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = [];
  for (let i = 0; i < ATTEMPTS; i++) {
    const p = await (await b.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
    await p.goto(BASE);
    await p.waitForSelector('tr.row', { state: 'visible', timeout: 20000 });
    await p.locator('tr.row').nth(i % 3).click();
    let opened = true;
    try { await p.waitForURL(/\/lab\?fixture=/, { timeout: 8000 }); } catch (e) { opened = false; }
    out.push(opened);
    await p.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_every_row_click_opens_the_match_lab(tmp_path):
    """The football-tools store (its list is slow enough to lose the race before the
    fix: about half of clicks did nothing), clock in the week of its upcoming fixtures."""
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    path = tmp_path / "store.sqlite"
    S.build(path)
    now = S.NOW + timedelta(hours=12)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=3600, clock=lambda: now)
    port = _free_port()
    srv = make_server("127.0.0.1", port, create_app(data).server, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    head = f"const BASE = 'http://127.0.0.1:{port}/'; const ATTEMPTS = {ATTEMPTS};\n"
    try:
        res = subprocess.run(["node", "-e", head + SCRIPT], capture_output=True, text=True,
                             timeout=240)  # fmt: skip
        assert res.returncode == 0, res.stderr
    finally:
        srv.shutdown()
    assert json.loads(res.stdout.strip().splitlines()[-1]) == [True] * ATTEMPTS
