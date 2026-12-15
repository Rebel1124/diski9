"""CP9.7 Stage 2c+: durable approval records, shared proposal state and transactional
integrity, on real PostgreSQL (the disposable test database; ``app_0016``).

Everything here is real: sealed research runs with a recorded Goal Model identity,
approved revisions and discussion threads written through their own repositories, the
``PostgresApprovalRecorder``, the ``SharedProposalBook`` and the run-row source lock.
"Workers" are independently constructed engines and desks (separate connection pools and
book instances), so nothing is shared in memory between them. Concurrency tests order the
competing transactions deterministically (a paused lock holder, ``pg_locks`` waits
observed, then release) rather than relying on timing.
"""

from __future__ import annotations

import dataclasses
import threading
import time
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.exc import DBAPIError
from svc_helpers import principal

from diski9.app import lucy_proposal as yp
from diski9.app import lucy_your_view
from diski9.app.lucy_proposal_desk import YourViewDesk
from diski9.backend.db import BackendDatabaseSettings, make_app_engine, migrate, transaction
from diski9.backend.repositories import ambient
from diski9.backend.repositories import match_research as mr_repo
from diski9.backend.repositories import your_view_approvals as ap
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services import collaboration as C
from diski9.backend.services import your_view as yv
from diski9.lucy import confirm
from diski9.match_research.lifecycle import ResearchService
from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
from diski9.match_research.provider import FakeProvider
from diski9.research_eval import builders as b
from diski9.research_eval import judgement_examples as J
from diski9.research_eval import structured_examples as X
from diski9.screener import goal_model as gm

WEB = "diski9_app"
FID = b.FIXTURE[0]
PH = "a" * 16
APPS = "match_research.your_view_applications"
PROPS = "match_research.your_view_proposals"


# ----------------------------------------------------------------------- world
def sealed_run(engine, uid: str):
    """A sealed, accepted research run whose State A baseline records the Goal Model
    identity (version, parameter hash and stamp), as CP9.5-A runs do."""
    svc = ResearchService(PostgresResearchRepository(engine, user_id=uid))
    raw, ctx, _ = X.case("A")
    eg = ctx.baseline.estimated_goals
    stamp = f"1.1|{FID}|{eg['home']:.2f}|{eg['away']:.2f}"
    ctx = dataclasses.replace(ctx, baseline=dataclasses.replace(
        ctx.baseline, model_version="1.1", model_params_hash=PH, stamp=stamp))  # fmt: skip
    fix = FixtureRef(FID, 39, "Synthetic League", b.FIXTURE[1], b.FIXTURE[2], b.KICKOFF,
                     "Harbour Stadium")  # fmt: skip
    cutoff = ctx.baseline.information_cutoff or b.CUTOFF_A
    inp = build_research_input(fix, ctx.baseline, b.AS_OF, freshness=Freshness(cutoff, None))
    run = svc.start(user_id=uid, assistant="lucy", origin="voice", context=ctx,
                    research_input=inp, provider={"provider": "fake", "model": "fake"},
                    requested_at=b.AS_OF)  # fmt: skip
    run = svc.execute(run.id, FakeProvider(raw), completed_at=b.AS_OF + timedelta(seconds=80))
    return svc, run


class Research:
    """The desk's research handle on the real PostgreSQL research repository."""

    def __init__(self, engine, uid):
        self.engine, self.uid = engine, uid

    def _svc(self, owner):
        return ResearchService(PostgresResearchRepository(self.engine, user_id=self.uid))

    def latest_sealed(self, owner, fixture_id):
        # these tests connect as the schema owner, which bypasses row-level security
        # (the web role's RLS scopes this read to the owner in production)
        runs = [r for r in PostgresResearchRepository(self.engine, user_id=self.uid)
                .runs_for_fixture(self.uid, "lucy", int(fixture_id))
                if r.sealed and r.user_id == self.uid]  # fmt: skip
        runs.sort(key=lambda r: r.completed_at or r.requested_at, reverse=True)
        return runs[0] if runs else None


class World:
    def __init__(self, engine):
        self.engine = engine
        self.p = principal(engine)
        self.uid = str(self.p.user_id)
        self.seed, self.run = sealed_run(engine, self.uid)
        stamp = self.run.context.baseline.stamp
        _, _, h, a = stamp.split("|")
        self.live = yp.LiveBaseline(FID, "A", stamp, {"home": yp.d2(h), "away": yp.d2(a)},
                                    gm.markets(float(h), float(a)), params_hash=PH)  # fmt: skip
        self.ctx = yv.LiveContext(FID, stamp)

    def worker(self, engine=None, **kw):
        """An independent web worker: its own desk, book and recorder instances."""
        eng = engine or self.engine
        box = {"live": self.live}
        d = YourViewDesk(eng, lambda fid: box["live"], recorder=kw.pop("recorder", None)
                         or ap.PostgresApprovalRecorder(eng), book=ap.SharedProposalBook(eng),
                         **kw)  # fmt: skip
        d.box, d.research = box, Research(eng, self.uid)
        return d

    def propose(self, d, **kw):
        args = {"source": kw.pop("source", "research"), "areas": kw.pop("areas", []),
                "side": kw.pop("side", None)}  # fmt: skip
        return d.propose(self.p, "owner", d.research, None, FID, args, reply_seq=1, **kw)

    def apply(self, d, card, *, p=None):
        return d.apply(p or self.p, "owner", d.research, None, card["token"])

    def view(self):
        return yv.get_your_view(self.engine, self.p, self.ctx)

    def apps(self):
        with self.engine.connect() as conn:
            return conn.execute(text(f"SELECT * FROM {APPS} WHERE user_id = :u ORDER BY id"),
                                {"u": self.uid}).mappings().all()  # fmt: skip

    def pointer(self):
        with self.engine.connect() as conn:
            return conn.execute(text(f"SELECT * FROM {PROPS} WHERE user_id = :u AND "
                                     "fixture_id = :f"), {"u": self.uid, "f": FID}
                                ).mappings().one_or_none()  # fmt: skip


@pytest.fixture
def w(engine):
    return World(engine)


@pytest.fixture
def second_engine(pg_url):
    """A second, independently pooled engine: another web worker process's view."""
    eng = make_app_engine(BackendDatabaseSettings(environment="test", lock_timeout_ms=15000),
                          url=pg_url)  # fmt: skip
    yield eng
    eng.dispose()


def _as(engine, role, user, sql, **params):
    with engine.connect() as conn, conn.begin():
        conn.execute(text(f'SET LOCAL ROLE "{role}"'))
        if user:
            conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"),
                         {"u": str(user)})  # fmt: skip
        res = conn.execute(text(sql), params)
        return res.all() if res.returns_rows else []


def _waiting(engine, n=1, timeout=10.0) -> bool:
    """Whether at least ``n`` lock requests are waiting (another backend is blocked)."""
    end = time.monotonic() + timeout
    with engine.connect() as conn:
        while time.monotonic() < end:
            if conn.execute(text("SELECT count(*) FROM pg_locks WHERE NOT granted")).scalar() >= n:
                return True
            time.sleep(0.05)
    return False


def _paused_lock(started: threading.Event, release: threading.Event):
    """A source lock that takes the real run lock, then pauses inside the application
    transaction (so another transaction can be started against it)."""

    def lock(conn, run_id, user_id=None):
        ap.lock_run(conn, run_id, user_id=user_id)
        started.set()
        assert release.wait(15)

    return lock


# --------------------------------------------------------------- schema contract
def test_migration_objects_grants_and_row_level_security(engine):
    with engine.connect() as conn:
        assert migrate.current(conn.engine.url.render_as_string(hide_password=False)) == "app_0016"
        rls = dict(conn.execute(text(
            "SELECT relname, relrowsecurity FROM pg_class WHERE relname IN "
            "('your_view_applications', 'your_view_proposals')")).all())  # fmt: skip
        grants = conn.execute(text(
            "SELECT grantee, table_name, privilege_type FROM information_schema.role_table_grants "
            "WHERE table_schema = 'match_research' AND table_name IN "
            "('your_view_applications', 'your_view_proposals')")).all()  # fmt: skip
        owners = dict(conn.execute(text(
            "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'match_research' "
            "AND tablename IN ('your_view_applications', 'your_view_proposals')")).all())  # fmt: skip
    assert rls == {"your_view_applications": True, "your_view_proposals": True}
    # the owner (postgres locally, diski9 in CI) holds every privilege inherently; exclude
    # only that role, for its own table. The runtime role must never be the owner.
    assert set(owners) == {"your_view_applications", "your_view_proposals"}
    assert WEB not in owners.values()
    got = {(g, t, p) for g, t, p in grants if g != owners[t]}
    assert got == {(WEB, "your_view_applications", "SELECT"),
                   (WEB, "your_view_applications", "INSERT"),
                   (WEB, "your_view_proposals", "SELECT"),
                   (WEB, "your_view_proposals", "INSERT"),
                   (WEB, "your_view_proposals", "UPDATE")}  # fmt: skip


# ------------------------------------------------------- atomic application record
def test_apply_writes_your_view_and_its_record_together_with_full_provenance(w):
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = -0.10
    st["cats"]["tactics"]["away"] = 0.12  # off-grid manual value, untouched
    st["manual"]["home"] = 0.03
    yv.save_your_view(w.engine, w.p, w.ctx, st, expected_version=0)
    d = w.worker()
    card = w.propose(d)
    assert card["token"] and w.pointer()["status"] == "open"
    res = w.apply(d, card)
    assert res["outcome"] == "applied", res
    v = w.view()
    assert v.version == 2 and v.state["cats"]["squad"]["home"] == -0.05
    assert v.state["cats"]["tactics"]["away"] == 0.12 and v.state["manual"]["home"] == 0.03
    [row] = w.apps()
    assert row["source_kind"] == "research" and str(row["run_id"]) == w.run.id
    assert row["source_hash"] == w.run.record_hash and row["revision_seq"] is None
    assert row["slots"]["selected"] == [{"category": "squad", "side": "home",
                                         "before": "-0.10", "after": "-0.05"}]  # fmt: skip
    assert row["slots"]["section_d"] == {"home": "0.03", "away": "0.0"}
    assert (row["version_before"], row["version_after"]) == (1, 2)
    assert row["baseline_state"] == "A" and row["baseline_stamp"] == w.live.stamp
    assert row["baseline_params"] == PH and row["nonce"] == card["nonce"]
    bound = confirm.verify(card["token"], user_id=w.p.user_id)["x"]
    assert row["preview_hash"] == bound["pv"]  # the approved deterministic preview
    assert not row["exceptional_acknowledged"] and not row["superseded_original_acknowledged"]
    with w.engine.connect() as conn:  # the database's own recomputation agrees
        assert conn.execute(text(
            f"SELECT encode(sha256(convert_to(match_research.your_view_application_canonical(a), "
            f"'UTF8')), 'hex') = a.record_hash FROM {APPS} a WHERE a.id = :i"),
            {"i": row["id"]}).scalar()  # fmt: skip
    assert w.pointer()["status"] == "consumed"


def test_an_approved_revision_is_recorded_as_the_revision_source(w):
    run = J.approved_revision(w.seed, w.run)
    rev = run.revisions[-1]
    d = w.worker()
    card = w.propose(d)
    assert card["proposal"]["source"]["origin"] == "revision"
    res = w.apply(d, card)
    assert res["outcome"] == "applied", res
    [row] = w.apps()
    assert row["source_kind"] == "revision" and row["revision_seq"] == rev.seq
    assert row["source_hash"] == rev.revision_hash


def test_a_failed_record_insert_rolls_back_the_your_view_write(w, monkeypatch):
    d = w.worker()
    card = w.propose(d)
    real = d.recorder.record

    def record_then_fail(conn, p, rec):
        real(conn, p, rec)  # the row is inserted in the transaction ...
        raise RuntimeError("simulated failure after the insert")  # ... then rolled back

    monkeypatch.setattr(d.recorder, "record", record_then_fail)
    with pytest.raises(RuntimeError):
        w.apply(d, card)
    assert w.view().version == 0 and w.apps() == []
    assert w.pointer()["status"] == "open"  # not consumed either


def test_a_failed_your_view_write_leaves_no_record(w, monkeypatch):
    d = w.worker()
    card = w.propose(d)

    def broken(*a, **k):
        raise yv.ValidationFailed("simulated write failure", [{"reason": "test"}])

    monkeypatch.setattr(yv, "write_in", broken)
    res = w.apply(d, card)
    assert res["outcome"] == "refused"
    assert w.apps() == [] and w.pointer()["status"] == "open"


def test_a_no_op_proposal_gets_no_approval_and_no_record(w):
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = -0.05  # already what the research says
    yv.save_your_view(w.engine, w.p, w.ctx, st, expected_version=0)
    d = w.worker()
    card = w.propose(d)
    assert card["proposal"]["noop"] and card["token"] is None
    assert w.pointer() is None and w.apps() == []


# --------------------------------------------------------------- insert-only
def test_records_are_insert_only_hash_checked_and_owner_bound(w):
    d = w.worker()
    res = w.apply(d, w.propose(d))
    assert res["outcome"] == "applied", res
    [row] = w.apps()
    for sql in (f"UPDATE {APPS} SET version_after = 9 WHERE id = :i",
                f"DELETE FROM {APPS} WHERE id = :i"):  # fmt: skip
        with (
            pytest.raises(DBAPIError, match="insert-only|within retention"),
            transaction(w.engine) as conn,
        ):  # even the schema owner
            conn.execute(text(sql), {"i": row["id"]})
    with pytest.raises(DBAPIError, match="TRUNCATE"), transaction(w.engine) as conn:
        conn.execute(text(f"TRUNCATE {APPS}"))
    fields = {k: row[k] for k in row if k not in ("id", "created_at")}
    fields["slots"] = row["slots"]

    def insert(user, **change):
        f = {**fields, **change}
        f["record_hash"] = change.get("record_hash") or ap.record_hash(f)
        import json as _json

        with transaction(w.engine) as conn:
            ap.set_owner(conn, user)
            conn.execute(text(
                f"INSERT INTO {APPS} (user_id, fixture_id, context_kind, source_kind, run_id, "
                "revision_seq, thread_id, source_hash, superseded_original_acknowledged, "
                "exceptional_acknowledged, slots, version_before, version_after, baseline_state, "
                "baseline_stamp, baseline_params, preview_hash, nonce, outcome, record_hash) "
                "VALUES (:user_id, :fixture_id, :context_kind, :source_kind, :run_id, "
                ":revision_seq, :thread_id, :source_hash, :superseded_original_acknowledged, "
                ":exceptional_acknowledged, CAST(:slots AS jsonb), :version_before, "
                ":version_after, :baseline_state, :baseline_stamp, :baseline_params, "
                ":preview_hash, :nonce, :outcome, :record_hash)"),
                {**f, "slots": _json.dumps(f["slots"])})  # fmt: skip

    with pytest.raises(DBAPIError, match="duplicate key|unique"):
        insert(w.uid)  # the same nonce again
    with pytest.raises(DBAPIError, match="record_hash"):
        insert(w.uid, nonce="b" * 32, record_hash="0" * 64)  # tampered hash
    with pytest.raises(DBAPIError, match="trusted owner"):
        insert(str(uuid.uuid4()), nonce="c" * 32)  # identity not the row's owner
    with pytest.raises(DBAPIError, match="source identity"):
        insert(w.uid, nonce="d" * 32, source_hash="e" * 64)
    assert len(w.apps()) == 1


def test_row_level_security_isolates_owners_and_receipts(w, engine):
    d = w.worker()
    card = w.propose(d)
    assert w.apply(d, card)["outcome"] == "applied"
    other = principal(engine)
    assert _as(engine, WEB, w.uid, f"SELECT count(*) FROM {APPS}")[0][0] >= 1
    assert _as(engine, WEB, other.user_id, f"SELECT count(*) FROM {APPS}")[0][0] == 0
    assert _as(engine, WEB, other.user_id, f"SELECT count(*) FROM {PROPS}")[0][0] == 0
    assert d.recorder.receipt(other, card["nonce"]) is None  # nothing disclosed
    # the other owner presenting this approval: refused before anything is read
    assert w.apply(d, card, p=other)["outcome"] == "invalid"
    for role in ("anon", "authenticated", "diski9_research"):
        with pytest.raises(DBAPIError, match="permission denied"):
            _as(engine, role, w.uid, f"SELECT count(*) FROM {APPS}")


# --------------------------------------------------- shared state across workers
def test_a_proposal_superseded_in_one_worker_is_invalid_in_every_worker(w, second_engine):
    a, b2 = w.worker(), w.worker(second_engine)
    old = w.propose(a)
    new = w.propose(b2)  # worker B issues a newer proposal for the same match
    assert w.pointer()["generation"] == 2 and w.pointer()["nonce"] == new["nonce"]
    assert w.apply(a, old)["outcome"] == "superseded"
    assert w.apply(b2, old)["outcome"] == "superseded"
    assert w.view().version == 0 and w.apps() == []
    assert w.apply(a, new)["outcome"] == "applied"  # B's proposal, applied through A


def test_a_restarted_worker_never_resurrects_a_superseded_proposal(w, pg_url):
    old = w.propose(w.worker())
    new = w.propose(w.worker())
    fresh = make_app_engine(BackendDatabaseSettings(environment="test"), url=pg_url)
    try:  # a brand-new process: new pool, new book, nothing in memory
        restarted = w.worker(fresh)
        assert w.apply(restarted, old)["outcome"] == "superseded"
        assert w.apply(restarted, new)["outcome"] == "applied"
    finally:
        fresh.dispose()


def test_cancellation_in_one_worker_is_seen_by_another(w, second_engine):
    a, b2 = w.worker(), w.worker(second_engine)
    card = w.propose(a)
    assert b2.book.retire(w.p.user_id, FID, card["nonce"])
    assert w.apply(a, card)["outcome"] == "cancelled"
    assert w.pointer()["status"] == "cancelled" and w.apps() == []
    # a cancelled proposal cannot be reopened, even by the schema owner
    with pytest.raises(DBAPIError, match="cannot change"), transaction(w.engine) as conn:
        conn.execute(text(f"UPDATE {PROPS} SET status = 'open' WHERE user_id = :u"),
                     {"u": w.uid})  # fmt: skip


def test_changed_selection_or_acknowledgement_supersedes_the_earlier_approval(w):
    J.proposed_revision(w.seed, w.run)  # a pending revision does not change the source
    d = w.worker()
    first = w.propose(d)
    again = w.propose(d, selected=[])  # the owner unticks every row
    assert again["token"] is None or again["nonce"] != first["nonce"]
    third = w.propose(d)  # ticks it back: a new approval
    assert w.apply(d, first)["outcome"] == "superseded"
    assert w.apply(d, third)["outcome"] == "applied"


def test_unrelated_conversation_and_other_matches_keep_a_valid_proposal(w):
    d = w.worker()
    card = w.propose(d)
    d.book.issue(w.p.user_id, FID + 1, "f" * 32)  # another match's proposal
    assert w.apply(d, card)["outcome"] == "applied"


def test_the_database_clock_expires_a_proposal(w):
    d = w.worker()
    card = w.propose(d)
    with transaction(w.engine) as conn:  # move the stored expiry into the past
        conn.execute(text("SET LOCAL session_replication_role = replica"))
        conn.execute(text(f"UPDATE {PROPS} SET expires_at = now() - interval '1 second' "
                          "WHERE user_id = :u"), {"u": w.uid})  # fmt: skip
    assert w.apply(d, card)["outcome"] == "expired"  # the token itself is still valid
    assert w.view().version == 0 and w.apps() == []
    # an expiry is never extended
    with pytest.raises(DBAPIError, match="generation and expiry"), transaction(w.engine) as conn:
        conn.execute(text(f"UPDATE {PROPS} SET expires_at = now() + interval '1 hour' "
                          "WHERE user_id = :u"), {"u": w.uid})  # fmt: skip


def test_concurrent_proposals_leave_exactly_one_current(w, second_engine):
    a, b2 = w.worker(), w.worker(second_engine)
    gate = threading.Barrier(2)
    cards = {}

    def go(name, d):
        gate.wait(5)
        cards[name] = w.propose(d)

    ts = [threading.Thread(target=go, args=(n, d)) for n, d in (("a", a), ("b", b2))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    ptr = w.pointer()
    assert ptr["generation"] == 2  # both issued, serialised on the pointer row
    current = [n for n, c in cards.items() if c["nonce"] == ptr["nonce"]]
    stale = [n for n in cards if n not in current]
    assert len(current) == 1 and len(stale) == 1
    assert w.apply(a, cards[stale[0]])["outcome"] == "superseded"
    assert w.apply(b2, cards[current[0]])["outcome"] == "applied"


def test_invalidation_waits_for_an_application_in_progress(w, second_engine):
    """Ordering: the apply holds the pointer row (FOR UPDATE) from its first step, so a
    cancellation from another worker waits, then finds the proposal consumed."""
    started, release = threading.Event(), threading.Event()
    a = w.worker(source_lock=_paused_lock(started, release))
    b2 = w.worker(second_engine)
    card = w.propose(a)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("apply", w.apply(a, card)))
    t.start()
    assert started.wait(10)
    c = threading.Thread(target=lambda: out.setdefault(
        "cancel", b2.book.retire(w.p.user_id, FID, card["nonce"])))  # fmt: skip
    c.start()
    assert _waiting(w.engine)  # the cancellation is blocked on the pointer row
    release.set()
    t.join(20)
    c.join(20)
    assert out["apply"]["outcome"] == "applied" and out["cancel"] is False
    assert w.pointer()["status"] == "consumed"


def test_an_application_waits_for_a_cancellation_in_progress(w):
    """Ordering, the other way: a cancellation that holds the pointer first makes the
    apply wait and then refuse; nothing is written."""
    d = w.worker()
    card = w.propose(d)
    holder = w.engine.connect()
    tx = holder.begin()
    ap.set_owner(holder, w.uid)
    holder.execute(text(f"UPDATE {PROPS} SET status = 'cancelled' WHERE user_id = :u"),
                   {"u": w.uid})  # fmt: skip
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("apply", w.apply(d, card)))
    t.start()
    assert _waiting(w.engine)
    tx.commit()
    holder.close()
    t.join(20)
    assert out["apply"]["outcome"] == "cancelled"
    assert w.view().version == 0 and w.apps() == []


def test_concurrent_duplicate_approvals_on_two_workers_write_once(w, second_engine):
    a, b2 = w.worker(), w.worker(second_engine)
    card = w.propose(a)
    gate = threading.Barrier(2)
    out = []

    def go(d):
        gate.wait(5)
        out.append(w.apply(d, card))

    ts = [threading.Thread(target=go, args=(d,)) for d in (a, b2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    kinds = sorted(o["outcome"] for o in out)
    assert kinds == ["applied", "repeated"], out
    assert w.view().version == 1 and len(w.apps()) == 1


# ----------------------------------------------- transactional source protection
def test_a_revision_decision_waits_for_an_application_holding_the_run(w):
    """Apply first: the application holds the run lock, the approval of a pending revision
    (which takes FOR SHARE on the run in its guard) waits and commits afterwards."""
    rev = J.proposed_revision(w.seed, w.run)
    started, release = threading.Event(), threading.Event()
    d = w.worker(source_lock=_paused_lock(started, release))
    card = w.propose(d)  # the original research (the revision is not approved yet)
    out, order = {}, []
    t = threading.Thread(target=lambda: (out.setdefault("apply", w.apply(d, card)),
                                         order.append("apply")))  # fmt: skip
    t.start()
    assert started.wait(10)

    def decide():
        w.seed.decide_revision(w.run.id, rev.seq, user_id=w.uid, decision="approved",
                               at=J.REVISED_AT + timedelta(minutes=5))  # fmt: skip
        order.append("revision")

    r = threading.Thread(target=decide)
    r.start()
    assert _waiting(w.engine)  # the revision decision is blocked by the application
    release.set()
    t.join(20)
    r.join(20)
    assert out["apply"]["outcome"] == "applied" and order == ["apply", "revision"]
    [row] = w.apps()
    assert row["source_kind"] == "research"  # the original, as it was when applied


def test_the_run_lock_conflicts_with_the_database_revision_contract_itself(w):
    """Whatever path decides a revision, the database's own guard takes FOR SHARE on the
    run row (``revisions_guard``). The application's run lock must conflict with that
    lock alone, not only with the repository's stronger lock: a decision written as the
    web role with plain SQL waits for the paused application."""
    rev = J.proposed_revision(w.seed, w.run)
    started, release = threading.Event(), threading.Event()
    d = w.worker(source_lock=_paused_lock(started, release))
    card = w.propose(d)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("apply", w.apply(d, card)))
    t.start()
    assert started.wait(10)
    sql = ("UPDATE match_research.revisions SET decision = 'approved', decided_by = :u, "
           "decided_at = now() WHERE run_id = :r AND seq = :s")  # fmt: skip
    r = threading.Thread(target=lambda: _as(w.engine, WEB, w.uid, sql, u=w.uid, r=w.run.id,
                                             s=rev.seq))  # fmt: skip
    r.start()
    waited = _waiting(w.engine, timeout=3)
    release.set()
    t.join(20)
    r.join(20)
    assert waited, "the revision decision did not wait for the application's run lock"
    assert out["apply"]["outcome"] == "applied"


def test_an_application_rechecks_after_a_revision_decision_that_held_the_run(w):
    """Revision first: a transaction holds the run, a revision approval queues behind it,
    then the application queues behind that. The application's re-check, inside its own
    transaction after the lock, sees the newly approved revision and refuses."""
    rev = J.proposed_revision(w.seed, w.run)
    d = w.worker()
    card = w.propose(d)
    holder = w.engine.connect()
    tx = holder.begin()
    holder.execute(text("SELECT 1 FROM match_research.runs WHERE id = :r FOR NO KEY UPDATE"),
                   {"r": w.run.id})  # fmt: skip
    r = threading.Thread(target=lambda: w.seed.decide_revision(
        w.run.id, rev.seq, user_id=w.uid, decision="approved",
        at=J.REVISED_AT + timedelta(minutes=5)))  # fmt: skip
    r.start()
    assert _waiting(w.engine, 1)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("apply", w.apply(d, card)))
    t.start()
    assert _waiting(w.engine, 2)  # both queued on the run row, revision first
    tx.commit()
    holder.close()
    r.join(20)
    t.join(20)
    assert out["apply"]["outcome"] == "stale", out
    assert w.view().version == 0 and w.apps() == []


def test_a_discussion_write_waits_for_an_application_holding_the_run(w):
    started, release = threading.Event(), threading.Event()
    d = w.worker(source_lock=_paused_lock(started, release))
    card = w.propose(d)
    owner = C.OwnerCollaboration(
        dataclasses.replace(w.p, features=frozenset({"lucy.research"})),
        ResearchService(PostgresResearchRepository(w.engine, user_id=w.uid)),
        PostgresJudgementRepository(w.engine, user_id=w.uid, actor="owner"))  # fmt: skip
    out, order = {}, []
    t = threading.Thread(target=lambda: (out.setdefault("apply", w.apply(d, card)),
                                         order.append("apply")))  # fmt: skip
    t.start()
    assert started.wait(10)
    o = threading.Thread(target=lambda: (owner.open_thread(w.run.id, idempotency_key="t1"),
                                         order.append("thread")))  # fmt: skip
    o.start()
    assert _waiting(w.engine)  # the thread insert waits on the run row
    release.set()
    t.join(20)
    o.join(20)
    assert out["apply"]["outcome"] == "applied" and order == ["apply", "thread"]


def test_source_reads_run_inside_the_application_transaction(w, monkeypatch):
    """The re-check reads through the apply's own connection: the repositories open no
    transaction of their own inside ``ambient.using`` (and refuse another owner)."""

    def no_own_transaction(*a, **k):
        raise AssertionError("the repository opened its own transaction")

    with transaction(w.engine) as conn:
        ap.set_owner(conn, w.uid)
        monkeypatch.setattr(mr_repo, "transaction", no_own_transaction)
        with ambient.using(conn):
            assert ResearchService(PostgresResearchRepository(w.engine, user_id=w.uid)
                                   ).verify(w.run.id) == []  # fmt: skip
            with pytest.raises(ambient.AmbientMismatch):
                PostgresResearchRepository(w.engine, user_id=str(uuid.uuid4())).get(w.run.id)
            with pytest.raises(ambient.AmbientMismatch):
                PostgresResearchRepository(w.engine, user_id=w.uid, db_role=WEB).get(w.run.id)


def test_a_baseline_change_during_the_application_is_ordered_after_it(w):
    """The live baseline lives outside this database: the application records the stamp
    it validated; a baseline that moves afterwards marks the saved view as preserved
    (the existing R3 rule) instead of silently rebasing it."""
    started, release = threading.Event(), threading.Event()
    d = w.worker(source_lock=_paused_lock(started, release))
    card = w.propose(d)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("apply", w.apply(d, card)))
    t.start()
    assert started.wait(10)
    moved = f"1.1|{FID}|1.60|1.10"
    d.box["live"] = dataclasses.replace(w.live, stamp=moved)  # the data moved meanwhile
    release.set()
    t.join(20)
    assert out["apply"]["outcome"] == "applied"
    [row] = w.apps()
    assert row["baseline_stamp"] == w.live.stamp  # what was validated and applied
    later = yv.get_your_view(w.engine, w.p, yv.LiveContext(FID, moved))
    assert later.status in (yv.PRESERVED, yv.INCOMPATIBLE)


# ---------------------------------------------------- idempotency and replay
def test_replay_returns_the_original_receipt_after_every_kind_of_change(w, pg_url, monkeypatch):
    d = w.worker()
    card = w.propose(d)
    first = w.apply(d, card)
    assert first["outcome"] == "applied"
    receipt = {k: first["receipt"][k] for k in ("version_before", "version_after")}

    def check(res):
        assert res["outcome"] == "repeated" and res["repeated"], res
        assert {k: res["receipt"][k] for k in receipt} == receipt
        assert res["receipt"]["slots"] == [{"category": "squad", "side": "home",
                                            "before": "0.00", "after": "-0.05"}]  # fmt: skip

    check(w.apply(d, card))  # an interrupted response, resent
    st = w.view().state
    st["cats"]["squad"]["home"] = -0.20  # the owner edits the Match Lab afterwards
    yv.save_your_view(w.engine, w.p, w.ctx, st, expected_version=1)
    check(w.apply(d, card))  # still the original, not the current view
    assert w.view().version == 2 and w.view().state["cats"]["squad"]["home"] == -0.20
    w.propose(d)  # a newer proposal for the match
    check(w.apply(d, card))
    fresh = make_app_engine(BackendDatabaseSettings(environment="test"), url=pg_url)
    try:  # after a restart, on a new worker
        check(w.apply(w.worker(fresh), card))
    finally:
        fresh.dispose()
    later = time.time() + confirm.TTL_S + 60
    monkeypatch.setattr(confirm.time, "time", lambda: later)
    check(w.apply(d, card))  # after the approval itself has expired
    assert len(w.apps()) == 1 and w.view().version == 2  # never a second write


def test_an_expired_unused_approval_is_refused_and_writes_nothing(w, monkeypatch):
    d = w.worker()
    card = w.propose(d)
    later = time.time() + confirm.TTL_S + 60
    monkeypatch.setattr(confirm.time, "time", lambda: later)
    assert w.apply(d, card)["outcome"] == "expired"
    assert w.view().version == 0 and w.apps() == []


def test_identical_values_saved_independently_are_not_a_receipt(w):
    d = w.worker()
    card = w.propose(d)
    st = yv.zero_state()
    st["cats"]["squad"]["home"] = -0.05  # the owner typed the same numbers themselves
    yv.save_your_view(w.engine, w.p, w.ctx, st, expected_version=0)
    res = w.apply(d, card)
    assert res["outcome"] == "stale" and not res.get("repeated")
    assert w.apps() == []  # no application is claimed


def test_tampered_and_foreign_approvals_are_refused_without_writes(w):
    d = w.worker()
    card = w.propose(d)
    tok = card["token"]
    bad = tok[:-3] + ("AAA" if not tok.endswith("AAA") else "BBB")
    assert d.apply(w.p, "owner", d.research, None, bad)["outcome"] == "invalid"
    assert w.view().version == 0 and w.apps() == []


def test_applying_is_unavailable_without_the_recorder_or_the_shared_book(w):
    box = {"live": w.live}
    for d in (YourViewDesk(w.engine, lambda f: box["live"]),
              YourViewDesk(w.engine, lambda f: box["live"],
                           recorder=ap.PostgresApprovalRecorder(w.engine))):  # fmt: skip
        d.research = Research(w.engine, w.uid)
        card = w.propose(d)
        assert not card["available"]
        assert w.apply(d, card)["outcome"] == "unavailable"
    assert w.view().version == 0 and w.apps() == []


def test_the_app_desk_activates_only_with_the_flag_and_the_schema(w):
    class Backend:
        engine = w.engine

    service = type("S", (), {"backend": Backend()})()
    assert not lucy_your_view.desk(service, None, environ={}).available
    on = lucy_your_view.desk(service, None, environ={lucy_your_view.APPLY_FLAG: "1"})
    assert on.available and on.book.shared  # schema present here: all three pieces


def test_applying_makes_no_research_or_usage_writes(w):
    def counts():
        with w.engine.connect() as conn:
            return [conn.execute(text(f"SELECT count(*) FROM match_research.{t} "
                                      "WHERE run_id = :r"), {"r": w.run.id}).scalar()
                    for t in ("usage_ledger", "revisions")] + [
                conn.execute(text("SELECT count(*) FROM match_research.runs")).scalar()]  # fmt: skip

    before = counts()
    d = w.worker()
    assert w.apply(d, w.propose(d))["outcome"] == "applied"
    assert counts() == before  # no provider call, no charge, no research change


# ------------------------------------------------------------------- retention
def test_applications_follow_the_run_retention_and_never_extend_it(w):
    d = w.worker()
    assert w.apply(d, w.propose(d))["outcome"] == "applied"
    with transaction(w.engine) as conn:  # age the run's unit (not the application)
        conn.execute(text("SET LOCAL session_replication_role = replica"))
        old = "now() - interval '14 months'"
        conn.execute(text(f"UPDATE match_research.runs SET created_at = {old}, "
                          f"completed_at = {old}, revealed_at = NULL WHERE id = :r"),
                     {"r": w.run.id})  # fmt: skip
        conn.execute(text(f"UPDATE match_research.revisions SET created_at = {old}, "
                          f"decided_at = NULL WHERE run_id = :r"), {"r": w.run.id})  # fmt: skip
        conn.execute(text(f"UPDATE match_research.usage_ledger SET at = {old} "
                          "WHERE run_id = :r"), {"r": w.run.id})  # fmt: skip
        conn.execute(text(f"UPDATE {PROPS} SET expires_at = now() - interval '2 days' "
                          "WHERE user_id = :u"), {"u": w.uid})  # fmt: skip
    with w.engine.connect() as conn:
        assert conn.execute(text("SELECT match_research.run_expired(:r)"), {"r": w.run.id}
                            ).scalar()  # the fresh application did not extend it  # fmt: skip
    with transaction(w.engine) as conn:
        dry = mr_repo.purge_expired(conn)
    assert dry["applications"] >= 1 and dry["proposals"] >= 1 and not dry["executed"]
    with transaction(w.engine) as conn:
        done = mr_repo.purge_expired(conn, execute=True)
    assert done["executed"] and done["applications"] >= 1
    assert w.apps() == [] and w.pointer() is None  # applications removed before the run
    with w.engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM match_research.runs WHERE id = :r"),
                            {"r": w.run.id}).scalar() == 0  # fmt: skip


# ------------------------------------------------------------- upgrade/downgrade
def test_upgrade_from_app_0015_and_downgrade_rules(fresh_url):
    migrate.upgrade(fresh_url, "app_0015")
    eng = create_engine(fresh_url, poolclass=pool.NullPool)
    with eng.begin() as conn:
        for role in (WEB, "diski9_research", "anon", "authenticated"):
            conn.execute(text(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE "
                              f"rolname = '{role}') THEN CREATE ROLE {role} NOLOGIN; END IF; "
                              f"END $$;"))  # fmt: skip
    app_eng = make_app_engine(BackendDatabaseSettings(environment="test"), url=fresh_url)
    try:
        w = World(app_eng)
        migrate.upgrade(fresh_url, "app_0016")
        assert w.seed.verify(w.run.id) == []  # existing research unchanged and verified
        with eng.connect() as conn:
            row = conn.execute(text("SELECT * FROM match_research.purge_expired(false)")
                               ).mappings().one()  # fmt: skip
            assert set(row) == {"runs", "revisions", "ledger", "threads", "rounds",
                                "applications", "proposals", "executed"}  # fmt: skip
        d = w.worker()
        w.propose(d)  # a proposal pointer only: short-lived, dropped on downgrade
        migrate.downgrade(fresh_url, "app_0015")
        with eng.connect() as conn:
            assert conn.execute(text(f"SELECT to_regclass('{APPS}')")).scalar() is None
            assert conn.execute(text(f"SELECT to_regclass('{PROPS}')")).scalar() is None
            row = conn.execute(text("SELECT * FROM match_research.purge_expired(false)")
                               ).mappings().one()  # fmt: skip
            assert set(row) == {"runs", "revisions", "ledger", "threads", "rounds", "executed"}
        migrate.upgrade(fresh_url)
        d = w.worker()
        assert w.apply(d, w.propose(d))["outcome"] == "applied"
        with pytest.raises(DBAPIError, match="downgrade refused"):
            migrate.downgrade(fresh_url, "app_0015")
        assert migrate.current(fresh_url) == "app_0016"
        with eng.connect() as conn:
            assert conn.execute(text(f"SELECT count(*) FROM {APPS}")).scalar() == 1
    finally:
        app_eng.dispose()
        eng.dispose()
