# Diski 9 Phase 9 — CP9.8 Stage A: Lucy Voice Integration

> **Status: ACCEPTED (owner, 15 Dec 2026; P9-CP98-A-ACCEPT).** Reviewed by ChatGPT; the owner agreed with all of its recommendations, including D4 (verbal confirmation of bounded paid analytical requests) and D5 (weekly retention of spoken conversation records). Accepted subject to the refinements in the Stage B authorisation (P9-CP98-B-AUTH), which take precedence where they refine this report. In particular: the five-minute voice reservation in §9.3 is **superseded** (D6 correction, P9-CP98-D6); the reduced Talk output limit in §7.3 (C1) is **not adopted** (D3); a contextual acknowledgement does not close the first-audio exception (D2). This report is kept as accepted, with its original text below.


## Architectural investigation, readiness assessment and development plan

- **Date:** 15 December 2026
- **Prepared by:** Claude Code, for independent review by ChatGPT and owner approval
- **Authorisation:** investigation and design only. No tracked file was changed, nothing was committed or pushed, no CI was run, and no provider, API-Football or database write occurred.
- **Offline analysis performed:** read-only inspection of the repository and records. One offline token measurement script, kept in the session scratchpad and not the repository, reused the CP9.7 Stage 4A capacity test world. It used a temporary SQLite demo store and no network.

**Evidence labels used throughout:**
- **[V]** verified in this investigation, in code or in an authoritative record (file reference given);
- **[R]** a recommendation;
- **[A]** an assumption or unverified point, including all provider prices and behaviour not re-checked today.

---

## 1. Verified baseline

| Item | Expected | Found | Status |
|---|---|---|---|
| Repository and branch | Rebel1124/diski9, `feature/phase-9-lucy` | Same; working tree clean | [V] |
| HEAD | `881a341` | `881a341`, identical to `origin/feature/phase-9-lucy` (checked with `git ls-remote`) | [V] |
| Final CP9.7 application code | `eb82ac9` | `src/` at `a35088b` (the CI 245 commit) is byte-identical to `eb82ac9`; no `src/` change since | [V] |
| CI 245 | 6,401 passed, 0 failed or errored, 4 skipped | As recorded in the closure record; not re-run (CI is not authorised) | [V] record |
| App migration head | `app_0016` | `migrations_app/versions/app_0016_your_view_applications.py` is the latest | [V] |
| Football schema | 0005 | `0005_fixture_versions.py` | [V] |
| `main` | `801c125` | `801c125` (no merge) | [V] |
| CP9.5, C3, CP9.6, CP9.7 | Closed | P9-CP96-COMPLETE and P9-CP97-CLOSED are in `phase9_decisions.md`; the design record §9.4 carries the closure note | [V] |
| Financial limits | Ceiling $20, review point $16 | `budget.APPLICATION_CEILING_USD = 20` (fail-closed `require_authorised_ceiling`) and `MONTHLY_REVIEW_POINT_USD = 16` (`match_research/budget.py:74-103`). Programme maximum $5.5675 and session cap $3 are in P9-CP97-4C-ACCEPT | [V] |
| Ledger balances | — | Not refreshed. The R2 figures (month to date $12.798576) are historical and not a current balance | [A] |

**Discrepancies.** None in the baseline itself. Two related findings need owner attention:

1. **Conversation model configuration differs from the spike's accepted configuration [V].**
   - The production `OpenAIConversationModel` (`lucy/model.py:126-150`) sends `model=gpt-6.2-sol`, `store=False` and `max_output_tokens=700`. It sends no `reasoning` and no `service_tier`, so the provider defaults apply.
   - The spike's accepted configuration (P9-CP91B-CLOSE) was reasoning `low`, Standard tier and 600 output tokens.
   - I found no record of a decision to change this. The provider's default reasoning effort for this model is unverified **[A]**. It matters for latency (section 8) and cost.
   - This is reported, not changed. It is decision D9.
2. **The spike assessment agent reported no `.venv`.** That applies to `spikes/lucy/` only. The main worktree has its `.venv`, and the measurements below used it.

---

## 2. The existing voice spike and reusable infrastructure

### 2.1 What exists [V]

**Spike (`spikes/lucy/`, frozen at `a48a1e1`).**
- Built on LiveKit Agents 1.9.1 `AgentSession`, with:
  - Deepgram `nova-3` (`mip_opt_out=True`, `smart_format`, `football-v2` keyterms, 98 terms plus the owner's name, cap 100);
  - the LiveKit OpenAI Responses plugin (`gpt-6.2-sol`, `store=False`, reasoning low, Standard tier, 600 tokens);
  - Cartesia `sonic-3.6`, with the voice read from configuration (Anele – Bright Presenter `072d954b-…`);
  - local Silero VAD, the local `MultilingualModel` turn detector and `vad` interruption mode, with `record=False`;
  - `user_away_timeout=600` and `MAX_SESSION_S=3600`.
- Tools are owned by LiveKit's LLM. The LLM can start research itself (`start_research`) and supplies its own acknowledgement line, which is spoken with `session.say`.
- Background completion announcements wait up to 45 s for a conversational gap. Progress is spoken at 60 s and 120 s.
- It keeps its own file-locked JSON budget ledger, which meters:
  - OpenAI tokens, including interrupted replies charged conservatively;
  - Deepgram audio seconds, including the keyterm add-on;
  - Cartesia characters, counted in `tts_node`;
  - LiveKit minutes, tracked at $0.
- A content-free metrics allowlist logs end-of-utterance, LLM time to first token, TTS time to first byte, end-to-end, server first audio and server interruption. The browser measures audio energy for turn and barge-in.
- A `privacy_log` monkey-patch redacts `lk.pii.*` and other content.
- `token_server.py` is localhost-only, with a fixed identity, unsigned metadata and `can_publish=True`.

**Production Lucy (`src/diski9/lucy/`, CP9.6-F to CP9.7).**
- **Does not use `AgentSession`.** `worker.py` connects with `SUBSCRIBE_NONE`. It receives `lk.chat` text streams through its own `TextBridge` and replies on `lucy.reply` (JSON).
- Each message runs `TextHandler.on_text` → `engine.run_turn`, which is:
  - one `usage_v2` reservation per turn ($0.19, under the per-owner ledger lock);
  - at most 4 model calls and 6 tool calls;
  - a 60 s turn deadline;
  - a 21-tool registry;
  - settlement on reported usage × 1.25.
- The model client is the application's own `OpenAIConversationModel`, **non-streaming** with a 45 s per-call timeout.
- Weekly conversation history, recovery of charged but unsaved replies, signed action cards, duplicate-send protection and one turn at a time per room all live there.
- Research is started **only** from the research panel (`ResearchDesk.start(confirmed=True)` on a daemon thread). The model is told that only the owner starts research (`registry.py:360`, `assistant.py:107`).
- **Token (`web.py:215-241`):** `can_publish=False` (data only), HMAC-signed handoff metadata, `SESSION_TTL_S=600`, and the worker dispatched with that metadata.
- **The handoff expires after 10 minutes and the worker then refuses every message (`worker.py:279-289`, `web.py:124`).** The browser renews by dropping the room when idle (`lucy_live.js:129-151`). That is invisible in text, but **incompatible with a continuous voice session**.
- **Entitlements already exist:** `lucy.voice` is seeded in `app_0001` and is an owner feature (`backend/auth/privileged.py:30`).

### 2.2 Reuse assessment [R]

**Reuse as is (production):**
- the turn engine, registry, tools and limits;
- reservations and settlement;
- the collaborative judgement services, current assessment, acceptance, Your View and portfolio services;
- signed action cards, session store and weekly history, unsaved recovery and duplicate protection;
- entitlement checks;
- the worker's spawn-safety guard (the CP9.6-F respawn-loop lesson).

**Reuse from the spike, adapted:**
- the plugin choices and parameters (STT, TTS, VAD, turn detector, interruption mode, `record=False`);
- `tts_node` character metering;
- the conservative charge for interrupted replies, as a principle;
- the content-free metrics allowlist and dual instrumentation;
- the acknowledgement lifecycle, gap-aware announcements and quiet-gated progress;
- `football-v2` as the static keyterm base;
- the Talk/Chat RPC toggle;
- the redaction rules.

**Replace:**

| Spike component | Replacement |
|---|---|
| The LLM owning the tools | Production engine |
| The LLM-startable `start_research` | Confirmed research start, section 6 |
| The JSON budget ledger | The application ledger |
| The `http.server` token server | The production `/lucy/session` route |
| Monkey-patched `Logger.callHandlers` | A logging filter |
| Private `_to_deepgram_url` patch | A configuration assertion plus Deepgram's request log |
| Deprecated `metrics_collected` handlers | `ChatMessage.metrics` and session events |
| Browser energy-detector code | Kept as development tooling only |

**Deprecations [V]:**
- `livekit.plugins.turn_detector` is deprecated in 1.9.1. The spike suppresses the warning (`spikes/lucy/pytest.ini`).
- `metrics_collected` is deprecated.
- The two optional `livekit-api` tests skipped in CI 245 are unchanged.

---

## 3. Gap analysis against the CP9.8 vision

| Capability | Today | Gap |
|---|---|---|
| Speech in and out | Spike only | Production audio path, mic grant, worker audio subscription |
| One analytical system across text and voice | Text engine complete | Voice must call the **same** engine; the spike's separate LLM and tools must not come across |
| Session longer than 10 min | Not possible (handoff expiry) | In-session renewal without dropping the room |
| Natural turn-taking and barge-in | Spike defaults only | Barge-in policy that respects paid in-flight calls; cancel semantics; state indicators |
| Low first-audio latency | Spike Run 4: server 4.3189 s, browser 6.3998 s (target ≈2 s) | Production is **non-streaming with up to 4 calls**, so it is likely slower than the spike. Needs streaming, acknowledgements and configuration (section 8) |
| Voice-requested research (P9-CLAR-1; CP9.6 deferred to CP9.8) | Button only; model told not to start research | Voice request → fixture resolution → confirmation → the same `investigate` |
| Acknowledgements and completion announcements | Spike only; production has none | Port to the production worker |
| Reassessment, acceptance, Your View by voice | Text cards (click) | Cards stay visual; voice references them; no new voice write path |
| Portfolio review and Power and Tempo | Available (21 tools; `team_ratings`, `ratings_discussion.py`) | **No functional gap.** Spoken delivery only |
| Voice cost accounting | Outside the ledger | Deepgram, Cartesia and LiveKit units in the application ledger; voice runaway guard |
| Keyterms | Static, alphabetical, truncated at 100 | Dynamic prioritised list |
| Microphone validation | 55/58 on the MacBook microphone | Retest on the production/YouTube microphone at ≥ 90 % |
| Spoken presentation | Replies written for the screen (700-token cap) | Spoken shaping without new prompt tokens (section 7) |

---

## 4. Recommended target architecture [R]

**Recommendation: one worker, one room, one engine. Talk is an audio mode of the existing production session, implemented with a LiveKit `AgentSession` used only for audio I/O, whose `llm_node` delegates to the existing `TextHandler`/`engine.run_turn`.**

```
Browser (Dash Lucy pane)                LiveKit Cloud (transport only, no egress)
 mic track (Talk only) ───────────────► room per session ◄──── outbound WS ──┐
 lk.chat text, lucy.reply JSON, cards ◄──────────────────────────────────────┤
                                                                            │
Diski 9 web: POST /lucy/session (+ lucy.voice for Talk)     Lucy worker (local process)
  POST /lucy/session/renew (new)                              AgentSession (Talk only):
  card confirmations, Your View Apply,                         Deepgram STT → [llm_node → TextHandler
  research start (existing paths)                              → engine.run_turn] → speech shaper
                                                               → Cartesia TTS; Silero VAD;
                                                               turn detector
                                                              TextBridge (Chat, and Talk's text)
                                                              Voice meter → application ledger
```

**Component responsibilities:**
- **Web process.** Unchanged ownership of every consequential action: card confirmations, Your View Apply, research start, acceptance. It adds:
  - the voice entitlement on token minting (`can_publish_sources=[microphone]` only with `lucy.voice`);
  - a renewal endpoint that returns fresh signed metadata for the **same** user, session and room.
- **Worker.**
  - `TextHandler` stays the single turn path.
  - Talk adds an `AgentSession` whose `llm_node` waits for `on_text` (in a thread, under the existing room lock) and returns the reply text. STT, TTS, VAD and turn detection belong to LiveKit.
  - The same `lucy.reply` JSON (cards, scenario, your_view, lookup id, saved flag) is published for every voice turn, so the screen is identical whichever way the owner spoke or typed.
- **Engine.** Unchanged limits and safeguards. Two additions:
  - an optional streaming callback for the reply call (section 8);
  - a cancel-before-next-dispatch hook, which already exists (`CancelToken`, `commit_dispatch`).
- **Assistant configuration.** Keeps Lucy's persona, voice id and keyterm base per assistant, so Jenkins later means a configuration entry, voice and entitlement. No Jenkins work in CP9.8.

**Alternatives rejected:**
- **(a) The spike pattern** (LiveKit's LLM plugin owns tools and the prompt). It duplicates the engine and bypasses the turn reservation, the 4/6 limits, the registry rules and cards. This is the parallel analytical engine the brief forbids.
- **(b) A bespoke STT/TTS pipeline without `AgentSession`.** It reimplements VAD, turn detection, interruption and transcription sync that LiveKit already provides.
- **(c) Hosted LiveKit agents.** Out of policy: they would need a public authenticated tool endpoint (design §4.3).

**Dependencies [R]:**
- `livekit-agents` stays pinned at 1.9.1 with the `deepgram`, `cartesia` and `silero` plugins added to the `lucy-live` extra, at the versions already verified in the spike.
- The turn detector stays the local model for CP9.8 (D8). No new orchestration framework is introduced.

---

## 5. Voice and text conversation-state design [R]

- **One session object per owner and assistant** (existing `SessionStore`). Chat and Talk are modes of the same room. Switching mode is an RPC (`lucy.set_mode`, as in the spike) that turns audio input and output on or off. The conversation, active fixture, thread, cards and history do not change.
- **Active fixture and portfolio.**
  - The existing `fixture_id` hint applies to both modes.
  - In Talk, the browser's match in context is sent with each mode switch and match change.
  - A spoken reference to another match follows the existing rule: Lucy names the match and asks to switch. She never carries facts across matches.
  - The portfolio is always resolved server-side by the owner tools.
- **Concurrency.**
  - One turn at a time per room (existing lock). A typed message during a spoken turn waits.
  - Duplicate protection applies to voice too. A request id is minted per final utterance, so a retransmitted STT final can never run twice.
  - A new owner utterance during a running turn is handled by the barge-in policy below. It is never a second concurrent turn.
- **Assessment and Your View state.** Always read fresh from the services at the start of each turn, as today. Cards carry their digests and are re-checked server-side when clicked. Stale cards are refused exactly as in text.
- **Reconnect.**
  - A network drop keeps the worker job for a grace period (proposed 2 minutes, design §4.4). The browser rejoins the same room with a renewed token. History is reloaded from the database, as today.
  - A turn that completes while disconnected is persisted. The unsaved-reply recovery covers a failed save.
- **In-session renewal (required).**
  - Before expiry, the browser calls the renew endpoint and sends the new signed metadata to the worker over RPC.
  - The worker accepts it only if `u`, `s` and `a` match the current handoff.
  - The worker refuses speech after expiry with a short spoken notice and stops processing audio, exactly as it refuses text.
- **Interaction states shown on screen:**

  | State | Meaning |
  |---|---|
  | Off | — |
  | Listening | — |
  | Hearing you | Interim words optional, not stored |
  | Thinking | Engine running |
  | Checking … | Named tool, from the existing lookup hints |
  | Speaking | — |
  | Researching | Background |
  | Muted | — |
  | Paused (limit or budget) | — |
  | Unavailable | — |

  The mute control stops audio publishing in the browser. A separate **Stop** control stops Lucy's speech. **End** ends Talk.

**Barge-in policy (decision D7):**
- When the owner speaks over Lucy, speech playback stops at once. This is LiveKit interruption in `vad` mode, the setting accepted in the spike.
- **The underlying operation is treated separately from the speech:**
  - **A model call already in flight is allowed to finish.** It is bounded by the 45 s timeout and the 60 s turn deadline. Its reported usage keeps the accounting exact; hard-cancelling would make the usage unknown and charge the full $0.19 reservation under the existing rule.
  - **No further tool round starts.** The existing `CancelToken` is set, and `commit_dispatch` refuses the next call.
  - **The interrupted reply is persisted** with an "interrupted" marker. Its full text remains on screen, so nothing is lost, but Lucy does not continue speaking it.
  - **The owner's new utterance becomes the next turn.**
- **Background research is never cancelled by barge-in.** Research is cancelled only by the existing explicit Cancel control, or by a clear spoken request that Lucy confirms. The confirmation is a card or button.
- A false interruption (noise, a cough) uses LiveKit's minimum interruption duration. The threshold will be tuned in the live probe; the spike never configured it.

**Spoken versus displayed content (recommendation).**
- **One reply, one conclusion.** The model writes one reply in voice mode. Both the transcript and the speech come from that same text, so the analytical conclusion cannot diverge.
- A **deterministic speech shaper** in code turns screen notation into spoken form:
  - it removes markdown;
  - it speaks odds, percentages, signed adjustments and score lines;
  - it expands abbreviations.

  It **never** changes numbers or wording.
- Detailed tables remain visual. Existing cards and tool-backed panels come from the same tool results, and Lucy can say that the detail is on screen.
- Generating a second "spoken summary" with another model call is **rejected**. It would add a paid call and token load, and risk inconsistency.

---

## 6. Functional integration and authorisation boundaries [R]

| Function | Voice behaviour | Persistent effect | Confirmation |
|---|---|---|---|
| General football, Power and Tempo, Match Lab, market, estimated goals | Same engine and tools | None | — |
| Portfolio review and hypotheticals (≤ 2 replacements) | Same tools; read-only | None | — |
| Fact check (≤ 1 per turn) | Same tool; audible acknowledgement | Ledger only | None (as text) |
| **Research request (P9-CLAR-1)** | Lucy resolves the fixture (asks if ambiguous), states the scope, **reserves US$0.775** and asks to start | Sealed research run (paid) | **D4:** card click (recommended default), or a spoken "yes" to a specific, just-asked prompt |
| Reconsideration (one bounded paid reassessment) | Existing R5 signed action card is offered after the saved reply | Agreement record, paid | **D4** (same rule as research) |
| Accept Lucy's reassessed assessment | Card shown; Lucy says it is on screen | Current assessment | **Click only.** No voice path |
| Your View preview and Apply | Deterministic preview card | Your View | **Click only** (existing Apply) |
| Portfolio changes, submissions | Not available (unchanged) | — | — |
| API-Football | Not reachable (unchanged, A-API) | — | — |

**Research by voice.** The worker gains no ability to start research.
- A new **read-only** registry entry is needed for the model to *propose* research. It is preferably carried in an existing tool's output to avoid schema cost (section 7).
- It returns a signed research-offer card through the existing card mechanism.
- The web process starts the existing `ResearchDesk.start(confirmed=True)`, as the button does today. So it is the same operation, with the same Candidate D limits, State A/B/C gate and seal.
- The acknowledgement ("I'll dig into Brentford–Newcastle; it'll take about a minute and a half") is spoken immediately on confirmation. Completion is announced at the next conversational gap, using the spike's gap-aware logic. A completion is queued and never interrupts the owner.

**Spoken agreement.** Speech never authorises acceptance or a Your View change (brief §7). D4 asks only whether a spoken "yes" may confirm the two *paid analytical requests* (research and reassessment). Those requests change no owner decision, and they are already bounded, reserved and single-flight. The default is the card click.

---

## 7. Prompt and reservation capacity

### 7.1 Measured offline [V]

The CP9.7 Stage 4A busiest supported turn was reproduced exactly: full history window, snapshot, two comparisons and the reply. It used calibrated ratios, the real instructions and all 21 real tool schemas.

| Call | Input tokens | Instructions | Tool schemas | Tool outputs | Other (context, window, message) |
|---|---|---|---|---|---|
| 1 | 11,494 | 4,425 | 3,960 | 0 | 3,108 |
| 2 | 14,869 | 4,425 | 3,960 | 3,343 | 3,140 |
| 3 | 17,455 | 4,425 | 3,960 | 5,835 | 3,234 |
| 4 | 20,148 | 4,425 | 3,960 | 8,329 | 3,433 |
| **Total** | **63,966** | 17,700 | 15,840 | 17,507 | 12,915 |

- Room before the fourth call is **4,182**: 64,000 minus the 16,000 per-call allowance minus 43,818 already used. The total is 34 tokens under 64,000. Both match the CP9.7 record.
- **The static prefix is resent on every call:** instructions are 21,020 characters and tool schemas 15,048 characters. Together they are 8,385 tokens per call, **52 % of the busiest turn**.
- **Sensitivity:**
  - every token added to the static prefix reduces the room before the fourth call by **3** and the busiest total by **4**;
  - the remaining margin to the 4,000 minimum (182) allows **about 60 tokens** of growth (about 285 characters of instructions);
  - the margin to the 64,000 total (34) allows **about 8 tokens**.
- Under the o200k measurement recorded in P9-CP97-4A-RESOLVE (room 6,902), the corresponding growth allowance would be about 967 tokens. Neither tokeniser figure is a guarantee for the live model.

### 7.2 Four distinct capacities

| Capacity | Limit | Voice impact |
|---|---|---|
| Model context window | Far above 20k per call | Not a constraint |
| Per-turn reservation | 64,000 input, 2,400 output, enforced before each call (16,000 per-call allowance) | **The binding constraint** |
| Call and tool limits | 4 calls, 6 tools | Unchanged |
| Financial exposure per turn | $0.19 reserved, settled on usage × 1.25 | Unchanged |

Prompt caching lowers **cost**, but cached input still counts against the reservation (`engine._budget_units`), so it does not create capacity.

### 7.3 Implications and options

- **Voice may not add static prompt content of any material size without breaching a recorded margin.** A voice tool schema is excluded on this ground too: the separate `stored_market` tool cost 396 tokens of room in CP9.7, which is why it was folded into an existing tool.
- Options:

  | Option | What it is | Assessment |
  |---|---|---|
  | **C1 [R]** | Zero-token voice shaping. The speech shaper (code) handles spoken form. Mode-dependent output limits (for example 450 tokens in Talk instead of 700) reduce output, not input. The research-offer signal travels in an existing tool's output | No prompt growth |
  | **C2 [R]** | A voice addendum of **at most about 40 tokens** ("Talk mode: answer in a few short spoken sentences unless asked for more; tables and detail stay on screen") | Fits the 4,000 room margin. Breaches the 34-token total margin on the busiest turn by about 130 tokens, and would need an offset |
  | **C3** | A narrowly scoped, behaviour-neutral consolidation of existing instructions, for example 300–600 tokens of restated passages, validated by the existing behavioural suites | **CP9.7 P9-CP97-4C-ACCEPT barred further consolidation, so this needs a new owner decision (D3)** |
  | **C4** | Raise the reservation or limits | Not recommended. Barred ("the allowance is not to be raised further") |

- In practice, Talk replies are shorter and the history window is character-capped, so voice sessions should use less "other" input than the worst-case test. That is behaviour, not a guarantee, and is not counted as capacity.
- **Recommendation:** C1 now. C2 only together with C3, if the owner approves C3. Add a capacity regression test in Talk mode that fails on **any** static-prefix growth.

---

## 8. Performance investigation and instrumentation plan

### 8.1 Exceptions carried (targets unchanged) [V]

| Measure | Target | Recorded |
|---|---|---|
| Conversational first audio (P9-CP91B-LATENCY-EXCEPTION) | ≈ 2 s | Run 4: server 4.3189 s, browser 6.3998 s, legacy 2.902 s. **Not met** |
| Browser interruption | 0.5 s | 0.8693 s, n = 2. Run 1 worker 0.45 s. **Not met** |
| Research completion | 90 s | Cumulative median ≈ 98.62 s; Run 5 103.58 s. **Not met** |
| Research acknowledgement playout | 2 s | 2.58 s; audibility inconclusive. Lookup acknowledgement 0.59–0.62 s, heard |
| Outlier | — | Run 5 supported-message end-to-end 35.28 s. Unexplained; coincided with overlapping research, lookup and speech scheduling |
| Speech recognition | ≥ 90 % | 55/58 = 94.83 % (MacBook microphone). Production microphone untested |

### 8.2 Why production will start slower than the spike [V/A]

- The spike streamed one LLM call.
- Production waits for complete non-streaming calls, and a tool turn needs two to four of them before any reply text exists.
- Production also sends no explicit reasoning effort (section 1).

**Material risk:** the 2 s target for a *substantive* answer is unlikely to be met on tool-using turns with the current engine. That is an expectation, not a measurement **[A]**. It should be measured early (Stage B gate), before the rest of CP9.8 is built on it.

### 8.3 Latency levers [R]

1. **Stream the reply call.** When a call's first output item is message text, stream its deltas through the shaper to TTS. The engine still applies `incomplete` handling: if the stream ends cut short, Lucy says so and the transcript is marked incomplete. A partial answer is never presented as complete.
2. **Deterministic acknowledgements.** When a turn's first tool call is dispatched, the worker speaks a short varied phrase keyed by tool, for example "Let me pull up your portfolio." It costs no tokens and no model call. The spike's research acknowledgement is spoken at once on confirmation.
3. **Explicit model configuration.** Reasoning `low` and Standard tier, as accepted in the spike, pending D9.
4. **Prompt caching** keeps the static prefix stable, which shortens time to first token. The engine already keeps the tool list unchanged on the final call for this reason.
5. **Endpointing tuning.** LiveKit defaults are min 0.5 s and max 3.0 s, with the local turn detector. To be tuned against false cut-offs in the live probe.
6. **Preemptive generation: not recommended.** Every speculative turn is a paid reserved turn that the runaway guard counts.
7. **Worker warm start.** Prewarm VAD and the turn detector, and open the OpenAI client early.

**Decision D2 (measurement definition).** The 2 s target has always been "first audio". I recommend reporting two figures without relaxing either:
- **first audible response**, which may be a contextual acknowledgement;
- **first substantive answer**, which has no new target. It is measured and reported, and the owner judges it in the rehearsal.

Whether an acknowledgement may satisfy the 2 s target is the owner's decision, not mine.

### 8.4 Instrumentation [R]

- **Content-free timeline per turn, in monotonic milliseconds:**

  | Stage | Marks |
  |---|---|
  | Speech | Owner speech end (VAD); end-of-utterance decision; STT final |
  | Engine | Engine start; each call's dispatch, first byte and completion; each tool's start and end |
  | Speech output | First reply delta; TTS first byte; playout start (agent "speaking") |
  | Interruption | Playback stop |

- **Separation of latency sources:**
  - provider latency comes from call dispatch to first byte;
  - application time is the engine total minus provider and tool time;
  - network latency comes from LiveKit client RTT statistics;
  - speech synthesis is TTS first byte;
  - playout is the gap from the agent "speaking" state to browser audio. The browser energy probe is development only.
- **Migration:** use `ChatMessage.metrics` and session events instead of the deprecated `metrics_collected`. Reuse the spike's allowlist logger (keys only, codes only, no text).
- **Tests:**
  - offline timing tests with scripted fake streams;
  - an owner-run live probe per stage with fixed scripts (ordinary turn, tool turn, research request, five interruptions, background completion);
  - medians plus maxima, with every turn above 10 s itemised. That directly addresses the 35.28 s outlier class.
- **Research duration (≈ 98.62 s against 90 s).** Research is a separate operation with its own limits. CP9.8 can only make the wait audible and well managed. It does not change research. The target stays an open exception unless the owner opens a research-latency item.

---

## 9. Financial-control architecture and indicative session cost

### 9.1 Current controls [V]

- The application ceiling is US$20, set explicitly, fail-closed, with a code authority. The review point is US$16.
- Reservation happens before dispatch, and settlement is atomic and idempotent on usage × 1.25. Unknown or abandoned usage is charged conservatively, with no automatic retries.
- The runaway guard counts turns, one reservation each.
- Per-turn $0.19, reassessment $0.085, fact check $0.156, research $0.775.
- **The application price table contains only OpenAI units** (`research_providers/pricing.py:21-26`). Deepgram, Cartesia and LiveKit are not in the ledger.

### 9.2 Indicative 15-minute Talk session [A]

Prices were verified on 2 December 2026 and must be re-verified before use. The Deepgram rate was promotional.

| Provider | Basis | Estimate |
|---|---|---|
| OpenAI conversation | About 20 owner turns (60 % one call, 35 % two calls, 5 % four calls); settled × 1.25 | **$0.50–1.10** (with and without prompt-cache hits) |
| OpenAI reassessment + fact check (if used) | Existing reservations | +$0.10–0.25 |
| OpenAI research (if started) | Run 5 actual $0.267; reserved $0.775 | +$0.35–0.78 |
| Deepgram Nova-3 + keyterms | $0.0061/min × 15 min of streamed audio | **≈ $0.09** |
| Cartesia Sonic | About 5,000 spoken characters; $65/M overage rate | **≈ $0.33** equivalent (Pro plan credits: 100k/month for $5) |
| LiveKit (self-hosted worker, Build) | About 30 WebRTC participant minutes of 5,000 free | $0 (metering limitation open) |
| **Total** | | **≈ $0.9–1.5 without research; ≈ $1.3–2.6 with research** |

**Consequences:**
- A session fits the existing $3 evaluation session cap.
- Against the $20 monthly ceiling, roughly 7–15 such sessions a month leave no room for other Lucy use.
- **At the R2 month-to-date of $12.80 (unrefreshed), about $7 remains for December**, which is enough for only a few live probes before the monthly reset on 1 January. Live CP9.8 testing therefore needs a refreshed ledger and a budget plan. No increase is proposed.

### 9.3 Proposed voice cost control [R] (decision D6)

- **Extend the price table** with `deepgram_audio_seconds`, `cartesia_characters` and `livekit_participant_minutes` ($0, tracked). This changes `PRICING_VERSION`.
- **New ledger activity `voice`.** It is a code-level activity list; no database check constraint was found, so probably no migration is needed **[A]**, to be confirmed in Stage B.
- **Block reservations.**
  - A Talk session reserves one 5-minute block, about $0.05 × 1.25, before audio is enabled, and settles it on measured seconds and characters.
  - The next block is reserved before the previous one is exhausted.
  - A refused reservation stops Talk with a spoken notice; Chat still works.
  - Measurement points are the STT audio duration (Deepgram metrics) and the characters actually sent to Cartesia (`tts_node`), as in the spike.
- **One ceiling.** Voice spend counts against the single US$20 application ceiling. Cartesia is counted at the overage-equivalent rate even when plan credits cover it, which is conservative. The alternative is a separate voice sub-budget; I do not recommend it as simplest.
- **Voice runaway guard.**
  - session maximum 60 minutes (design §10.1) and idle end 10 minutes, unchanged;
  - one Talk session per owner;
  - maximum spoken characters per reply;
  - one Talk session concurrently per worker, with LiveKit Build's built-in cap of 5 as the provider backstop;
  - reconnects reuse the session's open block, never a new one;
  - an abandoned session's block is settled from the meter, or in full if the meter is lost.
- **Provider-side backstops [V record, A current state]:**
  - OpenAI: the $25 project budget; hard enforcement still not established;
  - Deepgram: 402 when credit is exhausted, **only with no card on file**;
  - Cartesia: overages off, which blocks at the credit limit;
  - LiveKit Build: hard cap.

  These are backstops. The application ceiling is the enforceable control.

---

## 10. Privacy, security and resilience

### 10.1 Status

| Item | Status |
|---|---|
| OpenAI `store=false` | **[V]** in the production model client |
| Deepgram `mip_opt_out=true` | **[V]** in spike code; to be set and asserted in production configuration |
| Cartesia training opt-out (Terms §5.3(c)) | **[A]** owner setting; re-confirm |
| LiveKit recording/egress | **[V]** none in code (`record=False`, no egress); dashboard observability settings **[A]** |
| Raw audio storage | **[V]** none (no audio column, no recording) |
| Transcript storage | Text turns kept for the current week only (`app_0015`). **Voice turns would be stored the same way. This is a change to the "no voice transcripts" statement and is decision D5** |
| Interim transcripts | Not stored, not logged |
| `lk.pii` scrubbing | Spike monkey-patch; replace with a logging filter **[R]** |
| Provider retention, region, contracts | **Open [A]**. OpenAI abuse logs up to 30 days; Cartesia DPA retention; LiveKit EU processing **not established** (spike observed a non-EU region) |
| Commercial use | Cartesia Pro or higher is required before any published content. It is not needed for private CP9.8 testing |

### 10.2 Minimum security requirements inside CP9.8 [R]

These are not deferred to CP9.10:
1. The mic publish grant only with `lucy.voice`, checked server-side. Tokens grant the microphone source only and no camera or screen.
2. The worker subscribes only to the microphone track of the participant named in the signed handoff. Audio from any other participant is ignored.
3. The renewal endpoint binds user, session and room. Expired handoffs stop audio processing.
4. One active Talk session per owner, and a session maximum and idle end enforced in the worker.
5. No credentials in tokens or metadata, and none in logs. Speech text never reaches logs (an existing test pattern, extended to voice).
6. Fail-closed startup: Talk is refused unless the voice configuration, the ceiling and the voice price table are present.

**Remains CP9.10:**
- least-privilege, non-superuser, non-BYPASSRLS connections and effective RLS (P9-CP910-LEAST-PRIV; mandatory before any other user);
- the app-table RLS review;
- month-boundary and late-usage items;
- the provider hard-limit proof;
- failure drills.

Voice does not add a new database access path beyond the existing worker connection **[V]**.

### 10.3 Resilience [R]

| Failure | Behaviour |
|---|---|
| STT failure | "I can't hear you right now". Talk pauses; Chat continues |
| TTS failure | The reply is still shown as text; Lucy announces nothing audibly |
| OpenAI failure | The existing refusal or turn-failure path |
| Worker crash | The browser falls back to "Lucy unavailable" for Talk. History persists; there are no orphaned reservations (existing abandoned-usage sweep) |
| LiveKit loss | Reconnect within the grace period, otherwise the session ends |
| Job lifecycle | Each job registers its cleanup. Voice blocks are settled on shutdown; the existing spawn guard is kept |

---

## 11. Recommended stages and dependencies [R]

**Review of the proposed structure.** A–F is sound, with two changes:
- **E (safeguards) should not be a separate later stage.** Accounting, runaway, privacy logging and failure handling are built into each stage and tested there.
- **The highest risk, latency on the real engine, gets an early live gate.**

| Stage | Scope | Depends on |
|---|---|---|
| **B — Voice foundation** | `AgentSession` audio adapter delegating to `TextHandler`; Talk/Chat mode RPC; token voice grant; in-session renewal; worker audio subscription to the named participant; voice price units, block reservation and meter; voice runaway limits; logging filter; supported metrics; Talk UI controls (mic, mute, stop, end, states); speech shaper; deterministic acknowledgements; streaming reply call. **Offline tests throughout.** | D1, D3, D6, D7, D9 |
| **Gate L1 — owner live probe** | One short owner-run session (≤ about $0.50 programme cap, proposed). Measures first audio (both measures), interruption (≥ 10 samples), and tool-turn and long-turn breakdowns. Identifies whether the latency strategy is viable **before** C/D | B accepted; separate paid authorisation; refreshed ledger |
| **C — Conversation management** | Barge-in policy tuning, false-interruption handling, queued completion announcements, research acknowledgement and progress, topic and match switching by voice, reconnect grace, endpointing tuning | L1 |
| **D — Functional voice integration** | Research offer and confirmation (D4), reassessment offer by voice, cards referenced in speech, portfolio and hypotheticals by voice, dynamic prioritised keyterms, production-microphone STT retest (≥ 90 %, unchanged) | C (may overlap) |
| **F — Integrated acceptance and closure** | Owner rehearsal checklist (design §12.1 9.8 criteria plus this plan), privacy verification, financial reconciliation including voice units, one consolidated integrated CI run, closure record | B–D |

This gives four implementation checkpoints and one early live gate. Intermediate commits use `[skip ci]`, with one integrated CI run at F (the established pattern).

---

## 12. Acceptance criteria and test strategy [R]

**B (offline):**
- Every voice turn goes through `engine.run_turn`. This is proven by test, and no LiveKit LLM plugin is imported.
- Limits and reservation are unchanged, and the Talk-mode capacity test shows no static-prefix growth.
- Renewal is accepted only for the same user, session and room. Expired handoffs stop audio.
- Voice units are reserved before audio and settled from the meter, conservatively when the meter is lost.
- The ceiling is refused cleanly and Chat continues.
- No content appears in logs. The full suite passes **without** the voice extras installed.

**L1 (live, owner-run):**
- Both first-audio measures and interruption are reported against the unchanged targets.
- No functional regression.
- Spend within the authorised probe cap, reconciled.

**C:**
- Interruption with at least 10 samples; median and maximum reported against 0.5 s.
- An in-flight call completes and is settled exactly; no further tool runs after barge-in.
- A background completion is announced only in a gap, and never during the owner's speech.
- Match switching keeps facts separate.

**D:**
- A voice research request runs the same operation with the same limits, and the panel updates in all three initiation modes (P9-CLAR-1).
- An ambiguous fixture produces a question.
- No voice path writes acceptance or Your View.
- Portfolio review is read-only.
- STT reaches at least 90 % on the production microphone, with conditions recorded.

**F:**
- An owner rehearsal of a natural 10–15 minute conversation covering research, collaborative reasoning, portfolio, interruption and text/voice switching.
- The acceptance pathway is observed if it arises naturally, never forced.
- The privacy checklist, financial reconciliation (OpenAI and voice units) and integrated CI green.

**Testing:**
- Scripted fake STT, TTS and LLM streams, and an `AgentSession` test harness with no network.
- Live tests are marked, excluded by default and run only by the owner with authorisation.

---

## 13. Effort estimate [R]

These are indicative hours including owner review. They are not measured effort; the time for this Stage A investigation was not measured.

| Stage | Hours |
|---|---|
| B Voice foundation | 10–15 |
| L1 Live probe (prepare, run, analyse) | 2–4 |
| C Conversation management | 7–11 |
| D Functional integration | 6–10 |
| F Acceptance and closure | 5–8 |
| **CP9.8 total** | **30–48** |

**Comparison with the roadmap (Rev17):**
- CP9.8 was 24–40 h. **+6 to +8 h**, mainly because production does not use `AgentSession`, needs in-session renewal and needs streaming. Voice accounting is also new ledger work.
- Remaining Phase 9: 66–108 h becomes **72–116 h**, with CP9.9 22–36 h and CP9.10 20–32 h unchanged.
- The CP9.8 figure is to be reassessed after Gate L1. A poor L1 result could add optimisation work or require an owner decision on the latency exception.

---

## 14. Risks, blockers, assumptions and open questions

| # | Risk or blocker | Severity | Mitigation |
|---|---|---|---|
| R1 | The 2 s first-audio target is not achievable for substantive tool-using answers on the current engine | **High** | Streaming, acknowledgements, explicit low reasoning; measured early at L1; owner decision if still unmet |
| R2 | Zero capacity margin on the busiest turn | **High** | C1 zero-token design; D3; regression test |
| R3 | December budget headroom (about $7 unrefreshed) | Medium | Refresh the ledger; small probe caps; testing may move to January |
| R4 | The deprecated turn detector and `metrics_collected` in 1.9.1 | Medium | Pin for CP9.8; migrate metrics; decide the detector later (D8) |
| R5 | The 10-minute handoff breaks long sessions | Medium | In-session renewal (stage B) |
| R6 | Voice transcript retention changes the privacy statement | Medium | D5 |
| R7 | Production reasoning and tier differ from the accepted spike configuration | Medium | D9 |
| R8 | Interruption with only n = 2 samples | Medium | ≥ 10 samples at L1 and C |
| R9 | Echo from loudspeakers triggers false barge-in, especially in YouTube setups | Medium | Headphones or browser echo cancellation constraints; tested at L1 |
| R10 | LiveKit EU region and provider retention not established | Medium (Beta blocker, not private use) | Carried to CP9.10; owner confirmations |
| R11 | Provider prices unverified since 2 Dec 2026 | Low | Re-verify before the price table is set |
| R12 | Unexplained 35.28 s outlier class | Low–Medium | Per-stage timeline instrumentation |

**Assumptions:**
- `livekit-agents` 1.9.1 supports an `llm_node` override returning engine text, and streaming into TTS. The spike overrode `llm_node` and `tts_node`, which supports this; the exact streaming wiring is to be confirmed offline in Stage B.
- No migration is needed for voice ledger units.
- Prices as of 2 December 2026.
- A self-hosted worker consumes WebRTC participant minutes only.

---

## 15. Owner decisions required before implementation

| ID | Decision | Recommendation |
|---|---|---|
| **D1** | Architecture: `AgentSession` for audio only, with `llm_node` delegating to the existing engine; spike LLM and tools not ported | Approve |
| **D2** | First-audio measurement: report "first audible response" and "first substantive answer" separately. May a contextual acknowledgement satisfy the unchanged ≈ 2 s target? | Owner's call. Targets stay unchanged either way |
| **D3** | Capacity: C1 (zero-token voice shaping) only, or also authorise a narrowly scoped behaviour-neutral instruction consolidation (reopening the CP9.7 "no further consolidation" decision) to allow a ≤ 40-token voice addendum | C1 now; C3 only if verbose spoken replies are seen at L1 |
| **D4** | Confirming paid analytical requests (research, reassessment) in Talk: card click only, or also a spoken "yes" to an explicit just-asked prompt. Acceptance and Your View remain click-only in all cases | Card click as the default; spoken confirmation is optional and owner-decided |
| **D5** | Store recognised final utterances and Lucy's replies as ordinary weekly conversation turns (same retention as text; no audio, no interim transcripts) | Approve. Continuity and the saved-reply rules depend on it |
| **D6** | Voice costs inside the single US$20 ceiling, with block reservations and Cartesia at the overage-equivalent rate | Approve; no limit increase |
| **D7** | Barge-in stops speech at once; an in-flight model call completes for exact accounting; no further tool rounds; research is never cancelled by barge-in | Approve |
| **D8** | Keep the pinned local turn detector (deprecated) for CP9.8; migrate metrics to supported events | Approve; detector replacement as a later decision |
| **D9** | Set the conversation model's reasoning effort `low` and Standard tier explicitly, matching the accepted spike configuration (production currently sends neither) | Approve as configuration alignment, not a model change |
| **D10** | Authorise Stage B (offline implementation, `[skip ci]` commits) | Owner |
| **D11** | Authorise Gate L1 later, separately: paid probe cap, refreshed ledger, December or January timing | Owner, after B |
| **D12** | Logistics for the microphone retest: which microphone and room, and when the Cartesia Pro plan is activated (needed only before publishing) | Owner |

---

## 16. Summary

- The production Lucy is voice-ready in its services, but not in its transport. Voice should be an audio layer, `AgentSession` with STT, TTS, VAD and turn detection, wrapped around the **existing** turn engine, so that text and voice remain one analytical system with every CP9.7 safeguard intact.
- The decisive constraints are latency and prompt capacity:
  - The engine is non-streaming and multi-call, and the spike already missed the 2 s target. Streaming, deterministic acknowledgements and an early live gate are recommended before further investment.
  - The busiest supported turn has effectively no static-prompt headroom (182 tokens against the 4,000 room minimum; 34 against the 64,000 total), so voice must add no prompt tokens unless the owner reopens consolidation.
- Voice costs (Deepgram, Cartesia, LiveKit) should enter the application ledger under the existing US$20 ceiling. Remaining December headroom is small.
- No consequential action gains a voice-only path.

*End of report. Stage A stops here pending ChatGPT review and owner approval.*
