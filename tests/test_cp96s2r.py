"""CP9.6 Stage 2 live finding: "Lucy couldn't finish that answer" on a ratings question.

Root cause reproduced offline through the real Responses adapter and turn engine: the
provider reports prompt-cache hits as ``input_tokens_details.cached_tokens``; the adapter
records them as ``openai_cached_input``, a unit the turn's reservation does not list, so
the engine's pre-dispatch room check treated ANY cached input as over the limit and
refused the next call. A turn that needed a tool after a cached first call (a follow-up
in an existing conversation, minutes after the previous one) therefore always ended at
``turn_limit``. Cached input now counts as input for that check.

Also covered: structured, content-free failure diagnostics; failure wording that does not
blame the question and never promises "no charge"; incomplete and failed provider
responses are recognised instead of surfacing as an empty reply.
"""

from __future__ import annotations

import json
import logging

import pytest

from diski9.app import power_tempo
from diski9.football_tools import FootballStore
from diski9.football_tools.research_input import cached_payload
from diski9.lucy import engine as eng
from diski9.lucy.demo import demo_owner, demo_runtime
from diski9.lucy.model import ModelFailure, OpenAIConversationModel
from diski9.lucy.service import LucyService
from diski9.match_research.lifecycle import InMemoryRepository

from . import demo_store as D
from .research_fakes import FakeClient

QUESTION = "Where does each side rank on Power and Tempo right now? A short bulleted list, please."


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("lucy_s2r") / "demo.sqlite"
    D.build(path)
    return FootballStore(f"sqlite:///{path}", clock=lambda: D.NOW)


def clock():
    return D.NOW


def message(text, *, inp=1800, cached=0, out=120, status="completed", why=None):
    usage = {"input_tokens": inp + cached, "output_tokens": out,
             "input_tokens_details": {"cached_tokens": cached}}  # fmt: skip
    r = {
        "status": status,
        "usage": usage,
        "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
    }
    if why:
        r["incomplete_details"] = {"reason": why}
    return r


def tool_call(name, *, inp=1800, cached=0, out=30):
    return {"status": "completed",
            "usage": {"input_tokens": inp + cached, "output_tokens": out,
                      "input_tokens_details": {"cached_tokens": cached}},
            "output": [{"type": "function_call", "call_id": "t1", "name": name,
                        "arguments": "{}"}]}  # fmt: skip


def ranks_from_tool(payload):
    """The 'model' writes its bullets from the tool output it was given (as the live model
    does): the current values in ``focus_teams``."""
    out = next(i for i in payload["input"] if i.get("type") == "function_call_output")
    focus = json.loads(out["output"])["league"]["focus_teams"]
    lines = [f"- **{t['team']}**: Power {t['values']['power_rank']}, "
             f"Tempo {t['values']['tempo_rank']}" for t in focus]  # fmt: skip
    return message("\n".join(lines), inp=900, cached=4096, out=90)


def service(store, client, repo=None):
    rt = demo_runtime(store, clock, repo or InMemoryRepository())
    return LucyService(store=store, runtime=rt, model=OpenAIConversationModel(client),
                       principal=lambda: demo_owner(D.NOW))  # fmt: skip


def conversation(store, *ranking_turn):
    """A follow-up in an existing conversation, as in the live City v Chelsea thread: three
    earlier exchanges, one recent-form exchange with a tool, then the ratings question
    whose first call is a prompt-cache hit."""
    script = [message("Hello, happy to help."), message("Short answer."),
              message("Another answer."), tool_call("recent_form"),
              message("Form answer.", cached=2048), *ranking_turn]  # fmt: skip
    svc = service(store, FakeClient(*script))
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    for q in ("Hi Lucy", "First question", "Second question", "How is the form?"):
        _, r = svc.send(s.session_id, q)
        assert r.status == "completed", r
    return svc, s


def match_lab_card(store):
    with store.read() as conn:
        payload = json.loads(cached_payload(conn, D.MAIN).payload)
    vm = power_tempo.view_model(store.engine, D.MAIN, payload, D.NOW)
    return {vm[f"{side}_name"]: vm[side]["display"] for side in ("home", "away")}


def test_ratings_follow_up_after_a_cache_hit_completes_with_the_match_lab_ranks(store):
    svc, s = conversation(store, tool_call("team_ratings", inp=1500, cached=3584),
                          ranks_from_tool)  # fmt: skip
    _, res = svc.send(s.session_id, QUESTION)
    assert res.status == "completed", (res.reason, res.detail)
    assert res.model_calls == 2
    for team, d in match_lab_card(store).items():  # the figures the Match Lab card shows
        assert f"**{team}**: Power {d['power_rank']}, Tempo {d['tempo_rank']}" in res.reply
    assert res.usage["openai_cached_input"] == 3584 + 4096


def test_cached_input_counted_once_and_settled_at_its_own_price(store):
    """Owner confirmations: (1) the room check counts each input token once - the adapter
    reports ``input_tokens`` minus cached as ``openai_input`` and the cached part
    separately, and the check adds them back to exactly the provider's input total;
    (2) settlement still prices cached input at its own rate; (3) the reservation and the
    call and tool limits are unchanged."""
    from decimal import Decimal

    from diski9.match_research import budget
    from diski9.research_providers import pricing

    units = {"openai_input": 1500, "openai_cached_input": 3584, "openai_output": 30}
    assert eng._budget_units(units) == {"openai_input": 5084, "openai_output": 30}
    assert units["openai_cached_input"] == 3584  # the settlement usage is not altered
    # input 24,000 -> 64,000: owner-approved CP9.7 Stage 4A correction (output unchanged)
    # CP9.8 Stage B: 64,000 -> 108,000 (owner decision P9-CP98-B3-CAPACITY)
    assert eng.TURN_RESERVATION == {"openai_input": 108_000, "openai_output": 2_400}
    assert (eng.MAX_MODEL_CALLS, eng.MAX_TOOL_CALLS) == (4, 6)
    repo = InMemoryRepository()
    svc = service(store, FakeClient(tool_call("team_ratings", inp=1500, cached=3584),
                                    ranks_from_tool), repo=repo)  # fmt: skip
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, QUESTION)
    assert res.status == "completed"
    (row,) = [x for x in repo.ledger if x["units"].get("kind") == "settlement"]
    used = row["units"]["reported"]
    assert used == {"openai_input": 1500 + 900, "openai_cached_input": 3584 + 4096,
                    "openai_output": 30 + 90}  # fmt: skip
    est = pricing.estimate(used)
    assert Decimal(str(row["estimated_usd"])) == budget.q6(est)
    cached_rate = pricing.PRICES["openai_cached_input"]
    assert cached_rate < pricing.PRICES["openai_input"]  # cached charged at its own rate
    assert est == (pricing.PRICES["openai_input"] * 2400 + cached_rate * 7680
                   + pricing.PRICES["openai_output"] * 120)  # fmt: skip


def test_the_live_failure_is_reproduced_without_the_correction(store, monkeypatch):
    """Mutation check: counting cached input outside the reservation (the shipped
    behaviour) reproduces the live outcome exactly - turn_limit before the second call."""
    monkeypatch.setattr(eng, "_budget_units", lambda units: dict(units or {}))
    svc, s = conversation(store, tool_call("team_ratings", inp=1500, cached=3584),
                          ranks_from_tool)  # fmt: skip
    _, res = svc.send(s.session_id, QUESTION)
    assert res.status == "failed" and res.reason == "turn_limit"
    assert res.detail == "turn_limit:reserved_room_call_2" and res.model_calls == 1


def test_a_first_call_without_cache_hit_succeeded_before_and_after(store, monkeypatch):
    """Why Fulham v Brentford and the form question succeeded live: no cache hit on the
    first call, so the second (final) call was allowed even by the old check."""
    monkeypatch.setattr(eng, "_budget_units", lambda units: dict(units or {}))
    svc = service(store, FakeClient(tool_call("team_ratings"), ranks_from_tool))
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, "Who's stronger on Power and Tempo?")
    assert res.status == "completed"


# uncached input that, with 20,000 cached, leaves less than one call's allowance: 29,000 at
# the CP9.7 64,000 reservation (49,000 > 48,000); derived from the reservation so the
# boundary follows CP9.8's owner-approved 108,000 (62,000 + 20,000 > 81,000)
OVER = (eng.TURN_RESERVATION["openai_input"]
        - eng.TURN_RESERVATION["openai_input"] // eng.MAX_MODEL_CALLS - 20_000 + 1_000)  # fmt: skip


def test_the_reserved_room_still_limits_a_turn(store):
    """The correction does not widen the turn: input beyond the reservation still stops
    the next call before it is sent. (Stage 4A: scaled with the owner-approved 64,000-token
    input reservation; 49,000 used leaves less than one call's 16,000. CP9.8 Stage B: the
    same boundary at 108,000 - 82,000 used leaves less than one call's 27,000.)"""
    svc = service(store, FakeClient(tool_call("team_ratings", inp=OVER, cached=20_000),
                                    ranks_from_tool))  # fmt: skip
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, QUESTION)
    assert res.reason == "turn_limit" and res.detail == "turn_limit:reserved_room_call_2"
    assert res.model_calls == 1


def test_failure_wording_and_charge_note(store):
    svc = service(store, FakeClient(tool_call("team_ratings", inp=OVER, cached=20_000)))
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    _, res = svc.send(s.session_id, QUESTION)
    assert "simpler" not in res.message and "not a problem with your question" in res.message
    assert res.message.endswith(eng.CHARGED_NOTE) and "Nothing was charged" not in res.message
    notice = s.thread().turns[-1]
    assert notice.role == "notice" and notice.text == res.message
    for text in eng.MESSAGES.values():  # no failure text tells the owner to simplify
        assert "simpler" not in text
    assert eng.CHARGED_NOTE not in eng.owner_message("turn_limit", charged=False)


def test_diagnostics_are_structured_and_content_free(store, caplog):
    svc = service(store, FakeClient(tool_call("team_ratings", inp=OVER, cached=20_000)))
    s = svc.open()
    svc.set_context(s.session_id, D.MAIN)
    with caplog.at_level(logging.INFO, logger="diski9.lucy.engine"):
        _, res = svc.send(s.session_id, QUESTION)
    rec = [r for r in caplog.records if r.name == "diski9.lucy.engine"][-1]
    line = rec.getMessage()
    assert rec.levelno == logging.WARNING and "reason=turn_limit" in line
    assert "detail=turn_limit:reserved_room_call_2" in line and res.lookup_id in line
    diag = json.loads(line.split(" ", 5)[-1])
    assert diag["calls"] == 1 and diag["tools"][0].startswith("team_ratings:")
    assert diag["usage"]["openai_cached_input"] == 20_000 and diag["fixture"] == D.MAIN
    assert QUESTION not in line and "Brookvale" not in line  # no message or tool content
    assert set(diag) == {
        "lookup",
        "fixture",
        "history",
        "calls",
        "tools",
        "usage",
        "basis",
        "ms",
        "sizing",
        "recall_trimmed",
        "out_bounds",
        "unknown_usage",
        "output_overrun",
    }  # fmt: skip (K4 and K7: numbers only)
    assert all(isinstance(x, int) for pair in diag["sizing"] for x in pair)
    assert diag["out_bounds"] == [700] and diag["unknown_usage"] == diag["output_overrun"] == 0
    # tool outcomes are codes only: free text in a tool result is never logged
    assert eng._code("tool_error") == "tool_error" and eng._code("The data could not") == "other"


def test_incomplete_and_failed_responses_are_recognised(store):
    m = OpenAIConversationModel(FakeClient(
        message("Brookvale are 2nd for Po", status="incomplete", why="max_output_tokens"),
        {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"},
         "usage": {"input_tokens": 100, "output_tokens": 700}, "output": []},
        {"status": "failed", "error": {"code": "server_error", "message": "private"},
         "usage": {"input_tokens": 100, "output_tokens": 0}, "output": []},
        {**tool_call("team_ratings"), "status": "incomplete",
         "incomplete_details": {"reason": "max_output_tokens"}}))  # fmt: skip
    for want in (("incomplete", "max_output_tokens"), ("incomplete", "max_output_tokens"),
                 ("provider_failed", "server_error")):  # fmt: skip
        with pytest.raises(ModelFailure) as exc:
            m.respond("i", [], [])
        assert (exc.value.reason, exc.value.detail) == want
    step = m.respond("i", [], [])  # complete tool calls in a cut-off response still run
    assert step.calls[0].name == "team_ratings"
    # through the engine: a cut-off reply is never shown as an answer
    svc = service(store, FakeClient(message("Half an ans", status="incomplete",
                                            why="max_output_tokens")))  # fmt: skip
    s = svc.open()
    _, res = svc.send(s.session_id, "Hello")
    assert res.reason == "incomplete" and res.detail == "incomplete:max_output_tokens"
    assert "one part at a time" in res.message  # Stage 4C: never "send it again"
    assert "send your question again" not in res.message
    assert s.thread().turns[-1].text == res.message


# ------------------------------------------------------------- WP2: presentation
def _recovered():
    """A real recovery (the accepted validator path): evidence e3 is excluded (published
    after the research time); the squad rationale named it, so that sentence is replaced
    by the sealed marker; the effect citing it is kept on its remaining evidence."""
    from datetime import timedelta as td

    from .test_c2a_reliability import _base, _cat, _ev, _v

    raw, ctx, obs = _base()
    _ev(raw, "e3")["sources"][0]["published_at"] = (ctx.as_of + td(hours=1)).isoformat()
    cat = _cat(raw, "squad")
    cat["rationale"] = ("The first-choice striker is out. Training reports (e3) suggested a "
                        "late fitness test too.")  # fmt: skip
    o = _v(raw, ctx, obs)
    assert o.kind == "proposal_accepted", o.reasons
    return o


def _render(f, rec):
    from diski9.app.lucy_research_ui import _factor
    from diski9.lucy.context import MatchContext

    c = MatchContext(1, "Brookvale", "Ashford", "L", "2026-01-01", 1, 2, 3, 2026, "A", None)
    return json.dumps(_factor(f, c, True, rec).to_plotly_json(),
                      default=lambda x: x.to_plotly_json(), ensure_ascii=False)  # fmt: skip


def test_recovery_marker_is_explained_not_shown_raw():
    """A real recovered record: e3 excluded by the validator; the squad effect that cited it
    was removed, the other squad effect (on e1) remains active; the rationale sentence that
    named e3 is the sealed marker. The owner sees the surviving reasoning, what was excluded
    and why, the withdrawn sentence and the removed effect - never the raw marker."""
    from diski9.lucy import recovery_view

    o = _recovered()
    sealed = o.proposal.category("squad").rationale
    assert "[Removed in recovery: relied on excluded evidence e3.]" in sealed  # sealed as is
    rec = recovery_view.view(o.recovery, [r._asdict() if hasattr(r, "_asdict") else
                                          {"code": r.code, "where": r.where}
                                          for r in o.excluded])  # fmt: skip
    assert {"id": "e3", "reason": "its source was published after the research cut-off"} in (
        rec["excluded"]
    )
    (eff,) = o.proposal.category("squad").effects  # the active adjustment
    f = {
        "area": "Squad & Availability",
        "category": "squad",
        "side": eff.side,
        "value": str(eff.value),
        "direction": "down",
        "mechanism": "availability",
        "rationale": sealed,
        "evidence": [{"id": i, "claim": "c"} for i in eff.evidence_ids],
    }
    out = _render(f, rec)
    assert "[Removed in recovery" not in out and "relied on excluded evidence e3." not in out
    assert "The first-choice striker is out." in out and "\u22120.15 xG" in out
    assert '"e1 "' in out  # supporting evidence is labelled with its id
    # CP9.6 Stage 3, refinement F: no check commentary on the adjustment by default; the
    # same facts are in one collapsed Research validation details section
    assert "automatic check" not in out and "Withdrawn reasoning" not in out
    val = _validation(rec)
    assert "Research validation details" in val
    assert "Excluded evidence e3: its source was published after the research cut-off." in val
    assert "withdrawn reasoning (not used)" in val and "late fitness test" in val
    assert "removed adjustment for Brookvale (+0.10 xG), because no evidence remains." in val
    assert "Partly withdrawn reasoning: in Squad & Availability" in val


def _validation(rec) -> str:
    from diski9.app.lucy_research_ui import _validation as section
    from diski9.lucy.context import MatchContext

    c = MatchContext(1, "Brookvale", "Ashford", "L", "2026-01-01", 1, 2, 3, 2026, "A", None)
    return json.dumps(section({"recovery": rec}, c).to_plotly_json(),
                      default=lambda x: x.to_plotly_json(), ensure_ascii=False)  # fmt: skip


def test_a_kept_citation_says_the_adjustment_stays():
    from diski9.lucy import recovery_view

    record = {"status": "recovered", "repairs": [
        {"action": "citation_removed", "where": "categories.fitness.effects[0]",
         "removed": ["E1"], "reasons": ["ungrounded_source"],
         "retained_because": "the remaining evidence supports the direction, magnitude and "
                             "reasoning; revalidated at the unchanged value"},
        {"action": "narrative_redacted", "where": "categories.fitness.rationale",
         "removed": ["A club report (E1) said he trained alone."]}],
        "excluded_evidence": ["E1"]}  # fmt: skip
    rec = recovery_view.view(record)
    f = {"area": "Fitness & Scheduling", "category": "fitness", "side": "home", "value": "-0.05",
         "direction": "down", "mechanism": "fatigue", "evidence": [{"id": "E2", "claim": "c"}],
         "rationale": "Three games in a week. [Removed in recovery: relied on excluded "
                      "evidence E1.]"}  # fmt: skip
    out = _render(f, rec)
    assert "Brookvale Fitness & Scheduling: " in out and "\u22120.05 xG" in out
    assert "Three games in a week." in out and "[Removed in recovery" not in out
    val = _validation(rec)
    assert "the adjustment stays" in val and "matched to the pages Lucy actually read" in val
    assert "removed adjustment" not in val  # no adjustment was removed here
    # a withdrawn adjustment without withdrawn reasoning: no claim that reasoning was withdrawn
    rec2 = recovery_view.view({"status": "recovered", "repairs": [
        {"action": "effect_removed", "where": "categories.fitness.effects[1]",
         "because": "no evidence remains", "removed": {"side": "home", "value": "-0.03"}},
        {"action": "citation_removed", "where": "categories.fitness.effects[1]",
         "removed": ["E5"], "reasons": ["post_kickoff"]}]})  # fmt: skip
    val2 = _validation(rec2)
    assert "withdrawn reasoning" not in val2 and "Partly withdrawn" not in val2
    assert "removed adjustment for Brookvale (\u22120.03 xG), because no evidence remains." in val2
    assert recovery_view.view({"status": "refused"}) is None  # only recovered runs


def test_adjustment_heading_is_one_signed_line_coloured_by_direction():
    from diski9.app.lucy_research_ui import _factor
    from diski9.lucy.context import MatchContext

    c = MatchContext(1, "Manchester City", "Chelsea", "L", "2026-01-01", 1, 2, 3, 2026, "A",
                     None)  # fmt: skip
    base = {
        "area": "Fitness & Scheduling",
        "category": "fitness",
        "side": "home",
        "direction": "down",
        "mechanism": "m",
        "rationale": "Why.",
        "evidence": [],
    }
    for value, tone, text in (("-0.05", "neg", "−0.05 xG"), ("0.10", "pos", "+0.10 xG"),
                              ("0", "zero", "0.00 xG")):  # fmt: skip
        h = _factor({**base, "value": value}, c, True).children[0]
        assert h.className == f"lucy-f-head lucy-f-{tone}"
        assert h.children[0] == "Manchester City Fitness & Scheduling: "
        assert h.children[1].children == text  # explicit sign: colour is never the only cue
    words = _factor({**base, "value": None}, c, False).children[0]
    assert words.className.endswith("lucy-f-neg") and "works against" in words.children[1].children
