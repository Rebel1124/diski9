"""CP9.6 Stage 3: conversational collaborative judgement (offline, scripted).

The owner discusses Lucy's research in the chat. A concrete, reassessable point becomes a
draft (read-only tool) and a compact card under her reply; only the owner's confirmation
starts the paid, independent reassessment (the existing C2b path). Cards carry signed
tokens bound to the displayed state and the originating reply; execution is single-use.
A completed reassessment selects the new discussed view, with the original research one
click away. Research validation details are consolidated (refinement F).
"""

from __future__ import annotations

import dataclasses
import json
import time

import pytest

from diski9.app import create_app
from diski9.app.data import ScreenerData
from diski9.app.lucy_research_ui import CONTINUE, findings
from diski9.app.lucy_views import options, select
from diski9.db import make_engine
from diski9.football_tools import FootballStore
from diski9.lucy import cards, confirm
from diski9.lucy import challenges as drafts
from diski9.lucy.demo import build_demo_service, demo_owner, ticking
from diski9.lucy.history import StaleReply
from diski9.lucy.registry import _research_view
from diski9.research_service.settings import TrustedOwner

from . import demo_store as D
from .test_app import _text

CONCRETE = "I disagree, the squad effect should be -0.25 instead. Please reassess."


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_s3") / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    store = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    return data, store


def researched(store, fid=D.MAIN):
    svc = build_demo_service(store, ticking(lambda: D.NOW))
    svc.judge.run_in_thread = False
    svc.research_start(fid, confirmed=True)
    svc.desk._jobs[(demo_owner().user_id, fid)].thread.join(10)
    svc.set_context(None, fid)
    return svc


def ledger(svc):
    owner = TrustedOwner(demo_owner(D.NOW).user_id, established_by="server_session")
    repo = svc.runtime.repo_for(owner)
    return [(r["units"].get("activity"), r["units"]["kind"]) for r in repo.ledger
            if r["operation"] == "lookup"]  # fmt: skip


def assessments(svc):
    """Paid assessment rows only (not the conversation turns' own reservations)."""
    owner = TrustedOwner(demo_owner(D.NOW).user_id, established_by="server_session")
    repo = svc.runtime.repo_for(owner)
    return [r["units"]["kind"] for r in repo.ledger
            if r["operation"] == "lookup" and r["model"] != "scripted-demo"]  # fmt: skip


def card_tokens(svc, fid=D.MAIN, act=None):
    s = svc.open()
    out = []
    for _, lst in sorted(svc.cards_for(s, fid).items()):
        out += [tok for tok, c, _, _ in lst if act is None or c["act"] == act]
    return out


def challenge(svc, run=True, text=None):
    """R5: a concrete request starts the reassessment automatically once Lucy's reply is
    saved. Returns the action the server ran; ``run=False`` holds it back, as if the
    process stopped between saving the reply and starting the reassessment."""
    seen = []
    real = svc.run_action

    def hold(tok, *, bound):
        seen.append((tok, bound))
        return real(tok, bound=bound) if run else {"outcome": "held"}

    svc.run_action = hold
    try:
        svc.send(None, text or CONCRETE, bound=svc.binding())
    finally:
        del svc.run_action
    (tok, _bound) = seen[-1]
    return tok


def rounds(svc):
    d = svc.research_view(D.MAIN)["discussion"]
    return [r["who"] for r in (d or {}).get("rounds") or ()]


# ------------------------------------------------------------------ drafts
def _view(store):
    svc = researched(store)
    return svc, svc.research_view(D.MAIN)


def _args(**kw):
    base = {"area": "squad", "side": "home", "semantics": "replace", "direction": "down",
            "value": "-0.25", "point": "His replacement rarely scores.", "kind": None,
            "source": None, "condition": None}  # fmt: skip
    return {**base, **kw}


def test_draft_validation_replace_add_and_refusals(env):
    _, store = env
    _, v = _view(store)
    ok = drafts.validate(_args(), v, fixture_id=D.MAIN, numbers=True)
    assert ok.draft["semantics"] == "replace" and ok.draft["current"] == "-0.15"
    assert ok.draft["research_ref"] == "categories.squad.effects[0]"
    add = drafts.validate(_args(semantics="add", value="-0.05"), v, fixture_id=D.MAIN,
                          numbers=True)  # fmt: skip
    assert add.draft and add.draft["current"] is None
    bad = {
        "bad_value": _args(value="lots"),
        "words_only": _args(),  # numbers not permitted for this match
        "same_value": _args(value="-0.15"),
        "direction_mismatch": _args(direction="up"),
        "empty_point": _args(point="  "),
        "out_of_range": _args(value="-2.00"),
    }
    for code, args in bad.items():
        got = drafts.validate(args, v, fixture_id=D.MAIN, numbers=code != "words_only")
        assert (got.draft, got.problem) == (None, code)
    assert drafts.validate(_args(), None, fixture_id=D.MAIN, numbers=True).problem == "no_research"
    # S3 correction: with no adjustment on that area and side there is nothing to replace,
    # so a clear request is a new, separate effect (no clarification turn)
    new = drafts.validate(_args(side="away"), v, fixture_id=D.MAIN, numbers=True)
    assert new.problem is None and new.draft["semantics"] == "add"
    assert new.draft["current"] is None and new.draft["research_ref"] is None
    assert new.draft["value"] == "-0.25" and new.draft["direction"] == "down"
    # ...and the direction rule for an added effect still applies
    assert drafts.validate(_args(side="away", direction="up"), v, fixture_id=D.MAIN,
                           numbers=True).problem == "direction_mismatch"  # fmt: skip


def test_card_words_state_replacement_and_cost_plainly(env):
    _, store = env
    _, v = _view(store)
    d = drafts.validate(_args(), v, fixture_id=D.MAIN, numbers=True).draft
    w = drafts.card_lines(d, home="Brookvale", away="Ashford")
    assert w["title"] == "Ask Lucy to reconsider Brookvale's Squad & Availability adjustment?"
    assert "Now −0.15 xG; you suggest −0.25 xG instead (replacing hers" in w["change"]
    assert "net change −0.10 xG" in w["change"]
    assert w["cost"].startswith("Paid check, about US$0.09")  # rounded up, never understated
    a = drafts.card_lines({**d, "semantics": "add", "current": None, "value": "-0.05"},
                          home="Brookvale", away="Ashford")  # fmt: skip
    assert "in addition to Lucy's adjustments" in a["change"]
    arg, target = drafts.argument_from(d, home="Brookvale", away="Ashford", number=1)
    assert arg["suggested_value"] == "-0.25" and target["category"] == "squad"
    assert "replacing her adjustment rather than adding to it" in arg["elements"][0]["text"]


def test_exploration_gets_conversation_and_no_card(env):
    _, store = env
    svc = researched(store)
    for text in ("What did your research find?", "What if their striker is fit after all?",
                 "Why do you think the squad matters here?"):  # fmt: skip
        _, r = svc.send(None, text, bound=svc.binding())
        assert r.status == "completed"
    assert card_tokens(svc) == [] and assessments(svc) == []


# ---------------------------------------------------------- confirmation path
def test_concrete_request_starts_one_reassessment_without_a_card(env):
    _, store = env
    svc = researched(store)
    tok = challenge(svc)
    c = confirm.verify(tok, user_id=demo_owner().user_id)
    assert c["act"] == "challenge" and c["dh"] == confirm.draft_hash(c["draft"])
    turns = svc.open().thread().turns
    reply = next(t for t in turns if t.seq == c["seq"])
    assert reply.role == "lucy" and "proper look" in reply.text  # her saved reply
    assert rounds(svc) == ["owner", "lucy"]  # recorded once, assessed once
    assert assessments(svc) == ["reservation", "settlement"]
    assert card_tokens(svc, act="challenge") == [] and card_tokens(svc, act="retry") == []


def test_interruption_before_start_records_and_charges_nothing(env):
    """The reply is saved but the process stops before the action starts: nothing is
    recorded or reserved; asking again starts exactly one reassessment."""
    _, store = env
    svc = researched(store)
    challenge(svc, run=False)
    assert svc.research_view(D.MAIN)["discussion"] is None and assessments(svc) == []
    challenge(svc)
    assert rounds(svc) == ["owner", "lucy"] and assessments(svc) == ["reservation", "settlement"]


def test_duplicate_delivery_never_records_or_pays_twice(env):
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    assert svc.run_action(tok, bound=svc.binding())["outcome"] == "challenge_started"
    for _ in range(3):  # the same reply delivered again (worker retry, second tab)
        again = svc.run_action(tok, bound=svc.binding())
        assert again["outcome"] in ("challenge_returned", "stale")
    assert assessments(svc) == ["reservation", "settlement"]  # exactly one paid check
    assert rounds(svc) == ["owner", "lucy"]  # one argument, one answer
    # cross-process duplicate: a fresh session state, the same action
    svc.open().card_state.clear()
    assert svc.run_action(tok, bound=svc.binding())["outcome"] == "stale"
    assert assessments(svc) == ["reservation", "settlement"]


def test_the_same_reply_always_derives_the_same_action(env):
    """The nonce comes from the owner, match, saved reply and draft: a duplicate delivery
    is the same argument and the same single-use ledger identifier."""
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    c = confirm.verify(tok, user_id=demo_owner().user_id)
    again = cards.action_token(svc.research_view(D.MAIN), user_id=c["u"], fixture_id=c["f"],
                               reply_seq=c["seq"], draft=c["draft"])  # fmt: skip
    assert confirm.verify(again, user_id=c["u"])["n"] == c["n"]


def test_record_argument_returns_the_same_round_for_the_same_nonce(env):
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    p, owner = svc._owner()
    c = confirm.verify(tok, user_id=p.user_id)
    a = svc.judge.record_argument(p, owner, c, home="Brookvale", away="Ashford")
    b = svc.judge.record_argument(p, owner, c, home="Brookvale", away="Ashford")
    assert (a["outcome"], b["outcome"]) == ("created", "returned")
    assert a["argument_id"] == b["argument_id"] == "A1"


def test_a_newer_reply_makes_a_late_action_stale_and_lucy_says_so(env):
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    svc.send(None, "Actually, what's the kick-off time?", bound=svc.binding())
    assert svc.run_action(tok, bound=svc.binding())["outcome"] == "stale"
    assert svc.research_view(D.MAIN)["discussion"] is None and assessments(svc) == []
    last = svc.open().thread().turns[-1]
    assert last.role == "notice" and "haven't reassessed" in last.text


def test_a_match_switch_before_start_means_no_reassessment(env):
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    bound = svc.binding()
    svc.set_context(None, D.MAIN + 1)  # the owner moves on before the action starts
    assert svc.run_action(tok, bound=bound)["outcome"] == "context_changed"
    assert assessments(svc) == []
    svc.set_context(None, D.MAIN)
    assert svc.open().thread().turns[-1].role == "notice"


def test_guard_is_the_conversation_writer_lock(env):
    """The latest-reply check and the action hold the same lock every conversation write
    takes: a write attempted during the guard waits until the action is done."""
    import threading

    _, store = env
    svc = researched(store)
    challenge(svc, run=False)
    conv = svc.sessions.history.bind(demo_owner().user_id, "lucy")
    seq = conv.latest_reply_seq(D.MAIN)
    order = []

    def writer():
        from diski9.lucy.sessions import Turn

        conv.append(D.MAIN, [Turn("lucy", "late", D.NOW)])
        order.append("write")

    with conv.guard(D.MAIN, seq):
        t = threading.Thread(target=writer)
        t.start()
        time.sleep(0.2)
        order.append("action")
    t.join(5)
    assert order == ["action", "write"]
    with pytest.raises(StaleReply), conv.guard(D.MAIN, seq):
        pass


def test_altered_expired_foreign_and_other_match_tokens_are_refused(env):
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    body, sig = tok.split(".")
    claims = json.loads(confirm._unb64(body))
    forged = confirm._b64(
        confirm.canonical({**claims, "draft": {**claims["draft"], "value": "-0.90"}}).encode()
    )
    assert svc.confirm_card(f"{forged}.{sig}", bound=svc.binding())["outcome"] == "invalid"
    with pytest.raises(confirm.TokenInvalid) as e:
        confirm.verify(tok, user_id="00000000-0000-0000-0000-000000000000")
    assert e.value.reason == "owner"
    with pytest.raises(confirm.TokenInvalid) as e:
        confirm.verify(tok, user_id=demo_owner().user_id, now=time.time() + 3600)
    assert e.value.reason == "expired"
    other = {**svc.binding(), "f": D.MAIN + 1}
    assert svc.confirm_card(tok, bound=other)["outcome"] == "context_changed"
    stale_screen = {**svc.binding(), "g": svc.binding()["g"] - 1}
    assert svc.confirm_card(tok, bound=stale_screen)["outcome"] == "context_changed"
    assert assessments(svc) == []


# --------------------------------------------------------------- views
def test_a_reassessment_is_never_selected_implicitly(env):
    """Option B: Lucy's current assessment stays selected; her unaccepted reassessment is
    one click away, labelled, and only then do its numbers show."""
    _, store = env
    svc = researched(store)
    challenge(svc)
    v = svc.research_view(D.MAIN)
    assert svc.view_choice(D.MAIN) == "research"
    cur = select(v, svc.view_choice(D.MAIN))
    assert cur["finals"] == v["finals"] and cur["view_badge"] == "Original research"
    assert cur["view_note"] == "Lucy has a newer reassessment that is not accepted yet."
    un = select(v, "discussed")
    assert un["view_badge"] == "Not yet accepted"
    assert un["view_label"] == "Latest reassessment (not yet accepted)"
    assert un["finals"]["home"]["final"] == v["unaccepted"]["finals"]["home"]["final"]  # 1.31
    assert un["probabilities"]["research"]["home"] != v["probabilities"]["research"]["home"]
    assert [k for k, _ in options(v)][:2] == ["research", "discussed"]
    assert v["source"] == "original"  # nothing accepted: the research itself is unchanged


def test_accepting_makes_the_reassessment_lucys_current_assessment(env):
    _, store = env
    svc = researched(store)
    challenge(svc)
    unaccepted = svc.research_view(D.MAIN)["unaccepted"]
    assert svc.confirm_card(svc.panel_tokens(D.MAIN)["agree"],
                            bound=svc.binding())["outcome"] == "agreed"  # fmt: skip
    v = svc.research_view(D.MAIN)
    cur = select(v, "research")
    assert cur["view_badge"] == "Current assessment" and cur["view_note"] is None
    assert cur["finals"] == unaccepted["finals"]  # exactly what was disclosed
    assert cur["probabilities"] == unaccepted["probabilities"]
    orig = select(v, "original")  # the sealed research, one click away and unchanged
    assert orig["finals"] == v["finals"] and orig["view_note"].startswith("Showing Lucy's")
    assert [k for k, _ in options(v)] == ["research", "original"]
    assert v["revisions"] == []  # accepting never creates a revision


def test_follow_up_card_is_bound_and_single_use(env):
    """Option B single card: a reassessment that would change Lucy's assessment offers
    exactly one acceptance card; the Research panel offers the same acceptance. No
    revision card."""
    _, store = env
    svc = researched(store)
    challenge(svc)
    assert card_tokens(svc, act="decide") == []
    (acc,) = card_tokens(svc, act="agree")
    c = confirm.verify(acc, user_id=demo_owner().user_id)
    assert c["x"]["scope"] == svc.research_view(D.MAIN)["unaccepted"]["scope"]
    assert svc.confirm_card(acc, bound=svc.binding())["outcome"] == "agreed"
    assert svc.confirm_card(acc, bound=svc.binding())["outcome"] == "agree_returned"
    v = svc.research_view(D.MAIN)
    assert v["agreed"] and v["revisions"] == []


def test_agreement_binds_the_displayed_state(env):
    """D6: an agreement token minted for one state cannot attach to a later one."""
    _, store = env
    svc = researched(store)
    challenge(svc)
    tok = svc.panel_tokens(D.MAIN)["agree"]
    p, owner = svc._owner()
    c = confirm.verify(tok, user_id=p.user_id)
    moved = {**c, "parent": "0" * 64}
    assert svc.judge.agree_bound(p, owner, moved)["outcome"] == "stale"
    assert not svc.research_view(D.MAIN)["agreed"]


def test_failed_assessment_records_the_point_and_offers_an_explicit_retry(env, monkeypatch):
    import diski9.lucy.demo_research as dr

    _, store = env
    svc = researched(store)
    real = dr.demo_assessment
    monkeypatch.setattr(dr, "demo_assessment", lambda payload: {"kind": "nonsense"})
    challenge(svc)
    last = svc.open().thread().turns[-1]
    assert last.role == "notice" and "Your point is recorded" in last.text
    # Stage 4C (R-4C-3/4): one voice, no invitation to repeat the same paid attempt, and
    # the rejection's class and codes kept with the notice (never shown)
    assert "didn't pass the research checks" in last.text and "her reply" not in last.text
    assert "Ask me again" not in last.text and "new evidence or new reasoning" in last.text
    assert any(m.startswith("diagnostic:invalid_response:") for m in last.checked)
    assert "diagnostic:argument:A1" in last.checked
    d = svc.research_view(D.MAIN)["discussion"]
    assert d["awaiting_assessment"]["argument_id"] == "A1"  # recorded, unanswered
    first = assessments(svc)
    assert first == ["reservation", "settlement"]  # one attempt, no automatic retry
    assert card_tokens(svc, act="retry") == []  # no retry card: asking again is the retry
    monkeypatch.setattr(dr, "demo_assessment", real)
    # repeating the same point after a rejection starts nothing (R-4C-4)
    svc.send(None, CONCRETE, bound=svc.binding())
    assert assessments(svc) == first
    retry = challenge(svc, text=CONCRETE + " Please try that again.")  # an explicit request
    assert confirm.verify(retry, user_id=demo_owner().user_id)["act"] == "retry"
    assert rounds(svc) == ["owner", "lucy"]  # never duplicated
    assert assessments(svc) == first + ["reservation", "settlement"]
    for _ in range(2):  # the same retry delivered again: no second dispatch
        assert svc.run_action(retry, bound=svc.binding())["outcome"] in (
            "retry_answered", "stale")  # fmt: skip
    assert len(assessments(svc)) == 4


def test_a_retry_card_used_after_its_attempt_failed_cannot_reserve_again(env, monkeypatch):
    """The ledger identifier is the confirmation's: even with the argument still waiting
    and the card's reply still the newest, the same confirmation cannot pay twice."""
    import diski9.lucy.demo_research as dr

    _, store = env
    svc = researched(store)
    monkeypatch.setattr(dr, "demo_assessment", lambda payload: {"kind": "nonsense"})
    challenge(svc)
    retry = challenge(svc, run=False, text=CONCRETE + " Please try that again.")  # held
    p, owner = svc._owner()
    c = confirm.verify(retry, user_id=p.user_id)
    lid = confirm.lookup_id(c["n"])
    r1 = svc.judge._assess(p, owner, c["run"], c["thr"], c["arg"], lid)
    r2 = svc.judge._assess(p, owner, c["run"], c["thr"], c["arg"], lid)
    assert r1["outcome"] == "rejected" and (r2["outcome"], r2["reason"]) == (
        "refused",
        "already_used",
    )
    assert assessments(svc).count("reservation") == 2  # the original and one retry


def test_in_flight_guard_allows_one_attempt_per_argument(env):
    _, store = env
    svc = researched(store)
    with svc.judge.locks.hold("lucy-assess:x:t:A1") as a, \
            svc.judge.locks.hold("lucy-assess:x:t:A1") as b:  # fmt: skip
        assert (a, b) == (True, False)
    with svc.judge.locks.hold("lucy-assess:x:t:A1") as again:
        assert again


# ------------------------------------------------------------ presentation
def test_findings_have_no_discuss_form_and_point_to_the_chat(env):
    data, store = env
    svc = researched(store)
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        _, c = svc.set_context(None, D.MAIN)
        t = _text(findings(svc, c))
    assert CONTINUE in t
    for gone in ("Discuss with Lucy", "Ask Lucy to reassess", "Discuss further",
                 "Let Lucy decide"):  # fmt: skip
        assert gone not in t


def test_findings_follow_the_selected_view(env):
    data, store = env
    svc = researched(store)
    challenge(svc)
    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        _, c = svc.set_context(None, D.MAIN)
        t = _text(findings(svc, c))
        assert "Lucy has a newer reassessment that is not accepted yet." in t
        assert "Reassessed instead of" not in t
        svc.choose_view(D.MAIN, "discussed")
        t = _text(findings(svc, c))
        assert "Not yet accepted" in t and "instead of" in t and "−0.20 xG" in t


def test_validation_details_are_consolidated_and_tools_see_only_validated_research():
    """Refinement F with a real recovered record (the C2a reliability helpers)."""
    from diski9.lucy import recovery_view

    from .test_cp96s2r import _recovered

    o = _recovered()
    rec = recovery_view.view(o.recovery, [{"code": r.code, "where": r.where}
                                          for r in o.excluded])  # fmt: skip
    (eff,) = o.proposal.category("squad").effects
    v = {
        "available": True,
        "run_id": "r",
        "state": "A",
        "recovery": rec,
        "summary": o.proposal.summary,
        "anchor": {},
        "revisions": [],
        "factors": [
            {
                "area": "Squad & Availability",
                "category": "squad",
                "side": eff.side,
                "mechanism": "availability",
                "direction": "down",
                "value": str(eff.value),
                "rationale": o.proposal.category("squad").rationale,
                "evidence": [{"id": i, "claim": "c"} for i in eff.evidence_ids],
            }
        ],
    }
    rec = v["recovery"]
    assert rec["partly_withdrawn"] and isinstance(rec["coverage_changes"], int)
    out = _research_view(v, True)
    text = json.dumps(out)
    assert "[Removed in recovery" not in text  # markers never reach the model
    assert "validation" in out and any(f.get("partly_withdrawn") for f in out["factors"]) or \
        not v["factors"]  # fmt: skip
    for e in rec["excluded"]:  # excluded evidence never appears among factor evidence
        assert all(x.get("id") != e["id"] for f in out["factors"] for x in f["evidence"])
    assert (
        recovery_view.clean("A. [Removed in recovery: relied on excluded evidence E1.]")[0] == "A."
    )


def test_dropdown_is_sorted_by_home_then_away_then_kickoff(env):
    data, store = env
    svc = researched(store)
    from diski9.app.lucy_ui import match_card

    app = create_app(data, lucy=svc)
    with app.server.test_request_context("/lucy"):
        kids = match_card(svc, svc.context(svc.open()))
    picker = next(k for k in kids if getattr(k, "id", None) == {"type": "lucy-pick", "w": "lw"})
    labels = [o["label"] for o in picker.options]
    key = [tuple(x.casefold() for x in lab.split(" · ")[0].split(" v ")) for lab in labels]
    assert key == sorted(key) and len(labels) > 1


def test_nothing_is_applied_to_your_view_selections_or_portfolios():
    """Stage 3's new modules import no writer of Your View, drafts, selections, entries or
    portfolios (the same rule as the earlier Lucy modules)."""
    import ast
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1] / "src" / "diski9"
    forbidden = ("your_view", "drafts", "submissions", "portfolios", "adoption", "persist",
                 "entries")  # fmt: skip
    for path in (root / "lucy" / "cards.py", root / "lucy" / "confirm.py",
                 root / "lucy" / "challenges.py", root / "lucy" / "locks.py",
                 root / "app" / "lucy_views.py"):  # fmt: skip
        tree = ast.parse(path.read_text())
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(f in m for m in mods for f in forbidden), (path.name, mods)


def test_worker_action_starts_in_the_web_process_after_verification(env):
    """LiveKit path (R5): the worker returns the signed action with Lucy's reply; the web
    process verifies it and starts it through the confirmation path. A tampered action,
    another match or another screen starts nothing."""
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    assert not svc.accept_card(tok + "x", D.MAIN, bound=svc.binding())
    assert not svc.accept_card(tok, D.MAIN + 1, bound=svc.binding())
    assert svc.accept_card(tok, D.MAIN, bound=None)  # no screen: refused, nothing started
    assert assessments(svc) == []
    tok = challenge(svc, run=False)  # Lucy acknowledges again; a fresh reply and action
    assert svc.accept_card(tok, D.MAIN, bound=svc.binding())
    assert rounds(svc) == ["owner", "lucy"] and assessments(svc) == ["reservation", "settlement"]
    assert card_tokens(svc, act="challenge") == []  # started, never shown as a card


def test_conditional_scenarios_are_never_selected_automatically():
    v = {"available": True, "finals": {"home": {"baseline": "1.5", "final": "1.4"},
                                       "away": {"baseline": "1.2", "final": "1.2"}},
         "probabilities": {"baseline": {}, "research": {"home": 0.4}},
         "discussion": {"active": [{"conditional": True}], "finals": None,
                        "conditional": [{"texts": ["Smith is fit"], "finals": {"home": "1.6",
                                                                               "away": "1.2"},
                                         "probabilities": {"home": "0.45"}}]}}  # fmt: skip
    assert [k for k, _ in options(v)] == ["research", "c0"]  # no unconditional discussed view
    assert select(v, "discussed")["view_value"] == "research"
    c0 = select(v, "c0")
    assert c0["view_badge"] == "Conditional: if Smith is fit"
    assert c0["finals"]["home"]["final"] == "1.6"


def test_token_fields_are_all_bound(env):
    """C4: every bound field is under the signature."""
    _, store = env
    svc = researched(store)
    tok = challenge(svc)
    body, sig = tok.split(".")
    claims = json.loads(confirm._unb64(body))
    for k in ("u", "f", "seq", "run", "thr", "parent", "act", "exp", "n", "dh"):
        changed = dict(claims)
        changed[k] = "x" if not isinstance(claims.get(k), int) else claims[k] + 1
        forged = confirm._b64(confirm.canonical(changed).encode())
        with pytest.raises(confirm.TokenInvalid):
            confirm.verify(f"{forged}.{sig}", user_id=demo_owner().user_id)


def test_replace_semantics_change_the_value_rather_than_adding(env):
    _, store = env
    svc = researched(store)
    challenge(svc)
    d = svc.research_view(D.MAIN)["discussion"]
    (a,) = d["active"]
    assert a["relation"] == "overrides_research_effect" and a["value"] == "-0.20"
    assert d["finals"]["home"] == "1.31"  # 1.51 - 0.20, not 1.51 - 0.15 - 0.20


def test_insufficient_allowance_records_the_point_but_never_dispatches(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = challenge(svc, run=False)
    real = svc.usage

    def poor():
        return {**real(), "remaining_usd": 0}

    monkeypatch.setattr(svc, "usage", poor)
    assert svc.run_action(tok, bound=svc.binding())["outcome"] == "insufficient_allowance"
    assert assessments(svc) == []
    assert svc.open().thread().turns[-1].role == "notice"
    assert dataclasses.is_dataclass(svc.open().thread().turns[-1])


# ----------------------------------------------------------------- browser
CONVERSATION_BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of WIDTHS) {
    const p = await (await b.newContext({ viewport: { width: w, height: 900 },
                                          deviceScaleFactor: SHOTS ? 2 : 1 })).newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(w + ': ' + m.text()); });
    const r = {};
    const shot = async (name, sel) => {
      if (!SHOTS) return;
      if (sel) await p.locator(sel).first().scrollIntoViewIfNeeded();
      await p.screenshot({ path: `${SHOTS}/s3_${name}_${w}.png` });
    };
    const lucyMsgs = () => p.evaluate(() => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length);
    const say = async (text) => {
      const n = await lucyMsgs();
      await p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first().fill(text);
      await p.keyboard.press('Enter');
      await p.waitForFunction((k) => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length > k, n, { timeout: 20000 });
      await p.waitForTimeout(300);
    };
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-pick').click();
    r.options = await p.locator('.lucy-pick .VirtualizedSelectOption, .lucy-pick [role=option]').allInnerTexts();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.waitForSelector('.lucy-research .lucy-analyse:not([disabled])');
    await p.locator('.lucy-research .lucy-analyse').click();
    await p.locator('.lucy-r-confirm button', { hasText: 'Start research' }).click();
    await p.waitForSelector('.lucy-findings .lucy-f-summary', { timeout: 30000 });
    r.findings = await p.locator('.lucy-findings').innerText();
    // exploration: a conversational answer, no card
    await say('What did your research find?');
    r.cardsAfterQuestion = await p.locator('.lucy-page .lucy-cc').count();
    r.inviteInCard = await p.locator('.lucy-findings .lucy-f-card .lucy-invite').count();
    // a concrete, reassessable point: no card; the reassessment starts once the reply is saved
    await say('I disagree, the squad effect should be -0.25 instead. Please reassess.');
    r.reply = await p.locator('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').last().innerText();
    try {
      await p.waitForSelector('.lucy-page .lucy-assessing', { timeout: 4000 });
      r.status = await p.locator('.lucy-page .lucy-assessing').innerText();
      r.statusButtons = await p.locator('.lucy-page .lucy-assessing button').count();
      await shot('assessing', '.lucy-page .lucy-assessing');
    } catch (e) { r.status = ''; }
    r.challengeCards = await p.locator('.lucy-page .lucy-cc-challenge').count();
    try {
      await p.waitForFunction(() => document.querySelector('.lucy-page .lucy-transcript').innerText.includes('understates it'), null, { timeout: 25000 });
    } catch (e) { out.errors.push(w + ' assessment: ' + (await p.locator('.lucy-page .lucy-transcript').innerText()).slice(-500)); }
    await p.waitForFunction(() => !document.querySelector('.lucy-page .lucy-assessing'), null, { timeout: 10000 });
    await p.waitForSelector('.lucy-ref .lucy-view-bar', { timeout: 10000 });
    await p.waitForTimeout(400);
    r.after = await p.locator('.lucy-page .lucy-transcript').innerText();
    r.reference = await p.locator('.lucy-ref').innerText();
    r.findingsAfter = await p.locator('.lucy-findings').innerText();
    await shot('assessed', '.lucy-page .lucy-cc-agree');
    await shot('reference_current', '.lucy-ref .lucy-view-bar');
    // Option B: her unaccepted reassessment is one click away, never selected for the owner
    r.selectedAfter = await p.locator('.lucy-ref .lucy-view-badge').innerText();
    await p.locator('.lucy-ref .lucy-view-toggle label', { hasText: 'Latest reassessment' }).click();
    await p.waitForFunction(() => document.querySelector('.lucy-findings').innerText.includes('Not yet accepted'), null, { timeout: 10000 });
    r.unaccepted = await p.locator('.lucy-ref').innerText();
    await shot('reference_unaccepted', '.lucy-ref .lucy-view-bar');
    await p.locator('.lucy-ref .lucy-view-toggle label', { hasText: "Lucy's assessment" }).click();
    await p.waitForTimeout(500);
    // exactly one actionable card for the reassessment; Accept makes it current
    r.cardCount = await p.locator('.lucy-page .lucy-cc').count();
    r.decideCards = await p.locator('.lucy-page .lucy-cc-decide').count();
    r.acceptCard = await p.locator('.lucy-page .lucy-cc-agree').innerText();
    await shot('acceptance', '.lucy-page .lucy-cc-agree');
    await p.locator('.lucy-page .lucy-cc-agree button', { hasText: 'Accept reassessment' }).click();
    await p.waitForSelector('.lucy-page .lucy-cc-agree .lucy-cc-done', { timeout: 10000 });
    r.accepted = await p.locator('.lucy-page .lucy-cc-agree').innerText();
    await p.waitForFunction(() => document.querySelector('.lucy-ref').innerText.includes('Current assessment'), null, { timeout: 10000 });
    r.refAccepted = await p.locator('.lucy-ref').innerText();
    await shot('reference_accepted', '.lucy-ref .lucy-view-bar');
    // R4: the owner's own scenario, free, never Lucy's view and never selected for them
    await say("What if Brookvale's squad adjustment were -0.30?");
    r.scenarioReply = await p.locator('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').last().innerText();
    try {
      await p.waitForSelector('.lucy-ref .lucy-view-toggle label:has-text("Your scenario")', { timeout: 10000 });
    } catch (e) { throw new Error('no scenario option; reply=' + r.scenarioReply + ' ref=' + (await p.locator('.lucy-ref').innerText()).slice(0, 300)); }
    r.selectedBefore = await p.locator('.lucy-ref .lucy-view-toggle input:checked').evaluate(e => e.parentElement.innerText);
    await p.locator('.lucy-ref .lucy-view-toggle label', { hasText: 'Your scenario' }).click();
    await p.waitForFunction(() => document.querySelector('.lucy-ref').innerText.includes('not endorsed by Lucy'), null, { timeout: 10000 });
    r.scenarioRef = await p.locator('.lucy-ref').innerText();
    await shot('scenario', '.lucy-ref .lucy-view-bar');
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    // the floating assistant shows the same conversation and state
    await p.goto(BASE + 'lab?fixture=' + MAIN);
    await p.waitForSelector('.lucy-fab');
    await p.locator('.lucy-fab').click();
    await p.waitForFunction(() => document.querySelector('.lucy-dock.open'), null, { timeout: 8000 });
    await p.waitForTimeout(600);
    r.dock = await p.locator('.lucy-dock .lucy-transcript').innerText();
    await shot('dock', '.lucy-dock');
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_browser_conversation_journey(env):
    import os

    from .test_cp96d_lucy_ui import _node, _serve

    data, store = env
    shots = os.environ.get("DISKI9_SHOTS", "")
    widths = {}
    for w in (390, 1280):
        svc = build_demo_service(store, ticking(lambda: D.NOW), delay_s=0.2,
                                 research_delay_s=0.8)  # fmt: skip
        srv, base = _serve(create_app(data, lucy=svc))
        try:
            out = _node(CONVERSATION_BROWSER,
                        f"const BASE = '{base}'; const WIDTHS = [{w}]; const MAIN = {D.MAIN}; "
                        f"const SHOTS = {json.dumps(shots)};\n")  # fmt: skip
        finally:
            srv.shutdown()
        assert out["errors"] == [], out["errors"]
        widths.update(out["widths"])
    for w, r in widths.items():
        assert "Continue the conversation with her in the chat." in r["findings"], w
        assert "Discuss with Lucy" not in r["findings"], w
        assert r["cardsAfterQuestion"] == 0, w  # exploration gets conversation only
        assert r["inviteInCard"] == 1, w  # R1: the invitation sits inside the card
        assert "Let me take a proper look" in r["reply"], w
        assert r["challengeCards"] == 0, w  # R5: no confirmation card
        assert r["status"].strip().startswith("Lucy is reassessing your point (a paid check"), (
            w,
            r,
        )
        assert r["statusButtons"] == 0, w  # a status, not a control
        assert "understates it" in r["after"], (w, r["after"][-400:])
        assert "So I'd now put Brookvale's Squad & Availability adjustment at" in r["after"], w
        assert "Partly agrees" not in r["after"], w  # no outcome label (R3)
        assert "Latest reassessment (not yet accepted)" in r["reference"], w
        assert r["selectedAfter"] == "Original research", w  # never selected implicitly
        assert "Not yet accepted" in r["unaccepted"], w
        assert r["cardCount"] == 1 and r["decideCards"] == 0, (w, r["cardCount"])
        assert "Accept Lucy's reassessment?" in r["acceptCard"], w
        assert "Brookvale — Squad & Availability" in r["acceptCard"], w
        assert (
            "Before −0.15 goals" in r["acceptCard"] and "Lucy now −0.20 goals" in r["acceptCard"]
        ), w
        assert "Accept reassessment" in r["acceptCard"] and "Not now" in r["acceptCard"], w
        assert "Your View is not changed" in r["acceptCard"], w
        assert "Accepted. This is now Lucy's current assessment." in r["accepted"], w
        assert "Original research" in r["refAccepted"], w  # one click away once accepted
        assert "understates it" in r["dock"], w  # the same thread in the floating assistant
        assert "your scenario" in r["scenarioReply"].lower(), w
        assert "Your scenario" not in r["selectedBefore"], w  # never selected for the owner
        assert "Your scenario (not endorsed by Lucy)" in r["scenarioRef"], w
        assert "Your scenario\nYou" in r["scenarioRef"] or "Your scenario You" in r[
            "scenarioRef"
        ].replace("\t", " "), w  # the row is tagged as the owner's
        assert r["overflow"] <= 0, (w, r["overflow"])
