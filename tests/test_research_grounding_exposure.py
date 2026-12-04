"""CP9.5-B: citation grounding (D-5-4), observed timing (D-5-5), graded market exposure
(D-5-6), revision safeguards and optional sealed metadata. Offline, pure validation and
the in-memory lifecycle."""

from __future__ import annotations

import copy
import dataclasses
import json
from datetime import timedelta

import pytest

from diski9.match_research import exposure, sealing
from diski9.match_research.grounding import (
    ANNOTATED,
    CONSULTED,
    NONE,
    Grounding,
    normalise_url,
)
from diski9.match_research.lifecycle import RevisionRejected, record_shape_problems
from diski9.match_research.provider import FakeProvider, ObservedTiming
from diski9.match_research.validation import validate

from . import match_research_examples as X
from .test_match_research_lifecycle import setup
from .test_match_research_states import b_effect, market, striker

URL = "https://harbourcity.example/news/team-news"
URL2 = "https://www.bbc.example/sport/football/123"
G_OK = Grounding.build(searches=1, search_sources=[[URL, URL2]])
OBS = ObservedTiming(X.AS_OF - timedelta(minutes=3), X.AS_OF - timedelta(minutes=1))


def a_ctx():
    return X.ctx(X.baseline_a())


def two_source(urls=(URL, URL2), cls="confirmed"):
    """ex1 with its evidence supported by the given source URLs."""
    raw = X.ex1_confirmed_injury()
    raw["evidence"][0]["sources"] = [X.source(url=u) for u in urls]
    raw["evidence"][0]["evidence_class"] = cls
    return raw


# ============================================================ URL normalisation
@pytest.mark.parametrize(
    "a, b",
    [
        ("https://www.Example.com/a/b/", "http://example.com/a/b"),
        ("https://example.com:443/a", "https://example.com/a"),
        ("https://example.com/a?utm_source=openai&id=7", "https://example.com/a?id=7"),
        ("https://example.com/a?gclid=x#frag", "https://example.com/a"),
        ("https://example.com", "https://example.com/"),
    ],
)
def test_normalisation_equivalences(a, b):
    assert normalise_url(a) == normalise_url(b) is not None


@pytest.mark.parametrize(
    "a, b",
    [
        ("https://example.com/News", "https://example.com/news"),  # path case kept
        ("https://example.com/a?id=7", "https://example.com/a?id=8"),  # meaningful query
        ("https://example.com/a?id=7", "https://example.com/a"),
        ("https://example.com/a", "https://example.com/a/b"),  # no prefix match
        ("https://sub.example.com/a", "https://example.com/a"),  # no domain-only match
        ("https://example.com:8443/a", "https://example.com/a"),
    ],
)
def test_normalisation_keeps_meaningful_differences(a, b):
    assert normalise_url(a) != normalise_url(b)


@pytest.mark.parametrize(
    "bad",
    ["ftp://example.com/a", "javascript:alert(1)", "https://user:pw@example.com/a",
     "https://exa mple.com/a", "https://example.com/a\n", "", None, "example.com/a",
     "https://", "https://example.com:99999/a", "https://" + "a" * 2001],
)  # fmt: skip
def test_malformed_urls_never_match(bad):
    assert normalise_url(bad) is None
    assert G_OK.basis(bad) == NONE


def test_bases_and_metadata_statuses():
    g = Grounding.build(searches=2, search_sources=[[URL], None], annotations=[URL2])
    assert g.metadata_status == "partial" and g.usable
    assert (g.basis(URL), g.basis(URL2), g.basis("https://other.example/x")) == (
        CONSULTED, ANNOTATED, NONE)  # fmt: skip
    assert Grounding.build(searches=1, search_sources=[None]).metadata_status == "unavailable"
    assert Grounding.build(searches=0, search_sources=[]).metadata_status == "no_searches"
    assert Grounding.build(searches=1, search_sources=[[]]).metadata_status == "reported"
    assert G_OK.completeness == "not_guaranteed"  # reported is not complete
    # annotation-only URLs never acquire consulted status
    only_notes = Grounding.build(searches=1, search_sources=[None], annotations=[URL])
    assert only_notes.basis(URL) == ANNOTATED and not only_notes.usable


def test_grounding_record_is_complete_and_round_trips():
    many = [f"https://site{i}.example/p{i}" for i in range(450)]
    g = Grounding.build(searches=12, search_sources=[many])
    rec = g.record()
    assert len(rec["consulted"]) == 450  # never truncated
    assert Grounding.from_record(rec) == g
    for bad in ({**rec, "extra": 1}, {**rec, "schema": "x"}, {**rec, "consulted": "x"},
                {**rec, "consulted": ["NOT normalised"]}, None):  # fmt: skip
        with pytest.raises((ValueError, TypeError)):
            Grounding.from_record(bad)
    huge = Grounding.build(searches=1, search_sources=[[f"https://x.example/{i}"
                                                        for i in range(2001)]])  # fmt: skip
    assert huge.metadata_status == "unavailable"  # fail closed, never truncated


# ============================================================ grounding in validation
def test_consulted_sources_support_numbers():
    o = validate(two_source(), a_ctx(), grounding=G_OK, observed=OBS)
    assert o.kind == "proposal_accepted", o.reasons
    assert o.grounding["metadata_status"] == "reported"
    assert {e["basis"] for e in o.grounding["evidence_sources"]} == {CONSULTED}


def test_annotation_only_evidence_is_context_never_support():
    g = Grounding.build(searches=1, search_sources=[[]], annotations=[URL, URL2])
    o = validate(two_source(), a_ctx(), grounding=g, observed=OBS)
    assert o.kind == "proposal_rejected"
    assert "ungrounded_evidence_used" in o.codes()
    assert "annotation_only_provenance" in o.flag_codes()
    assert [e.id for e in o.findings] == ["e1"]  # kept as weaker-provenance context


def test_ungrounded_evidence_excluded_and_cannot_support_numbers():
    g = Grounding.build(searches=1, search_sources=[["https://other.example/x"]])
    o = validate(two_source(), a_ctx(), grounding=g, observed=OBS)
    assert o.kind == "proposal_rejected" and "excluded_evidence_used" in o.codes()
    assert [r.code for r in o.excluded] == ["ungrounded_source"] and o.findings == ()


def test_ungrounded_sources_do_not_count_for_class_tiers_or_lines():
    # official + BBC: confirmed passes with both consulted; with only BBC consulted the
    # official source no longer counts, so "confirmed" lacks a Tier 1 or two lines
    g = Grounding.build(searches=1, search_sources=[[URL2]])
    raw = two_source()
    raw["evidence"][0]["sources"][1]["publisher_type"] = "journalist_publication"
    o = validate(raw, a_ctx(), grounding=g, observed=OBS)
    assert "class_inconsistent_with_sources" in o.codes() | o.flag_codes()
    assert o.kind == "proposal_rejected"


def test_partial_metadata_keeps_individually_confirmed_sources():
    g = Grounding.build(searches=2, search_sources=[[URL, URL2], None])
    assert validate(two_source(), a_ctx(), grounding=g, observed=OBS).kind == "proposal_accepted"


@pytest.mark.parametrize("status", ["unavailable", "no_searches"])
def test_missing_metadata_fails_closed_even_for_zero_proposals(status):
    g = Grounding(status, 1 if status == "unavailable" else 0)
    zero = X.proposal("A")  # every value 0.00, no evidence
    assert validate(zero, a_ctx()).kind == "proposal_accepted"  # legacy: unchanged
    o = validate(zero, a_ctx(), grounding=g, observed=OBS)
    assert o.kind == "proposal_rejected" and "grounding_unavailable" in o.codes()


def test_production_completion_cannot_bypass_grounding():
    """require_grounding substitutes 'unavailable' for an absent provider field."""
    svc, _, run = setup()
    res = FakeProvider(two_source()).research(None)  # grounding None
    done = svc.complete(run.id, res, completed_at=X.AS_OF + timedelta(minutes=1),
                        require_grounding=True)  # fmt: skip
    assert done.status == "rejected" and "grounding_unavailable" in done.outcome.codes()
    assert done.record["grounding"]["metadata_status"] == "unavailable"


# ============================================================ observed timing (D-5-5)
def test_publication_after_observed_response_is_implausible():
    raw = two_source()
    for s in raw["evidence"][0]["sources"]:
        s["published_at"] = (X.AS_OF - timedelta(seconds=30)).isoformat()  # after receipt
    ctx = X.ctx(X.baseline_a(), as_of=X.AS_OF + timedelta(hours=1))
    o = validate(raw, ctx, grounding=G_OK, observed=OBS)
    assert [r.code for r in o.excluded] == ["implausible_date"]


def test_model_retrieved_at_is_diagnostic_only_with_observed_timing():
    raw = two_source()
    for s in raw["evidence"][0]["sources"]:
        s["retrieved_at"] = "2026-12-01T00:00:00+00:00"  # before publication, outside window
    legacy = validate(raw, a_ctx())
    assert [r.code for r in legacy.excluded] == ["implausible_date"]  # legacy rule kept
    new = validate(raw, a_ctx(), grounding=G_OK, observed=OBS)
    assert new.kind == "proposal_accepted" and new.excluded == ()
    assert {"model_retrieved_at_inconsistent",
            "model_retrieved_at_outside_request_window"} <= new.flag_codes()  # fmt: skip


def test_research_cutoff_unchanged_with_observed_timing():
    raw = two_source()
    for s in raw["evidence"][0]["sources"]:
        s["published_at"] = (X.AS_OF + timedelta(minutes=1)).isoformat()
    o = validate(raw, a_ctx(), grounding=G_OK, observed=OBS)
    assert [r.code for r in o.excluded] == ["published_after_analysis_cutoff"]


# ============================================================ market exposure (D-5-6)
def with_text(raw, *, summary=None, justification=None, claim=None):
    raw = copy.deepcopy(raw)
    if summary is not None:
        raw["summary"] = summary
    if justification is not None:
        for c in raw["categories"]:
            for f in c["effects"]:
                f["incremental_justification"] = justification
    if claim is not None:
        raw["evidence"][0]["claim"] = claim
    return raw


def b_raw():
    return X.proposal("B", [X.category("squad", home=-0.15,
                                      effects=[b_effect(-0.15, "undercompensated")])],
                      [striker()])  # fmt: skip


def b_ctx():
    return X.ctx(market(1.65))


SPONSOR = "Harbour City lead the Betway Premiership after matchday 14."


def test_m0_sponsor_names_are_not_market_exposure():
    o = validate(with_text(two_source(), summary=SPONSOR), a_ctx(), grounding=G_OK)
    assert o.kind == "proposal_accepted" and "possible_market_exposure" not in o.flag_codes()
    assert "M0" in o.exposure["categories"]
    assert exposure.m1_hits("Hollywoodbets Super League title race", None) == []


def test_sponsor_allowlist_cannot_hide_market_content():
    text = "Betway Premiership leaders are 1.85 to win with the bookmakers."
    o = validate(with_text(two_source(), summary=text), a_ctx(), grounding=G_OK)
    assert o.kind == "proposal_rejected" and "explicit_market_prices" in o.codes()
    g = Grounding.build(searches=1, search_sources=[[URL, URL2, "https://www.betway.co.za/x"]])
    o2 = validate(with_text(two_source(), summary=SPONSOR), a_ctx(), grounding=g)
    assert "betting_source_consulted" in o2.codes()  # the domain is never exempted


def test_m1_flag_outside_reasoning_keeps_numbers():
    o = validate(with_text(two_source(), summary="Tipsters were busy this week."), a_ctx(),
                 grounding=G_OK)  # fmt: skip
    assert o.kind == "proposal_accepted" and "possible_market_exposure" in o.flag_codes()
    assert o.exposure["action"] == "flag"


def test_m1b_phrase_in_adjustment_reasoning_withholds_numbers():
    raw = with_text(two_source(), justification="the bookmakers have not reacted to the injury")
    o = validate(raw, a_ctx(), grounding=G_OK)
    assert o.kind == "proposal_rejected" and "market_reasoning_in_adjustment" in o.codes()
    assert [e.id for e in o.findings] == ["e1"]  # factual finding retained
    assert o.proposal is None  # numbers only as the non-actionable diagnostic


@pytest.mark.parametrize(
    "text, code",
    [
        ("Harbour are 2.10 to win.", "explicit_market_prices"),
        ("A R100 bet returns R250.", "explicit_market_prices"),
        ("There is clear expected value on the away side.", "market_ev_or_edge"),
        ("The home win looks overpriced.", "market_ev_or_edge"),
        ("Their odds have shortened since the news.", "market_movement_justification"),
        ("Money came in for Ridgeway overnight.", "market_movement_justification"),
    ],
)
@pytest.mark.parametrize("state", ["A", "B"])
def test_strong_categories_withhold_numbers_in_states_a_and_b(text, code, state):
    raw, ctx = (two_source(), a_ctx()) if state == "A" else (b_raw(), b_ctx())
    o = validate(with_text(raw, summary=text), ctx)
    assert o.kind == "proposal_rejected" and code in o.codes()
    assert not o.actionable


def test_state_b_relative_vocabulary_is_legitimate():
    raw = with_text(b_raw(), justification=(
        "the market-implied baseline has not priced in the absence; the market "
        "undercompensated for it"))  # fmt: skip
    o = validate(raw, b_ctx())
    assert o.kind == "proposal_accepted", o.reasons
    assert "possible_market_exposure" not in o.flag_codes()
    # the same "priced in" wording is suspicious in State A reasoning
    raw_a = with_text(two_source(), justification="the news is not priced in yet")
    assert "market_reasoning_in_adjustment" in validate(raw_a, a_ctx()).codes()


def test_state_c_strong_category_rejects_qualitative_result():
    raw = with_text(X.ex7_no_baseline(), summary="Ridgeway are 3.40 to win away.")
    o = validate(raw, X.ctx(X.baseline_c()))
    assert o.kind == "proposal_rejected" and "explicit_market_prices" in o.codes()
    ok = validate(with_text(X.ex7_no_baseline(), summary="Tipsters disagree."),
                  X.ctx(X.baseline_c()))  # fmt: skip
    assert ok.kind == "qualitative_accepted" and "possible_market_exposure" in ok.flag_codes()


def test_state_c_consulted_betting_domain_is_flagged_not_rejected():
    raw = X.ex7_no_baseline()
    urls = [s["url"] for e in raw["evidence"] for s in e["sources"]]
    g = Grounding.build(searches=1, search_sources=[urls + ["https://oddschecker.com/f"]])
    o = validate(raw, X.ctx(X.baseline_c()), grounding=g)
    assert o.kind == "qualitative_accepted" and "M2" in o.exposure["categories"]


def test_evidence_carrying_prices_is_withheld_from_findings():
    raw = with_text(two_source(), claim="The striker is out; Harbour drift to 2.40 to win.")
    o = validate(raw, a_ctx(), grounding=G_OK)
    assert [r.code for r in o.excluded] == ["market_content"] and o.findings == ()


def test_exposure_checks_use_complete_metadata():
    urls = [f"https://site{i}.example/a" for i in range(300)] + ["https://bet365.com/x"]
    g = Grounding.build(searches=12, search_sources=[urls + [URL, URL2]])
    o = validate(two_source(), a_ctx(), grounding=g)
    assert o.exposure["consulted_betting_domains"] == ["bet365.com"]
    assert "betting_source_consulted" in o.codes()


# ============================================================ revisions and sealing
def grounded_run(raw=None, grounding=G_OK):
    svc, _, run = setup()
    res = dataclasses.replace(FakeProvider(raw or two_source()).research(None),
                              grounding=grounding, timing=OBS)  # fmt: skip
    return svc, svc.complete(run.id, res, completed_at=X.AS_OF + timedelta(minutes=1),
                             require_grounding=True)  # fmt: skip


def revise(svc, run, raw, minutes=10):
    return svc.propose_revision(
        run.id,
        raw,
        reason="r",
        proposed_by_kind="user",
        proposed_by="user-owner",
        at=run.completed_at + timedelta(minutes=minutes),
    )


def test_grounded_revision_with_original_evidence_is_accepted():
    svc, run = grounded_run()
    raw = two_source()
    for c in raw["categories"]:
        if c["key"] == "squad":
            c["home"] = -0.10
            c["effects"][0]["value"] = -0.10
    rev = revise(svc, run, raw)
    assert rev.seq == 1 and svc.verify(run.id) == []


def test_revision_cannot_add_or_change_evidence_on_grounded_runs():
    svc, run = grounded_run()
    raw = two_source()
    raw["evidence"][0]["claim"] = "A different claim from a page never consulted."
    with pytest.raises(RevisionRejected) as e:
        revise(svc, run, raw)
    assert "revision_evidence_changed" in e.value.outcome.codes()
    raw2 = two_source(urls=("https://never-consulted.example/x",))
    with pytest.raises(RevisionRejected) as e2:
        revise(svc, run, raw2)
    assert {"excluded_evidence_used", "revision_evidence_changed"} & e2.value.outcome.codes()


def test_revision_cannot_revive_excluded_evidence():
    """e2 was excluded (ungrounded) in the original; a revision citing it is refused even
    though the original's proposal never used it."""
    raw = two_source()
    e2 = copy.deepcopy(raw["evidence"][0])
    e2.update(id="e2", event_key="e2-key",
              sources=[X.source(url="https://never-consulted.example/y")])  # fmt: skip
    raw["evidence"].append(e2)
    svc, run = grounded_run(raw)
    assert run.status == "succeeded" and run.record["excluded"][0]["where"] == "evidence.e2"
    rev = copy.deepcopy(raw)
    for c in rev["categories"]:
        if c["key"] == "squad":
            c["effects"][0]["evidence_ids"] = ["e1", "e2"]
    with pytest.raises(RevisionRejected) as e:
        revise(svc, run, rev)
    assert {"revision_revives_excluded_evidence", "excluded_evidence_used"} & (
        e.value.outcome.codes())  # fmt: skip


def test_contaminated_original_cannot_be_revised_into_an_actionable_result():
    svc, run = grounded_run(with_text(two_source(), summary="Harbour are 2.10 to win."))
    assert run.status == "rejected" and not run.actionable
    from diski9.match_research.lifecycle import LifecycleError  # noqa: PLC0415

    with pytest.raises(LifecycleError):
        revise(svc, run, two_source())
    assert not svc.market_comparison_allowed(run.id)


def test_revision_text_is_exposure_checked():
    svc, run = grounded_run()
    with pytest.raises(RevisionRejected) as e:
        revise(svc, run, with_text(two_source(), summary="Value bet on the away side."))
    assert "market_ev_or_edge" in e.value.outcome.codes()


def test_optional_sealed_metadata_is_covered_and_shape_checked():
    svc, run = grounded_run()
    rec = run.record
    assert {"grounding", "market_exposure"} <= set(rec)
    assert {"provider_request_started_at", "provider_response_received_at"} <= set(rec["timing"])
    assert svc.verify(run.id) == []
    row = svc.repo._rows[run.id]
    for mutate in (
        lambda r: r["grounding"]["consulted"].append("evil.example/x"),
        lambda r: r["market_exposure"].update(action="flag", categories=["M1"]),
        lambda r: r["timing"].update(provider_response_received_at="2026-01-01T00:00:00+00:00"),
        lambda r: r.update(unexpected="x"),
        lambda r: r["timing"].update(retrieved_by_model="x"),
        lambda r: r.update(grounding={"schema": "bad"}),
    ):
        original = row.record
        tampered = copy.deepcopy(original)
        mutate(tampered)
        row.record = tampered
        assert svc.verify(run.id), "tampering must be detected"
        row.record = original
    assert svc.verify(run.id) == []


def test_legacy_record_shape_still_verifies():
    from .test_match_research_lifecycle import finished  # noqa: PLC0415

    svc, _, run = finished(X.ex1_confirmed_injury())
    assert "grounding" not in run.record and "market_exposure" not in run.record
    assert record_shape_problems(run.record) == [] and svc.verify(run.id) == []
    assert sealing.digest(run.record) == run.record_hash


def test_market_exposure_record_is_plain_json():
    o = validate(with_text(two_source(), summary="Tipsters disagree."), a_ctx(), grounding=G_OK)
    json.dumps(o.exposure)
    assert o.exposure["detection"] == "best_effort"
