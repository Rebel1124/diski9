# CP9.8 Stage B — Targeted corrections and capacity increase

## Consolidated correction report

- **Date:** 15 December 2026
- **Prepared by:** Claude Code, for independent review and owner decision
- **Authority:** P9-CP98-B-REVIEW (owner and ChatGPT review of Stage B) and the owner's capacity decision P9-CP98-B3-CAPACITY.
- **Status:** implemented and tested offline. **Stage B formally accepted as an offline implementation checkpoint (owner, 16 Dec 2026; P9-CP98-B-ACCEPT)**; Gate L1 cap US$2.50 approved in principle (P9-CP98-L1-CAP). Pushed with the acceptance record (no CI). Live behaviour is established only at Gate L1.
- **What offline evidence cannot show:** live provider behaviour, latency, recognition accuracy or conversational quality. No paid call, provider change, CI run or database migration was made. The owner's evaluation database and ledger live on the owner's Mac and were not reachable from this work: they are unchanged.

**Correction to my earlier message:** Stage B had **seven** local commits after `881a341`, not eight.

---

## 1. Corrections implemented

### B1 — One active Talk session per owner

`lucy/exclusive.py` uses **PostgreSQL session-level advisory locks** on a dedicated connection (`pg_try_advisory_lock`). They are visible to every worker process using the database and need no table or privilege, so **no migration** was required. An in-memory backend with the same protocol serves tests and the offline demonstration.

| Requirement | How it is met |
|---|---|
| At most one active Talk session per owner | A room in Talk holds the owner's Talk claim, taken **before** its first recognition block |
| Simultaneous attempts cannot compete | A newcomer must first take the owner's single "wanted" lock. Only one can; others are refused at once |
| Superseded or stale sessions stop billable audio | Newest wins (design D-7). The holder checks every second, stops listening, settles its reservations, releases the claim and is told ("Talk moved to another window"). **Every voice reservation also requires the claim**, so a stale session cannot reserve further audio or speech |
| Reconnect and renewal keep the session | The claim and meter belong to the room's job. A reconnect within the 30 s grace keeps both; a renewal changes only the handoff |
| A stale tab cannot regain authority by replay | Renewals are single-use and bound (unchanged). Starting Talk always needs the claim, which only the newest request can take |
| Competing Chat and Talk rooms | An owner-level **turn lock** in `TextHandler`: a turn from another room while one runs is refused as `busy` before anything is reserved. The room lock still queues turns within a room |
| Termination, expiry, worker failure | Released on End, on leaving Talk, when the owner's participant is gone for 30 s, and on job shutdown. **If the worker process or its connection dies, PostgreSQL releases the lock immediately** (tested by killing the holder's connection) |

The Chat-to-Talk room transition is unchanged and accepted.

### B2 — Spoken reassessment requests need an on-screen click (temporary, until Stage D)

- A challenge or retry token drafted from a **spoken** turn carries a signed `sp` claim. It is added only for spoken tokens, so every other token's canonical form is unchanged. Removing it breaks the signature (tested).
- `accept_card` **never starts** such a token. It is kept as a card ("Ask Lucy to reassess / Not now") that runs only through the existing click path, with its signature, ownership, freshness, budget and single-use checks unchanged.
- Spoken affirmatives, duplicate or misrecognised finals and repeated requests therefore cannot start a paid reassessment.
- Typed requests keep the accepted R5 behaviour.
- After a spoken request, Lucy says: "If you'd like me to run that reassessment, confirm it on screen." The notice is authorised by the synthesis gate like any speech.
- **Lucy's conversation is not restricted.** She remains free to agree, disagree, meet the owner halfway or draft a challenge. Only starting the separate paid operation needs the click.
- Acceptance and Your View remain click-only. No voice-initiated research.

### B3 — Input reservation 108,000 tokens

`engine.TURN_RESERVATION = {"openai_input": 108_000, "openai_output": 2_400}` is the single authority for Chat and Talk. It feeds the reservation, the dispatch guard, the allowance shown to the owner and the accounting classifier.

- Everything else is unchanged: 4 calls, 6 tools, 700 output per call, the window (12 turns, 12,000 characters), the tool-result limit (12,000 characters), the instructions and tool schemas (C1, no prompt growth), and the 25 % buffer.
- The CP9.7 tests that demonstrated the dispatch guard at its boundary are kept, explicitly pinned to the CP9.7 reservation. New boundary tests exercise 108,000.
- Earlier 64,000-unit conversation rows are still classified as conversation. No ledger row is rewritten.

### Recognition and synthesis exposure (§6)

- **6.1 Recognition, enforced where audio is dispatched.**
  - Every audio frame passes `VoiceMeter.admit_audio` inside the worker's `stt_node`, **before** the Deepgram stream.
  - Frames that no reserved block has room for are dropped, whatever the control loop is doing.
  - Blocks are consumed and settled on the **audio seconds admitted**. That is what recognition bills: Deepgram's official page says "Billed per second, with no block-based rounding".
  - Source check of the SDK: the Deepgram stream consumes each frame once from its input channel and does not re-send frames after a reconnect, so admitted seconds bound what can be billed.
  - A stalled loop (no ticks at all) cannot pass audio beyond the reservation (tested).
  - Shutdown settles admitted seconds; frames after it are dropped.
  - Idle (muted) blocks are settled and replaced before the 300 s abandoned sweep.
- **6.2 Synthesis.**
  - Every text chunk, including acknowledgements and notices, passes `authorised_text` in `tts_node` before it reaches Cartesia.
  - **Synthesis retries are now off** (`tts_conn_options.max_retry = 0`). A retry would resend text authorised once. A failed synthesis leaves the reply on screen.
  - Interrupted synthesis is charged on characters sent, not heard. Duplicate dispatch cannot occur: each chunk passes the gate once.
  - Provider-side text normalisation: Cartesia's official page bills "1 character costs 1 credit for TTS" on the input text. LiveKit's default transforms run after authorisation and only remove characters, so authorised characters are always at least what is sent.
  - Lost meters are settled in full by the sweep (unchanged).

### Streaming and interruption (§7)

- **Already-heard text cannot be withdrawn.** When some of a reply has been **played** and the answer then ends incomplete, or turns out not to match the validated reply, Lucy says so:
  - "That answer was cut short, so don't rely on the part you heard. What happened is shown on screen."
  - "Correction: what I just said didn't match my final answer. The full answer is on screen."

  Both notices pass the synthesis gate. If not covered, nothing is spoken and the screen shows the state. If nothing had been played, the ordinary failure message is used.
- **Measures are now named for what they measure:**

  | Measure | Basis |
  |---|---|
  | `first_audio_server_s`, `first_substantive_server_s`, `playout_end_server_s`, `interruption_server_s` | The worker's LiveKit timestamps |
  | `first_substantive_release_proxy_s`, `interrupt_to_next_release_proxy_s` | Release of text to synthesis |

  **No measure claims browser-audible latency.** Browser playout is a Gate L1 measurement.
- The latency exceptions are unchanged. Reply-only streaming, stale-result suppression, exact settlement of dispatched calls, single flight and research independence are unchanged.

### Launcher

- `--cap USD` sets a **lower** session cap for a separately authorised probe. It is refused if it is not positive or is above US$3.00, the ceiling stays at most US$20, and the cap is recorded in the session record and checked at reconcile.
- The Gate L1 instructions keep the `server` extra (§8).

---

## 2. Tests and mutation evidence

**New and updated tests:**

| File | Tests | Scope |
|---|---|---|
| `test_cp98b_exclusive.py` | 11 | Claim protocol, takeover, simultaneous newcomers, lost claims, controller integration, stale-session reservations, cross-room turns on the real `TextHandler` |
| `backend/test_backend_cp98b_exclusive.py` | 4 | Real PostgreSQL across connections, worker crash, turn lock, five simultaneous newcomers |
| `test_cp98b_spoken_confirm.py` | 5 | Signed marker, click-only spoken cards (challenge and retry), typed unchanged, real handler, spoken pointer |
| `test_cp98b_capacity.py` | +9 | One authority for both modes, exact boundary (81,000 + 27,000 dispatches; one token over is refused before dispatch), usage-based settlement, unknown usage (full US$0.30), insufficient headroom, shared ceiling with open voice, abandoned sweep, historical classification, no migration, revised busiest turn |
| `test_cp98b_voice_budget.py` | rewritten | Audio admission, stalled loop, idle rotation, refused renewal at the dispatch point |
| `test_cp98b_voice_controller.py` | +5 | Cut-short and corrected notices, no false notice, measure names, the audio gate |
| `test_cp98b_voice_worker.py` | updated | Synthesis retries are zero |
| `test_cp98b_l1_budget.py` | 3 | Gate L1 feasibility through the real ceiling code (§8) |
| `test_cp98b_launcher.py` | +2 | Probe cap |

**Updated accepted tests:**
- `test_cp97_stage4a_turn_capacity.py`: new amounts, with the guard-boundary tests pinned to the CP9.7 reservation.
- `test_cp97_stage4c.py`, `test_cp96s2r.py`: the boundary is derived from the reservation; at 64,000 it reproduces the original 29,000 exactly.
- `test_cp96f_finance.py`, `test_cp96d_lucy_core.py`: US$0.30.

**All CP9.8 Stage B tests:** 151 passed.

**Targeted regression** (local; PostgreSQL 16; CI not run): 3,251 passed, 4 failed, 13 skipped (a `-k` selection of every area the corrections touch: Lucy, CP9.6 to CP9.8, C2/C3, budget, ledger, research, confirmations and cards, settlement, worker, launcher, sessions and owner tools; 20 min 35 s). **The 4 failures are a selection artefact, not a defect:**
- `test_backend_achievements::test_an_unchanged_entry_keeps_its_earlier_settlement_revision`
- `test_backend_corrections::test_only_the_owner_with_recent_authentication_can_reopen`
- `test_backend_cp6_celebrations::test_acknowledging_an_older_card_leaves_later_achievements_pending`
- `test_backend_cp6_celebrations::test_after_acknowledgement_nothing_repeats_across_sessions_and_devices`

Each depends on earlier tests in its module that the filter deselected. Run in full, the three modules pass (45 of 45) on the corrected code. The same four tests fail identically in isolation at the untouched baseline `881a341`. They are outside Lucy and were passing in the earlier full run.

**Mutation evidence, new safeguards (15 of 15 caught):**

| # | Safeguard weakened | Result |
|---|---|---|
| N1 | Simultaneous newcomers cannot both proceed (in-memory and PostgreSQL) | caught |
| N2 | A superseded Talk session stops | caught |
| N3 | A stale session reserves nothing further | caught |
| N4 | One turn at a time across rooms | caught |
| N5 | A spoken reassessment is never started by the server | caught |
| N6 | Spoken drafts are marked | caught |
| N7 | Audio admitted only while covered (dispatch point) | caught |
| N8 | Synthesis gate before dispatch | caught |
| N9 | Synthesis never retried | caught |
| N10 | 108,000 boundary refuses before dispatch | caught |
| N11 | Revised reservation value | caught |
| N12 | Open voice reservations in the combined ceiling | caught |
| N13 | Earlier turn rows still classified | caught |
| N14 | A probe cap only lowers the session cap | caught |
| N15 | Cut-short notice after part was heard | caught |

**Original Stage B mutations re-run on the corrected code:** 20 of 21 caught. M6 targeted the old wall-clock tick, which no longer exists; it is superseded by N7, which enforces the same safeguard at the stronger dispatch point.

---

## 3. Revised token capacity (measured)

The CP9.7 busiest supported turn, with actual production payloads through the real engine, registry, adapter and reservation:

| Metric | Before | Owner's expectation | **Measured** |
|---|---:|---:|---:|
| Per-call input (calibrated) | 11,494 · 14,869 · 17,455 · 20,148 | unchanged | **identical**, in Chat and Talk |
| Busiest turn total | 63,966 | 63,966 | **63,966** |
| Total reservation | 64,000 | 108,000 | **108,000** |
| Spare capacity | 34 | 44,034 | **44,034** |
| Room before the fourth call | 4,182 | 48,182 | **37,182** |
| Utilisation | 99.95 % | 59.23 % | **59.23 %** |

**Discrepancy in the room figure.** The dispatch guard keeps one full call's allowance free before each dispatch: the reservation ÷ 4 calls, which is 27,000 at 108,000 (it was 16,000). The room is therefore 108,000 − 27,000 − 43,818 = **37,182**. The expected 48,182 assumed the allowance stayed at 16,000. The guard is unchanged, and the 4,000 minimum is met by a wide margin. No change is proposed.

**Boundaries tested:**
- 81,000 used + 27,000 = 108,000 is dispatched; one token more is refused before dispatch.
- 4 calls, 6 tools and 700 output per call are unchanged and asserted.

---

## 4. Revised financial reservation and combined-cap evidence

**Calculation** (code: `pricing.reservation_amounts`; rates matched to OpenAI's official standard rates):

(108,000 × $2/1M + 2,400 × $10/1M) × 1.25 = (0.216 + 0.024) × 1.25 = **US$0.30**, up from US$0.19.

**Enforcement** (verified in code, not inferred from estimates):

| Cap | Enforcement | Evidence |
|---|---|---|
| US$20 monthly ceiling | `budget.check` on every reservation. Fail-closed authority `require_authorised_ceiling` (above 20 refused at startup). Counts settled charges plus open turn, research, lookup and **voice** reservations | Tests: insufficient headroom refuses before dispatch; a US$0.30 turn refused while voice holds US$0.11275 under a US$0.40 ceiling, accepted after settlement; concurrent voice and text on PostgreSQL never pass the ceiling |
| US$16 review point | **A notice by decision, never a cutoff** (P9-CEILING-20). Shown in the usage summary (`review_point_reached`) | Unchanged |
| US$3 session cap | The launcher sets the ceiling to month-to-date + US$3, never above US$20. Every reservation is checked against it, voice included | Launcher tests |
| Evaluation programme maximum | **Not a separate code limit.** CP9.7 managed it by choosing each session's cap within the remaining programme amount and reconciling after. Disclosed rather than claimed | — |
| Future Gate L1 cap | `--cap` (lower only) sets ceiling = month-to-date + cap | Tests; simulation (§8) |

**Unknown or abandoned usage:**
- A dispatched turn with unknown usage is charged the full US$0.30 (tested).
- An abandoned reservation is swept at its full US$0.30 (tested).
- Voice reservations are swept at their full amounts (unchanged).

**Settlement** stays on reported usage: a 2,000-token reply settles at about US$0.0056, not US$0.30 (tested).

---

## 5. Remaining limitations

1. **No live evidence** for anything in this report (§8).
2. **Paid voice stays refused** until the owner approves a price table (§9).
3. **The Talk claim and turn lock use the research store's database.** Lock release on an unclean host failure (not a process crash) depends on PostgreSQL noticing the dead connection (TCP keepalive). On the owner's Mac, database and worker run together, and a process crash releases at once.
4. **Turns from a second room are refused, not queued.** The owner sees "Lucy is busy with another request" and can ask again.
5. **Recognition coverage is bounded on audio admitted.** Whether Deepgram bills keepalive messages on an idle open connection is not stated on its page (§9); idle blocks are rotated on admitted seconds.
6. **B2 is temporary.** Stage D replaces it with the authenticated verbal confirmation.
7. All Stage B limitations not addressed here stand, with these amendments:
   - limitation 7 (cross-room sessions) is **resolved** by B1;
   - limitation 8 (spoken reassessment) is **resolved** by B2;
   - limitation 10 is **clarified** by the renamed measures.

---

## 6. Owner decisions required

1. **Gate L1 probe cap.** US$1.00 does not fit the agreed scope (§8). I recommend **US$2.50**, within the US$3 session cap: no ceiling increase.
2. **Voice price table approval** (§9). I recommend the conservative table proposed below, once the account-specific confirmations are supplied.
3. **Push authorisation** for the Stage B and correction commits after review.

---

## 7. Stage B acceptance recommendation

I recommend accepting Stage B with these corrections, subject to the targeted regression result above. Every authorised correction is implemented, and every new and existing safeguard is mutation-proven. What remains open is live validation, which belongs to Gate L1 by design.

---

## 8. Gate L1 readiness and proposed budget

**Readiness:**
- Code ready.
- Not ready to run until:
  - the price table is approved and committed;
  - push is authorised;
  - the ledger and provider balances are refreshed on the Mac;
  - turn-detector files are present;
  - the microphone and room are confirmed (D12).

**Scope.** One continuous Talk session of about **12 minutes** (past the 10-minute handoff, with one in-room renewal):
- 22 owner utterances, of which **10 interrupt a reply**, the agreed minimum;
- ordinary conversation;
- analytical turns: Power and Tempo; portfolio snapshot and comparison;
- constructive disagreement, and a reconsideration request. Its card is **not** clicked: no paid reassessment, no research;
- mute and unmute;
- Stop;
- End.

**Simulation** through the real reservation, settlement and ceiling code (`test_cp98b_l1_budget.py`), using the proposed conservative prices (§9):

| | US$1.00 cap | US$2.50 cap |
|---|---|---|
| Outcome | **Stops at utterance 11 of 22.** The ceiling refuses the next US$0.30 turn; charged US$0.68; never above the cap | **Full scope completes** |
| Expected charge (ledger-equivalent) | — | ≈ **US$1.52** (voice US$1.08, OpenAI ≈ US$0.44) |
| Peak outstanding reservations | ≈ US$0.45 | ≈ US$0.45 (one US$0.30 turn + recognition + one synthesis allowance) |
| Minimum headroom during the session | — | US$0.89 |
| One turn's usage unknown (full US$0.30) | — | ≈ US$1.80 |

**Recommendation: US$2.50**, enforced as month-to-date + 2.50 through `--cap 2.50`. That is inside the existing US$3 session cap and US$20 ceiling, with no increase.

The voice figure is **ledger-equivalent**: Cartesia at the overage rate on every character. If the owner's Cartesia plan credits cover them, marginal cash is much lower, but the cap is enforced on the ledger figure, as decided (D6).

**Alternative:** US$1.00 for an 11-utterance session of about 6 minutes with 5 interruptions, plus a supplementary interruption session later. This would **not** demonstrate operation past 10 minutes, so it is not recommended.

**Owner procedure** (reviewed implementation; guarded; macOS zsh). The commit is pinned once pushed:
```bash
cd ~/Desktop/diski9-p9 && git fetch origin feature/phase-9-lucy && git merge --ff-only origin/feature/phase-9-lucy
```
```bash
uv sync --extra server --extra lucy --extra lucy-live --extra lucy-voice
```
```bash
uv run --no-sync python -m diski9.lucy.live_session preflight --voice --cap 2.50
```
```bash
uv run --no-sync python -m diski9.lucy.live_session start --voice --cap 2.50
```
Follow the 22-prompt card, then press Ctrl-C.
```bash
uv run --no-sync python -m diski9.lucy.live_session reconcile
```
Send back the reconcile output and the 10-question experience checklist. No screenshots are needed. The preflight fails closed until prices are approved, the voice keys and packages are present, and the turn-detector files exist; it prints names, never values.

**Small preparation item before L1** (not done; not authorised in this checkpoint): have the launcher write the worker's content-free timeline lines into the session record, so reconcile reports the latency measures without manual collection.

---

## 9. Provider pricing verification

Read from the **official** pages on 15 December 2026:

| Provider | Official figure | Billing detail | Proposed ledger price |
|---|---|---|---|
| OpenAI `gpt-6.2-sol`, Standard (developers.openai.com/api/docs/pricing) | $2.00 input, $0.10 cached, $10.00 output per 1M (short context up to 272,000 input tokens) | Regional processing (data residency) +10 %; Fast and Ultrafast tiers cost more (not used: Standard is configured) | Unchanged table (matches) |
| Deepgram Nova-3 streaming (deepgram.com/pricing) | "$0.0048 (was $0.0077) / min" promotional, **no end date stated**; keyterm prompting $0.0013/min | "Billed per second, with no block-based rounding"; no minimum | **$0.0077 + $0.0013 = $0.0090/min** (the regular rate: the promotion may end without notice) |
| Cartesia Sonic (cartesia.ai/pricing) | Free 20K credits; **Pro $5 / 100K**; Startup $49 / 1.25M; Scale $299 / 8M; 1 credit = 1 character | Overage Pro $65 / Startup $45 / Scale $38 per 1M. "With overages off, new requests are blocked." Commercial use needs a paid plan | **$65 per 1M characters** (the highest overage rate; ledger-equivalent whatever the credits) |
| LiveKit (livekit.com/pricing) | Build: 5,000 WebRTC minutes, 1,000 agent session minutes ("by an agent deployed on LiveKit Cloud"), 5 concurrent agent sessions | **The Build page does not state that it hard-stops**; Ship overage $0.0005 per WebRTC minute | **$0.0005 per participant-minute.** A zero price is **not** justified by the page |

**Starter versus Pro.** Cartesia's plans are named Free, Pro, Startup and Scale; "Starter" is not one of them. The Stage A assumption of Pro ($5, 100K credits, commercial licence) is consistent with the page. Which plan the account is on must be confirmed.

**Account-specific confirmations needed from the owner** (no public research needed):
1. **Cartesia:** the current plan, and whether overages are on or off.
2. **Deepgram:** whether a card is on file, and which rate the account is shown.
3. **LiveKit:** the plan (Build expected), and whether the dashboard counts a self-hosted worker as agent-session minutes.
4. **OpenAI project:** whether regional processing (data residency, +10 %) is enabled, and the hard-limit setting.

**Status:** paid voice remains **fail-closed** (`voice_pricing.APPROVED` is `None`). The proposed table is used only in the simulation test and is not approved.

---

## 10. Effort

Elapsed effort is not measured and is not estimated after the fact.

The Stage A plan gave Stage B 10–15 h. The authorised corrections (B1–B3, exposure guards, pricing, simulation) are **additional** to that figure, and their effort is not separately measured. The remaining work estimate is stated afresh:

| Remaining CP9.8 | Hours |
|---|---|
| Pre-L1 preparation (price table commit, timeline capture in the session record) | 1–2 |
| Gate L1 | 2–4 |
| Stage C | 7–11 |
| Stage D | 6–10 |
| Stage F | 5–8 |
| **Total** | **21–35** |

This replaces the earlier "unchanged total" wording, which did not reconcile.

**Remaining Phase 9:** 21–35 (CP9.8) + 22–36 (CP9.9) + 20–32 (CP9.10) = **63–103 h**. These are indicative, not deadlines.

---

## 11. Commits and evidence references

**Starting point:** `881a341`. The earlier Stage B commits are `5b88f1a`, `b89b9e6`, `147ce29`, `4b6b87f`, `c19bd5c`, `917bfda` and `9436d70`.

**Correction commits:**

| Commit | Content |
|---|---|
| `cabff70` | B3: reservation 108,000 |
| `17a725f` | B1: Talk claim and owner turn lock |
| `102a6be` | B2: spoken reassessment confirmation |
| `16a6be9` | Exposure guards, notices, measure names, probe cap, L1 simulation |
| (this commit) | This report, the decision rows and the Stage B report amendment |

**Skips in the earlier full run (all 61 accounted for):**

| Reason | Count |
|---|---:|
| Need a real Supabase Auth server (CI provides it) | 28 |
| Need the Supabase local harness | 26 |
| Need the local Supabase Auth | 2 |
| Need the harness signing key | 1 |
| Need a real Supabase auth schema | 1 |
| The owner's football copy exists only on the Mac | 1 |
| Saved research rows not available | 1 |
| The separate `livekit-api` environment | 1 |

**Full-run record.** The original full run was **not** green: 6,460 passed, 2 failed, 61 skipped. The two failures were environment-caused and passed in separate targeted reruns (35 of 35). That run is not repeated here; the corrections are covered by the targeted regression above.
