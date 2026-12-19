"""CP9.8 Stage D: verbal confirmation of an approved paid action, and background
completion announcements.

Only two actions can be confirmed by voice (P9-CP98-D4): **full match research** and an
existing bounded **reassessment** (the B2 card). Everything here is deterministic; the
language model is never consulted about whether something was confirmed.

* :func:`match` - the whole-utterance grammar. The only authorising phrases are "confirm
  research" and "confirm reassessment", optionally with "Lucy", "yes" or "please" in the
  enumerated positions. No fuzzy or substring matching.
* :class:`OfferBook` - the controller's pending offers. An offer becomes eligible for a
  spoken confirmation only after its application-generated read-back was **delivered**
  (completed playback reported by LiveKit; generating or queuing it is not delivery), and
  only for :data:`WINDOW_S` from that moment, never beyond the offer's own expiry and never
  extended by a later read-back.
* :func:`mint_grant` / :func:`verify_grant` - the signed record of one spoken confirmation
  (owner, offer nonce and version, Talk room), relayed through the owner's page and
  verified by the web process, which remains the authority.
* :class:`Announcements` - background completion lines: deduplicated, spaced, bounded and
  consolidated, never lost silently (the screen always holds the outcome).

Nothing here stores or logs the owner's words.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal

# ------------------------------------------------------------------ the grammar
KINDS = ("research", "reassessment")
PHRASE = {"research": "confirm research", "reassessment": "confirm reassessment"}
WINDOW_S = 180.0  # owner-approved spoken-confirmation window, from the delivered read-back
MAX_READBACKS = 2  # a read-back that was not delivered may be offered once more
RELAY_TIMEOUT_S = 6.0  # the page did not report an outcome in time: nothing is assumed
GRANT_TTL_S = 20  # a relayed spoken confirmation must reach the web process this soon

_PREFIXES = ((), ("lucy",), ("yes",), ("please",), ("yes", "lucy"), ("lucy", "please"),
             ("yes", "please"), ("yes", "lucy", "please"))  # fmt: skip
_SUFFIXES = ((), ("please",), ("lucy",))
_QUOTES = '"\u201c\u201d\u00ab\u00bb\u2018\u2019'  # quotation marks (not the apostrophe)
_OBJECTS = {"research": "research", "reassessment": "reassessment", "reassess": "reassessment"}
_CONFIRM_WORDS = {"confirm", "confirms", "confirmed", "confirming", "confirmation"}
_NEGATION = {"not", "no", "don't", "dont", "never", "nothing", "without", "isn't", "won't",
             "wont", "shouldn't", "can't", "cant"}  # fmt: skip
_CONDITIONAL = {"if", "unless", "maybe", "perhaps", "should", "would", "could", "might",
                "whether", "when", "once", "before", "after", "what", "how", "why", "can",
                "shall", "will"}  # fmt: skip


@dataclass(frozen=True)
class Match:
    """``verdict``: ``confirm`` | ``cancel`` | ``request`` | ``near`` | ``none``.
    ``kind``: research | reassessment | None. ``reason``: why a near-miss was refused."""

    verdict: str
    kind: str | None = None
    reason: str | None = None


def normalise(text: str) -> tuple[list[str], bool, bool]:
    """``(tokens, question, quoted)``. Case, accents of the NFKC form, punctuation and
    spacing are ignored; "re-assessment" / "re assessment" are one word. A question mark
    or quotation marks are recorded (never relied on alone: the grammar admits no
    question or quoting words either)."""
    t = unicodedata.normalize("NFKC", text or "")
    question = "?" in t
    quoted = any(q in t for q in _QUOTES)
    t = t.lower().replace("\u2019", "'")
    t = re.sub(r"\bre[\s-]+assess", "reassess", t)
    return re.findall(r"[a-z0-9']+", t), question, quoted


def _exact(tokens: list[str], verb: str) -> str | None:
    """The object of ``[prefix] verb object [suffix]`` matched exactly, else None."""
    for pre in _PREFIXES:
        for suf in _SUFFIXES:
            if "please" in pre and "please" in suf:
                continue  # one "please" at most
            n = len(pre) + 2 + len(suf)
            if len(tokens) != n or tuple(tokens[: len(pre)]) != pre:
                continue
            if suf and tuple(tokens[-len(suf) :]) != suf:
                continue
            core = tokens[len(pre) : len(pre) + 2]
            if core[0] == verb and core[1] in ("research", "reassessment"):
                return core[1]
    return None


def match(text: str) -> Match:
    """Classify one complete, final, consolidated utterance."""
    tokens, question, quoted = normalise(text)
    if not tokens:
        return Match("none")
    objects = {_OBJECTS[t] for t in tokens if t in _OBJECTS}
    confirmish = bool(_CONFIRM_WORDS & set(tokens))
    for verb, verdict in (("confirm", "confirm"), ("cancel", "cancel")):
        obj = _exact(tokens, verb)
        if obj is not None:
            if question:
                return Match("near", obj, "question")
            if quoted:
                return Match("near", obj, "quoted")
            return Match(verdict, obj)
    start = _exact(tokens, "start")
    if start == "research" and not question and not quoted:
        return Match("request", "research")  # a request: it leads to a read-back only
    if tuple(tokens) in (("start", "full", "research"), ("lucy", "start", "full", "research"),
                         ("please", "start", "full", "research")) and not question:  # fmt: skip
        return Match("request", "research")
    if research_request(tokens):
        return Match("request", "research")  # natural wording: an offer, never consent
    if (
        confirmish
        and not objects
        and set(tokens) <= (_CONFIRM_WORDS | {"yes", "lucy", "please", "ok", "okay"})
    ):
        return Match("near", None, "no_object")  # "Confirm." names no action: never enough
    if not objects or not (confirmish or start is not None or "start" in tokens):
        return Match("none")
    kind = next(iter(objects)) if len(objects) == 1 else None
    if len(objects) > 1:
        reason = "compound"
    elif quoted:
        reason = "quoted"
    elif question:
        reason = "question"
    elif _NEGATION & set(tokens):
        reason = "negation"
    elif "screen" in tokens:
        reason = "screen"  # "I'll confirm it on screen": fine, nothing to do
    elif _CONDITIONAL & set(tokens):
        reason = "conditional"
    elif not confirmish:
        reason = "start_phrase"  # "start reassessment" or a longer start request
    else:
        reason = "extra_words"  # compound, partial or otherwise not the exact phrase
    return Match("near", kind, reason)


_REQUEST_VERBS = {"do", "run", "undertake", "start", "carry", "kick", "launch", "begin",
                  "conduct", "perform", "commission", "get"}  # fmt: skip
_NOT_A_REQUEST = {"if", "unless", "whether", "what", "why", "how", "when", "say", "says",
                  "said", "show", "shows", "found", "find", "finds", "cost", "costs",
                  "reassess", "reassessment", "cancel", "did", "any"}  # fmt: skip
_NOT_A_REQUEST |= _NEGATION | _CONFIRM_WORDS
_REQUEST_FILLERS = {"some", "the", "your", "a", "full", "more", "bit", "of", "out", "off",
                    "proper", "complete", "new", "fresh", "that", "this", "my",
                    "match"}  # fmt: skip
REQUEST_MAX_TOKENS = 16


def research_request(tokens: list[str]) -> bool:
    """CP9.8 Stage D (E3): a natural request for full research ("Lucy, could you do some
    research on this match?", "Can you undertake your full research for this fixture?").
    It only ever leads to the application's offer and read-back - never to consent. A
    question about existing research, a hypothetical, a negation or a long analytical
    sentence is not a request (Lucy answers it as conversation)."""
    if not 2 <= len(tokens) <= REQUEST_MAX_TOKENS:
        return False
    if "research" not in tokens or _NOT_A_REQUEST & set(tokens):
        return False
    # an action verb followed closely by "research" ("do some research", "run your full
    # research", "carry out the research"); an auxiliary "do you have research" is not
    for i, t in enumerate(tokens):
        if t not in _REQUEST_VERBS:
            continue
        for j in range(i + 1, min(i + 6, len(tokens))):
            if tokens[j] == "research":
                return True
            if tokens[j] not in _REQUEST_FILLERS:
                break
    return False


# ------------------------------------------------------------------ offers
@dataclass
class Offer:
    kind: str  # research | reassessment
    oid: str  # the signed offer's nonce
    version: str  # digest of the exact signed offer (its token)
    fixture_id: int
    reserved_usd: Decimal
    label: str  # the match, for read-backs ("Leeds United v Fulham")
    expires_at: float  # controller clock: the offer's own (token) expiry
    registered_at: float
    state: str = "offered"  # offered | eligible | relaying | done | ended
    ended: str | None = None  # why it ended (replaced, withdrawn, match_changed, ...)
    read_back_at: float | None = None
    window_until: float | None = None
    readbacks: int = 0
    question: int | None = None  # the reassessment's question (C4 withdrawal)
    grant: str | None = None
    relay_at: float | None = None
    action: str = "confirm"  # what was relayed: confirm | cancel


class OfferBook:
    """At most one pending offer per kind: a newer offer of the same kind replaces the
    older one, whose spoken confirmation can then never succeed (a stale confirmation
    fails; it never authorises the newer offer)."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.offers: dict[str, Offer] = {}
        self.history: list[Offer] = []  # ended offers (newest last, bounded)

    def register(self, offer: Offer) -> Offer | None:
        """Add ``offer``; returns the offer it replaced, if any."""
        old = self.offers.get(offer.kind)
        if old is not None and old.oid == offer.oid:
            return None  # the same offer delivered twice: unchanged
        if old is not None:
            self._end(old, "replaced")
        self.offers[offer.kind] = offer
        return old

    def get(self, kind: str) -> Offer | None:
        self.expire()
        return self.offers.get(kind)

    def find(self, oid: str) -> Offer | None:
        for o in [*self.offers.values(), *reversed(self.history)]:
            if o.oid == oid:
                return o
        return None

    def snapshot(self) -> dict[str, str]:
        """The offer identity of each kind now (taken when the owner starts speaking)."""
        self.expire()
        return {k: o.oid for k, o in self.offers.items()}

    def readback_due(self, kind: str) -> bool:
        o = self.get(kind)
        return o is not None and o.state == "offered" and o.readbacks < MAX_READBACKS

    def readback_started(self, oid: str) -> None:
        o = self.offers.get(self._kind(oid))
        if o is not None and o.oid == oid:
            o.readbacks += 1

    def delivered(self, oid: str) -> bool:
        """The read-back of ``oid`` was completely played (LiveKit's report, not merely
        generated). Opens the window once; a later read-back never extends it."""
        self.expire()
        o = self.offers.get(self._kind(oid))
        if o is None or o.oid != oid or o.state != "offered":
            return False
        now = self.clock()
        o.read_back_at = now
        o.window_until = min(now + WINDOW_S, o.expires_at)
        o.state = "eligible"
        return True

    def check(self, kind: str, snap: dict | None, fixture_id) -> tuple[Offer | None, str]:
        """``(offer, "ok")`` when a spoken confirmation of ``kind`` may be relayed now, else
        ``(offer or None, reason)``: none, not_read_back, window_expired, other_match,
        changed (the offer is not the one there when the owner started speaking), busy."""
        self.expire()
        o = self.offers.get(kind)
        if o is None:
            last = next((x for x in reversed(self.history) if x.kind == kind), None)
            why = (last.ended if last is not None else "none") or "none"
            if why == "settled:timeout":
                return last, "unknown"  # sent, outcome not yet known: never assumed
            if (
                last is not None
                and last.action == "cancel"
                and why in ("settled:cancelled", "settled:already_cancelled")
            ):
                return last, "cancelled"
            return last, "settled" if why.startswith("settled:") else why
        if snap is None or snap.get(kind) != o.oid:
            return o, "changed"
        if fixture_id is None or int(fixture_id) != o.fixture_id:
            return o, "other_match"
        if o.state == "offered":
            return o, "not_read_back"
        if o.state == "relaying":
            return o, "busy"
        if o.state != "eligible":
            return o, o.state
        if self.clock() >= (o.window_until or 0):
            return o, "window_expired"
        return o, "ok"

    def relaying(self, o: Offer, grant: str) -> None:
        o.state, o.grant, o.relay_at = "relaying", grant, self.clock()

    def settle(self, oid: str, outcome: str) -> Offer | None:
        """The authoritative outcome of a relayed confirmation: the offer is finished."""
        o = self.find(oid)
        if o is None:
            return None
        if self.offers.get(o.kind) is o:
            self._end(o, f"settled:{outcome}"[:40])
        return o

    def end(self, kind: str | None = None, *, reason: str, fixture_id=None,
            question: int | None = None) -> list[Offer]:  # fmt: skip
        """End matching offers (all when nothing is given)."""
        out = []
        for o in list(self.offers.values()):
            if kind is not None and o.kind != kind:
                continue
            if fixture_id is not None and o.fixture_id != int(fixture_id):
                continue
            if question is not None and o.question != question:
                continue
            if o.state == "relaying" and reason not in ("talk_off",):
                continue  # its outcome is on its way: the page reports it
            self._end(o, reason)
            out.append(o)
        return out

    def end_other_matches(self, fixture_id) -> list[Offer]:
        """The selected match changed: offers for any other match end (a relayed one
        still reports its outcome)."""
        out = []
        for o in list(self.offers.values()):
            if o.state == "relaying":
                continue
            if fixture_id is None or o.fixture_id != int(fixture_id):
                self._end(o, "match_changed")
                out.append(o)
        return out

    def expire(self) -> None:
        now = self.clock()
        for o in list(self.offers.values()):
            if o.state == "relaying":
                continue
            if now >= o.expires_at:
                self._end(o, "offer_expired")
            elif o.state == "eligible" and now >= (o.window_until or 0):
                self._end(o, "window_expired")

    def _kind(self, oid: str) -> str:
        return next((k for k, o in self.offers.items() if o.oid == oid), "")

    def _end(self, o: Offer, reason: str) -> None:
        if self.offers.get(o.kind) is o:
            del self.offers[o.kind]
        o.state, o.ended = "done", reason
        self.history = [*self.history, o][-20:]


def offer_version(token: str) -> str:
    """The exact offer's identity: a digest of its signed token."""
    return hashlib.sha256(token.encode()).hexdigest()[:24]


# ------------------------------------------------------------------ the relay grant
class GrantInvalid(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def mint_grant(*, user_id: str, nonce: str, version: str, room: str, kind: str,
               action: str = "confirm", now: float | None = None,
               secret: bytes | None = None) -> str:  # fmt: skip
    """The worker's signed statement that the owner spoke the confirmation phrase for this
    exact offer in this Talk room, within its window, after its delivered read-back."""
    from . import confirm

    if action not in ("confirm", "cancel"):
        raise ValueError("unknown action")
    body = {"v": 1, "u": str(user_id), "n": nonce, "o": version, "r": str(room), "k": kind,
            "a": action,
            "exp": int((now if now is not None else time.time()) + GRANT_TTL_S)}  # fmt: skip
    raw = confirm.canonical(body).encode()
    sig = hmac.new(confirm._key(secret), b"lucy-verbal/1\x00" + raw, hashlib.sha256).digest()
    return f"{_b64(raw)}.{_b64(sig)}"


def verify_grant(grant, *, user_id: str, now: float | None = None,
                 secret: bytes | None = None) -> dict:  # fmt: skip
    from . import confirm

    if not isinstance(grant, str) or grant.count(".") != 1 or len(grant) > 2000:
        raise GrantInvalid("malformed")
    body, sig = grant.split(".")
    try:
        raw, given = _unb64(body), _unb64(sig)
        claims = json.loads(raw)
    except (ValueError, TypeError):
        raise GrantInvalid("malformed") from None
    want = hmac.new(confirm._key(secret), b"lucy-verbal/1\x00" + raw, hashlib.sha256).digest()
    if not hmac.compare_digest(want, given):
        raise GrantInvalid("signature")
    if (not isinstance(claims, dict) or claims.get("v") != 1 or claims.get("k") not in KINDS
            or claims.get("a") not in ("confirm", "cancel")):  # fmt: skip
        raise GrantInvalid("malformed")
    if claims.get("u") != str(user_id):
        raise GrantInvalid("owner")
    if int(claims.get("exp", 0)) < (now if now is not None else time.time()):
        raise GrantInvalid("expired")
    return claims


# ------------------------------------------------------------------ what Lucy says
def money(v) -> str:
    """A reservation for speech and screen: rounded up to the cent ("US$0.09")."""
    d = Decimal(str(v)).quantize(Decimal("0.01"), rounding="ROUND_UP")
    return f"US${d}"


def read_back(o: Offer) -> str:
    """The application's read-back (never the model's): the action, the match, the
    reservation (distinguished from the usual actual charge), that it has not started, the
    exact phrase and the on-screen alternative."""
    if o.kind == "research":
        return (f"Full research on {o.label} hasn't started. It would reserve "
                f"{money(o.reserved_usd)} of your allowance while it runs; the actual charge "
                "is settled on use and is "
                f"usually lower. To start it, say \u201c{PHRASE['research']}\u201d, or use the "
                "button on screen.")  # fmt: skip
    return (f"That would be a paid reassessment on {o.label}. It hasn't started. It would "
            f"reserve {money(o.reserved_usd)} of your allowance; the actual charge is settled "
            f"on use and is usually lower. To start it, say \u201c{PHRASE['reassessment']}\u201d, "
            "or confirm it on screen.")  # fmt: skip


NOUN = {"research": "research", "reassessment": "reassessment"}
REFUSED = {  # a confirmation phrase that cannot be relayed (nothing is started)
    "none": "There's nothing waiting to be confirmed, so nothing was started.",
    "not_read_back": "I haven't finished reading that offer out, so I can't take a spoken "
    "confirmation for it yet. You can confirm it on screen.",
    "window_expired": "The time for a spoken confirmation has passed, so nothing was "
    "started. You can still use the button on screen if it's shown.",
    "offer_expired": "That offer has expired, so nothing was started.",
    "changed": "That offer changed while you were speaking, so nothing was started. "
    "Please check the screen.",
    "replaced": "That offer was replaced by a newer one, so nothing was started.",
    "other_match": "That offer is for another match, so nothing was started.",
    "match_changed": "The match changed, so that offer no longer applies and nothing was started.",
    "withdrawn": "That offer was withdrawn, so nothing was started.",
    "cancelled": "You cancelled that offer, so nothing was started.",
    "busy": "I'm already confirming that on screen. One moment.",
    "settled": "That offer was already confirmed, so nothing new was started.",
    "unknown": "I'm still waiting to hear whether that one started, so I haven't sent "
    "anything new. Please check the card on screen.",
    "not_authorised": "I can't take a spoken confirmation right now, so nothing was "
    "started. You can use the button on screen.",
    "unavailable": "I can't take a spoken confirmation right now, so nothing was started. "
    "You can use the button on screen.",
}
NEAR = ("Nothing has started yet. To start it, say exactly \u201c{phrase}\u201d, or use "
        "the button on screen.")  # fmt: skip
NEAR_NEGATED = "Okay, I'll leave it. Nothing has started."
NEAR_SCREEN = "Okay, it's on screen whenever you're ready. Nothing has started."
NEAR_NONE = "There's nothing waiting to be confirmed, so nothing was started."
CANCEL_OUTCOME = {  # the web process's authoritative result of a spoken cancellation
    "cancelled": "Okay, I've cancelled it. Nothing was started.",
    "already_confirmed": "That had already been confirmed, so it wasn't cancelled. The "
    "screen shows what happened.",
    "already_cancelled": "That was already cancelled. Nothing was started.",
    "context_changed": "The screen is on another match, so nothing was cancelled.",
}
CANCEL_UNKNOWN = ("I couldn't get an answer back from the screen, so I can't tell you "
                  "whether it was cancelled. Please check the card on screen.")  # fmt: skip
CHANGED_CANCEL = "That offer changed while you were speaking, so nothing was cancelled."
OTHER_MATCH_REQUEST = ("I can offer full research on {label}, the match on screen. If you "
                       "meant another match, choose it first and ask again.")  # fmt: skip
_MATCH_WORDS = {"versus", "vs", "v", "against"}


def names_other_match(text: str, label: str | None) -> bool:
    """The request names a fixture ("… for Brentford versus Newcastle") that is not the
    match on screen (neither of its teams is mentioned)."""
    tokens, _, _ = normalise(text)
    if not label or not (_MATCH_WORDS & set(tokens)):
        return False
    teams = [t for t in re.split(r"\s+v\s+", label.lower()) if t]
    words = set(tokens)
    return not any(set(re.findall(r"[a-z0-9']+", t)) & words for t in teams)


NOTHING_TO_CANCEL = "There's nothing waiting to cancel."
RELAY_TIMEOUT = ("I couldn't get an answer back from the screen, so I can't tell you whether "
                 "it started. Please check the card on screen.")  # fmt: skip
OUTCOME = {  # the web process's authoritative outcome of a relayed confirmation
    "challenge_started": "Your reassessment has started. I'll tell you when it's done.",
    "research_started": "The research has started. It takes a few minutes; I'll tell you "
    "when it's done.",
    "challenge_returned": "That reassessment was already recorded, so nothing was repeated.",
    "already_running": "Research for this match is already running, so nothing new was started.",
    "research_used": "That research offer was already used, so nothing new was started.",
    "offer_used": "That offer was already used, so nothing new was started.",
    "offer_cancelled": "That offer was cancelled, so nothing was started.",
    "busy": "A reassessment is already running here, so nothing new was started.",
    "insufficient_allowance": "There isn't enough allowance left for that, so it didn't start.",
    "stale": "That offer isn't current any more, so nothing was started.",
    "context_changed": "The screen is on another match, so nothing was started.",
    "relay_refused": "The screen couldn't accept that confirmation, so nothing was "
    "started. You can use the button there.",
    "invalid": "That offer couldn't be used, so nothing was started.",
    "unavailable": "Confirmations aren't available just now, so nothing was started.",
}
REQUEST_REFUSED = {
    "already_running": "Research for this match is already running.",
    "insufficient_allowance": "There isn't enough allowance left this month for full research.",
    "no_match": "Choose a match first, then ask me again.",
    "unavailable": "I can't offer research by voice just now. You can start it from the "
    "research panel.",
    "pending": "That research offer is still waiting. To start it, say \u201cconfirm "
    "research\u201d, or use the button on screen.",
}


def cancel_line(outcome: str) -> str:
    return CANCEL_OUTCOME.get(outcome) or ("That couldn't be cancelled from here. Please "
                                           "check the card on screen.")  # fmt: skip


def outcome_line(outcome: str) -> str:
    return OUTCOME.get(outcome) or ("Something went wrong, so I can't confirm it started. "
                                    "Please check the screen.")  # fmt: skip


def refusal_line(reason: str) -> str:
    return REFUSED.get(reason.split(":")[0] if reason else "none") or REFUSED["none"]


# ------------------------------------------------------------------ announcements
SPACING_S = 30.0  # owner-approved minimum gap between spoken completion announcements
MAX_QUEUE = 8
MAX_COMBINED = 3
ANNOUNCE = {
    ("research", "completed"): "The research on {label} is finished. It's on screen.",
    ("research", "rejected"): "The research on {label} finished but didn't pass its checks, "
    "so it wasn't saved as research. The details are on screen.",
    ("research", "failed"): "The research on {label} didn't complete. The details are on screen.",
    ("research", "cancelled"): "The research on {label} was stopped.",
    ("research", "budget"): "The research on {label} couldn't run: the AI allowance couldn't "
    "cover it.",
    ("research", "provider_busy"): "The research on {label} couldn't run because the "
    "research service was busy.",
    ("research", "fixture_not_eligible"): "Research couldn't run for {label}.",
    ("reassessment", "completed"): "Your reassessment on {label} is done. My view is on "
    "screen; accepting it is up to you.",
    ("reassessment", "rejected"): "Your reassessment on {label} didn't pass the research "
    "checks, so nothing changed. The details are on screen.",
    ("reassessment", "failed"): "Your reassessment on {label} didn't complete, so nothing "
    "changed. The details are on screen.",
    ("reassessment", "refused"): "Your reassessment on {label} couldn't run. The details are "
    "on screen.",
}


@dataclass
class Announcement:
    aid: str
    kind: str
    outcome: str
    label: str
    tries: int = 0

    def text(self) -> str:
        t = ANNOUNCE.get((self.kind, self.outcome)) or (
            "An action on {label} has finished. The details are on screen.")  # fmt: skip
        return t.format(label=self.label)


@dataclass
class Announcements:
    clock: object = time.monotonic
    queue: list = field(default_factory=list)
    seen: list = field(default_factory=list)
    last_spoken: float | None = None

    def add(self, events) -> int:
        """Accept completion events (id, kind, outcome, label); duplicates are ignored.
        Returns how many were new."""
        n = 0
        for e in events or ():
            try:
                aid, kind, outcome = str(e["id"]), str(e["kind"]), str(e["outcome"])
            except (KeyError, TypeError):
                continue
            if aid in self.seen or kind not in KINDS or outcome == "started":
                continue
            self.seen = [*self.seen, aid][-200:]
            self.queue.append(Announcement(aid, kind, outcome,
                                           str(e.get("label") or "your match")[:80]))  # fmt: skip
            n += 1
        return n

    def due(self) -> bool:
        if not self.queue:
            return False
        return self.last_spoken is None or self.clock() - self.last_spoken >= SPACING_S

    def take(self) -> tuple[list[Announcement], str] | None:
        """The next line (several outcomes close together are combined; more than
        :data:`MAX_COMBINED` are summarised, never dropped silently: the screen holds
        each outcome)."""
        if not self.due():
            return None
        if len(self.queue) > MAX_QUEUE:
            self.queue = self.queue[-MAX_QUEUE:]
        items, self.queue = self.queue[:MAX_COMBINED], self.queue[MAX_COMBINED:]
        text = " ".join(a.text() for a in items)
        if self.queue:
            text += f" {len(self.queue)} more finished; they're on screen."
            items, self.queue = items + self.queue, []
        self.last_spoken = self.clock()
        for a in items:
            a.tries += 1
        return items, text

    def requeue(self, items: list[Announcement]) -> None:
        """Not delivered (interrupted, refused or unknown): offered once more."""
        again = [a for a in items if a.tries < 2]
        self.queue = again + self.queue

    def clear(self) -> None:
        self.queue = []


__all__ = ["ANNOUNCE", "Announcements", "GrantInvalid", "KINDS", "MAX_READBACKS", "Match",
           "Offer", "OfferBook", "PHRASE", "RELAY_TIMEOUT_S", "SPACING_S", "WINDOW_S",
           "match", "mint_grant", "normalise", "offer_version", "outcome_line", "read_back",
           "refusal_line", "verify_grant"]  # fmt: skip
