"""CP9.6-F (owner, 11 Dec 2026): the Identify stage's "Current league table" expander.

Reuses the existing sources (official API-Football standings snapshots via
``ingestion.reference.latest_standings``; otherwise the screener's
``computed_table`` from eligible results). Covers the cutoff (no look-ahead), the source
choice, ranking order, W/D/L consistency, highlighting, sorting, expander order and
default state, and unavailable-data handling. Offline; no provider call.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from dash import html
from sqlalchemy import insert, select

from diski9.app import power_tempo as pt
from diski9.db import make_engine
from diski9.db.schema import fixtures, standings_snapshots
from diski9.screener import ratings as rt
from diski9.screener.engine import computed_table

from . import football_tools_store as S
from .test_cp96_power_tempo_ui import find, text_of, vm_a  # noqa: F401 - fixture


@pytest.fixture(scope="module")
def eng(tmp_path_factory):
    path = tmp_path_factory.mktemp("lt") / "store.sqlite"
    S.build(path)
    e = make_engine(f"sqlite:///{path}")
    yield e
    e.dispose()


def standings(eng, cutoff, comp=S.EPL):
    with eng.connect() as conn:
        snap = rt.read_snapshot(conn, comp, 2026)
        return pt.league_standings(conn, snap, cutoff), snap


def test_official_snapshot_at_the_cutoff_is_used_in_official_order(eng):
    st, _ = standings(eng, S.NOW)
    assert st["available"] and st["source"] == "official"
    assert st["retrieved_at"] <= S.NOW
    assert [r["team_id"] for r in st["rows"]][:2] == [S.LIVERPOOL, S.ARSENAL]  # latest order
    for r in st["rows"]:
        assert r["p"] == 13 and r["gd"] == r["gf"] - r["ga"]
    assert [r["pos"] for r in st["rows"]] == list(range(1, len(st["rows"]) + 1))


def test_no_look_ahead_a_later_snapshot_is_never_used(eng):
    """Two days before "now": the 1-day-old snapshot is after the cutoff and never used;
    the month-old one predates later results, so the calculated table is shown."""
    st, _ = standings(eng, S.NOW - timedelta(days=2))
    assert st["available"] and st["source"] == "calculated"
    assert st["cutoff"] == S.NOW - timedelta(days=2)
    lead = text_of(pt._standings_section(vm_with(st, S.ARSENAL, S.LEEDS)))
    assert "Calculated table (not official): results before" in lead  # named in the heading
    assert "Official standings" not in lead and "points deductions" in lead
    early, _ = standings(eng, S.NOW - timedelta(days=400))  # before any result
    assert not early["available"] and "No league results" in early["reason"]


def test_stale_official_snapshot_falls_back_to_the_calculated_table(eng):
    with eng.connect() as conn:
        last = max(m.kickoff for m in rt.read_snapshot(conn, S.EPL, 2026).store.league_matches(
            S.EPL, 2026, S.NOW))  # fmt: skip
    cut = last + timedelta(minutes=1)
    with eng.begin() as conn:  # make every official snapshot older than the last match
        conn.execute(standings_snapshots.update().values(retrieved_at=last - timedelta(days=60)))
    try:
        st, snap = standings(eng, cut)
        assert st["source"] == "calculated" and "not the official table" in st["note"]
        table = computed_table(snap.store, S.EPL, 2026, cut)
        assert [r["team_id"] for r in st["rows"]] == sorted(
            table, key=lambda t: table[t]["position"]
        )
        for r in st["rows"]:
            assert r["p"] == r["w"] + r["d"] + r["l"]
            assert r["pts"] == 3 * r["w"] + r["d"]
            assert (r["gf"], r["ga"]) == (table[r["team_id"]]["gf"], table[r["team_id"]]["ga"])
        keys = [(-r["pts"], -r["gd"], -r["gf"]) for r in st["rows"]]
        assert keys == sorted(keys)  # points, then goal difference, then goals scored
        # no look-ahead: a cutoff before the last match drops it
        earlier, _ = standings(eng, last)
        assert sum(r["p"] for r in earlier["rows"]) == sum(r["p"] for r in st["rows"]) - 2
    finally:
        with eng.begin() as conn:
            conn.execute(standings_snapshots.delete())
        S_restore(eng)


def S_restore(eng):  # noqa: N802 - re-insert the store's two snapshots for later tests
    order = [S.LIVERPOOL, S.ARSENAL, S.CHELSEA, S.MAN_CITY, S.MAN_UTD, S.SPURS,
             S.SUNDERLAND, S.LEEDS]  # fmt: skip
    with eng.begin() as conn:
        for retrieved, shift in ((S.NOW - 30 * S.DAY, 1), (S.NOW - 1 * S.DAY, 0)):
            o = order[1:2] + order[:1] + order[2:] if shift else order
            for rank, team in enumerate(o, start=1):
                conn.execute(insert(standings_snapshots).values(
                    competition_id=S.EPL, season=2026, team_id=team, rank=rank,
                    points=40 - 3 * rank, played=13, won=12 - rank, drawn=1, lost=rank,
                    goals_for=30 - rank, goals_against=10 + rank,
                    goal_difference=20 - 2 * rank, form=None, description=None,
                    group_name=None, provider_updated_at=retrieved, retrieved_at=retrieved,
                    snapshot_hash=f"h{shift}"))  # fmt: skip


def test_group_tables_are_not_flattened(eng):
    with eng.begin() as conn:
        conn.execute(standings_snapshots.update().where(
            standings_snapshots.c.team_id == S.LEEDS).values(group_name="Group B"))  # fmt: skip
    try:
        st, _ = standings(eng, S.NOW)
        assert not st["available"] and "split into groups" in st["reason"]
        assert "split into groups" in text_of(pt._standings_section({"standings": st}))
    finally:
        with eng.begin() as conn:
            conn.execute(standings_snapshots.update().values(group_name=None))


def test_no_results_is_said_plainly(eng):
    with eng.connect() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == S.FIX_PSL)).first()
        snap = rt.read_snapshot(conn, row.competition_id, row.season)
        st = pt.league_standings(conn, snap, S.NOW - timedelta(days=4000))
    assert not st["available"] and st["reason"]


def vm_with(st, home, away):
    return {"standings": st, "home": {"team_id": home}, "away": {"team_id": away}}


def test_section_highlights_sorts_and_is_collapsed(eng):
    st, _ = standings(eng, S.NOW)
    sec = pt._standings_section(vm_with(st, S.ARSENAL, S.LEEDS))
    assert isinstance(sec, html.Details) and not getattr(sec, "open", False)
    assert text_of(sec.children[0]) == "Current league table"
    heads = [text_of(th) for th in find(sec, lambda n: isinstance(n, html.Th))][:10]
    assert heads == ["Pos", "Team", "P", "W", "D", "L", "GF", "GA", "GD", "Pts"]
    tables = find(sec, lambda n: isinstance(n, html.Table))
    assert len(tables) == len(pt.STANDINGS_SORTS)  # one pre-rendered order per sort
    home_rows = find(tables[0], lambda n: isinstance(n, html.Tr)
                     and "pt-row-home" in (getattr(n, "className", "") or ""))  # fmt: skip
    away_rows = find(tables[0], lambda n: isinstance(n, html.Tr)
                     and "pt-row-away" in (getattr(n, "className", "") or ""))  # fmt: skip
    assert len(home_rows) == 1 and "Arsenal" in text_of(home_rows[0])
    assert len(away_rows) == 1 and "Leeds" in text_of(away_rows[0])

    def first_team(t):
        return text_of(find(t, lambda n: isinstance(n, html.Td)
                            and getattr(n, "className", "") == "lt-team")[0])  # fmt: skip

    orders = {k: first_team(t) for (k, _), t in zip(pt.STANDINGS_SORTS, tables, strict=True)}
    assert orders["table"] == "Liverpool"
    assert orders["ga"] == "Liverpool"  # fewest conceded
    assert orders["team"] == "Arsenal"  # alphabetical
    txt = text_of(sec)
    assert "Official standings as retrieved" in txt and "results before" in txt
    assert "Calculated table" not in txt
    cells = find(tables[0], lambda n: isinstance(n, html.Td)
                 and getattr(n, "className", "") == "lt-team")  # fmt: skip
    assert cells and all(c.title == text_of(c) for c in cells)  # full name if truncated
    assert "does not change the estimated goals" in txt
    assert pt.STANDINGS_TOGGLE_JS.count("lt-by-") == 1


def test_identify_card_order_and_regression(eng):
    import json

    from .test_cp96_power_tempo_ui import vm_a as _vm  # noqa: F401 - fixture reference

    with eng.connect() as conn:
        from diski9.db.schema import screener_results

        payload = conn.execute(select(screener_results.c.payload).where(
            screener_results.c.fixture_id == S.FIX_A,
            screener_results.c.basis == "overall")).scalar()  # fmt: skip
    payload = json.loads(payload) if isinstance(payload, str) else payload
    vm = pt.view_model(eng, S.FIX_A, payload, S.NOW)
    assert vm["standings"]["available"]
    assert vm["standings"]["cutoff"].isoformat() == payload["cutoff"]  # the analysis cutoff
    card = pt.card(vm)
    summaries = [text_of(d.children[0]) for d in find(card, lambda n: isinstance(
        n, html.Details) and "pt-more" in (getattr(n, "className", "") or ""))]  # fmt: skip
    assert summaries[0] == "Current league table"
    assert summaries[-1] == "League Statistics"  # CP9.6-A


# ---------------------------------------------------------------- browser (3 widths)
LT_BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 } });
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const r = {};
    await p.goto(CARD);
    await p.waitForSelector('#pt-card .js-plotly-plot');
    r.order = await p.locator('details.pt-more > summary').allInnerTexts();
    const lt = p.locator('details.lt-more');
    r.closed = !(await lt.evaluate(d => d.open));
    await lt.locator('summary').focus(); await p.keyboard.press('Enter');  // keyboard opens it
    r.opened = await lt.evaluate(d => d.open);
    r.heads = await p.locator('#lt-table .lt-sort-table thead th').allInnerTexts();
    r.rows = await p.locator('#lt-table .lt-sort-table tbody tr').count();
    const colour = (sel) => p.locator(sel).first().evaluate(e => getComputedStyle(e).color);
    r.homeColour = await colour('#lt-table .lt-sort-table .pt-row-home td.lt-team');
    r.awayColour = await colour('#lt-table .lt-sort-table .pt-row-away td.lt-team');
    r.vars = await p.evaluate(() => { const d = document.createElement('span'); document.body.appendChild(d);
      d.style.color = 'var(--out-home)'; const h = getComputedStyle(d).color;
      d.style.color = 'var(--out-away)'; const a = getComputedStyle(d).color; d.remove(); return [h, a]; });
    r.firstTable = await p.locator('#lt-table .lt-sort-table tbody tr td.lt-team').first().innerText();
    await p.locator('#lt-table-sort label', { hasText: 'Team' }).click();
    await p.waitForFunction(() => document.getElementById('lt-table').className.includes('lt-by-team'));
    r.visibleTables = await p.locator('#lt-table table').evaluateAll(ts => ts.filter(t => t.offsetParent !== null).length);
    r.firstByTeam = await p.locator('#lt-table .lt-sort-team tbody tr td.lt-team').first().innerText();
    await p.locator('#lt-table-sort label', { hasText: 'Table order' }).click();
    await p.waitForFunction(() => document.getElementById('lt-table').className.includes('lt-by-table'));
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    r.wrapFits = await p.evaluate(() => { const e = document.getElementById('lt-table');
      return e.getBoundingClientRect().right <= window.innerWidth + 1; });
    r.tableFits = await p.evaluate(() => { const e = document.getElementById('lt-table');
      return e.scrollWidth <= e.clientWidth + 1; });
    if (SHOTS) await (await p.$('details.lt-more')).screenshot({ path: `${SHOTS}/cp96f_league_table_${w}.png` });
    out.widths[w] = r;
    await ctx.close();
  }
  await b.close();
  console.log(JSON.stringify(out));
})();
"""


class _NoOfficial:
    """A connection with no official snapshot (the calculated path)."""

    def execute(self, *a, **k):
        class R:
            def scalar(self):
                return None

        return R()


def test_league_table_in_the_browser_at_three_widths(vm_a):  # noqa: F811
    import json
    import os
    import shutil
    import subprocess
    import threading

    from werkzeug.serving import make_server

    from diski9.screener import example_league as ex

    from .test_app import _free_port
    from .test_cp96_power_tempo_browser import _card_server

    if shutil.which("node") is None or subprocess.run(
            ["node", "-e", "require('playwright')"], capture_output=True).returncode:  # fmt: skip
        pytest.skip("node with playwright not available")
    st = pt.league_standings(_NoOfficial(), ex.snapshot(), ex.CUTOFF)
    assert st["available"] and st["source"] == "calculated"
    vm = {**vm_a, "standings": st}
    port = _free_port()
    srv = make_server("127.0.0.1", port, _card_server(vm), threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    head = (f"const CARD = 'http://127.0.0.1:{port}/'; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + LT_BROWSER], capture_output=True,
                             text=True, timeout=300)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        srv.shutdown()
    assert out["errors"] == []
    names = sorted(r["team"] for r in st["rows"])
    for w, r in out["widths"].items():
        assert r["order"] == ["Current league table", "League table by Power and Tempo",
                              "League Statistics"], (w, r)  # CP9.6-A  # fmt: skip
        assert r["closed"] and r["opened"], (w, r)
        assert r["heads"] == ["Pos", "Team", "P", "W", "D", "L", "GF", "GA", "GD", "Pts"], w
        assert r["rows"] == len(st["rows"]), (w, r)
        assert [r["homeColour"], r["awayColour"]] == r["vars"], (w, r)
        assert r["firstTable"] == st["rows"][0]["team"], (w, r)
        assert r["visibleTables"] == 1 and r["firstByTeam"] == names[0], (w, r)
        assert r["overflow"] <= 0 and r["wrapFits"] and r["tableFits"], (w, r)
