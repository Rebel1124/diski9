"""CP9.7 Option B security item: the seven explicit owner predicates (defence in depth over
row-level security), tested both ways.

* **Superuser engine** (``db_role=None``): no RLS applies (as on the owner's evaluation
  database, which connects as a superuser that owns the tables - recorded for CP9.10), so
  the explicit predicates alone must isolate owners.
* **Restricted runtime roles** (``diski9_app`` / ``diski9_research``): RLS and the
  predicates both apply, and nothing an owner may do is refused.

RLS and its policies are unchanged; these predicates never replace them.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

from diski9.backend.db import transaction
from diski9.backend.repositories import your_view_approvals as ap
from diski9.backend.repositories.judgement import PostgresJudgementRepository
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services.collaboration import NotFound
from diski9.match_research.lifecycle import LifecycleError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.backend.test_backend_c3m_settlement import cfg, res, reserve, settlement  # noqa: E402
from tests.backend.test_backend_judgement import PgWorld  # noqa: E402

MODES = {"superuser": (None, None), "runtime_roles": ("diski9_app", "diski9_research")}


@pytest.fixture
def two(engine):
    a, b = PgWorld(engine, "A"), PgWorld(engine, "A")
    thread = a.open()
    return a, b, thread


def _research(engine, uid, role):
    return PostgresResearchRepository(engine, user_id=uid, db_role=role)


@pytest.mark.parametrize("mode", list(MODES))
def test_runs_are_isolated_by_the_explicit_owner_filter(two, engine, mode):
    a, b, _ = two
    web, _worker = MODES[mode]
    mine, theirs = _research(engine, a.uid, web), _research(engine, b.uid, web)
    fid = a.run.context.fixture_id
    assert mine.get(a.run.id).id == a.run.id  # the owner still reads their own run
    with pytest.raises(LifecycleError):  # 1. run by id
        theirs.get(a.run.id)
    # 2. runs for a fixture: both owners researched the same match; each sees only theirs
    assert [r.id for r in theirs.runs_for_fixture(b.uid, "lucy", fid)] == [b.run.id]
    assert [r.id for r in mine.runs_for_fixture(a.uid, "lucy", fid)] == [a.run.id]
    # 3. researched fixtures: an owner with no research sees none of the other's
    c = PgWorld.__new__(PgWorld)
    with transaction(engine) as conn:
        from pg_helpers import make_user

        c.uid = str(make_user(conn))
    since = a.run.completed_at.replace(year=a.run.completed_at.year - 1)
    assert _research(engine, c.uid, web).researched_fixtures(c.uid, "lucy", since) == {}
    assert fid in mine.researched_fixtures(a.uid, "lucy", since)


@pytest.mark.parametrize("mode", list(MODES))
def test_threads_are_isolated_by_the_explicit_owner_filter(two, engine, mode):
    a, b, thread = two
    role = MODES[mode][0]
    mine = PostgresJudgementRepository(engine, user_id=a.uid, actor="owner", db_role=role)
    theirs = PostgresJudgementRepository(engine, user_id=b.uid, actor="owner", db_role=role)
    assert mine.load(thread["thread_id"]).thread.header  # 4. thread by id: the owner's
    with pytest.raises(NotFound):
        theirs.load(thread["thread_id"])


@pytest.mark.parametrize("mode", list(MODES))
def test_ledger_lookups_are_isolated_by_the_explicit_owner_filter(two, engine, mode):
    a, b, _ = two
    role = MODES[mode][1]
    c = cfg()
    lid = reserve(engine, a.uid, res(c))
    theirs = _research(engine, b.uid, role)
    with pytest.raises(LifecycleError):  # 5. settlement lookup by id: not theirs
        theirs.settle_lookup(lid, settlement(lid), user_id=b.uid, assistant="lucy",
                             at=res(c).now)  # fmt: skip
    mine = _research(engine, a.uid, role)
    assert mine.settle_lookup(lid, settlement(lid), user_id=a.uid, assistant="lucy",
                              at=res(c).now) is True  # fmt: skip
    # 6. the reservation-uniqueness read is the owner's own (as RLS scopes it): reusing
    # the owner's id is still refused
    with pytest.raises(LifecycleError):
        mine.reserve_lookup(lid, res(c), user_id=a.uid, assistant="lucy", reconcile=None)
    # ... and another owner's identical id is not seen as already used (filter 4)
    try:
        theirs.reserve_lookup(lid, res(c), user_id=b.uid, assistant="lucy", reconcile=None)
    except LifecycleError as exc:
        assert "already used" not in str(exc), exc


def test_the_source_lock_never_locks_another_owners_run(two, engine):
    a, b, _ = two
    with transaction(engine) as conn:  # 7. Your View source lock (superuser connection)
        ap.lock_run(conn, a.run.id, user_id=a.uid)
        with pytest.raises(ap.ProposalRefused):
            ap.lock_run(conn, a.run.id, user_id=b.uid)
        with pytest.raises(ap.ProposalRefused):
            ap.lock_run(conn, str(uuid.uuid4()), user_id=a.uid)
