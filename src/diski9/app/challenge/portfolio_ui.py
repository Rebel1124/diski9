"""Confirmed portfolios on the Leaderboard (Phase 8 CP7.2): the computer label, the
unranked "Confirmed portfolios" list and the read-only portfolio card.

Presentation only. Everything comes from
:mod:`diski9.backend.services.portfolios`, which authorises every request on the
server (signed-in active viewer, immutable deadline reached on the database clock,
eligibility and current sharing consent, stream). Elements carry only display names
and opaque references; a reference is never authorisation. The card reuses the
confirmed-entry card's layout (bucket columns, chips, pick lines, verdict tags).
"""

from __future__ import annotations

from dash import html

from . import components as c

COMPUTER_TITLE = "Computer opponent: follows fixed selection rules"


def computer_chip() -> html.Span:
    """The compact Computer label with its robot icon (identity decided on the server)."""
    return html.Span([c.icon("robot", "ic-sm"), "Computer"], className="lb-computer",
                     title=COMPUTER_TITLE)  # fmt: skip


def name_parts(name: str, computer: bool, ref: str | None, is_me: bool = False) -> list:
    """A leaderboard name: "You" tag, the name (a link when the viewer may open the
    portfolio now) and the Computer label."""
    label = (
        html.Button(
            name,
            id=c.T("lbp-open", ref),
            n_clicks=0,
            className="lb-name lb-pf-link",
            title=f"View {name}'s confirmed portfolio",
        )  # fmt: skip
        if ref
        else html.Span(name, className="lb-name")
    )
    return [
        html.Span("You · ", className="lb-you-tag") if is_me else None,
        label,
        computer_chip() if computer else None,
    ]


def counts_text(entries: int, computers: int) -> str:
    """ "24 entries · 4 participants · 20 computer" (aggregate counts only)."""
    humans = entries - computers
    return (f"{entries:,} {'entry' if entries == 1 else 'entries'} · "
            f"{humans:,} {'participant' if humans == 1 else 'participants'} · "
            f"{computers:,} computer")  # fmt: skip


def detail_slot() -> html.Div:
    return html.Div(id=c.T("lb-pf", "w"), className="lb-pf-slot", **{"aria-live": "polite"})


def confirmed_section(engine, round_id, stream: str, viewer, secret, show_dev: bool):
    """The unranked list between entry closure and results publication (or for a
    round declared void, which has no ranked rows)."""
    from diski9.backend.services import portfolios as pf

    try:
        cl = pf.confirmed_list(engine, round_id, viewer=viewer, secret=secret, stream=stream,
                               include_development=show_dev)  # fmt: skip
    except pf.PortfolioAccess as exc:
        if exc.code == "sign_in":
            return html.Div(
                [html.H3("Confirmed portfolios", className="ch-h3"),
                 html.P("Sign in to view confirmed portfolios.", className="muted small")],
                className="ch-card ch-compact lb-confirmed",
            )  # fmt: skip
        return None  # before the entry deadline: nothing is revealed
    items = [
        html.Li(name_parts(i.name, i.computer, i.ref, i.is_me), className="lb-confirmed-item")
        for i in cl.items
    ]
    count = counts_text(cl.entries, cl.computers)
    if cl.private:
        count += f" · {cl.private:,} not shared"
    return html.Div(
        [
            html.H3("Confirmed portfolios", className="ch-h3"),
            html.P(
                "Entries have closed. Results are not published yet, so portfolios are "
                "listed alphabetically, with no positions, returns or points.",
                className="muted small",
            ),
            html.P(count, className="small lb-counts"),
            html.Ul(items, className="lb-confirmed-list")
            if items
            else html.P("No shared portfolios in this round.", className="muted small"),
            html.P(
                "Participants choose whether to share their portfolios (Account settings). "
                "Computer opponents' portfolios are always shown.",
                className="muted small",
            ),
        ],
        className="ch-card ch-compact lb-confirmed",
    )


def _when(at) -> str:
    from . import leaderboards_ui as lbu

    return lbu.sast(at)


def _result_line(res) -> html.Div:
    from . import leaderboards_ui as lbu

    if res.round_void:
        text = "Round void · every entry was refunded its 100 credits; no ranks or points"
    elif res.status == "void_refunded":
        text = "Refunded (all predictions void) · 100 credits returned · not ranked"
    else:
        rank = "—" if res.rank is None else f"#{res.rank}"
        pts = f" · {res.points:,} pts" if res.points is not None else ""
        rec = "Recovered" if res.recovered else "Not recovered"
        text = (
            f"Rank {rank} · returned {lbu.num(res.gross)} · net {lbu.signed(res.net)} · {rec}{pts}"
        )
    label = ("Last published official result (under review, no longer definitive): "
             if res.under_review else "Official result: ")  # fmt: skip
    return html.Div([html.Strong(label), text],
                    className="ch-ribbon warn" if res.under_review else "ch-ribbon ok")  # fmt: skip


def card(p) -> html.Div:
    """The read-only portfolio card (the confirmed-entry layout)."""
    from . import results_ui

    groups = []
    for code, name, credits in p.buckets:
        picks = [x for x in p.picks if x.bucket == code]
        lines = []
        for x in picks:
            res = None
            if x.verdict:
                score = f"90 min {x.score}" if x.score else "Score not available"
                res = html.Span([results_ui._verdict_tag(x.verdict),
                                 html.Span(score, className="muted")],
                                className="ch-pick-res small")  # fmt: skip
            lines.append(html.Li(
                [html.Span(x.match, className="ch-pick-fx"),
                 html.Span([html.Span(x.outcome), html.Span(f"odds {x.odds}", className="muted")],
                           className="ch-pick-sub small"),
                 res],
                className="ch-pick-text" + (f" ch-res-{results_ui.VERDICT[x.verdict][2]}"
                                            if x.verdict else ""),
            ))  # fmt: skip
        groups.append(html.Div(
            [html.Div([c.chip(code, name),
                       html.Span(f"{credits} credits", className="muted small")],
                      className="ch-trk-head"),
             html.Ul(lines, className="ch-conf-list")],
            className=f"ch-conf-bucket b-{c.BUCKET_CLASS[code]}",
        ))  # fmt: skip
    alloc = " / ".join(str(b[2]) for b in p.buckets) + f" / {p.nine_fold_credits}"
    facts = [("Submitted", _when(p.submitted_at)),
             ("Credits", f"{p.total_credits} virtual ({alloc})")]  # fmt: skip
    about = None
    if p.computer:
        about = html.Div(
            [
                html.Dl(
                    [html.Dt("Strategy"), html.Dd(p.strategy),
                     html.Dt("Personality"), html.Dd(f"“{p.personality}”",
                                                     className="lb-personality"),
                     html.Dt("Group"), html.Dd(p.family)],
                    className="ch-facts small lb-pf-about",
                ),
                html.P([c.icon("info", "ic-sm"), " ", p.footnote],
                       className="muted small lb-pf-note"),
            ]
        )  # fmt: skip
    head = html.Div(
        [
            html.H2([html.Span(p.name), " ", computer_chip() if p.computer else None,
                     html.Span(" · your portfolio", className="lb-you-tag") if p.is_me else None],
                    className="ch-h2 lb-pf-title"),
            html.Span("Confirmed portfolio", className="ch-pill"),
        ],
        className="ch-row-between",
    )  # fmt: skip
    return html.Div(
        [
            head,
            about,
            html.Dl([i for k, v in facts for i in (html.Dt(k), html.Dd(v))],
                    className="ch-facts small"),
            _result_line(p.result) if p.result else html.P(
                "Results appear here once the round's official results are published.",
                className="muted small"),
            html.Div(groups, className="ch-conf-grid"),
            html.P([c.chip("NINE"), f" {p.nine_fold_credits} credits on all nine predictions "
                    "together (pays only if every prediction is correct)."],
                   className="small ch-conf-nine"),
            html.P("Selections, buckets and locked odds exactly as confirmed. Scores are "
                   "official 90-minute results.", className="muted small"),
        ],
        className="ch-card ch-compact lb-pf-card",
    )  # fmt: skip


def detail(service, stream: str, code: str | None, ref: str | None):
    """The portfolio card for a clicked name, after the server's checks."""
    from diski9.backend.services import portfolios as pf
    from diski9.backend.services.common import NotFound

    from . import leaderboards_ui as lbu

    b = lbu.backend(service)
    if b is None or not code or not ref:
        return None
    secret = lbu.app_secret()
    if secret is None:
        return html.Div("Portfolios are temporarily unavailable.", className="ch-ribbon warn")
    try:
        rid = pf.round_for_code(b.engine, code, stream=stream,
                                include_development=b.show_development)  # fmt: skip
        if rid is None:
            raise NotFound("No such round.")
        p = pf.view(b.engine, rid, ref, viewer=lbu.viewer(), secret=secret, stream=stream,
                    include_development=b.show_development)  # fmt: skip
    except pf.PortfolioAccess as exc:
        return html.Div(exc.message, className="ch-ribbon")
    except NotFound:
        return html.Div("This portfolio is not available.", className="ch-ribbon warn")
    except Exception:  # noqa: BLE001 - never a raw error on the page
        return html.Div("Portfolios are temporarily unavailable.", className="ch-ribbon warn")
    return card(p)


__all__ = ["card", "computer_chip", "confirmed_section", "counts_text", "detail", "name_parts"]
