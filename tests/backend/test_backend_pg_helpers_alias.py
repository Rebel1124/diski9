"""The test-user factory's anonymous-alias collision handling (CI run 182 correction,
record §15.42): a repeated alias is retried a bounded number of times, and only that
collision; any other integrity error still fails."""

from __future__ import annotations

import pg_helpers
import pytest
import sqlalchemy as sa
from pg_helpers import ALIAS_ATTEMPTS, make_user, unique
from sqlalchemy.exc import IntegrityError

from diski9.backend.db import transaction
from diski9.backend.db.schema import profiles


def _alias_of(engine, uid):
    with transaction(engine) as conn:
        return conn.execute(sa.select(profiles.c.anonymous_alias)
                            .where(profiles.c.user_id == uid)).scalar_one()  # fmt: skip


def _aliases(monkeypatch, values):
    it = iter(values)
    monkeypatch.setattr(pg_helpers, "_alias", lambda: next(it))


def test_a_repeated_alias_is_retried_and_the_user_is_created(engine, monkeypatch):
    with transaction(engine) as conn:
        first = make_user(conn)
    taken = _alias_of(engine, first)
    fresh = pg_helpers._alias()  # the helper's own format
    _aliases(monkeypatch, [taken, taken, fresh])  # two collisions, then a free alias
    with transaction(engine) as conn:
        second = make_user(conn)
    assert second != first and _alias_of(engine, second) == fresh


def test_retries_are_bounded(engine, monkeypatch):
    with transaction(engine) as conn:
        first = make_user(conn)
    taken = _alias_of(engine, first)
    calls = []

    def always_taken():
        calls.append(1)
        return taken

    monkeypatch.setattr(pg_helpers, "_alias", always_taken)
    with pytest.raises(IntegrityError, match="profiles_anonymous_alias_key"), \
            transaction(engine) as conn:  # fmt: skip
        make_user(conn)
    assert len(calls) == ALIAS_ATTEMPTS


def test_other_integrity_errors_are_not_retried(engine, monkeypatch):
    name = unique("user")
    with transaction(engine) as conn:
        make_user(conn, name)
    calls = []
    real = pg_helpers._alias

    def fresh():
        calls.append(1)
        return real()

    monkeypatch.setattr(pg_helpers, "_alias", fresh)
    with pytest.raises(IntegrityError, match="profiles_username"), transaction(engine) as conn:
        make_user(conn, name)  # the same username: not an alias collision
    assert len(calls) == 1
