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

## 0b. Push and integrated CI #247 (17 Dec 2026)

**Push:** fast-forward `e75e74d..8038628` after the pre-push checks:
- product code differs from `d693d17` **only** in the two authority constants and their comments;
- no dependency, workflow or migration change (`app_0016`);
- the sensitive-data scan was clean;
- no deployment step exists.

**CI run #247**, ID 50094966812, `workflow_dispatch` on `8038628c6c1e20a9df2a66cd1fec883bc2108ea7`, which is exactly the pushed commit. It ran 15:57:26Z–17:06:42Z; the test step took 1:07:52. **Result: FAILURE, 1 test.**
- Lint, formatting, migrations, Supabase Auth and Node set-up: passed.
- Test suite: **7,092 passed, 21 skipped, 1 failed, 0 errors.**
- **The CI #246 collection failure is resolved:** collection was clean and the 11 SDK tests skipped as designed.
- **The intermittent championship test passed.**

**The failure:** `tests/backend/test_backend_cp97_stage4c_chat_browser.py::test_a_crash_gives_the_message_back`, from CP9.7 Stage 4C (`d4556ad`, 14 Dec).
- The assertion is that the owner's message and "Thinking" are visible in every one of 10 samples while a crashing turn runs.
- **Sample 0 was `{owner: False, thinking: False}`**; samples 1–9 were all correct. The message then went back into the box as designed.
- The test reads the transcript **immediately** after clicking Send, with no wait for the page's optimistic draw. On the CI runner the first read came before the draw.

**Diagnosis: a timing race in the test.**
- It does not reproduce locally: 6/6 passes in the CI-equivalent environment, 3 of them under heavy CPU load. It passed in today's frozen regression, the CI-equivalent complete run and the last green CI (#245).
- It is unrelated to the optional-dependency guards and the financial authorities. Neither touches the page's send path; the demo's usage text is the only visible change, in another component.
- **Not excluded:** K5's page changes (pushed at `e75e74d`; not exercised by CI before today because #246 stopped at collection) may add a few milliseconds before that draw. The **product behaviour the test protects held throughout the turn** (samples 1–9).
- Classification: a **test defect** (timing), exposed in CI. It is not a product defect, as far as the evidence shows.

**Proposed narrow correction (test-only; not applied, needs separate authority):**
- Before sampling, wait for the owner's message to appear (`waitForFunction` on the transcript containing it, a few seconds at most). The 10 samples then check that it **stays** visible with "Thinking" throughout the turn, which is the test's stated purpose.
- No assertion is weakened: a message that never appeared, or vanished mid-turn, still fails.
- Effort: minutes, then one further integrated CI run (about 70 minutes).

**Status at the time:** integrated CI was not green at `8038628`. The owner then authorised the test-only timing correction and one further run (§0c).

## 0c. CI #247 timing correction and CI #248 (17 Dec 2026)

**Correction (owner-authorised, test-only), `tests/backend/test_backend_cp97_stage4c_chat_browser.py`:**
- After clicking Send, the journey **waits for the owner's message to appear** in the transcript (`waitForFunction` on the exact message, bounded to `DRAW_MS` = 1,000 ms, inside the 3 s turn) and records how long the draw took. Only then does it take its existing **10** in-flight samples.
- The test now asserts that the draw happened within the bound and that all 10 samples were taken. Every original assertion is kept.
- The journey is shared by the file's four tests, so the same race is corrected in all four.
- No product code, product delay, global timeout or sample count changed.

**Intent preserved:**
- Every sample must still show the message **and** "Thinking". If the turn ended during sampling, "Thinking" would be gone and the test would fail, so the samples always lie inside the in-flight turn.
- Injected defects are all still caught (5/5): the message never drawn (the journey times out), "Thinking" absent, the message removed mid-turn, the wrong crash notice, the composer not restored.

**Verification (CI-equivalent environment):**
- the four tests **24/24** over six rounds, three of them under heavy CPU load;
- neighbouring CP9.7 browser tests **8/8**.

A product contribution to the draw latency (K5 page changes) is **not conclusively excluded**: the original CI #247 evidence is retained (§0b).

**Outstanding reliability issue (tracked, not corrected):** `tests/backend/test_backend_cp7_integration.py::test_computer_only_mixed_and_void_rounds_through_publication`.
- It failed in several complete local runs under sharded parallel load today.
- It passed in isolation (twice), in the frozen regression and in CI #245 and #247.
- Possible explanations: data isolation between tests sharing a database, a championship display-name collision ("Championship Dec-26" in the development stream), or ordering.
- **The root cause is not established.** Targeted investigation of test isolation and championship lookup is recommended.
- Not modified, skipped or weakened; not resolved because CI #247 passed.

**CI #248: GREEN.** Run ID 50116926830, `workflow_dispatch` on `02e41bab9c8ea5cc412a9dfb18cb43387f932c12`, which is exactly the pushed commit. It ran 17:42:04Z–18:58:51Z.
- Lint, formatting, migrations, Supabase Auth, browser tooling: passed.
- Test suite: **7,093 passed, 21 skipped, 0 failed, 0 errors** in 1:15:23.
- The corrected browser test and the tracked championship test both passed. The championship issue stays open: a pass is not a root cause.

**The evaluation baseline (Mac `<COMMIT>`) is `02e41ba`.** Its production code is identical to `8038628`, and it includes the approved financial authorities.

## 0a. CI #246 correction and revised authorities: verification before the push (17 Dec 2026)

**Test-only correction (P9-CP98-CI-CORRECTION):**
- A single helper tells an absent optional SDK (skip) from a broken one (fails loudly).
- **Environment A** (CI-identical, without the voice extras): collection clean, 7,099 tests; exactly 11 SDK-dependent tests skip; the SDK-independent tests in the same files run.
- **Environment B** (all extras): the four files pass with no skips (178); real-SDK suites 22/22.
- No assertion changed.

**Revised authorities (P9-CP98-AUTH-25-35):**
- Two constants changed, programme maximum US$25.00 and monthly ceiling US$35, with earlier values kept for the records.
- 20 superseded value expectations updated.
- 8 new boundary tests through the real launcher and admission paths.
- 7/7 boundary mutations caught.

**Complete suite in Environment A at the candidate commit:**
- 7,034 passed, 79 skipped, **1 failed**: `test_backend_cp7_integration::test_computer_only_mixed_and_void_rounds_through_publication`.
- This is the intermittent championship test recorded under CI #246. It is pre-existing (Phase 8, 2 Dec), untouched, and failed identically before the financial change. It passes in isolation, and it passed in the frozen full-extras regression and in the last green CI (#245).
- Per the owner's instruction it is **not modified, skipped or weakened**. If it fails in CI, the evidence is preserved and it is investigated separately.
- Likely cause (not yet established): data or ordering dependence. `champions` is empty only when the leaders have zero points, or when the board lookup by display name ("Championship Dec-26", development stream) finds another championship of the same name created by an earlier test in the same database.

## 1. Evaluation cost-allocation clarifications

**1.1 The US$0.75 provider-failure contingency.** It is three turns whose usage is unknown, each settled at the whole US$0.30 reservation instead of about US$0.05, so about US$0.25 extra each. Proposed split, roughly by turns:

| Session | Contingency | Conservative with contingency |
|---|---|---|
| Chat (30 turns) | 1 turn, US$0.25 | US$2.40 + 0.25 = **US$2.65** |
| Talk (20–25 min, 32–40 turns) | 2 turns, US$0.50 | US$3.00–3.75 + 0.50 = **US$3.50–4.25** |

Capacity never moves between sessions. Each session has its own `--cap` and is checked separately.

**1.2 Allowances (owner-approved, P9-CP98-AUTH-25-35; supersede the earlier US$3.00 / US$3.50 Chat and US$6.00 Talk proposals).** Chat **US$5.00**, Talk **US$10.00**: ceilings, not targets. The workload stays about 30 Chat turns and 20–25 minutes of Talk.
- **Chat headroom.** A turn is admitted only while committed + US$0.30 fits; a nested fact-check needs US$0.15625 more; Chat has no voice reservations. About **US$4.70** can therefore be used before turns are refused. That covers the more cautious preview-model conservative case (about US$2.78 for 30 turns, + US$0.25 contingency = US$3.03) with about **US$1.67 to spare**, and the K7 conservative case (US$2.65) comfortably.
- **Talk headroom.** In-flight reservations are the turn (US$0.30), a nested check (US$0.15625) and the open recognition and synthesis reservations. About **US$9.4** is usable against conservative 20–25 minutes of US$3.50–4.25 with contingency.
- **Contingency** (§1.1) is unchanged: Chat US$0.25, Talk US$0.50.

**1.3 Stopping or shortening.** It is now unlikely to be needed for the planned workload. The rules are unchanged:
- At about US$0.60 left of a session's allowance, wrap up.
- Below US$0.456, no fact-checks.
- Below US$0.30, every turn is refused and nothing is charged.
- Never restart a session with a new allowance.
- The higher allowances do not weaken any stopping condition (evaluation plan §12).

**1.4 Does each cap fit the programme and the month when its session starts?** These are last reported positions, not a fresh ledger read; each preflight reads the real ledger and refuses a cap that doesn't fit, counting open reservations in full.

| Point | Programme (max US$25.00) | December (ceiling US$35) |
|---|---|---|
| Last reported | spent 5.715722, **left 19.284278** | spent 15.599742, **left 19.400258** |
| Chat start (cap 5.00) | fits | fits |
| Talk start after Chat spent its whole 5.00 (cap 10.00) | 14.284278 left: fits | 14.400258 left: fits |
| After both allowances fully spent | **4.284278** | **4.400258** |
| After the evaluation, expected (US$4.30–4.97) | about **14.31–14.98** | about 14.43–15.10 |
| After the evaluation, conservative incl. contingency (US$6.15–6.90) | about **12.38–13.13** | about 12.50–13.25 |

A January start would reset the month, but **never** the programme. Application accounting is not provider cash: §7 of the evaluation plan reconciles both.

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

**1.6 Allocation.** Settled by the owner: Chat US$5.00, Talk US$10.00 (§1.2). The earlier options A (US$3.00) and B (US$3.50) are superseded.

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
| F4 | **Integrated verification**: one consolidated CI run | Run #246 (`e75e74d`) failed at collection: optional-SDK test guards, corrected (P9-CP98-CI-CORRECTION). Run #247 (`8038628`): 7,092 passed, 21 skipped, **1 failed**: a CP9.7 browser test timing race, corrected test-only (§0c). Run #248 (`02e41ba`): **green**, 7,093 passed, 21 skipped (§0c) | A final CI after the Stage C/D changes | — | — | No | CI machine time only |
| F5 | **Gate L1 acceptance** (D11; Stage A §12 L1): both first-audio measures and interruption against the targets, no functional regression, spend within its cap and reconciled, natural conversation as an explicit criterion | Attempted three times; not accepted | One valid live session with the K-series fixes | **Yes, if the owner designates tomorrow's Talk segment as the Gate L1 re-run** in the execution authority. Its cap is the US$10.00 Talk allowance (P9-CP98-AUTH-25-35); no separate probe is needed. Designation is not acceptance | No | No | Inside C1 + 1 (record) |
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

**Evaluation rounds and launcher sessions.**
- Tomorrow's evaluation round is **two separate launcher sessions**: Chat, then Talk.
- A later round holds the final combined rehearsal; it may itself need more than one launcher session.
- The recognition-only test is authorised separately.
- A region comparison and any refinement testing happen only if the evidence calls for them.

So at least two more evaluation rounds are planned, but **not** necessarily only two provider-billed launcher sessions.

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

**Reconciliation with the K7 report (35–64 h):** K7's "before the evaluation" part (3–7 h) is done: the pushes, the CI #246 and #247 diagnoses and corrections (optional-SDK guards, the browser timing wait), the financial-authority amendments and this readiness work, about 5–6 h in total, within the figure. The CI #248 outcome is recorded in §0c. Gate L1 is folded into tomorrow instead of a separate session. Nothing is counted twice: Stage F's earlier 5–8 h now includes the final-session support. The Phase 9 figure is CP9.8 + refinements + CP9.9 + CP9.10.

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
2. **Update the Mac** (fast-forward only). No dependency changed since the Mac's `15aee2c`, so no `uv sync`. Use `<COMMIT>` = **the final commit that integrated CI tested green**, named in the execution authority. It includes the approved financial-authority changes: programme US$25.00, month US$35 (P9-CP98-AUTH-25-35). Do not use an earlier commit.

   ```bash
   cd ~/Desktop/diski9-p9 && [ "$(git branch --show-current)" = "feature/phase-9-lucy" ] && [ -z "$(git status --porcelain)" ] && git fetch origin feature/phase-9-lucy && git merge --ff-only FETCH_HEAD && echo "updated to $(git rev-parse --short HEAD)"
   ```

   ```bash
   cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --short HEAD)" = "<COMMIT>" ] && [ -z "$(git status --porcelain)" ] && echo "worktree OK"
   ```
3. **Private profile**, first time only: `profile-init`, then edit the file locally, then `profile-check`. See the [preview plan §4.3–4.5](../../evaluation/cp98_personality_preview_plan.md). Profile contents are sent to the model provider with each turn.
4. **Chat preflight** (read only; every line `OK`):

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight --cap 5.00
   ```
5. **Only with execution authority, start Chat**, then end it at a natural point or by §1.3, and reconcile:

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session start --cap 5.00
   ```

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile
   ```
6. **Talk preflight**, which reads the programme after Chat:

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight --voice --cap 10.00
   ```
7. **Only with execution authority, start Talk**, then reconcile:

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session start --voice --cap 10.00
   ```

   ```bash
   cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile
   ```
8. **Send** the two `reconcile` outputs and the scorecard (amounts and codes only, no screenshots).

**Not used:** `--development-rounds`, `--your-view-apply`. If a preflight fails, **stop** and send its figures: no cap is changed and no ceiling raised without a decision.

## 6. Owner decisions for the execution authority

1. **Allowances** are settled: Chat US$5.00, Talk US$10.00 (P9-CP98-AUTH-25-35).
2. **Fact-checks:** confirm Option B (bounded autonomous) for both sessions.
3. **Gate L1:** confirm the Talk session as the Gate L1 re-run, against the unchanged targets and exceptions. Designation does not imply acceptance.
4. **The scenario-guide additions** (§3): about 10 natural cut-ins, never manufactured; one unclicked spoken reconsideration.
5. **The residual capacity risk:** confirm it (P9-CP98-CAPACITY-RESIDUAL-K7).
6. **The execution authority itself:** the CI-tested commit, the provider checks reconciled against the application allowances, and both preflights passing.
7. **Integrated CI:** the evaluation needs the green run (§0c). The successful-CI requirement is **not** waived.
