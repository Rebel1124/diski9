"""CP9.7 Stage 2c: Lucy's Your View proposals - offline checks.

The pure proposal core (sources, compatibility, replacement, preview, binding), the
signed approval, the read-only tool, the service wiring and the card. Persistence,
locking and concurrency run on real PostgreSQL in
``tests/backend/test_backend_cp97_your_view_apply.py``.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from diski9.app import lab, lucy_your_view, lucy_your_view_ui
from diski9.app import lucy_proposal as yp
from diski9.app.app import ASSETS
from diski9.app.data import ScreenerData
from diski9.app.lucy_proposal_desk import OUTCOMES, ProposalBook, YourViewDesk
from diski9.backend.services import your_view as yv
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.football_tools.analytics import fair_odds
from diski9.lucy import confirm
from diski9.lucy import view_proposal as yvt
from diski9.lucy.demo import demo_owner
from diski9.lucy.registry import build_registry
from diski9.screener import goal_model as gm

from . import demo_store as D
from .test_app import _text
from .test_cp96s3 import researched

FID = 4242
KEYS = ("context", "squad", "fitness", "tactics", "conditions")


def values(**kw) -> dict:
    out = {k: {"home": Decimal("0.00"), "away": Decimal("0.00")} for k in KEYS}
    for name, v in kw.items():
        k, s = name.rsplit("_", 1)
        out[k][s] = Decimal(v)
    return out


def source(vals=None, **kw) -> yp.Source:
    return yp.Source(kw.get("kind", "research"), kw.get("origin", "original"), "run-1",
                     kw.get("seq"), None, "h" * 64, vals or values(fitness_home="-0.15"),
                     newer_revision=kw.get("newer"))  # fmt: skip


def live(stamp=f"1.1|{FID}|1.55|1.15", state="A", ph="p" * 16, compare=None) -> yp.LiveBaseline:
    return yp.LiveBaseline(FID, state, stamp, {"home": Decimal("1.55"), "away": Decimal("1.15")},
                           gm.markets(1.55, 1.15), params_hash=ph, compare=compare)  # fmt: skip


def state(**kw) -> dict:
    s = yv.zero_state()
    for name, v in kw.items():
        if name.startswith("manual_"):
            s["manual"][name[7:]] = v
        elif name.startswith("context_"):
            s["context"][name[8:]] = v
        else:
            k, side = name.rsplit("_", 1)
            s["cats"][k][side] = v
    return s


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_2c") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


# ---------------------------------------------------------------- replacement
def test_replacement_never_accumulates_and_keeps_everything_else():
    cur = state(fitness_home=-0.05, tactics_away=0.12, manual_home=0.03, context_away=0.10)
    p = yp.build(source(values(fitness_home="-0.15")), live(), cur, 3)
    (row,) = p.rows
    assert (row["before"], row["after"], row["change"]) == (Decimal("-0.05"), Decimal("-0.15"),
                                                             Decimal("-0.10"))  # fmt: skip
    assert p.target["cats"]["fitness"]["home"] == -0.15  # never -0.20
    assert p.target["cats"]["tactics"]["away"] == 0.12  # off-grid, untouched, exact
    assert p.target["manual"] == cur["manual"] and p.target["context"] == cur["context"]
    shown = {(u["area"], u["side"]) for u in p.untouched}
    assert shown == {("Tactics & Management", "away"), ("Match Context", "away"),
                     ("Your own adjustment (Section D)", "home")}  # fmt: skip


def test_zero_source_values_never_clear_unless_named():
    cur = state(squad_home=0.20)
    p = yp.build(source(values(fitness_home="-0.15")), live(), cur, 1)
    assert [(r["key"], r["side"]) for r in p.rows] == [("fitness", "home")]
    assert p.target["cats"]["squad"]["home"] == 0.20
    named = yp.build(source(values(fitness_home="-0.15")), live(), cur, 1, areas=["squad"])
    # +0.20 -> 0.00 is a genuine replacement; the away side (0.00 -> 0.00) is not offered
    assert [(r["key"], r["side"], r["after"]) for r in named.rows] == [
        ("squad", "home", Decimal("0.00"))]  # fmt: skip
    assert named.target["cats"]["squad"]["home"] == 0.0


def test_only_genuine_changes_are_offered_and_unchanged_values_are_disclosed():
    # P9-CP97-2C-REFINE 1.3: compared on authoritative values, not their display
    cur = state(squad_home=0.10, fitness_home=-0.05, squad_away=0.10, tactics_away=0.12)
    src = source(values(squad_home="0.10", fitness_home="-0.15", tactics_away="0.10"))
    p = yp.build(src, live(), cur, 3, areas=["squad", "fitness", "tactics"])
    offered = {(r["key"], r["side"]): (r["before"], r["after"]) for r in p.rows}
    assert offered == {
        ("squad", "away"): (Decimal("0.10"), Decimal("0.00")),  # +0.10 -> 0.00: kept
        ("fitness", "home"): (Decimal("-0.05"), Decimal("-0.15")),  # -0.05 -> -0.15: kept
        ("tactics", "away"): (Decimal("0.12"), Decimal("0.10")),  # off-grid saved value
    }  # +0.10 -> +0.10 and every 0.00 -> 0.00 are omitted
    assert all(r["change"] != 0 for r in p.rows)
    shown = {(u["area"], u["side"], u["value"]) for u in p.untouched}
    assert ("Squad & Availability", "home", Decimal("0.10")) in shown  # unchanged, disclosed
    assert not p.noop
    assert p.target["cats"]["squad"]["home"] == 0.10  # stays exactly
    assert p.target["cats"]["fitness"]["home"] == -0.15 and p.target["cats"]["squad"]["away"] == 0.0
    # selecting one row keeps the preview on exactly that replacement
    one = yp.build(src, live(), cur, 3, areas=["squad", "fitness", "tactics"],
                   selected=[("fitness", "home")])  # fmt: skip
    assert (
        one.target["cats"]["squad"]["away"] == 0.10
        and one.target["cats"]["fitness"]["home"] == -0.15
    )
    assert one.binding()["slots"] == [["fitness", "home", "-0.15"]]


def test_an_all_unchanged_proposal_is_a_no_op_with_nothing_to_approve():
    cur = state(fitness_home=-0.15, squad_away=0.10)
    p = yp.build(source(values(fitness_home="-0.15", squad_away="0.10")), live(), cur, 2)
    assert p.rows == [] and p.noop
    assert p.target == yv.clean_state(cur)
    shown = {(u["area"], u["side"]) for u in p.untouched}
    assert shown == {("Fitness & Scheduling", "home"), ("Squad & Availability", "away")}


def test_selection_side_and_no_op():
    src = source(values(fitness_home="-0.15", squad_away="0.10"))
    p = yp.build(src, live(), None, 0, selected=[("squad", "away")])
    assert [r["selected"] for r in p.rows] == [True, False]  # squad first in key order
    assert p.target["cats"]["fitness"]["home"] == 0.0
    only_home = yp.build(src, live(), None, 0, side="home")
    assert [(r["key"], r["side"]) for r in only_home.rows] == [("fitness", "home")]
    same = yp.build(src, live(), state(fitness_home=-0.15, squad_away=0.10), 2)
    assert same.noop


@pytest.mark.parametrize(("vals", "code"), [
    (values(fitness_home="-0.075"), "invalid_value"),  # off the 0.05 grid: never rounded
    (values(context_home="1.05"), "invalid_value"),  # beyond the category limit
    (values(squad_away="-2.00", fitness_away="-0.50", tactics_away="-0.50"), "out_of_range"),
])  # fmt: skip
def test_invalid_values_are_refused_never_clipped(vals, code):
    with pytest.raises(yp.Refused) as e:
        yp.build(source(vals), live(), None, 0)
    assert e.value.code == code and "can't be applied" in e.value.message


def test_exceptional_aggregate_is_strictly_above_one_and_excludes_section_d():
    lv = live()
    at = yp.build(source(values(squad_home="0.60", fitness_home="0.40")), lv, None, 0)
    assert at.exceptional == [] and not at.needs["exceptional"]
    above = yp.build(source(values(squad_home="0.60", fitness_home="0.45")), lv, None, 0)
    assert above.exceptional == ["home"] and above.missing_acks == ["exceptional"]
    manual = yp.build(source(values(squad_home="0.60", fitness_home="0.40")), lv,
                      state(manual_home=0.50), 1)  # fmt: skip
    assert manual.exceptional == []  # Section D is outside the policy
    acked = yp.build(source(values(squad_home="0.60", fitness_home="0.45")), lv, None, 0,
                     acks={"exceptional": True})  # fmt: skip
    assert acked.missing_acks == []


# -------------------------------------------------------------------- preview
def test_preview_matches_the_match_lab_for_the_resulting_view(env):
    data, _ = env
    lb = lucy_your_view.live_baseline(None, data, D.MAIN)
    assert lb is not None and lb.state == "A" and lb.params_hash
    lc = lucy_your_view.lab_context.resolve(None, data, D.MAIN, "research")
    cur = state(tactics_away=0.12, manual_home=0.03)
    p = yp.build(source(values(fitness_home="-0.15", squad_away="0.10")), lb, cur, 1)
    b = lab.breakdown(lab.baseline_rounded(lc.r), p.target)
    assert {s: Decimal(p.goals["after"][s]) for s in ("home", "away")} == {
        s: Decimal(f"{b[s]['final']:.2f}") for s in ("home", "away")}  # fmt: skip
    ml = lab.adjusted_probabilities(lab.user_estimates(lc.r, p.target))
    assert p.markets["after"]["probabilities"] == ml  # the same Goal Model markets
    assert p.markets["after"]["fair_odds"] == {k: fair_odds(v) for k, v in ml.items()}
    assert set(ml) >= {"home", "draw", "away", "btts_yes", "btts_no", "over", "under"}
    assert lb.stamp == lab_context_stamp(lc)


def lab_context_stamp(lc):
    return lucy_your_view.lab_context.service_context(lc).model_context


def test_preview_hash_binds_the_saved_view_not_the_market():
    src = source(values(fitness_home="-0.15", squad_away="0.10"))
    a = yp.build(src, live(compare=lambda p: [{"key": "home", "ev": 0.1}]), None, 0)
    b = yp.build(src, live(compare=lambda p: [{"key": "home", "ev": -0.2}]), None, 0)
    assert a.preview_hash == b.preview_hash  # T-1: market figures are "as of", not bound
    c = yp.build(src, live(), None, 0, selected=[("fitness", "home")])
    assert c.preview_hash != a.preview_hash and c.binding()["slots"] == [["fitness", "home",
                                                                          "-0.15"]]  # fmt: skip


def test_material_market_change_is_disclosed():
    was = {"after": [{"key": "home", "label": "Home win", "ev": 0.05, "ev_display": "+5.0%"}]}
    now = {"after": [{"key": "home", "label": "Home win", "ev": -0.02, "ev_display": "-2.0%"}]}
    assert yp.market_changes(was, now) == [
        "Home win: estimated EV is now -2.0% (it was +5.0% when you reviewed it)."
    ]
    assert yp.market_changes(was, was) == []


# -------------------------------------------------------------------- sources
def _run(vals=None, *, revisions=(), state="A", stamp=f"1.1|{FID}|1.55|1.15", mv="1.1",
         ph="p" * 16, actionable=True):  # fmt: skip
    return SimpleNamespace(
        id="run-1", sealed=True, actionable=actionable, record_hash="r" * 64,
        context=SimpleNamespace(baseline=SimpleNamespace(state=state, stamp=stamp,
                                                         model_version=mv, model_params_hash=ph)),
        revisions=list(revisions),
        outcome=SimpleNamespace(proposal=SimpleNamespace(values=lambda: vals or values())),
    )  # fmt: skip


def _rev(seq, decision, vals):
    return SimpleNamespace(seq=seq, decision=decision, revision_hash=str(seq) * 64,
                           proposal=SimpleNamespace(values=lambda: vals))  # fmt: skip


def test_research_sources_follow_the_revision_rules():
    orig = values(fitness_home="-0.15")
    run = _run(orig, revisions=[_rev(1, "declined", values(fitness_home="-0.30")),
                                _rev(2, None, values(fitness_home="-0.40"))])  # fmt: skip
    s = yp.research_source("research", run, [])
    assert (s.origin, s.values["fitness"]["home"]) == ("original", Decimal("-0.15"))
    run.revisions.append(_rev(3, "approved", values(fitness_home="-0.20")))
    s = yp.research_source("research", run, [])
    assert (s.origin, s.seq, s.values["fitness"]["home"]) == ("revision", 3, Decimal("-0.20"))
    o = yp.research_source("original", run, [])
    assert (o.origin, o.newer_revision, o.values["fitness"]["home"]) == (
        "original",
        3,
        Decimal("-0.15"),
    )
    with pytest.raises(yp.Refused, match="not_verified"):
        yp.research_source("research", run, ["seal does not verify"])
    with pytest.raises(yp.Refused, match="no_research"):
        yp.research_source("research", _run(actionable=False), [])
    with pytest.raises(yp.Refused, match="words_only"):
        yp.research_source("research", _run(state="C"), [])


def _thread(**kw):
    snap = {
        "snapshot_hash": "s2",
        "values": {k: {"home": "0.00", "away": "0.00"} for k in KEYS},
        "conditional": False,
        "condition_scenarios": [],
        "pending_reassessment": [],
    }
    snap["values"]["squad"]["home"] = "-0.10"
    snap.update(kw.pop("snap", {}))
    t = {"thread_id": "t1", "status": "active", "anchor": {"kind": "original", "seq": None},
         "rounds": [{"kind": "argument", "snapshot_hash": None},
                    {"kind": "assessment", "snapshot_hash": "s2"}],
         "current_snapshot": snap}  # fmt: skip
    t.update(kw)
    return t


@pytest.mark.parametrize(("kw", "running", "code"), [
    ({"status": "anchor_superseded"}, False, "discussion_superseded"),
    ({"status": "out_of_date"}, False, "discussion_out_of_date"),
    ({}, True, "discussion_running"),
    ({"rounds": [{"kind": "assessment", "snapshot_hash": "s2"},
                 {"kind": "argument", "snapshot_hash": None}]}, False, "discussion_waiting"),
    ({"rounds": [{"kind": "assessment", "snapshot_hash": "s1"},
                 {"kind": "agreement", "snapshot_hash": None}]}, False, "discussion_not_lucy"),
    ({"snap": {"conditional": True}}, False, "discussion_conditional"),
    ({"snap": {"pending_reassessment": [{"id": "C1"}]}}, False, "discussion_pending"),
])  # fmt: skip
def test_discussed_view_must_be_current_unconditional_and_endorsed(kw, running, code):
    with pytest.raises(yp.Refused) as e:
        yp.judgement_source(_run(), [], _thread(**kw), running=running)
    assert e.value.code == code


def test_an_endorsed_discussed_view_is_a_source():
    s = yp.judgement_source(_run(), [], _thread(), running=False)
    assert (s.origin, s.hash, s.values["squad"]["home"]) == ("judgement", "s2", Decimal("-0.10"))
    with pytest.raises(yp.Refused, match="no_discussion"):
        yp.judgement_source(_run(), [], None, running=False)


def test_state_b_compatibility_follows_the_fit_identity_only():
    stamp = f"mi1:abcdef123456|{FID}|1.55|1.15"
    run = _run(state="B", stamp=stamp, mv=None, ph=None)
    # reference odds or an unrelated market moved: the fit identity (stamp) is unchanged
    yp.check_baseline(run, live(stamp=stamp, state="B", ph=None,
                                compare=lambda p: [{"key": "over", "ev": 0.3}]))  # fmt: skip
    with pytest.raises(yp.Refused, match="market_moved"):
        yp.check_baseline(run, live(stamp=f"mi1:000000000000|{FID}|1.55|1.15", state="B"))
    with pytest.raises(yp.Refused, match="no_live_baseline"):
        yp.check_baseline(run, None)


# ------------------------------------------------------------- the approval token
def test_only_a_your_view_approval_or_acceptance_carries_a_binding_and_others_are_unchanged():
    tok = confirm.mint(act="agree", user_id="u", fixture_id=1, reply_seq=1, run_id="r")
    assert "x" not in confirm.verify(tok, user_id="u")
    with pytest.raises(ValueError):
        confirm.mint(act="decide", user_id="u", fixture_id=1, reply_seq=1, run_id="r", bind={})
    # Option B: an acceptance binds the scope it shows (tested in test_cp97_current_assessment)
    yvt_ = confirm.mint(act="your_view", user_id="u", fixture_id=1, reply_seq=1, run_id="r",
                        bind={"pv": "x"})  # fmt: skip
    assert confirm.verify(yvt_, user_id="u")["x"] == {"pv": "x"}
    bare = confirm.mint(act="decide", user_id="u", fixture_id=1, reply_seq=1, run_id="r")
    body = confirm._unb64(bare.split(".")[0]).decode().replace('"act":"decide"',
                                                               '"act":"your_view"')  # fmt: skip
    with pytest.raises(confirm.TokenInvalid):  # re-signing is impossible without the key
        confirm.verify(confirm._b64(body.encode()) + "." + bare.split(".")[1], user_id="u")


# ------------------------------------------------------------- the Lucy tool
def test_the_tool_is_read_only_and_only_offered_with_numbers(env):
    _, store = env
    from diski9.lucy.context import resolve_context

    ctx = resolve_context(store, D.MAIN)
    seen = []
    reg = build_registry(
        store,
        ctx,
        research=lambda fid: None,
        your_view=lambda fid, a: seen.append(a) or {"status": "prepared"},
    )
    names = {t["name"] for t in reg.describe()}
    assert "propose_your_view" in names
    assert not {n for n in names if any(w in n for w in ("apply", "save", "write", "set_"))}
    assert "propose_your_view" not in {
        t["name"] for t in build_registry(store, ctx, research=lambda fid: None).describe()
    }
    assert "Nothing is saved until the owner presses Apply" in yvt.DESCRIPTION
    assert "a plain 'yes', is" in yvt.DESCRIPTION and "You never supply numbers" in yvt.DESCRIPTION


def test_the_collector_keeps_only_the_request_and_never_claims_a_save():
    view = {"available": True, "state": "A", "discussion": {"finals": None}}
    c = yvt.YourViewCollector(lambda fid: view)
    out = c(1, {"source": "discussed", "areas": [], "side": None})
    assert out["status"] == "refused" and c.args is None
    out = c(1, {"source": "research", "areas": ["fitness"], "side": None})
    assert out["status"] == "requested" and "Nothing is saved" in out["message"]  # 4B C2
    assert c.args == {"source": "research", "areas": ["fitness"], "side": None, "values": None}
    assert yvt.YourViewCollector(lambda fid: None)(1, {"source": "research"})["status"] == "refused"


# ------------------------------------------------------ service wiring and card
def _yv_service(env, *, available=False):
    data, store = env
    svc = researched(store)

    def reader(engine, p, ctx):
        return yv.YourView(ctx.fixture_id, yv.NONE, None, 0, None, None,
                           current_context=ctx.model_context)  # fmt: skip

    svc.your_view = YourViewDesk(
        None,
        lambda fid: lucy_your_view.live_baseline(None, data, fid),
        recorder=object() if available else None,
        view_reader=reader,
        book=_SharedForPresentation() if available else ProposalBook(),
    )
    return svc


class _SharedForPresentation(ProposalBook):
    """Card rendering only: claims to be shared so the Apply button shows. It is never
    passed to the transactional apply (that path is covered on PostgreSQL)."""

    shared = True


def test_a_proposal_card_from_the_demo_research_and_nothing_applies_without_2c_plus(env):
    svc = _yv_service(env)
    card = svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=1)  # fmt: skip
    assert card["refused"] is None and card["token"] and not card["available"]
    assert [(r["key"], r["side"], r["after"]) for r in card["proposal"]["rows"]] == [
        ("squad", "home", "-0.15")
    ]
    res = svc.apply_your_view(D.MAIN, 1, bound=svc.binding())
    assert res["outcome"] == "unavailable"
    # the Stage 3 confirmation path never accepts a Your View approval
    assert svc.confirm_card(card["token"], bound=svc.binding())["outcome"] == "invalid"
    text = _text(lucy_your_view_ui.card(svc.your_view_cards_for(svc.open(), D.MAIN)[1], "ws"))
    assert "Nothing is saved until you apply it." in text
    assert "Apply to Your View" not in text and lucy_your_view_ui.UNAVAILABLE_NOTE in text
    assert card["token"] not in str(lucy_your_view_ui.card(card, "ws"))
    for secret in ("h" * 16, card["nonce"], "preview", "hash"):
        assert secret not in text


def test_card_presentation_order_and_controls(env):
    svc = _yv_service(env, available=True)
    card = svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=2)  # fmt: skip
    text = _text(lucy_your_view_ui.card(card, "ws"))
    order = ["What Lucy proposes changing", "The effect", "Apply to Your View"]
    assert [text.index(x) for x in order] == sorted(text.index(x) for x in order)
    assert "replace the value in Your View; they are never added" in text
    # dismissing retires the proposal; the card shows that nothing was saved
    svc.dismiss_your_view(D.MAIN, 2)
    card = svc.your_view_cards_for(svc.open(), D.MAIN)[2]
    assert card["outcome"]["outcome"] == "cancelled"
    assert not svc.your_view.book.is_current(demo_owner(D.NOW).user_id, D.MAIN, card["nonce"])
    assert "Nothing was saved." in _text(lucy_your_view_ui.card(card, "ws"))


def test_refusals_explain_in_football_terms(env):
    svc = _yv_service(env)
    card = svc.propose_your_view({"source": "discussed", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=3)  # fmt: skip
    assert card["refused"] == "no_discussion" and card["token"] is None
    text = _text(lucy_your_view_ui.card(card, "ws"))
    assert yp.WORDS["no_discussion"] in text and "Open in Match Lab" in text


def test_card_wording_goals_not_xg_and_no_versions_on_the_receipt(env):
    # P9-CP97-2C-REFINE 1.1 and 1.2 (presentation only)
    svc = _yv_service(env, available=True)
    card = svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=7)  # fmt: skip
    text = _text(lucy_your_view_ui.card(card, "ws"))
    assert "goals" in text and "xG" not in text
    assert "change" in text and "already in your view" not in text
    done = {**card, "outcome": {"outcome": "applied", "message": OUTCOMES["applied"],
                                "receipt": {"version_before": 1, "version_after": 2,
                                            "market_notes": []}}}  # fmt: skip
    text = _text(lucy_your_view_ui.card(done, "ws"))
    assert "Your View is updated. Open the Match Lab to see it." in text
    assert "Open in Match Lab" in text
    assert "version" not in text.lower() and "Saved as" not in text
    assert done["outcome"]["receipt"]["version_after"] == 2  # kept internally


def test_a_no_op_card_offers_no_rows_and_no_apply(env):
    svc = _yv_service(env, available=True)
    card = svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=8)  # fmt: skip
    noop = {**card, "token": None,
            "proposal": {**card["proposal"], "rows": [], "noop": True}}  # fmt: skip
    text = _text(lucy_your_view_ui.card(noop, "ws"))
    assert "What Lucy proposes changing" not in text
    assert "nothing to change" in text and "Apply to Your View" not in text


def test_proposal_styles_are_scoped_and_keep_focus_visible():
    # P9-CP97-2C-REFINE 1.4: the teal came from Dash's own option :hover/:focus-within
    # colour; the override is scoped to the proposal card and keyboard focus stays visible
    css = (ASSETS / "style.css").read_text()
    block = css[css.index("/* Dash colours a whole checklist option") :]
    block = block[: block.index(".lucy-yv-row")]
    rules = [ln for ln in block.splitlines() if "{" in ln]
    assert rules and all(ln.lstrip().startswith(".lucy-cc-yv") for ln in rules)
    assert ".lucy-cc-yv .lucy-yv-tick:focus-visible { outline: 2px solid var(--accent)" in block
    assert "color: var(--text)" in block


# ------------------------------------------------------------- Stage 2c+ (offline)
def test_applying_fails_closed_without_every_stage_2c_plus_piece():
    from diski9.backend.repositories.your_view_approvals import SharedProposalBook

    live = lambda fid: None  # noqa: E731
    shared = SharedProposalBook(None)
    assert not YourViewDesk(None, live).available  # previews only
    assert not YourViewDesk(None, live, recorder=object()).available  # local book
    assert not YourViewDesk(None, live, recorder=object(), book=shared,
                            source_lock=None).available  # fmt: skip
    assert not YourViewDesk(None, live, book=shared).available  # no recorder
    assert YourViewDesk(None, live, recorder=object(), book=shared).available


def test_the_app_desk_stays_previews_only_unless_explicitly_activated_with_the_schema():
    class Backend:
        engine = make_engine("sqlite://")  # no app_0016 here

    service = SimpleNamespace(backend=Backend())
    assert not lucy_your_view.application_requested({})
    assert not lucy_your_view.application_requested({lucy_your_view.APPLY_FLAG: "true"})
    assert lucy_your_view.application_requested({lucy_your_view.APPLY_FLAG: "1"})
    off = lucy_your_view.desk(service, None, environ={})
    assert off is not None and not off.available
    # requested, but the schema is not present: still previews only (fail closed)
    on = lucy_your_view.desk(service, None, environ={lucy_your_view.APPLY_FLAG: "1"})
    assert not on.available
    assert not lucy_your_view.application_schema_ready(Backend.engine)


def test_the_application_record_hash_is_canonical_and_covers_every_authorised_field():
    from diski9.backend.repositories import your_view_approvals as ap

    rec = {"fixture_id": FID, "nonce": "a" * 32, "preview_hash": "b" * 64,
           "baseline_state": "A", "baseline_stamp": f"1.1|{FID}|1.55|1.15",
           "params": "p" * 16, "acks": {"exceptional": True},
           "source": {"origin": "revision", "run": "11111111-1111-1111-1111-111111111111",
                      "seq": 2, "thread": None, "hash": "c" * 64},
           "slots_before_after": [("fitness", "home", Decimal("-0.05"), Decimal("-0.15"))],
           "section_d": {"home": 0.03, "away": 0.0},
           "version_before": 3, "version_after": 4}  # fmt: skip
    uid = "22222222-2222-2222-2222-222222222222"
    row = ap.application_row(uid, rec)
    assert row["source_kind"] == "revision" and row["revision_seq"] == 2
    assert row["slots"]["selected"] == [{"category": "fitness", "side": "home",
                                         "before": "-0.05", "after": "-0.15"}]  # fmt: skip
    assert row["slots"]["section_d"] == {"home": "0.03", "away": "0.0"}
    assert row["exceptional_acknowledged"] and not row["superseded_original_acknowledged"]
    assert row["record_hash"] == ap.record_hash(row)
    for field, other in (("version_after", 5), ("preview_hash", "d" * 64),
                         ("source_hash", "e" * 64), ("nonce", "f" * 32)):  # fmt: skip
        assert ap.record_hash({**row, field: other}) != row["record_hash"], field
    moved = {
        **row,
        "slots": {
            **row["slots"],
            "selected": [
                {"category": "fitness", "side": "home", "before": "-0.05", "after": "-0.20"}
            ],
        },
    }
    assert ap.record_hash(moved) != row["record_hash"]
    original = ap.application_row(uid, {**rec, "source": {**rec["source"], "origin": "original"}})
    assert original["source_kind"] == "research" and original["revision_seq"] is None


def test_owner_sourced_card_says_your_requested_changes(env):
    # CP9.7 owner correction 3: an owner-sourced card names the rows as the owner's
    # request; a Lucy-sourced card keeps its wording (no broader redesign)
    svc = _yv_service(env, available=True)
    card = svc.propose_your_view({"source": "research", "areas": [], "side": None}, D.MAIN,
                                 reply_seq=9)  # fmt: skip
    lucy_text = _text(lucy_your_view_ui.card(card, "ws"))
    assert lucy_your_view_ui.LUCY_ROWS in lucy_text
    assert lucy_your_view_ui.OWNER_ROWS not in lucy_text
    owner = {
        **card,
        "proposal": {
            **card["proposal"],
            "source": {**card["proposal"]["source"], "origin": "owner", "label": yp.OWNER_LABEL},
        },
    }
    text = _text(lucy_your_view_ui.card(owner, "ws"))
    assert "Your requested changes" in text and "What Lucy proposes changing" not in text
    assert yp.OWNER_LABEL in text and "Apply to Your View" in text
