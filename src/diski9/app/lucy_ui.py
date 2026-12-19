"""The Lucy workspace in the Dash app (Phase 9 CP9.6-D).

* ``/lucy`` - the owner-only workspace: conversation on the left; on the right the match in
  context ("Talking about"), earlier matches of this session, and the AI allowance.
* the dock - a compact conversation available on every other page (same session and
  thread), opened from the Lucy button or from "Ask Lucy" in the Match Lab's Investigate
  stage, which sets that match in context.

Server-side control: every callback goes through :class:`~diski9.lucy.LucyService`, which
refuses guests and accounts without ``lucy.research``; the tab, dock and Ask Lucy button
are also not rendered for them. With no Lucy service configured an entitled owner sees
"Lucy is unavailable"; the rest of Diski 9 is unaffected.

Both views use pattern-matched ids (``{"type": ..., "w": "lw"|"ld"}``) so one callback
updates whichever views are on screen. Turns are transcript-shaped; the orb has the
idle, thinking and (CP9.6-E) researching states.
"""

from __future__ import annotations

import json
import logging

from dash import ALL, Input, Output, State, dcc, html, no_update
from dash.exceptions import PreventUpdate

from diski9.lucy.context import (
    STATE_WORDS,
    ContextError,
    resolve_context,
    stored_fixtures,
    upcoming_fixtures,
)
from diski9.lucy.demo_model import DEMO_LABEL
from diski9.lucy.service import LucyRefused, StaleContext

from . import lucy_your_view_ui
from .icons import icon
from .links import RESEARCH, lab_href
from .lucy_markdown import Refs
from .lucy_markdown import render as render_markdown

log = logging.getLogger(__name__)

PATH = "/lucy"
WORKSPACE, DOCK = "lw", "ld"
CHIPS = (
    "Who's stronger on Power and Tempo?",
    "How's the recent form?",
    "Have they met before?",
    "When is kick-off?",
)
# the structured research areas Analyse Match will cover (CP9.6-E; the accepted methodology)
RESEARCH_AREAS = (
    "Squad & Availability",
    "Fitness & Scheduling",
    "Tactics & Management",
    "Match Conditions & Motivation",
    "Match Context",
)
TALK_SOON = (
    "Talking to Lucy is coming in a later step. When it arrives you'll be able to switch "
    "between typing and speaking about the same match, and this conversation will carry on."
)
DEMO_USAGE_NOTE = (
    "Demonstration only: simulated usage in a temporary in-memory ledger. No provider is "
    "called, nothing is spent and the live ledger is not touched."
)
USAGE_NOTE = (
    "Viewing existing football data and ratings does not incur AI charges. Conversations, "
    "web searches and new investigations use your AI allowance."
)
# the dock's own elements exist only for an entitled owner: pattern ids, so the callbacks
# below simply match nothing for everyone else
FAB, CLOSE, DOCKBOX = (
    {"type": "lucy-fab", "k": 0},
    {"type": "lucy-close", "k": 0},
    {"type": "lucy-dockbox", "k": 0},
)
UNAVAILABLE = "Lucy is unavailable right now. The rest of Diski 9 works as usual."
OWNER_ONLY = "Lucy is available to the owner only."


# ----------------------------------------------------------------- access
def service():
    from flask import current_app, has_app_context

    return current_app.config.get("DISKI9_LUCY") if has_app_context() else None


def _principal():
    from flask import current_app, has_request_context

    svc = service()
    if svc is not None:
        return svc.principal()
    if has_request_context() and "DISKI9_AUTH" in current_app.config:
        from diski9.backend.auth.web import current_principal

        return current_principal()
    return None


def visible() -> bool:
    """Whether this request's principal may see Lucy (tab, dock, Ask Lucy). Display only:
    the service refuses every action for anyone else."""
    svc = service()
    if svc is not None:
        return svc.entitled()
    p = _principal()
    if p is None:
        return False
    from diski9.backend.auth.permissions import Forbidden, NotAuthenticated, require_feature

    try:
        require_feature(p, "lucy.research")
    except (NotAuthenticated, Forbidden):
        return False
    return bool(getattr(p, "onboarded", False))


def local_kickoff(kickoff) -> str:
    """Kick-off in the Match Lab's user-facing convention (local time and zone label, e.g.
    'Sat 03 Oct, 16:00 SAST'); stored values stay UTC."""
    from flask import current_app, has_app_context

    data = current_app.config.get("DISKI9_DATA") if has_app_context() else None
    if data is not None:
        try:
            return f"{data.local(str(kickoff))} {data.tz_label}"
        except (TypeError, ValueError):
            pass
    from diski9.lucy.demo_model import local_kickoff as fallback

    return fallback(kickoff)


def allowance(svc) -> dict:
    try:
        return svc.allowance()
    except LucyRefused:
        return {"state": "ok", "message": ""}


def status_bar(a: dict) -> list:
    """The persistent allowance status (shown once, above the composer, instead of a
    notice per attempt)."""
    if a.get("state", "ok") == "ok":
        return []
    return [icon("info", "ic-sm"), html.Span(a["message"])]


# ------------------------------------------------------------- components
def orb(w: str, size: str = "", state: str = "idle") -> html.Div:
    """CP9.8 K5: the reusable conversational status orb. Decorative only (``aria-hidden``):
    its state is always also given in words (``orb_label``). ``data-state`` is set from the
    authoritative Talk and Chat states by the page scripts (``lucy_talk.js``,
    ``lucy_live.js``); CP9.9's Presenter reuses it."""
    return html.Div(
        [html.Span(className="lucy-orb-core"), html.Span(className="lucy-orb-ring")],
        id={"type": "lucy-orb", "w": w},
        className=f"lucy-orb {size} {state}".strip(),
        **{"aria-hidden": "true", "data-lucy-orb": "", "data-state": state},
    )


# K5: the orb's states, in words (the label always accompanies the animation)
ORB_LABELS = {
    "idle": "Ready", "listening": "Listening", "recognising": "Hearing you",
    "thinking": "Thinking", "checking": "Checking the data", "preparing": "Getting ready to speak",
    "speaking": "Speaking", "paused-stop": "Stopped", "paused-wait": "Waiting",
    "interrupted": "Interrupted", "muted": "Microphone muted", "unavailable": "Talk unavailable",
    "disconnected": "Disconnected", "failed": "Something went wrong",
}  # fmt: skip


def orb_status(w: str) -> html.Div:
    """K5: a small orb with its state in words, beside the Chat | Talk switch, for both
    modes (one Lucy). The words are a polite status, changed only on a state change."""
    return html.Div(
        [orb(w, "sm"), html.Span(ORB_LABELS["idle"], className="lucy-orb-label",
                                 role="status",
                                 **{"aria-live": "polite", "data-lucy-orb-label": ""})],
        className="lucy-orb-status",
    )  # fmt: skip


UNSPOKEN_REST = "The rest wasn't spoken - read it here"
UNSPOKEN_ALL = "Not spoken - Lucy's full answer, to read"


def _bubble(turn, w: str, c=None, heard: int | None = None):
    """One saved turn. K5: a spoken owner message is marked as said; Lucy's reply shows what
    was actually spoken (the D5 heard record) with the unspoken remainder collapsed and
    labelled, never as if it had been said."""
    if turn.role == "owner":
        from diski9.lucy.engine import SPOKEN_MARK

        kids = [html.Div(turn.text, className="lucy-text")]
        if SPOKEN_MARK in (turn.checked or ()):
            kids.append(html.Span([icon("mic", "ic-sm"), "said"], className="lucy-said",
                                  title="Spoken in Talk"))  # fmt: skip
        return html.Div(kids, className="lucy-msg owner" + (
            " spoken" if SPOKEN_MARK in (turn.checked or ()) else ""))  # fmt: skip
    if turn.role == "notice":
        return html.Div(
            [icon("info", "ic-sm"), html.Span(turn.text)],
            className=f"lucy-notice {turn.status}",
            role="status",
        )
    # Lucy's replies are untrusted model text: light Markdown rendered safely (Stage 2, F),
    # with safe links and the current match's name for its internal id (enhancement F)
    refs = Refs(fixture=(c.fixture_id, c.label)) if c is not None else None
    if heard is not None and heard < len(turn.text):
        cut = max(0, min(heard, len(turn.text)))
        said, rest = turn.text[:cut].rstrip(), turn.text[cut:].lstrip()
        kids = []
        if said:
            kids.append(html.Div(render_markdown(said, refs), className="lucy-text lucy-md"))
        kids.append(html.Details(
            [html.Summary(UNSPOKEN_REST if said else UNSPOKEN_ALL),
             html.Div(render_markdown(rest if said else turn.text, refs),
                      className="lucy-text lucy-md")],
            className="lucy-unspoken"))  # fmt: skip
    else:
        kids = [html.Div(render_markdown(turn.text, refs), className="lucy-text lucy-md")]
    if turn.checked:
        kids.append(
            html.Div(
                [icon("check", "ic-sm"), "Checked " + ", ".join(turn.checked)],
                className="lucy-checked",
            )
        )
    return html.Div(
        [html.Span(className="lucy-avatar"), html.Div(kids, className="lucy-body")],
        className="lucy-msg lucy",
    )


def welcome(ctx_obj) -> html.Div:
    if ctx_obj is None:
        text = (
            "Hi, I'm Lucy. Choose a match and ask me anything about it: Power and Tempo, "
            "recent form, head-to-head or the fixture itself. I'll check the data first."
        )
    else:
        text = (
            f"We're on {ctx_obj.label}. Ask me what you'd like to know; I'll check the data "
            "before I answer."
        )
    return html.Div(
        [
            html.Span(className="lucy-avatar"),
            html.Div(html.Div(text, className="lucy-text"), className="lucy-body"),
        ],
        className="lucy-msg lucy welcome",
    )


CARD_STATE = {
    "research_started": "Lucy's full research has started.",
    "research_used": "This research offer was used.",
    "cancelled": "Cancelled. Nothing was started.",
    "offer_used": "This offer was used.",
    "already_running": "Research for this match is already running.",
    "created": "Lucy is reassessing your point.",
    "pending": "Lucy is trying the reassessment again.",
    "returned": "Already recorded.",
    "answered": "Lucy has already answered this.",
    "agreed": "Accepted. This is now Lucy's current assessment.",
    "approved": "Approved.",
    "declined": "Declined.",
    "decided_already": "Already decided.",
    "superseded": "Superseded by Lucy's current assessment.",
    "dismissed": "Not now.",
    "stale": "Out of date. Nothing was done here.",
}


def _card(cards: list, w: str, *, reassessing: bool) -> html.Div:
    """One inline confirmation card. After a reassessment that changes Lucy's current
    assessment there is exactly one ("Accept Lucy's reassessment?", Option B): it lists
    every change it accepts and Accept records the acceptance (the existing agreement
    round); "Not now" writes nothing. Compact, plain football language; the buttons carry
    signed tokens."""
    tok, c, words, state = cards[0]
    act = c["act"]
    title = words.get("title")
    lines = [html.Div(title, className="lucy-cc-title")]
    if words.get("change"):
        lines.append(html.Div(words["change"], className="lucy-cc-change"))
    for where, delta in words.get("changes") or ():
        lines.append(html.Div([html.Span(where, className="lucy-cc-where"),
                               html.Span(delta, className="lucy-cc-delta")],
                              className="lucy-cc-rev"))  # fmt: skip
    if words.get("point"):
        lines.append(html.Div(html.Q(words["point"]), className="lucy-cc-point"))
    if words.get("conditions"):
        if words.get("conditions_note"):  # Option B: conditional parts are never accepted
            lines.append(html.Div(words["conditions_note"], className="lucy-cc-extra"))
        lines.append(html.Ul([html.Li(x) for x in words["conditions"]], className="lucy-cc-cond"))
    if words.get("extra"):
        lines.append(html.Div(words["extra"], className="lucy-cc-extra"))
    lines.append(html.Div(words.get("cost") or "", className="lucy-cc-cost"))
    if state is not None:
        text = CARD_STATE.get(state, "Done.")
        if state == "dismissed" and words.get("later"):  # S6C: what "Not now" left
            text = words["later"]
        if state in ("created", "pending") and not reassessing:
            text = "Done. See Lucy's reply below."
        lines.append(html.Div([icon("check", "ic-sm"), " ", text], className="lucy-cc-done",
                              role="status"))  # fmt: skip
    else:
        buttons = [html.Button(words2["go"], id={"type": "lucy-card-go", "w": w, "t": t},
                               n_clicks=0, type="button",
                               className="ch-btn small lucy-r-go" if i == 0 or act != "decide"
                               else "ch-btn small")
                   for i, (t, _, words2, _) in enumerate(cards)]  # fmt: skip
        if words.get("no"):
            buttons.append(html.Button(words["no"], id={"type": "lucy-card-no", "w": w, "t": tok},
                                       n_clicks=0, type="button",
                                       className="ch-btn small lucy-cc-no"))  # fmt: skip
        lines.append(html.Div(buttons, className="lucy-cc-actions"))
    return html.Div(lines, className=f"lucy-cc lucy-cc-{act}", role="group",
                    **{"aria-label": title or "Confirmation"})  # fmt: skip


def _cards_under(entries: list, w: str, reassessing: bool) -> list:
    """Group a reply's cards: one card per action, Approve and Decline of the same
    revision together."""
    groups: dict = {}
    for e in entries:
        c = e[1]
        key = ("decide", c.get("rev")) if c["act"] == "decide" else (c["act"], c["n"])
        groups.setdefault(key, []).append(e)
    for lst in groups.values():  # a revision's card shows the state of either decision
        state = next((x[3] for x in lst if x[3] is not None), None)
        if state is not None:
            lst[0] = (*lst[0][:3], state)
    return [_card(lst, w, reassessing=reassessing) for lst in groups.values()]


def _assess_cap() -> str:
    from diski9.lucy.challenges import _up
    from diski9.lucy.collaboration import assessment_reserved_usd

    return _up(assessment_reserved_usd())


def _with_unsaved(svc, s, turns) -> list:
    """S6-R: the saved turns with any charged exchange that could not be saved (held in
    memory), each followed by a notice saying so, in time order."""
    try:
        held = svc.unsaved_for(s, s.active)
    except Exception:  # noqa: BLE001 - the saved conversation still shows
        held = []
    if not held:
        return list(turns)
    from diski9.lucy.sessions import Turn
    from diski9.lucy.unsaved import UNSAVED_NOTICE

    items = [(t.at, 0, i, [t]) for i, t in enumerate(turns)]
    for j, ex in enumerate(held):
        note = Turn("notice", UNSAVED_NOTICE, ex[-1].at, status="failed")
        items.append((ex[0].at, 1, j, [*ex, note]))
    try:
        items.sort(key=lambda x: (x[0], x[1], x[2]))
    except TypeError:  # times not comparable: held exchanges after the saved ones
        items.sort(key=lambda x: (x[1], x[2]))
    return [t for *_, group in items for t in group]


def transcript(svc, w: str, blocked: bool = False) -> list:
    s = svc.open()
    c = svc.context(s)
    turns = s.thread().turns
    try:
        cards = svc.cards_for(s, s.active) if s.active is not None else {}
        reassessing = s.active is not None and svc.assessing(s.active)
    except Exception:  # noqa: BLE001 - no cards; the conversation still shows
        cards, reassessing = {}, False
    try:  # CP9.7 Stage 2c: Your View proposal cards
        yv_cards = svc.your_view_cards_for(s, s.active) if s.active is not None else {}
    except Exception:  # noqa: BLE001
        yv_cards = {}
    out = [welcome(c)]
    from diski9.lucy.engine import _heard_map

    shown = _with_unsaved(svc, s, turns)
    heard = _heard_map(shown)  # K5: what of each reply was actually spoken (D5 records)
    for t in shown:
        out.append(_bubble(t, w, c, heard.get(id(t))))
        if t.seq is not None and t.seq in cards:
            out += _cards_under(cards[t.seq], w, reassessing)
        if t.seq is not None and t.seq in yv_cards:
            out.append(lucy_your_view_ui.card(yv_cards[t.seq], w))
    if not turns:
        out.append(
            html.Div(
                [
                    html.Button(
                        t,
                        id={"type": "lucy-chip", "w": w, "i": i},
                        n_clicks=0,
                        className="lucy-chip",
                        type="button",
                        disabled=blocked,
                    )
                    for i, t in enumerate(CHIPS)
                ]
                if c is not None
                else [],
                className="lucy-chips",
            )
        )
    if reassessing:  # R5: a plain status line, no buttons; refreshed when Lucy finishes
        out.append(
            html.Div(
                [
                    html.Span(className="lucy-dots"),
                    f" Lucy is reassessing your point (a paid check, up to US${_assess_cap()}).",
                ],
                className="lucy-assessing",
                role="status",
            )
        )
        out.append(dcc.Interval(id={"type": "lucy-assess-poll", "w": w}, interval=1500))
    return out


# CP9.6 Stage 2 (B): loading a match reads stored information only; shown while a change
# of match is in flight (body[data-lucy-loading="1"]), distinct from Lucy thinking about a
# question ("Thinking…") and from a paid investigation ("Analysing match…").
LOADING_MATCH = "Loading match\u2026 stored information only, no AI charge"


def loading_note() -> html.Span:
    return html.Span(LOADING_MATCH, className="lucy-loading-note", role="status")


def context_chip(c) -> list:
    if c is None:
        return [html.Span("No match selected", className="lucy-ctx-none"), loading_note()]
    return [html.Span("Talking about", className="lucy-ctx-k"),
            html.B(c.label, **{"data-lucy-fixture": str(c.fixture_id)}),
            loading_note()]  # fmt: skip


def composer(w: str, blocked: bool = False) -> html.Div:
    return html.Div(
        [
            dcc.Input(
                id={"type": "lucy-input", "w": w},
                type="text",
                value="",
                placeholder="Ask Lucy about this match…",
                debounce=False,
                autoComplete="off",
                maxLength=2000,
                disabled=blocked,
                className="lucy-input",
            ),
            html.Button(
                [icon("send"), html.Span("Send", className="sr-only")],
                id={"type": "lucy-send", "w": w},
                n_clicks=0,
                type="button",
                disabled=blocked,
                className="lucy-send",
                title="Send",
            ),
        ],
        className="lucy-composer",
    )


def hold_note(w: str) -> html.Div:
    """CP9.6 enhancement J: the composer's status line for a message held while a match
    loads (filled as plain text by ``diski9.js``; empty otherwise)."""
    return html.Div(
        "",
        id={"type": "lucy-hold", "w": w},
        className="lucy-hold",
        role="status",
        **{"aria-live": "polite"},
    )


def conversation(svc, w: str, talk=None) -> list:
    """The one conversation. ``talk`` (the workspace's Talk controls) sits between the
    conversation and the composer (K5 refinement: a compact strip, conversation first)."""
    a = allowance(svc)
    blocked = a.get("state", "ok") != "ok"
    return [
        html.Div(
            transcript(svc, w, blocked),
            id={"type": "lucy-transcript", "w": w},
            className="lucy-transcript",
            role="log",
            **{"aria-live": "polite", "aria-label": "Conversation with Lucy"},
        ),
        # K5: Talk's live words, in the same conversation (page memory only; never stored
        # or sent). Not announced word by word: the saved exchange replaces them once.
        html.Div(
            [], className="lucy-live-bubbles", **{"data-lucy-captions": w, "aria-live": "off"}
        ),  # fmt: skip
        *([talk] if talk is not None else []),
        html.Div(
            status_bar(a),
            id={"type": "lucy-status", "w": w},
            className="lucy-status",
            role="status",
        ),
        hold_note(w),
        composer(w, blocked),
    ]


def talk_offered() -> bool:
    """CP9.8 Stage B: Talk controls are shown only in live mode with voice switched on. The
    server still checks the owner, the voice entitlement and approved prices on start."""
    from diski9.lucy.voice_config import voice_enabled

    return live_mode() == "livekit" and voice_enabled()


def mode_switch() -> html.Div:
    """Chat | Talk. Talk is live when offered (CP9.8 Stage B), otherwise a placeholder.
    Switching keeps the same match, thread and research context: both modes show the one
    conversation."""
    soon = [] if talk_offered() else [html.Span("Soon", className="lucy-soon")]
    return html.Div(
        [
            html.Button(
                [icon("message", "ic-sm"), "Chat"],
                id={"type": "lucy-mode", "m": "chat"},
                n_clicks=0,
                type="button",
                className="lucy-mode",
                **{"aria-pressed": "true"},
            ),
            html.Button(
                [icon("mic", "ic-sm"), "Talk", *soon],
                id={"type": "lucy-mode", "m": "talk"},
                n_clicks=0,
                type="button",
                className="lucy-mode",
                **{"aria-pressed": "false"},
            ),
        ],
        className="lucy-modes",
        role="group",
        **{"aria-label": "Chat or talk to Lucy"},
    )


TALK_NOTE = (
    "Lucy listens while Talk is on and answers aloud. Her replies also appear in the "
    "conversation, with any detail on screen. Nothing is recorded; what you say is kept as "
    "text for this research week, like Chat."
)


def _talk_btn(label: str, kind: str, primary: bool = False) -> html.Button:
    return html.Button(label, type="button", disabled=kind != "start",
                       className="ch-btn small" + (" primary" if primary else ""),
                       **{"data-lucy-talk": kind})  # fmt: skip


def talk_panel(w: str = WORKSPACE) -> html.Div:
    """Talk. When offered (CP9.8 Stage B): start, mute, stop speaking, wait and end
    controls and a live state line driven by the Talk client. K5 refinement: a compact
    strip under the conversation (no second orb: the bar's orb, with its words, is the one
    animated status); the composer stays usable while Talk is on (typed messages share the
    Talk room and its safeguards). Otherwise the placeholder: no microphone access, no
    voice session, no speech recognition or synthesis."""
    if talk_offered():
        return html.Div(
            [
                html.Div(
                    [
                        html.P(
                            "Talk is off.",
                            className="lucy-talk-state",
                            role="status",
                            **{
                                "data-lucy-talk-state": "",
                                "data-state": "off",
                                "data-lucy-talk-w": w,
                                "aria-live": "polite",
                            },
                        ),  # fmt: skip
                        html.Div(
                            [
                                _talk_btn("Start talking", "start", primary=True),
                                _talk_btn("Mute", "mute"),
                                _talk_btn("Stop speaking", "stop"),
                                _talk_btn("Wait", "wait"),
                                _talk_btn("End Talk", "end"),
                            ],
                            className="lucy-talk-controls",
                            role="group",
                            **{"aria-label": "Talk controls"},
                        ),
                    ],
                    className="lucy-talk-row",
                ),
                # K5: the prominent paused state with its Resume (K2 review decision)
                html.Div(
                    [
                        html.Span("", **{"data-lucy-paused-text": ""}),
                        _talk_btn("Resume", "resume", primary=True),
                    ],
                    className="lucy-paused",
                    role="status",
                    hidden=True,
                    **{"data-lucy-paused": "", "aria-live": "polite"},
                ),  # fmt: skip
                # CP9.8 C1/C3: context and frequency notices (text only, set by the client)
                html.P(
                    "",
                    className="lucy-talk-notice small",
                    role="status",
                    **{"data-lucy-talk-notice": "", "aria-live": "polite"},
                ),  # fmt: skip
                # the privacy note: shown in full while Talk is off (before it starts)
                html.P(TALK_NOTE, className="muted small lucy-talk-note"),
            ],
            className="lucy-talk live",
            role="region",
            **{"aria-label": "Talk mode"},
        )
    return html.Div(
        [
            orb("talk", "xl"),
            html.H3("Talk to Lucy"),
            html.P(TALK_SOON, className="muted small"),
            html.Button(
                "Continue in Chat",
                id={"type": "lucy-mode", "m": "chat-back"},
                n_clicks=0,
                type="button",
                className="ch-btn small",
            ),
        ],
        className="lucy-talk",
        **{"aria-label": "Talk mode (coming soon)"},
    )


OPEN_LAB = "Open in Match Lab"


def open_lab(c) -> html.Div | dcc.Link:
    """CP9.6 enhancement C: "Open in Match Lab", directly under the Talking About heading.
    The same dedicated link as before (``/lab?fixture=<id>&ctx=research``, client-side, no
    callback); visibly disabled when no match is chosen. The navbar's Match Lab link is
    separate and keeps its own behaviour."""
    kids = [icon("tactics", "ic-sm"), html.Span(OPEN_LAB), html.Span("\u2192",
            className="lucy-open-lab-arrow", **{"aria-hidden": "true"})]  # fmt: skip
    if c is None:
        return html.Div(kids, className="lucy-open-lab disabled", role="link",
                        title="Choose a match first", **{"aria-disabled": "true"})  # fmt: skip
    return dcc.Link(kids, href=lab_href(c.fixture_id, RESEARCH), className="lucy-open-lab")


def match_card(svc, c) -> list:
    """The match in context, with the model's figures where the research state allows."""
    data = None
    from flask import current_app

    data = current_app.config.get("DISKI9_DATA")
    options = [
        {
            "label": f"{f['home_team']} v {f['away_team']} · {f['competition']}",
            "value": f["fixture_id"],
        }
        # alphabetical by home team, then away team, then kick-off (presentation only:
        # the eligible fixtures, labels and selection behaviour are unchanged)
        for f in sorted(
            upcoming_fixtures(svc.store),
            key=lambda f: (
                str(f.get("home_team", "")).casefold(),
                str(f.get("away_team", "")).casefold(),
                str(f.get("kickoff", "")),
            ),
        )  # fmt: skip
    ]
    picker = dcc.Dropdown(
        id={"type": "lucy-pick", "w": WORKSPACE},
        options=options,
        value=c.fixture_id if c else None,
        clearable=False,
        placeholder="Choose a match",
        className="lucy-pick",
    )
    kids = [html.Div("Talking about", className="lucy-card-k"), open_lab(c), picker]
    if c is None:
        kids.append(
            html.P(
                "Choose a match, or use Ask Lucy in the Match Lab's Investigate stage.",
                className="muted small",
            )
        )
        return kids
    kids.append(
        html.Div(
            [html.Span(c.competition), " · ", html.Span(local_kickoff(c.kickoff))],
            className="muted small",
        )
    )
    kids.append(
        html.Span(
            STATE_WORDS.get(c.state or "", "Research context unavailable"),
            className=f"lucy-state s-{(c.state or 'x').lower()}",
        )
    )
    if data is not None and c.state in ("A", "B"):
        try:
            from diski9.screener.starting_point import starting_point

            r, _, _ = data.detail(c.fixture_id)
            sp = starting_point(r) if r else None
        except Exception:  # noqa: BLE001 - the card is informative, never blocking
            sp = None
        if sp:
            eg, pr = sp["estimated_goals"], sp["probabilities"]
            kids.append(
                html.Div(
                    [
                        html.Div(
                            [html.Span(c.home), html.B(f"{eg['home']:.2f}")], className="lucy-eg"
                        ),
                        html.Div(
                            [html.Span(c.away), html.B(f"{eg['away']:.2f}")], className="lucy-eg"
                        ),
                    ],
                    className="lucy-egs",
                )
            )
            kids.append(
                html.Div(
                    [
                        html.Span(f"Home {pr['home'] * 100:.1f}%"),
                        html.Span(f"Draw {pr['draw'] * 100:.1f}%"),
                        html.Span(f"Away {pr['away'] * 100:.1f}%"),
                    ],
                    className="lucy-probs muted small",
                )
            )
            kids.append(
                html.Div(
                    "Estimated goals and match-result chances"
                    + (" (market-implied)" if c.state == "B" else ""),
                    className="muted small",
                )
            )
    return kids


def research_card(c) -> list:
    """The Match research card (CP9.6-E: ``lucy_research_ui``)."""
    from .lucy_research_ui import research_card as card

    return card(service(), c)


def findings_view(c) -> list:
    from .lucy_research_ui import findings

    return findings(service(), c)


def _data():
    from flask import current_app, has_app_context

    return current_app.config.get("DISKI9_DATA") if has_app_context() else None


def reference_view(c, market: str = "1X2") -> list:
    """The Match Reference below the workspace (re-rendered whole on every match change,
    so no figure of the previous match can remain). CP9.6-E: with Lucy's research view
    (original or approved revision) as its own labelled column."""
    from .lucy_reference import reference
    from .lucy_views import select

    research, saved = None, None
    svc = service()
    if c is not None and svc is not None:
        try:
            research = select(svc.research_view(c.fixture_id), svc.view_choice(c.fixture_id))
        except LucyRefused:
            research = None
        saved = saved_view(svc, c.fixture_id)
    return reference(_data(), c.fixture_id if c else None, market, research=research,
                     saved=saved)  # fmt: skip


def saved_view(svc, fixture_id):
    """The owner's saved Your View for the reference's fourth perspective (read fresh on
    every draw: after an accepted reassessment, an Apply, or a return from the Match
    Lab), or None where it can't be read here."""
    try:
        return svc.saved_your_view(fixture_id)
    except Exception:  # noqa: BLE001 - shown as unavailable, never blocking
        return None


WEEK_TITLE = "This Week's Matches"


def week_labels(svc, fixture_ids) -> tuple[dict, set]:
    """Names for This Week's Matches (CP9.6 enhancement G) and the ids already played.
    Upcoming fixtures first; then the local football store by id (a match that has kicked
    off or finished keeps its name); then the teams recorded in the saved research input;
    only then "Match no longer listed (ref <id>)". Stored data only: no provider or
    API-Football call."""
    labels = {f["fixture_id"]: f"{f['home_team']} v {f['away_team']}"
              for f in upcoming_fixtures(svc.store)}  # fmt: skip
    played: set = set()
    missing = [i for i in fixture_ids if i not in labels]
    try:
        stored = stored_fixtures(svc.store, missing) if missing else {}
    except Exception:  # noqa: BLE001 - names are informative; the list still shows
        log.warning("lucy: stored fixture names unavailable", exc_info=True)
        stored = {}
    for i in missing:
        if i in stored:
            labels[i] = f"{stored[i]['home_team']} v {stored[i]['away_team']}"
            if stored[i]["played"]:
                played.add(i)
            continue
        try:
            teams = svc.saved_research_teams(i)
        except Exception:  # noqa: BLE001 - as above
            teams = None
        labels[i] = f"{teams[0]} v {teams[1]}" if teams else f"Match no longer listed (ref {i})"
    return labels, played


def recent_card(svc) -> list:
    """This Week's Matches (CP9.6 Stage 2, finding C): matches discussed or researched this
    research week (until Monday 00:00 SAST), once each, latest first, the current one
    marked. Each opens its own conversation; nothing here costs anything."""
    try:
        matches = svc.week_matches()
    except LucyRefused:
        matches = []
    weekly = svc.sessions.persistent
    if not matches:
        return [
            html.Div(WEEK_TITLE, className="lucy-card-k"),
            html.P(
                "Matches you discuss or research this week appear here, each with its own "
                "conversation, until Monday 00:00 SAST."
                if weekly
                else "Matches you discuss or research appear here, each with its own "
                "conversation, until the session ends.",
                className="muted small",
            ),
        ]
    labels, played = week_labels(svc, [m["fixture_id"] for m in matches])

    def tags(m) -> str:
        t = []
        if m["researched_at"] is not None:
            t.append("Researched")
        if m["talked"]:
            t.append("Conversation")
        return " · ".join(t)

    rows = []
    for m in matches:
        f, label = m["fixture_id"], labels[m["fixture_id"]]
        body = [html.Span(label, className="lucy-week-name")]
        if f in played:
            body.append(html.Span("played", className="lucy-week-played"))
        if m["current"]:
            body.append(html.Span("Current", className="lucy-week-now"))
        if tags(m):
            body.append(html.Span(tags(m), className="lucy-week-tags"))
        rows.append(
            html.Div(body, className="lucy-resume current", **{"aria-current": "true"})
            if m["current"]
            else html.Button(
                body,
                id={"type": "lucy-resume", "f": f},
                n_clicks=0,
                type="button",
                className="lucy-resume",
                **{"data-lucy-f": str(f), "data-lucy-label": label},
            )  # fmt: skip
        )
    return [html.Div(WEEK_TITLE, className="lucy-card-k"),
            html.Div(rows, className="lucy-resumes")]  # fmt: skip


def usage_card(svc) -> list:
    try:
        u = svc.usage()
    except Exception:  # noqa: BLE001 - the allowance is informative only
        return [
            html.Div("AI allowance", className="lucy-card-k"),
            html.P("Usage is unavailable right now.", className="muted small"),
        ]
    ceiling, used = u["ceiling_usd"], u["used_usd"]
    pct = 0 if not ceiling else min(100.0, float(used / ceiling * 100))
    demo = bool(getattr(svc, "demo", False))
    return [
        html.Div(
            "Demonstration allowance (simulated)" if demo else "AI allowance this month",
            className="lucy-card-k",
        ),
        html.Div(DEMO_USAGE_NOTE, className="lucy-sim") if demo else None,
        html.Div(
            [html.B(f"US${used:.2f}"), html.Span(f" of US${ceiling:.2f} used", className="muted")],
            className="lucy-use",
        ),
        html.Div(
            html.Div(className="lucy-bar-fill", style={"width": f"{pct:.1f}%"}),
            className="lucy-bar",
            role="img",
            **{"aria-label": f"{pct:.0f}% of the monthly allowance used"},
        ),
        html.P(USAGE_NOTE, className="muted small"),
        html.Details(
            [
                html.Summary("Details"),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Span("Simulated settled usage" if demo else "Settled usage"),
                                html.B(f"US${u['settled_usd']:.4f}"),
                            ]
                        ),
                        html.Div(
                            [
                                html.Span("Reserved now (temporary maximum)"),
                                html.B(f"US${u['reserved_usd']:.4f}"),
                            ]
                        ),
                        html.Div(
                            [
                                html.Span(
                                    "Simulated provider cost" if demo else "Estimated provider cost"
                                ),
                                html.B(f"US${u['estimated_usd']:.4f}"),
                            ]
                        ),
                        html.Div(
                            [
                                html.Span("Remaining allowance"),
                                html.B(f"US${u['remaining_usd']:.2f}"),
                            ]
                        ),
                    ],
                    className="lucy-kv",
                ),
            ],
            className="lucy-details",
        ),
    ]


def _shell_state(message: str, *, link=True) -> html.Div:
    return html.Div(
        [
            orb(WORKSPACE, "lg", "off"),
            html.H1("Lucy", className="ch-h1"),
            html.P(message, className="muted"),
            dcc.Link("Go to Home", href="/", className="ch-btn") if link else None,
        ],
        className="ch-page lucy-page lucy-empty-state",
    )


def _running(svc, c) -> bool:
    if svc is None or c is None:
        return False
    try:
        return bool((svc.research_progress(c.fixture_id) or {}).get("status") == "running")
    except LucyRefused:
        return False


def page() -> html.Div:
    """The ``/lucy`` workspace for this request's principal."""
    svc = service()
    if not visible():
        return _shell_state(OWNER_ONLY)
    if svc is None:
        return _shell_state(UNAVAILABLE)
    try:
        s = svc.open()
    except LucyRefused:
        return _shell_state(OWNER_ONLY)
    c = svc.context(s)
    head = html.Div(
        [
            orb(WORKSPACE, "lg"),
            html.Div(
                [
                    html.H1("Lucy", className="ch-h1 lucy-title"),
                    html.Div("Your football research companion", className="lucy-sub"),
                ]
            ),
            html.Div(html.Span(DEMO_LABEL, className="lucy-demo"), className="lucy-head-end")
            if svc.demo
            else None,
        ],
        className="lucy-head",
    )
    return html.Div(
        [
            head,
            html.Div(
                [
                    html.Section(
                        [
                            html.Div(
                                [
                                    html.Div(
                                        context_chip(c),
                                        id={"type": "lucy-ctx", "w": WORKSPACE},
                                        className="lucy-ctx",
                                    ),
                                    orb_status(WORKSPACE),
                                    mode_switch(),
                                ],
                                className="lucy-bar-top",
                            ),
                            *conversation(svc, WORKSPACE, talk=talk_panel()),
                        ],
                        id={"type": "lucy-convo", "w": WORKSPACE},
                        className="lucy-convo ml-card",
                        **{"aria-label": "Conversation"},
                    ),
                    html.Aside(
                        [
                            html.Div(
                                match_card(svc, c),
                                id={"type": "lucy-match", "w": WORKSPACE},
                                className="ml-card lucy-card",
                            ),
                            html.Div(
                                research_card(c),
                                id={"type": "lucy-research", "w": WORKSPACE},
                                className="ml-card lucy-card lucy-research",
                            ),
                            html.Div(
                                recent_card(svc),
                                id={"type": "lucy-recent", "w": WORKSPACE},
                                className="ml-card lucy-card",
                            ),
                            html.Div(
                                usage_card(svc),
                                id={"type": "lucy-usage", "w": WORKSPACE},
                                className="ml-card lucy-card",
                            ),
                        ],
                        className="lucy-side",
                    ),
                ],
                className="lucy-grid",
            ),
            html.Section(
                findings_view(c),
                id={"type": "lucy-findings", "w": WORKSPACE},
                className="lucy-findings",
                **{"aria-label": "Lucy's research", "aria-live": "polite"},
            ),
            dcc.Interval(
                id={"type": "lucy-r-poll", "w": WORKSPACE},
                interval=1000,
                disabled=not _running(svc, c),
            ),
            html.Section(
                reference_view(c),
                id={"type": "lucy-ref", "w": WORKSPACE},
                className="lucy-ref",
                **{"aria-label": "Match Reference"},
            ),
        ],
        className="ch-page lucy-page",
    )


def stores() -> list:
    """Always in the shell (harmless when Lucy is not available)."""
    return [
        dcc.Store(id="lucy-dock-open", storage_type="session", data=False),
        dcc.Store(id="lucy-mode-store", storage_type="session", data="chat"),
        dcc.Store(id="lucy-outbox", storage_type="memory"),
        # CP9.6-F live text: the transport (local unless the operator configured LiveKit
        # for a real, non-demonstration service) and Lucy's replies from the worker
        dcc.Store(
            id="lucy-live-cfg",
            storage_type="memory",
            data={"transport": live_mode(), "talk": talk_offered()},
        ),  # fmt: skip
        dcc.Store(id="lucy-live-in", storage_type="memory"),
        dcc.Store(id="lucy-live-loaded", storage_type="memory"),
        # CP9.6 Stage 1 match-context binding: the (match, generation) the screen is
        # drawn for (every action sends it back and is refused if it is no longer
        # current), and the latest ordered request to change it
        dcc.Store(id="lucy-ctx-cur", storage_type="memory", data=_binding()),
        # Stage 2 (D): pressed by the browser (never by the owner) to redraw the current
        # match when an older draw arrived after a newer one
        html.Button(
            id="lucy-ctx-redraw",
            n_clicks=0,
            type="button",
            hidden=True,
            tabIndex="-1",
            **{"aria-hidden": "true"},
        ),  # fmt: skip
        dcc.Store(id="lucy-ctx-req", storage_type="memory"),
        dcc.Store(id="lucy-ctx-drawn", storage_type="memory"),
        # Stage 3: polls while Lucy's confirmed reassessment runs, then redraws the
        # conversation, the findings and the Match Reference once
        dcc.Interval(id="lucy-card-poll", interval=1000, disabled=True),
        # CP9.8 Stage D: a spoken confirmation relayed from Talk (nonce and grant), its
        # outcome back to Talk, and completion outcomes of paid actions for Talk to announce
        dcc.Store(id="lucy-verbal-in", storage_type="memory"),
        dcc.Store(id="lucy-verbal-out", storage_type="memory"),
        dcc.Store(id="lucy-action-cursor", storage_type="memory"),
        dcc.Store(id="lucy-action-out", storage_type="memory"),
        # off unless the page is in Talk mode: no idle server requests otherwise
        dcc.Interval(id="lucy-action-poll", interval=2000, disabled=True),
    ]


def _binding() -> dict | None:
    """The current (match, generation) for the signed-in owner, or None."""
    svc = service()
    if svc is None:
        return None
    try:
        return svc.binding()
    except LucyRefused:
        return None


def live_mode() -> str:
    """``livekit`` when turns run in the production worker; ``local`` otherwise (the
    demonstration always runs locally)."""
    from diski9.lucy.web import transport

    svc = service()
    if svc is None or getattr(svc, "demo", False):
        return "local"
    return transport()


def dock() -> list:
    """The dock and its button (rendered into the shell only for an entitled owner)."""
    if not visible():
        return []
    svc = service()
    if svc is None:
        body = [html.P(UNAVAILABLE, className="muted small lucy-dock-unavail")]
        c = None
    else:
        try:
            s = svc.open()
            c = svc.context(s)
            body = conversation(svc, DOCK)
        except LucyRefused:
            return []
    return [
        html.Button(
            [orb("fab", "sm"), html.Span("Lucy", className="lucy-fab-label")],
            id=FAB,
            n_clicks=0,
            type="button",
            className="lucy-fab",
            title="Talk to Lucy",
            **{"aria-expanded": "false"},
        ),
        html.Div(
            [
                html.Div(
                    [
                        orb(DOCK, "sm"),
                        html.Div(
                            [
                                html.B("Lucy"),
                                html.Div(
                                    context_chip(c),
                                    id={"type": "lucy-ctx", "w": DOCK},
                                    className="lucy-ctx small",
                                ),
                            ],
                            className="lucy-dock-title",
                        ),
                        dcc.Link(
                            icon("arrow-right"),
                            href=PATH,
                            className="lucy-dock-open",
                            title="Open the Lucy workspace",
                        ),
                        html.Button(
                            icon("x"),
                            id=CLOSE,
                            n_clicks=0,
                            type="button",
                            className="lucy-dock-close",
                            title="Close",
                        ),
                    ],
                    className="lucy-dock-head",
                ),
                *body,
            ],
            id=DOCKBOX,
            className="lucy-dock",
            role="dialog",
            **{"aria-label": "Lucy", "aria-modal": "false"},
        ),
    ]


def ask_card(fixture_id: int, label: str) -> html.Div:
    """Investigate's entry point to Lucy (owner only)."""
    return html.Div(
        [
            orb(f"ask-{fixture_id}", "sm"),
            html.Div(
                [
                    html.H3("Ask Lucy about this match", className="ml-card-title"),
                    html.P(
                        f"Talk through {label} with Lucy: form, Power and Tempo, "
                        "head-to-head and the fixture itself.",
                        className="muted small",
                    ),
                ]
            ),
            html.Button(
                "Ask Lucy",
                id={"type": "lucy-ask", "f": fixture_id},
                n_clicks=0,
                type="button",
                className="ch-btn primary lucy-ask",
                **{"data-lucy-f": str(fixture_id), "data-lucy-label": label},
            ),
        ],
        className="ml-card lucy-ask-card",
    )


# --------------------------------------------------------------- callbacks
# CP9.6 Stage 1: one ordered request per change of match. Clicks are detected by their
# counts (a button not seen before counts from zero), the picker by its value; nothing is
# requested when the match is already the one drawn. While a request is out the page is
# marked as loading (actions wait); the binding's arrival clears it (``lucy-ctx-drawn``).
# The server ignores a request older than one it has applied and never draws a change
# that a newer one overtook (see ``lucy_context``).
CTX_CAPTURE_JS = """function(picks, asks, resumes, redraw, cur, askIds, resumeIds, pickOpts) {
    const nu = dash_clientside.no_update;
    const trig = (dash_clientside.callback_context.triggered || []).map(t => t.prop_id || '');
    if (trig.some(p => p.indexOf('lucy-ctx-redraw') === 0)) {
        // Stage 2 (D): an older draw is on screen after this tab's newest change; ask
        // the server to redraw once it has applied that change (``want``)
        document.body.dataset.lucyLoading = '1';
        return {r: 1, want: window.__lucyCtxSent || 0, at: Date.now()};
    }
    const seen = window.__lucyCtxSeen = window.__lucyCtxSeen || {};
    const current = cur && cur.f !== undefined ? cur.f : null;
    let fid = null, ask = false;
    const scan = (ids, counts, kind) => {
        let hit = null;
        (ids || []).forEach((id, k) => {
            // buttons are drawn with no clicks; one not seen before counts from zero, and
            // a count below the one seen means it was drawn again
            const key = kind + ':' + id.f, n = (counts || [])[k] || 0;
            const was = seen[key] === undefined ? 0 : seen[key];
            if (n < was) { seen[key] = n; return; }
            if (n > was) { seen[key] = n; hit = id.f; }
        });
        return hit;
    };
    const a = scan(askIds, asks, 'ask'), r = scan(resumeIds, resumes, 'resume');
    if (a !== null) { fid = a; ask = true; }
    else if (r !== null) { fid = r; }
    else if (trig.some(p => p.indexOf('lucy-pick') >= 0)) {
        fid = (picks || []).find(v => v !== null && v !== undefined);
        if (fid === undefined) { fid = null; }
    }
    if (ask) { dash_clientside.set_props('lucy-dock-open', {data: true}); }
    // no change if the match is the one drawn, or the one already requested and loading
    const target = document.body.dataset.lucyLoading === '1' ? window.__lucyCtxWant : current;
    if (fid === null || fid === target) { return nu; }
    window.__lucyCtxN = ((window.__lucyCtxN || 0) + 1) % 1000;
    window.__lucyCtxWant = fid;
    // enhancement J: the requested match's name, so a held message can say which match
    // it waits for (the picker's options, else the button that asked for it)
    let label = null;
    (pickOpts || []).forEach(os => (os || []).forEach(o => {
        if (label === null && o && o.value === fid) {
            label = String(o.label).split(' \u00b7 ')[0];
        }
    }));
    if (label === null) {
        const el = document.querySelector('[data-lucy-label][data-lucy-f="' + fid + '"]');
        if (el) { label = el.getAttribute('data-lucy-label'); }
    }
    window.__lucyWantLabel = label;
    if (window.diski9LucyHold) { window.diski9LucyHold.changing(fid, label); }
    document.body.dataset.lucyLoading = '1';
    const seq = Date.now() * 1000 + window.__lucyCtxN;
    window.__lucyCtxSent = seq;  // this tab's newest request (Stage 2: drawn before clearing)
    return {f: fid, seq: seq};
}"""

SEND_JS = (
    """function(clicks, submits, chips, values, ids, chipIds, transcripts, cur) {
    const t = dash_clientside.callback_context.triggered_id;
    const nu = dash_clientside.no_update;
    const n = (ids || []).length;
    const none = [nu, (ids || []).map(() => nu), (transcripts || []).map(() => nu),
                  (ids || []).map(() => nu)];
    if (!t || typeof t !== 'object') { return none; }
    // a match is loading: nothing is sent against an ambiguous match (the text stays).
    // Enhancement J: a Send or Enter with text says so in the composer; nothing is sent
    // later by itself - the owner presses Send again once the match is ready.
    if (document.body.dataset.lucyLoading === '1') {
        if (t.type !== 'lucy-chip' && window.diski9LucyHold) {
            const k = (ids || []).findIndex(i => i.w === t.w);
            const fired = k >= 0 && (t.type === 'lucy-send' ? clicks[k] : submits[k]);
            if (fired && String(values[k] || '').trim()) { window.diski9LucyHold.hold(t.w); }
        }
        return none;
    }
    // CP9.7 Stage 4C (R-4C-6): one request at a time. While Lucy's Thinking indicator is
    // in a transcript a turn is in flight: Send, Enter and the chips do nothing (any newly
    // typed text stays in the box). The reply, a failure or a cancellation redraws the
    // transcript from the saved history, which removes the indicator.
    const busy = (transcripts || []).some(x => (Array.isArray(x) ? x : (x ? [x] : []))
        .some(c => c && c.props && c.props.className === 'lucy-msg lucy typing'));
    if (busy) { return none; }
    let text = '';
    if (t.type === 'lucy-chip') {
        const k = (chipIds || []).findIndex(c => c.w === t.w && c.i === t.i);
        if (k < 0 || !(chips || [])[k]) { return none; }
        text = t.i === DISCUSS_I ? DISCUSS_T : CHIPS[t.i];
    } else {
        const k = ids.findIndex(i => i.w === t.w);
        if (k < 0) { return none; }
        const fired = (t.type === 'lucy-send' ? clicks[k] : submits[k]);
        if (!fired) { return none; }
        text = String(values[k] || '').trim();
    }
    if (!text) { return none; }
    const bubble = {type: 'Div', namespace: 'dash_html_components',
        props: {className: 'lucy-msg owner pending',
                children: {type: 'Div', namespace: 'dash_html_components',
                           props: {className: 'lucy-text', children: text}}}};
    const typing = {type: 'Div', namespace: 'dash_html_components',
        props: {className: 'lucy-msg lucy typing', children: [
            {type: 'Span', namespace: 'dash_html_components', props: {className: 'lucy-avatar'}},
            {type: 'Div', namespace: 'dash_html_components', props: {className: 'lucy-body',
             children: {type: 'Div', namespace: 'dash_html_components',
                        props: {className: 'lucy-dots',
                                children: 'Thinking\u2026'}}}}]}};
    if (t.type !== 'lucy-chip' && window.diski9LucyHold) { window.diski9LucyHold.sent(t.w); }
    const keep = (x) => (Array.isArray(x) ? x : (x ? [x] : []))
        .filter(c => !(c && c.props && c.props.className === 'lucy-chips'));
    return [{text: text, w: t.w, at: Date.now(), ctx: cur || null},
            ids.map(i => i.w === t.w ? '' : nu),
            (transcripts || []).map(x => keep(x).concat([bubble, typing])),
            ids.map(() => true)];
}""".replace("CHIPS", json.dumps(list(CHIPS)))
    .replace("DISCUSS_I", "99")
    .replace("DISCUSS_T", json.dumps("Let's discuss your research findings."))
)


def _all(svc, fn, ids) -> list:
    return [fn(svc, i["w"]) for i in ids]


def _orb_cls(w: str, state: str) -> str:
    size = {WORKSPACE: "lg", "talk": "xl"}.get(w, "sm")
    return f"lucy-orb {size} {state}"


def register(app) -> None:
    app.clientside_callback(
        SEND_JS,
        Output("lucy-outbox", "data"),
        Output({"type": "lucy-input", "w": ALL}, "value"),
        Output({"type": "lucy-transcript", "w": ALL}, "children"),
        Output({"type": "lucy-send", "w": ALL}, "disabled"),
        Input({"type": "lucy-send", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-input", "w": ALL}, "n_submit"),
        Input({"type": "lucy-chip", "w": ALL, "i": ALL}, "n_clicks"),
        State({"type": "lucy-input", "w": ALL}, "value"),
        State({"type": "lucy-input", "w": ALL}, "id"),
        State({"type": "lucy-chip", "w": ALL, "i": ALL}, "id"),
        State({"type": "lucy-transcript", "w": ALL}, "children"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    # CP9.6-F: in live mode load the text client (served only when LiveKit is configured)
    app.clientside_callback(
        """function(cfg) {
        if (!cfg || cfg.transport !== 'livekit' || window.diski9LucyLive) {
            return dash_clientside.no_update;
        }
        const load = (src) => new Promise((ok, bad) => {
            const el = document.createElement('script');
            el.src = src; el.async = false; el.onload = ok; el.onerror = bad;
            document.head.appendChild(el);
        });
        load('/lucy/static/livekit-client.umd.js').then(() => load('/lucy/static/lucy_live.js'))
            .then(() => (cfg.talk ? load('/lucy/static/lucy_talk.js') : null));
        return true;
    }""",
        Output("lucy-live-loaded", "data"),
        Input("lucy-live-cfg", "data"),
    )
    # CP9.6-F: in live mode the message goes to the Lucy worker over LiveKit; the reply
    # (already in the week's history, written by the worker) triggers a re-render
    app.clientside_callback(
        """function(out, cfg) {
        if (!out || !cfg || cfg.transport !== 'livekit') { return dash_clientside.no_update; }
        const live = window.diski9LucyLive;
        // the match the composer was drawn for (never read back from the page later)
        const fid = out.ctx && out.ctx.f !== undefined ? out.ctx.f
                                                         : (live ? live.fixture() : null);
        const done = (m) => dash_clientside.set_props('lucy-live-in',
            {data: Object.assign({at: Date.now(), w: out.w, asked: fid}, m || {})});
        // nothing was sent at these stages: the message goes back into the box
        const unsent = ['session', 'connect', 'join'];
        if (!live) {
            done({status: 'failed', stage: 'connect', unsent: out.text,
                  text: "Lucy is still connecting. Nothing was sent and nothing was " +
                        "charged. Your message is still in the box: try again in a moment."});
        } else {
            // S6-R: a reply that arrives after the page stopped waiting is still shown
            if (live.onLate) { live.onLate((m) => done(Object.assign({late: true}, m))); }
            live.send(out.text, fid).then(done).catch((e) => {
                const stage = (e && e.stage) || 'unknown';
                done({status: 'failed', stage: stage,
                      unsent: unsent.indexOf(stage) >= 0 ? out.text : null,
                      // never a raw parser or network message on screen
                      text: e && e.stage ? e.message
                            : "Something went wrong talking to Lucy. Check the " +
                              "conversation before asking again."});
            });
        }
        return dash_clientside.no_update;
    }""",
        Output("lucy-live-in", "data", allow_duplicate=True),
        Input("lucy-outbox", "data"),
        State("lucy-live-cfg", "data"),
        prevent_initial_call=True,
    )
    # the orb thinks while a turn is in flight
    app.clientside_callback(
        """function(out, ids) {
        const size = (w) => (w === 'lw' ? 'lg' : (w === 'talk' ? 'xl' : 'sm'));
        return (ids || []).map(i => 'lucy-orb ' + size(i.w) + ' thinking');
    }""",
        Output({"type": "lucy-orb", "w": ALL}, "className"),
        Input("lucy-outbox", "data"),
        State({"type": "lucy-orb", "w": ALL}, "id"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-send", "w": ALL}, "disabled", allow_duplicate=True),
        Output({"type": "lucy-input", "w": ALL}, "disabled"),
        Output({"type": "lucy-status", "w": ALL}, "children"),
        Output({"type": "lucy-orb", "w": ALL}, "className", allow_duplicate=True),
        Output({"type": "lucy-usage", "w": ALL}, "children"),
        Output({"type": "lucy-input", "w": ALL}, "value", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Input("lucy-outbox", "data"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-send", "w": ALL}, "id"),
        State({"type": "lucy-input", "w": ALL}, "id"),
        State({"type": "lucy-status", "w": ALL}, "id"),
        State({"type": "lucy-orb", "w": ALL}, "id"),
        State({"type": "lucy-usage", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_turn(outbox, t_ids, s_ids, i_ids, st_ids, o_ids, u_ids, ref_ids):
        svc = service()
        if not outbox or svc is None or live_mode() == "livekit":
            raise PreventUpdate  # live mode: the worker answers (see lucy_live_reply)
        bound = outbox.get("ctx") if "ctx" in outbox else None
        try:
            _, res = svc.send(None, outbox.get("text", ""), bound=bound or {})
        except LucyRefused:
            raise PreventUpdate from None
        except Exception:  # noqa: BLE001 - the owner sees a plain message, never a crash
            log.exception("lucy: a local turn failed")
            res = None
        out = _after_turn(svc, t_ids, s_ids, i_ids, st_ids, o_ids, u_ids)
        back = [no_update] * len(i_ids)
        if res is None or res.reason == "context_changed":
            from diski9.lucy.engine import owner_message

            text = (owner_message("context_changed") if res is not None else
                    "Something went wrong and Lucy didn't answer. Your message is back in "
                    "the box.")  # fmt: skip
            note = html.P(text, className="lucy-r-msg", role="status")
            out = ([list(t) + [note] for t in out[0]], *out[1:])
            back = [outbox.get("text", "") if i["w"] == outbox.get("w") else no_update
                    for i in i_ids]  # fmt: skip
        return (*out, back, _scenario_ref(res is not None and res.scenario, ref_ids))

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-send", "w": ALL}, "disabled", allow_duplicate=True),
        Output({"type": "lucy-input", "w": ALL}, "disabled", allow_duplicate=True),
        Output({"type": "lucy-status", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-orb", "w": ALL}, "className", allow_duplicate=True),
        Output({"type": "lucy-usage", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-input", "w": ALL}, "value", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Input("lucy-live-in", "data"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-send", "w": ALL}, "id"),
        State({"type": "lucy-input", "w": ALL}, "id"),
        State({"type": "lucy-status", "w": ALL}, "id"),
        State({"type": "lucy-orb", "w": ALL}, "id"),
        State({"type": "lucy-usage", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_live_reply(reply, t_ids, s_ids, i_ids, st_ids, o_ids, u_ids, ref_ids):
        """Lucy's reply arrived from the worker: show the week's history (the worker has
        persisted both turns), or say plainly that the live connection failed."""
        svc = service()
        if not reply or svc is None:
            raise PreventUpdate
        if reply.get("reason") == "duplicate":
            # Stage 4C (R-4C-6): the worker did not run a repeat of the message it is
            # still answering; the original's message and Thinking stay as they are
            raise PreventUpdate
        try:
            s = svc.open()
        except LucyRefused:
            raise PreventUpdate from None
        # S6-R: a charged exchange the worker could not save is saved here (once, with no
        # provider call) or held in memory and shown with a notice; never silently lost
        recovery = None
        if reply.get("saved") is False:
            recovery = svc.recover_unsaved(reply["unsaved"]) if reply.get("unsaved") \
                else "refused"  # fmt: skip
        svc.sessions.reload(s)
        fid = reply.get("fixture_id")
        here = svc.binding(s) if fid is not None and fid == s.active else None
        if reply.get("scenario") and here is not None:  # R4: recomputed here, never trusted
            svc.keep_scenario(reply["scenario"], fid, generation=here["g"])
        if reply.get("your_view") and here is not None:  # Stage 2c: built here, not trusted
            try:
                seq = svc.sessions.history.bind(s.user_id, svc.assistant.key) \
                    .latest_reply_seq(fid)  # fmt: skip
                if seq:
                    svc.propose_your_view(reply["your_view"], fid, reply_seq=seq)
            except Exception:  # noqa: BLE001 - no card; the reply stands
                log.warning("lucy: Your View proposal not prepared", exc_info=True)
        if reply.get("card"):  # R5: the reassessment the owner asked for (signed by the
            # worker, verified here) starts now; another screen means it does not start
            svc.accept_card(reply["card"], fid, bound=here)
        out = _after_turn(svc, t_ids, s_ids, i_ids, st_ids, o_ids, u_ids)
        notes = []
        if reply.get("status") == "failed" and not reply.get("reason"):
            notes.append(reply.get("text") or "Lucy is unavailable.")
        if recovery == "saved":
            from diski9.lucy.unsaved import RECOVERED_NOTE

            notes.append(RECOVERED_NOTE)
        lost = []
        if recovery == "refused":  # unverifiable: shown once, on this page only
            from datetime import UTC, datetime

            from diski9.lucy.sessions import Turn
            from diski9.lucy.unsaved import UNVERIFIED_NOTICE

            now = datetime.now(UTC)
            if reply.get("status") == "completed" and reply.get("text"):
                lost.append(Turn("lucy", str(reply["text"]), now))
            lost.append(Turn("notice", UNVERIFIED_NOTICE, now, status="failed"))
        asked = reply.get("fixture_id", reply.get("asked"))
        if (reply.get("status") == "completed" and isinstance(asked, int)
                and asked != s.active):  # fmt: skip
            # the owner switched match while Lucy was answering: the reply is in that
            # match's conversation, never shown as an answer about this one
            notes.append(f"Lucy answered your question about {_label(svc, asked)}. Choose "
                         "it under Talking About to read her reply.")  # fmt: skip
        if notes or lost:
            extra = [html.P(n, className="lucy-r-msg", role="status") for n in notes]
            out = ([list(t) + [_bubble(x, i["w"]) for x in lost] + extra
                    for t, i in zip(out[0], t_ids, strict=True)], *out[1:])  # fmt: skip
        unsent = reply.get("unsent")
        back = [unsent if unsent and i["w"] == reply.get("w") else no_update for i in i_ids]
        return (*out, back, _scenario_ref(bool(reply.get("scenario")) and here is not None,
                                          ref_ids))  # fmt: skip

    @app.callback(
        Output("lucy-verbal-out", "data"),
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Input("lucy-verbal-in", "data"),
        State("lucy-ctx-cur", "data"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_verbal(relay, bound, t_ids):
        """CP9.8 Stage D: a spoken confirmation relayed by Talk. The service checks the
        signed grant, the owner's current Talk room and the offer, then runs exactly the
        click's confirmation path for the screen this page shows; the outcome goes back to
        Talk to be said, and the conversation is redrawn from the authoritative state."""
        svc = service()
        if svc is None or not isinstance(relay, dict):
            raise PreventUpdate
        n, g = relay.get("n"), relay.get("g")
        if not isinstance(n, str) or not isinstance(g, str):
            raise PreventUpdate
        try:
            res = svc.confirm_verbal(n, g, bound=bound)
        except LucyRefused:
            res = {"outcome": "relay_refused"}
        except Exception:  # noqa: BLE001 - Talk is told nothing was confirmed from here
            log.exception("lucy: a spoken confirmation could not be processed")
            res = {"outcome": "unavailable"}
        try:
            a = allowance(svc)
            blocked = a.get("state", "ok") != "ok"
            drawn = [transcript(svc, i["w"], blocked) for i in t_ids]
        except Exception:  # noqa: BLE001 - the outcome still goes back to Talk
            drawn = [no_update] * len(t_ids)
        return {"n": n, "outcome": str(res.get("outcome") or "invalid")}, drawn

    app.clientside_callback(
        """function (res) {
            if (res && window.diski9LucyTalk) { window.diski9LucyTalk.verbalResult(res); }
            return window.dash_clientside.no_update;
        }""",
        Output("lucy-verbal-out", "data", allow_duplicate=True),
        Input("lucy-verbal-out", "data"),
        prevent_initial_call=True,
    )

    app.clientside_callback(
        """function (mode) { return mode !== "talk"; }""",
        Output("lucy-action-poll", "disabled"),
        Input("lucy-mode-store", "data"),
    )

    @app.callback(
        Output("lucy-action-cursor", "data"),
        Output("lucy-action-out", "data"),
        Input("lucy-action-poll", "n_intervals"),
        State("lucy-action-cursor", "data"),
        State("lucy-mode-store", "data"),
        prevent_initial_call=True,
    )
    def lucy_action_events(_n, cursor, mode):
        """CP9.8 Stage D: completion outcomes of paid actions, forwarded to Talk for a
        spoken announcement (the screen shows each outcome through its own redraws). The
        first poll only takes the current position: earlier outcomes are not announced."""
        svc = service()
        if svc is None:
            raise PreventUpdate
        try:
            events, cur = svc.action_events_since(cursor)
        except Exception:  # noqa: BLE001 - announcements only
            raise PreventUpdate from None
        if cursor is None or mode != "talk" or not events:
            if cursor == cur:
                raise PreventUpdate
            return cur, no_update
        return cur, {"events": [{k: e[k] for k in ("id", "kind", "outcome", "label")}
                                for e in events]}  # fmt: skip

    app.clientside_callback(
        """function (out) {
            if (out && out.events && window.diski9LucyTalk &&
                window.diski9LucyTalk.active()) {
                window.diski9LucyTalk.announce(out.events);
            }
            return window.dash_clientside.no_update;
        }""",
        Output("lucy-action-out", "data", allow_duplicate=True),
        Input("lucy-action-out", "data"),
        prevent_initial_call=True,
    )

    def _scenario_ref(changed, ref_ids):
        """R4: a turn that explored the owner's scenario redraws the Match Reference so
        "Your scenario" can be chosen there (never selected for them); otherwise nothing
        in the reference changes."""
        if not changed:
            return [no_update] * len(ref_ids)
        try:
            c = _current()
        except LucyRefused:
            return [no_update] * len(ref_ids)
        return [reference_view(c) for _ in ref_ids]

    def _label(svc, fixture_id) -> str:
        try:
            return resolve_context(svc.store, fixture_id).label
        except ContextError:
            return "another match"

    def _after_turn(svc, t_ids, s_ids, i_ids, st_ids, o_ids, u_ids):
        a = allowance(svc)
        blocked = a.get("state", "ok") != "ok"
        orb_cls = [_orb_cls(i["w"], "idle") for i in o_ids]
        return (
            [transcript(svc, i["w"], blocked) for i in t_ids],
            [blocked] * len(s_ids),
            [blocked] * len(i_ids),
            [status_bar(a) for _ in st_ids],
            orb_cls,
            [usage_card(svc) for _ in u_ids],
        )

    @app.callback(
        Output({"type": "lucy-recent", "w": ALL}, "children", allow_duplicate=True),
        Input({"type": "lucy-usage", "w": ALL}, "children"),
        State({"type": "lucy-recent", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_week_after_turn(_usage, r_ids):
        """This Week's Matches after every reply (both the local and the live path redraw
        the usage card when a turn ends), so a new conversation appears at once."""
        svc = service()
        if svc is None or not r_ids:
            raise PreventUpdate
        return [recent_card(svc) for _ in r_ids]

    # CP9.6 Stage 1: a change of match (the picker, Ask Lucy in Match Lab, or an earlier
    # match) becomes one ordered request (clicks are counted, not read from Dash's trigger
    # list). Every request is sent at once; the server applies them in the order they were
    # made and draws only the newest, so A -> B -> A ends on A.
    app.clientside_callback(
        CTX_CAPTURE_JS,
        Output("lucy-ctx-req", "data"),
        Input({"type": "lucy-pick", "w": ALL}, "value"),
        Input({"type": "lucy-ask", "f": ALL}, "n_clicks"),
        Input({"type": "lucy-resume", "f": ALL}, "n_clicks"),
        Input("lucy-ctx-redraw", "n_clicks"),
        State("lucy-ctx-cur", "data"),
        State({"type": "lucy-ask", "f": ALL}, "id"),
        State({"type": "lucy-resume", "f": ALL}, "id"),
        State({"type": "lucy-pick", "w": ALL}, "options"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-ctx", "w": ALL}, "children"),
        Output({"type": "lucy-match", "w": ALL}, "children"),
        Output({"type": "lucy-recent", "w": ALL}, "children"),
        Output({"type": "lucy-research", "w": ALL}, "children"),
        Output({"type": "lucy-ref", "w": ALL}, "children"),
        Output({"type": "lucy-findings", "w": ALL}, "children"),
        Output({"type": "lucy-r-poll", "w": ALL}, "disabled", allow_duplicate=True),
        Output("lucy-ctx-cur", "data"),
        Input("lucy-ctx-req", "data"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-ctx", "w": ALL}, "id"),
        State({"type": "lucy-match", "w": ALL}, "id"),
        State({"type": "lucy-recent", "w": ALL}, "id"),
        State({"type": "lucy-research", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-r-poll", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_context(req, t_ids, c_ids, m_ids, r_ids, rs_ids, ref_ids, f_ids, p_ids):
        """Set the match in context (picker, Ask Lucy, or an earlier match). Each match
        has its own thread: nothing of one match's conversation reaches another. Every
        accepted change starts a new context generation; a late, older request changes
        nothing (the screen keeps the newer match)."""
        svc = service()
        if not isinstance(req, dict) or svc is None:
            raise PreventUpdate
        redraw = bool(req.get("r"))  # Stage 2: redraw what is current, change nothing
        if not redraw and req.get("f") is None:
            raise PreventUpdate
        answered = req.get("want") if redraw else req.get("seq")
        try:
            if redraw:
                raise StaleContext(None)
            s, c = svc.set_context(None, req["f"], seq=req.get("seq"))
        except (StaleContext, ContextError):
            # an older request than one already applied (or an unknown match): nothing
            # changes, and the screen is drawn for the match that is current
            try:
                s = svc.open()
            except LucyRefused:
                raise PreventUpdate from None
            if redraw and not (isinstance(answered, int) and s.ctx_seq >= answered):
                # the newest change is still on its way: it draws itself
                raise PreventUpdate from None
            c = svc.context(s)
        except LucyRefused:
            raise PreventUpdate from None
        for _ in range(3):
            # draw exactly the (match, generation) that is current; if a newer change (this
            # tab or another) lands while drawing, draw again for it, so the screen and the
            # binding the actions carry always describe the same match
            bound = svc.binding(s)
            c = c if c is not None and c.fixture_id == bound["f"] else svc.context(s)
            blocked = allowance(svc).get("state", "ok") != "ok"
            out = (
                [transcript(svc, i["w"], blocked) for i in t_ids],
                [context_chip(c) for _ in c_ids],
                [match_card(svc, c) for _ in m_ids],
                [recent_card(svc) for _ in r_ids],
                [research_card(c) for _ in rs_ids],
                [reference_view(c) for _ in ref_ids],
                [findings_view(c) for _ in f_ids],
                [not _running(svc, c) for _ in p_ids],
                # ``q``: the request this draw answers (the browser clears its loading
                # state only once its newest request is drawn)
                {**bound, "q": answered},
            )
            if svc.binding(s) == bound:
                return out
        raise PreventUpdate

    # the binding's arrival means the new match is drawn: actions may proceed again (a
    # separate callback, because Dash does not re-run the capture from its own chain)
    app.clientside_callback(
        """function(cur) {
        const nu = dash_clientside.no_update;
        if (!cur) { return nu; }
        window.__lucyCtxShown = cur;
        if (typeof cur.q === 'number' && cur.q < (window.__lucyCtxSent || 0)) {
            // Stage 2 (D): this draw answers an older request than this tab's newest
            // change. Actions stay blocked; if no newer draw replaces it shortly (an older
            // response delivered late), ask for a redraw of what is current.
            document.body.dataset.lucyLoading = '1';
            const tries = window.__lucyCtxTries = (window.__lucyCtxTries || 0) + 1;
            if (tries <= 6) {
                setTimeout(() => {
                    const now = window.__lucyCtxShown;
                    const btn = document.getElementById('lucy-ctx-redraw');
                    if (btn && now === cur) { btn.click(); }
                }, 700);
            }
            return nu;
        }
        window.__lucyCtxTries = 0;
        document.body.dataset.lucyLoading = '0';
        // enhancement J: a held message is not sent; the notice says the match is ready
        if (window.diski9LucyHold) {
            setTimeout(() => window.diski9LucyHold.ready(cur.f), 0);
        }
        return Date.now();
    }""",
        Output("lucy-ctx-drawn", "data"),
        Input("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )

    from . import lucy_research_ui

    def _current():
        svc = service()
        return svc.context(svc.open()) if svc is not None else None

    lucy_research_ui.register(app, service, _current, reference_view)

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-findings", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-usage", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-status", "w": ALL}, "children", allow_duplicate=True),
        Output("lucy-card-poll", "disabled", allow_duplicate=True),
        Input({"type": "lucy-card-go", "w": ALL, "t": ALL}, "n_clicks"),
        Input({"type": "lucy-card-no", "w": ALL, "t": ALL}, "n_clicks"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-usage", "w": ALL}, "id"),
        State({"type": "lucy-status", "w": ALL}, "id"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    def lucy_card(go, no, t_ids, f_ids, r_ids, u_ids, st_ids, bound):
        """A confirmation card (or a findings action) was used: the service runs it in the
        agreed order; the screen is redrawn from the authoritative state."""
        svc = service()
        from dash import ctx as dash_ctx

        trig = dash_ctx.triggered_id
        if svc is None or not isinstance(trig, dict):
            raise PreventUpdate
        clicks = go if trig["type"] == "lucy-card-go" else no
        if not any(clicks):
            raise PreventUpdate  # rendered, not clicked
        try:
            if trig["type"] == "lucy-card-no":
                svc.dismiss_card(trig["t"])
                res = None
            else:
                res = svc.confirm_card(trig["t"], bound=bound)
            c = _current()
        except LucyRefused:
            raise PreventUpdate from None
        msg = html.P(res["message"], className="lucy-r-msg", role="status") if res else None
        running = c is not None and svc.assessing(c.fixture_id)
        a = allowance(svc)
        return (
            [transcript(svc, i["w"], a.get("state", "ok") != "ok") + ([msg] if msg else [])
             for i in t_ids],
            [lucy_research_ui.findings(svc, c) for _ in f_ids],
            [reference_view(c) for _ in r_ids],
            [usage_card(svc) for _ in u_ids],
            [status_bar(a) for _ in st_ids],
            not running,
        )  # fmt: skip

    # ---------------------------------------------- CP9.7 Stage 2c Your View card
    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Input({"type": "lucy-yv-rows", "w": ALL, "f": ALL, "s": ALL}, "value"),
        Input({"type": "lucy-yv-acks", "w": ALL, "f": ALL, "s": ALL}, "value"),
        State({"type": "lucy-yv-rows", "w": ALL, "f": ALL, "s": ALL}, "id"),
        State({"type": "lucy-yv-acks", "w": ALL, "f": ALL, "s": ALL}, "id"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_yv_select(rows, acks, row_ids, ack_ids, t_ids):
        """A row or an acknowledgement was ticked: the preview and its confirmation are
        rebuilt on the server (selecting is never approval)."""
        svc = service()
        from dash import ctx as dash_ctx

        trig = dash_ctx.triggered_id
        if svc is None or not isinstance(trig, dict):
            raise PreventUpdate
        f, seq, w = trig["f"], trig["s"], trig["w"]
        sel = next((v for v, i in zip(rows, row_ids, strict=False)
                    if (i["f"], i["s"], i["w"]) == (f, seq, w)), None)  # fmt: skip
        ack = next((v for v, i in zip(acks, ack_ids, strict=False)
                    if (i["f"], i["s"], i["w"]) == (f, seq, w)), None) or []  # fmt: skip
        if sel is None:
            raise PreventUpdate
        # CP9.7 Stage 4C (R-4C-6): a redraw re-mounts the card and Dash fires this again
        # with the same values. Only a real change is acted on; otherwise the transcript
        # (with the owner's pending message and Thinking) is left exactly as it is.
        try:
            now = svc.your_view_selection(f, seq)
        except LucyRefused:
            raise PreventUpdate from None
        if now is None or (set(sel), set(ack)) == now:
            raise PreventUpdate
        try:
            svc.reselect_your_view(f, seq, [tuple(x.split("|")) for x in sel],
                                   {k: True for k in ack})  # fmt: skip
        except LucyRefused:
            raise PreventUpdate from None
        a = allowance(svc)
        return [transcript(svc, i["w"], a.get("state", "ok") != "ok") for i in t_ids]

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Input({"type": "lucy-yv-apply", "w": ALL, "f": ALL, "s": ALL}, "n_clicks"),
        Input({"type": "lucy-yv-no", "w": ALL, "f": ALL, "s": ALL}, "n_clicks"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    def lucy_yv_decide(go, no, t_ids, r_ids, bound):
        """Apply (the owner's explicit approval, through the server's application path) or
        Not now. The card then shows what happened, from the authoritative state."""
        svc = service()
        from dash import ctx as dash_ctx

        trig = dash_ctx.triggered_id
        if svc is None or not isinstance(trig, dict):
            raise PreventUpdate
        if not any((go or []) + (no or [])):
            raise PreventUpdate  # rendered, not clicked
        try:
            if trig["type"] == "lucy-yv-no":
                svc.dismiss_your_view(trig["f"], trig["s"])
                res = None
            else:
                res = svc.apply_your_view(trig["f"], trig["s"], bound=bound)
        except LucyRefused:
            raise PreventUpdate from None
        msg = None
        if res and res.get("outcome") in ("acknowledge", "context_changed", "invalid"):
            msg = html.P(res["message"], className="lucy-r-msg", role="status")
        a = allowance(svc)
        ref = no_update
        if res and res.get("outcome") == "applied":  # the Your View column, refreshed
            c = _current()
            ref = [reference_view(c) for _ in r_ids]
        return ([transcript(svc, i["w"], a.get("state", "ok") != "ok") + ([msg] if msg else [])
                 for i in t_ids], ref)  # fmt: skip

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-findings", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-usage", "w": ALL}, "children", allow_duplicate=True),
        Output("lucy-card-poll", "disabled", allow_duplicate=True),
        Input("lucy-card-poll", "n_intervals"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-usage", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_card_poll(_n, t_ids, f_ids, r_ids, u_ids):
        """While Lucy reassesses: nothing changes on screen; when she has finished, her
        reply, any new cards, the selected view and the numbers are redrawn once."""
        svc = service()
        if svc is None:
            raise PreventUpdate
        try:
            c = _current()
            if c is not None and svc.assessing(c.fixture_id):
                raise PreventUpdate
        except LucyRefused:
            raise PreventUpdate from None
        a = allowance(svc)
        return (
            [transcript(svc, i["w"], a.get("state", "ok") != "ok") for i in t_ids],
            [lucy_research_ui.findings(svc, c) for _ in f_ids],
            [reference_view(c) for _ in r_ids],
            [usage_card(svc) for _ in u_ids],
            True,
        )

    @app.callback(
        Output({"type": "lucy-transcript", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-findings", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-usage", "w": ALL}, "children", allow_duplicate=True),
        Input({"type": "lucy-assess-poll", "w": ALL}, "n_intervals"),
        State({"type": "lucy-transcript", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-usage", "w": ALL}, "id"),
        prevent_initial_call=True,
    )
    def lucy_assess_poll(_n, t_ids, f_ids, r_ids, u_ids):
        """R5: while Lucy reassesses nothing changes; when she has finished, her reply,
        any follow-up cards, the selected view and the numbers are redrawn once."""
        svc = service()
        if svc is None or not any(_n or ()):
            raise PreventUpdate
        try:
            c = _current()
            if c is not None and svc.assessing(c.fixture_id):
                raise PreventUpdate
        except LucyRefused:
            raise PreventUpdate from None
        a = allowance(svc)
        return (
            [transcript(svc, i["w"], a.get("state", "ok") != "ok") for i in t_ids],
            [lucy_research_ui.findings(svc, c) for _ in f_ids],
            [reference_view(c) for _ in r_ids],
            [usage_card(svc) for _ in u_ids],
        )

    @app.callback(
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-findings", "w": ALL}, "children", allow_duplicate=True),
        Input({"type": "lucy-ref-view", "w": ALL}, "value"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    def lucy_ref_view(values, r_ids, f_ids, bound):
        """Research | Discussed view | If ...: stored views only, recalculated locally and
        free; selecting one approves nothing and applies nothing (plan §4A B)."""
        svc = service()
        if svc is None or not values or not values[0]:
            raise PreventUpdate
        try:
            c = _current()
            if c is None or not svc.is_current(bound) or values[0] == svc.view_choice(
                    c.fixture_id):  # fmt: skip
                raise PreventUpdate
            svc.choose_view(c.fixture_id, values[0])
        except LucyRefused:
            raise PreventUpdate from None
        return ([reference_view(c) for _ in r_ids],
                [lucy_research_ui.findings(svc, c) for _ in f_ids])  # fmt: skip

    @app.callback(
        Output({"type": "lucy-ref-probs", "w": ALL}, "children"),
        Input({"type": "lucy-ref-market", "w": ALL}, "value"),
        prevent_initial_call=True,
    )
    def lucy_ref_market(values):
        """The reference's market selector: the probabilities card of the match in
        context only (stored data; no provider call)."""
        svc = service()
        if svc is None or not values:
            raise PreventUpdate
        try:
            c = svc.context(svc.open())
        except LucyRefused:
            raise PreventUpdate from None
        data = _data()
        market = values[0] if values[0] in ("1X2", "BTTS", "OU25") else "1X2"
        if c is None or data is None:
            raise PreventUpdate
        from .lucy_reference import _context, probabilities_block

        r, ov, _ = _context(data, c.fixture_id)
        if r is None:
            raise PreventUpdate
        from .lucy_views import select

        research = select(svc.research_view(c.fixture_id), svc.view_choice(c.fixture_id))
        from .lucy_reference import column_for

        yv = column_for(r, research, saved_view(svc, c.fixture_id))
        return [probabilities_block(data, r, ov, market, research=research, your_view=yv)]

    # Chat | Talk: the choice persists for the browser session; both modes show the same
    # conversation (live Talk adds its compact controls; the placeholder replaces the composer)
    app.clientside_callback(
        """function(clicks, ids, mode, convos) {
        const t = dash_clientside.callback_context.triggered_id;
        let m = mode === 'talk' ? 'talk' : 'chat';
        if (t && typeof t === 'object') {
            const k = (ids || []).findIndex(i => i.m === t.m);
            if (k >= 0 && (clicks || [])[k]) { m = t.m === 'talk' ? 'talk' : 'chat'; }
        }
        const cls = 'lucy-convo ml-card' + (m === 'talk' ? ' mode-talk' : '');
        // CP9.8: a connected Talk room stops or resumes listening with the switch
        if (window.diski9LucyTalk && window.diski9LucyTalk.active()) {
            window.diski9LucyTalk.setMode(m);
        }
        return [m, (convos || []).map(() => cls),
                (ids || []).map(i => (i.m === 'chat-back' ? null
                                      : String((i.m === 'talk') === (m === 'talk'))))];
    }""",
        Output("lucy-mode-store", "data"),
        Output({"type": "lucy-convo", "w": ALL}, "className"),
        Output({"type": "lucy-mode", "m": ALL}, "aria-pressed"),
        Input({"type": "lucy-mode", "m": ALL}, "n_clicks"),
        State({"type": "lucy-mode", "m": ALL}, "id"),
        State("lucy-mode-store", "data"),
        State({"type": "lucy-convo", "w": ALL}, "id"),
    )
    app.clientside_callback(
        """function(fab, close, open) {
        const t = dash_clientside.callback_context.triggered_id;
        if (!t || typeof t !== 'object') { return dash_clientside.no_update; }
        if (t.type === 'lucy-fab' && (fab || []).some(Boolean)) { return !open; }
        if (t.type === 'lucy-close' && (close || []).some(Boolean)) { return false; }
        return dash_clientside.no_update;
    }""",
        Output("lucy-dock-open", "data"),
        Input({"type": "lucy-fab", "k": ALL}, "n_clicks"),
        Input({"type": "lucy-close", "k": ALL}, "n_clicks"),
        State("lucy-dock-open", "data"),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        """function(open, path, docks, fabs) {
        const onPage = (path || '').replace(/\\/+$/, '') === '/lucy';
        const show = !!open && !onPage;
        setTimeout(function () {
            const box = document.querySelector('.lucy-dock .lucy-transcript');
            if (box) { box.scrollTop = box.scrollHeight; }
        }, 50);
        return [(docks || []).map(() => 'lucy-dock' + (show ? ' open' : '')),
                (fabs || []).map(() => 'lucy-fab' + (onPage ? ' hidden' : '')),
                (fabs || []).map(() => show ? 'true' : 'false')];
    }""",
        Output({"type": "lucy-dockbox", "k": ALL}, "className"),
        Output({"type": "lucy-fab", "k": ALL}, "className"),
        Output({"type": "lucy-fab", "k": ALL}, "aria-expanded"),
        Input("lucy-dock-open", "data"),
        Input("url", "pathname"),
        State({"type": "lucy-dockbox", "k": ALL}, "id"),
        State({"type": "lucy-fab", "k": ALL}, "id"),
    )


__all__ = [
    "DOCK",
    "PATH",
    "WORKSPACE",
    "ask_card",
    "dock",
    "page",
    "register",
    "service",
    "stores",
    "visible",
]
