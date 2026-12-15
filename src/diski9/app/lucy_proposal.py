"""Lucy's Your View proposals (CP9.7 Stage 2c; design D.1-D.4, addendum B.5-B.7).

Lucy can **propose** that the owner's saved Your View take the adjustments of one
eligible assessment. She never writes it: the owner reviews a deterministic preview and
applies it with an explicit action (``lucy.service``), through the existing Your View
service. This module is the pure core of that proposal. It reads nothing and writes
nothing; the caller hands it trusted server-side records.

* **Sources (K-2).** One per proposal, never merged:

  - ``research`` - Lucy's current assessment (Option B): the latest approved revision,
    else the original sealed research, plus every reassessment the owner accepted on the
    active discussion (then recorded as a ``judgement`` source bound to the accepted
    snapshot; its unconditional values only);
  - ``original`` - the original sealed research, named explicitly by the owner. When a
    newer approved revision exists it needs the owner's acknowledgement (addendum B.6);
  - ``discussed`` - Lucy's latest reassessment, not yet accepted (K-2: only on the
    owner's explicit request, never selected implicitly): the active thread on the
    current anchor, whose current snapshot is the one her latest assessment produced,
    with no owner argument waiting, no condition and nothing pending reassessment.

  - ``owner`` (C1) - the owner's own value(s), on their explicit request: never Lucy's
    assessment, labelled as such, and recorded only in Your View itself (no row in
    Lucy's applications table).

  Pending and declined revisions are never chosen; a superseded or out-of-date thread,
  a conditional or pending snapshot and the owner's unendorsed scenario are refused.
  Every value, hash and eligibility decision comes from the stored records: the language
  model only names which source the owner asked for.
* **Compatibility (K-3, K-4).** The research baseline must be the live baseline now:
  State A needs the recorded Goal Model identity (version and parameter hash, sealed
  with the run) with a stamp equal to the live stamp and the parameter hash of the
  payload that produced the live estimate; legacy runs without it are refused. State B
  needs the sealed fit stamp equal to the live fit stamp (the fit-input identity). State
  C has no numbers. Nothing is rebased or translated.
* **Replacement (D.2).** For each selected (area, team) slot the source value replaces
  the saved value - never added to it. Unselected slots and the manual Section D are
  kept exactly (off-grid manual values included). A source value of 0.00 is offered
  only for an area the owner named, so an absent adjustment never clears a saved one.
* **Preview (T-1).** Estimated goals, probabilities (Match Result, BTTS, Over/Under
  2.5) and fair odds of the saved view before and after, computed exactly as the Match
  Lab does (``lab.breakdown`` arithmetic; ``analytics.scenario_probabilities``;
  ``analytics.fair_odds``). The **preview hash** binds what would be persisted and what
  follows from it; market comparisons are shown "as of" and are not part of it.
* **Safeguards.** Replaced values must be on the 0.05 grid and within the category
  limits; the resulting final estimated goals must be within 0-10 (never clipped); the
  saved Your View's own validation applies. T-3: an absolute net of the five Section B
  and C values above 1.00 for a team (Section D excluded) needs an explicit
  acknowledgement, which overrides nothing.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from diski9.backend.services import your_view as yv
from diski9.match_research import policy
from diski9.match_research.framework import (
    ADJUST_MAX,
    CATEGORY_KEYS,
    CONTEXT_KEY,
    RESEARCH_KEYS,
    SIDES,
    limit,
    on_step,
)

SCHEMA = "lucy.your_view_proposal/1"
SOURCES = ("research", "original", "discussed", "owner")
OWNER_LABEL = "Your own value — not Lucy's assessment"
AREAS = {
    CONTEXT_KEY: "Match Context",
    "squad": "Squad & Availability",
    "fitness": "Fitness & Scheduling",
    "tactics": "Tactics & Management",
    "conditions": "Match Conditions & Motivation",
}
ZERO = Decimal(0)
CENT = Decimal("0.01")
MAX_GOALS = Decimal(str(ADJUST_MAX))
EXCEPTIONAL = policy.AGGREGATE_EXCEPTIONAL  # 1.00: strictly greater triggers (T-3)

# The owner-facing reasons, in football language (no codes, hashes or table names).
WORDS = {
    "no_research": "There's no completed research for this match to take adjustments from.",
    "not_verified": "That research could not be verified, so it can't be applied.",
    "words_only": "This match has no numerical starting point, so there's nothing to apply "
    "to Your View.",
    "no_live_baseline": "This match has no numerical starting point at the moment, so Your "
    "View can't take adjustments.",
    "unverified_legacy": "That research was prepared before Diski 9 recorded exactly which "
    "Goal Model produced its starting point, so it can't be applied. It's still there to "
    "read and discuss.",
    "baseline_changed": "The Goal Model's starting point for this match has changed since "
    "that research, so its adjustments can't be applied as they are. It's still there to "
    "discuss; you can enter your own numbers in the Match Lab.",
    "parameters_changed": "The Goal Model has been updated since that research, so its "
    "adjustments can't be applied as they are. It's still there to discuss.",
    "market_moved": "The bookmakers' prices have moved since that research, so its "
    "starting point is no longer the one the Match Lab uses. Its adjustments can't be "
    "applied as they are; it's still there to discuss, and you can enter your own numbers "
    "in the Match Lab. Fresh research is optional and only starts if you ask for it.",
    "no_discussion": "Lucy hasn't reassessed anything for this match yet, so there's no "
    "reassessment to apply.",
    "discussion_superseded": "That discussion belongs to an earlier version of the "
    "research, so it can't be applied.",
    "discussion_out_of_date": "That discussion was based on an earlier starting point, so "
    "it can't be applied.",
    "discussion_waiting": "Lucy hasn't answered your latest point yet, so there's no settled "
    "reassessment to apply.",
    "discussion_running": "Lucy is still reassessing your point; ask again when she has answered.",
    "discussion_conditional": "Lucy's latest reassessment depends on conditions that haven't been "
    "settled, so it can't be applied.",
    "discussion_pending": "Part of Lucy's latest reassessment is still waiting for her "
    "reassessment, so it can't be applied yet.",
    "discussion_not_lucy": "That position hasn't been endorsed by Lucy, so it can't be "
    "applied. You can enter your own numbers in the Match Lab.",
    "view_preserved": "Your saved view was made against an earlier starting point. Open the "
    "Match Lab to revise or reset it before applying Lucy's adjustments.",
    "view_incompatible": "Your saved view belongs to another version of this match. Open "
    "the Match Lab to reset it before applying Lucy's adjustments.",
    "nothing_to_apply": "There are no adjustments in that assessment to apply.",
    "no_values": "Tell Lucy exactly which value you want for which area and team.",
    "invalid_value": "One of those adjustments is outside the allowed steps or limits, so "
    "it can't be applied.",
    "out_of_range": "Applying that would put estimated goals outside 0 to 10, so it can't be "
    "applied.",
    "view_invalid": "Applying that would take Your View outside its allowed limits.",
}


class Refused(Exception):
    """The proposal can't be prepared (or no longer applies); ``code`` keys ``WORDS``."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

    @property
    def message(self) -> str:
        return WORDS.get(self.code, "That can't be applied to Your View.")


def d2(x) -> Decimal:
    try:
        return Decimal(str(x)).quantize(CENT)
    except (InvalidOperation, ValueError, TypeError):
        raise Refused("invalid_value") from None


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def state_hash(state: dict) -> str:
    """The identity of a saved Your View state (its clean numbers)."""
    return digest(yv.clean_state(state))


# ------------------------------------------------------------------ the live baseline
@dataclass(frozen=True)
class LiveBaseline:
    """The live Match Lab starting point of a fixture, resolved by the server from current
    data (``app.lucy_your_view``): ``stamp`` is the Your View context stamp, ``base`` the
    rounded starting goals, ``stored`` the starting point's own probabilities (State B:
    fitted from the unrounded goals), ``params_hash`` the Goal Model parameter hash of the
    payload that produced a State A estimate. ``compare`` (optional) gives the market
    comparisons for a set of probabilities, as of ``market_at``."""

    fixture_id: int
    state: str  # A | B
    stamp: str
    base: dict  # {side: Decimal}
    stored: dict  # outcome -> probability
    params_hash: str | None = None
    compare: object = None  # callable(probabilities) -> list[dict] | None
    market_at: object = None
    home: str = "Home"
    away: str = "Away"

    @property
    def context(self) -> yv.LiveContext:
        return yv.LiveContext(self.fixture_id, self.stamp)


# ------------------------------------------------------------------------- sources
@dataclass(frozen=True)
class Source:
    kind: str  # research | original | discussed (what the owner asked for)
    origin: str  # original | revision | judgement (what it is)
    run_id: str
    seq: int | None  # the revision sequence (revision; judgement anchor revision)
    thread_id: str | None
    hash: str  # record hash, revision hash or snapshot hash
    values: dict  # key -> side -> Decimal
    newer_revision: int | None = None  # an approved revision newer than this original
    only: tuple | None = None  # owner source (C1): exactly the (area, team) slots named
    # 4B: the accepted snapshot of a current assessment newer than this original research
    newer_accepted: str | None = None

    @property
    def label(self) -> str:
        if self.origin == "owner":
            return OWNER_LABEL
        if self.origin == "judgement" and self.kind == "research":
            return "Lucy's current assessment (includes accepted reassessments)"
        if self.origin == "judgement":
            return "Lucy's latest reassessment (not yet accepted)"
        if self.origin == "revision":
            return f"Lucy's research (approved revision {self.seq})"
        return "Lucy's original research"

    def ident(self) -> dict:
        return {"kind": self.kind, "origin": self.origin, "run": self.run_id,
                "seq": self.seq, "thread": self.thread_id, "hash": self.hash,
                "newer": self.newer_revision,
                **({"accepted": self.newer_accepted} if self.newer_accepted else {})}  # fmt: skip


def _values(values) -> dict:
    out = {}
    for k in RESEARCH_KEYS:
        out[k] = {s: d2((values.get(k) or {}).get(s, 0)) for s in SIDES}
    return out


def _approved(run) -> list:
    return [r for r in run.revisions if r.decision == "approved"]


def research_source(kind: str, run, problems: list, accepted: dict | None = None) -> Source:
    """``research`` (Lucy's current assessment: the latest approved revision, else the
    original, with any accepted reassessments) or ``original``, from a sealed run of this
    owner; refused unless it verifies and is actionable. ``accepted``: the accepted
    position on the active discussion (``JudgementDesk.accepted_position``)."""
    if run is None:
        raise Refused("no_research")
    if problems or not run.sealed:
        raise Refused("not_verified")
    if run.context.baseline.state == "C":
        raise Refused("words_only")
    if not run.actionable:
        raise Refused("no_research")
    approved = _approved(run)
    if kind == "research" and accepted and accepted.get("values"):
        anchor = accepted.get("anchor") or {}
        seq = anchor.get("seq") if anchor.get("kind") == "revision" else None
        return Source("research", "judgement", run.id, seq, accepted["thread_id"],
                      accepted["snapshot_hash"], _values(accepted["values"]))  # fmt: skip
    if kind == "research" and approved:
        rev = approved[-1]
        return Source("research", "revision", run.id, rev.seq, None, rev.revision_hash,
                      _values(rev.proposal.values()))  # fmt: skip
    newer = approved[-1].seq if approved else None
    # 4B: an explicit "original" request while Lucy's current assessment includes accepted
    # reassessments needs the same acknowledgement as a newer approved revision
    acc = (accepted or {}).get("snapshot_hash") if kind == "original" else None
    return Source(kind, "original", run.id, None, None, run.record_hash,
                  _values(run.outcome.proposal.values()), newer_revision=newer,
                  newer_accepted=acc)  # fmt: skip


def judgement_source(run, problems: list, thread: dict | None, *, running: bool) -> Source:
    """Lucy's current, unconditional, endorsed collaborative position (K-2)."""
    if run is None:
        raise Refused("no_research")
    if problems or not run.sealed:
        raise Refused("not_verified")
    if run.context.baseline.state == "C":
        raise Refused("words_only")
    if thread is None:
        raise Refused("no_discussion")
    status = thread.get("status")
    if status == "anchor_superseded":
        raise Refused("discussion_superseded")
    if status != "active":
        raise Refused("discussion_out_of_date")
    rounds = thread.get("rounds") or []
    if running:
        raise Refused("discussion_running")
    if rounds and rounds[-1].get("kind") == "argument":
        raise Refused("discussion_waiting")
    snap = thread.get("current_snapshot") or {}
    assessed = [r for r in rounds if r.get("kind") == "assessment" and r.get("snapshot_hash")]
    if not assessed or assessed[-1]["snapshot_hash"] != snap.get("snapshot_hash"):
        raise Refused("discussion_not_lucy" if rounds else "no_discussion")
    if snap.get("conditional") or snap.get("condition_scenarios"):
        raise Refused("discussion_conditional")
    if snap.get("pending_reassessment"):
        raise Refused("discussion_pending")
    if not snap.get("values"):
        raise Refused("words_only")
    anchor = thread.get("anchor") or {}
    seq = anchor.get("seq") if anchor.get("kind") == "revision" else None
    return Source("discussed", "judgement", run.id, seq, thread.get("thread_id"),
                  snap["snapshot_hash"], _values(snap["values"]))  # fmt: skip


def owner_values(raw) -> list[dict]:
    """C1: the owner's own values exactly as requested: ``[{area, side, value}]``, each
    named once, on the 0.05 grid and within the area's limit (never rounded or clipped)."""
    out, seen = [], set()
    if isinstance(raw, str):  # the tool's compact form: "squad home -0.30; fitness away 0.10"
        parts = [x.split() for x in raw.replace(",", ";").split(";") if x.strip()]
        if any(len(x) != 3 for x in parts):
            raise Refused("invalid_value")
        raw = [{"area": a.lower(), "side": b.lower(), "value": c} for a, b, c in parts]
    if not isinstance(raw, list) or not raw or len(raw) > len(RESEARCH_KEYS) * len(SIDES):
        raise Refused("no_values")
    for v in raw:
        if not isinstance(v, dict):
            raise Refused("invalid_value")
        k, s = v.get("area"), v.get("side")
        if k not in RESEARCH_KEYS or s not in SIDES or (k, s) in seen:
            raise Refused("invalid_value")
        try:
            x = Decimal(str(v.get("value")).replace("−", "-").strip())
        except (InvalidOperation, TypeError, ValueError):
            raise Refused("invalid_value") from None
        if x != x.quantize(Decimal("0.01")) or not on_step(x) or abs(x) > Decimal(str(limit(k))):
            raise Refused("invalid_value")
        seen.add((k, s))
        out.append({"area": k, "side": s, "value": f"{x:.2f}"})
    return sorted(out, key=lambda v: (RESEARCH_KEYS.index(v["area"]), SIDES.index(v["side"])))


def owner_source(raw) -> Source:
    """C1: an owner-sourced proposal - the owner's own numbers for the slots they named,
    clearly not Lucy's assessment. No research, revision or discussion is its source, so
    no application record names one (no row in Lucy's applications table)."""
    vals = owner_values(raw)
    values = {k: {s: ZERO for s in SIDES} for k in RESEARCH_KEYS}
    for v in vals:
        values[v["area"]][v["side"]] = Decimal(v["value"])
    return Source("owner", "owner", None, None, None, digest(vals), values,
                  only=tuple((v["area"], v["side"]) for v in vals))  # fmt: skip


def check_baseline(run, live: LiveBaseline | None) -> None:
    """The research's baseline is the live baseline now (K-3, K-4; no rebasing)."""
    b = run.context.baseline
    if b.state == "C":
        raise Refused("words_only")
    if live is None:
        raise Refused("no_live_baseline")
    if b.state == "A":
        if not (b.model_version and b.model_params_hash and b.stamp):
            raise Refused("unverified_legacy")
        if live.state != "A" or b.stamp != live.stamp:
            raise Refused("baseline_changed")
        if not live.params_hash or b.model_params_hash != live.params_hash:
            raise Refused("parameters_changed")
        return
    if live.state != "B" or not b.stamp or b.stamp != live.stamp:
        raise Refused("market_moved")


# ---------------------------------------------------------------------- the proposal
def _get(state: dict, key: str, side: str) -> float:
    return state["context"][side] if key == CONTEXT_KEY else state["cats"][key][side]


def _set(state: dict, key: str, side: str, value: Decimal) -> None:
    if key == CONTEXT_KEY:
        state["context"][side] = float(value)
    else:
        state["cats"][key][side] = float(value)


def _copy(state: dict) -> dict:
    return json.loads(json.dumps(state))


def finals(base: dict, state: dict) -> dict:
    """Final estimated goals of a saved state, the Match Lab's breakdown arithmetic
    without its display clip (a proposal outside 0-10 is refused, never clipped)."""
    out = {}
    for s in SIDES:
        ctx = d2(state["context"][s])
        cats = sum((d2(state["cats"][k][s]) for k in CATEGORY_KEYS), ZERO)
        out[s] = base[s] + ctx + cats + d2(state["manual"][s])
    return out


def _markets(live: LiveBaseline, goals: dict) -> dict:
    from diski9.football_tools.analytics import fair_odds, scenario_probabilities

    base = {s: float(live.base[s]) for s in SIDES}
    fin = {s: float(goals[s]) for s in SIDES}
    probs = scenario_probabilities(live.stored, base, fin)["probabilities"]["adjusted"]
    return {"probabilities": dict(probs),
            "fair_odds": {k: fair_odds(v) for k, v in probs.items()}}  # fmt: skip


def aggregate(state: dict) -> dict:
    """T-3: per team, the net of the five Section B and C values (Section D excluded)."""
    return {s: d2(state["context"][s]) + sum((d2(state["cats"][k][s]) for k in CATEGORY_KEYS),
                                             ZERO) for s in SIDES}  # fmt: skip


@dataclass
class Proposal:
    fixture_id: int
    state: str
    stamp: str
    params_hash: str | None
    version: int
    current_hash: str
    source: Source
    rows: list  # each {key, area, side, before, after, change, selected}
    untouched: list  # each {area, side, value} (non-zero, not replaced)
    target: dict  # the resulting saved state
    goals: dict  # before / after -> side -> str
    markets: dict  # before / after -> {probabilities, fair_odds}
    exceptional: list  # teams over the T-3 threshold
    needs: dict  # acknowledgements required
    acks: dict
    preview_hash: str
    discussion_hash: str | None = None
    noop: bool = False
    comparisons: dict = field(default_factory=dict)  # as-of market figures (not bound)

    @property
    def missing_acks(self) -> list:
        return [k for k, v in self.needs.items() if v and not self.acks.get(k)]

    @property
    def selected(self) -> list:
        return [(r["key"], r["side"]) for r in self.rows if r["selected"]]

    def binding(self) -> dict:
        """The token claims that tie an approval to this exact proposal (T-1, T-2)."""
        return {
            "schema": SCHEMA,
            "stamp": self.stamp,
            "params": self.params_hash,
            "ver": self.version,
            "sh": self.current_hash,
            "src": self.source.ident(),
            "jh": self.discussion_hash,
            "slots": [
                [k, s, str(next(r["after"] for r in self.rows if r["key"] == k and r["side"] == s))]
                for k, s in self.selected
            ],  # fmt: skip
            "ack": {k: bool(self.acks.get(k)) for k in sorted(self.needs)},
            "pv": self.preview_hash,
            **(
                {
                    "vals": [
                        {"area": k, "side": sd, "value": str(self.source.values[k][sd])}
                        for k, sd in self.source.only
                    ]
                }
                if self.source.origin == "owner"
                else {}
            ),
        }

    def record(self) -> dict:
        """A JSON-safe description for the card (and Lucy's tool reply)."""
        team = {"home": "home", "away": "away"}
        return {
            "fixture_id": self.fixture_id,
            "state": self.state,
            "source": {"label": self.source.label, **self.source.ident()},
            "rows": [
                {
                    **r,
                    "before": str(r["before"]),
                    "after": str(r["after"]),
                    "change": str(r["change"]),
                    "side": team[r["side"]],
                }
                for r in self.rows
            ],  # fmt: skip
            "untouched": [{**u, "value": str(u["value"])} for u in self.untouched],
            "goals": self.goals,
            "markets": self.markets,
            "comparisons": self.comparisons,
            "exceptional": list(self.exceptional),
            "needs": dict(self.needs),
            "acks": dict(self.acks),
            "noop": self.noop,
            "version": self.version,
        }


def build(
    source: Source,
    live: LiveBaseline,
    current: dict | None,
    version: int,
    *,
    areas=None,
    side: str | None = None,
    selected=None,
    acks: dict | None = None,
    discussion_hash: str | None = None,
) -> Proposal:
    """The deterministic proposal: which slots the source would replace, the resulting
    saved view and its preview. ``areas``/``side``: the owner's request (a narrower
    choice, and an explicit request for a zero-valued area); ``selected``: the rows the
    owner has ticked on the card (``None``: all offered rows)."""
    current = yv.clean_state(current) if current is not None else yv.zero_state()
    named = set(areas or ())
    if not named <= set(RESEARCH_KEYS) or (side is not None and side not in SIDES):
        raise Refused("invalid_value")
    rows = []
    for key in RESEARCH_KEYS:
        if named and key not in named:
            continue
        for s in SIDES:
            if side is not None and s != side:
                continue
            if source.only is not None and (key, s) not in source.only:
                continue  # C1: only the slots the owner named
            after = source.values[key][s]
            before = d2(_get(current, key, s))
            if after == ZERO and key not in named and source.only is None:
                continue  # an absent adjustment never clears a saved one
            if abs(after) > Decimal(str(limit(key))) or not on_step(after):
                raise Refused("invalid_value")  # never clipped into an eligible value
            rows.append({"key": key, "area": AREAS[key], "side": s, "before": before,
                         "after": after, "change": after - before})  # fmt: skip
    if not rows:
        raise Refused("nothing_to_apply")
    # only genuine replacements are offered (authoritative values, not their display):
    # an unchanged value is never put to the owner for approval. It stays in the view
    # and, when non-zero, is disclosed under "stays as it is" below. Every source value
    # has already passed the grid and limit checks above.
    rows = [r for r in rows if r["change"] != ZERO]
    pick = None if selected is None else {(k, s) for k, s in selected}
    for r in rows:
        r["selected"] = pick is None or (r["key"], r["side"]) in pick
    target = _copy(current)
    for r in rows:
        if r["selected"]:
            _set(target, r["key"], r["side"], r["after"])
    try:
        target = yv.clean_state(target)
    except yv.ValidationFailed:
        raise Refused("view_invalid") from None
    picked = {(r["key"], r["side"]) for r in rows if r["selected"]}
    untouched = [{"area": AREAS[k], "side": s, "value": d2(_get(current, k, s))}
                 for k in RESEARCH_KEYS for s in SIDES
                 if (k, s) not in picked and d2(_get(current, k, s)) != ZERO]  # fmt: skip
    untouched += [{"area": "Your own adjustment (Section D)", "side": s,
                   "value": d2(current["manual"][s])}
                  for s in SIDES if d2(current["manual"][s]) != ZERO]  # fmt: skip
    before_g, after_g = finals(live.base, current), finals(live.base, target)
    if not all(ZERO <= g <= MAX_GOALS for g in after_g.values()):
        raise Refused("out_of_range")
    markets = {"before": _markets(live, _clip(before_g)), "after": _markets(live, after_g)}
    agg = aggregate(target)
    exceptional = [s for s in SIDES if abs(agg[s]) > EXCEPTIONAL]
    needs = {"superseded_original": source.newer_revision is not None
             or source.newer_accepted is not None,
             "exceptional": bool(exceptional)}  # fmt: skip
    acks = {k: bool((acks or {}).get(k)) for k in needs if needs[k]}
    noop = not any(r["selected"] and r["change"] != ZERO for r in rows)
    preview = {
        "fixture": live.fixture_id,
        "stamp": live.stamp,
        "params": live.params_hash,
        "target": target,
        "goals": {s: str(after_g[s]) for s in SIDES},
        "probabilities": {k: repr(v) for k, v in markets["after"]["probabilities"].items()},
        "fair_odds": {k: repr(v) for k, v in markets["after"]["fair_odds"].items()},
    }
    p = Proposal(
        fixture_id=live.fixture_id,
        state=live.state,
        stamp=live.stamp,
        params_hash=live.params_hash,
        version=int(version),
        current_hash=digest(current),
        source=source,
        rows=rows,
        untouched=untouched,
        target=target,
        goals={
            "before": {s: str(before_g[s]) for s in SIDES},
            "after": {s: str(after_g[s]) for s in SIDES},
        },  # fmt: skip
        markets=markets,
        exceptional=exceptional,
        needs=needs,
        acks=acks,
        preview_hash=digest(preview),
        discussion_hash=discussion_hash,
        noop=noop,
    )
    if callable(live.compare):
        try:
            p.comparisons = {
                "as_of": live.market_at.isoformat() if hasattr(live.market_at, "isoformat")
                else live.market_at,
                "before": live.compare(markets["before"]["probabilities"]),
                "after": live.compare(markets["after"]["probabilities"]),
            }  # fmt: skip
        except Exception:  # noqa: BLE001 - market figures are optional, never bound
            p.comparisons = {}
    return p


def _clip(goals: dict) -> dict:
    """The saved view as the Match Lab shows it now (its own display clip applies to a
    value the owner typed); the proposal's result is never clipped."""
    return {s: min(max(g, ZERO), MAX_GOALS) for s, g in goals.items()}


def market_changes(bound: dict | None, now: dict | None) -> list[str]:
    """T-1: material differences between the market figures shown with the proposal and
    those at application (a positive estimated EV turning negative, or the reverse),
    disclosed on the receipt; never a reason by itself to refuse."""
    out = []
    if not bound or not now:
        return out
    was = {r["key"]: r for r in bound.get("after") or ()}
    for r in now.get("after") or ():
        w = was.get(r["key"])
        if w is None or w.get("ev") is None or r.get("ev") is None:
            continue
        if (w["ev"] > 0) != (r["ev"] > 0):
            out.append(f"{r['label']}: estimated EV is now {r['ev_display']} "
                       f"(it was {w['ev_display']} when you reviewed it).")  # fmt: skip
    return out


__all__ = [
    "AREAS",
    "SCHEMA",
    "SOURCES",
    "WORDS",
    "LiveBaseline",
    "Proposal",
    "Refused",
    "Source",
    "aggregate",
    "build",
    "check_baseline",
    "digest",
    "finals",
    "judgement_source",
    "market_changes",
    "research_source",
    "state_hash",
]
