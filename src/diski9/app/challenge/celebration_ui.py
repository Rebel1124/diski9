"""Achievement celebrations (Phase 8 CP6.2): one consolidated, private card.

Presentation only. Everything shown comes from the accepted CP6.1 service
``diski9.backend.services.celebrations`` (record §15.83, §15.84): what is new, the
authoritative values and the signed presentation token. Nothing here decides what is
new, counts badges, computes points or levels, or records anything; only
``celebrations.acknowledge`` does, through the echoed token, and only when the
participant dismisses the card or follows its link.

Design (owner-approved, P8-CP6-UI): a bold celebratory header (a large gold star and a
large gold "Congratulations!") with compact supporting information; one brief CSS-only
confetti animation (about 30 pieces, about 1.5 s; removed under reduced motion; never
intercepts the pointer). New badge types appear once each as compact coloured chips,
without quantities (Rewards keeps the counts).

Where and when: Home (outside Portfolio Build) is the primary place; My Challenge,
Leaderboard and Training Ground are the fallback. Never on Portfolio Build (Home while a
challenge is open), its review or confirmation, or the Match Lab; the card stays pending
and appears on the next eligible page. The service is read once per page session.
"""

from __future__ import annotations

import logging

from dash import dcc, html

from diski9.backend.services import achievements as ac
from diski9.backend.services import celebrations as ce

from .. import icons
from . import achievements_ui as aui
from . import components as c

_log = logging.getLogger(__name__)

#: the routes that may show the card (Home only outside Portfolio Build, see ``eligible``)
FALLBACK = frozenset({"/challenge/me", "/leaderboards", "/learn"})
HOME = "/"
MY_CHALLENGE = "/challenge/me"

#: about 30 confetti pieces: (left %, delay ms, drift px, rotation deg, colour class)
_COLOURS = ("gold", "teal", "blue", "amber", "green", "white")
CONFETTI = tuple(
    (round(3 + (i * 37) % 94, 1), (i * 53) % 420, ((i * 29) % 81) - 40, (i * 67) % 360,
     _COLOURS[i % len(_COLOURS)])
    for i in range(30)
)  # fmt: skip


def eligible(path: str | None, home_mode: str | None) -> bool:
    """Whether the card may show on this page: Home outside Portfolio Build (the list
    mode ``builder`` is Portfolio Build, including review and confirmation), or a
    fallback page. Never the Match Lab or an unknown page."""
    p = (path or "/").rstrip("/") or "/"
    if p == HOME:
        return home_mode != "builder"
    return p in FALLBACK


def stream_for(show_development: bool) -> str:
    """The participant's current competition stream, as the Current championship card
    chooses it without a current round: development where the server shows development
    rounds, otherwise beta. One stream per card; never mixed."""
    return "development" if show_development else "beta"


# ------------------------------------------------------------------ pieces
def _confetti() -> html.Div:
    return html.Div(
        [html.I(className=f"cel-bit c-{col}",
                style={"left": f"{left}%", "animationDelay": f"{delay}ms",
                       "--drift": f"{drift}px", "--spin": f"{spin}deg"})
         for left, delay, drift, spin, col in CONFETTI],
        className="cel-confetti", **{"aria-hidden": "true"},
    )  # fmt: skip


def rank_text(rank: int, shared: bool) -> str:
    return ("=" if shared else "#") + str(rank)


def _subheading(cel: ce.Celebration) -> str:
    if cel.rounds:
        return "Championship Points Earned"
    if cel.milestones:
        return "Championship Milestone Reached"
    if cel.level is not None:
        return "Level Promotion"
    return "New Badges Earned"


def _caption(cel: ce.Celebration) -> str | None:
    if not cel.rounds:
        return None
    r = cel.rounds[0]
    return f"Round {r.round_code}" + (f" · {r.championship}" if r.championship else "")


def _metric(value: str, label: str) -> html.Div:
    return html.Div([html.Div(value, className="cel-mv"), html.Div(label, className="cel-ml")],
                    className="cel-metric")  # fmt: skip


def _points(cel: ce.Celebration) -> list:
    r = cel.rounds[0]
    metrics = [
        _metric(c.credits(r.gross), "Credits returned"),
        _metric(rank_text(r.rank, r.shared), "Weekly rank"),
        _metric(f"+{r.points}", "Points earned"),
    ]
    out = [html.Div(metrics, className="cel-metrics")]
    earlier = cel.rounds[1:]
    if earlier:
        n, pts = len(earlier), sum(e.points for e in earlier)
        rounds = "round" if n == 1 else "rounds"
        out.append(html.Div(f"Also +{pts} points from {n} earlier {rounds}",
                            className="cel-earlier"))  # fmt: skip
    return out


def _badges(cel: ce.Celebration, *, heading: bool) -> list:
    chips = [html.Span([icons.icon(aui.BADGE_INFO[b][1], "ic-sm"), " " + aui.BADGE_INFO[b][0]],
                       className=f"ach-chip cel-chip b-{aui.BADGE_INFO[b][2]}")
             for b in cel.badge_types]  # fmt: skip
    head = [html.Div("New badges earned", className="cel-sh")] if heading else []
    return [html.Div([*head, html.Div(chips, className="cel-chips")], className="cel-sec")]


def _level(level: ac.Level, *, heading: bool) -> list:
    head = [html.Div("Level promotion", className="cel-sh")] if heading else []
    return [html.Div([*head, html.Div([aui.emblem(level, "cel-emb"),
                                       html.Span(["Promoted to ", html.Strong(level.value)])],
                                      className="cel-row")], className="cel-sec")]  # fmt: skip


def shown_milestone(cel: ce.Celebration) -> ce.NewMilestone | None:
    """The one milestone the card displays (owner, CP6.2 refinement): the highest newly
    reached milestone; on equal levels, the most recent championship. ``cel.milestones``
    lists only new milestones, in authoritative championship order (``ordinal``, oldest
    first, from the service), so the last of the highest level is the most recent. A
    presentation choice only: the token still acknowledges every milestone presented."""
    if not cel.milestones:
        return None
    return max(enumerate(cel.milestones), key=lambda im: (im[1].reached, im[0]))[1]


def _milestones(cel: ce.Celebration, *, heading: bool) -> list:
    head = [html.Div("Milestone reached", className="cel-sh")] if heading else []
    m = shown_milestone(cel)
    row = html.Div([icons.icon("award", "cel-ms-ic"),
                    html.Span([html.Strong(m.milestone.name), f" · Milestone {m.milestone.numeral}",
                               html.Span(f"{m.championship} · {m.points} pts",
                                         className="cel-ms-sub")])],
                   className="cel-row cel-ms")  # fmt: skip
    return [html.Div([*head, row], className="cel-sec")]


def announcement(cel: ce.Celebration) -> str:
    """The polite screen-reader announcement (short; the card holds the details)."""
    parts = []
    if cel.rounds:
        parts.append(f"{sum(r.points for r in cel.rounds)} championship points")
    if cel.badge_types:
        n = len(cel.badge_types)
        parts.append(f"{n} new badge{'s' if n > 1 else ''}")
    if cel.level is not None:
        parts.append(f"promotion to {cel.level.value}")
    if cel.milestones:
        parts.append(shown_milestone(cel).milestone.name)
    return "Congratulations! " + "; ".join(parts) + "."


# ------------------------------------------------------------------ the card
def card(cel: ce.Celebration) -> html.Div:
    """The consolidated celebration card. The first applicable type is the subheading;
    the others follow as compact sections in a fixed order (points, badges, level,
    milestones)."""
    first = _subheading(cel)
    body: list = []
    if cel.rounds:
        body += _points(cel)
    if cel.badge_types:
        body += _badges(cel, heading=first != "New Badges Earned")
    if cel.level is not None:
        body += _level(cel.level, heading=first != "Level Promotion")
    if cel.milestones:
        body += _milestones(cel, heading=first != "Championship Milestone Reached")
    caption = _caption(cel)
    return html.Div(
        [
            _confetti(),
            html.Button(
                icons.icon("x"),
                id="cel-close",
                className="cel-x",
                n_clicks=0,
                title="Dismiss",
                **{"aria-label": "Dismiss celebration"},
            ),  # fmt: skip
            html.Div(
                [
                    html.Div(
                        html.Div(className="cel-star"),
                        className="cel-star-wrap",
                        **{"aria-hidden": "true"},
                    ),  # fmt: skip
                    html.H2("Congratulations!", id="cel-title", className="cel-title"),
                    html.Div(first, className="cel-sub"),
                    html.Div(caption, className="cel-cap") if caption else None,
                ],
                className="cel-head",
            ),
            html.Div(body, className="cel-body"),
            html.Div(
                [
                    html.Button(
                        "View in My Challenge",
                        id="cel-view",
                        className="ch-btn primary cel-btn",
                        n_clicks=0,
                    ),  # fmt: skip
                    html.Button(
                        "Dismiss", id="cel-dismiss", className="ch-btn ghost cel-btn", n_clicks=0
                    ),  # fmt: skip
                ],
                className="cel-actions",
            ),
        ],
        className="cel-card",
        role="dialog",
        **{"aria-modal": "false", "aria-labelledby": "cel-title"},
    )


def failure_note() -> html.Div:
    """Shown briefly when an acknowledgement could not be saved: never a false success;
    the celebration will appear again later."""
    return html.Div(
        [icons.icon("info", "ic-sm"),
         " We couldn't save that just now. The celebration will appear again next time."],
        className="cel-note",
    )  # fmt: skip


# ------------------------------------------------------------------ callbacks
def _secret() -> bytes:
    """The application secret, on the server only (``AuthSettings.secret()``); it signs
    and verifies the presentation token and is never sent to the browser."""
    from diski9.backend.auth.web import runtime

    return runtime().settings.secret()


def present(service, path: str | None, home_mode: str | None, state: dict | None):
    """(card, state, announcement) for one page view; ``None`` when nothing changes.

    Read once per page session (the memory store ``cel-state`` is lost on reload,
    sign-out and sign-in, which are full page loads). Nothing is checked on a page that
    may not show the card, so a celebration stays pending for the next eligible page;
    Home is checked only once its list mode is known."""
    from . import persist

    if (state or {}).get("checked"):
        return None
    p_norm = (path or "/").rstrip("/") or "/"
    if not eligible(path, home_mode) or (p_norm == HOME and home_mode is None):
        return None
    done = {"checked": True}
    b, p = persist.backend_of(service), persist.participant(service)
    if b is None or p is None:  # guests, set-up incomplete, accounts not configured
        return None, done, ""
    try:
        cel = ce.pending(b.engine, p, secret=_secret(), stream=stream_for(b.show_development),
                         include_development=b.show_development)  # fmt: skip
    except Exception:  # noqa: BLE001 - a celebration never breaks the page
        _log.warning("celebration check failed", exc_info=True)
        return None, done, ""
    if cel is None:
        return None, done, ""
    return card(cel), {**done, "token": cel.token, "stream": cel.stream}, announcement(cel)


def acknowledge(service, state: dict | None):
    """(content, state, announcement) after Dismiss or View in My Challenge: the echoed
    signed token is acknowledged by the service (it records only what was presented and
    is still valid). A failure is reported honestly; the celebration returns later."""
    from . import persist

    done = {"checked": True}
    token, stream = (state or {}).get("token"), (state or {}).get("stream")
    b, p = persist.backend_of(service), persist.participant(service)
    if not token or b is None or p is None:
        return None, done, ""
    try:
        ce.acknowledge(b.engine, p, token, secret=_secret(), stream=stream,
                       include_development=b.show_development)  # fmt: skip
    except Exception:  # noqa: BLE001 - never claim success; never break the page
        _log.warning("celebration acknowledgement failed", exc_info=True)
        return failure_note(), done, "The celebration could not be saved and will appear again."
    return None, done, ""


def register(app, service) -> None:
    from dash import Input, Output, State, ctx, no_update
    from dash.exceptions import PreventUpdate

    @app.callback(
        Output("cel-root", "children"),
        Output("cel-state", "data"),
        Output("cel-live", "children"),
        Input("url", "pathname"),
        Input("pb-mode", "data"),
        State("cel-state", "data"),
    )
    def show_celebration(path, mode, state):
        out = present(service, path, mode, state)
        if out is None:
            raise PreventUpdate
        return out

    @app.callback(
        Output("cel-root", "style"),
        Input("url", "pathname"),
        Input("pb-mode", "data"),
    )
    def place_celebration(path, mode):
        """Hidden (never removed, never acknowledged) on Portfolio Build, its review and
        confirmation, the Match Lab and other pages; shown again on an eligible page."""
        return None if eligible(path, mode) else {"display": "none"}

    @app.callback(
        Output("cel-root", "children", allow_duplicate=True),
        Output("cel-state", "data", allow_duplicate=True),
        Output("cel-live", "children", allow_duplicate=True),
        Output("url", "pathname", allow_duplicate=True),
        Input("cel-dismiss", "n_clicks"),
        Input("cel-view", "n_clicks"),
        Input("cel-close", "n_clicks"),
        State("cel-state", "data"),
        prevent_initial_call=True,
    )
    def acknowledge_celebration(_dismiss, _view, _close, state):
        if not (ctx.triggered and ctx.triggered[0].get("value")):
            raise PreventUpdate  # the buttons appearing is not a click
        go = MY_CHALLENGE if ctx.triggered_id == "cel-view" else no_update
        return (*acknowledge(service, state), go)  # navigation follows the acknowledgement


def layout() -> list:
    """The shell elements: the card container, its page-session state (memory only:
    nothing participant-specific survives a reload, sign-out or account change) and a
    polite live region for the announcement."""
    return [
        html.Div(id="cel-root", className="cel-root"),
        dcc.Store(id="cel-state", storage_type="memory"),
        html.Div(
            id="cel-live",
            className="sr-only",
            role="status",
            **{"aria-live": "polite", "aria-atomic": "true"},
        ),  # fmt: skip
    ]
