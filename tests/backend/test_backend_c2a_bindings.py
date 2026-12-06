"""CP9.5-C2a bindings on PostgreSQL (R5 ledger identity, R6 research role).

Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``). The research role
is verified on an actual research transaction (``SET LOCAL ROLE``), never inferred from a
role's existence: the connecting owner (a superuser locally) and the web role are refused.
The ledger identity is read inside the research transaction and changes with the
database, never from the URL.
"""

from __future__ import annotations

import pytest
from pg_helpers import make_user
from sqlalchemy import create_engine, pool, text

from diski9.backend.db import migrate, transaction
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.research_eval import c2a


@pytest.fixture
def owner(engine):
    with transaction(engine) as conn:
        return str(make_user(conn))


def test_research_role_is_verified_on_the_research_transaction(engine, owner):
    repo = PostgresResearchRepository(engine, user_id=owner, db_role=c2a.RESEARCH_ROLE)
    r = c2a.research_role_probe(repo, owner)
    assert r == {"ok": True, "effective_role": "diski9_research", "reason": "ok"}


class Claims:
    """Claims the research role but runs the transactions of ``inner`` (a misbinding)."""

    db_role = c2a.RESEARCH_ROLE

    def __init__(self, inner):
        self._inner = inner

    def _tx(self):
        return self._inner._tx()


def test_owner_or_superuser_fallback_is_refused(engine, owner):
    as_owner = PostgresResearchRepository(engine, user_id=owner, db_role=None)
    r = c2a.research_role_probe(as_owner, owner)
    assert not r["ok"] and "not bound to diski9_research" in r["reason"]
    # claiming the role without taking it is refused: the effective role is checked
    r = c2a.research_role_probe(Claims(as_owner), owner)
    assert not r["ok"] and r["effective_role"] != "diski9_research"
    assert "does not run as diski9_research" in r["reason"]


def test_the_web_role_is_not_the_research_role(engine, owner):
    web = PostgresResearchRepository(engine, user_id=owner, db_role="diski9_app")
    r = c2a.research_role_probe(Claims(web), owner)
    # refused either by the database (no ledger privilege) or by the effective-role check
    assert not r["ok"] and r["effective_role"] != c2a.RESEARCH_ROLE


def test_a_missing_research_role_fails_closed(engine, owner):
    repo = PostgresResearchRepository(engine, user_id=owner, db_role=c2a.RESEARCH_ROLE)
    repo.db_role = "diski9_research_absent"  # SET LOCAL ROLE to a role that does not exist
    r = c2a.research_role_probe(Claims(repo), owner)
    assert not r["ok"] and "could not be assumed or used" in r["reason"]


def test_ledger_identity_is_read_from_the_database_and_changes_with_it(engine, owner, fresh_url):
    repo = PostgresResearchRepository(engine, user_id=owner, db_role=c2a.RESEARCH_ROLE)
    ident = c2a.ledger_identity_of(repo)
    with engine.connect() as conn:
        sid, db = conn.execute(text(
            "SELECT system_identifier, current_database() FROM pg_control_system()")).one()  # fmt: skip
    assert ident == f"pg:{sid}/{db}" and c2a.LEDGER_IDENTITY_RE.match(ident)
    migrate.upgrade(fresh_url)  # another database on the same server
    other = create_engine(fresh_url, poolclass=pool.NullPool)
    try:
        with transaction(other) as conn:
            uid = str(make_user(conn))
        repo2 = PostgresResearchRepository(other, user_id=uid, db_role=c2a.RESEARCH_ROLE)
        ident2 = c2a.ledger_identity_of(repo2)
        assert ident2 is not None and ident2 != ident and ident2.startswith(f"pg:{sid}/")
    finally:
        other.dispose()
