"""Which analytical context the Match Lab shows (Phase 6C.3, approved at the
checkpoint), and the matching data, store key and saved Your View.

* **Frozen** - a fixture opened from the Weekly Challenge (Screener universe
  "Weekly Challenge") that is on the published round's snapshot: the baseline is
  the snapshot's frozen estimated goals (and the probabilities calculated from
  them by Goal Model 1.0's own ``markets``), never the latest estimate.
* **Live** - everything else (research, or a challenge match with "Use latest
  available data" on, Phase 8 CP3A-4): the latest available data.

When the context has no independent Goal Model prediction, its starting point is a
market-implied fit (Phase 8 State B; ``screener.market_fit``) from that context's
own market data - live: the latest fresh consensus; frozen: the snapshot's frozen
probabilities, never later odds - attached as ``r["_starting_point"]``. Without a
reliable fit the reason is attached instead (State C). The fit runs here, only for
the fixture being opened.

Each context has its own Your View: in the browser store under its own key
(``"<fixture>"`` live, ``"r:<round>:<fixture>"`` frozen) and, for signed-in
participants, in its own database row (``LiveContext`` / ``RoundContext``).
Changing or resetting one never touches the other.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from diski9.screener import goal_model as gm
from diski9.screener import market_fit


@dataclass
class LabContext:
    kind: str  # live | round
    fixture_id: int
    key: str  # browser-store key
    r: dict | None  # analysis payload with the baseline of this context
    round_code: str | None = None
    round_id: object = None  # UUID of the published round (persistent mode)
    frozen_at: object = None  # snapshot time (frozen context)
    # the bookmaker reference of this context (CP3A-4 closure): frozen - built from the
    # snapshot only (``frozen_odds``); live - None, i.e. the latest odds view
    odds: object = None


FROZEN_MARKET_MISSING = "This market is not part of the Weekly Challenge snapshot for this match."


def frozen_odds(snap, fid):
    """The match's bookmaker reference as frozen in the published snapshot (CP3A-4
    closure), shaped like the latest odds view so the Match Lab renders it unchanged:
    per market, the frozen consensus reference odds, the frozen margin-adjusted market
    probabilities, the number of independent bookmaker groups and the last observation
    before the freeze. Individual bookmaker prices are not stored with the snapshot, so
    none are shown; nothing is derived from probabilities, and a market the snapshot does
    not hold is unavailable - never filled from the latest prices."""
    from decimal import Decimal

    from diski9.api_football.markets import MARKET_OUTCOMES, Market
    from diski9.odds.consensus import MarketConsensus, OutcomeConsensus
    from diski9.odds.display import DisplayedMarket
    from diski9.odds.implied import ImpliedProbabilities

    from .data import OddsView

    rows = [o for o in snap.outcomes if o.fixture_id == fid]
    markets = {}
    for market in Market:
        mine = {o.outcome: o for o in rows if o.market == market}
        if not mine or set(mine) != set(MARKET_OUTCOMES[market]):
            markets[market] = DisplayedMarket(market, "unavailable", None, None, None, None,
                                              FROZEN_MARKET_MISSING)  # fmt: skip
            continue
        groups = min(o.bookmaker_groups for o in mine.values())
        seen = [o.latest_observation_at for o in mine.values() if o.latest_observation_at]
        outcomes = {
            k: OutcomeConsensus(k, o.reference_odds, None, o.bookmaker_groups, (), None, None)
            for k, o in mine.items()
        }
        raw = {k: Decimal(1) / o.reference_odds for k, o in mine.items()}
        implied = ImpliedProbabilities(
            raw, {k: Decimal(str(o.market_probability)) for k, o in mine.items()},
            sum(raw.values()) - 1)  # fmt: skip
        consensus = MarketConsensus(int(fid), market, snap.snapshot_at, outcomes, groups, 1, {},
                                    max(seen) if seen else None)  # fmt: skip
        markets[market] = DisplayedMarket(market, "fresh", consensus, implied,
                                          max(seen) if seen else None, None)  # fmt: skip
    return OddsView(markets, True)


def frozen_key(round_code: str, fixture_id) -> str:
    return f"r:{round_code}:{fixture_id}"


def frozen_payload(r: dict, estimated_goals: tuple[float, float], model_context: str) -> dict:
    """A copy of the live payload whose baseline is the frozen one."""
    out = copy.deepcopy(r)
    g = out["goal_model"]
    h, a = estimated_goals
    g["available"] = True  # the frozen baseline, whatever the live model says now
    g["estimated_goals"] = {"home": h, "away": a}
    g["probabilities"] = gm.markets(h, a)
    out["_model_context"] = model_context
    out.pop("_starting_point", None)
    return out


FROZEN_NO_MODEL = (
    "No independent Diski 9 prediction was frozen with this Weekly Challenge snapshot."
)


def frozen_market_payload(r: dict, snap, fid: int) -> dict:
    """A copy of the live payload for a round fixture frozen without independent
    estimated goals: the frozen market-implied fit (State B) or, without a reliable
    fit, no starting point (State C). The live model is never shown in this context."""
    out = copy.deepcopy(r)
    out["goal_model"] = {"available": False, "message": FROZEN_NO_MODEL}
    out.pop("_starting_point", None)
    mf = market_fit.frozen_fit(snap, fid)
    if mf.reliable:
        out["_starting_point"] = market_fit.payload(mf)
        out["_model_context"] = mf.stamp()
    else:
        out["_starting_point_unavailable"] = mf.message
    return out


def with_live_starting_point(r: dict, ov) -> dict:
    """The live payload, with the market-implied starting point when the Goal Model
    has no prediction (fitted on demand from the latest fresh consensus)."""
    if (r.get("goal_model") or {}).get("available"):
        return r
    out = dict(r)
    mf = market_fit.live_fit(out["fixture"]["id"], ov)
    if mf.reliable:
        out["_starting_point"] = market_fit.payload(mf)
    else:
        out["_starting_point_unavailable"] = mf.message
    return out


def resolve(service, data, fixture_id, universe: str | None, published=None) -> LabContext | None:
    """The analytical context of a fixture. In the challenge universe, the frozen
    payload, round code, round id, model version and stamp all come from **one**
    published ``(round view, snapshot)`` pair: ``published`` when the caller already
    validated one (``resolve_target``), otherwise a single
    :meth:`ChallengeService.published_pair` read made here."""
    if not fixture_id:
        return None
    r, ov, _ = data.detail(fixture_id)
    if r is None:
        return None
    fid = int(fixture_id)
    rv, snap = None, None
    if universe == "challenge":
        rv, snap = published if published is not None else service.published_pair()
    rolling = _rolling(rv)
    if snap is not None and not snap.is_demo:
        try:
            fx = snap.fixture(fid)
        except KeyError:
            fx = None
        if fx is None and rolling:
            # R4-C: a universe fixture the latest edition no longer prices keeps its
            # published baseline (as the server's round context does, R3)
            snap = _universe(service, rv) or snap
            try:
                fx = snap.fixture(fid)
            except KeyError:
                fx = None
        if fx is not None:
            from diski9.backend.services import your_view as yv

            version = rv.model_version if rv else f"goal-model-{gm.GOAL_MODEL_VERSION}"
            # the server's stamp for this context (with the edition's matchup marker)
            stamp = yv.frozen_context(snap, fid, version or "")
            if fx.estimated_goals is not None:
                fr = frozen_payload(r, fx.estimated_goals, stamp)
            else:
                fr = frozen_market_payload(r, snap, fid)
                if fr.get("_model_context"):
                    fr["_model_context"] = stamp
            recorded, mark = snap.matchup_marker(fid)
            constant = recorded or not rolling or _round_constant(service, rv, fid)
            fr["_matchup"] = {**(_matchup_of(data, fid) or _unknown_matchup()),
                              "marker": mark, "recorded": recorded,
                              "round_constant": constant}  # fmt: skip
            fr["_context"] = {
                "kind": "round",
                "round": snap.round_id,
                "frozen_at": snap.snapshot_at,
                "rolling": rolling,  # R4-C: latest published edition, not a frozen snapshot
            }
            if rolling:  # a saved absolute Your View is kept across editions (P8-YV)
                fr["_preserve"] = True
                if fr.get("_starting_point"):
                    fr["_starting_point"] = {**fr["_starting_point"], "rolling": True}
            return LabContext(
                "round",
                fid,
                frozen_key(snap.round_id, fid),
                fr,
                snap.round_id,
                rv.id if rv else None,
                snap.snapshot_at,
                frozen_odds(snap, fid),
            )
    from diski9.screener import market_baseline  # Phase 8 CP4R: fresh or historical State B

    live = market_baseline.with_baseline(r, lambda: data.market_baseline(fid))
    live = live if live is not r else dict(r)
    _describe_baseline(live, data)
    # P8-IDENT: the recorded matchup identity of this fixture (Your View compatibility)
    live["_matchup"] = _matchup_of(data, fid) or _unknown_matchup()
    live["_context"] = {"kind": "live", "updated_at": data.snapshot().cache_calculated_at}
    return LabContext("live", fid, str(fid), live)


def _round_constant(service, rv, fid: int) -> bool:
    """Editions stored before P8-IDENT: whether the round's editions all record the same
    teams and competition for the fixture (the server's rule); False when unknown."""
    from diski9.backend.services import your_view as yv

    b = getattr(service, "backend", None)
    try:
        return bool(b is not None and yv.round_matchup_constant(b.engine, rv.id, fid))
    except Exception:  # noqa: BLE001
        return False


def _matchup_of(data, fid: int) -> dict | None:
    fn = getattr(data, "matchup", None)
    return fn(fid) if callable(fn) else None


def _unknown_matchup() -> dict:
    """No recorded identity could be read: nothing saved can be confirmed for it."""
    return {"marker": None, "recorded": False, "identity": None, "periods": [], "cause": None}


def _describe_baseline(r: dict, data) -> None:
    """Local, readable times of a live market-implied starting point (CP4R), formatted
    with the app's time zone and the snapshot's clock (never the system clock)."""
    sp = r.get("_starting_point")
    if not sp or sp.get("source") != "market" or not sp.get("freshness"):
        return
    now = data.snapshot().loaded_at
    seen = sp.get("seen_latest")
    hours = None
    if seen:
        from datetime import datetime

        hours = (now - datetime.fromisoformat(seen)).total_seconds() / 3600
    r["_starting_point"] = {
        **sp,
        "seen_local": data.local(seen) if seen else None,
        "provider_local": data.local(sp.get("provider_latest"))
        if sp.get("provider_latest")
        else None,
        "age_hours": hours,
        # Option 1B: when Diski 9 recorded the fixture change (not when it happened)
        "change_local": data.local(sp.get("change_recorded_at"))
        if sp.get("change_recorded_at")
        else None,
    }


def _rolling(rv) -> bool:
    from diski9.backend.services import rolling

    return rv is not None and rolling.is_rolling(getattr(rv, "rules_version", None))


def _universe(service, rv):
    """The rolling round's published universe (edition 1), or None."""
    b = getattr(service, "backend", None)
    try:
        return b.round_extras(rv)[1] if b is not None else None
    except Exception:  # noqa: BLE001
        return None


def service_context(ctx: LabContext):
    """The backend context for a participant's saved Your View."""
    from diski9.backend.services import your_view as yv

    from . import lab

    if ctx.kind == "round" and ctx.round_id is not None:
        return yv.RoundContext(ctx.round_id, ctx.fixture_id)
    if ctx.kind == "live":
        if lab.starting_point(ctx.r) is None:
            # State C (record §15.62): no baseline, so no saved-view context - nothing is
            # loaded or saved, and Your View stays unavailable
            return None
        return yv.LiveContext(ctx.fixture_id, lab.model_context(ctx.r))
    return None


# ------------------------------------------------- Phase 8 CP3A-3: Match Lab targets
NO_TARGET, INVALID, MISSING, CHALLENGE_GONE = "none", "invalid", "missing", "challenge_gone"
LATEST_MISSING = "latest_missing"  # CP3A-4: no latest data for a valid challenge match


def wants_latest(target) -> bool:
    """A challenge target viewed with "Use latest available data" on (CP3A-4)."""
    from .links import CHALLENGE

    return bool(target and target.get("ctx") == CHALLENGE and target.get("latest"))


def resolve_target(service, data, target) -> tuple[LabContext | None, str | None]:
    """The analytical context for a Match Lab target, or ``(None, reason)``.

    A target names the fixture and the context it was opened from (``ctx``):
    ``research`` resolves against the latest data; ``challenge`` only against the
    **same** published round (``round``) and, when recorded, the same snapshot
    (``fp``), and only to its frozen context. A challenge match whose round or
    snapshot is no longer the published one fails safely: it is never silently
    analysed with latest data, nor attached to another round.

    ``latest`` (CP3A-4, challenge targets only): after the same validation, the
    fixture's latest-data (live) context - its own store key and Your View, never
    combined with the frozen one. No latest data gives ``LATEST_MISSING``; the
    frozen analysis is never substituted."""
    from .links import CHALLENGE, CONTEXTS, RESEARCH

    if not target:
        return None, NO_TARGET
    fid, ctx = target.get("fixture"), target.get("ctx")
    if target.get("invalid") or not isinstance(fid, int) or ctx not in CONTEXTS:
        return None, INVALID
    if ctx == RESEARCH:
        lc = resolve(service, data, fid, "all")
        return (lc, None) if lc is not None else (None, MISSING)
    assert ctx == CHALLENGE
    pair = service.published_pair()  # one read: validated and analysed together
    snap = pair[1]
    rolling = _rolling(pair[0])
    # R4-C: a rolling round's link survives new editions (same round; its fixture in
    # the published universe); a historical round still needs the same snapshot
    moved = not rolling and target.get("fp") and snap is not None \
        and snap.fingerprint != target["fp"]  # fmt: skip
    if snap is None or snap.is_demo or snap.round_id != target.get("round") or moved:
        return None, CHALLENGE_GONE
    try:
        snap.fixture(fid)
    except KeyError:
        uni = _universe(service, pair[0]) if rolling else None
        try:
            if uni is None:
                raise
            uni.fixture(fid)
        except KeyError:
            return None, CHALLENGE_GONE
    if wants_latest(target) and not rolling:  # no frozen/latest choice for rolling rounds
        lc = resolve(service, data, fid, "all")
        return (lc, None) if lc is not None else (None, LATEST_MISSING)
    lc = resolve(service, data, fid, "challenge", published=pair)
    if lc is None:  # the snapshot holds it, but the football store has no analysis for it
        return None, MISSING
    if lc.kind != "round" or lc.round_code != target.get("round"):  # never another round
        return None, CHALLENGE_GONE
    return lc, None
