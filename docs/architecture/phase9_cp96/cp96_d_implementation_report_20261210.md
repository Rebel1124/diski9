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
