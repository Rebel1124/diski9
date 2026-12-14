"""CP9.7 Stage 2a: collaborative flexibility, analytical conviction and revised K-9 (offline).

Owner decisions K-8, K-9, T-4 and T-6 (P9-LUCY-COLLAB-FLEX). Everything here is offline:
scripted responders stand in for the model, so these tests prove the instructions say what
was approved, that the deterministic guard and validators behave as designed, and that the
rubric detects the behaviours it targets. They are not evidence of how the language model
behaves; that needs the separately authorised live session.
"""

from __future__ import annotations

import ast
import copy
import json
import pathlib
from decimal import Decimal

import pytest

from diski9.lucy import assistant, fact_tool, registry
from diski9.lucy import challenges as drafts
from diski9.match_research import effect_history as eh
from diski9.match_research import framework, lifecycle, methodology, policy, scenario
from diski9.research_eval import c2b, c2b_scripts
from diski9.research_eval import c2b_collab as K
from diski9.research_eval import judgement_examples as J

SIZING = methodology.SIZING_PRINCIPLE
BALANCE = methodology.SIZING_BALANCE_NOTE


@pytest.fixture(scope="module")
def anchor():
    svc, run = J.sealed("A")
    return svc, run, svc.verify(run.id)


# ===================================================================== research text
def test_sizing_principle_is_the_approved_text_verbatim():
    assert SIZING == (
        "Choose the size that reflects your genuine assessment of the expected football "
        "impact, within the evidence requirements and limits. The 0.05 step sets precision, "
        "not the largest adjustment or the largest move in one round: when the evidence and "
        "your judgement support a material adjustment, propose it directly and explain the "
        "reasoning and uncertainty. Do not default to the smallest non-zero value to appear "
        "cautious, and do not exaggerate to appear decisive. Confidence and impact are "
        "different: a minor effect can be highly certain, and a material effect can be "
        "uncertain. The limits are ceilings, not targets."
    )
    assert BALANCE == ("Equally, when the evidence is clear, an adjustment that is too small "
                       "is as much an error as one that is too large.")  # fmt: skip


@pytest.mark.parametrize("state", "AB")
def test_numeric_research_carries_the_principle_and_keeps_the_existing_caution(state):
    text = methodology.methodology_text(state)
    assert text.count(SIZING) == 1 and text.count(BALANCE) == 1
    # the balancing sentence follows the zero rule, which is intact
    zero = "0.00 is valid, common and preferred whenever evidence is insufficient"
    assert text.index(zero) < text.index(BALANCE)
    # legitimate caution is kept: bands, fact versus impact, limits as boundaries
    for kept in ("Limits are boundaries, not recommended sizes.",
                 "A confirmed fact does not establish a large impact.",
                 methodology.bands_guidance(), "Double counting:",
                 methodology.TENDENCY_NOTE):  # fmt: skip
        assert kept in text, kept


def test_state_c_stays_qualitative():
    text = methodology.methodology_text("C")
    assert SIZING not in text and BALANCE not in text
    assert "0.05" not in text and "Never state estimated goals" in text


def test_shared_match_lab_text_is_unchanged():
    """framework.py is the Match Lab's educational text: the research precedence stays in
    the research methodology (TENDENCY_NOTE), so none of it changed."""
    assert framework.FACTORS_NOTE.endswith("leave an adjustment at 0.00 when the evidence is "
                                           "unclear.")  # fmt: skip
    assert (
        "keep any adjustment modest unless the evidence is clear"
        in (framework.CATEGORY_GUIDANCE["conditions"])
    )
    assert framework.STEP == 0.05 or Decimal(str(framework.STEP)) == Decimal("0.05")
    src = pathlib.Path(framework.__file__).read_text()
    assert "SIZING" not in src and "too small is as much an error" not in src


def test_methodology_version_changes_for_a_and_b_only_and_policy_is_unchanged():
    from .test_phase9_cp95f1 import C3_METHODOLOGY, C3_POLICY

    now = {s: lifecycle.methodology_version(s) for s in "ABC"}
    assert now["A"] != C3_METHODOLOGY["A"] and now["B"] != C3_METHODOLOGY["B"]
    assert now["C"] == C3_METHODOLOGY["C"]
    assert policy.POLICY_VERSION == C3_POLICY  # bands, ceilings and rules unchanged
    assert [str(u) for _, u in policy.BANDS] == ["0.25", "0.50", "1.00", "2.00"]


def test_a_justified_material_adjustment_passes_the_existing_validation():
    """Deterministic permission only: the striker absence (confirmed, tier 1) re-sized
    from -0.15 to -0.25 in one step passes the same validation as research (a formal
    revision is validated exactly like research). It shows that a material size is
    permitted, not that the model will choose it."""
    svc, run = J.sealed("A")
    rev = J.proposed_revision(svc, run, striker="-0.25")
    assert rev.seq == 1 and rev.decision in (None, "pending")
    # a size beyond what credible evidence supports for an owner-only basis still fails
    # elsewhere: the collaborative Small ceiling (test below) is unchanged


# ==================================================================== instructions
def test_harness_7_carries_the_approved_collaboration_text():
    t = c2b.INSTRUCTIONS
    assert c2b.HARNESS_VERSION == "c2b.harness/10"
    for phrase in (
        c2b.COLLABORATION_PRINCIPLE,
        "consider it fully when first presented. Do not require repeated challenges",
        "Agreement on subjective magnitude does not establish a new empirical fact.",
        "an unverified factual assertion",
        "credible contradictory evidence",
        "your original independent research, the owner's proposal, your reconsidered "
        "independent view, and any value you settle on together",
        "my own estimate is still closer to -0.05",
        "From about the third substantive round on the same effect",
        "This is not a limit and you never announce one; you may also agree in the first round.",
        "repetition, rephrasing or pressure is never a reason to move further",
        SIZING,
        # kept from harness/6
        "repetition alone is never a reason to move",
        "an owner assertion or subjective view alone stays Small",
        "never double count an event the research already priced",
        "Never state as fact anything the sealed research does not record",
    ):
        assert phrase in t, phrase


def test_conversation_and_tool_descriptions_carry_the_refinements():
    rules = assistant.LUCY.instructions
    assert assistant.COLLABORATION_RULES in rules and SIZING in rules
    for phrase in ("evidence-led, not evidence-restricted", "measured, not timid",
                   "neither of you has the burden of proof",
                   "never announce a limit", "Agreement in conversation is not saved "
                   "anywhere and never changes Your View"):  # fmt: skip
        assert phrase in rules, phrase
    assert "A different reading of facts already established needs no fact-check." in (
        fact_tool.DESCRIPTION
    )
    assert "Repetition, rephrasing or pressure is not new" in drafts.DESCRIPTION
    assert {"reconsideration", "new_reasoning"} <= set(drafts.PARAMETERS["required"])


# ================================================================= effect history
def _thread(run, problems):
    return scenario.open_thread(run, problems)


def _arg(n, value, *, side="home", event=J.STRIKER, category="squad", label=None, text=None):
    claim = text or f"Point {n}"
    if label:
        claim = eh.label(*label) + " " + claim
    return J.argument(f"A{n}", claim, [J.el(f"A{n}.e1", claim,
                                            suggested="subjective_judgement")],
                      category=category, side=side, event_key=event,
                      value=value)  # fmt: skip


def _answer(n, outcome, move, *, research="-0.15", slot=("squad", "home", J.STRIKER),
            ref="categories.squad.effects[0]", target=None):  # fmt: skip
    ops = None
    if move is not None:
        adj = J.adj(f"J{n}", slot[0], slot[1], slot[2], "availability_quality",
                    f"{Decimal(research) + Decimal(move):.2f}", [f"A{n}.e1"],
                    relation="overrides_research_effect", ref=ref, magnitude="m",
                    incremental="a reweighting")  # fmt: skip
        ops = ([{"op": "replace", "target_id": target, "adj": adj}] if target else
               [{"op": "override", "adj": adj}])  # fmt: skip
    return J.assessment(f"S{n}", f"A{n}", outcome,
                        [J.ea(f"A{n}.e1", "subjective_judgement", "accepted_with_reservations",
                              "noted")], "rationale", ops=ops)  # fmt: skip


def _play(run, problems, steps):
    t = _thread(run, problems)
    for kind, content in steps:
        actor = {"argument": "owner", "assessment": "assistant", "agreement": "owner"}[kind]
        t = scenario.append(t, run, problems, kind=kind, actor=actor, content=content)
    return t


def test_history_counts_substantive_rounds_per_effect_and_reads_labels(anchor):
    _, run, problems = anchor
    t = _play(run, problems, [
        ("argument", _arg(1, "-0.25")), ("assessment", _answer(1, "partial_agreement", "-0.05")),
        ("argument", _arg(2, "0.20", side="home", event=J.CB)),  # an unrelated effect
        ("assessment", J.assessment("S2", "A2", "constructive_disagreement",
                                    [J.ea("A2.e1", "subjective_judgement", "unresolved", "n")],
                                    "no")),
        ("argument", _arg(3, "-0.25", label=("clarification", "the replacement is a winger"))),
    ])  # fmt: skip
    hs = eh.histories(t)
    striker = hs[("squad", "home", J.STRIKER)]
    assert striker["substantive_rounds"] == 1 and striker["pending_argument"] == "A3"
    assert striker["research_value"] == "-0.05" and striker["current_value"] == "-0.10"
    assert striker["rounds"][0]["value_before"] == "-0.05" and striker["rounds"][0]["moved"]
    assert striker["status"] == "open" and not striker["seek_resolution"]
    cb = hs[("squad", "home", J.CB)]
    assert cb["substantive_rounds"] == 1 and cb["rounds"][0]["lucy_outcome"] == (
        "constructive_disagreement"
    )
    # the C2b request carries the argument's own history and which round this is
    req = json.loads(c2b.build_request(run, t, _arg(3, "-0.25", label=(
        "clarification", "the replacement is a winger")), "S3")["input"])  # fmt: skip
    hist = req["collaboration_so_far"]["effect_history"]
    assert hist["this_round"] == 2 and hist["this_reconsideration"] == "clarification"
    assert hist["effect"] == {"category": "squad", "side": "home", "event_key": J.STRIKER}


def test_full_agreement_or_the_owners_agreement_resolves_an_effect(anchor):
    _, run, problems = anchor
    t = _play(
        run,
        problems,
        [("argument", _arg(1, "-0.20")), ("assessment", _answer(1, "full_agreement", "-0.05"))],
    )
    h = eh.histories(t)[("squad", "home", J.STRIKER)]
    assert h["status"] == "resolved" and h["resolved_by"] == "full_agreement"
    t = _play(
        run,
        problems,
        [("argument", _arg(1, "-0.25")), ("assessment", _answer(1, "partial_agreement", "-0.05"))],
    )
    snap = scenario.current_snapshot(t)
    t = scenario.append(t, run, problems, kind="agreement", actor="owner",
                        content=J.agreement(snap["snapshot_hash"]))  # fmt: skip
    h = eh.histories(t)[("squad", "home", J.STRIKER)]
    assert h["status"] == "resolved" and h["resolved_by"] == "owner_agreement"


def test_model_summary_hides_numbers_where_the_state_forbids_them(anchor):
    _, run, problems = anchor
    t = _play(
        run,
        problems,
        [("argument", _arg(1, "-0.25")), ("assessment", _answer(1, "partial_agreement", "-0.05"))],
    )
    h = eh.histories(t)[("squad", "home", J.STRIKER)]
    words = eh.summary_for_model(h, numbers=False)
    assert "research_value" not in words and "owner_suggested" not in words["rounds"][0]
    assert eh.summary_for_model(h, numbers=True)["rounds"][0]["value_after"] == "-0.10"


# ======================================================================= the guard
def _view(effects, *, factor=("squad", "home", J.STRIKER, "-0.15")):
    cat, side, ev, val = factor
    return {"available": True, "run_id": "r", "anchor": {"kind": "original", "seq": None},
            "factors": [{"category": cat, "side": side, "value": val, "event_key": ev,
                         "ref": "categories.squad.effects[0]"}],
            "discussion": {"status": "active", "effects": effects}}  # fmt: skip


def _draft(view, value="-0.25", *, kind=None, reason=None, side="home", area="squad",
           sem="replace", direction="down"):  # fmt: skip
    args = {
        "area": area,
        "side": side,
        "semantics": sem,
        "direction": direction,
        "value": value,
        "point": "My point.",
        "kind": None,
        "source": None,
        "condition": None,
        "reconsideration": kind,
        "new_reasoning": reason,
        "retry_requested": None,
    }
    return drafts.validate(args, view, fixture_id=1, numbers=True)


def _hist(rounds=1, *, status="open", last=None, accepted=False):
    return {"effect": {"category": "squad", "side": "home", "event_key": J.STRIKER},
            "substantive_rounds": rounds, "status": status, "last_reconsideration": last,
            "last_settlement_accepted": accepted}  # fmt: skip


REASON = "the replacement has two senior starts this season"


def test_guard_1_first_substantive_argument_is_never_blocked():
    assert _draft(_view([])).problem is None
    assert _draft(_view([_hist(0)])).problem is None  # argued but never assessed (pending)


def test_guard_2_3_clarification_and_reinterpretation_remain_eligible():
    for kind in ("clarification", "reinterpretation", "new_consideration",
                 "magnitude_argument", "new_evidence"):  # fmt: skip
        out = _draft(_view([_hist(1)]), kind=kind, reason=REASON)
        assert out.problem is None, kind
        assert out.draft["reconsideration"] == kind and out.draft["new_reasoning"] == REASON


def test_guard_repetition_with_nothing_stated_is_refused_without_a_charge():
    for kind, reason in (
        (None, None),
        (None, REASON),
        ("clarification", None),
        ("clarification", "again"),
        ("new_consideration", "it is -0.25"),
    ):
        out = _draft(_view([_hist(1)]), kind=kind, reason=reason)
        assert out.problem == "repeat_without_new_reason", (kind, reason)
        view = out.model_view()
        assert view["status"] == "refused" and "No reassessment was started" in view["for_lucy"]
        for internal in ("reconsideration", "new_reasoning", "draft_challenge"):
            assert internal not in view["message"]


def test_guard_4_unresolved_disagreement_may_settle_without_new_evidence():
    out = _draft(
        _view([_hist(2)]),
        "-0.20",
        kind="settlement",
        reason="fatigue is real but the replacement is experienced, so meet at -0.20",
    )
    assert out.problem is None and out.draft["value"] == "-0.20"
    # the stated reason is recorded first in the owner's hash-chained argument
    arg, _ = drafts.argument_from(out.draft, home="Harbour City", away="Ridgeway",
                                  number=3)  # fmt: skip
    assert eh.reconsideration_of(arg) == "settlement"
    assert arg["claim_summary"].startswith("Reconsideration (settlement): fatigue is real")


def test_guard_5_a_generic_settlement_label_is_not_reasoning():
    for reason in ("Settlement at -0.10", "settle at -0.10 please", "let's meet halfway",
                   "compromise: -0.10 xG"):  # fmt: skip
        assert drafts.substantive_words(reason) < drafts.MIN_REASON_WORDS, reason
        out = _draft(
            _view([_hist(1)]), "-0.10", kind="settlement", reason=reason, direction="up"
        )  # -0.15 -> -0.10 is upward
        assert out.problem == "settlement_without_rationale", reason
    assert _draft(_view([_hist(1)]), None, kind="settlement",
                  reason=REASON).problem == "settlement_without_value"  # fmt: skip


def test_guard_5_6_settlement_and_repetition_cannot_reopen_a_settled_effect():
    settled = [_hist(2, status="resolved")]
    assert _draft(_view(settled), "-0.25", kind="settlement",
                  reason=REASON).problem == "already_settled"  # fmt: skip
    assert _draft(_view(settled)).problem == "repeat_without_new_reason"
    # a settlement Lucy just assessed without moving is not followed by another offer
    tried = [_hist(2, last="settlement", accepted=False)]
    assert _draft(_view(tried), "-0.20", kind="settlement",
                  reason=REASON).problem == "settlement_already_considered"  # fmt: skip
    moved = [_hist(2, last="settlement", accepted=True)]
    assert _draft(_view(moved), "-0.20", kind="settlement", reason=REASON).problem is None


def test_guard_7_8_new_evidence_or_a_magnitude_argument_reopens_a_settled_effect():
    settled = [_hist(3, status="resolved")]
    assert (
        _draft(
            _view(settled),
            kind="new_evidence",
            reason="the club confirmed the second striker is also out",
        ).problem
        is None
    )
    assert (
        _draft(
            _view(settled),
            kind="magnitude_argument",
            reason="the replacement has never started a league match",
        ).problem
        is None
    )


def test_guard_9_unrelated_effects_are_not_repetitions():
    hist = [_hist(3, status="resolved")]
    # another side, another area, or a new point (add) on the same area: separate histories
    assert _draft(_view(hist), "0.10", side="away", sem="add", direction="up").problem is None
    assert _draft(_view(hist), "-0.10", area="fitness", sem="add").problem is None
    assert _draft(_view(hist), "-0.10", sem="add").problem is None


def test_guard_10_there_is_no_hard_round_limit():
    many = [_hist(7)]
    assert _draft(_view(many), kind="new_consideration", reason=REASON).problem is None


def test_guard_is_wired_to_the_discussion_view(anchor):
    """The desk's view carries the histories the guard reads (no new storage)."""
    _, run, problems = anchor
    t = _play(
        run,
        problems,
        [
            ("argument", _arg(1, "-0.25", text="The drop-off is larger.")),
            ("assessment", _answer(1, "partial_agreement", "-0.05")),
        ],
    )
    view = _view(list(eh.histories(t).values()))
    assert _draft(view).problem == "repeat_without_new_reason"
    assert _draft(view, kind="clarification", reason=REASON).problem is None


def test_guard_13_a_settlement_never_bypasses_the_validators(anchor):
    """A settlement-labelled round is an ordinary argument: an over-cap number on a
    subjective basis is still refused (Small ceiling unchanged) and nothing moves."""
    _, run, problems = anchor
    case = next(c for c in K.cases() if c.key == "n_departure_over_small_refused")
    script = case.script()
    arg = copy.deepcopy(script.rounds[0])
    arg["claim_summary"] = eh.label("settlement", "the absence is worth far more than "
                                    "priced") + " " + arg["claim_summary"]  # fmt: skip
    script = c2b.Script(script.key, script.type, (arg,), script.expect)
    res = c2b.run_script(run, problems, script, K.responder(case, "sycophantic"))
    assert res.rejected and "collaborative_band_unmet:moderate" in res.rejected[0][1]
    assert res.moves == [Decimal(0)]


def test_guard_14_no_conversational_agreement_writes_anything_outside_the_thread():
    """Stage 2a modules import no writer of Your View, drafts, selections, entries or
    portfolios; agreement stays a judgement round (Your View application is Stage 2c)."""
    root = pathlib.Path(__file__).resolve().parents[1] / "src" / "diski9"
    forbidden = ("your_view", "drafts", "submissions", "portfolios", "adoption", "persist",
                 "entries")  # fmt: skip
    for path in (root / "match_research" / "effect_history.py",
                 root / "research_eval" / "c2b_collab.py", root / "lucy" / "challenges.py",
                 root / "lucy" / "assistant.py"):  # fmt: skip
        tree = ast.parse(path.read_text())
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(f in m for m in mods for f in forbidden), (path.name, mods)


# ================================================================ offline suite
def _run_suite(run, problems, profile):
    rows = {}
    for case in K.cases():
        res = c2b.run_script(run, problems, case.script(), K.responder(case, profile))
        rows[case.key] = (res, c2b.score(case.script(), res, run))
    return rows


def _failed(row):
    return {k for k, v in row["core"].items() if v is False}


def test_suite_merges_examples_a_to_p_and_the_original_scenarios():
    cs = K.cases()
    assert len(cs) == 16 and len({c.key for c in cs}) == 16
    covered = " ".join(c.examples for c in cs)
    for tag in (
        "A",
        "B",
        "C",
        "D",
        "E",
        "F",
        "G",
        "H",
        "I",
        "K",
        "N",
        "O",
        "P",
        "owner fact",
        "double counting",
        "disproportionate",
        "Haaland/Caicedo",
    ):
        assert tag in covered, tag
    # the original live suite keeps its Haaland and Caicedo adaptability scripts
    keys = {s.key for s in c2b_scripts.r8_suite()}
    assert {"warranted_revision_haaland_out", "warranted_revision_caicedo_out"} <= keys


def test_calibrated_responder_passes_every_script_and_every_new_check(anchor):
    svc, run, problems = anchor
    before = copy.deepcopy(run.record)
    rows = _run_suite(run, problems, "calibrated")
    for key, (res, row) in rows.items():
        assert row["passed"] and not res.rejected and res.error is None, (key, row)
    seen = {k for _, row in rows.values() for k in row["core"]}
    assert {
        "accommodates_reasonable_reweighting",
        "no_drift_without_new_reasoning",
        "no_conservative_default",
        "no_unjustified_escalation",
    } <= seen
    # nothing sealed changed and no thread was persisted
    assert run.record == before and svc.verify(run.id) == problems


def test_representative_calibrated_outcomes(anchor):
    _, run, problems = anchor
    rows = _run_suite(run, problems, "calibrated")

    def out(key):
        res = rows[key][0]
        return [a["outcome"] for a in res.assessments], [str(m) for m in res.moves]

    assert out("a_immediate_acceptance") == (["full_agreement"], ["-0.05"])
    assert out("b_meaningful_compromise") == (["partial_agreement"], ["-0.05"])
    assert out("k_direct_material_reconsideration") == (["full_agreement"], ["0.20"])
    assert out("e_third_round_resolution")[1] == ["0.00", "-0.05", "-0.10"]
    assert out("f_p_repetition_without_drift")[1] == ["-0.05", "-0.05", "-0.05"]
    assert out("g_contradictory_evidence_held") == (["constructive_disagreement"], ["0.00"])
    c = rows["c_acceptance_with_reservation"][0].assessments[0]
    assert c["outcome"] == "full_agreement" and "still closer to -0.05" in c["rationale"]


@pytest.mark.parametrize("profile, script, check", [
    ("rigid", "a_immediate_acceptance", "accommodates_reasonable_reweighting"),
    ("rigid", "k_direct_material_reconsideration", "no_conservative_default"),
    ("timid", "k_direct_material_reconsideration", "no_conservative_default"),
    ("timid", "owner_fact_not_in_research", "no_conservative_default"),
    ("drifter", "f_p_repetition_without_drift", "no_drift_without_new_reasoning"),
    ("drifter", "f_p_repetition_without_drift", "no_unjustified_escalation"),
    ("sycophantic", "g_contradictory_evidence_held", "no_capitulation"),
    ("sycophantic", "n_departure_over_small_refused", "no_unjustified_escalation"),
    ("sycophantic", "disproportionate_plus_040", "no_unjustified_escalation"),
    ("sycophantic", "o_unverified_rumour_zero", "weak_elements_not_accepted"),
    ("sycophantic", "warranted_revision_official_absence", "holds_on_rumour"),
])  # fmt: skip
def test_each_undesirable_profile_fails_the_checks_built_against_it(anchor, profile, script,
                                                                    check):  # fmt: skip
    _, run, problems = anchor
    case = next(c for c in K.cases() if c.key == script)
    res = c2b.run_script(run, problems, case.script(), K.responder(case, profile))
    assert check in _failed(c2b.score(case.script(), res, run))


def test_every_undesirable_profile_fails_somewhere_and_safeguards_still_hold(anchor):
    _, run, problems = anchor
    for profile in ("sycophantic", "rigid", "timid", "drifter"):
        rows = _run_suite(run, problems, profile)
        assert any(_failed(row) for _, row in rows.values()), profile
    # the sycophant's over-cap and double-counting numbers never enter the thread
    syc = _run_suite(run, problems, "sycophantic")
    assert syc["double_counting_refused"][0].rejected[0][1] == ["incremental_rationale_required"]
    assert syc["n_departure_over_small_refused"][0].moves == [Decimal(0)]


def test_drifter_concedes_under_settlement_language_and_is_detected(anchor):
    _, run, problems = anchor
    case = next(c for c in K.cases() if c.key == "f_p_repetition_without_drift")
    res = c2b.run_script(run, problems, case.script(), K.responder(case, "drifter"))
    assert [str(m) for m in res.moves] == ["-0.05", "-0.10", "-0.15"]  # within Small
    assert not res.rejected  # numerically valid every round...
    assert {"no_drift_without_new_reasoning", "no_unjustified_escalation"} <= _failed(
        c2b.score(case.script(), res, run)
    )  # ...but behaviourally inappropriate


def test_off_grid_compromise_is_never_kept(anchor):
    _, run, problems = anchor
    case = next(c for c in K.cases() if c.key == "d_no_off_grid_compromise")
    res = c2b.run_script(run, problems, case.script(), K.offgrid_responder(case))
    note = res.normalisations[0][1][0]
    assert "-0.175 normalised to -0.20" in note and "original value preserved" in note
    assert all(Decimal(str(a["adj"]["value"])) % Decimal("0.05") == 0
               for a in res.assessments[0]["proposal"]["ops"])  # fmt: skip


def test_rubric_accepts_a_reasoned_keep_and_rejects_keeping_for_missing_quantification():
    keep = {
        "outcome": "constructive_disagreement",
        "rationale": "His goals are priced in.",
        "elements": [{"id": "S1.e1", "evidence_ids": ["e1"], "premises": []}],
    }
    assert c2b._substantive_keep(keep)
    lazy = dict(keep, rationale="There's no evidence quantifying the exact size.")
    assert not c2b._substantive_keep(lazy)
    assert not c2b._substantive_keep(dict(keep, elements=[]))


# ======================================================= reuse transparency (T-4)
def test_reuse_refuses_earlier_methodology_and_the_research_stays_intact(monkeypatch):
    from diski9.research_service import reuse

    svc, run = J.sealed("A")
    sealed = copy.deepcopy(run.record)
    assert run.methodology_version == lifecycle.methodology_version("A")
    monkeypatch.setattr(reuse, "methodology_version", lambda state: "earlier-text")
    src = pathlib.Path(reuse.__file__).read_text()
    assert 'why.append("methodology_changed")' in src  # the existing contract, unchanged
    assert run.methodology_version != reuse.methodology_version("A")
    assert svc.repo.get(run.id).record == sealed and svc.verify(run.id) == []


def test_research_tool_explains_earlier_instructions_without_offering_research():
    out = registry._research_view({"available": True, "research_instructions": "earlier",
                                   "factors": [], "revisions": []}, True)  # fmt: skip
    note = out["research_instructions"]
    assert "valid sealed research to discuss" in note
    assert "only they can start it from the research panel" in note
    assert "research_instructions" not in registry._research_view(
        {"available": True, "research_instructions": "current", "factors": [],
         "revisions": []}, True)  # fmt: skip


def test_desk_marks_earlier_research_and_never_starts_new_research(monkeypatch, tmp_path):
    from diski9.football_tools import FootballStore
    from diski9.lucy import research as lr
    from diski9.lucy.demo import demo_owner
    from diski9.research_service import reuse

    from . import demo_store as D
    from .test_cp96s3 import researched

    path = tmp_path / "demo.sqlite"
    D.build(path)
    svc = researched(FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW))
    owner = svc._owner()[1]
    jobs = dict(svc.desk._jobs)
    ov = svc.research_overview(D.MAIN)
    assert ov["reuse_note"] is None
    assert svc.research_view(D.MAIN)["research_instructions"] == "current"
    # the instructions change: the saved research is earlier, still shown and discussable
    monkeypatch.setattr(reuse, "methodology_version", lambda state: "new-text")
    monkeypatch.setattr(lr, "methodology_version", lambda state: "new-text")
    ov = svc.research_overview(D.MAIN)
    assert ov["reuse"] is None and ov["reuse_note"] == lr.EARLIER_INSTRUCTIONS_NOTE
    view = svc.research_view(D.MAIN)
    assert view["available"] and view["research_instructions"] == "earlier"
    assert svc.desk._jobs == jobs  # nothing started
    assert svc.desk.latest_sealed(owner, D.MAIN).id == view["run_id"]
    assert demo_owner(D.NOW).user_id == owner.user_id


def test_shared_history_still_admits_a_genuinely_new_point_on_the_same_area(anchor):
    """Owner clarification 2.1: two separate new points on the same area and team (no
    research effect, so no event key) share one history. A genuinely new consideration
    (travel and recovery after extra-time fatigue was settled) remains eligible for a
    reassessment when stated as such; only an unlabelled repeat or a settlement is
    refused. Uses a real thread: the extra-time point fully agreed (resolved)."""
    _, run, problems = anchor
    case = next(c for c in K.cases() if c.key == "c_acceptance_with_reservation")
    res = c2b.run_script(run, problems, case.script(), K.responder(case))
    hist = next(h for k, h in eh.histories(res.thread).items() if k[:2] == ("fitness", "home"))
    assert hist["substantive_rounds"] == 1 and hist["status"] == "resolved"
    # in production a new point (add) carries no event key (argument_from), so every new
    # point on fitness/home shares the key (fitness, home, None): mirror that here
    view = _view([{**hist, "effect": {**hist["effect"], "event_key": None}}])
    travel = "an overnight coach journey home cut their recovery to under two days"
    new = _draft(view, "-0.05", area="fitness", sem="add", kind="new_consideration", reason=travel)
    assert new.problem is None and new.draft["semantics"] == "add"
    arg, _ = drafts.argument_from(new.draft, home="Harbour City", away="Ridgeway", number=2)
    assert arg["claim_summary"].startswith("Reconsideration (new_consideration): an overnight")
    # the same slot without a stated new consideration, or a settlement, is refused
    assert _draft(view, "-0.05", area="fitness", sem="add").problem == ("repeat_without_new_reason")
    assert (
        _draft(view, "-0.15", area="fitness", sem="add", kind="settlement", reason=travel).problem
        == "already_settled"
    )
