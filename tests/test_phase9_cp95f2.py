"""CP9.5-F2: presentation-independent research summary, ``research.summary/1``.

P9-CP95F-F0 sections 5 and 20.10. Offline and deterministic: the summary of sealed
State A, fresh and historical State B and State C research; the distinction between
Lucy's original sealed research and formal revisions; facts, reported and derived
statistics, interpretations and uncertainty; legacy research without structured
findings; deterministic recomputation of revision coverage departures and its policy
boundary; integrity gating; and read-only behaviour. Nothing here measures research
quality (C2a)."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.match_research import lifecycle, policy, sealing
from diski9.match_research import summary as S
from diski9.match_research.contracts import parse_proposal
from diski9.match_research.lifecycle import RevisionRejected
from diski9.match_research.validation import validate
from diski9.research_eval import builders as b
from diski9.research_eval import structured_examples as X

from .test_phase9_cp95f1 import _form_reassessment, _lineup_reassessment, _sealed

DECIDED = datetime(2026, 12, 11, 15, 0, tzinfo=UTC)
MARKET_WORDS = ("odds", "price", "edge", "expected_value", "probabilit", "bookmaker", "stake")


def revise(svc, run, raw, *, minutes=0):
    return svc.propose_revision(
        run.id, raw, reason="refined", proposed_by_kind="user", proposed_by="owner",
        at=datetime(2026, 12, 11, 13, minutes, tzinfo=UTC),
    )  # fmt: skip


def without_findings(raw):
    rev = copy.deepcopy(raw)
    del rev["structured_findings"]
    return rev


def keys(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield f"{path}.{k}", k
            yield from keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from keys(v, f"{path}[{i}]")


@pytest.fixture
def sealed():
    def make(name="A"):
        raw, ctx, _ = X.case(name)
        svc, run = _sealed(raw, ctx)
        return svc, run, raw

    return make


@pytest.fixture
def legacy(monkeypatch):
    """Research sealed under the pre-CP9.5-F1 shape: no structured findings."""
    raw, ctx, _ = X.case("A")
    monkeypatch.setattr(policy, "FINDINGS_REQUIRED", False)
    svc, run = _sealed(without_findings(raw), ctx)
    monkeypatch.setattr(policy, "FINDINGS_REQUIRED", True)
    assert run.status == "succeeded"
    assert "structured_findings" not in run.record["proposal"]
    return svc, run, raw


# ============================================================== shape and determinism
@pytest.mark.parametrize("name", sorted(X.CASES))
def test_summary_is_deterministic_and_authoritative(sealed, name):
    svc, run, _ = sealed(name)
    s1, s2 = svc.research_summary(run.id), svc.research_summary(run.id)
    assert sealing.canonical(s1) == sealing.canonical(s2)
    assert S.digest(s1) == S.digest(s2)
    assert s1["schema"] == "research.summary/1" and s1["authoritative"] is True
    assert s1["integrity"] == {"verified": True, "problems": []}
    assert s1["record_hash"] == run.record_hash and s1["run_id"] == run.id


def test_summary_is_identical_after_a_storage_round_trip(sealed):
    """Built from the sealed record alone: a JSON round trip of the record and the
    revision content (as the PostgreSQL repository stores them) changes nothing."""
    svc, run, raw = sealed("A")
    rev = without_findings(raw)
    _lineup_reassessment(rev)
    revise(svc, run, rev)
    before = svc.research_summary(run.id)
    stored = svc.repo._rows[run.id]  # replace the stored row with its JSON round trip
    stored.record = json.loads(json.dumps(stored.record, sort_keys=True))
    stored.revisions = [
        lifecycle.Revision(
            r.run_id,
            r.seq,
            json.loads(json.dumps(r.content)),
            parse_proposal(json.loads(json.dumps(r.content))["proposal"]),
            r.previous_hash,
            r.revision_hash,
            r.decision,
            r.decided_by,
            r.decided_at,
        )  # fmt: skip
        for r in stored.revisions
    ]
    assert svc.verify(run.id) == []
    assert sealing.canonical(svc.research_summary(run.id)) == sealing.canonical(before)


@pytest.mark.parametrize("name", sorted(X.CASES))
def test_summary_carries_no_market_data(sealed, name):
    svc, run, _ = sealed(name)
    s = svc.research_summary(run.id)
    for path, k in keys(s):
        if (
            path.startswith(".evidence_index")
            or "market_assessment" in k
            or "market_rationale" in k
        ):
            continue  # evidence ids and the research's own State B reasoning
        assert not any(w in k.lower() for w in MARKET_WORDS), path


# ========================================================= original research preserved
@pytest.mark.parametrize("name", sorted(X.CASES))
def test_original_research_is_presented_as_sealed(sealed, name):
    svc, run, raw = sealed(name)
    s = svc.research_summary(run.id)
    rec, o = run.record["proposal"], s["original_research"]
    assert o["label"] == "original_independent_sealed_research"
    assert (o["summary"], o["uncertainty"]) == (rec["summary"], rec["uncertainty"])
    sf, view = rec["structured_findings"], o["structured_findings"]
    assert s["findings_status"] == "recorded" and s["findings_revised"] is False
    assert s["versions"] == {
        "run_schema": lifecycle.RUN_SCHEMA,
        "methodology": run.record["methodology_version"],
        "policy": run.record["policy_version"],
        "findings_schema": policy.FINDINGS_SCHEMA,
    }
    # every profile, matchup, insight and coverage entry, in sealed order, by team
    for side in ("home", "away"):
        assert [p["id"] for p in view["players"][side]] == [
            p["id"] for p in sf["players"] if p["team"] == side
        ]
    assert [m["id"] for m in view["matchups"]] == [m["id"] for m in sf["matchups"]]
    assert [i["id"] for i in view["insights"]] == [i["id"] for i in sf["insights"]]
    assert [(c["factor"], c["side"], c["status"]) for c in view["coverage"]] == [
        (c["factor"], c["side"], c["status"]) for c in sf["coverage"]
    ]
    # statistics keep their sealed values, units, periods and evidence references
    sealed_stats = {s["id"]: s for p in sf["players"] for s in p["stats"]}
    shown = {s["id"]: s for side in ("home", "away") for p in view["players"][side]
             for s in p["statistics"]}  # fmt: skip
    assert shown.keys() == sealed_stats.keys()
    for sid, st in shown.items():
        src = sealed_stats[sid]
        assert (st["value"], st["unit"], st["period"], st["evidence_ids"]) == (
            src["value"], src["unit"], src["period"], src["evidence_ids"])  # fmt: skip
    # every item is labelled original; nothing is corrected or inferred
    assert {p["origin"] for side in ("home", "away") for p in view["players"][side]} == {"original"}
    assert {m["origin"] for m in view["matchups"]} == {"original"}
    assert view["weather"] is None  # P9-C2A-WEATHER: findings /2 have no weather section


@pytest.mark.parametrize("name", sorted(X.CASES))
def test_evidence_references_and_methodology_provenance_are_preserved(sealed, name):
    svc, run, _ = sealed(name)
    s = svc.research_summary(run.id)
    ev = run.record["proposal"]["evidence"]
    assert list(s["evidence_index"]) == [e["id"] for e in ev]
    for e in ev:
        shown = s["evidence_index"][e["id"]]
        assert shown["claim"] == e["claim"] and shown["nature"] == "reported_claim"
        assert [x["url"] for x in shown["sources"]] == [x["url"] for x in e["sources"]]
        assert shown["status"] == "usable"
    referenced = set()

    def collect(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "evidence_ids":
                    referenced.update(v)
                else:
                    collect(v)
        elif isinstance(o, list):
            for v in o:
                collect(v)

    collect(s["original_research"])
    assert referenced and referenced <= set(s["evidence_index"])
    p = s["provenance"]
    assert p["input_fingerprint"] == run.input_fingerprint
    assert p["provider"] == {"provider": "fake", "model": "fake"}
    assert s["versions"]["methodology"] == lifecycle.methodology_version(run.context.baseline.state)


# ====================================================== facts, statistics, interpretation
def test_facts_statistics_interpretations_and_uncertainty_are_distinct(sealed):
    svc, run, _ = sealed("A")
    s = svc.research_summary(run.id)
    sf = run.record["proposal"]["structured_findings"]
    view = s["original_research"]["structured_findings"]
    profile = view["players"]["home"][0]
    assert set(profile) >= {"facts", "statistics", "interpretation", "uncertainty"}
    assert set(profile["facts"]) == {"availability", "role_note"}
    assert set(profile["interpretation"]) == {"summary", "strengths", "tactical_importance",
                                              "importance_note"}  # fmt: skip
    natures = {}
    for p in sf["players"]:
        for st in p["stats"]:
            natures[st["id"]] = st["derivation"]
    shown = [st for side in ("home", "away") for p in view["players"][side]
             for st in p["statistics"]]  # fmt: skip
    assert {st["nature"] for st in shown} == {"reported_statistic", "derived_statistic"}
    for st in shown:
        assert st["nature"] == f"{natures[st['id']]}_statistic"
        if st["nature"] == "derived_statistic":
            assert st["operation"] and st["derived_from"]
        else:
            assert st["operation"] is None and st["derived_from"] == []
    # matchups: observed versus predicted (inference from premises)
    basis = {m["id"]: m["basis"] for m in view["matchups"]}
    assert basis == {m["id"]: "predicted" if m["inference"] else "observed"
                     for m in sf["matchups"]}  # fmt: skip
    assert set(basis.values()) == {"observed", "predicted"}
    # a /1 record (sealed before P9-C2A-WEATHER) still presents its weather section
    w = S.structured_view(X.structured_findings_v1("A"), {"w1"})["weather"]
    assert (
        w["origin"] == "original"
        and w["facts"]["measurements"]
        and all(m["nature"] == "reported_statistic" for m in w["facts"]["measurements"])
    )
    assert "football_implications" in w["interpretation"] and "uncertainty" in w
    assert all(i["nature"] == "interpretation" for i in view["insights"])


def test_coverage_distinguishes_evidence_backed_from_self_reported(sealed):
    svc, run, _ = sealed("A")
    s = svc.research_summary(run.id)
    cov = s["original_research"]["structured_findings"]["coverage"]
    assert len(cov) == 16  # P9-C2A-WEATHER: no weather coverage item in findings /2
    for c in cov:
        investigated = c["status"] in ("investigated_material", "investigated_nothing_material",
                                       "already_reflected")  # fmt: skip
        assert c["evidence_backed"] is (investigated and bool(c["evidence_ids"]))
    assert {c["status"] for c in cov if not c["evidence_backed"]} >= {"not_investigated"}
    assert any(c["evidence_backed"] for c in cov)
    assert {c["category"] for c in cov} <= {*S.ALL_KEYS}
    assert "coverage_self_reported" in s["limitations"]


# =================================================================== state restrictions
@pytest.mark.parametrize(
    ("name", "kind", "frame"),
    [
        ("A", "goal_model", "incremental_to_goal_model_baseline"),
        ("B_fresh", "market_fresh", "correction_relative_to_market_implied_baseline"),
        ("B_historical", "market_historical", "correction_relative_to_market_implied_baseline"),
        ("C", "none", "qualitative_only"),
    ],
)
def test_state_frames(sealed, name, kind, frame):
    svc, run, _ = sealed(name)
    s = svc.research_summary(run.id)
    assert (s["baseline_kind"], s["analytical_frame"]) == (kind, frame)
    assert ("historical_market_baseline" in s["limitations"]) == (kind == "market_historical")


@pytest.mark.parametrize("name", ["A", "B_fresh", "B_historical"])
def test_numeric_states_reproduce_the_validated_scenario(sealed, name):
    svc, run, raw = sealed(name)
    s = svc.research_summary(run.id)
    preview = validate(raw, run.context).preview
    for side in ("home", "away"):
        f = s["original_research"]["finals"][side]
        p = preview.sides[side]
        assert Decimal(f["final"]) == p.final and Decimal(f["baseline"]) == p.base
        assert Decimal(f["context"]) == p.context and Decimal(f["categories"]) == p.categories
    assert s["current"] == {"source": "original", "seq": None,
                            "adjustments": s["original_research"]["adjustments"],
                            "finals": s["original_research"]["finals"]}  # fmt: skip
    assert s["original_research"]["qualitative"] is None
    effects = [e for c in s["original_research"]["adjustments"].values() for e in c["effects"]]
    assert effects
    assert all(("market_assessment" in e) == name.startswith("B") for e in effects)


def test_state_c_is_qualitative_only_with_descriptive_statistics(sealed):
    svc, run, _ = sealed("C")
    s = svc.research_summary(run.id)
    o = s["original_research"]
    assert o["adjustments"] is None and o["finals"] is None and s["current"] is None
    assert s["revisions"] == [] and s["baseline"]["estimated_goals"] is None
    assert set(o["qualitative"]) == set(S.ALL_KEYS)
    for c in o["qualitative"].values():
        assert set(c) == {"direction_home", "direction_away", "rationale"}
    # descriptive statistics and insights are still presented in State C
    view = o["structured_findings"]
    assert any(p["statistics"] for side in ("home", "away") for p in view["players"][side])
    assert view["insights"] and view["matchups"]
    assert "qualitative_only" in s["limitations"]
    assert all(c["status"] != "already_reflected" for c in view["coverage"])


def test_insights_are_retained_when_no_adjustment_is_justified(sealed):
    """Original research that adjusts nothing still presents its matchups and insights."""
    raw, ctx, _ = X.case("A")
    zero = copy.deepcopy(raw)
    for c in zero["categories"]:
        c.update(home=0.0, away=0.0, direction_home="none", direction_away="none",
                 zero_reason_home="insufficient_evidence",
                 zero_reason_away="insufficient_evidence", effects=[])  # fmt: skip
    for c in zero["structured_findings"]["coverage"]:
        if c["status"] == "investigated_material":
            c["status"] = "investigated_nothing_material"
    o = validate(zero, ctx)
    assert o.kind == "proposal_accepted", o.codes()
    svc, run = _sealed(zero, ctx)
    s = svc.research_summary(run.id)
    finals = s["original_research"]["finals"]
    assert all(finals[x]["final"] == finals[x]["baseline"] for x in ("home", "away"))
    view = s["original_research"]["structured_findings"]
    assert view["insights"] == svc.research_summary(run.id)["original_research"][
        "structured_findings"]["insights"]  # fmt: skip
    assert len(view["insights"]) == len(raw["structured_findings"]["insights"])
    assert len(view["matchups"]) == len(raw["structured_findings"]["matchups"])


# ======================================================================= legacy records
def test_legacy_research_shows_findings_not_recorded(legacy):
    svc, run, _ = legacy
    before = copy.deepcopy(run.record), run.record_hash
    s = svc.research_summary(run.id)
    assert s["authoritative"] and s["findings_status"] == "not_recorded"
    assert s["original_research"]["structured_findings"] is None
    assert s["versions"]["findings_schema"] is None
    assert "findings_not_recorded" in s["limitations"]
    assert "coverage_self_reported" not in s["limitations"]
    # nothing inferred from the old evidence items, and the record is not rewritten
    assert not any(k in ("players", "matchups", "insights", "coverage", "weather")
                   for _, k in keys(s["original_research"]))  # fmt: skip
    after = svc.repo.get(run.id)
    assert (after.record, after.record_hash) == before
    assert svc.verify(run.id) == []
    assert s["original_research"]["finals"] is not None  # numbers still presented


def test_legacy_revision_departures_are_not_applicable(legacy):
    svc, run, raw = legacy
    rev = without_findings(raw)
    _lineup_reassessment(rev)
    revise(svc, run, rev)
    d = svc.research_summary(run.id)["revisions"][0]["coverage_departures"]
    assert d == {"status": "not_applicable", "reason": "original_findings_not_recorded",
                 "ruleset": None, "departures": [], "alignment_flags": []}  # fmt: skip


# ============================================================== revisions and departures
def capture_proposal_time_flags(monkeypatch):
    """Spy on the validator inside ``propose_revision``: the flags it computed at the
    moment the revision was proposed (the service does not return them)."""
    seen = []
    real = lifecycle.validate

    def spy(*a, **k):
        out = real(*a, **k)
        seen.append(out)
        return out

    monkeypatch.setattr(lifecycle, "validate", spy)
    return seen


def departure_flags(outcome):
    return [
        {"code": f.code, "where": f.where, "detail": f.text}
        for f in outcome.flags
        if f.code == "revision_departs_from_original_coverage"
    ]


@pytest.mark.parametrize(
    ("name", "edit", "expect_departure"),
    [
        ("A", _lineup_reassessment, True),
        ("B_fresh", _form_reassessment, True),
        ("A", lambda r: r["categories"][1].update(home=-0.05), False),
    ],
)
def test_recomputed_departures_match_proposal_time_flags(
    sealed, monkeypatch, name, edit, expect_departure
):
    svc, run, raw = sealed(name)
    seen = capture_proposal_time_flags(monkeypatch)
    rev = without_findings(raw)
    edit(rev)
    r = revise(svc, run, rev)  # accepted: never rejected solely for a departure
    assert r.seq == 1 and len(seen) == 1
    at_proposal = seen[0]
    d = svc.research_summary(run.id)["revisions"][0]["coverage_departures"]
    assert d["status"] == "recomputed" and d["ruleset"] == S.CURRENT_ALIGNMENT_RULESET
    assert [{k: x[k] for k in ("code", "where", "detail")} for x in d["departures"]] == (
        departure_flags(at_proposal)
    )
    alignment = {"coverage_zero_reason_mismatch", "direction_without_material_coverage"}
    assert d["alignment_flags"] == [
        {"code": f.code, "where": f.where, "detail": f.text}
        for f in at_proposal.flags
        if f.code in alignment
    ]
    assert bool(d["departures"]) is expect_departure
    if expect_departure:
        assert "revision_departures_recomputed_not_sealed" in svc.research_summary(run.id)[
            "limitations"]  # fmt: skip


def test_original_and_revisions_are_kept_apart(sealed):
    svc, run, raw = sealed("A")
    original_view = svc.research_summary(run.id)["original_research"]
    for i in range(3):
        rev = without_findings(raw)
        _lineup_reassessment(rev)
        revise(svc, run, rev, minutes=i)
    svc.decide_revision(run.id, 1, user_id="owner", decision="approved", at=DECIDED)
    svc.decide_revision(run.id, 2, user_id="owner", decision="declined", at=DECIDED)
    s = svc.research_summary(run.id)
    # the original is unchanged by any revision or decision
    assert s["original_research"] == original_view
    assert [(r["seq"], r["decision"]) for r in s["revisions"]] == [
        (1, "approved"), (2, "declined"), (3, "pending")]  # fmt: skip
    assert s["current"]["source"] == "revision" and s["current"]["seq"] == 1
    assert s["findings_revised"] is False
    for r in s["revisions"]:
        assert r["structured_findings"] == "original_unchanged"
        assert "players" not in json.dumps(r)
    stored = svc.repo.get(run.id)
    assert [r["revision_hash"] for r in s["revisions"]] == [
        r.revision_hash for r in stored.revisions]  # fmt: skip


def test_current_is_the_latest_approved_revision_only(sealed):
    svc, run, raw = sealed("A")
    a = without_findings(raw)
    _lineup_reassessment(a)
    revise(svc, run, a, minutes=0)
    bb = without_findings(raw)
    bb["categories"][1]["home"] = -0.05
    revise(svc, run, bb, minutes=1)
    s = svc.research_summary(run.id)
    assert s["current"]["source"] == "original"  # nothing approved yet
    svc.decide_revision(run.id, 1, user_id="owner", decision="approved", at=DECIDED)
    s = svc.research_summary(run.id)
    assert (s["current"]["source"], s["current"]["seq"]) == ("revision", 1)
    assert s["current"]["finals"] == s["revisions"][0]["finals"]
    assert s["current"]["finals"] != s["original_research"]["finals"]
    svc.decide_revision(run.id, 2, user_id="owner", decision="approved", at=DECIDED)
    assert svc.research_summary(run.id)["current"]["seq"] == 2


def test_rejected_revisions_never_appear(sealed):
    svc, run, raw = sealed("A")

    def reflected(rev):  # State A may not adjust on reflected evidence (existing rule)
        c = rev["categories"][3]
        c.update(home=0.05, direction_home="up", zero_reason_home=None)
        c["effects"] = [b.effect("home", 0.05, "style_matchup", ["s2"])]

    rev = without_findings(raw)
    reflected(rev)
    with pytest.raises(RevisionRejected):
        revise(svc, run, rev)
    changed = copy.deepcopy(raw)
    changed["structured_findings"]["players"][0]["summary"] = "Different."
    with pytest.raises(RevisionRejected):  # findings stay immutable
        revise(svc, run, changed)
    s = svc.research_summary(run.id)
    assert s["revisions"] == [] and s["current"]["source"] == "original"


# ======================================================== policy boundary of recomputation
def test_current_policy_has_a_registered_alignment_ruleset():
    """A policy change must decide explicitly whether revision departures recorded under
    earlier versions remain reproducible (P9-CP95F-F2)."""
    assert S.REVISION_ALIGNMENT_RULESETS.get(policy.POLICY_VERSION) == S.CURRENT_ALIGNMENT_RULESET
    assert "28ab02661eaf56ff" not in S.REVISION_ALIGNMENT_RULESETS  # pre-refinement F1


def test_unknown_policy_versions_are_not_reproducible(sealed, monkeypatch):
    svc, run, raw = sealed("A")
    rev = without_findings(raw)
    _lineup_reassessment(rev)
    r = revise(svc, run, rev)
    content = dict(r.content, policy_version="0123456789abcdef")
    d = S.revision_coverage_departures(run.record, content)
    assert d["status"] == "not_reproducible" and d["departures"] is None
    monkeypatch.setattr(S, "REVISION_ALIGNMENT_RULESETS", {})
    s = svc.research_summary(run.id)
    assert s["revisions"][0]["coverage_departures"]["status"] == "not_reproducible"
    assert "revision_departures_not_reproducible" in s["limitations"]
    monkeypatch.setattr(S, "REVISION_ALIGNMENT_RULESETS",
                        {policy.POLICY_VERSION: "retired-ruleset/0"})  # fmt: skip
    assert svc.research_summary(run.id)["revisions"][0]["coverage_departures"]["status"] == (
        "not_reproducible"
    )


# ================================================================== integrity and errors
def test_tampered_records_are_withheld(sealed):
    svc, run, raw = sealed("A")
    rev = without_findings(raw)
    _lineup_reassessment(rev)
    revise(svc, run, rev)
    svc.repo._rows[run.id].record["proposal"]["summary"] = "Tampered."  # storage corruption
    s = svc.research_summary(run.id)
    assert s["authoritative"] is False and s["integrity"]["verified"] is False
    assert "run record does not match its seal" in s["integrity"]["problems"]
    assert set(s) == {"schema", "run_id", "record_hash", "integrity", "authoritative"}

    svc2, run2, raw2 = sealed("A")
    rev2 = without_findings(raw2)
    _lineup_reassessment(rev2)
    revise(svc2, run2, rev2)
    svc2.repo._rows[run2.id].revisions[0].content["reason"] = "rewritten"
    s2 = svc2.research_summary(run2.id)
    assert s2["authoritative"] is False and any(
        "revision 1" in p for p in s2["integrity"]["problems"]
    )


def test_unsealed_and_rejected_research(sealed):
    raw, ctx, _ = X.case("A")
    bad = copy.deepcopy(raw)
    bad["categories"][1]["home"] = 9.0  # final outside 0-10: rejected
    svc, run = _sealed(bad, ctx)
    assert run.status == "rejected"
    s = svc.research_summary(run.id)
    assert s["authoritative"] and s["findings_status"] == "not_available"
    assert s["original_research"] is None and s["current"] is None and s["evidence_index"] == {}
    assert "no_accepted_research" in s["limitations"]
    assert "rejected_proposal_diagnostic" not in json.dumps(s)
    assert "Synthetic structured research" not in json.dumps(s)  # rejected content withheld


def test_running_research_is_withheld():
    from diski9.match_research.projection import FixtureRef, Freshness, build_research_input

    raw, ctx, _ = X.case("A")
    svc = lifecycle.ResearchService(lifecycle.InMemoryRepository())
    fix = FixtureRef(b.FIXTURE[0], 39, "Synthetic League", b.FIXTURE[1], b.FIXTURE[2],
                     b.KICKOFF, "Harbour Stadium")  # fmt: skip
    inp = build_research_input(fix, ctx.baseline, b.AS_OF, freshness=Freshness(b.CUTOFF_A, None))
    run = svc.start(user_id="owner", assistant="lucy", origin="voice", context=ctx,
                    research_input=inp, provider={"provider": "fake"}, requested_at=b.AS_OF)  # fmt: skip
    s = svc.research_summary(run.id)
    assert s["authoritative"] is False and "run is not sealed" in s["integrity"]["problems"]


# ======================================================================== read only
def test_summary_writes_nothing(sealed, monkeypatch):
    svc, run, raw = sealed("A")
    rev = without_findings(raw)
    _lineup_reassessment(rev)
    revise(svc, run, rev)
    stored = svc.repo.get(run.id)
    snapshot = (copy.deepcopy(stored.record), stored.record_hash, stored.revealed_at,
                [(r.content, r.revision_hash, r.decision) for r in stored.revisions])  # fmt: skip
    writes = []
    for name in ("update", "insert", "reserve_and_insert", "finish_with_settlement"):
        monkeypatch.setattr(svc.repo, name, lambda *a, _n=name, **k: writes.append(_n))
    svc.research_summary(run.id)
    svc.research_summary(run.id)
    assert writes == []
    after = svc.repo.get(run.id)
    assert (after.record, after.record_hash, after.revealed_at,
            [(r.content, r.revision_hash, r.decision) for r in after.revisions]) == snapshot  # fmt: skip


def test_summary_module_makes_no_provider_or_database_calls():
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(S))
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    for banned in ("provider", "sqlalchemy", "httpx", "openai", "api_football", "lifecycle",
                   "budget", "backend"):  # fmt: skip
        assert not any(banned in m for m in imported), (banned, imported)


def test_market_reveal_does_not_change_the_summary(sealed):
    svc, run, _ = sealed("A")
    before = svc.research_summary(run.id)
    svc.reveal_market(run.id, at=run.completed_at + timedelta(minutes=5))
    assert sealing.canonical(svc.research_summary(run.id)) == sealing.canonical(before)


def test_excluded_evidence_is_labelled_not_hidden():
    """Evidence the validator withheld stays in the index, marked excluded with its
    reason; it is never presented as usable."""
    raw, ctx, _ = X.case("A")
    later = copy.deepcopy(raw)
    later["evidence"].append(b.evidence("x9", "A later report about the home side.",
                                        sources=[b.source(published_at=b.ago(-2))]))  # fmt: skip
    svc, run = _sealed(later, ctx)
    s = svc.research_summary(run.id)
    x9 = s["evidence_index"]["x9"]
    assert (x9["status"], x9["excluded_reason"]) == ("excluded", "published_after_analysis_cutoff")
    assert all(v["status"] == "usable" for k, v in s["evidence_index"].items() if k != "x9")


def test_finals_add_match_context_and_categories_to_the_baseline():
    """The presented arithmetic is the Match Lab's: baseline + Match Context + the four
    categories (checked with a non-zero Match Context, which the examples do not use)."""
    from diski9.match_research import calculation
    from diski9.match_research.framework import CATEGORY_KEYS, CONTEXT_KEY

    vals = {CONTEXT_KEY: ("0.10", "-0.05"), **{k: ("0.00", "0.00") for k in CATEGORY_KEYS}}
    vals[CATEGORY_KEYS[0]] = ("-0.20", "0.15")
    proposal = {"categories": [{"key": k, "home": h, "away": a} for k, (h, a) in vals.items()]}
    base = {"home": "1.48", "away": "1.12"}
    shown = S.finals_view({"estimated_goals": base}, proposal, "A")
    expect = calculation.finals(
        {s: Decimal(v) for s, v in base.items()},
        {k: {"home": Decimal(h), "away": Decimal(a)} for k, (h, a) in vals.items()},
    )
    for side in ("home", "away"):
        assert Decimal(shown[side]["final"]) == expect[side].final
        assert Decimal(shown[side]["context"]) == expect[side].context
    assert shown["home"]["final"] == "1.38" and shown["away"]["final"] == "1.22"
    assert S.finals_view({"estimated_goals": base}, proposal, "C") is None
