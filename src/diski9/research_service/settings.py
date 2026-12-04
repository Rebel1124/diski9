"""Enable switch, trusted owner identity and runtime wiring (Phase 9 CP9.5-B)."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from diski9.match_research.budget import BudgetConfig
from diski9.research_providers.workers import ProviderWorkers, utc_now


class ResearchDisabled(RuntimeError):
    """Paid research is off (D-5B-4): explicit enable setting and configured key needed."""


@dataclass(frozen=True)
class TrustedOwner:
    """The owner as established server-side (session principal or server-minted
    research session). Never constructed from model arguments or tool parameters."""

    user_id: str
    established_by: str = "server_session"

    def __post_init__(self):
        object.__setattr__(self, "user_id", str(UUID(str(self.user_id))))
        if self.established_by not in ("server_session", "research_session"):
            raise ValueError("owner identity must be established server-side")


@dataclass(frozen=True)
class ResearchSettings:
    enabled: bool
    key_configured: bool

    @classmethod
    def from_env(cls) -> ResearchSettings:
        flag = os.environ.get("LUCY_RESEARCH_ENABLED", "").strip().lower()
        # presence only: the key's value is never read here, logged or recorded
        return cls(flag in ("1", "true", "yes"), bool(os.environ.get("OPENAI_API_KEY")))

    @property
    def active(self) -> bool:
        return self.enabled and self.key_configured

    def require(self) -> None:
        if not self.enabled:
            raise ResearchDisabled("paid research is disabled (LUCY_RESEARCH_ENABLED)")
        if not self.key_configured:
            raise ResearchDisabled("no provider key is configured")


@dataclass
class ResearchRuntime:
    """Everything a trusted workflow needs. ``repo_for(owner)`` returns a research
    repository bound to that owner (research role, row-level security)."""

    store: object  # read-only FootballStore
    repo_for: Callable[[TrustedOwner], object]
    provider: object  # investigation provider
    fact_provider: object  # fact-check provider
    workers: ProviderWorkers = field(default_factory=ProviderWorkers)
    config: BudgetConfig = field(default_factory=BudgetConfig)
    clock: Callable[[], datetime] = utc_now
    enabled: bool = False  # tests set True explicitly; production uses from_env


def runtime_from_env(store, repo_for, *, workers: ProviderWorkers | None = None):
    """The production runtime: refuses unless enabled with a configured key."""
    from diski9.research_providers.openai_responses import (
        FACT_CHECK,
        INVESTIGATION,
        OpenAIResponsesProvider,
        build_client,
    )

    ResearchSettings.from_env().require()
    client = build_client()
    return ResearchRuntime(
        store=store,
        repo_for=repo_for,
        provider=OpenAIResponsesProvider(client, INVESTIGATION),
        fact_provider=OpenAIResponsesProvider(client, FACT_CHECK),
        workers=workers or ProviderWorkers(),
        config=BudgetConfig.from_env(),
        enabled=True,
    )


def require_runtime(rt: ResearchRuntime, owner) -> None:
    if not rt.enabled:
        raise ResearchDisabled("paid research is disabled")
    if not isinstance(owner, TrustedOwner):
        raise TypeError("research needs a server-established TrustedOwner")
