"""Dry-run mode for the research workflow and the C2 programme simulator (CP9.5-C1).

Dry runs drive the **production** ``investigate`` / ``fact_check`` workflow end to end -
input preparation from a read-only football store, reservation, worker, adapter
parsing, grounding, exposure, validation, sealing, settlement - with a
``ScriptedClient`` in place of the OpenAI SDK. They never build a real client, never read
credentials or the enable switch, and never touch the network or any provider; budget
records go to an in-memory repository.

``simulate_programme`` replays the proposed C2 programme against the implemented pricing
and settlement rules, enforcing the evaluation stop threshold before every request.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from diski9.match_research import budget
from diski9.match_research.lifecycle import InMemoryRepository
from diski9.research_eval.programme import C2_PROGRAMME_CEILING_USD, C2_REVIEW_THRESHOLD_USD
from diski9.research_providers import pricing
from diski9.research_providers.openai_responses import (
    FACT_CHECK,
    INVESTIGATION,
    OpenAIResponsesProvider,
)
from diski9.research_providers.workers import ProviderWorkers
from diski9.research_service.authorisation import SyntheticAuthoriser, register_offline_transport
from diski9.research_service.fact_check import fact_check
from diski9.research_service.investigate import investigate, usage_summary
from diski9.research_service.settings import ResearchRuntime, TrustedOwner

from . import report


# ------------------------------------------------------------------ scripted client
class _Responses:
    def __init__(self, script):
        self.script = list(script)
        self.calls: list[dict] = []

    def create(self, **payload):
        self.calls.append(payload)
        if not self.script:
            raise RuntimeError("dry run: no scripted response left")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


@register_offline_transport  # the explicit offline boundary for the synthetic authoriser
class ScriptedClient:
    """Stands in for ``openai.OpenAI``: records every request, returns scripted
    responses. It has no network code and no credentials."""

    dry_run = True

    def __init__(self, *script):
        self.responses = _Responses(script)
        self.options: list[dict] = []

    def with_options(self, **kw):
        self.options.append(kw)
        return self


def scripted_response(output, *, consulted=(), annotations=(), usage=None, searches=None):
    """A final Responses API response (dict) with search metadata and usage."""
    consulted = list(consulted)
    n = searches if searches is not None else (1 if consulted else 0)
    items = [{"type": "web_search_call", "action": {
        "type": "search", "sources": [{"type": "url", "url": u} for u in (consulted if i == 0
                                                                          else [])]}}
             for i in range(n)]  # fmt: skip
    items.append({"type": "message", "content": [{
        "type": "output_text", "text": output if isinstance(output, str) else json.dumps(output),
        "annotations": [{"type": "url_citation", "url": u} for u in annotations]}]})  # fmt: skip
    return {"status": "completed", "output": items, "usage": usage if usage is not None else {
        "input_tokens": 45_000, "input_tokens_details": {"cached_tokens": 0},
        "output_tokens": 3500}}  # fmt: skip


def scripted_stream(response: dict, searches: int = 1) -> list[dict]:
    """The streaming events of a final response (a list is iterable like a stream)."""
    return ([{"type": "response.created"}]
            + [{"type": "response.web_search_call.searching"}] * searches
            + [{"type": "response.output_text.delta"}, {"type": "response.output_text.done"},
               {"type": "response.completed", "response": response}])  # fmt: skip


# ------------------------------------------------------------------ dry-run runtime
@dataclass
class DryRun:
    store: object
    clock: object = None
    config: budget.BudgetConfig = field(default_factory=budget.BudgetConfig)
    owner: TrustedOwner = field(default_factory=lambda: TrustedOwner(str(uuid.uuid4())))

    def __post_init__(self):
        self.client = ScriptedClient()
        self.repo = InMemoryRepository()
        clock = self.clock or (lambda: datetime.now(UTC))
        self.runtime = ResearchRuntime(
            store=self.store, repo_for=lambda owner: self.repo,
            provider=OpenAIResponsesProvider(self.client, INVESTIGATION, clock=clock),
            fact_provider=OpenAIResponsesProvider(self.client, FACT_CHECK, clock=clock),
            workers=ProviderWorkers(1, clock=clock), config=self.config, clock=clock,
            enabled=True,  # the scripted client is the only provider: nothing can be paid
            # offline only: refused for production runtimes and real SDK clients
            authorise=SyntheticAuthoriser(),
        )  # fmt: skip
        assert isinstance(self.runtime.provider.client, ScriptedClient)

    def investigate(self, fixture_id: int, output, *, consulted=(), annotations=(), usage=None):
        resp = scripted_response(output, consulted=consulted, annotations=annotations,
                                 usage=usage)  # fmt: skip
        self.client.responses.script.append(scripted_stream(resp))
        res = investigate(self.runtime, owner=self.owner, fixture_id=fixture_id)
        rows = [r for r in self.repo.ledger if res.run and r["run_id"] == res.run.id]
        return res, (report.render(res.run, ledger_rows=rows) if res.run else None)

    def fact_check(self, question: str, output, *, consulted=(), usage=None):
        self.client.responses.script.append(
            scripted_response(output, consulted=consulted, usage=usage)
        )
        return fact_check(self.runtime, owner=self.owner, question=question)

    def usage(self) -> dict:
        return usage_summary(self.runtime, owner=self.owner)


# ------------------------------------------------------------------ C2 programme
PROGRAMME = (
    ("Batch 1", {"A": 2, "B": 1, "C": 1, "fact_checks": 2}),
    ("Batch 2", {"A": 2, "B": 2, "C": 1, "fact_checks": 3}),
    ("Batch 3", {"A": 1, "B": 1, "C": 1, "fact_checks": 3}),
)
# the owner-approved programme controls (single authority: ``research_eval.programme``)
EVALUATION_CAP_USD = C2_PROGRAMME_CEILING_USD
EVALUATION_STOP_USD = C2_REVIEW_THRESHOLD_USD
# Usage scenarios (units) bracketing the accepted spike's observations (research
# US$0.14-0.32 buffered, 52-114 s, 3-9 searches; fact-check about US$0.10).
SCENARIOS = {
    "low": ({"openai_input": 30_000, "openai_output": 2500, "openai_web_search_call": 3},
            {"openai_input": 15_000, "openai_output": 600, "openai_web_search_call": 1}),
    "high": ({"openai_input": 60_000, "openai_output": 4500, "openai_web_search_call": 9},
             {"openai_input": 30_000, "openai_output": 1200, "openai_web_search_call": 3}),
    "worst_unreported": (None, None),
}  # fmt: skip


def requests_of(programme=PROGRAMME):
    for batch, counts in programme:
        for state in ("A", "B", "C"):
            for _ in range(counts[state]):
                yield batch, f"investigation {state}"
        for _ in range(counts["fact_checks"]):
            yield batch, "fact-check"


def reservation_exposure(programme=PROGRAMME) -> list[dict]:
    """Per batch: maximum reservations (each request's worst case) and cumulative."""
    _, inv = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
    _, fc = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
    out, total = [], Decimal(0)
    for batch, c in programme:
        n_inv = c["A"] + c["B"] + c["C"]
        amount = n_inv * inv + c["fact_checks"] * fc
        total += amount
        out.append({"batch": batch, "investigations": n_inv, "fact_checks": c["fact_checks"],
                    "reservations_usd": amount, "cumulative_usd": total})  # fmt: skip
    return out


def allowance_allows(committed: Decimal, open_reserved: Decimal, next_reserved: Decimal,
                     stop_at: Decimal = EVALUATION_STOP_USD) -> bool:  # fmt: skip
    """The programme review stop: refuse a request whose reservation would take
    programme cap-relevant usage plus open reservations past ``stop_at`` (inclusive
    boundary: exactly ``stop_at`` is allowed)."""
    return committed + open_reserved + next_reserved <= stop_at


def simulate_programme(scenario: str, programme=PROGRAMME,
                       stop_at: Decimal = EVALUATION_STOP_USD) -> dict:  # fmt: skip
    """Sequential replay with the implemented settlement rules (one request at a time)."""
    inv_units, fc_units = SCENARIOS[scenario]
    inv_est, inv_res = pricing.reservation_amounts(pricing.INVESTIGATION_RESERVATION)
    fc_est, fc_res = pricing.reservation_amounts(pricing.FACT_CHECK_RESERVATION)
    committed, estimated, done, stopped = Decimal(0), Decimal(0), [], None
    for batch, kind in requests_of(programme):
        fact = kind == "fact-check"
        reserve = fc_res if fact else inv_res
        if not allowance_allows(committed, Decimal(0), reserve, stop_at):
            stopped = {"batch": batch, "request": kind, "committed_usd": committed}
            break
        st = budget.settle(pricing, reserve, fc_est if fact else inv_est,
                           operation="lookup" if fact else "research", sent=True,
                           usage=fc_units if fact else inv_units, provider="openai",
                           model="gpt-6.2-sol")  # fmt: skip
        committed += (reserve if fact else Decimal(0)) + st.cap_relevant_usd
        estimated += st.estimated_usd
        done.append((batch, kind, committed))
    return {"scenario": scenario, "completed": len(done), "stopped": stopped,
            "cap_relevant_usd": committed, "estimated_usd": estimated,
            "per_batch": {b: max(c for bb, _, c in done if bb == b)
                          for b in dict.fromkeys(bb for bb, _, _ in done)}}  # fmt: skip


__all__ = [
    "EVALUATION_CAP_USD",
    "EVALUATION_STOP_USD",
    "PROGRAMME",
    "DryRun",
    "ScriptedClient",
    "allowance_allows",
    "reservation_exposure",
    "scripted_response",
    "scripted_stream",
    "simulate_programme",
]
