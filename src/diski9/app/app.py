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
from datetime import date, timedelta
from pathlib import Path

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from diski9.screener import goal_model as gm
from diski9.screener.rank import DEFAULT_DIRECTION, KICKOFF_DIRECTIONS, VALUE_DIRECTIONS

from . import education, lab_context
from .challenge import lab_persist
from .challenge.callbacks import (
    LAB,
    legacy_redirect,
    nav_links,
    norm_path,
)
from .challenge.callbacks import register as register_challenge
from .challenge.components import page_header
from .challenge.integration import (
    challenge_cell,
    challenge_cells,
    frozen_order,
    frozen_row,
    frozen_universe,
)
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
    category_summary,
    category_total,
    context_summary,
    context_total,
    is_empty,
    lab_outputs,
    normalise_state,
    render_detail,
    signed_text,
    slider_max,
    slider_value,
    starting_point,
    store_adjustment,
    stored_adjustment,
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


def create_app(data: ScreenerData, auth=None) -> Dash:
    """The Dash app. With ``auth`` (an ``AuthRuntime``), sign-in, accounts and the
    account menu are enabled; without it the app runs exactly as before (guests
    only, browser-session prototype)."""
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
    app.layout = lambda: build_shell(data, service)
    register_callbacks(app, data, service)
    register_challenge(app, data, service)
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
                build_layout(data, "all"),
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
            dcc.Store(id="ch-session", storage_type="session"),
            dcc.Store(id="ch-prefs", storage_type="session", data={"source": "market"}),
            dcc.Store(id="ch-flash", storage_type="memory"),
            dcc.Store(id="ch-rendered", storage_type="memory"),
            dcc.Store(id="ch-fxpage", storage_type="memory", data=1),
            dcc.Store(id="d9-adopt", storage_type="session"),
            html.Div(id="adopt-root"),
        ]
    )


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


def build_layout(data: ScreenerData, universe: str = "all") -> html.Div:
    snap = data.snapshot()
    leagues = data.available_leagues()
    today = data.clock().astimezone(data.tz).date()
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
                    # The global Challenge Mode control is not shown (Phase 8 CP3A-2). The
                    # research list is always the latest data ("all"); the Match Lab takes
                    # its context from the link it was opened with (CP3A-3), never from
                    # this value. Kept as the list's internal state.
                    html.Div(
                        [
                            html.Label("Matches"),
                            dcc.RadioItems(
                                id="universe",
                                options=[
                                    {"label": "Weekly Challenge", "value": "challenge"},
                                    {"label": "All upcoming matches", "value": "all"},
                                ],
                                value=universe,
                                className="segmented universe",
                            ),
                        ],
                        className="filter f-matches",
                        style={"display": "none"},
                        hidden=True,
                    ),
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
                    html.Div(
                        [
                            html.Label("Dates"),
                            dcc.DatePickerRange(
                                id="dates",
                                start_date=today,
                                end_date=today + timedelta(days=14),
                                display_format="D MMM",
                                minimum_nights=0,
                                className="dates",
                            ),
                        ],
                        className="filter f-dates",
                    ),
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
                ["← ", "Back to Portfolio Build"],
                href="/",
                className="ch-lab-link lab-back",
                id="lab-back",
            ),  # fmt: skip
            # no page-level calculation time: a frozen analysis was not calculated
            # then; each context states its own times beside the analysis (CP3A-4)
            page_header("Match Lab", f"Times in {data.tz_label}"),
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
            html.Div(id="lab-challenge"),
            html.Div(id="detail-reference", className="detail-holder"),
            html.Footer(footer_text(), className="footer muted small"),
        ],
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
        Input("dates", "start_date"),
        Input("dates", "end_date"),
        Input("direction", "value"),
        Input("threshold", "value"),
        Input("prev", "n_clicks"),
        Input("next", "n_clicks"),
        Input({"type": "row", "index": ALL}, "n_clicks"),
        Input({"type": "fx", "index": ALL}, "n_clicks"),
        Input("universe", "value"),
        State("page", "data"),
        State("selected", "data"),
        State("ch-session", "data"),
    )
    def update_results(
        market,
        leagues,
        start,
        end,
        direction,
        threshold,
        _p,
        _n,
        _rows,
        _cards,
        universe,
        page,
        selected,
        ch_state=None,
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
            selected = int(trig["index"])
        elif trig == "prev":
            page = (page or 1) - 1
        elif trig == "next":
            page = (page or 1) + 1
        else:
            page = 1
        return results_payload(
            data,
            market,
            leagues,
            start,
            end,
            "overall",
            direction,
            threshold,
            page,
            selected,
            challenge=challenge_cells(service, ch_state, market)
            if universe == "challenge"
            else None,
        )

    @app.callback(
        Output("dates", "start_date"),
        Output("dates", "end_date"),
        Input("universe", "value"),
        State("ch-session", "data"),
        prevent_initial_call=True,
    )
    def universe_changed(universe, ch_state):
        """Switching match universe sets a compatible date range: the round snapshot's
        kickoff dates for the Weekly Challenge, the default fortnight otherwise."""
        rng = universe_dates(data, service, ch_state, universe)
        return rng if rng else (no_update, no_update)

    @app.callback(
        Output("detail", "children"),
        Output("detail-reference", "children"),
        Output("lab-store", "data", allow_duplicate=True),
        Output("lab-target", "data"),
        Output("lab-active", "data"),
        Output("lab-latest", "value"),
        Output("lab-latest-wrap", "style"),
        Output("lab-rendered", "data"),
        Input("lab-request", "data"),
        Input("lab-market", "value"),
        Input("url", "pathname"),
        Input("lab-latest", "value"),
        State("lab-target", "data"),
        State("lab-store", "data"),
        prevent_initial_call="initial_duplicate",
    )
    def update_detail(request, market, path, latest, target, lab):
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
        tab restores, and never applies to research matches."""
        trigger = _triggered()
        if norm_path(path) != LAB:
            if "url" in trigger:
                return None, None, no_update, no_update, None, no_update, no_update, None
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
            return lab_message(problem), None, no_update, keep, None, toggle, show, None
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
        body, ref = split_detail(render_detail(r, ov, official, market, data, adj, notice))
        rendered = {"key": lc.key, "rev": revision(lab)}
        return body, ref, new_lab, keep, want, toggle, show, rendered

    @app.callback(
        Output("lab-store", "data"),
        Output("lab-home-slider", "value"),
        Output("lab-home-input", "value"),
        Output("lab-away-slider", "value"),
        Output("lab-away-input", "value"),
        Output("lab-home-slider", "max"),
        Output("lab-away-slider", "max"),
        Output({"type": "cat-adj", "cat": ALL, "side": ALL}, "value"),
        Output({"type": "cat-sum", "cat": ALL}, "children"),
        Output("lab-output", "children"),
        Output("lab-compare", "children"),
        Output("ctx-home", "value"),
        Output("ctx-away", "value"),
        Output("ctx-sum", "children"),
        Output({"type": "cat-slider", "cat": ALL, "side": ALL}, "value"),
        Output("ctx-home-slider", "value"),
        Output("ctx-away-slider", "value"),
        Input("lab-home-slider", "value"),
        Input("lab-home-input", "value"),
        Input("lab-away-slider", "value"),
        Input("lab-away-input", "value"),
        Input("lab-reset", "n_clicks"),
        Input({"type": "cat-adj", "cat": ALL, "side": ALL}, "value"),
        Input("ctx-home", "value"),
        Input("ctx-away", "value"),
        Input("ctx-clear", "n_clicks"),
        Input({"type": "cat-slider", "cat": ALL, "side": ALL}, "value"),
        Input("ctx-home-slider", "value"),
        Input("ctx-away-slider", "value"),
        Input({"type": "lab-gate", "k": ALL}, "data"),
        State("lab-active", "data"),
        State("lab-market", "value"),
        State("lab-store", "data"),
        State("lab-rendered", "data"),
        prevent_initial_call=True,
    )
    def adjust(*args):
        """Sections B, C and D: update this fixture's state for the context shown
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
        restore = False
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
            else:
                restore = True  # rendered from an older store: re-show this one
        if restore:
            state, messages = stored, []
            new_store = no_update
        else:
            prior = stored_adjustment(lab, lc.key, r)
            state, messages = lab_update(r, trig, value, prior)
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
        cat_out = [
            adjustment_text(state["cats"][o["id"]["cat"]][o["id"]["side"]])
            for o in ctx.outputs_list[7]
        ]
        sum_out = [category_summary(state, o["id"]["cat"]) for o in ctx.outputs_list[8]]
        out, compare = lab_outputs(r, market, ov, state, messages)
        base = starting_point(r)["estimated_goals"]
        values = _keep_own_slider(trig, {
            "lab-home-slider": h,
            "lab-away-slider": a,
            "ctx-home-slider": slider_value(state["context"]["home"], CONTEXT_MAX),
            "ctx-away-slider": slider_value(state["context"]["away"], CONTEXT_MAX),
        }, [
            slider_value(state["cats"][o["id"]["cat"]][o["id"]["side"]], CATEGORY_MAX)
            for o in ctx.outputs_list[14]
        ], [o["id"] for o in ctx.outputs_list[14]])  # fmt: skip
        return (
            new_store,
            values["lab-home-slider"],
            goals2(h),
            values["lab-away-slider"],
            goals2(a),
            slider_max(base["home"], h),
            slider_max(base["away"], a),
            cat_out,
            sum_out,
            out,
            compare,
            signed_text(state["context"]["home"]),
            signed_text(state["context"]["away"]),
            context_summary(state),
            values["cat-sliders"],
            values["ctx-home-slider"],
            values["ctx-away-slider"],
        )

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


RESET_BUTTONS = ("lab-reset", "ctx-clear")  # never first in a rebuild's own call


def unchanged(state: dict | None, prior: dict | None) -> bool:
    """The same numbers (the R3 preserved marker aside): an input that changed nothing."""
    a, b = normalise_state(state), normalise_state(prior)
    a.pop(KEPT_KEY, None)
    b.pop(KEPT_KEY, None)
    return a == b


def is_mount(triggered) -> bool:
    """The call Dash makes when a rebuild's Your View inputs mount: it lists every input
    as changed, both reset buttons included - which no participant action does."""
    ids = {str(t.get("prop_id", "")).rsplit(".", 1)[0] for t in triggered or []}
    return {"lab-reset", "ctx-clear"} <= ids


def merged_edit(triggered, r: dict, state: dict):
    """In a rebuild's call made from the current store, the (input id, value) of the
    first input whose value differs from that stored state - a participant's edit Dash
    merged into the call - or None."""
    b = breakdown(baseline_rounded(r), state)
    h, a = b["home"]["final"], b["away"]["final"]
    shown = {
        "lab-home-slider": h, "lab-home-input": goals2(h),
        "lab-away-slider": a, "lab-away-input": goals2(a),
        "ctx-home": signed_text(state["context"]["home"]),
        "ctx-away": signed_text(state["context"]["away"]),
        "ctx-home-slider": slider_value(state["context"]["home"], CONTEXT_MAX),
        "ctx-away-slider": slider_value(state["context"]["away"], CONTEXT_MAX),
    }  # fmt: skip
    for t in triggered:
        prop = str(t.get("prop_id", ""))
        key, _, attr = prop.rpartition(".")
        if attr != "value":
            continue
        if key.startswith("{"):
            ident = json.loads(key)
            cat = state["cats"][ident["cat"]][ident["side"]]
            expected = (slider_value(cat, CATEGORY_MAX) if ident["type"] == "cat-slider"
                        else adjustment_text(cat))  # fmt: skip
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


def _keep_own_slider(trig, sliders: dict, cats: list, cat_ids: list) -> dict:
    """ML-01 (CP3A-4B), rapid successive changes: an edit made with a slider does not
    write that slider back. The browser already holds its newest value, and under load
    this response can arrive after further steps, which writing back would undo (the
    next step would then start from the older value). Its box and every derived value
    are still updated; text boxes keep their server formatting."""
    out = dict(sliders)
    if isinstance(trig, str) and trig in out:
        out[trig] = no_update
    out["cat-sliders"] = [no_update if i == trig else v for i, v in zip(cat_ids, cats, strict=True)]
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
        "Choose a match in Portfolio Build to analyse it here.",
    ),
    lab_context.INVALID: ("This match link is not valid", "Choose a match in Portfolio Build."),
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
        "analysed with that snapshot's frozen data. Choose a match in Portfolio Build.",
    ),
}


def lab_message(problem: str | None) -> html.Div:
    """The Match Lab empty state, or a safe explanation (Phase 8 CP3A-3)."""
    title, text = LAB_MESSAGES.get(problem, LAB_MESSAGES[lab_context.NO_TARGET])
    return html.Div(
        [
            html.H2(title, className="ch-h2"),
            html.P(text, className="muted"),
            dcc.Link("Go to Portfolio Build", href="/", className="ch-btn primary"),
        ],
        className="lab-empty",
        id="lab-empty",
    )


def split_detail(detail):
    """(header + Match Lab, bookmaker reference + footnote): the Weekly Challenge
    selection panel sits between them, after the participant has formed Your View."""
    kids = getattr(detail, "children", None)
    if not isinstance(kids, list) or len(kids) < 3:
        return detail, None
    return (
        html.Div(kids[:2], className=detail.className),
        html.Div(kids[2:], className=f"{detail.className} detail-ref"),
    )


def universe_dates(data, service, ch_state, universe: str):
    """(start, end) dates in local time for a match universe, or None to keep."""
    today = data.clock().astimezone(data.tz).date()
    if universe != "challenge":
        return today, today + timedelta(days=14)
    snap = (challenge_cells(service, ch_state, "1X2") or {}).get("snapshot")
    if snap is None or not snap.fixtures:
        return None
    days = [f.kickoff.astimezone(data.tz).date() for f in snap.fixtures]
    return min(days), max(days)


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
    challenge: dict | None = None,
):
    """Pure function behind the results callback (also used by tests). All filters
    apply before ranking and pagination. "All upcoming matches" includes fixtures
    without bookmaker odds (shown as "No odds"); odds are never an eligibility test.

    ``challenge`` (the Weekly Challenge view) restricts the list to the frozen
    Challenge pool and shows its frozen reference odds and portfolio markers."""
    direction = valid_direction(market, direction)
    thr = _threshold_value(market, direction, threshold)
    if challenge is not None:
        # The Weekly Challenge universe is exactly the round snapshot's fixtures. Its
        # probabilities, estimated goals, market probabilities, odds, edge and EV, and
        # every ranking and minimum-probability filter, come from the frozen snapshot
        # - never from the live model cache or live odds.
        results = (
            frozen_order(
                challenge,
                frozen_universe(data, challenge, market, leagues, _date(start), _date(end)),
                market,
                direction,
                thr,
            )
            if leagues
            else []
        )
    else:
        results = (
            data.filtered(market, leagues, _date(start), _date(end), "overall", direction, thr)
            if leagues
            else []
        )
    # selection is the fixture id; cleared when filters remove it from the list
    if selected is not None and selected not in {r["fixture"]["id"] for r in results}:
        selected = None
    pg = paginate(results, page)
    if challenge is not None:
        mode = "ev" if direction == "ev" else "edge"
        rows = [
            frozen_row(challenge, market, data.row(market, r), r)
            | {"value": challenge_cell(challenge, market, r["fixture"]["id"], mode, thr)}
            for r in pg.results
        ]
    else:
        rows = [
            data.row(market, r) | {"value": data.value_cell(market, r, direction, thr)}
            for r in pg.results
        ]
    if not leagues:
        empty = html.Div("Select at least one league to see fixtures.", className="empty")
    elif challenge is not None and not results:
        empty = html.Div(
            challenge.get("message")
            or "No Weekly Challenge matches fit these filters. Switch to All upcoming matches "
            "to analyse every fixture.",
            className="empty",
        )
    elif not results:
        empty = html.Div(
            "No fixtures match these filters. Try a wider date range or a lower Minimum "
            "Market Probability.",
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
    if v.get("picked"):  # Weekly Challenge view: this match's pick in the portfolio
        out.append(
            html.Span(
                [icon("check", "ic-sm"), f"Your pick: {v['picked']}"],
                className="v-pick small",
            )
        )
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
    if v and v["status"] == "fresh" and v["main"] not in (None, "—"):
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
