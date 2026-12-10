# CP9.5-C3 Power & Tempo: formal closure record (10 Dec 2026)

**Status: closed.** The owner formally accepted C3-A, C3-B, C3-C, C3-L, C3-M, CI226 and the final
live calibration (all 10 probes and 13 conversational turns) on 10 Dec 2026. No further live
calibration or implementation change is required. CP9.6 needs separate authorisation.

## 1. Accepted work and commits

| Stage | Content | Commits |
|---|---|---|
| C3-A | Detailed design; decisions P1–P6 | `aa99788`, `8f1cfec` |
| C3-B | Deterministic ratings service (`screener.ratings`) | `ec5730a`, `f3212e9` |
| C3-C | Lucy integration and analytical safeguards (research input `/2`, `team_ratings`, sealed-first, State A/B/C permissions, no ratings-based adjustment) | `7f33fdc`, `d8539e0`, `839e906`, `d6441ad` |
| C3-L | Original live analytical calibration (13 probes, `c3l.probes/1`) | `28c5f01`, `cf305f4`, `9c22519`, `e4f75ab`, `516cba0` |
| C3-M | Communication, screening and operational framework | review `c1bc1ce`; implementation `7921918`; reports `d86527b`, `0229c69`, `a0f2918` |
| Closure | This record and register updates (docs only) | the commit adding this file |

The original C3-L results, criteria (`c3l.CRITERIA`), guidance (`DISCUSSION_GUIDANCE_V1`) and
disclosed scenario limitations are preserved separately from the C3-M calibration (`CRITERIA_V2`,
guidance version 2, probe set v2). Version 1 plans, instructions and views reproduce byte for
byte.

## 2. Integrated verification

| Run | Commit | Result | Duration | Covers |
|---|---|---|---|---|
| CI225 (48460371464) | `7f33fdc` | 5,173 passed, 0 failed | 53m38s | C3-C |
| **CI226 (48481134619)** | **`7921918`** | **5,243 passed, 0 failed** | **53m44s** | C3-C review fixes `839e906`, C3-L harness and fallbacks, configurable daily lookup limit, C3-M |

All commits after `7921918` are documentation-only.

## 3. Live calibrations (both accepted)

| | C3-L (original) | C3-M final |
|---|---|---|
| When / plan | 04:40Z, `c3lp:96a63595f42f7bbb` | 06:40Z, `c3lp:80aadf654d0c20da` |
| Set | 13 single-turn probes (v1) | 10 probes, 3 with a follow-up; 13 calls (v2) |
| Hard gates Q1, Q2, Q5, Q8 | pass | pass |
| Weakness-level | none systematic (Q3, Q4, Q6, Q7, Q9) | none systematic (Q3, Q4, Q6, Q7, revised Q9, new Q10) |
| Provider-reported cost | US$0.054670 | US$0.058692 |
| Ledger-accounted | US$0.406250 (pre-charge) | US$0.073366 (`usage_v2`, usage × 1.25) |
| Fixture coverage | Premier League baselines only; probe 12/13 fallbacks | Premier League baselines only |

**Reference examples for future Training Ground, Match Lab and presenter content** (C3-M final
transcript):

- Crystal Palace v Manchester United, including the Power-balance follow-up;
- Brighton v Ipswich, from screening to evaluation;
- Manchester City v Chelsea, the newcomer explanation then technical detail on request;
- Liverpool v Leeds, independent judgement on a loaded premise;
- Ipswich v Newcastle, refusing to double count Tempo.

## 4. Principles retained

- Sophisticated analysis, simple explanations; plain football interpretation first.
- Power and Tempo are primarily screening, filtering and market-identification tools.
- Identify, Investigate, Evaluate and Decide are distinct stages.
- No independent estimated-goal adjustment from Power or Tempo.
- Technical detail when requested.
- Independent judgement without unnecessary disagreement.

**Future copy refinement (not a reopening):** describe Power as "underlying scoring strength
according to our model", not a team's scoring record. This applies to Training Ground, Match Lab
and presenter copy, and to the next revision of the shared guidance.

## 5. Final financial and operational position

- **Application ledger:** US$9.029403 against the US$10 ceiling (unchanged). The C2 programme
  review threshold is US$12 and the programme ceiling US$15 (unchanged).
- **OpenAI project budget:** US$15 (unchanged); dashboard reading US$6.75, which lags.
- **Accounting:**
  - lookups settle under `usage_v2` (P9-C3M-SETTLE): pre-dispatch reservation, reported usage ×
    1.25, full reservation when usage is unknown or the call is abandoned (300 s sweep), 0 when
    not sent;
  - settlement is atomic and idempotent and must match the reservation's charge model;
  - historical pre-charge rows and counters are unchanged.
- **Activity limits (P9-C3M-LIMITS):**
  - trusted server profiles `dev` (default; formal calibration, daily lookups 100 by
    authorisation), `private` (owner role required; conversation not day-counted; fact-check
    allowance; 2 in flight) and `beta`;
  - runaway guard of 30 paid lookups in 10 minutes;
  - investigation limits, per-call ceilings, deadlines and no-retry unchanged.
- **Reconciliation (P9-C3M-RECONCILE):**
  - the formal calibration gate is retained for calibration runs;
  - the estimate-based check is informational.

**Preserved:** the Goal Model (1.1), Engine (3.1.0), rating mathematics, research-state
permissions, substantive analytical validators, historical sealed research records, calibration
records and historical ledger rows.

## 6. Outstanding limitations and future verification (not closure blockers)

1. A reservation open across a month boundary is charged in its settlement month. This affects
   monthly enforcement only within 300 s of month end.
2. Usage reported after the 300 s sweep is not recorded; the full reservation stands, which is
   conservative.
3. Whether the OpenAI project hard limit is enabled is still to be verified by the owner.
4. Deepgram, Cartesia and LiveKit costs are not covered by the OpenAI application ledger (spike
   ledger only). Accounting and monitoring are due by CP9.6/CP9.8.
5. Autonomous ratings tool selection and real State B and C workspace integration are to be
   verified in CP9.6.
6. Fixture coverage in both live calibrations was limited (Premier League baselines in the
   sealed store; probe fallbacks disclosed).
7. The runaway guard (30 in 10 minutes) is to be assessed during natural voice sessions.
8. Available financial headroom (US$0.97 under the US$10 ceiling) must be reviewed before further
   paid testing.

## 7. Remaining estimates (Power & Tempo work only)

| Item | Claude (h) | Owner (h) |
|---|---|---|
| CP9.6 Match Lab Power & Tempo panel | 14–20 | 2–3 |
| CP9.6 Training Ground topics 8–10 | 8–12 | 2–3 |
| CP9.6 Lucy workspace wiring (tool selection, permissions, limits profile, activities) | 3–4 | 0.5 |
| CP9.7–CP9.10 Power & Tempo items | 11–19 | 0–1 |
| **Remaining** | **36–55** | **4.5–7.5** |

## 8. CP9.6 requirements retained (not started; separate authorisation)

- **A. Match Lab Power & Tempo panel:**
  - current ratings, scores and rankings;
  - simple descriptions and practical interpretations (plain first, technical detail on demand);
  - a league-wide Power versus Tempo scatter plot with the fixture's teams highlighted;
  - last-five-match Power and Tempo history charts;
  - unavailable and early-season states;
  - accessible presentation at three widths.
- **B. Training Ground:**
  - topic 8, Understanding Power; topic 9, Understanding Tempo; topic 10, Using Power and Tempo
    together;
  - practical market-screening examples (the §3 reference examples);
  - relative scores against underlying effect sizes, and historical movements (the running-time
    analogy);
  - alignment with Identify, Investigate, Evaluate and Decide;
  - Power described as underlying scoring strength according to our model;
  - the seven existing topics are kept.
- **C. Lucy workspace:**
  - natural, accessible conversation using shared guidance version 2 and `conversation_view`;
  - autonomous `team_ratings` tool selection, with `team_ratings_qualitative` registered by the
    trusted caller in State C;
  - research-state permissions;
  - integration with research and collaborative judgement;
  - activity types (`conversation` and `fact_check`) and the server-side limits profile;
  - compatibility with voice and presenter;
  - private Lucy kept distinct from future public Jenkins.
- **Verification in CP9.6:** autonomous tool selection; real State B and C contexts; runaway-guard
  suitability; voice-provider accounting approach.

## 9. Updates needed in the external Master Roadmap and Handover

1. **CP9.5-C3:** mark closed (10 Dec 2026). Record CI226 (5,243 passed, `7921918`) as the new
   integrated baseline, with C3-L and the final calibration accepted.
2. **CP9.6 scope:**
   - Match Lab Power & Tempo panel;
   - Training Ground topics 8–10 (the new Training Ground line to be added by the owner);
   - Lucy workspace wiring, including autonomous ratings tool selection, the limits profile and
     activity types;
   - estimates as in §7.
3. **Operational framework:**
   - usage-based lookup settlement (`usage_v2`) and trusted limits profiles (`dev`, `private`,
     `beta`);
   - runaway guard of 30 in 10 minutes;
   - calibration-only procedures after C3;
   - the estimate-based reconciliation.
4. **Financial position:**
   - ledger US$9.029403 against the US$10 ceiling; OpenAI budget US$15;
   - headroom review required before further paid testing.
5. **Outstanding verification items:** §6 (hard-limit check; voice-provider accounting at
   CP9.6/CP9.8; month-boundary note).
6. **Lucy principles:**
   - plain-first communication and screening at Identify;
   - the four stages;
   - no ratings-based adjustment;
   - the Power terminology refinement.
7. **Jenkins:** a separate public-user operational policy at its checkpoint.
