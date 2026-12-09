"""Offline replay of a sealed research proposal (P9-C2A-R7-REPLAY).

Evaluation only: reads a C2a report JSON (for example ``c2a-fixture1557515.json``),
rebuilds the validator inputs from the sealed record alone (research time, kickoff,
baseline, grounding, application-observed provider timing and the proposal, including a
rejected proposal kept as a diagnostic) and validates the **unchanged** proposal with the
validator importable from ``--src`` (default: this package). Nothing is written to a
database, nothing is resealed, the sealed status is never changed, no provider or network
is used and no evidence is added or altered.

Use it twice: once with ``--src`` pointing at an untouched copy of the original code (it
must reproduce the sealed outcome exactly), and once with the corrected code (the actual
result is reported, whatever it is). When the replayed proposal is accepted in State A or
B, the deterministic probabilities of the replayed final estimated goals are given for
review only (Goal Model ``markets``; no market prices; never applied to Your View).

    python -I src/diski9/research_eval/replay.py REPORT.json --sha256 HEX [--src DIR]
        [--out RESULT.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from decimal import Decimal

LABEL = (
    "offline evaluation of a sealed proposal; not a research run; not sealed; "
    "not accepted research; not applicable to Your View"
)


def load_report(path: str, sha256: str) -> dict:
    """The report, refused unless its SHA-256 equals the expected value."""
    with open(path, "rb") as fh:
        data = fh.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha256.lower():
        raise SystemExit(f"report checksum {got} does not equal the expected {sha256}")
    return json.loads(data)


def _pairs(items) -> list[list[str]]:
    return sorted([r["code"], r["where"]] if isinstance(r, dict) else [r.code, r.where]
                  for r in items)  # fmt: skip


def sealed_outcome(report: dict) -> dict:
    rec = report["sealed_record"]
    return {
        "kind": rec["outcome_kind"],
        "reasons": _pairs(rec["reasons"]),
        "flags": _pairs(rec["flags"]),
        "excluded": _pairs(rec["excluded"]),
        "findings": sorted(f["id"] for f in rec["findings"]),
    }


def replay(report: dict, *, recover: bool = False, raw=None) -> dict:
    """Validate the sealed proposal again with the importable validator. ``recover``
    applies the new-research recovery step (P9-C2A-RELIABILITY) as live research would."""
    from diski9.backend.repositories.match_research import _baseline
    from diski9.match_research import calculation, policy
    from diski9.match_research.contracts import ResearchContext
    from diski9.match_research.grounding import Grounding
    from diski9.match_research.provider import ObservedTiming
    from diski9.match_research.validation import validate

    rec = report["sealed_record"]
    fx = report["fixture"]
    t = datetime.fromisoformat
    ctx = ResearchContext(
        rec["fixture_id"],
        fx["home_team"],
        fx["away_team"],
        t(rec["kickoff_at"]),
        t(rec["as_of"]),
        _baseline(rec["baseline"]),
    )
    timing = rec["timing"]
    observed = ObservedTiming(t(timing["provider_request_started_at"]),
                              t(timing["provider_response_received_at"]))  # fmt: skip
    if raw is None:  # an invalid run: pass the operator-local original response as ``raw``
        raw = rec.get("proposal") or rec["rejected_proposal_diagnostic"]["proposal"]
    out = validate(
        raw,
        ctx,
        # runs sealed before P9-C2A-R10 recorded no grounding when the output was invalid
        grounding=Grounding.from_record(rec["grounding"]) if "grounding" in rec else None,
        observed=observed,
        recover=recover,
    )
    result = {
        "kind": out.kind,
        "recovery": out.recovery,
        "reasons": _pairs(out.reasons),
        "flags": _pairs(out.flags),
        "excluded": _pairs(out.excluded),
        "findings": sorted(f.id for f in out.findings),
        "policy_version": policy.POLICY_VERSION,
        "values": None,
        "finals": None,
        "probabilities": None,
    }
    p = out.proposal
    if out.kind == "proposal_accepted" and p is not None and ctx.baseline.state in ("A", "B"):
        from diski9.screener import goal_model

        base = ctx.baseline.estimated_goals
        vals = p.values()
        fin = calculation.finals(base, vals)
        result["values"] = {k: {s: str(v[s]) for s in v} for k, v in vals.items()}
        result["finals"] = {s: str(fin[s].final) for s in fin}

        def probs(h, a):
            pr = goal_model.markets(float(Decimal(h)), float(Decimal(a)))
            return {k: round(v, 4) for k, v in sorted(pr.items())}

        result["probabilities"] = {
            "basis": "Goal Model markets() of the estimated goals; review only; no market "
            "prices; never applied",
            "goal_model_version": goal_model.GOAL_MODEL_VERSION,
            "baseline": {
                "home": str(base["home"]),
                "away": str(base["away"]),
                "markets": probs(base["home"], base["away"]),
            },  # fmt: skip
            "replayed": {
                "home": result["finals"]["home"],
                "away": result["finals"]["away"],
                "markets": probs(result["finals"]["home"], result["finals"]["away"]),
            },  # fmt: skip
        }
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report")
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--src", help="source tree whose diski9 package is validated against")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.src:
        sys.path.insert(0, a.src)
    import diski9

    report = load_report(a.report, a.sha256)
    res = replay(report)
    sealed = sealed_outcome(report)
    keys = ("kind", "reasons", "flags", "excluded", "findings")
    doc = {
        "label": LABEL,
        "report_sha256": a.sha256.lower(),
        "run_id": report["sealed_record"]["run_id"],
        "record_hash": report["outcome"]["record_hash"],
        "sealed_policy_version": report["sealed_record"]["policy_version"],
        "validator_source": diski9.__file__,
        "sealed": sealed,
        "replay": res,
        "reproduces_sealed_outcome": all(res[k] == sealed[k] for k in keys),
    }
    text = json.dumps(doc, indent=1, sort_keys=True)
    if a.out:
        with open(a.out, "x") as fh:  # never overwrite an earlier evaluation
            fh.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
