"""CP9.8 WP-C: mode-specific paid-confirmation wording and the confirmation card lifecycle
(offline, scripted model; no provider).

Informational notices (delivery-only: interrupted, not spoken, delivery unknown; and the
WP-B merged-fragment audit notice) are marked when written and no longer make a card
stale merely by being newer Lucy-side rows. Every other row still does: a newer reply,
refusals and failures, corrections and withdrawals, unmarked notices. The card's display
(``current_state``) and the confirmation (``guard``, under the conversation writer lock)
apply the same rule; the confirmation keeps every other check (signature, owner, expiry,
screen and match, single use, discussion state, reservation).
"""

from __future__ import annotations

import threading

import pytest

from diski9.lucy import assistant as A
from diski9.lucy import cards
from diski9.lucy import voice as V
from diski9.lucy.demo import demo_owner
from diski9.lucy.history import INFO_MARK, StaleReply, counts_as_reply
from diski9.lucy.sessions import MERGED_LOOKUP, MERGED_MARK, Turn

from . import demo_store as D
from .test_cp96s3 import assessments, challenge, researched
from .test_cp96s3 import env as env  # noqa: F401 - module fixture


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", "s" * 40)


def spoken_card(svc, monkeypatch):
    """A reassessment drafted from a SPOKEN request: kept as a card for a click (B2)."""
    real = cards.action_token
    monkeypatch.setattr(cards, "action_token", lambda *a, **k: real(*a, **{**k, "spoken": True}))
    tok = challenge(svc, run=False)
    monkeypatch.setattr(cards, "action_token", real)
    assert svc.accept_card(tok, D.MAIN) is True
    return tok


def conv(svc):
    return svc.sessions.history.bind(demo_owner().user_id, "lucy")


def write(svc, turn):
    svc.sessions.persist(svc.open(), D.MAIN, [turn])


def shown_state(svc, tok):
    s = svc.open()
    for _, lst in svc.cards_for(s, D.MAIN).items():
        for t, _c, _w, state in lst:
            if t == tok:
                return state
    raise AssertionError("card not shown")


INFORMATIONAL = {
    "interrupted": Turn("notice", V.INTERRUPTED_NOTICE, D.NOW, ("voice:heard:40", INFO_MARK)),
    "not_spoken": Turn("notice", V.UNSPOKEN_NOTICE, D.NOW, ("voice:heard:0", INFO_MARK)),
    "delivery_unknown": Turn(
        "notice", V.DELIVERY_UNKNOWN_NOTICE, D.NOW, ("voice:heard:0", INFO_MARK)
    ),  # fmt: skip
    "merged": Turn(
        "notice", V.MERGED_NOTICE, D.NOW, (MERGED_MARK, f"{MERGED_LOOKUP}x1", INFO_MARK)
    ),  # fmt: skip
}
INVALIDATING = {
    "newer_reply": Turn("lucy", "A newer answer about the kick-off.", D.NOW),
    "refusal": Turn("notice", "Lucy couldn't answer that one.", D.NOW, status="refused"),
    "failure": Turn("notice", "Lucy couldn't finish.", D.NOW, status="failed"),
    "corrected_notice": Turn("notice", V.CORRECTED_NOTICE, D.NOW, ("voice:heard:0",)),
    "withdrawal": Turn("notice", V.CORRECTION_WITHDRAWN, D.NOW, (V.CORRECTED_MARK,)),
    "unmarked": Turn("notice", "Something else Lucy said.", D.NOW),
    # an informational mark among others is honoured only as written, never by wording
    "worded_like_info_unmarked": Turn(
        "notice", V.INTERRUPTED_NOTICE, D.NOW, ("voice:heard:40",)
    ),  # fmt: skip
}


# ================================================================== classification
def test_classification_is_explicit_never_by_wording():
    for name, t in INFORMATIONAL.items():
        assert not counts_as_reply({"role": t.role, "checked": list(t.checked)}), name
    for name, t in INVALIDATING.items():
        assert counts_as_reply({"role": t.role, "checked": list(t.checked)}), name
    assert not counts_as_reply({"role": "owner", "checked": []})


def test_the_postgres_repository_uses_the_same_mark():
    from diski9.backend.repositories import conversations as C
    from diski9.lucy import history as H

    assert C.INFO_MARK == H.INFO_MARK == V.INFO_MARK == "notice:informational"


# ================================================================== lifecycle (display + guard)
@pytest.mark.parametrize("name", sorted(INFORMATIONAL))
def test_an_informational_notice_leaves_the_card_actionable_and_confirmable(env, monkeypatch, name):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    assert shown_state(svc, tok) is None
    write(svc, INFORMATIONAL[name])
    assert shown_state(svc, tok) is None  # display: still actionable
    out = svc.confirm_card(tok, bound=svc.binding())  # guard: the same rule
    assert out["outcome"] == "challenge_started", out
    assert assessments(svc) == ["reservation", "settlement"]  # one paid check, settled


@pytest.mark.parametrize("name", sorted(INVALIDATING))
def test_every_other_newer_row_still_makes_the_card_stale(env, monkeypatch, name):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, INVALIDATING[name])
    assert shown_state(svc, tok) == "stale"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "stale"
    assert assessments(svc) == []  # nothing reserved or charged


def test_display_and_transaction_agree_for_every_kind_of_row(env, monkeypatch):
    _, store = env
    for name, t in {**INFORMATIONAL, **INVALIDATING}.items():
        svc = researched(store)
        tok = spoken_card(svc, monkeypatch)
        c = svc.open()
        seq = next(cl["seq"] for _, lst in svc.cards_for(c, D.MAIN).items()
                   for tk, cl, _w, _s in lst if tk == tok)  # fmt: skip
        write(svc, t)
        shown = shown_state(svc, tok) is None
        try:
            with conv(svc).guard(D.MAIN, seq):
                guarded = True
        except StaleReply:
            guarded = False
        assert shown == guarded, name


def test_an_informational_notice_after_a_newer_reply_does_not_revive_the_card(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, INVALIDATING["newer_reply"])
    write(svc, INFORMATIONAL["interrupted"])
    assert shown_state(svc, tok) == "stale"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "stale"


def test_a_merge_that_changes_the_question_still_supersedes_the_card(env, monkeypatch):
    """The merged audit notice itself is informational; the combined question's answer is
    a newer substantive reply, so the card becomes stale through the existing rule."""
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, Turn("owner", "What about Newcastle", D.NOW, ("lookup:m1", "voice:spoken")))
    write(svc, Turn("notice", "You moved on...", D.NOW, status="failed"))
    write(svc, INFORMATIONAL["merged"])
    write(svc, Turn("owner", "What about Newcastle and their form", D.NOW, ("lookup:m2",)))
    write(svc, Turn("lucy", "Their form is poor.", D.NOW))
    assert shown_state(svc, tok) == "stale"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "stale"


# ================================================================== other safeguards kept
def test_single_use_replay_and_concurrent_confirmation(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, INFORMATIONAL["not_spoken"])
    outs = []
    bound = svc.binding()

    def go():
        outs.append(svc.confirm_card(tok, bound=bound)["outcome"])

    ts = [threading.Thread(target=go) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    assert outs.count("challenge_started") == 1, outs
    assert set(outs) <= {"challenge_started", "challenge_returned"}
    assert svc.confirm_card(tok, bound=bound)["outcome"] == "challenge_returned"  # replay
    assert assessments(svc) == ["reservation", "settlement"]  # one paid check only


def test_a_match_switch_or_another_screen_still_refuses(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, INFORMATIONAL["interrupted"])
    bound = svc.binding()
    svc.set_context(None, D.MAIN + 1)
    assert svc.confirm_card(tok, bound=bound)["outcome"] == "context_changed"
    assert assessments(svc) == []


def test_an_expired_or_altered_card_is_refused_despite_an_informational_notice(env, monkeypatch):
    import time as _t

    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, INFORMATIONAL["interrupted"])
    body, sig = tok.split(".")
    assert svc.confirm_card(body + "." + sig[::-1], bound=svc.binding())["outcome"] == "invalid"
    real = _t.time
    monkeypatch.setattr(_t, "time", lambda: real() + 10 * 86400)
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "stale"
    monkeypatch.setattr(_t, "time", real)
    assert assessments(svc) == []


def test_unavailable_authorisation_still_refuses(env, monkeypatch):
    _, store = env
    svc = researched(store)
    tok = spoken_card(svc, monkeypatch)
    write(svc, INFORMATIONAL["interrupted"])
    svc.judge = None  # the confirmation path is not available (no authority to run)
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "unavailable"
    assert assessments(svc) == []


def test_your_view_stays_click_only_through_its_own_path(env):
    from diski9.lucy import confirm

    _, store = env
    svc = researched(store)
    yv = confirm.mint(act="your_view", user_id=demo_owner().user_id, fixture_id=D.MAIN,
                      reply_seq=1, run_id="r")  # fmt: skip
    assert svc.confirm_card(yv, bound=svc.binding())["outcome"] == "invalid"


# ================================================================== wording
def test_talk_says_paid_checks_need_an_on_screen_confirmation_chat_keeps_its_behaviour():
    talk = A.LUCY.instructions_for("talk")
    chat = A.LUCY.instructions_for("chat")
    shared = A.WORKSPACE_RULES
    assert "starts automatically" not in shared  # no longer implied for both modes
    assert "Never say a paid check has started, is running or has finished" in shared
    # CP9.8 Stage D (intended change): the application reads out the spoken confirmation
    # phrase; the model still never starts or confirms anything
    assert "never starts from speech alone" in talk
    assert "they confirm on screen" in talk and "You never start or confirm anything" in talk
    assert "is not that confirmation" in talk
    assert "starts automatically after this reply" not in talk
    assert "starts automatically after this reply" in chat  # the authorised Chat behaviour
    assert "confirm it on screen" in V.CONFIRM_ON_SCREEN and "paid check" in V.CONFIRM_ON_SCREEN


def test_spoken_agreement_never_starts_a_paid_check(env, monkeypatch):
    """Ordinary spoken agreement ("yes", "do it") is a conversation turn: nothing in the
    voice path can confirm a card or start a reassessment."""
    import inspect

    from diski9.lucy import voice_worker as VW
    from diski9.lucy import worker as Wk

    for mod in (V, VW, Wk):
        src = inspect.getsource(mod)
        assert "confirm_card(" not in src and "run_action(" not in src, mod.__name__
    _, store = env
    svc = researched(store)
    started = []
    real = svc.run_action
    svc.run_action = lambda tok, bound=None: started.append(tok) or real(tok, bound=bound)
    tok = spoken_card(svc, monkeypatch)
    assert started == [] and assessments(svc) == []
    assert shown_state(svc, tok) is None  # waiting for the click


# ================================================================== the voice path writes marks
def _q(loop_factory):
    import asyncio

    sp = V.TurnSpeech(asyncio.get_running_loop(), lambda: True, V.Acknowledger(),
                      V.TurnTimeline())  # fmt: skip
    sp.segments.append(V.Segment("Hello there.", "Hello there.", "reply"))
    q = V.Question(1, sp, 0.0)
    sp.result = {"status": "completed", "text": "Hello there. And more.", "fixture_id": 7,
                 "lookup": "L"}  # fmt: skip
    return q


@pytest.mark.parametrize("outcome,expect_info", [("answered_partial", True),
                                                 ("corrected_by_owner", False)])  # fmt: skip
def test_the_controller_marks_delivery_notices_informational_but_not_corrections(
    outcome, expect_info
):
    import asyncio

    from tests.test_cp98b_voice_controller import Script, controller

    async def go():
        c, *_ = controller(Script())
        q = _q(None)
        q.outcome = outcome
        got = []

        async def rn(text, marks, *, fixture_id=None, required=False):
            got.append((text, marks))
            return True

        c.bridge.record_notice = rn
        await c._record(q)
        return got

    ((text, marks),) = asyncio.run(go())
    assert (INFO_MARK in marks) is expect_info
    assert text == (V.UNSPOKEN_NOTICE if expect_info else V.CORRECTED_NOTICE)


# ================================================================== merge interval (verification)
def _merge_flow(first_script):
    import asyncio

    from tests.test_cp98b_voice_controller import Script, collect, controller, settle

    async def go():
        c, h, room, *_ = controller(first_script, Script(reply="Combined."))
        await c.set_mode("talk")
        c.acks.last_turn_acked = True
        from tests.test_cp98k2_integration import Binding

        b = Binding()
        a = asyncio.ensure_future(collect(c.respond("Reassess the squad effect", binding=b)))
        await asyncio.sleep(0.01)
        a.cancel()  # LiveKit cut the vehicle: nothing of the answer was played
        with __import__("contextlib").suppress(asyncio.CancelledError):
            await a
        if b.cb is not None:
            b.cb(True, 0, False)
        for _ in range(100):  # the fragment's reply completes and is published, unheard
            await asyncio.sleep(0.01)
            if c.questions and getattr(c.questions[0].speech, "result", None):
                break
        order = []
        real = h.on_text

        def spy(*args, **kw):
            order.append(("dispatch", len(h.notices)))
            return real(*args, **kw)

        h.on_text = spy
        out = await collect(c.respond("to minus 0.10 for the away side"))
        await settle()
        return c, h, out, order

    return asyncio.run(go())


def test_a_merged_fragment_with_a_published_card_is_withdrawn_before_the_combined_question():
    """A card the fragment's own (completed, unheard) reply published belongs to the
    incomplete question: an invalidating withdrawal is recorded before the combined
    question is dispatched, so the card is never confirmable in the interval."""
    from tests.test_cp98b_voice_controller import Script

    c, h, out, order = _merge_flow(Script(reply="Fragment reading.", card="signed-card",
                                          pause=0.1))  # fmt: skip
    assert [q.outcome for q in c.questions] == ["merged", "answered_spoken"]
    withdrawals = [n for n in h.notices if n[0] == V.MERGE_WITHDRAWN]
    assert withdrawals == [(V.MERGE_WITHDRAWN, (V.CORRECTED_MARK,))]  # invalidating
    assert not counts_as_reply({"role": "notice", "checked": [INFO_MARK]})
    assert counts_as_reply({"role": "notice", "checked": list(withdrawals[0][1])})
    (dispatch,) = order
    idx = [n[0] for n in h.notices].index(V.MERGE_WITHDRAWN)
    assert dispatch[1] > idx  # recorded before the combined question was dispatched


def test_a_merged_fragment_without_an_actionable_result_records_nothing_invalidating():
    from tests.test_cp98b_voice_controller import Script

    c, h, out, order = _merge_flow(Script(reply="Fragment reading.", pause=0.1))
    assert [q.outcome for q in c.questions] == ["merged", "answered_spoken"]
    assert not [n for n in h.notices if V.CORRECTED_MARK in n[1]]
