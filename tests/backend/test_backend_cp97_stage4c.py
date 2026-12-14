# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.7 Stage 4C on PostgreSQL (R-4C-5): a hypothetical comparison that names the replaced
selection's own match (``fixture_id`` null) needs no fixture lookup. The match comes from
the saved portfolio itself and is checked again in the comparison's own snapshot; the
result is identical to naming the fixture explicitly; nothing is written."""

from __future__ import annotations

from test_backend_cp97_stage3b_what_if import _current, _world
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    lucy,
    op,
    store,
    store_path,
    tools,
)

from diski9.backend.services import drafts
from diski9.owner_tools import tools as ot_mod


def _other_pick(snap, key):
    """Another outcome on the same match (any market), for a same-match comparison."""
    for o in snap.outcomes:
        if o.fixture_id == key["fixture_id"] and (str(o.market), str(o.outcome)) != (
                key["market"], key["outcome"]):  # fmt: skip
            return o
    return None


def test_same_match_replacement_equals_the_explicit_fixture(engine, store, op):
    p, rv, _, keys, d = _world(engine, op, 7451)
    snap = _current(engine, rv)
    pos, alt = next((i, o) for i, k in enumerate(keys) if (o := _other_pick(snap, k)))
    t = tools(engine, p, store)
    same = t.portfolio_what_if(
        rv.code,
        portfolio_kind="draft",
        basis="market",
        replacements=[(pos, None, str(alt.market), str(alt.outcome))],
    )
    explicit = t.portfolio_what_if(rv.code, portfolio_kind="draft", basis="market",
                                   replacements=[(pos, int(alt.fixture_id), str(alt.market),
                                                  str(alt.outcome))])  # fmt: skip
    assert same.status == explicit.status == "ok"
    strip = lambda d: {k: v for k, v in d.items() if k != "snapshot"}  # noqa: E731
    assert strip(same.data) == strip(explicit.data)  # as_of is each read's own time
    assert same.data["snapshot"]["fingerprint"] == explicit.data["snapshot"]["fingerprint"]
    assert same.data["requested"][0]["fixture_id"] == int(alt.fixture_id)
    assert drafts.get_draft(engine, p, rv.id).version == d.version  # nothing written


def test_same_match_needs_a_saved_selection_at_that_position(engine, store, op):
    p, rv, _, keys, _ = _world(engine, op, 7452)
    res = tools(engine, p, store).portfolio_what_if(
        rv.code, portfolio_kind="draft", basis="market",
        replacements=[(len(keys) + 3, None, "1X2", "HOME")])  # fmt: skip
    assert res.status != "ok" and res.reason == "invalid_request"


def test_a_portfolio_changed_between_the_two_reads_is_refused(engine, store, op, monkeypatch):
    p, rv, _, keys, _ = _world(engine, op, 7453)
    snap = _current(engine, rv)
    pos, alt = next((i, o) for i, k in enumerate(keys) if (o := _other_pick(snap, k)))
    real = ot_mod._row_fixtures
    calls = []

    def moved(st, kind):  # the second read sees another match at that position
        out = dict(real(st, kind))
        calls.append(1)
        if len(calls) == 2:
            out[pos] = out[pos] + 1
        return out

    monkeypatch.setattr(ot_mod, "_row_fixtures", moved)
    res = tools(engine, p, store).portfolio_what_if(
        rv.code, portfolio_kind="draft", basis="market",
        replacements=[(pos, None, str(alt.market), str(alt.outcome))])  # fmt: skip
    assert res.status != "ok" and res.reason == "portfolio_changed"
