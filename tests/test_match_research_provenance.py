"""CP9.5-A: State A Goal Model provenance (P9-CP95-GMV-PROVENANCE), offline.

* The builder records the Goal Model version and parameter hash from the cached Engine
  payload that produced the estimate, never from the current constant; missing,
  malformed or mismatched provenance makes the baseline invalid (no fallback to State B
  or C, no refresh or ingestion).
* The contract accepts provenance only for State A, both fields together, well formed,
  with a recorded stamp naming that version and the baseline's rounded goals.
* The provenance is sealed when present (tampering breaks the seal), absent from legacy
  records (their canonical shape and seal are unchanged) and never shown to research.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import shutil
import sqlite3
from datetime import timedelta

import pytest

from diski9.football_tools import FootballStore
from diski9.football_tools.research_input import model_provenance, prepare_research
from diski9.match_research import sealing
from diski9.match_research.contracts import Baseline
from diski9.match_research.lifecycle import InMemoryRepository, ResearchService
from diski9.match_research.provider import FakeProvider
from diski9.screener import goal_model as gm

from . import football_tools_store as S
from .test_football_tools_analytics import single

LEGACY_BASELINE_KEYS = {"state", "source", "label", "estimated_goals", "stamp",
                        "information_cutoff", "quality"}  # fmt: skip


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("provenance") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


def edited_store(store_path, tmp_path, edit):
    """A copy of the store whose cached FIX_A payload has been edited by ``edit``."""
    path = tmp_path / "edited.sqlite"
    shutil.copy(store_path, path)
    con = sqlite3.connect(path)
    rows = con.execute(
        "SELECT id, payload FROM screener_results WHERE fixture_id = ? AND superseded_at IS NULL",
        (S.FIX_A,),
    ).fetchall()
    assert rows
    for rid, payload in rows:
        p = json.loads(payload)
        edit(p)
        con.execute("UPDATE screener_results SET payload = ? WHERE id = ?", (json.dumps(p), rid))
    con.commit()
    con.close()
    return FootballStore(f"sqlite:///{path}", clock=lambda: S.NOW)


def cached_payload(store_path) -> dict:
    con = sqlite3.connect(store_path)
    (payload,) = con.execute(
        "SELECT payload FROM screener_results WHERE fixture_id = ? AND basis = 'overall' "
        "AND superseded_at IS NULL",
        (S.FIX_A,),
    ).fetchone()
    con.close()
    return json.loads(payload)


def seal_run(store, raw=None, *, legacy=False):
    res, ctx = prepare_research(store, S.FIX_A)
    assert res.status == "ok", res
    if legacy:  # the shape of every State A run sealed before CP9.5-A
        ctx = dataclasses.replace(ctx, baseline=dataclasses.replace(
            ctx.baseline, model_version=None, model_params_hash=None, stamp=None,
            matchup=None))  # fmt: skip
    svc = ResearchService(InMemoryRepository())
    run = svc.start(user_id="u", assistant="lucy", origin="button", context=ctx,
                    research_input=res.data["research_input"], provider={"provider": "fake"},
                    requested_at=S.NOW)  # fmt: skip
    run = svc.execute(run.id, FakeProvider(raw or single("A", "home", -0.15)),
                      completed_at=S.NOW + timedelta(minutes=2))  # fmt: skip
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    return svc, run


# ------------------------------------------------------------------ builder
def test_provenance_comes_from_the_cached_payload(store_path, store):
    payload = cached_payload(store_path)
    g = payload["goal_model"]
    res, ctx = prepare_research(store, S.FIX_A)
    b = ctx.baseline
    assert (b.model_version, b.model_params_hash) == (
        g["model"]["goal_model_version"], g["params_hash"])  # fmt: skip
    assert b.stamp == f"{b.model_version}|{S.FIX_A}|{b.estimated_goals['home']}|" \
                      f"{b.estimated_goals['away']}"  # fmt: skip
    assert res.data["baseline_source"]["stamp"] == b.stamp


def test_recorded_values_are_the_payloads_not_the_constants(store_path, tmp_path, monkeypatch):
    """With a payload hash X and the authoritative expected hash also X, X is recorded -
    proving the value is read from the payload (the constant's own hash is different)."""
    other = "0123456789abcdef"
    st = edited_store(store_path, tmp_path, lambda p: p["goal_model"].update(params_hash=other))
    monkeypatch.setattr(gm, "params_hash", lambda *a: other)
    _, ctx = prepare_research(st, S.FIX_A)
    assert ctx.baseline.model_params_hash == other
    st.dispose()


@pytest.mark.parametrize(
    "edit",
    [
        lambda p: p["goal_model"].pop("model"),  # missing model block
        lambda p: p["goal_model"]["model"].pop("goal_model_version"),
        lambda p: p["goal_model"].pop("params_hash"),
        lambda p: p["goal_model"]["model"].update(goal_model_version="v1.1"),  # malformed
        lambda p: p["goal_model"].update(params_hash="NOT-A-HASH"),  # malformed
        lambda p: p["goal_model"]["model"].update(goal_model_version="1.0"),  # mismatched
        lambda p: p["goal_model"].update(params_hash="0123456789abcdef"),  # same version,
    ],  # different parameters
    ids=[
        "no_model",
        "no_version",
        "no_hash",
        "bad_version",
        "bad_hash",
        "old_version",
        "same_version_other_params",
    ],  # fmt: skip
)
def test_invalid_provenance_makes_the_baseline_invalid(store_path, tmp_path, edit):
    st = edited_store(store_path, tmp_path, edit)
    res, ctx = prepare_research(st, S.FIX_A)
    assert ctx is None and res.status == "unavailable" and res.reason == "baseline_invalid"
    assert res.data == {"baseline_condition": "invalid"}  # never State B or C instead
    st.dispose()


def test_simulated_upgrade_refuses_the_older_cached_estimate(store, monkeypatch):
    monkeypatch.setattr(gm, "GOAL_MODEL_VERSION", "1.2")
    res, ctx = prepare_research(store, S.FIX_A)
    assert ctx is None and res.reason == "baseline_invalid"


def test_model_provenance_helper_is_strict():
    good = {"goal_model": {"model": {"goal_model_version": gm.GOAL_MODEL_VERSION},
                           "params_hash": gm.params_hash()}}  # fmt: skip
    assert model_provenance(good) == (gm.GOAL_MODEL_VERSION, gm.params_hash())
    for bad in (None, {}, {"goal_model": None}, {"goal_model": {"model": "x"}}):
        assert model_provenance(bad) is None


def test_states_b_and_c_carry_no_goal_model_provenance(store):
    for fid in (S.FIX_B, S.FIX_C):
        _, ctx = prepare_research(store, fid)
        assert ctx.baseline.model_version is None and ctx.baseline.model_params_hash is None
    assert prepare_research(store, S.FIX_B)[1].baseline.stamp.startswith("mi")


# ------------------------------------------------------------------ contract
def test_contract_validates_provenance(store):
    b = prepare_research(store, S.FIX_A)[1].baseline
    rep = dataclasses.replace
    with pytest.raises(ValueError, match="together"):
        rep(b, model_params_hash=None)
    with pytest.raises(ValueError, match="malformed"):
        rep(b, model_version="one.one", stamp="one.one" + b.stamp[3:])
    with pytest.raises(ValueError, match="malformed"):
        rep(b, model_params_hash="XYZ")
    with pytest.raises(ValueError, match="stamp"):
        rep(b, stamp=b.stamp.replace(f"|{b.estimated_goals['home']}|", "|9.99|"))
    with pytest.raises(ValueError, match="stamp"):
        rep(b, stamp=None)
    b_state = prepare_research(store, S.FIX_B)[1].baseline
    with pytest.raises(ValueError, match="State A only"):
        rep(b_state, model_version="1.1", model_params_hash=gm.params_hash())


def test_research_projection_is_unchanged(store):
    b = prepare_research(store, S.FIX_A)[1].baseline
    legacy = dataclasses.replace(b, model_version=None, model_params_hash=None, stamp=None,
                                 matchup=None)  # fmt: skip
    view = b.research_view()
    assert view.pop("matchup")["verified"] is True  # CP9.5-D: the verified matchup only
    assert view == legacy.research_view()
    assert "model_version" not in json.dumps(b.research_view())


# ------------------------------------------------------------------ sealing
def test_provenance_is_sealed_and_tampering_breaks_the_seal(store):
    svc, run = seal_run(store)
    rec = run.record["baseline"]
    assert rec["model_version"] == gm.GOAL_MODEL_VERSION
    assert rec["model_params_hash"] == gm.params_hash() and rec["stamp"]
    assert svc.verify(run.id) == []
    for key, value in (("model_version", "9.9"), ("model_params_hash", "0123456789abcdef")):
        tampered = copy.deepcopy(run.record)
        tampered["baseline"][key] = value
        assert sealing.digest(tampered) != run.record_hash
        stored = svc.repo._rows[run.id]
        original = stored.record
        stored.record = tampered
        assert "run record does not match its seal" in svc.verify(run.id)
        stored.record = original
    assert svc.verify(run.id) == []


def test_legacy_records_keep_their_canonical_shape(store):
    svc, run = seal_run(store, legacy=True)
    assert set(run.record["baseline"]) == LEGACY_BASELINE_KEYS
    assert run.record["baseline"]["stamp"] is None
    assert svc.verify(run.id) == []


def test_approved_revisions_keep_the_chain(store):
    svc, run = seal_run(store)
    svc.propose_revision(run.id, single("A", "home", -0.10), reason="r",
                         proposed_by_kind="assistant", proposed_by="lucy",
                         at=S.NOW + timedelta(minutes=5))  # fmt: skip
    svc.decide_revision(run.id, 1, user_id="u", decision="approved",
                        at=S.NOW + timedelta(minutes=6))  # fmt: skip
    assert svc.verify(run.id) == []
    assert svc.repo.get(run.id).record["baseline"]["model_version"] == gm.GOAL_MODEL_VERSION


def test_goal_model_parameter_hash_is_pinned_per_version():
    """The documented invariant (a new parameter set is a new model version) is now pinned:
    changing Goal Model 1.1's parameters without a new version fails this test."""
    assert gm.GOAL_MODEL_VERSION == "1.1"
    assert gm.params_hash() == "d85a3cea30e6bc9d"
    assert gm.params_hash(gm.PARAMS_1_0) == "463105f660644ebf"


def test_baseline_dataclass_fields_have_legacy_defaults():
    fields = {f.name: f.default for f in dataclasses.fields(Baseline)}
    assert fields["model_version"] is None and fields["model_params_hash"] is None
