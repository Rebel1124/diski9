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


APPLY_FLAG = "DISKI9_LUCY_YOUR_VIEW_APPLY"


def application_requested(environ=None) -> bool:
    """The explicit activation switch (off by default). Setting it is the production
    activation step, which needs the owner's separate authorisation (Stage 2c+ record)."""
    import os

    return (environ if environ is not None else os.environ).get(APPLY_FLAG) == "1"


def application_schema_ready(engine) -> bool:
    """Whether ``app_0016`` is present on this database (fail closed when unsure)."""
    from sqlalchemy import text

    try:
        with engine.connect() as conn:
            got = conn.execute(text(
                "SELECT to_regclass('match_research.your_view_applications') IS NOT NULL "
                "AND to_regclass('match_research.your_view_proposals') IS NOT NULL"
            )).scalar()  # fmt: skip
        return bool(got)
    except Exception:  # noqa: BLE001 - unknown means not ready
        return False


def desk(service, data, *, recorder=None, environ=None):
    """The Your View proposal desk for this app, or None without a competition database.

    Previews only (no recorder, process-local book) unless applying is explicitly
    requested **and** the ``app_0016`` schema is present: then the durable approval
    recorder, the shared current-proposal book and the source run lock are configured
    together (Stage 2c+), never one without the others. ``recorder`` (tests only) replaces
    the PostgreSQL recorder only on that activated path."""
    from diski9.app.lucy_proposal_desk import YourViewDesk
    from diski9.backend.repositories.your_view_approvals import (
        PostgresApprovalRecorder,
        SharedProposalBook,
    )

    backend = getattr(service, "backend", None)
    if backend is None:
        return None
    engine = backend.engine
    live = lambda fid: live_baseline(service, data, fid)  # noqa: E731
    if application_requested(environ) and application_schema_ready(engine):
        return YourViewDesk(engine, live,
                            recorder=recorder or PostgresApprovalRecorder(engine),
                            book=SharedProposalBook(engine))  # fmt: skip
    return YourViewDesk(engine, live)


__all__ = [
    "APPLY_FLAG",
    "application_requested",
    "application_schema_ready",
    "comparisons",
    "desk",
    "live_baseline",
]
