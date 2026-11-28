"""Home (Phase 8 R4-A / R4-B): two cards, Learn & Research and Apply & Compete, the
participation state, the countdown, and the fixed Monday–Sunday research week.

* **One state resolver** (:func:`challenge_status`) for every round. It respects
  each round's own rules: a historical (``settle/v1``) round keeps its common
  deadline and frozen snapshot; a rolling-entry (``rolling/v1``) round uses its
  latest edition's competitive availability (pause reasons) and fixed close. The
  backend enforces every deadline; the state here is display only.
* **The research week** (:func:`research_week`) is a fixed calendar week, Monday
  00:00 SAST to the following Monday 00:00 SAST (exclusive). It is separate from the
  round lifecycle: a round whose fixture window ended before this week began is a
  previous round (its settlement shows in My Challenge) and never sets this week's
  state.
* **No toggle**: Home never chooses a list. The list beneath follows the state
  (:func:`builder_list_shown`): the challenge list with research-only matches while a
  challenge accepts entries, otherwise the research list.
* **Countdown**: the server supplies the target time once; the browser updates the
  text each minute without server or provider requests and, when the target passes,
  asks for **one** refresh, so the actual round state replaces it (a scheduled
  opening never implies publication).

Nothing is hard-coded and no provider is called."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from dash import dcc, html

from diski9.challenge.roundsheet import RoundStatus

from ..icons import icon

SAST = ZoneInfo("Africa/Johannesburg")

# participation states (refinement §8, P8-WEEK; record §15.29)
PREPARATION = "preparation"  # before the publication day: research and preparation
SCHEDULED = "scheduled"  # the publication day, before (or awaiting) publication
OPEN = "open"
SUBMITTED = "submitted"
STALE = "stale"  # temporarily unavailable: prices are being updated (rolling rounds)
INSUFFICIENT = "insufficient"  # too few eligible selections remain (rolling rounds)
CLOSED = "closed"  # entries closed (deadline passed, locked or settling)
NONE = "none"  # no challenge this weekend
UNAVAILABLE = "unavailable"  # the competition data cannot be read (technical)

STATE_LABEL = {PREPARATION: "Upcoming", SCHEDULED: "Upcoming", OPEN: "Open",
               SUBMITTED: "Submitted", STALE: "Paused", INSUFFICIENT: "Unavailable",
               CLOSED: "Entries closed", NONE: "No challenge",
               UNAVAILABLE: "Not available"}  # fmt: skip
# Apply & Compete status lines (refinement §8, approved as the basis; final copy R4)
MSG_PREPARATION = "Next challenge scheduled to open {day} at {time} SAST."
MSG_SCHEDULED = "This weekend's challenge is scheduled to open at {at} SAST."
MSG_AWAITING = "This weekend's challenge has not been published yet. Please check back shortly."
MSG_OPEN = "Open until {day} at {time} SAST — {n} available."
MSG_CLOSING_TODAY = "Closes today at {at} SAST — {n} still available."
MSG_SUBMITTED = "Your portfolio is in."
MSG_STALE = "Prices are being updated — entries are temporarily unavailable."
MSG_INSUFFICIENT = "Not enough eligible matches remain for a full portfolio this weekend."
MSG_CLOSED = "Entries closed — results after settlement."
MSG_NONE = "No challenge this weekend."
MSG_DATA_ERROR = ("Challenge information is temporarily unavailable. You can still research "
                  "upcoming matches.")  # fmt: skip

HEADLINE_1 = "Think you know football?"
HEADLINE_2 = "Put your skills to the test!"
DESCRIPTION = ("Analyse upcoming football matches, compare probabilities and develop your own "
               "predictions. Put your skills into practice by participating in the Weekly "
               "Challenge.")  # fmt: skip
FOOTNOTE = "100 Credits. 9 Picks. 1 Challenge."
LEARN_TITLE, LEARN_WHEN = "Learn & Research", "Monday–Thursday"
LEARN_ALWAYS = "Research available throughout the week."
COMPETE_TITLE, COMPETE_WHEN = "Apply & Compete", "Friday–Sunday"
ACTION_ANALYSE = "Analyse matches"
ACTION_BUILD = "Build your portfolio"
ACTION_CONTINUE = "Continue your portfolio"
ACTION_VIEW = "View my portfolio"
ACTION_BOARD = "View leaderboard"
ACTION_MINE = "My Challenge"
ACTION_DEMO = "Try the demonstration round"
TRAINING = "Training Ground"
# assessment results that verifiably explain why no prototype round can open
_VERIFIED_REASONS = (RoundStatus.NO_ROUND, RoundStatus.MISSING_MARKETS, RoundStatus.STALE_ODDS,
                     RoundStatus.INSUFFICIENT, RoundStatus.INFEASIBLE)  # fmt: skip


@dataclass(frozen=True)
class ChallengeStatus:
    state: str
    message: str
    round_code: str | None = None
    window: tuple[datetime, datetime] | None = None
    deadline: datetime | None = None
    frozen_at: datetime | None = None
    target: datetime | None = None  # the countdown target (opening or close), if any
    reason: str | None = None  # a verified reason, shown only when known
    championship: str | None = None
    counted: int = 0
    required: int = 0
    available: int | None = None  # eligible matches now (open states)
    rolling: bool = False  # the round follows rolling entry (rules ``rolling/v1``)

    @property
    def countdown(self) -> str | None:
        """``upcoming`` (to the scheduled opening), ``open`` (to the close) or None."""
        if self.target is None:
            return None
        return "upcoming" if self.state in (PREPARATION, SCHEDULED) else "open"


# ------------------------------------------------------------------ the research week
def research_week(now: datetime) -> tuple[datetime, datetime]:
    """Monday 00:00 SAST of ``now``'s week and the following Monday 00:00 SAST (the
    end is exclusive). South Africa has no daylight saving time."""
    loc = now.astimezone(SAST)
    start = datetime.combine(loc.date() - timedelta(days=loc.weekday()), time(0), SAST)
    return start, start + timedelta(days=7)


def in_research_week(kickoff: datetime, now: datetime) -> bool:
    """An upcoming fixture of this research week: not started, before next Monday."""
    return now < kickoff < research_week(now)[1]


# ------------------------------------------------------------------ status
def schedule_target(backend) -> tuple[datetime, datetime] | None:
    """(database now, publication target of the competition week ``now`` belongs to)
    from the active weekend schedule, read-only; None if it cannot be resolved."""
    from diski9.backend.db import db_now, read_only
    from diski9.backend.jobs.prepare import load_schedule, week_at

    try:
        with read_only(backend.engine) as conn:
            now = db_now(conn)
            sched = load_schedule(conn)
            week = week_at(now, sched.window_rule, sched.publish_rule, timedelta(0))
        return now, week.target
    except Exception:  # noqa: BLE001 - a technical failure: "temporarily unavailable"
        return None


def championship_stream(backend, view) -> str | None:
    """The championship stream of the challenge the card describes, by the existing
    resolution: the round's own stream (``development``, ``beta`` or ``official``,
    from its series); with no round, development in development mode, otherwise the
    series of the weekend schedule the next round will be created under. None when
    it cannot be read."""
    from diski9.backend.db import read_only
    from diski9.backend.jobs.prepare import load_schedule
    from diski9.backend.services.championships import stream_of_round

    try:
        with read_only(backend.engine) as conn:
            if view is not None:
                return stream_of_round(conn, view.id)
            if backend.show_development:
                return "development"
            return load_schedule(conn).series
    except Exception:  # noqa: BLE001 - shown without championship details
        return None


def _championship(backend, view) -> tuple[str | None, int, int]:
    from diski9.backend.services import leaderboards as lb

    stream = championship_stream(backend, view)
    if stream is None or (stream == "development" and not backend.show_development):
        return None, 0, 0
    try:  # an official stream that has not started yet is simply not shown
        cb = lb.championship_board(backend.engine, stream=stream, page_size=1,
                                   include_development=backend.show_development)  # fmt: skip
    except Exception:  # noqa: BLE001 - shown without championship details
        return None, 0, 0
    return cb.name, cb.counted_rounds, cb.rounds_required


def rolling_availability(backend, view):
    """The rolling-entry round's competitive availability now (its latest edition,
    freshness and per-fixture cutoff; R2), or None if it cannot be read."""
    from diski9.backend.services import editions

    try:
        return editions.round_availability(backend.engine, view.id)
    except Exception:  # noqa: BLE001 - shown as temporarily unavailable
        return None


def _is_rolling(view) -> bool:
    from diski9.backend.services import rolling

    return rolling.is_rolling(getattr(view, "rules_version", None))


def _matches(n: int) -> str:
    return f"{n} match" if n == 1 else f"{n} matches"


def challenge_status(
    service, local, *, target_fn=None, championship: bool = True,
    submitted: bool = False, availability_fn=None,
) -> ChallengeStatus:  # fmt: skip
    """The domestic challenge's participation state, from stored data only.

    ``submitted``: the participant has a confirmed entry in the current round (from
    the reconciled page state). ``championship=False`` skips the standings lookup."""
    from . import persist

    target_fn = target_fn or schedule_target
    availability_fn = availability_fn or rolling_availability
    b = persist.backend_of(service)
    if b is None:  # prototype mode: the round assembled from the local football store
        return _prototype_status(service, local, submitted)
    found = b.published()
    view = found[0] if found else None
    name, counted, required = _championship(b, view) if championship else (None, 0, 0)
    common = {"championship": name, "counted": counted, "required": required}
    if found is None and b.error:
        return ChallengeStatus(UNAVAILABLE, MSG_DATA_ERROR, **common)
    now = service.now()
    # a round belongs to the research week its fixture window starts in: a previous
    # weekend's round (even one whose window runs into Monday or Tuesday, as historical
    # windows may) never sets this week's state; its settlement shows in My Challenge
    current = (view is not None and view.status in ("open", "locked", "settling")
               and view.window_start_at >= research_week(now)[0])  # fmt: skip
    if current:
        snap = found[1]
        rolling = _is_rolling(view)
        facts = {"round_code": view.code, "window": (view.window_start_at, view.window_end_at),
                 "deadline": view.deadline_at, "rolling": rolling,
                 "frozen_at": view.snapshot_at or getattr(snap, "snapshot_at", None)}  # fmt: skip
        is_open = view.status == "open" and view.deadline_at is not None and view.deadline_at > now
        if not is_open:
            return ChallengeStatus(CLOSED, MSG_CLOSED, **facts, **common)
        if submitted:
            return ChallengeStatus(SUBMITTED, MSG_SUBMITTED, **facts, **common)
        if rolling:  # the latest edition decides (R2): open, or paused with a reason
            av = availability_fn(b, view)
            if av is None:
                return ChallengeStatus(UNAVAILABLE, MSG_DATA_ERROR, **facts, **common)
            if av.pause_reason == "stale":
                return ChallengeStatus(STALE, MSG_STALE, **facts, **common)
            if av.pause_reason == "insufficient":
                return ChallengeStatus(INSUFFICIENT, MSG_INSUFFICIENT, **facts, **common)
            n = av.usable_fixtures
        else:  # a historical round: its frozen snapshot, as published
            n = _snapshot_eligible(snap)
        return ChallengeStatus(OPEN, open_message(local, view.deadline_at, now, n),
                               target=view.deadline_at, available=n, **facts, **common)  # fmt: skip
    # no current round (none yet, final, or a previous week's round still settling):
    # this week's schedule decides
    timing = target_fn(b)
    if timing is None:  # the schedule could not be read: never "no challenge this week"
        return ChallengeStatus(UNAVAILABLE, MSG_DATA_ERROR, **common)
    db_now, target = timing
    same_day = local(db_now, "%Y-%m-%d") == local(target, "%Y-%m-%d")
    if db_now < target:
        if same_day:
            return ChallengeStatus(SCHEDULED, MSG_SCHEDULED.format(at=local(target, "%H:%M")),
                                   target=target, **common)  # fmt: skip
        msg = MSG_PREPARATION.format(day=local(target, "%A"), time=local(target, "%H:%M"))
        return ChallengeStatus(PREPARATION, msg,
                               target=target, **common)  # fmt: skip
    if same_day:  # publication is manual: past the scheduled time is not "published"
        return ChallengeStatus(SCHEDULED, MSG_AWAITING, **common)
    return ChallengeStatus(NONE, MSG_NONE, **common)


def _snapshot_eligible(snap) -> int | None:
    try:
        return snap.opening_report(snap.config).eligible_fixtures
    except Exception:  # noqa: BLE001 - the count is optional wording
        return None


def open_message(local, deadline: datetime, now: datetime, n: int | None) -> str:
    count = _matches(n) if n is not None else "matches"
    if local(now, "%Y-%m-%d") == local(deadline, "%Y-%m-%d"):
        return MSG_CLOSING_TODAY.format(at=local(deadline, "%H:%M"), n=count)
    return MSG_OPEN.format(day=local(deadline, "%A"), time=local(deadline, "%H:%M"), n=count)


def _prototype_status(service, local, submitted: bool = False) -> ChallengeStatus:
    avail = service.availability("live")
    snap = service.snapshot("live")
    facts = {}
    if snap is not None and not snap.is_demo:
        facts = {"round_code": snap.round_id, "window": snap.window, "deadline": snap.deadline}
    if avail.status is RoundStatus.OPEN:
        if submitted:
            return ChallengeStatus(SUBMITTED, MSG_SUBMITTED, **facts)
        n = avail.report.eligible_fixtures if avail.report is not None else None
        if snap is not None and snap.deadline:
            return ChallengeStatus(OPEN, open_message(local, snap.deadline, service.now(), n),
                                   target=snap.deadline, available=n, **facts)  # fmt: skip
        return ChallengeStatus(OPEN, "", available=n, **facts)
    if avail.status is RoundStatus.LOCKED:
        return ChallengeStatus(CLOSED, MSG_CLOSED, **facts)
    reason = avail.title if avail.status in _VERIFIED_REASONS else None
    return ChallengeStatus(NONE, MSG_NONE, reason=reason)


def builder_list_shown(status: ChallengeStatus) -> bool:
    """The challenge list (selectable while open, with research-only matches) is shown
    while this week's challenge accepts entries - including a temporary pause, so a
    draft is never hidden or discarded - and after submission; otherwise the research
    list. Never a toggle."""
    return status.state in (OPEN, SUBMITTED, STALE, INSUFFICIENT)


# ------------------------------------------------------------------ countdown
def countdown_text(kind: str | None, remaining: timedelta) -> str:
    """The countdown wording (refinement §14.9); the browser uses the same rules."""
    secs = max(0, int(math.ceil(remaining.total_seconds() / 60.0)) * 60)
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    span = f"{d}d {h:02d}h {m:02d}m" if d else f"{h}h {m:02d}m" if h else f"{m}m"
    return f"Scheduled to open in {span}" if kind == "upcoming" else f"Time remaining: {span}"


def countdown_tone(kind: str | None) -> str:
    """Blue to the scheduled opening; amber for the time remaining while open, whatever
    is left (owner, R4-B review: supersedes the two-hour colour change)."""
    return "upcoming" if kind == "upcoming" else "open"


COUNTDOWN_JS = """function(n, data) {
    const nu = window.dash_clientside.no_update;
    if (!data || !data.target_ms) { return [nu, nu, nu]; }
    if (window.d9SkewKey !== data.server_ms) {
        window.d9SkewKey = data.server_ms;
        window.d9Skew = data.server_ms - Date.now();
    }
    const left = data.target_ms - (Date.now() + window.d9Skew);
    let refresh = nu;
    if (left <= 0 && window.d9Fired !== data.target_ms) {
        window.d9Fired = data.target_ms;  // one refresh: the real state replaces this
        refresh = data.target_ms;
    }
    const mins = Math.max(0, Math.ceil(left / 60000));
    const d = Math.floor(mins / 1440), h = Math.floor((mins % 1440) / 60), m = mins % 60;
    const p = (x) => String(x).padStart(2, '0');
    const span = d ? `${d}d ${p(h)}h ${p(m)}m` : (h ? `${h}h ${p(m)}m` : `${m}m`);
    const upcoming = data.kind === 'upcoming';
    const text = upcoming ? `Scheduled to open in ${span}` : `Time remaining: ${span}`;
    const tone = upcoming ? 'upcoming' : 'open';
    return [text, 'pb-countdown-line pb-cd-' + tone, refresh];
}"""


def countdown(status: ChallengeStatus, now: datetime) -> list:
    """The countdown line, its data and the browser-side minute timer (disabled when
    there is nothing to count down to)."""
    kind = status.countdown
    data = None
    line = html.P(html.Span(id="pb-countdown"), id="pb-countdown-line", hidden=True)
    if kind is not None:
        left = status.target - now
        data = {"kind": kind, "target_ms": int(status.target.timestamp() * 1000),
                "server_ms": int(now.timestamp() * 1000)}  # fmt: skip
        # a static outlined clock in the line's colour (blue / amber); the browser
        # updates only the text span each minute
        line = html.P(
            [icon("clock", "pb-cd-icon"),
             html.Span(countdown_text(kind, left), id="pb-countdown", **{"aria-live": "polite"})],
            id="pb-countdown-line", className=f"pb-countdown-line pb-cd-{countdown_tone(kind)}",
        )  # fmt: skip
    return [
        line,
        dcc.Store(id="pb-countdown-data", data=data),
        dcc.Interval(id="pb-tick", interval=60_000, disabled=kind is None),
    ]


# ------------------------------------------------------------------ layout
def football_icon() -> html.Span:
    return icon("football", "pb-ball")


def _window_text(local, window) -> str | None:
    if not window:
        return None
    start, end = window
    last = end - timedelta(seconds=1)  # the window is half-open
    return f"{local(start, '%a %d %b')} – {local(last, '%a %d %b')}"


def _button(label: str, id_: str, primary: bool) -> html.Button:
    return html.Button(label, id=id_, n_clicks=0,
                       className="ch-btn pb-go " + ("primary" if primary else "ghost"))  # fmt: skip


def _link(label: str, href: str, primary: bool) -> dcc.Link:
    return dcc.Link(label, href=href,
                    className="ch-btn pb-go " + ("primary" if primary else "ghost"))  # fmt: skip


def compete_actions(status: ChallengeStatus, has_draft: bool, entered: bool) -> list:
    """The Apply & Compete actions for the state (refinement §8): they always match what
    the participant can do; never a disabled button. With no challenge open, the
    demonstration round (historical, labelled, practice only) stays available, as it
    was behind the retired Research only toggle."""
    s = status.state
    if s == OPEN:
        return [_button(ACTION_CONTINUE if has_draft else ACTION_BUILD, "pb-go", True)]
    if s == SUBMITTED:
        return [_link(ACTION_VIEW, "/challenge/me", True)]
    if s == INSUFFICIENT:
        return [_link(ACTION_BOARD, "/leaderboards", False)]
    if s == CLOSED:
        return [_link(ACTION_MINE, "/challenge/me", False)] if entered else []
    if s in (PREPARATION, SCHEDULED, NONE):  # practice only: never competitive results
        return [_button(ACTION_DEMO, "pb-demo", False)]
    return []  # STALE, UNAVAILABLE: the status line explains; nothing to do


def research_line(n: int) -> str:
    return f"{_matches(n)} to analyse this week" if n else "No upcoming matches this week yet"


def learn_card(status: ChallengeStatus, research_count: int) -> html.Section:
    primary = status.state != OPEN  # Build is the main action while open
    return html.Section(
        [
            html.Div(
                html.Div(
                    [
                        html.Span(LEARN_WHEN, className="pb-when"),
                        html.H2(LEARN_TITLE, className="ch-h2"),
                    ]
                ),
                className="pb-card-head",
            ),
            html.P(research_line(research_count), className="pb-status", id="pb-research-line"),
            html.P(LEARN_ALWAYS, className="muted small pb-always"),
            html.Div(
                [
                    _button(ACTION_ANALYSE, "pb-analyse", primary),
                    dcc.Link(
                        [TRAINING, " ", icon("arrow-right", "ic-sm")],
                        href="/learn",
                        className="pb-training",
                    ),
                ],
                className="pb-actions",
            ),
        ],  # fmt: skip
        className="pb-card pb-learn",
        **{"aria-label": LEARN_TITLE},
    )


def compete_card(status: ChallengeStatus, local, now, has_draft=False, entered=False):
    meta = []
    if status.championship:
        meta.append(html.Span(status.championship, className="strong"))
        if status.required:
            meta.append(html.Span(f"{status.counted} of {status.required} rounds completed",
                                  className="muted"))  # fmt: skip
    window = _window_text(local, status.window)
    actions = compete_actions(status, has_draft, entered)
    return html.Section(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(COMPETE_WHEN, className="pb-when"),
                            html.H2(COMPETE_TITLE, className="ch-h2"),
                        ]
                    ),
                    html.Span(
                        STATE_LABEL[status.state], className=f"pb-state pb-state-{status.state}"
                    ),
                ],
                className="pb-card-head",
            ),  # fmt: skip
            html.P(FOOTNOTE, className="pb-tagline small"),
            html.Div(meta, className="pb-meta small") if meta else None,
            html.P(status.message, className="pb-status", id="pb-status-line"),
            html.P(status.reason, className="muted small pb-reason") if status.reason else None,
            *countdown(status, now),
            html.Dl([html.Dt("Fixtures"), html.Dd(window)], className="pb-facts small")
            if window
            else None,  # fmt: skip
            html.Div(actions, className="pb-actions") if actions else None,
            dcc.Store(id="pb-state", data=status.state),
        ],
        className="pb-card pb-compete",
        **{"aria-label": COMPETE_TITLE},
    )


def compete_first(now: datetime) -> bool:
    """Phones stack Apply & Compete first Friday–Sunday, Learn first otherwise."""
    return now.astimezone(SAST).weekday() >= 4


def portfolio_home(service, local, status: ChallengeStatus, research_count: int,
                   *, has_draft: bool = False, entered: bool = False,
                   rules=None) -> html.Div:  # fmt: skip
    """The top of Home: the introduction, the two cards (always both) and the single
    How to play expander beneath them (``rules``; collapsed, in every state)."""
    now = service.now()
    order = " compete-first" if compete_first(now) else ""
    return html.Div(
        [
            html.Div(
                [
                    football_icon(),
                    html.Div(
                        [
                            html.H1(HEADLINE_1, className="pb-h1"),
                            html.P(HEADLINE_2, className="pb-h2"),
                        ],
                        className="pb-headlines",
                    ),
                ],
                className="pb-hero",
            ),
            html.P(DESCRIPTION, className="pb-intro"),
            html.Div(
                [
                    learn_card(status, research_count),
                    compete_card(status, local, now, has_draft, entered),
                ],
                className="pb-cards" + order,
            ),  # fmt: skip
            html.Div(rules, className="pb-rules") if rules is not None else None,
            html.Div(id="pb-list"),  # scroll target for the main actions
        ],
        className="pb-home page",
    )
