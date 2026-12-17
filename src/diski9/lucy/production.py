"""Production wiring for Lucy's live text conversation (CP9.6-F).

One place builds the live pieces from the deployment's configuration, so the worker and
any later web wiring cannot drift apart. It is never called on import, by the app
factory or by the demonstration; it fails closed unless the operator has enabled Lucy
explicitly (``LUCY_ENABLED=1``), the research runtime's own production checks pass
(``runtime_from_env``: key, explicit ceiling within the authority, accepted model configuration,
authoritative entitlement authoriser) and a session secret exists. Using it costs money
and therefore needs the owner's authorisation of a live session.

No new provider and no model change: the conversation model is the accepted
``OpenAIConversationModel`` default; the assessment uses the accepted ``ASSESSMENT``
configuration; both go through the research runtime's reservation and settlement.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from uuid import UUID

from .web import LucyUnavailable, _secret


@dataclass(frozen=True)
class LivePieces:
    engine: object
    store: object
    runtime: object
    model: object
    judge: object
    sessions: object
    principal_for: object
    owner_tools_factory: object
    market_reference: object = None


def stored_market(store, tz: str = "Africa/Johannesburg"):
    """CP9.7 owner correction 1: the Match Reference's stored market figures for one
    fixture (``app.lucy_reference.market_reference``), read from the same football store
    through the same ``ScreenerData`` the Match Reference uses (built once, on first use,
    on the store's clock; its snapshot refreshes on the usual five-minute TTL). Read-only;
    no provider call."""
    import threading

    held: dict = {}
    lock = threading.Lock()

    def market(fixture_id: int) -> dict:
        from diski9.app.data import ScreenerData
        from diski9.app.lucy_reference import market_reference

        with lock:
            if "data" not in held:
                held["data"] = ScreenerData(store.engine, tz=tz, clock=store.now)
        return market_reference(held["data"], int(fixture_id))

    return market


def require_enabled() -> None:
    if os.environ.get("LUCY_ENABLED", "").strip() != "1":
        raise LucyUnavailable("Lucy's live conversation is not enabled (LUCY_ENABLED)")
    if os.environ.get("LUCY_TRANSPORT", "local").strip().lower() != "livekit":
        raise LucyUnavailable("the live conversation runs over LiveKit (LUCY_TRANSPORT)")
    _secret()  # a session secret of at least 32 characters


def principal_loader(engine, settings=None):
    """``user_id -> Principal`` from the competition database (roles, features,
    onboarding), as the web session does; inactive accounts get no principal."""
    from diski9.backend.auth import accounts as acct
    from diski9.backend.auth.permissions import Principal
    from diski9.backend.auth.settings import AuthSettings
    from diski9.backend.db import db_now

    terms = (settings or AuthSettings()).app_terms_version

    def load(user_id: str):
        try:
            with engine.connect() as conn:
                view = acct.account(conn, UUID(str(user_id)))
                now = db_now(conn)
        except Exception:  # noqa: BLE001 - unknown account: no principal
            return None
        if view.status != "active":
            return None
        return Principal(user_id=view.user_id,
                         roles=view.roles, features=view.features,
                         onboarded=view.onboarded(terms), username=view.username,
                         authenticated_at=now, reauthenticated_at=now, now=now,
                         extra={"via": "lucy_worker"})  # fmt: skip

    return load


def live_pieces(*, engine=None, store=None, client=None) -> LivePieces:
    """Build the live pieces (fails closed; see the module docstring)."""
    require_enabled()
    from diski9.backend.db import make_app_engine
    from diski9.backend.dev_visibility import development_rounds_visible
    from diski9.backend.repositories.conversations import PostgresConversationStore
    from diski9.backend.repositories.judgement import PostgresJudgementRepository
    from diski9.backend.repositories.match_research import PostgresResearchRepository
    from diski9.football_tools import FootballStore
    from diski9.football_tools.analytics import ExecutionContext
    from diski9.owner_tools.tools import OwnerTools

    # CP9.7 Stage 4B: the same session switch as the Weekly Challenge pages; read once
    # at start-up so a production refusal fails the start, never a single turn
    show_dev = development_rounds_visible()
    from diski9.research_providers.openai_responses import (
        ASSESSMENT,
        OpenAIResponsesProvider,
        build_client,
    )
    from diski9.research_service.authorisation import EntitlementAuthoriser
    from diski9.research_service.settings import runtime_from_env

    from .collaboration import JudgementDesk
    from .locks import PgLocks
    from .model import OpenAIConversationModel
    from .sessions import SessionStore

    engine = engine if engine is not None else make_app_engine()
    store = store if store is not None else FootballStore(os.environ.get("DISKI9_DATABASE_URL"))
    rt = runtime_from_env(
        store,
        lambda o: PostgresResearchRepository(engine, user_id=o.user_id),
        authorise=EntitlementAuthoriser(engine, require_role="owner"),
    )
    client = client if client is not None else build_client()
    judge = JudgementDesk(
        rt,
        OpenAIResponsesProvider(client, ASSESSMENT),
        store=lambda uid, actor: PostgresJudgementRepository(engine, user_id=uid, actor=actor),
        # Stage 3: one paid assessment attempt per argument at a time, across processes
        locks=PgLocks(engine),
    )
    return LivePieces(
        engine=engine,
        store=store,
        runtime=rt,
        model=OpenAIConversationModel(client),  # the accepted default model, store=False
        judge=judge,
        sessions=SessionStore(rt.clock, history=PostgresConversationStore(engine)),
        principal_for=principal_loader(engine),
        owner_tools_factory=lambda p: OwnerTools(
            engine,
            p,
            context=ExecutionContext("conversation"),
            store=store,
            include_development=show_dev,
        ),
        market_reference=stored_market(store),
    )


def web_service(**kw):
    """The web process's :class:`~diski9.lucy.service.LucyService` for live mode: the
    owner's research, discussion, Match Reference and history run here; conversation
    turns go to the worker over LiveKit (the web keeps an inert offline model, so it can
    never call the conversation provider itself)."""
    from diski9.backend.auth.web import current_principal

    from .model import ScriptedModel
    from .service import LucyService

    p = live_pieces(**kw)
    return LucyService(
        store=p.store,
        runtime=p.runtime,
        model=ScriptedModel([]),  # inert: live turns run in the worker
        principal=current_principal,
        sessions=p.sessions,
        judge=p.judge,
        owner_tools_factory=p.owner_tools_factory,
    )


def maybe_web_service():
    """``web_service()`` when Lucy is enabled, else ``None``. A misconfiguration leaves
    Lucy unavailable (logged without values) and never stops the app."""
    import logging

    if os.environ.get("LUCY_ENABLED", "").strip() != "1":
        return None
    try:
        return web_service()
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).warning("Lucy is unavailable: %s", type(exc).__name__)
        return None


def worker_handler(**kw):
    """The worker's :class:`~diski9.lucy.worker.TextHandler` on the live pieces."""
    from .research import ResearchDesk
    from .worker import TextHandler

    p = live_pieces(**kw)
    return TextHandler(
        p.runtime,
        p.model,
        p.store,
        sessions=p.sessions,
        desk=ResearchDesk(p.runtime),
        judge=p.judge,
        principal_for=p.principal_for,
        owner_tools_factory=p.owner_tools_factory,
        market_reference=p.market_reference,
    )


__all__ = ["LivePieces", "live_pieces", "maybe_web_service", "principal_loader",
           "require_enabled", "stored_market", "web_service", "worker_handler"]  # fmt: skip
