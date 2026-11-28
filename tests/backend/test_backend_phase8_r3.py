"""Phase 8 R3: absolute Your View, research-to-competition continuity, provenance and
submission integrity on real PostgreSQL (P8-YV, P8-YV-CONT).

* a saved Your View is the participant's absolute estimated goals: preserved across
  price editions and changed Goal Model or market-implied baselines, never rebased;
* research done in the live Match Lab carries into a rolling-entry round;
* voluntary revision and reset; missing and invalid baseline contexts;
* the original provenance and the latest baseline are recorded at confirmation in
  ``submission_views``, atomically and immutably; the review fingerprint covers them;
* historical rounds keep their identity rule.
"""

from __future__ import annotations

import dataclasses

import pytest
import sqlalchemy as sa
from rolling_helpers import (
    confirm,
    keys_excluding,
    now_of,
    publish_rolling,
    reprice,
    reviewed,
    save,
)
from svc_helpers import principal, publish_dev

from diski9.backend.db import transaction
from diski9.backend.services import editions, review
from diski9.backend.services import entries as es
from diski9.backend.services import rounds as svc
from diski9.backend.services import your_view as yv
from diski9.screener import goal_model as gm


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def adjusted(home=0.30, away=0.0) -> dict:
    s = yv.zero_state()
    s["manual"]["home"] = home
    s["manual"]["away"] = away
    return s


def with_goals(snap, fid, goals):
    """A candidate edition of ``snap`` in which fixture ``fid``'s Goal Model estimated
    goals have moved (a recalculated model)."""
    return dataclasses.replace(snap, fixtures=tuple(
        dataclasses.replace(f, estimated_goals=goals) if f.fixture_id == fid else f
        for f in snap.fixtures))  # fmt: skip


def edition(engine, view, cand):
    return editions.publish_edition(engine, svc.SYSTEM, view.id, cand, source="development")


def rows(engine, sql, **p):
    with transaction(engine) as conn:
        return conn.execute(sa.text(sql), p).all()


# ------------------------------------------------------------------ absolute estimates
def test_saved_goals_equal_the_match_lab_breakdown():
    from diski9.app import lab

    st = yv.zero_state()
    st["context"]["home"], st["cats"]["squad"]["away"] = 0.25, -0.4
    st["manual"]["home"], st["manual"]["away"] = 0.35, 9.9  # away clipped at 10
    stamp = yv.parse_stamp("1.1|42|1.80|1.20")
    b = lab.breakdown({"home": 1.80, "away": 1.20}, st)
    assert yv.saved_goals(stamp, st) == {s: b[s]["final"] for s in ("home", "away")}
    assert stamp.source == yv.GOAL_MODEL and yv.parse_stamp("mi1.1:abc|42|1.00|1.00").source \
        == yv.MARKET_IMPLIED  # fmt: skip
    assert yv.parse_stamp("nonsense") is None


def test_owner_example_estimate_is_kept_across_a_new_edition(engine, op):
    """Baseline 1.80 / 1.20, the participant moves home to 2.10; a new edition's model
    says 2.15 / 1.20: their estimate stays 2.10 / 1.20, the latest baseline is shown
    separately, nothing is rebased or invalidated."""
    view, snap, _ = publish_rolling(engine, op, seed=4301)
    fid = snap.fixtures[0].fixture_id
    p = principal(engine)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)))
    ctx = yv.RoundContext(view.id, fid)
    saved = yv.save_your_view(engine, p, ctx, adjusted(0.30), expected_version=0)
    assert saved.status == yv.ACTIVE and saved.saved_goals == {"home": 2.10, "away": 1.20}
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (2.15, 1.20)))
    now = yv.get_your_view(engine, p, ctx)
    assert now.status == yv.PRESERVED and now.baseline_changed
    assert now.saved_goals == {"home": 2.10, "away": 1.20}  # not 2.45, not 2.15
    assert now.state == saved.state and now.stored_context == saved.stored_context
    assert yv.parse_stamp(now.current_context).home == 2.15
    # reading changed nothing
    assert yv.get_your_view(engine, p, ctx).version == saved.version


def test_market_implied_baseline_change_keeps_the_estimate(engine, op):
    """A fixture without an independent estimate, adjusted from its market-implied fit:
    new prices give a new fit identity and baseline; the absolute estimate is kept."""
    view, snap, _ = publish_rolling(engine, op, seed=4302)
    fid = snap.fixtures[1].fixture_id
    mk = gm.markets(1.6, 1.1)
    names = {"HOME": "home", "DRAW": "draw", "AWAY": "away", "BTTS_YES": "btts_yes",
             "BTTS_NO": "btts_no", "OVER_2_5": "over", "UNDER_2_5": "under"}  # fmt: skip

    def implied(at, lh, la):
        m = gm.markets(lh, la)
        c = reprice(snap, at, changes={o.key: m[names[str(o.outcome)]] for o in snap.outcomes
                                       if o.fixture_id == fid})  # fmt: skip
        return dataclasses.replace(
            with_goals(c, fid, None),
            outcomes=tuple(dataclasses.replace(o, model_probability=None)
                           if o.fixture_id == fid else o for o in c.outcomes))  # fmt: skip

    assert mk  # (the same prices as the CP2B.1 consistent fixture)
    edition(engine, view, implied(now_of(engine), 1.6, 1.1))
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    saved = yv.save_your_view(engine, p, ctx, adjusted(0.20, -0.10), expected_version=0)
    assert yv.parse_stamp(saved.stored_context).source == yv.MARKET_IMPLIED
    assert saved.stored_context.startswith("mi1.1:")
    edition(engine, view, implied(now_of(engine), 1.9, 1.0))
    now = yv.get_your_view(engine, p, ctx)
    assert now.status == yv.PRESERVED and now.saved_goals == saved.saved_goals
    assert now.current_context.startswith("mi1.1:") and now.current_context != saved.stored_context


# ------------------------------------------------------------------ continuity
def test_research_view_carries_into_the_rolling_round(engine, op):
    """Tuesday research in the live Match Lab is not repeated after Friday publication:
    the round context carries it (origin research), its absolute goals unchanged; a
    competition-specific revision creates the round's own row and never touches the
    research row."""
    view, snap, _ = publish_rolling(engine, op, seed=4303)
    fid = snap.fixtures[2].fixture_id
    p = principal(engine)
    live = yv.LiveContext(fid, f"1.1|{fid}|1.40|1.05")  # the live baseline on Tuesday
    research = yv.save_your_view(engine, p, live, adjusted(0.50, 0.20), expected_version=0)
    ctx = yv.RoundContext(view.id, fid)
    carried = yv.get_your_view(engine, p, ctx)
    assert carried.origin == "research" and carried.status in (yv.ACTIVE, yv.PRESERVED)
    assert carried.saved_goals == research.saved_goals == {"home": 1.90, "away": 1.25}
    assert carried.version == 0  # no round row yet
    revised = yv.save_your_view(engine, p, ctx, adjusted(0.10), expected_version=0)
    assert revised.origin == "round" and revised.status == yv.ACTIVE
    assert yv.get_your_view(engine, p, live) == research  # research untouched
    assert yv.get_your_view(engine, p, ctx).saved_goals == revised.saved_goals


def test_historical_rounds_never_carry_research_and_keep_their_identity_rule(engine, op):
    view, snap = publish_dev(engine, op, seed=4304)
    fid = snap.fixtures[0].fixture_id
    p = principal(engine)
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.40|1.05"), adjusted(),
                      expected_version=0)  # fmt: skip
    ctx = yv.RoundContext(view.id, fid)
    assert yv.get_your_view(engine, p, ctx).status == yv.NONE  # no carry
    saved = yv.save_your_view(engine, p, ctx, adjusted(), expected_version=0)
    with transaction(engine) as conn:  # an earlier stamp on the historical row
        conn.execute(sa.text("UPDATE app.your_view_adjustments SET model_context = :c "
                             "WHERE user_id = :u AND fixture_id = :f AND context_kind = 'round'"),
                     {"c": f"1.0|{fid}|9.00|9.00", "u": p.user_id, "f": fid})  # fmt: skip
    got = yv.get_your_view(engine, p, ctx)
    assert got.status == yv.INCOMPATIBLE and got.state is None and saved.version == got.version


# ------------------------------------------------------------------ revise, reset, contexts
def test_voluntary_revision_and_reset(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4305)
    fid = snap.fixtures[0].fixture_id
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.50, 1.00)))
    s1 = yv.save_your_view(engine, p, ctx, adjusted(0.40), expected_version=0)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.70, 1.00)))
    kept = yv.get_your_view(engine, p, ctx)
    assert kept.status == yv.PRESERVED and kept.saved_goals["home"] == 1.90
    # an explicit revision against the latest baseline: a new stamp, a new estimate
    s2 = yv.save_your_view(engine, p, ctx, adjusted(0.05), expected_version=s1.version)
    assert s2.status == yv.ACTIVE and s2.saved_goals["home"] == 1.75
    assert yv.parse_stamp(s2.stored_context).home == 1.70
    # reset: back to the latest baseline, unadjusted
    r = yv.reset_your_view(engine, p, ctx, expected_version=s2.version)
    assert r.status == yv.NONE and r.saved_goals is None


def test_missing_and_invalid_baseline_contexts(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4306)
    fid = snap.fixtures[3].fixture_id
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.20, 1.10)))
    saved = yv.save_your_view(engine, p, ctx, adjusted(0.30), expected_version=0)
    # the current edition has no baseline for it (no model, prices too thin to fit)
    thin = with_goals(reprice(snap, now_of(engine)), fid, None)
    thin = dataclasses.replace(thin, outcomes=tuple(
        dataclasses.replace(o, model_probability=None, bookmaker_groups=2)
        if o.fixture_id == fid else o for o in thin.outcomes))  # fmt: skip
    edition(engine, view, thin)
    now = yv.get_your_view(engine, p, ctx)
    assert now.status == yv.PRESERVED and now.current_context is None
    assert now.saved_goals == saved.saved_goals  # the absolute opinion survives
    with pytest.raises(es.ValidationFailed):  # but there is nothing to adjust against
        yv.save_your_view(engine, p, ctx, adjusted(0.1), expected_version=saved.version)
    # a genuinely invalid stored context (another fixture) is never used
    other = snap.fixtures[4].fixture_id
    ctx2 = yv.RoundContext(view.id, other)
    s2 = yv.save_your_view(engine, p, ctx2, adjusted(0.2), expected_version=0)
    with transaction(engine) as conn:
        conn.execute(sa.text("UPDATE app.your_view_adjustments SET model_context = :c "
                             "WHERE user_id = :u AND fixture_id = :f"),
                     {"c": f"1.1|{fid}|1.00|1.00", "u": p.user_id, "f": other})  # fmt: skip
    bad = yv.get_your_view(engine, p, ctx2)
    assert bad.status == yv.INCOMPATIBLE and bad.saved_goals is None and s2.version == bad.version


# ------------------------------------------------------------------ submission
def _submit_with_view(engine, op, seed):
    view, snap, _ = publish_rolling(engine, op, seed=seed)
    keys = keys_excluding(snap)
    fid = keys[0]["fixture_id"]
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)))
    saved = yv.save_your_view(engine, p, ctx, adjusted(0.30), expected_version=0)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (2.15, 1.20)))
    d = save(engine, p, view, keys)
    return view, snap, keys, p, ctx, saved, d


def test_submission_records_provenance_and_fallbacks_atomically(engine, op):
    view, snap, keys, p, ctx, saved, d = _submit_with_view(engine, op, 4307)
    rv = review.review_portfolio(engine, p, view.id)
    assert rv.ready
    slots = [i["view"] for i in rv.items]
    assert slots[0]["kind"] == "personal" and slots[0]["eg"] == ["2.10", "1.20"]
    assert all(s["kind"] == "fallback" for s in slots[1:])
    confirm(engine, p, view, d, reviewed=list(rv.digests))
    got = rows(engine, "SELECT v.* FROM app.submission_views v JOIN app.submissions s ON "
                       "s.id = v.submission_id WHERE s.round_id = :r AND s.user_id = :u "
                       "ORDER BY v.position", r=view.id, u=p.user_id)  # fmt: skip
    assert len(got) == 9
    sel = rows(engine, "SELECT ss.position, ss.fixture_id, ss.outcome FROM "
                       "app.submission_selections ss JOIN app.submissions s ON s.id = "
                       "ss.submission_id WHERE s.round_id = :r AND s.user_id = :u",
               r=view.id, u=p.user_id)  # fmt: skip
    fix_of = {r.position: (r.fixture_id, r.outcome) for r in sel}
    personal = [g for g in got if g.view_kind == "personal"]
    assert len(personal) == 1
    v = personal[0]
    assert fix_of[v.position][0] == ctx.fixture_id
    assert (v.baseline_source, v.original_baseline_home, v.original_baseline_away) == (
        "goal_model", 1.80, 1.20)  # fmt: skip
    assert (v.saved_goals_home, v.saved_goals_away) == (2.10, 1.20)
    assert (v.latest_baseline_home, v.latest_baseline_away) == (2.15, 1.20)
    ident = v.original_baseline_identity
    assert ident["stamp"] == saved.stored_context and ident["adjustment"] == saved.state
    assert ident["origin"] == "round" and ident["saved_at"]
    assert v.latest_baseline_identity["changed"] is True
    key = {"HOME": "home", "DRAW": "draw", "AWAY": "away", "BTTS_YES": "btts_yes",
           "BTTS_NO": "btts_no", "OVER_2_5": "over", "UNDER_2_5": "under"}[fix_of[v.position][1]]  # fmt: skip
    assert v.personal_prob == pytest.approx(gm.markets(2.10, 1.20)[key], abs=1e-12)
    assert v.fallback_prob is None
    for f in (g for g in got if g.view_kind == "fallback"):
        assert f.saved_goals_home is None and f.personal_prob is None
        assert f.fallback_source in ("goal_model", "market_implied", "market")
        assert 0 <= f.fallback_prob <= 1


def test_your_view_change_after_review_requires_re_review(engine, op):
    view, snap, keys, p, ctx, saved, d = _submit_with_view(engine, op, 4308)
    digests = reviewed(engine, p, view)
    yv.save_your_view(engine, p, ctx, adjusted(0.60), expected_version=saved.version)
    with pytest.raises(es.ReviewChanged) as exc:
        confirm(engine, p, view, d, reviewed=digests)
    assert exc.value.details["positions"] == [0]
    assert rows(engine, "SELECT count(*) FROM app.submission_views v JOIN app.submissions s "
                        "ON s.id = v.submission_id WHERE s.round_id = :r",
                r=view.id)[0][0] == 0  # nothing written  # fmt: skip
    confirm(engine, p, view, d)  # reviewed again: accepted
    got = rows(engine, "SELECT saved_goals_home FROM app.submission_views v JOIN "
                       "app.submissions s ON s.id = v.submission_id WHERE s.round_id = :r "
                       "AND v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert got[0][0] == pytest.approx(2.75)  # 2.15 + 0.60 against the latest baseline


def test_submitted_views_are_immutable_and_unaffected_by_later_changes(engine, op):
    view, snap, keys, p, ctx, saved, d = _submit_with_view(engine, op, 4309)
    confirm(engine, p, view, d)
    q = ("SELECT v.position, v.view_kind, v.saved_goals_home, v.personal_prob, "
         "v.fallback_prob FROM app.submission_views v JOIN app.submissions s ON s.id = "
         "v.submission_id WHERE s.round_id = :r ORDER BY v.position")  # fmt: skip
    before = rows(engine, q, r=view.id)
    # later Your View, model and price changes
    yv.save_your_view(engine, p, ctx, adjusted(0.9), expected_version=saved.version)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), ctx.fixture_id, (3.0, 0.5)))
    assert rows(engine, q, r=view.id) == before
    with pytest.raises(sa.exc.DBAPIError), transaction(engine) as conn:
        conn.execute(sa.text("UPDATE app.submission_views SET personal_prob = 0.5"))
    with pytest.raises(sa.exc.DBAPIError), transaction(engine) as conn:
        conn.execute(sa.text("DELETE FROM app.submission_views"))
    assert rows(engine, q, r=view.id) == before


def test_historical_confirmation_writes_no_views(engine, op):
    from rolling_helpers import key
    from svc_helpers import valid_keys

    from diski9.backend.services import drafts

    view, snap = publish_dev(engine, op, seed=4310)
    p = principal(engine)
    d = drafts.save_draft(engine, p, view.id, valid_keys(snap), expected_version=0)
    es.confirm_entry(engine, p, view.id, draft_version=d.version, expected_entry_version=0,
                     idempotency_key=key())  # fmt: skip
    assert rows(engine, "SELECT count(*) FROM app.submission_views v JOIN app.submissions s "
                        "ON s.id = v.submission_id WHERE s.round_id = :r",
                r=view.id)[0][0] == 0  # fmt: skip


def test_carried_research_view_is_recorded_with_its_origin(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4311)
    keys = keys_excluding(snap)
    fid = keys[0]["fixture_id"]
    p = principal(engine)
    yv.save_your_view(engine, p, yv.LiveContext(fid, f"1.1|{fid}|1.40|1.05"), adjusted(0.5),
                      expected_version=0)  # fmt: skip
    d = save(engine, p, view, keys)
    confirm(engine, p, view, d)
    got = rows(engine, "SELECT v.saved_goals_home, v.saved_goals_away, "
                       "v.original_baseline_identity FROM app.submission_views v JOIN "
                       "app.submissions s ON s.id = v.submission_id WHERE s.round_id = :r "
                       "AND v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert len(got) == 1 and (got[0][0], got[0][1]) == (1.90, 1.05)
    assert got[0][2]["origin"] == "research"


# ------------------------------------------------------------------ review refinements
def test_zero_effective_adjustment_is_still_a_personal_view(engine, op):
    """1.80 / 1.20 + 0.30 = 2.10 / 1.20, then the baseline becomes 2.10 / 1.20 and later
    2.40 / 1.10: preserved (not none or fallback), recorded as personal with the original
    provenance, the estimate always 2.10 / 1.20."""
    view, snap, _ = publish_rolling(engine, op, seed=4312)
    keys = keys_excluding(snap)
    fid = keys[0]["fixture_id"]
    p = principal(engine)
    ctx = yv.RoundContext(view.id, fid)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.80, 1.20)))
    saved = yv.save_your_view(engine, p, ctx, adjusted(0.30), expected_version=0)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (2.10, 1.20)))
    now = yv.get_your_view(engine, p, ctx)
    assert now.status == yv.PRESERVED and now.saved_goals == {"home": 2.10, "away": 1.20}
    assert now.stored_context == saved.stored_context and now.version == saved.version
    d = save(engine, p, view, keys)
    rv = review.review_portfolio(engine, p, view.id)
    assert rv.items[0]["view"]["kind"] == "personal"
    assert rv.items[0]["view"]["eg"] == ["2.10", "1.20"]
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (2.40, 1.10)))
    assert yv.get_your_view(engine, p, ctx).saved_goals == {"home": 2.10, "away": 1.20}
    confirm(engine, p, view, d)
    v = rows(engine, "SELECT v.view_kind, v.saved_goals_home, v.saved_goals_away, "
                     "v.original_baseline_home, v.latest_baseline_home FROM app.submission_views v "
                     "JOIN app.submissions s ON s.id = v.submission_id WHERE s.round_id = :r "
                     "AND v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert tuple(v[0]) == ("personal", 2.10, 1.20, 1.80, 2.40)


def test_views_resolve_against_the_reviewed_edition(engine, op):
    """Review and confirmation pin Your View's latest baseline to the edition of the
    reviewed selections, never a later one committed in between."""
    view, snap, _ = publish_rolling(engine, op, seed=4313)
    fid = snap.fixtures[0].fixture_id
    p = principal(engine)
    e2 = edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.50, 1.00)))
    yv.save_your_view(engine, p, yv.RoundContext(view.id, fid), adjusted(0.2), expected_version=0)
    edition(engine, view, with_goals(reprice(snap, now_of(engine)), fid, (1.90, 1.00)))
    with transaction(engine) as conn:
        pinned = review.personal_views(conn, p.user_id, view.id, [fid], e2.snapshot_id)[fid]
        latest = review.personal_views(conn, p.user_id, view.id, [fid])[fid]
    assert yv.parse_stamp(pinned.current_context).home == 1.50 and pinned.status == yv.ACTIVE
    assert yv.parse_stamp(latest.current_context).home == 1.90 and latest.status == yv.PRESERVED
    assert pinned.saved_goals == latest.saved_goals == {"home": 1.70, "away": 1.00}


def test_concurrent_your_view_edit_cannot_change_the_recorded_provenance(engine, op, monkeypatch):
    """A Your View save committed while the confirmation runs (after its views were
    read) is not mixed into the submission: the record is exactly what was reviewed."""
    view, snap, keys, p, ctx, saved, d = _submit_with_view(engine, op, 4314)
    digests = reviewed(engine, p, view)
    real = review.personal_views
    done = {}

    def racing(conn, uid, round_id, fids, edition_id=None):
        out = real(conn, uid, round_id, fids, edition_id)
        if not done:  # another tab saves a new view now (its own transaction commits)
            done["v"] = yv.save_your_view(engine, p, ctx, adjusted(0.80),
                                          expected_version=saved.version)  # fmt: skip
        return out

    monkeypatch.setattr(review, "personal_views", racing)
    confirm(engine, p, view, d, reviewed=digests)
    got = rows(engine, "SELECT saved_goals_home, original_baseline_identity FROM "
                       "app.submission_views v JOIN app.submissions s ON s.id = v.submission_id "
                       "WHERE s.round_id = :r AND v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert got[0][0] == pytest.approx(2.10)  # the reviewed estimate, not 2.95
    assert got[0][1]["adjustment"] == saved.state
    assert done["v"].saved_goals["home"] == pytest.approx(2.95)  # the later save happened


def test_edition_published_during_confirmation_waits_and_provenance_stays_coherent(
        engine, op, monkeypatch):  # fmt: skip
    import threading

    view, snap, keys, p, ctx, saved, d = _submit_with_view(engine, op, 4315)
    digests = reviewed(engine, p, view)
    reviewed_edition = rows(engine, "SELECT max(id) FROM app.round_snapshots WHERE "
                                    "round_id = :r", r=view.id)[0][0]  # fmt: skip
    real = review.personal_views
    started = {}

    def racing(conn, uid, round_id, fids, edition_id=None):
        out = real(conn, uid, round_id, fids, edition_id)
        if not started:
            cand = with_goals(reprice(snap, now_of(engine)), ctx.fixture_id, (3.00, 0.50))
            t = threading.Thread(target=edition, args=(engine, view, cand))
            t.start()
            started["t"] = t
        return out

    monkeypatch.setattr(review, "personal_views", racing)
    confirm(engine, p, view, d, reviewed=digests)
    started["t"].join(timeout=30)
    sub = rows(engine, "SELECT s.snapshot_id, v.latest_baseline_home FROM app.submissions s JOIN "
                       "app.submission_views v ON v.submission_id = s.id WHERE s.round_id = :r "
                       "AND v.view_kind = 'personal'", r=view.id)  # fmt: skip
    assert sub[0][0] == reviewed_edition and sub[0][1] == 2.15  # the reviewed edition's
    assert rows(engine, "SELECT max(id) FROM app.round_snapshots WHERE round_id = :r",
                r=view.id)[0][0] > reviewed_edition  # the edition landed afterwards  # fmt: skip


def test_submission_views_cannot_be_truncated(engine, op):
    view, snap, keys, p, ctx, saved, d = _submit_with_view(engine, op, 4316)
    confirm(engine, p, view, d)
    with pytest.raises(sa.exc.DBAPIError), transaction(engine) as conn:
        conn.execute(sa.text("TRUNCATE app.submission_views CASCADE"))
    assert rows(engine, "SELECT count(*) FROM app.submission_views v JOIN app.submissions s ON "
                        "s.id = v.submission_id WHERE s.round_id = :r", r=view.id)[0][0] == 9  # fmt: skip
