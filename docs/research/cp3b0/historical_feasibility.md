# CP3B-0 historical feasibility memo

**Phase 8 CP3B-0, research only (29 Nov 2026).** As approved, this is a feasibility
assessment only. No historical replay was run, no protected database was accessed,
no provider request was made, no data was purchased and no ingestion was added.

## Question

Does the existing data inventory support a meaningful historical test of the
diversification findings? Such a test needs, for each past week:
- nine A3-valid selections chosen using only information available at selection time;
- the **timestamped pre-match odds** actually available then;
- the match results.

## Inventory (from the repository and earlier research records)

| Source | What it holds | Usable for a historical test? |
|---|---|---|
| **Historical bookmaker odds** | Never backfilled. Recorded as unavailable in `weekly_challenge_risk_structure.md` and `weekly_challenge_bucket_review.md`. | No. This is the decisive gap. |
| **Real pre-weekend pool snapshot** (`docs/research/weekly_challenge_risk/pool_fortnight.json`, 17 Nov 2026) | Consensus odds and model probabilities for one fortnight's fixtures. | A single week only. It illustrates one real portfolio but supports no time series. |
| **Odds-trial captures** (`monitoring/odds_trial/`, EPL 15–21 Nov 2026, PSL 15–27 Nov 2026; replayed in `docs/research/phase8_cp3ar/odds_trial_replay.json`) | Timestamped quotes for about two weeks in two leagues. | No. At most one or two weekly portfolios, too few for any recovery or annual statistic. |
| **Phase 6A 49-week proxy** (Aug 2025 – Nov 2026, 6 leagues) | Point-in-time Goal Model 1.0 forecasts mapped to market scale, with proxy odds = average market return ÷ probability; settled on real scores. | Not as validation. Its odds are *estimated*, not observed, and the payouts embed the same pricing assumption this study varies. Replaying it was explicitly excluded. |
| **D-29 weekly research collector** (`weekly_pool_collection_proposal.md`) | Designed to capture each Thursday's pool (odds, model probabilities, results). | It needs hosted scheduling (paused Phase 6, Phase 10). No multi-week archive has accumulated. |
| **Match results** | Available for past fixtures in the local football store. | Results alone, without contemporaneous odds, cannot price accumulators. |

## Assessment

1. **Observed prices are the binding constraint.** The research question turns on
   pricing (the compounded disadvantage) and on the frequency of rare joint outcomes.
   A historical test must use the odds actually offered at selection time.
2. **Sample size.** Even with perfect data:
   - one year is about 50 weekly portfolios;
   - the illustrative nine-fold wins about once in 650 weeks;
   - a nine-fold frequency or an annual distribution would therefore need many years
     of weekly data.
3. **Selection behaviour.** A historical test also needs a rule for which nine picks a
   participant would have chosen each week. Any such rule is an assumption that a
   simulation already states explicitly.

**Conclusion.** The existing inventory **does not support a meaningful historical
validation** for the MVP. The theoretical and simulated study (exact enumeration plus
Monte Carlo) is sufficient for the educational purpose, provided its limitations are
communicated:
- assumed probabilities;
- illustrative uniform pricing;
- stylised dependence;
- no observed history.

## What would make a historical test possible later (not proposed now)

- **Weekly collection over at least one season.** The D-29 research collector, once
  operating under hosted scheduling, would record timestamped consensus odds and
  results for real A3 pools.
- **Prerequisites.** It would need the hosted deployment and scheduler (Phase 6
  resumption, Phase 10) and live provider access within approved budgets. Each needs
  its own authorisation.
- **What it could support.** Even one season would support only frequency checks
  (bucket win rates against implied probabilities, any-payout and recovery rates).
  The rare-event and annual comparisons would remain simulation-based.
