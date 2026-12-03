import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SPIKE = Path(__file__).resolve().parents[1]
REPO = SPIKE.parents[1]
sys.path.insert(0, str(SPIKE))

from lucy_spike import budget  # noqa: E402

FIXTURE_A = "900001"
FIXTURE_C = "900002"


@pytest.fixture
def ledger(tmp_path):
    return budget.Ledger(tmp_path / "usage.json", stop_at=10.0)


def good_assessment(**over):
    cats = []
    for k in ("context", "squad", "fitness", "tactics", "conditions"):
        cats.append(
            {
                "key": k,
                "home": 0.0,
                "away": 0.0,
                "rationale": f"{k} rationale",
                "fact_confidence": "medium",
                "impact_confidence": "low",
                "baseline_already_reflects": True,
                "findings": [
                    {
                        "claim": f"{k} claim",
                        "evidence_class": "confirmed",
                        "source_urls": ["https://www.example-news.com/a"],
                        "affects": "none",
                        "freshness": "2 days",
                    }
                ],
            }
        )
    cats[1]["home"] = -0.15  # squad: home striker doubtful
    a = {
        "summary": "Summary.",
        "spoken_summary": "Short spoken summary.",
        "categories": cats,
        "overlap_note": "No overlap.",
        "post_match_information_found": False,
        "uncertainty": "Moderate.",
    }
    a.update(over)
    return a


def final_response(assessment, searches=3, urls=("https://www.example-news.com/a",)):
    output = [
        {"type": "web_search_call", "action": {"sources": [{"url": u} for u in urls]}}
        for _ in range(searches)
    ]
    output.append(
        {
            "type": "message",
            "content": [{"type": "output_text", "text": json.dumps(assessment), "annotations": []}],
        }
    )
    return {
        "output": output,
        "usage": {
            "input_tokens": 40_000,
            "output_tokens": 2_000,
            "input_tokens_details": {"cached_tokens": 5_000},
        },
    }


class FakeStream:
    def __init__(self, events, delay=0.0):
        self.events, self.delay = events, delay

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        import asyncio

        for e in self.events:
            if self.delay:
                await asyncio.sleep(self.delay)
            yield e


class FakeOpenAI:
    """Scripted stand-in for AsyncOpenAI: records requests, never touches the network."""

    def __init__(
        self,
        assessment=None,
        *,
        searches=3,
        delay=0.0,
        reject_blocked=False,
        urls=("https://www.example-news.com/a",),
    ):
        self.requests = []
        self.assessment = assessment or good_assessment()
        self.searches, self.delay, self.reject_blocked, self.urls = (
            searches,
            delay,
            reject_blocked,
            urls,
        )
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **req):
        self.requests.append(req)
        tool = req["tools"][0]
        if self.reject_blocked and "filters" in tool:
            raise RuntimeError("400 Unknown parameter: 'tools[0].filters.blocked_domains'")
        events = [{"type": "response.created"}]
        events += [{"type": "response.web_search_call.searching"}] * self.searches
        events.append(
            {
                "type": "response.completed",
                "response": final_response(self.assessment, self.searches, self.urls),
            }
        )
        return FakeStream(events, self.delay)


@pytest.fixture
def fake_openai():
    return FakeOpenAI()
