"""CP9.7 Stage 2d: edition parameter provenance (K-7, P9-CP97-EDITION-PARAMS,
addendum C.2), offline.

The rule over a snapshot's recorded per-fixture parameters, and the live builder
reading them from the Screener payloads actually used (never the configured
constant). Storage, history and fingerprints on PostgreSQL are in
``tests/backend/test_backend_cp97_stage2d_editions.py``.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import timedelta

import pytest
import sqlalchemy as sa

from diski9.backend.devdata import dev_snapshot
from diski9.challenge.config import BROAD60_432_V1
from diski9.challenge.roundsheet import build_live_snapshot, edition_params_hash
from diski9.db.schema import screener_results
from diski9.owner_tools.compare import model_configuration
from diski9.screener import goal_model as gm

from .factories import T0
from .test_app import EPL_FIX, populated  # noqa: F401  (fixture)

H1, H2 = "1111111111111111", "2222222222222222"


@pytest.fixture
def snap():
    s = dev_snapshot("dev-k7", T0, T0 + timedelta(hours=3), seed=7, config=BROAD60_432_V1)
    ids = sorted({o.fixture_id for o in s.outcomes})
    assert len(ids) >= 3
    return s, ids


def with_params(s, params):
    return dataclasses.replace(s, model_params=params)


def test_uniform_verified_hashes_are_recorded(snap):
    s, ids = snap
    assert edition_params_hash(with_params(s, dict.fromkeys(ids, H1))) == (
        H1, {"status": "recorded", "fixtures": len(ids)})  # fmt: skip


def test_missing_or_malformed_provenance_is_null(snap):
    s, ids = snap
    for bad in (None, "", "XYZ", "ABCDEF0123456789", H1 + "0", 7):
        h, d = edition_params_hash(with_params(s, {**dict.fromkeys(ids, H1), ids[0]: bad}))
        assert h is None and d["status"] == "missing" and d["missing"] == 1
    # an edition without recorded payload provenance (stored, demonstration)
    assert edition_params_hash(s) == (None, {"status": "missing", "reason": "not_recorded"})


def test_conflicting_hashes_are_null(snap):
    s, ids = snap
    h, d = edition_params_hash(with_params(s, {**dict.fromkeys(ids, H1), ids[1]: H2}))
    assert h is None and d == {"status": "conflict", "fixtures": len(ids), "values": 2}


def test_no_independent_model_is_not_applicable(snap):
    s, _ = snap
    assert edition_params_hash(with_params(s, {})) == (
        None, {"status": "not_applicable", "fixtures": 0})  # fmt: skip


def test_mixed_state_a_and_b_uses_the_state_a_fixtures_only(snap):
    """State B fixtures never enter ``model_params`` (the builder records only
    ``goal_model.available`` payloads), so they are never parameter evidence."""
    s, ids = snap
    state_a = ids[:2]  # the others are State B (market-implied): absent
    assert edition_params_hash(with_params(s, dict.fromkeys(state_a, H1)))[0] == H1


def test_only_fixtures_that_contributed_offers_count(snap):
    s, ids = snap
    # a modelled fixture with no offer in the edition (dropped, unpriced) never counts
    assert edition_params_hash(with_params(s, {**dict.fromkeys(ids, H1), 999_999: H2}))[0] == H1
    # ... including after the edition is restricted (the dict travels with the snapshot)
    r = dataclasses.replace(with_params(s, {**dict.fromkeys(ids, H1), ids[0]: H2}),
                            outcomes=tuple(o for o in s.outcomes if o.fixture_id != ids[0]))  # fmt: skip
    assert edition_params_hash(r)[0] == H1


def test_provenance_never_changes_the_fingerprint_or_the_offers(snap):
    s, ids = snap
    w = with_params(s, dict.fromkeys(ids, H1))
    assert w.fingerprint == s.fingerprint and w.outcomes == s.outcomes and w.fixtures == s.fixtures


# ----------------------------------------------- the live builder reads the payloads used
def _build(engine):
    return build_live_snapshot(engine, T0, T0, T0 + timedelta(days=30), "W", {},
                               config=BROAD60_432_V1, include_unpriced=True)  # fmt: skip


def _set_payload_params(engine, fixture_id, value):
    with engine.begin() as conn:
        for r in conn.execute(sa.select(screener_results.c.id, screener_results.c.payload)
                              .where(screener_results.c.fixture_id == fixture_id)).all():  # fmt: skip
            p = json.loads(r.payload)
            p["goal_model"]["params_hash"] = value
            conn.execute(sa.update(screener_results).where(screener_results.c.id == r.id)
                         .values(payload=json.dumps(p)))  # fmt: skip


def test_the_builder_records_the_payload_parameters_not_the_configured_ones(populated):  # noqa: F811
    s = _build(populated)
    priced = {o.fixture_id for o in s.outcomes}
    assert EPL_FIX in priced and set(s.model_params) >= priced
    assert edition_params_hash(s) == (gm.params_hash(), {"status": "recorded", "fixtures": 1})
    # payloads built with other parameters: the edition records those, not gm.params_hash()
    old = gm.params_hash(gm.PARAMS_1_0)
    assert old != gm.params_hash()
    for fid in s.model_params:
        _set_payload_params(populated, fid, old)
    assert edition_params_hash(_build(populated))[0] == old
    # unverifiable payload provenance: null
    _set_payload_params(populated, EPL_FIX, None)
    assert edition_params_hash(_build(populated)) == (
        None, {"status": "missing", "fixtures": 1, "missing": 1})  # fmt: skip


def test_parameter_compatibility_uses_the_recorded_edition_hash():
    research = {"state": "A", "identity": "recorded", "model_params_hash": H1}
    assert model_configuration(research, {"stamp": "s", "params_hash": H1}) == (
        True, "verified_same_parameters")  # fmt: skip
    assert model_configuration(research, {"stamp": "s", "params_hash": H2}) == (
        False, "verified_different_parameters")  # fmt: skip
    # historical editions (null) stay unverified; State B is never applicable
    assert model_configuration(research, {"stamp": "s", "params_hash": None}) == (
        None, "edition_parameters_not_recorded")  # fmt: skip
    assert model_configuration({"state": "B"}, {"stamp": "s", "params_hash": H1}) == (
        None, "not_applicable")  # fmt: skip
