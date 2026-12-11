"""CP9.6 (CI 229): the selection-action queue's server side, without a browser.

``apply_intents`` applies queued operations in order through the reducer's
``account_action`` (here the demonstration round: no persistence). The browser side is
covered by ``test_builder_rapid_selection.py``; signed-in drafts by
``tests/backend/test_backend_builder_action_queue.py``.
"""

from __future__ import annotations

import pytest

from diski9.app.challenge import action_queue as aq
from diski9.app.challenge import callbacks as cb
from diski9.app.challenge.service import ChallengeService, key_str
from diski9.challenge.structured import SelectionBlock, selection_blocks

from .test_challenge_ui import _Data, valid_keys


@pytest.fixture(scope="module")
def svc():
    return ChallengeService(_Data())


@pytest.fixture
def base(svc):
    s, _ = cb.apply_action(svc, None, "mode", "demo")
    return s


def it(seq, op, k=None, t="pick", ctx=None):
    return {"seq": seq, "op": op, "k": k, "t": t, "at": 0, "ctx": ctx or {}}


def run(svc, state, items, lab_allowed=True, act=cb.account_action):
    return aq.apply_intents(svc, state, items, act=act, lab_allowed=lab_allowed)


def test_pending_items_follow_the_acknowledged_mark_in_sequence_order():
    q = {"items": [it(3, "add", "c"), it(1, "add", "a"), it(2, "add", "b")]}
    assert [i["seq"] for i in aq.pending_items(q, {"applied": 1})] == [2, 3]
    assert aq.pending_items(q, {"applied": 3}) == [] and aq.pending_items(None, {}) == []


def test_operations_apply_in_order_and_record_the_mark(svc, base):
    a, b, c, d = valid_keys(svc.demo())[:4]
    s, flashes = run(svc, base, [it(1, "add", a), it(2, "add", b), it(3, "remove", a),
                                 it(4, "add", c), it(5, "add", d), it(6, "remove", d)])  # fmt: skip
    assert s["selections"] == [b, c] and s["applied"] == 6 and flashes == []


def test_replaying_operations_never_duplicates_or_reverses_them(svc, base):
    """An add/remove whose outcome is unknown is replayed from the last acknowledged
    state (or after it was applied): the result is the same (no toggle hazard)."""
    a, b = valid_keys(svc.demo())[:2]
    ops = [it(1, "add", a), it(2, "add", b), it(3, "remove", b)]
    once, _ = run(svc, base, ops)
    partial, _ = run(svc, base, ops[:1])  # the lost request had applied only the first
    again, _ = run(svc, {**partial, "applied": 0}, ops)  # replayed in full on top of it
    twice, _ = run(svc, {**once, "applied": 0}, ops)  # replayed after all was applied
    assert partial["selections"] == [a]
    assert once["selections"] == again["selections"] == twice["selections"] == [a]


def test_an_operation_from_another_mode_or_round_is_not_applied(svc, base):
    a, b = valid_keys(svc.demo())[:2]
    rnd = base.get("round_id")
    s, flashes = run(svc, base, [
        it(1, "add", a, ctx={"mode": "live"}),  # made before a switch to the demo round
        it(2, "add", b, ctx={"mode": "demo", "round": f"{rnd}-other"}),  # another round
    ])  # fmt: skip
    assert s["selections"] == [] and s["applied"] == 2
    assert aq.NOT_APPLIED_CONTEXT in aq.combine(flashes)["text"]
    s, _ = run(svc, base, [it(1, "add", a, ctx={"mode": "demo", "round": rnd})])
    assert s["selections"] == [a]  # the same mode and round: applied


def test_a_refused_pick_is_reported_and_the_others_kept(svc, base):
    snap = svc.demo()
    cfg = snap.config
    chosen, keys, extra = [], [], None
    for bucket in reversed(cfg.bucket_codes):
        chosen, keys = [], []
        for o in snap.outcomes:
            if cfg.classify(o.market_probability) != bucket or o.fixture_id in {
                    x.fixture_id for x in chosen}:  # fmt: skip
                continue
            block = selection_blocks(chosen, snap.outcomes, snap.snapshot_at, cfg).get(o.key)
            if block is None:
                chosen.append(o)
                keys.append(key_str(o.key))
            elif block is SelectionBlock.BUCKET_FULL and chosen:
                extra = key_str(o.key)
                break
        if extra:
            break
    items = [it(i + 1, "add", k) for i, k in enumerate([*keys, extra])]
    s, flashes = run(svc, base, items)
    assert s["selections"] == keys and s["applied"] == len(items)
    assert "bucket is full" in aq.combine(flashes)["text"]


def test_a_failing_operation_is_reported_isolated_and_not_retried(svc, base):
    a, b, c = valid_keys(svc.demo())[:3]

    def flaky(service, state, action, arg, personal):
        if arg == b:
            raise RuntimeError("boom")
        return cb.account_action(service, state, action, arg, personal)

    s, flashes = run(svc, base, [it(1, "add", a), it(2, "add", b), it(3, "add", c)], act=flaky)
    assert s["selections"] == [a, c] and s["applied"] == 3  # never silently retried
    assert aq.combine(flashes)["text"] == aq.NOT_APPLIED_ERROR


def test_match_lab_operations_are_refused_when_the_lab_shows_latest_data(svc, base):
    a, b = valid_keys(svc.demo())[:2]
    items = [it(1, "add", a, t="labpick"), it(2, "add", b, t="pick")]
    s, flashes = run(svc, base, items, lab_allowed=False)
    assert s["selections"] == [b] and aq.combine(flashes)["text"] == cb.LATEST_REFUSED
    s, flashes = run(svc, base, items, lab_allowed=True)
    assert s["selections"] == [a, b] and flashes == []


def test_review_and_submission_wait_when_the_portfolio_just_changed():
    assert aq.review_blocked("submit", None, changed=True)
    assert aq.review_blocked("nav", "review", changed=True)
    assert not aq.review_blocked("nav", "build", changed=True)
    assert not aq.review_blocked("submit", None, changed=False)
    assert not aq.review_blocked("withdraw", None, changed=True)


def test_one_flash_per_batch_never_hides_a_refusal():
    warn = lambda t: {"text": t, "kind": "warn"}  # noqa: E731
    assert aq.combine([]) is None and aq.combine([None]) is None
    assert aq.combine([warn("A."), warn("B."), warn("A.")])["text"] == "A. B."
    rec = {"text": "conflict", "kind": "warn", "recover": "reload"}
    assert aq.combine([warn("A."), rec, warn("B.")]) is rec  # a save problem comes first
    ask = {"text": "Replace?", "kind": "confirm", "replace": "k"}
    assert aq.combine([warn("A."), ask]) is ask
    ok = {"text": "Replaced.", "kind": "ok"}
    assert aq.combine([warn("A."), ok]) == warn("A.")  # the refusal is not hidden


def test_capture_script_records_taps_as_idempotent_operations():
    js = aq.CAPTURE_JS
    # pick resolves to add/remove from the participant's view; every other button has
    # a fixed operation; counts (not trigger lists) find the taps; context is stamped
    assert '"pick":"toggle"' in js and "view.has(inp.id.k) ? 'remove' : 'add'" in js
    assert "for (let i = was; i < now; i++)" in js and "ctx: ctx" in js
    assert "it.seq > applied" in js  # acknowledged operations are pruned, nothing else
    assert "Math.max(q0.seq || 0, applied)" in js  # sequence numbers never reused


def _capture(inputs_list, q0, session):
    """Run the browser capture function in Node with a stand-in Dash context."""
    import json
    import shutil
    import subprocess

    if shutil.which("node") is None:
        pytest.skip("node not available")
    script = f"""
    global.window = {{dash_clientside: {{no_update: '__no_update__',
        callback_context: {{inputs_list: {json.dumps(inputs_list)}}}}}}};
    const f = {aq.CAPTURE_JS};
    const args = {json.dumps(inputs_list)}.map(g => g.map(i => i.value));
    const out = f(...args, {json.dumps(q0)}, {json.dumps(session)});
    console.log(JSON.stringify(out));
    """
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def _btn(t, k, n):
    return {"id": {"k": k, "t": t}, "property": "n_clicks", "value": n}


def test_capture_records_every_tap_even_when_two_arrive_in_one_call():
    """Two taps that reach the capture together (a double tap on one outcome, and a tap
    on another) are each recorded, in order, as idempotent operations."""
    q = _capture([[_btn("pick", "1|1X2|HOME", 2), _btn("pick", "2|1X2|AWAY", 1)]], {}, {})
    ops = [(i["op"], i["k"], i["seq"]) for i in q["items"]]
    assert ops == [("add", "1|1X2|HOME", 1), ("remove", "1|1X2|HOME", 2),
                   ("add", "2|1X2|AWAY", 3)]  # fmt: skip
    assert q["multi"] == 1  # recorded as a merged call (diagnostic)


def test_capture_resolves_taps_against_what_the_participant_sees():
    """A tap on an acknowledged selection is a removal; a re-rendered button (count back
    to 0) records nothing; acknowledged operations are pruned and sequence numbers are
    never reused after a reload (they continue from the session's ``applied`` mark)."""
    session = {"selections": ["1|1X2|HOME"], "applied": 7, "mode": "demo", "round_id": "r1"}
    q0 = {"seq": 7, "seen": {'{"k":"1|1X2|HOME","t":"pick"}': 3},
          "items": [{"seq": 7, "op": "add", "k": "1|1X2|HOME"}]}  # fmt: skip
    q = _capture([[_btn("pick", "1|1X2|HOME", 4)]], q0, session)
    assert [(i["seq"], i["op"]) for i in q["items"]] == [(8, "remove")]
    assert q["items"][0]["ctx"] == {"mode": "demo", "round": "r1"}
    again = _capture([[_btn("pick", "1|1X2|HOME", 0)]], q, session)
    assert again == "__no_update__"  # a redraw is not a tap
    fresh = _capture([[_btn("remove", "1|1X2|HOME", 1)]], {}, session)  # after a reload
    assert [(i["seq"], i["op"]) for i in fresh["items"]] == [(8, "remove")]
