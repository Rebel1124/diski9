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
    # CP9.5-C2a runtime safeguard correction (G1/G3): who may spend is decided by the
    # authoriser at every gate (``authorisation``). No authoriser: every paid call refuses.
    authorise: object | None = None
    production: bool = False  # set only by ``runtime_from_env``


def runtime_from_env(store, repo_for, *, authorise, workers: ProviderWorkers | None = None):
    """The production runtime: refuses unless enabled with a configured key, and only
    with the authoritative ``EntitlementAuthoriser`` (never a synthetic or ad hoc one)."""
    from diski9.research_providers.openai_responses import (
        FACT_CHECK,
        INVESTIGATION,
        OpenAIResponsesProvider,
        build_client,
    )

    from .authorisation import FEATURE_RESEARCH, is_authoritative

    if not is_authoritative(authorise) or authorise.feature != FEATURE_RESEARCH:
        raise TypeError("a production research runtime needs the authoritative "
                        "EntitlementAuthoriser for lucy.research")  # fmt: skip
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
        authorise=authorise,
        production=True,
    )


AUTHORITATIVE = "authoritative"
OFFLINE_SYNTHETIC = "offline_synthetic"


def check_authoriser(rt: ResearchRuntime) -> str:
    """The runtime's authoriser is recognised, carries the research feature and fits the
    runtime (fail closed). Returns the mode: ``authoritative`` (the exact database-backed
    authoriser) or ``offline_synthetic`` (the synthetic authoriser, accepted only for a
    non-production runtime whose providers are both positively offline)."""
    from .authorisation import (
        FEATURE_RESEARCH,
        ResearchNotAuthorised,
        is_authoritative,
        is_synthetic,
        offline_provider,
        uses_real_sdk,
    )

    a = rt.authorise
    if is_authoritative(a):
        mode = AUTHORITATIVE
    elif is_synthetic(a):
        if (rt.production is not False or not offline_provider(rt.provider)
                or not offline_provider(rt.fact_provider)
                or uses_real_sdk(rt.provider) or uses_real_sdk(rt.fact_provider)):  # fmt: skip
            raise ResearchNotAuthorised("synthetic_authoriser_not_allowed")
        mode = OFFLINE_SYNTHETIC
    else:
        raise ResearchNotAuthorised("authoriser_not_configured")
    if a.feature != FEATURE_RESEARCH:
        raise ResearchNotAuthorised("feature_not_research")
    return mode


def require_runtime(rt: ResearchRuntime, owner) -> None:
    """Service entry gate (D): enabled, a server-established owner, a recognised
    authoriser, and a fresh authorisation of this owner, before any preparation, worker
    or reservation. Raises ``ResearchNotAuthorised`` on refusal."""
    if not rt.enabled:
        raise ResearchDisabled("paid research is disabled")
    if not isinstance(owner, TrustedOwner):
        raise TypeError("research needs a server-established TrustedOwner")
    check_authoriser(rt)
    rt.authorise(owner)


def authorise_before_dispatch(rt: ResearchRuntime, owner) -> None:
    """Pre-dispatch gate (C1), in the worker, after the reservation and before the
    provider commits to dispatch: a refusal is a ``ProviderFailure`` that is settled
    ``not_sent`` (nothing was dispatched)."""
    from diski9.match_research.provider import ProviderFailure

    from .authorisation import ResearchNotAuthorised

    try:
        check_authoriser(rt)
        rt.authorise(owner)
    except ResearchNotAuthorised:
        raise ProviderFailure("request", "not_authorised") from None


def require_repository_owner(repo, owner, mode: str) -> None:
    """The repository is bound to the research owner. A production (authoritative)
    runtime requires the binding: the repository's ``user_id`` must exist and equal the
    authorised ``TrustedOwner``. The PostgreSQL repository derives its row-level-security
    owner setting (``match_research.user_id``) from that same ``user_id`` in every
    transaction and refuses rows for any other user, so the authorised account, the
    owner, the repository and the RLS setting agree. Only an offline synthetic runtime
    may use an unbound (in-memory) repository."""
    from .authorisation import ResearchNotAuthorised

    bound = getattr(repo, "user_id", None)
    if bound is None:
        if mode == OFFLINE_SYNTHETIC:
            return
        raise ResearchNotAuthorised("repository_owner_unbound")
    try:
        bound = str(UUID(str(bound)))
    except (TypeError, ValueError, AttributeError):
        raise ResearchNotAuthorised("identity_mismatch") from None
    if bound != owner.user_id:
        raise ResearchNotAuthorised("identity_mismatch")
