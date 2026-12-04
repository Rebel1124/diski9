"""CP9.5-B refinement: research reuse re-checks evidence freshness at reuse time with
the existing validator (``freshness_at``), while every original restriction - research
cutoff, exclusions, sealed grounding and provider timing, State B observation window,
schedule-known rules - stays anchored at the original research time. Read-only: the
sealed record, its digest, revisions and the ledger never change, and refusal never
starts new research."""

from __future__ import annotations

import copy
import dataclasses
from datetime import timedelta

import pytest

from diski9.football_tools import FootballStore
from diski9.match_research import sealing
from diski9.match_research.validation import validate
from diski9.research_service import reuse as ru

from . import football_tools_store as S
from .match_research_examples import category, effect, evidence, proposal, source
from .research_fakes import FakeStream, final_response, stream_events
from .test_football_tools_analytics import UNDER, single
from .test_research_service import Env


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("reuse_freshness") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def env(store_path):
    store = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    e = Env(store)
    e.path = store_path
    yield e
    store.dispose()


def squad_raw(age_hours: float, extra_evidence=()):
    pub = (S.NOW - timedelta(hours=age_hours)).isoformat()
    ret = (S.NOW - timedelta(minutes=5)).isoformat()
    ev = [
        evidence(
            "e1",
            "A first-choice player is ruled out.",
            sources=[source(published_at=pub, retrieved_at=ret)],
        ),
        *extra_evidence,
    ]
    eff = effect("home", -0.15, "availability_quality", ["e1"])
    return proposal("A", [category("squad", home=-0.15, effects=[eff])], ev)  # fmt: skip


def seal(env, raw, fixture=S.FIX_A):
    env.script(FakeStream(stream_events(final_response(raw))))
    run = env.investigate(fixture).run
    assert run.status == "succeeded", run.record["reasons"]
    return run


def at(env, later):
    """Move both the application clock and the read-only store clock to ``later``."""
    env.clock.t = later
    env.rt.store = FootballStore(f"sqlite:///{env.path}", clock=lambda: later)


def candidate(env, fixture=S.FIX_A):
    return ru.reuse_candidate(env.rt, owner=env.owner, fixture_id=fixture)


def state(env):
    return copy.deepcopy(env.repo._rows), copy.deepcopy(env.repo.ledger)


# ============================================================ freshness at reuse time
def test_reproduced_case_71h_at_sealing_73h_at_reuse(env):
    run = seal(env, squad_raw(71))
    before = state(env)
    calls = len(env.client.responses.calls)
    at(env, S.NOW + timedelta(hours=2))  # within the six-hour window
    out = candidate(env)
    assert out.candidate is None
    why = dict(out.ineligible)[run.id]
    assert why[0] == "revalidation_failed"
    assert "revalidation:stale_evidence_used" in why
    # refusal is read-only and never starts research or spends anything
    assert state(env) == before and len(env.client.responses.calls) == calls
    stored = env.repo.get(run.id)
    assert stored.status == "succeeded" and stored.record_hash == run.record_hash
    assert sealing.digest(stored.record) == run.record_hash
    from diski9.match_research.lifecycle import ResearchService  # noqa: PLC0415

    assert ResearchService(env.repo).verify(run.id) == []  # still valid history


@pytest.mark.parametrize("delta, eligible", [(timedelta(seconds=-1), True), (timedelta(0), True),
                                            (timedelta(seconds=1), False)])  # fmt: skip
def test_freshness_boundary(env, delta, eligible):
    """Squad window 72 h: evidence 70 h old at sealing, reused 2 h later (+/- 1 s)."""
    run = seal(env, squad_raw(70))
    at(env, S.NOW + timedelta(hours=2) + delta)
    out = candidate(env)
    assert (out.candidate is not None) is eligible, out.ineligible
    if not eligible:
        assert "revalidation:stale_evidence_used" in dict(out.ineligible)[run.id]


def test_still_fresh_unchanged_research_is_offered(env):
    run = seal(env, squad_raw(1))
    at(env, S.NOW + timedelta(hours=5, minutes=59))
    c = candidate(env).candidate
    assert c["run_id"] == run.id and c["option_only"]
    assert ru.revalidation_problems(env.repo.get(run.id), env.clock.t) == []


def test_original_cutoff_and_exclusions_are_preserved(env):
    """e2 was published after the research cutoff (but before the response): excluded at
    sealing. Revalidation keeps the original cutoff, so it stays excluded; naively
    validating at the reuse time would have revived it."""
    late_pub = (S.NOW + timedelta(minutes=5)).isoformat()
    e2 = evidence(
        "e2",
        "A second player is doubtful.",
        event_key="e2-key",
        sources=[
            source(published_at=late_pub, retrieved_at=(S.NOW + timedelta(minutes=6)).isoformat())
        ],
    )
    env.clock.t = S.NOW + timedelta(minutes=10)  # the call ran just after the cutoff
    run = seal(env, squad_raw(1, extra_evidence=[e2]))
    assert [r["where"] for r in run.record["excluded"]] == ["evidence.e2"]
    at(env, S.NOW + timedelta(hours=1))
    c = candidate(env).candidate
    assert c is not None and c["excluded"] == run.record["excluded"]
    naive = validate(run.record["proposal"],
                     dataclasses.replace(run.context, as_of=env.clock.t))  # fmt: skip
    assert naive.excluded == ()  # what a naive "as_of = now" would have done


def test_state_b_observation_window_preserved(env):
    run = seal(env, single("B", "home", -0.15, **UNDER), fixture=S.FIX_B)
    assert run.context.baseline.state == "B"
    at(env, S.NOW + timedelta(hours=1))
    stored = env.repo.get(run.id)
    assert stored.context.baseline == run.context.baseline  # window, cutoff, stamp unchanged
    assert ru.revalidation_problems(stored, env.clock.t) == []
    assert candidate(env, S.FIX_B).candidate["run_id"] == run.id


def test_state_c_unaffected_by_evidence_age(env):
    pub = (S.NOW - timedelta(days=40)).isoformat()  # older than every guideline
    ev = [
        evidence(
            "e1",
            "A first-choice player is ruled out.",
            categories=["squad"],
            sources=[
                source(published_at=pub, retrieved_at=(S.NOW - timedelta(minutes=5)).isoformat())
            ],
        )
    ]
    raw = proposal("C", [], ev)
    env.script(FakeStream(stream_events(final_response(raw))))
    run = env.investigate(S.FIX_C).run
    assert run.status == "succeeded" and run.record["outcome_kind"] == "qualitative_accepted"
    at(env, S.NOW + timedelta(hours=1))
    assert ru.revalidation_problems(env.repo.get(run.id), env.clock.t) == []


def test_stale_evidence_older_runs_beyond_six_hours_report_both_reasons(env):
    run = seal(env, squad_raw(71))
    at(env, S.NOW + timedelta(hours=7))
    why = dict(candidate(env).ineligible)[run.id]
    assert "expired" in why and "revalidation_failed" in why


def test_revalidation_is_read_only_and_keeps_revisions(env):
    run = seal(env, squad_raw(1))
    from diski9.match_research.lifecycle import ResearchService  # noqa: PLC0415

    svc = ResearchService(env.repo)
    raw = squad_raw(1)
    for c in raw["categories"]:
        if c["key"] == "squad":
            c["home"] = -0.10
            c["effects"][0]["value"] = -0.10
    svc.propose_revision(run.id, raw, reason="r", proposed_by_kind="user",
                         proposed_by=env.owner.user_id,
                         at=run.completed_at + timedelta(minutes=5))  # fmt: skip
    before = state(env)
    at(env, S.NOW + timedelta(hours=1))
    assert candidate(env).candidate is not None
    assert state(env) == before
    assert svc.verify(run.id) == []
