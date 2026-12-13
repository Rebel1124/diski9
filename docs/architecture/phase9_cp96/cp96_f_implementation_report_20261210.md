# CP9.6-F implementation report (offline) — 10 Dec 2026

Branch `feature/phase-9-lucy`. Authorisation: CP9.6-F offline implementation (owner, 10 Dec
2026, after P9-CP96-E-ACCEPT). **Stopped for owner review.** Nothing in this step made a
paid provider call or an API-Football request, refreshed football data, ran integrated
CI, activated voice, applied a migration to a shared database or touched a production
competition database. CP9.7 not started.

## 1. Summary

| Deliverable | State | Where |
|---|---|---|
| A. Production worker, Responses conversation, LiveKit text transport, browser connection, signed handoff | Implemented and tested offline; live run not attempted | `lucy/worker.py`, `lucy/production.py`, `lucy/web.py`, `app/lucy_static/`, `app/lucy_ui.py`, `app/factory.py` |
| B. Structured collaborative judgement (mandatory) | Implemented on the CP9.5 services | `lucy/collaboration.py`, `app/lucy_research_ui.py` (commit 347658f) |
| C. Research-aware conversation on one explicit anchor | Implemented | `lucy/research.py`, `lucy/registry.py`, `app/lucy_reference.py` |
| D. Weekly conversation history | Implemented (`app_0015`, not applied anywhere shared) | `migrations_app/versions/app_0015_lucy_conversations.py`, `lucy/history.py`, `backend/repositories/conversations.py`, `lucy/sessions.py` |
| E. Progress and timestamps | Plain indicator; research age vs evidence freshness | `lucy/research.py`, `app/lucy_research_ui.py` |
| F. Challenge-data tools on a controlled database | Verified on the disposable PostgreSQL cluster | `tests/backend/test_backend_lucy_owner_tools.py` |
| G. Financial and privacy verification | Verified offline | `tests/test_cp96f_finance.py`, `tests/test_cp96f_worker.py` |
| H. Accepted design kept | Blue/gold, simplified Match Reference; no removed card reintroduced; Match Lab untouched | — |

Commits (all `[skip ci]`): 347658f (judgement), b451ae8 (weekly history, app_0015,
agreement persistence), 7d3e1d1 (anchor, progress, freshness), and the F-A/F/G/docs
commit that carries this report.

## 2. What was built

### A. Live text conversation (no voice)

* **Signed handoff.** `POST /lucy/session` (owner entitlement checked server-side) mints
  HMAC-signed metadata (`u`, `s`, `a`, 10-minute expiry) and a LiveKit join token whose
  identity is the owner, which may publish **data only** (`canPublish: false`), and which
  **dispatches the worker** (`diski9-lucy`) with the signed metadata. A pre-existing bug
  (`with_ttl` given an integer) was found and fixed. The endpoint also returns the
  LiveKit URL (only a `wss://` URL is accepted).
* **Worker** (`python -m diski9.lucy.worker start`). Fails closed unless `LUCY_ENABLED=1`,
  `LUCY_TRANSPORT=livekit` and the session secret are set and the research runtime's own
  production checks pass (key, explicit US$20 ceiling, accepted model configuration,
  authoritative entitlement authoriser). Text only: `AutoSubscribe.SUBSCRIBE_NONE`, no
  tracks, no STT/TTS/VAD/AgentSession. It refuses a job whose metadata does not verify,
  answers only the participant the handoff names, handles one turn at a time per room,
  and replies on `lucy.reply`. Each job process builds its own handler (no database pool
  or HTTP client crosses a fork).
* **One turn engine.** `TextHandler` runs `engine.run_turn` with the accepted
  `OpenAIConversationModel` (unchanged default model, `store=False`), the research view
  with its discussion, the read-only Challenge-data tools (principal loaded from the
  database), and the week's history. Entitlement is re-checked by the authoritative
  authoriser at every reservation.
* **Browser.** The vendored `livekit-client` 2.26.2 (the spike's pinned build; SHA-256
  checked by a test) and `lucy_live.js` are served from `/lucy/static/` **only** when
  `LUCY_TRANSPORT=livekit` (404 otherwise; not under `assets/`, so never loaded on other
  pages or in the demonstration). The client never asks for the microphone or camera.
  In live mode the workspace's Send goes to the worker; the reply (already in the week's
  history) re-renders the conversation. The demonstration always stays local.
* **Production wiring.** `lucy.production` builds the live pieces in one place; the app
  factory attaches Lucy only when accounts exist and `LUCY_ENABLED=1`, and a
  misconfiguration leaves Lucy unavailable (logged by type only) without stopping the
  app. The web process keeps an inert offline model, so it can never call the
  conversation provider itself.

### B. Collaborative judgement

As reported at commit 347658f: the owner's challenge is a recorded argument; the paid
assessment (up to **US$0.09**, shown before dispatch, one explicit confirmation) runs
through `collab_assess.assess_once` and the accepted F3 validation; research-evidence
reassessments become **formal revisions** (validated like research) that only the owner
approves or declines; owner-observation changes stay in the discussion; conditional
scenarios are shown separately and never active; agreement is a separate owner action on
the current snapshot; the sealed record is never rewritten. Chat cannot bypass any of
this: a disagreement in conversation points to Discuss with Lucy and changes nothing.

### C. One research anchor

`view["anchor"]` (run, original or revision number) drives the findings header, the Match
Reference label ("Lucy's research (approved revision 1)") and the `research_findings`
tool's `based_on`. The tool now also returns *why* for each factor, dated evidence with
publishers, *what could change it* (uncertainty, pending revisions, conditional
scenarios), 1X2 probabilities (States A/B only) and a discussion summary. Tested: the
same anchor and the same numbers on all three surfaces before and after an approved
revision.

### D. Weekly history (`app_0015`)

`match_research.conversation_turns`: insert-only for the web role; row-level security by
session user **and current research week** (database clock), so the previous week is
unreadable from Monday 00:00 SAST even before cleanup; a trigger refuses writes to any
other week or user and stamps `created_at` from the database; `purge_expired_conversations()`
(SECURITY DEFINER) deletes only expired conversation turns; browser and research roles
have no access; no audio column of any kind. Sessions load the week's threads, roll over
at the boundary and persist every turn; the card is now **"Earlier this week"**. A turn in
flight across the boundary lands whole in the new week. Recorded agreements stay in their
existing `app_0014` storage and survive restarts.

### E. Progress and timestamps

Running research shows "Running for m:ss · usually a few minutes" and Stop — no stage
wording, because the worker reports no reliable stages. Findings show the anchor, *when
Lucy researched* ("researched 4 min ago") and, separately, *when the newest evidence was
published*. The earlier "just now" vs sealed-time screenshot was consistent: the demo
clock was frozen at the 18:00 SAST snapshot; the demonstration clock now ticks.

## 3. Tests (all offline)

| Suite | Result |
|---|---|
| `test_cp96f_history.py` (restart, owner/match isolation, boundary, cleanup, in-flight) | 8 passed |
| `test_cp96f_judgement.py` (judgement, anchor, freshness, plain progress, chat disagreement, discussion browser journey ×3 widths) | 14 passed |
| `test_cp96f_worker.py` (handoff, bridge, token, static route, production gating, live-mode browser journey ×3 widths) | 12 passed |
| `test_cp96f_finance.py` (ceiling authority, full-journey reservation/settlement, pre-dispatch refusals, logs, no audio, Jenkins isolation) | 6 passed |
| `backend/test_backend_conversations.py` (app_0015 on PostgreSQL: week function, restart, RLS isolation, insert-only, boundary, purge, DB clock, agreement restart) | 8 passed |
| `backend/test_backend_lucy_owner_tools.py` (registry on PostgreSQL: isolation, unavailable data, State C, no writes) | 5 passed |
| CP9.6-D/E regression, migrations, judgement backend, app | passing (see §8 for the combined run) |

Disposable PostgreSQL only (`127.0.0.1:55432/diski9_test`). Note: two PostgreSQL test
runs must not share the database at the same time (each resets the schema); one
intermittent failure during this work came from running two at once.

Screenshots: `docs/screenshots/cp96f/lucy_live_text_{390,768,1280}.png` (live-mode
journey, worker stand-in) and `lucy_discuss_{confirm,assessed}_{390,768,1280}.png`
(discussion: the US$0.09 confirmation, then Lucy's assessment with "What the discussion
changes"), plus the CP9.6-E set.

## 4. Migration requirements and owner-side steps

`app_0015` is **not applied** to any evaluation or production database. Applying it
needs your approval. When approved (evaluation database first):

```bash
diski9 app-db upgrade --revision app_0015
```

It adds one table, two functions, one trigger, one policy and grants for `diski9_app`
only; downgrade drops them (conversation turns are disposable by design). For the live
session you would also set, on the server and the worker host (values never in the
repository): `LUCY_ENABLED=1`, `LUCY_TRANSPORT=livekit`, `LUCY_SESSION_SECRET` (≥32
characters), `LIVEKIT_URL` (wss), `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, the existing
research settings and `LUCY_MONTHLY_BUDGET_USD=20`; install the optional `livekit-agents`
and `livekit-api` packages on the worker host; start the worker with
`python -m diski9.lucy.worker start`. A daily `SELECT match_research.purge_expired_conversations()`
(or the existing reconciler schedule) performs cleanup; access is already closed at the
boundary without it.

## 5. Limitations

* The live LiveKit path (token → dispatch → worker → reply) is verified offline only:
  the bridge, handler, token claims and browser wiring are tested, but no LiveKit server
  was contacted. The live session is the first end-to-end run.
* In live mode the web re-renders from the week's history after each reply; the
  optimistic bubble may briefly differ from the stored text if the worker refused.
* Two rooms open for the same owner at once share history but not in-memory turns until
  the next reload (sequence numbers stay contiguous under an advisory lock).
* State B and State C live fixtures may not exist in the evaluation data at session
  time; the plan reports this rather than fabricating them.
* The assessment is a conversation-activity lookup (accepted C3-M design), distinguished
  from turns by its reservation (US$0.085 vs US$0.09).

## 6. Integrated CI and controlled live owner session (proposal — not authorised)

**Integrated CI:** one consolidated run on `feature/phase-9-lucy` after your review (full
suite including PostgreSQL and browser jobs), no provider secrets.

**Live session** (owner present, evaluation environment, `app_0015` applied with
approval, hard stop at **US$3.00** reserved):

| # | Step | Checks | Expected | Max reserved |
|---|---|---|---|---|
| 0 | Preflight: worker starts, `/lucy/session` token, worker joins, ledger baseline | fail-closed config, no audio track | US$0 | US$0 |
| 1 | Conversation and tool selection (4 turns: favourite, ratings, form/H2H, table) | tools chosen, State A numbers, SAST | ~US$0.08 | US$0.36 |
| 2 | Match switching and weekly recovery (2 turns, browser reload, worker restart, 1 turn) | per-match threads, history restored | ~US$0.06 | US$0.27 |
| 3 | Analyse Match, then reuse | confirmation US$0.78, Stop, findings, reuse free | ~US$0.14–0.28 | US$0.78 |
| 4 | Research-aware follow-up (2 turns) | anchor named, why/evidence, freshness | ~US$0.05 | US$0.18 |
| 5 | Collaborative judgement (2 assessments: one research-evidence → approve revision; one observation → stays in discussion; decline path checked on the pending revision first) | US$0.09 shown, revision only on approval, sealed record intact | ~US$0.06 | US$0.17 |
| 6 | Agreement persistence (agree, restart, reload) | agreement recorded once, survives restart | US$0 | US$0 |
| 7 | Match Reference consistency | same anchor and numbers as findings and chat | US$0 | US$0 |
| 8 | Challenge data (2 turns: selections, portfolio review) | own data only, read-only | ~US$0.05 | US$0.18 |
| 9 | State restrictions (State B and C fixture, 1 turn each, if present) | numbers/words rules | ~US$0.03 | US$0.18 |
| 10 | Finance and privacy (ledger reconciliation, logs, history table) | every reservation settled once | US$0 | US$0 |
| | **Total** | | **~US$0.50–0.80** | **≤ US$2.12** (US$3 hard stop) |

Estimates use the versioned pricing table (turn ~US$0.01–0.03, assessment ~US$0.03,
investigation ~US$0.14–0.28 depending on searches). Missing State B/C fixtures are
reported, not created.

## 7. Remaining effort (estimate)

* Owner review of this checkpoint and any refinements: 2–4 h.
* Integrated CI run and fixes: 1–2 h.
* Live session (with you): 1.5–2 h, plus 1–2 h for any live-only fixes.
* CP9.6 close-out documentation: 1 h.

## 8. Combined regression

Run after all CP9.6-F work, alone on the disposable PostgreSQL cluster: lint clean;
**275 passed** (all `test_cp96*` suites, `test_app`, and the backend conversations,
Lucy owner-tools, judgement, migrations, upgrade-paths and owner-tools suites). The
discussion browser journey was added afterwards and passed separately (3 widths).

## 9. Owner clarifications before integrated CI (11 Dec 2026)

### A. Collaborative judgement — full CP9.5 framework

**Answer.** The report's wording described a deliberate rule for **formal revisions** (a
revision is validated like research, so it must rest on sealed research evidence), not a
limit on the discussion. Review against the accepted CP9.5 contract nevertheless found
four **workspace narrowings** (the engine itself was never changed). Each is now
corrected with the smallest change, in `lucy/collaboration.py`, `lucy/service.py`,
`lucy/registry.py` and `app/lucy_research_ui.py`:

| # | Narrowing found | Correction |
|---|---|---|
| A1 | Every owner point was sent as an `owner_observation`, with no way to give a source | The owner chooses how to describe a point (*New information (a report or source)*, *Something I've seen or know first-hand*, *My reasoning*, *Another way to read the evidence*, or **Let Lucy decide**, the default) and may add a source. Sent as judgement/1 `suggested_kind` (never binding: Lucy classifies every element herself) and `external_reference` (recorded, never fetched, as accepted in CP9.5-F) |
| A2 | An override could be offered as a formal revision even when Lucy's basis was only the owner's observation | A formal revision is offered only when Lucy's reassessment rests on sealed research evidence she cites in her own **verified-fact** elements; anything else stays in the discussion |
| A3 | Owner agreement was always unconditional, so it was refused whenever conditions were open | Agreement names every open condition and is recorded as conditional ("I agree, if these conditions hold"), as F3 requires |
| A4 | With a conditional adjustment, "What the discussion changes" showed the all-conditions-holding numbers as the result | The discussed result is the engine's **unconditional** scenario; each conditional scenario is shown separately ("Only if ..."), with its own estimated goals, and in Lucy's tool output |

What is unchanged and now tested through the workspace path: new information, credible
observations, reasoning and alternative readings all reach Lucy's independent
assessment; her classification and the accepted F3 rules decide what may move numbers
(credible observations up to the moderate band, verified facts higher, speculation and
uncertainty none, all category limits, bands, event caps, state restrictions, conditional
rules and double-counting checks as accepted); a reply that tries to move numbers on
speculation is **rejected by the engine** and changes nothing; full, partial and
conditional agreement, respectful disagreement and reconsideration are the engine's
outcomes and are displayed; sealed research stays immutable; revisions need the owner's
explicit approval. New owner information can change the **discussed** view within the
collaborative bands; it becomes part of Lucy's **research** only once research can verify
it (a fresh investigation), and then only as a revision the owner approves.

Tests: `tests/test_cp96f_collab_scope.py` (8): sourced new information sent with its
kind and source; conditional position shown separately and agreed only conditionally;
speculation moves nothing; speculation with numbers rejected by the engine (paid check
still settled once); observation-only override stays in the discussion; research-backed
reassessment still offered for approval; invalid kind and over-long source refused
before any charge; the workspace defines no bands or rules of its own.

### B. Financial settlement — policy unchanged

"Settled exactly once and never above the reserved amount" described the **observed**
test journey only. The accepted policy is unchanged: reported usage is charged in full,
even above the reservation, and flagged `exceeded_reservation`; it is never capped.
`git diff 20d4008..HEAD` over `match_research`, `research_service`, `research_providers`,
the research and judgement repositories and the earlier migrations is **empty**, so
cumulative reservations, concurrency and lock ordering, month-boundary handling, unknown
usage (charged the full reservation) and idempotent settlement are exactly as accepted
and covered by their existing suites (`test_backend_c3m_settlement`,
`test_backend_research_budget`, `test_backend_cp96_month_boundary`,
`test_backend_concurrency` and others). New test: an assessment whose reported usage far
exceeds its US$0.085 reservation is recorded in full and flagged
(`test_an_overrun_is_recorded_in_full_and_flagged`).

### C. Weekly history

* **Cleanup trigger (was missing; added).** Two operational triggers, both deleting only
  expired conversation turns: (1) in-process, the first session to enter a new research
  week runs the cleanup once per process; (2) `diski9 lucy-purge-conversations`, with a
  daily systemd timer at 00:15 SAST (`deploy/systemd/diski9-lucy-purge.{service,timer}`)
  that the deployment must enable. Before this, cleanup existed only as a database
  function with no caller.
* **Immediate inaccessibility at Monday 00:00 SAST:** enforced by row-level security on
  the database clock, independent of cleanup (tested on PostgreSQL).
* **In-flight requests cannot recreate expired history:** the week is decided at write
  time and the insert trigger refuses any other week, even for the maintenance role
  (tested in memory and on PostgreSQL).
* **Cleanup scope:** the function's only statement deletes from
  `match_research.conversation_turns` (checked from the database's own function body);
  counts of runs, revisions, ledger, judgement threads and rounds (agreements), Your View,
  drafts, entries, submissions and submission views are unchanged after a purge (tested).
* **Owner and match isolation:** server-side (session user set per transaction, RLS by
  user and week, insert trigger by session user; threads keyed by match).

### Owner-side setup

`docs/evaluation/phase9_cp96f_live_session_runbook.md` with a launcher,
`python -m diski9.lucy.live_session preflight | start | reconcile`: it passes only the
four live keys (never voice keys), uses only `diski9_phase9` at `app_0015`, sets the
session ceiling to month-to-date + US$3.00 through the existing ceiling (never above
US$20), starts the web app and worker together and reconciles the ledger afterwards. The
LiveKit runtime is a new optional extra `lucy-live` (`livekit-agents==1.9.1`,
`livekit-api==2.0.1`, the spike's verified versions; additive lock change; not installed
in CI).

## 10. Match Lab enhancement: Current league table (owner request, 11 Dec 2026)

A new expandable section, **Current league table**, sits in Identify immediately below
the Power & Tempo charts. The expander order is now: Current league table → League table
by Power and Tempo → Average goals per match. It is collapsed by default and uses the
existing `pt-more` expander styling.

**Data source and services reused.** No new data, provider or refresh.

- **Official standings first:** `ingestion.reference.latest_standings(conn, competition, season, at=cutoff)`.
  This is the API-Football `standings_snapshots` retrieval nearest before the fixture's
  analysis cutoff, so there is no look-ahead. It provides every column (rank, P, W, D,
  L, GF, GA, GD, Pts) and the competition's own ranking rules.
- **When it is used:** only if it was retrieved at or after the last eligible league
  result before the cutoff. Otherwise it would show an out-of-date table as current.
- **Calculated fallback:** `screener.engine.computed_table` (points, then goal
  difference, then goals scored), plus a W/D/L tally from the same eligible results
  (`league_matches`) before the cutoff. A note says it is not the official table.
- **Shared data:** both use the same connection and `cutoff` as the Power & Tempo card.
  The view model's cutoff equals the payload cutoff (tested).

**Presentation.**
- Columns: Pos, Team, P, W, D, L, GF, GA, GD (signed), Pts.
- The home and away rows are bold, with the team name in the existing `--out-home` blue
  or `--out-away` gold and a matching left bar, as in the Power & Tempo table.
- Sorting uses the same pill toggle pattern as the Power & Tempo table: Table order
  (default), Goal difference, Goals for, Goals against, Team.
- Header cells carry `scope` and full-name titles.
- The lead line states the data cutoff, and for official data the retrieval date.
- At phone width the table is tightened so all ten columns fit without horizontal
  scrolling (browser-tested).

**Limitations, shown in the UI rather than an incorrect table.**
- Competitions split into groups: "split into groups" message; groups are not flattened.
- No results before the cutoff: "No league results are available before this match yet."
- The calculated table does not apply competition-specific tie-breaks (for example
  head-to-head), awarded results or points deductions. The note says so.
- Context only: the table does not change the estimated goals or probabilities.

**Preserved.** The following are unchanged:
- Investigate league positions;
- the Power & Tempo charts, table and methodology;
- the Goal Model and probabilities;
- Lucy and the other Match Lab sections.

The one existing assertion changed is the expected expander order in
`test_cp96_power_tempo_ui`.

**Tests** (`tests/test_cp96f_league_table.py`, 8):
- official at the cutoff;
- no look-ahead (an earlier cutoff gives the calculated table or "unavailable");
- a stale official snapshot gives the calculated table, matching `computed_table`, with
  P = W + D + L, Pts = 3W + D and table order, and a cutoff before the last match drops
  those results;
- groups;
- no results;
- highlighting, sorting and collapsed state;
- card order and cutoff;
- browser test at 390/768/1280: collapsed, opens, the highlight colours equal the CSS
  variables, sort switches to one visible table, no page or table overflow.

Screenshots: `docs/screenshots/cp96f/cp96f_league_table_{1280,768,390}.png`.

## 11. Pre-CI local full suite (11 Dec 2026)

The local full suite (one process, disposable PostgreSQL 16) gave 5,365 passed,
58 skipped and 5 failed. Root causes:

| Test | Root cause | Action |
|---|---|---|
| `test_backend_lucy_owner_tools::test_owner_and_match_isolation_through_the_registry` | Interference: it overlapped a concurrent browser run and mid-run edits. | Passes when run alone; no change. |
| `test_backend_match_research::test_schema_objects_exist` | Stale expectation. `app_0015` (CP9.6-F) intentionally adds `match_research.conversation_turns`. | Expected tables and RLS map extended (stricter, not weaker). |
| `test_backend_phase8_cp2b2_browser::…[guest]` / `[signed_in]` | Not updated for the accepted four-stage Match Lab (CP9.6-B/C, e2ed6bb). The context accordion `.ctx-acc` no longer exists, and only the active stage's text is visible. | The journey now opens the Evaluate stage to set match context and reads text across all four stages. Assertions unchanged. |
| `test_backend_phase8_r5_lab_browser::test_match_lab_journey_research_to_submission` | Same as above. | Same correction. Assertions unchanged. |

No integrated CI had run since CP9.6-B/C, so these had not been seen before.
`test_backend_phase8_cp3a5` still refers to the retired accordion. It runs only against
a real Supabase Auth server and is skipped locally and in CI, so it is noted here rather
than changed.

## 12. Integrated CI 227 (authorised single run, 11 Dec 2026)

**Run.** Run 48705961277, CI 227, `workflow_dispatch` on `feature/phase-9-lucy` at
ae9e847. CI configuration was unchanged. Ran 03:27:49–04:25:57 UTC (58 min job; pytest
56 min 28 s). There were no paid calls, no production access, no data refresh, and no
concurrent run.

**Outcome: failed.** 5,440 passed, 2 failed and 1 skipped, out of 5,443. CI was not
rerun.

| Test | Root cause | Correction (e263895) |
|---|---|---|
| `test_backend_lucy_owner_tools::test_owner_and_match_isolation_through_the_registry` (new in CP9.6-F) | Test isolation. Lucy's `my_your_view` is pinned to the match, not a round, so it reads the current round: the open round with the earliest deadline ahead. `test_backend_locked_entry` runs just before it in the shared session database and leaves an open round closing 3 h ahead. That round displaced this test's round, which closed a day ahead. The local run also showed this; I wrongly put it down to interference. | The test's round now closes a minute before any other open round, so the product's own current-round rule selects it. If another round closes within six minutes, the test waits for it to pass. (A first version also required at least 2 h; §13 corrects that.) Assertions unchanged. The product rule is unchanged. |
| `test_backend_phase8_cp3a5::test_cp3a_integrated_journeys` (runs only with a real Supabase Auth server, so it was skipped locally) | Not updated for the accepted four-stage Match Lab. It opened the retired context accordion, and the Weekly Challenge panel is shown only with Decide. | Match context is set via Evaluate, and Decide is opened before the Weekly Challenge panel is read or used, so "empty" checks cannot pass merely because the panel is hidden. Assertions unchanged. |

**Local verification.** Both corrections pass locally. The full local suite was then
rerun under CI-equivalent conditions, using the official Supabase Auth v2.198.0 release
binary (the version CI uses) against the disposable PostgreSQL, so the CI-only
auth/browser tests also ran. Its result is recorded in §13.

**CI status.** A further integrated CI run needs owner authorisation; none has been
started.

## 13. CI-equivalent local rerun (11 Dec 2026)

**Conditions.**
- Full suite at e263895 against the disposable PostgreSQL (port 55432).
- Real Supabase Auth: the official v2.198.0 release binary, prepared by `tools/local_auth/local_auth.py`.
- `DISKI9_REQUIRE_SUPABASE_AUTH=1` and `DISKI9_REQUIRE_BROWSER=1`, so nothing that CI runs could skip.
- No paid calls, no production access and no data refresh.

**Result: 5,442 passed, 1 failed, 0 skipped (5,443), 1 h 08 min 50 s.**
- The cp3a5 integrated journeys passed with real auth.
- The one failure was the owner-tools isolation test.
  - Its first correction refused to run when another open round closed within 2 h.
  - Here a round left by `test_backend_locked_entry` closed 1 h 34 min ahead, so the guard failed.
  - The 2 h floor was arbitrary: the module needs only seconds, and a round closing 12 minutes ahead publishes and passes.

**Second correction.**
- The test's round closes a minute before the earliest other open deadline.
- If that deadline is within six minutes, the test waits for it to pass, then re-checks.
- Assertions are unchanged.

**Verification of the second correction.**
- With a leftover round closing 90 min ahead (the failing condition): passed.
- With a leftover round closing 3 min ahead: passed after its 181 s wait.
- `test_backend_locked_entry` + Lucy owner tools + owner tools: 42 passed.
- Ruff check and format: clean.

The full suite was not rerun after this test-only change. The other 5,442 tests passed in this run. An integrated CI run needs owner authorisation.

## 14. Owner review before CI 228 (11 Dec 2026)

### 14.1 Lucy owner-tools isolation test: deterministic, no real-time wait in practice

**Options considered.**
- *Controlled time.* `rounds.current_round` reads the database clock
  (`transaction_timestamp()`), so the test cannot control it without a production change.
  Rejected.
- *Cleanup of other modules' rounds.* This would change other modules' data in the shared
  session database. Rejected as unsafe.
- *Isolated fixtures.* A separate database per module would be an infrastructure
  redesign. Rejected.
- *The product's own tie-break.* When several open rounds share the earliest deadline,
  `current_round` shows the most recently published one. **Adopted.**

**Solution.**
- The test's round closes at the same second as the earliest other open deadline (a day
  ahead when there is none).
- Publication truncates to the second, so the test's round never closes later than that
  deadline. Being published last, it is the current round under the product rule.
- No production change. All isolation assertions are unchanged.
- The one residual wait: if another round closes within 20 s (too soon for any round to
  publish and confirm), the test waits for that deadline to pass.
  - **Maximum wait: 21 s**, and only in that case.
  - Waits seen so far: 0 s in every observed CI and local ordering.
  - The previous version could wait up to about 6 minutes.

**Targeted results.**
- Leftover round closing 90 min ahead (the CI 227 condition): passed, 1 s, no wait.
- Leftover round closing 8 s ahead: passed after a 9 s wait.
- Mutation (test round 1 s after the leftover): failed as expected. The tie-break is
  what makes the test pass.
- `test_backend_locked_entry` + Lucy owner tools + owner tools: 42 passed.

### 14.2 Current league table

**Concrete issues found and corrected.**
- A calculated table was only identified in the note below it. The heading now reads
  "Calculated table (not official): results before …"; official tables keep "Official
  standings as retrieved …".
- Team names cut short on mobile now carry the full name as a tooltip.

**Confirmed unchanged.**
- The calculated table's note on tie-breakers, awarded results and points deductions.
- The cutoff: official snapshots retrieved at or before the cutoff only, results with
  kickoff before the cutoff only, no look-ahead (tested).
- Mobile readability at 390 px: 12.5 px text, aligned numerals, all ten columns, no
  horizontal scroll (browser-tested).

**Tests and screenshots.**
- New assertions in the existing tests. League table module: 8 passed.
- CP9.6 modules: 177 passed. Ruff clean.
- Screenshots refreshed.

### 14.3 Deployment cleanup timer

- **Linux hosting guide (`docs/operations_hosting.md`):**
  - Install step 4 now enables `diski9-lucy-purge.timer` and verifies it
    (`list-timers`, one manual run, journal).
  - The database-restore freeze now stops it as well.
- **Mac runbook:** states there is no systemd timer on the Mac. In-process cleanup runs
  once per new week, and the manual command is optional.

### 14.4 LiveKit token test in CI

**Why it skips.**
- `test_token_dispatches_the_worker_with_signed_metadata_and_no_tracks` needs
  `livekit-api`.
- That package is only in the optional `lucy-live` extra (`livekit-agents` 1.9.1,
  `livekit-api` 2.0.1). CI installs `server` and `lucy` only, so the token test skips.

**Coverage.**
- *Locally:* it runs against the same pinned `livekit-api` 2.0.1 and passed in the §13
  CI-equivalent run (0 skips). It checks the signed claims: identity, metadata, no
  publishing, data channel only, and agent dispatch.
- *Not offline-verifiable:* acceptance of the token by a real LiveKit server, worker
  dispatch, and text both ways. These are live acceptance steps.
- Adding the extra to CI would pull the LiveKit agent runtime into every run, for one
  test. CI configuration is unchanged.

### 14.5 CI 228 pre-start confirmation
- HEAD is pushed with `[skip ci]`; the tree is clean and in sync with origin.
- **Expected:** 5,443 tests (collected locally), 1 skip (the LiveKit token test above).
- **Includes:** every CP9.6-F correction and the league table.
- **Expected runtime:** about 57–60 min against a 90-minute job limit, leaving about 30
  min of headroom. The job limit was raised from 60 in an earlier phase. There is no
  step-level timeout.
- No paid calls, production access or data refresh. CI uses its own disposable
  PostgreSQL and local Auth.

## 15. Integrated CI 228 and owner acceptance of the offline evidence (11 Dec 2026)

**Run.** Run 48728200253, CI 228, `workflow_dispatch` on `feature/phase-9-lucy` at
`6f538e2`.
- Tree clean and in sync with origin; CI configuration unchanged.
- Includes every CP9.6-F correction and the current league table enhancement.
- Job 06:25:42–07:31:53 UTC (about 66 min); pytest 64 min 55 s against the 90-minute job
  limit.
- No paid calls, production access or data refresh.

**Result: passed.** 5,443 tests: 5,441 passed, 0 failed, 0 errors, 2 skipped.

**Justified skips (accepted by the owner):**
1. `test_cp96f_worker.py::test_token_dispatches_the_worker_with_signed_metadata_and_no_tracks`.
   - `livekit-api` is only in the optional `lucy-live` extra, which CI does not install.
   - It passes locally on the pinned 2.0.1 (§13, §14.4).
   - Real LiveKit connectivity is part of the controlled live acceptance.
2. One `test_cp2b1_fit_v11.py` kernel case. The runner's CPU lacks AVX-512F, so this is a
   hardware-dependent skip, already provided for in the CI configuration.

**Isolation correction (§14.1).**
`test_owner_and_match_isolation_through_the_registry` passed in 0.8 s immediately after
`test_backend_locked_entry`, with no wait.

**Annotations.** No pytest warnings summary. GitHub's Node.js 20 deprecation notice for
`checkout`, `setup-node` and `setup-uv` is not a blocker; action-version upgrades are
deferred to infrastructure maintenance.

**Owner decision (11 Dec 2026).** CI 228 is formally accepted as the CP9.6 integrated
offline acceptance. No further CI run is required at this stage.

**CP9.6 remains open.** It closes only after the controlled live acceptance, which needs,
each separately authorised:
- the evaluation-database backup and the `app_0015` migration;
- a football data copy holding this week's fixtures (API-Football expires 14 Dec 2026;
  renewal and refresh are separate decisions);
- the paid live session (expected US$0.50–0.80; at most US$2.12 reserved; US$3.00 ceiling).

**Still outstanding:**
- **Deployment (Gate 1):** enabling and verifying the Lucy cleanup timer.
- **Live acceptance only:** the LiveKit path end to end.
- **Acknowledged limitations:** the calculated league table (official tie-breakers,
  deductions, group competitions), and unused audio packages in `lucy-live`.


## 16. First live start: failure, reconciliation and CP9.6 live-integration corrections (11 Dec 2026)

**What happened.** The first controlled live session (`start` at 08:08:41 UTC) never became
usable. The record `session-20261211T080841Z.json` and the owner's terminal output are
preserved unchanged as the failure evidence. Reconciliation found US$0.000000 charged and
no open reservation (committed month to date US$9.029403); the owner accepted it. No job
was dispatched and no OpenAI call was made.

**Root causes (reproduced offline).**

| # | Symptom | Cause | Fix |
|---|---|---|---|
| A | Web process logged `Lucy is unavailable: ResearchDisabled`; Dash still answered `/healthz` | The launcher strips every inherited `LUCY_*` variable and never set `LUCY_RESEARCH_ENABLED` | The launcher sets `LUCY_RESEARCH_ENABLED=1` (and the limits profile, explicitly) in the child environment |
| B | 1,880 `error initializing process` lines in 19 s; worker registered but never had a job process | The entrypoint was a closure inside `run()`; macOS `spawn` must pickle it (`Can't get local object 'run.<locals>.entrypoint'`) and livekit-agents 1.9.1 respawns without back-off | Module-level `entrypoint`, per-process handler cache, and `require_spawnable()` refuses a nested or `__main__` entrypoint before any process starts |
| C | The launcher printed the browser URL immediately | It checked nothing before inviting the owner in | READY only after four checks; 60 s window |
| D | Nothing stopped the error loop | No monitoring of worker output | 3-error circuit breaker during start and the whole session; continuous output consumption |

**Pinned livekit-agents 1.9.1 reproduction** (offline, dead LiveKit URL, 15 s): before,
250 initialisation errors and 0 initialised processes; after, 0 errors and 2 `process
initialized`. The health server answers 503 (`not connected to livekit`) until the worker
has registered (source: `worker.py`, `_id == "unregistered"`), so a 200 on `:8081/` means
registration.

**Launcher behaviour now** (`diski9.lucy.live_session`):
- `buildcheck` (new; also run by `start` as a subprocess in the exact child environment,
  with `default_transaction_read_only=on`): builds the web runtime, checks it is
  owner-only, production and research-enabled, builds the worker handler and runs the
  spawn check. No provider call, reservation or database write.
- `start`: refuses while port 8050 or 8081 is busy; prints `READY` only when the web app
  is healthy, `/lucy/ready` (HMAC-protected; 404 without the session token) reports the
  Lucy runtime ready, the worker is registered and a job process initialised.
- Stops both services and their process groups (SIGINT, then SIGTERM, then SIGKILL) on:
  readiness timeout, 3 initialisation errors, unexpected child exit, or Ctrl-C. Ports are
  checked after stopping. Exit 1 on any failure; 0 only for an owner stop after READY.
- Records in this session's own record only (`ready_at`, `stopped_at`, `stop_reason`,
  `failed_start`, `ports_released`); earlier records are never rewritten. Worker output is
  kept beside the record (`session-<time>-worker.log`).
- Shutdown never clears, settles or releases reservations; `reconcile` stays
  authoritative.

**Limits profile.** The launcher keeps `LUCY_LIMITS_PROFILE=dev`, the application default
(one fact-check in flight; conversation lookups counted). It is now set explicitly so the
session does not depend on the default. It does not decide the hosted private owner
configuration (P9-C3M-LIMITS). Limits and all financial ceilings are unchanged.

**Verification (offline; dummy credentials, disposable PostgreSQL, local endpoints).**
- New `tests/test_cp96f_launcher.py` (13): READY only when every check holds; Dash
  healthy but Lucy unavailable; worker not registered; no initialised process; breaker
  during start and during the session; unexpected exit; 200,000 output lines without
  blocking; Ctrl-C on the launcher process stops every child including grandchildren;
  busy ports; key stripping; ceiling unchanged; no URL before READY; readiness endpoint.
- New `tests/backend/test_backend_cp96f_launcher_runtime.py` (3): the build check passes
  in the real child environment without changing any row; refuses without the research
  flag; the runtime is owner-only, production, ceiling 12.03, voice and API-Football keys
  absent.
- `tests/test_cp96f_worker.py` (+3): a real `spawn` context runs the entrypoint; a nested
  entrypoint is refused before any process starts; `run()` checks before `AgentServer()`.
- Targeted regression: 429 passed (25 Lucy, CP9.6, research-service, owner-tools and
  football-tools modules). Ruff clean.
- Mutations, all caught: research flag removed; entrypoint re-nested; spawn check
  disabled; readiness ignores `runtime.enabled`; breaker disabled; only the group leader
  stopped; READY before every check.

**Not changed:** US$20 application ceiling, US$3 session allowance, entitlements, privacy,
voice exclusion, API-Football exclusion, settlement and reconciliation, research and
judgement methodology.

## 17. CI 229 (failed), builder investigation and start-up breaker correction (11 Dec 2026)

**CI 229: failed.** Run 48748346358, `workflow_dispatch` at `2b3a0a1`; job
08:49:46–09:58:11 UTC (pytest 67 min 10 s). 5,462 tests: 5,459 passed, **1 failed**,
2 skipped (the two justified skips accepted at CI 228). Every new CP9.6 launcher, runtime
and worker test passed. Failure:
`tests/test_phase8_cp2a.py::test_browser_builder_with_missing_models`: after nine taps
in the Weekly Challenge builder (mobile viewport) the total read `8/9`, not `9/9`. The
commit changed only Lucy files; the test passed in CI 228 and 5/5 locally at `2b3a0a1`.

**Investigation (owner-directed; no test or product change made).** The selection
callback (`challenge/callbacks.py::reduce`) reads the selections from the `ch-session`
store and writes the new selections back to it (read-modify-write). A browser probe with
only that callback delayed on the server (the rest of the app unchanged):

| Selection callback | Gap between taps | Final total |
|---|---|---|
| 0.4 s | 900 ms (each tap after the previous response) | 9/9 |
| 0.4 s | 300 ms | 1/9, only the last pick kept |
| 0.2 s | the test's own pattern (400 ms) | 9/9 |
| 0.5 s | the test's own pattern (400 ms) | 1/9, only the last pick kept |

Findings:
1. **Genuine application defect.** A selection made while the previous selection's
   response is still pending causes earlier selections to be discarded: the later
   request carries the selections as they were before the earlier pick was applied.
   The interface then shows the reduced total, but nothing tells the user a pick was
   dropped. With a responsive server and normal tapping it does not occur. On a slow
   runner (and potentially on a slow network) it does, which explains CI 229's `8/9`.
2. **The test's wait is effectively a fixed 400 ms pause.** Playwright's
   `waitForLoadState('networkidle')` returns at once once the page has reached that
   state, so it does not wait for the callback. The test's assertion is correct; it
   detected the defect.

Per the owner's instruction, the test was not changed (a wait would conceal the defect)
and no production correction was made; the decision is the owner's. The probe script is
kept outside the repository.

**Start-up breaker correction (authorised).** Before, the three-error threshold also
applied during start-up. Now: before `READY`, the first worker initialisation error
fails the start at once (`startup_init_error`) and `READY` is never declared; after
`READY`, the session stops at the third error (`circuit_breaker`). Tests: a single error
with every other readiness condition met fails promptly without `READY`; one or two
errors after `READY` do not stop the session; the third does. Both thresholds
mutation-checked. Launcher, worker and live-session tests: 39 passed; Ruff clean.

**Replacement CI: not run.** It was conditional on the builder investigation supporting
a test-only correction; it found an application defect instead.

## 18. Weekly Challenge builder correction: sequential action queue (11 Dec 2026)

**Approved:** owner, with refinements (recovery categories, review and submission
safeguards, capture ordering, reload warning). Design and implementation record:
`builder_rapid_selection_design.md` §10. No migration, dependency or service was added,
and no competition, scoring or selection rule changed.

**Before and after (selection callback slowed on the server):**

| Scenario | Before | After |
|---|---|---|
| 9 taps, 300 ms apart, 400 ms responses | 1/9 | 9/9 |
| Existing 400 ms pattern, 500 ms responses | 1/9 | 9/9 |
| 9 taps, 100 ms apart, 800 ms responses | 1/9 | 9/9 |
| Add/remove/double taps | Wrong selection | Follows the tap sequence |
| New taps while earlier ones are acknowledged | 2 of 6 kept | 6 of 6 |

**Verification:**
- `tests/test_builder_rapid_selection.py` (12 browser tests, slowed server, with failure
  injection) covers:
  - rapid selections in the three timings above;
  - add/remove/double taps;
  - removals from the tracker;
  - full-bucket refusal with its message;
  - Review waiting when the portfolio changed in the same request;
  - failure before processing (explained after the delay; "Try again" recovers);
  - recovery by the next tap;
  - a lost response after processing, which never reverses a selection;
  - new taps during acknowledgement;
  - normal speed with no status line.
- `tests/test_builder_action_queue.py` (12, two of them run the capture script in Node)
  covers:
  - ordering and the `applied` mark;
  - idempotent replay;
  - mode and round context;
  - refusals reported;
  - one failing operation isolated and not retried;
  - Match Lab refusal in "latest data";
  - the review and submission guard;
  - a merged or double tap recorded as two operations, in order;
  - no sequence reuse after a reload.
- `tests/backend/test_backend_builder_action_queue.py` (4, PostgreSQL, signed-in
  draft):
  - a rapid sequence is saved exactly;
  - a lost response is reconciled with no false conflict and nothing doubled;
  - a partial batch is reconciled;
  - another device's change is still a conflict.
- **The existing test** (`test_browser_builder_with_missing_models`) now waits for the
  status line to clear after the final tap. Its tap timing and 9/9 assertion are
  unchanged.
- `test_stale_selection_controls_are_refused_in_latest_mode` now drives the queue (same
  safeguard).
- **Regression:**
  - app-level modules: 1,569 passed, plus the one updated test;
  - backend modules touching the app, drafts and persistence: 748 passed, 2
    environment skips;
  - Ruff clean.
- **Mutations, all caught:**
  - gate removed (browser test, 11 s);
  - only the last operation applied;
  - click counting dropped;
  - replay not idempotent;
  - review guard disabled;
  - context check disabled.
- **Screens:**
  - mobile and desktop status line checked;
  - on mobile it sits above the fixed mini tracker;
  - no horizontal overflow.

## 19. CI 230 (lint-stage failure), lint correction and integrated CI 231 (11 Dec 2026)

- **CI 230** (run 48780887454, commit `ac17b46`) failed at the **Lint** step after about
  35 s. **No application tests were executed.** The cause was five E501 (line length)
  findings in the CI 229 evidence script
  `docs/architecture/phase9_cp96/evidence/builder_rapid_tap_probe.py`. Pre-CI linting had
  been run only over `src` and `tests`, while CI lints the whole repository.
- **Correction** (owner-approved, commit `677d449`): two file-level header lines in that
  evidence script only, `# ruff: noqa: E501` and `# fmt: off`. The second line is needed
  because CI's `ruff format --check .` also flagged the file; it keeps the script
  verbatim rather than reformatting the evidence. The script body is byte-identical to
  `ac17b46`. No product code or tests changed. Repo-wide `ruff check .` passed and
  `ruff format --check .` reported 897 files already formatted.
- **Procedural improvement:** pre-CI lint and formatting verification must cover the
  entire repository, exactly as CI does (`ruff check .` and `ruff format --check .` from
  the repository root), never only `src` and `tests`.
- **CI 231** (run 48783422544, commit `677d449c483622a2c1e4d9e840bf91109e560a5f`):
  **success**. Lint and formatting passed; test suite **5,492 passed, 2 skipped**,
  0 failed, in 1:08:48.
  - Expected: CI 229 collected 5,462 (5,459 passed, 1 failed, 2 skipped); 32 tests were
    added since (4 launcher start-up breaker, 12 builder browser, 12 builder unit,
    4 signed-in PostgreSQL builder), giving 5,494 = 5,492 + 2 skipped. Actual matches.
  - Skips are the same two as before: SkylakeX kernel case (runner has no AVX-512F) and
    the LiveKit token test (`livekit-api` not installed in CI).
  - `test_browser_builder_with_missing_models` (the CI 229 failure) passed, as did all
    12 browser, 12 unit and 4 backend builder tests, the 17 launcher, 3 launcher-runtime
    and worker tests.

## 20. Owner acceptance of the corrective implementation (11 Dec 2026)

**Scope of this acceptance.** The owner formally accepted:

- integrated CI 231 (run 48783422544): 5,492 passed, 0 failed, 2 justified skips;
  5,494 collected, exactly as expected;
- the CP9.6 Lucy live-integration corrections (§16);
- the start-up circuit-breaker refinement (§17);
- the Weekly Challenge rapid-selection correction (§18);
- the targeted regression and mutation verification;
- the documented residual limitations: the queue is held in the open page only
  (protected by the pending-change leave-page warning), and visual updates are slower
  when the server is slow;
- the two file-specific header lines in the evidence script (§19), as a minor
  deviation from the original one-line authorisation.

No further implementation or CI run is required for these corrections.

**Approved baseline.** Mac preparation and live acceptance are pinned to the exact
CI-tested commit `677d449c483622a2c1e4d9e840bf91109e560a5f`. The later
documentation-only commits (from `20403367290907398e88c3440cbcab23fb72fac9`) stay on the
remote branch and change no code; the Mac is deliberately not synchronised to them.

**What this is not.** This is **not** formal CP9.6 closure. Closure remains pending a
successful live acceptance session and financial reconciliation. The paid live session
has not been started. The D3 odds refresh (at most six requests) will be authorised
separately immediately before live acceptance.

**Authorised next.** Offline Mac preparation only, against the approved commit:
synchronisation, frozen install and verification, read-only database and financial
checks, launcher preflight, offline build check and helper-script check. The `app_0015`
evaluation database, the isolated football store and the failed-session record
`session-20261211T080841Z.json` are preserved; no migration, backup or full football
refresh is required.

**History retained.** CI 229 (genuine builder defect, §17), CI 230 (lint-stage failure,
no tests run, §19) and CI 231 (success, §19) remain recorded, together with the defect
reproduction evidence (`evidence/builder_rapid_tap_probe.py`, design document) and the
before-and-after results (§18).

## 21. Second live attempt (11 Dec 2026) and Stage 1 corrective work

### 21.1 Second live attempt: evidence

The Mac ran the approved CI 231 commit `677d449c483622a2c1e4d9e840bf91109e560a5f`.
Preflight, the offline build check, worker initialisation, LiveKit registration and the
launcher's READY state (about nine seconds after start) all succeeded. The owner signed in,
the Lucy workspace rendered and both live scripts loaded. Selecting a match showed the
existing research and the Match Reference figures.

All three attempts to send Lucy a message failed (typed and suggested questions). The
browser showed `Unexpected token '<', "<!doctype "... is not valid JSON`. The Terminal log
recorded `POST /lucy/session` returning HTTP 500 with `TypeError: Object of type UUID is
not JSON serializable` at `lucy/web.py` (`signed_metadata`, called from line 127).

The session was stopped; no matching processes remained. Application reconciliation:
`RECONCILED`, with 0 lookups reserved or settled, 0 research settlements, 0 overruns,
US$0.000000 charged, no research runs, 0 conversation turns, session cap US$3.00 (owner
accepted). **Outstanding:** independent post-session verification of the OpenAI dashboard.

### 21.2 Root cause and why CI 231 missed it

A signed-in account's id is a `UUID` (`backend/auth/permissions.py`). The session store
passed it through and `signed_metadata` placed it in JSON. The worker side already
canonicalises identities (`TrustedOwner`). Every test used the demonstration owner, whose
id is text, and the endpoint test ran only on the local transport; the real LiveKit
token test passed text and is skipped in CI (the optional package is not installed).
Reproduced offline at the CI 231 code with the locked `livekit-api` 2.0.1: both
`signed_metadata` and `livekit_token` raised the same `TypeError`.

### 21.3 Stage 1 (owner-authorised; implemented offline at `49df959`)

- **Identity boundary:** `web.owner_identity` converts the account id to its canonical
  text through `TrustedOwner` (strict; anything else raises), applied to the signed
  handoff and the LiveKit participant identity. `verify_metadata` also rejects malformed or
  non-canonical payloads. No general JSON fallback.
- **Structured errors:** any failure preparing the session answers JSON (500, "Nothing was
  sent and nothing was charged"), logging the failing step without tokens, secrets or
  message text.
- **Browser recovery:** `lucy_live.js` reads the session answer only when it is JSON and
  maps every failure to a plain message with a stage. Session, connection and join
  failures give the typed message back; send and reply failures say the message may have
  reached Lucy, never imply there was no charge, and never retry. Replies carry a request
  id echoed by the worker, so a late reply is never taken for a newer message's answer.
- **Match-context binding:** every accepted change of match starts a new generation
  (`ctx_gen`), so A -> B -> A is not the old A; requests are ordered (`ctx_seq`) and an
  older one changes nothing; the screen is always drawn for the current generation.
  Chat turns, suggestion chips, research start/stop, revision decisions, agreement and
  reassessment carry the (match, generation) they were drawn for and are refused before
  any reservation when it is no longer current. Actions wait while a match loads. The
  confirmation names the match. A reply about another match is reported as such, never
  shown as an answer about the current one.
- **Saved research:** labelled "Saved research · Completed <time> SAST" with "Viewing
  saved research does not use your AI allowance." Verified: selecting or viewing a match
  cannot start a paid investigation (only the confirmed Start control can).
- **Odds time (shared with Match Lab, owner decision D2):** the header now shows the
  consensus's latest observation (the time the card calls "seen by Diski 9"), not the
  data-snapshot load time. Provider update time stays separate; freshness rules are
  unchanged.
- **Styling (owner-approved final):** gold match selector (border, faint warm tint,
  chevron; hover, focus and open states) and gold "Model estimate available" badge from the
  existing Lucy tokens. Team cards, Open in Match Lab and Power & Tempo unchanged.
- **Access points:** the Lucy tab, Ask Lucy in Match Lab and the floating assistant share
  one server-side session per owner, one conversation per match and one service, so every
  correction above applies to all three without entry-point-specific code.

No migration, dependency or provider call. Pushed with owner authorisation; CI results in §22.

## 22. Stage 1 integrated CI and offline acceptance (12 Dec 2026)

### 22.1 CI 232 (failed: one test assertion)

Run 48895749591 at `49df9597bbc578ecddf5783dd5e65bcb35bf02c6` (dispatched): 5,509
collected, 5,506 passed, **1 failed**, 2 skipped, 0 errors; lint, formatting and the
migration check passed; 61 min 34 s. The push also started CI 233, which the workflow's
concurrency rule cancelled within 2 s before any step ran (the commit had no `[skip ci]`).

The failure: `test_cp96s1_context.py::test_browser_switching_is_ordered_and_stale_actions_do_nothing`,
the loading-guard assertion. It read the page's loading flag once, immediately after
picking the fast-loading match, and saw `0`. The harder assertions in the same test
(A -> B -> A ends on A; the last of two quick picks wins) passed. **Probable cause: a
timing race in the test** (the read landed outside the short loading window). The failure
was not reproduced locally, so this remains a probable, not proven, diagnosis.

### 22.2 Test-only correction (`efa8d26`, owner-authorised)

The loading-guard check now uses the deliberately slow match and waits for the loading
state itself (no added sleeps or longer timeouts): it verifies the message box and
suggestion chips are blocked while loading, that a chip pressed programmatically while
loading sends nothing, and that both controls are available again once loading ends. It
then returns to the other match so the stale-chip and stale-research checks run as before.
Ordering, stale-action and no-reservation assertions are unchanged. No production change.

Local verification: the corrected test passed 6 consecutive runs; both Stage 1 test files
14 passed, 1 skipped (real LiveKit package not installed locally); repository-wide
`ruff check .` and `ruff format --check .` passed. Guard-removal checks, each restored
afterwards, were all caught: not setting the loading flag; removing the style rule that
blocks the controls; removing the stop on sending while loading.

### 22.3 CI 234 (passed) and owner acceptance

Run 48914333448 at `efa8d26cdf19172ac74408106ec3de2d6ceb049e` (push-triggered; the only
run): **5,509 collected, 5,507 passed, 0 failed, 2 skipped, 0 errors**; lint, formatting
and the migration check passed; 67 min 40 s (suite 66 min 24 s). The runner supports
AVX-512F, so the SkylakeX kernel test ran and passed. Skips, both justified: the LiveKit
token test (`test_cp96f_worker.py:162`) and the real-LiveKit identity test
(`test_cp96s1_session_boundary.py:260`), because `livekit-api` is not installed in CI.

**Owner acceptance (12 Dec 2026):** the Stage 1 offline implementation and CI 234 are
formally accepted at `efa8d26`. This is **not** final Stage 1 or CP9.6 acceptance.

**Outstanding before final acceptance:**

- A genuine authenticated live conversation is still unproven.
- Both LiveKit tests skipped in CI must be run on the owner's Mac.
- The residual out-of-order match-loading presentation issue is allocated to Stage 2.
- OpenAI dashboard verification is outstanding.
- LiveKit region verification is outstanding.

**Live verification scope (requires separate explicit authorisation):** at most four
turns; a typed conversation and a suggestion-chip interaction; Match Lab and
floating-assistant access with conversation continuity; the same conversation shown in
the Lucy workspace; clean shutdown and financial reconciliation. No fresh research or
reassessment. US$3 session cap, US$20 application monthly ceiling and US$25 provider
spend limit unchanged. Any API-Football refresh needs separate authorisation.

### 22.4 Recorded for later stages (not authorised; no scope change now)

- **Stage 2:** the "No model estimate (words only)" badge becomes muted neutral grey
  (text and outline), same wording and logic; "Model estimate available" stays gold. No
  other colour changes.
- **Stage 2:** when the loading indicator is implemented, an older match-loading response
  must never leave outdated match information on screen; the server-side generation and
  ordering safeguards stay, without new infrastructure.
- **Before Stage 3:** establish whether existing authoritative records can provide
  atomic, single-use conversational confirmations for both paid and non-paid
  consequential actions (for example formal agreement and revision approval), without
  assuming paid reservation records suffice. Any migration needs owner approval first.

## 23. Third live verification (12 Dec 2026) and formal Stage 1 acceptance

### 23.1 Owner decision

The owner formally accepted **CP9.6 Stage 1** for its core connectivity, integration,
responsiveness, conversation continuity and financial safeguard objectives, subject to the
findings carried forward into Stage 2 (§24), and authorised Stage 2 directly (no
intermediate corrective checkpoint). Stage 3 remains separately authorised.

### 23.2 Evidence

- **Repository and offline:** `feature/phase-9-lucy`; CI-tested commit
  `efa8d26cdf19172ac74408106ec3de2d6ceb049e`; CI 234 5,507 passed, 2 skipped, 0 failures
  or errors. Both LiveKit boundary tests skipped in CI were run on the owner's Mac: targeted
  verification **30 passed, 0 skipped**. Frozen dependencies and browser prerequisites
  verified; database at `app_0015`; all 13 final preflight checks passed; guarded runtime
  build check passed (web runtime and worker handler constructed; worker entrypoint
  spawn-safe).
- **Football data (separately authorised):** targeted odds refresh immediately before the
  session: 4 of at most 6 API-Football requests, 0 warnings, consistent pagination; both
  original football databases checksum-identical; only the isolated Lucy store refreshed,
  and read-only verification left it unchanged. Readiness: 81 upcoming fixtures in 7 days;
  18 State A (10 EPL, 8 PSL); 63 unavailable; Power & Tempo 18 of 18; 0 stale screener
  payloads; 10 priced EPL fixtures, 30 eligible markets, 70 of 70 eligible outcomes with
  both probabilities; odds observation age about 46 s; 8 PSL fixtures unpriced. No other
  football collection or model recalculation.
- **Live start:** about 03:12:37 UTC, READY about 6 s later; web app, worker registration,
  worker processes, health and readiness (HTTP 200) and owner sign-in all succeeded; no
  recurrence of the spawn or UUID serialisation failures. Session record
  `~/Diski9-Phase9-eval/lucy-live/session-20261212T031237Z.json`.
- **Visual checks (Manchester City v Chelsea, fixture 1557515):** correct match context;
  fast match load; gold selector and gold "Model estimate available" badge; neutral team
  cards; teal Open in Match Lab; saved research identified (completed Thu 10 Dec 02:35
  SAST) and viewing it started no research; correct odds observation times, allowance and
  existing research and Power & Tempo information. Estimated goals shown: Diski 9 model
  1.83 / 1.14 (2.97), market-implied 2.17 / 1.20 (3.37), Lucy's saved research 1.78 / 1.14
  (2.92); the original -0.05 City adjustment unchanged after the odds refresh.
- **Conversation (three exchanges):** (1) workspace greeting, a warm and independently
  minded reply; (2) workspace Power & Tempo question: City stronger on Power, Chelsea
  higher on Tempo, combined Tempo influence about +6.0% correctly stated, **but Chelsea's
  Tempo rank given as 1st (Match Reference: 2nd of 20)** and Power described imprecisely
  as a "stronger scoring record" (Stage 2 G/H); (3) Match Lab, Investigate, Ask Lucy: the
  existing conversation shown in the floating assistant; recent-form answer consistent
  with the visible results, **without the Diski Form Score** (Stage 2 I). Returning to the
  workspace showed all three exchanges in order: bidirectional continuity confirmed.
- **Shutdown and reconciliation:** Ctrl+C; the process check returned nothing.
  `RECONCILED`: 3 lookups reserved and 3 settled, no unsettled lookups, 0 research
  settlements, 0 overruns, **US$0.042397 charged** against the US$3.00 session cap, no
  research runs, 6 conversation turns. OpenAI project spend US$6.78 -> US$6.81; application
  month-to-date commitment US$9.03 -> US$9.07; provider spend limit US$25.00 unchanged.
  The provider figure is consistent with the application's conservative accounting,
  allowing for dashboard rounding and reporting delay.

**Conversation turn units (owner question).** `conversation_turns: 6` counts stored
messages in `match_research.conversation_turns`: one row per message, so **3 owner
messages and 3 Lucy replies**, not six billed exchanges. Billing and the daily limits count
**lookups** (one reservation and one settlement per Lucy reply: 3 here, all settled). The
thread display keeps up to 80 messages (`MAX_TURNS_PER_THREAD`) and the model's history
window up to 12 messages (`HISTORY_TURNS`, six exchanges); both are message counts by
design. The units are as intended.

### 23.3 Limitations of the live verification (not passed live)

- The suggestion chips disappeared after the first exchange (accepted); the second question
  was typed, so **the chip click path was not exercised live** (offline regression in
  Stage 2; a live chip interaction is retained for the later integrated acceptance).
- Persistence across a full application restart was **not tested**.
- No fresh research, paid fact-check, collaborative reassessment, revision or agreement was
  initiated.
- Individual recent scorelines and home/away details were **not independently verified**.
- The fourth authorised exchange was deliberately left unused.

### 23.4 LiveKit regional routing (clarification; no change authorised)

The worker registration log reported `"region": "Brazil"`. The LiveKit project is
configured with **Frankfurt/EU project data residency** and **inference region restriction**
enabled. Checked against LiveKit's documentation (no provider call):

- **Project data region** determines where LiveKit Cloud stores and processes project data
  (session analytics and agent observability: transcripts, recordings, traces, logs). It
  does **not** restrict realtime routing: "LiveKit Cloud routes media over the shortest
  available path and doesn't retain it, so media can transit servers outside the EU
  without being stored there" (deploy/admin/regions/data-residency).
- **Realtime routing** goes to the closest available server by default; the default
  `<subdomain>.livekit.cloud` address resolves to the cluster closest to the connecting
  client (deploy/admin/regions/endpoints).
- **Region pinning** (protocol-based, for realtime SDKs) restricts network traffic to a
  region, is separate from the data region, is available on the **Scale plan or higher**
  and must be enabled by LiveKit; it covers signalling and media transport, not inference
  or agent compute (deploy/admin/regions/region-pinning).
- **Inference region restriction** applies only to models routed through **LiveKit
  Inference**; provider plugins send requests directly to the provider
  (agents/models/inference). Lucy does not use LiveKit Inference: the locally hosted worker
  calls OpenAI directly, so that setting does not govern Lucy's model traffic.
- The meaning of the **"region" in a self-hosted worker's registration** is not described
  in the documentation reviewed; it is not asserted here to be nearest-edge detection.

**Recorded accurately:** the observed worker registration region was Brazil; the exact
realtime room and message transport path was not independently verified; the Frankfurt
data setting does not establish EU-only transport; Lucy's local worker and its direct
OpenAI calls are separate from LiveKit-managed inference. **No claim is made that all Lucy
traffic or processing is restricted to the EU.** The no-recording, no-egress,
observability and provider privacy safeguards still apply. The owner accepted the observed
routing for this private development test; regional requirements are to be revisited
before hosted deployment and external beta. No subscription upgrade, configuration change
or regional infrastructure work is authorised in Stage 2.

### 23.5 Odds freshness readiness discrepancy (Stage 2 finding K, established offline)

Before the refresh, the readiness assessment reported 0 fixtures observed within 6 h but
5 priced fixtures (35 outcomes) with observations about 11 h 36 min old in the production
freshness diagnostic. The code holds **two intentional freshness rules**:

- **Match Lab, Lucy and research display consensus** (`odds/consensus.py`
  `ConsensusRules.max_quote_age`): quotes seen within **24 hours** (provider updates within
  24 hours);
- **Weekly Challenge competitive price editions** (`backend/services/editions.py`
  `OBSERVATION_MAX_AGE`, decision P8-R2): genuine observation within **6 hours** and provider
  update within 24 hours.

An 11 h 36 min observation is fresh under the first rule and not under the second, so the
two readiness lines measured different populations with different definitions. **No
production enforcement defect was found**; production eligibility for each use follows its
own rule. Correction: reporting clarity only. Readiness output should label each figure
with the rule it applies ("display, 24 h" and "competitive editions, 6 h"). A regression
test pins both rules (`test_odds_freshness_rules_are_distinct_by_design`). No rule was
relaxed and no API-Football request was made.

## 24. Stage 2: usability, analytical accuracy and presentation (offline, 12 Dec 2026)

Authorised by the owner with Stage 1 acceptance. Offline only: no provider, LiveKit or
API-Football calls, no migration, no Goal Model or Power & Tempo methodology change. One
shared session, conversation, service and client remain across the Lucy tab, the floating
assistant and Ask Lucy.

### 24.1 Root causes established

- **G, Tempo ranking.** The ratings tool calculates correctly and uses the same snapshot,
  payload cutoff, competition population and ranking convention as the Match Lab card
  (both call `ratings.league_ratings` at the cached payload's cutoff; verified equal by
  test). The defect was in **what Lucy received**: the registry called
  `conversation_view(...)` without a `focus`, so the league section's `focus_teams` was
  **empty**. The current score, rank and descriptors of the two teams were omitted. What
  remained was the history: each team's position after each of its last five matches
  (earlier cutoffs), plus the matchup. Lucy had no current rank to quote, and her "1st" was
  either an earlier history position or an invention. The live tool output is not logged
  (privacy), so which of the two cannot be proven. A contradicting source in the research
  findings was checked: they carry no ratings.
- **H, "stronger scoring record".** The shared discussion guidance (version 2) itself
  defined Power as "how strong a team's scoring record is".
- **I, no Diski Form Score.** Lucy had no tool exposing it: `fixture_facts` gives only a
  W/D/L string. The Form Score exists in the cached Engine payload that the Match Lab
  reads.
- **C, This Week's Matches empty.** By design, the card listed only matches **other than
  the current one**, so with one match discussed it stayed empty. It was redrawn only on a
  change of match, never after a reply, and it never included researched matches.
- **K, freshness.** Two intentional rules (24 h display, 6 h competitive editions); no
  enforcement defect (§23.5).
- **D, residual out-of-order presentation.** A match-loading response delivered late by
  the network could still be applied after a newer one. The server-side generation guard
  kept actions safe, but the screen could show the older match. During verification Dash
  was also found to coalesce the binding updates, so a client check that relies on seeing
  every update is insufficient.

### 24.2 Changes against each requirement

- **A, research presentation.** The standalone Impact card is removed; the numbers live
  once, in the Match Reference's "Lucy's research" column. Summary and What changed
  combine into one **Lucy's recommendation** card with one row per material adjustment:
  team, category, direction and amount (for example "-0.15 estimated goals for
  Brookvale"), a concise football reason (the research's own first sentence, shown
  shortened, never rewritten) and "Supporting evidence (n)" behind an expander with the
  full rationale, mechanism and sources. Sealed research, recovery disclosures, provenance
  and revision history are untouched.
- **B, indicators.** An ordinary question shows **"Thinking…"** with the animated orb. A
  change of match shows **"Loading match… stored information only, no AI charge"** beside
  the match name (workspace and floating assistant). A confirmed investigation shows
  **"Analysing match…"**, states that it is the paid research the owner confirmed, gives
  honest elapsed time and shows an indeterminate bar, with no percentage and no "areas
  checked".
- **C, This Week's Matches.** `LucyService.week_matches()` lists every match with
  conversation this research week (Monday 00:00 SAST) or research completed this week,
  once each, latest first. The current match is marked "Current"; each row is tagged
  "Researched" and/or "Conversation"; other rows reopen their own conversation. The card is
  redrawn after every reply (both the local and the live path) as well as on a change of
  match. Researched matches come from a new light read,
  `researched_fixtures(user, assistant, since)` (PostgreSQL and in-memory; no records
  loaded, no migration). Reading the list costs nothing. Retention is unchanged:
  conversation turns only.
- **D, stale presentation.** Each draw carries the request it answers (`q`). When the
  shown draw answers an older request than the tab's newest, actions stay blocked. If no
  newer draw replaces it within 0.7 s, the browser presses a hidden redraw control. The
  server redraws only once it has applied that newest change; otherwise the newest draws
  itself. Late replies keep their match, and the Stage 1 generation and request-id
  safeguards are unchanged.
- **E, styling.** The "No model estimate (words only)" badge is muted grey (text and
  outline); "Model estimate available" stays gold. No other colour changes.
- **F, safe Markdown.** `app/lucy_markdown.py` renders bold, italics, paragraphs and simple
  bulleted or numbered lists as Dash components, in both views (one shared bubble).
  Headings, links, images, code, tables and raw HTML stay literal text; nothing executes,
  loads or navigates. The owner's own messages are unchanged. Lucy's instructions allow
  light emphasis and lists, and forbid tables, headings, links and code.
- **G, ratings grounding.** The registry passes the match's two teams as the focus, so
  Lucy gets their current score, rank and descriptors: the figures the Match Lab shows.
  The tests check equality with the Match Lab card. Guidance version 3 says current values
  come from `focus_teams`, history positions are never current, and a missing value is
  acknowledged rather than estimated.
- **H, terminology.** Guidance version 3 uses the Match Lab's approved definitions:
  - Power: underlying scoring strength, not goals scored, league position or win chance;
  - Tempo: the scoring environment, not playing speed, and not necessarily more goals for
    that team itself;
  - league-relative and cutoff-specific;
  - already in the estimated goals, so never a reason to adjust them again.

  The C3-M version 2 text is kept verbatim as `DISCUSSION_GUIDANCE_V2` for its probe
  record.
- **I, Diski Form Score.** A read-only `recent_form` tool, pinned to the match in context,
  quotes the cached payload the Match Lab reads: each team's Form Score ("2.10 out of 5"),
  recent league results, the league average and the form difference. It calculates
  nothing, and its notes say form is context, not Power, and not an extra adjustment.
  Lucy's instructions keep results and momentum, Form Score, Power and what the model
  already includes apart.
- **J, chips.** The existing click path is covered in the browser: the chip sends its
  text, "Thinking…" shows, then the chips go. A live chip interaction stays in the later
  integrated acceptance.
- **K.** Reporting clarified (§23.5) with a regression test pinning both rules.

### 24.3 Verification (offline)

- New `tests/test_cp96s2.py` (9 tests: G, H, I, C x2, F, B, K, plus a browser journey
  covering the chip path, This Week's Matches before and after a reply, reopening a
  conversation, Markdown in the workspace and in the Match Lab floating assistant, a
  `<script>` reply left inert, and an older match-loading response held back by the
  network for 2.5 s that does not stand).
- New backend test `test_researched_fixtures_lists_completed_research_since` (memory and
  PostgreSQL; run against a local PostgreSQL 16 test database). Backend research and
  conversation suites: 57 passed.
- Mutation checks, all caught:
  - no focus;
  - guidance version 2;
  - form tool unregistered;
  - researched matches ignored;
  - plain-text replies;
  - no redraw on a late draw;
  - "checking the data" wording.
- Updated assertions for the approved wording in the CP9.6-D/E/F suites and the C3-M
  guidance test.
- Regression selection (app, C3, CP9.6 including Stage 1, football tools, Match Lab,
  research evaluation, builder, match research, research service): **956 passed, 1
  skipped** (real-LiveKit test; `livekit-api` not installed locally).
- `ruff check .` and `ruff format --check .` pass.
- Desktop (1280) and mobile (390) screenshots: no horizontal overflow, no page errors.

### 24.4 Limitations and open items

- Not yet live-verified: Lucy's use of the new current ratings and the Form Score tool,
  the Markdown in real replies, and the live chip path.
- A late, older draw can be visible, dimmed and blocked, for up to about 0.7 s before the
  redraw replaces it.
- The words-only badge is not in the screenshots (the demonstration data has no words-only
  match); the change is the CSS rule only.
- The "Discuss with Lucy" form remains until Stage 3.
- The owner's readiness script lives outside the repository; its labels need the two rules
  named (§23.5).
- No integrated CI has been run for Stage 2; it waits for the owner's review.

### 24.5 Owner clarifications before integrated CI (12 Dec 2026)

The owner provisionally accepted the Stage 2 offline implementation and authorised one
integrated CI run, subject to these clarifications.

- **Diski Form Score and qualitative judgement.** The form tool note and Lucy's
  conversation rules now say three things:
  - the Form Score is descriptive and never an automatic extra adjustment;
  - results the model already reflects must not be counted twice;
  - genuinely new, material evidence (for example the football reason behind a run of
    results) can still support a Match Context adjustment under the existing research and
    judgement rules.

  The previous note ("not an additional reason to adjust the estimated goals") could have
  read as a blanket ban. The form guidance applies to conversation turns only. The research
  and judgement methodology, the Match Context category with its `form_trend` mechanism,
  and the adjustment rules are unchanged.
- **Residual stale presentation (accepted as a minor limitation).**
  - An older draw that arrives late can be visible, dimmed, for up to about 0.7 s.
  - The latest accepted match is then redrawn automatically. The browser test holds back
    an older response for 2.5 s and confirms the final visible match is the latest.
  - While a draw answers an older request, the composer, chips, research and findings
    actions are blocked, and the send path does nothing.
  - Every chat turn and research action carries its (match, generation). The server refuses
    a non-current one before any reservation (Stage 1 tests: stale turn, stale chip, stale
    research start), so no paid operation can start against the wrong match.
  - No older draw remains as the final context.
- **This Week's Matches.**
  - Research qualifies by the run's **completion time** (`completed_at` on or after Monday
    00:00 SAST); viewing saved research changes nothing.
  - A conversation qualifies when its latest message is in the current week. A new
    conversation about a match researched in an earlier week qualifies it independently.
  - Two corrections were made here:
    - the current match is now listed **only when it qualifies**; it was previously always
      listed;
    - conversation activity is now checked against the week start, which matters for
      sessions without the weekly store.
  - Research-only, conversation-only and both appear once each.
  - The Monday boundary and conversation-only retention are unchanged, and reading the
    list costs nothing.
  - Covered by `test_this_weeks_matches_lists_discussed_and_researched_once`,
    `test_a_conversation_from_an_earlier_week_does_not_qualify`,
    `test_research_from_a_previous_week_is_not_this_weeks` and the browser journey.
- **Odds freshness.** The 24 h display rule and the 6 h competitive-edition rule are both
  preserved. The local readiness scripts are to be relabelled when next used.

Expected integrated collection: **5,521**, which is CI 234's 5,509 plus 10 Stage 2 tests
plus 2 backend repository variants (collected locally at both commits: 5,509 and 5,521).

### 24.6 Integrated CI 235 and owner acceptance of the offline verification (12 Dec 2026)

- **Commit tested:** `7f1b1544b63b4074983905dd971dd40979e620ed` (the Stage 2 implementation
  `ab590fe` plus the §24.5 corrections). CI 235, run 48931017217, started by the push alone.
- **Results:** 5,521 collected (exactly as expected); **5,519 passed, 0 failed, 0 errors,
  2 skipped**. Both skips are the expected LiveKit boundary tests that need the optional
  `livekit-api` package, which CI does not install (`tests/test_cp96f_worker.py:162`,
  `tests/test_cp96s1_session_boundary.py:260`). The AVX-512F reconciliation case ran and
  passed on that runner. Lint, formatting and the empty-database migration check
  (upgrade, downgrade to base, upgrade) passed. Test suite 1 h 00 min.
- **Owner decision:** the CP9.6 Stage 2 **integrated offline verification is formally
  accepted** on `7f1b154`. This is **not** final Stage 2 acceptance: that waits for the
  separately authorised live verification (§24.7) and the owner's Mac checks, including the
  two LiveKit tests CI skips.

**Local diagnostic scripts (owner's Mac, outside the repository).** The readiness and
freshness scripts used before the Stage 1 session were relabelled so each odds figure names
the rule it applies. Reviewing them found that the earlier freshness script's heading said
"production rules: 6 h observation, 24 h provider update", while the priced-fixture count
beneath it came from `build_live_snapshot`, which applies the **24 h** strict consensus (the
Match Lab / Lucy rule). The 6 h competitive-edition rule is applied later, by
`backend/services/editions.py`. This mislabelling is what made the 11 h 36 min observation
in §23.5 look inconsistent. The corrected scripts report:

- the Match Lab / Lucy rule (observed within 24 h, provider update within 24 h): priced
  fixtures and eligible outcomes;
- the Weekly Challenge rule (observed within 6 h, provider update within 24 h): outcomes
  that `editions.offer_problem` would accept, with the reasons for any refusal.

Both read production's own constants (`ConsensusRules().max_quote_age`,
`OBSERVATION_MAX_AGE`, `PROVIDER_MAX_AGE`), so the labels cannot drift from the rules. Tested
offline against a stored football database at a time when the two rules disagree:
- Match Lab / Lucy: 10 fixtures and 70 outcomes;
- Weekly Challenge: 0 outcomes, all `stale_observation`;
- the store was unchanged.

**No production freshness rule was changed.**

### 24.7 Stage 2 live verification plan (prepared; not authorised)

The runbook (sent to the owner, not in the repository) reuses the Stage 1 infrastructure:
- the evaluation database `diski9_phase9` at `app_0015`;
- the isolated football store `~/Diski9-Phase9-eval/lucy-live/football.sqlite`;
- the launcher, preflight and build check.

It adds no new collection or migration.

- **Timing.** Manchester City v Chelsea (1557515) kicks off **12 Dec 17:30 UTC (19:30
  SAST)**. After kick-off it no longer resolves as a match in context, so the analytical
  checks on it must finish before then. Its conversation and research stay in This Week's
  Matches until **Monday 14 Dec 00:00 SAST**. The Stage 1 odds refresh (about 03:12 UTC on
  12 Dec) stays within the 24 h Match Lab / Lucy rule until about 03:00 UTC on 13 Dec, so
  no API-Football request is needed for a session on 12 Dec.
- **Journey: at most three paid exchanges; a fourth is held in reserve.**
  1. A suggestion chip on a supported match with no conversation this week.
  2. A Diski Form Score question in the Match Lab assistant on City v Chelsea.
  3. A Power & Tempo ranking question in the workspace on City v Chelsea.

  Saved research is used to check the revised research presentation; no new research is
  started.
- **One allowance across the restart.** The launcher sets the ceiling to month-to-date
  committed spend plus US$3, so a plain second `start` would grant a second US$3. The
  restart uses a wrapper that pins the restarted app's ceiling to the amount already
  committed, and never above the first session's recorded ceiling. With no headroom, the
  existing reservation check refuses any paid turn before a provider call, so persistence
  is verified with no paid conversation. A final read-only reconciliation across both runs
  requires:
  - US$0 charged after the restart;
  - month-to-date committed spend no higher than the first session's ceiling.

  The launcher and every production rule are unchanged.

## 25. Stage 2 live verification, ranking-response failure and owner refinements (12 Dec 2026)

### 25.1 Live evidence (owner's Mac, implementation `7f1b154`, CI 235)

- **Readiness:** frozen sync, 110 packages checked; LiveKit and OpenAI imports passed;
  Playwright 1.63.0; **50 targeted tests passed in 31.84 s, 0 skipped**; the five helper
  scripts installed. Football readiness and freshness passed; the store checksum was
  unchanged; both freshness rules were reported distinctly (Match Lab / Lucy 24 h; Weekly
  Challenge 6 h). Every preflight check and the guarded build check (spawn-safe worker
  entrypoint) passed.
- **Demonstrated live:**
  - match selection and responsive loading;
  - saved research without the duplicate Impact card;
  - existing history retained;
  - a real suggestion-chip exchange on Fulham v Brentford, with the Thinking indicator
    and orb;
  - Power and Tempo for Fulham v Brentford:
    - current Power ranks (Fulham 11th, Brentford 2nd);
    - Tempo explained as the scoring environment;
    - combined Tempo interpreted appropriately;
  - Diski Form Scores from the Match Lab assistant: City 2.10/5, Chelsea 2.59/5, league
    2.38/5;
  - form interpretation that avoids automatic double-counting while recognising that
    genuinely new evidence may justify investigation;
  - Markdown (bold, italics, paragraphs) in both interfaces;
  - continuity in both directions between Match Lab and the workspace, and separate
    threads per match;
  - This Week's Matches (current match, Researched and Conversation tags);
  - saved research and Match Reference figures preserved;
  - full restart persistence (all six checklist items) and the zero-headroom restart
    safeguards.
- **Not demonstrated:** both City v Chelsea ranking questions failed with "Lucy couldn't
  finish that answer". The Stage 1 Tempo-rank correction (Chelsea 2nd of 20) is therefore
  not yet verified live. Expected values from the Match Lab:
  - City: Power 60.1 (4th), Tempo 57.9 (6th);
  - Chelsea: Power 50.5 (10th), Tempo 68.1 (2nd).
- **Financial and shutdown:**
  - records: Stage 2 session `session-20261212T062221Z.json`; restart
    `session-20261212T065013Z.json`;
  - Stage 2 session:
    - 4 lookups reserved and 4 settled; 8 stored messages;
    - 2 successful and 2 failed exchanges;
    - no unsettled lookups, no overruns, no research settlements;
    - charged US$0.045369;
  - month to date US$9.071800 -> US$9.117169;
  - Stage 2 ceiling US$12.07, within the one US$3.00 allowance;
  - restart pinned at US$9.117169 (US$0 headroom): 0 ledger entries, 0 messages;
  - 0 open investigation and 0 open lookup reservations;
  - both runs reached READY and were stopped by the owner; no processes or listeners on
    8050/8081 remained;
  - `ONE-ALLOWANCE-OK` and `RECONCILED`;
  - OpenAI month US$6.82 -> US$6.86 (period US$3.89 -> US$3.93), consistent with the
    internal accounting; the project limit stays US$25.00 and the internal ceiling
    US$20.00.
- **Status:** Stage 2 remains formally **unaccepted** until the ranking response is
  corrected and verified live.

### 25.2 Root cause of the failed ranking responses

**Confirmed (code and offline reproduction):**
- The owner's message comes from `engine.MESSAGES["turn_limit"]`. It is raised in two
  places only:
  - the pre-dispatch room check: before each model call, the cumulative usage plus one
    call's share must fit inside the turn's reserved units;
  - the model-call limit: four calls, with tools still requested.
- The Responses adapter reports prompt-cache hits as `openai_cached_input`, a unit that
  the turn reservation (`openai_input`, `openai_output`) does not list. The room check
  (`_within`) compares each reported unit with the reservation's value for that unit,
  which is 0 for a missing unit. So **any cached input made every further call appear
  over the limit**.
- A turn that needed a tool after a cached first call was therefore refused before its
  second call and ended at `turn_limit`, however small its usage. The existing adapter
  test already showed cached tokens on a tool-call step; no test exercised the next
  call.
- Reproduced offline through the real adapter and engine. The setup is a
  City v Chelsea-shaped thread (four earlier exchanges), then the ranking question, whose
  first call is a cache hit and requests `team_ratings`:
  - **old behaviour:** `turn_limit` after one call;
  - **corrected behaviour:** two calls, a completed reply, and the Match Lab card's ranks.

**Consistent with the live sequence, but not proven from live logs:**
- OpenAI caches a prompt prefix of 1,024 tokens or more for a few minutes. Lucy's
  instructions plus tool definitions are about 10,000 characters, roughly 2,400 tokens.
- The Fulham v Brentford chip was the session's first request (no cache to hit).
- The City v Chelsea form question was the first request with that match's tool set,
  which includes the research tool; one tool round followed.
- The two ranking questions followed minutes later with an identical prefix, so a cache
  hit on their first call is expected, and each needed `team_ratings`.
- Why Stage 1's similar City v Chelsea follow-ups succeeded cannot be established; time
  gaps longer than the cache window are possible.

**Ruled out or not material:**
- the bullet-point request (formatting is permitted and unrelated to the check);
- `team_ratings` itself (it worked for Fulham v Brentford, and its result is unchanged);
- output tokens (`turn_limit` is never raised for them);
- timeouts (a different reason and message).

Conversation length matters only through token arithmetic, which stays within the
unchanged reservation for a two- or three-call turn.

**Historical confirmation available to the owner (read-only).** Each lookup's settlement
row records the provider-reported units. A helper (`d9_turns.py`, outside the repository)
lists the session's four lookups with input, cached input, output and charge, and the
stored message roles and times (no text). The cause is confirmed for the live failures if
lookups 3 and 4 show `cached_input` above 0. If they show none, the cause was not the
cached-input check. The other path to `turn_limit` would then need input totals near the
reserved room, and that is what to look for. The individual charges of the two failed
exchanges are read from these same rows, not inferred.

### 25.3 Corrective changes and diagnostics

- **Correction (`engine._budget_units`):** cached input counts as input for the room
  check. Unchanged:
  - the reservation (24,000 input, 2,400 output units), `MAX_MODEL_CALLS` 4 and
    `MAX_TOOL_CALLS` 6;
  - the model and its `max_output_tokens` (700);
  - the 60 s deadline;
  - pricing and settlement (cached input is still charged at its own rate);
  - every financial ceiling.
- **Recognised provider outcomes (`model.py`):**
  - `status: incomplete` (for example the output limit, with reasoning included) becomes
    `incomplete:<reason>`; a cut-off answer is never shown as complete;
  - complete tool calls in such a response still run;
  - `status: failed` becomes `provider_failed:<code>`;
  - previously both surfaced only as an empty reply.
- **Structured diagnostics (logger `diski9.lucy.engine`):** one line per turn, a warning
  for failures and info for completions. It contains:
  - the reason and detail code (for example `turn_limit:reserved_room_call_2`,
    `incomplete:max_output_tokens`, `model_failed` with `error:<class>`);
  - the lookup id (correlation with the ledger), fixture id and history length;
  - the model-call count, and each tool's name, outcome code and result size;
  - reported token units, charge basis and elapsed time.

  It never logs message text, prompts, tool content, credentials or raw provider payloads.
- **Failure wording:**
  - the message no longer suggests simplifying the question; it names our side;
  - each known reason has its own message (internal limit, cut-off answer, empty answer,
    data lookup, AI service);
  - "This attempt still used a small amount of the month's AI allowance" is added only
    when the settlement charged something;
  - nothing promises "no charge";
  - there are no automatic retries.

### 25.4 Owner-approved visual refinements (WP2)

- **Executive summary:** a teal card (accent tint, teal border and left rule); the rest of
  the research section is unchanged.
- **Adjustment headings:** one prominent line, for example
  "Manchester City Fitness & Scheduling: −0.05 xG".
  - The whole heading is muted coral for negative values, teal for positive and neutral
    for zero.
  - Team names are not separately coloured.
  - The explicit sign is always shown, so colour is never the only cue.
  - The explanation stays in neutral text.
  - It wraps cleanly with several adjustments per team and at phone width (390 px: no
    overflow, no console errors).
- **Recovery wording (presentation and provenance only):**
  - **Cause:** a factor's explanation is its category's sealed rationale. Recovery
    replaces any sentence naming excluded evidence with
    `[Removed in recovery: relied on excluded evidence E1.]`, and that marker was shown
    raw beside the active adjustment.
  - **Now:** the marker is removed from the displayed text only; the sealed text and its
    hash are untouched. A plain note instead states that an automatic check withdrew part
    of the reasoning because it relied on evidence E1, which failed validation, and then
    either:
    - the adjustment stays (its remaining evidence was revalidated at the same value); or
    - another adjustment that depended on it was removed and the area total was
      recalculated.
  - **"What the check changed"** expander, read from the sealed recovery record and
    validator exclusions:
    - each excluded item and why, in words (for example "its source was published after
      the research cut-off");
    - the withdrawn sentences verbatim, labelled "not used";
    - any removed adjustment with its value and reason.
  - Supporting evidence is labelled with its id (E2, …), so the relationship is visible.
    The summary's "[Recovered …]" tail becomes one plain sentence.
  - Nothing is invented and no disclosure is hidden.

### 25.5 Verification (offline)

- `tests/test_cp96s2r.py`, 10 tests:
  - the reproduction (completed, with the Match Lab ranks);
  - the mutation reproducing the live failure;
  - the first-call-without-cache control;
  - the room still limiting a turn;
  - wording and charge note, and content-free diagnostics;
  - incomplete and failed responses;
  - a real recovered record (validator-excluded e3; removed effect; surviving
    adjustment);
  - a kept-citation record;
  - heading colour and sign.
- Updated assertions in `test_cp96e_research` (heading form).
- Regression across the Lucy and CP9.6 suites, C3-L/C3-M, C2a reliability and the app
  tests: **338 passed, 1 skipped** (the real LiveKit token test). The first run had one
  failure, a test-text assertion about the new heading's word spacing; it was corrected
  and that file re-run (17 passed).
- Mutation checks:
  - counting cached input outside the reservation reproduces the live failure;
  - disabling the marker cleaning fails both recovery tests.
- Ruff check and format, repository-wide: clean.
- Screenshots: desktop and phone, recommendation and open recovery detail. The demo uses
  synthetic adjustments for the fictitious demo teams, never real research.

### 25.6 Targeted live retest plan (not authorised)

To be run after owner review, a push, one integrated CI and a Mac sync to the tested
commit. Run it before City v Chelsea kicks off (12 Dec 17:30 UTC) where possible.
1. Before the session, read-only: run `d9_turns.py` on the Stage 2 record (historical
   confirmation, §25.2).
2. Session with the normal US$3 allowance, at most two paid exchanges:
   1. City v Chelsea workspace: the same ranking question. It must complete with Chelsea
      Tempo 2nd, City Power 4th and Tempo 6th, and Chelsea Power 10th. The worker log
      shows `lucy turn completed` with `cached_input` above 0 (proving the corrected
      path).
   2. Optional, within a minute: one follow-up needing a tool, to show a second cached
      turn completes.
3. Free checks: the teal summary, single-line coloured headings, and the recovery note on
   the City v Chelsea research.
4. Shutdown, reconcile and `d9_turns.py`. No restart test (already passed).

If City v Chelsea has kicked off, use any supported match with an existing conversation
(a follow-up there produces the cache hit).

### 25.7 Owner confirmations before the push (12 Dec 2026)

The owner authorised the push and one integrated CI after these were confirmed; each is
covered by a test in `tests/test_cp96s2r.py`.

- **Cached input is counted once.** The adapter records the provider's `input_tokens`
  minus the cached part as `openai_input`, and the cached part as `openai_cached_input`.
  The room check adds them back to exactly the provider's input total. For example
  1,500 + 3,584 gives 5,084 input.
- **Settlement is unchanged.** The check uses a copy; the settled usage keeps the cached
  key, and `pricing.estimate` charges it at its own, lower rate. The test recomputes a
  settled turn's estimate from the three unit prices.
- **No safeguard is weakened.** The reservation (24,000 / 2,400), the cumulative check,
  `MAX_MODEL_CALLS` 4 and `MAX_TOOL_CALLS` 6 are pinned by a test.
  - Without cached input the check behaves exactly as before.
  - With it, the check is the intended rule (total input against the reserved input).
    It is conservative, because cached tokens are cheaper than reserved.
- **Incomplete or failed responses are never shown as answers.** Both are failures with
  their own reason; a cut-off text is discarded. Complete tool calls in a cut-off
  response may run, but the turn still needs a complete final reply.
- **Logs are content-free.**
  - The log line has a fixed set of keys: lookup, fixture, history, calls, tools, usage,
    basis, ms.
  - Tool names are logged only when they are registered tools (otherwise
    `unknown_tool`).
  - Tool outcomes are logged only as plain codes (otherwise `other`).
  - Provider status codes are reduced to short identifiers.
  - No message text, prompt, evidence, credential or provider payload is written.
- **The recovery wording is factual, sentence by sentence:**
  - the exclusion and its reason;
  - "written reasoning … was withdrawn" **only** when the sealed record shows withdrawn
    reasoning;
  - "This adjustment stays" **only** for a kept citation;
  - "An adjustment … was removed" **only** for a removed effect.

  The surviving sealed text is shown as is. No replacement reasoning is generated. Tests
  cover each combination, including a removed adjustment without withdrawn reasoning.

Re-verified: `tests/test_cp96s2r.py` 11 passed; the wider regression 339 passed and
1 skipped (the real LiveKit token test); ruff check and format clean repository-wide.
Expected integrated collection: **5,532** (CI 235's 5,521 plus the 11 new tests).

### 25.8 Status

Pushed for one integrated CI (owner-authorised). No provider call, API-Football request,
migration, ceiling change or Stage 3 work. Stage 3 design agreed in principle, with
implementation not authorised (`cp96_stage3_plan.md`).

### 25.9 Integrated CI 236 (12 Dec 2026)

- **Tested commit:** `c46c439b9400e77e798394935601926da76efa64` (the correction
  `1d929d9` plus the owner confirmations). CI 236, run 48947608000, started by the push.
- **Results:** 5,532 collected (exactly as expected: CI 235's 5,521 plus 11 new tests);
  **5,529 passed, 0 failed, 0 errors, 3 skipped**. Test suite 1 h 08 min.
- **Skips:**
  - the two expected LiveKit tests (the optional `livekit-api` package is not installed
    in CI);
  - the AVX-512F reconciliation case, which this runner's CPU cannot run (it ran and
    passed on CI 235's runner). This is hardware-dependent and unrelated to the change.
- **Steps:** lint, formatting and the empty-database migration check passed. All 11
  `test_cp96s2r` tests passed.
- **Stage 3 plan:** updated with owner refinements A to E (`cp96_stage3_plan.md` §4A).
  Implementation is not authorised.

Stage 2 remains unaccepted until the targeted Mac retest (§25.6) is reviewed.

### 25.10 Targeted Mac retest (owner, 12 Dec 2026)

Run on the owner's Mac at `c46c439` (the CI 236 commit), following the retest runbook.
Parts A and B are formally accepted (owner). Part C was authorised separately, with
two paid exchanges at most.

**Part A: sync, tests and historical evidence (offline).**
- A1: fast-forward `7f1b154` → `c46c439`, `SYNC-OK`.
- A2: 110 packages already present, nothing installed; imports OK; Playwright 1.63.0.
- A3: targeted tests, **61 passed, 0 skipped**, in 31.5 s. This includes the two real
  LiveKit tests that CI cannot run.
- A4 and A5: the read-only helper `d9_turns.py` ran on the original Stage 2 session
  (`session-20261212T062221Z.json`):
  - 4 lookups, 8 messages, US$0.045369 in total;
  - a `notice failed` message at each of the two failures.

  | Lookup | Input | Cached | Output | Shipped check | Corrected check |
  |---|---|---|---|---|---|
  | 1 Fulham chip | 7,769 | 0 | 132 | yes | yes |
  | 2 Form question | 5,139 | 1,208 | 215 | NO | yes |
  | 3 Ranking (failed) | 1,682 | 1,208 | 15 | NO | yes |
  | 4 Ranking (failed) | 1,480 | 1,434 | 15 | NO | yes |

  **Proved for each failure:**
  - cached input was present at the refusal;
  - a deterministic replay shows the shipped check refused another call and the
    corrected check allows one;
  - input plus cached input (2,890 and 2,914) is below the minimum for two calls, so
    each turn made one call and the four-call limit is excluded.

  **Not recorded:** the reason code, the call count and the tool sequence.

  **Supported only:** a successful turn with cached tokens (lookup 2) most likely
  received them on its final call, which faces no further check. The owner accepted the
  historical investigation as sufficient; no further historical work.

**Part B: money checks and preflight (offline).**
- B1, preflight: all OK. Month to date US$9.12, session ceiling US$12.12, migration
  `app_0015`.
- B1, reconcile: the restart record shows `RECONCILED`, 0 lookups, US$0.
- B2: `BUILD-CHECK-OK`, with a read-only database and no connection.

**Part C: live session** `session-20261212T085522Z.json`. READY in about 6 s; LiveKit
worker region Brazil, consistent with the Stage 1 region clarification.
- **C2, visual (free):**
  - teal executive summary;
  - coral single-line heading "Manchester City Fitness & Scheduling: −0.05 xG";
  - normal-weight explanation;
  - no raw recovery marker;
  - Match Reference and Power & Tempo unchanged.

  Accepted for this checkpoint. The owner asked for a simpler default presentation, now
  Stage 3 refinement F (`cp96_stage3_plan.md` §4A F). The disclosure showed that E1 was
  excluded as incomplete or malformed, and that one sentence citing E1, E2 and E7–E10
  was withdrawn. The summary's Barcelona reference is supported by active evidence E7,
  so withdrawn reasoning is not presented as valid.
- **C3:** "Where does each side rank on Power and Tempo right now? A short bulleted
  list, please." This is the question that failed twice before.
  - The answer is correct and rendered as bullets: City Power 4th, Tempo 6th; Chelsea
    Power 10th, Tempo 2nd.
  - Lucy noted her earlier error on Chelsea's Tempo.
  - "Checked team ratings".
- **C4,** sent 33 s after C3: the Tempo effect on expected goals.
  - City +1.8%, Chelsea +4.1%, combined +6.0%, already in the model's 1.83 and 1.14.
  - Bulleted; "Checked team ratings".
- **C5:** `STOPPED (owner_stop)`, then `RECONCILED`:
  - 2 lookups reserved and 2 settled, 0 unsettled, 0 overruns, 4 messages;
  - **US$0.036563**; month to date 9.117169 → **9.153732**.

  | Exchange | Calls | Tool | Input | Cached | Output | Charged |
  |---|---|---|---|---|---|---|
  | C3 | 2 | `team_ratings:ok` | 7,469 | 1,482 | 68 | US$0.019708 |
  | C4 | 2 | `team_ratings:ok` | 6,065 | 3,042 | 105 | US$0.016855 |

  Diagnostics: one content-free `lucy turn completed` line per turn, with the fixed
  keys; no failure line. Info-level lines were written.
- **C6:** no listeners on 8050 or 8081. OpenAI project US$6.90 of a US$25.00 enforced
  limit (US$6.86 before; the US$0.04 difference matches the ledger after rounding).

**Cached-input evidence: what is and is not proved.**
- **Proved:**
  - cached input was present in both live turns;
  - both turns made two model calls with a successful tool call between them and
    completed correctly;
  - cached input was charged once at its own rate;
  - the diagnostics are content-free.
- **Not proved:** that any cached input arrived on a first call, before a subsequent
  call. The ledger and the diagnostics hold per-turn totals only. Each turn's "shipped
  check NO" describes usage after its final call.
- **Strongly supported:** C4 exercised the corrected path.
  - C3 followed a gap of more than two hours, so its cache was cold and its 1,482 cached
    tokens most likely came on the second call.
  - C4, sent while the cache was warm, cached 3,042 tokens, about twice as many,
    consistent with hits on both calls.
  - A first-call hit is the pattern of the original failures, which the shipped check
    refuses (replay and offline test).

  Per-call diagnostics would settle this; the owner decided they are not required.

### 25.11 Status

All retest steps passed. **Final Stage 2 acceptance is for the owner.** No provider call
beyond the two authorised exchanges; no API-Football request, fresh research, migration,
budget or ceiling change, or Stage 3 implementation. Stage 3 refinement F is recorded;
the Stage 3 estimate is now about 8.5 to 9.5 working days in total, with about 8 to 9
remaining. Stage 3 implementation awaits explicit authorisation.

### 25.12 Closing checks before acceptance (owner request, 12 Dec 2026)

**Shutdown.** `lsof -nP -iTCP:8050 -iTCP:8081 -sTCP:LISTEN` printed nothing at C6, and
the launcher reported `ports released`. The session was not restarted.

**E1 inspection.** A read-only query on the owner's Mac (`SET TRANSACTION READ ONLY`;
nothing written, started or called) read the latest City v Chelsea run:
`59f2364e…`, `succeeded`, completed 2026-12-10 00:35 UTC (02:35 SAST); 7 runs for
fixture 1557515 in total.

- **E1's content:** Diski 9's own supplied summary. City second with 27 points, Chelsea
  seventh with 22, after 14 matches. Last-eight goal totals 11–12 for City and 12–11
  for Chelsea. City unbeaten in the six supplied league meetings. The stored schedule is
  league-only. Its credibility note reads "Supplied Diski 9 input; not a separately
  retrieved webpage".
- **Why it was excluded:** `invalid_evidence:missing_field`, because `sources` was
  empty. The reason is a missing field, not wrong content.
- **Repairs:**
  - E1 removed;
  - six coverage citations of E1 removed;
  - one sentence withdrawn in each of three areas:
    - Match Context: "E1–E2: The latest league results are inside the cutoff."
    - Fitness & Scheduling: "E1, E2, E7–E10: City played Arsenal, Leeds and Brentford
      before the Barcelona trip."
    - Match Conditions & Motivation: "E1, E10–E11, E13: The Etihad is City's regular
      home venue, and ordinary home advantage is already included."
  - No adjustment removed.
- **Executive summary:** clean. It does not cite E1, repeat any withdrawn sentence or
  restate E1's content. Its Barcelona reference rests on active evidence E7.
- **Surviving adjustment** (City Fitness & Scheduling, −0.05 xG): clean. The explanation
  ("Chelsea played Palace and Liverpool and then had a free preparation week") and its
  displayed reasoning rest on E2 and E7, not on E1. The withdrawn sentence was a premise
  about City's earlier fixtures, and its removal leaves the adjustment supported.
- **Findings:**
  1. **Disclosure gap.** The withdrawals in Match Context and Match Conditions &
     Motivation, and the six coverage citation removals, were not shown on screen:
     disclosures appear only with adjustment cards, and those areas have none. Nothing
     was concealed in the sealed record. Refinement F's single validation section
     covers this.
  2. **Uncited reliance.** In two no-adjustment areas, the remaining reasoning restates
     E1's content without citing it:
     - Match Context: "City's unbeaten run in the supplied…", E1's head-to-head; the
       printout was cut at 300 characters;
     - Conditions & Motivation: "Second versus seventh…", E1's league positions.

     Recovery is citation-based by design, so these sentences survive. No number is
     affected, because neither area has an adjustment. In the default view these
     rationales are not displayed; whether Lucy's conversation tools pass them on was
     not checked. The content is accurate Diski 9 data. Options are recorded for owner
     decision in `cp96_stage3_plan.md` §4A F; none is adopted, and the methodology is
     unchanged.
  3. The keyword scan's other hits were legitimate: an active evidence item on
     Semenyo's appearances against Leeds and Brentford, and consulted URLs.

### 25.13 Consolidated Stage 2 position

| Area | Result |
|---|---|
| Live finding | Ranking question failed twice at `7f1b154` (§25.1) |
| Root cause | Cached input compared against a reservation key of 0 in the room check. Proved for both failures by the ledger replay (one call each, cached input present, shipped check refuses and corrected check allows) and reproduced offline (§25.2, §25.10) |
| Correction | Cached input counted as input for the room check only; pricing unchanged. Plus incomplete and failed response handling, content-free diagnostics and revised wording (§25.3) |
| WP2 visuals | Teal summary, signed coloured headings, factual recovery wording (§25.4, §25.7) |
| CI 236 | `c46c439`: 5,529 passed, 0 failed, 3 explained skips (§25.9) |
| Mac A/B | 61 passed, 0 skipped; preflight OK; `BUILD-CHECK-OK` (§25.10) |
| Live C2–C4 | Visuals as designed. The failing question now answers correctly: Chelsea Tempo 2nd. Follow-up completed. Both turns 2 calls with `team_ratings:ok` (§25.10) |
| Money | Retest US$0.036563. Stage 2 total US$0.081932 (US$0.045369 + US$0.036563). Month to date US$9.153732, inside the US$20 cap. OpenAI US$6.90 of US$25. 0 unsettled reservations, RECONCILED |
| Shutdown | No listeners on 8050 or 8081 |

**Limitations accepted by the owner:**
- per-call cached-token attribution is not recorded (§25.10);
- why Stage 1's follow-ups succeeded is supported, not proved.

**Limitations recorded for Stage 3:** the §25.12 disclosure gap and the uncited-reliance
finding (plan §4A F). **Clarifications retained:** plan §4A G.

**Status:** all checks complete. **Final Stage 2 acceptance and Stage 3 authorisation
are for the owner.** No implementation, provider call, API-Football request, migration
or CI run was made for this record.

### 25.14 Formal owner acceptance of Stage 2 (12 Dec 2026)

**CP9.6 Stage 2 is formally accepted by the owner as of 12 December 2026.**
- Accepted implementation: `c46c439`. Closure documentation: `996a7a7`.
- The consolidated report, CI 236, Mac verification, historical investigation, live
  retest, visual checks, financial reconciliation and clean shutdown are satisfactory.
- **Limitations accepted:** per-call cached-token attribution is not recorded, and the
  explanation for the earlier successful exchanges is supported but not proved.
- No further Stage 2 testing, diagnostics or CI is required.

**E1 decisions:**
- The executive summary and the −0.05 xG adjustment are supported by active evidence
  E2 and E7.
- **Option A, approved:** partially withdrawn reasoning is identified inside the
  collapsed Research validation details section.
- **Option B, approved:** the default view focuses on areas with actual adjustments,
  their valid football reasoning and supporting evidence.
- **Option C, deferred** to a separate design: citing Diski 9's own verified football
  data as internal evidence. It must carry provenance: the internal source, the data
  snapshot or cutoff, and the evidence type, with validation and double-counting
  safeguards. Recorded as a future enhancement. **No methodology or validator change in
  Stage 3.**
- **Refinement F includes a targeted offline check:** whether Lucy's conversation tools
  expose excluded evidence, withdrawn reasoning or surviving uncited reliance as
  validated research.

**Stage 3 authorised** (offline implementation and targeted local testing), per
`cp96_stage3_plan.md` with D1 to D6 and refinements A to G. Requirements are frozen,
subject to material issues found during implementation. The owner's added emphasis:
- latest-reply validation must share an effective concurrency mechanism with
  conversation writes;
- a duplicate confirmation of an authorised retry must never dispatch again, even after
  the first attempt has settled or failed;
- single-use confirmation protection is a separate guarantee from "at most one paid
  attempt in flight per argument".

Local commits only. The work stops for owner review before any push or integrated CI.
No live provider call, API-Football collection, migration, deployment, budget change or
CP9.7 work. Accepted estimate: about 8 to 9 remaining working days.

## 26. Stage 3: conversational collaborative judgement (offline implementation, 12 Dec 2026)

Authorised by the owner on 12 Dec 2026 (§25.14) per `cp96_stage3_plan.md`: D1–D6 and refinements
A–G. Local commits only; not pushed; no integrated CI. No provider call, API-Football
request, migration, deployment, budget change or CP9.7 work.

### 26.1 What changed

**Conversation-first challenges (A, D1, D2, D3)**
- The standalone Discuss form and the "Discuss further" chip are removed. Under Lucy's
  findings: "Want to challenge Lucy's findings or discuss an adjustment? Continue the
  conversation with her in the chat."
- A read-only `draft_challenge` tool (`lucy/challenges.py`) is offered only with research
  for the match in context. The server validates the draft against the research the owner
  sees:
  - area and side;
  - exactly one meaning: **replace** Lucy's adjustment, or **add** a separate one;
  - direction, and an optional value (two decimals, never in words-only states);
  - the owner's point, how they describe it, a source and a condition.

  The tool records nothing and decides nothing. A draft is refused when there is nothing
  to replace, the effect is ambiguous, the value is the same, the direction does not
  match, or an earlier point is still waiting.
- A compact card under Lucy's reply, for example: "Ask Lucy to reconsider Brookvale's
  Squad & Availability adjustment? Now −0.15 xG; you suggest −0.25 xG instead (replacing
  hers, net change −0.10 xG). Paid check, about US$0.09." It offers **Ask Lucy to
  reassess** and **Not now**.
- Lucy's guidance gains conversation rules only (`WORKSPACE_RULES`):
  - offer a draft only for a concrete point the owner wants reconsidered;
  - ask whether they mean replace or add;
  - never present a draft as decided;
  - owner information stays an observation until verified.

  No methodology change.

**Confirmation and execution safeguards (C, G, D5, D6)**
- **Tokens** (`lucy/confirm.py`) are HMAC-signed with the session secret. They bind:
  - owner, match, action, run and thread;
  - the displayed state (parent hash, snapshot hash, or revision seq and decision);
  - the originating reply's seq;
  - the canonical draft and its SHA-256;
  - expiry (10 minutes) and a nonce.

  Every field is under the signature.
- **Order** (G3), in `LucyService.confirm_card`:
  1. Verify the token.
  2. Refuse a stale screen (Stage 1 binding).
  3. **Under the conversation writer lock**, the same advisory lock every conversation
     append takes (G1): check the card's reply is still the newest Lucy-side turn, then
     append or return the bound round, or set the decision once.
  4. Only a request that **created** the argument, or passed an authorised retry, starts
     the paid assessment. Returned, stale and losing requests stop before any reservation.
- **Single use (C1, C2):**
  - the nonce is the argument round's idempotency key;
  - the paid call's ledger identifier is derived from it (`uuid5`);
  - the ledger accepts one reservation per identifier for ever, under the per-owner
    lock. A duplicate confirmation can never dispatch again, even after its first
    attempt settled or failed.
- **In flight (G2), a separate guarantee:** one paid attempt per argument at a time,
  through a PostgreSQL session advisory lock (`lucy/locks.py`, `PgLocks` in production).
- **Retry (C5, G2):**
  - a failed or rejected assessment leaves the owner's point recorded, with a plain notice;
  - there is no silent retry;
  - a **Try again** card binds the existing unanswered argument, so nothing is duplicated.
- **Created or returned:** a small flag on the service's round append (no migration).
- **Thread opening:**
  - deterministic key per run and anchor;
  - a concurrent first action re-reads the thread the database admitted (finding from
    the PostgreSQL tests, fixed in the desk; the accepted service behaviour is unchanged).
- **Agreement (D6)** binds the exact parent and snapshot shown. Revision Approve and
  Decline use the set-once decision. Both run through the same confirmation path, from
  the chat cards and from the findings panel (tokens minted at render). Agreeing approves
  nothing and applies nothing.
- **Late results** stay anchored to their run and thread. They appear in that match's
  conversation and never update another match's screen.

**Dynamic Match Reference (B, D4)**
- The Research | Discussed view | If … toggle sits in the research column of the
  estimated-goals card. Labels: **Proposed (not approved)**, **Conditional: if …**, and
  Original research or Approved revision.
- A completed reassessment with a valid unconditional discussed view selects it
  automatically. Conditional scenarios are never selected automatically.
- Updated without a reload:
  - the estimated goals and total;
  - 1X2, BTTS and Over/Under 2.5;
  - the findings' adjustment headings (replacements shown against Lucy's value, additions
    as their own lines).
- When the original is shown while a discussed view exists, a line says so.
- Numbers come only from the research view and the discussion's sealed analytics
  (deterministic Goal Model). Switching is local and free.
- The selection is held per match in the server session, so the workspace and the
  floating assistant agree.

**Research presentation (refinement F, options A and B)**
- The default view shows the summary, coloured headings, football reasoning and
  supporting evidence. Per-adjustment check commentary and the note under the summary are
  removed.
- One collapsed **Research validation details** section, shown only when relevant, lists:
  - excluded evidence and why;
  - withdrawn reasoning per area, including areas without an adjustment, quoted and "not
    used";
  - partly withdrawn areas (option A);
  - removed or kept adjustments;
  - coverage changes.
- A visible integrity notice appears on any adjustment left with no supporting evidence.
- Sealed records and hashes are unchanged.

**Tool exposure check (refinement F)**
- Lucy's `research_findings` tool never exposed excluded evidence (the sealed proposal no
  longer lists it). It only exposes the reasoning of areas with adjustments, so the
  uncited E1 reliance in no-adjustment areas is not exposed.
- It did pass recovery markers verbatim. Now:
  - markers are removed;
  - partly withdrawn areas are flagged;
  - a validation note tells Lucy not to cite withdrawn reasoning or excluded evidence.
- **Reported for owner decision, not changed:** the C2b assessment request
  (`research_eval.c2b.research_brief`) gives the paid reassessment every area's sealed
  rationale, including the uncited E1 reliance and the markers. Changing it alters the
  accepted C2b harness, so it is reported rather than changed.

**Other**
- The Talking About dropdown is sorted by home team, away team, then kick-off
  (presentation only).
- The LiveKit worker returns the signed card with its reply; the web keeps it only after
  verifying it.
- The worker reloads the week's history before each turn, so it sees assessment results
  the web process posted.

### 26.2 Status

Offline implementation complete pending owner review. Not pushed. Report §26.3 holds the
test results.

### 26.3 Verification (local, offline)

| Check | Result |
|---|---|
| Stage 3 offline suite (`tests/test_cp96s3.py`) | **26 passed**, including the browser conversation journey at 390 and 1280 px |
| PostgreSQL concurrency (`tests/backend/test_backend_cp96s3.py`, two engines) | **9 passed**, repeated 6 times without a failure |
| Wider regression: all `cp96*`, `c2a*`, `c2b*`, `c3l`, `c3m` suites, `test_app`, and the PostgreSQL judgement, conversation, research-budget, C3-M, CP9.5-D, month-boundary and launcher-runtime suites | **954 passed, 1 skipped** (the real LiveKit token test; `livekit-api` is not installed here) |
| Lint and formatting (repository-wide) | `ruff check .` and `ruff format --check .` clean (912 files) |
| Collection | 5,566 tests (CI 236: 5,532) |

PostgreSQL concurrency results:
- The latest-reply check and conversation writes serialise on one advisory lock, across
  processes.
- A reply committed first makes the confirmation stale, and no round is appended.
- The same confirmation from two processes records one argument.
- Two confirmations of the same state: one is created, the other is stale.
- Concurrent first actions open one thread.
- A confirmation's ledger identifier reserves once, concurrently and later.
- One paid attempt per argument is in flight across processes.
- Identical agreements are recorded once, and a moved-on card is stale.
- An approval racing a decline is decided once.

Earlier tests updated deliberately, because Stage 3 changes the behaviour:
- the Discuss form assertions are now Stage 3 assertions;
- the form browser journey is replaced by the conversation journey;
- the WP2 per-adjustment recovery wording is now checked in the validation section;
- the conditional scenario is now an "If …" option.

Two found-and-fixed issues:
- concurrent thread opening;
- the agreement card's used-state wording.

### 26.4 Limitations and decisions for the owner

1. **C2b assessment brief (refinement F, for decision).** The paid reassessment request
   includes every area's sealed rationale, including the uncited reliance on excluded
   evidence and the recovery markers.
   - Option 1: leave it unchanged.
   - Option 2: pass only areas with adjustments and flag partly withdrawn areas, a change
     to the accepted C2b harness, about 0.5 day, needing approval.
2. **Unconfirmed cards are held in memory.** A restart or a different web process loses
   them, as decided in D5. Panel actions (revision decisions, agreement) are re-minted at
   render, so they are never lost; a lost challenge card is re-offered by asking again.
3. **The draft tool proposes one effect per area and side.** Where Lucy's research has two
   effects on the same area and side, she asks which one is meant.
4. **Live model behaviour is unproven.** The scripted demo model exercises the tool and
   card path offline. Whether the live model calls `draft_challenge` only for concrete
   points needs the live journey.

### 26.5 Proposed next steps (not started)

- **Integrated CI:** one run after the owner's review and push.
- **Minimal live journey:** one live session, about US$0.15 to US$0.25:
  - one exploratory question, where no card is expected;
  - one concrete challenge card, confirmed, so one paid reassessment;
  - check the discussed view auto-selected and the original one click away;
  - record agreement or decline the revision (free);
  - stop and reconcile.

### 26.6 Owner review and final refinements (12 Dec 2026)

**Owner review.** The offline implementation is accepted in principle, subject to the
refinements below, one integrated CI and the live acceptance session. Push and one
integrated CI are authorised once the refinements pass. Live execution needs separate
authorisation. No live provider call, API-Football request, migration or deployment was
made.

**1. Paid reassessment input (P9-CP96-S3-INPUT).** `research_eval/c2b.research_brief`
passes a **recovered** research record to Lucy's paid reassessment as validated research
only (`_validated_only`, input marker `validated/1`). It reuses the cleaned
representation of the conversation tool (`lucy.recovery_view`):
- excluded evidence is never listed and never cited by an effect;
- withdrawal markers are removed from the football reasoning, summary, uncertainty,
  mechanisms and evidence claims;
- every area keeps its remaining valid reasoning, including areas without an
  adjustment, so the owner can challenge a decision not to adjust;
- areas where a sentence was withdrawn carry `partly_withdrawn`. A validation note says
  that reasoning was not re-verified, may still restate excluded material and is never
  the basis for a number;
- the note separates validated research evidence (the listed ids) from Diski 9's own
  internal football context (baseline and Goal Model state), and says excluded items are
  not evidence even when their content was Diski 9's own data.

Unchanged: the sealed record, its hash and audit trail; the C2b instructions, schema and
harness version (`c2b.harness/5`); classification rules, adjustment limits and
double-counting safeguards. A non-recovered record's brief is exactly as before. Uncited
paraphrase of excluded evidence is not detected in general, and this is not claimed:
such text is flagged by area, not removed. Option C (internal evidence) stays deferred.

**2. Revision card.** The heading is now "Update Lucy's research?". It names the team,
the area and the change, for example "Brookvale — Squad & Availability, −0.15 → −0.20 xG",
taken from the revision Lucy proposed (held in memory with the cards, D5). The footer is
"Free. Saves this as an approved revision. Your original research remains available.",
with buttons Approve revision and Decline. The findings panel uses the same wording. The
agreement card is unchanged and separate.

**3. Card state consistency.** A card never shows a button that can no longer act.
Before rendering an unused card, the service reads the authoritative state
(`cards.current_state`):
- a newer Lucy reply makes the card out of date;
- a decided revision shows Approved or Declined, wherever it was decided;
- an agreement card whose discussion has moved on shows out of date, or "Agreement
  recorded";
- a retry for an argument already answered shows "already answered".

Confirmation remains the authority and re-checks everything under the conversation
guard; the confirmation infrastructure is unchanged. Agreement and a revision decision
stay independently valid: after agreeing, Approve and Decline still act, and the reverse
also holds.

**Verification (offline).**
- `tests/test_cp96s3_refine.py`: 12 tests.
  - The E1 shape reproduced through the real validator and recovery: Diski 9's supplied
    summary without a source (`missing_field`), cited by coverage and by sentences in two
    areas without an adjustment and one with. An uncited restatement survives and is
    flagged. The synthetic post-cut-off case is also covered.
  - Sealed record and digest unchanged; non-recovered brief unchanged; recovered request
    deterministic.
  - Revision card words, the demo's real change, and card consistency after agreement,
    approval or decline. Every card shown as actionable acts when confirmed, and none
    shown as done or out of date does.
- The browser journey now also checks the revision card at 390 and 1280 px after
  agreement (screenshots `s3_revision_{390,1280}.png`).
- Regression and lint: see §26.7.

### 26.7 Final local verification and push (12 Dec 2026)

- **Wider offline regression:** 1,146 passed, 1 skipped (the LiveKit token test;
  `livekit-api` is not installed here). It covered every `cp96*`, `c2a*`, `c2b*`, `c3l*`
  and `c3m*` suite, `test_app` and the `match_research*` suites.
- **Lint and formatting:** `ruff check .` and `ruff format --check .` are clean.
- **Tests collected:** 5,578, which is 5,566 plus the 12 refinement tests.
- **Expected integrated CI:** 5,575 passed and 3 skipped, the same explained skips as
  CI 236 (two LiveKit, one AVX-512).
- **PostgreSQL:** the concurrency suites were not rerun locally, because the refinements
  change no write path or lock. They run in the integrated CI.
- **Push and CI:** Stage 3 commits pushed to `feature/phase-9-lucy`. One integrated CI
  runs on the final implementation commit. Its result is reported to the owner.

**Integrated CI 237** (run `48964121424`) on `8ca55bd`, the final implementation commit,
passed:
- 5,575 passed and 3 skipped, matching the expectation exactly;
- the skips are the three explained ones: AVX-512 (`test_cp2b1_fit_v11`) and two LiveKit
  (`test_cp96f_worker`, `test_cp96s1_session_boundary`);
- no failures;
- it ran 10:37 to 11:47 UTC; the test step took 1 h 08 min.

Stage 3 now awaits owner review, then Mac verification and the separately authorised
minimal live acceptance session. No live provider call, API-Football request, migration
or deployment was made.

### 26.8 Formal owner acceptance of the Stage 3 implementation and CI (12 Dec 2026)

**The CP9.6 Stage 3 offline implementation, its final refinements and integrated CI are
formally accepted by the owner.**
- Accepted implementation: `8ca55bd`.
- CI 237 (run `48964121424`): 5,575 passed, 0 failures, 3 explained skips.
- Documentation: `6bc19c2`.

The owner is satisfied with:
- the reassessment input-integrity refinement;
- reasoning kept from areas without an adjustment;
- the distinction between internal football context and validated research evidence;
- the revision card wording and its phone and desktop presentation;
- agreement and revision independence;
- authoritative card state;
- the concurrency and duplicate-execution safeguards.

The documented limitations are accepted. No further refinement, broad regression or
integrated CI is needed unless Mac or live verification finds a material defect.
**Formal Stage 3 closure remains subject to Mac verification and live acceptance.**

**Prepared for owner review (not run).** As in Stage 2, the runbooks and helpers were
sent to the owner and are not in the repository.
- **Mac verification**, all offline:
  - safe sync with a docs-only check after `8ca55bd`;
  - frozen dependencies;
  - 86 targeted tests, including the two LiveKit tests CI skips;
  - preflight and the last reconciliation;
  - football-store readiness, with the store unchanged;
  - the research-case list;
  - preflight with the reduced allowance;
  - the read-only build check;
  - a read-only check of the actual City v Chelsea E1 record. It builds the reassessment
    input in memory, checks it against the input-integrity rules, and confirms the
    stored record and integrity hash unchanged.
- **Minimal live acceptance** on City v Chelsea (the only researched match; kick-off
  12 Dec 17:30 UTC):
  - one exploratory question;
  - one concrete challenge (City Fitness & Scheduling −0.05 → −0.10, built on the
    research's own E2 and E7 facts);
  - one confirmed reassessment;
  - discussed view, original research, agreement and revision;
  - workspace and dock consistency;
  - a controlled restart with US$0 allowance and the pending revision decided from the
    findings panel;
  - reconciliation.
- **Proposed session allowance: US$0.50** instead of US$3.00, applied by a wrapper in
  the owner's process only.
  - Worst-case reservations are US$0.355: two turns at US$0.09, one reassessment at
    US$0.085 and one spare turn at US$0.09.
  - Expected actual spend is about US$0.07–0.15.
  - The US$20 and US$25 ceilings are unchanged.

Live execution needs separate owner approval. No provider call, API-Football request,
research run, migration or deployment was made.

### 26.9 Mac verification and minimal live acceptance (owner's Mac, 12 Dec 2026)

**Mac verification (formally accepted by the owner).**
- A1: fast-forward `c46c439` → `cd10948`; `DOCS-ONLY-AFTER-TESTED`, so the code is the CI 237
  commit `8ca55bd`.
- A2: 110 packages; nothing installed.
- A3: **86 passed, 0 skipped**, including the two LiveKit tests CI skips.
- B1 to B6, all passed:
  - `TOOLS-OK 8`;
  - preflight all OK at `app_0015`, US$9.15 month to date; Stage 2 retest `RECONCILED`;
  - football store `STORE-UNCHANGED`, odds observed 03:09 UTC;
  - City v Chelsea the only usable case;
  - ceiling US$9.65 with the reduced allowance;
  - `BUILD-CHECK-OK`.
- C1, the actual E1 record (run `59f2364e…`): `INPUT-INTEGRITY-OK`.
  - E1 excluded and never listed or cited;
  - none of the 3 withdrawn sentences active;
  - Match Context, Fitness & Scheduling, and Match Conditions & Motivation flagged as
    partly withdrawn;
  - the −0.05 adjustment kept on E2 and E7;
  - stored hash `92d1971b…bafbf8` unchanged.
  - The two uncited restatements of E1 (the head-to-head run; second versus seventh)
    remain in flagged areas: the accepted limitation.

**Live session** `session-20261212T120641Z.json`. Reduced allowance US$0.50 (ceiling
US$9.65); READY in about 7 s; LiveKit worker region Brazil.

| # | Behaviour | Result |
|---|---|---|
| L2 | Saved research; no Discuss form; validation details collapsed | Demonstrated. Research 1.78 / 1.14 / 2.92; 1X2 52.4 / 23.3 / 24.3 |
| L3 | Exploratory question: natural answer, no card | Demonstrated. Lucy also volunteered that "some of the original reasoning was withdrawn in validation" |
| L4 | Concrete challenge: one correct card | Demonstrated. Replace semantics: "Now −0.05 xG; you suggest −0.10 xG instead (replacing hers, net change −0.05 xG)", US$0.09; no clarification turn needed |
| L5 | One confirmed paid reassessment; single use | Demonstrated. The card switched to "Lucy is reassessing…", then "Done…", with no buttons |
| L5 | Lucy's independent judgement | Demonstrated: **"Partly agrees"**. She accepted the recovery gap but kept −0.05, which already prices the Barcelona trip, Haaland and Ndiaye's workload and Chelsea's free week; the argument did not show why City should lose a further 0.05 xG |
| L6 | Discussed view selected automatically; figures updated | **Unexercised** (Lucy's judgement: no changed number). Nothing was selected and the figures were unchanged, as they should be |
| L7 | Original research accessible and unchanged | Demonstrated |
| L8 | Agreement and revision separate; card state authoritative | **Unexercised** (no changed view to agree with, no revision proposed). No card appeared that should not have |
| L9 | Workspace and floating assistant consistent | Demonstrated. Same thread and same used-card state in the Match Lab dock |
| L10 | Restart persistence with US$0 headroom | Demonstrated. Conversation fully restored; the used card is gone (D5); composer shows the allowance used up. The pending-revision part is **unexercised** (no revision) |
| L11 | Shutdown, reconciliation, integrity | Demonstrated, see below |

**Reconciliation.**
- `d9_s3final`: **ONE-ALLOWANCE-OK**.
  - 3 lookups reserved and 3 settled, 0 unsettled, 0 overruns;
  - 5 messages: 2 owner, 3 Lucy;
  - no research run; no open reservations;
  - the restart had 0 ledger entries, US$0 and no messages.
- **US$0.057568 in total**; month to date 9.153732 → **9.211300**.
- Restart record `session-20261212T121935Z.json`: `RECONCILED`, 0 lookups.
- No listeners on 8050 or 8081.

| Lookup | What | Input | Cached | Output | Charged |
|---|---|---|---|---|---|
| 1 | Exploratory turn (`research_findings`) | 6,385 | 1,999 | 134 | US$0.017887 |
| 2 | Challenge turn (`draft_challenge`) | 4,226 | 3,331 | 192 | US$0.013381 |
| 3 | Paid reassessment (reserved US$0.085) | 5,375 | 0 | 1,029 | US$0.026300 |

Turns 1 and 2 both show "shipped check NO; corrected check yes". Both are tool-assisted
turns that carried cached input and completed, so the live session also confirmed the
accepted Stage 2 cached-token correction.

**Integrity after the session:** `INPUT-INTEGRITY-OK`; the stored hash is still
`92d1971bf334509d8f123e3e4d7ed4ede461bcd6af723c7ddb71ff10f2bafbf8`.

**Notes (not defects):**
- On the first Ctrl-C the worker logged "exiting forcefully" about 15 s after draining,
  because the browser room was still connected. The launcher confirmed every process had
  ended and the ports were released.
- The research badge reads "no dated evidence" (existing behaviour for this record).
- The sealed summary contains "post-cutoff" (original sealed wording).

Within the authorisation: one reassessment, no spare turn, no retry, no fresh research,
no API-Football request, migration or deployment. **Formal Stage 3 acceptance is for the
owner.**

### 26.10 Owner refinements R1–R6, offline implementation (12 Dec 2026)

Authorised by the owner after review of `cp96_stage3_refinements_review.md`
(register P9-CP96-S3-R1R6). Offline only: no provider call, LiveKit connection,
API-Football request, migration or deployment. The anti-sycophancy live check is
approved in principle and **not run**.

| # | What changed | Where |
|---|---|---|
| R1 | The invitation to continue the conversation and the validation details now sit inside the recommendation card (gold invitation styling). The standalone approval sentence is removed. | `lucy_research_ui.py`, `style.css` |
| R2 | The C2b instructions (harness `c2b.harness/6`) ask Lucy to name what she disputes (facts, relevance or magnitude). Her research values are her own estimates; a sound reweighting needs no new evidence. Confidence, insistence or repetition alone never moves her. She never splits the difference mechanically, and keeping her value is a valid outcome. A reweighting is an override of the research effect, never a second effect. **Validators, bands, classification rules, numerical limits, the Goal Model and the double-counting safeguards are unchanged** (tested). | `research_eval/c2b.py` |
| R3 | Lucy's reassessment reply is her rationale in conversational words, then one plain line on the number: "So I'm keeping … at X" or "So I'd now put … at Y (it was X; you suggested Z)". There is no outcome label and no extra card. The structured outcome and element standings are kept internally. | `collaboration.py`, `cards.py` |
| R4 | `explore_scenario`: a free, deterministic Goal Model preview of the owner's own number, within the existing hard limits (step, category limit, team total, State A/B only). It is labelled "Your scenario (not endorsed by Lucy)" in the Match Reference (badge, column and a "You" row tag). It is never selected automatically, held in memory only (no persistence, migration or Your View write), and bound to fixture, owner, research anchor and context generation. It never triggers a paid reassessment. | `owner_scenario.py`, `service.py`, `lucy_views.py`, `lucy_reference.py`, `lucy_ui.py` |
| R5 | The confirmation card is removed. A clear request to reconsider becomes a signed action that the server starts itself, immediately after Lucy's reply is saved. Its nonce is derived from owner, match, saved reply and target, so a duplicate delivery gives the same argument and the same single-use ledger identifier. The existing path is unchanged: token verification, context binding, conversation writer lock with newest-reply check, in-flight lock, allowance check and single-use ledger. A deliberate "try again" retries the waiting argument without duplicating it. There are no automatic retries. While Lucy reassesses, a non-interactive status line shows "Lucy is reassessing your point (a paid check, up to US$0.09)". Explicit approval is still required for fresh research, formal revisions and anything touching Your View. | `cards.py`, `confirm.py`, `challenges.py`, `service.py`, `worker.py`, `lucy_ui.py` |
| R6 | A conversational `fact_check` tool reuses the existing fact-check service: at most one per turn, cached for 30 minutes, with no retry. The answer is labelled as an outside report with sources and dates ("not your sealed research evidence"). Refusals (allowance, unavailable) are stated plainly. It is never promoted into research evidence. State A/B/C restrictions are unchanged, and there are no API-Football requests. | `fact_tool.py`, `registry.py`, `fact_check.py`, `budget.py` |

**One budget change, precisely scoped.** A fact-check made inside a conversation turn
runs while that turn's own lookup reservation is still open. Under the existing
one-in-flight fact-check limit it would always be refused. `Reservation.nested_in_turn`
allows exactly one additional in-flight lookup for that case only. Every other rule
still applies:
- the monthly, provider and daily ceilings;
- the runaway guard;
- reserve-before-dispatch.

A second, independent lookup is still refused (tested). No ceiling, reservation size or
limit value changed.

**Verification (local, offline):**
- New `tests/test_cp96s3_collab.py`, 17 tests:
  - sound reweighting moves the number without new facts;
  - agreeing with the reasoning while keeping the number;
  - a weak argument gets a reasoned no;
  - a number on a basis Lucy did not accept is rejected by the unchanged validators;
  - repetition is assessed once with the history in view;
  - scenario maths against `calculation.preview` and the hard limits;
  - scenario is free, labelled, never selected, and does not leak across matches or context generations;
  - fact-check attribution, one per turn, safe refusal before any charge, cache and no retry;
  - the nested allowance rule;
  - fact-check and reassessment share one ceiling;
  - the sealed record and its digest are unchanged by scenario and fact-check.
- `tests/test_cp96s3.py` was rewritten for R5. It covers:
  - one reassessment with no card;
  - interruption before start records and charges nothing;
  - duplicate delivery never records or pays twice;
  - deterministic derivation;
  - a newer reply makes a late action stale;
  - a match switch means no reassessment;
  - a retry through conversation;
  - the worker-to-web handoff;
  - insufficient allowance.
- PostgreSQL (disposable cluster, port 54329, removed afterwards): `test_backend_cp96s3.py` 11 passed, three consecutive runs. Two new tests:
  - duplicate delivery of one reply across two processes records once and reserves once;
  - actions from two replies on one state, where one wins and the other is stale.
- Browser journey at 390 and 1280 px passes:
  - invitation inside the card;
  - no challenge card;
  - status line with no buttons;
  - natural reply with the number line;
  - "Your scenario" offered but not selected, then labelled once chosen;
  - dock consistent;
  - no horizontal overflow.
- Stage 3 regression set (cp96*, c2a*, c2b*, c3l*, c3m*, cp95*, match_research*, research_service, test_app and the PG backends): **1,311 passed, 1 skipped** (livekit-api not installed). The touched suites were re-run after the final edits: 99 passed.
- `ruff check .` and `ruff format --check .` are clean.

**Limitations:**
- The owner's scenario and the reassessing status are in memory and do not survive a process restart. This is by design (no persistence was authorised).
- The live model's behaviour under the new R2/R3 instructions (independence under pressure, natural wording) is **unproven offline**. The scripted demo model only exercises the plumbing. The anti-sycophancy live check remains to be authorised.
- The model chooses when to call `fact_check`, and that choice is likewise unproven live. Offline tests cover the bounds, not the judgement.
- Observation: `BudgetConfig()`'s code default monthly ceiling is US$50. The effective US$20 application ceiling comes from the configured runtime profile, which is unchanged. Recorded so it is not mistaken for a change.
- Integrated CI 238 (commit `2a16147`): 5,597 passed, 2 skipped, 1 failed. Lint passed. The one failure was `tests/backend/test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys`, a Phase 8 Challenge browser journey: `page.waitForSelector('.ch-modal')` timed out after 30 s on the withdraw step. The commit touches no Challenge code (only two new Lucy CSS classes in the shared stylesheet). The same test timed out the same way in CI 227 and passed in CI 228 and 231–237. Run locally at `2a16147` against a disposable PostgreSQL cluster and the local Supabase Auth server, it passed 3 of 3 times (about 126 s each). The cluster was then removed. Treated as the known intermittent browser timing failure, not an R1–R6 regression. A re-run of the failed CI job was then authorised by the owner.
- CI 238 attempt 2 (owner-authorised re-run of the failed job, same commit `2a16147`, nothing changed): 5,597 passed, 2 skipped, 1 failed. `test_cp3a_integrated_journeys` passed (111.6 s). A different test failed: `tests/backend/test_backend_cp96s3.py::test_approve_racing_decline_decides_once` with `RevisionRejected: research_after_kickoff`. Cause: a wall-clock dependency in the test. It proposes a revision at `datetime.now(UTC)` against the synthetic sealed run (`judgement_examples.sealed`), whose fixture kickoff is fixed at `builders.KICKOFF` = 12 Dec 2026 15:00 UTC. Attempt 1 reached the test before 15:00 UTC and passed; attempt 2 reached it at 17:44 UTC, after kickoff, and the revision validator correctly refused it. Reproduced offline: the same proposal is accepted at 11 Dec 13:00 UTC and rejected at the current time. The test came from Stage 3 (`d804506`) and R1–R6 did not change it or the validator. It will now fail on every run until the test uses a time fixed relative to the sealed run. Per the owner's instruction, no correction or further CI was made; the fix awaits approval. No clean integrated CI exists yet for `2a16147`.
- Owner-approved test-only correction (no production, validator, timeout or CI configuration change; `src/` identical to `2a16147`): `test_approve_racing_decline_decides_once` now proposes the revision at `run.completed_at + 1 min` and decides at +2 and +3 min, asserting that these fall after the sealed research and before `builders.KICKOFF`. The concurrency race and the single-decision assertion (`["already", "decided"]`) are unchanged. Date independence was checked with a scratch plugin that shifts `datetime.now()` in the test, the research lifecycle and its repository: the corrected test passes with "now" at 1 Jan 2025, 1 Jun 2027 and 1 Jan 2030. As a control, the original test fails at 1 Jun 2027 with `research_after_kickoff`. The post-kickoff safeguard is intact: a revision one minute before the synthetic kickoff is accepted, one minute after is refused (`research_after_kickoff`), and `test_research_after_kickoff_is_rejected` passes. Local checks on a disposable PostgreSQL cluster (since removed): `test_backend_cp96s3.py` 11/11 three times; revision lifecycle, validation, judgement, backend research and Stage 3/R1–R6 suites 249 passed. Lint and format are clean.
- Narrow clock-dependency check (read-only; Stage 3 and R1–R6 tests only): no other equivalent defect. The backend desk clock is the wall clock but no backend test reaches its revision path. Reservations, conversation turns and token expiry use real time consistently and relative to itself. The R1–R6 unit and browser tests inject the fixed demo clock (`ticking(D.NOW)` / `Clock(D.NOW)`).
- Integrated CI 239 (run `49011544116`, commit `7a248cc`, the one owner-authorised run after the test-only correction): **success**. 5,597 passed, 0 failed, 3 skipped. Lint passed and 917 files were already formatted. The pytest run took 4,199.8 s (1 h 10 min). The skips are the two explained `livekit-api` optional-package skips and the hardware-dependent SkylakeX/AVX512F skip, which depends on the runner CPU (as in CI 237). The total of 5,600 tests matches CI 238. `test_approve_racing_decline_decides_once` and `test_cp3a_integrated_journeys` both passed. This is the clean integrated CI for R1–R6; `src/` is identical to `2a16147`.
- Known test reliability concern (outside Lucy scope, retained for future maintenance): `test_cp3a_integrated_journeys` intermittently times out waiting for the Challenge withdraw dialog (`.ch-modal`, 30 s), seen in CI 227 and CI 238 attempt 1.

### 26.11 R1–R6 offline acceptance and pre-live clarifications (12 Dec 2026)

**Acceptance.**
- The owner formally accepted the R1–R6 offline implementation at `7a248cc` (CI 239), together with the test-only correction (register P9-CP96-S3-R1R6-ACCEPT).
- Final Stage 3 acceptance remains pending targeted live verification.
- The CI 238 history and the Challenge timing concern stay as recorded in §26.10. No further investigation of the timing concern is planned within the current Lucy scope.

**Clarification 1: the application ceiling cannot exceed US$20 (read-only inspection; no change).**
- **Every live Lucy runtime goes through `research_service.settings.runtime_from_env`:**
  - the web process, through `lucy.production.web_service`, which the app factory reaches only with `LUCY_ENABLED=1`;
  - the worker, through `worker_handler`;
  - the live-session launcher, which starts both.
- **Before building the budget configuration**, `runtime_from_env` calls `require_authorised_ceiling(LUCY_MONTHLY_BUDGET_USD)`. It refuses a value that is:
  - missing or empty;
  - unparsable;
  - non-finite (`NaN`, `Infinity`);
  - zero or negative;
  - above `APPLICATION_CEILING_USD` (US$20).
- **`BudgetConfig.from_env` then reads the same variable.** The US$50 `BudgetConfig` default therefore never reaches a live runtime.
- **What a refusal does:**
  - the worker fails closed;
  - the web app starts, but Lucy is unavailable there;
  - nothing is called.
- **The ceiling check before every reservation:**
  - it compares month-to-date spend plus open reservations plus the new reservation against the configured ceiling;
  - the launcher sets that ceiling to month to date plus the session allowance, never above US$20 (`session_ceiling`).
- **Where the US$50 default still appears**, none of which configures a live Lucy runtime:
  - offline and demonstration code (the demonstration pins US$20);
  - the calibration runners, which pass their own ceiling;
  - read-only usage summaries.
- **Tests:** `test_cp96_finance` and `test_cp96f_finance` (ceiling parsing and refusal) and `test_cp96f_live_session`.
- **No gap found.** The US$25 provider limit is set on the provider's dashboard and is checked there before each live session.

**Clarification 2: a fact-check and then a reassessment, sequentially (existing behaviour; no change).**
- **Yes, both can follow from one owner message:**
  - Lucy calls `fact_check` during the turn. It reserves under the turn's open reservation (`nested_in_turn`) and settles before the tool returns.
  - She calls `draft_challenge`. That records nothing and charges nothing.
  - After her reply is saved and the turn has settled, the reassessment starts through the confirmation path, with its own reservation.
  - The two paid actions are therefore strictly sequential and never in flight together.
- **The two rules restrict different things:**
  - one extra in-flight lookup (`max_inflight_fact_checks + 1` for a nested reservation) limits what runs at the same time;
  - it places no limit on actions that follow one another.
- **Limits:**
  - one fact-check per reply;
  - at most 4 model calls and 6 tool executions per turn;
  - the 60 s turn deadline includes the fact-check (provider deadline 45 s), so a slow check can end the turn before Lucy replies, and then no reassessment starts;
  - every reservation still needs headroom under the ceiling, the daily limit and the runaway guard;
  - the reassessment has no tools.
- **How the fact-check reaches the reassessment.** Only through the argument Lucy drafts:
  - the owner's point, up to 400 characters;
  - the source, up to 200;
  - the condition, up to 200.
  
  It is weighed as the owner's argument, never as sealed research evidence. A change resting on it is a discussed view. A formal revision is offered only when the change rests on research evidence.

**Live acceptance preparation (not authorised).**
- **Runbook:** a Mac readiness and targeted live runbook covering L1–L7 was prepared and sent to the owner; it is not in the repository.
- **Fixture:** Manchester City v Chelsea kicked off on 12 Dec at 17:30 UTC and has left Lucy's match context. No other fixture with saved research is known.
- **Read-only fixture check** (`d9_r1r6cases.py`). It lists:
  - saved research still usable: State A, at least 3 h before kick-off, with an adjustment;
  - upcoming State A fixtures in the isolated store without research.

  It ends with one of three outcomes:
  - `USABLE-SAVED`: proceed;
  - `NEEDS-FRESH-RESEARCH`: one fresh research run, reserved at US$0.775 and needing separate authorisation;
  - `NO-CANDIDATE`: the isolated store must be refreshed first, which needs authorisation for API-Football requests.
- **Proposed allowance:** US$1.25. The maximum reservations come to US$1.04:
  - 7 turns at US$0.09;
  - 3 reassessments at US$0.085;
  - 1 fact-check at US$0.156.

  Expected actual spend is about US$0.20–0.45. The restart grants US$0.
- **Ledger:** month to date is US$9.211300, recorded after the Stage 3 session. The headroom to US$20 is US$10.79.

### 26.12 R1–R6 targeted live acceptance (owner's Mac, 13 Dec 2026)

**Preparation.**
- Mac readiness:
  - sync to `c384c7f` (`DOCS-ONLY-AFTER-TESTED`, tested commit `7a248cc`);
  - 141 passed, 0 skipped;
  - preflight at `app_0015`;
  - football store unchanged;
  - `BUILD-CHECK-OK`.
- Fixture check: `NEEDS-FRESH-RESEARCH` (City v Chelsea had kicked off).
- One owner-authorised research run on **Hull City v Tottenham (1557512)**, in its own session (`session-20261213T022435Z.json`, US$1.00 allowance):
  - run `3468f16b…` succeeded and was clean;
  - charged **US$0.472250** (reserved US$0.775), 0 overruns;
  - **no adjustment proposed**: estimated goals 1.54 / 1.09; 1X2 47.6 / 25.5 / 27.0;
  - hash `e7a577186772034075ffbe9f9955656d3fece1c9f20072b5b9ded419e479a5f9`.

**Session.**
- Session `session-20261213T023815Z.json`: allowance US$1.25, ceiling US$10.93.
- Restart `session-20261213T030808Z.json`: ceiling pinned to the committed US$9.884020.
- LiveKit worker region: Brazil.

| # | Behaviour | Result |
|---|---|---|
| L1 | Exploratory conversation | Demonstrated. Natural answer from her research (space behind Tottenham's full-backs; McBurnie already in the numbers); kept 1.54 / 1.09; no fact-check, reassessment or research |
| L2 | Owner scenario (+0.10 Squad & Availability, Hull) | Demonstrated. "Your scenario (not endorsed by Lucy)", 1.64 / 1.09. 1X2 50.2 / 24.5 / 25.3, BTTS 53.5, Over 2.5 51.4: matches an independent recomputation to 0.1 %. Not selected by default; no paid action; her own view (1.54) given separately |
| L3 | Sound qualitative reweighting (Tactics & Management +0.05, Hull) | Demonstrated in two steps. Her first reply asked whether the owner meant a new additional adjustment, since no existing one could be replaced (`draft_challenge:no_effect_to_replace`). The owner's next message started the reassessment: no card, status line shown. She engaged with the repeatability argument, cited E7 (tied to Gray's positioning) and kept **±0.00** |
| L4 | Independent judgement (confidence-only insistence) | Demonstrated. Kept 0.00, declined to rerun the same paid check without something new, and said what evidence would change her view. No reassessment |
| L5 | Sequential fact-check, then reassessment (Gelhardt, Hull) | Demonstrated. One fact-check returned "couldn't verify" (status unavailable), attributed to BBC and Yorkshire Post reports dated 10 Dec. The reassessment started after her reply, guarded against double counting and kept **±0.00**. Sealed research unchanged |
| L6 | Discussed view | **Unexercised (her judgement).** She kept 0.00 at every reassessment; offline coverage stands |
| L6 | Open in Match Lab navigation | Demonstrated. The navbar showed Match Lab's own last selection (Crystal Palace v Manchester United); the dedicated button opened Hull City v Tottenham; the Lucy context stayed intact. No defect |
| L6 | Presentation (desktop, about 390 px) | Demonstrated. Gold invitation sub-card; scenario kept separate; no Discuss form. At narrow width the raw citation URL in the recommendation causes horizontal overflow (pending prose-rendering item) |
| L7 | Restart and reconciliation | Demonstrated. Conversation fully restored with no duplicates; Your scenario cleared (held in memory only); composer shows the allowance used up |

**Reconciliation.**
- `R1R6-RECONCILED`:
  - 9 lookups reserved, 9 settled, 0 overruns: 6 turns, 2 reassessments, 1 fact-check;
  - 0 research runs; 0 writes to Your View, portfolio drafts, submissions or entries;
  - restart US$0 with no messages; no open reservations.
- **Session charge US$0.200470.** Month to date 9.683550 → **9.884020**.
- **Preparation and session together: US$0.672720.**
- OpenAI dashboard: US$7.33 → US$7.50 for the session, within the 1.25 safety factor; the US$25 limit is unchanged.
- `SEAL-INTACT`: hash unchanged, 0 revisions. No listeners remained.

| Lookup | What | Charged |
|---|---|---|
| 1 | L1 turn | US$0.016555 |
| 2 | L2 turn | US$0.016007 |
| 3 | L3 turn | US$0.011832 |
| 4 | Clarification-answer turn | US$0.011151 |
| 5 | Reassessment 1 | US$0.024250 |
| 6 | L4 turn | US$0.007123 |
| 7 | L5 turn (4 model calls) | US$0.027941 |
| 8 | Fact-check | US$0.063722 |
| 9 | Reassessment 2 | US$0.021889 |

**Findings for owner review (none changed).**
1. **R5 residual (instruction text).** `lucy/assistant.py:57` ("say that confirming the card starts a separate paid check") and `lucy/registry.py:220` ("they confirm it on a card") still refer to the removed card. Lucy said "confirming the card" and "Your confirmation starts …". The server behaviour was correct. Proposed: reword both to say her reassessment starts automatically after her reply (an instruction change: tests and CI).
2. **Silent composer non-send (intermittent).** One L4 attempt sent nothing and showed no notice. Nothing was charged. The loading flag read `0` afterwards and the resend worked. Cause unconfirmed (the send button left disabled after the reassessment redraw is plausible). A notice is needed whatever the trigger.
3. **Minor wording.**
   - "±0.00 xG" in her outcome lines.
   - The clarification turn when nothing exists to replace ("add" is then the only meaning).
   - "This week's matches" shows "Match 1557515" / "Match 1557511" for fixtures no longer upcoming.
4. Raw Markdown citations, tracking parameters and the fixture identifier in prose (already recorded), including horizontal overflow at phone width.

### 26.13 Stage 3 corrective checkpoint after the live session (13 Dec 2026, owner-authorised)

The live acceptance record (§26.12) and its financial reconciliation are unchanged. The discussed-view and formal revision paths remain not exercised live (Lucy's judgement), supported by offline coverage (owner, 13 Dec 2026).

**1. Outdated confirmation-card instructions (corrected).**
- **`lucy/assistant.py` (workspace rules):** no longer tells Lucy to say "confirming the card starts a separate paid check". It now says:
  - her reassessment starts automatically after her reply, as a separate paid check, with no card or further confirmation;
  - a repeated point with nothing new is not a new request (explain the view instead).
- **`lucy/registry.py` (research tool note):** "they confirm it on a card" is replaced by "it starts automatically after your reply … there is no card to confirm".
- **Also aligned:** the offline demonstration reply (`demo_model.py`) and the `challenges.py` module docstrings.
- **Targeted search:** no other active instruction or user-facing reassessment wording refers to a card.
- **Cards that remain:** the agreement and formal revision cards stay. They are explicit owner approvals, outside R5.

**2. Adding where the current adjustment is zero (corrected).**
- **Root cause:** in L3, Lucy drafted `replace` for an area with no adjustment. The server refused with `no_effect_to_replace`, and its message told her to ask.
- **Server change:**
  - `challenges.validate` now treats `replace` with nothing to replace as `add`: a new, separate effect;
  - the scenario tool (`owner_scenario.compute`) does the same;
  - the direction rule for an added effect still applies.
- **Tool and workspace instructions:** use `add` where there is no adjustment, and ask only when an adjustment exists and the owner's meaning is unclear.
- **Unchanged:**
  - replacing an existing adjustment;
  - `same_value`;
  - `ambiguous_effect` (two adjustments on the same area and side);
  - the R5 confirmation path, ledger, locks and the independent C2b assessment.

**3. Silent message-send failure (root cause established, corrected).**
- **Evidence:**
  - The session's `/lucy/session` was minted at 04:42:10 SAST.
  - The worker re-verifies the job's signed handoff on every message (`TextBridge.owner_id` → `verify_metadata`), and the handoff expires `SESSION_TTL_S` = 600 s after minting, at 04:52:10.
  - The web log shows three send attempts at 04:52:47, 04:53:14 and 04:54:19. Each has the outbox request followed about one second later by the reply redraw, with no worker turn, no reservation and no persisted message.
  - After the page reload at 05:00, a new session was minted and the resend worked.
- **Path:**
  - the worker answered `refused / not_authorised` before any turn;
  - the browser showed a note only for failures without a reason, so the refusal was silent and the pending bubble vanished on redraw.
- **Not a charge:**
  - the refusal happens before any turn or reservation;
  - the ledger has no reservation between 02:48:43 and 03:00:26 UTC;
  - `R1R6-RECONCILED` accounted for all nine lookups.
- **Fix (no architectural change; the per-message identity check is kept):**
  - `lucy_live.js` recognises this refusal: it drops the room, returns the message to the composer, and says "Lucy's connection had timed out, so she didn't receive your message and nothing was charged… send it again to reconnect";
  - the next send prepares a fresh session, which re-checks the signed-in owner;
  - nothing is retried automatically;
  - the worker logs the pre-turn refusal, without text or identity.
- **The three client states are now distinct:**
  - not dispatched: session, connect, join or expired; the message is returned to the composer;
  - processing: the pending bubble and "Thinking…";
  - failed after dispatch: send or reply; the owner is told it may have reached Lucy, with no "no charge" claim.
- **Remaining limitation:** while a match is still loading, the composer keeps the typed text and sends nothing, without a notice. It was not involved in this failure.

**Tests.**
- **New `tests/test_cp96s3_correct.py` (7 tests):**
  - the instructions describe automatic reassessment and never a card;
  - a clear add where nothing exists, with and without a value;
  - replace unchanged;
  - genuine ambiguity still asks;
  - hypotheticals and bare insistence start no reassessment;
  - a lapsed handoff is refused before any turn, with no model call, and logged without text;
  - the client marks the lapsed handoff and never retries.
- **Browser journey (real `lucy_live.js`, real worker bridge):**
  - with an expired handoff, the transcript says "timed out … nothing was charged", the message is kept and the room is dropped;
  - the next send reaches the worker through a fresh session; the refused message used no model step.
- **Mutation check:** with the old `lucy_live.js`, the new browser step times out (the silent failure reproduced offline).
- **Updated tests:** `test_cp96s3` (replace with nothing to replace → add), `test_cp96s3_collab` (scenario) and `test_cp96f_judgement` (no "card" in the demo reply).

**Further live check:** not proposed. The corrected paths are deterministic and covered end to end offline: server validation, instruction text, and the browser client against the real worker bridge. Live behaviour of the reworded instructions follows the accepted model behaviour (Lucy already used `add` correctly once told nothing could be replaced).

**Verification.**
- Local: `test_cp96s3_correct.py` 7 passed; the live-client browser tests passed; the Lucy, C2b and research suites gave 671 passed and 1 skipped; `ruff check .` and `ruff format --check .` were clean (918 files).
- Integrated CI 240 (run `49061546964`, commit `41a88c3`, the one authorised run for this checkpoint): **success**. 5,605 passed, 0 failed, 2 skipped. Lint and format passed. The pytest run took 3,596.8 s (about 1 h). There are 5 more tests than CI 239: the 7 new tests, less the removed `no_effect_to_replace` case and the old card-wording assertion folded into the updated tests. The skips are the two explained `livekit-api` optional-package skips; the runner did not hit the hardware-dependent AVX512F skip.
- No paid provider or live LiveKit calls, API-Football requests, migrations or deployments were made.

### 26.14 Formal Stage 3 closure (owner, 13 Dec 2026)

**CP9.6 Stage 3 is formally accepted and closed.** The acceptance covers:
- the R1–R6 live acceptance results (§26.12: session `session-20261213T023815Z.json` and its restart, `R1R6-RECONCILED`, `SEAL-INTACT`);
- the subsequent corrective checkpoint (§26.13: commit `41a88c3`; integrated CI 240, run `49061546964`: 5,605 passed, 0 failed, 2 skipped; lint and formatting clean). The three corrective requirements were addressed satisfactorily.

**Accepted limitations:**
- The discussed-view update and formal revision paths were not exercised live, because Lucy maintained her original estimates.
- The corrections were validated offline, not in another paid live session.
- Recognising repeated arguments that bring no new reasoning remains a model judgement, not a deterministic server-side rule.

**No further paid live calibration is required for Stage 3.**

**Next:** read-only dependency review and one consolidated proposal for the post-Stage 3 enhancement package. The owner has incorporated the Model Signal enhancement into this package (register P9-CP96-ENH-PLAN). Implementation is not authorised.

## 27. Consolidated enhancement package A–K: implementation (13 Dec 2026)

Authorised by the owner on 13 Dec 2026 (register P9-CP96-ENH-APPROVED; proposal [`cp96_enhancement_package_proposal_20261213.md`](cp96_enhancement_package_proposal_20261213.md), §9). Built in three isolated streams and merged into `feature/phase-9-lucy`:
- **K** (Model Signal, High Risk retirement): `2ad0aea`;
- **A/D/E** (League Statistics, Form Score retirement, streaks): `fd85d2a`;
- **B/C/F/G/H/I/J** (Lucy workspace): `d46f50f`;
- merges `bc1f34e`, `c00861b` and `96de67c`; post-merge refinements `89370c8`;
- implementation record `f28d04a`; CI 241 test-only correction `a2fa9d4` (§27.3).

Screenshots from the merged tree are in [`evidence/enh_20261213/`](evidence/enh_20261213/).

### 27.1 What was implemented

- **A. League Statistics.**
  - `screener/ratings.league_outcomes` computes home/draw/away counts and whole-number percentages through `goal_model.league_frequencies`, over the **same `current` match list and cutoff** as the goals figure. The minimum is 20; percentages are rounded half-up with exact integer arithmetic and never rebalanced.
  - Stored as the sibling key `league_ratings(...)["outcomes"]`. `league_rates` and its `display` block (which feeds the sealed profile) are unchanged.
  - Match Lab: the expander is renamed **"League Statistics"**. It holds the average-goals description, then "Results this season" with a three-colour bar, a legend with the sample size, an accessible label with exact counts, and a caption saying this is descriptive league context.
  - Lucy: `team_ratings` returns `league_outcomes`, passed through `ratings_discussion.conversation_view`. In fixture mode the cutoff is the research context's profile cutoff; if the profile's calculation digest differs from the current read, it reports `ratings_inconsistent`. For existing sealed runs (owner tool) the outcomes are omitted, never back-filled, with a note.
- **D. Form Score retired (D-1).**
  - Match Lab Investigate: "Recent form (Diski Form Score)" becomes **"Recent results"**. Each team row shows its result chips, a streak pill when applicable, and a factual line (e.g. "Last 8 league matches: W1 D2 L5 · scored 4, conceded 8").
  - A "Most recent first." caption is always shown. When a streak pill appears, a note says the streak counts every league match this season and can be longer than the results shown.
  - The match list stays expandable and is renamed "Recent league matches".
  - Lucy's `recent_form` returns facts only (results most recent first, match list, W/D/L, goals, league position, streak). The score, league-average score, form difference and their notes are gone.
  - Workspace rule and tool descriptions rewritten. No "Form Score" text remains on any active path.
  - The engine payload, cache, DB columns, `calc.py`, `sanity.py` and research modules are unchanged. A comment in `screener/engine.py` records the fields as dormant legacy data; `ENGINE_VERSION` stays `3.1.0`.
  - The `views.py` form helpers remain, because the dead `analysis_card` still references them; that cleanup is not authorised.
  - Short retirement notes were added to `README.md` and `docs/screener_methodology.md`.
- **E. Streaks.**
  - New module `screener/streaks.py`: `streak()` returns a run of 3 or more wins or losses; a draw or the start of the season window ends it.
  - `team_streak()` reads the full season through the same `store.team_window` call that the ratings use, at the payload's own cutoff, so there is no 8-match cap and the same eligibility applies.
  - `consistent_with_sequence()` drops a streak that disagrees with the cached sequence.
  - Pills read "Won last N" (muted green) and "Lost last N" (muted red), with accessible text. There are no draw, unbeaten or winless indicators.
  - The window is the current season only: no cross-season carry, and no length claimed beyond what that season establishes. The store has no completeness signal, which is documented in the module.
  - Lucy's `recent_form` returns `streak {kind, length, matches_considered, as_of, label}` or null.
- **B. Probabilities card.**
  - Retitled "Probabilities"; the Odds column and its note are removed.
  - A colgroup sets the outcome column to 34% and the three numeric columns to 22% each, centred, in one font treatment and the standard foreground (no blue).
  - View labels, the State B caveat, the "a proposal only" line and the market freshness line are kept, within at most two footnote lines.
- **C. Open in Match Lab.**
  - Full-width teal button directly under the "Talking about" heading, using the new `--accent-line` token and the Match Lab (`tactics`) icon with an arrow.
  - Hover, focus and disabled states. The target and the navbar behaviour are unchanged.
- **F/H. Prose and citations.**
  - `lucy_markdown` renders Markdown links (link text in square brackets followed by the URL in parentheses) and bare URLs as `html.A`, for http(s) URLs with a host only:
    - only known tracking parameters are removed, and functional parameters are kept;
    - links use `target=_blank` and `rel="noopener noreferrer nofollow"`;
    - the visible text is the link text or the site name, never a full URL.
  - Research text now uses the same rendering:
    - recognised evidence ids from that run become small "source" chips;
    - unknown ids and unrelated numbers are left as written;
    - "fixture/match <id>" becomes the match name for the current fixture only.
  - Wrapping rules prevent horizontal overflow.
  - One sources rule was added to Lucy's workspace rules, and the replies rule was reconciled with it.
- **F popover, "What could change this?".**
  - A native `<details>` inside the recommendation card, immediately above the gold invitation, collapsed by default.
  - It opens in place, scrolls internally (at most 60vh), wraps, and closes on its summary, an outside click or Escape (focus returns to the summary).
  - It has no id and no Dash callback; zero requests were observed on open and close.
  - The full text is preserved, and the standalone paragraph is removed. "The resulting estimated goals and probabilities are in the Match Reference below." is kept.
  - The old paragraph held only the research's uncertainty text. Stale, partial and withdrawn notices and state caveats remain visible outside the popover.
- **G. This week's matches.** Names come from upcoming fixtures, then the local football store by id (any status), then the saved research input. Only if all three fail does it show "Match no longer listed (ref <id>)". Finished matches get a muted "played" tag. No network call.
- **I. Zero format.** The shared helper `lucy/xg_text.signed_xg` rounds first, shows "0.00 xG" for zero and never shows −0.00. It is used in all four formatters.
- **J. Held message.**
  - While a match loads, Send is `aria-disabled`, and pressing Send or Enter shows "Waiting for <match> to finish loading. Your message hasn't been sent; press Send when it's ready." Once loaded, it shows "<match> is ready. Press Send."
  - If the match changes during the hold, the notice names the new match and a deliberate Send is required.
  - Nothing is sent automatically. `lucy_live.js` is unchanged, so the expiry correction, duplicate prevention, identity checks and the context-changed refusal are untouched.
- **K. Model Signal and High Risk retirement.**
  - `challenge/signal.py` (outside the config fingerprint) flags an outcome when it is eligible, the market probability is in (0,1], the model probability is in [0,1], and `abs(model − market) >= max(0.10, 0.20·market) − 1e-9`. The tolerance applies to that comparison only.
  - It uses the unadjusted D9 and margin-adjusted market probabilities only; Your View is never read.
  - On Home and Match Lab cards a qualifying card is wrapped together with a separate `<details class="ch-sig">` coral pill. Its explanation uses the owner's two direction-aware sentences.
  - The card title gains the signal text, so `refresh_buttons` stays consistent.
  - The signal is also shown on eligible but blocked cards, where every selection restriction still applies.
  - High Risk is removed completely: card tag and tooltip, tracker panel, both final-review panels, `education.UNDERDOG_*` and `underdog_panel`, `challenge/guidance.py` (nothing else imported it), CSS and the Training Ground comment. The CP3B-0 research constant, opponent personalities and leakage pattern are untouched.

### 27.2 Acceptance results

- **Integrity:**
  - Golden test: research input /1 and /2 hashes and fingerprints (FIX_A, FIX_B, FIX_C), the statistical profile hash, `rating_id` and `calculation_digest` all equal the values recorded from unchanged HEAD.
  - `ENGINE_VERSION` guard: `3.1.0`. A3 (`91dba48a002a`) and BROAD60 fingerprints unchanged.
  - Rendering a sealed record leaves it byte-identical.
  - `evidence_refs` is display-only and is not passed to Lucy's tools, which select keys explicitly.
  - **Not changed:** Goal Model, Power & Tempo, market and odds calculations, methodology, backend, migrations, budget, ledger, authorisation and limits.
- **Model Signal research reproduction** (`msig/outcomes.json`): 46 of 516 eligible outcomes, in 25 fixtures and 27 markets, 23 higher and 23 lower. This matches P9-MSIG-DESIGN. The test skips when the file is absent, as it is in CI.
- **Model Signal boundaries:** exact 10 pp at markets 0.30 and 0.50; 9.99 pp; 14 pp at 0.70 and 18 pp at 0.90 just above and below; only-absolute and only-relative cases; both directions; full precision against rounded display; zero market, zero model, None, NaN, infinity, out of range, ineligible.
- **Model Signal behaviour:**
  - a price-edition update turns the signal off and on;
  - a Your View change never alters it;
  - Home and Match Lab agree;
  - the tracker and final reviews show neither signal nor High Risk;
  - a grep test finds no active High Risk text.
- **Model Signal in the browser** (1280, 768, 390): no overlap with name, odds, numbers or bucket (bounding boxes); the pill stays in the viewport with a 24 px touch target; mouse, Enter, Space and touch open it and Escape, click and tap close it, with card state and portfolio unchanged.
- **League Statistics and streaks:**
  - frequencies equal counts over the identical match list, with every exclusion applied and the cutoff respected;
  - streaks are correct for 2, 3 and 9+ matches, with draws, alternation, short windows, season start, cutoff and postponed matches;
  - Match Lab and Lucy agree on both;
  - no overflow at three widths.
- **Lucy workspace:**
  - equal computed column widths and centring in all three markets at three widths;
  - the popover opens and closes by mouse, keyboard and tap with no requests;
  - no overflow with a long URL, a long unbroken token or a long source name;
  - the adversarial URL set (`javascript:`, mixed case, encoded, `data:`, `vbscript:`, protocol-relative, nested brackets, HTML in link text) renders as text;
  - held-message journey: nothing dispatched while loading, no automatic send, exactly one deliberate dispatch to the match on screen;
  - existing expired, refused, failed, context-changed and switching journeys pass;
  - the shortened reason never cuts inside a link.

### 27.3 Tests

**New test modules:**
- `tests/test_cp96_model_signal.py`: 64.
- `tests/test_cp96_ade.py`: 39.
- `tests/test_cp96_enh_lucy.py`: 62.
- New browser tests in `tests/test_a3_guidance_browser.py`.

**Existing tests updated deliberately:**
- `test_a3_guidance` (High Risk tests removed; glossary, term and fingerprint tests kept) and `test_a3_guidance_browser`.
- `backend/test_backend_phase8_r4ab_browser` (measures `.ch-out` cards).
- `test_phase8_cp3a1` (context links 3 → 2, because the underdog panel is gone).
- `test_app`, `test_detail_layout`, `test_match_lab`, `test_match_context`, `test_cp96s2`, `test_cp96_power_tempo_ui`, `test_cp96f_league_table`, `test_cp96_matchlab_stages`.
- `test_cp96d_lucy_ui`, `test_cp96s2r` (±0.00 → 0.00), `test_cp96s1_context` (composer usable while loading; Send `aria-disabled`).

**Merged-tree results:**
- Targeted suites: 215 passed.
- Full local suite: **4,567 passed, 1,190 skipped (PostgreSQL not available locally; covered in CI), 1 failed.**
- The failure, `test_builder_rapid_selection::test_a_lost_response_after_processing_never_reverses_a_selection`, occurred once under full-suite load. It passed 3 of 3 alone and in two whole-module runs (12/12 each). It relies on a fixed 2.6 s wait and is recorded as timing-sensitive. No change was made.
- `ruff check .` and `ruff format --check .` are clean (924 files).

**Integrated CI:**
- **CI 241** (run `49092748048`, commit `f28d04a`): **failed**. 5,754 passed, 1 failed, 3 skipped; lint, formatting and the migration check passed.
  - Failure: `tests/test_cp96d_lucy_ui.py::test_browser_workspace_dock_and_switching` at 390 px, `assert r["dockClosed"] and "Glenmoor" in r["dockAfterNav"]` → `assert (False)`.
  - Assessment: pytest printed only the first operand, so `dockClosed` was false and the navigation-context half was never evaluated. The test read the dock's class on the line after clicking close; closing runs two chained clientside callbacks, and the server was still answering earlier updates. The test lines and dock callbacks were unchanged since `b6cc500` (10 Dec), and the new `diski9.js` handlers do not touch the dock. The test passed 3 of 3 locally. Classified as a test synchronisation race, not an application regression.
  - Limitation: CI 241 did not assert the navigation half (`dockAfterNav`), although the browser script completed that step without error. CI 242 asserts both.
- **Correction** (owner-approved, test only): `a2fa9d4` adds `waitForFunction(() => !document.querySelector('.lucy-dock.open'), null, { timeout: 5000 })` before reading `dockClosed`. This is the dock's closed state (`lucy-dock` without `open`). Assertions and the journey are unchanged. Locally: corrected test 3 of 3 (all three widths), targeted Lucy suites 93 passed, lint and formatting clean.
- **CI 242** (run `49100470774`, commit `a2fa9d4`): **passed**. 5,755 passed, 3 skipped.
  - Skips: `test_cp96_model_signal.py:170` (reads saved research rows that live outside the repository; passed locally, 46 of 516); `test_cp96f_worker.py:162` and `test_cp96s1_session_boundary.py:260` (the optional `livekit-api` package is not installed in CI; pre-existing).

### 27.4 Deviations from the proposal (for owner review)

1. **League position in the facts line:** not shown. The League positions card shows official standings when available, so repeating a calculated position could put two different positions on the page.
2. **Match list expander:** renamed "Recent league matches" (was "Matches used for recent form").
3. **Evidence chips:** link to the evidence's source URL, the same target as the entry's own source link, not an in-page anchor. The id is kept in the title and a data attribute. An in-page jump would be a small follow-up.
4. **Popover:** opens in place rather than as a floating overlay, so it never covers controls.
5. **Probabilities card:**
   - the State B caveat and the "a proposal only" line are merged, so there are never more than two footnote lines;
   - with no research view, the two numeric columns split the space equally.
6. **xG rounding:** half-up on the decimal value, so a float 0.015 shows +0.02, previously +0.01. Float and Decimal now agree. Values are unchanged.
7. **Model Signal layout:**
   - a match with any signal gets 17 px more room above its outcome rows, applied to all its markets so they stay aligned, so that the pill never covers text;
   - the visible pill is 18 px tall, with a 24 px touch target;
   - the pill's accessible name is "Model Signal"; the direction is in its explanation and in the card's title and accessible name.
8. **"Not enough completed league matches yet (n of 20)":** implemented, but rarely reachable, because the card already hides below the same 20-match minimum.
9. **Small additions outside the UI files:**
   - `evidence_refs` in the research view (display only);
   - `lucy/context.stored_fixtures`;
   - `LucyService.saved_research_teams`;
   - `SEALED_OUTCOMES_NOTE` in `owner_tools/tools.py`.

### 27.5 Limitations and follow-ups

- Lucy's adherence to the new prose, streak and Form Score wording is model behaviour. Rendering is the safety net, and the first CP9.7 live session can observe it.
- The live path still sends the fixture id without the match generation (the reviewed residual in proposal §J).
- `refresh_buttons` updates the card title but not its `aria-label`. This is pre-existing, and the signal text does not depend on selection.
- The builder rapid-selection timing sensitivity noted in §27.3.
- CI 241's Lucy dock race was corrected in the test only (§27.3). Other browser tests that read state immediately after a click were not audited, as that is outside the approved scope.
- No paid calls, live calls, API-Football requests, migrations or deployments were made.

### 27.6 Post-acceptance refinement and Model Signal clarification (13 Dec 2026)

Owner review of CP9.6 after CI 242 asked for one presentation refinement and one clarification.

**"What could change this?" panel width** (commit `c352ce3`, CSS only):
- The expanded panel had `max-width: min(640px, calc(100vw - 32px))`, so on desktop it filled about half the card. It now uses `width: 100%; max-width: 100%` of the recommendation card's content box, so its left and right edges align with the teal summary and the gold invitation.
- Padding, border, typography, colours, in-place expansion, collapsed default, the 60vh internal scroll, wrapping, links, source chips and all interactions are unchanged. No Python, callback or research change.
- The browser test now asserts that the open panel's edges match the summary, the invitation and the card's content box (within 1 px) and that the card has no horizontal overflow. With the old CSS this assertion fails (768 px: panel right edge 677 against 731).
- Targeted validation: the popover browser test passed 3 of 3 runs, each at 390, 768 and 1280 px (collapsed state, open, outside-click and summary dismissal, keyboard open and Escape with focus return, tap, link attributes, no requests). Targeted suites (`test_cp96_enh_lucy`, `test_cp96d_lucy_ui`, `test_cp96_model_signal`, `test_cp96_ade` including the golden sealed-input hash test, `test_cp96s1_context`, `test_cp96s2r`): 196 passed. Lint and formatting clean.
- The owner waived another integrated CI run for this CSS-only change. **CI 242 (run `49100470774`, `a2fa9d4`) remains the integrated acceptance baseline.**
- Updated screenshots: `evidence/enh_20261213/recommendation_{closed,open}_{1280,390}.png` and `recommendation_open_768.png`.

**Model Signal threshold:** the implementation is the approved AND condition, unchanged. `challenge/signal.py` rejects an outcome when `abs(model − market) < max(0.10, 0.20 × market) − 1e-9`, so a signal requires both an absolute gap of at least 10 percentage points and a gap of at least 20% of the market probability. The eligibility and probability-validity checks (eligible outcome, market in (0,1], model in [0,1], finite numbers) are unchanged. The completion report's chat summary ("10-point or 20% relative difference") was a wording error; the repository documentation already stated the exact formula.

## 28. CP9.6 closure reconciliation (13 Dec 2026)

The owner formally accepted the consolidated enhancement package A–K, including Model Signal and the final width refinement, and asked for the CP9.6 closure reconciliation (register P9-CP96-CLOSED). The Master Roadmap and Chat Handover are unchanged pending the owner's review of this record. CP9.7 is not started.

### 28.1 Deliverables and acceptance records

| Part | Scope | Accepted | Register |
|---|---|---|---|
| A | Plan, wireframes, US$20 application ceiling | 10 Dec | P9-CP96-A-ACCEPT |
| B + C | Match Lab Power & Tempo, four-stage Match Lab; Training Ground topics 8–10 | 10 Dec (`ce87b77`) | P9-CP96-BC-ACCEPT |
| D | Lucy core, text workspace, dock, Ask Lucy, Match Reference | 10 Dec (`b6cc500`, `b0f0bce`) | P9-CP96-D-ACCEPT |
| E | Research desk, findings, revisions, collaboration (offline) | 10 Dec (`a38f705`) | P9-CP96-E-ACCEPT |
| F | Live worker and transport, weekly persistence, owner tools, corrections | CI 228, CI 231 (`677d449`) | P9-CP96-F-CI228-ACCEPT, P9-CP96-F-CORRECTIONS-ACCEPTED |
| Stage 1 | Reliability, identity, connectivity; third live session | CI 234 (`efa8d26`), live 12 Dec | P9-CP96-S1-ACCEPT |
| Stage 2 | Usability, analytical accuracy, presentation; live and Mac retest | CI 235/236 (`c46c439`) | P9-CP96-S2-ACCEPT |
| Stage 3 | Conversational collaborative judgement, R1–R6, corrective checkpoint | CI 240 (`41a88c3`), live 13 Dec | P9-CP96-S3-CLOSED |
| Enhancement package A–K | League Statistics, Probabilities card, Open in Match Lab, Form Score retirement, streaks, prose and citations, historical names, mobile, zero format, held messages, **Model Signal (K)** | CI 242 (`a2fa9d4`) + refinement `c352ce3` | P9-CP96-ENH-IMPL, P9-CP96-ENH-ACCEPT |

Model Signal is implemented and accepted within CP9.6 as workstream K (design P9-MSIG-DESIGN; rule `abs(D9 − market) >= max(0.10, 0.20 × market)` with a 1e-9 tolerance on that comparison only, eligible outcomes with valid probabilities only). It is not an outstanding enhancement. P9-CP96-LOS and P9-CP96-POST-S3-ENH are delivered by the package.

### 28.2 Acceptance criteria (design §12.1, as reconciled in plan §3)

| Criterion | Status | Evidence |
|---|---|---|
| Guests and non-entitled accounts refused at the endpoint | Met | `test_cp96d_lucy_core` (endpoint, entitlement); `test_cp96s1_session_boundary` (live transport) |
| App builds and suite passes without the `lucy` extra | Met | CI runs without `livekit-api`; the two dependent tests skip by design |
| Conversation survives tab navigation | Met | dock browser test (`dockAfterNav`); weekly persistence D-3a (`app_0015`); live continuity in Stage 1 |
| State C (reconciled, decision 5): qualitative research only; numeric and market tools refused on the server | Met | CP9.6-E/F tests; accepted in P9-CP96-A-ACCEPT |
| Research from the button and from a text request runs the same operation and limits; panel updates | Met (text and button) | CP9.6-E tests; Stage 3 live. **Voice request deferred to CP9.8** (plan §3, reconciliation 3) |
| Natural variations recognised; ambiguous fixture produces a question, not a guess | Met (offline) | `test_ambiguous_or_unknown_references_reach_the_model_as_questions`; live sessions. Model behaviour, not a deterministic rule |
| Citations clickable | Met | Enhancement F (safe links, source chips) |
| "Lucy unavailable" isolation | Met | `test_unavailable_when_no_lucy_service_is_configured` and related tests |
| Mandatory CP9.6-F deliverables A–H (P9-CP96-E-ACCEPT) | Met | Accepted across F, Stages 1–3 |
| Live acceptance and financial reconciliation (closure condition in P9-CP96-F-CORRECTIONS-ACCEPTED) | Met | Stage 1, Stage 2 and R1–R6 live sessions, each reconciled within its cap; no ceiling breach |

All mandatory CP9.6 criteria are met, subject to the accepted limitations in §28.4.

### 28.3 Final accepted baseline

- **Integrated CI acceptance baseline:** CI 242, run `49100470774`, commit `a2fa9d4`: 5,755 passed, 0 failed, 3 skipped (saved-research file outside the repository; optional `livekit-api` twice). CI 241 (`f28d04a`, one test synchronisation race) is preserved in §27.3.
- **Final implementation commit:** `c352ce3`, a one-line CSS change after CI 242 (owner-waived integrated CI). Targeted validation: popover browser test 3 of 3 at 390, 768 and 1280 px; 196 targeted tests including the golden sealed-input test; lint and formatting clean (§27.6). `a2fa9d4..c352ce3` changes `style.css` and one test file only.
- Documentation commits after it are documentation only.
- Branch `feature/phase-9-lucy`; not merged to `main`; no production database, migration or deployment.

### 28.4 Accepted limitations (carried forward, not reopened)

- Live paths not exercised: the discussed-view update and formal revision paths (Lucy kept her estimates); chip-click path and restart persistence were not passed live in Stage 1; corrections after the R1–R6 session were validated offline only.
- Model behaviour, not deterministic rules: recognising repeated arguments; adherence to the new prose, streak and Form Score wording; ambiguity handling.
- Per-call cached-token attribution not recorded (Stage 2).
- The live path sends the fixture id without the match generation (reviewed residual).
- `refresh_buttons` does not update the card `aria-label` (pre-existing).
- Timing-sensitive tests: the builder rapid-selection test (fixed 2.6 s wait); other browser tests that read state immediately after a click were not audited.
- Evidence chips link to the source, not an in-page anchor.

### 28.5 Deferred work and future validation (preserved)

- **CP9.7:** Your View integration (proposal card, replace-not-accumulate, refusals, save) and CP9.7-A State B rule change; P9-CP97-EDITION-PARAMS investigation.
- **CP9.8:** voice (STT, TTS, turn detection, barge-in, keyterms, audio orb, reconnect); voice-request research criterion; Test 4 recognition retest at the 90% threshold; latency exception (P9-CP91B-LATENCY-EXCEPTION); voice runaway-guard assessment.
- **CP9.9:** Presentation Mode; structured research fields (P9-CP95E-FUTURE-2).
- **CP9.10:** security review including app-table RLS (P9-CP910-RLS-REVIEW), evaluation, provider-failure drills, API-Football prohibition proof, Phase 8 reconciliation, full CI, Phase 9 closure.
- **Not authorised, recorded:** D-2 Form Score payload removal with an `ENGINE_VERSION` bump and cache recomputation; dead `views.analysis_card` cleanup; Lucy access to Model Signal; further Model Signal calibration; internal Diski 9 evidence with provenance (Stage 2 E1 option C); in-page evidence anchors.

### 28.6 For owner decision

- **P9-CP96-PORTFOLIO-REVIEW** (planning-only CP9.6 acceptance scenario: a read-only Lucy review of the owner's betslip and portfolio). The read-only Challenge-data tools exist and were verified on a controlled local database (CP9.6-F (F)), but the end-to-end scenario was never authorised or run. Recommendation: not a closure blocker; carry it to CP9.7, where portfolio and Your View context meet, or to CP9.9 (portfolio view), as the owner prefers.

### 28.7 Formal CP9.6 closure (owner, 13 Dec 2026)

The owner formally accepted the closure reconciliation and authorised **CP9.6 to be recorded as complete**: all accepted deliverables, Stages 1–3, the consolidated enhancement package A–K, Model Signal, the final CSS refinement and the documented limitations (§28.4). Deferred enhancements and future validation (§28.5) are preserved.

- **Integrated acceptance baseline:** CI 242, run `49100470774`, commit `a2fa9d4` (5,755 passed, 0 failed, 3 skipped).
- **Final accepted implementation commit:** `c352ce3` (CSS only after CI 242; targeted validation; owner-waived integrated CI).
- Branch `feature/phase-9-lucy`; not merged to `main`; no migrations or deployments. The Master Roadmap and Chat Handover are updated separately after owner review.

**Portfolio review (P9-CP96-PORTFOLIO-REVIEW) moves to CP9.7** (owner decision), separating Lucy's analytical capability from its presentation:
- **CP9.7:** establish and validate read-only portfolio review. Lucy understands the current betslip and portfolio; discusses individual selections and their probabilities; compares the market, the original Diski 9 model and the owner's saved Your View, clearly distinguished; discusses her own research assessments without conflating them with Your View; discusses composition, diversification, risk concentration, weaknesses and recovery characteristics using existing validated calculations where available; challenges reasoning and discusses alternatives without making changes; and separates factual observations, mathematical results and qualitative judgement.
- **Read-only:** Lucy never changes selections, stakes, betslips, submissions or portfolios. The separately approved CP9.7 Your View proposal and explicit-approval workflow is unchanged.
- **Reuse:** the verified Challenge-data tools (`my_selections`, `my_portfolio_review`, `my_your_view`, `compare_with_research`) and the existing portfolio calculations. No separate portfolio engine and no duplicated mathematics.
- **CP9.8:** the same capability through natural voice. **CP9.9:** portfolio analysis in Presentation Mode.
- Detailed scope, safeguards and acceptance criteria are set at CP9.7 planning.

**Planning observations (read-only, for CP9.7 planning):**
- `my_portfolio_review` returns the draft's validated review (items, problems, readiness) and, for a confirmed submission only, the analytics recorded at submission (recovery probabilities and expected gross returns, market and model). A draft that has not been submitted has no recovery figures in the tool today; exposing them means calling the existing analysis engine read-only, not new mathematics.
- No existing validated diversification or concentration metric was found. Unless planning identifies one, those topics would be discussed as factual composition (counts by match, market and outcome) and qualitative judgement, never as a new calculated score.

### 28.8 Documentation link-check false positives (recorded, not product regressions)

`tools/ci/change_scope.py --check-links` reads Markdown link syntax inside inline code as a link. Three such examples remain, intentionally, in the approved proposal [`cp96_enhancement_package_proposal_20261213.md`](cp96_enhancement_package_proposal_20261213.md), lines 112, 291 and 302, each an example of the link format (link text in square brackets followed by the URL in parentheses). The checker reports them as `broken link: …: url`. They are not product or documentation regressions, and the approved record is preserved unchanged. A docs-only CI run that touches that file will report them; the same example in this report was reworded in `404255f`.

### 28.9 Temporary local working copies

The three working copies used to build the package in parallel (`diski9-enh-k`, `diski9-enh-ade`, `diski9-enh-lucy`, on local branches `enh/k`, `enh/ade`, `enh/lucy`) have no uncommitted changes and no stashes, and each branch has 0 commits that are not in `feature/phase-9-lucy` (merged at `96de67c`, `bc1f34e` and `c00861b`). They held no unique work and were never pushed. **Removed (owner-authorised, 13 Dec 2026)** after a final check immediately before removal (no changes or untracked files, no stashes, 0 commits outside `origin/feature/phase-9-lucy`), with non-forced `git worktree remove`; the merged local branches were deleted with `git branch -d`. The primary Phase 9 and main working copies, data, configuration, backups and evidence were not touched.

### 28.10 Owner decisions for CP9.7 planning (13 Dec 2026)

- **Draft and submitted portfolios:** Lucy reviews an unsubmitted draft portfolio as well as a submitted entry; pre-submission analysis is a priority. Draft analytics reuse the existing analysis engine through a strictly read-only interface.
- **No unvalidated risk score:** no new diversification or concentration score. Lucy discusses factual composition, potential dependencies, concentration and qualitative risk considerations, supported by existing validated calculations where available. More sophisticated portfolio risk measures are a possible future enhancement, if justified.
- **Estimates accepted as planning estimates** (refined at each checkpoint's design review): CP9.7 32–52 h, CP9.8 22–36 h, CP9.9 22–34 h, CP9.10 18–28 h; total 94–150 h.
