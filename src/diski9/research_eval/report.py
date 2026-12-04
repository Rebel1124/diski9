"""Readable offline evaluation report for one sealed research run (CP9.5-C1).

Built only from the sealed run record (and, optionally, its ledger rows): fixture,
baseline state and provenance, findings grouped by the five categories, sources with
dates and grounding basis, proposed adjustments with rationale and zero reasons, the
validation outcome and warnings, deterministic adjusted goals and probabilities (State A
or B accepted proposals only) and duration and usage. State C shows qualitative findings
only. This is an evaluation artefact, not the Lucy workspace or presenter UI; it never
shows market prices, EV or edge (none exist in a research record)."""

from __future__ import annotations

from decimal import Decimal

from diski9.match_research import calculation
from diski9.match_research.contracts import parse_proposal
from diski9.match_research.framework import CATEGORIES, CONTEXT_KEY, CONTEXT_LABEL, RESEARCH_KEYS

CATEGORY_LABELS = {k: label for k, label, _ in CATEGORIES}

PCT = ("home", "draw", "away", "btts_yes", "over")
NOTE = ("Validation checks structure, evidence rules and arithmetic only. It does not "
        "establish that claims are true or that adjustment sizes are right. Grounding shows "
        "a URL was reported by the provider's search, not that it supports the claim.")  # fmt: skip


def _label(key: str) -> str:
    return CONTEXT_LABEL if key == CONTEXT_KEY else CATEGORY_LABELS.get(key, key)


def _money(x) -> str:
    return f"US${Decimal(str(x)):.4f}"


def render(run, *, ledger_rows: list[dict] | None = None, title: str | None = None) -> str:
    rec = run.record
    b = rec["baseline"]
    ctx = run.context
    lines = [f"# {title or 'Research evaluation report'}", "",
             f"**Fixture:** {ctx.home_team} v {ctx.away_team} (id {rec['fixture_id']}), "
             f"kickoff {rec['kickoff_at']}",
             f"**Run:** {rec['run_id']} | status **{rec['status']}** | outcome "
             f"**{rec['outcome_kind']}** | origin {rec['origin']}",
             f"**Baseline:** State {b['state']} - {b.get('label') or 'none'}"]  # fmt: skip
    if b.get("estimated_goals"):
        eg = b["estimated_goals"]
        lines.append(f"**Starting estimated goals:** home {eg['home']}, away {eg['away']}")
    prov = []
    if b.get("model_version"):
        prov.append(f"Goal Model {b['model_version']}, parameters {b['model_params_hash']}")
    if b.get("stamp"):
        prov.append(f"stamp `{b['stamp']}`")
    if b.get("information_cutoff"):
        prov.append(f"information cutoff {b['information_cutoff']}")
    if b.get("observation_window_end"):
        prov.append(f"observation window end {b['observation_window_end']}")
    if prov:
        lines.append("**Provenance:** " + "; ".join(prov))
    lines += [f"**Methodology / policy:** {rec['methodology_version']} / {rec['policy_version']}",
              "", f"> {NOTE}", ""]  # fmt: skip

    raw = rec.get("proposal") or (rec.get("rejected_proposal_diagnostic") or {}).get("proposal")
    proposal = parse_proposal(raw) if raw else None
    usable = {f["id"] for f in rec.get("findings", [])}
    excluded = {r["where"].split(".", 1)[1]: r["code"] for r in rec.get("excluded", [])
                if r["where"].startswith("evidence.")}  # fmt: skip
    bases = {(s["evidence_id"], s["index"]): s["basis"]
             for s in (rec.get("grounding") or {}).get("evidence_sources", [])}  # fmt: skip

    lines.append("## Findings by category")
    if proposal is None:
        lines += ["", "No findings (the research failed or produced no usable output)."]
    else:
        for key in RESEARCH_KEYS:
            items = [e for e in proposal.evidence if key in e.categories]
            cat = proposal.category(key)
            lines += ["", f"### {_label(key)}"]
            if b["state"] != "C" and rec["status"] == "succeeded":
                for side in ("home", "away"):
                    v = cat.value(side)
                    zr = cat.zero_reason_home if side == "home" else cat.zero_reason_away
                    lines.append(f"- **{side}:** {v:+.2f}" + (f" (zero: {zr})" if zr else ""))
                for f in cat.effects:
                    lines.append(f"  - effect {f.side} {f.value:+.2f} via {f.mechanism} "
                                 f"[{', '.join(f.evidence_ids)}]: {f.incremental_justification}"
                                 + (f"; market: {f.market_assessment} - {f.market_rationale}"
                                    if f.market_assessment else ""))  # fmt: skip
                lines.append(f"- rationale: {cat.rationale}")
            for e in items:
                status = ("usable" if e.id in usable
                          else f"withheld ({excluded.get(e.id, 'not usable')})")  # fmt: skip
                lines.append(f"- **{e.id}** [{e.evidence_class}, tier {e.credibility_tier}, "
                             f"{status}] {e.claim}")  # fmt: skip
                for i, s in enumerate(e.sources):
                    basis = bases.get((e.id, i), "not recorded")
                    lines.append(f"  - {s.publisher} ({s.publisher_type}) - published "
                                 f"{s.published_at or 'not stated'}; grounding: {basis}; "
                                 f"{s.url}")  # fmt: skip
            if not items:
                lines.append("- no evidence")

    lines += ["", "## Validation"]
    for r in rec.get("reasons", []):
        lines.append(f"- reason `{r['code']}` ({r['where']}): {r['text']}")
    for f in rec.get("flags", []):
        lines.append(f"- warning `{f['code']}` ({f['where']}): {f['text']}")
    if not rec.get("reasons") and not rec.get("flags"):
        lines.append("- no reasons or warnings")
    g = rec.get("grounding")
    if g:
        lines.append(
            f"- grounding metadata: {g['metadata_status']} ({g['searches']} searches, "
            f"{len(g['consulted'])} consulted URLs; completeness not guaranteed)"
        )
    me = rec.get("market_exposure")
    if me:
        lines.append(
            f"- market exposure: action {me['action']}, categories "
            f"{', '.join(me['categories']) or 'none'} (best-effort detection)"
        )
    if rec.get("failure"):
        f = rec["failure"]
        lines.append(f"- failure at {f.get('stage')}: {f.get('reason')} ({f.get('reason_text')})")

    lines += ["", "## Deterministic calculation"]
    if b["state"] == "C":
        lines.append("State C: qualitative findings only; no numbers are calculated.")
    elif rec["outcome_kind"] == "proposal_accepted" and proposal is not None:
        pv = calculation.preview(ctx.baseline, proposal.values())
        for side, sp in pv.sides.items():
            lines.append(f"- {side}: {sp.base} -> **{sp.final}** (context {sp.context:+.2f}, "
                         f"factors {sp.categories:+.2f})")  # fmt: skip
        lines.append("- probabilities (baseline -> proposed scenario): " + ", ".join(
            f"{k} {pv.baseline_probabilities[k]:.1%} -> {pv.probabilities[k]:.1%}"
            for k in PCT if k in pv.probabilities))  # fmt: skip
        lines.append("- a proposed scenario only; nothing is applied (application is CP9.7)")
    else:
        lines.append("Not calculated: no accepted numerical proposal.")

    t = rec["timing"]
    lines += ["", "## Duration and usage",
              f"- requested {t['requested_at']}, completed {t['completed_at']} "
              f"({t['elapsed_s']} s)"]  # fmt: skip
    if t.get("provider_request_started_at"):
        lines.append(f"- provider request {t['provider_request_started_at']} -> "
                     f"{t.get('provider_response_received_at') or t.get('provider_ended_at')} "
                     "(application-observed)")  # fmt: skip
    u = rec.get("usage") or {}
    if u:
        lines.append("- reported units: " + ", ".join(f"{k} {v}" for k, v in sorted(u.items())))
    for row in ledger_rows or []:
        units = row["units"]
        lines.append(f"- ledger {row['operation']} {units.get('kind')} "
                     f"({units.get('charge_basis', 'reservation')}): estimated "
                     f"{_money(row['estimated_usd'])}, cap-relevant "
                     f"{_money(row['cap_relevant_usd'])} (application estimate, not an "
                     "invoice)")  # fmt: skip
    return "\n".join(lines) + "\n"


__all__ = ["render"]
