# CP9.7 closure record: Lucy and Your View, portfolio review and the current assessment

**Status: formally accepted and closed by the owner on 15 December 2026** (register P9-CP97-CLOSED).

This record is the single entry point for CP9.7. It records the final accepted architecture and scope, the acceptance evidence, the commits and CI runs, the financial position, and every limitation and future requirement carried forward. Superseded intermediate designs remain in the stage records for history; they are not the accepted design.

## 1. References

| Item | Reference |
|---|---|
| Branch | `feature/phase-9-lucy` (not merged to `main`; nothing deployed) |
| Final accepted application implementation | `eb82ac9` (current assessment with the stored-market, terminology and owner-card corrections) |
| Owner functional acceptance, subject to CI | `dd6639f` (record §10; P9-CP97-CA-ACC) |
| Test-only CI corrections | `aadd76d` (CI 243 findings), `a35088b` (CI 244 finding) |
| Integrated CI (acceptance) | **CI 245**, run `49543970672`, commit `a35088b`: 6,401 passed, 0 failed, 0 errors, 4 skipped; 6,405 collected; 1 h 04 min |
| CI results documentation | `ca43f45` |
| Formal closure | the commit that adds this record (identified in §9 after it is pushed) |
| Detailed records | [`cp97_current_assessment_record.md`](cp97_current_assessment_record.md) (§1–§14), [`cp97_stage4a_readiness.md`](cp97_stage4a_readiness.md) (§1–§32), the stage records in this folder, and the register [`../../product/phase9_decisions.md`](../../product/phase9_decisions.md) (rows P9-CP97-*) |

Application code at `a35088b` and `ca43f45` is identical to `eb82ac9`. The only changes after it are three test corrections and one line in the CI change-scope tool (§4).

## 2. Accepted scope (final architecture)

### 2.1 Workstream A: Lucy and Your View

- **Integration with Your View** through a deterministic preview and an explicit owner Apply; replacement, never accumulation; provenance, source compatibility, stale-tab protection, idempotency (receipt replay), atomic persistence of Your View with its application record, and Match Lab consistency (Stages 2c, 2c+, 2d; P9-CP97-2C-ACCEPT, P9-CP97-2CPLUS-ACCEPT, P9-CP97-2D-ACCEPT).
- **State A, B and C distinctions** with the D-4 State B rule (Stage 2b, P9-CP97-2B-ACCEPT), market-relative interpretation, and edition parameter provenance (K-7). All analytical restrictions preserved; State C stays qualitative.
- **Your View states:** active, absent, preserved, incompatible and unavailable, with version checks, refresh behaviour and historical provenance.
- **Independent owner-sourced Your View (C1):** the owner can request an adjustment Lucy disagrees with. The card is headed "Your requested changes" and states the values are the owner's; it saves through the existing Match Lab path and writes no Lucy application record.
- Production Your View applying remains **disabled**; the evaluation launcher option is evaluation-only.

### 2.2 Workstream B: read-only portfolio review

- Read-only review of saved drafts and submitted portfolios on the existing analytical pathways, with authoritative existing calculations, historical edition reconstruction (K-10), explicit probability perspectives, research coverage and educational commentary (Stage 3a, P9-CP97-3A-ACCEPT).
- Bounded hypothetical comparisons: two strictly validated replacement slots (Stage 3b, P9-CP97-3B-ACCEPT).
- Lucy cannot modify selections, allocations, betslips, submissions or portfolios. No optimisation, exhaustive search, unvalidated risk metric, automatic research or additional portfolio probability basis.
- Communication principles: *Analyse comprehensively. Communicate simply. Educate naturally. Encourage thoughtfully. Respect the user's decisions. Explore alternatives. Explain trade-offs. Leave the decision with the owner.*

### 2.3 Collaborative reasoning

- Evidence-led, not evidence-restricted; independent, not stubborn; accommodating, not submissive (Stage 2a, P9-LUCY-COLLAB-FLEX).
- Subjective football judgements need no empirical quantification of their exact size; Lucy's original judgement carries no automatic extra weight.
- The 0.05-goal increment is precision, not a maximum adjustment or maximum movement per reassessment. Measured, not timid; confidence and impact are different.
- Safeguards against sycophancy, repeated concessions, double counting and cumulative drift.
- *Lucy is capable of changing her mind, not obliged to change it.*

### 2.4 Current-assessment architecture (Option B, P9-CP97-CA)

- **One current Lucy assessment:** the anchor (original sealed research or a historical approved revision) plus the unconditional values of the latest accepted reassessment on the active thread.
- Acceptance never moves the anchor or resets cumulative safeguards (no drift). Conditional adjustments never become current.
- Original sealed research and historical approved revisions are immutable and available; approved revision 1 (Newcastle) keeps its provenance. Conversation reassessments no longer create revisions; legacy pending ones are decline-only.
- **Single acceptance card** (P9-CP97-SC, as refined by CA): every change with the previous accepted value, the owner's suggested value and Lucy's reassessed value; bound to its scope digest and re-checked by the server. Accept updates Lucy's assessment only; Not now writes nothing; stale or superseded cards are refused; no card when nothing would change.
- When newer research or a revision replaces the anchor, earlier acceptances stay in history and this is disclosed; using the original over an accepted assessment needs an acknowledgement.
- No new table or migration (acceptance reuses agreement records).

### 2.5 Four-perspective Match Reference and market consistency

- Order everywhere: **Diski 9 model → Lucy's assessment → Your View → Market** (Market-implied for estimated goals). Desktop four-column table; phone two-by-two grid.
- Estimated goals and probabilities consistent across Match Reference, Research, conversation tools, scenarios and Your View proposals.
- **Stored market inside and outside the Weekly Challenge** (`eb82ac9`): `research_findings.stored_market` reuses the Match Reference calculation, with observation time, provider update time, age and freshness disclosure. Margin-removed market probabilities, fitted market-implied goals, frozen Weekly Challenge prices and owner-quoted prices stay distinct and are never silently substituted. State A/B numeric only; no new tool, engine, refresh, API-Football call or paid research.
- Goals terminology ("goals, not xG") is conversational guidance.

### 2.6 Persistence, recovery, finance and isolation

- Conversation persistence and recovery beyond the working window, with every exchange saved and matched by lookup id (S6, S6-R, S6C).
- Financial safeguards: reserve before dispatch, settle once at ×1.25, per-session cap US$3, no automatic paid retries; turn reservation US$0.19 at a 64,000-token input allowance.
- Owner isolation, with seven explicit owner filters tested under the superuser and restricted runtime roles (P9-CP97-CA-SEC).

## 3. Acceptance evidence

- **Offline and disposable-cluster validation** across all stages; for the current assessment: 2,822 offline and 764 PostgreSQL tests passed in targeted lists, 31 of 31 deliberate breakages caught, browser tests at three widths, lint clean (record §5, §7).
- **Live evidence** across the CP9.7 sessions (S1–S6C, readiness §25–§30) and two final current-assessment rehearsals:
  - **R1** (fd706e9): 7 messages, US$0.261893, all saved; constructive disagreement and double-counting recognition; owner-sourced Your View applied (version 2 → 3, no Lucy application record); a market inconsistency found and corrected in `eb82ac9`.
  - **R2** (eb82ac9): 4 messages, US$0.172054, all saved; stored-market objective met live; goals terminology; reasoned maintenance of Lucy's position; research, revision 1, Your View version 3 and the portfolio unchanged (`8a92860`).
- **Integrated CI 245** (§1).

## 4. Integrated CI history

| Run | Commit | Result | Outcome |
|---|---|---|---|
| CI 243 (`49515210600`) | `dd6639f` | 6,398 passed, 3 failed, 4 skipped | Grant test assumed owner `postgres` (fixed in `aadd76d`); `s6_checks/` missing from CI change scope (fixed in `aadd76d`); browser picker timeout (no change; likely intermittent) |
| CI 244 (`49529736363`) | `aadd76d` | 6,399 passed, 1 failed, 5 skipped | Historical Phase 6C.6 date dependence in `tests/test_ingest_split.py` (fixed in `a35088b`) |
| **CI 245** (`49543970672`) | `a35088b` | **6,401 passed, 0 failed, 0 errors, 4 skipped** | All four earlier failures passed |

CI 245 skips (environment-dependent): saved research rows not available in CI; `livekit-api` not installed (two tests, CP9.8 voice); the owner's evaluation football copy exists only on the owner's Mac. Warnings were GitHub Actions and Node.js platform deprecation notices only.

## 5. Financial position (reconciled at R2; no paid activity since)

| Measure | Value |
|---|---|
| Final rehearsals | R1 US$0.261893 + R2 US$0.172054 = US$0.433947 |
| Month to date | US$12.798576 (review point US$16; ceiling US$20; OpenAI limit US$25) |
| Evaluation programme | US$2.914556 of US$5.5675 |
| Daily lookups at R2 | 23 of 40 |

No paid call, live session, rehearsal, football refresh or API-Football request was made after R2. All later work was test, CI and documentation; the CI suite uses mocked providers only. The ledger itself was last read at the R2 reconciliation on the owner's Mac; it has not been re-read since.

## 6. Accepted limitations (carried forward)

1. **Acceptance pathway not exercised live.** The single-card reassessment acceptance was validated offline (unit, service, PostgreSQL end-to-end, browser, mutation testing) but not exercised in either final rehearsal, because Lucy did not reassess. This is an accepted live-coverage limitation, **not a live test pass**. Observe it in the Phase 9 integrated rehearsal **without forcing Lucy to agree**.
2. **Terminology is guidance, not a hard output filter**; some tool texts (for example `draft_challenge`) still say "xG changes".
3. **Capacity:** room before the fourth call 4,182 against the 4,000 minimum; busiest tested turn 63,966 of the 64,000-token reservation (34 spare). **Both must be considered before extending Lucy's instructions, tools or context in CP9.8 and CP9.9.**
4. **Database access:** the evaluation application connects as a superuser with RLS-bypass privileges and table ownership; row-level security does not apply to it. The seven owner filters are not a substitute for RLS.
5. **Intermittent browser timeout** (`test_cp96s1_context`, CI 243): not recurred in CI 244 or CI 245; root cause not established.
6. **Previously accepted limitations stand** (readiness §15, record §4, §7.5, §10.2): worker-local in-flight reassessment visibility; external baseline-stamp protection rather than transactional locking; structural, not semantic, repeat protection; research coverage read separately; no cross-store transactional consistency; snapshot `as_of` is the transaction start; limited historical fixture-name resolution; the historical fitting-method compatibility obligation; production Your View applying disabled; turn capacity depends on the live tokeniser; the offline demonstration's "Your View isn't available here"; the S6C testing exception (six messages against five authorised).
7. **CP9.7 acceptance is not Beta readiness.**

## 7. Mandatory future requirements and deferred work

- **CP9.10 (mandatory before any other user receives access):** least-privilege database connections and effective row-level security (P9-CP910-LEAST-PRIV); the other CP9.10 assurance items (role, RLS, month boundary, late usage, provider hard limit, voice costs, retention); the orphaned-worker incident; the Phase 9 integrated rehearsal, including observation of the acceptance pathway.
- **CP9.8 and CP9.9:** respect the capacity limits above; voice access to research and portfolio discussion (CP9.8) and their presentation (CP9.9), per P9-CP97-PORTFOLIO-REVIEW.
- **Deferred enhancements, not authorised:** P9-UX-WITHDRAW-POINT (withdraw an unanswered collaborative point; likely needs a migration), any Stage 4C backlog items not implemented (readiness §21–§23), and the items in [`../../product/future_enhancements.md`](../../product/future_enhancements.md).
- Unchanged: paused Phase 6 hosting work and its activation gates, the Beta strategy, Jenkins as a separate future public assistant, and the approved voice architecture (LiveKit, OpenAI, Deepgram, Cartesia) with its privacy, budget and design decisions.

## 8. Boundaries after closure

Not authorised: CP9.8 implementation, further paid calls or live rehearsals, additional integrated CI, application, dependency or migration changes, football data refreshes or API-Football calls, deployment, merging into `main`, and unrelated enhancements. CP9.8 is the next checkpoint and awaits explicit owner authorisation.

## 9. Closure commit

Recorded after push in the register row P9-CP97-CLOSED.
