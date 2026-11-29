"""Phase 8 R5: the simulated weekly lifecycle (record §15.39), replacing the CP3A-5
historical-round journey as the integrated end-to-end verification.

1. The calendar of a representative week (ISO week 49 of 2026) on internally
   consistent synthetic fixtures: research Monday-Monday, Friday publication, the
   Friday-Monday competitive window, rolling price editions until the Sunday 14:00
   close, per-fixture cutoffs, matches after the close, the settlement cutoff and the
   earliest finalisation.
2. The same lifecycle on real PostgreSQL through the real services, in compressed
   time: research saved before the round exists (a Your View; its row precedes the
   round's publication), Friday publication (one member
   unpriced, one match already inside its cutoff), weekend editions (the member
   priced, a price moving), construction with the tracker reconciled with the
   Analyser, review, a refused confirmation after a change, final submission, a later
   edition that never changes it, the close (drafts refused, the round locked),
   settlement on declared result times, provisional privacy, the correction window
   and finalisation. Settlement is reconciled with an independent payout calculation.

No provider request; no Supabase Auth server (the participant is a real database
principal; sign-in itself is covered elsewhere)."""

from __future__ import annotations

import dataclasses
import math
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from rolling_helpers import bump, keys_excluding, publish_rolling, save
from svc_helpers import principal, wait_until
from test_backend_phase8_r4c import _edition, _keys, _service
from test_backend_phase8_r4d import _analyser, _gauge, _tracker

from diski9.app.challenge import callbacks, home, persist, rolling_ui
from diski9.app.challenge import components as c
from diski9.app.challenge import state as st
from diski9.app.challenge.service import key_str
from diski9.backend.db import transaction
from diski9.backend.db.schema import entry_settlements
from diski9.backend.devdata import dev_snapshot
from diski9.backend.jobs.refresh import competitive_slots
from diski9.backend.services import corrections as co
from diski9.backend.services import drafts, entries, rolling
from diski9.backend.services import leaderboards as lb
from diski9.backend.services import participant_results as pr
from diski9.backend.services import results as rs
from diski9.backend.services import review as review_svc
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as stl
from diski9.backend.services import your_view as yv
from diski9.backend.services.common import RoundClosed, ServiceError
from diski9.challenge import analysis as pa
from diski9.challenge.config import get_config
from diski9.challenge.structured import Precision, _payout

SAST = ZoneInfo("Africa/Johannesburg")


def sast(y, m, d, hh=0, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=SAST)


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


# ------------------------------------------------------------------ 1. the calendar
def test_representative_week_calendar():
    start, end = svc.weekly_window(rolling.ROLLING_WINDOW_RULE, 2026, 49)
    close = rolling.entry_close(rolling.ROLLING_PUBLISH_RULE, start)
    monday, friday = sast(2026, 11, 30), sast(2026, 12, 4)
    assert (start, end, close) == (friday, sast(2026, 12, 7), sast(2026, 12, 6, 14))
    # synthetic fixtures as a real weekend has them: Friday evening to Sunday evening
    kickoffs = [sast(2026, 12, 4, 21), *(sast(2026, 12, 5, h) for h in (13, 15, 15, 17, 19)),
                *(sast(2026, 12, 6, h, m) for h, m in ((13, 0), (15, 30), (17, 30)))]  # fmt: skip
    first = kickoffs[0] - timedelta(hours=1)
    snap = dev_snapshot("dev-week-49", friday + timedelta(hours=9), first, seed=5201,
                        config=get_config("a3-432-v1"), fixtures=20,
                        spacing=(kickoffs[-1] - first) / 19)  # fmt: skip
    # Monday-Thursday: research only; every competitive fixture is researchable all week
    for day in range(4):
        now = monday + timedelta(days=day, hours=10)
        assert home.research_week(now) == (monday, end)
        assert all(home.in_research_week(f.kickoff, now) for f in snap.fixtures)
    assert all(start <= f.kickoff < end for f in snap.fixtures)
    # weekend editions: 19 sweeps from Friday morning, the last before the close
    slots = competitive_slots(start, close)
    assert len(slots) == 19 and slots[0].at > start and slots[-1].at < close
    # each match closes 15 minutes before its own kick-off; some kick off after the close
    after = [f for f in snap.fixtures if f.kickoff > close]
    assert after and any(f.kickoff < close for f in snap.fixtures)
    for f in snap.fixtures:
        cut = rolling.fixture_cutoff(f.kickoff, rolling.ROLLING_FIXTURE_CUTOFF_MINUTES)
        assert f.kickoff - cut == timedelta(minutes=15)
    # settlement cutoff: the latest kick-off + 24 h; finalisation no earlier than + 24 h
    latest = max(f.kickoff for f in snap.fixtures)
    cutoff = rolling.settle_cutoff(latest, close, rolling.ROLLING_SETTLE_CUTOFF_HOURS)
    assert cutoff == latest + timedelta(hours=24) and cutoff > end
    assert cutoff + timedelta(hours=24) > end + timedelta(days=1)  # into the next week


# ------------------------------------------------------------------ 2. the lifecycle
SCORES = ((1, 0), (2, 2), (0, 1), (3, 1), (0, 0))
WINS = {"HOME": lambda h, a: h > a, "DRAW": lambda h, a: h == a, "AWAY": lambda h, a: h < a,
        "BTTS_YES": lambda h, a: h > 0 and a > 0, "BTTS_NO": lambda h, a: not (h > 0 and a > 0),
        "OVER_2_5": lambda h, a: h + a > 2, "UNDER_2_5": lambda h, a: h + a < 3}  # fmt: skip


def test_simulated_week_from_research_to_finalisation(engine, op, monkeypatch):
    p = principal(engine)  # the participant (signed in)
    other = principal(engine)  # a participant who never submits
    monkeypatch.setattr(persist, "participant", lambda service: p)
    monkeypatch.setattr(persist, "_owner", lambda: "owner-r5-week")
    full = {}

    def friday(s):
        """Called by ``publish_rolling`` with the prepared data **before** the round is
        created: Tuesday research happens here, then Friday's published data has one
        universe member not yet priced."""
        full["snap"] = s
        with transaction(engine) as conn:  # no round yet: research only
            assert conn.execute(sa.text("SELECT count(*) FROM app.rounds WHERE code = :c"),
                                {"c": s.round_id}).scalar_one() == 0  # fmt: skip
        f = next(f for f in s.fixtures[1:] if f.estimated_goals is not None)
        h, a = (round(x, 2) for x in f.estimated_goals)
        # the live Match Lab's baseline is the Goal Model estimate the research page showed
        live = yv.LiveContext(f.fixture_id, f"1.1|{f.fixture_id}|{h:.2f}|{a:.2f}")
        state = yv.zero_state()
        state["manual"]["home"] = 0.40
        full["researched"] = f
        full["research"] = yv.save_your_view(engine, p, live, state, expected_version=0)
        late = s.fixtures[-1].fixture_id
        return dataclasses.replace(s, outcomes=tuple(o for o in s.outcomes
                                                     if o.fixture_id != late))  # fmt: skip

    # -------- Tuesday research (inside ``friday``, before publication), then Friday
    view, snap, close = publish_rolling(engine, op, seed=5202, close_in=timedelta(seconds=25),
                                        first_kickoff_in=timedelta(minutes=10),
                                        transform=friday)  # fmt: skip
    researched, research = full["researched"], full["research"]
    with transaction(engine) as conn:
        saved_at = conn.execute(sa.text(
            "SELECT updated_at FROM app.your_view_adjustments WHERE user_id = :u AND "
            "fixture_id = :f AND snapshot_id IS NULL"),
            {"u": p.user_id, "f": researched.fixture_id}).scalar_one()  # fmt: skip
        published_at = conn.execute(sa.text("SELECT published_at FROM app.rounds WHERE id = :r"),
                                    {"r": view.id}).scalar_one()  # fmt: skip
    assert saved_at < published_at  # research genuinely preceded publication
    # -------- Friday publication: the research view carries into the round, unchanged
    carried = yv.get_your_view(engine, p, yv.RoundContext(view.id, researched.fixture_id))
    assert carried.origin == "research" and carried.saved_goals == research.saved_goals
    service = _service(engine, view.id)
    rv = rolling_ui.context(service)
    late = full["snap"].fixtures[-1]
    first = snap.fixtures[0]
    assert rv.view.deadline_at == close and rv.closed(first.fixture_id)  # inside its cutoff
    assert late in rv.ineligible_fixtures()  # member, not yet priced
    o_first = next(o for o in snap.outcomes if o.fixture_id == first.fixture_id)
    s, flash = callbacks.apply_action(service, {}, "pick", key_str(o_first.key))
    assert not s.get("selections") and "closed" in flash["text"]
    # -------- Saturday sweep: the member is priced, a price moves (edition 2)
    o_move = next(o for o in snap.outcomes if o.fixture_id not in (first.fixture_id,))
    cfg = snap.config
    p2 = bump(o_move.market_probability, 0.01)
    assert cfg.classify(p2) == cfg.classify(o_move.market_probability)
    _edition(engine, view, dataclasses.replace(snap, outcomes=full["snap"].outcomes),
             changes={o_move.key: p2})  # fmt: skip
    service.backend.refresh()
    e2 = rolling_ui.context(service).snap
    assert any(o.fixture_id == late.fixture_id for o in e2.outcomes)
    # -------- construction: nine predictions (the newly priced match among them)
    keys = keys_excluding(e2, exclude={first.fixture_id})
    if not any(k["fixture_id"] == late.fixture_id for k in keys):
        lo = next(o for o in e2.outcomes if o.fixture_id == late.fixture_id)
        swap = next(k for k in keys if cfg.classify(e2.outcome(
            (k["fixture_id"], k["market"], k["outcome"])).market_probability) ==
            cfg.classify(lo.market_probability))  # fmt: skip
        keys[keys.index(swap)] = {"fixture_id": lo.fixture_id, "market": str(lo.market),
                                  "outcome": str(lo.outcome)}  # fmt: skip
    ks = _keys(keys)
    save(engine, p, view, keys)
    save(engine, other, view, keys)  # a draft only
    s = persist.hydrate(service, {})
    assert s["selections"] == ks
    for source in ("market", "model"):
        value, _ = _gauge(_tracker(service, e2, ks, source))
        port = service.portfolio(e2, ks)
        ev = pa.evaluate_with(port, pa.probability_for(source, None, None)) \
            if pa.available(port, source) else None  # fmt: skip
        if ev is None:
            assert value == "—"
        else:
            assert value == c.pct(ev.p_recover, 1) and value in _analyser(service, e2, ks, source)
    # -------- review; a later sweep moves a reviewed price; refused, then submitted
    seen = list(review_svc.review_portfolio(engine, p, view.id).digests)
    o3 = e2.outcome(st.parse_key(ks[2]))
    p3 = bump(o3.market_probability, 0.01)
    assert cfg.classify(p3) == cfg.classify(o3.market_probability)
    _edition(engine, view, e2, changes={o3.key: p3})
    service.backend.refresh()
    s = persist.hydrate(service, s)
    refused, flash = persist.confirm(service, s, reviewed=seen)
    assert flash["kind"] == "warn" and "Affected:" in flash["text"]
    assert entries.get_entry(engine, p, view.id).version == 0
    again = list(review_svc.review_portfolio(engine, p, view.id).digests)
    done, flash = persist.confirm(service, refused, reviewed=again)
    assert flash["kind"] == "ok" and done["submitted"]["rolling"]
    entry = entries.get_entry(engine, p, view.id)
    before = [dict(x) for x in entry.current.selections]
    # a final submission: no withdrawal, and a later edition never changes it
    with pytest.raises(ServiceError):
        entries.withdraw_entry(engine, p, view.id, expected_entry_version=entry.version)
    e3 = rolling_ui.context(service).snap
    _edition(engine, view, e3, changes={o_move.key: bump(p2, 0.01)})
    assert [dict(x) for x in entries.get_entry(engine, p, view.id).current.selections] == before
    # -------- Sunday 14:00: the close; drafts refused, the round locked
    wait_until(engine, close + timedelta(milliseconds=200))
    with pytest.raises(RoundClosed):
        drafts.save_draft(engine, other, view.id, keys[:8], expected_version=1)
    locked = svc.lock_round(engine, svc.SYSTEM, view.id)
    assert locked.locked_entries == 1  # the draft-only participant is not entered
    # -------- results (declared receipt times) and settlement at the cutoff
    rs.set_result_mode(engine, op, view.id, "synthetic")
    with transaction(engine) as conn:
        r = conn.execute(sa.text("SELECT * FROM app.rounds WHERE id = :r"), {"r": view.id}).one()
    kick = {f.fixture_id: f.kickoff for f in full["snap"].fixtures}
    assert r.settle_cutoff_at == max(kick.values()) + timedelta(hours=24)
    score = {}
    for i, fid in enumerate(sorted({x["fixture_id"] for x in before})):
        score[fid] = SCORES[i % len(SCORES)]
        rs.record_synthetic_observation(engine, op, view.id, fid,
                                        observed_at=kick[fid] + timedelta(hours=2),
                                        status="FT", kickoff_at=kick[fid],
                                        ft_home=score[fid][0], ft_away=score[fid][1])  # fmt: skip
    result = stl.settle_round(engine, op, view.id, as_of=r.settle_cutoff_at)
    assert result.open_blocking_alerts == 0, result
    with transaction(engine) as conn:
        row = conn.execute(sa.select(entry_settlements).where(
            entry_settlements.c.entry_id == entry.entry_id)
            .order_by(entry_settlements.c.revision.desc()).limit(1)).one()  # fmt: skip
    legs = {leg["position"]: leg for leg in row.legs["legs"]}
    assert row.complete and len(legs) == 9
    # every verdict follows the declared score; gross reconciles independently
    won = {}
    for i, x in enumerate(before):
        hh, aa = score[x["fixture_id"]]
        want = "won" if WINS[x["outcome"]](hh, aa) else "lost"
        assert legs[i]["verdict"] == want, (i, x, legs[i])
        won[i] = want == "won"
    gross = Decimal(0)
    stakes = cfg.stakes
    for j, code in enumerate(cfg.bucket_codes):
        pos = [i for i, x in enumerate(before) if x["bucket"] == code]
        if all(won[i] for i in pos):
            odds = math.prod(
                (Decimal(str(before[i]["consensus_odds"])) for i in pos), start=Decimal(1)
            )
            gross += _payout(stakes[j], odds, Precision.SETTLEMENT)
    if all(won.values()):
        odds9 = math.prod((Decimal(str(x["consensus_odds"])) for x in before), start=Decimal(1))
        gross += _payout(cfg.nine_fold_credits, odds9, Precision.SETTLEMENT)
    assert row.gross == gross, (row.gross, gross)
    mine = pr.my_settlement(engine, p, view.id)
    assert len(mine.predictions) == 9
    # -------- provisional privacy, the correction window, finalisation
    lb.clear_cache()
    board = lb.weekly_board(engine, view.id, viewer=p, include_development=True)
    assert board.state == "provisional" and board.private_until_published
    assert len(board.rows) == 1 and board.rows[0].is_me
    assert lb.weekly_board(engine, view.id, include_development=True).rows == ()
    with transaction(engine) as conn:
        r = conn.execute(sa.text("SELECT * FROM app.rounds WHERE id = :r"), {"r": view.id}).one()
        earliest = stl.earliest_finalisation(conn, r)
    assert earliest >= r.settle_cutoff_at + timedelta(hours=24)
    early = co.finalise_round(engine, op, view.id, as_of=earliest - timedelta(seconds=1))
    assert not early.finalised and "correction window" in early.reason
    assert co.finalise_round(engine, op, view.id, as_of=earliest).finalised
    lb.clear_cache()
    final = lb.weekly_board(engine, view.id, include_development=True)
    assert final.state == "final" and len(final.rows) == 1
    # the submitted portfolio is still exactly what was confirmed
    assert [dict(x) for x in entries.get_entry(engine, p, view.id).current.selections] == before
