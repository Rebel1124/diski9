# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 4D on PostgreSQL: a hypothetical comparison names the replaced selection by
its identity (``fixture|market|outcome``), and the service locates it in the compared
portfolio. Live S4 compared the confirmed submission using a draft row number: the draft
keeps the owner's building order, the submission is grouped by bucket (A, B, C), so the
same number named a different pick there. These tests reproduce that mechanism, show the
identity path selects the intended pick (or refuses clearly), and pin that the results
equal the existing position path, so the accepted mathematics are unchanged."""

from __future__ import annotations

from test_backend_cp97_stage3b_what_if import _alt, _current, _rep, _world
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    _rolling_submission,
    lucy,
    op,
    store,
    store_path,
    tools,
)

from diski9.backend.services import drafts
from diski9.backend.services import entries as es
from diski9.owner_tools import tools as ot_mod


def _key(k) -> str:
    return f"{k['fixture_id']}|{k['market']}|{k['outcome']}"


def _strip(d):
    """Comparison data without the read-time snapshot stamp and the identity echo."""
    out = {k: v for k, v in d.items() if k != "snapshot"}
    out["requested"] = [{k: v for k, v in r.items() if k != "replaced_key"}
                        for r in d.get("requested") or ()]  # fmt: skip
    return out


def _wi(t, rv, reps, kind="draft", basis="market"):
    return t.portfolio_what_if(rv.code, portfolio_kind=kind, basis=basis, replacements=reps)


def _orders(engine, p, view, store):
    """(draft keys in building order, submission keys in bucket order)."""
    t = tools(engine, p, store)
    st = t._portfolio_state(view.code, coverage=False)
    draft = [r["selection_key"] for r in st["data"]["draft"]["rows"]]
    sub = [r["selection_key"] for r in st["data"]["submission"]["rows"]]
    return t, st, draft, sub


def _other_on_match(snap, key):
    """Another outcome on the replaced selection's own match (any market)."""
    fid, m, o = key.split("|")
    for x in snap.outcomes:
        if str(x.fixture_id) == fid and (str(x.market), str(x.outcome)) != (m, o):
            return x
    return None


# ------------------------------------------------------------------ S4 reproduction
def test_s4_mechanism_reproduced_and_corrected_on_the_submission(engine, store, op):
    """A draft row number names another pick in the submission (the S4 wrong slot); the
    same selection named by identity is found at its own submission position."""
    p, view, _, _ = _rolling_submission(engine, op, store, 7461)
    t, st, draft, sub = _orders(engine, p, view, store)
    assert sorted(draft) == sorted(sub) and draft != sub  # same picks, different order
    i = next(i for i, k in enumerate(draft) if sub.index(k) != i)  # a moved selection
    intended = draft[i]
    hsnap = st["sub_snap"]
    other = next(x for x in hsnap.outcomes if f"{x.fixture_id}|{x.market}|{x.outcome}"
                 not in sub and str(x.fixture_id) == intended.split("|")[0])  # fmt: skip
    rep = (None, str(other.market), str(other.outcome))
    # the S4 path: the draft row number against the submission names a different pick
    wrong = _wi(t, view, [(i, *rep)], kind="submission")
    assert wrong.status == "ok"
    assert wrong.data["requested"][0]["fixture_id"] != int(intended.split("|")[0])
    assert "replaced_key" not in wrong.data["requested"][0]  # a bare number names nothing
    # the corrected path: the identity is located at its own submission position
    right = _wi(t, view, [(intended, *rep)], kind="submission")
    assert right.status == "ok", (right.reason, right.message)
    req = right.data["requested"][0]
    assert req["position"] == sub.index(intended) and req["replaced_key"] == intended
    assert req["fixture_id"] == int(intended.split("|")[0])  # the intended match
    if right.data["status"] == "valid":
        assert right.data["changes"][0]["replaced"]["key"] == intended
    else:  # an eligibility refusal names the intended selection and explains itself
        issue = right.data["issues"][0]
        assert issue["replaced_key"] == intended and issue["message"]


def test_identity_equals_the_position_path_for_the_submission(engine, store, op):
    p, view, _, _ = _rolling_submission(engine, op, store, 7462)
    t, st, _, sub = _orders(engine, p, view, store)
    keys = [dict(zip(("fixture_id", "market", "outcome"), k.split("|"), strict=True))
            for k in sub]  # fmt: skip
    for k in keys:
        k["fixture_id"] = int(k["fixture_id"])
    alt = _alt(st["sub_snap"], keys, 1)
    by_pos = _wi(t, view, [_rep(1, alt)], kind="submission")
    by_key = _wi(t, view, [(sub[1], *_rep(1, alt)[1:])], kind="submission")
    assert by_pos.status == by_key.status == "ok"
    assert _strip(by_key.data) == _strip(by_pos.data)


# ------------------------------------------------------------------ draft paths
def test_draft_alternative_fixture_same_match_and_two_selections(engine, store, op):
    p, rv, _, keys, d = _world(engine, op, 7463)
    snap, t = _current(engine, rv), tools(engine, p, store)
    alt = _alt(snap, keys, 1)
    # an alternative on a match outside the portfolio: identical to the position path
    a = _wi(t, rv, [(_key(keys[1]), *_rep(1, alt)[1:])])
    b = _wi(t, rv, [_rep(1, alt)])
    assert a.status == b.status == "ok" and _strip(a.data) == _strip(b.data)
    assert a.data["requested"][0]["replaced_key"] == _key(keys[1])
    # a different outcome on the replaced selection's own match (no fixture named)
    pos, same = next((i, x) for i, k in enumerate(keys)
                     if (x := _other_on_match(snap, _key(k))))  # fmt: skip
    s1 = _wi(t, rv, [(_key(keys[pos]), None, str(same.market), str(same.outcome))])
    s2 = _wi(t, rv, [(pos, int(same.fixture_id), str(same.market), str(same.outcome))])
    assert s1.status == s2.status == "ok" and _strip(s1.data) == _strip(s2.data)
    # two selections, evaluated together
    alt2 = _alt(snap, keys, 2, exclude={alt.fixture_id})
    two_k = _wi(t, rv, [(_key(keys[1]), *_rep(1, alt)[1:]), (_key(keys[2]), *_rep(2, alt2)[1:])])
    two_p = _wi(t, rv, [_rep(1, alt), _rep(2, alt2)])
    assert two_k.status == two_p.status == "ok" and _strip(two_k.data) == _strip(two_p.data)
    assert drafts.get_draft(engine, p, rv.id).version == d.version  # nothing written


# ------------------------------------------------------------------ fail safely
def test_missing_malformed_ambiguous_and_absent_portfolio_are_refused(engine, store, op,
                                                                     monkeypatch):  # fmt: skip
    p, rv, snap, keys, d = _world(engine, op, 7464)
    t = tools(engine, p, store)
    alt = _alt(snap, keys, 1)
    rep = _rep(1, alt)[1:]
    outside = f"{alt.fixture_id}|{alt.market}|{alt.outcome}"  # not in the portfolio
    for key, reason in (
        (outside, "selection_not_found"),
        ("Bournemouth", "selection_not_found"),  # Stage 4F: a name, not in the portfolio
        ("0|1X2|HOME", "invalid_request"),
        ("1|2", "invalid_request"),
    ):
        res = _wi(t, rv, [(key, *rep)])
        assert res.status != "ok" and res.reason == reason, key
    # no confirmed submission: refused, nothing guessed from the draft
    res = _wi(t, rv, [(_key(keys[1]), *rep)], kind="submission")
    assert res.status != "ok" and res.reason == "no_portfolio"
    # an ambiguous identity (two rows) is refused, never resolved to either
    real = ot_mod._row_keys
    monkeypatch.setattr(ot_mod, "_row_keys", lambda st, kind: {
        k: v * 2 for k, v in (real(st, kind) or {}).items()})  # fmt: skip
    res = _wi(t, rv, [(_key(keys[1]), *rep)])
    assert res.status != "ok" and res.reason == "ambiguous_selection"
    assert drafts.get_draft(engine, p, rv.id).version == d.version
    assert es.get_entry(engine, p, rv.id).current is None  # nothing confirmed or written


# ------------------------------------------------------------------ single-selection value
def test_selection_value_uses_the_existing_analytics_and_the_quoted_price(engine, store, op):
    from test_backend_owner_tools import S

    from diski9.odds.value import expected_value
    from diski9.owner_tools import portfolio as pf
    from diski9.owner_tools import what_if as wi

    p, rv, _, keys, d = _world(engine, op, 7465)
    t = tools(engine, p, store)
    whole = t.selection_value(
        S.FIX_A, round_code=rv.code
    )  # the match with a saved Your View (squad -0.10)
    assert whole.status == "ok", (whole.reason, whole.message)
    rows = {r["key"]: r for r in whole.data["outcomes"]}
    st = t._portfolio_state(rv.code, alt_fids={S.FIX_A}, coverage=False)
    for o in [x for x in st["snap"].outcomes if x.fixture_id == S.FIX_A]:
        a = pf.selection_analytics(o, st["config"], wi._alt_view(st, o))
        r = rows[pf._key(o)]
        assert r["reference_odds"] == a["reference_odds"]  # the same calculations
        assert r["market_p"] == a["market"]["probability"]
        assert r["market_fair_odds"] == 1 / a["market"]["probability"]
        if a["model"]["available"]:
            assert (r["model_p"], r["model_ev"]) == (a["model"]["probability"],
                                                     a["model"]["estimated_ev"])  # fmt: skip
            assert r["model_fair_odds"] == a["model"]["fair_odds"]
    assert any(r.get("yv") == "adjusted" for r in rows.values())  # the owner's own view
    assert whole.data["price_note"].startswith("Reference odds are this")
    assert "not a live bookmaker price" in whole.data["price_note"] or \
        "not a real or live bookmaker price" in whole.data["price_note"]  # fmt: skip
    # one selection with a quoted price
    o = next(x for x in st["snap"].outcomes if x.fixture_id == S.FIX_A)
    ref = float(o.reference_odds)
    near, far = f"{ref * 1.05:.2f}", f"{ref * 1.6:.2f}"
    one = t.selection_value(S.FIX_A, str(o.market), str(o.outcome), near, rv.code)
    q = one.data["outcomes"][0]["quoted"]
    assert len(one.data["outcomes"]) == 1 and q["materially_different"] is False
    assert q["at_quoted_price"]["market"]["estimated_ev"] == expected_value(
        o.market_probability, float(near))  # fmt: skip
    q2 = t.selection_value(S.FIX_A, str(o.market), str(o.outcome), far, rv.code).data["outcomes"][0]
    assert q2["quoted"]["materially_different"] is True and q2["quoted"]["vs_reference_pct"] > 50
    assert drafts.get_draft(engine, p, rv.id).version == d.version  # nothing written


def test_selection_value_refuses_bad_input_safely(engine, store, op):
    from test_backend_owner_tools import S

    p, rv, _, _, _ = _world(engine, op, 7466)
    t = tools(engine, p, store)
    for args, reason in (((S.FIX_A, "1X2", None, None), "invalid_request"),
                         ((S.FIX_A, None, None, "2.10"), "invalid_request"),
                         ((S.FIX_A, "1X2", "HOME", "1.00"), "invalid_request"),
                         ((S.FIX_A, "1X2", "HOME", "abc"), "invalid_request"),
                         ((S.FIX_A, "1X2", "CORNERS", None), "invalid_request"),  # 4F
                         ((99_999_999, None, None, None), "not_in_edition")):  # fmt: skip
        res = t.selection_value(*args, rv.code)
        assert res.status != "ok" and res.reason == reason, args
