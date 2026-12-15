"""CP9.6-F clarification (owner, 11 Dec 2026): the workspace keeps the full CP9.5
collaborative judgement framework.

The owner can bring new information (with a source), first-hand observations, reasoning
and other readings - not only challenge the sealed evidence. Lucy classifies every point
herself under the accepted rules (the owner's description is a suggestion only);
speculation moves no numbers; conditional positions stay conditional and are agreed only
conditionally; a formal revision is offered only when Lucy's reassessment rests on sealed
research evidence she cites as verified fact, and only the owner can approve it; the
sealed research is never rewritten. Assessments here are scripted (offline transport
under the production adapter); the accepted F3 validation decides what is accepted.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy.collaboration import OWNER_KINDS, JudgementDesk
from diski9.lucy.demo import build_demo_service, demo_owner, ticking
from diski9.research_eval.dry_run import scripted_response
from diski9.research_providers.openai_responses import ASSESSMENT, OpenAIResponsesProvider
from diski9.research_service.authorisation import register_offline_transport
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D

TARGET = {"category": "squad", "side": "home", "event_key": "event-e1"}


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_scope") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


@register_offline_transport
class ScriptedAssessments:
    """Offline transport: each call answers with the next scripted builder's assessment."""

    dry_run = True

    def __init__(self, builders):
        self.builders = list(builders)
        self.requests: list[dict] = []
        self.responses = self

    def with_options(self, **kw):
        return self

    def create(self, **payload):
        req = json.loads(payload["input"])
        self.requests.append(req)
        body = self.builders.pop(0)(req)
        for k in ("reconsiders", "elements", "alternative", "conditions", "proposal"):
            body.setdefault(k, None)
        for ea in body["element_assessments"]:
            ea.setdefault("market_basis", False)
        return scripted_response(json.dumps(body), usage={
            "input_tokens": 3000, "input_tokens_details": {"cached_tokens": 0},
            "output_tokens": 900})  # fmt: skip


def base(req, outcome, kind, standing, note, rationale, **extra):
    ids = req["respond_with"]
    el = req["owner_argument"]["elements"][0]
    return {"kind": "assessment", "id": ids["assessment_id"], "argument_id": ids["argument_id"],
            "outcome": outcome, "confidence": "medium", "uncertainty": "Line-ups unconfirmed.",
            "element_assessments": [{"element_id": el["id"], "kind": kind,
                                     "standing": standing, "note": note}],
            "rationale": rationale, **extra}  # fmt: skip


def effect(req):
    return next(e for e in req["sealed_research"]["effects"]
                if e["ref"].startswith("categories.squad.") and e["side"] == "home")  # fmt: skip


def add(req, value, basis, *, conditional=False, conds=()):
    el = req["owner_argument"]["elements"][0]
    return {"op": "add", "adj": {
        "id": "J1", "category": "squad", "side": "home", "event_key": "event-e1",
        "mechanism": effect(req)["mechanism"], "value": value, "relation": "adds_to_research",
        "research_ref": None, "basis": [el["id"], *basis], "conditional": conditional,
        "condition_ids": list(conds), "magnitude_basis": None, "incorporation_basis": None,
        "incremental_rationale": "The research didn't assess this aspect."}}  # fmt: skip


def speculation(req):
    return base(req, "constructive_disagreement", "speculation", "not_accepted",
                "Nothing supports this yet.", "I can't move the numbers on a hunch; nothing "
                "we have supports it.")  # fmt: skip


def new_information_if_confirmed(req):
    return base(
        req, "conditional_agreement", "credible_observation", "accepted_with_reservations",
        "One local report, not confirmed by the club.",
        "If he does not start, a further -0.10 is fair; until then it stays conditional.",
        conditions=[{"id": "C1", "text": "Brookvale's replacement striker does not start.",
                     "kind": "factual_resolvable"}],
        proposal={"ops": [add(req, "-0.10", [], conditional=True, conds=["C1"])]},
    )  # fmt: skip


def observation_override(req):
    eff = effect(req)
    el = req["owner_argument"]["elements"][0]
    return base(
        req, "full_agreement", "owner_observation", "accepted", "Your own viewing.",
        "On what you saw I'd put the effect at -0.20, though that rests on your viewing.",
        proposal={"ops": [{"op": "override", "adj": {
            "id": "J1", "category": "squad", "side": "home", "event_key": "event-e1",
            "mechanism": eff["mechanism"], "value": "-0.20",
            "relation": "overrides_research_effect", "research_ref": eff["ref"],
            "basis": [el["id"]], "conditional": False, "condition_ids": [],
            "magnitude_basis": None, "incorporation_basis": None,
            "incremental_rationale": "Replaces the research value for this effect."}}]},
    )  # fmt: skip


def owner():
    return TrustedOwner(demo_owner(D.NOW).user_id, established_by="server_session")


def researched(store, builders):
    clock = ticking(lambda: D.NOW)
    svc = build_demo_service(store, clock)
    client = ScriptedAssessments(builders)
    svc.judge.provider = OpenAIResponsesProvider(client, ASSESSMENT, clock=clock)
    svc.judge.run_in_thread = False
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(owner().user_id, D.MAIN)].thread.join(10)
    return svc, svc.research_view(D.MAIN)["run_id"], client


def test_owner_can_bring_new_information_with_a_source(store):
    svc, run_id, client = researched(store, [new_information_if_confirmed])
    assert set(OWNER_KINDS) == {"credible_observation", "owner_observation", "inference",
                                "subjective_judgement"}  # fmt: skip
    out = svc.research_challenge(
        run_id, "A local reporter says the replacement striker was ill on Thursday.",
        target=TARGET, confirmed=True, kind="credible_observation",
        source="Brookvale Gazette, Thursday")  # fmt: skip
    assert out == "started"
    sent = client.requests[0]["owner_argument"]["elements"][0]
    assert sent["suggested_kind"] == "credible_observation"
    assert sent["external_reference"] == "Brookvale Gazette, Thursday"
    v = svc.research_view(D.MAIN)
    d = v["discussion"]
    assert d["rounds"][1]["outcome"] and d["rounds"][1]["conditions"]
    # conditional: shown separately with its own numbers, never the discussed result,
    # never a formal revision
    assert d["finals"]["home"] == "1.36"  # the discussed (unconditional) view: unchanged
    assert d["conditional"][0]["conditions"] == ["C1"]
    assert d["conditional"][0]["finals"]["home"] == "1.26"  # only if C1 holds
    assert d["conditional"][0]["texts"] == ["Brookvale's replacement striker does not start."]
    assert v["revisions"] == []
    assert d["open_conditions"] == [
        {"id": "C1", "text": "Brookvale's replacement striker does not start."}
    ]


def test_conditional_positions_are_agreed_only_conditionally(store):
    svc, run_id, _ = researched(store, [new_information_if_confirmed])
    svc.research_challenge(run_id, "Reported ill.", target=TARGET, confirmed=True,
                           kind="credible_observation", source="Local paper")  # fmt: skip
    assert svc.research_agree(run_id) is True
    t = svc.judge.thread(demo_owner(D.NOW), owner(), run_id)
    ag = [r for r in t["rounds"] if r["kind"] == "agreement"][-1]["content"]
    assert ag["conditional"] is True and ag["condition_ids"] == ["C1"]
    assert svc.research_view(D.MAIN)["agreed"] is True
    from diski9.app.lucy_research_ui import findings
    from diski9.lucy.context import resolve_context

    from .test_app import _text

    t = _text(findings(svc, resolve_context(store, D.MAIN)))
    assert "You agreed with Lucy's conditional scenario. It stays conditional" in t
    assert "includes your accepted reassessments" not in t  # never part of her assessment
    assert svc.research_view(D.MAIN)["assessment"]["kind"] == "research"
    # CP9.6 Stage 3: a conditional scenario is an explicit, labelled "If ..." choice in the
    # Match Reference, never selected automatically
    from diski9.app.lucy_views import options, select

    v = svc.research_view(D.MAIN)
    conds = [k for k, label in options(v) if label.startswith("If ")]
    assert conds and svc.view_choice(D.MAIN) == "research"
    c = select(v, conds[-1])
    assert c["view_badge"].startswith("Conditional: if") and c["finals"]["home"]["final"] == "1.26"


def test_speculation_moves_no_numbers(store):
    svc, run_id, client = researched(store, [speculation])
    svc.research_challenge(run_id, "I reckon they'll be distracted by the cup final.",
                           target=TARGET, confirmed=True)  # fmt: skip
    sent = client.requests[0]["owner_argument"]["elements"][0]
    assert "suggested_kind" not in sent  # "Let Lucy decide": no suggestion sent
    v = svc.research_view(D.MAIN)
    d = v["discussion"]
    assert d["active"] == [] and d["finals"]["home"] == "1.36"
    assert v["revisions"] == []


def test_observation_only_override_stays_in_the_discussion(store):
    """Before the clarification an override was offered as a formal revision whatever its
    basis; now only a reassessment resting on sealed evidence Lucy cites as verified fact
    can become a revision."""
    svc, run_id, _ = researched(store, [observation_override])
    svc.research_challenge(run_id, "I watched him: he's not fit.", target=TARGET,
                           confirmed=True, kind="owner_observation")  # fmt: skip
    v = svc.research_view(D.MAIN)
    assert v["discussion"]["finals"]["home"] == "1.31"  # the discussed view moves
    assert v["revisions"] == []  # ...but nothing is proposed as research
    sealed = svc.runtime.repo_for(owner()).get(run_id)
    assert sealed.record["proposal"]["categories"][1]["home"] == "-0.15"


def test_research_backed_reassessment_stays_collaborative_and_accepting_makes_it_current(store):
    """Option B: an evidence-backed reassessment (the demo's override cites the sealed
    evidence) no longer becomes a formal revision. It stays in the validated
    collaborative layer, is offered for acceptance, and accepting it makes it Lucy's
    current assessment; the sealed research is unchanged."""
    svc = build_demo_service(store, ticking(lambda: D.NOW))
    svc.judge.run_in_thread = False
    svc.research_start(D.MAIN, confirmed=True)
    svc.desk._jobs[(owner().user_id, D.MAIN)].thread.join(10)
    run_id = svc.research_view(D.MAIN)["run_id"]
    sealed = svc.research_view(D.MAIN)["finals"]
    svc.research_challenge(run_id, "You've underplayed it: his replacement scored once.",
                           target=TARGET, confirmed=True)  # fmt: skip
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == []  # no formal revision from conversation
    assert v["assessment"]["kind"] == "research" and v["unaccepted"]["scope"]
    assert svc.research_agree(run_id) is True
    v = svc.research_view(D.MAIN)
    assert v["assessment"]["kind"] == "accepted" and v["unaccepted"] is None
    assert v["finals"] == sealed  # the sealed research itself is unchanged


def test_invalid_owner_kind_and_overlong_source_are_refused_before_any_charge(store):
    svc, run_id, client = researched(store, [])
    assert svc.research_challenge(run_id, "x", target=TARGET, confirmed=True,
                                  kind="verified_fact") == "invalid_kind"  # fmt: skip
    assert svc.research_challenge(run_id, "x", target=TARGET, confirmed=True,
                                  source="s" * 201) == "too_long"  # fmt: skip
    assert client.requests == []


def test_workspace_does_not_alter_the_judgement_engine():
    import diski9.lucy.collaboration as wc

    src = Path(wc.__file__).read_text()
    for forbidden in ("COLLAB_RULES[", "BANDS =", "policy.BANDS", "_ceiling("):
        assert forbidden not in src
    assert JudgementDesk  # the desk composes the accepted services only


def speculation_with_numbers(req):
    """A non-compliant reply: it accepts speculation and tries to move the numbers."""
    return base(req, "full_agreement", "speculation", "accepted", "A hunch.",
                "Let's take a tenth off.", proposal={"ops": [add(req, "-0.10", [])]})  # fmt: skip


def test_numbers_resting_on_speculation_are_rejected_by_the_engine(store):
    svc, run_id, _ = researched(store, [speculation_with_numbers])
    svc.research_challenge(run_id, "Maybe they'll be tired.", target=TARGET, confirmed=True)
    assert svc.research_challenge_status(run_id)["outcome"] == "rejected"
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == []
    d = v["discussion"]
    assert d is None or (d["active"] == [] and d["finals"]["home"] == "1.36")
    # the paid check was still reserved and settled once
    repo = svc.runtime.repo_for(owner())
    kinds = [r["units"]["kind"] for r in repo.ledger if r["operation"] == "lookup"]
    assert kinds == ["reservation", "settlement"]
