"""Drafted challenges (CP9.6 Stage 3, plan §2.1 and §4A A).

Lucy calls the read-only ``draft_challenge`` tool only when the owner has made a concrete,
reassessable argument and wants it reconsidered. The tool records nothing: the server
checks the draft against the research the owner is looking at and, when it is valid,
starts the paid, independent reassessment automatically once Lucy's reply is saved
(R5: no card; the confirmation path, ledger and locks are unchanged; the C2b assessment
is unchanged).

Every draft has exactly one meaning:

* ``replace`` - instead of Lucy's adjustment on that area and side, the owner's value
  (her value does not also remain). Where she has no adjustment there, nothing can be
  replaced and the request is treated as ``add``;
* ``add`` - a separate reason not already in the research, in addition to her
  adjustments (the F3 rules on incremental rationale, overlap and category limits still
  decide whether it is valid).

Numbers are offered only where the research state permits them. Nothing here calculates
an estimate; the draft frames the question and never states Lucy's answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from diski9.match_research import effect_history as eh

from .collaboration import OWNER_KINDS, assessment_reserved_usd
from .research import ALL_KEYS, AREAS
from .xg_text import signed_xg

DRAFT_VERSION = "draft/1"
MAX_POINT = 400
MAX_SOURCE = 200
MAX_CONDITION = 200
MAX_ABS_VALUE = Decimal("1.00")  # a sanity bound only; the F3 limits decide validity
MAX_REASONING = 300
# K-9 repeat guard (CP9.7 Stage 2a, T-6): a returning argument names what is new in at
# least this many substantive words (labels, numbers and filler words excluded). A
# structural safeguard only: it cannot verify that the reasoning is genuinely new.
MIN_REASON_WORDS = 3
_FILLER = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "to",
        "of",
        "on",
        "in",
        "at",
        "for",
        "by",
        "with",
        "as",
        "is",
        "are",
        "be",
        "it",
        "this",
        "that",
        "i",
        "we",
        "you",
        "me",
        "us",
        "my",
        "our",
        "let",
        "lets",
        "let's",
        "just",
        "please",
        "so",
        "then",
        "now",
        "again",
        "still",
        "really",
        "ok",
        "okay",
        "agree",
        "agreed",
        "accept",
        "settle",
        "settled",
        "settling",
        "settlement",
        "compromise",
        "meet",
        "middle",
        "halfway",
        "half",
        "way",
        "split",
        "difference",
        "call",
        "it",
        "say",
        "go",
        "goal",
        "goals",
        "xg",
        "value",
        "number",
        "new",
        "reason",
        "point",
        "same",
        "instead",
    ]
)
_VALUE = re.compile(r"^[+\-−]?\d(\.\d{1,2})?$")

# the tool's schema (strict; see registry._validate)
PARAMETERS = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "area",
        "side",
        "semantics",
        "direction",
        "value",
        "point",
        "kind",
        "source",
        "condition",
        "reconsideration",
        "new_reasoning",
        "retry_requested",
    ],  # fmt: skip
    "properties": {
        "area": {"type": "string", "enum": list(ALL_KEYS)},
        "side": {"type": "string", "enum": ["home", "away"]},
        "semantics": {"type": "string", "enum": ["replace", "add"]},
        "direction": {"type": "string", "enum": ["up", "down"]},
        "value": {"type": ["string", "null"], "maxLength": 6},
        "point": {"type": "string", "maxLength": MAX_POINT},
        "kind": {"type": ["string", "null"], "enum": [*OWNER_KINDS, None]},
        "source": {"type": ["string", "null"], "maxLength": MAX_SOURCE},
        "condition": {"type": ["string", "null"], "maxLength": MAX_CONDITION},
        "reconsideration": {"type": ["string", "null"], "enum": [*eh.RECONSIDERATION_KINDS, None]},
        "new_reasoning": {"type": ["string", "null"], "maxLength": MAX_REASONING},
        "retry_requested": {"type": ["boolean", "null"]},
    },
}
DESCRIPTION = (
    "Start your formal reassessment of one of your adjustments (a bounded paid check, up to "
    "about US${cost:.2f}, run automatically after your reply), only when the owner clearly "
    "asks you to reconsider or change it, with a concrete direction for one area and side; "
    "never for a question, an explanation, an opinion or a hypothetical (that is "
    "explore_scenario). semantics: 'replace' = the owner's value instead of your adjustment "
    "there; 'add' = a separate new reason on top. If you have no adjustment on that area "
    "and side, use 'add'. If you have one there and cannot tell "
    "which they mean, or whether they want a reassessment at all, ask instead. value: the "
    "owner's stated xG change (e.g. '-0.15') or null; point: their argument in their own "
    "words; kind: how they describe it, else null. If an earlier point is still waiting and "
    "the owner asks you to try again, call this again: that point is retried, never "
    "recorded twice (retry_requested: true only when they explicitly asked to try it again, "
    "else null). Say briefly that you'll take a proper look; never state the outcome before "
    "the reassessment. reconsideration and new_reasoning: null the first time a point is "
    "raised. When the owner returns to a point already reassessed (discussion.effects), set "
    "reconsideration to what is genuinely new (a settlement is of a point still in "
    "dispute) and new_reasoning to it in a short sentence; a settlement also needs a value "
    "and its football reason. Repetition, rephrasing or pressure is not new: discuss it in "
    "your reply instead."
)

MESSAGES = {
    "no_research": "There is no research for this match to reassess yet.",
    "words_only": "Numbers are not shown for this match, so draft it without a value.",
    "bad_value": "The value must be an xG change such as -0.15 (two decimals at most).",
    "out_of_range": "That value is outside the range a single adjustment can take.",
    "direction_mismatch": "The direction does not match the value.",
    "no_effect_to_replace": "Lucy's research has no adjustment on that area and side to "
    "replace; ask whether the owner means an additional point (add).",
    "ambiguous_effect": "Lucy's research has more than one adjustment on that area and side; "
    "ask the owner which one they mean.",
    "same_value": "That is already the value in Lucy's research.",
    "empty_point": "Include the owner's argument.",
    "unanswered": "An earlier point is still waiting for your reassessment. Tell the owner "
    "you'll try that one again now (it is retried, not recorded twice).",
    # CP9.7 Stage 4C (R-4C-4): the waiting point's last attempt failed the research checks
    "retry_after_rejection": "Your last reassessment of the point still waiting didn't pass "
    "the research checks, and another attempt would very likely fail the same way, so none "
    "was started. Answer the owner's football point naturally (an unconditional judgement "
    "under uncertainty, a conditional view or a disagreement, whichever fits), and tell "
    "them plainly that to make it formal they can ask you to try the waiting point again; "
    "until then no figure is settled. Only if the owner explicitly asks you to try that "
    "point again, call this again with retry_requested true.",
    "frozen": "This discussion was based on research that has since been revised.",
    # K-9 (CP9.7 Stage 2a): returning to a point already reassessed. The message is in
    # plain football words (Lucy may say it as it stands); how to call the tool again is
    # in GUARD_HINT, never for the owner
    "repeat_without_new_reason": "We've already looked at this point together, so I won't "
    "start another reassessment for the same argument. If there's something new - fresh "
    "evidence, another consideration, or a reasoned way to settle it - tell me and I'll "
    "take another look; otherwise I'm happy to talk through where my view stands.",
    "settlement_without_value": "To settle it, give me the value you'd settle on.",
    "settlement_without_rationale": "Happy to try to settle it, but tell me the football "
    "reason behind that value, not only the number.",
    "already_settled": "We've already settled this one. Going over it again won't change "
    "it on its own; new evidence or a genuinely new consideration would.",
    "settlement_already_considered": "I've just looked at a settlement on this point, so "
    "another offer on its own won't change my view; new evidence or a genuinely new "
    "consideration would.",
}


def _up(x) -> str:
    """A reservation shown to the cent, rounded up (never understated)."""
    from decimal import ROUND_UP

    return f"{Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_UP)}"


def _xg(v: Decimal) -> str:
    return signed_xg(v)  # rounded first: a zero reads "0.00 xG" (CP9.6 enhancement I)


def _parse(value) -> Decimal | None:
    if value is None:
        return None
    s = str(value).strip().replace("−", "-")
    if not _VALUE.match(s):
        raise ValueError("bad_value")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("bad_value") from None


# For Lucy only (the tool result), never shown to the owner: how a returning point
# qualifies for another reassessment.
GUARD_HINT = (
    "No reassessment was started and nothing was charged. Reply conversationally in your "
    "own words, without tool or field names. Another reassessment of this effect needs "
    "reconsideration (new_evidence, new_consideration, clarification, reinterpretation, "
    "magnitude_argument, or settlement of a point still in dispute, with a value) and "
    "new_reasoning naming the new consideration in a short sentence."
)
GUARD_REASONS = ("repeat_without_new_reason", "settlement_without_value",
                 "settlement_without_rationale", "already_settled",
                 "settlement_already_considered")  # fmt: skip


@dataclass
class DraftOutcome:
    draft: dict | None
    problem: str | None = None
    retry: dict | None = None  # R5: the waiting argument the owner asked to try again

    def model_view(self) -> dict:
        if self.draft is None:
            msg = MESSAGES.get(self.problem, "The draft could not be offered.")
            out = {"status": "refused", "reason": self.problem, "message": msg}
            if self.problem in GUARD_REASONS:
                out["for_lucy"] = GUARD_HINT
            return out
        return {"status": "ok", "reassessment": "starts after your reply",
                "message": "Your reassessment starts automatically once your reply is saved "
                "(a separate bounded check). Say briefly that you'll take a proper look; do "
                "not describe the outcome yet."}  # fmt: skip


def validate(args: dict, view: dict | None, *, fixture_id: int, numbers: bool) -> DraftOutcome:
    """Check a ``draft_challenge`` call against the research the owner is looking at.
    ``view`` is the research view with its discussion (``service._with_discussion``)."""
    if not view or not view.get("available"):
        return DraftOutcome(None, "no_research")
    d = view.get("discussion") or {}
    if d.get("status") not in (None, "active"):
        return DraftOutcome(None, "frozen")
    if d.get("awaiting_assessment"):
        # R5: asking again retries the waiting point (never recorded twice)
        return DraftOutcome(None, "unanswered", retry=dict(d["awaiting_assessment"]))
    point = (args.get("point") or "").strip()
    if not point:
        return DraftOutcome(None, "empty_point")
    try:
        value = _parse(args.get("value"))
    except ValueError as exc:
        return DraftOutcome(None, str(exc))
    if value is not None and not numbers:
        return DraftOutcome(None, "words_only")
    if value is not None and abs(value) > MAX_ABS_VALUE:
        return DraftOutcome(None, "out_of_range")
    area, side, sem, direction = args["area"], args["side"], args["semantics"], args["direction"]
    current, ref, event_key = None, None, None
    effects = [f for f in view.get("factors") or ()
               if f.get("category") == area and f.get("side") == side]  # fmt: skip
    if sem == "replace" and not effects:
        # nothing to replace: a clear request for a value there is a new, separate effect
        # (S3 correction after the R1-R6 live session; no clarification turn needed)
        sem = "add"
    if sem == "replace":
        if len(effects) > 1:
            return DraftOutcome(None, "ambiguous_effect")
        eff = effects[0]
        current = Decimal(str(eff.get("value") or "0")).quantize(Decimal("0.01"))
        ref, event_key = eff.get("ref"), eff.get("event_key")
        if value is not None:
            if value == current:
                return DraftOutcome(None, "same_value")
            if (value > current) != (direction == "up"):
                return DraftOutcome(None, "direction_mismatch")
    elif value is not None and value != 0 and (value > 0) != (direction == "up"):
        return DraftOutcome(None, "direction_mismatch")
    reconsideration = args.get("reconsideration") or None
    reasoning = (args.get("new_reasoning") or "").strip() or None
    key = (area, side, event_key if sem == "replace" else None)
    problem = repeat_guard(_history(d, key), reconsideration, reasoning, value)
    if problem:
        return DraftOutcome(None, problem)
    anchor = view.get("anchor") or {}
    draft = {
        "v": DRAFT_VERSION,
        "fixture_id": int(fixture_id),
        "run_id": view.get("run_id"),
        "anchor": {"kind": anchor.get("kind"), "seq": anchor.get("seq")},
        "area": area,
        "side": side,
        "semantics": sem,
        "direction": direction,
        "value": None if value is None else f"{value:.2f}",
        "current": None if current is None else f"{current:.2f}",
        "research_ref": ref,
        "event_key": event_key,
        "point": point[:MAX_POINT],
        "kind": args.get("kind"),
        "source": ((args.get("source") or "").strip() or None),
        "condition": ((args.get("condition") or "").strip() or None),
        "reconsideration": reconsideration,
        "new_reasoning": None if reasoning is None else reasoning[:MAX_REASONING],
    }
    return DraftOutcome(draft)


def _history(discussion: dict, key: tuple) -> dict | None:
    """The recorded history of this effect on the active thread (``discussion.effects``
    from ``JudgementDesk.view``), or None when it has never been argued."""
    for h in (discussion or {}).get("effects") or ():
        e = h.get("effect") or {}
        if (e.get("category"), e.get("side"), e.get("event_key") or None) == key:
            return h
    return None


def substantive_words(text: str | None) -> int:
    """Words in ``text`` that are not numbers, labels or filler (structural, not semantic)."""
    words = re.findall(r"[a-z][a-z'-]*", (text or "").lower())
    return sum(1 for w in words if w not in _FILLER and len(w) > 2)


def repeat_guard(history: dict | None, reconsideration: str | None, reasoning: str | None,
                 value) -> str | None:  # fmt: skip
    """K-9 repeated-argument guard (CP9.7 Stage 2a, owner decision T-6). Deterministic and
    proportionate; returns a refusal reason or None. Nothing here judges whether the
    stated reasoning is genuinely new: it requires the reason to be stated, keeps a
    settlement from reopening a settled effect or repeating itself, and records the reason
    in the owner's argument. The validators, bands and limits decide every number.

    * first substantive round on an effect: no requirement (never blocked);
    * any later round: a reconsideration kind and a short reason in substantive words;
    * a settlement: only while the effect is unresolved, with a value and a reason, and
      not straight after a settlement Lucy already assessed without moving."""
    rounds = (history or {}).get("substantive_rounds") or 0
    if rounds == 0:
        return None  # a first substantive argument on an effect is never blocked
    if reconsideration is None or substantive_words(reasoning) < MIN_REASON_WORDS:
        if reconsideration == "settlement" and reasoning:
            return "settlement_without_rationale"
        return "repeat_without_new_reason"
    if reconsideration == "settlement":
        if history.get("status") == "resolved":
            return "already_settled"
        if value is None:
            return "settlement_without_value"
        if history.get("last_reconsideration") == "settlement" and not history.get(
                "last_settlement_accepted"):  # fmt: skip
            return "settlement_already_considered"
    return None


def rejected_in(session):
    """R-4C-4: whether a recorded attempt at a waiting argument was rejected, read from the
    conversation's notices (their owner-invisible diagnostic marks, R-4C-2)."""

    def rejected(fixture_id, argument_id) -> bool:
        # S6-R: every notice of the week's thread, not only the working window (a
        # rejection older than the latest 80 turns still requires an explicit retry)
        return f"diagnostic:argument:{argument_id}" in session.thread(fixture_id).marks

    return rejected


@dataclass
class DraftCollector:
    """The ``draft_challenge`` tool for one turn: validates each call and keeps the last
    valid draft for the server to reassess after the reply is saved."""

    view_for: object  # fixture id -> research view with discussion
    # R-4C-4: (fixture id, argument id) -> whether an attempt at that waiting point was
    # recorded as rejected (the notice's diagnostic marks); None = never known
    rejected: object = None
    draft: dict | None = None
    retry: dict | None = None  # R5: a waiting argument to try again (with its run)
    calls: list = field(default_factory=list)

    def __call__(self, fixture_id: int, numbers: bool, args: dict) -> dict:
        view = self.view_for(fixture_id)
        out = validate(args, view, fixture_id=fixture_id, numbers=numbers)
        self.calls.append(out.problem or "offered")
        if out.draft is not None:
            self.draft, self.retry = out.draft, None
        elif out.retry is not None:
            aid = out.retry.get("argument_id")
            if (self.rejected is not None and aid and self.rejected(fixture_id, aid)
                    and args.get("retry_requested") is not True):  # fmt: skip
                self.calls[-1] = "retry_after_rejection"
                return {"status": "refused", "reason": "retry_after_rejection",
                        "message": MESSAGES["retry_after_rejection"]}  # fmt: skip
            self.draft = None
            self.retry = {
                **out.retry,
                "run_id": (view or {}).get("run_id"),
                "thread_id": ((view or {}).get("discussion") or {}).get("thread_id"),
            }
        return out.model_view()


# ------------------------------------------------------------------- card words
def card_lines(draft: dict, *, home: str, away: str) -> dict:
    """The card's plain football wording: a question, the change, the owner's point and
    one short line for classification, source and condition."""
    team = home if draft["side"] == "home" else away
    area = AREAS.get(draft["area"], draft["area"])
    val = None if draft.get("value") is None else Decimal(draft["value"])
    cost = assessment_reserved_usd()
    if draft["semantics"] == "replace":
        cur = Decimal(draft["current"])
        title = f"Ask Lucy to reconsider {team}'s {area} adjustment?"
        if val is not None:
            change = (f"Now {_xg(cur)}; you suggest {_xg(val)} instead (replacing hers, net "
                      f"change {_xg(val - cur)}).")  # fmt: skip
        else:
            bigger = "higher" if draft["direction"] == "up" else "lower"
            change = f"Now {_xg(cur)}; you think it should be {bigger} (replacing hers)."
    else:
        title = f"Ask Lucy to consider a new {area} point for {team}?"
        if val is not None:
            change = f"You suggest {_xg(val)}, in addition to Lucy's adjustments."
        else:
            way = "up" if draft["direction"] == "up" else "down"
            change = f"You think {team}'s expected goals should go {way}, in addition to " \
                     "Lucy's adjustments."  # fmt: skip
    extra = []
    if draft.get("kind"):
        extra.append(OWNER_KINDS[draft["kind"]])
    if draft.get("source"):
        extra.append(f"Source: {draft['source']}")
    if draft.get("condition"):
        extra.append(f"Only if: {draft['condition']}")
    return {
        "title": title,
        "change": change,
        "point": draft["point"],
        "extra": " · ".join(extra),
        "cost": f"Paid check, about US${_up(cost)}. Lucy decides independently.",
    }


def argument_from(draft: dict, *, home: str, away: str, number: int) -> tuple[dict, dict]:
    """The owner's argument round built from the confirmed draft (never from client
    fields), and its target. Semantics are stated in words for Lucy's independent
    assessment; the suggested value is the owner's, never a target."""
    team = home if draft["side"] == "home" else away
    area = AREAS.get(draft["area"], draft["area"])
    val = None if draft.get("value") is None else Decimal(draft["value"])
    if draft["semantics"] == "replace":
        cur = Decimal(draft["current"])
        frame = (f"Instead of Lucy's {_xg(cur)} for {team} ({area}), the owner suggests "
                 + (f"{_xg(val)}" if val is not None else
                    ("a higher value" if draft["direction"] == "up" else "a lower value"))
                 + ", replacing her adjustment rather than adding to it.")  # fmt: skip
    else:
        frame = (f"The owner suggests a separate, additional {area} point for {team} ("
                 + (f"{_xg(val)}" if val is not None else
                    ("upward" if draft["direction"] == "up" else "downward"))
                 + "), in addition to Lucy's existing adjustments.")  # fmt: skip
    if draft.get("condition"):
        frame += f" Only if: {draft['condition']}."
    if draft.get("reconsideration") and draft.get("new_reasoning"):
        # K-9: the owner's stated reason for returning to this effect, recorded first in
        # the hash-chained argument (effect_history reads the label back)
        frame = eh.label(draft["reconsideration"], draft["new_reasoning"]) + " " + frame
    target = {"category": draft["area"], "side": draft["side"]}
    if draft["semantics"] == "replace" and draft.get("event_key"):
        target["event_key"] = draft["event_key"]
    element = {
        "id": f"A{number}.e1",
        "text": f"{frame} {draft['point']}"[:1500],
        "evidence_ids": [],
        "premises": [],
        **({"suggested_kind": draft["kind"]} if draft.get("kind") else {}),
        **({"external_reference": draft["source"]} if draft.get("source") else {}),
    }
    arg = {
        "kind": "argument",
        "id": f"A{number}",
        "target": target,
        "claim_summary": f"{frame} {draft['point']}"[:300],
        "elements": [element],
    }
    if val is not None:
        arg["suggested_value"] = f"{val:.2f}"
    return arg, target


__all__ = ["DESCRIPTION", "DRAFT_VERSION", "GUARD_HINT", "GUARD_REASONS", "PARAMETERS",
           "DraftCollector", "DraftOutcome",
           "argument_from", "card_lines", "rejected_in", "repeat_guard",
           "substantive_words", "validate"]  # fmt: skip
