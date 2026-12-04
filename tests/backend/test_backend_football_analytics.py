"""CP9.4-B on PostgreSQL: the post-seal market comparison through the real lifecycle
repository - the one-time reveal written by the web role (``diski9_app``, which holds
``UPDATE (revealed_at)``), fail-closed refusal under a role without that privilege,
row-level security and concurrent reveals."""

from __future__ import annotations

import sys
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from pg_helpers import make_user

from diski9.backend.db import transaction
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.football_tools import FootballStore
from diski9.football_tools.analytics import ResearchAnalytics
from diski9.football_tools.research_input import prepare_research
from diski9.match_research.lifecycle import ResearchService
from diski9.match_research.provider import FakeProvider

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import football_tools_store as S  # noqa: E402
from tests.test_football_tools_analytics import POST_SEAL, UNDER, single  # noqa: E402

LATER = S.NOW + timedelta(hours=1)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("pg_analytics") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def services(engine, user):
    worker = ResearchService(
        PostgresResearchRepository(engine, user_id=user, db_role="diski9_research")
    )
    web = ResearchService(PostgresResearchRepository(engine, user_id=user, db_role="diski9_app"))
    return worker, web


def sealed(engine, store, user, fixture_id=None, raw=None):
    worker, web = services(engine, user)
    res, ctx = prepare_research(store, fixture_id or S.FIX_B)
    run = worker.start(user_id=user, assistant="lucy", origin="button", context=ctx,
                       research_input=res.data["research_input"], provider={"provider": "fake"},
                       requested_at=S.NOW)  # fmt: skip
    run = worker.execute(run.id, FakeProvider(raw or single("B", "away", 0.10, **UNDER)),
                         completed_at=S.NOW + timedelta(minutes=2))  # fmt: skip
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    return run, worker, web


@pytest.fixture
def user(engine):
    with transaction(engine) as conn:
        return str(make_user(conn))


def test_web_role_records_the_reveal_once_and_the_seal_is_unchanged(engine, store, user):
    run, _, web = sealed(engine, store, user)
    an = ResearchAnalytics(store, web, user, context=POST_SEAL, clock=lambda: LATER)
    r = an.market_comparison(run.id)
    assert r.status == "ok" and r.data["attribution_basis"] == "baseline_vs_current_market"
    after = web.repo.get(run.id)
    assert after.revealed_at == LATER and after.record_hash == run.record_hash
    assert web.verify(run.id) == []
    an.clock = lambda: LATER + timedelta(hours=1)
    assert an.market_comparison(run.id, basis="research_time").data["revealed_at"] == LATER


def test_a_role_without_the_reveal_privilege_releases_nothing(engine, store, user):
    run, worker, _ = sealed(engine, store, user)
    an = ResearchAnalytics(store, worker, user, context=POST_SEAL, clock=lambda: LATER)
    r = an.market_comparison(run.id)
    assert r.status == "refused" and r.reason == "reveal_not_recorded" and r.data is None
    assert worker.repo.get(run.id).revealed_at is None
    assert an.run_scenario(run.id).status == "ok"  # no prices, so no reveal needed


def test_row_level_security_hides_other_users_runs(engine, store, user):
    run, _, _ = sealed(engine, store, user)
    with transaction(engine) as conn:
        other = str(make_user(conn))
    _, other_web = services(engine, other)
    an = ResearchAnalytics(store, other_web, other, context=POST_SEAL, clock=lambda: LATER)
    assert an.market_comparison(run.id).reason == "run_not_found"
    assert an.run_scenario(run.id).reason == "run_not_found"
    _, web = services(engine, user)
    assert web.repo.get(run.id).revealed_at is None


def test_concurrent_comparisons_keep_a_single_reveal(engine, store, user):
    run, _, _ = sealed(engine, store, user)
    times = [LATER, LATER + timedelta(seconds=1), LATER + timedelta(seconds=2)]
    analytics = [
        ResearchAnalytics(
            store, services(engine, user)[1], user, context=POST_SEAL, clock=lambda t=t: t
        )
        for t in times
    ]
    results, barrier = [None] * len(analytics), threading.Barrier(len(analytics))

    def go(i):
        barrier.wait()
        results[i] = analytics[i].market_comparison(run.id)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(len(analytics))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert all(r is not None and r.status == "ok" for r in results), results
    revealed = {r.data["revealed_at"] for r in results}
    assert len(revealed) == 1  # one reveal, reported identically to every request
    _, web = services(engine, user)
    assert web.repo.get(run.id).revealed_at in times
