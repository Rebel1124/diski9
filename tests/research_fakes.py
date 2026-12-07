"""Scripted fake OpenAI clients for CP9.5-B tests (no network, no cost).

``FakeClient`` mimics the parts of the OpenAI SDK the adapter uses:
``client.with_options(...).responses.create(**payload)``. Every call and option is
recorded so tests can assert the exact request, ``max_retries=0`` and that nothing was
re-sent. Streams can stall, drip slowly, block on close or raise.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field

from diski9.research_service.authorisation import register_offline_transport

CONSULTED_URL = "https://harbourcity.example/news/team-news"


def final_response(output, *, urls=(CONSULTED_URL,), annotations=(), usage=None,
                   sources_missing=False, searches=None, opened=(), status="completed"):  # fmt: skip
    """A Responses API final response object (plain dicts)."""
    items = []
    n = searches if searches is not None else (1 if urls or sources_missing else 0)
    for i in range(n):
        action = {"type": "search", "query": f"q{i}"}
        if not sources_missing:
            action["sources"] = [{"type": "url", "url": u} for u in (urls if i == 0 else ())]
        items.append({"type": "web_search_call", "status": "completed", "action": action})
    for u in opened:
        items.append({"type": "web_search_call", "action": {"type": "open_page", "url": u}})
    text = output if isinstance(output, str) else json.dumps(output)
    items.append({"type": "message", "content": [{
        "type": "output_text", "text": text,
        "annotations": [{"type": "url_citation", "url": u} for u in annotations],
    }]})  # fmt: skip
    return {
        "status": status,
        "output": items,
        "usage": usage
        if usage is not None
        else {
            "input_tokens": 20_000,
            "input_tokens_details": {"cached_tokens": 1000},
            "output_tokens": 3000,
        },  # fmt: skip
    }


def stream_events(final, *, searches=1):
    evs = [{"type": "response.created"}]
    evs += [{"type": "response.web_search_call.searching"}] * searches
    evs += [{"type": "response.output_text.delta"}, {"type": "response.output_text.done"},
            {"type": "response.completed", "response": final}]  # fmt: skip
    return evs


class FakeStream:
    def __init__(self, events, *, delay=0.0, stall=False, close_blocks=None, drip=None):
        self.events = list(events)
        self.delay = delay
        self.stall = stall  # never yields an event
        self.close_blocks = close_blocks  # an Event close() waits on
        self.drip = drip  # seconds between bytes that never complete an event
        self.closed = threading.Event()
        self.close_calls = 0

    def __iter__(self):
        if self.stall:
            while not self.closed.is_set():
                time.sleep(0.01)
            raise ConnectionError("stream closed")
        if self.drip is not None:
            while not self.closed.is_set():
                time.sleep(self.drip)  # bytes trickle in; no complete event
            raise ConnectionError("stream closed")
        for ev in self.events:
            if self.closed.is_set():
                raise ConnectionError("stream closed")
            if self.delay:
                time.sleep(self.delay)
            yield ev

    def close(self):
        self.close_calls += 1
        if self.close_blocks is not None:
            self.close_blocks.wait()
        self.closed.set()


@dataclass
class FakeResponses:
    script: list = field(default_factory=list)  # items: stream, response, exception, callable
    calls: list = field(default_factory=list)

    def create(self, **payload):
        self.calls.append(payload)
        item = self.script.pop(0) if self.script else None
        if callable(item) and not isinstance(item, FakeStream):
            item = item(payload)
        if isinstance(item, BaseException):
            raise item
        return item


@register_offline_transport  # scripted, no network: the synthetic authoriser may use it
class FakeClient:
    def __init__(self, *script):
        self.responses = FakeResponses(list(script))
        self.options: list[dict] = []

    def with_options(self, **kw):
        self.options.append(kw)
        return self


class APIStatusError(Exception):
    """Shaped like the SDK's status errors (classified by name and status only)."""

    def __init__(self, status_code, message="provider said something private"):
        super().__init__(message)
        self.status_code = status_code


class BadRequestError(APIStatusError):
    def __init__(self, message="filters.blocked_domains is not supported"):
        super().__init__(400, message)


class APIConnectionError(Exception):
    pass
