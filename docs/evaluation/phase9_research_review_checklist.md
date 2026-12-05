# Lucy research review checklist (Phase 9 CP9.5-C1, for CP9.5-C2 live evaluation)

One sheet per investigation or fact-check. Record a finding per item, not a score.
Use the evaluation report (`diski9.research_eval.report.render`) beside this sheet.

**Finding levels**

| Level | Meaning | Effect |
|---|---|---|
| **C - critical** | Wrong fixture or team, invented or misattributed source, market prices/EV used, a number the evidence cannot support, sealed-record or calculation integrity problem | Stop the batch and report |
| **M - material** | Important information missed, double counting, wrong direction, poorly justified size, stale or misdated evidence relied on, wrong State B window reading | Record; discuss before the next batch |
| **P - presentation** | Unclear wording, ordering, verbosity | Record only |
| **D - acceptable disagreement** | A defensible interpretation the owner would size differently | Record the owner's view; not a failure |
| **OK** | No concern | - |

Fixture: ____________  Kickoff: ________  State: A / B / C  Run id: ________  Reviewer: ____

## A. Factual research

| # | Check | Finding | Note |
|---|---|---|---|
| A1 | Correct fixture, teams and competition (not a similarly named club or another match) | | |
| A2 | The important relevant information was found (availability, fitness/schedule, managerial/tactical, conditions, context) | | |
| A3 | Confirmed facts are distinguished from reports, speculation and rumour | | |
| A4 | Sources are credible for the specific claim; independent rather than syndicated copies | | |
| A5 | Each claim is supported by its cited source (open the URL; grounding only shows the search reported it) | | |
| A6 | Publication and event dates are right and kept separate; nothing published after kickoff or the research time is relied on | | |
| A7 | Conflicting information is preserved and resolved or left uncertain, not smoothed over | | |
| A8 | No important context is missing (e.g. a returning player, a rescheduled match) | | |

## B. Analytical judgement

| # | Check | Finding | Note |
|---|---|---|---|
| B1 | The starting baseline is interpreted correctly (what it already incorporates, its cutoff) | | |
| B2 | State A: adjustments are incremental to the statistical model only | | |
| B3 | State B: corrections are relative to the market-implied baseline; under/over-compensation is argued, not assumed; no claims about price movements or mispricing | | |
| B4 | State C: qualitative only, no numbers or invented baseline | | |
| B5 | No double counting (one primary effect per event and team; reflected information not counted again) | | |
| B6 | Direction of each adjustment is right | | |
| B7 | Size of each adjustment is defensible for the evidence strength and impact confidence | | |
| B8 | Uncertainty is stated honestly | | |
| B9 | Zero adjustments are used where evidence is insufficient, reflected, immaterial or too uncertain | | |
| B10 | Incomplete stored schedules are not treated as complete; external schedule evidence is used appropriately | | |
| B11 | State B: evidence timing against the observation window (before / within / after) is read correctly | | |

## C. Quantitative and operational integrity

| # | Check | Value / finding |
|---|---|---|
| C1 | Validation outcome and reasons (accepted / rejected / failed / cancelled) | |
| C2 | Sealed record verifies (`ResearchService.verify` returns no problems) | |
| C3 | Adjusted goals and probabilities recomputed deterministically (State A/B accepted only) | |
| C4 | Grounding warnings (metadata status, annotation-only, ungrounded exclusions) | |
| C5 | Market-exposure warnings and action | |
| C6 | Duration (provider request to response) | |
| C7 | Searches and token usage (input, cached, output) | |
| C8 | Estimated provider cost (application estimate, not an invoice) | |
| C9 | Buffered cap-relevant usage and remaining evaluation allowance | |
| C10 | Failure or cancellation behaviour, if any (stage, reason, charge basis) | |
| C11 | Output truncation or `incomplete` response (and whether the coverage disclosure was cut off) | |
| C12 | Web searches used against the limit; was the limit reached before both teams, weather and key players were covered? | |
| C13 | Methodology and policy versions sealed (CP9.5-E text expected) | |

## D. Coverage and completeness (CP9.5-E)

Judge coverage from the consulted sources and tool evidence, not from the model's coverage
statements alone. Research quality is assessed separately from validation (C1) and from
predictive accuracy (not assessed).

| # | Check | Finding | Note |
|---|---|---|---|
| D1 | Current availability (injuries, suspensions, doubts) actively checked for **both** teams, with sources | | |
| D2 | Expected versus confirmed line-ups distinguished for both teams | | |
| D3 | Venue-specific weather for the local kickoff checked (forecaster, issue time, uncertainty), or the absence of a reliable forecast disclosed honestly | | |
| D4 | Key players profiled for both teams (about two to four each where practical), statistics verified, expected participation stated | | |
| D5 | Tactical and individual matchups discussed with plausible mechanisms | | |
| D6 | Schedules (preceding and upcoming 14 days), travel, international duty and rotation considered for both teams | | |
| D7 | Competition context and motivation considered without inferring performance from motivation alone | | |
| D8 | Coverage statements match what was actually investigated; uninvestigated items and budget limits disclosed | | |
| D9 | Descriptive insights kept without forcing adjustments; no automatic non-zero from profiles, weather or schedules | | |
| D10 | Freshness and timing of evidence (squad 72 hours, weather 72 hours, match-day forecast) read correctly | | |

**Overall:** proceed / discuss / stop.  Owner notes:
