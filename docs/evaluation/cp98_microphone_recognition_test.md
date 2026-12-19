# CP9.8: intended-microphone recognition test (procedure; NOT authorised to run)

**Purpose:** a recognition-only test of the owner's intended YouTube microphone. It checks word-level recognition of football and Diski 9 vocabulary against the target of **90% of target terms recognised**, using the CP9.8 WP-E prioritised keyterm list. There is no model call, no synthesis and no analytical conversation. It is not a personality or latency test. It runs only with separate owner authority and fresh provider readings.

## 1. What it measures (and what it does not)

| Measures | Does not measure |
|---|---|
| Term recognition rate on scripted phrases (target terms recognised / target terms) | Lucy's answers, personality or latency |
| Misses by kind (spelling, split word, substitution) with the spike's scorer | Turn-taking or interruption (Gate L1 Talk) |
| The WP-E list against the accepted `football-v2` baseline (94.83%, 55/58) | Conversation cost (no model, no synthesis) |

## 2. Prerequisite decision for the owner (before any run)

The CP9.1(b) recognition test (Test 4) ran through the isolated spike (`spikes/lucy`: `TermScorer`, `retest_phrases`, `KEYTERM_LIST`). The spike knows only `football-v2` and `benchmark-v1`; production has no recognition-only mode. To test the WP-E list, one of these is needed:

- **Option A (recommended): a small spike option.** `KEYTERM_LIST=wpe-dynamic` reads a list file exported from production (`keyterms_for(match)` written to JSON by a one-line owner command). The spike stays isolated, production imports nothing from it, and the scorer and procedure stay the same as the accepted Test 4. About 1 hour plus tests.
- **Option B: a recognition-only launcher mode in production.** A larger change touching the launcher and the worker; not recommended for CP9.8.

Neither is implemented in WP-E.

## 3. Phrases

- **The accepted Test 4 set:** the 28 `PHRASES` plus the supplementary retest phrases, scored as in CP9.1(b).
- **Plus WP-E terms**, about 12 short phrases using Power, Tempo, "Power edge", estimated goals, Foundation, Balanced, Challenger, "The Diski 9", nine-fold, accumulator and reassessment.
- **Plus the selected match:** its two teams and competition, for one real stored fixture chosen on screen.

Phrases are synthetic and read by the owner. No conversation content is kept: only the scored terms and hit/miss codes, as in Test 4.

## 4. Procedure (once authorised)

1. Fresh provider readings: the Deepgram balance and the LiveKit plan. No Cartesia or OpenAI use.
2. On the Mac: the clean, CI-green integrated candidate (WP-F), the spike environment, and the export of the WP-E list for the chosen fixture.
3. Quiet room, the intended microphone at normal presenting distance, normal speaking pace; headphones optional.
4. Read every phrase once, then the misses once more (the Test 4 retest rule). About 10–15 minutes of audio.
5. The scorer reports term hits, the rate, and misses by kind. Record the rate against 90% and against the 94.83% baseline.
6. Stop; the recognition reservation settles; reconcile.

## 5. Cost and capacity (estimate)

- **Deepgram Nova-3:** about US$0.0062 per minute observed on 18 Dec. 15 minutes is about **US$0.09 cash**, and the ledger with uplift is at most about **US$0.15** (as in the plan).
- **LiveKit:** negligible.
- **OpenAI and Cartesia:** none.
- Fits within the Talk allowance. Needs only Deepgram credit (balance about US$198.77 on 18 Dec).

## 6. Acceptance

- **Pass:** at least 90% of target terms recognised overall.
- Per-category rates (teams, competitions, Diski 9 terms, analytical terms) are reported so any weak category can be addressed with the keyterm priorities. This is not a pass condition.
- A rate below the 94.83% `football-v2` baseline is reported explicitly, even if 90% is met.
