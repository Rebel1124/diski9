"""Phase 8 R4-A / R4-B (record §15.29): the participation state resolver, the fixed
Monday–Sunday research week, Home's two cards and actions, the client-side
countdown, and the unified fixture list (no universe selector, no Research only
toggle).

States are tested with stub backends (the shapes of the real round records). Real
PostgreSQL rounds, including rolling-entry pause reasons from actual editions, are in
tests/backend/test_backend_phase8_r4ab.py; the browser journey and screenshots are
at the end of this file."""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import threading
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from dash import no_update

from diski9.app.challenge import home, pages
from diski9.app.challenge.service import ChallengeService

from .test_app import data, populated  # noqa: F401  (fixtures)
from .test_challenge_ui import jtext
from .test_phase8_cp3a1 import _app, _named

SAST = home.SAST
# Wednesday 25 Nov 2026, 12:00 SAST (10:00 UTC): preparation
WED = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)
FRI_0700 = datetime(2026, 11, 27, 5, 0, tzinfo=UTC)  # Friday 07:00 SAST
FRI_0800 = datetime(2026, 11, 27, 6, 0, tzinfo=UTC)  # the publication target
SAT = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)  # Saturday 12:00 SAST
SUN_1400 = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)  # Sunday 14:00 SAST: the close


def local(dt, fmt="%a %d %b, %H:%M"):
    return dt.astimezone(SAST).strftime(fmt)


def view(status="open", *, deadline=SUN_1400, rules=None, start=None, end=None, **kw):
    start = start or datetime(2026, 11, 26, 22, 0, tzinfo=UTC)  # Friday 00:00 SAST
    end = end or datetime(2026, 11, 29, 22, 0, tzinfo=UTC)  # Monday 00:00 SAST
    base = {"id": "r1", "code": "2026-W48", "status": status, "window_start_at": start,
            "window_end_at": end, "deadline_at": deadline, "snapshot_at": FRI_0800,
            "is_development": False, "rules_version": rules}  # fmt: skip
    return SimpleNamespace(**{**base, **kw})


class Snap:
    snapshot_at = FRI_0800
    config = None

    def opening_report(self, config):
        return SimpleNamespace(eligible_fixtures=17)


def svc(found=None, *, now=SAT, error=False):
    backend = SimpleNamespace(published=lambda: found, error=error, engine=None,
                              show_development=False)  # fmt: skip
    return SimpleNamespace(backend=backend, now=lambda: now)


def avail(feasible=True, if_fresh=True, fixtures=14):
    from diski9.backend.services.editions import Availability

    return Availability(SAT, 40, fixtures, feasible, {}, feasible or if_fresh)


def status(v=None, *, now=SAT, target=None, submitted=False, av=None, error=False, calls=None):
    found = (v, Snap()) if v is not None else None
    timing = (now, target) if target is not None else None

    def availability_fn(b, rv):
        if calls is not None:
            calls.append(rv.id)
        return av

    return home.challenge_status(svc(found, now=now, error=error), local,
                                 target_fn=lambda b: timing, championship=False,
                                 submitted=submitted, availability_fn=availability_fn)  # fmt: skip


# ------------------------------------------------------------------ research week
def test_research_week_is_a_fixed_monday_to_monday_sast_calendar_week():
    mon = datetime(2026, 11, 23, 0, 0, tzinfo=SAST)
    for now in (mon, WED, FRI_0800, SAT, datetime(2026, 11, 29, 23, 59, 59, tzinfo=SAST)):
        assert home.research_week(now) == (mon, mon + timedelta(days=7)), now
    nxt = datetime(2026, 11, 30, 0, 0, tzinfo=SAST)  # the exclusive end starts a new week
    assert home.research_week(nxt) == (nxt, nxt + timedelta(days=7))
    # an instant before Monday 00:00 SAST that is still Sunday in UTC is the old week
    assert home.research_week(nxt - timedelta(microseconds=1))[0] == mon
    # not a rolling seven days: on Saturday, the week still ends on Monday
    assert home.research_week(SAT)[1] - SAT < timedelta(days=2)


def test_upcoming_fixtures_of_the_week_exclude_started_and_next_week():
    end = home.research_week(SAT)[1]
    assert home.in_research_week(SAT + timedelta(minutes=1), SAT)
    assert not home.in_research_week(SAT, SAT)  # kicked off: removed
    assert not home.in_research_week(SAT - timedelta(hours=1), SAT)
    assert home.in_research_week(end - timedelta(seconds=1), SAT)
    assert not home.in_research_week(end, SAT)  # Monday 00:00 SAST belongs to next week


# ------------------------------------------------------------------ the state matrix
def test_preparation_scheduled_awaiting_and_no_challenge_from_the_schedule():
    st = status(now=WED, target=FRI_0800)
    assert (st.state, st.target, st.countdown) == (home.PREPARATION, FRI_0800, "upcoming")
    assert st.message == "Next challenge scheduled to open Friday at 08:00 SAST."
    st = status(now=FRI_0700, target=FRI_0800)
    assert (st.state, st.countdown) == (home.SCHEDULED, "upcoming")
    assert st.message == "This weekend's challenge is scheduled to open at 08:00 SAST."
    # past the scheduled time, nothing published: never "open", never assumed
    late = status(now=FRI_0800 + timedelta(minutes=20), target=FRI_0800)
    assert (late.state, late.countdown, late.message) == (home.SCHEDULED, None, home.MSG_AWAITING)
    gone = status(now=SAT, target=FRI_0800)
    assert (gone.state, gone.message, gone.reason) == (home.NONE, home.MSG_NONE, None)
    for st in (late, gone):
        assert not home.builder_list_shown(st)


def test_a_historical_round_keeps_its_own_rules_and_frozen_snapshot():
    calls = []
    st = status(view(rules="settle/v1"), calls=calls)
    assert st.state == home.OPEN and not st.rolling and calls == []  # no edition logic
    assert st.available == 17 and st.target == SUN_1400 and st.countdown == "open"
    assert st.message == "Open until Sunday at 14:00 SAST — 17 matches available."
    assert home.builder_list_shown(st)


def test_a_rolling_round_follows_its_latest_edition_pause_reasons():
    calls = []
    rv = view(rules="rolling/v1")
    st = status(rv, av=avail(fixtures=14), calls=calls)
    assert st.state == home.OPEN and st.rolling and st.available == 14 and calls == ["r1"]
    stale = status(rv, av=avail(feasible=False, if_fresh=True))
    assert (stale.state, stale.message) == (home.STALE, home.MSG_STALE)
    few = status(rv, av=avail(feasible=False, if_fresh=False))
    assert (few.state, few.message) == (home.INSUFFICIENT, home.MSG_INSUFFICIENT)
    for st in (stale, few):  # the draft is never hidden while paused
        assert home.builder_list_shown(st) and st.countdown is None
    broken = status(rv, av=None)  # availability unreadable: never "open"
    assert broken.state == home.UNAVAILABLE and broken.message == home.MSG_DATA_ERROR


def test_open_wording_on_closing_day_and_submitted_and_closed():
    rv = view(rules="rolling/v1")
    sun = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)  # Sunday 11:00 SAST
    st = status(rv, now=sun, av=avail(fixtures=1))
    assert st.message == "Closes today at 14:00 SAST — 1 match still available."
    sub = status(rv, submitted=True, av=avail())
    assert (sub.state, sub.message, sub.countdown) == (home.SUBMITTED, home.MSG_SUBMITTED, None)
    for closed in (status(view(deadline=SAT - timedelta(minutes=1))), status(view("locked")),
                   status(view("settling"))):  # fmt: skip
        assert closed.state == home.CLOSED and closed.message == home.MSG_CLOSED
        assert not home.builder_list_shown(closed) and closed.countdown is None
    # the backend enforces the close; the resolver never reports "open" at the deadline
    assert status(view(deadline=SAT)).state == home.CLOSED


def test_a_previous_weeks_round_never_sets_this_weeks_state():
    """Separate research week and round lifecycle: last week's round, still settling on
    Wednesday, leaves Home in this week's preparation state."""
    last = view("settling", start=datetime(2026, 11, 19, 22, 0, tzinfo=UTC),
                end=datetime(2026, 11, 22, 22, 0, tzinfo=UTC))  # fmt: skip
    st = status(last, now=WED, target=FRI_0800)
    assert st.state == home.PREPARATION and st.round_code is None
    # a final round of this week is not current either: the schedule decides
    assert status(view("final"), now=SAT, target=FRI_0800).state == home.NONE


def test_technical_failures_are_temporary_unavailability_never_no_challenge():
    assert status(error=True).state == home.UNAVAILABLE
    st = status(None, target=None)  # the schedule could not be read
    assert st.state == home.UNAVAILABLE and st.message == home.MSG_DATA_ERROR


def test_prototype_mode_reports_no_challenge_with_a_verified_reason(data):  # noqa: F811
    st = home.challenge_status(ChallengeService(data), data.local)
    assert st.state == home.NONE and st.reason == "Not enough eligible fixtures"


# ------------------------------------------------------------------ countdown
@pytest.mark.parametrize(("left", "kind", "text", "tone"), [
    (timedelta(days=2, hours=14, minutes=32), "upcoming", "Scheduled to open in 2d 14h 32m",
     "upcoming"),
    (timedelta(days=1, hours=8, minutes=24), "open", "Time remaining: 1d 08h 24m", "open"),
    (timedelta(hours=2), "open", "Time remaining: 2h 00m", "open"),
    (timedelta(hours=1, minutes=24), "open", "Time remaining: 1h 24m", "open"),
    (timedelta(seconds=30), "open", "Time remaining: 1m", "open"),
    (timedelta(seconds=-5), "open", "Time remaining: 0m", "open"),
])  # fmt: skip
def test_countdown_wording_blue_before_opening_and_amber_while_open(left, kind, text, tone):
    """Owner, R4-B review: amber whenever open (no two-hour colour change)."""
    assert home.countdown_text(kind, left) == text
    assert home.countdown_tone(kind) == tone


def test_countdown_component_runs_in_the_browser_only():
    st = home.ChallengeStatus(home.OPEN, "m", target=SAT + timedelta(hours=1))
    line, store, timer = home.countdown(st, SAT)
    assert line.id == "pb-countdown-line" and "pb-cd-open" in line.className
    icon_, text = line.children  # a static outlined clock, then the text the browser updates
    assert "ic-clock" in icon_.className and "pb-cd-icon" in icon_.className
    assert text.id == "pb-countdown" and text.children == "Time remaining: 1h 00m"
    up = home.countdown(home.ChallengeStatus(home.PREPARATION, "m", target=SAT + timedelta(days=1)),
                        SAT)[0]  # fmt: skip
    assert "pb-cd-upcoming" in up.className and "ic-clock" in up.children[0].className
    assert store.data == {"kind": "open", "target_ms": int((SAT + timedelta(hours=1))
                          .timestamp() * 1000), "server_ms": int(SAT.timestamp() * 1000)}  # fmt: skip
    assert timer.interval == 60_000 and timer.disabled is False
    none = home.countdown(home.ChallengeStatus(home.CLOSED, "m"), SAT)
    assert none[0].hidden and none[1].data is None and none[2].disabled is True
    # the clientside function: one refresh per target, and the same wording rules
    js = home.COUNTDOWN_JS
    assert "d9Fired !== data.target_ms" in js and "3600" not in js  # no colour threshold
    assert "Scheduled to open in" in js and "Time remaining:" in js


def test_countdown_is_a_clientside_callback_and_refreshes_home_once(data):  # noqa: F811
    app = _app(data)
    key = next(k for k in app.callback_map if "pb-countdown.children" in k)
    cb = app.callback_map[key]
    assert "callback" not in cb  # clientside: no server request each minute
    assert cb["inputs"] == [{"id": "pb-tick", "property": "n_intervals"}]
    refresh = next(k for k, v in app.callback_map.items()
                   if any(i["id"] == "pb-refresh" for i in v["inputs"]))  # fmt: skip
    assert "pb-home.children" in refresh


def _clientside(code: str, now_ms: int, data_: dict, fired=None):
    """Run the countdown function in node with a fixed clock."""
    script = (
        f"const window = {{dash_clientside: {{no_update: '__nu__'}}, d9Fired: {json.dumps(fired)}}};"
        f"Date.now = () => {now_ms}; const f = {code};"
        f"console.log(JSON.stringify(f(1, {json.dumps(data_)})));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_countdown_function_in_javascript():
    t = int(SAT.timestamp() * 1000)
    d = {"kind": "open", "target_ms": t + 84 * 60_000, "server_ms": t}
    text, cls, refresh = _clientside(home.COUNTDOWN_JS, t, d)
    assert (text, cls, refresh) == (
        "Time remaining: 1h 24m",
        "pb-countdown-line pb-cd-open",
        "__nu__",
    )
    up = {"kind": "upcoming", "target_ms": t + (2 * 1440 + 14 * 60 + 32) * 60_000, "server_ms": t}
    assert _clientside(home.COUNTDOWN_JS, t, up)[:2] == [
        "Scheduled to open in 2d 14h 32m",
        "pb-countdown-line pb-cd-upcoming",
    ]
    past = {"kind": "open", "target_ms": t - 1000, "server_ms": t}
    assert _clientside(home.COUNTDOWN_JS, t, past)[2] == t - 1000  # one refresh ...
    assert _clientside(home.COUNTDOWN_JS, t, past, fired=t - 1000)[2] == "__nu__"  # ... only
    # the server's clock, not the browser's: a browser 3 hours fast still shows 1h 24m
    assert _clientside(home.COUNTDOWN_JS, t + 3 * 3600_000, d)[0] == "Time remaining: 1h 24m"


# ------------------------------------------------------------------ Home layout
def _home(st, now=SAT, **kw):  # noqa: D103
    return home.portfolio_home(SimpleNamespace(now=lambda: now), local, st, 23, **kw)


def test_home_always_shows_both_cards_and_no_toggle():
    for state in home.STATE_LABEL:
        tree = _home(home.ChallengeStatus(state, "Status line."))
        text = jtext(tree)
        assert "Learn & Research" in text and "Apply & Compete" in text, state
        assert "Monday\\u2013Thursday" in text and "Friday\\u2013Sunday" in text
        assert "23 matches to analyse this week" in text and "Analyse matches" in text
        assert "Training Ground" in text and "100 Credits. 9 Picks. 1 Challenge." in text
        assert "research-only" not in text and "Research only" not in text, state
        assert "European" not in text
        assert "Research available throughout the week." in text


def test_one_how_to_play_beneath_the_cards_in_every_state(data):  # noqa: F811
    """One permanent, collapsed How to play on Home in every state, after the two cards;
    the builder and its unavailable page no longer repeat it."""
    service = ChallengeService(data)
    rules = pages.home_rules(service, None)
    assert rules.className == "ch-details ch-howto" and rules.open is False
    for state in home.STATE_LABEL:
        tree = _home(home.ChallengeStatus(state, "m"), rules=rules)
        kids = [getattr(k, "className", "") for k in tree.children]
        assert kids.index("pb-rules") == kids.index(next(k for k in kids if "pb-cards" in k)) + 1
        assert jtext(tree).count("How to play") == 1, state
    demo = service.demo()
    built = pages.builder(service, demo, [], service.availability("demo"), {}, data.local)
    assert "How to play" not in jtext(built)
    from diski9.challenge.roundsheet import RoundAvailability, RoundStatus

    for status in (RoundStatus.LOCKED, RoundStatus.INSUFFICIENT):
        av = RoundAvailability(status, "t", "m", None)
        assert "How to play" not in jtext(pages.unavailable(service, None, "live", None, av,
                                                            data.local))  # fmt: skip
    # the route renders it on Home, and the probability methodology follows (research list)
    body = _named(_app(data), "route")("/", None, None, None, None)[0]
    assert jtext(body).count("How to play") == 1


def test_research_count_is_distinct_and_includes_challenge_fixtures(data):  # noqa: F811
    service = ChallengeService(data)
    rows = data.filtered("1X2", None, None, None, "overall", "kickoff_earliest", None)
    kicks = sorted(datetime.fromisoformat(r["fixture"]["kickoff"]) for r in rows)
    now = kicks[0] - timedelta(minutes=1)
    end = home.research_week(now)[1]
    research = {str(r["fixture"]["id"]) for r in rows
                if now < datetime.fromisoformat(r["fixture"]["kickoff"]) < end}  # fmt: skip
    assert pages.week_fixture_count(data, now) == len(research) > 0
    snap = service.demo()
    # a live challenge: one fixture shared with the research data, one only in the challenge
    shared = next(iter(research))
    k = now + timedelta(hours=2)
    live = dataclasses.replace(snap, kind="live", fixtures=(
        dataclasses.replace(snap.fixtures[0], fixture_id=int(shared), kickoff=k),
        dataclasses.replace(snap.fixtures[1], fixture_id=987654, kickoff=k),
        dataclasses.replace(snap.fixtures[2], fixture_id=987655, kickoff=now - timedelta(hours=1)),
    ))  # fmt: skip
    assert not live.is_demo
    assert pages.week_fixture_count(data, now, live) == len(research) + 1  # each once
    assert pages.week_fixture_count(data, now, snap) == len(research)  # never the demo


def test_a_previous_weekends_round_running_into_tuesday_is_not_current():
    """A historical weekend window ending on Tuesday (still settling on Monday) never
    sets the new research week's state."""
    mon = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)  # Monday 10:00 SAST
    last = view("settling", start=datetime(2026, 11, 26, 22, 0, tzinfo=UTC),
                end=datetime(2026, 12, 1, 22, 0, tzinfo=UTC), rules="settle/v1")  # fmt: skip
    st = status(last, now=mon, target=datetime(2026, 12, 4, 6, 0, tzinfo=UTC))
    assert st.state == home.PREPARATION and st.round_code is None
    # this week's own round (window from Friday) is current
    this = view("open", start=datetime(2026, 12, 3, 22, 0, tzinfo=UTC),
                end=datetime(2026, 12, 6, 22, 0, tzinfo=UTC),
                deadline=datetime(2026, 12, 6, 12, 0, tzinfo=UTC), rules="settle/v1")  # fmt: skip
    sat = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    assert status(this, now=sat).state == home.OPEN


def test_a_pick_updates_the_build_label_without_re_rendering_home(data):  # noqa: F811
    app = _app(data)
    label = _named(app, "home_action_label")
    service = ChallengeService(data)
    snap = service.demo()
    from diski9.app.challenge.service import key_str

    state = {"mode": "demo", "selections": [key_str(snap.outcomes[0].key)], "fp": snap.fingerprint}
    assert label(state, home.ACTION_BUILD) == home.ACTION_CONTINUE
    assert label(state, home.ACTION_CONTINUE) is no_update
    assert label({"mode": "demo"}, home.ACTION_CONTINUE) == home.ACTION_BUILD
    from diski9.app.challenge import callbacks

    # the Home signature ignores picks: only submission and demonstration mode
    assert callbacks.home_signature(state, None) == callbacks.home_signature(
        {**state, "selections": []}, None)  # fmt: skip


def test_compete_actions_match_what_the_participant_can_do():
    def actions(state, **kw):
        return [(getattr(a, "id", None), getattr(a, "href", None), a.children)
                for a in home.compete_actions(home.ChallengeStatus(state, "m"),
                                              kw.get("draft", False), kw.get("entered", False))]  # fmt: skip

    assert actions(home.OPEN) == [("pb-go", None, "Build your portfolio")]
    assert actions(home.OPEN, draft=True) == [("pb-go", None, "Continue your portfolio")]
    assert actions(home.SUBMITTED) == [(None, "/challenge/me", "View my portfolio")]
    assert actions(home.INSUFFICIENT) == [(None, "/leaderboards", "View leaderboard")]
    assert actions(home.STALE) == [] and actions(home.UNAVAILABLE) == []
    assert actions(home.CLOSED) == []
    assert actions(home.CLOSED, entered=True) == [(None, "/challenge/me", "My Challenge")]
    for state in (home.PREPARATION, home.SCHEDULED, home.NONE):
        assert actions(state) == [("pb-demo", None, "Try the demonstration round")]
    for state in home.STATE_LABEL:  # How to play is the one expander beneath the cards
        assert all(
            "How to play" not in str(a.children)
            for a in home.compete_actions(home.ChallengeStatus(state, "m"), False, False)
        )
    for state in home.STATE_LABEL:  # never a disabled button
        for a in home.compete_actions(home.ChallengeStatus(state, "m"), False, False):
            assert not getattr(a, "disabled", False)


def test_analyse_is_primary_except_while_the_challenge_is_open():
    def cls(state):
        card = home.learn_card(home.ChallengeStatus(state, "m"), 5)
        actions = next(k for k in card.children if getattr(k, "className", "") == "pb-actions")
        return next(b.className for b in actions.children if getattr(b, "id", "") ==
                    "pb-analyse")  # fmt: skip

    assert "primary" in cls(home.PREPARATION) and "ghost" in cls(home.OPEN)


def test_phone_order_puts_apply_and_compete_first_friday_to_sunday():
    st = home.ChallengeStatus(home.OPEN, "m")
    assert "compete-first" in _home(st, now=SAT).children[2].className
    assert "compete-first" in _home(st, now=FRI_0700).children[2].className
    assert "compete-first" not in _home(st, now=WED).children[2].className


def test_compete_card_facts_and_championship():
    st = home.ChallengeStatus(home.OPEN, "Open until Sunday at 14:00 SAST — 9 matches available.",
                              round_code="2026-W48", window=(FRI_0800, SUN_1400),
                              target=SUN_1400, championship="Championship Nov-26", counted=3,
                              required=10)  # fmt: skip
    text = jtext(home.compete_card(st, local, SAT))
    for words in ("Championship Nov-26", "3 of 10 rounds completed", "Open", "Fixtures",
                  "Time remaining: 1d 02h 00m", "9 matches available"):  # fmt: skip
        assert words in text
    assert "2026-W48" not in text  # no technical round code


# ------------------------------------------------------------------ callbacks
def test_layout_follows_the_participation_state_not_a_toggle(data):  # noqa: F811
    mode = _named(_app(data), "layout_mode")
    shown, hidden = {"display": "block"}, {"display": "none"}
    assert mode("/", "research") == (shown, "on-portfolio", hidden, hidden)
    assert mode("/", "builder") == (hidden, "", shown, hidden)
    assert mode("/", None) == (shown, "on-portfolio", hidden, hidden)  # research by default
    assert mode("/lab", "builder") == (hidden, "", hidden, shown)
    for path in ("/challenge/me", "/leaderboards", "/learn"):
        assert mode(path, "research")[0] == hidden and mode(path, "research")[2] == shown
    layout = _app(data).server.test_client().get("/_dash-layout").get_data(as_text=True)
    for gone in ('"research-only"', '"universe"', '"dates"', "All upcoming matches"):
        assert gone not in layout  # the selectors and the toggle are removed
    assert '"pb-mode"' in layout and '"pb-refresh"' in layout and '"research-week"' in layout


def test_route_home_and_list_mode_with_demo(data):  # noqa: F811
    app = _app(data)
    route = _named(app, "route")
    body, content, _, _, mounted, mode, sig = route("/", None, None, None, None)
    assert "Apply & Compete" in jtext(body) and mounted == "/"
    assert mode == "research" and sig == [False, None]  # no challenge: research list
    # the demonstration round, entered from Home, is played in the builder
    demo = _named(app, "enter_demo")(1, None)
    assert demo["mode"] == "demo"
    assert route("/", demo, None, None, None)[5] == "builder"
    refresh = _named(app, "refresh_home")
    from diski9.app.challenge import callbacks

    callbacks.ctx = SimpleNamespace(triggered_id="ch-session")
    try:
        assert refresh(None, None, "/", [False, None]) == (no_update,) * 3  # unchanged
        assert refresh(demo, None, "/", [False, None])[1] == "builder"
        assert refresh(demo, None, "/leaderboards", None) == (no_update,) * 3
    finally:
        from dash import ctx

        callbacks.ctx = ctx


# ------------------------------------------------------------------ unified list
def _demo_list(data, **kw):  # noqa: F811
    service = ChallengeService(data)
    snap = service.demo()
    return service, snap, pages.fixture_list(service, snap, [], kw.pop("filters", {}),
                                             data.local, False, 1, **kw)  # fmt: skip


def _research(snap, n=3):
    k0 = max(f.kickoff for f in snap.fixtures)
    return [{"id": 900000 + i, "league": "UEFA Champions League", "home": f"H{i}",
             "away": f"A{i}", "kickoff": k0 + timedelta(hours=i + 1)} for i in range(n)]  # fmt: skip


def test_research_only_fixtures_join_the_list_labelled_and_never_selectable(data):  # noqa: F811
    service = ChallengeService(data)
    snap = service.demo()
    research = _research(snap)
    cards, count = pages.fixture_list(service, snap, [], {}, data.local, False, 99,
                                      research=research)  # fmt: skip
    text = jtext(cards)
    assert "Research only" in text and "UEFA Champions League" in text and "H2 v A2" in text
    assert "research only" in count
    tags = [c for c in cards if "ch-fx-research" in str(getattr(c, "className", ""))]
    assert len(tags) == 3
    # the challenge's own fixtures come first; research-only follow, by kickoff
    full, _ = pages.fixture_list(service, snap, [], {}, data.local, False, 1, research=research)
    assert "Research only" not in jtext(full)  # page 1 holds challenge fixtures only
    for card in tags:  # no outcome buttons: nothing selectable
        assert '"t": "pick"' not in json.dumps(card.to_plotly_json(), default=str)
        assert "ctx=research" in jtext(card)
    # outcome filters (market, bucket, availability, probability) show offers only
    for f in ({"market": "1X2"}, {"available": True}, {"mmp": 40}):
        cards, _ = pages.fixture_list(service, snap, [], f, data.local, False, 99,
                                      research=research)  # fmt: skip
        assert "Research only" not in jtext(cards), f
    # team and league filters apply to them like any fixture
    cards, _ = pages.fixture_list(service, snap, [], {"search": "h1"}, data.local, False, 1,
                                  research=research)  # fmt: skip
    assert "H1 v A1" in jtext(cards) and "H2 v A2" not in jtext(cards)


def test_challenge_fixtures_first_and_started_fixtures_leave_the_list(data):  # noqa: F811
    service = ChallengeService(data)
    snap = service.demo()
    kicks = sorted(f.kickoff for f in snap.fixtures)
    now = kicks[2]  # the first three have kicked off
    cards, count = pages.fixture_list(service, snap, [], {}, data.local, False, 1, now=now)
    remaining = [f for f in snap.fixtures if f.kickoff > now]
    assert count.startswith(f"Matches 1–{min(10, len(remaining))} of {len(remaining)}")
    # a started fixture holding one of the participant's selections is never hidden
    first = min(snap.fixtures, key=lambda f: f.kickoff)
    held = next(o for o in snap.outcomes if o.fixture_id == first.fixture_id)
    from diski9.app.challenge.service import key_str

    _, count = pages.fixture_list(service, snap, [key_str(held.key)], {}, data.local, False, 1,
                                  now=now)  # fmt: skip
    assert f"of {len(remaining) + 1}" in count


def test_not_currently_eligible_only_for_rolling_rounds(data):  # noqa: F811
    service = ChallengeService(data)
    snap = service.demo()
    gone = snap.fixtures[0].fixture_id
    snap = dataclasses.replace(snap, outcomes=tuple(o for o in snap.outcomes
                                                    if o.fixture_id != gone))  # fmt: skip
    cards, _ = pages.fixture_list(service, snap, [], {}, data.local, False, 1, rolling=True)
    text = jtext(cards)
    assert "Not currently eligible" in text and "no qualifying prices" in text
    historical, _ = pages.fixture_list(service, snap, [], {}, data.local, False, 1)
    assert "Not currently eligible" not in jtext(historical)  # unchanged for settle/v1


def test_research_rows_are_this_weeks_fixtures_outside_the_universe(data):  # noqa: F811
    service = ChallengeService(data)
    snap = service.demo()
    rows = data.filtered("1X2", None, None, None, "overall", "kickoff_earliest", None)
    kicks = sorted(datetime.fromisoformat(r["fixture"]["kickoff"]) for r in rows)
    now = kicks[0] - timedelta(minutes=1)
    got = pages.research_only(data, snap, now)
    end = home.research_week(now)[1]
    expect = [r for r in rows if now < datetime.fromisoformat(r["fixture"]["kickoff"]) < end
              and str(r["fixture"]["id"]) not in {str(f.fixture_id) for f in snap.fixtures}]  # fmt: skip
    assert [g["id"] for g in got] == [r["fixture"]["id"] for r in expect] and got
    assert pages.week_fixture_count(data, now) >= len(got)
    inside = dataclasses.replace(snap, fixtures=tuple(
        dataclasses.replace(snap.fixtures[0], fixture_id=got[0]["id"]) for _ in (0,)))  # fmt: skip
    assert got[0]["id"] not in [g["id"] for g in pages.research_only(data, inside, now)]
    assert pages.list_context(service, service.demo()) == {}  # never in the demonstration


def test_pause_reason_on_edition_availability():
    from diski9.backend.services.editions import Availability

    assert Availability(SAT, 1, 9, True, {}).pause_reason is None
    assert Availability(SAT, 1, 9, False, {}, True).pause_reason == "stale"
    assert Availability(SAT, 1, 9, False, {}, False).pause_reason == "insufficient"
    assert Availability(SAT, 1, 9, False, {}).status == "paused"


# ------------------------------------------------------------------ browser
BROWSER = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = { errors: [], widths: {} };
  for (const w of [390, 768, 1280]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 } });
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(w + ': ' + e.message));
    const requests = [];
    p.on('request', r => { if (r.url().includes('_dash-update-component')) requests.push(r.url()); });
    const r = {};
    await p.goto(BASE); await p.waitForSelector('.pb-compete');
    await p.waitForSelector(w < 720 ? '#screener-root .fx-card' : '#screener-root tr.row', { state: 'visible' });
    r.cards = await p.locator('.pb-card h2').allInnerTexts();
    r.state = await p.locator('.pb-state').innerText();
    r.researchShown = await p.locator('#screener-root').isVisible();
    r.builderHidden = await p.locator('#ch-root').isHidden();
    r.toggle = await p.locator('#research-only').count();
    r.week = await p.locator('#research-week').innerText();
    r.nav = await p.locator('#site-nav-links .nav-link').allInnerTexts();
    r.sideBySide = await p.evaluate(() => {
      const [a, c] = [...document.querySelectorAll('.pb-card')].map(e => e.getBoundingClientRect());
      return Math.abs(a.top - c.top) < 2;
    });
    r.overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (SHOTS) await p.screenshot({ path: `${SHOTS}/r4b_guest_no_challenge_${w}.png`, fullPage: false });
    // no recurring server requests while idle (the countdown is browser-side)
    const before = requests.length; await p.waitForTimeout(2500); r.idleRequests = requests.length - before;
    // the demonstration round from Home: the builder replaces the research list
    await p.locator('#pb-demo').click();
    await p.waitForSelector('text=Demonstration round.');
    await p.waitForSelector('#ch-root .ch-page', { state: 'visible' });
    r.demoScreenerHidden = await p.locator('#screener-root').isHidden();
    // Analyse matches scrolls to the list
    await p.locator('#pb-analyse').click(); await p.waitForTimeout(600);
    r.scrolled = await p.evaluate(() => window.scrollY > 0);
    out.widths[w] = r;
    await ctx.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_browser_home_two_cards_no_toggle_at_three_widths(data):  # noqa: F811
    """Guest with no challenge (prototype data): both cards, the research list for the
    fixed week, no toggle or selectors, no idle server requests, the demonstration round
    reachable from Home. ``DISKI9_SHOTS`` saves screenshots."""
    if subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright for node not available")
    from werkzeug.serving import make_server

    from .test_app import _free_port

    port = _free_port()
    server = make_server("127.0.0.1", port, _app(data).server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    head = (f"const BASE = 'http://127.0.0.1:{port}/'; "
            f"const SHOTS = {json.dumps(os.environ.get('DISKI9_SHOTS', ''))};\n")  # fmt: skip
    try:
        res = subprocess.run(["node", "-e", head + BROWSER], capture_output=True, text=True,
                             timeout=400)  # fmt: skip
        assert res.returncode == 0, res.stderr
        out = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        server.shutdown()
    assert out["errors"] == []
    for w, r in out["widths"].items():
        assert r["cards"] == ["Learn & Research", "Apply & Compete"], w
        assert r["state"] == "No challenge" and r["researchShown"] and r["builderHidden"], w
        assert r["toggle"] == 0 and " – " in r["week"], w
        assert r["nav"][0] == "Home", w
        assert r["sideBySide"] is (int(w) >= 768), w
        assert r["overflow"] == 0 and r["idleRequests"] == 0, (w, r)
        assert r["demoScreenerHidden"] and r["scrolled"], w


def test_research_only_cards_show_the_research_tables_values_with_sources(data):  # noqa: F811
    """The research table's own display values (cached Goal Model, market consensus):
    labelled D9 and Mkt, nothing calculated, a missing source said, never substituted;
    still not selectable."""
    from diski9.app.challenge import components as c

    service = ChallengeService(data)
    snap = service.demo()
    rows = data.filtered("1X2", None, None, None, "overall", "kickoff_earliest", None)
    now = min(datetime.fromisoformat(r["fixture"]["kickoff"]) for r in rows) - timedelta(minutes=1)
    research = pages.research_only(data, snap, now)
    assert research and all(r["row"] == data.row("1X2", next(
        x for x in rows if x["fixture"]["id"] == r["id"])) for r in research)  # fmt: skip
    card = c.info_card(research[0], "research", data.local)
    text = jtext(card)
    assert "D9" in text and '"t": "pick"' not in json.dumps(card.to_plotly_json(), default=str)
    row = research[0]["row"]
    if row["available"]:
        assert f"Home {row['p_home']}" in text
    probs = c.research_probabilities({"available": False, "market": "No odds"})
    assert "estimate unavailable" in jtext(probs) and "Mkt" not in jtext(probs)
    both = c.research_probabilities({"available": True, "p_home": "50.0%", "p_draw": "25.0%",
                                     "p_away": "25.0%", "market": "48% · 27% · 25%"})  # fmt: skip
    assert "Home 50.0%" in jtext(both) and "Mkt" in jtext(both) and "Home 48%" in jtext(both)
