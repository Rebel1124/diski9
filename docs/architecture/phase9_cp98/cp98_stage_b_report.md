# Diski 9 Phase 9 — CP9.8 Stage B: Voice Foundation

> **Accepted (owner, 16 Dec 2026; P9-CP98-B-ACCEPT)** as an offline implementation checkpoint, with the corrections below. Not live-validated; integrated CI outstanding.

> **Amended by the targeted corrections (15 Dec 2026; [`cp98_stage_b_corrections.md`](cp98_stage_b_corrections.md)).** Where this report says 64,000 input tokens and US$0.19 per turn, the owner-approved values are now **108,000 and US$0.30** (P9-CP98-B3-CAPACITY). Limitation 7 (cross-room sessions) is resolved by B1 and limitation 8 (spoken reassessment) by B2. Recognition coverage is now enforced on admitted audio at the dispatch point, synthesis is never retried, and the latency measures are renamed. Stage B had **seven** local commits after `881a341`, not eight. The full-suite run recorded here was not entirely green (2 environment-caused failures, both passing in targeted reruns).

## Implementation and evidence report

- **Date:** 15 December 2026
- **Prepared by:** Claude Code, for independent review by ChatGPT and owner acceptance
- **Status:** implemented and tested offline. **Not owner-accepted.** Not pushed (local commits only, `[skip ci]`).
- **Authority:** the accepted Stage A report ([`cp98_stage_a_report.md`](cp98_stage_a_report.md)) together with the Stage B authorisation (P9-CP98-D1 to D12). Where the authorisation refines Stage A, the authorisation was followed.

**Evidence labels:**
- **[V]** verified offline in this work (test or measurement named);
- **[A]** an assumption or an item that only a live run can settle;
- **[L1]** carried to Gate L1.

**What offline evidence cannot show.** Nothing here shows live provider compatibility, latency, transcription accuracy or conversational naturalness. No provider, LiveKit server, microphone or paid call was used.

---

## 1. Stage A acceptance and decision records

| Record | Change |
|---|---|
| `docs/product/phase9_decisions.md` | New rows: P9-CP98-A-AUTH, P9-CP98-A-ACCEPT, P9-CP98-D1 to D12 (each decision with its refinements), P9-CP98-D10 (Stage B authorisation and boundary), P9-CP98-D11 (Gate L1 conditions) |
| `docs/architecture/phase9_cp98/cp98_stage_a_report.md` | The accepted Stage A report, with an acceptance banner noting the three superseded points: the five-minute reservation (D6), the 450-token Talk limit (D3) and acknowledgement-based closure of the latency exception (D2) |
| `docs/architecture/phase9_lucy_design.md` | CP9.8 status note after the CP9.7 closure note. It amends §4.2 (Talk uses `AgentSession` for audio only, around the existing engine) and §11 (D5 weekly retention of spoken conversation records) |

**Baseline re-verified [V]:**
- start `881a341`, identical to `origin/feature/phase-9-lucy`;
- `src/` at the CI 245 commit identical to `eb82ac9`;
- migration head `app_0016`;
- `main` at `801c125`.

**Commits (local only, not pushed):**

| Commit | Content |
|---|---|
| `5b88f1a` | Stage A acceptance and decisions (documentation) |
| `b89b9e6` | Model configuration, streaming, speech shaping, voice ledger and meter |
| `147ce29` | Talk controller, sessions, renewal, privacy-safe logging |
| `4b6b87f` | Talk adapter, browser controls, `lucy-voice` extra, launcher option |
| `c19bd5c` | Three further tests added after the mutation run (§11) |

This report and the final register row follow in one documentation commit.

---

## 2. Implemented architecture and responsibilities

**One worker, one room, one engine (D1).** Talk is LiveKit audio around the existing turn engine:

```
Browser: lucy_talk.js (Talk only)            Worker job for a signed Talk handoff (voice_worker)
 mic (echo cancel, noise suppression) ──►   AgentSession: Deepgram STT · Silero VAD · local turn
 states  ◄── "lucy.voice" (content-free)      detector · Cartesia TTS · playback / barge-in
 replies ◄── "lucy.reply" (as Chat)           llm = EngineLLM (inert: raises if ever called)
 typed   ──► "lk.chat"  (same room, lock)     llm_node ──► VoiceController.respond
 RPC: set_mode · mute · stop · renew · end        └─► TextBridge.on_voice (room lock)
                                                      └─► TextHandler.on_text ─► engine.run_turn
                                                          (same tools, limits, reservation,
                                                           history, cards as Chat)
                                              tts_node ──► authorised_text(VoiceMeter) ──► TTS
                                              VoiceMeter ──► ledger stt/tts rows (one ceiling)
```

| Component | Responsibility |
|---|---|
| `lucy/engine.py` | Unchanged limits and reservation. New optional Talk parameters: `sink` (streaming), `superseded` (checked before every dispatch and every tool run), `owner_marks` (`voice:spoken`). An interrupted reply is shown to the model as heard (§8) |
| `lucy/model.py` | Explicit D9 configuration. Optional streaming with a `StreamSink`; parsing identical for streamed and unstreamed calls |
| `lucy/speech.py` | Deterministic speech shaping and a chunk-invariant sentence streamer (C1) |
| `lucy/voice.py` | Transport-independent Talk controller. It owns: generations (supersession), selective acknowledgements, duplicate finals, interruption records, mode and mute, limits, interaction states, the D2 latency timeline, and the synthesis gate `authorised_text` |
| `lucy/voice_budget.py` | `VoiceMeter`: recognition blocks and synthesis allowances (§5) |
| `research_providers/voice_pricing.py` | Fail-closed voice price table. No prices are approved, so paid voice is refused |
| `lucy/voice_config.py`, `lucy/keyterms.py` | Talk availability check (switch, `lucy.voice`, approved prices). The accepted provider configuration is recorded as data, with `mip_opt_out` mandatory and the accepted `football-v2` keyterms (98, identical to the spike, tested) |
| `lucy/voice_log.py` | Logging filter: `lk.pii.*` and content attributes redacted; LiveKit loggers at WARNING |
| `lucy/voice_worker.py` | The LiveKit adapter, imported only for a Talk job |
| `lucy/worker.py` | `TextHandler` passes the Talk parameters through and suppresses actionable results of superseded turns. `TextBridge` gains `on_voice`, `record_notice`, `renew` and `talk_allowed`, under its single lock. The entrypoint routes a signed Talk handoff to the adapter; the Chat path is unchanged (`SUBSCRIBE_NONE`) |
| `lucy/web.py` | The Talk session (server-side check; microphone-only grant; handoff bound to room and mode, with a nonce), `POST /lucy/session/renew`, and the Talk client served only when Talk is on. **The Chat handoff and token are byte-for-byte as accepted in CP9.6** |
| `app/lucy_static/lucy_talk.js`, `app/lucy_ui.py`, `style.css` | Talk controls (Start, Mute, Stop speaking, End), the live state line, and in-room renewal. The Talk tab stays a placeholder unless Talk is offered. The text client stays text-only (one routing hook added) |
| `match_research/budget.py`, `lifecycle.py`, `backend/repositories/match_research.py` | A `voice` reservation kind under the existing `stt`/`tts` ledger operations. No migration (§5) |
| `lucy/live_session.py` | `--voice` option, off by default and refused without approved prices. Voice in the reconcile summary |

**Proof that no independent LiveKit LLM or tool path exists [V]:**
- The session's LLM is `EngineLLM`. It raises if asked for a completion.
- The agent has no tools and no instructions.
- No LiveKit LLM plugin is a dependency or is imported anywhere in `src`.
- Preemptive generation is off. A speculative turn would be a paid, reserved turn.
- These are tested in `test_cp98b_voice_worker.py`, together with an end-to-end test: a recognised utterance handed to `llm_node` runs the real `TextHandler` and engine, with one model call, a `conversation` reservation and settlement, and a `voice:spoken` owner turn.

---

## 3. Files changed

35 files, +6,310 / −91 lines (`881a341..c19bd5c`).

| Area | Files | Rationale |
|---|---|---|
| New modules | `lucy/speech.py`, `voice.py`, `voice_budget.py`, `voice_config.py`, `voice_log.py`, `voice_worker.py`, `keyterms.py`, `research_providers/voice_pricing.py` | Voice foundation, kept separate so Chat and the web app never import voice packages (tested in a fresh interpreter) |
| Changed core | `lucy/engine.py`, `lucy/model.py`, `lucy/worker.py`, `lucy/web.py` | Talk parameters that default to the accepted text behaviour; D9 configuration |
| Ledger | `match_research/budget.py`, `match_research/lifecycle.py`, `backend/repositories/match_research.py` | Voice reservations in the one ceiling |
| UI | `app/lucy_ui.py`, `app/lucy_static/lucy_talk.js` (new), `app/lucy_static/lucy_live.js` (+6 lines), `app/assets/style.css` | Talk controls and states |
| Launcher | `lucy/live_session.py` | `--voice` for Gate L1 |
| Dependencies | `pyproject.toml`, `uv.lock` | `lucy-voice` extra (§4) |
| Tests | 10 new files, 121 tests (§11) | — |
| Documentation | decisions register, design record, Stage A report, this report | — |

---

## 4. Dependency and SDK changes

- **New optional extra `lucy-voice`.** It is not installed by default or in CI. It contains:
  - `livekit-agents==1.9.1`;
  - `livekit-plugins-deepgram`, `-cartesia`, `-silero` and `-turn-detector`, all `==1.9.1`, the versions verified in the spike;
  - `transformers==5.25.1` and `huggingface-hub==2.5.0`. Without these pins the lock would have resolved newer versions (5.27.1 and 2.7.0) than the spike verified; they are pinned under D8 (no stack drift without review).
- **Deliberately not included:** `livekit-plugins-openai`.
- **Existing pins:** none changed. The lock diff only adds packages.
- **No upgrade of the LiveKit stack (D8).**
  - The local turn detector stays. Its deprecation warning (`livekit.plugins.turn_detector` → `livekit.agents.inference.TurnDetector`) is recorded as **open technical debt**.
  - The deprecated `metrics_collected` handlers are not used. Timing comes from the speech handle's chat items (`started_speaking_at`, played text) and the user message's `stopped_speaking_at`, which are the supported per-message metrics.
- **SDK compatibility verified offline [V]** against the installed packages:
  - `AgentSession(preemptive_generation, min_interruption_duration, turn_handling, user_away_timeout)`;
  - `deepgram.STT(mip_opt_out=)`, `cartesia.TTS(voice=)`;
  - `RoomOptions(participant_identity, text_input, close_on_disconnect)`;
  - `RpcInvocationData.caller_identity`, `SpeechHandle.chat_items/interrupted/add_done_callback`, `session.current_speech`, `AgentInput.set_audio_enabled`.

  The session was constructed with the real plugins (stand-in keys, nothing connected). **[A]** The adapter has not run against a LiveKit server.

---

## 5. Corrected voice reservation method (D6)

**Principle.** Exposure is bounded by limits the worker enforces itself, not by averages.

1. **Recognition is bounded by time.**
   - Audio reaches Deepgram only while Talk's audio input is enabled, and the worker enables it only while it holds a **recognition block**. A block is a reservation of 120 s of Deepgram audio, with the LiveKit participant seconds tracked.
   - The next block is reserved 30 s before the current one ends. If that reservation is refused (budget, authorisation, ledger), audio input is disabled when the covered block ends. A stalled worker cannot leave audio uncovered: a late tick stops audio.
   - Audio input is disabled before the session starts. The SDK applies that state when the microphone stream attaches (source verified), so nothing streams before the first block.
2. **Synthesis is bounded by characters.**
   - No text reaches Cartesia unless `authorise_tts` has first covered its characters from an allowance reserved ahead (1,200 characters at a time). This is enforced in `tts_node`, the only path to synthesis: replies, acknowledgements and notices all pass through it.
   - A streamed reply is authorised piece by piece. On the first refusal nothing more is synthesised and a **visual** notice is shown (non-billable).
   - Characters are counted when sent, not when heard, so interrupted synthesis is charged in full.
3. **Settlement.**
   - A block is settled on the whole seconds it ran, rounded up. Muted time is still metered, which is conservative. An allowance is settled on the characters sent.
   - A reservation never settled (a lost meter or crashed worker) is charged in full, once, by the existing abandoned sweep (300 s). Allowances older than 120 s are settled early so they never reach the sweep.
   - The meter lives with the room's job, so a reconnect to the same room reserves nothing new. Settlement is idempotent.
4. **One ceiling.**
   - Voice reservations use the ledger's existing `stt`/`tts` operations (allowed by `app_0013` since CP9.2: **no migration**).
   - They are taken under the per-owner budget lock. While open they count against the single US$20 ceiling together with text turns, research, reassessments and fact checks. At most three can be open per owner.
   - They never use the daily lookup, in-flight or runaway counters that govern text turns.
   - The evaluation session cap is the ceiling set to month-to-date + US$3, so it automatically covers voice with everything else. The same applies to any programme maximum enforced the same way.
5. **Prices fail closed.**
   - `voice_pricing.APPROVED` is `None`. Talk is refused at the session endpoint, in the worker and in the launcher preflight until a reviewed commit sets a table of **verified current** prices.
   - That table records the verification date (refused after 45 days), the source and the plan assumptions.
   - Cartesia is priced at its overage-equivalent rate even when included credits cover it. A zero LiveKit price is accepted only with a verified hard-capped plan allowance.
   - The historical 2 December figures exist only as a labelled test fixture.

**Worked maximum exposures** (at the historical fixture prices, which are **not current**, × 1.25) [V `test_worked_maximum_exposures_at_the_fixture_prices`]:

| Exposure | Bound | US$ |
|---|---|---|
| One recognition block | 120 s × $0.0061/min | 0.015250 |
| One synthesis allowance | 1,200 chars × $65/1M | 0.097500 |
| Most voice reservations open at once | two blocks (rotation overlap) + one allowance | 0.128000 |
| Recognition, whole session | 60-minute session limit | 0.457500 |
| Synthesis, whole session | 20,000-character session limit | 1.625000 |
| Voice, whole session (upper bound) | | 2.082500 |
| A 15-minute session (illustrative) | 900 s recognition + 5,000 chars | ≈ 0.52 |

**Comparison with the rejected Stage A figure.** It reserved US$0.0625 per five minutes in total. The corrected method holds at least US$0.0153 for recognition per 120 s plus a full allowance (US$0.0975) before any synthesis, and the session totals are hard-bounded. Where the recorded average is about US$0.175 per five minutes, this method's maximum is fixed by the limits above.

**Subscriptions, credits and cash.** Plan fees (for example a Cartesia plan) are fixed costs outside the variable-spend ceiling. Included credits are never netted off the ledger. The ledger figure is therefore an upper estimate of marginal cash. **No subscription change was made.**

---

## 6. Authentication renewal and entitlement (4.2)

- **Talk session.** `POST /lucy/session {"mode": "talk"}` checks, on the server:
  - the signed-in, onboarded owner holding `lucy.research` (existing);
  - `LUCY_VOICE_ENABLED=1`;
  - the `lucy.voice` entitlement;
  - approved voice prices.

  Only then is a token minted with `can_publish_sources=["microphone"]`: no camera, no screen share. The handoff is signed with the room (`r`), mode `talk` and a random nonce (`n`). Chat handoffs are unchanged.
- **Microphone source.** The worker's `AgentSession` reads audio only from the participant the handoff names (`participant_identity`). RPCs from any other identity are refused.
- **Renewal.**
  - About 90 s before expiry, the browser calls `POST /lucy/session/renew`. This re-establishes the signed-in owner and re-checks Talk (entitlement, switch, prices). It refuses an expired, forged or foreign handoff, so an expired session is never extended.
  - It returns a handoff for the **same** owner, assistant, session, room and mode, which the browser hands to the worker over RPC.
  - The worker (`accept_renewal`) accepts only a valid handoff that matches all five fields, expires later than the current one and carries an unseen nonce. **Replayed, stale or mismatched renewals are refused.**
- **Expiry or revocation.** When the handoff is no longer valid for Talk, the controller's tick stops Talk: audio input off and the meter settled. Every voice reservation also re-checks the handoff, the owner's current `lucy.voice` entitlement and the research authoriser. Typed turns are refused by the existing handoff check.
- **Why this is not an authentication bypass.**
  - Renewing changes only the application handoff the worker trusts, never LiveKit room membership.
  - Every renewal needs the signed-in owner's live web session and current entitlement.
  - The LiveKit connection alone authorises nothing: turns and voice reservations require a valid handoff.

Tests: `test_cp98b_session_privacy.py` (renewal, replay, stale, foreign, forged, revoked, expired-never-extended, endpoints) and `test_cp98b_talk_browser.py` (renewal in a real browser, same room).

---

## 7. Streaming and interruption semantics

**Streaming integrity (4.1) [V `test_cp98b_model_stream.py`].**
- Text deltas are released to speech **only on a reply-only call** (`tool_choice: none`), where no tool call can follow. On every other call, text is held until the provider's terminal response. The first delta never proves there is no later tool call.
- The provider's terminal response is parsed exactly as an unstreamed one, so validation is unchanged.
- An incomplete, failed, broken or unterminated stream discards what was released, and the existing failure path applies.
- The engine hands the voice layer the **validated** reply. If streamed text disagrees with it, nothing more is spoken, including sentences already queued. The screen shows the authoritative text.
- A superseded stream can never resume speaking.
- Sentence segmentation depends only on the text: a property test over 300 random inputs and chunkings shows identical output, with every digit kept.

**Latency trade-off (disclosed).** Most replies come from a call that could still have chosen a tool, so they are spoken after that call completes; synthesis still streams sentence by sentence. Live streaming of reply text happens only on a turn's final permitted call. This is the fallback the authorisation requires where safe streaming cannot be established. Its effect on first substantive audio is measured at Gate L1. Any change to that call structure (for example a dedicated reply-only call) would add a paid model call per turn and capacity load, so it would be an owner decision, not proposed now.

**Contextual acknowledgements (D2).**
- They are deterministic phrases, and only for tool rounds where a meaningful delay is expected: portfolio, comparison, scenario, outside source, prices. Quick reads get none.
- At most one per turn, never two turns running, never the same phrase twice in a row.
- They are triggered by the streamed function-call announcement, so the acknowledgement does not wait for that model call to complete.
- They do not close or count towards the first-audio exception (§10).

**Interruption (D7) [V `test_cp98b_voice_controller.py`, real-handler test in `test_cp98b_voice_worker.py`]:**
- Playback stops at once. LiveKit does this; it cancels the speech, and the controller supersedes the generation.
- A dispatched paid call is allowed to finish, so its usage is reported and settled exactly. The existing cancel token is **not** used: it would end the wait early and leave the in-flight call's usage unreported.
- No further dispatch and no further tool for the superseded turn. Both checks are tested and mutation-proven (§11).
- The superseded turn's reply is still saved and shown, but **no card, scenario or Your View proposal is offered from it**.
- The new utterance becomes the next turn, waiting for the room lock exactly as a typed message would. There are no concurrent analytical turns; single flight is tested.
- **Interruption-to-next-response latency** includes the remainder of the interrupted call (bounded by the 45 s call timeout; typically one model call). It is recorded per turn (`interrupt_to_next_s`) and is an L1 measure.
- Background research is untouched by barge-in. Research by voice and completion announcements are Stage C/D.
- **Stop** silences the current reply only: the analysis finishes and is shown. This is cancelling speech, not cancelling work.

**Cases tested** (all named in the D7 list):
- interrupting a spoken answer;
- interrupting an acknowledgement (no further dispatch);
- clarifying the question;
- changing the subject;
- a false interruption by noise (recorded, not lost; resuming is Stage C);
- an interrupted reply carrying an action card (no card);
- repeated interruptions (only the last answer spoken);
- interruption during a provider failure (nothing stale spoken);
- interruption near the ceiling (synthesis stops; visual notice);
- a new utterance while thinking, with no interrupt event;
- mode switch during a turn and during playback;
- typed and spoken input together (one lock);
- renewal during an active turn;
- duplicate STT finals (segment id and same words within 3 s);
- budget refusal during active audio (Talk paused with a visual notice).

---

## 8. Conversation retention and privacy (D5, 4.4)

- **What is stored.** Final recognised utterances and Lucy's final replies are stored as ordinary weekly conversation turns (`app_0015`, unchanged retention, ownership and deletion). Owner turns carry the mark `voice:spoken`.
- **Interruption records.** An interrupted reply is followed by a notice turn ("Lucy was interrupted here…") carrying `voice:heard:<n>`: the reply characters delivered audibly, mapped from LiveKit's played transcript, approximate within a sentence.
- **What the model sees of an interrupted reply.** Only the heard part plus a short marker. This is never longer than the reply, so it never grows the turn's input (tested, including on the capacity test).
- **No schema change.** Marks use the existing `checked` array.
- **Not stored, not logged:**
  - raw audio (no recording, `record=False`, no egress);
  - interim transcripts;
  - speech content in logs. The logging filter redacts `lk.pii.*` and content attributes on every root handler and LiveKit logger, and drops LiveKit debug arguments. A whole spoken turn logged at DEBUG contains neither the utterance nor the reply (tested). The latency line is numbers and codes only.
- **No duplicate transcript storage.** LiveKit's live captions go to the owner's room only and are not stored.
- **Still open, not implied by any setting:**
  - provider retention: OpenAI abuse logs, Deepgram, Cartesia (DPA);
  - processing regions (LiveKit EU not established);
  - observability settings;
  - contracts.

  `store=false`, `mip_opt_out=true`, the Cartesia training opt-out and disabled recording do **not** establish zero provider retention.

---

## 9. Prompt and reservation capacity (D3), measured

**Measurement.** Actual production payloads were captured call by call through the real engine, registry, adapter and reservation, for the CP9.7 busiest supported turn (full window, snapshot, two comparisons, reply) [V `test_cp98b_capacity.py`].

| Mode | Per-call input (calibrated) | Room before the 4th call | Total of 64,000 |
|---|---|---|---|
| Text (CP9.7) | 11,494 · 14,869 · 17,455 · 20,148 | 4,182 | 63,966 |
| Talk (streamed, spoken mark) | **identical**, request bodies equal call by call | **4,182** | **63,966** |

- **C1 holds: zero additional prompt tokens.** The only new request fields are configuration (`reasoning`, `service_tier`), which are not input tokens.
- **Dynamic context:**
  - the spoken mark lives in stored metadata, not in model input;
  - an interrupted reply shrinks the model input (tested at heard = 0, 200, 900);
  - recognised utterances are capped like typed messages (`MAX_MESSAGE_CHARS`, 2,000).
- **Limits unchanged and asserted:** 4 calls, 6 tools, 64,000 input, 2,400 output. The output limit stays at 700 (the Talk reduction was not adopted). C3 was not started.

---

## 10. OpenAI configuration alignment (D9) and regression

**Request now sent [V]:** `model=gpt-6.2-sol`, Responses API, `reasoning={"effort": "low"}`, `service_tier="default"` (the SDK's name for the Standard tier), `store=false`, `max_output_tokens=700`.
- Both values are accepted by the installed SDK's own type definitions (`openai==3.62.2`), and asserted.
- Reasoning tokens are counted once, inside `output_tokens`.

**Regression (offline):**

| Run | Result |
|---|---|
| Lucy suites (CP9.5–CP9.7 Lucy, research and model tests) after the change | 1,658 passed, 0 failed |
| Budget, ledger, pricing and settlement suites | 310 passed |
| PostgreSQL settlement, research budget, month boundary and voice ledger | 28 passed |
| Worker, web, session and launcher suites, including the CP9.6 browser journeys | passed |
| **Full suite** | 6,460 passed; 2 environment-caused failures, both passing when corrected (§11) |

These runs cover text behaviour, methodology, collaborative judgement, tool dispatch, reassessment and cards, truncation and incomplete responses, reasoning-token accounting, reservation and settlement, and capacity.

**[L1] Not established offline.** Offline tests use scripted models, so they cannot show that live judgement is unchanged by `reasoning: low`. This is a live validation item for Gate L1 and integrated acceptance.

---

## 11. Offline test results and mutation evidence

**New tests:** 121 in 10 files.

| File | Tests | Scope |
|---|---|---|
| `test_cp98b_model_stream.py` | 21 | D9, streaming integrity, supersession, heard history |
| `test_cp98b_capacity.py` | 5 | Capacity in both modes |
| `test_cp98b_speech.py` | 17 | Shaping and the streaming property tests |
| `test_cp98b_voice_budget.py` | 22 | Prices, blocks, allowances, sweep, one ceiling, concurrency |
| `backend/test_backend_cp98b_voice_ledger.py` | 6 | PostgreSQL, research worker role |
| `test_cp98b_voice_controller.py` | 22 | D7, 4.3, acknowledgements, integrity |
| `test_cp98b_session_privacy.py` | 13 | Talk check, grant, renewal, privacy |
| `test_cp98b_voice_worker.py` | 7 | Engine path, inert LLM, session configuration, isolation, stale results |
| `test_cp98b_talk_browser.py` | 4 | Real browser, client gating, placeholder |
| `test_cp98b_launcher.py` | 4 | Launcher |

**Full offline suite (local, disposable PostgreSQL 16; CI not run):** **6,460 passed, 2 failed, 61 skipped** (6,523 collected; 1 h 11 min). Both failures came from this container's setup, not from Stage B, and both pass once the setup is corrected (35 of 35 in those two files):
- `test_backend_concurrency::test_connection_errors_never_reveal_the_password`. The local test database URL used a Unix socket with the port as a query parameter, which overrides the test's deliberately wrong port, so the connection succeeded. It passes with a TCP URL, as CI uses.
- `test_f2_wsgi_health::test_gunicorn_serves_the_wsgi_entry_point`. Installing the voice extras removed the optional `server` extra (gunicorn) from the local environment. It passes with `--extra server` restored; CI installs it.

**Skips.** 49 need a real Supabase Auth server, 3 a local Supabase harness or schema, 1 the owner's football copy on the Mac, 1 saved research rows, 1 the separate `livekit-api` environment. CI provides Supabase Auth, so these are expected locally. The PostgreSQL tests ran rather than skipped (disposable PostgreSQL 16; CI uses 17). **Integrated CI has not been run** (not authorised).

**Safeguard mutations.** Each deliberately weakens one safeguard; its tests must fail. Run in a separate worktree, restored after each.

| # | Safeguard weakened | Result |
|---|---|---|
| M1 | Text streamed only on reply-only calls | caught |
| M2 | Supersession checked before every dispatch | caught |
| M3 | Supersession checked before every tool | caught |
| M4 | Model told only what was heard | caught |
| M5 | Synthesis covered before dispatch | caught |
| M6 | Audio stops when a block is not renewed | caught |
| M7 | Open voice reservations count against the ceiling | caught (in-memory and PostgreSQL) |
| M8 | Voice rows kept out of text-turn counters | caught |
| M9 | PostgreSQL open-voice query | caught |
| M10 | Renewal accepted once (nonce) | caught |
| M11 | Renewal only for the handoff's owner | caught |
| M12 | Microphone-only grant | caught |
| M13 | Talk requires approved prices | caught |
| M14 | No actionable result from a superseded turn (real handler) | caught |
| M15 | Streamed text must match the validated reply | caught |
| M16 | A new utterance supersedes the running turn | **survived at first.** Every test sent an interrupt event first. A test for a new utterance while Lucy is still thinking, with no interrupt event, was added; now caught |
| M17 | Duplicate STT finals admitted once | **survived at first.** The same-words window masked the segment-id check. A test for a repeated segment id after the window was added; now caught |
| M18 | Speech redacted from logs | caught |
| M19 | Sentence boundaries never split a number | caught |
| M20 | No speculative (paid) generation | caught |
| M21 | An expired Talk handoff is never extended | **survived at first.** The first mutation was weaker than the safeguard (a later field check still refused it). Re-specified to remove the expiry check itself; now caught |

**Final result: 21 of 21 caught.**

---

## 12. Known limitations and remaining risks

1. **No live evidence.** The adapter has not run against LiveKit, Deepgram or Cartesia. Latency, recognition accuracy, echo and barge-in behaviour, and naturalness are all **[L1]**.
2. **Paid voice is refused until prices are approved.** Gate L1 needs a reviewed commit with verified current prices, and the Cartesia plan assumption reconciled. Starter versus Pro is not verified here.
3. **Streaming benefit is limited** to final permitted calls (§7). First substantive audio for one-call replies includes the whole reply generation.
4. **Interruption-to-next-response** includes the interrupted call's remainder, which is single-flight by design. It is measured per turn at L1.
5. **False interruptions are not resumed.** The interrupted reply is recorded as partly heard and shown in full; resuming is Stage C tuning.
6. **Typed messages in a Talk room are answered in text, not spoken.**
7. **Entering Talk from a Chat room opens a new room**, because a Chat token has no microphone grant. Switching Chat↔Talk inside a Talk room is an in-room RPC. The client drops the Chat room when Talk starts. A second browser tab could still hold another room; server-side single active session per owner across rooms is not enforced here **[A]**, so this is recorded for Stage C/CP9.10.
8. **A spoken clear reconsideration request follows the existing text rule** (the CP9.6/CP9.7 signed card starts the one bounded paid reassessment, US$0.085 reserved), now reachable through speech recognition. D4's confirmation of a specific pending action by voice is Stage D. Until then, a misrecognised request could start one bounded reassessment. **Decision requested (§15).**
9. **Deepgram billing granularity** (per second; whether an open connection with no audio is billed) and Cartesia's own text normalisation are assumptions, to be compared at L1 against provider dashboards. LiveKit's default text transforms run after authorisation and only remove characters, so authorised ≥ sent.
10. **Heard-content mapping is approximate** within a sentence. The first-substantive measure uses the release time when the transport does not report the reply's own audio start (labelled in the timeline).
11. **The local turn detector is deprecated in 1.9.1** (open technical debt, D8). Its model files must be present on the Mac (LiveKit `download-files`) before L1.
12. **Speech shaping wording** ("2 point 1 0", "plus 0 point 1 0") is deterministic and value-preserving but may sound mechanical. It is assessed at L1. C1 is not evidence of natural conversation (P9-CP98-D11).
13. **The OpenAI configuration change applies to text turns too.** Live behavioural effect is unverified **[L1]**.

---

## 13. Deviations from the approved design

| Point | What was done | Why |
|---|---|---|
| Stage A §5 "mode switch in the same room" | Chat→Talk opens a Talk room; Talk↔Chat inside it is an RPC | A Chat token has no microphone grant (least privilege) |
| Stage A §9.3 five-minute reservation | Replaced by recognition blocks and pre-dispatch synthesis allowances | D6 correction |
| Stage A §8.3 streaming | Reply text streams only on reply-only calls | Instruction 4.1 fallback |
| Module layout | Talk adapter (`voice_worker.py`) and client (`lucy_talk.js`) are separate files | Keeps the accepted CP9.6 text-only invariants and tests unchanged |
| Ledger identifiers | Voice reservations reuse the `units.lookup_id` key | Shares the existing settlement and sweep logic; no migration |
| Dependencies | `transformers`/`huggingface-hub` pinned to the spike's versions | D8, no drift |

No migration, no reservation or limit change, no financial authority and no change to an accepted safeguard was needed.

---

## 14. Effort

Elapsed effort was not measured and is not estimated after the fact.

| | Hours |
|---|---|
| Stage B, as planned | 10–15 |
| Remaining CP9.8 (unchanged plan) | 20–33 (L1 2–4, Stage C 7–11, Stage D 6–10, Stage F 5–8) |
| Extra before L1 (§15) | +1–2 (price table commit, turn-detector files check, timeline capture in the session record) |
| **CP9.8 total** | **30–48** (unchanged) |
| **Remaining Phase 9** | **72–116** (unchanged) |

To be reassessed after Gate L1.

---

## 15. Proposed Gate L1 (not authorised)

**Prerequisites:**
- Stage B accepted;
- push authorised;
- the ledger and provider balances refreshed on the Mac;
- a reviewed commit approving verified current voice prices, with the Cartesia plan reconciled;
- LiveKit region and observability settings recorded;
- turn-detector model files present;
- the production/YouTube microphone and room confirmed (D12).

**Scope.** One owner-run Talk session of about 10 minutes, about 12 owner utterances, no research:
1. Three ordinary questions (Power and Tempo, a match preview, a follow-up).
2. Two analytical turns (portfolio snapshot; one comparison).
3. Three interruptions:
   - during an answer;
   - during an acknowledgement;
   - a change of subject.
4. Mute and unmute; Stop speaking once.
5. A disagreement and reconsideration in words. No confirmation is required; any reassessment follows the existing rule (limitation 8).
6. Let the session pass about 8.5 minutes so renewal happens in the room.
7. End Talk.

**Measured automatically** (content-free timeline lines; proposal: written into the session record by the launcher, so no screenshots or manual timing):
- the six D2 measures by turn type;
- recognition blocks and allowances against provider dashboards (Deepgram seconds, Cartesia characters, LiveKit minutes);
- reconcile showing no unsettled voice or lookups.

**Owner judgement (short checklist):**
- naturalness;
- response length;
- personality;
- written-chatbot-read-aloud (yes/no, which triggers the C3 proposal);
- interruption and recovery;
- acknowledgement usefulness;
- audibility over speakers versus headphones.

**Acceptance for L1** (evidence for decisions, not closure):
- no functional regression;
- spend within the probe cap and reconciled;
- latency figures reported against the **unchanged** targets;
- any exception kept open, not relaxed.

**Financial requirement** (prices to be re-verified; figures at the historical fixture prices):

| Item | Estimate (US$) |
|---|---|
| Recognition, 600 s | 0.08 |
| Synthesis, about 3,500 characters | 0.28 |
| OpenAI, about 12 turns | 0.30–0.63 (with and without cache) |
| **Total** | **≈ 0.66–0.99** |
| Most reservations open at once | ≈ 0.32 (one turn of 0.19, two blocks, one allowance) |

The indicative **US$0.50 cap does not fit** a 10-minute natural probe. It would fit about 5 minutes and about 6 utterances.

**Recommendation:** an L1 probe cap of **US$1.00**, enforced exactly as the session cap is (ceiling = month-to-date + 1.00, inside the US$3 session cap and the US$20 ceiling, **no increase**). The alternative is two 5-minute probes at US$0.50 each.

**Owner procedure (concise, guarded, macOS zsh, no screenshots):**
```bash
cd ~/Desktop/diski9-p9 && git pull --ff-only && uv sync --extra lucy --extra lucy-live --extra lucy-voice
```
```bash
uv run --no-sync python -m diski9.lucy.live_session preflight --voice
```
```bash
uv run --no-sync python -m diski9.lucy.live_session start --voice
```
Follow the scripted prompts above, then press Ctrl-C.
```bash
uv run --no-sync python -m diski9.lucy.live_session reconcile
```
Send back the reconcile output and the checklist answers. The preflight fails closed until prices are approved and the voice keys and packages are present; it prints names, never values.

**Decisions requested:**
1. The L1 probe cap: US$1.00 (recommended) or 2 × US$0.50.
2. Limitation 8: until Stage D, should a reconsideration request **spoken** in Talk need an on-screen click before the bounded reassessment starts (recommended, conservative), or follow the existing text rule?
3. Approval to prepare the voice price table commit, once the owner supplies verified current prices.
4. Authorisation to push the Stage B commits after independent review.

*End of report. Stage B stops here pending independent review and owner acceptance.*
