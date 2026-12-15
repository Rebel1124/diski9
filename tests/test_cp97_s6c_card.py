"""CP9.7 S6C single reassessment card (owner-approved 15 Dec 2026).

After a validated reassessment exactly one actionable card is offered, "Accept Lucy's
reassessment?", built on an existing approval action and nothing new:

* A. the assessment proposed a research revision: the existing approve-revision action;
* B. a collaborative judgement (no revision): the existing record-agreement action, its
  conditions shown with it.

"Not now" writes nothing; the Research panel keeps approve and decline. Neither card
applies anything to Your View (a separate request, preview and Apply). The PostgreSQL
end-to-end pathways live in ``tests/backend/test_backend_cp97_s6c_card.py``.
"""

from __future__ import annotations

import pytest

from diski9.app.lucy_ui import _card
from diski9.lucy import cards, confirm
from diski9.lucy.view_proposal import discussion_problem

from .test_app import _text
from .test_cp96f_collab_scope import (
    TARGET,
    new_information_if_confirmed,
    observation_override,
    researched,
)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from diski9.football_tools import FootballStore

    from . import demo_store as D

    path = tmp_path_factory.mktemp("lucy_s6c") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


UID = "00000000-0000-4000-8000-000000000001"
RUN = "11111111-1111-4111-8111-111111111111"
THREAD = "22222222-2222-4222-8222-222222222222"


def _view(*, active=True, agreed=False, conds=()):
    return {"run_id": RUN, "discussion": {
        "active": active, "agreed_current": agreed, "thread_id": THREAD,
        "last_hash": "h1", "snapshot_hash": "s1",
        "open_conditions": [{"id": f"C{i}", "text": t} for i, t in enumerate(conds, 1)]}}  # fmt: skip


def _claims(view, result):
    toks = cards.follow_up_tokens(view, result, user_id=UID, fixture_id=9001, reply_seq=7)
    return [confirm.verify(t, user_id=UID) for t in toks]


# ---------------------------------------------------------------- exactly one card
def test_a_revision_offers_only_the_approve_revision_card():
    [c] = _claims(_view(), {"outcome": "assessed", "revision": 1})
    assert c["act"] == "decide" and c["dec"] == "approved" and c["rev"] == 1
    assert c["run"] == RUN and c["seq"] == 7  # bound to this reply and this research


def test_b_judgement_offers_only_the_record_agreement_card():
    [c] = _claims(_view(), {"outcome": "assessed", "revision": None})
    assert c["act"] == "agree" and c["thr"] == THREAD and c["seq"] == 7


@pytest.mark.parametrize("view,result", [
    (_view(), {"outcome": "rejected"}),  # nothing assessed: R5 retry is conversational
    (_view(), {"outcome": "failed"}),
    (_view(agreed=True), {"outcome": "assessed", "revision": None}),  # already agreed
    (_view(active=False), {"outcome": "assessed", "revision": None}),  # no live discussion
])  # fmt: skip
def test_no_card_when_nothing_is_left_to_accept(view, result):
    assert _claims(view, result) == []


def test_a_never_carries_a_declined_or_agreement_card_beside_it():
    for view in (_view(), _view(agreed=True), _view(conds=["X starts."])):
        claims = _claims(view, {"outcome": "assessed", "revision": 2})
        assert [(c["act"], c["dec"]) for c in claims] == [("decide", "approved")]


# ---------------------------------------------------------------- the card's words
NUMBER = {"side": "away", "category": "squad", "before": "0.10", "after": "0.05",
          "suggested": "0.00"}  # fmt: skip


def test_s6c_replay_newcastle_revision_card():
    """The successful S6C assessment (revision 1, Newcastle squad away +0.10 -> +0.05,
    owner suggested 0.00) produces one card with those figures."""
    [c] = _claims(_view(), {"outcome": "assessed", "revision": 1})
    w = cards.describe(c, home="Crystal Palace", away="Newcastle", view=_view(), number=NUMBER)
    assert w["title"] == "Accept Lucy's reassessment?" and w["kind"] == "revision"
    assert (w["go"], w["no"]) == ("Accept reassessment", "Not now")
    assert w["changes"] == [
        (
            "Newcastle — Squad & Availability",
            "Before +0.10 xG · You suggested 0.00 xG · Lucy now +0.05 xG",
        )
    ]
    assert "approved revision" in w["cost"] and "original sealed research stays" in w["cost"]
    assert "Your View is not changed" in w["cost"]
    assert "Research panel" in w["later"] and "Nothing was saved" in w["later"]


def test_b_agreement_card_words():
    [c] = _claims(_view(), {"outcome": "assessed", "revision": None})
    num = {**NUMBER, "side": "home", "after": "0.05", "before": "0.10"}
    w = cards.describe(c, home="Newcastle", away="Spurs", view=_view(), number=num)
    assert w["title"] == cards.ACCEPT_TITLE and w["kind"] == "agreement"
    assert w["changes"][0][0] == "Newcastle — Squad & Availability"
    assert "records your agreement" in w["cost"] and "research is not changed" in w["cost"]
    assert "Your View is not changed" in w["cost"] and w["conditions"] == []
    assert w["later"] == "Not now. Nothing was recorded."


def test_conditional_agreement_card_shows_its_conditions():
    v = _view(conds=["Their striker does not start."])
    [c] = _claims(v, {"outcome": "assessed", "revision": None})
    w = cards.describe(c, home="A", away="B", view=v)
    assert w["conditions"] == ["Their striker does not start."]
    assert "can't be applied to Your View" in w["cost"]


def test_without_the_figures_the_revision_card_falls_back_to_the_change():
    [c] = _claims(_view(), {"outcome": "assessed", "revision": 1})
    changes = [{"category": "squad", "side": "away", "before": "0.10", "after": "0.05"}]
    w = cards.describe(c, home="H", away="Newcastle", view=_view(), changes=changes)
    assert w["changes"] and w["changes"][0][0].startswith("Newcastle")
    assert cards.assessment_lines(None, home="H", away="A") == []
    assert cards.assessment_lines({"before": "x"}, home="H", away="A") == []


def test_not_now_says_what_was_left_and_offers_nothing_to_click():
    [c] = _claims(_view(), {"outcome": "assessed", "revision": 1})
    w = cards.describe(c, home="H", away="Newcastle", view=_view(), number=NUMBER)
    t = _text(_card([("tok", c, w, "dismissed")], "w", reassessing=False))
    assert "Nothing was saved" in t and "Research panel" in t
    assert "Accept reassessment" not in t  # no live buttons after "Not now"
    t = _text(_card([("tok", c, w, None)], "w", reassessing=False))
    assert "Accept reassessment" in t and "Not now" in t


# ---------------------------------------------------------------- service (offline)
def test_service_conditional_judgement_single_card_and_never_eligible(store):
    """B with conditions, through the real service: one agreement card listing the
    condition; the discussed view stays ineligible for Your View before AND after the
    (conditional) agreement is recorded."""
    svc, run_id, _ = researched(store, [new_information_if_confirmed])
    svc.research_challenge(run_id, "Reported ill.", target=TARGET, confirmed=True,
                           kind="credible_observation", source="Local paper")  # fmt: skip
    v = svc.research_view(9001)
    assert v["revisions"] == []
    [c] = _claims(v, {"outcome": "assessed", "revision": None})
    assert c["act"] == "agree"
    w = cards.describe(c, home="Brookvale", away="Ashford", view=v)
    assert w["conditions"] == ["Brookvale's replacement striker does not start."]
    assert discussion_problem(v["discussion"]) == "discussion_conditional"
    assert svc.research_agree(run_id) is True
    v = svc.research_view(9001)
    assert v["agreed"] is True
    assert discussion_problem(v["discussion"]) == "discussion_conditional"  # still not
    assert _claims(v, {"outcome": "assessed", "revision": None}) == []  # nothing left


def test_service_unconditional_judgement_agreement_changes_no_research(store):
    svc, run_id, _ = researched(store, [observation_override])
    svc.research_challenge(run_id, "I watched them: thinner than reported.", target=TARGET,
                           confirmed=True, kind="owner_observation")  # fmt: skip
    v = svc.research_view(9001)
    before = (v["revisions"], v.get("source"))
    [c] = _claims(v, {"outcome": "assessed", "revision": None})
    assert c["act"] == "agree" and discussion_problem(v["discussion"]) is None
    assert svc.research_agree(run_id) is True
    v = svc.research_view(9001)
    assert v["agreed"] is True and (v["revisions"], v.get("source")) == before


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
    if (SHOTS) await card.screenshot({ path: `${SHOTS}/s6c_${VARIANT}_card_${w}.png` });
    await card.locator('button', { hasText: CLICK }).click();
    await p.waitForSelector('.lucy-page .lucy-cc .lucy-cc-done', { timeout: 10000 });
    await p.waitForTimeout(300);
    r.after = await p.locator('.lucy-page .lucy-cc').first().innerText();
    r.afterButtons = await p.locator('.lucy-page .lucy-cc button').count();
    if (SHOTS) await p.locator('.lucy-page .lucy-cc').first().screenshot({ path: `${SHOTS}/s6c_${VARIANT}_after_${w}.png` });
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.widths[w] = r;
  }
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def _subjective(monkeypatch):
    """B: an owner observation the research did not assess (no evidence, no revision)."""
    import json

    import diski9.lucy.demo_research as dr

    real = dr.demo_assessment

    def judged(payload):
        req = json.loads(payload["input"])
        req["owner_argument"]["elements"][0]["text"] = (
            "From what I've watched, their squad looks thinner.")  # fmt: skip
        out = real({**payload, "input": json.dumps(req)})
        out["outcome"] = "partial_agreement"
        for e in out["element_assessments"]:
            e["standing"] = "accepted_with_reservations"
        return out

    monkeypatch.setattr(dr, "demo_assessment", judged)


@pytest.mark.parametrize("variant", ["revision", "agreement"])
def test_browser_single_card_both_variants_three_widths(variant, tmp_path, monkeypatch):
    """One card at 390/768/1280 for each variant. A: "Not now" leaves the revision
    undecided and says so (the Research panel still decides). B: Accept records the
    agreement. No horizontal overflow; buttons gone once used."""
    import json
    import os

    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine
    from diski9.football_tools import FootballStore
    from diski9.lucy.demo import build_demo_service, ticking

    from . import demo_store as D
    from .test_cp96d_lucy_ui import _node, _serve

    path = tmp_path / "demo.sqlite"
    D.build(path)
    data = ScreenerData(make_engine(f"sqlite:///{path}"), ttl_seconds=0, clock=lambda: D.NOW)
    st = FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)
    if variant == "agreement":
        _subjective(monkeypatch)
    shots = os.environ.get("DISKI9_SHOTS", "")
    click = "Not now" if variant == "revision" else "Accept reassessment"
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
        if variant == "revision":  # "Not now" wrote nothing
            assert v["revisions"][0]["decision"] is None and not v.get("agreed")
        else:  # Accept recorded the agreement and nothing else
            assert v.get("agreed") and v.get("revisions") in (None, [])
    for w, r in widths.items():
        assert r["count"] == 1, (w, r)
        assert "Accept Lucy's reassessment?" in r["card"], w
        assert r["buttons"] == ["Accept reassessment", "Not now"], (w, r["buttons"])
        assert "Brookvale — Squad & Availability" in r["card"], w
        assert "Your View is not changed" in r["card"], w
        if variant == "revision":
            assert "lucy-cc-decide" in r["cls"] and "approved revision" in r["card"], w
            assert "Nothing was saved" in r["after"] and "Research panel" in r["after"], w
        else:
            assert "lucy-cc-agree" in r["cls"] and "records your agreement" in r["card"], w
            assert "Agreement recorded." in r["after"], w
        assert r["afterButtons"] == 0 and r["overflow"] <= 0 and r["clipped"] == [], (w, r)
