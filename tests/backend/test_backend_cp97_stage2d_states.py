"""CP9.7 Stage 2d: State A, B and C end to end on real PostgreSQL with the production
application path (durable recorder, shared proposal book, run lock, ``app_0016``).

Real sealed research runs (the structured examples ``A``, ``B_fresh`` and ``C``) are
stored through the research repository; the desk is the production ``YourViewDesk``
with ``PostgresApprovalRecorder``, ``SharedProposalBook`` and ``lock_run``. Exhaustive
refusal coverage stays in the Stage 2c/2c+ suites; this establishes the integration for
each baseline state.
"""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest
from sqlalchemy import text
from svc_helpers import principal
from test_backend_cp97_stage2c_plus import APPS, FID, PH, Research, World

from diski9.app import lucy_proposal as yp
from diski9.app.lucy_proposal_desk import YourViewDesk
from diski9.backend.repositories import your_view_approvals as ap
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services import your_view as yv
from diski9.match_research.lifecycle import ResearchService
from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
from diski9.match_research.provider import FakeProvider
from diski9.research_eval import builders as b
from diski9.research_eval import structured_examples as X
from diski9.screener import goal_model as gm


def sealed(engine, uid, name):
    svc = ResearchService(PostgresResearchRepository(engine, user_id=uid))
    raw, ctx, _ = X.case(name)
    fix = FixtureRef(FID, 39, "Synthetic League", b.FIXTURE[1], b.FIXTURE[2], b.KICKOFF,
                     "Harbour Stadium")  # fmt: skip
    cutoff = ctx.baseline.information_cutoff or b.CUTOFF_A
    inp = build_research_input(fix, ctx.baseline, b.AS_OF, freshness=Freshness(cutoff, None))
    run = svc.start(user_id=uid, assistant="lucy", origin="voice", context=ctx,
                    research_input=inp, provider={"provider": "fake", "model": "fake"},
                    requested_at=b.AS_OF)  # fmt: skip
    run = svc.execute(run.id, FakeProvider(raw), completed_at=b.AS_OF + timedelta(seconds=80))
    assert run.sealed
    return run


class StateWorld(World):
    """``World`` (Stage 2c+) on a sealed State B or C run instead of State A."""

    def __init__(self, engine, name):  # noqa: D107 - same fields as World
        self.engine = engine
        self.p = principal(engine)
        self.uid = str(self.p.user_id)
        self.run = sealed(engine, self.uid, name)
        bl = self.run.context.baseline
        stamp = bl.stamp or f"mi1|{FID}|1.50|1.10"  # State C: words only (no starting point)
        _, _, h, a = stamp.split("|")
        self.live = yp.LiveBaseline(FID, "B", stamp, {"home": yp.d2(h), "away": yp.d2(a)},
                                    gm.markets(float(h), float(a)))  # fmt: skip
        self.ctx = yv.LiveContext(FID, stamp)


def test_state_b_applies_through_the_production_path_with_its_fit_identity(engine):
    w = StateWorld(engine, "B_fresh")
    assert w.run.context.baseline.state == "B" and w.run.context.baseline.model_params_hash is None
    st = yv.zero_state()
    st["cats"]["tactics"]["away"] = 0.12  # untouched manual value
    st["manual"]["home"] = 0.03  # Section D, preserved
    yv.save_your_view(engine, w.p, w.ctx, st, expected_version=0)
    d = w.worker()
    assert isinstance(d, YourViewDesk) and d.available
    card = w.propose(d)
    assert card["refused"] is None and card["token"], card
    rows = [r for r in card["proposal"]["rows"] if r["selected"]]
    assert rows, card["proposal"]
    before = w.view().state
    assert w.apply(d, card)["outcome"] == "applied"
    v = w.view()
    for r in rows:  # exactly the approved preview's values
        got = v.state["context"][r["side"]] if r["key"] == yp.CONTEXT_KEY else \
            v.state["cats"][r["key"]][r["side"]]  # fmt: skip
        assert yp.d2(got) == yp.d2(r["after"]), r
    assert v.state["cats"]["tactics"]["away"] == before["cats"]["tactics"]["away"] == 0.12
    assert v.state["manual"] == before["manual"]
    [row] = w.apps()
    assert row["baseline_state"] == "B" and row["baseline_stamp"] == w.live.stamp
    assert row["baseline_params"] is None  # a market fit has no Goal Model parameters
    assert row["source_kind"] == "research" and str(row["run_id"]) == w.run.id
    assert w.pointer()["status"] == "consumed"
    # a moved market (another fit identity): refused, nothing rebased or written
    k, side = rows[0]["key"], rows[0]["side"]
    edited = yv.clean_state(v.state)
    if k == yp.CONTEXT_KEY:
        edited["context"][side] = 0.0
    else:
        edited["cats"][k][side] = 0.0
    v = yv.save_your_view(engine, w.p, w.ctx, edited, expected_version=v.version)
    card = w.propose(d, areas=[k])
    assert card["token"], card
    d.box["live"] = dataclasses.replace(w.live, stamp=f"mi1|{FID}|1.70|1.00")
    assert w.apply(d, card)["outcome"] == "stale"
    assert len(w.apps()) == 1 and w.view().version == v.version


def test_state_c_is_qualitative_only_and_writes_nothing(engine):
    w = StateWorld(engine, "C")
    assert w.run.context.baseline.state == "C"
    d = w.worker()
    card = w.propose(d)
    assert card["refused"] == "words_only" and card["token"] is None
    assert w.apps() == [] and w.view().version == 0
    with engine.connect() as conn:
        assert conn.execute(text(f"SELECT count(*) FROM {APPS} WHERE user_id = :u"),
                            {"u": w.uid}).scalar() == 0  # fmt: skip


def test_the_state_a_example_still_needs_its_recorded_parameters(engine):
    """State A without recorded Goal Model identity is never applied (legacy research)."""
    w = StateWorld(engine, "A")  # the plain example: no model version or parameter hash
    w.live = yp.LiveBaseline(FID, "A", f"1.1|{FID}|1.48|1.12",
                             {"home": yp.d2("1.48"), "away": yp.d2("1.12")},
                             gm.markets(1.48, 1.12), params_hash=PH)  # fmt: skip
    d = w.worker()
    assert w.propose(d)["refused"] == "unverified_legacy"
    assert w.apps() == []


@pytest.fixture(autouse=True)
def _desk_is_the_production_one():
    """These tests use the production classes, not test doubles."""
    assert Research is not None and ap.PostgresApprovalRecorder and ap.SharedProposalBook
