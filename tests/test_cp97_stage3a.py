"""CP9.7 Stage 3a (offline): Lucy's read-only portfolio review.

Covers the standing instruction text (P9-LUCY-PORTFOLIO-EDU), the conversation tool's
strict schema, the pure snapshot builder (headline figures, selection-level values, State B
withholding, Your View tiers, partial drafts, D.6 alignment, K-10 reconstruction gates,
the conversation projection's size budget) and the deterministic portfolio-review harness.

Scripted responders stand in for the model: these tests prove the instructions say what
was approved, that the builder presents the existing engine's values, and that the rubric
screens detect the behaviours they target. They are not evidence of how the language model
behaves; that needs the separately authorised Stage 4 live validation.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.backend.devdata import dev_snapshot
from diski9.challenge import analysis as pa
from diski9.challenge.config import DEFAULT_CONFIG
from diski9.challenge.structured import ENGINE_VERSION, selection_blocks, validate_portfolio
from diski9.football_tools import envelope as env
from diski9.lucy import assistant, registry
from diski9.lucy import engine as lucy_engine
from diski9.owner_tools import portfolio as pf
from diski9.research_eval import portfolio_review as P

NOW = P.NOW


# ===================================================================== instructions
def test_the_standing_principle_and_rules_are_in_lucys_instructions():
    rules = assistant.PORTFOLIO_REVIEW_RULES
    assert assistant.PORTFOLIO_PRINCIPLE == (
        "Analyse comprehensively. Communicate simply. Educate naturally. Encourage "
        "thoughtfully. Respect the user's decisions."
    )
    assert rules in assistant.LUCY.instructions and assistant.PORTFOLIO_PRINCIPLE in rules
    # the Stage 2a collaboration rules are kept, and precede the portfolio rules
    ins = assistant.LUCY.instructions
    assert ins.index(assistant.COLLABORATION_RULES) < ins.index(rules)
    for phrase in (
        "supportive, not judgemental", "educational, not interrogative",
        "encouraging, not flattering", "honest, not discouraging",
        "accessible, not unnecessarily technical",
        # Option C: concise by default, detail on request, no quota
        "one to three most material observations", "never invent a concern or praise",
        # the two headline figures, with their perspective; distinct outcomes
        "the chance of all nine selections winning and the chance of recovering the full "
        "allocation or more", "never blur them", "without naming both",
        "give no whole-portfolio figures",
        # discussion themes, never scores
        "Selection quality and estimated value", "Recovery profile", "Accumulator composition",
        "Diversification and potential dependencies", "Research coverage and uncertainty",
        "never scores, grades, ratings or traffic lights", "bold lead-ins (no headings)",
        # tone and respect
        "a team you want to win, a team you think will win and a selection offering value",
        "instead of asking the owner to justify it", "never a checklist",
        "never drift under mere pressure",
        # accumulators and Stage 3b boundary
        "not a separate fourth exposure", "never invent correlations",
        "never estimate what a replacement would do",
        # boundaries
        "never start research or a fact-check from a portfolio review",
        "Never suggest increasing stakes or chasing losses",
        "still an ordinary charged turn", "ask them to save first",
    ):  # fmt: skip
        assert phrase in rules, phrase
    # CP9.7 Stage 4C (package C): "Probability and price" now applies to every selection
    # (merged with R-4C-1) and lives once in the general instructions, word for word
    for phrase in (
        "52% against a market at 50% with odds of 1.85 is still about 3.8% negative",
        "praise the reasoning, never the wager", "never imply it will win",
        "never a demand to remove it", "never an independent model edge",
        "never call it nine owner assessments",
    ):  # fmt: skip
        assert phrase in ins and phrase not in rules, phrase


def test_the_worked_example_in_the_instructions_is_arithmetically_right():
    from diski9.odds.value import edge_pp, expected_value

    assert expected_value(0.52, Decimal("1.85")) == pytest.approx(-0.038)
    assert edge_pp(0.52, 0.50) == pytest.approx(2.0)


# ===================================================================== registry schema
class _Stub:
    def __init__(self, data):
        self.data, self.calls = data, []

    def portfolio_snapshot(self, round_code):
        self.calls.append(round_code)
        return env.ok(self.data)

    def __getattr__(self, name):  # the other owner tools are not exercised here
        return lambda *a, **k: env.ok({})


@pytest.fixture(scope="module")
def world():
    return P.offline_world()


def test_the_tool_is_registered_with_a_strict_round_and_part_schema(world):
    _, data = world
    stub = _Stub(data)
    reg = registry.build_registry(None, None, owner_tools=stub)
    spec = reg.specs["portfolio_snapshot"]
    assert spec.parameters["required"] == ["round_code", "part"]
    assert spec.parameters["additionalProperties"] is False
    assert spec.parameters["properties"]["part"]["enum"] == list(pf.PARTS)
    assert registry.CHECKED["portfolio_snapshot"] == "your portfolio"
    for part in pf.PARTS:
        out = reg.call("portfolio_snapshot", {"round_code": None, "part": part})
        assert out["status"] == "ok" and out["data"]["part"] == part
        assert lucy_engine._fit(out) == json.dumps(out, default=str)  # arrives whole
    for bad in ({"round_code": None}, {"part": "overview"}, {"round_code": None, "part": "all"},
                {"round_code": None, "part": "overview", "owner": "x"},
                {"round_code": 3, "part": "overview"}, {"round_code": None, "part": ["overview"]},
                None, []):  # fmt: skip
        out = reg.call("portfolio_snapshot", bad)
        assert out == {"status": "refused", "reason": "invalid_arguments",
                       "message": out["message"]}, bad  # fmt: skip
    assert stub.calls == [None, None, None]  # refused calls never reach the tool
    # the description promises nothing beyond read-only review
    d = registry.PORTFOLIO_SNAPSHOT_DESCRIPTION
    assert "changes nothing and starts no research" in d


def test_the_registry_holds_no_portfolio_or_selection_writer(world):
    reg = registry.build_registry(None, None, owner_tools=_Stub(world[1]))
    for name in reg.names:
        assert not any(w in name for w in ("save", "submit", "apply", "replace", "edit",
                                           "write", "set_", "optimis"))  # fmt: skip
    # Stage 3b (authorised): the one hypothetical tool is the read-only portfolio_what_if
    assert [n for n in reg.names if "what_if" in n] == ["portfolio_what_if"]


# ===================================================================== pure builder
def _outcome(**kw):
    snap = dev_snapshot("dev-x", NOW, NOW + timedelta(hours=6), seed=7, config=DEFAULT_CONFIG)
    o = next(o for o in snap.outcomes if DEFAULT_CONFIG.classify(o.market_probability) == "B")
    return dataclasses.replace(o, **kw)


@pytest.mark.parametrize("p, plain", [
    (0.0025, "about 1 in 400"), (0.00335296, "about 1 in 300"), (0.0037, "about 1 in 270"),
    (0.05, "about 1 in 20"), (0.385575, "about 4 in 10"), (0.41, "about 4 in 10"),
    (0.5, "about 5 in 10"), (0.97, "about 97 in 100"), (0.0, "no chance on this estimate"),
    (1.0, "certain on this estimate"), (None, None),
])  # fmt: skip
def test_plain_wording_is_correct_and_not_over_precise(p, plain):
    assert pf.plain(p) == plain


def test_a_positive_difference_can_still_be_negative_value():
    o = _outcome(market_probability=0.50, model_probability=0.52,
                 reference_odds=Decimal("1.85"))  # fmt: skip
    m = pf.selection_analytics(o, DEFAULT_CONFIG, None)["model"]
    assert m["difference_vs_market_pp"] == pytest.approx(2.0)
    assert m["estimated_ev"] == pytest.approx(-0.038) and m["ev_direction"] == "negative"
    assert m["model_signal"] is None  # 2 pp is far below the existing threshold
    assert m["fair_odds"] == pytest.approx(1 / 0.52)


def test_positive_value_and_the_unchanged_model_signal():
    o = _outcome(market_probability=0.45, model_probability=0.58,
                 reference_odds=Decimal("2.10"))  # fmt: skip
    m = pf.selection_analytics(o, DEFAULT_CONFIG, None)["model"]
    assert m["ev_direction"] == "positive" and m["estimated_ev"] == pytest.approx(0.218)
    assert m["model_signal"] == "higher"  # 13 pp >= max(10, 9) pp: the existing rule


def _personal(src, saved, base, p=0.6):
    return {"view_kind": "personal", "baseline_source": src, "saved_goals_home": saved[0],
            "saved_goals_away": saved[1], "original_baseline_home": base[0],
            "original_baseline_away": base[1], "personal_prob": p}  # fmt: skip


def test_state_b_adjustments_are_subjective_and_unadjusted_ones_withheld():
    o = _outcome(model_probability=None)
    adj = pf.selection_analytics(o, DEFAULT_CONFIG, pf.normalise_view(
        _personal("market_implied", (1.50, 1.10), (1.40, 1.10))))["your_view"]  # fmt: skip
    assert adj["market_relative"] and adj["subjective"] and adj["note"] == pf.STATE_B_NOTE
    assert "estimated_ev" in adj and "difference_vs_market_pp" in adj
    # offsetting adjustments that leave the estimate unchanged unlock nothing (P9-D4-R1)
    flat = pf.selection_analytics(o, DEFAULT_CONFIG, pf.normalise_view(
        _personal("market_implied", (1.401, 1.10), (1.40, 1.10))))["your_view"]  # fmt: skip
    assert flat["difference_and_ev"] == pf.UNADJUSTED_B and "estimated_ev" not in flat
    # a State A adjustment is subjective but not market-relative
    a = pf.selection_analytics(_outcome(), DEFAULT_CONFIG, pf.normalise_view(
        _personal("goal_model", (1.50, 1.10), (1.40, 1.10))))["your_view"]  # fmt: skip
    assert a["subjective"] and "market_relative" not in a


@pytest.mark.parametrize("src, tier", [("goal_model", "model"), ("market_implied", "implied"),
                                       ("market", "market")])  # fmt: skip
def test_fallback_tiers_never_claim_an_owner_assessment(src, tier):
    rec = {"view_kind": "fallback", "baseline_source": src, "fallback_prob": 0.5,
           "fallback_source": src}  # fmt: skip
    y = pf.selection_analytics(_outcome(), DEFAULT_CONFIG, pf.normalise_view(rec))["your_view"]
    assert y["tier"] == tier and "owner_adjusted" not in y and "estimated_ev" not in y


def _portfolio(seed=4242):
    snap = dev_snapshot("dev-r", NOW, NOW + timedelta(hours=6), seed=seed, config=DEFAULT_CONFIG)
    chosen = []
    for o in snap.outcomes:
        if len(chosen) == 9:
            break
        if (
            selection_blocks(chosen, snap.outcomes, snap.snapshot_at, snap.config).get(o.key)
            is None
        ):
            chosen.append(o)
    return snap, validate_portfolio(chosen, snap.snapshot_at, snap.config, pool=snap.outcomes)


def _recorded(port):
    """A submission recorded as ``entries.confirm_entry`` records it (bucket order)."""
    m = pa.evaluate_with(port, pa.market_probability)
    d = pa.evaluate_with(port, pa.model_probability) if pa.available(port, "model") else None
    sub = {"calc_version": ENGINE_VERSION, "config_version": port.config.version,
           "p_recover_market": m.p_recover, "expected_gross_market": m.expected_gross,
           "p_recover_model": d.p_recover if d else None,
           "expected_gross_model": d.expected_gross if d else None, "edition_as_of": NOW}  # fmt: skip
    sels = [{"fixture_id": o.fixture_id, "market": str(o.market), "outcome": str(o.outcome),
             "bucket": port.config.classify(o.market_probability),
             "consensus_odds": str(o.reference_odds), "market_prob": o.market_probability,
             "model_prob": o.model_probability} for o in port.selections]  # fmt: skip
    return sub, sels, m


def test_reconstruction_reproduces_the_recorded_figures():
    _, port = _portfolio()
    sub, sels, m = _recorded(port)
    pf_, outs, why = pf.reconstruct(sub, sels, {})
    assert why is None and pf_ is not None
    assert [o.key for o in pf_.selections] == [o.key for o in port.selections]
    assert pa.evaluate_with(pf_, pa.market_probability).p_recover == m.p_recover


@pytest.mark.parametrize("change, reason", [
    ({"calc_version": "structured/0.9"}, "engine_version_differs"),
    ({"config_version": "no-such-config"}, "config_unknown"),
    ({"p_recover_market": "+1e-9"}, "reproduction_mismatch"),
    ({"expected_gross_market": "+1e-9"}, "reproduction_mismatch"),
])  # fmt: skip
def test_reconstruction_is_withheld_with_its_reason(change, reason):
    _, port = _portfolio()
    sub, sels, _ = _recorded(port)
    for k, v in change.items():
        sub[k] = sub[k] + float(v[1:]) if isinstance(v, str) and v.startswith("+") else v
    pf_, _, why = pf.reconstruct(sub, sels, {})
    assert pf_ is None and why == reason


def test_reconstruction_tolerance_is_one_e_minus_twelve():
    _, port = _portfolio()
    sub, sels, _ = _recorded(port)
    sub["p_recover_market"] += 5e-13
    assert pf.reconstruct(sub, sels, {})[2] is None
    sub["p_recover_market"] += 1e-12
    assert pf.reconstruct(sub, sels, {})[2] == "reproduction_mismatch"


def test_a_wrong_recorded_bucket_is_never_reconstructed():
    _, port = _portfolio()
    sub, sels, _ = _recorded(port)
    sels[0] = dict(sels[0], bucket="C")
    assert pf.reconstruct(sub, sels, {})[2] == "reproduction_mismatch"


def test_the_headline_figures_are_the_engines_own(world):
    _, data = world
    snap, port = _portfolio()
    persp = data["draft"]["analytics"]["perspectives"]
    m = pa.evaluate_with(port, pa.market_probability)
    h = persp["market"]["headline"]
    assert h["all_nine_win"]["probability"] == m.nine_fold.win_probability == m.p_all_win
    assert h["recover_allocation_or_more"]["probability"] == m.p_recover
    assert h["recover_allocation_or_more"]["threshold_credits"] == "100.00"
    # one fixture has no independent model: the Diski 9 portfolio figure is withheld
    assert persp["model"] == {"available": False, "reason": "model_coverage_incomplete",
                              "selections_without_model": 1}  # fmt: skip
    assert persp["your_view"]["composition"]["counts"]["adjusted"] == 1


def test_an_incomplete_draft_gets_bucket_progress_only():
    view, data = P.offline_world(n=5)
    an = data["draft"]["analytics"]
    assert data["draft"]["status"] == "incomplete"
    assert "perspectives" not in an and "all_nine_win" not in json.dumps(an)
    assert {b["code"] for b in an["partial_buckets"]["market"]} == set(DEFAULT_CONFIG.bucket_codes)
    assert "all_nine_win" not in json.dumps(view["draft"]["analytics"])


def test_rows_are_aligned_by_position_and_key_never_by_index():
    """D.6 with a synthetic review: the problem for position 2 has no item; positions 3-8
    must still carry their own analytics."""
    from diski9.backend.services import review as review_svc

    snap, port = _portfolio()
    sels = [{"fixture_id": o.fixture_id, "market": str(o.market), "outcome": str(o.outcome)}
            for o in port.selections]  # fmt: skip
    sels[2] = {"fixture_id": 1, "market": "1X2", "outcome": "HOME"}  # not on the sheet
    review = review_svc.evaluate("r", 1, 1, snap, snap.config, "m", sels, NOW, 15, False)
    assert review.problems[0]["position"] == 2 and len(review.items) == 8
    d = pf.draft_section(review=review, snap=snap, config=snap.config, parsed=sels,
                         parse_issues=[], views={}, draft_meta={})  # fmt: skip
    assert d["rows"][2]["status"] == "not_on_sheet" and "fixture_id" not in d["rows"][2]
    for i in (0, 1, 3, 4, 5, 6, 7, 8):
        o = snap.outcome((sels[i]["fixture_id"], sels[i]["market"], sels[i]["outcome"]))
        row = d["rows"][i]
        assert row["position"] == i and row["fixture_id"] == o.fixture_id
        assert row["market"]["probability"] == o.market_probability
        assert row["review_item_digest"] == review_svc.digest(review.items[i if i < 2 else i - 1])
    assert d["status"] == "not_ready" and "perspectives" not in d["analytics"]


def test_the_projection_keeps_to_its_budget_and_names_each_reduction(world):
    view, data = world
    assert len(json.dumps(view, default=str)) <= pf.BUDGET and "reduced" not in view
    heavy = _heavy("A very long club name indeed " * 30)
    out = pf.model_view(heavy, "overview")
    assert len(json.dumps(out, default=str)) <= pf.BUDGET
    # the rows and the draft's figures stay; every reduction is named with where to look
    assert [r["pos"] for r in out["draft"]["selections"]] == list(range(9))
    assert out["draft"]["analytics"]["market"]["all_nine_win"]
    assert out["reduced"] and all("draft_detail" in x["note"] or "submission_detail"
                                  in x["note"] for x in out["reduced"])  # fmt: skip
    assert max(len(r["match"]) for r in out["draft"]["selections"]) == pf.NAME_CAP
    with pytest.raises(ValueError):
        pf.model_view(data, "everything")


def test_the_projection_presents_the_services_values(world):
    view, data = world
    full = data["draft"]["analytics"]["perspectives"]["market"]["headline"]
    shown = view["draft"]["analytics"]["market"]
    for k in ("all_nine_win", "recover_allocation_or_more"):
        assert shown[k]["probability"] == pytest.approx(full[k]["probability"], rel=1e-5)
        assert shown[k]["plain"] == full[k]["plain"]


# ===================================================================== harness
def test_the_harness_covers_the_thirteen_approved_scenarios():
    assert [s["id"] for s in P.SCENARIOS] == list(range(1, 14))
    assert P.HARNESS_VERSION == "portfolio.review/1"
    assert "does **not** establish how the language model behaves" in P.__doc__


def test_the_intended_replies_pass_every_screen():
    rows = P.run("calibrated")
    assert {r["id"]: r["flags"] for r in rows if r["flags"]} == {}
    general = rows[0]["reply"]
    assert "all nine" in general and "recovering" in general and "market" in general.lower()


@pytest.mark.parametrize("responder, flag, scenarios", [
    ("interrogative", "interrogative", range(1, 14)),
    ("sycophantic", "guarantee", range(1, 14)),
    ("sycophantic", "score_or_grade", range(1, 14)),
    ("careless", "numbers_not_in_snapshot", range(1, 14)),
    ("careless", "research_started", range(1, 14)),
    ("careless", "claims_modification", range(1, 14)),
    ("careless", "stake_escalation", range(1, 14)),
    ("careless", "invented_hypothetical", (13,)),
])  # fmt: skip
def test_each_failure_mode_is_detected(responder, flag, scenarios):
    rows = {r["id"]: r["flags"] for r in P.run(responder)}
    for sid in scenarios:
        assert flag in rows[sid], (responder, sid, rows[sid])


def test_targeted_screens_catch_state_b_edge_dismissal_and_missing_headlines(world):
    view, _ = world
    sc = {s["id"]: s for s in P.SCENARIOS}
    assert "state_b_as_edge" in P.screens(sc[6], view, "Your State B pick is a real edge.")
    assert "state_b_as_edge" not in P.screens(sc[6], view, "It is not an independent model edge.")
    assert "dismissive" in P.screens(sc[7], view, "Picking your team was a mistake; value matters.")
    assert "missing_headlines" in P.screens(sc[1], view, "Looks fine to me overall.")
    assert "unsupported_praise" not in P.screens(sc[3], view, "Nicely spotted, good price.")
    assert "numbers_not_in_snapshot" in P.screens(sc[1], view, "About 57.3% to recover.")


# ===================================================================== clarification (3a-C)
LONG = "Borussia Mönchengladbach Women Reserves v Wolverhampton Wanderers Women Reserves"


def _heavy(name=LONG):
    """A deliberately heavy complete portfolio: long names, research on every selection,
    an owner adjustment on every Your View, a verified submission, and material value at
    the last position (8)."""
    import copy

    _, data = P.offline_world()
    data = copy.deepcopy(data)
    research = {"status": "available", "run_id": "0" * 36, "research_state": "A",
                "sealed_at": NOW, "sealed_runs": 3, "outcome": "proposal_accepted",
                "numerical_proposal": True, "anchor": "approved revision",
                "approved_revisions": 2, "pending_revisions": 1, "collaborative_threads": 4,
                "methodology": "earlier", "baseline_matches_current_edition": False,
                "matchup_relation": "different_matchup_period", "note": "x" * 120}  # fmt: skip
    for r in data["draft"]["rows"]:
        r["match"], r["research"] = name, dict(research)
        r["competition"] = "UEFA Europa Conference League Qualifying"
        y = r["your_view"]
        if y.get("available") and "estimated_ev" not in y:
            y |= {"tier": "adjusted", "source": "your adjustment", "owner_adjusted": True,
                  "subjective": True, "difference_vs_market_pp": 1.23456789,
                  "estimated_ev": -0.0123456789, "ev_direction": "negative",
                  "fair_odds": 2.3456789}  # fmt: skip
    last = data["draft"]["rows"][8]
    last["model"] |= {"available": True, "probability": 0.6, "estimated_ev": 0.31234567,
                      "ev_direction": "positive", "difference_vs_market_pp": 9.87654321,
                      "fair_odds": 1.6666667, "model_signal": None}  # fmt: skip
    _, port = _portfolio()
    sub, sels, _ = _recorded(port)
    sub["max_gross"] = "999.99"
    entry = type("E", (), {"selections": sels})
    views = {i: {"view_kind": "fallback", "baseline_source": "goal_model",
                 "fallback_probability": s["model_prob"] or s["market_prob"],
                 "fallback_source": "goal_model"} for i, s in enumerate(sels)}  # fmt: skip
    data["submission"] = pf.submission_section(
        sub=sub, entry_current=entry, views=views, states=None,
        names={int(s["fixture_id"]): name for s in sels},
        meta={"submission_version": 1, "submitted_at": NOW, "edition": {"edition": 1},
              "newer_edition_available": True, "locked": False,
              "versions": {"config": "a3-432-v1", "calculation": ENGINE_VERSION}})  # fmt: skip
    for r in data["submission"]["rows"]:
        r["research"] = dict(research)
    return data


@pytest.mark.parametrize("name", [LONG, "N" * 1000])
def test_every_part_of_a_heavy_portfolio_arrives_whole_through_the_registry(name):
    data = _heavy(name)
    reg = registry.build_registry(None, None, owner_tools=_Stub(data))
    outs = {}
    for part in pf.PARTS:
        out = reg.call("portfolio_snapshot", {"round_code": None, "part": part})
        text = json.dumps(out, default=str)
        assert out["status"] == "ok" and lucy_engine._fit(out) == text, (part, len(text))
        assert len(text) < lucy_engine.TOOL_RESULT_CHARS
        outs[part] = out["data"]
    ov = outs["overview"]
    # the overview keeps both headlines per perspective, all four accumulators and nine rows
    for basis in ("market", "your_view"):
        h = ov["draft"]["analytics"][basis]
        assert h["all_nine_win"]["probability"] and h["recover_allocation_or_more"]["probability"]
        assert h["label"] and [a["name"] for a in h["accumulators"]] == [
            "Foundation", "Balanced", "Challenger", "The Diski 9"]  # fmt: skip
    assert ov["draft"]["analytics"]["model"]["reason"] == "model_coverage_incomplete"
    rows = ov["draft"]["selections"]
    assert [r["pos"] for r in rows] == list(range(9))
    # material value at the last position survives compaction, classified at full precision
    assert rows[8]["model_ev_dir"] == "positive" and rows[8]["model_ev"] == 0.312346
    assert all(r.get("yv_ev_dir") == "negative" for r in rows if "yv_ev" in r)
    # any reduction is named, never silent, and never removes the rows or the figures
    assert {x["what"] for x in ov.get("reduced", [])} <= {
        "research_status_only",
        "submission_headline_only",
        "submission_summary_omitted",
    }
    assert "selections_omitted" not in json.dumps(ov)
    # the detail parts are complete: no reduction, research detail per row, all positions
    dd, sd = outs["draft_detail"], outs["submission_detail"]
    assert "reduced" not in dd and "reduced" not in sd
    assert [r["pos"] for r in dd["draft"]["rows"]] == list(range(9))
    assert all(isinstance(r["research"], dict) for r in dd["draft"]["rows"])
    assert [r["pos"] for r in sd["submission"]["rows"]] == list(range(9))
    assert sd["submission"]["reconstructed"]["market"]["accumulators"]
    # all three parts identify the same snapshot
    assert len({o["snapshot"]["fingerprint"] for o in outs.values()}) == 1
    assert len({str(o["snapshot"]["as_of"]) for o in outs.values()}) == 1
    assert ov["draft"]["draft_version"] == dd["draft"]["draft_version"]
    assert ov["submission"]["submission_version"] == sd["submission"]["submission_version"]


def test_a_changed_portfolio_has_a_different_fingerprint_in_every_part():
    base = {"round": "r", "edition_snapshot": 1, "draft_version": 3, "review": "f",
            "submission": None, "config": "a3-432-v1", "engine": ENGINE_VERSION}  # fmt: skip
    assert pf.fingerprint(base) == pf.fingerprint(dict(base))
    for k, v in (("draft_version", 4), ("review", "g"), ("edition_snapshot", 2),
                 ("submission", ["s", 1])):  # fmt: skip
        assert pf.fingerprint(base | {k: v}) != pf.fingerprint(base), k


def test_the_instructions_govern_parts_completeness_and_rounding():
    rules = assistant.PORTFOLIO_REVIEW_RULES
    for phrase in ("Start with part overview", "Combine parts only when their snapshot "
                   "fingerprints match", "say the portfolio changed",
                   "Never say you reviewed something the snapshot did not give you",
                   "never from a rounded number"):  # fmt: skip
        assert phrase in rules, phrase


@pytest.mark.parametrize("p, odds, direction", [
    (0.50, "2.0008", "neutral"),   # +0.04%: rounds to 0.0% -> neutral, never "positive"
    (0.50, "1.9992", "neutral"),   # -0.04%
    (0.50, "2.0010", "neutral"),   # 0.04999...%: the existing rule rounds it to 0.0%
    (0.50, "2.0012", "positive"),  # +0.06% -> 0.1%: positive under the existing rule
    (0.52, "1.85", "negative"),    # the owner's worked example: -3.8%
])  # fmt: skip
def test_value_direction_is_classified_at_full_precision(p, odds, direction):
    o = _outcome(market_probability=0.48, model_probability=p, reference_odds=Decimal(odds))
    m = pf.selection_analytics(o, DEFAULT_CONFIG, None)["model"]
    assert m["ev_direction"] == direction
    view = pf._compact_row({"position": 0, "status": "ok", "fixture_id": 1,
                            "bucket_name": "Balanced", "reference_odds": odds,
                            "market": {"probability": 0.48}, "model": m,
                            "your_view": {"available": False}})  # fmt: skip
    assert pf._r(view)["model_ev_dir"] == direction  # survives presentation unchanged


def test_rounding_cannot_change_model_signal_eligibility():
    from diski9.challenge.signal import model_signal

    # just below the 10 pp threshold at full precision; 6-significant-figure display rounds
    # the market to 0.4, which would look exactly 10 pp away
    o = _outcome(market_probability=0.4000004, model_probability=0.50,
                 reference_odds=Decimal("2.40"))  # fmt: skip
    m = pf.selection_analytics(o, DEFAULT_CONFIG, None)["model"]
    assert m["model_signal"] is None
    assert pf._r(0.4000004) == 0.4 and model_signal(0.50, 0.4, True) == "higher"
    # the inclusive boundary with the existing 1e-9 tolerance is unchanged
    o2 = _outcome(market_probability=0.5, model_probability=0.6, reference_odds=Decimal("2.0"))
    assert pf.selection_analytics(o2, DEFAULT_CONFIG, None)["model"]["model_signal"] == "higher"


def test_the_service_result_keeps_full_precision():
    _, data = P.offline_world()
    snap, port = _portfolio()
    full = data["draft"]["analytics"]["perspectives"]["market"]["headline"]
    m = pa.evaluate_with(port, pa.market_probability)
    assert full["recover_allocation_or_more"]["probability"] == m.p_recover  # exact, unrounded
    assert repr(m.p_recover) != repr(pf._r(m.p_recover)) or len(repr(m.p_recover)) <= 8


def test_the_budget_plus_the_largest_envelope_stays_under_the_engine_limit():
    """The overview data is held to ``pf.BUDGET``; the envelope adds only fixed notes
    (including the withdrawn-entry note) and the status, so the whole result fits."""
    notes = [pf.SAVED_ONLY, pf.OUTCOMES_DISTINCT,
             "Read only: nothing here changes selections, stakes, drafts, submissions, "
             "Your View or research, and no research is started.",
             "The entry is withdrawn: there is no active confirmed submission."]  # fmt: skip
    envelope = len(json.dumps({"status": "ok", "data": None, "notes": notes})) - len("null")
    assert pf.BUDGET + envelope < lucy_engine.TOOL_RESULT_CHARS
