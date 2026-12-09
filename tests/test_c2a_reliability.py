"""C2a reliability refinement (P9-C2A-RELIABILITY): recovery of research output with
individually invalid evidence, full revalidation, materiality limits, recovery records and
failed-response diagnostics. Offline and deterministic."""

from __future__ import annotations

import copy
import json
import os
import stat
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from diski9.match_research import recovery
from diski9.match_research.contracts import Reason
from diski9.match_research.lifecycle import record_shape_problems
from diski9.match_research.provider import ObservedTiming
from diski9.match_research.validation import Outcome, validate
from diski9.research_eval import c2a
from diski9.research_eval import structured_examples as X

from .test_match_research_lifecycle import finished


def _base(*, v1=False):
    raw, ctx, _ = X.case("A", v1=v1)
    start = ctx.as_of + timedelta(seconds=1)
    return raw, ctx, ObservedTiming(start, start + timedelta(minutes=3))


def _ev(raw, eid):
    return next(e for e in raw["evidence"] if e["id"] == eid)


def _cat(raw, key):
    return next(c for c in raw["categories"] if c["key"] == key)


def _cov(raw, factor, side):
    return next(
        c
        for c in raw["structured_findings"]["coverage"]
        if c["factor"] == factor and c["side"] == side
    )


def _v(raw, ctx, obs, **kw):
    return validate(raw, ctx, observed=obs, recover=True, **kw)


def _actions(o):
    return [r["action"] for r in (o.recovery or {}).get("repairs", [])]


# ------------------------------------------------------------- recovery paths
def test_r9_shape_uncited_item_without_sources_is_recovered_with_values_unchanged():
    raw, ctx, obs = _base()
    _ev(raw, "e2")["sources"] = []  # cited only by coverage, as R8's E11 was
    original = copy.deepcopy(raw)
    assert validate(raw, ctx, observed=obs).kind == "output_invalid"  # recovery is opt-in
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted" and o.actionable
    assert raw == original  # the original output is never mutated
    rc = o.recovery
    assert rc["status"] == "recovered" and rc["schema"] == recovery.RECOVERY_SCHEMA
    assert rc["original"]["outcome_kind"] == "output_invalid"
    assert rc["original"]["output"] == recovery.output_digest(original)
    assert rc["recovered_output"]["sha256"] != rc["original"]["output"]["sha256"]
    assert rc["removed_effects"] == 0 and rc["excluded_evidence"] == ["e2"]
    removed = next(r for r in rc["repairs"] if r["action"] == "evidence_removed")
    assert removed["removed"]["id"] == "e2" and removed["reason"].startswith("invalid_evidence")
    assert "e2" not in {e.id for e in o.proposal.evidence}
    assert o.proposal.values() == validate(X.case("A")[0], ctx, observed=obs).proposal.values()
    assert "recovered_output" in o.flag_codes()


def test_cited_invalid_item_removes_its_effect_recalculates_and_downgrades_coverage():
    raw, ctx, obs = _base()
    _ev(raw, "e1")["sources"] = []
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    squad = o.proposal.category("squad")
    assert squad.home == Decimal("0.10") and [f.evidence_ids for f in squad.effects] == [("e3",)]
    assert {"effect_removed", "value_recalculated", "coverage_downgraded"} <= set(_actions(o))
    cov = next(
        c
        for c in o.proposal.structured_findings.coverage
        if c.factor == "availability" and c.side == "home"
    )
    assert cov.status == "insufficient_evidence" and "e1" in cov.note
    # the dependent narrative no longer carries the unsupported claim
    assert "Home striker out" not in squad.rationale and "Removed in recovery" in squad.rationale
    assert o.recovery["removed_effects"] == 1


def test_citation_dropped_only_when_remaining_evidence_supports_the_effect():
    raw, ctx, obs = _base()
    twin = copy.deepcopy(_ev(raw, "e1")) | {"id": "e9"}
    raw["evidence"].append(twin)
    _cat(raw, "squad")["effects"][0]["evidence_ids"] = ["e1", "e9"]
    _cov(raw, "availability", "home")["evidence_ids"] = ["e1", "e9"]
    _ev(raw, "e1")["sources"] = []
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    assert "citation_removed" in _actions(o) and "effect_removed" not in _actions(o)
    assert o.proposal.category("squad").home == Decimal("-0.05")  # unchanged value
    assert o.proposal.category("squad").effects[0].evidence_ids == ("e9",)


@pytest.mark.parametrize(
    "mutate, because",
    [
        # the effect's own reasoning names the dropped item
        (
            lambda f, twin: f.update(incremental_justification="e1 is new information"),
            "reasoning names",
        ),
        # the dropped item was stronger than anything left (magnitude basis)
        (lambda f, twin: twin.update(evidence_class="credible_report"), "stronger"),
        # nothing left concerns the effect's side (direction and attribution)
        (lambda f, twin: twin.update(team="away"), "concerns"),
    ],
)
def test_effect_removed_when_support_cannot_be_established(mutate, because):
    raw, ctx, obs = _base()
    twin = copy.deepcopy(_ev(raw, "e1")) | {"id": "e9"}
    raw["evidence"].append(twin)
    eff = _cat(raw, "squad")["effects"][0]
    eff["evidence_ids"] = ["e1", "e9"]
    mutate(eff, twin)
    _ev(raw, "e1")["sources"] = []
    o = _v(raw, ctx, obs)
    removed = [r for r in o.recovery["repairs"] if r["action"] == "effect_removed"]
    assert removed and because in removed[0]["because"]


def test_validator_excluded_evidence_cited_by_an_effect_is_recovered():
    raw, ctx, obs = _base()
    # published after the research time: excluded by the validator, so the effect citing
    # it (and the coverage relying on it) is rejected without recovery
    _ev(raw, "e3")["sources"][0]["published_at"] = (ctx.as_of + timedelta(hours=1)).isoformat()
    plain = validate(raw, ctx, observed=obs)
    assert plain.kind == "proposal_rejected" and "excluded_evidence_used" in plain.codes()
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    assert o.recovery["original"]["outcome_kind"] == "proposal_rejected"
    assert "e3" in {x.where.split(".")[1] for x in o.excluded}  # still excluded, not revived
    assert all("e3" not in f.evidence_ids for c in o.proposal.categories for f in c.effects)


def test_ghost_reference_is_dropped_like_invalid_evidence():
    raw, ctx, obs = _base()
    _cat(raw, "squad")["effects"][1]["evidence_ids"] = ["e3", "e404"]
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    assert o.proposal.category("squad").effects[1].evidence_ids == ("e3",)
    assert "e404" not in o.recovery["excluded_evidence"]  # nothing existed to exclude


def test_weather_relying_only_on_invalid_evidence_is_downgraded_with_its_measurements():
    raw, ctx, obs = _base(v1=True)  # the /1 weather section (P9-C2A-WEATHER keeps it)
    _ev(raw, "w1")["sources"] = []
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    w = o.proposal.structured_findings.weather
    assert w.status == "insufficient_evidence" and not w.measurements
    assert "weather_downgraded" in _actions(o)


def test_optional_weather_item_relying_on_invalid_evidence_is_simply_excluded():
    # findings /2: no weather section to downgrade; the invalid item is excluded
    raw, ctx, obs = _base()
    _ev(raw, "w1")["sources"] = []
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    assert o.proposal.structured_findings.weather is None
    assert "weather_downgraded" not in _actions(o)


# ------------------------------------------------- invalid statistics (P9-C2A-STATS)
def _profile(raw, pid):
    return next(p for p in raw["structured_findings"]["players"] if p["id"] == pid)


def test_invalid_descriptive_statistic_is_removed_and_disclosed():
    raw, ctx, obs = _base()
    stat = _profile(raw, "P1")["stats"][0]
    stat["value"] = "999999"  # implausible: a statistic check fails, nothing else changes
    plain = validate(copy.deepcopy(raw), ctx, observed=obs)
    assert plain.kind == "proposal_rejected"
    # the derived per-90 figure built on it fails too
    assert plain.codes() == {"stat_out_of_range", "stat_derivation_mismatch"}, plain.reasons
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    kept = {s.id for p in o.proposal.structured_findings.players for s in p.stats}
    assert stat["id"] not in kept and "P1.s3" not in kept and "P1.s2" in kept
    rep = [r for r in o.recovery["repairs"] if r.get("id") == stat["id"]]
    assert rep and rep[0]["action"] == "finding_removed"
    assert rep[0]["because"].startswith("statistic check failed (stat_")
    assert "recovered_output" in o.flag_codes()
    # the calculation is untouched: statistics are never an input
    assert o.proposal.values() == validate(X.case("A")[0], ctx, observed=obs).proposal.values()


def test_market_quantity_statistic_is_never_removed():
    raw, ctx, obs = _base()
    stat = _profile(raw, "P1")["stats"][0]
    stat.update(metric="other", unit="other_unit", unit_label=None, label="implied odds")
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_rejected" and "stat_prohibited_quantity" in o.codes()


# ------------------------------------------------------------- refusals
def test_critical_defects_are_never_recovered():
    raw, ctx, obs = _base()
    _ev(raw, "e2")["sources"] = []
    cases = {
        "duplicate id": lambda r: r["evidence"].append(copy.deepcopy(r["evidence"][0])),
        "missing category": lambda r: r["categories"].pop(),
        "arithmetic": lambda r: _cat(r, "squad").update(home=-0.10),
        "baseline": lambda r: r.update(state="B"),
        "findings missing": lambda r: r.pop("structured_findings"),
    }
    for name, mutate in cases.items():
        r = copy.deepcopy(raw)
        mutate(r)
        plain = validate(r, ctx, observed=obs)
        o = _v(r, ctx, obs)
        assert o.kind == plain.kind and o.kind != "proposal_accepted", name
        assert o.recovery is None or o.recovery["status"] == "refused", name


def test_r7_and_r8_codes_are_critical_so_recovery_alone_would_not_have_rescued_them():
    for codes in (("coverage_wrong_team", "weather_after_research_time"), ("stat_unit_mismatch",)):
        out = Outcome("proposal_rejected", tuple(Reason(c, "x", "y") for c in codes))
        with pytest.raises(recovery._Refused):
            recovery.classify({"evidence": []}, out)


def test_r9_code_shape_is_recoverable():
    raw = {"evidence": [{"id": "E11", "sources": []}]}
    out = Outcome(
        "output_invalid",
        (Reason("missing_field", "evidence.E11.sources", "at least one source required"),),
    )
    d = recovery.classify(raw, out)
    assert d.invalid == {"E11": "invalid_evidence:missing_field"}


def test_materiality_limits_are_configurable_calibration_parameters():
    raw, ctx, obs = _base()
    _ev(raw, "e1")["sources"] = []
    _ev(raw, "e3")["sources"] = []  # two of seven items (29 %) and two effects
    o = _v(raw, ctx, obs)
    assert o.kind == "output_invalid" and o.recovery["status"] == "refused"
    assert "materiality" in o.recovery["refusal"] and "evidence" in o.recovery["refusal"]
    assert o.recovery["parameters"]["max_removed_evidence_share"] == "0.25"
    out = validate(raw, ctx, observed=obs)
    loose = recovery.attempt(
        raw,
        out,
        lambda r: validate(r, ctx, observed=obs),
        max_removed_evidence_share=Decimal("0.5"),
    )
    assert loose.kind == "proposal_accepted"
    strict = recovery.attempt(
        raw,
        out,
        lambda r: validate(r, ctx, observed=obs),
        max_removed_effects=1,
        max_removed_evidence_share=Decimal("0.5"),
    )
    assert strict.kind == "output_invalid" and "effects removed" in strict.recovery["refusal"]


def test_summary_relying_entirely_on_excluded_evidence_refuses_recovery():
    raw, ctx, obs = _base()
    raw["summary"] = "Everything turns on e1."
    _ev(raw, "e1")["sources"] = []
    o = _v(raw, ctx, obs)
    assert o.kind == "output_invalid" and "summary" in o.recovery["refusal"]


def test_revisions_never_recover():
    raw, ctx, obs = _base()
    raw.pop("structured_findings")
    _ev(raw, "e2")["sources"] = []
    o = validate(raw, ctx, observed=obs, recover=True, findings_mode="revision")
    assert o.kind == "output_invalid" and o.recovery is None


def test_market_content_text_never_enters_the_recovery_record():
    d = recovery.Defects()
    d.excluded["m1"] = "market_content"
    rep = recovery._Repair({"evidence": []}, d)
    rep.note("narrative_redacted", "summary", removed=["The price on m1 drifted."])
    assert rep.log[0]["removed"]["withheld"] and "drifted" not in json.dumps(rep.log)


# ------------------------------------------------------------- sealed records
def test_recovered_run_is_sealed_with_its_recovery_record():
    raw, _, _ = _base()
    _ev(raw, "e2")["sources"] = []
    _, _, run = finished(raw)
    rec = run.record
    assert run.status == "succeeded" and rec["outcome_kind"] == "proposal_accepted"
    assert rec["recovery"]["status"] == "recovered" and not record_shape_problems(rec)
    assert "e2" not in {e["id"] for e in rec["proposal"]["evidence"]}
    assert "invalid_output_diagnostic" not in rec


def test_invalid_run_seals_a_digest_never_the_content():
    raw, _, _ = _base()
    raw["categories"].pop()  # critical: not recoverable
    _, _, run = finished(raw)
    rec = run.record
    assert rec["outcome_kind"] == "output_invalid" and not record_shape_problems(rec)
    dg = rec["invalid_output_diagnostic"]
    assert dg["actionable"] is False and dg["output"] == recovery.output_digest(raw)
    assert "content" not in dg and "categories" not in json.dumps(dg)


def test_record_shape_rejects_malformed_recovery_metadata():
    raw, _, _ = _base()
    _ev(raw, "e2")["sources"] = []
    _, _, run = finished(raw)
    bad = dict(run.record, recovery={"schema": "x"})
    assert record_shape_problems(bad)
    bad = dict(run.record, invalid_output_diagnostic={"actionable": False, "content": {}})
    assert record_shape_problems(bad)


# ------------------------------------------------------------- operator-local diagnostic
def test_original_response_written_privately_only_when_not_cleanly_accepted(tmp_path):
    out = {"evidence": [{"id": "E11", "sources": []}], "summary": "x"}
    sealed = {
        "run_id": "r1",
        "outcome_kind": "output_invalid",
        "invalid_output_diagnostic": {
            "actionable": False,
            "output": recovery.output_digest(out),
        },
    }
    res = c2a.write_original_response(out, sealed, tmp_path, 1)
    assert res["written"] and res["matches_sealed_digest"] is True
    p = tmp_path / res["file"]
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    body = json.loads(p.read_text())
    assert body["content"] == out and "diagnostic only" in body["label"]
    again = c2a.write_original_response(out, sealed, tmp_path, 1)
    assert not again["written"] and "not overwritten" in again["reason"]
    clean = c2a.write_original_response(out, {"outcome_kind": "proposal_accepted"}, tmp_path, 2)
    assert not clean["written"]
    assert not (tmp_path / "c2a-fixture2.original-response.json").exists()


def test_original_response_is_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(c2a, "ORIGINAL_RESPONSE_MAX_BYTES", 100)
    out = {"summary": "y" * 1000}
    res = c2a.write_original_response(out, {"outcome_kind": "proposal_rejected"}, tmp_path, 3)
    body = json.loads((tmp_path / res["file"]).read_text())
    assert res["truncated"] and body["truncated"] and len(body["content"]) <= 100
    assert body["sha256"] == recovery.output_digest(out)["sha256"]


def test_runner_report_summarises_recovery():
    rc = {
        "status": "recovered",
        "repairs": [{}, {}],
        "removed_effects": 0,
        "excluded_evidence": ["E11"],
        "evidence_total": 20,
        "original": {"reason_codes": ["missing_field"]},
        "parameters": {},
    }
    s = c2a._recovery_summary(rc)
    assert s["repairs"] == 2 and s["excluded_evidence"] == ["E11"]
    md = "\n".join(c2a._recovery_md({"outcome": {"recovery": s}}))
    assert "recovered" in md and "E11" in md
    assert c2a._recovery_summary(None) is None
    assert replace  # imported for readability of related tests
