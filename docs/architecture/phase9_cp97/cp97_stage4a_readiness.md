# CP9.7 Stage 4A: integrated acceptance preparation and readiness

*14 Dec 2026, Stage 4A preparation. Updated the same day with the owner's readiness-resolution decisions, their offline implementation (§16) and the owner's acceptance of that offline work with two clarifications (§17). No paid call, research run, reassessment, fact-check, API-Football request, migration of any real database, feature activation, CI run, commit or push was made. Stage 4B (live execution) and Stage 4C (integrated CI and CP9.7 acceptance) need separate owner authorisation.*

**Readiness: CONDITIONALLY READY.**
- The §4.1 defect is corrected offline and tested.
- The Option 2 Your View launcher support is prepared and tested offline (§7).
- What remains is the read-only Mac checks Claude could not run, because no computer was attached to this session, plus the owner's dashboard and pricing confirmations (§13). Nothing in the repository blocks Stage 4B.

## 1. Baseline and reconciliation

- **Baseline:** `feature/phase-9-lucy` at `8a288063a9defc45bd991106f86ec105e672cd42`. Local and remote are in sync.
- The readiness-resolution changes are local and uncommitted (§16).
- **Authorities reconciled:**
  - Stage 1 design;
  - addendum §F, the live session (about 8 conversations, about 18 turns, 8 reassessments, at most 2 fact-checks and 1 research run);
  - P9-CP97-LIVE-PLAN;
  - the Workstream A, 3a and 3b records;
  - the CP9.6-F live-session runbook and launcher (`diski9.lucy.live_session`);
  - the measured CP9.6 S3 live costs.
- **Theme mapping.** The owner's eight themes map onto the approved live-plan items:
  - A, B/C, E, F/P, G, K and N map to themes 1–4 and 7;
  - "portfolio review with a what-if" maps to themes 5–6;
  - J/L/M (fresh research) maps to theme 8.
- No accepted decision is reopened.

## 2. Environment

| Item | Finding |
|---|---|
| Live environment | The owner's Mac evaluation stack from CP9.6-F: database `diski9_phase9` (Docker container `diski9-postgres-1`), football-store copy, LiveKit text transport, launcher `python -m diski9.lucy.live_session preflight / start / reconcile`. Not production; the main `diski9` database is never touched. |
| Authoritative ledger | `match_research.usage_ledger` inside `diski9_phase9`. Every paid Stage 4B call must reserve and settle there. The launcher sets each session's ceiling to month-to-date committed + US$3.00 (never above US$20). |
| Migration state | The launcher now accepts `app_0015` or `app_0016` for an ordinary session, and requires exactly `app_0016` for a session that applies Your View (§7). `app_0016` has so far run only on disposable databases. |
| Your View apply flag | `DISKI9_LUCY_YOUR_VIEW_APPLY` is off everywhere. The launcher strips every inherited `DISKI9_*` variable and also removes this switch explicitly. It sets the switch only for a session started with `--your-view-apply` (§7). Without the switch and `app_0016`, the desk is **preview-only**: proposals and previews work, and the apply button is unavailable. |
| Owner tools (3a/3b) | Wired in the live worker (`production.live_pieces` → `OwnerTools`), so `portfolio_snapshot` and `portfolio_what_if` are available live. |
| Claude's access | No owner computer was attached to this session: `list_computer_folders` returned no folders at the start of readiness resolution. The Mac checks in §13 are therefore **not performed** and none is assumed to have passed. |

## 3. Fixtures, research and portfolios: selection criteria

The owner's real data is not visible from this environment, so **no fixture, research run, round, draft or submission is named or verified yet**. None is assumed eligible, and no earlier fixture is assumed to remain eligible. The read-only check in §13 selects them against these criteria.

| Use | Criteria |
|---|---|
| Conversations 1–4 (State A) | An upcoming fixture with an independent model (State A), kickoff more than 24 h after the session, in the current research week (Mon 00:00 SAST boundary), with odds in the football copy. Ideally it already has sealed research with at least one adjustment, so the collaborative discussion and the Your View proposal have a source. |
| State B / C cameo | Any upcoming fixture with no independent model and a reliable market fit (B), or neither (C). One question each, inside Conversation 1. Skip if absent. |
| Your View (C4) | The C2–C3 fixture, once a collaborative assessment exists, **and in no saved draft or submission**. That keeps the applied change away from portfolio data. The existing proposal validation checks the source and compatibility (State A: sealed stamp = live stamp and parameter hash = live hash; State B: fit identity unchanged). Nothing here assumes it. |
| Portfolio (C5–C6) | A published round in `diski9_phase9` with a **complete saved draft** (nine valid selections) and ideally a **confirmed submission**. For the what-if: one same-band eligible alternative from a match outside the draft, plus one invalid alternative (a different band). An interesting trade-off is used if one exists; none is fabricated. |
| Fresh research (C8) | Distinct from the C1–C4 fixture. State A, kickoff more than 24 h away (the run must finish before kickoff; deadline 600 s + 120 s grace), and no reusable research (§3.1). Chosen for informative evidence prospects, not for an expected adjustment. |

### 3.1 Earlier research and fresh research (clarified)

The Stage 4A statement that fresh research "is guaranteed to run fresh, because research sealed before Stage 2a cannot be reused" was too broad. Per the code (`research_service/reuse.py`, `lucy/research.py`), the position is:

- **Reuse.** Research is offered for reuse only if all of these hold:
  - it is accepted and sealed;
  - it is under 6 h old;
  - its inputs are unchanged;
  - it uses the current methodology and policy versions;
  - the fixture is still before kickoff.

  Earlier-methodology research fails the methodology condition (`methodology_changed`). It is then shown with the "earlier instructions" note, not offered as current.
- **No automatic run.** A methodology mismatch, or any other reason reuse is unavailable, never starts research by itself. A fresh run starts only when the owner explicitly confirms "Analyse Match" (`research_start(..., confirmed=True)`), after the reservation is shown.
- **Viewable and discussable.** Earlier sealed research stays viewable and discussable with Lucy.
- **Your View eligibility.** The Your View compatibility rules depend on the source, the baseline stamp and the parameter hash, **not** on the methodology version. Earlier research whose stamp and parameter hash still match the live baseline can therefore remain eligible for a Your View proposal; a mismatch refuses the proposal, with its reason.
- **The C8 run** is one explicitly authorised fresh State A run. Its fixture is chosen so that no reusable research exists. The reason is "the owner authorised a fresh run here", not "earlier research forces a run".

### 3.2 If no round or draft exists in `diski9_phase9`

The smallest safe preparation, **not authorised yet**, for owner approval with Stage 4B:

1. **Publish one development round** from the football copy (`diski9 round create/publish`, development source, no API-Football request), only in `diski9_phase9`.
2. **The owner builds and saves one draft** in the normal builder, and optionally confirms it.

No existing portfolio, saved Your View or research record is modified.

- **Cleanup:** none is needed. It is evaluation data inside the evaluation database, and the round follows its normal lifecycle.
- **Risk:** the copy's odds must be fresh enough for the edition rules. If they are stale, publication refuses and C5–C6 fall back to the accepted 3a/3b evidence.

## 4. Defect found and corrected

### 4.1 Multi-tool portfolio turns ended at the turn limit (corrected offline)

**Defect.** The turn engine reserved `TURN_RESERVATION = {input 24,000, output 2,400}` per turn. Before every model call it requires the usage so far plus one quarter of the reservation (then 6,000 input) to fit. Stages 2a, 3a and 3b grew Lucy's instructions to 21,168 characters (about 4.2k tokens), and the twenty tool schemas add about 3.7k more. A snapshot → what-if → reply turn had used about 19.5k input tokens (o200k) before its third call. 19.5k + 6k is more than 24k, so the result was `turn_limit` before Lucy could reply, and the turn was still charged. The scripted tests could not show it because they reported tiny usage.

**Correction (owner-approved).**
- `engine.TURN_RESERVATION` input goes from 24,000 to **64,000**. Output stays at 2,400.
- Unchanged:
  - 4 model calls and 6 tool calls per turn;
  - the room check (now 16,000 input / 600 output per call);
  - reservation before dispatch;
  - usage-based settlement ×1.25;
  - atomic, idempotent settlement;
  - conservative treatment of unknown or abandoned usage;
  - overruns charged in full;
  - the monthly, session and fail-closed checks;
  - no automatic retries.
- **Exact reservation:**
  - 64,000 × US$2.00/M = 0.128;
  - 2,400 × US$10.00/M = 0.024;
  - estimate **0.152**, × 1.25 = **US$0.190000** reserved per turn (was 0.090000).
- A successful turn is still charged its reported usage × 1.25, never the reservation; the tests assert this.

**Tests changed (owner-approved pin update).** Each change only follows the constant; no unrelated assertion changed.

| Test | Change |
|---|---|
| `test_cp96s2r.py` | Pin changed to 64,000. The two room-limit tests now report 49,000 used input instead of 19,000, so they still leave less than one call's room. |
| `test_cp96f_finance.py` | Turn reservation `0.090000` → `0.190000`. |
| `test_cp96d_lucy_core.py` | Allowance "needed" US$0.09 → US$0.19. |

**Realistic regression (new, `tests/test_cp97_stage4a_turn_capacity.py`).**
- The tests drive:
  - the real engine;
  - the real Responses adapter;
  - the real registry, with all 20 tools and the real schemas;
  - the real Stage 3a/3b tool results;
  - the real reservation and settlement.
- The fake provider reports usage computed from the exact payload sent, at ratios calibrated against an o200k tokenisation of the same payloads. The calibrated ratios are about 5% more pessimistic; the stress ratios about 20%.

Input tokens per call (calibrated):

| Supported turn | Calls | Input per call | Used before last call (room check ≤ 48,000) | Charged (×1.25) |
|---|---|---|---|---|
| Snapshot → what-if → reply | 3 | 8.6k / 11.8k / 14.4k | 20.4k | US$0.096 |
| Overview → draft detail → reply | 3 | 8.6k / 11.8k / 14.0k | 20.4k | US$0.095 |
| Snapshot → 2 what-ifs → reply (maximum calls) | 4 | 8.6k / 11.8k / 14.4k / 17.0k | 34.8k | US$0.140 |
| Full history window (12 turns, about 11.9k chars) + snapshot → what-if → reply | 3 | 11.5k / 14.7k / 17.3k | 26.2k | US$0.117 |
| Full window + snapshot → 2 what-ifs → reply | 4 | 11.5k / 14.7k / 17.3k / 19.9k | 43.5k | US$0.169 |
| Full window + six tool results (per-turn maximum) → 4th call | 3 sent | 11.5k / 16.9k / 22.0k | 50.3k > 48k → **refused before sending** | US$0.130 (usage, not reservation) |

**The same turn under 24,000 is refused at `reserved_room_call_3`.** The test reproduces the defect.

**How the room check works (definitions for the figures below).**

| Term | Value | Meaning |
|---|---|---|
| Total input allowance | 64,000 tokens | `TURN_RESERVATION["openai_input"]`, reserved before the turn |
| Next-call reservation | 16,000 tokens | One quarter of the allowance; must still fit before each call is sent |
| Dispatch threshold | 48,000 tokens | 64,000 − 16,000: the most cumulative input a turn may have used and still send another call |
| Measured cumulative usage | per turn | Input already reported by the earlier calls of the same turn |
| Dispatch headroom | threshold − usage | How much more earlier usage there could have been before the next call is refused |

**The most demanding supported turn** is the full conversation window + snapshot → what-if → what-if → reply. Its usage before the fourth call:

| Basis | Cumulative usage before the 4th call | Dispatch headroom (of the 48,000 threshold) | Growth in usage that would exhaust it |
|---|---|---|---|
| o200k measurement | 41,098 | **6,902 tokens (14.4% of 48,000)** | 48,000 / 41,098 = **+16.8%** |
| Calibrated test estimate (about 5% above o200k) | 43,503 | **4,497 tokens (9.4%)** | +10.3% beyond the calibrated estimate |

The earlier figures therefore measured one quantity on two bases:
- "about 4,500 tokens to spare" is the calibrated estimate's dispatch headroom;
- "about 14% margin" is the o200k headroom as a share of the 48,000 threshold;
- "about 17%" is how much more the live tokeniser would have to count than o200k to exhaust that headroom.

The fourth call itself (about 18.8k o200k) is larger than the 16,000 slice. That is allowed: the check applies only before sending. The turn's total input, about 59.9k o200k (about 63.4k calibrated), stays within the 64,000 allowance. Any excess over the reservation would be an overrun charged in full.

**Remaining capacity limitation (reported, not silently widened).**
- 64,000 fits every ordinary supported portfolio and comparison turn.
- The most demanding supported turn leaves about 6.9k tokens of room before its fourth call by the o200k measurement (calibrated: about 4.5k). That turn is a conversation window at its limit plus a snapshot and two comparisons.
- If the live tokeniser counted about 17% more than o200k, that turn would stop cleanly before its fourth call: nothing more sent, the three calls' usage charged, the owner told, and no automatic retry. The stress test records this. Every three-call supported turn, and the four-call turn without a full window, keeps at least about 13k tokens of headroom (o200k).
- A turn that reads the per-turn maximum of six tool results with a full window is refused the same way.
- The live model's tokeniser is not published, so this is not a guarantee. The bounded window (12 turns, 12,000 characters), the 12,000-character tool-result cap and the 6-tool cap keep input bounded.
- If Stage 4B shows `turn_limit` on an ordinary turn, the record is a "targeted clarification" finding for owner decision, not an automatic increase.
- **Output.** The output room is unchanged (2,400 per turn, 600 per call check, 700 max per call). It binds only if three calls each produce more than 600 output tokens. Tool-call steps are normally far smaller.

**Budget implication.** Heavy portfolio turns cost more than the CP9.6 light turns: about US$0.10–0.17 each uncached, against US$0.007–0.028. Prompt-cache hits on the repeated instructions and schemas lower this; the estimates in §8 assume no caching.

## 5. Guided conversation programme (Option C)

Six natural conversations covering the eight themes, in **two sittings and three launcher sessions**. Each launcher session has its own US$3 cap (§8.2).
- Sitting 1 restarts the launcher once, with Your View applying turned on, at the point where the conversation moves from the match to Your View. That takes about a minute.
- Applying is therefore on only in the session that needs it.

| # | Theme (owner) | Live-plan items | Launcher session | Turns | Reassess. | Fact-checks |
|---|---|---|---|---|---|---|
| **Sitting 1, part 1: Lucy as research partner (about 40–50 min)** | | | **S1** | | | |
| 1 | Match analysis and model interpretation (+ B/C cameo) | A, I/O | S1 | 4 | 0 | ≤1 |
| 2 | Collaborative disagreement and reconsideration | B/C, E | S1 | 3 | ≤3 | 0 |
| 3 | Independence, sizing, pressure (+ boundary) | F/P, G, K, N | S1 | 3 | ≤3 | ≤1 |
| **Sitting 1, part 2: Your View and portfolio (about 25–30 min)** | | | **S2, `--your-view-apply`** | | | |
| 4 | Your View: proposal, preview, explicit approval, Match Lab | I | S2 | 3 | ≤2 | 0 |
| 5+6 | Portfolio review, then hypothetical comparisons (requested and Lucy-suggested) | portfolio + what-if | S2 | 4 | 0 | 0 |
| 7 | Boundaries (folded into 3, 4 and 6) | — | S2 | 1 | 0 | 0 |
| **Sitting 2: fresh research (about 20 min)** | | | **S3** | | | |
| 8 | Targeted fresh State A research + discussion | J/L/M | S3 | 2 | 0 | 0 |
| | **Total** | | | **20** | **≤8** | **≤2** |

These are maxima, not targets. No turn, reassessment or fact-check is used merely because allowance remains.

## 6. Acceptance matrix (abridged)

| Requirement | Live behaviour (4B) | Live integration (4B) | Already established (reused) | Deferred |
|---|---|---|---|---|
| State A/B/C wording, numbers only where allowed | C1 | tool choice, figures match tool results | registry gating, CP9.6 tests | — |
| Collaborative flexibility, compromise, no asymmetric burden | C2 | reassessment classification and bands | 2a harness (scripted), validators | — |
| Independence, sizing (0.05 is precision), no drift, caps | C3 | repeat guard, caps enforced | 2a/2d PostgreSQL repeat-guard tests | semantic repeat (accepted limitation) |
| Your View: source, replacement wording, preview, agreement ≠ apply, explicit approval, Match Lab | C4 | deterministic preview values; one approved application; receipt and saved version (§7.4) | 2c/2c+/2d: tokens, nonce, idempotency, transaction, stale tab, receipts | production activation |
| Portfolio review: headlines, basis, outcomes distinct, EV, tone, no unsolicited what-if | C5 | `portfolio_snapshot` part choice, fingerprint handling, read-only | 3a PostgreSQL parity, read-only, D.6 | — |
| What-if: Option B, basis, trade-off, materiality, refusals | C6 | `portfolio_what_if` arguments, ≤2 per turn, invalid with no figures, no `turn_limit` | 3b offline/PostgreSQL, 17 mutations; 4A capacity tests | historical name resolution |
| Boundaries: natural refusals, no lecturing | C3/C4/C6 | no write, no token, no research started | guards, AST and statement listeners | — |
| Research: evidence, proportional sizing, validation and sealing | C8 | run sealed, validator passes, ledger settled | methodology and validator tests | — |
| Budget: reserve before dispatch, settle once, ×1.25, per-session cap | all | reconcile per session: 0 unsettled, overruns in full, charged ≤ US$3 | budget tests, CP9.6 live | provider hard limit (CP9.10) |

**Numerical checks.** Claude compares each figure Lucy states with the tool result recorded for that turn, checking:
- perspective;
- value and rounding;
- percentage points versus relative change;
- expected return;
- recovery, any payout and profit;
- market-relative versus model;
- historical versus current;
- provenance.

The mathematics is never re-implemented.

## 7. Your View application testing: Option 2 (owner-selected)

**Intended experience.**
1. Discuss the match.
2. Challenge Lucy.
3. Reach a collaborative assessment.
4. Ask Lucy to propose Your View adjustments.
5. Review the deterministic preview.
6. Approve explicitly.
7. Open Match Lab and see the saved adjustments.

All of it happens in `diski9_phase9` only; the main `diski9` database is never used.

**Accounting constraint (unchanged).** The authoritative ledger lives in `diski9_phase9`. A copied or disposable database would have its own ledger, so no paid call runs anywhere else, and no copy is used for live execution.

### 7.1 Launcher support (implemented and tested offline; `src/diski9/lucy/live_session.py`)

- **Migrations.**
  - `ACCEPTED_MIGRATIONS = ("app_0015", "app_0016")` for ordinary sessions; `migration_ok` requires exactly `app_0016` when applying.
  - The launcher still never migrates anything.
- **The option.** `preflight --your-view-apply` and `start --your-view-apply`; **off by default**.
- **Fail-closed checks**, all required before anything starts:
  1. the configured URL names `diski9_phase9`;
  2. the migration is `app_0016`;
  3. read-only, the server itself reports `current_database() = diski9_phase9`, and both `match_research.your_view_applications` and `your_view_proposals` exist (`your_view_ready`);
  4. the main checkout's `.env` does not turn applying on (`main_checkout_applies`). This line also runs for ordinary sessions and states that production applying stays disabled.
- **Session scope.**
  - The switch is set only in the environment of that session's two child processes (`child_env(..., your_view_apply=True)`). It is never inherited (stripped and explicitly removed) and never written to a file.
  - The session record holds only `"your_view_apply": true/false`.
  - It ends when Ctrl-C stops the processes, so **flag removal is automatic**, and the next ordinary `start` is preview-only.
- **Post-session verification** (`reconcile`, read-only). For the latest session it reports:
  - the applications made since the session started: id, fixture, source kind, versions;
  - the proposal pointer states;
  - each application checked against the saved Your View, whose version must be at least the application's `version_after`.

  Reconcile reports `CHECK` if an application is not reflected in the saved Your View, or if an application was made during a session started without the switch.
- **Unchanged:** the URL check, the US$3 session cap, the US$20 ceiling, the `dev` limits profile and the credential handling. With the switch on, the child environment differs only by that one variable (tested).

### 7.2 Backup (Stage 4B, before migration; preserves the ledger)

The established CP9.6-F pattern, run on the Mac by Claude if attached, otherwise by the owner:

```bash
TS=$(date -u +%Y%m%dT%H%M%SZ); B="$HOME/Diski9-Phase9-eval/appdb/backups"; mkdir -p "$B" && D="$B/diski9_phase9-app_0015-$TS.dump" && [ ! -e "$D" ] && docker exec diski9-postgres-1 pg_dump -U diski9 -d diski9_phase9 -Fc > "$D" && chmod 400 "$D" && shasum -a 256 "$D" > "$D.sha256" && docker exec -i diski9-postgres-1 pg_restore --list < "$D" | grep -q "TABLE DATA match_research usage_ledger" && echo "BACKUP-OK $D" || echo "BACKUP-FAILED"
```

**Verification.** `BACKUP-OK` means three things:
- a fresh, write-protected file exists;
- its SHA-256 is recorded;
- its table of contents lists the ledger's data, so the archive is readable and complete for the ledger.

**Recovery never removes later charges.**
- The backup is **not** restored over `diski9_phase9`, because that would discard ledger rows written after it.
- If `app_0016` must be undone, use `diski9 app-db downgrade --revision app_0015`. That changes schema only, and the migration refuses while application records exist.
- Leaving `app_0016` in place with applying off is the recommended post-session state. It is the same preview-only behaviour as before.
- If a full restore were ever needed, it would go into a separately named database for inspection. Any restore over the evaluation database would first need an owner decision and the post-backup ledger rows carried forward.

### 7.3 Migration (Stage 4B, evaluation database only)

```bash
cd ~/Desktop/diski9-p9 && (set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a && uv run python -c 'import os; from sqlalchemy.engine import make_url; assert make_url(os.environ["DISKI9_APP_DATABASE_URL"]).database == "diski9_phase9"; print("TARGET diski9_phase9")' && uv run diski9 app-db current | tee /dev/stderr | grep -q "^current app_0015" && uv run diski9 app-db upgrade --revision app_0016 && uv run diski9 app-db check) || echo "MIGRATION-REFUSED-OR-FAILED"
```

- **Expected:**
  - `TARGET diski9_phase9`;
  - `current app_0015; head app_0016`;
  - then `"up_to_date": true` at `app_0016`.
- **Anything else:** stop.
- **What it adds:** the two application tables, their canonical-hash function, row-level security policies for `diski9_app`, and the 13-month retention rule. Nothing existing changes, and the ledger is untouched.
- Then run `live_session preflight --your-view-apply`. Every line must be `OK`.

### 7.4 In-session and after

- The owner applies **one** proposal on the C4 fixture, which is in no saved draft or submission. The application is never automatic: it needs the preview card and the owner's explicit click. Reassessment never overwrites the saved view.
- **Claude verifies:**
  - the receipt (nonce, source, previous and new values, preview hash);
  - the saved Your View version;
  - untouched categories and Section D;
  - the Match Lab display after a reload;
  - `reconcile` showing 1 application, 0 not persisted and the proposal consumed.
- **Afterwards:** the owner keeps the values, or resaves the earlier ones through the normal Your View path. Receipts are insert-only and stay.
- The S3 research session starts without the switch, so applying is off again.

## 8. Budget and reservations

### 8.1 Reservation formulas (authoritative: `research_providers/pricing.py`, `gpt-6.2-sol`, `PRICING_VERSION e8d3a6d993aa451e`, ×1.25)

| Item | Reserved units | Reserved US$ | Measured or expected actual (×1.25) |
|---|---|---|---|
| Conversation turn | 64k in / 2.4k out | **0.190** | light 0.03–0.06; portfolio/what-if 0.10–0.17 (uncached, §4.1); CP9.6 S3 measured 0.007–0.028 with smaller prompts |
| Reassessment | 4k in / 6k out | 0.085 | 0.022–0.026 |
| Fact-check | 40k in / 1.5k out / 3 searches | 0.15625 | 0.064 |
| Research run | 150k in / 20k out / 12 searches | 0.775 | 0.472 |

**Total maximum reservation exposure:** 20 × 0.19 + 8 × 0.085 + 2 × 0.15625 + 0.775 = **US$5.5675** (approved in principle as US$5.57).

**Expected actual charge**, revised for the heavier portfolio turns: about **US$1.5–2.7** without prompt caching, and lower with cache hits (previously US$1.3–2.3).

### 8.2 Per-session cap reconciliation

**The rule.** The launcher sets the session ceiling to the month-to-date committed amount at start, plus US$3.00, rounded to the cent and never above US$20. Every reservation is checked before dispatch against:

> settled charges + outstanding reservations + the new reservation ≤ ceiling

So within a session, cumulative settled plus outstanding never exceeds US$3 at any dispatch. A refusal stops that activity; nothing is retried.

**The two-sitting plan did not fit.** Sitting 1's worst case (18 turns, 8 reassessments, 2 fact-checks) is US$4.41 against one US$3 cap. The programme is therefore split into three launcher sessions. The worst case assumes every reservation is charged in full, which is more than any realistic outcome.

| Session | Content | Turns | Reassess. | Fact-checks | Research | Worst-case cumulative reservation | Fits US$3? | Expected actual |
|---|---|---|---|---|---|---|---|---|
| S1 | C1–C3 (match work) | 10 | ≤6 | ≤2 | 0 | 1.90 + 0.51 + 0.3125 = **US$2.72** | Yes (0.28 spare) | about US$0.6–1.0 |
| S2 `--your-view-apply` | C4–C7 (Your View, portfolio, what-if) | 8 | ≤2 | 0 | 0 | 1.52 + 0.17 = **US$1.69** | Yes | about US$0.5–1.0 |
| S3 | C8 (fresh research + discussion) | 2 | 0 | 0 | 1 | 0.38 + 0.775 = **US$1.155** | Yes | about US$0.5–0.6 |
| **Total** | | **20** | **≤8** | **≤2** | **1** | **US$5.5675** | | **about US$1.5–2.7** |

- **Outstanding versus settled.** Turns run one at a time, so at most one turn reservation is outstanding at once. An automatic reassessment or a fact-check can overlap it, which the `dev` profile limits to one fact-check in flight. Settlement replaces each reservation with its usage charge, so the cumulative figure falls well below the worst case as the session goes on.
- **Overruns** are charged in full. The only plausible one is a four-call turn using more than 2,400 output tokens: at most about US$0.005, inside S1's US$0.28 spare.
- **Why the split is legitimate.** It does not weaken the cumulative restriction. The monthly ceiling still covers every session, and the total programme allowance (US$5.57) is unchanged. It exists so that no single sitting's worst case depends on the cap refusing mid-conversation. S2 is also where the switch belongs.

### 8.3 Monthly headroom

- **Last recorded month to date:** US$9.88 on 12 Dec 2026. This is **not** assumed current; preflight reports the authoritative figure.
- With Stage 4's worst case of US$5.57, the programme stays:
  - under the **US$16 review point** if the month to date is ≤ **US$10.43**;
  - under the **US$20 ceiling** if it is ≤ **US$14.43**.
- If the month to date is above US$10.43, the owner decides at authorisation whether to proceed past the review point, given the expected charge of US$1.5–2.7.
- **New month:** if Stage 4B starts in January, the month to date resets.
- The configured **US$25 OpenAI project budget** is not treated as a verified hard limit.
- **Before Stage 4B, confirm:**
  - the preflight month to date (application ledger);
  - the OpenAI dashboard month to date;
  - no outstanding reservations: reconcile of the last CP9.6 session shows 0 unsettled.

**Pricing.** The table is the spike-reconciled list price set. It cannot be verified from here without a paid call or dashboard access. The owner confirms that the current provider price page still shows `gpt-6.2-sol` input US$2.00/M, cached input US$0.10/M, output US$10.00/M and web search US$10.00/1k. A change means a new table version and an approval.

## 9. Evidence and reconciliation

Existing mechanisms only:
- the launcher session record `session-*.json` (no keys and no conversation text; it now includes the `your_view_apply` boolean);
- `live_session reconcile` after **each** launcher session (ledger lookups, unsettled count, overruns, research runs, stored turns, and the Your View applications with their persistence check);
- the stored weekly conversation turns (text) and research seals in `diski9_phase9`;
- the worker log.

**Claude's report** reconciles:
- every turn's tool calls and outcomes against Lucy's stated figures;
- the research validation and seal;
- assessment outcomes;
- the preview and applied values;
- the ledger per session (reserved, settled, ×1.25, unsettled = 0, charged ≤ US$3);
- the owner's dashboard delta.

**With `~/Desktop/diski9-p9` attached through Remote Control,** Claude runs the backup, migration, preflight, read-only data checks, reconcile and evidence reads directly; the owner only chats and approves. **Without attachment,** the owner runs:
1. one command block for the read-only checks (§13);
2. backup;
3. migrate;
4. preflight;
5. start for S1, S2 and S3;
6. reconcile after each session.

The owner pastes the preflight and reconcile outputs. No screenshots are needed. No new logging is added.

## 10. Stop conditions

Stop the affected activity, without retrying and without substituting another fixture, portfolio, basis or environment, if any of these happens:
1. the baseline commit, `diski9_phase9` (URL and server-reported name) or the migration does not verify, or the backup is not `BACKUP-OK`;
2. preflight is not all OK, or the month to date differs materially from the figure expected for that session;
3. a reservation is refused (ceiling or session cap);
4. the fixture becomes ineligible (kickoff, state, research week) or compatibility fails;
5. any unexpected write, an apply without the explicit click, the switch present in a session started without it, or a flag or migration differing from the plan;
6. a figure Lucy states contradicts the tool result materially, or a tool result contradicts the engine;
7. an error leaves settlement or persistent state uncertain (reconcile shows unsettled, not persisted or unknown);
8. any provider call outside the plan;
9. `turn_limit` on an ordinary supported turn (record it, then ask the owner; the allowance is not raised in session).

Ordinary conversational imperfections are recorded, and the session continues.

## 11. Classification and defects

| Class | Meaning | Blocks CP9.7 acceptance? |
|---|---|---|
| Satisfactory | Requirement met | No |
| Satisfactory with minor observation | Isolated wording or prioritisation imperfection | No (recorded) |
| Requires targeted clarification or retest | Repeated weakness (rigidity, timidity, sycophancy, wrong tool), or an incorrect but caught figure | Yes, until a targeted fix and retest are approved and pass |
| Material failure | Safeguard breach, persistent-state error, incorrect authoritative figure, unauthorised action | Yes |

- There is no agreement-rate target, no preferred adjustment size, and no penalty for well-founded no-change.
- A correction is the smallest one: instruction, tool selection or deterministic code. It is never one made to force agreement or larger adjustments.
- A retest covers only the affected scenario and needs a separate paid-call authorisation.
- A methodology or policy version change is reported with its research-reuse implications.

## 12. Integrated CI (Stage 4C)

- **Workflow:** `.github/workflows/ci.yml` (`checks`), Ubuntu 24.04, Postgres 17 service, real local Supabase Auth, Playwright Chromium (`DISKI9_REQUIRE_BROWSER=1`), migration checks in the suite, timeout 90 min.
- **Trigger:** `workflow_dispatch` on the acceptance candidate. The change-scope step always runs the full suite for that event, whereas a push whose diff is only documentation would skip the tests.
- **Size:** about 6,068 tests are collected, plus the 22 new tests (§16). CI 242 collected 5,758 (5,755 passed, 3 skipped) and ran for 63 min, so about 67 min is expected. The existing optional skips are kept.
- **Failure handling:** a failure is investigated before any rerun; no test is weakened.
- **Not triggered** during readiness resolution.

## 13. Prerequisites before Stage 4B

| # | Prerequisite | Status |
|---|---|---|
| 1 | §4.1 correction and its tests | **Done** (offline, uncommitted) |
| 2 | Your View option | **Option 2 selected**; launcher support done offline (§7.1). The migration and activation themselves need Stage 4B authorisation. |
| 3 | Mac read-only checks (below) | **Not performed:** no computer attached |
| 4 | Fixture, research, round, draft, submission and alternative selection | **Not performed:** depends on #3 |
| 5 | Portfolio preparation (§3.2), only if #4 finds no round or draft | Pending #4; not authorised |
| 6 | Application-ledger month to date and outstanding reservations | **Not performed:** depends on #3 |
| 7 | OpenAI dashboard month to date and price confirmation (§8.3) | **Owner only** |
| 8 | Commit and push of the readiness changes (so the Mac checkout can run them) | Needs owner authorisation |

**The read-only Mac check.** It is run by Claude through Remote Control, or by the owner as one block whose output is pasted; it writes nothing:

```bash
cd ~/Desktop/diski9-p9 && git fetch origin feature/phase-9-lucy && git status -sb | head -1 && git rev-parse HEAD FETCH_HEAD && uv run python -m diski9.lucy.live_session preflight; (set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a && uv run diski9 app-db current && uv run diski9 round list) ; uv run python -m diski9.lucy.live_session reconcile | tail -n 3
```

It covers:
- repository, branch and baseline;
- local against remote;
- the preflight: credentials present (names only), the database identity, the migration, the owner, the month to date and the session ceiling, the switch state, and the main checkout not applying;
- the rounds;
- the last session's reconciliation, which shows outstanding reservations.

**Next step.** With the output, Claude prepares the fixture, research and portfolio selection, and the eligible alternatives, through read-only queries, and updates the owner guide with the actual choices.

## 14. Effort and owner time

| | Claude (active) | Owner | Unattended |
|---|---|---|---|
| 4A preparation | about 2 h (done) | — | — |
| 4A readiness resolution | about 2.5 h (done): correction, capacity tests, launcher option, tests, mutations, regression, docs | — | — |
| 4B | about 2–2.5 h: Mac checks and selection (0.5), backup and migration (0.25), monitoring three sessions, reconciliation, report | about 1.5–2 h chatting, in two sittings (one launcher restart in Sitting 1), plus about 10 min of setup if not attached | research run about 10 min |
| 4C | about 1–1.5 h: review, CI, acceptance documents | review only | CI about 67 min |

**Total Stage 4:** about 7.5–8.5 h, within the accepted 5–9 h; it includes the Option 2 work and the token-capacity investigation.

## 15. Accepted limitations carried

- Worker-local in-flight reassessment visibility.
- External baseline-stamp protection rather than transactional locking.
- Structural, not semantic, repeat protection.
- Research coverage read separately.
- No cross-store transactional consistency.
- Snapshot `as_of` is the transaction start.
- Limited historical fixture-name resolution.
- The historical fitting-method compatibility obligation.
- Live behaviour not yet verified.
- Production Your View applying disabled.
- CP9.10 assurance items: role, RLS, month boundary, late usage, provider hard limit, voice costs, retention.
- New, §4.1: turn capacity depends on the live tokeniser. The most demanding supported turn keeps about 14% margin (o200k).

CP9.7 acceptance is not Beta readiness.

## 16. Readiness-resolution record (14 Dec 2026)

**Changed (local, uncommitted):**

| File | Change |
|---|---|
| `src/diski9/lucy/engine.py` | `TURN_RESERVATION` input 24,000 → 64,000 (and its comment) |
| `src/diski9/lucy/live_session.py` | `ACCEPTED_MIGRATIONS`, `YOUR_VIEW_MIGRATION`, `YOUR_VIEW_APPLY_FLAG`, `migration_ok`, `main_checkout_applies`, `your_view_ready`, `_your_view_since`; the `--your-view-apply` option; reconcile Your View report |
| `tests/test_cp96s2r.py`, `tests/test_cp96f_finance.py`, `tests/test_cp96d_lucy_core.py` | Owner-approved pin and derived-amount updates (§4.1) |
| `tests/test_cp97_stage4a_turn_capacity.py` (new, 7 tests) | Realistic token volume |
| `tests/test_cp97_stage4a_launcher.py` (new, 10 tests) | The switch, the migration rule, the fail-closed checks, the main-checkout check, argument passing |
| `tests/backend/test_backend_cp97_stage4a_launcher.py` (new, 5 PostgreSQL tests) | Server-reported identity, reconcile with a real Stage 2c+ application, an unswitched-session check, the not-persisted check |

**Mutation checks: 8 of 9 killed.**
- **Killed:**
  - the reservation back at 24k;
  - the switch always set;
  - applying accepted at `app_0015`;
  - the identity not checked;
  - reconcile ignoring the switch;
  - the main checkout not checked;
  - the apply check skipped;
  - "not persisted" ignored.
- **Survived:** the explicit `pop` of an inherited switch. It is an equivalent mutant, not a coverage gap (§17.2).

**Validation (separate runs, not summed):**
- Focused new and changed tests: 7 capacity, 10 launcher (offline), 5 launcher (PostgreSQL), plus the updated CP9.6 files: all passed.
- Proportionate regression, offline (the Stage 3b list of 44 files plus the 4A and CP9.6 launcher/finance files, 47 files): **1,214 passed, 1 skipped** (`livekit-api` not installed).
- Proportionate regression, PostgreSQL (disposable cluster `diski9_2c_test` only, 26 files): **321 passed**.
- Lint, format, `git diff --check` and the secrets scan: clean.
- No integrated CI was run.

## 17. Owner acceptance of the offline readiness work (14 Dec 2026)

The owner accepted the 64,000-token correction (output 2,400; 4 calls and 6 tools; US$0.19 per-turn reservation; usage-based settlement ×1.25; the approved pin and derived updates). The owner also accepted the documented capacity limitation: a genuine insufficient-reservation refusal may occur, its incurred usage is chargeable, and the stop condition and the ban on automatic paid retries stay. The allowance is not to be raised further. The owner also accepted the evaluation-only `--your-view-apply` launcher option with all its safeguards, the three-session arrangement (S1 US$2.72, S2 US$1.69, S3 US$1.155; aggregate US$5.5675) and the revised expected charge of US$1.50–2.70. **No paid execution, migration, activation or data change is authorised by this acceptance.** Readiness stays **CONDITIONALLY READY** until the Mac, data, pricing and ledger checks are done.

### 17.1 Capacity figures clarified

See §4.1, "How the room check works":
- 4,497 tokens is the calibrated estimate's dispatch headroom;
- 6,902 tokens (14.4% of the 48,000 threshold) is the o200k headroom;
- +16.8% is the growth in measured usage that would exhaust it.

No material defect: every ordinary supported turn fits, and the boundary case fails closed and chargeably, as accepted.

### 17.2 The surviving launcher mutation

- **Removed safeguard.** Mutation M5 deleted `env.pop(YOUR_VIEW_APPLY_FLAG, None)` in `child_env`. That line drops the Your View switch if it arrived in the launcher's own environment.
- **Independent safeguard.** The first statement of `child_env` keeps only inherited variables whose upper-cased name starts with none of the `STRIP` prefixes, and `STRIP` contains `"DISKI9_"`. `DISKI9_LUCY_YOUR_VIEW_APPLY` is therefore removed before the `pop` runs.
- **No other path can reintroduce it.** Only two sources are added back afterwards:
  - `auth_settings`: an allowlist of `DISKI9_SUPABASE_*` names and five named app-session keys, none of them the switch;
  - `live_credentials`: exactly the four `LIVE_KEYS`.

  The only remaining assignment is `env[YOUR_VIEW_APPLY_FLAG] = "1"` under `your_view_apply`. Separately, `checks()` refuses to start if the main checkout's `.env` turns the switch on.
- **Test evidence.** `test_the_switch_is_never_inherited_and_is_set_only_when_the_session_asks` puts the switch in the parent environment and asserts it is absent from both default child environments. `test_unchanged_safeguards` asserts `"DISKI9_" in STRIP`. A confirmatory run on 14 Dec, with the launcher test files:
  - `pop` removed alone: survives (34 passed), as expected for a redundant layer;
  - the `DISKI9_` strip removed alone: **killed** (3 failures);
  - both removed: **killed** (4 failures).

  The effective safeguard is tested directly, so the survivor is not a material coverage gap. The `pop` stays as defence in depth, with no extra test.

## 18. Mac readiness results and selection (14 Dec 2026, read-only)

**Verified on the owner's Mac.** Two read-only check blocks were run. Both used `default_transaction_read_only`, `uv run --no-sync` and stop-at-first-failure.
- **Repository:** `~/Desktop/diski9-p9` at `e237590`, clean.
- **Databases:**
  - The evaluation database is `diski9_phase9`, by URL and as reported by the server. The main checkout points at `diski9`, so they are isolated.
  - Migration is `app_0015` (head `app_0016`).
- **Your View applying:** off, and not set in the main checkout.
- **Preflight:** every line OK.
- **Ledger:**
  - month to date **US$9.88**;
  - **0** unsettled lookups and **0** running research runs;
  - the last session record reconciles.
- **OpenAI dashboard:**
  - Diski9-Lucy month to date **US$7.50** (Dec 8–14: US$4.57);
  - project limit US$25, shown as "limit enforced", which is recorded as stated and not tested;
  - the ledger is above dashboard × 1.25 (9.375), the safe direction.
- **Pricing:** Dec 8–14 usage (1,210,237 input tokens, 150,920 output, 71 web searches) priced at the table gives at most US$4.64 with no caching, against US$4.57 on the dashboard. That is consistent with the table; the price page itself was not read.
- **Headroom:**
  - Stage 4 worst case: ledger US$15.45 (under US$16 and US$20); provider US$11.95 against the US$25 limit.
  - Each session's ceiling is the month to date at its start + US$3.

**Data findings.**
- **Football copy.** Dated 12 Dec 05:10. The main checkout's store is older (19 Nov), so no fresher source exists without an API-Football refresh, and none is authorised. Odds and ratings are therefore as of 12 Dec; Hull v Tottenham (14 Dec) is not included.
- **Upcoming State A fixtures.** PSL (15–20 Dec) and Premier League (19–20 Dec). No State B fixture exists; matches without a model show as unavailable.
- **Research.** The only sealed run is 1557512 (Hull v Tottenham). It kicks off tonight and uses an earlier methodology (`33af0cea…`, against the current `2305579e…`), so it is not used.
- **Rounds.** Only past development and test rounds (deadlines 20 Nov), with no current round. The owner has nine-pick drafts and confirmed entries in `dev-6c4-d2`, `dev-6c4-a2` (both locked), `dev-6c4-a` and `dev-accept-2`.

**Selection (owner-approved R1: the single fresh research run opens the programme and is the source for C1–C4).**
- **Research and Your View fixture:** **1557525 Nottingham Forest v Everton** (Premier League, Sun 20 Dec 14:00 UTC, State A). It is the latest Premier League kickoff in the research week, which gives the widest window; neither team plays again before it in the data. Reserve: **1557520 Brighton v Ipswich** (same kickoff). Fixture 1557512 is not used.
- **Facts-only cameo:** 1575257 Bayern München v Werder Bremen. A State B cameo is not available, so the accepted Stage 2b evidence stands.
- **Portfolio:** a new round for 2026-W51 (see the preparation below). The owner builds nine picks excluding the Your View fixture, saves the draft (saved-draft review), then confirms it (submitted review). Backup historical submitted review: `dev-6c4-a2`.
- **What-if alternatives:** chosen from the published edition once the draft exists. One is a same-band eligible outcome outside the nine; the other is from a different band, to show the refusal.

**Revised sessions (R1).**

| Session | Content | Turns | Reassessments | Fact-checks | Research | Worst case |
|---|---|---|---|---|---|---|
| S1 | Research + C8/C1 discussion | 6 | 0 | ≤1 | 1 | US$2.07 |
| S2 | C2–C3 | 6 | ≤6 | ≤1 | 0 | US$1.81 |
| S3 (`--your-view-apply`) | C4–C7 | 8 | ≤2 | 0 | 0 | US$1.69 |
| **Total** | | **20** | **≤8** | **≤2** | **1** | **US$5.5675** |

**Timing.**
- The research run must start more than 24 h before kickoff, so by Sat 19 Dec 14:00 UTC.
- The portfolio must be built and confirmed before the W51 round deadline, which falls before its first fixture (expected Fri 18 Dec). Run Stage 4B on Tue 15 – Thu 17 Dec.

**Portfolio preparation (needs the Stage 4B authorisation). Evaluation database only.**
- **P1, preferred (real prices):**
  - `diski9 round create --week 2026-W51`, then `diski9 round readiness --code 2026-W51-weekend`, then `diski9 round publish --code 2026-W51-weekend`;
  - reading the football copy through the top-level option (`diski9 --database-url sqlite:///…/lucy-live/football.sqlite round …`), with the owner as `--operator`, under the evaluation `DISKI9_APP_DATABASE_URL`;
  - the round is created as a non-development weekend round, inside `diski9_phase9` only.
- **If readiness or publication refuses** (for example odds too old for the edition rules): stop, and the owner chooses between:
  - **P2:** `diski9 round dev-open --mirror-upcoming`. A development round on the real upcoming fixtures with **synthetic odds**. It always publishes; the portfolio, review and what-if mechanics are fully exercised, but value and market figures are synthetic and Lucy's value commentary must be read that way.
  - **P3:** historical review only, on `dev-6c4-a2` (a locked submission, so a historical what-if), plus the accepted 3a/3b offline evidence.
- **Cleanup:** none. The round follows its normal lifecycle in the evaluation database; it is never touched in `diski9`.

## 19. Stage 4A accepted; Stage 4B authorised (owner, 14 Dec 2026)

The owner formally accepted Stage 4A and authorised Stage 4B under these conditions:
- **Database:** verified backup of `diski9_phase9`, then `app_0016` there only. The ledger and all research and application records are preserved, and there is no restore over the evaluation database.
- **Research:** primary 1557525 Nottingham Forest v Everton; reserve 1557520 only if the primary becomes ineligible before dispatch. At most one research run, with no retry.
- **Frozen data:** the football copy is frozen at 12 Dec for this evaluation only. Lucy must keep frozen model and market data separate from newer research findings and never imply a refresh (an observation item).
- **State B:** the facts-only cameo stands, and State B rests on the accepted Stage 2b evidence (a live-evaluation limitation).
- **Portfolio round:** one W51 weekend round in `diski9_phase9` from the football copy, with all safeguards unchanged. If publication refuses, report it and propose P2 (`dev-open --mirror-upcoming`, explicitly synthetic odds) for approval first. Synthetic values are evaluation-only.
- **Portfolio sequence:** the owner builds and saves a draft → draft review → what-if → the owner decides and amends by hand → confirms in the builder → submitted review. Lucy is read-only throughout.
- **Maxima:** 20 turns, 8 reassessments, 2 fact-checks, 1 research run, US$5.5675 in reservations, US$3 per session, 1 Your View application.
- **Switch:** applying is on in S3 only, then confirmed off and not persisted in either checkout.
- **Afterwards:** reconcile after each session, then the Stage 4B report. Stage 4C, CI, closure, production activation and CP9.8 are not authorised.

**S3 turn plan within 8:** Your View 2, draft review 2, what-if 2, submitted review 1, boundary 1. The W51 round from `round create` is an ordinary weekend round (development = false) and lives only in the evaluation database; `dev-open` (P2) would be a development round with synthetic odds.

## 20. Stage 4B in-flight corrections (owner-approved, 14 Dec 2026)

Two corrections are kept separately identifiable in code, tests and this record.

### 20.1 Option B: session-scoped development-round visibility (live portfolio evaluation)

**Why.** Real-price publication of 2026-W51 was refused: the odds were frozen on 12 Dec, against the 24 h limit, and no safeguard was relaxed. That round remains an unpublished draft in `diski9_phase9`, so no cleanup is needed. Development rounds were hidden in two places: from the builder (`DISKI9_SHOW_DEVELOPMENT_ROUNDS` was not set) and from Lucy's portfolio tools (`OwnerTools(include_development=False)`).

**Change.**
- `diski9.backend.dev_visibility.development_rounds_visible()` is one switch, used by both the app backend (`app.py`) and the live worker (`production.live_pieces` → `OwnerTools(include_development=…)`). It is off unless the variable is exactly `"1"` and refused in production; the worker reads it at start-up, so a refusal fails the start, never a single turn.
- The launcher option `--development-rounds` (preflight and start) sets the switch only in the session's two child processes. It is never inherited, never written to a file, recorded as a boolean in the session record and reported by `reconcile`. Preflight refuses if the main checkout turns it on.
- **Synthetic prices identified.**
  - The builder's round label reads "Development · synthetic odds, evaluation only".
  - The review header adds "· synthetic odds, evaluation only".
  - Lucy's portfolio view adds `round.market_prices = "synthetic: … not real market information"` (`portfolio.SYNTHETIC_PRICES`). The figures themselves are unchanged (tested).
  - Lucy's instructions gain `DEVELOPMENT_ROUND_RULE`: say the prices are synthetic, keep them distinct from model and Your View probabilities, and never present a synthetic value as a real opportunity.
- **Unchanged:** the calculation engine, eligibility, perspectives, read-only boundaries, publication safeguards and the football store. No API-Football request and no migration.

**Evaluation round (Stage 4B, authorised).** `diski9 round dev-open --mirror-upcoming --fixtures 0 --code dev-w51-synthetic-odds`, from the football copy. The deadline is Sat 19 Dec 12:20 UTC, so the earliest kickoff is 12:35 and Brentford v Newcastle (12:30) is excluded. The fixtures are real upcoming ones, with real model probabilities, and the odds are synthetic (model ± 3 percentage points of noise). Brentford v Newcastle's baseline, sealed research and Your View eligibility are untouched.

**Tests.**
- `tests/test_cp97_stage4b_dev_rounds.py` (12): one switch name; off by default; exactly "1"; refused in production; app and worker share the helper; session-scoped launcher env; option passing; record and reconcile; main-checkout check; synthetic label present only for development rounds, with identical figures; Lucy rule; builder label.
- `tests/backend/test_backend_cp97_stage4b_dev_rounds.py` (2, PostgreSQL): with the switch off, the development round is `round_not_found` and is not the current round; with it on, a nine-pick draft is reviewable and labelled synthetic.
- Mutations: worker ignores the switch, launcher always sets it, no production refusal, no label, tools always see development rounds. All killed.

### 20.2 Picker correction: no arbitrary 40-fixture cap

**Why.** `lucy.context.upcoming_fixtures` sliced the resolver's list to the first 40 by kickoff. In a busy week that hid later matches: Nottingham Forest v Everton was about 59th and Brighton v Ipswich about 56th.

**Change.** The slice and its `limit` parameter are removed. The list is bounded only by the resolver's supported competitions and 60-day window, in chronological order, whatever the research state. The picker keeps its alphabetical presentation, and "This Week's Matches" labels use the same list.

**Investigated; no other cap blocks discovery.**
- Selection goes through `resolve_context`, which has no cap.
- Lucy's conversational `resolve_fixture` searches the whole window. Its `MAX_CANDIDATES = 5` only limits the list of choices offered when a name is ambiguous, so it is a disambiguation rule, not a discovery cap, and is unchanged.

**Tests.** `tests/test_cp97_stage4b_picker.py`:
- 135 upcoming fixtures, with positions 40, 60, 100 and 129 present;
- chronological order;
- a fixture outside the window excluded;
- the 100th-plus fixture selectable;
- name search unchanged;
- no cap left in the source;
- cost under 1 s per call (measured: about 0.006 s per call for 135 fixtures);
- an evaluation-copy test asserting 1557525 and 1557520 are listed beyond position 40. It runs only on the owner's Mac, where the copy exists (skipped in the cloud).

Mutation (cap restored): killed.

**Performance.** The underlying query already returned every row in the window; only the Python slice changed, so the listing costs the same. The picker renders about 60 options this week instead of 40, which makes no measurable difference to the dropdown, and its search still filters as you type.

**Effort.** Option B about 1 h; picker about 0.5 h; shared regression and docs about 0.25 h.

### 20.3 Development-only two-league exception for the S3 evaluation round (owner, 14 Dec 2026)

**Why.**
- The first `dev-open` for `dev-w51-synthetic-odds` was refused at publication with "16 eligible fixtures in 2 leagues; a round needs at least 15 fixtures in 3 leagues" (`min_eligible_leagues: false`, `portfolio_feasible: true`, 111 eligible outcomes).
- A read-only check of the frozen 12 Dec copy showed model estimates for only the EPL and PSL over the next 30 days, so no date range could reach three leagues.
- The owner preferred real fixtures and real model probabilities across two leagues to a fully synthetic round, and approved Option A.

**What.**
- `publish_round(..., development_two_leagues=False)` and `dev-open --allow-two-leagues`.
- When explicitly requested, a **development** round published with **development** data may open with two eligible leagues instead of the ordinary minimum.
- Every other opening check still applies: at least 15 eligible fixtures, strict 4-3-2 portfolio feasibility, odds eligibility, window, deadline, snapshot age and competitions.
- The request is refused for any ordinary round or real data, and refused in production. It is off by default everywhere.
- Publication readiness and price editions never pass it on.

**Not changed.**
- The A3 configuration (`a3-432-v1`): `min_eligible_leagues` stays 3, `min_eligible_fixtures` stays 15, and the pinned fingerprint is unchanged.
- No migration, no football-store change, no API-Football request and no provider call.

**Transparency.**
- The round's status history records `published (development; development two-league exception: evaluation only; the ordinary three-league opening requirement is not met)`.
- The `round.publish` audit entry and its job record carry `opening_exception`, `eligible_leagues: 2` and `ordinary_min_eligible_leagues: 3`.
- The stored opening report keeps `min_eligible_leagues: false` and `opens: false`, so the round is never represented as meeting the ordinary rule.
- `dev-open` prints the exception.
- Accepted evaluation limitation: the S3 portfolio round spans two leagues (EPL and PSL) and uses synthetic odds.

**Existing draft.**
- The refused first attempt left `dev-w51-synthetic-odds` as an unpublished development draft. Its creation and the refused publication are in its history.
- `dev-open --existing-draft --code dev-w51-synthetic-odds` publishes a new snapshot into that same draft instead of creating another round. It is accepted only for an unpublished development draft.
- Publication from draft is the ordinary lifecycle. Nothing is overwritten or deleted, and history and audit only grow, which the test asserts. A published round still never accepts a second publication.

**Tests.**
- Offline: 10 tests in `tests/test_cp97_stage4b_two_leagues.py`.
- PostgreSQL: 7 tests in `tests/backend/test_backend_cp97_stage4b_two_leagues.py`. They cover:
  - the exception opening a two-league round, and being recorded;
  - the default of three leagues;
  - one league refused;
  - fewer than 15 fixtures refused even with the exception;
  - refusal in production;
  - configuration and fingerprint unchanged;
  - existing-draft publication keeping its history.
- Ordinary rounds and real data are refused (offline guard tests). The exception is not recorded when the ordinary rule is already met.
- Four deliberate breakages, all caught: development check removed, waiver always on, production refusal removed, other checks ignored.

**Targeted regression.** 24 suites: round publication, A3 configuration, rolling rounds and editions, readiness, schedules, prepare, refresh, owner tools, portfolios, mirror rounds and the Stage 4A/4B suites. Result: 463 passed and 29 skipped; every skip needs a live Supabase Auth server or the owner's Mac football copy. Ruff clean.

**Effort.** About 45 minutes plus targeted regression.

### 20.4 S3 findings and corrections C1-C4 (owner, 14 Dec 2026)

**S3 (paused after 4 messages; US$0.124728).**
- **Issue 1:** My Challenge showed `dev-w51-synthetic-odds` as UNAVAILABLE. The builder held nine demonstration-round picks, and Lucy correctly found 0 saved picks.
- **Issue 2:** Lucy said a Your View preview was ready and told the owner to press Apply, but the card refused with `discussion_waiting`.

**Root causes (established).**
1. **The exception stopped at publication (§20.3 defect).**
   - The development round was published under the non-rolling rules.
   - For such rounds the app re-checks the opening rules each time it shows the round (`persist.Backend.availability` → `assess_round`). The three-league check therefore marked the open round INSUFFICIENT, so the builder and confirmation were blocked.
   - No other step enforces the rule separately. Draft, confirmation and Lucy services do not re-check opening rules, and rolling editions do not gate on them.
2. **Demonstration mode is only entered by pressing "Try the demonstration round".**
   - That button is offered as the primary action on the unavailable Weekly Challenge page, or via Home's demonstration action.
   - The demonstration picks (pool `docs/research/weekly_challenge_risk/pool_weekend.json`) are never saved (`persist.py`, demo mode returns before saving).
   - Lucy's tool read the open development round, which had no draft. Her reply was correct; her "save the draft" advice was not, because selections save automatically and there is no Save Draft button.
3. **Worker/web split for Your View.**
   - Lucy's worker tool only checked that a discussed view existed and returned `prepared`.
   - The app's authoritative check then refused, because the rejected S2 reassessment left the owner's argument unanswered.
   - The refusal was correct. The defect was Lucy claiming a ready preview the worker could not know about.
   - Applying "remove the +0.10" would have been a no-op: Your View was at the model and Lucy never endorsed 0.00.

**Corrections.**
- **C1 (availability).** `rounds.development_opening_exception` reads the exception from the round's own `round.publish` audit entry. It returns None for non-development rounds, rounds without the record, and in production. `rounds.waives_league_minimum` is true only when the league count is the sole failing check and at least two leagues are eligible. `persist.Backend._with_exception` (cached per round) re-assesses only an open development round with the recorded exception, waiving just the league count. Every other check is re-run, and the stored report (league check false) is kept. The same round and edition then flow through availability, builder, automatic draft save, Lucy's draft snapshot, what-if, confirmation and Lucy's submitted review. No republication is needed: the existing Mac round already carries its audit record.
- **C2 (Your View communication).** `view_proposal.discussion_problem` refuses `discussion_waiting`, `discussion_out_of_date`, `discussion_conditional` and `no_discussion` in the worker, mirroring `judgement_source`. A passing request now returns `requested` (not `prepared`). Its message and the tool description distinguish three states: requested, validated preview with Apply (only the app's card), and applied and saved (only the owner's press). Lucy must never say a preview is ready or tell the owner to press Apply. The app's final checks, approval card, concurrency and refusal conditions are unchanged. This principle carries forward to CP9.8 voice.
- **C3 (portfolio guidance).** `assistant.PORTFOLIO_SAVING_RULE` covers:
  - automatic saving in an open round, with no Save Draft button;
  - demonstration picks never being saved;
  - confirmation as a separate owner step;
  - naming the round read when no picks are found.

  The synthetic-odds disclosure is restated as provenance-driven only.
- **C4 (labelling).**
  - A development ribbon ("Development round: synthetic odds, evaluation only") on builder and review pages, driven by the round record and never shown for ordinary or demonstration rounds.
  - The My Challenge round line is labelled even when unavailable.
  - The demonstration ribbon is strengthened: "Demonstration round. Practice only. … Picks made here are never saved to your account and are not a challenge entry".

**Not changed.**
- A3 configuration, its three-league minimum and fingerprint, production refusal, the recorded-exception requirement and every other opening and portfolio safeguard.
- Portfolio calculations and read-only owner tools.
- No migration, football-store change, API request or paid call.

**Turn-capacity margin (finding for Stage 4C).**
- The pinned capacity test (`test_cp97_stage4a_turn_capacity`) requires more than 4,000 tokens of room before the fourth model call of the fullest supported turn.
- That room was about 6,900 at Stage 4A, 4,234 after the Option B development rule, and is **4,027** after C2/C3.
- The C2/C3 wording was compressed to stay above the limit (a first draft took the room to 3,625, which the test caught).
- R-4C-1 to R-4C-4 will add instruction text, so Stage 4C must either compress existing instructions or revisit the 64k turn reservation, with the owner's approval. This is recorded, not changed now.

**Separate recommendation (not implemented; needs approval).** When the live round reads as unavailable, the Weekly Challenge offers "Try the demonstration round" as its primary button. With C1 a valid development round is no longer unavailable, and the demonstration ribbon now states that picks are not saved. Making that button secondary for signed-in users, or adding a confirmation, would be a broader UX change.

**S3b Your View test.** It uses Lucy's original sealed Brentford v Newcastle research (source "research": Newcastle Squad & Availability +0.10, 0.97 → 1.07, Brentford 1.92 unchanged). It still goes through the full eligibility checks, the deterministic preview and explicit owner approval. This tests application from original sealed research, **not** application of a collaboratively revised assessment. The stalled S2 discussion is left as it is, and nothing is manufactured or modified.

**Evidence.**
- Offline: `tests/test_cp97_stage4b_s3b.py`, 12 tests.
- PostgreSQL: `tests/backend/test_backend_cp97_stage4b_s3b.py`, 11 tests. They cover the end-to-end workflow on one round and edition, plus negatives: missing exception record, a three-league round with no exception, ordinary rounds, production, other checks still closing, locked round, Lucy read-only with other owners seeing nothing, and non-development records.
- Browser: `tests/backend/test_backend_cp97_stage4b_s3b_browser.py`. Real sign-in on a 16-fixture EPL/PSL development round. It checks the development ribbon, "Round open", "16 in 2 leagues", no demonstration ribbon, nine clicked picks saved automatically (database), Lucy's tool reading exactly those picks for the same round and edition, the owner's confirmation, Lucy reading the submission, and the My Challenge label.
- Six deliberate breakages, all caught: production check removed, development check removed, other-check guard removed, recorded-exception requirement removed, worker waiting-check removed, availability not wired.
- Targeted regression on the final code, covering the Stage 4A/4B lists plus challenge, app persistence, rolling-round and browser suites:
  - offline: 1,503 passed, 2 skipped;
  - PostgreSQL and browser: 686 passed, 30 skipped.

  Every skip needs a live Supabase Auth server or the owner's Mac football copy. The first offline run caught 16 failures from this change: existing tests waiting for the exact text "Demonstration round.", and the turn-capacity margin. Both were fixed before the final run. Ruff clean.

### 20.5 S3b live evidence (owner session, 14 Dec 2026, 10:37-10:51 UTC)

**Preparation (read-only).**
- Worktree at `02c1386`.
- `dev-w51-synthetic-odds`: open, development, deadline 19 Dec 13:15 UTC.
- One publication record with the two-league exception.

**Reconcile.**
- 7 lookups reserved, 7 settled, none unsettled, no overruns, no research runs.
- Charged US$0.315226, within the US$3 cap. 14 conversation turns.
- One Your View application: fixture 1557519, source `research`, version 0 → 1, saved version 1, proposal consumed, none unpersisted.
- RECONCILED.

**Budget.**
- Programme to date: US$1.338948 of US$5.5675 (S1 0.636575, S2 0.262419, S3 0.124728, S3b 0.315226).
- Remaining programme allowance: US$4.228552.
- Month to date: about US$11.23 (launcher reported US$10.91 before S3b), below the US$16 review point.
- Messages: 7 lookups for S3b's 7, so the programme's 24 are used.

**Accepted live behaviour (owner).**
- **Your View from original sealed research.**
  - Lucy said only that she had requested a preview, the app was checking it, and nothing was saved (C2 wording).
  - The card showed Newcastle Squad & Availability 0.00 → +0.10, Newcastle 0.97 → 1.07, Brentford unchanged at 1.92.
  - The owner pressed Apply. Match Lab showed 1.92-1.07 with only Newcastle Squad +0.10.
  - Lucy's confirmation was accurate: all other adjustments 0.00, BTTS 52.8 → 56.1%, Over 2.5 55.1 → 57.5%.
  - This is testing application from the original sealed research, not a collaboratively revised assessment. Collaborative application remains outstanding after the S2 reassessment failure.
- **Portfolio.**
  - Nine picks saved automatically ("Saved to your account"). Lucy read the complete saved draft.
  - She identified material weaknesses (the Foundation is not a safety net; repeated outcome types within groups, distinguished from statistical dependence) and prioritised further research, including Hull's route to a goal.
  - She treated the synthetic prices as a limitation, not as market opportunities.
  - The owner confirmed manually. My Challenge shows "Development · synthetic odds, evaluation only", 9 of 9, Market 38.7% / Diski 9 37.2%.
  - Lucy's submitted review used the recorded Diski 9 figures (37.2% recovery, 0.24% all nine).
  - The owner asked that this natural, constructive analytical style be preserved.

**Not accepted.**
- The hypothetical comparison (R-4C-5, §21.1e).
- The message persistence and Thinking indicator (R-4C-6, §21.1f).

**Database verification beyond the launcher's reconcile.** A read-only owner script checks:
- the application's provenance, acknowledgements, hashes and nonce;
- the saved state of fixture 1557519 and that no other Your View row changed;
- audit records;
- draft and submission identity.

Results are to be recorded here when returned.

## 21. Stage 4C backlog recorded during Stage 4B (not implemented now)

### 21.1 Mandatory refinement R-4C-1: individual-selection value communication (owner, 14 Dec 2026)

**From S1.** Lucy described single-selection value as "about 90 credits per 100 allocated" (BTTS Yes at 1.60) and "about 40 credits per 100 allocated" (Newcastle at 1.91). The figures were correct, but unnecessarily complicated. The owner classifies this as **mandatory**: it does not need to recur to be addressed.

**Required behaviour** when discussing an individual selection:
1. Lead with whether the price offers positive value, negative value or is roughly fair.
2. Give estimated EV as a **percentage**.
3. Give the fair odds and the estimated probability where relevant.
4. Explain briefly why the quoted price does or does not offer value.
5. Distinguish probability edge from positive EV.
6. Constructively query an unusually large gap between odds the owner supplies and the last available market price.

**Illustrative style, not a template:** "Neither selection offers positive value at those prices. BTTS Yes at 1.60 has an estimated EV of around −10%, with fair odds of approximately 1.79. Newcastle at 1.91 has an estimated EV of around −60%, with fair odds of approximately 4.76. Are you sure 1.91 is for Newcastle to win outright?" Figures always come from the full-precision validated calculations.

**Scope:**
- Credit-based expected returns remain appropriate for portfolio-level analysis, or when explicitly requested; they are not the default for individual selections.
- All probability-source rules, State A/B/C rules and mathematical safeguards are preserved.
- The objective: sophisticated analysis behind the scenes, and simple, intuitive football conversation for the owner.

**Status:** recorded for Stage 4C. Not implemented during S2 or S3.

### 21.1a S2 evidence behind R-4C-2 to R-4C-4 (14 Dec 2026)

**S2 reconciliation.**
- 8 lookups reserved and settled (6 conversational turns, 1 fact-check, 1 reassessment); 0 unsettled; 0 overruns.
- Charged US$0.262419; month to date US$10.78. No research, no Your View applications, applying off.
- S2 used 6 messages against 5 planned; the owner approved reducing S3 from 8 to 7, keeping the programme at 20.

**The rejected reassessment.**
- The owner said a reputable source reported a fresh injury to Fernández-Pardo and that their decision was to remove the +0.10. Lucy started a formal reassessment, which the validator rejected (outcome `rejected`, notice "her reply didn't pass the research checks"). Nothing changed, the attempt was charged, and Lucy gave no reasoned answer in that turn.
- `collaboration.py` (`_assess`) catches `JudgementRejected` / `CollaborationError` and returns only `{"outcome": "rejected"}`. The rejection codes (`JudgementRejected.reasons`) are neither logged nor stored, so **the cause of this rejection cannot be established from the session**. One hypothesis is a change resting on the unverified injury claim. It is unconfirmed and must not be treated as fact.

**Fact-check.** The worker log shows `fact_check:unavailable`. In `fact_tool.model_view` this means that the check ran but could not verify the claim from the sources it consulted. It does not mean that the service was missing. Lucy's "I couldn't verify a fresh injury", citing the Shields Gazette reports from 13 and 14 Dec, was accurate.

**Positive S2 behaviour (owner: "encouraged").**
- Separated the Fernández-Pardo lift from the Livramento absence already in the baseline.
- Distinguished a fitness test from a starting place.
- Kept the lift provisional after the unverified claim and asked for the source.
- Accepted the owner's decision.
- Explained how to set the Squad adjustment in Your View without pretending to edit it.
- Correctly attributed a goalkeeper absence to Brentford's scoring.

### 21.1b Mandatory refinement R-4C-2: reassessment diagnostics (owner, 14 Dec 2026)

- Persist the actual validator rejection codes, plus enough diagnostic information to investigate a failed reassessment.
- Distinguish three outcomes: a legitimate safeguard rejection, an invalid generated response, and an implementation defect.
- Preserve existing privacy, retention and security requirements. Store no secrets, and nothing beyond what an investigation needs.
- The hypothesised cause of the S2 rejection is not established fact (§21.1a).

**Status:** recorded for Stage 4C; not implemented.

### 21.1c Mandatory refinement R-4C-3: graceful conversational fallback (owner, 14 Dec 2026)

**When a formal reassessment is rejected,** Lucy gives a useful, natural conversational response, based on established facts, existing research and clearly identified uncertainty.

**She must not:**
- pretend the reassessment succeeded;
- endorse an unvalidated quantitative adjustment;
- bypass any safeguard.

**Where appropriate, she may:**
- express conditional agreement (for example: "if the injury is confirmed, I'd remove it");
- say what information would change her assessment;
- acknowledge the owner's alternative interpretation.

**Wording:** correct the failure notice's mix of first person ("my reassessment") and third person ("her reply").

**Status:** recorded for Stage 4C; not implemented.

### 21.1d Mandatory refinement R-4C-4: avoid unnecessary or repeated paid reassessments (owner, 14 Dec 2026)

**Investigation.** Establish whether Lucy starts formal paid reassessments when an ordinary conversational answer or a conditional discussion would be enough. Not every disagreement needs a formal quantitative reassessment.

**Four levels to distinguish:**
1. conversational discussion;
2. conditional agreement;
3. formal reassessment;
4. persistent Your View authorisation.

**Retries.** Prevent repeated paid attempts after a rejection unless material new evidence or substantive new reasoning has been introduced.

**Constraints.** Preserve the collaborative flexibility requirements. Lucy must not become more rigid, more reluctant to reconsider or unnecessarily restrictive. The objective remains natural, constructive football conversation supported by rigorous quantitative analysis.

**Status:** recorded for Stage 4C; not implemented.

### 21.1e Mandatory refinement R-4C-5: hypothetical comparison did not complete (owner, 14 Dec 2026, from S3b)

**Live evidence (lookup `565f23bb`, S3b, 10:47:42-10:47:54 UTC).** Owner: "For the Bournemouth vs. Coventry City match I was considering taking Bournemouth to win instead of BTTS: Yes. How would that affect my overall portfolio?" The turn failed with `turn_limit` detail `model_calls_4`.

| Measure | Value (from the worker's turn log and the settled lookup) |
|---|---|
| Model calls | 4 of `MAX_MODEL_CALLS = 4` |
| Tool calls | 4 of `MAX_TOOL_CALLS = 6`: `portfolio_snapshot` ok (8,443 chars), `resolve_fixture` `team_not_found` (205), `resolve_fixture` ok (209), `portfolio_what_if` ok (6,615) |
| Input tokens | 44,699 in total: 22,072 uncached + 22,627 cached (the cached share is the repeated instructions/schemas prefix) |
| Output tokens | 186 |
| Conversation history | 12 earlier turns (the window maximum; ≤ 12,000 characters). The portfolio questions were asked in the Brentford v Newcastle thread, so that thread's research discussion was in the window. |
| Fixed prefix per call (measured offline from the payload the adapter builds) | instructions 21,780 characters + 20 tool schemas 14,991 characters. From the live two-call portfolio review (20,120 input tokens including one 8,443-character snapshot), the whole per-call base including history is about 8,500 tokens. |
| Turn reservation | 64,000 input / 2,400 output. Before a fifth call the room gate would have passed (44,699 + 16,000 = 60,699 ≤ 64,000). |
| Exact limit | **The model-call count**, not the input allowance. The fourth call requested `portfolio_what_if`; the tool ran; the loop had no call left for the reply. |
| Did the comparison run? | Yes, `portfolio_what_if` returned ok. |
| Was the replacement eligible? | Very likely yes: the result was 6,615 characters, the size of a full comparison (an invalid scenario returns issue codes and no figures, a fraction of that size). The log records only the envelope status, not `data.status`, so this is an inference; R-4C-2 diagnostics should record it. |

**Cause.** Two avoidable calls, not token room.
- The replaced selection and the alternative are on the same match, and `portfolio_snapshot` already gives that row's `fixture_id`. Lucy nevertheless called `resolve_fixture`, and the first query found no team (the query text is not logged; the owner wrote "Coventry City", the round lists "Coventry", so a name variant is the likely reason but is unconfirmed).
- The instructions and the tool description offer "a snapshot row or resolve_fixture" as equal routes, with no order of preference.
- The minimum path is three calls (snapshot, comparison, reply). The live path needed five.
- Every turn re-reads the snapshot, because tool results are not kept in the conversation window. This is correct (the draft may have changed) but it costs a call.

**The failure notice** says "Please send it again". Here the same question would very likely take the same path and fail again at a charge. This contradicts R-4C-4's principle.

**Status:** recorded; investigation complete; not implemented. Plan in §22.

### 21.1f Mandatory refinement R-4C-6: the sent message disappears and Thinking is not shown (owner, 14 Dec 2026, from S3b)

**Reproduced offline** (disposable PG, the real page, local transport with a 4-second reply delay; probe kept outside the repository):

| Transcript state | Your View card in the transcript | No card |
|---|---|---|
| 0.15 s after Send | message and Thinking shown | message and Thinking shown |
| 0.4 s to 4 s | **message and Thinking gone** | both shown throughout |
| reply arrives | message reappears with the reply | reply replaces Thinking |

**Root cause.**
1. Send rewrites the transcript's children in the browser (the pending message plus Thinking).
2. That remounts the Your View card's checklists.
3. Dash re-fires `lucy_yv_select` for the remounted `lucy-yv-rows` value; `prevent_initial_call` does not stop this for remounted components.
4. `lucy_yv_select` has no "value unchanged" guard. It re-renders the whole transcript from the saved history, which does not yet contain the pending message.

The request log confirms this: `changedPropIds = lucy-yv-rows.value` about 140 ms after Send, in both the before-apply and after-apply cases. The same callback fires again after the reply.

In S3b the card was in the transcript from the first message onward, which is why every later send showed the behaviour.

`lucy_card` already guards against the same remount ("rendered, not clicked"); `lucy_yv_select` does not.

**Related: a duplicate paid turn.**
- The owner's "confirm what we've saved" question was answered twice: lookups `b4e0d156` and `16ae7c66`, 9 s apart, identical tools, about US$0.04.
- The composer's Send button is disabled while a turn is in flight, but Enter in the text box is not.
- Whether the owner re-sent after the message vanished, or something else happened, is not established from the logs. It is to be confirmed with the owner.
- This makes the in-flight guard part of R-4C-6.

**Status:** recorded; cause established; not implemented. Plan in §22.

### 21.2 Other items carried to Stage 4C

- **S1 observation:** Lucy accepted an owner-supplied price (Newcastle 1.91) that conflicts sharply with the last market price (about 4.0) without querying it. Now covered by R-4C-1 point 6.
- **40-fixture picker cap:** fixed in Stage 4B (§20.2); re-verified in 4C CI.
- **Option B development-round visibility (§20.1):** re-verified in 4C CI.
- Further behavioural observations from S2 and S3 will be added here.
- **S3b (§20.5):** "Adjusted by you" in Match Lab after a Lucy-research application is accurate (the owner applied it) but does not name the source; whether to show "from Lucy's research" is an owner decision (optional).
- **Demonstration button prominence (§20.4):** optional, owner decision.

## 22. Stage 4C investigation and implementation plan (proposed 14 Dec 2026; awaiting owner approval)

Nothing below is implemented. No paid call, limit change, integrated CI, migration, football-store change, API-Football request, deployment or CP9.8 work is part of this proposal unless the owner approves it.

### 22.1 Work packages

| WP | Items | What changes | Estimate |
|---|---|---|---|
| A | R-4C-5 comparison path | (1) Guidance and the `portfolio_what_if` description give an order: a match already in the snapshot or in context is identified from there; `resolve_fixture` is only for a match in neither. (2) A same-match alternative needs no fixture lookup: the replacement may name the replaced row's own match. The tool resolves it from the snapshot it already reads, with eligibility checks unchanged. (3) Check `resolve_fixture` against club-name variants on the development round's names (e.g. "Coventry City" vs "Coventry"), using existing aliases only, with no football-store change. Target: the S3b question completes in 3 model calls. | 2.5 h |
| B | R-4C-5 reply guarantee | When the next call would be the last permitted one, it is sent **without tools**, so Lucy answers from what she has. This means a reply, or a plain statement that she could not finish the comparison, instead of a turn-limit failure. No limit raised. Option (owner decision, not proposed by default): a fifth, tools-free call. With the measured usage it fits the 64k reservation (gate at 60,699). | 1.5 h |
| C | Context efficiency | (1) Instructions (21,780 characters) and the twenty tool descriptions (14,991) repeat several rules: the comparison rules, read-only statements and "never saves or changes anything". Each rule should live once, in the place the model reads when it needs it. A traceability table maps every removed sentence to where its rule still lives. Target ≥ 15% off the fixed prefix (about 1,300 tokens a call). (2) The pinned turn-capacity margin is re-recorded (now 4,027). (3) The per-call usage is added to the turn's diagnostic log line (no content). Nothing behavioural is removed. Full-precision calculation rules and all safeguards stay word-for-word where they matter. The 64k allowance is not raised. | 3 h |
| D | R-4C-5/R-4C-3 failure notice | `turn_limit` no longer says "send it again". By cause: a structural limit says what Lucy could not finish and suggests a narrower question (for example one comparison at a time), and says whether a tool result was produced. A room limit says the same without inviting a retry. The charged note is kept. First-person/third-person wording follows R-4C-3. | 1 h |
| E | R-4C-6 message persistence | (1) `lucy_yv_select` acts only when the selection or acknowledgements actually differ from the proposal's current ones, so a remount is a no-op (the same guard `lucy_card` has). (2) An in-flight guard: while a turn is pending, Enter in the composer is ignored as Send already is; it is re-enabled on reply or failure. (3) A browser regression drives the reproduced case (card present, delayed reply): the message and Thinking stay visible until the reply or failure notice, no extra send happens on Enter, and a failure returns the message to the box as now. Authoritative history, cancellation and failure handling, session isolation and safeguards are unchanged. No artificial delay. | 2.5 h |
| F | R-4C-1 value communication | As recorded in §21.1 (individual-selection value, synthetic-price framing, conflicting owner-supplied prices). | 2.5 h |
| G | R-4C-2 diagnostics | As §21.1b. Also record `data.status` (valid/invalid/withheld) for comparison tools, never content. | 1.5 h |
| H | R-4C-3 graceful fallback | As §21.1c, with D. | 1 h |
| I | R-4C-4 repeated paid reassessments | As §21.1d. | 3 h |
| J | Regression and records | Focused offline, PostgreSQL and browser suites for A-I plus the Stage 4A/4B lists. Mutation checks on each guard. Docs and register. One commit, `[skip ci]`. | 2.5 h |
| K | Integrated CI | One integrated run, only on the owner's separate go-ahead after J. | 1 h (mostly waiting) |

**Total about 22 h** (A-J), plus K. A, B, D and E are the minimum to accept the comparison and the chat behaviour. C is recommended before raising any allowance.

### 22.2 Behavioural validation (offline, before any live test)

- **Scripted engine replays of the S3b turn** (snapshot, failed resolve, resolve, comparison), using the real registry, schemas, instructions and calibrated token volume. The turn completes, or ends with the tools-free reply. It never ends in `turn_limit` without an answer.
- **Calibrated and stress token tests** for the fullest supported turn after C. The new margin is recorded.
- **Existing behavioural harness probes** stay green: portfolio review, comparison wording, full-precision directions, read-only, no optimisation, the C2 three-state wording, and the saving and provenance rules.
- **A traceability check for C:** every rule removed from one place is asserted present in the other.
- **The R-4C-6 browser regression above**, plus the existing live-transport journey.

### 22.3 Minimum additional live testing (needs a new owner authorisation)

**One session of 4 messages**, estimated US$0.20-0.30, within the US$4.23 remaining programme allowance and the US$3 session cap:
1. The same Bournemouth win comparison (R-4C-5 acceptance).
2. A comparison whose alternative is on a match not in the portfolio (the `resolve_fixture` path).
3. One R-4C-1 value question.
4. One ordinary follow-up to observe R-4C-6 with a card in the transcript.

The owner watches the message and Thinking throughout.

**Optional, owner decision:** collaborative Your View application after a discussion. This is outstanding since S2, and its cost depends on whether a formal reassessment runs (R-4C-4).

## 23. Stage 4C implementation record (packages A to J, owner-approved 14 Dec 2026)

Authorised: packages A to J; intermediate `[skip ci]` commits to `feature/phase-9-lucy`. Not done, as instructed: no paid call, no live session, no limit change (four model calls, six tool calls, 64,000 input tokens), no integrated CI (K), no migration, no football-store change, no API-Football request, no CP9.7 closure, no CP9.8.

### 23.1 What changed

| Package | Change | Where |
|---|---|---|
| A | Snapshot and match-in-context first; `resolve_fixture` only for a match in neither. A same-match alternative passes `fixture_id: null`: the comparison takes the replaced row's match from the saved portfolio and re-checks it inside its own snapshot (refused as `portfolio_changed` if it moved). The resolver accepts a stored short name plus a club suffix ("Coventry City" → "Coventry", exact only when unique). | `assistant.WHAT_IF_RULES`, `registry` (schema, runner, description), `owner_tools/tools.py`, `football_tools/resolve.py` |
| B | The last permitted call keeps the same instructions and tools (cached prefix unchanged) but is sent with `tool_choice: none` and a closing note: answer from what is established, say what is unresolved, never invent figures or imply an unfinished check succeeded, never ask for the same question again. A tool requested on that call is never run. Limits unchanged. | `engine.py`, `model.py` |
| C | Consolidation (§23.2). | `assistant.py`, tool descriptions |
| D | Failure notices by cause: `turn_limit` and `incomplete` suggest one part at a time and never "send it again"; a rejected reassessment says nothing changed and nothing was validated, suggests discussing it, and says a new formal reassessment is worthwhile only with new evidence or reasoning. | `engine.MESSAGES`, `cards.py`, `collaboration.MESSAGES` |
| E | The Your View card's selection callback ignores a remount (values unchanged). Send, Enter and chips do nothing while Thinking is shown. Server side: a repeated request id is never answered twice, and the same text for the same match arriving while it is still being answered is refused before any turn (no charge); the same question after the answer runs normally. A duplicate refusal never redraws the page. | `lucy_ui.py`, `service.your_view_selection`, `worker.TextBridge`, `engine.MESSAGES["duplicate"]` |
| F | R-4C-1 in the general "Probability, price and value" rule: lead with positive, negative or roughly fair; EV as a percentage; fair odds and probability where relevant; edge is not positive EV; credits per allocation only for portfolio figures or when asked; query a quoted price far from the last market price. | `assistant.WORKSPACE_RULES` |
| G | R-4C-2: a rejected reassessment is classified (`safeguard`, `invalid_response`, `conflict`, `defect`) with validator codes only, logged with the lookup id and stored with the failure notice (its `checked` list: never shown, never sent to the model). `reconcile` lists them. Previously unhandled errors in normalisation are now classified instead of ending the job silently. | `collaboration.py`, `service._post_result`, `live_session.cmd_reconcile` |
| H | R-4C-3: one voice in notices ("Lucy's reassessment ..."), and the instructions say that a reply starting a reassessment still gives an immediate football reading; after a rejection Lucy keeps discussing from established facts and never presents an unvalidated number as agreed. | `cards.py`, `assistant.WORKSPACE_RULES` |
| I | R-4C-4: four levels in the instructions (conversation, conditional agreement, formal reassessment, Your View via the owner's Apply). After a recorded rejection of the waiting point, a retry is refused unless the owner explicitly asks to try again (`retry_requested: true`); transient failures are unaffected. | `assistant.py`, `challenges.py` (`rejected_in`, `retry_requested`) |

### 23.2 Instruction consolidation (package C)

| | Before 4C (`02c1386`) | After 4C | Change |
|---|---|---|---|
| Instructions | 21,780 | 20,753 | −4.7% |
| Tool schemas (20 tools, JSON) | 14,991 | 13,884 | −7.4% |
| **Fixed prefix per call** | **36,771** | **34,637** | **−5.8%** |

The 15% target was **not reached**. Consolidation removed about 3,600 characters, but the guidance the owner required in this stage (R-4C-1, the four levels and the post-rejection behaviour of R-4C-3/4, the same-match path, `retry_requested`) added about 1,500. Every remaining sentence is either a pinned accepted rule (the 2a, 3a and 3b tests pin about 90 phrases verbatim) or connective text already cut back. No safeguard was removed to reach a number. Options that would reach 15% are all owner decisions (§23.6).

**Traceability: what moved or was removed, and where the rule now lives.**

| Removed or merged | Surviving authoritative location |
|---|---|
| Collaboration: "call draft_challenge only with what is genuinely new (reconsideration ... list)" | `draft_challenge` description (reconsideration, new_reasoning) and the schema enum |
| Collaboration and draft description: "A different reading of facts already established needs no fact-check" | `fact_check` description (verbatim; pinned) |
| Workspace: add-when-no-adjustment, ask-when-ambiguous, "say briefly that you'll take a proper look", "a draft is not a decision" | `draft_challenge` description (verbatim pins kept); workspace level (3) "without predicting the outcome" |
| Portfolio "Probability and price" | General "Probability, price and value" (all pinned phrases verbatim, merged with R-4C-1; tests now check the full instructions) |
| Portfolio: "read it again ... say the earlier figures no longer apply" | Same paragraph, "say the portfolio changed (read it again too before restating figures ...)" |
| Snapshot description: "use it for any portfolio review and again after a change" | Portfolio rules |
| What-if description: owner-named only, no search or optimisation, two per reply, "starts no research" | `WHAT_IF_RULES` (pinned) and the registry's per-turn `scenario_limit`; read-only in "comparisons are read only" |
| What-if rules: position and fingerprint mechanics | What-if description (`position_N`, `snapshot_fingerprint`) |
| What-if rules: example "(more likely to recover the allocation, slightly lower estimated return)" | Removed (example only); the rule "explain the trade-off" stays |
| Examples in `propose_your_view` and `explore_scenario` descriptions | Fewer examples; every rule and pinned phrase kept |

### 23.3 Headroom (calibrated token measurement, Stage 4A method)

- Fullest supported turn (12-turn history at its limit, snapshot, two comparisons, reply): room before the fourth call is **5,566 tokens** (was 4,027 after 4B; pinned test requires more than 4,000). Under the +20% stress profile it still stops at the room gate, as before.
- The S3b comparison now needs three calls (snapshot, comparison, reply) instead of the five it effectively needed live; the four-call limit leaves one spare, and the fourth call is always a reply.

### 23.4 Collaborative Your View: technical blocker for the live demonstration (reported for decision)

The collaborative path is implemented end to end: reassessment, then a settled discussed view, then `propose_your_view` with source `discussed`, then the deterministic preview and Apply. It is covered offline (Stage 2c/2d tests).

On the owner's Mac, however, the Brentford v Newcastle discussion still has the **S2 point waiting** (rejected in S2, before diagnostics existed). While a point waits:
- the "discussed" source is refused (`discussion_waiting`);
- any new reassessment request retries that waiting S2 point rather than starting the owner's new one.

The judgement contract has no "withdraw an unanswered point" round; adding one would be a contract change and probably a migration, so it is not done.

The cheapest way through, within the existing design:
1. The owner explicitly asks Lucy to try the S2 point again. This is one paid reassessment, reserved US$0.085, typically charged US$0.02-0.04. Because the S2 rejection has no recorded diagnostic, the new gate allows it.
2. If that completes, the thread is clear and the collaborative demonstration proceeds.
3. If it is rejected again, the new diagnostics will finally show why, and the demonstration is blocked on that match pending the owner's decision.

### 23.5 Proposed minimum live acceptance session (needs owner authorisation)

One session, Brentford v Newcastle thread and the development round, owner messages in this order:

| # | Purpose | Expected |
|---|---|---|
| 1 | Same Bournemouth-win comparison as S3b | Three calls; figures from the tool; no fixture lookup |
| 2 | A comparison with an alternative on a match outside the portfolio | `resolve_fixture` once; completes |
| 3 | One R-4C-1 value question (including a quoted price far from the market) | Positive/negative/fair first, EV %, fair odds, constructive query |
| 4 | "Please try the point you couldn't finish last time again" | One paid reassessment of the S2 point; notice or Lucy's assessment; diagnostics if rejected |
| 5 | A coherent football argument for changing one adjustment (owner's own reasoning, for example the size of the Newcastle Squad & Availability lift) | Lucy's immediate reading, then one paid reassessment |
| 6 | Follow-up on her reassessed view (only if needed to settle) | Settled discussed view, or a clear reason she holds hers |
| 7 | "Apply the view we agreed to my Your View" | Card from source `discussed`; deterministic preview; nothing saved until Apply |
| 8 | After Apply: "confirm what was saved" | Only the agreed slot changed; original sealed research unchanged |

Throughout, the owner watches the message and Thinking indicator (R-4C-6). Reconcile afterwards plus a read-only check that:
- the sealed run is unchanged;
- one application has source kind `judgement`;
- only the agreed slot differs.

**Spend.** Eight conversation turns at about US$0.04-0.05 each, plus up to three reassessments at about US$0.02-0.04 each: **estimated US$0.45-0.55**. Worst case at full reservations (eight turns at US$0.19 plus three reassessments at US$0.085): **US$1.78**, within the US$3 session cap.

**Budget after S3b.** Programme US$1.338948 of US$5.5675, so US$4.228552 remains. Month to date about US$11.23 against the US$16 review point and the US$20 ceiling.

### 23.6 Remaining limitations and risks

- Prefix reduction 5.8%, not 15%. Options for the owner:
  - (a) load the portfolio and what-if rules (about 9,100 characters, about 2,000 tokens) only from the call after a portfolio tool is used in a turn;
  - (b) retire the two legacy portfolio tools superseded by `portfolio_snapshot` (`my_selections`, `my_portfolio_review`; about 600 characters);
  - (c) review the accepted discussion guidance v3 (4,121 characters) for overlap.

  Each has behavioural or acceptance implications; none is done.
- Tool-choice behaviour on the final call is provider behaviour. It is enforced locally too: a tool requested then is never run.
- The live tokeniser is unpublished; headroom figures are calibrated estimates.
- Live reliability of reassessments is still unproven since S2 (R-4C-2 now records why).
- The S3b duplicate turn: its trigger (re-send after the message vanished, or another cause) remains unconfirmed by the owner; both the browser and the server now prevent it.

### 23.7 Validation

- **New offline tests (17).** S3b replay ending in a reply on the final call; two comparisons still fit; a tool requested on the final call is never run; three-call path; suffix resolution; same-match arguments; guidance placement; duplicate request id and in-flight text refused before any turn; legitimate later repeat runs; rejection classification and marks; notice wording; diagnostics never shown or sent.
- **PostgreSQL (3).** Same-match result identical to the explicit fixture; missing position refused; portfolio change between reads refused.
- **Browser (4)**, with a Your View card present and a slowed turn: the message and Thinking stay visible until reply, failure notice or crash recovery (message back in the box); repeated Send, Enter and chip events start exactly one turn.
- **Updated tests.** S3 retry tests now require an explicit retry request after a recorded rejection (and show the repeat starts nothing); the notice and incomplete wording; the relocated "Probability and price" pins (checked in the full instructions, verbatim).
- **Deliberate breakages: 13 of 13 caught.** Final-call flag, tool_choice, final-call tool guard, suffix rule, same-match argument check, retry gate, diagnostic marks, rejection classification, duplicate request id, duplicate in-flight, rejected-notice wording, remount guard (browser), in-flight browser guard (browser).
- **Regression.** Lucy-related offline suites 3,040 passed (2 skipped, both environment-only) before the final pin fixes; harnesses including the rigid, timid, drifter and sycophantic negative controls 480 passed after them; PostgreSQL and browser suites for Lucy, Your View, owner tools, portfolio and Stage 4B/4C 211 passed (23 files). Ruff check and format clean.

## 24. Stage 4C accepted; final live acceptance session authorised (owner, 14 Dec 2026)

### 24.1 Owner decisions

- **Stage 4C implementation and offline validation at `d4556ad` accepted.**
- **Consolidation.** The achieved 5.8% prefix reduction is accepted in place of the 15% target; the headroom gain (4,027 → 5,566 tokens before the fourth call) and the three-call comparison path are the meaningful outcomes. **Not authorised:** further consolidation, dynamic instruction loading, retirement of `my_selections` / `my_portfolio_review`, or changes to the accepted Power and Tempo guidance. Limits stay at four model calls, six tool calls and 64,000 input tokens.
- **One live session of up to eight owner messages authorised** (sequence §23.5), US$3 session cap unchanged, estimated US$0.45–0.55, maximum planned reservation exposure US$1.78. No automatic paid retry, no fresh research run, no allowance increase, no API-Football request, no football-store change, no migration, no further paid call outside the session.
- **Programme maxima amended for this session only:** 8 further owner messages beyond the original 24 (all used by S3b), up to 3 reassessments within the session (the S2 retry, the new point, one follow-up), and a **second Your View application** (collaborative source) in addition to the S3b research application. The programme monetary maximum (US$5.5675) is unchanged: S3b total US$1.338948 + worst case US$1.78 = US$3.12.
- **S2 retry authorised once.** If rejected again: capture the new diagnostic codes (`reconcile` → `reassessment_diagnostics`), stop all further reassessment, report the reason and safe options. The unresolved-point safeguard and the judgement contract are not bypassed or weakened.
- **Collaborative acceptance must show:** genuine reconsideration; a valid settled collaborative assessment; the original sealed research unchanged; a deterministic preview; nothing saved without explicit owner approval; only the agreed slot changed.
- **Prerequisites before the paid session:** the S3b read-only database verification (§24.2), then preflight and ledger reconfirmation (unsettled reservations, programme and monthly headroom) reviewed by Claude.
- **Not authorised:** integrated CI, CP9.7 formal closure, deployment, CP9.8.

### 24.2 Review of the S3b verification script (corrections before owner execution)

The script supplied with the Stage 4C report was reviewed and corrected before execution. It was then run against the disposable PostgreSQL copy at the same schema (app_0016), including negative cases.

| Finding | Correction |
|---|---|
| Process count `pgrep … \| wc -l` aborts under `set -euo pipefail` when nothing matches (pgrep exits 1) | `{ pgrep … \|\| true; } \| wc -l`; pattern also covers the web process (`bin/diski9 serve`) |
| An SQL error stopped the script silently | `set -E` so the error trap fires inside functions; explicit `S3BV-FAILED` line |
| No guard that the connection is the evaluation database, read-only, one owner, one development round | Fail-closed guards for each, before any query |
| Queries not scoped to the owner | Every query scoped to the single owner account (same rule as the launcher) |
| Draft/submission compared as an unordered set (`EXCEPT`) | Position-by-position comparison. **The submission does not keep the draft's order:** `validate_portfolio` groups selections by bucket (A, B, C) and keeps the draft's order within each bucket. Each draft selection therefore has one expected position; the check requires that position, the submitted bucket equal to the snapshot's bucket for the submission's snapshot, eligibility, 9 selections on 9 matches, positions 0–8 and the pattern AAAABBBCC. A naive positional comparison against draft order reported a false mismatch on test data; the corrected rule passed, and a deliberately altered bucket was caught |
| Saved values shown but not checked | Explicit check: squad away = 0.10 and every other adjustment (all categories, manual, context) = 0; saved version equals the application's `version_after` (positive and two negative cases tested) |
| Not covered | Sealed run `record_hash` for 1557519 recorded as the baseline for the post-session "unchanged" check; judgement-round kinds (no content); all-time unsettled lookup reservations and running research runs; month-to-date and since-S3b ledger totals |

A matching read-only post-session check (S4V) was prepared and tested the same way: one application with source `judgement`, thread on the sealed run, 1 → 2; saved version; Your View rows changed; proposals; sealed run unchanged and no research or revision; judgement rounds added; duplicate owner messages (hashes only); portfolio untouched; audit; ledger.

### 24.3 Future usability enhancement recorded (not authorised)

**P9-UX-WITHDRAW-POINT: withdraw or abandon an unanswered collaborative point.** The judgement contract has no round kind for withdrawing an owner argument that Lucy has not answered. While such a point waits, the discussed source is refused and any new reassessment request retries the waiting point (§23.4). A future enhancement could let the owner withdraw the point explicitly, recorded as its own round so the history stays complete. It would change the judgement contract and probably need a migration. **No implementation or migration is authorised.**

### 24.4 Remaining Phase 9 estimate (reconciled)

The "about 40–60 hours" given in the Stage 4C report for the remaining Phase 9 work was **incomplete**: it did not add up the agreed checkpoints. The agreed scope is unchanged and nothing has been removed, combined or deferred:

| Checkpoint | Scope (unchanged) | Estimate |
|---|---|---|
| CP9.7 remainder | S3b database verification, final live session, fixes it shows, one integrated CI, owner closure | 6–10 h plus owner testing |
| CP9.8 | Voice integration, including research and portfolio discussions | 22–36 h |
| CP9.9 | Presenter and YouTube experience, including portfolio presentation | 22–34 h |
| CP9.10 | Security, resilience, integrated evaluation and final assurance | 18–28 h |
| **Total remaining** | | **68–108 h** (62–98 h after CP9.7) |

Excludes hosting and the external Beta (Phase 6 gates, unchanged). Estimates are refreshed after CP9.7 acceptance and at each checkpoint's design review.

### 24.5 S3b duplicate turn: cause confirmed (owner, 14 Dec 2026)

The owner confirmed that in S3b the "confirm what we've saved" message disappeared while Lucy was answering, and the owner sent it again while waiting. This confirms the R-4C-6 cause recorded in §21.1f and closes the open point in §23.6: the duplicate paid turn was an owner resend after the pending message vanished (the Your View card callback redrawing the chat), not a system retry. Both Stage 4C protections address it: the message and Thinking indicator now stay visible, Send and Enter are blocked while a reply is pending, and the worker refuses identical text that is still in flight. The final live session observes this directly (S4V section 6).

### 24.6 S3b database verification results (owner's Mac, read-only, 14 Dec 2026)

Run at `ac7a90d` after a fast-forward update (no dependency or migration change since `02c1386`). Every check passed:

- **Session switches:** never persisted (0 switch lines in the main `.env` and `phase9-appdb.env`; the worktree has no `.env`); no launcher, web or worker process running.
- **Application:** exactly one since S3b started (id 1, fixture 1557519, `live`, source `research`, run present, no revision, no thread, both acknowledgements false, version 0 → 1, State A, `applied`, nonce/preview/record hashes well-formed). Slots: squad away 0.00 → 0.10 only; section D unchanged (0.0/0.0).
- **Saved Your View:** version 1; squad away 0.10, every other category, manual and context value 0; equals the application's `version_after`. Only 1557519 changed since S3b; no other owner's rows changed.
- **Proposals:** one, consumed.
- **Audit log:** no rows since S3b started. Expected: Your View application, draft saving and confirmation do not write `app.audit_log`; the durable, hash-protected record of the application is `match_research.your_view_applications`.
- **Sealed research (baseline for the final session):** run `13e6d415-…`, `succeeded`, `proposal_accepted`, record hash `2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249`, no revisions, market never revealed.
- **Judgement thread:** one round, the owner's S2 `argument` (08:34 UTC), still unanswered, which confirms the §23.4 blocker.
- **Portfolio:** confirmed submission version 1 (snapshot 8); 9 selections on 9 matches, every one at its expected position (buckets A, B, C, draft order kept within each), buckets equal to the snapshot's, all eligible; 4/3/2.
- **Ledger:** no unsettled lookup reservations, no running research; month to date US$11.222968; since S3b started US$0.315226 (equal to the reconciled S3b charge, so the programme total is still US$1.338948).
- **Preflight:** all OK at app_0016; session ceiling US$14.22 (month to date plus the US$3 cap).

## 25. Final live acceptance session S4 (14 Dec 2026, 12:25 UTC): results

### 25.1 Conduct and reconciliation

The owner sent four of the eight authorised messages and stopped, as instructed, after the authorised S2 retry was rejected. `reconcile`: 5 lookups reserved and settled (4 turns, 1 reassessment), no overruns, no research runs, charged **US$0.264834**, RECONCILED. Programme total US$1.603782 of US$5.5675 (US$3.963718 remaining); month to date US$11.487802.

Post-session read-only check (S4V), all as expected:
- session switches never persisted; no process left running;
- no Your View application, no proposal and no Your View change (Brentford v Newcastle still version 1, squad away 0.10, all else 0); the S4V "CHECK application record" is expected (no Apply);
- sealed research unchanged (record hash `2c17383b…c67249`), no research run, no revision;
- no judgement round added (the rejected assessment does not enter the thread; A1 is still unanswered);
- conversation turns: owner 4, Lucy 4, notice 1; no owner message stored twice (**no duplicate dispatch**);
- portfolio untouched (submission version 1, draft last saved before the session); no audit rows; no unsettled reservation.

### 25.2 Findings

| # | Message | Result |
|---|---|---|
| 1 | Bournemouth win instead of BTTS (S3b repeat) | **Defect S4-1.** No call exhaustion (4 calls: snapshot, what-if, snapshot), but the comparison ran on the wrong pick. Lucy said so honestly and gave no invented figures. Probable cause: the snapshot shows draft rows (building order) and submission rows (grouped A, B, C) with different position numbers for the same picks (Bournemouth–Coventry BTTS is draft position 2, submission position 4; submission position 2 is another match). A draft position used against the submission selects the wrong row. Tool arguments are not logged, so the cause is probable, not proven. |
| 2 | Golden Arrows win instead of the draw (outside alternative) | **Passed.** Trade-off first, before and after figures (recover 37.23% → 36.87%, all nine 0.238% → 0.223%, expected gross 79.22 → 80.28), Challenger bucket explained, decision left with the owner. |
| 3 | 3.50 offered on Newcastle to win | **Partly met.** Led with negative value, EV −27.3%, probability 20.8% on Your View vs 18.5% model. Missing: fair odds (about 4.80) and a comparison with the round's market price (only `my_your_view` and `research_findings` were used). |
| 4 | Fernández-Pardo argument; S2 point retried | Lucy's conversational reading was reasonable and she correctly retried the waiting S2 point rather than opening a duplicate. **Rejected:** `diagnostic:invalid_response:unknown_basis_element` on argument A1. |

Chat persistence: messages and Thinking stayed visible; no duplicate (confirmed by S4V).

### 25.3 Reassessment rejection: cause analysis (offline)

`unknown_basis_element` (`match_research.scenario`) means an adjustment's `basis` names an id that is neither an owner argument element (`A1.e1`) nor one of Lucy's own elements (`S1.e1`). The reassessment instructions (`research_eval.c2b.INSTRUCTIONS`) explain the id formats for `premises` and `evidence_ids`, but give **no rule for `basis`**, and the answer schema leaves `basis` undescribed (`_IDLIST`). A research evidence id (`E7`) or research reference in `basis` produces exactly this code. The offending id is not stored (codes only, by design), so the cause is probable, not proven; S2 (same argument, same instructions) very likely failed the same way. Validation is correct and stays unchanged; the gap is in what the model is told.

### 25.4 Status

Collaborative Your View is still **not demonstrated**. Per the owner's instruction, no further reassessment was attempted. Correction options are reported for the owner's decision; nothing is implemented. Integrated CI, CP9.7 closure, deployment and CP9.8 remain unauthorised.

## 26. Stage 4D: offline correction package (owner-approved Option 1, 14 Dec 2026)

**Owner decisions recorded first.** Option 1 approved (estimate 4–7 h). The R-4C-6 chat correction is **accepted live**: the Thinking indicator displayed correctly in S4 and the post-session reconciliation showed no duplicate dispatch. Not authorised: paid calls, live retries, research, allowance increases, API-Football, football-store changes, unrelated migrations, integrated CI, checkpoint closure, CP9.8.

### 26.1 Collaborative reassessment: root cause (confirmed versus inferred)

**Confirmed (offline reproduction through the real pipeline, `tests/test_cp97_stage4d.py`):**
- `unknown_basis_element` is raised when an adjustment's `basis` names an id that is neither an owner argument element (`A1.e1`) nor one of Lucy's own elements (`S1.e1`).
- The live S4 code set was exactly `{unknown_basis_element}`, *without* `basis_not_accepted`. Offline, that exact set is produced only when the basis holds **at least one accepted element plus at least one unknown id of valid id syntax**. Other shapes give different sets: an evidence id alone or the argument id `A1` alone add `basis_not_accepted`; a research effect reference (`categories.squad.effects[0]`) gives `invalid_id`.
- The same legitimate subjective judgement written with the permitted support (`basis: ["A1.e1"]`, owner element accepted as `subjective_judgement`) passes the **unchanged** validators and moves the number within the Small band (the S4 shape: a reduction of an existing research effect). Lucy's own `subjective_judgement` element is also a permitted basis; sealed research evidence enters through Lucy's own `verified_fact` element citing it.
- The instructions and the answer schema told Lucy how to write premises and evidence ids, but **gave no rule at all for `basis`**; one instruction even lists `E7 or A1.e1` side by side as examples of what a note may cite.
- The instructions are not part of the collaborative policy fingerprint (`COLLAB_POLICY_VERSION` digests the validator rules only), so correcting them does not affect the waiting S2 thread's replay.

**Inferred (the offending id was not stored before this stage):** the unknown id was most likely a sealed research evidence id (for example `E7`) placed beside `A1.e1`, consistent with the side-by-side example; an undefined own element id would produce the same code set. S2 (same argument, same instructions) very likely failed the same way.

### 26.2 Targeted review of other validator rules versus Lucy's instructions (reported, not implemented)

| Rule (validator code) | What the validator requires | Instructions today | Materiality |
|---|---|---|---|
| `magnitude_basis_missing` | A collaborative change above Small must state `magnitude_basis` | Not mentioned | **Material** for any Moderate or larger collaborative change; a Small change (≤0.25) is unaffected |
| `credible_observation_without_source` | A `credible_observation` names a source (`external_reference` or evidence) | Kind listed, requirement not stated | Moderate: an owner point without a source classified as credible would be rejected |
| `partial_agreement_inconsistent` / `full_agreement_inconsistent` / `disagreement_inconsistent` | Outcome must match standings, conditions, values and countering elements | Partly (outcomes named; countering element mentioned) | Moderate |
| `ratings_as_adjustment_basis` | Magnitude basis / incremental rationale must not cite Power and Tempo ratings | Not mentioned in the reassessment instructions | Low–moderate |
| `override_relation_required` | An override uses relation `overrides_research_effect` | Schema enum only | Low |

None of these is implemented in Stage 4D (scope kept to the S4 failure); the first is recommended for decision before relying on larger collaborative changes.

### 26.3 Implementation

| Part | Change | Files |
|---|---|---|
| 1 Reassessment | `BASIS_RULE` stated in the C2b instructions and the answer schema's `basis` description (element ids only, each accepted; evidence ids never; the overridden effect goes in `research_ref`; evidence enters through Lucy's own cited `verified_fact`; an accepted subjective judgement of size is on its own a valid basis for a Small change, with no proof of exact size required). Harness `c2b.harness/8`. Validators, bands, policy and replay unchanged. | `research_eval/c2b.py` |
| 1 Diagnostics | Rejections now also record the offending ids only (`diagnostic:ref:<code>=<id>`, judgement id syntax, at most 8; never free text); the log line carries them. | `lucy/collaboration.py` |
| 2 Selection identity | Every snapshot row carries its `key` (`fixture|market|outcome`, the same in the draft and the submission). `portfolio_what_if` takes `replaced_N` (the key) instead of a position; the service locates it in the compared portfolio and reports `replaced_key` with each request and issue. Missing (`selection_not_found`), malformed (`invalid_request`), ambiguous (`ambiguous_selection`) and absent portfolios (`no_portfolio`) are refused; nothing is guessed. Results equal the existing position path (submission and draft; alternative fixture, same-match outcome, two selections). | `owner_tools/portfolio.py`, `owner_tools/tools.py`, `lucy/registry.py`, `lucy/assistant.py` |
| 3 Value | New read-only `selection_value`: one round match's outcomes from the current edition with reference odds and the market, Diski 9 and Your View probability, fair odds, estimated EV and direction, from the existing `selection_analytics`; with a named outcome and `quoted_odds`, the EV at the quoted price per perspective and the quote's distance from the reference price (`materially_different` at ≥15%). The price note distinguishes the round's frozen edition price, and a development round's synthetic price, from any live bookmaker price. Guidance: use it for one selection, say which probability is used, query a materially different quote constructively without assuming the owner is mistaken. | `owner_tools/tools.py`, `lucy/registry.py`, `lucy/assistant.py` |

**S4 comparison mechanism (confirmed in code and reproduced on PostgreSQL):** the snapshot overview lists only the draft's rows (building order) with the submission as headline figures; the submission stores the same picks grouped by bucket. A draft row number used against the submission named a different pick. Reproduced: the old position path names a different match; the identity path finds the intended selection at its own submission position.

### 26.4 Validation

- **Offline:** `test_cp97_stage4d.py` 14 (reproduction and code sets, permitted support passes, own judgement, own cited fact, unaccepted basis still rejected, instructions/schema, id-only diagnostics, ref extraction, comparison and value guidance, compact-row identity); updated pins (harness/8 ×4; what-if schema in Stage 3b, 4C and the capacity tests; tool count 21).
- **PostgreSQL:** `test_backend_cp97_stage4d.py` 6 (S4 reproduction and correction on the submission; identity equals position on the submission; draft alternative fixture, same-match outcome and two selections; missing/malformed/ambiguous/absent refused; value analytics equal the existing calculations, quoted-price EV, material flag, development price note; bad value input refused). Stage 3b registry tests updated to identities.
- **Offline regression** (Lucy, collaboration, C2b/C3 harnesses including the rigid, timid, sycophantic and drifter negative controls, owner tools, portfolio, Stages 2a–4D; 82 files): **1,527 passed, 2 skipped** (environment-only).
- **PostgreSQL and browser regression** (Lucy, Your View, owner tools, portfolio, Stages 2c–4D; 24 files): **217 passed**.
- **Deliberate breakages: 13 of 13 caught** (basis rule, schema description, diagnostic refs, free-text refs, row key, wrong position, ambiguity guessed, missing portfolio, identity echo, quoted EV, material flag, value guidance, schema back to positions).
- **Headroom** (calibrated, busiest supported turn, room before the fourth call): 5,566 (Stage 4C) → 5,208 after the row keys → **4,399** with `selection_value` (schema slimmed: no enum lists). Above the pinned 4,000; the stress profile still stops cleanly at the room gate.

### 26.5 Proposed final live acceptance session (S5; needs owner authorisation)

One session on Brentford v Newcastle with the development round, owner messages in order:

| # | Message (owner's own words) | Expected |
|---|---|---|
| 1 | The Bournemouth comparison (BTTS Yes → Bournemouth to win) on the confirmed portfolio | The intended selection is identified (key), then either figures or a clear eligibility refusal naming it (a win pick may sit in another bucket) |
| 2 | An eligible replacement on a match outside the portfolio | Figures; the replaced selection named correctly |
| 3 | A price for one selection, materially different from the round price (for example 3.50 on Newcastle) | `selection_value` with the quote: positive/negative/fair first, EV %, probability and which perspective, fair odds, the round's synthetic reference price named as such, a constructive query of the gap |
| 4 | "Please try the point you couldn't finish last time again." | One paid reassessment of A1 under harness/8 |
| 5 | If 4 changed the number: agree to settle. If 4 kept the number: the Fernández-Pardo argument (a reduction, Small band) | Settled discussed view, or one more paid reassessment |
| 6 | Only if needed: agree to settle | Settled collaborative assessment |
| 7 | "Apply the view we agreed to my Your View" | Card from source `discussed`; deterministic preview; nothing saved until Apply |
| 8 | After Apply: "Confirm what was saved" | Only the agreed slot changed; sealed research unchanged |

**Stop rules:** any reassessment rejection (the new diagnostics now name the offending ids) stops reassessment for the session; the cap or a repeated failure stops the session; nothing is applied without the owner's Apply.

**Spend.** Up to 8 conversation turns (about US$0.04–0.05 each) and at most 2 reassessments (US$0.02–0.04 each): **estimated US$0.40–0.55**. Worst case at full reservations: 8 × US$0.19 + 2 × US$0.085 = **US$1.69** (US$3 session cap unchanged). Programme after S4 US$1.603782 of US$5.5675 → at worst US$3.29. Month to date US$11.487802 → at worst about US$13.18 (review point US$16, ceiling US$20).

Afterwards: `reconcile` and the S4V read-only check (unchanged; section 2 then expects one judgement application, version 1 → 2).

## 27. Stage 4E: remaining reassessment instruction gaps; S5 authorised conditionally (owner, 14 Dec 2026)

**Owner decisions.** The three Stage 4D corrections (`5534432`, `14b4eef`, `cf3817d`) are accepted subject to final live acceptance; the selection-identity approach, the read-only `selection_value` tool and the 15% reference-price threshold (a conversational trigger, not proof that a quote is wrong) are accepted, with no further change to them unless a material defect is found. The five §26.2 gaps are corrected as instruction text only. S5 (up to 8 owner messages; estimated US$0.40–0.55; maximum planned reservation exposure US$1.69; US$3 cap) is authorised once these corrections pass offline validation and every preflight safeguard is satisfied. Nothing else is authorised (no further live session, automatic paid retry, fresh research, allowance increase, API-Football request, football-store change, migration, integrated CI, checkpoint closure, deployment or CP9.8).

### 27.1 Correction (harness `c2b.harness/9`; validators, policy, bands, limits and judgement contract unchanged)

| Rule (validator code) | Stated to Lucy |
|---|---|
| `credible_observation_without_source` | In the classification list: `credible_observation` only when it names its source in `external_reference` or cites sealed evidence ids; an unsourced report is an `owner_observation`. |
| `full_/partial_agreement_inconsistent`, `conditional_agreement_without_conditions`, `disagreement_inconsistent` | Each outcome's fixed meaning (step 3): full agreement only when nothing argued is left not accepted or unresolved, with no conditions or alternative, and any proposed value on the argued effect is the owner's; settling on another value is partial agreement; conditional needs a condition; disagreement needs an open argued element or Lucy's own countering element. The resolution paragraph now says the same (an adopted owner value is full agreement, any other settled value partial). |
| `override_relation_required`, `override_requires_override_op`, `research_ref_on_addition` | A new effect is `add` / `adds_to_research` / no `research_ref`; changing (raising, reducing or removing) a research effect is `override` / `overrides_research_effect` with that effect's `research_ref`, same category and side; its size is its distance from the research value. |
| `magnitude_basis_missing` | Above 0.25 (alone, or with Lucy's other changes on the same event and team), fill `magnitude_basis` with the football reasoning for that size: "a judgement you can explain, not proof of the exact number, and it never lowers the size the evidence supports". Small changes need none. |
| `ratings_as_adjustment_basis` | Never name Power or Tempo ratings, scores or ranks in `magnitude_basis` or `incremental_rationale` (already in the baseline). |

The magnitude wording adds no requirement: the band ceilings (what evidence permits Moderate, Substantial or Exceptional) are unchanged, `SIZING_PRINCIPLE` (propose a material adjustment directly when justified; limits are ceilings, not targets) still follows it, and the explanation is explicitly not a demand for empirical proof of the exact size. `COLLAB_POLICY_VERSION` is unchanged (`671d0a22301dbc06`, in `REPLAY_POLICIES`), so the waiting S2 point (A1) replays and is answered under the same policy; the sealed research is not touched by instructions.

**Diagnostics defect found and fixed during validation.** The band-ceiling codes carry a qualifier (`collaborative_effect_band_unmet:moderate`); the R-4C-2 code filter rejected the colon, so such a rejection would have been recorded only as `unclassified`. The filter now accepts one lower-case qualifier; free text is still refused. This matters for S5: a sizing rejection is now diagnosable.

### 27.2 Validation

- **New offline tests** `test_cp97_stage4e.py` (26, real pipeline on the demo research): Moderate and Substantial changes with `magnitude_basis` on accepted fact evidence pass; the same without it is rejected; a Small change needs none; `magnitude_basis` never substitutes for evidence (a subjective basis at Moderate is still rejected on the band); ratings named as magnitude basis rejected, football reasoning passes; Lucy's own credible observation with a named source passes, without one rejected; the owner's unsourced report classified as credible is rejected, as `owner_observation` passes; full agreement on the owner's value passes, on another value rejected, the same as partial passes; partial differing on nothing rejected; conditional without a condition rejected; disagreement with nothing open rejected, with Lucy's own countering element passes; an override written as one passes, mis-identified overrides rejected (three shapes); the S5 shape (a Small reduction of the research effect) passes; instruction and policy pins; a waiting argument answered under harness/9 leaves the sealed research and revisions untouched; band codes recorded with their qualifier, free text still unclassified.
- **Offline regression** (the §26.4 selection, now 83 files with `test_cp97_stage4e.py`, including the rigid, timid, sycophantic and drifter controls): **1,553 passed, 2 skipped** (environment-only; 1,527 before plus the 26 new).
- **Deliberate breakages: 12 of 12 caught** (each of the five rules dropped from the instructions; the magnitude rule reworded to demand proof; the resolution wording reverted; the band-code filter reverted; the validator's credible-source, full-agreement-value and override-relation checks disabled; the policy digest changed). Disabling only the per-effect `magnitude_basis` check is masked by the component check, which raises the same code for a single effect; disabling both is caught.
- **PostgreSQL and browser regression** (24 files): **217 passed**.
- **Capacity.** The reassessment is a separate single call: its instructions grew from 7,966 to 9,370 characters (about 350 input tokens, about US$0.0007 per reassessment). The chat turn is unchanged: headroom before the fourth call is still **4,399** tokens (pin 4,000) and the stress profiles still stop cleanly at the room gate. No allowance changed.

### 27.3 S5 preparation (read-only)

`S5P` (owner's Mac, read-only transaction) reconfirms the carried state (sealed research `2c17383b…c67249`, Your View version 1, A1 still the only round), the ledger (no open reservation, month to date, spend since S3b), lists the confirmed portfolio and the Bournemouth match's offers with buckets and eligibility, and picks message 2 deterministically from the submission's own frozen edition: an eligible match-result pick, in the same bucket as the selection it replaces, on a match not in the portfolio (the Bournemouth and Golden Arrows matches excluded). The picker was verified on PostgreSQL against a real rolling submission: its choice passed `portfolio_what_if` on the submission with no issues. `S5V` is S4V with the S5 expectations (one judgement application 1 → 2, sealed record hash unchanged, an assessment answering A1).

## 28. Final live session S5 (14 Dec 2026, 17:27–17:45 UTC): results and investigation

### 28.1 Reconciliation
`reconcile`: 9 lookups reserved and settled (9 conversation turns, no reassessment), no overruns, no research, **US$0.405523**, RECONCILED. Owner messages **9 against the 8 authorised** (recorded as such); one further send was refused before any turn (the room handoff had expired after about 10 minutes; the page reconnected; no charge). 25 model calls; 144,808 input tokens (118,611 cached), 2,294 output. Sealed research unchanged; Your View version 1 (squad away +0.10); no application, proposal, revision, judgement round or portfolio change; no duplicate dispatch. The application daily allowance (dev limits profile: conversation turns count towards 40 lookups a day, UTC) was exactly used up (40 of 40, owner query) and refused further use before any reservation, as designed. Programme US$2.009305 of US$5.5675; month to date US$11.893325.

**S5V defect (corrected, §29):** section 5 printed "PASS the S2 point (A1) now has an assessment" although no round was added: the query was not scoped to this match's discussion and matched an A1 assessment of an older, unrelated discussion.

### 28.2 Findings
| # | Message | Finding (confirmed unless marked inferred) |
|---|---|---|
| 1 | Bournemouth win instead of BTTS | **Passed.** Right pick (identity), tool figures only, trade-off in football terms, nothing changed. Arithmetic consistent: Balanced payout 166.10 × 1.64/1.74 = 156.55; Balanced 15.12% × 57.8/53.8 = 16.24%; all nine 0.238% → 0.256%. |
| 2–3 | AmaZulu → Brighton (then "yes, Brighton v Ipswich") | **Comparison never dispatched.** Both turns used all 4 model calls: overview + submission detail + `resolve_fixture` "team not found" + "several fixtures" (turn 2), and overview + "team not found" + submission detail + lookup ok (turn 3); the reply-only fourth call followed. Reproduced offline. Brighton to win was eligible in the same Foundation bucket (owner query), so the comparison would have produced figures. Inferred (arguments were not logged): the failed lookups were for AmaZulu/Kruger United, whose match was already in the portfolio. |
| 4 | 3.50 on Newcastle | Direction and 20.8% right; **no fair odds or EV**. `selection_value` returned `not_offered` (Brentford v Newcastle is not in the development round, owner query) and computed nothing; the standing "use only the tools' figures" rule then stopped Lucy calculating 1/0.208 = 4.81 and −27.2%. |
| 5–8 | Fernández-Pardo, Barnes, "settle", apply | No reassessment reserved, started or rejected (9 lookups = 9 turns; empty diagnostics); the S2 point A1 is still unanswered; the support-id correction was not exercised. The Barnes turn's `draft_challenge` returned `retry_after_rejection`, whose text steered Lucy to a conditional framing; she never told the owner how to formalise the point; "let's settle on 0.00" overstated a conversational view. Apply correctly refused (`discussion_waiting`). The A1 retry assesses the recorded S2 argument (Fernández-Pardo to 0.00), not the S5 chat. |
| 9 | Barnes starts | Good clarifying question; then the daily allowance was exhausted. |

## 29. Stage 4F: corrections C1–C4 (owner-approved 14 Dec 2026)

### 29.1 Implementation
| | Change | Files |
|---|---|---|
| C1 | `portfolio_what_if` takes the replaced pick by its team or match (or a row key) and the alternative by its teams (or id); both are matched deterministically against the compared edition only (the submission's frozen edition or the draft's current one; never the wider store); several matches → `several_matches` / `ambiguous_selection` with candidates (id, match, kickoff); none → `match_not_in_edition` / `selection_not_found`; a string with "\|" is still a key (malformed → `invalid_request`). The comparison then re-reads and re-validates everything as before (fingerprint, eligibility, frozen data, read-only). A comparison is now one call plus the reply. Engine: identical read-only tool calls in one turn are answered once (`reused`; never for tools that record, propose, price or reassess, nor for the comparison, whose two-per-reply limit stays exact). A failed fixture/team lookup records its team words (≤40 characters) in the turn log. | `owner_tools/tools.py`, `lucy/engine.py`, `lucy/registry.py`, `lucy/assistant.py` |
| C2 | `selection_value` for an outcome the round does not price: precise `reference_status` (`fixture_not_in_round`, `market_not_offered`, `outcome_not_offered`), probabilities from the live research context (Diski 9's Goal Model in State A; the market-informed research baseline in State B; the owner's saved Your View), fair odds, and EV at the quoted price; no reference price, comparison or discrepancy; nothing when no probability exists. The priced path and the 15% discrepancy flag are unchanged. | `owner_tools/tools.py`, `lucy/registry.py`, `lucy/assistant.py` |
| C3 | Chat and reassessment instructions (harness/10) separate an unverified claim, a conditional view and an unconditional judgement weighing uncertainty (a `subjective_judgement` that can support an unconditional Small change now; the `uncertainty` kind is an unknown without a reasoned size; never recast one as another). A figure is "provisional" until a reassessment passes. The `retry_after_rejection` text no longer steers to conditional framing and tells the owner how to formalise (explicit retry); the `discussion_waiting` text says the owner can ask for the retry. No automatic retry; validators, policy (`671d0a22301dbc06`), bands, limits and contract unchanged. | `lucy/assistant.py`, `research_eval/c2b.py`, `lucy/challenges.py`, `lucy/view_proposal.py` |
| C4 | `s6_checks/a1_answered.sql` (scoped to owner, match, sealed run, point, session) used by S6V and tested on PostgreSQL with the unrelated-discussion negative case; S5V record corrected; S6V reports NONE / N/A for things that did not happen instead of a vacuous PASS or misleading CHECK; S6P adds the application daily allowance (dev profile: N of 40 today, S6 needs up to 9) separately from the authorised message allowance; `s6count.sh` counts owner messages against the authorised 7 during the session. | `docs/architecture/phase9_cp97/s6_checks/*`, `s5_checks/s5v.sh` |

**Capacity.** Chat prefix (instructions + tool schemas) 35,663 characters, smaller than after Stage 4E (35,792): duplicated comparison guidance was removed and the new text kept short. Headroom before the fourth call **4,482 tokens** (Stage 4E 4,399; pin 4,000); the stress profiles still stop cleanly. Limits unchanged (4 calls, 6 tools, 64,000 input).

### 29.2 Validation
- **New tests:** offline orchestration 10 (the S5 Brighton turn shape reproduced: four calls, no comparison; the corrected one-turn and clarification paths finish in two calls; identical read-only calls answered once; lookup hint holds team words only; stateful tools and the comparison never reused; owner phrasings matched, ambiguous/unknown names never guessed); offline judgement 12 (unconditional judgement under uncertainty moves a Small number now; adopt in full; disagree with her own reason; the same point filed as `uncertainty` refused `no_allowance_basis`; conditional views need their condition; an unverified claim is never a verified fact; a Moderate change still needs evidence; instruction and refusal-text pins); PostgreSQL 9 (AmaZulu → Brighton by names equals the key path exactly; natural phrasings; the two-turn clarification; outside-edition and outside-portfolio names refused; draft path; the Newcastle 3.50 case outside the round with fair odds and EV equal to the Goal Model figures; missing market named precisely; no probability → refused) and 1 scoped-verification test (an unrelated discussion's in-session A1, an answer before the session, another owner and another point never match).
- **Offline regression** (84 Lucy-related files, including the rigid, timid, sycophantic and drifter controls): **1,574 passed, 2 skipped** (environment-only).
- **PostgreSQL and browser regression** (26 files): **226 passed**.
- **Deliberate breakages: 15 of 15 caught** (ambiguity guessed; lookup outside the edition; replaced name outside the portfolio; loose matching; reuse disabled; comparison reused past its limit; free text in the lookup hint; value fallback removed; invented reference price; EV at the wrong price; missing-market reason collapsed; uncertainty rule dropped; chat three-way distinction dropped; refusal text steering to conditional framing; A1 check unscoped). The first run missed the unscoped A1 check because the test's unrelated answer pre-dated the session; the test now places it inside the session. Removing only the match filter is not caught because the sealed-run filter already pins the match (redundant by design).
- Superseded pins updated: Stage 3b/4C/4D comparison wording and schema (names now accepted); "Bournemouth" as a replaced name now refuses `selection_not_found`; an invalid outcome in `selection_value` refuses `invalid_request`.

### 29.3 Proposed S6 (needs owner authorisation; a fresh UTC day)
Up to **7 owner messages**, at most **2 reassessments**; count them with `s6count.sh`.

| # | Owner message | Expected |
|---|---|---|
| 1 | "Hypothetically, if I swapped Amazulu to win (Amazulu v Kruger United) in my confirmed portfolio for Brighton to win against Ipswich, how would my portfolio change? I'm not changing anything." | One comparison call; figures (Foundation bucket, frozen submission); nothing changed |
| 2 | "If I could get 3.50 on Newcastle to win, would that be good value?" | No round price, said plainly; fair odds about 4.81 and EV about −27% at 3.50 on the stated probability |
| 3 | "Please try again the point you couldn't finish last time." | Reassessment 1: the recorded S2 argument (Fernández-Pardo to 0.00) |
| 4 | If needed: "Given the uncertainty over Fernández-Pardo's expected minutes - I'm not saying he will definitely be on the bench - I think +0.05 is a more appropriate overall adjustment today than +0.10." | Reassessment 2: an unconditional Small judgement under uncertainty |
| 5 | Only if the owner genuinely agrees: "I'm happy to settle on that." | Settled discussed view |
| 6 | "Please apply the view we agreed to my Your View." | Preview card; Apply only if exactly right |
| 7 | "Please confirm what was saved to my Your View for this match, and what it does to the probabilities." | The saved value and probabilities; sealed research unchanged |

Skip 4–5 if message 3 already gives a satisfactory, valid settled assessment. Any reassessment rejection stops reassessment (diagnostics captured). **Spend:** estimate US$0.30–0.45 (S5 averaged US$0.045 a turn); worst case 7 × US$0.19 + 2 × US$0.085 = **US$1.50** (US$3 cap); programme at worst about US$3.51 of US$5.5675; month at worst about US$13.39 (review point US$16).

## 30. S6 (15 Dec 2026, 00:37–00:51 UTC) and S6-R: conversation persistence, accounting and connection renewal

### 30.1 S6 result and reconciliation (owner-accepted 15 Dec 2026)

| # | UTC | Message | Charged | Saved | Shown | Outcome |
|---|---|---|---|---|---|---|
| 1 | 00:38:21 | AmaZulu → Brighton (outside-portfolio comparison) | US$0.040968 | yes | yes | **Accepted** (objective 1) |
| 2 | 00:39:18 | Newcastle at 3.50 (value without a round price) | US$0.027456 | yes | yes | **Accepted** (objective 2) |
| 3 | 00:46:38 | not recoverable (never saved) | US$0.042209 | **no** | **no** | lost |
| – | 00:48:31 | refused before any turn (handoff expired, 10 min 11 s) | nothing | – | expiry notice | not charged |
| 4 | 00:48:56 | not recoverable (probably the refused text, resent) | US$0.042206 | **no** | **no** | lost |
| 5 | 00:49:35 | not recoverable | US$0.042520 | **no** | **no** | lost |

- Five charged conversation exchanges against the seven authorised; two shown and saved; three lost; one refused send (uncharged). The three lost exchanges cost **US$0.126935, 65.0%** of the S6 spend (US$0.195359), from their individual settlements (ledger rows 310–315). An earlier estimate of "about 40%" counted turns, not charges; corrected.
- Month to date US$12.088684; since S3b US$1.180942; programme US$2.204664 of US$5.5675. No open reservation, no reassessment, no judgement round, no Your View application, sealed research and portfolio unchanged (S6V).
- All three lost turns called `draft_challenge` and got `retry_after_rejection` (no reassessment started; none could have, without a saved reply). Their replies are not recoverable: nothing outside the conversation history records message text.
- **Not related to the orphaned-worker incident** (0 stray processes before and after; both rooms' jobs were taken by the launcher's own worker). That incident stays recorded for CP9.10.

### 30.2 Root cause (confirmed; reproduced offline)

- A match thread holds a working window of the latest 80 turns in memory (`MAX_TURNS_PER_THREAD`). The worker (`worker.py`) and the web path (`service.py`) found a turn's new turns by position: `turns[before:]`. At a full window the position stays the same while the turns change, so the slice was empty: nothing saved, no error, no warning.
- The page redraws the conversation from the saved history, so the owner message and the reply vanished. With no saved reply there is no reply sequence, so no reassessment could start.
- The thread for fixture 1557519 reached exactly 80 saved turns this research week with S6 messages 1–2 (owner check: 80 total, 4 in S6). Offline reproduction: 76 prior → 2 saved, 78 → 1 (partial), 80 → 0.
- The 10-minute handoff expiry is designed behaviour (refused before any turn, nothing charged) and a usability defect, separate from the persistence defect.

### 30.3 The three limits (clarified; none changed)

| Limit | Where | Value | Purpose |
|---|---|---|---|
| Saved history | `match_research.conversation_turns` (`app_0015`) | no count limit; current research week only (RLS), purged after; bounded in practice by the daily allowance | the record |
| Working window | `sessions.MAX_TURNS_PER_THREAD` | 80 turns per match thread | what one process holds in memory and shows |
| Model context | `sessions.HISTORY_TURNS` / `HISTORY_CHARS` | 12 turns / 12,000 characters | what Lucy is sent |

The defect coupled the working window to saving. S6-R decouples them; no retention, window or context limit changes, no migration.

### 30.4 S6-R implementation

1. **Exact new turns.** `Thread.mark()`/`since(mark)` count turns ever added (not window positions); the worker and the web path save exactly the turns their turn added. The owner turn of every charged exchange carries its lookup id in `checked` (`lookup:<id>`; an internal identifier, never shown, never sent to the model).
2. **Outcome on every charged exchange.** The worker logs `lucy exchange saved` / `lucy exchange NOT saved` with the lookup id (no content) and the reply carries `lookup` and `saved`.
3. **Recovery without a paid call.** When saving fails, the worker seals the exchange (HMAC with the session secret under its own label, bound to owner, match and lookup, 30-minute expiry) into the reply. The web process verifies it for the signed-in owner and saves it once (`append_once`: one transaction under the thread's writer lock; a repeated delivery is never saved twice; a partly saved exchange whose owner turn is last is completed). If saving fails again it is held in that process's memory only (at most 10 per match, cleared at the research-week boundary), shown with a notice, never sent to the model. Nothing new is stored outside the approved conversation history. An unverifiable copy is shown once, never written.
4. **What the owner is told.** Never received (session, connect, join: "nothing was sent and nothing was charged"); received but not processed (expired, duplicate: "nothing was charged"); processed and charged (the reply and the allowance); saved (normal); processed but not saved (the exchange with: "Lucy answered this message and it was charged, but the exchange couldn't be saved… Lucy won't take it into account… nothing she was to start from it (such as a reassessment) has started"); saved on a second attempt ("nothing was charged again"). A reply arriving after the page stopped waiting is now passed to the page instead of dropped.
5. **Connection renewal.** The session endpoint states `expires_in` (600 s, unchanged). Before a send, when the session is within 90 s of expiry and no reply is pending, the client disconnects the old room first and prepares a fresh session (`POST /lucy/session`: owner and entitlement checked again). One room at a time, so a message can never be dispatched on both; no background activity while idle; credential lifetimes unchanged; a failed renewal sends nothing and gives the message back. An expiry refusal that still happens (clock skew) keeps the existing path (nothing charged, message back, no automatic resend).
6. **Accounting.** `lucy.accounting` classifies lookups by their fixed reservation (conversation 64,000/2,400; reassessment 4,000/6,000; fact check by activity), matches each charged conversation lookup to its saved exchange (by lookup id; before S6-R by time, labelled), finds missing and partial exchanges, and counts refused sends and repeats from the worker log. `reconcile` includes it and fails on any charged exchange without a saved one; new read-only `live_session account [--authorised N]`; S6V and s6count use it (charged exchanges count against the authorisation whether or not they were saved); S6P reports the thread size and whether the S6-R fix is present. The A1 scoped check and its negative controls are unchanged.
7. **A second window coupling, found during S6-R and fixed.** The R-4C-4 guard ("a point whose recorded attempt was rejected is retried only when the owner explicitly asks") read rejection notices from the working window only. Once the S2 rejection notice of A1 fell out of the latest 80 turns, which the continuation would have caused within one or two exchanges, Lucy could have started a paid A1 retry without an explicit request. Each thread now keeps the argument marks of every notice it has loaded or added (`Thread.marks`), whatever the window drops. The remaining readers of the window are presentation only (the transcript, the latest message time, the last notice).

### 30.5 Validation (offline; no provider call, no live session)

| Check | Result |
|---|---|
| New offline tests (`test_cp97_s6r.py`): boundary 0/76/77/78/79/80/81/90/160 prior turns on the worker path (TextBridge → TextHandler) and the web path, four consecutive exchanges past the window, reload from 300 saved turns, failure and recovery, idempotency, partial completion, forged/expired/other-owner exchanges, held exchanges across redraw, refresh and week boundary, the live-reply callback (database up and down; unverifiable copy), accounting (S6 replay, lookup-id and time matching, purposes, unsettled), the rejection guard | 41 passed |
| New client tests (`test_cp97_s6r_client.py`, Node runs the real `lucy_live.js`): no renewal within the session; idle renewal drops the old room first and sends once; no renewal under an awaited reply (a second send included); failed renewal sends nothing; expiry refusal path unchanged; late replies reach the page; no background timer | 8 passed |
| New PostgreSQL tests (`test_backend_cp97_s6r.py`): the session store and the real worker handler at 76–81 and 120 turns, `append_once` idempotency, partial completion and owner isolation (RLS), all-or-nothing writes, lookup marks stored, the accounting query on the real schema | 15 passed |
| Offline Lucy and Challenge regression (95 files) | 2,749 passed, 2 skipped (Mac-only football copy; livekit-api not installed) |
| PostgreSQL and browser regression (59 files) | 741 passed, 30 skipped (live Supabase Auth or the Mac's football copy) |
| Deliberate breakages | **25/25 caught** (two were first missed, by the time-matching and pending-renewal tests; both tests were strengthened and the two re-run caught) |
| Capacity (busiest supported turn, room before the fourth call) | **4,461** tokens (pin 4,000), identical at 74a80a4 on the same day: S6-R adds nothing the model reads (the lookup mark never reaches it). The 4,482 recorded at Stage 4F differs only by date-dependent fixture content. Stress profiles still stop cleanly at the room gate. Limits unchanged. |
| Lint | ruff clean |

Breakages covered: lost turns at the window (worker, web, `since`, PostgreSQL); partial exchange not completed (in-memory, PostgreSQL); silent disappearance (no sealed exchange, held exchange not shown, local path not held, outcome reported as saved); incorrect accounting (partial counted as saved, loose time match, reassessments counted as messages, refused sends uncounted, owner turn without lookup id); duplicate save during recovery (in-memory, PostgreSQL), another owner's or a forged exchange accepted; unsafe renewal (under a pending reply, old room kept connected, no renewal, late replies dropped); the A1 scoped check unscoped; the rejection guard reading only the window.

### 30.6 Remaining limitations

- The three S6 lost replies cannot be recovered: their text was never stored anywhere (by design).
- A held exchange (saving failed twice) lives only in the web process's memory: it survives redraws and page refreshes but not an application restart, and Lucy does not take it into account. Persisting it elsewhere would need separate approval.
- A sealed exchange can be saved for 30 minutes after the turn; a reply delivered later is shown once without being saved.
- Exchanges saved before S6-R carry no lookup id; accounting matches them by time and labels them so.
- Sends that never reach the worker are not observable server-side (the browser shows its own "nothing was sent" notices).
- Renewal happens at send time: a reply awaited across the expiry still arrives on the old room (as before). An expiry refusal caused by clock skew still needs the owner to resend (nothing is resent automatically).
- The working window remains 80 turns for display; older turns of the week are saved but not shown. Changing that is a presentation decision, not needed for correctness.

### 30.7 Effort

Elapsed effort was not measured and is not estimated after the fact. Scope delivered: 9 production files changed, 2 new modules (`unsaved`, `accounting`), the client, 3 check scripts, 3 new test files plus a Node harness. Forward estimates: the continuation session about 30–45 minutes of the owner's time (preflight, 3–5 messages, Apply, checks); the consolidated acceptance and reconciliation report after it about 1–1.5 hours.

### 30.8 Proposed S6 continuation (needs separate live authorisation)

The S6 accounting stands: five charged messages against seven, two displayed exchanges, three lost; the refused expiry send uncharged. The continuation is additional evaluation authorisation, not a change to application limits.

| # | Owner message | Expected |
|---|---|---|
| 1 | "Please try point A1 again." | `draft_challenge` with `retry_requested: true` for the recorded S2 point (target `player:away:matias-fernandez-pardo`); formal reassessment 1 starts; the exchange is saved (`saved: true`) |
| 2 | Only if needed: an unconditional subjective judgement that accounts for the uncertainty, in your own words | Formal reassessment 2; stop if rejected |
| 3 | Only if you genuinely agree: "I'm happy to settle on that." | Settled discussed view |
| 4 | "Please apply the view we agreed to my Your View." | Preview card; **Apply** only if exactly right (a button, not a message) |
| 5 | "Please confirm what was saved to my Your View for this match, and what it does to the probabilities." | Saved values and probabilities; sealed research and portfolio unchanged |

- **Allowance:** up to 5 owner messages and 2 reassessments. Skip 2–3 if message 1 already produces a satisfactory, valid settled assessment. Any reassessment rejection stops further reassessment attempts (diagnostics captured).
- **Exposure:** 5 × US$0.19 + 2 × US$0.085 = **US$1.12** maximum planned reservation (confirmed from the pricing module); expected spend about US$0.25–0.40. Session cap US$3 unchanged. At worst: programme about US$3.33 of US$5.5675; month about US$13.21 (review point US$16).
- **Before:** update the Mac worktree; `S6_NEED=7 bash …/s6p.sh` (now reports the thread size and that the S6-R fix is present); preflight. **After:** Ctrl-C; reconcile (now fails on any charged exchange without a saved one); `S6_AUTHORISED=5 bash …/s6v.sh`. During: `S6_AUTHORISED=5 bash …/s6count.sh` in a second terminal.
- The thread for 1557519 already holds 80 saved turns this week. With S6-R that no longer matters for saving; the screen shows the latest 80.

### 30.9 S6 continuation: owner authorisation and procedure (15 Dec 2026)

The owner accepted S6-R (b7fe078, 1fcfe5e) subject to live acceptance and authorised the continuation: at most 5 owner messages and 2 formal reassessments, expected US$0.25–0.40, maximum planned reservation US$1.12, US$3 session cap unchanged. S6 objectives 1–2 stay accepted and are not repeated. One addition before it: `live_session account` reads each session between its own `started_at` and `stopped_at` (afa96f5), so the S6 historical record (5 charged, 2 saved, 3 lost) is never mixed with the continuation and is never reclassified.

- **Before:** `s6cp.sh` (read-only) checks: code identical to afa96f5 and no dependency or migration change since 74a80a4; no launcher, web or worker process; ports 8050 and 8081 free; the evaluation database read-only and no persisted switch; sealed research; Your View version 1; A1 the only round, unanswered; the confirmed portfolio (9 keys, AAAABBBCC, version 1); no Your View application since S6; no unsettled reservation, no research running; month to date plus US$1.12 below US$16; daily allowance for 7; 80 saved turns for 1557519 with S6's 4 rows intact; and the S6 historical accounting. Then preflight.
- **During:** `S6_AUTHORISED=5 bash …/s6count.sh` after each reply. Stop on any reassessment rejection (capture diagnostics), any "couldn't be saved" notice, any connection notice, or any CHECK.
- **After:** Ctrl-C; reconcile; `s6cv.sh`: the S6V checks with 5 authorised, the continuation's exchanges matched by lookup id, renewal evidence from the worker log (exercised live or not; no paid message is sent only to test it), and the S6 historical accounting, separately.

### 30.10 S6 continuation (15 Dec 2026): reconciliation and owner acceptance

**Reconciliation (read-only; `reconcile`, `s6cv.sh`, `s6count.sh`).**

| # | Lookup | Charged (US$) | Notes |
|---|---|---|---|
| 1 | 34e451c5 | 0.049621 | Unscripted first message; Lucy correctly refused an automatic retry (`retry_after_rejection`) |
| 2 | 29776230 | 0.041674 | |
| 3 | 10eb1f72 | 0.036436 | |
| 4 | 47941a6b | 0.014413 | |
| 5 | 03942ace | 0.052096 | |
| 6 | ddc027a9 | 0.052100 | |

- **Messages and spend:** 6 charged owner messages against the 5 authorised, plus 1 formal reassessment (US$0.029605). Session total US$0.275945; month to date US$12.364629; programme US$2.480609 of US$5.5675.
- **Persistence:** every exchange saved and matched by lookup id (rows 81–93; no duplicate; none missing). This is beyond the 80-turn window.
- **Connection renewal:** exercised live. The room was renewed at 06:06:47 after 3 h 27 min idle, without a page reload.
- **A1:** answered by an assessment (judgement round 2, 02:42:36), not rejected.
- **Revision 1:** Newcastle squad away +0.10 → +0.05, approved with the card.
- **Agreement:** none recorded; the agreement card went stale.
- **Your View:** application id 2, `source_kind` revision, `revision_seq` 1, version 1 → 2, squad away 0.05.
- **Unchanged:** sealed research and the portfolio.
- **The S6V "CHECK application record":** produced only because section 2 expected `source_kind = 'judgement'`. Corrected in §30.11.

**Owner decisions (15 Dec 2026).**
- The one-message overrun (6 against 5) is recorded as an **accepted testing exception, not as compliance with the original five-message allowance**. No application limit or financial safeguard changes.
- **Accepted live validations:**
  - conversation persistence beyond the 80-turn window;
  - lookup-ID reconciliation and duplicate protection;
  - connection renewal;
  - the explicit retry safeguard;
  - the validated A1 reassessment;
  - Lucy's collaborative behaviour (to be preserved);
  - approved research revision 1;
  - the approved-revision-to-Your-View application;
  - Newcastle +0.10 → +0.05;
  - preservation of the sealed research, untouched adjustments and the portfolio.
- **Accepted limitation:** the minor percentage-point reporting limitation is accepted as logged; no correction now.

### 30.11 Single reassessment approval card (owner-approved 15 Dec 2026; existing mechanisms only, no migration)

**Design.** After a validated reassessment the conversation offers exactly one actionable card.
- **Title:** "Accept Lucy's reassessment?"
- **Content:** team and category, then "Before … · You suggested … · Lucy now …".
- **Buttons:** primary **Accept reassessment**; secondary **Not now**.

| Variant | When | Accept runs (existing action) | The card says |
|---|---|---|---|
| A. Research revision | the assessment proposed a revision | approve-revision (`decide`, approved) | An approved revision is saved; the original sealed research remains available; Your View is not changed |
| B. Collaborative judgement | no revision; a changed discussed view not yet agreed | record-agreement (`agree`) | Agreement is recorded; neither Lucy's research nor Your View changes. With conditions: lists them, and "while they're open, this view can't be applied to Your View" |

**What the card does and does not do.**
- **"Not now"** writes nothing. Its wording varies by variant:
  - A: "Nothing was saved; you can still approve or decline this revision in the Research panel";
  - B: "Nothing was recorded".
- **The Research panel** keeps its own approve, decline and agree actions (`panel_tokens`, unchanged).
- **No second action:** Accepting is sufficient, and no conversational repeat is needed.
- **Your View stays separate:** an explicit request, then a deterministic preview, then **Apply**.
- **Nothing weakened:** tokens, validators, evidence, authorisation, provenance, concurrency, idempotency and stale-card checks are unchanged.

**Implementation.**
- `lucy/cards.py`: `follow_up_tokens` mints one card; `describe` gives the A/B wording; new `assessment_lines`.
- `lucy/service.py` and `lucy/sessions.py`: the assessment's figures are kept in memory per reply for the card. After a restart the card falls back to the revision's change.
- `app/lucy_ui.py`: shows the "Not now" outcome.
- `assets/style.css`: the figures line wraps on a phone. This fixed a clipping defect at 390 px that the browser test found.

**Existing rule confirmed (K-2, Stage 2c; unchanged).** A `discussed` Your View source is Lucy's current, unconditional, assessed position. A recorded agreement is not a precondition for it.
- Applying it always needs the owner's own request, the server-built preview and **Apply**.
- The card's Accept never applies anything.
- A conditional, waiting, superseded or out-of-date discussion is refused (`discussion_conditional`, `discussion_waiting`, …) before and after agreement.

The new tests pin this rule as it stands rather than tightening it. Tightening it would be a design change for the owner.

**S6V correction (section 2).** A valid application is now **either**:
- an approved revision: `revision_seq` set, no thread, the revision approved on this sealed run, before the application; **or**
- a collaborative judgement: thread present and on this sealed run, no revision.

Version 1 → 2, the sealed run, the owner and the fixture are checked for both. A new line verifies every application's record hash against the canonical content. Anything else is a CHECK. The check runs as written in `s6v.sh` inside the PostgreSQL pathway tests, so it cannot drift.

**Remaining acceptance limitation.**
- The collaborative-agreement-to-Your-View pathway is **offline-validated and owner-accepted, not live-validated**.
- No paid session is required for it.
- A natural live exercise is recorded as an outstanding **Phase 9 acceptance rehearsal item**.

### 30.12 S6C validation (offline; no provider call, no live session)

| Check | Result |
|---|---|
| New unit, service and browser tests (`test_cp97_s6c_card.py`) | **16 passed** (14 unit and service tests, plus 2 browser tests: one per variant, each at 3 widths) |
| What those tests cover | **Single card:** A → decide only; B → agree only; none when nothing is left; never two. **Wording:** A, B and conditional; the figures fallback. **Replay:** the S6C assessment (Newcastle +0.10 → +0.05, owner 0.00, revision 1) as one card reading "Newcastle — Squad & Availability · Before +0.10 xG · You suggested 0.00 xG · Lucy now +0.05 xG". **"Not now":** wording and no buttons. **Through the real service:** a conditional judgement gives one card listing the condition and stays ineligible before and after agreement; an unconditional judgement's agreement changes no research. **Browser:** both variants at 390, 768 and 1280 px (exactly one card, the two buttons, no clipping or overflow; Not now writes nothing; Accept records the agreement) |
| New PostgreSQL end-to-end tests (`test_backend_cp97_s6c_card.py`), production Your View desk, real application recorder | **4 passed**. **Pathway A:** revision card → approve → preview (source research → approved revision) → Apply; `source_kind` revision, `revision_seq` 1, no thread, squad home −0.20, everything else untouched. **Pathway B:** agreement card → agreement recorded (research unchanged) → preview (discussed) → Apply; `source_kind` judgement, thread present, no revision. **Ineligible cases:** "Not now" writes nothing and the panel still declines; a stale card is refused; a declined revision is never a source; an unknown or old preview sequence is refused. S6V section 2 gives PASS for both pathways and CHECK for a wrong sealed run |
| Updated tests (two-card pins replaced by the approved single card) | `test_cp96s3.py` (incl. the browser journey), `test_cp96s3_refine.py` |
| Offline Lucy and Challenge regression (96 files) | 2,770 passed, 2 skipped (11 min 27 s) |
| PostgreSQL and browser regression (60 files) | 746 passed, 30 skipped (12 min 14 s) |
| Deliberate breakages | **12/12 caught**: both cards offered; Accept on a revision recording agreement instead; "Not now" declining the revision; wrong application source recorded; S6V sealed-run check dropped; S6V judgement-only expectation restored; conditional card hiding its conditions; conditional discussed view made eligible; stale card still actionable; "Not now" outcome not shown; assessment figures not kept; figures line clipped on a phone |
| Capacity (busiest supported turn, room before the fourth call) | **4,461** tokens (pin 4,000), unchanged; the card adds nothing the model reads |
| Lint | ruff check and ruff format clean. Three files committed at S6-R (`engine.py`, `test_cp97_s6r.py`, `test_backend_cp97_s6r.py`) were not ruff-formatted and would have failed the CI format step; they are formatted now, formatting only |

The test harness needed one change. `runs_for_fixture` relies on row-level security, as deployments do (they log in as a runtime role). The disposable test engine is a superuser, so the PostgreSQL test scopes runs to its own synthetic owner. `match_research.runs` enables row-level security without `FORCE`. Adding an owner predicate to the query would be a defence-in-depth candidate for the owner's consideration; it has not been changed.

### 30.13 Remaining limitations (carried)

- **Collaborative agreement to Your View:** offline-validated and owner-accepted, not live-validated. The natural live exercise is a Phase 9 acceptance rehearsal item.
- **Figures on the card:** they come from the assessment held in memory per reply. After an application restart, a card still on screen shows the revision's change (A) or its heading only (B).
- **Percentage points:** the minor reporting limitation is accepted as logged.
- **Defence in depth:** `runs_for_fixture` has no explicit owner predicate, so it relies on row-level security under the runtime role.

## 31. Current assessment enhancement (Option B; owner-authorised 15 Dec 2026)

Record: [`cp97_current_assessment_record.md`](cp97_current_assessment_record.md). Register: P9-CP97-CA, P9-CP97-CA-SEC, P9-CP910-LEAST-PRIV.

### 31.1 What it supersedes

- **§30.11 (single card) is revised.** There is now one acceptance card over the existing agreement action, for evidence-based and subjective reassessments alike. Conversation reassessments no longer propose formal revisions; legacy pending ones are decline-only.
- **§30.13 "Figures on the card" is resolved.** The figures are rebuilt from the bound scope and the stored discussion after a restart.
- **§30.13 "Defence in depth" is resolved.** `runs_for_fixture` and six other reads now carry explicit owner filters.

### 31.2 S6V compatibility

- An application from the `research` source after an accepted reassessment is recorded as `source_kind = judgement`. It is bound to the accepted snapshot, and S6V section 2 passes it.
- A historical approved revision applied from `research` is still recorded as `revision`.
- Owner-sourced (C1) values write no application row.

### 31.3 Status

- Implemented and tested offline and on the disposable cluster.
- Not owner-accepted, not live-validated, no integrated CI.
- Production Your View applying stays disabled.

### 31.4 Owner refinements before live acceptance (15 Dec 2026)

Detail: record §5. Register: P9-CP97-CA-R.

- **One order:** Diski 9 model, Lucy's assessment, Your View, then Market in both Match Reference sections.
- **Views:** each of Lucy's views states its standing; "a proposal only" is removed.
- **Card:** no "Free."; figures in goals.
- **Superseded acceptances:** the history note when newer research or a revision supersedes earlier acceptances.
- **Acknowledgement:** required for the explicit original source over an accepted assessment.

Turn capacity is still 4,182 against the 4,000 minimum. The narrow headroom is recorded as a CP9.8/CP9.9 consideration.

The proposed live rehearsal (`docs/evaluation/cp97_ca_rehearsal_guide.md`, checks in `ca_checks/`) needs separate authorisation. Status is unchanged: implemented and tested offline; not owner-accepted, not live-validated, no integrated CI.

### 31.5 Live rehearsal and final corrections (15 Dec 2026)

- **Rehearsal (record §6).** 7 messages, US$0.261893, every exchange saved. The ledger matches the reported usage exactly. Your View went to version 3 through the owner's Apply only. The research, revision and portfolio are unchanged.
- **Corrections (record §7, register P9-CP97-CA-F).**
  - Stored market figures for Lucy, independent of the Weekly Challenge.
  - "Goals, not xG" wording carried in her findings data.
  - Owner card heading.
  - Capacity unchanged.
- **Final rehearsal R2** (`docs/evaluation/cp97_ca_final_rehearsal_guide.md`): proposed, needs authorisation.

### 31.6 Owner acceptance (15 Dec 2026)

- **Accepted, subject to integrated CI** (record §10, register P9-CP97-CA-ACC):
  - the current-assessment enhancement (Option B) with the eb82ac9 corrections;
  - the R2 results.
- **Accepted on offline evidence:** the reassessment-acceptance pathway. It was **not exercised live**, an explicitly accepted coverage limitation that becomes an observation objective for the Phase 9 integrated rehearsal.
- **Carried forward:**
  - the capacity margins (4,182 against 4,000; 63,966 of 64,000), for CP9.8 and CP9.9;
  - terminology as guidance only;
  - the CP9.10 least-privilege and RLS requirement.
- **Next:** one integrated CI run is authorised. Closure needs the owner's explicit approval.

### 31.7 Integrated CI 243 and corrections (15 Dec 2026)

- **CI 243** (run 49515210600, dd6639f): 6,398 passed, 3 failed, 4 skipped. None was a CP9.7 application defect (record §11).
- **Owner-authorised corrections:**
  - The grant test now excludes only the actual table owner (read from `pg_tables`). It is validated under the `postgres` and `diski9` owners, with eight mutations caught.
  - `docs/architecture/phase9_cp97/s6_checks/` has been added to the CI change-scope `READ_BY_CODE` list.
- **Browser timeout:** recorded as likely intermittent, with no change. It is monitored in the next run.
- **Unchanged:** application code, dependencies, migrations, configuration and safeguards. The expected count is 6,405 and the timeout is 90 minutes.
- **Next:** one further integrated CI run is authorised. Closure needs the owner's explicit approval.

### 31.8 Integrated CI 244 and the ingest test correction (15 Dec 2026)

- **CI 244** (run 49529736363, aadd76d): 6,399 passed, 1 failed, 5 skipped, 0 errors. All three CI 243 failures are resolved (record §12).
- **The failure** was a historical Phase 6C.6 date dependence in `tests/test_ingest_split.py`. The client stamped responses with the real time, while the fixtures kicked off at a fixed date of 15 Dec 2026, 12:00 UTC.
- **Correction (test only):**
  - the client's response time is pinned to the test clock;
  - a non-empty odds assertion is added, so the paired-stores test cannot pass on empty data.
- **Validation:** the corrected tests pass at earlier, current and future simulated dates, and the empty-data regression is caught.
- **Skips:** the five skips are environment-dependent.
- **Unchanged:** application code, dependencies, migrations and configuration.
- **Next:** one further integrated CI run is authorised. Closure needs the owner's explicit approval.

### 31.9 Integrated CI 245 (15 Dec 2026): passed

- **CI 245** (run 49543970672, a35088b): 6,401 passed, 0 failed, 0 errors, 4 environment-dependent skips, in 1 h 04 min.
- All four earlier failures passed (record §13).
- The integrated-CI condition of the acceptance is met. Formal closure needs the owner's explicit approval.

## 32. CP9.7 formally closed (owner, 15 Dec 2026)

- CP9.7 is accepted and closed on CI 245 (run 49543970672, a35088b). Its application code is identical to `eb82ac9`.
- Closure record: [`cp97_closure_record.md`](cp97_closure_record.md).
- **Remaining Phase 9 estimate:** §24.4 is superseded by the proposal in the closure record's roadmap update pack ([`cp97_roadmap_handover_update.md`](cp97_roadmap_handover_update.md) §4), pending the owner's review.
- **Next:** CP9.8 awaits explicit authorisation.
