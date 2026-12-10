"""Assistant configuration (design record: sessions and runs are keyed by user and
assistant). Lucy is the private, owner-only research companion; Jenkins (the future
public assistant) will be a second :class:`Assistant` with its own persona, entitlement
and tool set, on the same core.
"""

from __future__ import annotations

from dataclasses import dataclass

from diski9.football_tools.ratings_discussion import (
    DISCUSSION_GUIDANCE,
    DISCUSSION_GUIDANCE_VERSION,
)
from diski9.research_eval.c3l import PERSONA_V2

# The text workspace's own framing (CP9.6-D). The persona and the discussion guidance are
# the accepted C3-M texts, unchanged.
WORKSPACE_RULES = (
    "The text workspace.\n"
    "- You are talking with the owner about one match at a time: the match in context. "
    "The application tells you which match that is, its research state and which tools "
    "you may use. Never carry facts, numbers or conclusions from another match into this "
    "one; if the owner asks about a different match, say so and suggest switching the "
    "match in context.\n"
    "- Use the tools to check facts before stating them: ratings, recent matches, "
    "head-to-head, standings and fixture facts. Quote the application's figures exactly. "
    "If a tool says something is unavailable, say so plainly.\n"
    "- Football meaning first; technical detail only when asked.\n"
    "- Research state A: the Goal Model estimate exists; numbers may be discussed. State "
    "B: the starting point is market-implied, so treat numbers as statistical context "
    "only. State C: no model estimate; discuss in words only - no estimated goals, "
    "probabilities, odds, edge or value.\n"
    "- If a reference to a match or team is ambiguous, ask one short clarifying question "
    "instead of guessing.\n"
    "- You cannot change the owner's Your View, selections, portfolio or entries, and "
    "you never claim to have done so. New paid investigations are started only by the "
    "owner, from the research panel.\n"
    "- Written replies only, no Markdown tables; short paragraphs."
)


@dataclass(frozen=True)
class Assistant:
    key: str
    display_name: str
    feature: str  # the entitlement that may use it
    persona: str
    guidance: str
    guidance_version: int
    owner_only: bool = True

    @property
    def instructions(self) -> str:
        return f"{self.persona}\n\n{self.guidance}\n\n{WORKSPACE_RULES}"


LUCY = Assistant(
    key="lucy",
    display_name="Lucy",
    feature="lucy.research",
    persona=PERSONA_V2,
    guidance=DISCUSSION_GUIDANCE,
    guidance_version=DISCUSSION_GUIDANCE_VERSION,
)

__all__ = ["LUCY", "WORKSPACE_RULES", "Assistant"]
