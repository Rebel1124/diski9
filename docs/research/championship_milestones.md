# Championship Milestones — threshold calibration (Phase 8 CP5.0)

> **Research only, simulated and theoretical.** There is no real participant history, so
> nothing here is an observed attainment rate. Championship points measure recovery and
> ranking within a field; they are not a measure of profitability, and nothing here
> suggests a positive expectation is achievable. Virtual credits only.

- **Script:** `tools/research/cp5_0/milestones.py`
- **Results:** `docs/research/cp5_0/results.json`
- **Tests:** `tests/test_research_cp5_0.py`
- **Approved:** owner, 1 Dec 2026.
- **Seed:** 20261201. A full run takes about a minute on 4 cores.

## 1. Question

What share of participants would reach each candidate cumulative-points threshold in a
ten-round championship under the production rules? How does that change with field size,
participation, pricing, performance variation and dependence?

**Candidates:** 75, 100, 150, 200, 250, 300, 400, 500, 600, 750, 1,000, 1,250.

## 2. Method

- **Reused code:**
  - **CP3B-0:** `diversification.py` supplies the A3 bands and their validation, the reference odds, payout rounding (D-15, integer cents), the 512-state gross returns, exact state probabilities and the Gaussian copula.
  - **Production scoring:** `challenge.scoring`. `classify_round` applies the five-entry minimum. `score_round` and `aggregate_championship` (`points-150-75-v2`) apply competition ranking, full points for ties and no points without recovery.
- **Weekly entry:** the production structure, 40/30/20 credits on the 4/3/2 buckets plus a 10-credit nine-fold (CP3B-0 strategy B). Each entry's gross return comes from the actual rounded payouts of the portfolio it entered, never from an assigned rank.
- **Performance variation:**
  - Each participant has a fixed style: one of 21 levels, from the bottom (riskier selections) to the top (safer selections) of each A3 band.
  - Each week they enter one of 40 valid A3 portfolios jittered around that style.
  - Weekly recovery probability ranges from about 21% to 37% across styles (5% margin). Over the whole library:

    | Pricing | Mean | 10th percentile | 90th percentile |
    |---|---|---|---|
    | 5% margin | 28.6% | 20.6% | 39.0% |
    | Fair | 31.5% | 22.0% | 45.2% |
    | Hypothetical 5% edge | 36.3% | 23.2% | 56.2% |

  - These styles are an assumption about behaviour, not observed behaviour.
- **Pricing (CP3B-0 terminology, §2.1):** reference odds (1 − d) / q, with the true probability equal to the estimate q. Three levels:
  - `margin_5`: d = 5%, a per-selection expected pricing disadvantage (expected value −5% per selection). The realistic case.
  - `fair`: d = 0, zero expected value per selection.
  - `edge_5`: d = −5%, a hypothetical genuine positive expected value of +5% per selection. This is a sensitivity only; participants cannot be assumed to achieve it.
### 2.1 Pricing terminology (consistent with CP3B-0)

| Term | Meaning here |
|---|---|
| **Per-selection expected pricing disadvantage (d)** | The illustrative uniform reduction applied to fair odds: odds (1 − d) / q, so each selection's expected value is −d per credit. The parameter the research varies. |
| **Bookmaker overround** | The amount by which a market's implied probabilities sum to more than 100%. **Not modelled.** d is not an observed overround, although both make expected values negative. |
| **Genuine positive expected value** | True probabilities and odds such that the expected return exceeds the stake (d < 0 here). Shown only as a hypothetical sensitivity; nothing suggests it is reliably achievable. |
| **Probability edge** | A participant's probability estimate being better than the market's. Not modelled separately: true probabilities equal the estimates. A perceived edge is not a genuine one (CP3B-0). |

- **Dependence:**
  - Primary: independent outcomes.
  - Sensitivity 1: latent correlation 0.10 within an entry (as in CP3B-0).
  - Sensitivity 2: the same, plus a factor of 0.05 shared by every entry in a round, a proxy for participants drawing on the same fixtures.
  - Sensitivities were run at the 5% margin.
- **Participation:**
  - Full: everyone enters every round.
  - Mixed: a third each enter each round with probability 1.0, 0.7 or 0.4, i.e. 10, 7 and 4 rounds in expectation.
- **Round eligibility (production):**
  - An *attempted* round is every simulated round. It is *competitive* (valid) only with at least five valid entries (`classify_round`); otherwise it is a practice round, awarding nothing and not counting.
  - Rounds continue until ten competitive rounds have been played; at 30 attempted rounds a championship stops as incomplete (§2.2).
  - A participant's *rounds played* are the competitive rounds they entered. Entries in practice rounds are never counted. In the mixed population the 1.0 / 0.7 / 0.4 probabilities apply to each attempted round, so rounds played vary (e.g. about 10.0, 7.0 and 4.0 at 10 entrants or more, where practice rounds are rare).

### 2.2 Incomplete championships

- **Where they occur:** only at **5 entrants with mixed participation** (about 94% incomplete, §4.6). Every other configuration completed all ten competitive rounds; none at 10 entrants or more stopped early.
- **Treatment:** an incomplete championship is **included** in the reported rates, with each participant's points from the competitive rounds played so far, as a participant would see them. It is not dropped.
- **Why not condition on completion:** conditioning would keep only the 6% of five-entrant championships in which all five happened to enter often enough. That sample over-represents high participation, so it would overstate attainment.
- **Consequence:** the five-entrant mixed figures describe a stalled championship, not a ten-round one. They are **excluded from calibration**; the recommendation rests on 10–100 entrants, where incompleteness does not arise.
- **Scale:** about 24,000 participant-championships per configuration, 50 configurations.
- **Not modelled:**
  - void selections and refunds;
  - entry withdrawals;
  - behaviour changing with standings;
  - real fixture availability;
  - correlation between participants beyond the proxy factor.

## 3. Cross-checks (43 of 43 pass)

- **Recovery rate:** the simulated weekly recovery rate matches the exact 512-state probability within 3 standard errors in every independent, full-participation configuration. For example, at 5 entrants and a 5% margin: exact 28.62%, simulated 28.72%.
- **Small fields:** with 10 or fewer entrants every recovery is a top-ten finish (at least 90 points), with zero violations.
- **Scoring bounds:** 75 × recoveries ≤ points ≤ 150 × rounds played, and no recovery means no points.
- **Tests:** 13 research tests, including:
  - an independent 512-state enumeration of the exact recovery probability;
  - the five-entry production minimum;
  - production tie handling;
  - reproducibility;
  - inclusive thresholds;
  - the reference portfolio reproducing CP3B-0's 15.6609%.

## 3.1 Reconciling CP3B-0's 15.66% with CP5.0's average of about 29%

The two figures answer different questions; neither contradicts the other.

- **CP3B-0's 15.6609%** is one portfolio, the owner's illustrative one: (0.85, 0.80, 0.75, 0.65 | 0.55, 0.50, 0.45 | 0.25, 0.15), at d = 5%.
- **The recovery threshold is a cliff.** Recovery needs gross ≥ 100.00, not just any payout. At d = 5% the buckets of that portfolio pay:

  | Bucket | Probability it wins | Payout if it wins (credits) |
  |---|---|---|
  | Foundation (40) | 33.2% | **98.28**, just under 100 |
  | Balanced (30) | 12.4% | 207.85 |
  | Challenger (20) | 3.75% | 481.33 |

  A Foundation-only win, the most likely way to be paid, returns 98.28 and misses recovery by 1.72 credits. Recovery therefore needs Balanced or Challenger to win: 15.66%. Any payout happens 43.62% of the time. At fair odds Foundation pays 120.66, so recovery equals any payout (43.62%).
- **Composition decides which side of the cliff a portfolio sits on.** Foundation alone recovers when 40 × 0.95⁴ / (product of its four probabilities) ≥ 100, i.e. when that product is ≤ 0.3258:

  | CP3B-0 portfolio (d = 5%) | Foundation payout | Recovery |
  |---|---|---|
  | illustrative | 98.28 | 15.7% |
  | midpoint (0.75⁴ = 0.316) | 102.97 | 43.9% |
  | high_edge (0.90⁴ = 0.656) | 49.66 | 32.6% |
  | low_edge (0.60⁴ = 0.130) | 251.39 | 19.4% |

- **CP5.0 averages over many portfolios** across the A3 bands. Some have Foundation payouts above 100 and others below, which gives a mean of 28.6% (10th to 90th percentile 20.6–39.0%). The illustrative portfolio sits in the low tail, which makes it a useful conservative reference (§4.6a).

## 4. Findings

### 4.1 Field size and the 75-point floor

On average about 0.29 × N participants recover each round. Among recoveries, the share that scores exactly 75 is:

| Field | Share at exactly 75 |
|---|---|
| 5 or 10 | 0% |
| 25 | 1.5% |
| 50 | 31% |
| 100 | 65% |

A large field does not mean most recoveries score 75: even at 50 entrants, most recoveries are still top-ten finishes. Because more recoveries compete for the ten top places as fields grow, the median falls steadily (full participation, 5% margin):

| Field | 5 | 10 | 25 | 50 | 100 |
|---|---|---|---|---|---|
| Median points | 420 | 395 | 345 | 285 | 240 |

### 4.2 Distribution (5% margin, independent)

| Field | Participation | Mean | 10th pct | 25th | Median | 75th | 90th | 99th | Zero points |
|---|---|---|---|---|---|---|---|---|---|
| 10 | full | 386 | 135 | 260 | 395 | 530 | 665 | 875 | 4.1% |
| 10 | mixed | 290 | 0 | 135 | 275 | 420 | 570 | 845 | 14.1% |
| 25 | full | 345 | 120 | 225 | 345 | 465 | 585 | 800 | 3.9% |
| 25 | mixed | 259 | 0 | 120 | 245 | 380 | 515 | 755 | 14.7% |
| 100 | full | 254 | 75 | 150 | 240 | 340 | 440 | 610 | 4.2% |
| 100 | mixed | 191 | 0 | 75 | 170 | 275 | 385 | 585 | 14.8% |

### 4.3 Share reaching each threshold (5% margin, independent)

| Threshold | Field 10, full | Field 10, mixed | Field 25, full | Field 25, mixed | Field 100, full | Field 100, mixed |
|---|---|---|---|---|---|---|
| 75 | 95.9% | 85.9% | 96.1% | 85.3% | 95.8% | 85.2% |
| 100 | 95.9% | 85.9% | 95.3% | 85.0% | 85.9% | 70.1% |
| **150** | **86.6%** | **72.0%** | **83.7%** | **64.8%** | **82.1%** | **60.3%** |
| 200 | 81.0% | 60.7% | 80.7% | 59.6% | 63.3% | 43.2% |
| 250 | 78.8% | 59.7% | 67.3% | 49.9% | 48.3% | 31.1% |
| **300** | **60.2%** | **41.0%** | **57.1%** | **35.7%** | **38.1%** | **22.4%** |
| 400 | 47.7% | 31.8% | 35.1% | 21.1% | 14.9% | 9.0% |
| **500** | **30.9%** | **17.3%** | **19.6%** | **12.0%** | **4.9%** | **2.9%** |
| 600 | 14.3% | 7.4% | 9.1% | 5.4% | 1.2% | 0.9% |
| **750** | **4.5%** | **2.3%** | **1.9%** | **1.1%** | **0.1%** | **0.1%** |
| 1,000 | 0.2% | 0.1% | 0.0% | 0.0% | 0.0% | 0.0% |
| 1,250 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

All 50 configurations are in `results.json`.

### 4.4 Participation

In the mixed population at 25 entrants (5% margin):

| Expected rounds | Median | Reaching 150 | Reaching 300 | Reaching 500 |
|---|---|---|---|---|
| 10 | 365 | 85% | 59% | 24% |
| 7 | 250 | 67% | 35% | 9% |
| 4 | 125 | 40% | 11% | 1% |

Fixed cumulative thresholds inevitably favour regular participation. At 150, roughly two recoveries, a 4-round participant still has a realistic chance (34–48% across field sizes); above 300 it becomes small.

### 4.5 Pricing and dependence sensitivity

- **Pricing:**
  - Fair pricing adds about 2–7 percentage points to mid-range reach compared with a 5% margin.
  - The hypothetical 5% edge adds about 5–18 points. For example, at 25 entrants (full) reaching 500 rises from 19.6% (margin) to 24.3% (fair) and 33.9% (edge).
  - The ordering of thresholds never changes.
- **Dependence:**
  - Within-entry correlation of 0.10 raises mid-range reach by about 2–6 points; the shared round factor adds about 1–3 more.
  - The conclusions are unchanged.

### 4.6 Round eligibility (operational observation, outside milestone scope)

- **5 entrants, partial participation:** a round is competitive only when all five enter. About 94% of championships do not reach ten competitive rounds within 30 rounds, so this configuration cannot calibrate thresholds.
- **10 entrants, mixed:** about 0.6% of rounds fell below five entries and were practice rounds.
- **Implication:** a very small Beta field with partial participation would stall championships altogether. That is a property of the existing rules, not of milestones, but worth knowing before the practice week and invited Beta.
- **Recorded** (owner, 1 Dec 2026) as a Phase 6 F5 operational consideration in `docs/product/future_enhancements.md`. The provisional preference is a larger invited Beta of about 10–15 participants, not a change to the five-entry rule. It is not a fixed Beta acceptance requirement, and no eligibility, scoring or lifecycle rule changes.

### 4.6a Conservative reference: the CP3B-0 representative portfolio

Every participant enters the illustrative portfolio every week at d = 5% (weekly recovery 15.66%). This is a deliberately pessimistic bound, not a forecast.

| Field, participation | Median | Zero points | ≥ 150 | ≥ 300 | ≥ 500 | ≥ 750 |
|---|---|---|---|---|---|---|
| 10, full | 150 | 18.5% | 69.0% | 31.6% | 6.0% | 0.25% |
| 10, mixed | 150 | 32.8% | 57.4% | 21.6% | 2.8% | 0.19% |
| 25, full | 150 | 18.3% | 60.0% | 23.9% | 5.4% | 0.17% |
| 25, mixed | 135 | 33.4% | 47.6% | 14.9% | 2.3% | 0.08% |
| 100, full | 150 | 18.1% | 51.9% | 17.9% | 1.5% | 0.02% |
| 100, mixed | 115 | 34.0% | 35.7% | 10.9% | 1.2% | 0.03% |

Even in this pessimistic case, 150 is reached by about a third to two-thirds of participants. The ordering of the four milestones is unchanged, and 750 stays exceptional.

### 4.7 Thresholds calibrated on a small Beta field, applied to a larger one

| Threshold | Change from field 10 to field 100 (full, 5% margin) |
|---|---|
| 150 | 87% → 82% |
| 300 | 60% → 38% |
| 500 | 31% → 5% |
| 750 | 4.5% → 0.1% |

- 150 is almost insensitive to field size.
- Upper thresholds set in a small Beta become several times rarer at launch scale.
- Versioned thresholds allow a later recalibration without rewriting history.

## 5. Recommendation

> **History of the decision.** The research recommendation below (four milestones: 150 / 300 / 500 / 750) was first approved with the names Selection Sorcerer, Matchday Magician, Wonder Wizard and Master Mystic. The same day it was superseded twice: first by three milestones at 200 / 400 / 600 (§5.1), then by the **final owner decision in §5.2** (150 / 300 / 500, same names). All earlier versions are kept for the record.


**Four milestones: 150 / 300 / 500 / 750 points.** Reach under full / mixed participation, 5% margin, for fields of 10 → 100:

| Milestone | Points | Reach, field 10 → 100 | Character |
|---|---|---|---|
| First | **150** | 87–82% / 72–60% | About two recoveries. Accessible and meaningful, nearly independent of field size, and realistic for a 4-round participant. |
| Second | **300** | 60–38% / 41–22% | Regular recoveries across the championship. |
| Third | **500** | 31–5% / 17–3% | Challenging: sustained recoveries with top-ten finishes. |
| Fourth | **750** | 4.5–0.1% / 2.3–0.1% | Exceptional; rare even in small fields. |

**Credible alternatives:**
- **Three milestones: 150 / 400 / 750.** The middle step is about 48% → 15% (full) and 32% → 9% (mixed). Simpler, with a larger gap between steps.
- **A higher first step: 200 / 400 / 600 (/ 750).** 200 reaches about 81% → 63% (full) and 61% → 43% (mixed). It feels more earned, but lowers 4-round participants' chance from 48–34% to 32–18% across field sizes, and is more field-sensitive.

**Not recommended:**
- **1,000 and 1,250:** about 2% or less at best (5 entrants with the hypothetical edge), and essentially unreachable in realistic fields.
- **75 and 100:** a single recovery, reached by about 86–96%. Too easy to mean anything, and at 10 or fewer entrants 100 is identical to 75 because every recovery scores at least 90.

### 5.1 Interim owner decision (1 Dec 2026): 200 / 400 / 600 (superseded by §5.2)

| Milestone | Points (inclusive) | Name |
|---|---|---|
| I | 200 | Terrace Thinker |
| II | 400 | Stadium Strategist |
| III | 600 | Touchline Tactician |

**Owner rationale:**
- Three milestones are easier to understand and communicate.
- Equally spaced thresholds are easy to remember.
- The football-themed names fit Diski 9's identity.
- The progression runs from accessible to challenging to exceptional.
- Three markers give a cleaner track, particularly on mobile.

**What the existing simulations show for these thresholds.** 200, 400 and 600 were already candidates in the CP5.0 runs, so no new simulation was needed. Figures are simulated, not observed.

Independent outcomes; full / mixed participation:

| Field | Pricing | ≥ 200 | ≥ 400 | ≥ 600 |
|---|---|---|---|---|
| 10 | 5% disadvantage | 81.0% / 60.7% | 47.7% / 31.8% | 14.3% / 7.4% |
| 10 | fair | 85.3% / 64.8% | 53.8% / 36.2% | 20.0% / 10.1% |
| 25 | 5% disadvantage | 80.7% / 59.6% | 35.1% / 21.1% | 9.1% / 5.4% |
| 25 | fair | 84.3% / 63.8% | 41.7% / 25.2% | 12.1% / 7.6% |
| 50 | 5% disadvantage | 71.8% / 54.2% | 24.4% / 15.4% | 3.5% / 2.6% |
| 100 | 5% disadvantage | 63.3% / 43.2% | 14.9% / 9.0% | 1.2% / 0.9% |
| 100 | fair | 69.6% / 47.6% | 19.6% / 11.1% | 1.8% / 1.2% |

The hypothetical genuine +5% expected value raises reach by about 5–17 percentage points; moderate dependence by about 2–7.

By participation (mixed population, 5% disadvantage), reaching 200 / 400 / 600:

| Field | About 10 rounds | About 7 rounds | About 4 rounds |
|---|---|---|---|
| 10 | 81.7 / 53.0 / 15.2% | 61.4 / 27.4 / 4.1% | 31.9 / 7.9 / 0.4% |
| 25 | 81.8 / 39.0 / 11.7% | 61.7 / 18.1 / 3.5% | 32.4 / 4.0 / 0.2% |
| 100 | 66.8 / 18.9 / 2.2% | 44.4 / 6.8 / 0.4% | 17.7 / 0.9 / 0.0% |

Conservative reference (the CP3B-0 representative portfolio every week, 5% disadvantage), full / mixed:

| Field | ≥ 200 | ≥ 400 | ≥ 600 |
|---|---|---|---|
| 10 | 47.8% / 31.3% | 19.6% / 11.1% | 2.0% / 1.2% |
| 25 | 48.3% / 30.6% | 15.3% / 9.2% | 1.2% / 0.6% |
| 100 | 42.2% / 29.9% | 5.6% / 3.5% | 0.3% / 0.3% |

**Reading:**
- **200 is accessible but earned.** About 60–81% at 10–25 entrants, falling to 43–63% at 100. Compared with 150 it is somewhat harder for occasional participants (about 32% for 4-round participants at 10–25 entrants, 18% at 100).
- **400 is challenging.** About 32–48% in small fields and 9–15% at 100.
- **600 is exceptional.** About 7–14% in small fields and about 1% at 100.
- **Field size:** the higher milestones become markedly harder as the field grows. The owner acknowledges this, and prospective recalibration after Beta is anticipated through the versioned definition (§6).
- **Unchanged:** competition eligibility, scoring and championship lifecycle rules.

### 5.2 Final owner decision (1 Dec 2026): 150 / 300 / 500

| Milestone | Points (inclusive) | Name |
|---|---|---|
| I | 150 | Terrace Thinker |
| II | 300 | Stadium Strategist |
| III | 500 | Touchline Tactician |

Below 150 points participants carry the default display title **Armchair Analyst**: a starting title, not a milestone or achievement.

**Owner rationale:** more attainable, particularly for occasional participants and those joining midway through a championship. The names are unchanged from §5.1, and the reasons for three football-themed milestones still apply. All three thresholds were CP5.0 candidates, so no new simulation was needed. Figures are simulated, not observed.

Independent outcomes; full / mixed participation:

| Field | Pricing | ≥ 150 | ≥ 300 | ≥ 500 |
|---|---|---|---|---|
| 10 | 5% disadvantage | 86.6% / 72.0% | 60.2% / 41.0% | 30.9% / 17.3% |
| 10 | fair | 89.5% / 74.6% | 66.8% / 45.5% | 37.8% / 21.6% |
| 25 | 5% disadvantage | 83.7% / 64.8% | 57.1% / 35.7% | 19.6% / 12.0% |
| 25 | fair | 87.1% / 68.5% | 63.4% / 40.5% | 24.3% / 15.4% |
| 50 | 5% disadvantage | 82.6% / 62.0% | 46.9% / 31.1% | 10.3% / 7.0% |
| 100 | 5% disadvantage | 82.1% / 60.3% | 38.1% / 22.4% | 4.9% / 2.9% |
| 100 | fair | 85.8% / 64.5% | 44.6% / 25.7% | 7.0% / 4.0% |

By participation (mixed population, 5% disadvantage), reaching 150 / 300 / 500:

| Field | About 10 rounds | About 7 rounds | About 4 rounds |
|---|---|---|---|
| 10 | 88.7 / 63.2 / 32.4% | 74.2 / 38.1 / 12.4% | 47.6 / 14.2 / 2.2% |
| 25 | 85.0 / 58.5 / 24.3% | 67.2 / 34.6 / 9.0% | 39.7 / 11.1 / 1.3% |
| 100 | 82.8 / 41.5 / 6.9% | 63.6 / 20.4 / 1.7% | 33.9 / 4.7 / 0.1% |

Conservative reference (the CP3B-0 representative portfolio every week, 5% disadvantage), full / mixed:

| Field | ≥ 150 | ≥ 300 | ≥ 500 |
|---|---|---|---|
| 10 | 69.0% / 57.4% | 31.6% / 21.6% | 5.9% / 2.8% |
| 25 | 60.0% / 47.5% | 23.9% / 14.9% | 5.4% / 2.3% |
| 100 | 51.9% / 35.7% | 17.9% / 10.9% | 1.5% / 1.2% |

**Reading:**
- **150 is accessible.** It is nearly independent of field size (about 82–87% with full participation) and realistic for 4-round participants (34–48%).
- **300 is challenging.** About 57–60% in small fields and 38% at 100 with full participation.
- **500 is exceptional,** especially in larger fields: about 20–31% at 10–25 entrants and 5% at 100.
- **Compared with 200 / 400 / 600,** every step is more attainable, notably for occasional and midway participants: at 25 entrants, 4-round participants reach 40% / 11% / 1.3% instead of 32% / 4% / 0.2%.
- **Field size:** the higher milestones still become harder as the field grows; prospective recalibration after Beta is anticipated (§6).

**Acceptance:** CP5.0 accepted by the owner, 1 Dec 2026, including the clarifications in §2.1, §2.2, §3.1 and §4.6a and the F5 note.

## 6. Threshold versioning (accepted at CP5.1)

- `app.championships.start_date` is suitable: the SAST publication date of the championship's first associated round (CH-03). It is NOT NULL and set once at creation.
- It is immutable in the database: the `app_0007` guard trigger rejects any update that changes `start_date`, `display_name`, `ordinal` or `rounds_required`.
- It is already read by the championship and leaderboard services.
- **Rule:** use the milestone version whose effective date is on or before the championship's `start_date`. The versions would be a small tuple of (version, effective date, thresholds) in code. No new persistence or configuration mechanism is needed.

## 7. Limitations

- **Simulated, not observed.** Real participants may choose portfolios differently from the assumed styles, adapt to the standings, withdraw, or concentrate on particular weeks.
- **Static styles:** no learning and no strategic risk-taking late in a championship. Chasing points in the final rounds could fatten the upper tail slightly.
- **Simple dependence:** the cross-participant dependence is a single proxy factor. Real shared fixtures create clustered recoveries; the sensitivity changes reach by only about 1–2 points.
- **No voids:** void selections and refunds are not simulated.
- **Uncertain field sizes:** Beta and launch field sizes are assumptions; the field-size sensitivity covers 5–100.
