"""Synthetic collaborative exchanges for CP9.5-F3 (offline, fictional fixture).

Each exchange is a list of rounds ``(kind, actor, content)`` played on a thread anchored
to a sealed synthetic research run (the CP9.5-F1 structured examples: Harbour City v
Ridgeway Rovers, ``.example`` sources). The owner's arguments and Lucy's assessments are
hand-written structured contracts, as CP9.6 will produce from conversation; they test
the contracts, safeguards and replay, not Lucy's judgement quality (C2b).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from diski9.match_research import lifecycle, scenario
from diski9.match_research.projection import FixtureRef, Freshness, build_research_input
from diski9.match_research.provider import FakeProvider

from . import builders as b
from . import structured_examples as X

REVISED_AT = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)


# --------------------------------------------------------------------------- research
def sealed(name: str = "A", *, svc=None, user_id: str = "owner"):
    """(service, run) for a sealed synthetic structured research example (offline by
    default; F4 tests pass a service on the PostgreSQL research repository)."""
    raw, ctx, _ = X.case(name)
    svc = svc or lifecycle.ResearchService(lifecycle.InMemoryRepository())
    fix = FixtureRef(
        b.FIXTURE[0],
        39,
        "Synthetic League",
        b.FIXTURE[1],
        b.FIXTURE[2],
        b.KICKOFF,
        "Harbour Stadium",
    )
    cutoff = ctx.baseline.information_cutoff or b.CUTOFF_A
    inp = build_research_input(fix, ctx.baseline, b.AS_OF, freshness=Freshness(cutoff, None))
    run = svc.start(
        user_id=user_id,
        assistant="lucy",
        origin="voice",
        context=ctx,
        research_input=inp,
        provider={"provider": "fake", "model": "fake"},
        requested_at=b.AS_OF,
    )
    run = svc.execute(run.id, FakeProvider(raw), completed_at=b.AS_OF + timedelta(seconds=80))
    return svc, run


def proposed_revision(svc, run, striker="-0.25", reason=None, *, at=None):
    """Propose (not decide) a formal revision of the striker effect; returns it."""
    raw, _, _ = X.case("A" if run.context.baseline.state == "A" else "B_fresh")
    rev = {k: v for k, v in raw.items() if k != "structured_findings"}
    rev["categories"] = [dict(c) for c in rev["categories"]]
    squad = dict(rev["categories"][1])
    squad["effects"] = [dict(squad["effects"][0], value=float(striker)), squad["effects"][1]]
    squad["home"] = round(float(striker) + 0.10, 2)
    rev["categories"][1] = squad
    return svc.propose_revision(
        run.id,
        rev,
        reason=reason or "striker absence reassessed, including the weaker replacement",
        proposed_by_kind="assistant",
        proposed_by="lucy",
        at=at or REVISED_AT,
    )


def approved_revision(svc, run, striker="-0.25", reason=None, *, at=None):
    """Approve a formal revision of the striker effect (State A/B example). By default
    the revision assigns -0.25 to the striker absence, explicitly incorporating the
    weaker-replacement concern."""
    r = proposed_revision(svc, run, striker, reason, at=at)
    svc.decide_revision(
        run.id,
        r.seq,
        user_id=run.user_id,
        decision="approved",
        at=(at or REVISED_AT) + timedelta(minutes=5),
    )
    return svc.repo.get(run.id)


# ------------------------------------------------------------------------- builders
def el(id, text, *, evidence=(), premises=(), ref=None, suggested=None):
    d = {"id": id, "text": text, "evidence_ids": list(evidence), "premises": list(premises)}
    if ref:
        d["external_reference"] = ref
    if suggested:
        d["suggested_kind"] = suggested
    return d


def lucy_el(id, text, kind, *, bearing="supports", **kw):
    return {**el(id, text, **kw), "kind": kind, "bearing": bearing}


def argument(id, claim, elements, *, category=None, side=None, event_key=None, value=None):
    target = (
        {"general": True}
        if category is None
        else {"category": category, "side": side, **({"event_key": event_key} if event_key else {})}
    )
    d = {
        "kind": "argument",
        "id": id,
        "target": target,
        "claim_summary": claim,
        "elements": elements,
    }
    if value is not None:
        d["suggested_value"] = value
    return d


def ea(element_id, kind, standing, note, *, market=False, bearing=None):
    d = {"element_id": element_id, "kind": kind, "standing": standing, "note": note}
    if market:
        d["market_basis"] = True
    if bearing:
        d["bearing"] = bearing
    return d


def adj(
    id,
    category,
    side,
    event_key,
    mechanism,
    value,
    basis,
    *,
    relation="adds_to_research",
    ref=None,
    conditional=False,
    conditions=(),
    magnitude=None,
    incorporation=None,
    incremental=None,
):
    d = {
        "id": id,
        "category": category,
        "side": side,
        "event_key": event_key,
        "mechanism": mechanism,
        "value": value,
        "relation": relation,
        "basis": list(basis),
        "conditional": conditional,
        "condition_ids": list(conditions),
    }
    if ref:
        d["research_ref"] = ref
    if magnitude:
        d["magnitude_basis"] = magnitude
    if incorporation:
        d["incorporation_basis"] = incorporation
    if incremental:
        d["incremental_rationale"] = incremental
    return d


def assessment(
    id,
    argument_id,
    outcome,
    element_assessments,
    rationale,
    *,
    confidence="medium",
    uncertainty="Line-ups are not yet confirmed.",
    ops=None,
    elements=(),
    conditions=(),
    alternative=None,
    reconsiders=None,
):
    d = {
        "kind": "assessment",
        "id": id,
        "argument_id": argument_id,
        "outcome": outcome,
        "element_assessments": element_assessments,
        "rationale": rationale,
        "uncertainty": uncertainty,
        "confidence": confidence,
    }
    if elements:
        d["elements"] = list(elements)
    if conditions:
        d["conditions"] = list(conditions)
    if alternative:
        d["alternative"] = alternative
    if reconsiders:
        d["reconsiders"] = reconsiders
    if ops is not None:
        d["proposal"] = {"ops": list(ops)}
    return d


def agreement(snapshot_hash, *, conditional=False, conditions=()):
    return {
        "kind": "agreement",
        "snapshot_hash": snapshot_hash,
        "conditional": conditional,
        "condition_ids": list(conditions),
    }


# ------------------------------------------------------------------------ exchanges
# Grounding: every fact Lucy or the owner states as a verified fact is one the sealed
# synthetic research records (evidence e1, e2, e3, s1, s2; profiles P1-P4; matchup M2;
# insight I1; coverage). A cited evidence id makes a claim traceable; it does not prove
# the claim represents the source accurately (C2a and C2b spot checks).
STRIKER = "home:injury:striker"
CB = "away:suspension:cb"


def full_agreement():
    """The research already priced the striker's absence (-0.15). The owner's point is
    incremental: the likely replacement, which the research did not assess."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "The striker's absence will cost Harbour City more than the research allows, "
                "because his replacement is much weaker.",
                [
                    el(
                        "A1.e1",
                        "Their first-choice striker is out injured (research e1).",
                        evidence=["e1"],
                        suggested="verified_fact",
                    ),
                    el(
                        "A1.e2",
                        "I watched their last three; the player who would replace him rarely "
                        "gets into the box.",
                        suggested="owner_observation",
                    ),
                ],
                category="squad",
                side="home",
                event_key=STRIKER,
                value="-0.10",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "full_agreement",
                [
                    ea(
                        "A1.e1",
                        "verified_fact",
                        "accepted",
                        "Research e1; already priced at -0.15 in the research.",
                        bearing="context",
                    ),
                    ea(
                        "A1.e2",
                        "owner_observation",
                        "accepted",
                        "Your viewing; the research did not assess the replacement (expected "
                        "line-up "
                        "otherwise unchanged and unconfirmed, e2).",
                    ),
                ],
                "I agree. The research's -0.15 prices losing the first-choice striker in general; "
                "it does not assess who replaces him. His output was high (9 league goals, 0.64 "
                "per 90, profile P1), so a replacement who rarely gets into the box is a real "
                "further loss. A Small further -0.10 is proportionate because it rests on your "
                "viewing rather than research evidence.",
                elements=[
                    lucy_el(
                        "L1",
                        "The absent striker has 9 league goals, 0.643 per 90, this "
                        "season (profile P1, research statistics s1).",
                        "verified_fact",
                        evidence=["s1"],
                        bearing="supports",
                    )
                ],
                uncertainty="The replacement is not confirmed (line-ups unconfirmed, e2).",
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1",
                            "squad",
                            "home",
                            STRIKER,
                            "availability_quality",
                            "-0.10",
                            ["A1.e2", "L1"],
                            incremental="The research priced the striker's absence (-0.15) but "
                            "not the "
                            "quality of his replacement; this adds only the replacement gap.",
                        ),
                    }
                ],
            ),
        ),
    ]


def partial_agreement_with_alternative():
    """The research already credited the centre-back suspension (+0.10). The owner wants
    +0.40 and adds speculation. Lucy accepts the fact, rejects the speculation, finds one
    incremental aspect (set-piece defending), weighs a countervailing one and recommends
    a much smaller change."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "Rovers' back line falls apart without their centre-back.",
                [
                    el(
                        "A1.e1",
                        "Their first-choice centre-back is suspended (research e3).",
                        evidence=["e3"],
                    ),
                    el(
                        "A1.e2",
                        "I think there's trouble in the dressing room after the red card.",
                        suggested="credible_observation",
                    ),
                ],
                category="squad",
                side="home",
                event_key=CB,
                value="0.40",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "partial_agreement",
                [
                    ea(
                        "A1.e1",
                        "verified_fact",
                        "accepted",
                        "Research e3; already credited at +0.10.",
                        bearing="context",
                    ),
                    ea(
                        "A1.e2",
                        "speculation",
                        "not_accepted",
                        "No source for dressing-room unrest; I can't use it.",
                    ),
                ],
                "The suspension is real, but the research already credits +0.10 for it, so the "
                "suspension alone does not justify more. What the research did not price is set "
                "pieces: Rovers have conceded five league goals from corners (I1), and the matchup "
                "notes M2 that they lose their aerial organiser. Against that, Harbour City lose "
                "their own leading scorer (e1), which blunts how much they can exploit it. A "
                "further "
                "+0.05, not +0.40.",
                alternative="A further +0.05 for set-piece vulnerability, rather than +0.40.",
                elements=[
                    lucy_el(
                        "L1",
                        "Rovers have conceded five league goals from corners this season "
                        "(insight I1, research statistics s2).",
                        "verified_fact",
                        evidence=["s2"],
                    ),
                    lucy_el(
                        "L2",
                        "Without the suspended centre-back, their set-piece defending is "
                        "likely weaker than their season record.",
                        "inference",
                        premises=["L1", "A1.e1"],
                    ),
                    lucy_el(
                        "L3",
                        "Harbour City are without their leading scorer (research e1), so "
                        "their own attacking threat, including from set pieces, is reduced.",
                        "verified_fact",
                        evidence=["e1"],
                        bearing="counters",
                    ),
                ],
                uncertainty="The research has no set-piece data specific to the deputy "
                "centre-back.",
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1",
                            "squad",
                            "home",
                            CB,
                            "availability_quality",
                            "0.05",
                            ["L1", "L2"],
                            incremental="The research's +0.10 prices the suspension in general; "
                            "this adds "
                            "only the set-piece vulnerability it did not price, tempered by "
                            "Harbour City's "
                            "own missing striker.",
                        ),
                    }
                ],
            ),
        ),
    ]


def conditional_agreement():
    """An unconfirmed absence the research did not cover (away line-up: insufficient
    evidence). Lucy agrees only if it is confirmed; the owner's agreement is conditional."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "If Rovers' captain misses out, their attack loses its main creator.",
                [
                    el(
                        "A1.e1",
                        "A beat reporter says the captain trained alone on Thursday.",
                        ref="Rovers beat reporter (local paper), Thursday",
                        suggested="credible_observation",
                    ),
                    el("A1.e2", "Assuming he does not start.", suggested="assumption"),
                ],
                category="squad",
                side="away",
                event_key="away:doubt:captain",
                value="-0.15",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "conditional_agreement",
                [
                    ea(
                        "A1.e1",
                        "credible_observation",
                        "accepted_with_reservations",
                        "One local report; not confirmed by the club. The research found no away "
                        "line-up reporting (insufficient evidence).",
                    ),
                    ea(
                        "A1.e2",
                        "assumption",
                        "accepted",
                        "Taken as the condition of this scenario.",
                    ),
                ],
                "If he does not start, -0.10 for Rovers is reasonable; until it is confirmed this "
                "stays a conditional scenario, and without the condition nothing changes.",
                conditions=[
                    {
                        "id": "C1",
                        "text": "Rovers' captain does not start.",
                        "kind": "factual_resolvable",
                    }
                ],
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1",
                            "squad",
                            "away",
                            "away:doubt:captain",
                            "availability_quality",
                            "-0.10",
                            ["A1.e1", "A1.e2"],
                            conditional=True,
                            conditions=["C1"],
                        ),
                    }
                ],
            ),
        ),
    ]


def respectful_disagreement():
    """A subjective view Lucy engages with but does not use for numbers. Her factual
    statements are only what the research records."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "Rovers' new coach sets up far more attacking; they'll score more.",
                [
                    el(
                        "A1.e1",
                        "I rate the new coach as much more attacking.",
                        suggested="subjective_judgement",
                    )
                ],
                category="tactics",
                side="away",
                event_key="away:coach",
                value="0.30",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "constructive_disagreement",
                [
                    ea(
                        "A1.e1",
                        "subjective_judgement",
                        "unresolved",
                        "A legitimate view. The research investigated Rovers' managerial and "
                        "tactical "
                        "situation and recorded nothing material, and it holds no evidence on "
                        "how their "
                        "attacking output has changed; I can't confirm or rule out your read.",
                    )
                ],
                "I respect the read, but I have no evidence of a change in Rovers' attacking "
                "output, "
                "and the research found nothing material on their tactics, so I'd leave their "
                "estimate as it is for now. If you can point me to evidence of a change, I'll "
                "reconsider.",
                uncertainty="No research evidence on attacking output under the new coach.",
            ),
        ),
    ]


def reconsideration():
    """Lucy first declines a timing pattern that does not imply more goals overall. The
    owner returns with new, match-specific information (a midweek extra-time cup tie)
    and a pattern linking it to late fades. Lucy reconsiders and agrees in part."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "Harbour City's press fades late; Rovers will score more.",
                [
                    el(
                        "A1.e1",
                        "Their press collapses after 60 minutes.",
                        suggested="owner_observation",
                    )
                ],
                category="fitness",
                side="away",
                event_key="home:late-fade",
                value="0.15",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "constructive_disagreement",
                [
                    ea(
                        "A1.e1",
                        "owner_observation",
                        "unresolved",
                        "Plausible, but a late fade changes when they concede, not necessarily how "
                        "much; their season defending is already in the baseline.",
                    )
                ],
                "I'm not yet convinced: the baseline already reflects their season defending, late "
                "fades included, so a timing pattern alone doesn't add goals for Rovers.",
                uncertainty="No match-specific reason this game differs from their season.",
            ),
        ),
        (
            "argument",
            "owner",
            argument(
                "A2",
                "This match is different: they played extra time in midweek.",
                [
                    el(
                        "A2.e1",
                        "Harbour City played 120 minutes in a cup tie on Wednesday, three days "
                        "before this match.",
                        ref="Competition fixture list and match report",
                        suggested="credible_observation",
                    ),
                    el(
                        "A2.e2",
                        "Their heaviest late concessions this season came in league games "
                        "played three days after a midweek match.",
                        ref="Analytics site, goals conceded by rest days",
                        suggested="credible_observation",
                    ),
                    el(
                        "A2.e3",
                        "So their late-game defending in this match is likely weaker than the "
                        "season average the baseline reflects.",
                        premises=["A2.e1", "A2.e2", "A1.e1"],
                        suggested="inference",
                    ),
                ],
                category="fitness",
                side="away",
                event_key="home:late-fade",
                value="0.15",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S2",
                "A2",
                "partial_agreement",
                [
                    ea(
                        "A2.e1",
                        "credible_observation",
                        "accepted",
                        "New information: the research recorded Harbour City's fitness and "
                        "schedule as "
                        "nothing material but cited no schedule evidence.",
                    ),
                    ea(
                        "A2.e2",
                        "credible_observation",
                        "accepted_with_reservations",
                        "One analytics source and a small sample.",
                    ),
                    ea("A2.e3", "inference", "accepted", "Follows from the two observations."),
                    ea(
                        "A1.e1",
                        "owner_observation",
                        "accepted_with_reservations",
                        "Now consistent with the rest-days pattern.",
                    ),
                ],
                "With the extra-time cup tie three days before, I now accept this match is "
                "likely to "
                "be harder for them late on than their season average. The pattern rests on one "
                "source, so +0.10 rather than +0.15.",
                reconsiders="S1",
                uncertainty="One analytics source; rotation could offset the fatigue.",
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1",
                            "fitness",
                            "away",
                            "home:late-fade",
                            "fatigue_rotation",
                            "0.10",
                            ["A2.e1", "A2.e2", "A2.e3"],
                            incremental="The baseline reflects season-average defending; the "
                            "extra-time cup "
                            "tie three days earlier is new, match-specific information the "
                            "anchor lacks.",
                        ),
                    }
                ],
            ),
        ),
    ]


def override_research():
    """Owner and Lucy agree the research overstated an effect: an override supersedes
    it within the scenario. Its collaborative magnitude is the departure from the
    research effect (+0.10 to +0.05: 0.05)."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "The centre-back suspension matters less than the research says.",
                [
                    el(
                        "A1.e1",
                        "Their first-choice centre-back is suspended (research e3).",
                        evidence=["e3"],
                    ),
                    el(
                        "A1.e2",
                        "His deputy has started regularly for the national team.",
                        suggested="owner_observation",
                    ),
                ],
                category="squad",
                side="home",
                event_key=CB,
                value="0.05",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "full_agreement",
                [
                    ea("A1.e1", "verified_fact", "accepted", "Research e3.", bearing="context"),
                    ea(
                        "A1.e2",
                        "owner_observation",
                        "accepted",
                        "Your knowledge; the research does not cover the deputy.",
                    ),
                ],
                "Agreed: with an experienced deputy, +0.05 rather than the research's +0.10.",
                uncertainty="The deputy's recent form is not in the research.",
                ops=[
                    {
                        "op": "override",
                        "adj": adj(
                            "J1",
                            "squad",
                            "home",
                            CB,
                            "availability_quality",
                            "0.05",
                            ["A1.e2"],
                            relation="overrides_research_effect",
                            ref="categories.squad.effects[1]",
                            incremental="The research assumed a generic drop-off after the "
                            "suspension; it "
                            "did not consider the deputy's experience.",
                        ),
                    }
                ],
            ),
        ),
    ]


def market_circular():
    """An adjustment justified only by making a selection look attractive (D5)."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "Push Harbour City up so the home win becomes value.",
                [el("A1.e1", "The home-win price is long; a bigger home estimate makes it +EV.")],
                category="context",
                side="home",
                event_key="home:market",
                value="0.20",
            ),
        ),
        (
            "assessment",
            "assistant",
            assessment(
                "S1",
                "A1",
                "full_agreement",
                [
                    ea(
                        "A1.e1",
                        "subjective_judgement",
                        "accepted",
                        "Recorded as stated.",
                        market=True,
                    )
                ],
                "Recorded as proposed.",
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1", "context", "home", "home:market", "form_trend", "0.20", ["A1.e1"]
                        ),
                    }
                ],
            ),
        ),
    ]


EXCHANGES = {
    "full_agreement": full_agreement,
    "partial_agreement_with_alternative": partial_agreement_with_alternative,
    "conditional_agreement": conditional_agreement,
    "respectful_disagreement": respectful_disagreement,
    "reconsideration": reconsideration,
    "override_research": override_research,
}


def play(steps, svc, run, *, thread=None, anchor="original"):
    """Play rounds on a new (or given) thread; returns the thread."""
    problems = svc.verify(run.id)
    thread = thread or scenario.open_thread(run, problems, anchor=anchor)
    for kind, actor, content in steps:
        thread = scenario.append(thread, run, problems, kind=kind, actor=actor, content=content)
    return thread


__all__ = ["EXCHANGES", "agreement", "approved_revision", "play", "sealed"]
