# CP9.8 WP-F: integrated candidate and local validation (report)

**Status:**
- **Done:** local integrated validation of a single candidate containing all accepted CP9.8 work (WP-A to WP-E, Option A, Stage D).
- **Not done:** **not pushed; no GitHub CI; no paid call.** Gate L1 and CP9.8 remain OPEN.
- **Not established:** live effectiveness (recognition, read-backs heard, latency, interruption, personality, spending) awaits the live sessions.

## 1. Candidate

- **Integrated candidate: `de8c776`** on `feature/phase-9-lucy`, 23 commits above the remote head `02e41ba` (CI #248 green). This report is a documentation-only commit on top of it.
- **Contents:**
  - WP-A `1d35779`, WP-B `2e8b117`, WP-C `422f262`, WP-D `86fd48c`, WP-E `f39f2b9`;
  - Option A `3ca1f8b` and `f5010f5`;
  - Stage D `55b4177`;
  - WP-F cross-component scenarios `3d720d3` and correction `de8c776`;
  - each with its acceptance record.
- **Unchanged:** migration head `app_0016`; dependencies and lockfile; provider, model, reasoning and financial configuration.
- **For the push:** every commit carries `[skip ci]`, so a plain push will not start CI. CI should be started on authority through `workflow_dispatch` on the pushed branch, or with a final commit without `[skip ci]`.

## 2. Local validation on the candidate (as run)

| Check | Environment | Result |
|---|---|---|
| Lint (`ruff check .`) and format (`ruff format --check .`) | CI-equivalent (ruff 0.17.5) | Clean; 1,128 files |
| Documentation links (changed Markdown since `02e41ba`) | CI's own checker | 13 files, 0 broken |
| Migration round trip on an **empty** database (upgrade ×2, check, downgrade to base, upgrade) | Local PostgreSQL 16 | Clean; `app_0016`. A first attempt on a test database holding earlier test data was refused by the schema's own protection (judgement data is never dropped by a rollback); that is expected, and CI uses an empty database |
| **Complete CI-equivalent suite** (398 test files, PostgreSQL, browser tests required, `DISKI9_REQUIRE_BROWSER=1`; no voice SDK, as CI) | 4 parallel shards on the local clusters | **Run 1 on `3d720d3`:** 7,402 passed, 93 skipped, **1 failed** (a genuine defect, §3). **Run 2 on `de8c776`, after the correction, in full:** 7,402 passed, 93 skipped, **2 failed**: two Phase 6/7 challenge-builder browser tests that passed in run 1. Run alone, they and their files pass (3 of 3 repeats; the three files 83 passed). Judged load-sensitive browser timing under four parallel Chromium shards (§3) |
| **Full-SDK suite** (138 CP9.x files with livekit-agents 1.9.1: real-SDK harness, offline voice, Stage D, PostgreSQL and browser) | Project environment | **2,245 passed, 3 skipped, 0 failed** |
| Spike suite (Option A; isolated environment, pinned requirements) | Spike environment | 423 passed |

- **Skips:** the 93 local skips were not itemised in this run. The runner reports failures and errors only; GitHub CI itemises skips (`-rfEs`). Local runs lack the real Supabase Auth server (CI starts one in Docker) and the voice SDK (by design, as CI).
- **Not run locally:** the Supabase Auth integration tests (CI only), and the `age` owner-script tests where `age` is not installed (CI installs it).

## 3. Integrated defects and corrections

1. **Genuine, fixed: the announcement poll made idle server requests on every page.**
   - **What failed:** `test_phase8_r4ab::test_browser_home_two_cards_no_toggle_at_three_widths` (an accepted Phase 8 guarantee: no idle requests).
   - **Root cause:** Stage D's completion-announcement poll (`lucy-action-poll`, every 2 s) was always on in the shell. Only cross-component regression could find this.
   - **Correction (`de8c776`):** the poll is disabled by default and enabled only while the page is in Talk mode (a client-side switch, no server call), with a test. The failing file now passes (36, twice), and the complete suite was re-run in full.
2. **Load-sensitive, not a defect:** `test_builder_rapid_selection::test_a_request_that_fails_before_processing_is_explained_and_recovered` and `test_challenge_ui::test_browser_journey_demo_round`.
   - **Evidence:** they failed in run 2 only, passed in run 1, and pass in isolation repeatedly.
   - **Not Stage D:** the paths are the Challenge builder's, which Stage D does not touch, and the only shell change is now off outside Talk.
   - **Caveat:** this is a judgement. If GitHub CI (which runs serially) fails either, it will be investigated as a defect.
3. **Earlier, within Stage D acceptance:** the session-lock tolerance was reverted to strict, and the late-outcome and crash-after-claim fixes were made (Stage D report §18).

## 4. Cross-component review

**Scenarios added in WP-F** (real LiveKit AgentSession harness, `tests/test_cp98f_integration.py`, 4 tests, repeated):
- **Match change with an eligible offer and a pending recognition update** (WP-E and Stage D): the old match's offer ends, the update waits for settled recognition, and the phrase starts nothing and never reaches the model.
- **Talking over the read-back** (WP-B and Stage D):
  - *Without* pause support, LiveKit cuts it off: not delivered, so the spoken confirmation is refused.
  - *With* pause support (as the room output has), LiveKit pauses and resumes; a read-back that then plays to its end counts as delivered.
  - LiveKit's echo-cancellation warm-up (the first reply's first 3 s cannot be interrupted by voice; K1) was observed and is accounted for in the scenario.
- **An announcement never interrupts Lucy's answer** and follows it once the room is quiet.

**Interactions already covered** (all re-run in the full and SDK suites):

| Interaction | Covered by |
|---|---|
| Recognition updates during activity | WP-E §12 tests |
| Turn-taking, held questions, merges, interruptions | WP-B and K-series real-SDK tests |
| Heard-content attribution and recall | K2 and K4 tests |
| Match-context changes | C1, WP-B and WP-E tests |
| Card validity | WP-C cards, Stage D claims |
| Voice and screen concurrency | Stage D races, service and PostgreSQL |
| Reservation and settlement | K6, K7 and Stage D tests |
| Token and synthesis limits | K6 and K7 tests, capacity tests |
| Private profile and Jenkins isolation | K3 and WP-D tests |
| Read-only portfolio, click-only acceptance and Your View boundaries | CP9.7, K6 and Stage D tests |
| Provider failure and session lifecycle | WP-E, B1 and K5 tests |

## 5. Safeguard evidence (summary)

- **Financial:** no ceiling, reservation, allowance, price, model or reasoning change. Research US$0.775 and reassessment US$0.085 are confirmed in code. Single use is durable. The exclusive research gate is used. There is no automatic paid retry.
- **Authorisation:** a strict deterministic phrase, with read-back delivery required. The grant is signed, carries the action and is bound to the room. The server validates it, and the page only forwards. Click-only boundaries are tested by mutation.
- **Privacy:**
  - timeline codes only (free text dropped);
  - the relay carries no words;
  - no browser storage;
  - profile values never leave the private profile (K3 and WP-D tests re-run).

## 6. Readiness for the remote push and GitHub CI

**Ready to request authority**, with the following:
1. Push `feature/phase-9-lucy` (head = this report's commit on `de8c776`).
2. Start CI through `workflow_dispatch` (the commits carry `[skip ci]`).
3. Watch the two load-sensitive browser tests in particular.

A CI failure would be diagnosed before any live session. Live sessions then follow `docs/evaluation/cp98_live_acceptance_plan.md` and `cp98_provider_financial_readiness.md`, each separately authorised.

## 7. Remaining estimate (separating known work from contingency)

| Item | Known | Notes |
|---|---|---|
| Push, CI run and any CI-only correction | 1–2 h | Owner authority |
| Live session support: three sessions (preparation, support, reconciliation, short report each) | 6–9 h | Paid sessions separately authorised |
| Frequency review (after session 2) | 0.5–1 h | |
| CP9.8 closure (acceptance records, closure report) | 2–3 h | |
| **Known remaining** | **about 10–15 h** | Completed WP-E, Option A and Stage D work is not counted again |
| Contingency for defects from CI or live sessions | 3–6 h | Only if needed |

The earlier figures (3–5 h review and live findings; 5–8 h WP-F) covered development only. WP-F's local part is now done. The figures above add the live execution, reconciliation, documentation and formal acceptance that those earlier figures did not include.
