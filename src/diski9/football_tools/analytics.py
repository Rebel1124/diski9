"""Deterministic analytics for a sealed research run (Phase 9 CP9.4-B).

Lucy (and later Jenkins) never calculate numbers themselves: everything here reuses
the existing Diski 9 functions -

* estimated goals and probabilities: ``match_research.calculation.preview`` (the Match
  Lab arithmetic, pinned to ``lab.breakdown``) and ``screener.goal_model.markets``;
* market data: ``odds.display.display_consensus`` (fresh, stale or unavailable, exactly
  as the Match Lab shows it), ``odds.implied`` (break-even = raw 1/odds, market
  probability = margin-adjusted) and ``odds.value`` (``compare``, ``edge_pp``,
  ``expected_value``, ``positive_edge``/``positive_ev``, ``edge_text``/``ev_text``).

**Probability edge** (percentage points) is measured against the margin-adjusted
market probability; **expected value** uses the outcome's consensus decimal odds
(``odds.value``). Nothing here changes those definitions, the adjustment categories,
limits, rounding or display precision.

State rules (P9-D4 / P9-D4-R1, D-B1):

* **A** - the independent Goal Model: a model row and an adjusted row.
* **B** - market-anchored: no independent model edge or EV anywhere; an adjusted
  difference and EV only when the final estimated goals differ from the starting goals
  (``Preview.unadjusted``, so offsetting adjustments unlock nothing); the difference is
  attributed by subtraction to the baseline-vs-market part (labelled by basis), the
  rounding of the starting goals, and the qualitative adjustments.
* **C** - no numerical analytics.

Security (D-B2, D-B7, section 6 of the CP9.4-B decisions): the trusted
``ExecutionContext`` is fixed at construction (original research cannot construct the
service; a conversation may only view scenarios; only the post-seal workflow may compare
markets and reveal), then ownership, seal, revision chain, fingerprint, actionable
outcome, state, request, active-research isolation and eligibility are all checked
before any market information is released, and the one-time market reveal is recorded
before it is returned. The lifecycle repository and
service are injected, so this package never imports the backend. Comparisons are
computed on demand and never persisted (D-B5); only ``revealed_at`` is written.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass

from sqlalchemy import exists, select

from diski9 import matchup
from diski9.api_football.markets import Market
from diski9.db import fixture_history
from diski9.db.schema import fixtures, odds_quotes
from diski9.match_research import calculation
from diski9.match_research.framework import SIDES
from diski9.match_research.lifecycle import LifecycleError
from diski9.odds.consensus import ConsensusRules, load_bookmakers
from diski9.odds.display import display_consensus
from diski9.odds.value import (
    MARKET_ORDER,
    OUTCOME_KEY,
    compare,
    edge_pp,
    edge_text,
    ev_text,
    positive_edge,
    positive_ev,
)
from diski9.screener import goal_model, market_baseline, market_fit

from . import envelope as env
from .store import FootballStore, visible

BASES = ("current", "research_time")
CONTEXT_KINDS = ("conversation", "post_seal_workflow", "original_research")
# what each trusted execution context may do (original research: nothing at all)
PERMISSIONS = {
    "conversation": frozenset({"run_scenario"}),
    "post_seal_workflow": frozenset({"run_scenario", "market_comparison"}),
}


class AnalyticsRefused(PermissionError):
    """The analytics service cannot be constructed in this execution context."""


@dataclass(frozen=True)
class ExecutionContext:
    """Where an analytics call comes from, fixed by the trusted server or worker
    process that constructs the service - never by model output or tool arguments.

    * ``conversation`` - ``run_scenario`` only (no market data, no reveal);
    * ``post_seal_workflow`` - ``run_scenario`` and ``market_comparison`` (with the
      one-time reveal), the application's controlled post-seal path;
    * ``original_research`` - nothing: the analytics service cannot be constructed.
    """

    kind: str

    def __post_init__(self):
        if not isinstance(self.kind, str) or self.kind not in CONTEXT_KINDS:
            raise ValueError(f"unknown execution context {self.kind!r}")


MARKETS = {"1x2": Market.MATCH_RESULT, "btts": Market.BTTS, "ou25": Market.OVER_UNDER_25}
OUTCOMES = ("home", "draw", "away", "btts_yes", "btts_no", "over", "under")

STATE_B_NOTE = (
    "Market-anchored: these results come from subjective adjustments to market-implied "
    "estimated goals. They do not represent an independent Diski 9 statistical edge."
)
RECONSTRUCTION_NOTE = (
    "Reconstructed on demand from the stored price records available for the research "
    "reference time, with today's bookmaker eligibility and affiliation data. It is not "
    "the exact market seen at that time (the original research saw no prices) and it can "
    "change if the stored records or eligibility data change. Historical values are never "
    "current prices or current opportunities."
)
CURRENT_NOTE = (
    "Current consensus reference odds (median of eligible bookmakers), not an offer from "
    "any single bookmaker."
)
HISTORICAL_BASELINE_NOTE = (
    "The research started from a historical market-implied baseline (prices observed at "
    "an earlier time). Comparisons with it are indicative: they are not verified current "
    "prices and do not establish a current betting opportunity. Only fresh, eligible "
    "current consensus prices can support current value."
)
ATTRIBUTION_LABEL = {
    "reproduced": "fitting_residual",
    "research_time": "baseline_vs_reconstructed_research_time_market",
    "current": "baseline_vs_current_market",
}
ATTRIBUTION_NOTE = {
    "fitting_residual": "The research-time consensus reproduces the inputs of the "
    "original fit exactly, so this is the fit's residual.",
    "baseline_vs_reconstructed_research_time_market": "The reconstructed research-time "
    "consensus differs from the inputs of the original fit (for example changed "
    "eligibility or composition), so this is not a pure fitting residual.",
    "baseline_vs_current_market": "This may combine the original fit residual, market "
    "movement since the fit, changed market composition and reconstruction limits; it is "
    "not pure market movement.",
}


# ============================================================== pure calculations
def _pp(a: float, b: float) -> float:
    return edge_pp(a, b)  # (a - b) x 100, the existing definition


def fair_odds(probability) -> float | None:
    """Fair (no-margin) decimal odds of a probability: 1 / probability at full precision,
    None at 0 or when missing (the existing convention of ``scenario._markets`` and the
    C2a reports; display to 2 decimals). Never a bookmaker price (D-B8, CP9.7-A)."""
    if probability is None or probability <= 0:
        return None
    return 1.0 / probability


def scenario_probabilities(stored: dict, start_goals: dict, final_goals: dict) -> dict:
    """The probability part of a scenario, shared by Lucy's research scenarios and the
    Match Lab (CP9.7 Stage 2b), so both compare markets with the same numbers.

    ``start_goals`` are the starting estimated goals as the Match Lab rounds them (0.01);
    ``final_goals`` the final ones after its rounding and 0-10 clipping. The view is
    **unadjusted** when the final goals equal the starting goals for both teams
    (P9-D4-R1: offsetting, rounded-away or clipped-away changes unlock nothing). Adjusted
    probabilities are the stored ones when unadjusted, otherwise the Goal Model's Poisson
    markets of the final goals; ``starting`` probabilities come from the rounded starting
    goals, so their rounding is never attributed to the qualitative adjustments."""
    unadjusted = all(final_goals[s] == start_goals[s] for s in SIDES)
    starting = goal_model.markets(float(start_goals["home"]), float(start_goals["away"]))
    stored = dict(stored)
    adjusted = (
        dict(stored)
        if unadjusted
        else goal_model.markets(float(final_goals["home"]), float(final_goals["away"]))
    )
    return {
        "unadjusted": unadjusted,
        "probabilities": {
            "stored_baseline": stored,
            "starting_from_rounded_goals": starting,
            "adjusted": adjusted,
        },
        "rounding_effect_pp": {k: _pp(starting[k], stored[k]) for k in OUTCOMES},
    }


def scenario(baseline, values: dict) -> dict:
    """Starting and adjusted estimated goals and probabilities (pure; no market data).

    ``stored`` probabilities are the sealed baseline's own (State A: the Goal Model's;
    State B: those fitted with the unrounded market-implied goals). ``starting``
    probabilities are recalculated from the rounded starting goals, so the rounding of
    the starting goals is never attributed to the qualitative research."""
    pv = calculation.preview(baseline, values)
    start_goals = {s: pv.sides[s].base for s in SIDES}
    probs = scenario_probabilities(
        pv.baseline_probabilities, start_goals, {s: pv.sides[s].final for s in SIDES}
    )
    if probs["unadjusted"] != pv.unadjusted:  # the same rule, never two definitions
        raise AssertionError("scenario and preview disagree on an unadjusted view")
    return {
        "state": baseline.state,
        "unadjusted": pv.unadjusted,
        "estimated_goals": {
            s: {
                "starting": pv.sides[s].base,
                "match_context": pv.sides[s].context,
                "categories": pv.sides[s].categories,
                "adjusted": pv.sides[s].final,
            }
            for s in SIDES
        },
        "probabilities": probs["probabilities"],
        "rounding_effect_pp": probs["rounding_effect_pp"],
        "label": "proposed scenario (never applied)",
    }


def _value_cells(prob: float, ov) -> dict:
    fair = fair_odds(prob)
    return {
        "probability": prob,
        "fair_odds": fair,
        "fair_odds_display": None if fair is None else f"{fair:.2f}",
        "edge_pp": ov.edge,
        "edge_display": edge_text(ov.edge),
        "ev": ov.ev,
        "ev_display": ev_text(ov.ev),
        "positive_edge": positive_edge(ov.edge),
        "positive_ev": positive_ev(ov.ev),
    }


def market_rows(state: str, market: Market, dm, sc: dict, attribution: str | None) -> dict:
    """One market's comparison for one proposal (pure).

    State A: model and adjusted cells. State B: no model cells; adjusted cells and the
    attribution only when the view is adjusted."""
    if dm is None or dm.status == "unavailable" or dm.consensus is None:
        return {
            "status": "unavailable",
            "reason": getattr(dm, "reason", None) or "no_consensus",
            "outcomes": [],
        }
    probs = sc["probabilities"]
    adjusted_cmp = compare(market, probs["adjusted"], dm.consensus)
    model_cmp = compare(market, probs["stored_baseline"], dm.consensus) if state == "A" else None
    implied = dm.implied
    rows = []
    for i, o in enumerate(MARKET_ORDER[market]):
        key = OUTCOME_KEY[o]
        av = adjusted_cmp.outcomes[i] if adjusted_cmp else None
        price = av.odds if av else None
        row = {
            "outcome": key,
            "consensus_odds": price,
            "price_valid": av is not None and av.ev is not None,
            "break_even_probability": float(implied.raw[o])
            if implied and o in implied.raw
            else None,
            "market_probability": av.market_probability if av else None,
        }
        if state == "A":
            mv = model_cmp.outcomes[i]
            row["model"] = _value_cells(probs["stored_baseline"][key], mv)
            row["adjusted"] = _value_cells(probs["adjusted"][key], av)
            row["adjusted_equals_model"] = sc["unadjusted"]
        elif sc["unadjusted"]:
            row["adjusted"] = None
            row["adjusted_unavailable_reason"] = "unadjusted_market_implied_view"
        else:
            cells = _value_cells(probs["adjusted"][key], av)
            cells["total_difference_pp"] = cells.pop("edge_pp")
            cells["total_difference_display"] = cells.pop("edge_display")
            cells["positive_difference"] = cells.pop("positive_edge")
            row["adjusted"] = cells
            mp = av.market_probability
            row["attribution_pp"] = (
                None
                if mp is None
                else {
                    attribution: _pp(probs["stored_baseline"][key], mp),
                    "rounding_of_starting_goals": sc["rounding_effect_pp"][key],
                    "qualitative_adjustments": _pp(
                        probs["adjusted"][key], probs["starting_from_rounded_goals"][key]
                    ),
                    "total": _pp(probs["adjusted"][key], mp),
                }
            )
        rows.append(row)
    return {
        "status": dm.status,
        "reason": dm.reason,
        "complete_outcome_set": bool(adjusted_cmp and adjusted_cmp.complete),
        "overround": float(implied.overround)
        if implied and implied.overround is not None
        else None,
        "outcomes": rows,
    }


# ============================================================== the service
@dataclass(frozen=True)
class _OddsView:  # the attributes ``market_fit.live_fit`` reads (``app.data.OddsView``)
    markets: dict
    league_has_odds: bool


class ResearchAnalytics:
    """Post-seal analytics for the trusted principal's own sealed runs.

    ``service`` is the CP9.2 ``ResearchService`` over a repository already bound to the
    principal (RLS in PostgreSQL); ``store`` is the read-only football store."""

    def __init__(
        self,
        store: FootballStore,
        service,
        principal: str,
        *,
        context: ExecutionContext,
        clock=None,
    ):
        if not isinstance(context, ExecutionContext):
            raise AnalyticsRefused("a trusted ExecutionContext is required")
        if context.kind not in PERMISSIONS:
            raise AnalyticsRefused("analytics are not available to an original research execution")
        object.__setattr__(self, "_context", context)
        self.store = store
        self.service = service
        self.principal = str(principal)
        self.clock = clock or store.now

    def __setattr__(self, name, value):
        if name == "_context":
            raise AttributeError("the execution context is fixed at construction")
        object.__setattr__(self, name, value)

    @property
    def context(self) -> ExecutionContext:
        return self._context

    def _permitted(self, operation: str):
        """Re-checked on every call: None, or the refusal for this context."""
        ctx = self.__dict__.get("_context")
        if not isinstance(ctx, ExecutionContext) or operation not in PERMISSIONS.get(ctx.kind, ()):
            return env.fail(
                env.REFUSED,
                "context_not_permitted",
                "This operation is not available in the current execution context.",
            )
        return None

    # --------------------------------------------------------------- shared gate
    def _gate(self, run_id, operation: str):
        """(run, error). Nothing about prices is read before this passes."""
        refused = self._permitted(operation)
        if refused:
            return None, refused
        try:
            run = self.service.repo.get(run_id)
        except LifecycleError:
            run = None
        if run is None or str(run.user_id) != self.principal:
            return None, env.fail(env.NOT_FOUND, "run_not_found", "No such research run.")
        if run.context.baseline.state == "C":
            return None, env.fail(
                env.REFUSED,
                "no_numerical_baseline",
                "State C research has no numerical baseline or proposal to analyse.",
            )
        if not (run.sealed and run.actionable):
            return None, env.fail(
                env.REFUSED,
                "not_actionable",
                "Only a sealed, accepted numerical proposal can be analysed.",
            )
        problems = self.service.verify(run.id)  # seal, fingerprint and revision chain
        if problems:
            return None, env.fail(
                env.REFUSED,
                "integrity_check_failed",
                "The research record does not verify; nothing is released.",
                provenance={"problems": problems},
            )
        active = self.service.repo.running_for(
            self.principal, run.assistant, run.context.fixture_id
        )
        if active is not None:
            return None, env.fail(
                env.REFUSED,
                "research_in_progress",
                "A new research run for this fixture is in progress; post-seal analytics "
                "wait until it is sealed.",
            )
        return run, None

    def _views(self, run) -> list[tuple[dict, dict]]:
        """(label, scenario) for the original proposal and each approved revision."""
        b = run.context.baseline
        out = [({"proposal": "original"}, scenario(b, run.outcome.proposal.values()))]
        for rev in run.revisions:
            if rev.decision == "approved":
                label = {
                    "proposal": "revision",
                    "seq": rev.seq,
                    "decision": rev.decision,
                    "revised_after_reveal": rev.revised_after_reveal,
                }
                out.append((label, scenario(b, rev.proposal.values())))
        return out

    # --------------------------------------------------------------- run_scenario
    def run_scenario(self, run_id) -> env.ToolResult:
        """Starting vs adjusted goals and probabilities of the sealed proposal(s). No
        market prices, so no reveal."""
        run, err = self._gate(run_id, "run_scenario")
        if err:
            return err
        views = [{**label, **sc} for label, sc in self._views(run)]
        notes = [STATE_B_NOTE] if run.context.baseline.state == "B" else []
        return env.ok(
            {"run_id": run.id, "state": run.context.baseline.state, "views": views},
            notes=tuple(notes),
        )

    # --------------------------------------------------------------- comparison
    def _fixture(self, conn, fixture_id):
        row = conn.execute(select(fixtures).where(fixtures.c.id == fixture_id)).first()
        return row if row is not None and visible(row) else None

    def _reproduced(self, run, conn, at) -> bool:
        """State B: does the consensus at the research time reproduce the inputs of the
        original fit exactly? (Same fit input identity - methodology, context, fixture
        and every input probability - as the sealed baseline's stamp.)"""
        b = run.context.baseline
        # the numerical baseline stamp without a matchup marker (CP9.5-D: the marker is
        # a separate Your View layer, never part of the fit's input identity)
        stamp = matchup.base_stamp(b.stamp) or ""
        fid = run.context.fixture_id
        books = load_bookmakers(conn)
        # the fit's input identity includes the matchup tag of a late-starting history
        # (Option 1B); the sealed period's tag, never the current one
        tag = (
            matchup.identity_tag(b.matchup.identity, b.matchup.since)
            if b.matchup is not None and b.matchup.since is not None
            else None
        )
        if b.snapshot_at is not None:
            # a historical fit: reproduced at its own snapshot retrieval (point in time,
            # nothing observed later), not at the research time
            ov = market_baseline.point_in_time_view(conn, fid, b.snapshot_at,
                                                    ConsensusRules(), books)  # fmt: skip
        else:
            comp = self._fixture(conn, fid).competition_id
            has = conn.execute(
                select(
                    exists().where(
                        odds_quotes.c.fixture_id == fixtures.c.id,
                        fixtures.c.competition_id == comp,
                    )
                )
            ).scalar()
            ov = _OddsView(display_consensus(conn, fid, at, books=books), bool(has))
        mf = market_fit.live_fit(fid, ov, identity=tag)
        return bool(mf.reliable and stamp.split("|", 1)[0] == mf.stamp_version)

    def _matchup_changed(self, run, conn) -> bool:
        """CP9.5-D (P9-CP95D-POSTSEAL): the fixture's matchup changed after the research
        (a new matchup period started after its research time), or a sealed matchup
        marker differs from the current one. Then a current comparison would set the
        research against another pairing's market, so it is refused. Legacy runs (no
        recorded matchup) are judged by the period start alone."""
        hist = fixture_history.load(conn, run.context.fixture_id)
        since = hist.identity_since()
        if since is not None and since > run.context.as_of:
            return True
        b = run.context.baseline
        return b.matchup is not None and b.matchup.marker != hist.marker()

    def market_comparison(
        self,
        run_id,
        *,
        basis: str = "current",
        markets: tuple[str, ...] | None = None,
    ) -> env.ToolResult:
        """Post-seal market comparison and EV. Records the one-time reveal before any
        market information is returned. Only in a ``post_seal_workflow`` context."""
        refused = self._permitted("market_comparison")
        if refused:
            return refused
        if basis not in BASES:
            return env.fail(env.REFUSED, "invalid_parameter", "basis is current or research_time")
        markets = tuple(markets or MARKETS)
        if (
            not markets
            or any(m not in MARKETS for m in markets)
            or len(set(markets)) != len(markets)
        ):
            return env.fail(env.REFUSED, "invalid_parameter", "markets are 1x2, btts and ou25")
        run, err = self._gate(run_id, "market_comparison")
        if err:
            return err
        now = self.clock()
        state = run.context.baseline.state
        reference = now if basis == "current" else run.context.as_of
        with self.store.read() as conn:
            fx = self._fixture(conn, run.context.fixture_id)
            if fx is None:
                return env.fail(
                    env.NOT_FOUND, "fixture_not_found", "The fixture is not research-visible."
                )
            if basis == "current" and now >= fx.kickoff_utc:
                return env.fail(
                    env.UNAVAILABLE,
                    "kicked_off",
                    "The current pre-match comparison is unavailable after kickoff.",
                )
            if basis == "current" and self._matchup_changed(run, conn):
                return env.fail(
                    env.REFUSED,
                    "matchup_changed",
                    "The fixture's pairing of teams, competition or season changed after "
                    "this research, so it is not compared with the current market.",
                )
            displayed = display_consensus(conn, fx.id, reference, books=load_bookmakers(conn))
            if state == "B":
                key = (
                    "reproduced"
                    if (basis == "research_time" and self._reproduced(run, conn, reference))
                    else basis
                )
                attribution = ATTRIBUTION_LABEL[key]
            else:
                attribution = None

        market_info = {}
        for m in markets:
            dm = displayed.get(MARKETS[m])
            if dm is None or dm.status == "unavailable" or dm.consensus is None:
                market_info[m] = (dm, None)
                continue
            c = dm.consensus
            market_info[m] = (
                dm,
                {
                    "retrieval_observation_window": {
                        "oldest": c.oldest_observation,
                        "latest": c.latest_observation,
                        "basis": "our_retrieval_observations",
                    },
                    "provider_update_times": {
                        "oldest": c.oldest_provider_updated_at,
                        "latest": c.provider_updated_at,
                        "note": "provider feed times, not price changes or retrievals",
                    },
                    "independent_sources": c.sources,
                    "challenge_eligible": dm.challenge_eligible,
                },
            )
        exposes = any(info is not None for _, info in market_info.values())
        if not exposes:  # no prohibited information would be returned: no reveal
            return env.fail(
                env.UNAVAILABLE,
                "no_market_data",
                "No consensus prices are available for the requested markets and basis.",
                data={
                    m: {"status": "unavailable", "reason": getattr(dm, "reason", None)}
                    for m, (dm, _) in market_info.items()
                },
            )

        # the reveal is recorded BEFORE anything is returned (D-B2)
        if run.revealed_at is None:
            # a concurrent request may have recorded it first: re-read either way
            with contextlib.suppress(LifecycleError):
                self.service.reveal_market(run.id, at=now)
            run = self.service.repo.get(run.id)
            if run.revealed_at is None:
                return env.fail(
                    env.REFUSED,
                    "reveal_not_recorded",
                    "The market reveal could not be recorded, so no market information is "
                    "released.",
                )

        views = []
        shortlist = []
        for label, sc in self._views(run):
            per_market = {}
            for m, (dm, info) in market_info.items():
                rows = market_rows(state, MARKETS[m], dm, sc, attribution)
                current_ok = (
                    basis == "current"
                    and info is not None
                    and dm.status == "fresh"
                    and dm.challenge_eligible
                )
                rows["eligible_for_current_value"] = current_ok
                rows["eligibility_reason"] = (
                    "fresh and eligible consensus"
                    if current_ok
                    else "historical reference only"
                    if basis == "research_time"
                    else "stale or ineligible prices: indicative only"
                    if info is not None
                    else rows.get("reason")
                )
                for r in rows["outcomes"]:
                    cells = r.get("adjusted")
                    if state == "A" and sc["unadjusted"]:
                        cells = r.get("model")
                    actionable = bool(
                        current_ok and cells and cells["positive_ev"] and r["price_valid"]
                    )
                    r["actionable_positive_ev"] = actionable
                    if actionable:
                        shortlist.append(
                            {
                                **label,
                                "market": m,
                                "outcome": r["outcome"],
                                "probability_view": "model"
                                if state == "A" and sc["unadjusted"]
                                else "adjusted",
                                "adjusted_or_model_ev": cells["ev"],
                            }
                        )
                if info is not None:
                    rows.update(info)
                per_market[m] = rows
            views.append({**label, "unadjusted": sc["unadjusted"], "markets": per_market})

        data = {
            "run_id": run.id,
            "state": state,
            "basis": basis,
            "research_reference_time": run.context.as_of,
            "market_reference_time": reference,
            "comparison_executed_at": now,
            "revealed_at": run.revealed_at,
            "views": views,
            "eligible_positive_ev": shortlist,
        }
        if state == "B":
            data["fit_quality"] = run.context.baseline.quality
            data["attribution_basis"] = attribution
            # CP9.5-D: historical comparison provenance - the baseline's own freshness,
            # snapshot and whether its prices were ever currently actionable
            b = run.context.baseline
            data["baseline_provenance"] = {
                "stamp_contract": b.stamp_contract,
                "freshness": b.freshness,
                "snapshot_at": b.snapshot_at,
                "fixture_changed": b.fixture_changed,
                "baseline_prices_currently_actionable": b.current_market_actionable,
            }
        notes = [RECONSTRUCTION_NOTE if basis == "research_time" else CURRENT_NOTE]
        if state == "B":
            notes += [STATE_B_NOTE, ATTRIBUTION_NOTE[attribution]]
            if run.context.baseline.freshness == "historical":
                notes.append(HISTORICAL_BASELINE_NOTE)
        return env.ok(
            data,
            notes=tuple(notes),
            provenance={"markets": len(markets), "views": len(views)},
        )


__all__ = [
    "fair_odds",
    "scenario_probabilities",
    "BASES",
    "CONTEXT_KINDS",
    "PERMISSIONS",
    "AnalyticsRefused",
    "ExecutionContext",
    "MARKETS",
    "ResearchAnalytics",
    "market_rows",
    "scenario",
]
