"""CP9.8 WP-B: a merged spoken fragment on PostgreSQL (``app_0015`` conversation history).

The fragment's rows and the audit notice are stored (nothing deleted: the record of what
was charged stays); the conversation reloaded from PostgreSQL - the model's history,
recall and the screen - leaves the fragment out and shows the one combined question.
Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pg_helpers import make_user

from diski9.backend.db import transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.lucy.sessions import MERGED_LOOKUP, MERGED_MARK, SessionStore, Turn

WEB = "diski9_app"
NOW = datetime.now(UTC)


@pytest.fixture
def conv(engine):
    return PostgresConversationStore(engine, db_role=WEB)


def test_a_merged_fragment_is_stored_for_audit_and_left_out_on_reload(engine, conv):
    with transaction(engine) as conn:
        uid = str(make_user(conn))
    store = SessionStore(lambda: NOW, history=conv)
    s = store.open(uid, "lucy")
    fid = 4242
    rows = [
        Turn("owner", "What about Newcastle", NOW, ("lookup:frag-1", "voice:spoken")),
        Turn("notice", "You moved on, so Lucy stopped that answer.", NOW, status="failed"),
        Turn(
            "owner",
            "What about Newcastle and their away form",
            NOW,
            ("lookup:comb-2", "voice:spoken"),
        ),
        Turn("lucy", "Their away form is poor.", NOW, ("facts",)),
    ]
    for t in rows:
        s.thread(fid).add(t)
    store.persist(s, fid, rows)
    audit = Turn("notice", "combined", NOW, (MERGED_MARK, f"{MERGED_LOOKUP}frag-1"))
    s.thread(fid).add(audit)
    store.persist(s, fid, [audit])

    stored = conv.bind(uid, "lucy").load_week()[fid]
    assert len(stored) == 5  # every row kept: the charged fragment stays on record
    assert [r["body"] for r in stored][0] == "What about Newcastle"
    assert MERGED_MARK in (stored[-1].get("checked") or [])

    fresh = SessionStore(lambda: NOW, history=conv).open(uid, "lucy")
    th = fresh.thread(fid)
    assert [t.text for t in th.turns] == ["What about Newcastle and their away form",
                                          "Their away form is poor."]  # fmt: skip
    assert [t.text for t in th.history()] == [t.text for t in th.turns]
