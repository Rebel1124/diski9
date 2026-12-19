"""The Lucy worker: production text conversation over LiveKit (CP9.6-F; owner decision 1:
one LiveKit runtime, Chat as an audio-off session, so Talk later is a mode switch).

Text only. The worker never subscribes to audio, never publishes a track, and has no
speech-to-text or text-to-speech: voice is not active (and audio is never recorded or
stored, now or later).

Pieces, each tested offline:

* :class:`TextHandler` - one owner turn. It verifies the signed handoff metadata (minted
  by ``POST /lucy/session`` after the server-side entitlement check), establishes the
  owner server-side and runs one budgeted turn through the same core as the web
  (``engine.run_turn``): the same tools, the research view on its explicit anchor with
  the structured discussion, the read-only Challenge-data tools, and the week's history
  (each turn persisted; restart recovery from the database). Entitlement is re-checked
  by the authoritative authoriser on every paid call (the reservation).
* :class:`TextBridge` - the room side: messages on ``lk.chat`` from the participant the
  handoff names only, replies on ``lucy.reply`` as JSON, one turn at a time per room.
* :func:`run` - the LiveKit agent (optional packages; ``LucyUnavailable`` without them).

Nothing here starts on import; the live wiring runs only when an operator starts the
worker with the production configuration (an owner-authorised live session).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from diski9.research_service.settings import TrustedOwner

from . import cards, unsaved
from .assistant import LUCY, Assistant
from .challenges import DraftCollector, rejected_in
from .engine import SPOKEN_MARK, TurnResult, owner_message, run_turn
from .owner_scenario import ScenarioCollector
from .sessions import SessionStore, Turn
from .unsaved import exchange, record_outcome
from .view_proposal import YourViewCollector
from .web import LucyUnavailable, verify_metadata

log = logging.getLogger(__name__)

AGENT_NAME = "diski9-lucy"  # the dispatch name in the join token (web.livekit_token)
CHAT_TOPIC = "lk.chat"  # owner -> Lucy
REPLY_TOPIC = "lucy.reply"  # Lucy -> owner (JSON)
MAX_TEXT = 2000
# CP9.8 WP-B: a message longer than MAX_TEXT is refused explicitly by the engine
# ("message_too_long", nothing reserved or charged), never cut short silently. One character
# over the limit is kept so the refusal sees it; nothing longer is held in memory.
_OVER = MAX_TEXT + 1
ACTIVE = object()  # record_notice: the session's current match (typed paths only)


@dataclass
class TextHandler:
    runtime: object
    model: object
    store: object
    assistant: Assistant = LUCY
    sessions: SessionStore = field(default_factory=SessionStore)
    desk: object = None  # lucy.research.ResearchDesk (the research view); optional
    judge: object = None  # lucy.collaboration.JudgementDesk (the discussion); optional
    principal_for: Callable[[str], object] | None = None  # user id -> Principal
    owner_tools_factory: Callable[[object], object] | None = None
    # CP9.7 owner correction 1: the Match Reference's stored market figures (read-only)
    market_reference: Callable[[int], dict] | None = None

    def verify(self, metadata: str) -> dict | TurnResult:
        try:
            meta = verify_metadata(metadata)
        except LucyUnavailable:
            return TurnResult("refused", reason="disabled")
        except ValueError:
            return TurnResult("refused", reason="not_authorised")
        if meta.get("a") != self.assistant.key:
            return TurnResult("refused", reason="not_authorised")
        return meta

    def _names(self, fid) -> tuple[str, str]:
        from .context import ContextError, resolve_context

        try:
            ctx = resolve_context(self.store, fid)
            return ctx.home, ctx.away
        except ContextError:
            return "the home side", "the away side"

    def _fact_check_tool(self, owner, channel: str = "text"):
        """R6: the bounded fact-check for this turn (``None`` where unavailable); C3: a
        fact-check inside a spoken turn admits against the Talk threshold."""
        from . import fact_tool

        return fact_tool.make(self.runtime, owner, channel)

    def _research(self, owner, principal):
        if self.desk is None:
            return None

        def view(fid):
            run = self.desk.latest_sealed(owner, fid)
            if run is None:
                return None
            v = self.desk.view(owner, run.id)
            if v.get("available") and self.judge is not None and principal is not None:
                try:
                    d = self.judge.view(principal, owner, v["run_id"])
                except Exception:  # noqa: BLE001 - discussion unavailable: findings still shown
                    d = None
                v = {**v, "discussion": d, "agreed": bool(d and d.get("agreed_current"))}
            return v

        return view

    def on_text(self, metadata: str, text: str, *, fixture_id: int | None = None,
                sink=None, superseded=None, owner_marks: tuple = (),
                explicit_fixture: bool = False) -> TurnResult:  # fmt: skip
        """One owner turn. CP9.8 Stage B (Talk): ``sink`` streams speech, ``superseded``
        stops further dispatch after barge-in, ``owner_marks`` marks a spoken message;
        a superseded turn never offers an actionable result (card, scenario, proposal).

        CP9.8 C1: with ``explicit_fixture`` (spoken turns) ``fixture_id`` is the match the
        turn was admitted under, taken as given - ``None`` means explicitly no match, never
        the session's earlier match. Typed messages keep their behaviour (a ``None`` match
        continues the session's current one). The match in context is set only once this
        owner's turn lock is held, so a turn in another room can never change the match a
        running turn uses."""
        meta = self.verify(metadata)
        if isinstance(meta, TurnResult):
            return meta
        owner = TrustedOwner(meta["u"], established_by="research_session")
        principal = self.principal_for(owner.user_id) if self.principal_for else None
        tools = None
        if self.owner_tools_factory is not None and principal is not None:
            try:
                tools = self.owner_tools_factory(principal)
            except Exception:  # noqa: BLE001 - refused or unavailable: tools left out
                tools = None
        session = self.sessions.open(owner.user_id, self.assistant.key)
        # Stage 3: the web process posts Lucy's reassessment results to the week's history;
        # reload it so this turn's conversation includes them (no provider call)
        try:
            self.sessions.reload(session)
        except Exception:  # noqa: BLE001 - the turn still runs on what is held
            log.warning("lucy worker: weekly history not reloaded", exc_info=True)
        from .exclusive import TurnBusy, locks_for, owner_turn

        if fixture_id is not None and int(fixture_id) <= 0:
            fixture_id = None  # K4 closure: a match number is positive (0 is reserved)
        try:  # B1: one turn at a time per owner across rooms and worker processes
            turn_lock = owner_turn(locks_for(self.runtime.repo_for(owner)), owner.user_id)
            turn_lock.__enter__()
        except TurnBusy:
            return TurnResult("refused", reason="busy")
        try:
            with session.lock:  # the engine reads the match in context under this lock
                if explicit_fixture:
                    session.active = None if fixture_id is None else int(fixture_id)
                elif fixture_id is not None:
                    session.active = int(fixture_id)
                fid = session.active
            return self._turn(owner, principal, tools, session, fid, text, sink, superseded,
                              owner_marks)  # fmt: skip
        finally:
            turn_lock.__exit__(None, None, None)

    def _turn(self, owner, principal, tools, session, fid, text, sink, superseded,
              owner_marks) -> TurnResult:  # fmt: skip
        mark = session.thread(fid).mark()  # S6-R: new turns by count added, not position
        research = self._research(owner, principal)
        drafts = DraftCollector(research, rejected=rejected_in(session)) \
            if research is not None and self.judge is not None \
            and self.sessions.history is not None else None  # fmt: skip
        scenarios = ScenarioCollector(research, self._names) if research is not None else None
        # CP9.7 Stage 2c: the owner's Your View proposal request; the web process (which
        # holds the live baseline and the saved view) builds the card. Only where the
        # owner's Challenge data is available (the same condition as the owner tools).
        yv_req = YourViewCollector(research) \
            if research is not None and tools is not None else None  # fmt: skip
        result = run_turn(
            self.runtime,
            owner,
            session,
            text,
            model=self.model,
            store=self.store,
            assistant=self.assistant,
            research=research,
            owner_tools=tools,
            drafts=drafts,
            scenarios=scenarios,
            fact_check=self._fact_check_tool(
                owner, "voice" if SPOKEN_MARK in tuple(owner_marks or ()) else "text"
            ),
            your_view=yv_req,
            market=self.market_reference,
            sink=sink,
            superseded=superseded,
            owner_marks=owner_marks,
            history=self.sessions.history,  # K4: research-week recall (read only)
        )
        result.fixture_id = fid
        stale = superseded is not None and superseded()  # D7: no stale actionable result
        if result.status == "refused" and result.reason not in ("empty_message",):
            session.thread(fid).add(
                Turn(
                    "notice", owner_message(result.reason), self.runtime.clock(), status="refused"
                )  # fmt: skip
            )
        seqs: list[int] = []
        new = []
        try:  # the week's history; a failure never loses the reply
            new = session.thread(fid).since(mark)
            seqs = self.sessions.persist(session, fid, new)
        except Exception:  # noqa: BLE001
            log.warning("lucy worker: weekly history not saved for this turn", exc_info=True)
        result.saved = record_outcome(result, fid, new, seqs)
        if result.saved is False and fid is not None and result.lookup_id:
            # S6-R: a charged exchange that was not saved still reaches the owner, sealed so
            # the web process can save it (once) without another paid call
            try:
                result.unsaved = unsaved.seal(owner.user_id, fid, result.lookup_id,
                                              new or exchange(text, result,
                                                              self.runtime.clock()))  # fmt: skip
            except Exception:  # noqa: BLE001 - the reply is still sent, marked not saved
                log.warning("lucy worker: unsaved exchange not sealed", exc_info=True)
        if drafts is not None and (drafts.draft or drafts.retry) and not stale \
                and result.status == "completed" and seqs and fid is not None:  # fmt: skip
            try:  # R5: the signed action goes back with the reply; the web process (which
                # owns the judgement desk) starts it through the confirmation path
                result.card = cards.action_token(
                    research(fid),
                    user_id=owner.user_id,
                    fixture_id=fid,
                    reply_seq=seqs[-1],
                    draft=drafts.draft,
                    retry=drafts.retry,
                    spoken=SPOKEN_MARK in tuple(owner_marks or ()),  # B2: click to start
                )
            except Exception:  # noqa: BLE001 - nothing started; the reply still goes back
                log.warning("lucy worker: reassessment action not prepared", exc_info=True)
        if scenarios is not None and scenarios.args and result.status == "completed" \
                and not stale:  # fmt: skip
            result.scenario = dict(scenarios.args)  # R4: recomputed by the web process
        if yv_req is not None and yv_req.args and result.status == "completed" and not stale:
            result.your_view = dict(yv_req.args)  # Stage 2c: resolved by the web process
        return result

    def record_notice(self, metadata: str, text: str, marks: tuple,
                      *, fixture_id=ACTIVE, required: bool = False) -> bool:  # fmt: skip
        """CP9.8 Stage B (D5): a notice in the owner's weekly history (an interruption
        record: ``voice:heard:<n>`` after the reply it concerns). No provider call.
        C1: the notice goes to the turn's own match (``None``: the no-match thread, which
        is not saved); only ``ACTIVE`` means the session's current match."""
        meta = self.verify(metadata)
        if isinstance(meta, TurnResult):
            return False
        owner = TrustedOwner(meta["u"], established_by="research_session")
        session = self.sessions.open(owner.user_id, self.assistant.key)
        if fixture_id is ACTIVE:
            fid = session.active
        else:
            fid = None if fixture_id is None else int(fixture_id)
        turn = Turn("notice", text, self.runtime.clock(), checked=tuple(marks))
        if fid is None:  # the general thread itself, never the session's current match
            from .sessions import Thread

            session.threads.setdefault(None, Thread(None)).add(turn)  # saved below (K4)
        else:
            session.thread(fid).add(turn)
        try:
            saved = self.sessions.persist(session, fid, [turn])
        except Exception:  # noqa: BLE001 - the in-memory record still guides this session
            log.warning("lucy worker: an interruption notice was not saved")
            saved = []
        if required:
            # K6 readiness (C4): an authoritative notice (a correction's withdrawal) counts
            # only once it is in the shared history the web process confirms against
            return fid is not None and self.sessions.history is not None and len(saved) == 1
        return True

    def research_offer_token(self, metadata: str, fixture_id: int) -> dict:
        """CP9.8 Stage D: a signed full-research offer for the owner's spoken request,
        bound to the match's research state now (its newest sealed run, nothing running)
        and shown under an informational notice in the conversation. No provider call and
        no reservation: nothing starts until the owner confirms (``{"refused": reason}``
        when an offer can't be made)."""
        from decimal import Decimal

        from diski9.research_service.investigate import usage_summary

        from . import cards, confirm
        from .history import INFO_MARK
        from .research import ASSISTANT, reserved_usd

        meta = self.verify(metadata)
        if isinstance(meta, TurnResult) or meta.get("m") != "talk":
            return {"refused": "unavailable"}
        owner = TrustedOwner(meta["u"], established_by="research_session")
        fid = int(fixture_id)
        try:
            runs = list(self.runtime.repo_for(owner).runs_for_fixture(owner.user_id, ASSISTANT,
                                                                      fid))  # fmt: skip
        except Exception:  # noqa: BLE001 - no offer without the research state
            return {"refused": "unavailable"}
        if any(r.status == "running" for r in runs):
            return {"refused": "already_running"}
        sealed = sorted((r for r in runs if r.sealed),
                        key=lambda r: r.completed_at or r.requested_at, reverse=True)  # fmt: skip
        try:
            u = usage_summary(self.runtime, owner=owner)
            ceiling = Decimal(str(u.get("ceiling_usd") or self.runtime.config.monthly_ceiling_usd))
            if ceiling - Decimal(str(u.get("committed_usd") or 0)) < reserved_usd():
                return {"refused": "insufficient_allowance"}
        except Exception:  # noqa: BLE001 - the reservation at execution still decides
            pass
        home, away = self._names(fid)
        session = self.sessions.open(owner.user_id, self.assistant.key)
        turn = Turn("notice", cards.RESEARCH_OFFER_NOTICE.format(home=home, away=away),
                    self.runtime.clock(), checked=(INFO_MARK, "voice:research_offer"))  # fmt: skip
        session.thread(fid).add(turn)
        try:
            seqs = self.sessions.persist(session, fid, [turn])
        except Exception:  # noqa: BLE001 - no anchor: no offer
            seqs = []
        if not seqs:
            return {"refused": "unavailable"}
        run_id = sealed[0].id if sealed else None
        token = confirm.mint(act="research", user_id=owner.user_id, fixture_id=fid,
                             reply_seq=seqs[-1], run_id=run_id)  # fmt: skip
        return {"token": token, "label": f"{home} v {away}"}


def parse_message(payload: str) -> tuple[str, int | None]:
    """A chat message: plain text, or JSON ``{"text": ..., "fixture_id": ...}`` (the match
    in context is a hint resolved against stored fixtures, never an authority)."""
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return str(payload or "")[:_OVER], None
    if not isinstance(data, dict):
        return str(payload)[:_OVER], None
    fid = data.get("fixture_id")
    ok = isinstance(fid, int) and not isinstance(fid, bool)
    fid = fid if ok else (int(fid) if isinstance(fid, str) and fid.isdigit() else None)
    if fid is not None and fid <= 0:  # K4 closure: never the general thread's number
        fid = None
    return str(data.get("text") or "")[:_OVER], fid


def _resume(res) -> dict:
    """C3: a runaway-guard refusal says when a turn can be admitted again (UTC ISO)."""
    at = getattr(res, "resume_at", None)
    return {"resume_at": at.isoformat()} if at is not None else {}


_RID = re.compile(r"[A-Za-z0-9-]{1,40}")


def request_id(payload: str) -> str | None:
    """The browser's id for a message (CP9.6 Stage 1), echoed on the reply so a late reply
    is never taken for the answer to a newer message; anything else is ignored."""
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return None
    rid = data.get("rid") if isinstance(data, dict) else None
    return rid if isinstance(rid, str) and _RID.fullmatch(rid) else None


@dataclass
class TextBridge:
    """The room side of one text session. ``send(text, topic)`` publishes to the room
    (``local_participant.send_text``); ``metadata`` is the signed handoff from the job."""

    handler: TextHandler
    metadata: str
    send: Callable[[str, str], object]  # async (text, topic) -> None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # CP9.7 Stage 4C (R-4C-6): duplicate dispatch protection on the server, independent of
    # the browser. A request id already received is never answered twice, and the same
    # text for the same match arriving while that message is still being answered is an
    # accidental repeat (refused before any turn: nothing is charged). The same question
    # asked again after the answer is a legitimate new question and runs normally.
    _seen: deque = field(default_factory=lambda: deque(maxlen=256))
    _in_flight: list = field(default_factory=list)
    _renewals: set = field(default_factory=set)  # CP9.8: accepted renewal nonces
    # CP9.8 K4 (typed correction parity): per match, whether the latest reply published in
    # this room offered an actionable result (a card or a Your View proposal)
    _actionable: dict = field(default_factory=dict)

    def owner_id(self) -> str | None:
        meta = self.handler.verify(self.metadata)
        return None if isinstance(meta, TurnResult) else meta["u"]

    async def on_message(self, sender_identity: str, payload: str) -> dict:
        owner = self.owner_id()
        rid = request_id(payload)
        if owner is None or sender_identity != owner:
            # only the participant the handoff names may talk to Lucy in this room; an
            # expired handoff (about ten minutes) is refused the same way, before any turn
            log.warning(
                "lucy worker: a message was refused before any turn (the room's "
                "handoff is expired or names another participant)"
            )
            out = {"status": "refused", "reason": "not_authorised",
                   "text": owner_message("not_authorised"), "rid": rid}  # fmt: skip
            await self.send(json.dumps(out), REPLY_TOPIC)
            return out
        text, fid = parse_message(payload)
        same = (" ".join(text.split()).casefold(), fid)
        if (rid is not None and rid in self._seen) or same in self._in_flight:
            log.warning("lucy worker: a repeated message was not run again (no turn)")
            out = {"status": "refused", "reason": "duplicate", "fixture_id": fid,
                   "text": owner_message("duplicate"), "rid": rid}  # fmt: skip
            await self.send(json.dumps(out), REPLY_TOPIC)
            return out
        if rid is not None:
            self._seen.append(rid)
        self._in_flight.append(same)
        try:
            async with self._lock:  # one turn at a time in a room
                refused = await self._withdraw_if_corrected(text, fid, rid)
                if refused is not None:
                    return refused
                res = await asyncio.to_thread(self.handler.on_text, self.metadata, text,
                                              fixture_id=fid)  # fmt: skip
        finally:
            self._in_flight.remove(same)
        out = {
            "status": res.status,
            "reason": res.reason,
            "text": res.reply
            if res.status == "completed"
            else (res.message or owner_message(res.reason)),
            "checked": list(res.checked or ()),
            "fixture_id": fid,
            "rid": rid,
            **_resume(res),
            **({"lookup": res.lookup_id} if res.lookup_id else {}),
            **({"saved": res.saved} if res.saved is not None else {}),
            **({"unsaved": res.unsaved} if res.unsaved else {}),
            **({"card": res.card} if res.card else {}),
            **({"scenario": res.scenario} if getattr(res, "scenario", None) else {}),
            **({"your_view": res.your_view} if getattr(res, "your_view", None) else {}),
        }
        self._note_actionable(out, fid)
        await self.send(json.dumps(out, default=str), REPLY_TOPIC)
        return out

    def _note_actionable(self, out: dict, fid) -> None:
        if out.get("status") == "completed" and fid is not None:
            self._actionable[fid] = bool(out.get("card") or out.get("your_view"))

    async def _withdraw_if_corrected(self, text: str, fid, rid) -> dict | None:
        """CP9.8 K4 typed correction parity (the spoken rule, K2 C4 and K6 readiness): a
        typed message the deterministic classifier calls a correction, in a match whose
        latest reply here offered an actionable result, first records the authoritative
        withdrawal (``voice:corrected``; the newest-reply rule and Your View's check then
        refuse it). Called under the room's turn lock, before the turn. If it can't be
        saved the turn does not run (nothing reserved) and the owner is told. Additions,
        comparisons, new questions and different opinions are not corrections."""
        from .utterance import classify
        from .voice import CORRECTED_MARK, CORRECTION_WITHDRAWN, WITHDRAWAL_FAILED

        if fid is None or not self._actionable.get(fid) or classify(text) != "correction":
            return None
        try:
            ok = await asyncio.to_thread(self.handler.record_notice, self.metadata,
                                         CORRECTION_WITHDRAWN, (CORRECTED_MARK,),
                                         fixture_id=fid, required=True)  # fmt: skip
        except Exception:  # noqa: BLE001 - not recorded
            log.warning("lucy worker: a typed correction's withdrawal could not be recorded")
            ok = False
        if not ok:
            out = {"status": "refused", "reason": "withdrawal_failed", "fixture_id": fid,
                   "text": WITHDRAWAL_FAILED, "rid": rid}  # fmt: skip
            await self.send(json.dumps(out), REPLY_TOPIC)
            return out
        self._actionable[fid] = False  # withdrawn once; the corrected turn runs now
        await self.send(json.dumps({"status": "notice", "text": CORRECTION_WITHDRAWN,
                                    "fixture_id": fid}), REPLY_TOPIC)  # fmt: skip
        return None

    # ------------------------------------------------- CP9.8 Stage B (Talk)
    def renew(self, offered: str) -> bool:
        """Replace the room's handoff with a renewal issued by the web process for this
        same owner, assistant, session, room and mode (4.2). Replayed, stale, foreign or
        forged renewals are refused; the current handoff stays (and expires on time)."""
        from .web import accept_renewal, verify_metadata

        try:
            current = verify_metadata(self.metadata)
        except (ValueError, LucyUnavailable):
            return False  # an expired handoff is never extended
        try:
            accept_renewal(current, offered, seen=self._renewals)
        except (ValueError, LucyUnavailable):
            log.warning("lucy worker: a session renewal was refused")
            return False
        self.metadata = offered
        return True

    def talk_allowed(self) -> bool:
        """The handoff is valid and was issued for Talk."""
        from .web import verify_metadata

        try:
            return verify_metadata(self.metadata).get("m") == "talk"
        except (ValueError, LucyUnavailable):
            return False

    async def on_voice(self, text: str, *, sink, superseded, context=None,
                       turn: int | None = None, withhold=None, merged=None) -> dict:  # fmt: skip
        """One recognised utterance: the same handler, lock and reply publication as a
        typed message; the reply JSON says it was spoken, and a superseded turn's reply
        carries no actionable result.

        C1: ``context`` is the :class:`~diski9.lucy.talk_context.Snapshot` the utterance
        was admitted under; the turn runs on exactly that match (or explicitly none).
        Without an admitted snapshot no turn runs (nothing is reserved or charged)."""
        if self.owner_id() is None or not self.talk_allowed():
            out = {"status": "refused", "reason": "not_authorised",
                   "text": owner_message("not_authorised"), "channel": "voice"}  # fmt: skip
            await self.send(json.dumps(out), REPLY_TOPIC)
            return out
        if context is None or not context.admitted:
            out = {"status": "refused", "reason": "no_context", "channel": "voice",
                   "text": owner_message("no_context")}  # fmt: skip
            await self.send(json.dumps(out), REPLY_TOPIC)
            return out
        text = (text or "")[:_OVER]  # WP-B: over the limit -> refused, never truncated
        from .engine import SPOKEN_MARK

        async with self._lock:  # one turn at a time in a room, typed or spoken
            res = await asyncio.to_thread(self.handler.on_text, self.metadata, text,
                                          fixture_id=context.fixture_id,
                                          explicit_fixture=True,
                                          sink=sink, superseded=superseded,
                                          owner_marks=(SPOKEN_MARK,))  # fmt: skip
        fid = getattr(res, "fixture_id", context.fixture_id)
        out = {
            "status": res.status,
            "reason": res.reason,
            "text": res.reply
            if res.status == "completed"
            else (res.message or owner_message(res.reason)),
            "checked": list(res.checked or ()),
            "fixture_id": fid,
            "context_seq": context.seq,
            **({"turn": turn} if turn is not None else {}),
            "channel": "voice",
            "spoken": text,
            **_resume(res),
            **({"lookup": res.lookup_id} if res.lookup_id else {}),
            **({"saved": res.saved} if res.saved is not None else {}),
            **({"unsaved": res.unsaved} if res.unsaved else {}),
            **({"card": res.card} if res.card else {}),
            **({"scenario": res.scenario} if getattr(res, "scenario", None) else {}),
            **({"your_view": res.your_view} if getattr(res, "your_view", None) else {}),
            **({"superseded": True} if superseded() else {}),
            # WP-E: a fragment merged into the owner's combined question: the page does not
            # redraw for it (its exchange is kept for audit and hidden from the conversation)
            **({"merged": True} if merged is not None and merged() else {}),
            # B2: a spoken reassessment request waits for an on-screen click
            **({"confirm_on_screen": True} if res.card else {}),
        }
        if (
            withhold is not None
            and withhold()
            and (out.keys() & {"card", "scenario", "your_view", "confirm_on_screen"})
        ):
            # K2 closure C4: the question became obsolete (match switch, expiry, released
            # after Stop, replaced, corrected, Talk ended) before this reply was published:
            # the reply text is published and saved as usual, its actionable result is not
            for k in ("card", "scenario", "your_view", "confirm_on_screen"):
                out.pop(k, None)
            out["withheld"] = True
        self._note_actionable(out, fid)
        await self.send(json.dumps(out, default=str), REPLY_TOPIC)
        return out

    # ------------------------------------------------- CP9.8 Stage D (verbal)
    def offer_info(self, token: str, label: str | None = None) -> dict | None:
        """A published action card as a verbal offer (None unless it is a spoken
        reassessment card or a research offer of this room's owner)."""
        from . import confirm, verbal
        from .collaboration import assessment_reserved_usd
        from .research import reserved_usd

        owner = self.owner_id()
        if owner is None or not token:
            return None
        try:
            c = confirm.verify(token, user_id=owner)
        except confirm.TokenInvalid:
            return None
        if c["act"] == "research":
            kind, cost = "research", reserved_usd()
        elif c["act"] in ("challenge", "retry") and c.get("sp"):
            kind, cost = "reassessment", assessment_reserved_usd()
        else:
            return None
        if label is None:
            try:
                home, away = self.handler._names(c["f"])
                label = f"{home} v {away}"
            except Exception:  # noqa: BLE001 - said without the names
                label = "this match"
        return {"kind": kind, "oid": c["n"], "version": verbal.offer_version(token),
                "fixture_id": int(c["f"]), "exp": int(c["exp"]), "reserved_usd": cost,
                "label": label}  # fmt: skip

    def match_label(self, fixture_id: int) -> str | None:
        """The match's name for a spoken offer ("Leeds United v Fulham"); stored data."""
        try:
            home, away = self.handler._names(int(fixture_id))
        except Exception:  # noqa: BLE001 - no name: nothing is compared
            return None
        return f"{home} v {away}"

    async def research_offer(self, fixture_id: int) -> dict:
        """A research offer for the owner's spoken request (published like a card)."""
        if not self.talk_allowed():
            return {"refused": "unavailable"}
        async with self._lock:  # ordered with the room's turns
            try:
                res = await asyncio.to_thread(self.handler.research_offer_token, self.metadata,
                                              int(fixture_id))  # fmt: skip
            except Exception:  # noqa: BLE001 - no offer
                log.warning("lucy worker: a research offer could not be prepared")
                return {"refused": "unavailable"}
        if not res.get("token"):
            return res
        await self.send(json.dumps({"status": "offer", "channel": "voice", "card": res["token"],
                                    "fixture_id": int(fixture_id)}), REPLY_TOPIC)  # fmt: skip
        return self.offer_info(res["token"], res.get("label")) or {"refused": "unavailable"}

    def verbal_grant(self, oid: str, version: str, kind: str,
                     action: str = "confirm") -> str | None:  # fmt: skip
        """The signed record of one spoken confirmation, bound to this room's Talk
        handoff (None when the handoff is not a valid Talk handoff)."""
        from . import verbal
        from .web import verify_metadata

        try:
            meta = verify_metadata(self.metadata)
        except (ValueError, LucyUnavailable):
            return None
        if meta.get("m") != "talk" or not meta.get("r"):
            return None
        return verbal.mint_grant(user_id=meta["u"], nonce=oid, version=version,
                                 room=meta["r"], kind=kind, action=action)  # fmt: skip

    async def send_verbal(self, oid: str, grant: str, kind: str) -> None:
        """Relay a spoken confirmation to the owner's page, which hands it (nonce and
        grant only) to the web process's confirmation service."""
        await self.send(json.dumps({"channel": "verbal", "n": oid, "g": grant, "k": kind}),
                        REPLY_TOPIC)  # fmt: skip

    async def record_notice(self, text: str, marks: tuple, *, fixture_id=None,
                            required: bool = False) -> bool:  # fmt: skip
        """A notice in the owner's history, then on the page. ``required`` (K6 readiness,
        C4): returns whether it was saved where the web process confirms against, and
        shows it only then (a withdrawal is never announced before it holds)."""
        kw = {"required": True} if required else {}
        async with self._lock:  # ordered before the next turn (FIFO lock)
            try:
                ok = await asyncio.to_thread(self.handler.record_notice, self.metadata, text,
                                             marks, fixture_id=fixture_id, **kw)  # fmt: skip
            except Exception:  # noqa: BLE001 - not recorded
                log.warning("lucy worker: a notice could not be recorded")
                ok = False
        if ok or not required:
            await self.send(json.dumps({"status": "notice", "text": text, "channel": "voice",
                                        "fixture_id": fixture_id}), REPLY_TOPIC)  # fmt: skip
        return bool(ok) if required else True


# ------------------------------------------------------------------ LiveKit agent
# Module level, not inside ``run``: LiveKit starts each job process with ``spawn`` (macOS)
# or a forkserver (Linux), which pickles the entrypoint *by its importable name*. A
# function defined inside ``run`` cannot be pickled, and the pool then retries without
# end (the CP9.6-F failed start: 1,880 initialisation errors in 19 s).
_HANDLERS: dict[int, TextHandler] = {}


def handler_here() -> TextHandler:
    """This process's handler, built on first use inside the job process (no database
    pool or HTTP client crosses a fork)."""
    if os.getpid() not in _HANDLERS:
        from .production import worker_handler

        _HANDLERS[os.getpid()] = worker_handler()
    return _HANDLERS[os.getpid()]


OWNER_LEFT_GRACE_S = 30  # a dropped window may rejoin the same room within this


def leave_when_owner_gone(ctx, owner_id: str, on_gone, *, grace_s: float = OWNER_LEFT_GRACE_S,
                          sleep=asyncio.sleep) -> None:  # fmt: skip
    """CP9.8 Gate L1 readiness (LiveKit participant minutes): when the owner's participant
    leaves the room and has not come back within ``grace_s``, ``on_gone`` ends the job, so
    the worker never lingers alone in a room. Other participants are ignored."""

    def left(participant) -> None:
        if getattr(participant, "identity", None) != owner_id:
            return

        async def later() -> None:
            await sleep(grace_s)
            if owner_id not in ctx.room.remote_participants:
                await on_gone()

        asyncio.ensure_future(later())

    ctx.room.on("participant_disconnected", left)


async def entrypoint(ctx) -> None:  # pragma: no cover - runs inside a LiveKit job process
    from livekit.agents import AutoSubscribe

    metadata = ctx.job.metadata or ""
    handler = handler_here()
    meta = handler.verify(metadata)
    if isinstance(meta, TurnResult):
        log.warning("lucy worker: refused a job without valid signed metadata")
        return
    if meta.get("m") == "talk":  # CP9.8 Stage B: a Talk handoff (signed, server-checked)
        from .voice_worker import talk_entrypoint

        await talk_entrypoint(ctx, handler, metadata)
        return
    await ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)  # text only

    async def send(text: str, topic: str) -> None:
        await ctx.room.local_participant.send_text(text, topic=topic)

    bridge = TextBridge(handler, metadata, send)

    def on_stream(reader, participant_identity):
        async def go():
            await bridge.on_message(participant_identity, await reader.read_all())

        asyncio.create_task(go())

    ctx.room.register_text_stream_handler(CHAT_TOPIC, on_stream)

    async def gone() -> None:  # the page left (closed, navigated, idle drop): leave too
        ctx.shutdown(reason="owner_left")

    leave_when_owner_gone(ctx, meta["u"], gone)


def _spawn_probe(fn) -> None:
    """Target of the spawn self-check: receiving ``fn`` proves it unpickled by name."""
    if not callable(fn):
        raise SystemExit(3)


def require_spawnable(fn=None) -> None:
    """Fail fast (``LucyUnavailable``) unless the entrypoint pickles by its importable
    name, exactly as LiveKit's process pool will pickle it. Checked before the pool
    starts, so this class of failure can never become a respawn loop."""
    import pickle
    from multiprocessing.reduction import ForkingPickler

    fn = entrypoint if fn is None else fn
    if fn.__module__ == "__main__" or "<locals>" in fn.__qualname__:
        raise LucyUnavailable(f"the worker entrypoint is not importable ({fn.__qualname__})")
    try:
        back = pickle.loads(ForkingPickler.dumps(fn))
    except Exception as exc:  # noqa: BLE001
        raise LucyUnavailable(
            f"the worker entrypoint cannot be pickled ({type(exc).__name__})"
        ) from None
    if back is not fn:
        raise LucyUnavailable("the worker entrypoint does not round-trip by name")


def run() -> None:  # pragma: no cover - needs the optional LiveKit packages and live config
    """Start the text worker (``python -m diski9.lucy.worker start``). Refuses unless the
    production configuration is present and the entrypoint is spawn-safe; never enables
    audio."""
    try:
        from livekit.agents import AgentServer, cli
    except ImportError:
        raise LucyUnavailable("the Lucy worker needs the optional LiveKit packages") from None
    from .production import require_enabled

    require_enabled()  # fails closed without the production configuration
    job = entrypoint
    require_spawnable(job)  # the function registered below; fails before any job process
    server = AgentServer()
    from .voice_config import voice_enabled

    if voice_enabled():  # CP9.8 C2: before the server starts (it creates the inference
        # process only for detectors registered by then); Talk off: nothing changes
        from .voice_config import VoiceUnavailable
        from .voice_worker import prepare_worker

        try:
            prepare_worker(server)
        except VoiceUnavailable:
            raise LucyUnavailable(
                "Talk is on but the local turn detector is not available; the worker did not start"
            ) from None
    server.rtc_session(job, agent_name=AGENT_NAME)
    server.update_options(
        ws_url=os.environ.get("LIVEKIT_URL"),
        api_key=os.environ.get("LIVEKIT_API_KEY"),
        api_secret=os.environ.get("LIVEKIT_API_SECRET"),
    )
    cli.run_app(server)


if __name__ == "__main__":  # pragma: no cover
    # run through the importable module, so the entrypoint pickles as
    # ``diski9.lucy.worker.entrypoint`` and not ``__main__.entrypoint``
    from diski9.lucy.worker import run as _run

    _run()


__all__ = ["AGENT_NAME", "CHAT_TOPIC", "REPLY_TOPIC", "TextBridge", "TextHandler",
           "entrypoint", "parse_message", "require_spawnable", "run"]  # fmt: skip
