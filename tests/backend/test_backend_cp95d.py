"""CP9.5-D on PostgreSQL: a research.stamp/2 historical State B run round-trips through
the research store with its matchup and freshness provenance, verifies, stays owner
isolated, and a legacy-shaped run keeps its exact record shape (register P9-CP95D-SEAL).
"""

from __future__ import annotations

import dataclasses
import uuid
from datetime import timedelta

import pytest
from pg_helpers import make_user

from diski9.backend.db import transaction
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.match_research.lifecycle import LifecycleError, ResearchService
from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
from diski9.match_research.provider import FakeProvider
from diski9.research_eval import builders as EB
from diski9.research_eval import cases as EC

pytestmark = pytest.mark.usefixtures("engine")


def _services(engine):
    with transaction(engine) as conn:
        uid = str(make_user(conn))
    worker = ResearchService(
        PostgresResearchRepository(engine, user_id=uid, db_role="diski9_research")
    )
    web = ResearchService(PostgresResearchRepository(engine, user_id=uid, db_role="diski9_app"))
    return uid, worker, web  # fmt: skip


def _no_probs(b):
    return dataclasses.replace(b, probabilities=None)


def _run(worker, uid, baseline):
    ctx = EB.context(baseline)
    fix = FixtureRef(ctx.fixture_id, 9001, "Synthetic League", ctx.home_team, ctx.away_team,
                     ctx.kickoff_at)  # fmt: skip
    ri = build_research_input(fix, baseline, ctx.as_of, freshness=Freshness(None, None))
    run = worker.start(user_id=uid, assistant="lucy", origin="button", context=ctx,
                       research_input=ri, provider={"provider": "fake"},
                       requested_at=ctx.as_of)  # fmt: skip
    raw = next(c for c in EC.CASES if c.id == "BH01").raw()
    return worker.execute(run.id, FakeProvider(raw), completed_at=ctx.as_of + timedelta(minutes=2))


def test_historical_run_round_trips_with_its_provenance(engine):
    uid, worker, web = _services(engine)
    b = EB.baseline_b_historical(changed=True)
    run = _run(worker, uid, b)
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    back = web.repo.get(run.id)
    # matchup, freshness, snapshot and change disclosure restored exactly (probabilities
    # are stored rounded to 12 places, as before CP9.5-D)
    assert _no_probs(back.context.baseline) == _no_probs(b)
    rec = back.record["baseline"]
    assert rec["stamp_contract"] == "research.stamp/2" and rec["freshness"] == "historical"
    assert rec["fixture_changed"] is True and rec["changed_fields"] == ["kickoff"]
    assert web.verify(run.id) == []


def test_legacy_shaped_run_keeps_its_record_shape(engine):
    uid, worker, web = _services(engine)
    legacy = EB.baseline_b()  # research.stamp/1: no matchup recorded
    run = _run(worker, uid, legacy)
    back = web.repo.get(run.id)
    assert _no_probs(back.context.baseline) == _no_probs(legacy)
    assert back.context.baseline.matchup is None
    assert not {"stamp_contract", "matchup", "freshness"} & set(back.record["baseline"])
    assert web.verify(run.id) == []


def test_another_user_cannot_read_the_run(engine):
    uid, worker, _ = _services(engine)
    run = _run(worker, uid, EB.baseline_b_historical())
    other = ResearchService(PostgresResearchRepository(engine, user_id=str(uuid.uuid4()),
                                                       db_role="diski9_app"))  # fmt: skip
    with pytest.raises(LifecycleError):
        other.repo.get(run.id)
