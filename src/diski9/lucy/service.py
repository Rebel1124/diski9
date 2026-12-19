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

import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from diski9.backend.auth.permissions import Forbidden, NotAuthenticated, require_feature
from diski9.research_providers import pricing
from diski9.research_service.investigate import usage_summary
from diski9.research_service.settings import TrustedOwner

from . import cards, confirm, current, unsaved
from .assistant import LUCY, Assistant
from .challenges import DraftCollector, rejected_in
from .context import ContextError, MatchContext, resolve_context
from .engine import TURN_RESERVATION, TurnResult, owner_message, run_turn
from .model import is_offline
from .owner_scenario import ScenarioCollector
from .research import ResearchDesk
from .sessions import Session, SessionStore, Turn
from .unsaved import exchange, record_outcome
from .view_proposal import WORDS as YV_WORDS
from .view_proposal import YourViewCollector

_log = logging.getLogger(__name__)


class LucyRefused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class StaleContext(Exception):
    """A request to change the match in context that is older than one already applied
    (a delayed or out-of-order response); it changes nothing."""


def scenario_base(view: dict | None) -> dict | None:
    """Option B: the owner's scenario starts from Lucy's CURRENT assessment. With an
    accepted reassessment, the research view is given her accepted values (one effect per
    area and team) and their finals, so the scenario's own exactness check and its
    replace/add semantics work on her current numbers; otherwise the research as it is."""
    a = (view or {}).get("assessment") or {}
    if not view or a.get("kind") != "accepted" or not a.get("finals"):
        return view
    factors = [{"category": k, "side": s, "value": v}
               for k, sides in (a.get("values") or {}).items() for s, v in sides.items()
               if Decimal(str(v)) != 0]  # fmt: skip
    return {
        **view,
        "factors": factors,
        "finals": a["finals"],
        "scenario_basis": "her current assessment, with your accepted reassessments",
    }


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
    # CP9.7 Stage 2c: Your View proposals (``app.lucy_proposal_desk.YourViewDesk``), built by
    # the server where the competition database exists; ``None`` leaves the tool out
    your_view: object = None
    # CP9.7 owner correction 1: the Match Reference's stored market figures (read-only)
    market_reference: Callable[[int], dict] | None = None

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
        # R5: the screen this turn was asked from; an automatic reassessment only starts
        # if it is still the screen once the reply is saved
        started_on = dict(bound) if bound is not None else self.binding(s)
        fid = s.active
        mark = s.thread(fid).mark()  # S6-R: new turns by count added, not window position
        tools = None
        if self.owner_tools_factory is not None:
            try:
                tools = self.owner_tools_factory(p)
            except Exception:  # noqa: BLE001 - refused or unavailable: tools left out
                tools = None
        drafts = DraftCollector(lambda fid: self._with_discussion(p, owner, fid),
                                rejected=rejected_in(s)) \
            if self.judge is not None and self.sessions.history is not None else None  # fmt: skip
        scenarios = ScenarioCollector(lambda fid: self._with_discussion(p, owner, fid),
                                      self._names)  # fmt: skip
        yv_req = YourViewCollector(lambda fid: self._with_discussion(p, owner, fid)) \
            if self.your_view is not None else None  # fmt: skip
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
            drafts=drafts,
            scenarios=scenarios,
            fact_check=self._fact_check_tool(owner),
            your_view=yv_req,
            market=self.market_reference,
            history=self.sessions.history,  # K4: research-week recall (read only)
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
        new_turns: list = []
        seqs: list[int] = []
        try:  # the week's history (no-op without a store); a failure never loses the reply
            new_turns = thread.since(mark)
            seqs = self.sessions.persist(s, fid, new_turns)
        except Exception:  # noqa: BLE001
            _log.warning("lucy: weekly history not saved for this turn", exc_info=True)
        if self.sessions.persistent and fid is not None and result.lookup_id:
            result.saved = record_outcome(result, fid, new_turns, seqs)
            if result.saved is False:  # S6-R: shown from memory with a notice, never lost
                held = new_turns or exchange(text, result, self.runtime.clock())
                self.sessions.hold_unsaved(s, fid, result.lookup_id, held)
                with s.lock:  # shown once, from the held copy (as after a reload)
                    thread.turns = [t for t in thread.turns
                                    if not any(t is h for h in held)]  # fmt: skip
        gen = bound.get("g") if bound else None
        if scenarios.args and result.status == "completed" \
                and self.keep_scenario(scenarios.args, fid, generation=gen):  # fmt: skip
            result.scenario = dict(scenarios.args)  # the screen redraws the reference
        if yv_req is not None and yv_req.args and result.status == "completed" and seqs:
            # CP9.7 Stage 2c: the proposal card under Lucy's reply (built here, read-only)
            result.your_view = dict(yv_req.args)
            try:
                self.propose_your_view(yv_req.args, fid, reply_seq=seqs[-1])
            except Exception:  # noqa: BLE001 - no card; the reply stands
                _log.warning("lucy: Your View proposal not prepared", exc_info=True)
        if drafts is not None and (drafts.draft or drafts.retry) \
                and result.status == "completed" and seqs:  # fmt: skip
            # R5: the owner asked; start the reassessment now Lucy's reply is saved
            try:
                tok = cards.action_token(self._with_discussion(p, owner, fid),
                                         user_id=p.user_id, fixture_id=fid,
                                         reply_seq=seqs[-1], draft=drafts.draft,
                                         retry=drafts.retry)  # fmt: skip
            except Exception:  # noqa: BLE001 - nothing started; the reply stands
                _log.warning("lucy: automatic reassessment not prepared", exc_info=True)
                tok = None
            if tok:
                self.run_action(tok, bound=started_on)
        return s, result

    # ---------------------------------------------- R5 automatic reassessment
    def run_action(self, token: str, *, bound: dict | None) -> dict:
        """Run an automatic action through exactly the confirmation path (verification,
        context binding, conversation guard with the newest-reply check, atomic argument
        recording, single-use ledger identifier, in-flight lock, reservation before
        dispatch). When it could not start, Lucy says so in the conversation."""
        res = self.confirm_card(token, bound=bound)
        words = cards.NOT_STARTED.get(res.get("outcome"))
        if words:
            try:
                p, owner = self._owner()
                c = confirm.verify(token, user_id=p.user_id, now=0)
                self._post_notice(c["f"], words)
            except Exception:  # noqa: BLE001 - the outcome is still returned
                _log.warning("lucy: reassessment notice not posted", exc_info=True)
        return res

    # ------------------------------------------------- S6-R unsaved exchanges
    def recover_unsaved(self, token) -> str:
        """A charged exchange the worker could not save, sealed by the worker
        (``lucy.unsaved``): save it once, without any provider call, or hold it in this
        process's memory with a notice. Returns ``saved`` (saved now), ``already`` (its
        lookup is already saved: a repeated delivery), ``held`` (still unsaved, shown from
        memory) or ``refused`` (not a valid exchange for the signed-in owner)."""
        from dataclasses import replace as _replace

        from .engine import lookup_mark
        from .web import owner_identity

        p, _ = self._owner()
        try:
            x = unsaved.unseal(token, user_id=owner_identity(p.user_id))
        except (ValueError, TypeError):
            _log.warning("lucy: an unsaved exchange was refused (not valid for this owner)")
            return "refused"
        except Exception:  # noqa: BLE001 - no secret: nothing can be verified
            _log.warning("lucy: an unsaved exchange could not be verified", exc_info=True)
            return "refused"
        fid, lookup = int(x["f"]), x["l"]
        now = self.runtime.clock()
        turns = [Turn(r, t, now, tuple(str(c) for c in (ck or ())), st or "ok")
                 for r, t, ck, st in x["t"]]  # fmt: skip
        turns[0] = _replace(turns[0], checked=(lookup_mark(lookup),))  # its lookup, exactly
        s = self.open()
        hist = self.sessions.history
        seqs = False
        if hist is not None:
            try:
                seqs = hist.bind(s.user_id, self.assistant.key).append_once(
                    fid, turns, lookup_mark(lookup)
                )
            except Exception:  # noqa: BLE001 - held in memory instead; never lost
                _log.warning("lucy: an unsaved exchange could not be saved on recovery",
                             exc_info=True)  # fmt: skip
                seqs = False
        if seqs is None:
            self.sessions.release_unsaved(s, fid, lookup)
            _log.info("lucy exchange already saved (repeated delivery) lookup=%s", lookup)
            return "already"
        if seqs:  # all of it, or the rest of a partly saved exchange
            self.sessions.release_unsaved(s, fid, lookup)
            _log.info("lucy exchange saved on recovery lookup=%s seqs=%s", lookup, seqs)
            return "saved"
        self.sessions.hold_unsaved(s, fid, lookup, turns)
        return "held"

    def unsaved_for(self, s: Session, fixture_id) -> list[list]:
        """The charged exchanges of this match held in memory (oldest first)."""
        if fixture_id is None:
            return []
        with s.lock:
            return [list(v) for v in s.unsaved.get(int(fixture_id), {}).values()]

    def _post_notice(self, fid, text: str) -> None:
        s = self.open()
        turn = Turn("notice", text, self.runtime.clock(), status="refused")
        with s.lock:
            s.thread(fid).add(turn)
        self.sessions.persist(s, fid, [turn])

    # ---------------------------------------------------------- Stage 3 cards
    def _offer(self, p, owner, s, fid, seq, make) -> None:
        try:
            tok = make(self._with_discussion(p, owner, fid))
        except Exception:  # noqa: BLE001 - no card; the conversation goes on
            _log.warning("lucy: confirmation card not offered", exc_info=True)
            return
        with s.lock:
            s.cards.setdefault((fid, seq), []).append(tok)

    def accept_card(self, token: str, fixture_id, *, bound: dict | None = None) -> bool:
        """An action minted by the Lucy worker (LiveKit path) for this owner, verified
        here. R5: a challenge or retry is started at once through the confirmation path
        (``bound``: the screen the reply arrived on); anything else is kept for display."""
        p, _ = self._owner()
        try:
            c = confirm.verify(token, user_id=p.user_id)
        except confirm.TokenInvalid:
            return False
        if fixture_id is not None and c["f"] != fixture_id:
            return False
        if c["act"] in ("challenge", "retry") and not c.get("sp"):
            self.run_action(token, bound=bound)  # typed: started at once (R5, accepted)
            return True
        # CP9.8 B2: a reassessment drafted from a SPOKEN request is never started by the
        # server - it is kept as a card the owner confirms with a click (temporary safeguard
        # until Stage D's authenticated verbal confirmation)
        s = self.open()
        with s.lock:
            lst = s.cards.setdefault((c["f"], c["seq"]), [])
            if token not in lst:
                lst.append(token)
        return True

    def cards_for(self, session: Session, fixture_id) -> dict:
        """``seq -> [(claims, words, state), ...]`` for rendering this match's cards."""
        p, owner = self._owner()
        out: dict = {}
        items = [(k[1], t) for k, v in list(session.cards.items()) if k[0] == fixture_id
                 for t in v]  # fmt: skip
        if not items:
            return out
        try:
            ctx = resolve_context(self.store, fixture_id)
            home, away = ctx.home, ctx.away
        except ContextError:
            home, away = "Home", "Away"
        view = self._with_discussion(p, owner, fixture_id)
        latest = None
        h = self.sessions.history
        if h is not None:
            try:
                latest = h.bind(p.user_id, self.assistant.key).latest_reply_seq(fixture_id) or 0
            except Exception:  # noqa: BLE001 - confirmation still re-checks
                latest = None
        for seq, tok in items:
            try:
                c = confirm.verify(tok, user_id=p.user_id, now=0)  # expiry shown, not hidden
            except confirm.TokenInvalid:
                continue
            words = cards.describe(c, home=home, away=away, view=view)
            state = session.card_state.get(c["n"])
            if state is None and c["act"] == "research":  # CP9.8 Stage D
                state = self._research_offer_state(owner, c)
            elif state is None:  # never show a button that can no longer act
                state = cards.current_state(c, view, latest)
            out.setdefault(seq, []).append((tok, c, words, state))
        return out

    def _research_offer_state(self, owner, c: dict) -> str | None:
        try:
            latest = self.desk.latest_sealed(owner, c["f"])
            if (latest.id if latest is not None else None) != c.get("run"):
                return "stale"
            if (self.desk.progress(owner, c["f"]) or {}).get("status") == "running":
                return "already_running"
        except Exception:  # noqa: BLE001 - confirmation still re-checks
            return None
        return None

    def confirm_card(self, token: str, *, bound: dict | None, via: str = "screen") -> dict:
        """Run one confirmed card, in the agreed order (plan §4A C and G):

        1. verify the token (signature, owner, expiry, draft hash; no write);
        2. refuse a stale screen (another match or generation: Stage 1);
        3. under the conversation guard (the writer lock every conversation append takes,
           with the originating reply checked to be the newest): append, or return, the
           bound round, or set the decision once;
        4. only the request that created the argument (or won an authorised retry)
           reserves and dispatches Lucy's paid assessment; returned, stale and losing
           requests stop before any reservation.
        Returns ``{"outcome", "message"}``."""
        from .history import StaleReply

        p, owner = self._owner()
        s = self.open()

        def done(key, **kw):
            msg = cards.OUTCOMES.get(key) or cards.STALE
            return {"outcome": key, "message": msg.format(**kw) if kw else msg}

        try:
            c = confirm.verify(token, user_id=p.user_id)
        except confirm.TokenInvalid as exc:
            return done("stale" if exc.reason == "expired" else "invalid")
        if c["act"] == "your_view":  # only the Your View card applies its own approval
            return done("invalid")
        if bound is None or not self.is_current(bound) or bound.get("f") != c["f"]:
            return done("context_changed")
        _log.info("lucy: card confirmation act=%s via=%s", c["act"], via)  # no content
        if via == "voice" and not (
            c["act"] == "research" or (c["act"] in ("challenge", "retry") and c.get("sp"))
        ):
            return done("invalid")  # only the two approved actions have a spoken route
        if c["act"] == "research":  # CP9.8 Stage D: a full-research offer
            return self._confirm_research(p, owner, s, c, via, done)
        used = s.card_state.get(c["n"])
        if used == "cancelled":  # Stage D (E1): withdrawn by the owner, never revived
            return done("offer_cancelled")
        if used is not None and used != "dismissed":  # this confirmation was already used
            return done({"challenge": "challenge_returned", "retry": "retry_answered",
                         "agree": "agree_returned"}.get(c["act"], "decided_already"))  # fmt: skip
        h = self.sessions.history
        if h is None or self.judge is None:
            return done("unavailable")
        if c["act"] in ("challenge", "retry") and c.get("sp"):
            # CP9.8 Stage D: a spoken reassessment card is claimed once, durably, by either
            # its confirmation or its cancellation (whichever comes first; the other learns
            # which). A typed card keeps the accepted behaviour unchanged.
            claim = self._claim_offer(p, c, cards.REASSESS_CONFIRMED.get(
                via, cards.REASSESS_CONFIRMED["screen"]))  # fmt: skip
            if claim != "claimed":
                if claim == "offer_cancelled":
                    with s.lock:
                        s.card_state[c["n"]] = "cancelled"
                if claim == "research_used":  # confirmed first elsewhere: the accepted
                    claim = {"challenge": "challenge_returned",  # WP-C outcome codes
                             "retry": "retry_answered"}[c["act"]]  # fmt: skip
                return done(claim)
        conv = h.bind(p.user_id, self.assistant.key)
        names = self._names(c["f"])
        try:
            with conv.guard(c["f"], c["seq"]):
                if c["act"] == "challenge":
                    r = self.judge.record_argument(p, owner, c, home=names[0], away=names[1])
                elif c["act"] == "retry":
                    r = self.judge.pending_argument(p, owner, c)
                elif c["act"] == "agree":
                    r = self.judge.agree_bound(p, owner, c)
                else:
                    from .research import RevisionSuperseded

                    try:
                        self.desk.decide(owner, c["run"], c["rev"], c["dec"])
                        r = {"outcome": c["dec"]}
                    except RevisionSuperseded:
                        r = {"outcome": "superseded"}
                    except Exception:  # noqa: BLE001 - set once: already decided
                        r = {"outcome": "decided_already"}
        except StaleReply:
            return done("stale")
        oc = r["outcome"]
        if c["act"] == "agree" and oc == "created":
            oc = "agreed"  # what the card says once used (a reassessment says "created")
        with s.lock:
            s.card_state[c["n"]] = oc
        if c["act"] == "agree":
            return done({"returned": "agree_returned"}.get(oc, oc))
        if c["act"] == "decide":
            return done(oc)
        if oc not in ("created", "pending"):
            return done({"returned": "challenge_returned", "answered": "retry_answered"}
                        .get(oc, oc))  # fmt: skip
        try:
            remaining = self.usage()["remaining_usd"]
        except Exception:  # noqa: BLE001 - the ledger reservation still decides
            remaining = None
        fid = c["f"]
        started = self.judge.start_assessment(
            p, owner, run_id=c["run"], thread_id=r["thread_id"], argument_id=r["argument_id"],
            lookup_id=confirm.lookup_id(c["n"]), remaining_usd=remaining,
            on_done=lambda res: self._post_result(p, owner, s, fid, res))  # fmt: skip
        if started == "insufficient_allowance":
            from .collaboration import assessment_reserved_usd

            self._post_result(p, owner, s, fid, {"outcome": "refused",
                                                 "reason": "insufficient_allowance"})  # fmt: skip
            return done("insufficient_allowance", needed=assessment_reserved_usd())
        if started != "started":
            return done("busy")
        return done("challenge_started" if c["act"] == "challenge" else "retry_started")

    # ---------------------------------------------------- CP9.8 Stage D
    def _confirm_research(self, p, owner, s, c: dict, via: str, done) -> dict:
        """A full-research offer, confirmed on screen or by a relayed spoken confirmation:
        the offer's research state must be unchanged, nothing may be running, and the offer
        is claimed exactly once in the conversation history (durable: other tabs,
        processes, restarts and replays meet the claim) before the existing research
        execution path starts, with its existing reservation and the exclusive gate."""
        from .history import week_start

        fid, n = c["f"], c["n"]
        used = s.card_state.get(n)
        if used == "cancelled":
            return done("offer_cancelled")
        if used is not None and used != "dismissed":
            return done("research_used")
        issued = datetime.fromtimestamp(int(c["exp"]) - confirm.TTL_S, UTC)
        if issued < week_start(self.runtime.clock()):
            return done("stale")  # offered last research week: its claim is not visible
        latest = self.desk.latest_sealed(owner, fid)
        if (latest.id if latest is not None else None) != c.get("run"):
            return done("stale")  # research changed since it was offered
        if (self.desk.progress(owner, fid) or {}).get("status") == "running":
            return done("already_running")
        try:
            remaining = self.usage()["remaining_usd"]
        except Exception:  # noqa: BLE001 - the ledger reservation still decides
            remaining = None
        from .research import reserved_usd

        short = {"outcome": "insufficient_allowance",
                 "message": cards.RESEARCH_SHORT.format(needed=reserved_usd())}  # fmt: skip
        if remaining is not None and Decimal(str(remaining)) < reserved_usd():
            return short
        h = self.sessions.history
        if h is None:
            return done("unavailable")
        claim = self._claim_offer(p, c, cards.RESEARCH_CONFIRMED.get(
            via, cards.RESEARCH_CONFIRMED["screen"]))  # fmt: skip
        if claim != "claimed":
            if claim in ("offer_cancelled", "research_used"):
                with s.lock:
                    s.card_state[n] = "cancelled" if claim == "offer_cancelled" else claim
            return done(claim if claim != "unavailable" else "unavailable")
        with s.lock:
            s.card_state[n] = "research_started"
        try:
            started = self.desk.start(owner, fid, confirmed=True, remaining_usd=remaining,
                                      exclusive=True,
                                      on_done=lambda oc: self._action_event(s, "research",
                                                                            fid, oc))  # fmt: skip
        except Exception:  # noqa: BLE001 - claimed, not started: never retried by itself
            _log.warning("lucy: confirmed research could not be started", exc_info=True)
            started = "failed"
        if started == "started":
            return done("research_started")
        with s.lock:
            s.card_state[n] = "research_used"  # claimed: a refusal never reopens it
        if started == "insufficient_allowance":
            return short
        if started == "already_running":
            return done("already_running")
        return done("research_refused", why="it couldn't be started")

    @staticmethod
    def offer_mark(c: dict) -> str:
        """The durable single-use identity of a voice-eligible offer."""
        if c["act"] == "research":
            return f"lucy:research_offer:{c['n']}"
        return f"lucy:offer:{c['n']}"

    def _claim_offer(self, p, c: dict, text: str, *, cancelled: bool = False) -> str:
        """Claim the offer once in the conversation history (one transaction under the
        thread's writer lock). Returns ``claimed``, or what already claimed it:
        ``offer_cancelled`` or ``research_used`` (confirmed; for a reassessment the
        caller reports it as used), or ``unavailable`` (nothing recorded; nothing runs)."""
        from .history import INFO_MARK
        from .sessions import Turn

        h = self.sessions.history
        if h is None:
            return "unavailable"
        mark = self.offer_mark(c)
        marks = (INFO_MARK, mark) + (("lucy:offer_cancelled",) if cancelled else ())
        conv = h.bind(p.user_id, self.assistant.key)
        try:
            seq = conv.claim_once(c["f"], Turn("notice", text, self.runtime.clock(),
                                               checked=marks), mark)  # fmt: skip
            if seq is not None:
                return "claimed"
            prior = conv.claimed(c["f"], mark) or []
        except Exception:  # noqa: BLE001 - not claimed: nothing starts or is cancelled
            _log.warning("lucy: an offer could not be claimed", exc_info=True)
            return "unavailable"
        return "offer_cancelled" if "lucy:offer_cancelled" in prior else "research_used"

    def _cancel_offer(self, p, s: Session, c: dict, bound: dict | None) -> dict:
        """CP9.8 Stage D (E1): a spoken "cancel research|reassessment" withdraws exactly
        this pending, unexecuted offer - for voice and for the screen - by claiming it as
        cancelled. If it was already confirmed (or cancelled), nothing changes and the
        owner is told so. A running action is never cancelled here."""
        if bound is None or not self.is_current(bound) or bound.get("f") != c["f"]:
            return {"outcome": "context_changed", "message": cards.OUTCOMES["context_changed"]}
        claim = self._claim_offer(p, c, cards.OFFER_CANCELLED, cancelled=True)
        if claim == "claimed":
            with s.lock:
                s.card_state[c["n"]] = "cancelled"
            _log.info("lucy: offer cancelled act=%s via=voice", c["act"])
            return {"outcome": "cancelled", "message": cards.OFFER_CANCELLED}
        if claim == "offer_cancelled":
            return {"outcome": "already_cancelled", "message": cards.OFFER_CANCELLED}
        if claim == "unavailable":
            return {"outcome": "unavailable", "message": cards.OUTCOMES["unavailable"]}
        return {"outcome": "already_confirmed", "message": cards.OUTCOMES["offer_used"]}

    def confirm_verbal(self, nonce: str, grant: str, *, bound: dict | None) -> dict:
        """A spoken confirmation relayed by the owner's page. The page carries only the
        offer's nonce and the worker's signed grant; everything is checked here: the grant
        (signature, owner, freshness, offer version), that it comes from the owner's
        current Talk room, and that the offer is one this session holds for the bound
        screen. Then the same confirmation path as a click runs."""
        from . import verbal

        p, _ = self._owner()
        s = self.open()
        refused = {"outcome": "relay_refused", "message": cards.OUTCOMES["invalid"]}
        try:
            g = verbal.verify_grant(grant, user_id=p.user_id)
        except verbal.GrantInvalid as exc:
            _log.info("lucy: spoken confirmation refused (%s)", exc.reason)
            return refused
        if g["n"] != nonce or not s.talk_room or g["r"] != s.talk_room:
            _log.info("lucy: spoken confirmation refused (not the current offer or room)")
            return refused
        acts = ("research",) if g["k"] == "research" else ("challenge", "retry")
        token = None
        with s.lock:
            pool = [t for v in s.cards.values() for t in v]
        for t in pool:
            try:
                c = confirm.verify(t, user_id=p.user_id, now=0)
            except confirm.TokenInvalid:
                continue
            if c["n"] == nonce and c["act"] in acts and (c["act"] == "research" or c.get("sp")):
                token = t  # only a research offer or a SPOKEN reassessment card
                break
        if token is None or verbal.offer_version(token) != g["o"]:
            return {"outcome": "stale", "message": cards.STALE}
        if g["a"] == "cancel":
            return self._cancel_offer(p, s, confirm.verify(token, user_id=p.user_id, now=0),
                                      bound)  # fmt: skip
        return self.confirm_card(token, bound=bound, via="voice")

    def _action_event(self, s: Session, kind: str, fid, outcome: str) -> None:
        """A paid action's outcome for Talk's spoken announcement (codes only)."""
        try:
            home, away = self._names(fid)
            label = f"{home} v {away}"
        except Exception:  # noqa: BLE001 - announced without the names
            label = "your match"
        with s.lock:
            s.action_seq += 1
            s.action_events = [*s.action_events, {
                "id": f"{s.session_id[:8]}-{s.action_seq}", "seq": s.action_seq,
                "kind": kind, "fixture_id": int(fid), "label": label,
                "outcome": str(outcome)[:40]}][-50:]  # fmt: skip

    def action_events_since(self, cursor) -> tuple[list[dict], int]:
        """New completion events after ``cursor`` (the page forwards them to Talk)."""
        s = self.open()
        try:
            c = int(cursor or 0)
        except (TypeError, ValueError):
            c = 0
        with s.lock:
            new = [dict(e) for e in s.action_events if e["seq"] > c]
            return new, s.action_seq

    def _names(self, fid) -> tuple[str, str]:
        try:
            ctx = resolve_context(self.store, fid)
            return ctx.home, ctx.away
        except ContextError:
            return "the home side", "the away side"

    def _post_result(self, p, owner, s, fid, result: dict) -> None:
        """Lucy's assessment (or why it didn't complete) as a conversation turn, with the
        follow-up cards under it. Never a silent retry."""
        home, away = self._names(fid)
        role, text, status = cards.result_turn(result, home=home, away=away)
        if not role:
            return
        self._action_event(
            s,
            "reassessment",
            fid,
            "completed"
            if role == "lucy"
            else (
                "refused"
                if result.get("outcome") == "refused"
                else ("rejected" if "didn't pass the research checks" in text else "failed")
            ),
        )
        # R-4C-2: a rejection's class and codes go with the notice (stored in its
        # ``checked`` list, never shown and never sent to the model)
        from .collaboration import diagnostic_marks

        turn = Turn(role, text, self.runtime.clock(), diagnostic_marks(result), status=status)
        with s.lock:
            s.thread(fid).add(turn)
        seqs = self.sessions.persist(s, fid, [turn])
        if not seqs:
            return
        # Option B: Lucy's accepted assessment stays the selected view; an unaccepted
        # reassessment is never selected implicitly (it is one click away, labelled)
        view = self._with_discussion(p, owner, fid)
        for tok in cards.follow_up_tokens(view, result, user_id=p.user_id, fixture_id=fid,
                                          reply_seq=seqs[-1]):  # fmt: skip
            with s.lock:
                s.cards.setdefault((fid, seqs[-1]), []).append(tok)

    def panel_tokens(self, fixture_id) -> dict:
        """Bound tokens for the actions the findings panel offers (a pending revision's
        Approve / Decline, agreement with the discussed view), minted now and tied to the
        newest Lucy-side turn, so they go through the same confirmation path as cards.
        Empty where confirmations are unavailable."""
        p, owner = self._owner()
        h = self.sessions.history
        if h is None or self.judge is None or fixture_id is None:
            return {}
        try:
            seq = h.bind(p.user_id, self.assistant.key).latest_reply_seq(fixture_id) or 0
            v = self._with_discussion(p, owner, fixture_id)
        except Exception:  # noqa: BLE001 - no actions offered
            return {}
        if not v or not v.get("available"):
            return {}
        common = {"user_id": p.user_id, "fixture_id": fixture_id, "reply_seq": seq,
                  "run_id": v["run_id"]}  # fmt: skip
        out: dict = {"decide": {}, "agree": None}
        for r in v.get("revisions") or ():
            if not r.get("decision"):
                # Option B (D-4): a revision Lucy proposed in conversation is superseded by
                # her current assessment: decline only (the server refuses approval too)
                kinds = ("declined",) if r.get("proposed_by") == "assistant" else (
                    "approved", "declined")  # fmt: skip
                out["decide"][r["seq"]] = {
                    d: confirm.mint(act="decide", revision=int(r["seq"]), decision=d, **common)
                    for d in kinds
                }
        # the same scope-bound acceptance the conversation card offers
        out["agree"] = cards.acceptance_token(v, user_id=p.user_id, fixture_id=fixture_id,
                                              reply_seq=seq)  # fmt: skip
        return out

    def assessing(self, fixture_id) -> bool:
        """Whether Lucy's reassessment for this match's research is still running."""
        try:
            v = self.research_view(fixture_id)
        except LucyRefused:
            return False
        if not v or not v.get("available") or self.judge is None:
            return False
        js = self.judge.status(self._owner()[1], v["run_id"])
        return bool(js and js.get("running"))

    # the Match Reference's selected view (plan §4A B): per match, shared by the
    # workspace and the floating assistant; switching is local and free
    def view_choice(self, fixture_id) -> str:
        s = self.open()
        return s.view_choice.get(fixture_id, "research")

    def choose_view(self, fixture_id, choice: str) -> None:
        s = self.open()
        with s.lock:
            s.view_choice[fixture_id] = choice

    def dismiss_card(self, token: str) -> None:
        p, _ = self._owner()
        try:
            c = confirm.verify(token, user_id=p.user_id, now=0)
        except confirm.TokenInvalid:
            return
        s = self.open()
        with s.lock:
            s.card_state.setdefault(c["n"], "dismissed")

    # ------------------------------------------------- CP9.7 Stage 2c Your View
    def propose_your_view(self, args: dict, fixture_id, *, reply_seq: int,
                          selected=None, acks=None) -> dict | None:  # fmt: skip
        """Build (or rebuild) the Your View proposal card under Lucy's reply ``reply_seq``.
        Read-only: nothing is saved until the owner applies it."""
        if self.your_view is None or fixture_id is None:
            return None
        p, owner = self._owner()
        card = self.your_view.propose(p, owner, self.desk, self.judge, int(fixture_id), args,
                                      reply_seq=reply_seq, selected=selected,
                                      acks=acks)  # fmt: skip
        s = self.open()
        with s.lock:
            s.your_view_cards[(int(fixture_id), int(reply_seq))] = card
        return card

    def your_view_cards_for(self, session: Session, fixture_id) -> dict:
        """``seq -> card`` for this match (the newest proposal is the one that can apply)."""
        return {k[1]: c for k, c in list(session.your_view_cards.items()) if k[0] == fixture_id}

    def reselect_your_view(self, fixture_id, reply_seq: int, selected, acks) -> dict | None:
        """The owner ticked or unticked a row or an acknowledgement: the preview and its
        confirmation are rebuilt on the server (the previous confirmation is superseded)."""
        s = self.open()
        card = s.your_view_cards.get((int(fixture_id), int(reply_seq)))
        if card is None or card.get("outcome") is not None:
            return card
        return self.propose_your_view(card["args"], fixture_id, reply_seq=reply_seq,
                                      selected=selected, acks=acks)  # fmt: skip

    def your_view_selection(self, fixture_id, reply_seq: int) -> tuple | None:
        """CP9.7 Stage 4C (R-4C-6): the card's current ticked rows and acknowledgements as
        ``(rows, acks)`` sets of the checklist values, or None when the card is gone or
        settled. The page compares with it so a redraw that merely re-mounts the card
        (the same values) changes nothing."""
        card = self.open().your_view_cards.get((int(fixture_id), int(reply_seq)))
        if card is None or card.get("outcome") is not None or not card.get("proposal"):
            return None
        p = card["proposal"]
        rows = {f"{r['key']}|{r['side']}" for r in p.get("rows") or () if r.get("selected")}
        needs = [k for k, v in (p.get("needs") or {}).items() if v]
        acks = {k for k in needs if (p.get("acks") or {}).get(k)}
        return rows, acks

    def saved_your_view(self, fixture_id):
        """The owner's saved Your View for the match's live context (read-only, the
        same service the Match Lab saves through), or None where Your View is not
        available here (no competition database)."""
        desk = self.your_view
        if desk is None or fixture_id is None:
            return None
        p, _ = self._owner()
        live = desk.live(int(fixture_id))
        if live is None:
            return None
        from diski9.backend.services import your_view as yv

        return (desk.view_reader or yv.get_your_view)(desk.engine, p, live.context)

    def apply_your_view(self, fixture_id, reply_seq: int, *, bound: dict | None) -> dict:
        """The owner pressed Apply: the desk applies exactly the approved proposal or says
        why nothing was saved. Only the authenticated owner's click reaches this."""
        p, owner = self._owner()
        s = self.open()
        card = s.your_view_cards.get((int(fixture_id), int(reply_seq)))
        if card is None or not card.get("token") or self.your_view is None:
            return {"outcome": "invalid", "message": YV_WORDS["invalid"]}
        if bound is None or not self.is_current(bound) or bound.get("f") != int(fixture_id):
            return {"outcome": "context_changed", "message": YV_WORDS["context_changed"]}
        # K6 readiness (C4): the correction check and the application run under the match
        # thread's writer lock, so a correction notice is recorded either before (refused
        # here) or after the application completes (the applied decision stands)
        h = self.sessions.history
        held = contextlib.ExitStack()
        try:
            if h is not None:
                held.enter_context(h.bind(p.user_id, self.assistant.key).hold(int(fixture_id)))
        except Exception:  # noqa: BLE001 - the lock can't be taken: never apply
            _log.warning("lucy: conversation lock unavailable for a Your View apply")
            return {"outcome": "unavailable", "message": YV_WORDS["unavailable"]}
        with held:
            return self._apply_your_view_held(p, owner, s, card, fixture_id, reply_seq)

    def _apply_your_view_held(self, p, owner, s, card, fixture_id, reply_seq) -> dict:
        corrected = False if card.get("outcome") is not None else \
            self._corrected_after(p.user_id, int(fixture_id), int(reply_seq))  # fmt: skip
        if corrected is not False:
            # K2/K3 verification (C4): the owner corrected the question this proposal
            # answered (or the record can't be read): it is retired, nothing is saved
            if corrected and card.get("nonce"):
                with contextlib.suppress(Exception):
                    self.your_view.book.retire(p.user_id, fixture_id, card["nonce"])
            key = "corrected" if corrected else "unavailable"
            res = {"outcome": key, "message": YV_WORDS[key]}
            if corrected:
                with s.lock:
                    card["outcome"] = res
            return res
        res = self.your_view.apply(
            p,
            owner,
            self.desk,
            self.judge,
            card["token"],
            shown=(card.get("proposal") or {}).get("comparisons"),
        )
        if res["outcome"] not in ("acknowledge", "unavailable"):  # the card stays open
            with s.lock:
                card["outcome"] = res
        return res

    def _corrected_after(self, user_id: str, fixture_id: int, reply_seq: int) -> bool | None:
        """Whether a correction notice (``voice:corrected``, recorded by the voice controller
        when the owner corrects a question whose reply was published with an actionable
        result) follows reply ``reply_seq`` in this week's thread. ``None``: the thread
        could not be read (Apply refuses: fail closed). No store: no voice notices exist."""
        h = self.sessions.history
        if h is None:
            return False
        from .voice import CORRECTED_MARK

        try:
            rows = h.bind(user_id, self.assistant.key).load_week().get(fixture_id) or ()
        except Exception:  # noqa: BLE001 - unreadable: never apply on an unknown state
            _log.warning("lucy: conversation unreadable for a Your View apply")
            return None
        return any(r.get("role") == "notice" and r.get("seq", 0) > reply_seq
                   and CORRECTED_MARK in (r.get("checked") or ()) for r in rows)  # fmt: skip

    def dismiss_your_view(self, fixture_id, reply_seq: int) -> None:
        """Not now: the proposal is retired; nothing was saved."""
        p, _ = self._owner()
        s = self.open()
        card = s.your_view_cards.get((int(fixture_id), int(reply_seq)))
        if card is None or card.get("outcome") is not None:
            return
        if card.get("nonce") and self.your_view is not None:
            self.your_view.book.retire(p.user_id, fixture_id, card["nonce"])
        with s.lock:
            card["outcome"] = {"outcome": "cancelled", "message": YV_WORDS["cancelled"]}

    # --------------------------------------------------------------- research
    def _research_view(self, owner, fixture_id) -> dict | None:
        run = self.desk.latest_sealed(owner, fixture_id)
        return self.desk.view(owner, run.id) if run is not None else None

    def saved_research_teams(self, fixture_id) -> tuple[str, str] | None:
        """The team names in the newest saved research input for ``fixture_id`` (CP9.6
        enhancement G: a label for a match no longer in the football store). Stored data
        only; no provider call, no charge."""
        _, owner = self._owner()
        run = self.desk.latest_sealed(owner, fixture_id)
        fx = (getattr(run, "research_input", None) or {}).get("fixture") or {}
        home, away = fx.get("home_team"), fx.get("away_team")
        return (str(home), str(away)) if home and away else None

    def research_overview(self, fixture_id) -> dict:
        _, owner = self._owner()
        return self.desk.overview(owner, fixture_id)

    def research_start(self, fixture_id, *, confirmed: bool) -> str:
        _, owner = self._owner()
        try:
            remaining = self.usage()["remaining_usd"]
        except Exception:  # noqa: BLE001 - the ledger reservation still decides
            remaining = None
        s = self.open()
        fid = int(fixture_id)
        return self.desk.start(
            owner,
            fixture_id,
            confirmed=confirmed,
            remaining_usd=remaining,
            on_done=lambda oc: self._action_event(s, "research", fid, oc),
        )

    def research_progress(self, fixture_id) -> dict | None:
        _, owner = self._owner()
        return self.desk.progress(owner, fixture_id)

    def research_cancel(self, fixture_id) -> bool:
        _, owner = self._owner()
        return self.desk.cancel(owner, fixture_id)

    def research_view(self, fixture_id) -> dict | None:
        """The current findings for the match (latest sealed run of this owner), with the
        structured discussion on its current anchor when there is one, and the owner's own
        scenario where one was explored for exactly this research and context (R4; for the
        screen only: never part of what Lucy reads as her research)."""
        p, owner = self._owner()
        v = self._with_discussion(p, owner, fixture_id)
        own = self.owner_scenario(fixture_id, v)
        return {**v, "owner_scenario": own} if (v and own) else v

    def _fact_check_tool(self, owner):
        """R6: the bounded fact-check for this turn (``None`` where unavailable)."""
        from . import fact_tool

        return fact_tool.make(self.runtime, owner)

    # ------------------------------------------------------ R4 owner scenario
    def keep_scenario(self, args: dict | None, fixture_id, *, generation=None) -> dict | None:
        """Recompute (never trust a worker's numbers) and keep the owner's scenario for
        ``fixture_id``, bound to the current research and context generation. Nothing is
        persisted or applied. Returns the record, or ``None`` when it can't be made."""
        if not args or fixture_id is None:
            return None
        from . import owner_scenario as osc

        p, owner = self._owner()
        s = self.open()
        gen = s.ctx_gen if generation is None else generation
        if gen != s.ctx_gen or s.active != fixture_id:
            return None  # made for a match or selection that is no longer on screen
        home, away = self._names(fixture_id)
        view = self._with_discussion(p, owner, fixture_id)
        out = osc.compute(args, scenario_base(view), home=home, away=away)
        if out.record is None:
            return None
        rec = {**out.record, "fixture_id": fixture_id, "generation": gen,
               "accepted_snapshot": ((view or {}).get("assessment") or {}).get(
                   "accepted_snapshot")}  # fmt: skip
        with s.lock:
            s.owner_scenarios[fixture_id] = rec
        return rec

    def owner_scenario(self, fixture_id, view: dict | None) -> dict | None:
        """The kept scenario, only while it still matches the research shown and the
        context generation it was made in."""
        s = self.open()
        rec = s.owner_scenarios.get(fixture_id)
        if not rec or not view or not view.get("available"):
            return None
        if (rec.get("run_id") != view.get("run_id")
                or rec.get("anchor_seq") != (view.get("anchor") or {}).get("seq")
                or rec.get("accepted_snapshot") != (view.get("assessment") or {}).get(
                    "accepted_snapshot")
                or rec.get("generation") != s.ctx_gen):  # fmt: skip
            return None  # made on another research, assessment or screen
        return rec

    def _with_discussion(self, p, owner, fixture_id) -> dict | None:
        v = self._research_view(owner, fixture_id)
        if v and v.get("available") and self.judge is not None:
            try:
                d = self.judge.view(p, owner, v["run_id"])
            except Exception:  # noqa: BLE001 - discussion unavailable: findings still shown
                d = None
            v = {**v, "discussion": d, "agreed": bool(d and d.get("agreed_current"))}
        if v and v.get("available"):
            v = {**v, **self._assessment(owner, v), "earlier_acceptances": []}
            if self.judge is not None:
                try:  # 4A: accepted reassessments left behind by a newer anchor
                    runs = self.desk.sealed_run_ids(owner, fixture_id)
                    v["earlier_acceptances"] = self.judge.earlier_acceptances(
                        p, owner, runs, (v.get("discussion") or {}).get("thread_id")
                    )
                except Exception:  # noqa: BLE001 - history is informative, never blocking
                    v["earlier_acceptances"] = []
        return v

    def _assessment(self, owner, v: dict) -> dict:
        """Option B: Lucy's one current assessment (``assessment``) and, separately, her
        latest reassessment not yet accepted (``unaccepted``, only when accepting it would
        change something). Every consumer reads these two; both are computed by the
        research's own deterministic calculation from stored values."""
        d = v.get("discussion") or {}
        acc = d.get("accepted") if d.get("status") == "active" else None
        anchor_values = d.get("anchor_values") or current.values_of_factors(v)
        if acc and not current.scope(anchor_values, acc.get("values")):
            acc = None  # an agreement that changed nothing unconditional (e.g. conditional)
        out = {"assessment": {
            "kind": "accepted" if acc else "research",
            "anchor": v.get("anchor"),
            "accepted_seq": (acc or {}).get("seq"),
            "accepted_snapshot": (acc or {}).get("snapshot_hash"),
            "values": (acc or {}).get("values") or anchor_values,
            "finals": v.get("finals"),
            "probabilities": v.get("probabilities"),
        }, "unaccepted": None}  # fmt: skip
        if acc and v.get("state") in ("A", "B"):
            calc = self.desk.assessment(owner, v["run_id"], acc["values"])
            if calc:
                out["assessment"].update(calc)
        scope = d.get("scope") or []
        if scope and d.get("status") == "active" and v.get("state") in ("A", "B"):
            calc = self.desk.assessment(owner, v["run_id"], d.get("latest_values") or {})
            if calc:
                out["unaccepted"] = {
                    "values": d.get("latest_values"),
                    "scope": scope,
                    "snapshot_hash": d.get("snapshot_hash"),
                    **calc,
                }
        return out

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
