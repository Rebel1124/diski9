"""The trusted tool registry (CP9.6-D; plan §5.3).

Built on the server for each turn from the match in context. The model sees only the
tools offered here, each with a strict JSON schema; it can never widen its permissions:

* match-scoped tools (ratings, fixture facts, standings, head-to-head) are pinned to the
  match in context - the model cannot point them at another fixture;
* the ratings tool follows the research state: State A numeric ``team_ratings``; State B
  the same with the statistical-context note (supplied by the ratings service itself);
  State C ``team_ratings_qualitative`` (words only), registered under the same name; no
  research context, no ratings tool at all;
* every tool is read-only and local (football store): no AI charge, no API-Football
  request, no write path.

Arguments are validated against the schema before a tool runs; anything unexpected is
refused, not coerced.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from diski9.football_tools import envelope as env
from diski9.football_tools import (
    fixture_facts,
    head_to_head,
    resolve_fixture,
    resolve_team,
    standings,
    store_coverage,
    team_matches,
)
from diski9.football_tools.form_tool import recent_form
from diski9.football_tools.ratings_discussion import conversation_view
from diski9.football_tools.ratings_tool import team_ratings, team_ratings_qualitative

from .context import MatchContext

# a short, human note per tool for the "checked ..." line under a reply
CHECKED = {
    "team_ratings": "team ratings",
    "fixture_facts": "fixture facts",
    "standings": "the league table",
    "head_to_head": "head-to-head",
    "team_matches": "recent matches",
    "recent_form": "recent form",
    "resolve_fixture": "the fixture list",
    "resolve_team": "the team list",
    "store_coverage": "data coverage",
    "research_findings": "your research",
    "challenge_overview": "the Weekly Challenge",
    "my_selections": "your selections",
    "my_portfolio_review": "your portfolio",
    "portfolio_snapshot": "your portfolio",
    "portfolio_what_if": "a hypothetical comparison",
    "my_your_view": "your Your View",
    "selection_value": "the price and value",
    "draft_challenge": "your point",
    "explore_scenario": "your scenario",
    "propose_your_view": "a Your View proposal",
    "fact_check": "an outside source",
    "earlier_discussion": "your earlier conversation",
}


PORTFOLIO_SNAPSHOT_DESCRIPTION = (
    "A read-only snapshot of the owner's saved Weekly Challenge portfolio (current round by "
    "default): the saved draft against the current edition and any confirmed submission "
    "(frozen), one row per position, the configuration and the engine's figures per "
    "perspective (market; Diski 9 when all nine have one; Your View with its composition) "
    "with both headline figures, selection-level probabilities, reference odds, "
    "differences, estimated EV and research coverage. part: overview (start here), "
    "draft_detail or submission_detail (every figure of one portfolio). It changes nothing "
    "and starts no research."
)


# CP9.8 K3: the valid market/outcome pairs (the Weekly Challenge's markets, as in
# ``challenge.settle.MARKETS``), named in the schema so the model never guesses a spelling
SELECTION_PAIRS = {
    "1X2": ("HOME", "DRAW", "AWAY"),
    "BTTS": ("BTTS_YES", "BTTS_NO"),
    "OU25": ("OVER_2_5", "UNDER_2_5"),
}
SELECTION_PAIRS_TEXT = "; ".join(f"{m}: {', '.join(o)}" for m, o in SELECTION_PAIRS.items())
SELECTION_VALUE_DESCRIPTION = (
    "Read-only value of one round match's outcomes (current edition): reference odds and "
    "the market, Diski 9 and Your View probability, fair odds and EV. For all outcomes of "
    "the match give neither market nor outcome; for one selection give both, as a valid "
    f"pair ({SELECTION_PAIRS_TEXT}); quoted_odds: the owner's quoted decimal price for it. "
    "Unpriced outcomes still get fair odds and EV at quoted_odds (reference_status says "
    "why). lucy_perspective: true only if asked how it looks on your assessment."
)


# D-6 (CP9.7 current assessment): Lucy's own price perspective, only on request
LUCY_PRICE_KEYS = {"HOME": "home", "DRAW": "draw", "AWAY": "away", "BTTS_YES": "btts_yes",
                   "BTTS_NO": "btts_no", "OVER_2_5": "over", "UNDER_2_5": "under"}  # fmt: skip
LUCY_PRICE_NOTE = (
    "lucy_perspective is Lucy's CURRENT assessment (basis named), from her research's own "
    "starting point, which can differ from the round's edition. It is never an unaccepted "
    "or conditional reassessment and never a portfolio basis; say which probability you "
    "use."
)


def with_lucy_perspective(result: dict, view: dict | None) -> dict:
    """Add Lucy's current-assessment probability, fair odds and estimated EV (at the
    reference price and at a quoted price) to a ``selection_value`` result - or say why
    it can't be given. Deterministic: the probabilities are the assessment's own
    (``calculation.preview`` of the accepted values), nothing is recalculated here."""
    from diski9.odds.value import expected_value
    from diski9.owner_tools import portfolio

    if result.get("status") != "ok" or not isinstance(result.get("data"), dict):
        return result
    a = (view or {}).get("assessment") or {}
    probs = (a.get("probabilities") or {}).get("research") if (
        view and view.get("available") and view.get("state") in ("A", "B")) else None  # fmt: skip
    data = dict(result["data"])
    if not probs:
        data["lucy_perspective"] = {"available": False, "reason": "no_numerical_research"}
        return {**result, "data": data}
    basis = ("Lucy's current assessment (her research with the owner's accepted "
             "reassessments)" if a.get("kind") == "accepted" else
             "Lucy's current assessment (her " + ("approved revision" if view.get("source")
                                                  == "revision" else "original research")
             + ")")  # fmt: skip

    def persp(pick: str, ref=None, quote=None):
        _, _, outcome = pick.partition(" ")
        k = LUCY_PRICE_KEYS.get(outcome)
        if k is None or probs.get(k) is None:
            return {"available": False, "reason": "outcome_not_in_assessment"}
        pr = float(probs[k])
        out = {"probability": pr, "fair_odds": portfolio.fair_odds(pr)}
        if ref is not None:
            ev = expected_value(pr, float(ref))
            out |= {"estimated_ev": ev, "ev_direction": portfolio._ev_direction(ev)}
        if quote is not None:
            ev = expected_value(pr, float(quote))
            out |= {"estimated_ev_at_quote": ev,
                    "ev_direction_at_quote": portfolio._ev_direction(ev)}  # fmt: skip
        return out

    if isinstance(data.get("outcomes"), list):
        data["outcomes"] = [
            {**row, "lucy_perspective": persp(row.get("pick", ""), row.get("reference_odds"),
                                              (row.get("quoted") or {}).get("odds"))}
            for row in data["outcomes"]
        ]  # fmt: skip
    elif data.get("pick"):
        data["lucy_perspective"] = persp(data["pick"], None, data.get("quoted_odds"))
    data["lucy_perspective_basis"] = basis
    return {**result, "data": data, "notes": [*(result.get("notes") or []), LUCY_PRICE_NOTE]}


PORTFOLIO_PARTS = ("overview", "draft_detail", "submission_detail")


PORTFOLIO_WHAT_IF_DESCRIPTION = (
    "A temporary, read-only comparison: the owner's saved draft (current edition) or "
    "confirmed submission (its own frozen edition) with one or two named replacements "
    "applied together, against the unchanged portfolio, on ONE basis (market, model = "
    "Diski 9, or your_view). Call it directly: no snapshot or lookup is needed first. "
    'replaced_N: the replaced pick\'s team or match as the owner said it ("Amazulu"), or '
    'a snapshot row key. fixture_id_N: the alternative\'s teams ("Brighton v Ipswich") or '
    "match id, found in the compared edition only; null for another pick on the replaced "
    "match. Several or no matching matches come back with candidates: ask, never guess. "
    "Leave the second replacement's four fields null for one change. snapshot_fingerprint: "
    "the one you discussed, or null."
)


def _what_if_schema() -> dict:
    from diski9.owner_tools.what_if import MARKETS, OUTCOMES

    key = {"type": "string", "maxLength": 64}  # a row key or the pick's team (Stage 4F)
    return _schema({
        "round_code": {"type": ["string", "null"], "maxLength": 64},
        "portfolio": {"type": "string", "enum": ["draft", "submission"]},
        "basis": {"type": "string", "enum": ["market", "model", "your_view"]},
        "replaced_1": key,
        "fixture_id_1": {"type": ["integer", "string", "null"], "minimum": 1, "maxLength": 64},
        "market_1": {"type": "string", "enum": list(MARKETS)},
        "outcome_1": {"type": "string", "enum": list(OUTCOMES)},
        "replaced_2": key | {"type": ["string", "null"]},
        "fixture_id_2": {"type": ["integer", "string", "null"], "minimum": 1, "maxLength": 64},
        "market_2": {"type": ["string", "null"], "enum": [*MARKETS, None]},
        "outcome_2": {"type": ["string", "null"], "enum": [*OUTCOMES, None]},
        "snapshot_fingerprint": {"type": ["string", "null"], "maxLength": 64},
    })  # fmt: skip


def _what_if_runner(owner_tools) -> Callable[[dict], dict]:
    """One turn's ``portfolio_what_if``: at most ``MAX_CALLS_PER_TURN`` scenario calls per
    reply (addendum D.5; the per-turn pattern of ``fact_tool``) - the registry is built for
    each turn, so the count is the turn's. A further call is refused before anything is
    read; repeated calls cannot chain or widen a scenario (each starts from the saved
    portfolio)."""
    from diski9.owner_tools import what_if as wi

    calls = [0]

    def run(a: dict) -> dict:
        calls[0] += 1
        if calls[0] > wi.MAX_CALLS_PER_TURN:
            return {
                "status": "refused",
                "reason": "scenario_limit",
                "message": "At most two hypothetical comparisons per reply. Answer with "
                "the comparisons already made; the owner can ask for another one next.",
            }
        second = (a["replaced_2"], a["fixture_id_2"], a["market_2"], a["outcome_2"])
        # fixture_id null = the replaced selection's own match (Stage 4C, R-4C-5)
        named = (second[0], second[2], second[3])
        if (any(v is None for v in named) and any(v is not None for v in named)) or (
                second[0] is None and second[1] is not None):  # fmt: skip
            return {
                "status": "refused",
                "reason": "invalid_arguments",
                "message": "the second replacement needs the replaced selection, a market and "
                "an outcome, or nothing at all.",
            }
        reps = [(a["replaced_1"], a["fixture_id_1"], a["market_1"], a["outcome_1"])]
        if second[0] is not None:
            reps.append(second)
        res = owner_tools.portfolio_what_if(
            a["round_code"],
            portfolio_kind=a["portfolio"],
            basis=a["basis"],
            replacements=reps,
            based_on=a["snapshot_fingerprint"],
        )
        out = res.model_view()
        if out.get("status") == env.OK and isinstance(out.get("data"), dict):
            out["data"] = wi.model_view(out["data"])
        return out

    return run  # fmt: skip


def _portfolio_view(result: env.ToolResult, part: str) -> dict:
    """The snapshot as the conversation receives it: the same read-only result, projected
    to one part so it fits the turn engine's per-result budget whole (CP9.7 Stage 3a)."""
    from diski9.owner_tools.portfolio import model_view

    out = result.model_view()
    if out.get("status") == env.OK and isinstance(out.get("data"), dict):
        out["data"] = model_view(out["data"], part)
    return out


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict
    run: Callable[[dict], dict]  # validated arguments -> model view (dict)

    def describe(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def _schema(props: dict) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(props),
        "properties": props,
    }


_INT = {"type": "integer"}
_STR = {"type": "string"}


def _array_ok(sch: dict, v: list) -> bool:
    """A strict array of strings: every item a string from the item enum (when given),
    within ``maxItems`` (20 by default) and without repeats."""
    item = sch.get("items") or {}
    if item.get("type") != "string" or len(v) > sch.get("maxItems", 20):
        return False
    if any(not isinstance(x, str) or len(x) > item.get("maxLength", 120) for x in v):
        return False
    if "enum" in item and any(x not in item["enum"] for x in v):
        return False
    return len(set(v)) == len(v)


def _validate(spec: ToolSpec, args) -> dict:
    """Strict check: an object with exactly the schema's keys and the declared types."""
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    props = spec.parameters["properties"]
    if set(args) != set(props):
        raise ValueError("unexpected or missing arguments")
    for k, sch in props.items():
        v, t = args[k], sch.get("type")
        types = t if isinstance(t, list) else [t]
        ok = any(
            (tt == "integer" and isinstance(v, int) and not isinstance(v, bool))
            or (tt == "string" and isinstance(v, str))
            or (tt == "null" and v is None)
            or (tt == "boolean" and isinstance(v, bool))  # Stage 4C: retry_requested
            # CP9.7 Stage 2d correction: arrays of strings (``propose_your_view.areas``),
            # each item checked against the item enum, no repeats, within maxItems
            or (tt == "array" and isinstance(v, list) and _array_ok(sch, v))
            for tt in types
        )
        if not ok or ("enum" in sch and v not in sch["enum"]):
            raise ValueError(f"invalid value for {k}")
        if isinstance(v, int) and not isinstance(v, bool):
            lo, hi = sch.get("minimum"), sch.get("maximum")
            if (lo is not None and v < lo) or (hi is not None and v > hi):
                raise ValueError(f"{k} out of range")
        if isinstance(v, str) and len(v) > sch.get("maxLength", 120):
            raise ValueError(f"{k} too long")
    return args


def _view(result: env.ToolResult) -> dict:
    return result.model_view()


class Registry:
    """The tools of one turn. ``call(name, args)`` returns the model-facing result."""

    def __init__(self, specs: list[ToolSpec], context: MatchContext | None):
        self.specs = {s.name: s for s in specs}
        self.context = context

    def describe(self) -> list[dict]:
        return [s.describe() for s in self.specs.values()]

    @property
    def names(self) -> list[str]:
        return list(self.specs)

    def call(self, name: str, args) -> dict:
        spec = self.specs.get(name)
        if spec is None:  # the model asked for a tool it was not given
            return {
                "status": "refused",
                "reason": "tool_not_available",
                "message": "That tool is not available for this conversation.",
            }
        try:
            clean = _validate(spec, args)
        except ValueError as exc:
            return {"status": "refused", "reason": "invalid_arguments", "message": str(exc)}
        try:
            return spec.run(clean)
        except Exception:  # noqa: BLE001 - a tool failure never ends the conversation
            return {
                "status": "unavailable",
                "reason": "tool_error",
                "message": "The data could not be read just now.",
            }


def _research_view(view: dict | None, numbers: bool) -> dict:
    """The owner's research for the match in context, as the model sees it: the
    football-first findings; numbers only where the research state permits them."""
    if not view:
        return {"status": "unavailable", "reason": "no_research", "wording": WORDING,
                "message": "No research has been run for this match yet. The owner can "
                "start it with Analyse Match (a paid investigation needs their "
                "confirmation)."}  # fmt: skip
    if not view.get("available"):
        return {"status": "unavailable", "reason": view.get("reason", "unavailable")}
    from .research import anchor_label

    def when(v):
        return v.isoformat() if hasattr(v, "isoformat") else v

    from diski9.match_research import effect_history as eh

    pending = [r for r in view.get("revisions", []) if not r.get("decision")]
    d = view.get("discussion") or None
    # refinement F (Stage 3): only validated research reaches the conversation. Recovery
    # markers are removed (display copies; the sealed text is unchanged), areas where a
    # sentence was withdrawn are flagged, and excluded evidence never appears (the sealed
    # proposal no longer lists it)
    from . import recovery_view

    rec = view.get("recovery") or {}
    partly = set(rec.get("partly_withdrawn") or ())

    def clean(t):
        return recovery_view.clean(t)[0] if t else t

    out = {
        "status": "ok",
        "wording": WORDING,
        # the explicit anchor: the same research the findings panel and the Match
        # Reference show (original sealed research, or the latest approved revision)
        "based_on": {"research": anchor_label(view), "run": view.get("run_id"),
                     "revision": (view.get("anchor") or {}).get("seq"),
                     "sealed_at": when(view.get("sealed_at"))},  # fmt: skip
        "provenance": "approved revision" if view.get("source") == "revision"
        else "original sealed research",
        "summary": clean(view.get("summary")),
        "evidence_newest_published_at": when(view.get("evidence_newest_at")),
        "factors": [
            {k: f[k] for k in ("area", "side", "mechanism", "direction")}
            | {"category": f.get("category")}
            | {"why": clean(f.get("rationale"))}
            | ({"partly_withdrawn": True} if f.get("category") in partly else {})
            | ({"value": f["value"]} if numbers else {})
            | {"evidence": [{"claim": e.get("claim"), "publisher": e.get("publisher"),
                             "published_at": e.get("published_at")}
                            for e in f.get("evidence", [])]}  # fmt: skip
            for f in view.get("factors", [])
        ],
        "nothing_material_in": view.get("nothing_material"),
        "what_could_change_it": {
            "uncertainty": view.get("uncertainty"),
            "pending_revisions": pending,
            "conditional_scenarios": len((d or {}).get("conditional") or []),
        },
        "owner_agreed": view.get("agreed", False),
        **({"research_instructions": "This research was prepared under your earlier research "
            "instructions. It is valid sealed research to discuss and challenge as it stands, "
            "but it can't be reused as a fresh investigation. If the owner wants new "
            "research, only they can start it from the research panel (a separate paid "
            "investigation); never suggest that discussing this research needs it."}
           if view.get("research_instructions") == "earlier" else {}),
        **({"validation": "An automatic check excluded some evidence from this research and "
            "withdrew the reasoning that relied on it. Only what is listed here is validated "
            "research: never cite withdrawn reasoning or excluded evidence, and where a factor "
            "is partly_withdrawn, say its remaining reasoning was partly withdrawn rather than "
            "presenting it as fully supported."} if rec else {}),
        "note": "Your current assessment is your analytical position; nothing in it has "
        "been applied to Your View, "
        "selections or portfolios, and only the owner can accept a reassessment. If the "
        "owner disagrees with a finding, discuss it with them here; when "
        "they make a concrete point they want reconsidered, offer a formal reassessment "
        "with draft_challenge (it starts automatically after your reply, as a separate paid "
        "check; there is no card to confirm).",
    }  # fmt: skip
    if d:
        out["discussion"] = {
            "rounds": len(d.get("rounds") or []),
            "last_outcome": next(
                (
                    r.get("outcome")
                    for r in reversed(d.get("rounds") or [])
                    if r.get("who") == "lucy"
                ),
                None,
            ),  # fmt: skip
            "changes_in_discussion": [
                {k: a.get(k) for k in ("category", "side", "relation", "conditional")}
                | ({"value": a.get("value")} if numbers else {})
                for a in d.get("active") or []
            ],
            "conditional_scenarios": [
                {"only_if": cs.get("texts") or cs.get("conditions")}
                | ({"estimated_goals": cs.get("finals")} if numbers else {})
                for cs in d.get("conditional") or []
            ],
            # K-9 (CP9.7 Stage 2a): the earlier rounds on each discussed effect
            "effects": [
                eh.summary_for_model(h, numbers=numbers) for h in d.get("effects") or []
            ],  # fmt: skip
            "note": "Discussion changes are not research and are not applied anywhere; "
            "conditional scenarios apply only if their conditions hold. effects lists the "
            "earlier rounds on each point discussed: from about the third round on one "
            "point, aim for a natural resolution (never a limit). A settled point is "
            "reopened only by new evidence or a genuinely new consideration.",
        }
    # Option B: Lucy's ONE current assessment - the research (anchor) plus every
    # reassessment the owner accepted. Its figures are the ones every surface shows by
    # default; the original research and an unaccepted reassessment are named separately.
    a = view.get("assessment") or {}
    accepted = a.get("kind") == "accepted"
    out["lucy_assessment"] = {
        "basis": "original research with accepted reassessments" if accepted
        and view.get("source") != "revision" else (
            "approved revision with accepted reassessments" if accepted else
            "approved revision" if view.get("source") == "revision" else "original research"),
        "note": "This is Lucy's current assessment. Use it unless the owner asks about the "
        "original research or a reassessment they haven't accepted; then say which you use. "
        "A reassessment the owner hasn't accepted, or a conditional scenario, is never her "
        "current assessment.",
    }  # fmt: skip
    if accepted and (d or {}).get("anchor_values") is not None:
        from . import current

        out["lucy_assessment"]["accepted_changes"] = [
            {k: c[k] for k in ("category", "side")}
            | ({"original": c["before"], "now": c["after"]} if numbers else {})
            for c in current.scope(d["anchor_values"], a.get("values"))
        ]  # fmt: skip
    if view.get("earlier_acceptances"):
        out["lucy_assessment"]["earlier_accepted_reassessments"] = (
            "Accepted on research since replaced: in history, not part of your current "
            "assessment.")  # fmt: skip
    finals = a.get("finals") or view.get("finals")
    if numbers and finals:
        out["estimated_goals"] = {
            side: {"before": f["baseline"], "after": f["final"]} for side, f in finals.items()
        }
        probs = a.get("probabilities") or view.get("probabilities")
        if probs:
            out["probabilities_1x2"] = probs
        if accepted and view.get("finals"):
            out["original_research"] = {
                "estimated_goals": {s: f["final"] for s, f in view["finals"].items()},
                "probabilities_1x2": view.get("probabilities"),
            }  # fmt: skip
    un = view.get("unaccepted") or {}
    if un.get("scope"):
        out["latest_reassessment_not_accepted"] = {
            "changes": [{k: c[k] for k in ("category", "side")}
                        | ({"before": c["before"], "after": c["after"]} if numbers else {})
                        for c in un["scope"]],
            **({"estimated_goals": {s: f["final"] for s, f in (un.get("finals") or {}).items()},
                "probabilities_1x2": un.get("probabilities")} if numbers else {}),
            "note": "Not Lucy's current assessment until the owner accepts it (the card "
            "under your reply or the Research panel).",
        }  # fmt: skip
    return out


# CP9.7 owner correction 2: Lucy's wording for Diski 9 figures. Carried in the data she
# reads in every match conversation (research_findings), not in the per-call instructions,
# so the turn reservation is unchanged; her approved instructions are untouched.
WORDING = (
    'Say goals ("+0.05 goals"), not xG, for Diski 9 estimates and adjustments; xG '
    "is only for actual expected-goals statistics."
)
STORED_MARKET_HINT = (
    "This match's stored market figures (as the Match Reference shows them, with their "
    "age) are in research_findings under stored_market; they are not a round price."
)


def _with_market(out: dict, market, fixture_id: int) -> dict:
    """CP9.7 owner correction 1: the Match Reference's stored market figures for the
    match in context, whether or not it is in a Weekly Challenge round (read-only; only
    where numbers are permitted). Carried by research_findings, so no new tool schema is
    sent on every call (turn capacity)."""
    if market is None:
        return out
    return {**out, "stored_market": _stored_market(market, fixture_id)}


def _stored_market(market, fixture_id: int) -> dict:
    try:
        return market(int(fixture_id))
    except Exception:  # noqa: BLE001 - informative only: say so, never guess
        return {"status": "unavailable", "reason": "market_reference_unavailable",
                "message": "The stored market figures can't be read right now."}  # fmt: skip


def _selection_value(owner_tools, research, a: dict) -> dict:
    m, o = a.get("market"), a.get("outcome")
    if m is not None and o is not None and o not in SELECTION_PAIRS.get(m, ()):
        # CP9.8 K3: a mismatched pair is refused with the valid pairs (no call wasted)
        return {
            "status": "refused",
            "reason": "invalid_arguments",
            "message": f"{o} is not an outcome of {m}. Valid pairs: {SELECTION_PAIRS_TEXT}.",
        }
    out = _view(owner_tools.selection_value(a["fixture_id"], a["market"], a["outcome"],
                                            a["quoted_odds"], a["round_code"]))  # fmt: skip
    if any(w in str(out) for w in ("not_in_edition", "fixture_not_in_round")):
        out = {**out, "stored_market": STORED_MARKET_HINT}  # never a substitute price
    if not a.get("lucy_perspective"):
        return out
    try:
        view = research(int(a["fixture_id"])) if research is not None else None
    except Exception:  # noqa: BLE001 - no research view: say so, never guess
        view = None
    return with_lucy_perspective(out, view)


def build_registry(
    store,
    context: MatchContext | None,
    *,
    research: Callable[[int], dict | None] | None = None,
    owner_tools=None,
    drafts: Callable[[int, bool, dict], dict] | None = None,
    scenarios: Callable[[int, dict], dict] | None = None,
    fact_check: Callable[[dict], dict] | None = None,
    your_view: Callable[[int, dict], dict] | None = None,
    market: Callable[[int], dict] | None = None,
    recall: Callable[[dict], dict] | None = None,
) -> Registry:
    """The tools the model may use for this turn, decided by the server.

    ``research`` (CP9.6-E): the owner's research view for a fixture, supplied by the
    trusted service; offered only with a match in context and pinned to it.
    ``owner_tools``: the read-only Challenge-data tools (``owner_tools.OwnerTools``),
    constructed by the server for the authenticated owner where the competition
    database is available; absent otherwise."""
    ctx_id = context.fixture_id if context else None
    specs = [
        ToolSpec(
            "resolve_fixture",
            "Find one upcoming fixture from a natural reference such as 'Brookvale v "
            "Ashford' or 'this match'. Returns candidates when ambiguous.",
            _schema({"query": _STR}),
            lambda a: _view(resolve_fixture(store, a["query"], ctx_id)),
        ),
        ToolSpec(
            "resolve_team",
            "Find a team by name. Returns candidates when ambiguous.",
            _schema({"query": _STR}),
            lambda a: _view(resolve_team(store, a["query"])),
        ),
        ToolSpec(
            "team_matches",
            "A team's recent (previous) or upcoming (next) matches from the football store.",
            _schema(
                {
                    "team_id": _INT,
                    "direction": {"type": "string", "enum": ["previous", "next"]},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                }
            ),
            lambda a: _view(
                team_matches(store, a["team_id"], direction=a["direction"], limit=a["limit"])
            ),
        ),
        ToolSpec(
            "store_coverage",
            "Which competitions the football store covers and how fresh the data is.",
            _schema({}),
            lambda a: _view(store_coverage(store)),
        ),
    ]
    if context is not None:
        c = context
        specs += [
            ToolSpec(
                "fixture_facts",
                f"Kickoff, status, venue and both teams' recent schedules for {c.label} "
                "(the match in context).",
                _schema({}),
                lambda a: _view(fixture_facts(store, c.fixture_id)),
            ),
            ToolSpec(
                "head_to_head",
                f"Earlier meetings between {c.home} and {c.away}.",
                _schema({"limit": {"type": "integer", "minimum": 1, "maximum": 10}}),
                lambda a: _view(head_to_head(store, c.home_id, c.away_id, limit=a["limit"])),
            ),
            ToolSpec(
                "recent_form",
                f"Recent results for {c.label}: both teams' league results this season "
                "(most recent first), the match list, wins, draws and losses, goals for and "
                "against, league position and any winning or losing streak, exactly as the "
                "Match Lab shows them. Use it whenever recent form or results are discussed.",
                _schema({}),
                lambda a: _view(recent_form(store, c.fixture_id)),
            ),
            ToolSpec(
                "standings",
                f"The {c.competition} table (the competition of the match in context), "
                "optionally one team's row.",
                _schema({"team_id": {"type": ["integer", "null"]}}),
                lambda a: _view(
                    standings(store, c.competition_id, season=c.season, team_id=a["team_id"])
                ),
            ),
        ]
        if c.state in ("A", "B", "C"):
            fn = team_ratings if c.numbers_permitted else team_ratings_qualitative
            desc = (
                f"Power and Tempo ratings for {c.label}: the league picture (including "
                "the league's home win, draw and away win shares this season, as league "
                "context), the matchup and recent movements."
                + ("" if c.numbers_permitted else " Words only for this match (no numbers).")
            )
            specs.append(
                ToolSpec(
                    "team_ratings",
                    desc,
                    _schema({}),
                    # the two teams of the match are the focus: their current values
                    # (score, rank, descriptors) at the model's cutoff, the figures the
                    # Match Lab shows (Stage 2 finding G: without a focus they were left out)
                    lambda a, fn=fn: conversation_view(
                        fn(store, fixture_id=c.fixture_id), focus=(c.home_id, c.away_id)
                    ),
                )
            )
        if research is not None:
            specs.append(
                ToolSpec(
                    "research_findings",
                    f"The owner's research for {c.label} (findings, evidence and any "
                    "proposed estimated-goal changes), if any has been run."
                    + ("" if c.numbers_permitted else " Words only for this match."),
                    _schema({}),
                    lambda a: _with_market(
                        _research_view(research(c.fixture_id), c.numbers_permitted),
                        market if c.numbers_permitted else None,
                        c.fixture_id,
                    ),
                )
            )
        if drafts is not None and research is not None:
            # CP9.6 Stage 3: read-only; it only offers the owner a confirmation card
            from . import challenges as dr
            from .collaboration import assessment_reserved_usd

            specs.append(
                ToolSpec(
                    "draft_challenge",
                    dr.DESCRIPTION.replace("{cost:.2f}", dr._up(assessment_reserved_usd())),
                    dr.PARAMETERS,
                    lambda a: drafts(c.fixture_id, c.numbers_permitted, a),
                )
            )
        if scenarios is not None and research is not None and c.numbers_permitted:
            # owner refinement R4: the owner's own number, calculated by the Goal Model;
            # free, never Lucy's view, never stored or applied
            from . import owner_scenario as osc

            specs.append(
                ToolSpec(
                    "explore_scenario",
                    osc.DESCRIPTION,
                    osc.PARAMETERS,
                    lambda a: scenarios(c.fixture_id, a),
                )  # fmt: skip
            )
        if your_view is not None and research is not None and c.numbers_permitted:
            # CP9.7 Stage 2c: read-only; it only asks the server for a proposal card -
            # the owner applies it, Lucy never writes Your View
            from . import view_proposal as yvt

            specs.append(
                ToolSpec(
                    "propose_your_view",
                    yvt.DESCRIPTION,
                    yvt.PARAMETERS,
                    lambda a: your_view(c.fixture_id, a),
                )  # fmt: skip
            )
    if recall is not None:
        # CP9.8 K4: read-only recall of this research week's conversations (any match, the
        # general chat, the portfolio); a conversation record, never evidence
        from . import recall as rc

        specs.append(ToolSpec(rc.TOOL_NAME, rc.DESCRIPTION, rc.PARAMETERS, recall))
    if fact_check is not None and context is not None:
        # owner refinement R6: one bounded, paid outside fact-check per reply, when it
        # genuinely matters; never sealed research evidence
        from . import fact_tool as ft

        specs.append(ToolSpec("fact_check", ft.DESCRIPTION, ft.PARAMETERS, fact_check))
    if owner_tools is not None:
        code = {"type": ["string", "null"], "maxLength": 64}
        specs += [
            ToolSpec(
                "challenge_overview",
                "The owner's Weekly Challenge round: status, deadline and editions.",
                _schema({"round_code": code}),
                lambda a: _view(owner_tools.challenge_overview(a["round_code"])),
            ),
            ToolSpec(
                "my_selections",
                "The owner's own selections in a Weekly Challenge round (read-only).",
                _schema({"round_code": code}),
                lambda a: _view(owner_tools.my_selections(a["round_code"])),
            ),
            ToolSpec(
                "my_portfolio_review",
                "A read-only review of the owner's own portfolio in a round.",
                _schema({"round_code": code}),
                lambda a: _view(owner_tools.my_portfolio_review(a["round_code"])),
            ),
            # CP9.7 Stage 3a: the portfolio-review tool (read-only; round only, the owner
            # comes from the server-authenticated principal)
            ToolSpec(
                "portfolio_snapshot",
                PORTFOLIO_SNAPSHOT_DESCRIPTION,
                _schema(
                    {"round_code": code, "part": {"type": "string", "enum": list(PORTFOLIO_PARTS)}}
                ),
                lambda a: _portfolio_view(
                    owner_tools.portfolio_snapshot(a["round_code"]), a["part"]
                ),
            ),  # fmt: skip
            # CP9.7 Stage 3b: hypothetical comparisons (read-only; at most two per turn)
            ToolSpec(
                "portfolio_what_if",
                PORTFOLIO_WHAT_IF_DESCRIPTION,
                _what_if_schema(),
                _what_if_runner(owner_tools),
            ),
        ]
        specs.append(
            ToolSpec(
                "selection_value",
                SELECTION_VALUE_DESCRIPTION,
                _schema(
                    {
                        "round_code": code,
                        "fixture_id": {"type": "integer", "minimum": 1},
                        "market": {"type": ["string", "null"], "enum": [*SELECTION_PAIRS, None]},
                        "outcome": {
                            "type": ["string", "null"],
                            "enum": [*(o for v in SELECTION_PAIRS.values() for o in v), None],
                        },
                        "quoted_odds": {"type": ["string", "null"], "maxLength": 10},
                        "lucy_perspective": {"type": "boolean"},
                    }
                ),  # fmt: skip
                lambda a: _selection_value(owner_tools, research, a),
            )
        )
        if context is not None:
            fid = context.fixture_id
            specs.append(
                ToolSpec(
                    "my_your_view",
                    f"The owner's saved Your View for {context.label} (read-only).",
                    _schema({"view_context": {"type": "string", "enum": ["round", "live"]}}),
                    lambda a: _view(owner_tools.my_your_view(fid, a["view_context"])),
                )
            )
    return Registry(specs, context)


__all__ = [
    "CHECKED",
    "STORED_MARKET_HINT",
    "WORDING",
    "PORTFOLIO_SNAPSHOT_DESCRIPTION",
    "PORTFOLIO_WHAT_IF_DESCRIPTION",
    "Registry",
    "ToolSpec",
    "build_registry",
]
