# ruff: noqa: F811 - the shared ``env`` fixture is a test argument
"""CP9.7 Stage 4F (C3): judgement under uncertainty, and formalising a point.

Live S5: the owner argued that doubts over Fernandez-Pardo's minutes justify +0.05 overall
today - not that he will be benched. Lucy treated +0.05 as a conditional "bench scenario",
and the refusal text she received steered her towards conditional framing. The judgement
contract already separates three things; the instructions now say so in the chat and the
reassessment:

A. an unverified factual assertion ("he will be benched"),
B. a conditional judgement ("if he is benched, +0.05"),
C. an unconditional subjective judgement weighing the uncertainty ("with doubts over his
   minutes, +0.05 today") - valid for a Small change now.

Each is exercised through the real reassessment pipeline (demo research: squad home -0.15;
the owner suggests -0.25), with the unchanged validators."""

from __future__ import annotations

from diski9.lucy import assistant as A
from diski9.lucy import challenges as ch
from diski9.lucy import view_proposal as vp
from diski9.match_research import scenario as sc
from diski9.research_eval import c2b

from .test_cp96s3_collab import env  # noqa: F401 - fixture
from .test_cp97_stage4e import POLICY_AT_4D, _fact_basis, _own, _passes, _rejected


# ---------------------------------------------------- C: unconditional judgement, now
def test_unconditional_judgement_under_uncertainty_moves_the_number_now(env, monkeypatch):
    """The owner's uncertainty-weighted size, classified as a subjective judgement, is on
    its own a valid basis for an unconditional Small change - nothing has to be resolved."""
    _passes(env, monkeypatch, kind="subjective_judgement", value="-0.20",
            outcome="partial_agreement")  # fmt: skip


def test_lucy_may_adopt_the_owners_value_in_full(env, monkeypatch):
    _passes(env, monkeypatch, kind="subjective_judgement", value="-0.25",
            outcome="full_agreement")  # fmt: skip


def test_lucy_may_disagree_without_moving(env, monkeypatch):
    """Independent, not submissive: she can dispute the size with her own reason."""
    own = (lambda s: _own(s, bearing="counters", text="His minutes were steady all month."),)
    _passes(env, monkeypatch, kind="subjective_judgement", outcome="constructive_disagreement",
            proposal=False, own=own)  # fmt: skip


def test_the_same_point_filed_as_uncertainty_cannot_support_a_number(env, monkeypatch):
    """Why the classification matters: an 'uncertainty' element carries no allowance, so
    the validator (unchanged) refuses a number resting on it alone."""
    _rejected(env, monkeypatch, "no_allowance_basis", kind="uncertainty", value="-0.20")


# ---------------------------------------------------- B: a genuinely conditional view
def _condition(sid):
    return [{"id": f"{sid}.c1", "text": "He starts on the bench.", "kind": "factual_resolvable",
             "excludes": []}]  # fmt: skip


def test_conditional_view_needs_its_condition(env, monkeypatch):
    _rejected(env, monkeypatch, "conditional_agreement_without_conditions",
              outcome="conditional_agreement")  # fmt: skip


def test_conditional_adjustment_is_not_settled_unconditionally(env, monkeypatch):
    """A conditional adjustment must name its condition; it is never accepted as an
    unconditional one by leaving the condition out."""
    from .test_cp97_stage4e import _answer, _run

    def conditional(r):
        a = _answer(r, outcome="conditional_agreement", value="-0.20")
        sid = a["id"]
        a["conditions"] = _condition(sid)
        a["proposal"]["ops"][0]["adj"] |= {"conditional": True, "condition_ids": []}
        return a

    from .test_cp96s3 import challenge, researched
    from .test_cp96s3_collab import _reply, _script

    _script(monkeypatch, conditional)
    svc = researched(env[1])
    challenge(svc)
    last = _reply(svc)
    codes = {m.split(":", 2)[2] for m in (last.checked or ())
             if str(m).startswith("diagnostic:invalid_")}  # fmt: skip
    assert last.role == "notice" and "conditional_without_conditions" in codes
    del _run


# ---------------------------------------------------- A: an unverified factual assertion
def test_unverified_claim_is_never_a_verified_fact(env, monkeypatch):
    _rejected(env, monkeypatch, "verified_fact_without_evidence", kind="verified_fact")


def test_unverified_claim_as_owner_observation_can_still_inform_a_small_view(env, monkeypatch):
    _passes(env, monkeypatch, kind="owner_observation", value="-0.20")


def test_larger_change_still_needs_evidence_not_just_uncertainty(env, monkeypatch):
    """No weakening: a Moderate change still needs fact evidence and its magnitude basis."""
    _rejected(env, monkeypatch, "collaborative_effect_band_unmet:moderate",
              kind="subjective_judgement", value="-0.50",
              magnitude="Doubts over his minutes.")  # fmt: skip
    _passes(env, monkeypatch, value="-0.50", own=(lambda s: _own(s),), basis=_fact_basis,
            magnitude="Two senior absences, confirmed in the research.")  # fmt: skip


# ---------------------------------------------------- instructions and messages
def test_reassessment_instructions_state_the_three_way_distinction():
    t = c2b.INSTRUCTIONS
    assert c2b.UNCERTAINTY_RULE in t
    assert "is a subjective_judgement and can support an unconditional Small change now" in t
    assert "uncertainty is only for an unknown stated without a reasoned size" in t
    assert "applies only if an event happens is conditional" in t
    assert c2b.HARNESS_VERSION == "c2b.harness/10"
    assert sc.COLLAB_POLICY_VERSION == POLICY_AT_4D  # validators and policy unchanged


def test_chat_rules_distinguish_claim_conditional_and_judgement():
    r = A.COLLABORATION_RULES
    assert "an unverified claim (he'll be benched)" in r
    assert "a conditional view (if he's benched, +0.05)" in r
    assert "unconditional judgement weighing the uncertainty" in r
    assert "you may adopt, adjust or dispute now, unresolved" in r
    assert "never recast one as another" in r
    assert "a figure is your provisional view, never settled or agreed" in r
    for trait in ("evidence-led, not evidence-restricted", "independent, not stubborn",
                  "accommodating, not submissive", "measured, not timid"):  # fmt: skip
        assert trait in r


def test_refusal_messages_give_the_owner_a_practical_next_step():
    m = ch.MESSAGES["retry_after_rejection"]
    assert "ask you to try the waiting point again" in m
    assert "until then no figure is settled" in m
    assert "retry_requested true" in m and "explicitly asks" in m  # never automatic
    assert "conditional view (for example: if it's confirmed" not in m  # no steer
    assert "ask you to try that point again" in vp.WORDS["discussion_waiting"]
