"""Analyse Match and Lucy's research in the workspace (CP9.6-E).

* the **Match research** card (right column): reuse first (open the existing research),
  then one explicit confirmation for a new paid investigation, progress with a Stop
  button, and plain outcomes for failure, cancellation and refusal;
* the **Lucy's research** panel (below the conversation): the football interpretation
  first, then what changed with its evidence, the impact on estimated goals and
  probabilities, the uncertainty, revisions (approve or decline, owner only) and the
  owner's agreement. "Discuss further" continues in the conversation.

Every action goes through :class:`~diski9.lucy.service.LucyService` (owner checks on the
server). Nothing here writes Your View, selections or portfolios: applying a view is
CP9.7. State C shows words only.
"""

from __future__ import annotations

import json

from dash import ALL, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from diski9.lucy import recovery_view
from diski9.lucy.research import AREAS, MESSAGES, reserved_usd
from diski9.lucy.service import LucyRefused

from .data import MARKET_KEYS, pct1
from .icons import icon

WORKSPACE = "lw"
DISCUSS_INDEX = 99  # the "Discuss further" chip (sent as a conversation turn)
DISCUSS_TEXT = "Let's discuss your research findings."
NOT_APPLIED = "Not applied to Your View, selections or portfolios"


def _local(dt) -> str:
    from .lucy_ui import local_kickoff

    return local_kickoff(dt) if dt is not None else "—"


def _ago(minutes: float) -> str:
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{int(minutes)} min ago"
    return f"{minutes / 60:.1f} h ago"


def _elapsed(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


def _dated(dt) -> str:
    """A date (and SAST time) for evidence: when a source was published."""
    return _local(dt)


def age_line(v: dict, now) -> str:
    """Research age (when Lucy sealed it) and evidence freshness (the newest source she
    relied on), kept apart so an hour-old investigation of week-old news is not read as
    fresh news."""
    from diski9.lucy.research import anchor_label

    parts = [anchor_label(v)]
    sealed = v.get("sealed_at")
    if sealed is not None:
        mins = max(0.0, (now - sealed).total_seconds() / 60) if now else None
        parts.append(f"researched {_ago(mins)}" if mins is not None and mins < 24 * 60
                     else f"researched {_local(sealed)}")  # fmt: skip
    newest = v.get("evidence_newest_at")
    parts.append(f"newest evidence published {_dated(newest)}" if newest
                 else "no dated evidence")  # fmt: skip
    return " · ".join(parts)


SAVED_FREE = "Viewing saved research does not use your AI allowance."
CONTEXT_CHANGED = (
    "The match changed while this was open, so nothing was done. Check the match below "
    "and try again."
)


def saved_line(sealed) -> str:
    """CP9.6 Stage 1: a stored investigation is labelled as saved, with when it was
    completed, so it is never mistaken for new work started by opening the match."""
    return f"Saved research · Completed {_local(sealed)}"


def _btn(label, kind, cls="ch-btn small", **kw):
    return html.Button(label, id={"type": kind, "w": WORKSPACE}, n_clicks=0, type="button",
                       className=cls, **kw)  # fmt: skip


# ------------------------------------------------------------------- the card
def research_card(svc, c, *, mode: str | None = None, message: str | None = None) -> list:
    head = html.Div("Match research", className="lucy-card-k")
    areas = html.Details(
        [html.Summary("What Lucy researches"),
         html.Ul([html.Li(a) for a in AREAS.values()], className="lucy-areas")],
        className="lucy-details",
    )  # fmt: skip
    if c is None or svc is None:
        return [
            head,
            html.Button(
                [icon("search", "ic-sm"), "Analyse Match"],
                type="button",
                disabled=True,
                className="lucy-analyse",
            ),  # fmt: skip
            html.P("Choose a match first.", className="muted small"),
            areas,
        ]
    try:
        ov = svc.research_overview(c.fixture_id)
    except LucyRefused:
        return [head, html.P("Research is available to the owner only.", className="muted small")]
    note = html.P(message, className="lucy-r-msg", role="status") if message else None
    need = reserved_usd()
    if ov["running"]:
        job = ov["job"] or {}
        return [
            head,
            html.Div(
                [
                    html.Div(className="lucy-r-spin", **{"aria-hidden": "true"}),
                    html.Div(
                        [
                            html.B("Analysing match\u2026"),
                            html.Div(
                                "Lucy is running the investigation you confirmed (paid "
                                "research, within the amount shown when you started it).",
                                className="small",
                            ),
                            html.Div(
                                f"Running for {_elapsed(job.get('elapsed_s') or 0)} · "
                                "usually a few minutes",
                                className="muted small lucy-r-elapsed",
                            ),
                            # honest, indeterminate progress: the worker reports no stages,
                            # so no percentage and no "areas checked" are ever shown
                            html.Div(
                                html.Span(className="lucy-r-bar-fill"),
                                className="lucy-r-bar",
                                **{"aria-hidden": "true"},
                            ),
                        ]
                    ),
                ],
                className="lucy-r-progress",
                role="status",
            ),  # fmt: skip
            _btn(
                "Stopping…" if job.get("cancelling") else "Stop research",
                "lucy-r-stop",
                disabled=bool(job.get("cancelling")),
            ),  # fmt: skip
            html.P("You can keep chatting while she works.", className="muted small"),
        ]
    if mode == "confirm":
        return [
            head,
            html.Div(
                [
                    html.B(f"Start a new investigation of {c.label}?"),
                    html.P(
                        f"Lucy will search for team news and check all five areas. This uses "
                        f"up to US${need:.2f} of your AI allowance (usually less).",
                        className="small",
                    ),
                    html.Div(
                        [
                            _btn("Start research", "lucy-r-go", cls="ch-btn small lucy-r-go"),
                            _btn("Cancel", "lucy-r-back"),
                        ],
                        className="lucy-r-actions",
                    ),  # fmt: skip
                ],
                className="lucy-r-confirm",
                role="dialog",
                **{"aria-label": "Confirm a new investigation"},
            ),
        ]
    kids = [head, note]
    cand = ov.get("reuse")
    if ov.get("latest_run_id"):
        when = saved_line(ov["latest_at"])
        if cand:
            when += f" ({_ago(cand['age_minutes'])})"
        kids += [
            html.P(when, className="small lucy-r-when lucy-saved"),
            html.P(SAVED_FREE, className="muted small lucy-saved-free"),
            html.Div(
                [_btn("Run fresh research", "lucy-r-analyse", cls="ch-btn small")],
                className="lucy-r-actions",
            ),
            html.P(
                "Her findings are shown below."
                if ov.get("latest_accepted")
                else "Her last attempt didn't produce accepted findings.",
                className="muted small",
            ),  # fmt: skip
        ]
        if cand:
            kids.append(html.P(cand["freshness_note"], className="muted small"))
    else:
        kids += [
            html.Button(
                [icon("search", "ic-sm"), "Analyse Match"],
                id={"type": "lucy-r-analyse", "w": WORKSPACE},
                n_clicks=0,
                type="button",
                className="lucy-analyse",
            ),  # fmt: skip
            html.P(
                "Lucy checks team news and other factors across five areas, then talks you "
                "through what she finds and any change to the estimated goals.",
                className="muted small",
            ),
        ]
    kids.append(areas)
    return kids


# --------------------------------------------------------------- the findings
def _team(c, side: str) -> str:
    return c.home if side == "home" else c.away


def _effect_words(f: dict, c, numbers: bool) -> str:
    """Direction and amount, compact (numbers only where the research state permits). The
    sign is always explicit, so colour is never the only indication of direction."""
    team = _team(c, f["side"])
    if numbers and f.get("value") not in (None, ""):
        v = float(f["value"])
        sign = "\u2212" if v < 0 else ("+" if v > 0 else "\u00b1")
        return f"{sign}{abs(v):.2f} xG"
    d = f.get("direction")
    return {"down": f"works against {team}", "up": f"works in {team}'s favour"}.get(
        d, f"affects {team}"
    )


def _direction(f: dict, numbers: bool) -> str:
    """neg | pos | zero: the heading colour (muted coral, teal, neutral)."""
    if numbers and f.get("value") not in (None, ""):
        v = float(f["value"])
        return "neg" if v < 0 else ("pos" if v > 0 else "zero")
    return {"down": "neg", "up": "pos"}.get(f.get("direction"), "zero")


def _first_sentence(text: str | None) -> str:
    """The research's own rationale, shortened for the default view (the full text stays
    one click away; nothing is rewritten)."""
    t = " ".join((text or "").split())
    for end in (". ", "; "):
        k = t.find(end)
        if 0 < k < 220:
            return t[: k + 1].rstrip(";") + ("" if end == ". " else ".")
    return t if len(t) <= 220 else t[:217].rstrip() + "\u2026"


def _summary(v: dict) -> list:
    """The executive summary (teal card). A recovery note inside the sealed summary is shown
    as a plain sentence, with any withdrawn sentences one click away."""
    text, _, recovered = recovery_view.clean(v.get("summary"))
    out = [html.P(text, className="lucy-f-summary")]
    rec = v.get("recovery") or {}
    if recovered or rec:
        gone = rec.get("summary_withdrawn") or []
        note = ("An automatic check excluded some evidence from this research and withdrew "
                "the reasoning that relied on it; the details are shown with each adjustment "
                "below.")  # fmt: skip
        kids = [html.Span(note)]
        if gone:
            kids.append(html.Details([html.Summary("Withdrawn from this summary"),
                                      html.Ul([html.Li(html.Q(t)) for t in gone])],
                                     className="lucy-details"))  # fmt: skip
        out.append(html.Div(kids, className="small muted lucy-f-rec"))
    return out


def _recovery_detail(f: dict, c, rec: dict | None, marked: list[str]) -> list:
    """What recovery changed in this area, in words (WP2.3): the adjustment that remains,
    the evidence excluded and why, the reasoning withdrawn, and any effect removed. Read
    from the sealed recovery record; nothing is rewritten or hidden."""
    area = ((rec or {}).get("areas") or {}).get(f.get("category")) or {}
    ids = sorted(set(marked) | set(area.get("citations_dropped") or []))
    if not ids and not area:
        return []
    why = {e["id"]: e["reason"] for e in (rec or {}).get("excluded") or []}
    names = ", ".join(f"evidence {i}" for i in ids) or "some evidence"
    removed = area.get("effects_removed") or []
    withdrawn = bool(area.get("withdrawn")) or bool(marked)
    # each sentence states only what the sealed record shows: excluded evidence, withdrawn
    # written reasoning, a kept or a removed adjustment (no replacement reasoning)
    lead = f"An automatic check excluded {names} because it failed validation."
    if withdrawn:
        lead += (" Part of Lucy's written reasoning for this area relied on it and was "
                 "withdrawn; it is listed below and is not used.")  # fmt: skip
    if area.get("kept"):
        lead += (" This adjustment stays: its remaining evidence was rechecked and supports it "
                 "on its own, at the same value.")  # fmt: skip
    elif removed:
        one = len(removed) == 1
        lead += (f" {'An adjustment' if one else str(len(removed)) + ' adjustments'} in this "
                 f"area that depended on it {'was' if one else 'were'} removed. The adjustment "
                 "shown here did not depend on it and is unchanged; the area's total was "
                 "recalculated from the adjustments that remain.")  # fmt: skip
    else:
        lead += " The adjustment shown here did not depend on it and is unchanged."
    items = [html.Li(f"Excluded evidence {i}: {why.get(i, 'it did not pass the evidence checks')}"
                     ".") for i in ids]  # fmt: skip
    items += [html.Li(["Withdrawn reasoning (not used): ", html.Q(t)])
              for t in area.get("withdrawn") or []]  # fmt: skip
    for e in area.get("effects_removed") or []:
        team = _team(c, e.get("side")) if e.get("side") in ("home", "away") else "a team"
        val = e.get("value")
        amount = f" ({float(val):+.2f} xG)".replace("-", "\u2212") if val not in (None, "") else ""
        items.append(html.Li(f"Removed adjustment for {team}{amount}: {e.get('because')}."))
    return [
        html.P(lead, className="small lucy-f-rec"),
        html.Details([html.Summary("What the check changed"),
                      html.Ul(items, className="small lucy-f-rec-list")],
                     className="lucy-details lucy-f-rec-details"),
    ]  # fmt: skip


def _factor(f: dict, c, numbers: bool, rec: dict | None = None) -> html.Div:
    """One material adjustment: one prominent heading line (team, area and signed amount,
    coloured by direction), a concise football reason, then the supporting evidence and any
    recovery detail behind expanders (CP9.6 Stage 2 A; owner refinements WP2.2/2.3)."""
    ev = f.get("evidence") or []
    why, marked, _ = recovery_view.clean(f.get("rationale"))
    short = _first_sentence(why) or f"Because of {f['mechanism']}."
    detail = []
    if why and short != why:
        detail.append(html.P(why, className="small lucy-f-why-full"))
    detail.append(html.P(f"Mechanism: {f['mechanism']}", className="muted small"))
    if ev:
        detail.append(
            html.Ul(
                [
                    html.Li(
                        [
                            html.B(f"{e['id']} ", className="lucy-f-evid") if e.get("id") else None,
                            html.Span(e.get("claim") or ""),
                            html.Br(),
                            html.Span(
                                [
                                    e.get("publisher") or "",
                                    " \u00b7 ",
                                    _local(e.get("published_at")),
                                ],
                                className="muted small",
                            ),  # fmt: skip
                            " ",
                            html.A(
                                "source",
                                href=e.get("url"),
                                target="_blank",
                                rel="noopener noreferrer",
                                className="small",
                            )
                            if e.get("url")
                            else None,  # fmt: skip
                        ]
                    )
                    for e in ev
                ],
                className="lucy-f-evidence",
            )
        )
    tone = _direction(f, numbers)
    return html.Div(
        [
            html.H4(
                [
                    f"{_team(c, f['side'])} {f['area']}: ",
                    html.Span(
                        _effect_words(f, c, numbers),
                        className="lucy-f-amt",
                        title="estimated goals" if numbers else None,
                    ),
                ],
                className=f"lucy-f-head lucy-f-{tone}",
            ),  # fmt: skip
            html.P(short, className="lucy-f-why"),
            *_recovery_detail(f, c, rec, marked),
            html.Details(
                [
                    html.Summary(f"Supporting evidence ({len(ev)})" if ev else "More detail"),
                    *detail,
                ],
                className="lucy-details",
            ),  # fmt: skip
        ],
        className="lucy-f",
    )


def _revisions(v: dict) -> list:
    out = []
    for r in v.get("revisions", []):
        if r.get("decision"):
            out.append(html.P(f"Revision {r['seq']}: {r['decision']}.", className="muted small"))
            continue
        out.append(
            html.Div(
                [
                    html.B(f"Lucy proposes revision {r['seq']}"),
                    html.P(r.get("reason") or "", className="small"),
                    html.Div(
                        [
                            html.Button(
                                "Approve",
                                id={"type": "lucy-r-decide", "seq": r["seq"], "d": "approved"},
                                n_clicks=0,
                                type="button",
                                className="ch-btn small lucy-r-go",
                            ),
                            html.Button(
                                "Decline",
                                id={"type": "lucy-r-decide", "seq": r["seq"], "d": "declined"},
                                n_clicks=0,
                                type="button",
                                className="ch-btn small",
                            ),
                        ],
                        className="lucy-r-actions",
                    ),  # fmt: skip
                    html.P(
                        "Approving updates Lucy's research view only. Nothing is applied "
                        "to Your View.",
                        className="muted small",
                    ),  # fmt: skip
                ],
                className="lucy-rev",
            )
        )
    return out


def _cap(x) -> str:
    """A maximum charge, rounded up to the cent (never understated)."""
    from decimal import ROUND_UP, Decimal

    return f"{Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_UP)}"


def _pp(x) -> str:
    return pct1(float(x)) if x is not None else "—"


def _discussion(svc, v: dict, c, numbers: bool, confirm: dict | None) -> html.Div:
    """Discuss with Lucy: the exchange so far, what it changes, and the challenge box.
    A challenge is a separate paid check by Lucy, confirmed first."""
    from diski9.lucy.collaboration import assessment_reserved_usd

    d = v.get("discussion") or {}
    kids = [html.H3("Discuss with Lucy", className="ml-card-title"),
            html.P("Think Lucy has missed something or got the size of an effect wrong? Tell "
                   "her, and she'll reassess it properly against her research.",
                   className="muted small")]  # fmt: skip
    for r in d.get("rounds") or []:
        if r["who"] == "owner":
            kids.append(html.Div(html.Div(r["text"], className="lucy-text"),
                                 className="lucy-msg owner lucy-j-owner"))  # fmt: skip
        else:
            kids.append(html.Div([
                html.Span(className="lucy-avatar"),
                html.Div([
                    html.Span(r["outcome"], className="lucy-j-outcome"),
                    html.Div(r.get("rationale") or "", className="lucy-text"),
                    html.Div("Your point: " + ", ".join(r.get("standings") or []),
                             className="muted small") if r.get("standings") else None,
                    html.Div("Only if: " + "; ".join(x for x in r["conditions"] if x),
                             className="small lucy-j-cond") if r.get("conditions") else None,
                    html.Div(["What could change this: ", r["uncertainty"]],
                             className="muted small") if r.get("uncertainty") else None,
                ], className="lucy-body"),
            ], className="lucy-msg lucy lucy-j-lucy"))  # fmt: skip
    active = [a for a in d.get("active") or [] if not a.get("conditional")]
    if numbers and active and d.get("finals") and v.get("finals"):
        fin, rfin = d["finals"], v["finals"]
        rp, dp = (v.get("probabilities") or {}).get("research") or {}, d.get("probabilities") or {}
        rows = [
            html.Tr(
                [
                    html.Th(_team(c, s), scope="row"),
                    html.Td(rfin[s]["final"], className="num"),
                    html.Td(fin[s], className="num strong"),
                ]
            )
            for s in ("home", "away")
        ]
        rows += [html.Tr([html.Th(lbl, scope="row"), html.Td(_pp(rp.get(k)), className="num"),
                          html.Td(_pp(dp.get(k)), className="num strong")])
                 for k, lbl in MARKET_KEYS["1X2"]]  # fmt: skip
        kids.append(html.Div([
            html.Div("What the discussion changes", className="lucy-card-k"),
            html.Table([html.Thead(html.Tr([html.Th(""),
                                            html.Th("Lucy's research", className="num"),
                                            html.Th("After discussion", className="num")])),
                        html.Tbody(rows)], className="grid compact ref-table lucy-j-impact"),
            html.P("A discussed view, not active research: it becomes part of Lucy's research "
                   "only through a revision you approve.", className="muted small"),
        ], className="lucy-j-change"))  # fmt: skip
    for cs in d.get("conditional") or []:
        line = ["Only if ", "; ".join(cs.get("texts") or cs.get("conditions") or []), ": "]
        if numbers and cs.get("finals"):
            f = cs["finals"]
            line.append(f"{_team(c, 'home')} {f['home']}, {_team(c, 'away')} {f['away']}")
        kids.append(html.P([html.B("Conditional scenario (not active). "), *line],
                           className="small lucy-j-cond"))  # fmt: skip
    status = svc.research_challenge_status(v["run_id"]) if svc is not None else None
    if status and status.get("running"):
        kids.append(html.Div([html.Div(className="lucy-r-spin"),
                              html.B("Lucy is reassessing your point")],
                             className="lucy-r-progress", role="status"))  # fmt: skip
        return html.Div(kids, className="ml-card lucy-f-card lucy-j")
    if status and not status.get("running") and status.get("outcome") not in (None, "assessed"):
        from diski9.lucy.collaboration import MESSAGES as JM

        kids.append(
            html.P(
                JM.get(status["outcome"], JM["refused"]).format(needed=assessment_reserved_usd()),
                className="lucy-r-msg",
                role="status",
            )
        )
    options = [{"label": "A general point", "value": "general"}] + [
        {"label": f"{f['area']} · {_team(c, f['side'])}",
         "value": json.dumps({"category": f["category"], "side": f["side"],
                              "event_key": f.get("event_key")})}
        for f in v.get("factors") or [] if f.get("category")
    ]  # fmt: skip
    confirm = confirm or {}
    from diski9.lucy.collaboration import OWNER_KINDS

    kinds = [{"label": "Let Lucy decide", "value": "auto"}] + [
        {"label": label, "value": k} for k, label in OWNER_KINDS.items()
    ]
    kids += [
        dcc.Dropdown(id={"type": "lucy-j-target", "w": WORKSPACE}, options=options,
                     value=confirm.get("target") or (options[1]["value"] if len(options) > 1
                                                     else "general"),
                     clearable=False, className="lucy-j-target"),
        dcc.Textarea(id={"type": "lucy-j-text", "w": WORKSPACE}, value=confirm.get("text", ""),
                     placeholder="For example: his replacement has scored once all season, so "
                     "the absence matters more than you allowed.", maxLength=1500,
                     className="lucy-j-text"),
        html.Div([
            dcc.Dropdown(id={"type": "lucy-j-kind", "w": WORKSPACE}, options=kinds,
                         value=confirm.get("kind") or "auto", clearable=False,
                         className="lucy-j-kind"),
            dcc.Input(id={"type": "lucy-j-source", "w": WORKSPACE}, type="text",
                      value=confirm.get("source", ""), maxLength=200,
                      placeholder="Source, if any (a link or publication)",
                      className="lucy-j-source"),
        ], className="lucy-j-meta"),
        html.P("Lucy weighs every point herself. New information can change the discussed "
               "view within the usual limits; it becomes part of her research only once "
               "research can verify it, and then only as a revision you approve.",
               className="muted small"),
    ]  # fmt: skip
    if confirm.get("text"):
        kids.append(html.Div([
            html.P(f"This is a separate check by Lucy: up to US${_cap(assessment_reserved_usd())} "
                   "of your AI allowance (usually less).", className="small"),
            html.Div([_btn("Ask Lucy", "lucy-j-go", cls="ch-btn small lucy-r-go"),
                      _btn("Cancel", "lucy-j-back")], className="lucy-r-actions"),
        ], className="lucy-r-confirm", role="dialog"))  # fmt: skip
    else:
        kids.append(html.Div(_btn("Ask Lucy to reassess", "lucy-j-ask", cls="ch-btn small"),
                             className="lucy-r-actions"))  # fmt: skip
    return html.Div(kids, className="ml-card lucy-f-card lucy-j")


def findings(svc, c, *, confirm: dict | None = None) -> list:
    """The "Lucy's research" panel for the match in context (empty without research)."""
    if svc is None or c is None:
        return []
    try:
        v = svc.research_view(c.fixture_id)
    except LucyRefused:
        return []
    if not v:
        return []
    if not v.get("available"):
        return [html.H2("Lucy's research", className="ref-title"),
                html.P(v.get("message", "Research unavailable."), className="muted")]  # fmt: skip
    numbers = v["state"] in ("A", "B") and bool(v.get("finals"))
    head = html.Div(
        [html.H2("Lucy's research", className="ref-title"),
         html.Span(saved_line(v.get("sealed_at")), className="lucy-saved"),
         html.Span(SAVED_FREE, className="lucy-prov muted"),
         html.Span(age_line(v, svc.runtime.clock()), className="lucy-prov",
                   title=f"Sealed {_local(v['sealed_at'])}"),
         html.Span(NOT_APPLIED, className="lucy-prov muted")],
        className="ref-top",
    )  # fmt: skip
    factors = v.get("factors") or []
    body = [
        html.Div(
            [
                html.H3("Lucy's recommendation", className="ml-card-title"),
                *_summary(v),
                html.Div(
                    [_factor(f, c, numbers, v.get("recovery")) for f in factors],
                    className="lucy-f-list",
                )
                if factors
                else html.P("Nothing material changed the picture.", className="muted"),
                html.P(
                    "Nothing material found in: " + ", ".join(v.get("nothing_material") or []),
                    className="muted small",
                )
                if v.get("nothing_material")
                else None,
            ],
            className="ml-card lucy-f-card",
        ),  # fmt: skip
    ]
    if numbers:
        # CP9.6 Stage 2 (A): the numbers live once, in the Match Reference's "Lucy's
        # research" column (estimated goals, probabilities and odds); no Impact card here
        body.append(html.P("The resulting estimated goals and probabilities are in the Match "
                           "Reference below, in the Lucy's research column.",
                           className="muted small"))  # fmt: skip
    else:
        body.append(html.P("No model estimate for this match, so Lucy describes the effects in "
                           "words rather than numbers.", className="muted small"))  # fmt: skip
    if v.get("uncertainty"):
        body.append(html.P(["What could change this: ", v["uncertainty"]],
                           className="small lucy-f-unc"))  # fmt: skip
    collab = [
        html.Button(
            "Discuss further",
            id={"type": "lucy-chip", "w": WORKSPACE, "i": DISCUSS_INDEX},
            n_clicks=0,
            type="button",
            className="ch-btn small",
        ),  # fmt: skip
    ]
    conds = (v.get("discussion") or {}).get("open_conditions") or []
    if v.get("agreed"):
        collab.append(html.Span([icon("check", "ic-sm"), " You agreed with this view"
                                 + (" (on its conditions)" if conds else "")],
                                className="lucy-agreed"))  # fmt: skip
    elif conds:
        # conditional positions are only agreed conditionally, naming every condition
        collab.append(_btn("I agree, if these conditions hold", "lucy-r-agree"))
        collab.append(html.Ul([html.Li(c.get("text") or c["id"]) for c in conds],
                              className="small lucy-j-cond"))  # fmt: skip
    else:
        collab.append(_btn("I agree with this view", "lucy-r-agree"))
    body += [
        html.Div(_revisions(v), className="lucy-revs"),
        _discussion(svc, v, c, numbers, confirm),
        html.Div(collab, className="lucy-r-actions lucy-collab"),
        html.P("Only you can approve a revision or record agreement. Applying a view to Your "
               "View comes later and always needs your action.", className="muted small"),
    ]  # fmt: skip
    return [head, html.Div(body, className="lucy-f-body")]


# ------------------------------------------------------------------- callbacks
def register(app, service, current_context, refresh_reference) -> None:
    """``current_context()`` -> the match in context; ``refresh_reference(c)`` -> the
    Match Reference children (so the research column follows every change)."""

    @app.callback(
        Output({"type": "lucy-research", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-findings", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-ref", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-r-poll", "w": ALL}, "disabled"),
        Input({"type": "lucy-r-analyse", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-r-go", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-r-back", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-r-stop", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-r-poll", "w": ALL}, "n_intervals"),
        Input({"type": "lucy-r-decide", "seq": ALL, "d": ALL}, "n_clicks"),
        Input({"type": "lucy-r-agree", "w": ALL}, "n_clicks"),
        State({"type": "lucy-research", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-r-poll", "w": ALL}, "id"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    def lucy_research(analyse, go, back, stop, ticks, decide, agree, r_ids, f_ids, ref_ids,
                      p_ids, bound):  # fmt: skip
        svc = service()
        trig = ctx.triggered_id
        if svc is None or not isinstance(trig, dict):
            raise PreventUpdate
        kind = trig["type"]
        clicked = {"lucy-r-analyse": analyse, "lucy-r-go": go, "lucy-r-back": back,
                   "lucy-r-stop": stop, "lucy-r-decide": decide, "lucy-r-agree": agree}  # fmt: skip
        if kind in clicked and not any(clicked[kind]):
            raise PreventUpdate  # rendered, not clicked
        try:
            c = current_context()
        except LucyRefused:
            raise PreventUpdate from None
        if c is None:
            raise PreventUpdate
        if kind != "lucy-r-poll" and not svc.is_current(bound):
            # drawn for another match, or an earlier selection of this one (a dialog left
            # open across a switch, a stale Approve button): nothing is started, decided
            # or agreed; the panels are redrawn for the match actually in context
            running = bool((svc.research_progress(c.fixture_id) or {}).get("status")
                           == "running")  # fmt: skip
            return ([research_card(svc, c, message=CONTEXT_CHANGED) for _ in r_ids],
                    [findings(svc, c) for _ in f_ids],
                    [refresh_reference(c) for _ in ref_ids],
                    [not running] * len(p_ids))  # fmt: skip
        mode = message = None
        refresh = False
        try:
            if kind == "lucy-r-analyse":
                mode = "confirm"
            elif kind == "lucy-r-go":
                res = svc.research_start(c.fixture_id, confirmed=True)
                if res != "started":
                    message = MESSAGES.get(res, MESSAGES["failed"]).format(needed=reserved_usd())
            elif kind == "lucy-r-stop":
                svc.research_cancel(c.fixture_id)
            elif kind == "lucy-r-poll":
                v0 = svc.research_view(c.fixture_id)
                js = svc.research_challenge_status(v0["run_id"]) if v0 and v0.get(
                    "available") else None  # fmt: skip
                if js and js.get("running"):
                    return ([no_update] * len(r_ids), [no_update] * len(f_ids),
                            [no_update] * len(ref_ids), [False] * len(p_ids))  # fmt: skip
                pr = svc.research_progress(c.fixture_id)
                if pr and pr["status"] == "running":
                    return ([research_card(svc, c) for _ in r_ids], [no_update] * len(f_ids),
                            [no_update] * len(ref_ids), [False] * len(p_ids))  # fmt: skip
                if pr and pr["status"] != "completed":
                    message = MESSAGES.get(pr["status"], MESSAGES["failed"]).format(
                        needed=reserved_usd()
                    )
                refresh = True
            elif kind == "lucy-r-decide":
                v = svc.research_view(c.fixture_id)
                svc.research_decide(v["run_id"], trig["seq"], trig["d"])
                refresh = True
            elif kind == "lucy-r-agree":
                v = svc.research_view(c.fixture_id)
                svc.research_agree(v["run_id"])
                refresh = True
        except LucyRefused:
            raise PreventUpdate from None
        except Exception:  # noqa: BLE001 - shown plainly, never a crash
            message = MESSAGES["failed"]
        running = bool((svc.research_progress(c.fixture_id) or {}).get("status") == "running")
        return (
            [research_card(svc, c, mode=mode, message=message) for _ in r_ids],
            [findings(svc, c) for _ in f_ids] if refresh or kind != "lucy-r-analyse"
            else [no_update] * len(f_ids),
            [refresh_reference(c) for _ in ref_ids] if refresh else [no_update] * len(ref_ids),
            [not running] * len(p_ids),
        )  # fmt: skip

    @app.callback(
        Output({"type": "lucy-findings", "w": ALL}, "children", allow_duplicate=True),
        Output({"type": "lucy-r-poll", "w": ALL}, "disabled", allow_duplicate=True),
        Input({"type": "lucy-j-ask", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-j-go", "w": ALL}, "n_clicks"),
        Input({"type": "lucy-j-back", "w": ALL}, "n_clicks"),
        State({"type": "lucy-j-text", "w": ALL}, "value"),
        State({"type": "lucy-j-target", "w": ALL}, "value"),
        State({"type": "lucy-j-kind", "w": ALL}, "value"),
        State({"type": "lucy-j-source", "w": ALL}, "value"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-r-poll", "w": ALL}, "id"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    def lucy_judge(ask, go, back, texts, targets, kinds, sources, f_ids, p_ids, bound):
        """Ask Lucy to reassess: confirm the paid check, then run it (polled)."""
        svc = service()
        trig = ctx.triggered_id
        if svc is None or not isinstance(trig, dict):
            raise PreventUpdate
        clicked = {"lucy-j-ask": ask, "lucy-j-go": go, "lucy-j-back": back}[trig["type"]]
        if not any(clicked):
            raise PreventUpdate
        try:
            c = current_context()
            v = svc.research_view(c.fixture_id) if c is not None else None
        except LucyRefused:
            raise PreventUpdate from None
        if not v or not v.get("available"):
            raise PreventUpdate
        if trig["type"] != "lucy-j-back" and not svc.is_current(bound):
            return [findings(svc, c) for _ in f_ids], [no_update] * len(p_ids)
        text = (texts or [""])[0] or ""
        target = (targets or ["general"])[0] or "general"
        kind = (kinds or ["auto"])[0] or "auto"
        source = ((sources or [""])[0] or "").strip()
        poll = [no_update] * len(p_ids)
        if trig["type"] == "lucy-j-ask":
            if not text.strip():
                raise PreventUpdate
            return [findings(svc, c, confirm={"text": text, "target": target, "kind": kind,
                                              "source": source})
                    for _ in f_ids], poll  # fmt: skip
        if trig["type"] == "lucy-j-back":
            return [findings(svc, c) for _ in f_ids], poll
        tgt = None if target == "general" else json.loads(target)
        try:
            svc.research_challenge(v["run_id"], text, target=tgt, confirmed=True,
                                   kind=None if kind == "auto" else kind,
                                   source=source or None)  # fmt: skip
        except LucyRefused:
            raise PreventUpdate from None
        return [findings(svc, c) for _ in f_ids], [False] * len(p_ids)


__all__ = ["DISCUSS_INDEX", "DISCUSS_TEXT", "findings", "register", "research_card"]
