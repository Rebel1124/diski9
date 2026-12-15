# CP9.7: current assessment (Option B) — implementation record

Owner authorisation: Option B with D-1 to D-6 as refined (15 Dec 2026). Design:
[`cp97_current_assessment_investigation.md`](cp97_current_assessment_investigation.md)
and [`cp97_current_assessment_addendum.md`](cp97_current_assessment_addendum.md).

Status: **implemented and tested offline and on the disposable PostgreSQL cluster.**
It is not owner-accepted, has had no live session, and has not run in integrated CI.
No migration, dependency change, paid provider call or deployment was made.

## 1. What changed, by stage

### Stage 1: foundation

**Owner filters (seven, defence in depth over RLS).** Each one is tested in two modes:
the superuser (RLS bypassed) and the restricted runtime roles.

| # | Read | Where |
|---|---|---|
| 1 | Run load by id | `PostgresResearchRepository._load` |
| 2 | Runs for a fixture | `runs_for_fixture` |
| 3 | Researched fixtures | `researched_fixtures` |
| 4 | Fact-check reservation uniqueness | `reserve_lookup` |
| 5 | Fact-check settlement lookup | `settle_lookup` |
| 6 | Judgement thread load | `PostgresJudgementRepository._load` |
| 7 | Your View source run lock | `your_view_approvals.lock_run(..., user_id)` |

RLS policies are unchanged.

**Resolver (`lucy/current.py`).** Lucy's assessment is derived; nothing new is stored.

- It is the anchor (the original sealed research, or an approved revision) plus the
  **unconditional** values of the latest agreement snapshot on the active discussion
  that has not been withdrawn.
- The existing agreement round is read as *acceptance*.
- The scope of an acceptance is every slot that differs from the accepted values.
- Acceptance never moves the anchor. Bands, limits and per-event totals stay measured
  against the anchor, so there is no drift.

**Conversation revisions retired.**

- `_offer_revision` has been removed.
- A pending revision Lucy proposed from conversation before this change can only be
  declined. Approving it is refused server-side (`RevisionSuperseded`, card outcome
  "superseded").
- Historical approved revisions (the Newcastle revision, fixture 1557519, +0.05) stay
  anchors with their provenance unchanged.

### Stage 2: one acceptance card

- **One card.** "Accept Lucy's reassessment?" is offered for evidence-based and
  subjective reassessments alike, and only when accepting would change her accepted
  value.
- **No card** when:
  - nothing would change, including a return to the accepted value;
  - only a conditional scenario changed;
  - the discussion is not active.
- **Full disclosure.** The owner's latest point comes first ("Before … · You suggested
  … · Lucy now …"). Every earlier change not yet accepted is listed as "Also included,
  not yet accepted: …".
- **Button wording.** "Accept reassessment", "Accept both changes" or "Accept all N
  changes".
- **Binding.**
  - The token carries the scope and its digest (`confirm.mint(act="agree", bind=…)`).
  - The card shows "stale" when the scope moves.
  - **The server refuses** an acceptance whose bound digest differs from what
    accepting would change now (`JudgementDesk.agree_bound`).
- **Rebuilt from stored records.** The figures come from the token's bound scope and
  the stored discussion. The S6C in-memory `assessment_numbers` has been removed.
- **Conditions** are shown as "These stay conditional and are not part of her current
  assessment". A conditional agreement never becomes part of the current assessment.
- **Research panel.** It offers the same acceptance. Legacy assistant revisions show
  only "Decline".

### Stage 3: consistency, the Match Reference, price and C1

**Views.**

- "Lucy's assessment" (current) is the default.
- "Original research" and "Latest reassessment (not yet accepted)" are explicit,
  labelled choices. They are never selected implicitly (K-2).
- The findings panel lists accepted reassessments against the original value.

**Four-perspective Match Reference.**

- The four perspectives are:
  - the Diski 9 model (or the market-implied fit);
  - Lucy's selected view;
  - **Your View**;
  - the market.
- Your View is read fresh on every draw, using the Match Lab's own arithmetic
  (`lab.user_estimates`, `lab.adjusted_probabilities`). There is no new engine.
- Your View states:

  | State | What the column shows |
  |---|---|
  | active | the owner's figures |
  | none | equals the starting point |
  | preserved | "saved against an earlier starting point" |
  | incompatible | "no longer applies" |
  | unavailable | "Your View isn't available here" |

  It also shows a "matches Lucy" or "matches the model" tag, and the saved time.
- On phones the probabilities are shown two by two. The desktop table is unchanged
  apart from the added column.
- The reference refreshes after an accepted reassessment, after an Apply, and on
  return from the Match Lab.

**Consistency across surfaces.**

- The conversation tool's `estimated_goals` and `probabilities_1x2` are the current
  assessment. `lucy_assessment` names the basis and lists accepted changes.
  `original_research` and `latest_reassessment_not_accepted` are separate blocks.
- The owner's scenario starts from the current assessment. It lapses when the accepted
  assessment changes.

**Your View sources.**

- `research` means the current assessment. When reassessments have been accepted, it
  is recorded as a `judgement` source bound to the accepted snapshot. There is no
  migration.
- `discussed` means the unaccepted reassessment, used only on explicit request.

**D-6: Lucy's price perspective.**

- `selection_value(lucy_perspective=true)` returns her current-assessment probability,
  fair odds and estimated EV, both at the reference price and at a quoted price.
- The basis is always named.
- It never uses an unaccepted or conditional reassessment, and it is never a portfolio
  basis.

**C1: owner-sourced Your View.** The `propose_your_view` source `owner` works like this:

- The owner's own stated values, compact form `"squad home -0.30; fitness away 0.10"`,
  apply only to the named slots.
- The card is labelled "Your own value — not Lucy's assessment".
- The same grid, limit and range checks apply.
- Apply goes through the Your View save path: optimistic version, and the shared
  proposal consumed in the same transaction.
- A second Apply reports "already applied".
- **No row in Lucy's applications table** (`apply(record_application=False)`).
- Lucy-sourced proposals still record their application.

**Instructions.**

- Added one compact rule: her assessment is the research plus the reassessments the
  owner accepted; an unaccepted or conditional reassessment is not her assessment;
  accepting never changes Your View.
- Tool descriptions name the sources.

## 2. Tests and validation (offline and disposable cluster)

New test files:

- `tests/test_cp97_current_assessment.py`: resolver, scope, no drift, conditional,
  scenario and price.
- `tests/test_cp97_four_perspectives.py`: column states, two-by-two layout, fresh read,
  and the browser at 390, 768 and 1280 px.
- `tests/backend/test_backend_cp97_owner_filters.py`: the seven filters in two roles.
- `tests/backend/test_backend_cp97_c1_owner_view.py`: C1 on PostgreSQL.

Rewritten for the single acceptance card:

- `tests/test_cp97_s6c_card.py`, `tests/backend/test_backend_cp97_s6c_card.py` (both
  pathways, the historical-revision provenance and decline-only legacy revisions);
- `test_cp96s3*`, `test_cp96f_*`, `test_cp96e_research.py`, `test_cp96_enh_lucy.py`.

**Deliberate breakages: 19 of 19 caught.**

- The seven owner filters, each removed in turn.
- The server-side scope digest check removed.
- Conditional values allowed to become current.
- A withdrawn agreement still counted.
- A card offered when nothing would change.
- A legacy conversation revision made approvable.
- The `research` source ignoring accepted reassessments.
- An unaccepted reassessment selected implicitly.
- An owner-sourced Apply writing an application row.
- Owner values not restricted to the named slots.
- The price perspective using the unaccepted reassessment.
- The scenario starting from the original research.
- The Your View column ignoring the saved view.

**Regression:**

- offline list (98 files): 2,797 passed, 2 skipped;
- disposable PostgreSQL list (62 files): 760 passed, 30 skipped.

Ruff check and format are clean.

**Turn capacity** before the fourth model call: **4,182** (minimum 4,000; it was
4,461 before these changes).

## 3. Security finding (recorded for CP9.10)

> The evaluation application currently connects as a superuser with RLS bypass
> privileges and table ownership.

On the owner's Mac evaluation database (`diski9_phase9`), the application role
`diski9` is:

- a superuser;
- `BYPASSRLS`;
- the owner of `match_research.runs`;
- not a member of the runtime roles.

Row-level security therefore does not apply to the evaluation application. The seven
explicit owner filters above make each owner-scoped read independent of RLS.

**Least-privilege connections and effective RLS remain mandatory before any
additional users are given access.** This is CP9.10 requirement P9-CP910-LEAST-PRIV,
and it extends P9-CP910-RLS-REVIEW.

The owner's read-only check (`s6_checks/ca_role_check.sh`, run in its standalone form)
also found:

- 0 agreement rounds;
- one approved revision (fixture 1557519, seq 1, assistant);
- 0 pending revisions.

So no historical record changes meaning under Option B.

## 4. Limitations

- When new research or a revision becomes the anchor, the earlier discussion (and any
  acceptance on it) is anchored to superseded research. It stays in history, but no
  "earlier accepted reassessments are in history" note is shown yet.
- A Your View proposal from the explicit "original" source does not ask for an
  acknowledgement that accepted reassessments exist. The card label says "original
  research".
- In the offline demonstration (no competition database) the Your View column reads
  "Your View isn't available here".
- Collaborative acceptance and C1 are **offline-validated, not live-validated**.
