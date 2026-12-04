"""The fixture's single quantitative starting point (Phase 8 State A/B/C).

The one authoritative, provider-free implementation of the State A/B/C selection,
shared by the Match Lab (``app.lab`` and ``app.lab_context`` re-export these names
unchanged) and by ``diski9.football_tools`` (Phase 9 CP9.4-A, decision D-A6). The
functions were moved here verbatim from those modules so that a consumer without
Dash or the API-Football client can use exactly the same rule:

* **State A** - the independent Goal Model, when its prediction is available;
* **State B** - otherwise a reliable market-implied fit (``screener.market_fit``),
  fitted on demand from the latest fresh consensus and attached as
  ``r["_starting_point"]``;
* **State C** - otherwise none, with the reason attached as
  ``r["_starting_point_unavailable"]``.

Never both, never a selector.
"""

from __future__ import annotations

from diski9.screener import market_fit

MODEL_SOURCE_LABEL = "Diski 9 Goal Model"


def starting_point(r: dict | None) -> dict | None:
    """The fixture's single quantitative starting point (Phase 8 State A/B/C), chosen
    automatically: the independent Goal Model when it is available (State A),
    otherwise a reliable market-implied fit attached by ``lab_context`` (State B),
    otherwise None (State C). Never both, never a selector."""
    if not r:
        return None
    g = r.get("goal_model") or {}
    if g.get("available"):
        return {
            "source": "model",
            "label": MODEL_SOURCE_LABEL,
            "estimated_goals": g["estimated_goals"],
            "probabilities": g["probabilities"],
        }
    sp = r.get("_starting_point")
    if sp and sp.get("estimated_goals"):
        return sp
    return None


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


__all__ = ["MODEL_SOURCE_LABEL", "starting_point", "with_live_starting_point"]
