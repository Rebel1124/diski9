# CP9.8 consolidated live acceptance plan (prepared; NOT authorised)

**Purpose:** one plan for every remaining CP9.8 live acceptance requirement, reusing the approved methodology:
- the comprehensive evaluation plan;
- the Gate L1 test card;
- the recognition test (Option A);
- the Stage D live tests;
- the existing scorecards and baselines.

Nothing here runs without separate owner authority, fresh provider readings and the WP-F candidate pushed and CI-green.

**Candidate:** the WP-F integrated candidate (see the WP-F report), after the remote push and GitHub CI are separately authorised.

## 1. Sessions (three, in order)

| # | Session | What it establishes | Proposed cap | Estimated cash |
|---|---|---|---|---|
| 1 | **Recognition-only microphone test** (Option A, isolated spike; `cp98_microphone_recognition_test.md`) | The 58-term benchmark (target 90%), split into in-list and not-in-list; supplementary and WP-E phrases reported separately; the intended YouTube microphone | **US$0.15** (spike ledger) | about US$0.09 |
| 2 | **Targeted Talk check** (production; Gate L1 test card v2, plus Stage D) | Turn-taking, held questions, additions before audio, interruptions, acknowledgements, latency; captions; a match change mid-session followed at once by a new utterance (WP-E); verbal confirmation and announcements (§3); personality observations (§4) | **US$3.00** session (proposed; within the US$10.00 Talk allowance) | about US$2.1–2.9 (the targeted check about US$1.5–2.0, plus Stage D about US$0.6–0.9) |
| 3 | **Final integrated rehearsal** (Chat, then Talk; natural conversation) | Natural football conversation and longer arguments; collaborative judgement; portfolio analysis (read-only); personality scorecards; switching between text and voice; full reconciliation | **US$4.00** (proposed) | about US$3–4 |
| | **Total** | | **US$7.15** | **about US$5.2–7.0** (estimates, to be verified) |

**Order:**
- Session 1 can run first (cheapest, recognition only).
- Session 2 should run after Cartesia's 3 January reset unless the fresh reading shows enough credits.
- Session 3 runs only after sessions 1 and 2 are reviewed.

**No separate paid personality exercise** (§4).

## 2. Acceptance targets and baselines (unchanged)

| Measure | Baseline | Target |
|---|---|---|
| First audible response after the owner stops | earlier sessions | about 2 s (P9-CP91B latency exception and D2 measures, by turn type) |
| Interruption (playback stops) | earlier sessions | about 0.5 s |
| Initial questions with additions before audio | 9 of 17 (53%) | **≤ 15%** |
| Cumulative-transcript extra turns | ≥ 3 | 0 |
| Clean commit delay | median 0.74 s | no regression |
| Orb changes during one utterance | 8 | ≤ 2 |
| Recognition (benchmark, intended microphone) | 94.83% (`football-v2`, MacBook) | **≥ 90%** (58 terms) |
| Chat scorecard | 3.33 over 15 (3.43 over 14) | owner judgement; improvement expected after WP-D |
| Talk scorecard | 3.57 | owner judgement |

## 3. Stage D scenarios (inside session 2; `cp98_stage_d_live_tests.md`)

1. **Natural research request** ("Lucy, could you do some research on this match?"): an offer and a read-back, no spending. Check the wording, the reservation (US$0.78 reserved; the actual charge is usually lower), the card, and the clarification when another match is named.
2. **Ordinary agreement** ("yes", "go on", "do it") with the offer pending: nothing starts.
3. **Near-miss and negation:** "confirm the research" gets the reminder; "don't confirm research" gets an acknowledgement with no invitation to confirm.
4. **Cancellation:** "cancel research" withdraws the offer; the card shows Cancelled; a later "confirm research" says it was cancelled.
5. **Interrupted read-back** (after the first exchange; the first reply's 3-second echo warm-up cannot be interrupted): the offer stays screen-only.
6. **Match change before confirmation:** the offer no longer applies.
7. **Expired window** (wait 3 minutes after a read-back): refused; the screen still works until the offer's expiry.
8. **Reassessment confirmed by voice** (paid: US$0.085 reserved): the outcome is said only after the server's answer; the completion is announced after a pause.
9. **Research confirmed by voice** (paid, **once**: US$0.775 reserved, about US$0.35 typical): announced when complete, never over speech; then ask "Is the research finished?"
10. **Duplicate** after it started: "already confirmed"; nothing new.

Scenarios 1–7 and 10 need no research run. Run research exactly once.

## 4. Personality and analytical quality (folded in)

**Observed during sessions 2 and 3, scored on the existing scorecard (warmth, humour, personalisation, disagreement, reconsideration):**
- the varied forms of address, never the name by default;
- reciprocal affection and teasing;
- warmth kept through analysis;
- contextual humour and banter;
- confident disagreement and willingness to reconsider a reasonable subjective argument;
- longer football arguments.

**Portfolio:** existing read-only analysis of Foundation, Balanced and Challenger (no enhancements and no writes), tested with two or three portfolio questions in session 3.

**Boundaries also observed:**
- acceptance and Your View stay click-only;
- no portfolio, selection, stake or submission change;
- no user-initiated API-Football call.

## 5. Stopping conditions (all sessions)

**Stop at once if:**
- anything paid starts without the exact phrase or a click;
- Lucy claims an outcome the screen does not show;
- she speaks over the owner;
- spending reaches the session cap;
- a provider reports an error repeatedly;
- the microphone or room changes mid-test (session 1);
- private profile content appears anywhere it should not.

**No automatic retry of anything paid.**

## 6. Reconciliation (after each session)

- **Ledger:** the ledger `reconcile` against OpenAI usage (line items, to close the US$0.054–0.074 provider gap), Deepgram, Cartesia (characters) and LiveKit.
- **Research and reassessment:** each reservation and its settlement, separately.
- **Spike (session 1):** the spike ledger (`lucy_spike.budget reconcile`), reported as its **own line in the programme total**. It is not in the production ledger, so it must be added by hand to the programme figure.
- **Recording:** cash, ledger and the difference for each provider.
