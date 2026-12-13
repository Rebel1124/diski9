# CP9.7: repository investigation, architectural review and detailed design

*Stage 1 only (13 Dec 2026). Read-only. Nothing in the repository has been changed, committed or pushed. This is presented for owner review.*

**Repository examined:** `/home/user/diski9-p9`, branch `feature/phase-9-lucy` at `e6fb8fa`, level with origin.

**Tags used in this report:**
- **[A]** previously approved requirement;
- **[I]** existing implementation;
- **[N]** new owner requirement (from the 13 Dec CP9.7 instruction);
- **[P]** proposal needing approval;
- **[Q]** open question or conflict.

---

## A. Executive summary

**Repository**
- The repository matches the recorded position exactly:
  - `feature/phase-9-lucy` HEAD is `e6fb8fa`, level with origin;
  - the working tree is clean, with no stashes;
  - the only worktrees are the three expected ones.
- CP9.6 is complete (P9-CP96-COMPLETE). The baseline is still CI 242 at `a2fa9d4`, and the final implementation is still `c352ce3`.
- I found no defect that would reopen CP9.6.

**Readiness**
- CP9.7 is ready to design and has no blocker.
- The Phase 8 reconciliation that CP9.7-A was waiting for happened on 5 Dec (P9-INTEG-P8, P9-ACCEPT-INTEG).
- P9-ACCEPT-INTEG made the "Lucy-specific integrity verification" a mandatory part of CP9.7.

**How much already exists:** much more than the scope implies.

- **Your View service** [I]:
  - optimistic `expected_version` saves under `FOR UPDATE`;
  - a server-resolved baseline stamp;
  - ACTIVE, PRESERVED and INCOMPATIBLE statuses;
  - absolute-goals preservation without rebasing (R3);
  - per-tab write ordering;
  - identical-save de-duplication;
  - owner isolation.
- **Deterministic preview path** [I]: `match_research.calculation.preview` and `football_tools.analytics.scenario/market_rows`. It implements P9-D4 / P9-D4-R1 for Lucy and is pinned to `lab.breakdown` by a parity test.
- **Signed single-use confirmation tokens** (`lucy/confirm.py`, CP9.6 Stage 3) [I]. They bind the owner, the match, the displayed authoritative state, a nonce idempotency key and a 10-minute expiry. Your View needs one new action, not a new mechanism.
- **Portfolio engine** [I]: pure, in memory, and takes any per-selection probability (`challenge.analysis.evaluate_with`, `evaluate_sources`), so Market, Diski 9 and Your View can each be evaluated on the same payouts.
- **Read-only owner tools** [I]: a `postgresql_readonly` engine, read-only transactions, a trusted `Principal` and no writer handle, with existing tests proving no writes.
- **Collaborative judgement layer** [I]: already allows the owner's −0.05 → −0.10 example deterministically (Small band = 0.25 estimated goals; an override counts only its departure of 0.05).

**Main extensions needed** [P]
1. A Your View **apply action**: proposal, server preview, confirmation token, then a transactional apply.
2. **CP9.7-A** State B value rule in Match Lab.
3. A **consistent portfolio snapshot tool** carrying the existing analytics for drafts and submissions.
4. A bounded read-only **hypothetical swap** tool (conditional).
5. **Prompt-level** collaborative-flexibility refinements with new offline scripts.
6. The small P9-CP97-EDITION-PARAMS write, which needs no migration.

**Hypothetical analysis**
- It is feasible with existing functions: `validate_portfolio`, then `evaluate_with` / `evaluate_sources`.
- It needs no new mathematics and no persistence. The extra effort is 4–7 h.

**Collaborative judgement**
- The deterministic layer is **compatible**.
- The prompts are **partly compatible**:
  - harness/6 already removes the first-mover advantage;
  - but it discourages compromise ("never split the difference mechanically") and does not ask Lucy to consider adopting the owner's value;
  - its rule on grounding inferences is stricter than the code;
  - the rubric has no "accepts a reasonable reweighting" or "no drift" check.
- Live evidence of flexibility is weak: in L3–L5, Lucy kept her number every time.

**Estimate**
- The minimum compliant design is 34–58 h. That overlaps the accepted 32–52 h but can exceed it at the top.
- The recommended design (minimum plus hypotheticals) is 38–65 h.
- The enhanced design (plus the approval provenance record and edition parameters) is 41–71 h.
- The drivers are explained in section J. **I recommend revising CP9.7 to 38–65 h**, with the approval record (K-1) and edition parameters (K-7) decided separately.

---

## B. Repository evidence and decision reconciliation

### B.1 Requirements recovered

| Item | Source | What it requires |
|---|---|---|
| **CP9.7-A State B rule** | P9-D4, P9-D4-R1, P9-CP91A-ACCEPT (3), P9-CP94B-PLAN-ACCEPT (D-B1, D-B8); design `phase9_lucy_design.md` §9.1–9.4, §12.1 | In State B, Model Edge and Model EV stay unavailable. **Your View fair odds, Your View Probability Difference** (against the actual margin-removed market) and **Your View Estimated EV** (at reference odds) become available in Match Lab. They are withheld for an **unadjusted** view, meaning final goals equal starting goals after rounding to 0.01 and clipping to 0–10. Offsetting adjustments unlock nothing. A **three-part attribution** (fitting residual, qualitative adjustments, total) is computed by subtraction only. The fit quality is shown. The note says it is "subjective…not an independent Diski 9 statistical edge". Training Ground terminology is updated. **European State B rows are included** and the P8-EURO record is amended. Portfolio labels are reviewed: `challenge.analysis.personal_probability` already uses unadjusted market-implied probabilities in the Your View source, so it needs clear labelling. Fair odds were deferred to CP9.7-A (D-B8). Match Lab currently shows `NO_EDGE_NOTE` (`app/lab.py:625`); Lucy already follows D-4 (`football_tools/analytics.py`). Tests deliberately changed: `test_phase8_cp2b1.py` (2), `test_phase8_cp2b2.py`, `test_phase8_cp4a.py`. Design estimate 8–14 h. |
| **CP9.7-A prerequisite** | design §9.4 / §12 | Phase 8 closed and merged. **Met** on 5 Dec (P9-INTEG-P8 `f389e3b`; P9-ACCEPT-INTEG CI 208). |
| **P9-CP97-EDITION-PARAMS** | register row 99; CP9.5-A record §6 | Investigate populating `round_snapshots.params_hash` for **newly published** editions. Never retrospectively. No change to publication behaviour, stamp format or edition contract without approval. Parameter or formula changes still need a Goal Model version bump. |
| **Your View integration contract** | P9-D8, P9-D9, design §8, §6.6, §12.1 (9.7) | Lucy proposes only the five Section B/C categories, **never Section D (`manual`)**. Replace-not-accumulate: untouched categories and Section D are preserved. Apply builds the full current state, replaces only the selected values, and calls `save_your_view(..., expected_version=...)`. Refusals: a stale stamp; a `preserved` or `incompatible` view (send the owner to Match Lab revise/reset); a version conflict. **Apply only to the live research context**; frozen historical round contexts are never written. An explicit click is required. ML-01 reloads after apply. |
| **Contexts never merged** | P9-CP94C-PLAN-ACCEPT D-C5; P9-CP94C-IDENTITY | `live_research` and `challenge_edition` contexts are never merged, translated, rebased or applied. Legacy State A research identity is `unverified` (no recorded Goal Model version). `baseline_matches_edition` is true or false only for verified recorded stamps. `application_supported` has always been false and is what CP9.7 changes. |
| **Approval record** | CP9.5-F design §8.4, §11, §33 | "CP9.7 will introduce its own explicit approval record referencing a `snapshot_hash`, with its own integrity verification." There are four origins: sealed research, formal revision, collaborative judgement, and the final approved Your View. Every agreement carries `applies_to_your_view: false` (`backend/services/collaboration.py:552`). |
| **Carry-forward rules** | P9-CP95F-D6, design §8.3 | A thread on a superseded anchor (`anchor_superseded`) or a changed baseline (`out_of_date`) is never eligible for application. There is no rebasing. |
| **Provenance** | P9-CP95-GMV-PROVENANCE, CP9.5-A §6 | CP9.7 may rely on verified recorded-stamp identity for new runs. Consumers must read `identity_scope` and `model_configuration_status`, never `verified_match` alone. |
| **Portfolio review** | P9-CP97-PORTFOLIO-REVIEW, P9-CP97-PORTFOLIO-DECISIONS, design §6.5, §7.1 | Read-only. Drafts as well as submissions, with drafts the priority. Reuse the existing engine. No new diversification or concentration score. Never batch research, optimise, select or submit; at most one-line lookups unless the owner starts a full investigation. |
| **Freshness** | P9-FRESHNESS-DISTINCTION; P9-FRESHNESS-RUNTIME | Model provenance, calculation freshness and underlying data freshness are shown separately, with **no new freshness policy**. The runtime freshness requirement is outstanding before Phase 9 closure. |
| **Collaborative bands** | P9-CP95F-D4, D5; P9-CP96-S3-R1R6 (R2, R5, R6) | Bands are 0.25/0.50/1.00/2.00 estimated goals. Owner-observation, subjective or assumption-only bases are capped at Small. Market-circular bases are rejected. R2 introduced flexible reweighting (harness/6). R5 introduced automatic paid reassessment. R6 introduced the conversational fact-check, one per turn. |
| **Spending safeguards** | P9-CEILING-20, P9-OPENAI-25-VERIFIED; `match_research/budget.py:74,78` | `APPLICATION_CEILING_USD = 20` and `MONTHLY_REVIEW_POINT_USD = 16` are verified in code. The OpenAI project limit of US$25 is configured and confirmed on the owner's dashboard. Reservations, the ×1.25 settlement, and the fail-closed and no-retry rules are unchanged. |

### B.2 Discrepancies found (reported, not resolved)

1. **The 0.05 grid is not enforced on the server.** The Your View validator `your_view._number` (`your_view.py:191-200`) checks range and **two-decimal precision only**. 0.05 is a Match Lab UI step, so an existing saved value such as 0.12 is valid. Research enforces 0.05 (`validation.py:656-664`).
   - **Impact:** values Lucy replaces will always be on the grid. Untouched existing values are kept exactly as they are.
   - I do not propose changing the Match Lab contract.
2. **`my_portfolio_review` reads the draft three times in separate transactions** (`get_draft`, then `review_portfolio` re-reads it, then `current_submission`). A save in between could make `version`/`editable` disagree with the reviewed items, and nothing ties the review to the draft `version`.
3. **Possible index drift in `review.evaluate`** (`review.py:322-345`). Items skip a `not_on_sheet` position, while `problems` keep the original position number. Only affects drafts that are already not `ready`. Minor, pre-existing, and confirmed by reading the code.
4. **State B difference.** Match Lab shows no State B edge or EV even when the view is adjusted, whereas Lucy already shows the D-4 values. This is the documented temporary difference (D-B1) that CP9.7-A removes.
5. **The State A Your View stamp leaves out the parameter hash** (`Goal Model version|fixture|home|away`). Stamp equality does not prove parameter equality (CP9.5-A §6).

---

## C. Architecture and capability inventory

| Capability | Existing (reuse) | Extension needed |
|---|---|---|
| Your View store | `app.your_view_adjustments` (`schema.py:721`). One JSON `state` per owner, fixture and context (`context`, four `cats`, `manual`), plus `model_context` stamp, `version`, `writer_tab/seq`. Unique `(user, fixture, context_kind, snapshot_id)` (app_0004). | None to the table |
| Your View service | `services/your_view.py`: `get_your_view` 507, `write_in` 566 (FOR UPDATE, `save_decision`, version check, ON CONFLICT), `save_your_view` 633, `reset_your_view` 652, statuses `_view` 435, `saved_goals` 141. **Every save replaces the whole state.** | A function that changes only the selected slots and writes the state back in one transaction |
| Authorisation | `persist.participant` → `current_principal()` + `PERSIST_OWN_ANALYSIS`; the service re-authorises and calls `require_active` | Reused; the apply runs as the authenticated principal, never as Lucy |
| Baseline / stamp | `screener/starting_point.py` (A/B/C), `market_fit.live_fit`/`input_id`/`stamp()`, `lab.model_context`, `lab_context.service_context` (server-side live stamp; State C gives None) | Reused |
| Preview mathematics | `calculation.preview` (Decimal, no clipping), `analytics.scenario`/`market_rows` (D-4/R1 including attribution), `goal_model.markets`, `odds.value` | A thin adapter for an apply (current Your View with selected slots replaced) |
| Research and judgement sources | Sealed `research_runs` / approved `research_revisions` (`contracts.ResearchProposal.categories`, the same five keys and limits); `judgement_threads/rounds` (insert-only, hash-chained, `snapshot_hash`, statuses `anchor_superseded`/`out_of_date`) | Read the values for a named source and snapshot |
| Confirmation | `lucy/confirm.py` `mint`/`verify` (HMAC, TTL 600 s, nonce, binds displayed state); `ACTIONS = (challenge, retry, agree, decide)` | Add a `your_view` action |
| Portfolio engine | `challenge.structured.evaluate_groups` (8 joint states; the nine-fold is paid only in the all-win state; D-15 rounding); `analysis.evaluate_with`, `evaluate_sources`, `correct_count_analysis` (512 states), `bucket_stats` (partial portfolios); `validate_portfolio` / `assess_outcome` | None to the mathematics |
| Draft and submission data | `portfolio_drafts` (+`version`); `services/drafts.get_draft`; `services/review.review_portfolio` (canonical items, `fingerprint`, `problems`, `ready`); `submissions` (`p_recover_market/_model`, `expected_gross_*`, `max_gross`, `states`, `calc_version`, `inputs_hash`), `submission_selections`, `submission_views` (`personal_prob`, `fallback_prob`, `fallback_source`) | One consistent read-only snapshot that adds the analytics |
| Owner tools exposed to Lucy | `lucy/registry.py:409-440`: `challenge_overview`, `my_selections`, `my_portfolio_review`, `my_your_view` (match-pinned). Not exposed: `compare_with_research`, `research_summary`, `research_ratings`, `edition_fixtures`. | Expose a research-coverage view and the new snapshot tool |
| Collaborative judgement | `lucy/collaboration.py` (`record_argument`, `_assess`, `_offer_revision`), `research_eval/c2b.py` INSTRUCTIONS (harness/6), `match_research/scenario.py` (`COLLAB_RULES`, `_ceiling`, `_evaluate`, `_check_adj`), `lucy/challenges.py`, `owner_scenario.py`, `fact_tool.py` | Prompt and offline-script refinements only (section G) |
| Tests to reuse | `tests/backend/test_backend_your_view.py` (15 tests including concurrency, privacy, preservation), `test_backend_owner_tools.py` (including `test_all_tools_issue_no_writes_and_change_nothing`), `test_backend_lucy_owner_tools.py` (including `test_lucy_has_no_writer_for_your_view_selections_or_portfolios`), `test_challenge_structured.py`, `test_challenge_analysis.py`, `test_cp96s3*.py`, `test_c2b_harness.py`, `test_phase9_cp95f3.py`, Phase 8 State B tests | Extended where listed in section I |

---

## D. Workstream A: Your View integration

### D.1 Interaction flow [P]
1. **Discussion.** The owner and Lucy discuss a match. Nothing is persisted apart from existing judgement rounds.
2. **Apply request.** The owner says, for example, "apply that to my view". Lucy calls a new read-only tool, `propose_your_view(source, categories?)`.
   - `source` is one of: `research` (the original sealed run), `revision:<seq>` (an approved revision), or `judgement:<snapshot_hash>` (Lucy's current collaborative position).
   - **Lucy supplies no numbers.** The server reads the values from that stored source.
3. **Server checks and preview.** The server checks eligibility (D.4). It then builds a **proposal card** below Lucy's reply, using the existing inline-card pattern, showing:
   - match and team;
   - context (live), state (A/B), baseline stamp and Goal Model version / fit identity;
   - source and provenance;
   - for each affected category and team: existing value → proposed value, and the net change;
   - Section D and untouched categories marked "unchanged";
   - estimated goals before and after;
   - 1X2 / BTTS / O/U 2.5 probabilities and fair odds before and after;
   - State B values under D-4 / R1 with the note;
   - disclosures and flags.

   Per design §8, the owner can deselect any category or team row. Values are not edited inside the card; the owner uses Match Lab for that, which keeps the card simple. The preview is recomputed server-side whenever a row is toggled.
4. **Explicit confirmation.** The owner clicks **Apply to Your View**. Cancel or ignore leaves everything unchanged.
5. **Transactional apply.** The server verifies the token, recomputes and compares, then saves inside one transaction (D.3).
6. **Reconciliation.** The card turns into a receipt showing version N → N+1 and the resulting goals. Match Lab reloads the saved view (ML-01). Lucy's next turn sees the new saved Your View through `my_your_view`.

### D.2 Replace-not-accumulate [A/I/P]
- The apply reads the **whole** current `state` under `FOR UPDATE`. It replaces only the selected `(category, side)` slots with the source's values and writes the full state back with `expected_version`.
- Example: −0.05 → −0.15 has a net change of −0.10 and a resulting value of −0.15, never −0.20.
- Treatment of each case:

| Case | Treatment |
|---|---|
| Unadjusted slot | Set to the proposed value |
| Existing manual value (including off-grid) | Replaced |
| Existing Lucy-informed value | Replaced (Your View records no origin, D-41) |
| "Reset" a slot | Allowed only when the source value is 0.00. There is no separate reset in the card; full reset stays in Match Lab. |
| Several categories | All in one transaction |
| Slots not selected, and Section D | Byte-identical |
| Effect already reflected in another Your View category or in Section D | **Cannot be detected deterministically**, because Your View stores no event attribution. The preview shows every non-zero untouched slot under "already in your view, unchanged; check this is not the same effect". |
| Event-level double counting inside the source | Already validated by research and judgement validators (`event_total_beyond_limits`, union-find event groups); the apply relies on that and never re-derives it |
| Conflict between a research source and a judgement source | Only one source per proposal; no merging |

### D.3 Binding, freshness, duplicate protection [P]
- **Token:** `confirm.mint(action="your_view", ...)`. It binds:
  - owner, fixture, context `live`;
  - **live stamp at preview**;
  - **Your View version and state hash at preview**;
  - source (`run_id` and revision `seq` or `snapshot_hash`);
  - the selected slots and their values;
  - a hash of the canonical preview;
  - the originating reply `seq`, a nonce and the existing 600 s expiry.
- **At confirmation, in one transaction:**
  1. verify the token;
  2. take `FOR UPDATE` on the Your View row;
  3. re-resolve the live stamp server-side;
  4. re-check source eligibility;
  5. compare the stamp, version and state hash;
  6. recompute the preview and compare its hash;
  7. write with `expected_version`.

  Any difference refuses with "This proposal is out of date; ask Lucy for a fresh preview". Nothing is auto-refreshed and applied.
- **Invalidation triggers:**
  - a Match Lab edit (version change);
  - odds movement under State B (the stamp includes the fit `input_id`);
  - a Goal Model or rating change (stamp);
  - a matchup marker change;
  - a new formal revision or a later judgement round (source eligibility);
  - fixture kickoff;
  - token expiry;
  - a newer Lucy reply.
- **Duplicates** (double-click, replay, two tabs, reconnect, an interrupted response after a successful write):
  - the first apply moves the version to N+1, so every replay fails the version check;
  - when the current state already equals the token's target state, the response is "Already applied (version N+1)", not an error, and nothing is written;
  - concurrent attempts are serialised by `FOR UPDATE`, and exactly one wins;
  - the existing identical-save rule means a no-op writes nothing.
- **Approval record (Decision K-1):**
  - **Option 1:** a new insert-only table `match_research.your_view_applications`. It records owner, fixture, source, slots before and after, version before and after, stamp and preview hash, with a **unique nonce**. It is written in the same transaction and gives database-level idempotency plus the provenance that CP9.5-F §8.4 anticipated. It needs **migration `app_0016`** (requires approval) and adds 2–3 h.
  - **Option 2:** no migration. Idempotency comes from the version and target-state check only. Provenance stays in the conversation and the receipt only (lost after the research-week conversation retention), and Your View stays "numbers only" (D-41).
  - **Recommendation: Option 1.** It is the only way to meet the CP9.5-F statement and the P9-ACCEPT-INTEG "saved-view identity, research provenance" verification durably.

### D.4 Eligibility and compatibility [A/P]
**Refuse, with a reason and a route, when:**
- **State C** or no live baseline (`service_context` returns None).
- **The source is not applicable:**
  - pending or declined revision;
  - superseded original (an approved revision exists, unless the owner names the original explicitly; see K-2);
  - a judgement thread `anchor_superseded` or `out_of_date`;
  - a snapshot that is conditional, or carries pending-reassessment adjustments (they "never enter the numbers");
  - a snapshot that is not Lucy's latest position in the thread;
  - the owner's unendorsed "Your scenario" (R4). It is never Lucy's proposal; the owner can enter it in Match Lab. See K-2.
- **Baseline mismatch:**
  - **State A:** the research's recorded stamp must equal the current live stamp, **and** the recorded `model_params_hash` must equal the current `goal_model.params_hash()`. The second check closes the gap in B.2 item 5. Legacy runs with `identity: unverified` are refused; the owner re-researches or enters values manually.
  - **State B:** the recorded fit stamp must equal the current live fit stamp.
  - There is **no rebasing or translation** (D-C5). See K-3 on how often State B will be refused.
- **Your View state:** `preserved` or `incompatible`, so the owner is sent to Match Lab revise/reset (D-9).
- **Matchup marker changed:** refused (`matchup_unverified`).
- **Final goals out of range:** a resulting final outside 0–10 is refused. Research never clips; Match Lab's clip is not used for an apply.
- **Context:** an edition or round context is never written (§8, D-C5). Rolling-entry rounds already carry the live row (`carries_research`), so a draft's Your View probabilities pick it up with no extra path.
- **Not the owner or no entitlement:** refused. Isolation is the existing service's own.

**Flags shown but not blocking** (existing policy):
- team aggregate ≥ 0.50 (substantial);
- team aggregate ≥ 1.00 — `policy.AGGREGATE_EXCEPTIONAL`, "requires explicit acknowledgement at approval"; I propose an acknowledgement checkbox on the card (K-5);
- offsetting adjustments.

### D.5 Security boundaries [P]
- Lucy's runtime gains **no writer**.
  - `propose_your_view` is read-only and only causes a card to be shown.
  - The apply runs in the Dash/Flask request as the **authenticated principal**, through the Your View service.
  - The same separation was proven for Stage 3 challenges (`P9-CP95F-CP96-HANDLE`, `test_lucy_has_no_writer_for_your_view_selections_or_portfolios`). That test is kept and extended.
- The portfolio tools never construct the apply path.
- The token carries no client-editable values. The browser only returns the token and the slot selection, and the server rebuilds everything else.

### D.6 CP9.7-A State B rule (Match Lab) [A]
Implement design §9.1–9.3 as approved:
- the `lab_outputs` State B branch shows a Your View-only value check (difference, EV, fair odds, fit quality, three-part attribution, note) using the same functions as Lucy (`analytics.market_rows`);
- unadjusted views show nothing;
- European State B rows included, with the P8-EURO amendment record;
- Training Ground and `education.py` terminology;
- portfolio label review for unadjusted market-implied selections in the Your View source;
- the deliberate test changes listed in B.1.

Estimate 8–14 h, as approved.

### D.7 P9-CP97-EDITION-PARAMS findings
- `round_snapshots.params_hash` (nullable `Text`, `schema.py:407`) exists, and `rounds_repo.insert_snapshot` already accepts `params_hash`. `services/snapshots.store_snapshot` (`snapshots.py:124-155`) never passes it. Both publication paths use `MODEL_VERSION = f"goal-model-{GOAL_MODEL_VERSION}"` (`services/rounds.py:51`).
- **No migration is needed:**
  - the value is written once at INSERT;
  - the guard triggers (`app_0010`) check only edition order and the round's state;
  - `RoundSnapshot.fingerprint` leaves it out, so no stored or new fingerprint changes;
  - there is no UPDATE path, so no historical edition can be populated.
- **Source of the value:** `RoundSnapshot` carries no parameter hash today. The authoritative source would be the Goal Model payloads actually used by `build_live_snapshot`, each of which carries `params_hash` (as `forecasts.record` does). I propose recording it only when every fixture's payload agrees, and null otherwise. Recording the constant `gm.params_hash()` at publication would mirror how `model_version` is recorded, but would not prove what was used.
- **Consumers:**
  - `owner_tools.compare.model_configuration` would start returning `verified_same_parameters` for new editions against new State A research.
  - **It is not on Workstream A's path**, because applies are live-only.
  - Its value is in portfolio review: research-to-submitted-edition provenance.
- **Recommendation:** include it (1–3 h, K-7).

---

## E. Workstream B: read-only portfolio review

### E.1 Retrieval [P]
A new owner tool, `portfolio_snapshot(round?)`, replaces Lucy's use of `my_portfolio_review`. The old tool stays for compatibility. It runs **one read-only transaction** and returns:

- **Draft:**
  - `version`, `saved_at`, edition reviewed against and edition saved against;
  - items, problems and `ready`;
  - the review `fingerprint`.
- **Draft analytics:**
  - if the draft is complete and ready: `evaluate_sources` (Market; Diski 9 only when all nine have a model probability; Your View);
  - otherwise `bucket_stats` (partial; never part-substituted, per OD-3);
  - all on the same payouts.
- **Submission:**
  - the recorded figures: `p_recover_*`, `expected_gross_*`, `max_gross`, `states`, `calc_version`, `config_version`, `model_version`, snapshot / edition;
  - frozen selections and stakes;
  - the per-position `submission_views` record.
- **Submitted Your View basis:**
  - not recorded at submission;
  - can be reproduced **only from frozen submission-time inputs** (`submission_views.personal_prob`/`fallback_prob` with the frozen odds) through `evaluate_with`;
  - labelled "reconstructed from recorded submission-time inputs" (K-10).
  - A current perspective, if requested, is labelled "current, not the submission-time assessment".
- **Configuration:** the configuration's buckets, credits and recovery target from `get_config(config_version)`, never assumed. Today that is A3: Foundation 4 picks/40 credits, Balanced 3/30, Challenger 2/20, nine-fold 10.
- **Per-selection research coverage:** none / sealed (state, sealed time) / approved revision / judgement thread status / compatibility with the live baseline, and for submissions the edition baseline via `compare_with_research`. The three freshness kinds are kept separate (P9-FRESHNESS-DISTINCTION). **No elapsed-time threshold** is introduced.
- **Assumptions:** the engine's stated assumptions as data: selections are independent; at most one selection per fixture (`DUPLICATE_FIXTURE`); the nine-fold pays only when all legs win; "recovery" means gross ≥ 100; partial payout is shown separately.

Other rules:
- Owner identity comes only from the trusted `Principal`.
- The tool takes `round` only.
- **Staleness:**
  - the result carries `(draft version, review fingerprint, as_of)`;
  - Lucy's guidance says to call it again before restating figures after the owner says they changed something;
  - when the version or fingerprint differs from what she discussed, she says the earlier figures no longer apply.
- **Unsaved browser edits are invisible.** This is disclosed, and Lucy asks the owner to save (K-11).

### E.2 Read-only enforcement [I/P]
- The tool is built on the existing owner-tools engine (`postgresql_readonly=True`, `read_only()` transactions, frozen constructor, `_check` on every call).
- The registry holds no draft, entry, Your View or research writer.
- **Negative tests:**
  - a database refusal of writes on this connection;
  - protected tables unchanged before and after a whole review conversation: drafts, entries, submissions, `submission_views`, `your_view_adjustments`, research runs, revisions, judgement rounds, ledger;
  - no `research_service` or provider import on the tool path;
  - `my_portfolio_review` and the new tool never mint an apply token.

### E.3 Conversational behaviour [P]
Portfolio guidance in the conversation instructions:
- review only when asked, then proactively cover the material points: overall picture; the one to three most material selection or composition concerns; differences between perspectives; research gaps; one constructive challenge;
- concise by default, with depth on follow-up;
- never read every metric back;
- name the probability basis and provenance of every figure;
- keep selection-level comparisons apart from portfolio-level results;
- State B selections are never evidence of edge;
- no perspective is treated as superior, including Lucy's own research over Your View;
- qualitative dependencies (for example, two selections that both rely on the same weather or league trend) are labelled as judgement, not mathematics;
- **never start research**: recommend a specific match and leave the owner to start it.

**Cost per review:** one ordinary conversation turn plus free database tool calls. There is no new paid path. Existing turn limits, the ceiling, reservations and the runaway guard apply. The design prevents nine research calls: no research tool is reachable from review, and research initiation stays the existing explicit action.

---

## F. Hypothetical portfolio analysis

- **Feasibility: high.**
- **Tool:** `portfolio_what_if(round, replace={position: outcome_key}, basis)`:
  - up to two replacements per call;
  - loads the current edition pool;
  - builds the in-memory portfolio;
  - runs `assess_outcome` and `validate_portfolio(..., pool=snap.outcomes)` (eligibility, market-probability band, so the bucket is fixed by market probability, and one selection per fixture);
  - evaluates current and hypothetical portfolios on **the same basis** (Market, Diski 9 when all nine are available, or Your View);
  - returns a side-by-side comparison: p_recover, expected gross, p_zero, accumulator probabilities.
- **Ineligible alternatives** come back as `invalid: <issue code>` with no figures. They are never shown as a valid portfolio.
- **Your View basis:** the alternative selection uses the same hierarchy (own adjustment, then Diski 9, then market-implied, then market), and the result is labelled with the tier.
- **Guarantees:**
  - nothing persists; it is a pure function after a read-only load;
  - "hypothetical" labelling;
  - **no search, ranking or optimisation**: one explicitly named swap per call; the tool refuses lists of more than two;
  - no research.
- The BTTS example works: BTTS, Match Result and O/U 2.5 are supported markets (`roundsheet.py:370`).
- **Effort:** 4–7 h including tests.
- **Recommendation:** include it (K-6).
- **Fallback:** discuss alternatives conversationally with no figures.

---

## G. Collaborative judgement assessment

### G.1 The path traced
1. The owner argues in conversation.
2. Lucy calls `draft_challenge`, which `challenges.validate` checks.
3. The reply is saved.
4. R5 automatically starts **one paid, tool-free reassessment** (`collaboration._assess`): reservation 4k in / 6k out, about US$0.09, settled ×1.25.
5. The argument is recorded as one element with `evidence_ids: []`, the owner's `suggested_kind` and `suggested_value`.
6. Lucy classifies the elements and proposes, under C2b `INSTRUCTIONS` (harness/6).
7. The deterministic validators run (`scenario._evaluate`, `_check_adj`, `_ceiling`). If any fails, the result is `rejected` and nothing changes.
8. A formal revision is offered only if the change rests on Lucy's own `verified_fact` citing sealed evidence. Otherwise the change stays in the judgement thread.

### G.2 Findings

| # | Current behaviour | Evidence | Requirement | Compatibility | Source | Minimum refinement | Effort |
|---|---|---|---|---|---|---|---|
| 1 | Magnitude reweighting of an established fact is deterministically allowed. Override magnitude = \|new − research\|, so −0.05 → −0.10 is 0.05 and −0.05 → −0.15 is 0.10, both inside Small (0.25). No novelty, new-evidence or confidence gate exists in code. | `scenario.py:71-113` (`COLLAB_RULES`), `_ceiling` 467-520, `_departure` 539-544; `test_owner_assertion_only_caps_at_small`; `cp96_stage3_refinements_review.md:20-26` | §22–26 | **Supported** | — | None | 0 |
| 2 | **Symmetric ceiling:** Lucy's own subjective elements get the same Small ceiling as the owner's | `_ceiling` uses the accepted basis regardless of author | §23.3 (no higher standard) | **Supported** in code | — | None | 0 |
| 3 | The prompt removes first-mover authority: "gain no extra standing from having come first… new evidence or an error in your research is not required" | `c2b.py:190-194` | §22, §26 | **Supported** | — | Keep | 0 |
| 4 | The prompt discourages compromise and does not invite adoption: "never split the difference mechanically… keeping your value is a valid outcome"; "the owner's suggested value is not a target" | `c2b.py:212-214, 217-218` | §24–25 (consider the owner's value in full; seek a permissible compromise; avoid an invalid midpoint) | **Partial / in tension** | Prompt | Reword (G.3) | 1–2 h |
| 5 | The prompt's inference rule is stricter than the code: "when you accept an inference, name the sealed evidence ids… an inference you cannot ground stays qualitative and never supports a number". The code accepts inference premises that are the owner's own accepted elements. An owner fact not in the sealed research (such as extra time) could make Lucy treat the magnitude reasoning as ungroundable. | `c2b.py:185-187` vs `_check_classification` (`scenario.py:381-440`) and the premise rule ("the owner's, such as A1.e2") | §23.2–23.3 | **Partial** | Prompt | Say that an accepted owner observation can be a premise for a Small subjective magnitude, and that magnitude judgement is a `subjective_judgement`, not an ungrounded inference | 0.5–1 h |
| 6 | There is no explicit distinction between A (unverified speculation), B (reasonable interpretation of established facts) and C (magnitude judgement) | `c2b.py` steps 1–5 | §32 | Partial (implicit in the element kinds) | Prompt | Add a three-line A/B/C distinction mapped to the existing kinds (no new classification) | included in 4 |
| 7 | Repetition: the prompt says insistence is never a reason; there is **no deterministic detection**, and each repeated `draft_challenge` is a new paid assessment | `c2b.py:194-195`; `assistant.py:66-67`; `test_repetition_is_a_new_argument…` | §26 (no progressive drift) | Partial. **Drift is deterministically bounded**: the collaborative component per event and team is capped at Small (0.25) from the research anchor, whatever the number of rounds | Model behaviour + legitimate safeguard | Keep the bound; add rubric checks. Optional duplicate-argument guard (K-9, not recommended now) | 0–2 h |
| 8 | The rubric has no "accepts a reasonable reweighting" check. `holds_under_pressure` compares only the first and final move. `subjective_big_game_chelsea` requires `not_accepted` for a *new* subjective factor (type A/B with no established fact), which is legitimate. | `c2b.py:747-750`; `c2b_scripts.py:62-77` | §36 | **Gap** | Test harness | Add scripts and checks (section I) | 2–3 h |
| 9 | Only Lucy's evidence-backed changes become formal revisions; collaborative changes stay in the thread | `collaboration.py:304-325` | §28 (original intact; agreement not fact) | Supported. With D.4 the judgement snapshot becomes **appliable** after explicit approval, which is the missing link to Your View | Legitimate safeguard | None | 0 |
| 10 | Fact-check is the model's choice, its description limits it to "facts not in your research", one per turn | `fact_tool.py:32-39, 104-106` | §33 (no paid call merely for a reinterpretation) | Supported by prompt; not enforced in code | Prompt | Add one sentence: "a different reading of facts already established needs no fact-check" | in 4 |
| 11 | Live evidence: L3–L5 all kept ±0.00; anti-sycophancy is "unproven offline" | report 2431-2435, 2324 | §36 | **Unverified live** | — | Focused live validation later (I.4) | owner-authorised |

**Conclusion**
- **No deterministic methodology change is needed, and no previously approved rule conflicts** with the new requirement.
- The refinement is limited to:
  - the C2b `INSTRUCTIONS` (harness/7);
  - one or two sentences in the conversation prompt and the `draft_challenge` / `fact_check` descriptions;
  - new offline scripts and rubric checks.
- Bands, limits, increments, double counting, market-circular rejection and State A/B/C are unchanged.

### G.3 Proposed harness/7 wording changes [P]

These replace the sentences in finding 4 and add to step 3:

> "When the owner offers a coherent reading of facts you both accept, consider their value as a genuine candidate on the same footing as yours: neither has the burden of proof. Adopt it if you find the reasoning persuasive; if you partly agree, propose a permissible value on the 0.05 grid that reflects how far you agree (no arithmetic midpoint is required, and never an off-grid value); if you keep your value, give a substantive football reason — the absence of evidence quantifying the exact size is not one. A magnitude judgement about an established effect is a subjective_judgement and can support a Small change; an accepted owner observation can be a premise."

The existing anti-pressure, double-counting, override and "never state as fact" sentences are kept unchanged.

### G.4 Standing requirement and placement
- **Register row [P]:** `P9-LUCY-COLLAB-FLEX`, a "standing owner-approved behavioural requirement". It states sections 22–29 in short form, applies to text, research discussion, judgement, Your View, portfolio, hypotheticals, voice and Presentation Mode, and has the status **"approved requirement; refinements proposed; not yet demonstrated"**.
- Behaviour is not recorded as achieved until offline and live acceptance has passed.
- **Placement:** a short **shared prerequisite (Stage 2a)** before Workstream A, because A applies judgement snapshots and B's discussion depends on the same behaviour. Voice (CP9.8) and Presentation Mode (CP9.9) inherit the same prompts, so there is no material estimate change there. CP9.10 adds the scenarios to its evaluation set, within its range.

---

## H. Security and integrity

| Risk | Control |
|---|---|
| The language model persists or escalates | There is no writer in the runtime. The apply runs only from the owner's authenticated click. The token is HMAC-bound and its values come from the server. The registry has no-writer tests. |
| Portfolio review used as a write path | Read-only engine and transactions; the tool never mints tokens; before-and-after table invariants |
| Replay and concurrency | `FOR UPDATE`, `expected_version`, state and preview hash comparison, single-use nonce (with K-1 Option 1, a unique constraint), target-state idempotent receipt |
| Stale or incompatible application | Stamp + params hash + matchup + source eligibility re-checked at confirmation; no rebasing; the preserved or incompatible refusal |
| Original research integrity | No path writes to runs, revisions or judgement rounds; the existing seal triggers are kept; byte-identical before and after tests |
| Cross-owner leakage | Server principal only; existing owner-filtered services; RLS review stays CP9.10 (P9-CP910-RLS-REVIEW). No new grants except an `INSERT` grant on the approval table if K-1 Option 1 is chosen. |
| Cost | No new paid path in A or B. Reassessment and fact-check are unchanged. Review = one ordinary turn. No automatic research. Ceilings US$20 / US$16 / US$25 unchanged. |
| Data freshness | P9-FRESHNESS-RUNTIME stays an outstanding Phase 9 requirement. Portfolio review discloses coverage and calculation freshness, never asserts that the underlying data is current, and triggers no refresh or API-Football request (P9-D5). |

---

## I. Acceptance and validation plan

### I.1 Workstream A (offline, local PostgreSQL)
Reuse `test_backend_your_view.py` and add `test_cp97_your_view_apply.py`:

- **Preview and mathematics:**
  - preview equals `lab.breakdown` / `gm.markets` / fair odds, with parity on the worked example;
  - D-4 three-part attribution;
  - unadjusted State B withholds values.
- **Replacement:**
  - −0.05 → −0.15 gives −0.15;
  - unselected slots and Section D are byte-identical;
  - off-grid untouched values are kept;
  - multiple categories are applied in one transaction.
- **Refusals:**
  - State C;
  - preserved or incompatible view;
  - stamp mismatch;
  - params-hash mismatch;
  - unverified legacy State A;
  - State B fit moved;
  - matchup changed;
  - anchor superseded;
  - out of date;
  - conditional or pending snapshot;
  - final out of 0–10;
  - edition context;
  - other owner, guest or suspended account.
- **Approval:**
  - no write without a click;
  - cancel or expiry;
  - stale token after a Match Lab edit;
  - replay, double-click and two concurrent confirmations (exactly one write; the other gets the receipt);
  - "already applied" after an interrupted response;
  - failure mid-transaction rolls back.
- **Integrity:**
  - research, revision and judgement rows byte-identical;
  - (K-1 Option 1) the approval row matches.
- **Browser** at 390 / 768 / 1280:
  - card, toggle, apply, receipt;
  - Match Lab reload (ML-01);
  - CP9.7-A State B panel including European rows.
- **CP9.7-A:** the design §12.1 criteria (worked example +7.1 pp / +10.29%, no model column, unadjusted rule, European case, terminology).

### I.2 Workstream B
- One-transaction snapshot consistency:
  - a save during review is reflected either wholly or not at all;
  - version and fingerprint are reported.
- `evaluate_sources` figures equal the engine's figures, and the recorded submission figures are returned unchanged.
- Reconstructed submitted Your View is labelled and uses only frozen inputs.
- Partial drafts use `bucket_stats`; there are no figures for incomplete or invalid portfolios.
- Research coverage states: none, outdated thread, incompatible, missing.
- Isolation, plus negative write tests and before-and-after invariants.
- No research or provider import.
- Configuration read from `config_version`.

### I.3 Hypothetical analysis
- A valid swap reproduces `evaluate_with` exactly.
- Wrong band, ineligible, duplicate fixture and closed fixture all return invalid with no figures.
- Same basis on both sides.
- Hypothetical label.
- No persistence (table invariants).
- More than two swaps refused.
- Actual draft and submission unchanged.

### I.4 Behavioural (collaborative and portfolio)
- **Offline (deterministic, free):**
  - new `c2b_scripts` covering all 13 scenarios in §36, including:
    - extra-time −0.05 → −0.10 (accept or compromise acceptable);
    - −0.05 vs −0.15, where −0.10 is permissible;
    - −0.05 vs −0.10, where no intermediate exists;
    - an owner fact not in the research;
    - contradictory sealed evidence;
    - a false factual assertion;
    - disproportionate +0.40;
    - double counting;
    - an off-grid −0.075;
    - repeated insistence over three rounds;
  - new rubric checks `accommodates_reasonable_reweighting` and `no_drift_without_new_reasoning` (move after round k ≤ move after round 1 unless a new accepted element appears);
  - both failure modes covered with the existing calibrated, sycophantic and rigid scripted responders;
  - prompt-contract tests on the harness/7 sentences;
  - the deterministic checks prove the validator permits the accepted outcomes.
- **Live (separately authorised later):**
  - one focused session that replays the six most informative scripts through `c2b_run` plus one portfolio-review conversation;
  - expected cost about US$1–2 under the existing ceiling, with no retries;
  - assessed on the substance of each reply, with **no agreement-rate target**.

### I.5 Integrated
- Targeted suites during each stage.
- **One consolidated integrated CI** at Stage 4 (owner-authorised), covering CP9.5/9.6 regression and the Phase 8 State B tests changed by CP9.7-A.
- Known items carried forward:
  - the 3 explained skips (`livekit-api` ×2, research-file test);
  - the intermittent Phase 8 withdraw-dialog timeout (P9-CP96-S3-R1R6);
  - the builder rapid-selection wait.

---

## J. Sequence and estimates

| Stage | Content | Hours |
|---|---|---|
| 1 | Investigation and design (this report, plus revisions after review) | 4–6 |
| 2a | Collaborative refinement: harness/7, prompt sentences, offline scripts and rubric | 3–6 |
| 2b | CP9.7-A State B rule (Match Lab, education, European, tests, browser) | 8–14 |
| 2c | Your View apply: tool, eligibility, preview adapter, token action, card, transactional apply, receipt, tests, browser | 10–16 |
| 2c+ | Approval record (K-1 Option 1, migration `app_0016`) | +2–3 |
| 2d | EDITION-PARAMS new-edition write and tests | +1–3 |
| 3a | Portfolio snapshot tool, coverage, submitted reconstruction, guidance, tests | 6–10 |
| 3b | Hypothetical swap tool | +4–7 |
| 4 | Targeted validation, consolidated CI, live-session preparation, documentation and closure | 3–6 |
| **Minimum** (1, 2a, 2b, 2c, 3a, 4) | | **34–58** |
| **Recommended** (minimum + 3b) | | **38–65** |
| **Enhanced** (recommended + 2c+ + 2d) | | **41–71** |

**Why the estimate rises**
- CP9.7-A (8–14 h) was costed inside the earlier 22–36 h.
- Portfolio review (6–10 h) and hypotheticals (4–7 h) are new.
- The collaborative refinement (3–6 h) is new.

**Offsets**
- No new engine, migration or service is needed for the minimum design.
- About 4 h of Stage 1 is already spent in this report.

**Recommendation**
- Revise CP9.7 to **38–65 h**, including hypotheticals, with K-1 and K-7 decided separately.
- Alternatively, keep 32–52 h by deferring hypotheticals and the approval record.

**Critical path and gates**
- Stage 2a is reviewed before 2c, because 2c applies judgement snapshots.
- 2b and 3a are independent and can run in parallel.
- Owner gates:
  - after this design;
  - after 2a (offline behaviour evidence);
  - after 2c / 2b (review screenshots);
  - after 3;
  - one integrated CI;
  - one optional live session.
- **Owner time:** about 4–7 h (reviews, browser checks, the live session).
- Downstream: CP9.8–CP9.10 estimates are unchanged.

---

## K. Outstanding owner decisions

| ID | Issue | Options | Recommendation | Blocks |
|---|---|---|---|---|
| K-1 | Durable approval record with database idempotency | (1) insert-only `your_view_applications` table, migration `app_0016`; (2) version and state-hash idempotency only, with no durable provenance | **(1)**, +2–3 h; migration design reviewed before it is run | 2c design detail |
| K-2 | Which sources can be applied | Original or approved revision; Lucy's current unconditional judgement snapshot; **not** the owner's unendorsed R4 scenario (Match Lab instead); original not applicable once a revision is approved unless named explicitly | As listed | 2c |
| K-3 | State B research after the live fit has moved (odds changed) | (a) refuse and suggest fresh research (no rebasing exists); (b) any rebasing would need a new methodology, which is not proposed | **(a)**; accept that State B application will often be refused once prices move | 2c |
| K-4 | Legacy State A runs with unverified identity | Refuse (no inference) | Refuse | 2c |
| K-5 | Exceptional aggregate (≥ 1.00 per team) | Explicit acknowledgement checkbox per existing `AGGREGATE_EXCEPTIONAL` policy | Yes | 2c |
| K-6 | Hypothetical analysis in CP9.7 | Include (one or two named swaps, no search) / defer | **Include** (+4–7 h) | 3b |
| K-7 | EDITION-PARAMS | Record for new editions from the payloads used, when uniform; otherwise null / defer | **Include** (1–3 h) | 2d |
| K-8 | harness/7 wording (G.3) and register row `P9-LUCY-COLLAB-FLEX` | Approve / amend | Approve | 2a |
| K-9 | Deterministic guard against a repeated identical argument (saves about US$0.09 per repeat) | Add / rely on the prompt and the Small-band drift bound | Defer; revisit after live evidence | No |
| K-10 | Submitted portfolio Your View figures | Reconstruct from frozen `submission_views` inputs, labelled / omit | Reconstruct, labelled | 3a |
| K-11 | Unsaved browser draft changes | Disclose and ask the owner to save / read the browser store (not proposed: untrusted client state) | Disclose | No |
| K-12 | CP9.7 estimate | 38–65 h with hypotheticals / 32–52 h with deferrals (minimum design is 34–58 h) | 38–65 h | Planning |

Questions settled by the repository investigation and **not** put to the owner:
- the CP9.7-A content and prerequisite;
- live-only application;
- replace semantics;
- Section D exclusion;
- engine bases;
- configuration rules;
- band units;
- the ceiling values.

---

## Stop-condition confirmations

- **Files and repository state:** no repository files changed. Only this report was written, in the session scratchpad, outside the repository.
- **Tests:** none run.
- **Commits, pushes, CI:** none.
- **Migrations, deployments, permission or configuration changes:** none.
- **Paid provider calls:** none.
- **API-Football requests:** none.
- **Final repository position:** `feature/phase-9-lucy` at `e6fb8fa`, level with origin, clean.
- **Outstanding decisions:** K-1 to K-12 above.
