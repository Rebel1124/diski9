"""One conversational turn (CP9.6-D; owner decision 6 and the §13.4 turn safeguards).

A turn is one logical interaction: the owner's message, any number of read-only tool
calls the model makes (bounded), and Lucy's reply. It follows the accepted budgeted-call
pattern of ``research_service.collab_assess.assess_once``:

1. entry gate: the owner's research authorisation (``require_runtime``), before anything;
2. one worker slot (existing concurrency limits);
3. ONE ``usage_v2`` reservation of activity ``conversation`` for the whole turn, committed
   under the per-owner lock on the authoritative ledger before any provider request.
   Monthly ceiling, daily activity limits and the runaway guard are checked there - and,
   because the turn is one reservation row, the runaway guard counts turns, not internal
   model calls (decision 6);
4. the tool loop, inside the slot: at most ``MAX_MODEL_CALLS`` model calls, each preceded
   by the pre-dispatch authorisation and a dispatch commitment, within one overall
   ``TURN_DEADLINE_S``; the cumulative usage may not exceed the reserved units (a call
   that would is not made);
5. settlement once, covering every billable call of the turn (usage x 1.25; the full
   reservation when usage is unknown; nothing when nothing was sent).

Local reads (football store, ratings) carry no AI charge. Nothing here writes Your View,
drafts, selections, entries, portfolios or research runs; the only writes are ledger rows.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from uuid import uuid4

from diski9.match_research import budget
from diski9.match_research.lifecycle import ResearchService
from diski9.match_research.provider import ProviderFailure
from diski9.research_providers import pricing
from diski9.research_providers.workers import CancelToken, ProviderBusy
from diski9.research_service.authorisation import ResearchNotAuthorised
from diski9.research_service.settings import (
    OFFLINE_SYNTHETIC,
    ResearchDisabled,
    TrustedOwner,
    authorise_before_dispatch,
    check_authoriser,
    require_repository_owner,
    require_runtime,
)

from .assistant import LUCY, Assistant
from .context import ContextError, MatchContext, resolve_context
from .model import ModelFailure, is_offline
from .registry import CHECKED, build_registry
from .sessions import MAX_MESSAGE_CHARS, Session, Turn

MAX_MODEL_CALLS = 4  # model calls per turn (tool rounds + the final reply)
MAX_TOOL_CALLS = 6  # tool executions per turn
TURN_DEADLINE_S = 60.0
# the turn's reservation: four calls' worth of input (the window, the tool results) and
# output. 0.072 estimated, 0.09 reserved; settled on reported usage under usage_v2.
TURN_RESERVATION = {"openai_input": 24_000, "openai_output": 2_400}
TOOL_RESULT_CHARS = 12_000  # one tool result in the model's input
DROP_FIRST = (
    "history",
    "scoring_environments",
    "coverage",
    "notes",
    "nothing_material_in",
    "discussion",
)  # when too large


@dataclass
class TurnResult:
    status: str  # completed | refused | failed
    reply: str | None = None
    reason: str | None = None
    checked: tuple[str, ...] = ()
    lookup_id: str | None = None
    charge_basis: str | None = None
    estimated_usd: str | None = None
    usage: dict = field(default_factory=dict)
    model_calls: int = 0


# owner-facing wording for refusals and failures (no codes, no diagnostics)
MESSAGES = {
    "empty_message": "Type a question for Lucy first.",
    "context_changed": (
        "The match changed before your message was sent, so Lucy didn't answer it. "
        "Nothing was charged. Your message is back in the box."
    ),
    "message_too_long": "That message is too long; please shorten it.",
    "not_authorised": "Lucy is available to the owner only.",
    "disabled": "Lucy is switched off at the moment.",
    "busy": "Lucy is busy with another request. Try again in a moment.",
    "budget": "This month's AI allowance has been reached, so Lucy can't reply now. Viewing "
    "football data and ratings still works.",
    "daily_limit": "Today's conversation limit has been reached. Try again tomorrow.",
    "runaway_guard": "That's a lot of messages in a few minutes. Give it a moment and try again.",
    "fact_check_running": "Lucy is still finishing another request. Try again shortly.",
    "timeout": "Lucy took too long to answer. Please try again.",
    "cancelled": "Stopped.",
    "model_failed": "Lucy couldn't answer just now. Please try again.",
    "model_not_offline": "Lucy is unavailable in this environment.",
    "turn_limit": "Lucy couldn't finish that answer. Try asking in a simpler way.",
}


def owner_message(reason: str | None) -> str:
    return MESSAGES.get(reason or "", MESSAGES["model_failed"])


def _items(
    assistant: Assistant, context: MatchContext | None, session: Session, text: str, registry
) -> list[dict]:
    """The model's input: trusted context first, then the thread's window, then the
    owner's message. Earlier turns of OTHER matches are never included."""
    ctx = {
        "match_in_context": context.model_view() if context else None,
        "tools_available": registry.names,
        "recent_matches_discussed": len(session.recent_matches()),
    }
    if context is None:
        ctx["note"] = (
            "No match is in context. Help the owner choose one, or answer general "
            "questions about the data."
        )
    items = [
        {
            "role": "developer",
            "content": "Application context (trusted): " + json.dumps(ctx, default=str),
        }
    ]
    for t in session.thread().history():
        items.append({"role": "user" if t.role == "owner" else "assistant", "content": t.text})
    items.append({"role": "user", "content": text})
    return items


def _fit(result: dict) -> str:
    """A tool result as JSON within ``TOOL_RESULT_CHARS``: whole low-priority sections are
    dropped (and the drop is stated) rather than cutting the JSON mid-way."""
    text = json.dumps(result, default=str)
    if len(text) <= TOOL_RESULT_CHARS or not isinstance(result, dict):
        return text[:TOOL_RESULT_CHARS]
    slim, dropped = dict(result), []
    for key in DROP_FIRST:
        if key in slim:
            slim.pop(key)
            dropped.append(key)
            text = json.dumps({**slim, "omitted_for_length": dropped}, default=str)
            if len(text) <= TOOL_RESULT_CHARS:
                return text
    return json.dumps({"status": result.get("status", "unavailable"), "reason": "result_too_large"})


def _add(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = out.get(k, 0) + int(v)
    return out


def _within(units: dict, cap: dict) -> bool:
    return all(units.get(k, 0) <= cap.get(k, 0) for k in units)


def run_turn(
    rt,
    owner: TrustedOwner,
    session: Session,
    text: str,
    *,
    model,
    store,
    assistant: Assistant = LUCY,
    cancel: CancelToken | None = None,
    research=None,
    owner_tools=None,
) -> TurnResult:
    """Run one turn and record it in the session's current thread. ``research`` and
    ``owner_tools`` (CP9.6-E) are supplied by the trusted service for this owner."""
    text = (text or "").strip()
    if not text:
        return TurnResult("refused", reason="empty_message")
    if len(text) > MAX_MESSAGE_CHARS:
        return TurnResult("refused", reason="message_too_long")
    try:
        require_runtime(rt, owner)  # entry gate, before any preparation
        mode = check_authoriser(rt)
    except ResearchNotAuthorised:
        return TurnResult("refused", reason="not_authorised")
    except ResearchDisabled:
        return TurnResult("refused", reason="disabled")
    if mode == OFFLINE_SYNTHETIC and not is_offline(model):
        return TurnResult("refused", reason="model_not_offline")
    with session.lock:  # one turn at a time per session (no interleaved threads)
        return _locked_turn(
            rt,
            owner,
            session,
            text,
            model,
            store,
            assistant,
            cancel or CancelToken(),
            research,
            owner_tools,
        )


def _locked_turn(rt, owner, session, text, model, store, assistant, cancel,
                 research=None, owner_tools=None) -> TurnResult:  # fmt: skip
    context = None
    if session.active is not None:
        try:
            context = resolve_context(store, session.active)
        except ContextError:
            context = None  # e.g. the match kicked off: facts-only conversation
    registry = build_registry(store, context, research=research, owner_tools=owner_tools)
    tools = registry.describe()
    thread = session.thread()
    items = _items(assistant, context, session, text, registry)
    try:
        slot = rt.workers.acquire()
    except ProviderBusy:
        return TurnResult("refused", reason="busy")
    try:
        repo = rt.repo_for(owner)
        require_repository_owner(repo, owner, check_authoriser(rt))
    except ResearchNotAuthorised:
        slot.release_unused()
        return TurnResult("refused", reason="not_authorised")
    except Exception:
        slot.release_unused()
        raise
    est, reserved = pricing.reservation_amounts(TURN_RESERVATION)
    reservation = budget.Reservation(
        "lookup",
        reserved,
        est,
        rt.clock(),
        rt.config,
        pricing.PRICING_VERSION,
        "openai",
        getattr(model, "model", "unknown"),
        dict(TURN_RESERVATION),
        pricing.SAFETY_FACTOR,
        activity="conversation",
        charge_model=budget.USAGE_V2,
    )
    lookup_id = str(uuid4())
    try:
        repo.reserve_lookup(
            lookup_id,
            reservation,
            user_id=owner.user_id,
            assistant=assistant.key,
            reconcile=ResearchService(repo).seal_abandoned,
        )
    except budget.BudgetRefused as exc:
        slot.release_unused()
        return TurnResult("refused", reason=exc.reason)
    except Exception:
        slot.release_unused()
        raise

    # --- no provider call above this line: the turn's reservation is committed ---
    state = {"usage": {}, "checked": [], "calls": 0, "tools": 0}

    def loop(h):
        work = list(items)
        for _ in range(MAX_MODEL_CALLS):
            authorise_before_dispatch(rt, owner)  # refusal: settled not_sent if first
            # one more call must fit inside the reserved units (a full call's worth)
            per_call = {k: v // MAX_MODEL_CALLS for k, v in TURN_RESERVATION.items()}
            if not _within(_add(state["usage"], per_call), TURN_RESERVATION):
                raise ModelFailure("turn_limit")
            if not h.commit_dispatch():
                raise ModelFailure("cancelled")
            state["calls"] += 1
            try:
                step = model.respond(assistant.instructions, work, tools)
            except ModelFailure as exc:
                state["usage"] = _add(state["usage"], exc.usage)
                raise
            state["usage"] = _add(state["usage"], step.usage)
            if not step.wants_tools:
                if not step.text:
                    raise ModelFailure("empty_reply")
                return step.text
            for call in step.calls:
                state["tools"] += 1
                if state["tools"] > MAX_TOOL_CALLS:
                    result = {"status": "refused", "reason": "tool_limit"}
                else:
                    result = registry.call(call.name, call.arguments)
                    if call.name in CHECKED and CHECKED[call.name] not in state["checked"]:
                        state["checked"].append(CHECKED[call.name])
                work.append(
                    {
                        "type": "function_call",
                        "call_id": call.call_id,
                        "name": call.name,
                        "arguments": json.dumps(call.arguments),
                    }
                )
                work.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": _fit(result),
                    }
                )
        raise ModelFailure("turn_limit")

    out = slot.run(loop, deadline_s=TURN_DEADLINE_S, cancel=cancel)
    h = out.handle
    usage = state["usage"] or None
    st = budget.settle(
        pricing,
        reserved,
        est,
        operation="lookup",
        sent=bool(h is not None and h.sent),
        usage=usage,
        provider="openai",
        model=getattr(model, "model", "unknown"),
        lookup_id=lookup_id,
        charge_model=reservation.charge_model,
    )
    repo.settle_lookup(
        lookup_id, st, user_id=owner.user_id, assistant=assistant.key, at=out.ended_at or rt.clock()
    )
    common = {
        "lookup_id": lookup_id,
        "charge_basis": st.charge_basis,
        "estimated_usd": str(st.estimated_usd),
        "usage": dict(state["usage"]),
        "model_calls": state["calls"],
        "checked": tuple(state["checked"]),
    }
    now = rt.clock()
    if out.status != "completed":
        err = out.error
        if out.status in ("timeout", "cancelled"):
            reason = out.status
        elif isinstance(err, ModelFailure):
            reason = err.reason
        elif isinstance(err, ProviderFailure) and getattr(err, "reason", "") == "not_authorised":
            reason = "not_authorised"  # authorisation lost before dispatch: not sent
        else:
            reason = "model_failed"
        if reason not in MESSAGES:
            reason = "model_failed"
        thread.add(Turn("owner", text, now))
        thread.add(Turn("notice", owner_message(reason), now, status="failed"))
        return TurnResult("failed", reason=reason, **common)
    thread.add(Turn("owner", text, now))
    thread.add(Turn("lucy", out.value, now, checked=tuple(state["checked"])))
    return TurnResult("completed", reply=out.value, **common)


__all__ = [
    "MAX_MODEL_CALLS",
    "MAX_TOOL_CALLS",
    "MESSAGES",
    "TURN_DEADLINE_S",
    "TURN_RESERVATION",
    "TurnResult",
    "owner_message",
    "run_turn",
]
