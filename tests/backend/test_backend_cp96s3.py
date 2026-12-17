"""CP9.6 Stage 3 confirmation safeguards on real PostgreSQL (plan §4, §4.1, §4A C and G).

Two separately pooled engines stand in for two web processes; every race starts its
participants together (a barrier) and is decided by the database, never by one process:

* the latest-reply check shares the conversation writers' advisory lock (G1);
* one confirmation records one argument round across processes (C1, C2);
* two different confirmations of the same displayed state: one wins, the other is stale;
* a confirmation's ledger identifier can reserve once, ever (single use, even after its
  attempt settled or failed), and the in-flight guard admits one paid attempt per
  argument at a time (G2, separate from single use);
* agreement and revision decisions are single-use under concurrency (C6, D6).

Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``).
"""

from __future__ import annotations

import sys
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from pg_helpers import make_user
from sqlalchemy import text

from diski9.backend.auth.permissions import Principal
from diski9.backend.db import BackendDatabaseSettings, make_app_engine, transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.lucy import confirm
from diski9.lucy.collaboration import JudgementDesk
from diski9.lucy.history import StaleReply
from diski9.lucy.locks import PgLocks
from diski9.lucy.sessions import Turn
from diski9.match_research.lifecycle import ResearchService
from diski9.research_eval import builders as B
from diski9.research_eval import judgement_examples as J
from diski9.research_service.settings import TrustedOwner

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_c3m_settlement import res  # noqa: E402
from tests.backend.test_backend_research_budget import in_threads as _in_threads  # noqa: E402


def in_threads(n, fn):
    """Start ``n`` calls together; their return values (an exception fails the test)."""
    out = _in_threads(n, fn)
    for status, value in out:
        if status != "ok":
            raise value
    return [value for _, value in out]


WEB = "diski9_app"
FIXTURE = 9001


@pytest.fixture(scope="module")
def engine2(pg_url):
    eng = make_app_engine(BackendDatabaseSettings(environment="test", lock_timeout_ms=5000),
                          url=pg_url)  # fmt: skip
    yield eng
    eng.dispose()


def setup(engine):
    with transaction(engine) as conn:
        uid = str(make_user(conn))
    p = Principal(user_id=uuid.UUID(uid), features=frozenset({"lucy.research"}), onboarded=True)
    owner = TrustedOwner(uid, established_by="server_session")
    seed = ResearchService(PostgresResearchRepository(engine, user_id=uid))
    _, run = J.sealed("A", svc=seed, user_id=uid)
    return uid, p, owner, run


def desk(engine):
    rt = SimpleNamespace(repo_for=lambda o: PostgresResearchRepository(
        engine, user_id=o.user_id, db_role=WEB), clock=lambda: datetime.now(UTC))  # fmt: skip
    return JudgementDesk(rt, provider=None, locks=PgLocks(engine),
                         store=lambda u, actor: PostgresJudgementRepository(
                             engine, user_id=u, actor=actor, db_role=WEB))  # fmt: skip


def draft_for(run) -> dict:
    cat = next(c for c in run.record["proposal"]["categories"] if c.get("effects"))
    eff = cat["effects"][0]
    return {"v": "draft/1", "fixture_id": FIXTURE, "run_id": run.id,
            "anchor": {"kind": "original", "seq": None}, "area": cat["key"],
            "side": eff["side"], "semantics": "replace", "direction": "down",
            "value": "-0.30", "current": str(eff["value"]),
            "research_ref": f"categories.{cat['key']}.effects[0]",
            "event_key": eff.get("event_key"), "point": "I think it matters more.",
            "kind": None, "source": None, "condition": None}  # fmt: skip


def claims(uid, run, *, act="challenge", **kw):
    tok = confirm.mint(act=act, user_id=uid, fixture_id=FIXTURE, reply_seq=kw.pop("seq", 2),
                       run_id=run.id, **kw)  # fmt: skip
    return confirm.verify(tok, user_id=uid)


def rounds(engine, uid):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT r.kind FROM match_research.judgement_rounds r JOIN "
            "match_research.judgement_threads t ON t.id = r.thread_id WHERE t.user_id = :u "
            "ORDER BY r.seq"), {"u": uid}).scalars().all()  # fmt: skip


# ----------------------------------------------------------------- G1 / C3
def test_latest_reply_check_shares_the_conversation_writer_lock(engine, engine2):
    uid, *_ = setup(engine)
    a = PostgresConversationStore(engine, db_role=WEB).bind(uid)
    b = PostgresConversationStore(engine2, db_role=WEB).bind(uid)
    seqs = a.append(FIXTURE, [Turn("owner", "q", datetime.now(UTC)),
                              Turn("lucy", "a", datetime.now(UTC))])  # fmt: skip
    assert seqs == [1, 2] and a.latest_reply_seq(FIXTURE) == 2
    order, done = [], threading.Event()

    def writer():  # another process writes a conversation turn during the action
        b.append(FIXTURE, [Turn("lucy", "newer reply", datetime.now(UTC))])
        order.append("write")
        done.set()

    with a.guard(FIXTURE, 2):  # the confirmation's check and action
        t = threading.Thread(target=writer)
        t.start()
        time.sleep(0.5)
        assert not done.is_set()  # the write waits for the same advisory lock
        order.append("action")
    t.join(10)
    assert order == ["action", "write"]
    with pytest.raises(StaleReply), a.guard(FIXTURE, 2):  # the card's reply is no longer
        pass  # the newest
    with b.guard(FIXTURE, 3):  # the newer card is valid, from either process
        pass


def test_a_reply_committed_first_makes_the_confirmation_stale(engine, engine2):
    uid, p, owner, run = setup(engine)
    a = PostgresConversationStore(engine, db_role=WEB).bind(uid)
    b = PostgresConversationStore(engine2, db_role=WEB).bind(uid)
    a.append(FIXTURE, [Turn("owner", "q", datetime.now(UTC)), Turn("lucy", "a", datetime.now(UTC))])
    b.append(FIXTURE, [Turn("lucy", "a newer reply", datetime.now(UTC))])
    c = claims(uid, run, draft=draft_for(run))
    with pytest.raises(StaleReply), a.guard(FIXTURE, c["seq"]):
        desk(engine).record_argument(p, owner, c, home="H", away="A")
    assert rounds(engine, uid) == []  # never an append on the stale card


# ---------------------------------------------------------------- C1 / C2
def test_the_same_confirmation_from_two_processes_records_one_argument(engine, engine2):
    uid, p, owner, run = setup(engine)
    c = claims(uid, run, draft=draft_for(run))
    desks = [desk(engine), desk(engine2)]
    out = in_threads(2, lambda i: desks[i].record_argument(p, owner, c, home="H", away="A"))
    assert sorted(o["outcome"] for o in out) == ["created", "returned"]
    assert rounds(engine, uid) == ["argument"]


def test_two_confirmations_of_the_same_state_one_wins_the_other_is_stale(engine, engine2):
    uid, p, owner, run = setup(engine)
    t = desk(engine).thread(p, owner, run.id, create=True)
    cs = [claims(uid, run, draft=draft_for(run), thread_id=t["thread_id"],
                 parent=t["last_hash"]) for _ in range(2)]  # fmt: skip
    desks = [desk(engine), desk(engine2)]
    out = in_threads(2, lambda i: desks[i].record_argument(p, owner, cs[i], home="H", away="A"))
    assert sorted(o["outcome"] for o in out) == ["created", "stale"]
    assert rounds(engine, uid) == ["argument"]


def test_concurrent_first_confirmations_open_one_thread(engine, engine2):
    uid, p, owner, run = setup(engine)
    desks = [desk(engine), desk(engine2)]
    out = in_threads(4, lambda i: desks[i % 2].thread(p, owner, run.id, create=True))
    assert len({o["thread_id"] for o in out}) == 1


# ------------------------------------- R5 automatic actions (no confirmation card)
def _auto(uid, run, *, reply_seq=2, draft=None):
    """The action the server derives itself from a saved reply (R5): two deliveries of the
    same reply build two separately signed tokens with the same deterministic nonce."""
    from diski9.lucy import cards

    view = {"discussion": None}
    tok = cards.action_token(view, user_id=uid, fixture_id=FIXTURE, reply_seq=reply_seq,
                             draft=draft or draft_for(run))  # fmt: skip
    return confirm.verify(tok, user_id=uid)


def test_duplicate_delivery_of_one_reply_records_once_and_can_reserve_once(engine, engine2):
    """The same saved reply delivered to two processes at once: one argument round, the
    same ledger identifier on both sides, and that identifier reserves exactly once."""
    from diski9.match_research.lifecycle import LifecycleError
    from tests.backend.test_backend_research_budget import CFG

    uid, p, owner, run = setup(engine)
    cs = [_auto(uid, run), _auto(uid, run)]
    assert cs[0]["n"] == cs[1]["n"]  # derived, not random
    desks = [desk(engine), desk(engine2)]
    out = in_threads(2, lambda i: desks[i].record_argument(p, owner, cs[i], home="H", away="A"))
    assert sorted(o["outcome"] for o in out) == ["created", "returned"]
    assert rounds(engine, uid) == ["argument"]
    lid = confirm.lookup_id(cs[0]["n"])
    repos = [PostgresResearchRepository(e, user_id=uid, db_role="diski9_research")
             for e in (engine, engine2)]  # fmt: skip

    def go(i):
        try:
            repos[i].reserve_lookup(lid, res(CFG, activity="conversation"),
                                    user_id=uid, assistant="lucy", reconcile=None)  # fmt: skip
            return "reserved"
        except LifecycleError as exc:
            return "already used" if "already used" in str(exc) else str(exc)

    assert sorted(in_threads(2, go)) == ["already used", "reserved"]


def test_actions_from_two_different_replies_on_one_state_one_wins(engine, engine2):
    """Concurrent requests (two replies answered against the same displayed state, e.g.
    two tabs): their actions differ, so the database decides; one records, one is stale."""
    uid, p, owner, run = setup(engine)
    t = desk(engine).thread(p, owner, run.id, create=True)
    view = {"discussion": {"thread_id": t["thread_id"], "last_hash": t["last_hash"]}}
    from diski9.lucy import cards

    cs = [confirm.verify(cards.action_token(view, user_id=uid, fixture_id=FIXTURE,
                                            reply_seq=seq, draft=draft_for(run)),
                         user_id=uid) for seq in (2, 4)]  # fmt: skip
    assert cs[0]["n"] != cs[1]["n"]
    desks = [desk(engine), desk(engine2)]
    out = in_threads(2, lambda i: desks[i].record_argument(p, owner, cs[i], home="H", away="A"))
    assert sorted(o["outcome"] for o in out) == ["created", "stale"]
    assert rounds(engine, uid) == ["argument"]


# ------------------------------------------------- single use / in flight
def test_a_confirmation_ledger_identifier_reserves_once_across_processes(engine, engine2):
    """Single use: the same confirmation can never reserve twice, concurrently or after
    its first attempt settled or failed."""
    from diski9.match_research.lifecycle import LifecycleError
    from tests.backend.test_backend_research_budget import CFG

    uid, *_ = setup(engine)
    lid = confirm.lookup_id(uuid.uuid4().hex)
    repos = [PostgresResearchRepository(e, user_id=uid, db_role="diski9_research")
             for e in (engine, engine2)]  # fmt: skip

    def go(i):
        try:
            repos[i].reserve_lookup(lid, res(CFG, activity="conversation"),
                                    user_id=uid, assistant="lucy", reconcile=None)  # fmt: skip
            return "reserved"
        except LifecycleError as exc:
            return "already used" if "already used" in str(exc) else str(exc)

    assert sorted(in_threads(2, go)) == ["already used", "reserved"]
    assert go(0) == "already used"  # later, after the first attempt: still refused
    with engine.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM match_research.usage_ledger WHERE "
                              "units->>'lookup_id' = :i"), {"i": lid}).scalar()  # fmt: skip
    assert n == 1


def test_one_paid_attempt_per_argument_is_in_flight_across_processes(engine, engine2):
    """In flight (separate from single use): two different confirmations for the same
    argument (a retry racing the original) cannot both proceed to reservation."""
    key = f"lucy-assess:{uuid.uuid4()}:t:A1"
    locks = [PgLocks(engine), PgLocks(engine2)]
    held = threading.Event()
    release = threading.Event()
    got = {}

    def first():
        with locks[0].hold(key) as ok:
            got["first"] = ok
            held.set()
            release.wait(10)

    t = threading.Thread(target=first)
    t.start()
    held.wait(10)
    with locks[1].hold(key) as ok:
        got["second"] = ok
    release.set()
    t.join(10)
    with locks[1].hold(key) as ok:
        got["after"] = ok
    assert got == {"first": True, "second": False, "after": True}


# ------------------------------------------------------- C6 / D6 free actions
def test_concurrent_identical_agreements_record_once(engine, engine2):
    uid, p, owner, run = setup(engine)
    t = desk(engine).thread(p, owner, run.id, create=True)
    snap = desk(engine).view(p, owner, run.id)["snapshot_hash"]
    c = claims(uid, run, act="agree", thread_id=t["thread_id"], parent=t["last_hash"],
               snapshot=snap)  # fmt: skip
    desks = [desk(engine), desk(engine2)]
    out = in_threads(2, lambda i: desks[i].agree_bound(p, owner, c))
    assert sorted(o["outcome"] for o in out) == ["created", "returned"]
    assert rounds(engine, uid) == ["agreement"]
    stale = claims(
        uid, run, act="agree", thread_id=t["thread_id"], parent=t["last_hash"], snapshot=snap
    )  # a second card for the state that has moved on
    assert desk(engine2).agree_bound(p, owner, stale)["outcome"] == "stale"
    assert rounds(engine, uid) == ["agreement"]


def test_approve_racing_decline_decides_once(engine, engine2):
    uid, p, owner, run = setup(engine)
    svc = ResearchService(PostgresResearchRepository(engine, user_id=uid))
    raw = run.record["proposal"]
    # Fixed times after the sealed research and before the synthetic kickoff, never the
    # wall clock: the post-kickoff revision safeguard would (correctly) refuse a revision
    # proposed after the fixture's kickoff (CI 238 attempt 2).
    proposed_at = run.completed_at + timedelta(minutes=1)
    decided_at = (proposed_at + timedelta(minutes=1), proposed_at + timedelta(minutes=2))
    assert run.completed_at < proposed_at < min(decided_at) and max(decided_at) < B.KICKOFF
    rev = svc.propose_revision(run.id, raw, reason="test", proposed_by_kind="assistant",
                               proposed_by="lucy", at=proposed_at)  # fmt: skip
    services = [ResearchService(PostgresResearchRepository(e, user_id=uid, db_role=WEB))
                for e in (engine, engine2)]  # fmt: skip

    def go(i):
        try:
            services[i].decide_revision(run.id, rev.seq, user_id=uid,
                                        decision=("approved", "declined")[i],
                                        at=decided_at[i])  # fmt: skip
            return "decided"
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            return "already" if ("already" in msg or "set once" in msg) else f"{exc!r}"

    out = in_threads(2, go)
    assert sorted(out) == ["already", "decided"]


# ----------------------------------------------------------------- CP9.8 K6 readiness
def test_the_state_bound_hold_shares_the_writer_lock_and_reads_a_correction(engine, engine2):
    """Your View's Apply holds the same writer lock without the newest-reply check: a
    correction notice from another process waits until the Apply has finished, and one
    already recorded is visible to the check made under the lock."""
    uid, *_ = setup(engine)
    a = PostgresConversationStore(engine, db_role=WEB).bind(uid)
    b = PostgresConversationStore(engine2, db_role=WEB).bind(uid)
    a.append(FIXTURE, [Turn("owner", "q", datetime.now(UTC)),
                       Turn("lucy", "a", datetime.now(UTC))])  # fmt: skip
    order = []

    def correction():
        b.append(FIXTURE, [Turn("notice", "corrected", datetime.now(UTC),
                                checked=("voice:corrected",))])  # fmt: skip
        order.append("notice")

    with a.hold(FIXTURE):
        t = threading.Thread(target=correction)
        t.start()
        time.sleep(0.5)
        order.append("apply")
    t.join(5)
    assert order == ["apply", "notice"]
    with a.hold(FIXTURE):
        rows = a.load_week()[FIXTURE]
    assert rows[-1]["role"] == "notice" and "voice:corrected" in rows[-1]["checked"]
