"""Inline confirmation cards in Lucy's conversation (CP9.6 Stage 3, plan §2.1, §4A A-D).

Cards are offered under a saved Lucy-side turn and carry signed tokens (:mod:`.confirm`).
Three kinds of consequential action stay distinct:

* **a paid reassessment** (``challenge``, and ``retry`` of an argument whose assessment
  did not complete): Lucy independently reassesses the owner's point;
* **a proposed revision** (``decide``): approve or decline a formal change to her research;
* **a recorded agreement** (``agree``): with the discussed view, naming every condition.

None of them applies anything to Your View, selections, bets or portfolios (CP9.7).

This module builds tokens and words. It records nothing; the service runs confirmed
actions under the conversation guard and the desk's own safeguards.
"""

from __future__ import annotations

from contextlib import suppress
from decimal import Decimal

from . import confirm
from .challenges import _up, _xg, card_lines
from .collaboration import assessment_reserved_usd
from .research import AREAS

# CP9.7 Stage 4C (R-4C-3): one voice (the notice speaks about Lucy, never "my ... her"),
# and no invitation to repeat a paid attempt that would likely fail the same way. A
# transient failure may be tried again; a rejected one is discussed instead.
FAILED_NOTICE = (
    "Your point is recorded, but Lucy's reassessment didn't complete{why}. Nothing was "
    "changed. You can ask her to try again."
)
REJECTED_NOTICE = (
    "Your point is recorded, but Lucy's reassessment didn't pass the research checks, so "
    "nothing was changed: no number moved and nothing was validated. You can still talk it "
    "through with her: what's established, what's uncertain, and what would change her "
    "view. Another formal reassessment of the same point is only worthwhile with new "
    "evidence or new reasoning."
)
WHY = {
    "budget": " (the AI allowance couldn't cover it)",
    "insufficient_allowance": " (the AI allowance couldn't cover it)",
    "provider_busy": " (the AI service was busy)",
    "timeout": " (it took too long)",
    "already_used": " (that confirmation had already been used)",
}
CHARGED = " This attempt still used a small amount of the month's AI allowance."
STALE = "That card is out of date, so nothing was done. Here is the latest view."
OUTCOMES = {
    "challenge_started": "Lucy is reassessing your point.",
    "challenge_returned": "That point was already recorded; nothing was repeated.",
    "retry_started": "Lucy is trying the reassessment again.",
    "retry_answered": "Lucy has already answered that point.",
    "busy": "Lucy is already reassessing this.",
    "agreed": "Your agreement with the discussed view is recorded. Nothing is applied to "
    "Your View.",
    "agree_returned": "Your agreement was already recorded.",
    "approved": "Revision approved. Lucy's research now uses it.",
    "declined": "Revision declined. Lucy's research is unchanged.",
    "decided_already": "That revision has already been decided.",
    "insufficient_allowance": "The AI allowance left this month can't cover a reassessment "
    "(up to US${needed:.2f}).",
    "frozen": "This discussion was based on research that has since been revised.",
    "context_changed": "You've moved to another match, so nothing was done.",
    "invalid": "That card can't be used. Nothing was done.",
    "unavailable": "Confirmations aren't available just now. Nothing was done.",
}


def action_token(
    view: dict,
    *,
    user_id: str,
    fixture_id: int,
    reply_seq: int,
    draft: dict | None = None,
    retry: dict | None = None,
) -> str | None:
    """R5: the signed action the server starts itself once Lucy's reply is saved: a new
    challenge (from a draft) or a retry of the waiting argument. Its nonce is derived from
    the owner, match, saved reply and target, so delivering the same reply twice yields
    the same argument and the same single-use ledger identifier."""
    if draft is not None:
        n = confirm.action_nonce(user_id, fixture_id, reply_seq, "challenge",
                                 confirm.draft_hash(draft))  # fmt: skip
        d = (view or {}).get("discussion") or {}
        return confirm.mint(act="challenge", user_id=user_id, fixture_id=fixture_id,
                            reply_seq=reply_seq, run_id=draft["run_id"],
                            thread_id=d.get("thread_id"), parent=d.get("last_hash"),
                            draft=draft, nonce=n)  # fmt: skip
    if retry is not None and retry.get("argument_id") and retry.get("run_id"):
        n = confirm.action_nonce(user_id, fixture_id, reply_seq, "retry", retry["argument_id"])
        return confirm.mint(act="retry", user_id=user_id, fixture_id=fixture_id,
                            reply_seq=reply_seq, run_id=retry["run_id"],
                            thread_id=retry.get("thread_id"), parent=retry.get("round_hash"),
                            argument_id=retry["argument_id"], nonce=n)  # fmt: skip
    return None


# what the owner is told when an automatic reassessment could not start (first person,
# no codes; nothing was recorded twice or charged in any of these cases)
NOT_STARTED = {
    "context_changed": "You moved to another match before I could start, so I haven't "
    "reassessed that point. Ask me again here if you'd like me to.",
    "stale": "The conversation moved on before I could start, so I haven't reassessed "
    "that point. Ask me again if you'd like me to.",
    "frozen": "My research for this match has been revised since we discussed it, so I "
    "haven't reassessed that point against the old version.",
    "invalid": "I couldn't start the reassessment just now. Nothing was charged.",
    "unavailable": "I couldn't start the reassessment just now. Nothing was charged.",
    "retry_answered": "I've already answered that point above.",
}


def follow_up_tokens(view: dict, result: dict, *, user_id: str, fixture_id: int,
                     reply_seq: int) -> list[str]:  # fmt: skip
    """The cards under a completed assessment. S6C single-card correction (owner-approved
    15 Dec 2026): exactly ONE actionable card per reassessment, "Accept Lucy's
    reassessment?", built on an existing approval action:

    * A. the assessment proposed a research revision: the approve-revision action only
      (no agreement card beside it; declining stays available in the Research panel);
    * B. otherwise, a changed discussed view not yet agreed: the record-agreement action
      (its conditions, if any, travel with it).

    "Not now" writes nothing. Agreement never approves a revision, a revision is never
    approved without its own card, and neither applies anything to Your View."""
    out: list[str] = []
    run_id = (view or {}).get("run_id")
    d = (view or {}).get("discussion") or {}
    common = {"user_id": user_id, "fixture_id": fixture_id, "reply_seq": reply_seq,
              "run_id": run_id}  # fmt: skip
    if result.get("outcome") != "assessed":
        # R5: no retry card; asking again in conversation retries the waiting point
        return out
    rev = result.get("revision")
    if rev is not None:  # A: the revision decides the accepted position
        out.append(confirm.mint(act="decide", revision=int(rev), decision="approved",
                                **common))  # fmt: skip
        return out
    if d.get("active") and not d.get("agreed_current"):  # B
        out.append(confirm.mint(act="agree", thread_id=d.get("thread_id"),
                                parent=d.get("last_hash"), snapshot=d.get("snapshot_hash"),
                                **common))  # fmt: skip
    return out


def number_line(number: dict | None, *, home: str, away: str) -> str:
    """One plain sentence saying whether Lucy's number for the challenged adjustment
    stayed or changed (owner refinement R3): stated in conversation, not as a label."""
    if not number:
        return ""
    try:
        before, after = Decimal(number["before"]), Decimal(number["after"])
    except (KeyError, TypeError, ArithmeticError):
        return ""
    team = home if number.get("side") == "home" else away
    area = AREAS.get(number.get("category"), number.get("category") or "")
    if after == before:
        return f"So I'm keeping {team}'s {area} adjustment at {_xg(after)}."
    yours = number.get("suggested")
    tail = f"; you suggested {_xg(Decimal(yours))}" if yours not in (None, "") else ""
    return (f"So I'd now put {team}'s {area} adjustment at {_xg(after)} "
            f"(it was {_xg(before)}{tail}).")  # fmt: skip


def result_turn(result: dict, *, home: str = "the home side",
                away: str = "the away side") -> tuple[str, str, str]:  # fmt: skip
    """``(role, text, status)`` for the conversation turn that reports an assessment:
    Lucy's own words, then one plain sentence on whether the number changed. No outcome
    label (owner refinement R3: conversation, not a report)."""
    oc = result.get("outcome")
    charged = Decimal(str(result.get("charged_usd") or 0)) > 0
    if oc == "assessed":
        a = result.get("assessment") or {}
        text = (a.get("rationale") or a.get("outcome") or "I've reassessed your point.").strip()
        line = number_line(result.get("number"), home=home, away=away)
        if line:
            text += f"\n\n{line}"
        if result.get("revision") is not None:
            text += ("\n\nThis rests on evidence in my research, so I've proposed it as a "
                     "formal revision. It only takes effect if you accept it.")  # fmt: skip
        return "lucy", text, "ok"
    if oc in ("answered", "busy"):
        return "", "", ""  # nothing to report: already answered, or in flight elsewhere
    if oc == "rejected":
        return "notice", REJECTED_NOTICE + (CHARGED if charged else ""), "failed"
    why = WHY.get(result.get("reason") or oc, "")
    text = FAILED_NOTICE.format(why=why) + (CHARGED if charged else "")
    return "notice", text, "failed"


def revision_lines(changes, *, home: str, away: str) -> list[tuple[str, str]]:
    """``[(team - area, before -> after), ...]`` for a revision card; empty when the
    change is not known here (for example after a restart): the card then shows its
    heading only, and the findings panel still lists the pending revision."""
    out = []
    for c in changes or ():
        try:
            before, after = Decimal(str(c["before"])), Decimal(str(c["after"]))
        except Exception:  # noqa: BLE001 - not shown rather than shown wrongly
            continue
        team = home if c.get("side") == "home" else away
        area = AREAS.get(c.get("category"), c.get("category"))
        out.append((f"{team} — {area}", f"{_xg(before).removesuffix(' xG')} → {_xg(after)}"))
    return out


def current_state(claims: dict, view: dict | None, latest_seq: int | None) -> str | None:
    """What an unused card would meet if confirmed now, read from the authoritative
    state, so the conversation never shows a button that can no longer act: ``None``
    (still actionable) or the state to show instead. Confirmation remains the authority:
    it re-checks everything under the conversation guard."""
    if latest_seq is not None and claims.get("seq") != latest_seq:
        return "stale"  # a newer Lucy reply: confirmation refuses this card
    act = claims["act"]
    if act == "decide":
        for r in (view or {}).get("revisions") or ():
            if r.get("seq") == claims.get("rev") and r.get("decision"):
                return r["decision"]  # approved or declined, in either place
        return None
    d = (view or {}).get("discussion") or {}
    if act == "agree":
        if d.get("agreed_current") and d.get("last_hash") == claims.get("parent"):
            return "agreed"
        if (d.get("status") != "active" or d.get("last_hash") != claims.get("parent")
                or d.get("snapshot_hash") != claims.get("snap")):  # fmt: skip
            return "stale"
        return None
    if act == "retry":
        w = d.get("awaiting_assessment") or {}
        return None if w.get("argument_id") == claims.get("arg") else "answered"
    if (
        claims.get("thr")
        and d.get("thread_id") == claims["thr"]
        and (d.get("last_hash") != claims.get("parent"))
    ):
        return "stale"  # the discussion has moved on since this card was offered
    return None


ACCEPT_TITLE = "Accept Lucy's reassessment?"
ACCEPT_GO = "Accept reassessment"
ACCEPT_REVISION = (
    "Accepting saves this as an approved revision of Lucy's research. Your "
    "original sealed research stays available. Your View is not changed."
)
ACCEPT_AGREEMENT = (
    "Accepting records your agreement with Lucy's reassessed view. Lucy's "
    "research is not changed. Your View is not changed."
)
ACCEPT_CONDITIONAL = (
    "Your agreement holds only if these conditions hold; while they're "
    "open, this view can't be applied to Your View."
)
LATER_REVISION = (
    "Not now. Nothing was saved; you can still approve or decline this "
    "revision in the Research panel."
)
LATER_AGREEMENT = "Not now. Nothing was recorded."


def assessment_lines(number: dict | None, *, home: str, away: str) -> list[tuple[str, str]]:
    """``[(team - area, "Before … · You suggested … · Lucy now …")]`` for a reassessment
    card, from the assessment's own figures; empty when they are not known here (after a
    restart): the card then falls back to the revision's change, or its heading."""
    try:
        before, after = Decimal(str(number["before"])), Decimal(str(number["after"]))
    except Exception:  # noqa: BLE001 - not shown rather than shown wrongly
        return []
    team = home if number.get("side") == "home" else away
    area = AREAS.get(number.get("category"), number.get("category"))
    parts = [f"Before {_xg(before)}"]
    sug = number.get("suggested")
    if sug not in (None, ""):
        with suppress(ArithmeticError):
            parts.append(f"You suggested {_xg(Decimal(str(sug)))}")
    parts.append(f"Lucy now {_xg(after)}")
    return [(f"{team} — {area}", " · ".join(parts))]


def describe(claims: dict, *, home: str, away: str, view: dict | None,
             changes=None, number: dict | None = None) -> dict:  # fmt: skip
    """The card's words for rendering (from the verified token's claims). A ``decide`` or
    ``agree`` card in the conversation is the single reassessment card."""
    act = claims["act"]
    if act == "challenge":
        return {"act": act, **card_lines(claims["draft"], home=home, away=away),
                "go": "Ask Lucy to reassess", "no": "Not now"}  # fmt: skip
    if act == "retry":
        return {"act": act, "title": "Ask Lucy to try the reassessment again?",
                "change": "Your point stays as it is; it isn't recorded twice.",
                "cost": f"Paid check, about US${_up(assessment_reserved_usd())}. Lucy decides "
                "independently.", "go": "Try again", "no": "Not now"}  # fmt: skip
    lines = assessment_lines(number, home=home, away=away)
    if act == "decide":  # A: an evidence-based reassessment proposed a revision
        return {"act": act, "title": ACCEPT_TITLE, "go": ACCEPT_GO, "no": "Not now",
                "decision": claims["dec"], "kind": "revision",
                "changes": lines or revision_lines(changes, home=home, away=away),
                "cost": "Free. " + ACCEPT_REVISION, "later": LATER_REVISION}  # fmt: skip
    d = (view or {}).get("discussion") or {}  # B: a collaborative judgement
    conds = [c.get("text") or c.get("id") for c in d.get("open_conditions") or ()]
    cost = "Free. " + ACCEPT_AGREEMENT + (" " + ACCEPT_CONDITIONAL if conds else "")
    return {"act": act, "title": ACCEPT_TITLE, "conditions": conds, "go": ACCEPT_GO,
            "no": "Not now", "kind": "agreement", "changes": lines, "cost": cost,
            "later": LATER_AGREEMENT}  # fmt: skip


__all__ = [
    "OUTCOMES",
    "STALE",
    "describe",
    "follow_up_tokens",
    "NOT_STARTED",
    "ACCEPT_TITLE",
    "action_token",
    "assessment_lines",
    "current_state",
    "number_line",
    "result_turn",
    "revision_lines",
]
