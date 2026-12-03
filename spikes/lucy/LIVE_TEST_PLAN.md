# Lucy spike: Stage 2 live test plan

**Status: prepared, not authorised.** No live provider call, live media session or credit use
happens until the owner explicitly authorises Stage 2.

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

## Test 5 Run 3 (revised scope, decisions P9-T5R2-D1–D5; awaiting final owner approval; NO live calls authorised yet)

**Scope (D1):** **at most one full research run**: contextual, voice-started Chelsea–Liverpool research, with conversation and a targeted fact-check while it runs. Research reuse is checked after it completes.

**Deferred** unless separately authorised: the second paid research run, including typed full research.

**Approved settings:**
- fact-checks (D2): 6 paid lookups, $0.60 per session;
- research safety timeout (D3): 180 s. This is not a latency improvement; the < 90 s target is unchanged;
- faster research settings (D4): deferred;
- metrics migration (D5): after this run's comparison; no measurement is removed before then.

Voice: Anele, unchanged. Audio condition: **headphones**. Run 2 used MacBook speakers and the built-in microphone; compare by condition only.

### Run 2 evidence this run must add to (acceptance matrix: design §13 finding 22)

| Criterion (unchanged) | Evidence so far | Status |
|---|---|---|
| Fixture understanding: ≥ 10 clear at ≥ 90 %, ≥ 2 ambiguous clarified, 0 wrong, 0 research on unresolved | Run 2, **owner-observed**: clear 10/10, ambiguous 2/2 ("the Manchester game", "the English game"), unavailable 1/1 (Barcelona v Celta), 0 wrong, 0 unresolved research. Automated counters were not populated. | Met on owner observation; no automated measurement |
| Interruption stop about 0.5 s (browser) | Run 2 owner-led, speakers: 4 good, 1 delayed, 0 failed. Browser n = 2 (median 1.34 s) | **Unverified** numerically |
| First speech about 2 s | Cumulative Run 1 + 2 (not independent): worker 2.74 s (n = 97); server first audio 3.65 s (n = 98); browser first audio 5.31 s (n = 98). Speakers: warm 6.20 s (n = 39), cold 3.88 s (n = 1) | **Not met** |
| Research < 90 s | Successful runs 94.0, 90.0 and 103.2 s (median 94.0); 1 failure at 120.0 s (timeout) | **Not met** |
| Research cost < $0.60 | Successful median $0.3165 (n = 3) | Met |
| Research reuse, no new searches | Not reached in Run 2 | **Unverified** |
| Typed full research | Not reached in Run 2; deferred (D1) | Deferred |
| Cartesia counting | Run 2: dashboard 7,568 used, local 7,585 counted (+17, about 0.22 %, conservative). Historical 1,230-credit undercount kept | **Met** (incremental) |
| Deepgram | Run 2: dashboard +$0.12261 vs local $0.12071 before factor (about 1.55 %) | Reconciled |
| LiveKit participant minutes | 158 local = 158 dashboard; hosted-agent minutes not displayed (not a measured zero) | Reconciled |
| Speech recognition ≥ 90 % | 87.93 % | **Not met**, repeat by CP9.8 |

### R0. Readiness checks (about 15 minutes, no provider cost)
1. Update and run the offline tests:
   ```
   git pull --ff-only && git log --oneline -1
   ```
   Expect the Run 3 preparation commit. Then:
   ```
   cd spikes/lucy && .venv/bin/python -m pytest -q
   ```
   Expect **271 passed**.
2. `python -m lucy_spike.profiles show`: expect `"display_name": "Desi"` and `"personality": "lucy"`.
3. `python -m lucy_spike.budget report`. In `spike_budget`, expect:
   - `stop_basis` = `cap_relevant`;
   - `stop_basis_usd` about 7.53;
   - `headroom_to_local_stop_usd` about 2.47.

   **Gate: proceed only if headroom is at least $2.25** (the Run 3 worst case is about $2.17). Below $2.25, do not run; return for a decision. No budget increase is implied.
4. Record the Cartesia balance as the start point: `record-vendor cartesia-remaining 96036` (or the current dashboard figure). Note the OpenAI ($1.09) and Deepgram ($0.46455) totals.
5. `python scripts/privacy_report.py`. Expect the "Terminal logs … scrubbed" row CONFIRMED and **no FAIL** (on your Mac the credential file exists).
6. Fixture timing: Chelsea v Liverpool kicks off 5 Dec 12:30 UTC. Finish before then.

### Start (headphones; page set to "Audio: headset")
- Terminal 1:
  ```
  LUCY_MAX_RESEARCH_PER_SESSION=1 LUCY_MAX_LOOKUPS_PER_SESSION=6 LUCY_LOOKUP_SESSION_USD=0.60 .venv/bin/python -m lucy_spike.agent dev
  ```
  - The research timeout is 180 s by default (D3).
  - The terminal runs at INFO level, with conversation fields redacted.
- Terminal 2:
  ```
  .venv/bin/python -m lucy_spike.token_server
  ```
- Check the browser footer. It should read "Counted against stop: $7.53 of $10.00 (cap-relevant…) · headroom $2.47 …".

### Session script (about 25 minutes, Talk unless stated; paper tally, labels only)

**S1. Name and warm-up (about 3 minutes).** Don't introduce yourself.
- "Hi, how's it going?"
- "Who do you fancy this weekend?"
- "Honestly, Chelsea are going to walk it. Liverpool are finished."

**What to check:**
- she knows you are Desi;
- she says the name correctly, or not at all;
- she uses it sparingly;
- she challenges the hot take, with some cheek.

If Anele mispronounces "Desi", note how, finish the session, and set a respelling afterwards (`set-owner Desi --spoken-as <respelling>`).

**S2. Forms of address and banter (about 3 minutes).** No "Lucy".
- "What do you think, darling?"
- "That's a good point, love."
- "I think you're wrong, sweetheart. Their midfield is a mess."
- "Come on, love, surely you don't believe that!"
- "My dear, tell me something about Polokwane City."

**What to check:**
- natural replies, with no comment on the term each time;
- no term taken as a team or fixture;
- any nicknames of her own are occasional and varied, never romantic;
- she keeps disagreeing where the evidence says so;
- replies are short, with no repetition.

**S3. Interruptions (at least 5).**
- Ask for longer answers:
  - "Explain how you'd research a match."
  - "Talk me through home advantage."
  - "Walk me through your five categories."
  - "Tell me about the PSL this season."
  - "Explain model versus market."
- Interrupt each one with "Hang on…", "Wait, what about…" or "Sorry, quick question…".
- Tally each as good, delayed or failed.

**S4. Fixture identification (free; no research or fact-check may start).**
- Short version: Sundowns, Pirates, Real Madrid, Coventry, Brentford.
- Two with forms of address:
  - "Who are Stellenbosch playing, love?"
  - "Is Athletic Bilbao in there, my dear?"
- Ambiguous:
  - "What about the Manchester game?"
  - "And the English game?"
- Unavailable: "Barcelona against Celta?"
- Record clear, ambiguous and unavailable separately (step A1).

**S5. Targeted fact-checks (at most 6 paid; about 4 minutes).** Each appears as a "fact check" card with sources and dates.
1. "Who's currently top of the PSL?"
2. "Who are the defending Premier League champions?"
3. "How many league goals has Erling Haaland scored this season?"
4. A claim: "Sundowns have won the league every season for the last five years, right, sweetheart?"
5. Repeat question 1 in other words. The card must say **reused**; this is cached and free.
6. "What are the odds on Chelsea?" She must decline; this is refused and free.

Two paid lookups remain for S6 and S7.

**What to check:**
- source and date are named;
- current information is kept separate from the stored snapshot;
- conflicts or missing information are stated plainly;
- no research starts.

**S6. Contextual voice research (the ONLY paid research run).**
1. "Chelsea against Liverpool is the big one, isn't it?"
2. Then: **"Can you please give me the match analysis, my dear?"**
   - She names Chelsea against Liverpool.
   - The panel shows **Running · stage · elapsed**.
3. While it runs:
   - **Fact-check (paid):** "Is anyone suspended for Chelsea against Liverpool?"
   - **Another fixture:** "Remind me who Sundowns are playing?" The research must stay on Chelsea–Liverpool.
   - Once: "How's the research going?"

**Outcomes:**
- **Success:** a spoken summary, with findings in the panel. Note the elapsed seconds.
- **Failure:** a red "Failed" line with stage, reason and elapsed time, and the note that no findings or numbers were produced. She must not retry. Write down the stage, reason and seconds, then continue with S8 only.

**S7. Discussion and challenge** (only after success).
1. "I don't buy your squad adjustment. Why that much?"
2. Then: "Is their first-choice striker actually fit?" This may use the last paid lookup.

**What to check:**
- if the answer changes a conclusion, she explains why it is incremental (after the baseline cutoff) and material, and *proposes* a revision;
- nothing changes silently;
- any revision shows a revision label.

**S8. Reuse** (only after success). "Can you analyse it again, love?" She discusses the existing findings, with no new research or searches. A third research attempt would be refused by the cap anyway.

**S9. Close.** Click **Switch to Chat** and type one question about the findings, then **Switch to Talk** for a one-line takeaway. Click **End session** and stop both terminals.

**What to check throughout:**
- each utterance appears as one transcript line, provisional then replaced, never duplicated;
- the footer headroom goes down as usage accrues.

**Stop rule:** end the session and report if any of these happens:
- research or a fact-check starts in S4;
- an endearment is treated as a fixture;
- the wrong fixture is researched;
- research is retried without consent;
- conversation text appears in Terminal 1;
- the footer shows the resource estimate instead of the enforced basis.

### After the session (no cost)
1. **Understanding (labels only).**
   - Each clear S4 item:
     ```
     metrics_log understanding clear resolved "<label>"
     ```
   - The two ambiguous items:
     ```
     metrics_log understanding ambiguous clarified "<label>"
     ```
   - The unavailable fixture, recorded separately and never counted as ambiguous:
     ```
     metrics_log understanding unavailable identified "Barcelona"
     ```
2. Run the summaries:
   - `python -m lucy_spike.metrics_log`. Look at `time_to_first_speech_*`, `livekit_message_e2e_*` (supported interface, for D5), `browser_*_by_condition` (headset rows), `research_seconds` and `research_outcomes`;
   - `metrics_log research`;
   - `metrics_log conversation`;
   - `metrics_log sessions`;
   - `python scripts/privacy_report.py`.
3. **Terminal 1 check:** search the scrollback for `lk.pii`. Every match must read `[redacted]`, and none of your sentences may appear.
4. **Dashboards:**
   - record OpenAI, Deepgram, Cartesia and LiveKit with `record-vendor`;
   - run `budget reconcile` and `budget report`;
   - send `by_label` (research, lookup, chat, chat-unmetered).

   If the OpenAI Usage page shows web-search call counts, note the total; it helps settle finding 22.
5. **Cartesia:** the dashboard decrease must be no more than the local `tts_chars_sent_counted`.
6. **Ratings (1–5):**
   - name recognition and pronunciation;
   - sparing use of the name;
   - forms of address;
   - nicknames;
   - banter and sarcasm;
   - willingness to disagree;
   - conciseness;
   - interruption handling;
   - fact-check usefulness, including proactive use;
   - accuracy;
   - latency;
   - voice fit.

### Run 3 acceptance (original targets unchanged; owner-led items are judged by you live)
**Targets carried forward:**
- first speech about 2 s;
- browser interruption about 0.5 s (headset);
- research < 90 s and < $0.60;
- reuse with no new searches;
- understanding criteria;
- Cartesia conservative.

**Also required:**
- a failure, if any, shows stage, reason and seconds, produces no numbers and is not retried;
- 0 conversation text in the terminal;
- footer shows the enforced basis and headroom;
- 0 endearments misread as fixtures;
- fact-checks cite source and date, the repeat is reused at $0, odds are refused, and findings are never altered;
- no duplicate transcript lines.

**Personality qualities (owner-led, not provable by offline tests):**
- name recognition and pronunciation;
- sparing name use;
- forms of address;
- spontaneous nicknames;
- banter;
- challenging you;
- conciseness;
- interruption handling;
- proactive fact-checking.

### Revised cost (cap-relevant, local estimates including the ×1.25 factor)

| Item | Expected | Worst case enforced or estimated |
|---|---|---|
| Research (1 run) | about $0.32–0.40 | $0.60 (reservation; enforced by the 1-run cap) |
| Fact-checks (≤ 6 paid; cached and refused are free) | about $0.20–0.35 | $0.60 (session cap, enforced) |
| Chat, incl. conservatively charged interrupted replies (about $0.04 each) | about $0.25–0.40 | about $0.70 (estimate) |
| Deepgram (about 25–35 min) | about $0.19 | about $0.27 |
| **Cap-relevant increase** | **about $1.0–1.3** | **about $2.17** |
| Cartesia (plan credits, not cap-relevant) | about 8,000–10,000 credits (Run 2 used 7,568) | 2,000 reserve |
| LiveKit | about 60 participant minutes | Build plan, $0 |

- After the run, cap-relevant spend is expected at about $8.5–8.8, with a worst case of about $9.70. That is inside the $10 stop and about $5.30 below the $15 cap.
- The ledger also enforces the $10 stop live: if reached, the session ends.
- Duration: about 25 minutes, plus about 30 minutes of checks.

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
