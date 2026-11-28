"""Phase 8 R3 review refinements (Match Lab side): a preserved saved estimate with zero
effective adjustment, absolute-estimate consistency at the adjustment limits, and
stamp validation parity with the server."""

from __future__ import annotations

import itertools

import pytest

from diski9.app import lab
from diski9.app.app import RESET_BUTTONS, lab_update, unchanged
from diski9.backend.services import your_view as yv
from diski9.screener import goal_model as gm

FID = 77


def payload(home: float, away: float) -> dict:
    return {
        "fixture": {"id": FID, "home": "Home FC", "away": "Away FC"},
        "goal_model": {
            "available": True,
            "estimated_goals": {"home": home, "away": away},
            "probabilities": gm.markets(home, away),
        },  # fmt: skip
    }


def state(ctx=(0.0, 0.0), cats=None, manual=(0.0, 0.0)) -> dict:
    s = lab.new_state()
    s["context"] = {"home": ctx[0], "away": ctx[1]}
    for k, (h, a) in (cats or {}).items():
        s["cats"][k] = {"home": h, "away": a}
    s["manual"] = {"home": manual[0], "away": manual[1]}
    return s


# ------------------------------------------------------------------ 1. zero effective
def test_saved_estimate_equal_to_the_new_baseline_is_still_a_personal_view():
    """1.80 / 1.20 + 0.30 home = 2.10 / 1.20; the baseline becomes 2.10 / 1.20: the
    effective adjustment is zero but the saved personal opinion remains, with its
    provenance; a later move keeps it at 2.10 / 1.20."""
    r0, r1, r2 = payload(1.80, 1.20), payload(2.10, 1.20), payload(2.40, 1.10)
    saved = state(manual=(0.30, 0.0))
    store = lab.store_adjustment({}, FID, r0, saved)
    stamp0 = store[lab.CONTEXT_KEY][str(FID)]
    adj = lab.stored_adjustment(store, FID, r1)
    assert adj["manual"] == {"home": 0.0, "away": 0.0} and adj[lab.KEPT_KEY]
    assert lab.has_adjustment(adj)  # recognised as a personal view, not "no adjustment"
    assert lab.user_estimates(r1, adj) == {"home": 2.10, "away": 1.20}
    assert lab.adjusted_probabilities(lab.user_estimates(r1, adj)) == gm.markets(2.10, 1.20)
    assert "is kept at 2.10–1.20" in lab.adjustment_notice(store, FID, r1)
    # the mount / restore path keeps the marker, so the page still shows it as yours
    assert lab.has_adjustment(lab.normalise_state(adj))
    # nothing was written: the original stamp and adjustment are the provenance
    assert store[lab.CONTEXT_KEY][str(FID)] == stamp0 and store[str(FID)] == saved
    # the baseline moves again: still 2.10 / 1.20
    adj2 = lab.stored_adjustment(store, FID, r2)
    assert lab.user_estimates(r2, adj2) == {"home": 2.10, "away": 1.20}
    # the server agrees (absolute goals from the original stamp and adjustment)
    assert yv.saved_goals(yv.parse_stamp(stamp0), yv.clean_state(saved)) == {
        "home": 2.10, "away": 1.20}  # fmt: skip


def test_an_input_that_changes_nothing_writes_nothing_but_reset_and_edits_revise():
    r0, r1 = payload(1.80, 1.20), payload(2.10, 1.20)
    store = lab.store_adjustment({}, FID, r0, state(manual=(0.30, 0.0)))
    prior = lab.stored_adjustment(store, FID, r1)
    # an unusable value: the numbers are unchanged, so the callback writes nothing
    new, msgs = lab_update(r1, "ctx-home", "not a number", prior)
    assert msgs and unchanged(new, prior)
    # the same value typed again: unchanged
    new, _ = lab_update(r1, "lab-home-input", 2.10, prior)
    assert unchanged(new, prior)
    # Reset is always a revision (it is in RESET_BUTTONS): back to the baseline, removed
    assert "lab-reset" in RESET_BUTTONS
    reset, _ = lab_update(r1, "lab-reset", None, prior)
    reset.pop(lab.KEPT_KEY, None)
    assert lab.is_empty(reset)
    # a real edit is an explicit revision against the latest baseline
    edit, _ = lab_update(r1, "lab-home-input", 2.30, prior)
    assert not unchanged(edit, prior)
    edit.pop(lab.KEPT_KEY, None)
    assert lab.user_estimates(r1, edit) == {"home": 2.30, "away": 1.20}


# ------------------------------------------------------------------ 2. limits
BASES = [(0.05, 0.05), (0.50, 2.00), (1.80, 1.20), (3.45, 0.75), (6.00, 6.00), (9.99, 0.01)]
STATES = [
    state(manual=(0.30, 0.0)),
    state(
        ctx=(1.0, -1.0), cats={"squad": (2.0, -2.0), "fitness": (-0.35, 0.4)}, manual=(0.15, -0.25)
    ),  # fmt: skip
    state(
        ctx=(-1.0, 1.0), cats={k: (2.0, 2.0) for k in lab.CATEGORY_KEYS}, manual=(10.0, 10.0)
    ),  # raw far above 10: clipped  # fmt: skip
    state(
        ctx=(-1.0, -1.0), cats={k: (-2.0, -2.0) for k in lab.CATEGORY_KEYS}, manual=(-10.0, -10.0)
    ),  # raw below 0: clipped  # fmt: skip
    state(cats={"tactics": (0.01, -0.01)}, manual=(-0.01, 0.01)),  # sub-cent edges
]


@pytest.mark.parametrize(("was", "now"), list(itertools.permutations(BASES, 2)))
def test_re_expression_never_changes_the_saved_absolute_estimate(was, now):
    r0, r1 = payload(*was), payload(*now)
    for s in STATES:
        store = lab.store_adjustment({}, FID, r0, s)
        saved = lab.breakdown(lab.baseline_rounded(r0), s)
        final = {side: saved[side]["final"] for side in lab.SIDES}
        adj = lab.stored_adjustment(store, FID, r1)
        shown = lab.user_estimates(r1, adj)
        assert shown == final  # display
        assert lab.adjusted_probabilities(shown) == gm.markets(final["home"], final["away"])
        backend = yv.saved_goals(yv.parse_stamp(store[lab.CONTEXT_KEY][str(FID)]),
                                 yv.clean_state(s))  # fmt: skip
        assert backend == final  # the submitted value
        # the re-expressed numbers are always savable (within the server's limits)
        clean = dict(adj)
        clean.pop(lab.KEPT_KEY)
        yv.clean_state(clean)
        assert all(abs(clean["manual"][side]) <= yv.MANUAL_MAX for side in lab.SIDES)
        # and a second move from the re-expressed view keeps the same estimate
        assert lab.user_estimates(r0, lab.stored_adjustment(store, FID, r0)) == final


# ------------------------------------------------------------------ 3. stamp parity
BAD = [
    None,
    "",
    "nonsense",
    f"1.1|{FID}|nan|1.00",
    f"1.1|{FID}|inf|1.00",
    f"1.1|{FID}|1e3|1.00",
    f"1.1|{FID}|-1.00|1.00",
    f"1.1|{FID}|1.5|1.00",
    f"|{FID}|1.00|1.00",
    f"a b|{FID}|1.00|1.00",
    f"1.1|{FID}|1.00|1.00|x",
    f"1.1|x{FID}|1.00|1.00",
    f"1.1|{FID}|123.00|1.00",
    f"{'m' * 33}|{FID}|1.00|1.00",
]
GOOD = [f"1.0|{FID}|1.00|1.00", f"mi1.0:abcdef012345|{FID}|2.10|0.95",
        f"goal-model-0.9|{FID}|0.05|9.99", f"mi1.1:0123456789ab|{FID}|1.00|1.00"]  # fmt: skip


def test_stamp_validation_matches_the_server():
    assert lab.STAMP_RE.pattern == yv._CONTEXT_RE.pattern
    for s in BAD:
        assert lab._stamp_parts(s) is None and yv.parse_stamp(s) is None, s
    for s in GOOD:  # earlier methodology versions stay valid
        assert lab._stamp_parts(s) is not None and yv.parse_stamp(s) is not None, s


@pytest.mark.parametrize("bad", [s for s in BAD if s] + [f"1.1|{FID + 1}|1.80|1.20"])
def test_invalid_or_other_fixture_stamps_are_never_used(bad):
    r1 = payload(2.10, 1.20)
    store = {str(FID): state(manual=(0.30, 0.0)), lab.CONTEXT_KEY: {str(FID): bad}}
    assert lab.preserved_estimate(store, FID, r1) is None
    assert lab.stored_adjustment(store, FID, r1) is None
