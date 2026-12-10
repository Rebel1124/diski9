"""Lucy core (Phase 9 CP9.6-D): the owner's private football research companion.

Transport-independent: the conversation model interface (``model``), the server-resolved
match in context (``context``), the trusted per-state tool registry (``registry``),
in-memory sessions with one thread per match (``sessions``), the budgeted turn
(``engine``) and the web-facing service (``service``). The Dash workspace, the session
endpoint (``web``) and the future Lucy worker all sit on top of it.

Nothing in this package writes Your View, drafts, selections, entries, portfolios or
research runs; the only writes are usage-ledger rows of conversational turns.
"""

from .assistant import LUCY, Assistant
from .context import STATE_WORDS, ContextError, MatchContext, resolve_context
from .engine import TurnResult, run_turn
from .service import LucyRefused, LucyService
from .sessions import Session, SessionStore, Turn

__all__ = [
    "LUCY",
    "STATE_WORDS",
    "Assistant",
    "ContextError",
    "LucyRefused",
    "LucyService",
    "MatchContext",
    "Session",
    "SessionStore",
    "Turn",
    "TurnResult",
    "resolve_context",
    "run_turn",
]
