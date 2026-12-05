"""Phase 8 identity correction on real PostgreSQL (register P8-IDENT).

The Your View service applies the shared matchup rule (``diski9.matchup``) to account
views (live and rolling-round contexts), carried research views, review and
``submission_views``; Weekly Challenge editions record their fixtures' matchup markers
when written and never afterwards; editions stored without that record are handled
conservatively; historical rounds keep their identity rule.
"""

from __future__ import annotations

import dataclasses

import pytest
import sqlalchemy as sa
from rolling_helpers import confirm, keys_excluding, now_of, publish_rolling, reprice, save
from svc_helpers import principal

from diski9 import matchup
from diski9.backend.db import transaction
from diski9.backend.services import editions, snapshots
from diski9.backend.services import rounds as svc
from diski9.backend.services import your_view as yv

M1, M2 = matchup.marker("period one"), matchup.marker("period two")


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def adjusted(home=0.30, away=0.0) -> dict:
    s = yv.zero_state()
    s["manual"]["home"], s["manual"]["away"] = home, away
    return s


def edition(engine, view, cand, marks):
    """A new edition recording ``marks`` ({fixture: marker}; None = no record)."""
    return editions.publish_edition(engine, svc.SYSTEM, view.id,
                                    dataclasses.replace(cand, matchup=marks),
                                    source="development")  # fmt: skip


def with_goals(snap, fid, goals, *, teams=None):
    return dataclasses.replace(snap, fixtures=tuple(
        dataclasses.replace(f, estimated_goals=goals,
                            **({"home": teams[0], "away": teams[1]} if teams else {}))
        if f.fixture_id == fid else f for f in snap.fixtures))  # fmt: skip


def rows(engine, sql, **p):
    with transaction(engine) as conn:
        return conn.execute(sa.text(sql), p).all()


# ------------------------------------------------------------------ live account views
def test_account_view_of_another_matchup_is_kept_but_not_applied(engine):
    p = principal(engine)
    fid = 880001
    plain = f"1.1|{fid}|1.80|1.20"
    saved = yv.save_your_view(engine, p, yv.LiveContext(fid, plain), adjusted(),
                              expected_version=0)  # fmt: skip
    assert saved.status == yv.ACTIVE
    # identical numbers, but the fixture's matchup changed (a marked current context)
    other = yv.get_your_view(engine, p, yv.LiveContext(fid, matchup.with_marker(plain, M1)))
    assert other.status == yv.INCOMPATIBLE and other.state is None
    assert other.saved_goals == {"home": 2.10, "away": 1.20}  # for display only
    assert other.stored_context == plain and other.version == saved.version
    same = yv.get_your_view(engine, p, yv.LiveContext(fid, plain))
    assert same == saved  # the record is untouched


def test_explicit_resave_then_r3_within_the_corrected_matchup(engine):
    p = principal(engine)
    fid = 880002
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.80|1.20"), adjusted(),
                      expected_version=0)  # fmt: skip
    marked = yv.LiveContext(fid, f"1.1~{M1}|{fid}|1.20|1.80")
    new = yv.save_your_view(engine, p, marked, adjusted(0.10, 0.10), expected_version=1)
    assert new.status == yv.ACTIVE and new.stored_context == marked.model_context
    later = yv.get_your_view(engine, p, yv.LiveContext(fid, f"1.1~{M1}|{fid}|1.30|1.70"))
    assert later.status == yv.PRESERVED and later.saved_goals == {"home": 1.30, "away": 1.90}
    assert (
        yv.get_your_view(engine, p, yv.LiveContext(fid, f"mi1.1:abc~{M1}|{fid}|1.30|1.70")).status
        == yv.PRESERVED
    )  # State A to B, same period
    back = yv.get_your_view(engine, p, yv.LiveContext(fid, f"1.1~{M2}|{fid}|1.20|1.80"))
    assert back.status == yv.INCOMPATIBLE  # a later period (e.g. a return to a pairing)


def test_ordinary_live_r3_is_unchanged_for_unchanged_fixtures(engine):
    p = principal(engine)
    fid = 880003
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.80|1.20"), adjusted(),
                      expected_version=0)  # fmt: skip
    got = yv.get_your_view(engine, p, yv.LiveContext(fid, f"mi1.1:abc|{fid}|1.90|1.10"))
    assert got.status == yv.PRESERVED and got.saved_goals == {"home": 2.10, "away": 1.20}


# ------------------------------------------------------------------ rolling rounds
def test_editions_record_markers_once_and_round_stamps_carry_them(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4801)
    fid = snap.fixtures[0].fixture_id
    edition(engine, view, reprice(snap, now_of(engine)), {fid: M1})
    with transaction(engine) as conn:
        sid, _ = snapshots.current_edition(conn, view.id)
        stored = snapshots.load_snapshot(conn, view.id, snapshot_id=sid)  # fingerprint-checked
        first = snapshots.load_snapshot(conn, view.id)
    assert stored.matchup == {fid: M1} and first.matchup == {}
    ctx = yv.resolved_context(engine, yv.RoundContext(view.id, fid))
    assert matchup.stamp_marker(ctx) == M1
    other = snap.fixtures[1].fixture_id
    assert matchup.stamp_marker(yv.resolved_context(engine, yv.RoundContext(view.id, other))) \
        is None  # fmt: skip


def test_round_view_follows_the_edition_period(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4802)
    fid = snap.fixtures[0].fixture_id
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)), {fid: M1})
    saved = yv.save_your_view(engine, p, ctx, adjusted(0.30), expected_version=0)
    assert matchup.stamp_marker(saved.stored_context) == M1
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (2.15, 1.20)), {fid: M1})
    assert yv.get_your_view(engine, p, ctx).status == yv.PRESERVED  # R3, same period
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)), {fid: M2})
    got = yv.get_your_view(engine, p, ctx)
    assert got.status == yv.INCOMPATIBLE and got.state is None  # identical numbers, new period


def test_carried_research_view_needs_the_edition_period(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4803)
    fid = snap.fixtures[2].fixture_id
    p = principal(engine)
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.40|1.05"), adjusted(0.5),
                      expected_version=0)  # fmt: skip
    ctx = yv.RoundContext(view.id, fid)
    assert yv.get_your_view(engine, p, ctx).origin == "research"  # carried (same period)
    edition(engine, view, reprice(snap, now_of(engine)), {fid: M1})  # the matchup changed
    got = yv.get_your_view(engine, p, ctx)
    assert got.status == yv.INCOMPATIBLE and got.origin == "research" and got.state is None
    # a research view of the new period is carried again
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1~{M1}|{fid}|1.40|1.05"),
                      adjusted(0.5), expected_version=1)  # fmt: skip
    assert yv.get_your_view(engine, p, ctx).status in (yv.ACTIVE, yv.PRESERVED)


def test_incompatible_views_never_reach_review_or_submission_views(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4804)
    keys = keys_excluding(snap)
    fid = keys[0]["fixture_id"]
    p = principal(engine)
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.40|1.05"), adjusted(0.5),
                      expected_version=0)  # fmt: skip
    edition(engine, view, reprice(snap, now_of(engine)), {fid: M1})
    d = save(engine, p, view, keys)
    confirm(engine, p, view, d)
    personal = rows(engine, "SELECT v.submission_id FROM app.submission_views v JOIN "
                            "app.submissions s ON s.id = v.submission_id WHERE s.round_id = :r "
                            "AND v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert personal == []  # the baseline (fallback) is recorded, never the other matchup's view


def test_submission_records_the_methodology_without_the_marker(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4805)
    keys = keys_excluding(snap)
    fid = keys[0]["fixture_id"]
    p = principal(engine)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)), {fid: M1})
    yv.save_your_view(engine, p, yv.RoundContext(view.id, fid), adjusted(0.30),
                      expected_version=0)  # fmt: skip
    d = save(engine, p, view, keys)
    confirm(engine, p, view, d)
    (rec,) = rows(engine, "SELECT v.methodology, v.original_baseline_identity, v.saved_goals_home "
                          "FROM app.submission_views v JOIN app.submissions s ON "
                          "s.id = v.submission_id WHERE s.round_id = :r AND "
                          "v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert rec[0] == view.model_version.removeprefix("goal-model-")  # never conflated
    assert matchup.stamp_marker(rec[1]["stamp"]) == M1 and rec[2] == 2.10


# ------------------------------------------------------------------ editions without a record
def test_unrecorded_editions_rely_on_the_rounds_own_evidence(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4806)
    fid = snap.fixtures[0].fixture_id
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)), None)
    yv.save_your_view(engine, p, ctx, adjusted(0.30), expected_version=0)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (2.15, 1.20)), None)
    assert yv.get_your_view(engine, p, ctx).status == yv.PRESERVED  # same recorded teams
    f = snap.fixture(fid)
    swapped = with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20), teams=(f.away, f.home))
    edition(engine, view, swapped, None)
    got = yv.get_your_view(engine, p, ctx)
    assert got.status == yv.INCOMPATIBLE  # the round's editions disagree on the teams


def test_unrecorded_editions_never_carry_research_views(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4807)
    fid = snap.fixtures[2].fixture_id
    p = principal(engine)
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.40|1.05"), adjusted(0.5),
                      expected_version=0)  # fmt: skip
    edition(engine, view, reprice(snap, now_of(engine)), None)
    got = yv.get_your_view(engine, p, yv.RoundContext(view.id, fid))
    assert got.status == yv.INCOMPATIBLE and got.origin == "research"


def test_stored_editions_and_historical_rounds_are_never_rewritten(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4808)
    fid = snap.fixtures[0].fixture_id
    edition(engine, view, reprice(snap, now_of(engine)), None)
    before = rows(engine, "SELECT id, fingerprint, feasibility FROM app.round_snapshots "
                          "WHERE round_id = :r ORDER BY id", r=view.id)  # fmt: skip
    edition(engine, view, reprice(snap, now_of(engine)), {fid: M1})
    after = rows(engine, "SELECT id, fingerprint, feasibility FROM app.round_snapshots "
                         "WHERE round_id = :r ORDER BY id", r=view.id)  # fmt: skip
    assert after[: len(before)] == before  # earlier editions unchanged
    assert "matchup_markers" not in before[-1][2] and after[-1][2]["matchup_markers"] == {
        str(fid): M1}  # fmt: skip
