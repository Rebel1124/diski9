"""Transport-independent Lucy core for the spike: the tools behind Chat and Talk.

Plain Python, no LiveKit import, so it is tested offline. All tools are read-only:
fixtures come from static JSON extracts, market prices from a separate local file that
is opened only after a run is sealed. Nothing writes to any Diski 9 database, and no
code path can reach API-Football (tests/test_no_api_football.py).
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from . import budget, framework, markets, research
from .seal import RunStore, SealError

SPIKE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURES = SPIKE_DIR / "local" / "fixtures"
DEFAULT_MARKETS = SPIKE_DIR / "local" / "markets"
SYNTHETIC_FIXTURES = SPIKE_DIR / "fixtures"


class ToolError(RuntimeError):
    """A refusal or invalid request, phrased for the user."""


class LucyCore:
    def __init__(
        self,
        *,
        fixtures_dir: Path | None = None,
        markets_dir: Path | None = None,
        ledger: budget.Ledger | None = None,
        openai_client=None,
    ):
        self.fixtures_dir = Path(fixtures_dir or DEFAULT_FIXTURES)
        self.markets_dir = Path(markets_dir or DEFAULT_MARKETS)
        self.ledger = ledger or budget.Ledger()
        self.client = openai_client
        self.runs = RunStore()
        self.results: dict[str, research.ResearchResult] = {}
        self._task: asyncio.Task | None = None
        self._status: dict = {"state": "idle"}

    # ------------------------------------------------------------- fixtures
    def _extracts(self) -> dict[str, dict]:
        out = {}
        for d in (self.fixtures_dir, SYNTHETIC_FIXTURES):
            if d.is_dir():
                for p in sorted(d.glob("*.json")):
                    data = json.loads(p.read_text())
                    out.setdefault(str(data["fixture"]["id"]), data)
        return out

    def extract(self, fixture_id) -> dict:
        ex = self._extracts().get(str(fixture_id))
        if not ex:
            raise ToolError(f"fixture {fixture_id} is not in the spike's fixture extracts")
        return ex

    def find_fixture(self, query: str) -> dict:
        q = query.lower()
        hits = [
            e
            for e in self._extracts().values()
            if q in f"{e['fixture']['home']} {e['fixture']['away']}".lower()
            or q == str(e["fixture"]["id"])
            or all(
                w in f"{e['fixture']['home']} v {e['fixture']['away']}".lower()
                for w in q.replace(" vs ", " ").replace(" v ", " ").split()
            )
        ]
        if not hits:
            raise ToolError(f"no fixture matching '{query}' in the spike extracts")
        if len(hits) > 1:
            raise ToolError("several fixtures match: " + "; ".join(self._label(h) for h in hits))
        return hits[0]

    @staticmethod
    def _label(e: dict) -> str:
        f = e["fixture"]
        return f"{f['home']} v {f['away']} ({f['competition']}, {f['kickoff'][:10]}, id {f['id']})"

    def list_fixtures(self) -> list[dict]:
        return [
            {
                "id": e["fixture"]["id"],
                "match": self._label(e),
                "state": e["state"],
                "synthetic": bool(e.get("synthetic")),
            }
            for e in self._extracts().values()
        ]

    def fixture_facts(self, fixture_id) -> dict:
        e = self.extract(fixture_id)
        f = e["fixture"]
        kickoff = datetime.fromisoformat(f["kickoff"])
        rest = {}
        for s in framework.SIDES:
            ms = (e["teams"][s]["form"] or {}).get("matches") or []
            if ms:
                last = datetime.fromisoformat(ms[0]["date"]).replace(tzinfo=UTC)
                rest[s] = {"last_stored_match": ms[0]["date"], "days_since": (kickoff - last).days}
        return {
            "fixture": f,
            "state": e["state"],
            "rest_from_stored_matches": rest,
            "freshness": e.get("freshness"),
            "synthetic": bool(e.get("synthetic")),
            "caveat": "Rest days use the last STORED match; later matches may be missing "
            "if the store has not been refreshed.",
        }

    def research_context(self, fixture_id) -> dict:
        e = self.extract(fixture_id)
        if e["state"] != "A":
            return {
                "state": e["state"],
                "refused": True,
                "message": "No reliable starting point: no goals, probabilities, "
                "adjustments or value for this fixture.",
            }
        ctx = research.projection_for_research(e)
        ctx["state"] = "A"
        return ctx

    def store_coverage(self) -> dict:
        fr = [e.get("freshness") or {} for e in self._extracts().values()]
        return {
            "coverage": "Premier League, Championship, PSL, SA 1st Division (2023-2026); "
            "La Liga, Ligue 1, Bundesliga, Serie A (2025-2026)",
            "not_stored": "players, line-ups, injuries, scorers, cards, xG, managers, "
            "anything before 2023",
            "latest_ingestion": max((f.get("latest_ingestion") or "" for f in fr), default=None),
            "spike_scope": "the spike only sees the fixture extracts listed by list_fixtures",
        }

    # ------------------------------------------------------------- research
    def research_status(self) -> dict:
        return dict(self._status)

    async def start_research(self, fixture_id, notify=None) -> dict:
        if self._task and not self._task.done():
            raise ToolError("an investigation is already running (one at a time)")
        if self.client is None:
            raise ToolError("research is not available in this mode (no OpenAI client)")
        e = self.extract(fixture_id)
        if e["state"] != "A":
            raise ToolError("research refused: no reliable starting point (State C)")
        self.ledger.check_open()
        self._status = {"state": "running", "fixture": self._label(e), "progress": "queued"}

        async def progress(msg: str):
            self._status["progress"] = msg
            if notify:
                await notify(msg)

        async def _job():
            try:
                res = await research.run(self.client, e, self.ledger, progress=progress)
                run = self.runs.create(
                    str(e["fixture"]["id"]),
                    "A",
                    self.baseline_stamp(e),
                    {
                        "adjustments": {
                            c["key"]: {"home": c["home"], "away": c["away"]}
                            for c in res.assessment["categories"]
                        },
                        "assessment": res.assessment,
                    },
                )
                self.runs.seal(run.id)  # seal before any market reveal
                self.results[run.id] = res
                self._status = {
                    "state": "done",
                    "run_id": run.id,
                    "fixture": self._label(e),
                    "seconds": res.seconds,
                    "cost_usd_estimate": res.cost_usd,
                    "searches": res.searches,
                    "possible_market_exposure": res.leakage["possible_market_exposure"],
                }
                return run.id
            except asyncio.CancelledError:
                self._status = {"state": "cancelled", "fixture": self._label(e)}
                raise
            except Exception as ex:  # surfaced to the user, no content logged
                self._status = {"state": "failed", "fixture": self._label(e), "error": str(ex)}
                raise

        self._task = asyncio.create_task(_job())
        return {"started": True, "fixture": self._label(e)}

    async def wait(self):
        if self._task:
            return await self._task

    def cancel_research(self) -> dict:
        if self._task and not self._task.done():
            self._task.cancel()
            return {"cancelled": True}
        return {"cancelled": False, "reason": "no investigation running"}

    @staticmethod
    def baseline_stamp(e: dict) -> str:
        eg = e["starting_point"]["estimated_goals"]
        return f"spike|{e['fixture']['id']}|{eg['home']:.2f}|{eg['away']:.2f}"

    def findings(self, run_id: str) -> dict:
        res = self.results.get(run_id)
        if not res:
            raise ToolError(f"unknown run {run_id}")
        run = self.runs.get(run_id)
        return {
            "run_id": run_id,
            "sealed": run.sealed,
            "assessment": res.assessment,
            "breakdown": res.breakdown,
            "citations": res.citations,
            "market_exposure_check": res.leakage,
            "warnings": res.warnings,
            "revisions": run.revisions,
        }

    # ------------------------------------------------------------- numbers
    def preview(self, run_id: str) -> dict:
        run = self.runs.get(run_id)
        e = self.extract(run.fixture_id)
        base = e["starting_point"]["estimated_goals"]
        bd = framework.validate_adjustments(self.runs.latest_adjustments(run_id), base)
        return markets.preview(
            {s: bd[s]["base"] for s in framework.SIDES},
            {s: bd[s]["final"] for s in framework.SIDES},
        ) | {"unadjusted": bd["unadjusted"]}

    def revise(self, run_id: str, category: str, home: float, away: float, reason: str) -> dict:
        if category == "manual":
            raise ToolError("Section D is the user's own adjustment; Lucy never changes it")
        if category not in framework.RESEARCH_KEYS:
            raise ToolError(f"unknown category {category}")
        if not reason.strip():
            raise ToolError("a revision needs a reason")
        adj = self.runs.latest_adjustments(run_id)
        adj[category] = {"home": float(home), "away": float(away)}
        e = self.extract(self.runs.get(run_id).fixture_id)
        try:
            framework.validate_adjustments(adj, e["starting_point"]["estimated_goals"])
        except framework.ProposalError as ex:
            raise ToolError(str(ex)) from ex
        rev = self.runs.revise(run_id, adj, reason)
        return {"revision": rev["n"], "label": rev["label"], "preview": self.preview(run_id)}

    def market_comparison(self, run_id: str, market: str = "1X2") -> dict:
        try:
            run = self.runs.reveal(run_id)
        except SealError as ex:
            raise ToolError(str(ex)) from ex
        if market not in markets.MARKET_KEYS:
            raise ToolError(f"market must be one of {list(markets.MARKET_KEYS)}")
        p = self.markets_dir / f"{run.fixture_id}.json"
        if not p.is_file():
            p = SYNTHETIC_FIXTURES / "markets" / f"{run.fixture_id}.json"
        if not p.is_file():
            raise ToolError("no market prices are available for this fixture in the spike")
        prices_file = json.loads(p.read_text())
        prices = prices_file.get(market)
        if not prices:
            raise ToolError(f"no {market} prices in the market file")
        e = self.extract(run.fixture_id)
        pv = self.preview(run_id)
        model = markets.compare(market, e["starting_point"]["probabilities"], prices)
        lucy = markets.compare(market, pv["revised"], prices)
        return {
            "market": market,
            "price_source": prices_file.get("source"),
            "captured_at": prices_file.get("captured_at"),
            "reference_note": "Consensus reference odds, not an executable offer.",
            "diski9_model": model,
            "lucy_adjusted": None if pv["unadjusted"] else lucy,
            "lucy_note": "Lucy's adjusted view is a subjective assessment on top of the "
            "independent model; its edge and EV are conditional on that "
            "assessment being right.",
            "revealed_after_seal": True,
        }
