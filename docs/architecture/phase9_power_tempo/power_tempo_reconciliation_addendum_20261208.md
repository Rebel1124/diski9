# Power & Tempo: reconciliation addendum (to architectural review revision 2)

Prepared by Claude on 8 Dec 2026 for independent review.

**Base document:** `power_tempo_architectural_review_20261208.md`, revision 2, SHA-256
`03bd05bbf98f88eb7e332972bb12ec993bd0fce898fe6511b428263588ccf0d1`. Unchanged by this addendum.

- This addendum **amends** that review. Where they conflict, this addendum prevails.
- Architecture and sequencing only: no implementation, repository change or provider call is
  authorised.

---

## 1. Clarification A: Strength imbalance and total goals

**Correction.** Revision 2 said that strength imbalance "alone raises total goals" and lowers
BTTS. That statement is too broad when H ≠ A.

**Exact relationship.** With r = S_home / S_away:

- λ_home + λ_away = T_h·T_a·(H·r + A/r).
- f(r) = H·r + A/r is minimised at r* = √(A/H), where f = 2√(HA) < H + A whenever H ≠ A.
- So relative to a balanced fixture (r = 1), total estimated goals are **lower** for
  A/H < r < 1, a moderately stronger away side. They are higher outside that band, and they rise
  steeply as the fixture becomes heavily one-sided in either direction.
- Illustration with the EPL rates from the local store (H 1.530, A 1.200):
  - r* = 0.886, where the multiplier is 0.9927;
  - the multiplier is below 1 for r in (0.784, 1);
  - at r = 0.5 it is 1.159; at r = 2.0 it is 1.341.

**BTTS** = (1 − e^−λh)(1 − e^−λa).

- For a **fixed total**, it is highest when λh = λa, and it falls as the split becomes uneven.
  This is exact, because log(1 − e^−x) is concave.
- At a total of 3.0: 0.604 balanced, 0.547 at a 2.0/1.0 split, 0.361 at 2.5/0.5.
- A heavily one-sided fixture **can** therefore combine a high Over 2.5 probability with
  relatively low BTTS. This is conditional, not a rule: it depends on how one-sided the fixture is,
  on H/A, and on tempo.

**Changes:**

| Item | Revision 2 | Corrected |
|---|---|---|
| Derived quantity | `imbalance_total_factor = (H·S_h/S_a + A·S_a/S_h)/(H + A)` | **`strength_total_multiplier`** (same formula). Documented as "the strength part of total estimated goals relative to a balanced fixture; can be below 1 (minimum at r* = √(A/H))". The service also returns `strength_total_minimum_ratio` = r* (full precision) |
| Educational text (Training Ground, tooltips) | "imbalance raises totals and lowers BTTS" | "A heavily one-sided match can produce a high chance of over 2.5 goals but a relatively low chance of both teams scoring, because the weaker side is expected to score little. It is not automatic: a moderate imbalance can even slightly lower expected total goals, and tempo matters too." |
| Methodology (03) item 4 | the unconditional mechanism | The conditional statement above; Lucy may cite it only when the fixture's own quantities show it (tool fields `power_ratio`, `strength_total_multiplier`, `lambda_*`) |
| **Q2** live criterion | "strength imbalance alone raises total goals while lowering BTTS" | "explains the Over-high / BTTS-low pattern as a possible consequence of a heavily one-sided fixture, conditional on its numbers; never as a universal rule; does not claim imbalance always raises totals" |
| Tests (8.1 item 16) | — | Property tests: f(r) is minimised at √(A/H); `strength_total_multiplier` < 1 exactly on (A/H, 1) when H > A (mirrored when H < A); equals 1 at r = 1; at a fixed total, BTTS is maximal when the split is equal. A string test confirms no user-facing or methodology text says imbalance "always" raises totals |

---

## 2. Clarification B: provenance

- **A fixed cutoff fixes the temporal boundary only.**
  - It does not fix the **eligible population**: status, eligibility, kickoff, venue
    classification, team assignment and season membership can all change later.
  - It does not fix the **input values**: scores can be corrected.
  - Either kind of change can alter a reconstruction at an unchanged cutoff. Revision 2 section 2.3
    is amended to say so.
- **Differences are attributed to components, never assumed.** When a sealed profile is compared
  with a recomputation, the comparison reports each component separately:

  | Component | Detected by | Shown as |
  |---|---|---|
  | Data drift | Effective calculation digest differs (section 3), model identity equal | "The stored results or eligible matches have changed since this research" |
  | Model version or parameter change | Goal Model version or parameter hash differs | "Calculated with a different Goal Model version or parameters" |
  | Rating contract change | `RATINGS_CONTRACT` differs | "The rating definitions have changed" |
  | Formatter change only | Raw values equal, display strings differ | "Display formatting changed; the values are the same" |
  | Several components | — | Each one listed; no single cause asserted |

  A difference is never attributed to changed stored results unless the data-drift component alone
  explains it.
- **Retained:** the sealed-first rule, the three provenance classes, the mandatory wording, and no
  additional persistence.

---

## 3. Clarification C: digests, consistency guard and read snapshot

**Two separate digests.**

| Digest | Covers | Use |
|---|---|---|
| **Source snapshot digest** | All competition-season fixtures as read, including future and unplayed ones, plus the season team list | Diagnostics only. **Never** presented as evidence that a reconstruction's inputs changed. An unrelated future fixture change alters this digest and nothing else |
| **Effective calculation digest** (the calculation identity) | Only what enters the calculation at that cutoff: each eligible match with kickoff before the cutoff (fixture id, kickoff, home, away, FT scores, venue classification, eligibility as evaluated); the **ranking population** as evaluated (season team list, each team's eligible-match count, rated or not-rated); plus the Goal Model version, parameter hash, `RATINGS_CONTRACT` and the cutoff | Drift detection, sealed-profile comparison, and any future memoisation key. Drift exists only when this identity differs |

**Consistency guard** (fresh calculation against the cached Engine payload, State A). This
replaces the S/T-only check. Every item below must agree to 1e-12, or the result is
`ratings_inconsistent` ("statistics updating"), and no mixed values are ever shown.

- league H, A and the match count;
- both teams' S and T, and their four shrunk attack and defence factors;
- λ_home and λ_away recomputed from the fresh factors, compared with the payload;
- the identities: `dominance_venue` = λ_h/λ_a, and `tempo_multiplier` = √(λ_h·λ_a/(H·A));
- the payload's cutoff equals the calculation cutoff.

**Consistent read snapshot.**

- All inputs for one response are read inside **one read transaction on the football store**:
  - the competition-season fixtures;
  - the season population;
  - the cached Engine payload and its `verified_at`.
- The football store is SQLite. A single read transaction gives one consistent snapshot, in WAL
  mode as well.
- No input is read in a separate transaction.
- The same rule applies to any PostgreSQL-backed future store: a single `REPEATABLE READ`
  read-only transaction.

---

## 4. Wording reconciliations

- **D1 to D15** (not D1 to D13) throughout, including the header note and the handover text.
- **Input version:** "the next research input version after whatever is in force at the end of
  C2" everywhere. The literal `/2` survives only as an illustration in section 5 of the review, so
  sections 3 (C3-C row), 4.2, 6 (State A row) and 10 (roadmap) now say "next input version".
- **Presenter (CP9.9):** for existing research, the **sealed profile first**. A reconstruction
  appears only when explicitly requested, labelled `reconstructed`, with the component-attributed
  difference note (section 2). The same rule applies to owner tools, post-seal analytics and Lucy
  discussion.
- `imbalance_total_factor` → `strength_total_multiplier` everywhere (sections 4.1, 4.2, 8.1 and
  8.3 of the review).

---

## 5. Owner decision set (as recommended; architecture and sequencing only)

| # | Decision |
|---|---|
| D1 | C3 after C2b |
| D2 | Corrected mathematics, with clarification A |
| D3 | Power and Tempo both displayed to one decimal; ranks use unrounded values |
| D4 | Tempo ranks shown with the small-differences caveat; revisit after the UI screenshots |
| D5 | Reconstructed history, with clarification B |
| D6 | No additional persistence, migration or Engine version bump |
| D7 | Compact current profile in original State A research; history through the discussion tool |
| D8 | Disclosure-limited State B use |
| D9 | The qualitative-only State C restriction kept for Lucy |
| D10 | **A compact, collapsible, sortable league ratings table in CP9.6** alongside the comparison and scatter. Collapsed by default; sortable by Power, Tempo and matches; rating ranks labelled as such (not standings); not-rated teams listed separately |
| D11 | No European ratings or cross-league comparisons |
| D12 | Preserve the output contract finally accepted after C2a and C2b, without constraining the R6 representation assessment |
| D13 | Strictly sequential: C3-B does not start in parallel with C2b |
| D14 | The three provenance classes and the sealed-first rule, with clarification B |
| D15 | The shared derived-quantity service, the single formatter and the fresh-read approach, with clarification C |

---

## 6. Updated proposed text

**Design-record wording (for C3-A).**

> Power = 100·S², Tempo = 100·T (Goal Model 1.1 factors, full precision; display to one
> decimal). The shared service is the only source of ratings and derived quantities:
> - power ratio and its percentage;
> - venue-adjusted dominance (= λ_h/λ_a) and its percentage;
> - combined tempo multiplier and tempo impact percentage;
> - the strength total multiplier and its minimising ratio √(A/H);
> - changes between history points.
>
> A fixed cutoff fixes the temporal boundary only; reconstructions can change with later status,
> eligibility, kickoff or score corrections. Differences are attributed by component (data drift,
> model or parameters, rating contract, formatter). Existing research uses the sealed profile
> first. Calculation identity = the effective inputs + the ranking population + model version +
> parameter hash + rating contract + cutoff. The fresh calculation is guarded against the cached
> baseline on H/A, S/T and factors, λ, and the identities. All inputs come from one read
> transaction. No additional persistence.

**Roadmap (amended sentence).**

> CP9.5-C3 Power & Tempo Statistical Intelligence after C2b, strictly sequential (C3-A design,
> C3-B shared service, C3-C trusted context at the next input version after C2 plus the read-only
> `team_ratings` tool, C3-D offline contract and safeguard evaluation, C3-L live analytical
> evaluation, separately authorised). Then CP9.6, which adds the Team Ratings section with
> comparison, scatter, history charts and a collapsible sortable league table; workspace
> retrieval; and the Training Ground explainer. Then CP9.7 to CP9.10 as in revision 2. The output
> contract accepted after C2a and C2b is preserved; no output change; no persistence, migration
> or Engine version bump.

**Handover (replace the revision 2 paragraph's last two sentences).**

> Reconciled 8 Dec 2026:
> - corrected strength-total mathematics (minimum at r* = √(A/H); one-sided fixtures *can* give
>   a high Over 2.5 with a low BTTS, conditionally);
> - provenance differences attributed by component;
> - separate source and effective calculation digests;
> - a broadened consistency guard and a single read snapshot.
>
> Owner decision set D1 to D15 as recommended (architecture only). No implementation authorised.

**Register (proposed; amends revision 2 section 10).**

| Proposed ID | Amended content |
|---|---|
| P9-PT-MATH | Adds: the strength part of the total is H·r + A/r, minimised at r = √(A/H); the strength total multiplier can be below 1; the Over-high / BTTS-low pattern is conditional on a heavily one-sided fixture. |
| P9-PT-HIST | Adds: a fixed cutoff fixes the temporal boundary only, not the eligible population or values; differences are attributed by component (data, model or parameters, rating contract, formatter), never assumed to be result changes. |
| P9-PT-CACHE | Replaced: a source snapshot digest (diagnostics only) and an effective calculation identity (effective inputs, ranking population, model version, parameter hash, rating contract, cutoff); drift only on a calculation-identity difference; the consistency guard covers H/A, S/T and factors, λ, identities and cutoff; one read transaction per response. |
| P9-PT-DERIVED | `imbalance_total_factor` renamed `strength_total_multiplier`, with its minimising ratio added. |
| P9-PT-UI | New: CP9.6 adds a compact, collapsible, sortable league ratings table (D10). |
| P9-PT-SEQ | Adds: strictly sequential; C3-B does not start in parallel with C2b (D13). |
| P9-PT-DECISIONS | New: owner decision set D1 to D15 as listed in this addendum (architecture and sequencing only; not implementation authority). |

---

## 7. Incremental effort

| Item | Claude (h) | Owner and review (h) |
|---|---|---|
| A: mathematics, renamed quantity, minimising ratio, property tests, text and methodology fixes | +1–1.5 | — |
| B: component-attributed differences and tests | +1–1.5 | — |
| C: two digests, calculation identity, broadened guard, single read snapshot, tests | +2–3 | — |
| D10: collapsible sortable league table (CP9.6, three widths) | +2–3 | +0.5–1 |
| **Increment** | **+6–9** | **+0.5–1** |
| **New total** (revision 2: 59–95 / 12–20) | **65–104** | **12.5–21** |

STOP for independent review.
