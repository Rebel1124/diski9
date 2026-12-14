"""The read-only portfolio snapshot for Lucy's portfolio review (CP9.7 Stage 3a, Workstream B).

Pure builders over data that :meth:`diski9.owner_tools.tools.OwnerTools.portfolio_snapshot`
reads in **one** REPEATABLE READ, read-only application-database transaction. Nothing here
reads or writes a database, calls a provider or starts research; it adds **no mathematics
of its own**. Every figure comes from the existing validated pathways:

* whole-portfolio figures: ``challenge.analysis.evaluate_with`` (the exact eight-state
  engine, ``challenge.structured.evaluate_groups``) on the same payouts for every
  probability perspective; partial drafts: ``analysis.bucket_stats`` per bucket only;
* the two headline statistics (owner requirement, Stage 3a §5): the probability that all
  nine selections win (the nine-fold's own win probability) and the probability of
  recovering the configuration's full allocation or more (``p_recover`` against the
  configuration's ``recovery_target``), always with the perspective that produced them;
* selection level: ``odds.value.edge_pp`` / ``expected_value`` / ``positive_ev`` at the
  frozen reference odds, ``football_tools.analytics.fair_odds`` and
  ``challenge.signal.model_signal`` (the existing Model Signal, unchanged);
* Your View: the server's ``review.view_record`` (the record written to
  ``submission_views`` at confirmation) with the OD-3 tiers of
  ``analysis.PERSONAL_SOURCES``.

**Selection-position integrity (addendum D.6).** ``review.evaluate`` appends no item for a
``not_on_sheet`` selection while its problem keeps the original position, so items and
problems must never be paired by list index. Here every row is built from the draft's own
position and its outcome key (``fixture|market|outcome``); problems and review items are
attached by key, never by index. ``review.evaluate`` and the review fingerprint are
unchanged.

**Submitted portfolios (K-10, addendum D.4).** The recorded figures are returned exactly as
stored. A reconstruction from the frozen ``submission_selections`` (and, for the Your View
perspective, the frozen ``submission_views`` probabilities) is offered only when the
calculation version equals the current engine, the configuration is registered, and the
market (and, where recorded, model) evaluations reproduce the recorded ``p_recover_*`` and
``expected_gross_*`` within 1e-12; otherwise it is withheld with the reason.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from decimal import Decimal

from diski9.challenge import analysis as pa
from diski9.challenge.config import ConfigError, get_config
from diski9.challenge.signal import model_signal
from diski9.challenge.structured import (
    ENGINE_VERSION,
    ChallengeInputError,
    GroupEvaluation,
    PortfolioValidationError,
    StructuredPortfolio,
    make_outcome,
    validate_portfolio,
)
from diski9.football_tools.analytics import fair_odds
from diski9.odds.value import edge_pp, expected_value, positive_ev

SNAPSHOT_VERSION = "portfolio.snapshot/1"
TOLERANCE = 1e-12  # addendum D.4: reproduction of the recorded figures
GOAL_MODEL, MARKET_IMPLIED = "goal_model", "market_implied"
TIER_OF_FALLBACK = {GOAL_MODEL: "model", MARKET_IMPLIED: "implied", "market": "market"}
STATE_OF_SOURCE = {GOAL_MODEL: "A", MARKET_IMPLIED: "B"}

PERSPECTIVES = {
    "market": "Market: the margin-adjusted market (consensus) probabilities of the frozen "
    "edition. The bookmakers' own view, not a Diski 9 estimate.",
    "model": "Diski 9: the original independent Goal Model probabilities. Available for the "
    "whole portfolio only when every selection has one; never part-substituted.",
    "your_view": "Your View: per selection, the owner's saved adjustment where there is one, "
    "otherwise the Diski 9 probability, otherwise the market-implied fit, otherwise the market "
    "consensus (the existing hierarchy). A mixture of sources, not nine owner estimates: "
    "always state its composition.",
}
ASSUMPTIONS = (
    "Selections are treated as independent; no correlation or dependency adjustment exists "
    "in the engine, so any dependency is a qualitative judgement only.",
    "At most one selection per match.",
    "Each accumulator pays only if every one of its selections wins; the nine-fold uses the "
    "same nine selections as the three component accumulators, so it is not a separate "
    "fourth exposure.",
    "Recovery means a gross return of at least the full allocation; a partial payout below "
    "it is reported separately.",
    "Every figure is conditional on the probability perspective used; estimated value is "
    "never a guarantee of any outcome.",
)
OUTCOMES_DISTINCT = (
    "all_nine_win, any_payout, recover_allocation_or_more and profit are different outcomes "
    "and never interchangeable."
)
SAVED_ONLY = (
    "This is the saved portfolio only. Unsaved changes in the browser are not visible here; "
    "if the owner mentions changes, ask them to save first and then read the snapshot again."
)
STATE_B_NOTE = (
    "A market-implied (State B) baseline is fitted to the bookmakers' own prices: an owner "
    "adjustment on it is a subjective, market-relative assessment, never an independent "
    "Diski 9 edge."
)
NO_MODEL_NOTE = "No independent Diski 9 model estimate for this match; no model figure exists."
UNADJUSTED_B = (
    "withheld: the saved view leaves the market-implied estimate unchanged (unadjusted), so "
    "there is no assessment to compare"
)


# ------------------------------------------------------------------ presentation helpers
def plain(p: float | None) -> str | None:
    """An accessible rendering of a probability that adds no false precision: 'about 1 in
    400' below 9.5%, otherwise 'about 4 in 10' (or 'about 97 in 100' from 95%)."""
    if p is None:
        return None
    if p <= 0:
        return "no chance on this estimate"
    if p >= 1:
        return "certain on this estimate"
    if p < 0.095:
        n = 1 / p
        n = int(float(f"{n:.2g}")) if n >= 10 else round(n)
        return f"about 1 in {n:,}"
    if p >= 0.95:
        return f"about {round(p * 100)} in 100"
    return f"about {round(p * 10)} in 10"


def _ev_direction(ev: float | None) -> str | None:
    if ev is None:
        return None
    if positive_ev(ev):
        return "positive"
    return "negative" if round(ev * 100, 1) < 0 else "neutral"


def _key(o) -> str:
    return f"{o.fixture_id}|{o.market}|{o.outcome}"


def config_info(config) -> dict:
    """The applicable configuration, read from its registered version (never assumed)."""
    return {
        "version": config.version,
        "buckets": [
            {
                "code": b.code,
                "name": b.name,
                "selections": b.selections,
                "credits": b.credits,
                "market_probability_band": {
                    "lower": b.band.lower,
                    "upper": b.band.upper,
                    "lower_inclusive": b.band.lower_inclusive,
                    "upper_inclusive": b.band.upper_inclusive,
                },
            }
            for b in config.buckets
        ],
        "nine_fold": {
            "name": config.nine_fold_name,
            "credits": config.nine_fold_credits,
            "selections": config.required_selections,
        },  # fmt: skip
        "total_allocation_credits": config.total_credits,
        "recovery_threshold_credits": str(config.recovery_target),
    }


def evaluation(ev: GroupEvaluation, basis: str, **extra) -> dict:
    """The engine's whole-portfolio figures for one perspective, headline first."""
    any_payout = sum(s.probability for s in ev.states if s.gross > 0)
    return {
        "basis": basis,
        **extra,
        "headline": {
            "all_nine_win": {"probability": ev.p_all_win, "plain": plain(ev.p_all_win)},
            "recover_allocation_or_more": {
                "probability": ev.p_recover,
                "plain": plain(ev.p_recover),
                "threshold_credits": str(ev.target),
            },
        },
        "any_payout": any_payout,
        "profit": ev.p_profit,
        "partial_payout_below_allocation": ev.p_partial,
        "no_payout": ev.p_zero,
        "expected_gross_credits": ev.expected_gross,
        "expected_net_credits": ev.expected_net,
        "max_gross_credits": str(ev.max_gross),
        "total_stake_credits": ev.total_stake,
        "accumulators": [
            {
                "code": a.code,
                "name": a.name,
                "selections": len(a.legs),
                "stake_credits": a.stake,
                "combined_odds": str(a.combined_odds),
                "win_probability": a.win_probability,
                "win_plain": plain(a.win_probability),
                "payout_if_won_credits": str(a.payout),
                "recovers_allocation_alone": a.recovers_alone,
            }
            for a in (*ev.buckets, ev.nine_fold)
        ],
    }


# ------------------------------------------------------------------ Your View records
def normalise_view(rec: Mapping | None) -> dict | None:
    """A Your View record (``review.view_record`` for a draft, the ``submission_views``
    reader for a submission) in one shape: tier, probability, baseline source and whether
    the saved goals leave the baseline unchanged."""
    if rec is None:
        return None
    if rec.get("view_kind") == "personal":
        if "saved_goals_home" in rec:  # review.view_record
            saved = (rec["saved_goals_home"], rec["saved_goals_away"])
            base = (rec["original_baseline_home"], rec["original_baseline_away"])
            p = rec["personal_prob"]
        else:  # adapters.submission_views
            sg, ob = rec.get("saved_goals") or {}, rec.get("original_baseline") or {}
            saved, base = (sg.get("home"), sg.get("away")), (ob.get("home"), ob.get("away"))
            p = rec.get("personal_probability")
        unchanged = None
        if None not in saved and None not in base:
            unchanged = all(round(float(a), 2) == round(float(b), 2)
                            for a, b in zip(saved, base, strict=True))  # fmt: skip
        return {"tier": "adjusted", "probability": p, "baseline_source": rec["baseline_source"],
                "unchanged": unchanged}  # fmt: skip
    src = rec.get("fallback_source")
    p = rec.get("fallback_prob", rec.get("fallback_probability"))
    return {"tier": TIER_OF_FALLBACK.get(src, "market"), "probability": p,
            "baseline_source": rec.get("baseline_source"), "unchanged": None}  # fmt: skip


def _your_view(view: dict | None, market_p: float, odds) -> dict:
    if view is None or view.get("probability") is None:
        return {"available": False, "reason": "not_recorded"}
    tier, p = view["tier"], float(view["probability"])
    out = {"available": True, "probability": p, "tier": tier,
           "source": pa.PERSONAL_SOURCE_LABEL[tier]}  # fmt: skip
    if tier == "adjusted":
        b_src = view.get("baseline_source")
        state_b = b_src == MARKET_IMPLIED
        out["owner_adjusted"] = True
        out["adjusted_from"] = "market-implied fit" if state_b else "Diski 9 model"
        out["subjective"] = True
        if state_b:
            out["market_relative"] = True
            out["note"] = STATE_B_NOTE
        if state_b and view.get("unchanged"):
            out["difference_and_ev"] = UNADJUSTED_B
        else:
            ev = expected_value(p, odds)
            out |= ({
                "difference_vs_market_pp": edge_pp(p, market_p),
                "fair_odds": fair_odds(p),
                "estimated_ev": ev,
                "ev_direction": _ev_direction(ev),
            })  # fmt: skip
    elif tier == "model":
        out["note"] = "No saved owner adjustment: Your View uses the Diski 9 probability."
    else:
        out["note"] = ("No saved owner adjustment and no independent model: an unadjusted, "
                       "market-derived probability. It is not an estimate of value.")  # fmt: skip
    return out


def selection_analytics(o, config, view: dict | None) -> dict:
    """Probability perspectives of one selection, kept apart (never combined). ``o`` is a
    ``ChallengeOutcome`` carrying the applicable (frozen) odds and probabilities."""
    bucket = config.classify(o.market_probability)
    market_p, odds = o.market_probability, o.reference_odds
    model = {"available": False, "reason": "no_independent_model", "note": NO_MODEL_NOTE}
    if o.model_probability is not None:
        mp = o.model_probability
        ev = expected_value(mp, odds)
        sig = model_signal(mp, market_p, bucket is not None)
        model = {
            "available": True,
            "probability": mp,
            "difference_vs_market_pp": edge_pp(mp, market_p),
            "fair_odds": fair_odds(mp),
            "estimated_ev": ev,
            "ev_direction": _ev_direction(ev),
            "model_signal": sig,
        }
    return {
        "bucket": bucket,
        "bucket_name": config.bucket(bucket).name if bucket else None,
        "reference_odds": str(odds),
        "market": {"probability": market_p, "kind": "margin-adjusted market probability"},
        "model": model,
        "your_view": _your_view(view, market_p, odds),
    }


def _composition(views: Sequence[dict | None]) -> dict:
    counts = dict.fromkeys(pa.PERSONAL_SOURCES, 0)
    for v in views:
        counts[(v or {}).get("tier") or "market"] += 1
    parts = [f"{n} {pa.PERSONAL_SOURCE_LABEL[k]}" for k, n in counts.items() if n]
    return {"counts": counts, "summary": "Your View: " + " · ".join(parts),
            "all_owner_adjusted": counts["adjusted"] == len(views)}  # fmt: skip


def _prob_by_key(pairs) -> pa.Probability:
    table = {o.key: float(v["probability"]) for o, v in pairs}

    def prob(o):
        return table[o.key]

    return prob


def _named(ev: GroupEvaluation, config) -> GroupEvaluation:
    """The nine-fold under the configuration's own name (presentation only: the engine's
    ``evaluate_with`` labels it generically; ``evaluate_portfolio`` renames it the same way)."""
    import dataclasses

    return dataclasses.replace(ev, nine_fold=dataclasses.replace(
        ev.nine_fold, name=config.nine_fold_name))  # fmt: skip


def _perspectives(portfolio: StructuredPortfolio, views: Mapping, *, label: str) -> dict:
    """Market, Diski 9 (all nine only) and Your View on the same payouts."""
    cfg = portfolio.config
    out = {"market": evaluation(_named(pa.evaluate_with(portfolio, pa.market_probability), cfg),
                                "market", label=label)}  # fmt: skip
    if pa.available(portfolio, "model"):
        model = _named(pa.evaluate_with(portfolio, pa.model_probability), cfg)
        out["model"] = evaluation(model, "model", label=label)
    else:
        out["model"] = {
            "available": False,
            "reason": "model_coverage_incomplete",
            "selections_without_model": pa.missing_models(portfolio.selections),
        }
    sel = portfolio.selections
    vs = [views.get(o.key) for o in sel]
    if all(v is not None and v.get("probability") is not None for v in vs):
        comp = _composition(vs)
        out["your_view"] = evaluation(
            _named(pa.evaluate_with(portfolio, _prob_by_key(zip(sel, vs, strict=True))), cfg),
            "your_view",
            label=label, composition=comp,
        )  # fmt: skip
    else:
        out["your_view"] = {"available": False, "reason": "views_not_recorded"}
    return out


# ------------------------------------------------------------------ draft
def draft_section(*, review, snap, config, parsed, parse_issues, views: Mapping,
                  draft_meta: dict) -> dict:  # fmt: skip
    """The saved draft against the current edition: one row per draft position (aligned by
    outcome key, D.6), then complete-portfolio figures or, for an incomplete or invalid
    draft, partial bucket figures only. ``views``: {selection key: {"record":
    review.view_record(...)["record"], "baseline_source": review.baseline_parts(...)[0]}}."""
    problems: dict[str, deque] = defaultdict(deque)
    for pr in review.problems:
        if "key" in pr:
            problems[pr["key"]].append(pr["reason"])
    digests: dict[str, deque] = defaultdict(deque)
    for it, d in zip(review.items, review.digests, strict=True):
        digests[f"{it['f']}|{it['m']}|{it['o']}"].append(d)
    rows, valid, vmap = [], [], {}
    for pos, s in enumerate(parsed):
        k = f"{s['fixture_id']}|{s['market']}|{s['outcome']}"
        o = snap.outcome((s["fixture_id"], s["market"], s["outcome"]))
        reason = problems[k].popleft() if problems[k] else None
        row = {"position": pos, "selection_key": k,
               "status": "ok" if reason is None else reason}  # fmt: skip
        if o is None:
            row["note"] = "This selection is no longer offered in the current edition."
            rows.append(row)
            continue
        if digests[k]:
            row["review_item_digest"] = digests[k].popleft()
        f = snap.fixture(o.fixture_id)
        info = views.get(k) or {}
        v = normalise_view(info.get("record"))
        row |= ({
            "fixture_id": o.fixture_id,
            "match": f"{f.home} v {f.away}",
            "competition": f.league,
            "kickoff": f.kickoff,
            "pick": f"{o.market} {o.outcome}",
            "research_state": STATE_OF_SOURCE.get(info.get("baseline_source"), "C"),
            **selection_analytics(o, config, v),
        })  # fmt: skip
        rows.append(row)
        if reason is None:
            valid.append(o)
            vmap[o.key] = v
    out = {
        "context": "saved_draft",
        **draft_meta,
        "review_fingerprint": review.fingerprint,
        "selections_saved": len(parsed),
        "selections_valid": len(valid),
        "ready": review.ready,
        "problems": [dict(p) for p in review.problems],
        "rows": rows,
        "note": SAVED_ONLY,
    }
    if parse_issues:
        out["status"], out["problems"] = "invalid", list(parse_issues)
        out["analytics"] = {"status": "invalid", "withheld": "the saved draft could not be read"}
        return out
    if not parsed:
        out["status"] = "empty"
        out["analytics"] = {"status": "empty", "withheld": "no saved selections"}
        return out
    portfolio, issues = None, []
    if review.ready:
        try:
            portfolio = validate_portfolio(valid, snap.snapshot_at, config, pool=snap.outcomes)
        except PortfolioValidationError as exc:
            issues = [str(i.code) for i in exc.issues]
    if portfolio is not None:
        out["status"] = "complete"
        label = "calculated now from the saved draft and the current edition"
        persp = _perspectives(portfolio, vmap, label=label)
        out["analytics"] = {"status": "complete", "perspectives": persp}
        return out
    out["status"] = "incomplete" if not issues and len(parsed) < 9 else "not_ready"
    out["analytics"] = partial(valid, vmap, config, issues)
    return out


def partial(valid, vmap: Mapping, config, issues=()) -> dict:
    """Per-bucket progress of the valid selections so far (``bucket_stats``); never a
    whole-portfolio, nine-fold or recovery figure for an incomplete or invalid draft."""
    srcs = {"market": pa.market_probability, "model": pa.model_probability}
    if all(vmap.get(o.key) is not None and vmap[o.key].get("probability") is not None
           for o in valid):  # fmt: skip
        srcs["your_view"] = _prob_by_key((o, vmap[o.key]) for o in valid)
    by = {}
    for name, prob in srcs.items():
        stats, _nine = pa.bucket_stats(valid, prob, config)  # the nine-fold is not shown
        by[name] = [
            {
                "code": b.code,
                "name": b.name,
                "selected": b.selected,
                "required": b.required,
                "complete": b.complete,
                "combined_probability_so_far": b.combined_probability,
                "without_probability": b.unavailable,
            }
            for b in stats
        ]
    return {
        "status": "incomplete",
        "withheld": "Whole-portfolio figures (all nine winning, recovery, expected return) "
        "need a complete, valid nine-selection portfolio; none are calculated from a partial "
        "one.",
        "validation_issues": list(issues),
        "partial_buckets": by,
        "note": "Bucket figures describe only the valid selections made so far in each bucket.",
    }


# ------------------------------------------------------------------ submission
def _recorded_nine(states) -> float | None:
    """P(all nine win) from the recorded joint states (the all-wins state)."""
    for s in states or ():
        if s.get("wins") and all(int(w) == 1 for w in s["wins"]):
            return float(s["p"])
    return None


def _frozen_outcomes(selections):
    return [
        make_outcome(
            int(s["fixture_id"]),
            s["market"],
            s["outcome"],
            float(s["market_prob"]),
            Decimal(str(s["consensus_odds"])),
            s["model_prob"],
            0,
            None,
        )  # fmt: skip
        for s in selections
    ]


def reconstruct(sub: Mapping, selections: Sequence[Mapping], views: Mapping[int, dict]):
    """``(portfolio, outcomes, reason)``: the frozen portfolio when the reproduction gates
    hold (D.4), else ``(None, outcomes or None, reason)``."""
    if sub["calc_version"] != ENGINE_VERSION:
        return None, None, "engine_version_differs"
    try:
        config = get_config(sub["config_version"])
    except ConfigError:
        return None, None, "config_unknown"
    try:
        outs = _frozen_outcomes(selections)
    except (ChallengeInputError, KeyError, TypeError, ValueError):
        return None, None, "reproduction_mismatch"
    groups = {c: [] for c in config.bucket_codes}
    for s, o in zip(selections, outs, strict=True):
        if s["bucket"] not in groups:
            return None, outs, "reproduction_mismatch"
        groups[s["bucket"]].append(o)
    if tuple(len(groups[c]) for c in config.bucket_codes) != config.sizes:
        return None, outs, "reproduction_mismatch"
    pf = StructuredPortfolio(config, sub.get("edition_as_of"),
                             tuple(tuple(groups[c]) for c in config.bucket_codes))  # fmt: skip
    if [o.key for o in pf.selections] != [o.key for o in outs]:  # positions are bucket order
        return None, outs, "reproduction_mismatch"
    m = pa.evaluate_with(pf, pa.market_probability)
    ok = (abs(m.p_recover - sub["p_recover_market"]) <= TOLERANCE
          and abs(m.expected_gross - sub["expected_gross_market"]) <= TOLERANCE)  # fmt: skip
    if sub["p_recover_model"] is not None:
        if not pa.available(pf, "model"):
            ok = False
        else:
            d = pa.evaluate_with(pf, pa.model_probability)
            ok = ok and abs(d.p_recover - sub["p_recover_model"]) <= TOLERANCE and abs(
                d.expected_gross - sub["expected_gross_model"]) <= TOLERANCE  # fmt: skip
    return (pf, outs, None) if ok else (None, outs, "reproduction_mismatch")


def submission_section(*, sub: Mapping, entry_current, views: Mapping[int, dict],
                       states: Mapping | None, names: Mapping, meta: dict) -> dict:  # fmt: skip
    """The current confirmed submission: frozen selections per original position, the
    recorded figures unchanged, and - only when reproduction verifies - the reconstructed
    perspectives, labelled."""
    sels = list(entry_current.selections)
    nv = {i: normalise_view(views.get(i)) for i in range(len(sels))}
    pf, outs, reason = reconstruct(sub, sels, views)
    try:
        config = get_config(sub["config_version"])
    except ConfigError:
        config = None
    rows = []
    for i, s in enumerate(sels):
        row = {"position": i, "selection_key": f"{s['fixture_id']}|{s['market']}|{s['outcome']}",
               "fixture_id": s["fixture_id"], "match": names.get(int(s["fixture_id"])),
               "pick": f"{s['market']} {s['outcome']}", "bucket": s["bucket"],
               "frozen": True}  # fmt: skip
        if outs is not None and config is not None:
            row |= selection_analytics(outs[i], config, nv[i])
            row["bucket"] = s["bucket"]  # the recorded bucket is authoritative
        else:
            row |= ({"reference_odds": s["consensus_odds"],
                        "market": {"probability": s["market_prob"]},
                        "model": {"probability": s["model_prob"]}})  # fmt: skip
        rows.append(row)
    recorded = {
        "label": "recorded_at_submission",
        "market": {"recover_allocation_or_more": sub["p_recover_market"],
                   "all_nine_win": _recorded_nine((states or {}).get("market")),
                   "expected_gross_credits": sub["expected_gross_market"]},
        "model": None if sub["p_recover_model"] is None else {
            "recover_allocation_or_more": sub["p_recover_model"],
            "all_nine_win": _recorded_nine((states or {}).get("model")),
            "expected_gross_credits": sub["expected_gross_model"]},
        "max_gross_credits": str(sub["max_gross"]),
        "your_view": "not recorded at submission (see reconstructed)",
    }  # fmt: skip
    out = {
        "context": "submitted_portfolio",
        **meta,
        "rows": rows,
        "recorded": recorded,
        "note": "Frozen at submission: odds, probabilities and selections are never replaced "
        "with current values. Current information, where discussed, is separate and is not the "
        "submission-time assessment.",
    }
    if pf is None:
        out["reconstruction"] = {"available": False, "reason": reason}
        return out
    persp = _perspectives(pf, {o.key: nv[i] for i, o in enumerate(outs)},
                          label="reconstructed from recorded submission-time inputs")  # fmt: skip
    if len(views) != len(sels):
        persp["your_view"] = {"available": False, "reason": "views_not_recorded"}
    out["reconstruction"] = {"available": True, "verified_within": TOLERANCE,
                             "perspectives": persp}  # fmt: skip
    return out


# ------------------------------------------------------------------ conversation projection
PARTS = ("overview", "draft_detail", "submission_detail")
SIGNIFICANT = 6  # presentation only: the service result keeps full precision


def _r(x):
    """Floats to 6 significant figures, recursively (presentation of the engine's values;
    nothing is recalculated)."""
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, float):
        return float(f"{x:.{SIGNIFICANT}g}")
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_r(v) for v in x]
    return x


BUDGET = 11_000  # below the turn engine's 12,000-character tool-result budget
NAME_CAP = 80  # characters of a match name shown in a compact row (display only)


def _compact_eval(e: Mapping | None, *, accumulators: bool = True) -> dict | None:
    if not e or "headline" not in e:
        return dict(e) if e else None
    out = {
        "label": e.get("label"),
        "all_nine_win": e["headline"]["all_nine_win"],
        "recover_allocation_or_more": e["headline"]["recover_allocation_or_more"],
        "any_payout": e["any_payout"],
        "profit": e["profit"],
        "partial_payout_below_allocation": e["partial_payout_below_allocation"],
        "no_payout": e["no_payout"],
        "expected_gross_credits": e["expected_gross_credits"],
        "expected_net_credits": e["expected_net_credits"],
    }
    if accumulators:
        out["accumulators"] = [
            {"name": a["name"], "stake": a["stake_credits"], "odds": a["combined_odds"],
             "win": a["win_probability"], "win_plain": a["win_plain"],
             "payout_if_won": a["payout_if_won_credits"]}
            for a in e["accumulators"]
        ]  # fmt: skip
    if "composition" in e:
        out["composition"] = e["composition"]["summary"]
    return out


def _research_brief(res: Mapping | None):
    if not res:
        return None
    if res.get("status") != "available":
        return res.get("status")
    return {"state": res.get("research_state"), "anchor": res.get("anchor"),
            "pending_revisions": res.get("pending_revisions"),
            "threads": res.get("collaborative_threads"), "methodology": res.get("methodology"),
            "matches_edition": res.get("baseline_matches_current_edition"),
            "sealed_at": res.get("sealed_at")}  # fmt: skip


def _compact_row(r: Mapping) -> dict:
    # CP9.7 Stage 4D: every row carries the selection's identity (fixture|market|outcome),
    # the same in the draft and the submission; a comparison names the replaced selection
    # by it, never by a position (the two portfolios order the same picks differently)
    out = {"pos": r["position"], "status": r.get("status", "frozen")}
    if r.get("selection_key"):
        out["key"] = r["selection_key"]
    if "fixture_id" not in r or "model" not in r or "bucket_name" not in r:
        return out
    m, y = r["model"], r["your_view"]
    name = r.get("match")
    if isinstance(name, str) and len(name) > NAME_CAP:  # display only; key and pos identify it
        name = name[: NAME_CAP - 1] + "…"
    out |= {
        "match": name,
        "pick": r.get("pick"),
        "bucket": r["bucket_name"],
        "odds": r["reference_odds"],
        "market_p": r["market"]["probability"],
        "state": r.get("research_state"),
    }
    if m.get("available"):
        out |= {"model_p": m["probability"], "model_diff_pp": m["difference_vs_market_pp"],
                "model_ev": m["estimated_ev"], "model_ev_dir": m["ev_direction"]}  # fmt: skip
        if m.get("model_signal"):
            out["model_signal"] = m["model_signal"]
    if y.get("available"):
        out |= {"yv": y["tier"], "yv_p": y["probability"]}
        if "estimated_ev" in y:
            out |= {"yv_diff_pp": y["difference_vs_market_pp"], "yv_ev": y["estimated_ev"],
                    "yv_ev_dir": y["ev_direction"]}  # fmt: skip
        if y.get("market_relative"):
            out["yv_market_relative"] = True
        if "difference_and_ev" in y:
            out["yv_withheld"] = "unadjusted"
    if "research" in r:
        out["research"] = _research_brief(r["research"])
    return out


ROW_KEYS = (
    "Row keys: model_p / model_diff_pp / model_ev are the original Diski 9 probability, its "
    "difference from the market in percentage points and the estimated EV per unit at the "
    "reference odds (absent: no independent model); model_ev_dir / yv_ev_dir are the "
    "positive / negative / neutral classifications made at full precision before display "
    "rounding: use them, never the rounded value, to describe value. yv is the Your View "
    "tier (adjusted = the "
    "owner's saved adjustment; model, implied, market = unadjusted fallbacks); yv_diff_pp and "
    "yv_ev exist only for an owner adjustment; yv_market_relative marks a State B "
    "(market-implied) adjustment, never an independent edge. A Model Signal is shown only "
    "where the existing rule gives one."
)


def _draft_meta(d: Mapping) -> dict:
    out = {k: d.get(k) for k in ("status", "draft_version", "saved_at", "editable",
                                 "saved_against_edition", "selections_saved",
                                 "selections_valid", "ready", "problems")}  # fmt: skip
    out["reviewed_against_edition"] = (d.get("reviewed_against") or {}).get("edition")
    return out


def _draft_analytics(d: Mapping) -> dict:
    an = d["analytics"]
    if an.get("status") == "complete":
        return {k: _compact_eval(v) for k, v in an["perspectives"].items()}
    return an


def _submission_meta(s: Mapping) -> dict:
    out = {k: s.get(k) for k in ("submission_version", "submitted_at",
                                 "newer_edition_available", "locked", "versions")}  # fmt: skip
    out["edition"] = (s.get("edition") or {}).get("edition")
    out["recorded"] = s["recorded"]
    return out


def _reconstructed(s: Mapping, *, accumulators: bool) -> dict:
    rec = s.get("reconstruction") or {}
    if not rec.get("available"):
        return {"available": False, "reason": rec.get("reason")}
    return {"verified_within": rec["verified_within"],
            **{k: _compact_eval(v, accumulators=accumulators)
               for k, v in rec["perspectives"].items()}}  # fmt: skip


def _size(x) -> int:
    return len(json.dumps(x, default=str))


SYNTHETIC_PRICES = (
    "synthetic: a development round for evaluation only; its market prices, market "
    "probabilities and value figures are not real market information"
)


def model_view(data: Mapping, part: str = "overview") -> dict:
    """What the conversation receives, within the turn engine's per-result budget: the
    same snapshot, projected. ``overview``: the draft's figures per perspective (with its
    accumulators) and compact per-position rows, plus the submission's recorded and
    reconstructed headline figures; ``draft_detail`` / ``submission_detail``: every row and
    figure of one portfolio. Values are the service's, shown to 6 significant figures, with
    the value classifications made at full precision. Over budget, the overview is reduced
    in named, graded steps (research detail, then the submission summary); the draft's
    figures and its nine per-position rows are never removed, and nothing is cut
    mid-value."""
    if part not in PARTS:
        raise ValueError("part")
    base = {
        "part": part,
        "snapshot": {"fingerprint": data["snapshot"]["fingerprint"][:16],
                     "as_of": data["snapshot"]["as_of"],
                     "calculation_version": data["snapshot"]["calculation_version"]},
        "round": {k: data["round"].get(k) for k in ("code", "status", "deadline_at",
                                                     "rolling_entry")},
    }  # fmt: skip
    if data["round"].get("development"):  # CP9.7 Stage 4B: evaluation rounds only
        base["round"]["market_prices"] = SYNTHETIC_PRICES
    d, s = data["draft"], data.get("submission")
    if part == "overview":
        cfg = data["configuration"]
        base["configuration"] = {
            "version": cfg["version"],
            "buckets": [{k: b[k] for k in ("name", "selections", "credits")} | {
                "market_probability_band": [b["market_probability_band"]["lower"],
                                            b["market_probability_band"]["upper"]]}
                        for b in cfg["buckets"]],
            "nine_fold": cfg["nine_fold"],
            "recovery_threshold_credits": cfg["recovery_threshold_credits"],
        }  # fmt: skip
        rows = [_compact_row(r) for r in d["rows"]]
        base["draft"] = _draft_meta(d) | {"analytics": _draft_analytics(d), "selections": rows}
        base["row_keys"] = ROW_KEYS
        base["entry_state"] = data.get("entry_state")
        base["submission"] = None if s is None else _submission_meta(s) | {
            "reconstructed": _reconstructed(s, accumulators=False)}  # fmt: skip
        base["more"] = ("part draft_detail or submission_detail gives every row and figure "
                        "of one portfolio.")  # fmt: skip
        out = _r(base)
        # graded reductions, in order, only while over budget; the per-position rows and the
        # draft's figures are never removed, and every reduction is named in "reduced"
        steps = (
            ("research_status_only", "research per row reduced to its status: full research "
             "coverage is in part draft_detail", _research_status_only),
            ("submission_headline_only", "submission figures reduced to recorded and "
             "reconstructed headlines: everything is in part submission_detail",
             _submission_headline_only),
            ("submission_summary_omitted", "submission summary left out: use part "
             "submission_detail", _submission_omitted),
        )  # fmt: skip
        for code, note, step in steps:
            if _size(out) <= BUDGET:
                break
            step(out)
            out.setdefault("reduced", []).append({"what": code, "note": note})
        return out
    if part == "draft_detail":
        base["draft"] = _draft_meta(d) | {
            "analytics_status": d["analytics"].get("status"),
            "rows": [_compact_row(r) | {k: r[k] for k in ("competition", "kickoff")
                                        if k in r} | ({"model_fair_odds":
                                        r["model"].get("fair_odds")} if "model" in r else {})
                     for r in d["rows"]]}  # fmt: skip
        if d["analytics"].get("status") != "complete":
            base["draft"]["partial"] = d["analytics"]
        base["row_keys"] = ROW_KEYS
    else:
        base["entry_state"] = data.get("entry_state")
        if s is not None:
            base["submission"] = _submission_meta(s) | {
                "rows": [_compact_row(r) for r in s["rows"]],
                "reconstructed": _reconstructed(s, accumulators=True),
                "note": s["note"]}  # fmt: skip
            base["row_keys"] = ROW_KEYS
        else:
            base["submission"] = None
    out = _r(base)
    if _size(out) > BUDGET:  # bounded by construction (tested); named if it ever applies
        _research_status_only(out)
        out.setdefault("reduced", []).append({
            "what": "research_status_only",
            "note": "research per row reduced to its status in this part"})  # fmt: skip
    return out


def _rows_of(out: dict) -> list:
    return [*((out.get("draft") or {}).get("selections") or ()),
            *((out.get("draft") or {}).get("rows") or ()),
            *((out.get("submission") or {}).get("rows") or ())]  # fmt: skip


def _research_status_only(out: dict) -> None:
    for r in _rows_of(out):
        if isinstance(r.get("research"), dict):
            r["research"] = "available"


def _submission_headline_only(out: dict) -> None:
    s = out.get("submission")
    if not s:
        return
    rec = s.get("reconstructed") or {}
    for k, v in list(rec.items()):
        if isinstance(v, dict) and "all_nine_win" in v:
            rec[k] = {x: v[x] for x in ("label", "all_nine_win", "recover_allocation_or_more",
                                        "composition") if x in v}  # fmt: skip


def _submission_omitted(out: dict) -> None:
    if out.get("submission"):
        out["submission"] = {"omitted": True, "use": "submission_detail"}


def fingerprint(parts: Mapping) -> str:
    """The snapshot's identity: what it was built from (draft version, review fingerprint,
    edition, submission), so a later snapshot with a different fingerprint describes a
    different portfolio state."""
    blob = json.dumps(parts, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(f"{SNAPSHOT_VERSION}:{blob}".encode()).hexdigest()


__all__ = [
    "ASSUMPTIONS",
    "OUTCOMES_DISTINCT",
    "PARTS",
    "PERSPECTIVES",
    "SAVED_ONLY",
    "SNAPSHOT_VERSION",
    "TOLERANCE",
    "config_info",
    "draft_section",
    "evaluation",
    "fingerprint",
    "model_view",
    "normalise_view",
    "partial",
    "plain",
    "reconstruct",
    "selection_analytics",
    "submission_section",
]
