# Phase 9: Lucy AI football research assistant (design record)

*CP9.1(a), 2 December 2026, branch `feature/phase-9-lucy` (from the CP7 closure commit `80e3144`).*

This is a design record only. Nothing described here is implemented. The record covers:

- the agreed architecture;
- the owner decisions D-1 to D-14 (register: [`../product/phase9_decisions.md`](../product/phase9_decisions.md));
- the reconciled history;
- the checkpoint plan, acceptance criteria and indicative estimates;
- the plan for the feasibility spike.

Every engineering checkpoint after CP9.1(a) needs explicit owner approval. **Revised sequencing (P9-SEQ, 2 Dec 2026):** Phase 9 may continue before Phase 8 closure, one individually authorised checkpoint at a time. It pauses when required for the CP4B European validation (7 December 2026), CP4C and the formal Phase 8 closure, then resumes. Work that could interfere with Phase 8 acceptance, in particular CP9.7-A, stays deferred until the Phase 8 → Phase 9 reconciliation point.

**Status labels used throughout:**

| Label | Meaning |
|---|---|
| **[V]** | verified in code, data or an official vendor page on 2 Dec 2026 |
| **[A]** | an assumption to confirm in the CP9.1(b) spike or at a later checkpoint |
| **[U]** | could not be verified |
| **Agreed** | an owner decision |
| **Proposed** | for approval at the named checkpoint |

## Contents

1. Scope, principles and checkpoint status
2. Baseline and branch
3. Owner decisions (summary)
4. Architecture
5. Research sources and the API-Football prohibition
6. Research framework and baseline states
7. Internal tools: essential and optional
8. Your View integration
9. State B Your View value (approved product rule change)
10. Usage safeguards and cost controls
11. Privacy, retention and licensing
12. Checkpoint plan, acceptance criteria and estimates
13. Feasibility spike (CP9.1(b)) plan
14. Owner account setup checklist
15. Reconciliation of documents and corrections
16. The `research/weekly-pools` branch
17. Branching, merge and shared-file policy
18. Outstanding assumptions, owner decisions and deferred items

---

## 1. Scope, principles and checkpoint status

**Product promise:** "We calculate the probabilities. You analyse the match. You make the call."

Lucy brings the existing Match Lab methodology to life. She is not a competing research philosophy and never a competitor.

- **Who can use Lucy:** she is private to the owner, with access possible for a few explicitly entitled Beta testers. She remains private after public launch.
- **Jenkins:** a possible future male, public and paid assistant. He is out of Phase 9 scope; the design only keeps that future a matter of configuration.

The owner's development principles apply unchanged:

- MVP first;
- simplicity and robustness;
- no overengineering;
- proportionate testing;
- controlled progression;
- reuse of the existing services.

### Checkpoint status (D-12)

| Checkpoint | Status |
|---|---|
| CP9.0 Product vision and UX | **Product design agreed (2 Dec 2026).** Its technical design elements are **consolidated into CP9.1**; CP9.0 has no separate engineering deliverable. |
| CP9.1 Technical architecture and feasibility | **(a) accepted by the owner, 2 Dec 2026** (commits `2a9e72f`, `5d88dd6`; P9-CP91A-ACCEPT). **(b)** the feasibility spike, not yet authorised. Under P9-SEQ it may run before Phase 8 closure once provider accounts and settings have been reviewed and the owner explicitly authorises it. |
| CP9.2 Football research framework | The product framework is agreed and its design is consolidated into CP9.1. CP9.2 **remains the engineering checkpoint** that implements the framework. **Implemented and formally accepted (3 Dec 2026, P9-CP92-FINAL-ACCEPT; CI run #198 at `776c40a`).** |
| CP9.3 Voice, costs and operational design | **Design consolidated into CP9.1** (sections 10, 11, 13 and 14). No separate engineering deliverable; voice implementation remains CP9.8. Numbering preserved; confirmed by the owner on 3 Dec 2026 (P9-CP92-FINAL-ACCEPT). **CP9.4 Internal Tools is the next engineering checkpoint.** |
| CP9.4 to CP9.10 | Unchanged identifiers; scope and estimates in section 12. Not authorised. |

## 2. Baseline and branch

Verified on 2 Dec 2026 before branching:

- `feature/phase-6c6-operations` at `80e3144659a9c17e69d594af6ac4605c667ed0fa`, identical locally and on the remote, with a clean tree.
- `feature/phase-9-lucy` did not exist.
- The branch was created from `80e3144` in a separate worktree, so the Phase 8 checkout is untouched.

| Item | Value |
|---|---|
| Accepted engineering baseline | CI196 (run 46841124933), tested commit `171bb386b1a81a246fe27683e7dface7bde0d412`: 3,218 collected and passed, zero failures, skips or errors |
| Records | [`phase8_acceptance_evidence.md`](phase8_acceptance_evidence.md); `phase8_implementation.md` §15.103 |
| Migration head | `app_0012` |
| European switches | both off (`european_research_competitions()` returns none) |

## 3. Owner decisions (summary)

The full wording is in [`phase9_decisions.md`](../product/phase9_decisions.md), rows P9-D1 to P9-D14.

| # | Decision | State |
|---|---|---|
| D-1 | Local development, then an **outbound-only** Lucy worker co-hosted with Diski 9 on the VPS (subject to the Phase 6 approvals). Managed LiveKit agent hosting deferred. LiveKit Cloud remains the transport. WireGuard-only posture preserved; no new inbound ports. Assess VPS resources before deployment. | Approved |
| D-2 | One LiveKit worker for Chat and Talk, with a transport-independent Python core | Approved |
| D-3 | `lucy` schema with `research_runs`, `research_revisions` and `usage_ledger`; **13 months' retention** for research runs and usage; no transcripts or audio stored; exact schema and migration at CP9.2 | Approved in principle |
| D-3a | **Amends D-3 (owner, 10 Dec 2026, P9-CP96-WEEKLY):** Lucy's **text** conversations persist across browser sessions and restarts within the current research week (Monday 00:00 SAST to the next Monday 00:00 SAST, `research_week`), isolated by owner and match, then become inaccessible at the boundary and are deleted by a retention step that does not depend on a fixture refresh. Voice audio is never recorded or stored; spoken turns may later join the same weekly text history. Research runs, revisions, judgement and integrity records, ledgers, Your View, selections and portfolios are separate and keep their retention. Owner Lucy only; not Jenkins without a separate decision. Implementation in CP9.6-F (8–12 h). | Approved; implementation CP9.6-F |
| D-4 | **State B subjective Your View value allowed throughout the application** (Match Lab, Lucy, Presentation, later Jenkins); independent model edge and EV remain unavailable in State B | Product direction approved; implementation scope at its checkpoint (section 9) |
| D-5 | **Lucy and Jenkins may never initiate API-Football requests, directly or indirectly.** No owner-only exception. | Rejected exception; firm prohibition |
| D-6 | One OpenAI model for conversation and research; initial candidate `gpt-6.2-sol`, subject to feasibility; no premature routing | Approved subject to validation |
| D-7 | Initial safeguards (section 10); configurable, not hardcoded | Approved in principle |
| D-8 | Lucy proposes only the five Section B/C categories; **Section D stays under the user's sole control** | Approved |
| D-9 | Refuse to apply a proposal when Your View is `preserved` or `incompatible`; direct the user to Match Lab revise/reset | Approved |
| D-10 | Phase 9 development, acceptance, rehearsals and initial recording on the owner's local machine; three distinct readiness levels | Approved |
| D-11 | Beta access through the existing entitlements; per-tester cost limits deferred; Jenkins out of scope | Approved |
| D-12 | CP9.0 to CP9.3 design consolidated into CP9.1; CP9.2 remains the research-framework engineering checkpoint | Approved |
| D-13 | Optional `lucy` Python extra; vendored LiveKit browser SDK; no frontend framework; no mandatory AI dependency; the spike uses an isolated environment | Approved in principle |
| D-14 | Providers OpenAI, LiveKit Cloud, Deepgram and Cartesia; owner account setup checklist before the spike (section 14); data terms and paid plans subject to owner review | Approved in principle |

---

## 4. Architecture

### 4.1 Components

```
 Browser (owner, over WireGuard / localhost)          LiveKit Cloud
 ┌──────────────────────────────────┐   WebRTC      ┌────────────────────────┐
 │ Dash app: Lucy tab, dock,        │◄──audio──────►│ room per Lucy session  │
 │ Presentation route               │  text / RPC   └───────────▲────────────┘
 │ assets/lucy.js (vendored SDK)    │                           │ outbound WebSocket
 └──────┬───────────────────────────┘                           │ (no inbound port)
        │ HTTPS (session cookie, CSRF)                           │
 ┌──────▼───────────────────────────┐         ┌─────────────────┴────────────────────┐
 │ Diski 9 web (Flask/Dash)         │         │ lucy worker (separate process)        │
 │ • POST /lucy/session → token     │         │ LiveKit Agents: Deepgram STT →        │
 │   (require_feature lucy.*)       │         │ OpenAI LLM → Cartesia TTS             │
 │ • Apply to Your View: existing   │         │ diski9.lucy core                      │
 │   save_your_view (user click)    │         │  assistant config (Lucy; later Jenkins)│
 │ • Preview: lab.breakdown +       │         │  methodology ← lab.py constants        │
 │   goal_model.markets             │         │  read-only tools · research operation  │
 └──────┬───────────────────────────┘         └──────┬───────────────────┬────────────┘
        │                                            │ read-only         │ HTTPS
 ┌──────▼──────────────┐ ┌──────────────────┐        │ (writes: lucy     ▼
 │ App PostgreSQL       │ │ lucy schema       │◄──────┘  schema only)  OpenAI Responses API
 │ (Supabase): accounts,│ │ runs · revisions ·│                       (+ hosted web_search)
 │ Your View, drafts,   │ │ usage ledger      │
 │ entries, entitlements│ └──────────────────┘
 └─────────────────────┘
 Football store (SQLite today; PostgreSQL before public production, D-39a): read-only to the worker
 No API-Football client, key or ingestion entry point is reachable from the worker (D-5).
```

### 4.2 Principles

1. **One Lucy runtime (D-2).**
   - The LiveKit agent worker serves Chat and Talk in one `AgentSession`. Chat is the same session with audio off: the frontend sends `lk.chat` text and receives `lk.transcription` **[V]**.
   - Chat and Talk therefore share one context with no synchronisation infrastructure.
   - No LLM loop runs inside Gunicorn (2 workers, 60 s timeout).
   - If LiveKit or a provider is unavailable, Lucy shows "unavailable" and **the rest of Diski 9 is unaffected**.
2. **A transport-independent core (`diski9.lucy`).**
   - It holds the assistant configuration, the methodology, tools, research operation, schemas, validation and usage accounting as plain Python.
   - It is tested with scripted fake LLM and search responses: no network, no cost.
   - The worker is a thin adapter.
3. **Research calls OpenAI directly.**
   - The research operation and quick web lookups call the OpenAI **Responses API** with the hosted `web_search` tool and structured output, through the `openai` SDK.
   - This is the main independence control (a clean context, section 6.2). It does not depend on whether LiveKit's plugins expose hosted search **[U]**.
   - The conversational model inside LiveKit uses the standard OpenAI plugin with the same model (D-6).
4. **No AI write path to user decisions, enforced by database privileges.**
   - The worker's role is read-only on the football store and on the requesting user's own Your View, draft and entry (through narrow service functions or views). It writes **only** to the `lucy` schema.
   - Your View changes happen only in the Dash app, after an explicit user click, through the existing `save_your_view`.
5. **One assistant definition, several personas (Jenkins-ready, not multi-agent).**
   - An `Assistant` configuration holds key, display name, entitlement prefix, persona text, TTS voice, greeting and reserved name.
   - The methodology, tools, schemas, presentation and safeguards are shared.
   - Sessions and research runs are keyed by (user, assistant), so contexts never mix.
   - Jenkins later means a configuration entry, a `jenkins.*` feature seed (a data migration), a voice and a reserved name.

### 4.3 Hosting (D-1)

- **Outbound only.** A LiveKit agent worker connects **out** to LiveKit Cloud, so no inbound port is needed and the WireGuard-only posture (Phase 6 F3 CP2, Option C) is preserved.
- **Development:** the worker and the app run on the owner's machine, with no infrastructure change.
- **Later production:** a `diski9-lucy` service beside `diski9-web` on the VPS. This depends on:
  - Phase 6 CP3: application credentials on the VPS, and the final egress policy, which the CP3 notes already defer until after Phase 9;
  - least-privilege database roles;
  - a **VPS resource assessment**. The KVM2 has 2 vCPU and 8 GB; the worker's memory and CPU with Silero VAD and the turn detector are to be measured in the spike and again before deployment **[A]**.
- **Managed hosting is deferred.** LiveKit-hosted agents run only in Frankfurt, Ashburn or Mumbai, with 10–20 s cold starts on Build **[V]**. They would need a public authenticated tool endpoint, which is out of policy.

### 4.4 Sessions and continuity

- **`POST /lucy/session`** requires a signed-in, onboarded account, CSRF, `require_feature("lucy.research")` and, for Talk, `lucy.voice`. It then:
  - creates a random room;
  - dispatches the worker with **HMAC-signed metadata** (user, assistant, session, expiry), which the worker verifies before serving;
  - returns a short-lived join token (proposed 10 minutes, renewed on reconnect; the SDK default is 6 hours **[V]**).
- **Continuity:**
  - The app is a single page (`dcc.Location(refresh=False)`, `dcc.Link`), so a dock mounted at the top level keeps the connection across tab navigation **[V]**.
  - A reload reconnects within a grace period (proposed 2 minutes).
  - The Flask pages (`/account`, `/auth/*`) end the live session.
  - Research runs persist, so results and presentation views survive a new session.
- **One active session per user (D-7):** a new tab takes over and the old one is told.
- **Stored conversation (D-3a, implemented CP9.6-F, `app_0015`):** text turns kept for the current research week only, per owner and match, in `match_research.conversation_turns` (insert-only web role; row-level security by session user and current week on the database clock, so a previous week is unreadable from Monday 00:00 SAST before cleanup; `purge_expired_conversations()` deletes only expired turns). Sessions load the week's threads, roll over at the boundary and persist every turn; a turn in flight across the boundary lands whole in the new week. The history card reads "Earlier this week". Not applied to any shared database without owner approval.
- **Live text transport (CP9.6-F):** `POST /lucy/session` mints HMAC-signed handoff metadata and a LiveKit token (owner identity, data-only publishing, worker dispatch `diski9-lucy` carrying the signed metadata). The worker (`lucy.worker`, `lucy.production`) verifies the handoff, answers only the named participant, subscribes to nothing and publishes no track (text only; no STT/TTS), and runs the same turn engine, tools, research view and weekly history as the web. The browser client (`app/lucy_static/`, vendored livekit-client 2.26.2) is served only in live mode and never requests the microphone. The web process keeps an inert offline model; the demonstration always stays local.

## 5. Research sources and the API-Football prohibition (D-5)

**Lucy's sources are limited to:**

1. the existing Diski 9 football database (read-only tools, section 7);
2. OpenAI Web Search.

Quantitative results always come from the existing Diski 9 analytical services.

**Prohibition.** Neither Lucy nor Jenkins may initiate an API-Football request, directly or indirectly, for any purpose or user (owner, Beta or public). This covers:
- general questions;
- match research;
- injuries, suspensions and line-ups;
- history;
- portfolio review.

The existing approved ingestion and refresh processes remain independent of Lucy and unchanged. The API-Football renewal is a separate ingestion decision and is **not** a Lucy dependency.

**Enforcement, in layers** (acceptance requirement A-API in section 12):

1. **No code path.**
   - `diski9.lucy` and the worker must not import `diski9.api_football`, `diski9.ingestion`, `diski9.jobs`, the odds collectors or any refresh, sweep or tick entry point.
   - A static import-graph test enforces this.
2. **No credentials.** The worker's environment has no `DISKI9_API_FOOTBALL_KEY`, and the worker's settings refuse to start if one is present.
3. **No indirect trigger.**
   - Lucy's tools read stored data only.
   - No tool writes a job, request, schedule or flag that an ingestion process reads.
   - The worker's database role has no write privilege outside the `lucy` schema.
4. **Runtime proof.** A test patches `ApiFootballClient.get` and the HTTP transport to fail on any call, then exercises every Lucy tool, the research operation (with a fake LLM), portfolio review and the session flow. It asserts zero provider calls and zero ingestion-run rows.

**Coverage disclosure.** Every database answer states:
- its coverage (competitions and seasons);
- its freshness (latest result recorded and latest ingestion).

Lucy uses web research (cited) beyond that coverage.

**Current coverage of the local football store** (read-only check, 2 Dec 2026):

| Competition | Seasons |
|---|---|
| Premier League, Championship, PSL, SA 1st Division | 2023–2026 |
| La Liga, Ligue 1, Bundesliga, Serie A | 2025–2026 |
| UCL / UEL | in a separate research store; switches off |

- **Freshness:** the latest ingestion was 16 Nov 2026 and the latest standings snapshot 15 Nov 2026. **Any refresh needs separate authorisation (D-10).**
- **Not stored:** players, line-ups, injuries, scorers, cards, xG, transfers, managers, and anything before 2023.

## 6. Research framework and baseline states

### 6.1 One methodology, generated from code

> **Amended (CP9.5-E, 5 Dec 2026, P9-CP95E-PROMPTS; formally accepted 6 Dec 2026, P9-CP95E-ACCEPT, CI 211).** The methodology now has a shared, state-neutral investigation protocol (mandatory both-team availability and line-up checks, mandatory venue-and-kickoff weather, an expanded research-only checklist, key players, matchups, search planning, coverage disclosure, final self-check) and separate State A, State B (fresh and historical sections) and State C texts; State C carries no numerical limits, bands or incorporation guidance. The Match Lab framework text is unchanged and still shared; final estimated goals are rejected outside 0-10, never clipped, in research. Record: [`phase9_cp95e_research_instructions.md`](phase9_cp95e_research_instructions.md); owner specifications in [`docs/product/phase9_specs/`](../product/phase9_specs/).

The research instructions are generated from the Match Lab constants in `src/diski9/app/lab.py`, which are the single source of truth:

- `CATEGORIES`, `CATEGORY_GUIDANCE`;
- `CONTEXT_ADJUST_NOTE`, `FACTORS_NOTE`, `FACTORS_CAUTION`;
- `CONTEXT_MAX = 1.0`, `CATEGORY_MAX = 2.0`, `SLIDER_STEP = 0.05`;
- final estimated goals clipped to `0–ADJUST_MAX (10)`.

The five categories each apply per team:

1. Match Context;
2. Squad & Availability;
3. Fitness & Scheduling;
4. Tactics & Management;
5. Match Conditions & Motivation.

That makes **ten values**. The limits are boundaries, not recommended sizes. Zero is valid, and overlap and double counting must be assessed. There are no injury coefficients, new categories or AI-specific rules. **Section D (`manual`) is never proposed (D-8).**

**Output per category:**
- findings, each with its sources and an evidence class (confirmed, credible report, speculative or conflicting, unavailable);
- freshness, and fact confidence versus impact confidence;
- which team's attack or defence is affected;
- whether the baseline already reflects it;
- the home and away values, with rationale and uncertainty.

There is also an overlap note across categories. Pre-kickoff timing applies throughout: post-match information is never used and is flagged when found.

### 6.2 State A (independent model): independent-first, enforced in the architecture

1. **Market-free projection.**
   - `research_context(fixture)` builds the research input by an **allowlist** from the Match Lab payload: fixture, independent estimated goals and probabilities, form, positions, head-to-head, schedule.
   - Odds, consensus, market probabilities and comparisons are structurally absent. A property test checks that no odds or market keys or values appear.
2. **Clean research context.** The research call is built from the methodology plus the projection, never from conversation history. Its tools are the database tools and web search; there is no odds tool.
3. **Seal before reveal.**
   - The validated output is written to `research_runs` as **sealed**, with the time and the baseline stamp. Validation covers ranges, 0.05 steps, all ten values present and combined goals within 0–10.
   - `market_comparison(run_id)` refuses until the run is sealed.
   - The comparison is deterministic (`odds.value.compare`), never produced by the LLM.
4. **Append-only revisions.** A change after the reveal is a `research_revisions` row with a reason, labelled "revised after market reveal". The sealed original is immutable (database trigger).
5. **Best-effort leakage controls.**
   - Web search uses `blocked_domains` for bookmaker and odds sites (up to 100 **[V]**).
   - Instructions say to disregard prices.
   - A post-check pattern scan flags "possible market exposure" on the run.
   - An evaluation compares outputs with and without injected price-bearing content.
   - Independence cannot be guaranteed: articles may mention prices, and web search has no date filter.

### 6.3 State B (reliable market-implied goals)

- The projection includes the market-implied goals, labelled as a market starting point.
- The question becomes whether the market over- or under-reacted to the information. A known injury is not automatically an adjustment.
- Price movement alone does not establish cause. Historical odds snapshots are not assumed, and no new collection is added.
- Results follow the State B Your View value rule (section 9). Independent model edge and EV are never shown.
- **Amended (owner, 3 Dec 2026, P9-CP92B-PROV-ACCEPT):** State B research is *market-anchored*. Its adjustments are relative corrections to the market-implied baseline. Once a valid State B proposal is sealed, it is eligible for a subsequent deterministic market comparison and EV (CP9.4), like State A. The original research still never sees prices. See [`phase9_cp92_research_framework_design.md`](phase9_cp92_research_framework_design.md) §20.

### 6.4 State C (no reliable baseline)

- The research operation checks `lab.starting_point(r)` on the server and refuses.
- The same function serves the Analyse Match button and conversational requests, so the restriction holds in the operation, not just the UI.
- Lucy produces no goals, probabilities, adjustments or EV.
- General football questions remain available.

### 6.5 Interaction types

| Type | Behaviour |
|---|---|
| Quick question | Conversational; may use one tool or web lookup; no proposal and no run record |
| Full match research | Analyse Match, a text request or a natural voice request (equivalent, section 6.6); the standard five-category run; creates a sealed run |
| Portfolio review | Read-only; uses existing research runs and stored data; at most one-line lookups unless the owner explicitly starts a full investigation on one fixture; never batch research, optimisation, selection or submission |

### 6.6 Research initiation (owner clarification P9-CLAR-1, 3 Dec 2026)

Structured match research can be started in three **equivalent** ways:

1. clicking **Analyse Match**;
2. asking Lucy in a **text** conversation (Chat);
3. asking Lucy **naturally by voice** during an active Talk session.

Requirements:
- **One operation.** All three call the same structured research operation, with the same methodology, evidence requirements, State A/B/C gate, seal before reveal, budget and usage limits, and safeguards. The button is never required. For YouTube the owner may chat first and then casually ask Lucy to analyse the match.
- **Natural language.** Lucy recognises natural variations ("Can you have a look at Chelsea–Liverpool?", "Let's dig into Saturday's game"); no fixed command phrase.
- **Ambiguity.** If the fixture is ambiguous or not in the research universe, Lucy asks a short clarifying question before starting; she never guesses.
- **Same feedback.** The research panel updates automatically (acknowledgement, progress, findings) whichever way research was started, and Lucy can then discuss the findings in Chat or Talk.
- **Saving.** Proposals are never saved by conversation. Saving adjustments to Your View still needs the explicit confirmation in the application (section 8, D-9).

This clarifies the existing scope; it does not add an implementation authorisation.

## 7. Internal tools: essential and optional

All tools are typed, bounded and read-only. Fixture identifiers are validated against the visible research universe (`leagues.research_visible`). No SQL text ever comes from the LLM.

> **Amended (owner, 4 Dec 2026, P9-CP94A-PLAN-ACCEPT, D-A8).** The tools live in the personality-neutral package `diski9.football_tools` and use a **provider-free reuse path**: the screener cache rows, `market_fit.live_fit` over `odds.display.display_consensus`, and the State A/B/C selection moved to `screener/starting_point.py` (re-exported unchanged by `app.lab` and `app.lab_context`). `ScreenerData.detail` and `lab.starting_point` are not imported, because `app/data.py` reaches the provider client through `ingestion.reference` and `app.lab` imports Dash. The API-Football package loads its client lazily (D-A1), so only the pure market enums are on the tools' import path. The essential `research_context` and `fixture_facts`, `store_coverage` and the formerly optional `team_results` (now `team_matches`), `head_to_head_history` (now `head_to_head`) and an official-snapshot `standings` tool are built in CP9.4-A; `table_as_of` (recomputation) is not built (D-A4). Record: [`phase9_cp94a_football_tools.md`](phase9_cp94a_football_tools.md). **CP9.4-A formally accepted (4 Dec 2026, P9-CP94A-FINAL-ACCEPT).** CP9.4-B (post-seal analytics, market comparison and EV): [`phase9_cp94b_analytics.md`](phase9_cp94b_analytics.md). Lucy applies the approved D-4 State B rule now; the Match Lab follows at CP9.7-A. **CP9.4-B formally accepted (P9-CP94B-FINAL-ACCEPT).** CP9.4-C (read-only owner, Weekly Challenge, portfolio and Your View tools, separate package `diski9.owner_tools`): [`phase9_cp94c_owner_tools.md`](phase9_cp94c_owner_tools.md). CP9.5-A (State A Goal Model provenance): [`phase9_cp95a_provenance.md`](phase9_cp95a_provenance.md), **formally accepted (P9-CP95A-FINAL-ACCEPT, `057d24c`)**. CP9.5-B (production OpenAI provider, grounding, timing, market exposure, per-owner budget, bounded workers, fact-check, reuse): [`phase9_cp95b_research_provider.md`](phase9_cp95b_research_provider.md). CP9.5-C1 (offline research evaluation): [`phase9_cp95c1_evaluation.md`](phase9_cp95c1_evaluation.md). **CP9.4-C and CP9.4 overall formally accepted (P9-CP94C-FINAL-ACCEPT, P9-CP94-FINAL-ACCEPT); final CI #201 on `5a53906`.**

### 7.1 Essential: required for research, market comparison, Your View and portfolio review

| Tool | Reuses | New work |
|---|---|---|
| `research_context(fixture)`: market-free projection (State A/B/C gate) | `ScreenerData.detail` payload (form windows with match rows, goals windows, head-to-head, positions), `lab.starting_point`, `lab_context` | allowlist projection plus property test |
| `fixture_facts(fixture)`: kickoff, venue (neutral classification), rest days since the last stored match | fixture payload; one small query for previous kickoffs | small |
| `market_comparison(run_id, market)`: after seal only | `odds.implied.normalise`, `odds.value.compare / edge_pp / expected_value`, the latest consensus view | seal guard, State B labels |
| `preview(state, markets)`: revised goals, probabilities, fair odds | `lab.breakdown`, `goal_model.markets` | thin wrapper |
| `portfolio_review(round)`: the caller's own draft or entry with sources | `drafts.get_draft`, `entries.get_entry`, `review.review_portfolio`, `challenge.analysis.evaluate_sources` (independence assumption labelled) | read-only adapter; no correlation measures |
| `store_coverage()`: coverage and freshness disclosure | football store metadata (`ingestion_runs`, result timestamps) | small |

### 7.2 Optional: general historical conversation, initial smaller set

| Tool | Reuses | New work |
|---|---|---|
| `team_results(team, from, to, competition?, venue?)` | `fixtures` table and team registry | one bounded query |
| `head_to_head_history(team_a, team_b)` (all stored seasons) | the same query shape | small |
| `table_as_of(competition, date)` (recomputed from stored results) | the standings logic from results | small to moderate |

- **Not built:** player and squad history, records before 2023, scorer tables, and any new ingestion, vector store or knowledge base. Web search covers these questions, with citations.
- **Fallback:** if CP9.4 time is tight, the optional tools are dropped first. The essential set alone satisfies every structured-research, Your View and portfolio requirement.

## 8. Your View integration (D-8, D-9)

- **Proposal card:** accept or reject each category and team; values editable in 0.05 steps within the limits; a deterministic preview of goals, probabilities, fair odds and, where allowed, value (section 9).
- **The preview is temporary.** Lucy may update the preview automatically. Saving is separate and **requires an explicit user click**.
- **Applying** builds the new state as the current Your View state with only the **selected Section B/C values replaced** (not added). Unselected categories and **Section D are untouched**. It then calls the existing `save_your_view(..., expected_version=...)`, which keeps the version checks, server-resolved baseline stamp, R3 absolute goals and provenance.
- **Refusals:**
  - the proposal's baseline stamp differs from the current context stamp (stale proposal);
  - Your View is `preserved` or `incompatible`: the user is directed to Match Lab revise/reset first (D-9);
  - a version conflict: the existing message is shown.
- **Context:** Lucy applies only to the **live research context**. Rolling-entry rounds already carry the live research view (origin `research`, R3). Frozen historical round contexts are never written.
- **ML-01:** the `lab-gate` safeguard is unchanged. The Match Lab reloads the saved view after an apply.

## 9. State B Your View value (D-4, approved product rule change)

### 9.1 Approved direction

The distinction is **independent statistical model versus subjective assessment**, not human versus AI research. For State B, everywhere (Match Lab, Lucy, Presentation, later Jenkins):

| Item | State B |
|---|---|
| Diski 9 Model Edge | unavailable (unchanged) |
| Diski 9 Model EV | unavailable (unchanged) |
| Your View adjusted probabilities | available (unchanged) |
| Your View fair odds | **available** (new) |
| **Your View Probability Difference** (vs the actual margin-removed market probability, in pp) | **available** (new) |
| **Your View Estimated EV** (adjusted probability × offered odds − 1) | **available** (new) |

**Worked example:**
- market fair probability 46.7%, odds 2.05, Your View 53.8%;
- difference: +7.1 pp;
- EV: 0.538 × 2.05 − 1 = **+10.29%**.

This is valid arithmetic, but it is conditional on the subjective assessment being accurate.

**Note text** (to be refined, consistent with Training Ground): "Your View is based on subjective adjustments to market-implied estimated goals. These results do not represent an independent Diski 9 statistical edge."

All calculations reuse `odds.value` and `goal_model.markets`. The existing baseline and market reliability requirements are unchanged.

### 9.2 Points to settle in the implementation scope (flagged, not resolved here)

1. **Unadjusted State B views.**
   - With no adjustment, the Your View probability is the fitted market-implied probability. Any difference from the market is then **only fitting residual** (up to 2 pp for "good", 4 pp for "approximate").
   - **Owner decision (P9-D4-R1):** no Your View Difference or EV for an unadjusted view.
   - The condition is whether the **final estimated goals differ from the starting (market-implied) estimated goals** for either team, after the existing rounding to 0.01 and the 0–10 clipping. It is not whether an individual adjustment is non-zero.
   - Offsetting adjustments that net to the starting goals do **not** unlock a difference or EV based only on the fitting residual.
   - The fit quality is displayed next to any State B value.
2. **Fitting residual inside adjusted views.**
   - Even after adjustment, the difference against the actual market includes the fit residual.
   - **Owner direction (P9-D4-R1):** distinguish three parts, each from existing outputs by subtraction only (no new model):
     - **fitting residual** = fitted starting probability − actual margin-removed market probability;
     - **impact of qualitative adjustments** = Your View probability − fitted starting probability;
     - **total difference** = Your View probability − actual market probability, which is the sum of the two.
   - Final presentation and terminology are reviewed at CP9.7-A.
3. **"Offered odds."** These are Diski 9's consensus **reference** odds, not an executable bookmaker offer (`odds.value` docstring). The existing wording ("reference value at those odds") is retained.
4. **European research rows.**
   - "Throughout the application" includes UCL and UEL State B rows.
   - This amends accepted decision P8-EURO and the CP2B.2 scope, whose live acceptance (CP4B) is still open.
   - **Implement only after Phase 8 closure**, and amend the P8-EURO record at that time.
5. **Portfolio analysis.**
   - `challenge.analysis.personal_probability` already uses State B adjusted, and **unadjusted** market-implied, probabilities in the Your View portfolio source (expected gross, recovery). That is already a subjective value measure at portfolio level.
   - Review its labels for consistency, and whether unadjusted market-implied selections should be described as fit-based, in the same checkpoint.
   - Nothing here changes scoring, eligibility, buckets or settlement.

### 9.3 Impact assessment

| Area | Impact |
|---|---|
| Match Lab | `lab.lab_outputs` currently shows `NO_EDGE_NOTE` instead of `value_check` when the starting point is market-implied. It would instead show a **Your View-only** value check: no model column, new labels, note and fit indicator. The bookmaker card's fitted comparison (`fitted_comparison`) stays model-free. |
| Terminology and education | Four terms (section 9.1) in `education.py` and the glossary, aligned with Training Ground topic 7 (edge and EV); Match Lab EV explainer wording |
| Tests | Assertions on `NO_EDGE_NOTE` in `tests/test_phase8_cp2b1.py` (2 places, including a browser check), `tests/test_phase8_cp2b2.py` and `tests/test_phase8_cp4a.py` change deliberately. New tests: State B value correctness (the worked example), the unadjusted case, the no-model-column invariant, the European case. |
| Acceptance records | The CP2B.1 (OD-3 "market-only edge and EV restrictions retained"), P8-EURO and CP2B.2 records are amended by a new decision, P9-D4. Historical acceptance evidence stays as it was. |
| Lucy and Presentation | Use the same functions; no separate logic |
| Effort | **8–14 h** (implementation, copy, tests, browser checks at 390/1280 px, records) |

### 9.4 Proposed checkpoint

**CP9.7 (Your View integration), as a first and separately reviewable work package (CP9.7-A).**

- **Prerequisite:** Phase 8 closed and reconciled into this branch by the approved ordinary merge. It touches `lab.py` and Phase 8 test files, so implementing it earlier would risk merge conflicts and would disturb the open CP2B.2 acceptance.
- The detailed scope is presented for approval at the start of CP9.7.

> **CP9.7 status (13 Dec 2026).** Stage 1 (investigation and design) formally accepted and closed (P9-CP97-S1-ACCEPT): [`cp97_stage1_investigation_and_design.md`](phase9_cp97/cp97_stage1_investigation_and_design.md) and [`cp97_stage1_addendum.md`](phase9_cp97/cp97_stage1_addendum.md); decisions K-1 to K-12 and T-1 to T-7 in the register. CP9.7-A (the State B D-4 rule in Match Lab) is Stage 2b. Stage 2a (collaborative flexibility, analytical conviction, revised K-9; P9-LUCY-COLLAB-FLEX) formally accepted for implementation and offline validation (P9-CP97-2A-ACCEPT; live behavioural acceptance outstanding): [`cp97_stage2a_record.md`](phase9_cp97/cp97_stage2a_record.md). Stage 2a formally accepted at `68a75a2`. Stage 2b (this section's CP9.7-A State B rule, with the owner-approved presentation refinements P9-CP97-2B-REFINE) formally accepted (P9-CP97-2B-ACCEPT): [`cp97_stage2b_record.md`](phase9_cp97/cp97_stage2b_record.md). Stage 2c (Lucy Your View integration, CP9.7-B) formally accepted within its implementation boundary (P9-CP97-2C-ACCEPT, after the closure refinements P9-CP97-2C-REFINE): [`cp97_stage2c_record.md`](phase9_cp97/cp97_stage2c_record.md). Decisions D-1 (durable shared proposal state in Stage 2c+, +1–2 h), D-2 (conditional collaborative assessments ineligible as a whole) and D-3 (reload and version-conflict refresh; authenticated browser validation in Stage 2d) approved. Stage 2c+ (durable approval records, shared proposal state, transactional integrity; `app_0016` source) formally accepted and closed (P9-CP97-2CPLUS-ACCEPT), with the approved `FOR NO KEY UPDATE` run lock, the accepted worker-local reassessment signal (CP9.10 review before wider Lucy or Jenkins access) and the external baseline guarantees: [`cp97_stage2c_plus_record.md`](phase9_cp97/cp97_stage2c_plus_record.md) §12. `app_0016` has run only on the disposable test cluster. The application path stays disabled until the migration is separately authorised and executed, Stage 2d authenticated validation passes and the owner authorises activation. Stage 2d (edition parameter provenance K-7, authenticated application, reload and stale-tab validation, Stage 2a PostgreSQL validation, reuse notice, consolidated Workstream A regression; one Stage 2c registry defect corrected) formally accepted and closed (P9-CP97-2D-ACCEPT), with the Match Lab summary ribbon refinement: [`cp97_stage2d_record.md`](phase9_cp97/cp97_stage2d_record.md). **Workstream A is complete for offline implementation and deterministic integration validation**; live behavioural acceptance, live use of the proposal tool, the targeted research run, Workstream B (Stages 3a and 3b), the final integrated CI and CP9.7 acceptance remain outstanding. Production applying stays disabled. Stage 3a (independent read-only portfolio review, Workstream B; standing requirement P9-LUCY-PORTFOLIO-EDU) formally accepted and closed (P9-CP97-3A-ACCEPT), with the `part` argument, the `backend.db` snapshot helper and the overview-completeness clarification (P9-CP97-3A-DECISIONS, P9-CP97-3A-CLARIFY): [`cp97_stage3a_record.md`](phase9_cp97/cp97_stage3a_record.md). Stage 3b (read-only hypothetical portfolio comparisons, `portfolio_what_if`; standing requirement P9-LUCY-WHATIF-OPTB, "Explore alternatives. Explain trade-offs. Leave the decision with the owner.") formally accepted with its four architectural decisions and the clarification (P9-CP97-3B-ACCEPT, P9-CP97-3B-CLARIFY): [`cp97_stage3b_record.md`](phase9_cp97/cp97_stage3b_record.md) §21. **Workstream B is closed** (Stages 3a and 3b and the consolidated regression). Standing compatibility requirement: any future fitting-method change must assess its effect on historical hypothetical reconstruction (compatible versioned calculation, or withhold). CP9.7 remains incomplete. Stage 4A (preparation and readiness: [`cp97_stage4a_readiness.md`](phase9_cp97/cp97_stage4a_readiness.md), owner guide [`cp97_stage4_owner_guide.md`](../evaluation/cp97_stage4_owner_guide.md)) found and corrected a turn-reservation defect (input allowance 64,000, US$0.19 per turn) and prepared the evaluation-only `--your-view-apply` launcher option; both accepted for offline implementation (P9-CP97-4A-RESOLVE). Stage 4A stays CONDITIONALLY READY until the Mac, data, pricing and ledger checks are done. Stage 4B (live execution in three launcher sessions), Stage 4C (one integrated CI run) and CP9.7 acceptance are outstanding and not authorised. Remaining: Stage 4 about 3.5–4.5 h; Phase 9 about 64–104 h.

> **CP9.7 formally accepted and closed (owner, 15 Dec 2026; P9-CP97-CLOSED).** The final architecture is the Option B current assessment. The final accepted implementation is `eb82ac9`, accepted on integrated CI 245 (run `49543970672`, `a35088b`: 6,401 passed, 0 failed, 4 skipped). Closure record: [`cp97_closure_record.md`](phase9_cp97/cp97_closure_record.md). **CP9.8 is next and awaits explicit authorisation.**

> **CP9.8 status (15 Dec 2026).** Stage A (architectural investigation) formally accepted (P9-CP98-A-ACCEPT): [`cp98_stage_a_report.md`](phase9_cp98/cp98_stage_a_report.md); owner decisions P9-CP98-D1 to D12. Stage B (Voice Foundation) authorised for offline implementation (P9-CP98-D10). **Stage B accepted offline (16 Dec 2026; P9-CP98-B-ACCEPT);** Gate L1 cap US$2.50 approved in principle (P9-CP98-L1-CAP); preparation authorised (P9-CP98-L1-PREP). Gate L1 execution, Stages C, D and F are separately authorised. **This amends §4.2 and §11:** Talk uses an `AgentSession` for audio only around the existing turn engine (D1), and final recognised utterances and Lucy's replies are kept as ordinary weekly conversation records (D5); raw audio, interim transcripts and speech content in logs remain prohibited.

## 10. Usage safeguards and cost controls (D-7)

### 10.1 Initial design settings

All are configurable settings (environment or settings class), not constants.

| Setting | Initial value |
|---|---|
| Lucy monthly operating budget (in-app ceiling) | US$50; when reached, new investigations and voice sessions are blocked |
| Feasibility spike cap | US$15 (separate) |
| In-app alerts | US$25 and US$40 month-to-date (shown in the Lucy panel and the `diski9 lucy usage` CLI) |
| Active sessions per user | 1 |
| Concurrent investigations per user | 1 |
| Web searches per investigation | 12 |
| Research timeout | 180 s (P9-T5R2-D3; reconciled by D-5-3, 4 Dec 2026; was 120 s) |
| Automatic retries | none (D-5-3; a retry is a new, user-initiated run; was 1 transient) |
| Voice session duration | 60 minutes, extendable after confirmation |
| Voice idle timeout | 10 minutes |
| Transcripts and audio | not stored |

**Proportionate extras (proposed defaults, configurable):**
- a token cap per investigation (about 150k);
- a daily investigation cap (15);
- text idle end (30 minutes);
- global concurrency (2 while owner-only).

The **usage ledger** records estimated cost per call (model tokens, search calls, STT minutes, TTS characters, session minutes) using a configurable price table. There is no dashboard or billing system. Any budget increase needs owner approval.

### 10.2 Vendor spending controls

Do not rely on vendor alerts alone. Verification status is given in section 14.4. The in-app ceiling is the primary enforceable control. Vendor hard limits are a backstop where they exist.

## 11. Privacy, retention and licensing

- **No audio recording** (no LiveKit egress; the CP9.6-F worker subscribes to no track and `app_0015` has no audio column). Text conversations are kept only for the current research week (D-3a, implemented CP9.6-F), then deleted; no other transcripts are stored. Conversation, research and discussion text never reaches the logs (tested).
- The ledger keeps counts and estimated costs only. Research runs keep structured findings, citations and values.
- **Retention:** research runs, revisions and the usage ledger are kept for **13 months** (D-3), then purged by a scheduled purge (implemented at CP9.2; job wiring is subject to the Phase 6 scheduler approvals).
- **Licensing:**
  - Research runs store **citations** (URL, title, publisher, date) and Lucy's **own summaries**, not copied page text.
  - OpenAI requires prominent, clickable citations for web search results **[V]**.
  - Retention of third-party content is to be confirmed against OpenAI's terms at CP9.2 **[A]**.
- **Provider data handling** (owner review per D-14):

| Provider | Handling |
|---|---|
| OpenAI | API data not used for training by default; abuse-monitoring logs up to 30 days; web search not zero-retention eligible **[V]** |
| Deepgram | the `mip_opt_out` parameter excludes requests from model improvement; its price effect is unknown **[U]** |
| Cartesia | may retain content under its data processing agreement unless on Enterprise zero retention **[S]**; its terms allow training on inputs and outputs unless the customer opts out (§5.3(c)) **[V]**, so opt out during setup |
| LiveKit | media is relayed, not recorded |

- **Presentation Mode** hides the account menu, username, email and diagnostics. It shows the AI disclosure and the virtual-credit framing.

---

## 12. Checkpoint plan, acceptance criteria and estimates

Estimates are indicative hours including owner review. Revised after D-1 to D-14.

| CP | Scope (summary) | Revised | Earlier (2 Dec review) |
|---|---|---|---|
| 9.1 | (a) this design record and register; (b) feasibility spike with scripts, checklist and owner-run sessions | **18–28** (a: 8–12; b: 10–16) | 16–26 |
| 9.2 | Research framework: generated methodology, State A/B variants, output schema and validators, State gate, market-free projection, `app_0013` `lucy` schema (runs, revisions, ledger, sealed-run trigger, 13-month purge) | **10–16** | 10–16 |
| 9.4 | Internal tools: essential 12–18; optional historical 4–8 | **16–26** | 16–24 |
| 9.5 | External research: web search wrapper, domain policy, citations, source date and pre-kickoff check, untrusted-content handling, budgets. **No API-Football work.** | **14–22** | 18–30 |
| 9.6 | Text experience: worker (text mode), session endpoint, Lucy tab (two columns), dock, Ask Lucy from Match Lab, orb states, research panel with progress and cancel, unavailable state. Reuses the Match Lab category cards and guidance, `prob_bars`, the comparison and breakdown tables, the `ch-card` styles, the icon set and the theme tokens | **26–40** | 30–45 |
| 9.7 | Your View integration (proposal card, replace-not-accumulate, refusals, save) plus **9.7-A State B rule change** (8–14) | **22–36** | 14–22 |
| 9.8 | Voice: STT and TTS, turn detection, barge-in, mute, stop and end, timeouts, keyterms, audio-reactive orb, reconnect, Chat fallback | **20–32** | 20–32 |
| 9.9 | Presentation Mode as a view layer over stored runs and the deterministic preview (Views 1–4 plus portfolio; manual and allowlisted voice navigation) | **20–30** | 22–34 |
| 9.10 | Security, evaluation, provider-failure drills, API-Football prohibition proof (A-API), Phase 8 reconciliation (if not earlier), full CI, closure | **17–26** | 16–24 |
| **Total** | | **163–256** | 162–253 |

**Why the total barely changes:**
- Removing API-Football (−4 to −8 h) and reusing UI (−4 to −5 h) are offset by the approved State B rule change (+8 to +14 h), the conversational spike sequence and the account checklist (+2 h), and the A-API proof (+1 to +2 h).
- The estimate is not artificially reduced.
- It is not a budget or a deadline.

**Sequence (revised, P9-SEQ):**
- 9.1(a) (accepted) → provider account setup → 9.1(b) → 9.2 → 9.4 → 9.5 → 9.6 → 9.7 → 9.8 → 9.9 → 9.10, each individually authorised.
- Phase 9 **pauses** when required for CP4B (7 Dec), CP4C and the formal Phase 8 closure, followed by the approved ordinary merge of Phase 8 into this branch. It resumes afterwards.
- **CP9.7-A waits for that reconciliation point.** Where the order allows, the rest of CP9.7 (the proposal card and the apply path) may run before it.

### 12.1 Acceptance criteria by checkpoint

**9.1(b) spike** (owner-run; targets agreed):

| Area | Target |
|---|---|
| Voice latency | median first audio within about 2 s of the end of the owner's speech, in a quiet room |
| Interruption | speech stops within about 0.5 s |
| Football terminology | at least 90% of a 30-term list (clubs, players, analytical terms) transcribed correctly with keyterms, owner's South African accent |
| Research | a run completes in at most 90 s and costs at most US$0.60 |
| Conversation | the conversational sequence (section 13) is rated acceptable by the owner, including a natural conversation followed by a **spoken** research request (no button), research completion and spoken discussion of the findings (section 6.6) |
| Platform | text-only mode works; the model's availability, structured outputs and tool use are confirmed |
| Spend | total under US$15; no production data; no API-Football requests |

**9.2:**
- invalid outputs rejected: ranges, steps, missing categories, combined goals outside 0–10, any Section D value;
- State C refused at the operation;
- projection property test (no odds keys or values);
- sealed runs immutable at the database level; revisions append-only;
- the purge removes rows older than 13 months.

**9.4:**
- every numeric tool output equals the existing service result on golden fixtures;
- `market_comparison` refuses before the seal;
- portfolio tools expose only the caller's own data;
- coverage and freshness disclosed;
- no SQL from the LLM.

**9.5:**
- injected instructions in fake sources are ignored and never cause a tool call;
- search and token budgets enforced;
- each finding has a source or the class "unavailable";
- post-kickoff sources flagged;
- citations captured as URL, title, publisher and date.

**9.6:**
- guests and non-entitled accounts refused at the endpoint;
- the app builds and the full suite passes **without** the `lucy` extra installed;
- conversation survives tab navigation;
- State C: button hidden and refused on the server;
- research started by the Analyse Match button, a text request and a voice request runs the same operation with the same limits, and the research panel updates in all three cases (section 6.6);
- natural variations of the request are recognised; an ambiguous fixture produces a clarifying question, not a guess;
- citations clickable;
- "Lucy unavailable" isolation.

**9.7:**
- replace-not-accumulate;
- untouched categories and Section D preserved;
- stale, preserved or incompatible proposals refused (D-9);
- version conflicts handled;
- no save without an explicit click;
- ML-01 browser check;
- **9.7-A:** the State B value rule with the worked example (+7.1 pp, +10.29%), no model column in State B, the unadjusted-view rule, the European case, terminology consistent with Training Ground.

**9.8:** the owner's rehearsal checklist (accent, names, interruptions, latency medians), visible transcripts, shared Chat and Talk context, reconnect and fallback, and a voice-initiated research request mid-conversation without the button (section 6.6).

**9.9:**
- every voice command maps only to an allowlisted presentation tool;
- the market reveal is refused before the seal in State A;
- State B labelled subjective;
- a privacy screenshot check (no account data or diagnostics);
- 16:9 and OBS-compatible;
- the simulated 15-minute episode: historical question, domestic State A, eligible State B, portfolio review.

**9.10 and phase exit:**
- evaluation set (about 10 upcoming fixtures, owner-rated);
- historical Q&A accuracy against the store;
- leakage and prompt-injection tests;
- each provider unavailable leaves Diski 9 fully functional;
- safeguards verified;
- **A-API:** the static import-graph test, the no-credential start check and the runtime zero-provider-call test (section 5) all pass, proving no Lucy operation can initiate an API-Football request or trigger ingestion;
- full CI green;
- owner acceptance.

**Three distinct readiness levels (D-10):**

| Level | Meaning |
|---|---|
| Phase 9 engineering acceptance | CP9.10 |
| Private local recording readiness | 9.8 and 9.9 accepted, Cartesia commercial plan active, local data freshness acceptable, which needs separately authorised refreshes |
| Production deployment readiness | Phase 6 CP3 onwards: VPS credentials, egress, resources, roles, scheduler for the purge |

### 12.2 Testing approach

- **Fakes, not providers.** Scripted fake LLM and search responses, recorded fixtures and deterministic golden fixtures. No network in CI.
- **Manual live tests.** Live evaluations carry a `live` marker, are excluded by default and are run manually with owner approval.
- **CP9.2 regression strategy (owner, 3 Dec 2026, P9-CP92-TEST-STRATEGY).** CP9.2-A, B and C each run cumulative targeted regression, lint, formatting, dependency-isolation and API-Football guard checks, and the complete offline spike suite. CP9.2-C adds migration, persistence, access-control and database-security tests. Intermediate commits use `[skip ci]`. **One authoritative full GitHub CI run follows CP9.2-C**, before final CP9.2 acceptance. The final criteria are not waived or reduced. Sub-stage acceptance is provisional until that run passes.
- **CI budget.** CI currently uses about 55 of 75 minutes. The Lucy test addition targets under 3 minutes, with no voice browser journeys; voice relies on the owner's checklists.

## 13. Feasibility spike (CP9.1(b)) plan

> **Status (3 Dec 2026): Test 5 and CP9.1(b) ACCEPTED for technical feasibility with owner-approved exceptions. Baseline: `a48a1e1`, personality `4a73b5ea3948cb07`, 391 offline tests. Closure record: finding 33 below (P9-CP91B-CLOSE). Not production readiness; deferred items are assigned to CP9.2, CP9.5, CP9.6, CP9.7 and CP9.8.**

**Stage 1 authorised and prepared (3 Dec 2026, P9-CP91B); Stage 2 (live calls) awaits owner authorisation.** Under P9-SEQ, the spike no longer waits for Phase 8 closure. It starts only after the provider accounts and settings have been reviewed and the owner explicitly authorises it. It pauses if it overlaps the CP4B, CP4C or closure activities.

**Stage 1 deliverables** (`spikes/lucy/`, see its `README.md` and `LIVE_TEST_PLAN.md`): credential-file script, isolated virtualenv (LiveKit Agents 1.9.1 with the OpenAI, Deepgram, Cartesia, Silero and turn-detector plugins; `openai` 3.62.2; `livekit-api` 2.0.1; Python 3.12), a transport-independent core with read-only tools, the research operation (Responses API, hosted web search, strict JSON schema, seal before reveal), one LiveKit worker for Chat and Talk, a localhost-only test page, a speech-recognition term test, a conservative local spending guard and offline tests.

**Stage 1 findings (verified from package source or official documentation unless marked):**
1. `diski9.odds.value` imports `diski9.api_football.markets`, and that package's `__init__` loads the API-Football client (httpx, settings). Lucy code therefore cannot import `odds.value` under the A-API rule as it stands. The spike mirrors the three one-line formulas and tests them against the production source. **For CP9.4:** move the market enums out of the `api_football` package (or import them without its `__init__`) so the worker can reuse `odds.value` directly.
2. `lab.py` imports Dash and `odds.value`, so the worker cannot import the Match Lab constants either. The spike mirrors them with an `ast` drift test. CP9.4 needs a small dependency-free constants module that `lab.py` imports.
3. LiveKit Agents defers session recording to the server-side setting when `record` is not given, and uploads session reports when recording is on. Lucy must always pass `record=False` (tested).
4. The newer `livekit.agents.inference.TurnDetector` is a hosted LiveKit Inference service. The spike keeps the local ONNX turn detector (deprecated in 1.9.1, but no extra remote data flow).
5. Deepgram Nova-3 has no `en-ZA` model. The spike uses `en` with keyterm prompting; Flux (`flux-general-en`) is the fallback.
6. `filters.blocked_domains` for web search is documented but not in the `openai` SDK types. The spike sends it and falls back to citation flagging if it is rejected **[U, live test A4]**.
7. Upcoming fixtures in the local store have no stored odds (odds collection ran 15–17 Nov), so post-seal comparisons in the spike use owner-entered reference prices. The store's latest ingestion is 16 Nov 2026.
8. Cartesia Free's 20,000 credits (about 20–25 minutes of speech) are the tightest spike constraint; voice output pauses locally at 18,000.
9. LiveKit's agent session minutes apply to agents deployed on LiveKit Cloud; metering of a self-hosted worker is confirmed in the live test **[U]**.
10. **Live Test 1b (3 Dec 2026), corrected after the rerun at `7285638`:** `gpt-6.2-sol` is available; Responses API + `web_search` + strict JSON schema + `filters.blocked_domains` work together (6.4 s, 1 search). Root cause of the first tools failure: LiveKit's OpenAI plugin 1.9.1 sets a reasoning effort automatically only for gpt-5.x names, so for `gpt-6.2-sol` the API default reasoning applied. Observed API behaviour for `gpt-6.2-sol`: on **Chat Completions** function tools are rejected whenever reasoning is on, and `reasoning_effort="none"` is rejected (supported: low, medium, high, xhigh), so Chat Completions cannot carry Lucy's tools with this model; on the **Responses API** `none` is rejected (supported: low, medium, high, xhigh, max) and **`low` passes**: cold first token 2.98 s, warm 0.95 / 1.04 s, tool turn 1.07 s with the correct `list_fixtures` call, 1,058 input tokens on the first turn. **Spike default:** conversation on the Responses API (`openai.responses.LLM`, WebSocket) with reasoning `low`, `store=false`, Standard tier; research unchanged (Responses API, model default reasoning). Unsupported combinations are refused before any provider call. These are LLM first-token times only; the ~2 s first-audio target is assessed end-to-end (Deepgram + LiveKit + Cartesia), with cold and warm turns recorded separately.
11. LiveKit's Chat Completions plugin accepts `store=False` but does not send it (its Responses plugin does). This no longer affects the default configuration; the Chat Completions branch still sends `store: false` explicitly (`extra_body`) should a future model use it. With `store=false` the Responses plugin sends the full context each turn (no server-side conversation state), verified offline.
12. **Live Test 1 accepted (P9-CP91B-T1-ACCEPT):** on the owner's rerun at `696dfa8` the default conversation (Responses, reasoning `low`) gave a cold first token of 3.78 s and warm 1.12 / 1.35 s, with the tool call correct and no unclosed sessions. Cartesia `sonic-3.6` worked with both `2025-04-16` and `2026-08-14` (non-streaming, so these are not time-to-first-audio figures; the plugin's version is unchanged). Deepgram Nova-3 transcribed synthetic audio (confidence 0.983) with `mip_opt_out=true` in the request. Cartesia credits are tracked from the owner's dashboard balance (19,298 before testing).
13. **Live Test 2 accepted (P9-CP91B-T2-ACCEPT), private feasibility testing only.**

    | Control | Verified in code | Confirmed in vendor dashboard | Open |
    |---|---|---|---|
    | OpenAI storage and sharing | `store=false`, Standard tier (conversation and research) | Zero Responses logs; Chat Completions logging off; three data-sharing settings off; $15 limit locked | Abuse-monitoring retention (up to 30 days); no zero-retention claim |
    | Deepgram model improvement | `mip_opt_out=true` on worker and test requests | Request details show MIP opt out: True; no audio or transcript replay seen; auto-reload off | Retention duration; price effect of opting out |
    | Cartesia training | No request-level control exists | Model Training disabled (account setting); no generation history seen | Default retention; whether the setting covers API requests |
    | LiveKit recording and observability | `record=False`; no egress; 10-minute tokens | Agent Observability off; EU region; zero egress, sessions and cloud agents; $0.00 | Metering of a locally hosted worker (Test 5) |
    | Spend | Shared, file-locked ledger with ×1.25 factor; $10 stop | OpenAI $0.04; Deepgram $0.00029; Cartesia 19,298 → 19,208 (matches local count) | OpenAI dashboard lag; re-reconcile at later gates |
14. **Live Test 3 accepted (P9-CP91B-T3-ACCEPT):** the initial feasibility voice is **Anele – Bright Presenter** (Cartesia stock voice, South African English, `sonic-3.6`), an owner-led qualitative choice from six candidates. Credits matched the dashboard exactly (19,208 → 16,334). The worker reads the selection from `local/voice_selection.json`. Production voice acceptance is deferred to the live conversation tests; Cartesia Pro is still required before any commercial publication (P9-D14).
15. **Test 4 run 1 and scorer v2 (P9-CP91B-T4-FIX):** run 1 (Nova-3, MacBook built-in microphone, owner with congestion) scored ON 82.76 % and OFF 68.97 % under scorer v1, which had defects (premature phrase advance, missing number and compound equivalents, lower-case terms not sent as keyterms). Run 1 is kept as provisional; the repeat uses scorer v2, and the 90 % threshold is unchanged. Test 5 adds a separate conversational-understanding measure (resolve clear references, clarify ambiguous ones, never act on an unresolved fixture).
16. **Test 4 run 2 (P9-CP91B-T4-RESULT):** with scorer v2, Nova-3 with keyterms reached 87.93 % (51/58) and Flux 77.59 % (derived), so the 90 % target is **not met**. Nova-3 with keyterms is the provisional preferred speech model. The runtime privacy check now also covers Flux. Conditional closure of Test 4 is proposed, with recognition to be revisited before Phase 9 final acceptance.
17. **Test 4 conditionally accepted (P9-CP91B-T4-ACCEPT):** recognition **not met, open** (Nova-3 with keyterms 87.93 %). It is repeated no later than CP9.8 with the YouTube microphone at the unchanged 90 % threshold. The provider logs confirm models, keyterms and MIP opt-out for Nova-3 and Flux. **LiveKit metering limitation (non-blocking, revisit before production):** the dashboard shows rooms, participants and sessions (no cloud agents, $0.00) but not exact connection minutes; room durations (about 18 min 42 s) are not billable minutes.
18. **Test 5 prepared (P9-CP91B-T5-PREP):** the spike resolves spoken and typed fixture references with a read-only lookup, confirming fuzzy matches and asking about ambiguous ones. Research can only follow a resolution, and runs that don't are flagged. Conversational understanding is measured separately from recognition: at least 10 clear references with at least 90 % resolved, at least 2 ambiguous ones all clarified, and zero wrong.
19. **Test 5 run 1 review (P9-CP91B-T5-R1), Test 5 open:**
    - Cartesia undercounted streamed speech by 1,230 credits. LiveKit only reports characters for segments whose final audio arrives, so credits are now charged at `tts_node`.
    - LiveKit participant minutes count both the browser and the local agent (×2 the room minutes).
    - At least three research requests were made, so researched fixtures are now reused.
    - "Analyse the match" resolves from conversational context.
    - Recurring commitments are tracked separately from usage estimates; counting them against the cap (an effective stop of $5) awaits approval.

20. **Run 1 evidence review (P9-CP91B-T5-R1-REVIEW):**
    - LiveKit participant minutes reconcile (117 vs 118); hosted-agent metrics are not displayed, which is not a measured zero.
    - Latency targets for first speech, browser interruption and research time are not met.
    - The worker measure under-states perceived delay (voice-activity silence detection), and the speaker-echo artefacts in the browser measure are fixed (detector v2).
    - The LLM connection is prewarmed.
    - Recommended budget basis: subscription cash plus non-plan variable estimates against the $10 stop; it awaits approval.

21. **Test 5 Run 2 review and offline remediation (P9-CP91B-T5-R2-REVIEW), Test 5 open:**
    - **Research failure, Chelsea–Liverpool. Cause: the 120 s research timeout, strongly corroborated (owner's timing log: `elapsed_s` 120.0; see finding 22). Why the provider took longer than 120 s is still unknown.**
      - Evidence: research started at 12:41:46 and was still running at 12:42:22. Status was asked again at 12:43:26 (the reply was not recorded). The failure was announced at 12:43:55. The local timeout would have fired at about 12:43:46, and the announcement follows a failure by a few seconds.
      - Why nothing was visible: the old code passed `str(exception)` to Lucy, and a timeout's string is empty. That explains why there was no reason and no traceback. A failed task produced no other terminal output.
      - Alternatives not excluded:
        - an incomplete response at the 6,000-token output cap, which includes reasoning tokens;
        - a provider-side failure.
      - The event-loop warning (123 ms of Pydantic schema building, three seconds after the start) is **not** a cause; it is now pre-warmed.
      - Changing the conversational fixture during the run (the Sundowns lookup) **could not** affect it: the run used its own extract and task.
      - The owner can confirm from the Run 2 timing log with `metrics_log research`. An `elapsed_s` of about 120 s confirms the timeout.
    - **Remediation:**
      - every failure now carries a stage (`reserve`, `request`, `thinking`, `searching`, `writing`, `awaiting_final`, `parsing`, `validating`) and a reason code; provider text never travels;
      - incomplete and failed responses are failures, never partial findings;
      - the stream is closed on every exit;
      - measured usage is charged when the provider reported it, otherwise the pessimistic reservation;
      - each operation is bound to its fixture and an input SHA-256, which is checked and sealed;
      - the panel shows pending, running, completed, failed and cancelled operations, and research status keeps the session's history;
      - a failed fixture is never retried without the owner's explicit consent (`fresh=true`);
      - the timeout is proposed at 180 s, configurable (P9-T5R2-D3); the < 90 s target is unchanged;
      - no new automatic retries.
    - **Privacy:**
      - LiveKit DEBUG logs printed the full conversation (`lk.pii.text`, `lk.pii.user_transcript`, `lk.pii.input`, `lk.pii.arguments`) to the terminal. They were not transmitted: `record=False`, and there is no telemetry exporter.
      - They stayed in the terminal scrollback, held in memory, which macOS may restore with the window.
      - Now every `lk.pii.*` and GenAI content field is scrubbed from every log record, including records forwarded from job processes, and the default log level is INFO.
      - Provider errors are classified by type, never by message.
    - **Accounting:**
      - the Responses API reports usage only on completion, so an interrupted chat reply was never charged locally although OpenAI bills it;
      - such replies are now charged conservatively (last prompt size plus the full 600-token output cap);
      - the ledger keeps spend per label, separating research, lookup and chat.
    - **Instrumentation:**
      - per-turn latency is also logged from LiveKit's supported `ChatMessage.metrics` (`turn_msg`), beside the deprecated `metrics_collected`, for comparison before migration;
      - research medians exclude failed runs;
      - duplicate interim transcript lines are fixed: the browser keyed messages by stream and now keys them by `lk.segment_id`.
      - These are instrumentation and display changes. The only performance changes are the type pre-warm and the timeout.
    - **Personality:**
      - shared rules, a per-assistant personality (Lucy; Jenkins later) and a local private owner profile (display name, optional spoken form, keyterm) are now separate layers;
      - Lucy's profile adds forms of address ("love", "my dear"…), occasional varied nicknames, banter and tone-reading. Nothing is scripted;
      - forms of address are removed before fixture resolution: "darling" can never match Darlington.
    - **Targeted fact-check (`fact_check`):**
      - narrow web-search questions answered with source and date, and a status of verified, conflicting or unavailable;
      - capped at 3 searches, 1,500 output tokens, reasoning low and 45 s;
      - per session: 8 lookups and a $1.00 cap by default (Run 3 proposes 6 and $0.60), with a session cache;
      - odds questions are refused;
      - it never starts research or changes findings.

22. **Run 2 evidence, remediation review and Run 3 preparation (P9-CP91B-T5-R2-EVIDENCE, P9-T5R2-DECISIONS), Test 5 open:**
    - **Research failure:**
      - Strongly corroborated as the 120 s timeout: the owner's `metrics_log research` shows session 88c14d52, outcome failed, elapsed 120.0 s, with no runs left open.
      - The stage and reason fields are null because Run 2 predates the diagnostics.
      - **Still unknown:** why the provider needed more than 120 s. It could be more searches, longer reasoning or provider latency. The successful runs took 94.0, 90.0 and 103.2 s (8, 10 and 8 searches), so this run was slower than all three.
      - Run 3 records stage, searches and seconds for every run.
    - **Accounting of the failed run:**
      - Under the code at the time, it was charged the full pessimistic reservation: 150,000 input tokens, 6,000 output tokens and 12 web searches, $0.48 before the factor ($0.60 with it). Its actual searches were never reported.
      - The local search total of 39 is 26 from the three successful runs, plus the 12 reserved, plus 1 from an earlier check.
    - **OpenAI over-estimate:**
      - Local, before the factor: $1.5766. Dashboard: $1.09. Difference: $0.4866.
      - Almost all of the difference ($0.48) is the failed run's pessimistic charge. Within about $0.01, the dashboard is consistent with the timed-out request having been billed little or nothing, or with that cost not yet showing.
      - Offsetting in the other direction: interrupted chat replies were not counted before the Run 2 remediation.
      - The conservative treatment and the ×1.25 factor are kept; no reduction.
    - **Reconciled in Run 2:**
      - Cartesia: 7,568 credits used vs 7,585 counted locally (+0.22 %, conservative), so the counting at `tts_node` is validated incrementally. The historical 1,230-credit undercount stays recorded.
      - Deepgram: +$0.12261 vs $0.12071 local before the factor (1.55 %).
      - LiveKit: 158 = 158 participant minutes; hosted-agent minutes not displayed (not a measured zero).
    - **Budget:** cash $5.00; resource estimate $4.326; cap-relevant $7.535 (enforced); headroom $2.465; $7.465 under the cap.
      - The browser footer showed the resource estimate; it now shows the enforced basis and headroom.
      - The report's `headroom_to_local_stop_current_usd` (5.67) measured the non-enforced basis. It is replaced by `headroom_to_local_stop_usd` on the enforced basis, plus a labelled `not_enforced_comparison`.
    - **Run 2 audio condition:** MacBook speakers and built-in microphone, not headphones as approved. All latency figures are cumulative over Runs 1 and 2 and are not independent Run 2 measurements.
    - **Acceptance matrix after Run 2:**

      | Criterion (unchanged) | Evidence | Status |
      |---|---|---|
      | Understanding | Owner-observed: clear 10/10; ambiguous 2/2 ("the Manchester game", "the English game"); unavailable 1/1 (Barcelona v Celta); 0 wrong; 0 research on unresolved. No automated counts. | Met on owner observation |
      | Interruption about 0.5 s | Owner: 4 good, 1 delayed, 0 failed; browser (speakers) n = 2, median 1.34 s | Unverified numerically |
      | First speech about 2 s | Cumulative: worker 2.74 s (n = 97); server first audio 3.65 s; browser 5.31 s; speakers warm 6.20 s (n = 39) | Not met |
      | Research < 90 s | 94.0, 90.0, 103.2 s; 1 timeout | Not met |
      | Research cost < $0.60 | Median $0.3165 (n = 3) | Met |
      | Reuse | Not reached | Unverified |
      | Typed full research | Not reached | Deferred (D1) |
      | Cartesia counting | +0.22 % conservative | Met (incremental) |
      | Recognition ≥ 90 % | 87.93 % | Not met (CP9.8) |
      | Failure handling, log privacy, profiles, fact-checks, transcript, footer | Offline only | Unverified live |
      | Personality qualities | Owner-led only | Unverified live |
    - **Section B clarification:**
      - The approved Match Lab methodology (the `lab.py` text mirrored in the spike) already says form, position and head-to-head are *partly* reflected, and allows adjustment for what the data misses.
      - The Run 2 remediation's conversational rule ("results, form and positions are not grounds for an adjustment") overstated this and is corrected to: no double counting, not a blanket ban.
      - Information up to the baseline's cutoff is never counted again. For the model baseline, that cutoff is the latest stored result kickoff, now passed to research as `baseline_information`. A market-implied baseline reflects public information up to its capture time.
      - New, relevant, verified information after the cutoff may justify an adjustment within the unchanged limits and increments, but not automatically. The rationale must say why it is incremental and material.
      - Fact-checks never modify research, probabilities or selections; any revision stays a proposal for approval.
    - **Understanding recorder:** gains an `unavailable` kind, reported separately and never counted as ambiguous.

23. **Run 3 conditional approval and final personality refinements (P9-CP91B-T5-R3-APPROVE), Test 5 open:**
    - The offline remediation at `b0372e0` is accepted, subject to local verification.
    - **Run 3 approved, conditional on readiness checks:**
      - at most one paid research run (contextual voice research on Chelsea–Liverpool);
      - at most 6 paid lookups and $0.60 of buffered lookup spend;
      - reuse with no paid searches, and Chat/Talk continuity;
      - about 25 minutes;
      - at least $2.25 headroom;
      - $10 stop, $15 cap, 2,000-credit reserve and 180 s timeout;
      - expected $1.00–1.30, worst case about $2.17.
      - The targets are unchanged.
    - **Section B, governing principle:** avoid double counting information already reflected in the selected baseline. The baseline information cutoff is *evidence* of whether information is incremental, not proof: earlier information may still be missing from the baseline, and later information may already be reflected. The approved methodology, limits and approval controls are unchanged. No implementation conflict was found; only the spike's conversational and research instruction text changed.
    - **Identity:** Lucy's personality gains an explicit identity layer.
      - She knows her name from the start.
      - She is a female AI football research assistant and co-presenter, whose role covers research, analysis, challenge and banter.
      - She is the owner's private assistant.
      - She introduces herself naturally when it fits.
      - She is a distinct character from any other assistant.
      - The owner's name (Desi, D-E-S-I) still comes only from the local owner profile.
      - The three layers (shared rules, personality, owner profile) are unchanged. Nothing owner-specific is in the shared layer, and a second personality inherits none of Lucy's identity or banter.
    - **Forms of address:**
      - "young lady" is added to the recognised terms (with "Lucy", "love", "sweetheart", "my dear", "darling" and "dear").
      - Removal is now phrase-based and context-sensitive: a term is removed only as a whole phrase, together with a directly preceding "my", and never when it is part of a stored team or competition name at that position ("Young Boys", "Lady Bay Rovers", "Dear Valley" are kept).
      - Offline tests cover endearments as address, entities kept and contextual requests.
    - **Reciprocal banter:**
      - Lucy may occasionally answer "young lady" with "young man", and uses varied nicknames of her own (examples include young man, handsome, professor, Mr Expert, football genius and boss).
      - The owner's example exchanges are captured as tone guidance, explicitly not to be repeated verbatim.
      - There is no rotation or script.
    - **Measurement:** `LUCY_RUN_LABEL` stamps every metrics record, and `metrics_log --run run3` summarises a run on its own. `metrics_log audio <condition>` records the condition actually used, and the worker logs its effective limits. Existing measurement interfaces are unchanged. Instrumentation is not counted as performance.
    - **Privacy:** log scrubbing, INFO level, sanitised errors and research diagnostics remain enabled. Provider retention questions (OpenAI, Deepgram, Cartesia) remain OPEN and are listed by the privacy report.
    - **Tests:** 286 offline. Offline prompt tests are not evidence of live personality; the owner judges that in Run 3.

24. **Test 5 Run 3 review and offline remediation (P9-CP91B-T5-R3-REVIEW), Test 5 open:**
    - **Owner evidence (Run 3, 39 min 3 s, MacBook built-in microphone and speakers):**

      | Area | Owner assessment |
      |---|---|
      | Identity | Good: own name, owner's name, pronunciation of Desi, "young lady" |
      | Personality | Partial on name use, humour, challenge and responsiveness; **poor** on handling and returning affectionate address, "young man" and nicknames |
      | Interruptions | 5/5 good |
      | Fixtures | 10/10 clear, 2/2 ambiguous, 1/1 unavailable (all 13 recorded with run3) |
      | Fact-checks | 6/6 good. Not proactive; some repetition and delays |
      | Research | Completed: 116.7 s, $0.299003, 7 searches, 1 operation |
      | Challenge and reuse | 7/8 good |
      | Chat/Talk | 7/7 good |
      | Critical finding | "She just tells me the results … it's not a discussion" |
    - **A1. Metrics crash (confirmed and fixed):**
      - `metrics_log --run run3` raised `KeyError: 'e2e_latency'` because supported-interface `turn_msg` events only carry the fields LiveKit reported.
      - Replies with no preceding user speech (typed Chat turns, research announcements, the greeting) have no `e2e_latency`.
      - All summaries now accept only finite numbers. Missing, null, text and NaN values are counted as *not measured*, never as zero.
      - The deprecated `turn` and supported `turn_msg` measures are reported side by side, never pooled, and the raw records are untouched.
      - Run 3 statistics are recoverable by re-running the fixed command on the owner's Mac.
      - Not recoverable: lookup durations before Run 3 schema fields, LiveKit notices (new), and the time to audible acknowledgement.
    - **A2. Reuse:**
      - `research_reused` fires only when `start_research` returns existing findings. In Run 3, Lucy evidently answered the reuse request without calling it.
      - Whether she used the conversation history or `get_findings` cannot be determined, because `get_findings` was not instrumented. No event is fabricated.
      - Exactly one research operation is confirmed: one completed run, none left open, one ledger research entry.
      - `findings_retrieved` events now separate deterministic retrieval from conversational recall.
    - **A3. Interruptions:**
      - "Interruptions detected: 0" counts only LiveKit's *adaptive* detector metrics. That detector timed out (408) at 14:02:51 and fell back to local VAD, after which it emits nothing. **0 is not a measured count of interruptions.**
      - The worker measured 7 VAD-based stops (5 owner-led plus about 2 echo or backchannel events on speakers). The owner's 5/5 is evidence that the VAD fallback worked; the numerical target stays unverified on speakers.
      - **Privacy finding:** in `dev` mode, unless a mode is set, LiveKit enables the adaptive detector, which sends audio from overlapping speech to LiveKit's hosted inference gateway (`agent-gateway.livekit.cloud`). This processor was not in the privacy inventory.
      - The adaptive detector may also hold user transcripts while it classifies, a possible cause of "questions requiring repetition" before the fallback. This is a hypothesis.
      - `LUCY_INTERRUPTION_MODE=vad|adaptive` is added; the default is unchanged pending owner approval.
      - LiveKit fallback and sync notices are now logged as content-free codes.
    - **A4. Chat/Talk:** the 14:34:48 warning comes from Chat mode disabling audio output by design. LiveKit then passes text through unsynchronised and re-enables sync when audio returns (verified in code and an offline test). Context, research and interruption handling are unaffected.
    - **A5. Deprecations:**
      - The `turn_detector` plugin is to be replaced by `livekit.agents.inference.TurnDetector`. Whether that runs locally or in the cloud must be checked for privacy before migrating.
      - The Python `dev` CLI is to be replaced by the `lk` CLI (a new tool on the Mac). Production `start` mode disables the adaptive detector by default.
      - `metrics_collected` migration is held until after the D5 comparison.
      - No migrations were made.
    - **A6. Responsiveness:**
      - Measured causes await the recovered summaries.
      - Research took 116.7 s with 7 searches, against 90–103 s with 8–10 in Run 2, so search count is not the driver. Provider reasoning and latency are hypotheses.
      - Speed options (reasoning effort, search context size) stay deferred (D4).
    - **B. Conversational architecture (code inspection):**
      - Lucy's personality was about 18 % of a 1,724-word instruction stack.
      - A *shared* all-assistant style rule capped replies at one to three sentences and said "don't end every reply with a question".
      - The character text said a casual question gets a casual answer.
      - Nothing asked her to seek the owner's view or build on it.
      - Nickname guidance carried several stacked dampeners ("sparingly", "now and then", "most replies need none").
      - Finished research arrived with an instruction to relay the spoken summary.
      - Fact-check results came back with no adaptation hint.
      - The procedural rules were the last thing the model read.
      - The conversation model is unchanged: reasoning low, 600 output tokens.
      - The history is LiveKit's full chat context; interruptions truncate to what was spoken; mode switches do not change the instructions.
      - Whether these causes fully explain the behaviour needs controlled evaluation.
    - **C. Redesign:**
      - The shared layer keeps only voice-format and interruption rules.
      - Lucy gets her own "How you talk" section: direct answers first; a two-way discussion for opinions; varied ways of bringing the owner in; short discussion turns; no invented disagreement; analysis talked through rather than recited.
      - Nicknames are used the way a friend would, with "young man" as a running joke.
      - Finished research opens a discussion and fact-check results carry an adaptation hint.
      - A closing personality reminder sits after the rules.
      - All safeguards are unchanged.
    - **Acknowledgement before slow work (owner addendum):**
      - LiveKit starts tools as the function call streams and marks the speech done before awaiting the tool, so speech dispatched from inside a tool plays while the tool runs (code-verified).
      - `fact_check` and `start_research` take Lucy's own `acknowledgement` argument, dispatched at once with `session.say` (Chat shows it as text). It is sent only for real new work: not for cached, refused, reused or limit-blocked requests, and not if the model already spoke.
      - Optional spoken progress at 60 s and 120 s comes from the real operation state, only when the conversation is quiet (`LUCY_RESEARCH_PROGRESS_S`).
      - There are no scripts and no paid actions for show.
    - **D. Text-only evaluation:**
      - `scripts/text_eval.py`, with modes plan, dry-run and run (gated).
      - 6 synthetic multi-turn scenarios, synthetic owner name, mocked research and canned fact-checks.
      - Baseline (instructions at `40f75da`, via `git show`) is compared with the proposed instructions.
      - A human rubric (`eval/RUBRIC.md`).
      - Estimated about $0.22 per configuration buffered, capped cumulatively at $0.55.
      - Not run: needs owner approval.
    - **Budget, Run 3:**
      - OpenAI: local estimate $0.860 before the buffer vs $0.68 on the dashboard (+$0.180). The six conservative interrupted-reply charges come to $0.194 before the buffer: a plausible explanation, not proof. The buffer is kept.
      - Deepgram: $0.2363 local vs $0.23916 dashboard (−1.2 % before the buffer).
      - Cartesia: 11,742 counted vs 11,618 used (+1.07 %, conservative).
      - LiveKit: 78 vs 80 participant minutes.
      - Six paid lookups ($0.2756 buffered); the cached repeat and the odds refusal made no paid call, consistent with the ledger.
      - Cap-relevant spend rose by $1.37, to $8.906; headroom is $1.094. Run 3 ran 39 minutes against 25 planned.
    - **Region:**
      - "Brazil" is the `server_info.region` of the LiveKit Cloud server that accepted the worker's connection. LiveKit Cloud routes connections across its global network, so a project setting of EU is not evidence of EU-only processing.
      - The adaptive gateway's location is also unknown.
      - The EU claim is downgraded to UNVERIFIED pending the dashboard or LiveKit's documentation. This is not treated as a breach.
    - **Tests:** 320 offline. Mocked tests prove configuration and mechanics only, not conversational quality.

25. **Run 3 remediation accepted; controlled text-only evaluation prepared (P9-CP91B-T5-R3-ACCEPT), Test 5 open:**
    - **Acceptance.** The owner accepted the offline remediation at `4cdff20`. This is not acceptance of the personality, not closure of any performance or privacy requirement, and not closure of Test 5.
    - **Personality refinements before the freeze:**
      - **Warmth:** enthusiasm, curiosity, appreciation, encouragement, playful confidence and exploring angles together, independent of teasing or nicknames, and never flattery or automatic agreement.
      - **Active participant:** Lucy brings angles, surprises and hunches into the conversation unprompted.
      - **Nicknames:** no quotas or counts. She may invent her own. "Young man" is a recurring reply, never an automatic one, and she can start the banter herself.
      - **Numbers:** numerical discussion is required. She picks the meaningful numbers, explains them and discusses their size; she does not recite the report. The research announcement now carries the key deterministic numbers (largest adjustment; estimated goals and probabilities before and after the adjustments) with the instruction to quote them exactly.
      - **Unchanged:** acknowledgements, the direct-answer rule and the pacing rules.
    - **D2: local VAD is now the default (`LUCY_INTERRUPTION_MODE=vad`).** LiveKit's own resolver returns no adaptive detector when the session mode is "vad", so the hosted gateway is not contacted for interruptions (code inspection plus offline test).
      - The end-of-turn detector is local ONNX; it would only be remote if `LIVEKIT_REMOTE_EOT_URL` were set, which the spike never does.
      - Still cloud-processed by design: LiveKit media transport, Deepgram STT, OpenAI LLM and search, Cartesia TTS.
      - The privacy report rows were updated accordingly. Not verified live.
    - **Recovered Run 3 metrics (owner).** Worker interruption stops: n = 7, median 0.45, p90 0.90, max 8.54 s. Browser interruption stops: n = 3, median 1.68 s. Owner rating: 5/5 good.

      | Measure | n | Median | p90 | Max |
      |---|---:|---:|---:|---:|
      | Legacy first speech | 55 | 2.83 | 5.34 | 49.10 |
      | Server first audio | 56 | 3.15 | 12.53 | 50.74 |
      | Browser first audio | 51 | 4.90 | 8.00 | 14.56 |
      | LLM TTFT | 92 | 1.61 | 4.18 | 5.96 |
      | TTS TTFB | 57 | 0.59 | 0.65 | 1.00 |
      | End-of-turn | 61 | 0.72 | 0.90 | 42.82 |
      | Supported e2e (warm) | 52 | 3.64 | 7.90 | 51.43 |

      Six supported e2e values were not available. Fact-checks: 6 paid lookups (5 verified, 1 unavailable, 0 failed), median 9.69 s, max 11.48 s.
    - **Outlier analysis (offline):**
      - By definition, legacy first speech = end-of-turn + LLM TTFT + TTS TTFB. Its maximum (49.10) ≈ 42.82 (end-of-turn max) + 5.96 (TTFT max) + about 0.3 (TTS), which strongly suggests one conversational turn. Server first audio (50.74) and supported e2e (51.43) were plausibly that same turn too; this is not proven.
      - The 8.54 s worker interruption: the measure runs from the user starting to speak during Lucy's speech to Lucy leaving "speaking". If LiveKit treated that speech as not an interruption (too short, a backchannel, or a resumed false interruption), the value is the rest of Lucy's utterance, not a stop latency. This is a hypothesis.
      - The cause of the 42.8 s end-of-turn is not established. Candidates: the adaptive detector holding transcripts before its 14:02:51 fallback (code-supported possibility), a delayed STT final, or the agent being busy. It may relate to the questions that had to be repeated.
      - `metrics_log outliers --run run3` now lists each extreme with its time, nearby events (lookups, research, LiveKit notices, mode changes) and preceding agent states, and groups extremes within 15 s. It needs the owner's log.
    - **Corrections:**
      1. A cache hit for the repeated PSL question is **not established**. The summary records 0 cache reuses, so Lucy may have answered from the conversation history; "answered from the cache" was wrong.
      2. The six paid lookup records are confirmed. Their mapping to specific questions was an inference.
      3. The 94.0, 90.0 and 103.2 s successful research runs were in **Run 1**, not Run 2. Run 2's single research run timed out at 120 s.
      4. Run 3 audio was MacBook built-in microphone and speakers. The owner did not record it (`audio_condition_recorded: not recorded`); the browser reports "speakers". Both sources are now shown separately and never merged.
    - **Reporting refinements:**
      - Pooled speech-recognition accuracy is marked "not for acceptance". The per-model rows stand; the selected configuration is Nova-3 with keyterms, 51/58 = 87.93 %, which does not meet 90 %.
      - A `--session` filter isolates historical runs, including browser timings within each session's span: Run 1 = session 0fe805e4, Run 2 = session 88c14d52.
      - Missing values stay missing, and no record is modified.
    - **Controlled evaluation (D1 approved, prepared, not yet run):**
      - The paid step needs the OpenAI key, which by design exists only in the owner's local credential file. Claude Code must never request it, so the paid run is owner-executed (as with all paid tests) with a single command.
      - **Parity with the voice worker:**
        - instructions from the worker's own `persona.instructions()`, with the owner injected through the real `LUCY_OWNER_NAME` mechanism (synthetic "Sam"), sent as the leading system message;
        - tool schemas from LiveKit's `ToolContext.parse_function_tools("openai.responses", strict=True)` over the real `LucyAgent`;
        - tool calls executed on the real agent, with results passed back as `str(output)`;
        - acknowledgements captured from `session.say`, and announcements from `generate_reply`, injected as a one-off system message;
        - the same model, reasoning effort, output cap, `store=false` and tool-step limit.
      - **Unavoidable differences:**
        - typed, perfect transcripts (no STT, VAD, end-of-turn or interruptions);
        - fixed owner lines;
        - full input resent on every call (LiveKit uses `previous_response_id` over WebSocket);
        - research and fact-check results mocked and instant, so no conversation while research runs and no progress updates;
        - canned lookups;
        - no audio, timing or Chat/Talk switching.
      - **Baseline:** the 40f75da instructions, its tool descriptions and parameters (no acknowledgement), its announcement wording and result shapes.
      - **Frozen identities:** baseline `6775332c87425a83`, proposed `3b6921eef83d204d`, scenarios `90b5b372dbfd035b` (eval/FROZEN.json). A test fails if the code drifts.
      - **Blind pack:** X/Y labels randomised per scenario; per-configuration files kept outside the blind folder; a sealed key with a SHA-256 commitment; `reveal` summarises only the owner's scores.
      - **Preflight passed offline:** model gpt-6.2-sol, reasoning low, 600 tokens, baseline readable, configuration frozen, synthetic owner, tools generated by LiveKit, dry run of both configurations, ledger headroom, expected cost, and the full regression suite.
      - **Cost:** expected $0.47 buffered (one numerical-discussion turn was added to the analysis scenario; the owner's estimate was about $0.44), hard cumulative cap $0.55, enforced per call. Scenarios run in alternating configuration pairs, so a cap stop leaves only complete pairs in the blind material.
    - **Tests:** 334 offline tests pass and lint is clean. No paid provider calls were made.

26. **Text-only evaluation completed; assessment simplified (P9-CP91B-T5-EVAL-SIMPLIFY), Test 5 open:**
    - **Run (owner-executed).** `local/eval/blind-20261203-160858`: 77 model calls, $0.098629 measured (before the buffer), $0.123291 buffered, no early stop.
      - Whether all six scenario pairs are complete is verified by `eval_regroup.py regroup`, which writes `COMPLETENESS.json`: pairs, owner-turn counts, and a verbatim copy check of every Lucy reply. With no early stop and the pair-wise design, six complete pairs are expected; the owner's local run confirms it.
    - **Owner feedback.** Responses were considerably better than in the live voice sessions, with some conversations clearly better than others.
    - **Methodology simplified.** The multi-dimension scorecard, medians, quantitative subjective thresholds and per-scenario X/Y randomisation are superseded.
      - Lucy X and Lucy Y are each one configuration across all six scenarios, assigned once by `scripts/eval_regroup.py regroup` from the existing sealed key.
      - Responses are copied verbatim (checked); the original artifacts are untouched; a new sealed mapping with a commitment is written.
      - The single decision is: "Which Lucy would you prefer as your football research companion and YouTube co-presenter?" (X, Y, both, neither), with optional notes. This is the primary subjective acceptance criterion.
      - `reveal` is refused until a preference is recorded.
    - **Objective safeguards are unchanged.** A preferred Lucy cannot be accepted if she breaks one.
      - `eval_regroup.py check` reports per Lucy:
        - research only after fixture resolution;
        - at most one research run per conversation;
        - no research or lookup in the safeguards scenario;
        - numbers quoted that cannot be traced to tool values.
      - Items that need reading: odds before the seal, silent adjustment changes, the unavailable fixture.
      - Not establishable from this evaluation: real research sealing, live sources and voice behaviour. API-Football is excluded by construction.
    - **Future evaluations.** One longer organic football conversation; a consistent identity per configuration (`text_eval.py` now assigns X/Y once); a proportionate process.
    - **Budget.** Cap-relevant spend $8.905629 + $0.123291 = $9.028920 expected; headroom $0.971080 (to be reconciled against the local ledger, label `text-eval`). No increase.
    - **Tests:** 342 offline pass; lint clean. No additional paid calls; the frozen configurations are unchanged.

27. **Personality accepted; minor refinements; budget revised; Test 4 retest and Run 4 prepared (P9-CP91B-T5-PERSONALITY-ACCEPT, P9-CP91B-BUDGET-25, P9-CP91B-T4-RETEST-PREP, P9-CP91B-RUN4-PREP). Test 5 and CP9.1(b) open:**
    - **Personality.** The owner marginally preferred Lucy Y, the revised configuration (`3b6921eef83d204d`), over Lucy X, the baseline (`6775332c87425a83`, Run 3, `40f75da`). Both were enjoyable and both used endearing terms well. Y showed more curiosity and handled analytical pauses better; X had slightly better chemistry.
      - Y is accepted as the preferred personality, subject to the objective safeguards and live voice validation.
      - The frozen identities are unchanged: Y is now rebuilt from commit `eb29441` (`text_eval.EVALUATED_COMMIT`).
      - The active configuration is recorded separately in `eval/ACTIVE.json` (`8b3c6f34fa639dea`). Its refinements: an occasional playful "Sir", which is not a habit and not deference; "young man" and "handsome" kept as favourites alongside invented terms; and the owner's first name used slightly more often, but not in every reply and not in consecutive replies as a habit. There are no quotas or rotations.
      - Automated safeguards passed for both Lucys with no untraceable numbers. Three checks need reading: odds before the seal, adjustments without agreement, and Barcelona v Celta. `eval_regroup.py excerpts` prints the minimal verbatim exchanges for them. The mocked evaluation does not establish real research integrity, live sources, acknowledgement timing, interruptions or latency.
    - **Budget.** Hard cap $25, local stop $20 and protected buffer $5 (`STOP_CEILING_USD`; an environment value can only lower the stop). History and reservations are kept, the ledger is not reset, and the ×1.25 safety factor and 2,000-credit Cartesia reserve are unchanged. Headroom is about $10.97. The $0.000008 difference between the earlier estimate ($9.028920) and the ledger ($9.028912) is rounding of the two inputs, so no record was changed.
    - **Test 4 retest (prepared).**
      - The per-term misses from Run 2 are only in the owner's local metrics. `metrics_log sessions` now lists `misses` per session. Run 1's misses (scorer v1) were largely scorer defects: phrases advanced early, and equivalent forms were rejected.
      - Candidate factors, not established: (1) the keyterm list was exactly the test targets, including common words; (2) LiveKit's Deepgram endpointing default of 25 ms splits phrases into several finals, so multi-word names lose context; (3) the built-in microphone and the owner's congestion during Run 1; (4) the general `en` language setting.
      - **Change:** production keyterm list `football-v2`. It is the benchmark targets (kept for comparability) plus 40 proper nouns and domain phrases. It has 98 terms, under Deepgram's 100-term limit, and leaves out boosts on single everyday words. It was designed by category, without the Run 2 miss list.
      - Endpointing and language are unchanged; they will be revisited only if the retest diagnostics point to them.
      - **New measurements:** content-free miss diagnosis (`partial`/`absent`), final fragments per phrase and the longest gap between them, and the keyterm list on every record. Accuracy is reported per keyterm list, so it is never pooled with Run 2.
      - **Supplementary set:** 11 phrases with 27 terms, split into keyterm and uncovered terms. Its events are separate (`term_supp`) and never enter the benchmark or its 90 % acceptance.
      - The benchmark, scorer v2 and the threshold are unchanged.
    - **Latency (offline).** For the Run 3 14:20 cluster, each outlier's time minus its value points back to roughly the same instant, about 14:20:01–05:
      - end-of-turn 37.8073 s → about 14:20:04;
      - end-of-turn 42.8181 s → about 14:20:01;
      - server first audio 47.9754 s → about 14:20:05;
      - legacy 49.0976 s → about 14:20:05.

      That is one user turn whose roughly 40 s delay sits between the end of speech and the turn commit. The LLM (5.45 s) and speech synthesis came after it. The second end-of-turn record pointing at an earlier origin than the first suggests the same turn was committed twice or re-measured.
      - Hypotheses, none established: a delayed final transcript; the turn held while a tool or earlier speech completed (a fact-check can run up to 45 s, and the 14:19:13 maximum was near a verified lookup); VAD state; metric attribution.
      - The adaptive-detector fallback, about 18 minutes earlier, is not supported as the direct cause.
      - **Instrumentation for Run 4:** `user_state`, `stt_final` and `lookup_started` events (no text, no length). Outliers now give the implied origin, the origin spread for user-turn series, and when nearby operations began. A `timeline` command shows the events in a time window.
    - **Run 4 (prepared).** One natural 20–30 minute conversation with local VAD. Proposed limits: 2 research runs, 6 fact-checks, $0.60 for fact-checks. Expected about $1.6, conservative maximum about $3.6.
    - **Tests:** 362 offline tests pass and lint is clean. No paid calls were made. The main application, main branch and Phase 8 are untouched.

28. **Text evaluation and safeguards accepted; Run 2 misses and Run 3 latency evidence recorded; Test 4 retest approved (P9-CP91B-T5-TEXT-ACCEPT, P9-CP91B-T4-RETEST-APPROVE). Test 5 and CP9.1(b) open:**
    - **Accepted (owner):**
      - the offline preparation at `a06d50d` (362 tests passed on the owner's Mac);
      - six complete pairs, with all 52 original Lucy replies copied verbatim;
      - transcript safeguards for both Lucys: they distinguish proposed from applied adjustments, refuse unauthorised changes, quote no premature market prices in the excerpts, and handle Barcelona v Celta as unavailable.

      The active personality is Lucy Y with the minor refinements (`8b3c6f34fa639dea`). There is no further paid text evaluation. Live voice validation is outstanding.
    - **Run 2 misses** (session `f8c8c2dd`, Nova-3 keyterms ON, scorer v2, 51/58): Form Score, Ligue 1, Match Lab, Serie A, fixture congestion, league position, squad rotation. None is a club or player name; four are product or competition names and three are analysis phrases. **Cause not assumed.** `football-v2` is used as prepared, with no further tuning to these terms.
    - **Run 3 latency evidence (owner timeline):**
      - 14:20:42: end-of-utterance delay 37.8073 s, transcription delay 37.7175 s.
      - 14:20:44: end-of-utterance delay 42.8181 s, transcription delay 42.6981 s, about 99.7 % of the end-of-utterance delay.

      This points to final-transcript delivery or finalisation, queueing or metric attribution, rather than turn detection or the LLM.
      - At 14:20:53 the server first audio was 47.9754 s but the browser first audio was 6.9396 s. **The instruments use different origins.**
        - Server: the worker's last VAD speaking→listening transition, kept until the agent next speaks.
        - Browser: the last moment the owner's local microphone level fell quiet for more than 400 ms. Any later sound resets it, including speech, room noise or Lucy's audio through the speakers.
      - The browser origin therefore implies sound at the microphone around 14:20:46.
      - The browser measure has also always **discarded waits of 15 s or more**, so it could never have shown a long wait.
      - Neither figure shows what the owner actually experienced; a 48 s perceived delay is not concluded.
      - **Instrumentation change:** long browser waits are now recorded separately as `browser_turn_long`. `browser_turn` is unchanged, so the two are never pooled.
      - The Run 4 events `user_state`, `stt_final` and `lookup_started` are kept. Providers and endpointing are unchanged.
    - **Budget:** owner verified the $25 cap, $20 stop, $5 buffer, $9.028912 cap-relevant spend and about $10.97 headroom.
    - **Test 4 retest approved:** Nova-3 with `football-v2`; the benchmark (28 phrases, 58 terms, ≥ 53/58) and the supplementary set (11 phrases, 27 terms) reported separately; maximum $0.25 buffered; one attempt.
      - The cap is enforced by setting the local stop to spend + $0.25 for the session.
      - **Fix:** the spending-limit shutdown no longer tries to speak in term mode, which has no speech synthesis. Previously the attempt could raise before the session shut down.
      - Run 4 is not authorised.
    - **Tests:** 364 offline tests pass and lint is clean. No paid calls were made by Claude.

29. **Test 4 accepted; term-mode cloud defaults found and fixed; Run 4 approved (P9-CP91B-T4-ACCEPT, P9-CP91B-TERM-LOCAL, P9-CP91B-RUN4-APPROVE). Test 5 and CP9.1(b) open:**
    - **Test 4 accepted for CP9.1(b).** Session `b1bb1ff8`: Nova-3, `football-v2`, scorer v2.
      - **55/58 = 94.83 %**, against a threshold of ≥ 53/58; +6.90 pp on 51/58. Four of the seven Run 2 misses were recovered.
      - Remaining misses: Ligue 1 (partial), Serie A (absent), squad rotation (partial).
      - All 39 phrases completed: 36 by anchor, 1 by length, 2 manually. Six phrases arrived in several fragments; the largest gap was 0.1392 s. `mip_opt_out=true` was observed.
      - **Selected STT configuration: Nova-3 with `football-v2` keyterms.** No further paid STT benchmark attempts. Validation with the production/YouTube microphone stays at CP9.8. The owner's conditions are to be recorded when supplied, not assumed identical to Run 2.
    - **Supplementary set** (separate; not part of acceptance): covered 16/17 (94.12 %), uncovered 5/10 (50 %), overall 21/27 (77.78 %).
      - Missed covered term: Bayer Leverkusen (partial).
      - Missed uncovered terms: Bernabeu (absent), Kvaratskhelia (absent), Lamine Yamal (partial), Moses Mabhida (partial), Relebohile Mofokeng (absent).
      - This suggests contextual keyterm coverage is worth investigating. The sample is small and term difficulty differs, so no causal conclusion is drawn.
    - **CP9.8 proposal (not implemented):** a dynamic, prioritised keyterm list built from:
      - permanent Diski 9 and analysis terms;
      - clubs, players, managers, competitions and stadiums relevant to upcoming fixtures;
      - the current conversation and research context.

      It would use existing internal data only, with no user-initiated API-Football calls, and respect the 100-term limit, deduplication, privacy and the session keyterm-update capability.
    - **Reporting correction.** `term_accuracy_note` no longer hard-codes 51/58. It derives the selected configuration's result from the records, per complete 58-term session, or says "not measured in these records" and gives the accepted reference.
      - Unexercised measures now read **"not measured"** rather than failed: the latency series (`status`) and conversational understanding (`pass: null`).
      - Fixture understanding, conversational latency and research were not exercised by the term-only retest.
    - **Configuration finding: term mode used LiveKit's cloud defaults.** The term-test `AgentSession` was built without `turn_handling`. With no turn detection given, LiveKit 1.9 defaults to `inference.TurnDetector()`, which in `dev` mode is version `v1` over the cloud WebSocket transport. With no interruption mode given in `dev` mode, LiveKit creates the hosted `AdaptiveInterruptionDetector`. The retest's three notices match:
      - **"adaptive interruption detector initialized"** (17:33:15): the hosted detector was created. Creation alone does not show that audio was sent to it.
      - **"turn detection transport latency is too high: 979ms"** (17:33:18): this is logged only by the **cloud** end-of-turn transport (`_CloudTransport`), on server messages such as `session_created`. A cloud end-of-turn session was therefore established. That transport streams audio by design, so audio most likely reached LiveKit's inference service; the volume is not measured.
      - **"transcript arrives after turn has been committed"** (17:34:12): a final transcript arrived after the cloud detector had committed the turn. This is the same class of event as the Run 3 late transcripts, but under a different configuration, so it is not direct evidence for Run 3.

      Earlier Test 4 runs (1 and 2) used the same term-mode construction, so the same applies to them. **Lucy (conversation) mode was always configured locally:** `turn_handling()` passes the local `MultilingualModel` (remote only if `LIVEKIT_REMOTE_EOT_URL` is set) and interruption `vad`, which stops LiveKit creating the adaptive detector.
      - **Fix:** term mode now uses the same `turn_handling()`.
      - `privacy_report.py` FAILs if any `AgentSession` lacks `turn_handling` or if the effective configuration is not the local model with `vad`.
      - The three notices are recorded as `lk_notice` codes (`adaptive_detector_created`, `cloud_turn_detector_in_use`, `transcript_after_turn_commit`), so any recurrence in Run 4 shows in the metrics.
      - The accepted 55/58 was measured under the cloud defaults. Scoring uses final STT transcripts only, so an effect is not expected, but it is not established.
      - Providers, endpointing and language are unchanged.
    - **Budget (owner figures, to confirm against the ledger).** The Deepgram buffered estimate rose from $0.859507 to $0.902339, so the retest cost $0.042832, within the $0.25 limit. Cap-relevant spend is about $9.071744, leaving about $10.93 headroom. The dashboard figures supplied looked unchanged, probably because of provider lag; reconciliation stays open until refreshed figures are recorded. Limits are unchanged ($25 / $20 / $5) and nothing is reset.
    - **Run 4 approved** (one session):
      - limits: 2 research runs, 6 fact-checks, $0.60 for fact-checks;
      - expected about $1.60 and at most $3.60 buffered, enforced by a session stop at spend + $3.60;
      - `scripts/run4_preflight.py` checks the run label, absence of term-test leftovers, model, STT, keyterms, voice, personality identity `8b3c6f34fa639dea`, local interruption and end-of-turn, limits, spike limits, the session stop and the Cartesia reserve. It FAILs on any blocker.
    - **Tests:** 369 offline tests pass and lint is clean. No paid calls were made by Claude.

30. **Run 4 review: playfulness refinement, acknowledgement lifecycle, latency attribution, reconciliation fixes (P9-CP91B-RUN4-REVIEW). Test 5 and CP9.1(b) open:**
    - **Owner feedback (verbatim):** "Overall there was a marked improvement which I am happy with. I still think Lucy can be a bit more playful and tease me / make jokes a bit more - still feels little mechanical but definitely an improvement. We had a good discussion and debate - she was able to retrieve external data well. However when she was look at external sources (sofascore for example) - she didn't say that she is going to look into this (not that I recall) so the conversation went silent while she was researching - not too bad but ideally if there is going to be a pause then she should say something, preferably something witty. She pushed back on some adjustments BUT i told her my final decision (which went against her) and she accepted which was good. I also though she could have used 'Sir' and 'young man' a bit more - I tried using 'love' and 'my dear' in my interaction but here responses were basically fact based and she didn't add any playfullness or use any endearing terms - not as much as I'd hoped for anyway. Overall though marked improvement!"

      The owner is pleased with Lucy's analysis, independence, debate and acceptance of his final decision. The remaining concerns are about her role as an entertaining co-presenter, not her analytical competence. This is not unconditional acceptance of every Test 5 criterion.
    - **Established from the owner-supplied output:**
      - preflight passed; the privacy report had no FAIL;
      - the only LiveKit notice was `deprecated_metrics_collected`, with no hosted-detector or cloud end-of-turn notices; this supports the local turn-handling configuration live but is not proof of zero provider retention;
      - two research runs succeeded (52.46 s, 3 searches, $0.138; 113.77 s, 9 searches, $0.3161): session median 83.115 s, cumulative successful median about 98.62 s, against a 90 s target;
      - three verified lookups (median 15.38 s), no failures;
      - five acknowledgements dispatched (3 lookup, 2 research);
      - spend $1.6940 cap-relevant, within the $3.60 session allowance.

      **Owner-observed:** good debate, Lucy challenged adjustments and accepted the owner's final decision, and silence during external lookups.

      **Not established from Run 4's records:** that adjustments were applied only after explicit approval, beyond the owner's observation; the integrity of previews and sealed findings; numerical accuracy of what was spoken. No transcripts are kept, so this cannot be recovered and none will be introduced.
    - **Personality (focused evolution).** The Run 4 configuration is preserved and recoverable: `text_eval.Config("run4")` rebuilds `8b3c6f34fa639dea` from commit `55261fa` with the frozen tool schemas (`eval/frozen_tools_lucy_y.json`, which also keep Lucy Y at `3b6921eef83d204d`).
      - **New active identity: `e6a1a9f1beda760d`** (`eval/ACTIVE.json`, with lineage). Changes:
        - more expressive and cheeky, and starts teasing unprompted now and then;
        - meets the owner's affectionate or playful remarks with warmth of her own instead of facts only;
        - reaches for "Sir", "young man" and "handsome" more readily, with variety;
        - playful by default, including humour in analysis, predictions, fact-checks and adjustments;
        - may concede playfully when overruled while fully accepting the decision;
        - more personality, not more words;
        - always gives an in-character, often witty acknowledgement before slow work.
      - No quotas, rotations, mandatory questions or scripted lines; the owner's example is not hard-coded. Shared safeguards and the Jenkins separation are unchanged.
    - **Acknowledgements (most important functional issue).**
      - **Code analysis of LiveKit 1.9.1:**
        - `session.say()` queues a speech handle;
        - the scheduler waits for the tool-calling speech's generation, which LiveKit marks done before awaiting the tool;
        - an **interruptible** say() then also waits for user silence, and any VAD-detected sound cancels it before or during playout;
        - tools never run inside a preemptive generation (they need authorisation), so the 17:56:54 preemptive invalidation could not have dispatched an acknowledgement.

        The design should therefore play the acknowledgement while the tool runs; static analysis does not explain the silence. The 18:03:16 error matches LiveKit's "speech not done in time after interruption" (5 s timeout). That fits an interruption arriving while a lookup tool was still running, but proximity is not proof.
      - **Cause not established.** "Dispatched" never showed delivery. Run 4's stored `agent_state` and `tts_sent` events can show whether the worker began speaking before each lookup finished (`metrics_log acks --run run4`); the owner is asked to run it.
      - **Remediation:**
        1. Lifecycle instrumentation from the speech handle: `ack_dispatched`, `ack_playout_started` (seconds after dispatch, when the handle is the current speech at a speaking transition), and `ack_done` (completed, interrupted after start, cancelled before playout, done without playout, or not scheduled). Content-free.
        2. **Mitigation:** acknowledgements are short (≤ 140 characters) and not interruptible by default (`LUCY_ACK_INTERRUPTIBLE=0`). This removes the two ways a dispatched line can vanish unheard (waiting for user silence, and cancellation by VAD). It is labelled a mitigation, not a proven fix.
        3. The prompt and tool descriptions require an acknowledgement for every new external operation, in character and often witty. Cached or refused requests are still never announced.
      - Server-side playout events never prove the owner heard the audio.
    - **Latency.** Run 4 medians: legacy first speech 2.8459 s, server first audio 4.6409 s, browser first audio 6.94 s, supported message e2e 4.7934 s (12 measured, 19 not measured), LLM time to first token 1.545 s, TTS 0.5655 s, end of turn 0.66235 s (maximum 1.1657 s), worker interruption 0.4522 s, browser interruption 0.8693 s (n = 2).
      - The Run 3 extreme end-of-turn delays did not recur.
      - The legacy figure is, by construction, end of turn + time to first token + TTS for the same model request, which is why it matches the component medians (about 2.8 s).
      - Server first audio runs from the end of the user's speech to the agent's speaking state. It therefore also includes extra model calls for tool steps, tool time when no acknowledgement played, and queueing. The browser figure adds network, jitter buffer and the 400 ms quiet threshold, and uses a different origin.
      - The difference from Run 3 is consistent with a more tool-heavy conversation (lookups, research, findings, previews) and with acknowledgements that may not have played. **Not established.**
      - `metrics_log latency` now splits each latency series by turn type, attributed from event times and approximate. It also reports `browser_turn_long` explicitly, including zero. No medians are subtracted across series. Providers, models, reasoning, endpointing and research settings are unchanged.
    - **Budget and reconciliation.** Cap-relevant spend $10.765707 (Run 4 +$1.6940); headroom about $9.2343 to the $20 stop; cash $5. The Run 4 session stop ($12.6717) was session-only.
      - **Cartesia (defect found):** recording a dashboard balance re-based the estimate on "used now". Re-entering an un-refreshed balance (82,532) therefore silently discarded the usage counted since. An identical figure after new counted usage is now flagged `stale_suspected` and not used as a baseline (test added). The owner's ledger history will show whether this happened.
      - **LiveKit:** local participant minutes come from the worker's 30 s guard (0.5 minutes × participants per tick, from the first tick to the last whole tick). The local side cannot see browser-only connection time (before the agent joins or after it leaves) or LiveKit's billing rounding.
      - The 38-minute difference cannot be classed as a stale dashboard or a measurement error until refreshed figures are recorded. Reconciliation stays open.
      - The OpenAI $15 monthly project hard limit is OpenAI-only and still a valid backstop; it is not raised automatically. A stale README row ($15 cap / $10 stop) is corrected.
    - **Tests:** 382 offline tests pass and lint is clean. No paid calls were made by Claude.

31. **Reconciliation accepted; Run 4 acknowledgement evidence and latency classification recorded; performance exception; Run 5 approved (P9-CP91B-RECON-ACCEPT, P9-CP91B-LATENCY-EXCEPTION, P9-CP91B-RUN5-APPROVE). Test 5 and CP9.1(b) open:**
    - **Offline remediation at `6dac72f` accepted** (382 tests on the owner's Mac), subject to live acknowledgement verification.
    - **Run 4 acknowledgement evidence (indirect, server-side):**
      - research 1: speaking after 0.66 s, 4 TTS segments before completion;
      - lookup 1: 0.59 s, 1 segment;
      - research 2: 0.59 s, 3 segments, completion not attributed;
      - lookup 2: 0.59 s, 1 segment;
      - lookup 3: 0.65 s, 1 segment.

      Speech activity began shortly after each dispatch. This does **not** establish that the acknowledgement was delivered to or heard by the owner, and the original cause is **not established**. The short non-interruptible acknowledgement mitigation is accepted for live verification; the owner also judges overlap and interference with natural interruption.
    - **Latency by turn type, Run 4** (approximate event-time classification, not a causal decomposition):
      - browser first audio: ordinary 6.3998 s (11); lookup acknowledgement 5.7605 s (3); lookup result 7.2196 s (1); research acknowledgement 6.6001 s (2); research findings 8.3014 s (3); multi-step tools 8.2006 s (7);
      - ordinary turns: server first audio 4.3189 s (15); legacy 2.902 s (23); supported message e2e 4.7934 s (12);
      - `browser_turn_long`: 0.
    - **Performance exception (P9-CP91B-LATENCY-EXCEPTION).** The conversational first-audio target (about 2 s) is **not met** and is **not relaxed or redefined**. Optimisation is deferred to CP9.8, where production latency validation is an explicit acceptance requirement. This is conditional on Run 5 showing no material functional regression. Also unmet and carried as exceptions: browser interruption (0.8693 s against 0.5 s, n = 2) and the cumulative research median (about 98.62 s against 90 s).
    - **Reconciliation accepted; all four verdicts OK** (dashboards refreshed):

      | Provider | Dashboard | Local estimate |
      |---|---|---|
      | OpenAI | $2.49 | $3.805806 unbuffered, $4.757257 buffered |
      | Deepgram | $0.82530 | $0.80676 unbuffered, $1.00845 buffered |
      | Cartesia | 75,779 remaining | conservative estimate 74,214 (difference 1,565); new baseline 75,779 with 42,664 used, recorded 18:40:09 |
      | LiveKit | 278 participant minutes | 276 (156.5 measured + 119.5 derived), 138 session minutes; difference 2, within tolerance; hosted-agent minutes not displayed (not a measured zero) |

      Position: cash $5; buffered $9.232179; cap-relevant $10.765707; cap $25, stop $20, buffer $5; headroom about $9.234293; Cartesia $5 a month; Lucy monthly budget $50. History and vendor snapshots are kept. No subscription, limit or overage changes.
    - **Run 5 approved:** one about-10-minute session; active `e6a1a9f1beda760d`; Nova-3 `football-v2`; Anele; gpt-6.2-sol; local interruption and end-of-turn.
      - **Limits:** 1 research run, 3 paid fact-checks with a $0.50 fact-check sub-budget, session stop = cap-relevant spend + $1.80 (about $12.5657); expected about $0.75. The Cartesia reserve, safety factor and operation-level checks are unchanged.
      - **New content-free event:** `adjustment_revised` (category plus applied/refused), so applied revisions can be matched against the owner's explicit approvals.
    - **Closure direction.** If Run 5 succeeds, Test 5 and CP9.1(b) are proposed for **feasibility** acceptance. That is not production readiness. Carried forward:
      - the performance exceptions;
      - historical privacy findings;
      - provider retention and processing-region questions;
      - production-microphone STT validation;
      - the dynamic vocabulary enhancement;
      - LiveKit SDK deprecations, migrating with local processing preserved;
      - LiveKit metering.

      CP9.1(b) stays open until the owner reviews the final evidence; CP9.2 and CP9.3 are not started.
    - **Tests:** 383 offline tests pass and lint is clean. No paid calls were made by Claude.
    - **Correction to finding 30 (Cartesia).** The owner's ledger history shows **no** re-entry of an un-refreshed balance after Run 4:
      - The entries were 103,604 (12:22), 96,036 (13:31), 96,036 again at 13:56 (no usage counted in between), and 84,418 (14:41:25; local estimate before it 82,532; baseline used 33,791).
      - After Run 4 the estimate fell correctly to 74,214: 84,418 − (42,664 − 33,791) × 1.15.
      - The "unchanged 82,532" was the pre-Run 4 estimate recorded with the 14:41 entry, not a stale baseline.
      - The stale-balance hypothesis is therefore **not supported** for Run 4. The stale-balance guard stays as a general safeguard, since the mechanism it closes was real, but it did not cause the Run 4 observation.

32. **Run 5 review; final focused personality refinement; background findings coordination; final owner check proposed (P9-CP91B-RUN5-REVIEW, P9-CP91B-FINAL-CHECK-PROPOSAL). Test 5 and CP9.1(b) open:**
    - **Run 5 evidence (owner-supplied):**
      - commit `ad91796`; 383 tests; active `e6a1a9f1beda760d`; preflight passed; privacy report had no FAIL;
      - session `1e3117a8`, about 7 min 32 s, 33 LLM turns;
      - one research run completed (103.58 s, 6 searches, $0.267 buffered); two verified fact-checks; findings retrieved once; no unfinished operations;
      - the owner discussed football with Lucy while research ran.

      The transcript shows better independence, debate, numerical discussion and respect for the owner's final decisions. Factual claims in the transcript are **not** independently verified.
    - **Acknowledgements:** all three completed their server-side lifecycle. Playout started 2.58 s after dispatch for research (0.58 s over the 2 s target) and 0.59 s for each lookup, and all three appear in the transcript. The owner cannot confidently recall audibility or overlap, so this is recorded as **inconclusive** (neither pass nor fail). Delivery has improved, but audible delivery in every case is not established. Mitigation and instrumentation are retained.
    - **Not exercised in Run 5:** cache reuse, interruption performance and adjustment revisions (no `adjustment_revised` events). These live checks are **not claimed as passed**; earlier evidence stands separately.
    - **Latency (exceptions unchanged, CP9.8):**
      - ordinary turns: browser 6.3405 s (4), server 4.6029 s (5), legacy 2.5631 s (11), supported message e2e 5.4138 s (4);
      - browser acknowledgements: lookup 5.38 s, research 8.2403 s;
      - end-of-utterance maximum 0.9137 s; `browser_turn_long` = 0; research above 90 s.

      The supported message e2e maximum of 35.2804 s is unexplained. A plausible but unestablished cause is the message that followed a tool (the lookup or research acknowledgement chain): its e2e runs from the user's turn end and so would include tool time. `metrics_log outliers --run run5` can show the nearby operation start; it is not the owner's audible wait. A LiveKit ping timeout at 18:53:28 was followed by re-registration at 18:53:31; no effect on the conversation is attributed. No hosted-detector notices.
    - **Budget (owner figures; reconciliation pending the owner's refreshed output).** Dashboards: OpenAI $2.83 (+$0.34), Deepgram $0.86981 (+$0.04451), Cartesia 71,460 (−4,319, exactly the locally counted synthesis input), LiveKit 293 (+15). Run 5 buffered estimate $1.175752; cap-relevant +$0.824837 of $1.80. Position: cash $5, buffered $10.407931, cap-relevant $11.590544, headroom $8.409456. No changes authorised.
    - **Owner personality feedback.** Definite improvement: sporadic first-name use exactly as wanted; better debate; independent opinions; warmer. Concerns: "love" overused (7 times in the transcript, first name 4 times; no Sir, handsome, young man, darling or sweetheart); not enough teasing she starts herself; affection alone is not personality.
    - **Prompt review (evidence vs hypothesis).** Evidence from the assembled instructions (16,724 characters):
      1. The banter section was 12 overlapping bullets with partly conflicting guidance ("reach for them readily" vs "not a habit"; "meet the warmth with a term of your own" vs "no excessive affection").
      2. The only full-sentence example of a pet name was the owner's line "That's a good point, love".
      3. The Run 4 change "give a little back - a term of your own" coincided with "love" appearing 7 times in Run 5, against little affection in Run 4.
      4. Nothing asked Lucy to check her recent replies.
      5. The opening line framed her as a "research assistant", and the closing reminder did not mention banter.

      **Hypotheses (not established):** the model satisfies "a term of your own" with the cheapest, most familiar term and mirrors the owner's own vocabulary; once used, a term is reinforced by the conversation history.
    - **Refinement (consolidation, not addition).** The banter section was rewritten as 7 bullets and the instructions shrank to about 15.7k characters.
      - Humour is framed as moves that arise from the discussion: playful challenges, teasing changes of mind, a witty line when he agrees, callbacks, mock triumph, cheeky reactions to affection, light sarcasm and football humour. She can be entertaining with no term of address.
      - Meeting his warmth no longer implies a pet name, and she never just echoes his word back.
      - A varied repertoire (Sir with a wink, handsome, young man, darling, sweetheart, love, invented terms) with an awareness rule: glance at your last few replies and pick a different term; never the same term twice running; no quota, count or rotation.
      - The pet-name example is removed. Identity and opening line put co-presenter first and research partner second. The closing reminder adds "starts the banter … never the same address twice running".
      - Wake-word, young lady / young man, playful-concession and limits guidance are kept. The owner's illustrations were used for understanding, not embedded.
      - **Active identity `4a73b5ea3948cb07`.** Run 5 is recoverable as `e6a1a9f1beda760d` via `Config("run5")` (commit `ad91796` plus `eval/frozen_tools_run5.json`); Run 4 and Lucy Y as before.
      - Tests confirm the tool schemas and `SHARED_RULES` are byte-identical to Run 5 and the budget limits are unchanged. The Jenkins header default is unchanged.
    - **Background findings coordination.** In Run 5 the Chelsea–Liverpool findings were announced in the middle of the Pirates–Stellenbosch discussion, because completion immediately triggered a "give your headline view" reply.
      - **Fix (small):** completion now waits, at most 45 s, for a conversational gap: neither side speaking and a short pause. The instruction then asks Lucy to check the current topic. If it has moved on, she finishes the point and offers the findings ("now or after this?") instead of launching into them.
      - Findings are already in the panel and in `get_findings`, so availability is unaffected. A `findings_announced` event records the wait (content-free).
      - **Deferred:** a robust conversation-state model (topic tracking, explicit queued announcements, barge-in policy) belongs to CP9.6 (presenter integration) or CP9.8.
    - **Final owner check (proposed, not approved).** About 5–10 minutes, natural conversation, personality first, plus one fresh fact-check for acknowledgement audibility; no research.
      - Limits: 0 research, 1 fact-check, $0.20 fact-check budget, session stop at spend + $1.30.
      - Cost: expected about $0.65; maximum $1.30 buffered.
      - Preflight `--run run6`.
    - **Tests:** 391 offline tests pass and lint is clean. No paid calls were made by Claude.

33. **TEST 5 AND CP9.1(b) ACCEPTED FOR TECHNICAL FEASIBILITY (owner, 3 Dec 2026), with explicitly approved exceptions (P9-CP91B-CLOSE).** This is feasibility acceptance, not production readiness.
    - **Frozen accepted baseline:**
      - implementation commit `a48a1e1`;
      - active personality `4a73b5ea3948cb07` (`eval/ACTIVE.json`);
      - 391 offline tests.

      Earlier personalities remain reconstructible (`scripts/text_eval.py` `Config`): baseline `6775332c87425a83` (`40f75da`); Lucy Y `3b6921eef83d204d` (`eb29441`); Run 4 `8b3c6f34fa639dea` (`55261fa`); Run 5 `e6a1a9f1beda760d` (`ad91796`). Each is verified at closure. Lucy is the owner's private football co-presenter and research partner (at most a few authorised beta testers). Jenkins remains the separate future public personality on the shared infrastructure. No personality, provider, model or architecture changes were made at closure.
    - **Run 6 (session `aba1a071`, owner-run):**
      - **Session:** about 4 min 2 s; 20 LLM calls; 10 TTS segments, 2,172 characters sent.
      - **Lookup:** one, classified `verified` by the application, 13.18 s, none failed. The classification is **not** independent factual validation.
      - **Acknowledgement:** dispatch-to-playout 0.62 s, lifecycle `completed`.
      - **Other:** 0 full research runs; 0 browser waits of 15 s or more; the research limit was enforced (seen in the owner transcript).
      - **Owner:** personality accepted as the development foundation; the lookup acknowledgement was heard clearly before the result; no awkward overlap; no further dedicated personality testing needed now.
      - **Lookup acknowledgement audibility: demonstrated** (server-side lifecycle plus explicit owner confirmation). **Full-research acknowledgement audibility remains inconclusive** (Run 5: 2.58 s, over the 2 s target; owner recall uncertain).
    - **Run 6 latency** (definitions kept separate, never pooled):

      | Metric | Median | Max | n |
      |---|---:|---:|---:|
      | Legacy time to first speech | 3.6101 s | 4.8360 s | 8 |
      | Browser first audio | 6.3401 s | 9.9409 s | 9 |
      | Server first audio | 4.2435 s | 8.0775 s | 9 |
      | Supported message E2E | 4.8180 s | 8.6522 s | 7 |
      | LLM time to first token | 1.53915 s | 4.3195 s | 20 |
      | TTS time to first byte | 0.5608 s | 0.7677 s | 10 |
      | End-of-turn delay | 0.6760 s | 3.0011 s | 11 |

      The conversational latency targets remain **unmet**. This is an owner-accepted feasibility exception, **not** a relaxation of production targets; carried to CP9.8. The Run 5 supported-message outlier (35.2804 s) coincided with overlapping research completion, lookup completion and speech scheduling. That is a plausible explanation, not an established cause, and not proof of 35 s of audible silence; the evidence is kept for CP9.8.
    - **Speech recognition (accepted earlier, not repeated in Run 6):** Deepgram Nova-3, keyterms on, `football-v2`, scorer v2, **55/58 = 94.83 %**, session `b1bb1ff8` (P9-CP91B-T4-ACCEPT).
    - **Accepted technical configuration** (read from the code at `a48a1e1`):
      - **Conversation:** OpenAI `gpt-6.2-sol` via the Responses API; reasoning `low`; 600 output tokens; `store=false`; Standard tier (`service_tier="default"`).
      - **Research:** same model with hosted web search; model-default reasoning; at most 12 tool calls; strict JSON schema; `store=false`; Standard tier; 180 s safety timeout; seal before reveal.
      - **Fact-check:** 3 searches, 1,500 output tokens, reasoning `low`, 45 s timeout, session cache.
      - **STT:** Deepgram `nova-3`, `en`, `smart_format`, `mip_opt_out=true`, keyterms `football-v2` (98 terms plus the owner's name, at most 100); endpointing at the LiveKit plugin default.
      - **TTS:** Cartesia `sonic-3.6`, voice Anele - Bright Presenter `072d954b-8379-4b6b-816a-bb0cd38725f8`, `en`, plugin-default API version; Cartesia Pro.
      - **Media and orchestration:** LiveKit Cloud (Build plan), worker run locally in `dev` mode; `livekit-agents` 1.9.1 (OpenAI, Deepgram, Cartesia, Silero, turn-detector plugins), `livekit-api` 2.0.1, `openai` 3.62.2, Python 3.12.
      - **Turn handling (every session, Lucy and term test):** local Silero VAD; interruption mode `vad`; local `MultilingualModel` end-of-turn (no `LIVEKIT_REMOTE_EOT_URL`). `privacy_report.py` FAILs if any session lacks it.
      - **Pipeline:** modular STT → LLM → TTS, with Chat/Talk in one worker.
      - **Acknowledgements:** at most 140 characters, not interruptible (`LUCY_ACK_INTERRUPTIBLE=0`), with lifecycle instrumentation (`ack_dispatched`, `ack_playout_started`, `ack_done`); never for cached or refused requests.
      - **Instructions:** shared analytical rules (`SHARED_RULES`) and separate personalities (`profiles.py`).
      - **Privacy controls:** `lk.pii` scrubbing; timing-only metrics allowlist; no transcripts or audio stored; recording off.
      - **Budget controls:** file-locked ledger, ×1.25 safety factor, cap-relevant enforcement, 2,000-credit Cartesia reserve, per-session stops.
    - **Final reconciliation (accepted; all four verdicts OK):**

      | Provider | Local estimate | Dashboard |
      |---|---:|---:|
      | OpenAI, buffered USD | 5.720633 (unbuffered 4.576506) | 2.86 |
      | Deepgram, buffered USD | 1.093501 (unbuffered 0.874801) | 0.89509 |
      | Cartesia remaining credits (before baseline update) | 68,962 | 69,290 (difference 328) |
      | LiveKit participant minutes | 299 (149.5 session minutes; 179 measured + 120 derived) | 302 (difference 3) |

      New Cartesia baseline: 69,290 remaining at 49,155 cumulative credits used. LiveKit hosted-agent minutes were not displayed (not a measured zero). The cumulative ledger and baseline history are kept; nothing was reset.
    - **Final feasibility expenditure.** These bases are distinct:
      - **Actual new cash:** $5.00 (Cartesia Pro, $5 a month, renews 3 Jan 2027).
      - **Prepaid or free credit consumed:** OpenAI prepaid credit $2.86; Deepgram promotional credit $0.89509; Cartesia plan credits; LiveKit Build allowance.
      - **Estimated resource consumption (×1.25):** $10.807988.
      - **Enforced basis (cap-relevant):** $11.814134 against cap $25 (remaining $13.19), stop $20 (headroom $8.19), protected buffer $5.
      - **Run 6 increments:** cap-relevant about $0.22359; estimate about $0.40006; against the $1.30 authorised.

      The ×1.25 safety factor and the buffer are retained. The $50 monthly Lucy budget is unchanged, and unused spike headroom is not authorisation for further paid testing.
    - **Closure matrix.**
      - **Accepted and demonstrated live:**
        - full voice conversation (Talk and Chat in one worker, continuity);
        - fixture resolution and unavailable-fixture handling;
        - targeted fact-checks;
        - full research completed (Runs 4 and 5);
        - conversation during research;
        - lookup acknowledgement audibility (Run 6);
        - STT 55/58;
        - local turn handling with no hosted-detector notices (Runs 4–6);
        - personality accepted as the development baseline;
        - the owner's final decision respected (Run 4, owner-observed);
        - budget enforcement and four-provider reconciliation.
      - **Owner-accepted feasibility exceptions (targets unchanged):**
        - conversational first audio (about 2 s target);
        - browser interruption (0.5 s; n = 2 in Run 4);
        - research duration (90 s; cumulative median about 98.6 s);
        - research acknowledgement at 2.58 s (2 s target), audibility inconclusive.
      - **Offline-only verification:**
        - acknowledgement failure outcomes;
        - gap-aware findings announcement;
        - `adjustment_revised` instrumentation;
        - the Cartesia stale-balance guard;
        - term-mode local turn handling;
        - the safeguards scenario of the text evaluation (mocked).
      - **Not exercised live in Runs 5–6:**
        - cache reuse;
        - interruption performance;
        - adjustment revisions;
        - the revised background-findings announcement (no research in Run 6).
      - **Deferred, with owner checkpoints:**
        - **CP9.2 (football research framework):** methodology and evidence requirements; factual accuracy, source quality and temporal relevance; stored data vs current verified information; model independence; no double counting.
        - **CP9.5 (external research integration):** live cache-reuse verification; research factual accuracy and source validation; failure handling and provenance in the app.
        - **CP9.6 (Lucy private workspace):** conversation continuity and state; coordinating discussion with completed background operations; findings available without an immediate spoken announcement.
        - **CP9.7 (Your View integration):** live adjustment revisions and their instrumentation; explicit approval before applying; deterministic probability and edge recalculation; no unauthorised baseline or portfolio changes.
        - **CP9.8 (production voice integration):** latency optimisation against the original targets; intermittent outliers; interruption and browser validation; research acknowledgement audibility and timing; live verification of the background announcement; research duration; production microphone and acoustics; dynamic vocabulary; LiveKit SDK deprecations and the supported-instrumentation migration.
      - **Privacy and operational risks** (carried to the operational and security checkpoints, CP9.8 and later):
        - **Open:** provider retention and data-processing region (the LiveKit "Brazil" server region is unverified for EU processing); observability settings; contractual privacy terms; production security.
        - **Locally verified:** `store=false`; `mip_opt_out=true`; recording off; no transcripts or audio stored; `lk.pii` scrubbing; local turn handling.
        - **Not locally verifiable:** zero provider retention and processing region, which remain provider-side assurances still outstanding.
    - **Safeguards reconfirmed:**
      - Lucy is private, with limited authorised beta at most; Jenkins is public and separate on shared infrastructure.
      - No direct or indirect user-initiated API-Football calls (test-guarded); internal data only under the approved access architecture.
      - Portfolio review read-only.
      - No automatic application of adjustments.
      - No automatic upgrades, credit purchases or overages.
      - No unauthorised paid calls.
      - main, Phase 8 and the production application untouched.
    - **Closure checks (offline):** 391 tests pass (unchanged from the baseline; no tests added or removed at closure); ruff check and format clean. `privacy_report.py` shows 13 CONFIRMED, 4 OPEN (provider-side), 5 OWNER CHECK, 2 INFO and 1 FAIL. The FAIL is the credential-file row only, because this container has no credential file; the row passes on the owner's Mac. The configuration freeze and all historical identities were verified; the API-Football guard tests pass. No paid or live calls were made at closure.

### Constraints

- **Isolation:** `spikes/lucy/` with its own `requirements.txt` and virtualenv. No change to `pyproject.toml` or `uv.lock`, and not imported by the app.
- **Data and spend:**
  - run locally by the owner, with scripts and a checklist prepared by Claude;
  - US$15 cap;
  - **no production data and no API-Football requests**: the spike reads only an owner-approved local copy of stored fixtures, or synthetic payloads.

### Measurements

- voice latency, interruption, accent and keyterm accuracy, and the Cartesia voice shortlist;
- text-only mode;
- the model's availability, structured outputs and tool use;
- research time and cost on two or three upcoming fixtures;
- worker memory and CPU (input to the VPS assessment).

### Realistic conversational sequence (for the YouTube experience)

1. **General football discussion:** a historical question answered from stored data with a coverage note, plus one answered by cited web search.
2. **Structured match research request:** "Lucy, analyse Arsenal against Liverpool", or a current fixture.
3. **Research progress:** a prompt acknowledgement; progress per category; conversation stays possible while research runs; cancel tested once.
4. **Discussion of findings:** a concise spoken summary with the evidence on screen; at least one category concluded at 0.00.
5. **Follow-up and challenge:** the owner disputes one adjustment. Lucy defends it or revises it with reasons, and a revision is recorded as a revision.

The owner rates naturalness, accuracy, latency, interruption handling and willingness to disagree. The results are recorded in this document.

## 14. Owner account setup checklist

This checklist is prepared for the owner. **No account is created in CP9.1(a).**

### 14.1 Accounts and plans

| Provider | Plan to start with | Allowance (verified 2 Dec 2026 unless marked) |
|---|---|---|
| OpenAI API | Pay-as-you-go project dedicated to Lucy (a separate project from anything else) | No free allowance; `gpt-6.2-sol` $2.00 / $0.10 cached / $10.00 per 1M tokens; web search $10 per 1,000 calls plus content tokens |
| LiveKit Cloud | Build (free) | 1,000 agent session minutes, 5,000 WebRTC minutes, 5 concurrent sessions; Ship from $50/month only if justified |
| Deepgram | Pay-as-you-go | $200 free credit, no card needed; Nova-3 $0.0048/min (promotional), keyterm add-on $0.0013/min |
| Cartesia | Free for development; **Pro ($5/month, 100k credits) or higher before publishing any YouTube content** | Free: 20k credits, **not licensed for commercial use**; Pro overage $65 per 1M characters |

### 14.2 Credentials and local storage

- **Create:**
  - one API key per provider, scoped to the Lucy project where the provider supports projects (OpenAI);
  - one LiveKit project API key and secret.
- **Store** them only in a local file outside the repository (for example `~/.config/diski9-lucy/spike.env`, `chmod 600`) or in the macOS Keychain. **Never** commit, paste into chat, share in screenshots or put on the VPS during Phase 9.
- **Lucy credentials only:** do not reuse any API-Football credential or any Diski 9 database credential. The spike needs neither.
- **Revocation:** revoke and recreate keys after the spike if they were exposed in recordings or logs.

### 14.3 Privacy and data settings

- **OpenAI:**
  - confirm the organisation's data controls (no training on API data, which is the default);
  - accept the 30-day abuse-monitoring retention or request zero retention (not available for web search).
- **Deepgram:** use `mip_opt_out=true` on requests (model-improvement opt-out); check whether it changes the price.
- **Cartesia:** opt out of training on inputs and outputs (Terms §5.3(c)); review the data processing agreement retention terms; zero retention is Enterprise only.
- **LiveKit:** do not enable egress or recording.
- **Microphone:** browser microphone permission for localhost only.

### 14.4 Spending controls

**Recommended configuration:**
- **OpenAI:** a Lucy project spend limit with **"Enforce a hard limit" switched on**. Use about US$40 a month for normal operation, and set it to US$15 during the spike.
- **LiveKit:** stay on Build.
- **Deepgram:** use the free credit with **no card on file**.
- **Cartesia:** Free for development. On Pro, **leave overages off** (the default).

Alerts are configured in addition, never instead.

### 14.5 Vendor hard-limit verification (2 Dec 2026)

Each item was read on the official page on 2 Dec 2026 unless marked [U].

| Provider | Hard limit? | Mechanism and behaviour at the limit | Caveat |
|---|---|---|---|
| OpenAI | **Yes, if enabled** | Project or organisation spend limit with "Enforce a hard limit". When reached: HTTP 429 `project_spend_limit_exceeded`. "Spend alerts do not enforce a cap." | Enforcement lags slightly, so recorded spend can exceed the limit a little. Prepaid credit is **not** a reliable cutoff: OpenAI's help page says do not rely on the prepaid balance as an instantaneous spending cutoff, and overrun becomes a negative balance. |
| LiveKit Build | **Yes, built in** | The included allowance is a hard cap; new requests fail instead of incurring overage. Resets on the 1st. | Ship bills overage with no documented cap. |
| Deepgram | **Effectively yes, with no card on file** | When the credit is exhausted: HTTP 402 | Once a card is added, usage continues and is billed. No documented spending-cap feature [U]. |
| Cartesia | **Yes** | Free: no overages, so requests stop at the credit limit. Pro and higher: overages **off by default**, and requests are blocked when credits run out. | With overages switched on, Pro bills $65 per 1M credits and has no dollar cap. **Free is personal and non-commercial only** (Terms §§4.1, 5.3(b)). §5.3(c) allows training on Inputs and Outputs **unless you opt out**, so opt out during setup. |
| Diski 9 (in-app) | **Yes, by design** | The usage ledger ceiling (US$50/month) blocks new investigations and voice sessions; alerts at $25 and $40 | Estimates from a configurable price table; reconciled with vendor invoices monthly |

**LiveKit metering.** Agent session minutes meter agents **deployed on LiveKit Cloud**. A self-hosted worker most likely uses WebRTC participant minutes only (5,000 per month on Build), but the documentation does not say so explicitly [U]. The spike confirms it.

### 14.6 Commercial use

- Cartesia commercial rights need Pro or higher.
- OpenAI output is the customer's to use, under OpenAI's terms.
- Deepgram transcripts carry no publication restriction **[A]**.
- LiveKit is transport only.
- Confirm the AI-voice disclosure in every published video.

## 15. Reconciliation of documents and corrections

| # | Item | Resolution |
|---|---|---|
| R-1 | "Supabase remains the authoritative data store" | **Clarified:** Supabase PostgreSQL holds accounts, entitlements, competition data and Your View. The **football store** (fixtures, results, standings, odds, model inputs) is a separate database: SQLite today, PostgreSQL before public production (D-39a). Lucy reads the football store read-only. |
| R-2 | Section D manual adjustment exists | Recorded as excluded from Lucy (D-8), in sections 6.1 and 8 |
| R-3 | State B edge/EV conflict | Resolved by the D-4 product rule change, with implementation at CP9.7-A (section 9) |
| R-4 | API-Football exception proposed in the 2 Dec review | **Withdrawn.** Firm prohibition (D-5, section 5); removed from the architecture, framework, plan, risks and costs |
| R-5 | Earlier Lucy notes ("Phase 7", "separate schema", "workspace, notes, tool-call audit") in `phase6c_architecture_considerations.md` §8 and `match_lab_factor_guidance.md` | Annotated in place on this branch, pointing here. Current scope: a `lucy` schema limited to runs, revisions and usage (13 months); no notes or workspace store; no transcripts. |
| R-6 | Hosting preference | Managed hosting deferred; outbound-only co-hosted worker, dependent on Phase 6 CP3 (section 4.3) |
| R-7 | Football database freshness | Latest ingestion 16 Nov 2026; refreshes need separate authorisation (section 5) |
| R-8 | Outdated CI190 "current" references | **Repository:** CI190 appears only in historical records (P8-CI190-ACCEPT, acceptance evidence), which are correct as history and unchanged; the accepted baseline is CI196 throughout. **Owner documents:** *Master Roadmap Rev 7* §15 ("Protected environments and work practices") still presents CI190 as the current baseline, so Rev 8 should state CI196 (run 46841124933, tested commit `171bb38`, 3,218 passed, closure `80e3144`). The Word documents are not stored in the repository, so the correction is recorded here for the owner and ChatGPT to apply. |
| R-9 | Effort-estimate arithmetic | The listed Phase 9 checkpoint figures sum to **147–233 h**, which is correct. The roadmap's parenthetical "prior 132–209 h plus 15–25 h gives 147–234 h" is out by 1 h at the upper bound, because 209 + 25 = 234 differs from the itemised 233; the earlier 132–209 h figure was itself rounded. Rev 8 should quote the itemised totals only, now **163–256 h** (section 12). |

## 16. The `research/weekly-pools` branch

Checked read-only on 2 Dec 2026; nothing was modified.

- **What it is:** the D-29 weekly research collector (Phase 6C.0).
  - A scheduled job writes research files only (`research/weekly_pools/…`) to that branch.
  - Friday capture: fixtures, odds and frozen model payloads.
  - A daily results check at about 07:16 UTC, recorded in `runs.jsonl`, using one request when a pool is open.
  - Its README states the data is never read by the app or written to a competition database.
- **Isolation:** the branch diverged from the early project history (merge base `0286fa8`). It shares no files with `feature/phase-6c6-operations` or this branch that either side changes.
- **Phase 9: no implication.** Lucy never reads it and never makes provider requests.
- **Phase 8 CP4B: no conflict expected.**
  - The collector uses the same API-Football subscription, at about one request a day plus a Friday capture.
  - CP4B's hard maximum of 12 counted requests applies to CP4B's own requests, and the subscription's daily quota is far larger.
  - Its next capture (Friday 4 Dec) falls before CP4B (Monday 7 Dec).
- **14 Dec expiry:** after the subscription expires, the collector's requests will fail unless the subscription is renewed. That belongs to the renewal decision, not to Phase 9.
- No change to its workflow or branch is proposed.

## 17. Branching, merge and shared-file policy

- **Branch:** Phase 9 work happens on `feature/phase-9-lucy`, from `80e3144`. `feature/phase-6c6-operations` remains the Phase 8 branch for CP4B and CP4C.
- **Shared files:** to avoid conflicts before the approved Phase 8 → Phase 9 ordinary merge (no rebase, no force push), this branch **does not edit**:
  - files Phase 8 is still likely to change: `phase8_implementation.md`, `phase8_acceptance_evidence.md`, `weekly_challenge_decisions.md`, `future_enhancements.md`;
  - application code or dependencies, during CP9.1(a).

  Under P9-SEQ, later authorised checkpoints may add code before reconciliation. That code goes into **new files** wherever possible (`src/diski9/lucy/`, the worker, new tests, a new migration), and edits to existing shared files stay small and are listed in each checkpoint report. Edits that could interfere with Phase 8 acceptance wait for reconciliation. These are `lab.py` value display, the Phase 8 test files and the European rules (CP9.7-A).
- **Decision register:** for that reason the Phase 9 decisions are recorded in a **dedicated register**, [`../product/phase9_decisions.md`](../product/phase9_decisions.md). At the reconciliation merge, one pointer row (P9-REGISTER) and the P8-EURO / OD-3 amendment cross-references are added to `weekly_challenge_decisions.md`, and the Phase 9 deferred items are added to `future_enhancements.md`.
- **Migration numbering:** the Lucy migration identifier is determined from the **actual migration head at implementation time** (currently `app_0012`, so the next would be `app_0013`). CP9.2 may now precede Phase 8 reconciliation (P9-SEQ). If both branches add a migration, the revision chain is reconciled at the merge before any shared database applies either one.

## 18. Outstanding assumptions, owner decisions and deferred items

### Technical assumptions (spike or later checkpoint)

1. `gpt-6.2-sol` API availability, structured outputs, tool use with hosted web search, and voice latency.
2. LiveKit long-running tool pattern: background research with conversation continuing, progress over RPC, and cancel.
3. Whether self-hosted workers consume only WebRTC minutes. The documentation meters agent session minutes for Cloud-deployed agents, but does not state the self-hosted case explicitly.
4. Deepgram accuracy for the owner's accent and football names with keyterms; `mip_opt_out` cost.
5. Cartesia stock female voice suitability. Pro overage is off by default; the page does not say how to turn it off again once enabled, so leave it off.
6. Worker resource use on the KVM2.
7. Licensing of stored citations and summaries over 13 months.
8. The audio-reactive orb using livekit-client audio levels.

### Owner decisions still open (at the named checkpoints)

| Decision | Checkpoint |
|---|---|
| Approval of the CP9.1(b) spike, after the provider account review (P9-SEQ) | 9.1(b) |
| Exact research schema and migration: proposed in [`phase9_cp92_research_framework_design.md`](phase9_cp92_research_framework_design.md) §11 (schema name `match_research` proposed; number assigned at implementation) | 9.2 |
| Python `lucy` extra and the vendored SDK | 9.6 |
| State B implementation scope, including §9.2 items 1–5 | 9.7-A |
| Acceptance of the provider data terms and the Cartesia plan timing | before the spike / before publishing |
| Local football store refreshes for testing and recording | separate |
| Phase 8 → Phase 9 merge timing | after Phase 8 closure |

### Deferred (not Phase 9)

- Jenkins (implementation, public access, paid offering);
- managed LiveKit agent hosting;
- historical calibration, automated learning and research performance dashboards using the retained runs;
- per-Beta-tester cost limits;
- a usage dashboard and billing;
- additional research providers (Brave);
- a public tool endpoint;
- human-like avatars;
- built-in recording and editing;
- long-term conversational memory;
- automated background research;
- portfolio optimisation or submission.
