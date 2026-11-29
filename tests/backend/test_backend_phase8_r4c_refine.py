"""Phase 8 R4-C refinement verification (record §15.35): the fixed weekly windows, the
research and competitive counts on internally consistent synthetic data, edition
consistency of the rolling view, and incremental draft repair after a bucket change.
Real PostgreSQL where the services are involved; pure where the rules are."""

from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from pg_helpers import unique
from rolling_helpers import keys_excluding, now_of, publish_rolling, reprice, rolling_schedule
from svc_helpers import principal, publish_dev
from test_backend_phase8_r4c import _edition, _keys, _service

from diski9.app.challenge import callbacks, home, pages, persist, rolling_ui
from diski9.app.challenge import state as st
from diski9.backend.devdata import dev_snapshot
from diski9.backend.services import drafts, editions, entries, rolling
from diski9.backend.services import review as review_svc
from diski9.backend.services import rounds as svc
from diski9.challenge.structured import assess_outcome, selection_blocks

SAST = ZoneInfo("Africa/Johannesburg")


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def sast(y, m, d, hh=0, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=SAST)


# ------------------------------------------------------------------ 3. fixed windows
def test_the_approved_weekly_windows_deadline_and_cutoff():
    # the schedule v4 rules, as the scheduler resolves them for ISO week 49 of 2026
    start, end = svc.weekly_window(rolling.ROLLING_WINDOW_RULE, 2026, 49)
    assert (start, end) == (sast(2026, 12, 4), sast(2026, 12, 7))  # Fri 00:00 - Mon 00:00
    close = rolling.entry_close(rolling.ROLLING_PUBLISH_RULE, start)
    assert close == sast(2026, 12, 6, 14)  # Sunday 14:00 SAST
    # research week: Monday 00:00 to the next Monday 00:00 SAST, end excluded; the
    # competitive window ends with it, so competition fixtures are always researchable
    friday = sast(2026, 12, 4, 9)
    assert home.research_week(friday) == (sast(2026, 11, 30), sast(2026, 12, 7))
    assert home.research_week(friday)[1] == end and home.research_week(friday)[0] < start
    assert home.in_research_week(sast(2026, 12, 6, 23, 59, 59), friday)
    assert not home.in_research_week(sast(2026, 12, 7), friday)  # the endpoint is excluded
    assert home.research_week(sast(2026, 12, 7)) == (sast(2026, 12, 7), sast(2026, 12, 14))
    # fixture cutoff: 15 minutes before kickoff, exactly
    kick = sast(2026, 12, 5, 15)
    assert rolling.fixture_cutoff(kick, rolling.ROLLING_FIXTURE_CUTOFF_MINUTES) == \
        sast(2026, 12, 5, 14, 45)  # fmt: skip
    k = {1: kick}
    assert rolling.closed_fixtures(k, [1], sast(2026, 12, 5, 14, 44, 59), 15) == []
    assert rolling.closed_fixtures(k, [1], sast(2026, 12, 5, 14, 45), 15) == [1]


def test_a_rolling_round_on_the_approved_window(engine, op):
    """End to end on the services: next weekend's real window, the Sunday 14:00 close,
    publication refusing a fixture at the exclusive window end, and Home's fixture
    dates. (The R4-C screenshots' Saturday-Tuesday window came from the development
    helper, which builds a window around its synthetic kickoffs.)"""
    now = now_of(engine)
    loc = now.astimezone(SAST)
    iso = (loc + timedelta(days=7)).isocalendar()
    start, end = svc.weekly_window(rolling.ROLLING_WINDOW_RULE, iso.year, iso.week)
    close = rolling.entry_close(rolling.ROLLING_PUBLISH_RULE, start)
    # the helper writes the close as a UTC time of day: give it the same instant in UTC
    code = rolling_schedule(engine, close_at=close.astimezone(ZoneInfo("UTC")))
    rcode = unique("dev-r4cw")
    import sqlalchemy as sa

    from diski9.backend.db import transaction
    from diski9.backend.db.schema import round_schedules
    from diski9.challenge.config import get_config

    with transaction(engine) as conn:
        cfg = conn.execute(sa.select(round_schedules.c.config_version)
                           .where(round_schedules.c.code == code)).scalar_one()  # fmt: skip
    snap = dev_snapshot(
        rcode,
        now,
        start + timedelta(hours=13),
        seed=4701,
        spacing=timedelta(hours=2, minutes=30),
        config=get_config(cfg),
    )
    assert all(start <= f.kickoff < end for f in snap.fixtures)
    v = svc.create_round(engine, op, code=rcode, window_start=start, window_end=end,
                         schedule_code=code, development=True)  # fmt: skip
    # a fixture at the window end (exclusive) is refused at publication
    late = dataclasses.replace(snap.fixtures[-1], kickoff=end)
    bad = dataclasses.replace(snap, fixtures=(*snap.fixtures[:-1], late))
    with pytest.raises(Exception, match="outside the round window"):
        svc.publish_round(engine, op, v.id, bad, source="development")
    view = svc.publish_round(engine, op, v.id, snap, source="development")
    assert view.window_start_at == start and view.window_end_at == end
    assert view.deadline_at == close and close.astimezone(SAST).strftime("%a %H:%M") == "Sun 14:00"
    assert rolling.is_rolling(view.rules_version)
    text = home._window_text(lambda dt, f: dt.astimezone(SAST).strftime(f),
                             (view.window_start_at, view.window_end_at))  # fmt: skip
    assert text.startswith("Fri") and text.split("– ")[1].startswith("Sun")
    rv = rolling_ui.context(_service(engine, view.id))
    assert rv.buffer == 15 and rv.cutoff(snap.fixtures[0].fixture_id) == \
        snap.fixtures[0].kickoff - timedelta(minutes=15)  # fmt: skip


# ------------------------------------------------------------------ 2. counts
def _weekend(as_of, first, seed=4702):
    """A representative weekend: 20 domestic fixtures Friday 13:00 to Sunday 12:30 SAST,
    inside the Friday-Monday window of the research week."""
    return dev_snapshot("dev-r4c-week", as_of, first, seed=seed, fixtures=20,
                        spacing=timedelta(hours=2, minutes=30))  # fmt: skip


def test_research_and_competitive_counts_on_consistent_data():
    first = sast(2026, 12, 4, 13)
    friday = sast(2026, 12, 4, 9)
    snap = _weekend(friday - timedelta(minutes=5), first)
    week = home.research_week(friday)
    assert all(week[0] <= f.kickoff < week[1] for f in snap.fixtures)
    # the research data: every competitive fixture, two research-only weekend fixtures
    # (a Saturday European fixture, a Sunday cup tie), one already played this week and
    # one next week (both out of this week's upcoming research)
    extra = {9101: sast(2026, 12, 5, 21), 9102: sast(2026, 12, 6, 16),
             9103: sast(2026, 12, 2, 20), 9104: sast(2026, 12, 8, 20)}  # fmt: skip
    rows = [
        {"fixture": {"id": f.fixture_id, "kickoff": f.kickoff.isoformat()}} for f in snap.fixtures
    ]
    rows += [{"fixture": {"id": i, "kickoff": k.isoformat()}} for i, k in extra.items()]
    data = SimpleNamespace(filtered=lambda *a: rows)

    def competitive(s, now):
        av = editions.availability(s, s.config, now, 15)
        usable, _ = editions.usable_outcomes(s, s.config, now, 15)
        return av, {o.fixture_id for o in usable}

    av, comp = competitive(snap, friday)
    learn = pages.week_fixture_count(data, friday, snap)
    assert learn == 22  # 20 competitive + 2 research-only; never the past or next week
    assert comp <= {f.fixture_id for f in snap.fixtures} and av.usable_fixtures <= learn
    # Saturday 12:00: started matches leave research; matches within 15 minutes of
    # kickoff leave competition first (the latest edition, priced at 11:55)
    saturday = sast(2026, 12, 5, 12)
    later = _weekend(saturday - timedelta(minutes=5), first)
    av2, comp2 = competitive(later, saturday)
    started = {f.fixture_id for f in later.fixtures if f.kickoff <= saturday}
    assert pages.week_fixture_count(data, saturday, later) == 22 - len(started)
    assert not comp2 & started and av2.usable_fixtures <= 22 - len(started)
    # a published fixture a later edition no longer prices is still counted for research
    gone = later.fixtures[-1]
    dropped = dataclasses.replace(later, fixtures=later.fixtures[:-1], outcomes=tuple(
        o for o in later.outcomes if o.fixture_id != gone.fixture_id))  # fmt: skip
    data_without = SimpleNamespace(filtered=lambda *a: [
        r for r in rows if r["fixture"]["id"] != gone.fixture_id])  # fmt: skip
    assert pages.week_fixture_count(data_without, saturday, dropped, later.fixtures) == \
        22 - len(started)  # fmt: skip


# ------------------------------------------------------------------ 4. edition consistency
def test_a_newer_edition_or_a_failed_read_never_means_historical(engine, op, monkeypatch):
    view, snap, _ = publish_rolling(engine, op, seed=4703)
    keys = _keys(keys_excluding(snap))
    service = _service(engine, view.id)
    assert rolling_ui.context(service, snap) is not None
    o = snap.outcome(st.parse_key(keys[0]))
    _edition(engine, view, snap, changes={o.key: 0.5 if o.market_probability < 0.5 else 0.4})
    service.backend.refresh()
    newer = rolling_ui.context(service)
    assert newer.snap.fingerprint != snap.fingerprint
    # the caller's older edition: still the rolling rules, on that edition
    rv = rolling_ui.context(service, snap)
    assert rv is not None and rv.snap is snap
    # a draft migrated against an edition while the backend already holds a newer one is
    # kept (never the historical removal)
    meta = {k: {"odds": "1.01", "p": "0.0", "label": k} for k in keys}
    kept, notes = st.migrate_draft(service, {"selections": keys, "meta": meta}, newer.snap)
    assert kept == keys and notes and all(n["kept"] for n in notes)
    # the extras cannot be read: degraded display, still rolling
    monkeypatch.setattr(service.backend, "round_extras",
                        lambda v: (_ for _ in ()).throw(RuntimeError("db")))  # fmt: skip
    rv = rolling_ui.context(service, newer.snap)
    assert rv is not None and rv.buffer == rolling.ROLLING_FIXTURE_CUTOFF_MINUTES
    assert rv.universe is newer.snap
    # the published pair cannot be read any more: the snapshot's own round is remembered
    monkeypatch.setattr(service.backend, "published", lambda: None)
    assert rolling_ui.context(service, newer.snap) is not None
    kept, _ = st.migrate_draft(service, {"selections": keys, "meta": meta}, newer.snap)
    assert kept == keys


def test_historical_rounds_never_take_the_rolling_path(engine, op):
    v, snap = publish_dev(engine, op, deadline_in=timedelta(hours=3), seed=4704)
    service = _service(engine, v.id)
    assert rolling_ui.context(service) is None and rolling_ui.context(service, snap) is None
    # its remembered record says historical too, after a failed read
    service.backend.published()
    service.backend.published = lambda: None
    assert rolling_ui.context(service, snap) is None


# ------------------------------------------------------------------ 5. draft repair
def _p_in(cfg, bucket, avoid):
    """A market probability in ``bucket`` (eligible), away from ``avoid``."""
    for i in range(5, 96):
        p = i / 100
        if cfg.classify(p) == bucket and abs(p - avoid) > 0.02:
            return p
    raise AssertionError(bucket)


def test_a_returning_selection_in_another_bucket_can_be_repaired_step_by_step(
        engine, op, monkeypatch):  # fmt: skip
    p = principal(engine)
    monkeypatch.setattr(persist, "participant", lambda service: p)
    monkeypatch.setattr(persist, "_owner", lambda: "owner-r4c-refine")
    view, snap, _ = publish_rolling(engine, op, seed=4705)
    cfg = snap.config
    keys = keys_excluding(snap)
    sel = [snap.outcome((k["fixture_id"], k["market"], k["outcome"])) for k in keys]
    d = drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    # X: a Foundation pick, temporarily unavailable (its match not offered) ...
    x = next(o for o in sel if cfg.classify(o.market_probability) == cfg.bucket_codes[0])
    _edition(engine, view, snap, drop={x.fixture_id})
    # ... then offered again in the Balanced bucket (the latest market price decides)
    bal = cfg.bucket_codes[1]
    new_p = _p_in(cfg, bal, x.market_probability)
    e3 = reprice(snap, now_of(engine), changes={x.key: new_p})
    assert assess_outcome(next(o for o in e3.outcomes if o.key == x.key), e3.snapshot_at,
                          cfg).eligible  # fmt: skip
    editions.publish_edition(engine, svc.SYSTEM, view.id, e3, source="development")
    service = _service(engine, view.id)
    s = persist.hydrate(service, {})
    xk = f"{x.fixture_id}|{x.market}|{x.outcome}"
    assert xk in s["selections"] and len(s["selections"]) == 9  # kept, not reclassified away
    latest = rolling_ui.context(service).snap
    assert cfg.classify(latest.outcome(x.key).market_probability) == bal  # market decides
    assert service.evaluate(latest, s["selections"]) is None  # not a valid 4/3/2 now
    tracker = str(pages.tracker_view(service, latest, s["selections"], False, {}, {},
                                     s["meta"]))  # fmt: skip
    assert "B 4/3" in tracker  # the over-full bucket is shown; nothing reclassified
    # step 1: remove an unrelated Challenger pick - saved (formerly refused as a whole)
    chal = cfg.bucket_codes[2]
    c1 = next(o for o in sel if cfg.classify(o.market_probability) == chal)
    s1, flash = callbacks.account_action(service, s, "remove", f"{c1.fixture_id}|{c1.market}|"
                                         f"{c1.outcome}")  # fmt: skip
    assert flash is None and not s1["acct"].get("dirty"), flash
    assert xk in [f"{k['fixture_id']}|{k['market']}|{k['outcome']}"
                  for k in drafts.get_draft(engine, p, view.id).selections]  # fmt: skip
    # step 2: remove another Balanced pick (the bucket X now belongs to)
    b1 = next(o for o in sel if o.key != x.key and cfg.classify(
        latest.outcome(o.key).market_probability) == bal)  # fmt: skip
    s2, flash = callbacks.account_action(
        service, s1, "remove", f"{b1.fixture_id}|{b1.market}|{b1.outcome}"
    )
    assert flash is None and not s2["acct"].get("dirty"), flash
    # step 3: pick a Foundation and a Challenger outcome on unused matches - complete
    s3 = s2
    for bucket in (cfg.bucket_codes[0], chal):
        chosen = service.outcomes_for(latest, s3["selections"])
        blocks = selection_blocks(chosen, latest.outcomes, latest.snapshot_at, cfg)
        used = {o.fixture_id for o in chosen}
        o = next(o for o in latest.outcomes if o.fixture_id not in used and blocks.get(o.key)
                 is None and cfg.classify(o.market_probability) == bucket)  # fmt: skip
        s3, flash = callbacks.account_action(service, s3, "pick", f"{o.fixture_id}|{o.market}|"
                                             f"{o.outcome}")  # fmt: skip
        assert flash is None and not s3["acct"].get("dirty"), flash
    assert xk in s3["selections"] and service.evaluate(latest, s3["selections"]) is not None
    rev = review_svc.review_portfolio(engine, p, view.id)
    assert rev.ready
    s3 = persist.hydrate(service, s3)
    done, flash = persist.confirm(service, s3, reviewed=list(rev.digests))
    assert flash["kind"] == "ok", flash
    assert entries.get_entry(engine, p, view.id).state == "confirmed"
    assert d.version >= 1
