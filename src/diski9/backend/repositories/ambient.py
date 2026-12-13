"""Run repository reads inside a caller's transaction (CP9.7 Stage 2c+).

The research and judgement repositories each open their own transaction. Applying a Lucy
proposal to Your View must re-check the source **inside** the application transaction,
after the locks are held, so a concurrent revision decision or discussion round cannot
change it unseen (Stage 1 addendum B.2 step 5). ``using(conn)`` makes those repositories
reuse ``conn`` for the duration of the block instead of opening a transaction of their
own: the same verified reads, the same trusted identity settings, one transaction.

Only reads are expected inside the block. The connection must be to the same database as
the repository's engine; a repository that would switch the database role refuses
(``SET LOCAL ROLE`` would otherwise leak into the caller's transaction).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import Connection, Engine

_CURRENT: ContextVar[Connection | None] = ContextVar("diski9_ambient_connection", default=None)


class AmbientMismatch(RuntimeError):
    """The ambient connection cannot serve this repository (other database or role)."""


@contextmanager
def using(conn: Connection) -> Iterator[Connection]:
    token = _CURRENT.set(conn)
    try:
        yield conn
    finally:
        _CURRENT.reset(token)


def current(engine: Engine, db_role: str | None) -> Connection | None:
    """The ambient connection for a repository on ``engine``, or None outside ``using``."""
    conn = _CURRENT.get()
    if conn is None:
        return None
    if db_role:
        raise AmbientMismatch("a role-switching repository cannot join the caller's transaction")
    if conn.engine.url.render_as_string(hide_password=True) != engine.url.render_as_string(
        hide_password=True
    ):
        raise AmbientMismatch("the caller's transaction is on another database")
    return conn


def join(conn: Connection, user_id: str) -> None:
    """Refuse to read another owner's records inside the caller's transaction: the
    transaction's trusted identity must already be ``user_id``."""
    from sqlalchemy import text

    got = conn.execute(text("SELECT current_setting('match_research.user_id', true)")).scalar()
    if (got or "") != str(user_id):
        raise AmbientMismatch("the caller's transaction belongs to another owner")


__all__ = ["AmbientMismatch", "current", "join", "using"]
