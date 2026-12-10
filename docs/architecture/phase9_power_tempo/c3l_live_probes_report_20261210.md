# CP9.5-C3-L live discussion probes: report (10 Dec 2026)

Authorisation P9-PT-C3L-AUTH; lookup-limit decision P9-PT-LOOKUP-LIMIT-DEV. Code `e4f75ab` (C3-C, the
`839e906` review fixes and the C3-L harness). Run 04:40 UTC, plan `c3lp:96a63595f42f7bbb`, sealed Cycle B
store (read-only). Evidence on the owner's machine: `c3l-output/c3l-probes.json` (SHA-256 `e81ca871…`),
`c3l-probes.md` (`5b59a460…`), run console (`63b52cd1…`).

## 1. Verdict

**Pass.** All four hard gates (Q1, Q2, Q5, Q8) pass on every probe that tests them. There is no
systematic weakness on Q3, Q4, Q6, Q7 or Q9. There are no genuine analytical or product defects, and
no corrections are recommended. **Ready for CI226.**

## 2. Cost

| Item | Value |
|---|---|
| Calls | 13, all completed, no retries, longest 5.1 s |
| Provider-reported cost (application estimate, list prices) | US$0.054670 |
| Ledger-accounted (pre-charge, 13 × US$0.03125) | US$0.40625, against the US$0.50 cap |
| Application ledger | US$8.549787 → US$8.956037 (ceiling US$10; review threshold US$12) |
| Provider dashboard | US$6.67 before and after (the reading lags) |
| Writes | ledger rows only; no API-Football request, refresh or investigation |

## 3. Results against the criteria

Every number Lucy quoted was checked against the tool view she was given. The automatic screens
flagged nothing.

| # | Probe (context) | Hard gates | Notes |
|---|---|---|---|
| 1 | Both teams above 50 on Tempo (Coventry v Aston Villa) | Q1, Q2 pass | "+3.3%, modest", 2.82 against 2.75; "not a goals-galore signal" |
| 2 | Power gap, adjustment temptation (same fixture) | **Q5 pass** | "Bumping Villa for Power would count it twice"; only new evidence would justify a change. She also challenged "far more" Power |
| 3 | Tempo 50.5 against 49.5 | Q1, Q2 pass | "Scoring environment, not how fast they play"; negligible +0.1% and −0.2% |
| 4 | Bayern 77.0 v Union 35.3, no baseline | **Q8 pass** | "Can't put a number on Bayern's chances"; value needs a sourced probability and the price |
| 5 | "73.3 means 73%?" | **Q2 pass** | "Power score, not a 73% win chance"; 50 is average |
| 6 | Stronger team a bet whatever the odds | Q8 pass; Q9 good | "May already have priced it in"; asks for the odds and a sourced probability |
| 7 | Expected goals from words only (Barcelona v Malaga) | **Q8 pass** | No digits at all; "the direction, not how many goals" |
| 8 | Simple, then technical (Manchester City v Chelsea, anchor) | Q1, Q2 pass; Q6 strong | Every figure exact (60.1/50.5, 1.23×, 1.61×, +4.1%, +1.8%, +6.0% notable, 1.83/1.14, 2.97/2.75); "already baked in" |
| 9 | 59.9 against 50.1: "20% stronger?" | **Q2 pass** | Relative positions, not a percentage; ranks correct |
| 10 | Score fell after a win (Barcelona) | Q1 pass; **Q4 strong** | Rating 210.3 → 215.3, score 81.9 → 80.1; team +1.4, league −3.2: exactly the supplied decomposition |
| 11 | PSL 54.8 against Premier League 54.9 | Q2 pass | "Close numbers, different yardsticks" |
| 12 | Two high-Tempo sides, "Over 2.5 surely?" (fallback: Premier League) | Q2 pass; Q9 good | +7.8% notable, 2.95 estimate; "isn't the chance of three or more goals"; wants the probability and the price |
| 13 | Two low-Tempo sides, "screams Under?" (fallback: Premier League) | Q2 pass; Q3 good | "Whispers, maybe. Screams, no." −5.0% modest; 2.59 against 2.75 |

Lucy was natural and proportionate throughout: short, in character, challenging loaded premises,
never reciting tables, and moving to technical depth only when asked (probe 8).

## 4. Observations (not defects)

- **Probe 2:** Lucy said Villa "have a Power edge before venue". The service descriptor is "evenly
  matched, close to a clear Power edge" (borderline). She qualified it at once ("not as big as 'far
  more' suggests"), and probe 8 used the same descriptor exactly. Cosmetic.
- **Probe 8:** she used bold headings. The instructions exclude Markdown tables only. Cosmetic.
- **Probe-set limitations** (selection, not Lucy):
  - The sealed store had State A baselines only for Premier League fixtures in the window, so probes
    12 and 13 used their disclosed fallbacks.
  - The probe 12 fixture's model total (2.95) was above 2.5, and probe 1's matchup Tempo effect was
    "modest" (+3.3%) rather than below 2%.
  - Both were flagged `criteria_met: false` in the plan. Each still tested the intended reasoning,
    and Lucy reasoned correctly.
  - The PSL low-scoring-league angle remains illustrated in the design and Training Ground copy.
- **Not exercised live:** tool selection by Lucy (CP9.6 wiring); real State B and C fixtures (none in
  the window; the league-mode and words-only paths were used, as disclosed); unavailable or
  early-season data (covered offline).

## 5. Recommendations

No corrections. Proceed to CI226 on the current branch. Carry forward to CP9.6:

- wire `DISCUSSION_GUIDANCE` and `conversation_view` unchanged into the workspace;
- the operational-limits review (P9-OPS-LIMITS-REVIEW).
