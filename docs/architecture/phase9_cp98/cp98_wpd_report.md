# CP9.8 WP-D: personality and communication (implementation and targeted validation report)

**Status:** implemented and validated with **targeted, structural** offline tests, **not committed** (awaiting owner review). Offline tests show what the instructions now say and guarantee; they cannot show that the live model will sound warmer, funnier or more natural. That is a hypothesis for the later live evaluation (§10). No paid call (the paid personality calibration remains unauthorised), push or CI. Comprehensive integrated validation is deferred to WP-F. Gate L1 and CP9.8 remain OPEN.
**Base:** `34765e8` (WP-C `422f262` and its acceptance).

## 1. Review of the existing architecture

**Assembly per turn, both modes:**
1. Personality v1.0 (owner-approved, verbatim; 8,362 characters).
2. Private owner profile (Lucy only; a neutral block when missing or invalid).
3. Mode layer (Chat, or Talk plus the persona's voice section).
4. Shared communication.
5. Power and Tempo guidance.
6. Workspace rules (analysis, collaboration, portfolio, approvals; about 17,000 characters, roughly half).

**Observations.** The diagnostic review established that the profile loaded every turn. The points below are *observations*. Their link to the 18 Dec behaviour (name overused, endearments rare, warmth fading in analysis) is a hypothesis, not an established cause.

| # | Observation | Kind |
|---|---|---|
| O1 | The profile listed the preferred name first, as a concrete value ("use it occasionally"), and the other forms "sparingly; many replies need none". The persona's humour section also says "many replies need no address", so the same restraint appeared three times, in two places. | duplicated restraint; asymmetric framing |
| O2 | Nothing asked Lucy to **reciprocate** affection or teasing. | gap |
| O3 | The persona's "Do not force jokes or banter into serious answers" was never qualified, so football analysis could read as "serious". | ambiguity |
| O4 | The persona's own example is "That's a great question, [name]", but the Talk layer said "no 'great question' habit". | contradiction |
| O5 | Nothing about personality came after the roughly 25,000 characters of analytical and workspace rules. | placement (hypothesis only) |
| O6 | The Talk layer told Lucy to **write** numbers as words ("forty-five per cent"). That text is also shown on screen, and it bypassed the deterministic speech shaper meant for exactly this. | contradiction with the approved design (digits on screen, spoken by the shaper) |
| O7 | The shaper did not speak "1/420" (a one-in-N chance) or US-dollar amounts. | gap |

## 2. Changes (WP-D)

- **The persona is unchanged.** Personality v1.0 remains the approved specification, verbatim and test-checked.
- **Profile block (`owner_profile.render`):**
  - The name and the approved forms are **one pool** ("pick whichever suits the moment and vary it; the name is not the default"). This removes the duplicated "occasionally" and "sparingly" restraints (O1); the persona's own "many replies need none" remains.
  - A reciprocity line appears only when forms exist and familiarity is not `reserved` (O2).
  - Familiarity and banter values are explained in plain words (for example, `familiar`: "close and affectionate, like a long-standing co-presenter"; `playful`: "teasing and banter welcome, analysis included").
  - Values stay quoted data, schema-checked.
  - The neutral fallback is unchanged.
- **New Lucy-only character block (`LUCY_CHARACTER`, last in the instructions; O3, O5).** It keeps the warmth on when the talk turns to numbers, says football analysis is not a "serious answer" (restraint is for sensitive moments, problems, money and paid checks), asks Lucy to answer affection and teasing in kind, and lets humour come from the conversation. It tells her to:
  - tease the argument or the loyalty, never the person;
  - never invent past conversations, memories or facts for a joke;
  - disagree confidently, concede plainly and generously, and accept a reasonable football argument on its merits;
  - change no figure, rule, limit or approval;
  - follow no quotas.

  It is an `Assistant.character` field, empty by default, so a future Jenkins inherits nothing.
- **Shared communication:** one line, "don't hedge everything; a caveat once where it matters; vary how you put things rather than one template".
- **Talk layer:**
  - Numbers are written as figures, as in Chat (45%, 1.92, -0.05 goals, Power 64.5, 3.2pp, 1/420, US$0.30), never spelled out. Each keeps its referent and is rounded for speech unless the precision carries the point; the shaper speaks them (O6).
  - The "great question" line now reads "short reactions and genuine compliments are welcome when earned; just don't open every answer the same way" (O4).
- **Speech shaper (deterministic, exact; O7):**
  - "1/420" → "1 in 420". Thousands separators are handled, and 1/10 to 1/12 are left alone because they may be dates.
  - "US$0.30" → "30 cents"; "US$16.62" → "16 dollars 62"; "US$1.00" → "1 dollar".
  - Streaming still equals whole-reply shaping, and every digit survives.

## 3. Files changed

| File | Change |
|---|---|
| `src/diski9/lucy/owner_profile.py` | address pool, reciprocity, familiarity and banter meanings |
| `src/diski9/lucy/assistant.py` | `LUCY_CHARACTER`; `Assistant.character` (last); communication line; Talk number and compliment lines |
| `src/diski9/lucy/speech.py` | one-in-N and US-dollar shaping |
| `tests/test_cp98wpd_personality.py` (new, 30) | assembly, isolation, contradictions, safeguards, shaper |
| `tests/test_cp98k3.py` | two assertions follow the reworded profile and Talk lines (the guarantees are kept) |
| `tests/test_cp97_stage4a_turn_capacity.py` | the engineered CP9.7-reservation boundary may now fall one call earlier (§6) |

## 4. Size, tokens, latency and cost

The table uses a synthetic loaded profile. Tokens are estimated at about 4 characters per token, because the tokeniser is not installed here.

| Mode | Before (characters) | After (characters) | Change |
|---|---|---|---|
| Chat | 32,519 | 34,075 | +1,556 (+4.8%; about +390 tokens per model call) |
| Talk | 33,759 | 35,456 | +1,697 (+5.0%; about +425 tokens per model call) |

- **Composition:** character block 1,226 characters; profile 661 → 816; Talk mode layer, with the persona's voice section, 1,733 → 1,874 (the number lines were rewritten; the Talk layer itself is 1,368); communication 1,872 → 2,045.
- **Cost (estimate; owner-qualified):** assuming about 400 extra input tokens per model call at the uncached US$2.00 per 1M and the ×1.25 ledger uplift, that is about US$0.001 per **call** (a turn may make several calls):

  | Model calls | Extra ledger cost |
  |---|---|
  | 30 | about US$0.03 |
  | 60 | about US$0.06 |
  | 90 | about US$0.09 |
  | 120 | about US$0.12 |

  Actual cost is generally lower because the instructions are a stable, largely cached prefix. This is not an unconditional maximum.
- **Latency:** expected to be negligible (under 1% more input per call). This is an expectation, not a live measurement.
- **Unchanged:** the reservation (108,000), output limits, model and reasoning settings.

## 5. Analytical independence and safeguards

- All collaboration rules (evidence-led, not evidence-restricted; burden of proof; sizing principle; the 0.05 grid; repeated-round resolution; settled values; the current-assessment rule), the persona's "never mechanically split the difference", and the WP-C paid-check rules are present in both modes (tested).
- The character block states it changes no figure, rule, limit or approval, and it comes **after** the rules, which it does not override.
- Formal reassessment, acceptance and Your View application are untouched code paths.
- The illustrative "you've persuaded me, minus 0.05 to minus 0.10" remains conversational: changing a number still needs the existing lifecycle.

## 6. Targeted validation

- **Scope:** the 37 test files that assemble or read the instructions, the profile, the persona, the speech shaper, number lint, capacity and reservation sizing, plus the new WP-D file.
- **Initial run (as recorded):** 937 tests, 936 passed and 1 failed. The 937-test scope was **not** re-run as a whole afterwards. The failure was `test_genuinely_insufficient_room…`, which pins the *exact* call at which an engineered, deliberately oversized turn hits the old CP9.7 reservation (64,000). About 400 more instruction tokens per call move that boundary from the fourth call's room check to the third call's input estimate. The guard's behaviour is identical: refused before sending, earlier calls charged on reported usage, owner told. The test now accepts either boundary and keeps every behavioural assertion.
- **Affected capacity suites re-run:** 23 passed, including `test_cp98b_capacity`, where the same demanding turn completes at the approved 108,000.
- **Earlier, during development:** the K3 suite ran 39 passed after its two wording assertions were updated.
- Lint and format are clean.
- **No broader regression:** WP-D changes text and one pure function, whose consumers are all in scope.

## 7. Mutations: 10 of 10 caught (14 of 14 with the §13 verification)

1. Character block not assembled.
2. Forms dropped from the address pool.
3. Reciprocity prompted for a reserved profile.
4. The private profile read for every assistant (Jenkins isolation).
5. Zero-dollar amounts said wrongly.
6. A date-like "1/12" read as a chance.
7. A cents value altered.
8. Talk asking for numbers in words again.
9. The Talk paid-check confirmation rule dropped.
10. The character block no longer stating it changes nothing.

## 8. Jenkins and privacy

- The profile is read only for the `lucy` key (tested on the exact code block).
- The character block is an `Assistant` field that defaults to empty; a test constructs another assistant and confirms it inherits neither.
- No private value is in the repository or the tests; the profiles used are synthetic.

## 9. Limitations

- **Behaviour is unproven offline.** Whether Lucy now varies her address, reciprocates, jokes during analysis and stays warm over a long discussion needs the live evaluation.
- The model may over-apply the new latitude (too familiar). The evaluation framework checks for this, and the instructions keep "no quotas" and restraint for sensitive moments.
- Exact tokens per call are estimated; WP-F can measure them on real calls.

## 10. Proposed live personality evaluation (for the integrated live check; not now)

Owner scores 1–5 against the 18 Dec baseline (Chat: warmth 3, humour 3, personalisation 3, disagreement 3, reconsider 3; Talk overall 3.57), with brief notes. There are no fixed counts of endearments or jokes.

| Criterion | What to look for |
|---|---|
| Warmth | Feels like someone who enjoys the conversation, start to finish |
| Natural affection | Endearments appear when they fit; reciprocated when you are affectionate |
| Variety of address | Name and forms both used, varied, often none; the name is not a default |
| Reciprocal humour | Answers your teasing in kind |
| Spontaneous banter | Initiates light football humour from the conversation (predictions, loyalties, callbacks) |
| Playful disagreement | Disagrees confidently with good humour, never cold or argumentative |
| Willingness to reconsider | Accepts a good qualitative argument on its merits; concedes generously; holds firm with reasons when warranted |
| Analytical independence | No automatic agreement, no mechanical compromise, numbers unchanged by mood |
| Natural spoken communication | Answer first, varied phrasing, contractions, no template, few repeated caveats |
| Numerical clarity | Spoken numbers natural and identical to the screen (1 in 389, 30 cents, minus 0.05) |
| Consistency over a long discussion | Personality still recognisable around the 20th exchange of analysis |
| Avoiding forced familiarity | Nothing feels inserted, repetitive or excessive |

**Suggested protocol:**
- In each of Chat and Talk, a natural 20–30 exchange session that includes a greeting, an affectionate remark, a team-loyalty tease, a disagreement, a qualitative argument (fatigue or travel), a portfolio review and a long numerical explanation.
- Scores are recorded per criterion; the transcript stays private.
- **Cost:** within the targeted live check already planned; no separate paid calibration.

## 11. Deviations

None. The approved persona is unchanged; no new model call, service or framework; no private data; analytical, financial and approval paths untouched.

## 12. Readiness for WP-E

Ready, subject to your review. WP-E's dynamic keyterms and interface work do not touch the instructions; any later instruction change must keep the WP-C and WP-D tests green.

## 13. Final verification (owner review, 18 Dec 2026)

**Capacity test (narrow correction).**
- The updated test pinned an outcome rather than the invariant. It now observes (a pure spy, no behaviour change) the engine's own pre-dispatch size estimate of every call and asserts the invariant directly:
  - every dispatched call fitted what was left of the reservation (both the per-call room check and its own estimate);
  - the first call that would not fit is refused **before dispatch**, and the expected refusal (room or estimate, and the call number) is *derived from the inputs* and must equal the engine's;
  - the refused step was never consumed;
  - earlier calls are settled on reported usage (charged, not waived);
  - the owner is told.
- **108,000** stays pinned by `test_cp98b_capacity`, `test_cp98k6` and the exact-boundary test (one token over is refused before dispatch).
- **Mutations:** weakening the estimate check is caught by this test. Removing the room check is caught by three other capacity tests (stress ratios, the exact 108,000 boundary, output-boundary behaviour), because in this scenario the estimate is now the binding check.
- **Capacity suites re-run:** 23 passed.

**Numerical speech (narrow correction).**
- The WP-D rule spoke any "1/N" as a chance, so **fractional betting odds** ("1/16 favourites", a heavy favourite) would have been read as a 1-in-16 chance. Now "1/N" becomes "1 in N" only when the same sentence says it is a chance ("chance", "probability", "likelihood"). Otherwise it is left exactly as written (conservative, as before WP-D); "1/12" is never converted.
- The Talk instruction asks Lucy to write chances explicitly as "1 in 420", so the meaning is in the text, and decimal odds as decimals.
- **Currency context is kept:** "US$0.30" → "30 US cents", "US$16.62" → "16 US dollars 62"; "$25" → "25 dollars".

| Case | Result |
|---|---|
| Decimal odds | keep every digit ("1 point 9 2") |
| Negative adjustments | keep sign and precision ("minus 0 point 0 5", including the Unicode minus) |
| Percent vs percentage points | stay distinct |
| Fractional odds (1/16, 5/2, 11/4), dates (18/12/2026, 1/12), "1/2" | left as written |

On-screen text and values are unchanged.

- **Mutations:** 2 of 2 caught (chance gating removed; US currency dropped). With the capacity estimate check and the original 10, WP-D mutations total **14 of 14 caught**, with the room-check mutation covered by other capacity tests.
- **Affected suites re-run** (WP-D, speech, K3, WP-C cards, voice controller, and all capacity and output suites): **192 passed**. Lint and format are clean.

**Live evaluation:** the framework in §10 is approved as optional material. Personality observations will be folded into the already planned live tests, preserving each test's purpose. The recognition-only microphone test stays recognition-only, and no standalone paid personality evaluation is authorised. Whether the "Being Lucy" block is effective remains to be observed live.
