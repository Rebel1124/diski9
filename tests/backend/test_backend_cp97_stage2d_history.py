"""CP9.7 Stage 2d: Stage 2a discussion history and the K-9 repeated-argument guard on
real PostgreSQL (``app_0014`` judgement threads; deferred from Stage 2a, record §8.4).

Rounds are written and read back through the production judgement repositories on
the web role (``PgWorld``); the history is derived exactly as ``JudgementDesk.view``
derives it (``repo.load(thread).thread`` -> ``effect_history.histories``); drafts go
through the production validator (``lucy.challenges.validate``) that runs before any
card, reservation or dispatch. Lucy's assessments are scripted stand-ins: this is
structural evidence of storage, retrieval and the guard, **not** of semantic novelty
detection or of Lucy's live behaviour (accepted limitations, Stage 2a record §8.3).
"""

from __future__ import annotations

import pytest
from test_backend_judgement import PgWorld, _count

from diski9.lucy import challenges as drafts
from diski9.match_research import effect_history as eh
from diski9.research_eval import judgement_examples as J
from tests.test_cp97_stage2a import REASON, _answer, _arg

RESEARCH = "-0.15"


@pytest.fixture
def w(engine):
    return PgWorld(engine)


def _effects(w, view):
    """The persisted thread's per-effect history, as the desk derives it."""
    return list(eh.histories(w.owner.repo.load(view["thread_id"]).thread).values())


def _validate(w, view, value="-0.25", *, kind=None, reason=None, area="squad", sem="replace",
              direction="down"):  # fmt: skip
    dview = {"available": True, "run_id": w.run.id, "anchor": {"kind": "original", "seq": None},
             "factors": [{"category": "squad", "side": "home", "value": RESEARCH,
                          "event_key": J.STRIKER, "ref": "categories.squad.effects[0]"}],
             "discussion": {"status": "active", "effects": _effects(w, view)}}  # fmt: skip
    args = {"area": area, "side": "home", "semantics": sem, "direction": direction,
            "value": value, "point": "My point.", "kind": None, "source": None,
            "condition": None, "reconsideration": kind, "new_reasoning": reason}  # fmt: skip
    return drafts.validate(args, dview, fixture_id=1, numbers=True)


def _writes(w):
    return (_count(w.engine, "SELECT count(*) FROM match_research.judgement_rounds"),
            _count(w.engine, "SELECT count(*) FROM match_research.usage_ledger"))  # fmt: skip


def _refused(w, view, code, **kw):
    before = _writes(w)
    out = _validate(w, view, **kw)
    assert out.problem == code and out.draft is None
    assert out.model_view()["status"] == "refused" and "for_lucy" in out.model_view()
    assert _writes(w) == before  # no round, no reservation, nothing dispatched
    return out


def test_history_persists_and_the_guard_reads_it_from_postgresql(w):
    view = w.open()
    assert _validate(w, view).problem is None  # 1. first substantive argument
    view = w.play([("argument", None, _arg(1, "-0.25", text="The drop-off is larger.")),
                   ("assessment", None, _answer(1, "partial_agreement", "-0.05"))])  # fmt: skip
    [h] = _effects(w, view)
    assert h["substantive_rounds"] == 1 and h["status"] == "open"
    # the same values as the offline history (Stage 2a test), now read back from PostgreSQL
    assert (h["research_value"], h["current_value"]) == ("-0.05", "-0.10")
    assert h["rounds"][0]["value_before"] == "-0.05" and h["rounds"][0]["moved"]
    # 3. an unlabelled repeat is refused before any reservation
    _refused(w, view, "repeat_without_new_reason")
    _refused(w, view, "repeat_without_new_reason", kind="clarification", reason="as before")
    # 2. a later genuinely new consideration (structurally stated) is eligible
    assert _validate(w, view, kind="new_consideration", reason=REASON).problem is None


def test_settlement_rules_and_reopening_on_postgresql(w):
    view = w.play([("argument", None, _arg(1, "-0.25", text="The drop-off is larger.")),
                   ("assessment", None, J.assessment(
                       "S1", "A1", "constructive_disagreement",
                       [J.ea("A1.e1", "subjective_judgement", "unresolved", "n")], "no"))])  # fmt: skip
    # 4. a legitimate unresolved disagreement may settle with a value and a reason
    assert _validate(w, view, "-0.20", kind="settlement", reason=REASON).problem is None
    # 5. a settlement without substantive reasoning (or a value) is refused
    _refused(w, view, "settlement_without_rationale", value="-0.20", kind="settlement",
             reason="let us settle")  # fmt: skip
    _refused(w, view, "settlement_without_value", value=None, kind="settlement", reason=REASON)
    # a settlement recorded, which Lucy assesses without moving: a second one is refused
    settle = _arg(2, "-0.20", label=("settlement", REASON))
    view = w.do(view, "argument", settle)
    view = w.do(view, "assessment", J.assessment(
        "S2", "A2", "constructive_disagreement",
        [J.ea("A2.e1", "subjective_judgement", "unresolved", "n")], "no"))  # fmt: skip
    [h] = _effects(w, view)
    assert h["substantive_rounds"] == 2 and h["last_reconsideration"] == "settlement"
    assert not h["last_settlement_accepted"]
    _refused(w, view, "settlement_already_considered", value="-0.20", kind="settlement",
             reason=REASON)  # fmt: skip


def test_a_settled_effect_reopens_only_for_a_new_consideration(w):
    view = w.play([("argument", None, _arg(1, "-0.20")),
                   ("assessment", None, _answer(1, "full_agreement", "-0.05"))])  # fmt: skip
    [h] = _effects(w, view)
    assert h["status"] == "resolved" and h["resolved_by"] == "full_agreement"
    _refused(w, view, "already_settled", value="-0.25", kind="settlement", reason=REASON)
    _refused(w, view, "repeat_without_new_reason", value="-0.25")
    # 6. reopening after a genuinely new consideration
    for kind in ("new_evidence", "new_consideration", "magnitude_argument"):
        assert _validate(w, view, "-0.25", kind=kind, reason=REASON).problem is None, kind


def test_new_points_on_the_same_area_and_team_share_one_history(w):
    """7. Two new points (no research effect, no event key) on squad/home share one
    history: after the first is answered, a further point is eligible only when it is
    stated as a new consideration (accepted limitation, Stage 2a §8.3)."""
    first = _arg(1, "-0.10", event=None, text="Their keeper is out.")
    view = w.play([("argument", None, first),
                   ("assessment", None, J.assessment(
                       "S1", "A1", "constructive_disagreement",
                       [J.ea("A1.e1", "subjective_judgement", "unresolved", "n")], "no"))])  # fmt: skip
    shared = [h for h in _effects(w, view) if h["effect"]["event_key"] is None]
    assert len(shared) == 1 and shared[0]["substantive_rounds"] == 1
    _refused(w, view, "repeat_without_new_reason", value="-0.05", sem="add")
    out = _validate(w, view, "-0.05", sem="add", kind="new_consideration",
                    reason="an overnight coach journey cut their recovery to two days")  # fmt: skip
    assert out.problem is None and out.draft["semantics"] == "add"


def test_history_and_sealed_research_are_preserved(w):
    view = w.play([("argument", None, _arg(1, "-0.25")),
                   ("assessment", None, _answer(1, "partial_agreement", "-0.05"))])  # fmt: skip
    before = w.owner.read(view["thread_id"])
    record = w.seed.repo.get(w.run.id).record_hash
    for _ in range(3):  # refusals never write or alter anything
        _refused(w, view, "repeat_without_new_reason")
    after = w.owner.read(view["thread_id"])
    assert [r["round_hash"] for r in after["rounds"]] == [r["round_hash"] for r in before["rounds"]]
    assert after["last_hash"] == before["last_hash"]
    assert w.seed.repo.get(w.run.id).record_hash == record and w.research.verify(w.run.id) == []
