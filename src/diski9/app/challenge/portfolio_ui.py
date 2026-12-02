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


MOBILE = "m:"  # element-ID prefix of the mobile list's links (the reference follows it)


def name_parts(name: str, computer: bool, ref: str | None, is_me: bool = False,
               id_prefix: str = "") -> list:  # fmt: skip
    """A leaderboard name: "You" tag, the name (a link when the viewer may open the
    portfolio now) and the Computer label."""
    label = (
        html.Button(
            name,
            id=c.T("lbp-open", id_prefix + ref),
            n_clicks=0,
            className=LINK,
            title=f"View {name}'s confirmed portfolio",
        )  # fmt: skip
        if ref
        else html.Span(name, className="lb-name")
    )
    return [label, you_badge() if is_me else None, computer_chip() if computer else None]


def you_badge() -> html.Span:
    """The compact teal "You" badge, after the name like the Computer label."""
    return html.Span([c.icon("user", "ic-sm"), "You"], className="lb-you-badge")


LINK = "lb-name lb-pf-link"


def link_classes(ids: list, opened: str | None) -> list:
    """Class names for every name link: the one whose portfolio is displayed is marked
    ``selected`` (its desktop and mobile links alike); all others keep the default."""
    base = None if opened is None else opened.removeprefix(MOBILE)
    return [f"{LINK} selected" if base and str(i.get("i", "")).removeprefix(MOBILE) == base
            else LINK for i in ids]  # fmt: skip


def _n(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def counts_text(total: int, computers: int, noun: str = "entry",
                nouns: str = "entries") -> str:  # fmt: skip
    """ "23 entries · 3 humans · 20 computers" (aggregate counts only). Computer
    opponents are participants too, so humans are never called "participants"."""
    return (f"{_n(total, noun, nouns)} · {_n(total - computers, 'human', 'humans')} · "
            f"{_n(computers, 'computer', 'computers')}")  # fmt: skip


def detail_slot() -> html.Div:
    return html.Div(id=c.T("lb-pf", "w"), className="lb-pf-slot", **{"aria-live": "polite"})


AWAITING = ("Entries have closed. Results are not published yet, so portfolios are listed "
            "alphabetically, with no positions, returns or points.")  # fmt: skip
DECLARED_VOID = (
    "This round was officially declared void: every entry was refunded and there are no "
    "positions or points. Confirmed portfolios are listed alphabetically."
)


def confirmed_section(engine, round_id, stream: str, viewer, secret, show_dev: bool,
                      declared_void: bool = False):  # fmt: skip
    """The unranked list between entry closure and results publication, or for a round
    officially declared void (published, but with no ranked rows). Three columns on
    wider screens; on phones the list is behind a collapsed expander."""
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

    def items(prefix: str) -> list:
        return [html.Li(name_parts(i.name, i.computer, i.ref, i.is_me, prefix),
                        className="lb-confirmed-item") for i in cl.items]  # fmt: skip

    count = counts_text(cl.entries, cl.computers)
    if cl.private:
        count += f" · {cl.private:,} not shared"
    n = len(cl.items)
    lists = [html.P("No shared portfolios in this round.", className="muted small")]
    if n:
        lists = [
            html.Ul(items(""), className="lb-confirmed-list lb-confirmed-desk"),
            html.Details(
                [html.Summary(
                    [html.Span(f"Show {_n(n, 'confirmed portfolio', 'confirmed portfolios')}",
                               className="when-closed"),
                     html.Span("Hide confirmed portfolios", className="when-open")],
                    className="lb-confirmed-summary"),
                 html.Ul(items(MOBILE), className="lb-confirmed-list section-body")],
                className="more lb-confirmed-more",
            ),
        ]  # fmt: skip
    return html.Div(
        [
            html.H3("Confirmed portfolios", className="ch-h3"),
            html.P(DECLARED_VOID if declared_void else AWAITING, className="muted small"),
            html.P(count, className="small lb-counts"),
            *lists,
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


def _result_line(res, picks=()) -> html.Div:
    from . import leaderboards_ui as lbu

    if res.round_void:
        text = "Round void · every entry was refunded its 100 credits; no ranks or points"
    elif res.status == "void_refunded":
        # the reason is stated only when the published verdicts show it (D-33: all nine
        # predictions void); otherwise neutral wording
        verdicts = [x.verdict for x in picks]
        why = (" · all nine predictions were void"
               if len(verdicts) == 9 and all(v == "void" for v in verdicts) else "")  # fmt: skip
        text = f"Refunded · 100 credits returned · not ranked{why}"
    else:
        rank = "—" if res.rank is None else f"#{res.rank}"
        pts = f" · {res.points:,} pts" if res.points is not None else ""
        rec = "Recovered" if res.recovered else "Not recovered"
        text = (f"Rank {rank} · returned {lbu.num(res.gross)} · net {lbu.signed(res.net)} · "
                f"{rec}{pts}")  # fmt: skip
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
            _result_line(p.result, p.picks) if p.result else html.P(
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
    """The portfolio card for a clicked name, after the server's checks. It replaces any
    card shown before, and its wrapper (``lb-pf-result``) is what ``diski9.js`` brings
    into view after an explicit selection (never on the leaderboard's own load)."""
    if isinstance(ref, str) and ref.startswith(MOBILE):  # a link in the mobile list
        ref = ref[len(MOBILE) :]
    out = _detail(service, stream, code, ref)
    return None if out is None else html.Div(out, className="lb-pf-result")


def detail_and_shown(service, stream: str, code: str | None, ref: str | None):
    """(component, whether a portfolio card is displayed): only a displayed card moves
    the selection highlight; a refusal leaves no name selected."""
    out = detail(service, stream, code, ref)
    shown = (
        out is not None
        and getattr(out.children, "className", "") == "ch-card ch-compact lb-pf-card"
    )
    return out, shown


def _detail(service, stream: str, code: str | None, ref: str | None):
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
