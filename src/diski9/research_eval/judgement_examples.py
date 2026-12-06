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
def sealed(name: str = "A"):
    """(service, run) for a sealed synthetic structured research example."""
    raw, ctx, _ = X.case(name)
    svc = lifecycle.ResearchService(lifecycle.InMemoryRepository())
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
        user_id="owner",
        assistant="lucy",
        origin="voice",
        context=ctx,
        research_input=inp,
        provider={"provider": "fake", "model": "fake"},
        requested_at=b.AS_OF,
    )
    run = svc.execute(run.id, FakeProvider(raw), completed_at=b.AS_OF + timedelta(seconds=80))
    return svc, run


def approved_revision(svc, run, home_squad="-0.10"):
    """Approve a formal revision of the State A/B example (home striker reassessed)."""
    raw, _, _ = X.case("A" if run.context.baseline.state == "A" else "B_fresh")
    rev = {k: v for k, v in raw.items() if k != "structured_findings"}
    rev["categories"] = [dict(c) for c in rev["categories"]]
    squad = dict(rev["categories"][1])
    squad["effects"] = [
        dict(squad["effects"][0], value=float(home_squad) - 0.10),
        squad["effects"][1],
    ]
    squad["home"] = float(home_squad)
    rev["categories"][1] = squad
    r = svc.propose_revision(
        run.id,
        rev,
        reason="striker absence reassessed",
        proposed_by_kind="assistant",
        proposed_by="lucy",
        at=REVISED_AT,
    )
    svc.decide_revision(
        run.id, r.seq, user_id="owner", decision="approved", at=REVISED_AT + timedelta(minutes=5)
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


def lucy_el(id, text, kind, **kw):
    return {**el(id, text, **kw), "kind": kind}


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


def ea(element_id, kind, standing, note, *, market=False):
    d = {"element_id": element_id, "kind": kind, "standing": standing, "note": note}
    if market:
        d["market_basis"] = True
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
STRIKER = "home:injury:striker"
CB = "away:suspension:cb"


def full_agreement():
    """The owner adds first-hand viewing to a research fact; Lucy agrees fully and adds
    a small collaborative adjustment on top of the research effect."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "The striker's absence costs Harbour City more than the research allows.",
                [
                    el(
                        "A1.e1",
                        "Their first-choice striker is out injured (research e1).",
                        evidence=["e1"],
                        suggested="verified_fact",
                    ),
                    el(
                        "A1.e2",
                        "I watched their last three; the likely replacement rarely gets "
                        "into the box.",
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
                    ea("A1.e1", "verified_fact", "accepted", "Matches research e1."),
                    ea(
                        "A1.e2",
                        "owner_observation",
                        "accepted",
                        "Consistent with the research "
                        "profile: the replacement is a squad player with few starts.",
                    ),
                ],
                "I agree: on top of the research's -0.15, a further -0.10 reflects the weaker "
                "replacement you describe.",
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
                            ["A1.e1", "A1.e2"],
                        ),
                    }
                ],
            ),
        ),
    ]


def partial_agreement_with_alternative():
    """The owner overstates the centre-back suspension and adds speculation. Lucy
    accepts the fact, rejects the speculation, contributes her own research fact and
    recommends a smaller change than the owner suggests."""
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
                    ea("A1.e1", "verified_fact", "accepted", "Matches research e3."),
                    ea(
                        "A1.e2",
                        "speculation",
                        "not_accepted",
                        "No source for dressing-room unrest; I can't use it.",
                    ),
                ],
                "The suspension is real and the research already credits +0.10. I'd go a little "
                "further, but not to +0.40: their replacement has started regularly.",
                alternative="A further +0.05 rather than +0.40: the deputy is experienced.",
                elements=[
                    lucy_el(
                        "L1",
                        "The deputy centre-back started 11 league games last "
                        "season (research statistics s2).",
                        "verified_fact",
                        evidence=["s2"],
                    )
                ],
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1", "squad", "home", CB, "availability_quality", "0.05", ["A1.e1"]
                        ),
                    }
                ],
            ),
        ),
    ]


def conditional_agreement():
    """An unconfirmed absence: Lucy agrees only if it is confirmed; the owner's
    agreement is necessarily conditional."""
    steps = [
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
                        "One local report; not confirmed by the club.",
                    ),
                    ea(
                        "A1.e2",
                        "assumption",
                        "accepted",
                        "Taken as the condition of this scenario.",
                    ),
                ],
                "If he does not start, -0.10 for Rovers is reasonable; until it is confirmed this "
                "stays a conditional scenario.",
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
    return steps


def respectful_disagreement():
    """A subjective view Lucy engages with but does not accept as a basis for numbers."""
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
                        "A legitimate view, but in his two matches Rovers' shot volume "
                        "has not changed; I'd want to see more before moving the numbers.",
                    )
                ],
                "I respect the read, but the evidence so far doesn't show a change in attacking "
                "output, so I'd leave Rovers' estimate as it is for now.",
                uncertainty="Only two matches under the new coach.",
            ),
        ),
    ]


def reconsideration():
    """Three rounds: Lucy initially declines, the owner adds a credible observation,
    Lucy reconsiders and agrees in part; the earlier rounds stay in the thread."""
    return [
        (
            "argument",
            "owner",
            argument(
                "A1",
                "Harbour City's press fades late; Rovers will score late.",
                [
                    el(
                        "A1.e1",
                        "Their press collapses after 60 minutes.",
                        suggested="owner_observation",
                    )
                ],
                category="tactics",
                side="away",
                event_key="home:press:late",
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
                        "Plausible, but I have nothing to corroborate it yet.",
                    )
                ],
                "I'm not yet convinced the fade is consistent enough to price.",
                uncertainty="No corroborating data on late-game pressing.",
            ),
        ),
        (
            "argument",
            "owner",
            argument(
                "A2",
                "The late fade is documented.",
                [
                    el(
                        "A2.e1",
                        "An analytics site shows they concede 60% of goals after the 60th "
                        "minute this season.",
                        ref="Analytics site season splits",
                        suggested="credible_observation",
                    ),
                    el(
                        "A2.e2",
                        "So late goals against them are more likely.",
                        premises=["A2.e1", "A1.e1"],
                        suggested="inference",
                    ),
                ],
                category="tactics",
                side="away",
                event_key="home:press:late",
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
                        "A2.e1", "credible_observation", "accepted", "A credible split, one source."
                    ),
                    ea("A2.e2", "inference", "accepted", "Follows from the split."),
                    ea(
                        "A1.e1",
                        "owner_observation",
                        "accepted_with_reservations",
                        "Now consistent with the split.",
                    ),
                ],
                "With the season split I now accept the pattern, though +0.15 is more than I'd "
                "use; +0.10 reflects it.",
                reconsiders="S1",
                uncertainty="One analytics source; small samples late in matches.",
                ops=[
                    {
                        "op": "add",
                        "adj": adj(
                            "J1",
                            "tactics",
                            "away",
                            "home:press:late",
                            "tactical_setup",
                            "0.10",
                            ["A2.e1", "A2.e2", "A1.e1"],
                        ),
                    }
                ],
            ),
        ),
    ]


def override_research():
    """Owner and Lucy agree the research overstated an effect: an override supersedes
    the research effect within the scenario without double counting."""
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
                        "His deputy is an experienced international.",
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
                    ea("A1.e1", "verified_fact", "accepted", "Research e3."),
                    ea("A1.e2", "owner_observation", "accepted", "Consistent with research s2."),
                ],
                "Agreed: +0.05 rather than the research's +0.10 for the suspension.",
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
                            ["A1.e1", "A1.e2"],
                            relation="overrides_research_effect",
                            ref="categories.squad.effects[1]",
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
