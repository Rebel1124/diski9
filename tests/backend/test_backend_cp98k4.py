"""CP9.8 K4 recall on real PostgreSQL: the owner's own rows of the current research week
only (row-level security and the week filter), read only, through the same store the
engine's ``earlier_discussion`` reads."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pg_helpers import make_user
from sqlalchemy import text

from diski9.backend.db import transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.lucy import recall as R
from diski9.lucy.sessions import SessionStore, Turn

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

WEB = "diski9_app"
A, B = 9101, 9102


def test_recall_reads_only_the_owners_current_week(engine):
    with transaction(engine) as conn:
        me, other = str(make_user(conn)), str(make_user(conn))
    store = PostgresConversationStore(engine, db_role=WEB)
    now = datetime.now(UTC)
    store.bind(me).append(A, [Turn("owner", "I back the home side comfortably.", now),
                              Turn("lucy", "I'm less sure.", now)])  # fmt: skip
    store.bind(me).append(B, [Turn("owner", "Second match chat.", now)])
    store.bind(other).append(A, [Turn("owner", "SOMEONE ELSE'S NOTE", now)])
    with engine.begin() as conn:  # an administrator's row in an earlier week (bypassing the
        conn.execute(text("SET LOCAL session_replication_role = replica"))  # insert trigger)
        conn.execute(text(
            "INSERT INTO match_research.conversation_turns (user_id, assistant, fixture_id, "
            "week_start, seq, role, body) VALUES (:u, 'lucy', :f, "
            "match_research.current_research_week_start() - interval '7 days', 1, 'owner', "
            "'LAST WEEK NOTE')"), {"u": me, "f": A})  # fmt: skip
    # the week filter alone hides it (before the weekly cleanup has run)
    assert "LAST WEEK NOTE" not in str(store.bind(me).load_week())
    sessions = SessionStore(lambda: now, history=store)
    s = sessions.open(me, "lucy")
    sessions.reload(s)
    bound = store.bind(me)
    rc = R.Recall(s, None, active=B, rows=lambda fid: bound.load_week().get(int(fid)) or [])
    listing = rc({"match": None, "page": 1})
    assert {e["ref"] for e in listing["discussions"]} == {"this", "m1"}
    got = rc({"match": "m1", "page": 1})
    body = str(got)
    assert got["status"] == "ok" and "comfortably" in body and "less sure" in body
    assert "SOMEONE ELSE'S NOTE" not in body and "LAST WEEK NOTE" not in body
    with engine.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM match_research.conversation_turns WHERE "
                              "user_id = :u"), {"u": me}).scalar()  # fmt: skip
    assert n == 3  # recall wrote nothing; the earlier week's row went with the weekly
    # cleanup the session's first load runs (the existing retention rule)
    assert now - timedelta(days=1) < now  # synthetic data only


def test_general_chat_is_saved_under_the_reserved_number_and_shared_across_processes(engine):
    from diski9.lucy.sessions import GENERAL_THREAD_ID

    with transaction(engine) as conn:
        me, other = str(make_user(conn)), str(make_user(conn))
    now = datetime.now(UTC)
    chat = SessionStore(lambda: now, history=PostgresConversationStore(engine, db_role=WEB))
    talk = SessionStore(lambda: now, history=PostgresConversationStore(engine, db_role=WEB))
    s1 = chat.open(me, "lucy")
    turns = [Turn("owner", "My dog is called Pirlo.", now), Turn("lucy", "Great name.", now)]
    s1.thread(None).turns.extend(turns)
    assert chat.persist(s1, None, turns) == [1, 2]
    s2 = talk.open(other, "lucy")  # another owner sees nothing
    talk.reload(s2)
    assert None not in s2.threads
    s3 = talk.open(me, "lucy")  # the Talk process: the same owner's general chat
    talk.reload(s3)
    assert [t.text for t in s3.threads[None].turns] == ["My dog is called Pirlo.", "Great name."]
    assert GENERAL_THREAD_ID not in s3.threads and s3.recent_matches() == []
    talk.reload(s3)  # reloading never duplicates
    assert len(s3.threads[None].turns) == 2
    with engine.connect() as conn:
        fids = conn.execute(text("SELECT DISTINCT fixture_id FROM "
                                 "match_research.conversation_turns WHERE user_id = :u"),
                            {"u": me}).scalars().all()  # fmt: skip
    assert fids == [GENERAL_THREAD_ID]
