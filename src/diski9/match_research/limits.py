"""Investigation resource limits: the single authority (CP9.5-C2a Candidate D).

Dependency-free. The investigation provider settings
(``research_providers.openai_responses.INVESTIGATION``), the investigation reservation
units (``research_providers.pricing.INVESTIGATION_RESERVATION``) and the abandoned-run
threshold (``budget.BudgetConfig.abandon_after_s``) are all derived from
``INVESTIGATION_LIMITS``, and fail-closed runtime checks
(``research_service.settings.investigation_config_problems``) refuse any drift, so they
cannot be edited independently.

* ``max_output_tokens`` is a ceiling on total output **including reasoning**, not a
  generation target.
* ``deadline_s`` is the local execution budget of one investigation, measured on a
  monotonic clock from the reservation (``workers.Slot.run(started_monotonic=...)``).
* ``max_tool_calls`` is the hosted tool-call allowance. For the reservation every allowed
  call is assumed to be a billable search: a conservative budgeting assumption under the
  pinned price table, not a statement about provider enforcement or billing.
* ``input_allowance_tokens`` is a budgeting allowance for the reservation only. Hosted
  search content is outside the application's control, so it is **not** an enforceable
  provider input limit.
* ``abandon_grace_s`` is an engineering assumption for the controlled owner-only
  environment (direct local database, no concurrent same-owner client, machine awake),
  not a universal guarantee against abandonment races.

Fact-check settings and their reservation are separate and unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InvestigationLimits:
    max_output_tokens: int
    deadline_s: float
    max_tool_calls: int
    input_allowance_tokens: int
    abandon_grace_s: int

    def __post_init__(self):
        for name in ("max_output_tokens", "max_tool_calls", "input_allowance_tokens",
                     "abandon_grace_s"):  # fmt: skip
            v = getattr(self, name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if float(self.deadline_s) <= 0 or float(self.deadline_s) != int(self.deadline_s):
            raise ValueError("deadline_s must be a positive whole number of seconds")

    @property
    def abandon_after_s(self) -> int:
        """Abandoned-run threshold measured from ``requested_at``: deadline + grace."""
        return int(self.deadline_s) + self.abandon_grace_s

    def reservation_units(self) -> dict:
        """Reserved (pessimistic) units of one investigation."""
        return {
            "openai_input": self.input_allowance_tokens,
            "openai_output": self.max_output_tokens,
            "openai_web_search_call": self.max_tool_calls,
        }


INVESTIGATION_LIMITS = InvestigationLimits(
    max_output_tokens=20_000,
    deadline_s=600.0,
    max_tool_calls=12,
    input_allowance_tokens=150_000,
    abandon_grace_s=120,
)

__all__ = ["INVESTIGATION_LIMITS", "InvestigationLimits"]
