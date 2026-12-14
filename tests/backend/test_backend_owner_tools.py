"""CP9.4-C on PostgreSQL: the read-only owner, Weekly Challenge, portfolio and Your
View tools (``diski9.owner_tools``) over the real services, editions, drafts, entries,
submissions, ``submission_views``, Your View and the CP9.2 research repository.

Covered: trusted execution context and entitlements; cross-user isolation for every
private tool and for the new ``submission_views`` reader; database-level read-only
enforcement (the engine binding, reused services and the research repository) plus the
SQL-statement and unchanged-record safeguards; original, latest and historical edition
selection; a submission on an older edition; withdrawn entries and non-editable drafts;
missing provenance never reconstructed; Your View statuses; live vs frozen baseline
comparisons for States A, B and C; original and approved revisions only; no reveal; no
provider calls."""

from __future__ import annotations

import contextlib
import dataclasses
import inspect
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from rolling_helpers import confirm as rolling_confirm
from rolling_helpers import keys_excluding, now_of, publish_rolling, reprice, save
from svc_helpers import principal, this_week, valid_keys, wait_until

from diski9.backend.auth.permissions import Principal
from diski9.backend.db import db_now, read_only, transaction
from diski9.backend.devdata import _odds, dev_snapshot
from diski9.backend.repositories.match_research import PostgresResearchRepository
from diski9.backend.services import drafts, editions
from diski9.backend.services import entries as es
from diski9.backend.services import rounds as svc
from diski9.backend.services import your_view as yv
from diski9.backend.services.common import PersistenceFailed, ValidationFailed
from diski9.football_tools import FootballStore
from diski9.football_tools.analytics import ExecutionContext
from diski9.football_tools.research_input import prepare_research
from diski9.match_research.lifecycle import ResearchService
from diski9.match_research.provider import FakeProvider
from diski9.owner_tools import OPERATIONS, OwnerTools, OwnerToolsRefused, adapters
from diski9.screener import goal_model as gm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import football_tools_store as S  # noqa: E402
from tests.match_research_examples import proposal  # noqa: E402
from tests.test_football_tools_analytics import UNDER, single  # noqa: E402

CONVERSATION = ExecutionContext("conversation")
POST_SEAL = ExecutionContext("post_seal_workflow")
ORIGINAL = ExecutionContext("original_research")
NAMES = {"HOME": "home", "DRAW": "draw", "AWAY": "away", "BTTS_YES": "btts_yes",
         "BTTS_NO": "btts_no", "OVER_2_5": "over", "UNDER_2_5": "under"}  # fmt: skip
WRITE_WORDS = ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "MERGE", "CREATE", "ALTER", "DROP",
               "GRANT", "REVOKE", "COPY", "LOCK")  # fmt: skip


# ------------------------------------------------------------------ fixtures and world
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("pg_owner_tools") / "store.sqlite"
    S.build(path)
    return path


@pytest.fixture
def store(store_path):
    st = FootballStore(f"sqlite:///{store_path}", clock=lambda: S.NOW)
    yield st
    st.dispose()


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


@pytest.fixture(autouse=True)
def no_provider_calls(monkeypatch):
    """Any HTTP request during an owner-tool test fails it (no API-Football, no
    provider of any kind)."""

    def refuse(*a, **k):
        raise AssertionError("no network request is allowed from the owner tools")

    monkeypatch.setattr(httpx.Client, "send", refuse)
    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)


def lucy(engine) -> Principal:
    return dataclasses.replace(principal(engine), features=frozenset({"lucy.research"}))


def tools(engine, p, store=None, context=CONVERSATION, **kw) -> OwnerTools:
    kw.setdefault("include_development", True)
    kw.setdefault("research_db_role", "diski9_app")
    return OwnerTools(engine, p, context=context, store=store, **kw)


def consistent(snap, fid, lh=1.6, la=1.1, goals=None):
    """``snap`` with fixture ``fid`` priced consistently with (lh, la), with the given
    Goal Model estimate (None: no independent estimate, so a market-implied fit)."""
    m = gm.markets(lh, la)
    outs = tuple(
        dataclasses.replace(o, market_probability=m[NAMES[str(o.outcome)]],
                            reference_odds=_odds(m[NAMES[str(o.outcome)]]),
                            model_probability=None if goals is None else o.model_probability)
        if o.fixture_id == fid else o for o in snap.outcomes)  # fmt: skip
    fx = tuple(dataclasses.replace(f, estimated_goals=goals) if f.fixture_id == fid else f
               for f in snap.fixtures)  # fmt: skip
    return dataclasses.replace(snap, fixtures=fx, outcomes=outs)


def remap(mapping: dict):
    """A snapshot transform giving dev fixtures the synthetic store's ids:
    ``{position: (new id, estimated goals or None, consistent prices?)}``."""

    def go(snap):
        for pos, (new, goals, priced) in mapping.items():
            old = snap.fixtures[pos].fixture_id
            snap = dataclasses.replace(
                snap,
                fixtures=tuple(dataclasses.replace(f, fixture_id=new) if f.fixture_id == old
                               else f for f in snap.fixtures),
                outcomes=tuple(dataclasses.replace(o, fixture_id=new) if o.fixture_id == old
                               else o for o in snap.outcomes),
            )  # fmt: skip
            if priced == "inconsistent":  # no reliable market-implied fit: State C
                bad = {"HOME": 0.70, "DRAW": 0.05, "AWAY": 0.25, "BTTS_YES": 0.90,
                       "BTTS_NO": 0.10, "OVER_2_5": 0.10, "UNDER_2_5": 0.90}  # fmt: skip
                snap = dataclasses.replace(snap, outcomes=tuple(
                    dataclasses.replace(o, market_probability=bad[str(o.outcome)],
                                        reference_odds=_odds(bad[str(o.outcome)]),
                                        model_probability=None)
                    if o.fixture_id == new else o for o in snap.outcomes), fixtures=tuple(
                    dataclasses.replace(f, estimated_goals=None) if f.fixture_id == new else f
                    for f in snap.fixtures))  # fmt: skip
            elif priced:
                snap = consistent(snap, new, goals=goals)
            else:
                snap = dataclasses.replace(snap, fixtures=tuple(
                    dataclasses.replace(f, estimated_goals=goals) if f.fixture_id == new else f
                    for f in snap.fixtures))  # fmt: skip
        return snap

    return go


A_GOALS = (1.40, 1.05)
WORLD_MAP = {
    0: (S.FIX_A, A_GOALS, False),
    1: (S.FIX_B, None, True),
    2: (S.FIX_C, None, "inconsistent"),
}


def publish_hist(engine, op, *, transform=None, deadline_in=timedelta(hours=2), seed=2026):
    """A historical-rules (settle/v1) development round, optionally transformed."""
    with transaction(engine) as conn:
        now = db_now(conn)
        cfg = svc.schedule_config(conn)
    from pg_helpers import unique

    code = unique("dev-oc")
    snap = dev_snapshot(code, now, now + deadline_in + timedelta(minutes=15), seed=seed,
                        config=cfg)  # fmt: skip
    if transform:
        snap = transform(snap)
    start, end = this_week(snap.window, now)
    v = svc.create_round(engine, op, code=code, window_start=start, window_end=end,
                         development=True)  # fmt: skip
    return svc.publish_round(engine, op, v.id, snap, source="development"), snap


def legacy(ctx):
    """The context as a run sealed before CP9.5-A saw it: no Goal Model provenance and no
    State A stamp (the shape of every historical State A record)."""
    b = dataclasses.replace(ctx.baseline, model_version=None, model_params_hash=None,
                            stamp=None, matchup=None)  # fmt: skip
    return dataclasses.replace(ctx, baseline=b)


def research(engine, store, p, fixture_id, raw, *, legacy_run=False):
    """A sealed research run for ``p`` through the worker role (CP9.2 lifecycle).
    ``legacy_run``: shaped like a pre-CP9.5-A State A run (no recorded provenance)."""
    worker = ResearchService(PostgresResearchRepository(engine, user_id=p.user_id,
                                                        db_role="diski9_research"))  # fmt: skip
    res, ctx = prepare_research(store, fixture_id)
    if legacy_run:
        ctx = legacy(ctx)
    run = worker.start(user_id=str(p.user_id), assistant="lucy", origin="button", context=ctx,
                       research_input=res.data["research_input"], provider={"provider": "fake"},
                       requested_at=S.NOW)  # fmt: skip
    return worker.execute(run.id, FakeProvider(raw), completed_at=S.NOW + timedelta(minutes=2))


def web(engine, p):
    return ResearchService(PostgresResearchRepository(engine, user_id=p.user_id,
                                                      db_role="diski9_app"))  # fmt: skip


def a_run(engine, store, p, value=-0.15, *, legacy_run=False):
    run = research(engine, store, p, S.FIX_A, single("A", "home", value), legacy_run=legacy_run)
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    return run


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield f"{path}.{k}", k, v
            yield from walk(v, f"{path}.{k}")
    elif isinstance(obj, list | tuple):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")


def state(context=0.0, squad=0.0, manual=0.0, side="home") -> dict:
    s = yv.zero_state()
    s["context"][side], s["cats"]["squad"][side], s["manual"][side] = context, squad, manual
    return s


def snapshot_of_private_state(engine, user_ids) -> dict:
    """Counts, versions and timestamps of every private and frozen table the tools read."""
    q = {
        "drafts": "SELECT count(*), coalesce(sum(version),0), max(updated_at) FROM "
                  "app.portfolio_drafts WHERE user_id = ANY(:u)",
        "views": "SELECT count(*), coalesce(sum(version),0), max(updated_at) FROM "
                 "app.your_view_adjustments WHERE user_id = ANY(:u)",
        "entries": "SELECT count(*), coalesce(sum(version),0), max(created_at) FROM app.entries "
                   "WHERE user_id = ANY(:u)",
        "events": "SELECT count(*) FROM app.entry_events",
        "submissions": "SELECT count(*), max(submitted_at) FROM app.submissions",
        "submission_views": "SELECT count(*), max(created_at) FROM app.submission_views",
        "editions": "SELECT count(*), max(created_at) FROM app.round_snapshots",
        "runs": "SELECT count(*), count(revealed_at), max(revealed_at) FROM match_research.runs",
        "revisions": "SELECT count(*), count(decision) FROM match_research.revisions",
    }  # fmt: skip
    with transaction(engine) as conn:
        return {k: tuple(conn.execute(sa.text(v), {"u": list(user_ids)}).one())
                for k, v in q.items()}  # fmt: skip


# ------------------------------------------------------------------ construction and context
def test_construction_needs_a_trusted_context_and_entitlement(engine, store):
    p = lucy(engine)
    with pytest.raises(TypeError):
        OwnerTools(engine, p)  # the context is mandatory (no default)
    for bad in ("conversation", None, {"kind": "conversation"}, ORIGINAL):
        with pytest.raises(OwnerToolsRefused):
            OwnerTools(engine, p, context=bad)
    with pytest.raises(OwnerToolsRefused):  # no lucy.research feature
        OwnerTools(engine, principal(engine), context=CONVERSATION)
    with pytest.raises(OwnerToolsRefused):  # no PERSIST_OWN_ANALYSIS (not onboarded)
        OwnerTools(engine, dataclasses.replace(p, onboarded=False), context=CONVERSATION)
    with pytest.raises(OwnerToolsRefused):  # a bare user id is not a principal
        OwnerTools(engine, str(p.user_id), context=CONVERSATION)
    t = tools(engine, p, store)
    for name in ("_context", "_principal", "_engine", "context", "anything"):
        with pytest.raises(AttributeError):
            setattr(t, name, ORIGINAL)
    assert t.context is CONVERSATION
    assert tools(engine, p, store, context=POST_SEAL).context is POST_SEAL


def test_no_method_accepts_identity_context_or_sql(engine):
    allowed = {"round_code", "edition", "fixture_id", "view_context", "run_id", "edition_basis"}
    # CP9.7 Stage 3b (P9-CP97-3B-IMPL): portfolio_what_if's scenario arguments - the
    # portfolio kind, the basis, the explicit replacements and the snapshot fingerprint
    # being discussed; none is an identity, a context or SQL
    allowed |= {"portfolio_kind", "basis", "replacements", "based_on"}
    for name in OPERATIONS:
        params = set(inspect.signature(getattr(OwnerTools, name)).parameters) - {"self"}
        assert params <= allowed, (name, params)
        for p in params:
            assert not any(w in p for w in ("user", "owner", "principal", "sql", "context",
                                             "query", "uid")) or p == "view_context", p  # fmt: skip


def test_context_and_entitlement_are_rechecked_on_every_call(engine, store):
    p = lucy(engine)
    t = tools(engine, p, store)
    assert t.challenge_overview().status in ("ok", "unavailable")
    object.__setattr__(t, "_principal", dataclasses.replace(p, features=frozenset()))
    r = t.challenge_overview()
    assert r.status == "refused" and r.reason == "not_entitled"
    t2 = tools(engine, p, store)
    object.__setattr__(t2, "_context", ORIGINAL)  # forced past the guard: still refused
    assert t2.my_selections().reason == "context_not_permitted"


def test_original_research_never_gets_owner_tools_across_fixtures(engine, store, op):
    """Whatever the fixture, round or reveal history (a revealed run on another
    fixture), an original-research execution cannot construct the tools."""
    p = lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4411, transform=remap(WORLD_MAP))
    run = a_run(engine, store, p)
    from diski9.football_tools.analytics import ResearchAnalytics

    revealed = ResearchAnalytics(store, web(engine, p), str(p.user_id), context=POST_SEAL,
                                 clock=lambda: S.NOW + timedelta(hours=1)).market_comparison(run.id)  # fmt: skip
    assert revealed.status == "ok" and revealed.data["revealed_at"]
    for _ in (S.FIX_A, S.FIX_B, S.FIX_C, view.code):
        with pytest.raises(OwnerToolsRefused):
            OwnerTools(engine, p, context=ORIGINAL, store=store, include_development=True)


# ------------------------------------------------------------------ editions
def test_overview_and_edition_selection(engine, store, op):
    p = lucy(engine)
    view, snap, _ = publish_rolling(engine, op, seed=4412, transform=remap(WORLD_MAP))
    e2 = reprice(snap, now_of(engine))
    editions.publish_edition(engine, svc.SYSTEM, view.id, e2, source="development")
    e3 = consistent(reprice(snap, now_of(engine)), S.FIX_A, goals=(1.50, 1.00))
    editions.publish_edition(engine, svc.SYSTEM, view.id, e3, source="development")
    t = tools(engine, p, store)
    ov = t.challenge_overview(view.code)
    assert ov.status == "ok"
    d = ov.data
    assert d["round"]["code"] == view.code and d["round"]["rolling_entry"] is True
    assert d["editions"]["count"] == 3
    assert d["editions"]["original"]["edition"] == 1 and d["editions"]["original"]["is_original"]
    assert d["editions"]["latest"]["edition"] == 3 and d["editions"]["latest"]["is_latest"]
    assert d["draft"] == {"context": "draft_context", "saved": False, "selections": 0,
                          "version": 0, "saved_at": None, "editable": True}  # fmt: skip
    assert d["entry"]["state"] == "none" and d["entry"]["submission"] is None

    default = t.edition_fixtures(view.code)
    assert default.data["edition"]["edition"] == 3
    assert default.data["edition"]["context"] == "latest_edition"
    assert default.data["edition"]["requested"] is None
    assert any("latest edition was used" in n for n in default.notes)
    orig = t.edition_fixtures(view.code, edition="original", fixture_id=S.FIX_A)
    hist = t.edition_fixtures(view.code, edition=2, fixture_id=S.FIX_A)
    latest = t.edition_fixtures(view.code, edition="latest", fixture_id=S.FIX_A)
    assert orig.data["edition"]["edition"] == 1
    assert orig.data["edition"]["context"] == "original_published_edition"
    assert hist.data["edition"]["context"] == "requested_edition"
    assert hist.data["edition"]["edition"] == 2 and not hist.data["edition"]["is_latest"]
    fa = [x["frozen_baseline"] for x in (orig.data["fixtures"][0], latest.data["fixtures"][0])]
    assert fa[0]["stamp"].endswith(f"|{S.FIX_A}|1.40|1.05") and fa[0]["source"] == "goal_model"
    assert fa[1]["stamp"].endswith(f"|{S.FIX_A}|1.50|1.00")
    offers = orig.data["fixtures"][0]["offers"]
    assert offers and all(o["price_label"] == "frozen_edition_reference_price" for o in offers)
    assert any("not current prices" in n for n in orig.notes)
    b = t.edition_fixtures(view.code, edition=1, fixture_id=S.FIX_B).data["fixtures"][0]
    assert b["frozen_baseline"]["source"] == "market_implied"
    assert b["frozen_baseline"]["stamp"].startswith("mi")
    c = t.edition_fixtures(view.code, edition=1, fixture_id=S.FIX_C).data["fixtures"][0]
    assert c["frozen_baseline"] == {"stamp": None, "source": "none", "starting": None}
    assert t.edition_fixtures(view.code, edition=9).reason == "edition_not_found"
    assert t.edition_fixtures(view.code, fixture_id=123).reason == "fixture_not_in_edition"
    for bad in ({"edition": 0}, {"edition": True}, {"edition": "newest"}, {"fixture_id": -1},
                {"round_code": "x' OR 1=1 --"}):  # fmt: skip
        assert t.edition_fixtures(**({"round_code": view.code} | bad)).reason == "invalid_request"
    assert t.edition_fixtures("no-such-round").reason == "round_not_found"


def test_development_rounds_follow_the_deployment_visibility(engine, store, op):
    p = lucy(engine)
    view, _ = publish_hist(engine, op, seed=4413)
    hidden = tools(engine, p, store, include_development=False)
    for r in (hidden.challenge_overview(view.code), hidden.my_selections(view.code),
              hidden.edition_fixtures(view.code)):  # fmt: skip
        assert r.status == "not_found" and r.reason == "round_not_found"
    assert tools(engine, p, store).challenge_overview(view.code).status == "ok"


# ------------------------------------------------------------------ selections and provenance
def _rolling_submission(engine, op, store, seed, **publish):
    """A rolling round: the owner saves a round view on FIX_A (edition 2 baseline), then
    confirms on edition 3; a newer edition 4 follows the confirmation. ``publish`` is
    passed to :func:`publish_rolling` (e.g. ``close_at``)."""
    p = lucy(engine)
    view, snap, _ = publish_rolling(engine, op, seed=seed, transform=remap(WORLD_MAP), **publish)
    ed = lambda c: editions.publish_edition(engine, svc.SYSTEM, view.id, c,  # noqa: E731
                                            source="development")  # fmt: skip
    ed(reprice(snap, now_of(engine)))
    ctx = yv.RoundContext(view.id, S.FIX_A)
    saved = yv.save_your_view(engine, p, ctx, state(squad=-0.10, manual=0.05),
                              expected_version=0)  # fmt: skip
    ed(reprice(snap, now_of(engine)))
    keys = [{"fixture_id": S.FIX_A, "market": "1X2", "outcome": "HOME"}]
    keys += keys_excluding(snap, exclude={S.FIX_A, S.FIX_B, S.FIX_C}, n=8)
    keys = _completable(snap, keys)
    d = save(engine, p, view, keys)
    rolling_confirm(engine, p, view, d)
    ed(reprice(snap, now_of(engine)))
    return p, view, snap, saved


def _completable(snap, keys):
    """Nine selections the builder's rules accept, always including an outcome of the
    first key's fixture (``FIX_A``) and never FIX_B or FIX_C."""
    from diski9.challenge.structured import selection_blocks

    pool, want = list(snap.outcomes), keys[0]["fixture_id"]
    for first in (o for o in pool if o.fixture_id == want):
        chosen = [first]
        for o in pool:
            if len(chosen) == 9:
                break
            if o.fixture_id in (want, S.FIX_B, S.FIX_C):
                continue
            if selection_blocks(chosen, pool, snap.snapshot_at, snap.config).get(o.key) is None:
                chosen.append(o)
        if len(chosen) == 9 and selection_blocks(
                [], pool, snap.snapshot_at, snap.config).get(first.key) is None:  # fmt: skip
            return [{"fixture_id": o.fixture_id, "market": str(o.market),
                     "outcome": str(o.outcome)} for o in chosen]  # fmt: skip
    raise AssertionError("no completable portfolio including the fixture")


def test_submission_keeps_its_older_edition_with_recorded_provenance(engine, store, op):
    p, view, _, saved = _rolling_submission(engine, op, store, 4414)
    t = tools(engine, p, store)
    r = t.my_selections(view.code)
    assert r.status == "ok"
    sub = r.data["submission"]
    assert sub["context"] == "submission_frozen_edition"
    assert sub["edition"]["edition"] == 3 and sub["edition"]["latest_edition"] == 4
    assert sub["newer_edition_available"] is True and not sub["edition"]["is_latest"]
    assert any("not substituted" in n for n in r.notes)
    assert len(sub["selections"]) == 9
    assert all(x["view_at_submission"]["recorded"] for x in sub["selections"])
    personal = [x for x in sub["selections"] if x["view_at_submission"]["view_kind"] == "personal"]
    assert len(personal) == 1 and personal[0]["fixture_id"] == S.FIX_A
    rec = personal[0]["view_at_submission"]
    assert rec["original_baseline_identity"]["stamp"] == saved.stored_context
    assert rec["saved_goals"] == saved.saved_goals and rec["baseline_source"] == "goal_model"
    assert {x["view_at_submission"]["view_kind"] for x in sub["selections"]} == {
        "personal",
        "fallback",
    }
    assert r.data["draft"]["context"] == "draft_context" and r.data["draft"]["editable"]
    assert r.data["entry"]["state"] == "confirmed" and r.data["entry"]["active"]
    ov = t.challenge_overview(view.code).data
    assert ov["entry"]["submission"]["edition"] == 3
    assert ov["entry"]["submission"]["newer_edition_available"] is True
    rec = t.my_portfolio_review(view.code).data["recorded_submission"]
    assert rec["label"] == "recorded_at_submission" and rec["edition"] == 3
    assert rec["versions"]["rules"] == "rolling/v1" and rec["inputs_hash"]
    with transaction(engine) as conn:
        stored = conn.execute(sa.text(
            "SELECT p_recover_market, expected_gross_market FROM app.submissions WHERE user_id "
            "= :u"), {"u": p.user_id}).one()  # fmt: skip
    assert (rec["p_recover_market"], rec["expected_gross_market"]) == tuple(stored)


def test_submission_views_reader_enforces_ownership(engine, store, op):
    p, view, _, _ = _rolling_submission(engine, op, store, 4415)
    other = lucy(engine)
    with read_only(engine) as conn:
        mine = adapters.submission_views(conn, p.user_id, view.id)
        theirs = adapters.submission_views(conn, other.user_id, view.id)
        assert adapters.current_submission(conn, other.user_id, view.id) is None
        sub_id = adapters.current_submission(conn, p.user_id, view.id)["id"]
    assert len(mine) == 9 and theirs == {}
    # the reader takes no submission id: ownership comes from the caller's own entry
    params = set(inspect.signature(adapters.submission_views).parameters)
    assert params == {"conn", "user_id", "round_id"}
    t = tools(engine, other, store)
    r = t.my_selections(view.code)
    assert r.data["submission"] is None and r.data["entry"]["state"] == "none"
    assert str(sub_id) not in str(r.model_view())
    assert t.my_portfolio_review(view.code).data["recorded_submission"] is None
    assert t.challenge_overview(view.code).data["entry"]["submission"] is None


def test_withdrawn_entry_and_missing_provenance(engine, store, op):
    """Historical rules record no submission views: none are shown and nothing is
    reconstructed from the (still saved) Your View. A withdrawn entry has no active
    submission."""
    p = lucy(engine)
    view, snap = publish_hist(engine, op, seed=4416, transform=remap(WORLD_MAP))
    keys = valid_keys(snap)
    fid = keys[0]["fixture_id"]
    with contextlib.suppress(ValidationFailed):  # (a fixture with no frozen baseline)
        yv.save_your_view(engine, p, yv.RoundContext(view.id, fid), state(squad=0.2),
                          expected_version=0)  # fmt: skip
    d = drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    entry = es.confirm_entry(engine, p, view.id, draft_version=d.version,
                             expected_entry_version=0, idempotency_key="oc-" + "x" * 20 + str(4416))  # fmt: skip
    t = tools(engine, p, store)
    sub = t.my_selections(view.code).data["submission"]
    assert all(x["view_at_submission"] == {"recorded": False, "reason": "not_recorded_by_rules"}
               for x in sub["selections"])  # fmt: skip
    es.withdraw_entry(engine, p, view.id, expected_entry_version=entry.version)
    r = t.my_selections(view.code)
    assert r.data["entry"]["state"] == "withdrawn" and r.data["entry"]["active"] is False
    assert r.data["submission"] is None
    assert [h["kind"] for h in r.data["entry"]["history"]] == ["confirmed", "withdrawn"]
    assert any("withdrawn" in n for n in r.notes)
    ov = t.challenge_overview(view.code).data
    assert ov["entry"]["state"] == "withdrawn" and ov["entry"]["submission"] is None
    assert t.my_portfolio_review(view.code).data["recorded_submission"] is None


def test_locked_round_draft_is_not_editable(engine, store, op):
    p = lucy(engine)
    view, snap = publish_hist(engine, op, seed=4417, deadline_in=timedelta(seconds=4))
    keys = valid_keys(snap)
    d = drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    es.confirm_entry(engine, p, view.id, draft_version=d.version, expected_entry_version=0,
                     idempotency_key="oc-" + "y" * 20 + "4417")  # fmt: skip
    wait_until(engine, view.deadline_at)
    svc.lock_round(engine, svc.SYSTEM, view.id)
    t = tools(engine, p, store)
    r = t.my_selections(view.code)
    assert r.data["round"]["status"] == "locked"
    assert r.data["draft"]["editable"] is False and r.data["entry"]["locked"] is True
    assert r.data["submission"]["locked"] is True
    assert r.data["submission"]["locked_submission_is_current"] is True
    review = t.my_portfolio_review(view.code).data["draft_review"]
    assert review["editable"] is False and review["context"] == "draft_review"


# ------------------------------------------------------------------ Your View
def test_your_view_statuses_and_derived_goals(engine, store, op):
    p = lucy(engine)
    view, snap, _ = publish_rolling(engine, op, seed=4418, transform=remap(WORLD_MAP))
    t = tools(engine, p, store)
    none = t.my_your_view(S.FIX_A, round_code=view.code)
    assert none.data["status"] == "none" and none.data["saved_goals"] is None
    ctx = yv.RoundContext(view.id, S.FIX_A)
    saved = yv.save_your_view(engine, p, ctx, state(squad=-0.10, manual=0.05),
                              expected_version=0)  # fmt: skip
    act = t.my_your_view(S.FIX_A, round_code=view.code).data
    assert act["status"] == "active" and act["context"] == "challenge_edition"
    assert act["stored_baseline"]["stamp"] == saved.stored_context
    assert (act["stored_baseline"]["home"], act["stored_baseline"]["away"]) == A_GOALS
    assert act["adjustments"]["home"]["squad"] == Decimal("-0.10")
    assert act["adjustments"]["home"]["manual"] == Decimal("0.05")
    assert act["saved_goals"] == {"home": 1.35, "away": 1.05, "derived": True, "persisted": False}
    assert act["saved_goals"]["home"] == yv.saved_goals(yv.parse_stamp(saved.stored_context),
                                                        saved.state)["home"]  # fmt: skip
    editions.publish_edition(engine, svc.SYSTEM, view.id,
                             consistent(reprice(snap, now_of(engine)), S.FIX_A, goals=(1.60, 1.00)),
                             source="development")  # fmt: skip
    pres = t.my_your_view(S.FIX_A, round_code=view.code).data
    assert pres["status"] == "preserved" and pres["baseline_matches_current"] is False
    assert pres["saved_goals"]["home"] == 1.35  # kept on its own baseline, never rebased
    assert pres["current_baseline_stamp"].endswith("|1.60|1.00")
    assert pres["baseline_edition"]["edition"] == 2
    # historical rules: a stored stamp that is not the frozen one is incompatible
    hview, hsnap = publish_hist(engine, op, seed=4419, transform=remap(WORLD_MAP))
    hctx = yv.RoundContext(hview.id, S.FIX_A)
    yv.save_your_view(engine, p, hctx, state(squad=0.2), expected_version=0)
    with transaction(engine) as conn:
        conn.execute(sa.text("UPDATE app.your_view_adjustments SET model_context = :c WHERE "
                             "user_id = :u AND fixture_id = :f AND context_kind = 'round' AND "
                             "snapshot_id = (SELECT min(id) FROM app.round_snapshots WHERE "
                             "round_id = :r)"),
                     {"c": f"1.0|{S.FIX_A}|9.00|9.00", "u": p.user_id, "f": S.FIX_A,
                      "r": hview.id})  # fmt: skip
    inc = t.my_your_view(S.FIX_A, round_code=hview.code).data
    assert inc["status"] == "incompatible" and inc["adjustments"] is None
    assert inc["saved_goals"] is None and inc["stored_baseline"]["home"] == 9.0
    c_roll = t.my_your_view(S.FIX_C, round_code=view.code).data  # rolling: resolves, no baseline
    assert c_roll["status"] == "none" and c_roll["current_baseline_stamp"] is None
    assert t.my_your_view(S.FIX_C, round_code=hview.code).reason == "no_frozen_baseline"
    assert t.my_your_view(424242, round_code=view.code).reason == "fixture_not_in_round"
    other = tools(engine, lucy(engine), store)
    assert other.my_your_view(S.FIX_A, round_code=view.code).data["status"] == "none"
    assert t.my_your_view(True).reason == "invalid_request"
    assert t.my_your_view(S.FIX_A, view_context="execution").reason == "invalid_request"


def test_live_your_view_including_no_live_baseline(engine, store):
    p = lucy(engine)
    t = tools(engine, p, store)
    stamp, st = t._live_stamp(S.FIX_A)
    assert st == "A" and stamp.startswith(f"{gm.GOAL_MODEL_VERSION}|{S.FIX_A}|")
    yv.save_your_view(engine, p, yv.LiveContext(S.FIX_A, stamp), state(context=0.10),
                      expected_version=0)  # fmt: skip
    live = t.my_your_view(S.FIX_A, view_context="live").data
    assert live["context"] == "live_research" and live["status"] == "active"
    b_stamp, st = t._live_stamp(S.FIX_B)
    assert st == "B" and b_stamp.startswith("mi")
    # State C now: a stored live row is read under the preservation rule, not rebased
    yv.save_your_view(engine, p, yv.LiveContext(S.FIX_C, f"1.1|{S.FIX_C}|1.20|1.00"),
                      state(squad=0.15), expected_version=0)  # fmt: skip
    c = t.my_your_view(S.FIX_C, view_context="live").data
    assert c["status"] == "preserved" and c["current_baseline_stamp"] is None
    assert c["saved_goals"]["home"] == 1.35 and c["live_baseline"] == "no_live_baseline"
    other = tools(engine, lucy(engine), store)
    assert other.my_your_view(S.FIX_A, view_context="live").data["status"] == "none"
    assert other.my_your_view(S.FIX_C, view_context="live").data["status"] == "none"


# ------------------------------------------------------------------ research comparisons
def test_state_a_live_and_frozen_comparison(engine, store, op):
    p = lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4420, transform=remap(WORLD_MAP))
    yv.save_your_view(engine, p, yv.RoundContext(view.id, S.FIX_A),
                      state(squad=-0.10, manual=0.05), expected_version=0)  # fmt: skip
    t = tools(engine, p, store)
    stamp, _ = t._live_stamp(S.FIX_A)
    yv.save_your_view(engine, p, yv.LiveContext(S.FIX_A, stamp), state(context=0.10),
                      expected_version=0)  # fmt: skip
    run = a_run(engine, store, p, legacy_run=True)
    before = snapshot_of_private_state(engine, [p.user_id])
    r = t.compare_with_research(run.id, round_code=view.code)
    assert r.status == "ok", r
    d = r.data
    assert d["application_supported"] is False
    base = d["research"]["baseline"]
    assert d["research"]["state"] == "A" and base["identity"] == "unverified"
    assert base["stamp"] is None and base["goal_model_version_at_research"] is None
    assert base["goal_model_version_unavailable_reason"] == "not_recorded_in_sealed_run"
    assert base["descriptive_stamp_goal_model_version"] == gm.GOAL_MODEL_VERSION
    assert base["descriptive_stamp"].startswith(f"{gm.GOAL_MODEL_VERSION}|{S.FIX_A}|")
    assert "not the research run's recorded identity" in base["descriptive_stamp_note"]
    rs = base["starting"]
    # live research context: the owner's live view (context +0.10) vs Lucy (squad -0.15)
    live = d["live_research"]["comparisons"][0]
    assert d["live_research"]["owner_view"]["status"] == "active"
    h = live["sides"]["home"]
    assert h["frozen_edition_start"] is None and h["baseline_drift"] is None
    assert h["research_start"] == rs["home"] and h["research_adjusted"] == rs["home"] - Decimal(
        "0.15")  # fmt: skip
    live_base = Decimal(stamp.split("|")[2])
    assert h["owner_saved_baseline"] == live_base
    assert h["owner_saved_goals"] == live_base + Decimal("0.10")
    assert h["total_difference"] == h["research_adjusted"] - h["owner_saved_goals"]
    assert sum(h["decomposition"].values()) == h["total_difference"]
    assert live["baseline_matches_edition"] is None and live["application_supported"] is False
    assert live["baseline_match_status"] == "unknown" and live["starting_goals_equal"] is None
    # challenge_edition context: no submission, so the latest edition (edition 1 here)
    ch = d["challenge_edition"]
    assert ch["available"] and ch["edition_basis"] == {"requested": None, "resolved": "latest",
                                                        "default_applied": True}  # fmt: skip
    assert ch["edition"]["context"] == "latest_edition"
    assert ch["frozen_baseline"]["starting"] == {"home": 1.40, "away": 1.05}
    cmp_ = ch["comparisons"][0]
    hs = cmp_["sides"]["home"]
    assert hs["frozen_edition_start"] == Decimal("1.40")
    assert hs["owner_saved_goals"] == Decimal("1.35")
    assert hs["baseline_drift"] == hs["research_start"] - hs["frozen_edition_start"]
    assert hs["owner_baseline_vs_edition"] == 0
    parts = hs["decomposition"]
    assert set(parts) == {"baseline_drift", "edition_vs_owner_saved_baseline",
                          "comparable_adjustments", "owner_manual_adjustment",
                          "rounding_and_limits"}  # fmt: skip
    assert sum(parts.values()) == hs["total_difference"]
    assert float(parts["owner_manual_adjustment"]) == pytest.approx(-0.05)
    cats = cmp_["categories"]["home"]
    assert float(cats["squad"]["owner"]) == pytest.approx(-0.10)
    assert float(cats["squad"]["research"]) == pytest.approx(-0.15)
    assert cats["manual"] == {"owner": cats["manual"]["owner"], "research": None,
                              "comparable": False}  # fmt: skip
    assert cmp_["baseline_matches_edition"] is None and cmp_["reviewable"] is True
    assert cmp_["baseline_match_status"] == "unverified_numerically_different"
    assert cmp_["starting_goals_equal"] is False
    assert cmp_["owner_baseline_matches_edition"] is True  # two recorded stamps: unchanged
    assert any("Review only" in n for n in cmp_["notes"])
    # price-free, and nothing changed (no reveal, no write of any kind)
    keys = {k for _, k, _ in walk(r.model_view())}
    assert not keys & {"odds", "frozen_reference_odds", "market_probability", "ev", "edge_pp"}
    assert snapshot_of_private_state(engine, [p.user_id]) == before
    assert web(engine, p).repo.get(run.id).revealed_at is None


def test_matching_baseline_in_a_non_editable_submission_is_still_not_applicable(engine, store, op):
    """The edition's frozen goals equal the research baseline's rounded goals and the
    owner's rolling submission is final. State A identity cannot be verified (no Goal Model
    version was sealed), so numerical equality gives no positive match; the numerical
    review stays available and application stays unsupported."""
    p = lucy(engine)
    res, ctx = prepare_research(store, S.FIX_A)
    eg = ctx.baseline.estimated_goals
    goals = (float(eg["home"]), float(eg["away"]))
    mapping = dict(WORLD_MAP)
    mapping[0] = (S.FIX_A, goals, False)
    view, snap, _ = publish_rolling(engine, op, seed=4421, transform=remap(mapping))
    keys = _completable(snap, [{"fixture_id": S.FIX_A, "market": "1X2", "outcome": "HOME"}])
    d = save(engine, p, view, keys)
    rolling_confirm(engine, p, view, d)
    run = a_run(engine, store, p, legacy_run=True)
    t = tools(engine, p, store, context=POST_SEAL)
    r = t.compare_with_research(run.id, round_code=view.code)
    ch = r.data["challenge_edition"]
    assert ch["edition_basis"]["resolved"] == "submission"
    assert ch["edition"]["context"] == "submission_frozen_edition"
    cmp_ = ch["comparisons"][0]
    assert cmp_["baseline_matches_edition"] is None and cmp_["application_supported"] is False
    assert cmp_["baseline_match_status"] == "unverified_numerically_equal"
    assert cmp_["starting_goals_equal"] is True and cmp_["reviewable"] is True
    assert cmp_["sides"]["home"]["baseline_drift"] == 0
    at_sub = ch["owner_view_at_submission"]  # FIX_A was selected; no Your View: fallback
    assert at_sub["recorded"] is True and at_sub["view_kind"] == "fallback"
    assert isinstance(at_sub["position"], int) and at_sub["saved_goals"] is None
    assert web(engine, p).repo.get(run.id).revealed_at is None  # post-seal context: still no reveal


def test_simulated_goal_model_upgrade_keeps_the_sealed_identity_unverified(
    engine, store, op, monkeypatch
):
    """A sealed State A run, then a (simulated) Goal Model upgrade to 1.2 and an edition
    frozen under 1.2 with the same rounded goals: the run's recorded identity stays
    unknown (never re-labelled 1.2), there is no positive compatibility, the sealed record
    is untouched, and the numerical review is identical before and after."""
    p = lucy(engine)
    res, ctx = prepare_research(store, S.FIX_A)
    eg = ctx.baseline.estimated_goals
    mapping = dict(WORLD_MAP)
    mapping[0] = (S.FIX_A, (float(eg["home"]), float(eg["away"])), False)
    run = a_run(
        engine, store, p, legacy_run=True
    )  # sealed under Goal Model 1.1 (no version recorded)
    sealed_hash = web(engine, p).repo.get(run.id).record_hash
    monkeypatch.setattr(gm, "GOAL_MODEL_VERSION", "1.2")  # the simulated upgrade
    monkeypatch.setattr(svc, "MODEL_VERSION", "goal-model-1.2")
    view, _, _ = publish_rolling(engine, op, seed=4428, transform=remap(mapping))
    assert svc.get_round(engine, view.id).model_version == "goal-model-1.2"
    t = tools(engine, p, store)
    after = t.compare_with_research(run.id, round_code=view.code, edition_basis="latest").data
    base = after["research"]["baseline"]
    assert base["goal_model_version_at_research"] is None and base["identity"] == "unverified"
    assert base["stamp"] is None
    assert base["descriptive_stamp"].startswith("1.2|")  # descriptive only, and labelled
    assert base["descriptive_stamp_goal_model_version"] == "1.2"
    ch = after["challenge_edition"]
    assert ch["frozen_baseline"]["stamp"].startswith("1.2|")
    cmp_ = ch["comparisons"][0]
    assert cmp_["baseline_matches_edition"] is None  # equal goals, different eras: no match
    assert cmp_["baseline_match_status"] == "unverified_numerically_equal"
    assert cmp_["starting_goals_equal"] is True and cmp_["application_supported"] is False
    monkeypatch.setattr(gm, "GOAL_MODEL_VERSION", "1.1")  # same comparison, older constant
    again = t.compare_with_research(run.id, round_code=view.code, edition_basis="latest").data
    cmp2 = again["challenge_edition"]["comparisons"][0]
    assert again["research"]["baseline"]["goal_model_version_at_research"] is None
    assert cmp2["baseline_matches_edition"] is None and cmp2["sides"] == cmp_["sides"]
    assert cmp2["categories"] == cmp_["categories"]
    w = web(engine, p)
    assert w.repo.get(run.id).record_hash == sealed_hash and w.verify(run.id) == []
    assert w.repo.get(run.id).revealed_at is None


# ------------------------------------------------------------------ CP9.5-A provenance
def _equal_goals_world(engine, store, op, seed, *, goals=None):
    if goals is None:
        eg = prepare_research(store, S.FIX_A)[1].baseline.estimated_goals
        goals = (float(eg["home"]), float(eg["away"]))
    mapping = dict(WORLD_MAP)
    mapping[0] = (S.FIX_A, goals, False)
    view, _, _ = publish_rolling(engine, op, seed=seed, transform=remap(mapping))
    return view


def test_new_state_a_run_records_provenance_and_round_trips(engine, store):
    """A State A run started now seals the Goal Model version and parameter hash of the
    cached payload, with the recorded stamp; a legacy-shaped run seals neither. Both
    round-trip through PostgreSQL and verify; approved revisions keep the chain."""
    p = lucy(engine)
    new, old = a_run(engine, store, p), a_run(engine, store, lucy(engine), legacy_run=True)
    w = web(engine, p)
    b = w.repo.get(new.id).context.baseline
    assert (b.model_version, b.model_params_hash) == (gm.GOAL_MODEL_VERSION, gm.params_hash())
    assert b.stamp == f"{b.model_version}|{S.FIX_A}|{b.estimated_goals['home']}|" \
                      f"{b.estimated_goals['away']}"  # fmt: skip
    rec = w.repo.get(new.id).record["baseline"]
    assert rec["model_version"] == b.model_version and rec["stamp"] == b.stamp
    assert rec["model_params_hash"] == b.model_params_hash
    assert w.verify(new.id) == []
    o = ResearchService(PostgresResearchRepository(engine, user_id=old.user_id,
                                                   db_role="diski9_app"))  # fmt: skip
    orec = o.repo.get(old.id).record["baseline"]
    assert "model_version" not in orec and "model_params_hash" not in orec
    assert orec["stamp"] is None and o.verify(old.id) == []
    assert o.repo.get(old.id).context.baseline.model_version is None
    w.propose_revision(new.id, single("A", "home", -0.10), reason="r", proposed_by_kind="assistant",
                       proposed_by="lucy", at=S.NOW + timedelta(minutes=5))  # fmt: skip
    w.decide_revision(new.id, 1, user_id=str(p.user_id), decision="approved",
                      at=S.NOW + timedelta(minutes=6))  # fmt: skip
    assert w.verify(new.id) == []
    # the research model never sees the provenance (input unchanged)
    keys = {k for _, k, _ in walk(w.repo.get(new.id).research_input)}
    assert not keys & {"model_version", "model_params_hash", "stamp"}


def test_recorded_state_a_identity_supports_verified_stamp_match(engine, store, op):
    """New run vs an edition frozen with the same Goal Model version and rounded goals: a
    verified recorded-stamp match, but the edition records no parameter hash, so full
    model configuration is not verified; application stays unsupported."""
    p = lucy(engine)
    view = _equal_goals_world(engine, store, op, 4431)
    run = a_run(engine, store, p)
    d = tools(engine, p, store).compare_with_research(run.id, round_code=view.code).data
    base = d["research"]["baseline"]
    assert base["identity"] == "recorded" and base["stamp"].startswith(f"{gm.GOAL_MODEL_VERSION}|")
    assert base["goal_model_version_at_research"] == gm.GOAL_MODEL_VERSION
    assert base["model_params_hash"] == gm.params_hash() and "descriptive_stamp" not in base
    cmp_ = d["challenge_edition"]["comparisons"][0]
    assert cmp_["baseline_matches_edition"] is True
    assert cmp_["baseline_match_status"] == "verified_match"
    assert cmp_["identity_scope"] == "recorded_stamp"
    assert cmp_["model_configuration_match"] is None
    assert cmp_["model_configuration_status"] == "edition_parameters_not_recorded"
    assert any("full model configuration is not verified" in n for n in cmp_["notes"])
    assert cmp_["application_supported"] is False
    assert cmp_["sides"]["home"]["baseline_drift"] == 0
    live = d["live_research"]["comparisons"][0]
    assert live["baseline_matches_edition"] is None and live["baseline_match_status"] == "unknown"
    assert web(engine, p).repo.get(run.id).revealed_at is None


def test_recorded_identity_mismatches_are_verified_mismatches(engine, store, op, monkeypatch):
    """Different rounded goals, and equal rounded goals under a different recorded Goal Model
    version (simulated upgrade): verified mismatches; the run's recorded version is never
    relabelled by the current constant."""
    p = lucy(engine)
    run = a_run(engine, store, p)
    diff = _equal_goals_world(engine, store, op, 4432, goals=(1.90, 0.40))
    c1 = tools(engine, p, store).compare_with_research(run.id, round_code=diff.code).data
    m1 = c1["challenge_edition"]["comparisons"][0]
    assert m1["baseline_matches_edition"] is False and m1["starting_goals_equal"] is False
    assert m1["baseline_match_status"] == "verified_mismatch"
    eg = run.context.baseline.estimated_goals
    monkeypatch.setattr(gm, "GOAL_MODEL_VERSION", "1.2")
    monkeypatch.setattr(svc, "MODEL_VERSION", "goal-model-1.2")
    # after the upgrade the cached 1.1 estimate no longer matches: no new State A research
    refused = prepare_research(store, S.FIX_A)[0]
    assert refused.status == "unavailable" and refused.reason == "baseline_invalid"
    up = _equal_goals_world(engine, store, op, 4433,
                            goals=(float(eg["home"]), float(eg["away"])))  # fmt: skip
    c2 = tools(engine, p, store).compare_with_research(run.id, round_code=up.code).data
    assert c2["research"]["baseline"]["goal_model_version_at_research"] == "1.1"
    assert c2["research"]["baseline"]["stamp"].startswith("1.1|")
    m2 = c2["challenge_edition"]["comparisons"][0]
    assert c2["challenge_edition"]["frozen_baseline"]["stamp"].startswith("1.2|")
    assert m2["starting_goals_equal"] is True  # equal goals, different recorded provenance
    assert m2["baseline_matches_edition"] is False
    assert m2["baseline_match_status"] == "verified_mismatch"
    assert m2["application_supported"] is False
    assert web(engine, p).verify(run.id) == []


def test_submission_basis_uses_the_submission_edition_not_the_latest(engine, store, op):
    p, view, _, saved = _rolling_submission(engine, op, store, 4422)
    run = a_run(engine, store, p)
    t = tools(engine, p, store)
    ch = t.compare_with_research(run.id, round_code=view.code).data["challenge_edition"]
    assert ch["edition_basis"]["resolved"] == "submission" and ch["edition"]["edition"] == 3
    assert ch["edition"]["is_latest"] is False and ch["edition"]["latest_edition"] == 4
    latest = t.compare_with_research(run.id, round_code=view.code, edition_basis="latest")
    assert latest.data["challenge_edition"]["edition"]["edition"] == 4
    orig = t.compare_with_research(run.id, round_code=view.code, edition_basis="original")
    assert orig.data["challenge_edition"]["edition"]["edition"] == 1
    other = tools(engine, lucy(engine), store)
    nosub = other.compare_with_research(run.id, round_code=view.code)
    assert nosub.status == "not_found"  # another user's run
    own = a_run(engine, store, other._principal)
    ch2 = other.compare_with_research(own.id, round_code=view.code,
                                      edition_basis="submission").data["challenge_edition"]  # fmt: skip
    assert ch2 == {"context": "challenge_edition", "available": False,
                   "reason": "no_active_submission", "round": ch2["round"],
                   "edition_basis": {"requested": "submission", "resolved": "submission"}}  # fmt: skip


def test_state_b_comparison_is_market_anchored(engine, store, op):
    p = lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4423, transform=remap(WORLD_MAP))
    yv.save_your_view(engine, p, yv.RoundContext(view.id, S.FIX_B), state(squad=0.10, side="away"),
                      expected_version=0)  # fmt: skip
    run = research(engine, store, p, S.FIX_B, single("B", "away", 0.10, **UNDER))
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    r = tools(engine, p, store).compare_with_research(run.id, round_code=view.code)
    d = r.data
    assert d["research"]["baseline"]["stamp"].startswith("mi")
    assert d["research"]["baseline"]["identity"] == "recorded"
    assert "descriptive_stamp" not in d["research"]["baseline"]
    ch = d["challenge_edition"]
    assert ch["frozen_baseline"]["source"] == "market_implied"
    cmp_ = ch["comparisons"][0]
    assert cmp_["market_anchored"] is True and any("Market-anchored" in n for n in cmp_["notes"])
    assert cmp_["baseline_matches_edition"] is False  # a different fit identity
    assert cmp_["baseline_match_status"] == "verified_mismatch"  # live vs frozen fit
    a = cmp_["sides"]["away"]
    assert sum(a["decomposition"].values()) == a["total_difference"]
    assert float(cmp_["categories"]["away"]["squad"]["difference"]) == pytest.approx(0.0)
    assert d["live_research"]["comparisons"][0]["market_anchored"] is True


def test_state_c_is_qualitative_only(engine, store, op):
    p = lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4424, transform=remap(WORLD_MAP))
    run = research(engine, store, p, S.FIX_C, proposal("C", [], []))
    assert run.status == "succeeded" and run.context.baseline.state == "C"
    r = tools(engine, p, store).compare_with_research(run.id, round_code=view.code)
    assert r.status == "ok"
    d = r.data
    assert d["research"]["qualitative_only"] is True and d["research"]["baseline"] is None
    assert d["live_research"]["comparisons"] == []
    ch = d["challenge_edition"]  # the edition has no frozen baseline either
    assert ch["available"] and ch["comparisons"] == []
    assert ch["frozen_baseline"] == {"stamp": None, "source": "none", "starting": None}
    assert any("qualitative only" in n for n in r.notes)


def test_original_and_approved_revisions_only(engine, store, op):
    p = lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4425, transform=remap(WORLD_MAP))
    run = a_run(engine, store, p)
    w = web(engine, p)
    at = S.NOW + timedelta(minutes=10)
    for i, value in enumerate((-0.10, -0.20, -0.05)):
        w.propose_revision(run.id, single("A", "home", value), reason=f"r{i}",
                           proposed_by_kind="assistant", proposed_by="lucy",
                           at=at + timedelta(minutes=i))  # fmt: skip
    w.decide_revision(run.id, 1, user_id=str(p.user_id), decision="approved",
                      at=at + timedelta(hours=1))  # fmt: skip
    w.decide_revision(run.id, 2, user_id=str(p.user_id), decision="declined",
                      at=at + timedelta(hours=1))  # fmt: skip
    r = tools(engine, p, store).compare_with_research(run.id, round_code=view.code)
    comps = r.data["challenge_edition"]["comparisons"]
    assert [(c["proposal"], c.get("seq")) for c in comps] == [("original", None), ("revision", 1)]
    assert comps[1]["decision"] == "approved"
    home = [float(c["sides"]["home"]["research_adjusted"] - c["sides"]["home"]["research_start"])
            for c in comps]  # fmt: skip
    assert home == pytest.approx([-0.15, -0.10])


def test_other_users_research_and_invalid_requests(engine, store, op):
    p, other = lucy(engine), lucy(engine)
    run = a_run(engine, store, p)
    t = tools(engine, other, store)
    r = t.compare_with_research(run.id)
    assert r.status == "not_found" and r.reason == "run_not_found" and r.data is None
    for bad in ({"run_id": "not-a-uuid"}, {"run_id": 7}, {"run_id": run.id, "edition_basis": "x"},
                {"run_id": run.id, "round_code": "bad code"}):  # fmt: skip
        assert t.compare_with_research(**bad).reason == "invalid_request"
    assert tools(engine, p).compare_with_research(run.id).reason == "football_store_unavailable"


# ------------------------------------------------------------------ research summary (CP9.5-F2)
def test_research_summary_is_the_verified_sealed_research(engine, store, op):
    """The read-only ``research.summary/1`` through the owner tools equals the service's
    summary of the same stored run: Lucy's original sealed research, then formal
    revisions with their decisions; current is the latest approved revision."""
    p = lucy(engine)
    run = a_run(engine, store, p)
    w = web(engine, p)
    at = S.NOW + timedelta(minutes=10)
    for i, value in enumerate((-0.10, -0.20)):
        w.propose_revision(run.id, single("A", "home", value), reason=f"r{i}",
                           proposed_by_kind="assistant", proposed_by="lucy",
                           at=at + timedelta(minutes=i))  # fmt: skip
    w.decide_revision(run.id, 1, user_id=str(p.user_id), decision="approved",
                      at=at + timedelta(hours=1))  # fmt: skip
    r = tools(engine, p, store).research_summary(run.id)
    assert r.status == "ok", r
    d = r.data
    assert d == w.research_summary(run.id)  # read-only connection, same stored records
    assert d["authoritative"] and d["integrity"]["verified"] and d["state"] == "A"
    assert d["record_hash"] == run.record_hash
    assert d["original_research"]["label"] == "original_independent_sealed_research"
    assert d["findings_status"] == "recorded" and d["findings_revised"] is False
    assert [(x["seq"], x["decision"]) for x in d["revisions"]] == [(1, "approved"), (2, "pending")]
    assert (d["current"]["source"], d["current"]["seq"]) == ("revision", 1)
    for x in d["revisions"]:
        assert x["coverage_departures"]["status"] == "recomputed"
        assert x["structured_findings"] == "original_unchanged"
    assert any("Read only" in n for n in r.notes)
    assert tools(engine, p).research_summary(run.id).status == "ok"  # no football store needed


def test_research_summary_state_c_isolation_and_requests(engine, store, op):
    p, other = lucy(engine), lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4428, transform=remap(WORLD_MAP))
    c = research(engine, store, p, S.FIX_C, proposal("C", [], []))
    r = tools(engine, p, store).research_summary(c.id)
    assert r.status == "ok" and r.data["state"] == "C"
    assert r.data["original_research"]["finals"] is None and r.data["current"] is None
    assert any("qualitative only" in n for n in r.notes)
    t = tools(engine, other, store)
    miss = t.research_summary(c.id)
    assert miss.status == "not_found" and miss.reason == "run_not_found" and miss.data is None
    for bad in ("not-a-uuid", 7, "x" * 65):
        assert t.research_summary(bad).reason == "invalid_request"
    assert tools(engine, p, store, context=POST_SEAL).research_summary(c.id).status == "ok"
    with pytest.raises(OwnerToolsRefused):
        OwnerTools(engine, p, context=ORIGINAL, store=store, include_development=True)


def test_research_summary_of_a_tampered_run_is_refused(engine, store, op):
    """A run whose stored record no longer matches its seal is never summarised."""
    p = lucy(engine)
    run = a_run(engine, store, p)
    with transaction(engine) as conn:  # a privileged maintenance user bypasses the triggers
        conn.execute(sa.text("ALTER TABLE match_research.runs DISABLE TRIGGER runs_guard"))
        conn.execute(sa.text("UPDATE match_research.runs SET record = jsonb_set(record, "
                             "'{proposal,summary}', '\"tampered\"') WHERE id = :i"),
                     {"i": run.id})  # fmt: skip
        conn.execute(sa.text("ALTER TABLE match_research.runs ENABLE TRIGGER runs_guard"))
    r = tools(engine, p, store).research_summary(run.id)
    assert r.status == "refused" and r.reason == "not_verified" and r.data is None


# ------------------------------------------------------------------ research ratings (C3-C)
def test_research_ratings_are_sealed_first(engine, store, op):
    """Power & Tempo of an existing run: the sealed /2 profile exactly as recorded, a
    labelled reconstruction only on request (no differences on unchanged data), and
    "not recorded at the time" for a run without a profile - never back-filled."""
    p, other = lucy(engine), lucy(engine)
    run = a_run(engine, store, p)
    assert run.research_input["input_version"] == "match_research.input/2"
    r = tools(engine, p, store).research_ratings(run.id)
    assert r.status == "ok", r
    sealed = r.data["sealed"]
    assert sealed["provenance"] == "sealed" and sealed["available"]
    assert sealed["computed_as"] == "current"
    original = run.research_input["statistical_profile"]
    assert {k: v for k, v in sealed.items() if k not in ("provenance", "computed_as")} == {
        k: v for k, v in original.items() if k != "provenance"
    }
    assert "reconstructed" not in r.data  # only on explicit request
    rec = tools(engine, p, store).research_ratings(run.id, recompute=True).data["reconstructed"]
    assert rec["provenance"] == "reconstructed" and rec["differences"] == []
    assert rec["matchup"]["reason"] == "matchup_requires_state_a_baseline"
    publish_rolling(engine, op, seed=4429, transform=remap(WORLD_MAP))
    c = research(engine, store, p, S.FIX_C, proposal("C", [], []))
    rc = tools(engine, p, store).research_ratings(c.id, recompute=True)
    assert rc.data["sealed"]["reason"] == "not_recorded_at_the_time"
    assert "reconstructed" not in rc.data
    assert tools(engine, other, store).research_ratings(run.id).reason == "run_not_found"
    assert tools(engine, p, store).research_ratings("bad").reason == "invalid_request"
    assert tools(engine, p).research_ratings(run.id, recompute=True).reason == ("store_unavailable")


# ------------------------------------------------------------------ read-only enforcement
def test_database_refuses_writes_on_every_owner_tool_connection(engine, store, op, caplog):
    """Every connection the tools use is READ ONLY at the database: a write through a
    reused service, a raw statement or the research repository is refused by
    PostgreSQL (not merely avoided)."""
    p = lucy(engine)
    view, _, _ = publish_rolling(engine, op, seed=4426, transform=remap(WORLD_MAP))
    t = tools(engine, p, store)
    ro = t._engine
    with transaction(ro) as conn:
        assert conn.execute(sa.text("SHOW transaction_read_only")).scalar_one() == "on"
    with caplog.at_level("WARNING"), pytest.raises(PersistenceFailed):  # a reused writer
        yv.save_your_view(ro, p, yv.RoundContext(view.id, S.FIX_A), state(squad=0.1),
                          expected_version=0)  # fmt: skip
    assert "ReadOnlySqlTransaction" in caplog.text
    assert yv.get_your_view(engine, p, yv.RoundContext(view.id, S.FIX_A)).version == 0
    with pytest.raises(sa.exc.DBAPIError, match="read-only"), transaction(ro) as conn:
        conn.execute(sa.text("UPDATE app.rounds SET status = status WHERE id = :r"),
                     {"r": view.id})  # fmt: skip
    run = a_run(engine, store, p)
    repo = PostgresResearchRepository(ro, user_id=p.user_id, db_role="diski9_app")
    from diski9.match_research.lifecycle import LifecycleError

    with pytest.raises(LifecycleError, match="read-only"):  # the CP9.4-B reveal itself
        ResearchService(repo).reveal_market(run.id, at=S.NOW + timedelta(hours=1))
    assert web(engine, p).repo.get(run.id).revealed_at is None
    # the shared pool is unaffected: the application engine still writes normally
    with transaction(engine) as conn:
        assert conn.execute(sa.text("SHOW transaction_read_only")).scalar_one() == "off"


def test_all_tools_issue_no_writes_and_change_nothing(engine, store, op):
    """Every SQL statement the seven tools send is a read, on a read-only connection, and
    no private, frozen or research record changes."""
    p, view, _, _ = _rolling_submission(engine, op, store, 4427)
    stamp, _ = tools(engine, p, store)._live_stamp(S.FIX_A)
    yv.save_your_view(engine, p, yv.LiveContext(S.FIX_A, stamp), state(context=0.10),
                      expected_version=0)  # fmt: skip
    run = a_run(engine, store, p)
    before = snapshot_of_private_state(engine, [p.user_id])
    seen: list[tuple[str, bool]] = []

    def record(conn, cursor, statement, params, context, executemany):
        seen.append((statement, conn.connection.dbapi_connection.read_only))

    sa.event.listen(engine, "before_cursor_execute", record)
    try:
        for ctx in (CONVERSATION, POST_SEAL):
            t = tools(engine, p, store, context=ctx)
            results = [
                t.challenge_overview(view.code),
                t.edition_fixtures(view.code, fixture_id=S.FIX_A),
                t.edition_fixtures(view.code, edition="original"),
                t.my_selections(view.code),
                t.my_portfolio_review(view.code),
                t.my_your_view(S.FIX_A, round_code=view.code),
                t.my_your_view(S.FIX_A, view_context="live"),
                t.compare_with_research(run.id, round_code=view.code),
                t.compare_with_research(run.id, round_code=view.code, edition_basis="latest"),
                t.research_summary(run.id),
            ]
            assert all(r.status == "ok" for r in results), [r for r in results if r.status != "ok"]
    finally:
        sa.event.remove(engine, "before_cursor_execute", record)
    assert seen
    for statement, read_only_conn in seen:
        assert read_only_conn is True, statement
        head = statement.lstrip().split(None, 1)[0].upper()
        assert head not in WRITE_WORDS, statement
        assert "FOR UPDATE" not in statement.upper() and "FOR SHARE" not in statement.upper()
    assert snapshot_of_private_state(engine, [p.user_id]) == before
    assert web(engine, p).repo.get(run.id).revealed_at is None
