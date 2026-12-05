"""CP9.5-D: matchup-verified historical research inputs (register P9-CP95D-*).

Lucy's research input uses the shared fresh-then-historical resolver, records the
verified matchup under the ``research.stamp/2`` contract, keeps the original
observation window, separates freshness from current market actionability, and refuses
(never relabels) incompatible baselines. Reuse, seals, revisions, trusted post-seal
comparisons and owner tools respect the identity. Synthetic, deterministic stores and
scripted provider responses only; no external request is made.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import shutil
import socket
from datetime import timedelta

import pytest

from diski9 import matchup
from diski9.app.data import _identity_gate
from diski9.db import fixture_history as fh
from diski9.db import make_engine
from diski9.football_tools import FootballStore, research_context
from diski9.football_tools.analytics import ExecutionContext, ResearchAnalytics
from diski9.football_tools.research_input import cached_payload, prepare_research
from diski9.ingestion.fixtures import store_fixtures
from diski9.match_research import exposure, methodology, sealing
from diski9.match_research.contracts import (
    STAMP_V1,
    STAMP_V2,
    Baseline,
    MatchupProvenance,
    ResearchContext,
)
from diski9.match_research.lifecycle import InMemoryRepository, ResearchService, cp95d_provenance
from diski9.match_research.projection import MARKET_KEYS
from diski9.match_research.provider import FakeProvider
from diski9.odds.collect import OddsPage, reconcile_pages
from diski9.owner_tools.tools import matchup_relation, research_identity
from diski9.research_eval import builders as EB
from diski9.research_service import reuse as ru
from diski9.screener import cache
from diski9.screener import goal_model as gm
from diski9.screener import market_baseline as mb
from tests.factories import fixture_item, full_book, odds_item

from . import football_tools_store as S
from .match_research_examples import category, effect, evidence, proposal, source

H = timedelta(hours=1)
LATER = S.NOW + 30 * H  # today's prices have expired: State B becomes historical
OWNER = "user-owner"
UNDER = {"market_assessment": "undercompensated", "market_rationale": "r"}


# ------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("cp95d") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def path(store_path, tmp_path):
    dst = tmp_path / "copy.sqlite"
    shutil.copy(store_path, dst)
    mb.clear_cache()
    yield dst
    mb.clear_cache()


def _store(p, at=S.NOW):
    return FootballStore(f"sqlite:///{p}", clock=lambda: at)


def ctx(p, fid, at=S.NOW):
    st = _store(p, at)
    try:
        return research_context(st, fid)
    finally:
        st.dispose()


def change(p, fid, home, away, *, when, league=S.EPL, season=2026, kickoff=None,
           refresh=False):  # fmt: skip
    """Record a fixture version through production ingestion (and optionally the
    production cache refresh at the same instant: store, then refresh)."""
    eng = make_engine(f"sqlite:///{p}")
    default = {S.FIX_A: S.NOW + 3 * S.DAY, S.FIX_B: S.NOW + 4 * S.DAY}[fid]
    with eng.begin() as conn:
        store_fixtures(conn, [fixture_item(fid, home, away, league=league, season=season,
                                           kickoff=kickoff or default, status="NS")],
                       lambda: when)  # fmt: skip
        if refresh:
            cache.refresh(conn, [fid], when, when)
    eng.dispose()
    mb.clear_cache()


def collect(p, fid, *, when, kickoff=None, home="2.10"):
    eng = make_engine(f"sqlite:///{p}")
    books = {b: full_book(home=h) for b, h in ((8, home), (11, "2.15"), (4, "2.05"))}
    k = kickoff or {S.FIX_A: S.NOW + 3 * S.DAY, S.FIX_B: S.NOW + 4 * S.DAY}[fid]
    with eng.begin() as conn:
        reconcile_pages(conn, S.EPL, 2026,
                        [OddsPage(when, [odds_item(fid, books, kickoff=k,
                                                   update=when.isoformat())])],
                        clock=lambda: when)  # fmt: skip
    eng.dispose()
    mb.clear_cache()


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def b_raw(published, value=0.10):
    ev = [
        evidence(
            "e1",
            "A first-choice player is ruled out.",
            team="away",
            sources=[
                source(
                    published_at=published.isoformat(),
                    retrieved_at=(published + timedelta(minutes=20)).isoformat(),
                )
            ],
        )
    ]
    eff = effect("away", value, "availability_quality", ["e1"], **UNDER)
    return proposal("B", [category("squad", away=value, effects=[eff])], ev)  # fmt: skip


def seal(p, fid, raw, at=S.NOW, svc=None):
    st = _store(p, at)
    try:
        res, c = prepare_research(st, fid)
    finally:
        st.dispose()
    assert res.status == "ok", res
    svc = svc or ResearchService(InMemoryRepository())
    run = svc.start(user_id=OWNER, assistant="lucy", origin="button", context=c,
                    research_input=res.data["research_input"], provider={"provider": "fake"},
                    requested_at=at)  # fmt: skip
    run = svc.execute(run.id, FakeProvider(raw), completed_at=at + timedelta(minutes=2))
    return svc, run, res


# ============================================================ starting points (A/B/C)
def test_state_a_keeps_priority_and_records_its_matchup(path):
    res = ctx(path, S.FIX_A)
    assert res.status == "ok" and res.data["state"] == "A"
    b = res.provenance["research_context"].baseline
    assert b.stamp_contract == STAMP_V2 and b.matchup.since is None and b.matchup_marker is None
    assert b.stamp == f"{gm.GOAL_MODEL_VERSION}|{S.FIX_A}|1.32|0.94"  # unchanged format
    assert (b.model_version, b.model_params_hash) == (gm.GOAL_MODEL_VERSION, gm.params_hash())
    assert b.freshness is None and b.current_market_actionable is None


def test_fresh_state_b_records_freshness_window_and_actionability(path):
    res = ctx(path, S.FIX_B)
    b = res.provenance["research_context"].baseline
    assert (b.state, b.freshness, b.snapshot_at) == ("B", "fresh", None)
    assert b.information_cutoff == b.observation_window_end == S.NOW - H
    assert b.current_market_actionable is True and b.fixture_changed is False
    view = res.data["research_input"]["baseline"]
    assert view["baseline_freshness"]["status"] == "fresh"
    assert view["current_market_comparison"]["baseline_prices_currently_actionable"] is True


def test_historical_state_b_keeps_the_original_observation_window(path):
    res = ctx(path, S.FIX_B, LATER)
    assert res.status == "ok" and res.data["state"] == "B"  # never manufactured State C
    b = res.provenance["research_context"].baseline
    assert b.freshness == "historical" and b.snapshot_at == S.NOW - H
    # the original window, never the latest unrelated retrieval or the research time
    assert b.information_cutoff == b.observation_window_end == S.NOW - H
    assert b.current_market_actionable is False
    view = res.data["research_input"]["baseline"]
    assert view["baseline_freshness"]["age_hours_at_request"] == 31.0
    assert "not a representation of the current market" in view["baseline_freshness"]["note"]
    assert res.data["baseline_source"]["freshness"] == "historical"


def test_historical_input_is_market_free(path):
    ri = ctx(path, S.FIX_B, LATER).data["research_input"]
    assert not set(_keys(ri)) & MARKET_KEYS
    text = json.dumps(ri).lower()
    for banned in ("bookmaker", "decimal_odds", "consensus", "payout", "2.10", "2.15", "edge"):
        assert banned not in text


def test_genuine_state_c_is_marked_and_never_upgraded(path):
    res = ctx(path, S.FIX_C)
    assert res.data["state"] == "C"
    view = res.data["research_input"]["baseline"]
    assert view["numerical_baseline"] is None
    assert view["numerical_baseline_unavailable"] == {"code": "no_odds", "genuine": True}


def test_no_external_request_is_made(path, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    for fid in (S.FIX_A, S.FIX_B, S.FIX_C):
        assert ctx(path, fid, LATER).status == "ok"


# ============================================================ fixture and identity changes
def test_kickoff_change_keeps_state_b_with_a_recorded_disclosure(path):
    change(path, S.FIX_B, S.ARSENAL, S.SUNDERLAND, when=S.NOW - 0.5 * H,
           kickoff=S.NOW + 4 * S.DAY + 2 * H)  # fmt: skip
    res = ctx(path, S.FIX_B)
    b = res.provenance["research_context"].baseline
    assert b.state == "B" and b.matchup_marker is None  # same matchup period
    assert b.fixture_changed is True and b.changed_fields == ("kickoff",)
    assert b.change_recorded_at == S.NOW - 0.5 * H  # when Diski 9 recorded it
    assert b.current_market_actionable is False  # pre-change prices: not current value
    note = res.data["research_input"]["baseline"]["fixture_change"]["note"]
    assert "not when it happened" in note


def test_reversal_refuses_until_prices_of_the_current_pairing_exist(path):
    change(path, S.FIX_B, S.SUNDERLAND, S.ARSENAL, when=S.NOW - 0.5 * H, refresh=True)
    res = ctx(path, S.FIX_B)
    assert res.status == "unavailable" and res.reason == "matchup_unverified"
    assert res.data["matchup_cause"] == "identity_changed" and "research_input" not in res.data
    collect(path, S.FIX_B, when=S.NOW - 0.25 * H)  # compatible new observations
    res = ctx(path, S.FIX_B)
    b = res.provenance["research_context"].baseline
    assert b.state == "B" and b.matchup.cause == "identity_changed"
    assert b.matchup.since == S.NOW - 0.5 * H and b.information_cutoff > b.matchup.since
    assert b.stamp.split("|")[0].endswith("~" + b.matchup_marker)
    assert matchup.base_stamp(b.stamp).startswith("mi1.1:")


def test_a_cached_forecast_of_another_matchup_is_invalid(path):
    change(path, S.FIX_A, S.CHELSEA, S.LIVERPOOL, when=S.NOW - 0.5 * H)  # no refresh
    res = ctx(path, S.FIX_A)
    assert res.status == "unavailable" and res.reason == "baseline_invalid"


@pytest.mark.parametrize("detour", [
    {"home": S.CHELSEA, "away": S.LIVERPOOL},  # reversal and back
    {"league": S.PSL},  # competition reassignment and back
    {"season": 2025},  # season reassignment and back
], ids=["reversal", "competition", "season"])  # fmt: skip
def test_return_to_an_earlier_configuration_needs_a_current_period_forecast(path, detour):
    """The original forecast still exists and matches the current team ids, but it
    belongs to an earlier matchup period: it is not used (and never marked as current)
    until a cache refresh within the current period recomputes or re-verifies it."""
    away_kw = {
        "home": detour.get("home", S.LIVERPOOL),
        "away": detour.get("away", S.CHELSEA),
        "league": detour.get("league", S.EPL),
        "season": detour.get("season", 2026),
    }
    # after the store's own cache refresh at NOW: the active forecast is period 1's
    change(path, S.FIX_A, away_kw.pop("home"), away_kw.pop("away"), when=S.NOW + 0.3 * H,
           **away_kw)  # fmt: skip
    change(path, S.FIX_A, S.LIVERPOOL, S.CHELSEA, when=S.NOW + 0.6 * H)  # back, no refresh
    eng = make_engine(f"sqlite:///{path}")
    with eng.connect() as conn:
        row = cached_payload(conn, S.FIX_A)
        payload = json.loads(row.payload)
        hist = fh.load(conn, S.FIX_A)
        assert fh.payload_identity(payload) == hist.current  # team ids alone match
        assert hist.marker() is not None and not fh.payload_current(payload, hist, row.verified_at)
        assert _identity_gate(conn, {"overall": {S.FIX_A: payload}}) == 1  # Screener too
    res = ctx(path, S.FIX_A, S.NOW + H)
    assert res.status == "unavailable" and res.reason == "baseline_invalid"
    with eng.begin() as conn:  # the next scheduled refresh re-verifies within the period
        cache.refresh(conn, [S.FIX_A], S.NOW + 0.8 * H, S.NOW + 0.8 * H)
    eng.dispose()
    res = ctx(path, S.FIX_A, S.NOW + H)
    b = res.provenance["research_context"].baseline
    assert res.status == "ok" and b.matchup_marker == b.matchup.marker
    assert b.stamp.split("|")[0] == f"{gm.GOAL_MODEL_VERSION}~{b.matchup_marker}"


def test_unchanged_fixture_payload_rule_is_unchanged(path):
    eng = make_engine(f"sqlite:///{path}")
    with eng.connect() as conn:
        row = cached_payload(conn, S.FIX_A)
        hist = fh.load(conn, S.FIX_A)
        assert hist.identity_since() is None
        assert fh.payload_current(json.loads(row.payload), hist, None)  # identity alone
    eng.dispose()


@pytest.mark.parametrize("minutes, expect", [(90, "ok"), (30, "matchup_unverified")])
def test_unverifiable_pre_migration_history(path, minutes, expect):
    """History recorded only from a later change (``history_unrecorded``): research is
    allowed from observations of the current period, and refused otherwise."""
    from sqlalchemy import delete, select, text

    from diski9.db.schema import fixture_versions, fixtures

    # what migration 0005 records for a fixture changed before it existed: one
    # ``migration_changed`` version at the fixture's last change (disposable copy only;
    # the append-only guard is lifted here solely to construct that state)
    eng = make_engine(f"sqlite:///{path}")
    with eng.begin() as conn:
        conn.execute(text("DROP TRIGGER fixture_versions_no_delete"))
        conn.execute(delete(fixture_versions).where(fixture_versions.c.fixture_id == S.FIX_B))
        fx = conn.execute(select(fixtures).where(fixtures.c.id == S.FIX_B)).one()
        conn.execute(fixture_versions.insert().values(
            fixture_id=S.FIX_B, recorded_at=S.NOW - minutes * timedelta(minutes=1),
            origin="migration_changed", competition_id=fx.competition_id, season=fx.season,
            home_team_id=fx.home_team_id, away_team_id=fx.away_team_id,
            kickoff_utc=fx.kickoff_utc, venue_id=fx.venue_id, venue_name=fx.venue_name,
            status_short=fx.status_short, content_hash=fx.content_hash))  # fmt: skip
    eng.dispose()
    mb.clear_cache()
    res = ctx(path, S.FIX_B)
    if expect == "ok":
        b = res.provenance["research_context"].baseline
        assert res.status == "ok" and b.matchup.cause == "history_unrecorded"
        assert b.matchup_marker and b.stamp_contract == STAMP_V2
    else:
        assert res.status == "unavailable" and res.reason == expect


# ============================================================ research stamp contracts
def _a(**kw):
    sp = {"source": "model", "label": "Diski 9 Goal Model",
          "estimated_goals": {"home": 1.4, "away": 1.05},
          "probabilities": gm.markets(1.4, 1.05)}  # fmt: skip
    return Baseline.from_starting_point(
        sp, information_cutoff=S.NOW, model_provenance=("1.1", "0123456789abcdef", 42), **kw
    )


LATE = MatchupProvenance(
    (39, 2026, 10, 20),
    S.NOW - H,
    "identity_changed",
    matchup.marker(matchup.identity_tag((39, 2026, 10, 20), S.NOW - H)),
)


def test_legacy_and_enhanced_state_a_stamps():
    legacy = _a()
    assert legacy.stamp == "1.1|42|1.40|1.05" and legacy.stamp_contract == STAMP_V1
    held = _a(matchup=MatchupProvenance((39, 2026, 10, 20), None, None, None))
    assert held.stamp == legacy.stamp and held.stamp_contract == STAMP_V2
    late = _a(matchup=LATE)
    assert late.stamp == f"1.1~{LATE.marker}|42|1.40|1.05"
    assert late.model_version == "1.1"  # the marker is never read as the version
    # a marked stamp under the original contract is refused, never reinterpreted
    with pytest.raises(ValueError):
        dataclasses.replace(legacy, stamp=late.stamp)
    for bad in (f"1.2~{LATE.marker}|42|1.40|1.05",  # another version
                f"1.1~{matchup.marker('x')}|42|1.40|1.05",  # another period's marker
                "1.1|42|1.40|1.05",  # marker missing
                f"1.1~{LATE.marker}|42|1.4|1.05"):  # non-canonical goals  # fmt: skip
        with pytest.raises(ValueError):
            dataclasses.replace(late, stamp=bad)


def test_matchup_marker_is_derived_never_accepted_as_given():
    with pytest.raises(ValueError):
        MatchupProvenance((39, 2026, 10, 20), S.NOW - H, "identity_changed", "0123456789")
    with pytest.raises(ValueError):
        MatchupProvenance((39, 2026, 10, 20), None, None, LATE.marker)
    with pytest.raises(ValueError):
        MatchupProvenance((39, 2026, 10, 20), S.NOW - H, None, LATE.marker)  # no cause


def test_legacy_and_enhanced_state_b_stamps_and_views():
    legacy = EB.baseline_b()
    assert legacy.stamp_contract == STAMP_V1 and "matchup" not in legacy.research_view()
    assert "baseline_freshness" not in legacy.research_view()  # exact legacy view
    hist = EB.baseline_b_historical()
    assert hist.stamp_contract == STAMP_V2 and hist.stamp == legacy.stamp  # held throughout
    with pytest.raises(ValueError):  # a starting point of another matchup period
        Baseline.from_starting_point(
            {"source": "market", "estimated_goals": {"home": 1.6, "away": 1.0},
             "stamp": "mi1|900001|1.60|1.00", "freshness": "fresh", "matchup_marker": "abc"},
            information_cutoff=S.NOW, matchup=EB.MATCHUP)  # fmt: skip
    with pytest.raises(ValueError):  # a historical fit observed after its own snapshot
        dataclasses.replace(hist, snapshot_at=hist.observation_window_end - H)
    with pytest.raises(ValueError):  # freshness is State B only
        dataclasses.replace(_a(matchup=LATE), freshness="fresh")


def test_research_stamp_must_name_the_research_fixture():
    b = _a()  # names fixture 42
    ResearchContext(42, "H", "A", S.NOW + S.DAY, S.NOW, b)
    with pytest.raises(ValueError):
        ResearchContext(43, "H", "A", S.NOW + S.DAY, S.NOW, b)


# ============================================================ seals, revisions, reuse
def test_historical_run_seals_identity_and_freshness(path):
    svc, run, _ = seal(path, S.FIX_B, b_raw(LATER - H), at=LATER)
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    rec = run.record["baseline"]
    assert rec["stamp_contract"] == STAMP_V2 and rec["freshness"] == "historical"
    assert rec["matchup"] == {"identity": list(fh_identity(path, S.FIX_B)), "since": None,
                              "cause": None, "marker": None}  # fmt: skip
    assert rec["snapshot_at"] == (S.NOW - H).isoformat() and rec["fixture_changed"] is False
    assert svc.verify(run.id) == []
    stored = svc.repo._rows[run.id]
    original = stored.record
    stored.record = copy.deepcopy(original)
    stored.record["baseline"]["freshness"] = "fresh"  # tampering breaks the seal
    assert "run record does not match its seal" in svc.verify(run.id)
    stored.record = original


def fh_identity(p, fid):
    eng = make_engine(f"sqlite:///{p}")
    with eng.connect() as conn:
        out = fh.load(conn, fid).current
    eng.dispose()
    return out


def test_legacy_sealed_records_keep_their_shape(path):
    st = _store(path)
    res, c = prepare_research(st, S.FIX_B)
    st.dispose()
    legacy = dataclasses.replace(
        c,
        baseline=dataclasses.replace(
            c.baseline, matchup=None, freshness=None, snapshot_at=None, fixture_changed=None
        ),
    )
    svc = ResearchService(InMemoryRepository())
    run = svc.start(user_id=OWNER, assistant="lucy", origin="button", context=legacy,
                    research_input=res.data["research_input"], provider={"provider": "fake"},
                    requested_at=S.NOW)  # fmt: skip
    run = svc.execute(run.id, FakeProvider(b_raw(S.NOW - 0.5 * H)),
                      completed_at=S.NOW + timedelta(minutes=2))  # fmt: skip
    assert not {"stamp_contract", "matchup", "freshness"} & set(run.record["baseline"])
    assert svc.verify(run.id) == []


def test_revisions_of_a_historical_run_keep_their_chain(path):
    svc, run, _ = seal(path, S.FIX_B, b_raw(LATER - H), at=LATER)
    rev = svc.propose_revision(run.id, b_raw(LATER - H, value=0.05), reason="smaller",
                               proposed_by_kind="user", proposed_by=OWNER,
                               at=LATER + 0.2 * H)  # fmt: skip
    svc.decide_revision(run.id, rev.seq, user_id=OWNER, decision="approved", at=LATER + 0.3 * H)
    assert svc.verify(run.id) == []
    assert svc.repo.get(run.id).record["baseline"]["freshness"] == "historical"


def test_reuse_digest_ignores_only_volatile_age(path):
    a = ctx(path, S.FIX_B, LATER).data["research_input"]
    b = ctx(path, S.FIX_B, LATER + H).data["research_input"]
    assert (
        a["baseline"]["baseline_freshness"]["age_hours_at_request"]
        != (b["baseline"]["baseline_freshness"]["age_hours_at_request"])
    )
    assert ru.reuse_digest(a) == ru.reuse_digest(b)
    fresh = ctx(path, S.FIX_B).data["research_input"]
    assert ru.reuse_digest(fresh) != ru.reuse_digest(a)  # fresh vs historical: material
    mutated = copy.deepcopy(a)
    mutated["baseline"]["baseline_freshness"]["snapshot_captured_at"] = None
    assert ru.reuse_digest(mutated) != ru.reuse_digest(a)  # material fields stay in


def test_reuse_never_crosses_freshness_periods_or_legacy_records(path):
    fresh = ctx(path, S.FIX_B).provenance["research_context"].baseline
    hist = ctx(path, S.FIX_B, LATER).provenance["research_context"].baseline
    rec = sealing.plain({"stamp": fresh.stamp, **cp95d_provenance(fresh)})
    assert "baseline_freshness_changed" in ru._identity_problems(rec, hist)
    assert ru._identity_problems(sealing.plain(cp95d_provenance(hist)), hist) == []
    other = dataclasses.replace(
        hist, matchup=LATE_FOR(hist), stamp=matchup.with_marker(hist.stamp, LATE_FOR(hist).marker)
    )
    assert "matchup_period_changed" in ru._identity_problems(
        sealing.plain(cp95d_provenance(other)), hist
    )
    assert ru._identity_problems({"state": "B", "stamp": hist.stamp}, hist) == [
        "legacy_unverified_matchup"
    ]
    changed = dataclasses.replace(hist, fixture_changed=True, change_recorded_at=S.NOW,
                                  changed_fields=("kickoff",))  # fmt: skip
    assert "fixture_change_disclosure_changed" in ru._identity_problems(
        sealing.plain(cp95d_provenance(changed)), hist
    )


def LATE_FOR(b):  # noqa: N802 - a late-starting period for the same identity
    ident = b.matchup.identity
    return MatchupProvenance(
        ident,
        S.NOW - 2 * H,
        "identity_changed",
        matchup.marker(matchup.identity_tag(ident, S.NOW - 2 * H)),
    )


def test_reuse_candidate_is_offered_across_volatile_age_only(path):
    svc, run, _ = seal(path, S.FIX_B, b_raw(LATER - H), at=LATER)
    st = _store(path, LATER + H)
    res, c = prepare_research(st, S.FIX_B)
    st.dispose()

    class Owner:
        user_id = OWNER

    why = ru.assess(run, svc, res.data["research_input"], c, LATER + H, Owner)
    assert not {"inputs_changed", "baseline_freshness_changed", "matchup_period_changed",
                "legacy_unverified_matchup"} & set(why)  # fmt: skip


# ============================================================ evidence timing (historical)
def test_historical_methodology_and_timing_rules():
    text = methodology.methodology_text("B")
    assert methodology.HISTORICAL_BASELINE_GUIDANCE in text
    assert methodology.HISTORICAL_BASELINE_GUIDANCE not in methodology.methodology_text("A")
    for phrase in ("later confirmation", "Baseline age and evidence age are separate",
                   "not when it happened"):  # fmt: skip
        assert phrase in text


@pytest.mark.parametrize("text, flagged", [
    ("bookmakers have not reacted to the suspension", True),
    ("the market has not caught up with the news", True),
    ("the odds will shorten once this is known", True),
    ("prices have since moved", True),
    ("this is a betting opportunity", True),
    ("the market-implied baseline has already priced the absence", False),
    ("the absence was probably priced in before the window", False),
])  # fmt: skip
def test_unsupported_market_dynamics_are_strong_exposure(text, flagged):
    hits = exposure.strong_hits(text)
    assert bool(hits.get("M5") or hits.get("M6")) is flagged


# ============================================================ trusted post-seal comparison
def _analytics(svc, p, at):
    return ResearchAnalytics(_store(p, at), svc, OWNER,
                             context=ExecutionContext("post_seal_workflow"),
                             clock=lambda: at)  # fmt: skip


def test_post_seal_historical_comparison_is_indicative(path):
    svc, run, _ = seal(path, S.FIX_B, b_raw(LATER - H), at=LATER)
    res = _analytics(svc, path, LATER + H).market_comparison(run.id)
    assert res.status == "ok"  # stale current prices are shown as indicative only
    assert res.data["baseline_provenance"]["freshness"] == "historical"
    assert res.data["baseline_provenance"]["baseline_prices_currently_actionable"] is False
    assert any("historical market-implied baseline" in n for n in res.notes)
    assert res.data["eligible_positive_ev"] == []  # never current value
    for v in res.data["views"]:
        assert not any(m["eligible_for_current_value"] for m in v["markets"].values())


def test_research_time_comparison_reproduces_a_historical_fit_at_its_snapshot(path):
    svc, run, _ = seal(path, S.FIX_B, b_raw(LATER - H), at=LATER)
    an = _analytics(svc, path, LATER + H)
    with an.store.read() as conn:
        assert an._reproduced(run, conn, LATER) is True  # at snapshot_at, not as_of


def test_current_comparison_is_refused_after_a_matchup_change(path):
    svc, run, _ = seal(path, S.FIX_B, b_raw(S.NOW - 0.5 * H))
    change(path, S.FIX_B, S.SUNDERLAND, S.ARSENAL, when=S.NOW + 0.5 * H, refresh=True)
    collect(path, S.FIX_B, when=S.NOW + 0.6 * H)
    res = _analytics(svc, path, S.NOW + H).market_comparison(run.id)
    assert res.status == "refused" and res.reason == "matchup_changed"
    assert svc.repo.get(run.id).revealed_at is None  # nothing revealed


# ============================================================ owner tools
def test_owner_tool_identity_and_relation_are_separate_from_numbers():
    hist = EB.baseline_b_historical()
    info = research_identity(hist)
    assert info["matchup_identity"] == "verified" and info["freshness"] == "historical"
    assert info["baseline_prices_currently_actionable"] is False
    same = matchup_relation(hist, f"mi1|{EB.FIXTURE[0]}|1.62|1.05")
    assert same["relation"] == "same_matchup_period"
    marked = matchup.with_marker(f"mi1|{EB.FIXTURE[0]}|1.62|1.05", "0123456789")
    assert matchup_relation(hist, marked)["relation"] == "different_matchup_period"  # equal numbers
    legacy = EB.baseline_b()
    assert research_identity(legacy)["matchup_identity"] == "unverified_legacy"
    assert matchup_relation(legacy, legacy.stamp)["relation"] == "unverifiable_legacy_research"
    assert matchup_relation(hist, None)["relation"] == "no_other_baseline"


def test_state_c_reason_codes_are_genuine_only_for_true_unavailability():
    for code, genuine in (("no_odds", True), ("no_reliable_fit", True),
                          ("history_uncertain", False), ("search_limit", False)):  # fmt: skip
        b = Baseline.from_starting_point(None, information_cutoff=None, unavailable_reason="x",
                                         matchup=EB.MATCHUP, unavailable_code=code)  # fmt: skip
        assert b.research_view()["numerical_baseline_unavailable"]["genuine"] is genuine


def test_reuse_provenance_check_includes_the_identity_rules(path):
    """Through the composed sealed-provenance check reuse applies (defence in depth: the
    reuse digest also differs, but the identity rule must stand on its own)."""
    fresh = ctx(path, S.FIX_B).provenance["research_context"].baseline
    hist = ctx(path, S.FIX_B, LATER).provenance["research_context"].baseline
    rec = sealing.plain({"state": "B", "stamp": fresh.stamp,
                         "information_cutoff": fresh.information_cutoff,
                         "observation_window_end": fresh.observation_window_end,
                         **cp95d_provenance(fresh)})  # fmt: skip
    assert "baseline_freshness_changed" in ru._provenance_problems(rec, hist)
    legacy = {k: rec[k] for k in ("state", "stamp", "information_cutoff",
                                  "observation_window_end")}  # fmt: skip
    assert "legacy_unverified_matchup" in ru._provenance_problems(legacy, hist)
