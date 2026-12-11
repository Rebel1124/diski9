"""CP9.6 (CI 229): rapid builder selections under slow server responses.

The defect: a selection made before the previous selection's response arrived discarded
the earlier picks (reproduced at 1/9; record ``docs/architecture/phase9_cp96/
builder_rapid_selection_design.md``). These browser tests slow only the selection
callback on the server (a WSGI wrapper; everything else unchanged) and, where stated,
make one of its requests fail before processing or lose its response after processing.

Synchronisation: taps are never waited for between each other beyond the stated gap;
each test waits once, at the end, for the queue to settle (``data-d9pending`` = 0 and
no status line), which waits for the outcome of every tap, not between taps. Without
the correction there is no such signal and the helper falls back to a bounded wait, so
the same tests are the negative control against the uncorrected code.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import threading
import time

import pytest

from diski9.app.challenge.service import ChallengeService
from diski9.challenge.structured import SelectionBlock, selection_blocks

from .test_app import data, populated  # noqa: F401  (fixtures)
from .test_challenge_ui import _Data, valid_keys

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not available")


def _is_reducer(body: bytes) -> bool:
    try:
        out = json.loads(body or b"{}").get("output", "")
    except ValueError:
        return False
    return "ch-session.data" in out and "ch-flash.data" in out


def _carries_taps(body: bytes) -> bool:
    """A reducer request triggered by the selection queue (not the gate's own no-op)."""
    try:
        return "ch-intents.data" in (json.loads(body or b"{}").get("changedPropIds") or [])
    except ValueError:
        return False


class Slow:
    """WSGI wrapper: delays the selection reducer; optionally fails its nth request
    before processing (``before``) or after processing, losing the response (``after``)."""

    def __init__(self, app, delay=0.0, fail=None, nth=0):
        self.app, self.delay, self.fail, self.nth = app, delay, fail, nth
        self.count = self.taps = 0
        self.lock = threading.Lock()

    def __call__(self, environ, start_response):
        if not environ.get("PATH_INFO", "").endswith("_dash-update-component"):
            return self.app(environ, start_response)
        n = int(environ.get("CONTENT_LENGTH") or 0)
        body = environ["wsgi.input"].read(n) if n else b""
        environ["wsgi.input"] = io.BytesIO(body)
        if not _is_reducer(body):
            return self.app(environ, start_response)
        if os.environ.get("D9_DEBUG_SLOW"):
            print("REDUCER", json.loads(body).get("changedPropIds"), flush=True)
        with self.lock:
            self.count += 1
            if _carries_taps(body):
                self.taps += 1
            mine = self.taps if _carries_taps(body) else 0
        time.sleep(self.delay)
        failing = self.fail is not None and mine == self.nth
        if failing and self.fail == "before":
            start_response("500 INTERNAL SERVER ERROR", [("Content-Type", "text/plain")])
            return [b"injected failure before processing"]
        if failing and self.fail == "after":
            sink = []
            list(self.app(environ, lambda *a, **k: sink.append(a)))  # processed, then lost
            start_response("500 INTERNAL SERVER ERROR", [("Content-Type", "text/plain")])
            return [b"injected failure after processing (response lost)"]
        return self.app(environ, start_response)


PRELUDE = """
const { chromium, devices } = require('playwright');
const sel = (o) => `[id='${JSON.stringify(o)}']`;
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ ...devices['iPhone 13'] });
  await ctx.addInitScript(() => { window.__d9StuckMs = 1500; });
  const p = await ctx.newPage();
  const out = { errors: [] };
  p.on('pageerror', e => out.errors.push(e.message));
  await p.goto('http://127.0.0.1:%(port)d/');
  await p.locator('.pb-rules .ch-howto > summary').click(); await p.locator('#pb-demo').click();
  await p.waitForSelector('#ch-root .ch-page', { state: 'visible' });
  await p.waitForSelector('text=Demonstration round.');
  await p.waitForTimeout(400); await p.waitForLoadState('networkidle');
  const tap = async (k, t = 'pick') => { await p.locator(sel({k, t})).tap(); };
  const settle = async (ms = 30000) => {
    const t0 = Date.now(); await p.waitForTimeout(200);
    while (Date.now() - t0 < ms) {
      const v = await p.evaluate(() => document.body.dataset.d9pending);
      const on = await p.evaluate(() => {
        const e = document.querySelector('#ch-qstatus'); return !!e && e.className.includes('on'); });
      if (v === undefined && Date.now() - t0 > 5000) return 'no-signal';
      if (v === '0' && !on) return 'settled';
      await p.waitForTimeout(100);
    }
    return 'timeout';
  };
  const picked = async () => p.locator('.is-selected').evaluateAll(
    es => es.map(e => JSON.parse(e.id).k).sort());
  const total = async () => p.locator('.ch-total').innerText();
  const flash = async () => (await p.locator('.ch-flash').allInnerTexts()).join(' ');
  const status = async () => p.evaluate(() => {
    const e = document.querySelector('#ch-qstatus'); return e ? e.innerText : null; });
  const onReview = async () => p.locator(sel({i: 0, t: 'submit'})).count();
  const multi = async () => p.evaluate(() => (window.__d9Queue || {}).multi || 0);
  try {
%(body)s
  } catch (e) { out.fatal = String(e); }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.fixture
def builder(data, monkeypatch):  # noqa: F811
    """Start the app on the demonstration round behind :class:`Slow`; return a runner."""
    from werkzeug.serving import make_server

    from diski9.app import create_app

    from .test_app import _free_port

    snap = ChallengeService(_Data()).demo()
    monkeypatch.setattr(ChallengeService, "demo", lambda self: snap)
    servers = []

    def run(body: str, *, delay=0.0, fail=None, nth=0):
        app = create_app(data).server
        slow = Slow(app.wsgi_app, delay, fail, nth)
        app.wsgi_app = slow
        port = _free_port()
        srv = make_server("127.0.0.1", port, app, threaded=True)
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        script = PRELUDE.replace("%(port)d", str(port)).replace("%(body)s", body)
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=240)
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
        assert "fatal" not in out, out
        out["requests"] = slow.count
        return out

    yield snap, run
    for s in servers:
        s.shutdown()


def _nine(snap):
    return valid_keys(snap, {f.fixture_id for f in snap.fixtures[:10]})


def _taps(keys, gap, idle=False):
    wait = ("await p.waitForTimeout(400); await p.waitForLoadState('networkidle');" if idle
            else (f"await p.waitForTimeout({gap});" if gap else ""))  # fmt: skip
    return "\n".join(f"await tap({json.dumps(k)}); {wait}" for k in keys)


# ---------------------------------------------------------------- nine rapid selections
@pytest.mark.parametrize(
    ("delay", "gap", "idle"),
    [(0.4, 300, False),  # the reproduced 300 ms taps, 400 ms responses
     (0.5, 400, True),   # the existing test's 400 ms pattern, 500 ms responses
     (0.8, 100, False)],  # very fast taps, slow responses
)  # fmt: skip
def test_nine_rapid_selections_are_all_kept(builder, delay, gap, idle):
    snap, run = builder
    keys = _nine(snap)
    out = run(
        _taps(keys, gap, idle)
        + """
    out.settle = await settle(); out.total = await total(); out.picked = await picked();
    out.multi = await multi(); out.flash = await flash();""",
        delay=delay,
    )
    assert out["settle"] == "settled", out
    assert out["total"] == "9/9" and out["picked"] == sorted(keys), out
    assert out["multi"] == 0, out  # Dash never merged two taps before the capture saw them
    assert out["errors"] == [], out


# ---------------------------------------------------------- add / remove / double taps
def test_rapid_add_remove_and_double_taps_follow_the_tap_sequence(builder):
    snap, run = builder
    a, b, c, d = _nine(snap)[:4]
    seq = [a, b, a, c, b, d, d, d]  # a off, b off, d on (three taps)
    out = run(
        _taps(seq, 120)
        + """
    out.settle = await settle(); out.picked = await picked();""",
        delay=0.6,
    )
    assert out["settle"] == "settled", out
    assert out["picked"] == sorted([c, d]), out


def test_rapid_removals_from_the_tracker_are_all_applied(builder):
    snap, run = builder
    keys = _nine(snap)[:5]
    out = run(
        _taps(keys, 0)
        + """
    await settle();
    """
        + "\n".join(
            f"await p.locator(sel({{k: {json.dumps(k)}, t: 'remove'}})).first().tap();"
            " await p.waitForTimeout(150);"
            for k in keys[:3]
        )
        + """
    out.settle = await settle(); out.picked = await picked();""",
        delay=0.6,
    )
    assert out["settle"] == "settled", out
    assert out["picked"] == sorted(keys[3:]), out


def _full_bucket(snap):
    """Outcomes on distinct matches in one bucket, one more than its quota allows."""
    cfg = snap.config
    for bucket in reversed(cfg.bucket_codes):
        chosen, keys = [], []
        for o in snap.outcomes:
            if o.fixture_id in {x.fixture_id for x in chosen}:
                continue
            block = selection_blocks(chosen, snap.outcomes, snap.snapshot_at, cfg).get(o.key)
            if cfg.classify(o.market_probability) != bucket:
                continue
            if block is None:
                chosen.append(o)
                keys.append("|".join(map(str, o.key)))
            elif block is SelectionBlock.BUCKET_FULL and chosen:
                return keys, "|".join(map(str, o.key))
    raise AssertionError("no full bucket in the demonstration round")


def test_a_pick_beyond_a_full_bucket_is_refused_with_its_message(builder):
    snap, run = builder
    fits, extra = _full_bucket(snap)
    out = run(_taps([*fits, extra], 100) + """
    out.settle = await settle(); out.picked = await picked(); out.flash = await flash();""",
              delay=0.6)  # fmt: skip
    assert out["settle"] == "settled", out
    assert out["picked"] == sorted(fits), out
    assert "bucket is full" in out["flash"], out


# ------------------------------------------------------------ review waits for the result
def test_review_waits_until_the_participant_has_seen_the_complete_portfolio(builder):
    """Review is enabled only for a complete portfolio. When the portfolio changes in the
    same request as a Review click (here: a pick removed and re-added while an earlier
    request is still in flight), Review waits for the participant to see the result."""
    snap, run = builder
    keys = _nine(snap)
    review = '{\\"i\\":\\"tracker\\",\\"t\\":\\"nav\\",\\"to\\":\\"review\\"}'
    x = json.dumps(keys[0])
    out = run(_taps(keys, 0) + f"""
    out.first = await settle();
    await tap({x}); await p.waitForTimeout(80); await tap({x}); await p.waitForTimeout(40);
    // on screen Review is dimmed while changes wait; click it in the DOM anyway
    await p.evaluate(() => document.getElementById("{review}").click());
    out.settle = await settle(); out.flash = await flash(); out.total = await total();
    out.onReview = await onReview();
    await p.evaluate(() => document.getElementById("{review}").click());  // now seen
    await p.waitForTimeout(1500); await settle();
    out.reviewAfter = await onReview();""",
              delay=0.8)  # fmt: skip
    assert out["first"] == "settled" and out["settle"] == "settled", out
    assert out["total"] == "9/9", out
    assert "check your portfolio" in out["flash"] and out["onReview"] == 0, out
    assert out["reviewAfter"] > 0, out  # the participant can then review normally


# ------------------------------------------------------------------- failed requests
def test_a_request_that_fails_before_processing_is_explained_and_recovered(builder):
    snap, run = builder
    keys = _nine(snap)[:3]
    out = run(f"""
    await tap({json.dumps(keys[0])});
    await p.waitForTimeout(2600);  // longer than the (test) 1.5 s explanation delay
    out.stuck = await status(); out.pendingFlag = await p.evaluate(() => window.__d9Pending);
    out.savedShown = await p.locator('.ch-save-state.ok').count();
    await p.locator('#ch-qstatus button').tap();  // explicit recovery
    out.settle1 = await settle(); out.picked1 = await picked();
    """ + _taps(keys[1:], 0) + """
    out.settle = await settle(); out.picked = await picked();""", delay=0.3, fail="before",
              nth=1)  # fmt: skip
    assert "not been confirmed" in (out["stuck"] or "") and out["pendingFlag"], out
    assert out["settle1"] == "settled" and out["picked1"] == [keys[0]], out
    assert out["settle"] == "settled" and out["picked"] == sorted(keys), out


def test_a_failed_request_is_recovered_by_the_next_tap_in_order(builder):
    snap, run = builder
    keys = _nine(snap)[:3]
    out = run(_taps(keys, 0) + """
    out.settle = await settle(); out.picked = await picked();""", delay=0.3, fail="before",
              nth=1)  # fmt: skip
    assert out["settle"] == "settled" and out["picked"] == sorted(keys), out


def test_a_lost_response_after_processing_never_reverses_a_selection(builder):
    """A tap is replayed after its response was lost: as an idempotent "add" it cannot
    turn into a removal (the toggle hazard)."""
    snap, run = builder
    a, b = _nine(snap)[:2]
    out = run(f"""
    await tap({json.dumps(a)});
    await p.waitForTimeout(2600);
    out.stuck = await status();
    await tap({json.dumps(b)});  // the next tap also re-applies the unconfirmed one
    out.settle = await settle(); out.picked = await picked();
    out.ops = await p.evaluate(() => (window.__d9Queue.items || []).map(i => i.op));""",
              delay=0.3, fail="after", nth=1)  # fmt: skip
    assert "not been confirmed" in (out["stuck"] or ""), out
    assert out["settle"] == "settled" and out["picked"] == sorted([a, b]), out


def test_new_taps_while_earlier_ones_are_acknowledged_are_kept(builder):
    snap, run = builder
    keys = _nine(snap)[:6]
    # three taps, then three more timed to land while the first responses are returning
    out = run(_taps(keys[:3], 50) + "\nawait p.waitForTimeout(650);\n" + _taps(keys[3:], 90)
              + """
    out.settle = await settle(); out.picked = await picked();""", delay=0.7)  # fmt: skip
    assert out["settle"] == "settled" and out["picked"] == sorted(keys), out


def test_no_status_line_and_one_request_per_tap_at_normal_speed(builder):
    snap, run = builder
    keys = _nine(snap)[:3]
    out = run(
        _taps(keys, 700)
        + """
    out.settle = await settle(); out.picked = await picked();"""
    )
    assert out["settle"] == "settled" and out["picked"] == sorted(keys), out
    assert out["requests"] <= 2 * len(keys) + 2, out  # the gate adds at most a no-op each
