# Phase 8 CP7.0: Computer Opponents and Strategy Benchmarking (research, feasibility and design)

**Status:** CP7.0 deliverable, 2 Dec 2026. Awaiting independent review and owner acceptance. Nothing here is implemented. No migration, production code, dependency, provider request or infrastructure change was made.

**Research:** [`../research/computer_opponents.md`](../research/computer_opponents.md); [`../../tools/research/cp7_0/opponents.py`](../../tools/research/cp7_0/opponents.py); validation tests in `tests/test_research_cp7_0.py`.

## 0. Approved product decisions (owner, 2 Dec 2026)

- **Opponents:** 20 permanent computer opponents in five families of four, using the approved names and strategy concepts. Identities stay separate from strategy configuration.
- **Shared leaderboards:**
  - humans and opponents share the Weekly and Championship leaderboards;
  - opponents are clearly identified;
  - there is no computer-only leaderboard.
- **Qualification and rules:**
  - opponents count towards the five-entry competitive minimum;
  - bot-only competitive rounds and championships are permitted;
  - opponents may win;
  - the same scoring, badge, level and milestone rules apply;
  - the same A3 rules apply (nine distinct fixtures, buckets, 40/30/20/10).
- **Entry and settlement:**
  - opponents submit genuine portfolios through the existing validation;
  - they are settled on real results;
  - all opponents attempt to enter at one common point in the window;
  - confirmed portfolios are immutable;
  - an opponent that cannot build or submit a valid portfolio never bypasses validation.
- **Beta and isolation:** opponents never count towards the F5 invited-Beta human acceptance requirements. Development, Beta and Official stay isolated.
- **Portfolio visibility:**
  - no selection of anyone is visible before entries close;
  - opponents' portfolios are visible after close;
  - human sharing is opt-in, off by default, and revocable, including past portfolios.
- **Scope:** no LLM or AI cost, no avatars, profile pages, analytics dashboards, self-learning, new data subscriptions, separate infrastructure, automatic participation thresholds, retirement or real money. Lucy never competes.
- **Participation (clarified, 2 Dec 2026):**
  - simplicity first;
  - option B (one collective toggle) is preferred if it is easy;
  - option A (always active) is acceptable;
  - option C (individual controls) only if the extra effort is negligible.
  - There is no reduction of opponents as human participation grows (this supersedes the earlier proposal text).

## 1. Existing architecture: findings

| Area | Finding | Consequence for CP7 |
|---|---|---|
| Participants | `app.users` plus `profiles` (username, privacy mode, anonymous alias) plus `user_identities`. Sign-in maps a Supabase identity to a user. | A user with no Supabase identity cannot sign in. |
| Precedent: development participants (F1) | `dev_championship.ensure_participants` creates accounts with an identity of provider `development`, no email and no role. `participant_principal` builds a server-side principal and refuses any other account. `submit_test_entry` enters through the ordinary draft and entry services. Development only. | The same pattern serves opponents, generalised to Beta and Official with provider `computer`. |
| Entry path | `entries.confirm_entry(engine, principal, round_id, draft_version, expected_entry_version, idempotency_key, reviewed=…)` authorises `SUBMIT_ENTRY`. Rolling rounds (`rolling/v1`) use the current edition read after the locks, with the reviewed digests from `review.review_portfolio`, `submitted_at = clock_timestamp()`, the 15-minute fixture cutoff, and one irrevocable submission (database triggers since `app_0010`). One entry per user per round. | Opponents use exactly this path: same deadline, cutoff, edition, odds and locking guarantees, and no new entry path. |
| Eligibility | Production `selection_blocks` and `validate_portfolio`, A3 `a3-432-v1`. | The engine draws only from completable outcomes, so it is valid by construction. |
| Scoring | `classify_round`: competitive at 5 or more valid entries (`min_competitive_entries = 5`). Points 150–90 for ranks 1–10 with recovery, 75 for any other recovery. | Opponents count automatically, with **no code change**. With 20 active, effectively every round is competitive. |
| Achievements, milestones | Calculated live for any participant from published results. | Opponents earn badges, levels and milestones automatically. |
| Celebrations (CP6) | `pending` and `acknowledge` run only for a signed-in viewer's page. The `app_0011` baseline rows exist only for accounts that pre-date it. | Opponents never present cards and create no rows. **No special handling.** |
| Leaderboards | Read-only and public, guests included. Rows carry display names (public or anonymous) and statistics, **never predictions or odds** (a stated principle). | Showing portfolios is a deliberate, separately enforced exception (§7), not a leaderboard change. |
| Scheduler | The lifecycle reconciler `jobs.reconciler.tick` is level-triggered, one tick at a time, with steps through existing services as `SYSTEM`. Configuration comes from `DISKI9_JOBS_*` variables. | Opponent entry becomes **one more reconciler step**: no new scheduler or worker. |
| Hosted infrastructure | Paused (F3). | Everything can run locally: CLI, tests and development streams (§5). |

## 2. Strategy engine

**One pure module** (CP7.1: `src/diski9/challenge/opponents.py`, next to `scoring.py` and `milestones.py`), with no database access. The research prototype in `tools/research/cp7_0/opponents.py` is the reference.

**Features** (all bounded, computed per eligible outcome within its bucket):

| Feature | Definition | Range |
|---|---|---|
| `prob` | Position in the bucket's market-probability band, `(p − lo)/(hi − lo)` | 0–1 |
| `model` | The same for the Goal Model probability (falls back to the market value when there is no model) | 0–1 |
| `edge` | `(p_model − p_market) / 0.10`, clipped (absolute edge, ±10 pp) | −1–1 |
| `ev` | `(p_model · odds − 1) / 0.25`, clipped (model-estimated EV, ±25%) | −1–1 |
| `rel_pos` | `max(0, ln(p_model / p_market)) / ln 1.5`: relative disagreement, **never negative** | 0–1 |
| Market flags | 1X2, draw, over, under, BTTS, goals (OU or BTTS) | 0 or 1 |

**Draw:**
- Slots are filled bucket by bucket (A, then B, then C).
- Each slot is drawn among the outcomes that keep the portfolio completable (the production rule).
- The probability is proportional to `exp(Σ βₖ fₖ + λ_league · uses + λ_market · uses)`.
- Because completability is checked before every draw, there are no retries and no failures on an eligible pool.
- **Strong** preference β = 3 (up to 20× odds between extremes), **moderate** 1.5 (about 4.5×), market preference 2 (about 7×), draw 2.5.

| Opponent | Preferences (β) |
|---|---|
| Captain Cautious / The Guardian | `prob` +3 / +1.5 |
| The Banker / Safe Hands | `prob` +1.5 with 1X2 +2 / goals +2 |
| The Professor / The Mathematician / The Statistician | `ev` +3 / `edge` +3 / `model` +3 |
| The Tactician | `model` +1.5, `ev` +1.5 |
| The Maverick / The Dark Horse | `prob` −3 / −1.5 |
| The Underdog | `prob` −1.5, 1X2 +2 |
| The Contrarian | `rel_pos` +3, `prob` −0.5 |
| Goal Machine / The Wall / Double Trouble / The Diplomat | over +2 / under +2 / BTTS +2 / draw +2.5 |
| The Wizard | No preferences: uniform over **fixtures**, then over that fixture's outcomes (removes the bias towards fixtures and markets with more outcomes) |
| The Explorer / The Avenger | −2 per earlier pick in the same league / −1.5 per earlier pick in the same market |
| The Magician | Each round, three preferences drawn at random (β uniform in [−2.5, 2.5]) from its round seed |

**Assessed points:**
- **Soft preferences:** specialists never become invalid.
  - Draws exist only in Challenger (2 slots), so The Diplomat peaks at 2 of 9 picks.
  - Scarce unders cap The Wall.
- **No model data:** without a model probability, `edge`, `ev` and `rel_pos` are 0 and `model` takes the market value, so Analysts behave neutrally rather than failing. (Every outcome in the research pool had a model value.)
- **The Contrarian** uses relative disagreement in favour of the outcome only, so a large *negative* disagreement scores 0. It is neither the Mathematician (absolute edge) nor a negative-edge picker.
- **The Wizard and The Magician:** the Wizard is the neutral baseline (no preferences, ever). The Magician has strong preferences that change each round.
- **Uniform-over-outcomes bias:** sampling uniformly over outcomes would favour 1X2 (three outcomes per fixture) and fixtures with more eligible outcomes. The Wizard samples fixtures first.
- **Reproducibility:**
  - Seed = SHA-256(stream, round code, opponent key, strategy version).
  - It is independent of time and edition, so the same inputs always give the same portfolio, and every portfolio is auditable.
  - A later attempt in the same round can only differ if the edition (prices) changed, and nothing unconfirmed is ever kept.
  - The engine never reads results.
- **Versioning:**
  - Strategy weights are a code registry with a version (`opponents-v1`), like `milestones-v1`.
  - Each submission records the opponent key and strategy version in the audit log.
  - A change of weights is a new version for future rounds only.

## 3. Research summary (details in the research report)

- **Data:** a historical replay is not feasible because no historical pre-entry odds exist. Selection behaviour was measured on the one real weekend pool (17 Nov 2026), and results on explicitly simulated scores (market-implied and Goal Model goal rates).
- **Validity:** 10,000 of 10,000 portfolios were production-valid, with 0 mismatches against `selection_blocks` (540 checked steps).
- **Distinctiveness:**
  - no identical portfolios across 95,000 opponent-pair rounds;
  - mean overlap (Jaccard) 0.019;
  - families separate clearly on average probability, model edge and EV, market mix, leagues and markets.
- **Simulated results:**
  - median weekly return 0 for every strategy; recovery 28–43%;
  - under market truth no strategy dominates (mean return 70–99, and 19 of 20 strategies finished anywhere from 1st to 20th);
  - under model truth the Analysts' edge shows (mean 110–124).
  - Results come only from selections and outcomes.
- **Limitations:**
  - one pool reused;
  - independent Poisson goals;
  - bot-only fields;
  - 100 championships;
  - no human-relative standings.

## 4. Identity and entry architecture (CP7.1)

- **Identities:**
  - 20 users created idempotently by an operator CLI command (`RUN_JOBS`).
  - Each has an identity of provider `computer`, subject `cpu-<key>` (never issued by Supabase, so **nobody can sign in as an opponent**), a profile with the approved name (privacy mode public), no email and no role.
  - The names join the reserved-username list so no human can register them.
  - No Supabase account, password or session is created.
- **Classification:** an opponent is an account with a `computer` identity. Leaderboards and the human counts read it with one join, with no new column.
- **Strategy configuration:** the code registry maps opponent key to family, short description and strategy version. Names and descriptions can be refined without touching the history: an entry's strategy version is in its audit record.
- **Principal:**
  - `computer_principal(engine, user_id)` builds a server-side principal only for an account whose identities are exactly one `computer` identity.
  - It refuses everything else, so opponents cannot be impersonated and no human can be acted for.
  - It is used only by the runner. There is no HTTP route.
- **Entry runner (`opponents_entry.enter_round`):** for each active opponent without an entry:
  1. read the round's current edition;
  2. build the portfolio with the engine (seeded);
  3. save the draft (`drafts.save_draft`);
  4. review (`review.review_portfolio`, for rolling rounds);
  5. `confirm_entry` with `idempotency_key = cpu:<round_id>:<key>` and `replace=False`.

  Notes:
  - Every check is the human path's.
  - An opponent that already has an entry is skipped, so reruns never duplicate (one entry per user per round, plus the idempotency key).
  - A refused confirmation (for example, the edition changed between review and confirmation) is retried on the next tick with a fresh draw on the new edition.
  - A validation failure is recorded and alerted. Validation is never bypassed.
  - Each submission is audited: key, strategy version, edition and seed digest.
- **Submission views:** opponents have no Your View, so their submission views use the existing fallback (market) kind.
- **No Your View, drafts UI, celebrations or entitlements are involved.** Opponents follow every lifecycle step (settlement, corrections, refunds, reopening, finalisation) like any entry.

## 5. Timing and failure policy

- **Common entry point:** **T = max(publication + 60 minutes, Friday 10:00 SAST)** for the weekend rolling round.
  - Publication target is Friday 08:00 SAST and is manual. Entries close Sunday 14:00 SAST, with a 15-minute fixture cutoff.
  - At T, every active opponent enters in one runner pass.
  - Opponents see exactly the edition and odds any participant sees at that time, with no privileged prices and no earlier access.
- **Catch-up window: T to min(T + 24 h, entry close).**
  - If the system is unavailable at T, the next tick inside the window enters the opponents still missing.
  - Fixtures already started are excluded by the normal cutoff, exactly as for a human entering then.
  - After the window, opponents skip the round. Nothing is ever entered retrospectively, and the skip is reported in the operations status.
- **Late publication:** T moves with publication. If T + 24 h passes the entry close, the window ends at the entry close.
- **Snapshot change during submission:** the confirmation re-reads the current edition after the locks and compares the reviewed digests. A change refuses that confirmation and the next tick redraws on the new edition. Prices and odds are locked only at confirmation, as for humans.
- **Where it runs:**
  - as one new reconciler step (`computer_entries`), due when an open round is inside its window, enabled by configuration;
  - plus an operator CLI command (`diski9 opponents enter --round <code>`) for supervised and local use.
  - There is no separate scheduler.
- **Locally, before hosting resumes:** the CLI against a disposable database or development rounds, and the test suite (PostgreSQL, with real services). The F1 development-championship runner can include opponents in development rounds.

## 6. Qualification, history and integrity

- **Competitive status:** with opponents active, almost every round reaches five entries, so practice rounds become rare and championships progress weekly even with no humans. This was approved.
- **Effects on human points:** humans compete with up to 20 opponents for the ten points places (150–90). Recovery outside the top ten still earns 75. With few humans, opponents will often fill much of the top ten; in simulation, opponents recover in 28–43% of weeks.
- **Rules unchanged:** corrections, refunds (all-void D-33), reopening and voids treat opponents exactly like humans. Badges, levels and milestones follow automatically. No new scoring rule and no threshold change.
- **History:**
  - every opponent entry is a real, settled entry;
  - history before activation has no opponents, and nothing is back-filled;
  - excluded or inactive opponents keep all history;
  - identities are permanent, and names are not changed after activation without approval (with `username_history` if ever needed).
- **F5 invited Beta:** human-participation evidence counts only accounts without a `computer` identity. The F5 counting reports (operations and acceptance) filter opponents out.
- **Isolation:** entries are per round, so streams never mix. The runner works only in configured streams, and development rounds only where development is shown.

## 7. Leaderboard and portfolio visibility (CP7.2)

**Leaderboard:**
- **Identification:** a small "Computer" chip with an icon next to an opponent's name.
- **Counts:** a line such as "24 entries: 4 participants · 20 computer opponents".
- **Strategy description:** the opponent's one-line description on tap or hover (and in the portfolio view).
- **Layout:** one table, no separate computer leaderboard.

**Portfolio view:**
- Reuses the existing confirmed-entry and settlement components: the nine selections with locked odds, buckets and stakes (40/30/20/10), each prediction's verdict when settled, accumulator outcomes and the gross return.
- Never shown: private research notes, Your View adjustments, personal probabilities, email addresses or user IDs.

**Visibility rules (server-side, in a new read service `portfolios.view`):**
1. The round's entries must have closed (deadline passed or round locked). Before that, nobody's selections are returned, except the viewer's own through existing views.
2. A **computer opponent's** portfolio is visible after close.
3. A **human's** portfolio is visible after close only while that human's sharing setting is **currently on** and the account is active. Switching it off immediately hides every past portfolio, because the check is made at read time and nothing is cached.
4. Anonymous privacy mode shows the portfolio under the anonymous alias.
5. Development rounds are visible only where the server shows development.
6. **Recommended:** viewing portfolios requires a signed-in participant (leaderboards themselves stay public). This limits scraping, and sharing is then "with other participants".

**Request references:**
- Leaderboard rows carry an opaque, per-round reference: a keyed digest of the entry using the existing `auth.crypto.derive`, never an entry or user ID.
- The service resolves it against that round's entries and re-applies every rule.
- Direct requests, history routes and cross-stream references are all checked on the server, so hiding a link is never the control.

**Access points (MVP):**
- the published weekly leaderboard row of a round;
- the championship history.

Pre-results access during the provisional period is an open question (§11).

**Human sharing setting:** one switch on the existing Account privacy page ("Share my confirmed portfolios with other participants after entries close"), off by default, audited.

## 8. Privacy and security

- Opponents hold no personal data and no credentials, and cannot sign in. Only the runner can act for them, through `computer_principal`, with each action audited.
- Portfolio sharing is opt-in, revocable at any time and checked at read time.
  - It exposes only confirmed selections, locked odds, stakes and outcomes.
  - Deleted or suspended accounts are never shown.
  - Account deletion (D-36) removes the setting with the account.
- No portfolio is exposed before entries close, so there is no copying advantage. Opponents gain nothing from human portfolios, since the engine never reads entries.
- Lucy is not a participant and cannot enter.

## 9. Participation configuration: options A, B and C

| | A. Always active | **B. Collective toggle (recommended)** | C. Individual controls |
|---|---|---|---|
| Frontend | None | None (no management UI) | None if configured the same way. A checklist UI would be extra and is not proposed |
| Backend | Runner enters all 20 | Runner reads a per-stream setting plus a **championship-boundary rule** | Same plus a per-opponent boundary rule (membership per opponent) |
| Database | None | **None** | None (configuration list), or a table if managed in the app |
| Configuration | None | `DISKI9_OPPONENTS_STREAMS` (for example `beta`; empty means off), following the existing `DISKI9_JOBS_*` style; default on for Beta | Plus `DISKI9_OPPONENTS_EXCLUDE=wizard,…` |
| Operations | Nothing to do | Change one setting between championships. Changes made mid-championship take effect automatically at the next championship | Same, per opponent |
| Testing | Baseline | About 1–1.5 h more (on, off, mid-championship change, boundary) | About 2–3 h more (per-opponent membership edge cases) |
| Risk | Cannot pause opponents without a code change | Low | An opponent failing its first round of a championship would sit out the rest (needs a rule) |

**Boundary rule (B), derived from existing data, with no stored state:**
- Opponents enter a round if the stream's current championship is in progress **and already contains opponent entries**.
- They do not join a championship in progress that has none.
- When no championship is in progress (the next round starts a new one), they follow the setting.
- So a change always applies between championships, never during one.

**Recommendation: B.** It needs no frontend, no schema and no management interface. C is deferred as a future enhancement (an exclusion list could be added later at modest cost). If even B is unwanted, A is a one-line simplification.

## 10. Schema changes

- **CP7.1: none.** Identity through `user_identities` (provider `computer`); names in `profiles`; strategies in a code registry; provenance in `audit_log`; participation in configuration.
- **CP7.2: one small migration, `app_0012`.**
  - It adds `profiles.portfolio_sharing boolean NOT NULL DEFAULT false` and `portfolio_sharing_changed_at`.
  - A per-human, revocable consent must be persisted.
  - Alternatives considered:
    - reusing `privacy_history` or `privacy_mode`: wrong semantics, since it is a separate consent;
    - entitlement grants: these are product entitlements, so the meaning would be overloaded;
    - browser storage: not authoritative and not cross-device.
  - Downgrade drops the column, which means everyone stops sharing (safe).
  - Opponents need no flag, because classification comes from their identity.

## 11. Open questions for the owner

1. **Portfolio access:** require a signed-in participant (recommended) or allow guests, like leaderboards?
2. **Before results:** should portfolios be viewable between entry close and published results (the provisional period, when the board is private)? Recommended: no, from published results only, for the MVP.
3. **Streams:** opponents in Beta now and in Official later, when official scheduling exists? Development only in development environments?
4. **Timing constants:** T = max(publication + 60 min, Friday 10:00 SAST), and a catch-up window of 24 h capped at entry close?
5. **Opponent chip:** label "Computer" or "CPU", plus an icon (a small robot icon added to the icon set)?
6. **Participation:** confirm option B, with C deferred.
7. **Points distribution:** accept that, with few humans, opponents will often occupy much of the points-paying top ten?
8. **Strategy weights:** accept the `opponents-v1` table in §2 as the starting point (refinable as `opponents-v2` later)?

## 12. Implementation and verification plan

| Checkpoint | Scope | Verification |
|---|---|---|
| **CP7.1** | Engine module and `opponents-v1` registry; identity provisioning CLI and reserved names; `computer_principal`; entry runner (timing, catch-up, boundary rule, idempotency, audit); reconciler step; CLI; F5 human-count filter | Unit (engine: validity on the real pool, reproducibility, preferences, Contrarian, Wizard). PostgreSQL (runner on rolling and fixed-deadline rounds; refusal paths; no duplicate on rerun; edition change; window and skip; toggle and boundary; isolation; impersonation refused; settlement, scoring and achievements for opponents) |
| **CP7.2** | Leaderboard chip, counts and descriptions; `app_0012`; sharing switch; `portfolios.view` service and opaque references; portfolio view (reused components) | Unit (visibility matrix); PostgreSQL (before and after close, sharing on and off, revocation, deleted, anonymous, streams, forged references); browser (leaderboard, portfolio, privacy switch, 390/768/1280 screenshots) |
| **CP7.3** | Integrated regression, documentation, full CI, acceptance | Full CI; evidence map |

## 13. Estimates (hours)

| Checkpoint | Implementation | Testing | Documentation | Owner review |
|---|---|---|---|---|
| CP7.1 | 8–10 | 5–6 | 1 | 1–2 |
| CP7.2 | 7–9 | 5–6 | 1.5 | 1–2 (screenshots) |
| CP7.3 | 1 | 1–2 (plus about 55 min of CI) | 1 | 1 |
| **Total** | **16–20** | **11–14** | **3.5** | **3–5** |

**Total: about 31–38 hours plus owner reviews.** Option A saves about 1–1.5 h and option C adds about 2–3 h. The checkpoint structure stands. CP7.1 and CP7.2 are independent enough to review separately; CP7.2's migration is the only schema change.
