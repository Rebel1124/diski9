"""CP9.4-B: deterministic analytics, post-seal market comparison and EV.

Synthetic football store (real ingestion, odds and cache) + the CP9.2 lifecycle with
the in-memory repository. PostgreSQL ownership, RLS and concurrent reveal tests are in
``tests/backend/test_backend_football_analytics.py``."""

from __future__ import annotations

import dataclasses
import json
import shutil
from datetime import timedelta

import pytest
from sqlalchemy import update

from diski9.db import make_engine
from diski9.db.schema import bookmakers
from diski9.football_tools import FootballStore
from diski9.football_tools.analytics import (
    ATTRIBUTION_LABEL,
    AnalyticsRefused,
    ExecutionContext,
    ResearchAnalytics,
    scenario,
)
from diski9.football_tools.research_input import prepare_research
from diski9.match_research.lifecycle import InMemoryRepository, LifecycleError, ResearchService
from diski9.match_research.provider import FakeProvider, ProviderFailure
from diski9.odds.value import edge_pp, edge_text
from diski9.screener import goal_model

from . import football_tools_store as S
from .match_research_examples import category, effect, evidence, proposal, source

DAY = timedelta(days=1)
OWNER = "user-owner"
LATER = S.NOW + timedelta(hours=1)
UNDER = {"market_assessment": "undercompensated", "market_rationale": "r"}
POST_SEAL = ExecutionContext("post_seal_workflow")
CONVERSATION = ExecutionContext("conversation")
OUTCOMES = {"home", "draw", "away", "btts_yes", "btts_no", "over", "under"}


# ------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("analytics") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def ev_items(side="home", minutes=30):
    pub = (S.NOW - timedelta(minutes=minutes)).isoformat()
    ret = (S.NOW - timedelta(minutes=5)).isoformat()
    return [
        evidence("e1", "A first-choice player is ruled out.", team=side,
                 sources=[source(published_at=pub, retrieved_at=ret)]),
    ]  # fmt: skip


def single(state, side, value, **mk):
    eff = effect(side, value, "availability_quality", ["e1"], **mk)
    return proposal(state, [category("squad", **{side: value}, effects=[eff])], ev_items(side))


def offsetting(state, **mk):
    """Two distinct events on the home side that net to zero."""
    pub = (S.NOW - timedelta(minutes=30)).isoformat()
    ret = (S.NOW - timedelta(minutes=5)).isoformat()
    ev = [
        evidence("e1", "A first-choice player is ruled out.",
                 sources=[source(published_at=pub, retrieved_at=ret)]),
        evidence("e2", "The team has won its last four matches.", claim_type="results_standings_h2h",
                 categories=["context"], event_key="event-e2",
                 sources=[source(published_at=pub, retrieved_at=ret)]),
    ]  # fmt: skip
    squad = category(
        "squad", home=-0.10,
        effects=[effect("home", -0.10, "availability_quality", ["e1"], **mk)],
    )  # fmt: skip
    ctx = category("context", home=0.10, effects=[effect("home", 0.10, "form_trend", ["e2"], **mk)])
    return proposal(state, [squad, ctx], ev)


class World:
    """One user's lifecycle + analytics over the synthetic store."""

    def __init__(self, store, principal=OWNER, clock=lambda: LATER, context=None):
        context = context or POST_SEAL
        self.store = store
        self.repo = InMemoryRepository()
        self.svc = ResearchService(self.repo)
        self.principal = principal
        self.an = ResearchAnalytics(store, self.svc, principal, context=context, clock=clock)

    def run(self, fixture_id, raw, *, provider=None, user=None):
        res, ctx = prepare_research(self.store, fixture_id)
        assert res.status == "ok", res
        run = self.svc.start(
            user_id=user or self.principal, assistant="lucy", origin="button", context=ctx,
            research_input=res.data["research_input"], provider={"provider": "fake"},
            requested_at=S.NOW,
        )  # fmt: skip
        return self.svc.execute(
            run.id, provider or FakeProvider(raw), completed_at=S.NOW + timedelta(minutes=2)
        )


def a_run(world, value=-0.15):
    run = world.run(S.FIX_A, single("A", "home", value))
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    return run


def b_run(world, raw=None):
    run = world.run(S.FIX_B, raw or single("B", "away", 0.10, **UNDER))
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    return run


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield f"{path}.{k}", k, v
            yield from walk(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")


# ------------------------------------------------------------------ scenario
def test_scenario_reuses_preview_and_goal_model(store):
    w = World(store)
    run = a_run(w)
    sc = scenario(run.context.baseline, run.outcome.proposal.values())
    eg = sc["estimated_goals"]
    assert str(eg["home"]["starting"]) == "1.32" and str(eg["home"]["adjusted"]) == "1.17"
    assert str(eg["home"]["categories"]) == "-0.15" and str(eg["away"]["adjusted"]) == "0.94"
    assert sc["probabilities"]["adjusted"] == goal_model.markets(1.17, 0.94)
    assert set(sc["probabilities"]["adjusted"]) == OUTCOMES
    assert sc["probabilities"]["stored_baseline"] == run.context.baseline.probabilities


@pytest.mark.parametrize("which", ["A", "B"])
def test_rounding_of_starting_goals_is_measured_not_attributed(store, which):
    """The stored probabilities come from the unrounded goals; the starting ones from
    the rounded goals. The difference is reported separately and is not counted as the
    effect of the qualitative research."""
    w = World(store)
    run = a_run(w) if which == "A" else b_run(w)
    sc = scenario(run.context.baseline, run.outcome.proposal.values())
    p = sc["probabilities"]
    eg = run.context.baseline.estimated_goals
    assert p["starting_from_rounded_goals"] == goal_model.markets(
        float(eg["home"]), float(eg["away"])
    )
    assert any(abs(v) > 1e-6 for v in sc["rounding_effect_pp"].values())  # real, small
    assert all(abs(v) < 0.5 for v in sc["rounding_effect_pp"].values())
    for k in OUTCOMES:
        assert sc["rounding_effect_pp"][k] == pytest.approx(
            (p["starting_from_rounded_goals"][k] - p["stored_baseline"][k]) * 100, abs=1e-12
        )


def test_run_scenario_releases_no_prices_and_no_reveal(store):
    w = World(store)
    run = a_run(w)
    r = w.an.run_scenario(run.id)
    assert r.status == "ok" and w.repo.get(run.id).revealed_at is None
    text = json.dumps(r.model_view()).lower()
    for word in ("odds", "market_probability", "consensus", "break_even", "ev_display"):
        assert word not in text


# ------------------------------------------------------------------ State A comparison
def test_state_a_current_comparison(store):
    w = World(store)
    run = a_run(w)
    r = w.an.market_comparison(run.id, basis="current")
    assert r.status == "ok"
    d = r.model_view()["data"]
    assert d["revealed_at"] == LATER.isoformat() and w.repo.get(run.id).revealed_at == LATER
    m = d["views"][0]["markets"]
    assert set(m) == {"1x2", "btts", "ou25"}
    assert {o["outcome"] for v in m.values() for o in v["outcomes"]} == OUTCOMES  # all seven
    away = m["1x2"]["outcomes"][2]
    assert away["model"]["edge_display"] == "+1.2 pp" and away["adjusted"]["ev_display"] == "+11.4%"
    assert away["break_even_probability"] == pytest.approx(1 / 3.80)
    assert m["1x2"]["eligible_for_current_value"] is True and away["actionable_positive_ev"]
    assert {(s["market"], s["outcome"]) for s in d["eligible_positive_ev"]} >= {("1x2", "away")}
    assert m["1x2"]["retrieval_observation_window"]["basis"] == "our_retrieval_observations"
    assert "provider feed times" in m["1x2"]["provider_update_times"]["note"]


def test_edge_and_ev_use_the_existing_definitions(store):
    w = World(store)
    run = a_run(w)
    m = w.an.market_comparison(run.id).model_view()["data"]["views"][0]["markets"]["1x2"]
    for o in m["outcomes"]:
        cell = o["adjusted"]
        assert cell["edge_pp"] == pytest.approx(
            (cell["probability"] - o["market_probability"]) * 100
        )
        assert cell["ev"] == pytest.approx(cell["probability"] * float(o["consensus_odds"]) - 1)


def test_parity_with_match_lab_market_value(store_path, store):
    from diski9.app import lab
    from diski9.app.data import OddsView
    from diski9.odds.consensus import load_bookmakers
    from diski9.odds.display import display_consensus

    w = World(store)
    run = a_run(w)
    sc = scenario(run.context.baseline, run.outcome.proposal.values())
    rows = w.an.market_comparison(run.id).data["views"][0]["markets"]
    eng = make_engine(f"sqlite:///{store_path}")
    with eng.connect() as conn:
        ov = OddsView(display_consensus(conn, S.FIX_A, LATER, books=load_bookmakers(conn)), True)
    eng.dispose()
    for key, market in (("1x2", "1X2"), ("btts", "BTTS"), ("ou25", "OU25")):
        mv = lab.market_value(market, ov, sc["probabilities"]["adjusted"])
        for o, ref in zip(rows[key]["outcomes"], mv.outcomes, strict=True):
            assert o["adjusted"]["edge_pp"] == ref.edge and o["adjusted"]["ev"] == ref.ev
            assert o["market_probability"] == ref.market_probability


def test_state_a_unadjusted_view_equals_the_model(store):
    w = World(store)
    run = w.run(S.FIX_A, offsetting("A"))
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    m = w.an.market_comparison(run.id).data["views"][0]
    assert m["unadjusted"]
    for o in m["markets"]["1x2"]["outcomes"]:
        assert o["adjusted_equals_model"] and o["adjusted"] == o["model"]


# ------------------------------------------------------------------ State B comparison
def test_state_b_has_no_model_edge_or_ev_anywhere(store):
    w = World(store)
    run = b_run(w)
    for basis in ("current", "research_time"):
        view = w.an.market_comparison(run.id, basis=basis).model_view()
        for path, key, _ in walk(view):
            assert key not in ("model", "edge_pp", "edge_display", "positive_edge"), path
            if key in ("ev", "ev_display", "positive_ev"):
                assert ".adjusted." in path, path  # EV only on the adjusted view
        for item in view["data"]["eligible_positive_ev"]:
            assert item["probability_view"] == "adjusted"
        assert any("independent Diski 9 statistical edge" in n for n in view["notes"])
        assert view["data"]["fit_quality"] in ("good", "approximate")


def test_state_b_attribution_sums_exactly(store):
    w = World(store)
    run = b_run(w)
    r = w.an.market_comparison(run.id, basis="current")
    d = r.data
    assert d["attribution_basis"] == "baseline_vs_current_market"
    for m in d["views"][0]["markets"].values():
        for o in m["outcomes"]:
            a = o["attribution_pp"]
            parts = (
                a["baseline_vs_current_market"]
                + a["rounding_of_starting_goals"]
                + a["qualitative_adjustments"]
            )
            assert parts == pytest.approx(a["total"], abs=1e-9)
            assert a["total"] == pytest.approx(o["adjusted"]["total_difference_pp"], abs=1e-12)
            assert o["adjusted"]["total_difference_display"] == edge_text(a["total"])
    away = d["views"][0]["markets"]["1x2"]["outcomes"][2]
    assert away["adjusted"]["total_difference_display"] == "+4.0 pp"
    assert away["adjusted"]["ev_display"] == "+12.1%"
    sc = scenario(run.context.baseline, run.outcome.proposal.values())
    p = sc["probabilities"]
    assert away["attribution_pp"]["qualitative_adjustments"] == pytest.approx(
        edge_pp(p["adjusted"]["away"], p["starting_from_rounded_goals"]["away"])
    )


@pytest.mark.parametrize("basis", ["current", "research_time"])
def test_state_b_unadjusted_and_offsetting_unlock_nothing(store, basis):
    w = World(store)
    run = b_run(w, offsetting("B", **UNDER))
    d = w.an.market_comparison(run.id, basis=basis).data
    view = d["views"][0]
    assert view["unadjusted"]
    for m in view["markets"].values():
        for o in m["outcomes"]:
            assert o["adjusted"] is None
            assert o["adjusted_unavailable_reason"] == "unadjusted_market_implied_view"
            assert "attribution_pp" not in o and not o["actionable_positive_ev"]
    assert d["eligible_positive_ev"] == []


def test_state_b_research_time_reproduces_the_fit(store):
    w = World(store)
    run = b_run(w)
    d = w.an.market_comparison(run.id, basis="research_time").model_view()
    assert d["data"]["attribution_basis"] == ATTRIBUTION_LABEL["reproduced"] == "fitting_residual"
    o = d["data"]["views"][0]["markets"]["1x2"]["outcomes"][0]
    assert "fitting_residual" in o["attribution_pp"]


def test_changed_eligibility_is_not_labelled_a_fitting_residual(store_path, tmp_path):
    copy = tmp_path / "c.sqlite"
    shutil.copy(store_path, copy)
    st = FootballStore(f"sqlite:///{copy}", clock=lambda: S.NOW)
    w = World(st)
    run = b_run(w)
    eng = make_engine(f"sqlite:///{copy}")
    with eng.begin() as conn:  # today's eligibility differs from the research time's
        conn.execute(update(bookmakers).where(bookmakers.c.id == 4).values(eligible=False))
    eng.dispose()
    d = w.an.market_comparison(run.id, basis="research_time").model_view()
    label = d["data"]["attribution_basis"]
    assert label == "baseline_vs_reconstructed_research_time_market"
    assert any("not a pure fitting residual" in n for n in d["notes"])


# ------------------------------------------------------------------ eligibility
def test_stale_prices_are_indicative_never_actionable(store):
    w = World(store, clock=lambda: S.NOW + timedelta(hours=30))  # 24 h freshness exceeded
    run = a_run(w)
    d = w.an.market_comparison(run.id, basis="current").model_view()["data"]
    m = d["views"][0]["markets"]["1x2"]
    assert m["status"] == "stale" and m["eligible_for_current_value"] is False
    assert "indicative only" in m["eligibility_reason"]
    away = m["outcomes"][2]
    assert away["adjusted"]["positive_ev"] and not away["actionable_positive_ev"]
    assert d["eligible_positive_ev"] == []
    assert d["revealed_at"] is not None  # stale prices shown are still a reveal


def test_historical_value_is_never_current_value(store):
    w = World(store)
    run = a_run(w)
    d = w.an.market_comparison(run.id, basis="research_time").model_view()
    m = d["data"]["views"][0]["markets"]["1x2"]
    assert m["status"] == "fresh" and m["eligible_for_current_value"] is False
    assert m["eligibility_reason"] == "historical reference only"
    assert (
        m["outcomes"][2]["adjusted"]["positive_ev"]
        and not m["outcomes"][2]["actionable_positive_ev"]
    )
    assert d["data"]["eligible_positive_ev"] == []
    assert d["data"]["market_reference_time"] == S.NOW.isoformat()
    assert any("not the exact market" in n for n in d["notes"])


def test_current_comparison_unavailable_after_kickoff_and_no_reveal(store):
    w = World(store, clock=lambda: S.NOW + 4 * DAY)
    run = a_run(w)
    r = w.an.market_comparison(run.id, basis="current")
    assert r.reason == "kicked_off" and w.repo.get(run.id).revealed_at is None
    assert w.an.market_comparison(run.id, basis="research_time").status == "ok"


def test_no_market_data_returns_unavailable_without_reveal(store):
    w = World(store)
    run = w.run(S.FIX_A_LATER, single("A", "away", -0.15))
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    r = w.an.market_comparison(run.id)
    assert r.status == "unavailable" and r.reason == "no_market_data"
    assert w.repo.get(run.id).revealed_at is None
    assert "odds" not in json.dumps(r.model_view())


# ------------------------------------------------------------------ reveal safeguards
@pytest.mark.parametrize(
    ("kw", "reason"),
    [
        ({"basis": "yesterday"}, "invalid_parameter"),
        ({"markets": ("1x2", "corners")}, "invalid_parameter"),
        ({"markets": ("1x2", "1x2")}, "invalid_parameter"),
    ],
)
def test_invalid_requests_reveal_nothing(store, kw, reason):
    w = World(store)
    run = a_run(w)
    r = w.an.market_comparison(run.id, **kw)
    assert r.reason == reason and r.data is None
    assert w.repo.get(run.id).revealed_at is None


def test_reveal_is_recorded_before_market_data_is_returned(store, monkeypatch):
    w = World(store)
    run = a_run(w)

    def fail(*a, **k):
        raise LifecycleError("database refused")

    monkeypatch.setattr(w.svc, "reveal_market", fail)
    r = w.an.market_comparison(run.id)
    assert r.status == "refused" and r.reason == "reveal_not_recorded" and r.data is None
    assert w.repo.get(run.id).revealed_at is None


def test_repeated_and_racing_requests_keep_one_reveal(store, monkeypatch):
    w = World(store)
    run = a_run(w)
    first = w.an.market_comparison(run.id).data["revealed_at"]
    w.an.clock = lambda: LATER + timedelta(hours=2)
    assert w.an.market_comparison(run.id).data["revealed_at"] == first
    # a racing request that loses the reveal still succeeds once the winner recorded it
    w2 = World(store)
    run2 = a_run(w2)
    real = w2.svc.reveal_market

    def lose(run_id, *, at):
        real(run_id, at=at - timedelta(minutes=1))  # the winner
        raise LifecycleError("the market reveal was recorded concurrently")

    monkeypatch.setattr(w2.svc, "reveal_market", lose)
    r = w2.an.market_comparison(run2.id)
    assert r.status == "ok" and r.data["revealed_at"] == LATER - timedelta(minutes=1)


# ------------------------------------------------------------------ gates
def test_other_users_runs_are_not_found(store):
    w = World(store)
    run = a_run(w)
    intruder = ResearchAnalytics(
        store, w.svc, "someone-else", context=POST_SEAL, clock=lambda: LATER
    )
    for call in (intruder.run_scenario, intruder.market_comparison):
        assert call(run.id).reason == "run_not_found"
    assert w.repo.get(run.id).revealed_at is None
    assert w.an.market_comparison("no-such-run").reason == "run_not_found"


def test_state_c_rejected_failed_and_cancelled_unlock_nothing(store):
    w = World(store)
    c = w.run(S.FIX_C, proposal("C", [], []))
    assert w.an.market_comparison(c.id).reason == "no_numerical_baseline"
    rejected = w.run(S.FIX_A, single("A", "home", -0.90))  # too large for the evidence
    assert rejected.status == "rejected"
    assert w.an.market_comparison(rejected.id).reason == "not_actionable"
    failed = w.run(
        S.FIX_B, None, provider=FakeProvider(failure=ProviderFailure("request", "timeout"))
    )
    assert w.an.market_comparison(failed.id).reason == "not_actionable"
    res, ctx = prepare_research(store, S.FIX_A)
    started = w.svc.start(user_id=OWNER, assistant="lucy", origin="button", context=ctx,
                          research_input=res.data["research_input"], provider={},
                          requested_at=S.NOW)  # fmt: skip
    cancelled = w.svc.cancel(started.id, completed_at=S.NOW + timedelta(minutes=1))
    assert w.an.market_comparison(cancelled.id).reason == "not_actionable"
    for run in (c, rejected, failed, cancelled):
        assert w.repo.get(run.id).revealed_at is None


def test_tampered_records_unlock_nothing(store):
    w = World(store)
    run = a_run(w)
    stored = w.repo._rows[run.id]  # the in-memory store's own row
    stored.record = {**stored.record, "status": "edited"}
    r = w.an.market_comparison(run.id)
    assert r.reason == "integrity_check_failed" and r.data is None
    assert w.repo.get(run.id).revealed_at is None


def test_active_research_on_the_fixture_blocks_post_seal_comparison(store):
    w = World(store)
    run = a_run(w)
    res, ctx = prepare_research(store, S.FIX_A)
    w.svc.start(user_id=OWNER, assistant="lucy", origin="button", context=ctx,
                research_input=res.data["research_input"], provider={},
                requested_at=S.NOW + timedelta(minutes=5))  # fmt: skip
    for call in (w.an.run_scenario, w.an.market_comparison):
        assert call(run.id).reason == "research_in_progress"
    assert w.repo.get(run.id).revealed_at is None


# ------------------------------------------------------------------ revisions
def test_original_and_approved_revisions_only(store):
    w = World(store)
    run = a_run(w)
    at = S.NOW + timedelta(minutes=10)
    revs = []
    for i, value in enumerate((-0.10, -0.20, -0.05)):
        revs.append(
            w.svc.propose_revision(
                run.id, single("A", "home", value), reason=f"r{i}", proposed_by_kind="assistant",
                proposed_by="lucy", at=at + timedelta(minutes=i),
            )
        )  # fmt: skip
    w.svc.decide_revision(run.id, 1, user_id=OWNER, decision="approved", at=at + DAY / 24)
    w.svc.decide_revision(run.id, 2, user_id=OWNER, decision="declined", at=at + DAY / 24)
    views = w.an.market_comparison(run.id).data["views"]  # revision 3 stays pending
    labels = [(v["proposal"], v.get("seq")) for v in views]
    assert labels == [("original", None), ("revision", 1)]
    assert views[1]["revised_after_reveal"] is False and views[1]["decision"] == "approved"
    rev4 = w.svc.propose_revision(
        run.id, single("A", "home", -0.25), reason="after reveal", proposed_by_kind="assistant",
        proposed_by="lucy", at=LATER + timedelta(minutes=5),
    )  # fmt: skip
    w.svc.decide_revision(run.id, rev4.seq, user_id=OWNER, decision="approved",
                          at=LATER + timedelta(minutes=6))  # fmt: skip
    views = w.an.run_scenario(run.id).data["views"]
    assert [v.get("seq") for v in views] == [None, 1, 4] and views[2]["revised_after_reveal"]
    assert str(views[0]["estimated_goals"]["home"]["adjusted"]) == "1.17"  # original unchanged
    assert w.svc.verify(run.id) == []


# ------------------------------------------------------------------ legacy records
def test_legacy_state_b_record_without_an_observation_window(store):
    w = World(store)
    res, ctx = prepare_research(store, S.FIX_B)
    legacy = dataclasses.replace(
        ctx, baseline=dataclasses.replace(ctx.baseline, observation_window_end=None)
    )
    run = w.svc.start(user_id=OWNER, assistant="lucy", origin="button", context=legacy,
                      research_input=res.data["research_input"], provider={},
                      requested_at=S.NOW)  # fmt: skip
    run = w.svc.execute(run.id, FakeProvider(single("B", "away", 0.10, **UNDER)),
                        completed_at=S.NOW + timedelta(minutes=2))  # fmt: skip
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    assert w.an.market_comparison(run.id).status == "ok"


# ------------------------------------------------------------------ execution context
def test_original_research_cannot_construct_the_service(store):
    w = World(store)
    with pytest.raises(AnalyticsRefused):
        ResearchAnalytics(store, w.svc, OWNER, context=ExecutionContext("original_research"))


@pytest.mark.parametrize("bad", [None, "post_seal_workflow", {"kind": "post_seal_workflow"}])
def test_missing_or_invalid_contexts_fail_closed(store, bad):
    w = World(store)
    with pytest.raises(AnalyticsRefused):
        ResearchAnalytics(store, w.svc, OWNER, context=bad)
    with pytest.raises(TypeError):
        ResearchAnalytics(store, w.svc, OWNER)  # no permissive default


@pytest.mark.parametrize("kind", ["", "admin", "Post_Seal_Workflow", 3])
def test_unknown_context_kinds_are_rejected(kind):
    with pytest.raises(ValueError):
        ExecutionContext(kind)


def test_conversation_may_view_scenarios_but_never_compare_or_reveal(store):
    w = World(store, context=CONVERSATION)
    run = a_run(w)
    assert w.an.run_scenario(run.id).status == "ok"
    for basis in ("current", "research_time"):
        r = w.an.market_comparison(run.id, basis=basis)
        assert r.reason == "context_not_permitted" and r.data is None
    assert w.repo.get(run.id).revealed_at is None


def test_post_seal_workflow_may_compare(store):
    w = World(store)
    run = a_run(w)
    assert w.an.context.kind == "post_seal_workflow"
    assert w.an.market_comparison(run.id).status == "ok"


def test_the_context_cannot_be_changed_after_construction(store):
    import dataclasses as dc

    w = World(store, context=CONVERSATION)
    with pytest.raises(AttributeError):
        w.an._context = POST_SEAL
    with pytest.raises(AttributeError):
        w.an.context = POST_SEAL
    with pytest.raises(dc.FrozenInstanceError):
        w.an.context.kind = "post_seal_workflow"
    run = a_run(w)
    assert w.an.market_comparison(run.id).reason == "context_not_permitted"


def test_no_method_accepts_a_caller_or_context_override(store):
    import inspect

    for method in (ResearchAnalytics.run_scenario, ResearchAnalytics.market_comparison):
        params = set(inspect.signature(method).parameters)
        assert not params & {"caller", "context", "kind", "execution_context"}, params
    w = World(store)
    run = a_run(w)
    with pytest.raises(TypeError):
        w.an.market_comparison(run.id, caller="post_seal_workflow")
    with pytest.raises(TypeError):
        w.an.run_scenario(run.id, context=POST_SEAL)


def test_original_research_cannot_reach_a_revealed_run_on_another_fixture(store):
    """While original research on Arsenal v Sunderland runs, a previously revealed
    Liverpool v Chelsea comparison is unreachable from the research execution."""
    app = World(store)
    liverpool = a_run(app)
    assert app.an.market_comparison(liverpool.id).status == "ok"  # revealed by the app
    revealed = app.repo.get(liverpool.id).revealed_at
    res, ctx = prepare_research(store, S.FIX_B)
    app.svc.start(user_id=OWNER, assistant="lucy", origin="button", context=ctx,
                  research_input=res.data["research_input"], provider={},
                  requested_at=S.NOW + timedelta(minutes=5))  # fmt: skip
    with pytest.raises(AnalyticsRefused):  # the research worker cannot build the service
        ResearchAnalytics(store, app.svc, OWNER, context=ExecutionContext("original_research"))
    # the different-fixture run stays available to the application itself
    assert app.an.market_comparison(liverpool.id, basis="research_time").status == "ok"
    assert app.repo.get(liverpool.id).revealed_at == revealed


def test_permission_is_rechecked_on_every_call(store):
    w = World(store)
    run = a_run(w)
    object.__setattr__(w.an, "_context", None)  # simulated corruption of the internal state
    for call in (w.an.run_scenario, w.an.market_comparison):
        assert call(run.id).reason == "context_not_permitted"
    assert w.repo.get(run.id).revealed_at is None
