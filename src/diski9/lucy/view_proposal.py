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
    "after your reply. 'requested' means only that: never say a preview is ready or tell "
    "the owner to press Apply. Nothing is saved until the owner presses Apply on that card, "
    "so never say their view has been updated; agreeing in conversation, or a plain 'yes', "
    "is not applying. Discussing a hypothetical number is "
    "explore_scenario, and reconsidering "
    "your own number is draft_challenge. If it's unclear which assessment the owner means, "
    "ask one short question instead of calling this."
)
WORDS = {
    "no_research": "There's no research with numbers for this match yet, so there's "
    "nothing to apply.",
    "words_only": "This match has no numerical starting point, so there's nothing to apply.",
    "no_discussion": "You and the owner haven't reached a discussed view for this match.",
    # CP9.7 Stage 4B C2: the same discussion states the card refuses, checked here first
    "discussion_waiting": "The owner's latest point in the discussion hasn't been answered by "
    "a completed reassessment, so there's no settled discussed view to apply. Nothing was "
    "prepared or saved.",
    "discussion_out_of_date": "That discussion belongs to an earlier version of the research "
    "or starting point, so it can't be applied. Nothing was prepared or saved.",
    "discussion_conditional": "The discussed view depends on conditions that haven't been "
    "settled, so it can't be applied. Nothing was prepared or saved.",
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
        elif args.get("source") == "discussed":
            problem = discussion_problem(view.get("discussion"))
        if problem:
            return {"status": "refused", "reason": problem, "message": WORDS[problem]}
        self.args = {"source": args["source"], "areas": list(args.get("areas") or ()),
                     "side": args.get("side")}  # fmt: skip
        return {
            "status": "requested",
            "message": PREPARED_MESSAGE,
        }


# CP9.7 Stage 4B C2: three different things, never to be confused. (1) A preview requested
# here; (2) a validated preview with an Apply button, which only the app's final check can
# produce and which you cannot see from here; (3) an adjustment applied and saved, which
# only the owner's press of Apply does.
PREPARED_MESSAGE = (
    "Requested only: the app now runs its final checks. If they pass, a card under your "
    "reply shows the exact changes with an Apply button; if not, the card says why. You "
    "can't see which yet. So say you've asked for a preview that the app is checking; never "
    "say a preview is ready, never tell the owner to press Apply and never say anything "
    "was saved. Nothing is saved unless the owner presses Apply on a validated card."
)


def discussion_problem(discussion) -> str | None:
    """The discussion states that make a 'discussed' source unusable, mirroring the
    app's final check (which still runs and stays authoritative)."""
    d = discussion or {}
    if d.get("status") not in (None, "active"):
        return "discussion_out_of_date"
    if d.get("awaiting_assessment"):
        return "discussion_waiting"
    if d.get("conditional") or d.get("open_conditions"):
        return "discussion_conditional"
    if not d.get("finals"):
        return "no_discussion"
    return None


__all__ = [
    "DESCRIPTION",
    "PARAMETERS",
    "PREPARED_MESSAGE",
    "WORDS",
    "YourViewCollector",
    "discussion_problem",
]
