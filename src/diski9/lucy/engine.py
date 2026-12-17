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
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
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
# CP9.8 K7 (P9-CP98-CAPACITY-RESIDUAL): each call's requested output (reasoning included,
# as the provider counts it) is bounded by what is left of the turn's output reservation,
# so four calls of the model's own 700 can no longer exceed 2,400 between them. The
# provider's smallest accepted ``max_output_tokens`` is the floor below which nothing is
# sent (the reserved-room rule already keeps at least 600 for any call that is sent).
PER_CALL_OUTPUT_TOKENS = 700  # the conversation model's own per-call maximum (unchanged)
OUTPUT_FLOOR_TOKENS = 16
# CP9.7 Stage 4F (C1): read-only tools whose identical call (same name and arguments) in
# the same turn returns the result already obtained instead of running again. Tools that
# record, propose, price or reassess anything are never reused, nor is portfolio_what_if
# (its own per-reply limit of two comparisons is kept exactly as accepted).
REUSABLE_TOOLS = frozenset({
    "portfolio_snapshot", "selection_value", "my_your_view",
    "research_findings", "resolve_fixture", "resolve_team", "fixture_facts", "standings",
    "head_to_head", "team_matches", "recent_form", "team_ratings", "store_coverage",
    "challenge_overview", "my_selections", "my_portfolio_review",
    "earlier_discussion"})  # fmt: skip
# CP9.8 K4: conservative pre-dispatch sizing. Characters per token by part of the request:
# the Stage 4A stress ratios (about 20% more tokens than the o200k measurement). An
# ESTIMATE used for admission, never a guaranteed provider token count.
SIZING_RATIOS = {"instructions": 4.15, "tools": 3.35, "output": 2.2, "other": 3.75}
# the adapter's own framing (tool-schema wrappers, item envelopes) is not visible here; K4's
# capacity test measured the engine-side estimate 0.7-1.3% below the stress count of the
# payload actually sent, so a 5% margin is added
SIZING_MARGIN = 1.05


def estimate_input_tokens(instructions: str, items: list, tools: list) -> int:
    """A conservative estimate of one request's input tokens (see ``SIZING_RATIOS``)."""
    import math

    r = SIZING_RATIOS
    n = len(instructions or "") / r["instructions"] + len(json.dumps(tools)) / r["tools"]
    for it in items:
        if isinstance(it, dict) and it.get("type") == "function_call_output":
            n += len(str(it.get("output") or "")) / r["output"]
        else:
            n += len(json.dumps(it, default=str)) / r["other"]
    return math.ceil(n * SIZING_MARGIN)


def _trim_recall(work: list, recall_calls: set) -> bool:
    """Withhold optional recall context (a prefetched excerpt, earlier_discussion results)
    before refusing a turn for its size. Never touches analytical tool results, the owner's
    words or the window. Returns whether anything was withheld."""
    from .recall import OMITTED, PREFETCH_PREFIX

    changed = False
    for i, it in enumerate(work):
        if it.get("role") == "developer" and str(it.get("content", "")).startswith(PREFETCH_PREFIX):
            work[i] = {"role": "developer", "content": PREFETCH_PREFIX + json.dumps(OMITTED)}
            changed = changed or it["content"] != work[i]["content"]
        elif it.get("type") == "function_call_output" and it.get("call_id") in recall_calls:
            out = json.dumps(OMITTED)
            if it.get("output") != out:
                work[i] = {**it, "output": out}
                changed = True
    return changed


_LOOKUP_TOOLS = ("resolve_fixture", "resolve_team")
_QUERY_WORD = re.compile(r"[^a-z0-9 ]+")


def _lookup_hint(name: str, outcome: str, args) -> str:
    """For a failed fixture or team lookup only: the query's words (team names; lower case,
    at most 40 characters) so a not-found result can be diagnosed afterwards. Nothing
    else from any tool call is ever recorded."""
    if name not in _LOOKUP_TOOLS or outcome == "ok" or not isinstance(args, dict):
        return ""
    q = _QUERY_WORD.sub(" ", str(args.get("query") or "").lower())
    q = " ".join(q.split())[:40]
    return f":q={q}" if q else ""


TURN_DEADLINE_S = 60.0
# the turn's reservation: four calls' worth of input (the window, the tool results) and
# output, settled on reported usage under usage_v2 (the reservation is a ceiling, never
# the charge). History: 24,000 input until CP9.7 Stage 4A (the instructions, the tool
# schemas and a portfolio snapshot filled it by a third call); 64,000 (US$0.19 reserved)
# until CP9.8 Stage B; now 108,000 (owner decision P9-CP98-B3-CAPACITY, 15 Dec 2026):
# 0.24 estimated, 0.30 reserved. Engineering headroom only - the window, tool result and
# prompt sizes, the call and tool limits and the output reservation are unchanged.
TURN_RESERVATION = {"openai_input": 108_000, "openai_output": 2_400}
# earlier turn reservations, recognised when existing ledger rows are classified (the
# rows themselves are never rewritten)
PREVIOUS_TURN_RESERVATIONS = ({"openai_input": 64_000, "openai_output": 2_400},)
# CP9.7 Stage 4C (R-4C-5): sent only with the turn's last permitted call
FINAL_CALL_NOTE = {
    "role": "developer",
    "content": "This is your last step for this reply: no further tools can be used. Answer "
    "now from the results you already have. If something you set out to check is still "
    "missing (for example a comparison that did not run), say plainly what you established "
    "and what remains unresolved; never give figures you did not receive and never imply an "
    "unfinished check succeeded. Do not ask the owner to send the same question again.",
}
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
    detail: str | None = None  # non-sensitive diagnostic code (logs only, never shown)
    message: str | None = None  # the owner-facing notice for a failed turn
    card: str | None = None  # Stage 3 / R5: a signed action started after the reply is saved
    scenario: dict | None = None  # R4: the owner's scenario arguments (recomputed by the web)
    # CP9.7 Stage 2c: the owner's Your View proposal request (source and areas only; the
    # web process resolves, checks and previews it)
    your_view: dict | None = None
    # S6-R: whether the exchange was saved to the week's history (None: nothing ran), and
    # when it was not, the sealed exchange for the web process (``lucy.unsaved``)
    saved: bool | None = None
    unsaved: str | None = None
    fixture_id: int | None = None  # CP9.8 Stage B: the match the turn ran on (set by the worker)
    # CP9.8 C3: for a runaway-guard refusal, when a turn can be admitted again (UTC)
    resume_at: datetime | None = None


_log = logging.getLogger(__name__)

# S6-R: the owner turn of a charged exchange carries its lookup id in ``checked`` (the
# owner bubble never shows it), so a saved exchange can be matched to its ledger lookup
# exactly, and an exchange is never saved twice. An internal identifier, not content.
LOOKUP_MARK = "lookup:"


def lookup_mark(lookup_id) -> str:
    return f"{LOOKUP_MARK}{lookup_id}"


# CP9.8 Stage B (D5): Talk marks, stored in ``checked`` like the lookup mark (internal
# identifiers, not content; no schema change). ``voice:spoken`` on an owner turn: the
# final recognised utterance of a spoken message. ``voice:heard:<n>`` on a notice: Lucy was
# interrupted and about ``n`` characters of the reply before it were delivered audibly.
SPOKEN_MARK = "voice:spoken"
HEARD_MARK = "voice:heard:"
INTERRUPTED_NOTE = " [interrupted here: the owner did not hear the rest of this reply]"
UNHEARD_NOTE = "[not heard: the owner interrupted before this reply was spoken]"


def heard_mark(chars: int) -> str:
    return f"{HEARD_MARK}{max(0, int(chars))}"


def heard_of(turn) -> int | None:
    """The delivered character count a notice records, or None."""
    for x in getattr(turn, "checked", None) or ():
        if isinstance(x, str) and x.startswith(HEARD_MARK):
            tail = x[len(HEARD_MARK) :]
            if tail.isdigit():
                return int(tail)
    return None


def _heard_map(turns) -> dict[int, int]:
    """id(Lucy turn) -> characters delivered, for replies an interruption notice follows."""
    out, last = {}, None
    for t in turns:
        if t.role == "lucy":
            last = t
        elif t.role == "notice" and last is not None:
            n = heard_of(t)
            if n is not None:
                out[id(last)] = n
                last = None
    return out


def _as_heard(text: str, heard: int | None) -> str:
    """What the model is told of an interrupted reply: only the part the owner heard, and
    that it was cut off. Never longer than the reply itself (no capacity growth)."""
    if heard is None or heard >= len(text):
        return text
    if heard <= 0 or len(text) <= len(INTERRUPTED_NOTE):
        return UNHEARD_NOTE[: len(text)]  # never longer than the reply it stands for
    keep = min(heard, len(text) - len(INTERRUPTED_NOTE))
    return text[:keep].rstrip() + INTERRUPTED_NOTE


def lookup_of(turn) -> str | None:
    """The lookup id an owner turn was charged under, or None."""
    for x in getattr(turn, "checked", None) or ():
        if isinstance(x, str) and x.startswith(LOOKUP_MARK):
            return x[len(LOOKUP_MARK) :]
    return None


# owner-facing wording for refusals and failures (no codes, no diagnostics). Failure
# wording names what went wrong on our side and never blames the question (Stage 2
# live finding); whether the attempt used allowance is added from the settlement.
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
    "duplicate": "You sent the same message while Lucy was still answering it, so it wasn't "
    "sent a second time and nothing extra was charged.",
    "budget": "This month's AI allowance has been reached, so Lucy can't reply now. Viewing "
    "football data and ratings still works.",
    "daily_limit": "Today's conversation limit has been reached. Try again tomorrow.",
    "runaway_guard": "That's a lot of messages in a few minutes. Give it a moment and try again.",
    "fact_check_running": "Lucy is still finishing another request. Try again shortly.",
    "timeout": "Lucy took too long to answer. Please try again.",
    "cancelled": "Stopped.",
    "model_failed": "Lucy couldn't get an answer from the AI service just now. Please try "
    "again in a moment.",
    "model_not_offline": "Lucy is unavailable in this environment.",
    # CP9.7 Stage 4C (R-4C-5, package D): a limit that the same question would very likely
    # meet again is never answered with "send it again"; a narrower question is offered
    "turn_limit": "Lucy couldn't finish that answer within one reply. That's a limit on our "
    "side, not a problem with your question. Asking the same thing again would probably stop "
    "at the same point, so try one part at a time (for example, one comparison per message).",
    "incomplete": "Lucy's answer was longer than one reply allows, so it isn't shown. Asking "
    "for a shorter answer, or one part at a time, will usually work.",
    "empty_reply": "Lucy didn't produce an answer that time. Nothing was changed; you can ask "
    "again.",
    "tool_failed": "Lucy couldn't read the football data she needed for that answer. Please "
    "try again.",
    # CP9.8 Stage B (D7): the owner spoke over Lucy, so this turn stopped before any further
    # step; the new words are answered next (never an error on the owner's side)
    "superseded": "You moved on, so Lucy stopped that answer and picked up your new point.",
    # CP9.8 C1: a spoken turn arrived before Talk knew which match is selected (nothing ran)
    "no_context": "Lucy couldn't confirm which match is selected, so she didn't answer. "
    "Nothing was charged. Choose the match on screen, then ask again.",
}
CHARGED_NOTE = " This attempt still used a small amount of the month's AI allowance."
# internal failure codes -> the owner-facing reason (the code itself goes to the log)
FAILURE_REASONS = {
    "turn_limit": "turn_limit",
    "incomplete": "incomplete",
    "empty_reply": "empty_reply",
    "bad_tool_arguments": "tool_failed",
    "provider_failed": "model_failed",
    "superseded": "superseded",
}


def owner_message(reason: str | None, *, charged: bool = False) -> str:
    text = MESSAGES.get(reason or "", MESSAGES["model_failed"])
    return text + CHARGED_NOTE if charged else text


_CODE = re.compile(r"[a-z][a-z0-9_]{0,31}")


def _code(value) -> str:
    """A tool's status or reason as a log-safe code; anything that is not a plain code
    (free text, values) is logged as ``other``."""
    v = str(value)
    return v if _CODE.fullmatch(v) else "other"


def _budget_units(units: dict) -> dict:
    """Usage as it counts against the turn's reserved units: cached input is input (it is
    cheaper, but the reservation does not distinguish it). Before Stage 2's live finding,
    a cached-input key absent from the reservation made every further call look over the
    limit, so a turn that needed a tool after a prompt-cache hit always ended at the turn
    limit."""
    out = dict(units or {})
    cached = out.pop("openai_cached_input", 0)
    if cached:
        out["openai_input"] = out.get("openai_input", 0) + cached
    return out


def _items(
    assistant: Assistant,
    context: MatchContext | None,
    session: Session,
    text: str,
    registry,
    mode: str = "chat",
    recall=None,
) -> list[dict]:
    """The model's input: trusted context first, then the thread's window, then the
    owner's message. K4: the index of this research week's other discussions is part of the
    context, and an earlier match the owner names is attached as a labelled conversation
    record (never current analysis)."""
    ctx = {
        "match_in_context": context.model_view() if context else None,
        "tools_available": registry.names,
        "recent_matches_discussed": len(session.recent_matches()),
    }
    if recall is not None:
        ctx["earlier_discussions"] = recall.index()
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
    if recall is not None:
        from .recall import PREFETCH_PREFIX

        attached = recall.prefetch(text)
        if attached:
            items.append(
                {
                    "role": "developer",
                    "content": PREFETCH_PREFIX + json.dumps(attached, default=str),
                }
            )
    thread = session.thread()
    heard = _heard_map(thread.turns)  # CP9.8 (D5): interrupted replies as actually heard
    from .sessions import TALK_HISTORY_CHARS, TALK_HISTORY_TURNS

    window = thread.history(TALK_HISTORY_TURNS, TALK_HISTORY_CHARS) if mode == "talk" \
        else thread.history()  # fmt: skip
    for t in window:
        content = t.text if t.role == "owner" else _as_heard(t.text, heard.get(id(t)))
        items.append({"role": "user" if t.role == "owner" else "assistant", "content": content})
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
    drafts=None,
    scenarios=None,
    fact_check=None,
    your_view=None,
    market=None,
    sink=None,
    superseded=None,
    owner_marks: tuple[str, ...] = (),
    history=None,
) -> TurnResult:
    """Run one turn and record it in the session's current thread. ``research`` and
    ``owner_tools`` (CP9.6-E) are supplied by the trusted service for this owner;
    ``drafts`` (Stage 3) is the read-only ``draft_challenge`` collector, if offered.

    CP9.8 Stage B (Talk; all three default to the text behaviour): ``sink`` streams the
    turn's model calls (:class:`model.StreamSink`) and receives the validated reply;
    ``superseded`` is checked before every dispatch and every tool execution - once true,
    nothing further is sent or run (a call already sent finishes, so its usage is reported
    and settled exactly; the existing cancel token is not used for this because it ends
    the wait early and leaves the in-flight call's usage unreported); ``owner_marks`` are
    added to the owner turn's marks (``voice:spoken``)."""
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
            drafts,
            scenarios,
            fact_check,
            your_view,
            market,
            sink,
            superseded,
            tuple(owner_marks or ()),
            history,
        )


def _locked_turn(rt, owner, session, text, model, store, assistant, cancel,
                 research=None, owner_tools=None, drafts=None, scenarios=None,
                 fact_check=None, your_view=None, market=None, sink=None,
                 superseded=None, owner_marks=(), history=None) -> TurnResult:  # fmt: skip
    context = None
    if session.active is not None:
        try:
            context = resolve_context(store, session.active)
        except ContextError:
            context = None  # e.g. the match kicked off: facts-only conversation
    recall = None
    if assistant.key == "lucy":  # K4: read-only memory of this research week (Lucy only)
        from .recall import Recall

        rows = None
        if history is not None:
            bound = history.bind(owner.user_id, assistant.key)  # the owner's own rows only

            def rows(fid, bound=bound):
                return bound.load_week().get(int(fid)) or []

        recall = Recall(session, store, active=session.active, rows=rows)
    registry = build_registry(store, context, research=research, owner_tools=owner_tools,
                              drafts=drafts, scenarios=scenarios,
                              fact_check=fact_check, your_view=your_view,
                              market=market, recall=recall)  # fmt: skip
    tools = registry.describe()
    thread = session.thread()
    # CP9.8 K3: the mode (a spoken turn is Talk) and the owner's private profile shape the
    # instructions; the profile is Lucy's only, read from the launcher's trusted path
    mode = "talk" if SPOKEN_MARK in owner_marks else "chat"
    profile = None
    if assistant.key == "lucy":
        from .owner_profile import for_owner

        profile = for_owner(owner.user_id)
    instructions = assistant.instructions_for(mode, profile)
    items = _items(assistant, context, session, text, registry, mode, recall)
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
        # C3: a spoken turn admits against the Talk threshold of the one owner-level count
        channel="voice" if SPOKEN_MARK in owner_marks else "text",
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
        return TurnResult("refused", reason=exc.reason,
                          resume_at=getattr(exc, "resume_at", None))  # fmt: skip
    except Exception:
        slot.release_unused()
        raise

    # --- no provider call above this line: the turn's reservation is committed ---
    state = {"usage": {}, "checked": [], "calls": 0, "tools": 0, "names": [],
             "recall_calls": set(), "trimmed": 0, "sizing": [], "assumed": {},
             "unknown": 0, "bounds": [], "overrun": 0}  # fmt: skip
    per_call_out = int(getattr(model, "max_output_tokens", 0) or PER_CALL_OUTPUT_TOKENS)

    def admitted() -> dict:
        """What the turn has used, for admitting its next call: the reported usage plus,
        for any sent call whose usage is unknown, its whole estimate and requested output
        (K7: an unknown is never counted as zero)."""
        return _add(_budget_units(state["usage"]), state["assumed"])

    def record(usage: dict | None, est: int, bound: int) -> None:
        units = usage or {}
        if not units:  # sent, usage missing or malformed: assume the worst it could be
            state["unknown"] += 1
            state["assumed"] = _add(state["assumed"],
                                    {"openai_input": est, "openai_output": bound})  # fmt: skip
            return
        state["usage"] = _add(state["usage"], units)
        if int(units.get("openai_output", 0)) > bound:
            state["overrun"] += 1  # the provider exceeded the requested bound: charged in full

    reused: dict = {}  # Stage 4F (C1): (name, arguments) -> result, this turn only
    started = time.monotonic()

    def loop(h):
        work = list(items)
        for i in range(MAX_MODEL_CALLS):
            final = i == MAX_MODEL_CALLS - 1
            if superseded is not None and superseded():
                raise ModelFailure("superseded")  # before this dispatch: nothing more sent
            authorise_before_dispatch(rt, owner)  # refusal: settled not_sent if first
            # one more call must fit inside the reserved units (a full call's worth)
            per_call = {k: v // MAX_MODEL_CALLS for k, v in TURN_RESERVATION.items()}
            if not _within(_add(admitted(), per_call), TURN_RESERVATION):
                raise ModelFailure("turn_limit", detail=f"reserved_room_call_{state['calls'] + 1}")
            # K7: this call's output is bounded by what is left of the output reservation
            left = TURN_RESERVATION["openai_output"] - admitted().get("openai_output", 0)
            bound = min(per_call_out, left)
            if bound < OUTPUT_FLOOR_TOKENS:
                n = state["calls"] + 1
                raise ModelFailure("turn_limit", detail=f"output_allowance_call_{n}")
            # K4: the request itself, conservatively sized before it is sent, must also fit
            # what is left of the reservation; optional recall is withheld first, analytical
            # results never; otherwise nothing is sent (no automatic retry)
            payload = work + [FINAL_CALL_NOTE] if final else work
            used = admitted().get("openai_input", 0)
            room = TURN_RESERVATION["openai_input"] - used
            est_next = estimate_input_tokens(instructions, payload, tools)
            if est_next > room and _trim_recall(work, state["recall_calls"]):
                state["trimmed"] += 1
                payload = work + [FINAL_CALL_NOTE] if final else work
                est_next = estimate_input_tokens(instructions, payload, tools)
            if est_next > room:
                n = state["calls"] + 1
                raise ModelFailure("turn_limit", detail=f"estimated_input_call_{n}")
            if not h.commit_dispatch():
                raise ModelFailure("cancelled")
            state["calls"] += 1
            state["bounds"].append(bound)
            try:
                # R-4C-5: the last permitted call is kept for the reply - no further tool
                # may be called, so the owner gets an answer from what is established
                step = model.respond(instructions,
                                     work + [FINAL_CALL_NOTE] if final else work, tools,
                                     final=final, max_output_tokens=bound,
                                     **({"sink": sink} if sink is not None else {}))  # fmt: skip
            except ModelFailure as exc:
                record(exc.usage, est_next, bound)
                raise
            except Exception:
                record(None, est_next, bound)  # sent; what it used is unknown
                raise
            record(step.usage, est_next, bound)
            reported = _budget_units(step.usage or {}).get("openai_input", 0)
            state["sizing"].append([est_next, reported])  # K7 calibration evidence
            if reported > est_next:
                _log.info("lucy sizing: reported input above the estimate (%s > %s)",
                          reported, est_next)  # fmt: skip
            if not step.wants_tools:
                if not step.text:
                    raise ModelFailure("empty_reply")
                if sink is not None and not (superseded is not None and superseded()):
                    reply = getattr(sink, "reply", None)
                    if reply is not None:
                        reply(step.text)  # the validated, complete reply (Talk)
                return step.text
            if final:  # a tool asked for on the reply-only call is never run (R-4C-5)
                raise ModelFailure("turn_limit", detail="final_call_tool_request")
            for call in step.calls:
                if superseded is not None and superseded():
                    raise ModelFailure("superseded")  # no tool runs for a superseded turn
                key = None
                if call.name in REUSABLE_TOOLS:
                    key = (call.name, json.dumps(call.arguments, sort_keys=True, default=str))
                if key is not None and key in reused:
                    result, again = reused[key], True  # same call this turn: not run again
                else:
                    again = False
                    state["tools"] += 1
                    if state["tools"] > MAX_TOOL_CALLS:
                        result = {"status": "refused", "reason": "tool_limit"}
                    else:
                        result = registry.call(call.name, call.arguments)
                        if call.name in CHECKED and CHECKED[call.name] not in state["checked"]:
                            state["checked"].append(CHECKED[call.name])
                        if key is not None:
                            reused[key] = result
                fitted = _fit(result)
                # name, outcome and size only (registry names and status codes; no content);
                # a failed lookup adds its team words (Stage 4F)
                outcome = _code(result.get("reason") or result.get("status") or "ok"
                                if isinstance(result, dict) else "ok")  # fmt: skip
                name = call.name if call.name in registry.names else "unknown_tool"
                hint = _lookup_hint(name, outcome, call.arguments)
                state["names"].append(
                    f"{name}:{'reused' if again else outcome}:{len(fitted)}{hint}"
                )
                if call.name == "earlier_discussion":
                    state["recall_calls"].add(call.call_id)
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
                        "output": fitted,
                    }
                )
        raise ModelFailure("turn_limit", detail=f"model_calls_{MAX_MODEL_CALLS}")

    out = slot.run(loop, deadline_s=TURN_DEADLINE_S, cancel=cancel)
    h = out.handle
    usage = state["usage"] or None
    if state["unknown"] and usage is not None and _within(_budget_units(usage), TURN_RESERVATION):
        # K7: a sent call's usage is unknown, so the reported part understates the turn:
        # settle as unknown (the whole reservation), as a wholly unreported turn is -
        # unless what was reported is already above it (then that, in full)
        usage = None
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
    diag = {
        "lookup": lookup_id,
        "fixture": context.fixture_id if context else None,
        "history": len(items) - 2,
        "calls": state["calls"],
        "tools": list(state["names"]),
        "usage": dict(state["usage"]),
        "basis": st.charge_basis,
        "ms": int((time.monotonic() - started) * 1000),
        "sizing": list(state["sizing"]),  # K4: [estimated, reported] input per call
        "out_bounds": list(state["bounds"]),  # K7: requested output per call (numbers)
        "unknown_usage": state["unknown"],  # K7: sent calls whose usage was not reported
        "output_overrun": state["overrun"],  # K7: calls reported above their output bound
        "recall_trimmed": state["trimmed"],
    }
    if out.status != "completed":
        err = out.error
        detail = None
        if out.status in ("timeout", "cancelled"):
            reason = detail = out.status
        elif isinstance(err, ModelFailure):
            detail = err.reason + (f":{err.detail}" if err.detail else "")
            reason = FAILURE_REASONS.get(err.reason, err.reason)
        elif isinstance(err, ProviderFailure) and getattr(err, "reason", "") == "not_authorised":
            reason = detail = "not_authorised"  # authorisation lost before dispatch: not sent
        else:
            reason, detail = "model_failed", f"error:{type(err).__name__}"
        if reason not in MESSAGES:
            reason = "model_failed"
        charged = st.charge_basis != "not_sent" and st.cap_relevant_usd > 0
        message = owner_message(reason, charged=charged)
        _log.warning("lucy turn failed reason=%s detail=%s %s", reason, detail,
                     json.dumps(diag, default=str, sort_keys=True))  # fmt: skip
        thread.add(Turn("owner", text, now, checked=(lookup_mark(lookup_id), *owner_marks)))
        thread.add(Turn("notice", message, now, status="failed"))
        return TurnResult("failed", reason=reason, detail=detail, message=message, **common)
    _log.info("lucy turn completed %s", json.dumps(diag, default=str, sort_keys=True))
    thread.add(Turn("owner", text, now, checked=(lookup_mark(lookup_id), *owner_marks)))
    thread.add(Turn("lucy", out.value, now, checked=tuple(state["checked"])))
    return TurnResult("completed", reply=out.value, **common)


__all__ = [
    "CHARGED_NOTE",
    "FAILURE_REASONS",
    "MAX_MODEL_CALLS",
    "MAX_TOOL_CALLS",
    "MESSAGES",
    "TURN_DEADLINE_S",
    "TURN_RESERVATION",
    "TurnResult",
    "owner_message",
    "run_turn",
]
