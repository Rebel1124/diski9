"""CP9.7 Stage 2d: edition parameter provenance on real PostgreSQL (K-7,
P9-CP97-EDITION-PARAMS, addendum C.2). No migration: ``round_snapshots.params_hash``
exists (nullable) and is written once at INSERT.

* a newly published edition records the verified uniform hash of the payloads used,
  and null (with an internal diagnostic) when missing, conflicting or not applicable;
* earlier editions keep their null, fingerprint and stored rows exactly;
* the stored edition round-trips with its fingerprint, and the offers (probabilities,
  odds) and every consumer are unchanged by the provenance;
* owner tools' parameter compatibility reads the recorded hash.
"""

from __future__ import annotations

import dataclasses

import sqlalchemy as sa
from rolling_helpers import now_of, publish_rolling, reprice
from svc_helpers import principal

from diski9.backend.db import transaction
from diski9.backend.db.schema import round_snapshots, snapshot_offers
from diski9.backend.services import editions, snapshots
from diski9.backend.services import rounds as svc
from diski9.owner_tools import adapters
from diski9.owner_tools.compare import model_configuration

H1, H2 = "1111111111111111", "2222222222222222"


def _row(engine, sid):
    with transaction(engine) as conn:
        return conn.execute(sa.select(round_snapshots).where(round_snapshots.c.id == sid)).one()


def _offers(engine, sid):
    with transaction(engine) as conn:
        rows = conn.execute(sa.select(snapshot_offers).where(snapshot_offers.c.snapshot_id == sid)
                            .order_by(snapshot_offers.c.fixture_id, snapshot_offers.c.market,
                                      snapshot_offers.c.outcome)).all()  # fmt: skip
    return [(r.fixture_id, r.market, r.outcome, r.market_prob, r.consensus_odds, r.model_prob)
            for r in rows]  # fmt: skip


def _publish(engine, view, snap, params):
    cand = dataclasses.replace(reprice(snap, now_of(engine)), model_params=params)
    return editions.publish_edition(engine, svc.SYSTEM, view.id, cand, source="development"), cand


def test_new_editions_record_verified_provenance_and_history_is_untouched(engine):
    op = principal(engine, role="operator")
    view, snap, _ = publish_rolling(engine, op)
    ids = sorted({o.fixture_id for o in snap.outcomes})
    with transaction(engine) as conn:
        first_id, first_no = snapshots.current_edition(conn, view.id)
    first = _row(engine, first_id)
    assert first_no == 1 and first.params_hash is None  # published before: no provenance

    cases = [
        (dict.fromkeys(ids, H1), H1, "recorded"),
        ({**dict.fromkeys(ids, H1), ids[0]: H2}, None, "conflict"),
        ({**dict.fromkeys(ids, H1), ids[0]: None}, None, "missing"),
        ({}, None, "not_applicable"),  # all State B (market-implied) or no model
        (dict.fromkeys(ids[:3], H2), H2, "recorded"),  # mixed A/B: the State A fixtures
    ]
    for params, expected, status in cases:
        e, cand = _publish(engine, view, snap, params)
        row = _row(engine, e.snapshot_id)
        assert row.params_hash == expected
        assert row.feasibility["diagnostics"]["params_hash_provenance"]["status"] == status
        # the fingerprint ignores provenance; the stored edition verifies and round-trips
        assert row.fingerprint == dataclasses.replace(cand, model_params=None).fingerprint
        with transaction(engine) as conn:
            loaded = snapshots.load_snapshot(conn, view.id, snapshot_id=e.snapshot_id)
        assert loaded.fingerprint == row.fingerprint and loaded.outcomes == cand.outcomes
        # probabilities and odds are exactly those of the same edition without provenance
        assert _offers(engine, e.snapshot_id) == _offers(engine, first_id)

    # the first edition is exactly as published: never back-filled
    again = _row(engine, first_id)
    assert again == first

    # owner tools: compatibility reads the recorded hash, earlier editions stay unverified
    with transaction(engine) as conn:
        eds, _ = adapters.editions(conn, view.id)
    hashes = [e["params_hash"] for e in eds]
    assert hashes == [None, H1, None, None, None, H2]
    research = {"state": "A", "identity": "recorded", "model_params_hash": H1}
    assert model_configuration(research, {**eds[1], "stamp": "s"})[1] == "verified_same_parameters"
    assert model_configuration(research, {**eds[0], "stamp": "s"})[1] == (
        "edition_parameters_not_recorded")  # fmt: skip


def test_provenance_changes_no_offer_value(engine):
    """The same candidate stored with and without provenance: identical offers."""
    op = principal(engine, role="operator")
    view, snap, _ = publish_rolling(engine, op, seed=2027)
    ids = sorted({o.fixture_id for o in snap.outcomes})
    cand = reprice(snap, now_of(engine))
    a = editions.publish_edition(engine, svc.SYSTEM, view.id, cand, source="development")
    b = editions.publish_edition(engine, svc.SYSTEM, view.id,
                                 dataclasses.replace(cand, model_params=dict.fromkeys(ids, H1)),
                                 source="development")  # fmt: skip
    assert _offers(engine, a.snapshot_id) == _offers(engine, b.snapshot_id)
    ra, rb = _row(engine, a.snapshot_id), _row(engine, b.snapshot_id)
    assert (ra.params_hash, rb.params_hash) == (None, H1)
    assert ra.fingerprint == rb.fingerprint and ra.model_version == rb.model_version
