# CP9.6-D implementation report: Lucy workspace and text interaction (10 Dec 2026)

Authorised by the owner on 10 Dec 2026 (with the CP9.6-B/C acceptance), under the approved
CP9.6 plan (`cp96_plan_20261210.md` §5.3, §13.2 decisions 1, 2, 5, 6, §13.4) and the Lucy
design record. Offline only: scripted responses, no paid provider call, no API-Football
request, no database refresh, no integrated CI. CP9.6-E, CP9.6-F and CP9.7 are not
started.

## 1. What was built

**`diski9.lucy` - a transport-independent core** (new package):

| Module | Role |
|---|---|
| `assistant` | `Assistant` config keyed by user and assistant (design record): Lucy = the accepted C3-M persona (`PERSONA_V2`) + discussion guidance v2 + workspace rules. Jenkins later becomes a second `Assistant` on the same core. |
| `model` | Conversation model interface (transcript-shaped items, function tools, usage in pricing units). `ScriptedModel` (offline) and `OpenAIConversationModel` (Responses API, strict function tools, `store=false`; lazy, not exercised live). `is_offline` positively identifies models that cannot reach a provider. |
| `context` | The match in context, resolved on the server (label, team and competition ids, research state A/B/C); upcoming research-visible fixtures for the picker. |
| `registry` | The trusted per-turn tool registry with generated strict schemas. Match-scoped tools are pinned to the match in context; ratings follow the state (A numeric, B numeric with the service's statistical-context note, C `team_ratings_qualitative` registered under the same name, no research context: no ratings tool). Arguments are validated strictly; the model cannot widen its permissions. All tools are local and read-only. |
| `sessions` | In-memory sessions (design record D-3: nothing stored in a database): one active session per user and assistant, one thread per match, history window, idle expiry. |
| `engine` | One budgeted turn (decision 6, §13.4): entry authorisation; worker slot; **one `usage_v2` reservation of activity `conversation` per turn**; tool loop bounded by model calls (4), tool calls (6), cumulative reserved units and a 60 s deadline; pre-dispatch authorisation and dispatch commitment before each model call; one settlement covering every billable call. |
| `service` | The web layer's single entry point: entitlement (signed in, onboarded, `lucy.research`), sessions bound to their user, match context, turns, usage. Refuses to run a model that could reach a provider in the web process. |
| `web` | `POST /lucy/session` (401 guest, 403 non-entitled, 503 when Lucy is not configured); HMAC-signed session metadata for the worker; LiveKit join token when the optional packages are installed. |
| `worker` | The text handler the LiveKit worker calls: verifies signed metadata, establishes the owner server-side, runs the same turn. `run()` needs the optional LiveKit packages (CP9.6-F). |
| `demo`, `demo_model` | Offline demonstration wiring and scripted demo replies (see §4). |

**Dash workspace** (`app/lucy_ui.py`, styles in `assets/style.css`):

- **Lucy tab `/lucy`** (owner only; not rendered for anyone else, and the page itself
  refuses): header with Lucy's orb; conversation on the left ("Talking about" strip,
  transcript, suggestion chips, composer); on the right the match card (picker, kickoff,
  research state, estimated goals and match-result chances where the state allows, Open in
  Match Lab), "Earlier this session" (resume a match's own thread) and the AI allowance.
- **Dock**: a Lucy button on every other page opens a compact conversation (same session
  and thread) that survives navigation; hidden on `/lucy`.
- **Ask Lucy** leads the Match Lab's Investigate stage (owner only) and opens the dock with
  that match in context.
- **States**: the orb breathes when idle and pulses with a turning ring while thinking
  (reduced-motion respected); the owner's message appears at once with a "Lucy is checking
  the data" indicator and the send button disabled; refusals and failures appear in the
  conversation in plain words; "Lucy is unavailable" when not configured; "available to the
  owner only" otherwise.
- **Usage panel** with the required wording, a simple default (used of US$20) and details
  (settled usage, reserved now as a temporary maximum, estimated provider cost, remaining).

**App changes (minimal):** `create_app(data, auth=None, lucy=None)`; the shell includes two
small stores and, for an entitled owner, the dock; `nav_links` adds Lucy only when
visible; the `/lucy` route; `render_detail(..., investigate_extra=None)` for Ask Lucy.
`tools/cp96_preview.py --lucy-demo` enables the demonstration locally.

## 2. Safeguards preserved

- **Entitlement:** enforced by `LucyService` on every action and re-checked by the research
  runtime (authoritative entitlement in production) before the reservation and before each
  dispatch. Guests and non-entitled accounts get no tab, dock or Ask Lucy, a refusing page
  and 401/403 at the endpoint.
- **Financial:** US$20 application ceiling, daily limits and the runaway guard via the
  existing ledger checks; one reservation row per turn, so the guard counts turns
  (decision 6); concurrent turns cannot oversubscribe (per-owner lock); settlement covers
  every call; local reads are free.
- **Research integrity / State A/B/C:** server-chosen tools per state; State C words only;
  no probability, odds, edge or value tools anywhere in the registry.
- **Privacy:** no conversation stored in a database; sessions bound to their user; the pane
  shows no account data or diagnostics (presenter-safe).
- **No write path:** the package imports no Your View, draft, entry, portfolio, adoption or
  Weekly Challenge service (static test); the only writes are ledger rows.
- **Isolation:** each match has its own thread; switching never carries one match's
  conversation or context into another (tested on the model input itself).
- **Runtime boundary:** the web process runs only offline models; the live model belongs
  to the Lucy worker (single runtime, voice-ready). The app builds and its tests pass
  without the `lucy` extra or LiveKit.

## 3. Tests

- `tests/test_cp96d_lucy_core.py` (17): registry per state and its strict schemas; the model
  cannot widen tools or point them at another fixture; ambiguous references reach the model;
  one reservation and one settlement per turn (usage_v2, conversation, both calls settled);
  runaway guard counts turns; ceiling and authorisation refuse before any model call;
  failures settled and shown; turn limit; match isolation and resume; demo replies quote
  the service's own figures and are accounted; entitlement refusals (guest, no feature,
  not onboarded); sessions bound to their user and expiring; the web process refuses
  provider-capable models; the Responses adapter sends strict function tools with
  `store=false`; signed metadata and the worker handler; the endpoint (200/401/403/503);
  no write path; server-established owner identity.
- `tests/test_cp96d_lucy_ui.py` (6): tab, dock and Ask Lucy for the entitled owner only;
  the unavailable state; workspace layout and usage wording; browser journey at 390, 768
  and 1280 px (loading state, chip and typed turns with "Checked ..." notes, allowance
  update, match switch with a fresh thread, resume, Ask Lucy opening the dock with the
  match, the dock surviving navigation, no horizontal overflow, no console errors); error
  and refusal states (allowance reached; guest).
- Screenshots: `docs/screenshots/cp96d/`.

## 4. The demonstration (what is and is not real)

The demonstration uses **scripted demo replies** (labelled "Scripted demo replies
(offline, no AI)"): a deterministic stand-in that calls the same read-only tools a real
model would and writes a short reply from what they return, so every figure is the
application's. Everything around it is the production path: entitlement, sessions, match
context, the trusted registry, the budgeted turn with ledger reservation and settlement,
the usage panel. The demonstration runtime uses the synthetic authoriser and an in-memory
ledger (accepted offline pattern) and refuses to start when `DISKI9_ENV=production`.

## 5. Limitations and decisions for the owner

1. **Live conversation is not yet wired end to end.** The live model runs in the Lucy
   worker over LiveKit (decision 1); the worker's text handler, signed metadata and session
   endpoint are built and tested offline, but the LiveKit agent process, the browser's
   LiveKit client and the production runtime wiring are exercised in CP9.6-F (separately
   authorised paid session). Until then a production deployment shows "Lucy is unavailable"
   to the owner.
2. **Owner tools** (`owner_tools`: my selections, portfolio review, Your View, research
   summaries) need the PostgreSQL competition database and are not yet in the registry;
   recommended for CP9.6-E with the research panel, where the research summary tool is
   needed anyway.
3. **Research panel** (reuse-first, start, progress, cancel, findings) is CP9.6-E; the
   workspace leaves room for it in the right column.
4. **Sessions** live in the web process's memory in the demonstration; in production they
   live in the worker (one per owner). A restart ends a session (D-3: nothing stored).
5. **Ask Lucy placement:** a card leading Investigate (approved entry point). A compact
   persistent entry in other stages is the dock button.

## 6. Estimates

CP9.6-D used about 22 h of the accepted 20–30 h. Remaining CP9.6: E 12–18 h (plus about 2 h
for owner tools in the registry), F 5–8 h; remaining Phase 9 otherwise unchanged
(CP9.7 22–36 h, CP9.8 22–35 h, CP9.9 20–30 h, CP9.10 17–26 h, Power & Tempo items 11–19 h).

## 7. Owner refinements (10 Dec 2026, within CP9.6-D; register P9-CP96-D-REFINE)

| # | Refinement | Implementation |
|---|---|---|
| 1 | Visual identity: blue and gold | Lucy's tokens now reference the Training Ground level tokens (`--lucy: var(--tg-l2)` blue, `--lucy-gold: var(--tg-l3)` gold; the level tokens are defined once with the Training Ground levels). Lucy's messages blue-tinted, owner messages gold-tinted, blue-and-gold orb (idle breathing and thinking animations kept), send button, chips, dock, Ask Lucy and Analyse Match in the same palette. Semantic colours (warnings, EV, outcomes, research-state badges, Model/Market role tags) unchanged. |
| 2 | Navigation icon | The Lucy-specific icon colour rule is removed: grey inactive, gold selected, shared hover and active background. |
| 3 | Workspace alignment | Conversation card and side column share one grid row (stretch), the last side card grows, the transcript flexes and scrolls internally with the composer fixed at the card's bottom; no fixed heights. Stacks naturally below 960 px. Browser check: bottoms within 2 px at 1280 px. |
| 4 | Analyse Match | A "Match research" card under the match card: prominent, disabled Analyse Match button ("Coming next"), the five research areas behind "What Lucy will research", and "Not available yet". No research engine, no provider call. |
| 5 | Chat \| Talk | Selector in the conversation header; the choice persists for the browser session. Talk replaces the composer with a voice placeholder (large orb, explanation, "Continue in Chat") over the same conversation and match. No microphone access, LiveKit voice, STT or TTS (static check in the tests). |
| 6 | Weekly history | Assessed only (section 8). The card stays "Earlier this session". |
| 7 | Open in Match Lab | Compact outlined button (the Back to Home style), still built with `links.lab_href`. |
| 8a | Unavailable research context | When ratings are not offered for the match's research state, the scripted reply says so plainly ("I can't give you a Power and Tempo comparison … I won't guess them") and lists what remains (form, head-to-head, fixture details). No ratings are invented; State A/B/C restrictions unchanged. |
| 8b | Allowance | `LucyService.allowance()` distinguishes **exhausted** (nothing left this month) from **insufficient** (less than one turn's reservation, US$0.09). A persistent status sits above the composer; input, send and suggestions are disabled; conversations, data and the reference stay available. A refused attempt adds its notice once, never repeatedly. The ledger's reservation check remains the control. |
| 8c | Demonstration usage | The allowance card reads "Demonstration allowance (simulated)" with a note that usage is simulated in a temporary in-memory ledger; the demo runtime is an `InMemoryRepository` and refuses to start in production (tested). |
| 8d | Time zone | Fixture times use the Match Lab convention (`ScreenerData.local` + zone label, e.g. "Sat 03 Oct, 16:00 SAST"); the scripted kick-off reply too. Stored values stay UTC. |
| 8e | Wording | Scripted Power and Tempo replies now lead with football meaning (who is stronger, what home advantage does, what to expect for goals), quote one pair of the application's estimated goals and offer the detail. The value disclaimer is no longer appended to a simple comparison. Persona and guidance untouched. |
| + | Match Reference | Section 9. |

## 8. Weekly conversation persistence: assessment and recommendation (not implemented)

**What exists.** Sessions are in memory (one per owner, one thread per match, 12-hour idle
expiry). Design record D-3 currently says *no transcripts stored*; research runs,
revisions and the usage ledger are retained 13 months (`match_research` schema, app_0013/14).
The authoritative week is `challenge.home.research_week`: Monday 00:00 SAST to the next
Monday 00:00 SAST (exclusive), the same definition used by Home and the research list.

**Recommendation (smallest appropriate approach).**

- **Owner decision needed first:** amend D-3 from "no transcripts stored" to "Lucy text
  conversations retained until the end of the research week, then deleted". Voice audio
  stays unrecorded; spoken turns would be stored only as their text transcript (CP9.8).
- **Storage:** one new table in the existing `match_research` schema (migration app_0015),
  `conversation_turns`: `user_id`, `assistant`, `fixture_id`, `week_start` (the
  `research_week` start, computed server-side), `seq`, `role` (owner/lucy/notice), `text`,
  `checked`, `created_at` (database clock). Owner isolation by the schema's existing
  `match_research.user_id` transaction setting and row policy pattern; the
  `research_service` repository writes it, nothing else. No model outputs other than the
  visible reply; no tool payloads.
- **Reading:** `SessionStore` becomes a cache over the table: on open it loads only the
  current week's threads for that owner and assistant; "Earlier this week" lists that
  week's fixtures. Match isolation is unchanged (one thread per fixture; the model still
  receives only the active thread's window).
- **Weekly reset and deletion:** rows with `week_start` before the current week are
  invisible immediately (query filter) and physically deleted by a small idempotent purge
  step on the existing scheduler tick (and on open, as a backstop). The purge touches only
  `conversation_turns`: sealed research, revisions, judgement threads, integrity records,
  the usage ledger, Your View and portfolios are separate tables and are never deleted or
  changed by it.
- **Distinguishing retention:** conversations live one week (convenience); research and
  ledger rows keep their 13-month integrity retention. A conversation may *refer* to a
  research run by id, never copy or alter it.
- **Implications:** a stored-transcript privacy statement for the owner (and later
  Jenkins/public users, where a shorter or opt-in policy may be wanted); backups contain
  up to a week of text; PostgreSQL required (demo/SQLite keeps memory-only); tests for
  isolation, week boundary at Monday 00:00 SAST, purge scope and restart survival.
- **Effort:** 8–12 h (migration and repository 3–4 h, session store and purge 2–3 h, UI
  label and resume 1 h, tests including PostgreSQL integration 2–4 h). Best placed with
  CP9.6-F, when the worker (which owns live sessions) is wired; it does not need
  CP9.6-E.

## 9. Match Reference dashboard

A section below the workspace, re-rendered whole on every match change (picker, Ask Lucy,
resume), so no figure of a previous match can remain. Module `diski9/app/lucy_reference.py`;
no calculation of its own:

| Card | Source (unchanged Match Lab services) |
|---|---|
| Estimated goals: Diski 9 model and market-implied, home/away/total, one-line gist | Goal Model payload via `lab_context.resolve` (research context, as a Match Lab research link); CP4R `ScreenerData.market_baseline` (fresh or historical fit, or its stated reason) |
| Probabilities and odds, market selector (Match Result, BTTS, Over/Under 2.5) | `lab.market_value` → `odds.value.compare`: model (or market-implied fit in State B) probability, margin-removed market probability, observed consensus odds; `views.freshness_text` for observation times. No edge, EV or verdict. |
| Power & Tempo: scores, ranks, interpretations, "How they compare" | `power_tempo.view_model` and its team cards and story |
| Recent form: Diski Form Score and W/D/L | `views.form_tile`, `lab._recent_summary` |
| Expanders: league positions, head-to-head, league Power & Tempo scatter, recent rating history | `views.positions_section`, `views.h2h_section`, `power_tempo` scatter and history blocks |

The analytical context line (latest data, model calculation and odds observation times,
SAST) is the Match Lab's `context_line`. Unavailable data shows a stated unavailable state
(no model, no market fit with its reason, no prices). Viewing, expanding or switching
reads stored data only (tested: no ledger usage; the module imports no provider, research
or Lucy code). The figures are the Match Lab's, which the owner can see there anyway; what
Lucy may consume remains her registry's State A/B/C decision. No visualisation needed
deferral: all reuse existing components.

**CP9.6-E requirement recorded (P9-CP96-D-REF):** extend the reference with Lucy's
research-based view as a third, separately labelled column (original model, market,
Lucy's research), showing proposed estimated-goal adjustments and which research result
or approved revision is displayed; conditional scenarios separate from active
recommendations; distinct from Your View; no automatic approval, application or Your View
writes (CP9.7 boundaries unchanged).

## 10. Refinement tests and estimates

- Core: 20 tests (adds allowance states and single notice, unavailable-ratings reply and
  SAST, demo ledger isolation and production refusal; demo wording assertion updated).
- Interface: 13 tests (adds palette and nav-icon conventions, Analyse/Talk placeholders
  with no voice APIs, SAST kick-off and Open in Match Lab, allowance status disabling the
  composer, reference data consistency with the Match Lab sources, reference unavailable
  states, no paid or provider calls). Browser journeys at 390/768/1280: Talk mode, card
  alignment and internal scrolling, reference market selector, reference switching with
  no stale figures, allowance status without repeated notices.
- Effort for these refinements: about 7 h (Match Reference about 3 h of it). Remaining
  estimates unchanged except the weekly persistence option (+8–12 h, if approved) and
  CP9.6-E +1–2 h for the research column in the reference.
- Regression after the refinements: Lucy core and interface, navigation, Challenge state
  and interface, Match Lab stages, Match Lab and Power & Tempo interface: 162 passed;
  A3 guidance (unit and browser), app, finance, Power & Tempo browser, detail layout and
  CP3B-1: 103 passed. Lint and format clean. Screenshots refreshed in
  `docs/screenshots/cp96d/` (new: `lucy_talk_*`, `lucy_reference_*`).

## 11. Close (10 Dec 2026): Match Reference simplification and acceptance

- **Simplified (presentation only):** the Match Reference keeps Estimated goals and
  Probabilities and odds side by side on desktop, with Power & Tempo (scores, ranks,
  descriptions, How they compare) across the full width beneath; everything stacks on
  phones and tablets. The Recent form card and the positions, head-to-head, scatter and
  rating-history expanders are removed from the Lucy interface; a note points to the
  Match Lab and to asking Lucy. Services, calculations, data, Lucy's tools (team matches,
  head-to-head, standings, team ratings) and permissions are unchanged; the Match Lab is
  unchanged. Provenance, timestamps, unavailable states and the model/market distinction
  are kept.
- **Weekly conversation history:** approved for CP9.6-F (P9-CP96-WEEKLY, design record
  D-3a); not built.
- **Tests at close:** Lucy core and interface 33 passed, including browser journeys at
  390/768/1280 that check the reference layout (side by side only on desktop, Power &
  Tempo full width beneath) and that switching leaves no figure of the previous match.
- **Accepted** (P9-CP96-D-ACCEPT). Remaining estimates: CP9.6-E 13–20 h (12–18 h, about
  2 h Challenge-data tools, 1–2 h research column in the reference, minus overlap),
  CP9.6-F 13–20 h (5–8 h plus weekly persistence 8–12 h); later checkpoints unchanged.
- **Colour consistency across the app (owner, at close):** the dock, the floating Lucy
  button, the Ask Lucy card and button, bubbles, suggestions, send button, orb (idle and
  thinking) and status indicators all use the one shared Lucy stylesheet section, built
  on the Training Ground blue and gold tokens. A browser check now reads the rendered
  colours of the dock, button, Ask Lucy card, bubbles, send button and orb at every
  width and fails on any legacy violet or Lucy teal. Semantic colours (warnings,
  research-state badges, Model/Market tags) and the shared outlined Match Lab and Back to
  Home buttons keep their application-wide styling.
