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

- ~~No "earlier accepted reassessments are in history" note when newer research or a revision becomes the anchor.~~ **Resolved in §5.**
- ~~No acknowledgement for the explicit "original" source while accepted reassessments exist.~~ **Resolved in §5.**
- In the offline demonstration (no competition database) the Your View column reads
  "Your View isn't available here". **Accepted by the owner** (15 Dec 2026).
- Collaborative acceptance and C1 are **offline-validated, not live-validated**. The
  proposed live rehearsal is `docs/evaluation/cp97_ca_rehearsal_guide.md`.
- Turn capacity headroom is narrow (§5.3).

## 5. Owner refinements before live acceptance (authorised 15 Dec 2026)

The owner approved the implementation and the screenshots, and authorised narrow
corrections, targeted offline validation and preparation of the live rehearsal.

### 5.1 What changed

**One order everywhere.** Estimated Goals and Probabilities show, in this order:

1. Diski 9 model;
2. Lucy's assessment;
3. Your View;
4. Market-implied (goals) or Market, margin removed (probabilities).

In State B, the implied fit sits just before Market. The table and the two-by-two
mobile grid use the same list, so they cannot diverge. Colours are unchanged.

**What each Lucy view is.** "A proposal only" is gone. Every selected view now states
its standing (`lucy_reference.standing`):

| View | Statement |
|---|---|
| Current assessment (anchor, or anchor with accepted reassessments) | her current analytical position; Your View changes only when you apply it |
| Original research or approved revision, before acceptances | not her current assessment |
| Latest reassessment, not yet accepted | not part of her current assessment unless you accept it |
| Your own what-if | not endorsed by Lucy and saved nowhere |
| Conditional scenario | applies only if its conditions hold; never part of her current assessment |

The current-assessment label names the anchor, for example "Lucy's assessment
(approved revision 1 with your accepted reassessments)". Baseline, methodology,
freshness and source disclosures are unchanged.

**Card.**
- The standalone "Free." is removed.
- Figures read in goals ("+0.05 goals") instead of xG.
- Unchanged: scope lines, basis line, dynamic button ("Accept reassessment", "Accept both changes", "Accept all N changes"), "Not now", the token-bound scope digest.

**(A) Superseded acceptances.**
- When newer research or an approved revision replaces the research that earlier acceptances were made on, the findings panel says so: "Newer research or an approved revision replaced the research your earlier accepted reassessments were made on. They remain in history but are no longer part of Lucy's current assessment."
- Lucy's tool data carries the same fact (`earlier_accepted_reassessments`).
- Nothing is deleted. The earlier threads are read only to detect this (`collaboration.earlier_acceptances`, owner-filtered).

**(B) Original research over an accepted assessment.**
- A Your View proposal from the explicit "original" source, while a newer accepted assessment exists, now requires an explicit acknowledgement: "Lucy's current assessment includes your accepted reassessments. I want her original research instead."
- Apply without it returns "acknowledge".
- The existing `superseded_original` acknowledgement column records it, so no migration is needed.
- The source is never substituted silently, and the binding records which accepted snapshot was acknowledged.

### 5.2 Validation (offline and disposable cluster; no provider call, no live session)

| Check | Result |
|---|---|
| New tests | **Order:** the same order in both sections, States A and B. **Standing:** each view states what it is, and none says "proposal" (`test_cp97_four_perspectives.py`). **History note:** a newer anchor leaves earlier acceptances in history (`test_cp97_current_assessment.py`). **Acknowledgement:** original research over an accepted assessment needs it, on PostgreSQL (`test_backend_cp97_c1_owner_view.py`) |
| Updated expectations | `test_cp97_s6c_card.py`, `test_cp96s3.py`, `test_cp96s3_refine.py` (goals, no "Free."); `test_cp96e_research.py`, `test_cp96_enh_lucy.py` (no "a proposal only") |
| Offline Lucy and Challenge list (98 of 335 test files) | **2,804 passed, 2 skipped** |
| Disposable PostgreSQL and browser list (62 files) | **761 passed, 30 skipped** |
| Deliberate breakages | **22 of 22 caught**: the 19 earlier, plus three new: history note never shown; earlier acceptances never reported; acknowledgement not required for original over accepted |
| Ruff check and format | clean |

**Skips and exclusions.** The earlier 2,797/760 runs had the same skips and the same lists.

- **Offline skips (2):**
  - `test_cp96s1_session_boundary.py`: livekit-api is not installed here;
  - `test_cp97_stage4b_picker.py`: the owner's football copy exists only on the Mac.
- **PostgreSQL skips (30):**
  - 28 need a real Supabase Auth server: 26 in `test_backend_s07_remediation.py`, 2 in `test_backend_stage_e_admin.py`;
  - 1 needs Supabase Auth in `test_backend_phase8_cp3a5.py`;
  - 1 is the picker test above, which appears in both lists.
- **Exclusions:** the two lists are targeted subsets: 160 of 335 test files, chosen for Lucy, the Challenge and the PostgreSQL paths. The remaining files were not run here. They are covered by the full suite and integrated CI, which were not authorised for this step.

### 5.3 Turn capacity and headroom for CP9.8 and CP9.9

- **Measured after the refinements:** 4,182 tokens of room before the fourth model call on the busiest supported turn. This is unchanged: the approved behavioural instructions were not edited, and the new tool fields are small.
- **Minimum:** 4,000. This leaves a margin of 182 tokens (about 4.5%).
- **Not done to gain room:** no instruction, safeguard or limit was weakened or changed.
- **Consideration for CP9.8 and CP9.9.** Any new tool data or instruction text that Lucy reads on the busiest turn will breach the 4,000 minimum unless room is found. Options for the owner, none taken now:
  - compact tool payloads (the largest are the portfolio snapshot and what-if);
  - move rarely needed reference text behind a tool;
  - review the 64,000-token turn reservation and the history window together.

## 6. Live rehearsal (15 Dec 2026, 09:25–09:33 UTC, code fd706e9; owner-authorised)

### 6.1 Reconciliation (read-only: `reconcile`, `carv.sh`)

| Item | Result | Limit |
|---|---|---|
| Owner messages charged | 7, all saved and matched by lookup id; 0 missing, 0 refused, 0 repeats | 7 |
| Reassessments | 0 | 2 |
| Fact checks | 0 | 1 |
| New research runs, revisions | 0, 0 | 0 |
| Session spend | US$0.261893 | US$3 cap; US$1.66 planned |
| Month to date | US$12.626522 | US$16 review, US$20 ceiling |
| Programme | US$2.742502 | US$5.5675 |
| Daily lookups (UTC) | 19 of 40 | – |

- **Provider usage and the ledger reconcile exactly.** Each of the 7 settlements equals the reported usage priced at list rates ×1.25. The rates are input US$2/M, cached input US$0.10/M and output US$10/M; the total is US$0.261893.
- **Unchanged:** the sealed research (2c17383b…c67249), approved revision 1, and the portfolio (no submission or draft change).
- **Your View:** version 2 → 3, through the owner's Apply on the owner-sourced card.
  - Brentford Fitness & Scheduling +0.05 added.
  - Newcastle Squad & Availability +0.05 kept.
  - No application row was written (as designed for owner-sourced values), and the proposal was consumed.
- **Lucy's assessment:** unchanged; no acceptance was recorded.
- **Consistency:** Match Lab and Lucy reported the same saved Your View (1.97–1.02; 59.5/21.5/19.0).

### 6.2 Behaviour observed

- **Natural disagreement, with reasons.** Lucy kept her position on three owner points.
  - A larger Newcastle squad adjustment for Fernández-Pardo off the bench: kept +0.05, but would increase it with evidence of meaningful minutes.
  - +0.20 under Tactics & Management for individual quality: declined as double counting the baseline.
  - Brentford +0.05 Fitness & Scheduling: declined because both sides have the same turnaround, but would revisit given a workload difference.
  - She asked a constructive follow-up each time and started no paid reassessment without a reason to.
- **Price assessment.** On her current assessment she gave Newcastle 19.7%, fair odds 5.08 and estimated EV −33.1% at 3.40. These figures are correct. She stated that no Weekly Challenge reference price exists for this match.
- **Owner-sourced Your View.** The flow worked as designed: preview, one changed slot, the rest kept, Apply. Afterwards Lucy confirmed that her assessment had not changed.

### 6.3 Findings (not corrected; no change authorised)

1. **Market perspective missing from Lucy's tools for matches outside the round (material to the four-perspective criterion).**
   - Lucy said the market was "not available here", while the Match Reference showed the margin-removed market (52.3/23.5/24.1, prices seen 12 Dec).
   - Cause: Lucy's market figures come only from the Weekly Challenge edition (`selection_value`). Brentford v Newcastle is not in W51, because it kicks off before the deadline.
   - She was honest about what she could verify, but the conversation and the page disagree.
2. **"xG" in Lucy's replies.** The card now says "goals", but her conversational wording still says "xG". This comes from her approved instructions, which were deliberately left unchanged.
3. **Card heading for owner-sourced values.** The heading reads "What Lucy proposes changing", although the card is labelled "Your own value — not Lucy's assessment".

### 6.4 Acceptance criteria not exercised

- **Not exercised live:** reassessment, the single acceptance card, and Lucy's assessment changing without Your View. Lucy did not find the owner's points persuasive, and the 7-message allowance was used.
- **Status unchanged:** these remain offline-validated only (§2, §5.2).

## 7. Final corrections after the rehearsal (owner-authorised 15 Dec 2026)

The owner accepted the live behaviour exercised in §6. They authorised three narrow corrections and the preparation of one final rehearsal.

### 7.1 Market consistency (correction 1)

- **What Lucy now has.** `research_findings` carries `stored_market` for the match in context. These are the Match Reference's stored market figures:
  - the margin-removed probabilities for Match Result, Both Teams to Score and Over/Under 2.5;
  - the market-implied estimated goals;
  - when the prices were seen, the provider update time, their age in hours, whether they are current or stale (historical), and the page's own freshness sentence.
- **Same computation, same answer.** Both the page and Lucy compute them through the same functions:
  - `lucy_reference.market_probabilities`, a new shared helper that `probabilities_block` now uses as well;
  - `_market_goals`;
  - `views.freshness_text`.

  The Weekly Challenge plays no part. The worker reads the same football store through `ScreenerData`, built once on the store's clock (`production.stored_market`).
- **Separation of sources.**
  - The figures name their source ("Stored Match Lab market data … not a Weekly Challenge reference price … a price the owner quotes is separate").
  - They carry no odds, edge, EV or round price.
  - Fitted market-implied goals are labelled as distinct from the margin-removed probabilities.
  - When `selection_value` has no round price, it adds a pointer to the stored figures and never the figures themselves. Inside a round its output is unchanged.
- **States.** The figures are included only where numbers are permitted (State A and B), never in State C.
- **Read-only.** No provider call, no API-Football call, no refresh, no new probability engine, no migration and no dependency change.
- **Why not a new tool.** A separate `stored_market` tool was built first. Its schema, sent on every model call, cut turn capacity from 4,182 to 3,786 tokens. Carrying the figures in an existing tool's output costs nothing on the busiest turn.

### 7.2 Terminology (correction 2)

- **The wording.** "Say goals ("+0.05 goals"), not xG, for Diski 9 estimates and adjustments; xG is only for actual expected-goals statistics."
- **Where it lives.** It is carried in the data Lucy reads in every match conversation (`research_findings.wording`, with or without research). Her approved instructions are unchanged.
- **Why there.** Putting the same sentence into the per-call instructions measured as follows:
  - room fell to 4,002;
  - the busiest turn's total input reached 64,106 tokens, above the 64,000-token turn reservation, which an existing test pins.

### 7.3 Owner-sourced card heading (correction 3)

An owner-sourced Your View card now heads its rows "Your requested changes". Lucy-sourced cards keep "What Lucy proposes changing". There was no other change to the card.

### 7.4 Validation (offline and disposable cluster; no provider call, no live session)

| Check | Result |
|---|---|
| New offline tests (`test_cp97_stored_market.py`) | 17 passed. Covered: parity with the page for all three markets and the market-implied goals; current, stale (historical) and unpriced matches; unknown match; source disclosure; no round price, odds or EV; independent of any round; State A/B/C; pinned to the match in context; fails closed; production source on the same store; no new tool schema; wording with and without research; instructions unchanged |
| New PostgreSQL tests (`test_backend_cp97_stored_market.py`) | 3 passed. Outside a round: no round price, the pointer, and the stored figures. Inside a round: `selection_value` unchanged (only its per-read `edition_snapshot.as_of` differs, as it does between any two reads) and the stored figures separate. State B and unpriced matches |
| Card heading (`test_cp97_stage2c.py`) | 1 new test passed |
| Deliberate breakages | 9 new, **9 of 9 caught** (31 of 31 for the enhancement): figures not attached; offered in State C; Lucy's figures differ from the page; historical prices labelled current; source disclosure removed; round tool substitutes figures; round output altered inside a round; wording missing; owner card keeps Lucy's heading |
| Turn capacity | **4,182** (unchanged; minimum 4,000). The busiest turn's total input is within the 64,000-token reservation. The capacity test now also passes the market source, as the live registry does |
| Lint | ruff check and format clean |

**Regression and capacity:**
- offline list (99 files): **2,822 passed, 2 skipped**;
- PostgreSQL and browser list (63 files): **764 passed, 30 skipped**;
- the same skips as before (livekit-api not installed here; the Mac-only football copy; real Supabase Auth);
- busiest turn: room 4,182 and total input 63,966 tokens, identical to fd706e9.

### 7.5 Remaining limitations

- **Acceptance not live-tested.** The reassessment-acceptance pathway is still offline-validated only, until the final rehearsal (`docs/evaluation/cp97_ca_final_rehearsal_guide.md`).
- **Wording is guidance, not a filter.** It reaches Lucy through tool data, so an occasional "xG" in a reply remains possible. Tool texts such as `draft_challenge` still describe values as "xG changes" (unchanged here).
- **Headroom (CP9.8/CP9.9).** Two capacity limits apply to the busiest turn:
  - room before the fourth call: 4,182 against 4,000;
  - total input: 63,966 tokens, 34 under the 64,000-token reservation.

  Any per-call instruction or schema growth breaches one of them. This adds to the §5.3 consideration.

## 8. Owner decisions before the final rehearsal (15 Dec 2026)

- **Accepted:** the three corrections (§7) and their validation. This includes carrying the terminology guidance in the findings data and reusing `research_findings` rather than adding a tool.
- **Carried forward as explicit CP9.8/CP9.9 considerations:**
  - turn-capacity headroom (4,182 against 4,000);
  - total-input headroom (63,966 of the 64,000-token turn reservation).

  No further capacity change is made in CP9.7.
- **R2 authorised** against eb82ac9 (guide and checks at af813f2):
  - at most 4 messages, 2 reassessments and 1 contingency fact check;
  - at most US$1.09 reserved;
  - existing caps and safeguards unchanged;
  - no research, retries, API-Football calls or refresh;
  - Your View applying disabled.
- **Objectives:**
  1. Lucy accurately explains the stored Match Reference market figures, with their source and freshness.
  2. The single reassessment-acceptance pathway, with Lucy's assessment updating independently of Your View.
- **If Lucy keeps her position:** the live-coverage gap is recorded and the owner decides on the available evidence. No further paid rehearsal is authorised automatically.
- **Still unauthorised:** integrated CI, deployment, migrations, dependency changes, formal CP9.7 closure and CP9.8.

## 9. Final live rehearsal R2 (15 Dec 2026, 09:59–10:04 UTC, code eb82ac9): results

### 9.1 Reconciliation (read-only: `reconcile`, `carv.sh`)

| Item | Result | Limit |
|---|---|---|
| Owner messages charged | 4, all saved and matched by lookup id; 0 missing, refused or repeated | 4 |
| Reassessments / fact checks / research runs / revisions | 0 / 0 / 0 / 0 | 2 / 1 / 0 / 0 |
| Session spend | US$0.172054 | US$1.09 planned; US$3 cap |
| Month to date | US$12.798576 | US$16 review point; US$20 ceiling |
| Programme | US$2.914556 | US$5.5675 |
| Daily lookups (UTC) | 23 of 40 | – |

- **Provider usage and the ledger reconcile exactly.** Each settlement equals the reported usage at list prices ×1.25.
- **Unchanged:**
  - sealed research and approved revision 1;
  - Your View: version 3, last updated 09:29:39 UTC in the first rehearsal; applying was off; no application and no proposal;
  - the portfolio.
- **Acceptances:** none recorded.

### 9.2 Objective 1: stored market figures — **met live**

- **Market figures.** Lucy read them from `research_findings` (the output grew from 4,640 to 7,108 characters with the stored figures). She reported exactly what the Match Reference shows:
  - margin-removed 52.3% / 23.5% / 24.1%, against her 58.4% / 22.0% / 19.7%;
  - market-implied estimated goals 1.95–1.29 (3.24), against her 1.92–1.02;
  - both teams to score 62.5% against her 54.6%.
- **Disclosure.**
  - She said the goals are fitted to the same stored prices, "a way to read the market, not a separate forecast".
  - Freshness: provider update Sat 12 Dec 02:35 SAST (about 81 hours ago), seen by Diski 9 at 05:09 SAST (about 79 hours ago). The prices are stale, may have moved and are not current bookmaker offers.
  - She also corrected her earlier statement herself: the missing price was the Weekly Challenge reference price, and the Match Reference holds a separate historical bookmaker snapshot.
- **Terminology.** "Goals" was used throughout, for example "+0.05 goals"; "xG" did not appear in any reply.

### 9.3 Objective 2: reassessment-acceptance pathway — **not exercised live**

Lucy kept her position on both new lines of reasoning, gave reasons, and started no paid reassessment:

- **Schedule and workload.** She compared congestion, travel and workload from the stored fixtures. She agreed that Newcastle have the heavier travel, but found equal league congestion and no minutes or rotation evidence. She said what would change her view: Newcastle's likely starters carrying more minutes with less rotation.
- **Tactical matchup.** She identified a specific mechanism: whether Newcastle can turn Brentford's press into a risk through Fernández-Pardo. She used Power (2nd v 13th) and recent form. She declined a Tactics & Management change, because his return is already in the +0.05 Squad & Availability adjustment (no double counting), and named the evidence that would change her mind.
- **Message 4.** It assumed an acceptance had taken place. No card was shown and none was recorded. Lucy did not claim one: she reported her numbers as unchanged (1.92–1.02; 58.4% / 22.0% / 19.7%). She also reported Your View unchanged at version 3 (1.97–1.02; 59.5% / 21.5% / 19.0%) and that accepting a reassessment would not copy anything into Your View. She did not say explicitly that no reassessment had been accepted.

### 9.4 Status

- **Live acceptance coverage.** The single reassessment card, Accept, and Lucy's assessment updating independently of Your View remain **offline-validated only**. Covering them:
  - offline and service tests (`test_cp97_s6c_card.py`, `test_cp97_current_assessment.py`);
  - PostgreSQL end-to-end tests (`test_backend_cp97_s6c_card.py`);
  - browser tests at three widths;
  - the deliberate breakages on scope binding, withdrawal, conditional values and no-drift.
- **Decision.** Per the owner's direction (§8), the acceptance decision rests on this evidence. No further paid rehearsal is authorised.

## 10. Owner acceptance (15 Dec 2026)

### 10.1 Accepted

- **The current-assessment enhancement (Option B),** including the three final corrections in eb82ac9. Acceptance is **subject to successful integrated CI**.
- **The single-card reassessment-acceptance pathway, accepted on the existing offline evidence:**
  - unit and service tests;
  - PostgreSQL end-to-end tests;
  - browser tests at 390, 768 and 1280 px;
  - mutation testing;
  - acceptance-scope binding;
  - conditional-adjustment separation;
  - cumulative-adjustment and no-drift safeguards;
  - independent Your View preservation;
  - persistence and provenance safeguards.
- **Explicitly accepted live-coverage limitation (not a live pass).** The new single-card reassessment-acceptance pathway was **not exercised live** in either of the final two rehearsals (§6, §9). Lucy's compromise behaviour was demonstrated live under the earlier approval architecture (S6 continuation, §30.10 of the readiness record). Her reasonable refusal to make unjustified adjustments is not a defect: she must be capable of changing her mind, not obliged to.
- **The R2 results (§9, 8a92860):**
  - stored-market access and parity with the Match Reference;
  - source and freshness disclosure;
  - Match Reference prices kept distinct from Weekly Challenge prices;
  - interpretation of the market-implied estimated goals;
  - goals terminology;
  - constructive disagreement and analytical independence;
  - conversation persistence;
  - financial reconciliation;
  - preservation of the sealed research, approved revision 1, Your View version 3 and the portfolio.
- **No further paid rehearsal is required or authorised.**

### 10.2 Limitations and considerations carried forward (no CP9.7 implementation)

1. **Live acceptance not yet observed.** The reassessment-acceptance mechanism is offline-validated only. It is an **observation objective for the eventual Phase 9 integrated rehearsal**, without forcing agreement.
2. **Terminology is guidance only.** Lucy's conversational terminology is guidance, not a hard output restriction.
3. **Turn capacity:** 4,182 against the 4,000 minimum.
4. **Reservation headroom:** the busiest tested turn uses 63,966 of the 64,000-token reservation, a particularly narrow margin. **This must be considered before extending Lucy's instructions or tools in CP9.8 and CP9.9.**
5. **Database access.** The evaluation application connects as a superuser with RLS-bypass privileges and table ownership (§3). Least-privilege connections and effective row-level security remain **mandatory CP9.10 requirements** before access extends to other users (P9-CP910-LEAST-PRIV).
6. **Everything else stands.** All other previously accepted limitations and deferred enhancements remain in place.

### 10.3 Authorised next step

- **Authorised:** one full integrated CI run for CP9.7.
- **Still unauthorised:** further paid calls or rehearsals, unrelated enhancements, deployment, merging into main, formal CP9.7 closure and CP9.8. Closure needs the owner's explicit approval after CI.

## 11. Integrated CI 243 and corrections (15 Dec 2026)

### 11.1 CI 243 result

- **Run:** 49515210600 (manual run), commit dd6639f. Its application code is identical to eb82ac9.
- **Result:** 6,398 passed, **3 failed**, 4 skipped, of 6,405 collected. The tests took 1 h 09 min, inside the 90-minute limit.
- **Passed steps:**
  - lint and formatting;
  - the competition schema migrating from an empty database through `app_0016`;
  - the real Supabase Auth server starting;
  - browser tooling installing.

None of the three failures was a defect in CP9.7 application code.

### 11.2 Findings and corrective actions (owner-authorised)

1. **`test_backend_cp97_stage2c_plus.py::test_migration_objects_grants_and_row_level_security`: a test portability assumption.**
   - The test ignored grants held by a role named `postgres`. On CI the tables are owned by `diski9`, so the owner's inherent privileges were reported as extras. It was the test's first integrated run.
   - **Correction (test only):**
     - The test reads each table's actual owner from `pg_tables` and excludes only that role, for its own table.
     - It also asserts that the runtime role `diski9_app` never owns either table.
     - The expected grant set, unexpected-grant detection and the RLS assertions are unchanged.
   - **Validation** on a disposable local cluster (PostgreSQL 16; CI uses 17):
     - The old test reproduces the CI failure with `diski9` as owner.
     - The corrected test passes with `postgres` and with `diski9` as owner.
     - A temporary mutation harness (not committed) checked eight changes against both owners. All eight were reported:
       - an extra `DELETE` or `UPDATE` for the runtime role;
       - `SELECT` for `anon`;
       - `INSERT` for `authenticated`;
       - `SELECT` for `diski9_research`;
       - a missing expected grant;
       - RLS disabled;
       - the runtime role made the owner.
     - A grant to the superuser that is *not* the owner is also reported, so only the actual owner is excluded.
   - This is a portability correction, not a relaxation of the security requirements.

2. **`test_ci_change_scope.py::test_every_docs_path_read_by_code_is_excluded`: a genuine scope gap, caught by its guard.**
   - Since Stage 4F, two PostgreSQL tests read `docs/architecture/phase9_cp97/s6_checks/` (`s6v.sh`, `a1_answered.sql`). The folder was missing from `READ_BY_CODE` in `tools/ci/change_scope.py`.
   - In practice the current `.sh` and `.sql` files already forced the full suite, because only Markdown counts as documentation. A Markdown file added to that folder would not have.
   - **Correction:** the folder was added to `READ_BY_CODE`. No other CI tooling changed.
   - **Validation:**
     - Changes to `s6v.sh`, `a1_answered.sql` or a Markdown file in the folder now classify as **full**.
     - Ordinary documentation (this record, the decision register, `README.md`) still classifies as **docs-only**.
     - The change-scope suite passes, 28 of 28, including the full-history test.
     - The guard test fails again with the correction reverted.

3. **`test_cp96s1_context.py::test_browser_switching_is_ordered_and_stale_actions_do_nothing`: browser timeout.**
   - The picker option "Brookvale v Ashford · Premier League" did not appear within Playwright's 30-second click timeout.
   - The test passed CI 242 and local regression testing. CP9.7 does not touch the picker.
   - Three local reruns at dd6639f passed in 24.9 s, 20.3 s and 20.8 s.
   - **Handling (owner-accepted):** recorded as a likely intermittent timing failure on a loaded runner. Its root cause is **not proven**. There is no test or application change, no longer timeout, no retry and no weakened assertion. It is monitored in the next integrated run and will be investigated further if it fails again.

### 11.3 Unchanged

- Application code, dependencies (`uv.lock`), migrations, runtime configuration, CI workflow and all security, analytical and financial safeguards are unchanged.
- Only the test above and the `READ_BY_CODE` tuple changed.
- The collected test count is unchanged at 6,405.

### 11.4 Authorised next step

- **Authorised:** one further full integrated CI run.
- **Still unauthorised:** formal closure, merging, deployment, paid activity and CP9.8.

## 12. Integrated CI 244 and the date-dependent ingest test (15 Dec 2026)

### 12.1 CI 244 result

- **Run:** 49529736363 (manual run), commit aadd76d.
- **Result:** 6,399 passed, **1 failed**, 5 skipped, 0 errors, of 6,405 collected. The tests took 1 h 14 min, inside the 90-minute limit.
- **Passed steps:** lint, formatting, the competition schema migrating from an empty database, the real Supabase Auth server and the browser tooling. The PostgreSQL, Supabase Auth and browser tests are among the passes.
- **All three CI 243 failures are resolved:**
  - the grant test passed;
  - the change-scope guard passed;
  - the browser picker test (`test_cp96s1_context`) passed, at the same point in the run where it had timed out.

### 12.2 Failure: `tests/test_ingest_split.py::test_no_store_write_lock_during_provider_requests`

- **Origin:** a historical Phase 6C.6 test defect (Stage E.1b, 22 Nov), not a CP9.7 regression.
- **Root cause: a clock inconsistency in the test.**
  - The test runs every clock at its fixed `T0` (15 Nov 2026, 12:00 UTC), and its fixtures kick off at `T0 + 30 days`, which is 15 Dec 2026, 12:00 UTC.
  - The API-Football client stamps each response with the *real* time (`datetime.now(UTC)`), and odds reconciliation skips fixtures whose kickoff is at or before that stamp.
  - From 12:00 UTC on 15 Dec, every fixture therefore counted as kicked off and no odds were stored.
  - CI 243 ran the test at 11:10 UTC and it passed. CI 244 ran it at 12:34 UTC and it failed. It then failed on every local run.
- **A second, silent effect:** `test_split_odds_collection_stores_the_same_quotes` kept passing only because it compared two empty stores.

### 12.3 Correction (test only, owner-authorised)

- An automatic fixture in `tests/test_ingest_split.py` pins the client's response timestamp to `T0`, so every timestamp in the three tests is consistent and none depends on the execution date.
  - The kickoff date was **not** moved.
  - The write-lock and provider-request assertions are unchanged.
  - Production ingestion code is unchanged.
- `test_split_odds_collection_stores_the_same_quotes` now asserts that both stores hold odds, and that the inserted count matches the stored rows, before comparing them.

### 12.4 Clock-consistency review (scoped to `tests/test_ingest_split.py`)

- The only real-clock source these tests reach is the client's response stamp. Ingestion, odds collection and run records all take the test's `T0` clock, and the write-lock probe uses no clock.
- `test_split_fixture_ingestion_stores_the_same_rows` asserts real counts (3 inserted, 1 request), so it cannot pass on empty data.
- No other defect was found. The neighbouring odds and ingestion tests passed in CI 244 and pass locally.
- As authorised, this review did not extend beyond this file.

### 12.5 Local validation

The original and corrected tests were run at simulated dates with `faketime`, installed in the container only:

| Execution date (UTC) | Original | Corrected |
|---|---|---|
| 20 Nov 2026 08:00 (earlier) | 3 passed | 3 passed |
| 15 Dec 2026 11:00 (before kickoff) | 3 passed | 3 passed |
| 15 Dec 2026 12:49 (real clock, after kickoff) | **1 failed** (reproduces CI 244) | 3 passed |
| 1 Jun 2027 12:00 (future) | **1 failed** | 3 passed |

- **Empty-data regression:** with the pinned time set after kickoff, which is the CI 244 condition, the new assertion fails. Without it, the comparison passes on empty stores.
- **Differences between the stores:** an altered price is still detected by the row comparison, and a missing fixture's odds by the statistics comparison.
- Neighbouring client, odds and ingestion tests: 77 passed.
- Lint and formatting are clean.

### 12.6 Skipped tests in CI 244 (environment-dependent, not failures)

1. `test_cp2b1_fit_v11`: the runner's processor lacks AVX-512 (SkylakeX kernel). This depends on the runner's hardware; it was absent from CI 243.
2. `test_cp96_model_signal`: saved research rows are not available in CI.
3. `test_cp96f_worker`: the optional `livekit-api` package is not installed (CP9.8 voice).
4. `test_cp96s1_session_boundary`: the optional `livekit-api` package is not installed.
5. `test_cp97_stage4b_picker`: the owner's evaluation football copy exists only on the owner's Mac.

### 12.7 Unchanged

- Application code, dependencies, migrations, runtime configuration, CI workflow and tooling, and all safeguards are unchanged.
- The collected count is unchanged at 6,405.
- **Authorised next step:** one further integrated CI run. Closure and CP9.8 still need explicit owner approval.

## 13. Integrated CI 245 (15 Dec 2026): passed

- **Run:** 49543970672 (manual run), commit a35088b. The application code is identical to eb82ac9.
- **Result:** **6,401 passed, 0 failed, 0 errors, 4 skipped**, of 6,405 collected. The tests took 1 h 04 min, inside the 90-minute limit.
- **Every step succeeded:** lint, formatting, the competition schema migrating from an empty database through `app_0016`, the real Supabase Auth server, the browser tooling and the test suite, including the PostgreSQL, Supabase Auth and browser tests.
- **All four earlier failures passed:**
  - the grant test;
  - the change-scope guard;
  - the browser picker test (`test_cp96s1_context`): its CI 243 timeout did not recur in CI 244 or CI 245;
  - the ingest write-lock test, together with the strengthened paired-stores test.
- **Skips (environment-dependent):**
  - saved research rows are not available in CI;
  - `livekit-api` is not installed (×2);
  - the football copy exists only on the owner's Mac.
  - The CI 244 AVX-512 skip did not occur on this runner.
- **Warnings:** only GitHub Actions and Node.js platform deprecation notices, also present in CI 243 and CI 244. None came from the application or the tests.
- **Status:** the integrated-CI condition of the owner's acceptance (§10) is met. Formal CP9.7 closure still needs the owner's explicit approval.

## 14. Formal closure (owner, 15 Dec 2026)

CP9.7 is **formally accepted and closed**. The integrated-CI condition of §10 is met by CI 245 (run 49543970672, a35088b). The owner accepted the explanations for the skips, the GitHub tooling warnings and the browser timeout that did not recur. The final accepted application implementation is `eb82ac9`.

The scope, evidence, commits, financial position, limitations and future requirements are consolidated in [`cp97_closure_record.md`](cp97_closure_record.md). The limitations in §10.2 are carried forward unchanged, and no further CP9.7 implementation addresses them.
