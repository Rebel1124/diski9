# CP9.8 Gate L1 preparation report

> **Accepted offline (owner, 16 Dec 2026; P9-CP98-L1-PREP-ACCEPT)**, pushed (`a32b0ba`, `e75cd54`). Superseded where they differ by the final readiness report ([`cp98_gate_l1_readiness.md`](cp98_gate_l1_readiness.md)): the prices are approved and active, recognition is charged on connection time, and the **Mac procedure in §11 is replaced** by the one in the readiness report message.

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review and owner decision
- **Authority:** P9-CP98-B-ACCEPT, P9-CP98-L1-CAP, P9-CP98-L1-PREP
- **Status:** the preparation is implemented and tested offline in local `[skip ci]` commits (code `a32b0ba`, not pushed). **Gate L1 is not authorised**, and voice prices are not activated.
- **Not done:** no paid call, provider or subscription change, CI run, migration, change to the evaluation database or ledger, football-data refresh or deployment.

## 1. Stage B acceptance record

Recorded in `docs/product/phase9_decisions.md`:

- **P9-CP98-B-ACCEPT:**
  - formal offline acceptance;
  - the accepted test evidence, as stated (neither regression run was entirely green; integrated CI is outstanding);
  - the capacity figures accepted as measured, with no further increase.
- **P9-CP98-TESTORDER-DEBT:** the four order-dependent backend tests, recorded as technical debt and not corrected.
- **P9-CP98-L1-CAP:** the US$2.50 Gate L1 allowance and test design, approved in principle.
- **P9-CP98-L1-PREP:** the preparation authority and its limits.

The Stage B report, the correction report and the design record carry acceptance banners.

## 2. Push

- Before pushing:
  - HEAD was `295a692`;
  - exactly 12 commits followed `881a341`, all `[skip ci]`;
  - the working tree was clean;
  - the remote branch was still at `881a341`, so it had not diverged.
- **Checked:** no added line matches a secret pattern or a model identifier; no audio, log, timeline or temporary file was added; no binary file.
- **Pushed:** the 12 reviewed commits plus the acceptance record (`eb7aae9`) to `feature/phase-9-lucy`. **Remote HEAD `eb7aae9b1ea89c1f2dd0767b9a8d294c8610cdc3`.**
- **No CI run was triggered.** The newest Actions run is still CI 245 (`a35088b`, 15 Dec).

## 3. Preparation changes (local, for review)

| Area | Change |
|---|---|
| Programme preflight | `live_session.programme_check` / `programme_position`. Programme spend = US$1.023722 (recorded before the CP9.7 anchor, 14 Dec 2026 10:37:12 UTC) + every cap-relevant ledger amount since. Every still-open reservation counts at its full amount, which is the most an unknown-usage settlement can charge. Running research refuses the start. The cap must fit the programme left **and** the month left (US$20 less month-to-date commitments). Otherwise `preflight` and `start` refuse and the owner decides. Nothing is lowered or raised automatically. |
| No bypass | `start` holds a PostgreSQL advisory lock (`diski9.evaluation.session`) on the evaluation database for the whole session; a second `start` is refused. The cap is still enforced as the session ceiling (month-to-date + cap) on every reservation: Chat, Talk, voice and research alike. |
| Month boundary | Month-to-date resets at the budget month end (Africa/Johannesburg), which would widen a running session's ceiling. `start` refuses within 3 h of the month end, and a running session stops 10 minutes before it (`month_boundary`). |
| Timeline | New `lucy/voice_timeline.py`. For a Talk session the launcher passes `LUCY_TIMELINE_PATH`, and the worker appends one JSON line per event beside the session record. Events: Talk on/off/refused, claim lost or superseded, mute, Stop, interruption, each turn's measures, turn result and refusal code, spoken-notice code, renewal, voice reservations, settlements and refusals, and browser measures. `reconcile` summarises it next to the ledger. |
| Browser playout | `lucy_talk.js` measures two loudness levels in the browser: the microphone and Lucy's audio as played. It sends only two numbers per event over a new `lucy.playout` RPC: end of your speech to Lucy audible (`end_to_audible_s`), and your interruption to Lucy silent (`barge_to_silence_s`). Values are validated (0–120 s). They are approximate, being threshold-based. |
| Claim-loss fencing | `exclusive.TalkClaim` is now a **lease**: it is held only for 2.5 s after the start of its last successful confirmation on the claim connection. Audio to recognition, synthesis allowances and voice reservations all require the lease. That check is in memory and never blocks. A newcomer waits a 3.0 s fence after taking the lock. A confirmation that fails, or takes more than 2 s, loses the claim and stops Talk. |

**Content-free by construction.** A timeline field survives only if it is a number, a boolean, `None` or a code of at most 48 characters using `[a-z0-9_.:-]`. Sentences, transcripts, replies and keys are dropped before writing. A test runs a full spoken turn with distinctive words and finds none of them in the file. No audio, level or text leaves the browser.

## 4. Automated timeline and reconciliation evidence

`reconcile` now prints two new sections.

**`voice_timeline`:**
- turns, and turns interrupted;
- by turn kind (ordinary, analytical): n, median, p90 and max for:
  - `first_audio_server_s`;
  - `first_substantive_server_s` / `first_substantive_release_proxy_s`;
  - `playout_end_server_s`;
  - `interruption_server_s`;
  - `interrupt_to_next_release_proxy_s`;
- browser `end_to_audible_s` and `barge_to_silence_s`, labelled as browser measures;
- every turn over 10 s, itemised;
- turn results and refusal codes;
- spoken notices (confirm on screen, cut short, corrected);
- Talk on/off reasons, claim events, renewals (ok / failed), Stop and mute counts;
- voice blocks reserved, settled and refused; admitted audio seconds; characters sent; settled US$;
- `matches_ledger`, a cross-check against the ledger's voice reservations;
- the D2 references (first audio ≈2 s, open exception; interruption 0.5 s).

**`programme_after`:** spend, open reservations, the maximum, and `within_max`. Passing the programme maximum makes reconcile report **CHECK**.

**Measurement status:**
- `*_server_s` measures are worker-side LiveKit timestamps.
- `*_proxy_s` measures time the release of text to synthesis.
- Only `browser_*` comes close to what was actually heard, and it is approximate.

No measure is presented as audible latency unless it comes from the browser.

## 5. Evaluation programme financial boundary

**Formula (from the CP9.7 check scripts `carp.sh` and `carv.sh`):** programme spend = US$1.023722 + Σ cap-relevant ledger amounts since 2026-12-14 10:37:12 UTC.

The last recorded programme spend was US$2.914556 of US$5.5675. Month to date was US$12.798576 (CP9.7 R2 record). With those figures:

| Item | US$ |
|---|---|
| Programme left (5.5675 − 2.914556 − open 0) | **2.652944** |
| Month left (20 − 12.798576) | 7.201424 |
| Session cap | 3.00 |
| Gate L1 probe cap | **2.50** |
| **Effective allowance (lowest)** | **2.50** — fits |

- **Review point:** month to date 12.80 + 2.50 = 15.30, below the US$16 review point.
- **Refresh:** these figures are historical. `preflight` refreshes them from the evaluation ledger on the Mac at run time and refuses if 2.50 no longer fits. For example, any open reservation over US$0.152944 would refuse.
- **OpenAI cross-check (your screenshots):** December spend is US$9.95, below the ledger's month to date. The ledger charges reported usage × 1.25, so it is the conservative figure.
- **Still not enforced in code:** the programme maximum *across* sessions. It is checked at the start of each session and in reconcile, and enforced within a session through the ceiling. Broader programme-level enforcement can move to CP9.10.

**Tests:**

| Test file | Covers |
|---|---|
| `tests/test_cp98l1_prep.py` | The historical figures fit 2.50 and 3.00 is refused; open reservations, the month and running research all bind; the month guard and the supervisor's month stop |
| `tests/backend/test_backend_cp98_l1_prep.py` (PostgreSQL) | The ledger position (settled plus open) and the one-session lock across connections |

## 6. Claim-loss verification (B1 follow-up)

**The gap closed.** Before this change:
- a worker whose PostgreSQL claim connection died kept admitting audio inside blocks it had already reserved, until its next one-second check;
- a connection that *hung* blocked that check indefinitely;
- meanwhile PostgreSQL had released the lock, so a new window could get it.

**Now:**
- Authority is a 2.5 s lease. Audio, synthesis and reservations need a current lease, so they stop by themselves, whatever the control loop is doing.
- The newcomer waits 3.0 s after taking the lock. Any stale holder's lease has run out before the newcomer can reserve or send anything.
- A failed or slow (>2 s) check stops Talk and records `claim: lost`.
- Releasing never waits on a lost claim's connection.

**Verified offline (in-memory backend, simulated death and hang):**
- the lease lapses without confirmation and a failed confirmation is final;
- the stale holder has no authority by the time the newcomer does;
- `claim_talk` always sleeps the fence;
- a hung check stops Talk in under a second;
- release is immediate;
- the meter refuses audio and synthesis inside an open block once the lease lapses, without marking the block exhausted.

**Verified on PostgreSQL 16:**
- The server terminates the holder's backend without telling it. The newcomer is granted the lock only after the fence, and by then the holder holds no authority. The holder's next check reports the loss.
- A healthy holder is never displaced without a request.

**Cost:** Talk takes about 3 s longer to start. The browser now allows 20 s for that step.

**Remaining, for CP9.10:**
- PostgreSQL releases the lock of a *partitioned* connection only when TCP keepalive detects it. Until then newcomers are refused (fail closed, no double billing).
- Host failure recovery and keepalive tuning.
- The turn lock (not billable audio) is not fenced. Its worst case is two turns' reservations, both inside the one ceiling.

## 7. Mutation evidence (preparation safeguards)

11 of 11 deliberate weakenings were caught by `tests/test_cp98l1_prep.py`:
1. audio not gated by the lease;
2. no fence;
3. a lease that never lapses;
4. a hung check not timed out;
5. open reservations ignored;
6. the month allowance ignored;
7. text allowed into the timeline;
8. the month deadline ignored;
9. running research allowed;
10. browser values unchecked;
11. synthesis not gated by the lease.

## 7a. Test evidence

| Run | Result |
|---|---|
| New offline tests (`tests/test_cp98l1_prep.py`) | 23 passed |
| PostgreSQL 16 (`test_backend_cp98_l1_prep.py` plus the Stage B exclusivity and voice-ledger files) | 15 passed |
| Mutations (§7) | 11 of 11 caught |
| Targeted regression: every `tests/test_cp9*`, `test_lucy*` and `test_p9*` file and every Lucy, research and CP9.x backend file, on PostgreSQL | **1,425 passed, 2 failed, 3 skipped** (9 min 28 s) |

- **The two failures:** both are in the accepted CP9.7 launcher tests (`test_cp97_stage4a_launcher.py`). `checks()` now also reads the programme position, which their database stub did not provide.
- **The fix:** their shared stub now supplies a zero programme position and a fixed month check. Their assertions are unchanged.
- **Rerun:** that file and the other launcher files pass, 33 of 33. The full regression was **not** rerun after the fix, so it is not claimed green.
- Integrated CI is still outstanding.

## 8. Provider accounts (your screenshots, 16 Dec 2026) and pricing questions

| Provider | What the account shows | Consequence |
|---|---|---|
| **OpenAI** | Project Diski9-Lucy, residency **Global**, project limit **US$25**, December spend US$9.95 (US$15.05 left); organisation limit US$120 | **No regional-processing surcharge** (question 3). The project limit leaves room for US$2.50. |
| **Deepgram** | Pay As You Go, **US$199.10 prepaid credit**, auto-reload **off**, **no card** on file | It cannot charge beyond the prepaid credit. Observed rate on a 4 min 05 s Nova-3 + keyterms stream: US$0.02528, about **US$0.0062 per minute**. |
| **Cartesia** | **Pro** (renews 3 Jan 2027), overages **not enabled**, **69,290** credits left (1 credit = 1 character) | No overage can be billed; synthesis stops when credits run out. The 20,000-character session limit fits easily. |
| **LiveKit** | **Build** plan, next invoice **US$0.00**; additional participant minutes priced **US$0.00 per 1,000**; self-hosted end-of-turn requests 212 of 7,500 a month, barge-in 14 of 40,000 | The participant rate is covered (question 2). Self-hosted turn detection is a quota, not a charge, and no LiveKit Cloud agent is used. |

**Question 1: Deepgram idle and keepalive billing.**
- Deepgram's official pricing page says streaming is billed per second of processed audio, with no minimum and no rounding.
- It does not say whether KeepAlive messages are billed. The LiveKit plugin sends one every 5 s while the stream is open and no audio flows (for example while muted).
- The ledger charges admitted audio seconds, rounded up per block.
- **Residual uncertainty:** if Deepgram did charge idle connection time, at most about 12 min × US$0.009 ≈ US$0.11 would be outside the ledger in Gate L1, taken from prepaid credit.
- **No correction is proposed now.** Gate L1 measures it instead: reconcile prints `admitted_audio_s`, to compare with the Deepgram usage log's audio duration for the session (one number).
- If the gap is material, the smallest correction is to charge listening wall-clock time instead of admitted audio.

**Question 4: Cartesia.** The account is consistent with the conservative ledger rate.
- US$65 per 1M is the overage rate.
- The Pro plan works out to US$50 per 1M.
- The marginal cash cost within the credits is US$0.

## 9. Proposed final voice price table — **PENDING APPROVAL (not active)**

| Item | Ledger rate | Basis |
|---|---|---|
| OpenAI uncached input | US$2.00 / 1M tokens | Official standard rate; Global residency |
| OpenAI cached input | US$0.10 / 1M | Official |
| OpenAI output | US$10.00 / 1M | Official |
| Deepgram Nova-3 + keyterms | **US$0.0090 / min** | Regular US$0.0077 + keyterms US$0.0013; the observed rate is about US$0.0062, so 45 % headroom |
| Cartesia Sonic | **US$65 / 1M characters** | Pro overage rate; overages are off |
| LiveKit | **US$0.0005 / participant-minute** | Conservative; the account bills US$0.00 |
| Safety factor | ×1.25 | Unchanged |

**Effect on Gate L1:** these are the rates the Gate L1 simulation already used, so its feasibility is unchanged.
- Expected about US$1.52.
- Peak outstanding about US$0.45.
- Minimum headroom US$0.89.
- About US$1.80 with one unknown-usage turn.

**Activation:**
1. You approve the table.
2. A reviewed commit sets `voice_pricing.APPROVED`, dated and within the 45-day freshness limit.
3. Until then, `preflight --voice` reports that prices aren't approved and Talk refuses (fail closed).

## 10. Gate L1 test card and checklist

See [`docs/evaluation/cp98_gate_l1_test_card.md`](../../evaluation/cp98_gate_l1_test_card.md). It covers about 12 minutes and 22 owner turns, 10 of them planned interruptions, as natural prompts rather than a script. It includes:
- Mute and unmute, Stop and End;
- a spoken reassessment request with its card left unclicked;
- the 10-minute sign-in renewal;
- an 11-item experience checklist (responsiveness, interruptions, naturalness, personality, football judgement, disagreement, simplicity, recognition, controls, confirmation, overall).

## 11. Mac procedure (in order; each step only when authorised)

Run in Terminal on the Mac (zsh). Every block stops at the first problem and changes nothing it should not.

**Step A: update to the reviewed commit** (after the preparation commits are reviewed and pushed). It is pinned: the update refuses anything except the reviewed code.

```bash
cd ~/Desktop/diski9-p9 && [ -z "$(git status --porcelain --untracked-files=no)" ] && git fetch -q origin feature/phase-9-lucy && git merge-base --is-ancestor a32b0ba83f430dc2b9a2c869a10d7ec91eb0c606 FETCH_HEAD && git merge --ff-only FETCH_HEAD && git diff --quiet a32b0ba83f430dc2b9a2c869a10d7ec91eb0c606 HEAD -- src pyproject.toml uv.lock migrations_app migrations && echo "UPDATED to $(git rev-parse --short HEAD); code identical to a32b0ba83f430dc2b9a2c869a10d7ec91eb0c606" || echo "STOPPED: not updated (dirty tree, wrong commit or code differs)"
```

The pin is deliberate. Activating the approved prices changes `src/` in a later reviewed commit. Step A will then be reissued pinned to that commit, and this version refuses it rather than accepting whatever is newest.

**Step B: install the voice packages and the turn-detector model** (once; no provider call).

```bash
cd ~/Desktop/diski9-p9 && uv sync --extra lucy --extra lucy-live --extra lucy-voice --extra server && uv run --no-sync python -m diski9.lucy.worker download-files && echo "INSTALLED"
```

**Step C: preflight** (read-only; no provider call; refreshes the programme and month figures). Before price approval it reports that prices aren't approved, which is expected; all other lines should read OK.

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight --voice --cap 2.50 --development-rounds
```

**Step D: start Gate L1** (only with separate execution authorisation, after price approval). Then follow the test card.

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session start --voice --cap 2.50 --development-rounds
```

**Step E: reconcile** (read-only, after Ctrl-C).

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile && uv run --no-sync python -m diski9.lucy.live_session account --authorised 22
```

Send the printed output and the checklist. Optionally, add the Deepgram usage log's audio duration for the session.

Why `--development-rounds`: it makes the evaluation round, and with it the saved portfolio for the read-only discussion, visible for this session only, as in the CP9.7 sessions. Your View applying stays off.

## 12. Blockers and estimates

**Blockers before Gate L1:**
1. Review of these preparation commits and authorisation to push them.
2. Approval of the price table (§9) and its activation commit.
3. Steps A–C on the Mac, with preflight passing on refreshed figures.
4. Separate execution authorisation.

**Not blocking:** the Deepgram keepalive question (measured at Gate L1) and the deprecated turn detector (D8 debt).

**Remaining effort (indicative):**

| Work | Hours |
|---|---|
| Pre-L1 activation and Mac setup | about 1 |
| Gate L1 | 2–4 |
| Stage C | 7–11 |
| Stage D | 6–10 |
| Stage F | 5–8 |
| **CP9.8 remaining** | **21–34** |
| CP9.9 | 22–36 |
| CP9.10 | 20–32, now also covering keepalive and host failure for the claim, and programme-level enforcement across sessions |
| **Phase 9 remaining** | **63–102** |
