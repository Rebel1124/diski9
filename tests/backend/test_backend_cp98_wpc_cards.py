"""CP9.8 WP-C on PostgreSQL: the newest Lucy-side turn a confirmation card is checked
against ignores explicitly informational notices, in the display query and in the guard
(the thread's advisory writer lock), and still counts every other notice and reply.
Disposable local test database only (``DISKI9_APP_TEST_DATABASE_URL``)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pg_helpers import make_user

from diski9.backend.db import transaction
from diski9.backend.repositories.conversations import PostgresConversationStore
from diski9.lucy.history import INFO_MARK, StaleReply
from diski9.lucy.sessions import Turn

NOW = datetime.now(UTC)
FID = 5151


@pytest.fixture
def bound(engine):
    with transaction(engine) as conn:
        uid = str(make_user(conn))
    return PostgresConversationStore(engine, db_role="diski9_app").bind(uid, "lucy")


def test_informational_notices_never_move_the_card_reference(bound):
    (_, reply) = bound.append(FID, [Turn("owner", "Reassess squad", NOW),
                                    Turn("lucy", "Here is my reading.", NOW)])  # fmt: skip
    bound.append(FID, [Turn("notice", "interrupted", NOW, ("voice:heard:9", INFO_MARK))])
    bound.append(FID, [Turn("notice", "merged", NOW, ("voice:merged", INFO_MARK))])
    assert bound.latest_reply_seq(FID) == reply  # display
    with bound.guard(FID, reply):  # transaction (under the writer lock)
        pass


@pytest.mark.parametrize("turn", [
    Turn("notice", "refused", NOW, status="refused"),
    Turn("notice", "corrected", NOW, ("voice:corrected",)),
    Turn("notice", "unmarked", NOW),
    Turn("notice", "heard mark only", NOW, ("voice:heard:0",)),
    Turn("lucy", "a newer reply", NOW),
])  # fmt: skip
def test_every_other_row_still_moves_it(bound, turn):
    (_, reply) = bound.append(FID, [Turn("owner", "Reassess squad", NOW),
                                    Turn("lucy", "Here is my reading.", NOW)])  # fmt: skip
    (newer,) = bound.append(FID, [turn])
    assert bound.latest_reply_seq(FID) == newer
    with pytest.raises(StaleReply), bound.guard(FID, reply):
        pass
