"""The Match Lab and the statistical baseline (Engine 3.1, Goal Model 1.1).

Detail panel for a selected fixture (CP9.6-B/C restructure: four stages, free navigation):
  Heading          fixture, competition, kickoff, market, data context
  Summary          persistent: starting estimated goals, Your View (once adjusted) and the
                   selected market's probabilities, labelled model / market-implied / Your View
  Identify         model estimate (estimated goals, probabilities, "How it's calculated"),
                   Power & Tempo card (``power_tempo``), statistics time basis
  Investigate      recent results, the goals market's recent record, league positions,
                   head-to-head (context only; never changes the model)
  Evaluate         the adjustment grid (match context, four categories, your estimated goals;
                   − / + steppers) and Your View (breakdown, every market, changes in pp)
  Decide           your view against the market (model, yours, market, odds, edge, EV) for
                   the selected market; the bookmaker market reference; the Weekly Challenge
                   selection panel (explicit choice only) when the match is in the challenge
Edge and EV come from ``diski9.odds.value`` - the same implementation the Screener ranks
with. Pure rendering functions; callbacks live in ``app.py``. User adjustments are a plain
dict passed in from the browser's memory store.
"""

from __future__ import annotations

import re
from typing import Any

from dash import dcc, html

from diski9 import matchup
from diski9.api_football.markets import Outcome
from diski9.match_research.framework import (
    ADJUST_MAX,
    CATEGORIES,
    CATEGORY_GUIDANCE,
    CATEGORY_KEYS,
    CATEGORY_MAX,
    CONTEXT_ADJUST_NOTE,
    CONTEXT_MAX,
    FACTORS_CAUTION,
    FACTORS_NOTE,  # noqa: F401  (re-exported; shared with Lucy methodology)
    SIDES,
)
from diski9.odds.display import FIXTURE_CHANGE_NOTE
from diski9.odds.value import (
    MarketValue,
    compare,
    edge_text,
    ev_text,
    positive_edge,
    positive_ev,
    sign_class,
)
from diski9.screener import goal_model as gm
from diski9.screener import streaks as stk
from diski9.screener.starting_point import (  # noqa: F401  (re-exported, D-A6)
    MODEL_SOURCE_LABEL,
    starting_point,
)

from . import education, scoreline, stages
from .data import LEAGUE_SHORT, MARKET_KEYS, MARKET_OF, OddsView, ScreenerData, goals2, pct1
from .icons import icon
from .views import (
    LIMITED_GOALS,
    MARKET_TITLE,
    _market_card,
    accordion,
    goals_breakdown_table,
    h2h_section,
    info,
    league_baseline_block,
    matches_section,
    pill,
    positions_section,
    record_tile,
    sequence,
)

OUTCOME_KEY = {
    Outcome.HOME: "home",
    Outcome.DRAW: "draw",
    Outcome.AWAY: "away",
    Outcome.BTTS_YES: "btts_yes",
    Outcome.BTTS_NO: "btts_no",
    Outcome.OVER_25: "over",
    Outcome.UNDER_25: "under",
}
ALL_MARKETS = ("1X2", "BTTS", "OU25")
LAB_GATE = {"type": "lab-gate", "k": 0}  # ML-01 (CP3A-4B), see app.adjust
CONTEXT_NOTE = (
    "Form, league position and head-to-head results provide useful context, but some of this "
    "information may already be reflected in the model. Avoid counting the same information "
    "twice."
)
FROZEN_CONTEXT_NOTE = (
    "Supplementary latest data: form, head-to-head and league positions use the latest "
    "available results, not the snapshot. They never change the frozen estimated goals, "
    "probabilities or odds."
)
ESTIMATED_GOALS_HELP = (
    "Estimated goals are the model's expected number of goals for each team in this match, "
    "calculated from goals scored and conceded in this season's league matches and the "
    "league's home and away scoring rates. They are not shot-based xG."
)


# ------------------------------------------------------------ user state
# Per fixture, in the browser's memory store only (numbers only; no free text):
#   {"context": {"home": float, "away": float},
#    "cats": {category: {"home": float, "away": float}},
#    "manual": {"home": float, "away": float}}
# Notes saved by earlier versions are ignored when a state is read and dropped when it
# is next saved.
# Your estimate = model baseline (rounded to 0.01) + sum of category adjustments
#                 + additional manual adjustment, kept within 0-10 goals.
def new_state() -> dict:
    return {
        "context": {"home": 0.0, "away": 0.0},
        "cats": {k: {"home": 0.0, "away": 0.0} for k in CATEGORY_KEYS},
        "manual": {"home": 0.0, "away": 0.0},
    }


MARKET_SOURCE_LABEL = "Market-implied Model"


def is_market_implied(r: dict | None) -> bool:
    sp = starting_point(r)
    return bool(sp) and sp["source"] == "market"


def baseline_rounded(r: dict) -> dict:
    sp = starting_point(r)
    eg = sp["estimated_goals"] if sp else r["goal_model"]["estimated_goals"]
    return {s: round(eg[s], 2) for s in SIDES}


CONTEXT_KEY = "_ctx"  # in the Match Lab store: {fixture id: model context stamp}


def model_context(r: dict) -> str:
    """What a fixture's adjustments are relative to: the starting point's source and
    version and the rounded baseline estimated goals. Adjustments are deltas from
    this baseline, so they are only reapplied while it is unchanged.

    * Goal Model (State A): ``"<version>|<fixture>|<home>|<away>"`` (unchanged
      since Phase 6C.3, so existing adjustments stay valid);
    * Market-implied (State B): ``"mi<fit version>:<input identity>|<fixture>|..."``
      - the input identity covers the methodology, the live or frozen context and
      the exact market probabilities, so it never matches a Goal Model stamp, the
      other context, or a fit from different prices."""
    if r.get("_model_context"):  # a frozen Weekly Challenge baseline (lab_context)
        return r["_model_context"]  # already carries the edition's matchup marker
    sp = starting_point(r)
    if sp and sp["source"] == "market":
        base = sp["stamp"]
    else:
        b = baseline_rounded(r)
        base = f"{gm.GOAL_MODEL_VERSION}|{r['fixture']['id']}|{b['home']:.2f}|{b['away']:.2f}"
    # P8-IDENT: the matchup marker, only when the fixture's identity history starts late
    return matchup.with_marker(base, current_marker(r))


def current_marker(r: dict | None) -> str | None:
    """The matchup marker of the context shown (P8-IDENT), with or without a baseline:
    the edition's (frozen), the recorded context's (``lab_context``) or, for a payload
    built without one, the market-implied starting point's own."""
    if not r:
        return None
    if r.get("_model_context"):
        return matchup.stamp_marker(r["_model_context"])
    if r.get("_matchup") is not None:
        return r["_matchup"].get("marker")
    sp = r.get("_starting_point") or {}
    return sp.get("matchup_marker")


def matchup_compatible(stamp: str | None, r: dict | None) -> bool:
    """Whether a view saved against ``stamp`` belongs to the matchup period of the
    context shown (``diski9.matchup``): equal markers, in a context that records matchup
    identity (a Weekly Challenge edition stored before P8-IDENT qualifies only while
    the round's editions all record the same teams and competition). A payload without
    a recorded context (built outside ``lab_context``) is judged by the stamps alone."""
    if stamp is None or r is None:
        return False
    mc = r.get("_matchup")
    recorded = True if mc is None else bool(mc.get("recorded") or mc.get("round_constant"))
    return recorded and matchup.stamp_marker(stamp) == current_marker(r)


# The model-context stamp format, identical to the server's validation
# (``backend.services.your_view._CONTEXT_RE``; a test keeps them equal): any earlier
# methodology identity, the fixture, and two finite 2-decimal baselines.
STAMP_RE = re.compile(r"^[^|\s]{1,32}\|(\d{1,19})\|\d{1,2}\.\d{2}\|\d{1,2}\.\d{2}$")
KEPT_KEY = "_kept"  # a preserved saved estimate re-expressed against a new baseline (R3)


def _stamp_parts(stamp: str | None) -> tuple[str, str, float, float] | None:
    """(methodology, fixture, home, away) of a valid model-context stamp, or None
    (malformed, non-finite or otherwise invalid stamps are never used)."""
    if not isinstance(stamp, str) or not STAMP_RE.match(stamp):
        return None
    method, fid, home, away = stamp.split("|")
    return method, fid, float(home), float(away)


def is_research_key(fid) -> bool:
    """A live research key (the fixture id), not a frozen round key (``r:<round>:<id>``)."""
    return not str(fid).startswith("r:")


def preserved_estimate(lab: dict | None, fid, r: dict | None) -> dict | None:
    """Phase 8 R3 (P8-YV): the participant's preserved **absolute** estimated goals
    for a research fixture whose saved Your View was made against an earlier starting
    point, with that earlier baseline (``{"home", "away", "was": {...}, "stamp"}``);
    None when nothing is preserved (no saved state, the same starting point, a frozen
    round key, or an unreadable / other-fixture stamp)."""
    if not lab or fid is None or r is None or not (is_research_key(fid) or r.get("_preserve")):
        return None  # frozen keys of historical rounds keep their identity rule
    stored = lab.get(str(fid))
    stamp = (lab.get(CONTEXT_KEY) or {}).get(str(fid))
    if not stored or stamp is None:
        return None
    if starting_point(r) is not None and stamp == model_context(r):
        return None
    if not matchup_compatible(stamp, r):
        return None  # P8-IDENT: another matchup's estimate is never carried over
    parts = _stamp_parts(stamp)
    if parts is None or parts[1] != str((r.get("fixture") or {}).get("id")):
        return None
    was = {"home": round(parts[2], 2), "away": round(parts[3], 2)}
    state = normalise_state(stored, was)
    if not has_adjustment(state):
        return None
    b = breakdown(was, state)
    return {"home": b["home"]["final"], "away": b["away"]["final"], "was": was, "stamp": stamp}


def stored_adjustment(lab: dict | None, fid, r: dict | None) -> dict | None:
    """The participant's stored state for a fixture, expressed against the current
    starting point, or None when there is none.

    * Same starting point: the stored state as saved.
    * Research fixture whose starting point changed (R3, P8-YV): the saved **absolute**
      estimate is preserved, never rebased - the state is re-expressed against the new
      baseline so its final estimated goals are exactly the saved ones (the manual
      adjustment absorbs the baseline difference). Saving it is the participant's
      explicit revision; Reset returns to the new baseline, unadjusted.
    * Frozen round keys keep their identity rule: another starting point is never
      applied (historical rounds)."""
    if not lab or fid is None:
        return None
    stored = lab.get(str(fid))
    if stored is not None and r is not None and (is_research_key(fid) or r.get("_preserve")):
        stamp = (lab.get(CONTEXT_KEY) or {}).get(str(fid))
        if stamp is not None and not matchup_compatible(stamp, r):
            # P8-IDENT: saved for another (or an unverifiable) matchup - kept in the store,
            # never applied, never re-expressed; Your View starts from the current baseline
            return None
    if stored is None or r is None or starting_point(r) is None:
        return stored
    stamp = (lab.get(CONTEXT_KEY) or {}).get(str(fid))
    if stamp is None or stamp == model_context(r):
        return stored
    kept = preserved_estimate(lab, fid, r)
    if kept is None:
        return None
    state = normalise_state(stored, kept["was"])
    now = baseline_rounded(r)
    for side in SIDES:
        # from the saved *final* estimate (already within 0-10 goals), so clipping,
        # rounding and the manual limit can never change it: final = now + B + C + manual
        manual = kept[side] - now[side] - context_total(state, side) - category_total(state, side)
        state["manual"][side] = round(manual, 2)
    # a saved personal opinion even when it now equals the baseline (zero effective
    # adjustment): never shown as "no adjustment", never reset or rewritten by itself
    state[KEPT_KEY] = True
    return state


WAS_KEY = "_was"  # {key: stamp} of a saved Your View that no longer matches (account)


def _stamp_source(stamp: str) -> str:
    return "market" if stamp.split("|", 1)[0].startswith("mi") else "model"


def adjustment_notice(lab: dict | None, fid, r: dict | None) -> str | None:
    """A visible explanation when this fixture has earlier adjustments that are not
    applied because its starting point changed (source, methodology, inputs or
    context). The earlier numbers are never reinterpreted against the new baseline."""
    if not lab or fid is None or r is None:
        return None
    other = _matchup_notice(lab, fid, r)
    if other is not None:
        return other
    kept = preserved_estimate(lab, fid, r)
    if kept is not None:
        sp = starting_point(r)
        mine = f"{kept['home']:.2f}–{kept['away']:.2f}"
        if sp is None:
            return (
                f"Your saved estimate for this match ({mine} goals) is kept. There is no "
                "quantitative starting point for this match now, so it cannot be adjusted "
                "here."
            )
        now = baseline_rounded(r)
        return (
            "The starting point for this match has changed since you saved Your View "
            f"(it was {kept['was']['home']:.2f}–{kept['was']['away']:.2f}, it is now "
            f"{now['home']:.2f}–{now['away']:.2f}). Your estimate is kept at {mine} goals; "
            "adjust it again or use Reset to start from the new starting point."
        )
    key = str(fid)
    stored = lab.get(key)
    was = (lab.get(CONTEXT_KEY) or {}).get(key) if stored else None
    if was is not None and not has_adjustment(normalise_state(stored)):
        was = None
    if was is None:
        was = (lab.get(WAS_KEY) or {}).get(key)
    if not was:
        return None
    sp = starting_point(r)
    now = model_context(r) if sp else None
    if was == now:
        return None
    before = _stamp_source(was)
    if now is None:
        why = "there is no quantitative starting point for this match now"
    elif before == "model" and sp["source"] == "market":
        why = (
            "the Diski 9 Goal Model has no prediction for this match now, so the starting "
            "point is the Market-implied Model"
        )
    elif before == "market" and sp["source"] == "model":
        why = (
            "the Diski 9 Goal Model now has an independent prediction for this match, which "
            "replaces the market-implied starting point"
        )
    elif before == "market" and was.split(":", 1)[0] != now.split(":", 1)[0]:
        why = "the Market-implied Model's methodology version has changed"
    elif before == "market":
        why = "the bookmaker prices behind the market-implied estimate have changed"
    elif matchup.base_stamp(was).split("|", 1)[0] != matchup.base_stamp(now).split("|", 1)[0]:
        why = "the Goal Model version has changed"
    else:
        why = "the model's estimated goals for this match have changed"
    return (
        f"Your earlier adjustments for this match are not applied because {why}. They were "
        "made against a different starting point; adjusting again starts from the current one."
    )


WAS_GOALS_KEY = "_wasg"  # {key: {"home", "away"}} of an account view not applied (P8-IDENT)

MATCHUP_NOTICES = {
    matchup.TEAMS: "Your saved view was for a different pairing of teams and is not applied.",
    matchup.REVERSED: (
        "Your saved view was for a different pairing of teams (home and away were the "
        "other way round) and is not applied."
    ),
    matchup.COMPETITION: (
        "Your saved view was made when this match was listed in a different competition "
        "and is not applied."
    ),
    matchup.SEASON: (
        "Your saved view was made when this match was listed in a different season and "
        "is not applied."
    ),
    matchup.RETURNED: (
        "Your saved view was made before this match's teams were changed and later changed "
        "back, so it is not applied."
    ),
    matchup.UNVERIFIED: (
        "We cannot confirm that your saved view belongs to the current matchup. It has not "
        "been applied."
    ),
}


def matchup_reason(stamp: str, r: dict) -> str:
    """Why a view saved against ``stamp`` is not applied (``diski9.matchup`` keys), from
    the fixture's recorded periods; ``unverified`` whenever they cannot say."""
    mc = r.get("_matchup") or {}
    periods = mc.get("periods") or []
    current = mc.get("identity")
    if current is None:
        return matchup.UNVERIFIED
    here = current_marker(r)
    if r.get("_model_context"):  # a round edition: its own recorded period
        for p in periods:
            if p["marker"] == here or (here is None and p["complete"]):
                current = p["identity"]
                break
    return matchup.reason(matchup.stamp_marker(stamp), tuple(current), periods)


def _matchup_notice(lab: dict, fid, r: dict) -> str | None:
    """The notice for a saved view of another (or an unverifiable) matchup: why it is not
    applied and, when known, the earlier estimate it keeps - shown as inactive."""
    if not (is_research_key(fid) or r.get("_preserve")):
        return None
    key = str(fid)
    stamp, goals = (lab.get(CONTEXT_KEY) or {}).get(key), None
    stored = lab.get(key)
    if stored is not None and stamp is not None:
        parts = _stamp_parts(stamp)
        state = normalise_state(stored, {"home": parts[2], "away": parts[3]} if parts else None)
        if not has_adjustment(state):
            stamp = None
        elif parts is not None:
            b = breakdown({"home": round(parts[2], 2), "away": round(parts[3], 2)}, state)
            goals = {"home": b["home"]["final"], "away": b["away"]["final"]}
    else:
        stamp = None
    if stamp is None:
        stamp = (lab.get(WAS_KEY) or {}).get(key)
        goals = (lab.get(WAS_GOALS_KEY) or {}).get(key)
    if stamp is None or matchup_compatible(stamp, r):
        return None
    text = MATCHUP_NOTICES[matchup_reason(stamp, r)]
    if goals:
        text += (
            f" Your earlier estimate ({goals['home']:.2f}–{goals['away']:.2f} goals) is kept "
            "but not used; adjusting starts from the current starting point."
        )
    return text


def store_adjustment(lab: dict | None, fid, r: dict, state: dict | None,
                     stamp: str | None = None) -> dict:  # fmt: skip
    """A new Match Lab store with this fixture's state (or without it, when empty)
    and its model context stamp (``stamp``: the stamp the state was saved against, when
    it is not the current one - a preserved account view, R3)."""
    lab = dict(lab or {})
    stamps = dict(lab.get(CONTEXT_KEY) or {})
    if state is None:
        lab.pop(str(fid), None)
        stamps.pop(str(fid), None)
    else:
        lab[str(fid)] = state
        stamps[str(fid)] = stamp or model_context(r)
        for k in (WAS_KEY, WAS_GOALS_KEY):
            was = dict(lab.get(k) or {})
            if was.pop(str(fid), None) is not None:
                if was:
                    lab[k] = was
                else:
                    lab.pop(k, None)
    if stamps:
        lab[CONTEXT_KEY] = stamps
    else:
        lab.pop(CONTEXT_KEY, None)
    return lab


def normalise_state(stored: dict | None, base_r: dict | None = None) -> dict:
    """A complete, independent copy of a fixture's state (handles missing keys and the
    earlier {"home": final, "away": final} format)."""
    state = new_state()
    if not stored:
        return state
    if stored.get(KEPT_KEY):
        state[KEPT_KEY] = True
    if "cats" not in stored and "manual" not in stored and "context" not in stored:
        if base_r:
            for s in SIDES:  # earlier format: final estimates only
                if s in stored:
                    state["manual"][s] = round(float(stored[s]) - base_r[s], 2)
        return state
    for k in CATEGORY_KEYS:
        c = (stored.get("cats") or {}).get(k) or {}
        state["cats"][k] = {
            "home": float(c.get("home") or 0.0),
            "away": float(c.get("away") or 0.0),
        }
    ctx = stored.get("context") or {}
    state["context"] = {
        "home": float(ctx.get("home") or 0.0),
        "away": float(ctx.get("away") or 0.0),
    }
    for s in SIDES:
        state["manual"][s] = float((stored.get("manual") or {}).get(s) or 0.0)
    return state


def category_total(state: dict, side: str) -> float:
    return round(sum(state["cats"][k][side] for k in CATEGORY_KEYS), 2)


def context_total(state: dict, side: str) -> float:
    return round(state["context"][side], 2)


def has_adjustment(state: dict | None) -> bool:
    """True when the state is a personal view: any adjustment, or a preserved saved
    estimate re-expressed against a new baseline (R3), even with zero effective
    adjustment."""
    if not state:
        return False
    if state.get(KEPT_KEY):
        return True
    return any(
        abs(state["manual"][s]) > 1e-9
        or abs(category_total(state, s)) > 1e-9
        or abs(context_total(state, s)) > 1e-9
        for s in SIDES
    )


def is_empty(state: dict) -> bool:
    return not has_adjustment(state)


def breakdown(base_r: dict, state: dict) -> dict:
    """Per side: baseline, Section B (match context), Section C total, manual adjustment
    and the final estimate (kept within 0-10 goals; ``clipped`` says when that limit
    applied)."""
    out = {}
    for s in SIDES:
        ctx = context_total(state, s)
        cats = category_total(state, s)
        raw = round(base_r[s] + ctx + cats + state["manual"][s], 2)
        final = round(min(max(raw, 0.0), ADJUST_MAX), 2)
        out[s] = {
            "base": base_r[s],
            "context": ctx,
            "cats": cats,
            "manual": round(state["manual"][s], 2),
            "raw": raw,
            "final": final,
            "clipped": final != raw,
        }
    return out


def user_estimates(r: dict, state: dict | None) -> dict | None:
    """Final user estimates, or None when nothing is adjusted (the model is shown)."""
    if not has_adjustment(state):
        return None
    b = breakdown(baseline_rounded(r), state)
    return {s: b[s]["final"] for s in SIDES}


def adjustment_text(x: float) -> str:
    """Category adjustment as shown in its box: 0.00, -0.15, 0.05 (two decimals)."""
    return "0.00" if abs(x) < 0.005 else f"{x:.2f}"


def signed_text(x: float) -> str:
    """Section B box value with an explicit sign: +0.15, -0.20, 0.00."""
    return "0.00" if abs(x) < 0.005 else f"{x:+.2f}"


def signed(x: float) -> str:
    return "0.00" if abs(x) < 0.005 else f"{x:+.2f}"


def pp(delta: float) -> str:
    """Percentage-point change, e.g. '+6.0 pp'; '0.0 pp' when unchanged."""
    v = round(delta * 100, 1)
    return "0.0 pp" if v == 0 else f"{v:+.1f} pp"


# ----------------------------------------------------------- A. baseline
def _eg_tile(team: str, value: float, note: str | None) -> html.Div:
    return html.Div(
        [
            html.Div(team, className="tile-team"),
            html.Div(
                [
                    html.Span(goals2(value), className="tile-value"),
                    html.Span("estimated goals", className="tile-unit"),
                ],
                className="tile-score",
            ),
            html.Div(note, className="muted small") if note else None,
        ],
        className="tile eg-tile",
    )


def role_tag(text: str, kind: str) -> html.Span:
    """Keeps the four kinds of information apart: model estimate, context, your
    research / assumptions and market."""
    return html.Span(text, className=f"role-tag role-{kind}")


def prob_bars(probs: dict, market: str, cls: str = "") -> html.Div:
    rows = []
    for key, label in MARKET_KEYS[market]:
        p = probs[key]
        rows.append(
            html.Div(
                [
                    html.Span(label, className="bar-label"),
                    html.Div(
                        html.Div(className="bar-fill", style={"width": f"{p * 100:.1f}%"}),
                        className="bar-track",
                        **{"aria-hidden": "true"},
                    ),
                    html.Span(pct1(p), className="bar-value"),
                ],
                className="bar-row",
            )
        )
    return html.Div(rows, className=f"prob-bars {cls}".strip())


MARKET_IMPLIED_HELP = (
    "Market-implied estimated goals are the goals per team that best reproduce the "
    "bookmakers' consensus probabilities under the same Poisson calculation. They are "
    "estimates derived from bookmaker probabilities: not shot-based xG and not an "
    "independent Diski 9 prediction."
)
FIT_NOTE = {
    "good": "Good fit: these estimated goals reproduce the bookmaker probabilities to within "
    "2 percentage points.",
    "approximate": "Approximate fit: these estimated goals reproduce the bookmaker probabilities "
    "only to within 4 percentage points, so treat them as a rough starting point.",
}
FIT_CAVEAT = (
    "A close fit shows that the estimated goals represent the bookmaker prices; it does not "
    "show that they predict results better than the bookmakers."
)
NO_EDGE_NOTE = (
    "No Diski 9 Model Edge or Model EV for this match: the starting point is derived from "
    "the bookmakers' own prices, so it is not an independent prediction."
)
# CP9.7 Stage 2b (P9-D4, P9-D4-R1): the State B value check is Your View only
STATE_B_VALUE_NOTE = (
    "Your View is based on subjective adjustments to market-implied estimated goals. These "
    "results do not represent an independent Diski 9 statistical edge."
)
STATE_B_UNADJUSTED_NOTE = (
    "Your View has not changed the estimated goals, so it is the market-implied starting "
    "point. Any difference from the bookmakers would only be the fit residual, not your "
    "view, so no difference, EV or fair odds are shown. Adjust in Evaluate to compare Your "
    "View with the market."
)
# Owner-approved refinement: a saved Your View kept from an earlier starting point (R3)
# is compared with the market of this context as it stands; the saved view is unchanged.
PRESERVED_VIEW_NOTE = (
    "Your saved view is based on an earlier starting point. The comparison uses the current "
    "market probabilities and odds."
)


def source_line(r: dict) -> html.Div | None:
    """'Starting point: Diski 9 Goal Model' / 'Market-implied Model' above the
    estimated goals (State A/B), or nothing (State C). A historical market-implied
    starting point (CP4R) carries a 'Historical' tag and the time its prices were seen."""
    sp = starting_point(r)
    if sp is None:
        return None
    historical = sp.get("source") == "market" and sp.get("freshness") == "historical"
    return html.Div(
        [
            html.Span("Starting point: ", className="muted small"),
            html.Strong(sp["label"], className=f"lab-source {sp['source']}"),
            pill("Historical", "warn subtle lab-historical") if historical else None,
            html.P(historical_note(sp), className="small stale-note lab-historical-note")
            if historical
            else None,
            html.P(fixture_change_note(sp), className="small stale-note lab-fixture-change-note")
            if sp.get("source") == "market" and sp.get("fixture_changed")
            else None,
        ],
        className="lab-source-line",
    )


def _age_text(hours) -> str:
    if hours is None:
        return ""
    if hours < 1:
        return " (under 1 h ago)"
    if hours < 48:
        return f" ({hours:.0f} h ago)"
    return f" ({hours / 24:.0f} days ago)"


def historical_note(sp: dict) -> str:
    """The warning under a historical market-implied starting point (CP4R)."""
    seen = sp.get("seen_local") or "an earlier retrieval"
    return (
        f"Based on the last reliable market prices, seen by Diski 9 {seen}"
        f"{_age_text(sp.get('age_hours'))}. Current prices may differ."
    )


def fixture_change_note(sp: dict) -> str:
    """Option 1B: the concise disclosure under a market-implied starting point whose
    prices were observed before a recorded fixture change. A specific change is named
    only when the recorded fixture versions establish it."""
    fields = set(sp.get("changed_fields") or ())
    what = {
        frozenset({"kickoff"}): "The kick-off time has",
        frozenset({"venue"}): "The venue has",
        frozenset({"kickoff", "venue"}): "The kick-off time and venue have",
    }.get(frozenset(fields))
    if what is None:
        return FIXTURE_CHANGE_NOTE
    return (
        f"{what} changed since these prices were observed. The market may not reflect the "
        "latest circumstances."
    )


FIXTURE_CHANGE_TIME_NOTE = (
    "This is when Diski 9 recorded the change, not necessarily when it happened or when "
    "bookmakers knew of it."
)


FIT_OUTCOME_LABELS = {
    "HOME": "Home", "DRAW": "Draw", "AWAY": "Away", "BTTS_YES": "Yes", "BTTS_NO": "No",
    "OVER_2_5": "Over 2.5", "UNDER_2_5": "Under 2.5",
}  # fmt: skip
FIT_MARKET_LABELS = {"1x2": "Match Result", "btts": "Both Teams to Score", "ou25": "Over/Under 2.5"}
PROVIDER_TIME_NOTE = (
    "Seen by Diski 9 is when our own collection last saw these prices. Provider update is "
    "when the data provider last refreshed its record; it is not necessarily when a "
    "bookmaker changed a price."
)


def fit_prices_details(sp: dict) -> html.Details | None:
    """The prices behind a live market-implied estimate (CP4R), in the starting-point
    details: consensus reference odds per market used, the number of independent
    bookmaker groups and both timestamps. Historical estimates say plainly that the
    bookmaker card shows the latest prices, which did not produce this estimate."""
    rows = sp.get("fit_markets")
    if not rows:
        return None
    historical = sp.get("freshness") == "historical"
    items = [
        html.Li(
            f"{FIT_MARKET_LABELS.get(m['key'], m['key'])}: "
            + " · ".join(
                f"{FIT_OUTCOME_LABELS.get(o, o)} {float(v):.2f}" for o, v in m["odds"].items()
            )
            + f" ({m['groups']} independent bookmaker groups)"
        )
        for m in rows
    ]
    times = (
        f"Seen by Diski 9: {sp.get('seen_local') or '—'} · "
        f"Provider update: {sp.get('provider_local') or '—'}"
    )
    lead = (
        "This estimate was fitted from the prices of that earlier snapshot. The bookmaker "
        "card shows the latest available reference prices, which did not produce it."
        if historical
        else "This estimate was fitted from these current reference prices."
    )
    return html.Details(
        [
            html.Summary("Prices behind this estimate"),
            html.P(lead, className="muted small"),
            html.Ul(items, className="small fit-prices"),
            html.P(times, className="muted small"),
            html.P(PROVIDER_TIME_NOTE, className="muted small"),
            html.P(
                f"Fixture change recorded by Diski 9: {sp.get('change_local') or '—'}. "
                + FIXTURE_CHANGE_TIME_NOTE,
                className="muted small fit-change-time",
            )
            if sp.get("fixture_changed")
            else None,
        ],
        className="acc fit-prices-details",
    )


def unavailable_message(r: dict) -> list:
    """State C: why no quantitative starting point exists (no estimate is made up)."""
    g = r.get("goal_model") or {}
    out = [html.Div(g.get("message"), className="unavailable")]
    why = r.get("_starting_point_unavailable")
    if why:
        out.append(
            html.P(f"Market-implied estimate unavailable: {why}", className="muted small mi-why")
        )
    out.append(
        html.P(
            "Estimated goals and adjustments are not available for this match. The fixture "
            "information, statistics and bookmaker prices below remain available.",
            className="muted small",
        )
    )
    return out


def _market_baseline(r: dict, market: str, head) -> html.Div:
    sp = starting_point(r)
    f = r["fixture"]
    eg = sp["estimated_goals"]
    frozen = sp.get("context") == "frozen"
    return html.Div(
        [
            head,
            source_line(r),
            html.Div(
                [_eg_tile(f["home"], eg["home"], None), _eg_tile(f["away"], eg["away"], None)],
                className="tiles",
            ),
            html.Div(
                [
                    html.Span(MARKET_TITLE[market], className="label"),
                    html.Span("Market-implied probabilities (fitted)", className="muted small"),
                ],
                className="label-row",
            ),
            prob_bars(sp["probabilities"], market),
            html.P(FIT_NOTE[sp["quality"]], className=f"small fit-note fit-{sp['quality']}"),
            html.P(
                [
                    "The Diski 9 Goal Model has no independent prediction for this match (",
                    ((r.get("goal_model") or {}).get("message") or "unavailable").rstrip("."),
                    "). ",
                    MARKET_IMPLIED_HELP,
                ],
                className="muted small",
            ),
            html.P(FIT_CAVEAT, className="muted small"),
            None if frozen else fit_prices_details(sp),
            html.P(
                "Fitted from the latest published Weekly Challenge prices."
                if (r.get("_context") or {}).get("rolling")
                else "Fitted from the frozen Weekly Challenge snapshot's bookmaker probabilities; "
                "later odds never change it.",
                className="muted small",
            )
            if frozen
            else None,
        ],
        className="lab-section lab-baseline",
    )


def baseline_section(r: dict, market: str) -> html.Div:
    g = r["goal_model"]
    f = r["fixture"]
    market_sp = is_market_implied(r)
    head = html.Div(
        [
            html.H3(
                "Market-implied estimate" if market_sp else "Model estimate",
                className="ml-card-title",
            ),  # fmt: skip
            info(
                MARKET_IMPLIED_HELP
                if market_sp
                else [
                    ESTIMATED_GOALS_HELP,
                    " ",
                    learn_link("Learn more", "tg-estimated-goals"),
                ],
                "About estimated goals",
            ),
        ],
        className="label-row",
    )
    if market_sp:
        return _market_baseline(r, market, head)
    if not g.get("available"):
        return html.Div([head, *unavailable_message(r)], className="lab-section lab-baseline")
    notes = {"home": None, "away": None}
    early = (
        html.P(gm.LIMITED_DATA_WARNING, className="muted small limited-note")
        if g.get("early_season")
        else None
    )
    return html.Div(
        [
            head,
            source_line(r),
            html.Div(
                [
                    _eg_tile(f["home"], g["estimated_goals"]["home"], notes["home"]),
                    _eg_tile(f["away"], g["estimated_goals"]["away"], notes["away"]),
                ],
                className="tiles",
            ),
            html.Div(
                [
                    html.Span(MARKET_TITLE[market], className="label"),
                    html.Span("Diski 9 model probabilities", className="muted small"),
                ],
                className="label-row",
            ),
            prob_bars(g["probabilities"], market),
            early,
            html.P(
                "Calculated from this season's league goals scored and conceded, adjusted for "
                "the opponent and the league's home and away scoring. Not adjusted for team "
                "news.",
                className="muted small",
            ),
            html.Div([model_calculation(r)], className="acc-group")
            if (r.get("_context") or {}).get("kind") != "round"
            else html.P(
                "These estimated goals come with the latest published Weekly Challenge prices."
                if (r.get("_context") or {}).get("rolling")
                else (
                    "These estimated goals were frozen with the Weekly Challenge snapshot. Turn "
                    "on Use latest available data to see the latest estimate and its calculation."
                ),
                className="muted small",
            ),
        ],
        className="lab-section lab-baseline",
    )


def model_calculation(r: dict) -> html.Details:
    """The inputs and arithmetic of the Goal Model for this fixture."""
    g = r["goal_model"]
    L, f = g["league"], r["fixture"]
    p = g["model"]["parameters"]

    def team_rows(side: str, name: str) -> list:
        t = g[f"{side}_team"]
        rec = t["record"]
        return [
            html.Tr([html.Td(name, colSpan=2, className="grid-sub")]),
            html.Tr(
                [
                    html.Td("Home: played · scored · conceded"),
                    html.Td(
                        f"{rec['home_played']} · {rec['home_scored']} · {rec['home_conceded']}",
                        className="num",
                    ),
                ]
            ),
            html.Tr(
                [
                    html.Td("Away: played · scored · conceded"),
                    html.Td(
                        f"{rec['away_played']} · {rec['away_scored']} · {rec['away_conceded']}",
                        className="num",
                    ),
                ]
            ),
            html.Tr(
                [
                    html.Td("Strength (1.00 = league average)"),
                    html.Td(f"{t['strength']:.3f}", className="num"),
                ]
            ),
            html.Tr(
                [
                    html.Td("Goal tempo (1.00 = league average)"),
                    html.Td(f"{t['tempo']:.3f}", className="num"),
                ]
            ),
        ]

    prior = f"{L['current_matches']} league matches this season (current season only)"
    dist = []
    for side, lam in (
        ("home", g["estimated_goals"]["home"]),
        ("away", g["estimated_goals"]["away"]),
    ):
        d = gm.goal_distribution(lam)
        dist.append(
            html.Tr([html.Td(f[side])] + [html.Td(f"{x * 100:.0f}%", className="num") for x in d])
        )
    return accordion(
        "How it's calculated",
        html.P(
            "1. League averages: home teams score "
            f"{L['home']:.2f} and away teams {L['away']:.2f} goals per match ({prior}).",
            className="explain",
        ),
        html.P(
            "2. Each team's goals scored and conceded this season are compared with what an "
            "average team would score and concede at the same venues. Strength says how much a "
            "team outscores the league; goal tempo says how high-scoring its matches are. Both "
            f"start at the league average and move towards the team's own record: strength "
            f"with {p['k_s']:g} pseudo-matches of smoothing, tempo with {p['k_t']:g}.",
            className="explain",
        ),
        html.Table(
            html.Tbody(team_rows("home", f["home"]) + team_rows("away", f["away"])),
            className="grid compact",
        ),
        html.P(
            f"3. Estimated goals: {f['home']} = {L['home']:.2f} × (strength ratio) × (both tempos) "
            f"= {goals2(g['estimated_goals']['home'])}; {f['away']} = {L['away']:.2f} × (inverse "
            f"ratio) × (both tempos) = {goals2(g['estimated_goals']['away'])}.",
            className="explain",
        ),
        html.P("4. Goals follow a Poisson distribution for each team:", className="explain"),
        html.Div(
            html.Table(
                [
                    html.Thead(
                        html.Tr(
                            [html.Th("Goals")]
                            + [html.Th(str(k), className="num") for k in range(6)]
                            + [html.Th("6+", className="num")]
                        )
                    ),
                    html.Tbody(dist),
                ],
                className="grid compact",
            ),
            className="scroll-x",
        ),
        html.P(
            "Every scoreline's probability is the product of the two teams' probabilities; "
            "adding up the right scorelines gives each market. All three markets come from the "
            "same two numbers, so they always agree.",
            className="explain",
        ),
        scoreline.section(
            f["home"], f["away"], g["estimated_goals"]["home"], g["estimated_goals"]["away"]
        ),
        html.P(
            f"Goal Model {g['model']['goal_model_version']} · data up to "
            f"{r['cutoff'][:16].replace('T', ' ')} UTC · parameters fixed for the season.",
            className="muted small",
        ),
    )


# ------------------------------------------------------------ B. context
# CP9.6-D (option D-1, 13 Dec 2026): the Diski Form Score, the league-average score, the
# venue score and the form difference are retired from active display. The card shows
# the facts only: results, a streak (CP9.6-E) and a factual summary line.
RECENT_RESULTS_CAPTION = "Most recent first."
STREAK_WINDOW_NOTE = (
    "A streak counts every league match this season, so it can be longer than the results "
    "shown here."
)


def recent_facts(r: dict, side: str) -> str:
    """'Last 6 league matches: W1 D1 L4 · scored 5, conceded 11' from the cached
    payload's own match list (nothing recalculated)."""
    rows = r["teams"][side]["form"].get("matches") or []
    n = len(rows)
    if n == 0:
        return "No league matches yet"
    res = [m.get("result") for m in rows]
    goals = [tuple(int(x) for x in str(m.get("score", "")).split("-")) for m in rows]
    if n >= stk.MIN_LENGTH:
        head = f"Last {n} league matches"
    else:
        head = f"{n} league match{'es' if n != 1 else ''} so far"
    parts = [
        f"{head}: W{res.count('W')} D{res.count('D')} L{res.count('L')}",
        f"scored {sum(g[0] for g in goals)}, conceded {sum(g[1] for g in goals)}",
    ]
    # league position is not repeated here: the League positions card shows it with its
    # source (official standings when available), so the page never shows two positions
    return " · ".join(parts)


def streak_pill(s: dict | None) -> html.Span | None:
    """'Won last N' (muted green) or 'Lost last N' (muted red); nothing below three."""
    if not s:
        return None
    text = stk.label(s["kind"], s["length"])
    more = f"the {s['length']} most recent league matches this season"
    return html.Span(
        [text, html.Span(f": {more}", className="sr-only")],
        className=f"streak-pill streak-{s['kind']}",
        title=f"{text}: {more}",
    )


def _window(r: dict) -> int:
    return int((r.get("config") or {}).get("form_window") or 8)


def _recent_rows(r: dict, streaks: dict | None) -> tuple[list, bool]:
    """Each team: name, result chips (the payload's window, most recent first), a streak
    pill when one applies, and the factual summary line; and whether a pill is shown."""
    rows, shown = [], False
    for s in SIDES:
        tm = r["teams"][s]
        seq = tm["form"]["sequence"]
        st = (streaks or {}).get(s)
        if st and not stk.consistent_with_sequence(st, seq, _window(r)):
            st = None  # never mix a later store read with the cached results shown
        shown = shown or st is not None
        rows.append(
            html.Div(
                [
                    html.Span(tm["team"], className="recent-team"),
                    sequence(seq) if seq else None,
                    streak_pill(st),
                    html.Span(recent_facts(r, s), className="recent-facts muted small"),
                ],
                className="recent-row",
            )
        )
    return rows, shown


def recent_results(r: dict, streaks: dict | None = None) -> html.Details:
    """The "Recent results" card: the facts, with the match list (date, opponent, venue,
    score) one click deeper. ``streaks`` comes from :func:`streaks_for` (None: no pills)."""
    rows, shown = _recent_rows(r, streaks)
    notes = [html.Div(RECENT_RESULTS_CAPTION, className="muted small recent-caption")]
    if shown:  # the full-season streak can be longer than the results shown
        notes.append(html.Div(STREAK_WINDOW_NOTE, className="muted small recent-caption"))
    return accordion(
        "Recent results",
        html.Div([*rows, *notes], className="recent-summary"),
        matches_section(r, "1X2", "Recent league matches"),
    )


def streaks_for(data: Any, r: dict | None) -> dict | None:
    """Both teams' full-season streaks at the payload's cutoff, read from the football
    store the Match Lab already uses (``data.engine``, as the Power & Tempo card does).
    None when there is no store or it can't be read: streaks never block the Match Lab."""
    engine = getattr(data, "engine", None)
    if engine is None or not r:
        return None
    try:
        with engine.connect() as conn:
            return stk.fixture_streaks(conn, r)
    except Exception:  # noqa: BLE001 - context only; never blocks the Match Lab
        return None


def _as_card(d: html.Details, cls: str = "") -> html.Div:
    """A collapsed context accordion shown as an always-visible card (CP9.6-B/C
    restructure: the Investigate stage has no section-level dropdowns)."""
    summary, body = d.children[0], d.children[1]
    kids = body.children
    kids = list(kids) if isinstance(kids, (list, tuple)) else [kids]
    return html.Div(
        [html.H3(summary.children, className="ml-card-title"), *kids],
        className=f"ml-card {cls}".strip(),
    )


def investigate_panel(r: dict, market: str, official: dict, streaks: dict | None = None) -> list:
    """Investigate: research the football. Form, the selected goals market's recent
    record, league positions and head-to-head as visible cards; one double-counting
    note. Context only: none of it changes the model."""
    t = r["teams"]
    cards = [_as_card(recent_results(r, streaks), "inv-form")]
    if market != "1X2":
        key = "btts" if market == "BTTS" else "over_2_5"
        lb = r.get("league_baseline")
        word = "BTTS" if market == "BTTS" else "Over 2.5"
        cards.append(
            _as_card(
                accordion(
                    f"Recent {word} record",
                    html.P(
                        "What happened in each team's last (up to ten) league matches this "
                        "season. A record describes the past; it is not a probability.",
                        className="muted small",
                    ),
                    html.Div(
                        [record_tile(t[s], key, market, lb) for s in SIDES], className="tiles"
                    ),  # fmt: skip
                    html.P(LIMITED_GOALS, className="muted small")
                    if r["limited_data"]["goals"]
                    else None,
                    league_baseline_block(r, market),
                    goals_breakdown_table(r, market),
                    matches_section(r, market),
                ),
                "inv-record",
            )
        )
    cards += [_as_card(positions_section(r, official), "inv-positions"),
              _as_card(h2h_section(r), "inv-h2h")]  # fmt: skip
    frozen = (r.get("_context") or {}).get("kind") == "round" and not (
        (r.get("_context") or {}).get("rolling")
    )
    return [
        html.P(CONTEXT_NOTE, className="ml-note context-note"),
        html.P(FROZEN_CONTEXT_NOTE, className="muted small context-note frozen-context-note")
        if frozen
        else None,
        html.Div(cards, className="inv-grid"),
    ]


# ------------------------------------------------------- Evaluate: the adjustment grid
# Match Lab wording (owner, CP9.6-B/C refinement). The shared FACTORS_NOTE stays unchanged:
# it is pinned and also used in Lucy's methodology prompts.
EVALUATE_INTRO = (
    "Adjust only for information the model has not already captured. Judge each team "
    "separately and leave an adjustment at 0.00 when the evidence is unclear."
)
STEP_NOTE = (
    "Each box is goals per team, in steps of 0.05. Match context: up to ±{ctx:.2f}; each "
    "other category: up to ±{cat:.2f}. These ranges are guardrails, not validated effect "
    "sizes. Use − and +, or type a value. Adjustments are optional "
    "and start at 0.00; Diski 9 never assigns a value to a factor for you."
)


def _stepper(box, dec_id, inc_id, what: str) -> html.Div:
    """− box + : the buttons change the box by 0.05 in the browser; the box is the one
    input the callbacks read (CP9.6-B/C: no sliders)."""
    return html.Div(
        [
            html.Button(
                "−",
                id=dec_id,
                n_clicks=0,
                type="button",
                className="step-btn",
                **{"aria-label": f"Decrease {what} by 0.05"},
            ),  # fmt: skip
            box,
            html.Button(
                "+",
                id=inc_id,
                n_clicks=0,
                type="button",
                className="step-btn",
                **{"aria-label": f"Increase {what} by 0.05"},
            ),  # fmt: skip
        ],
        className="stepper",
        role="group",
        **{"aria-label": what},
    )


def _signed_box(box_id, text: str, what: str) -> dcc.Input:
    return dcc.Input(
        id=box_id,
        type="text",
        inputMode="decimal",
        value=text,
        debounce=0.4,
        pattern=r"[+\-]?[0-9]*([.,][0-9]{0,2})?",
        className="adj-input cat-input goal-input step-005 allow-negative",
        placeholder="0.00",
    )


def _goal_box(side: str, cur: float, what: str) -> dcc.Input:
    return dcc.Input(
        id=f"lab-{side}-input",
        type="text",
        inputMode="decimal",
        value=goals2(cur),
        debounce=True,
        pattern=r"[0-9]+([.,][0-9]{0,2})?",
        className="adj-input goal-input step-001",
    )


def _row_label(title: str, help_body, label: str) -> html.Td:
    return html.Td([html.Span(title, className="grid-cat"), info(help_body, label)],
                   className="grid-label")  # fmt: skip


def adjustment_grid(r: dict, state: dict, market_sp: bool = False) -> html.Div:
    """All five adjustment categories and the final estimate, home and away, visible at
    once. The boxes are the existing inputs (same ids, limits, parsing and arithmetic):
    Match context and the four categories are added to the starting point; typing your
    estimated goals sets the final value and the manual adjustment is worked out, so
    nothing is counted twice."""
    f = r["fixture"]
    base_r = baseline_rounded(r)
    b = breakdown(base_r, state)
    c = state["context"]

    def cell(box, dec, inc, what):
        return html.Td(_stepper(box, dec, inc, what), className="grid-cell")

    rows = [
        html.Tr(
            [
                _row_label(
                    "Match context",
                    [
                        html.P(CONTEXT_ADJUST_NOTE),
                        html.P(
                            "Form, league positions and head-to-head are in Investigate. The "
                            f"±{CONTEXT_MAX:.2f} range is a guardrail, not a validated "
                            "effect size.",
                            className="muted",
                        ),
                    ],
                    "About the match context adjustment",
                ),  # fmt: skip
                *[
                    cell(
                        _signed_box(f"ctx-{s}", signed_text(c[s]), f"Match context, {f[s]}"),
                        f"ctx-{s}-dec",
                        f"ctx-{s}-inc",
                        f"match context for {f[s]}",
                    )
                    for s in SIDES
                ],  # fmt: skip
            ],
            className="grid-row grid-context",
        )
    ]
    for key, title, items in CATEGORIES:
        cat = state["cats"][key]
        rows.append(
            html.Tr(
                [
                    _row_label(
                        title,
                        [html.Ul([html.Li(i) for i in items]), html.P(CATEGORY_GUIDANCE[key])],
                        f"About {title}",
                    ),  # fmt: skip
                    *[
                        cell(
                            _signed_box(
                                {"type": "cat-adj", "cat": key, "side": s},
                                adjustment_text(cat[s]),
                                f"{title}, {f[s]}",
                            ),
                            {"type": "cat-dec", "cat": key, "side": s},
                            {"type": "cat-inc", "cat": key, "side": s},
                            f"{title} for {f[s]}",
                        )  # fmt: skip
                        for s in SIDES
                    ],
                ],
                className="grid-row",
            )
        )
    rows.append(
        html.Tr(
            [
                _row_label(
                    "Your estimated goals",
                    [
                        html.P(
                            "Your final estimated goals: the starting point plus the "
                            "adjustments above. Type a value here to set it directly; the "
                            "difference becomes a manual adjustment, so nothing is counted "
                            "twice."
                        ),
                        html.P(f"Between 0 and {ADJUST_MAX:g} goals.", className="muted"),
                    ],
                    "About your estimated goals",
                ),  # fmt: skip
                *[
                    cell(
                        _goal_box(s, b[s]["final"], f"Your estimated goals, {f[s]}"),
                        f"lab-{s}-input-dec",
                        f"lab-{s}-input-inc",
                        f"your estimated goals for {f[s]}",
                    )
                    for s in SIDES
                ],  # fmt: skip
            ],
            className="grid-row grid-final",
        )
    )
    head = html.Tr(
        [html.Th("Category")]
        + [html.Th(f[s], className=f"grid-team grid-{s}", title=f[s]) for s in SIDES]
    )
    return html.Div(
        [
            html.H3("Your adjustments", className="ml-card-title"),
            html.P(EVALUATE_INTRO, className="muted small"),
            html.Div(
                html.Table([html.Thead(head), html.Tbody(rows)], className="adj-grid"),
                className="adj-grid-wrap",
            ),
            html.P(STEP_NOTE.format(ctx=CONTEXT_MAX, cat=CATEGORY_MAX), className="muted small"),
            html.P(FACTORS_CAUTION, className="muted small caution"),
            html.Div(
                [
                    # ML-01 (CP3A-4B): orders Your View edits; lives with the inputs
                    dcc.Store(id=LAB_GATE),
                    html.Button(
                        "Reset to starting point" if market_sp else "Reset to model",
                        id="lab-reset",
                        n_clicks=0,
                        className="pager-btn reset-btn",
                    ),
                    html.Span(
                        "Clears every adjustment and restores the "
                        f"{'starting-point' if market_sp else 'model'} estimates.",
                        className="muted small",
                    ),
                ],
                className="adj-actions",
            ),
        ],
        className="ml-card adj-card",
    )


# ------------------------------------------------------ D. adjustments
def breakdown_table(r: dict, b: dict) -> html.Table:
    f = r["fixture"]

    def row(label, key, fmt, cls=""):
        return html.Tr(
            [html.Td(label)]
            + [html.Td(fmt(b[s][key]), className=f"num {cls}".strip()) for s in SIDES]
        )

    return html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th("Component"),
                        html.Th(f["home"], className="num team-col", title=f["home"]),
                        html.Th(f["away"], className="num team-col", title=f["away"]),
                    ]
                )
            ),
            html.Tbody(
                [
                    row("Starting point", "base", goals2),
                    row("Match context", "context", signed),
                    row("Other categories", "cats", signed),
                    row("Manual adjustment", "manual", signed),
                    row("Your estimated goals", "final", goals2, "strong final-row"),
                ]
            ),
        ],
        className="grid compact breakdown",
    )


def comparison_table(base: dict, mine: dict | None, markets: tuple[str, ...]) -> html.Table:
    rows = []
    for market in markets:
        if len(markets) > 1:
            rows.append(html.Tr(html.Td(MARKET_TITLE[market], colSpan=4, className="grid-sub")))
        for key, label in MARKET_KEYS[market]:
            b = base[key]
            m = mine[key] if mine else b
            rows.append(
                html.Tr(
                    [
                        html.Td(label),
                        html.Td(pct1(b), className="num"),
                        html.Td(pct1(m), className="num strong" if mine else "num"),
                        html.Td(pp(m - b), className="num delta"),
                    ]
                )
            )
    return html.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th("Outcome"),
                        html.Th("Model", className="num"),
                        html.Th("Yours", className="num"),
                        html.Th(
                            "Change (pp)",
                            className="num",
                            title="Percentage points: 45.4% to 49.2% is +3.8 pp",
                        ),
                    ]
                )
            ),
            html.Tbody(rows),
        ],
        className="grid compact lab-table",
    )


def adjusted_probabilities(est: dict | None) -> dict | None:
    return gm.markets(est["home"], est["away"]) if est else None


def _view_tile(side: str, team: str, base: float, final: float, src: str) -> html.Div:
    delta = round(final - base, 2)
    note = f"{src} {goals2(base)}" + (f" · {signed(delta)}" if abs(delta) >= 0.005 else "")
    return html.Div(
        [
            html.Div(team, className="tile-team"),
            html.Div(
                [
                    html.Span(goals2(final), className="tile-value"),
                    html.Span("estimated goals", className="tile-unit"),
                ],
                className="tile-score",
            ),  # fmt: skip
            html.Div(note, className="muted small"),
        ],
        className=f"tile eg-tile view-{side}" + (" adjusted" if abs(delta) >= 0.005 else ""),
    )


def your_view(r: dict, market: str, state: dict, messages: list | None = None) -> list:
    """Evaluate's "Your View" panel: your estimated goals against the starting point,
    how they are built, and every market's probability with the change in percentage
    points. Recalculated from the same breakdown and Poisson markets as before."""
    sp = starting_point(r)
    market_sp = sp["source"] == "market"
    src = "market-implied" if market_sp else "model"
    base = sp["probabilities"]
    b = breakdown(baseline_rounded(r), state)
    est = user_estimates(r, state)
    mine = adjusted_probabilities(est)
    f = r["fixture"]
    notes = [html.P(m, className="lab-message") for m in (messages or [])]
    for s in SIDES:
        if b[s]["clipped"]:
            notes.append(
                html.P(
                    f"Your adjustments would take {f[s]} to {b[s]['raw']:.2f} goals; the "
                    f"estimate is held at {b[s]['final']:.2f} (estimated goals must be between "
                    f"0 and {ADJUST_MAX:g}).",
                    className="lab-message",
                )
            )
    order = (market, *[m for m in ALL_MARKETS if m != market])
    return [
        html.H3("Your View", className="ml-card-title"),
        *notes,
        html.Div(
            [_view_tile(s, f[s], b[s]["base"], b[s]["final"], src) for s in SIDES],
            className="tiles",
        ),  # fmt: skip
        html.P(
            f"No adjustments yet: Your View equals the {src} estimate. Use the grid to add "
            "your own view."
            if not mine
            else "Your probabilities are recalculated from your estimated goals with the same "
            "model calculation.",
            className="muted small",
        ),  # fmt: skip
        html.Div(
            [
                html.Div(
                    [
                        html.Div("How your estimate is built", className="lab-subhead"),
                        breakdown_table(r, b),
                    ],
                    className="lab-pane",
                ),  # fmt: skip
                html.Div(
                    [
                        html.Div("Probabilities", className="lab-subhead"),
                        comparison_table(base, mine, order),
                        html.P(
                            "Changes are in percentage points (pp): 45.4% to 49.2% is "
                            "+3.8 pp, not a 3.8% change.",
                            className="muted small",
                        ),
                    ],
                    className="lab-pane",
                ),
            ],
            className="lab-tables",
        ),
    ]


def lab_outputs(
    r: dict, market: str, ov: OddsView | None, state: dict | None, messages: list | None = None
):
    """(Evaluate's Your View panel, Decide's comparison) for a fixture's user state."""
    sp = starting_point(r)
    state = state or new_state()
    if sp is None:
        return [], decide_unavailable(r)
    est = user_estimates(r, state)
    mine = adjusted_probabilities(est)
    out = your_view(r, market, state, messages)
    if sp["source"] == "market":
        return out, state_b_decide(r, market, ov, state)
    return out, decide_view(market, ov, sp["probabilities"], mine)


def evaluate_panel(r: dict, market: str, ov: OddsView | None, state: dict) -> list:
    """Evaluate: form your own view. The adjustment grid and Your View side by side
    (stacked on phones). No starting point (State C): no adjustments, as before."""
    sp = starting_point(r)
    if sp is None:
        return [
            html.Div(
                [
                    html.H3("Your adjustments", className="ml-card-title"),
                    html.P("Adjustments need a model baseline.", className="muted small"),
                ],
                className="ml-card adj-card",
            )  # fmt: skip
        ]
    market_sp = sp["source"] == "market"
    out, _ = lab_outputs(r, market, ov, state)
    return [
        html.P(
            "Your adjustments start from the market-implied estimated goals, so your view is "
            "relative to the bookmakers' prices rather than an independent prediction.",
            className="ml-note",
        )
        if market_sp
        else None,
        html.Div(
            [
                adjustment_grid(r, state, market_sp),
                html.Div(
                    out, id="lab-output", className="ml-card view-card", **{"aria-live": "polite"}
                ),  # fmt: skip
            ],
            className="eval-grid",
        ),
    ]


# ----------------------------------------------------- the market comparison (Decide)
def displayed_market(ov: OddsView | None, market: str):
    """The bookmaker card's displayed consensus (fresh or stale), or None."""
    if ov is None or not ov.league_has_odds:
        return None
    dm = ov.markets[MARKET_OF[market]]
    return None if dm.status == "unavailable" else dm


def market_value(market: str, ov: OddsView | None, probs: dict | None) -> MarketValue | None:
    dm = displayed_market(ov, market)
    if dm is None or not probs:
        return None
    return compare(MARKET_OF[market], probs, dm.consensus)


def _signed_cell(value, text: str, positive) -> html.Td:
    return html.Td(text, className=f"num val-{sign_class(value, positive)}")


def _price(x) -> str:
    return f"{float(x):.2f}"


def _range(ov_row) -> str | None:
    """Spread of the individual bookmaker prices behind a consensus price."""
    if ov_row.min_odds is None or ov_row.max_odds is None:
        return None
    if ov_row.min_odds == ov_row.max_odds:
        return _price(ov_row.min_odds)
    return f"{_price(ov_row.min_odds)}–{_price(ov_row.max_odds)}"


def learn_link(text: str, anchor: str) -> dcc.Link:
    """A link to a Training Ground topic (CP3B-2): general lessons live there."""
    return dcc.Link(text, href=f"/learn#{anchor}", className="tg-learn-link")


NO_SELECTION = html.P(
    [html.Strong("Making no selection is always a valid decision. "),
     "Nothing here selects an outcome for you."],
    className="ml-note no-selection",
)  # fmt: skip


def decide_unavailable(r: dict) -> list:
    g = r.get("goal_model") or {}
    return [
        html.H3("Your view against the market", className="ml-card-title"),
        html.P(
            g.get("message") or "No statistical estimate for this match.", className="muted small"
        ),  # fmt: skip
        NO_SELECTION,
    ]


HELP_KEYS = ("model_probability", "market_probability", "reference_odds", "edge", "ev")


def decide_help() -> html.P:
    """One glossary popover per concept (the central glossary, so the definitions can
    never disagree), outside the table so phones need no sideways scrolling."""
    labels = ("Model", "Market", "Odds", "Edge", "EV")
    kids: list = ["What these mean: "]
    for i, (label, key) in enumerate(zip(labels, HELP_KEYS, strict=True)):
        kids += ([" · "] if i else []) + [education.term(label, key)]
    return html.P(kids, className="small decide-help")


def decide_view(market: str, ov: OddsView | None, base: dict, mine: dict | None) -> list:
    """Decide: the selected market's model and Your View probabilities against the
    bookmaker market, with edge and EV at the consensus reference odds - one table in
    place of the former "Your value check" and "Model vs market". The same
    ``diski9.odds.value.compare`` calculations as before; comparison only, never a
    recommendation. Positive EV is shown as conditional on the probability being right."""
    yours = mine or base
    mv = market_value(market, ov, yours)
    model_mv = market_value(market, ov, base)
    labels = dict(MARKET_KEYS[market])
    title = html.Div(
        [html.H3("Your view against the market", className="ml-card-title"),
         html.Span(MARKET_TITLE[market], className="muted small")],
        className="ml-card-head",
    )  # fmt: skip
    links = html.P(
        ["Learn more in the Training Ground: ",
         learn_link("odds and probabilities", "tg-odds"), " · ",
         learn_link("edge and EV", "tg-probabilities")],
        className="muted small",
    )  # fmt: skip
    if mv is None:
        return [
            title,
            html.P(
                "Market data unavailable: EV unavailable for this market (no bookmaker prices "
                "to compare with).",
                className="muted small",
            ),  # fmt: skip
            NO_SELECTION,
            links,
        ]
    model_by_key = {o.key: o for o in model_mv.outcomes}
    rows = []
    for o in mv.outcomes:
        cells = [
            html.Td(  # the odds sit under the outcome (keeps phones free of sideways scroll)
                [
                    html.Span(labels[o.key]),
                    html.Span(
                        f"at {o.odds}" if o.odds else "no price",
                        className="muted small odds-at",
                        title=f"Bookmaker prices {_range(o)}" if _range(o) else None,
                    ),
                ]
            ),
            html.Td(pct1(model_by_key[o.key].probability), className="num col-model"),
        ]
        if mine:
            cells.append(html.Td(pct1(o.probability), className="num strong"))
        cells += [
            html.Td(pct1(o.market_probability), className="num"),
            _signed_cell(o.edge, edge_text(o.edge), positive_edge),
            _signed_cell(o.ev, ev_text(o.ev) if o.odds else "EV unavailable", positive_ev),
        ]
        if mine:  # the model's EV stays alongside yours (as in the former value check)
            m = model_by_key[o.key]
            cells.append(
                _signed_cell(m.ev, ev_text(m.ev) if m.odds else "EV unavailable", positive_ev)
            )
        rows.append(html.Tr(cells))
    who = "Your" if mine else ""
    head = [html.Th("Outcome · odds"), html.Th("Model", className="num col-model")]
    if mine:
        head.append(html.Th("Yours", className="num", title="Your View probability"))
    head += [
        html.Th("Market", className="num"),
        html.Th(f"{who} edge".strip().capitalize(), className="num"),
        html.Th(f"{who} EV".strip(), className="num"),
    ]
    if mine:
        head.append(html.Th("Model EV", className="num", title="EV at the model probability"))
    basis = "your view" if mine else "the model"
    best = mv.best_ev()
    if best is not None:
        verdict = html.P(
            [
                f"Positive estimated EV based on {basis}: ",
                html.Strong(f"{labels[best.key]} {ev_text(best.ev)}",
                            className=f"out-{best.key}" if market == "1X2" else None),
                " at the consensus odds. This is potential value only if "
                f"{'your' if mine else 'the model'} probability is right; it is not a "
                "recommendation and not a guaranteed advantage.",
            ],
            className="small val-pos-text",
        )  # fmt: skip
    else:
        verdict = html.P("No positive estimated EV at these odds.", className="small")
    notes = [verdict]
    if not mine:
        notes.append(html.P("No adjustments yet: these are the model's figures. Your View "
                            "appears here once you adjust in Evaluate.",
                            className="muted small"))  # fmt: skip
    if not mv.complete:
        notes.append(html.P("Not every outcome is priced, so the market probability and edge "
                            "are unavailable. EV is shown only where a price exists.",
                            className="muted small"))  # fmt: skip
    dm = displayed_market(ov, market)
    src = (f"Consensus reference odds from {dm.consensus.sources} independent bookmaker "
           f"group{'s' if dm.consensus.sources != 1 else ''}.")  # fmt: skip
    ranges = [f"{labels[o.key]} {r_}" for o in mv.outcomes if (r_ := _range(o))]
    if ranges:
        src += " Individual bookmaker prices: " + "; ".join(ranges) + "."
    notes.append(html.P(src, className="muted small"))
    if dm.status == "stale":
        notes.append(html.P("Based on stale prices that may no longer be available.",
                            className="small stale-note"))  # fmt: skip
    elif dm.pre_change:
        notes.append(html.P("Based on prices observed before the fixture details last changed; "
                            "indicative only.", className="small stale-note"))  # fmt: skip
    notes.append(html.P("Differences show where the probabilities and the market disagree; "
                        "they are not betting advice and not proof that the market is wrong.",
                        className="muted small"))  # fmt: skip
    return [
        title,
        html.Div(
            html.Table(
                [html.Thead(html.Tr(head)), html.Tbody(rows)],
                className="grid compact value-table decide-table" + (" adjusted" if mine else ""),
            ),
            className="scroll-x",
        ),  # fmt: skip
        decide_help(),
        *notes,
        NO_SELECTION,
        links,
    ]


# ------------------------------------------- State B value check (CP9.7 Stage 2b)
def state_b_scenario(r: dict, state: dict | None) -> dict:
    """The State B scenario, from the Match Lab's own breakdown (rounding to 0.01, the
    manual adjustment and the 0-10 clipping), in the shape Lucy's analytics use
    (``football_tools.analytics.scenario_probabilities``): one definition of "unadjusted"
    (final estimated goals equal to the rounded starting goals for both teams) and the
    same probabilities."""
    from diski9.football_tools.analytics import scenario_probabilities

    sp = starting_point(r)
    base = baseline_rounded(r)
    b = breakdown(base, state or new_state())
    return scenario_probabilities(sp["probabilities"], base, {s: b[s]["final"] for s in SIDES})


def state_b_basis(sp: dict, dm) -> str:
    """Which attribution label applies: ``reproduced`` when the displayed consensus is
    exactly the one the fit used (its residual), otherwise ``current`` (the starting
    point against the market now, for example a historical starting point)."""
    if sp.get("freshness") == "historical" or dm is None or dm.consensus is None:
        return "current"
    cons = sp.get("consensus") or {}
    mv = compare(dm.market, sp["probabilities"], dm.consensus)
    same = all(o.market_probability is not None and cons.get(o.key) == o.market_probability
               for o in mv.outcomes)  # fmt: skip
    return "reproduced" if mv.outcomes and same else "current"


def state_b_rows(r: dict, market: str, ov: OddsView | None, state: dict | None) -> dict | None:
    """Lucy's State B market comparison (``analytics.market_rows``, P9-D4/R1) for the Match
    Lab's Your View, or None when the market has no displayable prices. The same function,
    probabilities and odds as Lucy: no second calculation."""
    from diski9.football_tools.analytics import ATTRIBUTION_LABEL, market_rows

    dm = displayed_market(ov, market)
    if dm is None:
        return None
    sc = state_b_scenario(r, state)
    label = ATTRIBUTION_LABEL[state_b_basis(starting_point(r), dm)]
    out = market_rows("B", MARKET_OF[market], dm, sc, label)
    kept = bool((state or {}).get(KEPT_KEY))
    if kept:
        # a preserved view is re-expressed against the new starting point, so its manual
        # adjustment absorbs the move in the starting point: the split by subtraction
        # cannot separate the two, so none is invented (the total difference is kept)
        out = {**out, "outcomes": [{**o, "attribution_pp": None} for o in out["outcomes"]]}
    return {**out, "unadjusted": sc["unadjusted"], "attribution_basis": label,
            "attribution_withheld": "preserved_view" if kept else None}  # fmt: skip


STATE_B_HELP = (("Starting point", "market_implied"), ("Market", "market_probability"),
                ("Odds", "reference_odds"), ("Difference", "probability_difference"),
                ("EV", "ev"))  # fmt: skip


def state_b_help() -> html.P:
    """The State B glossary popovers (no Model or Edge entry: there is no model here)."""
    kids: list = ["What these mean: "]
    for i, (label, key) in enumerate(STATE_B_HELP):
        kids += ([" · "] if i else []) + [education.term(label, key)]
    return html.P(kids, className="small decide-help")


def state_b_decide(r: dict, market: str, ov: OddsView | None, state: dict | None) -> list:
    """Decide for State B (CP9.7-A, P9-D4/R1): Your View against the market with no
    model column. Shown only when Your View changes the estimated goals; then Your View
    probability, the bookmakers' margin-adjusted probability, the difference in
    percentage points, Your View estimated EV at the consensus reference odds and Your
    View fair odds, with the subjective-assessment note (a preserved
    saved view also says so). The split of the difference stays in the analytics, not on
    the card (owner-approved simplification). The fitted-vs-actual comparison stays below."""
    sp = starting_point(r)
    state = state or new_state()
    labels = dict(MARKET_KEYS[market])
    title = html.Div(
        [html.H3("Your view against the market", className="ml-card-title"),
         html.Span(MARKET_TITLE[market], className="muted small")],
        className="ml-card-head",
    )  # fmt: skip
    links = html.P(
        ["Learn more in the Training Ground: ",
         learn_link("odds and probabilities", "tg-odds"), " · ",
         learn_link("edge and EV", "tg-probabilities")],
        className="muted small",
    )  # fmt: skip
    # the fit-quality note stays beside the estimated goals it describes (Identify), not on
    # this card, which does not show them (owner refinement, P9-CP97-2B-ACCEPT)
    rows = state_b_rows(r, market, ov, state)
    if rows is None or rows["status"] == "unavailable":
        unadjusted = state_b_scenario(r, state)["unadjusted"]
        return [title, html.P(
            STATE_B_UNADJUSTED_NOTE if unadjusted else "Market data unavailable: no "
            "difference, EV or fair odds for this market (no bookmaker prices to compare "
            "with).", className="muted small sb-withheld"),
            fitted_comparison(market, sp), NO_SELECTION, links]  # fmt: skip
    if rows["unadjusted"]:
        return [title, html.P(STATE_B_UNADJUSTED_NOTE, className="muted small sb-withheld"),
                fitted_comparison(market, sp), NO_SELECTION, links]  # fmt: skip
    body = []
    for o in rows["outcomes"]:
        c = o["adjusted"]
        odds = o.get("consensus_odds")
        body.append(html.Tr([
            html.Td([html.Span(labels[o["outcome"]]),
                     html.Span(f"at {odds}" if odds else "no price",
                               className="muted small odds-at")]),
            html.Td(pct1(c["probability"]), className="num strong"),
            html.Td(pct1(o["market_probability"]) if o["market_probability"] is not None
                    else "—", className="num"),
            _signed_cell(c["total_difference_pp"], c["total_difference_display"],
                         positive_edge),
            _signed_cell(c["ev"], c["ev_display"], positive_ev),
            html.Td(c["fair_odds_display"] or "—", className="num sb-fair"),
        ]))  # fmt: skip
    head = [
        html.Th("Outcome · odds"),
        html.Th("Yours", className="num", title="Your View probability"),
        html.Th("Market", className="num", title="Bookmakers' margin-adjusted probability"),
        html.Th(
            "Difference",
            className="num",
            title="Your View Probability Difference, in percentage points",
        ),
        html.Th(
            "Your EV",
            className="num",
            title="Your View Estimated EV at the consensus reference odds",
        ),
        html.Th("Fair odds", className="num", title="Your View fair odds (1 / probability)"),
    ]
    best = max((o for o in rows["outcomes"] if positive_ev(o["adjusted"]["ev"])),
               key=lambda o: o["adjusted"]["ev"], default=None)  # fmt: skip
    if best is not None:
        verdict = html.P(
            ["Positive estimated EV based on your view: ",
             # the semantic positive green of the table (no outcome identity colour)
             html.Strong(f"{labels[best['outcome']]} {best['adjusted']['ev_display']}"),
             " at the consensus odds. This holds only if your subjective assessment is "
             "right; it is not an independent edge, a recommendation or a guaranteed "
             "return."],
            className="small val-pos-text",
        )  # fmt: skip
    else:
        verdict = html.P("No positive estimated EV at these odds based on your view.",
                         className="small")  # fmt: skip
    notes = [verdict]
    if not rows["complete_outcome_set"]:
        notes.append(html.P("Not every outcome is priced, so the market probability and "
                            "difference are unavailable. EV is shown only where a price "
                            "exists.", className="muted small"))  # fmt: skip
    dm = displayed_market(ov, market)
    src = (f"Consensus reference odds from {dm.consensus.sources} independent bookmaker "
           f"group{'s' if dm.consensus.sources != 1 else ''}, not an offer from any single "
           "bookmaker.")  # fmt: skip
    notes.append(html.P(src, className="muted small"))
    if dm.status == "stale":
        notes.append(html.P("Based on stale prices that may no longer be available.",
                            className="small stale-note"))  # fmt: skip
    elif dm.pre_change:
        notes.append(html.P("Based on prices observed before the fixture details last changed; "
                            "indicative only.", className="small stale-note"))  # fmt: skip
    return [
        title,
        html.P(STATE_B_VALUE_NOTE, className="ml-note sb-note"),
        html.P(PRESERVED_VIEW_NOTE, className="small stale-note sb-preserved")
        if state.get(KEPT_KEY)
        else None,
        html.Div(
            html.Table(
                [html.Thead(html.Tr(head)), html.Tbody(body)],
                className="grid compact value-table decide-table sb-value adjusted",
            ),
            className="scroll-x",
        ),  # fmt: skip
        state_b_help(),
        *notes,
        fitted_comparison(market, sp),
        NO_SELECTION,
        links,
    ]


_MARKET_KEYS = {
    "1X2": (("home", "Home"), ("draw", "Draw"), ("away", "Away")),
    "BTTS": (("btts_yes", "BTTS Yes"), ("btts_no", "BTTS No")),
    "OU25": (("over", "Over 2.5"), ("under", "Under 2.5")),
}


def fitted_comparison(market: str, sp: dict) -> html.Div:
    """State B: the actual bookmaker consensus the fit used, beside the probabilities
    fitted through the market-implied estimated goals, as separate rows (CP1 §7).
    No edge or EV: the two come from the same prices."""
    cons, fit = sp.get("consensus") or {}, sp["probabilities"]
    keys = _MARKET_KEYS[market]
    used = all(k in cons for k, _ in keys)

    def row(label, cls, values):
        return html.Tr(
            [html.Th(label, scope="row", className=cls)]
            + [html.Td(pct1(v) if v is not None else "—", className="num") for v in values]
        )

    table = html.Table(
        [
            html.Thead(html.Tr([html.Th("")] + [html.Th(t, className="num") for _, t in keys])),
            html.Tbody(
                [
                    row(
                        "Bookmaker consensus (actual)",
                        "actual",
                        [cons.get(k) if used else None for k, _ in keys],
                    ),
                    row(f"{MARKET_SOURCE_LABEL} (fitted)", "fitted", [fit[k] for k, _ in keys]),
                ]
            ),
        ],
        className="grid compact lab-table fitted-cmp",
    )
    frozen = sp.get("context") == "frozen"
    return html.Div(
        [
            html.Div("Bookmaker consensus and fitted probabilities", className="lab-subhead"),
            table,
            html.P(
                (
                    "Frozen Weekly Challenge consensus. "
                    if frozen and not (sp.get("rolling"))
                    else ""
                )
                + (
                    "The fit did not use this market; the fitted row follows from the other "
                    "markets."
                    if not used
                    else "The two rows may differ because one pair of estimated goals cannot "
                    "match every bookmaker price exactly."
                ),
                className="muted small",
            ),
            html.P(NO_EDGE_NOTE, className="muted small no-edge"),
        ],
        className="fitted-compare",
    )


def bookmaker_card(
    r: dict,
    ov: OddsView | None,
    market: str,
    data: ScreenerData,
    league: str,
    state: dict | None = None,
) -> html.Section:
    """The bookmaker market reference (market-implied probabilities and consensus odds),
    shown in Decide below the comparison."""
    c = r.get("_context") or {}
    frozen_at = c.get("frozen_at") if c.get("kind") == "round" else None
    card = _market_card(ov, MARKET_OF[market], data, league, frozen_at=frozen_at)
    head = card.children[0]
    head.children.append(html.Div(role_tag("Market", "market"), className="card-tag"))
    return card


def context_line(r: dict, data, ov=None, market: str | None = None) -> html.Div | None:
    """Which analytical context is shown, with its own stored times (Phase 8 CP3A-4):
    the Weekly Challenge snapshot (round and frozen time) or the latest available data
    (the model's calculation time and, where available, when the market's bookmaker
    prices were observed). Never called live or real-time."""
    c = r.get("_context") or {}
    note = lambda text: html.P(text, className="muted small lab-context-note")  # noqa: E731
    if c.get("kind") == "round" and c.get("rolling"):
        # R4-C: the latest published competitive prices (no round code, nothing frozen)
        parts = [html.Span("Weekly Challenge", className="ctx-tag frozen"),
                 html.Span(f"Prices updated: {data.local(c.get('frozen_at'))} {data.tz_label}",
                           className="muted small")]  # fmt: skip
        return html.Div(
            [
                html.Div(parts, className="lab-context-line"),
                note(
                    "The latest published Weekly Challenge prices and estimates, the same for "
                    "every participant. They update during the weekend; your saved Your View "
                    "estimate is kept when they do."
                ),  # fmt: skip
            ],
            className="lab-context",
        )
    if c.get("kind") == "round":
        parts = [html.Span("Weekly Challenge snapshot", className="ctx-tag frozen")]
        if c.get("round"):
            parts.append(html.Span(f"Round {c['round']}", className="muted small"))
        parts.append(html.Span(f"Frozen: {data.local(c.get('frozen_at'))} {data.tz_label}",
                               className="muted small"))  # fmt: skip
        return html.Div(
            [
                html.Div(parts, className="lab-context-line"),
                note(
                    "All participants use these frozen odds and estimates. Current market "
                    "prices and model estimates may differ from these frozen values."
                ),  # fmt: skip
            ],
            className="lab-context",
        )
    if c.get("kind") == "live":
        parts = [html.Span("Latest available data", className="ctx-tag latest")]
        when = c.get("updated_at")
        if when:
            parts.append(html.Span(f"Model calculated: {data.local(when)} {data.tz_label}",
                                   className="muted small"))  # fmt: skip
        seen = _observed(ov, market)
        parts.append(html.Span(
            f"Odds observed: {data.local(seen)} {data.tz_label}" if seen
            else "No current bookmaker prices", className="muted small"))  # fmt: skip
        return html.Div(
            [
                html.Div(parts, className="lab-context-line"),
                note(
                    "Research only: this analysis does not affect the Weekly Challenge or "
                    "your portfolio."
                ),  # fmt: skip
            ],
            className="lab-context",
        )
    return None


def _observed(ov, market):
    """When Diski 9 last observed the displayed bookmaker prices, or None.

    CP9.6 Stage 1 (owner-approved D2): this is the consensus's ``latest_observation``,
    the same time the Probabilities and Odds card shows as "seen by Diski 9". It was the
    displayed market's ``snapshot_at``, which for current prices is when the page's data
    snapshot was loaded (effectively the page time), not when the odds were seen. The
    provider's own update time stays separate (``provider_updated_at``, shown on the
    card); freshness rules are unchanged."""
    try:
        dm = ov.markets[MARKET_OF[market]]
    except (AttributeError, KeyError, TypeError):
        return None
    if dm is None or dm.consensus is None:
        return None
    return getattr(dm.consensus, "latest_observation", None)


def statistics_note(r: dict, data) -> str:
    """The footnote's time basis (CP3A-4): in the frozen context the estimates are the
    snapshot's, not calculated at the latest data's cut-off; the form, head-to-head and
    league context still use the latest results."""
    cutoff = f"{data.local(r['cutoff'])} {data.tz_label}"
    if (r.get("_context") or {}).get("rolling"):
        return (
            f"Estimated goals and probabilities are the latest published Weekly Challenge "
            f"values. Form, head-to-head and league positions use results before {cutoff}."
        )
    if (r.get("_context") or {}).get("kind") == "round":
        return (
            f"Estimated goals and probabilities are the frozen Weekly Challenge values. "
            f"Form, head-to-head and league positions use results before {cutoff}."
        )
    return f"Statistics use only results before {cutoff}. Goal Model {gm.GOAL_MODEL_VERSION}."


# ----------------------------------------------------------------- summary and tabs
def _summary_item(label: str, value, cls: str = "") -> html.Div:
    return html.Div([html.Div(label, className="sum-k"), html.Div(value, className="sum-v")],
                    className=f"sum-item {cls}".strip())  # fmt: skip


def summary_content(r: dict, market: str, state: dict | None) -> list:
    """The persistent match summary above the tabs: the starting estimated goals, Your
    View (only once adjusted) and the selected market's probabilities, labelled as the
    model's (or market-implied) or Your View's so it is always clear which are shown."""
    sp = starting_point(r)
    if sp is None:
        return [_summary_item("Estimated goals", "Not available"),
                html.Div("No statistical estimate for this match.",
                         className="sum-note muted small")]  # fmt: skip
    src = "Market-implied" if sp["source"] == "market" else "Model"
    base = baseline_rounded(r)
    est = user_estimates(r, state or new_state())
    mine = adjusted_probabilities(est)
    probs = mine or sp["probabilities"]
    items = [_summary_item(f"{src} estimated goals",
                           f"{goals2(base['home'])} – {goals2(base['away'])}")]  # fmt: skip
    if est:
        items.append(_summary_item("Your View estimated goals",
                                   f"{goals2(est['home'])} – {goals2(est['away'])}",
                                   "sum-you"))  # fmt: skip
    who = "Your View" if mine else src
    items.append(
        _summary_item(
            f"{who} probabilities · {MARKET_TITLE[market]}",
            html.Span(
                [
                    html.Span(
                        [html.Span(label, className="sum-pl"), f" {pct1(probs[key])}"],
                        className="sum-p",
                    )
                    for key, label in MARKET_KEYS[market]
                ]
            ),
            "sum-probs sum-you" if mine else "sum-probs",
        )  # fmt: skip
    )
    items.append(
        html.Span(
            "Adjusted by you" if mine else "No adjustments",
            className="pill accent sum-badge" if mine else "sum-badge muted small",
        )
    )
    return items


def tab_bar(tab: str) -> html.Nav:
    """Identify · Investigate · Evaluate · Decide: a secondary Match Lab navigation bar
    with free navigation, not a wizard. The buttons switch panels in the browser (all
    panels are rendered, so every input keeps its value and every callback keeps
    working)."""
    return html.Nav(
        [
            html.Div(stages.NAV_TITLE, id="lab-nav-title", className="lab-nav-title"),
            html.Div(
                [
                    html.Button(
                        [
                            html.Span(icon(stages.ICONS[key]), className="tab-icon"),
                            html.B(name, className="tab-name"),
                            html.Small(meaning, className="tab-sub"),
                        ],
                        id={"type": "lab-tab", "t": key},
                        n_clicks=0,
                        type="button",
                        role="tab",
                        title=f"{i}. {name}: {meaning}",
                        className=f"lab-tab t-{key}",
                        **{
                            "aria-selected": "true" if key == tab else "false",
                            "aria-controls": f"lab-p-{key}",
                        },
                    )  # fmt: skip
                    for i, (key, name, meaning) in enumerate(stages.STAGES, 1)
                ],
                role="tablist",
                className="lab-tabs",
                **{"aria-labelledby": "lab-nav-title"},
            ),
        ],
        className="lab-nav",
        **{"aria-label": "Match analysis stages"},
    )


# ----------------------------------------------------------------- panel
def render_detail(
    r: dict | None,
    ov: OddsView | None,
    official: dict,
    market: str,
    data: ScreenerData,
    adj: dict | None = None,
    notice: str | None = None,
    tab: str = stages.DEFAULT,
    identify_extra: Any = None,
    investigate_extra: Any = None,
) -> Any:
    """``adj`` is the fixture's user state from the browser store (or None);
    ``notice`` explains earlier adjustments that no longer apply; ``tab`` is the stage
    shown first; ``identify_extra`` is the Power & Tempo card (CP9.6-B).

    Layout (CP9.6-B/C restructure): header, the persistent summary and the four stage
    tabs, the four stage panels, then the bookmaker market reference (shown with
    Decide). Children: [header, sticky summary + tabs, panels, reference]."""
    if r is None:
        return html.Div("Select a fixture to open The Match Lab.", className="empty")
    f = r["fixture"]
    tab = stages.valid(tab)
    league = LEAGUE_SHORT.get(f["competition_id"], f["competition"])
    available = starting_point(r) is not None
    state = normalise_state(adj, baseline_rounded(r) if available else None)
    if not available:
        state = new_state() | {"cats": state["cats"]}  # notes kept, no adjustments
        for k in CATEGORY_KEYS:
            state["cats"][k]["home"] = state["cats"][k]["away"] = 0.0
    _, compare = lab_outputs(r, market, ov, state)
    panels = {
        stages.IDENTIFY: [
            html.Section(baseline_section(r, market), className="ml-card ml-model card lab"),
            identify_extra,
            html.P(statistics_note(r, data), className="muted small"),
        ],
        # CP9.6-D: "Ask Lucy" (owner only) leads the Investigate stage
        stages.INVESTIGATE: [
            investigate_extra,
            *investigate_panel(r, market, official, streaks_for(data, r)),
        ],
        stages.EVALUATE: evaluate_panel(r, market, ov, state),
        stages.DECIDE: [html.Div(compare, id="lab-compare", className="ml-card decide-card")],
    }
    return html.Div(
        [
            html.Div(
                [
                    html.H2(f"{f['home']} v {f['away']}"),
                    html.Div(
                        f"{league} · {data.local(f['kickoff'])} {data.tz_label} · "
                        f"{MARKET_TITLE[market]}",
                        className="muted match-meta",
                    ),
                    context_line(r, data, ov, market),
                    html.P(notice, className="lab-message adj-reset", role="status")
                    if notice
                    else None,
                ],
                className="detail-header",
            ),
            html.Div(
                [
                    html.Div(
                        summary_content(r, market, state),
                        id="lab-summary",
                        className="lab-summary",
                        **{"aria-live": "polite"},
                    ),  # fmt: skip
                    tab_bar(tab),
                ],
                className="lab-sticky",
            ),
            html.Div(
                [
                    html.Section(
                        panels[key],
                        id=f"lab-p-{key}",
                        role="tabpanel",
                        className=f"lab-panel p-{key}",
                        **{"aria-label": f"{name}: {meaning}"},
                    )  # fmt: skip
                    for key, name, meaning in stages.STAGES
                ],
                className="lab-panels",
            ),
            bookmaker_card(r, ov, market, data, league),
        ],
        className="detail",
    )
