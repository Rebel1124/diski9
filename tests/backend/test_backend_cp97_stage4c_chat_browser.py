"""CP9.7 Stage 4C (R-4C-6) in the browser: the owner's message and Lucy's Thinking stay
visible while a turn is in flight, with a Your View card in the transcript (the S3b case:
the card's selection callback used to redraw the transcript from the saved history and
erase both), and a second request cannot be started while one is processing.

The real page, callbacks and Your View card; the local transport with the turn slowed to
about three seconds. Cases: a successful reply, an engine failure (the notice replaces
Thinking), a crash (the message goes back in the box), and repeated Send, Enter and chip
events during the turn (exactly one turn runs). No provider is contacted."""

from __future__ import annotations

import json
import threading
import time

import pytest
from test_backend_cp97_your_view_apply import Recorder, no_source_lock
from test_backend_cp97_your_view_browser import _demo_user

from diski9.app import create_app, lucy_your_view
from diski9.app.data import ScreenerData
from diski9.app.lucy_proposal_desk import YourViewDesk
from diski9.backend.repositories.your_view_approvals import SharedProposalBook
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy.model import ScriptedModel
from tests import demo_store as D
from tests.test_cp96d_lucy_ui import _node, _serve
from tests.test_cp96s3 import researched

JOURNEY = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [] };
  const p = await (await b.newContext({ viewport: { width: 1280, height: 1100 } })).newPage();
  p.on('pageerror', e => out.errors.push(e.message));
  await p.goto(BASE + 'lucy');
  await p.waitForSelector('.lucy-page .lucy-cc-yv', { timeout: 30000 });
  await p.waitForTimeout(1200);
  const box = p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first();
  const tx = () => p.locator('.lucy-page .lucy-transcript').innerText();
  await box.fill(MESSAGE);
  await p.locator('.lucy-page .lucy-send').click();
  // CI #247: the page draws the owner's message (with Thinking) asynchronously after the
  // click; sampling starts once that draw is seen. Bounded well inside the 3 s turn, so the
  // samples still cover the turn in flight; never drawn within it: the journey fails
  const sent = Date.now();
  await p.waitForFunction((m) => { const t = document.querySelector('.lucy-page .lucy-transcript');
    return !!t && t.innerText.includes(m); }, MESSAGE, { timeout: DRAW_MS, polling: 'raf' });
  out.drawnMs = Date.now() - sent;
  out.samples = [];
  for (let i = 0; i < 10; i++) {          // about 2.5 s while the turn runs
    const t = await tx();
    out.samples.push({ owner: t.includes(MESSAGE), thinking: t.includes('Thinking') });
    if (REPEAT && i === 2) {               // repeated input events during the turn
      await box.fill(MESSAGE); await box.press('Enter');
      await p.locator('.lucy-page .lucy-send').click({ force: true });
      const chip = p.locator('.lucy-page .lucy-chip').first();
      if (await chip.count()) { await chip.click({ force: true }); }
      out.kept = await box.inputValue();
    }
    await p.waitForTimeout(250);
  }
  await p.waitForFunction(() => !document.querySelector('.lucy-page .lucy-transcript')
    .innerText.includes('Thinking'), null, { timeout: 20000 });
  await p.waitForTimeout(600);
  out.after = await tx();
  out.box = await box.inputValue();
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _page(engine, tmp_path, mode):
    path = tmp_path / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    svc = researched(store)
    _demo_user(engine)
    svc.your_view = YourViewDesk(engine, lambda fid: lucy_your_view.live_baseline(None, data, fid),
                                 recorder=Recorder(), book=SharedProposalBook(engine),
                                 source_lock=no_source_lock)  # fmt: skip
    svc.send(None, "Apply your research to my view.", bound=svc.binding())
    seq = svc.open().thread(D.MAIN).turns[-1].seq
    svc.propose_your_view({"source": "research", "areas": ["squad", "fitness"], "side": None},
                          D.MAIN, reply_seq=seq)  # fmt: skip
    real, calls = svc.send, []

    def slow(*a, **k):
        calls.append(threading.get_ident())
        time.sleep(3)
        if mode == "crash":
            raise RuntimeError("boom")
        if mode == "failure":  # the engine's own failure path: the model gives nothing
            svc.model = ScriptedModel([])
        return real(*a, **k)

    svc.send = slow
    return data, svc, calls


def _run(engine, tmp_path, mode, *, repeat=False, message="Does that change the draw?"):
    data, svc, calls = _page(engine, tmp_path, mode)
    srv, base = _serve(create_app(data, lucy=svc))
    try:
        head = (f"const BASE = '{base}'; const MESSAGE = {json.dumps(message)}; "
                f"const REPEAT = {json.dumps(repeat)}; const DRAW_MS = {DRAW_MS};\n")  # fmt: skip
        out = _node(JOURNEY, head)
    finally:
        srv.shutdown()
    assert out["errors"] == [], out["errors"]
    return out, calls


# CI #247: the longest the page may take to draw the owner's message after Send. Bounded
# well inside the 3 s turn (``_page``), so the 10 samples (about 2.5 s) still run while it
# is in flight; a message that never appears fails the journey
DRAW_MS = 1000


def _visible_throughout(out):
    assert 0 <= out["drawnMs"] <= DRAW_MS, out["drawnMs"]
    assert len(out["samples"]) == 10
    assert all(s["owner"] and s["thinking"] for s in out["samples"]), out["samples"]


def test_message_and_thinking_stay_visible_until_the_reply(engine, tmp_path):
    out, calls = _run(engine, tmp_path, "ok")
    _visible_throughout(out)
    assert len(calls) == 1
    assert "Does that change the draw?" in out["after"] and "Thinking" not in out["after"]


def test_a_failure_notice_replaces_thinking(engine, tmp_path):
    out, calls = _run(engine, tmp_path, "failure")
    _visible_throughout(out)
    assert len(calls) == 1 and "Thinking" not in out["after"]
    assert "Does that change the draw?" in out["after"]  # the question stays in history


def test_a_crash_gives_the_message_back(engine, tmp_path):
    out, calls = _run(engine, tmp_path, "crash")
    _visible_throughout(out)
    assert "Your message is back in the box" in out["after"]
    assert out["box"] == "Does that change the draw?"


@pytest.mark.parametrize("mode", ["ok"])
def test_repeated_send_enter_and_chip_start_nothing_while_processing(engine, tmp_path, mode):
    out, calls = _run(engine, tmp_path, mode, repeat=True)
    _visible_throughout(out)
    assert len(calls) == 1  # one turn, however many input events
    assert out["kept"] == "Does that change the draw?"  # newly typed text stays in the box
    assert out["after"].count("Does that change the draw?") == 1
