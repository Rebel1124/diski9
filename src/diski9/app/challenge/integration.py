"""Screener / Match Lab integration with the Weekly Challenge (Phase 6B.1).

* **Your View** - the participant's own probabilities from their Match Lab
  adjustments, computed with the Match Lab's own validated functions
  (``normalise_state`` -> ``user_estimates`` -> ``adjusted_probabilities``, i.e.
  Goal Model 1.0's ``markets`` for the adjusted expected goals). Matches the
  participant has not adjusted are absent, so they fall back to the unadjusted
  Diski 9 probability. Nothing here changes buckets, odds, eligibility, payouts,
  scoring or the stored model output.
* **Screener Weekly Challenge view** - the same frozen snapshot as the builder:
  fixture identities, eligible outcomes and frozen reference odds.
* **Match Lab panel** - the selected match's Challenge outcomes with the same
  add / remove / replace actions (and the same reducer and engine validation) as
  the builder.
"""

from __future__ import annotations

from dash import dcc, html

from diski9.api_football.markets import Outcome
from diski9.challenge.structured import SelectionBlock, assess_outcome, selection_blocks
from diski9.screener import market_fit

from .. import lab
from . import components as c

MARKET_OF_SCREENER = {"1X2": "1X2", "BTTS": "BTTS", "OU25": "OU25"}


def rolling_personal(snap, lab_store) -> dict[tuple, float]:
    """Phase 8 R4-C (rolling entry, P8-YV / P8-YV-CONT): {outcome key: Your View
    probability} from each fixture's saved **absolute** estimate - the stored state
    applied to the baseline its own stamp records - so a new edition, price or baseline
    never changes it and never discards it. The round's own view is used where saved,
    otherwise the participant's research view for the fixture (carried, as the server
    does). The same estimate the Match Lab shows and the review records."""
    from diski9 import matchup
    from diski9.app.lab_context import frozen_key

    out: dict[tuple, float] = {}
    stamps = lab_store.get(lab.CONTEXT_KEY) or {}
    for f in snap.fixtures:
        recorded, mark = snap.matchup_marker(f.fixture_id)
        for key in (frozen_key(snap.round_id, f.fixture_id), str(f.fixture_id)):
            stored, parts = lab_store.get(key), lab._stamp_parts(stamps.get(key))
            if not stored or parts is None or parts[1] != str(f.fixture_id):
                continue
            # P8-IDENT: only a view of the edition's matchup period enters the portfolio;
            # a research view needs an edition that records matchup identity
            research = key == str(f.fixture_id)
            if (research and not recorded) or matchup.stamp_marker(stamps.get(key)) != mark:
                continue
            base = {"home": round(parts[2], 2), "away": round(parts[3], 2)}
            state = lab.normalise_state(stored, base)
            if not lab.has_adjustment(state):
                continue
            b = lab.breakdown(base, state)
            probs = lab.adjusted_probabilities({s: b[s]["final"] for s in lab.SIDES})
            for o in snap.outcomes:
                if o.fixture_id == f.fixture_id:
                    out[o.key] = float(probs[lab.OUTCOME_KEY[Outcome(str(o.outcome))]])
            break  # the round's own view first; research only without one
    return out


def personal_probabilities(data, snap, lab_store, *, rolling: bool = False) -> dict[tuple, float]:
    """{outcome key: Your View probability} for the round's matches you adjusted **in
    the frozen Weekly Challenge context** (approved at the 6C.3 checkpoint): the
    adjustments made on the snapshot's frozen baseline, never live-context ones.
    Matches without a frozen adjustment are left out (the baseline is used). A match
    frozen without independent estimated goals is adjusted from its frozen
    market-implied fit (Phase 8 CP2B.1)."""
    from diski9.app.lab_context import frozen_key

    out: dict[tuple, float] = {}
    if not lab_store or snap is None:
        return out
    if rolling:
        return rolling_personal(snap, lab_store)
    stamps = lab_store.get(lab.CONTEXT_KEY) or {}
    for f in snap.fixtures:
        key = frozen_key(snap.round_id, f.fixture_id)
        stored = lab_store.get(key)
        if not stored:
            continue
        stamp = stamps.get(key) or ""
        from diski9 import matchup

        if matchup.stamp_marker(stamp) != snap.matchup_marker(f.fixture_id)[1]:
            continue  # P8-IDENT: made for another matchup period of this fixture
        stamp = matchup.base_stamp(stamp) or ""
        if f.estimated_goals is not None:
            base = {
                "home": round(f.estimated_goals[0], 2),
                "away": round(f.estimated_goals[1], 2),
            }
            if stamp.split("|", 1)[-1] != f"{f.fixture_id}|{base['home']:.2f}|{base['away']:.2f}":
                continue  # made against another baseline: never applied
        else:
            # frozen market-implied starting point (CP2B.1): the whole stamp, including
            # the fit's input identity, must match; fitted only for adjusted matches
            mf = market_fit.frozen_fit(snap, f.fixture_id)
            if not mf.reliable or stamp != mf.stamp():
                continue
            base = {"home": round(mf.lambda_home, 2), "away": round(mf.lambda_away, 2)}
        state = lab.normalise_state(stored, base)
        if not lab.has_adjustment(state):
            continue
        b = lab.breakdown(base, state)
        probs = lab.adjusted_probabilities({s: b[s]["final"] for s in lab.SIDES})
        for o in snap.outcomes:
            if o.fixture_id == f.fixture_id:
                out[o.key] = float(probs[lab.OUTCOME_KEY[Outcome(str(o.outcome))]])
    return out


def adjusted_fixture_ids(personal: dict[tuple, float]) -> set:
    return {k[0] for k in personal}


def data_context(service, data, universe: str | None) -> html.Div | None:
    """One compact line above the match list: the latest available data (the model's
    stored update time). Times come from the data; nothing is called live. (Phase 8
    R5: the frozen Weekly Challenge variant of the Screener was unreachable and has been
    removed; the research list always shows the latest data.)"""
    updated = data.snapshot().cache_calculated_at
    return html.Div(
        html.Div(
            [
                html.Span("Latest available data", className="ctx-tag latest"),
                html.Span(
                    f"Model updated: {data.local(updated)} SAST" if updated else "",
                    className="muted",
                ),
                html.Span("Bookmaker prices carry their own collection times.", className="muted"),
            ],
            className="ctx-line",
        ),
        className="data-context small",
    )


def progress_strip(service, state) -> html.Div | None:
    from . import pages

    state = pages.sync(service, state)
    mode, snap, avail, sels = pages.current(service, state)
    if snap is None or not avail.playable:
        return None
    cfg = snap.config
    chosen = service.outcomes_for(snap, sels)
    counts = {b.code: 0 for b in cfg.buckets}
    for o in chosen:
        code = cfg.classify(o.market_probability)
        if code:
            counts[code] += 1
    return html.Div(
        [
            html.Span("Weekly Challenge" + (" (demo)" if snap.is_demo else ""), className="strong"),
            *[
                html.Span(
                    f"{b.name[0]} {counts[b.code]}/{b.selections}",
                    className=f"mini-{c.BUCKET_CLASS[b.code]}",
                )
                for b in cfg.buckets
            ],
            html.Strong(
                f"{len(chosen)}/9",
                className="ch-strip-total",
                title="Predictions in your portfolio (all nine form The Diski 9)",
            ),
            dcc.Link("Open builder →", href="/", className="ch-lab-link"),
        ],
        className="ch-strip",
    )


# ------------------------------------------------------------- Match Lab panel
def lab_panel(service, data, state, fixture_id, lab_store, flash) -> html.Div | None:
    from . import pages

    if fixture_id is None:
        return None
    state = pages.sync(service, state)
    mode, snap, avail, sels = pages.current(service, state)
    if pages.locked(avail):  # Phase 8 CP3A-3: read-only after the deadline
        return html.Div(
            [
                html.Strong("Weekly Challenge: "),
                "entries are closed. You can analyse this match, but predictions can no "
                "longer be added or changed.",
            ],
            className="ch-labpanel muted small",
        )
    if snap is None or not avail.playable:
        return html.Div(
            [
                html.Strong("Weekly Challenge: "),
                avail.message,
                " Open the Weekly Challenge to try the demonstration round.",
            ],
            className="ch-labpanel muted small",
        )
    from . import rolling_ui

    rv = rolling_ui.context(service, snap)
    outs = [o for o in snap.outcomes if o.fixture_id == fixture_id]
    if (
        rv is not None
        and rv.fixture(fixture_id) is not None
        and (not outs or rv.closed(fixture_id))
    ):  # R4-C: in the universe, not selectable now
        why = c.CLOSED_NOTE if rv.closed(fixture_id) else c.INELIGIBLE_NOTE
        return html.Div([html.Strong("Weekly Challenge: "), why],
                        className="ch-labpanel muted small")  # fmt: skip
    if not outs:
        return html.Div(
            [
                html.Strong("Weekly Challenge: "),
                "this match isn't in this week's Challenge pool, "
                "so it can be analysed but not selected.",
            ],
            className="ch-labpanel muted small",
        )
    personal = personal_probabilities(data, snap, lab_store, rolling=rv is not None)
    cfg = snap.config
    chosen = service.outcomes_for(snap, sels)
    blocks = selection_blocks(chosen, snap.outcomes, snap.snapshot_at, cfg)
    taken = next((o for o in chosen if o.fixture_id == fixture_id), None)
    # what would be possible if the current pick on this match were swapped out
    swap_blocks = (
        selection_blocks(
            [o for o in chosen if o is not taken], snap.outcomes, snap.snapshot_at, cfg
        )
        if taken is not None
        else {}
    )
    adjusted = fixture_id in adjusted_fixture_ids(personal)
    locked = pages.locked(avail)
    by_market: dict[str, list] = {}
    for o in outs:
        by_market.setdefault(str(o.market), []).append(o)
    groups = []
    for m in ("1X2", "BTTS", "OU25"):
        cards = []
        for o in by_market.get(m, []):
            a = assess_outcome(o, snap.snapshot_at, cfg)
            bucket = a.bucket if a.eligible else None
            block = blocks.get(o.key)
            can_replace = (
                block is SelectionBlock.FIXTURE_TAKEN
                and taken is not None
                and bucket is not None
                and swap_blocks.get(o.key) is None  # only replacements that validate
            )
            cards.append(
                c.outcome_button(
                    o,
                    bucket,
                    block,
                    locked,
                    personal.get(o.key),
                    id_type="labreplace" if can_replace else "labpick",
                    show_you=True,
                    replace_from=c.outcome_text(taken) if can_replace else None,
                    config=cfg,
                )
            )
        groups.append(
            html.Div(
                [
                    html.Div(c.MARKET_SHORT[m], className="ch-mkt"),
                    html.Div(
                        cards or [html.Span("Not in this round", className="muted small")],
                        className=f"ch-outs n{max(len(cards), 1)}",
                    ),
                ],
                className=f"ch-mkt-group m-{m.lower()}",
            )
        )
    notice = None
    if flash and flash.get("replace"):
        notice = html.Div(
            [
                html.Span(flash["text"]),
                html.Button(
                    "Confirm replace",
                    id={"t": "confirmreplace", "k": flash["replace"]},
                    n_clicks=0,
                    className="ch-btn small primary",
                ),
                html.Button(
                    "Cancel",
                    id={"t": "cancelflash", "i": "lab"},
                    n_clicks=0,
                    className="ch-btn small ghost",
                ),
            ],
            className="ch-flash warn ch-confirm",
        )
    elif flash and flash.get("text"):
        notice = html.Div(
            flash["text"], className=f"ch-flash {flash.get('kind', 'info')}", role="status"
        )
    return html.Div(
        [
            html.Div(
                [
                    html.Span(
                        "Weekly Challenge"
                        + (
                            " · demonstration round"
                            if snap.is_demo
                            else ""
                            if rv is not None
                            else f" · {snap.round_id}"
                        ),
                        className="strong",
                    ),
                    html.Span(
                        ["Portfolio ", html.Strong(f"{len(chosen)}/9", className="ch-strip-total")],
                        className="muted small",
                    ),
                    dcc.Link("Open builder →", href="/", className="ch-lab-link"),
                ],
                className="ch-row-between",
            ),
            html.Div(
                [
                    html.Span([html.B("Mkt"), " market probability (sets the bucket)"]),
                    html.Span([html.B("D9"), " Diski 9 model"]),
                    html.Span([html.B("You"), " Your View"]),
                    html.Span(
                        "Odds are the latest published reference odds"
                        if rv is not None
                        else "Odds are the frozen round reference odds"
                    ),
                ],
                className="ch-lab-legend small muted",
            ),
            notice,
            html.Div(groups, className="ch-mkts ch-lab-mkts"),
            html.P(
                [
                    c.icon("user", "ic-sm"),
                    " Your View uses your adjusted expected goals from the Match Lab above."
                    if adjusted
                    else " No adjustments for this match yet, so Your View equals Diski 9 "
                    "(shown as You = D9). Adjust expected goals above to form your own view.",
                    " It never changes buckets, odds or payouts.",
                ],
                className="muted small ch-lab-foot",
            ),
        ],
        className="ch-labpanel",
        id="lab-challenge-panel",
    )
