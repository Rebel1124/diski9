"""Phase 8 R2 (P8-MEMBER): the live snapshot builder keeps fixtures that have no
eligible offer yet only for rolling-entry rounds (freeze fixture membership, not
fixture eligibility); every other round is built exactly as before."""

from __future__ import annotations

from datetime import timedelta

from diski9.challenge.roundsheet import build_live_snapshot

from .factories import T0
from .test_app import EPL_FIX, data, populated  # noqa: F401  (fixtures)


def test_unpriced_fixtures_join_the_universe_only_when_asked(data):  # noqa: F811
    """The recorded store has one fixture with qualifying prices and others without:
    the default build is unchanged; ``include_unpriced`` adds the others with no
    outcomes (never market-filled), identical offers otherwise."""
    window = (T0, T0, T0 + timedelta(days=30), "W", {})
    old = build_live_snapshot(data.engine, *window)
    new = build_live_snapshot(data.engine, *window, include_unpriced=True)
    priced = {o.fixture_id for o in old.outcomes}
    assert {f.fixture_id for f in old.fixtures} == priced and priced
    unpriced = {f.fixture_id for f in new.fixtures} - priced
    assert len(unpriced) == old.diagnostics["fixtures_unpriced"] > 0
    assert [o.key for o in new.outcomes] == [o.key for o in old.outcomes]
    assert [o.market_probability for o in new.outcomes] == [
        o.market_probability for o in old.outcomes
    ]
    assert not {o.fixture_id for o in new.outcomes} & unpriced
    assert old.fingerprint == new.fingerprint  # the offer fingerprint is unchanged


def test_missing_payload_joins_rolling_universe_then_prices(data, monkeypatch):  # noqa: F811
    """Phase 8 R5 (record §15.39): a fixture with no Screener cache payload at
    publication is, for a rolling round only, a universe member without outcomes (team
    names from the store, no model, no estimated goals); a later build once the cache
    holds its payload prices it exactly as a build that always had the payload. A later
    edition never admits a fixture outside the published universe."""
    from diski9.backend.services.editions import restrict_to_universe
    from diski9.screener import cache

    window = (T0, T0, T0 + timedelta(days=30), "W", {})
    ref = build_live_snapshot(data.engine, *window, include_unpriced=True)
    dropped = ref.fixtures[0].fixture_id
    assert any(o.fixture_id == dropped for o in ref.outcomes)
    real = cache.cached
    monkeypatch.setattr(cache, "cached", lambda conn, basis: [
        r for r in real(conn, basis) if r["fixture"]["id"] != dropped])  # fmt: skip
    historical = build_live_snapshot(data.engine, *window)
    first = build_live_snapshot(data.engine, *window, include_unpriced=True)
    # historical rounds: unchanged rule (left out)
    assert dropped not in {f.fixture_id for f in historical.fixtures}
    # rolling: a member without outcomes, its teams named, no estimated goals
    fx = first.fixture(dropped)
    want = ref.fixture(dropped)
    assert (fx.home, fx.away, fx.kickoff, fx.estimated_goals) == (want.home, want.away,
                                                                 want.kickoff, None)  # fmt: skip
    assert not any(o.fixture_id == dropped for o in first.outcomes)
    assert first.diagnostics["fixtures_without_screener_payload"] == 1
    assert [o.key for o in first.outcomes] == [o.key for o in ref.outcomes
                                               if o.fixture_id != dropped]  # fmt: skip
    # the payload arrives: the next candidate prices it like the reference
    monkeypatch.setattr(cache, "cached", real)
    later = build_live_snapshot(data.engine, *window, include_unpriced=True)
    universe = {f.fixture_id for f in first.fixtures}
    edition = restrict_to_universe(later, universe, T0)
    assert [o.key for o in edition.outcomes if o.fixture_id == dropped] == [
        o.key for o in ref.outcomes if o.fixture_id == dropped]  # fmt: skip
    assert edition.fixture(dropped).estimated_goals == want.estimated_goals
    # a fixture outside the published universe never joins a later edition
    outside = restrict_to_universe(later, universe - {dropped}, T0)
    assert dropped not in {f.fixture_id for f in outside.fixtures}
    assert not any(o.fixture_id == dropped for o in outside.outcomes)
