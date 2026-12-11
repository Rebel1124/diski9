# ruff: noqa: F811 - pytest fixtures re-exported from test_backend_owner_tools
"""CP9.6-F (F): Lucy's Challenge-data tools through the conversation registry, on the
disposable local PostgreSQL database (never a production competition database).

The CP9.4-C owner tools are verified in depth in ``test_backend_owner_tools.py``; here
they are exercised exactly as Lucy reaches them (``lucy.registry.build_registry`` with
the server-built ``OwnerTools``): owner and match isolation, state restrictions,
unavailable data, and no writes of any kind (private-state fingerprints and a statement
listener). No provider or API-Football call.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import sqlalchemy as sa
from test_backend_owner_tools import (  # noqa: F401 - fixtures re-exported for pytest
    WRITE_WORDS,
    _rolling_submission,
    lucy,
    no_provider_calls,
    op,
    snapshot_of_private_state,
    store,
    store_path,
    tools,
)

from diski9.lucy.context import resolve_context
from diski9.lucy.registry import build_registry

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root

from tests import football_tools_store as S  # noqa: E402

OWNER_TOOLS = ("challenge_overview", "my_selections", "my_portfolio_review", "my_your_view")


def registry(engine, store, p, fixture_id=S.FIX_A, state=None):
    ctx = resolve_context(store, fixture_id)
    if state:
        ctx = dataclasses.replace(ctx, state=state)
    return build_registry(store, ctx, owner_tools=tools(engine, p, store))


def statements(engine):
    seen = []

    def listen(conn, cursor, statement, *a):
        seen.append(statement.lstrip().split(None, 1)[0].upper())

    sa.event.listen(engine, "before_cursor_execute", listen)
    return seen, lambda: sa.event.remove(engine, "before_cursor_execute", listen)


def _earliest_close(engine):
    """A close for this module's round that makes it the current round (the open round
    with the earliest deadline ahead), whatever open rounds other modules left in the
    shared session database: a day ahead, or a minute before the earliest open deadline.
    The module needs only a few seconds, so five minutes ahead is enough; should another
    round close sooner than that, wait for its deadline to pass (it then stops being the
    current round) rather than race it."""
    import time
    from datetime import timedelta

    floor = timedelta(minutes=5)
    query = sa.text("SELECT now(), min(deadline_at) FROM app.rounds "
                    "WHERE status = 'open' AND deadline_at > now()")  # fmt: skip
    while True:
        with engine.connect() as conn:
            now, first = conn.execute(query).one()
        if first is None or first - now >= floor + timedelta(minutes=1):
            break
        time.sleep((first - now).total_seconds() + 1)
    close = now + timedelta(days=1)
    if first is not None:
        close = min(close, first - timedelta(minutes=1))
    assert close >= now + floor, "another open round closes too soon"
    return close


def test_owner_and_match_isolation_through_the_registry(engine, store, op):
    # my_your_view reads the current round (Lucy is pinned to the match, not a round)
    p, view, _, _ = _rolling_submission(engine, op, store, 5611, close_at=_earliest_close(engine))
    other = lucy(engine)
    mine = registry(engine, store, p)
    theirs = registry(engine, store, other)
    assert set(OWNER_TOOLS) <= set(mine.names)

    sel = mine.call("my_selections", {"round_code": view.code})
    assert sel["status"] == "ok" and sel["data"]["submission"] is not None
    assert theirs.call("my_selections", {"round_code": view.code})["data"]["submission"] is None
    assert theirs.call("my_portfolio_review",
                       {"round_code": view.code})["data"]["recorded_submission"] is None  # fmt: skip

    # Your View is pinned to the match in context: no fixture argument exists
    yv_spec = mine.specs["my_your_view"].parameters["properties"]
    assert "fixture_id" not in yv_spec
    a = mine.call("my_your_view", {"view_context": "round"})
    b = registry(engine, store, p, fixture_id=S.FIX_B).call("my_your_view",
                                                           {"view_context": "round"})  # fmt: skip
    assert a["status"] == "ok" and a != b, a  # FIX_A has the saved view; FIX_B does not
    assert str(S.FIX_B) not in str(a)
    assert theirs.call("my_your_view", {"view_context": "round"}) != a  # never another's
    # extra arguments (an identity, another match, SQL) are refused by the strict schema
    assert mine.call("my_selections", {"round_code": view.code,
                                       "user_id": other.user_id})["status"] == "refused"  # fmt: skip


def test_unavailable_data_is_said_plainly(engine, store, op):
    p = lucy(engine)
    reg = registry(engine, store, p)
    for name in OWNER_TOOLS[:3]:
        out = reg.call(name, {"round_code": "NO-SUCH-ROUND"})
        assert out["status"] in ("unavailable", "not_found", "refused"), (name, out)
        assert "Traceback" not in str(out) and "app." not in str(out.get("message", ""))


def test_state_c_still_answers_challenge_data_without_research_numbers(engine, store, op):
    p, view, _, _ = _rolling_submission(engine, op, store, 5612)
    reg = registry(engine, store, p, state="C")
    assert set(OWNER_TOOLS) <= set(reg.names)  # the owner's own Challenge data
    assert "research_findings" not in reg.names  # no research supplied here
    assert reg.call("challenge_overview", {"round_code": view.code})["status"] == "ok"


def test_registry_calls_write_nothing(engine, store, op):
    p, view, _, _ = _rolling_submission(engine, op, store, 5613)
    other = lucy(engine)
    before = snapshot_of_private_state(engine, [p.user_id, other.user_id])
    seen, stop = statements(engine)
    try:
        for who in (p, other):
            reg = registry(engine, store, who)
            for name in OWNER_TOOLS[:3]:
                reg.call(name, {"round_code": view.code})
                reg.call(name, {"round_code": None})
            reg.call("my_your_view", {"view_context": "round"})
            reg.call("my_your_view", {"view_context": "live"})
    finally:
        stop()
    assert seen and not [s for s in seen if s in WRITE_WORDS], set(seen)
    assert snapshot_of_private_state(engine, [p.user_id, other.user_id]) == before


def test_lucy_has_no_writer_for_your_view_selections_or_portfolios(engine, store, op):
    p = lucy(engine)
    names = registry(engine, store, p).names
    for word in ("save", "submit", "confirm", "withdraw", "apply", "adopt", "update", "write"):
        assert not [n for n in names if word in n], word
