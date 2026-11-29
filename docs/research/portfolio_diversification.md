# CP3B-0: Diversification research — splitting nine predictions versus one nine-fold

**Phase 8 CP3B-0, research only (29 Nov 2026).** §14 is an owner-approved extension
(edge and savings combinations, record §15.49); §§1–13 are unchanged in substance.
Approved by the owner (record §15.47 of
`docs/architecture/phase8_implementation.md`, register P8-CP3B and P8-CP3B0).
Nothing here changes the competition, the A3 configuration or any production code.
Diski 9 is a free competition with **virtual credits**. Nothing in this report is
staking advice. Credits earn no interest and have no monetary value.

| Item | Location |
|---|---|
| Research script (reproducible, NumPy only) | `tools/research/cp3b0/diversification.py` |
| Structured results | `docs/research/cp3b0/results.json` |
| Charts (static SVG) | `docs/research/cp3b0/chart1…chart4*.svg`; extension `chart5_edge_and_saving.svg` |
| Historical feasibility memo | `docs/research/cp3b0/historical_feasibility.md` |
| Validation tests | `tests/test_research_cp3b0.py` (50 tests, about 1.5 s) |

**Status and use (owner, 29 Nov 2026; record §15.50).** CP3B-0 is **formally
accepted and closed**. This report is **Level 3, internal research**: it is the
complete evidence base for product decisions and future educational content, and it
is kept in full.

| Level | Purpose | What it draws from this research |
|---|---|---|
| **1. Diski 9 Training Ground** (in the app) | Fundamentals, kept simple | Only what materially helps a typical football fan: separating predictions (A against B), payout against recovery, estimate quality, perceived against genuine edge, and a concise responsible-decision message |
| **2. Future Diski 9 YouTube channel** (not authorised) | Depth for interested viewers | Diversification detail, annual Monte Carlo, alternative portfolios (C, B2, G, H), EV −5 / 0 / +5%, estimation uncertainty, dependence, exposure, savings and mixed savings, opportunity cost, football probability modelling |
| **3. Internal research** (this report, its script, results, charts and tests) | Evidence base | Everything, including assumptions, limitations and validation |

Nothing here is to be simplified or removed merely because Training Ground presents
less of it.

Reproduce the results (about 60 seconds; fixed seed 20261129):

```bash
.venv/bin/python tools/research/cp3b0/diversification.py
```

---

## 1. Executive summary

**Research question.** Does probability-based segmentation of nine football
predictions change recovery probability, return variability and cumulative outcomes
relative to a traditional nine-fold? The comparison controls for pricing
disadvantages, total exposure, probability-estimation error and outcome dependence.

**Short answer.** Yes, strongly, for **how often** credits come back and for **how
much the results swing**. Splitting the nine predictions does **not** create a
positive expected return. Recovering credits more often is not the same as finishing
the year ahead.

1. **Much more frequent returns, but a payout is not a recovery.** With the
   illustrative portfolio, the Diski 9 split (B) pays something in **43.6%** of weeks.
   The nine-fold (A) pays in **0.15%** of weeks (about 1 week in 650). Receiving
   *some* payout and getting *the full 100 credits back* are different things:

   | B, illustrative portfolio | Fair odds | 5% disadvantage |
   |---|---:|---:|
   | Weeks with **any payout** (exact probability; expected weeks of 50) | 43.62%; **21.81** | 43.62%; **21.81** |
   | Weeks with **full recovery** of the 100 credits (exact; expected of 50) | 43.62%; 21.81 | **15.66%; 7.83** |
   | Simulated mean over 100,000 years (any payout / full recovery) | 21.81 / 21.81 | 21.81 / **7.82** |

   At 5%, B receives something in about **22 weeks** of a year but fully recovers its
   allocation in only about **8**. The Foundation bucket alone pays 98.28, less than
   the 100 staked. A recovers in 0.08 weeks a year on average at every pricing level.
   Exact probabilities: any payout 0.436193; full recovery 0.156609 at 5%.
2. **Far smaller swings at the same exposure.** With fair odds both strategies have
   the same expected result (zero), but B's weekly standard deviation is 318 credits
   against A's 2,548. A's typical year ends at **0**; B's typical year ends at
   **4,499** from 5,000.
3. **No free lunch.** With fair odds, splitting only changes the *shape* of the
   results. With any pricing disadvantage, every prediction strategy loses credits on
   average. At an illustrative 5% disadvantage per pick:
   - B's typical year ends at **3,794** (simulated mean 4,134; analytical expected
     4,133).
   - Only **14.8%** of years finish above the starting 5,000.
4. **Most of B's expected-return advantage over A is a pricing effect.** Shorter
   accumulators multiply fewer pricing disadvantages together: at 5%, B loses 17.35
   credits a week on average, A loses 36.98. That gap is not diversification. With
   fair odds the gap is zero.
5. **Exposure, not structure, decides how much is at stake.** Scaling B down to a
   tenth (B2: 4/3/2/1, 90 kept) leaves every weekly probability unchanged. It shrinks
   gains, losses and swings tenfold, and in every simulated year B2 finished on the
   same side of 5,000 as B.
   - The reduced nine-fold (C) and B2 have **higher average year-end balances** and
     much smaller peak-to-trough falls than B (§5.2 defines the two loss measures).
   - B still finishes above 5,000 about twice as often as C (14.8% against 7.5% at 5%).
6. **Saving is a real alternative.** At the hypothetical 10% annual rate:
   - Saving 100 a week ends the year at **5,231.48**, and saving 5,000 upfront at
     **5,479.88**.
   - Both are above the *median* year of every prediction strategy with fair odds or
     a pricing disadvantage (EV 0 to −10% per pick). Under the hypothetical genuine
     +5% EV of §14, B's median (5,233) exceeds keeping (5,000) and weekly saving
     (5,231) but stays below the lump sum (5,480); see §14.9.
   - At 5%, B beat weekly saving in **12.1%** of simulated years.
7. **What remains uncertain.**
   - **Dependence.** If outcomes share a positive common factor (an uncalibrated
     assumption) *and* the reference odds stay fixed at independence-based prices,
     joint success becomes more likely than the prices imply, and the expected-value
     ranking of A and B reverses. This is conditional on that assumed structure. It
     does **not** show that correlated accumulators generally outperform diversified
     ones; jointly fair pricing could produce a different relationship (§8.2). B's
     frequency advantages remain.
   - **Estimation error.** It changes the nine-fold's expected result about twice as
     much as B's, in both directions.

The research supports teaching that structure changes **how often** and **how
widely** results vary. It does **not** change the expected cost of a pricing
disadvantage, and it does not guarantee recovery or profit.

---

## 2. Set-up and definitions

### 2.1 Strategies (per week)

| Code | Strategy | Accumulators (credits) | Exposed | Kept |
|---|---|---|---:|---:|
| **A** | Traditional nine-fold | nine-fold 100 | 100 | 0 |
| **B** | Diski 9 portfolio (approved A3) | Foundation 4-fold 40, Balanced 3-fold 30, Challenger 2-fold 20, nine-fold 10 | 100 | 0 |
| **C** | Reduced-exposure nine-fold | nine-fold 10 | 10 | 90 |
| **B2** | Reduced-exposure Diski 9 (research control) | 4 / 3 / 2 / 1 | 10 | 90 |
| **D** | No predictions | — | 0 | 100 |

**Equal-exposure comparisons:** A against B, and C against B2.

**Equal-budget comparison:** every strategy and the savings benchmarks below.

**Limitation (documented only):** real-world minimum transaction amounts could make
B2's 1–4 credit stakes impractical. No minimum is imposed here.

Each accumulator pays when all its picks are correct. The nine-fold pays only when
all three buckets win, so it is *nested inside* the buckets. Payouts are rounded
half-up to 0.01 per accumulator, as production does (D-15).

### 2.2 Probabilities and prices — four distinct quantities

| Quantity | Meaning in this study |
|---|---|
| **Estimated probability q** | The probability the portfolio is built on (for example 85%). Classifies the pick into an A3 bucket. |
| **Assumed true probability p** | The probability used to draw outcomes. Equal to q except in the estimation-error sensitivity. |
| **Reference odds** | (1 − d) / q, fixed once set. d is an *illustrative uniform per-selection pricing disadvantage* (0, 2%, 5%, 10%). **It is not an observed bookmaker overround.** |
| **Margin-adjusted market probability** | 1 / odds after removing the margin. With uniform d it equals q. Production computes it from real consensus odds (`odds.implied`). |

**Expected gross return.** Under independent outcomes a k-pick accumulator returns
(1 − d)^k per credit before rounding. At 5% that is:

| Accumulator | Return per credit |
|---|---:|
| Nine-fold | 0.630 |
| 4-fold | 0.815 |
| 3-fold | 0.857 |
| 2-fold | 0.903 |

**Odds floor.** At d = 10%, a 90% Foundation pick gets odds of exactly 1.00. That is
below the production minimum of 1.01, so such a pick is a stylised case only.

### 2.3 Outcome measures (one week)

1. **Any payout:** gross > 0.
2. **No payout:** gross = 0.
3. **Recovering the exposed credits:** gross ≥ exposure. Not applicable to D.
4. **Preserving the weekly budget:** kept + gross ≥ 100.
5. **Strictly positive net:** gross > exposure.

**Finding:** measures 3 and 4 are identical for every strategy, because kept credits
count at face value: 90 + gross ≥ 100 exactly when gross ≥ 10. They are reported
separately as requested, but they carry one fact, not two. D preserves its budget by
definition and never pays out.

### 2.4 The original illustrative portfolio

Foundation 85 / 80 / 75 / 65%, Balanced 55 / 50 / 45%, Challenger 25 / 15%.

- **This is a valid A3 portfolio containing one high-risk underdog (15%).** The A3
  Challenger band is 10% to under 40%. The 15% pick triggers the existing "High-risk
  underdog" notice (10% to under 20%).
- The production portfolio validator (`structured.validate_portfolio` with
  `A3_432_V1`) accepts it, and it accepts the midpoint and boundary portfolios too.

**Reproduction note:** the figures from the original research discussion are not
held in the repository. The values below were computed independently from first
principles, so they can be compared directly with that discussion.

---

## 3. Exact single-week results — illustrative portfolio

These results enumerate all **512** correct/incorrect combinations of the nine picks.

**Bucket win probabilities:**

| Accumulator | Win probability |
|---|---|
| Foundation | 33.15% |
| Balanced | 12.375% |
| Challenger | 3.75% |
| All nine | 0.1538% (1 in 650) |

**Number of correct picks:**
- Expected correct picks: 4.95.
- Most likely count: 5 (29.5%).
- Distribution, 0 to 9 correct: 0.02, 0.37, 2.72, 10.38, 22.74, 29.53, 22.51, 9.57,
  2.00, 0.15%.
- Getting 8 of 9 right pays B only through its winning buckets, and pays A nothing.

**Payouts (rounded):**

| Pricing | Foundation (40) | Balanced (30) | Challenger (20) | Nine-fold (10) | A nine-fold (100) |
|---|---:|---:|---:|---:|---:|
| Fair | 120.66 | 242.42 | 533.33 | 6,500.40 | 65,003.99 |
| 5% | **98.28** | 207.85 | 481.33 | 4,096.87 | 40,968.72 |
| 10% | 79.17 | 176.73 | 432.00 | 2,518.39 | 25,183.88 |

At 5% and 10%, **Foundation alone pays less than the 100 credits staked**: a payout
that is not a recovery.

**Weekly outcomes** (probabilities in %, credits net of the stake):

| Measure | Pricing | A | B | C | B2 | D |
|---|---|---:|---:|---:|---:|---:|
| Any payout | all | 0.15 | **43.62** | 0.15 | 43.62 | 0 |
| No payout | all | 99.85 | 56.38 | 99.85 | 56.38 | 100 |
| Recover the stake (= keep budget, = net > 0) | fair, 2% | 0.15 | 43.62 | 0.15 | 43.62 | n/a (keep: 100) |
| Recover the stake (= keep budget, = net > 0) | 5%, 10% | 0.15 | **15.66** | 0.15 | 15.66 | n/a (keep: 100) |
| Expected net, rounded | fair | 0.00 | −0.002 | 0.00 | 0.001 | 0 |
| Expected net, rounded | 2% | −16.63 | −7.32 | −1.66 | −0.73 | 0 |
| Expected net, rounded | 5% | **−36.98** | **−17.35** | −3.70 | −1.73 | 0 |
| Expected net, rounded | 10% | −61.26 | −31.81 | −6.13 | −3.18 | 0 |
| Standard deviation of net | fair | 2,548 | 318 | 255 | 31.8 | 0 |
| Standard deviation of net | 5% | 1,606 | 223 | 161 | 22.3 | 0 |
| Median net | all | −100 | −100 | −10 | −10 | 0 |
| 75th / 95th percentile net | 5% | −100 / −100 | −1.72 / 206 | −10 / −10 | −0.17 / 20.6 | 0 |
| Largest possible net | 5% | 40,869 | 4,784 | 4,087 | 478 | 0 |

**Unrounded and rounded expectations** are reported separately in `results.json`.
- The largest difference is 0.002 credits a week.
- Every difference is within the theoretical bound: half a cent times the probability
  that each accumulator pays.
- No agreement was forced.

![Chart 1](cp3b0/chart1_weekly_recovery.svg)

*Chart 1 values are tabulated above. At 5%, B pays in 44% of weeks but returns at
least the 100 staked in only 16%.*

---

## 4. Representative and sampled A3 portfolios

### 4.1 Representative portfolios

Probabilities are the same for C and B2 as for A and B (§6.3).

| Portfolio | Picks | Pricing | A: any payout | B: any payout | B: recover | A: expected net | B: expected net |
|---|---|---|---:|---:|---:|---:|---:|
| Midpoint | 75×4, 50×3, 25×2 | fair | 0.25% | 43.9% | 43.9% | 0 | 0 |
| Midpoint | 75×4, 50×3, 25×2 | 5% | 0.25% | 43.9% | 43.9% | −36.98 | −17.35 |
| Midpoint | 75×4, 50×3, 25×2 | 10% | 0.25% | 43.9% | 18.0% | −61.26 | −31.81 |
| Low edge | 60×4, 40×3, 10×2 | fair | 0.01% | 19.3% | 19.3% | 0 | 0 |
| Low edge | 60×4, 40×3, 10×2 | 5% | 0.01% | 19.3% | 19.3% | −36.98 | −17.35 |
| High edge | 90×4, 59×3, 39×2 | fair | 2.05% | 76.8% | 32.6% | 0 | 0 |
| High edge | 90×4, 59×3, 39×2 | 5% | 2.05% | 76.8% | 32.6% | −36.97 | −17.34 |

Upper bounds: Foundation's 90% is inclusive. Balanced and Challenger are exclusive,
hence 59% and 39%.

- With uniform pricing, the **expected** net depends only on d and the stakes, not on
  the portfolio.
- The portfolio changes the **frequency** and **spread**.
- At the high edge, Foundation pays only 61 credits at fair odds, so B pays out often
  but recovers less often.

### 4.2 Sample of 1,000 valid A3 portfolios

The sample was drawn uniformly inside each band and checked against the A3 limits.
Real availability is not uniform.

| Measure | Pricing | Min | 10th | Median | 90th | Max |
|---|---|---:|---:|---:|---:|---:|
| A: any payout (= recovery) | all | 0.03% | 0.09% | 0.22% | 0.44% | 0.92% |
| B: any payout | all | 27.8% | 36.1% | 43.5% | 53.1% | 66.3% |
| B: recover the stake | fair | 10.0% | 19.3% | 41.3% | 48.4% | 55.3% |
| B: recover the stake | 5% | 9.7% | 15.0% | 35.9% | 43.9% | 50.7% |
| B: recover the stake | 10% | 9.7% | 14.0% | 19.4% | 37.3% | 45.3% |
| A: weekly standard deviation | 5% | 653 | 953 | 1,354 | 2,078 | 3,633 |
| B: weekly standard deviation | 5% | 121 | 154 | 196 | 273 | 427 |

**Consistent across all 1,000 portfolios and every pricing level:**
- B recovers the stake more often than A.
- With any pricing disadvantage, B has the higher expected net. With fair odds the two
  are equal, apart from rounding of at most 0.003 credits.

**B's payouts and recoveries coincide** (any payout = recovery) in 85.5% of portfolios
at fair odds, 59.1% at 5% and 24.2% at 10%.

---

## 5. A year of predictions (annual Monte Carlo)

### 5.1 Primary scenario

- **Balance and horizon.** 5,000 starting credits (50 × 100), 50 weeks.
- **Allocation.** At most 100 credits a week, with no top-ups. Everything kept or
  returned stays in the balance.
- **Weekly portfolio.** The illustrative portfolio every week.
- **Outcomes.** Independent within and between weeks.
- **Simulation.** 100,000 histories with common random numbers: the same simulated
  match outcomes drive every strategy. Seed 20261129.
- **No stopping rule is needed.** 5,000 credits fund all 50 weeks even with no
  returns.

**This is an educational abstraction.** The real Diski 9 competition gives **100
fresh credits every week**, with no running balance.

**Two kinds of "average" year-end balance are reported.**
- **Analytical expected year-end:** 5,000 + 50 × the exact weekly expectation, plus
  the savings interest for G and H. It is exact, given the assumptions.
- **Simulated mean year-end:** the average over the 100,000 simulated years. It
  carries sampling error, shown as ± one standard error.
- **When they differ most.** The difference is largest where rare nine-fold payouts
  dominate the average. For example, A at +5% has an analytical expected 7,757
  against a simulated mean of 7,831 ± 89.
- **Labelling.** Unlabelled "mean" figures taken from the simulation are simulated
  means. Exact figures are labelled "analytical expected".

### 5.2 Year-end balances

The tables show 5% pricing (headline) and fair odds. All four pricing levels are in
`results.json`.

**5% pricing disadvantage per pick:**

| | A | B | C | B2 | D | E (weekly saving) | F (lump sum) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Simulated mean year-end (± s.e.) | 3,182 ± 36 | 4,134 ± 5 | 4,818 ± 4 | 4,913 ± 0.5 | 5,000 | 5,231.48 | 5,479.88 |
| Analytical expected year-end (5,000 + 50 × exact weekly expectation) | 3,151 | 4,133 | 4,815 | 4,913 | — | — | — |
| Median | **0** | **3,794** | 4,500 | 4,879 | — | — | — |
| 5th / 25th percentile | 0 / 0 | 2,481 / 3,203 | 4,500 / 4,500 | 4,748 / 4,820 | — | — | — |
| 75th / 95th / 99th percentile | 0 / 40,969 / 40,969 | 4,494 / 8,197 / 9,661 | 4,500 / 8,597 / 8,597 | 4,949 / 5,320 / 5,466 | — | — | — |
| Standard deviation | 11,388 | 1,584 | 1,139 | 158 | 0 | — | — |
| P(above 5,000) | 7.5% | **14.8%** | 7.5% | 14.8% | — | — | — |
| P(exactly 5,000) | 0% | 0% | 0% | 0% | 100% | — | — |
| P(beats weekly saving E) | 7.5% | 12.1% | 7.5% | 7.0% | — | — | — |
| P(beats lump sum F) | 7.5% | 10.1% | 7.5% | 0.8% | — | — | — |
| Weeks recovering the stake (mean of 50) | 0.08 | 7.8 | 0.08 | 7.8 | — | — | — |
| Weeks with no payout (mean of 50) | 49.9 | 28.2 | 49.9 | 28.2 | 50 | — | — |
| Peak-to-trough drawdown, simulated (median / 95th) | 5,000 / 5,000 | 1,602 / 2,672 | 500 / 500 | 160 / 267 | 0 | — | — |
| Largest possible cumulative loss vs the start (50 × weekly exposure) | 5,000 | 5,000 | 500 | 500 | 0 | — | — |
| Credits exposed over the year | 5,000 | 5,000 | 500 | 500 | 0 | — | — |

**Two different loss measures.**
- **Cumulative loss relative to the start** is 5,000 minus the balance. Its largest
  possible value over 50 weeks is 50 × the weekly exposure: 5,000 for A and B, 500 for
  C and B2.
- **Peak-to-trough drawdown** is the largest fall from the highest balance reached so
  far, with the start counting as the first peak. This is what the simulation
  measures.
- After a win, a later fall is measured from the new, higher peak. In such years the
  drawdown can differ from the loss relative to the start, and for B it can exceed it.
- For C, a fall of 500 occurs in the 92.5% of years with no winning nine-fold: the
  whole year is then a steady 10-credit weekly decline from the start, so the two
  measures coincide. In years with a winning nine-fold, C's drawdown is smaller,
  giving a simulated mean of 490 across all years. Within 50 weeks it can never exceed
  500, because C loses at most 10 credits a week.
- The 500 is therefore C's typical drawdown in this 50-week set-up. It is not a
  general maximum possible drawdown for the strategy, which would grow with a longer
  horizon.

**Fair odds (no pricing disadvantage):**

| | A | B | C | B2 |
|---|---:|---:|---:|---:|
| Simulated mean year-end (± s.e.; analytical expected 5,000) | 5,048 ± 57 | 5,003 ± 7 | 5,005 ± 6 | 5,000 ± 0.7 |
| Median | 0 | 4,499 | 4,500 | 4,950 |
| P(above 5,000) | 7.5% | **32.5%** | 7.5% | 32.5% |
| P(beats weekly saving / lump sum) | 7.5% / 7.5% | 25.8% / 20.6% | 7.5% / 7.5% | 7.8% / 7.4% |
| Weeks recovering the stake | 0.08 | 21.8 | 0.08 | 21.8 |

**Winning nine-folds in a year** are identical for every strategy, because the
outcomes are shared:

| Nine-folds | Share of years |
|---|---:|
| 0 | 92.5% |
| 1 | 7.2% |
| 2 | 0.27% |
| 3 | 0.005% |

The exact binomial values agree within sampling error (§9).

### 5.3 Equal-exposure comparisons (same outcomes, year by year)

| Comparison | Pricing | Second ends higher | First ends higher | Mean difference (second − first) |
|---|---|---:|---:|---:|
| A vs B | fair | 92.5% | 7.5% | −45 ± 51 (not significant) |
| A vs B | 5% | 92.5% | 7.5% | **+952 ± 32** |
| C vs B2 | fair | 92.5% | 7.5% | −4.5 ± 5.1 (not significant) |
| C vs B2 | 5% | 92.5% | 7.5% | +95 ± 3 |

B finishes ahead of A in **every year without a winning nine-fold**, and behind it in
every year with one.

![Chart 2](cp3b0/chart2_balance_over_year.svg)

*Why A's and C's bands collapse into one declining line: 92.5% of simulated years had
no winning nine-fold. In those years A loses 100 and C loses 10 every week, so every
percentile from the 10th to the 90th follows the same path. The other 7.5% of years,
which contain at least one winning nine-fold, lie above the 90th percentile; they are
shown in Chart 3 and in the percentile table above.*

![Chart 3](cp3b0/chart3_year_end_distribution.svg)

*Chart 3 collects every year ending at 10,000 or more in its last bar. Nothing is
dropped; the full percentiles are tabulated above.*

![Chart 4](cp3b0/chart4_predicting_vs_saving.svg)

*Chart 4 shows the 5th–95th percentiles. A's, B's and C's 95th percentiles are beyond
the axis and are labelled, not hidden. D, E and F are fixed results under their
stated assumptions, not simulated distributions.*

---

## 6. Attribution: diversification, pricing and exposure

Figures are for the illustrative portfolio with independent outcomes, per week unless
stated.

### 6.1 Pricing effect (same strategy; fair odds against a disadvantage)

| Strategy | Expected net at 5% | Breakdown |
|---|---:|---|
| A | −36.98 | 100 × (0.95⁹ − 1) |
| B | −17.35 | Foundation 40 × (0.95⁴ − 1) = −7.42; Balanced −4.28; Challenger −1.95; nine-fold −3.70 |
| C | −3.70 | |
| B2 | −1.73 | |

**Over a year, the pricing effect is the entire expected loss:** 1,849 credits for A
and 867 for B. B's expected-return advantage over A at equal exposure comes from
**compounding fewer pricing disadvantages**, not from diversification.

### 6.2 Diversification effect (A against B at fair odds, equal exposure of 100)

| Measure | A | B |
|---|---:|---:|
| Expected net | 0 | 0 (unchanged) |
| Weeks with any payout | 0.15% | 43.6% |
| Weeks with no payout | 99.8% | 56.4% |
| Weekly standard deviation | 2,548 | 318 |
| Largest possible week | +64,904 | +7,297 |
| Median year-end | 0 | 4,499 |
| P(year above 5,000) | 7.5% | 32.5% |

This is the pure effect of splitting: **the same expected result, a much more
frequent and much narrower distribution, and the rare very large nine-fold given
up.**

### 6.3 Exposure effect (B against B2; A against C)

- Scaling every stake by a tenth leaves **every weekly probability unchanged** (payout,
  recovery, no payout).
- **Before rounding**, the scaling is exactly proportional: every B2 payout is
  exactly a tenth of the corresponding B payout, so expected values, spreads and
  drawdowns scale by exactly a tenth.
- **Settlement rounding** (half-up to 0.01 per accumulator) breaks exact
  proportionality slightly. At 5%, Foundation pays 98.28 for B but 9.83 for B2, not
  9.828. In boundary cases this could put B and B2 on different sides of a
  threshold: a weekly recovery, or year-end 5,000.
  - For the illustrative portfolio, the weekly recovery probabilities of B and B2 are
    identical at every pricing level studied.
  - In all 100,000 simulated years, B2 finished on the same side of 5,000 as B.
  - With a different portfolio drawn each week, they agreed in 99.997% of years: 3 of
    100,000 differed because of rounding.
  - These differences are immaterial for this research. No further investigation was
    needed.
- **Lower exposure changes how much is won or lost, not the chance of finishing
  ahead.**

### 6.4 C and B (the outcome was not assumed)

At 5%:

| Measure | C | B |
|---|---:|---:|
| Simulated mean year-end | 4,818 | 4,134 |
| Median year-end | 4,500 | 3,794 |
| Peak-to-trough drawdown (simulated median) | 500 | 1,602 |
| P(above 5,000) | 7.5% | 14.8% |
| Weeks with a payout | 0.08 | 22 |

C beats B on mean, median and drawdown (C's 500 is its typical drawdown over this
50-week horizon; see §5.2). B finishes above 5,000 about twice as
often and pays out in far more weeks.

At fair odds, the medians are almost equal (4,500 against 4,499), and B finishes
above 5,000 in 32.5% of years against C's 7.5%. Neither strategy dominates.

---

## 7. Savings benchmarks and opportunity cost

**Assumptions:**
- A single hypothetical **10% effective annual rate**: weekly rate (1.10)^(1/52) − 1 =
  0.18346%.
- 50 weeks; constant rate; no taxes, fees, inflation or withdrawals.
- **10% is not an observed bank offer, a guaranteed return or a recommendation.**
  Diski 9 credits earn no interest.

| Benchmark | Method | Year-end | Interest |
|---|---|---:|---:|
| **D** Keep 5,000 | no interest | 5,000.00 | 0 |
| **E** Save 100 at the end of each week (the rest of the 5,000 held without interest) | 100 × ((1+g)⁵⁰ − 1) / g | **5,231.48** | 231.48 |
| **F** Save 5,000 upfront (assumes the full amount is available on day one) | 5,000 × 1.10^(50/52) | **5,479.88** | 479.88 |

The closed forms were checked independently against a week-by-week calculation at
50-digit precision; they agree to better than 1e-9.

**Expected shortfall against the benchmarks at 5%** (from the exact expected
year-end balances: A 3,151, B 4,133, C 4,815, B2 4,913, D 5,000):

| Benchmark | A | B | C | B2 | D |
|---|---:|---:|---:|---:|---:|
| Against E | −2,080 | −1,099 | −416 | −318 | −231 |
| Against F | −2,329 | −1,347 | −665 | −567 | −480 |

**Even at fair prices,** the median prediction year (A 0, B 4,499, C 4,500, B2 4,950)
ends below both savings benchmarks.

**Opportunity cost** is therefore real and measurable. Weekly saving is the closest
comparison for someone without the full year's budget upfront.

---

## 8. Sensitivity analyses

### 8.1 Pricing

Results at all four levels are tabulated in §3 and §5. As d rises:
- B's recovery chance falls from 43.6% to 15.7% for this portfolio, because Foundation
  drops below 100.
- The expected loss grows faster for longer accumulators.

### 8.2 Outcome dependence (one-factor Gaussian copula; latent correlation)

**What rho means here:**
- rho is a **latent** correlation, **not** an observed correlation of football
  results, and **not empirically calibrated**.
- One common factor raises or lowers all nine selected outcomes together.
- Each pick keeps its individual probability (marginals preserved to 1e-10), so each
  price stays individually fair.
- Weeks remain independent of each other.
- Expectations were computed exactly by quadrature over the 512 states. The
  independent-outcome formulas were **not** reused.

| Latent rho | P(nine-fold) | A: exp. net, fair / 5% | B: exp. net, fair / 5% | B: recover at 5% | Year at 5% (simulated): A mean, B mean, B P(> 5,000) |
|---|---:|---:|---:|---:|---|
| 0 (primary) | 0.154% | 0 / −36.98 | 0 / −17.35 | 15.7% | 3,182 · 4,134 · 14.8% |
| 0.05 | 0.352% | +128.8 / +44.2 | +19.7 / −3.4 | 16.9% | 7,300 · 4,835 · 26.9% |
| 0.10 | 0.638% | +314.7 / +161.4 | +45.0 / +14.2 | 18.2% | 13,138 · 5,709 · 40.4% |
| 0.20 | 1.460% | +849.0 / +498.1 | +112.3 / +59.7 | 20.5% | 29,971 · 7,987 · 65.6% |

**Individually fair prices are not jointly fair accumulator prices.** With positive
dependence, all nine succeed together more often than the product of the prices
assumes. The longest accumulator gains most, and **A's expected result overtakes
B's**.

**B's frequency advantages persist** at every rho: any payout 44.8–47.6% against A's
0.35–1.46%.

**This sensitivity is inconclusive about expected value.**
- **Conditional.** The reversal depends on two assumptions together: the assumed
  dependence structure (one positive common factor shared by all nine selections) and
  reference odds held fixed at prices that are fair for each pick on its own but treat
  the picks as independent.
- **Not a general result.** It does **not** establish that correlated football
  accumulators generally outperform diversified structures. With jointly fair pricing
  (accumulator odds that reflect the true joint probability), the nine-fold's
  expected advantage would disappear. At fair joint prices every accumulator's
  expected result would again be zero, and with a pricing disadvantage applied to
  joint prices the relationship could be quite different.
- **Assumptions not tested.** Positive dependence across nine selections from
  different matches and leagues is a strong, uncalibrated assumption. Real markets may
  price or restrict correlated accumulators. Negative dependence was not studied.

### 8.3 Probability-estimation error

The reference odds are held fixed at the estimates.

| True probabilities | A: exp. net at 5% | B: exp. net at 5% | Year at 5% (simulated): A mean, B mean, B P(> 5,000) |
|---|---:|---:|---|
| Equal to the estimates | −36.98 | −17.35 | 3,182 · 4,134 · 14.8% |
| 3 points lower (estimates too optimistic) | −68.71 | −35.13 | 1,589 · 3,246 · 4.7% |
| 3 points higher (estimates too pessimistic) | **+18.03** | +4.80 | 5,956 · 5,243 · 39.6% |
| Challenger picks 20% less likely than estimated | −59.66 | −26.11 | 2,055 · 3,700 · 7.7% |

The nine-fold multiplies nine estimation errors together:
- Its expected result moves about **twice as much** as B's, in either direction:
  −31.7 / +55.0 credits against −17.8 / +22.1.
- Skill in estimating probabilities matters, and errors are magnified by long
  accumulators.

### 8.4 A different A3 portfolio each week

Each week draws one of the 1,000 sampled portfolios. At 5%:

| Strategy | Simulated mean year-end | Median | P(above 5,000) | Weeks recovering the stake |
|---|---:|---:|---:|---:|
| A | 3,208 | 0 | 11.7% | — |
| B | 4,140 | 3,841 | 16.5% | 15.5 |

The conclusions match the primary scenario. B recovers more often here because many
sampled Foundation buckets stay above 100 at 5%.

### 8.5 Longer horizons

The 260- and 1,000-week horizons were **deferred**, as approved; no compelling reason
arose.
- With independent weeks, means and variances scale linearly with the horizon.
- The probability of finishing above the start falls further whenever the weekly
  expectation is negative.

---

## 9. Validation

| Check | Result |
|---|---|
| 512-state probabilities sum to 1 (independent and all rho) | within 1e-12 |
| Copula keeps each pick's probability | within 1e-10 |
| Enumerated unrounded expectation = closed form Σ stake × (1 − d)^k | within 4.3e-14 for all portfolios, levels and strategies |
| Rounded and unrounded expectations | differ by at most 0.002 a week; always within the half-cent bound; not forced to agree |
| Production eight-state engine `structured.evaluate_groups` (A, B, C, B2) | payout distributions agree within 1.3e-15; recovery probabilities within 6e-17 |
| Production Analyser `analysis.correct_count_analysis` on a production-validated A3 portfolio | every one of the 512 state probabilities identical; every state's rounded gross identical |
| Phase 6A.1 research enumeration `research.risk_structure.evaluate` | recovery, zero-payout and expectation within 3e-14 |
| Production payout rounding `structured._payout` | identical for every accumulator |
| Savings closed forms against a 50-digit week-by-week calculation | within 4e-12 |
| Monte Carlo against exact expectations: 277 z-diagnostics across 8 scenarios (year-end means, standard deviations, recovery and no-payout weeks, nine-fold counts, exact binomial checks of P(A or C above 5,000)) | none beyond 3 standard errors; largest \|z\| = 2.57 |
| Year-end standard deviation against √50 × weekly SD | ratio within 2% everywhere |
| Fixed seed reproduces identical results | yes |
| Focused tests `tests/test_research_cp3b0.py` | **50 passed** (about 1.5 s, including the §14 extension); ruff check and format clean |

**On the z-diagnostics:**
- With 277 checks, about 14 values beyond |z| = 2 would be expected by chance. Six
  were observed, all in the rho = 0.05 scenario.
- They are not independent: they all derive from the same nine-fold count.

**Rare outcomes.** A's and C's results hinge on about 7,500 years with a winning
nine-fold out of 100,000. Their probabilities were checked against exact binomial
values rather than trusted to the simulation size. The 99th percentiles rest on about
1,000 years each and are less precise than the medians.

---

## 10. Historical feasibility

See `docs/research/cp3b0/historical_feasibility.md`.

**In short:**
- The repository has no multi-season record of timestamped pre-match odds.
- It holds about two weeks of captured odds-trial snapshots (EPL and PSL, November
  2026) and one pre-weekend pool snapshot (17 Nov 2026).
- The 49-week Phase 6A dataset uses *estimated* odds from point-in-time Goal Model
  forecasts, not observed markets.

**A meaningful historical validation is not supported for the MVP**, and none was
attempted. Theoretical and simulated research is sufficient, with the limitations in
§12.

---

## 11. Conclusions

### Favourable to the Diski 9 structure

1. Payouts and recoveries are far more frequent at the same exposure. This holds for
   every sampled A3 portfolio, every pricing level, every dependence level and every
   estimation-error case studied.
2. Results swing far less. The typical year is much better than a nine-fold's, whose
   median year ends at 0, and B ends ahead of A in 92.5% of years.
3. The expected cost of a pricing disadvantage is roughly halved, because fewer
   disadvantages are compounded. This is a pricing effect, not diversification.
4. The structure is less sensitive to errors in probability estimates.

### Unfavourable or limiting

1. Splitting creates **no positive expected return**. With fair odds every strategy
   has an expected result of zero. With any pricing disadvantage every prediction
   strategy loses on average, and B, exposing 100 a week, loses more than C, B2 or D.
2. **Recovering credits is not profiting.** At 5%:
   - B's median year ends at 3,794.
   - Only 14.8% of years finish above 5,000.
   - B beat weekly saving in 12.1% of years.
3. **A payout is not always a recovery.** Foundation alone can pay less than the 100
   staked.
4. B gives up the rare, very large outcome. In the 7.5% of years with a winning
   nine-fold, A ends far ahead.
5. Lower exposure gives higher average balances and much smaller falls. C and B2 beat
   B on both, and B2 keeps the same chance as B of finishing above 5,000.
6. **Both savings benchmarks beat the median year** of every prediction strategy with
   fair odds or a pricing disadvantage. This does not hold for every strategy under the
   hypothetical genuine advantage (§14.9).

### Inconclusive

1. **Expected-value ranking under dependence.** Positive latent correlation reverses
   the A–B expected-value ranking. Real cross-match dependence is unmeasured.
2. **Real pricing.** Real pricing disadvantages vary by market, bookmaker and
   probability, so the uniform d is illustrative.
3. **Real selections.** The distribution of selections available in real weeks is
   unknown, so uniform band sampling is an assumption.
4. **History.** Historical validation is not feasible with current data.

---

## 12. Limitations

- **Probabilities and prices are assumptions.** Outcomes follow the stated
  probabilities, and prices follow one uniform pricing rule. Observed bookmaker
  overround is not modelled, and reference odds are kept at full precision rather
  than quoted to two decimals.
- **The odds floor is ignored.** At d = 10%, a 90% pick would fall below the
  production minimum odds of 1.01.
- **The annual balance is a research abstraction.** The competition gives 100 fresh
  credits every week.
- **Strategies and portfolios are fixed.** There is no adaptive behaviour, no stopping
  rule and no minimum stake. B2 is a theoretical control whose small stakes may not
  be practical in real markets.
- **The dependence model is stylised.** It uses one positive common factor, is
  uncalibrated and is independent between weeks.
- **The savings benchmarks are deterministic.** They assume a hypothetical constant
  10% rate with no taxes, fees or inflation.
- **There is no historical validation** (§10).

---

## 13. Suggested Training Ground takeaways (for CP3B-1; not yet implemented)

The central question proposed for the lesson is: *"What would happen if you made nine
football predictions every week for a year, but structured them differently?"*

**Part 1. Why diversify?**
- One nine-fold needs all nine predictions right; that happened about once in 650
  weeks for the example picks.
- Splitting the same nine predictions into Foundation, Balanced and Challenger means
  one good group can still return credits. Something came back in about 44 weeks out
  of 100.
- **Getting something back is not getting everything back.** Show this prominently.
  With a 5% pricing disadvantage, the split portfolio received *some* payout in about
  **22 weeks** of a 50-week year, but returned the *full* 100 credits in only about
  **8** (exactly 21.81 and 7.83 expected weeks). A winning Foundation group alone
  paid 98.28, slightly less than the 100 staked.

**Part 2. What happens over a year?**
- In a typical simulated year, the single nine-fold returned nothing and the whole
  5,000 was gone.
- The split version usually ended the year with most of its credits, but often
  somewhat below where it started.
- Show Chart 2 and Chart 3 in plain words, with the percentages.

**Part 3. Understanding the trade-off.**
- **Getting credits back often is not the same as finishing ahead.** Splitting does
  not make predictions more accurate, and it cannot beat prices that are tilted
  against you.
- It changes how often you see returns and how big the swings are.
- **Risking less changes how much you win or lose, not your chance of finishing
  ahead.**
- A rare huge win is what you give up for steadier results.

**Part 4. What if you saved instead?** Approved by the owner to be stated plainly
and not downplayed (§15.48).
- Keeping the original credits, or saving them at the hypothetical 10% a year, ended
  better than the **median prediction year of every strategy examined** with fair odds
  or a pricing disadvantage.
- The hypothetical genuine +5% advantage of §14 is the exception: B's median then
  beats keeping and weekly saving, but not the lump sum (§14.9).
- Saving 100 a week ends at about 5,231; saving 5,000 upfront ends at about 5,480.
- Say clearly that the rate is hypothetical and that Diski 9 credits never earn
  interest.

**Suggested main view (owner preference for CP3B-1): a simple median year-end
comparison across all seven scenarios.** The fuller distributions (Charts 2–4) stay
available through progressive disclosure. The 5% pricing case is shown, with fair
odds for comparison:

| Scenario | Median year-end at 5% | Median year-end, fair odds |
|---|---:|---:|
| A: one 100-credit nine-fold a week | 0 | 0 |
| B: Diski 9 split (40/30/20/10) | 3,794 | 4,499 |
| C: one 10-credit nine-fold, 90 kept | 4,500 | 4,500 |
| B2: Diski 9 split at a tenth (4/3/2/1), 90 kept | 4,879 | 4,950 |
| D: keep 5,000 | 5,000 (fixed) | 5,000 (fixed) |
| E: save 100 a week at a hypothetical 10% | 5,231 (fixed) | 5,231 (fixed) |
| F: save 5,000 upfront at a hypothetical 10% | 5,480 (fixed) | 5,480 (fixed) |

**Educational messages (owner-approved; factual, accessible, non-judgemental):**
- More frequent payouts do not guarantee profitability.
- Diversification changes the distribution of outcomes.
- Total exposure matters.
- Saving is a meaningful alternative to exposing money to uncertain outcomes.
- Diski 9 lets you enjoy football analysis and competition without risking real
  money.

**Progressive disclosure (optional detail):**
- the (1 − d)^k compounding of pricing disadvantages;
- the 512-combination enumeration;
- why recovery and keeping the budget coincide;
- the estimation-error magnification.

**Avoid in the main content:** bankroll management, capital depletion, portfolio
optimisation and risk-adjusted returns. Never suggest that diversification guarantees
recovery or profit, and give no real-money staking guidance.

**Owner content decision (29 Nov 2026, §15.48).** The savings findings are to be
communicated plainly in Training Ground, as above. This is an educational design
decision for CP3B-1, not authorisation to implement it.

---

## 14. Extension: edge and savings combinations (record §15.49)

This extension was authorised after the CP3B-0 review. It reuses the same illustrative
portfolio, exact enumeration, simulation and common random numbers. The earlier
results are unchanged: the same random numbers reproduce every figure in §§1–13.

**Two hypothetical additions:**
- A **genuine pricing advantage**: an expected value of +5% per selection.
- Two **mixed prediction-and-saving strategies**, G and H.

**Neither is a recommendation.**
- The +5% case is a controlled assumption. It is **not evidence that anyone can
  consistently identify or achieve such an advantage** in real football markets.
- G and H are educational illustrations, not competition configurations, betting
  allocations or financial advice.

### 14.1 Terms, checked against the production definitions

| Term | Meaning | In production |
|---|---|---|
| **Estimated probability** | The chance you (or the Goal Model, or Your View) believe | Goal Model, Your View |
| **Assumed true probability** | The chance the research uses to draw outcomes | (research only) |
| **Margin-adjusted market probability** | (1 / odds) ÷ the sum over the complete market, removing the margin | `odds.implied.normalise`; glossary "Market Probability" |
| **Break-even probability** | 1 / offered odds: the chance at which a selection exactly pays its way | (not a separate production figure) |
| **Probability edge** | **Production:** your probability minus the *margin-adjusted market* probability, in percentage points. **Research, in addition:** the true probability minus the *break-even* probability. | `odds.value.edge_pp`; glossary "Edge" |
| **Expected value (EV)** | probability × offered decimal odds − 1, using the original odds with the margin | `odds.value`; glossary "Expected Value (EV)" — same formula as here |

Production definitions and calculations were **not** changed.

**A five-point edge is not a 5% EV.** With the break-even probability b, EV = (p − b) ÷ b.

In the +5% scenario, every pick has an EV of exactly +5%, but its probability edge over
break-even differs:

| Pick (true = estimated) | 85% | 80% | 75% | 65% | 55% | 50% | 45% | 25% | 15% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Offered odds 1.05 / p | 1.235 | 1.313 | 1.400 | 1.615 | 1.909 | 2.100 | 2.333 | 4.200 | 7.000 |
| Break-even probability | 80.95% | 76.19% | 71.43% | 61.90% | 52.38% | 47.62% | 42.86% | 23.81% | 14.29% |
| Edge over break-even (pp) | 4.05 | 3.81 | 3.57 | 3.10 | 2.62 | 2.38 | 2.14 | 1.19 | **0.71** |
| EV | +5% | +5% | +5% | +5% | +5% | +5% | +5% | +5% | +5% |

The same EV needs a 4-point edge on the 85% pick but only 0.7 points on the 15% pick.
Conversely, a 5-point edge on the 15% pick (true 19.3%) would be an EV of **+35%**, and
on the 85% pick (true 86.0%) an EV of +6.2%.

**Why the production edge and EV can disagree.** Production edge is measured against
the margin-adjusted market probability, which sits below the break-even probability
whenever the market has a margin.
- Example: a two-way market at 1.90 / 1.90 has a market probability of 50% and a
  break-even of 52.63%.
- A 52% estimate shows a production edge of **+2.0 pp** but an EV of **−1.2%**.
- An EV of exactly zero needs a production edge of +2.63 pp.
- This is why the existing glossary says a positive estimated edge does not prove a
  genuine advantage.

**How the scenario is built.**
- Reference odds are (1 + 0.05) / p, with the true probabilities unchanged. The
  research parameter is d = −0.05, the mirror of the 5% disadvantage.
- With p = q, each selection's EV is +5%; under fair odds, 0; under the disadvantage,
  −5%.
- The margin-adjusted market probability is not modelled. A single offered price does
  not determine it, and the scenario fixes the offered odds directly.

### 14.2 Compounding of positive (and negative) EV under independence

The expected gross return per credit of a k-pick accumulator is (1 + EV)^k.

| Picks k | EV −5% | Fair | EV +5% |
|---|---:|---:|---:|
| 2 (Challenger) | 0.903 | 1 | 1.103 |
| 3 (Balanced) | 0.857 | 1 | 1.158 |
| 4 (Foundation) | 0.815 | 1 | 1.216 |
| 9 (nine-fold) | 0.630 | 1 | **1.551** |

With a genuine advantage, the nine-fold has the highest expected return: +55.13 per
100 a week, against B's +20.91. This is the mirror of the pricing effect.

**This does not remove uncertainty.**
- The nine-fold still pays in only 0.15% of weeks.
- As shown below, its typical year still ends at 0.

### 14.3 Exact weekly results at EV −5%, 0 and +5%

| Strategy | Any payout | Full recovery: −5% / fair / +5% | Expected net: −5% / fair / +5% | Weekly SD at +5% | Median week |
|---|---:|---|---|---:|---:|
| A (100 nine-fold) | 0.15% | 0.15% / 0.15% / 0.15% | −36.98 / 0.00 / **+55.13** | 3,952 | −100 |
| B (40/30/20/10) | 43.62% | 15.66% / 43.62% / 43.62% | −17.35 / 0.00 / **+20.91** | 459 | −100 |
| C (10 nine-fold, 90 kept) | 0.15% | 0.15% / 0.15% / 0.15% | −3.70 / 0.00 / +5.51 | 395 | −10 |
| B2 (4/3/2/1, 90 kept) | 43.62% | 15.66% / 43.62% / 43.62% | −1.73 / 0.00 / +2.09 | 46 | −10 |
| G (20/15/10/5 + 50 saved) | 43.62% | 15.66% / 43.62% / 43.62% | −8.67 / 0.00 / +10.46 | 229 | −50 |
| H (4/3/2/1 + 90 saved) | 43.62% | 15.66% / 43.62% / 43.62% | −1.73 / 0.00 / +2.09 | 46 | −10 |

Prediction component only: savings interest is annual (§14.5).
- At +5%, B's bucket payouts are 146.67 / 280.64 / 588.00, plus 10,084.25 for the
  nine-fold, so every bucket win recovers the stake.
- **The median week still loses the whole stake for every prediction strategy**: no
  payout in 56% of weeks for B, and 99.85% for A.

### 14.4 A year at EV −5%, 0 and +5% (100,000 simulated years; 5,000 start)

| Strategy | EV per pick | Analytical expected | Simulated mean (± s.e.) | Median | 5th / 95th pct | P(year ahead) | P(losing year) | P(beats E / F) |
|---|---|---:|---:|---:|---|---:|---:|---|
| A | −5% | 3,151 | 3,182 ± 36 | 0 | 0 / 40,969 | 7.5% | 92.5% | 7.5% / 7.5% |
| A | 0 | 5,000 | 5,048 ± 57 | 0 | 0 / 65,004 | 7.5% | 92.5% | 7.5% / 7.5% |
| A | **+5%** | **7,757** | 7,831 ± 89 | **0** | 0 / 100,843 | **7.5%** | **92.5%** | 7.5% / 7.5% |
| B | −5% | 4,133 | 4,134 ± 5 | 3,794 | 2,481 / 8,197 | 14.8% | 85.2% | 12.1% / 10.1% |
| B | 0 | 5,000 | 5,003 ± 7 | 4,499 | 2,950 / 11,315 | 32.5% | 67.6% | 25.8% / 20.6% |
| B | **+5%** | **6,046** | 6,051 ± 10 | **5,233** | 3,483 / 15,719 | **58.9%** | **41.1%** | 50.3% / 43.4% |
| C | +5% | 5,276 | 5,283 ± 9 | 4,500 | 4,500 / 14,584 | 7.5% | 92.5% | 7.5% / 7.5% |
| B2 | +5% | 5,105 | 5,105 ± 1 | 5,023 | 4,848 / 6,072 | 58.9% | 41.1% | 10.8% / 7.5% |
| G | −5% | 4,682 | 4,683 ± 3 | 4,513 | 3,856 / 6,714 | 18.7% | 81.3% | 12.1% / 9.0% |
| G | 0 | 5,116 | 5,117 ± 4 | 4,865 | 4,091 / 8,273 | 39.4% | 60.6% | 25.8% / 16.4% |
| G | +5% | 5,639 | 5,641 ± 5 | 5,232 | 4,357 / 10,475 | 66.1% | 33.9% | 50.3% / 36.0% |
| H | −5% | 5,122 | 5,122 ± 0.5 | 5,088 | 4,956 / 5,528 | **85.1%** | 15.0% | 12.1% / 6.4% |
| H | 0 | 5,208 | 5,209 ± 0.7 | 5,158 | 5,003 / 5,840 | 95.3% | 4.7% | 25.8% / 7.6% |
| H | +5% | 5,313 | 5,314 ± 1 | 5,232 | 5,057 / 6,280 | 98.8% | 1.2% | 50.3% / 9.0% |
| D / E / F | — | 5,000 / 5,231 / 5,480 (fixed) | — | same | — | — / 100% / 100% | 0% | — |

**Reading the table.** "Ahead" means ending above 5,000. Simulated means agree with the
analytical expectations within sampling error (§14.7). The widest gap is for A at +5%
(7,831 ± 89 against 7,757), where rare nine-fold payouts dominate the average. Weeks with any payout average 21.8 for B, B2,
G and H at every level; full-recovery weeks average 7.8 at −5% and 21.8 at fair and +5%.

**Positive EV and the probability of a losing year.**
- **A positive expected value does not make losing years rare.** At +5% per pick:
  - B still finishes the year behind in **41%** of years.
  - The nine-fold A, which has the *highest* expected value, finishes behind in
    **92.5%** of years. Its median year ends at 0.
- **The ranking by expected value is the opposite of the ranking by the chance of
  finishing ahead.** The expected value rises with accumulator length, while the
  chance of any return falls.
- **Lower exposure keeps the same chance of being ahead.** B2 has the same 58.9% as
  B, but a far narrower range.

### 14.5 Protecting part of the budget through saving (G and H)

**How G and H work:**
- Each week, 50 (G) or 90 (H) units go into the hypothetical 10% account at the end of
  the week.
- The rest is staked in the scaled Diski 9 structure: G 20/15/10/5, H 4/3/2/1.
- Prediction returns are kept as cash, never reinvested and never added to later
  stakes.
- The savings component is calculated separately: account value = c × ((1 + g)^t − 1)
  / g.

| | G | H |
|---|---:|---:|
| Units exposed over the year | 2,500 | 500 |
| Units saved (protected) | 2,500 | 4,500 |
| Savings account at year end | **2,615.74** | **4,708.33** |
| Interest earned | 115.74 | 208.33 |

**Findings:**
1. **H relative to B2.** H = B2 + 208.33 in every simulated year: the same predictions,
   with the protected 90 earning interest instead of sitting idle. This identity is
   checked year by year.
2. **H's chance of finishing ahead.** H finishes above 5,000 in **85%** of years even
   at −5%, because the interest (208) exceeds its expected prediction loss (87). Its
   expected result is still below saving the full 100 (E):

   | EV per pick | H analytical expected | E |
   |---|---:|---:|
   | −5% | 5,122 | 5,231 |
   | Fair | 5,208 | 5,231 |
   | +5% | 5,313 | 5,231 |

   H exceeds E only in the hypothetical +5% case.
3. **G.** G sits between B and H. At −5% its median is 4,513 and it finishes ahead in
   19% of years. At +5% its median is 5,232 and it finishes ahead in 66%.
4. **Beating the full-saving benchmark.** The chance of beating E is **identical for
   B, G and H** at each level: 12.1% / 25.8% / 50.3%. It is the same event scaled:
   - H beats E when its prediction net exceeds the interest given up, 23.15;
   - G needs 5 × 23.15;
   - B needs 10 × 23.15.

   Protecting part of the budget changes how much is at stake, not the chance of doing
   better than saving everything.

   **Qualification.** The identity holds exactly only under exact proportional
   scaling. Settlement rounding (half-up to 0.01 per accumulator) makes G's and H's
   payouts not quite a half or a tenth of B's. It could therefore classify a boundary
   year differently. For the illustrative portfolio, the simulated proportions were
   identical to the reported precision at every level: 0.12062, 0.25843 and 0.50281
   for B, G and H alike.
5. **Exposure, not structure, dominates the spread.** H's 5th–95th percentile range at
   −5% is 4,956–5,528, against B's 2,481–8,197.

### 14.6 Perceived edge against genuine edge

Suppose the odds give what *looks like* a +5% edge on every pick, because they are
priced at 1.05 / estimate, but the true probabilities differ from the estimates. The
existing estimation-error cases, run with these odds, give:

| True probabilities | Genuine EV per pick (85% … 15% pick) | B: expected net per week | B: year simulated mean / median / P(ahead) | A: expected net per week |
|---|---|---:|---|---:|
| Equal to the estimates (genuine +5%) | +5% … +5% | +20.91 | 6,051 / 5,233 / 58.9% | +55.13 |
| 3 points lower | +1.3% … **−16%** | **−6.63** | 4,675 / 4,218 / 25.2% | −22.98 |
| 3 points higher | +8.7% … +26% | +56.92 | 7,856 / 6,474 / 87.3% | +190.53 |
| Challenger picks 20% less likely | +5% … −16% (Challenger) | +7.39 | 5,381 / 4,874 / 45.1% | −0.71 |

**A perceived edge is only as good as the probability estimate behind it.**
- A 3-point overestimate turns a perceived +5% into a genuine loss, worst on the
  longshots: a 15% pick that is really 12% has an EV of −16%.
- The nine-fold magnifies the error most. This links directly to the Match Lab and
  Your View: the quality of the estimate, not the confidence in it, decides whether an
  edge is real.

### 14.7 Validation of the extension

| Check | Result |
|---|---|
| +5% scenario: every selection's EV = +5% exactly; EV = edge over break-even ÷ break-even | exact (tests) |
| Enumerated unrounded expectations against (1.05)^k closed forms, all portfolios and strategies including G and H | within 5.7e-14 |
| Production cross-checks at EV −5%, 0 and +5% (A, B, C, B2, G, H): eight-state engine, Analyser 512 states, payout rounding, Phase 6A.1 enumeration | all agree, as in §9 |
| Savings accounts for 50 and 90 a week against a 50-digit week-by-week calculation | exact to display precision (difference 0.0) |
| H − B2 = 208.33 interest in every simulated year, at every EV level | true |
| Monte Carlo: 465 z-diagnostics, now including G and H means, recovery and no-payout weeks, at all levels | none beyond 3 standard errors; largest \|z\| = 2.57 |
| Earlier results reproduced unchanged (common random numbers) | yes |
| Focused tests | 50 passed; ruff clean |

### 14.8 Limitations of the extension

- **The advantage is assumed.** The +5% per selection is uniform, known in advance and
  genuine. Real advantages, if any, are uncertain, unequal, small, and may shrink as
  prices move. The study does not show that such an advantage can be found.
- **The edge is measured against break-even.** The market's margin-adjusted
  probability is not modelled in the scenario; §14.1 explains the production edge
  separately.
- **G and H are fixed weekly splits.** They have no rebalancing, and the savings rate
  is a hypothetical constant 10% (no taxes, fees or inflation). Their small stakes may
  be impractical under real minimum stakes.
- **The outcome model is unchanged.** Outcomes are independent, and the estimation
  errors are stylised.

### 14.9 Educational implications (for CP3B-1 and CP3B-2; not implemented)

1. **Structure matters.** Splitting changes how often you see returns and how wide the
   swings are. It does not change prices (§§1–8).
2. **Estimate quality matters.** EV is your probability × the odds − 1, so it depends
   on how accurate your probability is. Use the Match Lab and Your View to form and
   test estimates, and treat them as estimates.
3. **A perceived edge is not a genuine edge.** A 3-point overconfidence turned a
   perceived +5% into a loss (§14.6). The edge shown in the Match Lab compares with
   the market's margin-adjusted probability; that edge can be positive while EV is
   negative (§14.1).
4. **Positive EV is not a guaranteed profit.** Even with a genuine +5% on every pick:
   - the split portfolio lost in 41% of years;
   - the nine-fold, with the highest expected value, lost in 92.5%.
5. **Total exposure matters.** Smaller stakes kept the same chance of being ahead and
   much smaller swings (B2, H).
6. **Saving is a meaningful alternative.**
   - Protecting 90% of each week's budget (H) finished ahead in 85% of years even with
     a 5% pricing disadvantage, thanks to the hypothetical interest.
   - Saving everything (E) still had the higher expected result unless the advantage
     was genuine.
   - With fair odds or a pricing disadvantage, keeping or saving beat the median
     prediction year of every strategy (§13).
   - **Under the hypothetical genuine +5% EV this no longer holds for every
     strategy:**

     | Strategy | Median year-end | Compared with keeping (5,000), weekly saving (5,231.48) and the lump sum (5,479.88) |
     |---|---:|---|
     | B | 5,233.28 | above keeping and weekly saving (by under 2 credits); below the lump sum |
     | G | 5,232.30 | above keeping and weekly saving (by under 2 credits); below the lump sum |
     | H | 5,231.69 | above keeping and weekly saving (by 0.21); below the lump sum |
     | B2 | 5,023 | above keeping only |
     | A, C | 0, 4,500 | below all three |

   - The complete conclusion: saving beat the typical prediction year unless the
     predictions carried a genuine advantage. Even then, only the lump sum stayed
     ahead of every median, and the margin over weekly saving was negligible. A
     genuine advantage is hypothetical here (§14.8).

**Suggested introduction.** Introduce **edge** first, as "how much more likely you
think something is than the market does". Then introduce **expected value** as "what
the odds pay on average if your probability is right". Say plainly that both are only
as good as the probability behind them.

Diski 9 remains a free virtual-credit competition, and nothing here encourages
real-money participation.
