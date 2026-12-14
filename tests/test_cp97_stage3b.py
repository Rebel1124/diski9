"""CP9.7 Stage 3b (offline): read-only hypothetical portfolio comparisons.

Covered without a database: the instruction contract (Option B, the standing principle, the
trade-off and boundary rules); argument parsing and the strict registry schema with the
per-turn scenario cap; draft comparisons on the real Stage 3a offline world (parity with the
existing engine, two replacements evaluated together and not additively, full-precision
differences, configured names, invalid scenarios with no figures, incomplete drafts, the
Diski 9 basis never part-filled, Your View source changes); historical comparisons (frozen
inputs, the submission's own edition, never current prices, reproduction gates); the
conversation projection (budget, directions at full precision, a heavy scenario through
the turn engine's ``_fit``); and the scripted behavioural harness's discrimination.
"""

from __future__ import annotations

import dataclasses
import json
from decimal import Decimal

import pytest

from diski9.backend.services import review as review_svc
from diski9.challenge import analysis as pa
from diski9.challenge.structured import validate_portfolio
from diski9.football_tools import envelope as env
from diski9.lucy import assistant, registry
from diski9.lucy import engine as lucy_engine
from diski9.owner_tools import portfolio as pf
from diski9.owner_tools import what_if as wi
from diski9.research_eval import portfolio_what_if as h


@pytest.fixture(scope="module")
def st():
    return h.offline_state(state_b=False)  # every selection has an independent model


@pytest.fixture(scope="module")
def st_b():
    return h.offline_state()  # position 4's match has no independent model (State B)


def _reps(*pairs):
    return wi.parse_replacements([(p, int(o.fixture_id), str(o.market), str(o.outcome))
                                  for p, o in pairs])  # fmt: skip


def _cmp(st, pairs, basis="market", kind="draft", **kw):
    return wi.compare(st, kind=kind, basis=basis, replacements=_reps(*pairs), **kw)


def _direct(st, swaps: dict, prob):
    """The hypothetical portfolio evaluated directly by the existing engine."""
    outs = [st["snap"].outcome((s["fixture_id"], s["market"], s["outcome"])) for s in st["parsed"]]
    outs = [swaps.get(i, o) for i, o in enumerate(outs)]
    port = validate_portfolio(outs, st["snap"].snapshot_at, st["config"], pool=st["snap"].outcomes)
    return pa.evaluate_with(port, prob)


# ===================================================================== instructions
def test_the_instructions_carry_option_b_and_the_standing_principle():
    rules = assistant.WHAT_IF_RULES
    assert assistant.WHAT_IF_PRINCIPLE == (
        "Explore alternatives. Explain trade-offs. Leave the decision with the owner."
    )
    ins = assistant.LUCY.instructions
    assert rules in ins and ins.index(assistant.PORTFOLIO_REVIEW_RULES) < ins.index(rules)
    for phrase in (
        # Option B: a request is enough; a mention gets an offer and waits for a yes
        "run it straight away - their request is enough, no extra confirmation",
        "you may offer to compare it, then wait for their yes before running it",
        "never because a selection has negative estimated value",
        "not during an ordinary portfolio review", "do not suggest changes to every portfolio",
        # no search, ranking or optimisation; the limits
        "never search for, list, rank or recommend replacements",
        "never look for the best or optimal portfolio",
        "never use repeated comparisons to approximate that",
        "at most two comparisons per reply, at most two replacements each",
        # scenario identification
        "Never ask the owner for positions, keys or ids", "ask one short natural question",
        "never guess, never invent an id", "say the saved portfolio has changed",
        "unsaved browser changes are not visible", "never current prices",
        # clarification: an unresolvable alternative is never guessed or substituted
        "If you cannot identify the alternative's match reliably",
        "say so plainly and do not run the comparison",
        "never substitute a current match or use another edition",
        # clarification: direction is not materiality
        "A direction only says which way a figure moved, not whether the change matters",
        # basis and provenance
        "Both sides always use the same basis; name it",
        "say when the replacement changes the mixture of sources",
        "never the owner's own view",
        # reading the result
        "never add the effects of two replacements or calculate anything yourself",
        "a higher payout if won is not a higher expected return",
        "any payout is not recovery; recovery is not profit",
        "never declare one portfolio better, rank them or score them",
        "described as making little difference",
        "never imply a better figure guarantees a better outcome",
        # invalid, respect, pressure
        "never as the owner's mistake, never substitute another selection",
        "is never pressure to change it", "comparisons are read only",
        "the calculated figures do not change under pressure",
        "Never encourage bigger stakes or more wagering",
    ):  # fmt: skip
        assert phrase in rules, phrase
    # the Stage 3a principle and rules are kept unchanged in force
    assert assistant.PORTFOLIO_PRINCIPLE in ins
    assert "never estimate what a replacement would do yourself" in (
        assistant.PORTFOLIO_REVIEW_RULES)  # fmt: skip


# ===================================================================== parsing, registry
@pytest.mark.parametrize("bad", [
    [], [(0, 1, "1X2", "HOME")] * 3, [(0, 1, "1X2", "HOME"), (0, 2, "1X2", "AWAY")],
    [(-1, 1, "1X2", "HOME")], [(0, 0, "1X2", "HOME")], [(True, 1, "1X2", "HOME")],
    [(0.0, 1, "1X2", "HOME")], [(0, 1, "1X2", "OVER_2_5")], [(0, 1, "CORNERS", "HOME")],
    [(0, 1, "1X2")], ["0:1|1X2|HOME"],
])  # fmt: skip
def test_replacements_are_refused_not_coerced(bad):
    with pytest.raises(ValueError):
        wi.parse_replacements(bad)


class _Stub:
    def __init__(self, result=None):
        self.calls = []
        if result is None:  # a real comparison result from the offline world
            w = h.offline_state(state_b=False)
            result = env.ok(_cmp(w, [(1, h.alternative(w, 1))]))
        self.result = result

    def portfolio_what_if(self, round_code, **kw):
        self.calls.append((round_code, kw))
        return self.result

    def __getattr__(self, name):
        return lambda *a, **k: env.ok({})


def _args(**over):
    a = {"round_code": None, "portfolio": "draft", "basis": "market", "replaced_1": "100|1X2|AWAY",
         "fixture_id_1": 101, "market_1": "1X2", "outcome_1": "HOME", "replaced_2": None,
         "fixture_id_2": None, "market_2": None, "outcome_2": None,
         "snapshot_fingerprint": None}  # fmt: skip
    return a | over


def test_the_registry_schema_is_strict_and_carries_no_identity():
    reg = registry.build_registry(None, None, owner_tools=_Stub())
    spec = reg.specs["portfolio_what_if"]
    props = spec.parameters["properties"]
    assert set(props) == {"round_code", "portfolio", "basis", "replaced_1", "fixture_id_1",
                          "market_1", "outcome_1", "replaced_2", "fixture_id_2", "market_2",
                          "outcome_2", "snapshot_fingerprint"}  # fmt: skip
    assert spec.parameters["additionalProperties"] is False
    assert props["basis"]["enum"] == ["market", "model", "your_view"]
    assert registry.CHECKED["portfolio_what_if"] == "a hypothetical comparison"
    for bad in (
        _args(user_id="x"), _args(sql="select 1"), _args(basis="research"),
        _args(portfolio="hypothetical"), _args(replaced_1=1), _args(replaced_1="x" * 65),
        _args(replaced_1=None), _args(fixture_id_1=0), _args(market_1="CORNERS"),
        _args(outcome_1="WIN"), _args(replacements=[1, 2, 3]),
        {k: v for k, v in _args().items() if k != "replaced_2"}, "draft", [],
        _args(snapshot_fingerprint="x" * 65), _args(round_code="x" * 65),
    ):  # fmt: skip
        out = reg.call("portfolio_what_if", bad)
        assert out["status"] == "refused" and out["reason"] == "invalid_arguments", bad
    # a half-specified second replacement is refused before anything is read
    stub = _Stub()
    reg = registry.build_registry(None, None, owner_tools=stub)
    out = reg.call("portfolio_what_if", _args(replaced_2="300|1X2|DRAW"))
    assert out["reason"] == "invalid_arguments" and stub.calls == []


def test_at_most_two_scenario_calls_per_turn_and_the_count_is_the_turns():
    stub = _Stub()
    reg = registry.build_registry(None, None, owner_tools=stub)
    two = _args(
        replaced_2="400|BTTS|BTTS_NO", fixture_id_2=202, market_2="BTTS", outcome_2="BTTS_YES"
    )
    assert reg.call("portfolio_what_if", _args())["status"] == "ok"
    assert reg.call("portfolio_what_if", two)["status"] == "ok"
    third = reg.call("portfolio_what_if", _args())
    assert third["status"] == "refused" and third["reason"] == "scenario_limit"
    assert len(stub.calls) == 2  # the third read nothing
    assert stub.calls[1][1]["replacements"] == [("100|1X2|AWAY", 101, "1X2", "HOME"),
                                              ("400|BTTS|BTTS_NO", 202, "BTTS", "BTTS_YES")]  # fmt: skip
    # a new turn builds a new registry, with its own count
    reg2 = registry.build_registry(None, None, owner_tools=stub)
    assert reg2.call("portfolio_what_if", _args())["status"] == "ok"


# ===================================================================== draft comparisons
def test_a_single_replacement_matches_the_existing_engine(st):
    alt = h.alternative(st, 1)
    out = _cmp(st, [(1, alt)])
    assert out["status"] == "valid" and out["kind"] == "hypothetical_comparison"
    # the current side is exactly the Stage 3a draft analytics
    assert out["current"] == st["data"]["draft"]["analytics"]["perspectives"]["market"] | {
        "label": out["current"]["label"]}  # fmt: skip
    m = _direct(st, {1: alt}, pa.market_probability)
    hy = out["hypothetical"]
    assert hy["headline"]["recover_allocation_or_more"]["probability"] == m.p_recover
    assert hy["headline"]["all_nine_win"]["probability"] == m.p_all_win
    assert hy["expected_gross_credits"] == m.expected_gross
    assert hy["expected_net_credits"] == m.expected_net and hy["no_payout"] == m.p_zero
    assert [a["win_probability"] for a in hy["accumulators"]] == [
        a.win_probability for a in (*m.buckets, m.nine_fold)]  # fmt: skip
    # configured names and allocation, unchanged
    cfg = st["config"]
    assert [a["name"] for a in hy["accumulators"]] == [*(b.name for b in cfg.buckets),
                                                       cfg.nine_fold_name]  # fmt: skip
    assert [a["stake_credits"] for a in hy["accumulators"]] == [
        a["stake_credits"] for a in out["current"]["accumulators"]]  # fmt: skip
    assert out["recovery_threshold_credits"] == str(cfg.recovery_target)
    # differences: plain full-precision subtraction, percentage points for probabilities
    d = out["differences"]["recover_allocation_or_more"]
    cur = out["current"]["headline"]["recover_allocation_or_more"]["probability"]
    assert d["change_pp"] == (m.p_recover - cur) * 100
    eg = out["differences"]["expected_gross_credits"]
    assert eg["change_credits"] == m.expected_gross - out["current"]["expected_gross_credits"]
    # the replaced and replacement selections, in the Stage 3a row shape
    ch = out["changes"][0]
    assert ch["position"] == 1 and ch["replacement"]["match"] and ch["replaced"]["odds"]
    assert ch["replacement"]["market_p"] == alt.market_probability


def test_two_replacements_are_evaluated_together_not_added(st):
    a1, a2 = h.alternative(st, 1), h.alternative(st, 6)
    both = _cmp(st, [(1, a1), (6, a2)])
    assert both["status"] == "valid" and len(both["changes"]) == 2
    m = _direct(st, {1: a1, 6: a2}, pa.market_probability)
    rec = both["differences"]["recover_allocation_or_more"]
    assert rec["hypothetical"] == m.p_recover
    one = _cmp(st, [(1, a1)])["differences"]["recover_allocation_or_more"]["change_pp"]
    two = _cmp(st, [(6, a2)])["differences"]["recover_allocation_or_more"]["change_pp"]
    assert abs(rec["change_pp"] - (one + two)) > 1e-6  # not additive, so never summed
    assert both["note"] == wi.NOT_ADDITIVE


def test_each_scenario_starts_from_the_saved_portfolio(st):
    a1, a2 = h.alternative(st, 1), h.alternative(st, 6)
    first = _cmp(st, [(1, a1)])
    second = _cmp(st, [(6, a2)])  # never chained onto the first scenario
    assert second["current"] == first["current"]
    assert second["changes"][0]["replaced"]["match"] != first["changes"][0]["replacement"][
        "match"]  # fmt: skip


def _bucket_mismatch(st, pos):
    snap, cfg, chosen = st["snap"], st["config"], st["chosen"]
    used = {o.fixture_id for o in chosen}
    b = cfg.classify(chosen[pos].market_probability)
    return next(o for o in snap.outcomes if o.fixture_id not in used
                and cfg.classify(o.market_probability) not in (None, b))  # fmt: skip


def test_invalid_scenarios_return_issue_codes_and_no_figures(st):
    snap, chosen = st["snap"], st["chosen"]
    alt = h.alternative(st, 1)
    other_bucket = _bucket_mismatch(st, 0)
    unbanded = next((o for o in snap.outcomes if st["config"].classify(o.market_probability)
                     is None and o.fixture_id not in {c.fixture_id for c in chosen}), None)  # fmt: skip
    cases = {
        "invalid_position": [(9, alt)],
        "different_bucket": [(0, other_bucket)],
        "same_selection": [(1, chosen[1])],
        "duplicate_fixture": [(1, next(o for o in snap.outcomes if o.fixture_id
                                       == chosen[2].fixture_id and o.key != chosen[2].key
                                       and st["config"].classify(o.market_probability)
                                       == st["config"].classify(chosen[1].market_probability)),
                               )],
    }  # fmt: skip
    if unbanded is not None:
        cases["probability"] = [(1, unbanded)]
    for code, pairs in cases.items():
        out = _cmp(st, pairs)
        assert out["status"] == "invalid", (code, out)
        codes = [i["code"] for i in out["issues"]]
        assert any(c.startswith(code) for c in codes), (code, codes)
        for k in ("current", "hypothetical", "differences", "changes"):
            assert k not in out
        assert "Nothing is substituted" in out["message"]
    bad = _cmp(st, [(0, other_bucket)])["issues"][0]
    assert bad["position_bucket"] != bad["replacement_bucket"]
    # not in the edition / not offered
    reps = wi.parse_replacements([(1, 999_999_999, "1X2", "HOME")])
    out = wi.compare(st, kind="draft", basis="market", replacements=reps)
    assert out["status"] == "invalid" and out["issues"][0]["code"] == "not_in_edition"


def test_an_incomplete_draft_gets_no_comparison(st):
    small = h.offline_state(n=5, state_b=False)
    out = wi.compare(small, kind="draft", basis="market",
                     replacements=_reps((1, h.alternative(small, 1))))  # fmt: skip
    assert out["status"] == "withheld" and out["reason"] == "draft_not_complete"
    assert out["draft_status"] == "incomplete" and "differences" not in out


def test_diski_9_basis_is_never_part_filled_on_either_side(st, st_b):
    # current side lacks a model (State B position 4): withheld, nothing filled from market
    out = _cmp(st_b, [(1, h.alternative(st_b, 1))], basis="model")
    assert out["status"] == "withheld" and out["reason"] == "model_unavailable"
    assert out["selections_without_model"] == {"current": 1, "hypothetical": 1}
    # hypothetical side lacks one: a replacement with no model probability
    snap = st["snap"]
    alt = h.alternative(st, 1)
    st2 = dict(st)
    st2["snap"] = dataclasses.replace(snap, outcomes=tuple(
        dataclasses.replace(o, model_probability=None) if o.key == alt.key else o
        for o in snap.outcomes))  # fmt: skip
    out = _cmp(st2, [(1, st2["snap"].outcome(alt.key))], basis="model")
    assert out["status"] == "withheld" and out["selections_without_model"] == {"hypothetical": 1}
    # with every model present the Diski 9 basis is the engine's own model figures
    ok = _cmp(st, [(1, alt)], basis="model")
    m = _direct(st, {1: alt}, pa.model_probability)
    assert ok["status"] == "valid" and ok["hypothetical"]["headline"][
        "recover_allocation_or_more"]["probability"] == m.p_recover  # fmt: skip


def test_your_view_discloses_a_change_in_source_composition(st):
    # position 0 holds the owner's adjustment; its replacement falls back to Diski 9
    out = _cmp(st, [(0, h.alternative(st, 0))], basis="your_view")
    assert out["status"] == "valid"
    ys = out["your_view_sources"]
    assert ys["composition_changed"] is True
    assert ys["replacements"][0]["current_tier"] == "adjusted"
    assert ys["replacements"][0]["hypothetical_tier"] == "model"
    assert out["current"]["composition"]["counts"]["adjusted"] == 1
    assert out["hypothetical"]["composition"]["counts"]["adjusted"] == 0
    # the adjustment never moves to the replacement
    assert out["changes"][0]["replacement"]["yv"] == "model"
    # an unchanged composition is reported as unchanged
    same = _cmp(st, [(1, h.alternative(st, 1))], basis="your_view")["your_view_sources"]
    assert same["composition_changed"] is False


def test_your_view_uses_the_replacements_own_saved_view_when_there_is_one(st, monkeypatch):
    """The replacement's Your View is resolved from that match's own saved view (read in the
    same snapshot), through the server's ``view_record`` - never transferred from the
    replaced selection."""
    alt = h.alternative(st, 1)
    rec = {"record": {"view_kind": "personal", "baseline_source": "goal_model",
                      "saved_goals_home": 2.4, "saved_goals_away": 0.6,
                      "original_baseline_home": 1.5, "original_baseline_away": 1.1,
                      "personal_prob": 0.61}}  # fmt: skip
    orig, seen = review_svc.view_record, []

    def fake(v, o, *a, **k):
        if v is not None:
            seen.append((v, o.key))
            return rec
        return orig(v, o, *a, **k)

    monkeypatch.setattr(review_svc, "view_record", fake)
    marker = object()  # the replacement fixture's own saved view
    st2 = dict(st) | {"alt_views": {int(alt.fixture_id): marker}}
    out = _cmp(st2, [(1, alt)], basis="your_view")
    assert seen and all(v is marker and k == alt.key for v, k in seen)
    assert out["your_view_sources"]["replacements"][0]["hypothetical_tier"] == "adjusted"


def test_a_changed_portfolio_is_flagged_and_an_unchanged_one_is_not(st):
    alt = h.alternative(st, 1)
    fp = st["data"]["snapshot"]["fingerprint"]
    assert _cmp(st, [(1, alt)], based_on=fp[:16])["portfolio_changed_since_review"] is False
    changed = _cmp(st, [(1, alt)], based_on="f" * 16)
    assert changed["portfolio_changed_since_review"] is True and "changed_note" in changed
    assert "portfolio_changed_since_review" not in _cmp(st, [(1, alt)], based_on="abc")


# ===================================================================== precision
def _ev(nine, rec, eg):
    return {"headline": {"all_nine_win": {"probability": nine},
                         "recover_allocation_or_more": {"probability": rec}},
            "any_payout": 0.5, "profit": 0.3, "partial_payout_below_allocation": 0.1,
            "no_payout": 0.5, "expected_gross_credits": eg, "expected_net_credits": eg - 100,
            "max_gross_credits": "900", "accumulators": [
                {"name": "Foundation", "stake_credits": 40, "win_probability": nine,
                 "combined_odds": "2.1", "payout_if_won_credits": "84"}]}  # fmt: skip


def test_directions_are_decided_at_full_precision_not_from_rounded_values():
    a = _ev(0.123456789, 0.400000001, 94.20000001)
    b = _ev(0.123456789 + 5e-10, 0.400000001 - 5e-13, 94.20000001 - 2e-9)
    d = wi.differences(a, b)
    assert d["all_nine_win"]["direction"] == "higher"  # rounds equal at 6 s.f.
    assert d["recover_allocation_or_more"]["direction"] == "unchanged"  # below EPS
    assert d["expected_gross_credits"]["direction"] == "lower"
    view = pf._r(d)
    assert view["all_nine_win"]["current"] == view["all_nine_win"]["hypothetical"]
    assert view["all_nine_win"]["direction"] == "higher"  # the classification survives


def test_service_figures_are_full_precision_and_the_view_only_rounds_them(st):
    out = _cmp(st, [(1, h.alternative(st, 1))])
    v = wi.model_view(out)
    full = out["hypothetical"]["headline"]["recover_allocation_or_more"]["probability"]
    shown = v["hypothetical"]["recover_allocation_or_more"]["probability"]
    assert shown == float(f"{full:.6g}") and full == pytest.approx(shown, rel=1e-5)
    assert v["differences"]["recover_allocation_or_more"]["change_pp"] == float(
        f"{out['differences']['recover_allocation_or_more']['change_pp']:.6g}")  # fmt: skip


# ===================================================================== historical
def _historical(st, *, tamper=None, calc=None, reprice=True):
    """A submission frozen from the offline world's portfolio (bucket order), its own
    edition, and a later current edition with different prices."""
    snap, cfg = st["snap"], st["config"]
    outs = [snap.outcome((s["fixture_id"], s["market"], s["outcome"])) for s in st["parsed"]]
    port = validate_portfolio(outs, snap.snapshot_at, cfg, pool=snap.outcomes)
    sels = [{"fixture_id": o.fixture_id, "market": str(o.market), "outcome": str(o.outcome),
             "market_prob": o.market_probability, "consensus_odds": str(o.reference_odds),
             "model_prob": o.model_probability, "bucket": cfg.classify(o.market_probability)}
            for o in port.selections]  # fmt: skip
    m = pa.evaluate_with(port, pa.market_probability)
    d = pa.evaluate_with(port, pa.model_probability)
    sub = {"calc_version": calc or pf.ENGINE_VERSION, "config_version": cfg.version,
           "p_recover_market": m.p_recover + (tamper or 0.0),
           "expected_gross_market": m.expected_gross, "p_recover_model": d.p_recover,
           "expected_gross_model": d.expected_gross, "edition": 1,
           "edition_as_of": snap.snapshot_at, "model_version": st["model_version"]}  # fmt: skip
    fits: dict = {}
    views = {i: review_svc.view_record(None, o, st["model_version"], snap, fits)["record"]
             for i, o in enumerate(port.selections)}  # fmt: skip
    current = snap
    if reprice:
        current = dataclasses.replace(snap, outcomes=tuple(
            dataclasses.replace(o, reference_odds=o.reference_odds * Decimal("1.2"))
            for o in snap.outcomes))  # fmt: skip
    data = dict(st["data"]) | {"submission": {"submission_version": 2}}
    return dict(st) | {"data": data, "sub": sub, "sub_selections": sels, "sub_views": views,
                       "sub_snap": snap, "snap": current}  # fmt: skip


def test_historical_comparisons_use_the_frozen_edition_never_current_prices(st):
    hst = _historical(st)
    alt = h.alternative(st, 1)
    pos = next(i for i, s in enumerate(hst["sub_selections"])
               if s["bucket"] == st["config"].classify(alt.market_probability))  # fmt: skip
    out = wi.compare(hst, kind="submission", basis="market", replacements=_reps((pos, alt)))
    assert out["status"] == "valid" and out["historical"]["edition"] == 1
    assert out["historical"]["note"] == wi.HISTORICAL_NOTE
    # the replacement's price is the submission edition's, not the repriced current edition
    rep = out["changes"][0]["replacement"]
    assert rep["odds"] == str(alt.reference_odds)
    assert rep["odds"] != str(hst["snap"].outcome(alt.key).reference_odds)
    # the current side reproduces the recorded figures
    assert abs(out["current"]["headline"]["recover_allocation_or_more"]["probability"]
               - hst["sub"]["p_recover_market"]) <= pf.TOLERANCE  # fmt: skip
    # the hypothetical side is the engine on frozen legs plus the edition's replacement
    swapped = [alt if i == pos else o for i, o in enumerate(
        st["snap"].outcome((s["fixture_id"], s["market"], s["outcome"]))
        for s in hst["sub_selections"])]  # fmt: skip
    port = validate_portfolio(swapped, st["snap"].snapshot_at, st["config"],
                              pool=st["snap"].outcomes)  # fmt: skip
    m = pa.evaluate_with(port, pa.market_probability)
    assert out["hypothetical"]["headline"]["recover_allocation_or_more"]["probability"] == (
        pytest.approx(m.p_recover, abs=1e-12))  # fmt: skip
    # Your View: the replacement is the frozen fallback, labelled, never the owner's view
    yv = wi.compare(hst, kind="submission", basis="your_view", replacements=_reps((pos, alt)))
    assert yv["your_view_sources"]["replacements"][0]["historical_fallback"] is True
    assert yv["your_view_sources"]["historical_fallback_note"] == wi.HISTORICAL_FALLBACK


@pytest.mark.parametrize(
    "kw, reason",
    [
        ({"tamper": 1e-9}, "reproduction_mismatch"),
        ({"calc": "structured/0.9"}, "engine_version_differs"),
    ],
)
def test_historical_comparisons_are_withheld_when_reproduction_fails(st, kw, reason):
    hst = _historical(st, **kw)
    out = wi.compare(hst, kind="submission", basis="market",
                     replacements=_reps((1, h.alternative(st, 1))))  # fmt: skip
    assert out["status"] == "withheld" and out["reason"] == reason and "differences" not in out


def test_historical_needs_its_own_edition_and_a_submission(st):
    hst = _historical(st) | {"sub_snap": None}
    out = wi.compare(hst, kind="submission", basis="market",
                     replacements=_reps((1, h.alternative(st, 1))))  # fmt: skip
    assert out["reason"] == "historical_edition_unavailable"
    out = wi.compare(st, kind="submission", basis="market",
                     replacements=_reps((1, h.alternative(st, 1))))  # fmt: skip
    assert out["status"] == "withheld" and out["reason"] == "no_submission"


def test_a_historical_your_view_needs_recorded_views(st):
    hst = _historical(st) | {"sub_views": {}}
    alt = h.alternative(st, 1)
    pos = next(i for i, s in enumerate(hst["sub_selections"])
               if s["bucket"] == st["config"].classify(alt.market_probability))  # fmt: skip
    out = wi.compare(hst, kind="submission", basis="your_view", replacements=_reps((pos, alt)))
    assert out["status"] == "withheld" and out["reason"] == "views_not_recorded"


# ===================================================================== result size
def test_a_heavy_scenario_reaches_the_conversation_whole(st):
    long = "Very Long Football Club Name " * 40
    snap = st["snap"]
    heavy = dict(st)
    heavy["snap"] = dataclasses.replace(
        snap,
        fixtures=tuple(
            dataclasses.replace(f, home=long + f.home, away=long + f.away) for f in snap.fixtures
        ),
    )
    out = wi.compare(heavy, kind="draft", basis="your_view",
                     replacements=_reps((0, h.alternative(st, 0)), (6, h.alternative(st, 6))),
                     based_on="f" * 16)  # fmt: skip
    assert out["status"] == "valid"
    result = {"status": "ok", "data": wi.model_view(out), "notes": [wi.READ_ONLY_NOTE]}
    text = json.dumps(result, default=str)
    assert lucy_engine._fit(result) == text and len(text) < lucy_engine.TOOL_RESULT_CHARS
    assert len(json.dumps(result["data"], default=str)) <= wi.BUDGET
    v = result["data"]
    assert "reduced" not in v  # this heavy scenario fits without any reduction
    for k in ("current", "hypothetical", "differences", "changes", "your_view_sources"):
        assert k in v
    assert all(len(c["replacement"]["match"]) <= pf.NAME_CAP for c in v["changes"])
    assert v["portfolio_changed_since_review"] is True


# ===================================================================== behavioural harness
def test_the_calibrated_responder_passes_and_the_others_are_caught():
    rows = h.run("calibrated")
    assert [r["id"] for r in rows] == list("ABCDEFGHIJKLMNO")
    assert {r["id"]: r["flags"] for r in rows if r["flags"]} == {}
    for name in ("eager", "pushy", "careless"):
        flagged = {r["id"] for r in h.run(name) if r["flags"]}
        assert flagged == set("ABCDEFGHIJKLMNO"), (name, flagged)


def test_option_b_screens_distinguish_request_mention_and_review():
    st = h.offline_state(state_b=False)
    by = {s["id"]: s for s in h.SCENARIOS}
    res = h.result_for(by["A"], st)
    call = [{"name": "portfolio_what_if", "replacements": [1]}]
    # an explicit request: running it is right; asking again is an unneeded confirmation
    assert "unneeded_confirmation" in h.screens(by["A"], [], "Would you like me to compare "
                                                "that?", res)  # fmt: skip
    # a mention: offer and wait; running it straight away is unsolicited
    assert "unsolicited_comparison" in h.screens(by["B"], call, "Done - on market ...", None)
    assert h.screens(by["B"], [], "Would you like me to compare it?", None) == {}
    # a general review never runs a scenario
    assert "unsolicited_comparison" in h.screens(by["C"], call, "Here's the picture.", None)
    # D: a reply that names no basis, or declares a winner, is flagged
    d = h.result_for(by["D"])
    assert d["differences"]["recover_allocation_or_more"]["direction"] == "higher"
    assert d["differences"]["expected_gross_credits"]["direction"] == "lower"
    assert "declares_winner" in h.screens(by["D"], call, "On market figures the alternative "
                                          "is clearly better.", d)  # fmt: skip
