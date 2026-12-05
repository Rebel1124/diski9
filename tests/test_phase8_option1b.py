"""Phase 8 Option 1B (owner-approved refinement, register P8-OPT1B).

Historical baseline retention with fixture-change disclosure, matchup identity from the
append-only ``fixture_versions`` record (migration 0005, written by database triggers),
and current-market actionability restricted to prices observed after the fixture's
last recorded change. Synthetic, deterministic stores only; no external requests.
"""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError

from diski9.api_football.markets import Market
from diski9.app import lab
from diski9.db import fixture_history as fh
from diski9.db.engine import alembic_config
from diski9.db.schema import fixture_versions, fixtures
from diski9.ingestion.fixtures import store_fixtures
from diski9.odds.consensus import BookmakerInfo, QuoteEpisode, market_consensus
from diski9.odds.display import FIXTURE_CHANGE_NOTE, challenge_consensus, display_consensus
from diski9.screener import market_baseline as mb
from diski9.screener import market_fit as mf

from .factories import T0, fixture_item, seed_competition
from .test_phase8_cp4r import FID, KICK, H, _payload, collect, three
from .test_phase8_cp4r import _clean as _clean  # noqa: F401  (autouse fixture)
from .test_phase8_cp4r import store as store  # noqa: F401  (fixture)


def ingest(conn, at, home=10, away=20, *, status="NS", kickoff=KICK, venue_id=None,
           round_name="Regular Season - 1"):  # fmt: skip
    """The production fixture upsert at ``at``."""
    item = fixture_item(FID, home, away, status=status, kickoff=kickoff, venue_id=venue_id,
                        round_name=round_name)  # fmt: skip
    store_fixtures(conn, [item], lambda: at)


def versions(conn, fid=FID):
    return conn.execute(
        select(fixture_versions).where(fixture_versions.c.fixture_id == fid)
        .order_by(fixture_versions.c.id)
    ).all()  # fmt: skip


# ================================================================ recording integrity
def test_insert_records_one_version_and_routine_retrievals_record_none(store):
    first = versions(store)
    assert [(v.origin, v.recorded_at) for v in first] == [("insert", T0)]
    for k in range(3):  # routine, unchanged retrievals (repeated ingestion is idempotent)
        ingest(store, T0 + (k + 1) * H)
    assert versions(store) == first
    assert store.execute(select(fixtures.c.updated_at).where(fixtures.c.id == FID)).scalar() == T0


def test_successive_changes_are_recorded_in_a_deterministic_order(store):
    ingest(store, T0 + H, kickoff=KICK + H)
    ingest(store, T0 + H, kickoff=KICK + 2 * H)  # same recorded time: the id decides
    ingest(store, T0 + 2 * H, kickoff=KICK + 2 * H, venue_id=7)
    vs = versions(store)
    assert [v.origin for v in vs] == ["insert", "change", "change", "change"]
    assert [v.id for v in vs] == sorted(v.id for v in vs)
    hist = fh.load(store, FID)
    assert [v.kickoff_utc for v in hist.versions] == [KICK, KICK + H, KICK + 2 * H, KICK + 2 * H]
    assert hist.versions[-1].venue_id == 7
    assert hist.version_at(T0 + H).kickoff_utc == KICK + 2 * H  # the tie's later id
    assert fh.last_change_at(store, FID, T0 + 2 * H) == T0 + 2 * H
    assert fh.last_change_at(store, FID, T0 + H) == T0 + H  # no look-ahead
    assert fh.last_change_at(store, FID, T0) is None


def test_versions_are_immutable(store):
    for sql in ("UPDATE fixture_versions SET origin = 'change'", "DELETE FROM fixture_versions"):
        with pytest.raises(IntegrityError, match="immutable"), store.begin_nested():
            store.execute(text(sql))
    assert len(versions(store)) == 1


def test_a_failed_version_write_undoes_the_fixture_write(store):
    store.execute(text("CREATE TEMP TRIGGER fail_version BEFORE INSERT ON fixture_versions "
                       "BEGIN SELECT RAISE(ABORT, 'version write failed'); END"))  # fmt: skip
    with pytest.raises(IntegrityError, match="version write failed"), store.begin_nested():
        ingest(store, T0 + H, kickoff=KICK + 5 * H)
    store.execute(text("DROP TRIGGER fail_version"))
    row = store.execute(select(fixtures).where(fixtures.c.id == FID)).one()
    assert row.kickoff_utc == KICK and row.updated_at == T0  # unchanged
    assert len(versions(store)) == 1


def test_a_failed_fixture_write_leaves_no_orphaned_version(store):
    # a team that does not exist violates the foreign key
    with pytest.raises(IntegrityError), store.begin_nested():
        store.execute(text("UPDATE fixtures SET home_team_id = 999999, "
                               "content_hash = 'x' WHERE id = :f"), {"f": FID})  # fmt: skip
    assert len(versions(store)) == 1


def test_a_rolled_back_change_leaves_neither_change_nor_version(store):
    tx = store.begin_nested()
    ingest(store, T0 + H, home=20, away=10)
    assert len(versions(store)) == 2
    tx.rollback()
    assert len(versions(store)) == 1
    assert store.execute(select(fixtures.c.home_team_id).where(fixtures.c.id == FID)).scalar() == 10


# ================================================================ migration 0005
def test_migration_initialises_existing_fixtures_truthfully(tmp_path):
    from alembic import command

    url = f"sqlite:///{tmp_path / 'store.sqlite'}"
    cfg = alembic_config(url)
    command.upgrade(cfg, "0004")
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=ON"))
        seed_competition(conn)
        store_fixtures(conn, [fixture_item(1, 10, 20, status="NS", kickoff=KICK)], lambda: T0)
        store_fixtures(conn, [fixture_item(2, 30, 40, status="NS", kickoff=KICK)], lambda: T0)
        # fixture 2 changes before the version table exists: its earlier details are lost
        store_fixtures(conn, [fixture_item(2, 30, 40, status="NS", kickoff=KICK + H)],
                       lambda: T0 + 5 * H)  # fmt: skip
        before = conn.execute(text("SELECT * FROM fixtures ORDER BY id")).all()
    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT * FROM fixtures ORDER BY id")).all() == before
        unchanged, changed = fh.load(conn, 1), fh.load(conn, 2)
    assert [(v.origin, v.recorded_at) for v in unchanged.versions] == [("migration_unchanged", T0)]
    assert unchanged.identity_since() is None and unchanged.identity_tag() is None
    assert [(v.origin, v.recorded_at, v.kickoff_utc) for v in changed.versions] == [
        ("migration_changed", T0 + 5 * H, KICK + H)
    ]
    # nothing before the last change is assigned to the current teams
    assert changed.identity_since() == T0 + 5 * H
    assert changed.identity_cause() == "history_unrecorded"
    assert changed.last_change_at(T0 + 6 * H) == T0 + 5 * H
    assert changed.changed_fields(T0, T0 + 6 * H) is None  # not established
    command.downgrade(cfg, "0004")
    with eng.connect() as conn:
        assert "fixture_versions" not in {r[0] for r in conn.execute(
            text("SELECT name FROM sqlite_master WHERE type = 'table'"))}  # fmt: skip
        assert conn.execute(text("SELECT * FROM fixtures ORDER BY id")).all() == before


def test_a_pre_migration_change_makes_earlier_prices_unverifiable(store):
    """The migration's ``migration_changed`` semantics, on a store whose fixture changed
    before versions existed (simulated by recording only the last change)."""
    collect(store, T0, three(), T0 - H)
    store.execute(text("DROP TRIGGER fixtures_record_change"))
    ingest(store, T0 + 2 * H, kickoff=KICK + H)  # changed while nothing was recorded
    store.execute(text("DROP TRIGGER fixture_versions_no_delete"))
    store.execute(text("DELETE FROM fixture_versions"))  # the state migration 0005 meets
    store.execute(text(
        "INSERT INTO fixture_versions (fixture_id, recorded_at, origin, competition_id, season,"
        " home_team_id, away_team_id, kickoff_utc, venue_id, venue_name, status_short,"
        " content_hash) SELECT id, updated_at, 'migration_changed', competition_id, season,"
        " home_team_id, away_team_id, kickoff_utc, venue_id, venue_name, status_short,"
        " content_hash FROM fixtures"))  # fmt: skip
    r = mb.resolve(store, FID, T0 + 3 * H)
    assert r.status == mb.UNAVAILABLE and r.reason == mb.MATCHUP_UNVERIFIED
    assert r.diagnostics["cause"] == "history_unrecorded"
    assert "cannot be confirmed" in mb.unavailable_text(r)
    collect(store, T0 + 4 * H, three(), T0 + 4 * H)  # a new observation restores it
    again = mb.resolve(store, FID, T0 + 5 * H)
    assert again.status == mb.FRESH and not again.fixture_changed


# ================================================================ retention + disclosure
def test_fresh_fit_is_retained_after_a_kickoff_change_with_a_disclosure(store):
    collect(store, T0, three(), T0 - H)
    before = mb.resolve(store, FID, T0 + 2 * H)
    ingest(store, T0 + 3 * H, kickoff=KICK + 48 * H)
    after = mb.resolve(store, FID, T0 + 4 * H)  # no cache cleared anywhere here
    assert after.status == mb.FRESH  # temporal freshness is unchanged by the change
    assert after.fit.stamp() == before.fit.stamp()  # same matchup: Your View continues
    assert after.fixture_changed and after.changed_fields == ("kickoff",)
    d = display_consensus(store, FID, T0 + 4 * H)
    m = d[Market.MATCH_RESULT]
    assert m.status == "fresh" and m.pre_change and not m.actionable
    assert m.challenge_eligible  # the fresh-only CP4B rule itself is unchanged
    assert challenge_consensus(store, FID, T0 + 4 * H)[Market.MATCH_RESULT] is None


@pytest.mark.parametrize("hours", [4, 30])  # fresh, historical
def test_venue_and_cosmetic_changes_keep_the_fit(store, hours):
    collect(store, T0, three(), T0 - H)
    ref = mb.resolve(store, FID, T0 + hours * H)
    ingest(store, T0 + 2 * H, venue_id=55)
    venue = mb.resolve(store, FID, T0 + hours * H)
    assert venue.reliable and venue.fit.stamp() == ref.fit.stamp()
    assert venue.changed_fields == ("venue",)
    ingest(store, T0 + 3 * H, venue_id=55, round_name="Regular Season - 2")  # wording only
    cosmetic = mb.resolve(store, FID, T0 + hours * H)
    assert cosmetic.reliable and cosmetic.fit.stamp() == ref.fit.stamp()
    assert cosmetic.fixture_changed and cosmetic.changed_fields == ("venue",)  # since prices
    assert cosmetic.status == (mb.FRESH if hours < 24 else mb.HISTORICAL)


def test_disclosure_wording_names_only_established_changes():
    note = lab.fixture_change_note
    assert note({"changed_fields": ["kickoff"]}).startswith("The kick-off time has changed")
    assert note({"changed_fields": ["venue"]}).startswith("The venue has changed")
    assert note({"changed_fields": ["kickoff", "venue"]}).startswith(
        "The kick-off time and venue have changed")  # fmt: skip
    assert note({"changed_fields": []}) == FIXTURE_CHANGE_NOTE  # cosmetic / status only
    assert note({}) == FIXTURE_CHANGE_NOTE  # not established


def test_no_disclosure_before_the_change_is_recorded_and_none_for_new_prices(store):
    collect(store, T0, three(), T0 - H)
    ingest(store, T0 + 10 * H, kickoff=KICK + H)
    assert not mb.resolve(store, FID, T0 + 5 * H).fixture_changed  # no look-ahead
    collect(store, T0 + 11 * H, three(), T0 + 11 * H)
    fresh = mb.resolve(store, FID, T0 + 12 * H)
    assert fresh.status == mb.FRESH and not fresh.fixture_changed
    assert display_consensus(store, FID, T0 + 12 * H)[Market.MATCH_RESULT].actionable


# ================================================================ matchup identity
@pytest.mark.parametrize("home,away", [(10, 30), (20, 10)], ids=["team_changed", "reversed"])
def test_a_different_matchup_never_reuses_the_baseline(store, home, away):
    collect(store, T0, three(), T0 - H)
    original = mb.resolve(store, FID, T0 + 2 * H)
    ingest(store, T0 + 3 * H, home, away)
    now = mb.resolve(store, FID, T0 + 4 * H)  # the old prices are still temporally fresh
    assert now.status == mb.UNAVAILABLE and now.reason == mb.MATCHUP_UNVERIFIED
    assert now.current_reason == mb.MATCHUP_UNVERIFIED
    assert now.diagnostics["cause"] == "identity_changed"
    assert mb.resolve(store, FID, T0 + 40 * H).reason == mb.MATCHUP_UNVERIFIED  # and later
    collect(store, T0 + 5 * H, three(), T0 + 5 * H)  # identical prices for the new matchup
    new = mb.resolve(store, FID, T0 + 6 * H)
    assert new.status == mb.FRESH
    # numerical equality never establishes identity: a different stamp
    assert new.fit.probabilities == original.fit.probabilities
    assert new.fit.stamp() != original.fit.stamp()


def test_returning_to_an_earlier_matchup_never_bridges_the_intervening_one(store):
    collect(store, T0, three(), T0 - H)  # matchup A
    ingest(store, T0 + 2 * H, 20, 10)  # B (reversed)
    collect(store, T0 + 3 * H, three(lh=2.0, la=1.0), T0 + 3 * H)  # priced as B
    ingest(store, T0 + 4 * H, 10, 20)  # A again
    hist = fh.load(store, FID)
    assert hist.identity_since() == T0 + 4 * H and hist.identity_cause() == "identity_changed"
    r = mb.resolve(store, FID, T0 + 40 * H)
    assert r.status == mb.UNAVAILABLE and r.reason == mb.MATCHUP_UNVERIFIED
    collect(store, T0 + 5 * H, three(), T0 + 5 * H)
    back = mb.resolve(store, FID, T0 + 40 * H)
    assert back.status == mb.HISTORICAL and back.snapshot_at == T0 + 5 * H


def test_identity_includes_competition_and_season():
    v = lambda i, ident, origin="change": fh.Version(  # noqa: E731
        i, T0 + i * H, origin, ident, KICK, None, None, "NS"
    )
    for moved in ((40, 2026, 10, 20), (39, 2027, 10, 20)):
        hist = fh.FixtureHistory(FID, moved, T0, T0 + H,
                                 (v(0, (39, 2026, 10, 20), "insert"), v(1, moved)))  # fmt: skip
        assert hist.identity_since() == T0 + H and hist.identity_cause() == "identity_changed"
    same = fh.FixtureHistory(
        FID,
        (39, 2026, 10, 20),
        T0,
        T0 + H,
        (v(0, (39, 2026, 10, 20), "insert"), v(1, (39, 2026, 10, 20))),
    )
    assert same.identity_since() is None and same.identity_tag() is None


def test_quote_episodes_spanning_an_identity_change_count_only_where_observed(store):
    """An unchanged price episode that began before a matchup change contributes only
    through a retrieval made after the change (where it was actually observed); the
    snapshot before the change is never used."""
    collect(store, T0, three(), T0 - H)
    ingest(store, T0 + 2 * H, 20, 10)
    collect(store, T0 + 3 * H, three(), T0 + 3 * H)  # same prices: the episodes continue
    from diski9.db.schema import odds_quotes

    spans = store.execute(select(func.count()).where(
        odds_quotes.c.fixture_id == FID, odds_quotes.c.first_seen_at == T0,
        odds_quotes.c.last_seen_at == T0 + 3 * H)).scalar()  # fmt: skip
    assert spans > 0
    r = mb.resolve(store, FID, T0 + 40 * H)
    assert r.status == mb.HISTORICAL and r.snapshot_at == T0 + 3 * H
    assert r.seen_window[0] == T0 + 3 * H  # observed after the change, never at T0


def test_a_consensus_with_one_pre_change_source_is_not_actionable():
    """Mixed observation windows: one newer retrieval does not make every source
    eligible (the oldest contributing observation decides)."""
    books = {b: BookmakerInfo(b) for b in (1, 2, 3)}
    eps = []
    for b, seen in ((1, T0 + 5 * H), (2, T0 + 5 * H), (3, T0 + H)):
        for o, price in (("HOME", "2.0"), ("DRAW", "3.4"), ("AWAY", "3.8")):
            from decimal import Decimal

            eps.append(QuoteEpisode(b, "1X2", o, Decimal(price), seen, seen, seen, seen))
    mc = market_consensus(FID, Market.MATCH_RESULT, eps, books, KICK, T0 + 6 * H)
    changed = T0 + 2 * H
    assert mc.latest_observation > changed and mc.challenge_eligible
    assert fh.observed_before_change(mc.oldest_observation, changed)
    assert not fh.observed_before_change(mc.oldest_observation, None)


# ================================================================ cache and Your View
def test_cache_follows_fixture_changes_without_clearing(store):
    collect(store, T0, three(), T0 - H)
    first = mb.resolve(store, FID, T0 + 30 * H)
    assert first.status == mb.HISTORICAL and not first.fixture_changed
    ingest(store, T0 + 31 * H, kickoff=KICK + H)
    moved = mb.resolve(store, FID, T0 + 32 * H)
    assert moved.status == mb.HISTORICAL and moved.fixture_changed
    ingest(store, T0 + 33 * H, 20, 10)
    swapped = mb.resolve(store, FID, T0 + 34 * H)
    assert swapped.reason == mb.MATCHUP_UNVERIFIED


def test_your_view_continues_through_a_kickoff_change_but_not_to_another_matchup(store):
    collect(store, T0, three(), T0 - H)
    fresh_r = mb.with_baseline(_payload(), mb.resolve(store, FID, T0 + H))
    state = lab.normalise_state({"manual": {"home": 0.2, "away": -0.1}})
    saved = lab.store_adjustment({}, FID, fresh_r, state)
    ingest(store, T0 + 2 * H, kickoff=KICK + 24 * H)
    moved_r = mb.with_baseline(_payload(), mb.resolve(store, FID, T0 + 30 * H))
    assert moved_r["_starting_point"]["fixture_changed"]
    assert lab.stored_adjustment(saved, FID, moved_r) == state  # no rebase, no deletion
    ingest(store, T0 + 31 * H, 20, 10)
    collect(store, T0 + 32 * H, three(), T0 + 32 * H)  # identical numbers, other matchup
    other_r = mb.with_baseline(_payload(), mb.resolve(store, FID, T0 + 33 * H))
    assert lab.model_context(other_r) != lab.model_context(fresh_r)
    # P8-IDENT (supersedes the Option 1B R3 carry-over): another matchup's saved view is
    # kept in the store but never applied or re-expressed
    assert lab.stored_adjustment(saved, FID, other_r) is None
    assert saved[str(FID)] == state
    # without the recorded periods the wording stays qualified; with them (as
    # ``lab_context`` attaches) it names the cause
    assert "cannot confirm" in (lab.adjustment_notice(saved, FID, other_r) or "")
    other_r["_matchup"] = fh.load(store, FID).context()
    assert lab.stored_adjustment(saved, FID, other_r) is None
    assert "home and away were the other way round" in lab.adjustment_notice(saved, FID, other_r)


def test_existing_fit_identities_and_stamps_are_unchanged():
    from diski9.research import market_implied_xg as proto

    inputs = proto.MarketInputs((0.5, 0.3, 0.2), (0.55, 0.45), None)
    old_blob = json.dumps(
        [mf.methodology_fingerprint(), mf.LIVE, str(FID),
         {m: [repr(float(x)) for x in v] for m, v in sorted(inputs.available().items())}],
        separators=(",", ":"),
    )  # fmt: skip
    assert mf.input_id(mf.LIVE, FID, inputs) == hashlib.sha256(old_blob.encode()).hexdigest()
    assert mf.input_id(mf.FROZEN, FID, inputs) != mf.input_id(mf.LIVE, FID, inputs)
    assert mf.input_id(mf.LIVE, FID, inputs, "39:2026:10:20@x") != mf.input_id(
        mf.LIVE, FID, inputs)  # fmt: skip


# ================================================================ actionability (app)
def _changed(engine, at, kickoff):
    from .test_app import EPL_FIX

    with engine.begin() as conn:
        store_fixtures(conn, [fixture_item(EPL_FIX, 1, 2, league=39, season=2026,
                                           kickoff=kickoff, status="NS")], lambda: at)  # fmt: skip


def test_screener_does_not_rank_prices_observed_before_a_fixture_change(populated):  # noqa: F811
    from diski9.app.data import ScreenerData
    from diski9.odds.collect import OddsPage, reconcile_pages

    from .factories import full_book, odds_item
    from .test_app import APP_NOW, EPL_FIX

    d = ScreenerData(populated, ttl_seconds=0, clock=lambda: APP_NOW)
    r = d.snapshot(force=True).results["overall"][EPL_FIX]
    assert d.market_value("1X2", r) is not None and d.meets_market("1X2", r, 0.01)
    _changed(populated, T0 + 2 * H, T0 + 3 * 24 * H + 2 * H)  # kick-off moved by two hours
    snap = d.snapshot(force=True)
    r = snap.results["overall"][EPL_FIX]
    dm = snap.odds[EPL_FIX].markets[Market.MATCH_RESULT]
    assert dm.status == "fresh" and dm.pre_change and not dm.actionable
    assert d.market_value("1X2", r) is None  # no current edge or EV
    assert d.market_value("1X2", r, fresh_only=False) is not None  # indicative, Match Lab
    assert not d.meets_market("1X2", r, 0.01)
    cell = d.value_cell("1X2", r, "edge")
    assert (cell["main"], cell["sub"], cell["status"]) == ("Fixture changed", "Not ranked", "fresh")
    assert FIXTURE_CHANGE_NOTE in cell["title"]
    ranked = d.rank_value("1X2", list(snap.results["overall"].values()), "edge", None)
    assert ranked[-1]["fixture"]["id"] == EPL_FIX or all(
        d.value_pick("1X2", x, "edge", None)[1] is None for x in ranked)  # fmt: skip
    books = {b: full_book(home=h) for b, h in ((8, "1.40"), (11, "1.45"), (4, "1.50"))}
    with populated.begin() as conn:  # a qualifying retrieval after the change
        page = OddsPage(T0 + 3 * H, [odds_item(EPL_FIX, books, kickoff=T0 + 3 * 24 * H + 2 * H,
                                               update=(T0 + 3 * H).isoformat())])  # fmt: skip
        reconcile_pages(conn, 39, 2026, [page], clock=lambda: T0 + 3 * H)
    snap = d.snapshot(force=True)
    r = snap.results["overall"][EPL_FIX]
    assert snap.odds[EPL_FIX].markets[Market.MATCH_RESULT].actionable
    assert d.market_value("1X2", r) is not None


def test_new_challenge_eligibility_waits_for_a_retrieval_after_the_change(populated):  # noqa: F811
    from diski9.challenge.config import BROAD60_432_V1
    from diski9.challenge.roundsheet import build_live_snapshot

    from .test_app import EPL_FIX

    def eligible():
        s = build_live_snapshot(populated, T0, T0, T0 + timedelta(days=30), "W", {},
                                config=BROAD60_432_V1)  # fmt: skip
        return {o.fixture_id for o in s.outcomes}, s.diagnostics

    ids, _ = eligible()
    assert EPL_FIX in ids
    _changed(populated, T0 - timedelta(minutes=30), T0 + 3 * 24 * H + 2 * H)
    ids, diag = eligible()
    assert EPL_FIX not in ids and diag["exclusions"]["observed_before_fixture_change"] >= 1


from .test_app import populated  # noqa: E402,F401  (fixture)
