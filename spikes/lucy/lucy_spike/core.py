"""Transport-independent Lucy core for the spike: the tools behind Chat and Talk.

Plain Python, no LiveKit import, so it is tested offline. All tools are read-only:
fixtures come from static JSON extracts, market prices from a separate local file that
is opened only after a run is sealed. Nothing writes to any Diski 9 database, and no
code path can reach API-Football (tests/test_no_api_football.py).
"""

from __future__ import annotations

import asyncio
import copy
import itertools
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from . import budget, framework, lookup, markets, research
from .seal import RunStore, SealError

SPIKE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURES = SPIKE_DIR / "local" / "fixtures"
DEFAULT_MARKETS = SPIKE_DIR / "local" / "markets"
SYNTHETIC_FIXTURES = SPIKE_DIR / "fixtures"
# Cost guard for live tests: full research runs per session (fixture lookups are free)
MAX_RESEARCH_PER_SESSION = int(os.environ.get("LUCY_MAX_RESEARCH_PER_SESSION", "3"))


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
        address_terms=None,
    ):
        from . import profiles

        # how the owner addresses the active personality ("love", "my dear"...): removed
        # before fixture resolution so they can never match a team (e.g. darling ~
        # Darlington) or turn a contextual reference into a named one
        terms = (
            profiles.active_personality().address_terms if address_terms is None else address_terms
        )
        # phrases as word tuples, longest first ("young lady", "my dear", "love"...)
        phrases = {tuple(w for w in self._words(t)) for t in terms}
        phrases |= {ph[1:] for ph in phrases if len(ph) > 1 and ph[0] == "my"}
        self.address_phrases = sorted(
            (ph for ph in phrases if ph and ph != ("my",)), key=len, reverse=True
        )
        self.address_words = {w for ph in self.address_phrases for w in ph}
        self.fixtures_dir = Path(fixtures_dir or DEFAULT_FIXTURES)
        self.markets_dir = Path(markets_dir or DEFAULT_MARKETS)
        self.ledger = ledger or budget.Ledger()
        self.client = openai_client
        self.runs = RunStore()
        self.run_for_fixture: dict[str, str] = {}
        self.research_started = 0
        self.results: dict[str, research.ResearchResult] = {}
        self._task: asyncio.Task | None = None
        self.operations: list[dict] = []  # one entry per investigation, never removed
        self.lookups = lookup.LookupSession(openai_client, self.ledger)  # type B fact-checks
        self._op_ids = itertools.count(1)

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

    # ------------------------------------------------------------- resolution
    FUZZY_MIN = 0.8  # name similarity needed to count a misheard team name as a mention

    @staticmethod
    def _words(text: str) -> list[str]:
        import re
        import unicodedata

        t = unicodedata.normalize("NFKD", text.lower())
        t = "".join(c for c in t if not unicodedata.combining(c))
        return re.findall(r"[a-z0-9]+", t)

    GENERIC = {
        "fc",
        "afc",
        "the",
        "as",
        "sc",
        "united",
        "city",
        "town",
        "rovers",
        "athletic",
        "sporting",
        "real",
        "saint",
        "club",
        "county",
        "wanderers",
        "albion",
        "utd",
    }

    def _team_score(self, team: str, q_words: list[str], unique: set[str]) -> float:
        """1.0 when the team's full name, or a distinctive word that belongs to no other
        stored team (e.g. 'Sundowns', 'Liverpool'), is in the query; otherwise the best
        fuzzy similarity against query word spans of the same length."""
        from difflib import SequenceMatcher

        t_words = [w for w in self._words(team) if w not in {"fc", "afc", "the", "as", "sc"}]
        if not t_words:
            return 0.0
        n = len(t_words)
        joined_q = f" {' '.join(q_words)} "
        if f" {' '.join(t_words)} " in joined_q:
            return 1.0
        if any(w in q_words for w in t_words if w in unique and w not in self.GENERIC):
            return 1.0
        if any(w in q_words for w in t_words if w not in self.GENERIC and len(w) > 3):
            return 0.9  # shared word ('Manchester'): a mention, but never decisive alone
        target = " ".join(t_words)
        best = 0.0
        for k in {n, max(1, n - 1)}:
            for i in range(len(q_words) - k + 1):
                best = max(
                    best, SequenceMatcher(None, target, " ".join(q_words[i : i + k])).ratio()
                )
        return round(best, 3)

    COMPETITION_ALIASES = {
        "premier league": {"epl"},
        "premier soccer league": {"psl", "betway premiership", "dstv premiership"},
        "1st division": {"motsepe foundation championship", "first division"},
    }

    def _competition_mentioned(self, competition: str, q_words: list[str]) -> bool:
        words = self._words(competition)
        if not words:
            return False
        q = f" {' '.join(q_words)} "
        names = {" ".join(words)} | self.COMPETITION_ALIASES.get(" ".join(words), set())
        acronym = "".join(w[0] for w in words)
        if len(acronym) >= 3:
            names.add(acronym)
        return any(f" {n} " in q for n in names)

    DEICTIC = {
        "the match",
        "this match",
        "that match",
        "the game",
        "this game",
        "that game",
        "the fixture",
        "this fixture",
        "that fixture",
        "it",
        "this one",
        "that one",
    }

    def _protected_sequences(self) -> set[tuple[str, ...]]:
        """Word sequences of stored team and competition names: never stripped."""
        out: set[tuple[str, ...]] = set()
        for e in self._extracts().values():
            f = e["fixture"]
            for name in (f.get("home", ""), f.get("away", ""), f.get("competition", "")):
                w = self._words(name)
                for a in range(len(w)):
                    for b in range(a + 1, len(w) + 1):
                        out.add(tuple(w[a:b]))
        return out

    def _strip_address(self, query: str) -> str:
        """Remove forms of address ('young lady', 'my dear', 'love'...) as whole phrases,
        context-sensitively: a phrase that is part of a stored team or competition name
        in this position (e.g. 'Young Boys') is kept, and only the address words
        themselves are removed (plus a directly preceding 'my')."""
        words = self._words(query)
        protected = self._protected_sequences()
        longest = max((len(x) for x in protected), default=1)
        out: list[str] = []
        i = 0
        while i < len(words):
            # keep a stored name that starts here, whole
            kept = next(
                (
                    n
                    for n in range(min(longest, len(words) - i), 0, -1)
                    if tuple(words[i : i + n]) in protected
                    and not (n == 1 and (words[i],) in self.address_phrases)
                ),
                0,
            )
            hit = next(
                (
                    ph
                    for ph in self.address_phrases
                    if tuple(words[i : i + len(ph)]) == ph and len(ph) >= kept
                ),
                None,
            )
            if hit is not None and kept <= len(hit) and tuple(hit) not in protected:
                if out and out[-1] == "my":
                    out.pop()
                i += len(hit)
                continue
            if kept:
                out.extend(words[i : i + kept])
                i += kept
                continue
            out.append(words[i])
            i += 1
        return " ".join(out)

    def _is_deictic(self, query: str) -> bool:
        import re

        q = self._strip_address(query)
        stripped = f" {q} "
        for filler in (
            "give me",
            "tell me about",
            "your analysis of",
            "have a look at",
            "can you",
            "could you",
            "please",
            "for me",
            "hey",
            "lucy",
            "analyse",
            "analyze",
            "research",
            "look at",
            "do",
            "now",
            "analysis",
            "your",
            "of",
        ):
            stripped = re.sub(rf"\b{filler}\b", " ", stripped)
        stripped = " ".join(stripped.split())
        return stripped in self.DEICTIC or q in self.DEICTIC

    def resolve_fixture(self, query: str, context_fixture_id: str | None = None) -> dict:
        """See _resolve. A purely contextual reference ('the match', 'this game') resolves
        to the fixture most recently resolved or researched in this conversation, with
        match 'context'; without such a fixture it is not resolved."""
        if self._is_deictic(query):
            if context_fixture_id and str(context_fixture_id) in self._extracts():
                e = self.extract(context_fixture_id)
                return {
                    "status": "resolved",
                    "match": "context",
                    "fixture": self._label(e),
                    "fixture_id": str(e["fixture"]["id"]),
                    "state": e["state"],
                }
            return {
                "status": "ambiguous",
                "query": query[:80],
                "candidates": [
                    {"fixture": self._label(x), "fixture_id": str(x["fixture"]["id"])}
                    for x in self._extracts().values()
                ],
                "note": "No fixture has been discussed yet; ask which match.",
            }
        return self._resolve(query)

    def _resolve(self, query: str) -> dict:
        """Resolve a natural (possibly misheard) reference to ONE fixture in the spike's
        stored extracts. Read-only; never starts research. Returns
        status 'resolved' (with match 'exact' or 'fuzzy'), 'ambiguous' (candidates) or
        'not_found' (available fixtures). Lucy must confirm fuzzy matches and ask about
        ambiguous ones before any research (P9-CLAR-1)."""
        extracts = list(self._extracts().values())
        q = query.strip()
        for e in extracts:
            if q == str(e["fixture"]["id"]):
                return {
                    "status": "resolved",
                    "match": "exact",
                    "fixture": self._label(e),
                    "fixture_id": str(e["fixture"]["id"]),
                    "state": e["state"],
                }
        q_words = self._strip_address(q).split()
        counts: dict[str, int] = {}
        for e in extracts:
            for side in ("home", "away"):
                for w in set(self._words(e["fixture"][side])):
                    counts[w] = counts.get(w, 0) + 1
        unique = {w for w, c in counts.items() if c == 1}
        scored = []
        for e in extracts:
            f = e["fixture"]
            teams = [
                self._team_score(f["home"], q_words, unique),
                self._team_score(f["away"], q_words, unique),
            ]
            comp = 1.0 if self._competition_mentioned(f.get("competition") or "", q_words) else 0.0
            hits = [x for x in teams if x >= self.FUZZY_MIN]
            if hits or comp:
                scored.append((len(hits), sum(hits), comp, min(hits) if hits else 0.0, e))
        if not scored:
            return {
                "status": "not_found",
                "query": q[:80],
                "available": [self._label(e) for e in extracts],
            }
        scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        top = scored[0]
        rivals = [
            x for x in scored[1:] if (x[0], x[2]) == (top[0], top[2]) and abs(x[1] - top[1]) < 0.15
        ]
        if rivals or (top[0] == 0 and len(scored) > 1) or (top[0] == 1 and top[3] == 0.9):
            cands = [top] + rivals if rivals else scored
            return {
                "status": "ambiguous",
                "query": q[:80],
                "candidates": [
                    {"fixture": self._label(x[4]), "fixture_id": str(x[4]["fixture"]["id"])}
                    for x in cands
                ],
            }
        e = top[4]
        return {
            "status": "resolved",
            "match": "exact" if top[3] in (0.0, 1.0) else "fuzzy",
            "teams_matched": top[0],
            "fixture": self._label(e),
            "fixture_id": str(e["fixture"]["id"]),
            "state": e["state"],
        }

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
    # Research operations: each is bound at start to ONE fixture and an immutable copy of
    # its market-free input (input_sha256). States: pending -> running -> completed |
    # failed | cancelled. A failed or cancelled operation never produces findings,
    # numbers or a run; it stays in the history so it is reported, not forgotten.
    TERMINAL = ("completed", "failed", "cancelled")

    @staticmethod
    def _public(op: dict) -> dict:
        keys = (
            "op_id",
            "fixture_id",
            "fixture",
            "state",
            "stage",
            "progress",
            "searches",
            "reason",
            "reason_text",
            "elapsed_s",
            "run_id",
            "seconds",
            "cost_usd_estimate",
            "charged_usd_estimate",
            "possible_market_exposure",
        )
        out = {k: op[k] for k in keys if op.get(k) is not None}
        if op["state"] in ("pending", "running"):
            out["elapsed_s"] = round(time.monotonic() - op["_t0"], 1)
        if op["state"] != "completed":
            out["findings_available"] = False
        return out

    def current_operation(self) -> dict | None:
        return self.operations[-1] if self.operations else None

    def research_status(self) -> dict:
        """The latest operation (state, stage, progress) plus the session's history."""
        op = self.current_operation()
        if op is None:
            return {"state": "idle", "operations": []}
        return self._public(op) | {"operations": [self._public(o) for o in self.operations]}

    def last_attempt(self, fixture_id) -> dict | None:
        for op in reversed(self.operations):
            if op["fixture_id"] == str(fixture_id):
                return op
        return None

    async def start_research(self, fixture_id, notify=None, fresh: bool = False) -> dict:
        fid = str(fixture_id)
        if self.research_started >= MAX_RESEARCH_PER_SESSION and not self.run_for_fixture.get(fid):
            raise ToolError(
                f"research limit for this session reached "
                f"({MAX_RESEARCH_PER_SESSION} runs); discuss existing findings"
            )
        existing = self.run_for_fixture.get(fid)
        if existing and not fresh:
            # duplicate or follow-up request: reuse the sealed findings, no new web research
            return {
                "already_researched": True,
                "run_id": existing,
                "fixture": self._label(self.extract(fid)),
                "note": "Discuss the existing findings; only redo research if the user "
                "explicitly asks for fresh research.",
            }
        last = self.last_attempt(fid)
        if last and last["state"] in ("failed", "cancelled") and not fresh:
            # never retry a failed (paid) investigation automatically
            return {
                "previous_attempt": last["state"],
                "fixture": last["fixture"],
                "reason_text": last.get("reason_text", ""),
                "note": "The last attempt did not complete and produced no findings. Ask the "
                "user whether to try again; only call start_research with fresh=true if "
                "they say yes. Another attempt is a new paid run.",
            }
        if self._task and not self._task.done():
            raise ToolError("an investigation is already running (one at a time)")
        if self.client is None:
            raise ToolError("research is not available in this mode (no OpenAI client)")
        e = copy.deepcopy(self.extract(fid))  # immutable input for this operation only
        if e["state"] != "A":
            raise ToolError("research refused: no reliable starting point (State C)")
        self.ledger.check_open()
        op = {
            "op_id": next(self._op_ids),
            "fixture_id": fid,
            "fixture": self._label(e),
            "input_sha256": research.input_digest(e),
            "state": "pending",
            "stage": "queued",
            "progress": "queued",
            "_t0": time.monotonic(),
        }
        self.operations.append(op)
        trace: dict = {}

        async def progress(msg: str):
            op["progress"] = msg
            op["stage"] = trace.get("stage", op["stage"])
            op["searches"] = trace.get("searches", 0)
            if op["state"] == "pending":
                op["state"] = "running"
            if notify:
                await notify(msg)

        async def _job():
            try:
                res = await research.run(
                    self.client, e, self.ledger, progress=progress, trace=trace
                )
                if res.input_sha256 != op["input_sha256"]:
                    raise research.ResearchError("input digest mismatch", "input_changed")
                run = self.runs.create(
                    fid,
                    "A",
                    self.baseline_stamp(e),
                    {
                        "adjustments": {
                            c["key"]: {"home": c["home"], "away": c["away"]}
                            for c in res.assessment["categories"]
                        },
                        "assessment": res.assessment,
                        "input_sha256": res.input_sha256,
                    },
                )
                self.runs.seal(run.id)  # seal before any market reveal
                self.run_for_fixture[fid] = run.id
                self.results[run.id] = res
                op.update(
                    state="completed",
                    stage="done",
                    progress="done",
                    run_id=run.id,
                    seconds=res.seconds,
                    cost_usd_estimate=res.cost_usd,
                    searches=res.searches,
                    possible_market_exposure=res.leakage["possible_market_exposure"],
                )
                return run.id
            except asyncio.CancelledError:
                op.update(state="cancelled", stage=trace.get("stage", op["stage"]))
                op["elapsed_s"] = round(time.monotonic() - op["_t0"], 1)
                raise
            except research.ResearchFailed as ex:
                op.update(state="failed", **ex.as_dict())
                raise
            except Exception as ex:  # defensive: classify, never expose the message
                reason = research.classify(ex)
                op.update(
                    state="failed",
                    stage=trace.get("stage", op["stage"]),
                    reason=reason,
                    reason_text=research.reason_text(reason),
                    elapsed_s=round(time.monotonic() - op["_t0"], 1),
                )
                raise

        self.research_started += 1
        self._task = asyncio.create_task(_job())
        op["_task"] = self._task
        return {"started": True, "fixture": op["fixture"], "op_id": op["op_id"]}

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
