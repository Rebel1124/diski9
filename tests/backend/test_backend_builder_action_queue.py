"""CP9.6 (CI 229): the selection-action queue with a signed-in participant's saved draft
(real PostgreSQL). Recovery replays operations from the last state this tab
acknowledged; because the operations are idempotent and the draft accepts a newer save
from the same tab only, a lost response is reconciled without duplicating or reversing
anything, while a change from another tab or device is still reported as a conflict."""

from __future__ import annotations

import secrets
import time

import pytest
from rolling_helpers import keys_excluding, publish_rolling
from svc_helpers import principal
from test_backend_phase8_r4c import _keys, _service

from diski9.app.challenge import action_queue as aq
from diski9.app.challenge import callbacks, persist
from diski9.backend.services import drafts
from diski9.backend.services.common import Writer


@pytest.fixture
def world(engine, monkeypatch):
    op = principal(engine, role="operator")
    p = principal(engine)
    monkeypatch.setattr(persist, "participant", lambda service: p)
    monkeypatch.setattr(persist, "_owner", lambda: "owner-cp96-queue")
    view, snap, _ = publish_rolling(engine, op, seed=4711)
    service = _service(engine, view.id)
    s0 = persist.hydrate(service, {})
    return engine, p, view, service, s0, _keys(keys_excluding(snap))


def add(seq, k):
    return {"seq": seq, "op": "add", "k": k, "t": "pick", "at": 0, "ctx": {}}


def remove(seq, k):
    return {"seq": seq, "op": "remove", "k": k, "t": "pick", "at": 0, "ctx": {}}


def apply(service, state, items):
    return aq.apply_intents(service, state, items, act=callbacks.account_action,
                            lab_allowed=True)  # fmt: skip


def saved(engine, p, view):
    return [f"{k['fixture_id']}|{k['market']}|{k['outcome']}"
            for k in drafts.get_draft(engine, p, view.id).selections]  # fmt: skip


def test_a_rapid_sequence_is_saved_exactly_as_applied(world):
    engine, p, view, service, s0, k = world
    s, flashes = apply(service, s0, [add(1, k[0]), add(2, k[1]), add(3, k[2]),
                                     remove(4, k[1]), add(5, k[3])])  # fmt: skip
    assert flashes == [] and not s["acct"].get("dirty"), flashes
    assert s["selections"] == [k[0], k[2], k[3]] == saved(engine, p, view)


def test_a_processed_request_whose_response_was_lost_is_reconciled(world):
    """Processed and saved, response lost: the browser still holds ``s0``; the next
    request replays the same operations plus the new one from ``s0``."""
    engine, p, view, service, s0, k = world
    apply(service, s0, [add(1, k[0]), add(2, k[1])])  # saved; the response is lost
    assert saved(engine, p, view) == [k[0], k[1]]
    s, flashes = apply(service, s0, [add(1, k[0]), add(2, k[1]), add(3, k[2])])
    assert flashes == [] and not s["acct"].get("dirty"), flashes  # no false conflict
    assert s["selections"] == [k[0], k[1], k[2]] == saved(engine, p, view)  # nothing doubled


def test_a_partially_processed_batch_is_reconciled(world):
    engine, p, view, service, s0, k = world
    apply(service, s0, [add(1, k[0])])  # only the first of the batch was saved
    s, flashes = apply(service, s0, [add(1, k[0]), remove(2, k[0]), add(3, k[1])])
    assert flashes == [] and s["selections"] == [k[1]] == saved(engine, p, view)


def test_a_genuine_change_from_another_device_is_still_a_conflict(world):
    engine, p, view, service, s0, k = world
    s1, _ = apply(service, s0, [add(1, k[0])])
    version = drafts.get_draft(engine, p, view.id).version
    drafts.save_draft(engine, p, view.id, [k[4]], expected_version=version,
                      writer=Writer(secrets.token_urlsafe(18), time.time_ns() // 1000))  # fmt: skip
    s2, flashes = apply(service, s1, [add(2, k[1])])
    flash = aq.combine(flashes)
    assert flash and flash.get("recover") == "reload", flashes  # reported, not merged
    assert saved(engine, p, view) == [k[4]]  # the other device's draft is untouched
    assert s2["acct"].get("dirty")
