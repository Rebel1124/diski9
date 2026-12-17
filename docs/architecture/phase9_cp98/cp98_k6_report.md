# CP9.8: K2/K3 targeted verification, K3 offline acceptance and K6 revised financial configuration

**Consolidated independent review report (17 Dec 2026).** Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**. Everything here is offline: **zero paid activity**. The personality preview is prepared, not started.

**Status vocabulary:** *implemented* (in the code), *tested offline* (automated tests and mutations), *owner-accepted* (recorded owner decision), *live-validated* (never claimed here), *closed*.

## Contents

1. Baseline and local commit inventory
2. C3: expiry clarification and evidence
3. C4: post-publication invalidation evidence
4. Narrow corrections and their tests
5. K3 capacity clarification and remaining limitations
6. Safe private profile setup procedure
7. K3 offline acceptance record
8. K6 implementation and affected enforcement points
9. Authoritative revised financial configuration
10. Programme, monthly and session admission evidence
11. Synthesis allowance enforcement evidence
12. Historical ledger preservation and isolation
13. Tests, mutations and regression results
14. Configuration and deployment scope
15. Remaining provider-side checks
16. Revised full personality preview plan
17. Proposed Chat-only Mac launch procedure and preflight
18. Preview expenditure estimates and remaining programme capacity
19. Updated effort estimates and checkpoint sequence
20. Remaining risks, owner decisions and authorisation boundary

## 1. Baseline and local commit inventory

- **Branch:** `feature/phase-9-lucy`. **Remote (and Mac) baseline:** `15aee2c`. `main` is `801c125`. Migration head `app_0016` (unchanged).
- **All commits are local and unpushed** (no push authorised):

| Commit | Content |
|---|---|
| `713048e`, `14cd77f`, `78c9537` | Gate L1 run 3 diagnostic, review response and timeline reconciliation |
| `dd942ab`, `ab10548` | K1 (accepted offline) |
| `1f9b814`, `8e124f4` | K2 |
| `05c213e` | K2 clarification gate |
| `1d8a39c`, `9d788d4` | K2 closure C1–C4; K2 offline acceptance |
| `31b8a26` | K3 |
| `86bfdde` | **This prompt:** K2/K3 targeted verification (C3 documentation, C4 after publication, profile commands); K2 C4 reopened and closed; K3 accepted offline |
| `95afe23` | **This prompt:** K6 revised financial configuration |
| *(this report's commit)* | Preview plan, settled-ledger preflight for every session, this report |

## 2. C3: expiry clarification and evidence

**Finding: a documentation error, not a code defect.** The closure record said a legitimate delivery is one that voiced "a reply or notice sentence". The code has always counted **reply sentences of the answer only**. Corrected in `cp98_k2_closure.md`.

**The rule, as implemented:**
- **Preparation deadline:** 90 s from admission while nothing of the answer has been voiced. Nothing extends it.
- **Retention window:** once a sentence of *the answer's reply text* is confirmed played (LiveKit's report, or offline completion) by the answer's **newest** attempt, the window is 90 s from that delivery's end.
- **Never refreshes it:** fixed notices (including the 45 s delay notice), acknowledgements, presence lines, Lucy's opening filler ("Let me pull up your portfolio."), progress messages, refused synthesis, empty or cut-before-audio attempts, released-but-unheard sentences, stale reports of older attempts.

**Evidence** (`test_cp98k2_verification`, plus the existing closure tests):

| Requirement | Test |
|---|---|
| Genuine delivery refreshes for exactly 90 s | alive at 89 s, expired at 91 s |
| Notices, acks, presence, progress never refresh; preparation not extended | delay notice voiced and confirmed, two "Lucy?" and a "yeah" played: expired 90 s after admission while the engine still ran |
| Lucy's filler never refreshes | filler played and confirmed: no refresh |
| Refused synthesis never refreshes | meter refusal, then a "played" report: nothing heard, `delivery_exhausted` |
| Released but cut before audio never refreshes | new test |
| Stale reports never refresh | existing closure test |
| Stop and Wait persist | expiry leaves `stop`/`wait` in place |
| Recovery and attempt bounds stay authoritative | 2 / 4 / 90 s unchanged; a refreshed answer with 4 attempts used is exhausted |

**Mutations (5 new, 5 caught):** notices refresh (C3e), Lucy's filler refreshes (C3a), unconfirmed release refreshes (C3c), stale older attempt refreshes (C3d), refused synthesis counted (C3b). The closure's earlier "window never refreshed" mutation still applies.

**Status: C3 accepted (owner) and verified offline; no runtime change.**

## 3. C4: post-publication invalidation evidence

**Question:** when a published actionable result's assumption is explicitly corrected, is it refused **before** any replacement reply exists?

**What already existed:**
- A card bound to its reply (challenge, retry, agree, decide) is refused once a newer **Lucy-side turn** (a reply *or a notice*) exists in that match, checked under the conversation writer lock at confirmation.
- A **refused** turn records a refusal notice, and a **failed** turn records a failure notice. Both made the card stale, but only after the corrected turn ended.

**Gaps found:**
- **A:** while the corrected turn was **still running**, the old card stayed confirmable.
- **Your View:** a proposal is bound to state and exempt from the newest-reply rule (decision T-2), so it stayed applicable after a correction.

**Narrow correction** (existing mechanisms; no migration; no new approval architecture):
1. When the owner corrects a question whose reply was published with a card, a Your View proposal or a confirm-on-screen flag in the **same match**, the voice controller records a notice in that match ("You corrected the question, so the suggestion with Lucy's earlier reply no longer applies.", mark `voice:corrected`).
2. The corrected turn **waits for that notice** before it is handed to the engine.
3. The existing newest-reply rule then refuses the card at once.
4. `apply_your_view` refuses and retires a proposal that a correction notice follows, and fails closed if the conversation can't be read.
5. A settled card is never re-labelled.

| Scenario | Result | Evidence |
|---|---|---|
| **A** corrected, corrected turn still running | Withdrawal recorded before dispatch; the real service refuses the card (`stale`); nothing started or charged | controller ordering test; real worker `record_notice` + service `run_action` |
| **B** corrected turn refused before dispatch | Withdrawal recorded first; never a fallback to the outdated answer | controller test (`refused`) |
| **C** corrected turn fails | Same as B | controller test (`failed`) |
| Corrected while still owed (published, unheard) | Withdrawn too; the earlier-assumption notice still recorded | controller test |
| **D** expiry after publication, no newer reply | **Not a withdrawal.** Expiry is a delivery outcome: the published analysis is still valid, the owner has it on screen, and the token's 10-minute expiry, the B2 click and the full re-check under the guard still apply. Before publication, expiry withholds (unchanged). | test D |
| **E** ordinary new question or match switch | Not a withdrawal: an independently valid proposal stays available; a correction on another match concerns nothing | tests E |
| **F** decision already applied | Never reversed or re-labelled: a started reassessment and its discussion stay; a settled Your View card keeps its outcome | tests F |
| Your View after a correction | Refused (`corrected`), retired, never reaches the desk; an unreadable conversation refuses (`unavailable`) | three tests |
| A slow notice write | The corrected turn still starts after it | ordering test |

**Mutations: 7 of 7 caught:**
- withdrawal disabled;
- the other-match check removed;
- the actionable check removed;
- the Your View check removed;
- fail-open on an unreadable history;
- a settled card re-labelled;
- the dispatch no longer waiting.

**Limitation:** a click made in the milliseconds between the correction being recognised and the notice being written is not prevented. That is an owner's own action, already re-checked under the guard.

**Recorded as P9-CP98-K2-C4-REOPENED:** the K2 acceptance item C4 was reopened and closed again by this correction.

## 4. Narrow corrections and their tests

| # | Correction | Where | Tests |
|---|---|---|---|
| 1 | C3 documentation wording | `cp98_k2_closure.md` | §2 |
| 2 | Correction withdraws a published actionable result before the corrected turn | `voice.py`, `service.py`, `view_proposal.py` | §3 |
| 3 | `profile-init` / `profile-check` launcher commands | `live_session.py` | 4 tests |
| 4 | Session ceiling exact (rounded **down**, not to the nearest cent) | `live_session.session_ceiling` | §10 |
| 5 | A missing `--cap` refused (previously the maximum was allocated silently) | `live_session.checks` | §10 |
| 6 | Synthesis allowance counted across the session's Talk rooms (previously reset by each new Talk room) | `voice_budget`, `voice_worker`, both repositories | §11 |
| 7 | `reconcile` reports older records at the US$3.00 cap of their time, not today's maximum; adds a synthesis check | `live_session` | §10 |
| 8 | Open reservations refuse a **Chat** session too (previously Talk only) | `live_session.checks` | §10 |

Corrections 4–8 were found while tracing the K6 enforcement points. Each makes a limit stricter or more accurate; none loosens one.

## 5. K3 capacity clarification and remaining limitations

**What is measured, enforced and estimated:**

| | What it is |
|---|---|
| **Estimated sizing** | The K3 figures (78,118 calibrated; 88,913 stress) are character-ratio estimates of the exact payloads. The provider's tokeniser is not published. |
| **Reported usage** | What the provider reports after each call. Settlement charges it in full, ×1.25, even above the reservation (`exceeded_reservation` is flagged). Unknown usage is charged the full reservation. |
| **Admission enforcement** | Before each call: the **reported** usage so far + **27,000** (a quarter of 108,000) must fit 108,000, or the call is refused unsent (`turn_limit`). |
| **Not enforced** | The size of the next request is **not measured** before it is sent. It is bounded only by its parts: fixed instructions, the history window, tool results of at most 12,000 characters, at most 6 tools and 4 calls. |

**Answers to the seven questions:**
1. **Recall is consumed repeatedly.** Anything placed in the conversation is resent on every call of the turn: R tokens of recall cost up to 4R.
2. **Capacity at each dispatch boundary:** call k is admitted while the reported usage of calls 1..k−1 is at most 81,000. In the stress worst case the calls before the fourth total 61,962, so 19,038 remains before the boundary.
3. **The 27,000 figure is an admission assumption, not a size cap.** In K3's stress worst case, call 4 is 26,951: within 27,000 by only about 50 tokens.
4. **The next request is not bounded to 27,000 before dispatch** (see above). A larger call is admitted when the reported total allows it, then charged on reported usage.
5. **Pathological case (arithmetic, not measured):** six maximal 12,000-character tool results arriving one, one, then four across the rounds:
   - **Stress:** about **117,000** input tokens, about 9,000 above the reservation, about **US$0.02** above it at ×1.25.
   - **Calibrated:** about 103,800, within it.

   It is charged on reported usage and flagged. Ceilings are checked at admission, so a month could end that much above its ceiling. This is the documented design ("reservation is a ceiling, never the charge"), so it is **not treated as a material enforcement defect**, and no limit was changed.
6. **What the worst-case test represents:**
   - **Included:** all four calls, all 21 tool schemas, the full Talk window, a maximal profile, the full instructions, the final-call note, and three tool outputs (snapshot and two comparisons, the busiest supported sequence in Stage 4A).
   - **Not included:** research-dependent tool outputs, fact-check outputs, and six simultaneous maximal outputs (covered by the arithmetic in point 5).
7. **How K4 should set a recall allowance:**
   - deliver recall through the planned read-only `earlier_discussion` tool, not as standing context, so it is fetched only when needed and counts as one tool result;
   - cap its size (for example 4,000 characters, about 1,800 tokens under stress);
   - add a **pre-dispatch size estimate** that trims recall, or refuses the call, before a request larger than the per-call allowance is sent;
   - measure the result in the same worst-case test.

   Usable recall in the busiest turn is about **4,700 tokens under stress** if spread over four calls under the cumulative bound, and only **about 50 tokens** if call 4 must stay within 27,000. The 19,000 difference is **not** a single recall budget.

## 6. Safe private profile setup procedure

The full procedure is in `docs/evaluation/cp98_personality_preview_plan.md` §4 (steps 2–4). In summary:
- **`profile-init`:**
  - resolves the owner's id from the evaluation database and writes it only into the file (never printed);
  - creates `~/Diski9-Phase9-eval/owner_profile.json` **owner-only from creation** (umask 077, exclusive create, mode 600, symlinks not followed);
  - **never overwrites** an existing file;
  - writes **neutral** values: no name, no forms of address.
- **Editing:** the owner edits in `nano`, which keeps permissions. The fields and allowed values are listed. Preferences never go into a command, shell history, a chat, a log or the repository.
- **`profile-check`:** prints only `loaded`, `missing` or `invalid:<reason>`.
- **Unchanged validation:** owner binding, regular file only, no symlink, owner-only permissions, file ownership, 4,096-byte limit, strict schema, neutral fallback.
- **Chat path:** a typed Chat turn through the worker handler receives the profile and the Chat layer (tested), not only Talk.
- **Disclosure (unchanged):** the relevant profile contents are sent to the model provider with each turn, despite local storage and `store=false`.
- **Not done:** no database profile and no migration (CP9.10).

## 7. K3 offline acceptance record

**Recorded as P9-CP98-K3-ACCEPTED (offline development checkpoint):** sections 3–5 resolved with no material unresolved issue.

**Accepted offline:**
- Personality v1.0 restored in full;
- shared persona with separate Chat and Talk layers;
- the private profile and its neutral fallback;
- the K3 phrases;
- spoken-number guidance and the diagnostic-only lint;
- Talk history of 24 messages / 16,000 characters;
- the `selection_value` pairs;
- the CP9.7 collaborative-judgement and approval safeguards, preserved;
- the Presenter section held for CP9.9.

**Implemented guidance is not observed quality.** Warmth, humour, banter, naturalness, initiative, length judgement and repetition are untested until the preview, and voice delivery until Talk.

**Still required live:** every Gate L1 objective, personality quality, voice delivery, latency, and the 90% recognition requirement.

**K2 closure history preserved:** P9-CP98-K2-ACCEPTED, with the C4 follow-up in P9-CP98-K2-C4-REOPENED.

## 8. K6 implementation and affected enforcement points

| Enforcement point | Before | After K6 |
|---|---|---|
| Application ceiling authority (`budget.APPLICATION_CEILING_USD`; `require_authorised_ceiling`) | US$20 | **US$30**; anything above refused; US$20 kept in the records |
| Review point (`MONTHLY_REVIEW_POINT_USD`) | US$16 | **US$24**; notice only (usage summary, preflight message) |
| Programme (`live_session.PROGRAMME_MAX_USD`; `programme_check`; reconcile) | US$6.50 | **US$16.50**; same anchor and history |
| Session allowance (`--cap`, `probe_cap`, `SESSION_CAP_USD`) | ≤ US$3.00; default US$3.00 | **Required**; at most US$10.00; no default |
| Representative Talk allowance (`REPRESENTATIVE_TALK_ALLOWANCE_USD`) | US$2.50 | **US$6.00** (a named value passed as `--cap 6.00` when authorised) |
| Session ceiling (`session_ceiling`, the processes' `LUCY_MONTHLY_BUDGET_USD`) | month to date + cap, to the cent (could round up) | month to date + allowance, **exact (rounded down)**, never above US$30 |
| Synthesis allowance (`VoiceLimits`, `limits_from_env`, `MAX_SESSION_TTS_CHARS`) | 20,000 per Talk room | **50,000 per evaluation session** (launcher, `--voice` only); 20,000 default elsewhere |
| Synthesis across rooms (`session_tts_used`, `tts_rows_since`, `tts_characters`) | reset with each new Talk room | continued from the ledger; unreadable means no Talk |
| Preflight messages | literal "US$16", "never above US$20" | from the authoritative constants |
| Preflight open reservations | Talk only | **every session** |
| Reconcile | old records at the current default; no synthesis check | the session's own allowance (old records US$3.00); synthesis characters against the allowance |
| Run record | — | `synthesis_chars_allowance` |

**Untouched:**
- budget checks, reservation and settlement code;
- the turn reservation and its call and tool bounds;
- prices and their validity controls;
- frequency profiles;
- research, fact-check and assessment reservations;
- refusal texts shown in the app (none names an amount).

## 9. Authoritative revised financial configuration

| Control | Value | Where | Kind |
|---|---|---|---|
| Evaluation programme ceiling | **US$16.50** | `live_session.PROGRAMME_MAX_USD` | Hard (preflight; reconcile) |
| Monthly application ceiling | **US$30.00** | `budget.APPLICATION_CEILING_USD` | Hard authority (every runtime) |
| Monthly review point | **US$24.00** | `budget.MONTHLY_REVIEW_POINT_USD` | **Informational only** |
| Maximum individual evaluation session | **US$10.00** | `live_session.SESSION_CAP_USD` | Hard maximum, never a default |
| Standard representative Talk allowance | **US$6.00** | `live_session.REPRESENTATIVE_TALK_ALLOWANCE_USD` | Passed explicitly when authorised |
| Evaluation synthesis allowance | **50,000 characters** | `voice_budget.MAX_SESSION_TTS_CHARS` = `live_session.EVALUATION_SESSION_TTS_CHARS` | Hard, behind the monetary gate |
| Analytical turn reservation | US$0.30 (108,000 input / 2,400 output) | `engine.TURN_RESERVATION` | Unchanged |
| Calls / tools / output per call | 4 / 6 / 700 | engine | Unchanged |
| Safety multiplier | ×1.25 | pricing | Unchanged |
| Frequency | Chat 30 / Talk 45 per 600 s; 108 lookups a day (launcher) | budget profiles, launcher | Unchanged |

## 10. Programme, monthly and session admission evidence

Every session is limited by its own allowance, the US$10.00 maximum, the programme left, the month left and open reservations. The allowance never overrides any of them.

| Test | Result |
|---|---|
| Allowances 0.01, 4.00, 6.00, 10.00 accepted; 10.01, 10.001, 0, −1, inf, nan, text refused | ✓ |
| No `--cap`: the preflight refuses; the parser passes the explicit value through | ✓ |
| The whole allowance admitted exactly; one millionth of a dollar more refused (real `budget.check`) | ✓ |
| Before K6: US$15.599742 + 4.00 rounded to US$19.60 would have admitted US$4.000258 | shown |
| Open reservations count: exactly at the boundary admitted; US$0.000001 over refused | ✓ |
| Programme binds (US$16.50 − 6.00 − 0.60 < 10.00); month binds (US$30 − 24.000001 < 6.00) | ✓ |
| The authority binds: month to date + allowance never above US$30 | ✓ |
| Last reported position (planning only): programme US$10.784278 and December US$14.400258 left; US$6.00 and US$4.00 both fit | ✓ |
| **January never replenishes the programme** (offline arithmetic, and PostgreSQL with rows on both sides of 1 January) | ✓ |
| Concurrent reservations on PostgreSQL: 10 at once against room for exactly 3; exactly 3 admitted; committed ≤ boundary | ✓ |
| Review point: US$24 reached gives a NOTICE and the session is still admitted; US$23.99 gives no notice | ✓ |
| Open reservations refuse a Chat session too | ✓ |
| Reconcile: uses the session's own US$6.00; US$6.000001 fails `within_session_cap`; programme shown against US$16.50; old records at US$3.00 | ✓ |

**Ledger figures:** the last reported positions (programme spent **US$5.715722**, December **US$15.599742**) are used for **planning only**. They are not verified against the evaluation database, which is on the Mac; the preflight reads it fresh.

## 11. Synthesis allowance enforcement evidence

| Test | Result |
|---|---|
| Override: unset gives 20,000; 50,000 accepted; 50,001, 0, negative, `5e4`, `1.5` and text refused (Talk unavailable) | ✓ |
| Only `--voice` sessions get it; the owner's shell can't set it (`LUCY_*` stripped); Chat sessions get no voice keys | ✓ |
| Boundary: exactly 50,000 authorised; one character more refused, nothing sent | ✓ |
| **Money first:** with room for one chunk, the second is refused by the monetary ceiling although characters remain; every reservation settled exactly once; close is idempotent | ✓ |
| **New Talk room:** after 30,000 in a first room, the second continues at 30,000 and stops at 50,000 in all | ✓ |
| Accounting: open and abandoned in full, reported as reported, never-sent 0, recognition ignored | ✓ |
| Earlier sessions' rows not counted; a time without a time zone refused; outside a launcher session the count starts at 0 | ✓ |
| An unreadable ledger means **no Talk** (fail closed); Chat continues | ✓ |
| Mode switches Talk → Chat → Talk inside a room leave the count unchanged; the same gate continues | ✓ |
| 30 concurrent synthesis authorisations against 12,000: exactly 12 succeed | ✓ |
| PostgreSQL: the room-continuation read returns this session's rows only, open in full, read only | ✓ |

**Unchanged:**
- **Recovery and attempts:** 2 automatic recoveries, 4 attempts.
- **Meter refusals:** no retry after a meter refusal; a refused synthesis is never counted as heard.
- **Settlement:** exactly once.
- **Renewal and reconnection:** the token's renewal and a participant re-link stay in the same room and meter, so neither resets the count.

## 12. Historical ledger preservation and isolation

- **No historical rows are rewritten**, and there is no migration. K6 adds only read queries: `tts_rows_since` (SELECT) and the programme read (SELECT).
- **PostgreSQL test:** programme, synthesis and usage reads leave every ledger row identical.
- **Programme continuity:** anchor `2026-12-14T10:37:12+00:00`, US$1.023722 before it, every charge since; US$10.00 more of capacity, not a new programme.
- **Earlier authorities kept for the records:** `PREVIOUS_APPLICATION_CEILINGS_USD` (US$20), `HISTORICAL_SESSION_CAP_USD` (US$3.00), and the earlier turn reservations.
- **Unchanged safeguards:** atomic admission under the owner's advisory lock, exact-once settlement, conservative unknown and abandoned usage, no automatic paid retry, owner isolation, the evaluation database only (`diski9_phase9`), and one evaluation session at a time.

## 13. Tests, mutations and regression results

**New tests:**
- `test_cp98k2_verification`: 25;
- `test_cp98k6`: 32;
- `tests/backend/test_backend_cp98k6`: 4 (PostgreSQL).

**Updated to the new values:** 19 earlier tests (ceiling, review point, programme, session maximum, rounding, explicit `--cap`, historical cap). Each still exercises its enforcement.

**Mutations: 27 new this prompt, 27 caught.**
- **C3:** 5.
- **C4:** 7.
- **K6:** 15 (including the settled-ledger check for Chat sessions).

The K6 mutations are:
- rounding to cents;
- a default maximum;
- an uncapped override;
- a new room starting from zero;
- open synthesis not counted;
- the programme ignoring open reservations;
- Chat given the synthesis allowance;
- the reconcile synthesis check bypassed;
- fail-open on an unreadable ledger;
- earlier rows counted (in memory, and on PostgreSQL);
- old records reported at the maximum;
- the authority not enforced;
- the review point made a refusal.

**Regression:** see the appendix at the end of this report (four isolated PostgreSQL instances; the real-SDK suites run alone). **Integrated CI has not been run** and this is not described as one.

## 14. Configuration and deployment scope

- **US$30 is an authority, not a setting.** Runtimes must set the ceiling explicitly, at or below it.
- **The launcher sets month to date + the session's own allowance.**
- **No deployment sets the ceiling.**
- **Lucy is owner-only** (`lucy.research` entitlement); Jenkins and public users are unaffected.
- **No public, beta or production behaviour changes.**
- **The 50,000 characters exist only in launcher Talk sessions**; every other runtime keeps 20,000.
- **No deployment or exposure change.**
- **No dependency, migration, model, reasoning, provider, region or price change.**

## 15. Remaining provider-side checks (owner)

The application ceiling and ×1.25 do not guarantee the provider's cash spend.

- **OpenAI:**
  - whether the project's US$25 setting is a hard limit (with US$30 now the application authority, a hard US$25 project limit could stop a month before the application does);
  - whether the project is used only by Diski 9;
  - December spend.
- **Cartesia:** credits and overage settings (Talk only).
- **Deepgram:** balance and reload settings (Talk only).
- **LiveKit:** Ship subscription active, renewal on 1 Jan 2027 (downgrade review). Chat uses LiveKit's data channel.
- **Outstanding:** the **cash reconciliation of run 3 and the retry**, kept recorded as outstanding.
- **No provider account, budget, subscription, retention or observability setting was changed.**

## 16. Revised full personality preview plan

`docs/evaluation/cp98_personality_preview_plan.md` (prepared; **not authorised, not run**).
- **Format:** Chat only, about 40 turns in four segments:
  - greeting and small talk (6);
  - football, Power and Tempo, predictions and numbers (12);
  - playful disagreement, serious debate and accommodation (14);
  - integrity, uncertainty, portfolio and continuity (8).
- **Openings:** suggested openings and follow-ups, not a script.
- **No prompting:** no instruction to be funny or to use the owner's name.
- **No fresh paid work:** no fresh research or fact-check requested. The owner is told how to avoid starting a paid reassessment in typed Chat: no concrete "please reassess" with a value.
- **Scorecard:** 10 items, 1–5 each, with optional notes; no mechanical pass mark. Analytical accuracy, financial safeguards and approval boundaries are mandatory.

## 17. Proposed Chat-only Mac launch procedure and preflight

Plan §4 and §5.

**Steps:**
1. Worktree guard (reviewed commit, clean).
2. `profile-init` (once).
3. Edit the profile in `nano`.
4. `profile-check`.
5. `preflight --cap 4.00`.
6. `start --cap 4.00` (no `--voice`).
7. `reconcile`.

**Offline verification of the path:**
- **Implementation:** it uses the K3/K6 code.
- **Allowance:** enforced as month to date + US$4.00.
- **Profile:** the validated profile, or neutral.
- **Database:** `diski9_phase9` only.
- **No Talk:**
  - without `--voice` there are no voice keys, no `LUCY_VOICE_ENABLED` and no synthesis allowance;
  - the server refuses Talk (`voice_off`, existing tests);
  - no recognition or synthesis can start.
- **LiveKit is still used:** Chat runs over LiveKit's data channel, as the production runtime requires (not audio).
- **Safeguards:** ownership and context safeguards unchanged.
- **Changes needed:** no provider or dependency change.

**Before the preview (separately authorised):**
- a **push** of the reviewed commits;
- the **Mac update**.

**Allowance vs provider controls:** the application allowance stops reservations; provider-side limits are the owner's own account settings.

## 18. Preview expenditure estimates and remaining programme capacity

**Basis:** measured Chat payloads through the real engine, with the K3 persona, a realistic profile and the 12-message window. Ledger basis (list prices ×1.25), **no caching saving assumed**. These are estimates, not costs.

| | Per turn | Notes |
|---|---|---|
| Ordinary (1 call, about 13,000 input) | US$0.039 | |
| One tool (2 calls, about 29,400) | US$0.082 | Power and Tempo |
| Portfolio comparison (3 calls, about 48,400) | US$0.131 | |
| **Expected, 40 turns** (26 / 12 / 2) | **about US$2.25** | K3's US$1.9 rises with the restored persona (about 2,000 more tokens per call) and a tool-using mix |
| **Conservative** (stress ratios, 700 output tokens per call, 20 / 15 / 5, two fact-checks Lucy starts) | **about US$3.70** | |

**Reservation headroom:**
- **While a turn runs:** each turn holds US$0.30 (a nested fact-check US$0.156 more).
- **Refusal boundary:** turns are refused before any call once committed + US$0.30 > US$4.00, that is after about US$3.70 has been spent.
- **Expected:** never reached.
- **Conservative:** the last one or two turns may be refused (a safe stop).
- **US$4.50** would remove that edge, if preferred.

**Programme after the preview** (if the preflight confirms US$10.784278 left):

| Outcome | Programme left |
|---|---|
| Expected | about US$8.53 |
| Conservative | about US$7.08 |
| Whole allowance used | US$6.784278 |

In every case the **US$6.00 representative Talk** allowance still fits. **Month:** December had US$14.400258 left (last reported); January's month resets, the programme doesn't.

## 19. Updated effort estimates and checkpoint sequence

These are planning estimates, not measured effort. No elapsed time is recorded.

**Sequence (owner-approved):**
1. Targeted K2/K3 verification. **Done.**
2. K3 offline acceptance. **Recorded.**
3. K6. **Implemented and tested offline.**
4. Independent review of K6 and preview readiness. **Next.**
5. The separately authorised paid preview.
6. Personality review and refinements.
7. K4 memory and recall.
8. K5 interface and orb.
9. K7 consolidated verification, including the revised financial configuration against K4/K5.
10. Integrated CI and live readiness.
11. Representative Talk evaluation.

| Scope | Before | Now | Notes |
|---|---|---|---|
| Before the next representative live evaluation | 24–38 h | **22–35 h**, plus **2–6 h** personality-refinement contingency | Remaining: K4 6–9, K5 8–12, K7 4–6, preview preparation and reconciliation 1–2, integrated CI 1–2, general contingency 2–4. K6 (2–3) done. The preview itself is owner time. |
| CP9.8 remaining | 60–101 h | **57–98 h**, plus 2–6 h refinement contingency | Bringing K6 forward changed the order, not the total; K6 is done. |
| Phase 9 remaining | 106–177 h | **104–175 h**, plus 2–6 h | CP9.9 (Presenter, Jenkins) and CP9.10 (database profile, deployment) unchanged in scope. |

## 20. Remaining risks, owner decisions and authorisation boundary

**Risks:**
1. **Personality quality is unknown** until the preview, and voice until Talk.
2. **Capacity:**
   - the next request isn't size-checked before dispatch;
   - a pathological turn could exceed its input reservation by about 9,000 tokens (about US$0.02);
   - K4 must add a pre-dispatch estimate before recall grows the payload.
3. **Deterministic correction classification** (C1): corrections phrased outside the lists stay additions.
4. **Preview cost** may run above K3's earlier estimate (about US$2.25 expected).
5. **Provider limits:** an OpenAI project limit may sit below the US$30 authority; provider cash reconciliation is outstanding.
6. **Typed concrete reassessment requests** start a paid reassessment (R5); the preview plan tells the owner how to avoid it.
7. **Integrated CI** has not run.

**Owner decisions requested:**
1. **Accept K6** (offline) and the eight narrow corrections (§4).
2. **Accept the C4 post-publication correction** (P9-CP98-K2-C4-REOPENED).
3. **Preview allowance:** US$4.00 as proposed, or US$4.50 for margin.
4. **Authorise a push** of the reviewed commits, so the Mac can run the preview.
5. **Provider checks** (§15), particularly the OpenAI hard limit, before the preview.
6. **Authorise the preview** separately, after the above.

**Authorisation boundary:**
- **Done under this prompt:** verification, narrow corrections, K3 offline acceptance, K6, tests, mutations, documentation, local commits.
- **Not done and not authorised:**
  - the preview, or any paid call;
  - live sessions;
  - provider or account changes;
  - model, reasoning, provider or region changes;
  - dependencies and migrations;
  - K4, K5 and K7;
  - integrated CI;
  - pushes;
  - historical ledger changes;
  - Gate L1 or CP9.8 acceptance.

**Zero paid activity.** Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.

## Appendix: regression results

**Four isolated PostgreSQL 16 instances** (ports 5432–5435, UTF-8), every test file except the two real-SDK suites, run in parallel shards on the K6 commit (`95afe23`):

| Shard | Passed | Failed | Skipped |
|---|---|---|---|
| 1 | 1,774 | 0 | 28 |
| 2 | 1,815 | 0 | 1 |
| 3 | 1,437 | 3 | 28 |
| 4 | 1,891 | 3 | 4 |
| **Total** | **6,917** | **6** | **61** |

**The six failures, all caused by K6 changes in tests not yet updated, and all fixed:**
- 3 in `tests/backend/test_backend_cp96f_launcher_runtime.py`: two called `session_ceiling` without the now-required allowance; one expected the cent-rounded US$12.03 instead of the exact US$12.029403.
- 2 in `tests/test_cp96d_lucy_ui.py`: the offline demo now shows the US$30 authority, not US$20.
- 1 in `tests/test_cp98l1_corrections.py` (source inspection of `cmd_reconcile`): an artifact. `live_session.py` was edited while that shard ran (the settled-ledger preflight), so `inspect` read the new file against the old line numbers.

**Reruns after the fixes:**
- The four affected files, with `test_cp98k6`: 171 passed.
- The launcher and finance suites after the settled-ledger change: 227 passed.
- **Real-SDK suites, run alone:** 22 of 22 passed.
- **Ruff:** clean.

This is a sharded offline regression, **not an integrated CI run**. Integrated CI remains separately authorised.
