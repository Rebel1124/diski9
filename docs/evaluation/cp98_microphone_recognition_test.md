# CP9.8: intended-microphone recognition test (procedure; prepared, NOT authorised to run)

**Purpose:** a recognition-only test of the owner's intended YouTube microphone, using the production recognition vocabulary (the CP9.8 WP-E list) and the accepted CP9.1(b) Test 4 scoring method. Target: **90% of the 58 benchmark target terms recognised**. There is no analytical model call, no speech synthesis, no API-Football call and no conversation. It is not a personality, latency or turn-taking test. It runs only with separate owner authority, after fresh provider readings.

**Status (19 Dec 2026):** Option A approved and prepared offline (spike option `wpe-dynamic`, production export command, export check). The paid test is **not authorised**.

## 1. What it measures (and what it does not)

| Measures | Does not measure |
|---|---|
| Recognition of the 58 benchmark target terms on the 28 accepted phrases, with the production list sent | Lucy's answers, personality or latency |
| The same split by whether each target is in the list sent (the WP-E list leaves some benchmark terms out; §3) | Turn-taking, interruption or endpointing in production Talk (Gate L1) |
| Supplementary generalisation phrases (as in the retest; reported separately) | Integrated production Talk accuracy (§8) |
| WP-E phrases: the analytical vocabulary and the selected match (reported separately) | Conversation cost |

## 2. How Option A works (prepared, offline-validated)

- **Production export** (`src/diski9/lucy/keyterm_export.py`): writes exactly what `keyterms_for(match)` returns (the list a Talk session sends), with its identity:
  - `vocabulary_version`: a digest of the base list, analytical terms, displacement order, limit and name rule;
  - `source_commit`;
  - `terms_sha256`;
  - the match.

  The document's fields are a closed set, so no profile value, credential or other configuration can be included. A stored fixture is resolved exactly as Talk resolves it, but **an unresolvable fixture is an error**. Talk itself falls back to the no-match list; the export never does.
- **Spike option** (`spikes/lucy`): `LUCY_KEYTERM_LIST=wpe-dynamic` with `LUCY_KEYTERM_EXPORT=PATH`. The loader validates:
  - the format, version, list, base list and limit (at most 100);
  - every term: the production name rule, no duplicates, no control characters;
  - the count and the digest;
  - that the match is in the list.

  **A missing or invalid export stops the session; there is no fallback to `football-v2`.** An unknown list or term-set name is now also an error. Previously an unknown list name silently meant `football-v2`.
- **What is sent:** exactly the exported list, in order. The spike does **not** add the owner's name as it usually does, because production never sends it.
- **Scoring:** scorer v2 and the phrases are unchanged. `LUCY_TERM_SET=wpe` runs:
  1. the 28 benchmark phrases;
  2. the 11 supplementary phrases (as in the retest);
  3. 5 WP-E phrases, plus one for the selected match.

  Benchmark records also carry the export digest (`ktd`) and whether the term was in the list (`inl`). WP-E phrases are separate events (`term_wpe`) and are never pooled with the benchmark.
- **Isolation:** the spike imports nothing from production, and production imports nothing from the spike. The export file is the only hand-over.

## 3. Comparability (important for interpreting the result)

The accepted baseline is `football-v2`: 98 terms, including all 58 benchmark targets (55/58 = 94.83%). The WP-E list puts the match and 11 analytical terms first. To stay within 100 terms, it displaces entries from the `DISPLACEABLE` list, and several of those are benchmark targets:

- **No match, or teams already in the base list:** 8 benchmark targets are not in the list (Stamford Bridge, Bologna, Paderborn, Toulouse, Teboho Mokoena, Ronwen Williams, Odegaard, Saka).
- **Each match name not already in the base list** displaces one more. Leeds United v Fulham leaves out 9 (Roma is added).

The test therefore measures the real production list. The summary reports three rates: the 58-term rate (the acceptance figure), the in-list rate and the not-in-list rate. That way a shortfall can be traced to displacement rather than to the microphone. The pre-test check prints exactly which targets are left out for the chosen export.

## 4. Prerequisites

1. Separate owner authority for the paid test, with the session maximum below.
2. Fresh readings: the Deepgram balance and usage, and the LiveKit plan. No Cartesia or OpenAI use.
3. On the Mac:
   - the clean committed candidate (ideally WP-F, CI-green);
   - the spike virtual environment (`spikes/lucy/.venv`);
   - the evaluation football store copy;
   - a quiet room, with the intended microphone at presenting distance.
4. A valid export for the chosen fixture, made from a clean checkout (no `+modified` warning).

## 5. Procedure (once authorised)

1. **Export** (free; read-only; writes one file):
   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.keyterm_export --fixture-id FIXTURE_ID --out ~/Desktop/lucy-wpe-keyterms.json
   ```
   Expect `OK: N terms (...), list wpe-dynamic, vocabulary V, commit C, digest D`. Record V, C and D.
2. **Check** (free):
   ```bash
   cd ~/Desktop/diski9-p9/spikes/lucy && .venv/bin/python scripts/keyterm_export_check.py ~/Desktop/lucy-wpe-keyterms.json
   ```
   Proceed only on `PASS` with no `WARN`. Note the benchmark targets it lists as not in the list.
3. **Terminal 1.** The first command sets a stop US$0.15 above what the spike ledger has already recorded, so the worker ends the session by itself at the authorised maximum:
   ```bash
   cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=wpemic LUCY_TERM_SET=wpe LUCY_KEYTERM_LIST=wpe-dynamic LUCY_KEYTERM_EXPORT=~/Desktop/lucy-wpe-keyterms.json && export LUCY_SPIKE_STOP_USD=$(.venv/bin/python -c "from lucy_spike import budget; print(round(budget.Ledger().basis_usd() + 0.15, 4))") && echo "stop at $LUCY_SPIKE_STOP_USD"
   ```
   ```bash
   .venv/bin/python -m lucy_spike.agent dev
   ```
4. **Terminal 2:**
   ```bash
   cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=wpemic && .venv/bin/python -m lucy_spike.token_server
   ```
5. **Read the phrases.**
   - Open `http://localhost:8765`, choose **Term test, keyterms ON** and start.
   - Read each phrase naturally: about 45 in all (28 benchmark, 11 supplementary, 6 WP-E).
   - Press **Next phrase** only if a phrase stalls for about 2 seconds.
   - When the page says **Term test complete**, end the session straight away: recognition is billed for as long as the microphone streams.
6. **Results** (free):
   ```bash
   .venv/bin/python -m lucy_spike.metrics_log sessions --run wpemic
   ```
   ```bash
   .venv/bin/python -m lucy_spike.metrics_log --run wpemic
   ```
7. Stop both terminals. Open new terminals for anything else: the term-test variables must not carry over, and the Run 4 preflight checks this.

## 6. Cost limit, stopping conditions and reconciliation

- **Estimate:** about 15 minutes of streaming. Deepgram Nova-3 with keyterms costs about US$0.0062 per minute (observed 18 Dec), so about **US$0.09 cash**. Re-check this against current Deepgram pricing and balance before authority is sought.
- **Proposed maximum:** **US$0.15** (the stop above), which allows one restart. No OpenAI, Cartesia or API-Football use; LiveKit is negligible.
- **Ledger:** the test runs in the spike, so it is metered by the **spike's own ledger**, not the production evaluation ledger. `LUCY_SPIKE_STOP_USD` can only lower that ledger's stop. The spend is reported against the CP9.8 programme as a separate line, without writing to the production ledger.
- **Stop at once if:**
  - the export check fails or warns;
  - the worker reports a keyterm export error;
  - the page shows anything other than the term test;
  - any reply or synthesis occurs;
  - the spike stop is reached;
  - the microphone or room changes mid-test.
- **No automatic retry.** A second attempt needs owner approval, and fits within the US$0.15 only if the first stopped early.
- **Reconcile afterwards:** compare the session's Deepgram dashboard usage with the spike ledger (`.venv/bin/python -m lucy_spike.budget reconcile`). Record the cash, the ledger figure and the difference.

## 7. Acceptance

- **Pass:** at least 53 of the 58 benchmark targets recognised (90%), with the WP-E list sent (`term_accuracy_keyterms_on_list_wpe-dynamic`).
- **Reported alongside, but not pass conditions:**
  - the in-list and not-in-list rates;
  - the comparison with the 94.83% `football-v2` baseline (a lower rate is reported explicitly, even when 90% is met);
  - supplementary results;
  - WP-E analytical and match results;
  - misses, classified as partial or absent.
- If a shortfall comes from displaced terms, the remedy is a priority change (an owner decision), not a scorer change.

## 8. Recognition-only versus integrated Talk accuracy

This test isolates the microphone and the vocabulary: scripted phrases, the spike's term scorer and one keyterm list for the whole session. Production Talk adds:
- mid-session keyterm updates on match changes (each one a reconnect);
- the WP-B speech-state gate and transcript consolidation;
- conversational speech;
- Lucy's own audio.

Integrated accuracy is observed in the targeted Talk check and the final rehearsal, not here. The live Talk check should change match mid-session and then check the next utterance (WP-E §12.1).

## 9. Offline validation of the harness (19 Dec 2026)

- **Production export tests:** 10 passed. They cover:
  - the exact production list, with closed fields and no profile or credential;
  - a stored fixture resolved as Talk resolves it, with no fallback;
  - the version identity;
  - no silent overwrite;
  - the round trip through the spike.
- **Spike Option A tests:** 32 passed. The full spike suite passed (423), run in the isolated spike environment with pinned requirements.
- **Mutations:** 16 of 16 caught.
- The export and check commands were dry-run offline with a synthetic match; no provider was called.
