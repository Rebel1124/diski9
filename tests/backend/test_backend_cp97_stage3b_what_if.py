# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 3b on PostgreSQL: the read-only ``portfolio_what_if`` owner tool.

On the disposable cluster only. Covered: parity with the existing engine and with the
Stage 3a snapshot (same fingerprint, same current figures), two replacements evaluated
together, invalid and withheld scenarios (incomplete draft, not in the edition, duplicate
fixture, Diski 9 basis without a model), Your View source changes and a replacement's own
saved view, historical comparisons on the submission's own edition (never the newer
edition's prices; unchanged by a later Your View save), a changed portfolio flagged by its
fingerprint, REPEATABLE READ consistency under a concurrent draft save, owner isolation,
read-only enforcement (no write statement, unchanged private state and ledger, no token,
no research or provider), and the real conversation path (strict registry, the per-turn
scenario cap through ``LucyService.send`` / ``run_turn``, the result budget).
"""

from __future__ import annotations

import ast
import dataclasses
import json
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from rolling_helpers import keys_excluding, now_of, publish_rolling, reprice, save
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    WORLD_MAP,
    WRITE_WORDS,
    _completable,
    _rolling_submission,
    lucy,
    no_provider_calls,
    op,
    remap,
    snapshot_of_private_state,
    state,
    store,
    store_path,
    tools,
)

from diski9.backend.db import transaction
from diski9.backend.services import drafts, editions, snapshots
from diski9.backend.services import entries as es
from diski9.backend.services import rounds as svc
from diski9.backend.services import your_view as yv
from diski9.challenge import analysis as pa
from diski9.challenge.structured import assess_outcome, validate_portfolio
from diski9.lucy import engine as lucy_engine
from diski9.lucy.context import resolve_context
from diski9.lucy.registry import build_registry
from diski9.owner_tools import what_if as wi

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import football_tools_store as S  # noqa: E402

TOL = 1e-12


# ------------------------------------------------------------------ world
def _world(engine, op, seed, *, n=9, view=True):
    p = lucy(engine)
    rv, snap, _ = publish_rolling(engine, op, seed=seed, transform=remap(WORLD_MAP))
    if view:
        yv.save_your_view(engine, p, yv.RoundContext(rv.id, S.FIX_A),
                          state(squad=-0.10, manual=0.05), expected_version=0)  # fmt: skip
    keys = [{"fixture_id": S.FIX_A, "market": "1X2", "outcome": "HOME"}]
    keys += keys_excluding(snap, exclude={S.FIX_A, S.FIX_B, S.FIX_C}, n=8)
    keys = _completable(snap, keys)[:n]
    d = save(engine, p, rv, keys)
    return p, rv, snap, keys, d


def _current(engine, rv):
    with transaction(engine) as conn:
        return snapshots.CACHE.current(conn, rv.id)[2]


def _alt(snap, keys, pos, *, model=True, exclude=()):
    """An eligible outcome on a match outside the portfolio, in position ``pos``'s band."""
    cfg, fids = snap.config, {k["fixture_id"] for k in keys} | set(exclude)
    o0 = snap.outcome((keys[pos]["fixture_id"], keys[pos]["market"], keys[pos]["outcome"]))
    b = cfg.classify(o0.market_probability)
    for o in snap.outcomes:
        if o.fixture_id in fids or cfg.classify(o.market_probability) != b:
            continue
        if model and o.model_probability is None:
            continue
        if assess_outcome(o, snap.snapshot_at, cfg).eligible:
            return o
    pytest.skip("no alternative in this world")


def _alt_other(snap, keys, exclude, skip):
    """``(position, outcome)``: the first position other than ``skip`` with an alternative."""
    for pos in range(len(keys)):
        if pos in skip:
            continue
        try:
            return pos, _alt(snap, keys, pos, exclude=exclude)
        except pytest.skip.Exception:
            continue
    pytest.skip("no second alternative in this world")


def _rep(pos, o):
    return (pos, int(o.fixture_id), str(o.market), str(o.outcome))


def _wi(engine, p, rv, store, reps, *, kind="draft", basis="market", based_on=None):
    res = tools(engine, p, store).portfolio_what_if(
        rv.code, portfolio_kind=kind, basis=basis, replacements=reps, based_on=based_on
    )
    assert res.status == "ok", (res.reason, res.message)
    return res.data


def _engine(snap, keys, swaps, prob):
    outs = [snap.outcome((k["fixture_id"], k["market"], k["outcome"])) for k in keys]
    outs = [swaps.get(i, o) for i, o in enumerate(outs)]
    port = validate_portfolio(outs, snap.snapshot_at, snap.config, pool=snap.outcomes)
    return pa.evaluate_with(port, prob)


# ------------------------------------------------------------------ draft parity
def test_draft_comparison_matches_the_engine_and_the_snapshot(engine, store, op):
    p, rv, _, keys, d = _world(engine, op, 7401)
    snap = _current(engine, rv)
    a1, a2 = _alt(snap, keys, 1), None
    a2 = _alt(snap, keys, 6, exclude={a1.fixture_id})
    shot = tools(engine, p, store).portfolio_snapshot(rv.code).data
    one = _wi(engine, p, rv, store, [_rep(1, a1)])
    assert one["status"] == "valid" and one["baseline"]["draft_version"] == d.version
    # the same coherent read as the Stage 3a snapshot: same fingerprint, same current side
    assert one["snapshot"]["fingerprint"] == shot["snapshot"]["fingerprint"]
    cur = shot["draft"]["analytics"]["perspectives"]["market"]
    assert one["current"] == cur | {"label": one["current"]["label"]}
    m = _engine(snap, keys, {1: a1}, pa.market_probability)
    hy = one["hypothetical"]
    assert hy["headline"]["recover_allocation_or_more"]["probability"] == m.p_recover
    assert hy["headline"]["all_nine_win"]["probability"] == m.p_all_win
    assert hy["expected_gross_credits"] == m.expected_gross
    assert [a["name"] for a in hy["accumulators"]] == [a["name"] for a in cur["accumulators"]]
    # two replacements: one portfolio, evaluated together by the engine
    two = _wi(engine, p, rv, store, [_rep(1, a1), _rep(6, a2)])
    m2 = _engine(snap, keys, {1: a1, 6: a2}, pa.market_probability)
    assert two["hypothetical"]["headline"]["recover_allocation_or_more"]["probability"] == (
        m2.p_recover)  # fmt: skip
    assert two["note"] == wi.NOT_ADDITIVE
    # nothing persisted: the saved draft is unchanged
    assert drafts.get_draft(engine, p, rv.id).version == d.version


def test_invalid_and_withheld_scenarios_on_postgres(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7402)
    snap = _current(engine, rv)
    # not in the edition
    out = _wi(engine, p, rv, store, [(1, 999_999_999, "1X2", "HOME")])
    assert out["status"] == "invalid" and out["issues"][0]["code"] == "not_in_edition"
    # a second selection from a match already in the portfolio
    dup = next(o for o in snap.outcomes if o.fixture_id == keys[2]["fixture_id"]
               and (o.fixture_id, str(o.market), str(o.outcome)) != tuple(keys[2].values()))  # fmt: skip
    out = _wi(engine, p, rv, store, [_rep(1, dup)])
    assert out["status"] == "invalid" and "differences" not in out
    # Diski 9 basis with a State C replacement (no independent model): withheld, not filled
    c = next((o for o in snap.outcomes if o.fixture_id == S.FIX_C
              and assess_outcome(o, snap.snapshot_at, snap.config).eligible), None)  # fmt: skip
    if c is not None:
        pos = next((i for i, k in enumerate(keys) if snap.config.classify(snap.outcome(
            (k["fixture_id"], k["market"], k["outcome"])).market_probability)
            == snap.config.classify(c.market_probability)), None)  # fmt: skip
        if pos is not None:
            out = _wi(engine, p, rv, store, [_rep(pos, c)], basis="model")
            assert out["status"] == "withheld" and out["reason"] == "model_unavailable"
            assert out["selections_without_model"] == {"hypothetical": 1}
    # an incomplete saved draft: withheld
    p2, rv2, _, keys2, _ = _world(engine, op, 7403, n=5)
    out = _wi(engine, p2, rv2, store, [_rep(1, _alt(_current(engine, rv2), keys2, 1))])
    assert out["status"] == "withheld" and out["reason"] == "draft_not_complete"


def test_your_view_sources_on_postgres(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7404)
    snap = _current(engine, rv)
    a0 = _alt(snap, keys, 0)
    out = _wi(engine, p, rv, store, [_rep(0, a0)], basis="your_view")
    ys = out["your_view_sources"]
    assert ys["replacements"][0]["current_tier"] == "adjusted"  # the owner's FIX_A view
    assert ys["replacements"][0]["hypothetical_tier"] != "adjusted"  # never transferred
    assert ys["composition_changed"] is True
    # the replacement's own saved view is used once the owner has one for that match
    yv.save_your_view(engine, p, yv.RoundContext(rv.id, a0.fixture_id), state(squad=0.10),
                      expected_version=0)  # fmt: skip
    out = _wi(engine, p, rv, store, [_rep(0, a0)], basis="your_view")
    assert out["your_view_sources"]["replacements"][0]["hypothetical_tier"] == "adjusted"
    assert out["your_view_sources"]["composition_changed"] is False


# ------------------------------------------------------------------ historical
def test_historical_comparison_uses_the_submission_edition(engine, store, op):
    p, view, snap0, _ = _rolling_submission(engine, op, store, 7405)
    cur = es.get_entry(engine, p, view.id).current
    hsnap = tools(engine, p, store)._portfolio_state(view.code, coverage=False)["sub_snap"]
    sels = list(cur.selections)
    keys = [{"fixture_id": s["fixture_id"], "market": s["market"], "outcome": s["outcome"]}
            for s in sels]  # fmt: skip
    alt = _alt(hsnap, keys, 1)
    # a newer edition re-prices the alternative (same band): history must not use it
    bump = alt.market_probability * 1.01
    if hsnap.config.classify(bump) != hsnap.config.classify(alt.market_probability):
        bump = alt.market_probability * 0.99
    editions.publish_edition(engine, svc.SYSTEM, view.id,
                             reprice(snap0, now_of(engine), changes={alt.key: bump}),
                             source="development")  # fmt: skip
    latest = _current(engine, view).outcome(alt.key)
    assert latest.reference_odds != alt.reference_odds
    out = _wi(engine, p, view, store, [_rep(1, alt)], kind="submission")
    assert out["status"] == "valid", out
    sub_edition = tools(engine, p, store)._portfolio_state(view.code, coverage=False)["sub"][
        "edition"]  # fmt: skip
    assert out["historical"]["edition"] == sub_edition
    assert out["changes"][0]["replacement"]["odds"] == str(alt.reference_odds)
    # the current side is the verified reconstruction of the recorded figures
    assert abs(out["current"]["headline"]["recover_allocation_or_more"]["probability"]
               - cur.p_recover_market) <= TOL  # fmt: skip
    # Your View: frozen views for the unchanged legs; the replacement is a labelled fallback
    yvo = _wi(engine, p, view, store, [_rep(1, alt)], kind="submission", basis="your_view")
    assert yvo["your_view_sources"]["replacements"][0]["historical_fallback"] is True
    # a later Your View save never changes a historical comparison
    keep = ("current", "hypothetical", "differences", "changes")
    before = json.dumps({k: yvo[k] for k in keep}, default=str, sort_keys=True)
    saved = yv.get_your_view(engine, p, yv.RoundContext(view.id, S.FIX_A))
    yv.save_your_view(engine, p, yv.RoundContext(view.id, S.FIX_A), state(squad=-0.25),
                      expected_version=saved.version)  # fmt: skip
    yv.save_your_view(engine, p, yv.RoundContext(view.id, alt.fixture_id), state(squad=0.2),
                      expected_version=0)  # fmt: skip
    after = _wi(engine, p, view, store, [_rep(1, alt)], kind="submission", basis="your_view")
    assert json.dumps({k: after[k] for k in keep}, default=str, sort_keys=True) == before


# ------------------------------------------------------------------ fingerprint, consistency
def test_a_changed_portfolio_is_identified_by_its_fingerprint(engine, store, op):
    p, rv, _, keys, d = _world(engine, op, 7406)
    snap = _current(engine, rv)
    fp0 = tools(engine, p, store).portfolio_snapshot(rv.code).data["snapshot"]["fingerprint"]
    alt = _alt(snap, keys, 1)
    p6, alt6 = _alt_other(snap, keys, {alt.fixture_id}, {0, 1})
    same = _wi(engine, p, rv, store, [_rep(p6, alt6)], based_on=fp0[:16])
    assert same["portfolio_changed_since_review"] is False
    # the owner then saves a changed (still complete) draft: pick two swapped in the builder
    changed = [*keys[:1], {"fixture_id": alt.fixture_id, "market": str(alt.market),
                           "outcome": str(alt.outcome)}, *keys[2:]]  # fmt: skip
    drafts.save_draft(engine, p, rv.id, changed, expected_version=d.version)
    out = _wi(engine, p, rv, store, [_rep(p6, alt6)], based_on=fp0[:16])
    assert out["portfolio_changed_since_review"] is True and "changed_note" in out
    assert out["baseline"]["draft_version"] == d.version + 1
    fp1 = tools(engine, p, store).portfolio_snapshot(rv.code).data["snapshot"]["fingerprint"]
    assert out["snapshot"]["fingerprint"] == fp1 != fp0
    # the comparison is against the new saved version, never the earlier one
    assert out["current"] != same["current"]


def test_a_concurrent_save_is_invisible_to_a_comparison_in_progress(engine, store, op, monkeypatch):
    p, rv, _, keys, d = _world(engine, op, 7407, view=False)
    snap = _current(engine, rv)
    alt = _alt(snap, keys, 1)
    real, fired = svc._view, []

    def first_statement(conn, round_id):
        if conn.get_isolation_level() != "REPEATABLE READ":
            return real(conn, round_id)
        out = real(conn, round_id)  # the snapshot is taken here
        drafts.save_draft(engine, p, rv.id, keys[:8], expected_version=d.version)
        fired.append(True)
        return out

    monkeypatch.setattr(svc, "_view", first_statement)
    out = _wi(engine, p, rv, store, [_rep(1, alt)])
    monkeypatch.setattr(svc, "_view", real)
    assert fired == [True]
    assert out["status"] == "valid" and out["baseline"]["draft_version"] == d.version
    later = _wi(engine, p, rv, store, [_rep(1, alt)])
    assert later["status"] == "withheld" and later["reason"] == "draft_not_complete"
    assert later["snapshot"]["fingerprint"] != out["snapshot"]["fingerprint"]


# ------------------------------------------------------------------ isolation, read-only
def test_owner_isolation_and_no_identity_argument(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7408)
    alt = _alt(_current(engine, rv), keys, 1)
    other = lucy(engine)
    out = _wi(engine, other, rv, store, [_rep(1, alt)])
    assert out["status"] == "withheld" and out["reason"] == "draft_not_complete"
    sub = _wi(engine, other, rv, store, [_rep(1, alt)], kind="submission")
    assert sub["reason"] == "no_submission"
    import inspect

    from diski9.owner_tools import OwnerTools, OwnerToolsRefused

    params = set(inspect.signature(OwnerTools.portfolio_what_if).parameters)
    assert params == {"self", "round_code", "portfolio_kind", "basis", "replacements",
                      "based_on"}  # fmt: skip
    with pytest.raises(OwnerToolsRefused):
        tools(engine, dataclasses.replace(other, features=frozenset()), store)


def test_comparisons_write_nothing_and_start_nothing(engine, store, op, monkeypatch):
    p, view, _, _ = _rolling_submission(engine, op, store, 7409)
    from diski9.lucy import confirm

    def no_token(*a, **k):
        raise AssertionError("a hypothetical comparison never mints a confirmation token")

    monkeypatch.setattr(confirm, "mint", no_token)
    sels = list(es.get_entry(engine, p, view.id).current.selections)
    keys = [{"fixture_id": s["fixture_id"], "market": s["market"], "outcome": s["outcome"]}
            for s in sels]  # fmt: skip
    hsnap = tools(engine, p, store)._portfolio_state(view.code, coverage=False)["sub_snap"]
    alt = _alt(hsnap, keys, 1)
    ledger = "SELECT count(*), max(at) FROM match_research.usage_ledger"
    with transaction(engine) as conn:
        led0 = tuple(conn.execute(sa.text(ledger)).one())
    before = snapshot_of_private_state(engine, [p.user_id])
    seen = []

    def listen(conn, cursor, statement, *a):
        seen.append(statement.lstrip().split(None, 1)[0].upper())

    sa.event.listen(engine, "before_cursor_execute", listen)
    try:
        for kind in ("draft", "submission"):
            for basis in wi.BASES:
                tools(engine, p, store).portfolio_what_if(
                    view.code, portfolio_kind=kind, basis=basis, replacements=[_rep(1, alt)]
                )
    finally:
        sa.event.remove(engine, "before_cursor_execute", listen)
    assert seen and not [s for s in seen if s in WRITE_WORDS], seen
    assert snapshot_of_private_state(engine, [p.user_id]) == before
    with transaction(engine) as conn:
        assert tuple(conn.execute(sa.text(ledger)).one()) == led0
    tree = ast.parse(Path(wi.__file__).read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    for bad in ("research_service", "research_providers", "your_view_apply", "lucy",
                "match_research", "httpx", "confirm", "repositories", "db"):  # fmt: skip
        assert not [m for m in mods if m and bad in m.split(".")], (bad, mods)


# ------------------------------------------------------------------ conversation path
def test_the_registry_path_fits_whole_and_refuses_bad_arguments(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7410)
    snap = _current(engine, rv)
    a0, a6 = _alt(snap, keys, 0), None
    a6 = _alt(snap, keys, 6, exclude={a0.fixture_id})
    reg = build_registry(store, resolve_context(store, S.FIX_A),
                         owner_tools=tools(engine, p, store))  # fmt: skip
    args = {"round_code": rv.code, "portfolio": "draft", "basis": "your_view",
            "replaced_1": f"{keys[0]['fixture_id']}|{keys[0]['market']}|{keys[0]['outcome']}", "fixture_id_1": int(a0.fixture_id),
            "market_1": str(a0.market), "outcome_1": str(a0.outcome),
            "replaced_2": f"{keys[6]['fixture_id']}|{keys[6]['market']}|{keys[6]['outcome']}", "fixture_id_2": int(a6.fixture_id),
            "market_2": str(a6.market), "outcome_2": str(a6.outcome),
            "snapshot_fingerprint": None}  # fmt: skip
    out = reg.call("portfolio_what_if", args)
    text = json.dumps(out, default=str)
    assert out["status"] == "ok" and out["data"]["status"] == "valid", out
    assert lucy_engine._fit(out) == text and len(text) < lucy_engine.TOOL_RESULT_CHARS
    assert "reduced" not in out["data"]
    for bad in (args | {"user_id": str(p.user_id)}, args | {"basis": "research"},
                args | {"replaced_1": 0}, {k: v for k, v in args.items() if k != "basis"}):  # fmt: skip
        r = reg.call("portfolio_what_if", bad)
        assert r["status"] == "refused" and r["reason"] == "invalid_arguments"


def test_a_scripted_turn_runs_two_comparisons_and_the_third_is_refused(engine, store, op):
    from diski9.lucy.demo import demo_runtime
    from diski9.lucy.model import FunctionCall, ModelStep, ScriptedModel
    from diski9.lucy.service import LucyService
    from diski9.match_research.lifecycle import InMemoryRepository

    p, rv, _, keys, _ = _world(engine, op, 7411)
    alt = _alt(_current(engine, rv), keys, 1)
    args = {"round_code": rv.code, "portfolio": "draft", "basis": "market",
            "replaced_1": f"{keys[1]['fixture_id']}|{keys[1]['market']}|{keys[1]['outcome']}",
            "fixture_id_1": int(alt.fixture_id), "market_1": str(alt.market),
            "outcome_1": str(alt.outcome), "replaced_2": None, "fixture_id_2": None,
            "market_2": None, "outcome_2": None, "snapshot_fingerprint": None}  # fmt: skip
    seen = {}

    def script(instructions, items, tools_):
        if items[-1].get("type") != "function_call_output":
            seen["tools"] = [t["name"] for t in tools_]
            seen["instructions"] = instructions
            return ModelStep(calls=tuple(FunctionCall(f"c{i}", "portfolio_what_if", args)
                                         for i in range(3)),
                             usage={"openai_input": 900, "openai_output": 20})  # fmt: skip
        seen["outputs"] = [json.loads(x["output"]) for x in items
                           if x.get("type") == "function_call_output"]  # fmt: skip
        return ModelStep(text="Simulated reply.", usage={"openai_input": 1000,
                                                         "openai_output": 50})  # fmt: skip

    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: S.NOW, repo)
    lsvc = LucyService(store=store, runtime=rt, model=ScriptedModel(script),
                       principal=lambda: p,
                       owner_tools_factory=lambda pr: tools(engine, pr, store))  # fmt: skip
    s = lsvc.open()
    lsvc.set_context(s.session_id, S.FIX_A)
    _, res = lsvc.send(s.session_id, "Compare my second pick with that alternative.")
    assert res.status == "completed", res
    assert "portfolio_what_if" in seen["tools"]
    assert "Leave the decision with the owner" in seen["instructions"]
    outs = seen["outputs"]
    assert [o["status"] for o in outs] == ["ok", "ok", "refused"]
    assert outs[2]["reason"] == "scenario_limit"
    assert outs[0]["data"]["status"] == "valid"
    assert "a hypothetical comparison" in res.checked
    rows = [r for r in repo.ledger if r["units"].get("lookup_id") == res.lookup_id]
    assert [r["units"]["kind"] for r in rows] == ["reservation", "settlement"], repo.ledger
    assert len(repo.ledger) == 2  # the comparisons themselves charge nothing
