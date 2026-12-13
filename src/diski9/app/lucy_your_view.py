"""The live Match Lab baseline for Lucy's Your View proposals (CP9.7 Stage 2c).

The web process resolves the fixture's **live** Match Lab context from current data
exactly as the Match Lab does (``lab_context.resolve`` in the research universe): the
same starting point, the same Your View stamp (``lab.model_context``), the same rounded
starting goals and, for State A, the Goal Model parameter hash recorded in the payload
that produced the estimate. Frozen Weekly Challenge contexts are never used here, so a
proposal can only ever be prepared and applied against the live context.

Market comparisons (margin-adjusted probability difference and estimated EV at the
consensus reference odds, ``odds.value.compare`` as the Match Lab's Decide uses) are
provided "as of" the latest odds view; they are not part of what is saved (T-1).
"""

from __future__ import annotations

from decimal import Decimal

from diski9.app.lucy_proposal import LiveBaseline

from . import lab, lab_context

MARKETS = ("1X2", "BTTS", "OU25")


def comparisons(ov, probabilities: dict) -> list[dict]:
    """Per priced outcome: margin-adjusted market probability, the difference in
    percentage points and estimated EV at the consensus odds."""
    from diski9.odds.value import compare, edge_text, ev_text

    out = []
    for market in MARKETS:
        dm = lab.displayed_market(ov, market)
        if dm is None or dm.consensus is None:
            continue
        mv = compare(dm.market, probabilities, dm.consensus)
        if mv is None:
            continue
        labels = dict(lab.MARKET_KEYS[market])
        for o in mv.outcomes:
            out.append({
                "market": market,
                "key": o.key,
                "label": labels.get(o.key, o.key),
                "odds": str(o.odds) if o.odds is not None else None,
                "market_probability": o.market_probability,
                "difference_pp": o.edge,
                "difference_display": edge_text(o.edge) if o.edge is not None else None,
                "ev": o.ev,
                "ev_display": ev_text(o.ev) if o.ev is not None else None,
            })  # fmt: skip
    return out


def live_baseline(service, data, fixture_id: int) -> LiveBaseline | None:
    """The fixture's live starting point now, or None (State C, unknown fixture)."""
    lc = lab_context.resolve(service, data, int(fixture_id), "research")
    if lc is None or lc.kind != "live" or lc.r is None:
        return None
    sp = lab.starting_point(lc.r)
    ctx = lab_context.service_context(lc)
    if sp is None or ctx is None:
        return None
    state = "B" if sp["source"] == "market" else "A"
    base = {s: Decimal(f"{v:.2f}") for s, v in lab.baseline_rounded(lc.r).items()}
    params = (lc.r.get("goal_model") or {}).get("params_hash") if state == "A" else None
    try:
        _, ov, _ = data.detail(int(fixture_id))
    except Exception:  # noqa: BLE001 - no market figures; the proposal still stands
        ov = None
    f = lc.r.get("fixture") or {}
    return LiveBaseline(
        fixture_id=int(fixture_id),
        state=state,
        stamp=ctx.model_context,
        base=base,
        stored=dict(sp["probabilities"]),
        params_hash=params,
        compare=(lambda probs: comparisons(ov, probs)) if ov is not None else None,
        market_at=(lc.r.get("_context") or {}).get("updated_at"),
        home=str(f.get("home") or "Home"),
        away=str(f.get("away") or "Away"),
    )


def desk(service, data, *, recorder=None):
    """The Your View proposal desk for this app, or None without a competition database.
    ``recorder``: the Stage 2c+ durable approval record; without it applying is not
    available (proposals and previews still are)."""
    from diski9.app.lucy_proposal_desk import YourViewDesk

    backend = getattr(service, "backend", None)
    if backend is None:
        return None
    return YourViewDesk(backend.engine, lambda fid: live_baseline(service, data, fid),
                        recorder=recorder)  # fmt: skip


__all__ = ["comparisons", "desk", "live_baseline"]
