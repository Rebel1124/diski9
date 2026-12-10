"""Match Reference: the Lucy workspace's compact football reference (CP9.6-D refinement).

A static, read-only reference for the match in context, so the owner can check figures
while talking to Lucy without switching to the Match Lab. It is **not** a second Match Lab
and adds no calculation of its own: every value comes from the services the Match Lab
already uses, through the same resolver.

* the fixture's analytical context: :func:`lab_context.resolve` (research, latest data),
  exactly as a Match Lab research link resolves it, so the State A/B/C rules match;
* estimated goals and probabilities: the Goal Model payload (State A) and the CP4R
  market baseline (``ScreenerData.market_baseline``: fitted to bookmaker consensus,
  fresh or historical, or unavailable with its reason);
* model against market: ``diski9.odds.value.compare`` via ``lab.market_value`` - model
  probability, margin-removed market probability and the observed consensus odds;
* Power and Tempo: ``power_tempo.view_model`` and its team cards, story and charts;
* form, league positions and head-to-head: the Match Lab's own components.

Nothing here calls a provider, refreshes data or starts research: it reads the stored
football data and the app's snapshot. The figures are the Match Lab's (available to the
owner there in any case); what Lucy may consume in conversation is decided separately by
her tool registry and the research state. CP9.6-E adds Lucy's research-based view as a
third, separately labelled column (record P9-CP96-D-REF).
"""

from __future__ import annotations

from dash import dcc, html

from .data import MARKET_KEYS, goals2, pct1

MARKETS = (("1X2", "Match Result"), ("BTTS", "Both Teams to Score"), ("OU25", "Over/Under 2.5"))
LUCY_NOTE = (
    "Reference figures from the Match Lab (stored data; viewing them costs nothing). What "
    "Lucy can use in conversation follows this match's research state."
)
MARKET_GOALS_HELP = (
    "Market-implied estimated goals are fitted to the bookmakers' consensus prices: a way "
    "of reading the market, not an independent prediction."
)
ODDS_NOTE = (
    "Odds are the bookmaker consensus as observed, margin included. Market probabilities "
    "have the margin removed. Model probabilities are Diski 9's own."
)


def _context(data, fid):
    from . import lab_context

    lc = lab_context.resolve(None, data, int(fid), "all")
    if lc is None:
        return None, None, {}
    _, ov, official = data.detail(int(fid))
    return lc.r, ov, official


def _card(title, *kids, cls="", tag=None) -> html.Div:
    head = html.Div(
        [html.H3(title, className="ml-card-title"), tag],
        className="ref-head",
    )
    return html.Div([head, *kids], className=f"ml-card ref-card {cls}".strip())


def _unavailable(text: str) -> html.P:
    return html.P(text, className="muted small ref-unavailable")


# ------------------------------------------------------------------ estimated goals
def _model_goals(r: dict):
    g = r.get("goal_model") or {}
    return g.get("estimated_goals") if g.get("available") else None


def _market_goals(data, r: dict):
    """(estimated goals, freshness, seen time, unavailable reason) from the CP4R market
    baseline: the same resolver the Match Lab uses for State B."""
    from diski9.screener import market_baseline

    try:
        mb = data.market_baseline(int(r["fixture"]["id"]))
    except Exception:  # noqa: BLE001 - the reference is informative, never blocking
        return None, None, None, "Market-implied estimate unavailable right now."
    if not mb.reliable:
        return None, None, None, market_baseline.unavailable_text(mb)
    p = mb.payload()
    return p["estimated_goals"], p.get("freshness"), p.get("seen_latest"), None


def goals_card(data, r: dict) -> html.Div:
    from .lab import role_tag

    f = r["fixture"]
    model = _model_goals(r)
    market, freshness, seen, why = _market_goals(data, r)

    def row(label, tag, eg, missing):
        if eg is None:
            return html.Tr(
                [html.Th([label, " ", tag], scope="row"),
                 html.Td(missing, colSpan=3, className="muted small")]
            )  # fmt: skip
        return html.Tr(
            [
                html.Th([label, " ", tag], scope="row"),
                html.Td(goals2(eg["home"]), className="num"),
                html.Td(goals2(eg["away"]), className="num"),
                html.Td(goals2(eg["home"] + eg["away"]), className="num ref-total"),
            ]
        )

    g = r.get("goal_model") or {}
    no_model = (g.get("message") or "No independent model estimate for this match.").rstrip(".")
    table = html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th(""),
                        html.Th(f["home"], className="num"),
                        html.Th(f["away"], className="num"),
                        html.Th("Total", className="num"),
                    ]
                )  # fmt: skip
            ),
            html.Tbody(
                [
                    row("Diski 9 model", role_tag("Model", "model"), model, no_model + "."),
                    row("Market-implied", role_tag("Market", "market"), market, why or ""),
                ]
            ),
        ],
        className="grid compact ref-table ref-goals",
    )
    notes = []
    if market is not None:
        when = f" · prices seen {data.local(seen)} {data.tz_label}" if seen else ""
        hist = " Historical prices (no fresh consensus)." if freshness == "historical" else ""
        notes.append(html.P(MARKET_GOALS_HELP + hist + when, className="muted small"))
    if model is not None and market is not None:
        dm, dk = model["home"] + model["away"], market["home"] + market["away"]
        word = (
            "about the same number of goals as"
            if abs(dm - dk) < 0.15
            else ("more goals than" if dm > dk else "fewer goals than")
        )
        notes.insert(0, html.P(f"The model expects {word} the market.", className="ref-gist"))
    return _card("Estimated goals", table, *notes, cls="ref-goals-card")


# ---------------------------------------------------------- probabilities and odds
def probabilities_block(data, r: dict, ov, market: str) -> list:
    """Model (or market-implied fit) against margin-removed market probabilities and the
    observed odds, for one market. No edge, EV or recommendation."""
    from diski9.screener.starting_point import starting_point

    from .lab import displayed_market, is_market_implied, market_value
    from .views import freshness_text

    keys = MARKET_KEYS[market]
    sp = starting_point(r)
    implied = is_market_implied(r)
    probs = sp["probabilities"] if sp else None
    dm = displayed_market(ov, market)
    # State C: market and odds only. ``compare`` is reused for the margin removal and
    # the odds; the placeholder model values are never displayed.
    mv = market_value(market, ov, probs or {k: 0.0 for k, _ in keys})
    model_head = "Market-implied (fitted)" if implied else "Diski 9 model"
    show_model = probs is not None
    head = [html.Th("")]
    if show_model:
        head.append(html.Th(model_head, className="num col-model"))
    head += [
        html.Th("Market", className="num", title="Margin removed"),
        html.Th("Odds", className="num"),
    ]
    rows = []
    labels = dict(keys)
    if mv is not None:
        for o in mv.outcomes:
            cells = [html.Th(labels[o.key], scope="row")]
            if show_model:
                cells.append(html.Td(pct1(o.probability), className="num col-model"))
            cells += [
                html.Td(pct1(o.market_probability) if o.market_probability is not None else "—",
                        className="num"),
                html.Td(f"{float(o.odds):.2f}" if o.odds else "—", className="num"),
            ]  # fmt: skip
            rows.append(html.Tr(cells))
    elif show_model:
        for k, label in keys:
            rows.append(
                html.Tr(
                    [
                        html.Th(label, scope="row"),
                        html.Td(pct1(probs[k]), className="num col-model"),
                        html.Td("—", className="num"),
                        html.Td("—", className="num"),
                    ]
                )  # fmt: skip
            )
    out = []
    if rows:
        out.append(
            html.Table(
                [html.Thead(html.Tr(head)), html.Tbody(rows)],
                className="grid compact ref-table ref-probs",
            )  # fmt: skip
        )
    else:
        out.append(_unavailable("No model estimate and no bookmaker prices for this market."))
    if dm is None:
        out.append(_unavailable("No bookmaker prices stored for this market."))
    else:
        out.append(
            html.P(
                f"Odds {freshness_text(dm, data)} (times {data.tz_label}).",
                className="muted small",
            )
        )
    if implied:
        out.append(
            html.P(
                "The fitted row comes from the same prices, so it is not an independent "
                "view of the market.",
                className="muted small",
            )  # fmt: skip
        )
    elif not show_model:
        out.append(_unavailable("No model or market-implied estimate for this match."))
    out.append(html.P(ODDS_NOTE, className="muted small"))
    return out


def probabilities_card(data, r: dict, ov, market: str = "1X2") -> html.Div:
    selector = dcc.RadioItems(
        id={"type": "lucy-ref-market", "w": "lw"},
        options=[{"label": t, "value": k} for k, t in MARKETS],
        value=market,
        inline=True,
        className="ref-markets segmented",
    )
    return _card(
        "Probabilities and odds",
        selector,
        html.Div(
            probabilities_block(data, r, ov, market),
            id={"type": "lucy-ref-probs", "w": "lw"},
        ),
        cls="ref-probs-card",
    )


# ------------------------------------------------------------------ Power and Tempo
def power_tempo_cards(data, r: dict) -> tuple[html.Div, list]:
    """The compact card (team scores and ranks, the matchup in words) and the two chart
    expanders. Built from the Match Lab's own Power & Tempo view model and components."""
    from . import power_tempo as pt

    engine = getattr(data, "engine", None)
    try:
        vm = pt.view_model(engine, int(r["fixture"]["id"]), r, data.clock())
    except Exception:  # noqa: BLE001 - ratings never block (D22)
        vm = {"status": "unavailable", "message": "Power and Tempo are temporarily unavailable."}
    if vm.get("status") != "ok":
        return _card("Power & Tempo", _unavailable(vm.get("message", "Unavailable.")),
                     cls="ref-pt-card"), []  # fmt: skip
    teams = html.Div(
        [pt._team_card(vm["home"], "home"), pt._team_card(vm["away"], "away")],
        className="pt-teams",
    )
    card = _card(
        "Power & Tempo",
        html.P("League-relative scores · 50 = league average", className="muted small"),
        teams,
        pt._story(vm),
        cls="ref-pt-card pt-card",
    )
    charts = [
        html.Details(
            [html.Summary("League Power and Tempo"), pt._scatter_block(vm)],
            className="acc ref-more ref-scatter",
        ),
        html.Details(
            [html.Summary("Recent Power and Tempo history"), pt._history_block(vm)],
            className="acc ref-more ref-history",
        ),
    ]
    return card, charts


# ------------------------------------------------------------------------- form
def form_card(r: dict) -> html.Div:
    from .lab import SIDES, _recent_summary
    from .views import form_tile

    t = r["teams"]
    bench = (r.get("match_result") or {}).get("league_benchmark")
    return _card(
        "Recent form",
        html.Div([form_tile(t[s], bench) for s in SIDES], className="tiles"),
        _recent_summary(r),
        cls="ref-form-card",
    )


# --------------------------------------------------------------------- assembly
def reference(data, fixture_id, market: str = "1X2") -> list:
    """The Match Reference children for ``fixture_id`` (or a prompt when none)."""
    head = html.Div(
        [html.H2("Match Reference", className="ref-title"),
         html.Span(LUCY_NOTE, className="muted small")],
        className="ref-top",
    )  # fmt: skip
    if fixture_id is None or data is None:
        return [head, _unavailable("Choose a match to see its reference figures.")]
    r, ov, official = _context(data, fixture_id)
    if r is None:
        return [head, _unavailable("Reference figures are unavailable for this match.")]
    from .lab import context_line
    from .views import h2h_section, positions_section

    pt_card, charts = power_tempo_cards(data, r)
    more = [
        positions_section(r, official),
        h2h_section(r),
        *charts,
    ]
    for d in more:
        d.className = (getattr(d, "className", "") or "") + " ref-more"
    return [
        head,
        context_line(r, data, ov, market),
        html.Div(
            [goals_card(data, r), probabilities_card(data, r, ov, market), pt_card, form_card(r)],
            className="ref-grid",
        ),
        html.Div(more, className="ref-more-list"),
    ]


__all__ = ["MARKETS", "probabilities_block", "reference"]
