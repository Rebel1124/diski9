# CP9.8 Gate L1 run 3: independent review response, R1–R5 plan and revised evaluation budget

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review (ChatGPT) and owner decision
- **Responds to:** "CP9.8 — Gate L1 Run 3 Independent Review, R1–R5 Refinement and Revised Evaluation Budget"
- **Builds on:** `cp98_gate_l1_run3_diagnostic.md` (commit `713048e`), corrected where section 1 says so
- **Status:** **Gate L1 and CP9.8 remain OPEN and NOT ACCEPTED.** This is a diagnostic, planning and financial-planning document. Nothing has been implemented.

**Labels:**
- **[C]** confirmed (code, ledger or log evidence);
- **[P]** probable;
- **[U]** unverified.

**Not done in this review:**
- no code, prompt, configuration, financial-limit, dependency or migration change;
- no paid call, live session or CI;
- no provider-setting change;
- nothing pushed.

---

## Contents

0. Summary
1. Timeline reconciliation and updated diagnostic findings
2. Revised R1–R5 plan
3. Confirmed defects, probable causes and remaining uncertainties
4. Technical decisions for owner approval
5. Offline and live acceptance criteria
6. Effort estimates
7. Revised financial configuration and enforcement plan
8. Evaluation cost estimates
9. Provider-side owner actions
10. Implementation checkpoints and review boundaries
11. Evidence still needed from the owner

---

## 0. Summary

**1. F1 is larger and more specific than first reported.** I reconciled the full run 3 worker log against the engine code. Results:
- **19 of the 51 admitted turns were queued** behind a turn that was still being processed. Each began within 0.25 s of the previous turn ending. Two more began within 0.6 s.
- Each queued utterance superseded the answer being prepared. **The timeline (§1.4a) confirms that 16 of the 37 "completed" answers were never audible; 1 more is uncertain, and 20 were heard.** The 21 audible onsets are those 20 answers plus the spoken failure notice.
- **9 queued utterances were themselves superseded while waiting.**
  - In 3 of them, the browser shows the owner was speaking at that moment, and that speech became the next answered turn. LiveKit cancelled the pending reply on the new speech, and the earlier question was lost rather than combined.
  - The other 6 were followed by 30–72 s of silence. These are the "stuck thinking" episodes. Their exact trigger is still unrecorded.
- The most likely cause fits the code: LiveKit cancels the pending reply when the owner speaks or makes any sound for 0.5 s (interruption mode `vad`). [P, supported in 3 of 9 cases]

**2. The timeline cannot settle all of this. A third defect, D-TIMELINE, is confirmed [C].**
- The timeline writer accepts only a fixed list of event names. Utterance classifications, match-context changes, refusals, frequency-guard events, turn-detector health and back-channel gate installation are emitted under names outside that list, so they were **silently discarded**.
- The first report wrongly said the timeline would show utterance kinds and context. That claim is now corrected.
- The timeline can still test the leading hypothesis, through interrupt events, Stop presses and audible-onset times. Section 1.4 sets out those tests in advance, and section 11 gives the single guarded transfer command.

**3. The R1–R5 direction holds, with these refinements from the review:**
- Playback is bound via the public `speech_created` event, with a version-guarded cross-check.
- An **owed-answer** model replaces mechanical merging: an admitted owner question stays owed until it is answered or the owner cancels it.
- Spoken numbers keep context-sensitive precision; there is no unconditional rounding.
- The covered-concepts note is deferred.
- Cross-match recall works across **all** fixtures discussed in the week, through an index, prefetch when a team is named, and a read-only recall tool.
- Offline tests run against the **real pinned LiveKit `AgentSession`**.

**4. New latency evidence from the code [C]:**
- Ordinary answers come from the first model call. That call's text is released for speech only **after the entire call completes**; only the fourth, reply-only call streams.
- Prompt caching covers only about 3.1k of about 7.7k input tokens.
- Both are measurable offline and are candidates for improvement without changing the model.

**5. Finance:**
- The revised programme ceiling of US$16.50 (US$10.784278 left) and the monthly ceiling of US$30 (US$14.400258 left; US$24 review point) can be implemented in **three constants**, with enforcement unchanged.
- Under conservative assumptions, a **20–25-minute representative session does not fit** the unchanged US$3 session maximum or the 20,000-character synthesis bound. The likely cause is that, once fixed, Lucy will speak every answer.
- That needs an owner decision before such a session, not now.

**6. Estimates:**

| Scope | Hours |
|---|---|
| Before the next live evaluation | 43–64 |
| CP9.8 remaining | 82–130 |
| Phase 9 remaining | 128–206 |

---

## 1. Timeline reconciliation and updated diagnostic findings

### 1.1 Evidence used

| Source | What it contains | Status |
|---|---|---|
| Worker log for run 3 | Pasted by the owner in the run 3 message. One line per turn: completion time, status, model calls, tools, tokens, and `ms` from reservation to result. | Analysed in full here |
| Engine, controller and worker code at `63e72f1` (= `15aee2c`) | When a turn is reserved, superseded and released for speech | Analysed |
| Pinned LiveKit Agents 1.9.1 source | Speech-handle creation, scheduling, interruption, user-turn completion | Analysed |
| Timeline `session-20261216T125328Z-timeline.jsonl` | Content-free events | **Received (owner, 16 Dec 2026).** 134 lines, checked content-free on the Mac with the repository's own rules. Analysed in §1.4a; not committed to the repository. |
| Session record JSON | Ledger reconciliation | Already reflected (owner's reconcile output) |
| Saved conversation text | Private content | **Not requested and not used** |

**Is the timeline content-free?**
- **By construction:** an event's name must be in a fixed list. Every other field must be a number, a boolean, null or a short code (lower-case letters, digits and `_ . : -`, at most 48 characters). Anything else is dropped before writing.
- **On the owner's Mac:** the transfer command in section 11 re-checks every line against the same rules, using the repository's own `clean()` function. It refuses, and copies nothing, if any line fails.

### 1.2 What the timeline does and does not contain: D-TIMELINE [C]

The writer (`voice_timeline.Timeline.event`) discards any event whose name is not in `EVENTS`.

**Recorded:**
- `worker`, `talk`, `claim`, `mute`;
- `stop_speaking` (the Stop button), `interrupt` (owner speech starting while Lucy is speaking or thinking);
- `turn` (playback; none in run 3, because of D-PLAYBACK);
- `turn_result` (status, reason, tool count, notice code);
- `renewal`;
- voice reservations and settlements;
- `browser` (end-of-speech → audible, barge-in → silence).

**Emitted but silently discarded** (names not in `EVENTS`):
- `utterance` (stop, acknowledgement, acknowledgement over speech);
- `context` (match context acknowledgements);
- `refusal`, `guard`;
- `turn_detector`;
- `backchannel_gate` (whether the C3 gate was installed).

**Also never recorded:**
- **No event when an utterance is admitted, or when it is rejected** as a duplicate, an acknowledgement or a stop word. The controller emits nothing for these.
- **No event when LiveKit stops consuming a reply.**

**Consequences:**
- The first report's section 9 claim that the timeline "would confirm … utterance kinds … context" was **wrong**. It is corrected in that report.
- **Whether the C3 back-channel gate was installed in run 3 is unverified [U].** Its install event was discarded.
- The offline tests checked `clean()` and the summary, but not that every emitted name is accepted. The test gap is the same kind as D-PLAYBACK.
- **Demonstrated offline:** writing ten events through the repository's `Timeline`, including one `utterance` event, produced nine lines.

### 1.3 Turn sequence reconstructed from the worker log [C]

**How each turn's timing is derived:**
- The reservation is taken **inside** the room lock, after the lock is acquired (`TextBridge.on_voice` → `engine._locked_turn`).
- `ms` runs from the reservation to the result. So each turn's reservation time is its completion time minus `ms`.
- A turn that started within 0.25 s of the previous turn's completion was waiting for the lock. That means the owner's utterance was admitted while the previous turn was still being processed, before any of its audio.

| Finding | Count | Turns (lookup prefixes) |
|---|---|---|
| Admitted turns | 51 | — |
| **Queued**: started ≤ 0.25 s after the previous turn ended | **19** | 39e85725, 76944fc3, 1f3bf051, e5d76e00, 5167f68d, 2f03dbfd, 95cdaec4, 646fc0d5, 39b4ec38, f5946ec8, 23ab600f, c56c7f31, cabc2eb4, 179a4c95, 45909d68, fff6f41f, 717131fe, a2bf2dab, bfdd9796 |
| Probably queued (0.5–0.6 s) | 2 | 40220210, 9037f34f |
| Superseded before any call (`not_sent`) | 11 | 10 queued, plus bb8a77ce (superseded 6 ms after reservation by 23ab600f, admitted about 60 ms later) |
| Superseded after one call (a tool requested, not run) | 2 | 04da7e3c (11.1 s), 346aa6f1 (2.6 s) |
| **Completed, but superseded by a queued successor during processing** | **15** | 80de662d, c6a42afa, f03c2dc7, 40220210, acaac11e, 18135572, e0e3afa7, 6259a2dd, 491b6990, 557db7cb, cabc2eb4, 77632a46, 78bf322a, 5a02b16d, 3d5f3c5b |
| Completed and possibly spoken | 22 (37 − 15) | Browser audible onsets: n = 21 |
| Provider failure | 1 | f3518d32 at 13:00:51 (`model_failed`, APIError, unrelated to the episodes) |

**Why a superseded answer can still be "completed" [C]:**
- When a queued utterance is admitted, `respond()` supersedes every earlier generation **before** waiting for the lock.
- The running turn's model call is already in flight. A single-call answer therefore completes and is saved with status `completed`.
- `TurnSpeech` releases nothing once `live()` is false, so its text is never released for speech.
- `_maybe_record` then records the **"unspoken" notice** for it. So these answers are not presented to later turns as heard [C, by code].
- Exception: a reply that had started streaming before supersession waits for a playback report that never arrives (D-PLAYBACK), and is recorded as heard.

**Why answers waited for the whole call [C]:**
- Text from a non-final call is not released until the call completes (`model.py`: `reply_delta` only when `final`).
- So the queued utterance always arrived **before any audio** of the answer it superseded.

**The nine unexplained supersessions:**
- **Explained [C]:** 95cdaec4 (superseded by 646fc0d5's admission) and bb8a77ce (superseded by 23ab600f's).
- **Probably explained [P]:** 39b4ec38, probably superseded by 9037f34f's admission 0.54 s later. *(Corrected by the timeline, §1.4a: 9037f34f's speech ended only after 39b4ec38 had been superseded. The owner was speaking at that moment, so LiveKit cancelled the pending reply on the new speech.)*
- **No recorded cause** for the nine below: queued turns superseded while waiting, with no later admission that could have done it.

| Superseded turn | Waited behind | Silence until the next admission |
|---|---|---|
| 76944fc3 | c6a42afa (completed 12:55:17.7) | 44 s |
| 1f3bf051 | 04da7e3c (12:56:57.6) | 58 s |
| e5d76e00 | f03c2dc7 (12:58:47.3) | 51 s |
| 646fc0d5 | 95cdaec4 / 18135572 (13:02:04.3) | 66 s |
| f5946ec8 | 6259a2dd (13:06:24.6) | 5 s |
| c56c7f31 | 491b6990 (13:07:48.2) | 4 s |
| 717131fe | 78bf322a (13:13:10.3) | **72 s** |
| bfdd9796 | 3d5f3c5b (13:15:31.1) | 30 s |
| 39b4ec38 | e0e3afa7 (13:04:10.6) | 0.5 s (probably superseded by 9037f34f) |

**Six episodes match the owner's report** of Lucy appearing stuck, followed by an answer to an earlier question:
- The superseded predecessor's answer had been generated and saved, but not spoken.
- The queued utterance was dropped.
- About 30–72 s of silence followed, with "Thinking…" displayed (D-STATE).
- When the owner spoke again, the history contained the unspoken answer, marked unspoken.

### 1.4 What can have superseded a queued turn

**Ways a turn is superseded in the controller [C]:**
- the admission of a newer utterance;
- a spoken stop phrase ("wait", "hold on"…, exact whole-utterance match);
- LiveKit stopping consumption of the reply (the `finally` in `respond`);
- the end of Talk.

**Not the cause [C]:**
- **A newer admission:** ruled out for the unexplained cases, because no reservation follows in time.
- **End of Talk, renewal, disconnection:** none occurred.
- **The provider failure:** a different time.

**Candidate mechanisms:**

**M-A, orphaned cancellation [P, leading].**
- The queued reply Y is LiveKit's current speech while it waits.
- With interruption mode `vad` and a 0.5 s minimum, **any 0.5 s of the owner's voice** interrupts Y (`_interrupt_by_audio_activity`): an "okay", "mm", a cough, the start of "Lucy?". So does any new end of turn (`interrupt(source="user_turn")`).
- LiveKit closes Y's `llm_node`, and `respond`'s `finally` supersedes Y.
- The new speech then produces **no admitted turn**. Possible routes:
  - C3 swallows an acknowledgement said while Lucy is "preparing an answer" (`ack` + overlap);
  - the transcript is empty;
  - the gate rejects it as a duplicate (same message id, or the same words within 3 s);
  - it never becomes a committed turn.
- **Result:** nothing is owed and nothing is said.
- **Design gap [C]:** LiveKit's cancellation and the controller's decision not to admit are independent. A pre-audio cancellation can therefore drop the owner's question with nothing replacing it.

**M-B, deliberate stop phrase [P, possible].** "Wait" or "hold on" said while Lucy is thinking supersedes by design, and leaves silence. That is correct for a deliberate command, but a tentative "hang on…" mid-thought would have the same effect.

**M-C, Stop button [U].** Only 2 presses in the session.

**Tests the timeline can apply** (set in advance; results to be reported as found):

| Test | Supports | Weakens |
|---|---|---|
| T1: for each of the nine, an `interrupt` event between the predecessor's start and the supersession | M-A in that case (an owner sound interrupted the pending reply) | M-A, if no episode has one. The interrupt hook fires only while LiveKit reports "speaking" or "thinking", so a missing event is weaker evidence than a present one. |
| T2: a `stop_speaking` event in the same window | M-C | — |
| T3: for each of the 15 completed-but-superseded answers, a browser audible onset between its completion and the next admission | That some of it was heard (partial streaming) | The "never spoken" conclusion, if present |
| T4: `turn_result` events: 51 with the statuses above, no refusals | Consistency of timeline and log | — |
| T5: audible onsets against admissions | End-to-audible measured from the right utterance. For queued turns the browser measures from the **last** owner speech end, so queued waits inflate the 8.7 s median. | — |

**What the timeline cannot settle:**
- the kind of utterance that followed (acknowledgement, stop phrase, duplicate);
- whether the C3 gate was installed.

R1 adds the missing events, so any recurrence is fully attributable.

### 1.4a Timeline results (tests T1–T5)

The timeline arrived after the rest of this report was written. It settles §1.3–1.4 and overrides them where they differ.

**T4, consistency [C]:**
- 51 `turn_result` events, in the same order and with the same statuses as the 51 log lines. Each one is 10–60 ms after its log line.
- 5 interrupts, 25 browser measures (21 end-to-audible, 4 barge-in).
- Synthesis settled 10,225 characters in total. Both renewals succeeded. Talk ended normally ("ended").

**T3, were the superseded "completed" answers heard? No.**
- The browser reports one audible onset each time Lucy becomes audible after the owner has spoken.
- None of the 15 answers in §1.3 was followed by an onset before the next answer's own onset. The same holds for c06bd0cb, superseded by 40220210 0.58 s later.
- **16 completed answers were never audible [C].**
- 15d4ace2 is **uncertain**. Its successor was admitted 1.4 s after its release, just as its audio would have started.
- The 21 onsets match **20 heard answers plus the spoken failure notice** (f3518d32), exactly. The 20 heard answers are: 39e85725, 797eabc5, 4b9786df, 7472373c, 5167f68d, 2f03dbfd, 6da1512e, 9037f34f, 14be9667, 23ab600f, a858da47, d9908a5d, 8537d96a, 179a4c95, 45909d68, fff6f41f, 91ceeffa, a2bf2dab, 47669fc2 and 14fe9c29.
- **So 17 of the 37 answers Lucy prepared, 46%, were heard by nobody.**

**T1, interrupt events: inconclusive, and that is itself a finding [C].**
- There is **no `interrupt` event** in any of the 19 queued windows, although each queued turn is, by definition, the owner speaking while an answer was being prepared.
- The interrupt hook fires only while LiveKit reports the agent as "speaking" or "thinking". Lucy's `llm_node` yields nothing until the reply is ready, so LiveKit evidently does not report "thinking" during processing [P].
- **The hook is blind exactly when overlap happens.** R1's `admission` and `delivery_lost` events replace it.

**What the browser speech-end times show [C]:**
- Each end-to-audible measure dates the owner's **last** speech end before Lucy became audible.
- For three of the nine waiting turns that were superseded, the owner was speaking at the moment of supersession, and that speech was then admitted and answered:

| Superseded | At | The owner's speech ended | Then admitted |
|---|---|---|---|
| 39b4ec38 | 13:04:10.78 | 13:04:11.00 | 9037f34f at 13:04:11.34 |
| f5946ec8 | 13:06:24.70 | 13:06:26.26 | bb8a77ce and 23ab600f at 13:06:29.7 |
| c56c7f31 | 13:07:48.29 | 13:07:49.78 | d9908a5d at 13:07:52.10 |

- This **supports M-A** in these cases: LiveKit cancelled the pending reply when the owner started speaking. The new speech **replaced** the waiting question instead of being added to it.
- In the f5946ec8 case, **one** piece of speech produced **two** admitted turns 60 ms apart (bb8a77ce, then 23ab600f) [C, by timing]. The first was superseded by the second. The cause is probably a double commit of a single utterance [P].
- For the six long silences (76944fc3, 1f3bf051, e5d76e00, 646fc0d5, 717131fe, bfdd9796), the speech-end evidence was overwritten by later speech. **Their trigger stays unrecorded**: M-A with the new speech not admitted, or M-B. The R1 design closes both, and the R1 events would record it.

**T2, Stop:**
- The two `stop_speaking` events (13:11:53.7 and 13:11:54.1) are not near any supersession.
- They coincide with the switch to Leeds v Fulham, which calls the same speech stop. **Whether they were Stop presses or the match change can't be told apart [U]**, because no event names its source. That is one more instrumentation gap for R1: a `source` code on `stop_speaking`.

**T5, latency decomposition [C]:**
- From 21 audible onsets, each matched to its turn.
- Excluded from the medians:
  - queued turns, whose wait for the lock is counted separately;
  - 9037f34f, the only reply that streamed: audible 1.97 s **before** its result;
  - 8537d96a, whose onset was a resumption after barge-in;
  - 14be9667, whose synthesis waited for the previous audio.

| Stage | Median | Range | Notes |
|---|---|---|---|
| Owner speech end → turn admitted (endpointing, transcript, commit) | **1.1 s** | 0.95–1.7 s (fresh turns) | Queued turns 3.3–5.4 s (waiting behind the superseded answer) |
| Engine: single call | 3.9 s | 2.3–7.3 s | Engine with tools: 5–10 s |
| **Reply released → audible in the browser** | **1.45 s** | 1.39–1.51 s, very consistent | Synthesis first byte + LiveKit transport (Brazil) + browser playout and detection |
| **Total for a fresh single-call turn** | **about 6.5 s** | — | Overall median 8.70 s includes tool and queued turns |

**What this means:**
- Even with a perfect engine, the two fixed stages around it (about 2.5 s) already exceed the 2 s first-audio target.
- The 1.45 s release-to-audible stage is the most consistent and the least explained. It is the first thing R1's server timings will split: synthesis first byte versus transport versus playout.
- **Streaming the answer saved about 2 s** on the one turn where it applied (9037f34f). That supports option L-1.

**Barge-in → silence:** 0.38, 0.78, 1.36 and 1.40 s; median 1.07 s (n=4).

**Changes to earlier statements:**
- The "15 probably unspoken" becomes **16 confirmed and 1 uncertain**.
- 39b4ec38 is reattributed (above).
- "2 Stop presses" becomes "2 stop events, source unknown (probably the match switch)".

### 1.5 Contributing factors [P]

- **Long processing invites overlap.** The median engine time was 3.9 s for one call and 7.2 s with a tool, plus endpointing (0.5–3.0 s) and synthesis.
- **Turn detection splits a single thought** when the owner pauses for more than 0.5 s and the detector predicts the end of a turn. Much of the "queued" speech is likely the owner's own continuation or a presence check.
- **Interruption mode `vad` with a 0.5 s minimum** treats any sound as an interruption, before anything is recognised.

### 1.6 Does the evidence support the before-audio continuation policy?

**Yes, strongly [C].**
- **41% of admissions (21/51)** arrived while the previous answer was still being prepared.
- In every one of them, the current rule threw the earlier answer away unheard. That was **15 completed answers**.
- In nine cases, the later utterance was then lost as well.

A policy that keeps the owner's question owed until answered, and treats a pre-audio follow-up as additional input rather than a replacement, addresses both losses. The design is in section 2.1.3.

### 1.7 Commit identifiers [C]

- **The authoritative run 3 report commit is `713048e`.** It is local only (parent `15aee2c`) and contains the report and decision row P9-CP98-L1-RUN3.
- **`4b0e4d8` does not exist** in this repository; `git cat-file` reports no such object. It was a mistake in my turn summary only, and appears in no file or commit.

### 1.8 Corrections to the first run 3 report

The corrections are made in place in `cp98_gate_l1_run3_diagnostic.md`, under a "Corrections" note.

| Location | Was | Now |
|---|---|---|
| §2.1 consequence 3 | "Heard-versus-generated records were not written for interrupted replies" | Correct for replies **interrupted during playback**. Replies superseded before any release **are** recorded as unspoken; the gap is replies that started streaming. |
| §3 F1, steps 3–4 | Y is superseded "by the transport cancelling Y's reply when it commits another user turn, or a stop" | Y was superseded **while queued**. Admission of a newer turn is ruled out for 9 cases. Leading hypothesis M-A (orphaned cancellation); M-B possible. Fifteen completed answers were superseded unheard, not "X" alone. |
| §5, F5 | Deterministic spoken rounding | Withdrawn by the review: context-sensitive precision instead (section 2.2.2) |
| §9, item 1 | The timeline would show utterance kinds and context | It cannot: D-TIMELINE |
| Programme note (§1, §5) | "No increase is proposed" | Superseded: the owner has since approved the funding increase in principle (section 7) |

---

## 2. Revised R1–R5 plan

**Shared design principles:**
- **The controller, not LiveKit, owns the owner's questions.** LiveKit's speech handles are delivery vehicles; a cancelled handle never by itself cancels an owner question.
- **Deterministic, closed-list rules only.** There is no extra paid classification call; ambiguous cases fall back to the safe default stated for each rule.
- **Every financial safeguard is unchanged:**
  - admission and reservation happen inside the lock, one turn in flight per room;
  - a check for supersession before every dispatch and tool;
  - the frequency guard counts admitted reservations.

### 2.1 R1: playback, lifecycle and overlapping speech

#### 2.1.1 Playback binding

**Public mechanism first [C, from the 1.9.1 source]:**
- For every reply, LiveKit creates the handle in `_generate_reply`.
- It emits **`speech_created`** (public, carrying the handle, `user_initiated=True`, `source="generate_reply"`) synchronously.
- Only then does it start the task that runs `llm_node`.

**Is the public event sufficient alone? Not quite.**
- It carries the handle but nothing linking it to a particular `llm_node` invocation.
- Pairing by order breaks if a handle is interrupted before its task reaches `llm_node`. That is exactly the overlap case: LiveKit cancels and awaits the task, so `llm_node` never runs for that handle.

**Proposed design (decision R1-D1):**
1. Subscribe to `speech_created`. Keep a short queue of handles that are not yet bound, are not done and are user-initiated.
2. When `llm_node` starts, bind to the oldest such handle. Discard any that are already done or interrupted; they never reached `llm_node`.
3. **Version-guarded cross-check:** under the pinned `livekit-agents==1.9.1` only, compare the bound handle with the one LiveKit sets for the reply task (`_SpeechHandleContextVar`, private).
   - They should always agree.
   - If they disagree, or the version differs, the binding is marked **unknown** and never guessed:
     - captions are released by the fallback;
     - "heard" is recorded as unknown, which history treats as **not heard**;
     - a `binding_mismatch` timeline event is written.
4. Remove the faulty `session.current_speech` read.

**Why this order:** the public event drives the binding. The private variable is only a safety check, pinned to one version, and its failure fails safe.

Alternative R1-D1b, if the reviewer prefers it: use the private context variable alone (simpler, one line), with the same version guard and fail-safe behaviour.

**What the binding delivers** (playback start, completion or interruption, with characters played): heard-versus-generated records, caption release, server timings (first audio, playout end, interruption), and terminal states.

**Defensive rules:**
- A playback event for a handle not bound to the current turn is ignored, never attributed.
- A match change, renewal or shutdown closes open bindings with an explicit outcome (`cut_by_match_change`, `ended`).

#### 2.1.2 Turn lifecycle and states (D-STATE)

The controller publishes one content-free state at a time. The page, the orb and the timeline use the same feed, which is reusable for CP9.9.

| State | Entered when | Left when | Page text |
|---|---|---|---|
| `listening` | Talk on, unmuted, nothing owed | The owner starts speaking (VAD) | "Listening" |
| `hearing` | The owner is speaking (the VAD `user_state` event) | End of turn | "Hearing you…" |
| `thinking` | An owed question's model call is running | A tool starts, the reply is released, or a terminal state | "Thinking…" |
| `checking` | A tool is running (`TurnSpeech.tool_started`, already present but unpublished) | The tool finishes | "Checking the numbers…" |
| `preparing_voice` | Reply text released; synthesis not yet audible | First audio frame (bound handle) | "About to answer…" |
| `speaking` | First audio of the bound handle | Playout end or interruption | "Speaking" |
| `interrupted` | Playback cut by the owner | About 1 s later → `listening` or `hearing` | "Stopped. Go ahead." |
| `superseded` | An owed question is replaced by the owner's change of intention | Immediately → the next state | (none) |
| `refused` | Guard, daily allowance, budget or context refusal | Once the notice is shown or spoken → `listening` | The refusal text |
| `failed` | Provider failure, timeout or engine error | Once the notice is shown or spoken → `listening` | "That didn't go through. Say it again?" |
| `muted` | Microphone muted | Unmute | "Muted" |
| `disconnected` | Room or worker gone, or claim lost | Reconnection or End | "Connection lost" |

**Invariants (tested):**
- Every admitted question reaches exactly one terminal outcome: `answered_spoken`, `answered_unspoken`, `superseded_by_owner`, `refused` or `failed`.
- A terminal outcome always publishes `listening`, `muted` or `disconnected`. No path leaves `thinking` displayed.

**"Still working":**
- Shown after **8 s** in `thinking` or `checking`, but only while the engine task is genuinely running (its future is not done).
- **At 45 s, a page notice** ("This is taking longer than usual") in case the model call has stalled.
- The engine's existing timeouts still produce `failed`. There is no separate client-side timeout that could disagree with the server.

#### 2.1.3 Owed answers and before-audio overlap (replaces "mechanical merge")

The controller keeps **one owed question**: the owner's latest unanswered request. Optionally it carries **additions** that arrived before any of Lucy's audio.

**Utterances arriving while an answer is owed and nothing of it has been heard yet** are classified deterministically, with no model call:

| Class (closed lists; whole-utterance or leading-phrase match) | Example | Action | Paid calls |
|---|---|---|---|
| 1. **Continuation or addition** (default for anything not below) | "Especially given their away form." | Becomes an addition. The running call is not superseded mid-flight. Its result is **held, not spoken**, and one follow-up turn answers "question + addition" together. | +1 call (the current behaviour already spends it; now the answer is not lost) |
| 2. **Change of intention** (leading phrases: "actually", "forget that", "never mind", "scrap that", "instead", "let's talk about", "change of subject") | "Actually, forget that. Let's discuss my portfolio." | The owed question is superseded by the owner (saved as superseded, not answered). The new utterance becomes the owed question. | Unchanged |
| 3. **Stop** (existing exact list: "stop", "wait", "hold on"…) | "Wait." | Nothing is spoken. The owed question is **kept but paused**. If the owner says nothing substantive within 20 s, Lucy asks once: "Shall I go on?". Saying "go on" or an acknowledgement delivers it. Anything else follows the rules above. | 0 |
| 4. **Presence check** (closed list: "are you there", "are you still there", "hello", "Lucy?", "you there", "can you hear me") | "Lucy, are you still there?" | A fixed short spoken acknowledgement through the normal synthesis gate ("I'm here, Desi, just finishing that"). The owed answer continues and is **delivered when ready**. No regeneration. | 0 |
| 5. **Acknowledgement** (existing closed list: "yeah", "okay", "mm"…) | "Okay." | Ignored for turn purposes. The owed answer continues. | 0 |
| 6. **Multiple follow-ups** | Three additions in a row | Additions are coalesced into **one** follow-up turn: at most 3 additions or 600 characters. Further additions while that turn runs are queued once more, bounded to 1 pending turn. | At most 1 extra |
| 7. **Match switch during processing** | The owner selects Leeds v Fulham | Existing rule: the running analysis completes and is saved to its own match, unspoken, with a screen note ("Saved to Brentford v Newcastle"). Owed questions and additions for the old match are **not** carried into the new match. | Unchanged |

**Rules that make this safe:**
- **Holding instead of superseding.**
  - Today an admission supersedes the running turn at once, so a single-call answer completes unheard.
  - Now a class-1 addition marks the owed question "to be re-answered". The running call finishes and is **saved as a draft** ("superseded by addition"). It is not spoken and history does not treat it as heard.
  - A queued follow-up turn starts as soon as the lock frees. Its input names both utterances, in order and fenced, as owner words.
  - Cost is as today. The gain is that one answer covers everything said.
- **Delivering when it remains relevant (classes 4 and 5).**
  - The completed answer is released for speech as normal, because nothing changed the question.
  - This is the "avoid unnecessary cancellation and regeneration" case.
- **LiveKit cancellations never drop an owed question (fixes M-A).**
  - When LiveKit stops consuming a reply before any audio, the controller marks the delivery vehicle lost, **not** the question.
  - The owed answer is delivered through the next reply LiveKit starts. If no reply starts within 2 s of the owner finishing speaking (an acknowledgement swallowed, an empty transcript), it is delivered via the public `session.generate_reply()`. That passes through the same `llm_node`, the same synthesis gate and the same frequency guard, and is never a new paid model call.
- **No duplicate paid dispatch.** Reservation stays inside the lock. A coalesced follow-up is one reservation, and the supersession check remains before every dispatch.
- **No revival of cancelled actions.**
  - Class-2 and Stop decisions are final for that question.
  - B2 click-only confirmation is unchanged.
  - A held draft is never spoken after a change of intention.
- **Ambiguity falls back to class 1.** Nothing the owner said is discarded; at worst one answer covers two utterances.
- **Bounds:**
  - an owed question expires 90 s after admission without delivery (`failed`, with "I lost track of that one, say it again?");
  - at most 1 pending follow-up;
  - additions capped at 3 and 600 characters.
- **After audio has started, behaviour is unchanged.** The existing barge-in policy applies: an acknowledgement passes over, a stop silences, anything else takes the turn.

**Changing `respond`'s `finally`:**
- Today it supersedes everything up to the current generation whenever LiveKit stops consuming a reply that is still running.
- It becomes: mark this turn's **delivery** lost. Supersede the question only if audio had started **and** the owner's new speech is admitted as a turn (barge-in).

#### 2.1.4 Instrumentation (fixes D-TIMELINE)

- Every name the code emits is added to `EVENTS`. A test asserts that each emitted name is accepted, through a static scan and at runtime.
- **New content-free events:**
  - `stop_speaking` gains a `source` (button or match change);
  - `admission` (turn number, class: admitted, addition, change, stop, presence, ack, duplicate, empty, context);
  - `delivery_lost` (turn, `before_audio` or `after_audio`);
  - `owed` (turn, outcome);
  - `binding` (turn, ok, unknown or mismatch);
  - `state` (code).
- Turn numbers make every row of the timeline attributable.
- `backchannel_gate` and `turn_detector` are now actually recorded.

### 2.2 R2: personality and conversational communication

#### 2.2.1 Prompt layering (no new architecture)

1. **Lucy Personality v1.0**: the approved spec's Identity, Character, Humour and banter, Collaborative judgement, Address and Integrity sections. It is edited only for length, from about 9.5k to about 5–6k characters.
   - The text lives in `src/diski9/lucy/personas/lucy_v1.md`, shared code with no owner data.
   - It replaces `PERSONA_V2` for Lucy in both modes and is placed **first**.
   - The spec already contains the "initiates banter" and "no sycophancy, no repetitive endearments" rules. The edit keeps both.
2. **Private owner profile** (decision R2-D1):
   - **Contents:** preferred name ("Desi"), accepted forms of address, and a few owner-approved preferences.
   - **Source:** a trusted local JSON file outside the repository, `~/Diski9-Phase9-eval/owner_profile.json`. It is created by a launcher subcommand (`profile set --name Desi`) and validated against a strict schema: short strings, an allowed-endearments list, nothing executable.
   - **Read path:** only the launcher reads it. It passes the content to the app runtime as a single environment value, alongside the other trusted settings.
   - **Never** in shared code, tests (which use a fictitious profile) or the repository.
   - Moves to an owner-scoped database row in CP9.10.
   - **Jenkins** later receives his own persona file and **no** owner profile.
   - **Logs:** the profile is never logged. Prompt diagnostics log section names and sizes only. It is excluded from the C6 reconcile, evaluation records and timeline.
   - **Caching:** it sits inside the static prefix, so it is cached like the rest. There is no new retention: OpenAI `store=False` is unchanged.
3. **Mode layer**: Chat (written; Markdown light, no tables) or Talk (voice).
   - **Talk addendum:**
     - speak as in conversation, not as a report;
     - answer the actual question first, at the size it was asked;
     - no lists or headings;
     - every material number with its referent;
     - no re-defining concepts already covered in this conversation;
     - when interrupted, pick up from the "interrupted here" mark;
     - after a presence check, carry on naturally.
   - "This is the text workspace" leaves the shared persona and appears only in the Chat layer.
4. **Discussion guidance and workspace rules**: unchanged in substance. The one-match rule is reworded for R3. "Accuracy takes precedence over personality" is kept and stated in layer 1 too.
5. **The context block**: match context, the earlier-discussions index and excerpts (R3), and the conversation window.

#### 2.2.2 Spoken numbers: context-sensitive precision (replaces deterministic rounding)

- **No unconditional rounding in the shaper.** The reviewer's example applies: 54.7% and 55.2% must not both become "55".
- **The shaper's job is limited to pronunciation**, never to changing values. "54.7%" becomes "54.7 percent", spoken "fifty-four point seven percent"; "1.85" stays "one point eight five". So spoken and displayed text **carry the same values** and are semantically identical.
- **Precision is chosen in the reply wording**, through Talk-addendum rules with examples:

| Situation | How to say it |
|---|---|
| General discussion | Whole percentages ("about 55%"), when no nearby value differs by less than 2 points |
| Small differences, EV, edges, goal adjustments, close rankings, or the owner asking for exact figures | One decimal, or the exact value |
| Every number | Its referent ("Brentford 54.7, the draw 23.8, Newcastle 21.6"), never a bare sequence |

- **Deterministic safety net (code, zero cost):** a speech-time check finds three or more consecutive bare numbers in a reply.
  - It does not rewrite text, which could change meaning.
  - It emits a content-free `unlabelled_numbers` timeline event and fails an offline lint over representative replies.
  - Whether to also re-insert labels mechanically is left to evaluation evidence.

#### 2.2.3 Repetition and history

**History window (decision R2-D2):** Talk 24 messages (12 exchanges) / 16,000 characters; Chat unchanged at 12 / 12,000.
- **Representativeness:** run 3 averaged about 2.3 admissions a minute. 12 exchanges is about 5–8 minutes of quick back-and-forth inside one match. Longer and multi-match continuity comes from R3, not from a larger window.
- **Token bound:** a worst-case offline assembly test is part of the acceptance. Estimated per call:

| Component | Tokens |
|---|---|
| Persona, rules and mode layer | about 7.5k |
| Tools | about 2k |
| Context, index and excerpts | about 3k |
| History | about 4k |
| Total first call | about 17k |

  - After three tool results of about 3k tokens each, the fourth call is about 28k.
  - The four calls cumulatively come to about 90k, against the **unchanged 108,000** reservation.
  - The engine's per-call room check still applies, and the test asserts the worst case fits.

**Covered-concepts note (decision R2-D3): deferred, not built now.**
- With the persona and Talk addendum in place, a 12-exchange window and accurate heard and unspoken records, the model can see what was actually said.
- A note derived from tool calls could falsely assert that something was explained or heard, which the review rules out.
- It is reconsidered only if evaluation shows repetition persists. Even then it would cover only replies recorded as heard.

**Answer sizing:** the Talk addendum distinguishes five request types: a factual question, a follow-up, a clarification, analysis, and an explanation. It answers direct questions directly, keeps detailed analysis available on request, and avoids report-style conclusions.

#### 2.2.4 Tool clarity (zero-cost latency item)

`selection_value` currently takes free-text `market` and `outcome` that must be "both or neither".
- **Proposal:** enumerate the valid market and outcome codes in the schema, and return error messages that list the valid values.
- **Expected effect:** removes wasted calls like run 3's 17.9 s four-call turn.

### 2.3 R3: cross-match continuity

**Three layers, kept distinct:**
1. **Active match:** the only authority for current numbers and tool execution. Unchanged.
2. **Session and research-week memory:** what was discussed, argued and agreed about **any** fixture discussed this research week, from saved records already loaded (`load_week`).
3. **Cross-week recall:** not now (section 2.3.3).

#### 2.3.1 Mechanism

Deterministic and bounded. There is no vector store, no external service and no summarisation call.

| Part | What it is | Bound |
|---|---|---|
| **a. Earlier-discussions index** (every turn) | One line per other fixture discussed this week: label, when last discussed, number of exchanges, and whether it holds owner disagreements or a settled reassessment (from existing records) | At most 9 lines, about 800 characters |
| **b. Prefetch by mention** (deterministic) | When the owner's utterance names a team or fixture other than the active one (whole-word match on the round's team names and short names), that fixture's excerpt is attached: the most recent exchanges, heard text only | 2,500 characters per fixture, at most 2 |
| **c. Read-only tool `earlier_discussion(fixture_id)`** | For model-initiated comparisons and ambiguous references ("the Magpies game", "that first match") | Bounded excerpt; counted as a tool like any other |

- **The tool costs a model round, about 3–4 s, only when used.** Prefetch covers the common case at no cost.
- **Ambiguous references:** if a mention matches more than one fixture, nothing is prefetched. The index shows the candidates, and Lucy asks which match ("Brentford v Newcastle on Saturday?").

**Excerpt format:** fenced and labelled.
```
EARLIER DISCUSSION — Brentford v Newcastle (13:05 today) — conversation record, not current analysis. Numbers here are as stated then; current values come only from tools for the active match.
```

**Excerpt rules:**
- Owner turns and Lucy's **heard** text only. Interrupted replies are cut at the heard point and marked. Unspoken drafts are excluded.
- Content inside the fence is labelled conversation data; the rules say it is never an instruction.
- **Freshness:** if the fixture's edition has changed since, the block says so.

**Rule rewording:**
- "One match at a time" becomes "analyse the active match. You may recall and compare earlier discussions, attributing any number to its match and the time it was said. Never use an earlier match's numbers as current evidence for this one."
- Ownership, research-week boundaries and retention are unchanged.

#### 2.3.2 A representative nine-selection episode

Assume nine fixtures discussed over 40–60 minutes. The context grows by at most about 800 + 5,000 characters, roughly 1.5k tokens.

**Example:** returning to Newcastle after six other matches.
- "Newcastle" is mentioned, so the excerpt is prefetched. Lucy can say "Earlier you were backing Brentford at home and I thought you were too generous". She can quote the 54.7 she gave then, labelled as then.
- She then calls `team_ratings` for current values if the owner switches back to that match.

#### 2.3.3 Future cross-week recall (design note only)

**Option:** owner-approved per-match **takeaways** (for example "Desi: Brentford home edge; Lucy: sceptical, xG trend"):
- kept beyond the research week;
- never raw transcripts;
- editable and deletable by the owner;
- excluded from Jenkins.

**Requirements:** a retention and privacy decision, plus a CP9.10 storage and RLS design. No retention change now.

### 2.4 R4: unified conversation and dynamic orb

**Unified panel:**
- Live bubbles go inside the conversation panel, styled exactly as Chat (`lucy-msg owner` / `lucy-msg lucy`), in a separate non-React container directly under the transcript.
- The owner's provisional words appear dimmed. Lucy's bubble grows **in step with playback**, driven by the bound handle's transcription events.
- When the saved exchange arrives, the transcript re-renders and that exchange's live bubbles are removed, matched by **turn number**. There are no duplicates and no reordering.
- An interrupted reply keeps only the heard text, then the saved "interrupted here" record. An unspoken draft is shown as such ("not spoken"), collapsed.
- **Removed:** the separate caption box.
- **Kept:**
  - Start Talk, Mute, Stop and End Talk, in a compact bar;
  - every caption safeguard: page memory only, own room and identities only, cleared on End, nothing stored.

**Orb:**
- CSS classes come from the R1 state feed:

| State | Animation |
|---|---|
| idle | still |
| listening | breathing |
| hearing | ripple, scaled by microphone level |
| thinking | slow rotation |
| checking | rotation with a distinct tint |
| preparing_voice | soft glow |
| speaking | pulse driven by Lucy's audio level, from the existing in-page energy meter (no audio leaves the page) |
| muted | grey with a slash |
| interrupted | brief contraction |
| failed | amber, still |
| disconnected | grey |

- **Never animated after a terminal state.**
- **`prefers-reduced-motion`:** colour and text only.
- **Accessibility:** text state as an `aria-live="polite"` label.
- The state-feed module and orb component are plain JS and CSS modules with no Talk dependencies, **reusable by CP9.9**. The presenter view itself is not built.

### 2.5 R5: stronger offline verification

**A real-SDK harness, the key change.**
- Tests run the **pinned `livekit.agents.AgentSession`** with in-process stand-ins:
  - a scripted STT emitting interim and final transcripts;
  - a fake `AudioOutput` that "plays" frames at real-time pace and emits `playback_started` and `playback_finished` (both public SDK interfaces);
  - a TTS stand-in;
  - the inert `EngineLLM`;
  - our real `LucyVoiceAgent.llm_node`, controller and engine with fake providers.
- No room or network. `livekit.agents.testing.fake_job_context` exists in 1.9.1 for worker-less runs.
- **Feasibility:** indicated by the source review, **not yet demonstrated**. The first checkpoint starts with a 2–3 h spike. If parts of the pipeline can't be driven offline, a stand-in is written that reproduces the **measured** event ordering of the real SDK (recorded from the harness where it works), and the tests assert that ordering.

**Regression scenarios, from run 3 itself:**
- the X → Y(queued) → silence sequence;
- an acknowledgement over a pending reply;
- a presence check;
- a change of intention;
- three follow-ups;
- a match switch mid-answer;
- Stop then "go on";
- a provider failure;
- renewal;
- disconnection.

**Mutation checks:** reintroduce each confirmed defect and confirm a test fails:
- the `current_speech` read;
- the `finally` supersession;
- the missing `EVENTS` names;
- no terminal state;
- unconditional rounding;
- dropping the owner-profile isolation.

**Kept, unchanged:** the full existing suites (Lucy, CP9.x, research, collaborative judgement, finance; the PostgreSQL backend).

**Not claimed from offline tests:** personality quality, real latency, recognition accuracy, how natural it feels.

### 2.6 Latency investigation: findings and recommendations

**Current measures** (unchanged targets):
- first audio about 2 s, interruption 0.5 s;
- run 3: median end → audible 8.70 s, p90 13.60 s, max 16.24 s; engine median 3.9 s (single call), 7.2 s (one tool); barge-in → silence 1.07 s.

**What the code shows [C]:**
1. **Speech waits for the whole first call.**
   - Ordinary answers come from call 1, whose text is released only once the call completes. Only reply-only call 4 streams.
   - With 11–150 output tokens, that adds the full generation time before synthesis can start, about 0.3–1.5 s [estimate].
   - **Option L-1:** stream call-1 text into speech once its first output item is a message (not a function call), sentence by sentence.
     - **Risk:** a model that writes a preamble and then requests a tool would have spoken the preamble. It would then be heard as a natural "let me check".
     - Validation that needs the full reply (the reply validator) would apply per sentence or not at all.
     - **Decision L-D1**; measure first.
2. **Prompt caching covers only about 3.1k of about 7.7k input tokens** (every turn: `openai_cached_input` 3,086–3,367). The static instructions alone are about 5k tokens, so the cached prefix appears to break early.
   - **Investigate offline:** the order of tools, instructions and context, and dynamic text inside tool descriptions (for example `my_your_view` embeds the match label).
   - A stable prefix lowers cost, and probably time to first token modestly [P].
3. **Tool output size.**

| Tool | Characters |
|---|---|
| `team_ratings` | 9,855–9,992 |
| `portfolio_snapshot` | 10,329 |
| `research_findings` | 7,117 |

   - **Option L-2:** a Talk-only compact projection (about 3–4k characters) listing the fields voice answers use, verified by a test that every field the guidance cites is present.
   - Expected gain: a few hundred ms on tool turns [estimate]; also cost.
4. **The `selection_value` arguments**: section 2.2.4. Zero cost.
5. **Queued waits inflate the measured latency.** For a queued utterance the browser measures from the owner's **last** speech end. R1's owed-answer model removes the lost answers that produced the worst cases.
6. **Endpointing** (0.5–3.0 s, detector-driven) and the **LiveKit region** (Brazil) cannot be separated until the R1 server timings exist. The next session should measure: speech end → turn commit → engine start → reply release → first audio → audible.
7. **Reasoning effort:** "low" today (accepted configuration).
   - Whether the configured model offers a lower setting must be checked in the provider's documentation (free; not done here).
   - A **trusted mode-specific setting** (Talk ordinary turns lower; analytical turns, or calls after a tool result, "low") is technically simple.
   - **Decision L-D2:** quality versus speed, with evidence from the text preview before any change. **Not changed now.**
8. **Earlier acknowledgements** (no model call):
   - a fixed natural acknowledgement after about 2.5 s only when a tool round starts. Today Power and Tempo is excluded;
   - in R1, presence-check replies.
   - Never used to mask substantive latency. The four measures below are reported separately.

**Measures reported separately from now on:**
1. time to first acknowledgement;
2. time to first substantive spoken answer;
3. total answer completion;
4. interruption to silence.

**Barge-in at 1.07 s versus the 0.5 s target:**
- It includes VAD's 0.5 s minimum interruption duration and the browser probe's 300 ms smoothing.
- A Stage C tuning item, needing server measures first.

---

## 3. Confirmed defects, probable causes and remaining uncertainties

| Item | Status | Evidence |
|---|---|---|
| D-PLAYBACK: the watcher is bound to the wrong or no handle | **[C]** | 0 `turn` events; code and SDK ordering |
| D-STATE: silent turns leave "Thinking…" | **[C]** | Code |
| **D-TIMELINE: 6 event names discarded** | **[C], new** | `EVENTS` versus the emit sites |
| **Queued utterances supersede completed answers unheard** (16 of 37, plus 1 uncertain) | **[C]** | Log timing + code + timeline T3 (no audible onset) |
| 9 queued turns superseded while waiting; 6 long silences | **[C]** that it happened. M-A **supported** in 3 cases (owner speaking at that moment). The 6 silences' trigger is **[P]** M-A, else M-B. | Log, code, browser speech-end times (§1.4a) |
| The interrupt hook is blind during processing | **[C]** no events in 19 overlap windows; reason **[P]** | Timeline |
| Source of the 2 `stop_speaking` events (button or match switch) | **[U]** | Timeline (no source code) |
| Latency stages: commit about 1.1 s, release → audible about 1.45 s | **[C]** | Timeline + log (§1.4a T5) |
| **Design gap: LiveKit pre-audio cancellation can drop an owner question** | **[C]**, by code | `respond` `finally`; the C3 acknowledgement rule; VAD interruption mode |
| F2: personality v1.0 and owner profile missing; "text workspace" sent to Talk | **[C]** | Code |
| F3: repetition (window, style) | **[P]** | Code; subjective |
| F4: one-match rule | **[C]**, by design | Prompt |
| F5: unlabelled numbers from reply wording | **[P]** | Shaper test; text not reviewed |
| `selection_value` wasted calls | **[C]** that it happened; cause **[P]** (argument schema) | Log |
| Speech waits for the whole first call | **[C]** | `model.py` |
| Caching covers about 40% of input | **[C]** that it happened; cause **[U]** | Log usage |
| Whether the C3 back-channel gate was installed in run 3 | **[U]** | Its event was discarded |
| Region and endpointing share of latency | **[U]** | Needs R1 timings |
| Lucy's exact wording in run 3 | **[U]** | Private text not reviewed |

---

## 4. Technical decisions for owner approval

| ID | Decision | Recommendation |
|---|---|---|
| R1-D1 | Playback binding | Public `speech_created`, with a version-guarded private cross-check that fails safe (alternative: the private variable alone) |
| R1-D2 | Owed-answer model and the before-audio classes (section 2.1.3), including the presence-check acknowledgement wording | Adopt |
| R1-D3 | Bounds | 8 s "still working"; 45 s notice; owed question expires at 90 s; at most 1 pending follow-up; additions at most 3 or 600 characters; 20 s "Shall I go on?" after a stop |
| R2-D1 | Owner profile as a trusted local file read by the launcher (database row in CP9.10) | Adopt |
| R2-D2 | Talk history 24 messages / 16k characters; Chat unchanged | Adopt; confirmed by the worst-case token test |
| R2-D3 | Covered-concepts note | Defer; evidence-based later |
| R2-D4 | Spoken numbers: context-sensitive precision; no rounding in code; an unlabelled-number check | Adopt |
| R2-D5 | Persona v1.0 for Chat too | Adopt (the spec intends one Lucy) |
| R3-D1 | Index, prefetch by mention, and the read-only `earlier_discussion` tool, within the research week | Adopt |
| R4-D1 | Unified panel, caption box removed, orb from the state feed | Adopt |
| L-D1 | Stream call-1 speech early | Decide after the offline measurement |
| L-D2 | Mode-specific reasoning effort | Decide after a documentation check and the text preview; **not changed now** |
| L-D3 | Compact Talk tool projections | Adopt offline; required fields verified |
| F-D1 to F-D3 | Financial configuration (section 7) | Owner confirmation |
| E-D1 | Paid text-only personality preview (section 8) | Authorise separately |

---

## 5. Offline and live acceptance criteria

### 5.1 Offline (Claude Code; reviewed before any paid activity)

1. **Real-SDK harness:**
   - playback events are bound to the correct turn in every scripted scenario, including a handle interrupted before `llm_node`;
   - zero misattributions;
   - unknown bindings fail safe.
2. **Lifecycle:**
   - every admitted question reaches exactly one terminal outcome;
   - no scenario ends with `thinking`, `checking` or `preparing_voice` displayed;
   - "still working" appears only while the engine task is running.
3. **Owed answers:**
   - every overlap class behaves as in section 2.1.3;
   - no owner question is dropped without an explicit outcome;
   - no duplicate reservation;
   - no paid call from an acknowledgement, stop or presence check;
   - a cancelled or changed question is never spoken later;
   - the run 3 sequences replay with no silent loss.
4. **Timeline:**
   - every emitted name is accepted;
   - every event is content-free;
   - each row is attributable to a turn.
5. **Prompt:**
   - layer order is correct for each mode;
   - persona first;
   - Talk addendum in Talk only;
   - "text workspace" absent from Talk;
   - a snapshot of every accuracy and safety rule, unchanged;
   - the owner profile comes from the file, never from code;
   - a test profile isolates tests;
   - the profile never appears in logs, diagnostics or reconcile output;
   - the worst-case four-call token assembly is ≤ 108,000.
6. **Numbers:**
   - the shaper never changes a value;
   - the unlabelled-sequence check flags bare runs;
   - spoken and displayed values are identical.
7. **Cross-match:**
   - recall after 6 intervening fixtures;
   - correct attribution;
   - no earlier numbers in the active match's tool inputs or context as current evidence;
   - heard-only excerpts;
   - week, ownership and freshness boundaries respected;
   - ambiguous mentions prefetch nothing.
8. **Panel and orb (browser tests):**
   - mixed typed and spoken messages; consecutive spoken messages;
   - switch, interruption, Stop, renewal, failure, connection loss and End;
   - no duplicates or reordering;
   - orb class per state; no animation after terminal states; reduced motion; `aria-live`.
9. **Finance:** the existing suites, plus the new ceiling and programme tests (section 7).
10. **Regression:**
    - full suites including PostgreSQL;
    - the mutation checks in section 2.5;
    - `ruff` and format clean.

### 5.2 Live (owner; each paid session separately authorised)

1. **Text-only preview (optional, cheap):** the owner judges whether this is Lucy, with recognisable warmth, banter and disagreement in Chat.
2. **Targeted Talk session (10–15 min):**
   - no silent losses: every owed question has an outcome visible on screen and in the timeline;
   - no stuck "Thinking…";
   - captions in step with speech;
   - all server timings populated;
   - the owner's subjective scores improve on run 3, with no score below 3 for turn-taking, captions or personality.
3. **Representative multi-match session (20–25 min, if funded and capped as in section 8):**
   - recall of an earlier match after several others;
   - YouTube suitability judged by the owner.
4. **Latency:**
   - the four measures reported separately;
   - targets unchanged;
   - any remaining exception decided by the owner with evidence.
5. **Gate L1 acceptance** is the owner's decision on the evidence. Offline tests cannot accept it.

---

## 6. Effort estimates (inclusive, indicative; no elapsed effort is recorded)

| Scope | Hours | Basis |
|---|---|---|
| K1 Diagnostics and real-SDK harness | 5–8 | Includes the 2–3 h feasibility spike |
| K2 R1 lifecycle, binding, owed answers | 10–14 | Up from 6–9: owed-answer model, real-SDK tests |
| K3 R2 personality, profile, mode layers, numbers, window, tool clarity | 8–12 | Up from 6–9 |
| K4 R3 cross-match (index, prefetch, tool) | 6–9 | Up from 4–6: all fixtures, tool |
| K5 R4 panel and orb | 8–12 | Up from 5–8: audio-reactive orb, reusable feed |
| K6 Financial configuration | 2–3 | New |
| K7 R5 consolidated regression, latency offline report (L-1, caching, projections) | 4–6 | Up from 2–3 |
| **Before the next live evaluation (confirmed work)** | **43–64** | Was 23–35 |
| Live evaluations: preview, targeted, representative (prepare, run, analyse) | 6–10 | — |
| Post-evaluation refinement (**contingent** on results) | 8–16 | — |
| Stage C remainder: endpointing, region, interruption tuning, latency decisions | 6–10 | — |
| Stage D: research by voice, dynamic keyterms, verbal confirmation (D4), 90% recognition test | 12–18 | — |
| Stage F: closure, integrated CI, documentation | 7–12 | — |
| **CP9.8 remaining** | **82–130** | Was 45–70 |
| CP9.9 presenter interface (reuses the state feed and orb) | 24–40 | Rev17 baseline 22–36 |
| CP9.10 security and operations (+ owner profile in the database; retention design for takeaways) | 22–36 | Baseline 20–32 |
| **Phase 9 remaining** | **128–206** | Was 90–140 |

**Why the increase:**
- the review's broader scope: owed answers rather than merge, recall across all fixtures, a real-SDK harness, an audio-reactive orb, latency investigation, financial configuration;
- the evidence that F1 is the dominant failure.

The contingent 8–16 h depends on what the evaluations show.

---

## 7. Revised financial configuration and enforcement plan

### 7.1 Recording the approval

**Recorded as approved (owner, 16 Dec 2026), separately from implementation:** decision row **P9-CP98-FUND-30**.
- additional evaluation programme funding of **US$10.00**;
- monthly ceiling **US$30.00**.

**Not authorised:**
- implementing the change;
- any paid session.

### 7.2 Figures (checked against the latest reconciled ledger: the run 3 reconcile and account output)

| Measure | Current | Revised | Check |
|---|---:|---:|---|
| Programme ceiling | 6.50 | **16.50** | 6.50 + 10.00 |
| Programme spent | 5.715722 | unchanged | Ledger (run 3 reconcile) |
| Programme left | 0.784278 | **10.784278** | 16.50 − 5.715722 ✓ |
| Monthly ceiling | 20.00 | **30.00** | — |
| Month to date (December) | 15.599742 | unchanged | Account output; the launcher re-reads it live |
| Month left | 4.400258 | **14.400258** | 30 − 15.599742 ✓ |
| Monthly review point (informational, never a cutoff) | 16.00 | **24.00 proposed** (80%) | 24 − 15.599742 = 8.400258 to the review point |
| Intended session cap / maximum | 2.50 / 3.00 | unchanged | — |

**Before implementation, the owner's next preflight** (free; it reads the authoritative database) must confirm:
- spent 5.715722;
- month to date 15.599742;
- no open reservations.

If anything has changed, the plan uses the database figures.

**From 1 January** the month resets. The programme ceiling continues.

### 7.3 Where the limits live

**Authoritative definitions (code):**

| Location | Today | Change |
|---|---|---|
| `match_research/budget.py` `APPLICATION_CEILING_USD` | US$20 (P9-CEILING-20) | 20 → **30** |
| `match_research/budget.py` `MONTHLY_REVIEW_POINT_USD` | US$16 | 16 → **24** |
| `lucy/live_session.py` `PROGRAMME_MAX_USD` | US$6.50 | 6.50 → **16.50** |

- `HISTORICAL_APPLICATION_CEILING_USD` (10, the C2a and C3 records) stays unchanged.
- `BudgetConfig.monthly_ceiling_usd` default (50) stays unchanged, and can never apply because `require_authorised_ceiling` refuses it.

**Enforcement (unchanged code; follows the constants):**
- `require_authorised_ceiling`: app and runtime start, and `research_service/settings.py`;
- `budget.reserve`: monthly check on every reservation, including open reservations;
- `live_session.session_ceiling` (the launcher passes min(application ceiling, month committed + session cap) as `LUCY_MONTHLY_BUDGET_USD`);
- `programme_check` (preflight: programme and month left, open reservations at full value);
- `review_point_reached` (launcher notice; `lifecycle` budget view).

**Reporting:**
- `reconcile_checks` / `within_programme_max`;
- the C6 verdict lines;
- `account` output;
- the launcher notice text (currently literal "US$16" and "never above US$20" in two `_say` strings, to be derived from the constants).

**Documentation:**
- `live_session.py` module notes (US$20 and US$6.50 mentions);
- `production.py` and `demo.py` docstrings;
- readiness reports and test card (historical, left as written; the new figures go in the new record).

**Tests that assert today's values**, to be updated with the new expectations:
- `test_cp96_finance`, `test_cp96f_finance`, `test_cp96f_launcher`, `test_cp96d_lucy_ui`, `test_cp97_stage4a_launcher`, `test_cp98l1_prep`, `backend/test_backend_cp98_l1_prep`;
- `test_c2a_targeted_corrections` and the challenge fixture stay on the historical US$10, unchanged.

**The owner's own runtime:**
- If the owner's ordinary (non-launcher) app environment sets `LUCY_MONTHLY_BUDGET_USD=20`, it stays at 20 until the owner changes it. That is safe; a lower value is always allowed.
- The launcher computes its own value.

**Unchanged:**
- session caps, US$0.30 per-turn reservation, 108,000 tokens, output and tool limits;
- research, reassessment and fact-check limits; prices; ×1.25;
- unknown-usage and abandonment rules; atomic reservation and settlement; open-reservation counting;
- rolling windows; 108 a day in the launcher only; production and other profiles;
- session isolation; month boundary; no automatic paid retries;
- **no historical record touched.**

### 7.4 New tests (checkpoint K6)

- A ceiling of 30 is accepted; 30.01 is refused.
- The review notice appears at month committed + cap ≥ 24, not at 16.
- `programme_check` with spent 5.715722, open 0 and cap 2.50 → allowed, with left 10.784278.
- A cap above the programme or month left is still refused.
- The month-boundary simulation is unchanged.
- Rows for C2a and C3 stay at the historical ceiling.
- **Ledger untouched:** a fixture database snapshot before and after shows identical rows.

### 7.5 Provider-side consistency

Provider dashboards are **not** assumed to enforce anything.

| Provider | Setting | Assessment |
|---|---|---|
| OpenAI | Project budget US$25 | Its type is **not established here**: a hard cap or a notification threshold. The application's ledger is conservative: it includes ×1.25 and charges unknown usage in full. Even a US$30 ledger month made up entirely of model calls corresponds to at most about US$24 of OpenAI cash. So a hard US$25 cap is a consistent backstop, **provided no other application or key shares that project**. If it is hard and something else shares the project, mid-session `model_failed` errors could appear before the application's limits are reached. **Owner action** (section 9). |
| Deepgram | Prepaid balance | Hard by nature. The balance must cover the planned sessions; recognition is about US$0.25 for a 22-minute session. |
| Cartesia | Pro plan, overages off | Hard when the included credits run out: synthesis fails and Lucy goes silent mid-session (fail-closed, but it would spoil an evaluation). The remaining character credits must cover the plan (section 8: up to about 25–30k characters per long session). |
| LiveKit | Ship plan (fixed fee) | Participant minutes are negligible. The downgrade review before the 1 January renewal is unchanged. |

---

## 8. Evaluation cost estimates (ledger-equivalent, including ×1.25)

**Rates from run 3 [C]:**
- **Session:** US$2.120252 over 22.2 min, about US$0.096 a minute.
- **Conversation:** about US$0.0186 per completed turn, plus US$0.30 for the one failure.
- **Synthesis:** US$0.83 for 10,225 characters.
- **Recognition:** about US$0.25.
- **LiveKit:** about US$0.03.
- **Caution:** 15 answers went unspoken, so run 3 understates synthesis.

**After R1–R3 [estimates]:**
- every answer is spoken;
- the persona and longer history add input;
- recall adds about 1.5k tokens when used.

| Per minute of Talk | Representative | Conservative |
|---|---:|---:|
| Answered turns | 1.6 | 2.2 |
| Conversation per turn | 0.025 | 0.035 |
| Spoken characters per answer | 450 | 550 |
| Conversation | 0.040 | 0.077 |
| Synthesis (US$65/M × 1.25) | 0.059 | 0.098 |
| Recognition (connection time, 120 s blocks) | 0.011 | 0.011 |
| LiveKit | 0.001 | 0.001 |
| **Total per minute** | **≈ 0.11** | **≈ 0.19** |
| Allowance for provider failure (unknown usage, charged in full) | 0.30 per session | 0.30 per session |

| Activity | Representative | Conservative | Fits the unchanged caps? |
|---|---:|---:|---|
| P: text-only personality preview (Chat, 10–15 turns, no voice) | 0.35 | 0.85 | Yes, with a US$1.00 cap |
| L-a: targeted Talk evaluation, 10–15 min | 1.4–2.0 | 2.2–3.1 | At 12 min with the US$2.50 cap; conservatively it may stop at about 12 min |
| L-b: representative multi-match session, 20–25 min | 2.5–3.1 | 4.1–5.1 | **No**, under conservative assumptions |
| L-c: refinement evaluation | 1.4–2.5 | 2.2–3.0 | Yes, capped |
| Remaining CP9.8 live acceptance: Stage D voice research and the 90% recognition test (short); Stage F acceptance session | 3.5–6.0 | 6–8 | Per session capped |

**About L-b:**
- Under conservative assumptions it exceeds the US$3.00 session maximum and, beyond about 18 minutes, the **20,000-character session synthesis bound** (25 min × 1,210 characters ≈ 30k).
- Options for later (owner decision; nothing proposed now):
  - limit it to about 18–20 minutes;
  - or separately approve a higher cap and synthesis bound for that one session.

**Plan against funding:**

| Plan | Representative | Conservative | Against what is left |
|---|---:|---:|---|
| R-cycle: P + L-a + L-b (capped at 3.00) + L-c | about 7.7 | about 9.4 | Fits the US$10.784278 left |
| Remaining CP9.8 acceptance | 3.5–6 | — | — |
| **Total** | **about 11–14** | — | Likely needs **a further US$1–4** later, or an extra month's headroom (January resets the monthly ceiling) |

The approved funding is not a target to spend. Each session is separately authorised.

**Monthly ceiling:**
- December has US$14.40 left after the change. Reaching the US$24 review point would take US$8.40 more.
- Sessions after 1 January count against January.

**Provider cash** is lower than the ledger, typically about 75–80%, because of ×1.25 and full charges for unknown usage.

---

## 9. Provider-side owner actions (manual; nothing changed here)

1. **OpenAI:**
   - Check whether the project's US$25 setting is labelled a hard limit or a notification.
   - Check whether any other key or application uses that project.
   - Check December cash spend to date.
   - Raise the limit only if it is hard **and** shared. Otherwise no change is needed.
2. **Cartesia:** check the remaining Pro character credits for December (and January) against section 8.
3. **Deepgram:** check the prepaid balance.
4. **LiveKit:** no change. Downgrade review before 1 January as planned.
5. **Provider cash reconciliation** for the retry and run 3 (still outstanding):
   - OpenAI December spend;
   - Deepgram `/listen` usage for both sessions;
   - Cartesia characters;
   - LiveKit minutes.

---

## 10. Implementation checkpoints and review boundaries

Each checkpoint is its own `[skip ci]` commit series, then a short report and an owner/ChatGPT review before the next.

**Order:**
- K1 first; K2 depends on it.
- K3, K4 and K6 can follow in any order.
- K5 depends on K2's state feed.
- K7 last.

| ID | Scope | Depends on | Acceptance (section 5.1) | Tests | Regression risk | Paid? |
|---|---|---|---|---|---|---|
| **K1** | D-TIMELINE fix; new events; real-SDK harness (spike first) | — | 4; harness runs the run 3 sequence | Event-name scan; harness smoke | Low; diagnostics only | No |
| **K2** | R1: binding, lifecycle states, owed answers, `finally` change, presence and change-of-intention lists | K1 | 1–3 | Harness scenarios; mutation of the three defects | **High**: the voice path; frequency and reservation interplay | No |
| **K3** | R2: persona v1.0, owner profile (file, launcher command), mode layers, numbers check, Talk window, `selection_value` schema | — | 5, 6 | Prompt-assembly snapshots; token worst case; profile isolation; existing C3L and CP9.7 behaviour suites | **Medium**: Chat prompt changes too (the analytical rules are kept verbatim) | No (P is optional and paid) |
| **K4** | R3: index, prefetch, `earlier_discussion` tool, rule rewording | K3 (prompt layers) | 7 | Isolation, attribution, bounds, ambiguity | Medium: analytical isolation | No |
| **K5** | R4: panel, orb, state feed module | K2 | 8 | Browser tests (Playwright) | Medium: page behaviour | No |
| **K6** | Financial constants, notices, tests, new decision record | — (can be first if the owner prefers) | 9; section 7.4 | Finance suites; ledger-unchanged snapshot | Low | No |
| **K7** | Consolidated regression (PostgreSQL), mutation report, latency offline report (L-1, caching, projections) | All | 10 | Full suites | — | No |
| **P** | Text-only personality preview | K3 (+K4 optional) | Owner impression | — | — | **Yes**: separate authorisation, cap US$1.00 |
| **L-a** | Targeted Talk evaluation | K1–K7, K6 implemented | Section 5.2 item 2 | — | — | **Yes**: separate authorisation |

**Review boundaries:**
- Stop for review after K1 (to confirm the harness is feasible) and after K2 (the riskiest).
- K3, K4 and K6 can be reviewed together.
- K5 and K7 together, before any live session.

**Push policy:** push only when authorised, to `feature/phase-9-lucy`.

**Integrated CI:** stays before Stage F, unless the owner wants a run after K7.

---

## 11. Evidence still needed from the owner

**1. The run 3 timeline: RECEIVED and analysed (§1.4a).** The command is kept below for the record.
- No computer is connected to this session, so the Mac files can't be read directly.
- The command below runs only at the reviewed commit. It checks every line against the timeline's content-free rules, using the repository's own code, and copies the file to the clipboard only if all lines pass; otherwise it prints a refusal and copies nothing. Then paste into the chat.

```bash
cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --short=7 HEAD)" = "15aee2c" ] && TL="$HOME/Diski9-Phase9-eval/lucy-live/session-20261216T125328Z-timeline.jsonl" && [ -f "$TL" ] && uv run --no-sync python - "$TL" <<'PY' && pbcopy < "$TL" && echo "COPIED: paste it into the chat"
import json, sys
from diski9.lucy.voice_timeline import EVENTS, clean
path = sys.argv[1]
raw = open(path, encoding="utf-8").read()
if len(raw) > 400000:
    sys.exit("REFUSED: larger than expected; nothing copied")
counts = {}
for n, line in enumerate(raw.splitlines(), 1):
    try:
        row = json.loads(line)
    except ValueError:
        sys.exit(f"REFUSED: line {n} is not JSON; nothing copied")
    if not isinstance(row, dict) or row.get("event") not in EVENTS:
        sys.exit(f"REFUSED: line {n} has an unexpected event; nothing copied")
    if not isinstance(row.get("at"), (int, float)) or isinstance(row.get("at"), bool):
        sys.exit(f"REFUSED: line {n} has no valid time; nothing copied")
    rest = {k: v for k, v in row.items() if k not in ("at", "event")}
    if clean(rest) != rest:
        sys.exit(f"REFUSED: line {n} has a field outside the content-free rules; nothing copied")
    counts[row["event"]] = counts.get(row["event"], 0) + 1
print("CHECKED", sum(counts.values()), "lines, content-free:", dict(sorted(counts.items())))
PY
```

**Expected output:**
- one `CHECKED … content-free` line, then `COPIED`;
- 21 `browser` measures of one kind and 4 of the other;
- 51 `turn_result`, 5 `interrupt`, 2 `stop_speaking`.

**2. Provider figures** (section 9). Free.

**3. Optional:** the saved Lucy replies of run 3, for a wording review of F2, F3 and F5. Private; only if the owner chooses.

**4. Owner decisions:** sections 4 and 7.2 (the US$24 review point), and authorisation of K1 (or another starting checkpoint).

*End of report. Stops here for independent review.*
