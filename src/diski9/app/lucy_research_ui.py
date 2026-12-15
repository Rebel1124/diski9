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

import re
from decimal import Decimal

from dash import ALL, Input, Output, State, ctx, html, no_update
from dash.exceptions import PreventUpdate

from diski9.lucy import recovery_view
from diski9.lucy.research import AREAS, MESSAGES, reserved_usd
from diski9.lucy.service import LucyRefused
from diski9.lucy.xg_text import signed_xg

from .data import pct1
from .icons import icon
from .lucy_markdown import REL, Refs, prose, safe_href

WORKSPACE = "lw"
DISCUSS_INDEX = 99  # the "Discuss further" chip (sent as a conversation turn)
DISCUSS_TEXT = "Let's discuss your research findings."
NOT_APPLIED = "Not applied to Your View, selections or portfolios"
HISTORY_NOTE = (
    "Newer research or an approved revision replaced the research your earlier accepted "
    "reassessments were made on. They remain in history but are no longer part of Lucy's "
    "current assessment."
)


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
        if ov.get("reuse_note"):  # CP9.7 Stage 2a (T-4): earlier research instructions
            kids.append(html.P(ov["reuse_note"], className="muted small lucy-r-reuse-note"))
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
        return signed_xg(f["value"])  # rounded first: zero reads "0.00 xG" (enhancement I)
    d = f.get("direction")
    return {"down": f"works against {team}", "up": f"works in {team}'s favour"}.get(
        d, f"affects {team}"
    )


def _direction(f: dict, numbers: bool) -> str:
    """neg | pos | zero: the heading colour (muted coral, teal, neutral)."""
    if numbers and f.get("value") not in (None, ""):
        words = signed_xg(f["value"])  # the colour follows the rounded, shown amount
        return "neg" if words[0] == "\u2212" else ("pos" if words[0] == "+" else "zero")
    return {"down": "neg", "up": "pos"}.get(f.get("direction"), "zero")


_LINKISH = re.compile(r"\[[^\]]*\]\([^)]*\)|https?://\S+")


def _first_sentence(text: str | None) -> str:
    """The research's own rationale, shortened for the default view (the full text stays
    one click away; nothing is rewritten)."""
    t = " ".join((text or "").split())
    # never cut inside a link ([name](url) or a bare URL): a cut there moves before it
    spans = [m.span() for m in _LINKISH.finditer(t)]

    def safe(k: int) -> int:
        return next((a for a, b in spans if a < k < b), k)

    for end in (". ", "; "):
        k = t.find(end)
        while k > 0 and any(a < k < b for a, b in spans):
            k = t.find(end, k + 1)
        if 0 < k < 220:
            return t[: k + 1].rstrip(";") + ("" if end == ". " else ".")
    if len(t) <= 220:
        return t
    return t[: safe(217)].rstrip() + "\u2026"


def refs(v: dict, c) -> Refs:
    """What the sealed prose may refer to (CP9.6 enhancement F): this run's listed
    evidence (id -> its source and title) and the current fixture's id and name. Used for
    presentation only; the sealed text, ids and URLs are not changed."""
    ev = {}
    for i, e in (v.get("evidence_refs") or {}).items():
        when = e.get("published_at")
        title = " \u00b7 ".join(x for x in (e.get("publisher") or "Source",
                                            _dated(when) if when else "") if x)  # fmt: skip
        ev[i] = {"url": e.get("url"), "title": title}
    return Refs(evidence=ev, fixture=(c.fixture_id, c.label) if c is not None else None)


def _summary(v: dict, rf: Refs | None = None) -> list:
    """The executive summary (teal card): the sealed summary with any recovery marker
    removed for display (the sealed text is unchanged). What the automatic check withdrew
    is listed in the Research validation details section (refinement F)."""
    text, _, _ = recovery_view.clean(v.get("summary"))
    return [html.P(prose(text, rf), className="lucy-f-summary")]


def _integrity(f: dict, rec: dict | None) -> list:
    """A material research integrity concern stays visible on the adjustment itself
    (refinement F): an adjustment that the automatic check left with no supporting
    evidence. Recovery normally removes such an adjustment; this is never hidden."""
    if not rec or f.get("evidence"):
        return []
    area = (rec.get("areas") or {}).get(f.get("category")) or {}
    if not area.get("citations_dropped"):
        return []
    return [html.P([icon("info", "ic-sm"), " Research integrity: this adjustment has no "
                    "supporting evidence left after the automatic check. Treat it with "
                    "caution; see Research validation details."],
                   className="small lucy-f-integrity", role="note")]  # fmt: skip


def _factor(f: dict, c, numbers: bool, rec: dict | None = None, rf: Refs | None = None) -> html.Div:
    """One material adjustment: one prominent heading line (team, area and signed amount,
    coloured by direction), a concise football reason, then the supporting evidence and any
    recovery detail behind expanders (CP9.6 Stage 2 A; owner refinements WP2.2/2.3)."""
    ev = f.get("evidence") or []
    why, marked, _ = recovery_view.clean(f.get("rationale"))
    short = _first_sentence(why) or f"Because of {f['mechanism']}."
    detail = []
    if why and short != why:
        detail.append(html.P(prose(why, rf), className="small lucy-f-why-full"))
    detail.append(html.P(f"Mechanism: {f['mechanism']}", className="muted small"))
    if ev:
        detail.append(
            html.Ul(
                [
                    html.Li(
                        [
                            html.B(f"{e['id']} ", className="lucy-f-evid") if e.get("id") else None,
                            html.Span(prose(e.get("claim"), rf)),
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
                                href=safe_href(e.get("url")),
                                target="_blank",
                                rel=REL,
                                className="small",
                            )
                            if safe_href(e.get("url"))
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
            html.P(prose(short, rf), className="lucy-f-why"),
            *_integrity(f, rec),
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


def _validation(v: dict, c) -> html.Details | None:
    """Research validation details (refinement F, owner options A and B): one collapsed
    section, shown only when the automatic check changed something. It lists, from the
    sealed recovery record: excluded evidence and why; reasoning withdrawn in each area
    (quoted, not used), including areas without an adjustment; areas whose remaining
    reasoning was partly withdrawn; removed adjustments; and coverage changes. Excluded
    and withdrawn material is never shown among the active supporting evidence."""
    rec = v.get("recovery") or {}
    if not rec:
        return None
    items = []
    for e in rec.get("excluded") or []:
        items.append(html.Li(f"Excluded evidence {e['id']}: {e['reason']}."))
    for t in rec.get("summary_withdrawn") or []:
        items.append(html.Li(["Withdrawn from the summary (not used): ", html.Q(t)]))
    for key, area in sorted((rec.get("areas") or {}).items()):
        name = AREAS.get(key, key)
        for t in area.get("withdrawn") or []:
            items.append(html.Li([f"{name}, withdrawn reasoning (not used): ", html.Q(t)]))
        for e in area.get("effects_removed") or []:
            team = _team(c, e["side"]) if e.get("side") in ("home", "away") else "a team"
            val = e.get("value")
            amount = f" ({signed_xg(val)})" if val not in (None, "") else ""
            items.append(html.Li(f"{name}: removed adjustment for {team}{amount}, because "
                                 f"{e.get('because')}."))  # fmt: skip
        if area.get("kept"):
            items.append(html.Li(f"{name}: the adjustment stays; its remaining evidence was "
                                 "rechecked and supports it on its own."))  # fmt: skip
    partly = [AREAS.get(k, k) for k in rec.get("partly_withdrawn") or []]
    if partly:
        items.append(html.Li(
            "Partly withdrawn reasoning: in " + ", ".join(partly) + ", part of Lucy's written "
            "reasoning was withdrawn. What remains there was not rewritten or re-verified, "
            "so read it with that in mind."))  # fmt: skip
    if rec.get("coverage_changes"):
        n = rec["coverage_changes"]
        items.append(html.Li(f"{n} coverage note{'s' if n != 1 else ''} lost a citation of "
                             "excluded evidence."))  # fmt: skip
    return html.Details(
        [html.Summary("Research validation details"),
         html.P("An automatic check reviewed this research before it was saved. Nothing "
                "listed here is used; the findings above show only what passed.",
                className="small muted"),
         html.Ul(items, className="small lucy-f-rec-list")],
        className="lucy-details lucy-validation",
    )  # fmt: skip


def _go(label: str, token: str, cls: str = "ch-btn small") -> html.Button:
    """A consequential action: it carries its signed confirmation token (Stage 3) and
    runs through the same confirmation path as the cards in the chat."""
    return html.Button(label, id={"type": "lucy-card-go", "w": WORKSPACE, "t": token},
                       n_clicks=0, type="button", className=cls)  # fmt: skip


def _revisions(v: dict, toks: dict | None = None, rf: Refs | None = None) -> list:
    """Formal revisions. Option B: a revision Lucy proposed in conversation before her
    reassessments became her current assessment is superseded and can only be declined
    (the server refuses approval too)."""
    out = []
    for r in v.get("revisions", []):
        if r.get("decision"):
            out.append(html.P(f"Revision {r['seq']} {r['decision']}.", className="muted small"))
            continue
        pair = ((toks or {}).get("decide") or {}).get(r["seq"]) or {}
        legacy = r.get("proposed_by") == "assistant"
        buttons = [
            _go("Approve revision", pair["approved"], "ch-btn small lucy-r-go")
            if pair.get("approved")
            else None,
            _go("Decline", pair["declined"]) if pair.get("declined") else None,
        ]
        out.append(
            html.Div(
                [
                    html.B("Lucy's earlier proposed revision" if legacy
                           else "Update Lucy's research?"),
                    html.P(prose(r.get("reason"), rf), className="small lucy-f-text"),
                    html.Div([b for b in buttons if b], className="lucy-r-actions")
                    if any(buttons) else None,
                    html.P("Superseded by Lucy's current assessment: it can only be declined."
                           if legacy else "Free. Saves this as an approved revision. Your "
                           "original research remains available. Nothing is applied to Your "
                           "View.", className="muted small"),
                ],
                className="lucy-rev",
            )
        )  # fmt: skip
    return out


def _cap(x) -> str:
    """A maximum charge, rounded up to the cent (never understated)."""
    from decimal import ROUND_UP, Decimal

    return f"{Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_UP)}"


def _pp(x) -> str:
    return pct1(float(x)) if x is not None else "—"


CONTINUE = (
    "Want to challenge Lucy's findings or discuss an adjustment? Continue the "
    "conversation with her in the chat."
)
WHAT_COULD_CHANGE = "What could change this?"


def what_could_change(v: dict, rf: Refs | None = None):
    """The "What could change this?" popover (CP9.6 enhancement F): the research's own
    uncertainty text, complete and unedited, behind a collapsed native disclosure inside
    Lucy's recommendation (mouse, keyboard and touch work without script; ``diski9.js``
    adds Escape and outside-click dismissal). Presentation only: it has no id and no
    callback, so opening or closing it changes nothing and calls nothing."""
    text = v.get("uncertainty")
    if not text:
        return None
    return html.Details(
        [
            html.Summary([icon("info", "ic-sm"), html.Span(WHAT_COULD_CHANGE)],
                         className="lucy-wcc-sum"),
            html.Div(html.P(prose(text, rf), className="lucy-f-unc"),
                     className="lucy-wcc-pop", role="region",
                     **{"aria-label": WHAT_COULD_CHANGE}),
        ],
        className="lucy-wcc",
    )  # fmt: skip


def _discussed_factors(v: dict, sel: dict, c, numbers: bool) -> list:
    """The selected discussed view's adjustments (or a conditional scenario's), from the
    discussion's own active layer: replacements shown against Lucy's research value,
    additions as their own lines. Labelled; never research, never approved."""
    d = v.get("discussion") or {}
    cond = str(sel.get("view_value", "")).startswith("c")
    active = [a for a in d.get("active") or () if cond or not a.get("conditional")]
    research = {(f["category"], f["side"]): f for f in v.get("factors") or []}
    out = []
    for a in active:
        f = research.get((a.get("category"), a.get("side")))
        area = AREAS.get(a.get("category"), a.get("category"))
        line = {"side": a["side"], "value": a.get("value"), "direction": None}
        replaced = a.get("relation") == "overrides_research_effect" and f is not None
        was = (f" instead of {_effect_words(f, c, numbers)} in Lucy's research"
               if replaced else " in addition to Lucy's research")  # fmt: skip
        out.append(html.Div(
            [html.H4([f"{_team(c, a['side'])} {area}: ",
                      html.Span(_effect_words(line, c, numbers), className="lucy-f-amt")],
                     className=f"lucy-f-head lucy-f-{_direction(line, numbers)}"),
             html.P(f"Reassessed{was} (not yet accepted)." + (" Applies only if its "
                    "conditions hold." if a.get("conditional") else ""), className="lucy-f-why")],
            className="lucy-f lucy-f-discussed"))  # fmt: skip
    return out


def _accepted_factors(v: dict, c) -> list:
    """Option B: every accepted reassessment in Lucy's current assessment, against her
    original research value (from stored records: the anchor and the accepted values)."""
    from diski9.lucy import current
    from diski9.lucy.cards import goals_text as _xg

    a = v.get("assessment") or {}
    if a.get("kind") != "accepted":
        return []
    anchor = (v.get("discussion") or {}).get("anchor_values") or current.values_of_factors(v)
    out = []
    for sl in current.scope(anchor, a.get("values")):
        area = AREAS.get(sl["category"], sl["category"])
        out.append(html.Div(
            [html.H4([f"{_team(c, sl['side'])} {area}: ",
                      html.Span(_xg(Decimal(sl["after"])), className="lucy-f-amt")],
                     className="lucy-f-head"),
             html.P(f"Accepted reassessment (her original research: "
                    f"{_xg(Decimal(sl['before']))}).", className="lucy-f-why")],
            className="lucy-f lucy-f-accepted"))  # fmt: skip
    return out


def findings(svc, c, *, confirm: dict | None = None) -> list:
    """The "Lucy's research" panel for the match in context (empty without research).
    It follows the view selected in the Match Reference (plan §4A B)."""
    from .lucy_views import select

    if svc is None or c is None:
        return []
    try:
        v = svc.research_view(c.fixture_id)
        sel = select(v, svc.view_choice(c.fixture_id))
        toks = svc.panel_tokens(c.fixture_id)
        assessing = svc.assessing(c.fixture_id)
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
    showing = (sel or {}).get("view_value") or "research"
    banner = None
    if showing not in ("research", "original"):
        banner = html.P([html.B(sel.get("view_badge") or ""), " \u00b7 Shown with the Match "
                         "Reference below. Lucy's current assessment is one click away there."],
                        className="small lucy-view-note")  # fmt: skip
    elif sel and sel.get("view_note"):
        banner = html.P(sel["view_note"], className="small muted lucy-view-note")
    rf = refs(v, c)
    adjustments = (
        _discussed_factors(v, sel, c, numbers) if showing not in ("research", "original")
        else [*(_accepted_factors(v, c) if showing == "research" else []),
              *[_factor(f, c, numbers, v.get("recovery"), rf) for f in factors]]
    )  # fmt: skip
    body = [
        html.Div(
            [
                html.H3("Lucy's recommendation", className="ml-card-title"),
                *_summary(v, rf),
                banner,
                html.Div(adjustments, className="lucy-f-list") if adjustments
                else html.P("Nothing material changed the picture.", className="muted"),
                html.P("Nothing material found in: " + ", ".join(v.get("nothing_material") or []),
                       className="muted small")
                if v.get("nothing_material") and showing == "research" else None,
                # CP9.6 enhancement F: what could change it, immediately above the invitation
                what_could_change(v, rf),
                # owner refinement R1: the invitation and the validation details belong to
                # the recommendation itself
                html.Div(CONTINUE, className="lucy-continue lucy-invite"),
                _validation(v, c),
            ],
            className="ml-card lucy-f-card",
        ),
    ]  # fmt: skip
    if numbers:
        body.append(html.P("The resulting estimated goals and probabilities are in the Match "
                           "Reference below.", className="muted small"))  # fmt: skip
    else:
        body.append(html.P("No model estimate for this match, so Lucy describes the effects in "
                           "words rather than numbers.", className="muted small"))  # fmt: skip
    collab = []
    if assessing:
        collab.append(html.P([html.Span(className="lucy-dots"), " Lucy is reassessing your point."],
                             className="small lucy-j-running", role="status"))  # fmt: skip
    # Option B (4A): accepted reassessments made on research that has since been replaced
    if v.get("earlier_acceptances"):
        collab.append(html.P(HISTORY_NOTE, className="small lucy-history-note"))
    # Option B: one acceptance, the same scope-bound card the conversation offers
    un = v.get("unaccepted") or {}
    if (v.get("assessment") or {}).get("kind") == "accepted":
        collab.append(html.Span([icon("check", "ic-sm"), " Lucy's current assessment "
                                 "includes your accepted reassessments."],
                                className="lucy-agreed"))  # fmt: skip
    elif v.get("agreed") and (v.get("discussion") or {}).get("open_conditions"):
        collab.append(html.Span([icon("check", "ic-sm"), " You agreed with Lucy's conditional "
                                 "scenario. It stays conditional and is not part of her "
                                 "current assessment."], className="lucy-agreed"))  # fmt: skip
    if toks.get("agree") and un.get("scope"):
        from diski9.lucy.cards import ACCEPT_COST, go_words, scope_lines

        lines = scope_lines(un["scope"], v, home=_team(c, "home"), away=_team(c, "away"))
        collab.append(html.Div(
            [html.B("Lucy's latest reassessment is not accepted yet"),
             *[html.Div([html.Span(w, className="lucy-cc-where"), " ",
                         html.Span(t, className="lucy-cc-delta")], className="lucy-cc-rev")
               for w, t in lines],
             _go(go_words(len(un["scope"])), toks["agree"], "ch-btn small lucy-r-go"),
             html.P(ACCEPT_COST, className="muted small")],
            className="lucy-accept"))  # fmt: skip
    body += [
        html.Div(_revisions(v, toks, rf), className="lucy-revs"),
        html.Div(collab, className="lucy-r-actions lucy-collab") if collab else None,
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
        State({"type": "lucy-research", "w": ALL}, "id"),
        State({"type": "lucy-findings", "w": ALL}, "id"),
        State({"type": "lucy-ref", "w": ALL}, "id"),
        State({"type": "lucy-r-poll", "w": ALL}, "id"),
        State("lucy-ctx-cur", "data"),
        prevent_initial_call=True,
    )
    def lucy_research(analyse, go, back, stop, ticks, r_ids, f_ids, ref_ids, p_ids,
                      bound):  # fmt: skip
        svc = service()
        trig = ctx.triggered_id
        if svc is None or not isinstance(trig, dict):
            raise PreventUpdate
        kind = trig["type"]
        clicked = {"lucy-r-analyse": analyse, "lucy-r-go": go, "lucy-r-back": back,
                   "lucy-r-stop": stop}  # fmt: skip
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


__all__ = ["CONTINUE", "DISCUSS_INDEX", "DISCUSS_TEXT", "findings", "register", "research_card"]
