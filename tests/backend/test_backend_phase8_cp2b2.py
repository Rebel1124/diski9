"""Phase 8 CP2B.2 on real PostgreSQL: a European (research-only) fixture can never
enter a rolling Weekly Challenge, whatever its prices.

* publication of a rolling round whose snapshot carries a Champions League fixture
  is refused by the bound schedule's ``eligible_competitions`` (the development-round
  path is ``test_backend_phase8_cp2a::test_publication_refuses_competition_outside_
  schedule``);
* a draft naming a European fixture is refused (``not_on_sheet``);
* a later price edition that adds a European fixture is refused (outside the
  published universe).

The domestic pool builder never reads a European fixture at all
(``tests/test_phase8_cp2b2.py``); these are the database-backed layers behind it.
"""

from __future__ import annotations

import dataclasses

import pytest
from rolling_helpers import now_of, publish_rolling, reprice
from svc_helpers import principal, valid_keys

from diski9.backend.db import transaction
from diski9.backend.services import drafts, editions
from diski9.backend.services import rounds as svc
from diski9.backend.services.common import PublicationRefused, ValidationFailed

UCL = 2


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def _as_european(snap, fixture_id):
    """The snapshot with one fixture (and its offers) relabelled Champions League."""
    return dataclasses.replace(
        snap,
        fixtures=tuple(dataclasses.replace(f, league_id=UCL) if f.fixture_id == fixture_id
                       else f for f in snap.fixtures),
        outcomes=tuple(dataclasses.replace(o, league_id=UCL) if o.fixture_id == fixture_id
                       else o for o in snap.outcomes),
    )  # fmt: skip


def test_rolling_publication_refuses_a_european_fixture(engine, op):
    def euro(snap):
        return _as_european(snap, snap.fixtures[0].fixture_id)

    with pytest.raises(PublicationRefused, match="does not allow"):
        publish_rolling(engine, op, seed=8201, transform=euro)


def test_drafts_and_editions_refuse_european_fixtures(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=8202)
    with transaction(engine) as conn:  # the bound schedule allows domestic leagues only
        assert {UCL, 3}.isdisjoint(svc.round_competitions(conn, view.id))
    p = principal(engine)
    european = {"fixture_id": 7_101, "market": "1X2", "outcome": "HOME"}
    with pytest.raises(ValidationFailed) as exc:
        drafts.save_draft(engine, p, view.id, [*valid_keys(snap, 2), european],
                          expected_version=0)  # fmt: skip
    assert {i["reason"] for i in exc.value.issues} == {"not_on_sheet"}
    # a later edition cannot add a European fixture, even one priced like the others
    extra = dataclasses.replace(snap.fixtures[0], fixture_id=7_101, league_id=UCL)
    offers = [dataclasses.replace(o, fixture_id=7_101, league_id=UCL)
              for o in snap.outcomes if o.fixture_id == snap.fixtures[0].fixture_id]  # fmt: skip
    cand = reprice(snap, now_of(engine))
    cand = dataclasses.replace(cand, fixtures=(*cand.fixtures, extra),
                               outcomes=(*cand.outcomes, *offers))  # fmt: skip
    with pytest.raises(editions.EditionRefused):
        editions.publish_edition(engine, svc.SYSTEM, view.id, cand, source="development")
    assert [e["edition"] for e in editions.editions(engine, view.id)] == [1]
