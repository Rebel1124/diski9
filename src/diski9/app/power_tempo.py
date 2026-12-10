"""Match Lab Power & Tempo card (CP9.6-B).

Every number and every descriptor comes from the accepted ratings service
(``screener.ratings``) and the cached Goal Model payload; this module only selects,
words and draws them (C3-A §6: "the UI computes nothing"). It never adjusts estimated
goals and never implies that Power or Tempo should be applied again.

Presentation follows the owner's progressive disclosure (CP9.6-A acceptance):
Level 1 essentials by default, Level 2 short contextual help (native ``<details>``
popovers: mouse, keyboard and touch), Level 3 technical detail in collapsed sections.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any

import plotly.graph_objects as go
from dash import dcc, html
from sqlalchemy import select

from diski9.db.schema import fixtures
from diski9.leagues import COMPETITIONS
from diski9.screener import goal_model as gm
from diski9.screener import ratings as rt

from .education import info

HOME, AWAY = "#60a5fa", "#e5ae52"  # the Match Lab outcome colours (--out-home, --out-away)
BG, GRID, TEXT, MUTED, OTHER = "#1b232d", "#2a3441", "#e6edf3", "#8b98a5", "#5b6675"
LEARN_POWER, LEARN_TEMPO, LEARN_BOTH = "tg-power", "tg-tempo", "tg-power-tempo"
CARD_ID = "pt-card"

# Client-side toggles (no server round trip): the mobile history metric and the table sort.
HISTORY_TOGGLE_JS = "function(v) { return 'pt-hist-grid show-' + (v || 'power'); }"
TABLE_TOGGLE_JS = "function(v) { return 'pt-table-wrap sort-' + (v || 'power'); }"
MOVE_TOGGLE_JS = "function(v) { return 'pt-move show-' + (v || 'power'); }"


def register(app) -> None:
    from dash import Input, Output

    app.clientside_callback(
        HISTORY_TOGGLE_JS, Output("pt-history", "className"), Input("pt-history-metric", "value")
    )
    app.clientside_callback(
        TABLE_TOGGLE_JS, Output("pt-table", "className"), Input("pt-table-sort", "value")
    )
    app.clientside_callback(
        MOVE_TOGGLE_JS, Output("pt-move", "className"), Input("pt-move-metric", "value")
    )


POWER_HELP = (
    "Power is a team's underlying scoring strength according to our model: how strongly it "
    "outscores its opponents this season, compared with the rest of its league."
)
TEMPO_HELP = (
    "Tempo is the scoring environment around a team's matches: whether they tend to have "
    "more or fewer goals than a typical match in the league. It is not playing speed, "
    "pressing, possession or style."
)
SCORE_HELP = (
    "Scores are league-relative: 50 is this league's average, 60 is clearly above it and "
    "40 clearly below. They are positions, not percentages or chances, and can't be "
    "compared between leagues."
)
INCLUDED = "Already included in the estimated goals above; not a reason to adjust them again."


# ======================================================================= view model
_CACHE: OrderedDict = OrderedDict()
_LOCK = threading.Lock()
_CACHE_MAX = 64


def _cutoff(payload: dict | None, now: datetime) -> datetime:
    raw = (payload or {}).get("cutoff")
    try:
        return datetime.fromisoformat(str(raw)) if raw else now
    except ValueError:
        return now


def view_model(engine, fixture_id: int, payload: dict | None, now: datetime) -> dict:
    """The card's data, read in ONE read transaction (design §5.4) and cached by the
    fixture, its cached-payload identity and the cutoff."""
    cutoff = _cutoff(payload, now)
    key = (str(engine.url), fixture_id, (payload or {}).get("inputs_hash"), cutoff.isoformat())
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    vm = _compute(engine, fixture_id, payload, cutoff)
    with _LOCK:
        _CACHE[key] = vm
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)
    return vm


def _compute(engine, fixture_id, payload, cutoff) -> dict:
    with engine.connect() as conn:
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
        if row is None:
            return {"status": "unavailable", "message": "Ratings are not available for this match."}
        if row.competition_id in gm.UEFA_COMPETITIONS:
            return {"status": "unavailable", "message": rt.REASONS["european_competition"]}
        snap = rt.read_snapshot(conn, row.competition_id, row.season)
        envs = _environment_snapshots(conn, cutoff)
    lg = rt.league_ratings(snap, cutoff)
    home, away = rt.team(lg, row.home_team_id), rt.team(lg, row.away_team_id)
    vm: dict[str, Any] = {
        "status": "ok",
        "league": lg,
        "home": home,
        "away": away,
        "home_name": snap.store.team_names.get(row.home_team_id, "Home"),
        "away_name": snap.store.team_names.get(row.away_team_id, "Away"),
        "environments": rt.league_scoring_environments(envs, cutoff),
    }
    lr = lg["league_rates"]
    if not lr["available"]:
        reason = lr["reason"] or "competition_matches_insufficient"
        msg = rt.REASONS.get(reason, rt.REASONS["invalid_inputs"])
        if reason == "competition_matches_insufficient":
            msg = msg.rstrip(".") + f" (currently {lr['matches']})."
        return {**vm, "status": "unavailable", "message": msg}
    std = lg["standardisation"]["power"]
    scores_missing = not (std["available"] and lg["standardisation"]["tempo"]["available"])
    if home is None or away is None or not lg["ratings_available"] or scores_missing:
        reason = (
            lg["ratings_reason"]
            or (std["reason"] if scores_missing else None)
            or "team_matches_insufficient"
        )
        msg = rt.REASONS.get(reason, rt.REASONS["invalid_inputs"])
        if reason == "population_incomplete":
            waiting = lg["population"]["members_m"] - lg["population"]["rated_n"]
            msg = msg.rstrip(".") + f" ({waiting} still to qualify)."
        vm.update(status="scores_unavailable", message=msg)
        return vm
    vm["matchup"] = rt.matchup(lg, row.home_team_id, row.away_team_id, payload)
    vm["history"] = {
        "home": rt.team_history(snap, row.home_team_id, cutoff),
        "away": rt.team_history(snap, row.away_team_id, cutoff),
    }
    return vm


def _environment_snapshots(conn, cutoff) -> list:
    """Every domestic league's current season, read in the same transaction (U4)."""
    from diski9.db.schema import seasons

    out = []
    for comp in sorted(COMPETITIONS):
        if comp in gm.UEFA_COMPETITIONS:
            continue
        season = conn.execute(
            select(seasons.c.year)
            .where(seasons.c.competition_id == comp)
            .order_by(seasons.c.is_current.desc(), seasons.c.year.desc())
            .limit(1)
        ).scalar()
        if season is not None:
            out.append(rt.read_snapshot(conn, comp, season))
    return out


# ======================================================================= wording
POSITION_SHORT = {
    "well_below": "well below average",
    "below": "below average",
    "around": "around average",
    "above": "above average",
    "well_above": "well above average",
}


def tempo_influence(desc: dict) -> str:
    """Level 1 wording for a team's Tempo effect, from the service's magnitude band."""
    direction = {"increase": "higher", "decrease": "lower"}.get(desc["direction"])
    if direction is None:
        return "Neutral scoring influence"
    size = {"negligible": "Slightly", "modest": "Moderately", "notable": "Clearly"}
    return f"{size[desc['category']]} {direction}-scoring influence"


def _who(side: str | None, home: str, away: str) -> str | None:
    return {"home": home, "away": away}.get(side or "")


def matchup_story(m: dict, home: str, away: str, h: dict, a: dict) -> list[str]:
    """Level 1: a short football story from the service's descriptors (State A only).
    Wording only; the categories, directions and ratios are the service's."""
    d = m["descriptors"]
    pdx = d["power_difference"]
    stronger = _who(pdx["favoured"], home, away)
    if stronger is None:
        first = "The teams have similar underlying scoring strength"
    else:
        adverb = "clearly " if pdx["category"] == "strong_power_edge" else ""
        first = f"{stronger} have {adverb}the stronger underlying scoring strength"
    dv = m["dominance_venue"]  # expected goals ratio with venue (home / away)
    balance = rt.power_difference_descriptor(dv)  # the same bands, venue included
    even = balance["category"] == "evenly_matched"
    if pdx["favoured"] == "away":
        if even:
            first += f", but {home}'s home advantage makes the contest more evenly matched."
        elif dv > 1:
            first += f", but {home}'s home advantage tips the balance their way."
        else:
            first += f", and they remain ahead even with {home}'s home advantage."
    elif pdx["favoured"] == "home":
        first += ", and home advantage adds to that."
    elif not even and dv > 1:
        first += f", and home advantage gives {home} the edge."
    else:
        first += ", and home advantage makes little difference to the balance."
    out = [first]
    te = d["matchup_tempo_effect"]
    size = {"negligible": "negligible", "modest": "modest", "notable": "noticeable"}[te["category"]]
    ht, at = h["descriptors"]["tempo_position"], a["descriptors"]["tempo_position"]
    high = {"above", "well_above"}
    low = {"below", "well_below"}
    contrasting = (ht["category"] in high and at["category"] in low) or (
        ht["category"] in low and at["category"] in high
    )
    lead = "Despite their contrasting Tempo scores, the" if contrasting else "The"
    out.append(f"{lead} overall Tempo influence on this match is {size}.")
    ft = d["fixture_total"]
    kind = {
        "typical": "a fairly typical",
        "higher_scoring": "a higher-scoring than usual",
        "lower_scoring": "a lower-scoring than usual",
    }[ft["category"]]
    if ft["borderline"]:
        kind = "a close to typical"
    s = f"The model expects {kind} scoring environment for this league"
    if ft["category"] != "typical" and abs(m["strength_total_multiplier"] - 1) > abs(
        m["matchup_tempo_multiplier"] - 1
    ):
        s += ", mainly because of the difference in strength rather than Tempo"
    out.append(s + ".")
    return out


# ======================================================================= charts
def _base(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        font={"color": TEXT, "size": 12},
        height=height,
        margin={"l": 44, "r": 12, "t": 10, "b": 40},
        showlegend=False,
        hoverlabel={"bgcolor": "#0d1117", "bordercolor": GRID, "font": {"color": TEXT}},
        dragmode=False,
    )
    axis = {
        "gridcolor": GRID,
        "zeroline": False,
        "fixedrange": True,
        "color": MUTED,
        "tickfont": {"color": MUTED},
    }
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    return fig


def _range(values: list[float]) -> list[float]:
    """Dynamic axis range that always includes 50 and every point."""
    lo, hi = min([*values, 50.0]), max([*values, 50.0])
    pad = max(3.0, (hi - lo) * 0.08)
    return [lo - pad, hi + pad]


def scatter_figure(vm: dict) -> go.Figure:
    lg, h, a = vm["league"], vm["home"], vm["away"]
    teams = lg["teams"]
    others = [t for t in teams if t["team_id"] not in (h["team_id"], a["team_id"])]

    def hover(t):
        d = t["display"]
        return (
            f"<b>{t['team_name']}</b><br>Power {d['power_score']} · {d['power_rank']}"
            f"<br>Tempo {d['tempo_score']} · {d['tempo_rank']}"
            f"<br>{tempo_influence(t['descriptors']['tempo_effect'])}"
        )

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[t["tempo_score"] for t in others],
            y=[t["power_score"] for t in others],
            mode="markers",
            marker={"size": 9, "color": OTHER},
            hovertext=[hover(t) for t in others],
            hoverinfo="text",
            name="Other teams",
        )
    )
    for t, colour in ((h, HOME), (a, AWAY)):
        fig.add_trace(
            go.Scatter(
                x=[t["tempo_score"]],
                y=[t["power_score"]],
                mode="markers+text",
                marker={"size": 15, "color": colour, "line": {"color": "#0d1117", "width": 2}},
                text=[t["team_name"]],
                textposition="top center",
                textfont={"color": colour, "size": 13},
                hovertext=[hover(t)],
                hoverinfo="text",
                name=t["team_name"],
            )
        )
    xs = [t["tempo_score"] for t in teams]
    ys = [t["power_score"] for t in teams]
    _base(fig, 380)
    fig.update_xaxes(
        title={"text": "Tempo score (higher-scoring →)", "font": {"color": MUTED}}, range=_range(xs)
    )
    fig.update_yaxes(
        title={"text": "Power score (stronger →)", "font": {"color": MUTED}}, range=_range(ys)
    )
    for kw in (
        {"x0": 50, "x1": 50, "y0": 0, "y1": 1, "xref": "x", "yref": "paper"},
        {"y0": 50, "y1": 50, "x0": 0, "x1": 1, "yref": "y", "xref": "paper"},
    ):
        fig.add_shape(type="line", line={"color": "#6b7785", "dash": "dash", "width": 1}, **kw)
    return fig


def history_figure(vm: dict, metric: str) -> go.Figure:
    """One line per team over its own last five league matches (oldest to latest)."""
    fig = go.Figure()
    values: list[float] = []
    for side, colour in (("home", HOME), ("away", AWAY)):
        h = vm["history"][side]
        pts = h.get("points", [])
        xs, ys, tips = [], [], []
        for i, p in enumerate(pts, 1):
            xs.append(i)
            rated = p.get("status") == "rated"
            ys.append(p[f"{metric}_score"] if rated else None)
            if rated:
                values.append(p[f"{metric}_score"])
            when = datetime.fromisoformat(str(p["kickoff"])).strftime("%d %b")
            venue = "v" if p["venue"] == "home" else "at"
            line = (
                f"{p['display'][f'{metric}_score']} · {p['display'][f'{metric}_rank']}"
                if rated
                else "not yet rated"
            )
            tips.append(
                f"<b>{h.get('team_name')}</b> · {when}<br>{venue} {p['opponent']} "
                f"{p['score']} ({p['result']})<br>{metric.title()} {line}"
            )
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="lines+markers",
                connectgaps=False,
                line={"color": colour, "width": 2.5},
                marker={"size": 7, "color": colour},
                hovertext=tips,
                hoverinfo="text",
                name=h.get("team_name"),
            )
        )
    _base(fig, 230)
    fig.update_xaxes(
        tickmode="array",
        tickvals=[1, 2, 3, 4, 5],
        ticktext=["oldest", "", "", "", "latest"],
        range=[0.6, 5.4],
    )
    fig.update_yaxes(range=_range(values or [50.0]))
    fig.add_shape(
        type="line",
        x0=0,
        x1=1,
        xref="paper",
        y0=50,
        y1=50,
        yref="y",
        line={"color": "#6b7785", "dash": "dash", "width": 1},
    )
    return fig


GRAPH_CONFIG = {"displayModeBar": False, "responsive": True, "scrollZoom": False}


# ======================================================================= components
def _help(text: str, label: str, anchor: str | None = None) -> html.Details:
    body: list = [html.P(text)]
    if anchor:
        body.append(
            dcc.Link(
                "Learn more in Training Ground", href=f"/learn#{anchor}", className="tg-learn-link"
            )
        )
    return info(body, label, "term-info")  # viewport-clamped popover (diski9.js)


def _metric(label: str, team: dict, metric: str, extra=None) -> html.Div:
    d = team["display"]
    pos = team["descriptors"][f"{metric}_position"]
    return html.Div(
        [
            html.Span(label, className="pt-metric-label"),
            html.Span(d[f"{metric}_score"], className="pt-score"),
            html.Span(
                f"{d[f'{metric}_rank']} · {POSITION_SHORT[pos['category']]}", className="pt-rank"
            ),
            extra,
        ],
        className="pt-metric",
    )


TEMPO_SIZE = {"negligible": "a very small", "modest": "a modest", "notable": "a noticeable"}


def tempo_help_text(team: dict, name: str) -> str:
    """Level 2 wording for a team's Tempo: a model-derived effect on estimated goals (not
    an observed goals statistic), from the service's effect, direction and magnitude band."""
    desc = team["descriptors"]["tempo_effect"]
    if desc["direction"] == "none":
        return f"{name}'s Tempo is neutral: it does not change the model's estimated goals."
    eff = team["display"]["team_tempo_effect_pct"].lstrip("+-")
    verb = "increases" if desc["direction"] == "increase" else "reduces"
    return (
        f"{name}'s Tempo {verb} the model's estimated goals for both teams by approximately "
        f"{eff}, compared with neutral Tempo, all else being equal. This is "
        f"{TEMPO_SIZE[desc['category']]} effect and is already included in the estimated goals."
    )


def _tempo_extra(team: dict, name: str) -> html.Span:
    return html.Span(
        [
            tempo_influence(team["descriptors"]["tempo_effect"]),
            info(
                html.P(tempo_help_text(team, name)), f"What does {name}'s Tempo mean?", "term-info"
            ),
        ],
        className="pt-influence",
    )


def _team_card(team: dict, side: str) -> html.Div:
    name = team["team_name"]
    return html.Div(
        [
            html.Div(
                [
                    html.Span(name, className="pt-team-name"),
                    html.Span("Home" if side == "home" else "Away", className="muted small"),
                ],
                className="pt-team-head",
            ),
            html.Div(
                [
                    _metric("Power", team, "power"),
                    _metric("Tempo", team, "tempo", _tempo_extra(team, name)),
                ],
                className="pt-metrics",
            ),
        ],
        className=f"pt-team pt-{side}",
    )


def _story(vm: dict) -> html.Div:
    m = vm.get("matchup") or {}
    if not m.get("available"):
        reason = m.get("reason") or "matchup_requires_state_a_baseline"
        return html.P(
            rt.REASONS.get(reason, rt.REASONS["matchup_requires_state_a_baseline"]),
            className="pt-story-unavailable muted",
        )
    lines = matchup_story(m, vm["home_name"], vm["away_name"], vm["home"], vm["away"])
    return html.Div(
        [
            html.Div("How they compare", className="pt-kicker"),
            html.P(" ".join(lines), className="pt-story"),
            html.P(
                "Descriptive only: Power and Tempo help you spot matches worth a closer "
                "look. They are already part of the estimated goals and don't change "
                "them.",
                className="muted small",
            ),
        ],
        className="pt-compare",
    )


def _legend(vm: dict) -> html.Span:
    return html.Span(
        [
            html.Span(
                [html.Span(className="pt-dot pt-dot-home"), vm["home"]["team_name"]],
                className="pt-legend-item",
            ),
            html.Span(
                [html.Span(className="pt-dot pt-dot-away"), vm["away"]["team_name"]],
                className="pt-legend-item",
            ),
        ],
        className="pt-legend",
        **{"aria-label": "Chart colours"},
    )


def _history_block(vm: dict) -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Span("Last five matches", className="pt-chart-title"),
                    _legend(vm),
                    dcc.RadioItems(
                        id="pt-history-metric",
                        options=[
                            {"label": "Power", "value": "power"},
                            {"label": "Tempo", "value": "tempo"},
                        ],
                        value="power",
                        inline=True,
                        className="pt-toggle",
                    ),
                ],
                className="pt-chart-head",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div("Power score", className="pt-chart-sub"),
                            dcc.Graph(
                                figure=history_figure(vm, "power"),
                                config=GRAPH_CONFIG,
                                className="pt-graph",
                            ),
                        ],
                        className="pt-hist pt-hist-power",
                    ),
                    html.Div(
                        [
                            html.Div("Tempo score", className="pt-chart-sub"),
                            dcc.Graph(
                                figure=history_figure(vm, "tempo"),
                                config=GRAPH_CONFIG,
                                className="pt-graph",
                            ),
                        ],
                        className="pt-hist pt-hist-tempo",
                    ),
                ],
                id="pt-history",
                className="pt-hist-grid show-power",
            ),
            html.P(
                "Each team's own last five league matches, so the dates differ. Scores are "
                "relative to the league at each date (reconstructed from stored results). "
                "Tap or hover a point for the match.",
                className="muted small",
            ),
        ],
        className="pt-panel",
    )


def _scatter_block(vm: dict) -> html.Div:
    h, a = vm["home"], vm["away"]
    label = (
        f"League Power and Tempo: {h['team_name']} Power {h['display']['power_score']}, "
        f"Tempo {h['display']['tempo_score']}; {a['team_name']} Power "
        f"{a['display']['power_score']}, Tempo {a['display']['tempo_score']}."
    )
    return html.Div(
        [
            html.Div(
                [
                    html.Span("League Power & Tempo", className="pt-chart-title"),
                    _help(
                        "Each dot is a team in this league. Higher means more Power; "
                        "further right means a higher-scoring environment. The dashed "
                        "lines mark the league average of 50. Tempo differences can look "
                        "larger than their effect on goals.",
                        "How to read this chart",
                        LEARN_BOTH,
                    ),
                ],
                className="pt-chart-head",
            ),
            html.Div(
                dcc.Graph(figure=scatter_figure(vm), config=GRAPH_CONFIG, className="pt-graph"),
                role="img",
                **{"aria-label": label},
            ),
            html.P(
                f"{vm['league']['competition']} {vm['league']['season_label']} · "
                f"{vm['league']['population']['rated_n']} rated teams · tap or hover a dot "
                "for the team.",
                className="muted small",
            ),
        ],
        className="pt-panel",
    )


# ---------------------------------------------------------------- level 3 sections
def _table(vm: dict, sort: str = "power") -> html.Table:
    teams = sorted(vm["league"]["teams"], key=lambda t: (t[f"{sort}_rank"], t["team_name"]))
    ids = {vm["home"]["team_id"]: "pt-row-home", vm["away"]["team_id"]: "pt-row-away"}
    rows = [
        html.Tr(
            [
                html.Td(t["team_name"]),
                html.Td(
                    f"{t['display']['power_score']} ({t['display']['power_rank'].split(' ')[0]})"
                ),
                html.Td(
                    f"{t['display']['tempo_score']} ({t['display']['tempo_rank'].split(' ')[0]})"
                ),
                html.Td(str(t["played"])),
            ],
            className=ids.get(t["team_id"], ""),
        )
        for t in teams
    ]
    not_rated = vm["league"].get("not_rated") or []
    if not_rated:
        names = ", ".join(
            str(x.get("team_name", x)) if isinstance(x, dict) else str(x) for x in not_rated
        )
        rows.append(html.Tr(html.Td(f"Not yet rated: {names}", colSpan=4, className="muted")))
    return html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th("Team"),
                        html.Th("Power (rank)"),
                        html.Th("Tempo (rank)"),
                        html.Th("Matches"),
                    ]
                )
            ),
            html.Tbody(rows),
        ],
        className="pt-table",
    )


def _table_section(vm: dict) -> html.Details:
    return html.Details(
        [
            html.Summary("League table by Power and Tempo"),
            dcc.RadioItems(
                id="pt-table-sort",
                options=[
                    {"label": "Sort by Power", "value": "power"},
                    {"label": "Sort by Tempo", "value": "tempo"},
                ],
                value="power",
                inline=True,
                className="pt-toggle",
            ),
            html.Div(
                [
                    html.Div(_table(vm, "power"), className="pt-sort-power"),
                    html.Div(_table(vm, "tempo"), className="pt-sort-tempo"),
                ],
                id="pt-table",
                className="pt-table-wrap sort-power",
            ),
            html.P(
                "Ranks use unrounded ratings, so two teams showing the same score can rank "
                "differently.",
                className="muted small",
            ),
        ],
        className="pt-more",
    )


def _lse_section(vm: dict) -> html.Details:
    lr = vm["league"]["league_rates"]
    width = min(100.0, lr["league_scoring_baseline"] / 4.0 * 100)
    return html.Details(
        [
            html.Summary(
                f"League scoring environment: {lr['display']['league_scoring_baseline']} "
                "average goals per match"
            ),
            html.Div(
                [
                    html.Div(className="pt-bar-fill", style={"width": f"{width:.1f}%"}),
                    html.Div(className="pt-bar-ref", style={"left": "62.5%"}),
                ],
                className="pt-bar",
                role="img",
                **{
                    "aria-label": f"{lr['display']['league_scoring_baseline']} goals per "
                    "match; reference line at 2.5"
                },
            ),
            html.P(
                f"{vm['league']['competition']}, {vm['league']['season_label']}: "
                f"{lr['matches']} eligible matches; home teams score "
                f"{lr['display']['home_rate']} and away teams {lr['display']['away_rate']} "
                "per match on average. The line marks 2.5 goals for reference."
            ),
            html.P(lr["note"], className="muted small"),
        ],
        className="pt-more",
    )


def _environments_section(vm: dict) -> html.Details:
    env = vm["environments"]
    comp = vm["league"]["competition_id"]
    rows = []
    for e in env["entries"]:
        if e["available"]:
            width = min(100.0, e["league_scoring_baseline"] / 4.0 * 100)
            bar = html.Div(
                [
                    html.Div(className="pt-bar-fill", style={"width": f"{width:.1f}%"}),
                    html.Div(className="pt-bar-ref", style={"left": "62.5%"}),
                ],
                className="pt-bar",
            )
            value = e["display"]["league_scoring_baseline"]
        else:
            bar, value = (
                html.Span(
                    rt.REASONS.get(e["reason"] or "", "Not available yet"), className="muted small"
                ),
                "–",
            )
        rows.append(
            html.Div(
                [
                    html.Span(e["competition"], className="pt-env-name"),
                    bar,
                    html.Span(value, className="pt-env-value"),
                ],
                className="pt-env-row" + (" pt-env-this" if e["competition_id"] == comp else ""),
            )
        )
    return html.Details(
        [
            html.Summary("Scoring across leagues"),
            html.Div(rows, className="pt-env"),
            html.P(env["note"] + " " + env["excluded"], className="muted small"),
        ],
        className="pt-more",
    )


def _kv(label: str, value: str) -> html.Div:
    return html.Div([html.Span(label, className="muted"), html.Span(value)], className="pt-kv")


def _movement_rows(h: dict, metric: str) -> list:
    """One row per history point: the service's score, rank, change split (team rating
    against league movement) and movement template for ``metric`` (power or tempo)."""
    out = []
    for p in h.get("points", []):
        when = datetime.fromisoformat(str(p["kickoff"])).strftime("%d %b")
        venue = "v" if p["venue"] == "home" else "at"
        match = html.Td(f"{venue} {p['opponent']} {p['score']}")
        if p.get("status") != "rated":
            out.append(
                html.Tr(
                    [html.Td(when), match, html.Td("not yet rated", colSpan=3, className="muted")]
                )
            )
            continue
        ch = p.get("change")
        if ch:
            cd = ch["display"]
            change = (
                f"{cd[f'{metric}_score']} (team {cd[f'{metric}_team_effect']}, "
                f"league {cd[f'{metric}_league_effect']})"
            )
            text = ch["movement"][metric]["text"]
        else:
            change, text = "–", "First rated point"
        d = p["display"]
        out.append(
            html.Tr(
                [
                    html.Td(when),
                    match,
                    html.Td(f"{d[f'{metric}_score']} ({d[f'{metric}_rank']})"),
                    html.Td(change),
                    html.Td(text),
                ]
            )
        )
    return out


def _movement_table(hist: dict, metric: str) -> html.Div:
    head = ["Date", "Match", metric.title(), "Change", "What happened"]
    return html.Div(
        [
            html.Div(
                f"How {hist.get('team_name')}'s {metric.title()} score moved", className="pt-kicker"
            ),
            html.Div(
                html.Table(
                    [
                        html.Thead(html.Tr([html.Th(x) for x in head])),
                        html.Tbody(_movement_rows(hist, metric)),
                    ],
                    className="pt-table",
                ),
                className="pt-table-wrap",
            ),
        ],
        className=f"pt-move-{metric}",
    )


def _movement_section(vm: dict) -> html.Div:
    """Power and Tempo movement tables behind one compact client-side switch."""
    return html.Div(
        [
            dcc.RadioItems(
                id="pt-move-metric",
                options=[
                    {"label": "Power movements", "value": "power"},
                    {"label": "Tempo movements", "value": "tempo"},
                ],
                value="power",
                inline=True,
                className="pt-toggle pt-toggle-always",
            ),
            html.Div(
                [
                    _movement_table(vm["history"][side], metric)
                    for metric in ("power", "tempo")
                    for side in ("home", "away")
                ],
                id="pt-move",
                className="pt-move show-power",
            ),
        ]
    )


def _technical_section(vm: dict) -> html.Details:
    lg, h, a = vm["league"], vm["home"], vm["away"]
    std = lg["standardisation"]
    m = vm.get("matchup") or {}
    kids: list = [
        html.Div(
            [
                _kv(
                    f"Raw Power: {h['team_name']} / {a['team_name']}",
                    f"{h['display']['raw_power']} / {a['display']['raw_power']}",
                ),
                _kv(
                    f"Raw Tempo: {h['team_name']} / {a['team_name']}",
                    f"{h['display']['raw_tempo']} / {a['display']['raw_tempo']}",
                ),
                _kv(
                    "Team Tempo effects",
                    f"{h['display']['team_tempo_effect_pct']} / "
                    f"{a['display']['team_tempo_effect_pct']}",
                ),
                _kv(
                    "League mean and standard deviation, Power",
                    f"{std['power']['display']['mean']} / {std['power']['display']['sd']}",
                ),
                _kv(
                    "League mean and standard deviation, Tempo",
                    f"{std['tempo']['display']['mean']} / {std['tempo']['display']['sd']}",
                ),
            ],
            className="pt-kv-grid",
        ),
    ]
    if m.get("available"):
        md = m["display"]
        kids.append(
            html.Div(
                [
                    _kv("Power ratio before venue (home ÷ away)", md["power_ratio"]),
                    _kv("Venue ratio (league home ÷ away scoring)", md["venue_ratio"]),
                    _kv("Expected goals ratio with venue", md["dominance_venue"]),
                    _kv("Combined Tempo effect", md["matchup_tempo_effect_pct"]),
                    _kv("Model total against league average", md["fixture_total_vs_league"]),
                    _kv(
                        "Estimated goals (quoted, not recalculated)",
                        f"{md['lambda_home']} – {md['lambda_away']}",
                    ),
                ],
                className="pt-kv-grid",
            )
        )
        kids.append(
            html.P(
                "The combined Tempo effect multiplies both teams' Tempo factors. When one is above "
                "and the other below neutral they largely cancel out. It is already inside the "
                "estimated goals.",
                className="muted small",
            )
        )
        kids.append(
            html.Div(
                [
                    html.Div("Service summary", className="pt-kicker"),
                    html.Ul([html.Li(s) for s in m["summary_sentences"]]),
                ]
            )
        )
    kids.append(_movement_section(vm))
    kids.append(
        html.P(
            "A score can move because the team's own rating changed (team) or because the rest of "
            "the league moved (league). Ranks and scores can move in opposite directions.",
            className="muted small",
        )
    )
    prov = lg["provenance"]
    cutoff = lg["cutoff"].astimezone(UTC).strftime("%d %b %Y %H:%M UTC")
    kids.append(
        html.P(
            f"Results before {cutoff} · Goal Model {prov['goal_model_version']} · "
            f"{prov['class']} calculation · rating {prov['rating_id'][:12]}",
            className="muted small",
        )
    )
    return html.Details([html.Summary("Technical details"), *kids], className="pt-more")


# ---------------------------------------------------------------- the card
def card(vm: dict) -> html.Section:
    head = html.Div(
        [
            html.H3(
                [
                    "Power & Tempo ",
                    _help(
                        SCORE_HELP + " " + POWER_HELP + " " + TEMPO_HELP,
                        "What are Power and Tempo?",
                        LEARN_POWER,
                    ),
                ]
            ),
            html.Span("League-relative scores · 50 = league average", className="muted small"),
        ],
        className="pt-head",
    )
    if vm["status"] == "unavailable":
        return html.Section(
            [head, html.P(vm["message"], className="pt-unavailable muted")],
            className="card pt-card",
            id=CARD_ID,
        )
    lg = vm["league"]
    kids: list = [head]
    if lg["early_season_wording"]:
        kids.append(html.P(lg["early_season_wording"], className="pt-note", role="note"))
    if vm["status"] == "scores_unavailable":
        kids += [
            html.P(vm["message"], className="pt-unavailable muted"),
            _lse_section(vm),
            _environments_section(vm),
        ]
        return html.Section(kids, className="card pt-card", id=CARD_ID)
    kids += [
        html.Div(
            [_team_card(vm["home"], "home"), _team_card(vm["away"], "away")], className="pt-teams"
        ),
        _story(vm),
        html.Div([_scatter_block(vm), _history_block(vm)], className="pt-charts"),
        html.Div(
            [
                _lse_section(vm),
                _table_section(vm),
                _environments_section(vm),
                _technical_section(vm),
            ],
            className="pt-more-list",
        ),
    ]
    return html.Section(kids, className="card pt-card", id=CARD_ID)


def section(engine, r: dict | None, now: datetime) -> html.Section | None:
    """The Match Lab entry point: the card for the screener row ``r``, or a quiet
    unavailable card if the ratings cannot be built (ratings never block Match Lab)."""
    if not r or engine is None:
        return None
    try:
        vm = view_model(engine, int(r["fixture"]["id"]), r, now)
    except Exception:  # noqa: BLE001 - ratings never block the Match Lab (D22)
        vm = {"status": "unavailable", "message": "Power and Tempo are temporarily unavailable."}
    return card(vm)


__all__ = [
    "card",
    "history_figure",
    "matchup_story",
    "scatter_figure",
    "section",
    "tempo_help_text",
    "tempo_influence",
    "view_model",
]
