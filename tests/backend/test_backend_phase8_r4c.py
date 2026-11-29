"""Phase 8 R4-C on real PostgreSQL (record §15.34): the participant pages of a
rolling-entry round read one latest edition; drafts keep every selection across
editions (changed prices and temporary unavailability are explained, never removed);
the per-fixture cutoff is labelled and enforced; Home and the builder agree; the
review sends the digests the participant saw and a change in between refuses with the
affected matches named; Your View keeps the saved absolute estimate; the Match Lab
follows the latest edition with no frozen/latest choice. Historical rounds are
unchanged."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from rolling_helpers import bump, keys_excluding, now_of, publish_rolling, reprice, save
from svc_helpers import principal, publish_dev

from diski9.app import lab, lab_context
from diski9.app.challenge import callbacks, home, integration, pages, persist, rolling_ui
from diski9.app.challenge import state as st
from diski9.app.challenge.service import ChallengeService, key_str
from diski9.backend.services import drafts, editions, entries
from diski9.backend.services import review as review_svc
from diski9.backend.services import rounds as svc
from diski9.backend.services.common import ValidationFailed
from diski9.challenge.structured import selection_blocks
from diski9.screener import goal_model as gm

SAST = ZoneInfo("Africa/Johannesburg")


def _local(dt, fmt="%a %d %b, %H:%M"):
    return dt.astimezone(SAST).strftime(fmt)


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


class FixedBackend(persist.Backend):
    """The real backend, pinned to one round of the shared test database."""

    def __init__(self, engine, round_id):
        super().__init__(engine, show_development=True)
        self.round_id = round_id

    def published(self):
        found = (svc.get_round(self.engine, self.round_id),
                 svc.current_snapshot(self.engine, self.round_id))  # fmt: skip
        self._views[found[0].code] = found[0]  # as the real backend records each round
        return found


def _service(engine, round_id, now=None):
    data = SimpleNamespace(clock=lambda: now or now_of(engine), filtered=lambda *a: [],
                           row=lambda *a: {})  # fmt: skip
    return ChallengeService(data, backend=FixedBackend(engine, round_id))


def _keys(keys):
    return [f"{k['fixture_id']}|{k['market']}|{k['outcome']}" for k in keys]


def _edition(engine, view, snap, **kw):
    return editions.publish_edition(
        engine, svc.SYSTEM, view.id, reprice(snap, now_of(engine), **kw), source="development"
    )


@pytest.fixture
def signed_in(monkeypatch, engine):
    p = principal(engine)
    monkeypatch.setattr(persist, "participant", lambda service: p)
    monkeypatch.setattr(persist, "_owner", lambda: "owner-r4c")
    return p


# ------------------------------------------------------------------ one edition
def test_home_and_builder_read_one_edition(engine, op, monkeypatch):
    view, snap, _ = publish_rolling(engine, op, seed=4501)
    service = _service(engine, view.id)
    rv = rolling_ui.context(service)
    assert rv is not None and rv.snap.fingerprint == snap.fingerprint
    # Home never makes its own database read of the edition any more
    monkeypatch.setattr(
        editions, "round_availability", lambda *a: pytest.fail("Home must use the shared edition")
    )
    status = home.challenge_status(service, _local, championship=False)
    assert status.state == home.OPEN and status.available == rv.availability.usable_fixtures
    strip = str(pages.rolling_strip(rv, service.availability("live"), _local))
    assert "Matches available" in strip and str(rv.availability.usable_fixtures) in strip
    # no technical round identifier and no frozen-price wording for rolling rounds
    assert view.code not in strip and "Frozen" not in strip and "Prices updated" in strip
    # a new edition: Home and the builder both follow it
    dropped = snap.fixtures[0].fixture_id
    _edition(engine, view, snap, drop={dropped})
    service.backend.refresh()
    rv2 = rolling_ui.context(service)
    assert rv2.snap.fingerprint != snap.fingerprint
    assert home.challenge_status(service, _local, championship=False).available == \
        rv2.availability.usable_fixtures  # fmt: skip


def test_historical_round_keeps_its_frozen_interface(engine, op):
    v, snap = publish_dev(engine, op, deadline_in=timedelta(hours=3), seed=4502)
    service = _service(engine, v.id)
    assert rolling_ui.context(service) is None  # never the rolling rules
    tree = str(pages.builder(service, service.live(), [], service.availability("live"), {},
                             _local, state={}))  # fmt: skip
    assert v.code in tree and "frozen" in tree.lower()  # unchanged historical wording


# ------------------------------------------------------------------ drafts across editions
def test_account_draft_keeps_every_selection_across_editions(engine, op, signed_in):
    view, snap, _ = publish_rolling(engine, op, seed=4503)
    keys = keys_excluding(snap)
    save(engine, signed_in, view, keys)
    service = _service(engine, view.id)
    s = persist.hydrate(service, {})
    assert s["selections"] == _keys(keys) and not s.get("notes")
    # edition 2: one selected price moves, another selected fixture is no longer offered
    changed = snap.outcome((keys[1]["fixture_id"], keys[1]["market"], keys[1]["outcome"]))
    gone = keys[0]["fixture_id"]
    extra = next(
        f.fixture_id
        for f in snap.fixtures  # an unselected fixture, also dropped
        if f.fixture_id not in {k["fixture_id"] for k in keys}
    )
    _edition(engine, view, snap, drop={gone, extra}, changes={changed.key: bump(
        changed.market_probability)})  # fmt: skip
    service.backend.refresh()
    s2 = persist.hydrate(service, s)
    assert s2["selections"] == _keys(keys)  # nothing removed
    reasons = {n["label"]: n["reason"] for n in s2["notes"]}
    assert all(n.get("kept") for n in s2["notes"]) and len(reasons) == 2
    assert any("price updated" in r for r in reasons.values())
    assert any("temporarily unavailable" in r for r in reasons.values())
    # the held selection keeps the label it was chosen with
    assert s2["meta"][_keys(keys)[0]]["label"] == s["meta"][_keys(keys)[0]]["label"]
    # the builder explains it and offers removal; the draft is still nine
    rv = rolling_ui.context(service)
    assert rv.held(s2["selections"]) == [_keys(keys)[0]]
    box = str(pages.attention_box(service, rv.snap, s2["selections"], s2["meta"]))
    assert "Temporarily unavailable" in box and "Remove" in box
    # other changes still save, with the held selection kept
    d = drafts.get_draft(engine, signed_in, view.id)
    kept = drafts.save_draft(engine, signed_in, view.id, keys[:8], expected_version=d.version)
    assert len(kept.selections) == 8 and kept.selections[0]["fixture_id"] == gone
    # ...but a new pick of an unoffered outcome is still refused
    new = next(o for o in snap.outcomes if o.fixture_id == extra)
    with pytest.raises(ValidationFailed):
        drafts.save_draft(engine, signed_in, view.id, [*keys[:8], {
            "fixture_id": extra, "market": str(new.market), "outcome": str(new.outcome)}],
            expected_version=kept.version)  # fmt: skip
    # and the held selection can never be confirmed
    rev = review_svc.review_portfolio(engine, signed_in, view.id)
    assert not rev.ready and rev.problems[0]["reason"] == "not_on_sheet"


def test_guest_draft_is_kept_and_explained(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4504)
    keys = _keys(keys_excluding(snap))
    service = _service(engine, view.id)
    meta = {k: callbacks._meta(snap.outcome(st.parse_key(k))) | {"label": k} for k in keys}
    s = {"selections": keys, "meta": meta, "fp": snap.fingerprint, "round_id": snap.round_id}
    o = snap.outcome(st.parse_key(keys[2]))
    _edition(engine, view, snap, changes={o.key: bump(o.market_probability)})
    service.backend.refresh()
    new = st.reconcile(service, s)
    assert new["selections"] == keys and len(new["notes"]) == 1 and new["notes"][0]["kept"]
    assert new["meta"][keys[2]]["odds"] != meta[keys[2]]["odds"]  # the latest price shown
    # the reducer flash says the predictions are kept
    _, flash = callbacks.apply_action(service, s, "dismiss_notes")
    assert flash is None  # dismissing is not a change


# ------------------------------------------------------------------ cutoff
def test_fixture_cutoff_is_labelled_and_enforced(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4505,
                                    first_kickoff_in=timedelta(minutes=10))  # fmt: skip
    service = _service(engine, view.id)
    rv = rolling_ui.context(service)
    first = snap.fixtures[0]
    assert rv.closed(first.fixture_id) and not rv.closed(snap.fixtures[-1].fixture_id)
    cards, _ = pages.fixture_list(service, snap, [], {}, _local, False, 1,
                                  **pages.list_context(service, snap))  # fmt: skip
    text = str(cards)
    assert "Closed" in text and "Selections close" in text
    o = next(x for x in snap.outcomes if x.fixture_id == first.fixture_id)
    s, flash = callbacks.apply_action(service, {}, "pick", key_str(o.key))
    assert flash and "closed" in flash["text"] and not s["selections"]
    assert rv.problem(key_str(o.key)) == rolling_ui.CLOSED


def test_held_match_is_replaced_not_duplicated(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4506)
    keys = _keys(keys_excluding(snap))
    held = snap.outcome(st.parse_key(keys[0]))
    service = _service(engine, view.id)
    s = st.reconcile(service, {"selections": keys, "fp": snap.fingerprint,
                               "round_id": snap.round_id, "meta": {}})  # fmt: skip
    # the held outcome becomes ineligible, its match stays offered
    ineligible = {held.key: 0.999}
    _edition(engine, view, snap, changes=ineligible)
    service.backend.refresh()
    s = st.reconcile(service, s)
    assert keys[0] in s["selections"]
    latest = rolling_ui.context(service).snap
    rest = service.outcomes_for(latest, [k for k in s["selections"] if k != keys[0]])
    blocks = selection_blocks(rest, latest.outcomes, latest.snapshot_at, latest.config)
    other = next(x for x in latest.outcomes if x.fixture_id == held.fixture_id
                 and x.key != held.key and blocks.get(x.key) is None)  # fmt: skip
    s2, flash = callbacks.apply_action(service, s, "pick", key_str(other.key))
    assert flash["kind"] == "confirm", flash
    assert s2["selections"] == s["selections"]  # asked first
    s3, flash = callbacks.apply_action(service, s, "replace", key_str(other.key))
    assert keys[0] not in s3["selections"] and key_str(other.key) in s3["selections"]
    assert len(s3["selections"]) == 9 and flash["text"].startswith("Replaced")
    fresh = next(x for x in rolling_ui.context(service).snap.outcomes
                 if x.fixture_id not in {st.parse_key(k)[0] for k in keys})  # fmt: skip
    _, flash = callbacks.apply_action(service, s, "pick", key_str(fresh.key))
    assert "nine predictions" in flash["text"]  # the held one keeps its place


# ------------------------------------------------------------------ review and confirmation
def test_review_digests_and_changed_values_name_the_matches(engine, op, signed_in):
    view, snap, _ = publish_rolling(engine, op, seed=4507)
    keys = keys_excluding(snap)
    d = save(engine, signed_in, view, keys)
    service = _service(engine, view.id)
    s = persist.hydrate(service, {})
    page = pages.review(service, snap, s["selections"], service.availability("live"), s, _local)
    tree = str(page)
    rev = review_svc.review_portfolio(engine, signed_in, view.id)
    assert str(list(rev.digests)) in tree.replace("'", "'")  # the digests the page sends
    assert "Basis" in tree and "Submit final portfolio" in tree and view.code not in tree
    assert "replace" not in pages.ROLLING_FOOTER.lower().replace("cannot be replaced", "")
    seen = list(rev.digests)
    # a price moves after the participant reviewed: refused, matches named, nothing written
    o = snap.outcome((keys[3]["fixture_id"], keys[3]["market"], keys[3]["outcome"]))
    _edition(engine, view, snap, changes={o.key: bump(o.market_probability)})
    service.backend.refresh()
    s = persist.hydrate(service, s)
    new, flash = persist.confirm(service, s, reviewed=seen)
    assert flash["kind"] == "warn" and "Affected:" in flash["text"]
    assert snap.fixture(o.fixture_id).home in flash["text"] and new["review_rev"] == 1
    assert entries.get_entry(engine, signed_in, view.id).version == 0
    # after reviewing again the confirmation goes through with the latest values
    again = list(review_svc.review_portfolio(engine, signed_in, view.id).digests)
    done, flash = persist.confirm(service, new, reviewed=again)
    assert flash["kind"] == "ok" and done["submitted"] and done["submitted"]["rolling"]
    sub = entries.get_entry(engine, signed_in, view.id).current
    assert {(x["fixture_id"], x["market"], x["outcome"]) for x in sub.selections} == {
        (k["fixture_id"], k["market"], k["outcome"]) for k in keys}  # fmt: skip
    assert d.version >= 1


def test_review_lists_problems_and_blocks_submission(engine, op, signed_in):
    view, snap, _ = publish_rolling(engine, op, seed=4508)
    keys = keys_excluding(snap)
    save(engine, signed_in, view, keys)
    service = _service(engine, view.id)
    # every price observed seven hours ago: the review says so and cannot submit
    _edition(engine, view, snap, observed=now_of(engine) - timedelta(hours=7))
    service.backend.refresh()
    s = persist.hydrate(service, {})
    page = str(pages.review(service, service.live(), s["selections"],
                            service.availability("live"), s, _local))  # fmt: skip
    assert "Not ready to submit" in page and "Price updating" in page
    rv = rolling_ui.context(service)
    assert rv.availability.pause_reason == "stale"
    assert "Prices are being updated" in str(pages.pause_ribbon(rv, service.availability("live")))


# ------------------------------------------------------------------ Your View and Match Lab
def test_your_view_keeps_the_saved_absolute_estimate(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4509)
    fx = next(f for f in snap.fixtures if f.estimated_goals is not None)
    h, a = (round(x, 2) for x in fx.estimated_goals)
    key = lab_context.frozen_key(snap.round_id, fx.fixture_id)
    state = lab.new_state()
    state["manual"]["home"] = 0.30
    # saved against an earlier baseline (another edition's estimate)
    stamp = f"1.1|{fx.fixture_id}|{h - 0.10:.2f}|{a:.2f}"
    store = {key: state, lab.CONTEXT_KEY: {key: stamp}}
    got = integration.personal_probabilities(None, snap, store, rolling=True)
    want = gm.markets(round(h - 0.10 + 0.30, 2), a)
    o = next(x for x in snap.outcomes if x.fixture_id == fx.fixture_id and str(x.market) == "1X2")
    assert got[o.key] == pytest.approx(float(want[lab.OUTCOME_KEY[gm_outcome(o)]]))
    # historical rule: another baseline is never applied
    assert integration.personal_probabilities(None, snap, store) == {}
    # research continuity: a research view carries when there is no round view
    research = {str(fx.fixture_id): state, lab.CONTEXT_KEY: {str(fx.fixture_id): stamp}}
    assert integration.personal_probabilities(None, snap, research, rolling=True)[o.key] == \
        got[o.key]  # fmt: skip


def gm_outcome(o):
    from diski9.api_football.markets import Outcome

    return Outcome(str(o.outcome))


def test_match_lab_follows_the_latest_edition(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=4510)
    service = _service(engine, view.id)
    fid = snap.fixtures[1].fixture_id
    target = {"fixture": fid, "ctx": "challenge", "round": snap.round_id,
              "fp": snap.fingerprint, "latest": True}  # fmt: skip
    data = SimpleNamespace(detail=lambda f: ({"fixture": {"id": f}, "goal_model": {
        "available": False, "message": "none"}}, None, {}), snapshot=lambda: SimpleNamespace(
        cache_calculated_at=None))  # fmt: skip
    _edition(engine, view, snap, drop={snap.fixtures[0].fixture_id})
    service.backend.refresh()
    lc, problem = lab_context.resolve_target(service, data, target)  # an older edition's link
    assert problem is None and lc.kind == "round"  # no frozen/latest choice: the round
    assert lc.r["_context"]["rolling"] and lc.r.get("_preserve")
    # a universe fixture the latest edition dropped still opens, with its published baseline
    gone = dict(target, fixture=snap.fixtures[0].fixture_id)
    lc2, problem2 = lab_context.resolve_target(service, data, gone)
    assert problem2 is None and lc2.kind == "round"


def test_selection_order_unchanged_for_historical_drafts(engine, op):
    # historical rounds: a changed snapshot still takes a changed pick out (unchanged rule)
    v, snap = publish_dev(engine, op, deadline_in=timedelta(hours=3), seed=4511)
    service = _service(engine, v.id)
    keys = _keys(keys_excluding(snap))
    o = snap.outcome(st.parse_key(keys[0]))
    meta = {keys[0]: {"odds": "9.99", "p": repr(o.market_probability), "label": "x"}}
    other = reprice(snap, snap.snapshot_at, changes={o.key: bump(o.market_probability)})
    assert other.fingerprint != snap.fingerprint
    kept, notes = st.migrate_draft(service, {"selections": keys, "meta": meta}, other)
    assert keys[0] not in kept and notes and not notes[0].get("kept")


def test_match_lab_wording_for_rolling_and_historical_contexts():
    from datetime import UTC, datetime

    data = SimpleNamespace(local=lambda dt: "Sun 10:00", tz_label="SAST")
    at = datetime(2026, 11, 29, 8, tzinfo=UTC)
    rolling = {"_context": {"kind": "round", "round": "DEV-X", "frozen_at": at, "rolling": True},
               "cutoff": at}  # fmt: skip
    text = str(lab.context_line(rolling, data))
    assert "Prices updated" in text and "DEV-X" not in text and "Frozen" not in text
    assert "latest published" in lab.statistics_note(rolling, SimpleNamespace(
        local=lambda dt: "x", tz_label="SAST"))  # fmt: skip
    frozen = {"_context": {"kind": "round", "round": "DEV-X", "frozen_at": at}, "cutoff": at}
    text = str(lab.context_line(frozen, data))
    assert "Frozen" in text and "DEV-X" in text  # historical rounds unchanged
