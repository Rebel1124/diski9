"""Research provider interface, failure taxonomy and offline test double (CP9.2-B).

The analytical core depends only on ``ResearchProvider``: given the methodology, the
market-free input and the output schema, return the parsed structured output plus
usage, or raise ``ProviderFailure``. The real OpenAI Responses adapter is CP9.5 and
lives outside this package (optional ``lucy`` extra). No retries happen here, paid or
otherwise. A failure carries a stage and a reason code only, never provider text and
never numbers.

Stages and reason codes are the accepted spike's (``spikes/lucy/lucy_spike/research.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

STAGES = (
    "reserve",
    "request",
    "thinking",
    "searching",
    "writing",
    "awaiting_final",
    "parsing",
    "validating",
    "done",
)
REASON_TEXT = {
    "timeout": "it ran past the research time limit",
    "provider_timeout": "the research service did not answer in time",
    "connection_error": "the connection to the research service failed",
    "rate_limited": "the research service was busy (rate limited)",
    "incomplete": "the research service stopped before finishing its answer",
    "provider_failed": "the research service reported an error",
    "stream_ended": "the research service closed the connection before finishing",
    "no_output": "the research service returned no findings",
    "invalid_json": "the findings came back in an unreadable form",
    "schema": "the findings did not cover the five categories correctly",
    "invalid_proposal": "the proposed adjustments broke the allowed limits",
    "input_changed": "the research inputs changed while it was running",
    "budget": "the local spending limit would have been exceeded",
    "cancelled": "the research was cancelled",
    "unexpected": "of an unexpected internal error",
}


def reason_text(reason: str) -> str:
    base = reason.split(":", 1)[0]
    if base.startswith("http_"):
        return f"the research service returned an HTTP {base[5:]} error"
    return REASON_TEXT.get(base, REASON_TEXT["unexpected"])


class ProviderFailure(RuntimeError):
    """A failed provider call: stage and reason code only (no provider text, no numbers)."""

    def __init__(self, stage: str, reason: str, *, elapsed_s: float = 0.0, searches: int = 0):
        if stage not in STAGES:
            raise ValueError(f"unknown stage {stage!r}")
        self.stage, self.reason = stage, reason
        self.elapsed_s, self.searches = round(elapsed_s, 2), searches
        super().__init__(f"research failed at stage '{stage}': {reason}")

    def diagnostics(self) -> dict:
        return {
            "stage": self.stage,
            "reason": self.reason,
            "reason_text": reason_text(self.reason),
            "elapsed_s": self.elapsed_s,
            "searches": self.searches,
        }


@dataclass(frozen=True)
class ProviderRequest:
    methodology: str
    research_input: dict
    output_schema: dict
    input_fingerprint: str


@dataclass(frozen=True)
class ProviderResult:
    output: Any  # the parsed structured output (never the raw response text)
    usage: dict = field(default_factory=dict)  # tokens, searches, estimated cost
    elapsed_s: float = 0.0


class ResearchProvider(Protocol):
    name: str
    model: str
    settings: dict  # reasoning, tool limits, timeout: never credentials

    def research(self, request: ProviderRequest) -> ProviderResult: ...


@dataclass
class FakeProvider:
    """Offline test double: returns a scripted output or raises a scripted failure."""

    output: Any = None
    failure: ProviderFailure | None = None
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    name: str = "fake"
    model: str = "fake-model"
    settings: dict = field(default_factory=dict)
    calls: list = field(default_factory=list)

    def research(self, request: ProviderRequest) -> ProviderResult:
        self.calls.append(request)
        if self.failure is not None:
            raise self.failure
        return ProviderResult(self.output, dict(self.usage), 1.0)
