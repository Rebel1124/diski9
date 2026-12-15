"""CP9.7 Stage 2c: Lucy's Your View proposals applied on real PostgreSQL.

The research run, revisions and discussion are stand-ins with the stored shapes the desk
reads (the research and judgement stores have their own suites); the Your View rows,
locks, versions and transactions are real. The approval recorder here is a **test
double**: the durable approval record (``app_0016``) is Stage 2c+, and without a
recorder the application path is unavailable (tested below).
"""

from __future__ import annotations

import threading
import time
from decimal import Decimal
from types import SimpleNamespace

import pytest
from svc_helpers import principal

from diski9.app import lucy_proposal as yp
from diski9.app.lucy_proposal_desk import ProposalBook, YourViewDesk
from diski9.backend.repositories.your_view_approvals import SharedProposalBook
from diski9.backend.services import your_view as yv
from diski9.backend.services import your_view_apply as apply_svc
from diski9.backend.services.common import VersionConflict
from diski9.lucy import confirm
from diski9.screener import goal_model as gm

FID = 7_310_001
PH = "a" * 64
STAMP = f"1.1|{FID}|1.55|1.15"
KEYS = ("context", "squad", "fitness", "tactics", "conditions")


def values(**kw) -> dict:
    out = {k: {"home": Decimal("0"), "away": Decimal("0")} for k in KEYS}
    for name, v in kw.items():
        k, s = name.rsplit("_", 1)
        out[k][s] = Decimal(v)
    return out


def proposal_of(vals):
    return SimpleNamespace(values=lambda: vals)


def make_run(vals=None, *, state="A", stamp=STAMP, mv="1.1", ph=PH, revisions=()):
    return SimpleNamespace(
        id="run-1", sealed=True, actionable=True, record_hash="r" * 64,
        context=SimpleNamespace(baseline=SimpleNamespace(state=state, stamp=stamp,
                                                         model_version=mv, model_params_hash=ph)),
        revisions=list(revisions),
        outcome=SimpleNamespace(proposal=proposal_of(vals or values(fitness_home="-0.15"))),
    )  # fmt: skip


class Research:
    def __init__(self, run, problems=()):
        self.run, self.problems = run, list(problems)

    def latest_sealed(self, owner, fid):
        return self.run

    def _svc(self, owner):
        return SimpleNamespace(verify=lambda rid: self.problems)


class Judge:
    def __init__(self, thread=None, running=False):
        self.thread_view, self.running = thread, running

    def thread(self, p, owner, run_id):
        return self.thread_view

    def status(self, owner, run_id):
        return {"running": True} if self.running else None


class Recorder:
    """Test double for the Stage 2c+ durable approval record."""

    def __init__(self, fail: bool = False):
        self.rows: dict = {}
        self.fail = fail

    def receipt(self, p, nonce):
        return self.rows.get(nonce)

    def record(self, conn, p, rec):
        if self.fail:
            raise RuntimeError("approval record insert failed")
        self.rows[rec["nonce"]] = {"version_before": rec["version_before"],
                                   "version_after": rec["version_after"],
                                   "fixture_id": rec.get("fixture_id"),
                                   "preview_hash": rec.get("preview_hash")}  # fmt: skip


class OpenProposal:
    """Test double for the shared current proposal in the direct ``apply`` race tests
    (the real ``SharedProposalBook`` is used everywhere else)."""

    shared = True

    def check(self, conn, user_id, fixture_id, nonce):
        pass

    def consume(self, conn, user_id, fixture_id, nonce):
        pass


def no_source_lock(conn, run_id, user_id=None):
    """These tests use in-memory stand-ins for the research run (no run row to lock);
    the real run lock is exercised in ``test_backend_cp97_stage2c_plus``."""


def live(stamp=STAMP, ph=PH, state="A"):
    return yp.LiveBaseline(FID, state, stamp, {"home": Decimal("1.55"), "away": Decimal("1.15")},
                           gm.markets(1.55, 1.15), params_hash=ph)  # fmt: skip


def desk(engine, *, recorder=None, baseline=None):
    box = {"live": baseline or live()}
    d = YourViewDesk(engine, lambda fid: box["live"], recorder=recorder,
                     book=SharedProposalBook(engine) if recorder is not None else ProposalBook(),
                     source_lock=no_source_lock)  # fmt: skip
    d.box = box
    return d


def saved(engine, p):
    return yv.get_your_view(engine, p, yv.LiveContext(FID, STAMP))


def propose(d, p, research, judge=None, **kw):
    args = {"source": kw.pop("source", "research"), "areas": kw.pop("areas", []),
            "side": kw.pop("side", None)}  # fmt: skip
    return d.propose(p, "owner", research, judge or Judge(), FID, args, reply_seq=5, **kw)


def apply(d, p, research, card, judge=None):
    return d.apply(p, "owner", research, judge or Judge(), card["token"])


# ----------------------------------------------------------- replacement semantics
def test_apply_replaces_selected_slots_and_keeps_everything_else(engine):
    p = principal(engine)
    st = yv.zero_state()
    st["cats"]["fitness"]["home"] = -0.05
    st["cats"]["tactics"]["away"] = 0.12  # off-grid manual value, untouched
    st["manual"]["home"] = 0.03
    yv.save_your_view(engine, p, yv.LiveContext(FID, STAMP), st, expected_version=0)
    rec = Recorder()
    d = desk(engine, recorder=rec)
    research = Research(make_run(values(fitness_home="-0.15", squad_away="0.10")))
    card = propose(d, p, research)
    rows = {(r["key"], r["side"]): r for r in card["proposal"]["rows"]}
    assert rows[("fitness", "home")]["before"] == "-0.05"
    assert rows[("fitness", "home")]["after"] == "-0.15"
    assert rows[("fitness", "home")]["change"] == "-0.10"
    assert saved(engine, p).version == 1  # preparing a proposal wrote nothing
    res = apply(d, p, research, card)
    assert res["outcome"] == "applied", res
    v = saved(engine, p)
    assert v.version == 2
    assert v.state["cats"]["fitness"]["home"] == -0.15  # replaced, never -0.20
    assert v.state["cats"]["squad"]["away"] == 0.10
    assert v.state["cats"]["tactics"]["away"] == 0.12  # untouched, off-grid kept exactly
    assert v.state["manual"] == {"home": 0.03, "away": 0.0}  # Section D untouched
    assert {k: rec.rows[card["nonce"]][k] for k in ("version_before", "version_after")} == {
        "version_before": 1,
        "version_after": 2,
    }


def test_unselected_rows_and_explicit_zero(engine):
    p = principal(engine)
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = 0.20
    yv.save_your_view(engine, p, yv.LiveContext(FID, STAMP), st, expected_version=0)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run(values(fitness_home="-0.15", tactics_away="0.10")))
    # the squad area is 0.00 in the research: not offered unless the owner names it
    card = propose(d, p, research)
    assert ("squad", "home") not in {(r["key"], r["side"]) for r in card["proposal"]["rows"]}
    # untick the tactics row: only fitness is applied
    card = propose(d, p, research, selected=[("fitness", "home")])
    assert apply(d, p, research, card)["outcome"] == "applied"
    v = saved(engine, p)
    assert v.state["cats"]["tactics"]["away"] == 0.0 and v.state["cats"]["squad"]["home"] == 0.2
    # explicitly named: the research's 0.00 resets the saved squad value (+0.20 -> 0.00 is
    # a genuine replacement; the away side, 0.00 -> 0.00, is unchanged and not offered)
    card = propose(d, p, research, areas=["squad"])
    assert [(r["key"], r["side"], r["after"]) for r in card["proposal"]["rows"]
            if r["selected"]] == [("squad", "home", "0.00")]  # fmt: skip
    assert apply(d, p, research, card)["outcome"] == "applied"
    assert saved(engine, p).state["cats"]["squad"]["home"] == 0.0


def test_no_op_proposal_offers_nothing_to_apply(engine):
    p = principal(engine)
    st = yv.zero_state()
    st["cats"]["fitness"]["home"] = -0.15
    yv.save_your_view(engine, p, yv.LiveContext(FID, STAMP), st, expected_version=0)
    d = desk(engine, recorder=Recorder())
    card = propose(d, p, Research(make_run(values(fitness_home="-0.15"))))
    assert card["proposal"]["noop"] and card["token"] is None


# ------------------------------------------------------------------ refusals
def test_preserved_and_incompatible_views_are_refused(engine):
    p = principal(engine)
    old = f"1.1|{FID}|1.40|1.15"  # an earlier starting point: preserved now
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = 0.1
    yv.save_your_view(engine, p, yv.LiveContext(FID, old), st, expected_version=0)
    card = propose(desk(engine, recorder=Recorder()), p, Research(make_run()))
    assert card["refused"] == "view_preserved" and card["token"] is None


@pytest.mark.parametrize(("run_kw", "live_kw", "code"), [
    ({"mv": None, "ph": None}, {}, "unverified_legacy"),
    ({"stamp": f"1.1|{FID}|1.60|1.15"}, {}, "baseline_changed"),
    ({"ph": "b" * 64}, {}, "parameters_changed"),
    ({"state": "B", "stamp": f"mi1:abcdef123456|{FID}|1.55|1.15", "mv": None, "ph": None},
     {"stamp": f"mi1:fedcba654321|{FID}|1.55|1.15", "state": "B", "ph": None}, "market_moved"),
])  # fmt: skip
def test_incompatible_baselines_are_refused(engine, run_kw, live_kw, code):
    p = principal(engine)
    d = desk(engine, recorder=Recorder(), baseline=live(**live_kw) if live_kw else None)
    card = propose(d, p, Research(make_run(**run_kw)))
    assert card["refused"] == code and card["token"] is None
    assert saved(engine, p).version == 0


def test_state_b_applies_while_the_fit_identity_is_unchanged(engine):
    p = principal(engine)
    stamp = f"mi1:abcdef123456|{FID}|1.55|1.15"
    d = desk(engine, recorder=Recorder(), baseline=live(stamp=stamp, ph=None, state="B"))
    research = Research(make_run(state="B", stamp=stamp, mv=None, ph=None))
    card = propose(d, p, research)
    assert card["token"] and apply(d, p, research, card)["outcome"] == "applied"
    v = yv.get_your_view(engine, p, yv.LiveContext(FID, stamp))
    assert v.status == yv.ACTIVE and v.state["cats"]["fitness"]["home"] == -0.15


def test_no_live_baseline_state_c_is_refused(engine):
    p = principal(engine)
    d = desk(engine, recorder=Recorder())
    d.box["live"] = None
    assert propose(d, p, Research(make_run()))["refused"] == "no_live_baseline"
    assert propose(d, p, Research(make_run(state="C")))["refused"] == "words_only"


# ---------------------------------------------------------- approval integrity
def test_nothing_is_written_without_a_recorder_stage_2c_boundary(engine):
    p = principal(engine)
    d = desk(engine, recorder=None)
    research = Research(make_run())
    card = propose(d, p, research)
    assert card["token"] and not card["available"]
    assert apply(d, p, research, card)["outcome"] == "unavailable"
    assert saved(engine, p).version == 0


def test_superseded_tampered_foreign_and_expired_approvals_write_nothing(engine, monkeypatch):
    p, other = principal(engine), principal(engine)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run(values(fitness_home="-0.15", squad_away="0.10")))
    first = propose(d, p, research)
    second = propose(d, p, research, selected=[("fitness", "home")])  # a changed selection
    assert apply(d, p, research, first)["outcome"] == "superseded"
    body, sig = second["token"].split(".")
    assert d.apply(p, "owner", research, Judge(), body + "." + sig[::-1])["outcome"] == "invalid"
    assert d.apply(other, "owner", research, Judge(), second["token"])["outcome"] == "invalid"
    later = time.time() + confirm.TTL_S + 5
    monkeypatch.setattr(confirm.time, "time", lambda: later)
    assert apply(d, p, research, second)["outcome"] == "expired"
    monkeypatch.undo()
    assert saved(engine, p).version == 0


def test_unrelated_activity_keeps_a_valid_proposal(engine):
    p = principal(engine)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run())
    card = propose(d, p, research)
    d.book.issue(p.user_id, FID + 1, "e" * 32)  # another match's proposal
    assert apply(d, p, research, card)["outcome"] == "applied"


def test_source_baseline_and_view_changes_after_preview_refuse(engine):
    p = principal(engine)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run())
    # a revision approved after the preview: the source is now the revision
    card = propose(d, p, research)
    rev = SimpleNamespace(seq=1, decision="approved", revision_hash="v" * 64,
                          proposal=proposal_of(values(fitness_home="-0.20")))  # fmt: skip
    research.run.revisions.append(rev)
    assert apply(d, p, research, card)["outcome"] == "stale"
    research.run.revisions.clear()
    # the live baseline moved after the preview
    card = propose(d, p, research)
    d.box["live"] = live(stamp=f"1.1|{FID}|1.60|1.15")
    assert apply(d, p, research, card)["outcome"] == "stale"
    d.box["live"] = live()
    # Your View edited in the Match Lab after the preview
    card = propose(d, p, research)
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = 0.05
    yv.save_your_view(engine, p, yv.LiveContext(FID, STAMP), st, expected_version=0)
    assert apply(d, p, research, card)["outcome"] == "stale"
    assert saved(engine, p).state == st  # the owner's own edit stands


def _discussion(snapshot_hash, squad_home):
    vals = {k: {"home": "0.00", "away": "0.00"} for k in KEYS}
    vals["squad"]["home"] = squad_home
    return {"thread_id": "t1", "status": "active", "anchor": {"kind": "original", "seq": None},
            "rounds": [{"kind": "argument", "snapshot_hash": None},
                       {"kind": "assessment", "snapshot_hash": snapshot_hash}],
            "current_snapshot": {"snapshot_hash": snapshot_hash, "values": vals,
                                 "conditional": False, "condition_scenarios": [],
                                 "pending_reassessment": []}}  # fmt: skip


def test_a_reassessment_never_changes_the_saved_view_and_needs_a_new_approval(engine):
    """Stage 2c+ closure (owner §2): a completed reassessment never writes Your View; it
    makes an outstanding proposal stale (nothing saved, the proposal retired); a pending
    reassessment refuses both proposing and applying; the newer position is applied only
    through a new preview and approval; the card keeps saved and proposed apart."""
    p = principal(engine)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run())
    judge = Judge(_discussion("s1", "-0.05"))
    card = propose(d, p, research, judge, source="discussed", areas=["squad"])
    assert apply(d, p, research, card, judge)["outcome"] == "applied"
    approved = saved(engine, p)
    assert approved.state["cats"]["squad"]["home"] == -0.05

    # an outstanding proposal for s2, then Lucy completes a reassessment (s3)
    judge.thread_view = _discussion("s2", "-0.10")
    card = propose(d, p, research, judge, source="discussed", areas=["squad"])
    assert card["token"]
    judge.thread_view = _discussion("s3", "-0.25")
    assert saved(engine, p) == approved  # the reassessment wrote nothing to Your View
    assert apply(d, p, research, card, judge)["outcome"] == "stale"
    assert saved(engine, p) == approved  # the superseded assessment saved nothing
    assert not d.book.is_current(p.user_id, FID, card["nonce"])  # and is retired

    # a pending reassessment: neither a proposal nor an earlier approval goes through
    card = propose(d, p, research, judge, source="discussed", areas=["squad"])
    judge.running = True
    assert propose(d, p, research, judge, source="discussed")["refused"] == "discussion_running"
    assert apply(d, p, research, card, judge)["outcome"] == "stale"
    assert saved(engine, p) == approved
    judge.running = False

    # the newer position: a new preview shows the saved value and the latest assessment
    # separately, and only its own approval saves it
    card = propose(d, p, research, judge, source="discussed", areas=["squad"])
    [row] = [r for r in card["proposal"]["rows"] if r["selected"]]
    assert (row["key"], row["side"], row["before"], row["after"]) == (
        "squad",
        "home",
        "-0.05",
        "-0.25",
    )
    assert apply(d, p, research, card, judge)["outcome"] == "applied"
    assert saved(engine, p).state["cats"]["squad"]["home"] == -0.25


def test_exceptional_aggregate_needs_the_bound_acknowledgement(engine):
    p = principal(engine)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run(values(squad_home="0.60", fitness_home="0.45")))  # 1.05
    card = propose(d, p, research)
    assert card["proposal"]["needs"]["exceptional"] and card["proposal"]["exceptional"] == ["home"]
    assert apply(d, p, research, card)["outcome"] == "acknowledge"
    assert saved(engine, p).version == 0
    card = propose(d, p, research, acks={"exceptional": True})
    assert apply(d, p, research, card)["outcome"] == "applied"
    # T-3 judges the resulting view: the saved home 1.05 still needs it on a later proposal
    research = Research(make_run(values(squad_away="0.60", fitness_away="0.40")))
    assert propose(d, p, research)["proposal"]["exceptional"] == ["home"]
    # exactly 1.00 (another owner, nothing saved) does not need it
    assert not propose(d, principal(engine), research)["proposal"]["needs"]["exceptional"]


def test_original_research_after_a_revision_needs_acknowledgement(engine):
    p = principal(engine)
    d = desk(engine, recorder=Recorder())
    rev = SimpleNamespace(seq=1, decision="approved", revision_hash="v" * 64,
                          proposal=proposal_of(values(fitness_home="-0.20")))  # fmt: skip
    research = Research(make_run(values(fitness_home="-0.15"), revisions=[rev]))
    current = propose(d, p, research)  # the approved revision by default
    assert current["proposal"]["source"]["origin"] == "revision"
    assert current["proposal"]["rows"][0]["after"] == "-0.20"
    orig = propose(d, p, research, source="original")
    assert orig["proposal"]["needs"]["superseded_original"]
    assert apply(d, p, research, orig)["outcome"] == "acknowledge"
    orig = propose(d, p, research, source="original", acks={"superseded_original": True})
    assert apply(d, p, research, orig)["outcome"] == "applied"
    assert saved(engine, p).state["cats"]["fitness"]["home"] == -0.15  # never substituted


def test_duplicate_and_interrupted_requests_return_the_original_receipt(engine):
    p = principal(engine)
    rec = Recorder()
    d = desk(engine, recorder=rec)
    research = Research(make_run())
    card = propose(d, p, research)
    first = apply(d, p, research, card)
    again = apply(d, p, research, card)  # a double click or a resent request
    assert first["outcome"] == "applied" and again["outcome"] == "repeated"
    assert again.get("repeated") and again["receipt"] == rec.rows[card["nonce"]]
    assert again["receipt"]["version_after"] == 1
    assert saved(engine, p).version == 1  # written once


def test_a_failed_approval_record_rolls_back_the_your_view_write(engine):
    p = principal(engine)
    d = desk(engine, recorder=Recorder(fail=True))
    research = Research(make_run())
    card = propose(d, p, research)
    with pytest.raises(RuntimeError):
        apply(d, p, research, card)
    assert saved(engine, p).version == 0


# ------------------------------------------------------------------ concurrency
def test_concurrent_applies_of_one_approval_write_once(engine):
    p = principal(engine)
    rec = Recorder()
    d = desk(engine, recorder=rec)
    research = Research(make_run())
    card = propose(d, p, research)
    out = []
    ts = [threading.Thread(target=lambda: out.append(apply(d, p, research, card)))
          for _ in range(4)]  # fmt: skip
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    first = [o for o in out if o["outcome"] == "applied" and not o.get("repeated")]
    assert len(first) == 1, out  # one wrote; the others got the receipt or were retired
    assert all(o["outcome"] in ("applied", "repeated", "superseded") for o in out), out
    assert saved(engine, p).version == 1 and len(rec.rows) == 1


def test_a_manual_save_during_an_apply_is_serialised_by_the_row_lock(engine):
    p = principal(engine)
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = 0.05
    ctx = yv.LiveContext(FID, STAMP)
    yv.save_your_view(engine, p, ctx, st, expected_version=0)
    d = desk(engine, recorder=Recorder())
    research = Research(make_run())
    card = propose(d, p, research)
    real = research.latest_sealed
    calls = {"n": 0}

    def slow(owner, fid):  # the apply's re-check runs after the row lock: hold it there
        calls["n"] += 1
        if calls["n"] == 2:
            time.sleep(0.8)
        return real(owner, fid)

    research.latest_sealed = slow
    results = {}
    t = threading.Thread(target=lambda: results.setdefault("apply",
                                                           apply(d, p, research, card)))  # fmt: skip
    t.start()
    time.sleep(0.3)
    manual = yv.zero_state()
    manual["cats"]["tactics"]["away"] = 0.25
    try:
        yv.save_your_view(engine, p, ctx, manual, expected_version=1)
        results["manual"] = "saved"
    except VersionConflict:
        results["manual"] = "conflict"
    t.join(20)
    # the apply held the lock and won; the manual save waited and then saw version 2
    assert results["apply"]["outcome"] == "applied" and results["manual"] == "conflict"
    v = saved(engine, p)
    assert v.version == 2 and v.state["cats"]["fitness"]["home"] == -0.15
    assert v.state["cats"]["tactics"]["away"] == 0.0


def test_identical_first_save_committed_after_the_lock_is_not_reported_as_ours(engine):
    """No row at the lock, then another request's first save with the same numbers
    commits. ``write_in`` (READ COMMITTED) sees that row and writes nothing; the apply
    must refuse rather than report and record an application it did not make."""
    p = principal(engine)
    ctx = yv.LiveContext(FID, STAMP)
    target = yv.zero_state()
    target["cats"]["squad"]["home"] = 0.1
    rec = Recorder()

    def recheck(conn):  # after the lock read found no row
        yv.save_your_view(engine, p, ctx, target, expected_version=0)

    with pytest.raises(apply_svc.ApplyRefused) as exc:
        apply_svc.apply(engine, p, ctx, nonce="0" * 32, proposals=OpenProposal(), expected_version=0,
                        expected_state_hash=yp.digest(yv.zero_state()), expected_preview="pv",
                        rebuild=lambda current: (target, "pv"), recheck=recheck, recorder=rec,
                        record={"nonce": "n1"}, state_hash=yp.digest)  # fmt: skip
    assert exc.value.reason == "version"
    assert rec.rows == {}
    assert saved(engine, p).version == 1


def test_two_first_saves_race_and_exactly_one_wins(engine):
    """No row exists, so the row lock holds nothing: the first insert wins and the other
    meets ``ON CONFLICT DO NOTHING`` after it commits and loses with a version conflict."""
    p = principal(engine)
    ctx = yv.LiveContext(FID, STAMP)
    barrier = threading.Barrier(2)
    out = []

    def go(value):
        target = yv.zero_state()
        target["cats"]["squad"]["home"] = value

        def rebuild(current):
            barrier.wait(5)  # both inside their transactions, both saw no row
            return target, "pv"

        try:
            apply_svc.apply(engine, p, ctx, nonce="0" * 32, proposals=OpenProposal(), expected_version=0,
                            expected_state_hash=yp.digest(yv.zero_state()), expected_preview="pv",
                            rebuild=rebuild, recheck=lambda conn: None, recorder=Recorder(),
                            record={"nonce": str(value)}, state_hash=yp.digest)  # fmt: skip
            out.append("applied")
        except VersionConflict:
            out.append("conflict")

    ts = [threading.Thread(target=go, args=(v,)) for v in (0.1, 0.2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    assert sorted(out) == ["applied", "conflict"]
    assert saved(engine, p).version == 1
