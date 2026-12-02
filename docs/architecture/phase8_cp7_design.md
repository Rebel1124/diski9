# Phase 8 CP7.0: Computer Opponents and Strategy Benchmarking (research, feasibility and refined design)

**Status:**
- **Final design, 2 Dec 2026.** It incorporates:
  - the owner's approved decisions (§0);
  - the name decision (§3.2, option 1 approved);
  - acceptance of `opponents-v1`;
  - the final technical clarifications A–C (§7.2, §5.4, §5.6), each verified against the repository and schema.
- **Formally accepted and closed (owner, 2 Dec 2026)** after ChatGPT's independent review of `57b4056..584994d`. The accepted design is this document at `584994d`. CP7.1 (backend) was accepted and closed on 2 Dec 2026; CP7.2 (leaderboard identification, portfolio access and human sharing) was accepted and closed on 2 Dec 2026 (§15.98–§15.101 of `phase8_implementation.md`). CP7.3 (integrated verification) was accepted on 2 Dec 2026 and **CP7 is closed** (§15.103 of `phase8_implementation.md`; accepted baseline CI 196).
- Nothing here is implemented. No migration, production code, dependency, provider request or infrastructure change was made.

**History:**
- The initial CP7.0 design and research were committed at `850008d`.
- This revision supersedes:
  - the working opponent names;
  - option B (the collective toggle) and the championship-boundary participation rule;
  - the recommendation to show portfolios only from published results.
- The superseded material is kept in §12 as historical evidence.

**Research:** [`../research/computer_opponents.md`](../research/computer_opponents.md); [`../../tools/research/cp7_0/opponents.py`](../../tools/research/cp7_0/opponents.py); [`../research/cp7_0/results.json`](../research/cp7_0/results.json); validation tests in `tests/test_research_cp7_0.py` (28: the original 27 plus the model-coverage test added in this revision).

## 0. Approved product decisions

### 0.1 Foundations (owner, 2 Dec 2026, unchanged)

- **Opponents and leaderboards:**
  - 20 permanent computer opponents in five families of four;
  - genuine A3 portfolios through the existing validation;
  - shared Weekly and Championship leaderboards, with no computer-only leaderboard.
- **Rules and qualification:**
  - the same scoring, championship, badge, level and milestone rules as humans;
  - opponents count towards the five-entry competitive minimum;
  - bot-only rounds and championships are permitted;
  - opponents may win.
- **Integrity:**
  - settlement on real results;
  - no fabricated results or manipulated rankings;
  - immutable confirmed entries;
  - strict Development, Beta and Official isolation.
- **Exclusions:**
  - opponents never count towards the F5 invited-Beta human participation requirements;
  - no LLM or AI cost, avatars, profile pages, analytics dashboards, self-learning or real money;
  - Lucy never competes.

### 0.2 Final decisions (owner, 2 Dec 2026, after the CP7.0 review)

| Decision | Approved |
|---|---|
| Portfolio access | Signed-in viewers only |
| Portfolio visibility | Immediately after the **entire round** closes to entries; also during play, after results and in history |
| Streams | Beta now; Official only when Official competition activation is authorised; Development in development environments |
| Submission timing | Friday 10:00 SAST, with late-publication and bounded catch-up (§5) |
| Identification | "Computer" label with a small robot icon |
| Participation | **Option A:** all 20 are permanently active in the applicable streams |
| Championship points | Opponents may occupy any position, including every points-paying one |
| Strategy weights | `opponents-v1` **accepted** as the initial strategy configuration (ChatGPT inspected the weights and evidence; no further calibration or simulation) |
| Names | The South African names in §3. **Option 1 approved** for the three names containing `&` and `'` (§3.2) |

**Not required (recorded as optional future enhancements only; no tables, interfaces or infrastructure for them):**
- individual inclusion or exclusion;
- a collective toggle;
- a management screen;
- championship-specific membership;
- participation thresholds based on human numbers;
- retirement;
- inferring participation from earlier entries.

## 1. Repository verification (identity and entry)

Each claim below was checked in the current source and migrations.

| Question | Finding (file) | Result |
|---|---|---|
| Is a `computer` identity compatible? | `app.user_identities`: `provider ~ '^[a-z0-9_-]{2,32}$'`, `subject` 1–255 characters, `UNIQUE (provider, subject)`, cascade with the user (`app_0001`). F1 already stores provider `development` this way (`dev_championship.ensure_participants`). | Compatible: provider `computer`, subject = the stable opponent key (§3). |
| Can opponents sign in? | The only provider is `SupabaseAuthProvider` (`name = "supabase"`, `auth/provider.py`). `accounts.ensure_app_user` maps only the provider's own verified identity (provider + subject), and sessions are created only through that sign-in. No code path issues a `computer` identity or a session for one. | **No.** No Supabase account, password, email or session is ever created. |
| Can the principal act for humans? | The `participant_principal` pattern (F1) refuses any account whose identities are not exactly the expected provider. `computer_principal` does the same for `computer`: exactly one `computer` identity, a subject in the code registry, account `active`. It has no HTTP route and is used only by the runner. | **No.** Any account with a `supabase` identity is refused. |
| Can humans impersonate opponents? | Humans cannot create or link a `computer` identity (sign-in creates `supabase` identities only). Names: see the row below. The "Computer" label is derived **server-side from the identity**, never from the name. | **No.** A look-alike name never gets the label. |
| Do the approved names fit? | `app.profiles.username`: `char_length 3–24` and `^[A-Za-z0-9][A-Za-z0-9 ._-]*[A-Za-z0-9]$` (`app_0001`, repeated in `auth/usernames.py`). All 20 names are 11–17 characters, but **"Rusk & Research", "Pap & Points" and "Sho't Left Sindi" violate the character rule** (`&`, `'`). This was confirmed with `usernames.validate`; the other 17 names, and the stored forms in §3.2, pass. | **Decided: §3.2 option 1** (compliant stored usernames, approved names displayed from the registry; no schema change). |
| Do reserved names work? | `usernames.RESERVED` is an exact-skeleton list (lower case, separators removed, common substitutions mapped) plus three prefixes. | Adding each opponent's display and stored-name skeletons prevents humans registering them (§3.2). |
| Does stream isolation hold? | Accounts are global, as for humans. Entries belong to a round, and the stream comes from the round (`competition.stream_of`). Leaderboards, championships and achievements are read per stream (`leaderboards._visible`, `_outside_stream`). Official is **code-gated**: `jobs/config.AUTOMATABLE_STREAMS = {development, beta}`, and `DISKI9_JOBS_STREAMS=official` is refused. | Holds without change. The runner uses the same gate, so Official opponents start only with the separately approved activation. |
| Are entry protections intact? | `entries.confirm_entry` authorises `SUBMIT_ENTRY`, requires an active account, locks the round and entry, re-reads the current edition after the locks, and checks the deadline by `clock_timestamp()` (`_check_open`), the fixture cutoffs (`_check_fixture_cutoffs`) and the reviewed digests (rolling). The `app_0010` triggers allow one irrevocable submission. A reused idempotency key with a different portfolio raises `IdempotencyMismatch`. | Opponents use this function unchanged, so every protection applies. |
| Is the strategy version auditable? | `ops.record_audit(..., after={...})` (JSONB) already audits F1 tooling. `submissions` keeps `submitted_at`, `snapshot_id`, `inputs_hash` and the config, model and rules versions. | Yes: audit rows carry the opponent key, strategy key and version, pool fingerprint, seed digest and outcome. |
| Is any schema change needed for CP7.1? | Identity uses `user_identities`; profile and alias use `profiles` (alias `Anonymous 91000001`–`91000020`, matching the alias rule); strategies sit in a code registry; provenance goes to `audit_log`; participation needs nothing (option A). | **None**, provided the owner accepts §3.2. Relaxing the username rule instead (§3.2, option 2) would need a migration and is not recommended. |
| Do celebrations need handling? | `celebrations.pending` and `acknowledge` run only for a signed-in viewer's page. The `app_0011` baseline rows exist only for accounts that pre-date the migration. | No special handling: opponents never see cards and create no rows. |
| Do achievements need handling? | Badges, levels and milestones are calculated live from published results for any participant, per stream. | They follow automatically, with the same rules as humans. |

## 2. Strategy engine

**One pure module** (CP7.1: `src/diski9/challenge/opponents.py`, next to `scoring.py` and `milestones.py`), with no database access and no knowledge of results or other entries. The research prototype is the reference implementation.

### 2.1 Features

All features are bounded and computed per eligible outcome within its bucket.

| Feature | Definition | Range | Without a model probability |
|---|---|---|---|
| `prob` | Position in the bucket's market-probability band, `(p − lo)/(hi − lo)` | 0–1 | (market data always exists) |
| `model` | The same position for the Goal Model probability | 0–1 | **0.5** (middle of the scale) |
| `edge` | `(p_model − p_market) / 0.10`, clipped | −1–1 | **0** |
| `ev` | `(p_model · odds − 1) / 0.25`, clipped | −1–1 | **0** |
| `rel_pos` | `max(0, ln(p_model / p_market)) / ln 1.5`, clipped; never negative | 0–1 | **0** (no evidence of disagreement) |
| Market flags | 1X2, draw, over, under, BTTS, goals | 0 or 1 | — |

### 2.2 Draw and weights

- Slots are filled bucket by bucket (A, then B, then C).
- Each slot is drawn among the outcomes the **production `selection_blocks`** leaves open (CP7.1 calls it directly; the research's faster equivalent matched it on all 540 checked steps).
- The weight is `exp(Σ βₖ fₖ + λ_league · same-league picks + λ_market · same-market picks)`.

**Weights (`opponents-v1`):**
- strong preference 3 (about 20× between extremes);
- moderate 1.5 (about 4.5×);
- market preference 2 (about 7×);
- draw preference 2.5;
- Sho't Left Sindi λ_league = −2;
- Now-Now Nandi λ_market = −1.5;
- Vuvuzela Vibes: each round, three preferences drawn from its round seed, with β uniform in [−2.5, 2.5].

The per-opponent table is in §3.

### 2.3 Clarifications

**Completability: a guarantee, distinguished from the evidence.**
- *Guarantee (conditional):*
  - if the eligible pool admits at least one complete valid portfolio, every draw keeps one available, because a draw is made only among outcomes that `selection_blocks` leaves completable;
  - so, by induction, the build always completes;
  - this holds only for a correct `selection_blocks` and a pool that does not change during the build (the build is in-memory and instantaneous).
- *Evidence:* the 10,000 of 10,000 valid portfolios and 0 mismatches in 540 steps support the implementation's correctness. They are not a proof that the engine can never fail.
- *What can still fail, and how each case is handled safely:*

| Case | Behaviour |
|---|---|
| Empty or infeasible pool (for example, fewer than nine usable fixtures after cutoffs) | The engine returns a typed "no valid portfolio" result before drawing anything: no partial portfolio, no exception escaping. The attempt is audited, and that opponent tries again on the next tick only if the pool has changed (§5.4) |
| Stale pool (the edition changed, or a fixture passed its cutoff between the draw and confirmation) | `confirm_entry` refuses. The next attempt uses the new pool (§5.4) |
| Any other validation refusal | Audited and alerted. Never bypassed |

- **The production validator stays authoritative:** the engine's output is only a proposed draft. It enters only through `drafts.save_draft`, then `review.review_portfolio` (rolling rounds), then `entries.confirm_entry`, exactly as for a human.

**Neutral benchmark (Howzit Hendrik, formerly The Wizard).**
- *Definition:* for each slot, choose a **fixture** uniformly among the fixtures with at least one completable outcome in that slot's bucket, then choose uniformly among **that fixture's** completable outcomes in the bucket.
- There are no preferences and no market weighting.
- *What it removes:* the bias towards fixtures with more eligible outcomes.
- *What it does not remove:* market frequency still follows how often each market has an in-band outcome. On the research pool:
  - 1X2 44% (Home 21.8%, Away 13.5%, Draw 8.8%);
  - Over/Under 29%;
  - BTTS 27%.
- This is the accepted benchmark definition: "a random valid portfolio, fixture-balanced". No further optimisation is proposed.

**Missing model data.**
- Without an independent model probability, the outcome's model features take the neutral values in §2.1. They are constants, so model-based opponents express no model preference for it.
- A market-implied probability is **never** substituted for the model and never shown as a model estimate.
- *Correction to the research prototype:*
  - `features()` filled `model` with the market value when the model was missing;
  - that branch was never exercised, because all 413 research outcomes had model probabilities, so no reported result changes;
  - CP7.1 implements the neutral rule above, with a unit test;
  - the attempt audit records the number of outcomes in the pool that had model coverage.

**Shared match outcomes (research).**
- `simulate_scores` draws **one** 90-minute scoreline per fixture per simulated week and scenario.
- Every opponent's selection on that fixture is settled with the production `outcome_wins` against that same scoreline, so 1X2, BTTS and Over/Under are consistent with each other.
- In production, settlement uses the real results through the existing services.

**Reproducibility and versioning.**
- Seed = SHA-256("diski9-opponents", stream, round code, **opponent key**, **strategy version**).
- The seed never includes a display name, an attempt number or the time.
- `opponents-v1` is a code registry like `milestones-v1`.
- A change of weights is a new version that applies to **future rounds only**. Confirmed portfolios and results are never modified.
- Opponents are never tuned towards leaderboard positions or human placement.

## 3. Opponents, names and stable identifiers

### 3.1 Registry

- The opponent key is the **stable identity**: it is the `user_identities.subject`, the seed input and the audit key. It never changes.
- The display name and personality are presentation only.
- Strategy configurations are unchanged from the research, in the same order. Research keys are given for the evidence mapping.

| Key | Display name | Family | Factual strategy (`opponents-v1`) | Personality (humorous) | Research name (key) |
|---|---|---|---|---|---|
| `opp01` | Stoep Sitter Sam | Conservatives | Strong preference for higher probabilities (`prob` +3) | Watches from the porch and waits for certainty. | Captain Cautious (`captain_cautious`) |
| `opp02` | Tannie Two-Nil | Conservatives | Moderate preference for higher probabilities (`prob` +1.5) | Auntie likes a tidy, safe scoreline. | The Guardian (`guardian`) |
| `opp03` | Rooibos Ronnie | Conservatives | Higher-probability match-result selections (`prob` +1.5, 1X2 +2) | Calm, steady and never overheated. | The Banker (`banker`) |
| `opp04` | Vetkoek Vincent | Conservatives | Higher-probability goals markets (`prob` +1.5, goals +2) | Comfort-food picks every time. | Safe Hands (`safe_hands`) |
| `opp05` | Kasi Codebook | Analysts | Favours positive model-estimated EV (`ev` +3) | The township's resident football numbers expert. | The Professor (`professor`) |
| `opp06` | Rusk & Research | Analysts | Favours positive probability edge (`edge` +3) | Dunks into the data every morning. | The Mathematician (`mathematician`) |
| `opp07` | Biltong Breakdown | Analysts | Favours model-estimated success probabilities (`model` +3) | Chews over every detail slowly. | The Statistician (`statistician`) |
| `opp08` | Chakalaka Charts | Analysts | Balances model probability and EV (`model` +1.5, `ev` +1.5) | Spicy stats, served hot. | The Tactician (`tactician`) |
| `opp09` | Gatvol Gary | Risk Takers | Strong preference for lower probabilities (`prob` −3) | Never afraid to back the underdog. | The Maverick (`maverick`) |
| `opp10` | Spreadsheet Sbu | Risk Takers | Prefers less-fancied match-result selections (`prob` −1.5, 1X2 +2) | Has a tab for every team. | The Underdog (`underdog`) |
| `opp11` | Kwaito Kickoff | Risk Takers | Favours positive relative disagreement between model and market (`rel_pos` +3, `prob` −0.5) | High energy from the first whistle. | The Contrarian (`contrarian`) |
| `opp12` | Lekker Longshot | Risk Takers | Moderate preference for lower probabilities (`prob` −1.5) | Always looking for a lekker surprise. | The Dark Horse (`dark_horse`) |
| `opp13` | Krugerrand Kenny | Market Specialists | Prefers Over 2.5 goals (over +2) | Only deals in gold-standard selections. | Goal Machine (`goal_machine`) |
| `opp14` | Spaza Spreads | Market Specialists | Prefers Under 2.5 goals (under +2) | Knows the price of everything on the shelf. | The Wall (`the_wall`) |
| `opp15` | Pap & Points | Market Specialists | Prefers Both Teams to Score markets (BTTS +2) | Loads up on football predictions. | Double Trouble (`double_trouble`) |
| `opp16` | Stokvel Steve | Market Specialists | Prefers draws (draw +2.5) | Pools the information and shares out the insights. | The Diplomat (`diplomat`) |
| `opp17` | Howzit Hendrik | Unpredictables | Neutral random eligible selections (fixture-balanced, §2.3) | You never know what he'll say next. | The Wizard (`wizard`) |
| `opp18` | Sho't Left Sindi | Unpredictables | Prefers diversity across leagues (λ_league −2) | Always ready for a quick football detour. | The Explorer (`explorer`) |
| `opp19` | Now-Now Nandi | Unpredictables | Prefers diversity across markets (λ_market −1.5) | She'll decide now-now, which could mean anytime. | The Avenger (`avenger`) |
| `opp20` | Vuvuzela Vibes | Unpredictables | Randomly varies selection preferences each round (3 random β) | Loud, chaotic, impossible to ignore. | The Magician (`magician`) |

**Presentation rules:**
- The factual strategy and the personality are kept separate in the registry and in the interface. The strategy is labelled "Strategy"; the personality is shown in quotation marks as "Personality".
- A fixed footnote in the portfolio view reads: "Computer opponents follow fixed selection rules and have no extra information."
- Personalities never imply performance, knowledge or abilities.

### 3.2 Names containing `&` and `'` (decided: option 1, owner, 2 Dec 2026)

The database username rule rejects three approved names. Option 1 was approved; options 2 and 3 are kept below for the record.

| Stored username (account record) | Displayed everywhere |
|---|---|
| Rusk and Research | Rusk & Research |
| Pap and Points | Pap & Points |
| Shot Left Sindi | Sho't Left Sindi |
| The other 17 | Stored and displayed exactly as approved |

- Display uses the existing opponent registry and the central name resolver.
- There is no username-constraint migration and no general-purpose display-name system.

1. **Approved: registry display names, no schema change.**
   - Each opponent's stored username is a rule-compliant form, used only as the account record:
     - "Rusk and Research";
     - "Pap and Points";
     - "Shot Left Sindi";
     - the other 17 names are stored exactly as approved.
   - Everything users see comes from the registry, by opponent key. The single place where leaderboards resolve public names is `auth.accounts.leaderboard_names`, which serves the weekly (official and provisional) and championship boards; CP7.2 adds a server-side override there for accounts with a `computer` identity. The portfolio view uses the same function.
   - Effects:
     - every approved name is shown exactly, escaped by Dash like any text;
     - a future rename is a code change that applies consistently in current and historical views, because the identity, seed and history are keyed by `user_id` and opponent key, never by name;
     - `entries.public_name_at_lock` keeps the stored username. It is not shown for computer accounts.
2. *Not chosen:* relax the username rule (a migration of the `profiles` CHECK, changing D-05 for every human).
3. *Not chosen:* adjust the three names.

**Reserved names:**
- The skeletons of all 20 display names and of the three stored forms join `usernames.RESERVED`, for example `ruskresearch` and `ruskandresearch`.
- Provisioning checks every reserved skeleton against existing profiles. If a human already holds a conflicting name, it **reports the conflict**, skips only that opponent and never renames or modifies the human account.
- Reservation applies to new registrations and renames through `usernames.validate`; existing accounts are not changed.

## 4. Identity and entry architecture (CP7.1)

**Provisioning.** The runner idempotently ensures the 20 accounts before each pass. Each gets:
- `users.status` `active`;
- one `computer` identity (`subject` = opponent key);
- a profile (the stored username from §3.2, privacy mode `public`, alias `Anonymous 910000NN`);
- no `user_private` email, no role, no terms acceptance, no entitlement and no session.

Creation is audited (`computer_opponents.created`). An operator CLI (`diski9 opponents ensure`, `RUN_JOBS`) does the same on demand.

**Classification.** An opponent is an account with a `computer` identity, read with one join. There is no new column.

**Principal.** `computer_principal(engine, user_id)`:
- accepts only an active account whose only identity is `computer` with a registry key;
- refuses everything else;
- is server-side only, with no HTTP route;
- marks its actions `via = computer-runner` in audit.

**Entry runner (`opponents_entry.enter_round`).** For each opponent **without a confirmed entry** in the round, in **its own transaction**:
1. read the round's current edition and the fixtures still open (the human draft path's availability rules);
2. compute the pool fingerprint (§5.4) and build with the fixed seed;
3. `drafts.save_draft`;
4. `review.review_portfolio` (rolling rounds);
5. `entries.confirm_entry(..., idempotency_key = "cpu:<round_id>:<opponent key>", replace = False, reviewed = <digests>)`.

Notes:
- Every validation, cutoff, deadline, lock and digest check is the human path's.
- There is no parallel entry or settlement engine.
- An opponent with a confirmed entry is skipped forever in that round. The irrevocable-submission triggers and `IdempotencyMismatch` make replacement impossible even by mistake.

**Submission views.** Opponents have no Your View, so they use the existing market fallback record.

**Lifecycle.** Settlement, corrections, refunds (D-33), reopening, voids, scoring, championships, badges, levels and milestones treat opponent entries exactly like human entries.

**F5 counting.** Human-participation evidence (operations and acceptance reports) counts only accounts **without** a `computer` identity.

## 5. Submission timing and failure handling

### 5.1 Definitions

These are read from the round row at every tick. No timing state is stored.

| Symbol | Meaning |
|---|---|
| P | `rounds.published_at` (manual publication; target Friday 08:00 SAST) |
| C | `rounds.deadline_at`, the round's entry close (rolling: Sunday 14:00 SAST) |
| W | `rounds.window_start_at` (rolling: Friday 00:00 SAST) |
| N | 10:00 SAST on the SAST calendar date of W (for weekend rounds, Friday 10:00 SAST) |
| **T** | **max(N, P + 60 min)**: the scheduled submission time |
| **E** | **min(T + 24 h, C)**: the end of the catch-up window |

### 5.2 Rule

- Opponents may attempt to enter only while `status = 'open'`, `P` is set, and **T ≤ now < E**.
- They submit at the first scheduler tick at or after T. The recorded `submitted_at` is the actual time.
- If `T ≥ C`, there is **no attempt**: publication came too close to entry close. The round is recorded as skipped ("published too late for computer entries") in the operations status.
- After E, the remaining opponents skip the round. Nothing is ever entered retrospectively.

### 5.3 Cases

| Case | Behaviour |
|---|---|
| Normal: P = Fri 08:00 | T = Fri 10:00; E = Sat 10:00 |
| Late: P = Fri 11:30 | T = Fri 12:30; E = Sat 12:30 |
| Very late: P = Sat 20:00 | T = Sat 21:00; E = min(Sun 21:00, Sun 14:00) = Sun 14:00 |
| Too late: P = Sun 13:30 | T = Sun 14:30 ≥ C, so no attempt; skip reported |
| Schedule change: an operator moves C, or a postponement changes the status | Recomputed at the next tick. A shorter C shortens E. A postponed round (`status ≠ open`) gets no attempts. Confirmed entries are never touched |
| System down at T, back at Fri 16:00 | Entered at Fri 16:00 on the then-current edition. Fixtures already inside their cutoff are unavailable, exactly as for a human entering then |
| Development rounds (`round dev-open`, arbitrary windows) | The same formula. The CLI accepts an explicit time override **only** for development rounds (`require_development`) |

### 5.4 Retries: reproduction versus regeneration

**Inputs and the fingerprint (clarification B, verified).**

Everything that affects weights or eligibility comes from one immutable edition plus the clock:

| Input | Where it comes from |
|---|---|
| Market and model probabilities, reference odds, market and outcome | `snapshot_offers` |
| League and kickoff | `snapshot_fixtures` |
| Bucket bands | `config_version`, fixed for the round |

- The edition rows are insert-only (`round_snapshots`, `snapshot_fixtures` and `snapshot_offers` are HISTORY tables). Each edition is written once and never updated.
- `snapshots.load_snapshot` recomputes `RoundSnapshot.fingerprint` (round, kind, `snapshot_at`, `config_version`, and per outcome its key, market probability, odds, model probability, bookmaker groups and latest observation) and refuses a mismatch.
- So the edition's `snapshot_id` plus that existing fingerprint pin every value.
- The only time-dependent input is which fixtures are still before their cutoff.

**Definitions:**
- **Pool fingerprint F** = SHA-256 of (`snapshot_id`, `RoundSnapshot.fingerprint`, the sorted fixture ids still open, strategy version).
  - This reuses the existing fingerprint. There is no new hashing scheme and nothing new to persist: F is recorded only in the attempt audit (§5.6).
- **Seed S** = SHA-256(stream, round code, opponent key, strategy version), fixed for the round.
- **Canonical order:** the candidate list is sorted by the outcome key (fixture id, market, outcome) before any weight is computed. Results never depend on database row order or dictionary order.
- **Draw:**
  - one `Generator(PCG64(S)).random()` value per slot, mapped through the cumulative weights of the sorted candidates;
  - the PCG64 bit stream is stable across NumPy versions, unlike convenience methods such as `choice`;
  - Vuvuzela Vibes draws its per-round preferences from the same generator first, in a fixed order.
- **Result:** identical strategy version, S and F reproduce the identical portfolio. A unit test pins this with a fixed snapshot.
- **Regeneration** happens only when F changes (a new edition, or a fixture passing its cutoff), and only for an opponent with **no confirmed entry**. A confirmed opponent is never rebuilt (§4).

| Situation | Action |
|---|---|
| **Reproduction:** same S and an unchanged F (for example, a transient database error, lock timeout or tick interruption) | The retry rebuilds and submits the **identical** portfolio |
| **Legitimate regeneration:** confirmation refused because the snapshot became stale (new edition, expired price, fixture past its cutoff), so F has changed | The next tick builds on the new F. The new portfolio may differ, because the eligible candidate pool differs, not because of any choice |
| Refusal with an unchanged F that is not transient (should be impossible) | Audited and alerted. **No retry until F changes.** The seed is never altered |

**Safeguards:**
- **No re-rolling:**
  - there is no attempt counter in the seed, no seed override, no "regenerate" command, and the engine never evaluates portfolio quality;
  - so a failure can never be used to search for a preferred portfolio.
- **At most one attempt** per opponent per tick, and only inside [T, E).
- **Already confirmed portfolios** are never regenerated, replaced or withdrawn: `replace = False`, the irrevocable triggers and the idempotency key all enforce this.
- **Failures are isolated:** each opponent has its own transaction, so a failure never affects another opponent's confirmed entry.
- **Audit:** every attempt is audited before and after (§5.6). The submission records `submitted_at` and `snapshot_id`.
- **Missed rounds:** a missed or failed round has no effect on later rounds, because no participation state exists.

### 5.5 Where it runs

- **One new reconciler step, `computer_entries`:**
  - due when an open round in an automated stream is inside [T, E) and at least one opponent lacks an entry;
  - it runs in the existing tick (`jobs.reconciler`), with no new scheduler or worker;
  - streams: the existing `DISKI9_JOBS_STREAMS` ∩ `AUTOMATABLE_STREAMS` (Development, Beta). Official is refused by code until its activation.
- **Operator CLI:**
  - `diski9 opponents enter --round <code>`: the same runner, same window, `RUN_JOBS`;
  - `diski9 opponents status --round <code>`: which opponents entered, skipped or failed, and why.
- **Local testability (no F3 infrastructure):**
  - T and E are a pure function, unit-tested with explicit times;
  - the runner and step are tested against the disposable PostgreSQL cluster with real services, using rounds whose times are set relative to the database clock (the established test pattern);
  - the F1 development-championship runner can include opponents in development rounds;
  - nothing needs hosting.

### 5.6 Attempt audit persistence (clarification C)

`confirm_entry` runs in **its own transaction** (`transaction(engine)` inside the service). So the runner never writes audit inside it. It writes two audit records, each in its own short committed transaction, through the existing `ops.record_audit` into the insert-only `audit_log` (HISTORY, JSONB `after`, `job_run_id`).

**1. Before the attempt: `computer_entry.intent`.**
- Contents: opponent key, strategy key and version, F, seed digest, portfolio digest (the nine outcome keys) and model coverage.
- It is committed **before** `confirm_entry` is called. If it cannot be written, **no attempt is made** and the step reports the failure.
- So no submission can exist without its provenance.

**2. After the attempt: `computer_entry.outcome`.**
- Contents: `confirmed` (with the submission id), `stale` (refused because the edition changed or a fixture passed its cutoff), `transient` (database unavailable, lock timeout, serialisation failure), `unexpected` (any other refusal) or `infeasible`.
- It is written after `confirm_entry` has committed or rolled back. A rolled-back entry transaction therefore **cannot erase** the failure evidence.

**Properties:**
- **Successful submissions are committed independently** by `confirm_entry`. A later audit failure never affects them.
- **Failure handling never modifies an entry.** Its only write is the audit row. The runner never calls `withdraw` or `replace`, and skips opponents with a confirmed entry before anything else.
- **An audit persistence failure is reported safely:**
  - it is caught, logged and returned as a failed step outcome in the existing tick report (`job_runs`), which the operations notifier alerts on;
  - the runner continues with the other opponents.
- **Missing outcome record:** if an intent has no outcome record and no submission exists, the next tick treats it as transient. This is safe because a retry with the same F rebuilds the **identical** portfolio (§5.4), so a lost audit record can never enable a search for alternative portfolios.
- **Retry decision:** read the opponent's latest outcome for the round from `audit_log` (`target_type = 'computer_entry'`, `target_id = '<round_id>:<opponent key>'`). Retry when it is `transient`, or when F has changed. Do not retry `unexpected` or `infeasible` with an unchanged F.
- **No attempt-tracking table** is needed.

## 6. Qualification, history and integrity

- **Competitive rounds:** with 20 opponents, practically every round reaches five entries, so championships progress weekly even without humans. This was approved.
- **Points:**
  - humans and opponents compete for the ten points places (150–90);
  - recovery outside the top ten earns 75;
  - with few humans, opponents will often hold much of the top ten. This was approved.
- **Rules unchanged:** there is no new scoring rule and no threshold change.
- **History:**
  - every opponent entry is a real, settled entry;
  - nothing is back-filled before activation;
  - identities are permanent;
  - display-name refinements never change identity (§3.2).
- **Isolation:** entries belong to rounds, and rounds belong to streams. Official participation starts only with Official activation.

## 7. Leaderboard and portfolio visibility (CP7.2)

### 7.1 Leaderboard presentation

- **Identification:** a small "Computer" chip with a robot icon (added to the existing icon set) next to the name. The chip is derived from the identity on the server.
- **No preferential treatment:** the same row style, font and order as humans.
- **Counts:** for example "24 entries · 4 participants · 20 computer". Counts are aggregate and already public as an entry total.
- **Descriptions:** strategy and personality appear in the **portfolio view**, not in leaderboard rows.
- **Layout:** one mixed table. The existing design and responsive layout are kept, with no profile pages or avatars.

### 7.2 Visibility policy (approved)

| Round state | Others' portfolios |
|---|---|
| Entry window open (`now < C`, whatever the status) | Not accessible |
| Entire entry window closed (database `now ≥ C`, round published, not `draft` or `postponed`) | Eligible confirmed portfolios visible |
| Matches in progress | Visible |
| Results published | Visible |
| Historical rounds | Visible |

- **"Closed" is keyed only on the immutable deadline** (clarification A, below), not on status. Visibility does not wait for the lock job.

**Clarification A: postponement, reopening and deadline changes (verified in source and migrations).**

| Safeguard | Evidence | Effect |
|---|---|---|
| The deadline is set once | `app.set_once()` trigger on `rounds.deadline_at` (`app_0001`, re-created with `deadline_at` in `app_0003` and `app_0006`, the current head's trigger) | C can never be extended or moved after publication. There is no deadline-extension path |
| The database refuses late submissions | `app.submission_deadline_guard()` (`app_0001`): a submission insert requires `status = 'open'` **and** `transaction_timestamp() < deadline_at`. `confirm_entry._check_open` repeats this under the round lock with `clock_timestamp()` | Once `now ≥ C`, no entry can be accepted for that round, whatever its status |
| Status leaves `open` only by locking | The only `set_status` callers: publish (`draft → open`), `lock_round` (`open → locked`, **refused before the deadline**), settlement (`→ settling`, `→ final`), `corrections.reopen_round` (`final → settling`) | No path sets a published round back to `open`. No service sets `postponed` or suspends a published round: the `POSTPONE_ROUND` capability exists, but no service implements it |
| Reopening is for settlement corrections only | `reopen_round` requires `final` and sets `settling`. Rolling rounds also have the one-irrevocable-submission triggers (`app_0010`) | A reopened round re-settles existing entries. It never accepts entries (the submission guard requires `open`) |
| Suspension and cancellation | Account suspension is per user. A round void or cancellation is a designation on settled entries | Neither reopens entry |

**Conclusion: no gap.**
- Revealed portfolios can never be copied into a new entry for the same round, because the deadline is immutable and enforced by a database trigger.
- A temporarily non-open round cannot expose portfolios early: the predicate requires `now ≥ C`, so even a hypothetical future "postponed before the deadline" state stays hidden until the original immutable deadline. Draft and postponed rounds are excluded outright, as on the existing boards.
- Any future feature accepting entries after C would need a new round with its own deadline.
- **No new state, table or migration.** CP7.2 tests pin the predicate at the boundary, and a regression test pins the set-once deadline and the trigger refusing a submission after C.
- Entries committed in the instant around C (a confirmation that passed `_check_open` just before C) appear as soon as they commit. They were made without sight of any portfolio.
- Per-fixture cutoffs do not count as closure: during the window, every selection stays hidden.

**Eligible portfolio:**
- a confirmed (locked) submission;
- **and** either:
  - the owner is a computer opponent;
  - the owner is an active human whose sharing setting is **currently on** (checked at read time, so revocation also hides history immediately);
  - or the owner is the viewer.
- Deleted or suspended accounts are never shown.
- **Viewer:** a signed-in, active account. Guests get "Sign in to view confirmed portfolios".
- **Name:** shown through `leaderboard_names`, so anonymous-at-lock and retroactive anonymity apply.

### 7.3 Discovery between entry close and results (the simplest option)

- **The problem:** rolling rounds keep the provisional board private until a score set is published (`leaderboards._private_provisional`): no ranks, no other rows. That rule stays.
- **The solution:** a small **unranked "Confirmed portfolios" list** in the same Weekly Leaderboard panel, shown to signed-in viewers after closure and before publication.
- It lists **only eligible portfolios** (computer opponents and humans who share):
  - in alphabetical order;
  - with the Computer chip;
  - plus the participant and computer counts;
  - with no position, points, returns, settled counts or championship information.
- Humans who do not share are **not named**. They appear only in the aggregate count.
- **After publication:** the list is replaced by the normal ranked board, and names whose portfolios are eligible become links. Championship history reuses the same links.

### 7.4 Portfolio content

The view **reuses the existing confirmed-entry card** (My Challenge):
- the nine selections, locked odds, buckets and allocations (40/30/20/10);
- for opponents, the strategy and personality lines and the fixed footnote.

**Settlement verdicts, accumulator outcomes and returns are shown only once the round has a published score set** (the existing publication rule). Before that, there is no provisional settlement, so no unpublished result leaks.

**Never shown:**
- Your View adjustments, personal probabilities and submission-view analytics;
- emails and internal IDs;
- operational information.

There is no live dashboard, live ranking or new polling.

### 7.5 Server-side service: `portfolios`

- `portfolios.closed_list(engine, round_id, viewer)` and `portfolios.view(engine, round_code, ref, viewer)` apply **every** rule above on each request:
  - signed-in viewer;
  - round visible in the requested stream (Development only where development is shown, via the existing `include_development` gate);
  - closure;
  - eligibility;
  - current sharing;
  - account status;
  - settlement disclosure only after publication.
- **Reference:** `ref` = a keyed digest (`auth.crypto.derive(app secret, "portfolio-ref", round id + entry id)`, truncated).
  - It reveals no ID.
  - It is resolved only among **that round's** entries, so a reference from another round or stream resolves to "not found".
  - **The reference is not authorisation:** a guessed or leaked reference passes the same checks.
- **Direct requests, history routes, privacy changes and cross-stream requests** all go through these functions, so hiding a link is never the control.

### 7.6 Human sharing setting

- One switch on the existing Account privacy page: "Share my confirmed portfolios with other signed-in participants after entries close".
- It is off by default, audited and revocable, and applies to current and past portfolios.
- Opponents need no flag.

## 8. Privacy and security

- Opponents hold no personal data or credentials and cannot sign in. Only the runner acts for them, with every action audited.
- No selection of anyone is visible while the round accepts entries, so there is no copying advantage. The engine never reads entries or results.
- Sharing is opt-in, revocable and checked at read time. Account deletion (D-36) removes the setting with the account.
- Lucy is not a participant.

## 9. Schema changes

- **CP7.1: none** (§3.2 option 1 approved).
- **CP7.2: one small migration, `app_0012`.**
  - It adds `profiles.portfolio_sharing boolean NOT NULL DEFAULT false` and `portfolio_sharing_changed_at`.
  - A per-human, revocable consent must be persisted, and no existing column has that meaning: `privacy_mode` and `privacy_history` describe anonymity; entitlements are product grants.
  - Downgrade drops the columns, which means everyone stops sharing (safe).

## 10. Implementation plan and revised estimates

| Checkpoint | Scope | Verification |
|---|---|---|
| **CP7.1** Opponents and automated entry | Engine and `opponents-v1` registry (stable keys, names, descriptions); neutral missing-model rule; provisioning and reserved names; `computer_principal`; runner (T and E, fingerprint retries, isolation, audit); reconciler step; CLI (`ensure`, `enter`, `status`); F5 human-count filter | **Unit:** engine validity on the real pool, reproducibility, (S, F) determinism, infeasible pool, missing model, neutral benchmark, timing table §5.3. **PostgreSQL:** runner on rolling and fixed rounds; reruns never duplicate; stale edition regenerates; a transient failure reproduces; one opponent's failure isolated; window and skip; too-late publication; Official refused; principal refuses humans; settlement, scoring and achievements for opponents |
| **CP7.2** Leaderboard and portfolios | Chip, icon and counts; `leaderboard_names` override; `app_0012`; sharing switch; `portfolios` service and references; closed-interval list; portfolio view (reused card) | **Unit:** the visibility matrix (§7.2) × viewer, owner, sharing, status and stream. **PostgreSQL:** open versus closed boundary at C (before the lock job); sharing on, off and revoked; history; deleted and suspended; anonymous; forged, foreign-round and cross-stream references; no settlement before publication. **Browser:** list, board, portfolio and privacy switch at 390/768/1280 |
| **CP7.3** Integrated verification | Lifecycle with opponents and humans; competition and history regressions; privacy and security review; full CI; evidence map | Full CI (about 55 min) |

**Revised estimates (hours):**

| Checkpoint | Implementation | Testing | Documentation | Owner review |
|---|---|---|---|---|
| CP7.1 | 7–9 | 4.5–5.5 | 1 | 1–2 |
| CP7.2 | 8.5–10.5 | 6–7.5 | 1.5 | 1.5–2 (screenshots) |
| CP7.3 | 1 | 1–2 (plus CI) | 1 | 1 |
| **Total** | **16.5–20.5** | **11.5–15** | **3.5** | **3.5–5** |

**Total: about 35–44 hours, including owner reviews.**

**Changes from the initial 31–38 h:**
- Option A removes the toggle and boundary rule (−1 to −1.5 h).
- Added work:
  - the fingerprint retry guard and timing edge cases (+0.5 to 1 h);
  - the name override and reserved names (+0.5 h);
  - the neutral missing-model rule (+0.25 h);
  - the closed-interval list, signed-in gating and the closure boundary (+2.5 to 3.5 h, implementation and tests).
- **Final clarifications** (canonical order and PCG64 draw, write-ahead attempt audit, deadline-keyed predicate tests) fit within these ranges. The write-ahead audit replaces the single attempt record, and the sorting and draw replace `rng.choice`. **The estimate is unchanged.**

Internal work packages inside CP7.1–CP7.3 need no separate approval unless a material architectural or product decision arises. CP7.3 keeps the final integrated verification and full-CI acceptance gate.

**Ways to reduce effort without weakening integrity, privacy or reliability:**
1. Call `selection_blocks` directly instead of porting the fast rule, subject to reasonable runtime. About 9 calls per opponent, 180 per pass, measured in CP7.1. This is simpler and removes a divergence risk.
2. Reuse the My Challenge confirmed-entry card and the existing leaderboard panel rather than new pages.
3. Reuse the F1 development-championship runner for lifecycle tests.
4. Combine the CP7.2 screenshots into one review.
5. Fold the CP7.3 documentation into the CP7.2 closure if CP7.2 lands cleanly (saves about 1 h).

## 11. Owner decisions

All decided:
- names: §3.2 option 1;
- `opponents-v1` accepted;
- the clarifications A–C are answered in §7.2, §5.4 and §5.6.

**Research figures:** simulated weekly recovery was about **28–43% under market truth** and **24–38% under model truth** (results.json: 27.7–43.2% and 23.7–37.5%). These are simulated, not observed historical performance.

## 12. Superseded material (historical evidence)

| Superseded | Replaced by |
|---|---|
| Working names (Captain Cautious … The Magician) | South African names (§3.1). Research keys are mapped in §3.1 |
| Option B: collective toggle via `DISKI9_OPPONENTS_STREAMS` and a data-derived championship-boundary rule. Weakness: an opponent failing the first round of a championship could be treated as excluded | Option A: all 20 attempt every applicable round (§0.2, §5.4) |
| Options comparison A/B/C (initial §9) | Decided: A. B and C are optional future enhancements only |
| Portfolios only from published results (initial §7 and §11 Q2) | Immediately after the entire round closes (§7) |
| "Recommended" signed-in access | Approved: signed-in viewers only |
| Missing model: `model` took the market value | Neutral constants; never the market (§2.3) |
| `diski9 opponents enter` and a toggle in the reconciler step | Reconciler step and CLI without participation configuration (§5.5) |
| "Closed" = `now ≥ C` **or** `status ≠ open` (refined design, `57b4056`) | `now ≥ C` only, on the immutable deadline; `draft` and `postponed` excluded (§7.2, clarification A) |
| One `computer_entry.attempt` audit record | Write-ahead `intent` and separate `outcome` records, each committed in its own transaction (§5.6) |
| Fingerprint as "edition id + sorted outcome keys"; draw with `rng.choice` (research) | F reuses `snapshot_id` plus the existing `RoundSnapshot.fingerprint` plus open fixtures plus version. Candidates are sorted canonically, with one PCG64 `random()` per slot (§5.4). The research results are unaffected |
| Names decision open (§11 of `57b4056`) | §3.2 option 1 approved |
