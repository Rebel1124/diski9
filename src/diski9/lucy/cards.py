"""Inline confirmation cards in Lucy's conversation (CP9.6 Stage 3, plan §2.1, §4A A-D).

Cards are offered under a saved Lucy-side turn and carry signed tokens (:mod:`.confirm`).
Consequential actions stay distinct:

* **a paid reassessment** (``challenge``, and ``retry`` of an argument whose assessment
  did not complete): Lucy independently reassesses the owner's point;
* **accepting Lucy's reassessment** (``agree``; Option B, owner-approved 15 Dec 2026): one
  card for any change to her current assessment, evidence-based or a judgement, binding
  and disclosing every change it accepts (the existing agreement round);
* **a legacy revision decision** (``decide``): only from the Research panel; a revision
  Lucy proposed in conversation before Option B is decline-only.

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
    "agreed": "Lucy's reassessment is accepted: it is now her current assessment. Your "
    "View is not changed.",
    "agree_returned": "That reassessment was already accepted.",
    "approved": "Revision approved. Lucy's research now uses it.",
    "declined": "Revision declined. Lucy's research is unchanged.",
    "decided_already": "That revision has already been decided.",
    "superseded": "That earlier revision is superseded by Lucy's current assessment; it "
    "can only be declined.",
    "insufficient_allowance": "The AI allowance left this month can't cover a reassessment "
    "(up to US${needed:.2f}).",
    "frozen": "This discussion was based on research that has since been revised.",
    "context_changed": "You've moved to another match, so nothing was done.",
    "invalid": "That card can't be used. Nothing was done.",
    "unavailable": "Confirmations aren't available just now. Nothing was done.",
    # CP9.8 Stage D: a full-research offer
    "research_started": "Lucy's full research has started. It takes a few minutes.",
    "already_running": "Research for this match is already running; nothing new started.",
    "research_used": "That research offer was already used; nothing new started.",
    "offer_used": "That offer was already used; nothing new started.",
    "offer_cancelled": "That offer was cancelled; nothing was started.",
    "research_refused": "Research couldn't start: {why}. Nothing was charged.",
}
RESEARCH_SHORT = ("The AI allowance left this month can't cover full research (it "
                  "reserves up to US${needed:.2f}). Nothing was started.")  # fmt: skip
RESEARCH_OFFER_NOTICE = ("Full research offer for {home} v {away}: not started. It needs "
                         "your confirmation.")  # fmt: skip
REASSESS_CONFIRMED = {"voice": "Reassessment confirmed by voice.",
                      "screen": "Reassessment confirmed on screen."}  # fmt: skip
OFFER_CANCELLED = "Offer cancelled by voice. Nothing was started."
RESEARCH_CONFIRMED = {"voice": "Full research confirmed by voice.",
                      "screen": "Full research confirmed on screen."}  # fmt: skip


def action_token(
    view: dict,
    *,
    user_id: str,
    fixture_id: int,
    reply_seq: int,
    draft: dict | None = None,
    retry: dict | None = None,
    spoken: bool = False,
) -> str | None:
    """R5: the signed action the server starts itself once Lucy's reply is saved: a new
    challenge (from a draft) or a retry of the waiting argument. Its nonce is derived from
    the owner, match, saved reply and target, so delivering the same reply twice yields
    the same argument and the same single-use ledger identifier.

    CP9.8 B2 (temporary, until Stage D's verbal confirmation): ``spoken`` marks an action
    drafted from a spoken request. Such a token is never started by the server; it is
    shown as a card the owner must click (``LucyService.accept_card``)."""
    if draft is not None:
        n = confirm.action_nonce(user_id, fixture_id, reply_seq, "challenge",
                                 confirm.draft_hash(draft))  # fmt: skip
        d = (view or {}).get("discussion") or {}
        return confirm.mint(act="challenge", user_id=user_id, fixture_id=fixture_id,
                            reply_seq=reply_seq, run_id=draft["run_id"],
                            thread_id=d.get("thread_id"), parent=d.get("last_hash"),
                            draft=draft, nonce=n, spoken=spoken)  # fmt: skip
    if retry is not None and retry.get("argument_id") and retry.get("run_id"):
        n = confirm.action_nonce(user_id, fixture_id, reply_seq, "retry", retry["argument_id"])
        return confirm.mint(act="retry", user_id=user_id, fixture_id=fixture_id,
                            reply_seq=reply_seq, run_id=retry["run_id"],
                            thread_id=retry.get("thread_id"), parent=retry.get("round_hash"),
                            argument_id=retry["argument_id"], nonce=n,
                            spoken=spoken)  # fmt: skip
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
    """The card under a completed assessment (Option B): exactly ONE "Accept Lucy's
    reassessment?" card, and only when accepting would change her current assessment
    (``view["unaccepted"]``: every slot that differs from her accepted values, earlier
    unaccepted changes included). No card when she kept her position, when only a
    conditional scenario changed, or when the discussion is not active."""
    if result.get("outcome") != "assessed":
        return []  # R5: no retry card; asking again in conversation retries the point
    tok = acceptance_token(view, user_id=user_id, fixture_id=fixture_id, reply_seq=reply_seq)
    return [tok] if tok else []


def acceptance_token(view: dict | None, *, user_id: str, fixture_id: int,
                     reply_seq: int) -> str | None:  # fmt: skip
    """A signed acceptance of exactly the current snapshot and its full scope (the scope
    and its digest are bound into the token; any later round makes it stale)."""
    from . import current

    v = view or {}
    d = v.get("discussion") or {}
    un = v.get("unaccepted") or {}
    scope = un.get("scope") or []
    if not scope or d.get("status") != "active" or not d.get("thread_id"):
        return None
    return confirm.mint(act="agree", user_id=user_id, fixture_id=fixture_id,
                        reply_seq=reply_seq, run_id=v.get("run_id"),
                        thread_id=d.get("thread_id"), parent=d.get("last_hash"),
                        snapshot=d.get("snapshot_hash"),
                        bind={"scope": scope, "digest": current.scope_digest(scope)})  # fmt: skip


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
        return "lucy", text, "ok"
    if oc in ("answered", "busy"):
        return "", "", ""  # nothing to report: already answered, or in flight elsewhere
    if oc == "rejected":
        return "notice", REJECTED_NOTICE + (CHARGED if charged else ""), "failed"
    why = WHY.get(result.get("reason") or oc, "")
    text = FAILED_NOTICE.format(why=why) + (CHARGED if charged else "")
    return "notice", text, "failed"


def current_state(claims: dict, view: dict | None, latest_seq: int | None) -> str | None:
    """What an unused card would meet if confirmed now, read from the authoritative
    state, so the conversation never shows a button that can no longer act: ``None``
    (still actionable) or the state to show instead. Confirmation remains the authority:
    it re-checks everything under the conversation guard."""
    if claims["act"] == "research":
        return None  # bound to research state, not to the newest reply (the service checks)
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
        from . import current

        bound = (claims.get("x") or {}).get("digest")
        now_scope = ((view or {}).get("unaccepted") or {}).get("scope") or []
        if bound is not None and bound != current.scope_digest(now_scope):
            return "stale"  # what acceptance would cover is no longer what was disclosed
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
ACCEPT_COST = (
    "Accepting updates Lucy's current assessment. Her original sealed research stays "
    "available. Your View is not changed."
)
ACCEPT_CONDITIONAL = "These stay conditional and are not part of her current assessment:"
LATER = (
    "Not now. Nothing was saved; Lucy's current assessment is unchanged. You can accept "
    "this later from the Research panel."
)
BASIS_WORDS = {
    "verified_fact": "verified evidence",
    "credible_observation": "a credible report (not verified)",
    "owner_observation": "your observation, judged by Lucy (not a verified fact)",
    "subjective_judgement": "a football judgement (not a verified fact)",
    "inference": "reasoning from the evidence",
    "assumption": "an assumption (not a verified fact)",
}


def go_words(n: int) -> str:
    """The Accept button: one change, both changes, or all N."""
    return "Accept reassessment" if n <= 1 else (
        "Accept both changes" if n == 2 else f"Accept all {n} changes")  # fmt: skip


def basis_line(view: dict | None) -> str | None:
    """The basis of Lucy's latest reassessment, in plain words (internal classification
    kept; a judgement is never presented as a verified fact)."""
    d = (view or {}).get("discussion") or {}
    last = next((r for r in reversed(d.get("rounds") or ()) if r.get("who") == "lucy"), None)
    kinds = [k for k in (last or {}).get("kinds") or () if k in BASIS_WORDS]
    if not kinds:
        return None
    words = list(dict.fromkeys(BASIS_WORDS[k] for k in kinds))
    return "Basis: " + "; ".join(words) + "."


def _primary(view: dict | None, scope: list[dict]) -> tuple[int, str | None]:
    """The index in ``scope`` of the owner's latest point (shown first), and the value
    the owner suggested for it, both read from the stored discussion."""
    d = (view or {}).get("discussion") or {}
    last = next((r for r in reversed(d.get("rounds") or ()) if r.get("who") == "owner"
                 and (r.get("target") or {}).get("category")), None)  # fmt: skip
    t = (last or {}).get("target") or {}
    for i, sl in enumerate(scope):
        if sl["category"] == t.get("category") and sl["side"] == t.get("side"):
            return i, (last or {}).get("suggested")
    return 0, None


def goals_text(v: Decimal) -> str:
    """A goal adjustment in the Match Lab's words ("−0.20 goals"), never "xG"."""
    return _xg(v).replace(" xG", " goals")


def scope_lines(scope: list[dict], view: dict | None, *, home: str,
                away: str) -> list[tuple[str, str]]:  # fmt: skip
    """``[(team - area, figures)]`` for every change the acceptance covers: the owner's
    latest point first ("Before … · You suggested … · Lucy now …"), then each earlier
    unaccepted change ("Also included, not yet accepted: …"). Everything comes from
    stored records (the bound scope and the saved discussion), so it is the same after a
    restart."""
    if not scope:
        return []
    first, suggested = _primary(view, scope)
    out = []
    for i, sl in enumerate([scope[first], *[x for j, x in enumerate(scope) if j != first]]):
        try:
            before, after = Decimal(str(sl["before"])), Decimal(str(sl["after"]))
        except Exception:  # noqa: BLE001 - not shown rather than shown wrongly
            continue
        team = home if sl.get("side") == "home" else away
        where = f"{team} — {AREAS.get(sl.get('category'), sl.get('category'))}"
        parts = [f"Before {goals_text(before)}"]
        if i == 0 and suggested not in (None, ""):
            with suppress(ArithmeticError):
                parts.append(f"You suggested {goals_text(Decimal(str(suggested)))}")
        parts.append(f"Lucy now {goals_text(after)}")
        text = " · ".join(parts)
        out.append((where, text if i == 0 else f"Also included, not yet accepted: {text}"))
    return out


def describe(claims: dict, *, home: str, away: str, view: dict | None) -> dict:
    """The card's words for rendering (from the verified token's claims)."""
    act = claims["act"]
    if act == "research":  # CP9.8 Stage D
        from .research import reserved_usd

        return {"act": act, "title": f"Run full research on {home} v {away}?",
                "change": "Lucy researches this match from scratch. It hasn't started.",
                "cost": f"Reserves US${_up(reserved_usd())} of this month's AI allowance while "
                "it runs; the actual charge is settled on use and is usually lower.",
                "go": "Confirm research", "no": "Not now"}  # fmt: skip
    if act == "challenge":
        return {"act": act, **card_lines(claims["draft"], home=home, away=away),
                "go": "Ask Lucy to reassess", "no": "Not now"}  # fmt: skip
    if act == "retry":
        return {"act": act, "title": "Ask Lucy to try the reassessment again?",
                "change": "Your point stays as it is; it isn't recorded twice.",
                "cost": f"Paid check, about US${_up(assessment_reserved_usd())}. Lucy decides "
                "independently.", "go": "Try again", "no": "Not now"}  # fmt: skip
    if act == "decide":  # legacy, Research panel only
        return {"act": act, "title": "Lucy's earlier proposed revision",
                "decision": claims["dec"], "kind": "revision", "changes": [],
                "cost": "Superseded by Lucy's current assessment; it can only be declined.",
                "go": "Decline", "no": "Not now"}  # fmt: skip
    scope = (claims.get("x") or {}).get("scope") or []
    d = (view or {}).get("discussion") or {}
    conds = [c.get("text") or c.get("id") for c in d.get("open_conditions") or ()]
    basis = basis_line(view)
    return {"act": act, "title": ACCEPT_TITLE, "kind": "acceptance",
            "changes": scope_lines(scope, view, home=home, away=away),
            "count": len(scope), "go": go_words(len(scope)), "no": "Not now",
            "conditions": conds, "conditions_note": ACCEPT_CONDITIONAL if conds else None,
            "extra": basis, "cost": ACCEPT_COST, "later": LATER}  # fmt: skip


__all__ = [
    "OFFER_CANCELLED",
    "REASSESS_CONFIRMED",
    "RESEARCH_CONFIRMED",
    "RESEARCH_OFFER_NOTICE",
    "OUTCOMES",
    "STALE",
    "describe",
    "follow_up_tokens",
    "NOT_STARTED",
    "ACCEPT_TITLE",
    "acceptance_token",
    "action_token",
    "go_words",
    "goals_text",
    "scope_lines",
    "current_state",
    "number_line",
    "result_turn",
]
