# CP9.8 Gate L1 final readiness report

- **Date:** 16 December 2026
- **Prepared by:** Claude Code
- **Authority:** P9-CP98-L1-PREP-ACCEPT, P9-CP98-PRICES, P9-CP98-L1-READY
- **Status:** the readiness corrections are implemented, tested offline and pushed with the `[skip ci]` convention. The approved voice prices are active.
- **Not authorised:** Gate L1 execution, or any LiveKit connection test before it.
- **Not done:** no paid call, provider or plan change, CI run, migration, evaluation-database or ledger change, or deployment.

## 1. Preparation acceptance record

Recorded in `docs/product/phase9_decisions.md`.

**P9-CP98-L1-PREP-ACCEPT** records:
- the offline preparation, accepted with the ~3 s Talk start;
- the evidence exactly as stated: 23 offline and 15 PostgreSQL tests; 11/11 mutations; targeted regression 1,425 passed, 2 failed, 3 skipped, with both failures fixed by stubs that leave their assertions unchanged; launcher rerun 33/33. The full targeted regression was not rerun then. Integrated CI is outstanding;
- the obligations that remain with CP9.10.

**P9-CP98-PRICES** records the approved table. **P9-CP98-L1-READY** records these corrections.

## 2. Approved and activated price table

`research_providers/voice_pricing.APPROVED` is set, dated **16 December 2026**. It is valid for 45 days (through 30 January 2027); on day 46 paid voice fails closed again. OpenAI's rates are unchanged in `pricing.PRICES`.

| Item | Approved ledger rate |
|---|---|
| OpenAI uncached input | US$2 per 1M tokens |
| OpenAI cached input | US$0.10 per 1M tokens |
| OpenAI output | US$10 per 1M tokens |
| Deepgram Nova-3 + keyterms | US$0.009 per minute, charged on connection time (§4) |
| Cartesia Sonic | US$65 per 1M characters |
| LiveKit | US$0.0005 per participant-minute |
| Safety factor | ×1.25 |

These are **ledger-equivalent**, not cash:
- Deepgram draws on US$199.10 of prepaid credit, at an observed rate of about US$0.0062 per minute.
- Cartesia's Pro credits are already paid and overages are off, so its marginal cash cost is nil until the credits run out.
- LiveKit Build has billed US$0.00.

The table records `livekit_hard_cap_verified=False`, so LiveKit must carry a positive price.

## 3. Financial-boundary verification

**One ceiling.** The session ceiling is month-to-date + US$2.50. It is enforced on every reservation in the session's processes: Chat and Talk turns, recognition blocks, synthesis allowances and research, all in the one ledger and under the owner budget lock. Unchanged: US$20 monthly, US$16 review point (a notice), US$3 session, US$5.5675 programme, US$0.30 per turn, 108,000 tokens.

**Refreshed at preflight.**
- The programme and the month are read from the evaluation ledger on the Mac when preflight runs; historical figures are not relied on.
- Open reservations count at their full amount, and running research refuses the start.
- US$2.50 must fit inside the programme left and the month left.

**No bypass by another evaluation session:** the advisory session lock.

**No bypass by independently launched processes.** Three new checks:
1. Preflight and start refuse while any other Lucy launcher, worker or web app runs on the Mac. A process whose state can't be read counts as a refusal.
2. They refuse if the main checkout's settings point at the evaluation database.
3. During the session, the launcher re-checks every 5 seconds and **stops the session** (`competing_process`) if one appears. The session's own processes are excluded by process group.

Also unchanged:
- the evaluation database is reachable only locally (Docker on the Mac), and its connection file is read only by the launcher;
- background research jobs are off (`DISKI9_JOBS_ENABLED=0`);
- one Talk claim per owner.

**Disclosed residual.** A process started deliberately by hand with its own environment, against the evaluation database, could reserve under its own ceiling between the 5-second checks or from another machine. Its spend would still appear in `reconcile`, which sums every ledger row of the owner since the start and reports CHECK above the cap. OpenAI's US$25 project limit and Deepgram's prepaid-only account are hard external bounds. Gate L1 relies on the isolated environment the test card describes; database-level per-session enforcement is CP9.10.

**Not bypassable by the month.** Start is refused within 3 hours of the budget month end, and a running session stops 10 minutes before it.

## 4. Deepgram idle charges: treatment and updated simulation

**Finding.** LiveKit's default recognition node opens one Deepgram stream when the voice session starts and keeps it open, sending KeepAlive every 5 s, until the session ends. That includes muted periods, Chat mode and any time Talk is off. Ending the input does not close the stream. Deepgram's billing of such idle connection time is undocumented.

**Correction (the smallest robust one; no contingency needed):**
1. **The stream exists only while listening.** `voice.listening_stt` opens a fresh Deepgram stream only while the meter is listening, which means a reserved block covers that time. It closes the stream within 0.25 s once listening stops (Talk off, idle 10 min, session 60 min, budget, claim lost, End or shutdown). Each new listening period gets a new stream.
2. **Blocks are charged on connection time.** A recognition block is consumed by its wall-clock time active, or by the audio admitted under it, whichever is larger. These are one quantity, never added together, so admitted audio is not counted twice. Settlement adds 2 s for the stream's close, capped at the block.
   - A muted or silent connected stretch is charged, and it is inside the ceiling because every block is reserved before use.
   - A block that isn't renewed ends on time alone, even with no audio and no tick, and that closes the stream.
3. **Leaving Talk connected cannot pass the boundary.**
   - An hour connected and silent, the longest possible session, is charged about US$0.75 (Deepgram 60 min + LiveKit 2 × 60 min, ×1.25) and then stops.
   - Talk's 10-minute idle stop normally ends it far sooner, at about US$0.125.
   - Every block is reserved first, so the US$2.50 ceiling stops it earlier still if needed.

**Updated simulation** (real reservation, settlement and ceiling code, approved rates, US$2.50 cap):

| Scope | Turns | Expected | Peak open | Minimum headroom |
|---|---|---|---|---|
| 22 prompts (unchanged: the simulation already streamed continuously) | 22 | US$1.52 | US$0.45 | US$0.89 |
| 22 prompts + 10 cut-ins as separate utterances | **32** | **US$1.90** | US$0.45 | **US$0.51** |
| + 8 false starts or extra turns | 40 | US$2.22 | US$0.45 | US$0.19 |
| Stress (keeps going) | refused at about turn 37–40 | ≤ US$2.50 | – | never negative |

With one unknown-usage turn, the 32-turn case comes to about US$2.18, still inside US$2.50.

**After Gate L1:** reconcile prints the admitted audio and the settled recognition seconds. Compare them with Deepgram's request cost and audio duration in the provider's own log. That alone won't prove whether idle time was billed, but the ledger now charges connection time either way.

## 5. LiveKit: historical usage and connectivity checkpoint

**Account.** The Build plan's 5,000 included participant-minutes are exceeded: 7,343 minutes in December. Additional minutes are shown at US$0.00 and the invoice is US$0.00, but that is not evidence that new connections will keep being allowed. Concurrency (5 of 100) and the inference quotas (212 of 7,500; 14 of 40,000) are well within their limits.

**What the code shows**, from offline inspection. No room-level LiveKit history is available here.

| Case | Before | Now |
|---|---|---|
| Chat page | Connected on the first message and **stayed connected while the tab was open**, even after its 10-minute handoff expired and the room was useless. With the worker running, that is 2 participants accruing minutes for the whole time a `/lucy` tab stayed open. | Leaves an expired idle room by itself |
| Worker stops first (Ctrl-C) | The page stayed **alone in the room** until the tab closed | Both pages leave when the worker leaves |
| Owner's window closes (Talk) | The worker only stopped listening and **stayed in the room** | Both workers (Chat and Talk) leave 30 s after the owner's window has gone, unless it rejoins |
| End | Both left (verified in code) | Unchanged |
| Stop | Silences speech only; stays connected by design | Unchanged |
| Abnormal termination | – | LiveKit removes a crashed side after its own timeout; the other side then leaves by the rules above |

- **Likely explanation:** long-open `/lucy` tabs across the CP9.6 and CP9.7 sessions and the CP9.1 spike, about 122 participant-hours in total. This fits, but it **cannot be confirmed** from available evidence, and is recorded as uncertain.
- **Measured at Gate L1:** the participant-minute delta, noted before and after on the billing page.

**Connectivity checkpoint** (first 30 s of the authorised session; no separate test):
1. The launcher's `worker registered` readiness check confirms the worker connected to LiveKit.
2. Pressing **Talk** creates the room, connects the browser and brings in the worker.
3. **Listening…** confirms Talk is available.
4. On "Talk couldn't start", or any LiveKit quota, limit or connection error: stop, reconcile and report. No retry and no plan change.

## 6. Utterance and interruption accounting

- The 22 prompts are guidance. Each cut-in is its own paid turn, about 32 in total, and the budget covers 40.
- `reconcile` and `account` report the actual counts:
  - owner messages processed and charged turns;
  - interruptions (`turns_interrupted`, `interrupt_events`);
  - renewals, Stop, mute.

  `account` is run without a message allowance: more than 22 turns is expected, and the result records how many there were against the 32-turn budget.
- Fewer than 10 interruption samples are recorded as the actual number. Supplementary evaluation is proposed only if needed.
- **Recognition accuracy:** the 90 % threshold can't be measured quantitatively in this session and stays an open acceptance item.

## 7. Test evidence for the final corrections

| Run | Result |
|---|---|
| `tests/test_cp98l1_prep.py`, including the new idle-stream, connection-time, isolation, competing-process watch and LiveKit lifecycle tests | 32 passed |
| CP9.8 Stage B files, with eight accepted tests updated (below) | all pass |
| 32-turn budget simulation (`test_cp98b_l1_budget.py`) | passes |
| Mutations of the new corrections | 12 of 12 caught, after one test's fake stream was made to stay open like LiveKit's real one |
| Targeted regression (CP9.x, Lucy and research files, PostgreSQL) | **1,437 passed, 0 failed, 3 skipped** (9 min 29 s). It started before the last small change (the in-session process watch and its tests); the files that change touches were rerun afterwards: 81 passed. Integrated CI is outstanding. |

**Accepted Stage B tests updated, with their reasons:**
- The meter settled on admitted audio; it now settles on connection time with a closing margin (two tests in `test_cp98b_voice_budget.py`; the idle-block test is replaced by a connection-time test and an unrenewed-block test).
- Five tests asserted that no price table was approved (`voice_budget`, `l1_budget`, `launcher`, and two in `session_privacy`). The fail-closed ones now set "no table" explicitly, and the others check the approved table.
- The CP9.7 launcher stub now also stubs the process check.

## 8. Commits

The exact pushed commit and remote HEAD are recorded in the readiness report message, since this file can't contain its own commit hash.

- Before this work, the remote was at `e75cd54`: the two reviewed preparation commits, `a32b0ba` and `e75cd54`, verified and pushed (no CI).
- The readiness corrections are in one code commit, then this documentation commit.

## 9. Mac procedure

The commands are in the readiness report message, pinned to the exact final commit. The guarded update:
1. checks that the remote HEAD *is* that commit, that it descends from the Mac's current checkout, and that the code is identical to the reviewed code commit;
2. only then fast-forwards.

An unexpected remote commit is refused before the checkout changes.

## 10. Remaining blockers

1. **Mac setup:** update, install, read-only preflight passing on refreshed figures.
2. **Separate owner authorisation** to run Gate L1.
3. **Possible LiveKit Build refusal.** It would stop Gate L1 at the checkpoint with a targeted decision request; no upgrade is authorised.

Still open, but not blocking:
- the 90 % recognition threshold;
- the D8 turn-detector debt;
- CP9.10 obligations: host and partition failure, keepalive tuning, programme and per-session enforcement at the database level.
