"""Phase 9 CP9.5-F4: collaborative judgement persistence on PostgreSQL (``app_0014``).

Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``). Covers:

* the service end to end on the web role with row-level security;
* trusted actor and owner isolation enforced by the database (settings, triggers, RLS)
  and least privilege (grants, browser roles, research role);
* append-only rows, no forks, idempotency, frozen threads, agreement on the current
  snapshot, carry-forward completeness, all in the database;
* races: concurrent appends, concurrent identical retries, a revision approval racing a
  round in both orders, purge racing new activity;
* transactional rollback of a thread with its rounds;
* tampering detected on retrieval;
* retention as one unit with the research, the restricted purge, no cascading deletes;
* upgrade from ``app_0013`` with research present, downgrade rules.
"""

from __future__ import annotations

import re
import sys
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pg_helpers import make_user
from sqlalchemy import create_engine, pool, text
from sqlalchemy.exc import DBAPIError

from diski9.backend.auth.permissions import Principal
from diski9.backend.db import migrate, transaction
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository, purge_expired
from diski9.backend.services import collaboration as C
from diski9.match_research import scenario
from diski9.match_research.lifecycle import ResearchService
from diski9.research_eval import judgement_examples as J

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests.test_phase9_cp95f3r import argument  # noqa: E402

WEB = "diski9_app"
TABLES = ("match_research.judgement_threads", "match_research.judgement_rounds")


# ----------------------------------------------------------------------- helpers
class PgWorld:
    def __init__(self, engine, name="A"):
        self.engine = engine
        with transaction(engine) as conn:
            self.uid = str(make_user(conn))
        self.p = Principal(user_id=uuid.UUID(self.uid), features=frozenset({"lucy.research"}),
                           onboarded=True)  # fmt: skip
        # research seeded through the research repository (maintenance connection)
        self.seed = ResearchService(PostgresResearchRepository(engine, user_id=self.uid))
        _, self.run = J.sealed(name, svc=self.seed, user_id=self.uid)
        self.research = ResearchService(
            PostgresResearchRepository(engine, user_id=self.uid, db_role=WEB)
        )
        self.owner = C.OwnerCollaboration(self.p, self.research, self.repo("owner"))
        self.lucy = C.AssistantCollaboration(self.p, self.research, self.repo("assistant"))

    def repo(self, actor, uid=None):
        return PostgresJudgementRepository(self.engine, user_id=uid or self.uid, actor=actor,
                                           db_role=WEB)  # fmt: skip

    def open(self, key=None):
        return self.owner.open_thread(self.run.id, idempotency_key=key or uuid.uuid4().hex)

    def play(self, steps, view=None):
        view = view or self.open()
        for kind, _a, content in steps:
            view = self.do(view, kind, content)
        return view

    def do(self, view, kind, content, key=None):
        m = {"argument": self.owner.argue, "assessment": self.lucy.assess,
             "agreement": self.owner.agree}[kind]  # fmt: skip
        return m(view["thread_id"], content, idempotency_key=key or uuid.uuid4().hex,
                 expected_parent=view["last_hash"])  # fmt: skip

    def agree(self, view):
        return self.do(view, "agreement", J.agreement(view["current_snapshot"]["snapshot_hash"]))

    def approve_revision(self, at=None):
        self.run = J.approved_revision(self.seed, self.seed.repo.get(self.run.id), at=at)
        return self.run


@pytest.fixture
def w(engine):
    return PgWorld(engine)


def _as(engine, role, user, sql, as_actor=None, **params):
    with engine.connect() as conn, conn.begin():
        conn.execute(text(f'SET LOCAL ROLE "{role}"'))
        if user:
            conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"),
                         {"u": str(user)})  # fmt: skip
        if as_actor:
            conn.execute(text("SELECT set_config('match_research.actor', :a, true)"),
                         {"a": as_actor})  # fmt: skip
        res = conn.execute(text(sql), params)
        return res.all() if res.returns_rows else []


def _owner(engine, sql, **params):
    with transaction(engine) as conn:
        return conn.execute(text(sql), params)


def _count(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def _round_sql(thread, rnd, *, actor=None, key="raw"):
    import json

    return (
        "INSERT INTO match_research.judgement_rounds (thread_id, seq, kind, actor, content, "
        "content_hash, previous_hash, round_hash, idempotency_key) VALUES (:t, :seq, :kind, "
        ":actor, CAST(:content AS jsonb), :ch, :prev, :rh, :key)",
        {"t": thread, "seq": rnd.seq, "kind": rnd.kind, "actor": actor or rnd.actor,
         "content": json.dumps(rnd.content), "ch": rnd.content_hash, "prev": rnd.previous_hash,
         "rh": rnd.round_hash, "key": key},
    )  # fmt: skip


def _next_round(w, view, kind, content):
    """The next round, validated offline but not stored (for direct database tests)."""
    st = w.repo("owner").load(view["thread_id"])
    run = w.research.repo.get(w.run.id)
    t = scenario.append(st.thread, run, w.research.verify(run.id), kind=kind,
                        actor="assistant" if kind == "assessment" else "owner", content=content)  # fmt: skip
    return t.rounds[-1]


# ================================================================ service end to end
def test_threads_persist_and_read_back_verified_on_the_web_role(w):
    v = w.agree(w.play(J.full_agreement()))
    assert [(r["kind"], r["actor"]) for r in v["rounds"]] == [
        ("argument", "owner"), ("assessment", "assistant"), ("agreement", "owner")]  # fmt: skip
    assert v["verification"]["integrity"] == "verified"
    assert v["verification"]["replay"] == "reproduced"
    assert v["verification"]["analytics"] == "reproduced"
    assert w.lucy.read(v["thread_id"]) == v == w.owner.read(v["thread_id"])
    row = _owner(w.engine, "SELECT * FROM match_research.judgement_rounds WHERE thread_id = :t "
                 "AND seq = 2", t=v["thread_id"]).mappings().one()  # fmt: skip
    assert (
        row["actor"] == "assistant" and row["snapshot"]["analytics_hash"] == row["analytics_hash"]
    )
    assert row["snapshot"]["analytics"]["goal_model_version"] == "1.1"
    th = _owner(w.engine, "SELECT * FROM match_research.judgement_threads WHERE id = :t",
                t=v["thread_id"]).mappings().one()  # fmt: skip
    assert th["created_by"] == "owner" and th["approved_revision_at_open"] == 0
    assert th["initial_snapshot_hash"] == th["header"]["initial_snapshot_hash"]


def test_conditional_and_carried_threads_round_trip(w):
    from tests.test_phase9_cp95f3r import FACT_ELEMENTS, FACT_OK, add, cond, lucy

    v = w.play([("argument", "o", argument(elements=FACT_ELEMENTS)),
                ("assessment", "a", lucy("S1", "A1", FACT_OK,
                 [add("J1", "-0.05", ["A1.e2"], conditional=True, conditions=["C1"])],
                 outcome="conditional_agreement", conditions=[cond("C1")]))])  # fmt: skip
    v = w.do(v, "agreement", J.agreement(v["current_snapshot"]["snapshot_hash"],
                                         conditional=True, conditions=["C1"]))  # fmt: skip
    assert v["current_snapshot"]["unconditional"] and v["agreements"][0]["conditional"]
    w.approve_revision()
    c = w.owner.carry_forward(v["thread_id"], idempotency_key="cf-" + v["thread_id"])
    s = c["current_snapshot"]
    assert [p["id"] for p in s["pending_reassessment"]] == ["J1"] and s["active_layer"] == []
    assert s["unconditional"] is None  # pending conditional items never enter the numbers
    assert w.owner.read(c["thread_id"])["verification"]["replay"] == "reproduced"
    assert w.owner.read(v["thread_id"])["status"] == "anchor_superseded"


# =============================================================== identity and isolation
def test_the_database_binds_each_row_to_the_trusted_actor(w):
    v = w.play(J.full_agreement())
    agree = _next_round(w, v, "agreement", J.agreement(v["current_snapshot"]["snapshot_hash"]))
    sql, params = _round_sql(v["thread_id"], agree)
    with pytest.raises(DBAPIError, match="needs the trusted owner"):  # Lucy's transaction
        _as(w.engine, WEB, w.uid, sql, as_actor="assistant", **params)
    with pytest.raises(DBAPIError, match="needs the trusted owner"):  # no actor established
        _as(w.engine, WEB, w.uid, sql, **params)
    with pytest.raises(DBAPIError, match="check constraint"):  # an agreement as Lucy's
        sql2, p2 = _round_sql(v["thread_id"], agree, actor="assistant")
        _as(w.engine, WEB, w.uid, sql2, as_actor="assistant", **p2)
    with pytest.raises(C.StoreRefused):  # the repository refuses before the database
        w.repo("assistant").append_round(v["thread_id"], agree, "x")
    with pytest.raises(C.StoreRefused):
        w.repo("assistant").insert_thread(w.repo("owner").load(v["thread_id"]))
    _as(w.engine, WEB, w.uid, sql, as_actor="owner", **params)  # positive control
    assert len(w.owner.read(v["thread_id"])["agreements"]) == 1


def test_only_the_owner_opens_a_thread_in_the_database(w):
    fresh = scenario.open_thread(w.research.repo.get(w.run.id), [])
    stored = C.StoredThread(fresh.header["thread_id"], w.uid, w.run.id, None, fresh,
                            "k-" + uuid.uuid4().hex)  # fmt: skip
    repo = w.repo("owner")
    for actor in ("assistant", None):  # the trigger itself, below the repository's check
        with (
            pytest.raises(DBAPIError, match="only the owner opens a thread"),
            transaction(w.engine) as conn,
        ):
            conn.execute(text(f'SET LOCAL ROLE "{WEB}"'))
            conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"),
                         {"u": w.uid})  # fmt: skip
            if actor:
                conn.execute(text("SELECT set_config('match_research.actor', :a, true)"),
                             {"a": actor})  # fmt: skip
            repo._insert_thread(conn, stored)
    with pytest.raises(C.StoreRefused):
        w.repo("assistant").insert_thread(stored)


def test_the_stored_thread_id_is_the_one_in_its_header(w):
    fresh = scenario.open_thread(w.research.repo.get(w.run.id), [])
    other_id = str(uuid.uuid4())
    with pytest.raises(C.StoreRefused, match="check constraint"):
        w.repo("owner").insert_thread(C.StoredThread(other_id, w.uid, w.run.id, None, fresh,
                                                     uuid.uuid4().hex))  # fmt: skip


def test_a_round_with_a_skipped_sequence_is_refused(w):
    v = w.play(J.full_agreement()[:1])
    st = w.repo("owner").load(v["thread_id"])
    gap = scenario._round(
        st.thread.header_hash, 3, "argument", "owner", argument("A5"), st.thread.last_hash, None
    )  # right parent, wrong seq
    with pytest.raises(C.StaleParent):
        w.repo("owner").append_round(v["thread_id"], gap, "gap")
    assert [r["seq"] for r in w.owner.read(v["thread_id"])["rounds"]] == [1]


def test_row_level_security_isolates_owners(w, engine):
    v = w.play(J.full_agreement())
    other = PgWorld(engine)
    with pytest.raises(C.NotFound):
        other.owner.read(v["thread_id"])
    with pytest.raises(C.NotFound):
        other.repo("owner").load(v["thread_id"])
    assert _as(engine, WEB, other.uid, "SELECT count(*) FROM match_research.judgement_threads "
               "WHERE id = :t", t=v["thread_id"])[0][0] == 0  # fmt: skip
    assert _as(engine, WEB, other.uid, "SELECT count(*) FROM match_research.judgement_rounds "
               "WHERE thread_id = :t", t=v["thread_id"])[0][0] == 0  # fmt: skip
    rnd = _next_round(w, v, "argument", argument("A9"))
    sql, params = _round_sql(v["thread_id"], rnd)
    with pytest.raises(DBAPIError):  # another owner cannot add to the thread
        _as(engine, WEB, other.uid, sql, as_actor="owner", **params)
    # nor open a thread on this owner's run, even naming this owner as the user
    fresh = scenario.open_thread(w.research.repo.get(w.run.id), [])
    for uid in (other.uid, w.uid):
        with pytest.raises((C.StoreRefused, DBAPIError, C.NotFound)):
            PostgresJudgementRepository(engine, user_id=other.uid, actor="owner",
                                        db_role=WEB).insert_thread(
                C.StoredThread(fresh.header["thread_id"], uid, w.run.id, None, fresh,
                               uuid.uuid4().hex))  # fmt: skip


@pytest.mark.parametrize(
    ("role", "sql"),
    [
        (WEB, "UPDATE match_research.judgement_rounds SET kind = kind"),
        (WEB, "UPDATE match_research.judgement_threads SET header = header"),
        (WEB, "DELETE FROM match_research.judgement_rounds"),
        (WEB, "DELETE FROM match_research.judgement_threads"),
        (WEB, "TRUNCATE match_research.judgement_rounds"),
        ("diski9_research", "SELECT count(*) FROM match_research.judgement_threads"),
        ("diski9_research", "SELECT count(*) FROM match_research.judgement_rounds"),
        ("anon", "SELECT count(*) FROM match_research.judgement_threads"),
        ("authenticated", "SELECT count(*) FROM match_research.judgement_rounds"),
        (WEB, "SELECT * FROM match_research.purge_expired(false)"),
    ],
)
def test_runtime_roles_have_only_select_and_insert(engine, role, sql):
    with pytest.raises(DBAPIError, match="permission denied"):
        _as(engine, role, uuid.uuid4(), sql)


def test_rows_are_append_only_even_for_the_schema_owner(w):
    v = w.play(J.full_agreement())
    for sql, msg in (
        ("UPDATE match_research.judgement_rounds SET content = content WHERE thread_id = :t",
         "append-only"),
        ("UPDATE match_research.judgement_threads SET header = header WHERE id = :t",
         "append-only"),
        ("DELETE FROM match_research.judgement_rounds WHERE thread_id = :t", "within retention"),
        ("DELETE FROM match_research.judgement_threads WHERE id = :t", "within retention"),
        ("TRUNCATE match_research.judgement_rounds", "TRUNCATE is not allowed"),
        ("TRUNCATE match_research.judgement_threads", "TRUNCATE is not allowed|cannot truncate"),
    ):  # fmt: skip
        with pytest.raises(DBAPIError, match=msg):
            _owner(w.engine, sql, t=v["thread_id"])


def test_the_judgement_repository_never_writes_anything_else():
    src = Path(__file__).resolve().parents[2] / "src/diski9/backend/repositories/judgement.py"
    sql = " ".join(re.findall(r'"([^"]*)"', src.read_text())).upper()
    assert "UPDATE " not in sql and "DELETE " not in sql and "TRUNCATE" not in sql
    assert set(re.findall(r"INSERT INTO ([A-Z_.]+)", sql)) == {
        "MATCH_RESEARCH.JUDGEMENT_THREADS", "MATCH_RESEARCH.JUDGEMENT_ROUNDS"}  # fmt: skip


def test_research_your_view_and_portfolios_are_untouched(w):
    tables = ("app.your_view_adjustments", "app.portfolio_drafts", "app.submissions",
              "app.entries", "match_research.revisions")  # fmt: skip
    before = {t: _count(w.engine, f"SELECT count(*) FROM {t}") for t in tables}
    rec = _count(w.engine, "SELECT record_hash FROM match_research.runs WHERE id = :i", i=w.run.id)
    w.agree(w.play(J.full_agreement()))
    assert {t: _count(w.engine, f"SELECT count(*) FROM {t}") for t in tables} == before
    assert _count(w.engine, "SELECT record_hash FROM match_research.runs WHERE id = :i",
                  i=w.run.id) == rec  # fmt: skip
    assert w.research.verify(w.run.id) == []


# ================================================================ database rules
def test_forks_stale_parents_and_reused_keys_are_refused_by_the_database(w):
    v = w.play(J.full_agreement()[:1])
    r1 = _next_round(w, v, "argument", argument("A5"))
    r2 = _next_round(w, v, "argument", argument("A6"))  # same parent
    w.repo("owner").append_round(v["thread_id"], r1, "k1")
    with pytest.raises(C.StaleParent):
        w.repo("owner").append_round(v["thread_id"], r2, "k2")
    v2 = w.owner.read(v["thread_id"])
    r3 = _next_round(w, v2, "argument", argument("A7"))
    with pytest.raises(C.IdempotencyConflict):
        w.repo("owner").append_round(v["thread_id"], r3, "k1")
    assert [r["seq"] for r in w.owner.read(v["thread_id"])["rounds"]] == [1, 2]


def test_an_agreement_must_name_the_current_snapshot_in_the_database(w):
    v = w.play(J.full_agreement()[:1])
    old = v["current_snapshot"]["snapshot_hash"]
    v = w.do(v, "assessment", J.full_agreement()[1][2])
    st = w.repo("owner").load(v["thread_id"])
    stale = scenario._round(st.thread.header_hash, 3, "agreement", "owner", J.agreement(old),
                            st.thread.last_hash, None)  # fmt: skip
    sql, params = _round_sql(v["thread_id"], stale)
    with pytest.raises(DBAPIError, match="names the current snapshot"):
        _as(w.engine, WEB, w.uid, sql, as_actor="owner", **params)


def test_a_thread_and_its_rounds_are_written_together_or_not_at_all(w):
    v = w.agree(w.play(J.full_agreement()))
    w.approve_revision()
    src = w.repo("owner").load(v["thread_id"])
    run = w.research.repo.get(w.run.id)
    new = scenario.carry_forward(src.thread, run, w.research.verify(run.id), anchor=1)
    r = new.rounds[0]
    broken = scenario.Thread(new.header, new.header_hash, new.initial_snapshot,
                             (scenario.Round(r.seq, r.kind, r.actor, r.content, r.content_hash,
                                             "0" * 64, r.snapshot, r.round_hash),))  # fmt: skip
    tid = new.header["thread_id"]
    with pytest.raises(C.StaleParent):  # the round fails, so the thread is rolled back
        w.repo("owner").insert_thread(C.StoredThread(tid, w.uid, w.run.id, src.id, broken,
                                                     "cf-x", ("cf-r",)))  # fmt: skip
    assert _count(w.engine, "SELECT count(*) FROM match_research.judgement_threads "
                  "WHERE id = :t", t=tid) == 0  # fmt: skip
    without = scenario.Thread(new.header, new.header_hash, new.initial_snapshot, ())
    with pytest.raises(C.StoreRefused, match="no carry-forward round"):  # deferred check
        w.repo("owner").insert_thread(C.StoredThread(tid, w.uid, w.run.id, src.id, without,
                                                     "cf-y"))  # fmt: skip
    assert _count(w.engine, "SELECT count(*) FROM match_research.judgement_threads "
                  "WHERE id = :t", t=tid) == 0  # fmt: skip
    c = w.owner.carry_forward(v["thread_id"], idempotency_key="cf-ok")
    with pytest.raises(C.AlreadyCarriedForward):  # once per source, also in the database
        w.repo("owner").insert_thread(C.StoredThread(tid, w.uid, w.run.id, src.id,
                                                     new, "cf-z", ("cf-z1",)))  # fmt: skip
    assert w.owner.read(c["thread_id"])["carried_from"]["thread_id"] == v["thread_id"]


def test_a_thread_prepared_before_an_approval_is_refused_after_it(w):
    run = w.research.repo.get(w.run.id)
    prepared = scenario.open_thread(run, [])
    w.approve_revision()
    with pytest.raises(C.StoreRefused, match="stale_anchor"):
        w.repo("owner").insert_thread(C.StoredThread(prepared.header["thread_id"], w.uid,
                                                     w.run.id, None, prepared, uuid.uuid4().hex))  # fmt: skip


# ======================================================================== races
def _race(*fns):
    out, barrier = [None] * len(fns), threading.Barrier(len(fns))

    def go(i, fn):
        barrier.wait()
        try:
            out[i] = ("ok", fn())
        except Exception as exc:  # noqa: BLE001 - recorded for the assertion
            out[i] = ("err", exc)

    ts = [threading.Thread(target=go, args=(i, f)) for i, f in enumerate(fns)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


def test_concurrent_appends_cannot_fork(w):
    v = w.play(J.full_agreement()[:1])
    rounds = [_next_round(w, v, "argument", argument(f"A{i + 5}")) for i in range(4)]
    out = _race(*[lambda r=r, i=i: w.repo("owner").append_round(v["thread_id"], r, f"c{i}")
                  for i, r in enumerate(rounds)])  # fmt: skip
    assert sum(o[0] == "ok" for o in out) == 1
    assert all(isinstance(o[1], C.StaleParent) for o in out if o[0] == "err")
    assert [r["seq"] for r in w.owner.read(v["thread_id"])["rounds"]] == [1, 2]


def test_concurrent_identical_retries_store_one_round(w):
    v = w.play(J.full_agreement()[:1])
    content = J.full_agreement()[1][2]
    out = _race(*[lambda: w.lucy.assess(v["thread_id"], content, idempotency_key="same",
                                        expected_parent=v["last_hash"])] * 3)  # fmt: skip
    assert all(o[0] == "ok" for o in out), out
    assert _count(w.engine, "SELECT count(*) FROM match_research.judgement_rounds "
                  "WHERE thread_id = :t", t=v["thread_id"]) == 2  # fmt: skip


def _decide_in_open_transaction(w, hold_s):
    """Approve a proposed revision through the research repository's transaction, holding
    it open for ``hold_s`` seconds after the decision (the run row stays locked)."""
    run = w.seed.repo.get(w.run.id)
    proposed = J.proposed_revision(w.seed, run)
    eng = w.engine

    def approve():
        with transaction(eng) as conn:
            conn.execute(text("SELECT 1 FROM match_research.runs WHERE id = :i FOR UPDATE"),
                         {"i": run.id})  # fmt: skip
            conn.execute(text("UPDATE match_research.revisions SET decision = 'approved', "
                              "decided_by = :u, decided_at = :at WHERE run_id = :r AND seq = :s"),
                         {"u": w.uid, "at": J.REVISED_AT + timedelta(minutes=5), "r": run.id,
                          "s": proposed.seq})  # fmt: skip
            time.sleep(hold_s)

    return approve


def test_a_round_waits_for_a_concurrent_approval_and_is_then_refused(w):
    v = w.play(J.full_agreement()[:1])
    rnd = _next_round(w, v, "argument", argument("A5"))
    approve = _decide_in_open_transaction(w, 0.8)
    t = threading.Thread(target=approve)
    t.start()
    time.sleep(0.3)  # the approval holds the run lock
    with pytest.raises(C.ThreadFrozen):
        w.repo("owner").append_round(v["thread_id"], rnd, "late")
    t.join()
    assert len(w.owner.read(v["thread_id"])["rounds"]) == 1
    assert w.owner.read(v["thread_id"])["status"] == "anchor_superseded"


def test_a_round_committed_before_the_approval_stands_and_the_thread_then_freezes(w):
    v = w.play(J.full_agreement()[:1])
    rnd = _next_round(w, v, "argument", argument("A5"))
    approve = _decide_in_open_transaction(w, 0)
    done = threading.Event()
    with transaction(w.engine) as conn:  # the round's transaction holds the run lock
        conn.execute(text(f'SET LOCAL ROLE "{WEB}"'))
        conn.execute(text("SELECT set_config('match_research.user_id', :u, true), "
                          "set_config('match_research.actor', 'owner', true)"), {"u": w.uid})  # fmt: skip
        sql, params = _round_sql(v["thread_id"], rnd, key="first")
        conn.execute(text(sql), params)
        t = threading.Thread(target=lambda: (approve(), done.set()))
        t.start()
        time.sleep(0.4)
        assert not done.is_set()  # the approval waits for the round's transaction
    t.join()
    assert done.is_set()
    r = w.owner.read(v["thread_id"])
    assert len(r["rounds"]) == 2 and r["status"] == "anchor_superseded"


# ===================================================================== tampering
@pytest.mark.parametrize("column", ["content", "analytics"])
def test_tampered_rows_are_refused_on_retrieval(w, column):
    v = w.play(J.full_agreement())
    path = "'{rationale}', '\"edited\"'" if column == "content" else \
        "'{analytics,scenario,fair_odds,home}', '\"1.01\"'"  # fmt: skip
    target = "content" if column == "content" else "snapshot"
    with transaction(w.engine) as conn:  # a privileged maintenance user bypasses the guard
        conn.execute(text("ALTER TABLE match_research.judgement_rounds "
                          "DISABLE TRIGGER judgement_rounds_guard"))  # fmt: skip
        conn.execute(text(f"UPDATE match_research.judgement_rounds SET {target} = "
                          f"jsonb_set({target}, {path}) WHERE thread_id = :t AND seq = 2"),
                     {"t": v["thread_id"]})  # fmt: skip
        conn.execute(text("ALTER TABLE match_research.judgement_rounds "
                          "ENABLE TRIGGER judgement_rounds_guard"))  # fmt: skip
    with pytest.raises(C.ThreadUnverified):
        w.owner.read(v["thread_id"])


# ===================================================================== retention
def _age(engine, run_id, days):
    """Backdate a whole unit (maintenance only, guards disabled)."""
    with transaction(engine) as conn:
        for tbl, trg in (("runs", "runs_guard"), ("revisions", "revisions_guard"),
                         ("judgement_threads", "judgement_threads_guard"),
                         ("judgement_rounds", "judgement_rounds_guard")):  # fmt: skip
            conn.execute(text(f"ALTER TABLE match_research.{tbl} DISABLE TRIGGER {trg}"))
        at = datetime.now(UTC) - timedelta(days=days)
        conn.execute(text("UPDATE match_research.runs SET created_at = :a, completed_at = :a, "
                          "requested_at = :a - interval '1 minute', "
                          "as_of = :a - interval '2 minutes', "
                          "kickoff_at = :a + interval '1 day' WHERE id = :r"),
                     {"a": at, "r": run_id})  # fmt: skip
        conn.execute(text("UPDATE match_research.revisions SET created_at = :a, decided_at = "
                          "CASE WHEN decided_at IS NULL THEN NULL ELSE :a END WHERE run_id = :r"),
                     {"a": at, "r": run_id})  # fmt: skip
        conn.execute(text("UPDATE match_research.judgement_threads SET created_at = :a "
                          "WHERE run_id = :r"), {"a": at, "r": run_id})  # fmt: skip
        conn.execute(text("UPDATE match_research.judgement_rounds j SET created_at = :a FROM "
                          "match_research.judgement_threads t WHERE t.id = j.thread_id AND "
                          "t.run_id = :r"), {"a": at, "r": run_id})  # fmt: skip
        for tbl, trg in (("runs", "runs_guard"), ("revisions", "revisions_guard"),
                         ("judgement_threads", "judgement_threads_guard"),
                         ("judgement_rounds", "judgement_rounds_guard")):  # fmt: skip
            conn.execute(text(f"ALTER TABLE match_research.{tbl} ENABLE TRIGGER {trg}"))


def _units(engine, run_id):
    return (
        _count(engine, "SELECT count(*) FROM match_research.runs WHERE id = :r", r=run_id),
        _count(engine, "SELECT count(*) FROM match_research.judgement_threads WHERE run_id = :r",
               r=run_id),
        _count(engine, "SELECT count(*) FROM match_research.judgement_rounds j JOIN "
               "match_research.judgement_threads t ON t.id = j.thread_id WHERE t.run_id = :r",
               r=run_id),
    )  # fmt: skip


def test_judgement_expires_with_its_research_as_one_unit(engine):
    old, kept = PgWorld(engine), PgWorld(engine)
    v = old.agree(old.play(J.full_agreement()))
    old.approve_revision()
    old.owner.carry_forward(v["thread_id"], idempotency_key="cf-old")  # source + carried
    kept.play(J.full_agreement())
    _age(engine, old.run.id, 13 * 31 + 3)
    _age(engine, kept.run.id, 13 * 31 + 3)
    # recent judgement activity keeps the research alive: one fresh round on kept
    kv = kept.owner.read(kept.owner.threads_for_run(kept.run.id)[0])
    kept.do(kv, "agreement", J.agreement(kv["current_snapshot"]["snapshot_hash"]))
    with pytest.raises(DBAPIError, match="within retention"):
        _owner(engine, "DELETE FROM match_research.judgement_rounds j USING "
               "match_research.judgement_threads t WHERE t.id = j.thread_id AND t.run_id = :r",
               r=kept.run.id)  # fmt: skip
    assert _units(engine, old.run.id) == (1, 2, 4)
    with pytest.raises(DBAPIError, match="foreign key"):  # never cascades from the run
        _owner(engine, "DELETE FROM match_research.runs WHERE id = :r", r=old.run.id)
    with transaction(engine) as conn:
        dry = purge_expired(conn)
    assert dry["executed"] is False and dry["threads"] >= 2 and dry["rounds"] >= 4
    assert _units(engine, old.run.id) == (1, 2, 4)  # a dry run deletes nothing
    with transaction(engine) as conn:
        done = purge_expired(conn, execute=True)
    assert done["executed"] and done["threads"] == dry["threads"]
    assert _units(engine, old.run.id) == (0, 0, 0)  # source and carried thread together
    assert _units(engine, kept.run.id) == (1, 1, 3)  # kept by its recent round


def test_purge_waits_for_new_activity_and_keeps_the_unit(engine):
    w = PgWorld(engine)
    v = w.play(J.full_agreement())
    _age(engine, w.run.id, 13 * 31 + 3)
    rnd = _next_round(w, v, "agreement", J.agreement(v["current_snapshot"]["snapshot_hash"]))
    result = {}
    with transaction(engine) as conn:  # a new round, not yet committed, holds the run lock
        conn.execute(text(f'SET LOCAL ROLE "{WEB}"'))
        conn.execute(text("SELECT set_config('match_research.user_id', :u, true), "
                          "set_config('match_research.actor', 'owner', true)"), {"u": w.uid})  # fmt: skip
        sql, params = _round_sql(v["thread_id"], rnd, key="fresh")
        conn.execute(text(sql), params)

        def purge():
            try:
                with transaction(engine) as c2:
                    result["done"] = purge_expired(c2, execute=True)
            except Exception as exc:  # noqa: BLE001 - recorded for the assertion
                result["error"] = exc

        t = threading.Thread(target=purge)
        t.start()
        time.sleep(0.4)
        assert "done" not in result  # the purge waits on the locked run
    t.join()
    # the purge completed (it recomputed the expired set after the lock) and kept the unit
    assert "error" not in result and result["done"]["executed"]
    assert _units(engine, w.run.id) == (1, 1, 3)  # the unit is kept, with the new round


# ===================================================================== migration
def test_upgrade_from_app_0013_with_research_and_downgrade_rules(fresh_url):
    migrate.upgrade(fresh_url, "app_0013")
    eng = create_engine(fresh_url, poolclass=pool.NullPool)
    with eng.begin() as conn:
        for role in (WEB, "diski9_research", "anon", "authenticated"):
            conn.execute(text(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE "
                              f"rolname = '{role}') THEN CREATE ROLE {role} NOLOGIN; END IF; "
                              f"END $$;"))  # fmt: skip
        uid = str(make_user(conn))
    seed = ResearchService(PostgresResearchRepository(eng, user_id=uid))
    _, run = J.sealed("A", svc=seed, user_id=uid)
    migrate.upgrade(fresh_url, "app_0014")  # this step's migration (app_0015 follows)
    assert migrate.current(fresh_url) == "app_0014"
    assert seed.verify(run.id) == []  # existing research unchanged and verified
    with eng.connect() as conn:  # the purge now covers the judgement tables
        row = conn.execute(text("SELECT * FROM match_research.purge_expired(false)")).mappings()
        assert set(row.one()) == {"runs", "revisions", "ledger", "threads", "rounds", "executed"}
    migrate.downgrade(fresh_url, "app_0013")  # no judgement rows: allowed
    with eng.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('match_research.judgement_threads')")
                            ).scalar() is None  # fmt: skip
        row = (
            conn.execute(text("SELECT * FROM match_research.purge_expired(false)")).mappings().one()
        )
        assert set(row) == {"runs", "revisions", "ledger", "executed"}  # app_0013 restored
    migrate.upgrade(fresh_url)
    p = Principal(user_id=uuid.UUID(uid), features=frozenset({"lucy.research"}), onboarded=True)
    owner = C.OwnerCollaboration(p, ResearchService(PostgresResearchRepository(eng, user_id=uid)),
                                 PostgresJudgementRepository(eng, user_id=uid, actor="owner"))  # fmt: skip
    owner.open_thread(run.id, idempotency_key="m1")
    with pytest.raises(DBAPIError, match="downgrade refused"):
        migrate.downgrade(fresh_url, "app_0013")
    assert migrate.current(fresh_url) == "app_0014"
    assert _count(eng, "SELECT count(*) FROM match_research.judgement_threads") == 1
    eng.dispose()


def test_several_threads_may_share_an_anchor(w):
    """Incompatible conditional views go in separate threads from the same anchor: each
    thread's header carries its own id, so their chains never collide."""
    a = w.play(J.full_agreement())
    b = w.play(J.full_agreement())
    assert a["thread_id"] != b["thread_id"] and a["header_hash"] != b["header_hash"]
    assert a["rounds"][1]["round_hash"] != b["rounds"][1]["round_hash"]
    assert a["current_snapshot"]["snapshot_hash"] == b["current_snapshot"]["snapshot_hash"]
    assert sorted(w.owner.threads_for_run(w.run.id)) == sorted([a["thread_id"], b["thread_id"]])


def test_timestamps_are_the_database_clock(w):
    """A client-supplied created_at (which would move retention) is replaced."""
    v = w.play(J.full_agreement()[:1])
    rnd = _next_round(w, v, "argument", argument("A5"))
    sql, params = _round_sql(v["thread_id"], rnd, key="ts")
    sql = sql.replace("idempotency_key)", "idempotency_key, created_at)").replace(
        ":key)", ":key, '2099-01-01')"
    )
    _as(w.engine, WEB, w.uid, sql, as_actor="owner", **params)
    assert _count(w.engine, "SELECT max(created_at) < now() + interval '1 minute' FROM "
                  "match_research.judgement_rounds WHERE thread_id = :t", t=v["thread_id"])  # fmt: skip


# ======================================================== F4 close-out clarifications
def test_transaction_settings_never_leak_across_pooled_connections(w, pg_url):
    """Owner, actor and role settings are transaction-local: after a success, a refused
    change (exception) and a rollback, the same pooled connection carries none of them."""
    eng = create_engine(pg_url, pool_size=1, max_overflow=0)  # one connection, always reused
    try:
        repo = PostgresJudgementRepository(eng, user_id=w.uid, actor="assistant", db_role=WEB)
        v = w.play(J.full_agreement()[:1])

        def residue():
            with eng.connect() as conn:
                return tuple(conn.execute(text(
                    "SELECT match_research.current_user_id(), match_research.current_actor(), "
                    "current_user = session_user")).one())  # fmt: skip

        repo.load(v["thread_id"])  # success
        assert residue() == (None, None, True)
        stale = _next_round(w, v, "argument", argument("A5"))
        bad = scenario.Round(stale.seq, stale.kind, "assistant", *[
            getattr(stale, f) for f in ("content", "content_hash", "previous_hash", "snapshot",
                                        "round_hash")])  # fmt: skip
        with pytest.raises(C.StoreRefused):  # refused by the database (exception)
            repo.append_round(v["thread_id"], bad, "leak")
        assert residue() == (None, None, True)
        with pytest.raises(RuntimeError), repo._tx():  # rolled back by the caller
            raise RuntimeError("abort")
        assert residue() == (None, None, True)
    finally:
        eng.dispose()


def test_reading_does_not_extend_retention_but_new_rounds_do(w):
    v = w.play(J.full_agreement())
    _age(w.engine, w.run.id, 400)

    def last():
        return _count(w.engine, "SELECT match_research.run_last_activity(:r)", r=w.run.id)

    before = last()
    w.owner.read(v["thread_id"])
    w.lucy.read(v["thread_id"])
    w.owner.threads_for_run(w.run.id)
    w.research.research_summary(w.run.id)
    assert last() == before  # passive viewing writes nothing
    w.agree(w.owner.read(v["thread_id"]))
    assert last() > before  # a substantive new round extends the unit


def test_carry_forward_chains_across_successive_revisions_in_the_database(w):
    v1 = w.agree(w.play(J.full_agreement()))
    w.approve_revision()
    t2 = w.owner.carry_forward(v1["thread_id"], idempotency_key="cf1-" + v1["thread_id"])
    w.approve_revision(at=J.REVISED_AT + timedelta(hours=2))
    t3 = w.owner.carry_forward(t2["thread_id"], idempotency_key="cf2-" + v1["thread_id"])
    assert t3["anchor"]["seq"] == 2 and t3["carried_from"]["thread_id"] == t2["thread_id"]
    assert w.owner.read(t3["thread_id"])["verification"]["replay"] == "reproduced"
