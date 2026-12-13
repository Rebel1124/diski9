"""Phase 8 CP2B.2: European research coverage (Champions League and Europa League).

* a separate European registry, outside the domestic ``COMPETITIONS``; both
  competitions are off until the owner accepts them (P8-EURO-VIS);
* main stage only, by the provider's exact stage names (unknown names refused);
* the research cache and the research list / Match Lab gate (``research_visible``):
  ingested or cached data alone never makes a competition visible, and each
  competition is controlled on its own;
* research rows labelled UCL / UEL and counted in the weekly research total;
* the existing Match Lab States B and C (no independent model, no edge or EV, Your
  View only from a reliable market-implied starting point);
* never in any Weekly Challenge pool, however attractive the odds;
* a European final is designated a neutral venue (a venue designation only).

Synthetic and recorded data only; no provider request is ever made.
"""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest
from sqlalchemy import select

from diski9 import leagues
from diski9.app import lab, lab_context
from diski9.app.challenge import pages
from diski9.app.data import LEAGUE_SHORT, ScreenerData
from diski9.app.methodology import methodology_section
from diski9.challenge.config import DEFAULT_CONFIG as CFG
from diski9.challenge.roundsheet import build_live_snapshot
from diski9.db.schema import fixtures, neutral_venue_overrides
from diski9.ingestion.fixtures import refresh_venue_classification, store_fixtures
from diski9.odds.collect import OddsPage, reconcile_pages
from diski9.screener import cache
from diski9.screener import goal_model as gm
from diski9.screener import market_fit as mf

from .factories import T0, fixture_item, odds_item, seed_competition
from .test_app import APP_NOW, EPL_FIX, populated  # noqa: F401  (fixture)
from .test_phase8_cp2b1 import _book, _ids, _text

DAY = timedelta(days=1)
# European fixtures of the research week of APP_NOW (Monday 23 Nov 2026 SAST)
UCL_B, UCL_C, UCL_STALE, UCL_FEW, UCL_NOGOALS = 7101, 7102, 7103, 7104, 7105
UCL_QUAL, UCL_UNKNOWN, UEL_B = 7106, 7107, 7201
UCL_FINAL, UCL_SEMI = 7108, 7109
# Every stage name in the recorded 2025/26 provider data (both competitions) plus
# 2026/27's, from data/research_crossleague.sqlite (CP0 research store).
RECORDED_MAIN = [*(f"League Stage - {n}" for n in range(1, 9)), "Round of 32", "Round of 16",
                 "Quarter-finals", "Semi-finals", "Final"]  # fmt: skip
RECORDED_EXCLUDED = ["1st Qualifying Round", "2nd Qualifying Round", "3rd Qualifying Round",
                     "Play-offs"]  # fmt: skip


@pytest.fixture(autouse=True)
def _fresh_fits():
    mf.clear()
    yield
    mf.clear()


def enable(monkeypatch, *ids):
    """The owner's acceptance switch, for a test only (both are off in the code)."""
    for cid in ids:
        cfg = leagues.EUROPEAN_COMPETITIONS[cid]
        monkeypatch.setitem(leagues.EUROPEAN_COMPETITIONS, cid,
                            dataclasses.replace(cfg, research_enabled=True))  # fmt: skip


def disable(monkeypatch, *ids):
    """Switch a competition off for a test only (CP4C: both are on in the code), so the
    acceptance gate itself stays tested: cached or priced data alone never shows it."""
    for cid in ids:
        cfg = leagues.EUROPEAN_COMPETITIONS[cid]
        monkeypatch.setitem(leagues.EUROPEAN_COMPETITIONS, cid,
                            dataclasses.replace(cfg, research_enabled=False))  # fmt: skip


def _iso(dt):
    return dt.isoformat()


@pytest.fixture
def euro(populated):  # noqa: F811
    """The recorded app store plus European fixtures (teams 1/2 and 10/11 already have
    domestic history; European matches never feed any statistical window)."""
    fresh, old = T0 - timedelta(hours=1), T0 - timedelta(hours=40)
    good = {b: _book(1.55, 1.15, m) for b, m in ((8, 1.05), (11, 1.06), (4, 1.04))}
    with populated.begin() as conn:
        seed_competition(conn, 2, years=(2026,), name="UEFA Champions League")
        seed_competition(conn, 3, years=(2026,), name="UEFA Europa League")
        k = T0 + 2 * DAY  # Tuesday of the research week
        items = [
            fixture_item(UCL_B, 1, 10, league=2, kickoff=k, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UCL_C, 2, 11, league=2, kickoff=k, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UCL_STALE, 5, 120, league=2, kickoff=k, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UCL_FEW, 100, 101, league=2, kickoff=k, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UCL_NOGOALS, 102, 103, league=2, kickoff=k, status="NS",
                         round_name="League Stage - 6"),
            fixture_item(UCL_QUAL, 104, 105, league=2, kickoff=k, status="NS",
                         round_name="3rd Qualifying Round"),
            fixture_item(UCL_UNKNOWN, 106, 107, league=2, kickoff=k, status="NS",
                         round_name="Knockout Round Play-offs"),
            fixture_item(UEL_B, 10, 2, league=3, kickoff=k + DAY, status="NS",
                         round_name="League Stage - 6"),
        ]  # fmt: skip
        store_fixtures(conn, items, lambda: T0)
        # one page per competition (a later page would replace an earlier one's quotes)
        ucl = [odds_item(f, good, league=2, kickoff=k) for f in (UCL_B, UCL_QUAL, UCL_UNKNOWN)]
        ucl += [odds_item(UCL_FEW, {8: good[8], 11: good[11]}, league=2, kickoff=k),
                odds_item(UCL_NOGOALS, {b: {"1": v["1"]} for b, v in good.items()},
                          league=2, kickoff=k)]  # fmt: skip
        # UCL_STALE: a valid consensus 40 hours ago only (the later pages are not the
        # final page, so its earlier quotes are kept): "stale" under the 24-hour rule
        stale = [odds_item(UCL_STALE, good, league=2, kickoff=k, update=_iso(old))]
        reconcile_pages(conn, 2, 2026, [OddsPage(old, stale, 1, 2)], clock=lambda: old)
        for lg, its in ((2, ucl), (3, [odds_item(UEL_B, good, league=3, kickoff=k + DAY)])):
            reconcile_pages(conn, lg, 2026, [OddsPage(fresh, its, 1, 2)], clock=lambda: fresh)
        ids = [UCL_B, UCL_C, UCL_STALE, UCL_FEW, UCL_NOGOALS, UCL_QUAL, UCL_UNKNOWN, UEL_B]
        cache.refresh(conn, ids, T0, T0)  # cached payloads for every one, on purpose
    return populated


def _data(engine):
    return ScreenerData(engine, ttl_seconds=0, clock=lambda: APP_NOW)


def _visible(engine):
    return set(_data(engine).snapshot(force=True).results["overall"])


EURO_IDS = {UCL_B, UCL_C, UCL_STALE, UCL_FEW, UCL_NOGOALS, UCL_QUAL, UCL_UNKNOWN, UEL_B}
UCL_MAIN = {UCL_B, UCL_C, UCL_STALE, UCL_FEW, UCL_NOGOALS}


# ------------------------------------------------------------------ registry
def test_european_registry_is_separate_and_off_until_accepted():
    from diski9.backend.jobs import refresh

    assert set(leagues.EUROPEAN_COMPETITIONS) == {2, 3}
    assert not set(leagues.EUROPEAN_COMPETITIONS) & set(leagues.COMPETITIONS)
    domestic = [39, 40, 61, 78, 135, 140, 288, 289]
    assert sorted(leagues.odds_competitions()) == domestic  # Weekly Challenge pools
    assert sorted(leagues.screener_competitions()) == domestic
    assert sorted(refresh.leagues()) == domestic  # the weekend refresh sweeps
    assert frozenset(leagues.EUROPEAN_COMPETITIONS) == gm.UEFA_COMPETITIONS  # never modelled
    assert [c.short for c in leagues.EUROPEAN_COMPETITIONS.values()] == ["UCL", "UEL"]
    assert (LEAGUE_SHORT[2], LEAGUE_SHORT[3]) == ("UCL", "UEL")
    # CP4C (owner-approved amendment, P8-CP4C-ENABLE): both accepted for research after
    # the CP4B validation; research only - the domestic registries above are unchanged
    assert leagues.european_research_competitions() == [2, 3]
    assert all(c.research_enabled for c in leagues.EUROPEAN_COMPETITIONS.values())


def test_main_stage_allowlist_is_exact():
    for name in RECORDED_MAIN:
        assert leagues.european_main_stage(name), name
    for name in [*RECORDED_EXCLUDED, None, "", "league stage - 1", "League Stage - 9",
                 "League Stage - 0", "Knockout Round Play-offs", "Round of 32 ",
                 "Regular Season - 1", "Final - 1"]:  # fmt: skip
        assert not leagues.european_main_stage(name), name
    assert frozenset(RECORDED_MAIN) == leagues.EUROPEAN_MAIN_STAGES


def test_research_visible_rules(monkeypatch):
    assert leagues.research_visible(2, "League Stage - 6")  # accepted (CP4C)
    assert not leagues.research_visible(2, "3rd Qualifying Round")  # stages still exact
    disable(monkeypatch, 2, 3)  # the switch itself still gates each competition
    assert leagues.research_visible(39, "Regular Season - 3")
    assert leagues.research_visible(288, None)  # domestic: the stage is not checked here
    assert not leagues.research_visible(2, "League Stage - 6")  # not yet accepted
    enable(monkeypatch, 2)
    assert leagues.research_visible(2, "League Stage - 6")
    assert not leagues.research_visible(2, "3rd Qualifying Round")
    assert not leagues.research_visible(2, "Unknown Stage")
    assert not leagues.research_visible(3, "League Stage - 6")  # each on its own
    assert not leagues.research_visible(848, "League Stage - 1")  # Conference League
    assert not leagues.research_visible(4242, "Regular Season - 1")  # unknown competition


# ------------------------------------------------------------------ cache and gate
def test_cache_scope_follows_acceptance_and_stage(euro, monkeypatch):
    def scope():
        with euro.connect() as conn:
            return set(cache.research_fixture_ids(conn, T0, T0 + 30 * DAY))

    disable(monkeypatch, 2, 3)  # the gate with both switches off
    domestic = scope()
    assert not domestic & EURO_IDS and EPL_FIX in domestic
    enable(monkeypatch, 2)
    assert scope() == domestic | UCL_MAIN  # no qualifying or unknown stage, no UEL
    enable(monkeypatch, 3)
    assert scope() == domestic | UCL_MAIN | {UEL_B}


def test_cached_data_alone_never_makes_a_competition_visible(euro, monkeypatch):
    disable(monkeypatch, 2, 3)  # the gate with both switches off
    shown = _visible(euro)
    assert not shown & EURO_IDS and EPL_FIX in shown  # cached and priced, yet hidden
    enable(monkeypatch, 2)  # the Champions League accepted, the Europa League not
    shown = _visible(euro)
    assert shown & EURO_IDS == UCL_MAIN
    enable(monkeypatch, 3)
    assert _visible(euro) & EURO_IDS == UCL_MAIN | {UEL_B}
    d = _data(euro)
    assert d.detail(UCL_QUAL)[0] is None and d.detail(UCL_UNKNOWN)[0] is None


def test_research_rows_labels_and_weekly_count(euro, monkeypatch):
    from types import SimpleNamespace

    snap = SimpleNamespace(fixtures=(), is_demo=False)
    disable(monkeypatch, 2, 3)  # the count without the European competitions (CP4C: on)
    before = pages.week_fixture_count(_data(euro), APP_NOW, snap)
    enable(monkeypatch, 2, 3)
    d = _data(euro)
    rows = {r["id"]: r for r in pages.research_only(d, snap, APP_NOW)}
    assert {rows[f]["league"] for f in UCL_MAIN} == {"UCL"} and rows[UEL_B]["league"] == "UEL"
    domestic = [r for f, r in rows.items() if f not in EURO_IDS]
    assert domestic and all(r["league"] not in ("UCL", "UEL") for r in domestic)
    row = rows[UCL_B]["row"]
    assert row["league"] == "UCL" and not row["available"] and row["p_home"] == "—"
    assert row["estimated_goals"] == "—"  # no independent model in the research table
    after = pages.week_fixture_count(d, APP_NOW, snap)
    assert after == before + len(UCL_MAIN) + 1


# ------------------------------------------------------------------ Match Lab
def _detail(data, fid):
    lc = lab_context.resolve(None, data, fid, "all")
    r, ov, official = data.detail(fid)
    return lc, lab.render_detail(lc.r, ov, official, "1X2", data, None, None)


def test_state_b_from_fresh_european_prices(euro, monkeypatch):
    enable(monkeypatch, 2, 3)
    d = _data(euro)
    for fid in (UCL_B, UEL_B):
        r = d.detail(fid)[0]
        assert not r["goal_model"]["available"]
        assert r["goal_model"]["reason"] == "european_competition"
        lc, page = _detail(d, fid)
        sp = lab.starting_point(lc.r)
        assert sp["source"] == "market" and sp["context"] == "live"
        assert sp["quality"] in ("good", "approximate")
        assert sp["estimated_goals"]["home"] == pytest.approx(1.55, abs=0.15)
        text = _text(page)
        for s in ("Market-implied Model", "Bookmaker consensus (actual)", lab.NO_EDGE_NOTE,
                  lab.FIT_CAVEAT):  # fmt: skip
            assert s in text, (fid, s)
        # unadjusted: no Your View value; never a model edge or EV (P9-D4-R1; the adjusted
        # European value check is covered in test_cp97_stage2b)
        assert "Your value check" not in text and lab.STATE_B_UNADJUSTED_NOTE in text
        assert "lab-reset" in _ids(page)  # Your View from the reliable starting point
        assert "_ctx" not in lc.r and lc.kind == "live"  # latest data only, never frozen


@pytest.mark.parametrize(
    ("fid", "reason"),
    [(UCL_C, "no_odds"), (UCL_FEW, "insufficient_groups"),
     (UCL_NOGOALS, "missing_goals_market")],
)  # fmt: skip
# Phase 8 CP4R (owner-approved, P8-CP4R): (UCL_STALE, "stale") moved out of State C. Its
# prices were reliable 40 hours ago, so it keeps a *historical* State B; time alone no
# longer removes a reliable market-implied starting point
# (test_stale_prices_keep_a_historical_state_b below).
def test_state_c_with_the_production_reasons(euro, monkeypatch, fid, reason):
    enable(monkeypatch, 2)
    lc, page = _detail(_data(euro), fid)
    assert lab.starting_point(lc.r) is None
    text = _text(page)
    assert mf.REASONS[reason] in text, text
    assert "Adjustments need a model baseline." in text and "lab-reset" not in _ids(page)
    assert "Starting point:" not in text and gm.UEFA_MESSAGE in text


def test_stale_prices_keep_a_historical_state_b(euro, monkeypatch):
    """CP4R: the reliable fit of the 40-hour-old snapshot remains the starting point,
    labelled historical, with Your View; the latest-prices card stays stale."""
    enable(monkeypatch, 2)
    lc, page = _detail(_data(euro), UCL_STALE)
    sp = lab.starting_point(lc.r)
    assert sp["source"] == "market" and sp["context"] == "live"
    assert sp["freshness"] == "historical" and sp["quality"] in ("good", "approximate")
    text = _text(page)
    for s in ("Market-implied Model", "Historical", "Current prices may differ.",
              "Prices behind this estimate", lab.FIT_CAVEAT, lab.NO_EDGE_NOTE):  # fmt: skip
        assert s in text, s
    # unadjusted: no Your View value (P9-D4-R1); never a model edge or EV
    assert "Your value check" not in text and lab.STATE_B_UNADJUSTED_NOTE in text
    assert "lab-reset" in _ids(page)  # Your View from the historical starting point
    assert lab.model_context(lc.r).startswith(f"mi{mf.FIT_VERSION}:")


def test_your_view_on_a_european_fixture_is_the_existing_research_view(euro, monkeypatch):
    enable(monkeypatch, 2)
    lc, _ = _detail(_data(euro), UCL_B)
    assert lc.key == str(UCL_B)  # the live research key, nothing competition-specific
    stamp = lab.model_context(lc.r)
    assert stamp.startswith(f"mi{mf.FIT_VERSION}:") and f"|{UCL_B}|" in stamp
    state = lab.normalise_state({"manual": {"home": 0.2, "away": -0.1}})
    store = lab.store_adjustment({}, UCL_B, lc.r, state)
    assert lab.stored_adjustment(store, UCL_B, lc.r) == state
    b = lab.breakdown(lab.baseline_rounded(lc.r), state)
    base = lab.baseline_rounded(lc.r)
    assert b["home"]["final"] == pytest.approx(base["home"] + 0.2)


# ------------------------------------------------------------------ Weekly Challenge
def test_european_fixtures_never_enter_a_challenge_pool(euro, monkeypatch):
    """However attractive or otherwise eligible their prices, even with both European
    competitions accepted for research and even when a caller names them."""
    enable(monkeypatch, 2, 3)
    window = (T0, T0, T0 + 30 * DAY, "W", {})
    for comps in (None, [2, 3], [2, 3, 39]):
        for unpriced in (False, True):
            snap = build_live_snapshot(euro, *window, competitions=comps,
                                       include_unpriced=unpriced)  # fmt: skip
            assert not {f.fixture_id for f in snap.fixtures} & EURO_IDS, (comps, unpriced)
            assert not {o.fixture_id for o in snap.outcomes} & EURO_IDS
            assert not {f.league_id for f in snap.fixtures} & {2, 3}
    # the domestic priced fixture is still there: the exclusion is not an empty pool
    assert EPL_FIX in {f.fixture_id for f in build_live_snapshot(euro, *window).fixtures}


# ------------------------------------------------------------------ venue
def test_european_final_is_a_neutral_venue_only(populated):  # noqa: F811
    with populated.begin() as conn:
        seed_competition(conn, 2, years=(2026,), name="UEFA Champions League")
        store_fixtures(conn, [
            fixture_item(UCL_FINAL, 1, 10, league=2, kickoff=T0 + 9 * DAY, status="NS",
                         round_name="Final", venue_id=999),
            fixture_item(UCL_SEMI, 2, 11, league=2, kickoff=T0 + 8 * DAY, status="NS",
                         round_name="Semi-finals", venue_id=999),
        ], lambda: T0)  # fmt: skip
        refresh_venue_classification(conn, 2, 2026)

        def cls(fid):
            return conn.execute(select(fixtures.c.venue_classification,
                                       fixtures.c.venue_classification_reason)
                                .where(fixtures.c.id == fid)).one()  # fmt: skip

        assert tuple(cls(UCL_FINAL)) == ("neutral", "european_final")
        assert cls(UCL_SEMI)[0] != "neutral"  # only the final
        # an explicit fixture override still wins
        conn.execute(
            neutral_venue_overrides.insert().values(
                fixture_id=UCL_FINAL, classification="home_ground", note="t", updated_at=T0
            )
        )
        refresh_venue_classification(conn, 2, 2026)
        assert tuple(cls(UCL_FINAL)) == ("home_ground", "explicit_override")
    assert not leagues.european_final(288, "Final")  # domestic finals are unchanged
    assert leagues.european_final(3, "Final") and not leagues.european_final(2, "Semi-finals")


# ------------------------------------------------------------------ wording
def test_wording_corrections():
    assert gm.UEFA_MESSAGE == (
        "Diski 9 model probabilities are not available for European competitions."
    )
    t = _text(methodology_section())
    assert "not validated for UEFA" in t and "market-implied estimated goals" in t
    assert "so no probabilities are shown" not in t


# ------------------------------------------------------------------ 7 Dec tooling
def _expected(engine, ids, moved=()):
    """Expected identities -> recorded kick-off (``moved`` ones recorded an hour later)."""
    with engine.connect() as conn:
        k = dict(conn.execute(select(fixtures.c.id, fixtures.c.kickoff_utc)
                              .where(fixtures.c.id.in_(ids))).all())  # fmt: skip
    return {f: (k[f] + timedelta(hours=1) if f in moved else k.get(f, T0)) for f in ids}


MD6 = [UCL_B, UCL_C, UCL_STALE, UCL_FEW, UCL_NOGOALS]  # stored "League Stage - 6"


def test_validation_report_on_synthetic_matchday(euro):
    """All five stored matchday fixtures expected: production definitions throughout.
    Reliable fresh Match Result (>= 3 groups) and the display-level count (>= 1 group,
    information only) differ by the two-group fixture."""
    from diski9.research import european_validation as ev

    rep = ev.evaluate(euro, 2, APP_NOW, _expected(euro, MD6), config=CFG)
    assert (rep.expected, rep.found, rep.missing, rep.unexpected) == (5, 5, [], [])
    assert rep.changed_kickoff == []
    assert rep.fresh_match_result == 2  # UCL_B, UCL_NOGOALS (three groups each)
    assert rep.display_match_result == 3  # also UCL_FEW (two groups): display only
    assert rep.state_b == 1 and rep.state_b_good + rep.state_b_approximate == 1
    assert rep.rejections == {"no_odds": 1, "stale": 1, "insufficient_groups": 1,
                              "missing_goals_market": 1}  # fmt: skip
    assert rep.in_challenge == []
    checks = rep.checks()
    assert checks["coverage"] and not checks["fresh_match_result"] and not checks["state_b"]
    md = ev.report_markdown([rep], {"counted": 6})
    for s in ("5/5 (100%)", "2/5 (40%)", "3/5 (60%)", "1/5 (20%)", "information only",
              "never counted", "counted 6"):  # fmt: skip
        assert s in md, s


def test_an_unexpected_fixture_never_compensates_or_inflates(euro):
    """Expected: four stored fixtures plus one the provider never returned. The stored
    but unexpected UCL_NOGOALS (fresh, three groups) used to make the count 5 of 5; now
    coverage is 4 of 5 with the gap and the stranger listed, and the stranger adds to
    no percentage."""
    from diski9.research import european_validation as ev

    ghost = 999_999
    expected = _expected(euro, [UCL_B, UCL_C, UCL_STALE, UCL_FEW, ghost])
    rep = ev.evaluate(euro, 2, APP_NOW, expected, config=CFG)
    assert (rep.expected, rep.found) == (5, 4)
    assert rep.missing == [ghost] and rep.unexpected == [UCL_NOGOALS]
    assert not rep.checks()["coverage"] and not rep.meets_thresholds
    assert rep.fresh_match_result == 1  # UCL_B only: UCL_NOGOALS is not counted
    assert rep.display_match_result == 2  # UCL_B, UCL_FEW
    assert rep.state_b == 1 and sum(rep.rejections.values()) == 3  # four expected found
    md = ev.report_markdown([rep])
    assert "4/5 (80%)" in md and str(ghost) in md and str(UCL_NOGOALS) in md


def test_a_changed_kickoff_keeps_a_valid_identity(euro):
    from diski9.research import european_validation as ev

    rep = ev.evaluate(euro, 2, APP_NOW, _expected(euro, MD6, moved=[UCL_B]), config=CFG)
    assert rep.found == 5 and rep.missing == [] and rep.changed_kickoff == [UCL_B]
    assert rep.checks()["coverage"]


def test_excluded_stage_check_never_passes_with_the_competition_off(euro, monkeypatch):
    """Off (switched off here; CP4C enabled both in the code): the check is not run and
    the thresholds are not met. Enabled inside this process only: both stored excluded-stage fixtures (third
    qualifying round, an unknown name) are examined and none is visible; a gate that
    let them through is caught."""
    from diski9.research import european_validation as ev

    exp = _expected(euro, MD6)
    disable(monkeypatch, 2, 3)
    off = ev.evaluate(euro, 2, APP_NOW, exp, config=CFG)
    assert not off.stage_check_run and not off.checks()["no_excluded_stage_visible"]
    assert "not run (competition not enabled)" in ev.report_markdown([off])
    enable(monkeypatch, 2)
    on = ev.evaluate(euro, 2, APP_NOW, exp, config=CFG)
    assert on.stage_check_run and on.excluded_stage_fixtures == 2 and on.wrongly_visible == []
    assert on.checks()["no_excluded_stage_visible"]
    assert "0 of 2 examined" in ev.report_markdown([on])
    monkeypatch.setattr(leagues, "research_visible", lambda cid, stage: True)  # broken gate
    bad = ev.evaluate(euro, 2, APP_NOW, exp, config=CFG)
    assert sorted(bad.wrongly_visible) == [UCL_QUAL, UCL_UNKNOWN]
    assert not bad.checks()["no_excluded_stage_visible"]


def test_expected_identities_come_from_the_recorded_store(tmp_path):
    """Exactly 18 distinct recorded matchday identities, or the validation refuses."""
    from diski9.db import make_engine, upgrade
    from diski9.research import european_validation as ev

    url = f"sqlite:///{tmp_path / 'recorded.sqlite'}"
    upgrade(url)
    src = make_engine(url)
    k = T0 + 20 * DAY
    with src.begin() as conn:
        seed_competition(conn, 2, years=(2026,), name="UEFA Champions League")
        store_fixtures(conn, [fixture_item(50_000 + i, 600 + 2 * i, 601 + 2 * i, league=2,
                                           kickoff=k, status="NS", round_name=MATCHDAY6)
                              for i in range(17)]
                       + [fixture_item(50_100, 700, 701, league=2, kickoff=k, status="NS",
                                       round_name="League Stage - 7")], lambda: T0)  # fmt: skip
    with pytest.raises(ev.ReferenceMismatch, match="17 distinct"):
        ev.expected_fixtures(src, 2)  # another matchday's fixture is never counted
    with src.begin() as conn:
        store_fixtures(conn, [fixture_item(50_017, 640, 641, league=2, kickoff=k, status="NS",
                                           round_name=MATCHDAY6)], lambda: T0)  # fmt: skip
    got = ev.expected_fixtures(src, 2)
    assert len(got) == 18 and set(got) == {50_000 + i for i in range(18)}
    assert all(v == k for v in got.values())
    src.dispose()


MATCHDAY6 = "League Stage - 6"


def test_reference_rows_come_from_the_recorded_store_and_are_checked(tmp_path, engine):
    from sqlalchemy import create_engine

    from diski9.db import upgrade
    from diski9.db.schema import competitions, seasons
    from diski9.research import european_validation as ev

    src_url = f"sqlite:///{tmp_path / 'recorded.sqlite'}"
    upgrade(src_url)
    src = create_engine(src_url)
    with src.begin() as conn:
        seed_competition(conn, 2, years=(2025, 2026), name="UEFA Champions League")
        seed_competition(conn, 3, years=(2026,), name="UEFA Europa League")
    got = ev.seed_reference(src, engine)
    assert got == {"ids": [2, 3], "season": 2026, "competitions": 2, "seasons": 2}
    with engine.connect() as conn:
        names = dict(conn.execute(select(competitions.c.id, competitions.c.name)).all())
        years = conn.execute(select(seasons.c.competition_id, seasons.c.year)).all()
    assert names == {2: "UEFA Champions League", 3: "UEFA Europa League"}
    assert sorted(years) == [(2, 2026), (3, 2026)]  # only the validation season
    assert ev.seed_reference(src, engine)["competitions"] == 0  # idempotent
    with src.begin() as conn:  # a wrong recorded name is refused, nothing copied
        conn.execute(competitions.update().where(competitions.c.id == 3)
                     .values(name="UEFA Conference League"))  # fmt: skip
    with pytest.raises(ev.ReferenceMismatch, match="competition 3"):
        ev.seed_reference(src, engine)
    src.dispose()


# ------------------------------------------- signed-in State C (pre-existing defect 1)
class _Untouchable:
    """A backend whose any use fails the test: nothing may be read or written."""

    def __getattr__(self, name):
        raise AssertionError(f"the Your View store was used ({name})")


@pytest.mark.parametrize("which", ["domestic", "european"])
def test_signed_in_state_c_opens_without_touching_saved_views(euro, monkeypatch, which):
    """Record §15.62 (owner-approved correction): a signed-in participant opening a
    research match with no Goal Model estimate and no reliable market-implied fit
    (State C) failed with ``KeyError: 'estimated_goals'`` (domestic and European; since
    CP2B.1). There is no baseline, so there is no saved-view context: nothing is
    loaded, saved, overwritten or deleted, and Your View stays unavailable."""
    from types import SimpleNamespace

    from diski9.app.challenge import lab_persist, persist

    from .test_app import EXTRA

    enable(monkeypatch, 2)
    fid = EXTRA[1] if which == "domestic" else UCL_C  # no model, no prices
    d = _data(euro)
    lc, page = _detail(d, fid)
    assert lc.kind == "live" and lab.starting_point(lc.r) is None
    assert lab_context.service_context(lc) is None  # raised KeyError before the fix
    service = SimpleNamespace(backend=_Untouchable())
    monkeypatch.setattr(persist, "participant", lambda s: SimpleNamespace(user_id="u-1"))
    monkeypatch.setattr(lab_persist, "_owner", lambda: "owner-1")
    store = {"_owner": "owner-1", str(fid): {"manual": {"home": 0.4}}, "_ver": {str(fid): 3}}
    before = dict(store)
    assert lab_persist.load(service, store, lc) is None
    assert lab_persist.save(service, store, lc, lab.new_state()) == (store, None)
    assert store == before  # the tab's copy of a saved view is left exactly as it was
    text = _text(page)
    assert "Market-implied estimate unavailable" in text and "lab-reset" not in _ids(page)


def test_states_a_and_b_keep_their_saved_view_contexts(euro, monkeypatch):
    """The correction applies to State C only: State A (Goal Model) and State B
    (market-implied) contexts and stamps are exactly as before."""
    from diski9.backend.services import your_view as yv

    enable(monkeypatch, 2)
    d = _data(euro)
    a = lab_context.service_context(_detail(d, EPL_FIX)[0])
    b = lab_context.service_context(_detail(d, UCL_B)[0])
    assert isinstance(a, yv.LiveContext) and isinstance(b, yv.LiveContext)
    assert a.model_context.startswith(f"{gm.GOAL_MODEL_VERSION}|{EPL_FIX}|")
    assert b.model_context.startswith(f"mi{mf.FIT_VERSION}:") and f"|{UCL_B}|" in b.model_context
