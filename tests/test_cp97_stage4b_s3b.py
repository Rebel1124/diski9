"""CP9.7 Stage 4B C2-C4 (owner, 14 Dec 2026), offline.

C2: Lucy's Your View tool refuses the same discussion states the app's final check
refuses, and its success is only ever "requested" - never "a preview is ready" or "press
Apply". C3: Lucy's portfolio guidance (automatic saving, demonstration picks never saved,
confirmation is separate, synthetic disclosure only from round provenance). C4 and the
demonstration finding: unmistakable development and demonstration labels."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from diski9.app.challenge import components as c
from diski9.backend.services import rounds as svc
from diski9.lucy import assistant
from diski9.lucy import view_proposal as yvt

SETTLED = {"status": "active", "awaiting_assessment": None, "conditional": [],
           "open_conditions": [], "finals": {"home": 1.92, "away": 1.07}}  # fmt: skip


def _collector(discussion):
    view = {"available": True, "state": "A", "discussion": discussion}
    return yvt.YourViewCollector(lambda fid: view)


# ------------------------------------------------------------------ C2
def test_a_waiting_discussion_is_refused_before_any_card_is_requested():
    c_ = _collector({**SETTLED, "awaiting_assessment": {"argument_id": "A3"}})
    out = c_(1, {"source": "discussed", "areas": [], "side": None})
    assert out == {"status": "refused", "reason": "discussion_waiting",
                   "message": yvt.WORDS["discussion_waiting"]}  # fmt: skip
    assert c_.args is None  # nothing is handed to the app


def test_conditional_and_out_of_date_discussions_are_refused():
    for d, reason in (({**SETTLED, "conditional": [{"conditions": ["c1"]}]},
                       "discussion_conditional"),
                      ({**SETTLED, "open_conditions": [{"id": "c1"}]}, "discussion_conditional"),
                      ({**SETTLED, "status": "anchor_superseded"}, "discussion_out_of_date"),
                      ({**SETTLED, "finals": None}, "no_discussion"),
                      (None, "no_discussion")):  # fmt: skip
        out = _collector(d)(1, {"source": "discussed", "areas": [], "side": None})
        assert out["status"] == "refused" and out["reason"] == reason, (d, out)


def test_a_settled_discussion_and_the_original_research_are_only_requested():
    for source, d in (("discussed", SETTLED),
                      ("research", {**SETTLED, "awaiting_assessment": {"argument_id": "A3"}}),
                      ("original", None)):  # fmt: skip
        c_ = _collector(d)
        out = c_(1, {"source": source, "areas": [], "side": None})
        assert out["status"] == "requested", (source, out)
        assert out["message"] == yvt.PREPARED_MESSAGE and c_.args["source"] == source


def test_the_three_states_are_never_confused_in_lucys_words():
    m = yvt.PREPARED_MESSAGE
    assert "Requested only" in m and "can't see which yet" in m
    assert "never say a preview is ready" in m and "never tell the owner to press Apply" in m
    assert "never say anything was saved" in m
    d = yvt.DESCRIPTION
    assert "'requested' means only that" in d and "tell the owner to press Apply" in d
    assert "Nothing is saved until the owner presses Apply" in d  # unchanged safeguard
    assert "prepared" not in m.lower()


def test_the_worker_check_mirrors_the_apps_final_check():
    """The same refusal reasons the app's judgement_source raises for these states."""
    import inspect

    from diski9.app import lucy_proposal

    src = inspect.getsource(lucy_proposal.judgement_source)
    for reason in ("discussion_waiting", "discussion_conditional", "discussion_out_of_date",
                   "no_discussion"):  # fmt: skip
        assert f'"{reason}"' in src
        assert reason in yvt.WORDS


# ------------------------------------------------------------------ C3
def test_portfolio_saving_rule_is_in_lucys_instructions():
    rule = assistant.PORTFOLIO_SAVING_RULE
    assert rule in assistant.LUCY.instructions
    assert "save automatically" in rule and "no Save Draft button exists" in rule
    assert "demonstration picks are never saved" in rule
    assert "confirming is the owner's separate step" in rule
    assert "name the round you read" in rule


def test_synthetic_disclosure_is_driven_by_round_provenance():
    rule = assistant.DEVELOPMENT_ROUND_RULE
    assert "If portfolio_snapshot shows round.market_prices as synthetic" in rule


# ------------------------------------------------------------------ C4 and demonstration
SNAP = SimpleNamespace(is_demo=False, snapshot_at=datetime(2026, 12, 12, tzinfo=UTC))
DEMO = SimpleNamespace(is_demo=True, snapshot_at=datetime(2026, 11, 1, tzinfo=UTC))


def _text(node) -> str:
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    kids = getattr(node, "children", None)
    if isinstance(kids, list | tuple):
        return "".join(_text(k) for k in kids)
    return _text(kids)


def test_development_ribbon_only_for_development_rounds():
    dev = SimpleNamespace(is_development=True)
    real = SimpleNamespace(is_development=False)
    text = _text(c.development_ribbon(SNAP, dev))
    assert "Development round: synthetic odds, evaluation only." in text
    assert "not real market information" in text
    assert c.development_ribbon(SNAP, real) is None
    assert c.development_ribbon(SNAP, None) is None
    assert c.development_ribbon(DEMO, dev) is None


def test_demonstration_ribbon_says_picks_are_never_saved():
    text = _text(c.demo_ribbon(DEMO))
    assert "Demonstration round." in text and "Practice only." in text
    assert "never saved to your account" in text and "not a challenge entry" in text
    assert c.demo_ribbon(SNAP) is None


def test_my_challenge_labels_an_unavailable_development_round():
    from diski9.app.challenge import pages
    from diski9.challenge.roundsheet import RoundAvailability, RoundStatus

    snap = SimpleNamespace(round_id="dev-w51-synthetic-odds", is_demo=False)
    avail = RoundAvailability(RoundStatus.INSUFFICIENT, "Not enough", "x", None)
    facts = dict(pages.round_facts({}, snap, avail, [], None, "Unavailable", str,
                                   SimpleNamespace(is_development=True)))  # fmt: skip
    assert facts["Round"].startswith("Development · synthetic odds, evaluation only · ")
    plain = dict(pages.round_facts({}, snap, avail, [], None, "Unavailable", str,
                                   SimpleNamespace(is_development=False)))  # fmt: skip
    assert plain["Round"] == "dev-w51-synthetic-odds"


# ------------------------------------------------------------------ C1 (pure part)
def _rep(leagues=2, fixtures=True, feasible=True, league_ok=False):
    return SimpleNamespace(eligible_leagues=leagues,
                           checks={"min_eligible_fixtures": fixtures,
                                   "min_eligible_leagues": league_ok,
                                   "portfolio_feasible": feasible})  # fmt: skip


def test_waiver_applies_only_to_the_league_count_down_to_two():
    assert svc.waives_league_minimum(_rep()) is True
    assert svc.waives_league_minimum(_rep(leagues=1)) is False
    assert svc.waives_league_minimum(_rep(fixtures=False)) is False
    assert svc.waives_league_minimum(_rep(feasible=False)) is False
    assert svc.waives_league_minimum(_rep(league_ok=True)) is False
    assert svc.waives_league_minimum(None) is False
