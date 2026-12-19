"""CP9.8 Stage D on PostgreSQL: a full-research offer is claimed at most once in the
conversation history (the durable record that a restart, a page refresh, a replay or a
concurrent confirmation meets). Disposable local test database only
(``DISKI9_APP_TEST_DATABASE_URL``)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest
from pg_helpers import make_user

from diski9.backend.db import transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.lucy.history import INFO_MARK
from diski9.lucy.sessions import Turn

NOW = datetime.now(UTC)
FID = 5252
MARK = "lucy:research_offer:abc123"


@pytest.fixture
def uid(engine):
    with transaction(engine) as conn:
        return str(make_user(conn))


def turn(mark=MARK):
    return Turn("notice", "Full research confirmed by voice.", NOW, (INFO_MARK, mark))


def bound(engine, uid):
    return PostgresConversationStore(engine, db_role="diski9_app").bind(uid, "lucy")


def test_an_offer_is_claimed_once_even_by_a_new_process(engine, uid):
    first = bound(engine, uid)
    assert isinstance(first.claim_once(FID, turn(), MARK), int)
    assert first.claim_once(FID, turn(), MARK) is None  # a replay
    assert bound(engine, uid).claim_once(FID, turn(), MARK) is None  # after a restart
    assert bound(engine, uid).claim_once(FID, turn("m2"), "m2") is not None  # another offer


def test_a_claim_is_informational_and_never_moves_the_card_reference(engine, uid):
    b = bound(engine, uid)
    b.append(FID, [Turn("lucy", "A reply.", NOW)])
    latest = b.latest_reply_seq(FID)
    b.claim_once(FID, turn(), MARK)
    assert b.latest_reply_seq(FID) == latest


def test_concurrent_confirmations_claim_exactly_once(engine, uid):
    stores = [bound(engine, uid) for _ in range(6)]
    go = threading.Barrier(len(stores))
    out = []

    def one(b):
        go.wait()
        out.append(b.claim_once(FID, turn(), MARK))

    ts = [threading.Thread(target=one, args=(b,)) for b in stores]
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)
    assert len([x for x in out if x is not None]) == 1 and out.count(None) == 5


def test_the_claim_records_whether_it_was_a_cancellation(engine, uid):
    b = bound(engine, uid)
    assert b.claimed(FID, MARK) is None
    b.claim_once(FID, Turn("notice", "Offer cancelled by voice.", NOW,
                           (INFO_MARK, MARK, "lucy:offer_cancelled")), MARK)  # fmt: skip
    assert "lucy:offer_cancelled" in bound(engine, uid).claimed(FID, MARK)
    assert bound(engine, uid).claim_once(FID, turn(), MARK) is None  # a later confirmation
