"""Test 5 run 2 review: research reliability regressions (offline, scripted provider).

Run 2: the Chelsea-Liverpool investigation failed about two minutes after it started,
with no exception text in the terminal and no reason from Lucy. These tests pin the
behaviour that makes such a failure diagnosable and harmless: a stage and reason code,
no provider text, no partial numbers, a closed stream, no automatic paid retry, and an
operation bound to its own fixture and inputs.
"""

import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
from conftest import FIXTURE_A, FakeOpenAI, final_response, good_assessment

from lucy_spike import agent, budget, core, metrics_log, research

SECRET = "Owner said Chelsea are finished; prompt text must never leak"


class RecordingStream:
    def __init__(self, events, delay=0.0):
        self.events, self.delay, self.closed = events, delay, False

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for e in self.events:
            if self.delay:
                await asyncio.sleep(self.delay)
            yield e

    async def close(self):
        self.closed = True


class ScriptedOpenAI:
    """Returns one scripted event list per request (or raises a scripted exception)."""

    def __init__(self, *scripts, delay=0.0):
        self.scripts, self.delay = list(scripts), delay
        self.requests, self.streams, self.scripts_last = [], [], None
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **req):
        self.requests.append(req)
        script = self.scripts.pop(0) if self.scripts else self.scripts_last
        self.scripts_last = script
        if isinstance(script, BaseException):
            raise script
        s = RecordingStream(script, self.delay)
        self.streams.append(s)
        return s


def extract(fid=FIXTURE_A):
    return core.LucyCore().extract(fid)


def run(client, ledger, **kw):
    return asyncio.run(research.run(client, extract(), ledger, **kw))


# ------------------------------------------------------------ reproduction of run 2
def test_run2_reproduction_timeout_message_was_empty():
    """Why run 2 showed no reason: the old code surfaced str(exception), and a timeout's
    string is empty. The failure itself raised nothing visible in the terminal."""
    assert str(TimeoutError()) == ""


def test_slow_run_times_out_with_stage_reason_and_pessimistic_charge(ledger):
    searching = [{"type": "response.created"}] + [
        {"type": "response.web_search_call.searching"}
    ] * 10
    client = ScriptedOpenAI(searching, delay=0.05)
    with pytest.raises(research.ResearchFailed) as e:
        run(client, ledger, timeout_s=0.3)
    f = e.value
    assert f.reason == "timeout" and f.stage == "searching" and f.searches >= 3
    assert f.output_started is False and f.usage_reported is False
    assert "timeout" in str(f) and str(f) != ""
    assert client.streams[0].closed  # HTTP stream released on timeout
    assert ledger.committed == pytest.approx(budget.cost(budget.research_reservation()))
    assert ledger.outstanding == 0


def test_incomplete_response_is_a_failure_not_partial_findings(ledger):
    truncated = final_response(good_assessment())
    truncated["output"][-1]["content"][0]["text"] = '{"summary": "half'
    truncated["incomplete_details"] = {"reason": "max_output_tokens"}
    events = [
        {"type": "response.created"},
        {"type": "response.output_text.delta"},
        {"type": "response.incomplete", "response": truncated},
    ]
    with pytest.raises(research.ResearchFailed) as e:
        run(ScriptedOpenAI(events), ledger)
    f = e.value
    assert f.reason == "incomplete:max_output_tokens" and f.stage == "writing"
    assert f.output_started and f.usage_reported  # measured usage charged, not maximum
    assert ledger.committed < budget.cost(budget.research_reservation())


def test_provider_failure_text_never_leaks(ledger):
    events = [
        {"type": "response.created"},
        {
            "type": "response.failed",
            "response": {"error": {"code": "server_error", "message": SECRET}},
        },
    ]
    with pytest.raises(research.ResearchFailed) as e:
        run(ScriptedOpenAI(events), ledger)
    f = e.value
    assert f.reason == "provider_failed:server_error"
    assert SECRET not in str(f) and SECRET not in json.dumps(f.as_dict())


def test_error_event_and_http_errors_classified_without_message(ledger):
    with pytest.raises(research.ResearchFailed) as e:
        run(ScriptedOpenAI([{"type": "error", "code": "Rate Limit!", "message": SECRET}]), ledger)
    assert e.value.reason == "provider_failed:ratelimit" and SECRET not in str(e.value)

    class APIStatusError(Exception):
        status_code = 500

    with pytest.raises(research.ResearchFailed) as e:
        run(ScriptedOpenAI(APIStatusError(SECRET)), ledger)
    assert e.value.reason == "http_500" and e.value.stage == "request"
    assert SECRET not in str(e.value) and SECRET not in json.dumps(e.value.as_dict())


def test_stream_without_final_and_invalid_json(ledger):
    with pytest.raises(research.ResearchFailed) as e:
        run(ScriptedOpenAI([{"type": "response.created"}]), ledger)
    assert e.value.reason == "stream_ended"
    bad = final_response(good_assessment())
    bad["output"][-1]["content"][0]["text"] = "{not json"
    with pytest.raises(research.ResearchFailed) as e:
        run(ScriptedOpenAI([{"type": "response.completed", "response": bad}]), ledger)
    assert e.value.reason == "invalid_json" and e.value.stage == "parsing"


@pytest.mark.parametrize(
    "exc,reason",
    [
        (TimeoutError(), "timeout"),
        (budget.BudgetExceeded("x"), "budget"),
        (type("APITimeoutError", (Exception,), {})(SECRET), "provider_timeout"),
        (type("APIConnectionError", (Exception,), {})(SECRET), "connection_error"),
        (type("RateLimitError", (Exception,), {"status_code": 429})(SECRET), "rate_limited"),
        (KeyError(SECRET), "unexpected:keyerror"),
    ],
)
def test_classify_uses_types_never_messages(exc, reason):
    assert research.classify(exc) == reason
    assert SECRET not in research.reason_text(research.classify(exc))


def test_no_automatic_retry_except_documented_blocked_domains_fallback(ledger):
    searching = [{"type": "response.created"}, {"type": "response.web_search_call.searching"}]
    client = ScriptedOpenAI(searching, delay=0.2)
    with pytest.raises(research.ResearchFailed):
        run(client, ledger, timeout_s=0.3)
    assert len(client.requests) == 1  # a timed-out paid request is not repeated


# ------------------------------------------------------------ operations in the core
def make_core(ledger, client):
    return core.LucyCore(ledger=ledger, openai_client=client)


def test_failed_operation_reports_state_and_produces_no_numbers(ledger, monkeypatch):
    monkeypatch.setitem(budget.LIMITS, "research_timeout_s", 0.3)
    c = make_core(ledger, FakeOpenAI(delay=0.2))

    async def go():
        r = await c.start_research(FIXTURE_A)
        assert r["started"] and c.research_status()["state"] in ("pending", "running")
        await asyncio.sleep(0.1)
        st = c.research_status()
        assert st["state"] == "running" and st["findings_available"] is False
        with pytest.raises(research.ResearchFailed):
            await c.wait()

    asyncio.run(go())
    st = c.research_status()
    assert st["state"] == "failed" and st["reason"] == "timeout"
    assert st["findings_available"] is False and "run_id" not in st
    for forbidden in ("assessment", "breakdown", "preview", "categories", "home", "away"):
        assert forbidden not in st
    assert c.run_for_fixture == {} and c.results == {}
    assert len(st["operations"]) == 1


def test_failed_fixture_is_not_retried_without_explicit_fresh(ledger):
    client = ScriptedOpenAI([{"type": "response.created"}])  # stream_ended every time
    c = make_core(ledger, client)

    async def go():
        await c.start_research(FIXTURE_A)
        with pytest.raises(research.ResearchFailed):
            await c.wait()
        again = await c.start_research(FIXTURE_A)
        assert again["previous_attempt"] == "failed" and "started" not in again
        assert len(client.requests) == 1  # nothing was sent
        retry = await c.start_research(FIXTURE_A, fresh=True)
        assert retry["started"] and retry["op_id"] == 2
        with pytest.raises(research.ResearchFailed):
            await c.wait()

    asyncio.run(go())
    assert c.research_started == 2  # each paid attempt counts against the session cap
    assert [o["state"] for o in c.research_status()["operations"]] == ["failed", "failed"]


def test_operation_bound_to_original_fixture_and_inputs(ledger, tmp_path):
    """Run 2: Lucy looked up Sundowns while the Chelsea research ran. Changing the
    conversation's fixture, or the stored extract, during a run cannot affect it."""
    c = make_core(ledger, FakeOpenAI(delay=0.02))
    original = research.input_digest(c.extract(FIXTURE_A))

    async def go():
        await c.start_research(FIXTURE_A)
        await asyncio.sleep(0.01)
        # the conversation moves on: other lookups, and the stored extract changes
        c.resolve_fixture("synthetic state C")
        c.research_context("900002")
        changed = copy.deepcopy(c.extract(FIXTURE_A))
        changed["starting_point"]["estimated_goals"]["home"] = 9.9
        c._extracts = lambda: {FIXTURE_A: changed}
        return await c.wait()

    run_id = asyncio.run(go())
    op = c.research_status()
    assert op["state"] == "completed" and op["fixture_id"] == FIXTURE_A
    assert c.results[run_id].input_sha256 == original
    assert c.runs.get(run_id).assessment["input_sha256"] == original
    assert c.runs.get(run_id).fixture_id == FIXTURE_A


# ------------------------------------------------------------ agent announcement
def test_agent_failure_announcement_is_fixed_wording(ledger, tmp_path):
    events = [
        {"type": "response.created"},
        {"type": "response.failed", "response": {"error": {"code": "x", "message": SECRET}}},
    ]
    c = make_core(ledger, ScriptedOpenAI(events))
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    a = agent.LucyAgent(c, panel=None, metrics=log)
    sent, replies = [], []

    async def panel(p):
        sent.append(p)

    a.panel = panel
    a._session_stub = SimpleNamespace(generate_reply=lambda **kw: replies.append(kw))
    type(a).session = property(lambda self: self._session_stub)
    try:

        async def go():
            a.resolved_ids.add(FIXTURE_A)
            await a.start_research(None, FIXTURE_A, "One moment.")
            await asyncio.sleep(0.05)

        asyncio.run(go())
    finally:
        del type(a).session
    failed = [p for p in sent if p["type"] == "research_failed"][0]
    assert failed["operation"]["state"] == "failed"
    assert failed["operation"]["findings_available"] is False
    assert SECRET not in json.dumps(sent) and SECRET not in json.dumps(replies)
    assert "no findings or numbers" in replies[0]["instructions"]
    rows = [json.loads(x) for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    fail = [r for r in rows if r["event"] == "research"][0]
    assert fail["outcome"] == "failed" and fail["label"] == "provider_failed:x"
    assert fail["kind"] == "thinking" and "seconds" in fail


# ------------------------------------------------------------ owner-side diagnosis
def test_research_timeline_reads_run2_shaped_logs(tmp_path):
    p = tmp_path / "m.jsonl"
    rows = [
        {"event": "research_started", "t": 1000.0, "session": "r2", "outcome": "resolved"},
        {"event": "research", "t": 1120.4, "session": "r2", "outcome": "failed"},
        {"event": "research_started", "t": 1200.0, "session": "r2", "outcome": "resolved"},
        {
            "event": "research",
            "t": 1290.0,
            "session": "r2",
            "outcome": "done",
            "seconds": 89.9,
            "searches": 9,
            "cost_usd": 0.3,
        },
    ]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    tl = metrics_log.research_timeline(rows)
    assert tl["runs"][0]["outcome"] == "failed" and tl["runs"][0]["elapsed_s"] == 120.4
    assert tl["outcomes"] == {"failed": 1, "done": 1}
    s = metrics_log.summarise(p)
    assert s["research_seconds"]["n"] == 1 and s["research_seconds"]["median"] == 89.9
    assert s["research_outcomes"] == {"failed": 1, "done": 1}
