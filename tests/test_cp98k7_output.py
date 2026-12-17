# ruff: noqa: F811
"""CP9.8 K7: cumulative output enforcement and conservative unknown usage.

Before each model call the requested ``max_output_tokens`` (reasoning included, as the
provider counts it) is bounded by what is left of the turn's 2,400-token output
reservation, so four calls of the model's own 700 can no longer reach 2,800; a call whose
usage is missing or malformed counts as having used its whole estimate and bound, and the
turn then settles as unknown (the whole reservation) rather than on the reported part.

The real engine, registry, Responses adapter (the exact request body), reservation and
settlement, over an offline transport. No provider, no paid call."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from tests.test_cp97_stage4a_turn_capacity import store, world  # noqa: F401 - fixtures


class Provider:
    """Answers each call from ``steps`` and reports the usage each step names. A step is
    ``(kind, output_tokens, usage_override)``: kind ``tool`` (a cheap read-only tool call)
    or ``text`` (the reply); usage_override ``"missing"`` / a dict replaces the usage."""

    def __init__(self, steps, input_tokens=9_000):
        self.steps, self.seen, self.inp = list(steps), [], input_tokens

    def __call__(self, payload):
        self.seen.append({"max_output_tokens": payload["max_output_tokens"],
                          "final": payload.get("tool_choice") == "none"})  # fmt: skip
        kind, out, override = self.steps.pop(0)
        usage = {"input_tokens": self.inp, "output_tokens": out,
                 "input_tokens_details": {"cached_tokens": 0}}  # fmt: skip
        if override == "missing":
            usage = None
        elif isinstance(override, dict):
            usage = override
        body = {"status": "completed", "usage": usage}
        if kind == "text":
            body["output"] = [{"type": "message",
                               "content": [{"type": "output_text", "text": "Done."}]}]  # fmt: skip
        else:
            n = len(self.seen)
            body["output"] = [{"type": "function_call", "call_id": f"c{n}",
                               "name": "standings", "arguments": json.dumps({"n": n})}]  # fmt: skip
        return body


def _turn(store, steps, **kw):  # noqa: F811
    from diski9.lucy import engine as eng
    from diski9.lucy.demo import demo_owner, demo_runtime
    from diski9.lucy.model import OpenAIConversationModel
    from diski9.lucy.service import LucyService
    from diski9.match_research.lifecycle import InMemoryRepository
    from tests import demo_store as D
    from tests.research_fakes import FakeClient

    prov = Provider(steps, **kw)
    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    model = OpenAIConversationModel(FakeClient(*([prov] * len(prov.steps))))
    svc = LucyService(store=store, runtime=rt, model=model, principal=lambda: demo_owner(D.NOW))
    _, own = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    res = eng.run_turn(rt, own, s, "Where do they stand?", model=model, store=store,
                       research=lambda fid: None)  # fmt: skip
    return res, prov, repo, None


def test_the_request_body_carries_the_bound_never_more_than_the_models_own():
    from diski9.lucy.model import OpenAIConversationModel

    m = OpenAIConversationModel(object())
    assert m.payload("i", [], [])["max_output_tokens"] == 700  # unchanged default
    assert m.payload("i", [], [], max_output_tokens=600)["max_output_tokens"] == 600
    assert m.payload("i", [], [], max_output_tokens=900)["max_output_tokens"] == 700
    assert m.payload("i", [], [], max_output_tokens=-3)["max_output_tokens"] == 0
    assert m.payload("i", [], [], final=True, max_output_tokens=650)["tool_choice"] == "none"


def test_below_the_boundary_every_call_asks_for_the_models_own_700(store):  # noqa: F811
    res, prov, *_ = _turn(store, [("tool", 300, None), ("tool", 300, None), ("text", 400, None)])
    assert res.status == "completed"
    assert [c["max_output_tokens"] for c in prov.seen] == [700, 700, 700]
    assert res.usage["openai_output"] == 1_000


def test_exact_boundary_the_last_call_asks_only_for_what_is_left(store):  # noqa: F811
    from diski9.lucy import engine as eng

    # 600 + 600 + 600 used: the reserved-room rule admits a fourth call (1,800 + 600 =
    # 2,400) and its bound is exactly what is left - 600, not the model's 700 (the old
    # worst case was 1,800 + 700 = 2,500)
    steps = [("tool", 600, None)] * 3 + [("text", 600, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.status == "completed"
    assert [c["max_output_tokens"] for c in prov.seen] == [700, 700, 700, 600]
    assert prov.seen[-1]["final"] is True
    assert res.usage["openai_output"] == eng.TURN_RESERVATION["openai_output"]
    assert sum(c["max_output_tokens"] for c in prov.seen[-1:]) + 1_800 <= 2_400


def test_between_the_boundaries_the_bound_shrinks_with_reported_output(store):  # noqa: F811
    steps = [("tool", 650, None), ("tool", 650, None), ("text", 500, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.status == "completed"
    # 2,400 - 1,300 = 1,100 left: the model's own 700 is the smaller bound
    assert [c["max_output_tokens"] for c in prov.seen] == [700, 700, 700]
    steps = [("tool", 700, None), ("tool", 590, None), ("text", 500, None)]
    res, prov, *_ = _turn(store, steps)
    assert [c["max_output_tokens"] for c in prov.seen] == [700, 700, 700]  # 1,110 left


def test_above_the_boundary_nothing_more_is_sent_and_nothing_retried(store):  # noqa: F811
    # 1,801 output reported before the fourth call: 1,801 + 600 > 2,400, so nothing is sent
    steps = [("tool", 700, None), ("tool", 700, None), ("tool", 401, None), ("text", 1, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.status == "failed" and res.detail == "turn_limit:reserved_room_call_4"
    assert len(prov.seen) == 3  # never sent, never retried
    assert res.usage["openai_output"] == 1_801  # reported usage settled in full


def test_reasoning_heavy_output_counts_in_full(store):  # noqa: F811
    from diski9.lucy.model import usage_units

    u = {"input_tokens": 100, "output_tokens": 690,
         "output_tokens_details": {"reasoning_tokens": 660}}  # fmt: skip
    assert usage_units(u)["openai_output"] == 690  # reasoning is part of output_tokens
    reasoning = {"input_tokens": 9_000, "output_tokens": 690,
                 "input_tokens_details": {"cached_tokens": 0},
                 "output_tokens_details": {"reasoning_tokens": 660}}  # fmt: skip
    steps = [("tool", 0, reasoning), ("tool", 0, reasoning), ("text", 0, reasoning)]
    res, prov, *_ = _turn(store, steps)
    assert res.status == "completed" and res.usage["openai_output"] == 2_070
    # after 1,380 used, the third call may ask for 700 (1,020 left)
    assert [c["max_output_tokens"] for c in prov.seen] == [700, 700, 700]


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        {"input_tokens": 9_000},  # no output count
        {"input_tokens": 9_000, "output_tokens": "lots"},
        {"input_tokens": -1, "output_tokens": 10},
        {"input_tokens": 100, "output_tokens": 10, "input_tokens_details": {"cached_tokens": 900}},
        {"input_tokens": True, "output_tokens": 10},
    ],
)
def test_missing_or_malformed_usage_is_unknown_never_zero(bad):
    from diski9.lucy.model import usage_units

    assert usage_units(None if bad == "missing" else bad) == {}


def test_an_unknown_call_counts_its_whole_bound_and_the_turn_settles_conservatively(
    store,
):  # noqa: F811
    # call 1 reports nothing: it is assumed to have used its estimate and all 700 output.
    # Calls 2 and 3 report 700 each: 2,100 counted, so a fourth call (2,100 + 600) is not
    # admitted even though only 1,400 output was reported
    steps = [("tool", 0, "missing"), ("tool", 700, None), ("tool", 700, None), ("text", 1, None)]
    res, prov, repo, _ = _turn(store, steps)
    assert res.status == "failed" and res.detail == "turn_limit:reserved_room_call_4"
    assert len(prov.seen) == 3
    # the reported part (two calls) understates the turn: settled as unknown - the whole
    # reservation - never as the two reported calls only
    assert res.charge_basis == "unreported_reservation"


def test_unknown_usage_settles_in_full_reservation_but_reported_above_it_wins(store, monkeypatch):  # noqa: F811

    # one unknown call then a reply: the turn completes and is charged its reservation
    res, prov, *_ = _turn(store, [("tool", 0, "missing"), ("text", 300, None)])
    assert res.status == "completed" and res.charge_basis == "unreported_reservation"
    assert Decimal(res.estimated_usd) > 0
    # a wholly reported turn still settles on what was reported
    res2, *_ = _turn(store, [("tool", 300, None), ("text", 300, None)])
    assert res2.charge_basis == "reported"
    assert Decimal(res2.estimated_usd) < Decimal(res.estimated_usd)


def test_a_provider_overrun_is_charged_in_full_and_bounds_what_follows(store):  # noqa: F811
    # the provider reports 1,000 output on a 700 request (a provider fault): charged in
    # full, flagged, and the next request is bounded by what is actually left
    steps = [("tool", 1_000, None), ("tool", 300, None), ("text", 300, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.status == "completed"
    assert res.usage["openai_output"] == 1_600
    assert [c["max_output_tokens"] for c in prov.seen] == [700, 700, 700]
    # a large overrun leaves less than a call's room: nothing more is sent
    steps = [("tool", 1_900, None), ("text", 1, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.detail == "turn_limit:reserved_room_call_2" and len(prov.seen) == 1
    assert res.usage["openai_output"] == 1_900 and res.charge_basis == "reported"


def test_the_output_floor_refuses_before_sending(store, monkeypatch):  # noqa: F811
    from diski9.lucy import engine as eng

    # unreachable under the real reservation (the reserved-room rule keeps 600 for any
    # call that is sent); shown with a reservation of 1,000 calls of 2 tokens each
    monkeypatch.setattr(eng, "MAX_MODEL_CALLS", 1_000)
    steps = [("tool", 2_390, None), ("text", 1, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.detail == "turn_limit:output_allowance_call_2" and len(prov.seen) == 1


def test_the_diagnostics_record_bounds_unknowns_and_overruns_as_numbers(store, caplog):  # noqa: F811
    import logging

    caplog.set_level(logging.INFO, logger="diski9.lucy.engine")
    _turn(store, [("tool", 0, "missing"), ("tool", 900, None), ("text", 300, None)])
    line = [r.getMessage() for r in caplog.records
            if r.name == "diski9.lucy.engine" and "lucy turn" in r.getMessage()][-1]  # fmt: skip
    diag = json.loads(line[line.index("{") :])
    assert diag["out_bounds"] == [700, 700, 700]
    assert diag["unknown_usage"] == 1 and diag["output_overrun"] == 1


def test_the_input_room_counts_an_unknown_calls_whole_estimate(store, monkeypatch):  # noqa: F811
    """Each request is estimated at 50,000 input tokens: after an unknown first call (its
    50,000 assumed) and a reported second (9,000), only 49,000 of the 108,000 is left, so
    the third request is refused unsent; counting the unknown call as zero would send it."""
    from diski9.lucy import engine as eng

    monkeypatch.setattr(eng, "estimate_input_tokens", lambda *a: 50_000)
    steps = [("tool", 0, "missing"), ("tool", 100, None), ("text", 100, None)]
    res, prov, *_ = _turn(store, steps)
    assert res.detail == "turn_limit:estimated_input_call_3" and len(prov.seen) == 2
