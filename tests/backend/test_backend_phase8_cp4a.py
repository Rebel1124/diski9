"""Phase 8 CP4A (record §15.67) on real PostgreSQL: a match kicking off 8 h 05 min after
the entry close - Sunday 14:00 -> 22:05 SAST - through the real services in compressed
time (the R5 simulated-week approach; the literal Sunday 6 Dec dates, the window and pool
membership are in ``tests/test_phase8_cp4a.py``).

Publication stores the settlement cutoff from the latest kick-off (close + 8 h 05 min +
24 h, i.e. Monday 22:05); an entry holding the late match is locked at the close; before
its result the late leg stays pending (no void, no early completion); a result recorded
after midnight but before the cutoff settles it; finalisation is refused until the
correction window has passed and allowed at its end. No provider request."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest
import sqlalchemy as sa
from rolling_helpers import confirm, keys_excluding, now_of, publish_rolling, save
from svc_helpers import principal, wait_until
from test_backend_phase8_r5_week import WINS

from diski9.backend.db import transaction
from diski9.backend.db.schema import entry_settlements
from diski9.backend.services import corrections as co
from diski9.backend.services import results as rs
from diski9.backend.services import rounds as svc
from diski9.backend.services import settlement as stl

LATE_AFTER_CLOSE = timedelta(hours=8, minutes=5)  # Sunday 14:00 close -> 22:05 kick-off


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def _latest_settlement(engine, entry_id):
    with transaction(engine) as conn:
        return conn.execute(
            sa.select(entry_settlements).where(entry_settlements.c.entry_id == entry_id)
            .order_by(entry_settlements.c.revision.desc()).limit(1)
        ).one()  # fmt: skip


def test_late_sunday_match_settles_and_finalises_on_the_rolling_rules(engine, op):
    close = (now_of(engine) + timedelta(seconds=8)).replace(microsecond=0)
    late_kick = close + LATE_AFTER_CLOSE

    def late_sunday(s):
        """Every match after the close, the last one 8 h 05 min after it."""
        n = len(s.fixtures)
        step = timedelta(minutes=20)
        return dataclasses.replace(s, fixtures=tuple(
            dataclasses.replace(f, kickoff=late_kick - (n - 1 - i) * step)
            for i, f in enumerate(s.fixtures)))  # fmt: skip

    view, snap, _ = publish_rolling(engine, op, close_at=close, seed=8401, transform=late_sunday)
    late = max(snap.fixtures, key=lambda f: f.kickoff)
    assert late.kickoff == late_kick and view.deadline_at == close
    # an entry holding the late match (its outcomes considered first)
    first = [o for o in snap.outcomes if o.fixture_id == late.fixture_id]
    rest = [o for o in snap.outcomes if o.fixture_id != late.fixture_id]
    keys = keys_excluding(dataclasses.replace(snap, outcomes=(*first, *rest)))
    assert late.fixture_id in {k["fixture_id"] for k in keys}
    p = principal(engine)
    entry = confirm(engine, p, view, save(engine, p, view, keys))
    # the close: the round locks with the entry
    wait_until(engine, close + timedelta(milliseconds=200))
    assert svc.lock_round(engine, svc.SYSTEM, view.id).locked_entries == 1
    with transaction(engine) as conn:
        r = conn.execute(sa.text("SELECT * FROM app.rounds WHERE id = :r"), {"r": view.id}).one()
    # the publication rule: the later of the latest kick-off and the close, plus 24 h
    assert r.settle_cutoff_at == late_kick + timedelta(hours=24)  # "Monday 22:05"
    assert r.settle_cutoff_at > close + timedelta(hours=24)
    # results for every other match; the late match has not finished yet
    rs.set_result_mode(engine, op, view.id, "synthetic")
    kick = {f.fixture_id: f.kickoff for f in snap.fixtures}
    score = {}
    for i, fid in enumerate(sorted({k["fixture_id"] for k in keys})):
        score[fid] = ((1, 0), (2, 2), (0, 1), (3, 1), (0, 0))[i % 5]
        if fid == late.fixture_id:
            continue
        rs.record_synthetic_observation(engine, op, view.id, fid,
                                        observed_at=kick[fid] + timedelta(hours=2),
                                        status="FT", kickoff_at=kick[fid],
                                        ft_home=score[fid][0], ft_away=score[fid][1])  # fmt: skip
    # "Monday 01:05": before the cutoff the late leg is pending, never void or settled
    early = late_kick + timedelta(hours=3)
    stl.settle_round(engine, op, view.id, as_of=early)
    row = _latest_settlement(engine, entry.entry_id)
    legs = {(leg["fixture_id"], leg["outcome"]): leg for leg in row.legs["legs"]}
    late_legs = [leg for (fid, _), leg in legs.items() if fid == late.fixture_id]
    assert late_legs and all(leg["verdict"] == "pending" for leg in late_legs), late_legs
    assert not row.complete
    # the late result, received after midnight ("Monday 00:05") and before the cutoff
    rs.record_synthetic_observation(engine, op, view.id, late.fixture_id,
                                    observed_at=late_kick + timedelta(hours=2), status="FT",
                                    kickoff_at=late_kick, ft_home=score[late.fixture_id][0],
                                    ft_away=score[late.fixture_id][1])  # fmt: skip
    result = stl.settle_round(engine, op, view.id, as_of=r.settle_cutoff_at)
    assert result.open_blocking_alerts == 0, result
    row = _latest_settlement(engine, entry.entry_id)
    assert row.complete and len(row.legs["legs"]) == 9
    for leg in row.legs["legs"]:
        hh, aa = score[leg["fixture_id"]]
        assert leg["verdict"] == ("won" if WINS[leg["outcome"]](hh, aa) else "lost"), leg
    # finalisation: refused within the correction window, allowed at its end
    with transaction(engine) as conn:
        r = conn.execute(sa.text("SELECT * FROM app.rounds WHERE id = :r"), {"r": view.id}).one()
        earliest = stl.earliest_finalisation(conn, r)
    assert earliest >= r.settle_cutoff_at + timedelta(hours=r.correction_window_hours)
    refused = co.finalise_round(engine, op, view.id, as_of=earliest - timedelta(seconds=1))
    assert not refused.finalised and "correction window" in refused.reason
    assert co.finalise_round(engine, op, view.id, as_of=earliest).finalised
