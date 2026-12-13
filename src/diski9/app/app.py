"""Diski 9 Screener and Match Lab — Plotly Dash application (Engine 3.0).

Run: ``uv run diski9 serve`` (defaults to http://127.0.0.1:8050).

The results list is a plain HTML table (desktop) / card list (phones) rendered
server-side, ten fixtures per page, ranked by the Goal Model 1.0 probability of
the chosen outcome. Selecting a fixture opens The Match Lab: the statistical
baseline, match context, other factors to consider and the user's own
estimated-goal adjustments. Adjustments live only in the browser
(``dcc.Store``, memory), keyed by fixture: they never change the cached baseline,
are never written to the server and are invisible to other users.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

from dash import ALL, MATCH, Dash, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from diski9.screener import goal_model as gm
from diski9.screener.rank import DEFAULT_DIRECTION, KICKOFF_DIRECTIONS, VALUE_DIRECTIONS

from . import education, lab_context, power_tempo, stages
from .challenge import lab_persist
from .challenge.callbacks import (
    LAB,
    legacy_redirect,
    nav_links,
    norm_path,
)
from .challenge.callbacks import register as register_challenge
from .challenge.components import page_header
from .challenge.service import ChallengeService
from .data import (
    DIRECTIONS,
    MARKET_KEYS,
    PAGE_SIZE,
    ScreenerData,
    goals2,
    paginate,
    valid_direction,
)
from .icons import icon
from .lab import (
    ADJUST_MAX,
    CATEGORY_MAX,
    CONTEXT_MAX,
    KEPT_KEY,
    SIDES,
    adjustment_notice,
    adjustment_text,
    baseline_rounded,
    breakdown,
    category_total,
    context_total,
    is_empty,
    lab_outputs,
    normalise_state,
    render_detail,
    signed_text,
    starting_point,
    store_adjustment,
    stored_adjustment,
    summary_content,
)
from .methodology import methodology_section
from .views import pill

ASSETS = Path(__file__).parent / "assets"
MARKETS = [
    ("1X2", "Match Result (1X2)"),
    ("BTTS", "Both Teams to Score (BTTS)"),
    ("OU25", "Over/Under 2.5 Goals"),
]


def league_labels(selected: int, total: int) -> dict:
    """Compact summary for the league multiselect plus its built-in actions."""
    summary = (
        f"All {total} leagues"
        if total and selected == total
        else "1 league selected"
        if selected == 1
        else "{num_selected} leagues selected"
    )
    return {"select_all": "Select all", "deselect_all": "Clear all", "selected_count": summary}


EARLY_TITLE = "Early season: at least one team has played fewer than five league matches"
STAT_PAIR = {  # header toggle between two statistical directions of a market
    "1X2": ("home_win", "away_win"),
    "BTTS": ("btts_yes", "btts_no"),
    "OU25": ("over", "under"),
}


VALUE_LABEL = {"edge": "Best edge", "ev": "Best EV"}
VALUE_TITLE = (
    "Model vs market: the outcome where the model probability most exceeds the "
    "margin-adjusted market probability (percentage points). Hover a cell for the "
    "consensus odds; select a match for every outcome."
)
EV_TITLE = (
    "Expected value at the consensus reference odds: model probability × odds − 1. A "
    "theoretical return per unit staked if the model's probability is right; not a "
    "promise of profit and not an offer from any single bookmaker."
)
VALUE_LEGEND = (
    " Edge = model probability − market probability (bookmaker margin removed), in percentage "
    "points. EV = model probability × consensus odds − 1. Only fresh prices are ranked. A "
    "positive value is not proof the market is wrong; select a match for the full comparison."
)
THRESHOLD_VALUE_HINT = (
    " With a Minimum Market Probability set, edge and EV only consider outcomes whose market "
    "probability meets it."
)


def columns_for(market: str, direction: str | None = None) -> list[dict]:
    """Column definitions: id, label, alignment, sort key (None = not sortable). The
    final column adapts to the ranking: Market / Edge, Best edge or Best EV."""
    cols = [
        {"id": "kickoff", "label": "Kickoff", "align": "left", "sort": "kickoff"},
        {"id": "league", "label": "League", "align": "left", "sort": None},
        {"id": "home", "label": "Home", "align": "left", "sort": None},
        {"id": "away", "label": "Away", "align": "left", "sort": None},
        {
            "id": "estimated_goals",
            "label": "Est. goals",
            "align": "right",
            "sort": None,
            "title": f"Estimated goals (home – away) from Goal Model {gm.GOAL_MODEL_VERSION}",
        },
    ]
    for i, (key, label) in enumerate(MARKET_KEYS[market]):
        cols.append(
            {
                "id": f"p_{key}",
                "label": label,
                "align": "right",
                "sort": "stat" if i == 0 else None,
                "title": f"Diski 9 model probability: {label}",
            }
        )
    cols.append(
        {
            "id": "value",
            "label": VALUE_LABEL.get(direction or "", "Market / Edge"),
            "align": "right",
            "sort": None,
            "title": (EV_TITLE if direction == "ev" else VALUE_TITLE)
            + " Bookmaker odds are never a model input.",
        }
    )
    return cols


THRESHOLD_MARKS = {0: "Any", 50: "50%", 100: "100%"}
# Floating value above the thumb: "Any" at 0, otherwise the exact whole percentage
# (window.dccFunctions.thresholdLabel in assets/diski9.js).
THRESHOLD_TOOLTIP = {"always_visible": True, "placement": "top", "transform": "thresholdLabel"}


MMP_LABEL = "Minimum Market Probability"
MMP_HINT = "Actual market consensus (bookmaker margin removed). 0% keeps every match."


def threshold_config(market: str, direction: str, preferred: float | None = 0) -> dict:
    """Phase 8 CP3A-3 (OD-4): the one **Minimum Market Probability** filter, in whole
    percentages (0 = no minimum), on actual margin-adjusted consensus. It is the same
    for every ranking (kickoff, probability, edge or EV) and replaces the former
    minimum model probability threshold."""
    value = int(round(min(max(float(preferred or 0), 0), 100)))
    return {
        "min": 0,
        "max": 100,
        "step": 1,
        "marks": THRESHOLD_MARKS,
        "value": value,
        "disabled": False,
        "label": MMP_LABEL,
        "hint": MMP_HINT,
        "tooltip": THRESHOLD_TOOLTIP,
    }


def create_app(data: ScreenerData, auth=None, lucy=None) -> Dash:
    """The Dash app. With ``auth`` (an ``AuthRuntime``), sign-in, accounts and the
    account menu are enabled; without it the app runs exactly as before (guests
    only, browser-session prototype). ``lucy`` (a ``diski9.lucy.LucyService``) enables
    the owner-only Lucy workspace (CP9.6-D); without it an entitled owner sees "Lucy is
    unavailable" and nothing else changes."""
    app = Dash(
        __name__,
        assets_folder=str(ASSETS),
        title="Diski 9",
        update_title=None,
        meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
        suppress_callback_exceptions=True,
    )
    app.server.config["DISKI9_DATA"] = data
    service = ChallengeService(data, backend=competition_backend(auth))
    app.server.config["DISKI9_CHALLENGE"] = service
    app.server.config["DISKI9_LUCY"] = lucy
    if lucy is not None and getattr(lucy, "your_view", None) is None:
        # CP9.7 Stage 2c: Lucy's Your View proposals (previews only until the Stage 2c+
        # durable approval record exists: no recorder, so nothing can be applied)
        from . import lucy_your_view

        lucy.your_view = lucy_your_view.desk(service, data)
    app.layout = lambda: build_shell(data, service)
    register_callbacks(app, data, service)
    register_challenge(app, data, service)
    from diski9.lucy.web import register as register_lucy_web

    from . import lucy_ui

    lucy_ui.register(app)
    register_lucy_web(app.server, lambda: app.server.config.get("DISKI9_LUCY"))
    from .health import register_health

    register_health(app.server, data.engine, auth.engine if auth is not None else None)
    if auth is not None:
        from diski9.backend.auth.web import init_auth

        init_auth(app.server, auth)
    app.server.before_request(legacy_redirect)  # after the auth hooks (CP3A-1)
    return app


def competition_backend(auth):
    """The persistent competition (Phase 6C.3) when accounts are configured: the
    published round, drafts, entries and Your View come from the competition
    database. Development rounds are shown only when explicitly enabled outside
    production (``DISKI9_SHOW_DEVELOPMENT_ROUNDS=1``)."""
    if auth is None:
        return None
    import os

    from diski9.backend.db.settings import BackendDatabaseSettings

    from .challenge.persist import Backend

    show_dev = os.environ.get("DISKI9_SHOW_DEVELOPMENT_ROUNDS") == "1"
    if show_dev and BackendDatabaseSettings().environment == "production":
        raise RuntimeError("DISKI9_SHOW_DEVELOPMENT_ROUNDS is refused in production")
    return Backend(auth.engine, show_development=show_dev)


def celebration_layout() -> list:
    from .challenge.celebration_ui import layout

    return layout()


def build_shell(data: ScreenerData, service: ChallengeService | None = None) -> html.Div:
    """Site shell: navigation, the Screener and Match Lab page (shown at ``/lab``) and
    the pages rendered into ``ch-root``: Portfolio Build (``/``, the Weekly Challenge
    builder), ``/challenge/me``, ``/leaderboards`` and ``/learn`` (Phase 8 CP3A-1).

    The Screener stays mounted and is only hidden on other routes, so its filters,
    selection and Match Lab state survive navigation. Weekly Challenge state lives
    in the browser-session store ``ch-session`` (this tab only, kept on refresh)."""
    service = service or ChallengeService(data)
    return html.Div(
        [
            dcc.Location(id="url", refresh=False),
            html.Nav(
                html.Div(
                    [
                        html.Span("Diski 9", className="nav-brand"),
                        html.Div(nav_links("/"), id="site-nav-links", className="nav-links"),
                        *account_menu(),
                    ],
                    className="nav-inner",
                ),
                className="site-nav",
                **{"aria-label": "Main"},
            ),
            # Portfolio Build introduction and Domestic Weekly Challenge card (CP3A-2)
            html.Div(id="pb-home"),
            html.Div(
                build_layout(data),
                id="screener-root",
                style={"display": "none"},  # the research list; shown by ``layout_mode``
            ),
            html.Div(build_lab(data), id="lab-root", style={"display": "none"}),
            # Match Lab target (CP3A-3): the last valid match opened (this browser tab),
            # and what the current address asked for
            dcc.Store(id="lab-target", storage_type="session"),
            dcc.Store(id="lab-request", storage_type="memory"),
            dcc.Store(id="lab-active", storage_type="memory"),
            # ML-01 (CP3A-4B): which context and store revision the Match Lab inputs were
            # last rebuilt from
            dcc.Store(id="lab-rendered", storage_type="memory"),
            dcc.Store(id="ch-mounted", storage_type="memory"),
            html.Div(id="ch-root"),
            # Home (Phase 8 R4): which list the participation state shows, the Home
            # signature (draft / submission status) and the countdown's one refresh
            dcc.Store(id="pb-mode", storage_type="memory"),
            dcc.Store(id="pb-sig", storage_type="memory"),
            dcc.Store(id="pb-refresh", storage_type="memory"),
            dcc.Store(id="ch-session", storage_type="session"),
            # CP9.6 (CI 229): the selection-action queue (this page only, in memory), the
            # ML-01 gate that serialises the reducer, the position the builder has
            # drawn, and the status line with its timer (runs only while changes wait)
            dcc.Store(id="ch-intents", storage_type="memory"),
            dcc.Store(id="ch-gate", storage_type="memory"),
            dcc.Store(id="ch-applied-drawn", storage_type="memory"),
            html.Div(
                id="ch-qstatus", className="ch-qstatus", role="status", **{"aria-live": "polite"}
            ),  # fmt: skip
            dcc.Interval(id="ch-qtick", interval=500, disabled=True),
            dcc.Store(id="ch-prefs", storage_type="session", data={"source": "market"}),
            dcc.Store(id="ch-flash", storage_type="memory"),
            dcc.Store(id="ch-rendered", storage_type="memory"),
            dcc.Store(id="ch-fxpage", storage_type="memory", data=1),
            dcc.Store(id="d9-adopt", storage_type="session"),
            html.Div(id="adopt-root"),
            # Phase 8 CP6.2: the achievement celebration card (one per page session)
            *celebration_layout(),
            # CP9.6-D: Lucy's dock (owner only; the stores are always present)
            *lucy_shell(),
        ]
    )


def lucy_entry(r):
    """Investigate's "Ask Lucy" card for an entitled owner (CP9.6-D), else nothing."""
    from . import lucy_ui

    if not r or not lucy_ui.visible():
        return None
    f = r.get("fixture") or {}
    fid = f.get("id") or f.get("fixture_id")
    return lucy_ui.ask_card(int(fid), f"{f.get('home')} v {f.get('away')}") if fid else None


def lucy_shell() -> list:
    from . import lucy_ui

    return [*lucy_ui.stores(), *lucy_ui.dock()]


def account_menu() -> list:
    """Sign-in links or the signed-in account menu, rendered on the server for this
    request (empty when authentication is not configured). Shows only the username;
    never an email address or internal identifier."""
    from flask import current_app, has_request_context

    if not has_request_context() or "DISKI9_AUTH" not in current_app.config:
        return []
    from diski9.backend.auth.web import current_principal, owner_tag

    p = current_principal()
    marker = html.Div(id="d9-owner", hidden=True, **{"data-owner": owner_tag()})
    if not p.is_authenticated:
        links = [
            html.A("Sign in", href="/auth/sign-in", className="acct-link"),
            html.A("Create account", href="/auth/sign-up", className="acct-link primary"),
        ]
        return [html.Div([*links, marker], className="nav-account")]
    label = p.username if p.onboarded else "Finish set-up"
    items = [
        html.Div("Signed in" if p.onboarded else "Account set-up incomplete", className="acct-who"),
        html.A(
            "Account settings" if p.onboarded else "Finish setting up",
            href="/account" if p.onboarded else "/account/welcome",
        ),
        html.A("Sign out", href="/auth/sign-out"),
    ]
    summary = [icon("circle-user", "acct-ic"), html.Span(label, className="acct-name")] + (
        [] if p.onboarded else [html.Span("Action needed", className="acct-badge")]
    )
    return [
        html.Div(
            [
                html.Details(
                    [html.Summary(summary, title=label), html.Div(items, className="acct-panel")],
                    className="acct-menu",
                ),
                marker,
            ],
            className="nav-account",
        )
    ]


def build_layout(data: ScreenerData) -> html.Div:
    snap = data.snapshot()
    leagues = data.available_leagues()
    banner = []
    if snap.outdated_rows:
        banner.append(
            html.Div(
                "The statistics were calculated with an earlier method. Run "
                "`uv run diski9 screener-refresh` to rebuild them (no API requests).",
                className="banner warn",
            )
        )
    if snap.stale:
        banner.append(
            html.Div(
                "New results were loaded after the screener was last calculated. "
                "Run `diski9 refresh-data` to update.",
                className="banner warn",
            )
        )
    if not leagues and not snap.outdated_rows:
        banner.append(
            html.Div(
                "No screener results are cached yet. Run `diski9 setup` (first time) "
                "or `diski9 refresh-data`.",
                className="banner warn",
            )
        )
    # Phase 8 CP3A-3: the research list only (shown in Portfolio Build). Selecting a
    # match opens it in the Match Lab (``build_lab``); the list has no heading of its own
    return html.Div(
        [
            *banner,
            methodology_section(),
            html.Div(
                [
                    html.Div(
                        [
                            html.Label("Market", htmlFor="market"),
                            dcc.Dropdown(
                                id="market",
                                options=[{"label": lbl, "value": v} for v, lbl in MARKETS],
                                value="1X2",
                                clearable=False,
                                searchable=False,
                                className="dropdown",
                            ),
                        ],
                        className="filter f-market",
                    ),
                    html.Div(
                        [
                            html.Label("Leagues", htmlFor="leagues"),
                            dcc.Dropdown(
                                id="leagues",
                                options=[{"label": n, "value": c} for c, n in leagues],
                                value=[c for c, _ in leagues],
                                multi=True,
                                closeOnSelect=False,
                                searchable=False,
                                clearable=True,
                                placeholder="Select leagues",
                                labels=league_labels(len(leagues), len(leagues)),
                                className="dropdown leagues",
                            ),
                        ],
                        className="filter f-leagues",
                    ),
                    # Phase 8 R4 (P8-WEEK): the fixed research week replaces the date
                    # picker - Monday 00:00 to the following Monday 00:00 SAST, started
                    # fixtures removed (``research_dates``)
                    html.Div(
                        [
                            html.Label("This week"),
                            html.Div(week_label(data), id="research-week", className="week"),
                        ],
                        className="filter f-dates",
                    ),  # fmt: skip
                    html.Div(
                        [
                            html.Label(education.term("Rank by", "edge", "ev")),
                            dcc.Dropdown(
                                id="direction",
                                clearable=False,
                                searchable=False,
                                className="dropdown",
                                options=[
                                    {"label": lbl, "value": v} for v, lbl in DIRECTIONS["1X2"]
                                ],
                                value=DEFAULT_DIRECTION,
                            ),
                        ],
                        className="filter f-rank",
                    ),
                    html.Div(
                        [
                            html.Label("Threshold", id="threshold-label"),
                            dcc.Slider(
                                id="threshold",
                                min=0,
                                max=100,
                                step=1,
                                value=0,
                                marks=THRESHOLD_MARKS,
                                disabled=True,
                                allow_direct_input=False,
                                className="slider",
                            ),
                            html.Div(id="threshold-hint", className="hint threshold-hint"),
                        ],
                        className="filter threshold-filter",
                    ),
                ],
                className="filters",
            ),
            html.Div(id="data-context"),
            html.Div(id="legend", className="legend"),
            html.Div(
                [
                    html.Div(id="summary", className="muted small"),
                    html.Div(id="ranked-by", className="muted small"),
                ],
                className="results-head",
            ),
            html.Div(id="results-table", className="table-wrap"),
            html.Div(id="results-cards", className="cards"),
            html.Div(id="empty"),
            html.Div(
                [
                    html.Button("‹ Previous", id="prev", className="pager-btn", n_clicks=0),
                    html.Span(id="page-label", className="muted small"),
                    html.Button("Next ›", id="next", className="pager-btn", n_clicks=0),
                ],
                className="pager",
                id="pager",
            ),
            dcc.Store(id="page", data=1),
            dcc.Store(id="threshold-pref", data=0),
            dcc.Store(id="selected"),
            # The user's estimated-goal adjustments (Your View), keyed by fixture id with
            # a model-context stamp per fixture. Session storage (Phase 6B.3): this
            # browser tab only; survives navigation, refresh and a server restart, ends
            # when the tab closes. Never sent to the server's storage or shared.
            dcc.Store(id="lab-store", storage_type="session", data={}),
            # the Match Lab stage shown (CP9.6-B/C), kept for the browser session
            dcc.Store(id="lab-tab", storage_type="session", data=stages.DEFAULT),
            html.Footer(footer_text(), className="footer muted small"),
        ],
        className="page",
    )


def footer_text() -> str:
    """Phase 8 CP3A-3 (B7): distinguishes the two accepted models."""
    return (
        "Diski 9 is an educational football analytics tool. Probabilities are statistical "
        f"estimates, not guarantees. The Diski 9 Goal Model ({gm.GOAL_MODEL_VERSION}) uses "
        "football results and goals, not bookmaker odds. When it is unavailable, a "
        "market-implied model may estimate expected goals from market probabilities, where a "
        "reliable fit exists. Bookmaker odds are reference values, not offers. No betting or "
        "staking advice is provided."
    )


LATEST_LABEL = "Use latest available data"
LATEST_VALUE = "on"
LATEST_TIP = (
    "Off: the frozen Weekly Challenge analysis every participant plays with. On: the latest "
    "available data for the same match, for research only. It never changes your portfolio "
    "or the Weekly Challenge."
)
HIDDEN_STYLE = {"display": "none"}


def build_lab(data: ScreenerData) -> html.Div:
    """The Match Lab page (Phase 8 CP3A-3): analysis of the one match opened from
    Portfolio Build. No competition or fixture selectors; a way back to the list it
    came from; an empty state when there is nothing valid to show."""
    return html.Div(
        [
            dcc.Link(
                ["← ", "Back to Home"],
                href="/",
                className="ch-lab-link lab-back",
                id="lab-back",
            ),  # fmt: skip
            # no page-level calculation time: a frozen analysis was not calculated
            # then; each context states its own times beside the analysis (CP3A-4)
            page_header("Match Lab", f"Times in {data.tz_label}", page_icon="tactics"),
            # the market analysed (an analysis control, not a fixture selector): opening a
            # match from the research list carries that list's market across
            html.Div(
                [
                    html.Label("Market", htmlFor="lab-market"),
                    dcc.RadioItems(
                        id="lab-market",
                        options=[{"label": lbl, "value": v} for v, lbl in MARKETS],
                        value="1X2",
                        className="segmented lab-market",
                    ),
                ],
                className="filter lab-market-filter",
            ),
            # frozen/latest (CP3A-4): only for a match opened from a valid published
            # Weekly Challenge snapshot; OFF shows the frozen analysis
            html.Div(
                [
                    dcc.Checklist(
                        id="lab-latest",
                        options=[{"label": LATEST_LABEL, "value": LATEST_VALUE}],
                        value=[],
                        className="pb-switch",
                        inputClassName="pb-switch-input",
                        labelClassName="pb-switch-label",
                    ),
                    education.info(
                        html.P(LATEST_TIP), "About latest available data", "lab-latest-info"
                    ),  # fmt: skip
                ],
                id="lab-latest-wrap",
                className="pb-research lab-latest",
                style=HIDDEN_STYLE,
            ),
            html.Div(id="ch-strip"),
            # model analysis and Your View (detail), then the Weekly Challenge selection
            # cards (challenge context only), then the bookmaker market reference
            html.Div(id="detail", className="detail-holder"),
            # Decide (CP9.6-B/C): the challenge selection and the bookmaker reference are
            # shown only with the Decide stage (CSS, from the page's stage class)
            html.Div(id="lab-challenge", className="decide-only"),
            html.Div(id="detail-reference", className="detail-holder decide-only"),
            html.Footer(footer_text(), className="footer muted small"),
        ],
        id="lab-page",
        className="page lab-page",
    )


def _number(value) -> float:
    """float() that also accepts text with a decimal comma (raises on invalid input)."""
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    return float(value)


def _parse_goals(value) -> float | None:
    """A typed or slid final estimate, rounded to 0.01; None if invalid."""
    try:
        v = _number(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v < 0 or v > ADJUST_MAX:
        return None
    return round(v, 2)


def _parse_adjustment(value) -> float | None:
    """A category adjustment in goals (empty means 0); None if invalid."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0.0
    try:
        v = _number(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or abs(v) > CATEGORY_MAX:
        return None
    return round(v, 2)


def _parse_context(value) -> float | None:
    """A Section B match-context adjustment (empty means 0); None if invalid."""
    v = _parse_adjustment(value)
    if v is None or abs(v) > CONTEXT_MAX:
        return None
    return v


def lab_update(r: dict, trigger, value, stored: dict | None) -> tuple[dict, list[str]]:
    """Pure logic behind the Match Lab callback: the fixture's new user state and any
    messages about input that could not be used.

    * a match-context adjustment (Section B) updates Section B only;
      "Clear Section B adjustments" clears its numbers
    * a category adjustment (Section C) updates that category only
    * the compact B / C sliders and their number boxes are two views of ONE value:
      either trigger sets it, and the callback writes it back to both
    * a slider or box (Section D) sets the *final* estimate: the manual adjustment
      becomes final - baseline - Section B - Section C, so nothing is counted twice
    * Reset clears all adjustments in B, C and D
    """
    base_r = baseline_rounded(r)
    state = normalise_state(stored, base_r)
    team = r["fixture"]
    messages: list[str] = []
    if trigger == "lab-reset":
        for k in state["cats"]:
            state["cats"][k]["home"] = state["cats"][k]["away"] = 0.0
        state["context"]["home"] = state["context"]["away"] = 0.0
        state["manual"] = {"home": 0.0, "away": 0.0}
        return state, messages
    if trigger == "ctx-clear":
        state["context"]["home"] = state["context"]["away"] = 0.0
        return state, messages
    if trigger in ("ctx-home", "ctx-away", "ctx-home-slider", "ctx-away-slider"):
        side = trigger.split("-")[1]  # slider and box share one Section B value
        v = _parse_context(value)
        if v is None:
            messages.append(
                f"Match context adjustments must be numbers between -{CONTEXT_MAX:.2f} and "
                f"+{CONTEXT_MAX:.2f} goals; the previous value for {team[side]} was kept."
            )
        else:
            state["context"][side] = v
        return state, messages
    if isinstance(trigger, dict) and trigger.get("type") in ("cat-adj", "cat-slider"):
        key, side = trigger.get("cat"), trigger.get("side")
        if key in state["cats"] and side in SIDES:
            v = _parse_adjustment(value)
            if v is None:
                messages.append(
                    f"Category adjustments must be numbers between -{CATEGORY_MAX:g} and "
                    f"+{CATEGORY_MAX:g} goals; the previous value for {team[side]} was kept."
                )
            else:
                state["cats"][key][side] = v
        return state, messages
    for side in ("home", "away"):
        if trigger in (f"lab-{side}-slider", f"lab-{side}-input"):
            v = _parse_goals(value)
            if v is None:
                messages.append(
                    f"Estimated goals must be a number between 0 and {ADJUST_MAX:g}; "
                    f"{team[side]}'s estimate was not changed."
                )
            else:
                state["manual"][side] = round(
                    v - base_r[side] - context_total(state, side) - category_total(state, side), 2
                )
    return state, messages


def register_callbacks(app: Dash, data: ScreenerData, service=None) -> None:
    power_tempo.register(app)  # CP9.6-B client-side toggles
    service = service or ChallengeService(data)

    @app.callback(
        Output("direction", "options"),
        Output("direction", "value"),
        Input("market", "value"),
        Input({"type": "sort", "key": ALL}, "n_clicks"),
        State("direction", "value"),
    )
    def update_direction(market, _sort_clicks, current):
        opts = [{"label": lbl, "value": v} for v, lbl in DIRECTIONS[market]]
        trig = ctx.triggered_id
        if isinstance(trig, dict) and trig.get("type") == "sort":
            if not any(t["value"] for t in ctx.triggered):  # headers re-rendered, not clicked
                return opts, no_update
            return opts, header_sort(market, trig["key"], current)
        return opts, valid_direction(market, current)

    @app.callback(
        Output("leagues", "labels"), Input("leagues", "value"), State("leagues", "options")
    )
    def update_league_summary(value, options):
        return league_labels(len(value or []), len(options or []))

    @app.callback(
        Output("threshold", "min"),
        Output("threshold", "max"),
        Output("threshold", "step"),
        Output("threshold", "value"),
        Output("threshold", "marks"),
        Output("threshold", "disabled"),
        Output("threshold", "tooltip"),
        Output("threshold-label", "children"),
        Output("threshold-hint", "children"),
        Output("legend", "children"),
        Input("market", "value"),
        Input("direction", "value"),
        State("threshold-pref", "data"),
    )
    def update_controls(market, direction, preferred):
        c = threshold_config(market, valid_direction(market, direction), preferred)
        legend = html.Span(
            f"Probabilities and estimated goals come from Goal Model {gm.GOAL_MODEL_VERSION} "
            "(this season's goals, Poisson distribution). Bookmaker odds are shown separately "
            "for comparison."
            + (VALUE_LEGEND + THRESHOLD_VALUE_HINT if direction in VALUE_DIRECTIONS else ""),
            className="muted small",
        )
        return (
            c["min"],
            c["max"],
            c["step"],
            c["value"],
            c["marks"],
            c["disabled"],
            c["tooltip"],
            c["label"],
            c["hint"],
            legend,
        )

    @app.callback(
        Output("threshold-pref", "data"),
        Input("threshold", "value"),
        State("direction", "value"),
        prevent_initial_call=True,
    )
    def remember_threshold(value, direction):
        """The participant's Minimum Market Probability, kept across ranking changes."""
        if value is None:
            raise PreventUpdate
        return value

    @app.callback(
        Output("results-table", "children"),
        Output("results-cards", "children"),
        Output("summary", "children"),
        Output("ranked-by", "children"),
        Output("empty", "children"),
        Output("page-label", "children"),
        Output("prev", "disabled"),
        Output("next", "disabled"),
        Output("page", "data"),
        Output("pager", "style"),
        Output("selected", "data"),
        Input("market", "value"),
        Input("leagues", "value"),
        Input("direction", "value"),
        Input("threshold", "value"),
        Input("prev", "n_clicks"),
        Input("next", "n_clicks"),
        Input({"type": "row", "index": ALL}, "n_clicks"),
        Input({"type": "fx", "index": ALL}, "n_clicks"),
        State("page", "data"),
        State("selected", "data"),
    )
    def update_results(
        market,
        leagues,
        direction,
        threshold,
        _p,
        _n,
        _rows,
        _cards,
        page,
        selected,
    ):
        """Single source of truth for the list, the page and the selected fixture id.

        * row/card click: select that fixture id, keep the current page
        * Previous / Next: change page, keep the selection
        * any filter, ranking or market change: back to page 1, keep the selection
          if the fixture is still in the filtered list (cleared otherwise)
        """
        trig = ctx.triggered_id
        if isinstance(trig, dict) and trig.get("type") in ("row", "fx"):
            if not any(t["value"] for t in ctx.triggered):
                raise PreventUpdate  # rows/cards were re-rendered, not clicked
            # Only the selection changes; the list is not re-rendered. Re-rendering the
            # rows replaced the very components whose click opens the Match Lab, and Dash
            # then discarded that navigation when this response arrived first (the click
            # intermittently did nothing). The highlight moves in the browser (below).
            return (*[no_update] * 10, int(trig["index"]))
        elif trig == "prev":
            page = (page or 1) - 1
        elif trig == "next":
            page = (page or 1) + 1
        else:
            page = 1
        start, end, now = research_dates(data)
        return results_payload(
            data, market, leagues, start, end, "overall", direction, threshold, page, selected,
            after=now,
        )  # fmt: skip

    app.clientside_callback(
        """function(sel, rows, cards) {
            const cls = (ids, base) => (ids || []).map(
                (i) => base + (i.index === sel ? " selected" : ""));
            return [cls(rows, "row"), cls(cards, "fx-card")];
        }""",
        Output({"type": "row", "index": ALL}, "className"),
        Output({"type": "fx", "index": ALL}, "className"),
        Input("selected", "data"),
        State({"type": "row", "index": ALL}, "id"),
        State({"type": "fx", "index": ALL}, "id"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output("detail", "children"),
        Output("detail-reference", "children"),
        Output("lab-store", "data", allow_duplicate=True),
        Output("lab-target", "data"),
        Output("lab-active", "data"),
        Output("lab-latest", "value"),
        Output("lab-latest-wrap", "style"),
        Output("lab-rendered", "data"),
        Output("lab-tab", "data", allow_duplicate=True),
        Input("lab-request", "data"),
        Input("lab-market", "value"),
        Input("url", "pathname"),
        Input("lab-latest", "value"),
        State("lab-target", "data"),
        State("lab-store", "data"),
        State("lab-tab", "data"),
        prevent_initial_call="initial_duplicate",
    )
    def update_detail(request, market, path, latest, target, lab, tab=None):
        """The Match Lab (Phase 8 CP3A-3): the match the address asks for, or - when the
        tab is opened directly - the last valid match, analysed in the context it was
        opened from (frozen Weekly Challenge snapshot or latest data). Nothing valid:
        an empty state or a safe explanation, never an arbitrary match and never latest
        data in place of an unavailable frozen context. A signed-in participant's saved
        Your View for that context is loaded from the account (Phase 6C.3).

        CP3A-4: a match opened from a valid published challenge snapshot shows the
        "Use latest available data" toggle (OFF on every new opening). ON analyses the
        same match with the latest data - its own context, store key and Your View -
        for research only; the choice is kept in the target across market changes and
        tab restores, and never applies to research matches.

        CP9.6-B/C: the stage shown (``lab-tab``) is kept across market changes and
        restores; a newly opened match (a different fixture) starts on Identify."""
        trigger = _triggered()
        if norm_path(path) != LAB:
            if "url" in trigger:
                return None, None, no_update, no_update, None, no_update, no_update, None, no_update
            raise PreventUpdate
        want = lab_want(request, target, latest, trigger)
        lc, problem = lab_context.resolve_target(service, data, want)
        challenge_ok = lc is not None or problem == lab_context.LATEST_MISSING
        toggle = [LATEST_VALUE] if lab_context.wants_latest(want) else []
        show = None if challenge_ok and (want or {}).get("ctx") == "challenge" else HIDDEN_STYLE
        keep = no_update if want == target else want
        if lc is None:
            # an unavailable latest view keeps its target (and toggle) so the participant
            # can turn it off; anything else fails safely as before
            keep = keep if problem == lab_context.LATEST_MISSING else no_update
            return lab_message(problem), None, no_update, keep, None, toggle, show, None, no_update
        if (lc.r or {}).get("_context", {}).get("rolling"):
            show, toggle = HIDDEN_STYLE, []  # R4-C: rolling rounds have no frozen/latest choice
        fid = want["fixture"]
        new_lab = no_update
        if lc.r is not None:
            hydrated = lab_persist.load(service, lab, lc)
            # ML-01: write the store only when the account actually changed it - this
            # request's copy of the store may already be older than the browser's
            if hydrated is not None and hydrated != lab:
                lab = new_lab = {**hydrated, "_rev": revision(lab) + 1}
        r = lc.r
        _, ov, official = data.detail(fid)
        ov = lc.odds if lc.odds is not None else ov  # frozen: the snapshot's odds only
        adj = stored_adjustment(lab, lc.key, r)
        notice = adjustment_notice(lab, lc.key, r)
        new_match = "lab-request" in trigger and _identity(want) != _identity(target)
        tab = stages.DEFAULT if new_match else stages.valid(tab)
        pt_card = power_tempo.section(getattr(data, "engine", None), r, data.clock())
        detail = render_detail(r, ov, official, market, data, adj, notice, tab, pt_card,
                               lucy_entry(r))  # fmt: skip
        body, ref = split_detail(detail)
        rendered = {"key": lc.key, "rev": revision(lab)}
        return (
            body,
            ref,
            new_lab,
            keep,
            want,
            toggle,
            show,
            rendered,
            (tab if new_match else no_update),
        )

    @app.callback(
        Output("lab-store", "data"),
        Output("lab-home-input", "value"),
        Output("lab-away-input", "value"),
        Output({"type": "cat-adj", "cat": ALL, "side": ALL}, "value"),
        Output("lab-output", "children"),
        Output("lab-compare", "children"),
        Output("ctx-home", "value"),
        Output("ctx-away", "value"),
        Output("lab-summary", "children"),
        Input("lab-home-input", "value"),
        Input("lab-away-input", "value"),
        Input("lab-reset", "n_clicks"),
        Input({"type": "cat-adj", "cat": ALL, "side": ALL}, "value"),
        Input("ctx-home", "value"),
        Input("ctx-away", "value"),
        Input({"type": "lab-gate", "k": ALL}, "data"),
        State("lab-active", "data"),
        State("lab-market", "value"),
        State("lab-store", "data"),
        State("lab-rendered", "data"),
        prevent_initial_call=True,
    )
    def adjust(*args):
        """The Evaluate grid (CP9.6-B/C; formerly Sections B, C and D): update this
        fixture's state for the context shown
        (frozen Weekly Challenge snapshot or latest data) and recalculate all seven
        probabilities. The model baseline is never modified. A signed-in
        participant's numbers are saved to that context only (Phase 6C.3).

        ML-01 (CP3A-4B): a rebuild of the analysis mounts new inputs, and Dash then
        calls this with every input listed as changed (``is_mount``). That is not an edit: the
        rebuilt values came from the store as it was when the rebuild was requested,
        which may be older than the store now (an edit still in flight when the
        rebuild was requested). Such a call only re-shows the stored state of the
        context shown - never saves, never writes the store - and does nothing when
        the store has not moved on since the rebuild (revision unchanged), so its own
        late response cannot hide a newer edit. Saved edits raise the store's
        revision (``_rev``). A reset click made while a rebuild was pending arrives
        merged into the rebuild's call, listed first, and is applied."""
        active, market, lab, rendered = args[-4:]
        gate = isinstance(ctx.triggered_id, dict) and ctx.triggered_id.get("type") == "lab-gate"
        if not active or not ctx.triggered or gate:
            raise PreventUpdate  # the gate only orders edits; it is not an edit
        lc, _ = lab_context.resolve_target(service, data, active)
        r = lc.r if lc else None
        _, ov, _ = data.detail(active["fixture"])
        if lc is not None and lc.odds is not None:  # frozen: the snapshot's odds only
            ov = lc.odds
        if r is None or starting_point(r) is None:
            raise PreventUpdate
        trig = ctx.triggered_id
        # a click made while a rebuild was pending reaches us merged into the rebuilt
        # inputs' call, listed first (its n_clicks already reset by the new button)
        value = ctx.triggered[0].get("value")
        restore = merged = False
        if is_mount(ctx.triggered) and trig not in RESET_BUTTONS:  # a rebuild's inputs
            stored = normalise_state(stored_adjustment(lab, lc.key, r))
            if (rendered and rendered.get("key") == lc.key
                    and rendered.get("rev") == revision(lab)):  # fmt: skip
                # rendered from this very store: any input that differs from it is a
                # participant's edit merged into this call; otherwise nothing to do
                edit = merged_edit(ctx.triggered, r, stored)
                if edit is None:
                    raise PreventUpdate  # the inputs already show the stored state
                trig, value = edit
                merged = True
            else:
                restore = True  # rendered from an older store: re-show this one
        if restore:
            state, messages = stored, []
            new_store = no_update
        else:
            prior = stored_adjustment(lab, lc.key, r)
            # a rebuild's call (merged edit or reset) lists every input: only that one
            # edit applies; any other call applies each edit Dash merged into it
            mount = merged or is_mount(ctx.triggered)
            edits = [(trig, value)] if mount else triggered_edits(ctx.triggered)
            state, messages = prior, []
            for ident, val in edits or [(trig, value)]:
                state, more = lab_update(r, ident, val, state)
                messages += more
            trig = edits[0][0] if edits else trig
            if trig not in RESET_BUTTONS and unchanged(state, prior):
                # R3: nothing the participant did changed the numbers (for example an
                # unusable value): no write, so a preserved saved estimate keeps its
                # original baseline and provenance
                state, new_store = normalise_state(prior), no_update
            else:
                state.pop(KEPT_KEY, None)  # an explicit edit or reset is a revision
                lab = store_adjustment(lab, lc.key, r, None if is_empty(state) else state)
                lab, problem = lab_persist.save(service, lab, lc, state)
                if problem:
                    messages = [*messages, problem]
                new_store = {**lab, "_rev": revision(lab) + 1}
        b = breakdown(baseline_rounded(r), state)
        h, a = b["home"]["final"], b["away"]["final"]
        cat_ids = [o["id"] for o in ctx.outputs_list[3]]
        cat_out = [adjustment_text(state["cats"][i["cat"]][i["side"]]) for i in cat_ids]
        out, compare = lab_outputs(r, market, ov, state, messages)
        # what the browser sent for each box: its input value, with every edit in this
        # call taken from the triggered list (the same value, and present even when a
        # caller passes no input values)
        sent = {"lab-home-input": args[0], "lab-away-input": args[1], "ctx-home": args[4],
                "ctx-away": args[5]}  # fmt: skip
        sent_cats = list(args[3] or []) + [None] * max(0, len(cat_ids) - len(args[3] or []))
        for ident, val in [(trig, value), *triggered_edits(ctx.triggered)]:
            if isinstance(ident, str) and ident in sent:
                sent[ident] = val
            elif isinstance(ident, dict) and ident.get("type") == "cat-adj":
                for i, cid in enumerate(cat_ids):
                    if cid.get("cat") == ident.get("cat") and cid.get("side") == ident.get("side"):
                        sent_cats[i] = val
        server = {"lab-home-input": goals2(h), "lab-away-input": goals2(a),
                  "ctx-home": signed_text(state["context"]["home"]),
                  "ctx-away": signed_text(state["context"]["away"])}  # fmt: skip
        if restore or trig in RESET_BUTTONS:
            # a restore or reset re-shows the whole stored state, as before: every box
            boxes, cats_back = server, cat_out
        else:
            boxes = _write_back(sent, server)
            cats_back = [
                no_update if i < len(sent_cats) and _same_text(sent_cats[i], v) else v
                for i, v in enumerate(cat_out)
            ]
        return (
            new_store,
            boxes["lab-home-input"],
            boxes["lab-away-input"],
            cats_back,
            out,
            compare,
            boxes["ctx-home"],
            boxes["ctx-away"],
            summary_content(r, market, state),
        )

    register_stage_callbacks(app)

    # ML-01 (CP3A-4B), rapid successive changes: the gate (rendered with the Your View
    # inputs) is an input of adjust, so Dash
    # holds a new edit until the previous one's store update has been applied (and
    # merges held edits into one with the latest values); adjust ignores the gate's
    # own trigger. Concurrent edits computed
    # from the same older store could otherwise be applied out of order, the older
    # last, undoing the newer.
    app.clientside_callback(
        """function(store, ids) {
            // the gate is rendered with the Your View inputs: none, nothing to order
            return (ids || []).map(function () { return Date.now(); });
        }""",
        Output({"type": "lab-gate", "k": ALL}, "data"),
        Input("lab-store", "data"),
        State({"type": "lab-gate", "k": ALL}, "id"),
        prevent_initial_call=True,
    )


# ------------------------------------------------- CP9.6-B/C: stages and steppers
STAGE_CLICK_JS = """function(clicks, current) {
    const t = dash_clientside.callback_context.triggered_id;
    if (!t || typeof t !== 'object' || !(clicks || []).some(function (n) { return n; })) {
        return dash_clientside.no_update;  // tabs re-rendered, not clicked
    }
    return t.t === current ? dash_clientside.no_update : t.t;
}"""
STAGE_SHOW_JS = """function(tab, ids) {
    const k = tab || 'identify';
    // charts in a previously hidden stage are sized once it is shown
    setTimeout(function () {
        document.querySelectorAll('.p-' + k + ' .js-plotly-plot').forEach(function (g) {
            try { window.Plotly.Plots.resize(g); } catch (e) { /* not ready yet */ }
        });
        window.dispatchEvent(new Event('resize'));
    }, 30);
    return ['page lab-page stage-' + k,
            (ids || []).map(function (i) { return i.t === k ? 'true' : 'false'; })];
}"""
# − / + : change the box by 0.05 within its limits and with the server's formatting;
# the box change is an ordinary edit (same parsing, ordering and persistence path)
STEP_JS = (
    """function(dec, inc, value) {
    const t = dash_clientside.callback_context.triggered_id;
    if (!t || !(dec || inc)) { return dash_clientside.no_update; }
    const id = typeof t === 'string' ? t : t.type;
    const up = typeof t === 'string' ? t.endsWith('-inc') : t.type === 'cat-inc';
    const goals = typeof t === 'string' && t.startsWith('lab-');
    const lim = goals ? [0, GOALS_MAX] : (typeof t === 'string' ? [-CTX_MAX, CTX_MAX]
                                                                : [-CAT_MAX, CAT_MAX]);
    let v = parseFloat(String(value == null ? '' : value).replace(',', '.'));
    if (!isFinite(v)) { v = 0; }
    v = Math.round((v + (up ? 0.05 : -0.05)) * 100) / 100;
    v = Math.min(Math.max(v, lim[0]), lim[1]);
    if (goals) { return v.toFixed(2); }
    if (Math.abs(v) < 0.005) { return '0.00'; }
    return typeof t === 'string' ? (v > 0 ? '+' : '') + v.toFixed(2) : v.toFixed(2);
}""".replace("GOALS_MAX", str(ADJUST_MAX))
    .replace("CTX_MAX", str(CONTEXT_MAX))
    .replace("CAT_MAX", str(CATEGORY_MAX))
)


def register_stage_callbacks(app: Dash) -> None:
    """The stage tabs (free navigation; every panel stays rendered, so inputs keep their
    values and callbacks keep working) and the − / + steppers of the Evaluate grid."""
    app.clientside_callback(
        STAGE_CLICK_JS,
        Output("lab-tab", "data"),
        Input({"type": "lab-tab", "t": ALL}, "n_clicks"),
        State("lab-tab", "data"),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        STAGE_SHOW_JS,
        Output("lab-page", "className"),
        Output({"type": "lab-tab", "t": ALL}, "aria-selected"),
        Input("lab-tab", "data"),
        State({"type": "lab-tab", "t": ALL}, "id"),
    )
    for box in ("ctx-home", "ctx-away", "lab-home-input", "lab-away-input"):
        app.clientside_callback(
            STEP_JS,
            Output(box, "value", allow_duplicate=True),
            Input(f"{box}-dec", "n_clicks"),
            Input(f"{box}-inc", "n_clicks"),
            State(box, "value"),
            prevent_initial_call=True,
        )
    app.clientside_callback(
        STEP_JS,
        Output({"type": "cat-adj", "cat": MATCH, "side": MATCH}, "value", allow_duplicate=True),
        Input({"type": "cat-dec", "cat": MATCH, "side": MATCH}, "n_clicks"),
        Input({"type": "cat-inc", "cat": MATCH, "side": MATCH}, "n_clicks"),
        State({"type": "cat-adj", "cat": MATCH, "side": MATCH}, "value"),
        prevent_initial_call=True,
    )


RESET_BUTTONS = ("lab-reset",)  # never first in a rebuild's own call
# Every non-pattern input of ``adjust``: a rebuild's mount lists them all as changed,
# which no participant action does (an edit changes one box; reset is one button).
MOUNT_INPUTS = frozenset({"lab-home-input", "lab-away-input", "lab-reset", "ctx-home",
                          "ctx-away"})  # fmt: skip


def unchanged(state: dict | None, prior: dict | None) -> bool:
    """The same numbers (the R3 preserved marker aside): an input that changed nothing."""
    a, b = normalise_state(state), normalise_state(prior)
    a.pop(KEPT_KEY, None)
    b.pop(KEPT_KEY, None)
    return a == b


def is_mount(triggered) -> bool:
    """The call Dash makes when a rebuild's Your View inputs mount: it lists every input
    as changed (``MOUNT_INPUTS``, reset included) - which no participant action does."""
    ids = {str(t.get("prop_id", "")).rsplit(".", 1)[0] for t in triggered or []}
    return ids >= MOUNT_INPUTS


def merged_edit(triggered, r: dict, state: dict):
    """In a rebuild's call made from the current store, the (input id, value) of the
    first input whose value differs from that stored state - a participant's edit Dash
    merged into the call - or None."""
    b = breakdown(baseline_rounded(r), state)
    h, a = b["home"]["final"], b["away"]["final"]
    shown = {
        "lab-home-input": goals2(h), "lab-away-input": goals2(a),
        "ctx-home": signed_text(state["context"]["home"]),
        "ctx-away": signed_text(state["context"]["away"]),
    }  # fmt: skip
    for t in triggered:
        prop = str(t.get("prop_id", ""))
        key, _, attr = prop.rpartition(".")
        if attr != "value":
            continue
        if key.startswith("{"):
            ident = json.loads(key)
            expected = adjustment_text(state["cats"][ident["cat"]][ident["side"]])
        elif key in shown:
            ident, expected = key, shown[key]
        else:
            continue
        if not _same_value(t.get("value"), expected):
            return ident, t.get("value")
    return None


def _same_value(got, expected) -> bool:
    if isinstance(expected, str):
        return str(got) == expected
    try:
        return abs(float(got) - float(expected)) < 1e-9
    except (TypeError, ValueError):
        return False


def _write_back(sent: dict, server: dict) -> dict:
    """ML-01 (CP3A-4B, extended in the CP9.6-B/C refinement): each Your View box is
    written back only when the server's text for it differs from what the browser sent
    in this call - a derived total, a reset, a restore, a reformatted (``-0,4`` to
    ``-0.40``) or rejected entry. A box the server agrees with is left alone: under load
    this response can arrive after further edits to that box or to any other box, and
    writing the older text back would undo them (and the next − / + step would start
    from the older value)."""
    return {k: (no_update if _same_text(sent.get(k), v) else v) for k, v in server.items()}


def _same_text(got, text: str) -> bool:
    return got is not None and str(got) == text


def triggered_edits(triggered) -> list[tuple]:
    """Every (input id, value) in a call, in Dash's order, the ordering gate aside: Dash
    can merge edits made while an earlier one was in flight into one call, and each of
    them is applied (an edit left out would show in its box but not in Your View)."""
    out = []
    for t in triggered or []:
        key, _, attr = str(t.get("prop_id", "")).rpartition(".")
        ident = json.loads(key) if key.startswith("{") else key
        if isinstance(ident, dict) and ident.get("type") == "lab-gate":
            continue
        if attr in ("value", "n_clicks") and ident:
            out.append((ident, t.get("value")))
    return out


def revision(lab) -> int:
    """The Match Lab store's revision (ML-01): raised by every saved Your View change."""
    return int((lab or {}).get("_rev") or 0)


def _triggered() -> frozenset:
    """The ids of every input that triggered the running callback (a new opening can
    arrive with the address and the request together; ``triggered_id`` names only one).
    Empty outside a request (tests) and for the initial call after a page load."""
    try:
        ids = ctx.triggered_prop_ids
    except Exception:  # noqa: BLE001 - called outside a request (tests)
        return frozenset()
    return frozenset(v for v in ids.values() if isinstance(v, str))


def _identity(target) -> tuple | None:
    """A target without its view mode: the same match opened from the same place."""
    if not target:
        return None
    return tuple(target.get(k) for k in ("fixture", "ctx", "round", "fp", "invalid"))


def lab_want(request, target, latest, trigger):
    """The Match Lab target to show (CP3A-4). ``trigger``: the triggering input id(s).

    * A newly opened match (``lab-request`` among the triggers) starts frozen, whatever
      the toggle showed for the previous match.
    * Otherwise the remembered target when it is the match the address names (or the
      address names none), else the address's match.
    * For that same challenge match, any real event takes the mode from the toggle's
      current value: the checkbox is what the participant last chose, while the stored
      target can lag behind a response still in flight (a market change sent during a
      toggle must not reverse it). The initial call after a page load (no event) keeps
      the remembered mode. Research targets never take the flag."""
    triggers = {trigger} if isinstance(trigger, str) else set(trigger or ())
    if "lab-request" in triggers and request:
        return request
    same = not request or _identity(request) == _identity(target)
    want = (target or request) if same else request
    if (triggers and want and want.get("ctx") == "challenge"
            and _identity(want) == _identity(target)):  # fmt: skip
        want = {k: v for k, v in want.items() if k != "latest"}
        if LATEST_VALUE in (latest or []):
            want["latest"] = True
    return want


LAB_MESSAGES = {
    lab_context.NO_TARGET: (
        "No match selected",
        "Choose a match on Home to analyse it here.",
    ),
    lab_context.INVALID: ("This match link is not valid", "Choose a match on Home."),
    lab_context.MISSING: (
        "This match is not available",
        "Its analysis data is not available at the moment. Choose another match in Portfolio "
        "Build.",
    ),
    lab_context.LATEST_MISSING: (
        "Latest data is not available for this match",
        "The latest available data for this match cannot be shown at the moment. Turn off "
        "Use latest available data to see the frozen Weekly Challenge analysis.",
    ),
    lab_context.CHALLENGE_GONE: (
        "This Weekly Challenge match is no longer available",
        "It is not in the published challenge snapshot it was opened from, so it cannot be "
        "analysed with that snapshot's frozen data. Choose a match on Home.",
    ),
}


def lab_message(problem: str | None) -> html.Div:
    """The Match Lab empty state, or a safe explanation (Phase 8 CP3A-3)."""
    title, text = LAB_MESSAGES.get(problem, LAB_MESSAGES[lab_context.NO_TARGET])
    return html.Div(
        [
            html.H2(title, className="ch-h2"),
            html.P(text, className="muted"),
            dcc.Link("Go to Home", href="/", className="ch-btn primary"),
        ],
        className="lab-empty",
        id="lab-empty",
    )


def split_detail(detail):
    """(header, summary, tabs and stage panels; bookmaker market reference): the Weekly
    Challenge selection panel sits between them, and both are shown with Decide."""
    kids = getattr(detail, "children", None)
    if not isinstance(kids, list) or len(kids) < 3:
        return detail, None
    return (
        html.Div(kids[:-1], className=detail.className),
        html.Div(kids[-1:], className=f"{detail.className} detail-ref"),
    )


def research_dates(data) -> tuple[str, str, datetime]:
    """The research list's fixed week (Phase 8 R4, P8-WEEK): (first date, last date,
    now). Today (fixtures that have already kicked off are removed) to the Sunday
    before the next Monday 00:00 SAST; a new week starts each Monday."""
    from .challenge.home import research_week

    now = data.clock()
    _, end = research_week(now)
    first = now.astimezone(data.tz).date()
    last = (end - timedelta(seconds=1)).astimezone(data.tz).date()
    return first.isoformat(), last.isoformat(), now


def week_label(data) -> str:
    from .challenge.home import research_week

    start, end = research_week(data.clock())
    last = end - timedelta(seconds=1)
    return f"{data.local(start, '%a %d %b')} – {data.local(last, '%a %d %b')}"


def header_sort(market: str, key: str, current: str | None) -> str:
    """Clicking 'Kickoff' toggles earliest/latest; clicking the first probability
    header toggles the market's two main outcomes."""
    if key == "kickoff":
        return "kickoff_latest" if current == "kickoff_earliest" else "kickoff_earliest"
    first, second = STAT_PAIR[market]
    return second if current == first else first


def _threshold_value(market: str, direction: str, value: float | None) -> float | None:
    """The Minimum Market Probability as a fraction; 0 (or none) means no minimum. The
    ranking never changes its meaning (Phase 8 CP3A-3)."""
    if value is None:
        return None
    return None if value <= 0 else value / 100


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


EMPTY_WEEK = "No upcoming fixtures are available for research this week. Please check back later."


def results_payload(
    data,
    market,
    leagues,
    start,
    end,
    basis,
    direction,
    threshold,
    page,
    selected=None,
    after: datetime | None = None,
):
    """Pure function behind the results callback (also used by tests). All filters
    apply before ranking and pagination. "All upcoming matches" includes fixtures
    without bookmaker odds (shown as "No odds"); odds are never an eligibility test.
    (Phase 8 R5: the frozen Weekly Challenge view of this list was unreachable from the
    interface and has been removed; the list always shows the latest research data.)"""
    direction = valid_direction(market, direction)
    thr = _threshold_value(market, direction, threshold)
    results = (
        data.filtered(market, leagues, _date(start), _date(end), "overall", direction, thr)
        if leagues
        else []
    )
    if after is not None:  # Phase 8 R4: started fixtures leave the upcoming list
        results = [r for r in results
                   if datetime.fromisoformat(r["fixture"]["kickoff"]) > after]  # fmt: skip
    # selection is the fixture id; cleared when filters remove it from the list
    if selected is not None and selected not in {r["fixture"]["id"] for r in results}:
        selected = None
    pg = paginate(results, page)
    rows = [
        data.row(market, r) | {"value": data.value_cell(market, r, direction, thr)}
        for r in pg.results
    ]
    if not leagues:
        empty = html.Div("Select at least one league to see fixtures.", className="empty")
    elif not results:
        # a genuinely empty research week (no upcoming fixture at all, whatever the
        # filters) is told apart from filters that removed every fixture (record §15.67)
        week = data.filtered(market, None, _date(start), _date(end), "overall", direction, None)
        if after is not None:
            week = [r for r in week if datetime.fromisoformat(r["fixture"]["kickoff"]) > after]
        empty = html.Div(
            "No fixtures match these filters. Try a lower Minimum Market Probability."
            if week
            else EMPTY_WEEK,
            className="empty",
        )
    else:
        empty = None
    label = dict(DIRECTIONS[market])[direction]
    table = results_table(market, direction, rows, selected) if rows else None
    cards = [fixture_card(market, row, selected) for row in rows]
    pager_style = {"display": "none"} if pg.total <= PAGE_SIZE else {}
    return (
        table,
        cards,
        pg.summary,
        f"Ranked by: {label}" if results else "",
        empty,
        f"Page {pg.page} of {pg.pages}",
        pg.page <= 1,
        pg.page >= pg.pages,
        pg.page,
        pager_style,
        selected,
    )


def _header(col: dict, market: str, direction: str) -> html.Th:
    cls = f"col-{col['align']}"
    if not col["sort"]:
        return html.Th(col["label"], className=cls, title=col.get("title"))
    if col["sort"] == "kickoff":
        active = direction in KICKOFF_DIRECTIONS
        arrow = ("▲" if direction == "kickoff_earliest" else "▼") if active else "↕"
    else:
        active = direction in STAT_PAIR[market]
        arrow = "↕" if not active else ("▼" if direction == STAT_PAIR[market][0] else "▲")
    return html.Th(
        html.Button(
            [col["label"], html.Span(f" {arrow}", className="arrow")],
            id={"type": "sort", "key": col["sort"]},
            className="sort-btn" + (" active" if active else ""),
            n_clicks=0,
            title=(col.get("title", "") + " · click to change ranking").lstrip(" ·"),
        ),
        className=cls,
    )


def results_table(
    market: str, direction: str, rows: list[dict], selected: int | None
) -> html.Table:
    cols = columns_for(market, direction)
    body = []
    for row in rows:
        cells = []
        for col in cols:
            cid = col["id"]
            cls = f"col-{col['align']}"
            if cid == "value":
                v = row["value"]
                value = value_lines(v)
                cls += f" value-cell v-{v['cls']} odds-{v['status']}" + outcome_class(v)
                cells.append(html.Td(value, className=cls, title=v["title"]))
                continue
            elif cid == "estimated_goals":
                # Data-quality flags (formerly a separate, usually empty "Data" column)
                if not row["available"]:
                    value = html.Span(
                        "Not in snapshot" if row.get("frozen") else "No model",
                        className="pill subtle",
                        title=row["unavailable_reason"],
                    )
                elif row["limited"]:
                    value = [
                        html.Span("Early season", className="pill warn subtle", title=EARLY_TITLE),
                        " ",
                        row[cid],
                    ]
                else:
                    value = row[cid]
            elif cid.startswith("p_"):
                value = row[cid]
                cls += " strong"
            else:
                value = row[cid]
            cells.append(html.Td(value, className=cls))
        body.append(
            html.Tr(
                cells,
                id={"type": "row", "index": row["id"]},
                n_clicks=0,
                className="row" + (" selected" if row["id"] == selected else ""),
            )
        )
    return html.Table(
        [html.Thead(html.Tr([_header(c, market, direction) for c in cols])), html.Tbody(body)],
        className="results",
    )


def outcome_class(v: dict) -> str:
    """Outcome colour (Home blue, Draw teal, Away amber) for a positive 1X2 pick only;
    negative, zero, missing and stale values keep the neutral style."""
    return f" v-out-{v['outcome']}" if v.get("outcome") and v["cls"] == "pos" else ""


def value_lines(v: dict) -> list:
    """Two compact lines: the highlighted outcome and its market % (or odds for EV)."""
    out = [html.Span(v["main"], className="v-main")]
    if v["sub"]:
        out.append(html.Span(v["sub"], className="v-sub muted small"))
    return out


def fixture_card(market: str, row: dict, selected: int | None) -> html.Button:
    if row["available"]:
        probs = " · ".join(f"{lbl} {row[f'p_{k}']}" for k, lbl in MARKET_KEYS[market])
        metric = f"Est. goals {row['estimated_goals']}"
    else:
        probs = row["unavailable_reason"]
        metric = "Not in the round snapshot" if row.get("frozen") else "No model estimate"
    odds = row["odds"] if row["odds"] in ("No odds", "—") else f"Odds {row['odds']}"
    bottom = [html.Span(odds, className="muted small")]
    if row["odds_status"] == "stale":
        bottom.append(pill("stale odds", "warn subtle"))
    v = row.get("value")
    if v and v.get("pre_change"):  # Option 1B: fresh prices observed before a change
        bottom.append(html.Span("Fixture changed · Not ranked", className="small muted",
                                title=v.get("title")))  # fmt: skip
    elif v and v["status"] == "fresh" and v["main"] not in (None, "—"):
        label = "Best EV" if v["mode"] == "ev" else "Edge"
        text = f"{label}: {v['main']}" + (f" · {v['sub']}" if v["sub"] else "")
        bottom.append(
            html.Span(text, className=f"small card-value v-{v['cls']}" + outcome_class(v))
        )
    if row["limited"]:
        bottom.append(pill("Early season", "warn subtle"))
    return html.Button(
        [
            html.Div(
                [html.Span(row["kickoff"]), html.Span(row["league"], className="pill subtle")],
                className="card-top muted small",
            ),
            html.Div(f"{row['home']} v {row['away']}", className="card-teams"),
            html.Div(
                [
                    html.Span(metric, className="card-metric"),
                    html.Span(probs, className="muted small"),
                ]
            ),
            html.Div(bottom, className="card-bottom"),
        ],
        id={"type": "fx", "index": row["id"]},
        className="fx-card" + (" selected" if row["id"] == selected else ""),
        n_clicks=0,
    )
