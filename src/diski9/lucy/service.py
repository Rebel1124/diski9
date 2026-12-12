"""The Lucy workspace service (CP9.6-D): the web layer's single entry point.

It enforces, on the server, everything the interface merely reflects:

* **Entitlement.** Only a signed-in, onboarded principal holding ``lucy.research`` may open
  a session or send a message; guests and non-entitled accounts are refused (the tab and
  the Ask Lucy button are hidden as well, but hiding is not the control). Every turn is
  also re-authorised by the research runtime (the authoritative entitlement check in
  production) before the turn's reservation and again before each dispatch.
* **Sessions.** One active session per user, held in memory; a session id from the
  browser only works for the user it belongs to.
* **Match context.** Set by the owner (picker or Ask Lucy), resolved here; switching match
  switches the conversation thread.
* **Transport.** This service runs turns in-process only with an offline model (tests and
  the CP9.6-D demonstration). Live conversation runs in the Lucy worker (one runtime for
  text and, later, voice; design record: no LLM loop inside the web server) - building
  this service with a model that can reach a provider is refused.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from diski9.backend.auth.permissions import Forbidden, NotAuthenticated, require_feature
from diski9.research_providers import pricing
from diski9.research_service.investigate import usage_summary
from diski9.research_service.settings import TrustedOwner

from .assistant import LUCY, Assistant
from .context import ContextError, MatchContext, resolve_context
from .engine import TURN_RESERVATION, TurnResult, owner_message, run_turn
from .model import is_offline
from .research import ResearchDesk
from .sessions import Session, SessionStore, Turn

_log = logging.getLogger(__name__)


class LucyRefused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class StaleContext(Exception):
    """A request to change the match in context that is older than one already applied
    (a delayed or out-of-order response); it changes nothing."""


@dataclass
class LucyService:
    store: object  # read-only FootballStore
    runtime: object  # ResearchRuntime (authoriser, ledger, budget, workers)
    model: object  # an offline model (see module docstring)
    principal: Callable[[], object]  # the request's server-side principal
    assistant: Assistant = LUCY
    sessions: SessionStore = field(default_factory=SessionStore)
    demo: bool = False  # scripted demo replies are labelled in the interface
    # CP9.6-E: the read-only Challenge-data tools for the authenticated owner, built by
    # the server where the competition database exists (``owner_tools.OwnerTools``);
    # ``None`` leaves them out of the registry
    owner_tools_factory: Callable[[object], object] | None = None
    desk: ResearchDesk | None = None
    judge: object = None  # lucy.collaboration.JudgementDesk (structured discussion)

    def __post_init__(self):
        if self.desk is None:
            self.desk = ResearchDesk(self.runtime)
        if not is_offline(self.model):
            raise ValueError(
                "the web process runs only offline models; live conversation "
                "runs in the Lucy worker"
            )

    # ------------------------------------------------------------ entitlement
    def entitlement(self, principal=None) -> str | None:
        """``None`` when the principal may use Lucy, else the refusal reason."""
        p = principal if principal is not None else self.principal()
        try:
            require_feature(p, self.assistant.feature)
        except NotAuthenticated:
            return "not_signed_in"
        except Forbidden:
            return "not_entitled"
        if not getattr(p, "onboarded", False):
            return "not_onboarded"
        return None

    def entitled(self, principal=None) -> bool:
        return self.entitlement(principal) is None

    def _owner(self) -> tuple[object, TrustedOwner]:
        p = self.principal()
        reason = self.entitlement(p)
        if reason:
            raise LucyRefused(reason)
        return p, TrustedOwner(p.user_id, established_by="server_session")

    # ---------------------------------------------------------------- sessions
    def open(self) -> Session:
        p, _ = self._owner()
        return self.sessions.open(p.user_id, self.assistant.key)

    def week_matches(self, session: Session | None = None) -> list[dict]:
        """This Week's Matches (CP9.6 Stage 2, finding C): every match with conversation
        this research week (Monday 00:00 SAST) or research completed this week, once each,
        latest activity first; the match in context is marked current when it qualifies.
        Reading it costs nothing (no provider call, no reservation)."""
        from .history import week_start

        _, owner = self._owner()
        s = session if session is not None else self.open()
        since = s.week_start or week_start(self.sessions._clock())
        # qualifying activity only: a conversation in this research week (its latest
        # message at or after Monday 00:00 SAST) or research completed this week (by the
        # run's completion time, never by when it was viewed)
        talked = {}
        for k, t in s.threads.items():
            said = [x.at for x in t.turns if x.role in ("owner", "lucy")]
            if k is not None and said and max(said) >= since:
                talked[k] = max(said)
        try:
            researched = self.desk.researched_since(owner, since)
        except Exception:  # noqa: BLE001 - the list still shows conversations
            _log.warning("lucy: researched matches unavailable", exc_info=True)
            researched = {}
        out = []
        for f in set(talked) | set(researched):  # the current match only when it qualifies
            when = [t for t in (talked.get(f), researched.get(f)) if t is not None]
            out.append({"fixture_id": int(f), "current": f == s.active,
                        "talked": f in talked, "researched_at": researched.get(f),
                        "last": max(when) if when else None})  # fmt: skip
        floor = datetime.min.replace(tzinfo=UTC)
        out.sort(key=lambda m: (m["last"] or floor, m["fixture_id"]), reverse=True)
        return out

    def session(self, session_id: str | None) -> Session:
        p, _ = self._owner()
        s = self.sessions.get(session_id, p.user_id)
        return s if s is not None else self.sessions.open(p.user_id, self.assistant.key)

    def set_context(self, session_id: str | None, fixture_id, *,
                    seq: int | None = None) -> tuple[Session, MatchContext]:  # fmt: skip
        """Make ``fixture_id`` the match in context and start a new context generation.
        ``seq`` (the browser's request order) makes a late, older request a no-op
        (``StaleContext``)."""
        s = self.session(session_id)
        ctx = resolve_context(self.store, fixture_id)  # ContextError for an unknown match
        with s.lock:
            if seq is not None:
                if int(seq) <= s.ctx_seq:
                    raise StaleContext(fixture_id)
                s.ctx_seq = int(seq)
            s.active = ctx.fixture_id
            s.ctx_gen += 1
        return s, ctx

    def clear_context(self, session_id: str | None) -> Session:
        s = self.session(session_id)
        with s.lock:
            s.active = None
            s.ctx_gen += 1
        return s

    def binding(self, session: Session | None = None) -> dict:
        """The (match, generation) the screen is drawn for; actions send it back."""
        s = session if session is not None else self.open()
        return {"f": s.active, "g": s.ctx_gen}

    def is_current(self, bound) -> bool:
        """True only when ``bound`` (from the screen) names the match in context and its
        current generation: anything drawn before a switch, or for another match, or for
        an earlier selection of the same match, is not current."""
        if not isinstance(bound, dict):
            return False
        s = self.open()
        f, g = bound.get("f"), bound.get("g")
        return (isinstance(g, int) and not isinstance(g, bool) and g == s.ctx_gen
                and f == s.active)  # fmt: skip

    def context(self, session: Session) -> MatchContext | None:
        if session.active is None:
            return None
        try:
            return resolve_context(self.store, session.active)
        except ContextError:
            return None

    # ------------------------------------------------------------------ turns
    def send(self, session_id: str | None, text: str, *,
             bound: dict | None = None) -> tuple[Session, TurnResult]:  # fmt: skip
        """A turn for the match in context. ``bound`` - the (match, generation) the
        composer was drawn for - refuses the turn, before any reservation, when the match
        has changed since (a stale screen, a suggestion chip or a message typed during a
        switch); ``None`` keeps the earlier behaviour for callers without a screen."""
        p, owner = self._owner()
        s = self.session(session_id)
        if bound is not None and not self.is_current(bound):
            return s, TurnResult("refused", reason="context_changed")
        fid = s.active
        before = len(s.thread().turns)
        tools = None
        if self.owner_tools_factory is not None:
            try:
                tools = self.owner_tools_factory(p)
            except Exception:  # noqa: BLE001 - refused or unavailable: tools left out
                tools = None
        result = run_turn(
            self.runtime,
            owner,
            s,
            text,
            model=self.model,
            store=self.store,
            assistant=self.assistant,
            research=lambda fid: self._with_discussion(p, owner, fid),
            owner_tools=tools,
        )
        if result.status == "refused" and result.reason not in ("empty_message",):
            text = owner_message(result.reason)
            if result.reason == "budget":  # say which: used up, or too little for a turn
                text = self.allowance()["message"] or text
            with s.lock:  # the owner sees why, in the conversation - once, not per attempt
                turns = s.thread().turns
                last = turns[-1] if turns else None
                if not (last and last.role == "notice" and last.text == text):
                    s.thread().add(Turn("notice", text, self.runtime.clock(), status="refused"))
        thread = s.thread(fid)
        try:  # the week's history (no-op without a store); a failure never loses the reply
            self.sessions.persist(s, fid, thread.turns[before:])
        except Exception:  # noqa: BLE001
            _log.warning("lucy: weekly history not saved for this turn", exc_info=True)
        return s, result

    # --------------------------------------------------------------- research
    def _research_view(self, owner, fixture_id) -> dict | None:
        run = self.desk.latest_sealed(owner, fixture_id)
        return self.desk.view(owner, run.id) if run is not None else None

    def research_overview(self, fixture_id) -> dict:
        _, owner = self._owner()
        return self.desk.overview(owner, fixture_id)

    def research_start(self, fixture_id, *, confirmed: bool) -> str:
        _, owner = self._owner()
        try:
            remaining = self.usage()["remaining_usd"]
        except Exception:  # noqa: BLE001 - the ledger reservation still decides
            remaining = None
        return self.desk.start(owner, fixture_id, confirmed=confirmed, remaining_usd=remaining)

    def research_progress(self, fixture_id) -> dict | None:
        _, owner = self._owner()
        return self.desk.progress(owner, fixture_id)

    def research_cancel(self, fixture_id) -> bool:
        _, owner = self._owner()
        return self.desk.cancel(owner, fixture_id)

    def research_view(self, fixture_id) -> dict | None:
        """The current findings for the match (latest sealed run of this owner), with the
        structured discussion on its current anchor when there is one."""
        p, owner = self._owner()
        return self._with_discussion(p, owner, fixture_id)

    def _with_discussion(self, p, owner, fixture_id) -> dict | None:
        v = self._research_view(owner, fixture_id)
        if v and v.get("available") and self.judge is not None:
            try:
                d = self.judge.view(p, owner, v["run_id"])
            except Exception:  # noqa: BLE001 - discussion unavailable: findings still shown
                d = None
            v = {**v, "discussion": d, "agreed": bool(d and d.get("agreed_current"))}
        return v

    def research_decide(self, run_id: str, seq: int, decision: str) -> str:
        _, owner = self._owner()
        return self.desk.decide(owner, run_id, seq, decision)

    def research_agree(self, run_id: str) -> bool:
        """The owner's agreement with the discussed scenario (persisted round)."""
        p, owner = self._owner()
        self.judge.agree(p, owner, run_id)
        return True

    def research_challenge(self, run_id: str, text: str, *, target=None, confirmed: bool,
                           kind: str | None = None, source: str | None = None) -> str:  # fmt: skip
        """The owner's challenge and Lucy's paid, independent assessment (confirmed)."""
        p, owner = self._owner()
        try:
            remaining = self.usage()["remaining_usd"]
        except Exception:  # noqa: BLE001 - the ledger reservation still decides
            remaining = None
        return self.judge.challenge(p, owner, run_id, text, target=target, confirmed=confirmed,
                                    remaining_usd=remaining, kind=kind, source=source)  # fmt: skip

    def research_challenge_status(self, run_id: str) -> dict | None:
        _, owner = self._owner()
        return self.judge.status(owner, run_id)

    # ------------------------------------------------------------------ usage
    def usage(self) -> dict:
        _, owner = self._owner()
        u = usage_summary(self.runtime, owner=owner)
        ceiling = Decimal(str(u.get("ceiling_usd") or self.runtime.config.monthly_ceiling_usd))
        committed = Decimal(str(u.get("committed_usd") or 0))
        open_res = Decimal(
            str((u.get("open_lookup_reservations") or {}).get("usd") or 0)
        ) + Decimal(str((u.get("open_investigation_reservations") or {}).get("usd") or 0))
        settled = Decimal(str(u.get("buffered_cap_relevant_usd") or 0))
        return {
            "ceiling_usd": ceiling,
            "used_usd": committed,  # settled plus open reservations (cap-relevant)
            "settled_usd": settled,
            "reserved_usd": open_res,
            "estimated_usd": Decimal(str(u.get("settled_estimated_all_usd") or 0)),
            "remaining_usd": max(Decimal(0), ceiling - committed),
            "month_start": u.get("month_start"),
        }

    def allowance(self) -> dict:
        """Whether another paid turn can be authorised under the monthly ceiling.

        ``state`` is ``ok``, ``exhausted`` (nothing left this month) or ``insufficient``
        (something left, but less than one turn's reservation). Display and the composer
        follow it; the ledger's own reservation check stays the control."""
        _, needed = pricing.reservation_amounts(TURN_RESERVATION)
        try:
            remaining = self.usage()["remaining_usd"]
        except LucyRefused:
            raise
        except Exception:  # noqa: BLE001 - unknown: let the ledger decide per turn
            return {"state": "ok", "remaining_usd": None, "needed_usd": needed, "message": ""}
        if remaining < Decimal("0.005"):  # nothing left to the cent
            state, msg = "exhausted", ALLOWANCE_EXHAUSTED
        elif remaining < needed:
            state = "insufficient"
            msg = ALLOWANCE_INSUFFICIENT.format(remaining=remaining, needed=needed)
        else:
            state, msg = "ok", ""
        return {"state": state, "remaining_usd": remaining, "needed_usd": needed, "message": msg}


ALLOWANCE_EXHAUSTED = (
    "This month's AI allowance has been used up, so Lucy can't reply until it resets next "
    "month. Your conversations, football data and ratings are still available."
)
ALLOWANCE_INSUFFICIENT = (
    "The AI allowance left this month (US${remaining:.2f}) is less than one reply can need "
    "(up to US${needed:.2f}), so Lucy can't reply for now. Your conversations, football data "
    "and ratings are still available."
)

__all__ = [
    "ALLOWANCE_EXHAUSTED",
    "ALLOWANCE_INSUFFICIENT",
    "LucyRefused",
    "LucyService",
    "StaleContext",
]
