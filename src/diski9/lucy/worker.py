"""The Lucy worker's text handling (CP9.6-D; owner decision 1: one LiveKit runtime, Chat
as an audio-off session, so Talk later is a mode switch).

:class:`TextHandler` is the transport-independent piece the LiveKit agent calls for each
text message: it verifies the session's signed metadata, establishes the owner
server-side and runs one budgeted turn through the same core (``engine.run_turn``) the
web demonstration uses. ``run()`` starts the LiveKit agent and needs the optional LiveKit
packages; without them it raises :class:`~diski9.lucy.web.LucyUnavailable` and nothing
else in Diski 9 is affected. The live wiring is exercised in CP9.6-F (separately
authorised); here the handler is tested offline with scripted models.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from diski9.research_service.settings import TrustedOwner

from .assistant import LUCY, Assistant
from .engine import TurnResult, run_turn
from .sessions import SessionStore
from .web import LucyUnavailable, verify_metadata


@dataclass
class TextHandler:
    runtime: object
    model: object
    store: object
    assistant: Assistant = LUCY
    sessions: SessionStore = field(default_factory=SessionStore)

    def on_text(self, metadata: str, text: str, *, fixture_id: int | None = None) -> TurnResult:
        try:
            meta = verify_metadata(metadata)
        except LucyUnavailable:
            return TurnResult("refused", reason="disabled")
        except ValueError:
            return TurnResult("refused", reason="not_authorised")
        if meta.get("a") != self.assistant.key:
            return TurnResult("refused", reason="not_authorised")
        owner = TrustedOwner(meta["u"], established_by="research_session")
        session = self.sessions.open(owner.user_id, self.assistant.key)
        if fixture_id is not None:
            session.active = int(fixture_id)
        return run_turn(
            self.runtime,
            owner,
            session,
            text,
            model=self.model,
            store=self.store,
            assistant=self.assistant,
        )


def run() -> None:  # pragma: no cover - needs the optional LiveKit packages and CP9.6-F
    try:
        import livekit.agents  # type: ignore[import-not-found]  # noqa: F401
    except ImportError:
        raise LucyUnavailable("the Lucy worker needs the optional LiveKit packages") from None
    raise LucyUnavailable("the live text runtime is wired and verified in CP9.6-F")


__all__ = ["TextHandler", "run"]
