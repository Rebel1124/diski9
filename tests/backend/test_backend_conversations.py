"""CP9.6-F: Lucy's weekly conversation history on PostgreSQL (``app_0015``) and recorded
agreements on their existing storage (``app_0014``) through the workspace desk.

Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``). The database
decides the research week (Monday 00:00 SAST, ``now()``); rows of a previous week are
seeded on the maintenance connection with triggers disabled, which the web role can
never do.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pg_helpers import make_user
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from diski9.app.challenge.home import research_week
from diski9.backend.auth.permissions import Principal
from diski9.backend.db import transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.lucy.collaboration import JudgementDesk
from diski9.lucy.sessions import SessionStore, Turn
from diski9.match_research.lifecycle import ResearchService
from diski9.research_eval import judgement_examples as J
from diski9.research_service.settings import TrustedOwner

WEB = "diski9_app"
NOW = datetime.now(UTC)


def user(engine) -> str:
    with transaction(engine) as conn:
        return str(make_user(conn))


def turns(*texts):
    return [Turn("owner" if i % 2 == 0 else "lucy", t, NOW, ("facts",) if i % 2 else ())
            for i, t in enumerate(texts)]  # fmt: skip


@pytest.fixture
def conv(engine):
    return PostgresConversationStore(engine, db_role=WEB)


def seed_previous_week(engine, uid, fixture_id, body="last week"):
    with transaction(engine) as conn:
        conn.execute(text("SET LOCAL session_replication_role = replica"))  # no triggers
        conn.execute(text(
            "INSERT INTO match_research.conversation_turns "
            "(user_id, assistant, fixture_id, week_start, seq, role, body) VALUES "
            "(:u, 'lucy', :f, match_research.current_research_week_start() - interval '7 days',"
            " 1, 'owner', :b)"), {"u": uid, "f": fixture_id, "b": body})  # fmt: skip


def count(engine, uid=None):
    q = "SELECT count(*) FROM match_research.conversation_turns"
    with engine.connect() as conn:
        if uid:
            return conn.execute(text(q + " WHERE user_id = :u"), {"u": uid}).scalar()
        return conn.execute(text(q)).scalar()


# ---------------------------------------------------------------------- the week
def test_database_week_matches_the_application_week(engine):
    probes = [datetime(2026, 9, 27, 21, 59, 59, tzinfo=UTC),  # Sun 23:59:59 SAST
              datetime(2026, 9, 27, 22, 0, tzinfo=UTC),  # Mon 00:00 SAST
              datetime(2026, 12, 10, 12, 0, tzinfo=UTC), NOW]  # fmt: skip
    with engine.connect() as conn:
        for t in probes:
            db = conn.execute(text("SELECT match_research.research_week_start(:t)"),
                              {"t": t}).scalar()  # fmt: skip
            assert db == research_week(t)[0], t
        a, b = (conn.execute(text("SELECT match_research.research_week_start(:t)"), {"t": t})
                .scalar() for t in probes[:2])  # fmt: skip
        assert b - a == timedelta(days=7)


# --------------------------------------------------- restart, isolation, the store
def test_restart_recovery_and_contiguous_threads(engine, conv):
    uid = user(engine)
    conv.bind(uid).append(9001, turns("Who's the favourite?", "Brookvale, narrowly."))
    conv.bind(uid).append(9002, turns("And Glenmoor?"))
    conv.bind(uid).append(9001, turns("And the draw?", "About one in four."))
    # a new process: a new store object and a new session store over the same database
    again = SessionStore(lambda: NOW, history=PostgresConversationStore(engine, db_role=WEB))
    s = again.open(uid, "lucy")
    assert [t.text for t in s.thread(9001).turns] == [
        "Who's the favourite?",
        "Brookvale, narrowly.",
        "And the draw?",
        "About one in four.",
    ]
    assert [t.text for t in s.thread(9002).turns] == ["And Glenmoor?"]
    assert s.thread(9001).turns[1].checked == ("facts",)
    rows = conv.bind(uid).load_week()[9001]
    assert [r["seq"] for r in rows] == [1, 2, 3, 4]


def test_owner_isolation_enforced_by_the_database(engine, conv):
    a, b = user(engine), user(engine)
    conv.bind(a).append(9001, turns("mine"))
    assert conv.bind(b).load_week() == {}
    with transaction(engine) as conn, pytest.raises(DBAPIError):
        conn.execute(text(f'SET LOCAL ROLE "{WEB}"'))
        conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"), {"u": b})
        conn.execute(text(  # writing into someone else's history
            "INSERT INTO match_research.conversation_turns "
            "(user_id, assistant, fixture_id, seq, role, body) "
            "VALUES (:a, 'lucy', 9001, 9, 'owner', 'x')"), {"a": a})  # fmt: skip
    with engine.connect() as conn:  # the web role cannot read another user's rows either
        conn.execute(text(f'SET ROLE "{WEB}"'))
        conn.execute(text("SELECT set_config('match_research.user_id', :u, false)"), {"u": b})
        n = conn.execute(text("SELECT count(*) FROM match_research.conversation_turns"))
        assert n.scalar() == 0
        conn.rollback()


def test_web_role_is_insert_only(engine, conv):
    uid = user(engine)
    conv.bind(uid).append(9001, turns("hello"))
    for stmt in ("UPDATE match_research.conversation_turns SET body = 'x'",
                 "DELETE FROM match_research.conversation_turns",
                 "TRUNCATE match_research.conversation_turns"):  # fmt: skip
        with transaction(engine) as conn, pytest.raises(DBAPIError):
            conn.execute(text(f'SET LOCAL ROLE "{WEB}"'))
            conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"),
                         {"u": uid})  # fmt: skip
            conn.execute(text(stmt))
    for role in ("anon", "authenticated", "diski9_research"):
        with engine.connect() as conn:
            exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"),
                                  {"r": role}).scalar()  # fmt: skip
            if exists:
                ok = conn.execute(text(
                    "SELECT has_table_privilege(:r, 'match_research.conversation_turns', "
                    "'SELECT')"), {"r": role}).scalar()  # fmt: skip
                assert not ok, role


# ------------------------------------------------------------- the week boundary
def test_previous_week_unreadable_before_cleanup_and_old_week_writes_refused(engine, conv):
    uid = user(engine)
    seed_previous_week(engine, uid, 9001)
    conv.bind(uid).append(9001, turns("this week"))
    assert [r["body"] for r in conv.bind(uid).load_week()[9001]] == ["this week"]
    assert count(engine, uid) == 2  # still stored: hidden by row-level security
    with transaction(engine) as conn, pytest.raises(DBAPIError, match="current research week"):
        conn.execute(text("SELECT set_config('match_research.user_id', :u, true)"), {"u": uid})
        conn.execute(text(  # even the maintenance connection cannot write a past week
            "INSERT INTO match_research.conversation_turns "
            "(user_id, assistant, fixture_id, week_start, seq, role, body) VALUES "
            "(:u, 'lucy', 9001, match_research.current_research_week_start() "
            "- interval '7 days', 2, 'owner', 'late')"), {"u": uid})  # fmt: skip


def test_purge_deletes_only_expired_conversation_turns(engine, conv):
    uid = user(engine)
    seed_previous_week(engine, uid, 9001)
    conv.bind(uid).append(9001, turns("this week"))
    with engine.connect() as conn:
        others = {t: conn.execute(text(f"SELECT count(*) FROM {t}")).scalar()
                  for t in OTHER_TABLES}  # fmt: skip
    assert conv.purge_expired() >= 1
    assert count(engine, uid) == 1
    assert conv.purge_expired() == 0
    with engine.connect() as conn:
        for t, n in others.items():
            assert conn.execute(text(f"SELECT count(*) FROM {t}")).scalar() == n, t


OTHER_TABLES = (  # research, revisions, judgement and agreements, ledgers, Challenge data
    "match_research.runs", "match_research.revisions", "match_research.usage_ledger",
    "match_research.judgement_threads", "match_research.judgement_rounds",
    "app.your_view_adjustments", "app.portfolio_drafts", "app.entries", "app.submissions",
    "app.submission_views",
)  # fmt: skip


def test_purge_function_touches_only_conversation_turns(engine):
    with engine.connect() as conn:
        body = conn.execute(text(
            "SELECT prosrc FROM pg_proc WHERE proname = 'purge_expired_conversations'"
        )).scalar().lower()  # fmt: skip
    import re

    assert re.findall(r"delete\s+from\s+([a-z_.]+)", body) == ["match_research.conversation_turns"]
    for word in ("update ", "insert ", "truncate", "drop "):
        assert word not in body


def test_cli_cleanup_command(engine, conv, monkeypatch, capsys, pg_url):
    from diski9.cli import main

    uid = user(engine)
    seed_previous_week(engine, uid, 9001)
    conv.bind(uid).append(9001, turns("this week"))
    monkeypatch.setenv("DISKI9_APP_DATABASE_URL", pg_url)
    assert main(["lucy-purge-conversations"]) == 0
    assert "expired turn(s) deleted" in capsys.readouterr().out
    assert count(engine, uid) == 1


def test_turn_created_at_is_the_database_clock(engine, conv):
    uid = user(engine)
    conv.bind(uid).append(9001, [Turn("owner", "hi", datetime(2000, 1, 1, tzinfo=UTC))])
    row = conv.bind(uid).load_week()[9001][0]
    assert abs(row["created_at"] - datetime.now(UTC)) < timedelta(minutes=5)


# --------------------------------------------- agreements on their existing storage
def test_agreement_persists_across_a_restart(engine):
    uid = user(engine)
    p = Principal(user_id=uuid.UUID(uid), features=frozenset({"lucy.research"}), onboarded=True)
    owner = TrustedOwner(uid, established_by="server_session")
    seed = ResearchService(PostgresResearchRepository(engine, user_id=uid))
    _, run = J.sealed("A", svc=seed, user_id=uid)
    rt = SimpleNamespace(repo_for=lambda o: PostgresResearchRepository(
        engine, user_id=o.user_id, db_role=WEB), clock=lambda: datetime.now(UTC))  # fmt: skip

    def desk():
        return JudgementDesk(
            rt,
            provider=None,
            store=lambda u, actor: PostgresJudgementRepository(
                engine, user_id=u, actor=actor, db_role=WEB
            ),
        )

    desk().agree(p, owner, run.id)
    v = desk().view(p, owner, run.id)  # a new desk: nothing held in memory
    assert v["agreements"] == 1 and v["agreed_current"] is True
    with engine.connect() as conn:
        kinds = conn.execute(text(
            "SELECT r.kind FROM match_research.judgement_rounds r "
            "JOIN match_research.judgement_threads t ON t.id = r.thread_id "
            "WHERE t.user_id = :u"), {"u": uid}).scalars().all()  # fmt: skip
    assert kinds == ["agreement"]
