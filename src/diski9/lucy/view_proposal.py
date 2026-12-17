"""The ``propose_your_view`` tool (CP9.7 Stage 2c): Lucy asks the server to prepare a Your
View proposal card. Read-only: the model names only which stored assessment the owner
means (and, if the owner named them, which areas or team); the server resolves the values,
checks eligibility, previews the result and shows the card. Nothing is saved until the
owner presses Apply on that card (``app.lucy_proposal_desk``); there is no write tool.
"""

from __future__ import annotations

from dataclasses import dataclass

from diski9.match_research.framework import RESEARCH_KEYS

SOURCES = ("research", "original", "discussed", "owner")  # the app's core checks the same
PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "required": ["source", "areas", "side", "values"],
    "properties": {
        "source": {"type": "string", "enum": list(SOURCES)},
        # C1: the owner's own numbers, only with source 'owner' (null otherwise)
        "values": {"type": ["string", "null"], "maxLength": 200},
        "areas": {
            "type": "array",
            "items": {"type": "string", "enum": list(RESEARCH_KEYS)},
            "maxItems": len(RESEARCH_KEYS),
        },  # fmt: skip
        "side": {"type": ["string", "null"], "enum": ["home", "away", None]},
    },
}
DESCRIPTION = (
    "Ask the app for a card that previews what your adjustments would do to the owner's "
    "saved Your View for this match, only when the owner asks to use, apply or preview them "
    "(for example 'apply your research to my view', 'use the adjustments we agreed on', "
    "'only the Fitness changes'). "
    "source: 'research' = your current assessment; 'original' or 'discussed' (your "
    "unaccepted reassessment) only if explicitly asked; 'owner' only to save the owner's OWN "
    "stated number, values like 'squad home -0.30; fitness away 0.10' (else null). areas: "
    "only the areas the owner named (empty for "
    "all); side: 'home' or 'away' only if they named one team. You never supply numbers: "
    "the server takes them from the stored research or discussion, checks they still apply "
    "and shows the exact changes after your reply. 'requested' means only that: never say "
    "a preview is ready or tell the owner to press Apply. Nothing is saved until the owner "
    "presses Apply on that card, so never say their view has been updated; agreeing in "
    "conversation, or a plain 'yes', is not applying. A hypothetical number is "
    "explore_scenario; reconsidering your own number is draft_challenge. If it's unclear "
    "which assessment they mean, ask one short question instead."
)
WORDS = {
    "no_research": "There's no research with numbers for this match yet, so there's "
    "nothing to apply.",
    "words_only": "This match has no numerical starting point, so there's nothing to apply.",
    "no_discussion": "You haven't reassessed anything for this match yet.",
    # CP9.7 Stage 4B C2: the same discussion states the card refuses, checked here first
    "discussion_waiting": "The owner's latest point in the discussion hasn't been answered by "
    "a completed reassessment, so there's no settled reassessment to apply. Nothing was "
    "prepared or saved. The owner can ask you to try that point again to complete it.",
    "discussion_out_of_date": "That discussion belongs to an earlier version of the research "
    "or starting point, so it can't be applied. Nothing was prepared or saved.",
    "discussion_conditional": "Your latest reassessment depends on conditions that haven't been "
    "settled, so it can't be applied. Nothing was prepared or saved.",
    "no_values": "Ask the owner exactly which value they want for which area and team; "
    "nothing was prepared or saved.",
    # the card's own outcomes that the service gives before the desk is reached
    "invalid": "This proposal can't be used, so nothing was saved.",
    "context_changed": "The match changed on screen, so nothing was saved.",
    "cancelled": "Nothing was saved.",
    # K2/K3 verification (C4): the question this proposal answered was corrected
    "corrected": "You corrected the question this suggestion answered, so it no longer "
    "applies. Nothing was saved.",
    "unavailable": "Lucy couldn't check this suggestion is still current, so nothing was saved.",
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
        if args.get("source") == "owner":
            pass  # checked below
        elif not view or not view.get("available"):
            problem = "no_research"
        elif view.get("state") == "C":
            problem = "words_only"
        elif args.get("source") == "discussed":
            problem = discussion_problem(view.get("discussion"))
        if args.get("source") == "owner":  # C1: the owner's own values need no research
            problem = None if args.get("values") else "no_values"
        if problem:
            return {"status": "refused", "reason": problem, "message": WORDS[problem]}
        owner_values = args.get("values") if args["source"] == "owner" else None
        self.args = {"source": args["source"], "areas": list(args.get("areas") or ()),
                     "side": args.get("side"), "values": owner_values}  # fmt: skip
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
