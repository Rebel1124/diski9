"""The Your View proposal card under Lucy's reply (CP9.7 Stage 2c).

What Lucy proposes changing, what stays as it is, the effect on estimated goals and
probabilities, and the owner's decision - in that order. The rows can be ticked or
unticked (the preview is rebuilt on the server each time); numbers are never edited
here (that stays in the Match Lab). Nothing on the card is saved until the owner presses
Apply, and the card says so. Only genuine changes are offered as rows. Ordinary
numbers and descriptions use the standard foreground (proposed values in bold); teal is
kept for controls and links, green and red only for estimated EV in the market
comparison, amber for acknowledgements.
"""

from __future__ import annotations

from dash import dcc, html

from diski9.lucy.xg_text import signed_xg

from .links import RESEARCH, lab_href

OUTCOME_LABELS = (("home", "Home win"), ("draw", "Draw"), ("away", "Away win"))
OTHER_LABELS = (("btts_yes", "Both teams score"), ("btts_no", "Not both teams score"),
                ("over", "Over 2.5 goals"), ("under", "Under 2.5 goals"))  # fmt: skip
OVERLAP_WARNING = (
    "Check that none of these already reflects the same football effect: Diski 9 can't "
    "tell from your own adjustments."
)
NOT_SAVED = "Nothing is saved until you apply it."
STATE_B_NOTE = (
    "This match starts from market-implied estimated goals, so these figures come from "
    "subjective adjustments to the bookmakers' own prices: not an independent Diski 9 "
    "statistical edge."
)
UNAVAILABLE_NOTE = (
    "Applying from Lucy isn't switched on yet. You can enter these values in the Match "
    "Lab yourself."
)
ACCEPTED_ACK = (
    "Lucy's current assessment includes your accepted reassessments. I want her original "
    "research instead."
)
ACKS = {
    "superseded_original": "A newer approved revision of Lucy's research exists. I want "
    "the original research.",
    "exceptional": "This takes a team's total adjustment above 1.00 estimated goals. I've "
    "checked it's intended.",
}


def _ack_text(card: dict, key: str) -> str:
    """4B: say which newer position the original research is being chosen over."""
    src = ((card.get("proposal") or {}).get("source")) or {}
    if key == "superseded_original" and src.get("accepted") and src.get("newer") is None:
        return ACCEPTED_ACK
    return ACKS[key]


def _pct(p) -> str:
    return "—" if p is None else f"{float(p) * 100:.1f}%"


def _odds(x) -> str:
    return "—" if x is None else f"{float(x):.2f}"


def _num(x) -> str:
    return signed_xg(x).removesuffix(" xG")


def _team(card: dict, side: str) -> str:
    return (card.get("teams") or {}).get(side) or ("Home" if side == "home" else "Away")


LUCY_ROWS = "What Lucy proposes changing"
OWNER_ROWS = "Your requested changes"  # CP9.7 owner correction 3: owner-sourced values


def _owner_sourced(card: dict) -> bool:
    return ((card.get("proposal") or {}).get("source") or {}).get("origin") == "owner"


def _rows(card: dict, key: dict, locked: bool) -> html.Div:
    p = card["proposal"]
    options, value = [], []
    for r in p["rows"]:
        v = f"{r['key']}|{r['side']}"
        options.append({
            "value": v,
            "disabled": locked,
            "label": html.Span([
                html.Span([html.Span(_team(card, r["side"]), className="lucy-yv-team"),
                           " · ", r["area"]], className="lucy-yv-where"),
                html.Span([html.Span(_num(r["before"]), className="lucy-yv-was"), " → ",
                           html.Span(_num(r["after"]), className="lucy-yv-now")],
                          className="lucy-yv-vals"),
                html.Span(f"change {_num(r['change'])} goals", className="lucy-yv-change"),
            ], className="lucy-yv-row"),
        })  # fmt: skip
        if r["selected"]:
            value.append(v)
    return html.Div(
        [
            html.Div(OWNER_ROWS if _owner_sourced(card) else LUCY_ROWS, className="lucy-yv-k"),
            dcc.Checklist(
                id={"type": "lucy-yv-rows", **key},
                options=options,
                value=value,
                className="lucy-yv-list",
                inputClassName="lucy-yv-tick",
            ),
            html.Div(
                "Ticked rows replace the value in Your View; they are never added to it.",
                className="lucy-cc-extra",
            ),
        ],  # fmt: skip
        className="lucy-yv-sec",
    )


def _untouched(card: dict) -> html.Div | None:
    rest = card["proposal"]["untouched"]
    if not rest:
        return None
    return html.Div(
        [
            html.Div("Stays as it is in Your View", className="lucy-yv-k"),
            html.Ul(
                [
                    html.Li(
                        [
                            html.Span(_team(card, u["side"]), className="lucy-yv-team"),
                            f" · {u['area']}: ",
                            html.Span(_num(u["value"]), className="lucy-yv-num"),
                        ]
                    )
                    for u in rest
                ],
                className="lucy-yv-rest",
            ),  # fmt: skip
            html.Div(OVERLAP_WARNING, className="lucy-cc-extra"),
        ],
        className="lucy-yv-sec",
    )


def _effect(card: dict) -> html.Div:
    p = card["proposal"]
    g, m = p["goals"], p["markets"]
    goals = html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th("Estimated goals"),
                        html.Th("Now", className="num"),
                        html.Th("After", className="num"),
                    ]
                )
            ),  # fmt: skip
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(_team(card, s)),
                            html.Td(g["before"][s], className="num"),
                            html.Td(g["after"][s], className="num strong"),
                        ]
                    )
                    for s in ("home", "away")
                ]
            ),  # fmt: skip
        ],
        className="grid compact lucy-yv-table",
    )
    before, after = m["before"]["probabilities"], m["after"]["probabilities"]
    fair = m["after"]["fair_odds"]
    probs = html.Table(
        [
            html.Thead(
                html.Tr(
                    [html.Th("Match result")]
                    + [html.Th(lbl, className="num") for _, lbl in OUTCOME_LABELS]
                )
            ),
            html.Tbody(
                [
                    html.Tr(
                        [html.Td("Now")]
                        + [html.Td(_pct(before.get(k)), className="num") for k, _ in OUTCOME_LABELS]
                    ),
                    html.Tr(
                        [html.Td("After")]
                        + [
                            html.Td(_pct(after.get(k)), className="num strong")
                            for k, _ in OUTCOME_LABELS
                        ]
                    ),
                    html.Tr(
                        [html.Td("Fair odds after")]
                        + [html.Td(_odds(fair.get(k)), className="num") for k, _ in OUTCOME_LABELS]
                    ),
                ]
            ),
        ],  # fmt: skip
        className="grid compact lucy-yv-table",
    )
    return html.Div([html.Div("The effect", className="lucy-yv-k"), goals, probs],
                    className="lucy-yv-sec")  # fmt: skip


def _more(card: dict) -> html.Details:
    p = card["proposal"]
    before, after = p["markets"]["before"]["probabilities"], p["markets"]["after"]["probabilities"]
    other = html.Table(
        [html.Thead(html.Tr([html.Th("Other markets"), html.Th("Now", className="num"),
                             html.Th("After", className="num")]))]
        + [html.Tbody([html.Tr([html.Td(lbl), html.Td(_pct(before.get(k)), className="num"),
                                html.Td(_pct(after.get(k)), className="num")])
                       for k, lbl in OTHER_LABELS])],
        className="grid compact lucy-yv-table",
    )  # fmt: skip
    kids = [html.Summary("More detail: other markets and the bookmakers"), other]
    comp = (p.get("comparisons") or {}).get("after") or []
    if comp:
        rows = []
        for c in comp:
            ev = c.get("ev")
            cls = "num val-pos" if ev is not None and ev > 0 else (
                "num val-neg" if ev is not None and ev < 0 else "num")  # fmt: skip
            at = f" at {c['odds']}" if c.get("odds") else ""
            rows.append(html.Tr([html.Td([c["label"], html.Span(at, className="lucy-cc-extra")]),
                                 html.Td(_pct(c.get("market_probability")), className="num"),
                                 html.Td(c.get("difference_display") or "—", className="num"),
                                 html.Td(c.get("ev_display") or "—", className=cls)]))  # fmt: skip
        kids += [
            html.Table([html.Thead(html.Tr([html.Th("After, against the market"),
                                            html.Th("Market", className="num"),
                                            html.Th("Difference", className="num"),
                                            html.Th("Your EV", className="num")])),
                        html.Tbody(rows)], className="grid compact lucy-yv-table"),
            html.Div("Market figures are as of the latest prices; they can change before you "
                     "apply and are not part of what is saved.", className="lucy-cc-extra"),
        ]  # fmt: skip
    if p.get("state") == "B":
        kids.append(html.Div(STATE_B_NOTE, className="lucy-cc-extra"))
    return html.Details(kids, className="lucy-yv-more")


def _acks(card: dict, key: dict, locked: bool) -> html.Div | None:
    needs = [k for k, v in (card["proposal"].get("needs") or {}).items() if v]
    if not needs:
        return None
    acks = card["proposal"].get("acks") or {}
    return html.Div(
        dcc.Checklist(
            id={"type": "lucy-yv-acks", **key},
            options=[
                {"label": _ack_text(card, k), "value": k, "disabled": locked} for k in needs
            ],  # fmt: skip
            value=[k for k in needs if acks.get(k)],
            className="lucy-yv-acks",
            inputClassName="lucy-yv-tick",
        ),  # fmt: skip
        className="lucy-yv-sec lucy-yv-ack",
    )


def _result(card: dict) -> html.Div:
    res = card["outcome"]
    kids = [html.Div(res.get("message") or "Done.", className="lucy-cc-done", role="status")]
    rec = res.get("receipt") or {}
    if res.get("outcome") == "applied" and rec:
        # versions stay in the receipt (concurrency, provenance, diagnostics and the
        # Stage 2c+ approval record); they are not shown to the owner
        for note in rec.get("market_notes") or ():
            kids.append(html.Div(note, className="lucy-cc-extra"))
    if res.get("outcome") in ("applied", "repeated", "stale", "unavailable"):
        kids.append(dcc.Link("Open in Match Lab", href=lab_href(card["fixture_id"], RESEARCH),
                             className="lucy-yv-link"))  # fmt: skip
    return html.Div(kids)


def card(card: dict, w: str) -> html.Div:
    """One proposal card (``lucy.service`` card dict)."""
    key = {"w": w, "f": card["fixture_id"], "s": card["reply_seq"]}
    title = html.Div("Proposed changes to Your View", className="lucy-cc-title")
    if card.get("refused"):
        return html.Div(
            [
                title,
                html.Div(card["message"], className="lucy-yv-refused"),
                dcc.Link(
                    "Open in Match Lab",
                    href=lab_href(card["fixture_id"], RESEARCH),
                    className="lucy-yv-link",
                ),
            ],  # fmt: skip
            className="lucy-cc lucy-cc-yv",
            role="group",
            **{"aria-label": "Your View proposal"},
        )
    p = card["proposal"]
    locked = card.get("outcome") is not None
    owner_src = (p.get("source") or {}).get("origin") == "owner"
    kids = [title, html.Div([html.B(p["source"]["label"]) if owner_src
                             else f"From {p['source']['label']}. ",
                             " · " if owner_src else None, html.Strong(NOT_SAVED)],
                            className="lucy-yv-sub" + (" lucy-yv-owner" if owner_src
                                                       else ""))]  # fmt: skip
    if (p.get("needs") or {}).get("superseded_original"):
        newer = ("Lucy's current assessment includes your accepted reassessments"
                 if (p["source"].get("accepted") and p["source"].get("newer") is None)
                 else "A newer approved revision of Lucy's research exists")  # fmt: skip
        kids.append(html.Div(f"{newer}; this uses her original research, as you asked.",
                             className="stale-note"))  # fmt: skip
    rows = _rows(card, key, locked) if p["rows"] else None  # none when nothing changes
    kids += [rows, _untouched(card), _effect(card), _more(card),
             _acks(card, key, locked)]  # fmt: skip
    if locked:
        kids.append(_result(card))
    elif p.get("noop"):
        kids.append(html.Div("These adjustments are already in Your View, so there's nothing "
                             "to change.", className="lucy-cc-extra"))  # fmt: skip
    else:
        missing = [k for k, v in (p.get("needs") or {}).items()
                   if v and not (p.get("acks") or {}).get(k)]  # fmt: skip
        buttons = []
        if card.get("available"):
            buttons.append(html.Button("Apply to Your View", id={"type": "lucy-yv-apply", **key},
                                       n_clicks=0, type="button", disabled=bool(missing),
                                       className="ch-btn small lucy-r-go"))  # fmt: skip
        buttons.append(
            html.Button(
                "Not now",
                id={"type": "lucy-yv-no", **key},
                n_clicks=0,
                type="button",
                className="ch-btn small lucy-cc-no",
            )
        )
        if not card.get("available"):
            kids.append(html.Div(UNAVAILABLE_NOTE, className="lucy-cc-extra"))
        kids.append(html.Div(buttons, className="lucy-cc-actions"))
    return html.Div([k for k in kids if k is not None], className="lucy-cc lucy-cc-yv",
                    role="group", **{"aria-label": "Your View proposal"})  # fmt: skip


__all__ = ["card"]
