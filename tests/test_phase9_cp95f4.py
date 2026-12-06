"""CP9.5-F4: collaborative judgement persistence service (offline, in-memory store).

The service (``diski9.backend.services.collaboration``) over the offline store that
mirrors ``app_0014``: trusted identity by handle, ownership (also independently of the
store), idempotency, stale clients and concurrent appends, frozen threads and explicit
carry-forward with pending reassessment, conditional scenarios, sealed historical
analytics, verified retrieval and refusal of tampered records. The PostgreSQL behaviour
(row-level security, privileges, triggers, races, retention, migration) is in
``tests/backend/test_backend_judgement.py``.
"""

from __future__ import annotations

import copy
import threading
import uuid
from datetime import timedelta

import pytest

from diski9.backend.auth.permissions import Forbidden, Principal
from diski9.backend.services import collaboration as C
from diski9.match_research import scenario, sealing
from diski9.match_research.scenario import JudgementRejected
from diski9.research_eval import judgement_examples as J
from diski9.screener import goal_model

from .test_phase9_cp95f3r import FACT_ELEMENTS, FACT_OK, add, argument, cond, lucy, owner_only


def principal(uid=None, features=("lucy.research",), onboarded=True):
    return Principal(user_id=uid or uuid.uuid4(), features=frozenset(features),
                     onboarded=onboarded)  # fmt: skip


class World:
    """One owner, a sealed synthetic run, the shared store and both handles."""

    def __init__(self, name="A"):
        self.p = principal()
        self.uid = str(self.p.user_id)
        self.svc, self.run = J.sealed(name, user_id=self.uid)
        self.store = C.InMemoryJudgementStore(self.svc.repo)
        self.owner = C.OwnerCollaboration(self.p, self.svc, self.store.bind(self.uid, "owner"))
        self.lucy = C.AssistantCollaboration(
            self.p, self.svc, self.store.bind(self.uid, "assistant")
        )

    def open(self, key="open-1", anchor="original"):
        return self.owner.open_thread(self.run.id, anchor=anchor, idempotency_key=key)

    def play(self, steps, view=None, prefix="k"):
        view = view or self.open()
        for i, (kind, _actor, content) in enumerate(steps):
            view = self.do(view, kind, content, f"{prefix}{i}")
        return view

    def do(self, view, kind, content, key):
        method = {"argument": self.owner.argue, "assessment": self.lucy.assess,
                  "agreement": self.owner.agree,
                  "agreement_withdrawn": self.owner.withdraw_agreement}[kind]  # fmt: skip
        return method(view["thread_id"], content, idempotency_key=key,
                      expected_parent=view["last_hash"])  # fmt: skip

    def agree(self, view, key="agree", **kw):
        return self.do(view, "agreement",
                       J.agreement(view["current_snapshot"]["snapshot_hash"], **kw), key)  # fmt: skip


@pytest.fixture
def w():
    return World()


# ==================================================================== persist and read
def test_rounds_persist_and_read_back_verified(w):
    v = w.agree(w.play(J.full_agreement()))
    assert [(r["kind"], r["actor"]) for r in v["rounds"]] == [
        ("argument", "owner"), ("assessment", "assistant"), ("agreement", "owner")]  # fmt: skip
    assert v["status"] == "active" and v["appendable"] and v["label"] == "collaborative_judgement"
    assert v["verification"] == {"integrity": "verified", "replay": "reproduced",
                                 "analytics": "reproduced", "notices": []}  # fmt: skip
    s = v["current_snapshot"]
    assert s["values"]["squad"]["home"] == "-0.15"  # research +0.10 -0.15 plus J1 -0.10
    assert sealing.digest(s["analytics"]) == s["analytics_hash"]
    (ag,) = v["agreements"]
    assert ag["snapshot_hash"] == s["snapshot_hash"] and ag["analytics_hash"] == s["analytics_hash"]
    assert ag["conditional"] is False and ag["withdrawn"] is False
    assert ag["applies_to_your_view"] is False and ag["pending_not_covered"] == []
    assert w.owner.read(v["thread_id"]) == v  # deterministic re-read
    assert w.lucy.read(v["thread_id"]) == v
    assert w.owner.threads_for_run(w.run.id) == [v["thread_id"]]


def test_research_is_never_written(w):
    before = copy.deepcopy(w.svc.repo._rows[w.run.id])
    w.agree(w.play(J.full_agreement()))
    assert w.svc.repo._rows[w.run.id] == before
    assert w.svc.verify(w.run.id) == []


# ===================================================================== trusted identity
def test_lucys_handle_has_no_owner_operations(w):
    for name in ("open_thread", "argue", "agree", "withdraw_agreement", "carry_forward"):
        assert not hasattr(w.lucy, name), name
    assert not hasattr(w.owner, "assess")
    for h in (w.owner, w.lucy):  # no generic append with a caller-chosen kind or actor
        assert not hasattr(h, "append")


def test_store_bound_to_the_assistant_refuses_owner_rounds(w):
    v = w.play(J.full_agreement())
    st = w.store.bind(w.uid, "owner").load(v["thread_id"])
    run, p = w.svc.repo.get(w.run.id), w.svc.verify(w.run.id)
    agreed = scenario.append(st.thread, run, p, kind="agreement", actor="owner",
                             content=J.agreement(v["current_snapshot"]["snapshot_hash"]))  # fmt: skip
    with pytest.raises(C.StoreRefused):  # Lucy's binding cannot store an owner agreement
        w.store.bind(w.uid, "assistant").append_round(v["thread_id"], agreed.rounds[-1], "x")
    forged = scenario.Round(*[getattr(agreed.rounds[-1], f) for f in
                              ("seq", "kind")], "assistant",
                            *[getattr(agreed.rounds[-1], f) for f in
                              ("content", "content_hash", "previous_hash", "snapshot",
                               "round_hash")])  # fmt: skip
    with pytest.raises(C.StoreRefused):  # nor an agreement labelled as the assistant's
        w.store.bind(w.uid, "assistant").append_round(v["thread_id"], forged, "y")
    with pytest.raises(C.StoreRefused):
        w.store.bind(w.uid, "assistant").insert_thread(st)
    with pytest.raises(JudgementRejected) as e:  # the pure layer refuses it too
        scenario.append(st.thread, run, p, kind="agreement", actor="assistant",
                        content=J.agreement(v["current_snapshot"]["snapshot_hash"]))  # fmt: skip
    assert "actor_not_permitted" in e.value.codes()


def test_round_actor_comes_from_the_handle_never_from_content(w):
    v = w.play(J.full_agreement()[:1])
    bad = dict(J.full_agreement()[1][2], actor="owner")  # a declared author is not accepted
    with pytest.raises(JudgementRejected):
        w.lucy.assess(v["thread_id"], bad, idempotency_key="a", expected_parent=v["last_hash"])
    v = w.lucy.assess(v["thread_id"], J.full_agreement()[1][2], idempotency_key="b",
                      expected_parent=v["last_hash"])  # fmt: skip
    assert v["rounds"][-1]["actor"] == "assistant"


def test_handles_need_the_entitled_authenticated_owner(w):
    with pytest.raises(C.CollaborationError):
        C.OwnerCollaboration(Principal(), w.svc, w.store.bind(w.uid, "owner"))
    no_feature = principal(w.p.user_id, features=())
    with pytest.raises(Forbidden):
        C.OwnerCollaboration(no_feature, w.svc, w.store.bind(w.uid, "owner"))
    with pytest.raises(Forbidden):
        C.OwnerCollaboration(principal(w.p.user_id, onboarded=False), w.svc,
                             w.store.bind(w.uid, "owner"))  # fmt: skip
    with pytest.raises(C.CollaborationError):  # the store must be bound to this owner...
        C.OwnerCollaboration(w.p, w.svc, w.store.bind(str(uuid.uuid4()), "owner"))
    with pytest.raises(C.CollaborationError):  # ...and to the handle's actor
        C.OwnerCollaboration(w.p, w.svc, w.store.bind(w.uid, "assistant"))
    with pytest.raises(C.CollaborationError):
        C.AssistantCollaboration(w.p, w.svc, w.store.bind(w.uid, "owner"))
    v = w.open()
    w.owner.principal = no_feature  # the entitlement is re-checked on every call
    with pytest.raises(Forbidden):
        w.owner.read(v["thread_id"])


# ============================================================================ ownership
def test_another_owner_cannot_read_or_use_the_thread_or_run(w):
    v = w.play(J.full_agreement())
    other = principal()
    oid = str(other.user_id)
    o = C.OwnerCollaboration(other, w.svc, w.store.bind(oid, "owner"))
    a = C.AssistantCollaboration(other, w.svc, w.store.bind(oid, "assistant"))
    for call in (lambda: o.read(v["thread_id"]), lambda: a.read(v["thread_id"]),
                 lambda: o.threads_for_run(w.run.id),
                 lambda: o.open_thread(w.run.id, idempotency_key="x"),
                 lambda: o.carry_forward(v["thread_id"], idempotency_key="y"),
                 lambda: o.argue(v["thread_id"], argument("A9"), idempotency_key="z",
                                 expected_parent=v["last_hash"])):  # fmt: skip
        with pytest.raises(C.NotFound):
            call()


class LeakyStore:
    """A repository double with no ownership filtering (absent or misconfigured RLS)."""

    def __init__(self, inner, user_id, actor):
        self.inner, self.user_id, self.actor = inner, user_id, actor

    def load(self, thread_id):
        return next(t for t in self.inner._threads.values() if t.id == thread_id)

    def __getattr__(self, name):
        return getattr(self.inner.bind(self.user_id, self.actor), name)


class LeakyResearch:
    def __init__(self, repo):
        self.repo = repo

    def get(self, run_id):
        return self.repo._rows[run_id]  # any owner's run


def test_application_ownership_check_does_not_depend_on_the_store(w):
    v = w.play(J.full_agreement())
    other = principal()
    oid = str(other.user_id)
    svc = copy.copy(w.svc)
    svc.repo = LeakyResearch(w.svc.repo)
    o = C.OwnerCollaboration(other, svc, LeakyStore(w.store, oid, "owner"))
    with pytest.raises(C.NotFound):  # the store returned it; the service still refuses
        o.read(v["thread_id"])
    with pytest.raises(C.NotFound):
        o.open_thread(w.run.id, idempotency_key="x")
    mine = C.OwnerCollaboration(w.p, svc, LeakyStore(w.store, w.uid, "owner"))
    assert mine.read(v["thread_id"])["thread_id"] == v["thread_id"]  # positive control


# ======================================================================== idempotency
def test_retries_are_idempotent_and_a_reused_key_never_changes_content(w):
    v1 = w.open("open-x")
    assert w.open("open-x")["thread_id"] == v1["thread_id"]  # same thread on retry
    with pytest.raises(C.IdempotencyConflict):
        w.open("open-x", anchor=1)
    arg = J.full_agreement()[0][2]
    v2 = w.owner.argue(v1["thread_id"], arg, idempotency_key="r1",
                       expected_parent=v1["last_hash"])  # fmt: skip
    again = w.owner.argue(
        v1["thread_id"], arg, idempotency_key="r1", expected_parent=v1["last_hash"]
    )  # a retry with the old parent
    assert again == v2 and len(again["rounds"]) == 1
    with pytest.raises(C.IdempotencyConflict):
        w.owner.argue(v1["thread_id"], dict(arg, claim_summary="Different."),
                      idempotency_key="r1", expected_parent=v2["last_hash"])  # fmt: skip
    with pytest.raises(C.StoreRefused):
        w.owner.argue(v1["thread_id"], arg, idempotency_key="", expected_parent=v2["last_hash"])
    assert len(w.owner.read(v1["thread_id"])["rounds"]) == 1


def test_stale_clients_and_concurrent_appends_cannot_fork_the_thread(w):
    v = w.play(J.full_agreement()[:1])
    with pytest.raises(C.StaleParent):
        w.lucy.assess(v["thread_id"], J.full_agreement()[1][2], idempotency_key="s",
                      expected_parent=v["header_hash"])  # fmt: skip
    results, barrier = [], threading.Barrier(2)

    def go(i):
        barrier.wait()
        try:
            w.owner.argue(v["thread_id"], argument(f"A{i + 5}"), idempotency_key=f"c{i}",
                          expected_parent=v["last_hash"])  # fmt: skip
            results.append("ok")
        except C.StaleParent:
            results.append("stale")

    ts = [threading.Thread(target=go, args=(i,)) for i in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(results) == ["ok", "stale"]
    rounds = w.owner.read(v["thread_id"])["rounds"]
    assert [r["seq"] for r in rounds] == [1, 2]


def test_concurrent_identical_retries_create_one_round(w):
    v = w.play(J.full_agreement()[:1])
    out, barrier = [], threading.Barrier(3)

    def go():
        barrier.wait()
        out.append(w.lucy.assess(v["thread_id"], J.full_agreement()[1][2],
                                 idempotency_key="same", expected_parent=v["last_hash"]))  # fmt: skip

    ts = [threading.Thread(target=go) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(out) == 3 and all(len(x["rounds"]) == 2 for x in out)


def test_agreement_against_a_superseded_snapshot_is_refused(w):
    v = w.play(J.full_agreement()[:1])
    old = v["current_snapshot"]["snapshot_hash"]
    v = w.do(v, "assessment", J.full_agreement()[1][2], "s1")
    with pytest.raises(JudgementRejected) as e:
        w.do(v, "agreement", J.agreement(old), "ag")
    assert "agreement_not_current_snapshot" in e.value.codes()
    assert len(w.owner.read(v["thread_id"])["agreements"]) == 0


# ========================================================== frozen threads and carry-forward
def superseded(w):
    v = w.agree(w.play(J.full_agreement()))
    w.run = J.approved_revision(w.svc, w.svc.repo.get(w.run.id))
    return v


def test_a_superseding_revision_freezes_the_thread(w):
    v = superseded(w)
    r = w.owner.read(v["thread_id"])
    assert r["status"] == "anchor_superseded" and r["appendable"] is False
    assert r["rounds"] == v["rounds"]  # still readable, unchanged
    with pytest.raises(C.ThreadFrozen):
        w.owner.argue(v["thread_id"], argument("A2"), idempotency_key="late",
                      expected_parent=v["last_hash"])  # fmt: skip
    with pytest.raises(C.ThreadFrozen):  # the store refuses it independently
        st = w.store.bind(w.uid, "owner").load(v["thread_id"])
        rnd = scenario._round(st.thread.header_hash, 4, "argument", "owner", argument("A2"),
                              st.thread.last_hash, None)  # fmt: skip
        w.store.bind(w.uid, "owner").append_round(v["thread_id"], rnd, "late2")


def test_carry_forward_is_explicit_once_and_keeps_adjustments_pending(w):
    v = superseded(w)
    c = w.owner.carry_forward(v["thread_id"], idempotency_key="cf")
    assert w.owner.carry_forward(v["thread_id"], idempotency_key="cf") == c  # retry
    with pytest.raises(C.AlreadyCarriedForward):
        w.owner.carry_forward(v["thread_id"], idempotency_key="cf2")
    assert c["anchor"] == {"kind": "revision", "seq": 1,
                           "anchor_hash": w.run.revisions[0].revision_hash}  # fmt: skip
    assert c["carried_from"]["thread_id"] == v["thread_id"]
    assert c["carried_from"]["thread"] == v["header_hash"]
    assert c["carried_from"]["snapshot_hash"] == v["current_snapshot"]["snapshot_hash"]
    s = c["current_snapshot"]
    assert s["active_layer"] == [] and [p["id"] for p in s["pending_reassessment"]] == ["J1"]
    assert s["values"]["squad"]["home"] == "-0.15"  # the revision alone: J1 is excluded
    assert c["rounds"][0]["kind"] == "carry_forward" and c["rounds"][0]["actor"] == "owner"
    c2 = w.agree(c, "agree-carried")
    assert c2["agreements"][0]["pending_not_covered"] == ["J1"]  # never implies reassessment
    # Lucy reassesses against the new anchor: the revision already incorporates the concern
    c3 = w.do(c2, "argument", argument("A2"), "a2")
    c4 = w.do(c3, "assessment", lucy("S2", "A2", owner_only("A2.e1"),
                                     [{"op": "withdraw", "target_id": "J1"}]), "s2")  # fmt: skip
    assert c4["current_snapshot"]["pending_reassessment"] == []
    assert w.owner.read(v["thread_id"])["status"] == "anchor_superseded"  # source frozen


def test_only_a_superseded_thread_is_carried_forward(w):
    v = w.play(J.full_agreement())
    with pytest.raises(C.CollaborationError, match="superseded"):
        w.owner.carry_forward(v["thread_id"], idempotency_key="cf")


# ================================================================== conditional scenarios
def test_conditional_scenarios_persist_with_their_analytics(w):
    v = w.play([("argument", "owner", argument(elements=FACT_ELEMENTS)),
                ("assessment", "assistant",
                 lucy("S1", "A1", FACT_OK,
                      [add("J1", "-0.05", ["A1.e2"], conditional=True, conditions=["C1"]),
                       add("J2", "-0.05", ["A1.e2"], event_key="home:y", category="conditions",
                           mechanism="motivation", conditional=True, conditions=["C2"])],
                      outcome="conditional_agreement",
                      conditions=[cond("C1"), cond("C2")]))])  # fmt: skip
    s = v["current_snapshot"]
    assert s["conditional"] and s["unconditional"] is not None
    assert {tuple(c["conditions_holding"]) for c in s["condition_scenarios"]} == {("C1",), ("C2",)}
    a = s["analytics"]
    assert a["unconditional"] and len(a["condition_scenarios"]) == 2
    with pytest.raises(JudgementRejected) as e:  # never agreed as unconditional
        w.agree(v)
    assert "unconditional_agreement_with_open_conditions" in e.value.codes()
    v = w.agree(v, "agree-c", conditional=True, conditions=["C1", "C2"])
    assert v["agreements"][0]["conditional"] and v["agreements"][0]["condition_ids"] == ["C1", "C2"]
    assert w.owner.read(v["thread_id"])["verification"]["replay"] == "reproduced"


# =============================================================== historical analytics
def test_original_analytics_are_preserved_under_a_new_goal_model(w, monkeypatch):
    v = w.play(J.full_agreement())
    original = v["current_snapshot"]["analytics"]
    real = goal_model.markets
    monkeypatch.setattr(goal_model, "GOAL_MODEL_VERSION", "2.0")
    monkeypatch.setattr(goal_model, "markets", lambda h, a: {k: x * 0.9 for k, x in
                                                             real(h, a).items()})  # fmt: skip
    r = w.owner.read(v["thread_id"])
    assert r["current_snapshot"]["analytics"] == original  # never overwritten
    assert r["verification"]["analytics"] == "original_preserved"
    assert any("Goal Model 1.1" in n and "2.0" in n for n in r["verification"]["notices"])
    rc = w.owner.recalculated(v["thread_id"])
    assert rc["label"] == "recalculated_not_original" and rc["same_versions_as_original"] is False
    assert rc["recalculated_under"]["goal_model_version"] == "2.0"
    assert rc["original_under"]["goal_model_version"] == "1.1"
    assert rc["analytics"]["scenario"] != original["scenario"]
    assert w.owner.read(v["thread_id"])["current_snapshot"]["analytics"] == original
    v2 = w.agree(r)  # the thread can be continued; the earlier figures stay as recorded
    assert v2["agreements"][0]["analytics_hash"] == v["current_snapshot"]["analytics_hash"]
    assert v2["verification"]["analytics"] == "original_preserved"


def test_same_version_analytics_that_do_not_reproduce_are_refused(w, monkeypatch):
    v = w.play(J.full_agreement())
    real = goal_model.markets
    monkeypatch.setattr(goal_model, "markets", lambda h, a: {k: x * 0.9 for k, x in
                                                             real(h, a).items()})  # fmt: skip
    with pytest.raises(C.ThreadUnverified, match="do not reproduce"):
        w.owner.read(v["thread_id"])


def test_rules_this_code_cannot_replay_are_never_reinterpreted(w, monkeypatch):
    v = w.play(J.full_agreement())
    monkeypatch.setattr(scenario, "REPLAY_POLICIES", {})
    r = w.owner.read(v["thread_id"])
    assert r["verification"]["integrity"] == "verified"
    assert r["verification"]["replay"] == "not_reproducible" and r["appendable"] is False
    with pytest.raises(C.ThreadFrozen):
        w.owner.argue(v["thread_id"], argument("A2"), idempotency_key="n",
                      expected_parent=v["last_hash"])  # fmt: skip


# ====================================================================== tampered records
@pytest.mark.parametrize("where", ["content", "snapshot", "analytics", "header", "actor",
                                   "drop_round", "initial"])  # fmt: skip
def test_tampered_stored_threads_are_refused_as_a_whole(w, where):
    v = w.agree(w.play(J.full_agreement()))
    st = w.store._threads[v["thread_id"]]
    t = st.thread
    rounds = list(t.rounds)
    r = rounds[1]
    if where == "content":
        c = copy.deepcopy(r.content)
        c["rationale"] = "Edited later."
        rounds[1] = scenario.Round(r.seq, r.kind, r.actor, c, r.content_hash, r.previous_hash,
                                   r.snapshot, r.round_hash)  # fmt: skip
    elif where == "snapshot":
        s = copy.deepcopy(r.snapshot)
        s["finals"]["home"] = "2.50"
        rounds[1] = scenario.Round(r.seq, r.kind, r.actor, r.content, r.content_hash,
                                   r.previous_hash, s, r.round_hash)  # fmt: skip
    elif where == "analytics":
        s = copy.deepcopy(r.snapshot)
        s["analytics"]["scenario"]["fair_odds"]["home"] = "1.01"
        rounds[1] = scenario.Round(r.seq, r.kind, r.actor, r.content, r.content_hash,
                                   r.previous_hash, s, r.round_hash)  # fmt: skip
    elif where == "actor":
        rounds[1] = scenario.Round(r.seq, r.kind, "owner", r.content, r.content_hash,
                                   r.previous_hash, r.snapshot, r.round_hash)  # fmt: skip
    elif where == "drop_round":
        rounds.pop(1)
    new_t = scenario.Thread(dict(t.header, state="B") if where == "header" else t.header,
                            t.header_hash,
                            dict(t.initial_snapshot, values=None) if where == "initial"
                            else t.initial_snapshot, tuple(rounds))  # fmt: skip
    keys = st.round_keys if where != "drop_round" else st.round_keys[:1] + st.round_keys[2:]
    w.store._threads[v["thread_id"]] = C.StoredThread(st.id, st.user_id, st.run_id, None, new_t,
                                                     st.idempotency_key, keys)  # fmt: skip
    with pytest.raises(C.ThreadUnverified):
        w.owner.read(v["thread_id"])


def test_a_consistently_rehashed_forgery_is_caught_by_replay(w):
    """Even with every hash recomputed, a snapshot the rules do not produce is refused."""
    v = w.play(J.full_agreement())
    st = w.store._threads[v["thread_id"]]
    t = st.thread
    r = t.rounds[1]
    s = {k: x for k, x in r.snapshot.items() if k not in ("snapshot_hash", "analytics",
                                                          "analytics_hash")}  # fmt: skip
    s["finals"] = {"home": "2.50", "away": s["finals"]["away"]}
    s = {**s, "snapshot_hash": sealing.digest(s)}
    s["analytics"] = scenario.analytics_for(s)
    s["analytics_hash"] = sealing.digest(s["analytics"])
    forged = scenario._round(t.header_hash, 2, r.kind, r.actor, r.content, r.previous_hash, s)
    w.store._threads[v["thread_id"]] = C.StoredThread(
        st.id, st.user_id, st.run_id, None,
        scenario.Thread(t.header, t.header_hash, t.initial_snapshot, (t.rounds[0], forged)),
        st.idempotency_key, st.round_keys)  # fmt: skip
    with pytest.raises(C.ThreadUnverified, match="does not reproduce"):
        w.owner.read(v["thread_id"])


def test_a_thread_on_tampered_research_is_refused(w):
    v = w.play(J.full_agreement())
    w.svc.repo._rows[w.run.id].record["proposal"]["summary"] = "tampered"
    with pytest.raises(C.ThreadUnverified):
        w.owner.read(v["thread_id"])


def test_carry_forward_provenance_must_verify(w):
    v = superseded(w)
    c = w.owner.carry_forward(v["thread_id"], idempotency_key="cf")
    st = w.store._threads[c["thread_id"]]
    w.store._threads[c["thread_id"]] = C.StoredThread(st.id, st.user_id, st.run_id, None,
                                                     st.thread, st.idempotency_key,
                                                     st.round_keys)  # fmt: skip
    with pytest.raises(C.ThreadUnverified, match="provenance"):
        w.owner.read(c["thread_id"])


# =========================================================================== states
def test_state_c_threads_are_qualitative_only():
    w = World("C")
    v = w.open()
    assert v["state"] == "C" and v["current_snapshot"]["values"] is None
    assert v["current_snapshot"]["analytics"] is None
    assert v["verification"]["analytics"] == "none"
    with pytest.raises(C.CollaborationError):
        w.owner.open_thread(w.run.id, anchor=1, idempotency_key="rev")


def test_state_b_threads_persist_and_replay():
    w = World("B_fresh")
    a = add("J1", "-0.05", ["A1.e1"])
    a["adj"]["incorporation_basis"] = "The market priced the injury, not the replacement."
    v = w.play([("argument", "owner", argument()),
                ("assessment", "assistant", lucy("S1", "A1", owner_only(), [a]))])  # fmt: skip
    assert v["state"] == "B" and v["verification"]["replay"] == "reproduced"


def test_legacy_research_without_structured_findings_is_supported(monkeypatch):
    from diski9.match_research import lifecycle, policy
    from diski9.research_eval import structured_examples as X

    from .test_phase9_cp95f2 import _sealed, without_findings

    raw, ctx, _ = X.case("A")
    monkeypatch.setattr(policy, "FINDINGS_REQUIRED", False)
    svc, run = _sealed(without_findings(raw), ctx)
    monkeypatch.setattr(policy, "FINDINGS_REQUIRED", True)
    p = principal()
    uid = str(p.user_id)
    repo = svc.repo
    repo._rows[run.id].user_id = uid  # the legacy run belongs to this owner
    store = C.InMemoryJudgementStore(repo)
    owner = C.OwnerCollaboration(p, lifecycle.ResearchService(repo), store.bind(uid, "owner"))
    v = owner.open_thread(run.id, idempotency_key="legacy")
    assert v["verification"]["replay"] == "reproduced"
    assert "structured_findings" not in repo.get(run.id).record["proposal"]


def _rehashed_analytics(snap, version):
    """Analytics forged under another Goal Model version, with a recomputed seal."""
    s = copy.deepcopy(snap)
    s["analytics"]["goal_model_version"] = version
    s["analytics"]["scenario"]["probabilities"]["home"] = "0.9000"
    s["analytics_hash"] = sealing.digest(s["analytics"])
    return s


def test_round_hashes_bind_the_sealed_analytics(w):
    """Re-sealed analytics claiming an older Goal Model cannot be recomputed for
    comparison, so the round hash is what detects the substitution."""
    v = w.play(J.full_agreement())
    st = w.store._threads[v["thread_id"]]
    t = st.thread
    r = t.rounds[1]
    bad = scenario.Round(r.seq, r.kind, r.actor, r.content, r.content_hash, r.previous_hash,
                         _rehashed_analytics(r.snapshot, "0.9"), r.round_hash)  # fmt: skip
    w.store._threads[v["thread_id"]] = C.StoredThread(
        st.id, st.user_id, st.run_id, None,
        scenario.Thread(t.header, t.header_hash, t.initial_snapshot, (t.rounds[0], bad)),
        st.idempotency_key, st.round_keys)  # fmt: skip
    with pytest.raises(C.ThreadUnverified, match="round 2 does not match its hash"):
        w.owner.read(v["thread_id"])


def test_the_thread_header_binds_the_initial_snapshot_analytics(w):
    v = w.open()
    st = w.store._threads[v["thread_id"]]
    t = st.thread
    w.store._threads[v["thread_id"]] = C.StoredThread(
        st.id, st.user_id, st.run_id, None,
        scenario.Thread(t.header, t.header_hash, _rehashed_analytics(t.initial_snapshot, "0.9"),
                        ()),
        st.idempotency_key, ())  # fmt: skip
    with pytest.raises(C.ThreadUnverified, match="bound into the thread header"):
        w.owner.read(v["thread_id"])


def test_a_stored_thread_naming_another_owner_is_refused_even_with_a_matching_run(w):
    """Defence in depth: the thread's own stored owner is checked, not only its run's."""
    v = w.play(J.full_agreement())
    st = w.store._threads[v["thread_id"]]
    doctored = C.StoredThread(st.id, str(uuid.uuid4()), st.run_id, None, st.thread,
                              st.idempotency_key, st.round_keys)  # fmt: skip

    class Double:
        user_id, actor = w.uid, "owner"

        def load(self, thread_id):
            return doctored

    o = C.OwnerCollaboration(w.p, w.svc, Double())
    with pytest.raises(C.NotFound):
        o.read(v["thread_id"])


def test_a_carry_forward_naming_a_snapshot_the_source_never_had_is_refused(w, monkeypatch):
    v = superseded(w)
    src = w.store._threads[v["thread_id"]]
    run = w.svc.repo.get(w.run.id)
    real = scenario.current_snapshot
    monkeypatch.setattr(scenario, "current_snapshot",
                        lambda t: {**real(t), "snapshot_hash": "f" * 64}
                        if t is src.thread else real(t))  # fmt: skip
    tid = str(uuid.uuid4())
    new = scenario.carry_forward(src.thread, run, w.svc.verify(run.id), anchor=1, thread_id=tid)
    monkeypatch.undo()
    w.store.bind(w.uid, "owner").insert_thread(
        C.StoredThread(tid, w.uid, run.id, src.id, new, "cf-forged", ("cf-forged-r",))
    )
    with pytest.raises(C.ThreadUnverified, match="provenance"):
        w.owner.read(tid)


# ======================================================== F4 close-out clarifications
# Reference outputs of the sealed calculation, pinned per (Goal Model, calculation)
# version. If rounding, precision, the fair-odds formula or any other calculation
# behaviour changes, this fails until ``scenario.CALCULATION`` is updated (giving a new
# calculation version), so historical analytics recorded under the old version are
# preserved rather than wrongly re-derived and refused.
REFERENCE_FINALS = [("1.40", "1.10"), ("0.00", "0.00"), ("3.25", "0.45"), ("10.00", "10.00")]
CALCULATION_PINS = {
    ("1.1", "a4fb8ccb2fa8f326"): "e642916306ff04e5e8f9bb49ebe33c69b20fdc012560ca4ca0a9f98fcbf93ea9",
}


def test_calculation_behaviour_is_pinned_to_its_version():
    key = (goal_model.GOAL_MODEL_VERSION, scenario.CALCULATION_VERSION)
    outputs = [scenario._markets({"home": h, "away": a}) for h, a in REFERENCE_FINALS]
    assert key in CALCULATION_PINS, f"new versions {key}: pin their reference outputs"
    assert sealing.digest(outputs) == CALCULATION_PINS[key], (
        "calculation behaviour changed without a new calculation version: update "
        "scenario.CALCULATION so historical analytics are preserved, not refused"
    )


def test_a_new_calculation_version_preserves_history_under_the_same_goal_model(w, monkeypatch):
    """Exact recalculation needs both recorded versions; a changed calculation (here,
    different rounding) under an unchanged Goal Model leaves the originals standing."""
    v = w.play(J.full_agreement())
    original = v["current_snapshot"]["analytics"]
    real = scenario._markets
    monkeypatch.setattr(scenario, "CALCULATION_VERSION", "f" * 16)  # unsupported/new
    monkeypatch.setattr(scenario, "_markets", lambda f: {
        k: {m: (x[:4] if x else x) for m, x in d.items()} for k, d in real(f).items()})  # fmt: skip
    r = w.owner.read(v["thread_id"])
    assert r["verification"]["analytics"] == "original_preserved"
    assert r["current_snapshot"]["analytics"] == original
    assert any("calculation a4fb8ccb2fa8f326" in n for n in r["verification"]["notices"])


def test_a_carried_thread_can_be_continued_and_carried_again(w):
    """Once per source, not once per chain: T1 -> T2 (revision 1) -> T3 (revision 2)."""
    v1 = superseded(w)
    t2 = w.owner.carry_forward(v1["thread_id"], idempotency_key="cf1")
    t2 = w.do(t2, "argument", argument("A2"), "t2-a")
    t2 = w.do(t2, "assessment", lucy("S2", "A2", owner_only("A2.e1"),
                                     [{"op": "withdraw", "target_id": "J1"}]), "t2-s")  # fmt: skip
    assert t2["status"] == "active" and t2["current_snapshot"]["pending_reassessment"] == []
    w.run = J.approved_revision(w.svc, w.svc.repo.get(w.run.id),
                                at=J.REVISED_AT + timedelta(hours=2))  # fmt: skip
    assert w.owner.read(t2["thread_id"])["status"] == "anchor_superseded"
    t3 = w.owner.carry_forward(t2["thread_id"], idempotency_key="cf2")
    assert t3["anchor"]["seq"] == 2 and t3["carried_from"]["thread_id"] == t2["thread_id"]
    second = w.open("open-again")  # independent threads on a current anchor remain possible
    assert second["thread_id"] not in (v1["thread_id"], t2["thread_id"], t3["thread_id"])


def test_an_idempotent_retry_never_becomes_a_new_action(w):
    v = w.play(J.full_agreement())
    snap = v["current_snapshot"]["snapshot_hash"]
    agreed = w.do(v, "agreement", J.agreement(snap), "agree-1")
    w.run = J.approved_revision(w.svc, w.svc.repo.get(w.run.id))  # anchor superseded
    retry = w.owner.agree(v["thread_id"], J.agreement(snap), idempotency_key="agree-1",
                          expected_parent=v["last_hash"])  # fmt: skip
    assert len(retry["rounds"]) == len(agreed["rounds"])  # the stored round, nothing new
    assert retry["agreements"] == agreed["agreements"] and retry["status"] == "anchor_superseded"
    with pytest.raises(C.ThreadFrozen):  # a new key is a new action: refused on a frozen thread
        w.owner.agree(v["thread_id"], J.agreement(snap), idempotency_key="agree-2",
                      expected_parent=agreed["last_hash"])  # fmt: skip
    w.owner.principal = principal(w.p.user_id, features=())  # entitlement still checked
    with pytest.raises(Forbidden):
        w.owner.agree(v["thread_id"], J.agreement(snap), idempotency_key="agree-1",
                      expected_parent=v["last_hash"])  # fmt: skip
    other = principal()  # ownership still checked: another owner's retry finds nothing
    o = C.OwnerCollaboration(other, w.svc, w.store.bind(str(other.user_id), "owner"))
    with pytest.raises(C.NotFound):
        o.agree(v["thread_id"], J.agreement(snap), idempotency_key="agree-1",
                expected_parent=v["last_hash"])  # fmt: skip
    with pytest.raises(C.NotFound):
        o.open_thread(w.run.id, idempotency_key="open-1")


def test_research_is_verified_even_when_the_thread_cannot_be_replayed(w, monkeypatch):
    """On the not-reproducible path replay never reaches ``anchor_of``, so the service's
    own research verification is the safeguard there (not merely a clearer error)."""
    v = w.play(J.full_agreement())
    monkeypatch.setattr(scenario, "REPLAY_POLICIES", {})
    assert w.owner.read(v["thread_id"])["verification"]["replay"] == "not_reproducible"
    w.svc.repo._rows[w.run.id].record["proposal"]["summary"] = "tampered"
    with pytest.raises(C.ThreadUnverified, match="research"):
        w.owner.read(v["thread_id"])
