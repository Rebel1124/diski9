"""CP9.7 Stage 4A: realistic token volume through the real turn reservation.

The scripted tests before Stage 4A reported a few hundred tokens per call, so they never
exercised the turn's reserved room with Lucy's real instructions (about 21,000
characters), the real tool schemas (twenty tools) and real portfolio tool results. Offline
measurement (readiness record §4.1) showed a snapshot, a hypothetical comparison and the
reply - an ordinary supported turn - stopping at ``turn_limit`` under the 24,000-token
input reservation. The owner approved 64,000 (output unchanged at 2,400).

These tests drive the real engine, the real Responses adapter, the real registry and the
real reservation and settlement code. The fake provider reports, for every call, input
tokens computed from the exact payload the adapter would send. Stage 4A tokenised the same
payloads with o200k (scratch measurement, not a test dependency): instructions about 5.0
characters per token, tool schemas 4.0, portfolio tool results 2.6-2.8, the other input
(context, conversation window, message, call records) 4.5. Two ratio sets:

* ``CALIBRATED`` - about 5% more tokens than that measurement (the expected case);
* ``STRESS`` - about 20% more, used to show where the reserved room runs out (by the
  measurement, the fullest supported turn reaches it at about 17% more).

The live model's tokeniser is not published, so neither set is a guarantee. No provider is
contacted; nothing here is a live measurement.
"""

from __future__ import annotations

import json
import math
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.football_tools import envelope as env
from diski9.lucy import engine as eng
from diski9.lucy.demo import demo_owner, demo_runtime
from diski9.lucy.model import OpenAIConversationModel
from diski9.lucy.service import LucyService
from diski9.lucy.sessions import HISTORY_CHARS, HISTORY_TURNS, Turn
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.owner_tools import what_if as wi
from diski9.research_eval import portfolio_what_if as h
from diski9.research_providers import pricing

from . import demo_store as D
from .research_fakes import FakeClient

CALIBRATED = {"instructions": 4.75, "tools": 3.8, "output": 2.5, "other": 4.25}
STRESS = {"instructions": 4.15, "tools": 3.35, "output": 2.2, "other": 3.75}
PER_CALL = {k: v // eng.MAX_MODEL_CALLS for k, v in eng.TURN_RESERVATION.items()}
# the CP9.7 reservation, where the guard-boundary tests below are demonstrated
CP97_RESERVATION = {"openai_input": 64_000, "openai_output": 2_400}
CP97_PER_CALL = CP97_RESERVATION["openai_input"] // eng.MAX_MODEL_CALLS


# ------------------------------------------------------------------ the world
@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp97_4a") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


@pytest.fixture(scope="module")
def world():
    return h.offline_state(state_b=False)


class _Tools:
    """The owner tools as the live worker wires them for these two calls (the accepted
    Stage 3a/3b outputs over the offline portfolio world); the rest answer empty."""

    def __init__(self, st):
        self.st = st

    def portfolio_snapshot(self, round_code):
        return env.ok(self.st["data"])

    def portfolio_what_if(self, round_code, **kw):
        from diski9.owner_tools.tools import _row_keys

        where = _row_keys(self.st, kw["portfolio_kind"])  # Stage 4D: key -> position
        reps = [(where[r[0]][0], *r[1:]) if isinstance(r[0], str) else r
                for r in kw["replacements"]]  # fmt: skip
        return env.ok(wi.compare(self.st, kind=kw["portfolio_kind"], basis=kw["basis"],
                                 replacements=wi.parse_replacements(reps),
                                 based_on=kw["based_on"]))  # fmt: skip

    def __getattr__(self, name):
        return lambda *a, **k: env.ok({})


def input_tokens(payload: dict, ratio=CALIBRATED) -> int:
    n = len(payload["instructions"]) / ratio["instructions"]
    n += len(json.dumps(payload["tools"])) / ratio["tools"]
    for item in payload["input"]:
        if item.get("type") == "function_call_output":
            n += len(item["output"]) / ratio["output"]
        else:
            n += len(json.dumps(item)) / ratio["other"]
    return math.ceil(n)


class Provider:
    """Answers each call from ``steps`` (lists of tool calls, or a final text) and reports
    usage from the payload it was sent."""

    def __init__(self, *steps, out_tool=120, out_text=450, ratio=CALIBRATED):
        self.steps, self.seen, self.ratio = list(steps), [], ratio
        self.out_tool, self.out_text = out_tool, out_text

    def __call__(self, payload):
        tokens = input_tokens(payload, self.ratio)
        self.seen.append({"input": tokens, "tools": len(payload["tools"])})
        step = self.steps.pop(0)
        usage = {"input_tokens": tokens, "input_tokens_details": {"cached_tokens": 0}}
        if isinstance(step, str):
            usage["output_tokens"] = self.out_text
            return {
                "status": "completed",
                "usage": usage,
                "output": [{"type": "message", "content": [{"type": "output_text", "text": step}]}],
            }
        usage["output_tokens"] = self.out_tool
        return {"status": "completed", "usage": usage, "output": [
            {"type": "function_call", "call_id": f"c{len(self.seen)}_{i}", "name": name,
             "arguments": json.dumps(args)} for i, (name, args) in enumerate(step)]}  # fmt: skip

    def client(self):
        return FakeClient(*([self] * (len(self.steps))))


def snapshot(part="overview"):
    return ("portfolio_snapshot", {"round_code": None, "part": part})


def what_if(st, pos):
    alt, cur = h.alternative(st, pos), st["chosen"][pos]
    key = f"{cur.fixture_id}|{cur.market}|{cur.outcome}"  # Stage 4D: identity, not position
    return ("portfolio_what_if", {
        "round_code": None, "portfolio": "draft", "basis": "market", "replaced_1": key,
        "fixture_id_1": int(alt.fixture_id), "market_1": str(alt.market),
        "outcome_1": str(alt.outcome), "replaced_2": None, "fixture_id_2": None,
        "market_2": None, "outcome_2": None, "snapshot_fingerprint": None})  # fmt: skip


def full_history(session):
    """A conversation window filled to its limits: twelve owner/Lucy turns, just inside
    ``HISTORY_CHARS`` - owner messages of 420 characters, Lucy replies of 1,560."""
    now = D.NOW
    owner_text = ("I watched their last two matches and the press looked slower than the "
                  "numbers suggest. ") * 5  # fmt: skip
    lucy_text = ("That is a fair reading of the matches you watched, and the ratings agree "
                 "on part of it: the pressing numbers dipped, though one of those games was "
                 "played with ten men for an hour, which matters for how much weight it "
                 "carries. ") * 8  # fmt: skip
    for _ in range(HISTORY_TURNS // 2):
        session.thread().add(Turn("owner", owner_text[:420], now))
        session.thread().add(Turn("lucy", lucy_text[:1560], now))
    window = session.thread().history()
    assert len(window) == HISTORY_TURNS
    assert HISTORY_CHARS - 500 < sum(len(t.text) for t in window) <= HISTORY_CHARS
    return window


def turn(store, st, provider, *, history=False, question="How does my portfolio look?"):
    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    svc = LucyService(store=store, runtime=rt, model=OpenAIConversationModel(provider.client()),
                      principal=lambda: demo_owner(D.NOW))  # fmt: skip
    _, owner = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    if history:
        full_history(s)
    # every tool the live registry offers (twenty), so the schemas sent are the real ones
    res = eng.run_turn(
        rt,
        owner,
        s,
        question,
        model=svc.model,
        store=store,
        research=lambda fid: None,
        owner_tools=_Tools(st),
        drafts=lambda *a: {},
        scenarios=lambda *a: {},
        fact_check=lambda a: {},
        your_view=lambda *a: {},
        market=lambda fid: {},
    )  # fmt: skip (CP9.7: the market source, as live)
    rows = [r for r in repo.ledger if r["operation"] == "lookup"]
    return res, rows


def _check_settlement(res, rows):
    """Reserved the turn's amount before dispatch (US$0.30 since CP9.8 Stage B; US$0.19 in
    CP9.7); charged on reported usage x 1.25, never the reservation; exactly one
    reservation and one settlement."""
    (reserved,) = [r for r in rows if r["units"]["kind"] == "reservation"]
    (settled,) = [r for r in rows if r["units"]["kind"] == "settlement"]
    want = pricing.reservation_amounts(eng.TURN_RESERVATION)[1]
    assert reserved["units"]["reserved_usd"] == str(want)
    expect = (pricing.estimate(res.usage) * pricing.SAFETY_FACTOR).quantize(Decimal("0.000001"))
    assert Decimal(str(settled["cap_relevant_usd"])) == expect
    assert expect < want
    assert settled["units"]["exceeded_reservation"] is False
    return expect


# ------------------------------------------------------------------ the reservation
def test_the_corrected_reservation_and_its_unchanged_limits():
    # CP9.8 Stage B (owner decision P9-CP98-B3-CAPACITY): input 64,000 -> 108,000
    assert eng.TURN_RESERVATION == {"openai_input": 108_000, "openai_output": 2_400}
    assert (eng.MAX_MODEL_CALLS, eng.MAX_TOOL_CALLS) == (4, 6)
    assert pricing.reservation_amounts(eng.TURN_RESERVATION) == (
        Decimal("0.240000"),
        Decimal("0.300000"),
    )  # 108k x $2/M + 2.4k x $10/M, x 1.25
    assert Decimal("1.25") == pricing.SAFETY_FACTOR
    assert PER_CALL == {"openai_input": 27_000, "openai_output": 600}
    assert pricing.reservation_amounts(CP97_RESERVATION)[1] == Decimal("0.190000")


# ------------------------------------------------------------------ supported turns
def test_snapshot_then_what_if_then_reply_completes_and_failed_at_24k(store, world, monkeypatch):
    p = Provider([snapshot()], [what_if(world, 1)], "Here is the comparison.")
    res, rows = turn(store, world, p, question="What if I swapped my second pick?")
    assert res.status == "completed", (res.reason, res.detail)
    # 21 tools: Stage 4D adds the read-only selection_value
    assert res.model_calls == 3 and p.seen[0]["tools"] == 22  # K4: + earlier_discussion
    # the three calls together (CP9.8 K3: Personality v1.0 restored in full adds about 2,000
    # tokens of instructions to every call)
    assert 30_000 < res.usage["openai_input"] < 48_000
    _check_settlement(res, rows)
    # the defect, reproduced: the same turn under the old 24,000 reservation
    monkeypatch.setattr(eng, "TURN_RESERVATION", {"openai_input": 24_000, "openai_output": 2_400})
    old = Provider([snapshot()], [what_if(world, 1)], "Here is the comparison.")
    res_old, _ = turn(store, world, old, question="What if I swapped my second pick?")
    assert res_old.reason == "turn_limit"
    # CP9.8 K4: the conservatively sized second request no longer fits what is left, so it
    # is refused before it is sent (previously the third call, after spending more)
    assert res_old.detail == "turn_limit:estimated_input_call_2"


def test_overview_then_detail_then_reply_completes(store, world):
    p = Provider([snapshot()], [snapshot("draft_detail")], "Pick by pick, then.")
    res, rows = turn(store, world, p, question="Walk me through each pick.")
    assert res.status == "completed", (res.reason, res.detail)
    assert res.model_calls == 3
    _check_settlement(res, rows)


def test_two_comparisons_in_one_turn_use_the_maximum_model_calls(store, world):
    p = Provider([snapshot()], [what_if(world, 1)], [what_if(world, 2)], "Both compared.")
    res, rows = turn(store, world, p, question="Compare swapping my second, then my third.")
    assert res.status == "completed", (res.reason, res.detail)
    assert res.model_calls == eng.MAX_MODEL_CALLS == 4
    assert res.checked.count("a hypothetical comparison") == 1
    _check_settlement(res, rows)


def test_a_full_history_window_with_the_maximum_call_sequence_still_fits(store, world):
    """The most demanding ordinary supported turn: the conversation window at its limits
    (twelve turns, ~12,000 characters), a snapshot, two comparisons and the reply. The
    room left before the fourth call is recorded so a later growth is noticed."""
    p = Provider([snapshot()], [what_if(world, 1)], [what_if(world, 2)], "Both compared.")
    res, rows = turn(store, world, p, history=True,
                     question="With all that in mind, compare both swaps.")  # fmt: skip
    assert res.status == "completed", (res.reason, res.detail)
    assert res.model_calls == 4
    before_fourth = sum(x["input"] for x in p.seen[:3])
    room = eng.TURN_RESERVATION["openai_input"] - PER_CALL["openai_input"] - before_fourth
    assert room > 4_000, room  # margin before the fourth call (o200k: about 6,900)
    assert res.usage["openai_input"] <= eng.TURN_RESERVATION["openai_input"]
    _check_settlement(res, rows)


def test_genuinely_insufficient_room_still_refuses_before_sending_and_charges_usage(
        store, world, monkeypatch):  # fmt: skip
    """The guard is unchanged: with the window at its limits and the per-turn maximum of
    six tool results already read, the reserved room cannot cover a fourth call, so it is
    never sent; the three calls made are charged on their reported usage (x 1.25), not the
    reservation, and the owner is told. Demonstrated at the CP9.7 reservation, where this
    turn reaches the boundary (CP9.8: the same guard at 108,000 is tested in
    ``test_cp98b_capacity``)."""
    monkeypatch.setattr(eng, "TURN_RESERVATION", CP97_RESERVATION)
    p = Provider([snapshot(), snapshot("draft_detail")],
                 [what_if(world, 1), what_if(world, 2)],
                 [snapshot(), snapshot("draft_detail")], "never sent")  # fmt: skip
    # CP9.8 WP-D verification: observe (never change) the engine's own pre-dispatch size
    # estimate of each call, keyed by the number of calls already sent
    estimates: dict = {}
    real_estimate = eng.estimate_input_tokens

    def spy(*a, **k):
        v = real_estimate(*a, **k)
        estimates[len(p.seen)] = v  # the last estimate taken before that call
        return v

    monkeypatch.setattr(eng, "estimate_input_tokens", spy)
    res, rows = turn(store, world, p, history=True, question="Tell me everything.")
    assert res.status == "failed" and res.reason == "turn_limit"
    # The invariant, checked directly; the call number follows from the inputs (WP-D's
    # extra instruction tokens may move it, the arithmetic may not change):
    reserve = CP97_RESERVATION["openai_input"]
    sent = len(p.seen)
    assert res.model_calls == sent and sent < 4  # no call beyond the refused one left
    for i in range(sent):  # every dispatched call fitted what was left of the reservation
        used = sum(x["input"] for x in p.seen[:i])
        assert used + CP97_PER_CALL <= reserve, i
        assert estimates[i] <= reserve - used, i
    used = sum(x["input"] for x in p.seen)  # the first call that would not fit...
    if used + CP97_PER_CALL > reserve:
        expected = f"turn_limit:reserved_room_call_{sent + 1}"
    else:
        assert estimates[sent] > reserve - used  # ...is refused on its own estimate
        expected = f"turn_limit:estimated_input_call_{sent + 1}"
    assert res.detail == expected  # ...before it was sent (derived, not assumed)
    assert "never sent" in [x for x in p.steps if isinstance(x, str)]
    charged = _check_settlement(res, rows)  # calls made are charged on reported usage
    assert charged > Decimal("0.05")  # usage was real; it is not waived
    assert res.message.endswith(eng.CHARGED_NOTE)  # and the owner is told


def test_at_stress_ratios_the_same_demanding_turn_reaches_the_boundary_cleanly(
        store, world, monkeypatch):  # fmt: skip
    """Not a guarantee: if the live tokeniser counted ~20% more than o200k, the fullest
    window with two comparisons would reach the reserved room before the fourth call. It
    stops before sending, charges the three calls on usage and tells the owner - the
    accepted behaviour, recorded as a remaining limitation (readiness record §4.1). At the
    CP9.7 reservation; at 108,000 the same turn completes (``test_cp98b_capacity``)."""
    monkeypatch.setattr(eng, "TURN_RESERVATION", CP97_RESERVATION)
    p = Provider([snapshot()], [what_if(world, 1)], [what_if(world, 2)], "never sent",
                 ratio=STRESS)  # fmt: skip
    res, rows = turn(store, world, p, history=True,
                     question="With all that in mind, compare both swaps.")  # fmt: skip
    assert res.status == "failed" and res.detail == "turn_limit:reserved_room_call_4"
    assert len(p.seen) == 3
    _check_settlement(res, rows)
    assert res.message.endswith(eng.CHARGED_NOTE)
