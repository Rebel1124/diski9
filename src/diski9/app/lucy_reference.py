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
* Power and Tempo: ``power_tempo.view_model`` and its team cards and story.

Owner simplification (CP9.6-D close): only these three cards. Form, positions,
head-to-head and the rating charts stay in the Match Lab; Lucy's tools still cover them.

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


def _research_goals(research: dict | None):
    """Lucy's research estimated goals (original or approved revision), or None."""
    if not research or not research.get("available") or not research.get("finals"):
        return None
    f = research["finals"]
    return {"home": float(f["home"]["final"]), "away": float(f["away"]["final"])}


def research_label(research: dict) -> str:
    """The research anchor in the same words as ``lucy.research.anchor_label`` (tested
    equal; this module imports nothing from the Lucy package)."""
    if research.get("view_value") not in (None, "research") and research.get("view_label"):
        return research["view_label"]  # the discussed view or a conditional scenario
    a = research.get("anchor") or {}
    src = (
        f"approved revision {a.get('seq')}" if a.get("kind") == "revision" else "original research"
    )
    return f"Lucy's research ({src})"


def _short(research: dict | None) -> str:
    """The research column's short name for the selected view."""
    v = (research or {}).get("view_value")
    if v == "discussed":
        return "Discussed view"
    if v == "own":
        return "Your scenario"  # R4: never presented as Lucy's research
    if isinstance(v, str) and v.startswith("c"):
        return "If scenario"
    return "Lucy's research"


def view_toggle(research: dict | None):
    """Research | Discussed view | If … (plan §4A B): shown only when there is more than
    the research to choose from. Switching is local and free."""
    opts = (research or {}).get("view_options") or []
    if len(opts) < 2:
        return None
    return html.Div(
        [
            dcc.RadioItems(
                id={"type": "lucy-ref-view", "w": "lw"},
                options=[{"label": label, "value": k} for k, label in opts],
                value=research.get("view_value") or "research",
                inline=True,
                className="ref-markets segmented lucy-view-toggle",
            ),
            html.Span(research.get("view_badge") or "", className="lucy-view-badge"),
            html.P(research["view_note"], className="muted small")
            if research.get("view_note") else None,
        ],
        className="lucy-view-bar",
    )  # fmt: skip


def goals_card(data, r: dict, research: dict | None = None) -> html.Div:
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
                    *(
                        [
                            row(
                                _short(research),
                                (
                                    role_tag("You", "user")
                                    if research.get("view_value") == "own"
                                    else role_tag("Lucy", "lucy")
                                ),  # R4: yours, not hers
                                _research_goals(research),
                                "Words only for this match (no model estimate)."
                                if research.get("state") == "C"
                                else "",
                            )
                        ]
                        if research and research.get("available")
                        else []
                    ),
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
    if research and research.get("available"):
        toggle = view_toggle(research)
        if toggle is not None:
            notes.insert(0, toggle)
        notes.append(html.P(
            f"{research_label(research)}: a proposal only, not applied to Your View.",
            className="muted small ref-research-note"))  # fmt: skip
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
def probabilities_block(data, r: dict, ov, market: str, research: dict | None = None) -> list:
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
    lucy = ((research or {}).get("probabilities") or {}).get("research") if (
        research and research.get("available")) else None  # fmt: skip
    head = [html.Th("")]
    if show_model:
        head.append(html.Th(model_head, className="num col-model"))
    if lucy:
        head.append(html.Th(_short(research), className="num col-lucy"))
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
            if lucy:
                cells.append(html.Td(pct1(lucy[o.key]), className="num col-lucy"))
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
                        *([html.Td(pct1(lucy[k]), className="num col-lucy")] if lucy else []),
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
    if lucy:
        out.append(
            html.P(
                f"{research_label(research)}: the Goal Model calculation applied to "
                "her estimated goals; a proposal only.",
                className="muted small",
            )
        )
    out.append(html.P(ODDS_NOTE, className="muted small"))
    return out


def probabilities_card(data, r: dict, ov, market: str = "1X2", research=None) -> html.Div:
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
            probabilities_block(data, r, ov, market, research=research),
            id={"type": "lucy-ref-probs", "w": "lw"},
        ),
        cls="ref-probs-card",
    )


# ------------------------------------------------------------------ Power and Tempo
def power_tempo_card(data, r: dict) -> html.Div:
    """Team scores and ranks with their plain-language descriptions, and "How they
    compare", built from the Match Lab's own Power & Tempo view model and components.
    (Charts, the league table and rating history stay in the Match Lab; Lucy's tools can
    still discuss them.)"""
    from . import power_tempo as pt

    engine = getattr(data, "engine", None)
    try:
        vm = pt.view_model(engine, int(r["fixture"]["id"]), r, data.clock())
    except Exception:  # noqa: BLE001 - ratings never block (D22)
        vm = {"status": "unavailable", "message": "Power and Tempo are temporarily unavailable."}
    if vm.get("status") != "ok":
        return _card("Power & Tempo", _unavailable(vm.get("message", "Unavailable.")),
                     cls="ref-pt-card")  # fmt: skip
    teams = html.Div(
        [pt._team_card(vm["home"], "home"), pt._team_card(vm["away"], "away")],
        className="pt-teams",
    )
    return _card(
        "Power & Tempo",
        teams,
        pt._story(vm),
        cls="ref-pt-card pt-card",
        tag=html.Span("League-relative scores · 50 = league average", className="muted small"),
    )


# --------------------------------------------------------------------- assembly
def reference(data, fixture_id, market: str = "1X2", research: dict | None = None) -> list:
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

    return [
        head,
        context_line(r, data, ov, market),
        html.Div(
            [goals_card(data, r, research), probabilities_card(data, r, ov, market, research),
             power_tempo_card(data, r)],
            className="ref-grid",
        ),
        html.P(
            "Form, league positions, head-to-head and the Power and Tempo charts are in the "
            "Match Lab (Open in Match Lab above). Ask Lucy about any of them.",
            className="muted small ref-more-note",
        ),
    ]  # fmt: skip


__all__ = ["MARKETS", "probabilities_block", "reference"]
