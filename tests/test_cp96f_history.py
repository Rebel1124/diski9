"""CP9.6-F: Lucy's weekly conversation history (decision P9-CP96-WEEKLY, D-3a), offline.

Per-match threads, owner-only, kept for the research week (Monday 00:00 SAST to the next
Monday). Restart recovery, owner and match isolation, the week boundary (a previous
week is invisible from the boundary, even before cleanup), cleanup of expired turns
only, and a turn in flight across the boundary. The PostgreSQL store is tested against
``app_0015`` in ``tests/backend/test_backend_conversations.py``.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from diski9.app.challenge.home import research_week
from diski9.app.lucy_ui import recent_card
from diski9.football_tools import FootballStore
from diski9.lucy.demo import DEMO_OWNER_ID, build_demo_service
from diski9.lucy.history import InMemoryConversationStore, week_start
from diski9.lucy.sessions import SessionStore, Turn

from . import demo_store as D
from .test_app import _text

OTHER_USER = "00000000-0000-4000-8000-0000000000b2"


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_hist") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def service(store, clock, history):
    return build_demo_service(store, clock, history=history)


def talk(svc, fid, text):
    s, _ = svc.set_context(None, fid)
    s, result = svc.send(s.session_id, text)
    return s, result


def texts(thread):
    return [(t.role, t.text) for t in thread.turns]


def test_week_is_monday_to_monday_sast():
    start, end = research_week(D.NOW)
    assert week_start(D.NOW) == start and end - start == timedelta(days=7)
    assert start.weekday() == 0 and (start.hour, start.minute) == (0, 0)
    assert week_start(end - timedelta(microseconds=1)) == start
    assert week_start(end) == end


def test_restart_recovers_this_weeks_threads_per_match(store):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    svc = service(store, clock, hist)
    talk(svc, D.MAIN, "Who's the favourite?")
    talk(svc, D.OTHER, "How strong is Glenmoor at home?")
    before = {f: texts(svc.open().thread(f)) for f in (D.MAIN, D.OTHER)}
    assert all(len(v) >= 2 for v in before.values())

    restarted = service(store, clock, hist)  # new process: new sessions, same history
    s = restarted.open()
    assert {f: texts(s.thread(f)) for f in (D.MAIN, D.OTHER)} == before
    assert set(s.recent_matches()) == {D.MAIN, D.OTHER}
    # match isolation: nothing of one match's thread appears in the other
    assert not set(before[D.MAIN]) & set(before[D.OTHER])
    # the conversation continues the same thread after the restart
    restarted.set_context(s.session_id, D.MAIN)
    restarted.send(s.session_id, "And the draw?")
    assert len(hist.bind(DEMO_OWNER_ID).load_week()[D.MAIN]) > len(before[D.MAIN])
    seqs = [r["seq"] for r in hist.bind(DEMO_OWNER_ID).load_week()[D.MAIN]]
    assert seqs == list(range(1, len(seqs) + 1))


def test_owner_isolation():
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    hist.bind(DEMO_OWNER_ID).append(D.MAIN, [Turn("owner", "mine", D.NOW)])
    assert hist.bind(OTHER_USER).load_week() == {}
    sessions = SessionStore(clock, history=hist)
    assert sessions.open(OTHER_USER, "lucy").threads == {}
    assert texts(sessions.open(DEMO_OWNER_ID, "lucy").thread(D.MAIN)) == [("owner", "mine")]
    # another assistant (Jenkins, later) never sees Lucy's history
    assert hist.bind(DEMO_OWNER_ID, "jenkins").load_week() == {}


def test_general_chat_is_kept_for_the_week_under_its_reserved_number(store):
    # CP9.8 K4 closure (owner decision P9-CP98-GENERAL-PERSIST; until then general chat
    # was not kept): saved for the research week like match threads, never as a match
    from diski9.lucy.sessions import GENERAL_THREAD_ID

    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    svc = service(store, clock, hist)
    s = svc.clear_context(None)
    svc.send(s.session_id, "Hello Lucy")
    assert list(hist.bind(DEMO_OWNER_ID).load_week()) == [GENERAL_THREAD_ID]


def test_week_boundary_hides_previous_week_before_cleanup(store):
    clock = Clock(research_week(D.NOW)[1] - timedelta(minutes=1))
    hist = InMemoryConversationStore(clock)
    svc = service(store, clock, hist)
    s, _ = talk(svc, D.MAIN, "Who's the favourite?")
    assert svc.open().thread(D.MAIN).turns
    clock.t = research_week(D.NOW)[1]  # Monday 00:00 SAST
    assert hist.bind(DEMO_OWNER_ID).load_week() == {}  # unreadable, still stored
    assert len(hist._rows) >= 2
    s2 = svc.session(s.session_id)  # the same live session rolls over
    assert s2.threads == {} and s2.week_start == research_week(D.NOW)[1]
    assert s2.active == D.MAIN  # the match in context stays; its thread starts empty
    assert service(store, clock, hist).open().threads == {}  # and after a restart


def test_cleanup_deletes_only_expired_turns():
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    hist.bind(DEMO_OWNER_ID).append(D.MAIN, [Turn("owner", "old", D.NOW)])
    clock.t = research_week(D.NOW)[1] + timedelta(hours=1)
    hist.bind(DEMO_OWNER_ID).append(D.MAIN, [Turn("owner", "new", clock.t)])
    assert hist.purge_expired() == 1
    assert [r["body"] for r in hist._rows] == ["new"]
    assert hist.purge_expired() == 0


def test_turn_in_flight_across_the_boundary_lands_in_the_new_week(store):
    clock = Clock(research_week(D.NOW)[1] - timedelta(seconds=1))
    hist = InMemoryConversationStore(clock)
    svc = service(store, clock, hist)
    talk(svc, D.MAIN, "Earlier question")
    model = svc.model  # the offline scripted model (only offline models are accepted)
    respond = model.respond

    def slow(*a, **kw):  # the reply finishes after Monday 00:00 SAST
        clock.t = research_week(D.NOW)[1] + timedelta(seconds=2)
        return respond(*a, **kw)

    model.respond = slow
    s, result = talk(svc, D.MAIN, "Who's the favourite?")
    assert result.status == "completed"
    new_week = hist.bind(DEMO_OWNER_ID).load_week()[D.MAIN]
    # the whole exchange is kept, in the new week, and nothing of the old week comes with it
    assert new_week[0]["role"] == "owner" and new_week[0]["body"] == "Who's the favourite?"
    assert [r["role"] for r in new_week][-1] == "lucy"
    assert "Earlier question" not in [r["body"] for r in new_week]
    s = svc.session(s.session_id)  # next request: the session shows only the new week
    assert texts(s.thread(D.MAIN))[0] == ("owner", "Who's the favourite?")


def test_history_card_is_named_this_weeks_matches(store):
    clock = Clock(D.NOW)
    svc = service(store, clock, InMemoryConversationStore(clock))
    t = _text(recent_card(svc))
    assert "This Week's Matches" in t and "until Monday 00:00 SAST" in t
    svc.sessions = SessionStore(clock)  # no store: the session-only wording remains
    assert "until the session ends" in _text(recent_card(svc))


def test_cleanup_runs_once_when_a_new_week_begins():
    """The in-process trigger: the first session to enter a new research week deletes the
    expired turns (the daily ``diski9 lucy-purge-conversations`` timer is the second)."""
    clock = Clock(research_week(D.NOW)[1] - timedelta(minutes=1))
    hist = InMemoryConversationStore(clock)
    hist.bind(DEMO_OWNER_ID).append(D.MAIN, [Turn("owner", "old", clock.t)])
    calls = []
    real = hist.purge_expired
    hist.purge_expired = lambda: calls.append(1) or real()
    sessions = SessionStore(clock, history=hist)
    sessions.open(DEMO_OWNER_ID, "lucy")  # first session this week (the old week)
    assert len(hist._rows) == 1  # nothing expired yet
    clock.t = research_week(D.NOW)[1] + timedelta(minutes=1)
    sessions.open(OTHER_USER, "lucy")  # the first session of the new week
    sessions.open(DEMO_OWNER_ID, "lucy")
    assert hist._rows == [] and len(calls) == 2  # once per week per process


def test_a_late_write_cannot_recreate_an_expired_week():
    clock = Clock(research_week(D.NOW)[1] + timedelta(seconds=5))
    hist = InMemoryConversationStore(clock)
    old = research_week(D.NOW)[0]
    hist.bind(DEMO_OWNER_ID).append(D.MAIN, [Turn("lucy", "late reply", old)])
    assert {r["week_start"] for r in hist._rows} == {research_week(D.NOW)[1]}
