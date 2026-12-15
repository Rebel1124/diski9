"""CP9.6 Stage 3 final refinements (owner review, 12 Dec 2026).

1. The paid reassessment input (C2b brief) of recovered research passes validated research
   only: excluded evidence never listed or cited, withdrawn sentences and markers gone,
   partly withdrawn reasoning flagged, valid context kept (also in areas without an
   adjustment), internal football context distinguished from research evidence. The
   sealed record, its hash and any non-recovered brief are unchanged.
2. The revision card: "Update Lucy's research?", team, area, before -> after.
3. Card state consistency: a card never shows a button that can no longer act.
"""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest

from diski9.app.data import ScreenerData
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy import cards, confirm
from diski9.match_research import sealing
from diski9.research_eval import c2b

from . import demo_store as D
from .test_c2a_reliability import _base, _cat, _ev, _v
from .test_cp96s3 import challenge, researched

MARK = "[Removed in recovery"


# ------------------------------------------------------------------ recovered runs
def _run_of(o):
    record = sealing.plain({
        "baseline": {"state": "A", "estimated_goals": {"home": "1.40", "away": "1.10"}},
        "excluded": o.excluded, "findings": o.findings, "proposal": o.proposal,
        "recovery": o.recovery,
    })  # fmt: skip
    return SimpleNamespace(record=record, id="r")


def _e1_case():
    """The E1 shape (report §25.12), through the real validator and recovery: Diski 9's
    own supplied standings summary, with no source (``invalid_evidence:missing_field``),
    cited by coverage and by one sentence in each of two areas without an adjustment and
    one area with; a second sentence restates its content without citing it."""
    raw, ctx, obs = _base()
    e1 = copy.deepcopy(_ev(raw, "e2"))
    e1.update(id="d1", sources=[], claim="Supplied Diski 9 input: home second on 27 "
              "points, away seventh on 22; home unbeaten in six league meetings.")  # fmt: skip
    raw["evidence"].append(e1)
    next(
        c
        for c in raw["structured_findings"]["coverage"]
        if c["factor"] == "expected_lineup" and c["side"] == "home"
    )["evidence_ids"] += ["d1"]
    _cat(raw, "context")["rationale"] = (
        "Home form already reflected (d1). Home are unbeaten in six league meetings, second "
        "versus seventh."
    )
    _cat(raw, "conditions")["rationale"] = (
        "Ordinary forecast conditions for the venue (w1). Home advantage is already included (d1)."
    )
    _cat(raw, "squad")["rationale"] += " The table gap is real (d1)."
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted" and o.recovery["status"] == "recovered", o.reasons
    assert o.recovery["excluded_evidence"] == ["d1"]
    return o


def _recovered_synthetic():
    from .test_cp96s2r import _recovered

    return _recovered()  # e3 published after the cut-off; a squad sentence withdrawn


@pytest.mark.parametrize("case", [_e1_case, _recovered_synthetic])
def test_reassessment_input_passes_validated_research_only(case):
    o = case()
    run = _run_of(o)
    sealed = copy.deepcopy(run.record)
    digest = sealing.digest(run.record)
    gone = set(o.recovery["excluded_evidence"])
    b = c2b.research_brief(run)
    text = json.dumps(b)
    assert MARK not in text and "[Recover" not in text  # technical markers removed
    assert not gone & {e["id"] for e in b["evidence"]}  # excluded evidence never listed
    assert not gone & {i for e in b["effects"] for i in e["evidence_ids"]}  # nor cited
    for i in gone:  # no withdrawn sentence (each named the excluded id) survives
        assert f"({i})" not in text and f"{i}:" not in text
    assert b["input"] == c2b.VALIDATED_INPUT and "internal football context" in b["validation"]
    assert "not re-verified" in b["validation"]  # partly withdrawn reasoning: limits stated
    flagged = {c["key"] for c in b["categories"] if c.get("partly_withdrawn")}
    assert flagged and flagged <= {c["key"] for c in b["categories"]}
    assert run.record == sealed and sealing.digest(run.record) == digest  # sealed unchanged


def test_e1_case_keeps_valid_context_and_the_active_adjustment():
    o = _e1_case()
    b = c2b.research_brief(_run_of(o))
    cats = {c["key"]: c for c in b["categories"]}
    # areas without an adjustment keep their valid reasoning (the owner may challenge a
    # decision not to adjust), flagged where a sentence was withdrawn
    assert cats["conditions"]["rationale"] == "Ordinary forecast conditions for the venue (w1)."
    assert cats["conditions"]["partly_withdrawn"] and cats["context"]["partly_withdrawn"]
    # the uncited restatement survives and is flagged, not claimed detected (limitation)
    assert "second versus seventh" in cats["context"]["rationale"]
    assert "Home striker out (e1)" in cats["squad"]["rationale"]
    assert cats["squad"]["partly_withdrawn"]
    assert "fitness" not in {k for k, c in cats.items() if c.get("partly_withdrawn")}
    # the active adjustments and their evidence are intact
    assert {(e["side"], e["value"]) for e in b["effects"]} >= {("home", "-0.15")}
    assert {"e1", "w1"} <= {e["id"] for e in b["evidence"]}


def test_non_recovered_research_brief_is_unchanged():
    from .test_c2b_harness import _run

    run, _ = _run()
    b = c2b.research_brief(run)
    assert "input" not in b and "validation" not in b  # the accepted C2b brief, as before
    assert all("partly_withdrawn" not in c for c in b["categories"])
    assert c2b.HARNESS_VERSION == "c2b.harness/10"  # R2, then CP9.7 Stage 2a (brief unchanged)


def test_recovered_request_is_deterministic_and_carries_the_validated_brief():
    from diski9.match_research import scenario

    from .test_c2b_harness import _run

    run, problems = _run()
    o = _e1_case()
    rec = _run_of(o).record
    run.record.update(proposal=rec["proposal"], findings=rec["findings"],
                      recovery=rec["recovery"], excluded=rec["excluded"])  # fmt: skip
    arg = {"id": "A1", "elements": [{"id": "A1.e1", "text": "x", "kind": "assumption"}]}
    thread = scenario.open_thread(run, problems, thread_id="00000000-0000-0000-0000-0000000000a1")
    a = c2b.build_request(run, thread, arg, "S1")
    assert a == c2b.build_request(run, thread, arg, "S1")
    payload = json.loads(a["input"])
    assert payload["sealed_research"]["input"] == c2b.VALIDATED_INPUT
    assert "d1" not in {e["id"] for e in payload["sealed_research"]["evidence"]}
    assert MARK not in a["input"] and a["instructions"] == c2b.INSTRUCTIONS


# ------------------------------------------------------------------ revision card
def test_revision_card_names_the_team_area_and_change():
    words = cards.describe(
        {"act": "decide", "dec": "approved", "rev": 1},
        home="Brookvale", away="Ashford", view=None,
        changes=[{"category": "squad", "side": "home", "before": "-0.15", "after": "-0.20"}],
    )  # fmt: skip
    # S6C single card: the revision variant of "Accept Lucy's reassessment?"
    assert words["title"] == "Accept Lucy's reassessment?" and words["kind"] == "revision"
    assert words["changes"] == [("Brookvale — Squad & Availability", "−0.15 → −0.20 xG")]
    assert words["go"] == "Accept reassessment" and words["no"] == "Not now"
    assert words["cost"].startswith("Free. Accepting saves this as an approved revision")
    assert "original sealed research stays available" in words["cost"]
    assert "Your View is not changed" in words["cost"]
    plain = cards.describe({"act": "decide", "dec": "approved", "rev": 1}, home="H",
                           away="A", view=None)  # fmt: skip
    assert plain["changes"] == []  # heading only if unknown


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_s3r") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def _cards(svc):
    return [x for v in svc.cards_for(svc.open(), D.MAIN).values() for x in v]


def _assessed(store):
    svc = researched(store)
    challenge(svc)  # R5: started automatically by the concrete request
    return svc


def test_demo_revision_card_shows_the_real_change(env):
    svc = _assessed(env[1])
    (dec,) = [w for _, c, w, _ in _cards(svc) if c["act"] == "decide"]  # exactly one
    assert dec["title"] == "Accept Lucy's reassessment?"
    ((where, figures),) = dec["changes"]  # the assessment's own before / suggestion / now
    assert where == "Brookvale — Squad & Availability"
    assert figures.startswith("Before −0.15 xG") and figures.endswith("Lucy now −0.20 xG")


@pytest.mark.parametrize("first", ["agree", "approved", "declined"])
def test_every_card_shown_actionable_can_act_and_no_other(env, first):
    """After one action, every other card's displayed state matches what confirming it
    would do: actionable cards act; cards shown as done or out of date do nothing."""
    svc = _assessed(env[1])
    # S6C: the conversation offers the single Accept card; agreement and decline come
    # from the Research panel (the same confirmation path)
    toks = {("decide", c["dec"]): t for t, c, _, _ in _cards(svc) if c["act"] == "decide"}
    panel = svc.panel_tokens(D.MAIN)
    toks[("agree", None)] = panel["agree"]
    toks[("decide", "declined")] = panel["decide"][1]["declined"]
    key = ("agree", None) if first == "agree" else ("decide", first)
    out = svc.confirm_card(toks[key], bound=svc.binding())["outcome"]
    assert out in ("agreed", "approved", "declined")
    acting = {"agreed", "approved", "declined", "challenge_started", "retry_started"}
    for t in [t for t, _, _, _ in _cards(svc)]:
        c, state = next((c, s) for x, c, _, s in _cards(svc) if x == t)  # as displayed now
        if t == toks[key]:
            assert state in ("agreed", "approved", "declined")
            continue
        fresh = svc.confirm_card(t, bound=svc.binding())["outcome"]
        if state is None:
            assert fresh in acting, (c["act"], fresh)
        else:
            assert fresh not in acting, (c["act"], state, fresh)
    if first == "agree":  # agreement and a revision decision stay independent
        assert svc.research_view(D.MAIN)["revisions"][0]["decision"] is not None


def test_a_newer_reply_shows_older_cards_as_out_of_date(env):
    svc = _assessed(env[1])
    svc.send(None, "Thanks, Lucy. What about the weather?", bound=svc.binding())
    shown = {c["act"]: s for _, c, _, s in _cards(svc)}
    # no challenge card exists (R5); every follow-up card is now out of date
    assert "challenge" not in shown and set(shown.values()) == {"stale"}
    for t, _, _, _ in _cards(svc):  # confirmation refuses exactly what is shown stale
        assert svc.confirm_card(t, bound=svc.binding())["outcome"] == "stale"


def test_current_state_mirrors_the_authority_without_writing():
    view = {"revisions": [{"seq": 1, "decision": "approved"}],
            "discussion": {"status": "active", "thread_id": "t", "last_hash": "h2",
                           "snapshot_hash": "s", "agreed_current": False,
                           "awaiting_assessment": None}}  # fmt: skip
    assert cards.current_state({"act": "decide", "rev": 1, "seq": 3}, view, 3) == "approved"
    assert cards.current_state({"act": "decide", "rev": 1, "seq": 2}, view, 3) == "stale"
    assert cards.current_state({"act": "agree", "seq": 3, "parent": "h1", "snap": "s"},
                               view, 3) == "stale"  # fmt: skip
    assert cards.current_state({"act": "agree", "seq": 3, "parent": "h2", "snap": "s"},
                               view, 3) is None  # fmt: skip
    assert cards.current_state({"act": "retry", "seq": 3, "arg": "A1"}, view, 3) == "answered"
    assert confirm.TTL_S == 600  # the confirmation infrastructure is unchanged
