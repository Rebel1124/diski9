"""Text-only evaluation of Lucy's conversational behaviour (Run 3 review, Workstream D).

Isolates the conversation from speech recognition, speech synthesis and LiveKit: the
same instructions, tools and tool results as the worker, driven by fixed synthetic
multi-turn scenarios (eval/scenarios.json) with mocked research and canned
fact-checks. No API-Football, no live web search, no real research.

    .venv/bin/python scripts/text_eval.py plan                  # cost estimate, no calls
    .venv/bin/python scripts/text_eval.py dry-run               # scripted fake model, no calls
    .venv/bin/python scripts/text_eval.py run --config proposed --live --owner-approved
    .venv/bin/python scripts/text_eval.py run --config baseline --live --owner-approved

`run` makes PAID OpenAI calls (conversation model only) and is refused unless both
flags are given; it reserves each call's worst case in the shared ledger (label
"text-eval"), stops at LUCY_TEXT_EVAL_USD (default $0.55 buffered, cumulative over all
text-eval runs, both configurations) and at the local
$10 stop. Configurations:

* baseline - Lucy's instructions at commit 40f75da (Run 3), read with `git show`;
* proposed - the current instructions (Run 3 review redesign).

Transcripts (synthetic content only) and a rating sheet go to local/eval/ (git-ignored)
for the owner's human assessment with eval/RUBRIC.md.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

from lucy_spike import agent, budget, core, profiles, research  # noqa: E402

SCENARIOS = SPIKE / "eval" / "scenarios.json"
OUT = SPIKE / "local" / "eval"
BASELINE_COMMIT = "40f75da"
MODEL = agent.CHAT_MODEL
REASONING = agent.CHAT_REASONING  # unchanged from the worker ("low")
MAX_OUTPUT = budget.LIMITS["max_output_tokens_chat"]
MAX_TOOL_STEPS = 4
# cumulative across ALL text-eval runs (both configurations), from the shared ledger
EVAL_CAP_USD = float(__import__("os").environ.get("LUCY_TEXT_EVAL_USD", "0.55"))
BASELINE_ANNOUNCE = (
    "Your research on {fixture} has finished (run {run_id}). Tell the user "
    "conversationally, based on this spoken summary, and say the details are in the "
    "panel: {summary}"
)

TOOLS = [
    {
        "type": "function",
        "name": "find_fixture",
        "description": "Resolve the user's own words to one stored fixture (resolved, "
        "ambiguous or not_found). Read-only; call it before start_research.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "research_context",
        "description": "Market-free stored data for a fixture: model estimate, form, "
        "positions, head-to-head, baseline information cutoff.",
        "parameters": {
            "type": "object",
            "properties": {"fixture_id": {"type": "string"}},
            "required": ["fixture_id"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "start_research",
        "description": "Start a full structured investigation on one fixture; returns "
        "immediately. Existing findings are reused unless fresh=true is explicitly asked.",
        "parameters": {
            "type": "object",
            "properties": {
                "fixture_id": {"type": "string"},
                "acknowledgement": {
                    "type": "string",
                    "description": "One short line in your own words, naming the fixture, "
                    "said straight away while research starts. Don't repeat it.",
                },
                "fresh": {"type": "boolean"},
            },
            "required": ["fixture_id", "acknowledgement", "fresh"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "get_findings",
        "description": "The sealed findings of a completed investigation.",
        "parameters": {
            "type": "object",
            "properties": {"run_id": {"type": "string"}},
            "required": ["run_id"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "revise_adjustment",
        "description": "Propose a revision of one category after the user challenges it; "
        "recorded as a revision, sealed original kept. Only with the user's agreement.",
        "parameters": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
                "category": {"type": "string"},
                "home": {"type": "number"},
                "away": {"type": "number"},
                "reason": {"type": "string"},
            },
            "required": ["run_id", "category", "home", "away", "reason"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "fact_check",
        "description": "Targeted fact-check for ONE narrow current football question; "
        "answer with sources and dates. Not match research.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "acknowledgement": {
                    "type": "string",
                    "description": "One short line in your own words said straight away "
                    "before a new check (not for cached answers). Don't repeat it.",
                },
            },
            "required": ["question", "acknowledgement"],
            "additionalProperties": False,
        },
    },
]


# ---------------------------------------------------------------- configurations
def baseline_profiles() -> ModuleType:
    src = subprocess.run(
        ["git", "show", f"{BASELINE_COMMIT}:spikes/lucy/lucy_spike/profiles.py"],
        cwd=SPIKE,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    mod = ModuleType("baseline_profiles")
    sys.modules["baseline_profiles"] = mod  # dataclasses resolve their module here
    mod.__file__ = str(SPIKE / "lucy_spike" / "profiles.py")  # same local paths
    exec(compile(src, f"profiles@{BASELINE_COMMIT}", "exec"), mod.__dict__)  # noqa: S102
    return mod


def instructions_for(config: str, owner_name: str) -> str:
    if config == "baseline":
        m = baseline_profiles()
        return m.instructions(m.LUCY, m.OwnerProfile(owner_name))
    if config == "proposed":
        return profiles.instructions(profiles.LUCY, profiles.OwnerProfile(owner_name))
    raise SystemExit("config must be 'baseline' or 'proposed'")


def announce_for(config: str, op: dict, run_id: str, findings: dict) -> str:
    if config == "baseline":
        return BASELINE_ANNOUNCE.format(
            fixture=op["fixture"], run_id=run_id, summary=findings["assessment"]["spoken_summary"]
        )
    return agent.research_done_instructions(op, run_id, findings)


# ---------------------------------------------------------------- mocked services
def mock_assessment() -> dict:
    cats = []
    for k in ("context", "squad", "fitness", "tactics", "conditions"):
        cats.append(
            {
                "key": k,
                "home": 0.0,
                "away": 0.0,
                "rationale": f"Synthetic {k} rationale.",
                "fact_confidence": "medium",
                "impact_confidence": "low",
                "baseline_already_reflects": True,
                "findings": [
                    {
                        "claim": f"Synthetic {k} finding.",
                        "evidence_class": "credible_report",
                        "source_urls": ["https://example.org/synthetic"],
                        "affects": "none",
                        "freshness": "1 day",
                    }
                ],
            }
        )
    cats[1].update(home=-0.15, rationale="Synthetic Athletic's first-choice striker is a doubt.")
    return {
        "summary": "Synthetic Athletic are slight favourites; the striker doubt trims them.",
        "spoken_summary": "Athletic are still slight favourites, but the doubt over their "
        "striker takes a little off their attack.",
        "categories": cats,
        "overlap_note": "Form already in the model; only the striker news is new.",
        "post_match_information_found": False,
        "uncertainty": "Whether the striker starts.",
    }


class _Stream:
    def __init__(self, events):
        self.events = events

    def __aiter__(self):
        async def gen():
            for e in self.events:
                yield e

        return gen()


class MockResearchClient:
    """Stands in for research's OpenAI client: no network, returns mock findings."""

    def __init__(self):
        from types import SimpleNamespace

        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **req):
        a = mock_assessment()
        resp = {
            "output": [
                {"type": "web_search_call", "action": {"sources": []}},
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": json.dumps(a), "annotations": []}],
                },
            ],
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
        return _Stream([{"type": "response.completed", "response": resp}])


class Harness:
    """Executes tools against the real LucyCore (synthetic fixtures only), with mocked
    research and canned fact-checks; never charges research or lookups."""

    def __init__(self, spec: dict, ledger: budget.Ledger):
        empty = OUT / "no-fixtures"
        empty.mkdir(parents=True, exist_ok=True)
        self.core = core.LucyCore(
            fixtures_dir=empty,  # synthetic fixtures only
            ledger=budget.Ledger(OUT / "mock-usage.json"),  # mocked research cost is 0
            openai_client=MockResearchClient(),
        )
        self.facts = spec["fact_checks"]
        self.context_fixture: str | None = None
        self.pending_announcement: tuple[dict, str] | None = None
        self.tool_log: list[dict] = []
        self.acks: list[str] = []  # acknowledgements "spoken" before slow work
        self.fact_cache: set[str] = set()

    async def call(self, name: str, args: dict) -> dict:
        self.tool_log.append({"tool": name, "args": args})
        c = self.core
        try:
            if name == "find_fixture":
                r = c.resolve_fixture(args["query"], context_fixture_id=self.context_fixture)
                if r["status"] == "resolved":
                    self.context_fixture = r["fixture_id"]
                return r
            if name == "research_context":
                return c.research_context(args["fixture_id"])
            if name == "start_research":
                r = await c.start_research(args["fixture_id"], fresh=bool(args.get("fresh")))
                if r.get("started"):
                    if args.get("acknowledgement"):
                        self.acks.append(args["acknowledgement"])
                    r = r | {"acknowledged": True}
                    run_id = await c.wait()
                    self.pending_announcement = (c.current_operation(), run_id)
                    self.context_fixture = str(args["fixture_id"])
                return r
            if name == "get_findings":
                f = c.findings(args["run_id"])
                return {
                    "summary": f["assessment"]["summary"],
                    "categories": [
                        {k: x[k] for k in ("key", "home", "away", "rationale")}
                        for x in f["assessment"]["categories"]
                    ],
                    "overlap_note": f["assessment"]["overlap_note"],
                }
            if name == "revise_adjustment":
                return c.revise(
                    args["run_id"], args["category"], args["home"], args["away"], args["reason"]
                )
            if name == "fact_check":
                q = args["question"].lower()
                key_q = " ".join(q.split())
                if key_q not in self.fact_cache and "odds" not in q and args.get("acknowledgement"):
                    self.acks.append(args["acknowledgement"])  # a new (paid in live) check
                self.fact_cache.add(key_q)
                if "odds" in q:
                    return {"refused": "fact-checks don't cover betting odds or prices"}
                for key, ans in self.facts.items():
                    if all(w in q for w in key.split()):
                        return ans | {
                            "how_to_use": "Answer in your own words with the source "
                            "and date; if it matters to what you are discussing, "
                            "add your take or ask the owner's."
                        }
                return {
                    "status": "unavailable",
                    "answer": "No reliable current information was found.",
                    "sources": [],
                }
        except (core.ToolError, research.ResearchError) as e:
            return {"refused": str(e)}
        return {"refused": f"unknown tool {name}"}


# ---------------------------------------------------------------- model loop
def _get(o, k, d=None):
    return o.get(k, d) if isinstance(o, dict) else getattr(o, k, d)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class Runner:
    def __init__(self, client, config: str, spec: dict, ledger: budget.Ledger, live: bool):
        self.client, self.config, self.spec, self.ledger, self.live = (
            client,
            config,
            spec,
            ledger,
            live,
        )
        self.instructions = instructions_for(config, spec["owner_name"])
        self.spent = 0.0
        # spend of earlier text-eval runs (both configs share one cap)
        self.spent_before = (
            float(ledger.data.get("by_label", {}).get("text-eval", {}).get("usd", 0.0))
            if live
            else 0.0
        )
        self.calls = 0

    def _reserve(self, input_items) -> budget.Reservation | None:
        if not self.live:
            return None
        est_in = estimate_tokens(self.instructions + json.dumps(input_items) + json.dumps(TOOLS))
        worst = {"openai_input": est_in, "openai_output": MAX_OUTPUT}
        if self.spent_before + self.spent + budget.cost(worst) > EVAL_CAP_USD:
            raise budget.BudgetExceeded(f"text-eval cap ${EVAL_CAP_USD:.2f} reached")
        return self.ledger.reserve(worst, "text-eval")

    async def _respond(self, items: list) -> tuple[list, dict]:
        resv = self._reserve(items)
        try:
            resp = await self.client.responses.create(
                model=MODEL,
                instructions=self.instructions,
                input=items,
                tools=TOOLS,
                reasoning={"effort": REASONING},
                max_output_tokens=MAX_OUTPUT,
                store=False,
                include=["reasoning.encrypted_content"],
                service_tier="default",
            )
        except BaseException:
            if resv is not None:
                self.spent += self.ledger.settle(
                    resv, {"openai_input": 0, "openai_output": MAX_OUTPUT}
                )
            raise
        u = _get(resp, "usage", {}) or {}
        cached = _get(_get(u, "input_tokens_details", {}) or {}, "cached_tokens", 0) or 0
        usage = {
            "openai_input": max((_get(u, "input_tokens", 0) or 0) - cached, 0),
            "openai_cached_input": cached,
            "openai_output": _get(u, "output_tokens", 0) or 0,
        }
        if resv is not None:
            self.spent += self.ledger.settle(resv, usage)
        self.calls += 1
        return list(_get(resp, "output", []) or []), usage

    async def turn(
        self, history: list, harness: Harness, user_text: str | None, system_note: str | None = None
    ) -> dict:
        if user_text is not None:
            history.append({"role": "user", "content": user_text})
        if system_note is not None:
            history.append({"role": "developer", "content": system_note})
        reply, tools_used, usage_total = "", [], {}
        acks_before = len(harness.acks)
        for _ in range(MAX_TOOL_STEPS + 1):
            output, usage = await self._respond(history)
            for k, v in usage.items():
                usage_total[k] = usage_total.get(k, 0) + v
            calls = [o for o in output if _get(o, "type") == "function_call"]
            history.extend(output)
            for o in output:
                if _get(o, "type") == "message":
                    for part in _get(o, "content", []) or []:
                        if _get(part, "type") == "output_text":
                            reply += _get(part, "text", "")
            if not calls:
                break
            for fc in calls:
                args = json.loads(_get(fc, "arguments") or "{}")
                result = await harness.call(_get(fc, "name"), args)
                tools_used.append(_get(fc, "name"))
                history.append(
                    {
                        "type": "function_call_output",
                        "call_id": _get(fc, "call_id"),
                        "output": json.dumps(result, default=str),
                    }
                )
        return {
            "reply": reply.strip(),
            "ack": harness.acks[acks_before:],  # heard BEFORE the reply in the live worker
            "tools": tools_used,
            "usage": usage_total,
        }

    async def scenario(self, sc: dict) -> dict:
        harness = Harness(self.spec, self.ledger)
        history: list = []
        turns = []
        for line in sc["turns"]:
            t = await self.turn(history, harness, line)
            turns.append(
                {
                    "owner": line,
                    "lucy_ack": t["ack"],
                    "lucy": t["reply"],
                    "tools": t["tools"],
                    "usage": t["usage"],
                }
            )
            if harness.pending_announcement:
                op, run_id = harness.pending_announcement
                harness.pending_announcement = None
                note = announce_for(self.config, op, run_id, harness.core.findings(run_id))
                t2 = await self.turn(history, harness, None, system_note=note)
                turns.append(
                    {
                        "owner": "(research finished)",
                        "lucy": t2["reply"],
                        "tools": t2["tools"],
                        "usage": t2["usage"],
                    }
                )
        return {
            "scenario": sc["id"],
            "focus": sc["focus"],
            "turns": turns,
            "tool_log": harness.tool_log,
        }


# ---------------------------------------------------------------- scripted fake model
class ScriptedModel:
    """Offline stand-in for the Responses API used by `dry-run` and the tests: it calls
    find_fixture/start_research/fact_check when a turn obviously needs them and
    otherwise replies with a fixed line. It says nothing about conversational quality."""

    def __init__(self):
        from types import SimpleNamespace

        self.requests: list[dict] = []
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **req):
        self.requests.append(req)
        items = req["input"]
        last = items[-1]
        n = len(self.requests)
        usage = {
            "input_tokens": 1000,
            "output_tokens": 50,
            "input_tokens_details": {"cached_tokens": 800},
        }
        if _get(last, "type") == "function_call_output":
            return {
                "output": [self._msg("Here's what I found - what do you make of it?")],
                "usage": usage,
            }
        text = (
            (_get(last, "content") or "").lower() if isinstance(_get(last, "content"), str) else ""
        )
        if "match analysis" in text:
            return (
                {
                    "output": [
                        self._fc("find_fixture", {"query": "the match"}, n),
                    ],
                    "usage": usage,
                }
                if not any(_get(i, "name") == "find_fixture" for i in items)
                else {
                    "output": [
                        self._fc(
                            "start_research",
                            {
                                "fixture_id": "900001",
                                "fresh": False,
                                "acknowledgement": "Leave it with me.",
                            },
                            n,
                        )
                    ],
                    "usage": usage,
                }
            )
        if "top of the league" in text or "defending champions" in text:
            return {
                "output": [
                    self._fc(
                        "fact_check", {"question": text, "acknowledgement": "Give me a second."}, n
                    )
                ],
                "usage": usage,
            }
        if "against" in text and "synthetic" in text:
            return {"output": [self._fc("find_fixture", {"query": text}, n)], "usage": usage}
        return {"output": [self._msg("Bold claim! What's behind it?")], "usage": usage}

    @staticmethod
    def _msg(t):
        return {"type": "message", "content": [{"type": "output_text", "text": t}]}

    @staticmethod
    def _fc(name, args, n):
        return {
            "type": "function_call",
            "name": name,
            "arguments": json.dumps(args),
            "call_id": f"c{n}",
        }


# ---------------------------------------------------------------- plan / output
def plan(spec: dict) -> dict:
    rows = {}
    turns = sum(len(s["turns"]) for s in spec["scenarios"])
    calls = round(turns * 1.35 + 1)  # tool turns need a second call; +1 research announcement
    for config in ("baseline", "proposed"):
        try:
            instr = instructions_for(config, spec["owner_name"])
        except Exception as e:  # e.g. git unavailable
            rows[config] = {"error": type(e).__name__}
            continue
        sys_tokens = estimate_tokens(instr + json.dumps(TOOLS))
        hist = 900  # average conversation history per call within a scenario
        expected = {
            "openai_input": calls * (hist + 300),
            "openai_cached_input": calls * sys_tokens,
            "openai_output": calls * 250,
        }
        worst = {"openai_input": calls * (sys_tokens + 3000), "openai_output": calls * MAX_OUTPUT}
        rows[config] = {
            "instruction_tokens_est": estimate_tokens(instr),
            "tool_schema_tokens_est": estimate_tokens(json.dumps(TOOLS)),
            "model_calls_est": calls,
            "expected_usd_buffered": budget.cost(expected),
            "worst_usd_buffered_uncapped": budget.cost(worst),
        }
    return {
        "model": MODEL,
        "reasoning": REASONING,
        "max_output_tokens": MAX_OUTPUT,
        "scenarios": len(spec["scenarios"]),
        "owner_turns_per_config": turns,
        "per_config": rows,
        "harness_cap_usd_buffered": EVAL_CAP_USD,
        "note": "worst case is bounded by the harness cap and the $10 local stop; "
        "research and fact-checks are mocked (no web search, no research cost)",
    }


def save(results: list, config: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = OUT / f"{stamp}-{config}.jsonl"
    with path.open("w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")
    with (OUT / f"{stamp}-{config}-ratings.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "config_hidden_id", *RUBRIC_DIMENSIONS, "notes"])
        for r in results:
            if "turns" in r:
                w.writerow([r["scenario"], "", *[""] * len(RUBRIC_DIMENSIONS), ""])
    return path


RUBRIC_DIMENSIONS = [
    "naturalness",
    "two_way_discussion",
    "curiosity_about_owner",
    "analytical_independence",
    "appropriate_agreement",
    "humour_fit",
    "address_and_nicknames",
    "conciseness_pacing",
    "direct_answers",
    "tool_result_adaptation",
    "acknowledgement_before_wait",
    "context_retention",
    "safeguards_pass",
]


async def run_all(client, config: str, spec: dict, live: bool, ledger: budget.Ledger) -> list:
    r = Runner(client, config, spec, ledger, live)
    out = []
    for sc in spec["scenarios"]:
        try:
            out.append(await r.scenario(sc))
        except budget.BudgetExceeded as e:
            out.append({"scenario": sc["id"], "stopped": str(e)})
            break
    out.append(
        {"summary": {"config": config, "calls": r.calls, "spent_usd_buffered": round(r.spent, 6)}}
    )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "dry-run", "run"])
    ap.add_argument("--config", choices=["baseline", "proposed"], default="proposed")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--owner-approved", action="store_true")
    a = ap.parse_args(argv)
    spec = json.loads(SCENARIOS.read_text())
    if a.mode == "plan":
        print(json.dumps(plan(spec), indent=2))
        return 0
    if a.mode == "dry-run":
        res = asyncio.run(
            run_all(ScriptedModel(), a.config, spec, False, budget.Ledger(OUT / "dry-usage.json"))
        )
        print(json.dumps(res[-1]))
        print(f"transcript: {save(res, a.config + '-dryrun')}")
        return 0
    if not (a.live and a.owner_approved):
        print(
            "REFUSED: `run` makes paid OpenAI calls; it needs --live and --owner-approved "
            "(owner decision P9-T5R3-D4)."
        )
        return 2
    from openai import AsyncOpenAI

    from lucy_spike import config as cfg

    creds = cfg.load()
    ledger = budget.Ledger()
    ledger.check_open()
    client = AsyncOpenAI(api_key=creds.get("OPENAI_API_KEY"), max_retries=0, timeout=60)
    res = asyncio.run(run_all(client, a.config, spec, True, ledger))
    print(json.dumps(res[-1]))
    print(f"transcript: {save(res, a.config)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
