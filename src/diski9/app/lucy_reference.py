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
  probability and margin-removed market probability (the observed odds stay in the
  Match Lab; CP9.6 enhancement B);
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


# ------------------------------------------------------------------ Your View
YV_NONE = "No saved view: equals the starting point."
YV_PRESERVED = "Saved against an earlier starting point (kept as you set it)."
YV_INCOMPATIBLE = "Your saved view no longer applies to this match."
YV_UNAVAILABLE = "Your View isn't available here."


def _same(a: dict | None, b: dict | None) -> bool:
    try:
        return all(abs(float(a[s]) - float(b[s])) < 0.005 for s in ("home", "away"))
    except (TypeError, KeyError, ValueError):
        return False


def your_view_column(r: dict, saved, *, model: dict | None = None,
                     lucy: dict | None = None, tz=None) -> dict:  # fmt: skip
    """The owner's Your View as the reference's fourth perspective, from the saved view
    (``your_view.get_your_view``) and the Match Lab's own arithmetic (``lab.user_estimates``
    on the starting point, ``lab.adjusted_probabilities``) - no new engine.

    ``{"status": active|none|preserved|incompatible|unavailable, "goals", "probabilities",
    "note", "tag", "saved_at"}``; goals/probabilities are None where nothing applies."""
    from diski9.backend.services import your_view as yv

    from . import lab

    out = {"status": "unavailable", "goals": None, "probabilities": None,
           "note": YV_UNAVAILABLE, "tag": None, "saved_at": None}  # fmt: skip
    if saved is None or lab.starting_point(r) is None:
        return out
    out["saved_at"] = getattr(saved, "updated_at", None)
    status = saved.status
    goals = None
    if status == yv.ACTIVE:
        est = lab.user_estimates(r, saved.state)
        goals = est or dict(lab.baseline_rounded(r))
        out["note"] = None
    elif status == yv.PRESERVED and saved.saved_goals:
        goals = {s: float(saved.saved_goals[s]) for s in ("home", "away")}
        out["note"] = YV_PRESERVED
    elif status == yv.INCOMPATIBLE:
        out.update(status="incompatible", note=YV_INCOMPATIBLE)
        return out
    else:  # nothing saved (or nothing adjusted): the starting point
        status = yv.NONE
        goals = dict(lab.baseline_rounded(r))
        out["note"] = YV_NONE
    out.update(status=status, goals=goals, probabilities=lab.adjusted_probabilities(goals))
    if _same(goals, lucy):
        out["tag"] = "matches Lucy"
    elif _same(goals, model) and status != yv.NONE:
        out["tag"] = "matches the model"
    return out


def column_for(r: dict, research: dict | None, saved) -> dict | None:
    """The Your View column for this reference (None: not shown)."""
    if saved is False:
        return None
    return your_view_column(r, saved, model=_model_goals(r), lucy=_research_goals(research))


def standing(research: dict) -> str:
    """What the selected view IS (CP9.7 owner refinement): Lucy's current assessment is
    her actual analytical position, whether or not it is in Your View; an unaccepted
    reassessment and a conditional scenario are not part of it."""
    v = research.get("view_value") or "research"
    if v == "research":
        return "her current analytical position. Your View changes only when you apply it."
    if v == "original":
        return "before your accepted reassessments; not her current assessment."
    if v == "discussed":
        return "not part of her current assessment unless you accept it."
    if v == "own":
        return "your own what-if, not endorsed by Lucy and saved nowhere."
    return "applies only if its conditions hold; never part of her current assessment."


def research_label(research: dict) -> str:
    """The research anchor in the same words as ``lucy.research.anchor_label`` (tested
    equal; this module imports nothing from the Lucy package)."""
    if research.get("view_label"):
        return research["view_label"]  # the selected view, labelled (Option B)
    a = research.get("anchor") or {}
    src = (
        f"approved revision {a.get('seq')}" if a.get("kind") == "revision" else "original research"
    )
    return f"Lucy's research ({src})"


def _short(research: dict | None) -> str:
    """The research column's short name for the selected view."""
    v = (research or {}).get("view_value")
    if v == "discussed":
        return "Not yet accepted"
    if v == "original":
        return "Original research"
    if v == "own":
        return "Your scenario"  # R4: never presented as Lucy's research
    if isinstance(v, str) and v.startswith("c"):
        return "If scenario"
    return "Lucy's assessment"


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


def goals_card(
    data, r: dict, research: dict | None = None, your_view: dict | None = None
) -> html.Div:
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
                    *(
                        [
                            row(
                                "Your View",
                                role_tag("You", "user"),
                                your_view.get("goals"),
                                your_view.get("note") or "",
                            )
                        ]
                        if your_view is not None
                        else []
                    ),
                    # CP9.7 (owner refinement): the market-derived perspective last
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
    if your_view is not None and your_view.get("goals") is not None:
        bits = [x for x in (your_view.get("tag"), your_view.get("note")) if x]
        when = your_view.get("saved_at")
        if when is not None and your_view.get("status") != "none":
            bits.append(f"saved {data.local(when)} {data.tz_label}")
        if bits:
            notes.append(html.P("Your View: " + "; ".join(bits) + ".",
                                className="muted small ref-yv-note"))  # fmt: skip
    if research and research.get("available"):
        toggle = view_toggle(research)
        if toggle is not None:
            notes.insert(0, toggle)
        notes.append(html.P(f"{research_label(research)}: {standing(research)}",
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


# ---------------------------------------------------------------- probabilities
OUTCOME_WIDTH = 34  # per cent; the numeric columns share the rest exactly equally


def _colgroup(n_numeric: int) -> html.Colgroup:
    """Fixed column widths (CP9.6 enhancement B): the outcome column 34%, the numeric
    columns genuinely equal (22% each when there are three)."""
    each = (100 - OUTCOME_WIDTH) / max(n_numeric, 1)
    cols = [html.Col(className="ref-col-outcome", style={"width": f"{OUTCOME_WIDTH}%"})]
    cols += [
        html.Col(className="ref-col-num", style={"width": f"{each:g}%"}) for _ in range(n_numeric)
    ]
    return html.Colgroup(cols)


def _two_by_two(perspectives: list, keys, labels) -> html.Div:
    """Phones (owner decision): the four perspectives as a two-by-two grid of compact
    blocks instead of a five-column table; the desktop table is unchanged."""
    blocks = []
    for name, cls, probs in perspectives:
        rows = [html.Div([html.Span(labels[k], className="ref-2x2-k"),
                          html.Span(pct1(probs[k]) if probs and probs.get(k) is not None
                                    else "—", className="ref-2x2-v num")],
                         className="ref-2x2-row") for k in keys]  # fmt: skip
        blocks.append(html.Div([html.Div(name, className="ref-2x2-head"), *rows],
                               className=f"ref-2x2-cell {cls}"))  # fmt: skip
    return html.Div(blocks, className="ref-2x2")


def market_probabilities(ov, market: str, probs: dict | None):
    """``(MarketValue | None, {outcome: margin-removed probability})`` for one market: the
    stored bookmaker consensus with the margin removed (``odds.value.compare``). The one
    definition the Match Reference and Lucy's ``stored_market`` tool share. ``probs``
    only satisfies ``compare``; placeholder values are never reported."""
    from .lab import market_value

    keys = MARKET_KEYS[market]
    mv = market_value(market, ov, probs or {k: 0.0 for k, _ in keys})
    return mv, ({o.key: o.market_probability for o in mv.outcomes} if mv is not None else {})


def probabilities_block(data, r: dict, ov, market: str, research: dict | None = None,
                        your_view: dict | None = None) -> list:  # fmt: skip
    """Model (or market-implied fit), the selected research view and the margin-removed
    market probabilities, for one market. No odds column in the Lucy interface (CP9.6
    enhancement B; the Match Lab and Home keep theirs), no edge, EV or recommendation."""
    from diski9.screener.starting_point import starting_point

    from .lab import displayed_market, is_market_implied
    from .views import freshness_text

    keys = MARKET_KEYS[market]
    sp = starting_point(r)
    implied = is_market_implied(r)
    probs = sp["probabilities"] if sp else None
    dm = displayed_market(ov, market)
    # State C: market only. ``compare`` is reused for the margin removal; the placeholder
    # model values are never displayed (``market_probabilities``, shared with Lucy's
    # ``stored_market`` tool so both always report the same figures).
    mv, mkt = market_probabilities(ov, market, probs)
    model_head = "Market-implied (fitted)" if implied else "Diski 9 model"
    show_model = probs is not None
    lucy = ((research or {}).get("probabilities") or {}).get("research") if (
        research and research.get("available")) else None  # fmt: skip
    yvp = (your_view or {}).get("probabilities") if your_view is not None else None
    show_yv = your_view is not None
    labels = dict(keys)
    # CP9.7 (owner refinement): one order everywhere - Diski 9 model, Lucy, Your View,
    # then the market-derived perspectives (a market-implied fit, then the market)
    cols = []  # (heading, class, probabilities, title)
    if show_model and not implied:
        cols.append((model_head, "col-model", probs, None))
    if lucy:
        cols.append((_short(research), "col-view", lucy, None))
    if show_yv:
        cols.append(("Your View", "col-yv", yvp, None))
    if show_model and implied:
        cols.append((model_head, "col-model", probs, None))
    cols.append(("Market", "col-market", mkt, "Margin removed"))
    head = [html.Th("")] + [html.Th(h, className=f"num {c}", **({"title": t} if t else {}))
                           for h, c, _, t in cols]  # fmt: skip
    rows = []
    if mv is not None or show_model:
        for k, label in keys:
            rows.append(html.Tr([html.Th(label, scope="row")] + [
                html.Td(pct1(pr[k]) if pr and pr.get(k) is not None else "—",
                        className=f"num {c}") for _, c, pr, _ in cols]))  # fmt: skip
    out = []
    if rows:
        out.append(
            html.Table(
                [_colgroup(len(head) - 1), html.Thead(html.Tr(head)), html.Tbody(rows)],
                className="grid compact ref-table ref-probs"
                + (" ref-probs-wide" if show_yv else ""),
            )  # fmt: skip
        )
        if show_yv:  # phones: the same four perspectives, two by two, in the same order
            out.append(_two_by_two([(h, c, pr) for h, c, pr, _ in cols],
                                   [k for k, _ in keys], labels))  # fmt: skip
    else:
        out.append(_unavailable("No model estimate and no bookmaker prices for this market."))
    # footnotes: at most two short lines - the market's freshness, then the caveats
    if dm is None:
        out.append(_unavailable("No bookmaker prices stored for this market."))
    else:
        out.append(
            html.P(
                f"Market: margin removed; prices {freshness_text(dm, data)} "
                f"(times {data.tz_label}).",
                className="muted small ref-foot",
            )
        )
    caveats = []
    if implied:
        caveats.append("The fitted row comes from the same prices, so it is not independent.")
    elif not show_model:
        caveats.append("No model or market-implied estimate for this match.")
    if lucy:
        caveats.append(
            f"{research_label(research)}: the Goal Model applied to these estimated goals."
        )
    if show_yv and (your_view or {}).get("note"):
        caveats.append(f"Your View: {your_view['note']}")
    if caveats:
        out.append(html.P(" ".join(caveats), className="muted small ref-foot"))
    return out


def probabilities_card(data, r: dict, ov, market: str = "1X2", research=None,
                       your_view=None) -> html.Div:  # fmt: skip
    selector = dcc.RadioItems(
        id={"type": "lucy-ref-market", "w": "lw"},
        options=[{"label": t, "value": k} for k, t in MARKETS],
        value=market,
        inline=True,
        className="ref-markets segmented",
    )
    return _card(
        "Probabilities",
        selector,
        html.Div(
            probabilities_block(data, r, ov, market, research=research, your_view=your_view),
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
def reference(data, fixture_id, market: str = "1X2", research: dict | None = None,
              saved=False) -> list:  # fmt: skip
    """The Match Reference children for ``fixture_id`` (or a prompt when none): the four
    perspectives - Diski 9 model (or market-implied fit), Lucy's selected view, Your View
    and the market. ``saved``: the owner's saved Your View (``False``: not shown at all,
    for callers outside the Lucy workspace; ``None``: unavailable here)."""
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

    yv = column_for(r, research, saved)
    return [
        head,
        context_line(r, data, ov, market),
        html.Div(
            [goals_card(data, r, research, yv),
             probabilities_card(data, r, ov, market, research, yv),
             power_tempo_card(data, r)],
            className="ref-grid",
        ),
        html.P(
            "Form, league positions, head-to-head and the Power and Tempo charts are in the "
            "Match Lab (Open in Match Lab, under Talking About). Ask Lucy about any of them.",
            className="muted small ref-more-note",
        ),
    ]  # fmt: skip


# ------------------------------------------------------------- Lucy: stored market
MARKET_SOURCE = (
    "Stored Match Lab market data: the bookmaker consensus Diski 9 last observed for this "
    "match, exactly as the Match Reference shows it. It is not a Weekly Challenge reference "
    "price and not an offer that can be taken now; a price the owner quotes is separate."
)
MARKET_IMPLIED_NOTE = (
    "Market-implied estimated goals are fitted to the same stored prices: a way of reading "
    "the market, not an independent prediction. Probabilities calculated from them are not "
    "the margin-removed probabilities above; never present one as the other."
)


def _iso(t) -> str | None:
    return t.isoformat() if t is not None else None


def market_reference(data, fixture_id) -> dict:
    """Lucy's read-only view of the Match Reference market figures for one match (CP9.7
    owner correction 1): the margin-removed probabilities of each market and the
    market-implied estimated goals, with source, observation times and freshness. It
    reuses the Match Reference computations (``market_probabilities``,
    ``_market_goals``, ``views.freshness_text``) so both report identical figures, and
    calls no provider and writes nothing. Whether the match is in a Weekly Challenge
    round plays no part."""
    from diski9.screener.starting_point import starting_point

    from .lab import displayed_market
    from .views import freshness_text

    try:
        r, ov, _ = _context(data, fixture_id)
    except Exception:  # noqa: BLE001 - informative only: say so, never guess
        r = None
    if r is None:
        return {"status": "unavailable", "reason": "no_reference",
                "message": "The Match Reference has no figures for this match."}  # fmt: skip
    sp = starting_point(r)
    probs = sp["probabilities"] if sp else None
    markets = {}
    for market, name in MARKETS:
        mv, mkt = market_probabilities(ov, market, probs)
        dm = displayed_market(ov, market) if mv is not None else None
        if not mkt or dm is None:
            markets[name] = {"status": "unavailable",
                             "message": "No bookmaker prices stored for this market."}  # fmt: skip
            continue
        labels = dict(MARKET_KEYS[market])
        mc = dm.consensus
        markets[name] = {
            "freshness": "current" if dm.status == "fresh" else "stale (historical prices)",
            "margin_removed": {labels[k]: pct1(v) for k, v in mkt.items()},
            "seen_by_diski9_utc": _iso(mc.latest_observation),
            "provider_updated_utc": _iso(getattr(mc, "provider_updated_at", None)),
            "age_hours": None if dm.age_hours is None else round(float(dm.age_hours), 1),
            "as_shown": f"Market: margin removed; prices {freshness_text(dm, data)} "
            f"(times {data.tz_label}).",
        }  # fmt: skip
    goals, fresh, seen, why = _market_goals(data, r)
    implied = (
        {"status": "unavailable", "message": why or "No market-implied estimate."}
        if goals is None
        else {
            "estimated_goals": {"home": goals2(goals["home"]), "away": goals2(goals["away"]),
                                "total": goals2(goals["home"] + goals["away"])},
            "freshness": fresh,
            "prices_seen_latest_utc": seen,
            "note": MARKET_IMPLIED_NOTE,
        }
    )  # fmt: skip
    f = r["fixture"]
    return {
        "status": "ok",
        "match": f"{f['home']} v {f['away']}",
        "source": MARKET_SOURCE,
        "markets": markets,
        "market_implied": implied,
        "starting_point_is_market": bool(sp) and sp["source"] == "market",
        "note": "Report these as stored prices with their age; if they are stale, say they "
        "may have changed and are not current bookmaker prices. Weekly Challenge reference "
        "prices come only from selection_value.",
    }


__all__ = [
    "MARKETS",
    "column_for",
    "market_probabilities",
    "market_reference",
    "standing",
    "probabilities_block",
    "reference",
    "your_view_column",
]
