"""CP9.7 current assessment, C1: owner-sourced Your View proposals on PostgreSQL.

The owner's own value, on their explicit request: a deterministic preview labelled
"Your own value — not Lucy's assessment", then Apply through the Your View save path
(optimistic version, the shared proposal consumed in the same transaction). No row in
Lucy's applications table. Single use, stale on a version change, invalid values refused.
Lucy-sourced proposals are unchanged (they still record an application).
"""

from __future__ import annotations

from diski9.app.lucy_proposal import OWNER_LABEL
from diski9.backend.services import your_view as yv
from tests import demo_store as D
from tests.backend.test_backend_cp97_s6c_card import _apps, _reassess, world  # noqa: F401


def _owner_card(svc, values, reply=None):
    if reply is None:
        reply = svc.sessions.history.bind(svc._owner()[0].user_id).latest_reply_seq(D.MAIN)
    card = svc.propose_your_view({"source": "owner", "areas": [], "side": None,
                                  "values": values}, D.MAIN, reply_seq=reply)  # fmt: skip
    return card, reply


def _ask(svc):
    svc.send(None, "Please put -0.30 for Brookvale's squad in my view.", bound=svc.binding())


def test_owner_value_preview_apply_without_an_application_row(world):  # noqa: F811
    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    _ask(svc)
    card, reply = _owner_card(svc, [{"area": "squad", "side": "home", "value": "-0.30"}])
    assert not card.get("refused"), card
    src = card["proposal"]["source"]
    assert (src["kind"], src["origin"], src["label"]) == ("owner", "owner", OWNER_LABEL)
    rows = card["proposal"]["rows"]
    assert [(r["key"], r["side"], r["after"]) for r in rows] == [("squad", "home", "-0.30")]
    assert yv.get_your_view(engine, p, ctx).version == world["v0"].version  # preview only
    out = svc.apply_your_view(D.MAIN, reply, bound=svc.binding())
    assert out["outcome"] == "applied", out
    saved = yv.get_your_view(engine, p, ctx)
    assert saved.version == world["v0"].version + 1
    assert saved.state["cats"]["squad"]["home"] == -0.30
    assert saved.state["cats"]["squad"]["away"] == 0.0  # only the slot named
    assert _apps(engine, uid) == []  # no row in Lucy's applications table
    again = svc.apply_your_view(D.MAIN, reply, bound=svc.binding())
    assert again["outcome"] == "repeated" and yv.get_your_view(engine, p, ctx).version == 2


def test_owner_value_changes_only_the_named_slot(world):  # noqa: F811
    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    st = yv.zero_state()
    st["cats"]["tactics"]["home"] = 0.05
    st["cats"]["squad"]["away"] = -0.10
    yv.save_your_view(engine, p, ctx, st, expected_version=1)  # saved in the Match Lab
    _ask(svc)
    card, reply = _owner_card(svc, "squad home -0.30")
    assert [(r["key"], r["side"]) for r in card["proposal"]["rows"]] == [("squad", "home")]
    assert svc.apply_your_view(D.MAIN, reply, bound=svc.binding())["outcome"] == "applied"
    cats = yv.get_your_view(engine, p, ctx).state["cats"]
    assert (cats["squad"]["home"], cats["squad"]["away"], cats["tactics"]["home"]) == (
        -0.30, -0.10, 0.05)  # fmt: skip
    assert _apps(engine, uid) == []


def test_owner_value_is_stale_after_a_version_change(world):  # noqa: F811
    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    _ask(svc)
    card, reply = _owner_card(svc, "fitness away 0.10")  # the tool's compact form
    st = yv.zero_state()
    st["cats"]["tactics"]["home"] = 0.05
    yv.save_your_view(engine, p, ctx, st, expected_version=1)  # the Match Lab, meanwhile
    out = svc.apply_your_view(D.MAIN, reply, bound=svc.binding())
    assert out["outcome"] == "stale", out
    assert yv.get_your_view(engine, p, ctx).state["cats"]["fitness"]["away"] == 0.0
    assert _apps(engine, uid) == []


def test_invalid_owner_values_are_refused_and_nothing_is_prepared(world):  # noqa: F811
    svc = world["svc"]
    _ask(svc)
    for bad in ([], "squad home", "squad sideways -0.30",
                [{"area": "squad", "side": "home", "value": "-0.33"}],
                [{"area": "squad", "side": "home", "value": "-9.00"}],
                [{"area": "squad", "side": "home", "value": "-0.30"},
                 {"area": "squad", "side": "home", "value": "-0.20"}]):  # fmt: skip
        card, _ = _owner_card(svc, bad)
        assert card["refused"] in ("no_values", "invalid_value"), (bad, card)
        assert card["token"] is None


def test_lucy_sourced_proposals_still_record_an_application(world, monkeypatch):  # noqa: F811
    """C1 changes nothing for Lucy's own sources: an accepted reassessment applied as
    "research" is still recorded (judgement source)."""
    svc, engine, uid = world["svc"], world["engine"], world["uid"]
    _reassess(svc)
    tok = [t for t, c, _, _ in
           [x for v in svc.cards_for(svc.open(), D.MAIN).values() for x in v]][0]  # fmt: skip
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agreed"
    reply = svc.sessions.history.bind(svc._owner()[0].user_id).latest_reply_seq(D.MAIN)
    card = svc.propose_your_view({"source": "research", "areas": ["squad"], "side": None,
                                  "values": None}, D.MAIN, reply_seq=reply)  # fmt: skip
    assert card["proposal"]["source"]["origin"] == "judgement"
    assert card["proposal"]["source"]["label"].startswith("Lucy's current assessment")
    assert svc.apply_your_view(D.MAIN, reply, bound=svc.binding())["outcome"] == "applied"
    [row] = _apps(engine, uid)
    assert row["source_kind"] == "judgement"


def test_original_research_over_an_accepted_assessment_needs_acknowledgement(world):  # noqa: F811
    """4B: asking explicitly for the original research while Lucy's current assessment
    includes accepted reassessments needs the explicit acknowledgement; it names the newer
    position, nothing is substituted, and the record keeps the acknowledgement."""
    from diski9.app.lucy_your_view_ui import ACCEPTED_ACK, _ack_text

    svc, engine, uid, p, ctx = (world[k] for k in ("svc", "engine", "uid", "p", "ctx"))
    _reassess(svc)
    tok = [t for t, c, _, _ in
           [x for v in svc.cards_for(svc.open(), D.MAIN).values() for x in v]][0]  # fmt: skip
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agreed"
    reply = svc.sessions.history.bind(svc._owner()[0].user_id).latest_reply_seq(D.MAIN)
    args = {"source": "original", "areas": ["squad"], "side": None, "values": None}
    card = svc.propose_your_view(args, D.MAIN, reply_seq=reply)
    src = card["proposal"]["source"]
    assert (src["origin"], src["newer"]) == ("original", None) and src["accepted"]
    assert card["proposal"]["needs"]["superseded_original"]
    assert _ack_text(card, "superseded_original") == ACCEPTED_ACK
    assert svc.apply_your_view(D.MAIN, reply, bound=svc.binding())["outcome"] == "acknowledge"
    assert _apps(engine, uid) == [] and yv.get_your_view(engine, p, ctx).version == 1
    svc.reselect_your_view(D.MAIN, reply, [("squad", "home")], {"superseded_original": True})
    assert svc.apply_your_view(D.MAIN, reply, bound=svc.binding())["outcome"] == "applied"
    [row] = _apps(engine, uid)
    assert row["source_kind"] == "research" and row["superseded_original_acknowledged"]
    assert yv.get_your_view(engine, p, ctx).state["cats"]["squad"]["home"] == -0.15  # original
    # without an accepted reassessment, "original" needs no acknowledgement (unchanged)
