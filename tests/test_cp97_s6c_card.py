"""CP9.7 single acceptance card (S6C, revised for Option B, owner-approved 15 Dec 2026).

After a validated reassessment that would change Lucy's current assessment, exactly one
card is offered, "Accept Lucy's reassessment?", for evidence-based and subjective
reassessments alike:

* it lists every change the acceptance covers (the owner's latest point first, then any
  earlier change not yet accepted), and the button says how many ("Accept reassessment",
  "Accept both changes", "Accept all N changes");
* the scope and its digest are bound into the signed token, and the server refuses an
  acceptance whose scope no longer matches what was shown (stale);
* no card when nothing would change, and conditions never become part of it;
* the figures come from stored records (the bound scope and the saved discussion), so the
  same card is rebuilt after a restart;
* conversation reassessments never create formal revisions; a legacy pending one is
  decline-only, server-enforced.

"Not now" writes nothing. Accepting updates Lucy only, never Your View. The PostgreSQL
pathways live in ``tests/backend/test_backend_cp97_s6c_card.py``.
"""

from __future__ import annotations

import pytest

from diski9.app.lucy_ui import _card
from diski9.lucy import cards, confirm, current
from diski9.lucy.view_proposal import discussion_problem

from . import demo_store as D
from .test_app import _text
from .test_cp96f_collab_scope import TARGET, new_information_if_confirmed, researched
from .test_cp97_current_assessment import FITNESS, challenge, judged


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from diski9.football_tools import FootballStore

    path = tmp_path_factory.mktemp("lucy_s6c") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


UID = "00000000-0000-4000-8000-000000000001"
RUN = "11111111-1111-4111-8111-111111111111"
THREAD = "22222222-2222-4222-8222-222222222222"
NEWCASTLE = [{"category": "squad", "side": "away", "before": "0.10", "after": "0.05"}]


def _view(scope=NEWCASTLE, *, status="active", conds=(), suggested="0.00", kinds=()):
    """A research view as the service builds it: the discussion, and what accepting
    would change (``unaccepted``)."""
    rounds = [{"who": "owner", "target": {"category": "squad", "side": "away"},
               "suggested": suggested},
              {"who": "lucy", "kinds": list(kinds)}]  # fmt: skip
    return {"run_id": RUN,
            "discussion": {"status": status, "active": status == "active",
                           "thread_id": THREAD, "last_hash": "h1", "snapshot_hash": "s1",
                           "agreed_current": False, "rounds": rounds,
                           "open_conditions": [{"id": f"C{i}", "text": t}
                                               for i, t in enumerate(conds, 1)]},
            "unaccepted": {"scope": list(scope)} if scope else None}  # fmt: skip


def _claims(view, result):
    toks = cards.follow_up_tokens(view, result, user_id=UID, fixture_id=9001, reply_seq=7)
    return [confirm.verify(t, user_id=UID) for t in toks]


ASSESSED = {"outcome": "assessed", "revision": None}


# ---------------------------------------------------------------- exactly one card
def test_one_acceptance_card_bound_to_its_full_scope():
    [c] = _claims(_view(), ASSESSED)
    assert c["act"] == "agree" and c["thr"] == THREAD and c["seq"] == 7 and c["run"] == RUN
    assert (c["parent"], c["snap"]) == ("h1", "s1")
    assert c["x"] == {"scope": NEWCASTLE, "digest": current.scope_digest(NEWCASTLE)}


@pytest.mark.parametrize("view,result", [
    (_view(), {"outcome": "rejected"}),  # nothing assessed: R5 retry is conversational
    (_view(), {"outcome": "failed"}),
    (_view(scope=[]), ASSESSED),  # kept her position, or back to her accepted value
    (_view(status="closed"), ASSESSED),  # no live discussion
])  # fmt: skip
def test_no_card_when_nothing_would_change(view, result):
    assert _claims(view, result) == []


def test_a_legacy_revision_in_the_result_never_adds_a_decide_card():
    for v in (_view(), _view(conds=["X starts."])):
        claims = _claims(v, {"outcome": "assessed", "revision": 2})
        assert [c["act"] for c in claims] == ["agree"]


def test_go_words_name_the_number_of_changes():
    assert [cards.go_words(n) for n in (1, 2, 3, 5)] == [
        "Accept reassessment", "Accept both changes", "Accept all 3 changes",
        "Accept all 5 changes"]  # fmt: skip


# ---------------------------------------------------------------- the card's words
def test_s6c_replay_newcastle_acceptance_card():
    """The S6C figures (Newcastle squad away +0.10 -> +0.05, owner suggested 0.00) as an
    Option B acceptance card."""
    v = _view(kinds=["owner_observation"])
    [c] = _claims(v, ASSESSED)
    w = cards.describe(c, home="Crystal Palace", away="Newcastle", view=v)
    assert w["title"] == "Accept Lucy's reassessment?" and w["kind"] == "acceptance"
    assert (w["go"], w["no"], w["count"]) == ("Accept reassessment", "Not now", 1)
    assert w["changes"] == [
        (
            "Newcastle — Squad & Availability",
            "Before +0.10 goals · You suggested 0.00 goals · Lucy now +0.05 goals",
        )
    ]
    assert w["cost"] == cards.ACCEPT_COST
    assert "Free" not in w["cost"] and "xG" not in str(w["changes"])
    assert "original sealed research stays available" in w["cost"]
    assert "Your View is not changed" in w["cost"]
    assert w["extra"] == "Basis: your observation, judged by Lucy (not a verified fact)."
    assert "Nothing was saved" in w["later"] and "Research panel" in w["later"]


def test_both_changes_are_disclosed_latest_point_first():
    scope = [
        {"category": "squad", "side": "home", "before": "-0.15", "after": "-0.25"},
        {"category": "fitness", "side": "home", "before": "0.00", "after": "-0.10"},
    ]
    v = _view(scope)
    v["discussion"]["rounds"][0]["target"] = FITNESS
    v["discussion"]["rounds"][0]["suggested"] = "-0.15"
    [c] = _claims(v, ASSESSED)
    w = cards.describe(c, home="Brookvale", away="Ashford", view=v)
    assert w["go"] == "Accept both changes" and w["count"] == 2
    assert w["changes"] == [
        ("Brookvale — Fitness & Scheduling",
         "Before 0.00 goals · You suggested −0.15 goals · Lucy now −0.10 goals"),
        ("Brookvale — Squad & Availability",
         "Also included, not yet accepted: Before −0.15 goals · Lucy now −0.25 goals"),
    ]  # fmt: skip


def test_conditions_are_shown_as_staying_conditional():
    v = _view(conds=["Their striker does not start."])
    [c] = _claims(v, ASSESSED)
    w = cards.describe(c, home="A", away="B", view=v)
    assert w["conditions"] == ["Their striker does not start."]
    assert w["conditions_note"] == cards.ACCEPT_CONDITIONAL
    t = _text(_card([("tok", c, w, None)], "w", reassessing=False))
    assert "not part of her current assessment" in t and "Their striker" in t


def test_the_card_is_rebuilt_from_its_token_alone():
    """Restart: the words come from the bound scope (the token) and the stored discussion;
    nothing held in memory is needed, and an unknown discussion only drops the
    suggestion, never a figure."""
    [c] = _claims(_view(), ASSESSED)
    w = cards.describe(c, home="H", away="Newcastle", view=None)
    assert w["changes"] == [("Newcastle — Squad & Availability",
                             "Before +0.10 goals · Lucy now +0.05 goals")]  # fmt: skip


def test_not_now_says_what_was_left_and_offers_nothing_to_click():
    v = _view()
    [c] = _claims(v, ASSESSED)
    w = cards.describe(c, home="H", away="Newcastle", view=v)
    t = _text(_card([("tok", c, w, "dismissed")], "w", reassessing=False))
    assert "Nothing was saved" in t and "Research panel" in t
    assert "Accept reassessment" not in t  # no live buttons after "Not now"
    t = _text(_card([("tok", c, w, None)], "w", reassessing=False))
    assert "Accept reassessment" in t and "Not now" in t


def test_shown_state_is_stale_when_the_scope_moved_on():
    v = _view()
    [c] = _claims(v, ASSESSED)
    assert cards.current_state(c, v, 7) is None
    moved = _view([{**NEWCASTLE[0], "after": "0.00"}])
    assert cards.current_state(c, moved, 7) == "stale"  # same snapshot, different scope
    assert cards.current_state(c, v, 8) == "stale"  # a newer reply


# ---------------------------------------------------------------- service (offline)
def _svc(store, builders):
    svc, run_id, _ = researched(store, builders)
    svc.set_context(None, D.MAIN)
    return svc, run_id


def test_service_subjective_reassessment_accepted_through_the_panel(store):
    svc, run_id = _svc(store, [judged("-0.05")])
    challenge(svc, run_id)
    v = svc.research_view(D.MAIN)
    assert v["revisions"] == [] and v["assessment"]["kind"] == "research"
    tok = svc.panel_tokens(D.MAIN)["agree"]
    c = confirm.verify(tok, user_id=svc._owner()[0].user_id)
    assert c["x"]["scope"] == v["unaccepted"]["scope"]
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agreed"
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agree_returned"
    v = svc.research_view(D.MAIN)
    assert v["assessment"]["kind"] == "accepted" and v["unaccepted"] is None
    assert v["assessment"]["values"]["squad"]["home"] == "-0.20"
    assert v["revisions"] == [] and v["finals"]["home"]["categories"] == "-0.15"
    assert discussion_problem(v["discussion"]) is None
    assert svc.panel_tokens(D.MAIN).get("agree") is None  # nothing left to accept


def test_service_two_changes_one_acceptance(store):
    svc, run_id = _svc(
        store, [judged("-0.10"), judged("-0.10", cat="fitness", ev="event-f9", aid="J2")]
    )
    challenge(svc, run_id)  # shown, then "Not now": nothing written
    challenge(svc, run_id, target=FITNESS, text="They look tired.")
    v = svc.research_view(D.MAIN)
    tok = svc.panel_tokens(D.MAIN)["agree"]
    p = svc._owner()[0]
    w = cards.describe(confirm.verify(tok, user_id=p.user_id), home="Brookvale",
                       away="Ashford", view=v)  # fmt: skip
    assert w["go"] == "Accept both changes"
    assert w["changes"][0][0] == "Brookvale — Fitness & Scheduling"
    assert w["changes"][1][1].startswith("Also included, not yet accepted: Before −0.15")
    assert svc.confirm_card(tok, bound=svc.binding())["outcome"] == "agreed"
    vals = svc.research_view(D.MAIN)["assessment"]["values"]
    assert (vals["squad"]["home"], vals["fitness"]["home"]) == ("-0.25", "-0.10")


def test_service_refuses_an_acceptance_whose_scope_was_not_disclosed(store):
    """Defence in depth: even with the same parent and snapshot, a token whose bound
    scope differs from what acceptance would change now is refused, and nothing is
    written."""
    svc, run_id = _svc(store, [judged("-0.05")])
    challenge(svc, run_id)
    p, owner = svc._owner()
    c = confirm.verify(svc.panel_tokens(D.MAIN)["agree"], user_id=p.user_id)
    lie = {**c, "x": {"scope": [], "digest": current.scope_digest([])}}
    assert svc.judge.agree_bound(p, owner, lie)["outcome"] == "stale"
    assert svc.research_view(D.MAIN)["assessment"]["kind"] == "research"


def test_service_conditional_reassessment_offers_no_acceptance(store):
    svc, run_id = _svc(store, [new_information_if_confirmed])
    svc.research_challenge(run_id, "Reported ill.", target=TARGET, confirmed=True,
                           kind="credible_observation", source="Local paper")  # fmt: skip
    v = svc.research_view(D.MAIN)
    assert v["unaccepted"] is None and v["discussion"]["conditional"]
    assert _claims(v, ASSESSED) == []
    assert discussion_problem(v["discussion"]) == "discussion_conditional"


def test_service_legacy_assistant_revision_is_decline_only(store):
    """A pending revision Lucy proposed from conversation before Option B: the panel offers
    only Decline, and approving it is refused server-side (superseded)."""
    svc, run_id = _svc(store, [judged("-0.05")])
    p, owner = svc._owner()
    raw = svc.desk._own_run(svc.desk._check(owner), run_id).record["proposal"]
    seq = svc.desk.propose_revision(owner, run_id, raw, reason="legacy")
    toks = svc.panel_tokens(D.MAIN)["decide"][seq]
    assert set(toks) == {"declined"}
    forged = confirm.mint(act="decide", user_id=p.user_id, fixture_id=D.MAIN,
                          reply_seq=confirm.verify(toks["declined"], user_id=p.user_id)["seq"],
                          run_id=run_id, revision=seq, decision="approved")  # fmt: skip
    assert svc.confirm_card(forged, bound=svc.binding())["outcome"] == "superseded"
    assert svc.research_view(D.MAIN)["revisions"][0]["decision"] is None
    assert svc.confirm_card(toks["declined"], bound=svc.binding())["outcome"] == "declined"


# ---------------------------------------------------------------- browser (3 widths)
CARD_BROWSER = r"""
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
    const n0 = () => p.evaluate(() => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length);
    await p.goto(BASE + 'lucy'); await p.waitForSelector('.lucy-page .lucy-transcript');
    await p.locator('.lucy-pick').click();
    await p.getByText('Brookvale v Ashford · Premier League').last().click();
    await p.waitForSelector('.lucy-research .lucy-analyse:not([disabled])');
    await p.locator('.lucy-research .lucy-analyse').click();
    await p.locator('.lucy-r-confirm button', { hasText: 'Start research' }).click();
    await p.waitForSelector('.lucy-findings .lucy-f-summary', { timeout: 30000 });
    const n = await n0();
    await p.locator('.lucy-page input.lucy-input, .lucy-page .lucy-input input').first().fill('I disagree, the squad effect should be -0.25 instead. Please reassess.');
    await p.keyboard.press('Enter');
    await p.waitForFunction((k) => document.querySelectorAll('.lucy-page .lucy-msg.lucy:not(.welcome):not(.typing)').length > k, n, { timeout: 20000 });
    await p.waitForSelector('.lucy-page .lucy-cc', { timeout: 30000 });
    await p.waitForFunction(() => !document.querySelector('.lucy-page .lucy-assessing'), null, { timeout: 15000 });
    await p.waitForTimeout(500);
    const card = p.locator('.lucy-page .lucy-cc').first();
    r.count = await p.locator('.lucy-page .lucy-cc').count();
    r.cls = await card.getAttribute('class');
    r.card = await card.innerText();
    r.buttons = await card.locator('button').allInnerTexts();
    // nothing inside the card is clipped (the figures line wraps on a phone)
    r.clipped = await card.evaluate(el => [...el.querySelectorAll('*')].filter(x => x.getBoundingClientRect().right > el.getBoundingClientRect().right + 1).map(x => x.className));
    await card.scrollIntoViewIfNeeded();
    if (SHOTS) await card.screenshot({ path: `${SHOTS}/ca_${VARIANT}_card_${w}.png` });
    await card.locator('button', { hasText: CLICK }).click();
    await p.waitForSelector('.lucy-page .lucy-cc .lucy-cc-done', { timeout: 10000 });
    await p.waitForTimeout(300);
    r.after = await p.locator('.lucy-page .lucy-cc').first().innerText();
    r.afterButtons = await p.locator('.lucy-page .lucy-cc button').count();
    if (SHOTS) await p.locator('.lucy-page .lucy-cc').first().screenshot({ path: `${SHOTS}/ca_${VARIANT}_after_${w}.png` });
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _subjective(monkeypatch):
    """A subjective owner observation the research did not assess (no evidence)."""
    import json

    import diski9.lucy.demo_research as dr

    real = dr.demo_assessment

    def judged_(payload):
        req = json.loads(payload["input"])
        req["owner_argument"]["elements"][0]["text"] = (
            "From what I've watched, their squad looks thinner.")  # fmt: skip
        out = real({**payload, "input": json.dumps(req)})
        out["outcome"] = "partial_agreement"
        for e in out["element_assessments"]:
            e["standing"] = "accepted_with_reservations"
        return out

    monkeypatch.setattr(dr, "demo_assessment", judged_)


@pytest.mark.parametrize("variant", ["evidence_not_now", "subjective_accept"])
def test_browser_single_card_three_widths(variant, tmp_path, monkeypatch):
    """One card at 390/768/1280 for an evidence-based and a subjective reassessment.
    "Not now" writes nothing and says so; Accept makes it Lucy's current assessment. No
    horizontal overflow; buttons gone once used."""
    import json
    import os

    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.football_tools import FootballStore
    from diski9.lucy.demo import build_demo_service, ticking

    from .test_cp96d_lucy_ui import _node, _serve

    path = tmp_path / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    st = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    if variant == "subjective_accept":
        _subjective(monkeypatch)
    shots = os.environ.get("DISKI9_SHOTS", "")
    click = "Not now" if variant == "evidence_not_now" else "Accept reassessment"
    widths = {}
    for w in (390, 768, 1280):
        svc = build_demo_service(st, ticking(lambda: D.NOW), delay_s=0.2, research_delay_s=0.8)
        srv, base = _serve(create_app(data, lucy=svc))
        try:
            out = _node(CARD_BROWSER, f"const BASE = '{base}'; const WIDTHS = [{w}]; "
                        f"const SHOTS = {json.dumps(shots)}; const VARIANT = '{variant}'; "
                        f"const CLICK = '{click}';\n")  # fmt: skip
        finally:
            srv.shutdown()
        assert out["errors"] == [], out["errors"]
        widths.update(out["widths"])
        v = svc.research_view(D.MAIN)
        assert v["revisions"] == []  # never a formal revision from conversation
        if variant == "evidence_not_now":  # "Not now" wrote nothing
            assert v["assessment"]["kind"] == "research" and v["unaccepted"]
        else:  # Accept made it current, and nothing else
            assert v["assessment"]["kind"] == "accepted" and v["unaccepted"] is None
    for w, r in widths.items():
        assert r["count"] == 1, (w, r)
        assert "Accept Lucy's reassessment?" in r["card"], w
        assert r["buttons"] == ["Accept reassessment", "Not now"], (w, r["buttons"])
        assert "Brookvale — Squad & Availability" in r["card"], w
        assert "Lucy now −0.20 goals" in r["card"] and "Your View is not changed" in r["card"], w
        assert "lucy-cc-agree" in r["cls"], w
        if variant == "evidence_not_now":
            assert "Nothing was saved" in r["after"] and "Research panel" in r["after"], w
        else:
            assert "Accepted. This is now Lucy's current assessment." in r["after"], w
        assert r["afterButtons"] == 0 and r["overflow"] <= 0 and r["clipped"] == [], (w, r)
