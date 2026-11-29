"""Phase 8 R5 on real PostgreSQL (record §15.39): integrated verification of a rolling
round's fixture universe and availability, and of the portfolio across editions,
with the Credit Recovery tracker reconciled with the Portfolio Analyser throughout and
never showing an estimate for a draft that cannot be submitted now.

Membership is frozen at publication; prices and eligibility are not."""

from __future__ import annotations

import dataclasses
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest
from rolling_helpers import bump, keys_excluding, now_of, publish_rolling
from svc_helpers import principal
from test_backend_phase8_cp3a5 import research_kickoff
from test_backend_phase8_r4c import FixedBackend, _edition, _keys, _local, _service
from test_backend_phase8_r4d import _analyser, _gauge, _tracker

from diski9.app.challenge import callbacks, pages, persist, rolling_ui
from diski9.app.challenge import components as c
from diski9.app.challenge import state as st
from diski9.app.challenge.service import ChallengeService, key_str
from diski9.backend.services import entries
from diski9.backend.services import review as review_svc
from diski9.challenge import analysis as pa


@pytest.fixture(scope="module")
def op(engine):
    return principal(engine, role="operator")


def _reconciled(service, snap, keys, source="market", personal=None) -> str:
    """The tracker's figure, asserted equal to the Analyser's on the same edition."""
    value, _ = _gauge(_tracker(service, snap, keys, source, personal))
    port = service.portfolio(snap, keys)
    assert port is not None, "expected a complete, valid portfolio"
    implied = pages.implied_for(snap, port.selections) if source == "personal" else None
    ev = pa.evaluate_with(port, pa.probability_for(source, personal, implied))
    assert value == c.pct(ev.p_recover, 1), (source, value)
    assert value in _analyser(service, snap, keys, source, personal)
    return value


def _neutral(service, snap, keys, source="market") -> str:
    text = _tracker(service, snap, keys, source)
    value, fill = _gauge(text)
    assert value == "—" and fill is None, value
    return text


def _including(snap, keys, fid) -> list[dict]:
    """``keys`` (a valid portfolio) with one pick on fixture ``fid``: if none is there,
    a pick of the same bucket is exchanged for one of ``fid``'s outcomes (still valid)."""
    if any(k["fixture_id"] == fid for k in keys):
        return keys
    cfg = snap.config
    for o in (o for o in snap.outcomes if o.fixture_id == fid):
        for i, k in enumerate(keys):
            ko = snap.outcome((k["fixture_id"], k["market"], k["outcome"]))
            if cfg.classify(ko.market_probability) != cfg.classify(o.market_probability):
                continue
            trial = [*keys[:i], {"fixture_id": o.fixture_id, "market": str(o.market),
                                 "outcome": str(o.outcome)}, *keys[i + 1:]]  # fmt: skip
            used = [snap.outcome((t["fixture_id"], t["market"], t["outcome"])) for t in trial]
            if len({u.fixture_id for u in used}) == 9 and validate(snap, used):
                return trial
    raise AssertionError("no valid portfolio with that fixture")


def validate(snap, outcomes) -> bool:
    from diski9.challenge.structured import portfolio_progress

    return portfolio_progress(outcomes, snap.snapshot_at, snap.config,
                              pool=snap.outcomes).is_complete  # fmt: skip


# ------------------------------------------------------------------ tracker validity
def test_tracker_never_estimates_a_draft_that_cannot_be_submitted(engine, op):
    view, snap, _ = publish_rolling(engine, op, seed=5101,
                                    first_kickoff_in=timedelta(minutes=40))  # fmt: skip
    first = snap.fixtures[0]  # open now (cutoff in 25 minutes); always one of the picks
    keys = _keys(_including(snap, keys_excluding(snap), first.fixture_id))
    assert any(st.parse_key(k)[0] == first.fixture_id for k in keys)
    service = _service(engine, view.id)
    _reconciled(service, snap, keys)
    for source in ("market", "personal"):
        _reconciled(service, snap, keys, source, {} if source == "personal" else None)
    # (1) price updating: every price observed seven hours ago - not submittable now
    _edition(engine, view, snap, observed=now_of(engine) - timedelta(hours=7))
    service.backend.refresh()
    stale = rolling_ui.context(service).snap
    text = _neutral(service, stale, keys)
    assert "Not submittable now: 9 of your predictions need attention" in text
    assert "Needs attention" in text and "Price updating" in text
    # the Analyser keeps its analysis of the same picks (an analysis, not a submission)
    assert service.portfolio(stale, keys) is not None
    # a fresh edition: the estimate returns, reconciled
    _edition(engine, view, snap)
    service.backend.refresh()
    fresh = rolling_ui.context(service).snap
    _reconciled(service, fresh, keys)
    # (2) temporarily unavailable: one pick's match is not offered
    held = st.parse_key(next(k for k in keys if st.parse_key(k)[0] != first.fixture_id))
    _edition(engine, view, snap, drop={held[0]})
    service.backend.refresh()
    gone = rolling_ui.context(service).snap
    text = _neutral(service, gone, keys)
    assert "Not submittable now: 1 of your predictions needs attention" in text
    assert "Temporarily unavailable" in text
    # ... and it recovers
    _edition(engine, view, snap)
    service.backend.refresh()
    back = rolling_ui.context(service).snap
    _reconciled(service, back, keys)
    # (3) a held pick passes its cutoff: the first match closes 15 minutes before kick-off
    later = _service(engine, view.id, now=first.kickoff - timedelta(minutes=10))
    rv = rolling_ui.context(later)
    assert rv.closed(first.fixture_id) and service.portfolio(rv.snap, keys) is not None
    text = _neutral(later, rv.snap, keys)  # a valid 4/3/2, yet no estimate
    assert "Not submittable now: 1 of your predictions needs attention" in text
    assert "Closed" in text
    # an incomplete draft keeps the original neutral message
    assert c.RECOVERY_PENDING in _neutral(service, back, keys[:8])


def test_historical_round_tracker_is_unchanged(engine, op):
    from svc_helpers import publish_dev

    v, snap = publish_dev(engine, op, deadline_in=timedelta(hours=3), seed=5102)
    service = _service(engine, v.id)
    keys = _keys(keys_excluding(snap))
    assert pages._unsubmittable(service, snap, keys) == 0
    _reconciled(service, snap, keys)


# ------------------------------------------------------------------ fixture universe
class ResearchData(SimpleNamespace):
    """Research rows (the Screener's) for given fixtures; no provider, no model fit."""

    def filtered(self, *a):
        return self.rows

    def row(self, *a):
        return {}


def _research_row(fid, kickoff, home="Research FC", away="Outside United"):
    return {"fixture": {"id": fid, "kickoff": kickoff.isoformat(), "home": home,
                        "away": away, "competition": "Premier League"}}  # fmt: skip


def test_universe_membership_is_frozen_and_eligibility_is_not(engine, op, monkeypatch):
    """Unpriced at publication, unavailable then recovered, and a fixture outside the
    published universe appearing later: each shown once, in the right state; only
    universe fixtures with an eligible offer in the latest edition are selectable."""

    def unpriced(full):  # one universe fixture without any offer at publication
        last = full.fixtures[-1].fixture_id
        return dataclasses.replace(full, outcomes=tuple(o for o in full.outcomes
                                                        if o.fixture_id != last))  # fmt: skip

    full = None

    def keep_full(s):
        nonlocal full
        full = s
        return unpriced(s)

    monkeypatch.setattr(pages, "FIXTURES_PER_PAGE", 100)  # every card on one page
    view, snap, _ = publish_rolling(engine, op, seed=5103, transform=keep_full)
    late = full.fixtures[-1]
    assert late.fixture_id in {f.fixture_id for f in snap.fixtures}
    assert not any(o.fixture_id == late.fixture_id for o in snap.outcomes)
    # the research-only match is inside the current research week at any start time
    # (record §15.67): dropped.kickoff + 5 min is next week every Sunday from about 20:55
    # SAST; the CP3A-5 helper, waiting for Monday in the week's last minutes
    wait, outside_kickoff = research_kickoff(now_of(engine))
    if wait:
        time.sleep(wait)
    now = now_of(engine)
    dropped = snap.fixtures[1]
    outside_id = 990_000_000 + dropped.fixture_id % 1000
    data = ResearchData(clock=lambda: now, rows=[
        _research_row(dropped.fixture_id, dropped.kickoff, dropped.home, dropped.away),
        _research_row(outside_id, outside_kickoff),
    ])  # fmt: skip
    service = ChallengeService(data, backend=FixedBackend(engine, view.id))

    def listed(service):
        latest = rolling_ui.context(service).snap
        cards, _ = pages.fixture_list(service, latest, [], {}, _local, False, 1,
                                      **pages.list_context(service, latest))  # fmt: skip
        return latest, str(cards)

    # publication: the unpriced member is listed as not currently eligible, once
    latest, text = listed(service)
    assert text.count(late.home) == 1 and "Not currently eligible" in text
    assert text.count("Outside United") == 1 and "Research only" in text
    # a later edition no longer prices a published fixture: still a challenge match,
    # never also a research-only row
    _edition(engine, view, snap, drop={dropped.fixture_id})
    service.backend.refresh()
    latest, text = listed(service)
    assert dropped.fixture_id not in {f.fixture_id for f in latest.fixtures}
    assert text.count(f"{dropped.home} v {dropped.away}") + text.count(dropped.home) >= 1
    assert text.count(dropped.home) == 1, "listed twice (challenge and research only)"
    o = next(x for x in snap.outcomes if x.fixture_id == dropped.fixture_id)
    s, flash = callbacks.apply_action(service, {}, "pick", key_str(o.key))
    assert not s.get("selections") and flash, flash
    # the unpriced member gains offers and the dropped fixture recovers
    priced = dataclasses.replace(snap, outcomes=full.outcomes)
    _edition(engine, view, priced)
    service.backend.refresh()
    latest, text = listed(service)
    for fx in (late, dropped):
        oo = next(x for x in latest.outcomes if x.fixture_id == fx.fixture_id)
        s, flash = callbacks.apply_action(service, {}, "pick", key_str(oo.key))
        assert s["selections"] == [key_str(oo.key)], (fx.home, flash)
    # the fixture outside the universe stays research only and is never selectable
    assert text.count("Outside United") == 1
    assert outside_id not in {f.fixture_id for f in latest.fixtures}
    s, flash = callbacks.apply_action(service, {}, "pick", f"{outside_id}|1X2|HOME")
    assert not s.get("selections")


# ------------------------------------------------------------------ integrated portfolio
def test_portfolio_across_editions_review_confirmation_and_immutability(engine, op,
                                                                        monkeypatch):  # fmt: skip
    p = principal(engine)
    monkeypatch.setattr(persist, "participant", lambda service: p)
    monkeypatch.setattr(persist, "_owner", lambda: "owner-r5")
    view, snap, _ = publish_rolling(engine, op, seed=5104)
    cfg = snap.config
    keys = keys_excluding(snap)
    ks = _keys(keys)
    from rolling_helpers import save

    save(engine, p, view, keys)
    service = _service(engine, view.id)
    s = persist.hydrate(service, {})
    assert s["selections"] == ks
    first = _reconciled(service, snap, ks)
    # edition 2: a price moves within its bucket - draft kept, tracker follows, reconciled
    o = snap.outcome(st.parse_key(ks[0]))
    p2 = bump(o.market_probability, 0.01)
    assert cfg.classify(p2) == cfg.classify(o.market_probability)
    _edition(engine, view, snap, changes={o.key: p2})
    service.backend.refresh()
    s = persist.hydrate(service, s)
    e2 = rolling_ui.context(service).snap
    assert s["selections"] == ks and any(n.get("kept") for n in s.get("notes", []))
    second = _reconciled(service, e2, ks)
    assert second != first or e2.outcome(o.key).reference_odds == o.reference_odds
    # review, then a price moves before submitting: refused, nothing written
    seen = list(review_svc.review_portfolio(engine, p, view.id).digests)
    o3 = snap.outcome(st.parse_key(ks[5]))
    p3 = bump(o3.market_probability, 0.01)
    assert cfg.classify(p3) == cfg.classify(o3.market_probability)
    _edition(engine, view, e2, changes={o3.key: p3})
    service.backend.refresh()
    s = persist.hydrate(service, s)
    e3 = rolling_ui.context(service).snap
    _reconciled(service, e3, ks)
    new, flash = persist.confirm(service, s, reviewed=seen)
    assert flash["kind"] == "warn" and "Affected:" in flash["text"]
    assert entries.get_entry(engine, p, view.id).version == 0
    # reviewed again: submitted with the latest edition's values
    again = list(review_svc.review_portfolio(engine, p, view.id).digests)
    done, flash = persist.confirm(service, new, reviewed=again)
    assert flash["kind"] == "ok" and done["submitted"]["rolling"]
    sub = entries.get_entry(engine, p, view.id).current
    before = [dict(x) for x in sub.selections]
    copied = {(x["fixture_id"], x["market"], x["outcome"]): x for x in before}
    for k in ks:
        lo = e3.outcome(st.parse_key(k))
        x = copied[lo.key]
        assert float(x["market_prob"]) == pytest.approx(lo.market_probability, abs=1e-12)
    # the submitted portfolio's recovery equals the Analyser on the submitted values
    port = service.portfolio(e3, ks)
    submitted_p = pa.evaluate_with(port, pa.market_probability).p_recover
    # edition 4 after submission: the submission never changes
    changes = {key: bump(x["market_prob"] if isinstance(x["market_prob"], float)
                         else float(x["market_prob"]), 0.01)
               for key, x in copied.items()}  # fmt: skip
    _edition(engine, view, e3, changes=changes)
    service.backend.refresh()
    assert [dict(x) for x in entries.get_entry(engine, p, view.id).current.selections] == before
    e4 = rolling_ui.context(service).snap
    assert e4.fingerprint != e3.fingerprint
    assert pa.evaluate_with(service.portfolio(e3, ks), pa.market_probability).p_recover == \
        submitted_p  # fmt: skip


def test_no_estimate_when_rolling_availability_cannot_be_read(engine, op, monkeypatch):
    """A failed read of the round (the backend records it as an error) or an
    exception while reading the rolling view: the tracker shows no recovery estimate
    and no error; the review and confirmation services keep enforcing every rule."""
    view, snap, _ = publish_rolling(engine, op, seed=5105)
    keys = _keys(keys_excluding(snap))
    service = _service(engine, view.id)
    _reconciled(service, snap, keys)  # readable: the Analyser's figure
    b = service.backend
    # (1) the latest read failed and the round's record is unknown to this backend
    monkeypatch.setattr(b, "published", lambda: None)
    b.error = True
    b._views.clear()
    text = _neutral(service, snap, keys)
    assert pages.AVAILABILITY_UNKNOWN in text
    # (2) the record is known, but the latest read failed: availability may be stale
    b._views[view.code] = view
    assert pages.AVAILABILITY_UNKNOWN in _neutral(service, snap, keys)
    # (3) reading the rolling view raises
    b.error = False

    def broken(*a, **k):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(rolling_ui, "context", broken)
    assert pages.AVAILABILITY_UNKNOWN in _neutral(service, snap, keys)
    # a historical round with a known record keeps its estimate when a read fails
    monkeypatch.undo()
    from svc_helpers import publish_dev

    hv, hsnap = publish_dev(engine, op, deadline_in=timedelta(hours=3), seed=5106)
    hs = _service(engine, hv.id)
    hs.backend.published()  # its record is known
    hk = _keys(keys_excluding(hsnap))
    monkeypatch.setattr(hs.backend, "published", lambda: None)
    hs.backend.error = True
    value, _ = _gauge(_tracker(hs, hsnap, hk, "market"))
    assert value != "—"
