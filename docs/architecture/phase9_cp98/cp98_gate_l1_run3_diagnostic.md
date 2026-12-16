# CP9.8 Gate L1 run 3: diagnostic report and improvement plan

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review and owner decision
- **Session:** `session-20261216T125328Z`, code `63e72f1` (Mac at `15aee2c`). Talk from 12:54:34 to 13:16:47 UTC (22 min). Launcher stopped at 13:34:51.
- **Status:** **Gate L1 NOT ACCEPTED** (owner). Owner scores average 2.29/5.
- **Scope:** diagnosis and proposals only. No code, prompt, configuration or dependency change; no paid call; no live test.

**Sources:**
- the launcher log, reconcile and account output the owner supplied;
- code inspection of this repository and the pinned LiveKit 1.9.1 SDK;
- the approved personality specification and the CP9.1 prototype.

**Not available here:**
- the session's timeline file (content-free events);
- the saved conversation text.

Both are on the Mac (section 9).

> **Corrections (review response, 16 Dec 2026).** See `cp98_gate_l1_run3_review_plan.md` §1.8 for detail.
> - The F1 sequence is refined from the full worker log. 19 of 51 turns were queued, 15 completed answers were superseded unheard, and 9 queued turns were superseded with no recorded cause.
> - A third confirmed defect, D-TIMELINE: six event names are silently discarded by the timeline writer. So the timeline does **not** contain utterance kinds or context (item 9.1 below is corrected).
> - Superseded-before-release replies **are** recorded as unspoken. The heard-record gap is replies interrupted during playback.
> - Deterministic spoken rounding (F5) is withdrawn in favour of context-sensitive precision.
> - The owner has since approved the funding increase in principle (P9-CP98-FUND-30).
> - The authoritative commit of this report is `713048e`. "4b0e4d8", quoted in one turn summary, does not exist.

**Labels:**
- **[C]** confirmed (evidence or code);
- **[P]** probable;
- **[U]** unverified.

## 1. What happened

| Measure | Value | Source |
|---|---|---|
| Talk duration | 22 min 13 s; two renewals, both succeeded | Log, timeline |
| Spoken turns admitted (conversation reservations) | 51: Brentford v Newcastle (fixture 1557519) 38, Leeds v Fulham (1557522) 13 | Ledger |
| Completed | 37 | Timeline `turn_results` |
| Superseded | 13 (11 before any model call, `not_sent`; 2 after one call) | Log |
| Failed | 1 (`model_failed`, provider APIError after 2.7 s) | Log |
| Refused (guard, daily limit, context) | 0 | Timeline |
| Saved exchanges | 51 of 51 (failed and superseded saved as failed); 0 charged-but-unsaved | Account |
| Interrupt events / Stop presses / mute changes | 5 / 2 / 0 | Timeline |
| Turn-detector failures | 0 (no prediction errors; inference process initialised) | Log |
| Recognition audio / synthesised characters | 1,324 s / 10,225 | Timeline |

**What worked [C]:**
- **Match context:** every Brentford turn ran on 1557519. After the switch, the first Leeds turn ran on 1557522 with `history: 0`, so the switch was correct and isolated.
- **Power and Tempo:** `team_ratings:ok` four times, 3× Brentford and 1× Leeds, about 9.9k characters each.
- **Portfolio:** `portfolio_snapshot:ok` twice.
- **Scenario:** `explore_scenario:ok` once.
- **Saving:** every exchange saved.
- **Renewal:** both renewals succeeded.
- **Shutdown:** clean.

**What did not work:**
- One turn spent 17.9 s across four calls: `selection_value` returned `invalid_request` (bad arguments from the model), then `not_in_edition`, then `research_findings` [C].
- Server timing measures are empty (section 2.1).

### Money [C]

| Item | US$ |
|---|---|
| Session (ledger-equivalent, all settled) | **2.120252** (cap 2.50) |
| of which conversation | 1.013638, including **0.300000** charged in full for the one provider error (unknown usage, the conservative rule) |
| of which voice | 1.106614 (synthesis about 0.83 for 10,225 characters; recognition and LiveKit the rest) |
| Average completed spoken turn | about 0.0186 |
| Programme | 5.715722 spent of 6.50, **0.784278 left** |
| Month to date | about 15.599742 of 20 (**0.400258 below the US$16 review point**); about 4.400258 left |

**Verdicts:**
- **Financial:** RECONCILED. Everything settled, within every limit, no overruns.
- **Functional:** every charged exchange saved. The owner experience is not accepted.

**Consequence:** a further US$2.50 session does not fit the programme (preflight would refuse it). The next live evaluation needs a smaller cap or an owner decision on the programme. No increase is proposed here.

Actual provider charges remain to be reconciled from the owner's figures, as for the retry.

### Timing [C]

**Engine time per turn** (server, from reservation to result):

| Turn type | Median | Range |
|---|---|---|
| Single model call (n = 29) | **3.9 s** | 2.3–7.3 s, with typically 4.5k uncached + 3.1k cached input tokens and 11–150 output tokens |
| With one tool (n = 7) | 7.2 s | 5.1–10.0 s |
| Four calls (n = 1) | 17.9 s | — |

**Browser** (approximate loudness probe):

| Measure | n | Median | p90 | Max |
|---|---|---|---|---|
| End of your speech → Lucy audible | 21 | **8.70 s** | 13.60 s | 16.24 s |
| Barge-in → silence | 4 | **1.07 s** | — | — |

**Server stage timings:** none, because no playback was ever reported (section 2.1).

So the stages after the engine (endpointing, synthesis start, transport) can't yet be separated. Roughly, about 4–5 of the 8.7 s are outside the engine.

**Targets:** first audio about 2 s and interruption 0.5 s, both unchanged; these runs are far from both.

## 2. Confirmed defects

### 2.1 D-PLAYBACK: playback was never tracked [C]

**Evidence:** the timeline recorded **0 `turn` events** although 37 turns completed. `server_measures_by_kind` is empty, and `turns_interrupted` is 0 despite 5 interrupt events.

**Cause:**
- `LucyVoiceAgent.llm_node` reads `self.session.current_speech` **once, at its start**, to attach the playback watcher (`_watch`).
- In LiveKit 1.9.1, `current_speech` is set by a separate scheduling task (`AgentActivity._scheduling_task`) when the reply is authorised to play. When `llm_node` starts, that is usually still empty, or still the previous reply's handle.
- So the watcher was never attached to the reply being generated.
- The offline tests stubbed the transport, so this never showed.

**Consequences, all following from this one defect:**

1. **The state never returned to "listening"** after Lucy spoke, so the page kept showing "Lucy is speaking" or "Thinking…". This feeds F1 and F7.
2. **Live captions behaved badly (C4).**
   - The page holds Lucy's final reply until the playback event for that turn. With no event, the reply was released only by the fallback: up to **120 s later**, or at an unrelated state change.
   - The conversation panel lagged.
   - Captions lingered and duplicated what eventually appeared.
   - This accounts for most of the captions score (2/5).
3. **Heard-versus-generated records were not written for interrupted replies.** Later model history treats cut-off replies as fully heard. This may feed F3 (Lucy repeating or skipping things).
4. **C5's server timings are empty,** so section 1 can't break the delay down.

**Fix (code, small):** bind the watcher to the reply's own handle. Two options, both in 1.9.1:
- **Public:** the `speech_created` session event, which carries the handle, matched to the turn; or
- **Pinned private:** the generation's context variable (`_SpeechHandleContextVar`), which LiveKit sets for the reply task that runs `llm_node`.

Also:
- reset the state to listening whenever a turn ends without audio;
- add an offline test that drives the controller through a stand-in reproducing LiveKit's ordering, where `current_speech` is set after generation starts.

### 2.2 D-STATE: a turn that ends silently leaves "Thinking…" forever [C]

**Cause:**
- `respond` publishes `thinking` when a turn starts. Only playback, mute, mode, stop or acknowledgement paths publish `listening` again.
- A superseded or refused turn that produces no audio therefore leaves "Thinking…" on screen indefinitely.
- 13 turns were superseded in this session. Add D-PLAYBACK, and the displayed state was wrong for long stretches.
- The `checking` (tool) state exists but is never published.

This is a presentation failure on top of real conversational failures (section 3, F1).

## 3. Owner feedback F1–F7

### F1: "stuck thinking" and replies arriving late

**Evidence:**
- 11 of the 13 superseded turns follow the same pattern: a turn **completes**, and within about 0.1 s the next queued spoken turn is found superseded before any model call (`not_sent`). Examples: 12:55:17, 12:58:47, 13:02:04 (twice), 13:04:10, 13:06:24, 13:07:48, 13:13:10, 13:15:31.
- After each one, the next answered turn comes 20–45 s later.
- The owner reports waiting, asking "are you still there?", and Lucy then answering the **earlier** question.

**Root cause [P strong; mechanism confirmed in code, per-event sequence to be confirmed from the timeline]:**

1. You ask X. Lucy is thinking: the engine median is 3.9 s, and longer with tools.
2. You add something (a second thought, a tail, "Lucy?") before she speaks. That utterance Y is admitted, and by the accepted interruption policy (D7) it **supersedes X**.
3. X's call was already sent, so X **completes and is saved, but is never spoken**.
4. Y waits for the room lock behind X. Before Y gets it, it is superseded in turn, so nothing at all is spoken. Two things can supersede it:
   - the transport cancels Y's reply when it commits yet another user turn;
   - a spoken "stop" or "wait".
5. With D-STATE the page keeps showing "Thinking…".
6. Your eventual "are you there?" runs with the history. X's reply is marked unheard if its record was written, otherwise not. Either way Lucy answers the earlier question.

**What contributed:**
- Long engine latency invites overlapping speech.
- The supersede rule was designed for barge-in over **audible** speech, not for adding to a question **before** Lucy has said anything.

**Not supported by the evidence:**
- **Turn-detector failure:** no errors were logged.
- **Fragmentation on the R2 scale:** 51 turns in 22 minutes is about 2.3 a minute.

**Proposed corrections:**

- **(a) Fix D-PLAYBACK and D-STATE.**
- **(b) "Before audio" merge policy.** When a new utterance arrives while the previous turn has produced **no audio yet**:
  - treat it as a continuation, not a replacement;
  - the running turn still supersedes before any further dispatch;
  - the next turn is sent **both utterances in order** ("You said: … and then: …"), so one answer covers both and nothing is silently dropped;
  - after audio has started, the existing barge-in policy stays.
- **(c) An answer completed but never spoken because of supersession is not lost.** It stays in the conversation, marked unspoken. This is already the policy once D-PLAYBACK records it.
- **(d) Accurate state:**
  - publish a content-free turn lifecycle (`listening → heard → thinking → checking (tool) → speaking → listening`, plus `failed` / `superseded` / `refused`);
  - show "Still working…" after about 8 s and "That didn't go through — please say it again" on failure;
  - never an endless spinner.
- **(e) Optional, Stage C:** a short spoken acknowledgement for any turn not answered within about 2.5 s ("Mm, let me think about that"). Today only slow tool groups get one, and Power and Tempo is deliberately excluded.

**Kind of change:** code (controller, worker, page). No prompt change.

**Offline tests:**
- a stand-in reproducing LiveKit's speech-handle ordering;
- the overlapping-utterance sequence X, Y, (Z);
- the state machine (never stuck in thinking);
- the merge content.

**Live evaluation needed for:** how it feels and how often overlaps happen.

### F2: personality, rapport and identity

**Evidence [C]:**
- The approved specification exists: **Lucy Personality v1.0** (`docs/product/phase9_specs/01_lucy_personality_v1.0.md`, 5 Dec 2026). It sets out warmth, compliments, banter and forms of address ("Desi", "young man", "handsome", "darling", "love"), a Voice-mode section, a Presenter-mode section, and Power and Tempo communication habits.
- The CP9.1 prototype implemented it in three layers (`spikes/lucy/lucy_spike/profiles.py`):
  - shared voice rules;
  - the Lucy personality;
  - a **private owner profile** holding the preferred name, set with `profiles set-owner Desi`.
- **The production engine carries neither.**
  - It uses `research_eval.c3l.PERSONA_V2`: an 860-character text-evaluation persona with no forms of address, no banter guidance and no owner name.
  - It says **"This is the text workspace (written replies, no Markdown tables)"**, and that text goes to Talk unchanged.
  - The persona is **4%** of the 21,020-character instructions. The rest is analytical and safety rules (`WORKSPACE_RULES` alone is 16,035 characters).
  - There is no voice-mode instruction and no owner profile anywhere in `src/`.
- Output is very short: 11–150 tokens per reply. That suits voice, but with this prompt it comes out clipped and mechanical.

**Root cause [C]:** the personality was dropped when the prototype's prompt was replaced by the CP9.3/9.5 analytical prompt. Talk was then added without a voice layer. This is a regression from the prototype, not a model limitation.

**Proposed correction (prompt structure; no new architecture):**

1. **Persona layer:** replace `PERSONA_V2` in the shared engine with the approved v1.0 text, sections Identity through Integrity, edited only for length. This serves Chat and Talk, so Lucy is the same person in both.
2. **Private owner profile:**
   - The preferred name ("Desi") and the owner's address preferences, never in shared code, as the specification requires.
   - Immediate step: a trusted local file read by the launcher, like the prototype's, with no migration.
   - Later step: a database profile as part of CP9.10.
3. **Voice addendum (Talk only)** in place of the "text workspace" sentence. It covers:
   - spoken style;
   - every number with its referent (F5);
   - no lists or tables;
   - answer directly, then add;
   - don't re-explain what this conversation already covered (F3);
   - interruption behaviour.
4. **Ordering:** persona and voice rules **before** the analytical rules. Keep every safety and accuracy rule unchanged and still binding ("accuracy takes precedence over personality").

**Impact:**
- **Size:** about +3.5–4.5k characters, roughly +1k tokens per call.
- **Cost:** mostly cached after the first call, so about +US$0.0002–0.0005 per turn. Within the 108,000-token allowance; latency effect negligible.
- **Chat:** gets the fuller personality too, which the specification intends.
- **Tool correctness:** unaffected (tools and validators unchanged).
- **Regression guard:** the existing behaviour tests (C3L, the CP9.7 collaborative rules) rerun offline.

**Offline tests:**
- prompt assembly per mode (the voice addendum in Talk only);
- the owner name taken from the profile, never hard-coded;
- the persona present and first;
- every safety rule still present (a snapshot of the rule list);
- token size within limits.

**Live evaluation needed:** whether she feels like Lucy is a subjective owner judgement. A small text-only Chat check (a few turns, cents) could preview the persona before any voice session, **if separately authorised**.

### F3: natural answers and repetition

**Evidence:**
- Each Power and Tempo call returns about 9.9k characters of ratings with explanatory fields.
- The guidance already says "Don't repeat caveats the conversation has already covered" [C].
- The model's history window is **12 turns (6 exchanges) or 12,000 characters** (`sessions.HISTORY_TURNS`). Every Brentford turn hit it (`history: 12`). In quick spoken back-and-forth, six exchanges cover about two minutes [C].
- Failed and superseded turns are excluded from the window [C].
- Interrupted replies weren't marked as cut off (D-PLAYBACK) [C].

**Root cause [P]:**
- The short window drops the earlier explanation, so she explains again.
- The written-report, text-workspace persona invites structured "here is what Power means" answers.
- No voice rule distinguishes a follow-up from a request for analysis.

**Proposed correction:**
- **Talk window:** raise it to about 24 turns / 16,000 characters. That is about +1.5–3k tokens per call, roughly +US$0.003 per turn, within the 108,000 allowance.
- **Voice addendum rules (F2):** answer the question first; follow-ups get follow-up-sized answers; definitions only when asked or new.
- **Conversation state note:** add a short application-generated line, for example "already explained this session: Power, Tempo" (deterministic, from tool use in the window), so she can tell what's been covered.

**Kind of change:** configuration constant plus prompt. Offline tests cover window assembly, the explained-concepts note, and token bounds. Live evaluation is needed for subjective naturalness.

### F4: memory across matches and sessions

**Evidence [C]:**
- History is kept per match by design (`Session.threads`, one thread per fixture).
- The prompt **forbids** cross-match carry-over: "You talk with the owner about one match at a time… Never carry facts, numbers or conclusions from another match into it; if the owner asks about a different match, say so and suggest switching."
- After the switch, the Leeds thread started at `history: 0`.
- The session does hold every thread loaded for the research week, but only the **count** of other matches reaches the model (`recent_matches_discussed`).

**Root cause [C]:** a deliberate CP9.6 isolation rule, now in conflict with the co-presenter goal.

**The three layers the owner distinguishes:**

1. **Active match context:** unchanged. Tools, numbers and the analysis run only on the selected match.
2. **Session-wide continuity (priority):**
   - Add a fenced, deterministic "earlier discussion" block: the last few exchanges of each other match discussed in this session or research week, taken from the saved records already loaded, with heard-only text for interrupted replies.
   - Capped at about 2,000 characters per match and 2–3 matches.
   - Labelled with the match name and "earlier discussion — not current analysis; don't use its numbers for the current match unless the owner asks to compare".
   - Rewrite the one-match rule to allow recalling and comparing, while keeping numbers attributed.
   - No new service, no summarisation call, no vector store.
3. **Historical recall across weeks:** saved conversation is kept **for the current research week only** (retention decision P9-CP96-WEEKLY). Cross-week recall needs a retention and privacy decision first, then a design: for example, owner-approved per-match "takeaways" kept longer. **Not proposed now.** Within the week it is already covered by layer 2.

**Kind of change:** prompt plus engine input assembly. No migration.

**Offline tests:**
- after A then B, asking about A gives the model A's earlier exchange, labelled;
- B's tools and research context stay B's;
- the input never contains A's figures in B's match context;
- caps hold;
- ownership and week boundaries are respected.

**Live evaluation needed:** recall quality.

### F5: spoken numbers

**Evidence:**
- The shaper keeps labels when the written reply has them. "Home: 54.7%" becomes "Home: 54 point 7 percent" [C, offline check].
- The heard sequence "54.7, 23.8, 21.6" therefore came from the **reply wording**: a compact written form such as "home/draw/away: 54.7%, 23.8%, 21.6%", natural in the text-workspace persona [P].
- Spoken numbers are not rounded: "point 7 percent" every time [C].

**Proposed correction:**
- **Voice addendum:** every number spoken with what it refers to ("Brentford at about 55% to win, the draw at 24%, Newcastle at 22%"), one decimal only when the difference matters.
- **Deterministic spoken rounding in the shaper:** percentages to whole numbers; Power and Tempo scores to whole numbers; odds to two decimals. Tool values and on-screen text stay exact; no calculation changes. Tests check that rounding never alters a value's meaning: no ties invented between different values, signs and ranges preserved.

**Kind of change:** prompt plus shaper code. Offline tests cover the shaper table and an "unlabelled sequence" lint in tests.

### F6: one conversation panel

**Current state [C]:**
- Typed messages appear in the Dash conversation, rendered from saved history.
- Talk shows a separate "live captions" box below the controls.
- Final voice replies reach the conversation only after the hold (and late, per D-PLAYBACK).

**Proposed smallest robust design:**
- **Live bubbles in the conversation:**
  - Move the live area **into the conversation panel**, directly under the transcript, as bubbles styled exactly like Chat's (`lucy-msg owner` / `lucy-msg lucy`).
  - Your words appear provisionally (dimmed), then settle; Lucy's grow in step with her voice.
- **Final messages:** when the saved exchange arrives, the transcript re-renders from history and that exchange's live bubbles are removed. There is no duplication, as now.
- **Interrupted replies:** the live bubble keeps only what was heard, then gives way to the saved reply with the "interrupted here" record. The policy is unchanged.
- **What goes:** remove the separate caption box.
- **What stays:**
  - the Talk controls (Start, Mute, Stop, End), which become a compact control bar;
  - every caption safeguard: page memory only, own room and identities only, cleared at End, nothing stored.
- **Why this way:** a separate container, rather than injecting nodes into Dash's React-managed transcript, avoids reconciliation conflicts.

**Dependency:** D-PLAYBACK must be fixed first.

**Offline tests:** extend the existing browser test (bubbles in the panel, order with typed messages, no duplicates, interrupted case, End clears). Live evaluation needed for look and feel.

### F7: the orb and state feedback

**Current state [C]:** the Talk orb is static. `lucy_talk.js` updates only the text line, the `checking` state is never published, and failures aren't distinguished.

**Proposed design:** orb classes driven by the actual lifecycle (F1(d)).

| State | Behaviour |
|---|---|
| Idle | Dim, still |
| Listening | Soft breathing |
| Hearing you (voice activity) | Ripple |
| Thinking / checking | Slow rotating ring; distinct tint for a tool round |
| Speaking | Pulse; driven by the existing audio level meter where available, otherwise a steady pulse |
| Muted | Grey with a slash |
| Interrupted | Brief contraction |
| Problem | Amber, still; message text |
| Offline | Grey |

- **Animation stops** whenever the turn has failed or finished. It never implies progress.
- **Reduced motion:** `prefers-reduced-motion` replaces animation with colour and text changes only.
- **Labels:** the state text stays as the accessible label (`aria-live`).
- **Scope:** CSS and the page script only. The CP9.9 presenter view can reuse the same state feed, without its full implementation now.

**Offline tests:** a browser test that each state sets the right class and that reduced motion removes animation.

## 4. Is the shared engine still right for natural conversation?

**Yes.** One engine keeps the tools, limits, reservations, history and safeguards identical across Chat and Talk, and none of the failures above come from sharing it.

What is wrong is the **prompt structure** and some **voice-path mechanics**:
- a persona too thin and placed after 16k characters of rules;
- no mode layer;
- a short window;
- a cross-match prohibition;
- playback tracking and state.

The proposed structure:

1. **Lucy (v1.0)** + **private owner profile**
2. **Mode layer:** Chat (written style) or Talk (voice addendum)
3. Discussion guidance and workspace rules, **unchanged in substance** (the cross-match rule reworded for F4)
4. The context block: match in context, earlier-discussion block (F4), explained-concepts note (F3), then the conversation window.

The prompt prefix is stable, so it stays cached.

## 5. Proposed sequence

Inclusive estimates; offline first.

| Step | Content | Kind | Est. | Offline acceptance |
|---|---|---|---|---|
| R1 | D-PLAYBACK, D-STATE, F1(b)–(d) lifecycle and merge policy | Code | 6–9 h | LiveKit-ordering stand-in; overlap sequences; never-stuck state; held replies released on the real event; C5 measures populated |
| R2 | F2 persona v1.0 + owner profile + Talk voice addendum; F5 labelled and rounded speech; F3 window and explained-concepts note | Prompt, constant, shaper | 6–9 h | Prompt assembly per mode; safety-rule snapshot; token bounds; shaper rounding table; C3L/CP9.7 behaviour suites unchanged |
| R3 | F4 session-wide continuity (within the research week) | Prompt, engine input | 4–6 h | Isolation and recall tests; caps; ownership/week boundaries |
| R4 | F6 unified panel, F7 orb states | Page, CSS | 5–8 h | Browser tests incl. reduced motion |
| R5 | Regression (Lucy, CP9.x, research; PostgreSQL), mutation checks, report | — | 2–3 h | — |
| P | Optional text-only persona preview (a few Chat turns), if authorised | Paid, cents | 0.5 h | Owner impression |
| L | Next live Talk evaluation | Paid | — | Owner checklist |

| Scope | Remaining (indicative, inclusive) |
|---|---|
| Before the next live evaluation | **23–35 h** |
| CP9.8 (Gate L1 re-run and acceptance, then Stage C latency and interruption tuning, Stage D research by voice, keyterms and verbal confirmation, Stage F closure with integrated CI) | **45–70 h** |
| Phase 9 | **90–140 h** |

**Outside these steps (Stage C, owner decisions):**
- **Reasoning effort:** the engine median of 3.9 s per single call is the largest measured delay. A lower reasoning setting for Talk's ordinary turns is a configuration and quality decision.
- **Earlier acknowledgements.**
- **Endpointing tuning:** once server timings exist.
- **LiveKit region:** Brazil today; a project setting.

**Budget for the next live evaluation:**
- The programme has **US$0.784278** left, so a US$2.50 session does not fit.
- At this run's rates (about US$0.10 per Talk minute), US$0.75 is about 7 minutes.
- **Options for the owner (none taken here):**
  - a short targeted session under the remaining programme;
  - or a programme decision before a full one.
- The month is US$0.40 below the US$16 review point.

**Separating offline from live:**
- **Offline-verifiable:** D-PLAYBACK, D-STATE, merge policy, prompt assembly and safety retention, rounding, the window, continuity mechanics, panel and orb behaviour.
- **Needs subjective owner testing:**
  - the personality and rapport;
  - naturalness and repetition in practice;
  - recall quality;
  - latency feel;
  - recognition accuracy (the 90% item stays open);
  - the look of the panel and orb.

## 6. Defects versus refinements

| Item | Classification |
|---|---|
| D-PLAYBACK, D-STATE | Confirmed defects |
| F1 overlap handling | Confirmed mechanism, probable sequence (to confirm from the timeline); design gap in the D7 policy before audio |
| F2 | Confirmed regression from the approved specification and the prototype |
| F3 | Probable (window, persona); refinement |
| F4 | Confirmed by design (isolation rule); product change |
| F5 | Probable (wording); refinement plus small code |
| F6, F7 | Product refinements |
| `selection_value` invalid arguments | Minor; probable tool-schema clarity issue, for R2 |

## 7. Unchanged and preserved

Every financial limit and safeguard is unchanged:
- US$6.50 programme, US$2.50 intended cap, US$3 session maximum, US$16 review point, US$20 ceiling;
- US$0.30 reservation and 108,000 tokens;
- 108 lookups a day; Talk 45 and Chat 30 on one count;
- prices and ×1.25;
- reservation, settlement and unknown-usage accounting.

The other safeguards are also unchanged:
- ownership and authority, read-only portfolio, explicit approvals;
- deterministic analytics, fixture isolation of analysis, provenance;
- privacy: ephemeral captions, no audio stored.

Gate L1 and CP9.8 are not accepted.

## 8. Not done

- No code, prompt, configuration, dependency or migration change.
- No paid call, live session or CI.
- Nothing pushed.

## 9. Requested owner evidence (read-only, no cost)

1. **The session's timeline file.** Content-free: event names, codes and timings, no words. On the Mac: `~/Diski9-Phase9-eval/lucy-live/`, the timeline beside `session-20261216T125328Z.json`. It would confirm parts of the F1 sequence: interrupts, Stop presses, turn results and audible onsets. *(Corrected: it does not contain utterance kinds or context, because of D-TIMELINE.)*
2. **Optionally,** whether the owner is willing to share the saved Lucy replies of this session (conversation text) for a wording review of F2, F3 and F5. They are private content, so only if the owner chooses.
3. **Provider figures** for both live sessions today, for cash reconciliation.
