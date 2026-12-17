# ruff: noqa: F811
"""CP9.8 K4 capacity evidence: the real engine, registry and adapter with offline
providers, the restored persona, a maximal private profile, the full Talk window and
everything K4 adds (the index at its maximum, two prefetched earlier matches, a full recall
page), in a realistic and a pathological multi-tool sequence. Token counts are ESTIMATES
from character ratios (the Stage 4A calibration and its stress ratios); they are not
provider token counts. Printed figures are reported in the K4 report."""

from __future__ import annotations

import json
from datetime import timedelta

from tests.test_cp97_stage4a_turn_capacity import store, world  # noqa: F401 - fixtures


def _turn(tmp_path, monkeypatch, store, world, steps, ratio):  # noqa: F811
    from diski9.lucy import engine as eng
    from diski9.lucy import owner_profile as OP
    from diski9.lucy.demo import demo_owner, demo_runtime
    from diski9.lucy.service import LucyService
    from diski9.lucy.sessions import Turn
    from diski9.match_research.lifecycle import InMemoryRepository
    from tests import demo_store as D
    from tests import test_cp97_stage4a_turn_capacity as T

    owner = demo_owner(D.NOW).user_id
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"version": 1, "owner_user_id": owner, "preferred_name": "A" * 30,
                             "forms_of_address": list(OP.ADDRESS_FORMS),
                             "familiarity": "familiar", "banter": "playful",
                             "favourite_teams": ["T" * 60] * 3,
                             "football_interests": ["I" * 60] * 5}))  # fmt: skip
    p.chmod(0o600)
    monkeypatch.setenv(OP.ENV, str(p))
    provider = T.Provider(*steps, ratio=ratio)
    repo = InMemoryRepository()
    rt = demo_runtime(store, lambda: D.NOW, repo)
    svc = LucyService(store=store, runtime=rt, model=T.OpenAIConversationModel(provider.client()),
                      principal=lambda: demo_owner(D.NOW))  # fmt: skip
    _, own = svc._owner()
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    for _ in range(12):  # the full Talk window (24 messages, 15,840 characters)
        s.thread().add(Turn("owner", "o" * 420, D.NOW))
        s.thread().add(Turn("lucy", "l" * 900, D.NOW))
    others = [fid for fid in D.FIXTURES.values() if fid != D.MAIN] + list(range(9100, 9110))
    for k, fid in enumerate(others):  # 13 other discussions: the index at its maximum
        th = s.thread(fid)
        for j in range(4):
            at = D.NOW - timedelta(hours=k + 1, minutes=j)
            th.add(Turn("owner", f"{'Glenmoor' if j == 0 else 'x'} " + "w" * 600, at))
            th.add(Turn("lucy", "r" * 900, at))
    sizes, real = [], eng.estimate_input_tokens
    monkeypatch.setattr(
        eng, "estimate_input_tokens", lambda *a: sizes.append(real(*a)) or sizes[-1]
    )
    res = eng.run_turn(
        rt,
        own,
        s,
        "Compare with Glenmoor and Harwick from earlier, then both swaps.",
        model=svc.model,
        store=store,
        research=lambda fid: None,
        owner_tools=T._Tools(world),
        drafts=lambda *a: {},
        scenarios=lambda *a: {},
        fact_check=lambda a: {},
        your_view=lambda *a: {},
        market=lambda fid: {},
        owner_marks=(eng.SPOKEN_MARK,),
    )
    monkeypatch.setattr(eng, "estimate_input_tokens", real)
    return res, [x["input"] for x in provider.seen], sizes


def test_realistic_k4_worst_case_fits_the_unchanged_reservation(
    tmp_path, monkeypatch, store, world
):  # noqa: F811
    from diski9.lucy import engine as eng
    from tests import test_cp97_stage4a_turn_capacity as T

    recall = ("earlier_discussion", {"match": "Glenmoor", "page": 1})
    out = {}
    for name, ratio in (("calibrated", T.CALIBRATED), ("stress", T.STRESS)):
        steps = ([recall, T.snapshot()], [T.what_if(world, 1)], [T.what_if(world, 2)], "Both.")
        out[name] = _turn(tmp_path, monkeypatch, store, world, steps, ratio)
    res, seen, est = out["calibrated"]
    assert res.status == "completed" and len(seen) == 4
    assert sum(seen) <= eng.TURN_RESERVATION["openai_input"]
    res_s, seen_s, est_s = out["stress"]
    # stress: completes within the reservation, or the next request is refused unsent
    assert res_s.status == "completed" or res_s.detail.startswith("turn_limit:")
    assert sum(seen_s) <= eng.TURN_RESERVATION["openai_input"]
    assert all(e >= r for e, r in zip(est_s, seen_s, strict=False))  # estimate >= stress
    print(
        f"\nK4 realistic worst case: calibrated per-call {seen} total {sum(seen)}; "
        f"stress per-call {seen_s} total {sum(seen_s)} ({res_s.status}); "
        f"estimates {est_s}"
    )


def test_pathological_six_tool_turn_never_passes_the_reservation(
    tmp_path, monkeypatch, store, world
):  # noqa: F811
    from diski9.lucy import engine as eng
    from tests import test_cp97_stage4a_turn_capacity as T

    steps = (
        [("earlier_discussion", {"match": "Glenmoor", "page": 1}), T.snapshot()],
        [T.snapshot("draft_detail"), T.what_if(world, 1)],
        [T.snapshot("submission_detail"), T.what_if(world, 2)],
        "All of it.",
    )
    for name, ratio in (("calibrated", T.CALIBRATED), ("stress", T.STRESS)):
        res, seen, est = _turn(tmp_path, monkeypatch, store, world, list(steps), ratio)
        assert sum(seen) <= eng.TURN_RESERVATION["openai_input"], name
        assert res.status == "completed" or res.detail.startswith("turn_limit:"), name
        print(
            f"\nK4 pathological ({name}): per-call {seen} total {sum(seen)} "
            f"({res.status} {res.detail or ''}); estimates {est}"
        )
