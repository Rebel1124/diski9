"""Computer opponents: the registry and the shared strategy engine (Phase 8 CP7.1,
design ``docs/architecture/phase8_cp7_design.md`` accepted at ``584994d``).

Pure: no database, no clock, no knowledge of results or of other entries. Given an
eligible pool (the outcomes a human could select at that moment), an opponent and a
seed, :func:`build` returns one portfolio or a typed reason why none can be built.

* **One engine for all 20 opponents.** Slots are filled bucket by bucket (A, B, C);
  each slot is drawn among the outcomes the production
  :func:`~diski9.challenge.structured.selection_blocks` leaves open, with probability
  proportional to ``exp(sum(beta * feature) + league/market repeat terms)``.
* **Validity.** If the pool admits a complete valid portfolio, every draw keeps one
  available, so the build completes. An empty or infeasible pool returns
  ``reason="infeasible"`` before any draw. The production entry services remain
  authoritative: the result is only a proposed draft.
* **Determinism.** Candidates are sorted by outcome key before weighting; each slot
  uses one ``random()`` from ``Generator(PCG64(seed))`` mapped through the cumulative
  weights. Identical strategy version, seed and pool give the identical portfolio.
* **Missing model probability.** Model features take neutral constants (``model``
  0.5, ``edge``/``ev``/``rel_pos`` 0); a market probability is never used as a model
  estimate.

Display names and personalities are presentation only. The opponent key (``opp01``
to ``opp20``) is the stable identity: the identity subject, the seed input and the
audit key. ``opponents-v1`` weights are the accepted CP7.0 research configuration.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from diski9.challenge.config import ChallengeConfig
from diski9.challenge.structured import (
    ChallengeOutcome,
    assess_outcome,
    portfolio_feasible,
    selection_blocks,
)

STRATEGY_VERSION = "opponents-v1"
IDENTITY_PROVIDER = "computer"
FOOTNOTE = "Computer opponents follow fixed selection rules and have no extra information."

STRONG, MODERATE, MARKET, DRAW = 3.0, 1.5, 2.0, 2.5
# Vuvuzela Vibes: each round, three of these features with beta uniform in [-2.5, 2.5]
VARYING_FEATURES = ("prob", "model", "edge", "ev", "x1x2", "xdraw", "xover", "xunder", "xbtts")
VARYING_COUNT, VARYING_RANGE = 3, 2.5


@dataclass(frozen=True)
class Opponent:
    key: str  # stable identity: identity subject, seed input, audit key
    display_name: str  # shown everywhere (may contain & and ')
    username: str  # stored profile username (satisfies the D-05 username rule)
    family: str
    strategy: str  # factual strategy description
    personality: str  # humorous character line (never implies ability)
    research_key: str  # CP7.0 research name, for the evidence mapping
    betas: Mapping[str, float] = field(default_factory=dict)
    league_repeat: float = 0.0
    market_repeat: float = 0.0
    fixture_uniform: bool = False  # neutral benchmark: uniform fixture, then outcome
    varies: bool = False  # new random preferences every round

    @property
    def alias(self) -> str:
        """The fixed anonymous alias of the profile (``Anonymous 910000NN``)."""
        return f"Anonymous {91000000 + int(self.key[3:])}"


def _o(key, name, family, strategy, personality, research, username=None, **kw) -> Opponent:
    return Opponent(key, name, username or name, family, strategy, personality, research, **kw)


C, A, R, M, U = (
    "Conservatives",
    "Analysts",
    "Risk Takers",
    "Market Specialists",
    "Unpredictables",
)
REGISTRY: tuple[Opponent, ...] = (
    _o("opp01", "Stoep Sitter Sam", C, "Strong preference for higher probabilities",
       "Watches from the porch and waits for certainty.", "captain_cautious",
       betas={"prob": STRONG}),
    _o("opp02", "Tannie Two-Nil", C, "Moderate preference for higher probabilities",
       "Auntie likes a tidy, safe scoreline.", "guardian", betas={"prob": MODERATE}),
    _o("opp03", "Rooibos Ronnie", C, "Higher-probability match result selections",
       "Calm, steady and never overheated.", "banker",
       betas={"prob": MODERATE, "x1x2": MARKET}),
    _o("opp04", "Vetkoek Vincent", C, "Higher-probability goals markets",
       "Comfort-food picks every time.", "safe_hands",
       betas={"prob": MODERATE, "xgoals": MARKET}),
    _o("opp05", "Kasi Codebook", A, "Favours positive model-estimated EV",
       "The township's resident football numbers expert.", "professor",
       betas={"ev": STRONG}),
    _o("opp06", "Rusk & Research", A, "Favours positive probability edge",
       "Dunks into the data every morning.", "mathematician",
       username="Rusk and Research", betas={"edge": STRONG}),
    _o("opp07", "Biltong Breakdown", A, "Favours model-estimated success probabilities",
       "Chews over every detail slowly.", "statistician", betas={"model": STRONG}),
    _o("opp08", "Chakalaka Charts", A, "Balances model probability and EV",
       "Spicy stats, served hot.", "tactician", betas={"model": MODERATE, "ev": MODERATE}),
    _o("opp09", "Gatvol Gary", R, "Strong preference for lower probabilities",
       "Never afraid to back the underdog.", "maverick", betas={"prob": -STRONG}),
    _o("opp10", "Spreadsheet Sbu", R, "Prefers less-fancied match result selections",
       "Has a tab for every team.", "underdog",
       betas={"prob": -MODERATE, "x1x2": MARKET}),
    _o("opp11", "Kwaito Kickoff", R,
       "Favours positive relative disagreement between model and market",
       "High energy from the first whistle.", "contrarian",
       betas={"rel_pos": STRONG, "prob": -0.5}),
    _o("opp12", "Lekker Longshot", R, "Moderate preference for lower probabilities",
       "Always looking for a lekker surprise.", "dark_horse", betas={"prob": -MODERATE}),
    _o("opp13", "Krugerrand Kenny", M, "Prefers Over 2.5 goals",
       "Only deals in gold-standard selections.", "goal_machine", betas={"xover": MARKET}),
    _o("opp14", "Spaza Spreads", M, "Prefers Under 2.5 goals",
       "Knows the price of everything on the shelf.", "the_wall", betas={"xunder": MARKET}),
    _o("opp15", "Pap & Points", M, "Prefers Both Teams to Score markets",
       "Loads up on football predictions.", "double_trouble",
       username="Pap and Points", betas={"xbtts": MARKET}),
    _o("opp16", "Stokvel Steve", M, "Prefers draws",
       "Pools the information and shares out the insights.", "diplomat",
       betas={"xdraw": DRAW}),
    _o("opp17", "Howzit Hendrik", U, "Neutral random eligible selections",
       "You never know what he'll say next.", "wizard", fixture_uniform=True),
    _o("opp18", "Sho't Left Sindi", U, "Prefers diversity across leagues",
       "Always ready for a quick football detour.", "explorer",
       username="Shot Left Sindi", league_repeat=-2.0),
    _o("opp19", "Now-Now Nandi", U, "Prefers diversity across markets",
       "She'll decide now-now, which could mean anytime.", "avenger", market_repeat=-1.5),
    _o("opp20", "Vuvuzela Vibes", U, "Randomly varies selection preferences each round",
       "Loud, chaotic, impossible to ignore.", "magician", varies=True),
)  # fmt: skip
BY_KEY: Mapping[str, Opponent] = {o.key: o for o in REGISTRY}


def display_name(key: str) -> str | None:
    """The approved display name for an opponent key (None if unknown)."""
    o = BY_KEY.get(key)
    return o.display_name if o else None


# ------------------------------------------------------------------ seeds and fingerprint
def seed_for(stream: str, round_code: str, key: str, version: str = STRATEGY_VERSION) -> int:
    """Fixed per (stream, round, opponent, strategy version): never a display name, an
    attempt number or a time, so a failure can never be used to draw again."""
    blob = "|".join(("diski9-opponents", stream, round_code, key, version)).encode()
    return int.from_bytes(hashlib.sha256(blob).digest()[:8], "big")


def seed_digest(seed: int) -> str:
    return hashlib.sha256(str(seed).encode()).hexdigest()[:16]


def pool_fingerprint(
    snapshot_id: int,
    snapshot_fingerprint: str,
    eligible: Sequence[ChallengeOutcome],
    version: str = STRATEGY_VERSION,
) -> str:
    """Digest of every input that affects generation: the immutable edition (its id
    and the existing ``RoundSnapshot.fingerprint`` over probabilities, odds, model
    values and config), the **actual eligible outcome set** at that moment (which
    reflects fixture cutoffs and price freshness) and the strategy version."""
    keys = sorted("|".join(map(str, o.key)) for o in eligible)
    blob = "\n".join([str(snapshot_id), snapshot_fingerprint, version, *keys]).encode()
    return hashlib.sha256(blob).hexdigest()[:24]


# ------------------------------------------------------------------ features
def _clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def features(o: ChallengeOutcome, band: tuple[float, float]) -> dict[str, float]:
    """Bounded features of an eligible outcome within its bucket band. Without a
    model probability the model features are neutral constants."""
    lo, hi = band
    p, pm, odds = o.market_probability, o.model_probability, float(o.reference_odds)
    market, side = str(o.market), str(o.outcome)
    f = {
        "prob": _clip((p - lo) / (hi - lo), 0.0, 1.0),
        "x1x2": float(market == "1X2"),
        "xdraw": float(side == "DRAW"),
        "xover": float(side == "OVER_2_5"),
        "xunder": float(side == "UNDER_2_5"),
        "xbtts": float(market == "BTTS"),
        "xgoals": float(market in ("OU25", "BTTS")),
    }
    if pm is None:
        f.update(model=0.5, edge=0.0, ev=0.0, rel_pos=0.0)
    else:
        f.update(
            model=_clip((pm - lo) / (hi - lo), 0.0, 1.0),
            edge=_clip((pm - p) / 0.10),
            ev=_clip((pm * odds - 1.0) / 0.25),
            rel_pos=_clip(max(0.0, math.log(pm / p)) / math.log(1.5), 0.0, 1.0),
        )
    return f


# ------------------------------------------------------------------ engine
@dataclass(frozen=True)
class BuildResult:
    portfolio: tuple[ChallengeOutcome, ...]  # position order A, A, A, A, B, B, B, C, C
    reason: str | None  # None on success; "infeasible" when no valid portfolio exists
    pool_size: int
    model_coverage: int  # eligible outcomes with a model probability
    betas: Mapping[str, float]  # the preferences used (per round for Vuvuzela Vibes)

    @property
    def ok(self) -> bool:
        return self.reason is None

    def selections(self) -> list[dict]:
        return [
            {"fixture_id": o.fixture_id, "market": str(o.market), "outcome": str(o.outcome)}
            for o in self.portfolio
        ]

    def digest(self) -> str:
        return hashlib.sha256(
            "\n".join("|".join(map(str, o.key)) for o in self.portfolio).encode()
        ).hexdigest()[:24]


def _sort_key(o: ChallengeOutcome) -> tuple:
    return (str(o.fixture_id), str(o.market), str(o.outcome))


def varying_betas(rng: np.random.Generator) -> dict[str, float]:
    remaining = list(VARYING_FEATURES)
    out: dict[str, float] = {}
    for _ in range(VARYING_COUNT):
        name = remaining.pop(min(int(rng.random() * len(remaining)), len(remaining) - 1))
        out[name] = -VARYING_RANGE + 2 * VARYING_RANGE * rng.random()
    return out


def _pick(weights: Sequence[float], u: float) -> int:
    total = math.fsum(weights)
    target, acc = u * total, 0.0
    for i, w in enumerate(weights):
        acc += w
        if target < acc:
            return i
    return len(weights) - 1


def build(
    opponent: Opponent,
    pool: Sequence[ChallengeOutcome],
    snapshot_at: datetime,
    config: ChallengeConfig,
    seed: int,
    leagues: Mapping[int | str, int] | None = None,
) -> BuildResult:
    """One portfolio for ``opponent`` from the eligible ``pool`` (deterministic in
    ``seed`` and the pool). ``leagues`` maps fixture id to league id (for the league
    diversity preference); outcomes' own ``league_id`` is the fallback."""
    rng = np.random.Generator(np.random.PCG64(seed))
    betas = varying_betas(rng) if opponent.varies else dict(opponent.betas)
    cands_all = sorted(pool, key=_sort_key)
    assess = {o.key: assess_outcome(o, snapshot_at, config) for o in cands_all}
    eligible = [o for o in cands_all if assess[o.key].eligible]
    coverage = sum(o.model_probability is not None for o in eligible)
    empty = BuildResult((), "infeasible", len(eligible), coverage, betas)
    if not eligible or not portfolio_feasible(eligible, snapshot_at, config):
        return empty
    bands = {b.code: (b.band.lower, b.band.upper) for b in config.buckets}
    leagues = leagues or {}

    def league(o: ChallengeOutcome):
        return leagues.get(o.fixture_id, o.league_id)

    feats = {o.key: features(o, bands[assess[o.key].bucket]) for o in eligible}
    chosen: list[ChallengeOutcome] = []
    for spec in config.buckets:
        for _ in range(spec.selections):
            blocks = selection_blocks(chosen, eligible, snapshot_at, config)
            cands = [
                o for o in eligible
                if o.key not in blocks and assess[o.key].bucket == spec.code
            ]  # fmt: skip
            if not cands:  # defensive: unreachable when the pool was feasible
                return empty
            if opponent.fixture_uniform:
                per_fixture = Counter(o.fixture_id for o in cands)
                weights = [1.0 / per_fixture[o.fixture_id] for o in cands]
            else:
                used_l = Counter(league(o) for o in chosen)
                used_m = Counter(str(o.market) for o in chosen)
                logw = [
                    sum(b * feats[o.key][k] for k, b in betas.items())
                    + opponent.league_repeat * used_l[league(o)]
                    + opponent.market_repeat * used_m[str(o.market)]
                    for o in cands
                ]
                top = max(logw)
                weights = [math.exp(v - top) for v in logw]
            chosen.append(cands[_pick(weights, rng.random())])
    return BuildResult(tuple(chosen), None, len(eligible), coverage, betas)


__all__ = [
    "BY_KEY",
    "FOOTNOTE",
    "IDENTITY_PROVIDER",
    "REGISTRY",
    "STRATEGY_VERSION",
    "BuildResult",
    "Opponent",
    "build",
    "display_name",
    "features",
    "pool_fingerprint",
    "seed_digest",
    "seed_for",
    "varying_betas",
]
