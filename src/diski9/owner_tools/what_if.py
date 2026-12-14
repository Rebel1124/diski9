"""Read-only hypothetical portfolio comparisons for Lucy (CP9.7 Stage 3b, Workstream B).

``portfolio_what_if``: the owner's saved draft (against the current edition) or confirmed
submission (against its own frozen edition), with **at most two explicitly named
replacements applied together**, compared with the unchanged portfolio on **one**
probability basis. Standing principle (owner, Stage 3b): *Explore alternatives. Explain
trade-offs. Leave the decision with the owner.*

Pure functions over the state :meth:`OwnerTools._portfolio_state` reads in one
REPEATABLE READ, read-only transaction (the Stage 3a snapshot, same fingerprint). Nothing
here reads or writes a database, calls a provider, starts research, mints a token or
persists a scenario; it adds **no mathematics of its own**:

* eligibility: ``structured.assess_outcome`` (market, band, odds rules) and
  ``structured.validate_portfolio(..., pool=edition.outcomes)`` (one selection per
  fixture, bucket sizes, membership of the edition) on the complete hypothetical
  portfolio; a replacement must fall in the replaced selection's own bucket band (the
  bucket is fixed by the market probability; nothing is moved between buckets);
* figures: ``analysis.evaluate_with`` (the exact engine) for both portfolios on the same
  basis, rendered by the Stage 3a ``portfolio.evaluation``; differences are the plain
  subtraction of the two full-precision results, with the direction decided at full
  precision (``EPS``), never from a rounded value;
* both replacements are evaluated **together** as one portfolio (portfolio figures are
  not additive), and every scenario starts from the saved portfolio: there is no chained
  or persistent hypothetical state.

Draft mode uses the current edition for every leg. Submitted mode (addendum D.5) is
historical only: the current side is the Stage 3a reconstruction (recomputed and checked
against the recorded figures within 1e-12), unchanged legs keep their frozen inputs, and
the replacement's odds and probabilities come from the submission's **own** edition -
never current prices or estimates. An invalid scenario returns its issue codes and **no
figures**.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from decimal import Decimal

from diski9.backend.services import review as review_svc
from diski9.challenge import analysis as pa
from diski9.challenge.config import ConfigError, get_config
from diski9.challenge.structured import (  # the challenge layer's market definitions
    MARKET_OUTCOMES,
    ChallengeInputError,
    Market,
    PortfolioValidationError,
    StructuredPortfolio,
    assess_outcome,
    make_outcome,
    validate_portfolio,
)

from . import portfolio as pf_mod

WHAT_IF_VERSION = "portfolio.what_if/1"
KINDS = ("draft", "submission")
BASES = ("market", "model", "your_view")
MAX_REPLACEMENTS = 2  # per scenario (addendum D.5)
MAX_CALLS_PER_TURN = 2  # per conversation turn (addendum D.5; enforced by the registry)
EPS = 1e-12  # a change smaller than this at full precision is "unchanged"
MARKETS = tuple(str(m) for m in Market)
OUTCOMES = tuple(sorted({str(o) for m in Market for o in MARKET_OUTCOMES[m]}))

READ_ONLY_NOTE = (
    "Hypothetical and read only: nothing was saved or changed - not the draft, selections, "
    "stakes, submission, Your View or research - and no research was started. The owner's "
    "actual portfolio is unchanged; only the owner can change it, in the app."
)
NOT_ADDITIVE = (
    "Both replacements were evaluated together as one portfolio. Portfolio figures are not "
    "additive: never split this change into per-replacement effects."
)
HISTORICAL_NOTE = (
    "Historical counterfactual: every figure uses the submission's own frozen edition "
    "(prices and probabilities at the time), never current prices or estimates. It does "
    "not change the submitted portfolio or its recorded result."
)
HISTORICAL_FALLBACK = (
    "Your View for a replacement in a historical comparison: the owner's view of that "
    "selection was not recorded at submission, so the frozen edition's fallback (Diski 9, "
    "else market-implied, else market) is used - not the owner's own view, and never a "
    "current one."
)

ISSUE_TEXT = {
    "invalid_position": "There is no selection at that position in this portfolio.",
    "duplicate_position": "The same position was named twice.",
    "not_in_edition": "That match is not part of the applicable edition.",
    "outcome_not_offered": "That outcome is not offered for this match in the applicable edition.",
    "same_selection": "That is already the selection at this position.",
    "different_bucket": "The replacement's market probability falls in a different "
    "accumulator band from the selection it would replace, so it cannot take that place.",
    "unsupported_market": "That market is not supported by the configuration.",
    "probability_below_range": "The replacement's market probability is below every "
    "accumulator band.",
    "probability_above_range": "The replacement's market probability is above every "
    "accumulator band.",
    "probability_unclassified": "The replacement's market probability falls between the "
    "accumulator bands.",
    "odds_too_few_groups": "The replacement's odds come from too few bookmaker groups.",
    "odds_stale": "The replacement's odds were not verified recently enough for this edition.",
    "odds_missing_timestamp": "The replacement's odds have no verified observation time.",
    "duplicate_fixture": "The portfolio would hold two selections from the same match.",
    "duplicate_outcome": "The portfolio would hold the same selection twice.",
    "bucket_over_capacity": "An accumulator would hold too many selections.",
    "cannot_complete": "The portfolio could not be completed with this change.",
    "incomplete": "The portfolio would not be complete.",
    "not_in_pool": "A selection is not part of the applicable edition.",
    "invalid_input": "A selection's data is not valid.",
}


@dataclasses.dataclass(frozen=True)
class Replacement:
    position: int  # zero-based, as in portfolio_snapshot rows ("pos")
    fixture_id: int
    market: str
    outcome: str

    @property
    def key(self) -> tuple:
        return (self.fixture_id, self.market, self.outcome)


def parse_replacements(items) -> tuple[Replacement, ...]:
    """One or two explicit ``(position, fixture_id, market, outcome)`` replacements;
    anything else (none, more than two, a repeated position, an unknown market or
    outcome, a non-integer) is refused - never coerced."""
    items = list(items or ())
    if not 1 <= len(items) <= MAX_REPLACEMENTS:
        raise ValueError(f"name one or two replacements (at most {MAX_REPLACEMENTS}).")
    out = []
    for it in items:
        try:
            pos, fid, market, outcome = it
        except (TypeError, ValueError):
            raise ValueError(
                "each replacement needs a position, match, market and outcome."
            ) from None
        for v in (pos, fid):
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError("position and fixture must be whole numbers.")
        if pos < 0 or fid <= 0:
            raise ValueError("position or fixture out of range.")
        if market not in MARKETS or outcome not in {str(o) for o in
                                                    MARKET_OUTCOMES[Market(market)]}:  # fmt: skip
            raise ValueError("unknown market or outcome for that market.")
        out.append(Replacement(pos, fid, market, outcome))
    if len({r.position for r in out}) != len(out):
        raise ValueError("the same position was named twice.")
    return tuple(out)


# ------------------------------------------------------------------ helpers
def _issue(pos: int | None, code: str, **extra) -> dict:
    out = {"position": pos, "code": code, "message": ISSUE_TEXT.get(code, code)}
    return out | extra


def _bucket_name(config, code) -> str | None:
    return config.bucket(code).name if code else None


def _delta(a: float, b: float, *, probability: bool) -> dict:
    d = b - a
    out = {"current": a, "hypothetical": b,
           "direction": "higher" if d > EPS else "lower" if d < -EPS else "unchanged"}  # fmt: skip
    if probability:
        out["change_pp"] = d * 100  # percentage points, from full precision
    else:
        out["change_credits"] = d
    return out


PROBABILITIES = ("all_nine_win", "recover_allocation_or_more", "any_payout", "profit",
                 "partial_payout_below_allocation", "no_payout")  # fmt: skip
CREDITS = ("expected_gross_credits", "expected_net_credits")


def _flat(e: Mapping) -> dict:
    h = e["headline"]
    return {"all_nine_win": h["all_nine_win"]["probability"],
            "recover_allocation_or_more": h["recover_allocation_or_more"]["probability"],
            **{k: e[k] for k in PROBABILITIES[2:]}, **{k: e[k] for k in CREDITS}}  # fmt: skip


def differences(cur: Mapping, hyp: Mapping) -> dict:
    """Full-precision differences between two ``portfolio.evaluation`` results on the
    same basis: percentage points for probabilities, credits for expected returns, and
    per accumulator (configured names) the win probability and the payout if won."""
    a, b = _flat(cur), _flat(hyp)
    out = {k: _delta(a[k], b[k], probability=True) for k in PROBABILITIES}
    out |= {k: _delta(a[k], b[k], probability=False) for k in CREDITS}
    accs = []
    for x, y in zip(cur["accumulators"], hyp["accumulators"], strict=True):
        accs.append({
            "name": x["name"], "stake_credits": x["stake_credits"],
            "win_probability": _delta(x["win_probability"], y["win_probability"],
                                      probability=True),
            "combined_odds": {"current": x["combined_odds"], "hypothetical": y["combined_odds"]},
            "payout_if_won_credits": {"current": x["payout_if_won_credits"],
                                      "hypothetical": y["payout_if_won_credits"]},
        })  # fmt: skip
    out["accumulators"] = accs
    out["max_gross_credits"] = {"current": cur["max_gross_credits"],
                                "hypothetical": hyp["max_gross_credits"]}  # fmt: skip
    return out


def _row(o, config, view, snap, *, pos: int, info: Mapping) -> dict:
    """One selection in the Stage 3a compact row shape (same analytics, same keys)."""
    f = snap.fixture(o.fixture_id) if snap is not None else None
    row = {"position": pos, "selection_key": pf_mod._key(o), "status": "ok",
           "fixture_id": o.fixture_id,
           "match": f"{f.home} v {f.away}" if f is not None else None,
           "pick": f"{o.market} {o.outcome}",
           "research_state": pf_mod.STATE_OF_SOURCE.get(info.get("baseline_source"), "C"),
           **pf_mod.selection_analytics(o, config, view)}  # fmt: skip
    out = pf_mod._compact_row(row)
    out.pop("status", None)
    return out


def _evaluate(portfolio: StructuredPortfolio, basis: str, views: Mapping | None, *,
              label: str) -> dict:  # fmt: skip
    cfg = portfolio.config
    if basis == "market":
        prob = pa.market_probability
    elif basis == "model":
        prob = pa.model_probability
    else:
        prob = pf_mod._prob_by_key((o, views[o.key]) for o in portfolio.selections)
    ev = pf_mod._named(pa.evaluate_with(portfolio, prob), cfg)
    extra = {"label": label}
    if basis == "your_view":
        extra["composition"] = pf_mod._composition([views[o.key] for o in portfolio.selections])
    return pf_mod.evaluation(ev, basis, **extra)


def _basis_gate(basis: str, cur: StructuredPortfolio, hyp: StructuredPortfolio,
                cur_views: Mapping | None, hyp_views: Mapping | None) -> dict | None:  # fmt: skip
    """The reason the basis cannot be used on **both** sides, else None. Diski 9 needs a
    model probability for all nine selections on each side (never part-filled with the
    market); Your View needs a recorded probability for every selection on each side."""
    if basis == "model":
        sides = {}
        for name, p in (("current", cur), ("hypothetical", hyp)):
            if not pa.available(p, "model"):
                sides[name] = pa.missing_models(p.selections)
        if sides:
            return {"reason": "model_unavailable", "selections_without_model": sides,
                    "message": "The Diski 9 basis needs an independent model probability "
                    "for every selection on both sides; it is never filled in with market "
                    "probabilities. Use the market or Your View basis instead."}  # fmt: skip
    if basis == "your_view":
        for p, vs in ((cur, cur_views), (hyp, hyp_views)):
            if vs is None or any((vs.get(o.key) or {}).get("probability") is None
                                 for o in p.selections):  # fmt: skip
                return {"reason": "views_not_recorded",
                        "message": "Your View is not recorded for every selection, so the "
                        "Your View basis cannot be used for this comparison."}  # fmt: skip
    return None


def _yv_change(reps, cur_views, hyp_views, old_keys, new_keys, cur_e, hyp_e) -> dict:
    per = []
    for r, ok, nk in zip(reps, old_keys, new_keys, strict=True):
        a, b = cur_views[ok], hyp_views[nk]
        per.append(
            {
                "position": r.position,
                "current_tier": a["tier"],
                "hypothetical_tier": b["tier"],
                "current_source": pa.PERSONAL_SOURCE_LABEL[a["tier"]],
                "hypothetical_source": pa.PERSONAL_SOURCE_LABEL[b["tier"]],
            }
            | ({"historical_fallback": True} if b.get("historical_fallback") else {})
        )
    cc, hc = cur_e["composition"], hyp_e["composition"]
    return {
        "current_composition": cc["summary"],
        "hypothetical_composition": hc["summary"],
        "composition_changed": cc["counts"] != hc["counts"],
        "replacements": per,
        "note": "Your View is a per-selection mixture of sources: where the composition "
        "changes, the two portfolios do not rest on the same kinds of probability. Disclose "
        "it. An adjustment never moves to another match or outcome.",
    }  # fmt: skip


# ------------------------------------------------------------------ scenarios
def _draft(st: Mapping, basis: str, reps) -> dict:
    data = st["data"]
    d = data["draft"]
    if d.get("status") != "complete":
        return {"status": "withheld", "reason": "draft_not_complete",
                "draft_status": d.get("status"),
                "message": "Whole-portfolio comparisons need a complete, valid saved draft "
                "of nine selections; no figures are calculated for a partial one."}  # fmt: skip
    snap, config = st["snap"], st["config"]
    outs = [snap.outcome((s["fixture_id"], s["market"], s["outcome"])) for s in st["parsed"]]
    current = validate_portfolio(outs, snap.snapshot_at, config, pool=snap.outcomes)
    issues, new = [], {}
    fixtures = {int(f.fixture_id) for f in snap.fixtures}
    for r in reps:
        if r.position >= len(outs):
            issues.append(_issue(r.position, "invalid_position"))
            continue
        old = outs[r.position]
        o = snap.outcome(r.key)
        if o is None:
            code = "outcome_not_offered" if r.fixture_id in fixtures else "not_in_edition"
            issues.append(_issue(r.position, code))
            continue
        if o.key == old.key:
            issues.append(_issue(r.position, "same_selection"))
            continue
        a = assess_outcome(o, snap.snapshot_at, config)
        if not a.eligible:
            issues += [_issue(r.position, str(i.code)) for i in a.issues]
            continue
        ob, nb = config.classify(old.market_probability), config.classify(o.market_probability)
        if ob != nb:
            issues.append(_issue(r.position, "different_bucket",
                                 position_bucket=_bucket_name(config, ob),
                                 replacement_bucket=_bucket_name(config, nb)))  # fmt: skip
            continue
        new[r.position] = o
    if issues:
        return _invalid(issues)
    hyp_outs = [new.get(i, o) for i, o in enumerate(outs)]
    try:
        hyp = validate_portfolio(hyp_outs, snap.snapshot_at, config, pool=snap.outcomes)
    except PortfolioValidationError as exc:
        return _invalid(_codes(exc))
    mv, fits = st["model_version"], st["fits"]
    cur_views = hyp_views = None
    if basis == "your_view":
        vbk = st["views_by_key"]
        cur_views = {o.key: pf_mod.normalise_view((vbk.get(pf_mod._key(o)) or {}).get("record"))
                     for o in outs}  # fmt: skip
        hyp_views = dict(cur_views)
        for o in new.values():
            rec = review_svc.view_record(st["alt_views"].get(int(o.fixture_id)), o, mv, snap,
                                         fits)["record"]  # fmt: skip
            hyp_views[o.key] = pf_mod.normalise_view(rec)
    gate = _basis_gate(basis, current, hyp, cur_views, hyp_views)
    if gate:
        return {"status": "withheld", **gate}
    label = "current edition, saved draft"
    cur_e = _evaluate(current, basis, cur_views, label=label)
    hyp_e = _evaluate(hyp, basis, hyp_views, label="hypothetical: " + label)
    info = {}
    for o in (*[outs[r.position] for r in reps], *new.values()):
        info[pf_mod._key(o)] = {"baseline_source":
                                review_svc.baseline_parts(o, mv, snap, fits)[0]}  # fmt: skip
    changes = []
    for r in reps:
        old, o = outs[r.position], new[r.position]
        changes.append({
            "position": r.position,
            "bucket": _bucket_name(config, config.classify(old.market_probability)),
            "replaced": _row(old, config, (cur_views or {}).get(old.key) or _view_of(st, old),
                             snap, pos=r.position, info=info[pf_mod._key(old)]),
            "replacement": _row(o, config, (hyp_views or {}).get(o.key) or _alt_view(st, o),
                                snap, pos=r.position, info=info[pf_mod._key(o)]),
        })  # fmt: skip
    out = _valid(cur_e, hyp_e, changes, config)
    if basis == "your_view":
        out["your_view_sources"] = _yv_change(
            reps, cur_views, hyp_views, [outs[r.position].key for r in reps],
            [new[r.position].key for r in reps], cur_e, hyp_e)  # fmt: skip
    out["edition"] = (d.get("reviewed_against") or {}).get("edition")
    return out


def _view_of(st, o):
    return pf_mod.normalise_view((st["views_by_key"].get(pf_mod._key(o)) or {}).get("record"))


def _alt_view(st, o):
    rec = review_svc.view_record(st["alt_views"].get(int(o.fixture_id)), o,
                                 st["model_version"], st["snap"], st["fits"])["record"]  # fmt: skip
    return pf_mod.normalise_view(rec)


def _submission(st: Mapping, basis: str, reps) -> dict:
    data = st["data"]
    sub = st["sub"]
    if sub is None or data.get("submission") is None:
        return {"status": "withheld", "reason": "no_submission",
                "entry_state": data.get("entry_state"),
                "message": "There is no active confirmed submission for this round."}  # fmt: skip
    sels, views = st["sub_selections"], st["sub_views"]
    current, outs, reason = pf_mod.reconstruct(sub, sels, views)
    if current is None:
        return {"status": "withheld", "reason": reason,
                "message": "The submission's recorded figures cannot be reproduced exactly "
                "(engine, configuration or reproduction check), so no historical comparison "
                "is calculated."}  # fmt: skip
    hsnap = st["sub_snap"]
    if hsnap is None:
        return {"status": "withheld", "reason": "historical_edition_unavailable",
                "message": "The submission's own edition does not verify, so its prices "
                "for a replacement cannot be established."}  # fmt: skip
    try:
        config = get_config(sub["config_version"])
    except ConfigError:
        return {"status": "withheld", "reason": "config_unknown"}
    issues, new = [], {}
    fixtures = {int(f.fixture_id) for f in hsnap.fixtures}
    for r in reps:
        if r.position >= len(outs):
            issues.append(_issue(r.position, "invalid_position"))
            continue
        old = outs[r.position]
        o = hsnap.outcome(r.key)
        if o is None:
            code = "outcome_not_offered" if r.fixture_id in fixtures else "not_in_edition"
            issues.append(_issue(r.position, code))
            continue
        if o.key == old.key:
            issues.append(_issue(r.position, "same_selection"))
            continue
        a = assess_outcome(o, hsnap.snapshot_at, config)
        if not a.eligible:
            issues += [_issue(r.position, str(i.code)) for i in a.issues]
            continue
        recorded = sels[r.position]["bucket"]  # the recorded bucket is authoritative
        nb = config.classify(o.market_probability)
        if nb != recorded:
            issues.append(_issue(r.position, "different_bucket",
                                 position_bucket=_bucket_name(config, recorded),
                                 replacement_bucket=_bucket_name(config, nb)))  # fmt: skip
            continue
        new[r.position] = o
    if issues:
        return _invalid(issues)
    # eligibility of the complete hypothetical portfolio, on the edition's own outcomes
    live = []
    for i, o in enumerate(outs):
        x = new.get(i) or hsnap.outcome(o.key)
        if x is None:
            return {"status": "withheld", "reason": "historical_edition_mismatch",
                    "message": "A submitted selection is not in the submission's own "
                    "edition, so the historical portfolio cannot be validated."}  # fmt: skip
        live.append(x)
    try:
        validate_portfolio(live, hsnap.snapshot_at, config, pool=hsnap.outcomes)
    except PortfolioValidationError as exc:
        return _invalid(_codes(exc))
    # evaluation inputs: frozen legs unchanged; replacements from the submission's edition,
    # built exactly as the frozen legs are (make_outcome on odds and probabilities)
    try:
        frozen_new = {i: make_outcome(int(o.fixture_id), str(o.market), str(o.outcome),
                                      float(o.market_probability),
                                      Decimal(str(o.reference_odds)), o.model_probability,
                                      0, None)
                      for i, o in new.items()}  # fmt: skip
    except ChallengeInputError:
        return {"status": "withheld", "reason": "historical_inputs_unavailable",
                "message": "The replacement's historical odds or probability are not "
                "usable."}  # fmt: skip
    hyp_outs = [frozen_new.get(i, o) for i, o in enumerate(outs)]
    groups = {c: [] for c in config.bucket_codes}
    for s, o in zip(sels, hyp_outs, strict=True):
        groups[s["bucket"]].append(o)
    hyp = StructuredPortfolio(config, sub.get("edition_as_of"),
                              tuple(tuple(groups[c]) for c in config.bucket_codes))  # fmt: skip
    mv, fits = sub["model_version"] or "", {}
    cur_views = hyp_views = None
    if basis == "your_view" and len(views) == len(sels):
        cur_views = {o.key: pf_mod.normalise_view(views.get(i)) for i, o in enumerate(outs)}
        hyp_views = {o.key: cur_views[o.key] for o in outs}
        for i, o in new.items():
            rec = review_svc.view_record(None, o, mv, hsnap, fits)["record"]
            v = pf_mod.normalise_view(rec) or {}
            hyp_views[frozen_new[i].key] = v | {"historical_fallback": True}
    gate = _basis_gate(basis, current, hyp, cur_views, hyp_views)
    if gate:
        return {"status": "withheld", **gate}
    label = f"historical: submission edition {sub['edition']}, frozen inputs"
    cur_e = _evaluate(current, basis, cur_views, label=label + " (recorded figures reproduced)")
    hyp_e = _evaluate(hyp, basis, hyp_views, label="hypothetical: " + label)
    changes = []
    for r in reps:
        i = r.position
        old, o = outs[i], frozen_new[i]
        ov = (cur_views or {}).get(old.key) or pf_mod.normalise_view(views.get(i))
        nv = (hyp_views or {}).get(o.key) or (
            pf_mod.normalise_view(review_svc.view_record(None, new[i], mv, hsnap, fits)["record"])
            or {}
        ) | {"historical_fallback": True}
        changes.append({
            "position": i,
            "bucket": _bucket_name(config, sels[i]["bucket"]),
            "replaced": _row(old, config, ov, hsnap, pos=i, info={
                "baseline_source": (ov or {}).get("baseline_source")}),
            "replacement": _row(o, config, nv, hsnap, pos=i, info={
                "baseline_source": review_svc.baseline_parts(new[i], mv, hsnap, fits)[0]}),
        })  # fmt: skip
    out = _valid(cur_e, hyp_e, changes, config)
    out["historical"] = {"edition": sub["edition"], "edition_as_of": sub.get("edition_as_of"),
                         "current_side_reproduces_recorded_within": pf_mod.TOLERANCE,
                         "note": HISTORICAL_NOTE}  # fmt: skip
    if basis == "your_view":
        out["your_view_sources"] = _yv_change(
            reps, cur_views, hyp_views, [outs[r.position].key for r in reps],
            [frozen_new[r.position].key for r in reps], cur_e, hyp_e)  # fmt: skip
        out["your_view_sources"]["historical_fallback_note"] = HISTORICAL_FALLBACK
    return out


def _codes(exc: PortfolioValidationError) -> list[dict]:
    seen, out = set(), []
    for i in exc.issues:
        code = str(i.code)
        if code not in seen:
            seen.add(code)
            out.append(_issue(None, code))
    return out


def _invalid(issues: Sequence[dict]) -> dict:
    return {"status": "invalid", "issues": list(issues),
            "message": "Not a valid portfolio under the existing rules, so no figures are "
            "calculated. Nothing is substituted; the owner may name another eligible "
            "selection."}  # fmt: skip


def _valid(cur_e, hyp_e, changes, config) -> dict:
    return {
        "status": "valid",
        "changes": changes,
        "current": cur_e,
        "hypothetical": hyp_e,
        "differences": differences(cur_e, hyp_e),
        "recovery_threshold_credits": str(config.recovery_target),
        "allocation": {"total_credits": config.total_credits,
                       "unchanged": "stakes, allocation and bucket sizes are unchanged"},
        "note": NOT_ADDITIVE,
    }  # fmt: skip


def compare(st: Mapping, *, kind: str, basis: str, replacements, based_on: str | None = None
            ) -> dict:  # fmt: skip
    """The comparison (full precision; the service result). ``based_on``: the snapshot
    fingerprint (or its first 16 characters) of the review the owner is discussing; when it
    differs the result says the saved portfolio has changed since."""
    if kind not in KINDS or basis not in BASES:
        raise ValueError("kind or basis")
    data = st["data"]
    snap = data["snapshot"]
    head = {
        "version": WHAT_IF_VERSION,
        "kind": "hypothetical_comparison",
        "portfolio": kind,
        "basis": basis,
        "basis_meaning": pf_mod.PERSPECTIVES[basis],
        "snapshot": {"fingerprint": snap["fingerprint"], "as_of": snap["as_of"],
                     "calculation_version": snap["calculation_version"]},
        "baseline": ({"draft_version": data["draft"].get("draft_version"),
                      "saved_at": data["draft"].get("saved_at")} if kind == "draft" else
                     {"submission_version": (data.get("submission") or {}).get(
                         "submission_version")}),
        "requested": [dataclasses.asdict(r) for r in replacements],
    }  # fmt: skip
    if based_on:
        b = based_on.strip().lower()
        if len(b) >= 8:
            changed = not snap["fingerprint"].startswith(b)
            head["portfolio_changed_since_review"] = changed
            if changed:
                head["changed_note"] = (
                    "The saved portfolio has changed since the review being discussed: this "
                    "comparison uses the current saved version. Say so; never combine it with "
                    "figures from the earlier review.")  # fmt: skip
    body = (_draft if kind == "draft" else _submission)(st, basis, tuple(replacements))
    return head | body


# ------------------------------------------------------------------ conversation projection
BUDGET = pf_mod.BUDGET


def _compact_side(e: Mapping) -> dict:
    out = pf_mod._compact_eval(e)
    out["max_gross_credits"] = e["max_gross_credits"]
    return out


def model_view(result: Mapping) -> dict:
    """What the conversation receives: the same comparison, values to 6 significant figures
    (differences and directions computed at full precision first), within the turn
    engine's per-result budget. The essentials - scenario, basis, both portfolios' figures
    and the differences - are never removed; over budget, only the echo of the request and
    the basis description are shortened, and the reduction is named."""
    out = {k: v for k, v in result.items() if k not in ("current", "hypothetical")}
    out["snapshot"] = dict(result["snapshot"]) | {
        "fingerprint": result["snapshot"]["fingerprint"][:16]
    }
    if result.get("status") == "valid":
        out["current"] = _compact_side(result["current"])
        out["hypothetical"] = _compact_side(result["hypothetical"])
        out["how_to_read"] = (
            "differences.*.direction was decided at full precision: use it, never the rounded "
            "values, to say whether something rose or fell. change_pp is percentage points; "
            "change_credits is credits. A higher payout if won is not a higher expected "
            "return; any_payout is not recovery; recovery is not profit.")  # fmt: skip
    view = pf_mod._r(out)
    if pf_mod._size(view) > BUDGET:  # bounded by construction (tested); named if it applies
        view.pop("requested", None)
        view["basis_meaning"] = view["basis"]
        view.setdefault("reduced", []).append(
            {"what": "request_echo_omitted",
             "note": "the request echo and the basis description were shortened; every "
             "figure, difference and replacement is complete"})  # fmt: skip
    return view


__all__ = [
    "BASES",
    "KINDS",
    "MAX_CALLS_PER_TURN",
    "MAX_REPLACEMENTS",
    "WHAT_IF_VERSION",
    "Replacement",
    "compare",
    "differences",
    "model_view",
    "parse_replacements",
]
