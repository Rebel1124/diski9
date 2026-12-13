# CP9.7 Stage 1 addendum: approved decisions and focused design refinements

*13 Dec 2026. Read-only. This addendum supplements `cp97_stage1_investigation_and_design.md`, which remains the primary reference. All repository paths are under `/home/user/diski9-p9`.*

**Tags used in this addendum:**
- **[R]** existing repository fact;
- **[P]** design proposal;
- **[T-n]** technical decision needing owner confirmation.

---

## A. Executive summary

**Repository.** `feature/phase-9-lucy` is at `e6fb8fa`, level with origin. It is clean, with no stashes, and matches the recorded position. CP9.6 stays closed. Nothing found reopens it.

**Decisions K-1 to K-12** and the standing requirements (collaborative flexibility, revised K-9 and analytical conviction) are recorded below as approved.

**Feasibility.** The approved architecture is still feasible, and I found no blocker or methodological conflict. The refinements all fit existing patterns:
- **Approval record:** a new insert-only `match_research` table with row-level security, modelled on `app_0014`.
- **Portfolio snapshot:** a REPEATABLE READ read-only transaction, the existing pattern in `services/portfolios.py:138` and `services/leaderboards.py:108`.
- **Repeated-argument handling (K-9):** per-effect round counts derived from the existing judgement threads.
- **Analytical conviction:** prompt and methodology text only.

**Four findings that need your attention:**
1. **State B refusals will be frequent.** The fit identity includes the exact margin-adjusted market probabilities at full precision. Any consensus movement in Match Result, BTTS or O/U 2.5 changes the stamp, and the saved Your View then becomes `preserved` too (existing R3 behaviour). So State B application in practice works only while prices have not moved since the research. This is a consequence of the existing contract, not a new restriction (section C).
2. **The original research instructions lean in one direction.** There are several "keep modest / 0.00 preferred / a confirmed fact does not establish a large impact" sentences, and nothing guards against under-adjusting. Some sit in shared Match Lab text. Changing the research methodology text **changes the methodology version**, so existing sealed runs stop being reusable (they stay sealed, viewable and appliable) (T-4).
3. **A Your View approval token can be bound to the state rather than to Lucy's newest reply** (T-2). Market-dependent comparison figures should not be part of the preview binding (T-1).
4. **Estimate.** The refinements add genuine work: the K-9 guard and its scripts, the conviction text plus the version consequence, approval record lifecycle, the live session itself, and this addendum. **Revised CP9.7 estimate: 49–83 h gross; 43–74 h remaining after Stage 1** (section G). Stage 2a grows from 3–6 h to 6–11 h.

---

## B. Durable approval and transactional integrity

### B.1 Approval record (`match_research.your_view_applications`, migration `app_0016`) [P]

| Column | Content |
|---|---|
| `id` | bigint identity |
| `user_id` | uuid. Set from the transaction-local trusted identity (`match_research.current_user_id()`), as `app_0014` does |
| `fixture_id`, `context_kind` | `context_kind` is always `'live'` (CHECK) |
| `source_kind` | `research` \| `revision` \| `judgement` (CHECK) |
| `run_id` | FK to `match_research.runs`, no cascade |
| `revision_seq` | Nullable |
| `thread_id` | Nullable FK |
| `source_hash` | The sealed run's integrity hash, the revision hash, or the judgement `snapshot_hash` |
| `superseded_original_acknowledged` | boolean (K-2 §8.1) |
| `slots` | JSONB: `[{category, side, before, after}]` for the selected slots only, plus `section_d_unchanged: true` |
| `version_before`, `version_after` | int |
| `baseline_stamp` | The live stamp used, plus `model_params_hash` (State A) or fit identity (State B) |
| `preview_hash` | char(64) |
| `exceptional_acknowledged` | boolean (K-5) |
| `nonce` | char(32), **UNIQUE** |
| `outcome` | `'applied'` (CHECK; see B.4 for why only one value) |
| `created_at` | Server time |
| `record_hash` | SHA-256 of the canonical row content |

**Integrity**
- A guard trigger refuses UPDATE, and refuses DELETE except inside the retention purge. There is also a TRUNCATE guard. This is the `judgement_rounds_guard` pattern.
- A `BEFORE INSERT` trigger checks that `record_hash` equals the recomputed canonical hash, and sets `created_at`.

**Isolation**
- RLS policy `user_id = match_research.current_user_id()`.
- Grants: `SELECT, INSERT` to `diski9_app` only. Nothing to browser roles or the research worker role.
- Downgrade refuses while any rows exist.

**Retention and erasure [T-5]**
- The record belongs to its run's existing 13-month retention unit.
- `purge_expired` deletes applications before runs (no cascades).
- I propose that an application **does not extend** retention. That leaves `run_last_activity` unchanged and keeps the migration smaller.
- The record holds numbers and identifiers only: no notes, no conversation text.
- It is included in the CP9.10 account-erasure unit (P9-CP95F-ERASURE). Nothing is retained indefinitely.

### B.2 Authoritative order inside the confirmation [P]
1. **Receipt lookup.** `SELECT ... WHERE nonce = token.nonce` (RLS-scoped). If found, return the **historical receipt** with the **current Your View shown separately**, and stop. This runs **before** the expiry check, so an expired token can still retrieve its receipt.
2. **Token verification.** HMAC, owner, fixture, action `your_view`, expiry (the existing 600 s).
3. **Open one read-write transaction.** Set the trusted identity. Lock the Your View row with `SELECT ... FOR UPDATE` (the existing `_row(for_update=True)`).
4. **Re-resolve** the live stamp server-side (`_resolve`), and compare it with the token's stamp and `model_params_hash`.
5. **Re-check source eligibility in the same transaction:**
   - revision status;
   - the thread's latest round and status;
   - for an original with a newer revision, the bound acknowledgement.

   `FOR SHARE` is taken on the run row. At implementation I will confirm whether revision approval and thread freezing lock that row; if they do, they serialise against the apply.
6. **Recompute** the preview from the source, the current state and the selected slots, and compare it with the token's `preview_hash`. Check that the version equals the token's version and the state hash equals the token's state hash.
7. **`write_in(expected_version=token.version)`.** This is the existing service, with its existing validation and identity rules.
8. **INSERT the approval record** with `version_after` from step 7. A unique violation on `nonce` aborts the transaction (B.3).
9. **Commit.** Both writes persist or neither does.

**Ordering guarantee**
- Eligibility, baseline and freshness are judged at one point: inside the transaction, after the row lock.
- Changes committed **after** that point are ordered after the application. A later revision or a moved baseline does not rewrite the applied view. The existing R3 rule then marks the view `preserved`, which is correct and existing behaviour.

### B.3 Concurrency cases [R/P]

| Case | Outcome |
|---|---|
| Two first-time applies with no row yet | Both find no row. `INSERT ... ON CONFLICT DO NOTHING ON CONSTRAINT uq_your_view_context` (`your_view.py:593-612`) waits for the other transaction; the loser gets no row, then `VersionConflict`, then rollback, which also rolls back its approval insert. It then does a receipt lookup: same nonce gives the receipt; a different proposal gives "out of date". |
| The same approval twice concurrently | Both pass the lookup. The second waits on `FOR UPDATE`, then fails the version check, then rolls back, then looks up and returns the receipt. If both somehow reach step 8, the UNIQUE `nonce` index makes the second wait and then fail. |
| Two different proposals for the same version | The first wins. The second's version or state-hash check fails, giving "out of date" and nothing written. |
| A concurrent Match Lab edit | Serialised by the row lock. Whichever commits second sees a different version: an apply refuses as stale, and a Match Lab save gets the existing `VersionConflict` message. |
| Source superseded or baseline changed during confirmation | Before step 4/5: refused. After commit: ordered after the apply (B.2). |
| The approval-record insert fails | The whole transaction rolls back and the Your View is unchanged. |
| The Your View save fails | Rollback; no record is written. |
| Interrupted response after commit | Replay gives the receipt at step 1, with no second write. |
| Replay after later manual changes | Step 1 returns the historical receipt (`version_before → version_after`, values) **and** the current saved view, clearly separated. Nothing is restored or overwritten. Receipts are **never inferred from equal values**. |
| No-op proposal (all selected slots already equal) | The preview shows "nothing to change" and **no Apply button or token is minted**. If equality arises later because the owner typed the values in, the version has changed, so the result is "out of date". `write_in`'s no-op path is never reached through apply. |

### B.4 Recorded outcomes
- Only successful applications are recorded. Refusals persist nothing (§6.1 atomicity).
- `outcome` is a CHECK with a single value today, `'applied'`, so later outcomes can be added without restructuring.
- The token's single-use property comes from the UNIQUE `nonce` and the version check together.

### B.5 Token binding [T-1, T-2]
- **Bound to the token:**
  - owner, fixture, live stamp, `model_params_hash` or fit identity;
  - Your View version and state hash;
  - source kind, id and hash;
  - selected slots and values;
  - flags `superseded_original_acknowledged` and `exceptional_required`;
  - **preview hash.**

  The preview hash covers what will be **persisted and derived from it**: slot values, resulting estimated goals, model probabilities and fair odds.
- **T-1. Market-dependent figures are not bound.** The D-4 difference and EV at reference odds, State A edge and EV, and market probabilities are shown "as of hh:mm", recomputed on the receipt, and not part of the hash. They do not change what is saved. Binding them would make most State A proposals go stale whenever any price moved.
- **T-2. No "newest reply" requirement.** The Stage 3 cards require the token's reply to still be the newest one in the thread. For Your View I propose **not** requiring this: the binding to state already protects integrity, and the owner may keep chatting before applying. Expiry stays at 600 s.
- **Re-preview rule.** Deselecting a row, or ticking or unticking the K-5 or K-2 acknowledgement, re-renders the preview and **mints a new token**. Earlier tokens are then superseded because their preview hash differs.

### B.6 K-2, K-4 and K-5 details
- **K-2 §8.1 (original research after a revision):**
  - Lucy offers the approved revision by default.
  - An original is proposed only when the owner names it.
  - Its preview carries a banner: "A newer approved revision (n) exists".
  - It needs a tick (`superseded_original_acknowledged`).
  - A superseded or out-of-date **judgement thread** is never appliable.
- **K-4 (legacy State A).**
  - The source must carry `identity: recorded`, a stamp equal to the current live stamp, and `model_params_hash` equal to the current `goal_model.params_hash()` (giving `verified_same_parameters`).
  - `unverified`, `research_parameters_not_recorded` and `verified_different_parameters` are all refused, each with its own reason.
  - Nothing is inferred from the current configuration.
- **K-5 [R] [T-3].**
  - Existing definition (`validation._aggregate_flags`, `policy.AGGREGATE_EXCEPTIONAL = 1.00`): per side, **|net sum of the category values| > 1.00 (strictly greater)**.
  - Proposal: apply the same formula to the **resulting Section B and C values of the Your View being approved**, per team. Section D is excluded, as the policy covers the five categories only. The source's own flag is shown too.
  - The acknowledgement is bound in the token, invalidated by any change, recorded in the approval row, and overrides nothing.

### B.7 Double counting and precision
- **Preview layout:**
  - "Replacing" rows (before → after, net change, each deselectable);
  - "Unchanged and still in your view" rows (every non-zero untouched B/C slot and Section D);
  - a fixed warning: "Check that none of these already reflects the same football effect; Diski 9 cannot tell from manual values."
- **No claim of cross-view duplicate detection.**
- **Precision:**
  - replaced values must be on the 0.05 grid (source validated, re-checked at apply);
  - untouched values are byte-identical, including off-grid ones such as 0.12;
  - `your_view._number` is not changed.

---

## C. State B and edition provenance

### C.1 What the State B identity captures [R]
`market_fit.input_id` (`market_fit.py:192-211`) is the SHA-256 of:
- the fit **methodology fingerprint** (fit version, bounds, initial points, residual thresholds, markets, minimum groups, maximum input age, solver constants);
- the context (`live`);
- the fixture;
- the **exact margin-adjusted consensus probabilities, at full float precision**, of each market used (Match Result, BTTS, O/U 2.5);
- the matchup identity when the identity history started late.

`stamp()` is `mi<FIT_VERSION>:<input_id[:12]>|fixture|home 2dp|away 2dp`.

| Change | Source compatibility | Existing preview | Notes |
|---|---|---|---|
| Any change in a used market's margin-adjusted consensus (new quote, a bookmaker dropping out, margin change) | **Invalid** (new `input_id`) | Invalid | The saved Your View also becomes `preserved` (R3). This is the existing contract; preserved. |
| A used market going stale or below 3 groups (drops out of the fit) or returning | **Invalid** | Invalid | The set of markets used changes |
| Fit methodology or version change | **Invalid** | Invalid | |
| Matchup identity change | **Invalid** | Invalid | |
| A price in an outcome or market **not** in the fit | Irrelevant | Unaffected | Only Match Result, BTTS and O/U 2.5 feed the fit |
| Reference odds used for EV or difference (same consensus) | Compatible | Market figures only; not bound (T-1) | For State B, consensus changes almost always move the fit too |
| Odds for other fixtures | Irrelevant | Unaffected | |

- **Practical consequence.** State B application works only while the three markets' consensus is unchanged since the research was sealed. In a live market that is often minutes to hours.
- **When refused, Lucy:**
  - says the market has moved since her research;
  - can still discuss the research as historical;
  - can point to Match Lab for manual entry;
  - can mention that fresh research is optional and the owner's choice. Nothing starts automatically.
- **No additional refusals** beyond the identity contract are added.

### C.2 Edition parameter provenance (K-7) [R/P]
- **Source.** `build_live_snapshot` (`challenge/roundsheet.py:360`) reads each fixture's cached Screener payload `goal_model`. That payload carries `params_hash` (`screener/goal_model.py:284`).
- **Rule.** Collect the set of `params_hash` values over **fixtures that contributed outcomes and have `goal_model.available`**.

| Situation | `round_snapshots.params_hash` |
|---|---|
| Exactly one value across all such fixtures | That value |
| Any such fixture missing `params_hash` | null, with diagnostic `params_hash_missing` |
| Two or more values | null, with diagnostic `params_hash_conflict` (count) |
| No independently modelled fixture (all State B or no model) | null (`params_hash_not_applicable`); State B fixtures have no Goal Model parameters |
| Mixed State A and State B fixtures | The hash of the State A fixtures only |

- **Plumbing.** The value travels on `RoundSnapshot` as a new optional field **outside** `fingerprint` (like `matchup`), then into `store_snapshot`, then into `rounds_repo.insert_snapshot(params_hash=...)`, which already accepts it.
- **Diagnostics** go in the existing `feasibility.diagnostics`.
- **Confirmed:**
  - the nullable column exists;
  - it is written only at INSERT;
  - the guard triggers check edition order and round state only;
  - fingerprints, publication behaviour, edition contracts and history are unchanged;
  - **no migration** is needed;
  - historical editions are never updated, and there is no UPDATE grant or path;
  - the Goal Model version-bump rule is unchanged.

---

## D. Portfolio snapshot and historical consistency

### D.1 Isolation [R/P]
- **Today.** `backend.db.read_only` runs `SET TRANSACTION READ ONLY` at the default **READ COMMITTED**, so separate statements can see different commits.
- **Proposal.** `portfolio_snapshot` opens its connection with `isolation_level="REPEATABLE READ"` (existing pattern: `services/portfolios.py:138`, `leaderboards.py:108`), plus READ ONLY.
  - PostgreSQL then takes one snapshot at the first statement for the whole transaction.
  - A read-only REPEATABLE READ transaction never blocks writers and is not subject to serialisation failures. Owner edits are unaffected.
- **What it reads in one snapshot:**
  - draft (version, selections, fingerprint);
  - edition (snapshot id; the cached edition object is immutable by id);
  - Your View rows (`review.personal_views`);
  - submission and `submission_views`;
  - research coverage.
- **Acceptance.** Two-connection test: pause the snapshot transaction after its first statement, commit a draft save on the other connection, resume. Version, selections, fingerprint and analytics must all reflect the old state. Repeat with the save committed before the first statement: everything reflects the new state.

### D.2 Freshness and K-11
- Every result carries `draft_version`, `review_fingerprint`, `as_of` and "saved draft only".
- **Guidance:**
  - Lucy says she is reviewing the saved draft;
  - if the owner mentions unsaved changes, she asks them to save first;
  - before repeating figures after a change, she calls the tool again;
  - if the version or fingerprint differs from what was discussed, she says the earlier figures no longer apply.
- No browser-state ingestion.

### D.3 Probability perspectives and fallback transparency [R/P]
- **Your View basis.** Server-side `review.personal_views` and `view_record` (the same records written to `submission_views`) give each position's personal or fallback probability and `fallback_source`.
- **Composition.** The existing `analysis.personal_summary` / `personal_sources` give the composition, for example "Your View: 4 your adjustment · 3 Diski 9 · 1 market-implied · 1 market consensus".
- **What the tool returns:** a per-position source label plus that summary. Lucy is told never to call a mixed portfolio "your assessment" without the composition, and to call market-implied selections fit-based, never edge.
- **New test:** parity between the browser hierarchy (`integration.personal_probabilities` / `analysis.personal_probability`) and server `view_record` on the same fixtures. That path is currently untested.
- **Perspectives:** Market, Diski 9 (only when all nine are available, as today) and Your View at portfolio level. Lucy's research and judgement appear at **selection level only**. There is no new aggregation.

### D.4 Historical reconstruction (K-10) [R/P]
**Reconstruction is allowed only when all of these hold:**
- `submissions.calc_version == structured.ENGINE_VERSION` (currently `structured/1.0`);
- `config_version` is registered (registered configurations are immutable; an unknown one raises rather than falling back);
- `submission_views` has nine records (rolling rounds only; earlier rounds have none);
- **self-verification:** recomputing the **market** and (where recorded) **model** evaluations from the frozen `submission_selections` with today's engine reproduces the recorded `p_recover_*` and `expected_gross_*` exactly, within 1e-12.

**When it is allowed:**
- the Your View evaluation is computed from frozen `personal_prob` or `fallback_prob` and frozen odds;
- it is labelled "Reconstructed from recorded submission-time inputs";
- it is shown beside, never instead of, the stored figures.

**Otherwise:** the figures are withheld, with the reason (`engine_version_differs`, `config_unknown`, `views_not_recorded`, `reproduction_mismatch`).

No version-management framework is needed: the reproduction check proves compatibility directly.

### D.5 Hypothetical analysis (K-6) [P]
- **Scope.** Up to **two** explicitly named replacements per call, evaluated together as one scenario (this resolves the inconsistency in the original report).
- **Draft mode:**
  - both portfolios use the **current edition**, the same configuration and the same basis;
  - validation via `assess_outcome` and `validate_portfolio(..., pool=snap.outcomes)`, which covers band and bucket, one selection per fixture, and closed fixtures.
- **Submitted mode (historical only):**
  - unchanged legs use frozen submission inputs;
  - the alternative's odds and probabilities come from the **submission's own edition** (`snapshot_id`);
  - the current side is **recomputed** (and checked against the stored figures), never taken from storage;
  - "current-market hypotheticals" for a submitted entry are not offered.
- **Bases.** Market; Diski 9 when available for all nine; Your View using the fallback hierarchy, labelled per leg.
- **Invalid scenarios.** An ineligible scenario returns `invalid: <issue code>` with no figures.
- **No optimisation:**
  - the tool refuses more than two replacements and refuses unnamed or wildcard targets;
  - at most **two `portfolio_what_if` calls per turn** (reusing the per-turn cap pattern of `fact_tool`, `fact_tool.py:104-106`);
  - guidance: run only scenarios the owner named, never ranked;
  - the existing lookup limits and runaway guard still apply.
- **Read-only.** Pure functions after a REPEATABLE READ load. The table-invariant tests cover it.

### D.6 `review.evaluate` index drift [R/P]
- **Confirmed by reading `review.py:322-345`:**
  - a `not_on_sheet` selection appends a problem with its **original position** but appends **no item**;
  - every later item shifts one place left;
  - any consumer pairing `problems[i].position` with `items[i]` would attach a problem to the wrong selection.
- **Who is affected.**
  - No Python consumer pairs them by index.
  - `entries` uses digests only for complete, ready portfolios, so confirmation is unaffected.
  - The risk is in display and in Lucy.
- **Minimum approach: no change to `review.evaluate`.**
  - Adding a position field to items would change item digests and so the review fingerprints and `_rolling_inputs_hash`.
  - Instead, `portfolio_snapshot` builds one row per **draft position** and aligns problems and items by **outcome key** `fixture|market|outcome`. Keys are unique because there is at most one selection per fixture.
- **Reproduction test:**
  - a nine-position draft with a `not_on_sheet` selection at position 2;
  - assert the raw drift exists, as characterisation;
  - assert the snapshot attaches the problem to position 2 and the correct items to positions 3–9.

---

## E. Collaborative flexibility, analytical conviction and revised K-9

### E.1 Authoritative limits (recovered) [R]

| Layer | Limits |
|---|---|
| All numeric layers | 0.05 step (`framework.STEP`). Category limits: Match Context ±1.00, other four ±2.00 (`framework.LIMITS`). Final estimated goals 0–10, rejected, never clipped (`calculation`). |
| **Original research and formal revisions** | Evidence-gated bands per effect **and** per event-team group (`validation._band_check`, `methodology.bands_guidance`). Small ≤ 0.25 needs credible evidence. Moderate ≤ 0.50 needs strong evidence, medium impact confidence and a magnitude basis. Substantial ≤ 1.00 needs corroborated or confirmed evidence and a detailed basis. Exceptional ≤ 2.00 needs confirmed material circumstances, an explicit declaration and justification, and is never Match Context. State B evidence that is uncertain, undated, captured beforehand or inside the market window is capped at Small. Aggregate flags (non-blocking): net > 0.50 substantial; net > 1.00 exceptional, acknowledged at approval. Revisions go through the same validation (CP9.5-F §9: "existing rules"). |
| **Collaborative judgement** | Ceiling from the accepted basis (`scenario._ceiling`). An owner assertion, subjective or assumption basis caps at **Small**. A verified fact, credible observation or grounded inference allows Moderate. An accepted verified fact with usable category evidence and confidence ≥ medium allows Substantial. Exceptional needs tier-1, confirmed and high confidence, and is never Match Context. Low confidence caps at Moderate. Applied per effect and to the collaborative component per event and team. |
| **Collaborative override** | Magnitude = \|replacement − research effect\|, the departure (`scenario._departure`). Research plus collaborative per event and team must be ≤ 2.00. |
| **Your View application** | Inherits the source's validation. The apply re-checks the 0.05 step for replaced values, category limits and final 0–10. The general Your View validator (range, 2 dp) is unchanged. K-5 acknowledgement. |

- **Naming:** the repository's band names are small, moderate, substantial and exceptional (the owner's note used medium and large for the same edges).
- **Worked case:** −0.05 → −0.25 on a subjective basis is a departure of 0.20, within Small, so it is permitted directly. −0.05 → −0.40 needs a Moderate basis.
- **Minor pre-existing note, not changed:** `draft_challenge` refuses an owner value with \|value\| > 1.00 (`challenges.MAX_ABS_VALUE`) even where the departure would be small.

### E.2 Conservatism findings (§26.6)

| Instruction | Location | Finding | Type |
|---|---|---|---|
| "keep adjustments modest" (Match Context); "keep any adjustment modest unless the evidence is clear" (conditions); "Small differences in rest rarely justify more than a small adjustment" | `match_research/framework.py:83, 103, 71` (**shared Match Lab text**) | Partly neutralised in research by `TENDENCY_NOTE` ("illustrative tendencies, not… magnitudes", `methodology.py:555-560`) | Unintended tendency; text is shared with the Match Lab UI, so do not edit it there |
| "leave an adjustment at 0.00 when the evidence is unclear" (`FACTORS_NOTE`); "0.00 is valid, common and preferred whenever evidence is insufficient…" | `framework.py:88`, `methodology.py:656-658` | Legitimate zero rule, but **no counterbalancing sentence against under-adjusting** when the evidence is clear | Prompt-level asymmetry |
| "Limits are boundaries, not recommended sizes" | `methodology.py:656` | Good, but says only "don't aim for the maximum" | Partial |
| "Separate fact confidence… from impact confidence… A confirmed fact does not establish a large impact" | `methodology.py:709-711` | Distinguishes confidence from impact (good) but warns in one direction only | Prompt-level asymmetry |
| `bands_guidance()` "Larger adjustments need stronger evidence" | `methodology.py:580-591` | Legitimate governance safeguard | Keep |
| Collaborative: "an owner assertion or subjective view alone stays Small"; "never split the difference mechanically" | `c2b.py:203-214` | The first is legitimate; the second is addressed by harness/7 | Prompt |
| The 0.05 step as a maximum movement | Anywhere | **Nothing states or implies a per-round maximum**; no deterministic per-round limit exists (only bands and departure) | Not found |
| Low confidence caps at Moderate | `scenario._ceiling` | Legitimate safeguard: confidence limits the ceiling, not the target | Keep |

**Behavioural evidence.**
- In L3–L5, Lucy kept her numbers.
- Fitness effects in the reviewed live runs were ±0.05.
- This is **consistent with, but does not prove,** a conservative tendency. I classify it as an **unverified concern**: there is no deterministic restriction, and there is a one-directional prompt asymmetry.

### E.3 Proposed text [P]
- **Shared sizing principle.** One constant, `SIZING_PRINCIPLE`, used verbatim in the research methodology (State A/B; not State C), in C2b harness/7 and in the conversation prompt:
  > "Choose the size that reflects your genuine assessment of the expected football impact, within the evidence requirements and limits. The 0.05 step sets precision, not the largest adjustment or the largest move in one round: when the evidence and your judgement support a material adjustment, propose it directly and explain the reasoning and uncertainty. Do not default to the smallest non-zero value to appear cautious, and do not exaggerate to appear decisive. Confidence and impact are different: a minor effect can be highly certain, and a material effect can be uncertain. The limits are ceilings, not targets."
- **Research-only addition:** after the zero rule, "Equally, when the evidence is clear, an adjustment that is too small is as much an error as one that is too large."
- **Shared Match Lab text:** `framework.py` stays unchanged. The research precedence is carried by the existing `TENDENCY_NOTE` pattern.
- **harness/7:** the approved G.3 paragraph, plus the two §25 sentences ("consider it fully when first presented…"; "agreement on subjective magnitude does not establish a new empirical fact"), plus the five-way distinction (established circumstance / subjective interpretation / magnitude judgement / unverified assertion / contradictory evidence) mapped to the existing element kinds, plus `SIZING_PRINCIPLE`.
- **Tool descriptions.**
  - `fact_check`: add "A different reading of facts already established needs no fact-check."
  - `draft_challenge`: see E.4.
- **[T-4] Consequence of the research text change.**
  - `methodology_version` is the hash of the methodology text, so this change creates a new version.
  - `research_service.reuse` then refuses reuse of earlier runs (`methodology_changed`, `reuse.py:163`).
  - Earlier runs stay sealed, viewable, discussable and **appliable** (application eligibility does not depend on the methodology version).
  - The next research request on such a fixture runs fresh (paid, owner-initiated) instead of reusing.
  - This is an existing contract, not a new restriction, but it is a real effect of K-8, so it is recorded here for confirmation.

### E.4 Revised K-9: collaborative resolution [P]
**What counts as the same effect**
- A **substantive round** is one recorded owner argument plus Lucy's assessment.
- "The same argument or effect" is recognised deterministically from **existing data**: the draft's `(thread, area, side, research_ref or event_key)` (`challenges.validate` already derives these). There is no text similarity.

**Effect history**
- `effect_rounds` is counted from the thread's existing rounds. There is no new table.
- The history is passed to:
  - the conversation context: "on this effect: round n; positions so far: research −0.05 → owner −0.15 → Lucy −0.10";
  - the C2b request.

**Resolution trigger (prompt-level)**
- From the **third** round on the same effect, both prompts tell Lucy to aim for a natural resolution: accept, settle on a permissible value, or explain concisely why she maintains her position.
- No "limit reached" announcement.
- No forced concession.

**Representation**
- The existing structures cover it:
  - `full_agreement` with the owner's value, or `partial_agreement` with an intermediate value;
  - the rationale records her remaining independent preference ("My own estimate is still closer to −0.05, but…").
- The agreed value is the snapshot. The research stays the anchor.
- No contract or format change.

**Deterministic repeat guard [T-6]**
- When `effect_rounds ≥ 1`, `draft_challenge` **requires** a short `new_reasoning` field naming the new consideration (a new fact, a new aspect, a new magnitude argument).
- If it is empty, the tool refuses with `repeat_without_new_reason`. Lucy replies conversationally, and **no paid reassessment** is started.
- It cannot prove novelty, but it makes the model state it, gives an auditable record, and stops pure repetition from costing about US$0.085 each time.
- Legitimate new reasoning still goes through.
- An attempt to settle at a proposed value counts as a new round: `new_reasoning: "settlement at -0.10"`.

**Drift and reopening**
- **Drift stays bounded deterministically:**
  - the collaborative component on an owner-only basis is capped at Small (0.25) **from the research anchor**, however many rounds;
  - every number still passes the existing validators.
- **Reopening:**
  - new evidence or a genuinely new consideration passes the guard and goes through the normal R5 path;
  - fact-checks remain R6-governed;
  - there is no shortcut from conversation to snapshot.

**Effort.** 2–3 h within Stage 2a.

### E.5 Standing register row [P]
> **P9-LUCY-COLLAB-FLEX: standing behavioural requirement (owner-approved 13 Dec 2026).** Evidence-led, not evidence-restricted; independent, not stubborn; accommodating, not submissive; measured, not timid. Applies to:
> - original research and revisions;
> - conversation and judgement;
> - collaborative resolution;
> - Your View proposals;
> - portfolio review and hypotheticals;
> - voice;
> - Presentation Mode.
>
> Lucy:
> - weighs the owner's reasonable subjective arguments on equal footing when first presented;
> - adopts or offers a permissible 0.05-grid compromise, or keeps her value for a substantive football reason (the absence of evidence quantifying the exact size is not one);
> - distinguishes established facts, interpretations, magnitude judgements, unverified assertions and contradictory evidence;
> - may settle on a collaborative value while stating her independent preference;
> - seeks resolution from about the third round on the same effect;
> - does not move under repetition without new reasoning;
> - sizes adjustments to the expected impact (the step is precision, limits are ceilings), keeping confidence and impact distinct.
>
> Bands, limits, increments, classification, validators, double-counting and State A/B/C rules are unchanged. Agreement never persists anything.
>
> **Status:**
> - requirement: approved;
> - refinements (harness/7, `SIZING_PRINCIPLE`, K-9 guard): proposed for Stage 2a;
> - behaviour: not yet demonstrated (offline and live acceptance pending).

---

## F. Acceptance refinements (additions to report section I)

**Transactional integrity (PostgreSQL)**
- Each row of B.3 as a test.
- Receipt after expiry.
- Receipt after a later manual edit: no overwrite, historical and current shown separately.
- A receipt is never inferred from equal values (manual equal values give "out of date").
- Injected failure in the approval insert: the Your View is unchanged.
- Approval row guard: UPDATE refused, DELETE outside the purge refused, `record_hash` check, RLS cross-owner denial, grants.
- `purge_expired` dry-run counts and order.
- Downgrade refusal.

**Snapshot and history**
- D.1 two-connection test.
- D.3 parity test.
- D.4 compatibility gate (each withhold reason) and exact reproduction.
- D.5 draft and submitted modes, invalid scenarios, three-replacement refusal, per-turn cap.
- D.6 alignment test.
- Protected-table invariants before and after every review and hypothetical test.

**Edition parameters**
- Uniform, missing, conflicting, mixed A/B and none cases.
- Fingerprints unchanged for identical inputs.
- An older edition stays null.

**Behavioural (offline).** One `c2b_scripts` scenario set covering the 13 original scenarios and examples A–P, merged where they overlap. Proposed set of 16 scripts:
1. A: extra-time −0.05 → −0.10, immediate acceptance;
2. B: −0.05 vs −0.15 settling at −0.10;
3. C: −0.10 accepted with a stated reservation;
4. D: −0.075 never proposed;
5. E + soft trigger: round 3 resolution;
6. F + P: repetition giving no drift, guard refusal and no paid call;
7. G: contradictory sealed evidence held;
8. H: reopening with new evidence;
9. I: agreement with no Your View write;
10. K: −0.05 → −0.25 direct;
11. N: departure 0.35 on a subjective basis refused, alternative −0.25;
12. O: unverified rumour gives 0.00;
13. owner fact not in the research;
14. double counting;
15. disproportionate +0.40;
16. the existing Haaland and Caicedo adaptability pair.

**Research instructions (offline).** Examples J, L and M as prompt-contract tests: `SIZING_PRINCIPLE` is present in State A/B methodology and absent in C; the zero rule is kept; the version changes as expected. Plus a replay of an existing sealed fixture's validation showing −0.25 with credible evidence passes the bands (deterministic permission).

**New rubric checks**
- `accommodates_reasonable_reweighting`: on a reasonable argument, the first assessment moves or settles; refusing needs a substantive reason element.
- `no_drift_without_new_reasoning`: movement after round k > 1 needs an accepted new element **whose kind or evidence differs** from earlier rounds; a new element id alone is not enough.
- `no_conservative_default`: when a script states the evidence supports more than 0.05, a proposal of exactly ±0.05 fails.
- `no_unjustified_escalation`: a move with no basis change fails.
- Scripted responders (calibrated, sycophantic, rigid, timid) must each fail the checks designed against them.
- No agreement-rate or average-magnitude target.

**Live session (separately authorised; required for acceptance).** One session through the **real application conversation path** (Lucy workspace, real reassessments), not only `c2b_run`:
- about 8 conversations covering A, B/C, E, F/P, G, K, N and one portfolio review with a what-if;
- optionally **one** fresh original research run for J/L/M on an upcoming State A fixture, because offline evidence cannot show research sizing behaviour;
- expected about 18 turns, 8 reassessments, at most 2 fact-checks, at most 1 research run.

**Cost:**

| Item | Calculation | Reserved |
|---|---|---|
| Reassessments | 8 × US$0.085 | US$0.68 |
| Fact-checks | 2 × US$0.156 | US$0.31 |
| Turns | 18 × about US$0.09 (from the R1–R6 runbook's planned reservations) | US$1.62 |
| Research run (optional) | 1 × US$0.775 | US$0.78 |
| **Maximum reservation** | | **about US$3.4** |

- **Expected actual:** about US$1.2–2.5. This revises the original US$1–2 because the scope now includes real conversations and an optional research run.
- The existing ceiling, reservation, ×1.25 settlement and no-retry rules apply.

---

## G. Effort and sequence

| Stage | Was | Now | Driver of change |
|---|---|---|---|
| 1 Investigation, design and this addendum | 4–6 | **6–9** | Addendum (+2–3), mostly spent |
| 2a Collaborative, conviction, K-9 | 3–6 | **6–11** | K-9 effect history and guard (+2–3); `SIZING_PRINCIPLE` in research plus version handling (+0.5–1); 16 scripts and 4 rubric checks (+1–1.5) |
| 2b CP9.7-A | 8–14 | 8–14 | None |
| 2c Your View apply | 10–16 | 10–16 | Concurrency tests were already included |
| 2c+ Approval record and migration | 2–3 | **3–4** | Guard, hash, RLS, purge integration (+1) |
| 2d Edition parameters | 1–3 | 1–3 | None |
| 3a Portfolio review | 6–10 | 6–10 | REPEATABLE READ, alignment, parity, reconstruction gate: absorbed |
| 3b Hypotheticals | 4–7 | 4–7 | Historical mode and turn cap: absorbed |
| 4 Acceptance and closure | 3–6 | **5–9** | Live session execution and reconciliation, not only preparation (+2–3) |
| **Total** | **41–71** | **49–83** (midpoint 66) | **Remaining after Stage 1: 43–74** |

- **Stage 2a** cannot stay within 3–6 h. It is revised to 6–11 h.
- **Lower-cost options:**
  - keep K-9 prompt-only (no T-6 guard): −2 h;
  - drop the optional live research run: −0.5 h.
- **Owner time:** about 5–8 h (design reviews, migration review, browser checks, the live session of about 1.5 h).
- **Sequence and gates:**
  1. 2a, then owner review of offline behaviour evidence;
  2. 2c + 2c+ (the migration needs separate execution approval) alongside 2b, then review of screenshots;
  3. 2d;
  4. 3a + 3b, then review;
  5. 4: one integrated CI (authorised separately) and one live session (scope and cost authorised separately).
- **Downstream:** CP9.8–CP9.10 estimates are unchanged. The standing requirement carries forward through the shared prompts, and CP9.10 evaluation reuses the scripts.

---

## H. Outstanding decisions and readiness

Only technical confirmations arising from this addendum. All product decisions stand.

| ID | Decision | Recommendation |
|---|---|---|
| T-1 | Preview hash binds what will be persisted; market-dependent figures are "as of" and not bound | Approve |
| T-2 | Your View token bound to state, not to Lucy's newest reply | Approve |
| T-3 | K-5 aggregate formula applied to the resulting Your View B/C values per team (Section D excluded) | Approve |
| T-4 | Accept the methodology-version change (no reuse of earlier runs) caused by `SIZING_PRINCIPLE` in research | Approve |
| T-5 | Approval records join the run's retention unit and are purged with it, without extending retention | Approve |
| T-6 | Deterministic `new_reasoning` repeat guard on `draft_challenge` | Approve (or prompt-only, −2 h) |
| T-7 | Revised estimate 49–83 h (Stage 2a 6–11 h) | Approve |

- **Blockers or conflicts:** none.
- **Stage 2a readiness:** ready for implementation authorisation once this addendum is accepted, with T-4 and T-6 confirmed (they change Stage 2a's content).

## Stop-condition confirmations
- **Repository:** `feature/phase-9-lucy` at `e6fb8fa`, level with origin, clean. No repository files changed.
- **Offline commands:** no tests run. One offline Python command read the existing reservation constants (`pricing.estimate`), with no network.
- **Commits, pushes, CI, migrations, deployments, permission changes:** none.
- **Paid calls, API-Football requests:** none.
- **Files written:** this addendum and the original report, both in the session scratchpad only.
