"""CP9.2-B: research lifecycle, sealing and tamper detection, rejected-run audit
integrity, market-reveal sequencing, revisions and approvals, provider failures."""

from __future__ import annotations

import copy
import dataclasses
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.match_research import sealing
from diski9.match_research.lifecycle import (
    SEALED_FIELDS,
    InMemoryRepository,
    LifecycleError,
    ResearchService,
    RevisionRejected,
)
from diski9.match_research.projection import Freshness, build_research_input
from diski9.match_research.provider import FakeProvider, ProviderFailure, ProviderResult

from . import match_research_examples as X
from .test_match_research_input_schema import FIX

T0 = X.AS_OF
OWNER = "user-owner"
PROV = {"provider": "fake", "model": "fake-model", "settings": {"reasoning": "default"}}


def setup(baseline=None):
    b = baseline or X.baseline_a()
    repo = InMemoryRepository()
    svc = ResearchService(repo)
    ctx = X.ctx(b)
    inp = build_research_input(FIX, b, T0, freshness=Freshness(X.CUTOFF_A, None))
    run = svc.start(
        user_id=OWNER,
        assistant="lucy",
        origin="voice",
        context=ctx,
        research_input=inp,
        provider=PROV,
        requested_at=T0,
    )
    return svc, repo, run


def finished(output, baseline=None):
    svc, repo, run = setup(baseline)
    done = svc.execute(run.id, FakeProvider(output), completed_at=T0 + timedelta(seconds=80))
    return svc, repo, done


# --------------------------------------------------------------------- terminal states
def test_successful_run_is_sealed_and_actionable():
    svc, _, run = finished(X.ex1_confirmed_injury())
    assert run.status == "succeeded" and run.sealed and run.actionable
    assert tuple(run.record) == SEALED_FIELDS
    assert run.record["proposal"]["categories"][1]["home"] == "-0.15"
    assert run.record["rejected_proposal_diagnostic"] is None
    assert run.record["timing"]["elapsed_s"] == 80.0
    assert svc.verify(run.id) == []


def test_state_c_qualitative_run_succeeds_but_is_not_actionable():
    svc, _, run = finished(X.ex7_no_baseline(), X.baseline_c())
    assert run.status == "succeeded" and run.sealed and not run.actionable
    assert svc.current_proposal(run.id) is None and svc.verify(run.id) == []


def test_rejected_run_is_sealed_for_audit_but_never_actionable():
    svc, _, run = finished(X.ex1_confirmed_injury(-0.60, magnitude_basis="m"))
    assert run.status == "rejected" and run.sealed and not run.actionable
    diag = run.record["rejected_proposal_diagnostic"]
    assert diag["actionable"] is False and run.record["proposal"] is None
    assert [e["id"] for e in run.record["findings"]] == ["e1"]  # findings stay usable
    assert svc.current_proposal(run.id) is None
    assert not svc.market_comparison_allowed(run.id)
    with pytest.raises(LifecycleError):
        svc.propose_revision(
            run.id,
            X.ex1_confirmed_injury(),
            reason="r",
            proposed_by_kind="user",
            proposed_by=OWNER,
            at=T0 + timedelta(hours=1),
        )
    assert svc.verify(run.id) == []


def test_invalid_output_is_a_failed_run_without_findings_or_numbers():
    svc, _, run = finished({"state": "A", "categories": "nope"})
    assert run.status == "failed" and run.sealed and not run.actionable
    assert run.record["findings"] == [] and run.record["proposal"] is None
    assert run.record["failure"]["reason"] == "schema"


@pytest.mark.parametrize("reason", ["timeout", "rate_limited", "http_500", "no_output"])
def test_provider_failure_records_stage_and_reason_only(reason):
    svc, _, run = setup()
    provider = FakeProvider(
        failure=ProviderFailure("searching", reason, elapsed_s=12.3, searches=4)
    )
    done = svc.execute(run.id, provider, completed_at=T0 + timedelta(seconds=13))
    assert done.status == "failed" and not done.actionable and done.sealed
    assert done.record["failure"]["stage"] == "searching"
    assert done.record["failure"]["reason"] == reason
    assert done.record["proposal"] is None and done.record["findings"] == []
    assert done.record["rejected_proposal_diagnostic"] is None
    assert len(provider.calls) == 1  # never retried


def test_cancelled_run():
    svc, _, run = setup()
    done = svc.cancel(run.id, completed_at=T0 + timedelta(seconds=5))
    assert done.status == "cancelled" and done.sealed and not done.actionable
    assert done.record["proposal"] is None and svc.verify(run.id) == []


def test_repeated_completion_or_cancellation_is_refused_and_record_unchanged():
    svc, repo, run = finished(X.ex1_confirmed_injury())
    before = copy.deepcopy(repo.get(run.id).record)
    with pytest.raises(LifecycleError):
        svc.complete(
            run.id, ProviderResult(X.ex5_all_zero()), completed_at=T0 + timedelta(minutes=5)
        )
    with pytest.raises(LifecycleError):
        svc.cancel(run.id, completed_at=T0 + timedelta(minutes=5))
    with pytest.raises(LifecycleError):
        svc.fail(run.id, ProviderFailure("request", "timeout"), completed_at=T0)
    assert repo.get(run.id).record == before


def test_terminal_records_cannot_be_silently_modified_through_the_store():
    _, repo, run = finished(X.ex1_confirmed_injury())
    stored = repo.get(run.id)
    stored.record["proposal"]["categories"][1]["home"] = "-0.50"
    with pytest.raises(LifecycleError):
        repo.update(stored)
    stored = repo.get(run.id)
    stored.status = "rejected"
    with pytest.raises(LifecycleError):
        repo.update(stored)


def test_one_running_research_per_fixture_and_pre_match_only():
    svc, _, run = setup()
    with pytest.raises(LifecycleError):
        svc.start(
            user_id=OWNER,
            assistant="lucy",
            origin="text",
            context=run.context,
            research_input=run.research_input,
            provider=PROV,
            requested_at=T0,
        )
    late = X.ctx(X.baseline_a(), as_of=X.KICKOFF - timedelta(minutes=1))
    with pytest.raises(LifecycleError):
        ResearchService(InMemoryRepository()).start(
            user_id=OWNER,
            assistant="lucy",
            origin="text",
            context=late,
            research_input=run.research_input,
            provider=PROV,
            requested_at=X.KICKOFF,
        )


def test_start_refuses_mismatched_or_market_input_and_credentials():
    svc = ResearchService(InMemoryRepository())
    ctx = X.ctx(X.baseline_a())
    good = build_research_input(FIX, X.baseline_a(), T0, freshness=Freshness(None, None))
    for bad in (
        {**good, "fixture": {**good["fixture"], "fixture_id": 999}},
        {**good, "baseline": X.baseline_b().research_view()},
        {**good, "odds": {"home": 1.9}},
    ):
        with pytest.raises(Exception):  # noqa: B017 - LifecycleError or InputError
            svc.start(
                user_id=OWNER,
                assistant="lucy",
                origin="text",
                context=ctx,
                research_input=bad,
                provider=PROV,
                requested_at=T0,
            )
    with pytest.raises(LifecycleError):
        svc.start(
            user_id=OWNER,
            assistant="lucy",
            origin="text",
            context=ctx,
            research_input=good,
            provider={"provider": "x", "api_key": "sk-dummy"},
            requested_at=T0,
        )


# ----------------------------------------------------------------- tamper detection
def test_tampering_with_input_record_or_fingerprint_is_detected():
    svc, repo, run = finished(X.ex1_confirmed_injury())
    row = repo._rows[run.id]
    row.research_input["form"] = {"home": {"goals_for": 99}}
    assert "research input does not match its fingerprint" in svc.verify(run.id)
    row.research_input = copy.deepcopy(run.research_input)
    assert svc.verify(run.id) == []
    row.record["proposal"]["categories"][1]["home"] = "-0.30"
    assert "run record does not match its seal" in svc.verify(run.id)
    row.record = copy.deepcopy(run.record)
    row.record["reasons"] = [{"code": "x"}]
    assert "run record does not match its seal" in svc.verify(run.id)
    row.record = copy.deepcopy(run.record)
    row.input_fingerprint = "0" * 64
    assert svc.verify(run.id)


def test_seal_is_deterministic_and_independent_of_key_order():
    _, _, run = finished(X.ex1_confirmed_injury())
    reordered = dict(reversed(list(run.record.items())))
    assert sealing.digest(reordered) == run.record_hash
    assert sealing.digest(copy.deepcopy(run.record)) == run.record_hash


def test_rejected_and_failed_records_are_tamper_evident_too():
    for output in (X.ex1_confirmed_injury(-0.60, magnitude_basis="m"), {"bad": 1}):
        svc, repo, run = finished(output)
        repo._rows[run.id].record["status"] = "succeeded"
        assert "run record does not match its seal" in svc.verify(run.id)


# ---------------------------------------------------------------- market reveal
def test_market_hidden_until_seal_and_reveal_never_mutates_the_record():
    svc, repo, run = setup()
    assert not svc.market_comparison_allowed(run.id)
    with pytest.raises(LifecycleError):
        svc.reveal_market(run.id, at=T0)
    done = svc.execute(
        run.id, FakeProvider(X.ex1_confirmed_injury()), completed_at=T0 + timedelta(minutes=1)
    )
    assert svc.market_comparison_allowed(run.id)
    seal_before, record_before = done.record_hash, copy.deepcopy(done.record)
    revealed = svc.reveal_market(run.id, at=T0 + timedelta(minutes=2))
    assert revealed.revealed_at == T0 + timedelta(minutes=2)
    assert revealed.record == record_before and revealed.record_hash == seal_before
    with pytest.raises(LifecycleError):
        svc.reveal_market(run.id, at=T0 + timedelta(minutes=3))
    assert svc.verify(run.id) == []


def test_state_b_market_comparison_only_after_seal_and_never_for_state_c():
    svc, _, run = setup(X.baseline_b())
    assert not svc.market_comparison_allowed(run.id)
    with pytest.raises(LifecycleError):
        svc.reveal_market(run.id, at=T0)
    done = svc.execute(
        run.id, FakeProvider(X.ex6_market_baseline()), completed_at=T0 + timedelta(minutes=1)
    )
    assert done.actionable and svc.market_comparison_allowed(run.id)
    seal = done.record_hash
    revealed = svc.reveal_market(run.id, at=T0 + timedelta(minutes=2))
    assert revealed.record_hash == seal and revealed.record == done.record
    svc_c, _, run_c = finished(X.ex7_no_baseline(), X.baseline_c())
    assert not svc_c.market_comparison_allowed(run_c.id)
    with pytest.raises(LifecycleError):
        svc_c.reveal_market(run_c.id, at=T0 + timedelta(hours=1))


def test_reveal_cannot_precede_the_seal_time():
    svc, _, run = finished(X.ex1_confirmed_injury())
    with pytest.raises(LifecycleError):
        svc.reveal_market(run.id, at=run.completed_at - timedelta(seconds=1))


def test_research_input_never_carries_prices_for_any_state():
    for output, b in (
        (X.ex1_confirmed_injury(), X.baseline_a()),
        (X.ex6_market_baseline(), X.baseline_b()),
    ):
        svc, repo, run = setup(b)
        provider = FakeProvider(output)
        svc.execute(run.id, provider, completed_at=T0 + timedelta(minutes=1))
        sent = provider.calls[0]
        text = repr(sent.research_input).lower()
        assert "consensus" not in text and "bookmaker" not in text and "odds" not in text
        assert sent.input_fingerprint == run.input_fingerprint


# --------------------------------------------------------------------- revisions
def _revise(svc, run, value, at_min=10, by=OWNER, kind="user", **kw):
    return svc.propose_revision(
        run.id,
        X.ex1_confirmed_injury(value, **kw),
        reason="new information",
        proposed_by_kind=kind,
        proposed_by=by,
        at=T0 + timedelta(minutes=at_min),
    )


def test_revision_chain_approval_and_current_proposal():
    svc, repo, run = finished(X.ex1_confirmed_injury())
    r1 = _revise(svc, run, -0.20)
    assert r1.seq == 1 and r1.previous_hash == run.record_hash and not r1.revised_after_reveal
    assert svc.current_proposal(run.id).source == "original"  # not approved yet
    svc.decide_revision(
        run.id, 1, user_id=OWNER, decision="approved", at=T0 + timedelta(minutes=11)
    )
    cur = svc.current_proposal(run.id)
    assert (cur.source, cur.seq) == ("revision", 1)
    assert cur.proposal.category("squad").home == Decimal("-0.2")
    # the original sealed research is untouched
    stored = repo.get(run.id)
    assert stored.record == run.record and stored.record_hash == run.record_hash
    r2 = _revise(svc, run, -0.10, at_min=20)
    assert r2.previous_hash == r1.revision_hash
    svc.decide_revision(
        run.id, 2, user_id=OWNER, decision="declined", at=T0 + timedelta(minutes=21)
    )
    assert svc.current_proposal(run.id).seq == 1  # declined revisions never become current
    assert svc.verify(run.id) == []


def test_post_reveal_revision_is_labelled_and_never_the_original():
    svc, _, run = finished(X.ex1_confirmed_injury())
    svc.reveal_market(run.id, at=T0 + timedelta(minutes=5))
    rev = _revise(svc, run, -0.20)
    assert rev.revised_after_reveal and rev.content["revised_after_reveal"] is True
    svc.decide_revision(
        run.id, 1, user_id=OWNER, decision="approved", at=T0 + timedelta(minutes=12)
    )
    cur = svc.current_proposal(run.id)
    assert cur.source == "revision" and cur.revised_after_reveal
    stored = svc.repo.get(run.id)
    assert stored.record["proposal"]["categories"][1]["home"] == "-0.15"  # original intact


def test_wrong_user_and_repeated_approval_are_refused():
    svc, _, run = finished(X.ex1_confirmed_injury())
    _revise(svc, run, -0.20)
    with pytest.raises(LifecycleError):
        svc.decide_revision(
            run.id, 1, user_id="someone-else", decision="approved", at=T0 + timedelta(hours=1)
        )
    svc.decide_revision(run.id, 1, user_id=OWNER, decision="approved", at=T0 + timedelta(hours=1))
    with pytest.raises(LifecycleError):
        svc.decide_revision(
            run.id, 1, user_id=OWNER, decision="declined", at=T0 + timedelta(hours=2)
        )
    with pytest.raises(LifecycleError):
        svc.decide_revision(
            run.id, 5, user_id=OWNER, decision="approved", at=T0 + timedelta(hours=2)
        )


def test_revision_before_seal_and_invalid_revisions_are_refused():
    svc, _, run = setup()
    with pytest.raises(LifecycleError):
        svc.propose_revision(
            run.id,
            X.ex1_confirmed_injury(),
            reason="r",
            proposed_by_kind="user",
            proposed_by=OWNER,
            at=T0 + timedelta(minutes=1),
        )
    svc.execute(
        run.id, FakeProvider(X.ex1_confirmed_injury()), completed_at=T0 + timedelta(minutes=1)
    )
    with pytest.raises(RevisionRejected) as exc:
        _revise(svc, run, -0.60, magnitude_basis="m")  # same governance rules apply
    assert "band_requirement_unmet:substantial" in exc.value.outcome.codes()
    with pytest.raises(RevisionRejected):
        svc.propose_revision(
            run.id,
            {"state": "A"},
            reason="r",
            proposed_by_kind="user",
            proposed_by=OWNER,
            at=T0 + timedelta(minutes=5),
        )
    with pytest.raises(LifecycleError):
        svc.propose_revision(
            run.id,
            X.ex1_confirmed_injury(-0.2),
            reason="  ",
            proposed_by_kind="user",
            proposed_by=OWNER,
            at=T0 + timedelta(minutes=5),
        )
    with pytest.raises(RevisionRejected):  # after kickoff
        svc.propose_revision(
            run.id,
            X.ex1_confirmed_injury(-0.2),
            reason="late",
            proposed_by_kind="user",
            proposed_by=OWNER,
            at=X.KICKOFF,
        )
    assert svc.repo.get(run.id).revisions == []  # nothing stored


def test_revision_tampering_is_detected_and_store_is_append_only():
    svc, repo, run = finished(X.ex1_confirmed_injury())
    _revise(svc, run, -0.20)
    _revise(svc, run, -0.10, at_min=20)
    row = repo._rows[run.id]
    row.revisions[0].content["reason"] = "rewritten"
    problems = svc.verify(run.id)
    assert "revision 1 does not match its hash" in problems
    row.revisions[0].content["reason"] = "new information"
    assert svc.verify(run.id) == []
    stored = repo.get(run.id)
    stored.revisions.pop()
    with pytest.raises(LifecycleError):
        repo.update(stored)
    stored = repo.get(run.id)
    stored.revisions[0] = dataclasses.replace(stored.revisions[0], previous_hash="0" * 64)
    with pytest.raises(LifecycleError):
        repo.update(stored)


def test_approval_does_not_apply_anything():
    import diski9.match_research.lifecycle as lc

    assert not any(name.startswith("apply") for name in dir(lc.ResearchService))


@pytest.mark.parametrize(
    "make", [X.ex1_confirmed_injury, X.ex2_event_two_categories, X.ex4_already_reflected]
)
def test_sealed_proposal_round_trips_through_its_stored_form(make):
    """The sealed JSON form parses back to the identical proposal (CP9.2-C storage)."""
    from diski9.match_research.contracts import parse_proposal

    _, _, run = finished(make(), X.baseline_a(1.60, 1.24))
    assert run.actionable
    assert parse_proposal(run.record["proposal"]) == run.outcome.proposal
