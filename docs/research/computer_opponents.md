# Computer opponents: strategy engine research (Phase 8 CP7.0)

**Research only (2 Dec 2026).** Offline, reproducible, no competition database, no provider request. Script: [`tools/research/cp7_0/opponents.py`](../../tools/research/cp7_0/opponents.py); results: [`cp7_0/results.json`](cp7_0/results.json); validation tests: `tests/test_research_cp7_0.py`. Design: [`../architecture/phase8_cp7_design.md`](../architecture/phase8_cp7_design.md).

**Name mapping (owner, 2 Dec 2026).** The research uses the original working names and keys. The approved South African display names replace them, with **unchanged strategies, in the same order**. The simulation was not re-run, because display names do not affect strategies or seeds.

| Production key | Research name (key) | Approved name |
|---|---|---|
| `opp01` | Captain Cautious (`captain_cautious`) | Stoep Sitter Sam |
| `opp02` | The Guardian (`guardian`) | Tannie Two-Nil |
| `opp03` | The Banker (`banker`) | Rooibos Ronnie |
| `opp04` | Safe Hands (`safe_hands`) | Vetkoek Vincent |
| `opp05` | The Professor (`professor`) | Kasi Codebook |
| `opp06` | The Mathematician (`mathematician`) | Rusk & Research |
| `opp07` | The Statistician (`statistician`) | Biltong Breakdown |
| `opp08` | The Tactician (`tactician`) | Chakalaka Charts |
| `opp09` | The Maverick (`maverick`) | Gatvol Gary |
| `opp10` | The Underdog (`underdog`) | Spreadsheet Sbu |
| `opp11` | The Contrarian (`contrarian`) | Kwaito Kickoff |
| `opp12` | The Dark Horse (`dark_horse`) | Lekker Longshot |
| `opp13` | Goal Machine (`goal_machine`) | Krugerrand Kenny |
| `opp14` | The Wall (`the_wall`) | Spaza Spreads |
| `opp15` | Double Trouble (`double_trouble`) | Pap & Points |
| `opp16` | The Diplomat (`diplomat`) | Stokvel Steve |
| `opp17` | The Wizard (`wizard`) | Howzit Hendrik |
| `opp18` | The Explorer (`explorer`) | Sho't Left Sindi |
| `opp19` | The Avenger (`avenger`) | Now-Now Nandi |
| `opp20` | The Magician (`magician`) | Vuvuzela Vibes |

Production uses the stable opponent keys shown; see design §3.

**Prototype note (2 Dec 2026).**
- With no model probability, `features()` gives the `model` feature the market value.
- That branch was never exercised: all 413 pool outcomes have model probabilities, so no result here depends on it.
- The refined design (§2.3) specifies neutral constants instead, so a market value is never used as a model estimate.

## 1. Question

Can **one shared, bounded, weighted-random engine** give 20 computer opponents:
- portfolios that are always valid under the A3 rules;
- behaviour that is clearly distinguishable between opponents;
- results that arise only from their selections and the football outcomes?

The aim is not to optimise opponents or to shape any leaderboard.

## 2. What data exists (checked, not assumed)

| Source | Holds | Use here |
|---|---|---|
| `docs/research/weekly_challenge_risk/pool_weekend.json` | One **real** weekend pool captured on 17 Nov 2026 22:00 UTC: consensus odds, vig-free market probabilities, bookmaker groups, Goal Model probabilities, and market-implied and model goal rates for 60 fixtures in 6 leagues | **Selection behaviour** (all measures that do not need results) |
| Historical bookmaker odds | Never backfilled (CP3B-0 feasibility memo) | None: no historical replay is possible |
| Odds-trial captures (EPL, PSL, two weeks) | Too few multi-league weeks | Not used |
| Phase 6A proxy odds | Model-derived, not observed | Not used: they must not be presented as bookmaker odds |

**Conclusion:**
- A genuine historical replay is **not feasible**.
- Selection behaviour is measured on the one real pool.
- Results use **explicitly simulated outcomes** on that pool.
- Nothing simulated is presented as observed, and nothing is written to any competition table.

## 3. Method

- **Production code throughout:**
  - every outcome is built with `make_outcome` and assessed with the production A3 configuration `a3-432-v1`;
  - every portfolio is validated with `validate_portfolio`;
  - payouts use `settle_entry` and `outcome_wins`;
  - weekly points use `score_round`, and championships use `aggregate_championship` (points-150-75-v2).
- **The pool:** 413 eligible outcomes, all with a Goal Model probability:
  - Foundation (A): 67;
  - Balanced (B): 182;
  - Challenger (C): 164.
- **The engine:**
  - It fills the slots bucket by bucket (A, then B, then C).
  - For each slot it draws from the outcomes that keep the portfolio completable, which is the production `selection_blocks` rule.
  - Draw probability is proportional to `exp(Σ βₖ·fₖ)` over a few bounded features, with fixed weights per opponent (design §2).
  - A fast version of the completability rule matched the production `selection_blocks` on all 540 checked steps, with 0 mismatches.
- **Selection study:** 20 opponents × 500 seeded rounds on the real pool.
- **Results study:**
  - 1,000 simulated weeks, which make 100 ten-round championships, as bot-only competitive rounds of 20.
  - Each week, a 90-minute score for every fixture is drawn from independent Poisson goals under two scenarios:
    - **market truth**: the market-implied goal rates (what the vig-free market believes);
    - **model truth**: the Goal Model rates (the case where the model is right).
  - Both scenarios settle the same portfolios (common random numbers).
- **Seeds:** master `20261202`. Every draw is seeded from SHA-256 of (round, opponent key, strategy version).

## 4. Results: selection behaviour (real pool, 500 rounds each)

**Validity and distinctiveness:**
- 10,000 of 10,000 portfolios were valid. No retries were needed and none failed.
- Each opponent produced 500 distinct portfolios in 500 rounds.
- No two opponents ever chose an identical portfolio in the same round (95,000 opponent-pair rounds).
- Mean Jaccard overlap between two opponents' nine picks was **0.019** (median 0).
  - The most similar pair was The Professor and The Mathematician at 0.051, as expected, since EV and edge are related.
- On average, the most widely shared outcome in a round appears in 4.3 of the 20 portfolios.

| Opponent | Avg market p (A / B / C) | Model edge (pp) | Model EV | Leagues | Markets | Most chosen |
|---|---|---|---|---|---|---|
| Captain Cautious | .708 / .535 / .323 | −3.2 | −9.2% | 4.9 | 2.9 | Home 25% |
| The Guardian | .684 / .521 / .304 | −2.8 | −8.7% | 5.0 | 2.9 | Over 25% |
| The Banker | .704 / .520 / .276 | −4.4 | −10.5% | 5.0 | 2.4 | Home 49%, Away 19% |
| Safe Hands | .669 / .519 / .336 | −1.5 | −7.1% | 5.0 | 2.6 | Over 35%, BTTS Yes 26% |
| The Professor | .647 / .487 / .215 | +3.1 | **+6.2%** | 4.8 | 3.0 | Over 34% |
| The Mathematician | .637 / .489 / .250 | **+4.5** | +7.6% | 4.7 | 3.0 | Over 35% |
| The Statistician | .682 / .529 / .309 | −0.7 | −4.2% | 4.9 | 2.9 | Over 29% |
| The Tactician | .663 / .507 / .264 | +1.5 | +1.5% | 4.8 | 2.9 | Over 32% |
| The Maverick | .643 / .460 / .211 | −1.4 | −3.9% | 5.0 | 2.9 | Over 22% |
| The Underdog | .664 / .473 / .223 | −4.1 | −9.0% | 5.0 | 2.4 | Home 42%, Away 23%, Draw 11% |
| The Contrarian | .657 / .489 / .213 | +0.2 | +1.7% | 5.0 | 2.9 | Over 26% |
| The Dark Horse | .652 / .479 / .234 | −1.7 | −5.1% | 5.0 | 2.9 | Over 23% |
| Goal Machine | .664 / .516 / .268 | −1.2 | −5.1% | 4.9 | 2.7 | **Over 57%** |
| The Wall | .666 / .485 / .300 | −2.4 | −7.4% | 4.9 | 2.8 | **Under 33%** |
| Double Trouble | .653 / .499 / .298 | −1.1 | −6.4% | 5.0 | 2.6 | **BTTS 68%** |
| The Diplomat | .667 / .500 / .236 | −2.7 | −8.9% | 5.0 | 2.9 | Over 24%, **Draw 19%** |
| The Wizard | .665 / .501 / .261 | −2.5 | −7.5% | 5.0 | 2.9 | Home 22% |
| The Explorer | .666 / .501 / .269 | −2.4 | −7.4% | **6.0** | 2.9 | Over 23% |
| The Avenger | .667 / .498 / .274 | −2.4 | −7.6% | 5.0 | **3.0** | Over 21% |
| The Magician | .666 / .497 / .272 | −2.4 | −7.3% | 5.0 | 2.7 | Over 24% |

**Readings:**
- **Families separate as intended:**
  - Conservatives choose the highest probabilities in every bucket, Risk Takers the lowest.
  - Only the Analysts average positive model edge and EV.
  - Specialists tilt strongly towards their markets.
  - The Explorer reaches all 6 leagues and the Avenger all 3 markets in every portfolio.
- **Soft preferences meet structural limits:**
  - Draws exist only in the Challenger bucket (2 slots), so The Diplomat's ceiling is 2 of 9 picks (22%); it reaches 19%.
  - Unders are scarce in this pool, so The Wall reaches only 33%.
  - All portfolios remained valid.
- **The Wizard, the Explorer, the Avenger and the Magician average** out to similar overall statistics. They differ per round (and in leagues and markets), which is the design.

## 5. Results: simulated outcomes (1,000 weeks, 100 championships)

The figures below are **simulated** and depend on which truth scenario applies. They are not a forecast.

**Overall pattern:**
- Every strategy has a **median weekly return of 0 credits**.
- Weekly recovery (at least 100 credits back) is about **28–43% under market truth** and about **24–38% under model truth** (results.json: 27.7–43.2% and 23.7–37.5%). These are simulated frequencies, not observed historical performance.
- Outcomes are highly variable, with a weekly standard deviation of 110–540 credits.
- Under market truth, every strategy's mean return is 70–99 credits, consistent with the bookmaker margin. **No strategy dominates.**
- Under market truth, 19 of the 20 strategies finished somewhere between 1st and 20th across the 100 championships; Captain Cautious's range was 1st to 19th.

| Opponent | Market truth: recovery / mean / titles | Model truth: recovery / mean / titles |
|---|---|---|
| Captain Cautious | 43% / 82 / 13 | 37% / 71 / 5 |
| The Guardian | 40% / 80 / 12 | 35% / 71 / 11 |
| The Banker | 38% / 77 / 5 | 30% / 70 / 1 |
| Safe Hands | 41% / 84 / 3 | 36% / 70 / 7 |
| The Professor | 32% / 84 / 3 | 34% / **110** / 9 |
| The Mathematician | 31% / 78 / 4 | 37% / **124** / 12 |
| The Statistician | 39% / 80 / 5 | 38% / 85 / 7 |
| The Tactician | 39% / 85 / 7 | 35% / 86 / 7 |
| The Maverick | 28% / 83 / 1 | 29% / 81 / 5 |
| The Underdog | 35% / 81 / 6 | 24% / 59 / 2 |
| The Contrarian | 33% / 93 / 4 | 30% / 101 / 6 |
| The Dark Horse | 32% / 76 / 1 | 29% / 78 / 5 |
| Goal Machine | 34% / 70 / 4 | 34% / 80 / 5 |
| The Wall | 37% / 82 / 6 | 29% / 72 / 2 |
| Double Trouble | 34% / 74 / 2 | 30% / 77 / 4 |
| The Diplomat | 33% / 80 / 6 | 28% / 73 / 0 |
| The Wizard | 33% / 87 / 5 | 29% / 79 / 2 |
| The Explorer | 36% / 88 / 6 | 31% / 72 / 4 |
| The Avenger | 37% / 99 / 7 | 32% / 78 / 5 |
| The Magician | 31% / 72 / 2 | 32% / 81 / 5 |

Titles include shared titles; figures are rounded. Mean is the weekly gross in credits from 100 staked.

**Readings:**
- **The educational point shows clearly:**
  - Conservatives recover most often but return less on average under market truth.
  - Under model truth, the Analysts' positive model edge turns into mean returns above 100 (The Mathematician 124, The Professor 110).
  - So **which benchmark wins depends on whether the model or the market is right**. That is exactly the comparison participants can learn from.
- **Rankings are noisy:**
  - championship points have a standard deviation of about 170–210;
  - a 100-championship sample cannot rank the strategies reliably;
  - title counts differ mostly by chance.
  - Results "arise naturally": nothing in the engine sees outcomes.

## 6. Limitations

- **One real pool:**
  - Every round reuses the same 60 fixtures, so overlap and distributions describe that pool.
  - Real weeks differ in fixtures, leagues and market structure; draws and unders are scarce in this pool.
- **Simulated outcomes:**
  - Independent Poisson goals with each scenario's rates.
  - No team-strength drift, no correlation between fixtures, and no fair, adverse or favourable pricing sweep beyond the two truth scenarios.
  - The CP3B-0 study remains the reference for pricing sensitivity.
- **Bot-only fields:** there are no human entries, so this does not predict how humans will rank against the opponents.
- **Small championship samples:** 100 championships, so title counts are indicative only.
- **Unavailable measures** (stated rather than estimated):
  - behaviour across different weekly pools;
  - interaction with late editions (odds moving during the window);
  - human-relative standings.

## 7. Conclusions for the design

1. One engine with a small, bounded preference table per opponent is sufficient. Twenty separate algorithms are not needed.
2. Validity holds by construction, because each slot is drawn only from completable outcomes. There are no retries and no failures on an eligible pool.
3. Opponents are clearly distinguishable in selection behaviour, while their results stay within the same broad, high-variance range.
4. Reproducible seeds per (round, opponent, strategy version) make every portfolio auditable and repeatable.
