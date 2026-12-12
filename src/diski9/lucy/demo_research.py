"""Scripted offline research for the Lucy demonstration (CP9.6-E; no provider, no cost).

``DemoResearchClient`` stands in for the OpenAI SDK under the real
``OpenAIResponsesProvider``, so Analyse Match in the demonstration runs the production
research workflow unchanged: market-free input preparation, reservation, worker,
adapter parsing, grounding, exposure, validation, sealing and settlement on the
in-memory ledger. Only the model's answer is scripted: a short, clearly fictional
finding built from the fixture in the request (every URL is under ``.example``).

It is registered as an offline transport (no network code, no credentials), so the
synthetic authoriser accepts it only in a non-production runtime. It is never used
outside the demonstration and tests.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from decimal import Decimal

from diski9.research_eval import builders as B
from diski9.research_eval.dry_run import scripted_response, scripted_stream
from diski9.research_service.authorisation import register_offline_transport

DEMO_NOTE = "Scripted demonstration research (offline, no AI, fictional sources)"


def _model_view(payload: dict) -> dict:
    text = payload.get("input", "")
    return json.loads(text[text.index("{") :])


def demo_output(mv: dict) -> tuple[dict, list[str]]:
    """A valid research output for the fixture in ``mv`` (the model view of the research
    input) and the URLs the scripted search "consulted"."""
    as_of = datetime.fromisoformat(mv["as_of"])
    fx = mv["fixture"]
    home = fx["home_team"]
    state = mv["baseline"]["state"]
    slug = "".join(c for c in home.lower() if c.isalnum()) or "club"
    url = f"https://{slug}.example/news/team-news"
    src = {
        "url": url,
        "publisher": f"{home} (official site)",
        "publisher_type": "official",
        "published_at": (as_of - timedelta(hours=20)).isoformat(),
        "retrieved_at": (as_of - timedelta(minutes=30)).isoformat(),
    }
    claim = f"{home}'s first-choice striker is ruled out with a hamstring injury."
    ev = B.evidence("e1", claim, sources=[src])
    if state == "C":
        cat = B.category(
            "squad",
            home=None,
            away=None,
            direction_home="down",
            direction_away="none",
            zero_reason_home=None,
            zero_reason_away=None,
            effects=[B.effect("home", None, "availability_quality", ["e1"])],
        )
    else:
        cat = B.category(
            "squad", home=-0.15, effects=[B.effect("home", -0.15, "availability_quality", ["e1"])]
        )
    raw = B.proposal(
        state,
        [cat],
        [ev],
        summary=(
            f"{home} are without their first-choice striker, which takes some of the edge off "
            "their attack. Nothing else material came up for either side."
        ),
        uncertainty="The replacement's form over the last few matches is the main unknown.",
    )
    return raw, [url]


@register_offline_transport
class DemoResearchClient:
    """Offline stand-in for ``openai.OpenAI``: answers each research request with the
    scripted demonstration output for that fixture. No network code, no credentials."""

    dry_run = True

    def __init__(self, delay_s: float = 0.0):
        self.delay_s = delay_s
        self.calls: list[dict] = []
        self.responses = self

    def with_options(self, **kw):
        return self

    def create(self, **payload):
        self.calls.append(payload)
        if self.delay_s:
            time.sleep(self.delay_s)
        raw, urls = demo_output(_model_view(payload))
        return scripted_stream(scripted_response(raw, consulted=urls))


MAGNITUDE = "The research's own evidence, reweighed with the owner."
REPLACES = "Replaces the research value for this effect."


def _strict(d: dict) -> dict:
    for k in ("reconsiders", "elements", "alternative", "conditions", "proposal"):
        d.setdefault(k, None)
    for ea in d["element_assessments"]:
        ea.setdefault("market_basis", False)
        ea.setdefault("bearing", "supports")
    return d


def demo_assessment(payload: dict) -> dict:
    """A scripted, contract-valid ``judgement/1`` assessment for the owner's argument:
    the demonstration of the flow, not Lucy's judgement (the live model assesses)."""
    req = json.loads(payload["input"])
    arg = req["owner_argument"]
    ids = req["respond_with"]
    el = arg["elements"][0]
    text = el["text"].lower()
    target = arg.get("target") or {}
    effects = [
        e
        for e in req["sealed_research"]["effects"]
        if e["ref"].startswith(f"categories.{target.get('category')}.")
        and e["side"] == target.get("side")
    ]
    base = {
        "kind": "assessment",
        "id": ids["assessment_id"],
        "argument_id": ids["argument_id"],
        "uncertainty": "Line-ups are not confirmed yet.",
        "confidence": "medium",
    }
    ea = {"element_id": el["id"], "kind": "owner_observation"}
    if not effects:
        return _strict(
            {
                **base,
                "outcome": "full_agreement",
                "element_assessments": [
                    {
                        **ea,
                        "standing": "accepted",
                        "note": "A fair point; it doesn't change the numbers.",
                    }
                ],
                "rationale": "Agreed, though it doesn't move the estimated goals.",
            }
        )
    eff = effects[0]
    value = Decimal(eff["value"])
    suggested = arg.get("suggested_value")
    if suggested is not None and text.startswith("instead of lucy's"):
        # Stage 3 replace semantics (scripted demo): meet the owner part of the way,
        # rounded to 0.05, as an override of the research effect
        want = Decimal(str(suggested))
        new = ((value + want) / 2 / Decimal("0.05")).quantize(Decimal("1")) * Decimal("0.05")
        new = new.quantize(Decimal("0.01"))
        lucy = {"id": "L1", "text": "The research records this ("
                + ", ".join(eff["evidence_ids"]) + ").", "kind": "verified_fact",
                "bearing": "supports", "evidence_ids": list(eff["evidence_ids"]),
                "premises": []}  # fmt: skip
        same = new == want
        return _strict({
            **base,
            "outcome": "full_agreement" if same else "partial_agreement",
            "element_assessments": [{**ea, "standing": "accepted_with_reservations",
                                     "note": "Part of this is consistent with the research "
                                     "evidence."}] if not same else
            [{**ea, "standing": "accepted", "note": "Consistent with the research evidence."}],
            "rationale": (f"You're right that {value:+.2f} understates it, but I'd go to "
                          f"{new:+.2f} rather than {want:+.2f}: the evidence supports a "
                          "bigger effect, not that much.") if not same else
            f"Agreed: {new:+.2f} instead of {value:+.2f}.",
            "elements": [lucy],
            "proposal": {"ops": [{"op": "override", "adj": {
                "id": "J1", "category": target["category"], "side": target["side"],
                "event_key": target.get("event_key"), "mechanism": eff["mechanism"],
                "value": f"{new:.2f}", "relation": "overrides_research_effect",
                "research_ref": eff["ref"], "basis": [el["id"], "L1"], "conditional": False,
                "condition_ids": [], "magnitude_basis": MAGNITUDE,
                "incremental_rationale": REPLACES, "incorporation_basis": None}}]},
        })  # fmt: skip
    stronger = any(
        w in text
        for w in ("underplay", "more than", "bigger", "worse", "weaker", "scored once", "rarely")
    )
    weaker = any(w in text for w in ("overplay", "exaggerat", "not as bad", "too much", "less"))
    if stronger or weaker:
        new = value - Decimal("0.10") if stronger else min(Decimal(0), value + Decimal("0.05"))
        lucy = {
            "id": "L1",
            "text": "The research records this absence (" + ", ".join(eff["evidence_ids"]) + ").",
            "kind": "verified_fact",
            "bearing": "supports",
            "evidence_ids": list(eff["evidence_ids"]),
            "premises": [],
        }
        return _strict(
            {
                **base,
                "outcome": "full_agreement",
                "element_assessments": [
                    {**ea, "standing": "accepted", "note": "Consistent with the research evidence."}
                ],
                "rationale": (
                    "I agree the research "
                    + ("underplayed" if stronger else "overplayed")
                    + " this. Given what you describe, I'd put "
                    f"the effect at {new:+.2f} rather than {value:+.2f}."
                ),
                "elements": [lucy],
                "proposal": {
                    "ops": [
                        {
                            "op": "override",
                            "adj": {
                                "id": "J1",
                                "category": target["category"],
                                "side": target["side"],
                                "event_key": target.get("event_key"),
                                "mechanism": eff["mechanism"],
                                "value": f"{new:.2f}",
                                "relation": "overrides_research_effect",
                                "research_ref": eff["ref"],
                                "basis": [el["id"], "L1"],
                                "conditional": False,
                                "condition_ids": [],
                                "magnitude_basis": MAGNITUDE,
                                "incremental_rationale": REPLACES,
                                "incorporation_basis": None,
                            },
                        }
                    ]
                },
            }
        )
    return _strict(
        {
            **base,
            "outcome": "full_agreement",
            "element_assessments": [
                {
                    **ea,
                    "standing": "accepted",
                    "note": "Your own observation; the research didn't assess it.",
                }
            ],
            "rationale": "A small further change is fair, though it rests on your viewing "
            "rather than research evidence.",
            "proposal": {
                "ops": [
                    {
                        "op": "add",
                        "adj": {
                            "id": "J1",
                            "category": target["category"],
                            "side": target["side"],
                            "event_key": target.get("event_key"),
                            "mechanism": eff["mechanism"],
                            "value": "-0.05",
                            "relation": "adds_to_research",
                            "research_ref": None,
                            "basis": [el["id"]],
                            "conditional": False,
                            "condition_ids": [],
                            "magnitude_basis": None,
                            "incorporation_basis": None,
                            "incremental_rationale": "The research didn't assess this aspect.",
                        },
                    }
                ]
            },
        }
    )


@register_offline_transport
class DemoAssessmentClient:
    """Offline stand-in for ``openai.OpenAI`` for the tool-free ``ASSESSMENT`` call: a
    scripted assessment, then the real adapter parsing, reservation and settlement."""

    dry_run = True

    def __init__(self, delay_s: float = 0.0):
        self.delay_s = delay_s
        self.calls: list[dict] = []
        self.responses = self

    def with_options(self, **kw):
        return self

    def create(self, **payload):
        self.calls.append(payload)
        if self.delay_s:
            time.sleep(self.delay_s)
        return scripted_response(
            demo_assessment(payload),
            usage={
                "input_tokens": 3500,
                "input_tokens_details": {"cached_tokens": 0},
                "output_tokens": 1200,
            },
        )


__all__ = [
    "DEMO_NOTE",
    "DemoAssessmentClient",
    "DemoResearchClient",
    "demo_assessment",
    "demo_output",
]
