# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 4F (C1) on PostgreSQL: a hypothetical comparison named the way the owner
says it. Live S5: "swap Amazulu to win for Brighton to beat Ipswich" never ran - each turn
spent its model calls on two portfolio reads and store-wide fixture lookups (one "team not
found", one "several fixtures") before the comparison could be reached. The comparison
tool now takes the replaced pick by its team or match and the alternative by its teams,
and finds both in the compared edition itself (never the wider store), so the turn is:
one comparison call, then the reply. Several or no matches are refused with candidates.

The round is the standard rolling development world with three matches renamed: the
portfolio's first match is AmaZulu v Kruger United, and two matches outside it are
Brighton v Ipswich and Brighton v Chelsea."""

from __future__ import annotations

import dataclasses

from rolling_helpers import confirm as rolling_confirm
from rolling_helpers import keys_excluding, now_of, publish_rolling, reprice, save
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    WORLD_MAP,
    _completable,
    lucy,
    op,
    remap,
    store,
    store_path,
    tools,
)

from diski9.backend.services import editions
from diski9.backend.services import rounds as svc
from tests import football_tools_store as S  # noqa: E402

NAMES = {S.FIX_A: ("AmaZulu", "Kruger United"), S.FIX_B: ("Brighton", "Ipswich"),
         S.FIX_C: ("Brighton", "Chelsea")}  # fmt: skip


def _named(snap):
    snap = remap(WORLD_MAP)(snap)
    fx = tuple(dataclasses.replace(f, home=NAMES[f.fixture_id][0], away=NAMES[f.fixture_id][1])
               if f.fixture_id in NAMES else f for f in snap.fixtures)  # fmt: skip
    return dataclasses.replace(snap, fixtures=fx)


def _world(engine, op, store, seed=7461):
    """A confirmed submission whose first pick is AmaZulu v Kruger United (FIX_A home)."""
    p = lucy(engine)
    view, snap, _ = publish_rolling(engine, op, seed=seed, transform=_named)
    ed = lambda c: editions.publish_edition(engine, svc.SYSTEM, view.id, c,  # noqa: E731
                                            source="development")  # fmt: skip
    ed(reprice(snap, now_of(engine)))
    keys = [{"fixture_id": S.FIX_A, "market": "1X2", "outcome": "HOME"}]
    keys += keys_excluding(snap, exclude={S.FIX_A, S.FIX_B, S.FIX_C}, n=8)
    d = save(engine, p, view, _completable(snap, keys))
    rolling_confirm(engine, p, view, d)
    t = tools(engine, p, store)
    return t, view


def _same_bucket_on(t, view, fid):
    """An eligible outcome of match ``fid`` in the bucket of the AmaZulu pick (frozen)."""
    st = t._portfolio_state(view.code, coverage=False)
    snap, cfg = st["sub_snap"], st["config"]
    amazulu = snap.outcome((S.FIX_A, "1X2", "HOME"))
    want = cfg.classify(amazulu.market_probability)
    return next(o for o in snap.outcomes if o.fixture_id == fid
                and cfg.classify(o.market_probability) == want)  # fmt: skip


def _wi(t, view, replaced, alt, market, outcome, kind="submission", basis="market"):
    return t.portfolio_what_if(view.code, portfolio_kind=kind, basis=basis,
                               replacements=[(replaced, alt, market, outcome)])  # fmt: skip


def _strip(d):
    out = {k: v for k, v in d.items() if k != "snapshot"}
    out["requested"] = [{k: v for k, v in r.items() if k != "replaced_key"}
                        for r in d.get("requested") or ()]  # fmt: skip
    return out


def test_fully_specified_by_names_equals_the_key_path(engine, store, op):
    """One call: "Amazulu" (the owner's spelling) and "Brighton v Ipswich" resolve in the
    frozen edition, and the figures equal the accepted key-and-id path exactly."""
    t, view = _world(engine, op, store)
    o = _same_bucket_on(t, view, S.FIX_B)
    by_name = _wi(t, view, "Amazulu", "Brighton v Ipswich", str(o.market), str(o.outcome))
    assert by_name.status == "ok", (by_name.reason, by_name.message)
    by_key = _wi(t, view, f"{S.FIX_A}|1X2|HOME", S.FIX_B, str(o.market), str(o.outcome))
    assert by_key.status == "ok"
    assert _strip(by_name.data) == _strip(by_key.data)
    assert by_name.data["requested"][0]["replaced_key"] == f"{S.FIX_A}|1X2|HOME"
    assert by_name.data["requested"][0]["fixture_id"] == S.FIX_B


def test_natural_phrasings_resolve(engine, store, op):
    t, view = _world(engine, op, store)
    o = _same_bucket_on(t, view, S.FIX_B)
    for replaced, alt in [("AmaZulu to win", "Brighton to beat Ipswich"),
                          ("Amazulu v Kruger United", "Ipswich v Brighton"),
                          ("kruger", "brighton against ipswich")]:  # fmt: skip
        r = _wi(t, view, replaced, alt, str(o.market), str(o.outcome))
        assert r.status == "ok", (replaced, alt, r.reason)


def test_clarification_two_turns(engine, store, op):
    """Turn 1: "Brighton" fits two matches in the edition: refused with both candidates,
    nothing compared. Turn 2, after the owner says which: the comparison completes."""
    t, view = _world(engine, op, store)
    o = _same_bucket_on(t, view, S.FIX_B)
    first = _wi(t, view, "Amazulu", "Brighton", str(o.market), str(o.outcome))
    assert first.status == "ambiguous" and first.reason == "several_matches"
    assert {c["match"] for c in first.data["candidates"]} == {
        "Brighton v Ipswich",
        "Brighton v Chelsea",
    }
    assert all(c["kickoff"] for c in first.data["candidates"])
    second = _wi(t, view, "Amazulu", "Brighton v Ipswich", str(o.market), str(o.outcome))
    assert second.status == "ok"


def test_unknown_or_outside_names_are_refused_never_guessed(engine, store, op):
    t, view = _world(engine, op, store)
    o = _same_bucket_on(t, view, S.FIX_B)
    absent = _wi(t, view, "Amazulu", "Arsenal v Liverpool", str(o.market), str(o.outcome))
    assert absent.status == "not_found" and absent.reason == "match_not_in_edition"
    # a replaced name that is not one of the portfolio's matches (Brighton is outside it)
    outside = _wi(t, view, "Brighton", "Brighton v Ipswich", str(o.market), str(o.outcome))
    assert outside.status == "not_found" and outside.reason == "selection_not_found"
    nothing = _wi(t, view, "to win", "Brighton v Ipswich", str(o.market), str(o.outcome))
    assert nothing.status == "not_found"


def test_draft_comparison_by_names(engine, store, op):
    t, view = _world(engine, op, store)
    o = _same_bucket_on(t, view, S.FIX_B)
    r = _wi(t, view, "Amazulu", "Brighton v Ipswich", str(o.market), str(o.outcome),
            kind="draft")  # fmt: skip
    assert r.status == "ok", (r.reason, r.message)


# ============================================================ C2: value without a round price
def _round_without(engine, op, store, drop=None, seed=7471):
    """A rolling round that does not contain the synthetic store's matches (dev ids only),
    or - with ``drop`` - the standard world with one market removed from FIX_B."""
    from test_backend_owner_tools import state

    from diski9.backend.services import your_view as yv

    def without(snap):
        snap = remap(WORLD_MAP)(snap)
        return dataclasses.replace(
            snap,
            outcomes=tuple(
                o for o in snap.outcomes if not (o.fixture_id == S.FIX_B and o.market == drop)
            ),
        )

    p = lucy(engine)
    view, snap, _ = publish_rolling(engine, op, seed=seed,
                                    transform=without if drop else None)  # fmt: skip
    t = tools(engine, p, store)
    stamp, st = t._live_stamp(S.FIX_A)
    assert st == "A"
    # the owner's live Your View on FIX_A: +0.10 squad for the away side (as Newcastle)
    yv.save_your_view(engine, p, yv.LiveContext(S.FIX_A, stamp),
                      state(squad=0.10, side="away"), expected_version=0)  # fmt: skip
    return t, view, stamp


def test_value_for_a_match_outside_the_round_gives_fair_odds_and_ev(engine, store, op):
    """The S5 Newcastle case: the match is not in the round, so there is no reference
    price - yet fair odds and the EV at 3.50 come back, from the live research context."""
    from diski9.backend.services import your_view as yv
    from diski9.odds.value import expected_value
    from diski9.screener import goal_model as gm

    t, view, stamp = _round_without(engine, op, store)
    r = t.selection_value(S.FIX_A, "1X2", "AWAY", "3.50", view.code)
    assert r.status == "ok", (r.reason, r.message)
    d = r.data
    assert d["reference_price"] is None and d["reference_status"] == "fixture_not_in_round"
    assert "outcomes" not in d and "vs_reference_pct" not in str(d)  # no comparison made
    base = yv.parse_stamp(stamp)
    p_model = gm.markets(base.home, base.away)["away"]
    p_yv = gm.markets(base.home, round(base.away + 0.10, 2))["away"]
    m, y = d["perspectives"]["diski9"], d["perspectives"]["your_view"]
    assert m["probability"] == p_model and y["probability"] == p_yv
    assert y["fair_odds"] == 1 / p_yv and y["estimated_ev_at_quote"] == expected_value(p_yv, 3.5)
    assert y["ev_direction"] in ("positive", "negative", "neutral")
    assert "no round price" in " ".join(r.notes)


def test_missing_market_or_outcome_is_named_precisely(engine, store, op):
    t, view, _ = _round_without(engine, op, store, drop="BTTS", seed=7472)
    r = t.selection_value(S.FIX_B, "BTTS", "BTTS_YES", None, view.code)
    assert r.status == "ok" and r.data["reference_status"] == "market_not_offered"
    assert "research_baseline" in r.data["perspectives"]  # State B: market-informed baseline
    assert "estimated_ev_at_quote" not in r.data["perspectives"]["research_baseline"]
    whole = t.selection_value(S.FIX_C, None, None, None, view.code)
    assert whole.status == "ok"  # a priced match: the existing path, unchanged
    bad = t.selection_value(S.FIX_A, "1X2", "BTTS_YES", "2.0", view.code)
    assert bad.status != "ok"


def test_no_probability_no_value(engine, store, op):
    """A match outside the round with no live baseline and no Your View: refused with
    the precise reason - nothing invented."""
    t, view, _ = _round_without(engine, op, store, seed=7473)
    r = t.selection_value(S.FIX_C, "1X2", "HOME", "2.50", view.code)
    assert r.status == "not_found" and r.reason == "fixture_not_in_round"
