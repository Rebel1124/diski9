# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 3a on PostgreSQL: the read-only ``portfolio_snapshot`` owner tool.

On the disposable cluster only. Covered: parity with the existing engine and review
(headline figures, every perspective, Your View hierarchy), the configuration read from
the round, complete / incomplete / empty / invalid drafts, the D.6 position-two alignment
case, submitted portfolios (recorded figures unchanged, verified reconstruction, frozen
Your View), two-connection REPEATABLE READ consistency in both orders, owner isolation and
entitlement, read-only enforcement (no write statement, unchanged private state and ledger,
no token minted, no research or provider), and the real conversation path: registry schema
validation and a scripted turn through ``LucyService.send`` / ``run_turn``.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from rolling_helpers import keys_excluding, now_of, publish_rolling, reprice, save
from svc_helpers import valid_keys
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    UNDER,
    WORLD_MAP,
    WRITE_WORDS,
    _completable,
    _rolling_submission,
    lucy,
    no_provider_calls,
    op,
    publish_hist,
    remap,
    research,
    single,
    snapshot_of_private_state,
    state,
    store,
    store_path,
    tools,
)

from diski9.backend.db import transaction
from diski9.backend.services import drafts, editions
from diski9.backend.services import entries as es
from diski9.backend.services import review as review_svc
from diski9.backend.services import rounds as svc
from diski9.backend.services import your_view as yv
from diski9.challenge import analysis as pa
from diski9.challenge.config import get_config
from diski9.challenge.structured import validate_portfolio
from diski9.lucy import engine as lucy_engine
from diski9.lucy.context import resolve_context
from diski9.lucy.registry import build_registry
from diski9.owner_tools import portfolio as pf
from diski9.screener import market_fit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import football_tools_store as S  # noqa: E402

TOL = 1e-12


# ------------------------------------------------------------------ world
def _world(engine, op, seed, *, n=9, view=True):
    """A rolling round with an owner Your View on FIX_A and a saved draft of ``n``
    completable selections (FIX_A first)."""
    p = lucy(engine)
    rv, snap, _ = publish_rolling(engine, op, seed=seed, transform=remap(WORLD_MAP))
    if view:
        yv.save_your_view(engine, p, yv.RoundContext(rv.id, S.FIX_A),
                          state(squad=-0.10, manual=0.05), expected_version=0)  # fmt: skip
    keys = [{"fixture_id": S.FIX_A, "market": "1X2", "outcome": "HOME"}]
    keys += keys_excluding(snap, exclude={S.FIX_A, S.FIX_B, S.FIX_C}, n=8)
    keys = _completable(snap, keys)[:n]
    d = save(engine, p, rv, keys) if keys else None
    return p, rv, snap, keys, d


def _snapshot(engine, p, rv, store=None):
    res = tools(engine, p, store).portfolio_snapshot(rv.code)
    assert res.status == "ok", (res.reason, res.message)
    return res.data


def _current(engine, rv):
    with transaction(engine) as conn:
        from diski9.backend.services import snapshots

        sid, ed, snap = snapshots.CACHE.current(conn, rv.id)
    return sid, ed, snap


def _engine_figures(engine, p, rv, keys):
    """The same portfolio evaluated directly with the existing engine and review."""
    _, _, snap = _current(engine, rv)
    outs = [snap.outcome((k["fixture_id"], k["market"], k["outcome"])) for k in keys]
    port = validate_portfolio(outs, snap.snapshot_at, snap.config, pool=snap.outcomes)
    return snap, outs, port


# ------------------------------------------------------------------ parity
def test_complete_draft_matches_the_existing_engine_and_review(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7301)
    data = _snapshot(engine, p, rv, store)
    d = data["draft"]
    assert d["status"] == "complete" and d["ready"] and d["selections_valid"] == 9
    # the review is the existing one, unchanged (same fingerprint as review_portfolio)
    assert d["review_fingerprint"] == review_svc.review_portfolio(engine, p, rv.id).fingerprint
    snap, outs, port = _engine_figures(engine, p, rv, keys)
    persp = d["analytics"]["perspectives"]
    m = pa.evaluate_with(port, pa.market_probability)
    head = persp["market"]["headline"]
    assert head["all_nine_win"]["probability"] == m.nine_fold.win_probability
    assert head["recover_allocation_or_more"]["probability"] == m.p_recover
    assert head["recover_allocation_or_more"]["threshold_credits"] == str(
        snap.config.recovery_target)  # fmt: skip
    assert persp["market"]["expected_gross_credits"] == m.expected_gross
    assert persp["market"]["no_payout"] == m.p_zero
    assert [a["win_probability"] for a in persp["market"]["accumulators"]] == [
        a.win_probability for a in (*m.buckets, m.nine_fold)]  # fmt: skip
    if pa.available(port, "model"):
        dm = pa.evaluate_with(port, pa.model_probability)
        assert persp["model"]["headline"]["all_nine_win"]["probability"] == dm.p_all_win
        assert persp["model"]["headline"]["recover_allocation_or_more"]["probability"] == (
            dm.p_recover)  # fmt: skip
    else:
        assert persp["model"]["available"] is False
    # the configuration is the round's registered one, never assumed
    cfg = get_config(rv.config_version)
    assert data["configuration"] == pf.config_info(cfg)
    assert [b["credits"] for b in data["configuration"]["buckets"]] == list(cfg.stakes)
    # Your View: the server hierarchy, with its composition (one owner adjustment, FIX_A)
    yvp = persp["your_view"]
    assert yvp["composition"]["counts"]["adjusted"] == 1
    assert not yvp["composition"]["all_owner_adjusted"]


def test_your_view_server_records_match_the_browser_hierarchy(engine, store, op):
    """Addendum D.3: the server ``view_record`` hierarchy equals the builder's
    ``analysis.personal_probability`` on the same selections (previously untested)."""
    p, rv, _, keys, _ = _world(engine, op, 7302)
    data = _snapshot(engine, p, rv, store)
    snap, outs, port = _engine_figures(engine, p, rv, keys)
    rows = {r["selection_key"]: r for r in data["draft"]["rows"]}
    personal = {o.key: rows[pf._key(o)]["your_view"]["probability"] for o in outs
                if rows[pf._key(o)]["your_view"]["tier"] == "adjusted"}  # fmt: skip
    implied = market_fit.implied_probabilities(snap, outs)
    browser = pa.personal_probability(personal, implied)
    for o in outs:
        yvr = rows[pf._key(o)]["your_view"]
        assert yvr["probability"] == browser(o), o.key
        assert yvr["tier"] == pa.personal_source(o, personal, implied), o.key
    ev = pa.evaluate_with(port, browser)
    yvh = data["draft"]["analytics"]["perspectives"]["your_view"]["headline"]
    assert yvh["recover_allocation_or_more"]["probability"] == ev.p_recover
    assert yvh["all_nine_win"]["probability"] == ev.p_all_win


def test_selection_level_values_come_from_the_existing_definitions(engine, store, op):
    from diski9.challenge.signal import model_signal
    from diski9.odds.value import edge_pp, expected_value

    p, rv, _, keys, _ = _world(engine, op, 7303)
    data = _snapshot(engine, p, rv, store)
    _, outs, _ = _engine_figures(engine, p, rv, keys)
    for row, o in zip(data["draft"]["rows"], outs, strict=True):
        assert row["selection_key"] == pf._key(o)
        assert row["market"]["probability"] == o.market_probability
        assert row["reference_odds"] == str(o.reference_odds)
        if o.model_probability is None:
            assert row["model"]["available"] is False
            continue
        m = row["model"]
        assert m["difference_vs_market_pp"] == edge_pp(o.model_probability, o.market_probability)
        assert m["estimated_ev"] == expected_value(o.model_probability, o.reference_odds)
        assert m["model_signal"] == model_signal(o.model_probability, o.market_probability,
                                                 row["bucket"] is not None)  # fmt: skip


# ------------------------------------------------------------------ incomplete and empty
def test_incomplete_and_empty_drafts_never_get_whole_portfolio_figures(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7304, n=5)
    d = _snapshot(engine, p, rv, store)["draft"]
    assert d["status"] == "incomplete" and d["selections_saved"] == 5
    an = d["analytics"]
    assert "perspectives" not in an and "headline" not in json.dumps(an)
    assert "all_nine_win" not in json.dumps(an)
    assert set(an["partial_buckets"]) >= {"market", "model"}
    for b in an["partial_buckets"]["market"]:
        assert set(b) >= {"selected", "required", "complete", "combined_probability_so_far"}
    # an owner with no saved draft: empty, no figures
    q = lucy(engine)
    e = _snapshot(engine, q, rv, store)["draft"]
    assert e["status"] == "empty" and e["rows"] == [] and e["draft_version"] == 0
    assert "perspectives" not in e["analytics"]


# ------------------------------------------------------------------ D.6 alignment
def test_unavailable_selection_at_position_two_stays_on_its_own_row(engine, store, op):
    """Addendum D.6: a selection missing from the current edition at position 2 must not
    shift positions 3-8 (``review.evaluate`` itself drifts: characterised here)."""
    p, rv, snap, keys, d = _world(engine, op, 7305)
    gone = keys[2]["fixture_id"]
    editions.publish_edition(engine, svc.SYSTEM, rv.id, reprice(snap, now_of(engine),
                             drop=(gone,)), source="development")  # fmt: skip
    review = review_svc.review_portfolio(engine, p, rv.id)
    # characterisation of the pre-existing drift (unchanged by Stage 3a)
    assert review.problems[0]["position"] == 2 and review.problems[0]["reason"] == "not_on_sheet"
    assert len(review.items) == 8 and review.items[2]["f"] == keys[3]["fixture_id"]
    rows = _snapshot(engine, p, rv, store)["draft"]["rows"]
    assert [r["position"] for r in rows] == list(range(9))
    assert rows[2]["status"] == "not_on_sheet" and "fixture_id" not in rows[2]
    assert rows[2]["selection_key"].startswith(f"{gone}|")
    _, _, cur = _current(engine, rv)
    for i in range(9):
        k = keys[i]
        assert rows[i]["selection_key"] == f"{k['fixture_id']}|{k['market']}|{k['outcome']}"
        if i == 2:
            continue
        o = cur.outcome((k["fixture_id"], k["market"], k["outcome"]))
        assert rows[i]["fixture_id"] == k["fixture_id"]
        assert rows[i]["market"]["probability"] == o.market_probability
        assert rows[i]["reference_odds"] == str(o.reference_odds)
        assert rows[i]["review_item_digest"] == review_svc.digest(
            review.items[i if i < 2 else i - 1])  # fmt: skip
    # with a selection missing, no whole-portfolio figures exist
    data = _snapshot(engine, p, rv, store)["draft"]
    assert data["status"] != "complete" and "perspectives" not in data["analytics"]


# ------------------------------------------------------------------ submissions
def test_submitted_portfolio_is_recorded_and_reconstructed_only_when_verified(engine, store, op):
    p, view, _, _ = _rolling_submission(engine, op, store, 7306)
    data = _snapshot(engine, p, view, store)
    sub = data["submission"]
    entry = es.get_entry(engine, p, view.id)
    cur = entry.current
    assert sub["submission_version"] == cur.version
    assert sub["recorded"]["market"]["recover_allocation_or_more"] == cur.p_recover_market
    assert sub["recorded"]["market"]["expected_gross_credits"] == cur.expected_gross_market
    assert sub["newer_edition_available"] is True  # an edition followed the confirmation
    # frozen values per original (bucket-order) position, never the newer edition's
    for i, (row, s) in enumerate(zip(sub["rows"], cur.selections, strict=True)):
        assert row["position"] == i and row["frozen"] is True
        assert row["reference_odds"] == s["consensus_odds"]
        assert row["market"]["probability"] == s["market_prob"]
    rec = sub["reconstruction"]
    assert rec["available"] is True and rec["verified_within"] == TOL
    rm = rec["perspectives"]["market"]
    assert abs(rm["headline"]["recover_allocation_or_more"]["probability"]
               - cur.p_recover_market) <= TOL  # fmt: skip
    assert abs(rm["headline"]["all_nine_win"]["probability"]
               - sub["recorded"]["market"]["all_nine_win"]) <= TOL  # fmt: skip
    assert rm["label"] == "reconstructed from recorded submission-time inputs"
    # Your View from the frozen submission_views only (the owner's FIX_A adjustment)
    ryv = rec["perspectives"]["your_view"]
    assert ryv["composition"]["counts"]["adjusted"] == 1
    # a later Your View change never rewrites the submitted assessment
    before = json.dumps(sub, default=str, sort_keys=True)
    saved = yv.get_your_view(engine, p, yv.RoundContext(view.id, S.FIX_A))
    yv.save_your_view(engine, p, yv.RoundContext(view.id, S.FIX_A),
                      state(squad=-0.25), expected_version=saved.version)  # fmt: skip
    after = _snapshot(engine, p, view, store)["submission"]
    assert json.dumps(after, default=str, sort_keys=True) == before


# ------------------------------------------------------------------ consistency
def _consistency(engine, store, op, monkeypatch, seed, *, save_first: bool):
    p, rv, _, keys, d = _world(engine, op, seed, view=False)
    real = svc._view
    fired = []

    def first_statement(conn, round_id):
        if conn.get_isolation_level() != "REPEATABLE READ":  # round resolution, not the snapshot
            return real(conn, round_id)
        if save_first:
            drafts.save_draft(engine, p, rv.id, keys[:8], expected_version=d.version)
        out = real(conn, round_id)  # the snapshot is taken at this first statement
        if not save_first:  # a concurrent save commits after the snapshot began
            drafts.save_draft(engine, p, rv.id, keys[:8], expected_version=d.version)
        fired.append(True)
        return out

    monkeypatch.setattr(svc, "_view", first_statement)
    data = _snapshot(engine, p, rv, store)
    monkeypatch.setattr(svc, "_view", real)
    assert fired == [True]
    return data, d, _snapshot(engine, p, rv, store)


def test_a_save_after_the_snapshot_began_is_invisible_to_it(engine, store, op, monkeypatch):
    data, d, later = _consistency(engine, store, op, monkeypatch, 7307, save_first=False)
    dr = data["draft"]
    assert dr["draft_version"] == d.version and dr["selections_saved"] == 9
    assert dr["status"] == "complete" and len(dr["rows"]) == 9
    # the next snapshot sees the committed save, with a different fingerprint
    assert later["draft"]["draft_version"] == d.version + 1
    assert later["draft"]["selections_saved"] == 8 and later["draft"]["status"] == "incomplete"
    assert later["snapshot"]["fingerprint"] != data["snapshot"]["fingerprint"]


def test_a_save_before_the_snapshot_began_is_wholly_visible(engine, store, op, monkeypatch):
    data, d, later = _consistency(engine, store, op, monkeypatch, 7308, save_first=True)
    dr = data["draft"]
    assert dr["draft_version"] == d.version + 1 and dr["selections_saved"] == 8
    assert dr["status"] == "incomplete" and "perspectives" not in dr["analytics"]
    assert later["snapshot"]["fingerprint"] == data["snapshot"]["fingerprint"]


# ------------------------------------------------------------------ isolation, read-only
def test_owner_isolation_and_no_identity_argument(engine, store, op):
    p, rv, _, _, _ = _world(engine, op, 7309)
    other = lucy(engine)
    mine = _snapshot(engine, p, rv, store)
    theirs = _snapshot(engine, other, rv, store)
    assert mine["draft"]["status"] == "complete"
    assert theirs["draft"]["status"] == "empty" and theirs["submission"] is None
    import inspect

    from diski9.owner_tools import OwnerTools

    assert list(inspect.signature(OwnerTools.portfolio_snapshot).parameters) == ["self",
                                                                                "round_code"]  # fmt: skip
    # an unentitled principal cannot construct or use the tools
    plain_p = dataclasses.replace(other, features=frozenset())
    from diski9.owner_tools import OwnerToolsRefused

    with pytest.raises(OwnerToolsRefused):
        tools(engine, plain_p, store)


def test_snapshot_writes_nothing_and_starts_nothing(engine, store, op, monkeypatch):
    p, view, _, _ = _rolling_submission(engine, op, store, 7310)
    from diski9.lucy import confirm

    def no_token(*a, **k):
        raise AssertionError("portfolio review never mints a confirmation token")

    monkeypatch.setattr(confirm, "mint", no_token)
    ledger = "SELECT count(*), max(at) FROM match_research.usage_ledger"
    with transaction(engine) as conn:
        led0 = tuple(conn.execute(sa.text(ledger)).one())
    before = snapshot_of_private_state(engine, [p.user_id])
    seen = []

    def listen(conn, cursor, statement, *a):
        seen.append(statement.lstrip().split(None, 1)[0].upper())

    sa.event.listen(engine, "before_cursor_execute", listen)
    try:
        data = _snapshot(engine, p, view, store)
    finally:
        sa.event.remove(engine, "before_cursor_execute", listen)
    assert data["submission"] is not None
    assert seen and not [s for s in seen if s in WRITE_WORDS], seen
    assert snapshot_of_private_state(engine, [p.user_id]) == before
    with transaction(engine) as conn:
        assert tuple(conn.execute(sa.text(ledger)).one()) == led0
    # and the builder module imports nothing that reaches research, providers, tokens or
    # the Your View apply path (it imports only the analytics it presents)
    import ast

    tree = ast.parse(Path(pf.__file__).read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    for bad in ("research_service", "research_providers", "your_view_apply", "lucy",
                "match_research", "httpx", "api_football", "backend"):  # fmt: skip
        assert not [m for m in mods if m and bad in m], (bad, mods)


def test_database_refuses_writes_on_the_snapshot_connection(engine, store, op):
    """The snapshot transaction is REPEATABLE READ and read-only by itself (on an engine
    without the owner tools' ``postgresql_readonly`` binding) and through the binding."""
    from diski9.backend.db import read_only_snapshot

    p, rv, _, _, _ = _world(engine, op, 7311)
    bound = tools(engine, p, store)._engine
    for eng in (engine, bound):
        with pytest.raises(sa.exc.DBAPIError, match="read-only"), read_only_snapshot(eng) as c:
            c.execute(sa.text("UPDATE app.portfolio_drafts SET version = version "
                              "WHERE user_id = :u"), {"u": p.user_id})  # fmt: skip
        with read_only_snapshot(eng) as c:
            iso = c.execute(sa.text("SHOW transaction_isolation")).scalar_one()
            ro = c.execute(sa.text("SHOW transaction_read_only")).scalar_one()
        assert (iso, ro) == ("repeatable read", "on")


# ------------------------------------------------------------------ conversation path
def test_the_registry_accepts_only_the_round_argument(engine, store, op):
    p, rv, _, _, _ = _world(engine, op, 7312)
    reg = build_registry(
        store, resolve_context(store, S.FIX_A), owner_tools=tools(engine, p, store)
    )
    assert "portfolio_snapshot" in reg.names
    params = reg.specs["portfolio_snapshot"].parameters
    assert set(params["properties"]) == {"round_code", "part"}  # never an owner or a draft
    ok = reg.call("portfolio_snapshot", {"round_code": rv.code, "part": "overview"})
    assert ok["status"] == "ok" and ok["data"]["draft"]["status"] == "complete"
    assert reg.call("portfolio_snapshot", {"round_code": None, "part": "overview"})["status"] in (
        "ok", "unavailable")  # the current round, whichever it is  # fmt: skip
    other = lucy(engine)
    for bad in ({}, {"round_code": rv.code}, {"part": "overview"},
                {"round_code": rv.code, "part": "everything"},
                {"round_code": rv.code, "part": "overview", "user_id": str(other.user_id)},
                {"round_code": 7, "part": "overview"}, {"round_code": ["x"], "part": "overview"},
                {"round_code": "x" * 65, "part": "overview"},
                {"round_code": rv.code, "part": "overview", "selections": []}, "round"):  # fmt: skip
        out = reg.call("portfolio_snapshot", bad)
        assert out["status"] == "refused" and out["reason"] == "invalid_arguments", bad
    out = reg.call("portfolio_snapshot", {"round_code": "bad code; DROP", "part": "overview"})
    assert out["status"] == "refused" and out["reason"] == "invalid_request"


def test_every_part_fits_the_tool_result_budget_whole(engine, store, op):
    """Stage 3a defect found on the real path: the whole snapshot (~32,000 characters)
    exceeded the engine's 12,000-character tool-result budget and reached the model as
    ``result_too_large``. Each part must now arrive whole, with the same figures."""
    p, view, _, _ = _rolling_submission(engine, op, store, 7314)
    reg = build_registry(
        store, resolve_context(store, S.FIX_A), owner_tools=tools(engine, p, store)
    )
    full = tools(engine, p, store).portfolio_snapshot(view.code).data
    for part in pf.PARTS:
        out = reg.call("portfolio_snapshot", {"round_code": view.code, "part": part})
        text = json.dumps(out, default=str)
        assert out["status"] == "ok" and lucy_engine._fit(out) == text, (part, len(text))
        assert len(text) < lucy_engine.TOOL_RESULT_CHARS, (part, len(text))
        assert '"reduced"' not in text  # this ordinary world needs no reduction at all
    ov = reg.call("portfolio_snapshot", {"round_code": view.code, "part": "overview"})["data"]
    # the projection presents the service's own values (6 significant figures)
    fm = full["draft"]["analytics"]["perspectives"]["market"]["headline"]
    om = ov["draft"]["analytics"]["market"]
    for k in ("all_nine_win", "recover_allocation_or_more"):
        assert om[k]["probability"] == pytest.approx(fm[k]["probability"], rel=1e-5)
        assert om[k]["plain"] == fm[k]["plain"]
    assert ov["submission"]["recorded"]["market"]["recover_allocation_or_more"] == pytest.approx(
        full["submission"]["recorded"]["market"]["recover_allocation_or_more"], rel=1e-5)  # fmt: skip
    assert [(r["pos"], r["match"]) for r in ov["draft"]["selections"]] == [
        (r["position"], r["match"]) for r in full["draft"]["rows"]]  # fmt: skip


def test_a_scripted_turn_reaches_the_snapshot_through_the_turn_engine(engine, store, op):
    from diski9.lucy.demo import demo_runtime
    from diski9.lucy.model import FunctionCall, ModelStep, ScriptedModel
    from diski9.lucy.service import LucyService
    from diski9.match_research.lifecycle import InMemoryRepository

    p, view, _, _ = _rolling_submission(engine, op, store, 7313)
    seen = {}

    def script(instructions, items, tools_):
        if items[-1].get("type") != "function_call_output":
            seen["tools"] = [t["name"] for t in tools_]
            seen["instructions"] = instructions
            return ModelStep(calls=(FunctionCall("c0", "portfolio_snapshot",
                                                 {"round_code": view.code,
                                                  "part": "overview"}),),
                             usage={"openai_input": 900, "openai_output": 20})  # fmt: skip
        seen["output"] = json.loads(items[-1]["output"])
        return ModelStep(text="Simulated reply.", usage={"openai_input": 1000,
                                                         "openai_output": 50})  # fmt: skip

    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: S.NOW, repo)
    lsvc = LucyService(store=store, runtime=rt, model=ScriptedModel(script),
                       principal=lambda: p,
                       owner_tools_factory=lambda pr: tools(engine, pr, store))  # fmt: skip
    s = lsvc.open()
    lsvc.set_context(s.session_id, S.FIX_A)
    _, res = lsvc.send(s.session_id, "How does my portfolio look?")
    assert res.status == "completed", res
    assert "portfolio_snapshot" in seen["tools"] and "Respect the user's decisions" in (
        seen["instructions"])  # fmt: skip
    out = seen["output"]
    assert out["status"] == "ok", out
    d = out["data"]
    assert d["part"] == "overview" and d["draft"]["analytics"]["market"]["all_nine_win"]
    assert d["submission"]["recorded"]["market"]["recover_allocation_or_more"] is not None
    assert "your portfolio" in res.checked
    # only the conversation's own lookup reservation and settlement were recorded
    rows = [r for r in repo.ledger if r["units"].get("lookup_id") == res.lookup_id]
    assert [r["units"]["kind"] for r in rows] == ["reservation", "settlement"], repo.ledger
    assert len(repo.ledger) == 2, repo.ledger  # nothing else: the tool itself charges nothing
    assert rows[0]["units"]["activity"] == "conversation"


# ------------------------------------------------------------------ States B and C, research
def _eligible_key(snap, fid):
    from diski9.challenge.structured import assess_outcome

    o = next(o for o in snap.outcomes if o.fixture_id == fid
             and assess_outcome(o, snap.snapshot_at, snap.config).eligible)  # fmt: skip
    return {"fixture_id": fid, "market": str(o.market), "outcome": str(o.outcome)}


def test_state_b_and_c_rows_and_research_coverage(engine, store, op):
    p = lucy(engine)
    rv, snap, _ = publish_rolling(engine, op, seed=7315, transform=remap(WORLD_MAP))
    yv.save_your_view(engine, p, yv.RoundContext(rv.id, S.FIX_B), state(squad=0.10, side="away"),
                      expected_version=0)  # fmt: skip
    run = research(engine, store, p, S.FIX_B, single("B", "away", 0.10, **UNDER))
    assert run.outcome.kind == "proposal_accepted", run.outcome.reasons
    keys = [_eligible_key(snap, S.FIX_A), _eligible_key(snap, S.FIX_B),
            _eligible_key(snap, S.FIX_C)]  # fmt: skip
    save(engine, p, rv, keys)
    d = _snapshot(engine, p, rv, store)["draft"]
    a, b, c = d["rows"]
    assert d["status"] == "incomplete" and "perspectives" not in d["analytics"]
    # State B: no model figure; the owner's adjustment is subjective and market-relative
    assert b["research_state"] == "B" and b["model"]["available"] is False
    yb = b["your_view"]
    assert yb["tier"] == "adjusted" and yb["market_relative"] is True
    assert yb["adjusted_from"] == "market-implied fit" and yb["note"] == pf.STATE_B_NOTE
    assert "edge" not in json.dumps(yb).replace("independent Diski 9 edge", "")
    # State C: no model and no market-implied estimate; Your View is the market itself
    assert c["research_state"] == "C" and c["model"]["available"] is False
    assert c["your_view"]["tier"] == "market" and "estimated_ev" not in c["your_view"]
    assert a["research_state"] == "A" and a["model"]["available"] is True
    # research coverage: FIX_B has sealed research, the others none (never started here)
    rb = b["research"]
    assert rb["status"] == "available" and rb["run_id"] == run.id
    assert rb["research_state"] == "B" and rb["approved_revisions"] == 0
    assert rb["methodology"] in ("current", "earlier")
    assert a["research"]["status"] == "none" and c["research"]["status"] == "none"
    # another owner sees none of this owner's research
    other = lucy(engine)
    save(engine, other, rv, keys)
    assert _snapshot(engine, other, rv, store)["draft"]["rows"][1]["research"]["status"] == "none"


def test_historical_submission_has_no_recorded_views_and_a_withdrawn_entry_none(engine, store, op):
    p = lucy(engine)
    view, snap = publish_hist(engine, op, seed=7316, transform=remap(WORLD_MAP))
    keys = valid_keys(snap)
    d = drafts.save_draft(engine, p, view.id, keys, expected_version=0)
    entry = es.confirm_entry(engine, p, view.id, draft_version=d.version,
                             expected_entry_version=0,
                             idempotency_key="pf-" + "x" * 20 + "7316")  # fmt: skip
    sub = _snapshot(engine, p, view, store)["submission"]
    rec = sub["reconstruction"]
    # the market figures reproduce exactly; Your View was never recorded under these rules
    assert rec["available"] is True and sub["versions"]["rules"] == "settle/v1"
    assert rec["perspectives"]["your_view"] == {"available": False,
                                                "reason": "views_not_recorded"}  # fmt: skip
    assert abs(rec["perspectives"]["market"]["headline"]["recover_allocation_or_more"][
        "probability"] - sub["recorded"]["market"]["recover_allocation_or_more"]) <= TOL  # fmt: skip
    assert all(r["your_view"] == {"available": False, "reason": "not_recorded"}
               for r in sub["rows"] if "your_view" in r)  # fmt: skip
    es.withdraw_entry(engine, p, view.id, expected_entry_version=entry.version)
    data = _snapshot(engine, p, view, store)
    assert data["entry_state"] == "withdrawn" and data["submission"] is None
