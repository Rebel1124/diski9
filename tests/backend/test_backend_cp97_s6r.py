"""CP9.7 S6-R on PostgreSQL (``app_0015``): every exchange is saved at and past the
80-turn working window through the production worker handler, the idempotent recovery
write (``append_once``) saves an exchange once and completes a partly saved one, a
failed write saves nothing (all or nothing), and owners stay isolated.

Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from pg_helpers import make_user
from sqlalchemy import text

from diski9.backend.db import transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.lucy.engine import lookup_mark
from diski9.lucy.sessions import SessionStore, Turn

WEB = "diski9_app"
NOW = datetime.now(UTC)
FIX = 1557519


def user(engine) -> str:
    with transaction(engine) as conn:
        return str(make_user(conn))


@pytest.fixture
def conv(engine):
    return PostgresConversationStore(engine, db_role=WEB)


def seed(conv, uid, n, fixture=FIX):
    if n:
        conv.bind(uid).append(fixture, [Turn("owner" if i % 2 == 0 else "lucy", f"e{i}", NOW)
                                        for i in range(n)])  # fmt: skip


def bodies(conv, uid, fixture=FIX):
    return [(r["seq"], r["role"], r["body"]) for r in conv.bind(uid).load_week().get(fixture, [])]


@pytest.mark.parametrize("prior", [76, 77, 78, 79, 80, 81, 120])
def test_session_store_saves_new_turns_past_the_window(conv, engine, prior):
    """The production persistence path (``SessionStore`` over PostgreSQL) with the turn
    selection the worker and web path now use (``Thread.mark``/``since``)."""
    uid = user(engine)
    seed(conv, uid, prior)
    sessions = SessionStore(lambda: NOW, history=conv)
    s = sessions.open(uid, "lucy")
    for k in range(3):
        th = s.thread(FIX)
        mark = th.mark()
        th.add(Turn("owner", f"q{k}", NOW, (lookup_mark(f"l{k}"),)))
        th.add(Turn("lucy", f"a{k}", NOW))
        seqs = sessions.persist(s, FIX, th.since(mark))
        assert seqs == [prior + 2 * k + 1, prior + 2 * k + 2]
    got = bodies(conv, uid)
    assert len(got) == prior + 6 and [g[0] for g in got] == list(range(1, prior + 7))
    assert got[-6:] == [(prior + 1, "owner", "q0"), (prior + 2, "lucy", "a0"),
                        (prior + 3, "owner", "q1"), (prior + 4, "lucy", "a1"),
                        (prior + 5, "owner", "q2"), (prior + 6, "lucy", "a2")]  # fmt: skip


def test_append_once_is_idempotent_and_completes_partial(conv, engine):
    uid = user(engine)
    seed(conv, uid, 80)
    b = conv.bind(uid)
    ex = [Turn("owner", "q", NOW, (lookup_mark("L1"),)), Turn("lucy", "a", NOW)]
    assert b.append_once(FIX, ex, lookup_mark("L1")) == [81, 82]
    assert b.append_once(FIX, ex, lookup_mark("L1")) is None  # repeated delivery
    # a partly saved exchange (owner turn only, last in the thread) is completed in order
    b.append(FIX, [Turn("owner", "q2", NOW, (lookup_mark("L2"),))])
    ex2 = [Turn("owner", "q2", NOW, (lookup_mark("L2"),)), Turn("lucy", "a2", NOW)]
    assert b.append_once(FIX, ex2, lookup_mark("L2")) == [84]
    assert b.append_once(FIX, ex2, lookup_mark("L2")) is None
    assert bodies(conv, uid)[-4:] == [(81, "owner", "q"), (82, "lucy", "a"),
                                      (83, "owner", "q2"), (84, "lucy", "a2")]  # fmt: skip


def test_append_once_is_scoped_to_the_owner(conv, engine):
    a, b = user(engine), user(engine)
    ex = [Turn("owner", "q", NOW, (lookup_mark("SAME"),)), Turn("lucy", "a", NOW)]
    assert conv.bind(a).append_once(FIX, ex, lookup_mark("SAME")) == [1, 2]
    # another owner's identical lookup mark is invisible (row-level security): saved apart
    assert conv.bind(b).append_once(FIX, ex, lookup_mark("SAME")) == [1, 2]
    assert len(bodies(conv, a)) == 2 and len(bodies(conv, b)) == 2


def test_a_failed_write_saves_nothing(conv, engine):
    """All or nothing: an exchange whose second row fails leaves no row behind (the
    recovery can then save it whole)."""
    uid = user(engine)
    seed(conv, uid, 4)
    bad = [Turn("owner", "q", NOW, (lookup_mark("LX"),)), Turn("bogus-role", "a", NOW)]
    with pytest.raises(Exception):  # noqa: B017 - the role check rejects the second row
        conv.bind(uid).append(FIX, bad)
    assert len(bodies(conv, uid)) == 4
    good = [bad[0], Turn("lucy", "a", NOW)]
    assert conv.bind(uid).append_once(FIX, good, lookup_mark("LX")) == [5, 6]


def test_lookup_marks_are_stored_as_owner_checked(conv, engine):
    uid = user(engine)
    conv.bind(uid).append(FIX, [Turn("owner", "q", NOW, (lookup_mark("L9"),))])
    with engine.connect() as c:
        got = c.execute(text("SELECT checked FROM match_research.conversation_turns "
                             "WHERE user_id = :u"), {"u": uid}).scalar()  # fmt: skip
    assert got == ["lookup:L9"]
    assert json.dumps(got)  # plain JSON: no content, an internal identifier only


@pytest.mark.parametrize("prior", [78, 80, 81])
def test_worker_handler_on_postgres_saves_every_exchange(conv, engine, prior, tmp_path,
                                                         monkeypatch):  # fmt: skip
    """The production worker path (``TextBridge`` -> ``TextHandler`` -> ``run_turn`` ->
    ``SessionStore.persist``) over PostgreSQL history, at and past the window."""
    import asyncio

    from diski9.football_tools import FootballStore
    from diski9.lucy.worker import TextBridge
    from tests import demo_store as D
    from tests.test_cp96f_worker import SECRET, Room, handler, meta

    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)
    path = tmp_path / "demo.sqlite"
    D.build(path)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    uid = user(engine)
    seed(conv, uid, prior, fixture=D.MAIN)
    h = handler(store, ["first answer", "second answer"], conv)
    bridge = TextBridge(h, meta(uid), Room().send)
    for k, q in enumerate(("first question", "second question")):
        out = asyncio.run(bridge.on_message(uid, json.dumps({"text": q, "fixture_id": D.MAIN})))
        assert out["status"] == "completed" and out["saved"] is True
        got = bodies(conv, uid, fixture=D.MAIN)
        assert len(got) == prior + 2 * (k + 1)
        assert got[-2][1:] == ("owner", q) and got[-1][1] == "lucy"


def test_session_accounting_query_runs_on_postgres(conv, engine, tmp_path):
    """``live_session._accounting``: the read-only query over the real schema, with the
    worker log read from beside the session record."""
    from diski9.lucy.live_session import _accounting

    uid = user(engine)
    lid = "00000000-0000-4000-8000-0000000000e1"
    conv.bind(uid).append(FIX, [Turn("owner", "q", NOW, (lookup_mark(lid),)),
                                Turn("lucy", "a", NOW)])  # fmt: skip
    marker = tmp_path / "session-20261220T000000Z.json"
    marker.write_text("{}")
    marker.with_name(marker.stem + "-worker.log").write_text(
        "lucy worker: a message was refused before any turn (expired)\n"
    )
    rows = [
        {
            "operation": "lookup",
            "cap_relevant_usd": "0",
            "at": NOW,
            "units": {
                "kind": "reservation",
                "lookup_id": lid,
                "activity": "conversation",
                "reserved": {"openai_input": 64000, "openai_output": 2400},
            },
        },
        {
            "operation": "lookup",
            "cap_relevant_usd": "0.04",
            "at": NOW,
            "units": {"kind": "settlement", "lookup_id": lid},
        },
    ]
    with engine.connect() as c:
        acc = _accounting(c, {"owner": uid, "started_at": "2000-01-01T00:00:00+00:00"},
                          marker, rows)  # fmt: skip
    assert acc["saved_exchanges"] == 1 and acc["missing_or_partial"] == []
    assert acc["rejected_or_expired_sends"] == 1 and acc["owner_messages_attempted"] == 2


def test_session_accounting_is_bounded_by_its_own_stop(conv, engine, tmp_path):
    """A later session's turns never count towards an earlier session's accounting (the
    historical S6 lost exchanges stay exactly as recorded after the continuation)."""
    from diski9.lucy.live_session import _accounting

    uid = user(engine)
    conv.bind(uid).append(FIX, [Turn("owner", "later", NOW, (lookup_mark("LATER"),)),
                                Turn("lucy", "later reply", NOW)])  # fmt: skip
    marker = tmp_path / "session-20000101T000000Z.json"
    marker.write_text("{}")
    m = {"owner": uid, "started_at": "2000-01-01T00:00:00+00:00",
         "stopped_at": "2000-01-01T01:00:00+00:00"}  # fmt: skip
    with engine.connect() as c:
        bounded = _accounting(c, m, marker, [])
        open_ended = _accounting(c, {**m, "stopped_at": None}, marker, [])
    assert bounded["saved_owner_turns"] == 0 and open_ended["saved_owner_turns"] == 1
