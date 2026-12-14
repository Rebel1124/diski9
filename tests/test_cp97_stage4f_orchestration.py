# ruff: noqa: F811 - module fixtures re-exported from the capacity tests
"""CP9.7 Stage 4F (C1), offline: the turn shape of a hypothetical comparison.

Live S5 (Brighton for AmaZulu): both turns used all four model calls on portfolio reads
and store-wide fixture lookups - overview, submission detail, a "team not found" lookup and
a "several fixtures" lookup - so ``portfolio_what_if`` was never dispatched. Reproduced here
through the real turn engine and registry; then the corrected path (the comparison named by
teams, found in the compared edition) completes in two calls. Also pinned: identical
read-only calls in one turn are answered once, and a failed lookup records its team words
for diagnosis (nothing else of any tool call is recorded)."""

from __future__ import annotations

import logging

import pytest

from diski9.lucy import assistant as A
from diski9.lucy import engine as eng
from diski9.lucy import registry as R
from diski9.owner_tools import what_if as wi
from diski9.owner_tools.tools import _fixtures_named

from .test_cp97_stage4a_turn_capacity import (  # noqa: F401 - module fixtures
    Provider,
    _Tools,
    snapshot,
    store,
    turn,
    world,
)


@pytest.fixture(autouse=True)
def _info(caplog):
    caplog.set_level(logging.INFO, logger="diski9.lucy.engine")


def lookup(q):
    return ("resolve_fixture", {"query": q})


def what_if_named(replaced, alt, market="1X2", outcome="HOME"):
    return ("portfolio_what_if", {
        "round_code": None, "portfolio": "submission", "basis": "market",
        "replaced_1": replaced, "fixture_id_1": alt, "market_1": market,
        "outcome_1": outcome, "replaced_2": None, "fixture_id_2": None, "market_2": None,
        "outcome_2": None, "snapshot_fingerprint": None})  # fmt: skip


class _NamedTools(_Tools):
    """The offline world's comparison, reached by names as the corrected tool is (the
    name resolution itself is exercised on PostgreSQL with the real tool)."""

    seen: list

    def portfolio_what_if(self, round_code, **kw):
        self.seen.append(kw["replacements"])
        cur, alt = self.st["chosen"][1], wi_alt(self.st)
        return super().portfolio_what_if(
            round_code,
            **{
                **kw,
                "portfolio_kind": "draft",
                "replacements": [
                    (
                        f"{cur.fixture_id}|{cur.market}|{cur.outcome}",
                        int(alt.fixture_id),
                        str(alt.market),
                        str(alt.outcome),
                    )
                ],
            },
        )


def wi_alt(st):
    from diski9.research_eval import portfolio_what_if as h

    return h.alternative(st, 1)


def _turn(store, world, provider, tools_cls=_Tools, question="Swap Amazulu for Brighton"):
    from . import test_cp97_stage4a_turn_capacity as cap

    orig = cap._Tools
    cap._Tools = tools_cls
    try:
        return cap.turn(store, world, provider, question=question)
    finally:
        cap._Tools = orig


def _tools_logged(caplog) -> list:
    """The turn's tool list as the engine logs it (name:outcome:size[:q=...])."""
    import json

    for rec in reversed(caplog.records):
        msg = rec.getMessage()
        if msg.startswith("lucy turn "):
            return json.loads(msg[msg.index("{") :])["tools"]
    raise AssertionError("no turn log")


# ------------------------------------------------------------------ S5 reproduction
def test_s5_brighton_shape_never_reaches_the_comparison(store, world, caplog):
    """The logged S5 turn: overview, a failed lookup, submission detail plus a lookup;
    the fourth call is reply-only, so the comparison is never dispatched."""
    p = Provider([snapshot()], [lookup("Amazulu v Kruger United")],
                 [snapshot("submission_detail"), lookup("Brighton v Ipswich")],
                 "I found the fixture but did not complete the what-if.")  # fmt: skip
    res, _ = turn(store, world, p, question="Yes Brighton to beat Ipswich on 20 December")
    T = _tools_logged(caplog)
    assert res.status == "completed" and res.model_calls == eng.MAX_MODEL_CALLS
    assert not any(t.startswith("portfolio_what_if") for t in T)


# ------------------------------------------------------------------ corrected path
def test_comparison_by_names_completes_in_two_calls(store, world, caplog):
    _NamedTools.seen = []
    p = Provider([what_if_named("Amazulu", "Brighton v Ipswich")], "Compared.")
    res, _ = _turn(store, world, p, _NamedTools)
    T = _tools_logged(caplog)
    assert res.status == "completed" and res.model_calls == 2
    assert T[0].startswith("portfolio_what_if:ok")
    # the registry passes the owner's names through unchanged to the tool
    assert _NamedTools.seen == [[("Amazulu", "Brighton v Ipswich", "1X2", "HOME")]]


def test_clarification_then_comparison_each_turn_stays_small(store, world, caplog):
    """Turn 2 of the clarification scenario needs no portfolio read or lookup either."""
    _NamedTools.seen = []
    p = Provider([what_if_named("Amazulu", "Brighton v Ipswich")], "Compared.")
    res, _ = _turn(store, world, p, _NamedTools,
                   question="Yes, Brighton to beat Ipswich on 20 December")  # fmt: skip
    T = _tools_logged(caplog)
    assert res.model_calls == 2 and len(T) == 1


def test_identical_read_only_calls_in_a_turn_run_once(store, world, caplog):
    p = Provider([snapshot(), snapshot()], "Read once.")
    res, _ = turn(store, world, p)
    T = _tools_logged(caplog)
    assert T[0].startswith("portfolio_snapshot:ok")
    assert T[1].startswith("portfolio_snapshot:reused")
    assert res.model_calls == 2


def test_failed_lookup_records_only_its_team_words(store, world):
    p = Provider([lookup("Amazulu v Kruger-United!")], "Not found.")

    res, _ = turn(store, world, p)
    hint = eng._lookup_hint("resolve_fixture", "team_not_found",
                            {"query": "Amazulu v Kruger-United! <script>"})  # fmt: skip
    assert hint == ":q=amazulu v kruger united script"
    assert eng._lookup_hint("resolve_fixture", "ok", {"query": "x"}) == ""
    assert eng._lookup_hint("portfolio_snapshot", "refused", {"query": "x"}) == ""
    assert res.status == "completed"


def test_stateful_tools_are_never_reused():
    for name in (
        "draft_challenge",
        "propose_your_view",
        "explore_scenario",
        "fact_check",
        "portfolio_what_if",
    ):
        assert name not in eng.REUSABLE_TOOLS


# ------------------------------------------------------------------ name matching
class F:
    def __init__(self, fid, home, away):
        self.fixture_id, self.home, self.away, self.kickoff = fid, home, away, None


FX = [F(1, "AmaZulu", "Kruger United"), F(2, "Brighton", "Ipswich"),
      F(3, "Brighton", "Chelsea"), F(4, "Manchester City", "Hull City"),
      F(5, "Bournemouth", "Coventry")]  # fmt: skip


def _ids(text):
    return [f.fixture_id for f in _fixtures_named(text, FX)]


def test_owner_phrasings_match_one_edition_match():
    assert _ids("Amazulu") == [1]
    assert _ids("AmaZulu to win") == [1]
    assert _ids("Amazulu v Kruger United") == [1]
    assert _ids("Brighton to beat Ipswich") == [2]
    assert _ids("Ipswich v Brighton") == [2]
    assert _ids("brighton against ipswich") == [2]
    assert _ids("Man City") == [4]
    assert _ids("Bournemouth v Coventry City") == [5]


def test_ambiguous_or_unknown_names_are_not_guessed():
    assert _ids("Brighton") == [2, 3]  # several: the tool returns both as candidates
    assert _ids("City") == [4]  # both teams of one match carry "City": still one match
    assert _ids("Arsenal") == []
    assert _ids("to win") == []
    assert _ids("") == []


# ------------------------------------------------------------------ guidance and schema
def test_guidance_and_schema_say_call_the_comparison_directly():
    t = A.WHAT_IF_RULES
    assert "as the owner did (no snapshot or lookup first)" in t
    d = R.PORTFOLIO_WHAT_IF_DESCRIPTION
    assert "Call it directly" in d and "found in the compared edition only" in d
    schema = R._what_if_schema()
    assert "string" in schema["properties"]["fixture_id_1"]["type"]
    assert wi.MAX_CALLS_PER_TURN == 2
