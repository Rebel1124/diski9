"""CP9.7 S6-R: conversation persistence at and beyond the working window, persistence
failure and recovery, and conversation accounting - offline (no provider, no LiveKit).

The S6 defect: the worker and the web path found a turn's new turns by their position in
the in-memory working window (``turns[before:]``); at a full window (80 turns) the
position stays the same while the turns change, so charged exchanges were silently not
saved and the screen, redrawn from the saved history, dropped them. These tests run the
production paths (the worker's ``TextBridge``/``TextHandler`` and the web service's
``send``) at and around the boundary, and the recovery and accounting that S6-R adds.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from diski9.football_tools import FootballStore
from diski9.lucy import unsaved
from diski9.lucy.accounting import classify, conversation_accounting
from diski9.lucy.demo import DEMO_OWNER_ID, build_demo_service, demo_owner
from diski9.lucy.engine import lookup_mark, lookup_of
from diski9.lucy.history import InMemoryConversationStore
from diski9.lucy.sessions import (
    HISTORY_TURNS,
    MAX_TURNS_PER_THREAD,
    MAX_UNSAVED,
    Thread,
    Turn,
)
from diski9.lucy.web import owner_identity

from . import demo_store as D
from .test_app import _text
from .test_cp96f_worker import SECRET, Room, handler, meta

OWNER = owner_identity(demo_owner().user_id)
BOUNDARY = [0, 76, 77, 78, 79, 80, 81, 90, 160]


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_s6r") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("LUCY_SESSION_SECRET", SECRET)


def seed(hist, n, fixture=D.MAIN, user=None):
    """``n`` saved turns of earlier conversation (owner/Lucy alternating)."""
    if n:
        hist.bind(user or OWNER).append(
            fixture,
            [Turn("owner" if i % 2 == 0 else "lucy", f"earlier {i}", D.NOW) for i in range(n)],
        )


def rows(hist, fixture=D.MAIN, user=None):
    return hist.bind(user or OWNER).load_week().get(fixture, [])


def say(bridge, text, fixture=D.MAIN, rid=None):
    body = {"text": text, "fixture_id": fixture, **({"rid": rid} if rid else {})}
    return asyncio.run(bridge.on_message(OWNER, json.dumps(body)))


# ------------------------------------------------------------ the working window
def test_since_counts_additions_not_positions():
    t = Thread(1)
    for i in range(MAX_TURNS_PER_THREAD):
        t.add(Turn("owner", f"x{i}", D.NOW))
    mark = t.mark()
    before = len(t.turns)
    a, b = Turn("owner", "new q", D.NOW), Turn("lucy", "new a", D.NOW)
    t.add(a)
    t.add(b)
    assert len(t.turns) == MAX_TURNS_PER_THREAD  # the window is full and stays full
    assert t.turns[before:] == []  # the S6 defect: position finds nothing new
    assert t.since(mark) == [a, b]  # the count finds exactly the new turns
    assert t.since(t.mark()) == []


def test_three_limits_are_separate():
    """Saved history has no count limit; the working window (80) and the model context
    (12 exchanges' turns) are separate and unchanged."""
    assert MAX_TURNS_PER_THREAD == 80 and HISTORY_TURNS == 12
    t = Thread(1)
    for i in range(200):
        t.add(Turn("owner" if i % 2 == 0 else "lucy", f"t{i}", D.NOW))
    assert len(t.turns) == 80 and len(t.history()) == HISTORY_TURNS
    assert t.history()[-1].text == "t199"


# ---------------------------------------------------------------- worker path
@pytest.mark.parametrize("prior", BOUNDARY)
def test_worker_saves_every_exchange_at_and_past_the_window(store, prior):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    seed(hist, prior)
    replies = [f"answer {k}" for k in range(4)]
    bridge_ = handler(store, replies, hist)
    from diski9.lucy.worker import TextBridge

    room = Room()
    bridge = TextBridge(bridge_, meta(), room.send)
    for k in range(4):  # several consecutive exchanges after the window is full
        out = say(bridge, f"question {k}", rid=f"r{k}")
        assert out["status"] == "completed" and out["text"] == replies[k]
        assert out["saved"] is True and "unsaved" not in out and out["lookup"]
        saved = rows(hist)
        assert len(saved) == prior + 2 * (k + 1)
        assert [r["seq"] for r in saved] == list(range(1, len(saved) + 1))
        q, a = saved[-2], saved[-1]
        assert (q["role"], q["body"], a["role"], a["body"]) == (
            "owner",
            f"question {k}",
            "lucy",
            replies[k],
        )
        assert q["checked"] == [lookup_mark(out["lookup"])]  # exact lookup association
        assert room.sent[-1][1] == out
    # the in-memory working window is still bounded
    s = bridge_.sessions.open(OWNER, "lucy")
    assert len(s.thread(D.MAIN).turns) <= MAX_TURNS_PER_THREAD


def test_worker_window_reload_from_more_than_80_saved_turns(store):
    """A thread with far more saved turns than the window: the working copy holds the
    latest 80, the model the latest exchanges, and new turns are still all saved."""
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    seed(hist, 300)
    h = handler(store, ["a1", "a2"], hist)
    from diski9.lucy.worker import TextBridge

    bridge = TextBridge(h, meta(), Room().send)
    say(bridge, "q1")
    say(bridge, "q2")
    assert len(rows(hist)) == 304
    assert [r["body"] for r in rows(hist)[-4:]] == ["q1", "a1", "q2", "a2"]


# ------------------------------------------------------------------ web path
def service(store, clock, hist):
    return build_demo_service(store, clock, history=hist)


@pytest.mark.parametrize("prior", BOUNDARY)
def test_web_path_saves_every_exchange_at_and_past_the_window(store, prior):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    seed(hist, prior, user=DEMO_OWNER_ID)
    svc = service(store, clock, hist)
    s, _ = svc.set_context(None, D.MAIN)
    for k in range(3):
        s, res = svc.send(s.session_id, f"web question {k}")
        assert res.status == "completed" and res.saved is True
        saved = rows(hist, user=DEMO_OWNER_ID)
        assert len(saved) == prior + 2 * (k + 1)
        assert [r["seq"] for r in saved] == list(range(1, len(saved) + 1))
        assert saved[-2]["body"] == f"web question {k}" and saved[-1]["role"] == "lucy"
        assert saved[-1]["body"] == res.reply
        assert lookup_of(Turn("owner", "", D.NOW, tuple(saved[-2]["checked"]))) == res.lookup_id
    assert not s.unsaved


# -------------------------------------------------- persistence failure (worker)
class FailingHistory(InMemoryConversationStore):
    """Reads work; writes fail (a database fault) while ``down``."""

    def __init__(self, clock):
        super().__init__(clock)
        self.down = False

    def bind(self, user_id, assistant="lucy"):
        b = super().bind(user_id, assistant)
        outer = self

        class B(type(b)):
            def append(self, fixture_id, turns):
                if outer.down:
                    raise RuntimeError("database unavailable")
                return super().append(fixture_id, turns)

        b.__class__ = B
        return b


def test_worker_persistence_failure_is_reported_and_sealed(store, caplog):
    caplog.set_level(logging.INFO, logger="diski9.lucy.exchange")
    clock = Clock(D.NOW)
    hist = FailingHistory(clock)
    seed(hist, 10)
    h = handler(store, ["the charged answer"], hist)
    from diski9.lucy.worker import TextBridge

    bridge = TextBridge(h, meta(), Room().send)
    hist.down = True
    out = say(bridge, "will this be saved?")
    assert out["status"] == "completed" and out["text"] == "the charged answer"  # delivered
    assert out["saved"] is False and out["unsaved"]
    assert len(rows(hist)) == 10  # nothing written (all or nothing)
    x = unsaved.unseal(out["unsaved"], user_id=OWNER)
    assert x["l"] == out["lookup"] and x["f"] == D.MAIN
    assert [t[:2] for t in x["t"]] == [
        ["owner", "will this be saved?"],
        ["lucy", "the charged answer"],
    ]
    assert x["t"][0][2] == [lookup_mark(out["lookup"])]
    assert any("lucy exchange NOT saved" in r.message and out["lookup"] in r.message
               for r in caplog.records)  # fmt: skip
    assert not any("will this be saved" in r.getMessage() for r in caplog.records)  # no content


# ----------------------------------------------------- recovery (web process)
def sealed(lookup="00000000-0000-4000-8000-00000000abcd", text="q?", reply="a!",
           user=None, now=None, secret=None):  # fmt: skip
    turns = [Turn("owner", text, D.NOW, (lookup_mark(lookup),)), Turn("lucy", reply, D.NOW)]
    return unsaved.seal(user or OWNER, D.MAIN, lookup, turns, now=now,
                        secret=secret)  # fmt: skip


def test_recovery_saves_once_and_is_idempotent(store):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    seed(hist, 80, user=DEMO_OWNER_ID)
    svc = service(store, clock, hist)
    svc.set_context(None, D.MAIN)
    tok = sealed()
    assert svc.recover_unsaved(tok) == "saved"
    saved = rows(hist, user=DEMO_OWNER_ID)
    assert [r["body"] for r in saved[-2:]] == ["q?", "a!"] and len(saved) == 82
    # repeated delivery (a second reply event, another tab, a refresh): never saved twice
    assert svc.recover_unsaved(tok) == "already"
    assert svc.recover_unsaved(tok) == "already"
    assert len(rows(hist, user=DEMO_OWNER_ID)) == 82


def test_recovery_completes_a_partly_saved_exchange(store):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    seed(hist, 10, user=DEMO_OWNER_ID)
    lookup = "00000000-0000-4000-8000-0000000000aa"
    hist.bind(DEMO_OWNER_ID).append(D.MAIN, [Turn("owner", "q?", D.NOW,
                                                  (lookup_mark(lookup),))])  # fmt: skip
    svc = service(store, clock, hist)
    assert svc.recover_unsaved(sealed(lookup)) == "saved"
    saved = rows(hist, user=DEMO_OWNER_ID)
    assert [(r["role"], r["body"]) for r in saved[-2:]] == [("owner", "q?"), ("lucy", "a!")]
    assert len(saved) == 12 and [r["seq"] for r in saved] == list(range(1, 13))
    assert svc.recover_unsaved(sealed(lookup)) == "already"


def test_recovery_refuses_forged_expired_or_other_owner_exchanges(store):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    svc = service(store, clock, hist)
    other = "00000000-0000-4000-8000-0000000000b2"
    assert svc.recover_unsaved(sealed(user=other)) == "refused"
    old = datetime.now(UTC).timestamp() - unsaved.TTL_S - 5
    assert svc.recover_unsaved(sealed(now=old)) == "refused"
    assert svc.recover_unsaved(sealed(secret=b"x" * 40)) == "refused"
    tok = sealed()
    body, sig = tok.split(".")
    assert svc.recover_unsaved(body[:-2] + "AA." + sig) == "refused"
    assert svc.recover_unsaved("") == "refused"
    # a handoff can never pass for an exchange (separate signing label)
    from diski9.lucy.web import signed_metadata

    assert svc.recover_unsaved(signed_metadata(OWNER, "sid", "lucy")) == "refused"
    assert rows(hist, user=DEMO_OWNER_ID) == []


def test_held_exchange_is_shown_with_a_notice_across_redraw_and_refresh(store):
    from diski9.app.lucy_ui import transcript

    clock = Clock(D.NOW)
    hist = FailingHistory(clock)
    seed(hist, 4, user=DEMO_OWNER_ID)
    svc = service(store, clock, hist)
    s, _ = svc.set_context(None, D.MAIN)
    hist.down = True
    tok = sealed(text="held question", reply="held answer")
    assert svc.recover_unsaved(tok) == "held"
    for _ in range(2):  # a redraw, then a page refresh (the weekly history is reloaded)
        svc.sessions.reload(s)
        page = _text(transcript(svc, "lw"))
        assert page.count("held answer") == 1 and page.count("held question") == 1
        assert page.count(unsaved.UNSAVED_NOTICE) == 1
    # a repeated delivery while still failing: still shown once
    assert svc.recover_unsaved(tok) == "held"
    assert _text(transcript(svc, "lw")).count("held answer") == 1
    # the database is back: the next delivery saves it and the held copy goes
    hist.down = False
    assert svc.recover_unsaved(tok) == "saved"
    svc.sessions.reload(s)
    page = _text(transcript(svc, "lw"))
    assert page.count("held answer") == 1 and unsaved.UNSAVED_NOTICE not in page
    assert not svc.unsaved_for(s, D.MAIN)


def test_held_exchanges_are_bounded_and_end_at_the_week_boundary(store):
    clock = Clock(D.NOW)
    hist = FailingHistory(clock)
    svc = service(store, clock, hist)
    s, _ = svc.set_context(None, D.MAIN)
    hist.down = True
    for i in range(MAX_UNSAVED + 3):
        svc.recover_unsaved(sealed(f"00000000-0000-4000-8000-{i:012d}", reply=f"r{i}"))
    held = svc.unsaved_for(s, D.MAIN)
    assert len(held) == MAX_UNSAVED and held[-1][1].text == f"r{MAX_UNSAVED + 2}"
    clock.t = D.NOW + timedelta(days=8)  # a new research week
    svc.sessions.reload(s)
    assert svc.unsaved_for(s, D.MAIN) == []


def test_local_path_failure_shows_the_exchange_once_with_a_notice(store):
    from diski9.app.lucy_ui import transcript

    clock = Clock(D.NOW)
    hist = FailingHistory(clock)
    svc = service(store, clock, hist)
    s, _ = svc.set_context(None, D.MAIN)
    hist.down = True
    s, res = svc.send(s.session_id, "local question")
    assert res.status == "completed" and res.saved is False
    page = _text(transcript(svc, "lw"))
    assert page.count("local question") == 1 and page.count(res.reply) == 1
    assert unsaved.UNSAVED_NOTICE in page


# ------------------------------------------------------------- accounting
S6_LEDGER = [  # the owner's S6 ledger rows 306-315 (pasted read-only output)
    ("2026-12-15 00:38:26.923529", "reservation", "9604fb7c-0176-49fa-8d23-3e41a6bbdbea", "0"),
    (
        "2026-12-15 00:38:36.311337",
        "settlement",
        "9604fb7c-0176-49fa-8d23-3e41a6bbdbea",
        "0.040968",
    ),
    ("2026-12-15 00:39:18.596022", "reservation", "43490367-729c-4a90-8049-8c20e0d1b2f7", "0"),
    (
        "2026-12-15 00:39:25.142946",
        "settlement",
        "43490367-729c-4a90-8049-8c20e0d1b2f7",
        "0.027456",
    ),
    ("2026-12-15 00:46:39.079404", "reservation", "95805ac6-6a7e-464a-9b51-b3a4899012f5", "0"),
    (
        "2026-12-15 00:46:48.841474",
        "settlement",
        "95805ac6-6a7e-464a-9b51-b3a4899012f5",
        "0.042209",
    ),
    ("2026-12-15 00:49:02.039581", "reservation", "f88413be-0d9a-47f3-b493-abcada8808e0", "0"),
    (
        "2026-12-15 00:49:10.626565",
        "settlement",
        "f88413be-0d9a-47f3-b493-abcada8808e0",
        "0.042206",
    ),
    ("2026-12-15 00:49:36.165093", "reservation", "211ebf61-b7fd-4b05-b3d7-501ddb221e9c", "0"),
    ("2026-12-15 00:49:46.18941", "settlement", "211ebf61-b7fd-4b05-b3d7-501ddb221e9c", "0.042520"),
]
LOST = {"95805ac6-6a7e-464a-9b51-b3a4899012f5", "f88413be-0d9a-47f3-b493-abcada8808e0",
        "211ebf61-b7fd-4b05-b3d7-501ddb221e9c"}  # fmt: skip


def ts(x):
    return datetime.fromisoformat(x).replace(tzinfo=UTC)


def ledger(entries, reserved=None):
    out = []
    for at, kind, lid, usd in entries:
        u = {"kind": kind, "lookup_id": lid}
        if kind == "reservation":
            u |= {
                "activity": "conversation",
                "reserved": reserved or {"openai_input": 64000, "openai_output": 2400},
            }
        out.append({"operation": "lookup", "units": u, "cap_relevant_usd": usd, "at": ts(at)})
    return out


S6_TURNS = [  # the four rows saved in S6 (seqs 77-80; saved just after settlement)
    {
        "fixture_id": 1557519,
        "seq": 77,
        "role": "owner",
        "checked": [],
        "created_at": ts("2026-12-15 00:38:36.33"),
    },
    {
        "fixture_id": 1557519,
        "seq": 78,
        "role": "lucy",
        "checked": ["portfolio"],
        "created_at": ts("2026-12-15 00:38:36.33"),
    },
    {
        "fixture_id": 1557519,
        "seq": 79,
        "role": "owner",
        "checked": [],
        "created_at": ts("2026-12-15 00:39:25.18"),
    },
    {
        "fixture_id": 1557519,
        "seq": 80,
        "role": "lucy",
        "checked": ["value"],
        "created_at": ts("2026-12-15 00:39:25.18"),
    },
]
S6_LOG = "\n".join(
    [  # the relevant worker log lines (shape as in the owner's log)
        '{"message": "lucy turn completed {\\"lookup\\": \\"9604fb7c-0176-49fa-8d23-3e41a6bbdbea\\"}"}',
        '{"message": "lucy turn completed {\\"lookup\\": \\"43490367-729c-4a90-8049-8c20e0d1b2f7\\"}"}',
        '{"message": "lucy turn completed {\\"lookup\\": \\"95805ac6-6a7e-464a-9b51-b3a4899012f5\\"}"}',
        '{"message": "lucy worker: a message was refused before any turn (the room\'s handoff '
        'is expired or names another participant)", "level": "WARNING"}',
        '{"message": "lucy turn completed {\\"lookup\\": \\"f88413be-0d9a-47f3-b493-abcada8808e0\\"}"}',
        '{"message": "lucy turn completed {\\"lookup\\": \\"211ebf61-b7fd-4b05-b3d7-501ddb221e9c\\"}"}',
    ]
)


def test_s6_accounting_finds_the_three_lost_exchanges():
    acc = conversation_accounting(ledger(S6_LEDGER), S6_TURNS, S6_LOG)
    assert acc["accepted_for_processing"] == 5 and acc["charged_exchanges"] == 5
    assert Decimal(acc["charged_usd"]) == Decimal("0.195359")
    assert acc["saved_exchanges"] == 2
    assert {r["lookup"] for r in acc["missing_or_partial"]} == LOST
    assert Decimal(acc["missing_usd"]) == Decimal("0.126935")
    # the proportion of the S6 spend on the lost exchanges, from their own charges
    share = Decimal(acc["missing_usd"]) / Decimal(acc["charged_usd"])
    assert round(share * 100, 1) == Decimal("65.0")
    assert acc["rejected_or_expired_sends"] == 1 and acc["owner_messages_attempted"] == 6
    assert acc["by_purpose"] == {"conversation": {"lookups": 5, "usd": "0.195359"}}
    assert {r["matched_by"] for r in acc["exchanges"] if r["state"] == "saved"} == {
        "time (saved before S6-R)"
    }
    # the earlier check counted saved owner turns only: 2, not 5
    assert acc["saved_owner_turns"] == 2


def test_accounting_matches_by_lookup_id_and_finds_partial_exchanges():
    a, b = "00000000-0000-4000-8000-0000000000a1", "00000000-0000-4000-8000-0000000000b1"
    rows_ = ledger([("2026-12-20 10:00:00", "reservation", a, "0"),
                    ("2026-12-20 10:00:09", "settlement", a, "0.04"),
                    ("2026-12-20 10:05:00", "reservation", b, "0"),
                    ("2026-12-20 10:05:09", "settlement", b, "0.03")])  # fmt: skip
    late = ts("2026-12-20 11:00:00")  # long after: only the lookup id can match these
    turns = [
        {
            "fixture_id": 1,
            "seq": 1,
            "role": "owner",
            "checked": [lookup_mark(a)],
            "created_at": late,
        },
        {"fixture_id": 1, "seq": 2, "role": "lucy", "checked": [], "created_at": late},
        {
            "fixture_id": 1,
            "seq": 3,
            "role": "owner",
            "checked": [lookup_mark(b)],
            "created_at": late,
        },  # its reply is missing
    ]
    acc = conversation_accounting(rows_, turns)
    states = {r["lookup"]: (r["state"], r["matched_by"]) for r in acc["exchanges"]}
    assert states == {a: ("saved", "lookup id"), b: ("partial", "lookup id")}
    assert acc["owner_messages_attempted"] is None  # no worker log: not observable


def test_accounting_never_counts_reassessments_or_fact_checks_as_messages():
    conv, reas, fc = ("00000000-0000-4000-8000-0000000000c1",
                      "00000000-0000-4000-8000-0000000000c2",
                      "00000000-0000-4000-8000-0000000000c3")  # fmt: skip
    rows_ = ledger(
        [
            ("2026-12-20 10:00:00", "reservation", conv, "0"),
            ("2026-12-20 10:00:05", "settlement", conv, "0.04"),
        ]
    )
    rows_ += ledger(
        [
            ("2026-12-20 10:01:00", "reservation", reas, "0"),
            ("2026-12-20 10:01:30", "settlement", reas, "0.06"),
        ],
        reserved={"openai_input": 4000, "openai_output": 6000},
    )
    f = ledger(
        [
            ("2026-12-20 10:02:00", "reservation", fc, "0"),
            ("2026-12-20 10:02:10", "settlement", fc, "0.01"),
        ]
    )
    f[0]["units"]["activity"] = "fact_check"
    acc = conversation_accounting(rows_ + f, [])
    assert acc["accepted_for_processing"] == 1 and acc["charged_exchanges"] == 1
    assert set(acc["by_purpose"]) == {"conversation", "reassessment", "fact_check"}
    assert acc["by_purpose"]["reassessment"]["lookups"] == 1
    assert classify({"activity": "conversation", "reserved": {"openai_input": 1}}) == "other"


def test_accounting_counts_unsettled_conversation_lookups():
    lid = "00000000-0000-4000-8000-0000000000d1"
    acc = conversation_accounting(ledger([("2026-12-20 10:00:00", "reservation", lid, "0")]), [])
    assert acc["unsettled"] == [lid] and acc["charged_exchanges"] == 0


def test_print_accounting_flags_missing_and_counts_against_the_authorisation(capsys):
    from diski9.lucy.live_session import print_accounting

    acc = conversation_accounting(ledger(S6_LEDGER), S6_TURNS, S6_LOG)
    assert print_accounting(acc, authorised=7) == 1
    out = capsys.readouterr().out
    assert "CHECK  charged conversation exchanges without a saved exchange: 3" in out
    assert "PASS  owner messages processed: 5 of 7 authorised (remaining 2" in out
    assert "sends refused before any turn (expired or not authorised; not charged): 1" in out
    good = replace_rows(acc)
    assert print_accounting(good, authorised=7) == 0


def replace_rows(acc):
    return {**acc, "missing_or_partial": [], "missing_usd": "0"}


# ------------------------------------------------------------- reply payload
def test_reply_payload_carries_outcome_without_content_outside_the_reply(store):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    h = handler(store, ["fine"], hist)
    from diski9.lucy.worker import TextBridge

    out = say(TextBridge(h, meta(), Room().send), "hello")
    assert set(out) >= {"status", "text", "rid", "lookup", "saved"} and "unsaved" not in out


def test_unsaved_tokens_are_bound_to_lookup_owner_and_turn_shape():
    tok = sealed()
    x = unsaved.unseal(tok, user_id=OWNER)
    assert x["l"] and x["t"][0][0] == "owner"
    with pytest.raises(ValueError):
        unsaved.unseal(tok, user_id="00000000-0000-4000-8000-0000000000b2")
    bad = unsaved.seal(OWNER, D.MAIN, "x", [Turn("lucy", "no owner first", D.NOW)])
    with pytest.raises(ValueError):
        unsaved.unseal(bad, user_id=OWNER)


def test_engine_marks_owner_turns_with_their_lookup_only():
    t = Turn("owner", "q", D.NOW, (lookup_mark("abc"),))
    assert lookup_of(t) == "abc" and lookup_of(replace(t, checked=())) is None


# ------------------------------------------------- the live reply on the page
def live_reply_callback(store, svc):
    from diski9.app import create_app
    from diski9.app.data import ScreenerData
    from diski9.db import make_engine

    data = ScreenerData(make_engine(f"sqlite:///{store.path}"), ttl_seconds=0,
                        clock=lambda: D.NOW)  # fmt: skip
    app = create_app(data, lucy=svc)
    cb = next(v for k, v in app.callback_map.items()
              if "lucy-transcript" in k and any(i.get("id") == "lucy-live-in"
                                                for i in v["inputs"]))  # fmt: skip
    return app, cb["callback"].__wrapped__


def ids(t):
    return [{"type": t, "w": "lw"}]


def call(app, f, reply):
    with app.server.test_request_context("/"):
        return f(
            reply,
            ids("lucy-transcript"),
            ids("lucy-send"),
            ids("lucy-input"),
            ids("lucy-status"),
            ids("lucy-orb"),
            ids("lucy-usage"),
            ids("lucy-ref"),
        )


@pytest.mark.parametrize("db_up", [True, False])
def test_live_reply_not_saved_by_the_worker_is_never_silently_lost(store, db_up):
    clock = Clock(D.NOW)
    hist = FailingHistory(clock)
    seed(hist, 80, user=DEMO_OWNER_ID)
    svc = service(store, clock, hist)
    svc.set_context(None, D.MAIN)
    app, f = live_reply_callback(store, svc)
    hist.down = not db_up
    tok = sealed(text="lost question", reply="lost answer")
    reply = {"status": "completed", "text": "lost answer", "fixture_id": D.MAIN, "rid": "r1",
             "lookup": "00000000-0000-4000-8000-00000000abcd", "saved": False,
             "unsaved": tok, "w": "lw"}  # fmt: skip
    page = _text(call(app, f, reply)[0])
    assert page.count("lost answer") == 1 and page.count("lost question") == 1
    if db_up:  # saved now, once, with no second paid call; the owner is told
        assert unsaved.RECOVERED_NOTE in page and unsaved.UNSAVED_NOTICE not in page
        assert [r["body"] for r in rows(hist, user=DEMO_OWNER_ID)[-2:]] == [
            "lost question",
            "lost answer",
        ]
    else:  # held in memory and shown with the notice
        assert unsaved.UNSAVED_NOTICE in page
        assert len(rows(hist, user=DEMO_OWNER_ID)) == 80
    # the same reply delivered again (repeated delivery): shown once, never saved twice
    page = _text(call(app, f, reply)[0])
    assert page.count("lost answer") == 1
    assert len(rows(hist, user=DEMO_OWNER_ID)) == (82 if db_up else 80)


def test_live_reply_with_an_unverifiable_exchange_is_shown_once_with_a_notice(store):
    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    svc = service(store, clock, hist)
    svc.set_context(None, D.MAIN)
    app, f = live_reply_callback(store, svc)
    reply = {"status": "completed", "text": "answer without a seal", "fixture_id": D.MAIN,
             "rid": "r1", "saved": False, "w": "lw"}  # fmt: skip
    page = _text(call(app, f, reply)[0])
    assert "answer without a seal" in page and unsaved.UNVERIFIED_NOTICE in page
    assert rows(hist, user=DEMO_OWNER_ID) == []  # never written from an unverified copy


def test_accounting_time_match_takes_the_turn_saved_after_its_own_settlement():
    """Before S6-R an unmarked owner turn is matched only to the lookup it was saved just
    after; an earlier lookup with no saved turn stays missing (not the later one)."""
    a, b = "00000000-0000-4000-8000-0000000000f1", "00000000-0000-4000-8000-0000000000f2"
    rows_ = ledger([("2026-12-20 10:00:00", "reservation", a, "0"),
                    ("2026-12-20 10:00:09", "settlement", a, "0.04"),
                    ("2026-12-20 10:10:00", "reservation", b, "0"),
                    ("2026-12-20 10:10:09", "settlement", b, "0.03")])  # fmt: skip
    saved_at = ts("2026-12-20 10:10:09.40")  # just after b's settlement, not a's
    turns = [
        {"fixture_id": 1, "seq": 1, "role": "owner", "checked": [], "created_at": saved_at},
        {"fixture_id": 1, "seq": 2, "role": "lucy", "checked": [], "created_at": saved_at},
    ]
    acc = conversation_accounting(rows_, turns)
    assert [r["lookup"] for r in acc["missing_or_partial"]] == [a]
    assert acc["saved_exchanges"] == 1


def test_a_rejection_older_than_the_window_still_requires_an_explicit_retry(store):
    """S6-R: the R-4C-4 guard (a rejected point is retried only when the owner asks)
    reads the week's notices, not just the working window."""
    from diski9.lucy.challenges import rejected_in
    from diski9.lucy.sessions import SessionStore

    clock = Clock(D.NOW)
    hist = InMemoryConversationStore(clock)
    b = hist.bind(OWNER)
    b.append(D.MAIN, [Turn("notice", "not accepted", D.NOW,
                           ("diagnostic:argument:A1",), "refused")])  # fmt: skip
    seed(hist, MAX_TURNS_PER_THREAD + 20)  # the notice is far outside the window now
    s = SessionStore(clock, history=hist).open(OWNER, "lucy")
    assert all("diagnostic:argument:A1" not in t.checked for t in s.thread(D.MAIN).turns)
    assert rejected_in(s)(D.MAIN, "A1") is True
    assert rejected_in(s)(D.MAIN, "A2") is False
