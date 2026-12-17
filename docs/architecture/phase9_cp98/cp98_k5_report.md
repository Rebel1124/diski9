# CP9.8: K4 targeted closure and K5 unified conversation and orb (offline)

**17 Dec 2026.**
- **K4 is accepted offline** (P9-CP98-K4-ACCEPTED), after the closure below.
- **K5 is implemented and tested offline.** It awaits independent review and owner offline acceptance.
- **Zero paid activity, no remote push, no integrated CI.**
- Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.
- Offline animation and simulated playback do **not** establish real conversational quality.

## 1. Baseline and local commit inventory

- **Remote baseline:** `d794ce8`, unchanged. Migration head `app_0016`. No dependency change.
- **Local commits (all unpushed):**

| Commit | Content |
|---|---|
| `be8a9a0`, `ae57e1d` | K4 and its report |
| `eb6fba2` | K4 closure: general chat persistence, cross-mode correction parity, portfolio follow-ups (the tested closure commit) |
| `77d18c3` | K4 offline acceptance record (the superseded CP9.6 test updated) |
| `69b4929` | K5 (the tested K5 commit) |
| *(this report's commit)* | A narrow K5 fix found by the regression (below), the report and the decision row |

## 2. General conversation persistence

**Approved by you (option A).** General chat is saved in the existing `conversation_turns` table under the **reserved match number 0**. No migration was needed: `fixture_id` is `bigint NOT NULL` with no foreign key.

**How it works:**
- **Saving:** `SessionStore.persist(s, None, …)` saves to 0.
- **Loading:** `_roll` maps 0 back to the in-memory general key `None`, so every caller sees "general", never a match number.
- **Notices:** a general-thread notice (an interruption record) goes to 0 too.
- **Workaround removed:** the K4 in-memory reload workaround is no longer needed; the database is authoritative and a reload never duplicates.
- **Unchanged:**
  - the same row-level security, owner isolation, research-week retention, weekly cleanup and writer lock;
  - final owner and Lucy turns plus delivery marks only (no audio, no interim recognition);
  - no profile or permanent memory.
- **Lucy only.** Jenkins never sees it: the store is bound per assistant, and the database check allows only `lucy`.
- **Disclosure:** recalled general chat may be sent to the model provider as part of a request (`store=false`).

## 3. Reserved identifier safeguards

| Safeguard | How |
|---|---|
| Can't collide with a real fixture | Provider fixture ids are positive; 0 is reserved |
| Can't be the match in context | `resolve_context` refuses 0 or less, so `set_context` refuses it and the engine never builds an analytical context from it |
| Can't reach match research or the football APIs | Every analytical tool requires a real context. With no context the registry offers none of research, drafting, scenarios, Your View, fact-check or ratings (tested). |
| Can't create a research baseline, reassessment or Your View proposal | Same; the worker also never builds a card without a real match (added guard) |
| Can't change the portfolio | Portfolio tools are read-only; nothing writes from recall or persistence |
| Never shown as a match | Mapped back to the general thread on load; it never enters `recent_matches()` or the match chip; labelled "general conversation (no match)" in recall |
| No back door | A typed message claiming match 0 lands in general chat (tested); `persist(…, 0, …)` and negative numbers are refused |

## 4. Cross-session and cross-mode recall evidence

- **In-memory store** (the real worker handler, which reloads every turn):
  - saved once, with contiguous sequence numbers;
  - a new process sees it;
  - recall reaches it from a match;
  - **Chat to Talk and Talk to Chat** both see the other mode's general message.
- **Concurrency:** two processes writing general chat concurrently keep one ordered thread with no loss.
- **PostgreSQL:**
  - saved under 0;
  - a second store (another process) for the same owner loads it as the general thread;
  - another owner sees nothing;
  - reloading never duplicates;
  - it never appears as a match.
- **Recall after a match switch:** tested (K4 and closure).
- **Room renewal and reconnection** stay in the same room and process, so there's nothing to resync. **A new room** reloads from the database.

## 5. Retention and privacy verification

- **Week boundary:** the general chat ends with the research week, including within one session across the boundary.
- **Cleanup:** the weekly cleanup removes the earlier week's rows (in memory; on PostgreSQL the week filter and row-level security hide them first).
- **Isolation:**
  - another owner's general chat is never visible;
  - Jenkins: no recall, and no view of Lucy's rows;
  - no profile change.
- **No extra cost or data:**
  - one reservation per turn, so saving and recall cost nothing;
  - no research, fact-check or other paid operation;
  - only final owner, Lucy and notice turns are saved.

## 6. Correction parity (complete for live inputs) and remaining limitations

**Every live combination records the authoritative withdrawal first:**
- **The combinations:**
  - typed → typed (K4);
  - spoken → spoken (K2/K6);
  - spoken → typed (K4);
  - **typed → spoken (now)**.
- **Which result is withdrawn:**
  - if a spoken question is still owed, the correction concerns that question;
  - otherwise, the **latest reply published in that match in this room, typed or spoken**, as the bridge recorded it.
- **Withdrawn once:** never twice, even when the corrected turn fails.
- **Other matches:** never touched.
- **Failed save:** the corrected turn is never sent; Lucy says so truthfully.
- **Not corrections:** different opinions, additions, comparisons and hypotheticals withdraw nothing (tested).
- **Server-side refusal is shared by all modes:**
  - reassessment cards are refused by the newest-reply rule;
  - Your View is refused and retired under the writer lock;
  - redrawing the transcript shows the card as out of date, with no button (K5 test).

**Remaining limits:**
1. The **local/demo transport** (`LucyService.send`, not the live evaluation path) records no withdrawal. Recommended for the CP9.10 deployment review.
2. **Deterministic classification**, so not every phrasing is recognised. No paid classifier.

## 7. Portfolio follow-up recall

**Before:** only exchanges whose reply called a portfolio tool.

**Now** (deterministic, from existing thread data):
- up to **2 direct follow-up exchanges** after a portfolio exchange, in the same thread;
- each starting within **30 minutes** of the previous one;
- whose reply used **no other analytical tool**;
- marked `follow_up: true`.

That captures the owner's reasons and Lucy's answer to them. An exchange about something else, or anything later, ends the follow-ups (tested). The "may have changed since" warning is kept. There are no embeddings, semantic search or model calls.

## 8. K4 targeted closure evidence and acceptance

- **Tests:**
  - 22 closure tests, plus 3 added to `test_cp98k4`;
  - 2 PostgreSQL;
  - 1 CP9.6 test of the superseded "general chat is not kept" decision updated.
- **Mutations:** 13 run; 11 caught after two tests were strengthened; 2 equivalent:
  - 0 rejected by `resolve_context` is also rejected by the fixture lookup;
  - a card from general chat also needs a drafting tool that general chat never has.
- **Targeted regression at `eb6fba2`** (118 files; the worktree frozen):
  - **1,851 passed, 3 skipped, 1 failure**: that updated CP9.6 test. After the update its file passed (10).
  - **Real-SDK, run alone:** 22 of 22.
  - **Ruff:** clean.
- **Capacity:** unchanged (realistic 89,950 / 102,348; pathological 104,938 after withholding recall). General chat adds one index line, about 35 tokens per call.
- **Recorded:** P9-CP98-K4-ACCEPTED (offline). Live memory and personality are **not** accepted.

## 9. Unified transcript architecture

- **The saved transcript stays the foundation.** It is rendered from the saved history, the only authority, with cards and Your View proposals under their reply.
- **Live words in the same conversation.** Talk's live words now sit **in the same conversation**, as chat bubbles (`.lucy-msg owner|lucy lucy-live`) in a page-only container **directly under the saved transcript**. That container is not managed by Dash, so a redraw never wipes it mid-stream.
- **No separate caption box.** The Talk panel's caption box is removed; the panel keeps the orb, state line, paused banner and controls.
- **One conversation in both modes.** Typed and spoken messages appear in one chronological conversation. Chat and Talk show the same transcript (the existing mode switch), so nothing appears in two areas.

**Identifier semantics** (traced, not assumed global):

| Identifier | Scope | Used for |
|---|---|---|
| `turn` | The controller's question number, **per room** | Holding a spoken reply until its playback ends |
| `seq` | The saved history's sequence, per owner, thread and week | Cards and proposals under their reply |
| `rid` | Per typed message, per page | Matching a typed reply |
| `lk.segment_id` | Per transcription segment, per room | Live bubbles |

- **No cross-room reuse:** live bubbles are keyed by speaker and segment **within the current room only**. Everything live is cleared when the room ends, and late events from an ended or other room are ignored (existing guard, mutation-tested).
- **Renewal:** keeps the same room.

## 10. Progressive owner and Lucy messages

**The owner's spoken message:**
- one bubble per recognition segment, **dimmed while provisional**, replaced in place and then final;
- a late provisional update never reopens a final one;
- never saved (page memory only);
- replaced by the saved message once the exchange is drawn;
- a match change drops the previous match's live words, except words still being spoken.

**Lucy's spoken reply:** her bubble grows **in step with playback** (LiveKit's synchronised transcription of the bound handle), so text appears only as it is voiced. Generated text is never shown as spoken.

**Typed messages:** unchanged. The typed reply arrives whole, as before: the existing supported Chat behaviour. Typed messages appear in the same transcript, with the existing admission and busy safeguards.

## 11. Spoken delivery and saved answers

- **The saved reply shows what was actually spoken.** From the D5 heard record: the heard part, then a **collapsed, labelled** remainder.
  - Partly heard: "The rest wasn't spoken - read it here".
  - Never heard: "Not spoken - Lucy's full answer, to read".
  - The full answer stays available to read and is never presented as said.
- **Owner messages:** spoken ones are marked **said**.
- **No duplicate bubble.** The interrupted live bubble is removed once the saved reply is drawn (previously it stayed): the saved form now carries the same information.
- **Unchanged:**
  - K2's recovery, interruption, Stop, Wait and "go on";
  - no analysis is started to redisplay or resume.

## 12. Transcript deduplication and lifecycle safeguards

| Situation | Behaviour |
|---|---|
| Saved exchange arrives | Its live bubbles are removed once; spoken replies are held until their playback finished, was cut off, or Lucy stayed quiet |
| Superseded reply | Not held (nothing of it will play) |
| Late or replayed transcription for a final segment | Ignored |
| Events from an ended room, or from a foreign identity | Ignored |
| Match switch | The previous match's live words go; the answer is still saved to its match |
| Renewal | Same room; the match is reconfirmed |
| End, or a new room | All live state cleared |
| General chat, previous sessions | From the saved history (K4 closure) |
| Corrections, refusals, expiry | Shown as their saved notices; the withdrawal is shown only once saved (K6) |
| Stop, Wait, Resume | The worker's state drives the banner; nothing is spoken until resumed |

**Tested in the browser:** the caption test (updated to the K5 bubbles), the new K5 test, and mutations on duplication and stale rooms.

## 13. The orb and its state mapping

**One reusable component** (`orb()`, `[data-lucy-orb]`, CSS keyed on `data-state`):
- in the conversation's top bar for both modes, beside the Chat/Talk switch, with its **words**;
- large in the Talk panel;
- reusable by CP9.9's Presenter (not built).

| Signal (authoritative) | Orb | Words |
|---|---|---|
| Talk off / Chat idle | idle | Ready |
| Worker `listening` | listening | Listening |
| …and this browser's own words being recognised (a real transcription event) | recognising | Hearing you |
| `thinking`; a typed turn awaited (Chat) | thinking | Thinking |
| `checking` (a tool running, no reply yet) | checking | Checking the data |
| `thinking` with detail `preparing_voice` | preparing | Getting ready to speak |
| `speaking` (LiveKit playing) | speaking | Speaking |
| detail `paused_stop` / `paused_wait` | paused-stop / paused-wait | Stopped / Waiting |
| playback `interrupted` | interrupted (until the next state) | Interrupted |
| `muted` | muted | Microphone muted |
| `paused` with a reason, or `unavailable` | unavailable | Talk unavailable |
| Room disconnected | disconnected | Disconnected |

**No second state machine.** The orb only maps the worker's existing state and detail, plus real recognition events.

**Mutation-tested properties:**
- never thinking while listening;
- never stuck after a turn;
- never "hearing you" without recognition;
- back to idle at End.

**Design:** restrained animation, and nothing animates under reduced motion. "failed" is reserved: no current signal produces it.

## 14. Controls and accessibility

**Controls:** Start, Mute, Stop speaking, **Wait** (new; the same pause as saying "wait"), End, and **Resume** (new).
- Resume sits in the **prominent paused banner**: "Lucy has stopped. Press Resume or say 'go on' to hear the rest, or ask something new." It does **exactly what "go on" does**: from the first unheard sentence, the same expiry and attempt bounds, and "nothing pending" when nothing valid is owed. No analysis; not an automatic recovery.
- Resume is enabled only while paused; Wait only while not paused.

**Accessibility:**
- the orb is `aria-hidden`; its state is always in words (`role=status`, polite, changed only on a state change);
- live bubbles are `aria-live=off` (no word-by-word announcements), and the saved transcript announces once;
- the speaker is named for screen readers;
- buttons are real buttons with names;
- the unspoken remainder is a keyboard-operable `<details>` with a focus outline;
- reduced motion stops all orb animation (tested);
- existing contrast tokens;
- no horizontal overflow at 390, 768 and 1280 px (tested).

## 15. Approval-card integrity

- **Redrawing never reauthorises.** Redrawing a saved conversation never reauthorises an obsolete card: after a correction notice the card is redrawn as "Out of date. Nothing was done here." **with no action button**, and the server refuses it (tested with a real spoken card).
- **Still actionable:** valid cards and Your View proposals.
- **Unchanged:**
  - every server-side check (newest reply, writer lock, signed tokens, expiry, the B2 click);
  - no voice-only Your View;
  - restoring the transcript applies nothing;
  - recall changes nothing.

## 16. Browser and real-SDK verification

**Browser:** real Chromium with the real app and Talk client and a stand-in LiveKit room (no server, microphone or provider):
- the new K5 flow at 1280 px;
- 390 and 768 px with reduced motion;
- the updated caption flow;
- the existing Talk browser suite.

**Real-SDK:** 22 of 22, run alone at the K5 commit. K5 adds two worker RPCs, `lucy.wait` and `lucy.resume`, which reuse the controller lifecycle.

## 17. Representative synthetic visual evidence

Screenshots from the offline browser test, with synthetic content (Talk on, Lucy stopped after an interrupted spoken answer):
- `k5_1280.png`, `k5_768.png`, `k5_390.png` (sent with this report).

They show:
- one conversation;
- the spoken "said" mark;
- the heard part with "The rest wasn't spoken - read it here" collapsed;
- the interruption notice;
- the orb with "Stopped";
- the paused banner with Resume;
- Wait disabled while paused.

**Found and fixed from the screenshot:** the state line said "Listening…" while the orb said "Stopped". The line now agrees with the orb.

## 18. New tests, mutations and regression results

**New tests:**
- `test_cp98k5`: 10;
- `test_cp98k5_browser`: 2 flows, 3 widths, reduced motion.

**Updated:** the C4 caption browser test (the K5 bubbles; an interrupted live bubble no longer stays after the saved reply).

**K5 mutations: 12 of 12 caught.**
- duplication;
- stale-room events accepted;
- unspoken text shown as said;
- an obsolete card drawn as actionable;
- thinking while listening;
- the orb stuck;
- "hearing you" without recognition;
- Resume ignoring what is owed;
- reduced motion ignored;
- the paused banner never shown;
- live words announced word by word;
- Resume enabled while not paused.

**K5 regression:** see the appendix (frozen at `69b4929`).

**One defect found and fixed:** the Chat client's new orb update assumed a page document, and failed in the 6 headless Chat-client tests. It is now defensive: the orb never breaks a send.

## 19. Known limitations

1. **Typed replies arrive whole**, as before. No Chat streaming was added; that is the existing supported behaviour.
2. **The orb's disconnected state** comes from LiveKit's disconnect event. The stand-in room doesn't emit it, so it is code-reviewed, not browser-tested.
3. **Live owner bubbles:**
   - recognition that never finalises (cancelled) leaves a dimmed bubble until the exchange, a match change, End, or the 8-bubble bound clears it;
   - no "cancelled" label.
4. **The local/demo transport** has no live Talk and an idle orb. Only the live launcher drives it.
5. **Real-world quality is unjudged:** playback sync, animation feel and transcript timing under real network and audio need the comprehensive evaluation.
6. **Deterministic correction classification; demo transport without withdrawal** (§6).

## 20. K7 readiness and outstanding obligations

**Ready for K7.** P9-CP98-CAPACITY-RESIDUAL stays **open**. K7 must:
1. Calibrate the sizing ratios against suitable historical provider evidence (offline, from records already held).
2. Verify the conservative pre-dispatch estimate policy.
3. **Enforce the remaining cumulative output allowance before each call** (the about 100-token residual), where a narrow correction is feasible.
4. Verify a nested fact-check's own reservation, sizing and settlement independently.
5. Run consolidated representative and pathological capacity tests, including K4 recall, persisted general chat and K5.
6. Plan **live estimate-versus-reported calibration** for the separately authorised comprehensive evaluation (offline readiness must not depend on new paid evidence).
7. Verify the financial configuration, frequency controls, synthesis accounting, room renewal, recovery and Resume, and run the 20/25/30-minute simulations, against K4 and K5.
8. **Recalculate the comprehensive evaluation cost after K7.** K4's prompt and recall overhead and general chat raise it; K5 adds no paid operation. Account for bounded fact-checks (option B in principle), voice synthesis and recovery, the remaining programme and month, and provider limits.

## 21. Effort estimates (planning only; not measured)

- **Reconciliation:** the 2–3 h (general chat) and 1–2 h (parity) closure estimates overlapped in the bridge and controller work and are counted once, as about 3–5 h. K5's 8–12 h is now spent.

| Scope | Before | Now | Notes |
|---|---|---|---|
| Before the comprehensive paid evaluation | 16–29 h (+3–5 closure) | **8–16 h** | K7 4–6 + 1–2 for the capacity obligations; integrated CI 1–2; evaluation preparation and cost recalculation 1–2; contingency 1–4 |
| Owner evaluation time | about 1.5–2 h | about 1.5–2 h | A Chat segment, then a 20–30 minute Talk segment, then reconciliation |
| Post-evaluation refinements (contingency) | 3–8 h | 3–8 h | Personality, memory, analytical and interface refinements together |
| CP9.8 remaining | 50–87 h | **42–75 h**, plus refinement contingency | |
| Phase 9 remaining | 95–166 h | **87–154 h** | CP9.9 and CP9.10 unchanged |

Elapsed calendar time depends on review and owner availability.

## 22. Outstanding owner decisions

1. **K5 offline acceptance**, after independent review.
2. **Authority for K7**, including the output-allowance enforcement correction (§20.3).
3. **The local/demo transport withdrawal limit:** accept it until the CP9.10 deployment review.
4. **Later:** the comprehensive evaluation's format, allowance and paid operations (after K7).

**Zero paid activity. No remote push. No integrated CI.** Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.

## Appendix: K5 targeted regression

**Frozen at `69b4929`** (HEAD and a clean status confirmed before and after), on four isolated PostgreSQL 16 instances. The 119 files covered every CP9.6, CP9.7 and CP9.8 test, the CP9.x backend and conversation suites, the app and the Weekly Challenge UI.

| Shard | Passed | Failed | Skipped |
|---|---|---|---|
| 1 | 549 | 6 | 0 |
| 2 | 401 | 0 | 0 |
| 3 | 464 | 0 | 1 |
| 4 | 442 | 0 | 2 |
| **Total** | **1,856** | **6** | **3** |

- **The 6 failures** were all in `test_cp97_s6r_client` (the Chat client run headless in Node). They were a **real K5 defect:** the new Chat orb update called `document`, which doesn't exist there.
- **Fixed:** the update now returns when there is no page, so the orb never breaks a send.
- **Rerun after the fix:** every file that loads the Chat client (7 files), plus the K5, K5-browser and caption tests: **100 passed, 1 skipped**.
- **Real-SDK suites, run alone:** **22 of 22**.
- **Ruff:** clean.

**Not integrated CI.** A full additional regression was not run for these narrow changes. Integrated CI remains required before representative live acceptance.
