# CP9.8 K7 report: K5 refinements, consolidated capacity and financial verification, evaluation plan

**Date:** 17 Dec 2026.
**Status:** K7 is implemented and verified **offline**. It is not owner-accepted and not live-validated. All commits are local. Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.

**Confirmed:**
- **zero paid activity**: no model, provider, research, fact-check or reassessment call;
- **no remote push**;
- **no integrated CI**;
- no limit, provider, model, migration or dependency change;
- no historical ledger change.

## 1. Baseline and local commit inventory

**Starting point (verified before any change):**
- Local HEAD `0d328c9`.
- Remote `feature/phase-9-lucy` at `d794ce8`.
- Clean worktree.
- Migration head `app_0016`.
- Dependencies unchanged since `d794ce8`.

**Local commits since the remote baseline, oldest first:**

| Commit | Content |
|---|---|
| `be8a9a0`, `ae57e1d` | K4 and its report |
| `eb6fba2`, `77d18c3` | K4 closure and acceptance record |
| `69b4929`, `0d328c9` | K5 and its completion fix |
| `ca7cbb7` | **K5 refinements**: compact Talk, unfinished recognition, disconnection |
| `c892b64` | **K7 output enforcement** and unknown usage |
| `8e41fa5` | **K7 consolidated verification**: nested fact-checks, simulations, PostgreSQL |
| `d693d17` | **K7 mutation closure** (tests only) |
| *(this commit)* | Documentation only: this report, the decision rows and the evaluation plan |

`d693d17` is the frozen, regression-tested code commit (§14). Later commits change only `docs/`. Since `d794ce8`: no migration (head still `app_0016`) and no dependency change.

## 2. K5 acceptance and targeted refinements

**Recorded:**
- K4 closure confirmed (P9-CP98-K4-CONFIRMED);
- K5 accepted offline (P9-CP98-K5-ACCEPTED), with its regression evidence as reported. The `69b4929` run was not failure-free: six genuine headless Chat-client failures, fixed at `0d328c9`, then a targeted rerun of 100 passed and 1 skipped, which was not a complete final-commit regression;
- the local/demo transport limitation is an accepted deferral with a CP9.10 obligation (P9-CP98-DEMO-TRANSPORT).

**Refinements (P9-CP98-K5-REFINE, `ca7cbb7`):**

**Conversation-first layout.** The large Talk panel (a 112 px orb, a heading, the privacy note and Continue in Chat) is replaced by a **compact strip** between the conversation and the composer. It contains:
- the state words;
- the controls (`role=group`, "Talk controls");
- the prominent paused banner with Resume.

Changes that support it:
- **One animated status orb.** The bar's orb (32 px in Talk) carries the state, with its words; the panel's large orb is gone, kept for CP9.9 Presenter.
- **The composer stays usable while Talk is on.** Typed messages already went through the Talk room under the one owner lock and admission; the composer had simply been hidden.
- **Continue in Chat** is dropped from the live strip: the Chat | Talk switch sits directly above. It remains in the placeholder.
- **The privacy note** shows in full until Talk starts and is not repeated once it is on.
- The existing components and styles are reused: no framework, no new state machine.

| Width | Transcript, Chat | Transcript, Talk on | Talk strip | Strip with paused banner |
|---|---|---|---|---|
| 1280 | 564 px | 516 px | 48 px | 103 px |
| 768 | 325 px | 325 px (the card grows) | 48 px | 134 px (banner text wraps) |
| 390 | 382 px | 382 px | 110 px (controls wrap) | within 220 px |

At all three widths:
- order: conversation, strip, composer;
- exactly one orb, animated;
- no horizontal overflow;
- the paused banner is shown inside the strip.

**Lifecycle refinements:** see §4. **Typed replies** stay whole: no Chat streaming was added.

## 3. Updated synthetic screenshots

These are synthetic, from the offline browser test. They are kept outside the repository and sent with this report:
- `k5_1280.png`, `k5_768.png` and `k5_390.png`: Talk on, Lucy stopped after an interrupted spoken answer, with the paused banner and Resume, the "said" tag and the collapsed unspoken remainder;
- `k5r_768_disconnected.png`: Talk disconnected, with the truthful words and only Start enabled.

## 4. Unfinished recognition and disconnection

**Unfinished ("cancelled") recognition.** LiveKit 1.9.1 sends no cancellation for an interim-only owner segment. The transcription output closes a segment, and only then opens a new id, when a final arrives or the track changes; an unfinished segment otherwise stays open and its text is replaced by the next speech. The two **authoritative** signals used are:
1. a **newer owner segment** started, so the earlier one will not finish;
2. the owner turned the **microphone off** (Mute, Chat, End, or disconnection).

Behaviour:
- Such a bubble is marked "not finished": dimmed, labelled, and announced to screen readers as "You, not finished".
- It is **never saved** and never made a message. Recognition persistence is unchanged: only final messages are kept.
- If more words arrive for the same segment, it is live again, and a final restores it normally.
- It no longer counts as "Hearing you", so the orb cannot be stuck there.
- It is removed when the saved exchange is drawn.
- **No timer** removes ongoing recognition.

Room, segment and fixture identity safeguards are unchanged. Where neither signal applies, the safest fallback is the existing one: a dimmed provisional bubble, replaced in place by the next utterance in the same segment.

**Disconnection** (stand-in room in a real browser):
- Only the **current** room's loss changes the page.
- The orb and its words say "Disconnected". The state line says plainly that Talk was disconnected, that nothing more is being heard, and how to carry on.
- Only Start is enabled; there are no RPCs and no analysis.
- A late state or late words from the lost room change nothing.
- Starting again gives a new room. The **old room's late disconnect never ends the new Talk**: this was a genuine defect, found and fixed.
- A late `lucy.voice` state used to be accepted whenever no room was current; it is now accepted only from the current or connecting room (fixed).

**Failure presentation.** Failures are said in words and the orb never stays active:
- a failed spoken turn: the reply is delivered as failed and the orb returns to Listening;
- a refusal that pauses Talk: "Talk unavailable", with the worker's message;
- a typed message that cannot be sent: the orb settles back to Talk's own state.

The reserved `failed` orb state stays unused: there is no authoritative signal for it, and none was invented.

## 5. Input-sizing calibration evidence

**Historical evidence used.** Only evidence already held locally:
- **Gate L1 Run 3:** provider-reported, n = 29 single calls, typically about 4.5k uncached + 3.1k cached = about **7.6k input tokens**, on every Brentford turn at the full 12-turn window. Commit `713048e`; instructions 21,020 characters.
- **Stage 4A:** a live two-call portfolio review, 20,120 input tokens in total (qualitative support only).

**Method.** The Run 3 request was rebuilt **at its own commit**, in a scratch worktree, through its real engine and Responses adapter (21 tools, Talk mode, a full spoken window). The rebuilt instruction length matched Run 3's documented 21,020 characters exactly. Each rebuilt request was then sized with **today's** estimator.

| History in the window | Today's admission estimate (stress ratios ×1.05) | Calibrated ratios | Run 3 reported | Estimate / reported |
|---|---|---|---|---|
| Short spoken (1,541 characters) | 10,910 | 9,121 | about 7,600 | about **1.44×** |
| Typical spoken (2,591 characters) | 11,263 | 9,417 | about 7,600 | about **1.48×** |
| Window cap (9,941 characters) | 13,732 | 11,492 | (not observed) | — |

**Conclusion.** For that configuration (instructions, schemas and history), admission is conservative by about 40–50%, and the calibrated ratios by about 20–24%. The policy is **unchanged**: no ratio was loosened, the margin stays 1.05, and the reservation stays 108,000.

**Limits:**
- Run 3's exact per-turn window lengths were not retained, only "typically".
- Run 3 had **no tool results**, so the 2.2 characters-per-token ratio for tool output has no live evidence. Its basis is still the Stage 4A o200k measurement.
- K3, K4 and the persona have grown the payload since; the K4 capacity figures (§8) cover the current payload.
- The live evaluation's `sizing` pairs will be the first estimate-against-reported evidence for the current payloads and for tool results (§15).

Estimates from character ratios are **not** provider token counts and give no absolute guarantee.

## 6. Cumulative output-token enforcement

Before each dispatch (`c892b64`):
- The remaining output allowance is `2,400 − output counted so far`. Output counts as the provider reports it, **reasoning tokens included**: `output_tokens` already contains them.
- The request asks for `min(700, remaining)`. The Responses body carries that `max_output_tokens` and is never above the model's own 700.
- Below 16 (the provider's minimum), nothing is sent: `turn_limit:output_allowance_call_N`. In practice the existing reserved-room rule already refuses earlier (600 per call), so this floor is defensive.
- **Worst case:** 1,800 + 700 = 2,500 before; **1,800 + 600 = 2,400 now**.
- The existing truthful bounded outcome is used, with no automatic retry. Reported usage is always settled in full.

**Missing or malformed usage** (absent, non-integer, boolean, negative, or more cached than input) is **unknown, never zero**:
- For admission it counts as the call's whole input estimate and its whole requested output.
- The turn then settles as unknown, at its whole reservation of US$0.30, as a wholly unreported turn already did. The one exception: if what was reported already exceeds the reservation, that is charged in full.
- **This corrects a gap.** Before K7, one unknown call in an otherwise reported turn was settled on the reported calls only, under-charging. Malformed counts also read as 0.

**Provider overrun** (reported above the requested bound): charged in full, counted in `output_overrun`, and the next call is bounded by what is actually left.

**Tests** (real adapter, request body inspected): exact boundary, below, between, above (refused unsent, not retried), reasoning-heavy, six malformed forms, unknown usage (admission and settlement), overrun, floor, diagnostics.

**Limitation:** the requested maximum does not guarantee the provider can never exceed it. Settlement charges what is reported.

## 7. Nested fact-check safeguards

These were verified with the real engine, real fact-check tool and service, real budget and offline transports, and on PostgreSQL:

| Property | Result |
|---|---|
| Own reservation | US$0.15625 (estimate US$0.125); its own lookup id, activity `fact_check`, `nested_in_turn`; recorded between the turn's reservation and the turn's settlement |
| Sizing and output bounds | One provider call; `max_output_tokens` 1,500 = its output reservation; at most 3 searches = its search reservation; the question at most 300 characters (instructions at most 6,000) |
| Eligibility | Odds, prices and value questions are refused before any reservation |
| Frequency | The runaway count includes the parent turn; at the limit the check is refused unsent; a spoken turn's check is reserved on the **voice** channel, through the worker |
| Programme, month and session capacity | Session ceiling = month-to-date + allowance (as the launcher sets it). Turn + check fit exactly at US$0.456250 and are refused at US$0.456249. **An admitted parent never carries the check past the ceiling** |
| Concurrency | The evaluation profile (1 in flight) refuses the turn itself when another lookup is open. The private profile (2) allows the check as the single extra; never a fourth. PostgreSQL: 4 simultaneous checks with room for 2 → exactly 2 admitted, the committed total within the ceiling |
| Settlement | Actual usage in full and once; failed, timed-out and unknown usage settled once (unknown at the reservation); never retried |
| Superseded or cancelled | A superseded turn never starts its check (no reservation, no provider call) |
| Duplicates | One check per turn; a repeated question is answered from the 30-minute cache, never charged twice |
| Attribution and provenance | An outside, sourced report, labelled "not your sealed research evidence"; never an adjustment |

No launcher no-fact-check switch was added. The reservation is unchanged and no research capability was added.

## 8. Representative and pathological capacity evidence

These are estimates from character ratios. The K4 capacity tests were re-run unchanged with K7 output enforcement.

| Case | Per-call input (calibrated) | Total | Stress total | Outcome |
|---|---|---|---|---|
| Realistic worst case (maximal profile, full Talk window, index at maximum, two prefetched matches, a full recall page, 3 tools) | 16,847 / 21,746 / 24,332 / 27,025 | 89,950 | 102,348 | Completed; every pre-dispatch estimate (19,888 / 25,734 / 28,819 / 32,031) ≥ the stress count |
| Pathological six-tool turn | 16,847 / 21,746 / 26,586 / 29,449 | 94,628 | 104,938 | Completed; under stress, optional recall withheld before call 4 (estimate 34,924 > room → 32,061) |

Output across those turns: three tool steps of 120 plus a reply of 450, with every bound at 700.

**K7 cases:**
- unknown usage: admission refuses the fourth call (2,100 counted output);
- input room: an unknown first call's whole estimate is counted, so the third request is refused unsent;
- overrun: the next call is bounded by actual usage.

**Recall withholding** removes only the prefetch and `earlier_discussion` outputs (marked omitted). Analytical results, the owner's words and the window are never trimmed, so non-essential memory can be withheld without changing analytical meaning (K4 tests).

## 9. Financial and frequency verification

**Re-verified against the integrated K4, K5 and K7 code** (K6 suites in the regression, plus the K7 additions):
- programme, month and session ceilings;
- exact boundaries and rounding down to the millionth;
- open and concurrent reservations, on PostgreSQL;
- single evaluation session;
- owner and evaluation-database isolation;
- month boundary;
- programme continuity across months ("January never replenishes");
- historical reconciliation;
- review-point notices;
- unknown and failed settlement;
- full charging of reported usage;
- no duplicate settlement (idempotence, and `settled_twice` = 0 in every simulation);
- price validity.

**Frequency:**
- One owner-level count, 30 Chat / 45 Talk per 600 s; 108 a day, shared.
- **Natural-pace Talk cannot reach 45 per 600 s**: Lucy's speech takes time. A burst of short exchanges meets the guard after 44 turns + 1 check (45 counted) and is refused truthfully 18 times, never charged.
- Recall, transcript redraw, Resume and room renewal add no count and no reservation.

No ordinary, beta or public limit changed.

## 10. Synthesis accounting and lifecycle verification

The simulations run the **real** `VoiceController`, `TextBridge`, `TextHandler`, engine, budget and `VoiceMeter`, with speech through the worker's own synthesis gate and playback reported as LiveKit does.

**Exercised:**
- recognition metering;
- synthesis metering against the 50,000 evaluation allowance (at most about 17,000 used in 30 minutes);
- room renewal;
- Chat/Talk switching;
- Stop then **Resume** (the owed answer from its first unheard sentence: no model call, no reservation, no saved row);
- Wait then "go on";
- audible interruption (cut after one sentence) and pre-audio interruption;
- a correction;
- muting (no audio admitted; no reservation);
- end (meter closed; every synthesis reservation settled once);
- financial refusal during Talk (§11).

K2's suites (in the regression) cover automatic recovery bounds, supersession, delivery expiry and failed synthesis. Counters keep their scope across transitions: synthesis is counted from the ledger across rooms (K6), recognition per session. Heard and generated text stay distinct. The orb, transcript and controls follow authoritative states (§4).

## 11. Results of the 20-, 25- and 30-minute simulations

**Configuration:**
- session ceiling = month-to-date (0 here) + US$6.00 (the representative Talk allowance);
- synthesis allowance 50,000 characters;
- the launcher's frequency profile;
- approved voice prices.

**Time is simulated**: listening seconds plus Lucy's speech at about 14 characters a second. It is not measured latency or playback. Token sizes are planning figures (§16). Figures vary by a few seconds of recognition between runs.

| | 20 min | 25 min | 30 min | 30 min conservative | Burst | US$1.00 allowance |
|---|---|---|---|---|---|---|
| Owner events | 45 | 57 | 65 | 50 | 89 | 50 |
| Turns admitted / completed | 32 / 32 | 40 / 40 | 48 / 48 | 36 / 36 | 44 / 44 | 5 / 5 |
| Refused | 0 | 0 | 0 | 0 | 18 runaway_guard | 31 budget |
| Superseded / failed | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Model calls / tool calls | 46 / 14 | 58 / 18 | 69 / 21 | 51 / 15 | 67 / 23 | 8 / 3 |
| Input tokens (of which cached) | 732,740 (142,600) | 934,260 (179,800) | 1,113,820 (213,900) | 978,700 (0) | 1,089,820 | 132,475 |
| Output tokens | 12,320 | 15,440 | 18,480 | 21,600 | 4,480 | 3,110 |
| Nested fact-checks (settled) | 1 (US$0.05) | 1 (US$0.05) | 1 (US$0.05) | 1 (US$0.05) | 1 | 0 |
| Recognition (simulated s) | 1,192 | 1,459 | 1,737 | 1,763 | 296 | 822 |
| Synthesis characters | 9,561 | 11,541 | 13,752 | 16,812 | 2,731 | 3,513 |
| Conversation / voice US$ | 1.65 / 1.03 | 2.10 / 1.25 | 2.51 / 1.49 | 2.72 / 1.74 | 2.29 / 0.28 | 0.37 / 0.46 |
| **Settled US$** | **2.73** | **3.40** | **4.04** | **4.50** | 2.62 | **0.83** |
| Sum of reservation estimates US$ | 7.81 | 9.73 | 11.65 | 8.77 | 10.69 | 1.20 |
| Session left (of 6.00) | 3.27 | 2.60 | 1.96 | 1.50 | 3.38 | 0.17 of 1.00 |
| Programme left (of 10.784278)* | 8.06 | 7.38 | 6.74 | 6.28 | 8.16 | 9.95 |
| December left (of 14.400258)* | 11.67 | 11.00 | 10.36 | 9.90 | 11.78 | 13.57 |
| Safeguard met | none | none | none | none | Talk frequency | session allowance |
| Coherent | yes | yes | yes | yes | yes | yes |

\* Last reported planning positions, not a fresh ledger read.

**"Coherent"** means all of the following:
- no open lookup;
- nothing settled twice;
- every synthesis reservation settled;
- nothing owed still running;
- a final state of listening, or off after ending in Chat;
- every completed exchange saved (owner and reply) and every refusal saved as its notice;
- Resume, renewal, mute and mode switches reserved and wrote nothing.

The **sum of reservation estimates** is the gross amount reserved over the session, one turn at a time (never concurrently), compared with what was settled.

**Recovery overhead:** acknowledgements, notices and resumed sentences are inside the synthesis figures. Resume re-voiced only the owed sentences.

## 12. Memory, privacy and approval integrity

These are preserved, and verified across K4, K5 and K7 in the regression:
- research-week retention and cleanup;
- owner isolation (RLS);
- Lucy-only memory, with Jenkins excluded;
- general thread 0 never a match or an analytical input;
- historical attribution;
- active-fixture authority;
- heard against generated;
- untrusted historical content (`RECORD_NOTE`);
- read-only recall and portfolio review;
- the CP9.7 collaborative safeguards;
- explicit approvals;
- correction withdrawal ordering;
- independently valid proposals kept;
- applied decisions kept;
- server-side refusal of obsolete or expired actions.

K7 shows in addition that **Resume, room renewal, transcript redraw and recall write nothing and reserve nothing**, so they cannot reauthorise or apply an obsolete action. A redrawn transcript shows a withdrawn card as stale and without a button (K5).

**Privacy:**
- unfinished recognition is never saved;
- nothing of Talk is in browser storage (only the page's existing UI preferences);
- no raw audio;
- no new provider retention, permanent memory or cross-week recall;
- diagnostics are numbers and codes only.

## 13. New tests and mutations

**New tests (39):**

| File | Tests | Covers |
|---|---|---|
| `test_cp98k5_refine_browser.py` | 2 flows | 1280; 768 and 390: layout heights, one orb, typing while Talk is on, unfinished recognition, failures, disconnection, stale rooms, storage |
| `test_cp98k7_output.py` | 18 | Output enforcement, unknown usage, overrun, floor, input room, diagnostics |
| `test_cp98k7_integration.py` | 9 | Nested fact-checks inside real turns |
| `test_cp98k7_simulation.py` | 7 | 20/25/30-minute, conservative, burst, small allowance, spoken attribution |
| `backend/test_backend_cp98k7.py` | 3 | Nested checks at the session boundary on PostgreSQL |

**Updated tests:**
- `test_cp98k5_browser.py`: the bar orb; control names;
- `test_cp96s2r.py`: the diagnostics keys gain three numbers.

**Mutations: 24 of 24 caught.** By area:
- input and output admission: 9, including the bound, its transmission, adapter clamping, unknown usage counted as zero, unknown settlement, malformed counts, the floor, overruns and the input room;
- nested reservation and concurrency: 2;
- the ceiling at the millionth;
- superseded tools;
- the spoken channel;
- duplicate settlement;
- synthesis counting;
- Resume;
- transcript and recognition: 3;
- stale-room and disconnection: 3;
- the composer in Talk.

Three were first missed and then caught by added tests:
- K7-9: the input room needed an unknown call with a large estimate;
- K7-12: a test passed **for the wrong reason**, because the fact-check cache answered before the budget; this was corrected;
- K7-14: the spoken channel is now checked through the worker.

K7-15 (duplicate settlement) is caught by the existing idempotence test.

## 14. Existing regression results

**Frozen run, commit `d693d17`:** the complete offline suite, 380 files on four PostgreSQL shards. The real-SDK suites ran alone. The worktree was clean before and after.

| Run | Result |
|---|---|
| Shard 0 | 1,608 passed, 28 skipped |
| Shard 1 | 1,795 passed, 4 skipped |
| Shard 2 | 1,647 passed, 28 skipped |
| Shard 3 | 1,990 passed, 1 skipped |
| **Total (380 files)** | **7,040 passed, 61 skipped, 0 failed, 0 errors** |
| Real-SDK suites, run alone (`test_cp98k1_sdk_harness`, `test_cp98k2_sdk_harness`) | **22 of 22 passed** |

Commit `d693d17` before and after the run, with 0 uncommitted changes both times. No reruns were needed.

**An infrastructure incident, stated plainly:**
- The first attempt was **invalid and was stopped**. After a container restart, two PostgreSQL clusters (5434 and 5435) only appeared to run: stale pid and lock files pointed at other processes. Their shards errored at database setup.
- The stale files were removed and the clusters started cleanly. All four were verified, and the whole run was restarted from scratch.
- No result from the invalid attempt is used.

**Development runs** (sharded, not frozen) before the regression: 79 Lucy files, 1,546 passed and 3 skipped, plus `caplog` setup errors when the logging plugin was disabled. Those files then passed with it enabled.

This is **not integrated CI**.

## 15. Remaining capacity uncertainty and live-validation obligations

**Capacity (P9-CP98-CAPACITY-RESIDUAL-K7, open for live calibration only):**
- the first live estimate-against-reported pairs for the current payloads and for **tool results**;
- the stress case above 108,000 input, if it occurs, charged in full and flagged;
- whether the provider honours `max_output_tokens`;
- the real cache share. Run 3 cached only about 3.1k; the representative cost assumes that, and the conservative case assumes none.

**Live validation (not claimed here):**
- personality and naturalness;
- recognition quality;
- playback synchronisation;
- conversational timing and latency;
- animation feel;
- the real disconnection and reconnection experience;
- the provider's behaviour on failures.

## 16. Revised comprehensive evaluation plan

The plan is [`docs/evaluation/cp98_comprehensive_evaluation_plan.md`](../../evaluation/cp98_comprehensive_evaluation_plan.md). Its shape:
- a Chat segment first, about 30 turns, to isolate personality and analysis;
- then a representative Talk segment of 20–25 minutes;
- a short scenario guide, not a script, with no forced jokes or endearments;
- the preview scorecard, plus callbacks, cross-match and general recall, historical against current values, portfolio, judicious fact-checking, the unified transcript, orb accuracy, recognition, turn-taking, Stop/Wait/Resume, playback synchronisation, latency, approval integrity and financial safeguards, each scored 1–5;
- no screenshots or manual evidence needed: content-free diagnostics, `reconcile` and the `sizing` calibration pairs are collected automatically.

The preview plan's profile procedure, Mac procedure and provider checklist are retained.

## 17. Expected and conservative evaluation costs

These are planning figures at the approved prices ×1.25. They are application charges, not provider cash.

| Segment | Expected | Conservative |
|---|---|---|
| Chat, 30 turns | US$1.57 | US$2.40 |
| Chat, 40 turns | US$1.98 | US$3.11 |
| Talk, 20 min | US$2.73 | about US$3.00 |
| Talk, 25 min | US$3.40 | about US$3.75 |
| Talk, 30 min | US$4.04 | US$4.50 |
| Provider-failure contingency | — | +US$0.75 (three turns settled at their whole reservation) |

**What the figures account for:**
- the K4 instruction, index and recall overhead;
- general persistence, and recall resent on every call;
- multi-call turns;
- one bounded fact-check per block;
- recognition and synthesis, including recovery and interruption;
- the ×1.25 factor;
- provider failures;
- the remaining programme and month.

Before K4, the deferred preview estimated about US$2.25 expected and US$3.70 conservative for 40 Chat turns. The K7 figures for 40 turns (US$1.98 / US$3.11) are of the same order. They now use the current payload and Run 3's observed cache share, and include fact-checks.

## 18. Recommended session allocation options

| Option | Allowances (`--cap`) | Expected | Conservative | Programme left (expected / conservative) |
|---|---|---|---|---|
| **1. Concise Chat, then representative Talk** (recommended) | Chat 3.00 + Talk 6.00 | US$4.30–4.97 | US$6.15–6.90 | about US$6.5–5.8 / US$4.6–3.9 |
| 2. Longer combined | Chat 4.00 + Talk 6.00 | US$6.02 | US$8.36 | about US$4.8 / US$2.4 |

- An allowance is a **ceiling, not a spending target**.
- Each session needs about US$0.50 of headroom for the reservations in flight.
- Each cap must fit the programme left when it starts; the launcher checks.
- The month can reset in January; **the programme cannot**.
- **Option 1** keeps room for a short follow-up after refinements.
- **Option 2** commits ceilings of US$10.00 against US$10.78 remaining, though it expects to spend about 60% of that.
- Option B fact-checks are included in both; the owner confirms them with the execution authority.

## 19. Integrated CI and feature-branch push readiness

**Ready for the owner's separate authority** to push the consolidated feature branch (`d794ce8..HEAD`, all `[skip ci]` commits) and run integrated CI. Readiness:
- the frozen complete regression (§14);
- ruff check and format clean;
- no migration or dependency change;
- docs-only commits after the tested commit.

**Not done:** no push and no CI. CI execution time is about 1–2 h of machine time. Any fixes it needs would follow its findings.

## 20. Updated remaining effort and checkpoint sequence

**Sequence:**
1. K7 review.
2. Push and integrated CI.
3. Provider checks, Mac update, profile and preflight.
4. The comprehensive evaluation: Chat, then Talk.
5. Reconcile and refine.
6. Remaining CP9.8: Stage C (latency, region, acknowledgement tuning, the allowance reviews P9-CP98-STAGEC-REVIEW-2), Stage D (dynamic keyterms, the production-microphone recognition test, voice research, verbal confirmation), Stage F (closure, integrated CI before it, CP9.8 acceptance and Gate L1).
7. CP9.9.
8. CP9.10.

These are planning estimates, not measured.

| Scope | Before (K5 report) | Now | Basis |
|---|---|---|---|
| K5 refinements + K7 (done) | within 8–16 h | about 7–10 h used | Not measured |
| Before the comprehensive evaluation | 8–16 h | **3–7 h** implementation | Review responses 1–2; CI fixes 0–3; evaluation preparation and preflight support 1–2 (CI machine time 1–2 h extra) |
| Owner evaluation time | about 1.5–2 h | about **1.5–2.5 h** | Chat 20–25 min, Talk 20–25 min, scoring, then provider checks of about 0.5 h before |
| Post-evaluation refinements (contingency) | 3–8 h | 3–8 h | Unchanged |
| CP9.8 remaining | 42–75 h | **35–64 h**, plus refinement contingency | See below |
| Phase 9 remaining | 87–154 h | **80–140 h** | CP9.8 35–64 + refinements 3–8 + CP9.9 22–36 + CP9.10 20–32 (the earlier upper figure carried 3 h that were not itemised; removed) |

**The CP9.8 figure** is the sum of:
- before the evaluation: 3–7;
- evaluation support and analysis: 3–5;
- Stage C: 7–11;
- Stage D: 6–10;
- Stage F: 5–8;
- the remaining live validation and Gate L1 work: 4–8;
- reviews and records: 5–9;
- CP9.8 acceptance documentation: 2–6.

None of these is counted twice. The 7–10 h already used is removed from the previous figures, together with the share of "before the evaluation" now done.

**Why so much remains after K7 and the evaluation.** The K-series made the offline foundations sound. Stages C, D and F are still live-facing work:
- latency and region tuning that needs valid live timings;
- recognition with a production microphone;
- voice research and verbal confirmation;
- the allowance reviews;
- closure, with integrated CI and Gate L1 itself.

Elapsed calendar time depends on review and owner availability.

## 21. Outstanding owner decisions

1. **K7 offline acceptance**, after independent review, including the K5 refinements (P9-CP98-K5-REFINE) and the output and unknown-usage policy (P9-CP98-K7-OUTPUT).
2. **Authority for the consolidated feature-branch push and integrated CI.**
3. **Evaluation format and allowances:** Option 1 (recommended) or Option 2 (§18), and Option B fact-checks or none.
4. Later, **separate paid execution authority** for the comprehensive evaluation, after CI, the provider checks and preflight.

Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.
