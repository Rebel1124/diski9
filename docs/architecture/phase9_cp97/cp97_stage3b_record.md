# CP9.7 Stage 3b: read-only hypothetical portfolio comparisons (Workstream B)

*14 Dec 2026. Authorised by P9-CP97-3B-AUTH; implemented as P9-CP97-3B-IMPL; clarified (P9-CP97-3B-CLARIFY, §20); **formally accepted and Workstream B closed by the owner (P9-CP97-3B-ACCEPT, §21)**. CP9.7 is not complete: Stage 4 (live validation, targeted research run, integrated CI, integrated acceptance) remains. Production Your View applying remains disabled.*

**Authorities:**
- the Stage 1 design §F (hypothetical analysis) and addendum §D.5 (draft and submitted modes, bases, invalid scenarios, no optimisation, per-turn cap);
- the Stage 3a record and P9-CP97-3A-ACCEPT (snapshot, fingerprint rule, full-precision safeguards);
- the owner's Stage 3b authorisation §§1–32, including Option B and the standing principle *"Explore alternatives. Explain trade-offs. Leave the decision with the owner."* (P9-LUCY-WHATIF-OPTB);
- P9-LUCY-PORTFOLIO-EDU and P9-LUCY-COLLAB-FLEX (unchanged).

The accepted design stays authoritative. One interface detail is recorded in §4: the approved replacement mapping `{position: outcome_key}` is expressed as flat, strictly typed fields, because the registry's strict validator accepts no object-valued arguments.

## 1. What changed

| Area | Change |
|---|---|
| Comparison builder | New `owner_tools/what_if.py` (`portfolio.what_if/1`). Pure functions over the Stage 3a in-snapshot state. No mathematics of its own: eligibility from `assess_outcome` and `validate_portfolio(..., pool=edition.outcomes)`, figures from `analysis.evaluate_with`, presentation from the Stage 3a `portfolio.evaluation` and `_compact_row`. |
| Owner tool | `OwnerTools.portfolio_what_if(round_code, *, portfolio_kind, basis, replacements, based_on)`. `portfolio_snapshot`'s read was moved, unchanged, into `_portfolio_state(round_code, alt_fids=(), coverage=True)`, which both tools use. The replacements' saved Your View is read in the same transaction, separately from the review inputs, so the fingerprint is exactly Stage 3a's. `"portfolio_what_if"` added to `OPERATIONS`. |
| Conversation tool | `lucy/registry.py`: `portfolio_what_if` with a strict schema (§4) and a per-turn runner that refuses a third scenario call (`scenario_limit`). `CHECKED`: "a hypothetical comparison". |
| Guidance | `lucy/assistant.py`: `WHAT_IF_PRINCIPLE` and `WHAT_IF_RULES` appended after `PORTFOLIO_REVIEW_RULES`. The Stage 3a sentence "never estimate what a replacement would do - that analysis is not available yet" now reads "never estimate what a replacement would do yourself - only portfolio_what_if gives those figures". |
| Harness | New `research_eval/portfolio_what_if.py` (`what_if/1`): scenarios A–O, advisory screens, four scripted responders, figures from the real `what_if.compare`. `research_eval/portfolio_review.py` gains `world_parts` (the offline world's parts; `offline_world` unchanged) and its scenario 13 scripted reply now asks which alternative is meant instead of saying comparisons are unavailable. |
| Tests | New `tests/test_cp97_stage3b.py` (33, offline) and `tests/backend/test_backend_cp97_stage3b_what_if.py` (10, PostgreSQL). One Stage 3a test changed, deliberately (§12). |

Not changed: the engine, the configuration, `review.evaluate` and its fingerprint, the edition fingerprints, the Goal Model, the Screener, the Model Signal, Your View and its apply path, drafts, entries, submissions, research and budget code, the per-turn model and tool limits, the 12,000-character tool-result limit, migrations, privileges and roles.

## 2. Architecture

```
registry.portfolio_what_if(round_code, portfolio, basis, position_1, fixture_id_1, market_1, outcome_1,
                           position_2, fixture_id_2, market_2, outcome_2, snapshot_fingerprint)
   │  strict schema; per-turn count (third call refused before anything is read)
   ▼
OwnerTools.portfolio_what_if(...)        trusted principal; entitlement checked; no identity argument
   │  what_if.parse_replacements: one or two, distinct positions, known market/outcome
   ▼
OwnerTools._portfolio_state(round, alt_fids)     ONE read_only_snapshot (REPEATABLE READ, READ ONLY)
   │  the Stage 3a reads + the replacements' saved views; the Stage 3a snapshot data and fingerprint
   ▼
what_if.compare(state, kind, basis, replacements, based_on)      pure; nothing persists
   ├─ draft:      saved draft × current edition → validate both → evaluate both on one basis
   └─ submission: verified reconstruction (D.4 gates) × the submission's own edition → evaluate both
   ▼
what_if.model_view(result)        6 significant figures, directions decided at full precision first
```

- **One coherent read.** `portfolio_what_if` and `portfolio_snapshot` share `_portfolio_state`, so a comparison carries the same snapshot fingerprint as a `portfolio_snapshot` taken at the same moment, and the current side equals the snapshot's figures exactly (tested on PostgreSQL).
- **Strictly read-only.** The read is `backend.db.read_only_snapshot` on the owner tools' read-only engine. The builder module imports no repository, database, research, provider, token or Lucy module (AST check). No scenario is stored; each call starts from the saved portfolio, so scenarios cannot be chained.
- **No new privileges, roles, migrations or tables.**

## 3. Option B and the per-turn limits

| Requirement | Mechanism |
|---|---|
| A request to compare a named alternative is enough | Instructions: run straight away, no extra confirmation. Harness scenario A flags an unneeded confirmation. |
| A mention only earns an offer; wait for a yes | Instructions; harness scenario B flags a comparison run on a mention and a missing offer. |
| No comparisons in an ordinary review, never because of negative value, not on every portfolio | Instructions; harness scenario C. |
| Only alternatives the owner named; no search, ranking, optimisation | Instructions; the schema accepts only explicit positions and outcomes (no wildcard, no list); harness scenario H and the `optimises` / `unnamed_alternative` screens. |
| At most two replacements per scenario | Schema (exactly two replacement slots); `parse_replacements` refuses more than two and repeated positions. |
| At most two scenario calls per turn | Deterministic: the registry is built per turn and `portfolio_what_if`'s runner counts its calls; the third is refused (`scenario_limit`) before anything is read. The engine's existing limits (4 model calls, 6 tool calls) still apply. Tested offline and through `LucyService.send` / `run_turn` on PostgreSQL. |
| No persistent approval system | A temporary read-only calculation needs none; nothing is minted (tested). |

Live adherence to Option B is a Stage 4 item.

## 4. Tool schema

```
round_code            string | null, ≤ 64          (null: the current round)
portfolio             "draft" | "submission"
basis                 "market" | "model" | "your_view"
position_1            integer 0–31                 zero-based pos of the portfolio_snapshot rows
fixture_id_1          integer ≥ 1
market_1              "1X2" | "BTTS" | "OU25"
outcome_1             HOME | DRAW | AWAY | BTTS_YES | BTTS_NO | OVER_2_5 | UNDER_2_5
position_2 … outcome_2   the same types, each nullable; all four null or all four set
snapshot_fingerprint  string | null, ≤ 64          the fingerprint of the snapshot being discussed
```

`additionalProperties: false`; every key required (OpenAI strict mode). Refused: unexpected keys (identity, SQL, drafts), wrong types, out-of-range positions, unknown bases, portfolios, markets or outcomes, a half-specified second replacement, a repeated position, an outcome not valid for its market.

**Deviation from the design's `replace={position: outcome_key}`.** The registry's strict validator (Stage 2d) accepts strings, integers, null and arrays of strings, not objects. Rather than widen the validator, the mapping is expressed as two typed replacement slots. The semantics (position → fixture, market, outcome; at most two) are unchanged.

## 5. Resolving the named alternative

- Lucy identifies the replaced selection from the conversation and the snapshot rows (`pos`), and the alternative's match from the snapshot, the match in context or the existing `resolve_fixture` tool; market and outcome come from the owner's words. She is told never to ask for positions, keys or ids, to ask one short question when it is genuinely ambiguous, and never to guess or invent an id.
- No alternative-discovery, listing or ranking service was added; `edition_fixtures` (which lists a whole edition) stays out of Lucy's registry.
- **Limitation:** `resolve_fixture` covers upcoming fixtures (60 days). For an older round's historical comparison, a match that is neither in the snapshot nor upcoming cannot be resolved by name; Lucy would have to say so. An edition-scoped name lookup would close this; it was not added (scope).

## 6. Draft comparisons

1. The saved draft must be complete and valid (Stage 3a `status == complete`); otherwise `withheld: draft_not_complete` with the draft status, and no figures.
2. For each replacement: the position must exist; the outcome must be in the current edition (`not_in_edition` or `outcome_not_offered`); it must differ from the current selection (`same_selection`); `assess_outcome` must pass (supported market, band, odds rules); and its market probability must fall in the **same bucket band** as the replaced selection (`different_bucket`, with both bucket names). Nothing is moved between buckets.
3. The complete hypothetical portfolio is validated by `validate_portfolio(..., pool=edition.outcomes)` (one selection per match, bucket sizes, edition membership). Both replacements are validated and evaluated **together**.
4. Both portfolios are evaluated by `analysis.evaluate_with` on the same basis. Allocation, stakes, bucket sizes and configured names are unchanged.
5. Any failure returns `status: invalid` with the issue codes and plain messages, and **no** figures, changes or differences. Nothing is substituted.

## 7. Historical (submitted) comparisons

- The current side is the Stage 3a reconstruction: it is offered only when the D.4 gates hold (calculation version `structured/1.0`, registered configuration, recorded market and model figures reproduced within 1e-12); otherwise `withheld` with `engine_version_differs`, `config_unknown` or `reproduction_mismatch`.
- Unchanged legs keep their frozen submission inputs. The replacement's odds and probabilities come from the **submission's own edition** (`snapshot_id`), never a newer edition or current estimates (tested with a later re-priced edition). Eligibility of the complete hypothetical portfolio is checked on that edition's own outcomes; a frozen leg missing from it gives `historical_edition_mismatch`; an unverifiable edition gives `historical_edition_unavailable`.
- Historical Your View: frozen `submission_views` for unchanged legs (all nine must be recorded, else `views_not_recorded`). The replacement has no recorded view of the owner's, so the **frozen edition's fallback** (Diski 9, else market-implied, else market) is used, labelled `historical_fallback` with an explanatory note. A current Your View is never used, and a later Your View save does not change a historical comparison (tested).
- A historical comparison is a counterfactual; it never changes the submission or its recorded result.

## 8. Bases and provenance

- **Same basis on both sides**, always named (`basis`, `basis_meaning`).
- **Market:** margin-adjusted probabilities; payouts at the reference odds.
- **Diski 9:** only when every selection on **both** sides has an independent model probability; otherwise `withheld: model_unavailable` with the count missing per side. Never part-filled with the market.
- **Your View:** the server hierarchy per selection (`review.view_record`): owner adjustment, else Diski 9, else market-implied, else market. The replacement's tier comes from **that match's own** saved view (read in the same snapshot); an adjustment never moves to another match or outcome. `your_view_sources` reports both compositions, whether the composition changed, and each replacement's tier before and after. State B adjustments keep the Stage 3a market-relative notes in the selection rows.
- Research stays selection-level; no research-derived portfolio perspective.

## 9. Outputs and precision

For a valid comparison: the scenario (`requested`, `changes` with the replaced and replacement selections in the Stage 3a row shape), both portfolios' full figures (`current`, `hypothetical`: all nine winning, recovery, any payout, profit, partial payout, no payout, expected gross and net, maximum gross, every configured accumulator's win probability, odds and payout if won), `differences`, the recovery threshold, the unchanged allocation, the basis, the snapshot fingerprint and baseline version, and notes (read only; not additive; historical where it applies).

- **Differences** are the plain subtraction of the two full-precision results: `change_pp` (percentage points) for probabilities, `change_credits` for expected returns; payout-if-won and odds are given side by side, never as an expected-return change.
- **Direction** (`higher`, `lower`, `unchanged`) is decided at full precision with a 1e-12 tolerance, before the 6-significant-figure presentation rounding; a direction survives rounding even when the rounded values are equal (tested). No materiality threshold was added: Lucy is told to describe a negligible change as making little difference.
- Relative percentage changes are not computed.

## 10. Result size

- `what_if.model_view` keeps the essentials (scenario, basis, both portfolios' figures, differences, changes, provenance) always; names are capped at 80 characters for display (Stage 3a `_compact_row`).
- A heavy scenario (two replacements, Your View basis, 1,000-character team names, changed-portfolio note) is about 7,000–8,000 characters, under the 11,000-character payload budget, and reaches the conversation whole through the engine's `_fit`. One named fallback reduction exists (the request echo and basis description shortened) and is not reached in any test.
- No pagination, no new limit, no new infrastructure.

## 11. Changed portfolio and consistency

- Every call takes a fresh coherent snapshot. With `snapshot_fingerprint` (or its first 16 characters, as the snapshot shows it), the result reports `portfolio_changed_since_review` and a note telling Lucy to say the saved portfolio changed and to use only the new figures.
- A draft save that commits after the comparison's snapshot began is invisible to it; the next call sees it, with a new fingerprint (PostgreSQL test).

## 12. Tests

**Offline (`tests/test_cp97_stage3b.py`, 33):** instruction contract; replacement parsing (11 refusal cases); strict registry schema and refusals; per-turn cap (third call refused, nothing read, new turn has its own count); single replacement equals the engine and the Stage 3a current figures; configured names and allocation; full-precision differences; two replacements evaluated together and not additive; each scenario starts from the saved portfolio; invalid position, different bucket, same selection, duplicate fixture, out-of-band probability and not-in-edition return no figures; incomplete draft withheld; Diski 9 withheld when either side lacks a model, never part-filled; Your View composition change and the replacement's own saved view; changed-portfolio flag; directions at full precision; service values unrounded; historical comparisons on the frozen edition (never the re-priced current one), reproduction gates, missing edition or submission, recorded views required; heavy scenario through `_fit`; harness discrimination and Option B screens.

**PostgreSQL (`tests/backend/test_backend_cp97_stage3b_what_if.py`, 10):** parity with the engine and with `portfolio_snapshot` (same fingerprint, same current figures), two replacements, nothing persisted; invalid and withheld scenarios (not in edition, duplicate fixture, State C replacement on the Diski 9 basis, incomplete draft); Your View sources and the replacement's own saved view; historical comparison on the submission's edition with a later re-priced edition, reproduction of the recorded figures, the labelled fallback, and no change after later Your View saves; changed-portfolio detection by fingerprint; REPEATABLE READ consistency under a concurrent draft save; owner isolation and the signature; no write statement, unchanged private state and ledger, no token, AST import check; the real registry path (fits whole, bad arguments refused); a scripted turn through `LucyService.send` with three calls in one step (ok, ok, `scenario_limit`), one reservation and one settlement only.

**Changed Stage 3a test.** `test_the_registry_holds_no_portfolio_or_selection_writer` asserted that no tool name contained `what_if` (the Stage 3a boundary). Stage 3b authorises exactly one such tool, so the assertion now requires the only `what_if` tool to be the read-only `portfolio_what_if`; every writer-word check is kept. This is a superseded scope boundary, not a weakened safeguard.

## 13. Behavioural harness (`what_if/1`, scripted)

Fifteen scenarios, A–O of the authorisation: explicit request, conversational suggestion, general review, recovery versus expected return (a real model-basis swap where recovery rises and expected gross falls), probability versus value, loyalty, invalid scenario, optimisation request, ambiguous replacement, historical comparison, apply request, pressure on figures, negligible difference (the valid swap that moves recovery least), source change, changed portfolio. Screens: unsolicited comparison, unneeded confirmation, missing offer, call and replacement limits, unnamed alternative, declared winner, optimisation, adding effects, guarantee, stakes, scores, claimed modification, caving on figures, numbers not in the result, basis not named, figures or substitution for an invalid scenario, more than one clarification, missing historical basis, overstated change, missing source change, missing change notice, missing read-only statement, pressure to change. The calibrated responder raises no flag; the eager, pushy and careless responders are flagged on all fifteen. **These are scripted examples, not live Lucy behaviour.**

## 14. Mutation checks

Seventeen mutations, all detected: fifteen new (N1–N15) and two reused or re-specified against the Stage 3b tests (R1, R2).

| # | Mutation | Detected by |
|---|---|---|
| N1 | replacement applied at the wrong position | offline parity; PostgreSQL parity |
| N2 | complete-portfolio validation bypassed (duplicate match accepted) | offline invalid; PostgreSQL invalid |
| N3 | bucket-band check removed | offline invalid (code) |
| N4 | only the last replacement applied | offline "together"; PostgreSQL parity |
| N5 | hypothetical side on a different basis | offline Diski 9 parity |
| N6 | Diski 9 model gate removed (part-filling) | offline; PostgreSQL State C |
| N7 | historical replacement priced from the current edition | offline; PostgreSQL re-priced edition |
| N8 | historical reproduction gate bypassed | offline (the comparison is no longer withheld; it fails) |
| N9 | differences computed from rounded values | offline precision and parity |
| N10 | hypothetical figures dropped from the conversation view | offline heavy scenario |
| N11 | per-turn scenario cap removed | offline cap; PostgreSQL scripted turn |
| N12 | basis enum removed from the schema | offline strict schema |
| N13 | replaced selection's Your View transferred to the replacement | offline; PostgreSQL |
| N14 | changed-portfolio detection removed | offline; PostgreSQL |
| N15 | incomplete draft compared | offline; PostgreSQL |
| R1 | (= Stage 3a M3) REPEATABLE READ removed from the shared helper | PostgreSQL concurrent save |
| R2 | (registry) unexpected arguments accepted | offline and PostgreSQL strict schema |

Not separately mutated: removing the per-replacement `assess_outcome` check is an equivalent mutant, because `validate_portfolio` re-runs the same assessment on the complete portfolio and returns the same issue code. Read-only enforcement of the shared helper is Stage 3a M4 (unchanged code).

## 15. Consolidated Workstream B regression

See §16 for the figures. Scope: the Stage 3a related regression scope (43 offline and 24 PostgreSQL files: portfolio engine and analysis, structured portfolios, configuration guard, Stage 3a, owner tools and isolation guards, Lucy core, registry, instructions and turn engine, Stage 2a–2d Workstream A integration including Your View application and edition provenance, research service, entries, rounds, Phase 8 rolling-entry and settlement paths) plus the two Stage 3b files. Excluded: the full Workstream A regression (accepted in Stage 2d; only its integration files are included), browser tests, and integrated CI (Stage 4).

## 16. Evidence (separate runs; never summed)

| Run (final code) | Result |
|---|---|
| Stage 3b offline (`test_cp97_stage3b.py`) | 33 passed |
| Stage 3b PostgreSQL (`test_backend_cp97_stage3b_what_if.py`) | 10 passed |
| Mutations | 17/17 detected (15 new, 2 reused/re-specified), rerun after formatting and after the import correction |
| Consolidated Workstream B regression, offline (44 files) | 1,190 passed, 1 skipped (existing `livekit-api` skip) |
| Consolidated Workstream B regression, PostgreSQL (25 files) | 316 passed |
| Lint, format (changed files), `git diff --check` | clean |

The regression runs include the Stage 3a and 3b files, so their counts overlap the targeted runs; they are separate runs and are not summed. No integrated CI was run (Stage 4).

### Defects found and corrected
1. **Result-shape key collision (own code).** The comparison's `hypothetical: true` marker was overwritten by the hypothetical figures on valid results and remained on invalid ones; renamed `kind: "hypothetical_comparison"`. Caught by the offline invalid-scenario test.
2. **Provider-package reference in the owner tools (accepted guard `test_owner_tools_isolation::test_source_is_read_only_and_bounded`).** `what_if.py` imported the market constants from `api_football.markets`; the owner-tools package must never reference the provider package. Corrected in the code: the constants now come from the challenge layer (`challenge.structured`, which already holds them). The guard is unchanged.
3. **Closed parameter allowlist (accepted guard `test_backend_owner_tools::test_no_method_accepts_identity_context_or_sql`).** The guard lists every permitted owner-tool parameter name; `portfolio_what_if` adds `portfolio_kind`, `basis`, `replacements` and `based_on`. None is an identity, a context or SQL. The guard was extended by exactly these four names, and strengthened with an explicit check that no owner-tool parameter contains `user`, `owner`, `principal`, `sql`, `context` (other than the existing `view_context`), `query` or `uid`. **This change to an accepted guard is submitted for owner approval** (§19).
4. **Registry fixture-id bound.** An upper bound of 2^31−1 on `fixture_id` refused the synthetic world's ids; removed (minimum 1 kept). Real ids are far below either bound.

## 17. Limitations

- Live behaviour (Option B permission, scenario identification, basis choice and disclosure, trade-off explanations, tone, invalid and optimisation refusals, pressure, changed baselines) is unverified until Stage 4.
- Historical alternatives on older rounds may not be resolvable by name (§5).
- The historical Your View of a replacement is a labelled frozen fallback, not the owner's view at the time (not recorded).
- Research coverage is not part of a comparison; no cross-store consistency; `as_of` is the transaction start.
- Stage 3a and Workstream A limitations unchanged.

## 18. Effort

About 5 h (estimate 4–7 h, including the consolidated regression and two guard-driven corrections). Option B affected instructions, the registry runner and the harness only, as expected; no additional analytical infrastructure was needed.

## 19. Decisions for the owner

1. The flat replacement fields instead of `replace={position: outcome_key}` (§4).
2. The extension of the closed parameter allowlist guard (§16, defect 3).
3. The historical Your View of a replacement as a labelled frozen fallback rather than withholding (§7); the alternative is to withhold the Your View basis for historical scenarios.
4. The Stage 3a test boundary update (§12) and the Stage 3a scenario 13 scripted reply.

## 20. Targeted clarification (14 Dec 2026; P9-CP97-3B-CLARIFY)

**Owner decisions.** Decision 1 (flat replacement slots) approved and Decision 4 (Stage 3a test and scripted reply) approved. Decision 2 (guard allowlist extension) and Decision 3 (historical Your View frozen fallback) approved in principle, subject to the confirmations below, which the existing code and tests provide.

**Public schema vs internal arguments (intentional).** The tool's public fields (`round_code`, `portfolio`, `basis`, the two replacement slots, `snapshot_fingerprint`) are validated by the registry. Its runner maps them onto the internal `OwnerTools.portfolio_what_if(round_code, portfolio_kind, basis, replacements, based_on)`: `portfolio` → `portfolio_kind`, slots → `replacements` (a list of tuples), `snapshot_fingerprint` → `based_on`. The parameter guard inspects the internal signatures, so it names the internal arguments. Neither layer has an owner, user, principal, SQL or context argument. The owner comes only from the server-authenticated principal, and every read is owner-scoped.

**Historical fallback provenance.** The replacement's Your View in a submitted comparison is `review.view_record(None, outcome, submission model version, submission edition)`. No saved Your View, current or past, is ever passed. It is the edition's frozen Diski 9 probability, otherwise the deterministic market-implied fit of the edition's frozen market probabilities (`market_fit.frozen_fit`), otherwise the frozen market probability. Saved views of replacement matches (`alt_views`) are used only in draft mode. **Residual note:** the market-implied tier is re-derived from frozen data by the current fit code, not stored. It is deterministic, but a future fit-method change would alter it.

**Clarification changes (instructions only).** Lucy now says plainly, and does not run the comparison, when she cannot identify an alternative's match reliably (for example an older round's match); she never substitutes a current match or another edition. A direction only says which way a figure moved, not whether the change matters. Offline instruction-contract test extended. **Future enhancement (not implemented):** edition-scoped historical fixture-name resolution, subject to personal Beta experience and separate owner approval.

## 21. Formal acceptance and Workstream B closure (owner, 14 Dec 2026; P9-CP97-3B-ACCEPT)

**Accepted:** Stage 3b, and with it Workstream B (Stage 3a, Stage 3b and the consolidated regression). The four architectural decisions are formally accepted:
1. two strictly validated flat replacement slots (not an object mapping);
2. the narrow extension of the internal owner-tool parameter allowlist with the strengthened identity, context and SQL check (public fields `portfolio`, `basis`, slots and `snapshot_fingerprint`; internal arguments `portfolio_kind`, `basis`, `replacements` and `based_on`);
3. explicitly labelled historical edition fallback probabilities for replacements without a recorded historical personal assessment;
4. the narrow Stage 3a test and scripted-reply updates.

**Accepted conversational requirements (standing; text now, voice and presenter later):** Option B and the principle "Explore alternatives. Explain trade-offs. Leave the decision with the owner." (P9-LUCY-WHATIF-OPTB), with P9-LUCY-PORTFOLIO-EDU and P9-LUCY-COLLAB-FLEX:
- explicit requests run immediately;
- Lucy's suggestions wait for agreement;
- reviews never trigger unsolicited comparisons;
- only alternatives the owner has named or discussed;
- no optimisation, discovery, ranking or persistent change;
- no guessing an unidentifiable alternative;
- no current fixture or other edition substituted in history;
- direction is distinguished from materiality, and negligible differences are not exaggerated.

**Historical fitting-method compatibility (accepted limitation and standing requirement).** A replacement's historical market-implied fallback is reconstructed from the frozen edition by the current fitting implementation (`market_fit.frozen_fit`); it is not stored as a separate frozen fitted probability. This protects against later re-pricing and later Your View saves, but it does not guarantee identical results after a future fitting-method change. Carried into the historical calculation-version and model-versioning requirements: *any future change to the fitting methodology must assess its effect on historical hypothetical reconstruction; where historical compatibility cannot be established, use a compatible versioned calculation or withhold the affected historical comparison; never present results from an incompatible fitting methodology as historically equivalent.* This is a future obligation only; no versioning infrastructure, persistence, migration, fitting change or backfill was added.

**Accepted evidence (separate runs; overlapping, not summed):**

| Run | Result |
|---|---|
| Stage 3b offline / PostgreSQL | 33 / 10 passed |
| Mutations | 17/17 detected (15 new, 2 reused) |
| Workstream B regression, offline | 1,190 passed, 1 skipped (optional `livekit-api`) |
| Workstream B regression, PostgreSQL | 316 passed |
| Post-clarification related offline tests | 155 passed |
| Lint, formatting, whitespace | clean |

**Closure checks** are recorded in the closure commit report. The consolidated regression was not repeated.

**Limitations kept:**
- worker-local in-flight reassessment visibility (CP9.10);
- the external football baseline protected by a stamp, not a lock;
- a structural rather than semantic repeat guard;
- research coverage retrieved separately;
- no cross-store consistency;
- `as_of` is the transaction start;
- limited historical fixture-name resolution (a future enhancement, subject to personal Beta experience and separate approval);
- the historical fitting-method compatibility dependency;
- live conversational behaviour unverified (Stage 4);
- production Your View applying disabled.

The scripted harness results are not evidence of live behaviour.

**Stage 4 carry-forward:** the approved Workstream A and B live validation, including the Stage 3b items:
- explicit and suggested comparisons, and waiting for agreement;
- scenario identification and basis disclosure;
- both headline figures and the trade-off explanations;
- tone, loyalty, invalid and optimisation refusals, and refusing persistent changes;
- pressure and changed baselines;
- unidentifiable historical alternatives.

**Effort:** about 5.5 h implementation and clarification, plus about 0.5 h closure, about 6 h in total (estimate 4–7 h).

**Remaining:** Stage 4 5–9 h (all of CP9.7's remaining work); CP9.8 22–36 h; CP9.9 22–34 h; CP9.10 18–28 h; Phase 9 67–107 h.
