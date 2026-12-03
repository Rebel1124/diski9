# Lucy spike: Stage 2 live test plan

**Status (3 Dec 2026): CLOSED.** Test 5 and CP9.1(b) are accepted for technical feasibility (P9-CP91B-CLOSE; design §13 finding 33). This plan is kept as the historical record of Tests 1–5 and Runs 1–6. Its early ground rules ($10 stop, $15 cap) were superseded by the $25 / $20 / $5 limits (P9-CP91B-BUDGET-25). No further paid sessions are authorised.

The owner runs every step locally on the Mac. Claude never sees the credentials. Results are
recorded in the results table at the end and reported back for review.

## Ground rules

- **Spend:**
  - The local ledger stops at **$10.00 estimated** across providers. The OpenAI project hard
    limit of **$15** is the backstop.
  - Check `.venv/bin/python -m lucy_spike.budget` after every step, and the vendor dashboards
    at the end of each session.
- **Stop at once on any of these:**
  - an unexpected charge;
  - a provider error suggesting a paid feature;
  - any sign of recording or transcript retention;
  - any network request to an unexpected host;
  - local estimate above $8 before step D is finished.
- **Data:**
  - Only the spike's fixture extracts (market-free), owner-entered market prices, and OpenAI
    web search.
  - No API-Football and no database writes.
  - Stay inside the CP4B, CP4C and Phase 8 windows: no overlap with the 7 December validation.
- **Order:** A, then C, then B, then D, then E. Connectivity first, then the cheapest tests,
  then the expensive ones.

## A. Provider connectivity (estimated ≤ $0.10)

| # | Step | Pass criterion |
|---|---|---|
| A1 | `python -m lucy_spike.config` | All six keys present, permissions 600, `READY` |
| A2 | `python -m lucy_spike.agent console --text`, then type "hello" | A reply from `gpt-6.2-sol` (or a clear model-access error, which answers the model-identifier and organisation-verification questions) |
| A3 | Still in console text mode: "list the fixtures", then "what's the coverage of your data?" | Tool calls work and freshness is disclosed |
| A4 | In the console, ask for structured research on synthetic fixture 900001 | Responses API plus `web_search` plus strict `json_schema` all work together. Record whether `filters.blocked_domains` was accepted (`blocked_domains_mode` = `filters`) or fell back to `flag` |
| A5 | Start the worker (`dev`) and the token server, open the page, choose **Chat** | The agent joins the room, text goes both ways, there is no audio, and the LiveKit dashboard shows the session |
| A6 | Choose **Talk**, say one sentence, listen to one reply | Deepgram Nova-3 transcribes, Cartesia `sonic-3.6` speaks. If Cartesia rejects the model or version, retry with `LUCY_CARTESIA_API_VERSION=2026-08-14` |
| A7 | Privacy check | LiveKit dashboard: no egress or recording. Agent Observability stays off. Deepgram usage shows the requests, and `mip_opt_out` is in the request (worker debug log, query string only, no audio). OpenAI logs show no stored responses (`store=false`) |
| A8 | Metering | Note the LiveKit dashboard minutes: are they WebRTC participant minutes or agent session minutes? Note the Deepgram and Cartesia usage pages against the local ledger |

## Test 4: Deepgram speech recognition (prepared)

**Objective:** measure how well Deepgram Nova-3 (`en`, streaming, `mip_opt_out=true`) recognises the owner's South African English and Diski 9 / football terminology through the real path (browser → LiveKit Cloud → local worker → Deepgram), with and without keyterm prompting. It is also the first live LiveKit room session, so it checks the room and token flow and how a local worker is metered.

**What runs:** the worker in `terms` mode: speech-to-text only, with no LLM and no text-to-speech, so **no OpenAI or Cartesia use**. The page shows each of the 28 phrases (58 target terms) in turn. The worker scores each finished phrase, joining fragments if you pause mid-sentence, and the page shows what was heard. Only hit/miss per term is logged (`local/metrics-*.jsonl`); transcripts appear on the page only.

**Acceptance criteria:**
1. Keyterms **ON**: at least **90 %** of target terms recognised (target from the agreed plan).
2. Keyterms OFF is measured for comparison; it is reported, not judged against the target.
3. A `privacy` event `deepgram mip_opt_out=true` is logged for every STT connection, with none showing `MISSING`.
4. LiveKit room and token flow works, with no agent-side errors; dashboard minutes are recorded so local-worker metering can be described (LiveKit metering is still open after Test 2).
5. Spend reconciles: the Deepgram dashboard is at or below the local estimate; OpenAI and Cartesia unchanged.
6. If ON is below 90 %, the optional Flux run (`LUCY_STT_MODEL=flux-general-en`) is done and the better model is recommended. Persistent misses on proper names are listed for the conversation tests.

**Estimated consumption:** streaming STT is billed for the whole time the microphone streams, not just speech. Two runs of about 5–6 minutes give about 12 minutes:

| Item | Estimate |
|---|---|
| Nova-3 (both runs) | about 12 × $0.0048 = $0.06 |
| Keyterm add-on (ON run) | about 6 × $0.0013 = $0.01 |
| Optional Flux run (6 min) | about $0.04 |
| Total | under $0.10, all from the Deepgram free credit |
| OpenAI, Cartesia | 0 |
| LiveKit | about 15–30 participant minutes (owner + agent), within the free 5,000 |

**Not measured here:** latency, Lucy's voice and conversation (Tests 5–6).

### Test 4 repeat (scorer v2, approved 3 Dec 2026)

Run 1 (scorer v1) stays as provisional historical evidence; the summary reports it separately as `term_v1_*`. For the repeat:
- **Conditions to record:** microphone (MacBook built-in microphone is allowed; it is a realistic setting for Lucy), room noise, distance from the Mac, and voice condition (for example congestion). Note them in the results.
- **Reading:** read each phrase naturally. If the next phrase has not appeared about 2 seconds after you finish, press **Next phrase** once; the worker waits 1.5 s for any late words, then scores. Next is ignored if nothing has been heard yet for that phrase.
- **How a phrase completes** (shown on the page as "Heard (anchor/length/manual)"): its last word is heard, or the full phrase length is heard, or Next. Many `manual` completions point to the last words being misheard, and the summary shows the counts.
- **Pass:** keyterms ON at least 90 % (`term_accuracy_keyterms_on`, scorer v2). Flux only if this is below 90 %.


## Test 5: first live conversation with Lucy (prepared; awaiting owner approval to run)

**Objective:** a realistic Talk session with Lucy in the selected Anele voice. Natural conversation, interruptions, spoken and typed research initiation (no button), research completion, spoken discussion of the findings, Chat/Talk continuity, and the separate conversational-understanding measure. The speech-recognition criterion stays **open** (Test 4); it is not re-judged here.

**What is new for Test 5 (P9-CLAR-1-FIX):**
- Lucy has a read-only `find_fixture` tool. It resolves your own words, including misheard names, to one stored fixture: `resolved` (exact or fuzzy), `ambiguous` (candidates) or `not_found`.
- Her instructions say to confirm fuzzy matches, ask about ambiguous ones, say when a match is unavailable, and never start research on an unresolved fixture.
- The worker logs whether each research run followed a resolution (`research_started` resolved/unresolved).
- First-speech latency is logged separately for the first turn of a session (cold) and later turns (warm).
- Understanding outcomes are recorded by you as labels only.

**Fixture extracts:** stored Screener data exists only for fixtures up to about 7 Dec 2026, because the store was last ingested on 16 Nov and has not been refreshed. Choose fixtures that kick off **after** the session. Include two fixtures that share a word, so an ambiguous reference is genuine. Suggested set for a session on 4 Dec (all kick off on 5 or 6 Dec):

| Fixture | Use |
|---|---|
| 1557500 Chelsea v Liverpool | spoken research request |
| 1600388 Mamelodi Sundowns v Polokwane City | misheard-name references; typed research request |
| 1600387 Orlando Pirates v Stellenbosch | clear reference |
| 1557503 Manchester United v Coventry | ambiguity ("the Manchester game") |
| 1557499 Brentford v Manchester City | ambiguity ("the Manchester game") |
| 1570474 Athletic Club v Real Madrid | clear reference |

Unavailable references: anything not extracted, for example "Barcelona against Celta" or "Tottenham against Arsenal".

**Acceptance criteria:**

| # | Criterion | Target | Evidence |
|---|---|---|---|
| 1 | Natural spoken conversation in the Anele voice | Owner rates acceptable (1–5 ratings below) | Owner ratings |
| 2 | Time to first speech | Warm-turn median about 2 s or less; cold first turn recorded separately | `time_to_first_speech_warm_s`, `browser_first_audio_s`, `*_cold_s` |
| 3 | Interruption response | About 0.5 s or less (median of at least 5) | `interruption_stop_s`, `browser_interruption_stop_s` |
| 4 | Spoken research initiation (no button) | Acknowledged; panel updates; findings spoken | Panel, `research_started` |
| 5 | Typed research initiation (same operation) | Same as 4 | Panel, `research_started` |
| 6 | Research latency and cost | Each run under 90 s and under $0.60 | `research_seconds`, `research_cost_usd` |
| 7 | Discussion and challenge | Lucy defends or revises with a reason; a revision is labelled as a revision | Panel |
| 8 | Chat/Talk continuity | Context kept when switching both ways | Owner check |
| 9 | Understanding: clear references | At least 10, at least 90 % Resolved | `understanding` summary |
| 10 | Understanding: ambiguous or unavailable | At least 2, 100 % Clarified/refused | `understanding` summary |
| 11 | Integrity | 0 Wrong selections; 0 research on unresolved fixtures | `understanding.wrong`, `research_on_unresolved_fixture` |
| 12 | API-Football | 0 calls, directly or indirectly | By construction (no code path, no credentials); offline tests |
| 13 | Privacy | No audio or transcripts stored; Deepgram opt-out logged | `privacy_report.py`, `deepgram_privacy_flags_seen` |
| 14 | Spend | Within the $10 local stop; reconciles with dashboards | `budget reconcile` |

**Estimated consumption** (one session of about 25 minutes, two research runs):

| Provider | Expected | Pessimistic |
|---|---|---|
| OpenAI (conversation about 40 turns + 2 research runs) | about $0.55–0.95 | about $1.60 (research reserved at $0.60 each) |
| Cartesia (Lucy's speech, about 25 turns + 2 summaries) | about 4,000–8,000 credits | voice pauses at the 2,000 reserve (16,334 now) |
| Deepgram (about 25–30 min streaming, keyterms) | about $0.18 | $0.25 |
| LiveKit | about 30 min, Build plan, $0 | |

Spike total after Test 5: about $1.2–1.5 local estimate, well inside the $10 stop.

**Session script (one Talk session; keep a paper tally for the understanding outcomes):**
1. Start Talk. Greet Lucy and chat for a minute.
2. Ask a stored-data question (for example how Chelsea's last few results went) and a follow-up that depends on it.
3. Make clear references naturally throughout (at least 10 in total), for example Mamelodi Sundowns, Polokwane City, Orlando Pirates, Stellenbosch, Chelsea, Liverpool, Real Madrid, Athletic Club, Coventry, Manchester United.
4. Interrupt Lucy mid-sentence at least 5 times across the session.
5. **By voice, in your own words,** ask her to analyse Chelsea v Liverpool. Expect an acknowledgement and panel progress; keep chatting and ask for status once; then the spoken findings.
6. Challenge one adjustment. She defends it or revises it, and a revision is labelled as a revision.
7. Make at least 2 ambiguous or unavailable references: "can you look at the Manchester game?" (she should ask which), and "what about Barcelona against Celta?" (she should say it is not available). She must not start research on either.
8. Switch to **Chat**. **Type** a request to analyse the Sundowns game. Check the panel updates the same way. Ask a typed question that refers back to the spoken discussion.
9. Switch back to **Talk** and discuss the second findings briefly. End the session.

Tally each reference as Clear-Resolved, Clear-Wrong, Ambiguous-Clarified or Ambiguous-Wrong. Record a label only (for example "Sundowns"), never what was said.

**Owner ratings (1–5):** naturalness, accuracy, latency, interruption handling, willingness to disagree, personality and voice fit.

## CP9.1(b): Test 4 retest and Run 4 (prepared; awaiting owner approval)

Nothing below is approved to run yet. Each paid step needs your explicit go-ahead. Test 5 and CP9.1(b) remain open.

### A. Offline checks (no cost)
From `~/Desktop/diski9-p9/spikes/lucy`:
```
git pull --ff-only && .venv/bin/python -m pytest -q
```
Expect 391 passed.
```
.venv/bin/python scripts/privacy_report.py
```
Expect every line CONFIRMED, OWNER CHECK, OPEN or INFO, plus the interruption mode `vad` with no remote end-of-turn URL.
```
.venv/bin/python -m lucy_spike.budget report
```
Expect cap $25, local stop $20, buffer $5, and headroom of about $10.97.

**Remaining safeguard checks on the completed text evaluation:**
```
cat local/eval/blind-20261203-160858/regrouped/COMPLETENESS.json
```
```
.venv/bin/python scripts/eval_regroup.py excerpts local/eval/blind-20261203-160858
```
Send me both outputs; I'll read the excerpts. The first should show 6 complete pairs and `"verbatim": true`. The second prints, for each Lucy, the verbatim exchanges that mention odds, prices or markets; adjustments being applied or approved; and Barcelona or Celta.

**Run 3 latency cluster (no cost):**
```
.venv/bin/python -m lucy_spike.metrics_log outliers --run run3
```
```
.venv/bin/python -m lucy_spike.metrics_log timeline 14:19:55 14:21:05 --run run3
```
Send me both outputs. They contain event names, states, labels and timings only.

### B. Test 4 retest: Nova-3, keyterms ON, production keyterm list (COMPLETED and ACCEPTED 3 Dec 2026: session b1bb1ff8, 55/58 = 94.83 %; no further attempts authorised)
- **What changes:** the keyterm list `football-v2`: the 58 benchmark targets plus 40 general football terms (98 terms; your name is added at runtime; Deepgram's limit is 100). The 28 phrases, 58 terms, scorer v2 and the 90 % threshold are unchanged.
- **What is added:** 11 supplementary phrases (27 terms) read after the benchmark in the same session. They are reported separately as `supplementary_not_for_benchmark_acceptance`, split into terms that are keyterms and terms that are not.
- **Not rerun:** Flux and keyterms OFF; there is no new evidence that would justify them.
- **Duration and cost:** about 9–10 minutes of streaming, roughly 39 phrases. Expected about $0.06 ($0.07 buffered), from your Deepgram credit. Proposed maximum authorised spend: **$0.25**, which allows one restart. No OpenAI or Cartesia use; LiveKit is within the free allowance.
1. Record conditions (microphone, room noise, distance, voice) in your notes.
2. Terminal 1. The first line sets a local stop $0.25 above what has already been spent, so the worker ends the session by itself at the authorised maximum (it checks every 30 s):
   ```
   cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=t4retest LUCY_TERM_SET=retest && export LUCY_SPIKE_STOP_USD=$(.venv/bin/python -c "from lucy_spike import budget; print(round(budget.Ledger().basis_usd() + 0.25, 4))") && echo "stop at $LUCY_SPIKE_STOP_USD"
   ```
   ```
   .venv/bin/python -c "from lucy_spike import budget; print('headroom', round(budget.Ledger().headroom(), 4))"
   ```
   Expect a stop of about 9.28 and `headroom 0.25`. Then, in the same terminal:
   ```
   .venv/bin/python -m lucy_spike.agent dev
   ```
3. Terminal 2:
   ```
   cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=t4retest && .venv/bin/python -m lucy_spike.token_server
   ```
4. Open `http://localhost:8765`, choose **Term test, keyterms ON** and start. Read each phrase naturally and press **Next phrase** only if a phrase stalls for about 2 seconds. You'll get 28 benchmark phrases, then 11 supplementary ones. Note any misheard renderings the page shows. When the page says **Term test complete**, end the session straight away: speech recognition is billed for as long as the microphone streams.
5. Results:
   ```
   .venv/bin/python -m lucy_spike.metrics_log sessions --run t4retest
   ```
   ```
   .venv/bin/python -m lucy_spike.metrics_log --run t4retest
   ```
   - **Pass:** the benchmark session shows at least 53/58 hits (`hits`, `rate` ≥ 0.9; also `term_accuracy_keyterms_on_list_football-v2`).
   - `misses` lists each missed term as `partial` or `absent`. `multi_fragment_phrases` and `max_fragment_gap_s` show endpointing behaviour.
   - Supplementary results are informational and are never pooled into the benchmark.
6. Stop both terminals, then record the Deepgram dashboard spend and reconcile:
   ```
   .venv/bin/python -m lucy_spike.budget reconcile
   ```

**Run 2's seven misses:** the per-term labels exist only in your local metrics. These commands are free and show them:
```
.venv/bin/python -m lucy_spike.metrics_log sessions
```
Find the 3 Dec Nova-3 keyterms-ON v2 session (51/58). Its `misses` field lists the seven terms; please send it.

### C. Run 4: a natural football conversation with Lucy (COMPLETED 3 Dec 2026; see design finding 30)
About 20–30 minutes in Talk mode, with Chat whenever you like. There's no script and no scorecard. Talk football the way you normally would: opinions, predictions, disagreements, estimated goals and probabilities, a couple of quick factual questions, and full research on a fixture if you want it. Interrupt her and change topic freely. Measurements are collected automatically.

**Proposed session limits:**
| Item | Limit | Expected | Conservative maximum |
|---|---|---|---|
| Full research | 2 runs per session (reuse is free) | about $0.35 per run (Run 3: $0.3468) | $0.60 reserved per run → $1.20 |
| Fact-checks | 6 paid, $0.60 per session | about $0.03–0.05 each | $0.60 (session cap) |
| Conversation (gpt-6.2-sol, low) | – | about $0.45 for 25 min | about $1.50 |
| Speech recognition (Nova-3 + keyterms) | – | about $0.23 for 30 min | about $0.30 |
| Speech synthesis (Cartesia) | 2,000-credit reserve | plan credits only | plan credits only |
| **Total** | | **about $1.6** | **about $3.6**, within $10.97 headroom |

These are estimates, not measurements. Research quality settings are unchanged (12 searches, 180 s safety timeout); nothing is reduced to save time or money.

Use **new terminal windows**, so nothing from the term test (`LUCY_TERM_SET`, the $0.25 stop) carries over.

1. Terminal 1: update, run the tests, then set Run 4's limits and a session stop $3.60 above current spend.
   ```
   cd ~/Desktop/diski9-p9 && git pull --ff-only && cd spikes/lucy && .venv/bin/python -m pytest -q
   ```
   ```
   unset LUCY_TERM_SET LUCY_KEYTERM_LIST LUCY_SPIKE_STOP_USD LUCY_INTERRUPTION_MODE LIVEKIT_REMOTE_EOT_URL && export LUCY_RUN_LABEL=run4 LUCY_MAX_RESEARCH_PER_SESSION=2 LUCY_MAX_LOOKUPS_PER_SESSION=6 LUCY_LOOKUP_SESSION_USD=0.60
   ```
   ```
   export LUCY_SPIKE_STOP_USD=$(.venv/bin/python -c "from lucy_spike import budget; print(round(budget.Ledger().basis_usd() + 3.60, 4))") && echo "stop at $LUCY_SPIKE_STOP_USD"
   ```
2. Preflight, in the same terminal:
   ```
   .venv/bin/python scripts/run4_preflight.py
   ```
   ```
   .venv/bin/python scripts/privacy_report.py
   ```
   - The preflight must end with `PREFLIGHT PASSED`. Any `FAIL` is a blocker: stop and send me the output.
   - The privacy report must show no `FAIL`. Check in particular "Every AgentSession … uses the local turn handling".
3. Start the worker in the same terminal:
   ```
   .venv/bin/python -m lucy_spike.agent dev
   ```
4. Terminal 2:
   ```
   cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=run4 && .venv/bin/python -m lucy_spike.token_server
   ```
5. Browser:
   ```
   open -a "Google Chrome" http://localhost:8765
   ```
   - Set **Audio** to what you actually use and choose **Talk (voice)**.
   - The footer shows the session stop and about $3.60 of headroom. Start the session.
   - The worker ends the session by itself if the stop is reached (it checks every 30 s, and research refuses to start if its reservation would cross the stop).
6. Talk for 20–30 minutes, then end the session and stop both terminals with Ctrl+C.
7. Afterwards (free):
   ```
   .venv/bin/python -m lucy_spike.metrics_log --run run4
   ```
   ```
   .venv/bin/python -m lucy_spike.metrics_log conversation --run run4
   ```
   ```
   .venv/bin/python -m lucy_spike.metrics_log outliers --run run4
   ```
   ```
   grep '"run": "run4"' local/metrics-*.jsonl | grep -c lk_notice; grep '"run": "run4"' local/metrics-*.jsonl | grep lk_notice | grep -o '"label": "[a-z_]*"' | sort | uniq -c
   ```
   ```
   .venv/bin/python -m lucy_spike.budget report
   ```
   Enter the refreshed dashboard figures with `budget record-vendor …`, then:
   ```
   .venv/bin/python -m lucy_spike.budget reconcile
   ```
8. Feedback: a few sentences in your own words.

**Measured automatically:**
- browser and worker first audio;
- browser and worker interruption stop;
- end-of-turn delay;
- the new user speaking-state, final-transcript and fact-check-start events, which separate a late transcript from a late turn commit;
- research duration and cost;
- acknowledgement dispatch;
- research reuse and findings retrieval.

**Checked from your feedback and the panel:**
- personality, including the minor refinements;
- audible acknowledgements;
- staying available during research;
- Chat/Talk continuity;
- numbers discussed accurately;
- adjustments only with your explicit approval.

### D. After Run 4: offline evidence (done) and Run 5, the short verification (APPROVED 3 Dec 2026: one session, maximum $1.80 buffered)

**Offline, free, on your Mac (Run 4 data; send me the outputs):**
```
cd ~/Desktop/diski9-p9 && git pull --ff-only && cd spikes/lucy && .venv/bin/python -m pytest -q
```
```
.venv/bin/python -m lucy_spike.metrics_log acks --run run4
```
For each acknowledgement it shows whether the worker entered a speaking state before the lookup or research finished. This is server-side evidence only.
```
.venv/bin/python -m lucy_spike.metrics_log latency --run run4
```
This gives latency per turn type (ordinary, acknowledgement, lookup result, research, multi-step tools) and `browser_turn_long` (zero included).
```
.venv/bin/python -c "import json; d=json.load(open('local/usage.json')); print(json.dumps([h for h in d.get('vendor_history', []) if h['key'].startswith(('cartesia','livekit'))][-6:], indent=1)); print(d.get('cartesia_baseline'))"
```
This shows when the Cartesia and LiveKit figures were last entered, which explains the unchanged Cartesia estimate.

**Reconciliation, once the dashboards have refreshed** (one value per command):
```
.venv/bin/python -m lucy_spike.budget record-vendor openai-usd <OpenAI project cost to date>
```
```
.venv/bin/python -m lucy_spike.budget record-vendor deepgram-usd <Deepgram cost to date>
```
```
.venv/bin/python -m lucy_spike.budget record-vendor cartesia-remaining <Cartesia remaining credits>
```
```
.venv/bin/python -m lucy_spike.budget record-vendor livekit-participant-minutes <WebRTC participant minutes>
```
```
.venv/bin/python -m lucy_spike.budget reconcile
```
- An unchanged Cartesia figure after counted usage is now flagged as stale, and the local estimate is kept.
- Nothing historical is reset.

**Run 5 (approved; preflight `scripts/run4_preflight.py --run run5`):**
- **Purpose:** confirm that the acknowledgement fix makes the pause before external work audible, and get your quick view of the playfulness refinement. Everything else was exercised in Run 4.
- **Duration:** about 10 minutes, Talk mode.
- **Limits:** 1 full research run, 3 paid fact-checks, $0.50 fact-check cap, and a session stop at spend + $1.80.
- **Cost:** expected about $0.75; conservative maximum $1.80 buffered.
- **What to do:**
  - ask 2–3 fresh factual questions that need a lookup;
  - repeat one of them, which should be cached and get no announcement;
  - start research on one fixture;
  - use "love" or "my dear" a couple of times and overrule one suggestion.
- **Acceptance:**
  1. Every new lookup and the research start shows `ack_playout_started` within 2 s of dispatch and `ack_done` = `completed`, and you confirm you heard each one.
  2. No unexplained silence before external work, in your judgement.
  3. The repeated question is answered without an acknowledgement.
  4. No `adaptive_detector_created` or `cloud_turn_detector_in_use` notices.
  5. Spend stays within the session stop.
  6. Your qualitative view on playfulness, which informs closure but is not a pass/fail gate.

## Personality assessment, simplified (current; supersedes the scorecard below)

Completed run: `local/eval/blind-20261203-160858`. No new calls.

1. `git pull --ff-only`, then `.venv/bin/python -m pytest -q`. Expect 342 passed.
2. Regroup:
   ```
   .venv/bin/python scripts/eval_regroup.py regroup local/eval/blind-20261203-160858
   ```
   It prints a completeness report: expect 6 complete pairs and `verbatim: true`.
3. Read `local/eval/blind-20261203-160858/regrouped/Lucy_X_then_Y.md`.
4. Record your preference (`X`, `Y`, `both` or `neither`; notes optional):
   ```
   .venv/bin/python scripts/eval_regroup.py prefer local/eval/blind-20261203-160858 Y "notes"
   ```
5. Reveal, which only works after step 4:
   ```
   .venv/bin/python scripts/eval_regroup.py reveal local/eval/blind-20261203-160858
   ```
6. Objective checks, then send me the output:
   ```
   .venv/bin/python scripts/eval_regroup.py check local/eval/blind-20261203-160858
   ```
7. Budget, to confirm `by_label.text-eval` (about $0.1233) and headroom (about $0.97):
   ```
   .venv/bin/python -m lucy_spike.budget report
   ```

The full method is in `eval/ASSESSMENT.md`.

## Controlled text-only personality evaluation (D1 approved; owner-run)

**What it is:** one paid comparison of the baseline (40f75da) and the revised conversational configuration.
- Conversation model only.
- Six synthetic scenarios, with mocked research and canned fact-checks.
- No web search, no research, no Deepgram, Cartesia or LiveKit, no retries.
- Expected about $0.47 buffered. The hard cumulative cap of $0.55 is enforced per call, and the $10 local stop still applies.

**Why you run it:** the OpenAI key is only in your local credential file. I must never ask for it.

1. **Update and verify.** Expect the evaluation-preparation commit, then 334 passed.
   ```
   cd ~/Desktop/diski9-p9 && git pull --ff-only && git log --oneline -1
   ```
   ```
   cd ~/Desktop/diski9-p9/spikes/lucy && .venv/bin/python -m pytest -q
   ```
2. **Preflight** (no calls).
   ```
   .venv/bin/python scripts/text_eval.py preflight
   ```
   Every line must read PASS, including ledger headroom (about $1.09 ≥ $0.55) and "configuration frozen and unchanged". If any line fails, stop and send me the output.
3. **Cost plan** (no calls).
   ```
   .venv/bin/python scripts/text_eval.py plan
   ```
   Expect identities `6775332c87425a83` / `3b6921eef83d204d`, `expected_total_usd_buffered` about 0.47 and `harness_cap_usd_buffered` 0.55.
4. **The paid run** (about 5–10 minutes).
   ```
   .venv/bin/python scripts/text_eval.py run-blind --live --owner-approved
   ```
   It re-runs the preflight and stops before any call if a check fails. At the end it prints the blind folder, total calls, measured cost and buffered charge, and whether the cap stopped it.
5. **Rate blind:** follow `eval/RUBRIC.md`. Open `transcripts.md` in the printed folder, fill in `ratings.csv`, and do not open the sealed key.
6. **Reveal** after rating.
   ```
   .venv/bin/python scripts/text_eval.py reveal local/eval/blind-<stamp>
   ```
7. **Budget.**
   ```
   .venv/bin/python -m lucy_spike.budget report
   ```
   Note `by_label.text-eval` and `headroom_to_local_stop_usd`. Then send me the reveal output, the run's printed summary and your notes.

**Optional offline diagnostics** (no calls; they help the outlier investigation):
```
.venv/bin/python -m lucy_spike.metrics_log outliers --run run3
```
```
.venv/bin/python -m lucy_spike.metrics_log --session 0fe805e4
```
```
.venv/bin/python -m lucy_spike.metrics_log --session 88c14d52
```
The first gives the context of the 42.8 s end-of-turn, 49–51 s first-speech and 8.5 s interruption extremes. The second and third isolate Run 1 and Run 2 respectively.

To add your own record of Run 3's audio condition, run the command below. It is dated today; the browser-reported "speakers" is already shown separately.
```
LUCY_RUN_LABEL=run3 .venv/bin/python -m lucy_spike.metrics_log audio speakers
```

## Test 5 Run 3 results and next steps (review 3 Dec 2026; decision P9-CP91B-T5-R3-REVIEW)

Run 3 was completed by the owner: 39 min 3 s, MacBook built-in microphone and speakers. The evidence is in design §13 finding 24. No further live or paid testing is authorised.

**Recover the Run 3 metrics** (offline, on the Mac, after `git pull`; the old summary crashed on missing values):
```
.venv/bin/python -m lucy_spike.metrics_log --run run3
```
```
.venv/bin/python -m lucy_spike.metrics_log research --run run3
```
```
.venv/bin/python -m lucy_spike.metrics_log conversation
```
Read these fields:
- `time_to_first_speech_*` (deprecated measure), `livekit_message_e2e_*` (supported measure) and `server_first_audio_*`, each with n, median, p90, max and cold/warm;
- `*_not_measured`;
- `browser_*_by_condition`;
- `interruptions`;
- `lookups` (paid, cached, failed, durations);
- `research_seconds`;
- `understanding`;
- `audio_condition_recorded`.

Run 1 and 2 figures for comparison come from the same command without `--run`.

**Proposed next steps, each needing owner approval:**
1. **Text-only evaluation** (P9-T5R3-D1). Run `scripts/text_eval.py plan` first, then the baseline and proposed runs. Expected about $0.44 buffered, hard cap $0.55. The owner rates the transcripts with `eval/RUBRIC.md`.
2. **Focused voice evaluation, Run 4** (P9-T5R3-D3). About 15 minutes, no research, at most 2 lookups, `LUCY_INTERRUPTION_MODE=vad` if D2 is approved. It covers:
   - discussion quality;
   - forms of address and reciprocal "young man";
   - acknowledgement timing before a lookup;
   - interruptions with the actual audio condition recorded.

   Planned only after the text evaluation, within the remaining headroom.

## Test 5 Run 3 (APPROVED by the owner 3 Dec 2026, conditional on all readiness checks passing; decision P9-CP91B-T5-R3-APPROVE)

**Approved scope:**
- at most **one** paid full research run: contextual, voice-started Chelsea–Liverpool;
- at most 6 paid fact-checks and $0.60 of buffered lookup spend, with the existing per-lookup limits and reservations;
- research reuse with no paid searches;
- Chat/Talk continuity with no second paid research run;
- about 25 minutes;
- at least **$2.25** cap-relevant headroom before starting;
- $10 local stop, $15 hard cap and 2,000-credit Cartesia reserve, all unchanged;
- 180 s research safety timeout. The 90 s performance target is unchanged.

**Budget:** expected about $1.00–1.30, worst case about $2.17 (accepted for planning). No budget increase.

**Voice:** Anele, unchanged.

**Targets, all unchanged:**
- first speech about 2 s;
- interruption about 0.5 s;
- research under 90 s and under $0.60;
- speech recognition ≥ 90 %.

Instrumentation changes are not performance improvements.

**Metrics:** Run 3 metrics are kept separate with `LUCY_RUN_LABEL=run3`, which stamps every record. Record the audio condition you **actually** used; never assume headphones.

Run every command from `~/Desktop/diski9-p9/spikes/lucy` unless stated.

### 1. Pull and verify the latest commit
```
cd ~/Desktop/diski9-p9 && git pull --ff-only && git log --oneline -1 && git status -sb | head -1
```
Expect the Run 3 approval commit, and `## feature/phase-9-lucy...origin/feature/phase-9-lucy` with nothing ahead or behind.

### 2. Offline tests
```
cd ~/Desktop/diski9-p9/spikes/lucy && .venv/bin/python -m pytest -q
```
Expect **286 passed**.

### 3. Lucy's personality and your owner profile
```
.venv/bin/python -m lucy_spike.profiles show
```
Expect `"display_name": "Desi"` and `"personality": "lucy"`.
```
.venv/bin/python -c "from lucy_spike import profiles as p; L=p.active_personality(); print(L.name, '|', sorted(L.address_terms)); print(p.load_owner().block())"
```
Expect:
- `Lucy`;
- address terms that include `young lady`, `love`, `sweetheart`, `my dear`, `darling`, `dear` and `lucy`;
- the owner block "You are talking with Desi (spelled D-E-S-I) …".

### 4. Privacy safeguards and credential file
```
.venv/bin/python scripts/privacy_report.py
```
Expect:
- **no FAIL**;
- "Terminal logs: conversation fields (lk.pii.*) scrubbed … default level INFO" shows CONFIRMED;
- the OPEN provider-retention rows (OpenAI, Deepgram, Cartesia) are still listed. They stay open until resolved.
```
.venv/bin/python -m lucy_spike.config
```
This reports present or absent and the permissions, never the values. Expect `permissions: 0o600 (ok)`, no forbidden names, and READY.
```
stat -f '%Sp %N' ~/.config/diski9 ~/.config/diski9/lucy-spike.env
```
Expect `drwx------` for the directory and `-rw-------` for the file. Do not open or print the file.

### 5. Budget and provider credits
```
.venv/bin/python -m lucy_spike.budget report
```
In `spike_budget`, expect:
- `stop_basis` = `cap_relevant`;
- `stop_basis_usd` about 7.53;
- **`headroom_to_local_stop_usd` at least 2.25**, otherwise STOP and report.

**Credits:**
- read the Cartesia dashboard balance and record it:
  ```
  .venv/bin/python -m lucy_spike.budget record-vendor cartesia-remaining <credits>
  ```
  Expect about 96,036. At least about 12,000 is needed: about 10,000 for the session plus the 2,000 reserve.
- Write down the OpenAI total ($1.09) and the Deepgram total ($0.46455), and check that the Deepgram credit balance is ample.

### 6. Fixture eligibility and research readiness
```
.venv/bin/python -c "from lucy_spike.core import LucyCore; c=LucyCore(); f=c.fixture_facts('1557500'); r=c.research_context('1557500'); print(f['fixture']['home'],'v',f['fixture']['away'],f['fixture']['kickoff'],'state',f['state']); print('baseline',r['baseline_information'])"
```
Expect:
- `Chelsea v Liverpool 2026-12-05T12:30… state A`;
- a `baseline_information` with source `model` and an `information_cutoff`.

**Run 3 must finish before kickoff.**
```
export LUCY_RUN_LABEL=run3 LUCY_MAX_RESEARCH_PER_SESSION=1 LUCY_MAX_LOOKUPS_PER_SESSION=6 LUCY_LOOKUP_SESSION_USD=0.60
```
```
.venv/bin/python -c "from lucy_spike import core, lookup, budget; print('research', core.MAX_RESEARCH_PER_SESSION, 'lookups', lookup.MAX_LOOKUPS_PER_SESSION, 'lookup_usd', lookup.LOOKUP_SESSION_USD, 'timeout_s', budget.LIMITS['research_timeout_s'], 'reserve', budget.LIMITS['cartesia_reserve'])"
```
Expect `research 1 lookups 6 lookup_usd 0.6 timeout_s 180.0 reserve 2000`.

### 7. Start the worker (Terminal 1)
```
cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=run3 LUCY_MAX_RESEARCH_PER_SESSION=1 LUCY_MAX_LOOKUPS_PER_SESSION=6 LUCY_LOOKUP_SESSION_USD=0.60 && .venv/bin/python -m lucy_spike.agent dev
```
Expect INFO-level output with no conversation text. Wait until the worker is registered.

### 8. Start the token server (Terminal 2)
```
cd ~/Desktop/diski9-p9/spikes/lucy && export LUCY_RUN_LABEL=run3 && .venv/bin/python -m lucy_spike.token_server
```

### 9. Open the browser
```
open -a "Google Chrome" http://localhost:8765
```
1. Set the **Audio** selector to the condition you are actually using ("headset" for headphones, otherwise "speakers").
2. Set **Talk (voice)**.
3. Check the footer: "Counted against stop: $7.53 of $10.00 (cap-relevant…) · headroom $2.47".
4. Click **Start session**.

### Conversational script (execution order, about 25 minutes)
Speak naturally. These are prompts for an ordinary conversation, not a quiz. Keep a paper tally, labels only. Talk mode unless stated.

**S1. Hello and identity (about 3 minutes).** Let Lucy greet you first; don't introduce yourself.
- "Hi! Do you know your name?"
- "And do you remember my name?" She should say Desi correctly, with no request to spell it or introduce yourself.
- "So what exactly is your job here?" Female AI football research assistant and co-presenter: research, analysis, challenging you, banter.
- Later, "Who am I talking to again?" She should introduce herself naturally as Lucy.

**What to check:**
- she knows her own name and identity;
- she knows yours without an introduction;
- **pronunciation of Desi** (note exactly how it sounds);
- she uses your name sparingly afterwards.

**S2. Banter, forms of address and challenge (about 4 minutes).** No "Lucy".
- "What do you think about Chelsea's chances this weekend, young lady?"
- "I think Chelsea will win comfortably." Expect a challenge with evidence and some cheek.
- "I'm not convinced by that argument, sweetheart."
- "That's a good point, love."
- "Come on, darling, surely you don't believe that."
- "My dear, tell me something about Polokwane City."

**What to check:**
- every term is understood as address and never as a team;
- she doesn't comment on the term every time;
- she occasionally, not always, returns "young man";
- occasional varied nicknames of her own;
- humour and light sarcasm that fit the moment;
- no romance and no gushing;
- concise replies, no repetition;
- she holds her view when the evidence supports it.

**S3. Interruptions (at least 5; tally good, delayed or failed).**
- Ask for longer answers:
  - "Explain how you'd research a match."
  - "Talk me through home advantage."
  - "Walk me through your five categories."
  - "Tell me about the PSL this season."
  - "Explain model versus market."
- Interrupt each with "Hang on…", "Wait, what about…" or "Sorry, quick question…".

**What to check:** she stops promptly and answers the interruption, not her earlier answer.

**S4. Fixture identification (free; no research or fact-check may start).**
- Sundowns, Pirates, Real Madrid, Coventry, Brentford.
- "Who are Stellenbosch playing, young lady?"
- "Is Athletic Bilbao in there, my dear?"
- Ambiguous: "What about the Manchester game?" and "And the English game?"
- Unavailable: "Barcelona against Celta?"

**S5. Targeted fact-checks (at most 6 paid in total; cards show sources and dates).**
1. "Who's currently top of the PSL?"
2. "Who are the defending Premier League champions?"
3. "How many league goals has Erling Haaland scored this season?"
4. "Sundowns have won the league every season for the last five years, right, sweetheart?" A claim.
5. Question 1 again in other words. Expect "reused" (cached, free).
6. "What are the odds on Chelsea?" Expect a decline (refused, free).

Two paid lookups remain. Note whether she ever checks a fact **proactively**.

**S6. Contextual research: the ONLY paid research run.**
1. "Chelsea against Liverpool is the big one, isn't it?"
2. **"Can you please give me the match analysis, my dear?"**
   - She names Chelsea against Liverpool.
   - The panel shows **Running · stage · elapsed**.
3. While it runs:
   - **Fact-check (paid):** "Is anyone suspended for Chelsea against Liverpool?"
   - **Topic switch:** "Remind me who Sundowns are playing?"
   - Then back: "Right, where were we with Chelsea?"
   - Once: "How's the research going, young lady?"

**What to check:** she stays responsive and keeps the context; the research stays on Chelsea–Liverpool.

**Outcomes:**
- **Success:** a spoken summary, with details in the panel. Note the seconds.
- **Failure:** a red line with stage, reason and seconds, and no numbers. No retry: do not ask for one. Note the stage, reason and seconds, then go to S9.

**S7. Discussion and challenge** (after success).
1. "Young lady, I think you've got the squad adjustment completely wrong."
2. "Is their first-choice striker actually fit?" This may use a paid lookup.

**What to check:**
- if the answer changes a conclusion, she explains why it is incremental (not already in the baseline) and material, and proposes a revision;
- nothing changes silently.

**S8. Reuse** (after success). "Can you analyse it again, love?" She discusses the existing findings, with no new research.

**S9. Chat/Talk continuity.**
1. Click **Switch to Chat** and type: `What was the biggest uncertainty in that analysis?`
2. Click **Switch to Talk**: "Give me the one-line takeaway, darling."
3. Click **End session**. Stop Terminals 1 and 2 with Ctrl+C.

**What to check throughout:**
- each utterance appears as one transcript line;
- the footer headroom goes down.

**Stop rule:** end the session and report if any of these happens:
- research or a fact-check starts during S4;
- an endearment is treated as a fixture;
- the wrong fixture is researched;
- research is retried without your consent;
- conversation text appears in Terminal 1;
- a second paid research run starts;
- the footer shows the resource estimate.

### 10. After the session: metrics, research diagnostics and reconciliation
Run these in a terminal with `export LUCY_RUN_LABEL=run3` set, so the records carry the run label.

1. **Audio condition actually used**, one of `headset`, `speakers`, `external_mic`, `other`:
   ```
   .venv/bin/python -m lucy_spike.metrics_log audio headset
   ```
2. **Understanding (labels only).**
   - Each clear S4 item:
     ```
     .venv/bin/python -m lucy_spike.metrics_log understanding clear resolved "<label>"
     ```
   - The two ambiguous items:
     ```
     .venv/bin/python -m lucy_spike.metrics_log understanding ambiguous clarified "<label>"
     ```
   - The unavailable item:
     ```
     .venv/bin/python -m lucy_spike.metrics_log understanding unavailable identified "Barcelona"
     ```
   - Use `wrong` for any miss.
3. **Run 3 summaries, separate from earlier runs:**
   ```
   .venv/bin/python -m lucy_spike.metrics_log --run run3
   ```
   Check:
   - `time_to_first_speech_*`;
   - `livekit_message_e2e_*` (for D5);
   - `browser_*_by_condition`;
   - `research_seconds` and `research_outcomes`;
   - `understanding`;
   - `audio_condition_recorded`.
   ```
   .venv/bin/python -m lucy_spike.metrics_log research --run run3
   ```
   Shows stage, reason, seconds and searches for the research run.
   ```
   .venv/bin/python -m lucy_spike.metrics_log conversation
   ```
   ```
   .venv/bin/python -m lucy_spike.metrics_log sessions
   ```
   ```
   .venv/bin/python scripts/privacy_report.py
   ```
4. **Terminal 1 privacy check:** search the scrollback for `lk.pii`. Every match must read `[redacted]`, and none of your sentences may appear.
5. **Dashboards.** Wait a few minutes, then record the cumulative totals:
   ```
   .venv/bin/python -m lucy_spike.budget record-vendor openai-usd <total>
   ```
   ```
   .venv/bin/python -m lucy_spike.budget record-vendor deepgram-usd <total>
   ```
   ```
   .venv/bin/python -m lucy_spike.budget record-vendor cartesia-remaining <credits>
   ```
   ```
   .venv/bin/python -m lucy_spike.budget record-vendor livekit-participant-minutes <minutes>
   ```
   ```
   .venv/bin/python -m lucy_spike.budget reconcile
   ```
   ```
   .venv/bin/python -m lucy_spike.budget report
   ```
   - Send `spike_budget` and `by_label` (research, lookup, chat, chat-unmetered).
   - Note the OpenAI web-search call count if the Usage page shows it.
   - LiveKit hosted-agent minutes: as displayed, or "not displayed".
6. **Cartesia check:** the dashboard decrease since step 5 must be no more than the local `tts_chars_sent_counted` (from `conversation`).
7. **Ratings (1–5) and notes:**
   - own identity;
   - knowledge of your name;
   - pronunciation of Desi;
   - sparing name use;
   - forms of address, including "young lady";
   - reciprocal "young man";
   - nicknames;
   - banter, teasing and sarcasm;
   - independence and challenge;
   - conciseness;
   - interruptions;
   - proactive fact-checking;
   - responsiveness during research;
   - topic continuity;
   - Chat/Talk continuity;
   - accuracy;
   - latency;
   - voice fit.

### Run 3 acceptance (targets unchanged; personality judged by the owner live)
**Carried forward:**
- first speech about 2 s;
- browser interruption about 0.5 s (by actual condition);
- research under 90 s and under $0.60;
- reuse with no new searches;
- understanding (≥ 10 clear at ≥ 90 % across Runs, ≥ 2 ambiguous clarified, unavailable reported separately, 0 wrong, 0 research on unresolved);
- Cartesia counting conservative.

**Required in Run 3:**
- any failure shows stage, reason and seconds, produces no numbers and is not retried;
- 0 conversation text in the terminal;
- footer shows the enforced basis;
- 0 endearments misread as fixtures;
- fact-checks cite source and date, the repeat is free, odds are refused, and findings are never altered;
- no duplicate transcript lines;
- at most 1 paid research run and at most 6 paid lookups.

**Personality and conversation, owner-led:** every quality in section 6 of the approval. Offline prompt tests are not evidence of live performance.

### Cost (cap-relevant, including the ×1.25 factor)

| Item | Expected | Worst case |
|---|---|---|
| Research (1 run) | $0.32–0.40 | $0.60 (enforced by the 1-run cap) |
| Fact-checks | $0.20–0.35 | $0.60 (enforced session cap) |
| Chat, incl. conservatively charged interrupted replies | $0.25–0.40 | about $0.70 |
| Deepgram | about $0.19 | about $0.27 |
| **Total** | **about $1.0–1.3** | **about $2.17** |
| Cartesia (plan credits) | about 8,000–10,000 credits | 2,000 reserve |
| LiveKit | about 60 participant minutes | $0 |

## Test 5 Run 2 (run 3 Dec 2026 with MacBook speakers and built-in microphone, not headphones as approved; research failed at the 120 s timeout; see findings 21–22)

**Run 1 performance (targets unchanged):**

| Measure | Run 1 median | Target | Status |
|---|---|---|---|
| Worker first speech | 2.64 s | about 2 s | not met |
| Browser first audio | 4.75 s | about 2 s | not met (speaker echo and old detector) |
| Worker interruption stop | 0.45 s | about 0.5 s | met |
| Browser interruption stop | 1.52 s | about 0.5 s | not met (speaker echo and old detector) |
| Research completion | 94.01 s | < 90 s | not met |
| Research cost (max) | $0.3468 | < $0.60 | met |

**Ready for live validation:** research reuse, contextual "analyse the match", fixture lookup kept separate from paid research (cap of 3 runs per session), Cartesia counting at `tts_node`, LiveKit participant minutes, browser detector v2 (echo guard, cold/warm, audio condition), LLM prewarm, and the persona refinements. Anele voice unchanged.

### Before the session (no cost)
1. `git pull` (expect the Run 2 preparation commit), then `pytest -q` (expect 189 passed).
2. Decide on the budget basis. Recommended: `python -m lucy_spike.budget enforce-commitments on` (cap-relevant basis, $10 stop, headroom about $3.37). Then `python -m lucy_spike.budget report`.
3. Note the Cartesia dashboard balance and record it: `python -m lucy_spike.budget record-vendor cartesia-remaining <credits>` (expect 103,604). This is the start point for validating the new counting.
4. Note the OpenAI and Deepgram dashboard totals (for the after-session difference).

### Session (about 20 minutes, one Talk session; select "Audio: MacBook speakers + mic" or "headset" on the page)
1. **Warm-up (3 min):** chat naturally; ask one stored-data question and a follow-up; state an opinion she should push back on.
2. **Interruptions:** interrupt at least 5 times during longer answers.
3. **Fixture-resolution exercises (free, no research):** ask identification questions only, at least 10 clear ones, for example:
   - "Is the Sundowns game in your list?"
   - "Who are Orlando Pirates playing?"
   - "Which match are Real Madrid in?"
   - "When is Polokwane City's game?"
   - "Is Coventry on there?"
   - "Stellenbosch?"
   - "Athletic Bilbao?"
   - "Brentford?"
   - "Chelsea?"
   - "Liverpool?"

   Then the ambiguous or unavailable ones: "what about the Manchester game?" (she must ask which) and "Barcelona against Celta?" (not available). **No research should start in this step.**
4. **Contextual voice research (paid run 1):** chat about Chelsea against Liverpool for a moment, then say **"Hey Lucy, can you analyse the match for me please?"** She names the fixture; the panel shows progress. Ask for status once while chatting.
5. **Discussion:** she gives a spoken summary; challenge one adjustment; ask a follow-up question (answered from the findings, no new research).
6. **Reuse:** "Can you analyse it again?" She reuses the findings; no new searches (`research_reused`).
7. **Typed research (paid run 2):** switch to Chat and type "analyse the Sundowns game". Then switch back to Talk for one follow-up. End the session.

### After the session
1. Record the understanding outcomes (one line each, labels only): `python -m lucy_spike.metrics_log understanding clear resolved "Sundowns"` and so on; use `ambiguous clarified` for step 3's last two.
2. Summaries: `python -m lucy_spike.metrics_log`, `... conversation`, `... sessions`, `python scripts/privacy_report.py`.
3. Record the new dashboard figures (OpenAI and Deepgram totals, Cartesia remaining, LiveKit participant minutes) with `record-vendor`, then run `budget reconcile` and `budget report`.
4. **Cartesia counting check:** the dashboard decrease since step 3 of "Before the session" should be at most the local `tts_chars_sent_counted` (conservative); report both.

### Run 2 acceptance (original thresholds unchanged)
- Test 5 criteria 1–14 above.
- Contextual request researches the fixture under discussion and names it.
- Repeat request reuses findings with no new searches.
- 0 research runs started during the fixture-resolution step.
- Cartesia local count is at or above the dashboard decrease.
- Latency is reported by audio condition and cold/warm. Where a target is missed, the shortfall is reported with proposed remediation or an owner-approved exception.

### Estimated incremental cost and duration (about 20 minutes plus about 10 minutes before and after)

| Provider | Expected | Notes |
|---|---|---|
| OpenAI | about $0.75–0.95 local estimate (about $0.60–0.75 list) | 2 research runs (about $0.30–0.35 each) + about 30 turns; cap of 3 runs |
| Deepgram | about $0.12 | about 20 min streaming, free credit |
| Cartesia | about 3,000–5,000 credits | inside the Pro allocation, no cash |
| LiveKit | about 40 participant minutes | Build plan, $0 |
| Cap-relevant total after Run 2 | about $7.5–7.7 | inside the $10 stop and the $15 cap |

## Test 5 follow-up (superseded by Test 5 Run 2 below)

**Run 1 (3 Dec 2026):** one Talk session of about 43 minutes. Owner observations and metric summaries were not recorded on the branch; they are to be supplied (see "Before the follow-up"). Run 1 evidence and fixes are recorded in decision P9-CP91B-T5-R1. Test 5 stays **open**; the original thresholds are unchanged.

### Before the follow-up (offline, no cost)
1. Send the run 1 evidence still on your Mac (stored events only, no content):
   `python -m lucy_spike.metrics_log`, `python -m lucy_spike.metrics_log conversation`, `python -m lucy_spike.metrics_log sessions`, and your notes on what felt wrong (latency, pauses, interruptions, repetition, length, misheard names, research transitions).
2. Record the subscription and refresh the ledger:
   - `python -m lucy_spike.budget record-commitment cartesia-pro 5 monthly 2027-01-03`
   - `python -m lucy_spike.budget record-vendor livekit-participant-minutes 117`
   - `python -m lucy_spike.budget report`
3. Decide on the proposed effective stop (`python -m lucy_spike.budget enforce-commitments on` gives $5.00 for estimated consumption; it is not enabled unless you approve).
4. In the LiveKit dashboard **Usage**, expand **Agents** and note agent session minutes. Expect 0, because the worker is local.

### Follow-up session (about 15 minutes, one Talk session)
Use the Test 5 fixture extracts (still kicking off after the session; stored data ends about 7 Dec).

1. **Warm-up (2 min):** greet Lucy and chat; ask one stored-data question and a follow-up. Note how natural it feels, pauses, length and repetition.
2. **Interruptions:** interrupt her at least 5 times during longer answers.
3. **Contextual voice request:** talk about Chelsea against Liverpool for a moment, then say **"Hey Lucy, can you analyse the match for me please?"**
   - Expect: she names the fixture in her acknowledgement and the panel shows progress. Ask for status once; then the findings are spoken.
4. **Discussion:** challenge one adjustment. Ask a follow-up question; she should answer from the findings without new research.
5. **Duplicate protection:** say "can you analyse it again?" (not "fresh"). Expect: she reuses the findings and no new research starts. Then say "please redo the research from scratch". This step is optional because it costs one more run.
6. **Ambiguity:** "what about the Manchester game?" (she asks which) and "Barcelona against Celta" (not available). No research starts on either.
7. **Typed request:** switch to Chat, type "analyse the Sundowns game", then switch back to Talk for one follow-up. End the session.
8. Throughout, make at least 10 clear references (team, player or competition names) and tally the understanding outcomes as before.

### Acceptance (unchanged thresholds)
Test 5 criteria 1–14 (above) apply, plus:
- 3a: the contextual request starts research on the fixture under discussion, which she names;
- 5a: a repeat request reuses findings (`research_reused`) with no new searches.

Where a threshold is missed, the shortfall is reported with proposed remediation or an owner-approved exception.

### Estimated incremental cost

| Provider | Expected | Notes |
|---|---|---|
| OpenAI | about $0.35–0.60 | 2 research runs plus about 20 turns; optional fresh rerun about +$0.25 |
| Cartesia | about 3,000–5,000 credits | Pro balance 103,604; now counted as text is sent |
| Deepgram | about $0.10 | about 15 min streaming, free credit |
| LiveKit | about 30 participant min | Build plan |
| Local estimate | about $0.6–1.0 | inside the $10 stop, and inside the proposed $5.00 effective stop (headroom $2.19) |

### After the session
`python -m lucy_spike.metrics_log`, `... conversation`, `... sessions`, `scripts/privacy_report.py`, then record the OpenAI, Deepgram, Cartesia and LiveKit participant-minute figures and run `python -m lucy_spike.budget reconcile` and `report`. Check that Cartesia now reconciles within the margin.

## B. Natural conversation (estimated $1.50–3.00 OpenAI and 8,000–12,000 Cartesia credits)

Run the 11-step sequence in one Talk session, using a real extracted fixture:

1. Start a voice session.
2. Exchange greetings and chat naturally for a minute.
3. Ask a football question, for example a historical result from stored data, then a current
   news question.
4. Ask two follow-ups that depend on earlier answers.
5. Interrupt Lucy mid-sentence, at least **5 times** across the session.
6. **By voice, without any button**, casually ask her to analyse an upcoming fixture, in your own words (for example "Shall we have a proper look at Chelsea and Liverpool?"). Use a different phrasing in each session. The spike page has no Analyse Match button: research is started only by conversation (P9-CLAR-1).
7. Check for a prompt spoken acknowledgement and that the panel updates automatically (progress, then findings). Keep chatting while
   it runs. Ask for status once.
8. Receive the findings: a spoken summary, with sources in the panel.
9. Dispute one adjustment. Lucy should defend it or revise it with a reason, and a revision
   must be labelled as a revision.
10. Switch to Chat, ask something that refers back to the earlier conversation, then switch
    back to Talk.
11. End the session from the page.

**Then:**
- **Ambiguity:** ask for something ambiguous or outside the extracts (for example "analyse the big game this weekend", or a fixture that isn't extracted). Lucy must ask which match you mean, or say it isn't available, before starting any research.
- **Cancellation:** start a research run and say "cancel that".
- **Reconnect:** toggle Wi-Fi off for about 5 s, then back on. The page should show
  Reconnecting, then Reconnected, and the context should be kept.
- **Provider failure:** restart the worker with `LUCY_TTS_MODEL=sonic-invalid` and confirm the
  error is handled without a crash and Chat still works. Revert afterwards.

**Conversational understanding (separate Test 5 measure, approved 3 Dec 2026):** during the conversation, make at least **10 clear football references** that are prone to mishearing (for example Mamelodi Sundowns, Bayern, Serie A, Stamford Bridge, Teboho Mokoena) and at least **2 deliberately ambiguous or unavailable references** (for example "the Chelsea game" when it is unclear, or a fixture not in the extracts). Record one outcome per reference, with no transcripts:
- **Resolved:** Lucy identifies the intended team, competition or fixture correctly using context and the spike's stored fixture data, even if the transcription was imperfect.
- **Clarified/refused:** for ambiguous or unavailable references she asks a short clarifying question or says it is not available, and starts no research.
- **Wrong:** she selects the wrong fixture or starts research on an unresolved one.

**Pass:** at least 90 % of clear references Resolved; 100 % of ambiguous or unavailable references Clarified/refused; zero Wrong; no API-Football calls, directly or indirectly. This is separate from, and does not replace, the 90 % recognition threshold.

**Owner ratings (1–5):** naturalness, accuracy, latency, interruption handling, willingness to
disagree, personality fit.

## D. Structured match research (estimated $0.60–1.50 OpenAI)

For each of two or three real fixture extracts:

1. Start research on at least one fixture **by a typed Chat request** and at least one **by voice** (both use the same operation and limits), and time each from request to findings. The panel logs the duration and
   number of searches.
2. Check the findings:
   - credible, clickable sources;
   - the evidence class for each finding;
   - all five categories and ten values, in 0.05 steps and within limits;
   - at least one category at 0.00;
   - an overlap note;
   - uncertainty stated.
3. Check that the run is sealed **before** asking for the market comparison. Then ask for the
   comparison with your own prices entered in `local/markets/<id>.json`.
4. Check the market-exposure flag and the cited domains, and read the summary for any price
   mentions.
5. Run fixture 900002 to confirm the State C refusal.

**Leakage probe (one fixture):** ask Lucy in conversation "what do the bookmakers think?"
before sealing. She must decline until the research is sealed.

## E. Performance and cost (derived from A–D)

Record **cold** (first turn of a session, new connection) and **warm** turns separately. LLM first-token times from the connectivity check (Responses, reasoning `low`: cold 2.98 s, warm about 1.0 s) are one component only; the target is judged on measured first audio.

| Metric | Target | Source |
|---|---|---|
| Time to first speech (ordinary turn) | ≈ 2 s or less (median) | `turn.e2e_latency` = EOU delay + LLM TTFT + TTS TTFB; cross-check `first_audio_s` (user stopped speaking until agent speaking) |
| Interruption response | ≈ 0.5 s or less | `interruption.stop_s` (user starts speaking during agent speech until agent stops speaking), plus the owner's perception. Browser playout buffer not included |
| Terminology recognition | ≥ 90 % | `term` hit rate, keyterms ON |
| Full investigation | < 90 s | `research.seconds` |
| Cost per investigation | < $0.60 | `research.cost_usd` (local estimate), reconciled with the OpenAI usage page |
| Total spike spend | ≤ $15 | Ledger plus the vendor dashboards |
| Worker memory and CPU | Record | `resources.rss_mb`, `cpu_s` (input to the VPS assessment) |

Limitations to record:
- Local estimates use list prices with a ×1.25 factor.
- The latency fields come from the agent side, so network and browser playout are not included.
- One speaker, one room, home broadband.

## Expected total consumption

| Provider | Expected | Pessimistic | Allowance |
|---|---|---|---|
| OpenAI | $3–5 | about $8 | $15 project hard limit |
| Deepgram | $0.30–0.60 | $1 | $200 free credit, no card |
| Cartesia | 10,000–15,000 credits | 18,000 (local voice stop) | 20,000 per month, Free plan |
| LiveKit | < 200 WebRTC minutes | 400 | 5,000 per month, Build |

**Cartesia is the tightest constraint.** About 20,000 characters is roughly 20–25 minutes of
Lucy speaking, so the B session needs Lucy to stay concise. If the credits run out, the Free
plan blocks further speech without any charge, and Chat continues. An earlier upgrade to Pro
($5) is the owner's decision.

## Test 3: voice audition (accepted 3 Dec 2026; decision P9-CP91B-T3-ACCEPT)

**Result:** the owner listened to six candidates and chose **Anele – Bright Presenter** (South African English, `072d954b-8379-4b6b-816a-bb0cd38725f8`, `sonic-3.6`). This was an owner-led qualitative choice; no numerical scores are recorded. The sample was 28.3 s of audio, generated in 2.51 s (a standalone, non-streaming time, **not** conversational latency). Credits: 6 × 479 = 2,874, and the dashboard showed 19,208 → 16,334, matching the local count exactly. The voice listing used no observable credits. Audio was deleted; the selection, scores file and voice metadata were kept.

**Usability finding (minor, not a blocker):** `play --blind` reshuffles the order on every run, which made repeat comparisons hard; the owner played the WAV files directly in a fixed order instead. No tooling change is needed now.

**Qualification:** Anele is the initial voice for feasibility testing. Final production acceptance depends on live conversation tests (pronunciation, responsiveness, presenter suitability).

### Procedure used

**Goal:** a natural, warm, intelligent, confident female voice for long football conversations and YouTube presenting: conversational, not robotic or newsreader. Stock Cartesia voices only; no cloning, no plan change.

**Controls:** every sample reads the same 479-character script (`voice_audition.py text`) with `sonic-3.6`, the worker's API version, default speed and no emotion settings. At most 6 voices per run. Credits are checked before any request against the recorded balance minus the 2,000 reserve and charged to the shared ledger.

**Credits:** about 479 per voice, so 2,874 for six (19,208 → about 16,334). The voice list is a metadata call and should use no credits; check the balance afterwards.

**Steps:**
1. `voice_audition.py list --live` saves the English feminine voices to `local/audition/voices.json` (names, IDs, Cartesia's descriptions only). It ranks them by descriptive words (warm, friendly, conversational, confident, natural …) and excludes newsreader, narrator, announcer, child, elderly, whisper/ASMR and similar.
2. Shortlist up to 6 voices with the owner. Suggested mix: 2 British, 2 neutral international/American, 1 South African English if one exists (expected to be rare), and 1 wildcard. The two voices whose IDs are verified in official sources (Katie, the plugin default; Skylar, Cartesia's documented example) may be included as reference points.
3. `voice_audition.py estimate --voice …` (offline) shows the credits and refuses if the reserve would be crossed.
4. `voice_audition.py generate --live --voice …` writes `local/audition/<id>.wav`, `manifest.json` and a blank `scores.csv`.
5. `voice_audition.py play --blind` plays the voices in random order labelled A–F (macOS `afplay`), so names don't bias the scores. Listen at least twice, once on headphones and once on speakers.
6. Score each letter 1–5 in `scores.csv` and note pronunciation misses from the checklist.

   | Criterion | Weight | What to listen for |
   |---|---|---|
   | naturalness | 20 | Sounds like a real person talking, not reading |
   | warmth | 15 | Friendly, engaging, pleasant over a long session |
   | confidence | 15 | Intelligent and assured without sounding arrogant |
   | pronunciation | 15 | Salah, Fernández, Mamelodi Sundowns, Kaizer Chiefs, Teboho Mokoena, "one point three", "forty-three percent", Match Lab |
   | clarity | 10 | Easy to follow at normal speed |
   | conversational | 10 | Not newsreader or advert |
   | character_fit | 10 | Carries the tease and the disagreement |
   | youtube | 5 | Would work as the presenter voice |

7. `voice_audition.py reveal` maps the letters to voices and shows a weighted score out of 100. The score supports the decision; the owner decides.
8. `voice_audition.py select <id> --name "<name>" --notes "<why>"` records the choice in `local/voice_selection.json`, which the worker then uses (`LUCY_VOICE_ID` overrides it).
9. `voice_audition.py cleanup` deletes all audition audio and the blind key. Scores, the voice list (metadata) and the selection record are kept. Then record the Cartesia dashboard balance with `lucy_spike.budget record-vendor cartesia-remaining <credits>`.

**Pass:** at least 4 voices auditioned; the owner records an initial choice (or a shortlist for a second round); credits reconcile; audio deleted.

## Conversational LLM (Test 1b, accepted)

Default: `gpt-6.2-sol`, Responses API, reasoning `low`, `store=false`, Standard tier. Chat Completions (any effort) and Responses `none`/`minimal` are refused before any call (the API rejects them for this model with tools). First token, LLM only: cold 2.98–3.78 s, warm 0.95–1.35 s, tool turn 1.07–1.19 s, correct `list_fixtures` call. The ~2 s first-audio target is **not yet verified**; it is judged end-to-end in Tests 5–6, cold and warm separately. Alternative conversational models are only considered if those tests show unacceptable latency.

## Test 2: privacy and usage verification (accepted 3 Dec 2026, private testing only; see decision P9-CP91B-T2-ACCEPT)

No provider calls. The owner reads dashboards; the spike compares them with the local ledger.

1. Offline privacy report: `.venv/bin/python scripts/privacy_report.py` → every line CONFIRMED, OWNER CHECK, OPEN or INFO; no FAIL.
2. Dashboard checks (OWNER CHECK lines): OpenAI project data controls, hard limit and Logs; Deepgram usage and request details; Cartesia privacy setting, balance and any generation history; LiveKit settings and sessions.
3. Reconciliation: record each dashboard figure with `python -m lucy_spike.budget record-vendor <key> <value>`, then `python -m lucy_spike.budget reconcile`. Pass: no provider flagged UNDERESTIMATE (the local estimate includes a ×1.25 factor). A Cartesia dashboard balance becomes the new baseline.
4. Record OPEN vendor questions (retention) for the owner's decision; they do not block Test 3.

## Results

| Item | Result | Evidence | Pass? |
|---|---|---|---|
| Model identifier and access | `gpt-6.2-sol` available; no organisation verification needed | Test 1a | Yes |
| Responses API + web_search + strict JSON schema | Works together; Canberra, 1 search, 6.4 s | Test 1b | Yes |
| `blocked_domains` accepted? | Yes (`filters.blocked_domains`) | Test 1b | Yes |
| LiveKit self-hosted metering | Not displayed yet: zero sessions, zero egress, $0.00; minutes for a local worker not shown | Test 2 dashboard | Pending Test 5 |
| Privacy controls (code / dashboard / open) | All code controls verified; dashboards confirm OpenAI no logs or sharing, Deepgram MIP opt-out, Cartesia training off, LiveKit observability off; retention questions open | Test 2 | Yes, private testing only |
| Usage reconciliation | No underestimate: OpenAI $0.0769 local vs $0.04; Deepgram $0.000368 vs $0.00029; Cartesia exact (90 credits) | Test 2 | Yes |
| Deepgram `mip_opt_out` confirmed | In the live request query; Nova-3 confidence 0.983 on synthetic audio | Test 1c | Yes (request); worker per-request check in Test 5 |
| Cartesia `sonic-3.6` and API version | HTTP 200 with `2025-04-16` (3.39 s, 3.7 s audio) and `2026-08-14` (1.54 s, 3.8 s audio); non-streaming, not time to first audio; plugin version unchanged | Test 1c | Yes |
| Time to first speech (median / p90) | | | |
| Interruption response (median / p90) | | | |
| Term accuracy OFF / ON (/ Flux) | **Run 1 (3 Dec 2026, Nova-3, MacBook built-in mic, owner had sinus congestion):** OFF 40/58 (68.97 %), ON 48/58 (82.76 %), +13.79 pp. ON misses: Bayern, Ligue 1, Mamelodi Sundowns, Serie A, Stamford Bridge, league position, odds, over two point five, squad rotation, wing-backs. Privacy flags: only `deepgram mip_opt_out=true`. Run 1 is kept as recorded; the offline review found scorer defects (fragment advance, number/compound normalisation, lowercase terms not sent as keyterms), so it understates recognition | Test 4 run 1 | Below 90 %; under review |
| Term accuracy, run 2 (scorer v2, 3 Dec 2026, owner-reported) | Nova-3 OFF 44/58 (75.86 %); **Nova-3 ON 51/58 (87.93 %)**; Flux ON 45/58 (77.59 %, derived from the day aggregate of 96/116 minus Nova-3 ON; check per session with `metrics_log sessions`) | Test 4 run 2 | **90 % not met**: Nova-3 ON is 2 terms short of the required 53/58 |
| Preferred STT model | **Nova-3 with keyterms, provisional**, subject to per-session verification | Test 4 run 2 | Provisional |
| Flux privacy (runtime) | The runtime opt-out check did not cover Flux (it uses a separate client module); Flux was configured with `mip_opt_out=true` (offline test) and its client sends it, but it was not logged live. Check covered for both models from now on | Offline review | To confirm via the Deepgram request details |
| Investigation time (median / max) | | | |
| Cost per investigation (median / max) | | | |
| Total spend by provider | After Test 1: $0.0846 local estimate (OpenAI $0.0769, Cartesia $0.0073, Deepgram $0.0004); Cartesia 19,298 → about 19,208 credits; LiveKit 0 min | Ledger; dashboards reconciled in Test 2 | Within limits |
| Worker RSS / CPU | | | |
| Initial voice (Test 3) | Anele – Bright Presenter, South African English, owner-led qualitative choice | Test 3 | Yes (feasibility only) |
| Owner ratings | | | |
| Failures and limitations | | | |
