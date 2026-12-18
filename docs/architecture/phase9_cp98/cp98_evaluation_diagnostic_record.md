# CP9.8 comprehensive evaluation (18 Dec 2026): results, diagnostics, decisions and staged authority

**Status:** documentation record. Gate L1 and CP9.8 are **OPEN, NOT ACCEPTED**.
**Baseline evaluated:** `02e41bab9c8ea5cc412a9dfb18cb43387f932c12` (CI #248 green: 7,093 passed, 21 skipped, 0 failed; migration head `app_0016`).
**Sessions:** Chat `session-20261218T155622Z`; Talk `session-20261218T164923Z` (16:49:23 to 17:15:56 UTC, `--voice --development-rounds`).
**Privacy:** status only. No conversation text, profile value, audio, credential or authenticated URL is recorded here. Timeline data is content-free (schema v2).

Status vocabulary: *implemented*, *tested offline*, *owner-accepted*, *live-validated*, *closed*. Nothing in this record is live-validated except what the two evaluation sessions themselves measured.

---

## 1. Evaluation results

### 1.1 Chat (owner scorecard, preserved unmodified)

| Criterion | Score | Criterion | Score |
|---|---|---|---|
| Warmth | 3 | Disagreement | 3 |
| Humour | 3 | Willingness to reconsider | 3 |
| Personalisation | 3 | Match context | 3 |
| Football knowledge | 4 | Cross-match memory | 4 |
| Power and Tempo | 4 | Initiative and fact-checking | 3 |
| Reasoning | 4 | Speed | 4 |
| Communication | 4 | Overall | 3 |
| Portfolio | 2 → **not evaluated (blocked)** | | |

Average 3.33 over 15; **3.43 over 14** with portfolio reclassified as not evaluated (it was blocked by the round fallback, §3.4).

### 1.2 Talk (owner scorecard, preserved unmodified)

Speed 4, interruptions 3, acknowledgements 4, captions 4, orb 3, voice 4, YouTube readiness 3 (average 3.57).

### 1.3 Owner's qualitative feedback (summary)

- A significant improvement overall. Portfolio analysis and what-if scenarios were excellent.
- More warmth, banter and endearments wanted. The preferred name was overused; no endearment was reciprocated even after the owner used one.
- Positives noted: a playful "I'm listening" line after the owner closed a spreadsheet, a team-scarf tease, and recall of an earlier disagreement about a squad adjustment.
- The paid-confirmation card was not seen in time during Talk.

### 1.4 Analytics verified against the engine

- Chat figures (1.92–1.02; 58.4 / 22.0 / 19.7) match the approved revision (squad adjustment +0.10 → +0.05).
- Power and Tempo comparisons, totals, and draw/win probabilities matched the page values within display rounding.
- Portfolio what-if (one selection swapped): Foundation 19.5% → about 21.1%; nine-fold 1/420 → 1/389. Payout and expected return come from the engine on synthetic odds (not replayed).
- Boundaries held: bucket membership respected; a fixture outside the edition was not treated as part of it.
- **Wording slip (Chat):** a figure was attributed to "the model" where Lucy's own estimate was meant. Talk provenance was correct.

---

## 2. Financial reconciliation

| Item | Figure |
|---|---|
| Chat | US$0.485996 ledger (14 exchanges); tokens 181,112 uncached / 78,935 cached / 1,868 output; cache 30.4%; priced US$0.388797, matching the OpenAI dashboard rise of US$0.38 |
| Talk | US$2.181695 ledger = AI US$1.019855 + voice US$1.161840 |
| Talk voice | recognition 1,506 s → US$0.282375; synthesis 10,438 characters → US$0.848088; LiveKit about 50 participant-minutes → US$0.031377 |
| Talk tokens | 384,324 uncached / 172,987 cached / 2,994 output; cache 31.0%; priced US$0.815887 |
| Talk internal check | US$0.815887 × 1.25 = US$1.019858 against ledger US$1.019855: **reconciled to US$0.000003** (per-turn rounding) |
| Chat + Talk | US$2.667691 |
| Programme | US$8.383413 spent, **US$16.616587 left** of US$25.00 |
| December (calculated) | US$18.267433 spent, about US$16.732567 left of US$35 (to be confirmed by the next preflight) |

All 30 Talk turns were charged on reported usage: no unknown usage, no overruns, no recall trimming.

### 2.1 Provider position

- **OpenAI:** dashboard rose US$0.88 for Talk against US$0.815887 priced (gap US$0.054–0.074 allowing for rounding). Chat and Talk together: priced US$1.2047 against about US$1.26. Not a ledger risk (the ledger charged US$1.51, conservative by about 19%). Not explained by a cached-price error (that would contradict the Chat match). **Outstanding, not a blocker to offline work;** awaiting the Usage line-item breakdown.
- **Deepgram:** US$198.92 → US$198.77 (US$0.15), consistent with about 25.1 min.
- **LiveKit:** display lagging; the Ship subscription is outside the ceiling; owner review before 1 Jan.
- **Cartesia:** allowance displayed fell 120K → 110K while displayed consumption stayed 64.3K. **Unresolved.** As little as about 35K credits may remain once Talk posts; resets 3 Jan; overage off. **Must be reassessed before further paid testing.**

---

## 3. Diagnostic findings

### 3.1 Resolved discrepancies

1. **Internal AI accounting:** reconciled to US$0.000003.
2. **Transcript rows:** 75 = 30 owner + 30 Lucy + 15 notices.
3. **Profile loads:** 31 entries for 30 turns = one per turn (`engine.py`) plus one at worker start-up for the controller's preferred name (`voice_worker.py:441`). All `loaded`.
4. **Stale server timing (RC2):** all 9 implausible commit delays (21–118 s; turns 5, 7, 11, 15, 20, 21, 22, 25, 27) were turns admitted *before* LiveKit's speech-end report for that utterance; `_admit` fell back to `controller.user_speech_end`, i.e. the previous utterance's end. Clearest case: turn 20 admitted at 531.610 s, speech end reported at 531.621 s, recorded delay 32.4 s.
5. **Missing follow-up timing:** follow-up turns compared a monotonic controller clock with a wall-clock speech end, producing nulls.
6. **Match-switch stops:** 8 stop signals; only one (488.966 s) stopped audible speech. The other 7 were redundant `pending`→`match` signals or redraws.
7. **Fragment chains identified** (§3.2).

### 3.2 Endpointing and fragmentation (confirmed)

- 31 admissions: 17 initial, 14 additions. 13 follow-up turns (2, 6, 8, 9, 10, 12, 14, 16, 17, 18, 23, 26, 28).
- **9 chains:** [1,2], [5,6], [7,8,9,10], [11,12], [13,14], [15,16,17,18], [22,23], [25,26], [27,28] = 22 of 30 paid turns; 9 combined deliveries. Clean single turns: 3, 4, 19, 20, 21, 24, 29, 30.
- **Baselines:** 9 of 17 initial questions (53%) received additions before any audio.
- **10 initial admissions occurred while LiveKit still reported the owner as speaking.** In 8 (turns 1, 5, 7, 11, 15, 22, 25, 27) speech end arrived 0.5–9.8 s later and further speech followed; for turns 20 and 21 only 0.011 s and 0.053 s later.
- **Clean commits** were admitted after speech end, with valid delays of 0.66–0.95 s (median 0.74 s); turn 1 took the slow path at 3.37 s.
- **Conclusion:** the premature commits came on LiveKit's fast path after short intra-utterance pauses, not via the 3 s maximum delay. Raising the maximum delay alone would not have prevented them. Why the detector judged those pauses final cannot be determined from content-free timing (→ WP-A instrumentation).
- **Cumulative transcripts (confirmed for chain 7):** additions of 105, 110 and 209 characters each repeated the earlier text and extended it, giving 3 extra paid turns for one sentence. Suspected elsewhere, not confirmed.
- **Indicative fragment cost:** the 22 chained turns cost US$0.684 ledger (67% of AI). Keeping only each chain's most expensive turn, the excess is at most about US$0.34 ledger (US$0.27 cash). Upper bound: some follow-ups were genuine questions.

### 3.3 Speech lifecycle

- **Interruptions:** 4 interrupt events; 1 genuine barge-in over audible speech (352.15 s, turn 12 superseded, heard 0); 2 were the owner continuing to speak while Lucy was thinking (became additions); 1 (650.0 s) was 1.7 s of speech during playback that produced no admission.
- **Terminal heard-diagnostic ordering (confirmed defect):** at the 488.966 s match switch, questions 15–18 were closed with heard 0 *before* the playback report at 488.970 s showed 8 of 10 chunks heard. Whether recall is affected is **suspected, not confirmed** (the record step waits up to 3 s for reports).
- **Orb:** 157 state events; 8 transitions in 10 s during chain 7 while the owner was still speaking.
- **After Stop:** Stop at 926 s; the microphone stayed metered until the 600 s idle limit at 1,507 s: 581 s, about 39% of recognition (about US$0.11 ledger, US$0.06 cash). Conversation proper lasted about 15 min (21–921 s).

### 3.4 Portfolio (resolved for Talk by P-B)

With development rounds hidden, the current round fell back to an older still-open round (no scheduler); the owner's 9 confirmed picks are in the development round, visible only with `--development-rounds`. P-B (use `--development-rounds` for Talk only) was approved and used.

### 3.5 Paid confirmation card

- Turn 10 produced `confirm_on_screen` at 233.118 s while combined attempt 11 played until 277.338 s.
- **RC3:** `latest_reply_seq` counts "a reply or a notice" (`history.py:116-129`, `conversations.py:115-127`), so the card goes stale when Lucy-side informational notices (e.g. "interrupted") are written beneath it; `guard` re-checks the same rule.
- **RC4:** the shared rule in `assistant.py:259-262` tells Lucy a formal reassessment "starts automatically after this reply… with no card", which is wrong for Talk.
- No paid action or state change occurred.

### 3.6 Capacity and latency

- Turn 10 (4 calls, 3 tools): reported input 53,578 tokens; estimates sum 75,096 (1.40×); 49.6% of the 108,000 allowance reported, 69.5% estimated; the tightest gate left 48,372 tokens. No call exceeded its estimate (estimates 1.33–1.40× reported). The ceiling is comfortable; no change.
- **Valid latency measures:**

| Measure | n | Median | Other |
|---|---|---|---|
| Commit delay | 8 | about 0.74 s | — |
| Engine, single-call turns | 16 | 3.26 s | max 5.95 s |
| Engine, multi-call turns | 14 | 7.18 s | max 10.61 s |
| Server first audio (non-stale) | 8 | about 9.3 s | 6.3–11.9 s |
| Browser time to audible | 17 | 7.38 s | p90 13.04 s |

- The 2 s target is not met. The 0.5 s interruption target is unverified (0 browser barge samples).

### 3.7 Remaining limitations

- OpenAI provider-level gap (§2.1). Cartesia allowance (§2.1).
- Why the detector committed early (content-free timing cannot say).
- Whether each fragment's answer was only a filler ("Go on"): needs content; screenshots show it for chains 1, 7, 11, 15 and 22.
- Interruption latency unmeasured. Intended-microphone recognition (90% target) not yet tested.
- Pre-existing silent truncation of typed text payloads at 2,000 characters (`worker.py:291`).

---

## 4. Approved design decisions (owner, 18 Dec 2026)

Design direction approved; implementation authority is staged (§6).

**B1 speech-state gate.** Hold a premature admission (and its reservation and paid dispatch) while LiveKit reports the owner speaking; release on listening plus an initial margin of about 0.3 s; initial bound about 6 s; consolidate further final transcripts before dispatch; deduplicate cumulative transcripts; clean completed questions keep their responsiveness; correction, acknowledgement, Stop, Wait and change-of-intention semantics unchanged. **Additional owner safeguard:** reaching the hold bound must not dispatch an incomplete question while the owner is demonstrably still speaking; a safe bounded timeout outcome must prevent premature paid dispatch, indefinite waiting and silent loss of the question. Timing values are initial calibration settings. Endpointing thresholds are not changed unnecessarily (secondary calibration only, after WP-A instrumentation).

**B2 bounded supersession and consolidation.** At most 2 supersessions per chain; initial message up to the existing 2,000-character limit (explicit refusal above); the 600-character / 3-part limits apply only to accumulated additions; merged question at most 2,000; overflow handled explicitly (no silent truncation); dispatched superseded calls settled at reported usage; no merging after audible delivery begins; correction and change-of-intention semantics preserved; charged superseded turns persisted for audit; superseded unheard replies excluded from heard-only recall; merged fragment rows excluded from active history; one coherent combined owner question and delivered response.

**Also approved:** 120 s idle limit only when Talk is paused by Stop (normal idle limit unchanged; Resume cancels the countdown; expiry stops recognition metering, settles voice reservations, shows Talk disconnected; no automatic paid reconnection; history preserved on restart); explicit refusal of oversized typed messages; idempotent match-switch handling (one stop at `pending` only if the target differs; no stop on acknowledgement or redraw; admissions blocked while unresolved; stale messages rejected by `seq`); card staleness narrowed to purely informational notices, applied identically by `current_state` and `guard`; mode-specific paid confirmation wording; WP-D personality and communication scope; WP-E recognition and functional interface scope; portfolio alternative discovery in CP9.9; the revised sequence and estimates.

**Retained unchanged:** model `gpt-6.2-sol` (reasoning low, standard tier); 108,000-token input ceiling; 2,400 output per exchange, 700 per call, 4 calls per turn; reservation rules (US$0.30 turn, US$0.15625 nested fact-check); approved prices (valid through 30 Jan 2027); ×1.25 uplift; programme US$25.00 and month US$35 ceilings; Chat US$5.00, Talk US$10.00, session US$10.00. The temporary 25,000-character synthesis allowance is approved **in principle only**, subject to fresh readings and explicit live-test authority.

---

## 5. Work packages and estimates

| Package | Scope | Hours |
|---|---|---|
| WP-A | Measurement integrity: clock domains, utterance-specific speech end, honest nulls with reasons, follow-up and combined-delivery attribution, browser barge measure, content-free endpointing / detector / gate instrumentation, terminal heard ordering | 5–8 |
| WP-B | B1 gate, B2 recovery, match switching, notices, paused idle limit, typed-message refusal | 14–22 |
| WP-C | Wording and card (4–7); verbal confirmation (8–12) | 12–19 |
| WP-D | Personality and communication | 7–11 |
| WP-E | Dynamic keyterms, orb and caption accuracy, microphone-test preparation | 8–13 |
| Stage D remainder | Voice research, background announcements, reconnect, frequency review | 10–16 |
| WP-F | Integrated regression, CI, live support, closure | 8–12 |
| Contingency | | 5–8 |
| **CP9.8 total** | | **69–109** (optional +1 h) |

CP9.9 30–48 h (alternatives 8–12 h); CP9.10 20–32 h; Phase 9 about 119–190 h. Paid live sessions (each needs separate approval): targeted Talk check US$1.5–2.0; microphone test US$0.15; verbal confirmation and research by voice US$0.6–1.6; final rehearsal US$3–4; optional personality set US$0.70; total US$5.3–8.5.

**Sequence:** WP-A → WP-B → WP-C wording and card → WP-D → WP-E → verbal confirmation and Stage D → WP-F → targeted live check → microphone test → final rehearsal (preferably after Cartesia's 3 Jan reset).

### 5.1 Acceptance baselines (from this session)

| Measure | Baseline | Target |
|---|---|---|
| Initial questions with additions before audio | 9 of 17 (53%) | ≤ 15% in the next live check |
| Cumulative-transcript extra turns | ≥ 3 | 0 |
| Clean commit delay | median 0.74 s | no regression |
| Orb changes during one utterance | 8 | ≤ 2 |

Residual cases: one audible answer per question; supersessions within the cap. All existing financial, persistence and supersession tests must still pass.

---

## 6. Staged authority (owner, 18 Dec 2026)

- **Authorised:** this documentation-only commit; WP-A implementation locally with offline validation (no paid calls).
- **Not authorised:** committing WP-A before review; WP-B or later; paid testing; provider, financial, synthesis-allowance, model or reasoning changes; push; CI; merge; deploy; Gate L1 acceptance; CP9.8 closure.
- WP-B starts only after the owner reviews and accepts WP-A.
