"""Offline demonstration wiring for the CP9.6-D workspace (development only).

Builds a :class:`LucyService` that makes no provider call and touches no database other
than the read-only football store:

* scripted demo replies (``demo_model``), positively offline;
* the offline research runtime: synthetic authoriser (refused by the runtime for anything
  that could reach a provider), in-memory ledger, offline fake providers, the application
  ceiling and the ``private`` limits profile values;
* a synthetic signed-in owner principal holding ``lucy.research``.

Used by ``tools/cp96_preview.py --lucy-demo`` and the browser tests. Never wired by the
production factory: ``build_demo_service`` refuses when ``DISKI9_ENV`` is ``production``.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from diski9.backend.auth.permissions import Principal
from diski9.match_research.budget import APPLICATION_CEILING_USD, LIMITS_PROFILES, BudgetConfig
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.match_research.provider import FakeProvider
from diski9.research_providers.openai_responses import (
    ASSESSMENT,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service.authorisation import SyntheticAuthoriser
from diski9.research_service.settings import ResearchRuntime

from .collaboration import JudgementDesk
from .demo_model import demo_model
from .demo_research import DemoAssessmentClient, DemoResearchClient
from .history import InMemoryConversationStore
from .service import LucyService
from .sessions import SessionStore

DEMO_OWNER_ID = "00000000-0000-4000-8000-00000000d009"


def ticking(clock: Callable[[], datetime]) -> Callable[[], datetime]:
    """A demonstration clock that starts at ``clock()`` and advances in real time, so
    elapsed research time, "researched N minutes ago" and revisions that must follow the
    sealed research behave as in production even over a frozen football snapshot."""
    import time

    start, t0 = clock(), time.monotonic()
    return lambda: start + timedelta(seconds=time.monotonic() - t0)


def demo_owner(now: datetime | None = None) -> Principal:
    now = now or datetime.now(UTC)
    return Principal(
        user_id=DEMO_OWNER_ID,
        session_hash="demo",
        roles=frozenset({"owner"}),
        features=frozenset({"lucy.research"}),
        onboarded=True,
        username="owner",
        authenticated_at=now,
        reauthenticated_at=now,
        now=now,
    )


def demo_runtime(
    store, clock: Callable[[], datetime], repo=None, *, decide=None, research_delay_s: float = 0.0
) -> ResearchRuntime:
    p = LIMITS_PROFILES["private"]
    config = BudgetConfig(
        monthly_ceiling_usd=Decimal(str(APPLICATION_CEILING_USD)),
        max_inflight_fact_checks=p["max_inflight_fact_checks"],
        profile="private",
        count_conversation_lookups=p["count_conversation_lookups"],
        runaway_max_calls=p["runaway_max_calls"],
        runaway_window_s=p["runaway_window_s"],
    )
    repo = repo if repo is not None else InMemoryRepository()
    return ResearchRuntime(
        store=store,
        repo_for=lambda owner: repo,
        # CP9.6-E: the production research adapter over the scripted offline transport
        provider=OpenAIResponsesProvider(
            DemoResearchClient(research_delay_s), INVESTIGATION, clock=clock
        ),
        fact_provider=FakeProvider(),
        workers=ProviderWorkers(max_active=2, clock=clock),
        config=config,
        clock=clock,
        enabled=True,
        authorise=SyntheticAuthoriser(decide, require_role="owner"),
    )


def build_demo_service(
    store,
    clock: Callable[[], datetime] | None = None,
    *,
    principal: Callable[[], object] | None = None,
    delay_s: float = 0.0,
    research_delay_s: float = 0.0,
    history=None,
) -> LucyService:
    """Offline demonstration. ``history``: a weekly conversation store (CP9.6-F); by
    default an in-memory one, so the demonstration shows "Earlier this week" behaviour
    (it lasts as long as the process; production uses the database store)."""
    if os.environ.get("DISKI9_ENV", "").strip().lower() == "production":
        raise RuntimeError("the Lucy demonstration is never available in production")
    clock = clock or (lambda: datetime.now(UTC))
    rt = demo_runtime(store, clock, research_delay_s=research_delay_s)
    assessor = OpenAIResponsesProvider(DemoAssessmentClient(research_delay_s), ASSESSMENT,
                                       clock=clock)  # fmt: skip
    return LucyService(
        store=store,
        runtime=rt,
        model=demo_model(delay_s),
        principal=principal or (lambda: demo_owner(clock())),
        demo=True,
        judge=JudgementDesk(rt, assessor),
        sessions=SessionStore(clock, history=history or InMemoryConversationStore(clock)),
    )


__all__ = ["DEMO_OWNER_ID", "build_demo_service", "demo_owner", "demo_runtime"]
