"""Scripted offline research for the Lucy demonstration (CP9.6-E; no provider, no cost).

``DemoResearchClient`` stands in for the OpenAI SDK under the real
``OpenAIResponsesProvider``, so Analyse Match in the demonstration runs the production
research workflow unchanged: market-free input preparation, reservation, worker,
adapter parsing, grounding, exposure, validation, sealing and settlement on the
in-memory ledger. Only the model's answer is scripted: a short, clearly fictional
finding built from the fixture in the request (every URL is under ``.example``).

It is registered as an offline transport (no network code, no credentials), so the
synthetic authoriser accepts it only in a non-production runtime. It is never used
outside the demonstration and tests.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta

from diski9.research_eval import builders as B
from diski9.research_eval.dry_run import scripted_response, scripted_stream
from diski9.research_service.authorisation import register_offline_transport

DEMO_NOTE = "Scripted demonstration research (offline, no AI, fictional sources)"


def _model_view(payload: dict) -> dict:
    text = payload.get("input", "")
    return json.loads(text[text.index("{") :])


def demo_output(mv: dict) -> tuple[dict, list[str]]:
    """A valid research output for the fixture in ``mv`` (the model view of the research
    input) and the URLs the scripted search "consulted"."""
    as_of = datetime.fromisoformat(mv["as_of"])
    fx = mv["fixture"]
    home = fx["home_team"]
    state = mv["baseline"]["state"]
    slug = "".join(c for c in home.lower() if c.isalnum()) or "club"
    url = f"https://{slug}.example/news/team-news"
    src = {
        "url": url,
        "publisher": f"{home} (official site)",
        "publisher_type": "official",
        "published_at": (as_of - timedelta(hours=20)).isoformat(),
        "retrieved_at": (as_of - timedelta(minutes=30)).isoformat(),
    }
    claim = f"{home}'s first-choice striker is ruled out with a hamstring injury."
    ev = B.evidence("e1", claim, sources=[src])
    if state == "C":
        cat = B.category(
            "squad",
            home=None,
            away=None,
            direction_home="down",
            direction_away="none",
            zero_reason_home=None,
            zero_reason_away=None,
            effects=[B.effect("home", None, "availability_quality", ["e1"])],
        )
    else:
        cat = B.category(
            "squad", home=-0.15, effects=[B.effect("home", -0.15, "availability_quality", ["e1"])]
        )
    raw = B.proposal(
        state,
        [cat],
        [ev],
        summary=(
            f"{home} are without their first-choice striker, which takes some of the edge off "
            "their attack. Nothing else material came up for either side."
        ),
        uncertainty="The replacement's form over the last few matches is the main unknown.",
    )
    return raw, [url]


@register_offline_transport
class DemoResearchClient:
    """Offline stand-in for ``openai.OpenAI``: answers each research request with the
    scripted demonstration output for that fixture. No network code, no credentials."""

    dry_run = True

    def __init__(self, delay_s: float = 0.0):
        self.delay_s = delay_s
        self.calls: list[dict] = []
        self.responses = self

    def with_options(self, **kw):
        return self

    def create(self, **payload):
        self.calls.append(payload)
        if self.delay_s:
            time.sleep(self.delay_s)
        raw, urls = demo_output(_model_view(payload))
        return scripted_stream(scripted_response(raw, consulted=urls))


__all__ = ["DEMO_NOTE", "DemoResearchClient", "demo_output"]
