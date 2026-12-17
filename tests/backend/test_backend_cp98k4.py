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
