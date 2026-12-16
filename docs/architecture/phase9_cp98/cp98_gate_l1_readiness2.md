# CP9.8 Gate L1 (after C1–C6): review clarifications and readiness

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, answering the independent review (P9-CP98-L1-CORR-ACCEPT)
- **Status:** C1–C6 **accepted offline** (conditional review, clarifications below). **Gate L1 INCOMPLETE and NOT ACCEPTED**; live validation outstanding.
- **Reviewed commits:** `b656532` (code and tests), `0d7b6b6` (report).
- **This work:** one narrowly scoped readiness commit, then this documentation.
- **Not done:** no paid call, no live or connectivity test, no Gate L1, no limit or provider change, no historical record touched, no integrated CI, no Stage C/D/F work.

## 1. One correction found while answering clarification 4

**The finding.** The implementation report (section 1, C1) said that when the match changes, and also when the owner presses **Stop**, "the analysis still completes". That was true only when the analysis had already finished by then.

1. Both paths call LiveKit's `session.interrupt()`.
2. That call cancels LiveKit's generation, and with it the end of `VoiceController.respond`.
3. That code then superseded a turn still running. Its next model call was not made, and the turn ended as `superseded`.

The behaviour came from Stage B (the Stop control, documented as "speech only; the analysis still finishes"). C1 reused it.

**Not a financial, privacy or architectural regression:**
- It stopped work earlier, so it spent no more.
- Nothing was mis-attributed.
- But it did not match the accepted decision.

**Fix (narrow):** `respond` now supersedes a running turn only on a barge-in, never when `stop_speaking` silenced it (the Stop button, or a match change). The interruption record is now written even when nothing of the reply had been spoken.

**Effect:** the analysis completes against its original match and is saved there with the record:
- "Lucy's reply above wasn't spoken because you moved on" when nothing was spoken;
- the heard character count when part was.

Later model history for that match shows only what was heard. The new match's conversation and the model's input for it carry nothing from the old turn.

**Tests:**
- Stop with the transport's cut-off: the analysis completes, is saved, and is recorded as unspoken.
- Match change mid-answer: the answer stays on its match; the next match's input has nothing stale; returning to the first match, the history shows the reply as not heard.
- A barge-in still supersedes.
- Mutating either changed line, or the speak-once rule (section 4), is detected.

## 2. Clarification 4: match changes and heard-versus-generated history

| Requirement | How it holds | Evidence |
|---|---|---|
| Response and results stay with the original match | The turn runs on its admitted snapshot; the reply JSON, tool results and saved exchange carry that match | Match-change tests (C1 and section 1) |
| The saved exchange separates delivered from generated speech | The full generated reply is saved, followed by a notice with `voice:heard:<n>` (characters delivered) | Unspoken and interrupted notice tests |
| Later model history doesn't imply the owner heard it all | `engine._as_heard`: the model is told only the heard part, or "[not heard: …]" | Return-to-the-first-match test |
| The new match inherits no stale context or captions | Its model input contains nothing from the old turn | Match-change test |
| The new match inherits no stale captions | The page now removes the previous match's captions when a new match is acknowledged; only the owner's words still being spoken stay | Browser test (`capsAfterChange == []`) |

## 3. Clarification 5: the frequency guard is atomic

`reserve_lookup` takes the owner's PostgreSQL advisory lock (`pg_advisory_xact_lock`). Then, in the same transaction, it:
1. sweeps;
2. reads the budget state, including the counted reservation times;
3. checks;
4. inserts the reservation.

A new PostgreSQL test runs 12 simultaneous spoken turns against a count of 40: **exactly 5** are admitted (to 45). Three simultaneous Chat turns at 45 are all refused.

The distinction that matters is unchanged:
- Only a settlement with `charge_basis = 'not_sent'` (never dispatched) leaves the count.
- A dispatched call stays counted even when its reported charge is zero.
- Unsettled reservations are always counted.

Tests cover each case in memory and on PostgreSQL.

## 4. Clarification 5: what refusals cost

**Correction to the report's wording.** "Refusals reserve and charge nothing" is true of the **conversation** side only: no lookup reservation, no model call, no model charge. Two voice costs still apply:
- **A spoken refusal notice is synthesis.** Every character Lucy speaks, including notices, passes the same gate (`authorised_text` → `VoiceMeter.authorise_tts`). Characters are reserved before dispatch and settled, inside the session cap and the session's 20,000-character synthesis bound.
- **Listening is recognition connection time.** It is charged in reserved blocks while Talk listens, whether or not the turn is refused.

To keep repeated notices from creating needless synthesis:

| Notice | Spoken | On screen |
|---|---|---|
| Frequency guard (`runaway_guard`) | Once per restriction period | Every time, with the resume time |
| Daily limit, monthly allowance (`daily_limit`, `budget`) | **Once per Talk session** (new: they were spoken every time) | Every time |
| Context not ready (`unset`, `pending`, `invalid`) | Once per context state | Every time |
| Turn detector degraded | Never | Once |
| Turn detector failed, so Talk stops | Never (a state message) | Yes |

Tests cover the speak-once rule for the daily limit (one of three refusals spoken) and for the guard (one of three).

## 5. Clarification 6: the simulation estimates reconciled

| | Stage B planning (32 turns) | C1–C6 run A (32 turns) |
|---|---|---|
| Purpose | Financial feasibility | Admission, saving and guard behaviour |
| Conversation usage | One model call per turn, fixed sizes (all `TURN_RESERVATION` maths) | Real engine; scripted calls; fixed sizes |
| Ordinary, cut-in (in / cached / out) | 11,500 / 8,400 / 300 | 11,500 / 8,400 / 300 |
| Analytical | 26,400 / 16,800 / 400 (one call) | Two calls: 12,000 + 14,400 / 8,400 each / 60 + 340 (the same total) |
| Deep | 43,800 / 25,200 / 500 (2 turns) | none |
| History growth | Implicit in the deep turns | none |
| Spoken characters | 450 / 650 / 300 per turn + 390 for acks and notices: **14,490** | Short scripted replies (60–130): **about 2,400** |
| Recognition | 780 s of session audio | About 720 s on the same clock |
| Safety factor | ×1.25 | ×1.25 |
| Ledger total | **US$1.900** (conversation 0.56, voice 1.34, of which synthesis 1.18) | **US$0.877** (conversation 0.53, voice 0.35) |

The two are **not comparable workloads**. The conversation side agrees (US$0.56 against US$0.53). The difference is almost entirely **synthesis**: run A's scripted replies are about a sixth of a realistic spoken answer. Run A tests behaviour, not cost.

New runs (`test_E_*`) replay the card with:
- realistic speech;
- history growing by about 450 tokens per earlier exchange, up to the 12-turn window;
- the Power and Tempo tool result (about 2,400 tokens) on every third prompt;
- a three-call, two-tool turn every eighth.

| Scenario | Spoken characters (prompt / cut-in) | Output tokens | Result | Ledger total (voice) |
|---|---|---|---|---|
| Representative | 350 / 180 | 350 | All 32 turns, nothing refused | **US$1.70** (0.91) |
| Conservative | 600 / 300 | 550 | 31 turns; the 32nd refused `budget` (reservation headroom); never past the cap | **US$2.24** (1.41) |
| Stage B planning (for reference) | 450–650 / 300 | 300–500 | 32 turns | US$1.90 |

**Conclusions:**
- **US$1.70 is the representative estimate** for the card.
- **US$2.24 is a conservative high.** At that level the US$2.50 cap ends the session one turn early, safely.
- The synthesis runaway bound (20,000 characters, about US$1.63) caps the voice side whatever happens.
- The cap stays US$2.50.
- Actual provider charges are typically well below the ledger: the retry was about US$0.30 actual against US$0.68.
- The revised card aims at about 26–30 turns.

## 6. Clarification 7: timing marks, exactly

| Mark | Source (LiveKit 1.9.1) | What it is | Label |
|---|---|---|---|
| `speech_end` | The turn's message metrics; else the user-state event's **`speech_timestamp`** (VAD's backdated end of speech); else the event's creation time | Owner speech end as VAD saw it. The creation-time fallback is a later SDK state change (after VAD's 0.55 s silence period) | `speech_end_source`: `message_metrics`, `vad_speech_end` or `state_change` (proxy) |
| `turn_start` | `llm_node` invoked | Turn committed (detection done) | `commit_delay_server_s` |
| `engine_start` → `engine_done` | Around the engine call | Model processing and tools | `engine_s` |
| `reply_released` | First reply sentence released to synthesis | A **proxy** for the first substantive response | `first_substantive_release_proxy_s` |
| `first_audio` | `agent_state_changed` to `speaking`, set from the first audio frame LiveKit captured for the room | Audio **released** to WebRTC by the worker. **Not** browser playback. May be an acknowledgement or notice, not the answer | `first_audio_server_s` |
| `playout_end` | The speech handle's done callback | Playback ended (complete or cut off) | `playout_end_server_s` |
| `playback_stopped` | The same callback, **only when `interrupted`** | Cut-off point | `interruption_server_s` (`interrupt` → `playback_stopped`) |
| Browser-audible | The page's loudness probe | Approximate audible times | `browser_*`, unchanged |

**Fix (this commit):** C5 had taken the owner's speech end from the event's **creation time**. LiveKit documents that as the time of the state change, not of the speech. It now uses `speech_timestamp` and labels the source.

**No double use:** no event feeds two marks. `first_audio` is set once, from whichever arrives first: the agent-state event or the turn's `started_speaking_at` metric. These are the same captured frame.

Targets and recorded exceptions are unchanged. Latency work remains Stage C.

## 7. Clarification 2: the daily lookup limit (retained)

> **Superseded in part by P9-CP98-DAILY-108 (owner, 16 Dec 2026):** the launcher's sessions now allow **108** lookups a day (the code default, 40, and every other runtime are unchanged). The preflight still requires at least 35 left, and now states 108. See section 12.

- The 40-a-day limit is unchanged.
- **Preflight (`--voice`) now reads today's lookups from the ledger** (Africa/Johannesburg day), counted exactly as the limit counts them, including never-sent reservations. It refuses unless **at least 35 remain**: the card's turns plus a spoken reassessment and two fact-checks.
- If too few remain it says so and stops. Nothing is relaxed.
- It also requires **no open reservations**, and states the evaluation profile (Chat 30, Talk 45, 600 s window, 40 a day).

The Stage C review item is recorded (P9-CP98-STAGEC-REVIEW): is 40 a day right for normal owner use, given match discussions, weekly research, portfolio analysis, YouTube preparation, short contributions, and other lookups sharing the allowance?

## 8. Clarification 3: fixture eligibility

`fixture-check` keeps the one-match form and adds `--list`. It lists every upcoming fixture the **normal resolver** returns, with:
- research state;
- whether Power and Tempo have values for both teams;
- the owner's succeeded research runs and whether the newest uses the current methodology;
- portfolio relevance (a confirmed submission or a saved draft).

Ready, researched and portfolio-relevant matches come first. It is read-only:
- the football store is opened read-only;
- the evaluation database is read in a READ ONLY transaction;
- no refresh, no API-Football or provider call;
- no clock or cutoff change, no resolver bypass.

If Brentford v Newcastle is no longer upcoming, the one-match form says so and points to `--list`. If nothing is ready, the owner chooses from the list.

## 9. Recorded technical debt (Stage C)

**P9-CP98-STAGEC-DEBT, the back-channel hook.** It replaces LiveKit 1.9.1's non-public `AgentActivity.on_end_of_turn` on the session's activity object.
- **Mitigations:**
  - It is pinned by a test that checks the hook's source.
  - It falls back safely: an acknowledgement still starts no paid turn, but Lucy stops rather than resuming.
- **Cost:** recovery pauses about 2 s (LiveKit's false-interruption timeout).
- **Any SDK upgrade must:**
  - re-verify the hook (the pinned test fails first);
  - prefer a public mechanism if one exists.

## 10. Evidence

Offline only; integrated CI was not run.

**New since `b656532`:**
- 10 offline tests: Stop and match-change completion, barge-in, speak-once lasting refusals, timing source, the worker's VAD source, profile statement, daily check, fixture ranking, fixture list;
- 2 cost scenarios;
- 3 PostgreSQL tests: today's lookups, read-only coverage query, concurrent admissions;
- the browser test extended.

**Mutations:** 3 more, all detected:
- superseding on Stop;
- the recording condition;
- the speak-once rule.

The earlier 17 of 17 stand.

**Regression** (after this change; separate runs):

| Run | Result |
|---|---|
| Offline: the same 90 CP9.x, C3, research and match-research files | **1,969 passed, 3 skipped** (the known environment-dependent ones), 0 failed |
| PostgreSQL: the same 40 backend files | **359 passed**, 0 failed |

**Static checks:** lint, format, whitespace and secret scan clean.

## 11. Commits

The exact identifiers are in the closure report message.
- Pushed: `b656532`, `0d7b6b6`.
- Then this readiness commit (code and tests) and this documentation commit.

## 12. Owner decision: daily lookup allowance 108 (P9-CP98-DAILY-108)

**Situation.** The Mac readiness steps all passed except today's lookups: 30 of 40 had been used, leaving 10 of the 35 required.

**The owner's decision:**
- Raise the owner development and evaluation allowance to **108 a day**.
- This is ongoing, not a one-off for today.
- It is to be reviewed before deployment.
- It is not a production or public-user limit.

**Change (the smallest, using the existing mechanism):**
- `live_session.SESSION_DAILY_LOOKUPS = 108` is the one definition.
- The launcher sets it in its two child processes through the existing trusted `LUCY_DAILY_FACT_CHECKS` override. This is the same mechanism as P9-PT-LOOKUP-LIMIT-DEV, next to `LUCY_LIMITS_PROFILE=dev`.
- A value in the owner's shell is still stripped, never inherited.
- The code default (`BudgetConfig.daily_fact_checks = 40`) and the `dev`, `private` and `beta` profiles are unchanged. Every runtime other than the launcher's sessions keeps 40.
- Preflight states 108 and still requires at least **35** left. On the owner's position (30 used) it reports **78** left.

**Unchanged:**
- Chat 30 and Talk 45 per 600 s on one count;
- the daily count and its reset (Africa/Johannesburg day; every lookup reservation counted, including never-sent ones);
- the US$0.30 reservation, 108,000 tokens, US$2.50 cap, US$3 session maximum, US$6.50 programme, US$16 review point and US$20 ceiling;
- prices and every safeguard.

No lookup or financial record was touched.

**Tests (offline and PostgreSQL):**
- The launcher sets 108 and strips an inherited value. Without it, `dev`, `private` and `beta` keep 40.
- The 108th lookup is admitted and the 109th refused, for Chat and for Talk.
- Chat, Talk and fact-checks share the allowance.
- The previous day doesn't count.
- The rolling window still refuses at 45, well before 108.
- The money ceiling still refuses before the allowance.
- Concurrency on PostgreSQL: with 107 used today, 6 simultaneous Chat and Talk turns admit exactly one.
- Preflight: 30 used leaves 78; 73 used leaves 35 (admitted); 74 used is refused.
- Simulation C: 70 utterances in 6 minutes are now refused by the 45 guard (25 refusals), never past the cap.
- Simulation C-day: 110 turns over about 38 minutes, spoken and typed mixed, under 30 per 600 s. 108 are admitted, then 2 are refused `daily_limit`.

**Targeted regression:**

| Run | Result |
|---|---|
| 22 offline files (CP9.8, launchers, development rounds, C3-M, Lucy core, research evaluation) | 450 passed |
| 6 PostgreSQL files (CP9.8 guard, launchers, C3-M, research budget) | 50 passed |

Lint, format and whitespace are clean.

**Stage C review (updated, P9-CP98-STAGEC-REVIEW-2).** Assess both the 108-a-day allowance and the Talk window of 45 per 600 s, against:
- representative owner usage;
- weekly research;
- portfolio discussion;
- YouTube preparation and recording;
- natural conversation frequency;
- actual expenditure.

The rolling windows are not changed now. Final production limits need evidence and a separate owner decision before deployment.
