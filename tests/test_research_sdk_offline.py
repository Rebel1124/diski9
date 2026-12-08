"""CP9.5-C1: the production OpenAI adapter against the actual pinned SDK
(``openai==3.62.2``, optional ``lucy`` extra), with an in-process mock HTTP transport.

This exercises real SDK request construction and serialisation, per-request timeout and
retry configuration, streaming event parsing and response models - with a dummy key, an
``.invalid`` host and ``httpx2.MockTransport``, so no request can leave the process and no
credential or payment is involved. It is not live provider compatibility (that remains
unverified until CP9.5-C2): the mock responses are shaped from the SDK's own models, not
from the live service."""

from __future__ import annotations

import json

import pytest

openai = pytest.importorskip("openai")  # the optional lucy extra (installed in CI)
httpx2 = pytest.importorskip("httpx2")

from diski9.match_research.leakage import BLOCKED_DOMAINS  # noqa: E402
from diski9.match_research.provider import ProviderFailure, ProviderRequest  # noqa: E402
from diski9.research_providers.openai_responses import (  # noqa: E402
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)

HOST = "sdk-offline.invalid"
SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
CONSULTED = "https://harbourcity.example/news/team-news"
ANNOTATED = "https://other.example/a"


def response_json(text='{"ok": 1}', status="completed", **extra):
    return {
        "id": "resp_1", "object": "response", "created_at": 1, "model": "gpt-6.2-sol",
        "status": status, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        "output": [
            {"type": "web_search_call", "id": "ws_1", "status": "completed",
             "action": {"type": "search", "query": "q",
                        "sources": [{"type": "url", "url": CONSULTED}]}},
            {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
             "content": [{"type": "output_text", "text": text, "annotations": [
                 {"type": "url_citation", "url": ANNOTATED, "title": "t", "start_index": 0,
                  "end_index": 1}]}]},
        ],
        "usage": {"input_tokens": 1200, "input_tokens_details": {"cached_tokens": 200},
                  "output_tokens": 300, "output_tokens_details": {"reasoning_tokens": 50},
                  "total_tokens": 1500},
        **extra,
    }  # fmt: skip


def sse(events) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


class Recorder:
    def __init__(self, responder):
        self.responder = responder
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return self.responder(request)


def client_for(responder):
    rec = Recorder(responder)
    client = openai.OpenAI(api_key="offline-test-not-a-key", base_url=f"http://{HOST}/v1",
                           max_retries=0,
                           http_client=httpx2.Client(transport=httpx2.MockTransport(rec)))  # fmt: skip
    return client, rec


def streaming_ok(request):
    final = response_json()
    events = [{"type": "response.created", "sequence_number": 0,
               "response": {**final, "status": "in_progress", "output": []}},
              {"type": "response.completed", "sequence_number": 1, "response": final}]  # fmt: skip
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=sse(events))


def request():
    return ProviderRequest("methodology text", {"fixture": {"fixture_id": 1}}, SCHEMA, "f" * 64)


def test_investigation_through_the_real_sdk():
    client, rec = client_for(streaming_ok)
    res = OpenAIResponsesProvider(client, INVESTIGATION).research(request())
    (req,) = rec.requests
    assert req.url.host == HOST and req.url.path == "/v1/responses"
    assert req.headers["authorization"] == "Bearer offline-test-not-a-key"
    body = json.loads(req.content)
    assert set(body) == {"model", "instructions", "input", "tools", "include", "text",
                         "max_output_tokens", "max_tool_calls", "store", "service_tier",
                         "stream"}  # fmt: skip
    assert (body["model"], body["store"], body["stream"], body["service_tier"]) == (
        "gpt-6.2-sol", False, True, "default")  # fmt: skip
    assert (body["max_tool_calls"], body["max_output_tokens"]) == (12, 20_000)
    assert body["tools"][0]["filters"]["blocked_domains"] == list(BLOCKED_DOMAINS)
    assert body["include"] == ["web_search_call.action.sources"]
    assert body["text"]["format"]["strict"] is True and "reasoning" not in body
    # the effective per-request read timeout is the investigation deadline (600 s under
    # Candidate D), not the shared client's 180 s default
    assert req.extensions["timeout"] == {"connect": 10.0, "read": 600.0, "write": 30.0,
                                         "pool": 10.0}  # fmt: skip
    assert res.output == {"ok": 1}
    assert res.usage == {"openai_input": 1000, "openai_cached_input": 200, "openai_output": 300,
                         "openai_web_search_call": 1}  # fmt: skip
    assert res.grounding.metadata_status == "reported"
    assert res.grounding.basis(CONSULTED) == "consulted"
    assert res.grounding.basis(ANNOTATED) == "annotated"


def test_fact_check_through_the_real_sdk():
    answer = {"status": "verified", "answer": "a", "as_of": "x", "sources": [],
              "conflicts": "", "stored_data_note": ""}  # fmt: skip
    client, rec = client_for(lambda r: httpx2.Response(200, json=response_json(json.dumps(answer))))
    res = OpenAIResponsesProvider(client, FACT_CHECK).lookup("Who leads the Betway Premiership?")
    body = json.loads(rec.requests[0].content)
    assert body["stream"] is False and body["reasoning"] == {"effort": "low"}
    assert (body["max_tool_calls"], body["max_output_tokens"]) == (3, 1500)
    assert rec.requests[0].extensions["timeout"]["read"] == 45.0
    assert res.output == answer


@pytest.mark.parametrize(("status", "reason"), [(500, "http_500"), (429, "rate_limited"),
                                                (400, "http_400")])  # fmt: skip
def test_no_retries_in_the_sdk_or_the_adapter(status, reason):
    """max_retries=0 is honoured by the real SDK: exactly one HTTP request, even for
    statuses the SDK would normally retry (429, 5xx), and a rejected blocked-domain
    filter (400) is never re-sent."""
    client, rec = client_for(lambda r: httpx2.Response(
        status, json={"error": {"message": "provider text that must not leak",
                                "type": "x", "code": "y"}}))  # fmt: skip
    with pytest.raises(ProviderFailure) as e:
        OpenAIResponsesProvider(client, INVESTIGATION).research(request())
    assert e.value.reason == reason and len(rec.requests) == 1
    assert "must not leak" not in str(e.value)


def test_incomplete_stream_keeps_reported_usage():
    def responder(request):
        r = response_json(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
        events = [{"type": "response.incomplete", "sequence_number": 0, "response": r}]
        return httpx2.Response(200, headers={"content-type": "text/event-stream"},
                               content=sse(events))  # fmt: skip

    client, rec = client_for(responder)
    with pytest.raises(ProviderFailure) as e:
        OpenAIResponsesProvider(client, INVESTIGATION).research(request())
    assert e.value.reason == "incomplete:max_output_tokens"
    assert e.value.usage["openai_output"] == 300 and len(rec.requests) == 1
