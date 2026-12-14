"""CP9.7 Stage 4F (C4): the owner's post-session check "was the waiting point answered in
this session?" is scoped to the owner, the match, its sealed research run, the point id and
the session start. S5V printed a false PASS because it matched an "A1" assessment from an
unrelated, older discussion. The SQL tested here is the very file the owner's S6 checks
run (``docs/architecture/phase9_cp97/s6_checks/a1_answered.sql``)."""

from __future__ import annotations

import re
import time
from pathlib import Path

from sqlalchemy import text
from test_backend_judgement import PgWorld

from diski9.backend.db import transaction
from diski9.research_eval import judgement_examples as J

SQL = (Path(__file__).resolve().parents[2] / "docs/architecture/phase9_cp97/s6_checks/"
       "a1_answered.sql").read_text()  # fmt: skip


def _check(engine, *, owner, fixture, sealed, since, point="A1") -> str:
    """Run the owner's SQL file with its psql variables as bind parameters."""
    sql = re.sub(r":'(\w+)'", r":\1", "\n".join(
        line for line in SQL.splitlines() if not line.lstrip().startswith("--")))  # fmt: skip
    with engine.connect() as conn:
        return conn.execute(text(sql), {"owner": owner, "fixture": str(fixture),
                                        "sealed": sealed, "since": since,
                                        "point": point}).scalar_one()  # fmt: skip


def _now(engine):
    with transaction(engine) as conn:
        return conn.execute(text("SELECT clock_timestamp()")).scalar_one()


def test_only_this_sessions_answer_on_this_sealed_run_counts(engine):
    w = PgWorld(engine)
    target = w.run
    since = _now(engine)  # the session starts before everything below
    # an UNRELATED discussion of the same owner and match (another sealed run) answers its
    # own "A1" DURING the session - this must never satisfy the check for the target run
    _, other = J.sealed("A", svc=w.seed, user_id=w.uid)
    assert other.record_hash != target.record_hash
    w.run = other
    w.play(J.full_agreement()[:2])  # argument A1 + an assessment answering it (other run)
    w.run = target
    view = w.play(J.full_agreement()[:1])  # the target run: A1 waiting, unanswered
    fid = _fixture(engine, target.id)
    args = dict(owner=w.uid, fixture=fid, sealed=target.record_hash)
    assert _check(engine, since=since, **args).startswith("NONE")  # the false PASS, fixed
    # the answer, recorded now: it counts for a session that started before it ...
    view = w.do(view, "assessment", J.full_agreement()[1][2])
    assert _check(engine, since=since, **args).startswith("PASS")
    # ... and not for a session that started after it
    time.sleep(0.01)
    later = _now(engine)
    assert _check(engine, since=later, **args).startswith("NONE")
    # another owner never matches
    other_owner = PgWorld(engine, name="A")
    assert _check(engine, since=since, owner=other_owner.uid, fixture=fid,
                  sealed=target.record_hash).startswith("NONE")  # fmt: skip
    # a different point id does not match
    assert _check(engine, since=since, point="A2", **args).startswith("NONE")


def _fixture(engine, run_id):
    with engine.connect() as conn:
        return conn.execute(text("SELECT fixture_id FROM match_research.runs WHERE id = :r"),
                            {"r": str(run_id)}).scalar_one()  # fmt: skip
