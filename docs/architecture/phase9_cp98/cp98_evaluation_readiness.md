# CP9.8 evaluation readiness: cost clarifications, Stage C/D/F reconciliation and tomorrow's sequence

**Date:** 17 Dec 2026, after K7 acceptance (P9-CP98-K7-ACCEPTED).
**Status:**
- documentation only; nothing here authorises a paid call;
- the comprehensive evaluation is planned for 18 Dec and needs separate execution authority;
- Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.

**Terms:**
- **"Offline"** means accepted offline: tests, simulations and review, no live provider.
- **"Live"** means evidence from a paid owner session.

## 0. Push and integrated CI (17 Dec 2026)

**Push.** A normal fast-forward push, `d794ce8..e75e74d`, to `feature/phase-9-lucy`, under the owner's authority. Checks before pushing:
- the remote was at `d794ce8` (the expected baseline);
- the worktree was clean;
- 13 local commits;
- the code identical to the frozen regression-tested `d693d17`: everything after it is under `docs/` only;
- migration head `app_0016`;
- no change to `pyproject.toml`, `uv.lock`, `package*.json` or `.github/`;
- the outgoing change set (16 files added, 23 modified; `.py`, `.md`, `.js` and `.css` only; no binaries) scanned clean: no credentials, keys, tokens, emails, private profile data, transcripts, raw audio, provider records or ledger data;
- the screenshots and scratch files stay outside the repository;
- the workflow has a single `checks` job and **no deployment step**, so the push could not deploy.

No merge, no force-push, no deployment.

**Integrated CI: run #246**, ID 50071896714, `workflow_dispatch` on `e75e74dd8a814cb38594b104a5519e42bc84b428`, which is exactly the pushed commit. It started at 14:08:47Z and ended at 14:10:59Z after about 2 minutes. **Result: FAILURE at test collection.**
- Lint, formatting, migrations, Supabase Auth and Node set-up passed ("All checks passed!").
- The test step stopped at collection: `7092 items / 2 errors / 2 skipped`, "Interrupted: 2 errors during collection". **No test ran.**

**Diagnosis: test defects, not product defects, and not caused by today's commits.**
- CI installs `--extra server --extra lucy` (the OpenAI SDK) and deliberately **not** the voice extras (`lucy-live`, `lucy-voice`: LiveKit, its plugins, `transformers`). That follows Stage A §12: the full suite must pass without the voice extras.
- Development runs locally with every extra installed, so the frozen regression (7,040 passed) could not see these.
- **Reproduced exactly** in a separately built CI-identical environment (`uv sync --frozen --extra server --extra lucy`): 7,092 collected, the same 2 errors.

| Defect | Where | Since | Cause |
|---|---|---|---|
| Collection error | `tests/test_cp98b_voice_worker.py:133` | `4b6b87f` (Stage B, 15 Dec) | The skip guard `importlib.util.find_spec("livekit.plugins.deepgram")` raises `ModuleNotFoundError` when `livekit` itself is absent: a dotted `find_spec` imports the parent first |
| Collection error | `tests/backend/test_backend_cp98_k2_voice.py:32` | `1f9b814` (K2, 16 Dec) | A module-level import of `tests.lucy_sdk_harness`, which imports `livekit.rtc` |
| 2 failures | `tests/test_cp98k1_timeline.py` (SDK version header; adapter fails safe on another version) | `dd942ab` (K1, 16 Dec) | They need the pinned SDK but have no skip guard |
| 4 failures | `tests/test_cp98l1_corrections.py` (pinned end-of-turn hook; detector registration; real server executor; failed prediction) | `b656532` (L1 corrections, 16 Dec) | Same |

- All six commits were on the remote **before today**, after the last green CI (#245, `a35088b`, 15 Dec). They had never run in CI.
- In the CI-identical environment the 122 CP9.6–9.8 test files gave **2 collection errors + 6 failures**, all listed above, and nothing else (1,798 passed).
- Beyond collection, the whole suite run locally with LiveKit hidden showed **no other voice-related failure**.
- One unrelated failure appeared under that load: `test_backend_cp7_integration::test_computer_only_mixed_and_void_rounds_through_publication`, an empty champions list. It **passed twice in isolation** and in the frozen regression: intermittent, not reproduced, recorded.

**Proposed narrow correction (test-only, not applied; needs separate authority):**
1. Guard the dotted `find_spec` with `find_spec("livekit") is None or ...`.
2. Put `pytest.importorskip("livekit")` before the harness import in `test_backend_cp98_k2_voice.py`.
3. Give the 6 failing tests the same "lucy-voice extra not installed" skip marker the file's other SDK tests already use.

**Effect:**
- CI skips **11** SDK-dependent tests: 3 voice-worker, 2 K2 PostgreSQL voice, 2 K1 timeline, 4 L1 corrections. They keep running in the local extras environment, where all passed in the frozen regression.
- No product, workflow, dependency, timeout or test-selection change; no assertion weakened.
- Effort about 0.5 h, then one CI run (about 75 min of machine time; the last green run took 66 min for 6,401 tests, and the suite is now 7,092).

The alternative, installing the voice extras in CI, would change the workflow and dependencies, add model downloads, and contradict Stage A §12. It is not recommended.

**Infrastructure incidents during diagnosis.** The container restarted twice today; each time the local PostgreSQL clusters came back with stale pid or lock files and only appeared to run. The affected runs were discarded and the clusters restarted cleanly. Every result above comes from complete runs on verified databases.

## 1. Evaluation cost-allocation clarifications

**1.1 The US$0.75 provider-failure contingency.** It is three turns whose usage is unknown, each settled at the whole US$0.30 reservation instead of about US$0.05, so about US$0.25 extra each. Proposed split, roughly by turns:

| Session | Contingency | Conservative with contingency |
|---|---|---|
| Chat (30 turns) | 1 turn, US$0.25 | US$2.40 + 0.25 = **US$2.65** |
| Talk (20–25 min, 32–40 turns) | 2 turns, US$0.50 | US$3.00–3.75 + 0.50 = **US$3.50–4.25** |

Capacity never moves between sessions. Each session has its own `--cap` and is checked separately.

**1.2 Does US$3.00 cover Chat?**
- **Headroom.** A Chat turn is admitted only while committed + US$0.30 ≤ the ceiling, and a nested fact-check only while committed + US$0.15625 still fits beside its turn. Chat has no voice reservations. Turns therefore run until about **US$2.70** is committed; a fact-check can be refused from about US$2.54.
- **K7 conservative case:** US$2.65 with contingency. It fits, but **only by about US$0.05**.
- **Preview-model conservative case:** about US$0.0925 a turn, from stress ratios, 700 output tokens every call and a heavier portfolio mix. Thirty turns would be about US$2.78 plus US$0.25, more than the US$2.70 usable. Chat would then be **shortened by about 2–4 turns**: refused truthfully, never charged.
- **Conclusion.** US$3.00 covers the expected case comfortably (about US$1.57) and the K7 conservative case narrowly. It does not fully cover the preview-model conservative case. Options are in §1.6.

**1.3 Stopping or shortening if Chat approaches its ceiling.** The page's AI allowance card shows what is left of the session.
- **At about US$0.60 left** (about two turns): wrap up. Skip the remaining optional scenario items (general chat, the second match) and use the last turns on scorecard areas not yet seen.
- **Below US$0.456:** Lucy can no longer fact-check, and says so. Ordinary turns continue.
- **Below US$0.30:** every turn is refused before any call, with the allowance message. Nothing is charged; stop there.
- Never restart Chat with a new allowance to continue; that needs a new decision.
- The Talk session is unaffected: separate allowance, separate preflight.

**1.4 Does each cap fit the programme when its session starts?** The planning figures (programme left US$10.784278; December left US$14.400258) are not a fresh ledger read. The preflight reads the real figures and refuses a cap that doesn't fit, counting open reservations in full.
- **Chat start:** 3.00 ≤ 10.784278. Fits.
- **Talk start:** the programme left is 10.784278 minus the Chat spend. Worst case, Chat spends its full 3.00: 7.784278 ≥ 6.00. Fits. Expected Chat spend (1.57) leaves 9.21.
- **Month:** both caps together (9.00) fit December's 14.400258. A January start would reset the month but **not** the programme.

**1.5 Why the 40-turn Chat estimate is lower than the preview's.**
- Preview: US$2.25 expected, US$3.70 conservative.
- K7: US$1.98 expected, US$3.11 conservative.

The K4 overhead is included in both. The difference comes from changed assumptions:

| Assumption | Preview (before K4) | K7 recalculation | Effect |
|---|---|---|---|
| Prompt caching | None assumed | Run 3's observed about 3.1k cached tokens per call (representative); none (conservative) | Lowers K7 expected by about 10% |
| Output tokens | Expected not stated per call; conservative 700 on every call | 80 per tool step and 350 per reply (representative); 120/550 (conservative) | Lowers both, mainly conservative |
| Heavy turns | 2 portfolio comparisons (about 48,400 input each) expected; 5 conservative | Two-tool turns (about 33k input total) at 2 in 30 | Lowers both |
| Turn mix | Every turn substantive | Includes short replies (3 in 30) and acknowledgement-length turns | Lowers both |
| Fact-checks | 2 at their reservation (conservative) | 1–2 at reported usage (about US$0.05) | Lowers conservative |
| Base input per call | About 13,000 (Chat window average) | 12,000 at the start, growing to about 16,000 with the window | Similar |

**Recommendation:** plan Chat against the **higher of the two models**. That is the preview's conservative rate, about US$0.09 a turn, because the K7 representative model has not yet been checked against live usage of the current payload.

**1.6 Chat allocation options (owner decision; no ceiling changes in either).**

| Option | Chat cap | Talk cap | Total of caps | Covers |
|---|---|---|---|---|
| **A** (as preferred) | US$3.00 | US$6.00 | US$9.00 | Expected and K7 conservative. Under the preview conservative model Chat may stop about 2–4 turns early, which is accepted and truthful |
| **B** | US$3.50 | US$6.00 | US$9.50 | The preview conservative model with contingency (about US$3.03 + US$0.30 headroom) |

**The independent reviewer's preference (A) is workable.** B is offered only if the owner prefers not to risk a shortened Chat.

**1.7 Simulated durations: how they relate.**
- **Total simulated duration** = owner listening gaps + Lucy's speech (synthesised characters ÷ about 14 per second). Model processing is simulated as **zero time**.
- **Recognition** is metered for the whole time Talk listens. The microphone stays open while Lucy speaks, so recognition covers almost the whole session; only muted or Chat time is excluded. At 30 minutes: recognition 1,737 s, about **96% of the 30.1 minutes**.
- **Synthesis time** (13,752 characters, about 16 minutes) lies **inside** the recognised time; the two **overlap**, they do not add up.
- **In a real session** model latency adds time, with the microphone open and metered, so fewer turns fit into the same minutes. Per minute, the voice cost is about the same as simulated; the conversation cost per minute is somewhat lower. The simulated per-session totals are therefore a slightly conservative guide for a fixed duration.
- **Not shown by the simulations:** provider failures, supersession under real concurrency, and measured latency. The conservative simulation is not an absolute worst-case provider-failure scenario. Failures are covered by the contingency and by the regression.

## 2. Stage C, D and F: requirement-level reconciliation

**Sources:**
- Stage A §11–12 (stage scope and acceptance criteria);
- decision rows D2, D4, D7, D8, D11, D12, B2-SPOKEN-CONFIRM, STAGEC-DEBT, STAGEC-REVIEW-2, DAILY-108;
- the Gate L1 records;
- the run 3 diagnostics.

**Latency targets and exceptions are unchanged:**

| Measure | Target |
|---|---|
| First audio | about 2 s |
| Interruption | 0.5 s |
| Research completion | 90 s |
| Research acknowledgement | 2 s |
| Recognition | ≥ 90 % |

**Column key:**
- **Tomorrow?** Can the missing evidence come from the 18 Dec evaluation?
- **Impl.?** Is implementation needed first?
- **Paid separate?** Is a separate paid session needed?
- **Effort** is incremental hours, for planning.

### Stage C: conversation management

| # | Requirement (reference) | Implementation status | Offline evidence | Live evidence | Still missing | Tomorrow? | Impl.? | Paid separate? | Effort |
|---|---|---|---|---|---|---|---|---|---|
| C1 | **Latency measurement** by turn type: first audio (both measures), first substantive, completion, interruption, interruption to next (D2; Stage A §8.1; P9-CP91B-LATENCY-EXCEPTION) | Instrumentation implemented: K1 D-TIMELINE, browser playout probe, content-free timeline | K1 accepted | Runs 1, retry and 3: far from targets; Run 3 recorded 0 turn events (fixed in K1) | Valid per-turn-type measures with the fixed instrumentation; owner decision on the exceptions | **Yes**, automatic and content-free during Talk | No | No | 1–2 (analysis) |
| C2 | **Region assessment** (LiveKit project in Brazil; run 3 §6) | Not started; it is a provider setting | — | Region share not separable before K1 timings | A server-side breakdown (endpointing, network, model, synthesis), then a region decision | **Breakdown: yes.** A region comparison needs a provider configuration change | No | **Only if** the breakdown implicates the region: one short comparison session after an owner decision | 2–4 |
| C3 | **Acknowledgement and turn-taking tuning**: selective acknowledgements (D2), barge-in policy (D7), false-interruption resume, endpointing, the optional 2.5 s acknowledgement (run 3 e), the back-channel hook (STAGEC-DEBT) | K2 lifecycle: Stop, Wait, Resume, recovery, the back-channel gate, acknowledgements for slow tools | K2 accepted; pinned hook test | Pre-K2 runs only | Live behaviour of the K2 lifecycle; tuning values (false-interruption timeout, endpointing delays, whether the 2.5 s acknowledgement is needed) | **Yes** (evidence) | **Yes** (tuning, after the evidence) | Re-check in the final rehearsal (F1), not a separate session | 3–6 |
| C4 | **Interruption: at least 10 samples**, median and maximum against 0.5 s (Stage A §12 C) | Probe `barge_to_silence_s`; server interrupt events | K2 accepted | Run 3: 5 interrupt events, not measured | 10 or more natural cut-ins in one session | **Yes**, if about 10 cut-ins happen naturally in Talk | No | No | Inside C1 |
| C5 | An in-flight call completes and is settled exactly; no further tool after barge-in (D7) | Implemented | K2, K7 superseded test | Not observed with K2 | Live observation in the reconciliation | **Yes** | No | No | — |
| C6 | **A background completion is announced only in a gap** | Depends on research by voice (D1), not implemented | — | — | Everything | **No** | **Yes** (D1) | Yes, research is paid; fold into the final rehearsal | Inside D1 |
| C7 | Match switching keeps facts separate | Implemented (C1 context, K4 authority) | Accepted | Run 3: the switch was correct (history 0) | Live with K4 recall | **Yes** | No | No | — |
| C8 | **Reconnect grace** | A lost room shows truthfully; no automatic reconnect (K5-REFINE) | Accepted | — | A decision: is automatic reconnect needed, or is the truthful manual restart enough? | Only if it happens naturally | Only if required | No | 0–3 |
| C9 | **P9-CP98-STAGEC-REVIEW-2**: 108 lookups a day and 45 per 600 s against representative use | Unchanged by design | Simulations: natural-pace Talk cannot reach 45 per 600 s; a burst is refused truthfully | Gate L1 retry (fragmentation, before C2/C3 fixes) | Real frequency and spend from a representative session; owner decision before deployment | **Yes** (ledger) | No | No | 0.5–1 |

### Stage D: functional voice integration

| # | Requirement (reference) | Implementation status | Offline evidence | Live evidence | Still missing | Tomorrow? | Impl.? | Paid separate? | Effort |
|---|---|---|---|---|---|---|---|---|---|
| D1 | **Research by voice**: research offer and **verbal confirmation** (D4), for full match research and bounded reassessment; tied to one authenticated, unexpired pending action through the same server-side service as a click | **Not implemented.** Temporary rule B2: a spoken reassessment request draws a card that needs a click; no voice-initiated research | B2 accepted | — | The whole D4 flow and its safeguards (affirmative ambiguity, duplicate finals, staleness, replay, single use) | **No** | **Yes** | **Yes**: a paid research run to validate; fold into the final rehearsal | 4–7 |
| D2 | **Cards referenced in speech**; reassessment offer by voice | Lucy says a card can be confirmed on screen (B2) | Accepted | — | Live observation | **Yes** (without clicking) | No (verbal confirmation is D1) | No | — |
| D3 | Portfolio and hypotheticals by voice (read-only) | Same engine and tools in Talk | Accepted (K4 portfolio recall, CP9.7 tools) | — | Live observation | **Yes** | No | No | — |
| D4 | **Dynamic prioritised keyterms** (owner proposal, Stage A §11) | **Not implemented**; static `football-v2` (94.83 % on a MacBook microphone) | Static list tested | 55/58 in the spike | Fixture and context-prioritised terms within Deepgram's 100 limit | **No** | **Yes** | Validated by D5 | 2–3 |
| D5 | **Production-microphone recognition ≥ 90 %** (D12; Stage A §12 D) | Untested | — | MacBook microphone only | A fixed-card recognition test with the production or YouTube microphone and room, conditions recorded | **Not recommended tomorrow.** A scored fixed card is not a natural conversation, and in Talk every phrase starts a paid turn. A recognition-only run of the spike's T4 tooling costs cents (Deepgram only) | Re-use the spike T4 tooling; ideally after D4, so it is tested once | **Yes**, tiny: recognition only, separately authorised | 1–2 |
| D6 | No voice path writes acceptance or Your View; portfolio modifications and user-initiated API-Football calls prohibited (**explicit approval boundaries**, D4) | Implemented; click-only paths | Accepted (B2, K2-C4, K4, K6 readiness) | — | Live observation | **Yes** | No | No | — |
| D7 | An ambiguous fixture produces a question | Implemented (C1 context and resolution tools) | Accepted | — | Optional live observation | Optional | No | No | — |

### Stage F: integrated acceptance and closure

| # | Requirement (reference) | Status | Still missing | Tomorrow? | Impl.? | Paid separate? | Effort |
|---|---|---|---|---|---|---|---|
| F1 | **Owner rehearsal**: a natural 10–15 minute conversation covering research, collaborative reasoning, portfolio, interruption and text/voice switching (Stage A §12 F) | Everything except voice research is exercisable now | Research by voice (D1), and re-checking the Stage C tuning | **Mostly.** Tomorrow's Talk covers it except voice research | D1, then C3 tuning | **One final combined live session** after C/D: rehearsal + voice research + D5 | 2–3 |
| F2 | **Privacy verification**: no raw audio, no interim recognition persisted, no content in logs, no browser storage, provider retention | Offline accepted (K-series) | A live checklist on the evaluation's own records | **Yes** (reconcile, diagnostics, page storage) | No | No | 0.5–1 |
| F3 | **Financial reconciliation** including voice units and provider cash | `reconcile` implemented | Live reconciliation; Run 3 cash reconciliation still outstanding | **Yes**, after the session | No | No | 1 |
| F4 | **Integrated verification**: one consolidated CI run | Run #246 on `e75e74d` **failed at collection** (§0: test-only defects; correction proposed) | A green CI after the correction, then a final CI after the Stage C/D changes | — | — | No | CI machine time only |
| F5 | **Gate L1 acceptance** (D11; Stage A §12 L1): both first-audio measures and interruption against the targets, no functional regression, spend within its cap and reconciled, natural conversation as an explicit criterion | Attempted three times; not accepted | One valid live session with the K-series fixes | **Yes, if the owner designates tomorrow's Talk segment as the Gate L1 re-run** in the execution authority. Its cap is the US$6.00 allowance; no separate probe is needed | No | No | Inside C1 + 1 (record) |
| F6 | **CP9.8 closure**: owner acceptance of Gate L1 and Stages C, D and F, decision records, closure report | Open | Everything above | — | — | — | 2–4 |

**Satisfied by K1–K7, not reopened:**
- the lifecycle (Stop, Wait, Resume, recovery, corrections, expiry);
- the heard and generated distinction;
- memory and recall;
- the transcript, orb and controls;
- the financial, frequency and synthesis safeguards;
- the output and unknown-usage policy;
- the nested fact-check safeguards;
- the approval boundaries;
- privacy offline.

Each still needs **live** confirmation; the code is not reopened for that.

**Genuinely open:**
- C1/C4 live measures;
- C2 region;
- C3 tuning;
- C6 and D1 voice research with verbal confirmation;
- C8 (a decision);
- C9 (a decision);
- D4 keyterms;
- D5 production microphone;
- F1–F6.

## 3. Consolidating live validation

**Tomorrow's evaluation can collect**, with no separate paid session and no new implementation:
- C1 (all latency measures by turn type);
- C3 behaviour evidence;
- C4 (about 10 natural cut-ins in Talk);
- C5, C7, C9 evidence;
- D2, D3, D6;
- F2, F3;
- **F5 Gate L1**, if the owner designates the Talk segment as the re-run.

Plus the personality, memory and interface scorecard.

**Two additions to the scenario guide** (no extra cost):
- in Talk, cut in naturally about **10 times** across the segment rather than once;
- make **one spoken reconsideration request** and leave the card unclicked, to observe D2 and D6.

**Not tomorrow, and why:**

| Item | Reason |
|---|---|
| D1 research by voice and verbal confirmation (and C6) | Needs implementation and a paid research run |
| D4 dynamic keyterms | Needs implementation |
| D5 production microphone | Needs a fixed-card, recognition-only test |
| C2 region comparison | Needs a provider configuration change; only if C1 implicates the region |
| C3 tuning | Implemented after tomorrow's evidence |

None of these is folded into tomorrow, and no research or reassessment is added.

**Proposed sequence (minimal duplication):**
1. **18 Dec:** Chat, then Talk, with Talk designated as Gate L1 if the owner agrees. Then reconcile and analyse automatically.
2. **Offline:** refinements from the evaluation; C3 tuning; D1 voice research with verbal confirmation; D4 keyterms. Then integrated CI.
3. **One final combined live session:**
   - a recognition-only D5 run with the production microphone;
   - the F1 rehearsal including voice research (paid research authorised separately), confirming the C3 tuning and C6;
   - a region comparison only if C2 calls for it.
4. **Closure:** final CI, decision records, CP9.8 acceptance (F4–F6).

This plans **two paid live sessions in total** from now, plus the cents-level recognition run, instead of separate sessions per stage.

## 4. Remaining effort (planning estimates, not measured)

| Scope | Hours |
|---|---|
| Evaluation analysis and records after tomorrow | 3–5 |
| Refinements from the evaluation (contingency) | 3–8 |
| Stage C: C1 analysis 1–2, C2 2–4, C3 3–6, C8 0–3, C9 0.5–1 | 6.5–16 |
| Stage D: D1 4–7, D4 2–3, D5 support 1–2 | 7–12 |
| Stage F: F1 2–3, F2 0.5–1, F3 1, F5 record 1, F6 2–4, final-session support 1–2 | 7.5–12 |
| Reviews and decision records across C, D and F | 4–7 |
| **CP9.8 remaining** | **28–52 h**, plus the refinement contingency (3–8) |
| CP9.9 / CP9.10 | 22–36 / 20–32 (unchanged) |
| **Phase 9 remaining** | **73–128 h** |

**Reconciliation with the K7 report (35–64 h):** K7's "before the evaluation" part (3–7 h) is largely done (the push, the CI diagnosis and this readiness work); the test-only CI correction (about 0.5 h) and one further CI run remain. Gate L1 is folded into tomorrow instead of a separate session. Nothing is counted twice: Stage F's earlier 5–8 h now includes the final-session support. The Phase 9 figure is CP9.8 + refinements + CP9.9 + CP9.10.

**Owner time:**
- tomorrow about 1.5–2.5 h, plus provider checks about 0.5 h;
- the final combined session about 1–1.5 h.

**Elapsed calendar time** depends on review and owner availability. CI machine time is about 70–80 min a run.

## 5. Tomorrow's sequence (18 Dec): instructions ready, nothing to do today

All commands are one line, ASCII, macOS zsh, and stop at the first failure. **Steps 1–4 involve no paid call.**

1. **Provider checks** (owner, about 20–30 min; [evaluation plan §7](../../evaluation/cp98_comprehensive_evaluation_plan.md)):
   - OpenAI project budget, and whether it is enforced or informational;
   - December spend, and that the project is used only for this;
   - Deepgram and Cartesia balances;
   - the approved prices still current;
   - LiveKit Ship status.

   Send amounts only.
2. **Update the Mac** (fast-forward only). No dependency changed since the Mac's `15aee2c`, so no `uv sync`. Use `<COMMIT>` = the commit named in the execution authority (expected `e75e74d` or a later docs-only commit):

   ```bash
   cd ~/Desktop/diski9-p9 && [ "$(git branch --show-current)" = "feature/phase-9-lucy" ] && [ -z "$(git status --porcelain)" ] && git fetch origin feature/phase-9-lucy && git merge --ff-only FETCH_HEAD && echo "updated to $(git rev-parse --short HEAD)"
   ```

   ```bash
   cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --short HEAD)" = "<COMMIT>" ] && [ -z "$(git status --porcelain)" ] && echo "worktree OK"
   ```
3. **Private profile**, first time only: `profile-init`, then edit the file locally, then `profile-check`. See the [preview plan §4.3–4.5](../../evaluation/cp98_personality_preview_plan.md). Profile contents are sent to the model provider with each turn.
4. **Chat preflight** (read only; every line `OK`):

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight --cap 3.00
   ```
5. **Only with execution authority, start Chat**, then end it at a natural point or by §1.3, and reconcile:

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session start --cap 3.00
   ```

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile
   ```
6. **Talk preflight**, which reads the programme after Chat:

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight --voice --cap 6.00
   ```
7. **Only with execution authority, start Talk**, then reconcile:

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session start --voice --cap 6.00
   ```

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile
   ```
8. **Send** the two `reconcile` outputs and the scorecard (amounts and codes only, no screenshots).

**Not used:** `--development-rounds`, `--your-view-apply`. If a preflight fails, **stop** and send its figures: no cap is changed and no ceiling raised without a decision.

## 6. Owner decisions for the execution authority

1. **Chat allowance:** A (US$3.00) or B (US$3.50). Talk is US$6.00 in both.
2. **Fact-checks:** Option B (bounded autonomous) confirmed for both segments.
3. **Gate L1:** designate the Talk segment as the Gate L1 re-run, against the unchanged targets and exceptions.
4. **Scenario-guide additions** (§3): about 10 natural cut-ins; one unclicked spoken reconsideration.
5. **The execution authority itself**: commit, allowances, and confirmation of the provider checks.
