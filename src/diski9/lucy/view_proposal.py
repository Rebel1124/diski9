"""The ``propose_your_view`` tool (CP9.7 Stage 2c): Lucy asks the server to prepare a Your
View proposal card. Read-only: the model names only which stored assessment the owner
means (and, if the owner named them, which areas or team); the server resolves the values,
checks eligibility, previews the result and shows the card. Nothing is saved until the
owner presses Apply on that card (``app.lucy_proposal_desk``); there is no write tool.
"""

from __future__ import annotations

from dataclasses import dataclass

from diski9.match_research.framework import RESEARCH_KEYS

SOURCES = ("research", "original", "discussed")  # the app's proposal core checks the same
PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "required": ["source", "areas", "side"],
    "properties": {
        "source": {"type": "string", "enum": list(SOURCES)},
        "areas": {
            "type": "array",
            "items": {"type": "string", "enum": list(RESEARCH_KEYS)},
            "maxItems": len(RESEARCH_KEYS),
        },  # fmt: skip
        "side": {"type": ["string", "null"], "enum": ["home", "away", None]},
    },
}
DESCRIPTION = (
    "Prepare a card that shows the owner what your adjustments would do to their saved "
    "Your View for this match. Use it only when the owner asks to use, apply or preview "
    "your adjustments in their Your View, for example 'apply your research to my view', "
    "'let's use the adjustments we agreed on', 'show me what these changes would mean for "
    "my view', 'only the Fitness and Scheduling changes' or 'use your original research "
    "instead'. source: 'research' for your current research (the approved revision if "
    "there is one); 'original' only when the owner explicitly asks for the original "
    "research; 'discussed' for the view you and the owner reached in discussion. areas: "
    "only the areas the owner named (an empty list for all); side: 'home' or 'away' only "
    "if the owner named one team. You never supply numbers: the server takes them from the "
    "stored research or discussion, checks they still apply and shows the exact changes "
    "and their effect. Nothing is saved until the owner presses Apply on that card, so "
    "never say their view has been updated; agreeing in conversation, or a plain 'yes', is "
    "not applying. Discussing a hypothetical number is explore_scenario, and reconsidering "
    "your own number is draft_challenge. If it's unclear which assessment the owner means, "
    "ask one short question instead of calling this."
)
WORDS = {
    "no_research": "There's no research with numbers for this match yet, so there's "
    "nothing to apply.",
    "words_only": "This match has no numerical starting point, so there's nothing to apply.",
    "no_discussion": "You and the owner haven't reached a discussed view for this match.",
    # the card's own outcomes that the service gives before the desk is reached
    "invalid": "This proposal can't be used, so nothing was saved.",
    "context_changed": "The match changed on screen, so nothing was saved.",
    "cancelled": "Nothing was saved.",
}


@dataclass
class YourViewCollector:
    """The ``propose_your_view`` tool for one turn: keeps the owner's request for the web
    process, which resolves, checks and previews it after the reply is saved (never
    trusted from the worker)."""

    view_for: object  # fixture id -> the owner's research view (with the discussion)
    args: dict | None = None

    def __call__(self, fixture_id: int, args: dict) -> dict:
        view = self.view_for(fixture_id)
        problem = None
        if not view or not view.get("available"):
            problem = "no_research"
        elif view.get("state") == "C":
            problem = "words_only"
        elif args.get("source") == "discussed" and not ((view.get("discussion") or {})
                                                        .get("finals")):  # fmt: skip
            problem = "no_discussion"
        if problem:
            return {"status": "refused", "reason": problem, "message": WORDS[problem]}
        self.args = {"source": args["source"], "areas": list(args.get("areas") or ()),
                     "side": args.get("side")}  # fmt: skip
        return {
            "status": "prepared",
            "message": "A card under your reply will show the owner the exact changes and "
            "their effect, or why they can't be applied. Nothing is saved unless the owner "
            "presses Apply on it.",
        }


__all__ = ["DESCRIPTION", "PARAMETERS", "WORDS", "YourViewCollector"]
