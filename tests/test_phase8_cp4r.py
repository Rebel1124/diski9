"""Phase 8 CP4R: market-implied baseline availability and freshness (register P8-CP4R).

Synthetic stores only (the production collection code writes them); no provider request.
Covers the approved Phase 8 regression matrix: fresh and historical State B, the
natural fresh-to-historical transition and back, repeated unchanged prices, old
provider times with recent retrievals, good and approximate historical fits, a rejected
newer snapshot over an older qualifying one, coherent (never mixed) snapshots, the
documented reconstruction uncertainty, the search bound, no look-ahead, kick-off
changes, State A priority, State C reasons, Your View stamp continuity, frozen
isolation, stale-price non-actionability and the unchanged fresh-only CP4B rule.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from diski9.api_football.markets import Market, Outcome
from diski9.app import lab
from diski9.odds.collect import OddsPage, reconcile_pages
from diski9.odds.consensus import ConsensusRules, fixture_consensus
from diski9.odds.display import challenge_consensus, display_consensus
from diski9.screener import goal_model as gm
from diski9.screener import market_baseline as mb
from diski9.screener import market_fit as mf

from .factories import T0, fixture_item, seed_competition

H = timedelta(hours=1)
FID = 1
KICK = T0 + 10 * 24 * H  # far enough ahead for every scenario below
BOOKS = (8, 11, 4)


@pytest.fixture(autouse=True)
def _clean():
    mf.clear()
    mb.clear_cache()
    yield
    mf.clear()
    mb.clear_cache()


def book(lh=1.55, la=1.15, margin=1.05, btts_shift=0.0):
    """Internally consistent prices (a reliable fit); ``btts_shift`` moves probability
    from BTTS No to Yes to produce an approximate fit."""
    p = gm.markets(lh, la)

    def o(q):
        return f"{1 / (q * margin):.2f}"

    return {
        "1": [("Home", o(p["home"])), ("Draw", o(p["draw"])), ("Away", o(p["away"]))],
        "8": [("Yes", o(p["btts_yes"] + btts_shift)), ("No", o(p["btts_no"] - btts_shift))],
        "5": [("Over 2.5", o(p["over"])), ("Under 2.5", o(p["under"]))],
    }


def item(books, update):
    from .factories import odds_item

    return odds_item(FID, books, kickoff=KICK, update=update.isoformat())


def collect(conn, at, books, provider):
    """One production collection at ``at`` (final page: absent quotes end)."""
    reconcile_pages(conn, 39, 2026, [OddsPage(at, [item(books, provider)])], clock=lambda: at)


def three(**kw):
    return {b: book(**kw) for b in BOOKS}


@pytest.fixture
def store(conn):
    seed_competition(conn)
    from diski9.ingestion.fixtures import store_fixtures

    store_fixtures(conn, [fixture_item(FID, 10, 20, status="NS", kickoff=KICK)], lambda: T0)
    return conn


def resolve(conn, at, **kw):
    mb.clear_cache()
    return mb.resolve(conn, FID, at, **kw)


# ------------------------------------------------------------ fresh -> historical
def test_natural_fresh_to_historical_transition_keeps_the_fit(store):
    collect(store, T0, three(), T0 - H)
    fresh = resolve(store, T0 + 2 * H)
    assert fresh.status == mb.FRESH and fresh.fit.reliable
    hist = resolve(store, T0 + 30 * H)  # observation and provider times both > 24 h
    assert hist.status == mb.HISTORICAL and hist.snapshot_at == T0
    assert hist.current_reason == "stale"
    assert hist.fit.stamp() == fresh.fit.stamp()  # freshness-only change: same stamp
    assert hist.fit.input_id == fresh.fit.input_id and hist.fit.context == "live"
    assert hist.seen_window == (T0, T0) and hist.provider_range == (T0 - H, T0 - H)
    p = hist.payload()
    assert p["freshness"] == "historical" and p["snapshot_at"] == T0.isoformat()
    assert {m["key"] for m in p["fit_markets"]} == set(hist.fit.markets_used)
    assert p["estimated_goals"] == fresh.payload()["estimated_goals"]
    assert p["probabilities"] == fresh.payload()["probabilities"]


def test_expiry_follows_the_earlier_of_observation_and_provider_freshness(store):
    collect(store, T0, three(), T0 - 20 * H)  # provider record already 20 h old
    assert resolve(store, T0 + 3 * H).status == mb.FRESH
    assert resolve(store, T0 + 5 * H).status == mb.HISTORICAL  # provider 25 h old


def test_historical_becomes_fresh_again_with_identical_inputs(store):
    collect(store, T0, three(), T0 - H)
    hist = resolve(store, T0 + 30 * H)
    collect(store, T0 + 31 * H, three(), T0 + 30 * H)  # same prices, new provider time
    again = resolve(store, T0 + 32 * H)
    assert hist.status == mb.HISTORICAL and again.status == mb.FRESH
    assert again.fit.stamp() == hist.fit.stamp()


def test_repeated_unchanged_prices_use_the_latest_retrieval_exactly(store):
    for k, at in enumerate((T0, T0 + 6 * H, T0 + 12 * H)):
        collect(store, at, three(), at - H + k * timedelta(minutes=1))
    hist = resolve(store, T0 + 40 * H)
    assert hist.status == mb.HISTORICAL and hist.snapshot_at == T0 + 12 * H
    assert hist.seen_window[1] == T0 + 12 * H
    assert hist.provider_range[1] == T0 + 11 * H + 2 * timedelta(minutes=1)
    assert not hist.newer_uncertain


def test_old_provider_time_with_a_recent_retrieval_never_qualifies(store):
    collect(store, T0, three(), T0 - 30 * H)
    r = resolve(store, T0 + H)
    assert r.status == mb.UNAVAILABLE and r.reason == mb.NO_RELIABLE_FIT
    # no market is displayable now or at T0 (the live rule reports no usable odds)
    assert r.current_reason in ("no_odds", "stale") and not r.uncertain  # exact sighting


@pytest.mark.parametrize(("shift", "quality"), [(0.0, "good"), (0.05, "approximate")])
def test_historical_fit_keeps_its_quality(store, shift, quality):
    collect(store, T0, three(btts_shift=shift), T0 - H)
    fresh = resolve(store, T0 + H)
    hist = resolve(store, T0 + 30 * H)
    assert fresh.fit.status == hist.fit.status == quality
    assert hist.fit.max_abs_residual == fresh.fit.max_abs_residual


def test_a_rejected_newer_snapshot_falls_back_to_the_older_qualifying_one(store):
    collect(store, T0, three(), T0 - H)
    few = {b: book() for b in BOOKS[:2]}  # book 4 withdraws: two groups only
    collect(store, T0 + 30 * H, few, T0 + 29 * H)
    r = resolve(store, T0 + 31 * H)
    assert r.current_reason == "insufficient_groups"
    assert r.status == mb.HISTORICAL and r.snapshot_at == T0 and r.scanned == 2
    assert not r.newer_uncertain  # the newer snapshot failed for coverage, exactly


def test_markets_are_never_combined_across_retrievals(store):
    only_1x2 = {b: {"1": book()["1"]} for b in BOOKS}
    collect(store, T0, only_1x2, T0 - H)  # Match Result only: no fit possible
    only_goals = {b: {k: v for k, v in book().items() if k != "1"} for b in BOOKS}
    collect(store, T0 + 2 * H, only_goals, T0 + H)  # goals markets only (1X2 ends)
    r = resolve(store, T0 + 3 * H)
    # the display can still show a stale 1X2 next to fresh goals markets, but no
    # number is built from markets of different retrievals
    d = display_consensus(store, FID, T0 + 3 * H)
    assert d[Market.MATCH_RESULT].status == "stale" and d[Market.BTTS].status == "fresh"
    assert r.status == mb.UNAVAILABLE and r.reason == mb.NO_RELIABLE_FIT


# ------------------------------------------------------------ reproducibility
def test_reconstruction_uncertainty_is_reported_never_filled_in(store):
    """The documented limit (P8-CP4R-REPRO): the T0+26h snapshot qualified when it was
    the latest retrieval, but after an unchanged-price retrieval moved the episodes'
    provider times and that later snapshot failed for coverage, the stored history only
    keeps the episodes' first provider time, which fails the 24-hour rule at T0+26h."""
    collect(store, T0, three(), T0 - 30 * H)  # never qualified (provider too old)
    collect(store, T0 + 26 * H, three(), T0 + 25 * H)  # qualifies at its own time
    before = resolve(store, T0 + 52 * H)
    assert before.status == mb.HISTORICAL and before.snapshot_at == T0 + 26 * H  # exact
    collect(store, T0 + 52 * H, {b: book() for b in BOOKS[:2]}, T0 + 51 * H)
    after = resolve(store, T0 + 53 * H)
    assert after.status == mb.UNAVAILABLE and after.reason == mb.HISTORY_UNCERTAIN
    assert T0 + 26 * H in after.uncertain and after.fit is None
    assert "cannot confirm" in mb.unavailable_text(after)


def test_an_older_fit_after_an_unconfirmable_newer_snapshot_is_flagged(store):
    collect(store, T0, three(), T0 - H)  # qualifies exactly (first sighting)
    collect(store, T0 + 26 * H, three(), T0 + 25 * H)
    collect(store, T0 + 52 * H, {b: book() for b in BOOKS[:2]}, T0 + 51 * H)
    r = resolve(store, T0 + 53 * H)
    assert r.status == mb.HISTORICAL and r.snapshot_at == T0
    assert r.newer_uncertain and T0 + 26 * H in r.uncertain
    assert r.payload()["newer_uncertain"] is True


def test_no_look_ahead_later_observations_never_enter_an_earlier_snapshot(store):
    collect(store, T0, three(), T0 - H)
    rules = ConsensusRules()
    before = fixture_consensus(store, FID, T0 + H, rules)
    collect(store, T0 + 5 * H, three(lh=2.2, la=0.8), T0 + 4 * H)  # prices change
    collect(store, T0 + 9 * H, three(lh=1.0, la=1.9), T0 + 8 * H)
    after = fixture_consensus(store, FID, T0 + H, rules)
    for m in Market:
        a, b = before[m], after[m]
        assert {o: x.consensus_odds for o, x in a.outcomes.items()} == {
            o: x.consensus_odds for o, x in b.outcomes.items()
        }
        assert b.latest_observation is None or b.latest_observation <= T0 + H
        assert b.provider_updated_at is None or b.provider_updated_at <= T0 + H
    view = mb.point_in_time_view(store, FID, T0, rules, None)
    fit = mf.live_fit(FID, view)
    assert fit.reliable and fit.lambda_home == pytest.approx(1.55, abs=0.05)


# ------------------------------------------------------------ search bound
def test_search_bound_exhaustion_is_not_proof_of_absence(store):
    collect(store, T0, three(), T0 - H)  # a qualifying snapshot exists...
    for k in range(1, 4):  # ...behind three newer rejected ones
        collect(store, T0 + k * 30 * H, {b: book() for b in BOOKS[:2]}, T0 + k * 30 * H - H)
    capped = resolve(store, T0 + 100 * H, limit=2)
    assert capped.status == mb.UNAVAILABLE and capped.reason == mb.SEARCH_LIMIT
    assert capped.diagnostics["search_exhausted"] and capped.scanned == 2
    assert "older snapshots were not searched" in mb.unavailable_text(capped)
    full = resolve(store, T0 + 100 * H)
    assert full.status == mb.HISTORICAL and full.snapshot_at == T0 and full.scanned == 4
    assert mb.LIMIT == 500


# ------------------------------------------------------------ kick-off and state C
def _ingest(conn, at, status="NS", kickoff=KICK):
    """The production fixture upsert at ``at`` (a provider-reported change bumps updated_at)."""
    from diski9.ingestion.fixtures import store_fixtures

    store_fixtures(conn, [fixture_item(FID, 10, 20, status=status, kickoff=kickoff)], lambda: at)


def test_kickoff_change_keeps_the_historical_fit_with_a_disclosure(store):
    """Option 1B (P8-OPT1B, owner-approved; replaces the CP4C expectation that a kick-off
    change retires earlier snapshots as ``fixture_changed``): the fit is retained, with
    its stamp, and the change is disclosed; new prices then take over."""
    collect(store, T0, three(), T0 - H)
    collect(store, T0 + 30 * H, three(lh=2.0, la=1.0), T0 + 29 * H)
    before = resolve(store, T0 + 60 * H)
    assert before.snapshot_at == T0 + 30 * H and not before.fixture_changed
    _ingest(store, T0 + 40 * H, kickoff=KICK + 168 * H)  # rescheduled a week later
    moved = resolve(store, T0 + 60 * H)
    assert moved.status == mb.HISTORICAL and moved.snapshot_at == T0 + 30 * H
    assert moved.fit.stamp() == before.fit.stamp()  # same matchup, same numbers
    assert moved.fixture_changed and moved.changed_fields == ("kickoff",)
    assert moved.change_recorded_at == T0 + 40 * H
    assert moved.payload()["fixture_changed"] and moved.payload()["changed_fields"] == ["kickoff"]
    collect(store, T0 + 45 * H, three(lh=1.7, la=1.2), T0 + 44 * H)  # priced again after it
    again = resolve(store, T0 + 80 * H)
    assert again.status == mb.HISTORICAL and again.snapshot_at == T0 + 45 * H
    assert not again.fixture_changed


def test_started_and_unscheduled_matches_have_no_market_baseline(store):
    collect(store, T0, three(), T0 - H)
    assert resolve(store, T0 + 30 * H).status == mb.HISTORICAL
    started = mb.resolve(store, FID, KICK + H)  # kick-off reached (cache not cleared)
    assert started.status == mb.UNAVAILABLE and started.reason == mb.FIXTURE_STARTED
    for status in ("PST", "SUSP", "CANC"):
        _ingest(store, T0 + 31 * H, status=status)
        r = mb.resolve(store, FID, T0 + 32 * H)
        assert r.status == mb.UNAVAILABLE and r.reason == mb.FIXTURE_NOT_SCHEDULED, status
    # legitimately rescheduled (Option 1B, replacing the CP4C ``fixture_changed``
    # expectation): the same matchup's last reliable fit returns, with a disclosure
    _ingest(store, T0 + 33 * H, status="NS")
    back = mb.resolve(store, FID, T0 + 34 * H)
    assert back.status == mb.HISTORICAL and back.snapshot_at == T0 and back.fixture_changed
    assert back.changed_fields == ()  # a status change only: no kick-off or venue named


# ------------------------------------------------------------ cache invalidation
def test_cached_results_never_keep_a_fresh_label_across_either_boundary(store):
    """No cache is cleared here: freshness is re-judged on every call."""
    collect(store, T0, three(), T0 - H)  # provider boundary T0+23h, observation T0+24h
    assert mb.resolve(store, FID, T0 + 2 * H).status == mb.FRESH
    assert mb.resolve(store, FID, T0 + 23 * H).status == mb.FRESH  # exactly 24 h: fresh
    past_provider = mb.resolve(store, FID, T0 + 23 * H + timedelta(minutes=1))
    assert past_provider.status == mb.HISTORICAL and past_provider.snapshot_at == T0
    assert mb.resolve(store, FID, T0 + 2 * H).status == mb.FRESH  # still judged at its time


def test_observation_boundary_with_a_recent_provider_time(store):
    collect(store, T0, three(), T0)  # provider time = retrieval: observation decides
    assert mb.resolve(store, FID, T0 + 24 * H).status == mb.FRESH
    assert mb.resolve(store, FID, T0 + 24 * H + timedelta(minutes=1)).status == mb.HISTORICAL


def test_new_observations_and_new_inputs_replace_the_cached_result(store):
    collect(store, T0, three(), T0 - H)
    hist = mb.resolve(store, FID, T0 + 30 * H)
    collect(store, T0 + 31 * H, three(), T0 + 30 * H)  # same prices observed again
    fresh = mb.resolve(store, FID, T0 + 32 * H)
    assert fresh.status == mb.FRESH and fresh.fit.stamp() == hist.fit.stamp()
    collect(store, T0 + 33 * H, three(lh=2.1, la=0.9), T0 + 32 * H)  # inputs change
    newer = mb.resolve(store, FID, T0 + 70 * H)
    assert newer.status == mb.HISTORICAL and newer.snapshot_at == T0 + 33 * H
    assert newer.fit.stamp() != hist.fit.stamp()  # identity follows the inputs
    assert newer.evaluated_at == T0 + 70 * H


def test_app_snapshots_resolve_again_after_each_reload(populated):  # noqa: F811
    from datetime import UTC, datetime

    from diski9.app.data import ScreenerData

    from .test_app import EPL_FIX

    clock = [datetime(2026, 11, 15, 22, tzinfo=UTC)]
    d = ScreenerData(populated, ttl_seconds=3600, clock=lambda: clock[0])
    first = d.market_baseline(EPL_FIX)
    assert d.snapshot().baselines[EPL_FIX] is first  # reused within one snapshot
    clock[0] = datetime(2026, 11, 16, 23, tzinfo=UTC)
    d.snapshot(force=True)
    second = d.market_baseline(EPL_FIX)
    assert second is not first and second.evaluated_at == clock[0]


def test_state_c_reasons(store):
    none = resolve(store, T0 + H)
    assert none.reason == mb.NO_ODDS and mb.unavailable_text(none) == mf.REASONS["no_odds"]
    collect(store, T0, {b: book() for b in BOOKS[:2]}, T0 - H)
    few = resolve(store, T0 + H)
    assert few.reason == mb.NO_RELIABLE_FIT and few.current_reason == "insufficient_groups"
    text = mb.unavailable_text(few)
    assert "never supported a reliable" in text and mf.REASONS["insufficient_groups"] in text


# ------------------------------------------------------------ app contracts
def _payload(goal_model_available=False):
    return {"fixture": {"id": FID, "home": "A", "away": "B"},
            "goal_model": {"available": goal_model_available,
                           "estimated_goals": {"home": 1.4, "away": 1.1},
                           "probabilities": {}}}  # fmt: skip


def test_fit_price_labels_cover_every_outcome():
    from diski9.app.lab import FIT_OUTCOME_LABELS

    assert {str(o) for o in Outcome} <= set(FIT_OUTCOME_LABELS)


def test_state_a_has_priority_and_the_baseline_is_never_resolved():
    r = _payload(goal_model_available=True)

    def boom():
        raise AssertionError("resolved for a State A fixture")

    assert mb.with_baseline(r, boom) is r


def test_your_view_continues_across_freshness_and_is_preserved_on_a_new_snapshot(store):
    collect(store, T0, three(), T0 - H)
    fresh_r = mb.with_baseline(_payload(), resolve(store, T0 + H))
    hist_r = mb.with_baseline(_payload(), resolve(store, T0 + 30 * H))
    assert lab.model_context(fresh_r) == lab.model_context(hist_r)
    state = lab.normalise_state({"manual": {"home": 0.2, "away": -0.1}})
    saved = lab.store_adjustment({}, FID, fresh_r, state)
    assert lab.stored_adjustment(saved, FID, hist_r) == state  # unchanged, not rebased
    collect(store, T0 + 31 * H, three(lh=2.0, la=1.0), T0 + 30 * H)  # new snapshot
    new_r = mb.with_baseline(_payload(), resolve(store, T0 + 32 * H))
    assert lab.model_context(new_r) != lab.model_context(hist_r)
    kept = lab.stored_adjustment(saved, FID, new_r)
    assert kept[lab.KEPT_KEY] is True  # R3: the saved absolute estimate, resave needed
    before = lab.breakdown(lab.baseline_rounded(fresh_r), state)
    now = lab.breakdown(lab.baseline_rounded(new_r), kept)
    assert now["home"]["final"] == pytest.approx(before["home"]["final"])


def test_frozen_fits_never_match_live_or_historical_stamps(store):
    collect(store, T0, three(), T0 - H)
    hist = resolve(store, T0 + 30 * H)
    from diski9.research import market_implied_xg as proto

    inputs = proto.MarketInputs(
        *(tuple(float(x) for x in m.probabilities.values()) for m in hist.markets)
    )
    frozen = mf.fit_inputs(mf.FROZEN, FID, inputs)
    assert frozen.reliable and frozen.stamp() != hist.fit.stamp()


def test_stale_prices_stay_non_actionable_and_the_cp4b_rule_stays_fresh_only(store):
    collect(store, T0, three(), T0 - H)
    later = T0 + 30 * H
    d = display_consensus(store, FID, later)
    assert all(dm.status == "stale" and not dm.challenge_eligible for dm in d.values())
    assert challenge_consensus(store, FID, later)[Market.MATCH_RESULT] is None
    view = mb._View(d, True)
    live = mf.live_fit(FID, view)  # the CP4B gate's function: unchanged, fresh only
    assert not live.reliable and live.reason == "stale"
    assert resolve(store, later).status == mb.HISTORICAL  # the baseline is separate
    assert d[Market.MATCH_RESULT].consensus.outcomes[Outcome.HOME].consensus_odds


def test_screener_never_ranks_stale_prices(populated):  # noqa: F811
    """Ranking and value cells keep using fresh prices only (CP4R changes nothing).
    Option 1B review: the earlier version of this test used a clock after every kick-off
    and the wrong market key, so its loop never ran; it now checks a real stale row."""
    from diski9.app.data import ScreenerData

    from .test_app import EPL_FIX

    d = ScreenerData(populated, ttl_seconds=0, clock=lambda: T0 + 30 * H)
    snap = d.snapshot(force=True)
    checked = 0
    for r in snap.results["overall"].values():
        ov = snap.odds.get(r["fixture"]["id"])
        if ov and ov.markets[Market.MATCH_RESULT].status == "stale":
            assert d.market_value("1X2", r) is None
            assert d.value_cell("1X2", r, "edge")["main"] == "Prices stale"
            checked += 1
    assert checked >= 1 and EPL_FIX in snap.results["overall"]


from .test_app import populated  # noqa: E402,F401  (fixture)
